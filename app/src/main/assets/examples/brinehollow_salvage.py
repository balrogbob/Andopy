"""Brinehollow Salvage: a small round submarine of your own, eleven wrecks, four bases to dock at and walk about in, and
something singing in the trench (procibattle's fathoms module for the sea, the boats, the salvage, the jobs and the
story; its underwater, coast, cockpit and people kits for the art; drawn with andopy_gui.procgen and shaders of its own
for the water, the lamps and the weed that sways).

Go down, ping the sonar and follow the echoes. Hold small things with the arms, send heavy ones up on a lift bag, and
sell what you've found where it's wanted. Buy plating to go deeper and lamps to see there. Tie up at a base and you can
get out: walk round, talk to people, take work, look out of the windows. The line at the top says what's most worth
doing next, and a marker shows where.

Touch: the left side drives and steers; UP and DOWN; hold ARMS to work; PING, PHOTO, LAMPS, VIEW, AUTO (take me there),
DOCK, and the menu. Drag to look round. Inside, the left side walks and USE talks and opens.
Keys and mouse: W and S drive, A and D steer, Space goes up and C or Shift goes down. Hold E or the left button for the
arms, Q or the right button pings, X takes a photograph, L is the lamps, V the view, T takes you to the marker by
itself, B blows the tanks to go straight up, F docks. Inside, W A S D walk and E or F talks. Escape or M is the menu.
A gamepad: the left stick drives and steers (and walks), RT goes up and LT down, A is the arms (and talks), X docks,
Y a photograph, RB pings, LB the view, B the lamps, the pad's up takes you there and its down blows the tanks, Start is
the menu.
"""
import math
import random
import threading

import numpy as np
from andopy_gui import awards, controls, gl, hud, imgui, procgen, rumble, saves, scene, talk, touch
from andopy_gui.gl import gles as g
from procibattle import damage, nav, texgen, voices
from procibattle import fathoms as F
from procibattle.mesh import Model

SAYS = {
    "hello": ["Morning, new diver! She's small, but she doesn't leak. Much. Try the Gilded Goose first.",
              "This is Nettie on the tender. I'm right above you, with a kettle on. Off you go, then."],
    "wreck": ["Ooh, is that her? Mind the sharp bits.", "Found one! Have a good look all round it."],
    "echo": ["That's a big echo. Go and see what it is.", "Something down there that isn't rock."],
    "lifted": ["Up she comes! Got it.", "Lovely. That's on deck, and the money's yours."],
    "log": ["One of the Heron's canisters! Read it out, go on.",
            "That's Captain Fenn's writing. I'd know it anywhere."],
    "creak": ["Was that the hull? I don't like that noise.", "She's not built for this deep, you know."],
    "low": ["You're getting low. Find a dock, or come up here.", "Don't push it. Come and have some tea."],
    "out": ["That's your lot! Tanks blown, up you come.", "I've got you on the scope. Coming up!"],
    "rescued": ["There. Good as new, nearly. Let's not do that again.", "I towed you home. You owe me a biscuit."],
    "stirs": ["Something's moving. Something large.", "Lamps! Put your lamps out!"],
    "grabbed": ["It's got hold of you! Lamps out, motors off, sit still!",
                "Go dark and hold still. It'll lose interest."],
    "free": ["Phew. Off it goes, in a huff.", "It's let go. Quietly, now."],
    "photo": ["What a beauty.", "Look at its face!", "One more for the guide."],
    "job": ["That's a job done. They'll be pleased.", "Paid in full. Nicely done."],
    "cleared": ["Picked clean! Nothing left on that one."], "bump": ["Mind the paint!", "I heard that from up here."],
    "hot": ["That's a vent! Out of there, it'll cook you."], "edge": ["That's the edge of the chart. Turn round, eh?"],
    "singing": ["Can you hear that? Oh. Oh, that's lovely."], "lady": ["Bigger than my boat. Hello, my darling."],
    "harrow": ["Harrow Deep. Nobody's docked there since I was a girl."]}
MOODS = {"creak": "scared", "stirs": "scared", "grabbed": "scared", "lifted": "happy", "job": "happy", "photo": "happy",
         "singing": "happy", "lady": "happy", "log": "happy", "hot": "scared"}
LADY = ("She hangs there in the dark, longer than a ferry, and looks at you for a good while with one small eye. Then "
        "she sings it again, all of it, slowly, as if you were rather simple. You play the first four notes on the "
        "hull with a spanner. She answers with the fifth.")
PRIORITY = {"hello": 5, "wreck": 3, "echo": 2, "lifted": 3, "log": 5, "creak": 4, "low": 4, "out": 5, "rescued": 5,
            "stirs": 5, "grabbed": 6, "free": 4, "photo": 1, "job": 4, "cleared": 3, "bump": 1, "hot": 4, "edge": 2,
            "singing": 6, "lady": 6, "harrow": 5}
BADGES = awards.Awards("brinehollow_salvage", [
    awards.Award("first", "Finders Keepers", "Bring something up from a wreck", icon="chest"),
    awards.Award("lifted", "Heavy Lifting", "Send ten things up on lift bags", icon="up", goal=10),
    awards.Award("torch", "Safe Cracker", "Open a strongbox with the torch", icon="torch"),
    awards.Award("clean", "Picked Clean", "Take everything there is from a wreck", icon="trophy"),
    awards.Award("jobs", "Odd Jobs", "Do ten jobs for the bases", icon="quest", goal=10),
    awards.Award("boats", "A Boat for Every Day", "Own all four submarines", icon="harbour", goal=len(F.BOATS)),
    awards.Award("guide", "The Guide to the Deep", "Photograph every animal", icon="fish",
                 goal=sum(S.groups > 0 for S in F.SPECIES.values())),
    awards.Award("deep", "Under Pressure", "Go four hundred metres down", icon="down", goal=400),
    awards.Award("dark", "Lights Out", "Make the big octopus let go", icon="luck"),
    awards.Award("rich", "Sunken Treasure", "Earn ten thousand coins", icon="gold", goal=10000),
    awards.Award("heron", "Seven Canisters", "Find all that the Heron left", icon="scroll", goal=7),
    awards.Award("lady", "She Sang Back", "Meet the Grey Lady", icon="favourite", secret=True)])

#  Who's about in each base: name, figure, voice, the room they keep to, what they do for you ("" just talks), lines
FOLK = {
    "reach": (("Perpetua Quill", "crew", "woman", "hatch", "Hold",
               ["Tie up, breathe out. What have you brought me?", "We buy, we mend, we don't ask."]),
              ("Dr Ines Halloway", "marine_scientist", "woman", "concourse", "Work",
               ["I've a list as long as an eel. Take your pick.", "Anything alive, I'll pay for. Alive, mind."]),
              ("Gus Tamblyn", "engineer", "elder", "engineering", "Yard",
               ["She floats, she sinks, she floats again. That's the trick.",
                "Thicker plate? Deeper boat. Simple as."]),
              ("Barnaby", "cook", "man", "mess", "",
               ["Soup's on. It's always soup. Today it's got a carrot in it.",
                "The big octopus? Hates a light. My sister sat still in the dark an hour, and it went home."]),
              ("Wren Attley", "sub_pilot", "woman", "observation", "",
               ["The bell jellies come right up to the glass if you're quiet.",
                "Hot vents push you up like a lift. Keep to the edge, though: the middle cooks you."])),
    "green": (("Fern Oakes", "crew", "woman", "hatch", "Hold",
               ["Mind the watering can. Selling?", "Old things fetch more here than anywhere."]),
              ("Lysander Pym", "commander", "elder", "concourse", "Work",
               ["The museum's nearly full. Nearly.", "Jars, idols, goblets. I shall want more shelves."]),
              ("Tolly Marsh", "engineer", "man", "engineering", "Yard",
               ["I can fit most things, if you hold the torch.", "Gran was on the Heron. She'd never say where."]),
              ("Nia Greenwood", "harvester", "woman", "park", "",
               ["Real grass! Take your boots off.", "Kelp in the morning, tomatoes after lunch. It's a good life."]),
              ("Odo", "cook", "man", "mess", "",
               ["You look like someone who needs a pie.",
                "They say Harrow Deep still has its lights on. Who's paying for that?"])),
    "pit": (("Marguerite Stope", "crew", "woman", "hatch", "Hold",
             ["Metal, is it? Good. Put it on the scales.", "If it's heavy, I'm interested."]),
            ("Foreman Dace", "commander", "man", "concourse", "Work",
             ["Work's work. There's the board.", "Nodules, probes, lamps. Something always wants doing."]),
            ("Hob Penrose", "engineer", "elder", "engineering", "Yard",
             ["I'll weld it. I won't say it'll be pretty.", "Below four hundred you want plating, whatever you sail."]),
            ("Sal Cotter", "cook", "woman", "mess", "",
             ["Tea. Strong enough to stand a spanner in.",
              "The night shift hears singing. The day shift says it's the pumps. I'm with the night shift."]))}
#  Harrow Deep: which room each of the three writings is in
WRITINGS = ("officer_cabin", "galley", "observation")

view = gl.window("Brinehollow Salvage")
ui = imgui.Renderer(view)
pad = touch.layer(view)
menu_btn = pad.button((0.90, 0.0, 1.0, 0.13), name="menu")
up_btn = pad.button((0.87, 0.42, 1.0, 0.64), name="up")
down_btn = pad.button((0.87, 0.78, 1.0, 1.0), name="down")
arms_btn = pad.button((0.73, 0.60, 0.88, 0.86), name="arms")
ping_btn = pad.button((0.61, 0.82, 0.73, 1.0), name="ping")
photo_btn = pad.button((0.49, 0.82, 0.61, 1.0), name="photo")
auto_btn = pad.button((0.37, 0.82, 0.49, 1.0), name="auto")
lamp_btn = pad.button((0.76, 0.40, 0.87, 0.58), name="lamps")
view_btn = pad.button((0.89, 0.24, 1.0, 0.40), name="view")
dock_btn = pad.button((0.42, 0.60, 0.58, 0.78), name="dock")
BUTTONS = menu_btn, up_btn, down_btn, arms_btn, ping_btn, photo_btn, auto_btn, lamp_btn, view_btn, dock_btn
stick = pad.stick((0.0, 0.36, 0.36, 1.0))
look = pad.drag((0.0, 0.0, 1.0, 1.0))
ctl = controls.Controls(view)
ctl.pads.bind({"rt": ("@up", "Up"), "lt": ("@down", "Down"), "a": ("e", "Arms"), "x": ("f", "Dock"),
               "y": ("x", "Photograph"), "rb": ("q", "Ping"), "lb": ("v", "View"), "b": ("l", "Lamps"),
               "up": ("t", "Take me there"), "down": ("b", "Blow the tanks"), "start": ("Escape", "Menu")})
keys, tapped = ctl.held, ctl.tapped


# --------------------------------------------------------------------------- the water

COMMON = """
uniform sampler2D noise;
uniform highp float time;
uniform vec3 light_dir, light_color, ambient, fog_color;
uniform highp vec3 eye;
uniform highp vec3 lamp_at;
uniform vec3 lamp_way;
uniform float lamp, lamp_far, vis, dry, ripple, shine;
vec3 water(vec3 d) {                                        // what there is that way when there's nothing but sea
    float up = max(d.y, 0.0);
    vec3 c = fog_color * (d.y > 0.0 ? 1.0 + 1.5 * up + shine * 4.0 * up * up : 1.0 + 0.55 * d.y);
    float a = atan(d.x, d.z) * 1.9;
    float ray = texture(noise, vec2(a * 0.35 + time * 0.004, 0.31)).r;
    ray *= texture(noise, vec2(a * 0.23 - time * 0.006, 0.7)).g;
    return c * (1.0 + shine * up * smoothstep(0.24, 0.42, ray) * 1.3);
}
float net(highp vec2 p) {                                   // the net of light that the waves throw
    float a = texture(noise, p * 0.055 + time * vec2(0.010, 0.006)).r;
    float b = texture(noise, p * 0.047 - time * vec2(0.007, 0.011) + 0.37).g;
    float c = clamp(1.0 - abs(a - b) * 7.0, 0.0, 1.0);
    return c * c * c;
}
vec3 seen(vec3 c, vec3 n, highp vec3 at, float lit) {
    float sun = max(dot(n, normalize(-light_dir)), 0.0);
    float waves = net(at.xz + at.y * 0.4) * 1.5 * exp(-distance(eye, at) * 0.035) - 0.25;
    vec3 light = ambient * (0.80 + 0.20 * n.y) + light_color * sun * (1.0 + ripple * waves);
    highp vec3 to = at - lamp_at;
    float d = length(to);
    vec3 way = to / max(d, 0.01);
    float cone = smoothstep(0.76, 0.95, dot(way, lamp_way));
    float beam = lamp * cone * 2.3 / (1.0 + d * d * lamp_far);
    light += vec3(1.0, 0.95, 0.84) * beam * (0.40 + 0.60 * max(dot(n, -way), 0.0));
    vec3 rgb = mix(c, c * light, lit);
    if (dry > 0.5) return rgb;
    float far = distance(eye, at);
    rgb *= exp(-far * vec3(0.026, 0.007, 0.005));          // red goes first
    float f = 1.0 - exp(-pow(far / vis, 1.8));
    return mix(rgb, water((at - eye) / max(far, 0.01)), f);
}
"""

MODEL_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec4 color;
uniform mat4 model, view, projection;
out vec3 v_normal;
out highp vec3 v_world;
out vec2 v_uv;
out float v_lit;
void main() {
    vec4 world = model * vec4(position, 1.0);
    v_world = world.xyz;
    v_normal = mat3(model) * normal;
    v_uv = uv;
    v_lit = color.a;
    gl_Position = projection * view * world;
}
"""

#  Weed: how far up its plant a corner is comes in red, and it leans with the swell that much
WEED_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec4 color;
uniform mat4 view, projection;
uniform highp float time;
out vec3 v_normal;
out highp vec3 v_world;
out vec2 v_uv;
out float v_lit;
void main() {
    vec3 p = position;
    float k = color.r * color.r * 0.045 + color.r * 0.03;
    p.x += k * (sin(time * 0.8 + p.x * 0.21 + p.z * 0.13 - color.r * 0.55) + 0.4 * sin(time * 1.9 + p.z * 0.7));
    p.z += k * 0.7 * cos(time * 0.67 + p.z * 0.19 - color.r * 0.5);
    v_world = p;
    v_normal = normal;
    v_uv = uv;
    v_lit = color.a;
    gl_Position = projection * view * vec4(p, 1.0);
}
"""

MODEL_FS = """#version 300 es
precision mediump float;
in vec3 v_normal;
in highp vec3 v_world;
in vec2 v_uv;
in float v_lit;
uniform sampler2D tex;
uniform vec4 tint;
uniform int n_points;
uniform vec3 point_pos[8];
uniform vec3 point_color[8];
uniform float point_range[8];
uniform float glow, clear;
out vec4 frag;
""" + COMMON + """
void main() {
    vec4 c = texture(tex, v_uv) * tint;
    if (c.a < 0.5) discard;
    float grain = fract(dot(floor(gl_FragCoord.xy), vec2(0.7549, 0.5698)));
    if (clear > 0.0 && distance(eye, v_world) < clear * (0.4 + 0.6 * grain)) discard;
    vec3 n = normalize(v_normal);
    if (!gl_FrontFacing) n = -n;
    vec3 more = vec3(0.0);
    for (int i = 0; i < 8; i++) {
        if (i >= n_points) break;
        vec3 d = point_pos[i] - v_world;
        float k = max(1.0 - length(d) / point_range[i], 0.0);
        more += point_color[i] * k * k * max(dot(n, normalize(d)), 0.0);
    }
    float lit = v_lit * clamp(1.0 - glow, 0.0, 1.0);
    vec3 rgb = seen(c.rgb * (1.0 + glow), n, v_world, lit);
    if (dry > 0.5) rgb += c.rgb * more * lit;
    else { float far = distance(eye, v_world); rgb += c.rgb * more * lit * exp(-far * 0.03); }
    frag = vec4(rgb, 1.0);
}
"""

