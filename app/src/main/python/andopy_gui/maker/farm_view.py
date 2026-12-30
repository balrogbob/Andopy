"""A farm on the screen: what the farming maker type (maker/farm_play.py) and the Bramblecombe Farm example share. The
rules are procibattle's farmland module; this draws the land (with shaders of its own for the ground and the crops,
which stand, sway and fall as they're cut), and takes fingers, keys, the mouse and a gamepad.

    class Yard(farm_view.FarmView):
        def save(self): ...                 # something worth saving has happened
        def did(self, what, n=None): ...    # for achievements
        def happened(self, event): ...      # each of the farm's events
        def leaving(self): ...              # ImGui buttons under the farm's options: ways out

    yard = Yard(view, ctl)                                  # ctl: a controls.Controls; it's bound to PADS
    for part, words in yard.lay_out(farm): ...              # makes everything (for procgen.Loader)
    yard.arrive()
    if yard.state == "play": yard.play(dt)                  # each frame
    yard.tick(dt); yard.fx.step(dt); yard.draw_world(f, dt)
    yard.hud(f); yard.curtain(f); yard.menu(f)              # in an ImGui frame: the menu only in state "menu"
    yard.stop_sounds()

With friends on the same farm, each on their own device, there's yard.shared: see maker/farm_together.py.
"""
import math
import random
import threading

import numpy as np
from andopy_gui import controls, hud, imgui, procgen, rumble, scene, talk, touch
from andopy_gui.gl import gles as g
from procibattle import farmland as F
from procibattle import texgen, voices

# what's on the touch screen: where, and what a gamepad's bindings call it
BUTTONS = {"go": ((0.86, 0.52, 1.0, 0.76), "go"), "back": ((0.86, 0.77, 1.0, 1.0), "reverse"),
           "work": ((0.71, 0.74, 0.86, 1.0), "work"), "hitch": ((0.59, 0.82, 0.71, 1.0), "hitch"),
           "hand": ((0.47, 0.82, 0.59, 1.0), "hand"), "next": ((0.89, 0.36, 1.0, 0.51), "next"),
           "view": ((0.78, 0.52, 0.86, 0.72), "view"), "seed": ((0.35, 0.82, 0.47, 1.0), "seed"),
           "fast": ((0.78, 0.36, 0.89, 0.51), "faster"), "menu": ((0.90, 0.0, 1.0, 0.13), "farm")}
PADS = {"rt": ("@go", "Drive"), "lt": ("@reverse", "Back"), "a": ("space", "Work"), "x": ("f", "Hitch"),
        "y": ("h", "A hand"), "rb": ("tab", "Next machine"), "lb": ("v", "View"), "b": ("b", "Horn"),
        "down": ("q", "Seed"), "up": ("t", "Faster"), "start": ("Escape", "The farm")}
SAYS = {
    "hello": ["Morning! Your grandad's tractor still goes, then. Plough the Home Field first.",
              "So you're the new farmer. Get that field ploughed while it's spring."],
    "worked": ["That's a tidy job.", "Your grandad couldn't have done it straighter.", "That field's done."],
    "ripe": ["That's ripe, that is. Don't leave it standing.", "It'll shed if you wait. Get it cut!"],
    "rain": ["Rain. Good for the crops, bad for the hay.", "No combining in this. Put the kettle on."],
    "season": ["{season}, already. Where does it go?", "That's {season} come round again."],
    "winter": ["Winter. Mend your gates and count your money.", "Nothing grows now but the bills."],
    "full": ["She's full to the brim. Fetch a trailer.", "Full up! Get something under that spout."],
    "tipped": ["That's what I like to hear.", "Money in the bank, that is."],
    "order": ["They were glad of that in the village.", "A promise kept. They'll remember."],
    "late": ["They waited, you know. They've bought elsewhere."],
    "season_no": ["You can't sow that now. It'd never come up.", "Wrong time of year for that."],
    "unripe": ["That's not ready yet. Give it some days."], "wrong": ["That's the wrong machine for that crop."],
    "wet": ["It's too wet to cut. Wait for it to stop."], "damp": ["That's still damp. Bale it now and it'll rot."],
    "not ready": ["You'll want to plough that before you sow."], "poor": ["You've no money for that, friend."],
    "not yours": ["Hoy! That's not your field!"], "bump": ["Mind the paint!", "That was there yesterday, too."],
    "field": ["More land! You're getting to be a proper farmer."], "short": ["That grass wants to grow a bit first."]}
MOODS = {"worked": "happy", "tipped": "happy", "order": "happy", "field": "happy", "late": "sad", "not yours": "angry"}
PRIORITY = {"hello": 5, "ripe": 4, "field": 4, "order": 4, "late": 3, "worked": 3, "full": 3, "tipped": 2,
            "season_no": 4, "unripe": 3, "wrong": 3, "wet": 3, "damp": 3, "not ready": 3, "poor": 4,
            "not yours": 4, "short": 3,
            "rain": 1, "season": 2, "winter": 2, "bump": 1}
TOLD = {"season_no": "season"}


# --------------------------------------------------------------------------- the ground and what grows on it

COMMON = """
uniform sampler2D noise;
uniform highp float time;
uniform vec3 light_dir, light_color, ambient, fog_color, eye, lamp_at, lamp_way;
uniform float fog_near, fog_far, lamp, snow, wet;
vec3 lit(vec3 c, vec3 n, highp vec3 at, float snowy) {
    vec3 white = vec3(0.80, 0.84, 0.92) * (0.92 + 0.12 * texture(noise, at.xz * 0.23).r);
    c = mix(c * (1.0 - 0.25 * wet), white, clamp(snow * 1.5 - 0.5 + texture(noise, at.xz * 0.11).g * 0.6, 0.0, 1.0)
            * snowy * step(0.01, snow));
    vec3 rgb = c * (ambient + light_color * max(dot(n, normalize(-light_dir)), 0.0));
    vec3 to = at - lamp_at;
    float d = length(to), cone = smoothstep(0.72, 0.96, dot(to / max(d, 0.01), lamp_way));
    rgb += c * vec3(1.0, 0.92, 0.72) * lamp * cone * 1.5 / (1.0 + d * d * 0.006);
    float far = distance(eye, at), fog = clamp((far - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    return mix(rgb, fog_color, fog * fog);
}
"""

LAND_VS = """#version 300 es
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

GROUND_FS = """#version 300 es
precision highp float;
in highp vec3 v_world;
in vec3 v_normal;
uniform vec3 grass_a, grass_b;
uniform vec4 worn[12];                                      // rectangles of bare earth: middle, half across, half along
out vec4 frag;
""" + COMMON + """
void main() {
    vec2 p = v_world.xz;
    float far = distance(eye, v_world), fine = clamp(1.0 - far / 50.0, 0.0, 1.0);
    vec3 n1 = texture(noise, p * 0.31).rgb, n2 = texture(noise, p * 0.043).rgb, n3 = texture(noise, p * 0.0091).rgb;
    float blade = (texture(noise, p * vec2(4.1, 3.3)).b + texture(noise, p.yx * 1.13).b - 1.0)
                * clamp(1.4 - far / 26.0, 0.0, 1.0);
    vec3 grass = mix(grass_a, grass_b, clamp(n2.r * 1.5 - 0.35 + (n3.g - 0.5) * 0.9, 0.0, 1.0));
    grass *= (0.82 + 0.3 * n2.g) * (1.0 + (n1.r - 0.5) * 0.55 * (0.35 + 0.65 * fine)) * (1.0 + blade * 1.3);
    float wob = (n2.b - 0.5) * 1.6 + (n1.g - 0.5) * 0.9;
    float bare = 1.0 - smoothstep(2.3, 3.2, abs(p.x) + wob);                       // the lane
    float rut = smoothstep(0.42, 0.10, abs(abs(p.x + (n3.b - 0.5) * 0.6) - 0.95));
    float mid = smoothstep(0.5, 0.15, abs(p.x)) * smoothstep(0.35, 0.6, n1.b + 0.15);
    vec3 track = mix(vec3(0.46, 0.40, 0.31), vec3(0.36, 0.30, 0.22), rut) * (0.86 + 0.3 * n1.r);
    track = mix(track, grass, mid * 0.75);
    vec3 yard = mix(vec3(0.40, 0.34, 0.26), vec3(0.50, 0.46, 0.38), n2.r) * (0.80 + 0.4 * n1.r);
    float dirt = 0.0;
    for (int k = 0; k < 12; k++) {
        vec2 q = abs(p - worn[k].xy) - worn[k].zw;
        dirt = max(dirt, 1.0 - smoothstep(-1.4, 0.8, max(q.x, q.y) + wob * 1.3));
    }
    vec3 c = mix(grass, yard, dirt);
    c = mix(c, track, bare * step(abs(p.y), 330.0));
    vec3 n = normalize(v_normal + vec3((n1.r - 0.5) * 0.3 * fine, 0.0, (n1.g - 0.5) * 0.3 * fine));
    frag = vec4(lit(c, n, v_world, 1.0), 1.0);
}
"""

# A field: a top and four sides to every cell, stood up by how tall its crop is. In the state's texture a cell's red is
# its soil + 4 x what lies on it + 16 if it's been fed, green its crop, blue its height, alpha how far it's grown.
CROP_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
uniform mat4 view, projection;
uniform highp sampler2D state;
uniform sampler2D noise;
uniform vec4 field;                                         // x, z, and its turn's cosine and sine
uniform vec2 size;
uniform highp float time;
uniform float shell, fur, wind;
out highp vec3 v_world;
out highp vec2 v_at;
out vec3 v_normal;
out float v_up;                                             // how far up the crop, 0 to 1
flat out vec4 v_state;
void main() {
    ivec2 cell = ivec2(floor(uv + 0.01));
    float up = step(0.25, fract(uv.x + 0.01)), side = 1.0 - normal.y;
    vec4 me = texelFetch(state, cell, 0);
    float h = me.b * 3.0, y = h;
    vec2 n = vec2(normal.x * field.z - normal.z * field.w, normal.x * field.w + normal.z * field.z);
    if (side > 0.5) {
        ivec2 near = cell + ivec2(sign(n) * step(0.5, abs(n)));
        float o = 0.0;
        if (near.x >= 0 && near.y >= 0 && near.x < int(size.x) && near.y < int(size.y))
            o = texelFetch(state, near, 0).b * 3.0;
        y = up > 0.5 ? h : min(o, h);
    }
    v_up = h > 0.0 ? y / h : 0.0;
    float top = 1.0 - 0.26 * fur * (1.0 - shell);
    y *= top;
    vec3 p = position;
    float gust = textureLod(noise, p.xz * 0.011 + time * vec2(0.031, 0.012), 0.0).r - 0.42;
    p.xz += vec2(0.8, 0.35) * y * (0.10 * gust + 0.018 * sin(time * 2.3 + p.x * 0.9 + p.z * 0.6)) * wind;
    p.y += y;
    v_world = p;
    vec2 d = position.xz - field.xy;
    v_at = vec2(d.x * field.z - d.y * field.w, d.x * field.w + d.y * field.z);
    v_normal = normal;
    v_state = me;
    gl_Position = projection * view * vec4(p, 1.0);
}
"""