FLOOR_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
uniform mat4 view, projection;
out highp vec3 v_world;
out vec3 v_normal;
void main() {
    v_world = position;
    v_normal = normal;
    gl_Position = projection * view * vec4(position, 1.0);
}
"""

FLOOR_FS = """#version 300 es
precision highp float;
precision highp sampler2DArray;
in highp vec3 v_world;
in vec3 v_normal;
uniform sampler2DArray tiles;
uniform vec2 vents[14];
uniform int n_points;
uniform vec3 point_pos[8];
uniform vec3 point_color[8];
uniform float point_range[8];
out vec4 frag;
""" + COMMON + """
vec3 tile(vec2 p, float k) {                                // twice over, at sizes that don't agree, to hide the joins
    return mix(texture(tiles, vec3(p * 0.21, k)).rgb, texture(tiles, vec3(p.yx * 0.057 + 0.3, k)).rgb, 0.45);
}
void main() {
    vec2 p = v_world.xz;
    float deep = -v_world.y, far = distance(eye, v_world);
    vec3 n1 = texture(noise, p * 0.17).rgb, n2 = texture(noise, p * 0.023).rgb, n3 = texture(noise, p * 0.006).rgb;
    vec3 n = normalize(v_normal);
    vec3 c = mix(tile(p, 0.0) * vec3(1.02, 1.0, 0.94), tile(p, 1.0) * 1.25,
                 smoothstep(100.0, 175.0, deep + (n2.r - 0.5) * 60.0));
    float grassy = smoothstep(0.50, 0.62, n2.g + (n1.g - 0.5) * 0.2) * (1.0 - smoothstep(48.0, 78.0, deep));
    c = mix(c, c * vec3(0.40, 0.66, 0.34), grassy * (0.55 + 0.45 * n1.b));
    float stony = smoothstep(0.55, 0.66, n2.b + (n1.r - 0.5) * 0.2);
    c = mix(c, tile(p, 2.0) * 1.15, stony * smoothstep(125.0, 160.0, deep));
    c = mix(c, tile(p, 5.0), stony * 0.7 * (1.0 - smoothstep(90.0, 130.0, deep)));
    float steep = smoothstep(0.90, 0.74, n.y + (n1.r - 0.5) * 0.16);
    vec2 side = abs(n.x) > abs(n.z) ? v_world.zy : v_world.xy;
    c = mix(c, tile(side, 4.0) * mix(vec3(1.05, 0.98, 0.88), vec3(0.72, 0.76, 0.84), smoothstep(60.0, 220.0, deep)),
            steep);
    float hot = 0.0;
    for (int k = 0; k < 14; k++) hot = max(hot, 1.0 - distance(p, vents[k]) / 13.0);
    hot = smoothstep(0.0, 0.5, hot + (n1.g - 0.5) * 0.4);
    c = mix(c, tile(p, 3.0), hot);
    c *= 0.72 + 0.35 * n3.r + 0.30 * n1.r;
    float fine = clamp(1.0 - far / 40.0, 0.0, 1.0);
    float ridge = sin(dot(p, vec2(2.1, 1.1)) + n2.r * 14.0);
    ridge *= (1.0 - steep) * (1.0 - smoothstep(60.0, 120.0, deep)) * (1.0 - grassy);
    n = normalize(n + vec3((n1.r - 0.5) * 0.7 + 0.13 * ridge, 0.0, (n1.g - 0.5) * 0.7 + 0.07 * ridge) * fine);
    vec3 rgb = seen(c, n, v_world, 1.0);
    for (int i = 0; i < 8; i++) {
        if (i >= n_points) break;
        vec3 d = point_pos[i] - v_world;
        float k = max(1.0 - length(d) / point_range[i], 0.0);
        rgb += c * point_color[i] * k * k * max(dot(n, normalize(d)), 0.0) * exp(-far * 0.03);
    }
    frag = vec4(rgb, 1.0);
}
"""

SKY_VS = """#version 300 es
layout(location = 0) in vec3 position;
uniform mat4 view_rot, projection;
out vec3 v_dir;
void main() {
    v_dir = position;
    gl_Position = (projection * view_rot * vec4(position, 1.0)).xyww;
}
"""

SKY_FS = """#version 300 es
precision highp float;
in vec3 v_dir;
out vec4 frag;
""" + COMMON + """
void main() { frag = vec4(water(normalize(v_dir)), 1.0); }
"""

#  A flat sheet that goes where you go
TOP_VS = FLOOR_VS.replace("v_world = position;", "v_world = position + shift;").replace(
    "vec4(position, 1.0)", "vec4(position + shift, 1.0)").replace("uniform mat4", "uniform vec3 shift;\nuniform mat4")

#  The surface, from under it: bright straight up, silver at a slant
TOP_FS = """#version 300 es
precision highp float;
in highp vec3 v_world;
in vec3 v_normal;
out vec4 frag;
""" + COMMON + """
void main() {
    vec2 p = v_world.xz;
    vec2 w = texture(noise, p * 0.021 + time * vec2(0.013, 0.008)).rg - 1.0;
    w += texture(noise, p * 0.067 - time * vec2(0.017, 0.012)).gb;
    vec3 d = normalize(v_world - eye);
    float slant = d.y + dot(w, vec2(0.55, 0.40));
    vec3 c = mix(fog_color * 1.5, fog_color * 2.2 + light_color * vec3(0.75, 0.95, 1.0) * 0.75,
                 smoothstep(0.52, 0.86, slant));
    c += light_color * smoothstep(0.30, 0.42, abs(w.x) + abs(w.y) * 0.6) * 0.25;
    float far = distance(eye, v_world);
    frag = vec4(mix(c, water(d), 1.0 - exp(-pow(far / vis, 1.8))), 1.0);
}
"""

BEAM_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
uniform mat4 model, view, projection;
out highp vec3 v_world;
out vec3 v_normal;
out float v_far;
void main() {
    vec4 w = model * vec4(position, 1.0);
    v_world = w.xyz;
    v_normal = mat3(model) * normal;
    v_far = uv.x;
    gl_Position = projection * view * w;
}
"""

BEAM_FS = """#version 300 es
precision mediump float;
in highp vec3 v_world;
in vec3 v_normal;
in float v_far;
uniform highp vec3 eye;
uniform vec3 colour;
uniform highp float time;
uniform sampler2D noise;
out vec4 frag;
void main() {
    vec3 to = normalize(eye - v_world);
    float edge = abs(dot(normalize(v_normal), to));
    float k = pow(edge, 1.6) * pow(1.0 - v_far, 1.7) * smoothstep(0.0, 0.05, v_far);
    k *= 0.6 + 0.8 * texture(noise, v_world.xz * 0.06 + vec2(time * 0.01, v_world.y * 0.05)).r;
    frag = vec4(colour * k, 1.0);
}
"""

TILES = ("sand", "abyss_silt", "nodule_bed", "vent_mat", "red_rock", "pebbles")
#  camera's depth -> the colour of the water, the light from all round, the light from above, and how far one sees
WATER = np.array([(0, .070, .360, .430, .56, .62, .62, .78, .82, .72, 92),
                  (25, .045, .270, .350, .44, .53, .55, .54, .64, .60, 86),
                  (60, .022, .155, .235, .31, .41, .45, .30, .40, .41, 76),
                  (110, .011, .075, .130, .19, .27, .33, .12, .18, .21, 66),
                  (180, .006, .036, .070, .15, .21, .28, .05, .08, .10, 60),
                  (300, .006, .023, .047, .150, .200, .270, .02, .03, .04, 56),
                  (470, .005, .019, .040, .140, .180, .250, 0, 0, 0, 54)], np.float64)
VIEWS = (("Behind", 8.5, 0.24), ("Further back", 15.0, 0.30), ("At the controls", 0.0, 0.0))
HULLS = {"whelk": "base_yellow", "skipjack": "base_orange", "drayhorse": "base_teal", "plummet": "base_white"}
HULLS_IN = {"whelk": "car_yellow", "skipjack": "car_orange", "drayhorse": "hull_navy", "plummet": "hull_white"}
#  what grows and lies on the bottom: asset, variants, how deep from and to, how many to a hundred metres square,
#  how much of the bottom is any good to it, how big, and how far it leans with the swell
GROWS = (("coast/seaweed", ("kelp",), 16, 82, 190, 0.38, (1.8, 4.6), 0.6),
         ("coast/seaweed", ("seagrass",), 12, 72, 420, 0.5, (0.9, 1.9), 2.2),
         ("coast/seaweed", ("red_weed", "sea_lettuce"), 14, 105, 210, 0.6, (0.9, 1.8), 1.6),
         ("coast/coral", ("branching", "brain", "table"), 12, 98, 110, 0.45, (0.9, 2.2), 0.0),
         ("coast/coral", ("fan", "tube", "soft"), 16, 190, 110, 0.5, (0.9, 1.9), 0.25),
         ("coast/seabed", ("rock", "barnacle_rock"), 10, 460, 100, 0.8, (0.8, 3.4), 0.0),
         ("coast/seabed", ("sponge", "anemone"), 20, 330, 90, 0.6, (0.9, 2.0), 0.3),
         ("undersea/vent", ("tubeworms",), 165, 460, 9, 0.35, (0.7, 1.3), 0.1),
         ("undersea/vent", ("chimneys",), 150, 460, 6, 0.4, (0.7, 1.4), 0.0),
         ("undersea/vent", ("whale_fall",), 150, 420, 0.9, 1.0, (1.0, 1.4), 0.0))


def noise_picture(n=256):
    """Three tiling grey noises, as a picture's red, green and blue."""
    rng = np.random.default_rng(3)
    f = np.hypot(np.fft.fftfreq(n)[:, None], np.fft.fftfreq(n)[None, :]) * n
    out = np.zeros((n, n, 3), np.float32)
    for k, low in enumerate((3.0, 4.0, 8.0)):
        spec = np.fft.fft2(rng.standard_normal((n, n))) / np.maximum(f, low) ** (1.5 if k < 2 else 1.0)
        spec[0, 0] = 0
        x = np.fft.ifft2(spec).real
        out[..., k] = np.clip(0.5 + x / (4.2 * x.std()), 0, 1)
    return out


def tile_array(n=128):
    """The bottom's sands and stones, each on its own layer so that it can repeat."""
    t = g.glGenTextures(1)
    t = t if isinstance(t, int) else int(t[0])
    g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, t)
    data = np.zeros((len(TILES), n, n, 4), np.uint8)
    data[..., 3] = 255
    for k, name in enumerate(TILES):
        data[k, ..., :3] = np.clip(np.asarray(texgen.painter_for(name)(n, np.random.default_rng(5)))[..., :3], 0, 255)
    g.glTexImage3D(g.GL_TEXTURE_2D_ARRAY, 0, g.GL_RGBA8, n, n, len(TILES), 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE, data)
    for what, how in ((g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR_MIPMAP_LINEAR), (g.GL_TEXTURE_MAG_FILTER, g.GL_LINEAR),
                      (g.GL_TEXTURE_WRAP_S, g.GL_REPEAT), (g.GL_TEXTURE_WRAP_T, g.GL_REPEAT)):
        g.glTexParameteri(g.GL_TEXTURE_2D_ARRAY, what, how)
    g.glGenerateMipmap(g.GL_TEXTURE_2D_ARRAY)
    return t