CROP_FS = """#version 300 es
precision highp float;
precision highp sampler2DArray;
in highp vec3 v_world;
in highp vec2 v_at;
in vec3 v_normal;
in float v_up;
flat in vec4 v_state;
uniform sampler2DArray tiles;
uniform vec2 size;
uniform float shell, fur, edge;
out vec4 frag;
""" + COMMON + """
vec3 tile(vec2 at, float k) { return texture(tiles, vec3(at, k)).rgb; }
float grain(vec2 at) {                                      // a stalk to every few centimetres, each its own height
    vec2 q = floor(at);
    return fract(sin(dot(q, vec2(12.9898, 78.233))) * 43758.5453);
}
void main() {
    int bits = int(v_state.r * 255.0 + 0.5), crop = int(v_state.g * 255.0 + 0.5);
    int soil = bits & 3, lies = (bits >> 2) & 3;
    float h = v_state.b * 3.0, grown = v_state.a * 1.25, far = distance(eye, v_world);
    vec2 rows = v_at.yx;                                    // the tiles' rows run along the field
    bool side = v_normal.y < 0.5;
    if (shell > 0.0 && (h < 0.02 || side)) discard;
    vec3 c;
    vec3 n2 = texture(noise, v_world.xz * 0.05).rgb;
    float ripe = smoothstep(0.72, 1.0, grown);
    if (lies > 0) {
        vec3 straw = tile(rows * 0.7, 11.0);
        c = lies == 1 ? straw * vec3(1.05, 1.0, 0.86) : lies == 2 ? tile(rows * 0.9, 3.0) * vec3(1.05, 1.02, 0.7)
          : mix(straw, vec3(0.62, 0.63, 0.32), 0.45);
        float g = grain(v_at * vec2(30.0, 3.5));
        c *= mix(0.86, 0.66 + 0.42 * g, clamp(1.3 - far / 40.0, 0.0, 1.0));
        if (shell > 0.0 && grain(v_at * vec2(17.0, 3.0)) < shell * 0.8 + 0.2 * n2.g) discard;
    } else if (crop == 0 || h < 0.05) {
        c = soil == 0 ? tile(rows * 0.5, 0.0) : soil == 1 ? tile(rows * 0.42, 1.0) : soil == 2
          ? tile(rows * 0.8, 2.0) * 1.35 : crop == 6 ? mix(tile(rows * 0.5, 2.0) * 1.3, tile(rows * 0.5, 3.0), 0.5)
          : mix(tile(rows * 0.8, 2.0) * 1.35, tile(rows * 0.5, 12.0), smoothstep(0.02, 0.10, grown));
        c *= 0.85 + 0.3 * n2.g;
        if (shell > 0.0) discard;
    } else {
        float near = clamp(1.4 - far / 60.0, 0.0, 1.0);
        float thick = crop == 5 ? 6.0 : 13.0, g = grain(v_at * thick);
        vec3 green = mix(vec3(0.24, 0.42, 0.13), tile(rows * 0.35, 3.0), 0.7);
        vec3 stem = tile(vec2((v_normal.x * v_normal.x > 0.5 ? v_at.y : v_at.x) * 0.7, 1.0 - v_up), 7.0);
        if (crop == 1) {
            c = side ? mix(stem, tile(vec2((v_at.x + v_at.y) * 0.8, 1.0 - v_up), 5.0), ripe)
                     : mix(green, tile(rows * 0.5, 4.0), ripe);
        } else if (crop == 2) {
            float bloom = smoothstep(0.45, 0.6, grown) * (1.0 - smoothstep(0.82, 0.98, grown));
            c = mix(green * vec3(0.85, 0.95, 0.9), tile(rows * 0.45, 6.0), bloom);
            c = mix(c, tile(rows * 0.5, 4.0) * vec3(0.80, 0.68, 0.52), ripe);
            if (side) c = mix(stem, c, 0.35 + 0.5 * v_up * max(bloom, ripe));
        } else if (crop == 3) {
            vec2 at = vec2(v_at.x / 0.75, v_at.y * 3.4), q = floor(at);          // plants in rows, their leaves out
            float who = grain(at), lean = who * 3.1416, from = distance(fract(at), vec2(0.5));
            vec2 d = (fract(at) - 0.5) * vec2(0.75, 0.29);
            float leaf = min(abs(d.x * sin(lean) - d.y * cos(lean)), 0.02 + abs(d.x * cos(lean) + d.y * sin(lean)));
            c = side ? stem * 0.95 : mix(vec3(0.19, 0.34, 0.11), vec3(0.30, 0.46, 0.18),
                                         mix(0.5, smoothstep(0.09, 0.0, leaf), clamp(1.4 - far / 32.0, 0.0, 1.0)))
                                         * (0.8 + 0.35 * who);
            c = mix(c, vec3(dot(c, vec3(0.6))) * vec3(1.45, 1.18, 0.66) + vec3(0.06, 0.04, 0.0), ripe * 0.85);
            g = leaf < 0.075 - 0.045 * shell ? 1.0 : 0.0;
            if (!side && length(d) < 0.05 && grown > 0.6) { g = 1.0; c = vec3(0.70, 0.58, 0.30); }
        } else if (crop == 4) {
            float bloom = smoothstep(0.55, 0.7, grown);
            vec2 at = v_at * 1.9;
            float who = grain(at + 0.5 * vec2(floor(at.y), 0.0)), wide = 0.30 + 0.20 * who;   // each its own size
            vec2 q = (fract(at) - 0.5) / (2.0 * wide) + 0.5;
            bool head = distance(q, vec2(0.5)) < 0.47 && bloom > 0.0;
            c = side ? stem : head ? mix(green, tile(q, 9.0), bloom) : green * (0.55 + 0.3 * g);
            c = mix(c, c * vec3(0.66, 0.50, 0.36), ripe);
            g = head ? 0.45 + 0.6 * who : g * 0.45;
        } else if (crop == 5) {
            c = tile(rows * 0.55, 10.0) * (side ? 0.6 + 0.5 * v_up : 1.0) * mix(vec3(1.25), vec3(1.3, 1.15, 0.8), ripe);
        } else {
            c = mix(tile(rows * 0.4, 3.0), vec3(0.42, 0.50, 0.22), 0.25 + 0.3 * n2.r)
                * (side ? 0.65 + 0.4 * v_up : 1.0);
        }
        if (shell > 0.0 && g < shell * 0.9 + 0.05) discard;
        c *= mix(1.0, 0.62 + 0.5 * shell + 0.35 * g, near * fur * (side ? 0.0 : 1.0));
        if ((bits & 16) != 0) c *= vec3(0.90, 1.0, 0.86);
        c *= crop == 1 || crop == 2 ? 0.84 : 1.0;
        c *= 0.84 + 0.32 * texture(noise, v_world.xz * 0.011 + time * vec2(0.031, 0.012)).r;
        c *= side ? 0.55 + 0.45 * v_up : 1.0;
    }
    vec3 n = side ? normalize(v_normal + vec3(0.0, 0.8, 0.0)) : vec3(0.0, 1.0, 0.0);
    c *= mix(1.0, 0.72, edge);
    frag = vec4(lit(c, n, v_world, side ? 0.3 : crop > 0 && h > 0.05 ? 0.6 : 0.95), 1.0);
}
"""

HEDGE_FS = """#version 300 es
precision highp float;
in highp vec3 v_world;
in vec3 v_normal;
uniform vec3 leaf;
out vec4 frag;
""" + COMMON + """
void main() {
    vec2 a = vec2(v_world.x + v_world.z, v_world.y * 1.3);
    vec3 n1 = texture(noise, a * 0.53).rgb, n2 = texture(noise, a.yx * 0.19).rgb;
    vec3 q = floor(v_world * 13.0);                          // leaves, each its own shade
    float one = fract(sin(dot(q, vec3(12.9898, 78.233, 37.719))) * 43758.5453);
    one = mix(0.5, one, clamp(1.3 - distance(eye, v_world) / 45.0, 0.0, 1.0));
    vec3 c = leaf * (0.35 + 0.75 * n1.b + 0.40 * one) * (0.75 + 0.5 * n2.r);
    c *= 0.50 + 0.50 * smoothstep(-0.4, 0.9, v_normal.y + n1.r * 0.5);
    frag = vec4(lit(c, normalize(v_normal + (n1 - 0.5) * 1.2), v_world, max(v_normal.y, 0.0)), 1.0);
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
uniform sampler2D sky_a, sky_b;
uniform float sky_k;
out vec4 frag;
void main() {
    vec3 d = normalize(v_dir);
    vec2 at = vec2(atan(d.x, -d.z) / 6.2831853 + 0.5, 1.0 - acos(clamp(d.y, -1.0, 1.0)) / 3.1415927);
    frag = vec4(mix(textureLod(sky_a, at, 0.0).rgb, textureLod(sky_b, at, 0.0).rgb, sky_k), 1.0);
}
"""

TILES = ("stubble", "soil_ploughed", "soil_ridged", "ley_grass", "wheat_top", "wheat_side", "rape_bloom", "green_corn",
         "corn_blade", "sunflower", "beet_leaf", "straw_bed", "soil_drilled")
TALL = np.array([0.0, 0.85, 1.25, 2.3, 1.75, 0.45, 0.42], np.float32)      # each crop, grown
# the season's grass, two shades of it; its hedges; and a tint for its trees
LOOKS = {"spring": ((0.24, 0.38, 0.13), (0.38, 0.46, 0.18), (0.25, 0.40, 0.13), (1.02, 1.08, 0.92)),
         "summer": ((0.27, 0.36, 0.13), (0.45, 0.44, 0.20), (0.19, 0.33, 0.11), (1.0, 1.0, 1.0)),
         "autumn": ((0.31, 0.38, 0.13), (0.48, 0.43, 0.19), (0.38, 0.32, 0.12), (1.45, 0.88, 0.45)),
         "winter": ((0.31, 0.35, 0.20), (0.42, 0.40, 0.27), (0.27, 0.27, 0.17), (0.86, 0.78, 0.70))}
CROP_COLOURS = {"": (150, 120, 80), "wheat": (226, 190, 92), "rape": (240, 220, 60), "maize": (150, 180, 70),
                "sunflower": (250, 180, 40), "beet": (90, 150, 80), "grass": (110, 170, 80), "hay": (190, 190, 100),
                "straw": (226, 200, 120)}
SOILS = ((190, 160, 100), (110, 76, 52), (142, 104, 74), (150, 120, 80))
VIEWS = (("Behind", 9.0, 0.30), ("Further back", 17.0, 0.42), ("From above", 34.0, 1.05), ("From the seat", 0.0, 0.0))


def noise_picture(n=256):
    """Three tiling grey noises, as a picture's red, green and blue."""
    rng = np.random.default_rng(3)
    f = np.hypot(np.fft.fftfreq(n)[:, None], np.fft.fftfreq(n)[None, :]) * n
    out = np.zeros((n, n, 3), np.float32)
    for k, low in enumerate((2.0, 4.0, 14.0)):
        spec = np.fft.fft2(rng.standard_normal((n, n))) / np.maximum(f, low) ** (1.15 if k < 2 else 0.7)
        spec[0, 0] = 0
        x = np.fft.ifft2(spec).real
        out[..., k] = np.clip(0.5 + x / (4.2 * x.std()), 0, 1)
    return out


def tile_array(n=128):
    """The farm atlas's soils and crops, each on its own layer so that it can repeat."""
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


def sky_name(hour, weather):
    if hour < 4.8 or hour >= 20.8:
        return "night"
    if weather != "clear":
        return "overcast"
    return "dawn" if hour < 7.4 else "dusk" if hour >= 18.2 else "day"


class Heavens:
    """The sky as the day goes: each kind is painted on a worker thread as it's needed, and one fades into the next."""

    def __init__(self, name):
        self.made = {name: procgen.Sky(name, 4)}
        self.a = self.b = name
        self.k, self.busy, self.tex = 0.0, None, {}
        self.shader, self.cube = scene.Shader(SKY_VS, SKY_FS), scene.Mesh.cube(2.0)

    def _paint(self, name):
        self.made[name] = procgen.Sky(name, 4)
        self.busy = None

    def step(self, dt, name):
        if self.a == self.b and name != self.b:
            if name in self.made:
                self.b, self.k = name, 0.0
            elif self.busy is None:
                self.busy = threading.Thread(target=self._paint, args=(name,), daemon=True)
                self.busy.start()
        elif self.a != self.b:
            self.k += dt / 6.0
            if self.k >= 1.0:
                self.a, self.k = self.b, 0.0

    def cut(self, name):
        """This sky at once."""
        if name not in self.made:
            self.made[name] = procgen.Sky(name, 4)
        self.a, self.b, self.k = name, name, 0.0

    def night(self):
        return (self.a == "night") * (1 - self.k) + (self.b == "night") * self.k

    def lights(self):
        a, b = (self.made[n].apply(procgen.Lights()) for n in (self.a, self.b))
        for name in ("sun_dir", "sun", "ambient", "fog"):
            setattr(a, name, tuple(p + (q - p) * self.k for p, q in zip(getattr(a, name), getattr(b, name))))
        return a

    def draw(self, r):
        s = self.shader.use()
        rot = np.array(r.camera.view_matrix(), np.float32)
        rot[:3, 3] = 0
        s.set("view_rot", rot)
        s.set("projection", r.camera.projection_matrix(r.aspect))
        for i, n in enumerate((self.a, self.b)):
            if n not in self.tex:
                self.tex[n] = scene.Texture(self.made[n].pixels, mipmaps=False)
            self.tex[n].bind(i)
            s.set("sky_b" if i else "sky_a", i)
        s.set("sky_k", self.k)
        g.glDepthMask(False)
        g.glDepthFunc(g.GL_LEQUAL)
        g.glDisable(g.GL_CULL_FACE)
        self.cube.draw()
        g.glDepthFunc(g.GL_LESS)
        g.glDepthMask(True)
        r.resume()


class Patch:
    """What draws one field: a mesh of its cells, laid over the ground, and their state as a texture."""

    def __init__(self, land, f):
        self.f, self.version = f, -1
        w, h = f.w, f.l
        i, j = np.meshgrid(np.arange(w), np.arange(h))
        i, j = i.ravel(), j.ravel()
        at = np.stack([i, j], 1).astype(np.float32)
        corner = lambda a, b: f.world(i + a - w / 2, j + b - h / 2)  # noqa: E731
        c, s = math.cos(f.turn), math.sin(f.turn)
        pts, nor, uvs, tris, n = [], [], [], [], len(i)

        def face(cs, normal, ups):
            base = sum(len(p) for p in pts)
            for (a, b), up in zip(cs, ups):
                x, z = corner(a, b)
                pts.append(np.stack([x, land.height(x, z) + 0.06, z], 1))
                nor.append(np.tile(normal, (n, 1)))
                uvs.append(at + (0.5 * up, 0.0))
            k = np.arange(n)
            q = [base + m * n + k for m in range(4)]
            tris.append(np.stack([q[0], q[1], q[2], q[0], q[2], q[3]], 1).reshape(-1, 3))
        face(((0, 0), (0, 1), (1, 1), (1, 0)), (0.0, 1.0, 0.0), (0, 0, 0, 0))
        self.flat = 2 * n * 3
        for cs, (u, v) in ((((1, 0), (1, 1)), (1, 0)), (((0, 1), (0, 0)), (-1, 0)), (((1, 1), (0, 1)), (0, 1)),
                           (((0, 0), (1, 0)), (0, -1))):
            a, b = cs
            face((a, a, b, b), (u * c + v * s, 0.0, -u * s + v * c), (0, 1, 1, 0))
        P = np.concatenate(pts).astype(np.float32)
        self.box = P.min(0), P.max(0) + (0, 2.5, 0)
        T = np.concatenate(tris)
        self.mesh = scene.Mesh(P, np.concatenate(nor).astype(np.float32), np.concatenate(uvs).astype(np.float32),
                               indices=T)
        self.tops = scene.Mesh(P[:4 * n], np.concatenate(nor)[:4 * n].astype(np.float32),
                               np.concatenate(uvs)[:4 * n].astype(np.float32), indices=T[:2 * n])
        self.tex = g.glGenTextures(1)
        self.tex = self.tex if isinstance(self.tex, int) else int(self.tex[0])

    def refresh(self):
        f = self.f
        if f.version == self.version:
            return
        new, self.version = self.version < 0, f.version
        grown = np.minimum(f.grown, 1.25)
        tall = TALL[f.crop] * np.clip(np.where(f.crop == F.IDS.index("beet"), grown * 1.6, grown * 1.15), 0, 1)
        tall = np.where(f.lying > 0, 0.13, np.where((f.soil != F.SOWN) | (tall < 0.05), 0.0, tall))
        data = np.stack([f.soil + 4 * f.lying + 16 * (f.fed > 0), f.crop, np.round(tall / 3 * 255),
                         np.round(grown / 1.25 * 255)], -1).astype(np.uint8)
        g.glBindTexture(g.GL_TEXTURE_2D, self.tex)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        data = np.ascontiguousarray(data)
        if new:
            g.glTexImage2D(g.GL_TEXTURE_2D, 0, g.GL_RGBA8, f.w, f.l, 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE, data)
            for what, how in ((g.GL_TEXTURE_MIN_FILTER, g.GL_NEAREST), (g.GL_TEXTURE_MAG_FILTER, g.GL_NEAREST),
                              (g.GL_TEXTURE_WRAP_S, g.GL_CLAMP_TO_EDGE), (g.GL_TEXTURE_WRAP_T, g.GL_CLAMP_TO_EDGE)):
                g.glTexParameteri(g.GL_TEXTURE_2D, what, how)
        else:
            g.glTexSubImage2D(g.GL_TEXTURE_2D, 0, 0, 0, f.w, f.l, g.GL_RGBA, g.GL_UNSIGNED_BYTE, data)