def dot_sheets():
    """A soft dot, a bubble and a four-pointed glint, to blend and to add."""
    n = 64
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    x, y = (x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1
    d = np.hypot(x, y)
    glint = np.exp(-(x * 9) ** 2 - (y * 1.6) ** 2) + np.exp(-(y * 9) ** 2 - (x * 1.6) ** 2)
    glint = np.clip(glint, 0, 1) * np.clip(1.05 - d, 0, 1)
    bubble = np.clip(1 - np.abs(d - 0.8) / 0.14, 0, 1) * 0.8 + np.clip(1 - np.hypot(x + 0.35, y + 0.38) / 0.22, 0, 1)
    out = []
    for a in (np.clip(1.2 - 1.2 * d, 0, 1) ** 1.6, np.clip(bubble, 0, 1), glint):
        im = np.full((n, n, 4), 255, np.uint8)
        im[..., 3] = (a * 255).astype(np.uint8)
        out.append(im)
    return procgen.SpriteSheet(out), procgen.SpriteSheet(out, blend="additive")


def beam_mesh():
    """A cone along +z a metre long, to be stretched: what the lamps show in the water."""
    k = np.linspace(0, 1, 9)
    a = np.linspace(0, math.tau, 25)
    K, A = np.meshgrid(k, a)
    P = np.stack([np.sin(A) * (0.02 + 0.26 * K), np.cos(A) * (0.02 + 0.26 * K), K], -1).reshape(-1, 3)
    N = np.stack([np.sin(A), np.cos(A), np.full_like(K, -0.26)], -1).reshape(-1, 3)
    q = (np.arange(24)[:, None] * 9 + np.arange(8)[None, :]).ravel()
    tris = np.stack([q, q + 1, q + 10, q, q + 10, q + 9], 1).reshape(-1, 3)
    return scene.Mesh(P.astype(np.float32), N.astype(np.float32),
                      np.stack([K, A], -1).reshape(-1, 2).astype(np.float32), indices=tris)


def tones(notes, rate=22050):
    """A sound made by hand: [(start, seconds, from hertz, to hertz, loudness)], each swelling and dying away."""
    out = np.zeros(int(rate * max(a + b for a, b, *_ in notes)) + 1, np.float32)
    for at, long, f0, f1, loud in notes:
        n = int(long * rate)
        t = np.arange(n) / n
        f = f0 + (f1 - f0) * (3 * t ** 2 - 2 * t ** 3) * (1 + 0.01 * np.sin(t * long * 28))
        wave = np.sin(math.tau * np.cumsum(f) / rate)
        env = np.minimum(1, t * long / min(0.25, long * 0.15)) * (1 - t) ** (0.8 if long > 1.4 else 2.2)
        k = int(at * rate)
        out[k:k + n] += (loud * env * (wave + 0.25 * np.sin(2 * math.tau * np.cumsum(f) / rate))).astype(np.float32)
    return out


PING = tones([(0, 1.1, 1180, 1165, 0.5), (0.34, 0.9, 1180, 1165, 0.12)])
ECHO = tones([(0, 0.5, 860, 850, 0.35)])
SONG = tones([(0, 2.6, 196, 294, 0.4), (2.4, 2.2, 294, 262, 0.4), (4.6, 3.0, 262, 131, 0.45),
              (7.4, 3.6, 147, 220, 0.4)])
GROAN = tones([(0, 1.6, 74, 52, 0.7), (0.3, 1.2, 111, 96, 0.3), (0.9, 0.9, 160, 118, 0.15)])


class Underwater(procgen.Renderer):
    """procgen's renderer with the sea in its shader: around holds what the sea's own uniforms are."""

    def __init__(self):
        super().__init__()
        self.shader = scene.Shader(MODEL_VS, MODEL_FS)
        self.noise = scene.Texture(noise_picture())
        self.around = {}

    def fill(self, s):
        """The uniforms of the COMMON part, for a shader of ours that's in use."""
        L = self._L
        for name, v in (("view", self._view), ("projection", self._proj), ("light_dir", L.sun_dir),
                        ("light_color", L.sun),
                        ("ambient", L.ambient), ("eye", self.camera.position), ("fog_color", L.fog), ("noise", 3),
                        *self.around.items()):
            s.set(name, v)
        pts = L.points[:8]
        s.set("n_points", len(pts))
        if pts and "point_pos" in s.uniforms:
            for name, k in (("point_pos", 0), ("point_color", 1)):
                g.glUniform3fv(s.uniforms[name][0], len(pts), np.array([p[k] for p in pts], np.float32).ravel())
            g.glUniform1fv(s.uniforms["point_range"][0], len(pts), np.array([p[2] for p in pts], np.float32))
        self.noise.bind(3)
        g.glActiveTexture(g.GL_TEXTURE0)

    def resume(self):
        super().resume()
        self.fill(self.shader)
        return self

    def relight(self, lights, **around):
        self._L = lights
        self.around.update(around)
        self.resume()


class Builders:
    """Makes models on a thread of its own, the nearest first, so that nobody waits for a base they're not at."""

    def __init__(self):
        self.jobs, self.made, self.lock, self.thread = [], {}, threading.Lock(), None

    def want(self, key, make):
        with self.lock:
            if key in self.made or any(k == key for k, _ in self.jobs):
                return
            self.jobs.append((key, make))
            if self.thread is None:
                self.thread = threading.Thread(target=self._run, daemon=True)
                self.thread.start()

    def _run(self):
        while True:
            with self.lock:
                if not self.jobs:
                    self.thread = None
                    return
                key, make = self.jobs[0]
            got = make()
            with self.lock:
                self.made[key] = got
                self.jobs = [j for j in self.jobs if j[0] != key]

    def get(self, key):
        return self.made.get(key)


# --------------------------------------------------------------------------- the bottom of the sea

class Bottom:
    """The sea as it's drawn: the floor in squares, what grows on it (made as you come near), the vents, the surface."""

    shaders = None
    SQUARE, PATCH = 32, 16              # cells of the floor to a piece of it, and to a bed of weed

    def __init__(self, sea):
        self.sea = sea
        if Bottom.shaders is None:
            Bottom.shaders = {"floor": scene.Shader(FLOOR_VS, FLOOR_FS), "weed": scene.Shader(WEED_VS, MODEL_FS),
                              "sky": scene.Shader(SKY_VS, SKY_FS), "top": scene.Shader(TOP_VS, TOP_FS),
                              "beam": scene.Shader(BEAM_VS, BEAM_FS)}
            Bottom.tiles, Bottom.cube, Bottom.beam = tile_array(), scene.Mesh.cube(2.0), beam_mesh()
            k = np.linspace(-1, 1, 13) ** 3 * 260
            X, Z = np.meshgrid(k, k)
            a = (np.arange(12)[:, None] * 13 + np.arange(12)[None, :]).ravel()
            Bottom.top = scene.Mesh(np.stack([X, 0 * X, Z], -1).reshape(-1, 3), np.tile((0.0, -1.0, 0.0), (169, 1)),
                                    indices=np.stack([a, a + 1, a + 14, a, a + 14, a + 13], 1).reshape(-1, 3))
            Bottom.plants = {}
        self.pieces, self.beds, self.busy = [], {}, []
        self.spots = [(s.x, s.z, max(s.wreck.half) + 4) for s in sea.sites]

    def floor(self):
        """A generator: the floor's meshes."""
        G, n = self.sea.ground, self.SQUARE
        h = G.h
        gx, gz = np.gradient(h, F.CELL, axis=1), np.gradient(h, F.CELL, axis=0)
        N = np.stack([-gx, np.ones_like(h), -gz], -1)
        N /= np.linalg.norm(N, axis=-1, keepdims=True)
        P = np.stack([G.X, h, G.Z], -1)
        for j in range(0, F.N, n):
            for i in range(0, F.N, n):
                p, q = P[j:j + n + 1, i:i + n + 1], N[j:j + n + 1, i:i + n + 1]
                a, b = p.shape[:2]
                k = (np.arange(a - 1)[:, None] * b + np.arange(b - 1)[None, :]).ravel()
                tris = np.stack([k, k + b + 1, k + 1, k, k + b, k + b + 1], 1).reshape(-1, 3)
                self.pieces.append(scene.Mesh(p.reshape(-1, 3), q.reshape(-1, 3), indices=tris))
            yield j / F.N

    @classmethod
    def plant(cls, key):
        """A plant's corners, as arrays: how much each leans is in its red."""
        if key not in cls.plants:
            asset, variant, seed, lean = key
            m = procgen.build(asset, variant, seed)
            a = procgen._arrays(m.world_mesh().tris, m.meta["atlas"])
            a["colors"][:, 0] = np.maximum(a["positions"][:, 1], 0) * lean
            cls.plants[key] = m.meta["atlas"], a
        return cls.plants[key]

    def grow(self, i, j):
        """What's on one square of the bottom: [(atlas, a mesh)] and its middle. The same every time."""
        size, sea = self.PATCH * F.CELL, self.sea
        x0, z0 = i * size - F.HALF, j * size - F.HALF
        rng = np.random.default_rng((sea.seed * 7919 + i * 211 + j) & 0xFFFFFFF)
        by = {}
        for asset, variants, top, bottom, many, room, (small, big), lean in GROWS:
            n = rng.poisson(many * size * size / 1e4)
            if not n:
                continue
            # they come in clumps, in the parts of the bottom that suit them
            x, z = x0 + rng.uniform(0, size, n), z0 + rng.uniform(0, size, n)
            y = sea.ground.at(x, z)
            k = hash_of(asset) % 97 + len(variants)
            suits = 0.5 + 0.5 * np.sin(x * 0.043 + k) * np.cos(z * 0.051 + k * 1.7) < room
            steep = np.abs(sea.ground.at(x + 2, z) - y) + np.abs(sea.ground.at(x, z + 2) - y)
            ok = suits & (-y > top) & (-y < bottom) & (steep < 2.4 if lean else steep < 3.5) & (y < -11)
            for a, c, r in self.spots:
                ok &= np.hypot(x - a, z - c) > r * (0.75 if asset != "coast/seaweed" else 1.0)
            for name, (a, _, c) in sea.bases.items():
                ok &= ~((np.abs(x - a) < 46) & (np.abs(z - c) < 40) & (np.hypot(x - a, z - c) < 48))
            which = rng.integers(0, len(variants) * 2, n)
            turn, scale = rng.uniform(0, math.tau, n), small + (big - small) * rng.random(n) ** 2
            for w in np.unique(which[ok]):
                q = ok & (which == w)
                atlas, a = self.plant((asset, variants[w // 2], int(w % 2), lean))
                cs, sn, s = np.cos(turn[q]), np.sin(turn[q]), scale[q]
                m = np.zeros((q.sum(), 3, 3), np.float32)
                m[:, 0, 0], m[:, 0, 2], m[:, 1, 1], m[:, 2, 0], m[:, 2, 2] = cs, sn, 1, -sn, cs
                at = np.stack([x[q], y[q] - 0.05, z[q]], 1).astype(np.float32)
                rot = m.transpose(0, 2, 1)
                pos = (a["positions"] @ (rot * s[:, None, None])) + at[:, None]
                col = np.tile(a["colors"], (len(s), 1, 1))
                col[..., 0] *= s[:, None]
                by.setdefault(atlas, []).append((pos.reshape(-1, 3), (a["normals"] @ rot).reshape(-1, 3),
                                                 np.tile(a["uvs"], (len(s), 1)), col.reshape(-1, 4)))
        return [(atlas, tuple(np.concatenate(c) for c in zip(*parts))) for atlas, parts in by.items()]

    def near(self, x, z, far):
        """The squares of weed within reach of a place, the nearest first."""
        size, n = self.PATCH * F.CELL, F.N // self.PATCH
        out = []
        for j in range(max(0, int((z - far + F.HALF) // size)), min(n, int((z + far + F.HALF) // size) + 1)):
            for i in range(max(0, int((x - far + F.HALF) // size)), min(n, int((x + far + F.HALF) // size) + 1)):
                cx, cz = (i + 0.5) * size - F.HALF, (j + 0.5) * size - F.HALF
                d = math.hypot(max(0, abs(cx - x) - size / 2), max(0, abs(cz - z) - size / 2))
                if d < far:
                    out.append((d, (i, j)))
        return [k for _, k in sorted(out)]

    def tend(self, x, z, far=84.0, most=1):
        """Makes a square or so of weed that's wanted, and drops what's far behind."""
        want = self.near(x, z, far)
        for k in want:
            if k not in self.beds:
                self.beds[k] = [(atlas, scene.Mesh(*parts)) for atlas, parts in self.grow(*k)]
                most -= 1
                if most <= 0:
                    break
        if len(self.beds) > 34:
            keep = set(self.near(x, z, far + 60))
            for k in [k for k in self.beds if k not in keep]:
                for _, mesh in self.beds.pop(k):
                    g.glDeleteBuffers(len(mesh.buffers), np.array(mesh.buffers, np.uint32))
                    g.glDeleteVertexArrays(1, np.array([mesh.vao], np.uint32))

    def draw(self, r, seen, vents):
        """The water all round, the surface, the floor and the weed."""
        s = self.shaders["sky"].use()
        r.fill(s)
        rot = np.array(r._view)
        rot[:3, 3] = 0
        s.set("view_rot", rot)
        g.glDepthMask(False)
        g.glDisable(g.GL_CULL_FACE)
        g.glDisable(g.GL_DEPTH_TEST)
        self.cube.draw()
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthMask(True)
        g.glEnable(g.GL_CULL_FACE)
        far, eye = r.around["vis"] * 2.1, np.asarray(r.camera.position)
        s = self.shaders["floor"].use()
        r.fill(s)
        g.glUniform1i(s.uniforms["tiles"][0], 2)
        g.glActiveTexture(g.GL_TEXTURE0 + 2)
        g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, self.tiles)
        g.glActiveTexture(g.GL_TEXTURE0)
        for k in range(14):
            s.set(f"vents[{k}]", vents[k] if k < len(vents) else (9e3, 9e3))
        for m in self.pieces:
            lo, hi = m.bounds
            if np.linalg.norm(np.clip(eye, lo, hi) - eye) < far and seen(lo, hi):
                m.draw()
        s = self.shaders["weed"].use()
        r.fill(s)
        s.set("tint", (1.0, 1.0, 1.0, 1.0))
        s.set("glow", 0.0)
        s.set("clear", 5.0)                                     # (weed right in front of the camera thins out)
        s.set("tex", 0)
        g.glDisable(g.GL_CULL_FACE)
        for bed in self.beds.values():
            for atlas, mesh in bed:
                lo, hi = mesh.bounds
                if np.linalg.norm(np.clip(eye, lo, hi) - eye) < 78 and seen(lo, hi):
                    procgen.texture(atlas).bind(0)
                    mesh.draw()
        r.resume()

    def surface(self, r):
        s = self.shaders["top"].use()
        eye = r.camera.position
        r.fill(s)
        s.set("shift", (float(eye[0]), 0.0, float(eye[2])))
        g.glDisable(g.GL_CULL_FACE)
        self.top.draw()
        r.resume()

    def beams(self, r, matrices, colour, long):
        """The lamps' light in the water, added on."""
        s = self.shaders["beam"].use()
        r.fill(s)
        s.set("colour", colour)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE)
        g.glDepthMask(False)
        g.glDisable(g.GL_CULL_FACE)
        for m in matrices:
            s.set("model", (m @ scene.scale(long, long, long)).astype(np.float32))
            self.beam.draw()
        g.glDepthMask(True)
        g.glDisable(g.GL_BLEND)
        r.resume()


def hash_of(s):
    return sum(ord(c) * (k + 3) for k, c in enumerate(s))


# --------------------------------------------------------------------------- inside a base

class Hall:
    """A base as you walk about in it: its model in two (what stays put and the doors), where to walk, who's there."""

    def __init__(self, name, made):
        B = F.BASES[name]
        self.name, self.dead = name, B.kind == "derelict"
        self.still, self.doors, self.meta, self.grid = made
        self.static, self.rig = procgen.Static(self.still), procgen.Rig(self.doors, clips={})
        self.swing = {}
        info = self.meta["seabase"]
        self.hatch = next(h for h in info["hatches"] if h["kind"] == "dock")["inside"]
        self.lamps = [((a + c) / 2, r["y"] + 2.6, (b + d) / 2) for r in self.meta["rooms"] for a, b, c, d in [r["rect"]]
                      if r["kind"] != "tunnel"]
        self.folk = []
        for n, (who, figure, voice, room, job, lines) in enumerate(FOLK.get(name, ())):
            x, y, z, yaw = self.stand(room, n)
            self.folk.append(Person(who, figure, voice, job, lines, x, y, z, yaw, n))
        walkers = random.Random(name)
        for n in range(0 if self.dead else 3):
            room = walkers.choice([r for r in self.meta["rooms"]
                                   if r["kind"] in ("mess", "lab", "corridor", "concourse")])
            x, y, z, yaw = self.stand(room["kind"], n + 9)
            who = walkers.choice(("crew", "engineer", "marine_scientist", "crew"))
            p = Person("", who, "woman" if n % 2 else "man", "", CHAT, x, y, z, yaw, 20 + n + hash_of(name))
            p.roams = True
            self.folk.append(p)

    @staticmethod
    def make(name):
        """What takes a while, and needs no GL: the models and the grid."""
        B = F.BASES[name]
        m = procgen.build("walkable/seabase", B.kind, B.seed)
        doors = {d["part"] for d in m.meta["doors"]} & set(m.parts)
        for p in m.parts:                                       # (whatever hangs on a door goes with it)
            if m.parts[p].parent in doors:
                doors.add(p)
        still, moves = Model(m.name, m.meta), Model(m.name + " doors", m.meta)
        for name, p in m.parts.items():
            (moves if name in doors else still).add(name, p.mesh, p.offset, p.rot, p.parent)
        return still, moves, m.meta, nav.from_model(m)

    def stand(self, room, seed=0):
        """A place to be in a kind of room: (x, y, z, which way to face)."""
        rng = random.Random(f"{self.name} {room} {seed}")
        if room == "hatch":
            x, y, z, yaw = self.hatch
            spot = self.grid.nearest(x + 3.0, y, z + 1.6, 2.5)
            found = spot is not None and spot >= 0
            return (*(self.grid.centre(spot) if found else (x + 3, y, z + 1.6)), -math.pi / 2)
        rooms = [r for r in self.meta["rooms"] if r["kind"] == room] or self.meta["rooms"][:1]
        a, b, c, d = rooms[0]["rect"]
        for k in range(60):
            t = 0.25 if k < 30 else 0.42
            x, z = (a + c) / 2 + rng.uniform(-t, t) * (c - a), (b + d) / 2 + rng.uniform(-t, t) * (d - b)
            round_ = (0, 0), (.4, 0), (-.4, 0), (0, .4), (0, -.4)
            if all(self.grid.is_walkable(x + u, rooms[0]["y"], z + v) for u, v in round_):
                break
        return x, rooms[0]["y"], z, rng.uniform(0, math.tau)

    def room(self, x, z):
        for r in self.meta["rooms"]:
            a, b, c, d = r["rect"]
            if a <= x <= c and b <= z <= d:
                return r["kind"].replace("_", " ")
        return ""

    def move(self, at, dx, dz):
        """Where a walker gets to: along the walls, up and down the stairs."""
        x, y, z = at
        for a, b in ((dx, dz), (dx, 0.0), (0.0, dz)):
            n = self.grid.node_at(x + a, y, z + b)
            if n is not None and n >= 0 and abs(self.grid.centre(n)[1] - y) < 0.6:
                return x + a, self.grid.centre(n)[1], z + b
        return at

    def step(self, dt, at):
        for d in self.meta["doors"]:
            if d["part"] not in self.rig.parts:
                continue
            x, y, z = d["pos"]
            near = [at] if at is not None else []
            near += [(p.x, p.y, p.z) for p in self.folk if p.path]
            want = 1.0 if any(math.hypot(x - a, z - c) < 1.9 and abs(y - b) < 1.5 for a, b, c in near) else 0.0
            k = self.swing.get(d["part"], 0.0)
            if want > k == 0.0 and at is not None:
                procgen.play("hiss", 0.10, 1.6)
            self.swing[d["part"]] = max(0.0, min(1.0, k + (dt * 3 if want > k else -dt * 1.6)))
        for p in self.folk:
            p.step(dt, self, at)

    def draw(self, r, m):
        self.static.draw(r, m)
        joints = {j["part"]: self.swing.get(j["part"], 0.0) * (j["range"][0] or j["range"][1])
                  for j in self.meta["joints"] if j["part"] in self.swing}
        self.rig.draw(r, m, joints=joints)


CHAT = ["Evening. Or morning. Who can tell?", "Have you tried the soup?", "Watch the step.",
        "Lovely fish out there today.",
        "Is that your boat? She's sweet.", "I've not seen the sun since Tuesday.",
        "Lamps out for the octopus, that's what they say."]


class Person:
    """Somebody in a base. They keep to their place and turn to you, or stroll about."""

    rigs = {}

    def __init__(self, name, figure, voice, job, lines, x, y, z, yaw, seed):
        self.name, self.figure, self.job, self.x, self.y, self.z, self.yaw = name, figure, job, x, y, z, yaw
        self.home, self.seed, self.roams, self.path, self.wait = yaw, seed, False, [], 1.0 + seed % 7
        self.barks = voices.Barks(voices.voice(voice, seed + 3), voices.Language(seed % 5, style="soft"),
                                  {"hello": lines},
                                  False, {}, seed)
        self.talks = 0.0

    @property
    def rig(self):
        k = self.figure, self.seed % 5
        if k not in Person.rigs:
            Person.rigs[k] = procgen.Rig(procgen.build("characters/undersea", self.figure, self.seed % 5 + 1))
        return Person.rigs[k]

    def step(self, dt, hall, at):
        self.talks = max(0.0, self.talks - dt)
        near = at is not None and math.hypot(at[0] - self.x, at[2] - self.z) < 2.6 and abs(at[1] - self.y) < 1.5
        way = math.atan2(at[0] - self.x, at[2] - self.z) if near else self.home
        if self.path and not (near and self.talks > 0):
            tx, ty, tz = self.path[0]
            d = math.hypot(tx - self.x, tz - self.z)
            way = self.home = math.atan2(tx - self.x, tz - self.z)
            go = min(d, 1.1 * dt)
            if not (near and math.hypot(at[0] - self.x, at[2] - self.z) < 0.9):
                self.x, self.z = self.x + math.sin(way) * go, self.z + math.cos(way) * go
                self.y += (ty - self.y) * min(1.0, go / max(d, 0.01))
            if d < 0.08:
                self.path.pop(0)
                self.wait = 4.0 + self.seed % 6
        elif self.roams:
            self.wait -= dt
            if self.wait <= 0:
                rng = random.Random(f"{self.seed} {self.x:.2f} {self.z:.2f}")
                room = rng.choice(hall.meta["rooms"])
                x, y, z, _ = hall.stand(room["kind"], rng.randrange(99))
                self.path = [tuple(q) for q in hall.grid.path((self.x, self.y, self.z), (x, y, z)) or []][1:]
                self.wait = 3.0
        self.yaw += F.turned(way - self.yaw) * min(1.0, dt * 6)

    def draw(self, r, base, t):
        clip = "walk" if self.path and self.talks <= 0 else "talk" if self.talks > 0 else "idle"
        clip = clip if clip in self.rig.clips else "idle"
        self.rig.draw(r, base @ procgen.yaw_matrix(self.x, self.y, self.z, math.degrees(self.yaw)), clip=clip,
                      time=t + self.seed * 0.37)


def money(n):
    return f"{round(n):,}"


# --------------------------------------------------------------------------- the game

class Game:
    def __init__(self):
        self.state = "title"            # title, loading, play, menu, read
        self.slot = saves.Slot("brinehollow_salvage")
        self.sea = self.loader = self.nettie = None
        self.radio = talk.Radio(gap=16.0, priority=PRIORITY)
        self.speak = True
        self.cam = scene.Camera(fov=62, near=0.2, far=700)
        self.t, self.view, self.yaw, self.pitch = 0.0, 0, 0.0, 0.0
        self.eye, self.ahead = None, np.array((0.0, 0.0, 1.0))
        self.msg, self.msg_t, self.news = "", 0.0, []
        self.fade, self.loops, self.tune = 0.0, {}, None
        self.rigs, self.statics, self.halls = {}, {}, {}
        self.tab, self.page, self.mark, self.auto = None, None, None, None
        self.lean = self.nod = self.prop = self.rudder = self.arms = 0.0
        self.inside, self.me = None, [0.0, 0.0, 0.0]
        self.bubbles, self.saved, self.advice, self.advice_t = [], 0.0, ("", None), 0.0
        self.cabs, self.maps, self.heard = None, None, set()
        self.steps, self.working, self.sung = 0.0, None, 0.0

    # -- setting out

    def begin(self, sea):
        self.sea, self.halls, self.inside, self.mark, self.auto = sea, {}, None, None, None
        self.statics = {k: v for k, v in self.statics.items() if k[0] != "wreck"}
        if self.nettie is None:
            self.nettie = voices.Barks(voices.voice("woman", 12), voices.Language(6, style="soft"), SAYS, True, MOODS,
                                       6)
            self.makers = Builders()
        self.loader = procgen.Loader(self.build(), "Brinehollow Salvage")
        self.state = "loading"

    def build(self):
        sea = self.sea
        yield 0.0, "Filling the sea"
        if not hasattr(self, "r"):
            self.r, self.fx = Underwater(), procgen.Effects()
            self.dots, self.shine = dot_sheets()
        self.bottom = Bottom(sea)
        for k in self.bottom.floor():
            yield 0.02 + 0.12 * k, "Laying the bottom"
        near = self.bottom.near(sea.x, sea.z, 84.0)
        for n, _ in enumerate(near):
            yield 0.14 + 0.14 * n / len(near), "Planting weed"
            self.bottom.tend(sea.x, sea.z)
        first = sea.at or sea.last
        for k in sorted(F.BASES, key=lambda b: (b != first, b == "harrow")):
            self.makers.want(("base", k), lambda k=k: Hall.make(k))
        yield 0.30, "Opening the hatches"
        n = 0
        while self.makers.get(("base", first)) is None:         # (made on the other thread; the bar creeps along)
            n += 1
            yield 0.30 + 0.25 * (1 - math.exp(-n / 60)), "Opening the hatches"
            threading.Event().wait(0.02)
        self.hall(first)
        yield 0.56, "Waking the fish"
        for n, (kind, S) in enumerate(F.SPECIES.items()):
            yield 0.56 + 0.18 * n / len(F.SPECIES), "Waking the fish"
            self.thing(S.asset, S.variant).clips
        for n, name in enumerate(F.BOATS):
            yield 0.75 + 0.02 * n, "Pumping the ballast"
            self.boat_rig(name)
        for p in self.halls[first].folk:
            yield 0.86, "Putting the kettle on"
            p.rig.clips
        for n, name in enumerate(("ui_click", "coin", "bubble", "hiss", "door_creak", "bump", "level_up")):
            yield 0.9 + 0.01 * n, "Testing the sonar"
            procgen.sound(name)
        for s in sea.sites:
            self.makers.want(("wreck", s.n), lambda s=s: self.sunk(s))
        yield 1.0, "Ready"

    @staticmethod
    def sunk(s):
        """The model of a wreck, knocked about."""
        W = s.wreck
        return damage.wreck(procgen.build(W.asset, W.variant, 1), 3 + s.n, 0.22)

    def hall(self, name):
        """A base's Hall, once it's been made (or None till then)."""
        if name not in self.halls:
            made = self.makers.get(("base", name))
            if made is None:
                return None
            self.halls[name] = Hall(name, made)
        return self.halls[name]

    def thing(self, asset, variant, seed=1, **params):
        k = (asset, variant, seed, tuple(params.items()))
        if k not in self.rigs:
            self.rigs[k] = procgen.Rig(procgen.build(asset, variant, seed, **params))
        return self.rigs[k]

    def static(self, key, make):
        if key not in self.statics:
            self.statics[key] = make()
        return self.statics[key]

    def boat_rig(self, name):
        return self.thing("undersea/sub", F.BOATS[name].variant, 2, hull=HULLS[name])

    def arrive(self):
        sea = self.sea
        self.state, self.fade, self.eye = "play", 1.0, None
        look.take()
        self.start_sounds()
        self.maps = None
        if sea.at:
            self.step_in(sea.at)
        if not sea.logs and sea.tally["found"] == 0:
            self.talk("hello")
        self.save()

    def start_sounds(self):
        if self.tune is None:
            self.tune = procgen.Music("exploration", 5, volume=0.07)
        self.loops = {"deep": procgen.play("amb_cave", 0.3, 0.55, loop=True),
                      "sea": procgen.play("amb_sea", 0.0, 0.4, loop=True),
                      "motor": procgen.play("engine_boat", 0.0, 0.4, loop=True),
                      "hum": procgen.play("amb_mine", 0.0, 0.5, loop=True)}

    def stop_sounds(self):
        self.radio.stop()
        rumble.stop()
        for s in (self.tune, *self.loops.values()):
            if s is not None:
                s.stop()
        self.tune, self.loops = None, {}

    def save(self):
        sea, self.saved = self.sea, 0.0
        where = F.BASES[sea.at].title if sea.at else f"{sea.depth:.0f} m down"
        self.slot.write(sea.to_dict(), f"Day {sea.day}, {where}, {money(sea.coins)} coins")

    def say(self, text, seconds=2.8):
        self.msg, self.msg_t = text, seconds

    def note(self, text, good=True):
        self.news = [q for q in self.news if q[0] != text][-4:] + [[text, 6.0, good]]

    def talk(self, event, **words):
        self.radio.mode = "speak" if self.speak else "text"
        self.radio.say(self.nettie, event, "Nettie Crake, topside", **words)

    # -- at sea

    def look_round(self, dt, rest):
        dx, dy = ctl.look(look)
        k = 3.0 / max(300.0, view_size()[1])
        self.yaw = F.turned(self.yaw - dx * k)
        self.pitch = max(-1.2, min(1.2, self.pitch + dy * k * 0.8))
        if rest and not look.held and not dx and not dy:        # the view comes round behind again
            self.yaw -= self.yaw * min(1.0, dt * 0.7)
            self.pitch -= self.pitch * min(1.0, dt * 0.4)

    def hands(self, dt):
        """Driving the boat."""
        sea = self.sea
        self.look_round(dt, abs(sea.v) > 1.5)
        sx, sy = stick.value
        go = ctl.axis(("s", "down"), ("w", "up")) - math.copysign(abs(sy) ** 1.3, sy)
        turn = ctl.axis(("a", "left"), ("d", "right")) + math.copysign(abs(sx) ** 1.3, sx)
        down = bool({"c", "shift_l", "shift_r", "control_l"} & keys) or down_btn.held
        rise = ("space" in keys or up_btn.held) - down
        work = "e" in keys or 1 in ctl.buttons and ctl.locked or arms_btn.held
        if "l" in tapped or "lamps" in self.hit:
            sea.lamps = not sea.lamps and sea.charge > 0
            procgen.play("lever", 0.35, 1.2 if sea.lamps else 0.9)
        if "q" in tapped or 3 in ctl.clicked and ctl.locked or "ping" in self.hit:
            self.ping()
        if "x" in tapped or "photo" in self.hit:
            self.photograph()
        if "v" in tapped or "view" in self.hit:
            self.view = (self.view + 1) % len(VIEWS)
            self.eye, self.yaw, self.pitch = None, 0.0, 0.0
            self.cam_free()
            self.say(VIEWS[self.view][0], 1.2)
        if "b" in tapped:
            sea.blow()
        if "t" in tapped or "auto" in self.hit:
            self.go_there()
        if ("f" in tapped or "dock" in self.hit) and sea.berth():
            self.auto = None
            self.tie_up()
            return
        if self.auto is not None:
            if abs(go) + abs(turn) + abs(rise) > 0.3:
                self.auto = None
                self.say("You have the helm", 1.4)
            else:
                go, turn, rise = self.auto.hands(dt)
                if self.auto.there:
                    dock, self.auto = self.auto.dock, None
                    self.say(f"There. {self.press('f', 'F', 'DOCK')} to tie up" if dock else "Here we are", 2.4)
        self.go, self.turn, self.rise, self.work = go, turn, rise, work

    @staticmethod
    def press(key, name, button):
        return button if ctl.touch else ctl.prompt(key, name)

    def ping(self):
        if self.sea.ping():
            self.heard = set()
            procgen.play_samples(PING, 0.45)
            rumble.play("tick")

    def photograph(self):
        self.flash = 1.0
        procgen.play("ui_click", 0.6, 0.8)
        self.sea.snap()

    def target(self):
        """Where the marker is: a course you've set, or what's most worth doing."""
        return self.mark if self.mark is not None else (self.advice if self.advice[1] is not None else None)

    def go_there(self):
        """The boat takes itself to the marker."""
        sea = self.sea
        if self.auto is not None:
            self.auto = None
            return self.say("You have the helm", 1.4)
        to = self.target()
        if to is None:
            return self.say("Set a course on the chart first", 2.0)
        x, y, z = to[1]
        for b in F.BASES:
            m = sea.moor(b)
            if math.hypot(m[0] - x, m[2] - z) < 14:
                self.auto = F.Pilot.home(sea, b)
        if self.auto is None:
            wide = max([max(s.wreck.half) + 7 for s in sea.sites if math.hypot(s.x - x, s.z - z) < 5] or [7.0])
            self.auto = F.Pilot(sea, x, z, stop=wide)
        self.say("Taking you there: touch the helm to stop" if ctl.touch else "Taking you there: steer to stop", 2.4)

    def tie_up(self):
        base = self.sea.dock()
        if base:
            procgen.play("hiss", 0.5, 0.7)
            rumble.play("jolt", 0.6)
            self.step_in(base)
            self.fade = 1.0
            self.save()

    # -- what has happened

    def events(self):
        sea = self.sea
        for e in sea.pop_events():
            kind = e[0]
            if kind == "took":
                T = e[1].thing
                self.note(f"{T.title}: in the hold")
                procgen.play("pickup", 0.5)
                rumble.play("tap")
                if e[1].site is not None:
                    BADGES.unlock("first")
                if T.how == "cut":
                    BADGES.unlock("torch")
            elif kind == "lifted":
                self.note(f"{e[1].thing.title}: up on a lift bag, {money(e[2])} coins")
                self.bags = getattr(self, "bags", []) + [[e[1].x, e[1].y, e[1].z, 0.0, e[1].kind]]
                procgen.play("coin", 0.5)
                self.talk("lifted")
                BADGES.unlock("first")
                BADGES.best("lifted", sea.tally["lifted"])
            elif kind == "log":
                self.page = F.LOGS[e[1]]
                self.state = "read"
                procgen.play("discovery", 0.5)
                self.talk("log")
                BADGES.best("heron", len(set(sea.logs)))
                self.mark = None
                self.save()
            elif kind == "cannot":
                why = {"torch": "That's shut fast: it wants a cutting torch",
                       "bags": "That's heavy: it wants a lift bag",
                       "full": "There's no room in the hold"}[e[1]]
                self.say(why)
                procgen.play("ui_error", 0.3)
            elif kind == "wreck":
                self.say(f"The {e[1].name.replace('The ', '')}", 3.6)
                self.talk("wreck")
            elif kind == "echo":
                self.note("A big echo: it's on the chart")
                self.talk("echo")
            elif kind == "cleared":
                self.talk("cleared")
                BADGES.unlock("clean")
            elif kind == "photo":
                S = F.SPECIES[e[1]]
                self.say(f"{S.title}" + (f": new to the guide, {e[3]} coins" if e[2] else ""), 2.6)
                if e[2]:
                    procgen.play("match_chime", 0.4)
                    self.talk("lady" if e[1] == "lady" else "photo")
                    if S.groups:
                        BADGES.best("guide", sum(F.SPECIES[k].groups > 0 for k in sea.photos))
                if e[1] == "lady":
                    BADGES.unlock("lady")
                    self.page = "The Grey Lady", LADY
                    self.state = "read"
                    self.save()
            elif kind == "blurred":
                self.say("Nothing in the picture", 1.2)
            elif kind == "surveyed":
                self.note(f"Listened: {e[1].done} of {len(e[1].spots)}")
            elif kind == "probe":
                self.note("Got the probe: take it back")
            elif kind == "job":
                self.note(f"{e[1].text}: done, {money(e[1].pay)} coins")
                procgen.play("quest_complete", 0.5)
                self.talk("job")
                BADGES.best("jobs", sea.tally["jobs"])
            elif kind == "creak":
                procgen.play_samples(GROAN, min(0.9, 0.35 + 0.02 * max(0.0, e[1])), pitch=random.uniform(0.85, 1.1))
                if e[1] > 0:
                    rumble.play("jolt", min(1.0, 0.3 + e[1] / 60))
                    self.say(f"Too deep: this hull is good for {sea.limit:.0f} metres", 2.6)
                    self.talk("creak")
            elif kind == "bump":
                procgen.play("bump", min(0.7, 0.2 + e[1] / 14))
                rumble.play("jolt", min(1.0, e[1] / 8))
                if e[1] > 5:
                    self.talk("bump")
            elif kind == "low":
                self.say(f"{'Battery' if e[1] == 'charge' else 'Air'} low", 2.4)
                procgen.play("alarm", 0.25)
                self.talk("low")
            elif kind == "out":
                self.auto = None
                self.say(f"Out of {'battery' if e[1] == 'charge' else 'air'}: the tanks are blown", 4.0)
                self.talk("out")
            elif kind == "blow":
                procgen.play("hiss", 0.5, 0.6)
                self.auto = None
                self.say("Tanks blown: going up" if e[1] else "Tanks flooded", 2.0)
            elif kind == "rescued":
                self.auto = None
                self.step_in(sea.at)
                self.fade = 1.0
                self.say(f"Towed home, for {e[2]} coins" + ("; what you carried is lying where you were"
                                                            if e[1] == "hull"
                                                             else ""), 5.0)
                self.talk("rescued")
                self.save()
            elif kind in ("stirs", "grabbed", "free"):
                self.talk(kind)
                if kind == "grabbed":
                    self.auto = None
                    rumble.play("crash")
                    procgen.play("squelch", 0.6, 0.6)
                    self.say("It's got you! Lamps out, motors off", 4.0)
                elif kind == "free":
                    BADGES.unlock("dark")
            elif kind in ("hot", "edge"):
                self.talk(kind)
                if kind == "hot":
                    rumble.play("hurt")
            elif kind == "docked":
                if e[1] == "harrow":
                    self.talk("harrow")
            elif kind == "singing":
                procgen.play_samples(SONG, 0.7)
                self.sung = 0.0
                self.talk("singing")
        BADGES.best("deep", sea.tally["deep"])
        BADGES.best("rich", sea.tally["earned"])
        for c in sea.contacts:                                  # the echoes come in, the near ones first
            if c[5] <= sea.t and id(c) not in self.heard:
                self.heard.add(id(c))
                if c[0] in ("wreck", "base"):
                    procgen.play_samples(ECHO, 0.3 * max(0.3, 1 - c[4] / 400), pitch=1.0 if c[0] == "wreck" else 1.3)

    def sail(self, dt):
        """A moment at sea."""
        sea = self.sea
        self.go = self.turn = self.rise = 0.0
        self.work = False
        self.hands(dt)
        if sea.at:
            return
        sea.step(dt, self.go, self.turn, self.rise, self.work)
        self.events()
        if sea.at:
            return
        k = min(1.0, dt * 3)
        self.lean += (sea.turn * sea.v * 0.05 - self.lean) * k
        self.nod += (math.atan2(sea.vy, max(3.0, abs(sea.v) + 2)) * 0.45 - self.nod) * k
        self.prop = (self.prop + dt * (sea.v * 2.2 + 6 * self.go)) % math.tau
        self.rudder += (-self.turn * 0.45 - self.rudder) * k
        self.arms += ((1.0 if self.work and sea.kind.arms else 0.0) - self.arms) * min(1.0, dt * 5)
        self.advice_t -= dt
        if self.advice_t <= 0:
            self.advice, self.advice_t = sea.advice(), 1.0
        if self.mark is not None and math.hypot(self.mark[1][0] - sea.x, self.mark[1][2] - sea.z) < 16:
            self.mark = None
        self.bottom.tend(sea.x, sea.z)
        self.blow_bubbles(dt)
        self.saved += dt
        if self.saved > 60 and sea.hull > 0.3 and not sea.blowing:
            self.save()
        if "singing" in sea.warned:
            self.sung += dt
            far = math.hypot(sea.lady.x - sea.x, sea.lady.z - sea.z)
            if self.sung > 24:
                self.sung = 0.0
                procgen.play_samples(SONG, max(0.08, 0.8 * (1 - far / 420)))

    def blow_bubbles(self, dt):
        sea, B = self.sea, self.sea.kind
        rng = random
        fx, fz = math.sin(sea.heading), math.cos(sea.heading)
        rate = 3 + 26 * abs(self.go) + (90 if sea.blowing else 0)
        for _ in range(int(rate * dt + rng.random())):
            back = -B.radius * 1.1 if not sea.blowing else rng.uniform(-1.5, 1.5)
            self.bubbles.append([sea.x + fx * back + rng.gauss(0, 0.35), sea.y + 0.9 + rng.gauss(0, 0.25),
                                 sea.z + fz * back + rng.gauss(0, 0.35), rng.uniform(0.04, 0.13), 0.0])
        for x, z in sea.vents:
            if rng.random() < dt * 14 and math.hypot(x - sea.x, z - sea.z) < 70:
                y = sea.ground.at(x, z)
                self.fx.spawn("smoke", (x + rng.gauss(0, 0.3), y + 6.6, z + rng.gauss(0, 0.3)), 2.6, rise=2.6,
                              color=(0.16, 0.16, 0.18, 0.55), speed=0.5, seed=rng.randrange(4))
        if self.work and sea.busy is not None and sea.job_t > 0 and rng.random() < dt * 12:
            x, y, z = sea.claw()
            cut = isinstance(sea.busy, F.Find) and sea.busy.thing.how == "cut"
            self.fx.spawn("sparks" if cut else "dust", (x, y, z), 1.4 if cut else 1.8, rise=0.2,
                          color=(1.0, 0.8, 0.4, 1.0) if cut else (0.62, 0.58, 0.46, 0.5), seed=rng.randrange(4))
        for b in self.bubbles:
            b[4] += dt
            b[1] += dt * (1.1 + 5 * b[3])
            b[0] += dt * 0.35 * math.sin(b[4] * 5 + b[3] * 90)
        self.bubbles = [b for b in self.bubbles if b[4] < 5 and b[1] < -0.2][-260:]

    # -- inside

    def step_in(self, base):
        hall = None
        while hall is None:
            hall = self.hall(base)
            if hall is None:                                    # (not ready yet: only if you got here very fast)
                threading.Event().wait(0.05)
        x, y, z, yaw = hall.hatch
        n = hall.grid.nearest(x + 0.8, y, z, 2.5)
        self.inside, self.me = hall, list(hall.grid.centre(n))
        self.yaw, self.pitch, self.eye, self.auto = yaw, 0.0, None, None
        self.cam_free()
        self.bubbles = []
        self.say(F.BASES[base].title, 3.0)
        self.advice = self.sea.advice()

    def cam_free(self):
        if self.cabs is not None:
            self.cabs[1].leave(self.cam)

    def cast_off(self):
        sea = self.sea
        sea.undock()
        self.inside, self.eye, self.yaw, self.pitch, self.fade = None, None, 0.0, 0.0, 1.0
        sea.pop_events()
        procgen.play("hiss", 0.5, 0.8)
        self.advice, self.advice_t = sea.advice(), 1.0
        self.bottom.tend(sea.x, sea.z, most=9)
        self.save()

    def at_hand(self):
        """What USE would do here: (words, what)."""
        hall, (x, y, z) = self.inside, self.me
        hx, hy, hz, _ = hall.hatch
        best, most = None, 2.3
        for p in hall.folk:
            d = math.hypot(p.x - x, p.z - z) + abs(p.y - y)
            facing = math.sin(self.yaw) * (p.x - x) + math.cos(self.yaw) * (p.z - z) > 0.3 * d
            if d < most and facing:
                best, most = (f"Talk to {p.name}" if p.name else "Say hello", p), d
        if hall.dead:
            for n, room in enumerate(WRITINGS):
                a, b, c, _ = hall.stand(room, 1)
                if math.hypot(a - x, c - z) < 2.2 and abs(b - y) < 1.5:
                    return f"Read what's written: {F.HARROW[n][0].lower()}", n
        if math.hypot(hx - x, hz - z) < min(1.7, most):
            return f"Aboard the {self.sea.kind.title}", "boat"
        return best

    def walk(self, dt):
        """A moment on foot."""
        self.look_round(dt, False)
        hall, sea = self.inside, self.sea
        sx, sy = stick.value
        go = ctl.axis(("s", "down"), ("w", "up")) - sy
        side = ctl.axis(("a", "left"), ("d", "right")) + sx
        n = math.hypot(go, side)
        if n > 0.05:
            speed = 3.0 * min(1.0, n) / n * (1.5 if {"shift_l", "shift_r"} & keys else 1.0) * dt
            s, c = math.sin(self.yaw), math.cos(self.yaw)       # (right on the screen is toward -x)
            was = tuple(self.me)
            for _ in range(2):
                self.me = list(hall.move(self.me, (s * go - c * side) * speed / 2, (c * go + s * side) * speed / 2))
            self.steps += math.dist(was, self.me)
            if self.steps > 1.5:
                self.steps = 0.0
                procgen.play("footstep_stone", 0.12, 0.8)
        sea.step(dt)
        hall.step(dt, self.me)
        self.events()
        at = self.at_hand()
        if at is not None and ({"e", "f", "return"} & tapped or "dock" in self.hit or "arms" in self.hit
                               or 1 in ctl.clicked and ctl.locked):
            what = at[1]
            if what == "boat":
                self.cast_off()
            elif isinstance(what, Person):
                what.talks = 3.0
                self.radio.stop()
                self.radio.mode = "speak" if self.speak else "text"
                self.radio.say(what.barks, "hello", what.name, priority=9)
                if what.job:
                    self.open(what.job)
            else:
                self.page = sea.read(what)
                self.state = "read"
                procgen.play("page_turn", 0.5)
                self.events()
                self.save()

    def open(self, tab=None):
        self.state, self.tab, self.maps = "menu", tab, None
        self.advice = self.sea.advice()
        rumble.stop()

    # -- drawing

    def boat_matrix(self):
        sea = self.sea
        bob = 0.05 * math.sin(self.t * 0.9)
        m = scene.translate(sea.x, sea.y + bob, sea.z) @ procgen.yaw_matrix(0, 0, 0, math.degrees(sea.heading))
        pivot = scene.translate(0, 1.2, 0)
        return (m @ pivot @ scene.rotate_x(-math.degrees(self.nod)) @ scene.rotate_z(math.degrees(self.lean))
                @ scene.translate(0, -1.2, 0)).astype(np.float32)

    def aim_camera(self, f, dt):
        sea, tall = self.sea, f.height > f.width
        if self.inside is not None:
            bx, by, bz = sea.bases[sea.at]
            x, y, z = self.me
            to = np.array((bx + x, by + y + 1.62, bz + z))
            y = to[1] if self.eye is None else self.eye[1] + (to[1] - self.eye[1]) * min(1.0, dt * 10)
            self.eye = np.array((to[0], y, to[2]))
            p = -self.pitch
            self.ahead = np.array((math.sin(self.yaw) * math.cos(p), math.sin(p), math.cos(self.yaw) * math.cos(p)))
            self.cam.fov = 78 if tall else 68
            self.cam.position = self.eye.astype(np.float32)
            self.cam.target = (self.eye + self.ahead * 5).astype(np.float32)
            return
        name, far, tilt = VIEWS[self.view]
        if not far:
            if self.cabs is None or self.cabs[0] != sea.boat:
                self.cam_free()
                self.cabs = sea.boat, procgen.Cockpit("cockpit/boat", "submarine", paint=HULLS_IN[sea.boat])
            m = self.boat_matrix()
            self.cabs[1].seat(self.cam, m, turn=-self.yaw, nod=-self.pitch)
            self.eye = np.asarray(self.cam.position, float)
            d = np.asarray(self.cam.target, float) - self.eye
            self.ahead = d / np.linalg.norm(d)
            return
        self.cam.fov = 62 + (12 if tall else 0)
        far = (far + max(0.0, sea.kind.radius - 1.6) * 3) * (1.2 if tall else 1.0)
        a, p = sea.heading + self.yaw, max(-0.9, min(1.35, tilt + self.pitch))
        to = np.array((sea.x + math.sin(sea.heading) * 1.5, sea.y + 1.7, sea.z + math.cos(sea.heading) * 1.5))
        back = np.array((-math.sin(a) * math.cos(p), math.sin(p), -math.cos(a) * math.cos(p)))
        eye = to + back * far
        for _ in range(7):                                      # (as you leave a dock the base is behind you)
            if not self.within(eye):
                break
            back[1] += 0.35
            eye = to + back / np.linalg.norm(back) * far
        eye[1] = min(-0.5, max(eye[1], sea.ground.at(float(eye[0]), float(eye[2])) + 0.9))
        if self.eye is None or np.linalg.norm(eye - self.eye) > 40:
            self.eye = eye
        else:
            self.eye = self.eye + (eye - self.eye) * min(1.0, dt * 6.0)
        self.cam.position, self.cam.target = self.eye.astype(np.float32), to.astype(np.float32)
        d = to - self.eye
        self.ahead = d / max(1e-6, np.linalg.norm(d))

    def within(self, eye):
        """Whether a place is in one of the bases' rooms, or right against it."""
        for name, (x, y, z) in self.sea.bases.items():
            if abs(x - eye[0]) + abs(z - eye[2]) < 90 and eye[1] < y + 16:
                for a, b, w, d, h in F.BASES[name].boxes:
                    if abs(x + a - eye[0]) < w / 2 + 1 and abs(z + b - eye[2]) < d / 2 + 1 and eye[1] < y + h + 1:
                        return True
        return False

    def seen(self, low, high):
        """Whether a box is, or might be, in view."""
        low, high = np.asarray(low, float), np.asarray(high, float)
        c, half = (low + high) / 2 - self.eye, np.linalg.norm(high - low) / 2
        along = float(c @ self.ahead)
        if along < -half:
            return False
        off = math.sqrt(max(0.0, float(c @ c) - along * along))
        return off < half * 1.6 + max(0.0, along) * 1.55

    def in_view(self, x, y, z, r):
        return self.seen((x - r, y - r, z - r), (x + r, y + r, z + r))

    def light(self):
        """The water and the light where the camera is: (Lights, the sea's uniforms)."""
        sea = self.sea
        d, day = max(0.0, -float(self.eye[1])), sea.sun()
        row = [float(np.interp(d, WATER[:, 0], WATER[:, k])) for k in range(1, 11)]
        k = 0.30 + 0.70 * day
        L = procgen.Lights(sun_dir=(-0.25, -1.0, -0.2), sun=tuple(v * day for v in row[6:9]),
                           ambient=tuple(v * (0.55 + 0.45 * day) for v in row[3:6]), fog=tuple(v * k for v in row[:3]))
        lamps = sea.gear["lamps"]
        vis = row[9] * (1 + 0.10 * lamps)
        L.fog_near, L.fog_far = vis * 0.25, vis * 1.7
        near = math.exp(-d / 38.0) * day
        on = float(sea.lamps and not sea.at)
        a = sea.heading + max(-0.7, min(0.7, self.yaw))
        p = max(-0.8, min(0.5, -0.10 - self.pitch * 0.8 + self.nod))
        way = np.array((math.sin(a) * math.cos(p), math.sin(p), math.cos(a) * math.cos(p)))
        fx, fz = math.sin(sea.heading), math.cos(sea.heading)
        nose = sea.kind.radius * 0.9
        at = (sea.x + fx * nose, sea.y + 1.5, sea.z + fz * nose)
        dim = 0.35 + 0.65 * min(1.0, max(0.0, d - 15) / 70)     # they hardly show in daylight
        around = dict(time=self.t, dry=0.0, vis=vis, ripple=min(1.0, 1.5 * math.exp(-d / 45.0)) * day, shine=near,
                      lamp=on * dim * (1.0 + 0.3 * lamps), lamp_far=0.0032 / (1 + 0.55 * lamps), lamp_at=at,
                      lamp_way=tuple(way))
        self.lamp = at, way, on * dim
        return L, around

    def points(self, L):
        """The small lights: at the bases, the vents and the canisters."""
        sea, out = self.sea, []
        for name, (x, y, z) in sea.bases.items():
            if abs(x - self.eye[0]) + abs(z - self.eye[2]) > 190:
                continue
            k = 0.35 if name == "harrow" else 1.0
            dx, dz = F.BASES[name].dock
            out.append(((x + dx - 3, y + 4.5, z + dz), (0.9 * k, 0.75 * k, 0.4 * k), 17.0))
            for a, b, w, d, h in F.BASES[name].boxes[:7]:
                out.append(((x + a, y + h + 2.0, z + b), (0.55 * k, 0.62 * k, 0.6 * k), 15.0))
        for x, z in sea.vents:
            out.append(((x, sea.ground.at(x, z) + 1.6, z), (1.0, 0.38, 0.10), 9.0))
        for s in sea.sites:
            for f in s.finds:
                if f.kind == "canister" and not f.got:
                    b = 0.5 + 0.5 * math.sin(self.t * 4)
                    out.append(((f.x, f.y + 0.9, f.z), (0.3 * b, 1.1 * b, 0.7 * b), 7.0))
        L.nearest(out, self.eye)

    def draw_boat(self, r, m, name, live=True):
        rig = self.boat_rig(name)
        joints = {}
        for j in rig.model.meta["joints"]:
            p, role = j["part"], j.get("role")
            if role == "steer":
                joints[p] = self.rudder * live
            elif role == "work":
                shake = 0.05 * math.sin(self.t * 17) if self.arms > 0.8 else 0.0
                joints[p] = (j["range"][0] * self.arms + shake) * live
            elif j.get("spin"):
                joints[p] = (self.prop if "l" in p[-1] or p[-1] in "02" or p == "prop" else -self.prop) * live
        k = 1.0 + 0.9 * min(1.0, self.sea.depth / 200) * live   # (the lamps light its own back a little)
        rig.draw(r, m, joints=joints, tint=(k, k, k, 1))
        seat = rig.model.meta["sockets"]["rider"]["pos"]
        self.thing("characters/undersea", "sub_pilot").draw(r, m @ scene.translate(seat[0], seat[1] - 0.48, seat[2]),
                                                            clip="sit", time=0.0)

    def draw_animals(self, r):
        sea, eye = self.sea, self.eye
        for shoal in sea.about():
            S = shoal.species
            room = r.around["vis"] * 1.5 + shoal.ring
            if math.hypot(shoal.x - eye[0], shoal.z - eye[2]) > room or not self.in_view(shoal.x, shoal.y, shoal.z,
                                                                                         shoal.ring * 1.3 + 4):
                continue
            rig = self.thing(S.asset, S.variant)
            clips = rig.clips
            clip = next((c for c in ("swim", "pulse", "crawl", "scuttle", "sway") if c in clips), "idle")
            tint = (1, 1, 1, 1) if not S.glow else (*[0.35 + 0.65 * v for v in S.glow], 1)
            for n, (x, y, z, way) in enumerate(sea.animals(shoal)):
                far = math.dist((x, y, z), eye)
                if far > r.around["vis"] * 1.5 or not self.in_view(x, y, z, S.size * 2):
                    continue
                if S.glow:
                    r.shader.set("glow", 0.55 + 0.2 * math.sin(self.t * 1.3 + n))
                rig.draw(r, procgen.yaw_matrix(x, y, z, math.degrees(way), S.size), clip=clip,
                         time=self.t * (0.5 + 0.35 / max(0.5, S.size)) + n * 0.21, tint=tint)
                if S.glow:
                    r.shader.set("glow", 0.0)

    def draw_finds(self, r):
        sea, eye = self.sea, self.eye
        glints, reach = [], sea.reach()
        for f in sea.finds():
            far = math.dist((f.x, f.y, f.z), eye)
            if far > 58 or not self.in_view(f.x, f.y, f.z, 3):
                continue
            T = f.thing
            s = self.static(("find", f.kind), lambda: procgen.Static(procgen.build(T.asset, T.variant, 1)))
            m = procgen.yaw_matrix(f.x, f.y + (0.0 if T.how == "lift" else 0.02), f.z, math.degrees(f.yaw), T.size)
            s.draw(r, m, tint=(1.25, 1.2, 1.1, 1) if f is reach else (1, 1, 1, 1))
            if far < 48:
                k = max(0.0, math.sin(self.t * 1.7 + f.x * 3)) ** 8 * (1 - far / 48)
                glints.append(((f.x, f.y + 0.55, f.z), 0.9 + 0.9 * k, (0.5, 1.0, 0.8, 0.25 + k) if f.log else
                               (1.0, 0.93, 0.7, 0.10 + 0.9 * k)))
        for j in sea.jobs:
            if j.kind not in ("mend", "probe") or j.kind == "probe" and j.done:
                continue
            x, z = j.spots[0][:2]
            y = sea.ground.at(x, z)
            if math.dist((x, y, z), eye) < 90:
                if j.kind == "mend":
                    self.thing("undersea/equipment", j.what).draw(r, procgen.yaw_matrix(x, y - 0.1, z, 40))
                    if random.random() < 0.05:
                        self.fx.spawn("sparks", (x, y + 1.6, z), 0.9, color=(0.7, 0.9, 1.0, 1),
                                      seed=random.randrange(4))
                else:
                    self.thing("undersea/sub", "rov").draw(r, procgen.yaw_matrix(x, y - 0.15, z, 70, 0.8)
                                                           @ scene.rotate_z(14))
                glints.append(((x, y + 1.6, z), 1.6, (0.6, 0.9, 1.0, 0.35 + 0.3 * math.sin(self.t * 4))))
        return glints

    def draw_sea(self, r):
        """Everything that's in the water."""
        sea, eye = self.sea, self.eye
        self.bottom.draw(r, self.seen, sea.vents)
        for x, z in sea.vents:
            y = sea.ground.at(x, z)
            if math.dist((x, y, z), eye) < 110:
                s = self.static(("vent",), lambda: procgen.Static(procgen.build("undersea/vent", "black_smoker", 1)))
                s.draw(r, procgen.yaw_matrix(x, y - 0.1, z, x * 50 % 360))
        for s in sea.sites:
            if math.dist((s.x, s.y, s.z), eye) > r.around["vis"] * 2 + max(s.wreck.half):
                continue
            made = self.makers.get(("wreck", s.n))
            if made is None:
                self.makers.want(("wreck", s.n), lambda s=s: self.sunk(s))
                continue
            st = self.static(("wreck", s.n), lambda: procgen.Static(made))
            m = procgen.yaw_matrix(s.x, s.y + s.wreck.lift, s.z, math.degrees(s.yaw))
            g.glDisable(g.GL_CULL_FACE)
            st.draw(r, m, tint=(0.72, 0.84, 0.74, 1))
            g.glEnable(g.GL_CULL_FACE)
        for G in sea.guards:
            if math.dist((G.x, G.y, G.z), eye) < 110:
                m = procgen.yaw_matrix(G.x, G.y + (0.4 if G.state in ("coming", "holding") else 0), G.z,
                                       math.degrees(G.yaw), 4.6 if G.state != "holding" else 3.2)
                rig = self.thing("coast/creature", "octopus")
                rig.draw(r, m, clip=next(iter(rig.clips)), time=self.t * (1.4 if G.state == "coming" else 0.5),
                         tint=(0.85, 0.42, 0.40, 1))
        for q in getattr(self, "bags", []):                     # what's on its way up, under its lift bag
            T = F.THINGS[q[4]]
            m = procgen.yaw_matrix(q[0], q[1] + q[3], q[2], 20 * q[3])
            self.static(("find", q[4]), lambda: procgen.Static(procgen.build(T.asset, T.variant, 1))).draw(r, m)
            self.thing("undersea/equipment", "lift_bag").draw(r, m)
        self.draw_animals(r)

    def draw_world(self, f, dt):
        sea, r = self.sea, self.r
        self.aim_camera(f, dt)
        L, around = self.light()
        self.points(L)
        r.around = around
        scene.clear((*L.fog, 1.0))
        r.begin(self.cam, f, L)
        self.draw_sea(r)
        cabin = self.inside is None and not VIEWS[self.view][1]
        glints = self.draw_finds(r)
        m = self.boat_matrix()
        if not cabin:
            self.draw_boat(r, m, sea.boat, not sea.at)
        for name, (x, y, z) in sea.bases.items():
            far = math.hypot(x - self.eye[0], z - self.eye[2])
            if self.inside is not None and name == sea.at:
                continue
            if far < r.around["vis"] * 2 + 45 and abs(self.eye[1] - y) < 120:
                hall = self.hall(name)
                if hall is not None:
                    if self.inside is None:
                        hall.step(dt, None)
                    r.shader.set("glow", 0.0)
                    hall.draw(r, scene.translate(x, y, z))
        if -self.eye[1] < 70:
            self.bottom.surface(r)
        at, way, lamp = self.lamp
        if lamp > 0 and self.inside is None and not cabin:
            z = way
            x = np.cross((0.0, 1.0, 0.0), z)
            x /= np.linalg.norm(x)
            rot = np.eye(4)
            rot[:3, 0], rot[:3, 1], rot[:3, 2] = x, np.cross(z, x), z
            k = 0.26 * lamp
            ms = []
            for s in (-0.55, 0.55):
                rot[:3, 3] = np.asarray(at) + x * s
                ms.append(rot.copy())
            self.bottom.beams(r, ms, (k, k * 0.95, k * 0.8), 15 + 3 * sea.gear["lamps"])
        self.specks(r, dt, L, glints)
        self.fx.draw(r)
        if self.inside is not None:
            self.draw_inside(r)
        elif cabin:
            self.draw_cabin(r, L)
        r.end()

    def draw_inside(self, r):
        hall, sea = self.inside, self.sea
        x, y, z = sea.bases[sea.at]
        base = scene.translate(x, y, z)
        L = procgen.Lights(sun_dir=(-0.3, -1.0, -0.4), sun=(0.26, 0.25, 0.23), ambient=(0.64, 0.67, 0.68),
                           fog=(0, 0, 0))
        torch = 0.0
        if hall.dead:
            L.sun, L.ambient, torch = (0.03, 0.03, 0.04), (0.15, 0.19, 0.22), 0.5
        glow = (0.75, 0.70, 0.60) if not hall.dead else (0.12, 0.20, 0.22)
        L.nearest([((x + a, y + b, z + c), glow, 8.5) for a, b, c in hall.lamps], self.eye)
        r.relight(L, dry=1.0, lamp=torch, lamp_far=0.02, lamp_at=tuple(self.eye), lamp_way=tuple(self.ahead),
                  ripple=0.0)
        hall.draw(r, base)
        for p in hall.folk:
            if math.hypot(p.x - self.me[0], p.z - self.me[2]) < 26:
                p.draw(r, base, self.t)
        if hall.dead:
            spots = [hall.stand(room, 1) for n, room in enumerate(WRITINGS) if n not in sea.harrow]
            for a, b, c, _ in spots:
                self.thing("items/diving", "sample_case").draw(r, base @ procgen.yaw_matrix(a, b, c, 30, 1.6))
            r.sprites(self.shine, [(x + a, y + b + 0.7, z + c) for a, b, c, _ in spots],
                      0.8 + 0.2 * math.sin(self.t * 3), 2,
                      (0.7, 1.0, 0.85, 0.8))

    def draw_cabin(self, r, L):
        sea = self.sea
        C = procgen.Lights(sun_dir=(-0.2, -1.0, 0.5), sun=tuple(0.35 + 0.5 * v for v in L.sun),
                           ambient=tuple(0.24 + 0.7 * v for v in L.ambient))
        r.relight(C, dry=1.0, lamp=0.0, ripple=0.0)
        over = sea.depth / max(1.0, sea.limit)
        warn = float(over > 1 or sea.air < 0.2 or sea.charge < 0.2)
        self.cabs[1].draw(r, depth=sea.depth, heading=(-sea.heading) % math.tau, hull=sea.hull, lights=float(sea.lamps),
                          pitch=self.nod, power=sea.charge, pressure=min(1.0, over), speed=abs(sea.v), throttle=self.go,
                          roll_stick=self.turn, pitch_stick=self.rise, warn=warn)

    def specks(self, r, dt, L, glints):
        """What drifts in the water, the bubbles, and the glint of things to pick up."""
        if not hasattr(self, "snow"):
            self.snow = np.random.default_rng(4).uniform(-1, 1, (420, 3)) * (17, 11, 17)
        P = self.snow
        P[:, 1] -= dt * 0.10
        P[:, 0] += dt * 0.12
        eye, half = np.asarray(self.eye), np.array((17.0, 11.0, 17.0))
        rel = (P - eye + half) % (2 * half) - half
        P[:] = eye + rel
        far = np.linalg.norm(rel, axis=1)
        at, way, lamp = self.lamp
        to = P - at
        d = np.linalg.norm(to, axis=1)
        lit = lamp * np.clip((to @ way / np.maximum(d, 0.01) - 0.78) * 6, 0, 1) / (1 + d * d * 0.006)
        a = np.clip(1.2 - far / 15, 0, 1) * np.clip(far / 1.5 - 0.4, 0, 1) * (P[:, 1] < -0.3)
        base = np.array(L.ambient) * 0.22 + np.array(L.sun) * 0.10
        col = np.concatenate([np.clip(base[None] + lit[:, None] * (0.95, 0.9, 0.8), 0, 1), a[:, None]], 1)
        if self.inside is None:
            r.sprites(self.shine, P, 0.035 + 0.045 * (np.arange(len(P)) % 7 == 0), 0, col)
        if self.bubbles:
            B = np.array(self.bubbles)
            c = np.array(L.ambient) * 0.9 + np.array(L.sun) * 0.5 + 0.12
            r.sprites(self.dots, B[:, :3], B[:, 3] * 1.6, 1, (*np.clip(c, 0, 1), 0.65))
        if glints and self.inside is None:
            r.sprites(self.shine, [q[0] for q in glints], np.array([q[1] for q in glints], np.float32), 2,
                      np.array([q[2] for q in glints], np.float32))

    def noises(self):
        s, sea = self.loops, self.sea
        if s.get("motor") is not None:
            go = abs(getattr(self, "go", 0.0)) if self.inside is None else 0.0
            s["motor"].volume = 0.20 * go + 0.03 * (self.inside is None)
            s["motor"].pitch = 0.32 + 0.16 * go + 0.02 * abs(sea.v)
        if s.get("deep") is not None:
            s["deep"].volume = 0.10 if self.inside is not None else 0.22 + 0.18 * min(1.0, sea.depth / 250)
        if s.get("sea") is not None:
            s["sea"].volume = 0.25 * max(0.0, 1 - sea.depth / 30) if self.inside is None else 0.0
        if s.get("hum") is not None:
            s["hum"].volume = 0.0 if self.inside is None or self.inside.dead else 0.12

    # -- what's on the screen

    def hud(self, f):
        sea, w, h = self.sea, f.width, f.height
        dl = imgui.get_foreground_draw_list()
        k = max(0.8, min(1.5, min(w, h) / 560))
        white, dim, back = (240, 246, 244), (170, 200, 204), (6, 22, 30)
        out = self.inside is None
        top = 8
        tall = 118 if out else 50
        dl.add_rect_filled((8, top), (8 + 196 * k, top + tall * k), hud.col(back, 0.62), 8)
        title = f"{sea.depth:.0f} m" if out else F.BASES[sea.at].title
        over = sea.depth / sea.limit
        ink = (255, 120, 90) if out and over > 1 else (255, 214, 120) if out and over > 0.92 else white
        hud.text(dl, (18, top + 4), ink,
                 title, (24 if out else 18) * k)
        hud.text(dl, (18 + (84 * k if out else 0), top + (12 if out else 28) * k), dim if out else (250, 214, 110),
                 f"good to {sea.limit:.0f} m" if out else f"{money(sea.coins)} coins", 12 * k if out else 14 * k)
        if out:
            y = top + 36 * k
            for label, v, c in (("Hull", sea.hull, (120, 200, 230)), ("Battery", sea.charge, (240, 206, 90)),
                                ("Air", sea.air, (150, 230, 200)),
                                ("Hold", sea.weight() / sea.kind.hold, (214, 170, 120))):
                bad = v < 0.25 if label != "Hold" else v > 0.97
                hud.text(dl, (18, y - 1), dim, label, 12 * k)
                dl.add_rect_filled((18 + 54 * k, y + 3 * k), (18 + 172 * k, y + 11 * k), hud.col((0, 0, 0), 0.5), 3)
                pulse = 0.6 + 0.4 * math.sin(self.t * 7) if bad and label != "Hold" else 1.0
                dl.add_rect_filled((18 + 54 * k, y + 3 * k), (18 + (54 + 118 * max(0.0, min(1.0, v))) * k, y + 11 * k),
                                   hud.col((240, 90, 70) if bad else c, pulse), 3)
                y += 15 * k
            hud.text(dl, (18, y - 1), (250, 214, 110), f"{money(sea.coins)} coins", 13 * k)
            hud.text(dl, (18 + 96 * k, y - 1), dim, f"{sea.bags} lift bag{'s' * (sea.bags != 1)}", 12 * k)
            self.scope(dl, f, k)
        self.words(dl, f, k)
        y = top + (tall + 10) * k
        for text, t, good in self.news:
            hud.text(dl, (18, y), (206, 240, 226) if good else (255, 206, 150), text, 14 * k, alpha=min(1.0, t))
            y += 19 * k
        if self.msg_t > 0:
            size = 22 * k
            tw = imgui.calc_text_size(self.msg)[0] * size / max(1.0, imgui.get_font_size())
            size *= min(1.0, (w - 40) / max(1.0, tw))
            hud.text(dl, (w / 2, h * 0.32), (255, 242, 190), self.msg, size, centre=True,
                     alpha=min(1.0, self.msg_t * 2))
        self.radio.draw(f, (w * 0.5, 46 * k if w > h else h * 0.27), min(w * 0.42, 400) if w > h else w * 0.9)
        self.prompts(dl, f, k)
        if out:
            self.echoes(dl, f, k)
        self.buttons(dl, k)
        ctl.hint(f, "Click to dive  -  Esc for the menu" if out else "Click to walk  -  Esc for the menu")

    def words(self, dl, f, k):
        """What's worth doing, and the marker that shows where."""
        w, h = f.width, f.height
        to = self.mark or self.advice
        text, at = to
        if self.mark is not None:
            text = f"Course set: {text}"
        if text:
            size = 15 * k
            room = w - 230 * k - 130 * k if w > h else w - 30
            tw = imgui.calc_text_size(text)[0] * size / max(1.0, imgui.get_font_size())
            size *= min(1.0, room / max(1.0, tw))
            y = 20 * k if w > h else 148 * k
            x = 204 * k + 12 + room / 2 if w > h else w / 2
            half = min(room, tw) / 2 + 10
            dl.add_rect_filled((x - half, y - 13 * k), (x + half, y + 13 * k), hud.col((14, 66, 78), 0.78), 8)
            hud.text(dl, (x, y), (240, 246, 244), text, size, centre=True)
        if at is not None and self.inside is None:
            self.pointer(dl, f, at, k)

    def spot(self, f, at):
        """Where a place is on the screen: (x, y, whether it's ahead), -1 to 1 each way."""
        m = np.asarray(self.cam.projection_matrix(f.aspect)) @ np.asarray(self.cam.view_matrix())
        p = m @ np.array((*at, 1.0))
        return (p[0] / p[3], p[1] / p[3], True) if p[3] > 0.1 else (p[0], p[1], False)

    def pointer(self, dl, f, at, k):
        far = math.dist(at, (self.sea.x, self.sea.y, self.sea.z))
        x, y, ok = self.spot(f, at)
        if not ok or abs(x) > 0.86 or abs(y) > 0.8:
            n = max(1e-6, abs(x) / 0.86, abs(y) / 0.45) if ok else max(1e-6, abs(x)) / 0.86
            x, y = x / n, max(-0.35, min(0.45, y / n))
            if x < 0:                                           # (clear of what's written on the left)
                y = min(y, 0.05)
            if ctl.touch:
                x, y = min(x, 0.50 if f.width > f.height else 0.92), max(y, 0.30)
        sx, sy = (x * 0.5 + 0.5) * f.width, (0.5 - y * 0.5) * f.height
        s = 9 * k
        dl.add_quad_filled((sx, sy - s), (sx + s, sy), (sx, sy + s), (sx - s, sy), hud.col((255, 214, 90), 0.9))
        dy = at[1] - self.sea.y
        more = "" if abs(dy) < 12 else f", {abs(dy):.0f} {'up' if dy > 0 else 'down'}"
        hud.text(dl, (sx, sy - s * 2.1), (255, 236, 170), f"{far:.0f} m{more}", 13 * k, centre=True)

    def echoes(self, dl, f, k):
        """Names on what the sonar has just found."""
        sea = self.sea
        for what, x, y, z, far, at in sea.contacts:
            age = sea.t - at
            if not 0 < age < 9 or what in ("life", "find"):
                continue
            sx, sy, ok = self.spot(f, (x, y + 3, z))
            if ok and abs(sx) < 0.95 and abs(sy) < 0.9:
                near = next((s for s in sea.sites if (s.x, s.z) == (x, z)), None)
                base = next((B for n, B in F.BASES.items() if sea.bases[n][0] == x and sea.bases[n][2] == z), None)
                name = near.name if near is not None and near.seen else base.title if base is not None else \
                    "Something big" if what == "wreck" else "Something alive"
                p = ((sx * 0.5 + 0.5) * f.width, (0.5 - sy * 0.5) * f.height)
                a = min(1.0, (9 - age) / 2)
                dl.add_circle(p, (10 + 14 * min(1.0, age * 2)) * k, hud.col((130, 255, 210), a * 0.8), 24, 2.0)
                hud.text(dl, (p[0], p[1] - 34 * k), (180, 255, 226), f"{name}, {far:.0f} m", 13 * k, centre=True,
                         alpha=a)

    def scope(self, dl, f, k):
        """The sonar's face: ahead is up. It shows what's charted, and the last echoes as they come in."""
        sea = self.sea
        s = 58 * k
        cx = f.width - s - 14
        cy = (s + 14) if not ctl.touch else f.height * 0.13 + s + 8
        if ctl.touch:
            cx = f.width * (0.885 if f.width > f.height else 0.86) - s
        reach = F.SONAR[sea.gear["sonar"]]
        dl.add_circle_filled((cx, cy), s, hud.col((4, 26, 26), 0.80), 40)
        for q in (0.5, 1.0):
            dl.add_circle((cx, cy), s * q, hud.col((80, 190, 150), 0.45), 40, 1.2)
        dl.add_line((cx, cy - s), (cx, cy + s), hud.col((80, 190, 150), 0.18))
        dl.add_line((cx - s, cy), (cx + s, cy), hud.col((80, 190, 150), 0.18))
        fx, fz = math.sin(sea.heading), math.cos(sea.heading)

        def put(x, z):                                          # ahead is up, and right is right
            dx, dz = x - sea.x, z - sea.z
            up, right = dx * fx + dz * fz, -dx * fz + dz * fx
            n = max(1.0, math.hypot(up, right) / (reach * 0.97))
            return cx + right / n / reach * s, cy - up / n / reach * s, n > 1.0
        for name in sea.known:
            x, y, out = put(sea.bases[name][0], sea.bases[name][2])
            dl.add_rect_filled((x - 3 * k, y - 3 * k), (x + 3 * k, y + 3 * k),
                               hud.col((110, 200, 255), 0.4 if out else 0.95))
        for q in sea.sites:
            if q.known:
                x, y, out = put(q.x, q.z)
                dl.add_circle_filled((x, y), 3.2 * k, hud.col((255, 190, 90), 0.4 if out else 0.95 if q.left else 0.5))
        for what, x, y, z, far, at in sea.contacts:
            age = sea.t - at
            if 0 < age < 14:
                a, b, _ = put(x, z)
                c = {"find": (255, 240, 170), "life": (120, 255, 190), "guard": (255, 90, 80)}
                c = c.get(what, (190, 255, 220))
                dl.add_circle_filled((a, b), (2.2 if what == "find" else 3.4) * k, hud.col(c, min(1.0, (14 - age) / 6)))
        since = 3.0 - sea.cool
        if sea.cool > 0:
            dl.add_circle((cx, cy), s * min(1.0, since * 160 / reach), hud.col((160, 255, 214), 0.8 * sea.cool / 3), 40,
                          2.0)
        to = self.target()
        if to is not None:
            x, y, _ = put(to[1][0], to[1][2])
            dl.add_quad((x, y - 6 * k), (x + 6 * k, y), (x, y + 6 * k), (x - 6 * k, y), hud.col((255, 214, 90), 0.95),
                        2.0)
        n = 5 * k
        dl.add_triangle_filled((cx, cy - n * 1.4), (cx + n, cy + n), (cx - n, cy + n), hud.col((240, 250, 246)))

    def prompts(self, dl, f, k):
        """What the arms, the dock or your hands would do now."""
        sea, w, h = self.sea, f.width, f.height
        y = h * (0.80 if self.inside is not None or not ctl.touch else 0.47)
        if self.inside is not None:
            at = self.at_hand()
            if at is not None:
                hud.text(dl, (w / 2, y), (240, 246, 230), f"{self.press('e', 'E', 'USE')}: {at[0]}", 17 * k,
                         centre=True)
            else:
                hud.text(dl, (w / 2, h - 18 * k), (190, 206, 206), self.inside.room(self.me[0], self.me[2]), 13 * k,
                         centre=True)
            return
        it, base = sea.reach(), sea.berth()
        if base:
            hud.text(dl, (w / 2, y - 24 * k), (180, 230, 255),
                     f"{self.press('f', 'F', 'DOCK')}: tie up at {F.BASES[base].title}",
                     17 * k, centre=True)
        if it is not None:
            name = it.thing.title if isinstance(it, F.Find) else it.text
            how = {"arm": "take it", "lift": "send it up on a lift bag", "cut": "cut it open"}[it.thing.how] \
                if isinstance(it, F.Find) else "mend it" if it.kind == "mend" else "take it"
            why = {"": f"hold {self.press('e', 'E', 'ARMS')} to {how}", "torch": "it wants a cutting torch",
                   "bags": "it wants a lift bag", "full": "no room in the hold"}[sea.refuses(it)]
            if abs(sea.v) > 2.2:
                why = "slow down first"
            hud.text(dl, (w / 2, y), (255, 240, 190), f"{name}: {why}", 17 * k, centre=True)
            if sea.job_t > 0:
                x0, x1 = w / 2 - 90 * k, w / 2 + 90 * k
                dl.add_rect_filled((x0, y + 14 * k), (x1, y + 22 * k), hud.col((0, 0, 0), 0.55), 4)
                dl.add_rect_filled((x0, y + 14 * k), (x0 + (x1 - x0) * sea.job_t, y + 22 * k), hud.col((255, 206, 90)),
                                   4)
        if not ctl.touch and sea.day == 1 and sea.tally["found"] < 3 and w > 860 * k:
            p = ctl.prompt
            tips = f"{p('@drive', 'W S A D')} drive   {p('space', 'Space')} up   {p('c', 'C')} down   " \
                   f"{p('q', 'Q')} ping   {p('e', 'E')} arms   {p('x', 'X')} photograph   {p('t', 'T')} take me there"
            if ctl.pads.active:
                tips = "   ".join(f"{b}: {what.lower()}" for b, what in ctl.pads.help()[:7])
            hud.text(dl, (w / 2, h - 18 * k), (200, 220, 220), tips, 13 * k, centre=True)

    def buttons(self, dl, k):
        if not ctl.touch:
            return
        sea, ink, sea_green = self.sea, (8, 30, 38), (16, 92, 96)
        if self.inside is not None:
            shown = [(dock_btn, "USE", (190, 130, 40), self.at_hand() is not None), (menu_btn, "MENU", ink, True)]
        else:
            shown = [(up_btn, "UP", sea_green, True), (down_btn, "DOWN", sea_green, True),
                     (arms_btn, "ARMS", (150, 96, 30), sea.kind.arms), (ping_btn, "PING", ink, True),
                     (photo_btn, "PHOTO", ink, True), (auto_btn, "STOP" if self.auto else "AUTO", ink, True),
                     (lamp_btn, "LAMPS", (120, 106, 40) if sea.lamps else ink, True), (view_btn, "VIEW", ink, True),
                     (dock_btn, "DOCK", (30, 90, 150), bool(sea.berth())), (menu_btn, "MENU", ink, True)]
        for btn, label, c, on in shown:
            if on:
                x0, y0, x1, y1 = btn.rect()
                p, r = ((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.44
                dl.add_circle_filled(p, r, hud.col(c, 0.90 if btn.held else 0.60))
                hud.text(dl, p, (240, 246, 244), label, min(15 * k, r * (0.60 if len(label) < 5 else 0.48)),
                         centre=True)
        x0, y0, x1, y1 = stick.rect()
        sx, sy = stick.value
        c = stick.center or ((x0 + x1) / 2, y0 + (y1 - y0) * 0.60)
        r = stick.radius_px
        dl.add_circle(c, r, hud.col((230, 246, 244), 0.30), 32, 2.0)
        dl.add_circle_filled((c[0] + sx * r, c[1] + sy * r), r * 0.36,
                             hud.col((230, 246, 244), 0.65 if stick.held else 0.35))

    # -- the menus

    def window(self, f, title, width=460, where=0.5):
        imgui.set_next_window_pos((f.width / 2, f.height * where), imgui.Cond_.always, (0.5, where))
        imgui.set_next_window_size((min(width, f.width - 16), 0))
        imgui.set_next_window_size_constraints((100, 0), (f.width, f.height - 12))
        W = imgui.WindowFlags_
        imgui.begin(title, None, W.no_collapse | W.no_move | W.no_resize)

    def options(self):
        _, self.speak = imgui.checkbox("People talk aloud", self.speak)
        controls.option(ctl)

    def title(self, f):
        self.window(f, "Brinehollow Salvage")
        imgui.text_wrapped("A very small submarine, a sea with eleven wrecks in it, and something singing "
                           "at the bottom.")
        pick = saves.menu(self.slot, "Start diving")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.begin(F.Sea.from_dict(d))
        elif pick == "new":
            self.begin(F.Sea(random.randrange(1, 10000)))
        self.options()
        BADGES.menu()
        imgui.end()

    def read(self, f):
        """Something to read: a canister, or what's written on a wall."""
        self.window(f, self.page[0] + "###page", 520, 0.45)
        imgui.text_wrapped(self.page[1])
        imgui.spacing()
        go = imgui.button("Go on", (-1, 42))
        imgui.set_item_default_focus()
        if go or {"escape", "return", "e", "f"} & tapped:
            self.state, self.page = "play", None
            self.advice = self.sea.advice()
            look.take()
        imgui.end()

    def menu(self, f):
        sea = self.sea
        at = F.BASES[sea.at].title if sea.at else f"{sea.depth:.0f} metres down"
        hour = f"{int(sea.clock):02d}:{int(sea.clock * 60) % 60 // 10}0"
        self.window(f, f"{at}, day {sea.day}, {hour}:  {money(sea.coins)} coins###sea", 640)
        go = imgui.button("Back" if sea.at else "Back to the helm", (-1, 40))
        imgui.set_item_default_focus()
        if go or "escape" in tapped or "m" in tapped:
            self.state = "play"
            look.take()
        if imgui.begin_tab_bar("sea"):
            pages = [("Work", self.page_work), ("Hold", self.page_hold)]
            if sea.at in F.LIVE:
                pages.append(("Yard", self.page_yard))
            pages += [("Chart", self.page_chart), ("Guide", self.page_guide), ("Logs", self.page_logs),
                      ("Options", self.page_options)]
            for name, page in pages:
                flags = imgui.TabItemFlags_.set_selected if self.tab == name else 0
                if imgui.begin_tab_item(name, None, flags):
                    imgui.begin_child("page", (0, max(120, min(380, f.height - 180))))
                    page(f)
                    imgui.end_child()
                    imgui.end_tab_item()
            self.tab = None
            imgui.end_tab_bar()
        imgui.end()

    def page_work(self, f):
        sea = self.sea
        text = self.advice[0]
        if text:
            imgui.text_wrapped(f"Next: {text}.")
        imgui.separator_text("What you've taken on")
        for n, j in enumerate(list(sea.jobs)):
            if imgui.button(f"Give up##{n}", (86, 30)):
                sea.drop(j)
                self.save()
            imgui.same_line()
            some = f" ({sum(q.kind == j.what for q in sea.hold)} so far)" if j.kind == "sample" else \
                f" ({j.done} done)" if j.kind == "survey" else ""
            back = f" for {F.BASES[j.base].title}" if j.kind in ("sample", "probe") else ""
            imgui.text_wrapped(f"{j.text}{back}{some}: {money(j.pay)} coins")
        if not sea.jobs:
            imgui.text_disabled("Nothing. The bases have boards with jobs on them.")
        if sea.at not in F.LIVE:
            return
        imgui.separator_text(f"On the board at {F.BASES[sea.at].title}")
        for n, j in enumerate(list(sea.offers[sea.at])):
            heavy = sea.weight() + j.kg > sea.kind.hold
            imgui.begin_disabled(len(sea.jobs) >= 3 or heavy)
            if imgui.button(f"Take it##{n}", (86, 30)) and sea.accept(j):
                procgen.play("ui_confirm", 0.4)
                self.advice = sea.advice()
                self.save()
            imgui.end_disabled()
            imgui.same_line()
            handy = sea.kind.arms or j.kind not in ("sample", "mend", "probe")
            arms = "" if handy else " Your boat has no arms for it."
            imgui.text_wrapped(f"{j.text}: {money(j.pay)} coins.{f' Weighs {j.kg} kg.' if j.kg else ''}{arms}"
                               f"{' No room in the hold.' if heavy else ''}")

    def page_hold(self, f):
        sea = self.sea
        imgui.text(f"{sea.weight()} of {sea.kind.hold} kg, and {sea.bags} of {sea.kind.bags} lift bags")
        live = sea.at in F.LIVE
        if live:
            imgui.text_wrapped(F.BASES[sea.at].note)
            imgui.begin_disabled(not sea.hold)
            if imgui.button("Sell everything", (150, 34)):
                self.sold(sea.sell())
            imgui.end_disabled()
            imgui.same_line()
            imgui.begin_disabled(sea.bags >= sea.kind.bags or sea.coins < F.BAG)
            if imgui.button(f"Buy a lift bag: {F.BAG}", (170, 34)) and sea.buy("bag"):
                procgen.play("coin", 0.4)
            imgui.end_disabled()
            if sea.hull < 0.995:
                imgui.same_line()
                if imgui.button(f"Mend the hull: {min(sea.bill(), sea.coins)}", (180, 34)) and sea.repair():
                    procgen.play("anvil", 0.3)
                    self.save()
        kinds = {}
        for q in sea.hold:
            kinds.setdefault(q.kind, []).append(q)
        for kind, all_ in kinds.items():
            T = F.THINGS[kind]
            if live:
                if imgui.button(f"Sell for {money(sea.price(kind))}##{kind}", (130, 30)):
                    self.sold(sea.sell(all_[0]))
                imgui.same_line()
            best = max(F.LIVE, key=lambda b: sea.price(kind, b))
            tip = f"; {F.BASES[best].title} pays {money(sea.price(kind, best))}" if best != sea.at else ""
            imgui.text_wrapped(f"{T.title}{f' x {len(all_)}' if len(all_) > 1 else ''}, {T.kg} kg{tip}")
        if not sea.hold:
            imgui.text_disabled("The hold's empty.")

    def sold(self, coins):
        if coins:
            self.note(f"Sold: {money(coins)} coins")
            procgen.play("coin", 0.5)
            BADGES.best("rich", self.sea.tally["earned"])
            self.save()

    def page_yard(self, f):
        sea = self.sea
        imgui.separator_text("Fittings (they go with you from boat to boat)")
        for name, (title, prices, note) in F.GEAR.items():
            step = sea.gear[name]
            if step < len(prices):
                imgui.begin_disabled(sea.coins < prices[step])
                if imgui.button(f"{money(prices[step])}##{name}", (92, 32)) and sea.buy(name):
                    procgen.play("anvil", 0.4)
                    self.note(f"{title}: fitted")
                    self.save()
                imgui.end_disabled()
            else:
                imgui.begin_disabled(True)
                imgui.button(f"Fitted##{name}", (92, 32))
                imgui.end_disabled()
            imgui.same_line()
            more = f" ({step} of {len(prices)})" if len(prices) > 1 else ""
            imgui.text_wrapped(f"{title}{more}. {note}")
        imgui.separator_text("Submarines")
        for name, B in F.BOATS.items():
            mine = name in sea.boats
            if name == sea.boat:
                imgui.begin_disabled(True)
                imgui.button(f"Yours, here##{name}", (108, 32))
                imgui.end_disabled()
            elif mine:
                imgui.begin_disabled(sea.weight() > B.hold)
                if imgui.button(f"Take her##{name}", (108, 32)) and sea.take(name):
                    procgen.play("ui_confirm", 0.4)
                    self.save()
                imgui.end_disabled()
            else:
                imgui.begin_disabled(sea.at != "reach" or sea.coins < B.price)
                if imgui.button(f"{money(B.price)}##{name}", (108, 32)) and sea.buy(name):
                    procgen.play("level_up", 0.5)
                    self.note(f"The {B.title} is yours")
                    BADGES.best("boats", len(sea.boats))
                    self.save()
                imgui.end_disabled()
            imgui.same_line()
            deep = B.depth * (1 + 0.25 * sea.gear["hull"])
            imgui.text_wrapped(f"{B.title}: {deep:.0f} m deep, {B.speed:.0f} m/s, holds {B.hold} kg. {B.note}")
        if sea.at != "reach":
            imgui.text_disabled("New boats are only built at Tillet Reach.")

    def chart_picture(self):
        """What's been seen of the sea, by depth, as a texture."""
        sea, n = self.sea, 256
        k = (np.arange(n) + 0.5) / n * 2 * F.HALF - F.HALF
        X, Z = np.meshgrid(-k, -k)                              # deep water at the top, and +x on the left
        d = -sea.ground.at(X, Z)
        stops = np.array([(15, 232, 214, 160), (45, 150, 206, 190), (90, 84, 160, 178), (150, 50, 112, 150),
                          (250, 32, 72, 116),
                          (350, 24, 46, 86), (450, 18, 28, 62)], float)
        c = np.stack([np.interp(d, stops[:, 0], stops[:, i]) for i in (1, 2, 3)], -1)
        gy, gx = np.gradient(d)
        c *= np.clip(1 + 0.05 * (gx + gy), 0.72, 1.3)[..., None]
        c *= np.where(np.abs(d % 50 - 25) > 24.0, 0.82, 1.0)[..., None]
        i = np.clip(((X + F.HALF) / (2 * F.HALF) * F.CHART).astype(int), 0, F.CHART - 1)
        j = np.clip(((Z + F.HALF) / (2 * F.HALF) * F.CHART).astype(int), 0, F.CHART - 1)
        c = np.where(sea.chart[j, i][..., None], c, np.array((20, 34, 42)) + 0.10 * c)
        if self.maps is not None:
            self.maps.delete()
        self.maps = scene.Texture(np.clip(c, 0, 255).astype(np.uint8), mipmaps=False)

    def page_chart(self, f):
        sea = self.sea
        if self.maps is None:
            self.chart_picture()
        s = min(330.0, imgui.get_content_region_avail()[0] * 0.56, max(200.0, f.height - 200))
        x0, y0 = imgui.get_cursor_screen_pos()
        dl = imgui.get_window_draw_list()
        dl.add_image(self.maps.id, (x0, y0), (x0 + s, y0 + s), (0, 1), (1, 0))
        to = lambda x, z: (x0 + s * (0.5 - x / (2 * F.HALF)), y0 + s * (0.5 - z / (2 * F.HALF)))  # noqa: E731
        for name in sea.known:
            x, y = to(sea.bases[name][0], sea.bases[name][2])
            dl.add_rect_filled((x - 5, y - 5), (x + 5, y + 5), hud.col((130, 215, 255)))
        for q in sea.sites:
            if q.known:
                x, y = to(q.x, q.z)
                dl.add_circle_filled((x, y), 5, hud.col((255, 190, 90) if q.left else (140, 130, 110)))
        for j in sea.jobs:
            for a, b, done in j.spots:
                if not done:
                    dl.add_circle(to(a, b), 5, hud.col((255, 240, 150)), 12, 2.0)
        if self.mark is not None:
            x, y = to(self.mark[1][0], self.mark[1][2])
            dl.add_circle((x, y), 9, hud.col((255, 90, 80)), 16, 2.0)
        x, y = to(sea.x, sea.z)
        fx, fy = -math.sin(sea.heading), -math.cos(sea.heading)
        dl.add_triangle_filled((x + fx * 9, y + fy * 9), (x - fx * 5 - fy * 5, y - fy * 5 + fx * 5),
                               (x - fx * 5 + fy * 5, y - fy * 5 - fx * 5), hud.col((255, 255, 255)))
        imgui.dummy((s, s))
        imgui.same_line()
        imgui.begin_child("places", (0, s))
        imgui.text_disabled("Set a course for:")
        for name in F.BASES:
            if name in sea.known:
                m = sea.moor(name)
                self.course(F.BASES[name].title, (m[0] - 4, m[1] + 2, m[2]), -sea.bases[name][1], "")
        for q in sea.sites:
            if q.known:
                name = q.name.replace("The ", "") if q.seen else "Something big"
                self.course(name, (q.x, q.y + 3, q.z), -q.y, f", {q.left} left" if q.seen else "")
        if self.mark is not None and imgui.button("No course", (-1, 30)):
            self.mark = None
        imgui.end_child()

    def course(self, name, at, deep, more):
        too = deep > self.sea.limit
        if imgui.button(f"{name}##{at[0]:.0f}", (-1, 30)):
            self.mark = name, at
            procgen.play("ui_click", 0.4)
        imgui.push_text_wrap_pos(0.0)
        imgui.text_disabled(f"{deep:.0f} m down{', too deep for now' if too else ''}{more}")
        imgui.pop_text_wrap_pos()

    def page_guide(self, f):
        sea = self.sea
        all_ = {k: S for k, S in F.SPECIES.items() if S.groups or k in sea.photos}
        imgui.text_wrapped(f"{len(sea.photos)} of {len(all_)} animals photographed. A first picture is worth money.")
        for k, S in all_.items():
            if k in sea.photos:
                imgui.text(f"{S.title}: {S.top} to {S.bottom} m, seen {sea.photos[k]} time{'s' * (sea.photos[k] != 1)}")
            else:
                low = ", on the bottom" if S.low else ""
                imgui.text_disabled(f"Something that lives {S.top} to {S.bottom} m down{low}: {S.pay} coins")

    def page_logs(self, f):
        sea = self.sea
        if not sea.logs and not sea.harrow:
            imgui.text_wrapped("The survey boat Patient Heron went down the slope thirty years ago and left a canister "
                               "at every wreck she charted. Nobody has read them.")
        for n in sorted(set(sea.logs)):
            imgui.separator_text(F.LOGS[n][0])
            imgui.text_wrapped(F.LOGS[n][1])
        for n in sorted(sea.harrow):
            imgui.separator_text(F.HARROW[n][0])
            imgui.text_wrapped(F.HARROW[n][1])

    def page_options(self, f):
        self.options()
        imgui.text_wrapped("The game is saved at every dock, and each minute at sea.")
        if not self.sea.at and imgui.button("Blow the tanks", (180, 36)):
            self.sea.blow()
            self.state = "play"
        if imgui.button("Quit to the title", (-1, 40)):
            self.save()
            self.stop_sounds()
            self.state = "title"
        imgui.separator_text("How things are done")
        for text in ("Ping the sonar and follow the echoes. Every wreck has things lying round it.",
                     "Nose right up to a thing, slowly, and hold the arms to it.",
                     "The battery, the air and the hull are put right at a base. The surface fills the first two.",
                     "Deeper than your hull is good for, it starts to give. Plating is the cure.",
                     "The big octopus goes for lights and noise. Dark and still, it loses interest.",
                     "Every base wants something different. The Hold page says who pays best."):
            imgui.bullet()
            imgui.text_wrapped(text)

    # -- each frame

    def draw(self, f):
        dt = min(f.dt, 0.05)
        self.t += dt
        playing = self.state == "play"
        ctl.update(playing=playing)
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.02, 0.09, 0.12, 1))
                ctl.end_frame()
                return
            self.arrive()
            playing = True
        was = self.state
        self.hit = {b.name for b in BUTTONS if b.pressed}       # (all of them each frame: a press waits to be read)
        if playing:
            if "escape" in tapped or "m" in tapped or "tab" in tapped or "menu" in self.hit:
                self.open()
            elif self.inside is not None:
                self.walk(dt)
            else:
                self.sail(dt)
        self.radio.update(dt)
        self.msg_t -= dt
        self.fade = max(0.0, self.fade - dt * 1.4)
        self.flash = max(0.0, getattr(self, "flash", 0.0) - dt * 3)
        for q in self.news:
            q[1] -= dt
        self.news = [q for q in self.news if q[1] > 0]
        if self.tune is not None:
            self.tune.update()
        out = self.state in ("play", "menu", "read")
        if out:
            self.noises()
            for q in getattr(self, "bags", []):
                q[3] += dt * 3.2
            self.bags = [q for q in getattr(self, "bags", []) if q[1] + q[3] < -4 and q[3] < 60]
            self.fx.step(dt)
            self.draw_world(f, dt)
        else:
            scene.clear((0.02, 0.09, 0.12, 1))
        ui.new_frame(f)
        if out and self.state == "play":
            self.hud(f)
        if out and self.fade + self.flash > 0:
            c = (250, 250, 240) if self.flash > self.fade else (2, 10, 14)
            imgui.get_background_draw_list().add_rect_filled((0, 0), (f.width, f.height),
                                                             hud.col(c, max(self.fade, self.flash * 0.6)))
        if was == self.state:                                   # (a key opens or shuts one menu)
            {"title": self.title, "menu": self.menu, "read": self.read}.get(self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()


def view_size():
    return max(1, view.winfo_width()), max(1, view.winfo_height())


game = Game()
gl.run(view, game.draw)