class Country:
    """The land as it's drawn: the ground, the fields, the hedges, the trees and the buildings."""

    shaders = None

    def __init__(self, farm):
        self.farm, self.land = farm, farm.land
        if Country.shaders is None:
            Country.shaders = {"ground": scene.Shader(LAND_VS, GROUND_FS), "crop": scene.Shader(CROP_VS, CROP_FS),
                               "hedge": scene.Shader(LAND_VS, HEDGE_FS)}
            Country.noise, Country.tiles = scene.Texture(noise_picture()), tile_array()
        L = self.land
        self.worn = [(40.0, -5.0, 36.0, 17.0), (12.0, -145.0, 11.0, 13.0), (16.0, 12.0, 12.0, 6.0)]
        for f in L.fields:
            x, z = L.gate(f, 7.5)
            self.worn.append((x, z, 6.5, 3.2))
        self.worn += [(9999.0, 0.0, 1.0, 1.0)] * (12 - len(self.worn))
        self.patches, self.scenery, self.trees = [], [], []

    def grounds(self):
        inner = np.arange(-184.0, 184.1, 4.0)
        out = np.array([200, 225, 260, 310, 380, 480], float)
        xs = np.concatenate([-out[::-1], inner, out])
        X, Z = np.meshgrid(xs, xs)
        H = self.land.height(X, Z)
        gx, gz = np.gradient(H, xs, axis=1), np.gradient(H, xs, axis=0)
        n = np.stack([-gx, np.ones_like(H), -gz], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        w = len(xs)
        a = (np.arange(w - 1)[:, None] * w + np.arange(w - 1)[None, :]).ravel()
        tris = np.stack([a, a + w + 1, a + 1, a, a + w, a + w + 1], 1).reshape(-1, 3)
        self.ground = scene.Mesh(np.stack([X, H, Z], -1).reshape(-1, 3), n.reshape(-1, 3), indices=tris)

    def hedgerows(self):
        """Round-topped, bushy and not quite straight."""
        rng = np.random.default_rng(self.land.seed)
        ring = np.array([(0.58, 0.0), (0.72, 0.4), (0.72, 0.85), (0.6, 1.25), (0.28, 1.5), (0.0, 1.55), (-0.28, 1.5),
                         (-0.6, 1.25), (-0.72, 0.85), (-0.72, 0.4), (-0.58, 0.0)])
        P, N, T, base, m = [], [], [], 0, len(ring)
        for (x0, z0), (x1, z1) in self.land.hedges:
            far = math.dist((x0, z0), (x1, z1))
            n = max(3, round(far / 0.55))
            way = np.array((x1 - x0, z1 - z0)) / far
            k = np.linspace(0, 1, n + 1)
            bumps = np.convolve(rng.uniform(-1, 1, n + 5), np.ones(5) / 5, "valid")[:, None]
            size = rng.uniform(0.78, 1.22, (n + 1, m)) * (1 + 0.45 * bumps)
            size *= np.clip(np.minimum(k, 1 - k) * far / 0.8, 0.35, 1)[:, None]
            across, up = ring[None, :, 0] * size, ring[None, :, 1] * size
            along = k[:, None] * far + rng.uniform(-0.2, 0.2, (n + 1, m))
            x, z = x0 + way[0] * along + way[1] * across, z0 + way[1] * along - way[0] * across
            p = np.stack([x, self.land.height(x, z) - 0.05 + up, z], -1)
            q = np.stack([way[1] * ring[:, 0], ring[:, 1] - 0.65, -way[0] * ring[:, 0]], -1)
            P.append(p.reshape(-1, 3))
            N.append(np.tile(q / np.linalg.norm(q, axis=1, keepdims=True), (n + 1, 1)))
            a = (base + np.arange(n)[:, None] * m + np.arange(m - 1)[None, :]).ravel()
            T.append(np.stack([a, a + m, a + m + 1, a, a + m + 1, a + 1], 1).reshape(-1, 3))
            base += len(P[-1])
        self.hedge = scene.Mesh(np.concatenate(P).astype(np.float32), np.concatenate(N).astype(np.float32),
                                indices=np.concatenate(T))

    def build(self):
        """The things that take a while: a generator for the loading screen."""
        yield 0.0, "Rolling out the hills"
        self.grounds()
        yield 0.08, "Laying the hedges"
        self.hedgerows()
        for n, f in enumerate(self.land.fields):
            yield 0.12 + 0.03 * n, f"Pacing out {f.title}"
            self.patches.append(Patch(self.land, f))
        spots, kinds, L = {}, {}, self.land
        for asset, variant, x, z, turn, size in L.props:
            m = procgen.yaw_matrix(x, float(L.height(x, z)) - (0.1 if "tree" in asset else 0.02), z, turn, size)
            if "tree" in asset:
                spots.setdefault((x > 0, int((z + 400) // 130)), {}).setdefault((asset, variant, hash((x, z)) % 2),
                                                                             []).append(m)
            else:
                kinds.setdefault((asset, variant, 1), []).append(m)
        fence, ends = procgen.build("town/farm_fence", "board", 1), []
        x, z, w, h = L.paddock
        step = (fence.meta.get("sockets") or {}).get("end_b", {}).get("pos", (2.4, 0, 0))[0]
        for (x0, z0), (x1, z1) in (((x - w / 2, z - h / 2), (x + w / 2, z - h / 2)),
                                   ((x + w / 2, z - h / 2), (x + w / 2, z + h / 2)),
                                   ((x + w / 2, z + h / 2), (x - w / 2, z + h / 2)),
                                   ((x - w / 2, z + h / 2), (x - w / 2, z - h / 2))):
            far = math.dist((x0, z0), (x1, z1))
            for k in range(round(far / step)):
                q = k * step / far
                px, pz = x0 + (x1 - x0) * q, z0 + (z1 - z0) * q
                ends.append(procgen.yaw_matrix(px, float(L.height(px, pz)), pz,
                                               math.degrees(math.atan2(-(z1 - z0), x1 - x0))))
        yield 0.36, "Raising the barn"
        self.scenery.append(procgen.Static.many([(procgen.build(*k), ms) for k, ms in kinds.items()] + [(fence, ends)]))
        for n, group in enumerate(spots.values()):
            yield 0.45 + 0.25 * n / len(spots), "Planting trees"
            self.trees.append(procgen.Static.many([(procgen.build(*k), ms) for k, ms in group.items()]))

    def common(self, s, r, t, around):
        L = r.lights
        for name, v in (("view", r.camera.view_matrix()), ("projection", r.camera.projection_matrix(r.aspect)),
                        ("light_dir", L.sun_dir), ("light_color", L.sun), ("ambient", L.ambient),
                        ("eye", r.camera.position), ("fog_color", L.fog), ("fog_near", L.fog_near),
                        ("fog_far", L.fog_far or 1e9), ("time", t), ("noise", 0), *around.items()):
            s.set(name, v)
        self.noise.bind(0)

    def draw(self, r, t, look, around, seen):
        """The ground, the hedges and the crops. look: a season's colours. seen(low, high): whether a box is in view."""
        g.glEnable(g.GL_CULL_FACE)
        s = self.shaders["ground"].use()
        self.common(s, r, t, around)
        s.set("grass_a", look[0])
        s.set("grass_b", look[1])
        for k, v in enumerate(self.worn):
            s.set(f"worn[{k}]", v)
        self.ground.draw()
        s = self.shaders["hedge"].use()
        self.common(s, r, t, around)
        s.set("leaf", look[2])
        g.glDisable(g.GL_CULL_FACE)
        self.hedge.draw()
        s = self.shaders["crop"].use()
        self.common(s, r, t, around)
        s.set("wind", 1.0 + around["wet"])
        g.glUniform1i(s.uniforms["tiles"][0], 2)
        s.set("state", 1)
        g.glActiveTexture(g.GL_TEXTURE0 + 2)
        g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, self.tiles)
        eye = np.asarray(r.camera.position)
        for p in self.patches:
            g.glActiveTexture(g.GL_TEXTURE0 + 1)
            p.refresh()
            if not seen(*p.box):
                continue
            f = p.f
            g.glBindTexture(g.GL_TEXTURE_2D, p.tex)
            s.set("field", (f.x, f.z, math.cos(f.turn), math.sin(f.turn)))
            s.set("size", (float(f.w), float(f.l)))
            s.set("edge", 0.0 if f.owned else 0.35)
            near = np.linalg.norm(np.clip(eye, *p.box) - eye)
            fur = float(np.clip((95 - near) / 35, 0, 1))
            s.set("fur", fur)
            s.set("shell", 0.0)
            p.mesh.draw()
            if fur > 0 and (f.grown > 0.15).any() or (f.lying > 0).any():
                for k in (0.4, 0.7, 1.0):
                    s.set("shell", k)
                    p.tops.draw()
        g.glActiveTexture(g.GL_TEXTURE0)
        r.resume()


def dot_sheet():
    """A soft dot and a ring, for shadows and marks on the ground."""
    n = 64
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    d = np.hypot((x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1)
    out = []
    for a in (np.clip(1.25 - 1.25 * d, 0, 1) ** 0.8, np.clip(1 - np.abs(d - 0.85) / 0.10, 0, 1)):
        im = np.full((n, n, 4), 255, np.uint8)
        im[..., 3] = (a * 255).astype(np.uint8)
        out.append(im)
    return procgen.SpriteSheet(out)


def heap_mesh():
    """A mound a metre each way, to be scaled: grain in a trailer."""
    k = np.linspace(-0.5, 0.5, 9)
    X, Z = np.meshgrid(k, k)
    H = np.cos(X * 2.7) * np.cos(Z * 2.7) * 0.5 + np.random.default_rng(2).uniform(-0.05, 0.05, X.shape)
    P = np.stack([X, H, Z], -1).reshape(-1, 3)
    n = np.stack([2 * X, np.full_like(H, 1.4), 2 * Z], -1).reshape(-1, 3)
    a = (np.arange(8)[:, None] * 9 + np.arange(8)[None, :]).ravel()
    tris = np.stack([a, a + 10, a + 1, a, a + 9, a + 10], 1).reshape(-1, 3)
    return scene.Mesh(P.astype(np.float32), (n / np.linalg.norm(n, axis=1, keepdims=True)).astype(np.float32),
                      np.stack([X * 2, Z * 2], -1).reshape(-1, 2).astype(np.float32), indices=tris)


def clock(hour):
    return f"{int(hour) % 24:02d}:{int(hour * 60) % 60 // 10}0"


def money(n):
    return f"{round(n):,}"


def much(what, n):
    return f"{n:.1f} t of {F.CROPS[what].title.lower()}" if what in F.CROPS else f"{int(n)} bales of {what}"


# --------------------------------------------------------------------------- the farm on the screen

class FarmView:
    """A farm on the screen (see the module doc). state: "play", "menu" (the farm's pages are open) or "night"."""

    WHO = ("Wilf Harrowby", "elder", 9)         # the neighbour on the radio: a name, a voice and its seed
    SAYS = SAYS

    def __init__(self, view, ctl, own=None):
        """ctl: the view's controls.Controls. own(region): called with everything put on the touch layer."""
        self.gl, self.ctl, self.state = view, ctl, "play"
        pad, own = touch.layer(view), own or (lambda region: region)
        self.btn = {name: own(pad.button(area, name=label)) for name, (area, label) in BUTTONS.items()}
        self.stick = own(pad.stick((0.0, 0.42, 0.34, 1.0)))
        self.look = own(pad.drag((0.0, 0.0, 1.0, 1.0)))
        self.hiring = self.shop = True          # whether there are hands to hire, and machines and land to buy
        self.shared, self.live = None, False    # a farm_together.Shared; and whether it goes on under the menu
        self.goal = ""                          # a line under the date: what it's all for
        self.farm = self.country = self.wilf = None
        self.radio = talk.Radio(gap=22.0, priority=PRIORITY)
        self.speak = self.straight = True
        self.cam = scene.Camera(fov=58, near=0.25, far=900)
        self.t, self.view, self.yaw, self.pitch, self.behind = 0.0, 0, 0.0, 0.0, 0.0
        self.eye = None
        self.rigs, self.spin, self.move = {}, {}, {}
        self.msg, self.msg_t, self.news = "", 0.0, []
        self.fade, self.rain, self.snow = 0.0, 0.0, 0.0
        self.loops, self.tune, self.tab = {}, None, None
        self.dusty, self.advice, self.advice_t = 0.0, ("", None), 0.0
        self.sleeping, self.pick, self.kinds = None, None, set()
        self.throttle = self.steer = 0.0
        self.fast = False
        self.bales, self.baled = None, None

    # -- what a game says

    def did(self, what, n=None):
        """Something worth an award: "furrow", "harvest", "hay", "years", "rich" and "combine", or with a number,
        "hands", "orders", "kinds", "tonnes", "fields" and "herd"."""

    def happened(self, e):
        """One of farm.pop_events()' events, once it's been seen to."""

    def save(self):
        """A good moment to save."""

    def leaving(self):
        """Buttons for the bottom of the farm's options: ways out."""

    @property
    def high(self):
        return max(1, self.gl.winfo_height())

    # -- coming to the farm

    def lay_out(self, farm):
        """Makes everything: a generator, for procgen.Loader. Then arrive()."""
        self.farm = farm
        if self.wilf is None:
            _, voice, seed = self.WHO
            self.wilf = voices.Barks(voices.voice(voice, seed), voices.Language(5, style="soft"), self.SAYS, False,
                                     MOODS, seed)
        self.country = Country(self.farm)
        yield from self.country.build()
        yield 0.72, "Painting the sky"
        self.heavens = Heavens(sky_name(self.farm.hour, self.farm.weather()[0]))
        if not hasattr(self, "sheet"):
            self.sheet, self.fx, self.heap = dot_sheet(), procgen.Effects(), heap_mesh()
            paint = lambda n: np.asarray(texgen.painter_for(n)(64, np.random.default_rng(5)))[..., :3]  # noqa: E731
            self.grain = {k: scene.Texture(np.clip(paint(n), 0, 255).astype(np.uint8))
                          for k, n in (("wheat", "grain_heap"), ("maize", "maize_heap"), ("beet", "root_heap"))}
        names = {u.name for u in self.farm.units.values()}
        for n, name in enumerate(sorted(names)):
            yield 0.76 + 0.14 * n / len(names), "Starting the tractor"
            self.rig(name)
        yield 0.9, "Waking the cows"
        self.cow = self.thing("work/animal", "dappled_cow")
        self.driver = self.thing("characters/farm", "driver")
        self.helper = self.thing("characters/farm", "farmer")
        self.bale_models = {k: procgen.build("farming/produce", "round_bale", n)
                            for n, k in enumerate(("hay", "straw"))}
        for name in ("ui_click", "coin", "coupling", "lever", "harvest", "pour"):
            procgen.sound(name)
        self.falling = {k: procgen.Weather(k, box=(34.0, 16.0, 34.0), limit=900) for k in ("rain", "snow")}
        yield 1.0, "Ready"

    def thing(self, asset, variant, seed=1, **params):
        k = (asset, variant, seed, tuple(params.items()))
        if k not in self.rigs:
            self.rigs[k] = procgen.Rig(procgen.build(asset, variant, seed, **params))
        return self.rigs[k]

    def rig(self, name):
        M = F.MACHINES[name]
        params = {"loaded": False} if name in ("trailer", "bale_trailer") else {}
        paint = {"classic": "farm_blue", "plough": "farm_blue", "articulated": "farm_red", "combine": "farm_red",
                 "row_crop": "farm_cream"}.get(name)
        if paint and M.kind != "harvester":
            params["paint"] = paint
        return self.thing(M.asset, M.variant, 3, **params)

    def arrive(self):
        self.state, self.fade, self.eye = "play", 1.0, None
        self.heavens.cut(sky_name(self.farm.hour, self.farm.weather()[0]))
        self.snow = 1.0 if self.farm.season == "winter" and self.farm.weather()[0] == "snow" else 0.0
        self.bales = self.baled = None
        self.look.take()
        self.start_sounds()
        if self.farm.days == 0 and self.farm.hour < 8:
            self.talk("hello")

    def start_sounds(self):
        if self.tune is None:
            self.tune = procgen.Music("village", 11, volume=0.08)
        self.loops = {"amb": procgen.play("amb_farm", 0.3, loop=True),
                      "engine": procgen.play("engine_truck", 0.0, 0.6, loop=True),
                      "work": procgen.play("harvest", 0.0, 0.7, loop=True),
                      "rain": procgen.play("amb_rain", 0.0, loop=True)}

    def stop_sounds(self):
        self.radio.stop()
        rumble.stop()
        for s in (self.tune, *self.loops.values()):
            if s is not None:
                s.stop()
        self.tune, self.loops = None, {}

    def say(self, text, seconds=2.6):
        self.msg, self.msg_t = text, seconds

    def note(self, text, good=True):
        """A line in the list of what's just happened."""
        self.news.append([text, 6.0, good])
        self.news = self.news[-5:]

    def talk(self, event, **words):
        self.radio.mode = "speak" if self.speak else "text"
        self.radio.say(self.wilf, event, self.WHO[0], **words)

    @property
    def me(self):
        return self.farm.units[self.farm.at]

    # -- driving

    def hands(self, dt):
        """What the player does: sets throttle and steer, and does what the buttons say."""
        farm, u = self.farm, self.me
        dx, dy = self.ctl.look(self.look)
        k = 3.0 / max(300.0, self.high)
        self.yaw -= dx * k
        self.pitch = max(-0.35, min(0.7, self.pitch + dy * k * 0.7))
        if abs(u.v) > 1.0 and not self.look.held and not dx:         # the view comes round behind again
            self.yaw -= F.turned(self.yaw) * min(1.0, dt * 0.8)
            self.pitch -= self.pitch * min(1.0, dt * 0.5)
        go = self.ctl.axis(("s", "down"), ("w", "up")) + self.btn["go"].held - self.btn["back"].held
        turn = self.ctl.axis(("a", "left"), ("d", "right"))
        sx, sy = self.stick.value
        if self.stick.held:
            turn = math.copysign(abs(sx) ** 1.4, sx)
        pads = self.ctl.pads
        if pads.active:
            sx = pads.state.stick("l")[0]
            turn = math.copysign(abs(sx) ** 1.4, sx) or turn
            go = go or pads.state.axes["rt"] - pads.state.axes["lt"]
        if u.hand is None:
            self.throttle = max(-1.0, min(1.0, go))
            tool = farm.units.get(u.towing)
            if not turn and self.straight and u.on and (u.kind.job or tool is not None):
                turn = farm.keep_straight(u)
            self.steer = max(-1.0, min(1.0, turn))
        else:
            self.throttle = self.steer = 0.0
            if abs(go) + abs(turn) > 0.5:
                self.say("Somebody else is driving: take over with HAND" if self.ctl.touch else
                         f"Somebody else is driving: {self.ctl.prompt('h', 'H')} to take over", 1.5)
        self.fast = ("t" in self.ctl.held or self.btn["fast"].held) and not self.live
        if "space" in self.ctl.tapped or self.btn["work"].pressed:
            self.work()
        if "f" in self.ctl.tapped or self.btn["hitch"].pressed:
            self.hitch()
        if "h" in self.ctl.tapped or self.btn["hand"].pressed:
            self.hand()
        if "q" in self.ctl.tapped or self.btn["seed"].pressed:
            self.next_seed()
        if "tab" in self.ctl.tapped or self.btn["next"].pressed:
            self.next_machine()
        if "v" in self.ctl.tapped or self.btn["view"].pressed:
            self.view = (self.view + 1) % len(VIEWS)
            self.eye = None
            self.say(VIEWS[self.view][0], 1.2)
        if "b" in self.ctl.tapped:
            procgen.play("honk", 0.5, 0.75)

    def work(self):
        u = self.me
        tool = self.farm.units.get(u.towing)
        if u.hand is not None:
            return self.say("Somebody else is driving", 1.5)
        if tool is None and u.kind.job != "reap":
            return self.say("Nothing's hitched on", 1.5)
        u.on = not u.on
        procgen.play("lever", 0.4, 1.0 if u.on else 0.85)
        rumble.play("tap")
        load = tool if tool is not None else u
        if u.on and load.load > 0 and load.kind.kind != "tool" and load.kind.job not in ("bales", "reap"):
            at = self.farm.spot(*load.point(-3.0))
            if not at:
                u.on = False
                self.say("Take it to the store in the yard, or to the merchant down the lane")

    def hitch(self):
        farm, u = self.farm, self.me
        if u.towing:
            tool = farm.unhitch(u)
            self.say(f"{tool.kind.title} unhitched", 1.5)
        elif farm.near(u) is not None:
            farm.hitch(farm.near(u), u)
        else:
            self.say("Back up to something to hitch it on, or have it fetched from the FARM menu"
                     if u.kind.kind == "tractor" else "That drives by itself", 2.6)

    def hand(self):
        farm, u = self.farm, self.me
        if u.hand is not None:
            farm.dismiss(u)
            return self.say("You've taken over")
        if not self.hiring:
            return self.say("There's nobody to hire: it's all yours", 2.0)
        f = farm.field_at(u.x, u.z, 14)
        if f is None or not f.owned:
            return self.say("Drive into one of your own fields to put a hand to work there", 3.0)
        if farm.hire(u, f) is None:
            tool = farm.units.get(u.towing)
            what = "with nothing hitched on" if tool is None and u.kind.job != "reap" else f"here with the " \
                f"{(tool or u).kind.title.lower()}"
            return self.say(f"There's nothing to do {what}", 2.6)
        procgen.play("ui_confirm", 0.4)
        at = sum(1 for q in farm.units.values() if q.hand)
        self.did("hands", at)
        self.say(f"A hand takes over in {f.title}, for {F.WAGE:.0f} coins an hour. "
                 f"{'NEXT' if self.ctl.touch else self.ctl.prompt('tab', 'Tab')}: another machine", 4.0)

    def seeds(self):
        """The drill or planter that's on, and what it can sow."""
        t = self.farm.units.get(self.me.towing)
        if t is None or t.kind.job != "sow":
            return None
        return t, self.farm.sows(t) or [t.seed]

    def next_seed(self):
        s = self.seeds()
        if s is None:
            return self.say("There's no drill or planter on", 1.5)
        tool, all_ = s
        tool.seed = all_[(all_.index(tool.seed) + 1) % len(all_)] if tool.seed in all_ else all_[0]
        procgen.play("ui_click", 0.4)
        c = F.CROPS[tool.seed]
        now = "" if self.farm.season in c.seasons else f": not until {c.seasons[0]}"
        self.say(c.title + now, 1.8)

    def next_machine(self):
        taken = self.farm.others.values()
        ids = [u.id for u in self.farm.units.values() if u.drives and u.id not in taken]
        self.take(ids[(ids.index(self.farm.at) + 1) % len(ids)] if self.farm.at in ids else ids[0])

    def take(self, uid):
        """Into another machine."""
        if uid == self.farm.at:
            return self.say(self.me.kind.title, 1.8)
        got = self.farm.board(uid)
        if got:
            self.sat_down()
        elif got is False:
            self.say("Somebody's in that one", 1.8)

    def sat_down(self):
        """We're in another machine now."""
        self.eye, self.yaw, self.fade = None, 0.0, 0.7
        procgen.play("door_slam", 0.3)
        self.say(self.me.kind.title, 1.8)

    def ground(self, x, z):
        return float(self.farm.land.height(x, z))

    # -- what has happened

    def events(self):
        farm, C = self.farm, F.CROPS
        for e in farm.pop_events():
            kind, u = e[0], e[1] if len(e) > 1 else None
            mine = u is self.me or getattr(u, "by", None) == farm.at if isinstance(u, F.Unit) else True
            if kind == "worked":
                f, job = e[1], e[2]
                self.note(f"{f.title}: all {F.JOBS[job]}")
                procgen.play("craft_done", 0.45)
                self.talk("worked")
                badge = {"plough": "furrow", "cultivate": "furrow", "reap": "harvest"}.get(job)
                if badge:
                    self.did(badge)
            elif kind == "done":
                self.note(f"{e[2].title}: {e[1].kind.title.lower()} "
                          + ("finished" if e[3] == "finished" else "stopped"))
                if u is not self.me:
                    procgen.play("ui_confirm", 0.35)
            elif kind in ("hitched", "dropped"):
                procgen.play("coupling", 0.4, 1.0 if kind == "hitched" else 0.8)
                rumble.play("tap")
                if kind == "hitched" and mine:
                    self.say(f"{e[2].kind.title}: {e[2].kind.note}", 3.4)
            elif kind == "bale":
                procgen.play("piece_tap", 0.4, 0.6)
                if e[2] == "hay":
                    self.did("hay")
            elif kind == "loaded":
                procgen.play("piece_tap", 0.35, 0.8)
            elif kind == "tipped":
                _, u, at, what, coins = e
                if at == "merchant":
                    self.note(f"Sold: {money(coins)} coins for the {what if what not in C else C[what].title.lower()}")
                    procgen.play("coin", 0.5)
                    self.talk("tipped")
                    self.sold(what)
                else:
                    self.note(f"Into the {at}: {much(what, farm.store.get(what, 0))} there now")
                self.save()
            elif kind == "order":
                o = e[1]
                self.note(f"{o['who'][0].upper()}{o['who'][1:]} is delighted, and adds {o['thanks']} coins")
                procgen.play("quest_complete", 0.5)
                self.talk("order")
                self.did("orders", farm.tally["orders"])
            elif kind == "late":
                self.note(f"{e[1]['who'][0].upper()}{e[1]['who'][1:]} gave up waiting", False)
                self.talk("late")
            elif kind == "day":
                if e[1]:
                    self.note(f"Machines on hire: {e[1]} coins", False)
                if e[2]:
                    self.note(f"Milk: {e[2]} coins")
                    procgen.play("moo", 0.3)
            elif kind == "season":
                self.say(f"{e[1].title()}", 3.5)
                self.talk("winter" if e[1] == "winter" else "season", season=e[1].title())
                if farm.days >= 4 * F.SEASON:
                    self.did("years")
            elif kind == "full":
                if mine or u.hand:
                    self.note(f"{u.kind.title}: full", False)
                    self.talk("full")
            elif kind == "bump":
                rumble.play("jolt", min(1.0, e[2] / 8))
                procgen.play("bump", 0.4)
                if e[2] > 5:
                    self.talk("bump")
            elif kind in ("season_no", "unripe", "wrong", "wet", "damp", "not ready", "poor", "not yours", "short"):
                if mine:
                    self.warn(kind, e)
            if kind == "season" and e[1] in C:
                self.warn("season_no", e)
            if self.shared is not None:
                self.shared.happened(e)
            self.happened(e)

    def warn(self, kind, e):
        text = {"season_no": lambda: f"{F.CROPS[e[1]].title} can't be sown in {self.farm.season}",
                "unripe": lambda: "Not ripe yet", "wrong": lambda: "This machine doesn't cut that",
                "wet": lambda: "Too wet to cut: wait for the rain to stop",
                "damp": lambda: "Still damp: it wants longer to dry", "not ready": lambda: "Plough and harrow it first",
                "poor": lambda: "You can't afford the seed or the fertiliser", "short": lambda: "Too short to mow",
                "not yours": lambda: f"{e[1].title} isn't yours: you could buy it"}[kind]()
        self.say(text, 2.6)
        self.talk(kind)

    def sold(self, what):
        """Keeps count of what's been sold, for the awards."""
        if what in F.CROPS:
            self.kinds.add(what)
        self.did("kinds", len(self.kinds))
        self.did("tonnes", int(self.farm.tally["tonnes"]))

    # -- time

    def step(self, dt):
        farm, n = self.farm, 6 if self.fast else 1
        was = farm.season
        for _ in range(n):
            farm.step(dt, self.throttle, self.steer)
        self.events()
        self.advice_t -= dt
        if self.advice_t <= 0 or farm.season != was:
            self.advice, self.advice_t = farm.advice(), 1.5
            if self.advice[1] is not None and "is ripe" in self.advice[0]:
                self.talk("ripe")
        if farm.raining and self.rain < 0.05:
            self.talk("rain")
        if farm.coins >= 10000:
            self.did("rich")
        if farm.hour >= 22 and self.msg_t < 0 and int(self.t) % 40 == 0 \
                and not any(u.hand for u in farm.units.values()):
            self.say("It's late: sleep till morning, from the FARM menu", 3.0)

    def sleep(self, days=1):
        if self.shared is not None:
            self.shared.sleep(days)
        else:
            self.turn_in(days)

    def turn_in(self, days=1, until=None):
        """It's night. until: a generator to wait for, that gives False while it's dark, in place of the farm's own."""
        self.state, self.sleeping = "night", self.farm.night(days) if until is None else until
        self.throttle = self.steer = 0.0
        self.t_night = 0.0

    def night(self, dt):
        """The night goes by, a slice of it to a frame."""
        import time
        self.t_night += dt
        self.fade = min(1.0, self.t_night * 1.8)
        end = time.monotonic() + 0.02
        for n in range(400):
            got = next(self.sleeping, True)
            if got:
                self.sleeping = None
            if got is not None:
                break
            if time.monotonic() > end:
                break
        if self.sleeping is None:
            self.events()
            self.save()
            self.state, self.eye, self.advice_t = "play", None, 0.0
            self.heavens.cut(sky_name(self.farm.hour, self.farm.weather()[0]))
            self.look.take()
            if self.farm.season != "winter":
                self.snow = 0.0
            kind, a, _ = self.farm.weather()
            text = {"clear": "a clear day", "cloud": "a grey day", "rain": f"rain from {clock(a)}",
                    "snow": f"snow from {clock(a)}"}[kind]
            self.say(f"{self.farm.date()[0].upper()}{self.farm.date()[1:]}: {text}", 4.0)
            procgen.play("squawk", 0.2, 0.8)

    # -- drawing

    def aim_camera(self, f, dt):
        u = self.me
        name, far, tilt = VIEWS[self.view]
        tall = f.height > f.width
        y = self.ground(u.x, u.z)
        self.cam.fov = 58 + (12 if tall else 0)
        if not far:                                             # at the wheel
            sock = self.rig(u.name).model.meta["sockets"]["rider"]["pos"]
            up = sock[1] + 0.78
            x, z = u.point(sock[2] + 0.1, sock[0])
            a, p = u.yaw + self.yaw, -0.16 - self.pitch
            m = np.array((x, y + up, z))
            way = np.array((math.sin(a) * math.cos(p), math.sin(p), math.cos(a) * math.cos(p)))
            self.cam.fov += 10
            eye, to = m, m + way * 10
        else:
            back = 7.0 if u.towing and self.farm.units[u.towing].kind.wheels else 0.0
            a, p = u.yaw + self.yaw, tilt + self.pitch
            far = (far + back + (0 if u.kind.kind == "tractor" else 3.0)) * (1.15 if tall else 1.0)
            on = 1.5 if far < 30 else 0.0
            to = np.array((u.x + math.sin(u.yaw) * on, y + 1.5, u.z + math.cos(u.yaw) * on))
            eye = to - np.array((math.sin(a) * math.cos(p), -math.sin(p), math.cos(a) * math.cos(p))) * far
            eye[1] = max(eye[1], self.ground(eye[0], eye[2]) + 1.0)
        if self.eye is None or not far or np.linalg.norm(eye - self.eye) > 60:
            self.eye = eye
        else:
            self.eye = self.eye + (eye - self.eye) * min(1.0, dt * 7.0)
        self.cam.position, self.cam.target = self.eye.astype(np.float32), to.astype(np.float32)
        d = to - self.eye
        self.ahead = d / max(1e-6, np.linalg.norm(d))

    def seen(self, low, high):
        """Whether a box is, or might be, in view."""
        low, high = np.asarray(low), np.asarray(high)
        c, half = (low + high) / 2 - self.eye, np.linalg.norm(high - low) / 2
        along = float(c @ self.ahead)
        if along < -half:
            return False
        off = math.sqrt(max(0.0, float(c @ c) - along * along))
        return off < half * 1.6 + max(0.0, along) * 1.55

    def stand(self, x, z, yaw, lift=0.0, long=1.4, wide=0.9, pivot=0.0):
        """Where a machine is, laid to the ground under it. pivot: it's held at its hitch, that high."""
        s, c = math.sin(yaw), math.cos(yaw)
        G = self.ground
        if pivot:                                               # from the hitch back to its wheels
            y0, y1 = G(x, z), G(x - s * long, z - c * long)
            fwd = np.array((s * long, y0 - y1, c * long))
            y = y0
        else:
            a, b = G(x + s * long, z + c * long), G(x - s * long, z - c * long)
            fwd = np.array((s * 2 * long, a - b, c * 2 * long))
            y = (a + b) / 2
        fwd /= np.linalg.norm(fwd)
        side = np.array((c * 2 * wide, G(x + c * wide, z - s * wide) - G(x - c * wide, z + s * wide), -s * 2 * wide))
        side /= np.linalg.norm(side)
        up = np.cross(fwd, side)
        m = np.eye(4, dtype=np.float32)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = side, up / np.linalg.norm(up), fwd, (x, y + lift, z)
        return m

    def ease(self, key, to, dt, rate):
        v = self.move.get(key, to)
        v += max(-rate * dt, min(rate * dt, to - v))
        self.move[key] = v
        return v

    def draw_unit(self, r, u, dt):
        farm, M = self.farm, u.kind
        rig = self.rig(u.name)
        meta = rig.model.meta
        by = farm.units.get(u.by)
        v = u.v if by is None else by.v
        roll = self.spin[u.id] = (self.spin.get(u.id, 0.0) + v * dt) % 1000.0
        on = u.on if by is None else by.on
        joints, lift = {}, 0.0
        if M.kind == "tool" and not M.wheels:
            lift = self.ease((u.id, "lift"), 0.5 if by is not None and not by.on else 0.0, dt, 0.7)
        m = self.stand(u.x, u.z, u.yaw, lift, M.wheels or 1.4, pivot=0.55 if by is not None and M.wheels else 0.0)
        steer = -u.steer * M.lock
        for j in meta.get("joints", ()):
            p, role, (lo, hi) = j["part"], j.get("role"), j["range"]
            if role == "steer" or p == "front" and u.name == "articulated":
                joints[p] = steer * (-1 if "rear" in p or "axle2" in p else 1)
            elif role == "wheel" or "wheel" in p or p.startswith(("rear_", "front_", "axle")):
                part = rig.model.parts[p]
                high = part.offset[1] or rig.model.parts[part.parent].offset[1]
                joints[p] = roll / max(0.2, high)
            elif role == "work" and lo != hi:
                want = lo if u.pouring > 0 else hi
                if u.name == "baler":
                    want = hi if self.move.get((u.id, "drop"), 0) > 0 else lo
                joints[p] = self.ease((u.id, p), want, dt, 0.9 * abs(hi - lo))
            elif j.get("spin") and on and u.v + abs(v) > 0.1:
                joints[p] = (self.t * j["spin"] * 3) % math.tau
            elif p == "header":
                joints[p] = self.ease((u.id, p), hi if on else lo, dt, 0.3)
        rig.draw(r, m, joints=joints)
        load = u.load / M.hold if M.hold else 0.0
        if u.name in ("trailer", "chaser") and load > 0.01:
            tex = self.grain["maize" if u.crop == "maize" else "beet" if u.crop == "beet" else "wheat"]
            tint = {"rape": (0.35, 0.28, 0.24, 1), "sunflower": (0.45, 0.42, 0.40, 1)}.get(u.crop, (1, 1, 1, 1))
            if u.name == "trailer":
                mats = rig.matrices(joints=joints)
                h = m @ mats["bed"] @ scene.translate(0, 0.12 + 1.0 * load, 2.3) @ scene.scale(2.1, 0.75 * load, 4.4)
            else:
                h = m @ scene.translate(0, 1.5 + 1.15 * load, -3.8) @ scene.scale(1.6 + load, 0.8, 3.0 + 1.1 * load)
            r.draw(self.heap, h, tex, tint)
        elif u.name == "bale_trailer":
            bale = self.thing("farming/produce", "round_bale", 0 if u.crop == "hay" else 1)
            for n in range(int(u.load)):
                row, k = divmod(n, 3)
                x, up = ((-0.57, 0.0), (0.57, 0.0), (0.0, 1.0))[k]
                bale.draw(r, m @ scene.translate(x, 1.05 + up, -2.6 - row * 2.1) @ scene.rotate_y(90),
                          tint=(0.88, 1.0, 0.72, 1) if u.crop == "hay" else (1, 1, 1, 1))
        if u.drives and (u.hand is not None or u.id in farm.driven) \
                and (u.id != farm.at or VIEWS[self.view][1]):
            seat = meta["sockets"]["rider"]["pos"]
            who = self.helper if u.hand is not None else self.driver
            who.draw(r, m @ scene.translate(seat[0], seat[1] - 0.48, seat[2]), clip="sit", time=0.0)

    def draw_bales(self, r):
        farm = self.farm
        key = [tuple(b) for b in farm.bales]
        if key != self.baled:
            self.baled, groups = key, {}
            for kind, x, z, yaw in farm.bales:
                m = procgen.yaw_matrix(x, self.ground(x, z) + 0.03, z, math.degrees(yaw))
                groups.setdefault(kind, []).append(m)
            self.bales = {k: procgen.Static.copies(self.bale_models[k], ms) for k, ms in groups.items()}
        for k, s in (self.bales or {}).items():
            s.draw(r, tint=(0.88, 1.0, 0.72, 1) if k == "hay" else (1, 1, 1, 1))

    def draw_cows(self, r):
        px, pz, w, h = self.farm.land.paddock
        clips = self.cow.clips
        for n in range(self.farm.herd):
            rng = random.Random(n * 17 + 3)
            leg, wait = 9 + rng.random() * 6, rng.random() * 40
            k, t = divmod(self.t * 0.6 + wait, leg)
            at = lambda q: (px + (random.Random(q * 7919 + n).random() - 0.5) * (w - 8),  # noqa: E731
                            pz + (random.Random(q * 104729 + n).random() - 0.5) * (h - 8))
            a, b = at(int(k)), at(int(k) + 1)
            far = math.dist(a, b)
            go = min(1.0, t * 0.9 / max(1.0, far))
            x, z = a[0] + (b[0] - a[0]) * go, a[1] + (b[1] - a[1]) * go
            clip = "walk" if go < 1 else "graze" if "graze" in clips else "idle"
            way = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
            self.cow.draw(r, procgen.yaw_matrix(x, self.ground(x, z), z, way), clip=clip, time=self.t + n)

    def flat(self, r, at, sizes, frame, colours, yaws=None):
        """Marks lying on the ground: (x, y, z), half across and half along."""
        p, s = np.asarray(at, np.float32).reshape(-1, 3), np.asarray(sizes, np.float32).reshape(-1, 2)
        a = np.zeros(len(p)) if yaws is None else np.asarray(yaws)
        up = np.stack([np.sin(a), np.zeros(len(p)), np.cos(a)], 1) * s[:, 1:]
        side = np.stack([-np.cos(a), np.zeros(len(p)), np.sin(a)], 1) * s[:, :1]
        corners = np.stack([p - up - side, p - up + side, p + up + side, p + up - side], 1)
        r.quads(self.sheet, corners.astype(np.float32), frame, colours)

    def draw_world(self, f, dt):
        farm, r = self.farm, procgen.renderer()
        self.aim_camera(f, dt)
        kind = farm.weather()[0]
        fall = farm.falling()
        self.rain += ((fall != "") - self.rain) * min(1.0, dt * 0.5)
        self.snow += (((1.0 if fall == "snow" else self.snow) if farm.season == "winter" else 0.0) - self.snow) \
            * min(1.0, dt * 0.05 * (6 if self.fast else 1))
        self.heavens.step(dt, sky_name(farm.hour, "rain" if fall else "clear" if kind == "clear" else "cloud"
                                       if kind == "cloud" or farm.hour > 3 else "clear"))
        r.lights = L = self.heavens.lights()
        dark = self.heavens.night()
        L.ambient = tuple(v * (1 + 0.9 * dark) + 0.05 * dark for v in L.ambient)
        low = {"dawn": 1.0, "dusk": 1.0}
        k = low.get(self.heavens.a, 0) * (1 - self.heavens.k) + low.get(self.heavens.b, 0) * self.heavens.k
        L.sun = tuple(v * (1 + 0.8 * k) for v in L.sun)
        L.ambient = tuple(v * (1 + 0.9 * k) + 0.04 * k for v in L.ambient)
        L.fog_near, L.fog_far = 90.0 - 50 * self.rain, 620.0 - 330 * self.rain
        season = LOOKS[farm.season]
        u = self.me
        nose = 1.2 if u.kind.kind == "tractor" else 2.4
        x, z = u.point(nose)
        lamp_at = (x, self.ground(x, z) + 1.5, z)
        way = np.array((math.sin(u.yaw), -0.16, math.cos(u.yaw)))
        lamp = max(dark, 0.35 * k * (farm.hour > 12))
        if lamp > 0.2:
            L.points = [((lamp_at[0] + way[0] * 5, lamp_at[1], lamp_at[2] + way[2] * 5), (0.9, 0.8, 0.6), 14.0)]
            hx, hz = 16.0, 21.0
            L.points.append(((hx, 3.0, hz - 3), (1.0, 0.7, 0.35), 16.0))
        around = dict(lamp_at=lamp_at, lamp_way=tuple(way / np.linalg.norm(way)), lamp=float(lamp), snow=self.snow,
                      wet=self.rain if fall == "rain" else 0.0)
        for w in self.falling.values():
            if self.rain > 0.05 and w is self.falling.get(fall or "rain"):
                w.step(dt, tuple(self.cam.position))
        scene.clear((*L.fog, 1.0))
        r.begin(self.cam, f, L)
        self.heavens.draw(r)
        self.country.draw(r, self.t, season, around, self.seen)
        for s in self.country.trees:
            if self.seen(*s.bounds):
                s.draw(r, tint=(*season[3], 1))
        for s in self.country.scenery:
            s.draw(r)
        marks = []
        for q in farm.units.values():
            M = q.kind
            long = {"tractor": 2.6, "harvester": 4.2}.get(M.kind, 3.2 if M.wheels else 1.2)
            x, z = q.point(0.0 if q.drives else -long + 0.3)
            shade = 0.5 * (1 - 0.6 * dark)
            wide = max(1.0, (M.size if q.drives or M.wheels else M.width) * 0.75)
            marks.append(((x, self.ground(x, z) + 0.09, z), (wide, long * 1.1), (0, 0, 0, shade), q.yaw))
        for _, x, z, yaw in farm.bales:
            marks.append(((x, self.ground(x, z) + 0.09, z), (0.95, 0.95), (0, 0, 0, 0.45), yaw))
        if marks:
            self.flat(r, [q[0] for q in marks], [q[1] for q in marks], 0, [q[2] for q in marks], [q[3] for q in marks])
        spots = [(x, z, rad) for x, z, rad in farm.land.spots.values()]
        pulse = 0.35 + 0.15 * math.sin(self.t * 3)
        tool = farm.units.get(u.towing)
        if (tool or u).load > 0 and (tool or u).kind.kind in ("trailer", "harvester"):
            loose = (tool or u).crop in F.CROPS
            good = [s for n, s in zip(farm.land.spots, spots) if n == "merchant" or n == ("store" if loose else "barn")]
            self.flat(r, [(x, self.ground(x, z) + 0.12, z) for x, z, _ in good], [(rad, rad) for *_, rad in good], 1,
                      (1.0, 0.9, 0.4, pulse))
        for q in farm.units.values():
            if self.seen((q.x - 5, 0, q.z - 5), (q.x + 5, 4, q.z + 5)) and math.dist((q.x, q.z), (u.x, u.z)) < 260:
                self.draw_unit(r, q, dt)
        self.draw_bales(r)
        self.draw_cows(r)
        self.fx.draw(r)
        if self.rain > 0.05:
            self.falling["snow" if farm.season == "winter" else "rain"].draw(r)
        r.end()

    def dust(self, dt):
        """What flies up behind the work."""
        self.dusty -= dt
        if self.dusty > 0:
            return
        self.dusty = 0.16
        for u in self.farm.units.values():
            if math.dist((u.x, u.z), (self.me.x, self.me.z)) > 120:
                continue
            if u.busy > 0 and not u.drives and not self.farm.raining or u.busy > 0 and u.kind.job == "reap":
                M = u.kind
                x, z = u.point(M.reach if M.kind == "tool" else -3.6, M.off + random.uniform(-0.4, 0.4) * M.width)
                straw = M.job in ("reap", "bale", "ted", "mow")
                self.fx.spawn("dust", (x, self.ground(x, z) + 0.4, z), 1.5 if M.kind == "tool" else 2.4, rise=0.5,
                              color=(0.95, 0.85, 0.55, 0.45) if straw else (0.62, 0.48, 0.36, 0.45),
                              seed=random.randrange(4))
            if u.pouring > 0 and u.kind.kind == "harvester":
                x, z = u.point(0.4, 4.2)
                self.fx.spawn("dust", (x, self.ground(x, z) + 2.4, z), 0.9, rise=-1.4, color=(1.0, 0.85, 0.45, 0.8),
                              seed=random.randrange(4))
            tool = self.farm.units.get(u.towing)
            if u.drives and tool is not None and tool.pouring > 0:
                x, z = tool.point(-6.4)
                self.fx.spawn("dust", (x, self.ground(x, z) + 0.7, z), 1.3, rise=0.3, color=(1.0, 0.88, 0.55, 0.6),
                              seed=random.randrange(4))

    def noises(self):
        s, u = self.loops, self.me
        if s.get("engine") is not None:
            top = max(1.0, u.kind.speed)
            load = 0.12 if u.on else 0.0
            s["engine"].pitch = 0.45 + 0.35 * min(1.0, abs(u.v) / top) + load + 0.1 * abs(self.throttle)
            s["engine"].volume = 0.16 + 0.10 * abs(self.throttle) + load
        tool = self.farm.units.get(u.towing) or u
        if s.get("work") is not None:
            s["work"].volume = 0.22 if tool.busy > 0 else 0.0
            s["work"].pitch = 0.8 if tool.kind.job == "reap" else 0.55
        if s.get("rain") is not None:
            s["rain"].volume = 0.35 * self.rain * (self.farm.falling() == "rain")
        if s.get("amb") is not None:
            s["amb"].volume = 0.28 * (1 - 0.7 * self.rain) * (0.35 if self.heavens.night() > 0.5 else 1.0)

    # -- what's on the screen

    def hud(self, f):
        farm, w, h, u = self.farm, f.width, f.height, self.me
        dl = imgui.get_foreground_draw_list()
        k = max(0.8, min(1.5, min(w, h) / 560))
        white, dim, back = (246, 244, 234), (200, 206, 192), (30, 26, 16)
        kind, a, b = farm.weather()
        now = {"clear": "clear", "cloud": "cloudy", "rain": "raining" if farm.falling() else
               f"rain from {clock(a)}" if farm.hour < a else "cloudy", "snow": "snowing" if farm.falling() else
               f"snow from {clock(a)}" if farm.hour < a else "cold"}[kind]
        dl.add_rect_filled((8, 8), (8 + 212 * k, 8 + (92 if self.goal else 72) * k), hud.col(back, 0.58), 8)
        hud.text(dl, (18, 12), white, f"{farm.date()[0].upper()}{farm.date()[1:]}", 17 * k)
        hud.text(dl, (18, 12 + 21 * k), dim, f"{clock(farm.hour)}, {now}", 14 * k)
        hud.text(dl, (18, 12 + 40 * k), (250, 214, 110), f"{money(farm.coins)} coins", 15 * k)
        if self.goal:
            tw = imgui.calc_text_size(self.goal)[0] / max(1.0, imgui.get_font_size())
            hud.text(dl, (18, 12 + 60 * k), white, self.goal, min(14 * k, 194 * k / max(1.0, tw)))
        self.map(dl, (w - 14 - 96 * k, 14 + (h * 0.14 if self.ctl.touch else 0)), 96 * k)
        text, field = self.advice
        if text:
            line = (f"{field.title}: {text[0].lower()}{text[1:]}" if field is not None else text)
            size = 15 * k
            room = w - 236 * k - 130 * k if w > h else w - 30
            tw = imgui.calc_text_size(line)[0] * size / max(1.0, imgui.get_font_size())
            size *= min(1.0, room / max(1.0, tw))
            at = (8 + 212 * k + 12 + room / 2, 20 * k) if w > h else (
                w / 2, 96 * k + (h * 0.14 if self.ctl.touch else 30 * k))
            half = min(room, tw) / 2 + 10
            dl.add_rect_filled((at[0] - half, at[1] - 13 * k), (at[0] + half, at[1] + 13 * k),
                               hud.col((58, 84, 40), 0.75), 8)
            hud.text(dl, at, white, line, size, centre=True)
            if field is not None:
                gx, gz = farm.land.gate(field, 0)
                if not field.inside(u.x, u.z, 8):
                    self.pointer(dl, f, (gx, self.ground(gx, gz) + 3.0, gz), k)
        y = self.machine(dl, f, k)
        for text, t, good in self.news:
            hud.text(dl, (18, y), (226, 240, 200) if good else (255, 206, 150), text, 14 * k, alpha=min(1.0, t))
            y += 19 * k
        if self.msg_t > 0:
            size = 22 * k
            tw = imgui.calc_text_size(self.msg)[0] * size / max(1.0, imgui.get_font_size())
            size *= min(1.0, (w - 40) / max(1.0, tw))
            hud.text(dl, (w / 2, h * 0.36), (255, 242, 180), self.msg, size, centre=True,
                     alpha=min(1.0, self.msg_t * 2))
        if self.shared is not None:
            self.shared.tags(dl, f, self.cam, k)
        self.radio.draw(f, (w * 0.5, 48 * k if w > h else h * 0.27), min(w * 0.42, 400) if w > h else w * 0.9)
        if self.fast:
            hud.text(dl, (w / 2, h * 0.42), (200, 230, 255), "time flies", 16 * k, centre=True)
        self.buttons(dl, k)
        self.ctl.hint(f, "Click to drive  -  Esc for the farm")

    def pointer(self, dl, f, at, k):
        """A marker over a place, or at the edge of the screen on the way to it."""
        m = np.asarray(self.cam.projection_matrix(f.aspect)) @ np.asarray(self.cam.view_matrix())
        p = m @ np.array((*at, 1.0))
        far = math.dist((at[0], at[2]), (self.me.x, self.me.z))
        x, y = p[0], p[1]
        edge = p[3] <= 0.1
        if not edge:
            x, y = x / p[3], y / p[3]
        if edge or abs(x) > 0.92 or abs(y) > 0.8:
            n = max(1e-6, abs(x) / 0.92, abs(y) / 0.45) if not edge else max(1e-6, abs(x)) / 0.92
            x, y = x / n, max(-0.35, min(0.45, y / n))
            if self.ctl.touch:                                       # clear of the buttons
                x, y = min(x, 0.70 if f.width > f.height else 0.92), max(y, 0.34)
        sx, sy = (x * 0.5 + 0.5) * f.width, (0.5 - y * 0.5) * f.height
        if scene.through is not None:                                # (a headset has room beyond the HUD's edges)
            S, (at, behind) = scene.sights(f, self.cam.fov), hud.project(self.cam, f, at)
            sx, sy = at if S.seen(*at, not behind) else S.pin(*at, 40 * k)[:2]
        s = 9 * k
        dl.add_triangle_filled((sx - s, sy - s), (sx + s, sy - s), (sx, sy + s * 0.7), hud.col((255, 214, 90), 0.9))
        hud.text(dl, (sx, sy - s * 2.1), (255, 236, 170), f"{far:.0f} m", 13 * k, centre=True)

    def map(self, dl, at, s):
        """The farm from above, up the lane, with the fields in the colours of what's on them."""
        farm, u = self.farm, self.me
        x0, y0 = at
        dl.add_rect_filled(at, (x0 + s, y0 + s * 1.05), hud.col((44, 62, 32), 0.72), 6)
        k = s / 350.0
        to = lambda x, z: (x0 + s / 2 - x * k, y0 + s * 0.525 - z * k)  # noqa: E731
        dl.add_line(to(0, -170), to(0, 170), hud.col((170, 146, 110)), max(1.5, 6 * k))
        for fld in farm.fields:
            crop = fld.growing()
            lying = 0
            if (fld.lying > 0).mean() > 0.4:
                lying = int(np.bincount(fld.lying.ravel(), minlength=4)[1:].argmax()) + 1
            c = CROP_COLOURS[("", "straw", "grass", "hay")[lying] if lying else crop] if lying or crop else \
                SOILS[int(np.bincount(fld.soil.ravel(), minlength=4).argmax())]
            q = [to(*fld.world(a * fld.w / 2, b * fld.l / 2)) for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
            dl.add_quad_filled(*q, hud.col(c, 1.0 if fld.owned else 0.35))
            if fld.owned:
                dl.add_quad(*q, hud.col((250, 246, 220), 0.9), 1.0)
        for n, (x, z, _) in farm.land.spots.items():
            dl.add_circle_filled(to(x, z), 2.6, hud.col((255, 206, 80)))
        dots = self.shared.dots() if self.shared is not None else {}
        for q in farm.units.values():
            if q.drives and q is not u:
                dl.add_circle_filled(to(q.x, q.z), 3.6 if q.id in dots else 2.4, dots.get(q.id) or hud.col(
                    (120, 220, 255) if q.hand else (230, 230, 230)))
        cx, cy = to(u.x, u.z)
        a = u.yaw
        fwd, side = (-math.sin(a), -math.cos(a)), (-math.cos(a), math.sin(a))
        n = max(4.5, s * 0.055)
        dl.add_triangle_filled((cx + fwd[0] * n * 1.4, cy + fwd[1] * n * 1.4),
                               (cx - fwd[0] * n + side[0] * n * 0.8, cy - fwd[1] * n + side[1] * n * 0.8),
                               (cx - fwd[0] * n - side[0] * n * 0.8, cy - fwd[1] * n - side[1] * n * 0.8),
                               hud.col((255, 90, 70)))

    def machine(self, dl, f, k):
        """What you're in, what's behind it, and how it's getting on."""
        farm, u, w, h = self.farm, self.me, f.width, f.height
        tool = farm.units.get(u.towing)
        lines, bar = [], None
        what = tool if tool is not None else u if u.kind.job == "reap" else None
        if what is not None:
            on = u.on
            how = {"tool": "working" if on else "lifted", "harvester": "cutting" if on else "header up",
                   "trailer": "tipping" if tool is not None and tool.pouring > 0 else ""}[what.kind.kind]
            if what.kind.job == "bales":
                how = "gathering" if on else "empty" if not what.load else ""
            seed = f": {F.CROPS[what.seed].title.lower()}" if what.seed else ""
            lines.append(f"{what.kind.title}{seed}{', ' if how else ''}{how}")
            if what.kind.hold or what.name == "baler":
                full = what.load / (what.kind.hold or F.BALE)
                name = F.CROPS[what.crop].title.lower() if what.crop in F.CROPS else what.crop
                bar = (full, f"{what.load:.1f} of {what.kind.hold:.0f} t {name}" if what.crop in F.CROPS else
                       f"{int(what.load)} of {what.kind.hold:.0f} bales" if what.kind.hold and what.load else
                       "empty" if not what.load else f"next bale of {name}")
        near = farm.near(u) if u.hand is None else None
        if near is not None:
            lines.append(f"{'HITCH' if self.ctl.touch else self.ctl.prompt('f', 'F')}: the {near.kind.title.lower()}")
        fld = farm.field_at(u.x, u.z, 2)
        if fld is not None:
            lines.append(f"{fld.title}: {fld.state()[0].lower()}{fld.state()[1:]}")
        title = f"{u.kind.title}   {abs(u.v) * 3.6:.0f} km/h"
        if u.hand:
            lines.insert(0, "Somebody else is driving")
        tall = (30 + 18 * len(lines) + (22 if bar else 0)) * k
        x, y = 18, (112 if self.goal else 92) * k if self.ctl.touch else h - tall - 12
        dl.add_rect_filled((8, y - 6), (8 + 250 * k, y + tall), hud.col((30, 26, 16), 0.45), 8)
        hud.text(dl, (x, y), (246, 244, 234), title, 16 * k)
        y += 21 * k
        for s in lines:
            hud.text(dl, (x, y), (220, 226, 206), s, 14 * k)
            y += 18 * k
        if bar:
            dl.add_rect_filled((x, y + 2), (x + 190 * k, y + 16 * k), hud.col((20, 18, 12), 0.7), 4)
            dl.add_rect_filled((x, y + 2), (x + 190 * k * min(1.0, bar[0]), y + 16 * k),
                               hud.col((230, 120, 60) if bar[0] > 0.97 else (200, 164, 70), 0.95), 4)
            hud.text(dl, (x + 6, y + 2), (250, 248, 240), bar[1], 12 * k)
            y += 20 * k
        if not self.ctl.touch and farm.days == 0 and farm.hour < 12 and w > 900 * k:
            p = self.ctl.prompt
            tips = f"{p('@go', 'W')} drive   {p('@steer', 'A D')} steer   {p('space', 'Space')} work   " \
                   f"{p('f', 'F')} hitch   {p('h', 'H')} hire a hand   {p('escape', 'Esc')} the farm"
            hud.text(dl, (w / 2 + 130 * k, h - 20 * k), (230, 230, 214), tips, 13 * k, centre=True)
        return y + 16 * k if self.ctl.touch else h * 0.30

    def buttons(self, dl, k):
        if not self.ctl.touch:
            return
        u = self.me
        ink, green = (30, 26, 16), (66, 104, 44)
        tool = self.farm.units.get(u.towing)
        works = tool is not None or u.kind.job == "reap"
        shown = [(self.btn["go"], "GO", green, u.hand is None), (self.btn["back"], "BACK", ink, u.hand is None),
                 (self.btn["work"], "STOP" if u.on else "TIP" if tool is not None and tool.kind.kind == "trailer"
                  and not tool.kind.job else "WORK", (150, 96, 30), works and u.hand is None),
                 (self.btn["hitch"], "DROP" if u.towing else "HITCH", ink,
                  u.kind.kind == "tractor" and u.hand is None),
                 (self.btn["hand"], "TAKE OVER" if u.hand else "HAND", (40, 84, 110), self.hiring),
                 (self.btn["seed"], "SEED", ink, self.seeds() is not None), (self.btn["next"], "NEXT", ink, True),
                 (self.btn["view"], "VIEW", ink, True), (self.btn["fast"], ">>", ink, not self.live),
                 (self.btn["menu"], "FARM", (120, 60, 30), True)]
        for btn, label, col, on in shown:
            if on:
                x0, y0, x1, y1 = btn.rect()
                c, r = ((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.44
                dl.add_circle_filled(c, r, hud.col(col, 0.88 if btn.held else 0.58))
                hud.text(dl, c, (246, 244, 234), label, min(15 * k, r * (0.52 if len(label) < 7 else 0.36)),
                         centre=True)
        if u.hand is None:
            x0, y0, x1, y1 = self.stick.rect()
            sx, _ = self.stick.value
            c, wide = ((x0 + x1) / 2, y1 - (y1 - y0) * 0.30), (x1 - x0) * 0.36
            dl.add_rect_filled((c[0] - wide, c[1] - 5), (c[0] + wide, c[1] + 5), hud.col(ink, 0.45), 5)
            dl.add_circle_filled((c[0] + wide * sx, c[1]), 22 * k,
                                 hud.col((226, 214, 180), 0.75 if self.stick.held else 0.45))

    # -- the menus

    def options(self):
        """The boxes to tick, for a title or the farm's options."""
        _, self.speak = imgui.checkbox(f"{self.WHO[0].split()[0]} talks aloud", self.speak)
        _, self.straight = imgui.checkbox("Keep straight along the rows by itself", self.straight)
        controls.option(self.ctl)

    def menu(self, f):
        """The farm's pages."""
        farm = self.farm
        date = farm.date()
        self.window(f, f"{date[0].upper()}{date[1:]}, {clock(farm.hour)}:  {money(farm.coins)} coins###farm", 620)
        go = imgui.button("Back to work", (-1, 42))
        imgui.set_item_default_focus()
        if go or "escape" in self.ctl.tapped or "m" in self.ctl.tapped:
            self.state = "play"
            self.look.take()
        pages = [("Fields", self.page_fields), ("Machines", self.page_machines), ("Shop", self.page_shop),
                 ("Market", self.page_market), ("Options", self.page_options)]
        if self.shared is not None:
            pages.insert(1, ("Friends", lambda f: self.shared.page(imgui)))
        if imgui.begin_tab_bar("farm"):
            for name, page in [q for q in pages if self.shop or q[0] != "Shop"]:
                flags = imgui.TabItemFlags_.set_selected if self.tab == name else 0
                if imgui.begin_tab_item(name, None, flags):
                    imgui.begin_child("page", (0, max(120, min(360, f.height - 190))))
                    page(f)
                    imgui.end_child()
                    imgui.end_tab_item()
            self.tab = None
            imgui.end_tab_bar()
        imgui.end()

    def window(self, f, title, width=460, where=0.5):
        imgui.set_next_window_pos((f.width / 2, f.height * where), imgui.Cond_.always, (0.5, where))
        imgui.set_next_window_size((min(width, f.width - 16), 0))
        imgui.set_next_window_size_constraints((100, 0), (f.width, f.height - 12))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)

    def back(self):
        self.state, self.eye, self.fade = "play", None, 0.8
        self.look.take()

    def page_fields(self, f):
        farm, u = self.farm, self.me
        kind, a, b = farm.weather(farm.day + 1)
        day = {"clear": "clear", "cloud": "grey but dry", "rain": f"rain, {clock(a)} to {clock(b)}",
               "snow": f"snow from {clock(a)}"}[kind]
        text, fld = self.advice
        text = f"{fld.title}: {text[0].lower()}{text[1:]}" if fld is not None and text else text or "nothing pressing"
        imgui.text_wrapped(f"Next: {text}. Tomorrow: {day}.")
        if self.shared is not None and self.shared.room.me in self.shared.beds:
            imgui.text_wrapped("You're in bed. It's night when everybody is. (Press again to get up.)")
        if imgui.button("Sleep till morning", (190, 38)):
            self.sleep()
        imgui.same_line()
        if imgui.button("Sleep for three days", (190, 38)):
            self.sleep(3)
        imgui.separator_text("Your fields")
        towing = farm.units.get(u.towing)
        for fld in farm.fields:
            if not fld.owned:
                continue
            if imgui.button(f"Go there##{fld.name}", (92, 32)) and farm.can_pay(10, F.CREDIT):
                farm.bring(u, fld)
                self.back()
            imgui.same_line()
            ready = fld.can("reap")
            tons = f" About {float((fld.bears() * ready).sum()):.0f} t to cut." if ready.any() else ""
            imgui.text_wrapped(f"{fld.title}, {fld.size / 1000:.1f} thousand square metres. {fld.state()}.{tons}")
        behind = f" and the {towing.kind.title.lower()}" if towing is not None else ""
        imgui.text_disabled(f"(takes the {u.kind.title.lower()}{behind}, for 10 coins)")
        for name, place in (("store", "the yard"), ("merchant", "the merchant's")):
            if imgui.button(f"To {place}", (150, 32)) and farm.bring(u, name):
                self.back()
            imgui.same_line()
        imgui.new_line()
        sale = [fld for fld in farm.fields if not fld.owned] if self.shop else []
        if sale:
            imgui.separator_text("For sale")
        for fld in sale:
            imgui.begin_disabled(farm.coins < fld.price)
            if imgui.button(f"{money(fld.price)} coins##{fld.name}", (112, 32)) and farm.buy_field(fld):
                procgen.play("level_up", 0.5)
                self.note(f"{fld.title} is yours")
                self.talk("field")
                self.did("fields", sum(q.owned for q in farm.fields))
                self.save()
            imgui.end_disabled()
            imgui.same_line()
            imgui.text_wrapped(f"{fld.title}, {fld.size / 1000:.1f} thousand square metres"
                               f"{' of grass' if fld.growing() == 'grass' else ''}")

    def page_machines(self, f):
        farm, u = self.farm, self.me
        driving = [q for q in farm.units.values() if q.drives]
        towed = [q for q in farm.units.values() if not q.drives]
        imgui.separator_text("To drive")
        for q in driving:
            taken = q.id in farm.others.values()
            imgui.begin_disabled(taken)
            if imgui.button(f"{'You are here' if q is u else 'Taken' if taken else 'Drive it'}##{q.id}", (112, 32)) \
                    and q is not u:
                self.take(q.id)
                self.back()
            imgui.end_disabled()
            if q is not u and not taken and not q.guest:
                self.sell_button(q)
            imgui.same_line()
            job = f" At work in {q.hand.field.title}." if q.hand else ""
            pulled = farm.units.get(q.towing)
            imgui.text_wrapped(f"{q.kind.title}{' (hired)' if q.hired else ''}"
                               f"{', pulling the ' + pulled.kind.title.lower() if pulled else ''}.{job}")
        imgui.separator_text("To pull")
        for q in towed:
            by = farm.units.get(q.by)
            imgui.begin_disabled(by is u or u.kind.kind != "tractor" or u.hand is not None
                                 or not farm.can_pay(10, F.CREDIT))
            if imgui.button(f"{'Hitched on' if by is u else 'Fetch it'}##{q.id}", (112, 32)) and farm.fetch(q):
                self.back()
            imgui.end_disabled()
            imgui.same_line()
            weak = u.kind.kind == "tractor" and u.kind.power < q.kind.power
            slow = " Your tractor will be slow with it." if weak else ""
            has = f" Holds {much(q.crop, q.load)}." if q.load and q.kind.hold else ""
            self.sell_button(q)
            imgui.same_line()
            imgui.text_wrapped(f"{q.kind.title}{' (hired)' if q.hired else ''}. {q.kind.note}{has}{slow}")
        imgui.text_disabled("Fetching something to your tractor costs 10 coins, wherever you are.")

    def sell_button(self, q):
        farm = self.farm
        imgui.same_line()
        sure = self.pick == ("sell", q.id)
        name = ("Send it back" if q.hired else f"Sell for {money(farm.worth(q))}") if not sure else "Sure?"
        if imgui.button(f"{name}##sell{q.id}", (112, 32)):
            if not sure:
                self.pick = "sell", q.id
            else:
                self.pick = None
                if farm.give_back(q):
                    procgen.play("coin", 0.4)
                    self.save()
                else:
                    self.say("You need that one", 1.5)

    def page_shop(self, f):
        farm = self.farm
        imgui.text_wrapped("Buy a machine, or hire it: the first day now, and a day more each morning until you "
                           "send it back. You can hire on credit when the money's short, and seed is on credit too.")
        have = {u.name for u in farm.units.values()}
        for kind in ("tractor", "tool", "trailer", "harvester"):
            imgui.separator_text(kind.title() + "s")
            for name in farm.offers():
                M = F.MACHINES[name]
                if M.kind != kind:
                    continue
                for hired, price, label in ((False, M.price, money(M.price)), (True, M.hire, f"Hire {M.hire}")):
                    imgui.begin_disabled(not farm.can_pay(price, 2 * F.CREDIT if hired else 0))
                    if imgui.button(f"{label}##{name}{hired}", (88, 32)):
                        u = farm.buy(name, hired)
                        procgen.play("coin", 0.5)
                        self.note(f"{M.title}: in the yard")
                        if M.kind == "harvester" and not hired:
                            self.did("combine")
                        self.rig(u.name)
                        self.save()
                    imgui.end_disabled()
                    imgui.same_line()
                imgui.text_wrapped(f"{M.title}{' (you have one)' if name in have else ''}. {M.note}")

    def page_market(self, f):
        farm = self.farm
        imgui.separator_text("Wanted")
        for o in farm.orders:
            unit = "t" if o["what"] in F.CROPS else "bales"
            name = F.CROPS[o["what"]].title.lower() if o["what"] in F.CROPS else o["what"]
            got = f" ({o['got']:.1f} so far)" if o["got"] else ""
            left = o["by"] - farm.day
            imgui.text_wrapped(f"{o['who'][0].upper()}{o['who'][1:]} wants {o['n']} {unit} of {name} for {o['why']}"
                               f"{got}: {o['price']:.0f} coins each and {o['thanks']} in thanks, within {left} "
                               f"day{'s' * (left != 1)}.")
        imgui.text_disabled("(just take it to the merchant's)")
        imgui.separator_text("In the store, and today's prices")
        for what in (*[c for c in F.CROPS if c != "grass" and (c in farm.crops or farm.store.get(c))], "hay", "straw"):
            n, price = farm.store.get(what, 0), farm.price(what)
            usual = F.CROPS[what].price if what in F.CROPS else F.BALES[what]
            imgui.begin_disabled(n <= 0)
            if imgui.button(f"Sell it all##{what}", (104, 30)):
                coins = farm.collect(what)
                self.note(f"Sold: {money(coins)} coins")
                procgen.play("coin", 0.5)
                self.sold(what)
                self.save()
            imgui.end_disabled()
            imgui.same_line()
            title = F.CROPS[what].title if what in F.CROPS else what.title()
            word = "dear" if price > usual * 1.08 else "cheap" if price < usual * 0.92 else "fair"
            imgui.text(f"{title}: {price:.0f} a {'tonne' if what in F.CROPS else 'bale'}, {word}"
                       + (f".  You have {much(what, n)}" if n else ""))
        imgui.text_disabled("The merchant fetches it from the store for a tenth of the price. "
                            "Selling a lot brings it down.")
        imgui.separator_text("The herd")
        imgui.begin_disabled(farm.coins < 420 or farm.herd >= 12)
        if imgui.button("Buy a cow: 420 coins", (190, 34)) and farm.buy_cow():
            procgen.play("moo", 0.5)
            self.did("herd", farm.herd)
            self.save()
        imgui.end_disabled()
        imgui.same_line()
        imgui.text_wrapped(f"{farm.herd} cows. Each eats half a bale of hay a day and gives milk for it; without hay, "
                           "not much.")

    # -- each frame

    def page_options(self, f):
        self.options()
        self.leaving()
        imgui.separator_text("What's sown when")
        for c in (F.CROPS[c] for c in self.farm.crops):
            imgui.text_wrapped(f"{c.title}: {' or '.join(c.seasons)}, with the {F.MACHINES[c.tool].title.lower()}; "
                               f"{F.MACHINES[c.cut].title.lower()} to cut. {c.note}")

    # -- each frame

    def play(self, dt):
        """A frame's farming, in state "play": opens the farm's pages, or does what the player says."""
        if "m" in self.ctl.tapped or self.btn["menu"].pressed:
            self.open()
            return
        self.hands(dt)
        self.step(dt)
        self.dust(dt)
        self.noises()

    def open(self):
        """The farm's pages."""
        self.state, self.pick = "menu", None
        self.throttle = self.steer = 0.0
        self.advice = self.farm.advice()
        rumble.stop()

    def tick(self, dt):
        """What goes on whether anybody's farming or not: the words, the night, the music."""
        self.t += dt
        if self.state == "night":
            self.night(dt)
        else:
            if self.live and self.state == "menu":          # (the others are still at it)
                self.step(dt)
            self.fade = max(0.0, self.fade - dt * 1.6)
        self.radio.update(dt)
        self.msg_t -= dt
        for q in self.news:
            q[1] -= dt
        self.news = [q for q in self.news if q[1] > 0]
        if self.tune is not None:
            self.tune.update()

    def curtain(self, f):
        """The dark of a night, or of getting from one place to another, over the picture."""
        if self.fade > 0:
            imgui.get_background_draw_list().add_rect_filled((0, 0), (f.width, f.height),
                                                             hud.col((10, 12, 8), self.fade))
        if self.state == "night":
            hud.text(imgui.get_foreground_draw_list(), (f.width / 2, f.height * 0.45), (244, 236, 200),
                     f"{self.farm.date()}, {clock(self.farm.hour)}", 26, centre=True)
