"""Tansy Vale Railway: drive trains round four lines made from a seed (procibattle's railroad module for the track, the
signals, the weight of the trains and the timetable; its railway, cockpits and other kits for the art; drawn with
andopy_gui.procgen and shaders of its own for the ground and the water).

One lever does it all: up for power, down for the brake, the middle to coast. A train is slow to stop, so shut off
early and brake gently. Stop with the engine at the mark, open the doors, wait for everybody, shut them, and go when
the signal is clear. Whistle for crossings and for sheep. Goods trains pick up wagons from one siding and leave them
in another: past the points, set them, reverse, and back on at a walk. Yard work is a puzzle: put the wagons in order
with as few couplings as you can. Coins buy engines, and a good name opens new lines, from Tansy Vale to Whitefell.

Touch: the lever is down the right-hand side; drag anywhere else to look about; whistle, doors, reverser, points,
uncoupling and the view have buttons of their own, and >> is held to pass the time.
Keys and mouse: W and S move the lever, X lets it go to the middle, E is the doors, Space or H the whistle, R the
reverser, T the points ahead, U uncouples (comma and full stop choose how many), F shovels coal, C changes the view,
Tab is held to pass the time, the mouse looks and its wheel goes nearer or farther, Escape opens the menu.
A gamepad: RT and LT move the lever, A whistles, X doors, B reverser, Y points, RB uncouples, LB the view, up shovels
coal, left and right choose how many, down is held to pass the time, the right stick looks.
"""
import functools
import json
import math
import random
import textwrap
import threading

import numpy as np
from andopy_gui import awards, controls, gl, hud, imgui, procgen, rumble, saves, scene, talk, touch
from andopy_gui.gl import gles as g
from procibattle import fonts, people, texgen, voices
from procibattle import railroad as R
from procibattle.kits import farming

RAIL = R.RAIL_TOP
# the water's edge, the land, its second colour, bare rock, the bed, deep water; how fast it darkens; the sea or not
LOOKS = {
    "vale": ((0.46, 0.40, 0.28), (0.24, 0.40, 0.13), (0.40, 0.46, 0.18), (0.44, 0.40, 0.33),
             (0.44, 0.40, 0.30), (0.06, 0.16, 0.15), 0.35, 0.0),
    "shore": ((0.80, 0.71, 0.50), (0.30, 0.44, 0.18), (0.48, 0.52, 0.26), (0.52, 0.48, 0.42),
              (0.70, 0.62, 0.44), (0.02, 0.19, 0.26), 0.24, 1.0),
    "canyon": ((0.70, 0.45, 0.27), (0.68, 0.41, 0.23), (0.78, 0.57, 0.34), (0.58, 0.28, 0.17),
               (0.56, 0.40, 0.25), (0.07, 0.20, 0.17), 0.36, 0.0),
    "fell": ((0.50, 0.52, 0.55), (0.74, 0.78, 0.85), (0.64, 0.69, 0.78), (0.34, 0.35, 0.38),
             (0.33, 0.35, 0.36), (0.03, 0.09, 0.13), 0.5, 0.0)}
WHITE = {"fell": 1.0}
AMBIENT = {"vale": "amb_forest", "shore": "amb_sea", "canyon": "amb_wind", "fell": "amb_wind"}
SIGHT = {"clear": (260.0, 1250.0), "cloud": (170.0, 950.0), "rain": (60.0, 560.0), "snow": (40.0, 420.0)}
WEATHER_NAMES = {"clear": "clear", "cloud": "cloudy", "rain": "rain", "snow": "snow"}
BEASTS = {"vale": "sheep", "shore": "cattle", "canyon": "goats", "fell": "goats"}
CROWD = 18                                                  # different people about the stations
SEATS = {"steam_tank": -2.7, "steam_express": -4.2, "diesel_shunter": -1.6, "diesel_mainline": 6.9}
LIVERY_NAMES = {"loco_green": "Green", "loco_black": "Black", "loco_red": "Red", "loco_blue": "Blue",
                "loco_maroon": "Maroon"}
VIEWS = ("cab", "beside", "lineside", "above")
SAYS = {
    "ready": ["Right you are, driver. Gently does it.", "All set back here. When you're ready."],
    "away": ["Right away, driver!", "All aboard! Off we go!", "Doors shut! Right away!"],
    "stopped": ["Lovely stop. I didn't spill a drop.", "Right on the mark!", "Smooth as butter, that."],
    "long": ["We're a bit off the mark, driver.", "They'll have to walk a bit."],
    "late": ["We're behind time, driver.", "The clock's against us."],
    "clear": ["Signal's clear!", "We've got the road!"],
    "danger": ["That was a red signal!", "Stop! That was at danger!"],
    "whistle": ["Crossing ahead! Give them a whistle!", "Whistle for the crossing!"],
    "silent": ["You never whistled!", "There were people waiting at that crossing!"],
    "beasts": ["There's beasts on the line! Whistle!", "They're on the line again! Whistle!"],
    "near": ["That was close!", "Poor things!"],
    "fast": ["You're over the limit!", "Too fast! Mind the boards!"],
    "rough": ["Easy! I've people standing up back here!", "Gently on that brake!"],
    "slip": ["She's slipping. Ease off a bit.", "Wheels are spinning! Less power!"],
    "coupled": ["That's them on.", "Coupled up!"],
    "bump": ["Gently! They're wagons, not skittles!", "Mind the paint!"],
    "missed": ["That was our stop!", "They were waiting for us!"],
    "done": ["Well driven!", "That'll do nicely. Tea?"], "crash": ["Oh no. Oh dear me, no."],
    "tunnel": ["Mind your heads!"], "opened": ["They want you on another line, driver!"]}
MOODS = {"danger": "angry", "near": "sad", "fast": "angry", "crash": "sad", "missed": "sad", "stopped": "happy",
         "done": "happy", "opened": "happy", "away": "happy"}
PRIORITY = {"crash": 6, "danger": 5, "beasts": 5, "whistle": 4, "missed": 4, "done": 5, "opened": 5, "near": 4,
            "fast": 3, "away": 3, "stopped": 3, "long": 3, "silent": 3, "coupled": 2, "bump": 3, "rough": 3, "slip": 3,
            "late": 2, "clear": 2, "ready": 2, "tunnel": 1}
BADGES = awards.Awards("tansy_vale_railway", [
    awards.Award("first", "Right Away", "Finish a duty", icon="cart"),
    awards.Award("mark", "On the Button", "Stop within half a metre of the mark", icon="confirm"),
    awards.Award("stars", "By the Book", "Finish a duty with three stars", icon="favourite"),
    awards.Award("kinds", "All in a Day's Work", "Do each kind of duty", icon="quest", goal=4),
    awards.Award("sort", "Fly Shunter", "Sort the yard in the fewest moves there are", icon="trophy"),
    awards.Award("sheep", "Shepherd", "Whistle beasts off the line ten times", icon="like", goal=10),
    awards.Award("coal", "Own Fireman", "Finish a steam duty doing your own firing", icon="torch"),
    awards.Award("engines", "Full Shed", "Own every engine", icon="gold", goal=len(R.ENGINES)),
    awards.Award("lines", "The Whole Map", "Open all four lines", icon="map"),
    awards.Award("far", "Hundred Miles", "Drive 160 kilometres", icon="up", goal=160)])

view = gl.window("Tansy Vale Railway")
ui = imgui.Renderer(view)
pad = touch.layer(view)
lever_btn = pad.button((0.89, 0.36, 1.0, 1.0), name="lever")
whistle_btn = pad.button((0.0, 0.80, 0.11, 1.0), name="whistle")
doors_btn = pad.button((0.11, 0.80, 0.22, 1.0), name="doors")
back_btn = pad.button((0.0, 0.62, 0.11, 0.80), name="reverser")
points_btn = pad.button((0.11, 0.62, 0.22, 0.80), name="points")
less_btn = pad.button((0.225, 0.84, 0.295, 1.0), name="less")
leave_btn = pad.button((0.295, 0.80, 0.39, 1.0), name="uncouple")
more_btn = pad.button((0.39, 0.84, 0.46, 1.0), name="more")
coal_btn = pad.button((0.78, 0.80, 0.89, 1.0), name="coal")
view_btn = pad.button((0.89, 0.17, 1.0, 0.34), name="view")
fast_btn = pad.button((0.78, 0.0, 0.89, 0.15), name="fast")
menu_btn = pad.button((0.91, 0.0, 1.0, 0.15), name="menu")
TALL = {lever_btn: (0.86, 0.40, 1.0, 1.0), whistle_btn: (0.0, 0.90, 0.20, 1.0), doors_btn: (0.20, 0.90, 0.40, 1.0),
        back_btn: (0.0, 0.80, 0.20, 0.90), points_btn: (0.20, 0.80, 0.40, 0.90), less_btn: (0.0, 0.72, 0.14, 0.80),
        leave_btn: (0.14, 0.70, 0.34, 0.80), more_btn: (0.34, 0.72, 0.48, 0.80), coal_btn: (0.40, 0.80, 0.60, 0.90),
        view_btn: (0.58, 0.0, 0.72, 0.08), fast_btn: (0.72, 0.0, 0.86, 0.08), menu_btn: (0.86, 0.0, 1.0, 0.08)}
WIDE = {b: b.area for b in TALL}                            # (where the buttons go, held upright or on its side)
look = pad.drag((0.0, 0.0, 1.0, 1.0))
ctl = controls.Controls(view)
ctl.pads.bind({"rt": ("w", "Power"), "lt": ("s", "Brake"), "a": ("space", "Whistle"), "x": ("e", "Doors"),
               "b": ("r", "Reverser"), "y": ("t", "Points"), "rb": ("u", "Uncouple"), "lb": ("c", "View"),
               "up": ("f", "Coal"), "down": ("tab", "Pass the time"), "left": ("comma", "Fewer"),
               "right": ("period", "More"), "start": ("Escape", "Menu")})
keys, tapped = ctl.held, ctl.tapped


# --------------------------------------------------------------------------- the ground, the water and the sky

LAND_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
uniform mat4 view, projection;
out highp vec3 v_world;
out vec3 v_normal;
out highp vec2 v_uv;
void main() {
    v_world = position;
    v_normal = normal;
    v_uv = uv;
    gl_Position = projection * view * vec4(position, 1.0);
}
"""

GROUND_FS = """#version 300 es
precision highp float;
in highp vec3 v_world;
in vec3 v_normal;
in highp vec2 v_uv;          // how near the track is; a trodden yard
uniform sampler2D noise;
uniform vec3 shore, land, land2, rock, bed, deep;
uniform float dark, white;
uniform vec4 holes[4], ways[4];
uniform vec3 light_dir, light_color, ambient, fog_color, eye;
uniform float fog_near, fog_far;
out vec4 frag;
void main() {
    vec2 p = v_world.xz;
    float y = v_world.y, far = distance(eye, v_world);
    for (int k = 0; k < 4; k++) {                                                  // the mouths of tunnels
        vec2 d = p - holes[k].xz;
        float on = dot(d, ways[k].xy), off = abs(d.x * ways[k].y - d.y * ways[k].x);
        if (on > -ways[k].z && on < ways[k].w && off < 2.72 && y > holes[k].y + 0.3
            && y < holes[k].y + 5.7) discard;
    }
    float fine = clamp(1.0 - far / 70.0, 0.0, 1.0);
    vec3 n1 = texture(noise, p * 0.23).rgb, n2 = texture(noise, p * 0.031).rgb, n3 = texture(noise, p * 0.0047).rgb;
    float blade = (texture(noise, p * 1.3).b + texture(noise, p.yx * 0.61).b - 1.0) * clamp(1.2 - far / 28.0, 0.0, 1.0);
    vec3 n = normalize(v_normal);
    vec3 grass = mix(land, land2, clamp(n2.r * 1.5 - 0.35 + (n3.g - 0.5) * 1.5, 0.0, 1.0));
    grass *= (0.80 + 0.36 * n2.g) * (1.0 + (n1.r - 0.5) * 0.5 * (0.35 + 0.65 * fine));
    grass *= 1.0 + blade * (0.7 - 0.55 * white);
    float steep = smoothstep(0.90, 0.74, n.y + (n2.b - 0.5) * 0.16);
    float bands = texture(noise, vec2(y * 0.09, p.x * 0.002 + p.y * 0.002)).g;
    vec3 stone = rock * (0.62 + 0.75 * bands) * (0.85 + 0.35 * n1.g);
    vec3 c = mix(grass, stone, steep);
    vec3 bank = shore * (0.85 + 0.3 * n1.g) * (1.0 + (n1.b - 0.5) * 0.4);
    c = mix(bank, c, smoothstep(0.35, 1.1, y + (n2.b - 0.5) * 0.7));
    vec3 cess = mix(vec3(0.30, 0.27, 0.24), vec3(0.42, 0.38, 0.33), n1.g) * (0.8 + 0.4 * n1.b);
    c = mix(c, cess, smoothstep(4.6, 2.6, v_uv.x + (n1.r - 0.5) * 2.0) * (1.0 - 0.45 * white));
    c = mix(c, cess * 1.08, v_uv.y * smoothstep(0.30, 0.55, n2.r + 0.28) * (0.85 - 0.5 * white));
    vec3 mud = bed * (0.7 + 0.5 * n2.g) * (1.0 + (n1.r - 0.5) * 0.6);
    c = mix(mud, c, smoothstep(-0.4, 0.05, y));
    c *= mix(0.66, 1.0, max(white, smoothstep(0.02, 0.30, y)));
    n.xz += (n1.rg - 0.5) * 0.3 * fine;
    float sun = max(dot(normalize(n), normalize(-light_dir)), 0.0);
    vec3 rgb = c * (ambient + light_color * sun);
    if (y < 0.0) {
        float way = -y * (1.0 + 0.35 / max(0.3, abs(normalize(eye - v_world).y)));
        rgb = mix(deep * (ambient + light_color * 0.7), rgb, exp(-way * dark));
    }
    float fog = clamp((far - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    frag = vec4(mix(rgb, fog_color, fog), 1.0);
}
"""

SKY_AT = """
uniform sampler2D sky_a, sky_b;
uniform float sky_k;
vec3 sky_at(vec3 d) {
    vec2 at = vec2(atan(d.x, -d.z) / 6.2831853 + 0.5, 1.0 - acos(clamp(d.y, -1.0, 1.0)) / 3.1415927);
    return mix(textureLod(sky_a, at, 0.0).rgb, textureLod(sky_b, at, 0.0).rgb, sky_k);
}
"""

WATER_FS = """#version 300 es
precision highp float;
in highp vec3 v_world;
in highp vec2 v_uv;          // how deep it is here
uniform sampler2D noise;
uniform vec3 light_dir, light_color, ambient, fog_color, eye, deep;
uniform float fog_near, fog_far, time, rough, sea;
out vec4 frag;
""" + SKY_AT + """
float wave(vec2 p) {
    return texture(noise, p * 0.021 + time * vec2(0.008, 0.006)).r * 1.6
         + texture(noise, p.yx * 0.067 - time * vec2(0.013, 0.017)).g * 0.5
         + texture(noise, p * 0.25 + time * vec2(-0.03, 0.041)).b * 0.10;
}
void main() {
    vec2 p = v_world.xz;
    float far = distance(eye, v_world), depth = v_uv.x;
    vec3 v = normalize(eye - v_world);
    float fog = clamp((far - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    float e = 0.15 + far * 0.010;
    float h = wave(p);
    vec2 d = vec2(wave(p + vec2(e, 0.0)) - h, wave(p + vec2(0.0, e)) - h) / e;
    vec3 n = normalize(vec3(-d.x * rough, 1.0, -d.y * rough));
    vec3 r = reflect(-v, n);
    r.y = abs(r.y);
    vec3 sky = sky_at(normalize(r));
    float az = atan(r.x, r.z);
    float tops = texture(noise, vec2(az * 0.9, 0.31)).r * 0.9 + texture(noise, vec2(az * 5.0, 0.7)).b * 0.5;
    float line = 0.05 * (0.30 + tops);
    vec3 wood = vec3(0.09, 0.13, 0.08) * (ambient * 1.6 + light_color * 0.55);
    sky = mix(sky, wood, smoothstep(line + 0.02, line - 0.02, r.y) * 0.8 * (1.0 - sea));
    float fres = 0.03 + 0.97 * pow(1.0 - max(dot(n, v), 0.0), 5.0);
    vec3 body = deep * (ambient + light_color * 0.7) * 1.15;
    float murk = clamp(0.05 + depth * 0.10, 0.0, 0.6);
    float a = clamp(fres + murk, 0.0, 1.0);
    vec3 rgb = (sky * fres + body * murk) / max(a, 0.001);
    float glint = pow(max(dot(r, normalize(-light_dir)), 0.0), 260.0) * 1.8;
    rgb += light_color * glint;
    float w = sin(depth * 3.5 + time * 0.9 + texture(noise, p * 0.012).r * 7.0);
    float foam = sea * smoothstep(0.75, 0.98, w) * smoothstep(2.4, 0.4, depth) * (0.4 + texture(noise, p * 0.2).g);
    foam = max(foam, smoothstep(0.35, 0.0, depth) * smoothstep(0.45, 0.65, texture(noise, p * 0.2 + time * 0.02).r));
    rgb = mix(rgb, vec3(0.95) * (ambient + light_color * 0.8), foam * 0.7);
    a = max(max(a, foam * 0.7), min(1.0, glint)) * smoothstep(-0.05, 0.15, depth);
    frag = vec4(mix(rgb, fog_color, fog), max(a, fog));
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
""" + SKY_AT + """
uniform vec3 haze;
void main() {
    vec3 d = normalize(v_dir);
    frag = vec4(mix(haze, sky_at(d), smoothstep(-0.02, 0.10, d.y)), 1.0);
}
"""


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


def gravel_picture(n=128):
    """Ballast: tiling grey-brown stones, each with its own shade and a dark edge."""
    rng = np.random.default_rng(5)
    pts, shade = rng.random((420, 2)) * n, rng.uniform(0.62, 1.12, 420)
    y, x = np.mgrid[0:n, 0:n]
    first = np.full((n, n), 1e9)
    second, who = first.copy(), np.zeros((n, n), int)
    for k, (px, py) in enumerate(pts):
        dx, dy = np.abs(x - px), np.abs(y - py)
        d = np.minimum(dx, n - dx) ** 2 + np.minimum(dy, n - dy) ** 2
        near = d < first
        second = np.where(near, first, np.minimum(second, d))
        first, who = np.where(near, d, first), np.where(near, k, who)
    edge = np.clip((np.sqrt(second) - np.sqrt(first)) / 1.8, 0.35, 1.0)
    warm = rng.uniform(-0.03, 0.03, 420)[who]
    grey = shade[who] * edge
    return np.stack([grey * (0.47 + warm), grey * 0.44, grey * (0.41 - warm)], -1).astype(np.float32)


def brick_picture(w=160, h=512):
    """The lining of a tunnel, darker the farther in: across is 40 m of depth, up is round the arch."""
    rng = np.random.default_rng(8)
    y, x = np.mgrid[0:h, 0:w]
    row = y // 8
    course = (x + 5 * (row % 2)) // 10
    shade = rng.uniform(0.75, 1.1, (h // 8 + 1, w // 10 + 2))[row, course]
    shade = np.where((y % 8 == 0) | ((x + 5 * (row % 2)) % 10 == 0), 0.55, shade)
    deep = gloom(x / w * 40.0) * shade
    return np.stack([deep * 0.50, deep * 0.36, deep * 0.30], -1).astype(np.float32)


def gloom(depth):
    """How light it is so far into a tunnel, 1 in the open."""
    return 0.10 + 0.90 * np.exp(-np.maximum(depth, 0.0) / 9.0)


# flat colours by number: sleepers, rails, the road, paint
PALETTE = ((0.25, 0.19, 0.14), (0.29, 0.22, 0.16), (0.22, 0.17, 0.13), (0.33, 0.27, 0.21), (0.54, 0.55, 0.58),
           (0.34, 0.22, 0.16), (0.24, 0.24, 0.25), (0.85, 0.85, 0.82))
WOOD, SHINE, RUST, TAR, PAINT = 0, 4, 5, 6, 7
# how a field looks at each stage of its work: (its top, its sides, how high it stands)
CROPS = {"wheat": ("wheat_top", "wheat_side", 0.8), "stubble": ("stubble", "stubble", 0.1),
         "ploughed": ("soil_ploughed", "soil_ploughed", 0.13), "windrows": ("stubble", "stubble", 0.1),
         "ley": ("ley_grass", "ley_grass", 0.08), "drilled": ("soil_drilled", "soil_drilled", 0.1)}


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
            self.k += dt / 7.0
            if self.k >= 1.0:
                self.a, self.k = self.b, 0.0

    def cut(self, name):
        """This sky at once."""
        if name not in self.made:
            self.made[name] = procgen.Sky(name, 4)
        self.a, self.b, self.k = name, name, 0.0

    def lights(self):
        a, b = (self.made[n].apply(procgen.Lights()) for n in (self.a, self.b))
        for name in ("sun_dir", "sun", "ambient", "fog"):
            setattr(a, name, tuple(p + (q - p) * self.k for p, q in zip(getattr(a, name), getattr(b, name))))
        return a

    def bind(self, shader, unit):
        for i, n in enumerate((self.a, self.b)):
            if n not in self.tex:
                self.tex[n] = scene.Texture(self.made[n].pixels, mipmaps=False)
            self.tex[n].bind(unit + i)
            shader.set("sky_a" if i == 0 else "sky_b", unit + i)
        shader.set("sky_k", self.k)

    def draw(self, r):
        s = self.shader.use()
        rot = np.array(r.camera.view_matrix(), np.float32)
        rot[:3, 3] = 0
        s.set("view_rot", rot)
        s.set("projection", r.camera.projection_matrix(r.aspect))
        s.set("haze", r.lights.fog)
        self.bind(s, 0)
        g.glDepthMask(False)
        g.glDepthFunc(g.GL_LEQUAL)
        g.glDisable(g.GL_CULL_FACE)
        self.cube.draw()
        g.glDepthFunc(g.GL_LESS)
        g.glDepthMask(True)
        r.resume()


# --------------------------------------------------------------------------- the line and all that's beside it

class Seen:
    """Meshes spread over the country, and which of them there's any need to draw."""

    def __init__(self):
        self.items, self.box, self.reach = [], [], []
        self._made = None

    def add(self, item, bounds, reach):
        self.items.append(item)
        self.box.append(np.concatenate([np.asarray(bounds[0], float), np.asarray(bounds[1], float)]))
        self.reach.append(reach)
        self._made = None

    def pick(self, r):
        """The items in view and near enough."""
        if not self.items:
            return []
        if self._made is None:
            b = np.array(self.box)
            mid = (b[:, :3] + b[:, 3:]) / 2
            self._made = mid, np.linalg.norm(b[:, 3:] - mid, axis=1), np.array(self.reach)
        mid, size, reach = self._made
        cam = r.camera
        m = np.asarray(cam.projection_matrix(r.aspect), float) @ np.asarray(cam.view_matrix(), float)
        ok = np.linalg.norm(mid - np.asarray(cam.position, float), axis=1) - size < reach
        for row in (m[3] + m[0], m[3] - m[0], m[3] + m[1], m[3] - m[1], m[3]):
            ok &= mid @ row[:3] + row[3] > -size * np.linalg.norm(row[:3])
        return [self.items[k] for k in np.nonzero(ok)[0]]


def ribbon(P, yaw, profile, uv, low=0.0):
    """Quads along points P (n, 3) with a cross-section: profile [(left, up), ...] going from right to left over the
    top. uv(k, points): the pictures' coordinates along the profile's point k. Returns
    (positions, normals, uvs, tris)."""
    left = np.stack([np.cos(yaw), np.zeros_like(yaw), -np.sin(yaw)], 1)
    pos, nor, tex, tri, n = [], [], [], [], len(P)
    for k, ((u0, v0), (u1, v1)) in enumerate(zip(profile, profile[1:])):
        a = P + left * u0 + (0.0, v0 - low, 0.0)
        b = P + left * u1 + (0.0, v1 - low, 0.0)
        way = np.array((-(v1 - v0), u1 - u0)) / math.hypot(u1 - u0, v1 - v0)
        nn = left * way[0] + np.array((0.0, way[1], 0.0))
        base = 2 * n * k
        i = np.arange(n - 1) + base
        pos += [a, b]
        nor += [nn, nn]
        tex += [uv(k, a), uv(k + 1, b)]
        tri.append(np.concatenate([np.stack([i, i + 1, i + n], 1), np.stack([i + n, i + 1, i + n + 1], 1)]))
    return np.concatenate(pos), np.concatenate(nor), np.concatenate(tex), np.concatenate(tri)


def soil_picture(name, n=128):
    """The ground of a field: one of the farm atlas's tiles, on its own."""
    return np.clip(np.asarray(texgen.painter_for(name)(n, np.random.default_rng(5)), np.float32) / 255, 0, 1)


def drape(L, f, a, b, up, lines=2.0):
    """The part of a field f from a to b across its rows, laid over the ground and standing up above it, with sides.
    Returns its (top, sides), each (positions, normals, uvs, tris)."""
    us = np.linspace(a, b, max(2, math.ceil((b - a) / 3.5) + 1))
    vs = np.linspace(-f["l"] / 2, f["l"] / 2, math.ceil(f["l"] / 3.5) + 1)
    U, V = np.meshgrid(us, vs)
    c, s = math.cos(f["turn"]), math.sin(f["turn"])
    X, Z = f["x"] + U * c + V * s, f["z"] - U * s + V * c
    P = np.stack([X, L.height(X, Z) + up, Z], -1)
    h, w = U.shape
    k = (np.arange(h - 1)[:, None] * w + np.arange(w - 1)[None, :]).ravel()
    N = np.tile((0.0, 1.0, 0.0), (h * w, 1))
    top = (P.reshape(-1, 3), N, np.stack([V, U], -1).reshape(-1, 2) / lines,      # (the rows run along u)
           np.concatenate([np.stack([k, k + w, k + w + 1], 1), np.stack([k, k + w + 1, k + 1], 1)]))
    rim = np.concatenate([P[0], P[1:, -1], P[-1, ::-1][1:], P[::-1, 0][1:]])      # once round the edge
    n, way = len(rim), np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rim, axis=0), axis=1))])
    out = rim - rim.mean(0)
    out[:, 1] = 0
    out /= np.linalg.norm(out, axis=1, keepdims=True)
    i, tall = np.arange(n - 1), up + 0.8
    sides = (np.concatenate([rim, rim - (0.0, tall, 0.0)]), np.concatenate([out, out]),
             np.concatenate([np.stack([way, np.zeros(n)], 1), np.stack([way, np.full(n, tall)], 1)]),
             np.concatenate([np.stack([i, i + 1, i + n], 1), np.stack([i + n, i + 1, i + n + 1], 1)]))
    return top, sides


def join(parts):
    """Several (positions, normals, uvs, tris) as one scene.Mesh."""
    at, tris = 0, []
    for p in parts:
        tris.append(p[3] + at)
        at += len(p[0])
    return scene.Mesh(*(np.concatenate([p[k] for p in parts]).astype(np.float32) for k in range(3)),
                      indices=np.concatenate(tris))


def flat(colour):
    """uv() for one of the palette's colours."""
    return lambda k, p: np.full((len(p), 2), ((colour + 0.5) / len(PALETTE), 0.5))


BOX = np.array([[0, 1, 0], [1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1]], float)


def ties(at, yaw, rng, low=0.0):
    """Sleepers: boxes at points, each turned its own way."""
    n = len(at)
    left = np.stack([np.cos(yaw), np.zeros(n), -np.sin(yaw)], 1)
    fore = np.stack([np.sin(yaw), np.zeros(n), np.cos(yaw)], 1)
    up = np.tile((0.0, 1.0, 0.0), (n, 1))
    mid = at + (0.0, 0.27 - low, 0.0)
    axes = {0: left * 1.29, 1: up * 0.07, 2: fore * 0.125}
    pos, nor = [], []
    for face in BOX:
        k = int(np.argmax(np.abs(face)))
        out = axes[k] * face[k]
        a, b = axes[(k + 1) % 3], axes[(k + 2) % 3]
        if face[k] < 0:
            a, b = b, a
        pos.append(np.stack([mid + out - a - b, mid + out + a - b, mid + out + a + b, mid + out - a + b], 1))
        nor.append(np.repeat((out / np.linalg.norm(out, axis=1, keepdims=True))[:, None], 4, 1))
    pos, nor = np.stack(pos, 1).reshape(-1, 3), np.stack(nor, 1).reshape(-1, 3)
    shade = (rng.integers(0, 4, n) + 0.5) / len(PALETTE)
    uv = np.stack([np.repeat(shade, 20), np.full(n * 20, 0.5)], 1)
    q = np.arange(n * 5)[:, None] * 4
    return pos, nor, uv, np.concatenate([q + (0, 1, 2), q + (0, 2, 3)])


@functools.lru_cache(4)
def slab(size):
    return fonts.font(style="slab", size=size)


def lettering(text, size=40, ink=(30, 34, 40), back=(240, 236, 220), wide=None):
    """A board with words on it, as a picture; wide: how many times as wide as it's high."""
    im = slab(size).render(text).astype(np.float32) / 255
    h, w = im.shape[:2]
    H = int(h * 1.25)
    W = max(int(w + h * 0.7), int(H * wide) if wide else 0)
    if wide and W > H * wide:
        H = int(W / wide)
    out = np.ones((H, W, 3), np.float32) * np.array(back) / 255
    y, x = (H - h) // 2, (W - w) // 2
    a = im[..., 3:4]
    out[y:y + h, x:x + w] = out[y:y + h, x:x + w] * (1 - a) + np.array(ink) / 255 * a
    return out


def board_mesh(w, h):
    """A picture w by h metres facing +z, its middle at the origin."""
    p = [(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)]
    return scene.Mesh(p, [(0, 0, 1)] * 4, [(0, 0), (1, 0), (1, 1), (0, 1)], indices=[0, 1, 2, 0, 2, 3])


def person_key(p):
    """What a person's model is kept under."""
    return json.dumps([p["asset"], p["variant"], p["seed"], p["params"]], sort_keys=True)


class Country:
    """A line as it's drawn: the land, the water, the track, its works, and what's beside it."""

    ground = surface = noise = None

    def __init__(self, line):
        self.line, self.look = line, LOOKS[line.theme]
        self.land, self.water, self.track, self.sleepers = Seen(), Seen(), Seen(), Seen()
        self.things, self.signs, self.bores, self.farm = Seen(), Seen(), [], Seen()
        if Country.ground is None:
            Country.ground = scene.Shader(LAND_VS, GROUND_FS)
            Country.surface = scene.Shader(LAND_VS, WATER_FS)
            Country.noise = scene.Texture(noise_picture())
            Country.gravel = scene.Texture(gravel_picture())
            Country.brick = scene.Texture(brick_picture(), repeat=False)
            Country.soil = {}
            Country.palette = scene.Texture(np.array(PALETTE, np.float32)[None], smooth=False, mipmaps=False)

    def dark(self, s):
        """How light it is on the line so far round: less in the tunnels."""
        L = self.line
        for a, b in L.tunnels:
            if L._to(a, s) < L._to(a, b):
                return float(gloom(min(L._to(a, s), L._to(s, b))))
        return 1.0

    def make(self):
        """Builds it a step at a time, yielding (share done, what's being done)."""
        yield 0.0, "Raising the hills"
        self.make_land()
        yield 0.12, "Laying the track"
        self.make_track()
        yield 0.3, "Bridging the river"
        self.make_works()
        yield 0.36, "Building the stations"
        S = self.line.scenery()
        self.beasts, self.folk = S["beasts"], S["folk"]
        sites, made = {}, {}

        def build(asset, variant, seed, kw=()):                     # (each model once, however often it's used)
            k = asset, variant, seed, kw
            if k not in made:
                made[k] = procgen.build(asset, variant, seed, **dict(kw))
            return made[k]
        for asset, variant, seed, x, y, z, turn, kw in S["places"]:
            key = asset, variant, seed, tuple(sorted(kw.items()))
            sites.setdefault((round(x / 260), round(z / 260)), {}).setdefault(key, []).append(
                procgen.yaw_matrix(x, y, z, math.degrees(turn)))
        for x, y, z, h in S["poles"]:
            sites.setdefault((round(x / 260), round(z / 260)), {}).setdefault(
                ("railway/prop", "telegraph_pole", 1, ()), []).append(procgen.yaw_matrix(x, y - 0.1, z,
                                                                                         math.degrees(h)))
        for n, group in enumerate(sites.values()):
            yield 0.36 + 0.3 * n / len(sites), "Building the stations"
            s = procgen.Static.many([(build(*key), ms) for key, ms in group.items()])
            self.things.add(s, s.bounds, 1100.0)
        fields, small = {}, {}
        for (asset, variant, seed), ps in S["plants"].items():
            low = (asset, variant) in {q[:2] for q in R.SCENES[self.line.theme]["low"]}
            for x, y, z, turn, size in ps:
                (small if low else fields).setdefault((round(x / 190), round(z / 190)), {}).setdefault(
                    (asset, variant, seed), []).append(procgen.yaw_matrix(x, y, z, math.degrees(turn), size))
        every = [(q, 750.0) for q in fields.values()] + [(q, 240.0) for q in small.values()]
        for n, (group, reach) in enumerate(every):
            if n % 8 == 0:
                yield 0.66 + 0.26 * n / len(every), "Planting trees"
            s = procgen.Static.many([(build(*key), ms) for key, ms in group.items()])
            self.things.add(s, s.bounds, reach)
        yield 0.92, "Out in the fields"
        self.make_farms(S["fields"])
        yield 0.96, "Painting the signs"
        self.make_signs()

    def make_land(self):
        L = self.line
        H = L.H.astype(np.float64)
        near = np.minimum(np.asarray(L.near, float), 60.0)
        xs, zs = L.x0 + np.arange(L.nx) * R.CELL, L.z0 + np.arange(L.nz) * R.CELL
        for d in (40.0, 120.0, 320.0, 700.0):
            H, near = np.pad(H, 1, mode="edge"), np.pad(near, 1, mode="edge")
            xs = np.concatenate([[xs[0] - d], xs, [xs[-1] + d]])
            zs = np.concatenate([[zs[0] - d], zs, [zs[-1] + d]])
            for edge in (H[0], H[-1], H[:, 0], H[:, -1]):
                edge[edge > 0] += 0.05 * d
        X, Z = np.meshgrid(xs, zs)
        gx, gz = np.gradient(H, xs, axis=1), np.gradient(H, zs, axis=0)
        n = np.stack([-gx, np.ones_like(H), -gz], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        town = np.zeros_like(H)
        for s, a, b, out in [(st["s"], -100, 100, 24) for st in L.stations] + \
                [(w["s"], -95, 60, 30) for w in L.works] + [(L.yard["s"], -40, 130, 26)]:
            cx, _, cz, h = L.beside(s)
            u = (X - cx) * math.sin(h) + (Z - cz) * math.cos(h)
            o = (X - cx) * math.cos(h) - (Z - cz) * math.sin(h)
            town = np.maximum(town, (u > a) & (u < b) & (o > -out) & (o < 9))
        P, UV = np.stack([X, H, Z], -1), np.stack([near, town], -1)
        W, D = np.stack([X, np.zeros_like(H), Z], -1), np.stack([-H, np.zeros_like(H)], -1)
        step = 32
        for j in range(0, len(zs) - 1, step):
            for i in range(0, len(xs) - 1, step):
                cut = slice(j, j + step + 1), slice(i, i + step + 1)
                p = P[cut].reshape(-1, 3)
                h, w = P[cut].shape[:2]
                a = (np.arange(h - 1)[:, None] * w + np.arange(w - 1)[None, :]).ravel()
                tris = np.stack([a, a + w + 1, a + 1, a, a + w, a + w + 1], 1).reshape(-1, 3)
                mesh = scene.Mesh(p, n[cut].reshape(-1, 3), UV[cut].reshape(-1, 2), indices=tris)
                self.land.add(mesh, mesh.bounds, 1e9)
                wet = tris[(p[:, 1][tris] < 0.02).any(1)]
                if len(wet):
                    up = np.tile((0.0, 1.0, 0.0), (len(p), 1))
                    mesh = scene.Mesh(W[cut].reshape(-1, 3), up, D[cut].reshape(-1, 2), indices=wet)
                    self.water.add(mesh, mesh.bounds, 1e9)

    def make_track(self):
        """Ballast, sleepers and rails along every road, in pieces; short ones in the dark of the tunnels."""
        L, rng = self.line, np.random.default_rng(2)
        half = 1.435 / 2
        bed = [(-1.8, -0.35), (-1.3, 0.2), (1.3, 0.2), (1.8, -0.35)]
        laid = []
        gravel = lambda k, p: p[:, (0, 2)] / 1.7  # noqa: E731
        order = {"main": 0, "station": 0, "loop": 1, "siding": 1, "shunt": 2, "yard": 3}
        for road in sorted(L.roads.values(), key=lambda q: order[q.kind]):
            low = 0.012 * order[road.kind]
            n, k = len(road.P), 0
            old = np.concatenate(laid) if order[road.kind] else None
            while k < n - 1:
                s = getattr(road, "s0", 0.0) + k * road.step
                inside = any(L._to(a - 12, s) < L._to(a - 12, b + 12) for a, b in L.tunnels)
                e = min(n - 1, k + (4 if inside else 32))
                P, yaw = road.P[k:e + 1], road.yaw[k:e + 1]
                tint = self.dark(s + (e - k) * road.step / 2) if inside else 1.0
                ballast = join([ribbon(P, yaw, bed, gravel, low)])
                rails = []
                for x in (-half, half):
                    rails.append(ribbon(P, yaw, [(x - 0.036, RAIL), (x + 0.036, RAIL)], flat(SHINE), low))
                    rails.append(ribbon(P, yaw, [(x - 0.07, 0.33), (x - 0.036, RAIL)], flat(RUST), low))
                    rails.append(ribbon(P, yaw, [(x + 0.036, RAIL), (x + 0.07, 0.33)], flat(RUST), low))
                rails = join(rails)
                self.track.add((ballast, rails, tint), ballast.bounds, 1000.0)
                at = np.arange(k * road.step + 0.3, e * road.step, 0.68) / road.step
                i = np.arange(n)
                Q = np.stack([np.interp(at, i, road.P[:, c]) for c in range(3)], 1)
                turn = np.interp(at, i, road.yaw)
                if old is not None:
                    close = np.array([np.min((old[:, 0] - x) ** 2 + (old[:, 1] - z) ** 2) for x, _, z in Q])
                    Q, turn = Q[close > 1.9], turn[close > 1.9]
                if len(Q):
                    mesh = join([ties(Q, turn + rng.normal(0, 0.012, len(Q)), rng, low)])
                    self.sleepers.add((mesh, tint), mesh.bounds, 170.0)
                k = e
            laid.append(np.stack([np.interp(np.arange(0, n - 1, 0.25), np.arange(n), road.P[:, c]) for c in (0, 2)], 1))

    def make_works(self):
        """Bridges, the tunnel, level crossings and buffer stops."""
        L, put = self.line, []
        for b in L.bridges:
            a, far = b["s0"] - 7.0, L._to(b["s0"], b["s1"]) + 14.0
            n = max(1, round(far / (21.0 if b["kind"] == "girder" else 30.0)))
            ends = [L.beside(a + far * k / n)[:3] for k in range(n + 1)]
            long = max(math.dist(p, q) for p, q in zip(ends, ends[1:]))
            tall = round(min(38.0, max(4.0, ends[n // 2][1] - b["floor"] + 2.0)), 1)
            kw = dict(height=tall) if b["kind"] == "viaduct" else {}
            model = procgen.build("railway/track", "girder_bridge" if b["kind"] == "girder" else "viaduct", 1,
                                  length=round(long, 2), bare=True, **kw)
            put.append((model, [scene.translate(*p) @ scene.rotate_y(math.degrees(math.atan2(q[0] - p[0], q[2] - p[2])))
                                @ scene.rotate_x(-math.degrees(math.atan2(q[1] - p[1], math.hypot(q[0] - p[0],
                                                                                                 q[2] - p[2]))))
                                for p, q in zip(ends, ends[1:])]))
        self.mouths = []
        for a, b in L.tunnels:
            mats = []
            for s, k in ((a, 1), (b, -1)):
                x, y, z, h = L.beside(s - k * 1.0)
                h += 0.0 if k > 0 else math.pi
                way = math.sin(h), math.cos(h)
                self.mouths.append(((x, y, z, 0.0), (*way, 12.0, 24.0)))
                mats.append(procgen.yaw_matrix(x - way[0] * 6.6, y, z - way[1] * 6.6, math.degrees(h)))
            put.append((procgen.build("railway/track", "tunnel_portal", 1, bare=True), mats))
            self.make_bore(a, b)
        put.append((procgen.build("railway/track", "buffer_stop", 1, bare=True), [
            procgen.yaw_matrix(*np.add(r.at(s), (-math.sin(h) * 5.4, 0, -math.cos(h) * 5.4)), math.degrees(h))
            for r, s, h in self.ends()]))
        for model, mats in put:
            s = procgen.Static.many([(model, mats)])
            self.things.add(s, s.bounds, 1100.0)
        self.gates = procgen.Rig(procgen.build("railway/track", "level_crossing", 1, bare=True))
        for s in L.crossings:                                       # the road to a level crossing
            parts = []
            for side in (-1, 1):
                off = np.arange(4.6, 78.0, 3.0)
                P = []
                for o in off:
                    x, y, z, h = L.beside(s, side * o)
                    ease = min(1.0, (o - 4.6) / 12.0)
                    P.append((x, (y + 0.42) * (1 - ease) + (L.height(x, z) + 0.16) * ease, z))
                P = np.array(P)
                yaw = np.full(len(P), h + side * math.pi / 2)
                parts.append(ribbon(P, yaw, [(-3.4, -0.6), (-3.0, 0.0), (3.0, 0.0), (3.4, -0.6)], flat(TAR)))
                parts.append(ribbon(P, yaw, [(-0.07, 0.012), (0.07, 0.012)], flat(PAINT)))
            mesh = join(parts)
            self.track.add((None, mesh, 1.0), mesh.bounds, 500.0)

    def ends(self):
        """(road, how far along, which way it faces) of each buffer stop."""
        for r in self.line.roads.values():
            for end in (0, 1):
                if (r.name, end) not in self.line.ends:
                    s = r.length if end else 0.0
                    yield r, s, r.heading(s) + (0.0 if end else math.pi)

    def make_bore(self, a, b):
        """The inside of a tunnel."""
        L = self.line
        far = L._to(a, b) + 2.0
        s = np.linspace(0, far, max(3, int(far / 3)))
        at = np.array([L.beside(a - 1.0 + q) for q in s])
        deep = np.minimum(s, far - s) / 40.0
        wide, spring, n = 2.7, 2.9, 10
        prof = [(wide, -0.3)] + [(wide * math.cos(math.pi * k / n), spring + 2.7 * math.sin(math.pi * k / n))
                                 for k in range(n + 1)] + [(-wide, -0.3)]
        floor = ribbon(at[:, :3], at[:, 3], [(-wide, 0.02), (wide, 0.02)],
                       lambda k, p: np.stack([deep, np.full(len(p), 0.1 * k)], 1))
        way = np.concatenate([[0], np.cumsum([math.dist(p, q) for p, q in zip(prof, prof[1:])])])
        uv = lambda k, p: np.stack([deep, np.full(len(p), way[k] / way[-1])], 1)  # noqa: E731
        self.bores.append(join([ribbon(at[:, :3], at[:, 3], prof, uv), floor]))

    def make_farms(self, fields):
        """The fields beside the line, partly worked, with the machines at work in them."""
        for f in fields:
            half, edge = f["w"] / 2, (f["worked"] - 0.5) * f["w"]
            for crop, a, b in zip(R.FARMING[f["work"]], (edge, -half), (half, edge)):
                *looks, up = CROPS[crop]
                for look, part in zip(looks, drape(self.line, f, a, b, up)):
                    if look not in Country.soil:
                        Country.soil[look] = scene.Texture(soil_picture(look))
                    mesh = join([part])
                    self.farm.add((mesh, look), mesh.bounds, 1400.0)
            put = {}
            for what, x, y, z, turn in f["gear"]:
                put.setdefault(what, []).append(procgen.yaw_matrix(x, y + 0.1, z, math.degrees(turn)))
            s = procgen.Static.many([(procgen.build(*what, 1) if "/" in what[0]
                                      else farming.rig(*what, seed=f["seed"]), ms) for what, ms in put.items()])
            self.things.add(s, s.bounds, 520.0)

    def make_signs(self):
        """Names on the platforms, speed boards, and boards that say to whistle."""
        L = self.line
        board, post = procgen.build("railway/prop", "name_board", 1), procgen.build("railway/prop", "speed_board", 1)
        plate, small = board_mesh(2.8, 0.56), board_mesh(0.92, 0.72)
        boards, posts = [], []
        for st in L.stations:
            tex = scene.Texture(lettering(st["name"], wide=5.0), repeat=False)
            for u, off, turn in ((-41, -4.7, 1), (13, -4.7, 1), (45, -4.7, 1), (-24, R.GAP + 4.7, -1),
                                 (34, R.GAP + 4.7, -1)):
                x, y, z, h = L.beside(st["s"] + u, off)
                m = procgen.yaw_matrix(x, y + 1.2, z, math.degrees(h) + 90 * turn)
                boards.append(m)
                self.sign(plate, m @ scene.translate(0, 2.0, 0.055), tex, 260.0)
        for s, name in [(w["s"] - 60, w["name"]) for w in L.works] + [(L.yard["s"] + 118, L.yard["name"])]:
            tex = scene.Texture(lettering(name, wide=5.0), repeat=False)
            for u, turn in ((0, 180), (0.12, 0)):
                x, y, z, h = L.beside(s + u, 3.6)
                m = procgen.yaw_matrix(x, y, z, math.degrees(h) + turn)
                self.sign(plate, m @ scene.translate(0, 2.0, 0.055), tex, 260.0)
            boards.append(m)
        for s, kmh in L.boards:
            tex = scene.Texture(lettering(str(kmh), back=(250, 214, 70), wide=1.28), repeat=False)
            x, y, z, h = L.beside(s, -2.9)
            m = procgen.yaw_matrix(x, y + 0.2, z, math.degrees(h) + 180)
            posts.append(m)
            self.sign(small, m @ scene.translate(0, 1.9, 0.04), tex, 300.0)
        tex = scene.Texture(lettering("W", ink=(240, 240, 235), back=(28, 30, 34), wide=1.28), repeat=False)
        for s in L.crossings:
            x, y, z, h = L.beside(s - 260, -2.9)
            m = procgen.yaw_matrix(x, y + 0.2, z, math.degrees(h) + 180)
            posts.append(m)
            self.sign(small, m @ scene.translate(0, 1.9, 0.04), tex, 300.0)
        for model, mats in ((board, boards), (post, posts)):
            for m in mats:
                s = procgen.Static.many([(model, [m])])
                self.things.add(s, s.bounds, 260.0)

    def sign(self, mesh, m, tex, reach):
        at = m[:3, 3]
        self.signs.add((mesh, m, tex), (at - 1.5, at + 1.5), reach)

    # -- drawing

    def _common(self, s, r, t):
        L = r.lights
        for name, v in (("view", r.camera.view_matrix()), ("projection", r.camera.projection_matrix(r.aspect)),
                        ("light_dir", L.sun_dir), ("light_color", L.sun), ("ambient", L.ambient),
                        ("eye", r.camera.position), ("fog_color", L.fog), ("fog_near", L.fog_near),
                        ("fog_far", L.fog_far or 1e9), ("time", t), ("noise", 0), ("deep", self.look[5])):
            s.set(name, v)
        self.noise.bind(0)

    def draw(self, r, t):
        s = self.ground.use()
        self._common(s, r, t)
        for name, v in zip(("shore", "land", "land2", "rock", "bed", "deep", "dark"), self.look):
            s.set(name, v)
        s.set("white", WHITE.get(self.line.theme, 0.0))
        eye = r.camera.position
        near = sorted(self.mouths, key=lambda q: math.dist(q[0][:3], eye))
        for k in range(4):
            hole, way = near[k] if k < len(near) else ((0, -1e4, 0, 0), (0, 1, 0, 0))
            s.set(f"holes[{k}]", hole)
            s.set(f"ways[{k}]", way)
        for mesh in self.land.pick(r):
            mesh.draw()
        r.resume()
        for ballast, rails, k in self.track.pick(r):
            tint = (k, k, k, 1)
            if ballast is not None:
                r.draw(ballast, None, self.gravel, tint)
            r.draw(rails, None, self.palette, tint)
        for mesh, k in self.sleepers.pick(r):
            r.draw(mesh, None, self.palette, (k, k, k, 1))
        for mesh, look in self.farm.pick(r):
            r.draw(mesh, None, self.soil[look])
        for mesh in self.bores:
            r.draw(mesh, None, self.brick)
        for s in self.things.pick(r):
            s.draw(r)
        for mesh, m, tex in self.signs.pick(r):
            r.draw(mesh, m, tex)

    def draw_water(self, r, t, heavens, wet):
        s = self.surface.use()
        self._common(s, r, t)
        s.set("rough", 0.13 + 0.12 * self.look[7] + 0.06 * wet)
        s.set("sea", self.look[7])
        heavens.bind(s, 1)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glDepthMask(False)
        for mesh in self.water.pick(r):
            mesh.draw()
        g.glDepthMask(True)
        g.glDisable(g.GL_BLEND)
        r.resume()


def dot_sheet():
    """A soft dot and a disc: steam, lamps, marks."""
    n = 64
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    d = np.hypot((x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1)
    out = []
    for a in (np.clip(1 - d, 0, 1) ** 1.2, np.clip((0.95 - d) * 10, 0, 1)):
        im = np.full((n, n, 4), 255, np.uint8)
        im[..., 3] = (a * 255).astype(np.uint8)
        out.append(im)
    return procgen.SpriteSheet(out)


SOFT, DISC = range(2)


def clock(hour):
    return f"{int(hour) % 24:02d}:{int(hour * 60) % 60:02d}"


def far_off(m):
    return f"{m / 1000:.1f} km" if m >= 1000 else f"{max(0, m):.0f} m" if m >= 10 else f"{m:.1f} m"


# --------------------------------------------------------------------------- the game

class Game:
    def __init__(self):
        self.state = "title"            # title, loading, board, play, pause, result
        self.slot = saves.Slot("tansy_vale_railway")
        self.career = self.line = self.land = self.shift = self.loader = self.sounds = self.helper = None
        self.radio = talk.Radio(gap=16.0, priority=PRIORITY)
        self.opt = {"speak": True, "fireman": True, "music": True, "view": "beside"}
        self.cam = scene.Camera(fov=60, near=0.25, far=1700)
        self.view, self.yaw, self.pitch, self.far = "cab", 0.0, 0.0, 26.0
        self.t = self.lever = 0.0
        self.centred, self.count = True, 1
        self.msg, self.msg_t, self.fade, self.shake = "", 0.0, 0.0, 0.0
        self.models, self.still = {}, {}
        self.crowd, self.dressed = [], {}
        self.puffs, self.beat, self.joint_at, self.bell, self.squeal, self.wet = [], 0.0, 0.0, 0.0, 0.0, 0.0
        self.loops, self.tune, self.cabs = {}, None, {}
        self.anchor = self.eye = None
        self.result, self.after, self.tab, self.last_kind, self.hidden = None, 0.0, None, None, 0.0
        self.driven, self.dark = 0.0, 1.0
        self.fx = None

    # -- coming on duty

    def begin(self, career, theme=None):
        self.career = career
        self.guard = voices.Barks(voices.voice("elder", 9), voices.Language(9, style="soft"), SAYS, False, MOODS, 9)
        self.go(theme or career.lines[0])

    def go(self, theme):
        """To a line: it's made if it isn't the one we're on."""
        self.stop_sounds()
        self.shift = self.helper = None
        if self.line is not None and (self.line.theme, self.line.seed) == (theme, self.career.line_seed(theme)):
            self.arrive()
            return
        self.loader, self.then = procgen.Loader(self.build(theme), R.THEMES[theme]["title"]), self.arrive
        self.state = "loading"

    def build(self, theme):
        yield 0.0, "Surveying the line"
        line = R.Line(self.career.line_seed(theme), theme)
        if self.sounds is None:
            self.dots, self.fx = dot_sheet(), procgen.Effects()
            self.sounds = True
            self.lamp = scene.Mesh.sphere(1.0)
        land = Country(line)
        for part, text in land.make():
            yield 0.05 + 0.75 * part, text
        yield 0.80, "Painting the sky"
        self.heavens = Heavens("day")
        self.arm = self.rig("railway/prop", "semaphore", 1)
        yield 0.84, "Waking the passengers"
        for part in self.gather("clear"):
            yield 0.84 + 0.1 * part, "Waking the passengers"
        for asset, v, _ in (R.SCENES[theme]["beast"],):
            self.rig(asset, v, 1)
        yield 0.94, "Turning out the herds"
        mats = [procgen.yaw_matrix(x, y, z, math.degrees(turn)) for x, y, z, turn in land.beasts]
        asset, v, _ = R.SCENES[theme]["beast"]
        for k in range(0, len(mats), 4):
            s = procgen.Static.many([(procgen.build(asset, v, 1), mats[k:k + 4])])
            land.things.add(s, s.bounds, 260.0)
        for name in ("chuff", "steam_whistle", "diesel_horn", "rail_joint", "coupling", "rail_squeal", "steam_hiss",
                     "crossing_bell", "shovel_coal", "ui_click", "whistle"):
            procgen.sound(name)
        self.falling = procgen.Weather("snow" if theme == "fell" else "rain", box=(30.0, 14.0, 30.0), limit=800)
        i = np.linspace(0, len(line.ring.P) - 1, 160).astype(int)
        self.map = line.ring.P[i][:, (0, 2)]
        self.line, self.land = line, land
        yield 1.0, "Ready"

    def rig(self, asset, variant, seed=0, **kw):
        k = asset, variant, seed, tuple(sorted(kw.items()))
        if k not in self.models:
            self.models[k] = procgen.Rig(procgen.build(asset, variant, seed, **kw))
        return self.models[k]

    def gather(self, weather):
        """The people at the stations, dressed for the weather (yields the share of them done)."""
        weather = weather if weather in people.WEATHERS else "clear"
        self.crowd = people.crowd(CROWD, self.career.day, "station", weather)
        old, self.dressed = self.dressed, {}
        for k, p in enumerate(self.crowd):
            key = person_key(p)
            if key in old:
                self.dressed[key] = old[key]
            self.passenger(k)
            yield (k + 1) / CROWD

    def passenger(self, k):
        """(who, their moving model) of one of the crowd."""
        p = self.crowd[k % len(self.crowd)]
        key = person_key(p)
        if key not in self.dressed:
            m = people.build(p)
            self.dressed[key] = procgen.Rig(m, clips=procgen.clips(m, ["idle", "walk", p["clip"]]))
        return p, self.dressed[key]

    def arrive(self):
        """At the duty board."""
        self.state, self.fade, self.shift = "board", 1.0, None
        self.hour, self.weather = 10.0, "clear"
        self.heavens.cut("day")
        self.offers = self.career.offers(self.line)
        if self.opt["music"] and self.tune is None:
            self.tune = procgen.Music("village", 4, volume=0.10)
        self.save()

    def start(self, kind, duty):
        """On duty: the train's made up, then off."""
        self.last_kind = kind
        c = self.career
        self.shift = R.Shift(self.line, duty, c.engine, c.liveries.get(c.engine), seed=c.day,
                             fireman=self.opt["fireman"])
        self.loader = procgen.Loader(self.couple_up(), R.DUTIES[kind]["title"])
        self.then, self.state = self.off, "loading"

    def couple_up(self):
        cars = [q for r in self.shift.rakes for q in r.cars]
        for n, q in enumerate(cars):
            yield n / (len(cars) + 1), "Coupling up"
            self.model(q)
        for part in self.gather(self.shift.weather):
            yield 0.9, "Calling the passengers"
        E = self.shift.engine
        if E.name not in self.cabs:
            yield 0.95, "Polishing the brass"
            livery = self.career.liveries.get(E.name)
            kw = {"paint": livery} if livery else {}
            try:
                self.cabs[E.name] = procgen.Cockpit("cockpit/train", "steam" if E.steam else "diesel", **kw)
            except ValueError:
                self.cabs[E.name] = procgen.Cockpit("cockpit/train", "steam" if E.steam else "diesel")
        yield 1.0, "Ready"

    def model(self, car):
        """(moving, still) models of a vehicle."""
        k = car.asset, car.variant, car.seed, tuple(sorted(car.params.items()))
        if k not in self.still:
            rig = self.rig(car.asset, car.variant, car.seed, **car.params)
            self.still[k] = rig, procgen.Static(rig.model)
        return self.still[k]

    def off(self):
        s = self.shift
        self.state, self.fade = "play", 1.0
        self.lever, self.centred, self.count = 0.0, True, 1
        self.view, self.yaw, self.pitch = ("above" if s.duty.kind == "sort" else self.opt["view"]), 0.0, 0.0
        self.anchor = self.eye = None
        self.puffs, self.beat, self.joint_at, self.after, self.driven = [], 0.0, 0.0, 0.0, 0.0
        self.helper, self.helped, self.shake = None, False, 0.0
        self.heavens.cut(sky_name(s.hour, s.weather))
        self.say(s.duty.text, 7.0)
        self.talk("ready")
        self.start_sounds()
        look.take()

    def start_sounds(self):
        self.stop_sounds()
        if self.opt["music"]:
            self.tune = procgen.Music("village", 4, volume=0.06)
        self.loops = {"amb": procgen.play(AMBIENT[self.line.theme], 0.25, loop=True),
                      "roll": procgen.play("engine_tank", 0.0, 0.5, loop=True),
                      "wind": procgen.play("amb_wind", 0.0, 1.1, loop=True)}
        if not self.shift.engine.steam:
            self.loops["motor"] = procgen.play("engine_boat", 0.0, 0.6, loop=True)

    def stop_sounds(self):
        self.radio.stop()
        for v in [*self.loops.values(), self.tune]:
            if v is not None:
                v.stop()
        self.loops, self.tune = {}, None

    def save(self):
        c = self.career
        if c is not None and self.line is not None:
            self.slot.write(dict(career=c.to_dict(), theme=self.line.theme, opt=self.opt),
                            f"day {c.day}, {c.coins} coins, {c.renown} renown")

    def say(self, text, seconds=3.0):
        self.msg, self.msg_t = text, seconds

    def talk(self, event):
        self.radio.mode = "speak" if self.opt["speak"] else "text"
        self.radio.say(self.guard, event, "Guard Thimble", PRIORITY[event] >= 4)

    # -- driving

    def hands(self, f, dt):
        """What the driver does, on whatever they're using."""
        s = self.shift
        dx, dy = ctl.look(look)
        k = 2.6 / max(300.0, min(f.width, f.height) * 1.4)
        self.yaw += dx * k
        self.pitch = max(-1.0, min(0.9, self.pitch - dy * k))
        if self.view == "cab":
            self.yaw = max(-2.7, min(2.7, self.yaw))
        if ctl.wheel:
            self.far = max(12.0, min(90.0, self.far * 0.88 ** ctl.wheel))
        if self.helper is None:
            if lever_btn.fingers:
                _, y0, _, y1 = lever_btn.rect()
                v = 1.12 - 2.24 * (lever_btn.fingers[0].y - y0) / max(1.0, y1 - y0)
                self.lever = 0.0 if abs(v) < 0.12 else max(-1.0, min(1.0, v))
            by = ("w" in keys or "up" in keys) - ("s" in keys or "down" in keys)
            pads = ctl.pads
            if pads.active:
                by = pads.state.axes["rt"] - pads.state.axes["lt"] or by
            if not by:
                self.centred = True
            elif self.centred or self.lever:
                was = self.lever
                self.lever = max(-1.0, min(1.0, was + by * dt * (0.75 if was * by >= 0 else 1.6)))
                if was * self.lever < 0 or (was and not self.lever):    # it catches in the middle
                    self.lever, self.centred = 0.0, False
            if "x" in tapped:
                self.lever = 0.0
        if "space" in tapped or "h" in tapped or whistle_btn.pressed:
            s.whistle()
        if "c" in tapped or view_btn.pressed:
            self.turn_view()
        if self.helper is not None:
            return
        if ("e" in tapped or doors_btn.pressed) and not s.doors():
            self.say("They're still getting on" if s.open else "Stop with the engine at the mark first", 2.0)
        if ("r" in tapped or back_btn.pressed) and not s.reverse():
            self.say("Stop first", 1.5)
        if ("t" in tapped or points_btn.pressed) and not s.throw() and not s.events:
            self.say("No points of yours ahead", 1.5)
        if ("f" in tapped or coal_btn.pressed) and not s.fireman and not s.stoke():
            self.say("The firebox is full", 1.5)
        n = max(1, self.behind())
        self.count += ("period" in tapped or more_btn.pressed) - ("comma" in tapped or less_btn.pressed)
        for d in "123456789":
            if d in tapped:
                self.count = int(d)
        self.count = max(1, min(n, self.count))
        if ("u" in tapped or leave_btn.pressed) and self.behind():
            if s.uncouple(self.count):
                self.count = 1
            else:
                self.say("Stop first", 1.5)

    def behind(self):
        """How many vehicles could be left behind (or, pushed ahead, in front)."""
        cars = self.shift.you.cars
        return sum(1 for q in cars if not q.engine and q.variant != "tender")

    def turn_view(self, to=None):
        self.view = to or VIEWS[(VIEWS.index(self.view) + 1) % len(VIEWS)]
        if to is None and self.shift.duty.kind != "sort":
            self.opt["view"] = self.view
        self.yaw = self.pitch = 0.0
        self.anchor = self.eye = None
        procgen.play("ui_click", 0.2)

    def drive(self, f, dt):
        """A frame of the duty."""
        s = self.shift
        self.hands(f, dt)
        many = 4 if ("tab" in keys or fast_btn.held) and not s.over else 1
        for _ in range(many):
            if self.helper is not None:
                self.lever = float(self.helper.play(dt)["handle"])
                if self.helper.stuck:
                    self.helper = None
                    self.say("The inspector can't see a way to do it: over to you", 4.0)
                    continue
            was = s.you.odo
            s.step(dt, self.lever)
            self.driven += abs(s.you.odo - was)
            self.noises(dt)
            for e in s.pop_events():
                self.event(e)
        if s.over:
            self.after += dt
            if self.after > (3.5 if s.failed else 2.5):
                self.finish()

    def noises(self, dt):
        """Chuffs, rail joints, a bell at the crossing: what goes with the wheels turning."""
        s = self.shift
        y, E = s.you, s.engine
        v = abs(y.v)
        near = 1.0 if self.view == "cab" else 0.7
        if E.steam:
            wheel = 4.4 if E.name == "tank" else 6.0                # four beats to a turn
            self.beat += v * dt * 4 / wheel * (2.4 if s.slipping > 0 else 1.0)
            if self.beat >= 1.0:
                self.beat %= 1.0
                gap = max(1, int(v * 4 / wheel / 9) + 1)            # as fast as an ear can count them
                self.odd = (getattr(self, "odd", 0) + 1) % gap
                if s.power > 0.03 or v < 3:
                    if self.odd == 0:
                        procgen.play("chuff", (0.10 + 0.45 * s.power) * near, 0.92 + 0.012 * v
                                     + random.uniform(-0.03, 0.03))
                    self.puff(0.35 + 0.65 * s.power)
            if s.blowing and random.random() < dt * 3:
                self.puff(0.5, up=True)
        self.joint_at += v * dt
        if self.joint_at > 18.0:
            self.joint_at %= 18.0
            procgen.play("rail_joint", min(0.32, 0.08 + 0.012 * v) * near, 0.95 + 0.008 * v)
        self.squeal -= dt
        if s.brake > 0.35 and 0.4 < v < 5.0 and self.squeal <= 0:
            self.squeal = 1.6
            procgen.play("rail_squeal", 0.10 * near, 0.9)
        self.bell -= dt
        if self.bell <= 0:
            for k, at in enumerate(self.line.crossings):
                if s.closed(k):
                    self.bell = 0.62
                    procgen.play("crossing_bell", 0.5, at=self.line.beside(at)[:3], camera=self.cam, reach=190.0)

    def puff(self, strong, up=False):
        """Steam from the chimney."""
        if self.engine_at is None or len(self.puffs) > 150:
            return
        s = self.shift
        m, k = self.engine_at, (0.0, 3.5, 3.6) if s.engine.name == "tank" else (0.0, 4.2, 4.9)
        at = (m @ np.array([*k, 1.0]))[:3]
        ahead = m[:3, 2] * s.you.v
        way = np.array((random.uniform(-0.4, 0.4), 3.5 + 4.5 * strong, random.uniform(-0.4, 0.4))) + ahead * 0.45
        self.puffs.append([at, way, 0.0, 1.5 + 1.8 * strong, (0.5 if up else 0.75) * (0.4 + 0.6 * strong),
                           1.0 if up else 1.0 - 0.45 * strong * (s.fire < 0.6)])

    def event(self, e):
        s, kind = self.shift, e[0]
        name = lambda k: self.line.stations[k]["name"]  # noqa: E731
        if kind == "called":
            _, k, off, late = e
            self.say(f"{name(k)}: {off:.1f} m from the mark" + (f", {late:.0f} s late" if late > 5 else ", on time"), 4)
            self.talk("late" if late > 45 else "stopped" if off < 2 else "long")
            if off < 0.5:
                BADGES.unlock("mark")
            procgen.play("discovery" if off < 1 else "ui_confirm", 0.35)
        elif kind == "doors":
            procgen.play("door_creak", 0.3, 1.2)
        elif kind == "aboard":
            self.say("Everybody's aboard: shut the doors", 3.0)
            procgen.play("whistle", 0.4)
            self.talk("away")
        elif kind == "cleared":
            procgen.play("coupling", 0.12, 1.6)
            if s.t > 5:
                self.say("The signal's clear", 2.0)
                self.talk("clear")
        elif kind == "spad":
            self.say("You passed a signal at danger!", 4.0)
            self.talk("danger")
            procgen.play("fail", 0.5)
            rumble.play("crash")
        elif kind == "setback":
            self.say("Set back behind the signal: wait for it to clear", 4.0)
        elif kind == "coupled":
            self.shake = min(0.5, 0.1 + 0.2 * e[2])
            procgen.play("coupling", min(0.9, 0.35 + 0.25 * e[2]))
            rumble.play("jolt", min(1.0, 0.3 + e[2] * 0.3))
            self.say(f"Coupled to {e[1]}", 2.0)
            self.talk("bump" if e[2] > 1.7 else "coupled")
            self.count = 1
        elif kind == "uncoupled":
            procgen.play("coupling", 0.35, 1.25)
            rumble.play("tick")
            self.say(f"Uncoupled {e[1]}", 2.0)
        elif kind == "reverser":
            procgen.play("coupling", 0.2, 1.8)
            self.say("Reverser: " + ("ahead" if e[1] > 0 else "back"), 1.8)
            if self.view == "cab" and e[1] < 0:
                self.turn_view("beside")
                self.was_cab = True
            elif e[1] > 0 and getattr(self, "was_cab", False) and self.view == "beside":
                self.turn_view("cab")
            if e[1] > 0:
                self.was_cab = False
        elif kind == "points":
            procgen.play("coupling", 0.25, 1.5)
            p = self.line.points[e[1]]
            self.say("Points: " + self.leads_to(p), 2.0)
        elif kind == "locked":
            self.say("Something's standing on them", 2.0)
        elif kind == "slip":
            self.say("The wheels are slipping: ease off", 2.0)
            procgen.play("rail_squeal", 0.18, 1.3)
            self.talk("slip")
        elif kind == "coal":
            procgen.play("shovel_coal", 0.3)
        elif kind == "whistle":
            procgen.play("steam_whistle" if s.engine.steam else "diesel_horn", 0.5)
            if s.engine.steam:
                self.puff(0.6, up=True)
        elif kind == "bump":
            self.shake = 0.4
            procgen.play("coupling", 0.6, 0.8)
            rumble.play("jolt")
        elif kind == "crash":
            self.shake = 1.5
            self.say(e[1], 5.0)
            procgen.play("small_explosion", 0.6)
            rumble.play("crash")
            self.talk("crash")
        elif kind in ("fast", "rough", "silent", "near", "missed"):
            self.say({"fast": "Over the speed limit!", "rough": "Too rough for the passengers",
                      "silent": "You didn't whistle for the crossing", "near": "That was close",
                      "missed": f"You missed {name(e[1])}" if kind == "missed" else ""}[kind], 3.0)
            self.talk(kind)
            if kind != "near":
                procgen.play("fail", 0.25)
        elif kind == "overrun":
            self.say("Past the mark: the reverser will take you back", 4.0)
        elif kind == "board":
            self.say(f"Whistle for the crossing: {ctl.prompt('space', 'Space', 'WHISTLE')}", 3.5)
            self.talk("whistle")
        elif kind == "beasts":
            self.say(f"{BEASTS[self.line.theme].capitalize()} on the line! Whistle: "
                     + ctl.prompt("space", "Space", "WHISTLE"), 4.0)
            self.talk("beasts")
            self.whistled = True
        elif kind == "scatter":
            if s.marks.get("beasts", 0) == self.hidden:
                BADGES.add("sheep")
            self.hidden = s.marks.get("beasts", 0)
        elif kind == "stage":
            self.say(s.task(), 4.0)
            procgen.play("ui_confirm", 0.3)
        elif kind == "done":
            procgen.play("quest_complete", 0.5)
            rumble.play("success")
            self.talk("done")

    def leads_to(self, p):
        """Where points send you, in words."""
        L = self.line
        name = p.legs[p.set][0]
        r = L.roads[name]
        if r.kind == "siding":
            return "to " + next(w["name"] for w in L.works if w["siding"] == name)
        if p.name.startswith("yard"):
            roads = L.yard["roads"]
            return f"road {roads.index(name) + 1}" if name in roads else "roads 2 and 3"
        return "straight on"

    def finish(self):
        """The duty's over: what it came to."""
        s, c = self.shift, self.career
        res = s.result()
        if self.helped:
            res = dict(res, pay=res["pay"] // 2, renown=res["renown"] // 2, notes=res["notes"]
                       + ["The inspector drove some of the way: half pay"])
        new = c.book(s.duty.kind, self.line.theme, res)
        BADGES.add("far", self.driven / 1000.0)
        if not res["failed"] and s.duty.kind != "free":
            BADGES.unlock("first")
            BADGES.collect("kinds", s.duty.kind)
            if not self.helped:
                if res["stars"] == 3:
                    BADGES.unlock("stars")
                if s.duty.kind == "sort" and s.duty.par and s.moves <= s.duty.par:
                    BADGES.unlock("sort")
                if s.engine.steam and not s.fireman:
                    BADGES.unlock("coal")
        if new:
            self.talk("opened")
            procgen.play("level_up", 0.5)
        if len(c.lines) == len(R.THEMES):
            BADGES.unlock("lines")
        self.result = dict(res, new=new, title=R.DUTIES[s.duty.kind]["title"])
        rumble.stop()
        self.state = "result"
        self.save()

    # -- where you look from

    def matrix(self, x, y, z, yaw, pitch):
        return scene.translate(x, y + RAIL, z) @ scene.rotate_y(math.degrees(yaw)) \
            @ scene.rotate_x(-math.degrees(pitch))

    def aim(self, f, dt):
        """The camera."""
        cam, s = self.cam, self.shift
        cab = self.cabs.get(s.engine.name) if s is not None else None
        if cab is not None and self.view != "cab":
            cab.leave(cam)
        cam.up = np.array((0.0, 1.0, 0.0), np.float32)
        cam.fov = 60 + (12 if f.height > f.width else 0)
        if s is None:                                               # the duty board: round the first station
            st = self.line.stations[0]
            x, y, z, h = self.line.beside(st["s"] + 10, 0.0)
            a = h + 2.5 + 0.35 * math.sin(self.t * 0.05)
            e = np.array((x + 62 * math.sin(a), y + 17, z + 62 * math.cos(a)))
            e[1] = max(e[1], self.line.height(e[0], e[2]) + 4)
            cam.position, cam.target = e.astype(np.float32), np.array((x, y + 3, z), np.float32)
            return
        self.shake = max(0.0, self.shake - dt * 1.5)
        jolt = self.shake * 0.12 * math.sin(self.t * 47)
        if self.view == "cab":
            v = abs(s.you.v)
            rock = 0.0022 * min(1.0, v / 15) * math.sin(self.t * 5.3) + 0.0012 * math.sin(self.t * 11.7) * (v > 2)
            m = self.engine_at @ scene.rotate_z(math.degrees(rock)) @ scene.translate(0, jolt * 0.4, 0)
            cab.seat(cam, m, at=(cab.eye[0], cab.height, SEATS[s.engine.variant]), turn=self.yaw - 0.02,
                     nod=self.pitch - 0.06 * max(-1.0, min(1.0, s.push)) * 0.4)
            return
        x, y, z, h = self.lead
        if self.view == "above":
            if s.duty.kind == "sort":
                q = self.line.beside(self.line.yard["s"] + 72, -13.0)
                x, y, z, h, up = *q, 112.0
                if f.width > f.height:                              # (laid along the wide way of the screen)
                    h, up = h - math.pi / 2, 148.0 / 1.15 * f.height / f.width
                up *= self.far / 26.0 if self.far < 26 else 1.0
            else:
                up = 34.0 + self.far * 1.7
            a = h + self.yaw
            way = np.array((math.sin(a), 0.0, math.cos(a)))
            cam.position = np.array((x, y + up, z), np.float32) - (way * up * 0.10).astype(np.float32)
            cam.target = np.array((x, y, z), np.float32)
            cam.up = way.astype(np.float32)
            return
        at = np.array((x, y + 2.6, z))
        if self.view == "lineside":
            if self.anchor is None or math.dist(self.anchor[::2], (x, z)) > 150:
                self.anchor = self.spot(s)
            cam.position = self.anchor.astype(np.float32)
            cam.target = at.astype(np.float32)
            d = math.dist(self.anchor, at)
            cam.fov = max(16.0, min(60.0, 2 * math.degrees(math.atan2(13.0, d))))
            return
        a, p = h + 0.42 + self.yaw, max(-0.05, 0.24 - self.pitch)
        want = at - np.array((math.sin(a) * math.cos(p), -math.sin(p), math.cos(a) * math.cos(p))) * self.far
        want[1] = max(want[1], self.line.height(want[0], want[2]) + 1.6)
        if self.eye is None or np.linalg.norm(self.eye - want) > 80:
            self.eye = want
        k = min(1.0, dt * 9)
        self.eye[1] += (want[1] - self.eye[1]) * min(1.0, dt * 3)
        self.eye[0], self.eye[2] = self.eye[0] + (want[0] - self.eye[0]) * k, self.eye[2] + (want[2] - self.eye[2]) * k
        cam.position = (self.eye + (0, jolt, 0)).astype(np.float32)
        cam.target = (at + (0, 0.6, 0)).astype(np.float32)

    def spot(self, s):
        """A place by the line, a little way on, to watch the train go by."""
        L, pos = self.line, s.leading()
        for far in range(75, 400, 20):
            r, at, k = L.walk(pos, far)[0]
            x, y, z = L.roads[r].at(at)
            h = L.roads[r].heading(at)
            for off in (11.0, -10.0, 16.0, -16.0):
                px, pz = x + math.cos(h) * off, z - math.sin(h) * off
                ground = L.height(px, pz)
                if ground < 0.3 or abs(ground - y) > 3.5 or self.dark_at(r, at) < 0.99:
                    continue
                eye = np.array((px, max(ground, y) + 1.9, pz))
                to = np.array((self.lead[0], self.lead[1] + 2.5, self.lead[2]))
                between = [eye + (to - eye) * q for q in np.linspace(0.05, 0.95, 16)]
                if all(L.height(q[0], q[2]) < q[1] - 0.3 for q in between):     # nothing in the way
                    return eye
        x, y, z, h = self.lead
        return np.array((x + 14, y + 20, z + 14))

    def dark_at(self, road, s):
        r = self.line.roads[road]
        return self.land.dark((getattr(r, "s0", 0.0) + s) % self.line.length)

    def stand(self):
        """Works out where every vehicle is."""
        s = self.shift
        self.placed, self.engine_at = [], None
        for rake in s.rakes:
            for car, x, y, z, yaw, pitch in self.line.place(rake):
                m = self.matrix(x, y, z, yaw, pitch)
                self.placed.append((rake, car, m))
                if car.engine is not None and rake is s.you:
                    self.engine_at = m
        mine = [m for r, _, m in self.placed if r is s.you]
        m = mine[0] if s.way > 0 else mine[-1]
        r, at, k = s.leading()
        h = self.line.roads[r].heading(at) + (0.0 if k > 0 else math.pi)
        self.lead = float(m[0, 3]), float(m[1, 3]) - RAIL, float(m[2, 3]), h
        self.dark = self.dark_at(s.you.pos[0], max(0.0, s.you.pos[1] - 4)) if s.you.pos[0] != "head" else 1.0

    # -- drawing

    def draw_trains(self, r):
        s, eye = self.shift, np.asarray(self.cam.position)
        for rake, car, m in self.placed:
            if self.view == "cab" and car.engine is not None and rake is s.you:
                continue
            at = m[:3, 3]
            d = float(np.linalg.norm(at - eye))
            if d > 1000:
                continue
            k = 1.0
            for a, b in self.line.tunnels:                          # only near the hill
                x, _, z, _ = self.line.beside((a + self.line._to(a, b) / 2))
                if math.dist((x, z), (at[0], at[2])) < self.line._to(a, b) / 2 + 30:
                    i = int(np.argmin(np.hypot(self.line.ring.P[:, 0] - at[0], self.line.ring.P[:, 2] - at[2])))
                    k = self.land.dark(i * self.line.ring.step)
            rig, still = self.model(car)
            tint = (k, k, k, 1)
            if d > 110:
                still.draw(r, m, tint)
                continue
            roll = rake.odo * (-1 if car.flip else 1)
            radii = rig.model.meta.get("wheel_radii") or []
            turns = {f"axle_{n}": (roll / q) % math.tau for n, q in enumerate(radii)}
            rig.draw(r, m, joints=turns, tint=tint)

    def draw_posts(self, r):
        """Signals, crossing gates, points, people and beasts: everything that moves by the line."""
        L, s, eye = self.line, self.shift, np.asarray(self.cam.position)
        self.arms = getattr(self, "arms", {})
        for st in L.stations:
            for down in (False, True):
                u = R.STARTER if not down else -R.STARTER
                x, y, z, h = L.beside(st["s"] + u, -2.9 if not down else R.GAP + 2.9)
                if math.dist((x, z), (eye[0], eye[2])) > 700:
                    continue
                clear = s is not None and s.duty.kind != "sort" and s.aspect(st["number"], down) == "clear"
                k = st["number"], down
                now = self.arms.get(k, 0.0)
                self.arms[k] = now + ((-0.75 if clear else 0.0) - now) * 0.12
                m = procgen.yaw_matrix(x, y, z, math.degrees(h) + (180 if not down else 0))
                self.arm.draw(r, m, joints={"arm": self.arms[k]})
                lamp = (m @ np.array((-0.25, 5.3, 0.25, 1.0)))[:3]
                self.lamps.append((lamp, (0.25, 1.0, 0.4) if clear else (1.0, 0.2, 0.12), 0.5))
        for k, at in enumerate(L.crossings):
            x, y, z, h = L.beside(at - 5.0)
            if math.dist((x, z), (eye[0], eye[2])) > 600:
                continue
            down = s is not None and s.closed(k)
            key = "gate", k
            now = self.arms.get(key, 0.0)
            self.arms[key] = now + max(-0.01, min(0.01, (1.0 if down else 0.0) - now))
            q = self.arms[key]
            self.land.gates.draw(r, procgen.yaw_matrix(x, y, z, math.degrees(h)),
                                 joints={"boom_0": 1.45 * q, "boom_1": -1.45 * q})
            if down:
                m = procgen.yaw_matrix(x, y, z, math.degrees(h))
                side = 0.3 if int(self.t * 2.5) % 2 else -0.3
                for px, pz in ((-4.6, 1.4), (4.6, 8.6)):
                    self.lamps.append(((m @ np.array((px + side, 2.3, pz, 1.0)))[:3], (1.0, 0.15, 0.1), 0.7))
        for p in L.points.values():
            if p.hand:
                road, end = p.stem
                rr = L.roads[road]
                q = rr.length if end else 0.0
                x, y, z = rr.at(q)
                h = rr.heading(q)
                self.lamps.append((np.array((x + math.cos(h) * 1.9, y + 0.9, z - math.sin(h) * 1.9)),
                                   (1.0, 0.75, 0.15) if p.set else (0.95, 0.97, 1.0), 0.4))
        self.draw_folk(r, eye)
        b = s.beasts if s is not None else None
        if b is not None:
            asset, v, size = R.SCENES[L.theme]["beast"]
            size *= 1.35
            rig = self.rig(asset, v, 1)
            x, y, z = L.roads[b["road"]].at(b["s"])
            h = L.roads[b["road"]].heading(b["s"])
            for n in range(b["n"]):
                side = -1 if n % 2 else 1
                run = min(1.0, b["gone"] / 4.0) * 11.0 + min(b["gone"], 14) * 0.5
                o, u = side * (0.35 + run), (n - b["n"] / 2) * 1.5
                px, pz = x + math.cos(h) * o + math.sin(h) * u, z - math.sin(h) * o + math.cos(h) * u
                py = max(self.line.height(px, pz), y + (0.33 if abs(o) < 1.4 else 0.0) if abs(o) < 2.2 else -99)
                turn = math.degrees(h) + (90 * side if b["gone"] else 40 * n)
                rig.draw(r, procgen.yaw_matrix(px, py, pz, turn, size), clip="walk" if b["gone"] else "idle",
                         time=self.t + n)

    def draw_folk(self, r, eye):
        """People on the platforms: they get on when the doors are open."""
        s = self.shift
        for n, (x, y, z, turn, number) in enumerate(self.land.folk):
            if math.dist((x, z), (eye[0], eye[2])) > 130:
                continue
            who, rig = self.passenger(n)
            clip, go = who["clip"], 0.0
            if s is not None and s.calls and any(q["station"] == number and q["off"] < 90 for q in s.calls):
                here = s.open and s.calls[-1]["station"] == number
                if not here:
                    continue
                total = 7.0 + 1.6 * self.behind()
                go = (1 - s.boarding / total) * 1.35 - 0.05 * (n % 7)
                if go >= 1.0:
                    continue
                go = max(0.0, go)
            if go > 0:
                st = self.line.stations[number]
                h = self.line.beside(st["s"])[3]
                o = (x - self.line.beside(st["s"])[0]) * math.cos(h) - (z - self.line.beside(st["s"])[2]) * math.sin(h)
                by = go * (-1.5 - o)
                x, z, turn, clip = x + math.cos(h) * by, z - math.sin(h) * by, h + math.pi / 2, "walk"
            rig.draw(r, procgen.yaw_matrix(x, y, z, math.degrees(turn)), clip=clip, time=self.t + n * 0.7)

    def draw_world(self, f, dt):
        r, s = procgen.renderer(), self.shift
        hour, weather = (s.hour, s.weather) if s is not None else (self.hour, self.weather)
        if s is not None:
            self.stand()
        self.aim(f, dt)
        wet = weather in ("rain", "snow")
        self.wet += ((1.0 if wet else 0.0) - self.wet) * min(1.0, dt * 0.6)
        name = sky_name(hour, weather)
        self.heavens.step(dt, name)
        r.lights = L = self.heavens.lights()
        night = 1.0 if name == "night" else 0.0
        if night:                                                   # a moon to see by
            L.ambient = tuple(1.5 * v + 0.07 for v in L.ambient)
        low = {"dawn": 1.0, "dusk": 1.0}
        k = low.get(self.heavens.a, 0) * (1 - self.heavens.k) + low.get(self.heavens.b, 0) * self.heavens.k
        L.sun = tuple(v * (1 + 0.6 * k) + 0.10 * k for v in L.sun)
        L.ambient = tuple(v * (1 + 1.1 * k) + 0.13 * k for v in L.ambient)
        L.fog_near, L.fog_far = SIGHT[weather]
        if self.view == "above":
            L.fog_near += 80.0
        self.lamps, L.points = [], []
        dim = self.dark if s is not None else 1.0
        if s is not None and self.engine_at is not None and (night or dim < 0.6 or name in ("dawn", "dusk")):
            m = self.engine_at
            front = (m @ np.array((0.0, 1.8, 14.0, 1.0)))[:3]
            L.points.append((tuple(front), (1.5, 1.35, 1.0), 26.0))
        if night or name == "dusk":
            for st in self.line.stations:
                for u in (-30, 10, 50):
                    x, y, z, _ = self.line.beside(st["s"] + u, -4.0)
                    if math.dist((x, z), (self.cam.position[0], self.cam.position[2])) < 220 and len(L.points) < 8:
                        L.points.append(((x, y + 4.4, z), (1.1, 0.85, 0.5), 20.0))
        if self.wet > 0.05:
            self.falling.step(dt, tuple(self.cam.position))
        scene.clear((*L.fog, 1.0))
        r.begin(self.cam, f, L)
        self.heavens.draw(r)
        self.land.draw(r, self.t)
        self.draw_posts(r)
        if s is not None:
            self.draw_trains(r)
        self.land.draw_water(r, self.t, self.heavens, self.wet)
        self.draw_lamps(r, night)
        self.draw_puffs(r, dt, L)
        self.fx.draw(r)
        if self.wet > 0.05 and dim > 0.9:
            self.falling.draw(r)
        if s is not None and self.view == "cab":
            v, E = abs(s.you.v), s.engine
            dial = dict(speed=v, throttle=s.power, brake=s.brake, reverser=float(s.way), pressure=s.steam)
            if E.steam:
                dial.update(fire_doors=1.0 if s.fire < 0.5 else 0.0, vacuum=1 - s.brake, temp=s.fire, water=0.7)
            else:
                dial.update(rpm=0.2 + 0.75 * s.power, power=s.power, warn=float(s.emergency), lights=float(night > 0),
                            doors=float(s.open), pressure=1 - 0.6 * s.brake,
                            wipers=(0.5 + 0.5 * math.sin(self.t * 4)) if wet else 0.0)
            lit = 0.35 + 0.65 * dim
            self.cabs[E.name].draw(r, dial, tint=(lit, lit, lit, 1))
        r.end()

    def draw_lamps(self, r, night):
        """Signal lamps, and a lamp on every platform post at night."""
        if self.lamps:
            eye = np.asarray(self.cam.position)
            p = np.array([q[0] for q in self.lamps], np.float32)
            d = np.linalg.norm(p - eye, axis=1)
            ok = d < 900
            size = np.array([q[2] for q in self.lamps]) * (0.6 + d * 0.006)
            col = np.array([(*q[1], 0.95) for q in self.lamps], np.float32)
            r.sprites(self.dots, p[ok], size[ok], SOFT, col[ok])
        if night and self.shift is not None and self.engine_at is not None and self.view != "cab":
            at = (self.engine_at @ np.array((0.0, 1.6, 4.9 if self.shift.engine.steam else 9.7, 1.0)))[:3]
            r.sprites(self.dots, [at], [1.6], SOFT, (1.0, 0.95, 0.75, 0.9))

    def draw_puffs(self, r, dt, L):
        keep = []
        for q in self.puffs:
            q[2] += dt
            if q[2] < q[3]:
                q[0] = q[0] + q[1] * dt
                q[1] = q[1] * (1 - min(1.0, dt * 1.6)) + np.array((0.35, 0.25, 0.1)) * dt
                keep.append(q)
        self.puffs = keep
        if not keep or (self.dark < 0.5 and self.view != "cab"):
            return
        light = np.asarray(L.ambient) + np.asarray(L.sun) * 0.55
        age = np.array([q[2] / q[3] for q in keep])
        size = 0.9 + 4.6 * age ** 0.7
        col = np.concatenate([np.minimum(1.0, light[None] * np.array([q[5] for q in keep])[:, None]),
                              (np.array([q[4] for q in keep]) * (1 - age) ** 1.3)[:, None]], 1)
        if self.view == "cab":
            col[:, 3] *= 0.55
        r.sprites(self.dots, np.array([q[0] for q in keep]), size, SOFT, col.astype(np.float32))

    # -- what's on the screen

    def hud(self, f):
        s, c, w, h = self.shift, self.career, f.width, f.height
        self.tall = h > w
        for b, area in (TALL if self.tall else WIDE).items():
            b.area = area
        dl = imgui.get_foreground_draw_list()
        k = max(0.75, min(1.5, min(w, h) / 560))
        white, dim, ink = (244, 244, 236), (190, 202, 205), (14, 24, 30)
        wide = min(300 * k, w * 0.52)
        dl.add_rect_filled((8, 8), (8 + wide, 8 + 78 * k), hud.col(ink, 0.62), 8)
        text, size = s.task(), 17 * k
        size = min(size, wide * 1.9 / max(1, len(text)))
        hud.text(dl, (18, 12), (255, 236, 160), text, size)
        far = s.to_stop()
        late = s.late()
        line2 = ""
        if s.next_stop is not None and not s.open and far is not None:
            line2 = far_off(far) if far >= 0 else f"{-far:.0f} m past the mark"
        elif s.duty.kind == "goods" and not s.over:
            line2 = self.goods_far()
        elif s.duty.kind == "sort":
            line2 = f"Couplings and uncouplings: {s.moves}"
        if s.open and s.boarding > 0:
            line2 = f"{s.boarding:.0f} s"
        hud.text(dl, (18, 14 + 21 * k), white, line2, 17 * k)
        if s.duty.due:
            left = -late
            word, col = (f"{clock_left(left)} in hand", (170, 226, 160)) if left > 0 else \
                (f"{clock_left(-left)} late", (250, 150, 110))
        else:
            word, col = f"day {c.day}", dim
        hud.text(dl, (18, 14 + 43 * k), col, word, 14 * k)
        hud.text(dl, (18 + 110 * k, 14 + 43 * k), dim, f"{clock(s.hour)}, {WEATHER_NAMES[s.weather]}", 14 * k)
        if s.duty.kind == "sort":
            self.yard_board(dl, w, k)
        else:
            self.signal_card(dl, 8, 8 + 84 * k, k)
            self.ring_map(dl, w, k)
        self.dials(dl, w, h, k)
        self.labels(f, dl, k)
        if self.behind() and s.duty.kind in ("goods", "sort", "free"):
            self.strip(dl, w, h, k)
        if self.msg_t > 0:
            lines = textwrap.wrap(self.msg, 34) if self.tall else [self.msg]
            size = min(24 * k, w * 1.7 / max(1, *map(len, lines)))
            for n, line in enumerate(lines):
                hud.text(dl, (w / 2, h * 0.24 + n * size * 1.25), (255, 240, 170), line, size, centre=True,
                         alpha=min(1.0, self.msg_t * 2))
        if self.helper is not None:
            hud.text(dl, (w / 2, h * 0.30), (180, 220, 250), "The inspector is driving", 15 * k, centre=True)
        low = self.tall or s.duty.kind == "sort"
        self.radio.draw(f, (w * 0.47, h * 0.34 if low else 40 * k), w * 0.8 if self.tall else min(w * 0.30, 400))
        self.buttons(dl, k)
        ctl.hint(f, "Click to drive  -  Esc frees the mouse")

    def goods_far(self):
        s, L = self.shift, self.line
        W = L.works[s.duty.fetch if s.stage < 3 else s.duty.leave]
        if s.stage in (0, 3):
            p = L.points[W["points"]]
            far = L.reach(s.you.pos, p.stem[0], s.you.length + 6.0)
            return "" if far is None else far_off(far)
        if s.stage in (1, 4) and s.way < 0:
            tail = s.leading()
            to = next((q.pos[1] for q in s.rakes if not q.whose and q.pos[0] == W["siding"]), 0.0) \
                if s.stage == 1 else R.BUFFER + 4
            far = L.reach(tail, W["siding"], to)
            return "" if far is None or far > 900 else far_off(far)
        return ""

    def signal_card(self, dl, x, y, k):
        """The next signal, and how far."""
        got = self.shift.signal()
        if got is None:
            return
        aspect, far, _ = got
        dl.add_rect_filled((x, y), (x + 150 * k, y + 26 * k), hud.col((14, 24, 30), 0.62), 8)
        col = (90, 230, 120) if aspect == "clear" else (255, 80, 60)
        dl.add_circle_filled((x + 15 * k, y + 13 * k), 7 * k, hud.col(col))
        hud.text(dl, (x + 30 * k, y + 5 * k), (230, 234, 230), f"Signal {far_off(far)}", 14 * k)

    def ring_map(self, dl, w, k):
        """The line from above, with every train on it."""
        s, L, rad = self.shift, self.line, 56 * k
        cx, cy = w * 0.70 if ctl.touch and not self.tall else w - rad - 14, rad + 12
        if self.tall and ctl.touch:
            cy += view.winfo_height() * 0.08
        dl.add_circle_filled((cx, cy), rad + 8, hud.col((14, 24, 30), 0.55))
        big = float(np.abs(self.map).max()) / (rad - 5)
        at = lambda x, z: (cx - x / big, cy - z / big)  # noqa: E731
        for p, q in zip(self.map, np.roll(self.map, -1, 0)):
            dl.add_line(at(*p), at(*q), hud.col((170, 176, 172), 0.9), 2)
        for st in L.stations:
            x, _, z, _ = L.beside(st["s"])
            due = s.next_stop == st["number"]
            dl.add_circle_filled(at(x, z), (5 if due else 3.5) * k, hud.col((255, 214, 90) if due else (235, 235, 228)))
        for n, W in enumerate(L.works):
            x, _, z, _ = L.beside(W["s"])
            due = s.duty.kind == "goods" and n == (s.duty.fetch if s.stage < 3 else s.duty.leave)
            q = at(x, z)
            r = (5 if due else 3.5) * k
            dl.add_rect_filled((q[0] - r, q[1] - r), (q[0] + r, q[1] + r),
                               hud.col((255, 214, 90) if due else (200, 160, 120)))
        for r in s.rakes:
            if r.whose:
                x, _, z = L.roads[r.pos[0]].at(r.pos[1])
                dl.add_circle_filled(at(x, z), 4.5 * k, hud.col((90, 200, 255) if r is s.you else (255, 110, 90)))

    def yard_board(self, dl, w, k):
        """The three roads as they stand, and what's wanted."""
        s, L = self.shift, self.line
        x1, y, u = w - (12 if not ctl.touch else w * 0.23), 10, 25 * k
        x0 = x1 - 8.2 * u
        if self.tall:
            x0, x1, y = 18, 18 + 8.2 * u, 10 + 84 * k
        dl.add_rect_filled((x0 - 8, y - 2), (x1 + 4, y + 4 * u + 6), hud.col((14, 24, 30), 0.66), 8)

        def row(n, title, tags, room, got=()):
            yy = y + 2 + n * u
            hud.text(dl, (x0, yy + 4 * k), (200, 208, 208), title, 13 * k)
            for i in range(room):
                a = x0 + (2.9 + i) * u
                t = tags[i] if i < len(tags) else None
                col = (60, 70, 74) if t is None else (120, 190, 110) if i < len(got) and got[i] else (196, 150, 84) \
                    if t in s.duty.want else (118, 126, 130)
                dl.add_rect_filled((a, yy + 2 * k), (a + u - 3, yy + u - 4 * k), hud.col(col, 0.95), 3)
                if t is not None:
                    hud.text(dl, (a + u / 2 - 1, yy + u / 2 - 1), (255, 255, 250), str(t), 15 * k, centre=True)
        row(0, "Want", list(s.duty.want), len(s.duty.want))
        one, two = (L.points[n].set for n in ("yard1", "yard2"))
        now = 0 if not one else 1 + two
        for n, (road, room) in enumerate(zip(L.yard["roads"], s.duty.holds)):
            tags = s.order(road)
            got = [a == b for a, b in zip(tags, s.duty.want)] if n == 0 else ()
            row(n + 1, ("> " if n == now else "  ") + f"Road {n + 1}", tags, room, got)

    def dials(self, dl, w, h, k):
        """Speed, the lever, steam and coal."""
        s = self.shift
        v, lim = abs(s.you.v) * 3.6, s.limit() * 3.6
        rad = 46 * k
        cx, cy = (w * 0.68 if ctl.touch else w - 150 * k), h - rad - 12
        dl.add_circle_filled((cx, cy), rad + 5, hud.col((14, 24, 30), 0.6))
        hud.gauge(dl, (cx, cy), rad, v, 0, 120 if s.engine.top > 25 else 80, red=lim + 1, label="km/h")
        over = v > lim + 3
        q = cx - rad - 30 * k, cy - 14 * k                          # the limit, as a board
        dl.add_circle_filled(q, 20 * k, hud.col((250, 90, 60) if over else (250, 214, 70)))
        hud.text(dl, q, (20, 20, 20), f"{lim:.0f}", 19 * k, centre=True, shadow=False)
        soon = self.limit_soon()
        if soon is not None:
            hud.text(dl, (q[0], q[1] + 30 * k), (255, 214, 110), f"{soon[0]:.0f} in {far_off(soon[1])}", 12 * k,
                     centre=True)
        if ctl.touch:
            x0, y0, x1, y1 = lever_btn.rect()
            x, y0, y1, half = (x0 + x1) / 2, y0 + 14, y1 - 14, (x1 - x0) * 0.20
        else:
            x, y0, y1, half = w - 42 * k, h - 176 * k, h - 14, 13 * k
        mid = (y0 + y1) / 2
        dl.add_rect_filled((x - half - 5, y0 - 5), (x + half + 5, y1 + 5), hud.col((14, 24, 30), 0.6), 8)
        reach = (y1 - y0) / 2
        dl.add_rect_filled((x - half, mid - reach * s.power), (x + half, mid), hud.col((110, 200, 120), 0.75), 3)
        dl.add_rect_filled((x - half, mid), (x + half, mid + reach * s.brake), hud.col((230, 110, 80), 0.75), 3)
        dl.add_line((x - half - 4, mid), (x + half + 4, mid), hud.col((230, 230, 225)), 2)
        y = mid - reach * self.lever
        dl.add_rect_filled((x - half - 8, y - 6 * k), (x + half + 8, y + 6 * k), hud.col((245, 240, 220)), 4)
        hud.text(dl, (x, y0 - 14 * k), (170, 226, 160), "power", 12 * k, centre=True)
        hud.text(dl, (x, y1 - 8 * k), (255, 220, 205), "brake", 12 * k, centre=True)
        hud.text(dl, (cx, cy - rad - 14 * k), (225, 230, 226), "AHEAD" if s.way > 0 else "BACK", 13 * k, centre=True)
        if s.engine.steam:
            x0, y0 = (cx - 42 * k, cy - rad - 70 * k) if self.tall else (q[0] - 118 * k, cy - 24 * k)
            for n, (label, value, col) in enumerate((("steam", s.steam, (190, 215, 235)),
                                                     ("fire", s.fire, (250, 160, 70)))):
                yy = y0 + n * 24 * k
                low = value < (0.55 if n == 0 else 0.35)
                hud.bar(dl, (x0, yy, x0 + 84 * k, yy + 15 * k), value, colour=(250, 80, 60) if low else col,
                        label=label)

    def limit_soon(self):
        """(km/h, how far) of a lower limit coming up, if it's near enough to matter."""
        s, L = self.shift, self.line
        if s.duty.kind == "sort" or s.way < 0:
            return None
        now = s.limit()
        for name, k, gone, at in L.roads_ahead(s.you.pos, 420):
            road = L.roads[name]
            d, room = 0.0, road.length - at if k > 0 else at
            while d < room and gone + d < 420:
                if road.speed(at + k * d) < now - 0.5 and gone + d > 4:
                    return road.speed(at + k * d) * 3.6, gone + d
                d += 10.0
        return None

    def labels(self, f, dl, k):
        """What floats in the world: numbers on the wagons, the stopping mark, the points."""
        s, L = self.shift, self.line

        def tag(at, words, col, ink=(20, 22, 24), size=15):
            (x, y), behind = hud.project(self.cam, f, at)
            if not behind and -50 < x < f.width + 50 and -50 < y < f.height + 50:
                half = (len(words) * 0.30 + 0.45) * size * k
                dl.add_rect_filled((x - half, y - size * 0.72 * k), (x + half, y + size * 0.72 * k), hud.col(col, 0.9),
                                   4)
                hud.text(dl, (x, y), ink, words, size * k, centre=True, shadow=False)
        for _, car, m in self.placed:
            if car.tag is not None:
                tag(m[:3, 3] + (0, 3.0, 0), str(car.tag),
                    (250, 206, 110) if car.tag in s.duty.want else (205, 210, 212))
        n, p = s.next_stop, None
        if n is not None and not s.open:
            far = s.to_stop()
            if far is not None and -60 < far < 260:
                st = L.stations[n]
                x, y, z = L.roads[st["main"]].at(st["mark"])
                h = L.roads[st["main"]].heading(st["mark"])
                tag((x - math.cos(h) * 2.4, y + 3.2, z + math.sin(h) * 2.4), "STOP", (255, 120, 80), (255, 255, 250))
        b = s.beasts
        if b is not None and not b["gone"]:
            x, y, z = L.roads[b["road"]].at(b["s"])
            far = L.reach(s.you.pos, b["road"], b["s"], 600)
            tag((x, y + 2.6, z), f"{BEASTS[L.theme]} {far_off(far or 0)}", (255, 214, 90))
        got = s.points_ahead() if s.duty.kind in ("goods", "sort", "free") else None
        if got is not None and got[0].hand:
            p = got[0]
            r, end = p.stem
            x, y, z = L.roads[r].at(L.roads[r].length if end else 0.0)
            tag((x, y + 2.4, z), self.leads_to(p), (160, 215, 250), size=13)

    def strip(self, dl, w, h, k):
        """Your train end to end, and where it'd come apart."""
        s = self.shift
        cars = s.you.cars
        n = len(cars)
        u = min(34 * k, w * (0.44 if self.tall else 0.22 if ctl.touch else 0.4) / max(1, n))
        x = w * (0.40 if not ctl.touch else 0.26 if self.tall else 0.345) - n * u / 2
        y = h * (0.67 if self.tall else 0.735) if ctl.touch else h - 44 * k
        own = [q.engine is not None or q.variant == "tender" for q in cars]
        ahead = not own[-1]
        cut = n - self.count if ahead else self.count               # between which two it would part
        dl.add_rect_filled((x - 8, y - 6), (x + n * u + 8, y + 24 * k), hud.col((14, 24, 30), 0.6), 6)
        for i, q in enumerate(cars):
            a = x + (n - 1 - i) * u                                 # the front on the right
            left = i >= cut if ahead else i < cut
            col = (90, 170, 230) if own[i] else (236, 150, 90) if left else (130, 140, 142)
            dl.add_rect_filled((a + 1.5, y), (a + u - 1.5, y + 17 * k), hud.col(col, 0.95), 3)
            if q.tag is not None:
                hud.text(dl, (a + u / 2, y + 8.5 * k), (255, 255, 250), str(q.tag), 13 * k, centre=True)
        if not ctl.touch:
            hint = f"{ctl.prompt('u', 'U')}: leave {self.count}   {ctl.prompt('comma', ', and .')}: fewer, more   " \
                   f"{ctl.prompt('t', 'T')}: points   {ctl.prompt('r', 'R')}: reverse"
            hud.text(dl, (x + n * u / 2, y - 18 * k), (220, 228, 224), hint, 13 * k, centre=True)

    def buttons(self, dl, k):
        s = self.shift
        if not ctl.touch:
            if s.duty.kind in ("local", "express"):
                w, h = view.winfo_width(), view.winfo_height()
                hint = f"{ctl.prompt('w', 'W and S')}: lever   {ctl.prompt('e', 'E')}: doors   " \
                       f"{ctl.prompt('space', 'Space')}: whistle   {ctl.prompt('c', 'C')}: view   " \
                       f"{ctl.prompt('tab', 'Tab')}: pass the time"
                hud.text(dl, (w * 0.38, h - 18 * k), (200, 210, 208), hint, 13 * k, centre=True)
            return
        kind, freight = s.duty.kind, s.duty.kind in ("goods", "sort", "free")
        dark = (16, 36, 42)
        act = s.at_platform() is not None and abs(s.you.v) < 0.05
        shown = [(whistle_btn, "WHISTLE", (120, 84, 30), True),
                 (doors_btn, "DOORS", (40, 120, 70) if act else dark, kind in ("local", "express", "free")),
                 (back_btn, "AHEAD" if s.way > 0 else "BACK", dark, True), (points_btn, "POINTS", dark, freight),
                 (less_btn, "-", dark, freight and self.behind()), (more_btn, "+", dark, freight and self.behind()),
                 (leave_btn, f"LEAVE {self.count}", (130, 70, 40), freight and self.behind()),
                 (coal_btn, "COAL", (110, 50, 30), s.engine.steam and not s.fireman),
                 (view_btn, "VIEW", dark, True), (fast_btn, ">>", dark, True), (menu_btn, "MENU", dark, True)]
        for btn, label, col, on in shown:
            if on:
                x0, y0, x1, y1 = btn.rect()
                c, r = ((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.43
                dl.add_circle_filled(c, r, hud.col(col, 0.88 if btn.held else 0.6))
                hud.text(dl, c, (244, 244, 236), label, min(15 * k, r * 0.5), centre=True)

    # -- the menus

    def window(self, f, title, width=460, where=0.5):
        imgui.set_next_window_pos((f.width / 2, f.height * where), imgui.Cond_.always, (0.5, where))
        imgui.set_next_window_size((min(width, f.width - 16), 0))
        imgui.set_next_window_size_constraints((100, 0), (f.width, f.height - 12))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)

    def options(self):
        _, self.opt["speak"] = imgui.checkbox("The guard talks aloud", self.opt["speak"])
        _, on = imgui.checkbox("A fireman sees to the fire", self.opt["fireman"])
        self.opt["fireman"] = on
        if self.shift is not None:
            self.shift.fireman = on
        was = self.opt["music"]
        _, self.opt["music"] = imgui.checkbox("Music", was)
        if was and not self.opt["music"] and self.tune is not None:
            self.tune.stop()
            self.tune = None
        controls.option(ctl)

    def title(self, f):
        self.window(f, "Tansy Vale Railway")
        imgui.text_wrapped("Four lines, four engines, and a timetable. Mind the sheep.")
        pick = saves.menu(self.slot, "Sign on")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.opt.update(d.get("opt", {}))
                self.begin(R.Career.from_dict(d["career"]), d["theme"])
        elif pick == "new":
            self.begin(R.Career(random.randrange(1, 10000)))
        self.options()
        BADGES.menu()
        imgui.end()

    def board(self, f):
        """The duty board: what's to be done, engines, lines and options."""
        c = self.career
        self.window(f, f"{self.line.title}, day {c.day}:  {c.coins} coins, {c.renown} renown", 600)
        if imgui.begin_tab_bar("board"):
            for name, page in (("Duties", self.page_duties), ("Engines", self.page_engines),
                               ("Lines", self.page_lines), ("Options", self.page_options)):
                flags = imgui.TabItemFlags_.set_selected if self.tab == name else 0
                if imgui.begin_tab_item(name, None, flags):
                    imgui.begin_child("page", (0, max(120, min(380, f.height - 130))))
                    page(f)
                    imgui.end_child()
                    imgui.end_tab_item()
            self.tab = None
            imgui.end_tab_bar()
        imgui.end()

    def page_duties(self, f):
        c = self.career
        E = R.ENGINES[c.engine]
        for n, (kind, d) in enumerate(self.offers):
            best = c.best.get(f"{self.line.theme} {kind}", 0)
            pay = f"{d.pay} coins" if kind != "free" else ""
            if imgui.button(f"{R.DUTIES[kind]['title']}##{kind}", (150, 38)):
                procgen.play("ui_click", 0.3)
                self.start(kind, d)
            if n == 0:
                imgui.set_item_default_focus()
            imgui.same_line()
            with_ = "the yard's shunter" if kind == "sort" else "the " + E.title[0].lower() + E.title[1:]
            imgui.text_wrapped(f"{d.text} {pay}  {'*' * best}")
            when = "" if kind == "sort" else f" {clock(d.hour)}, {WEATHER_NAMES[d.weather]}."
            imgui.push_style_color(imgui.Col_.text, (0.62, 0.66, 0.68, 1))
            imgui.text_wrapped(f"{R.DUTIES[kind]['note']}{when} With {with_}.")
            imgui.pop_style_color()

    def page_engines(self, f):
        c = self.career
        for name, E in R.ENGINES.items():
            if name in c.engines:
                if imgui.radio_button(f"{E.title}##{name}", c.engine == name) and c.engine != name:
                    c.engine = name
                    self.offers = c.offers(self.line)
            else:
                imgui.begin_disabled(E.price > c.coins)
                if imgui.button(f"{E.title}: {E.price} coins##{name}", (280, 34)) and c.buy(name):
                    procgen.play("coin", 0.5)
                    BADGES.collect("engines", name)
                    self.offers = c.offers(self.line)
                    self.save()
                imgui.end_disabled()
            imgui.text_disabled(f"      {E.note} {E.power} kW, {E.top * 3.6:.0f} km/h.")
            if name in c.engines and E.steam:
                for i, livery in enumerate(R.LIVERIES):
                    if i:
                        imgui.same_line()
                    if imgui.radio_button(f"{LIVERY_NAMES[livery]}##{name}{livery}", c.liveries.get(name) == livery):
                        c.liveries[name] = livery
                        self.cabs.pop(name, None)
        for name in c.engines:
            BADGES.collect("engines", name)

    def page_lines(self, f):
        c = self.career
        for theme, T in R.THEMES.items():
            if theme not in c.lines:
                imgui.text_disabled(f"{T['title']}: opens at {T['price']} renown")
            elif theme == self.line.theme:
                imgui.text(f"{T['title']}: you're here")
            elif imgui.button(f"{T['title']}##{theme}", (220, 36)):
                self.go(theme)
            imgui.text_disabled("      " + T["note"])

    def page_options(self, f):
        self.options()
        imgui.text_wrapped("The game is saved after every duty and every purchase.")
        if imgui.button("Sign off", (-1, 40)):
            self.save()
            self.stop_sounds()
            self.state = "title"

    def pause(self, f):
        s = self.shift
        self.window(f, R.DUTIES[s.duty.kind]["title"])
        imgui.text_wrapped(s.duty.text)
        go = imgui.button("Back to work", (-1, 42))
        imgui.set_item_default_focus()
        if go or "escape" in tapped:
            self.state = "play"
            look.take()
        changed, on = imgui.checkbox("Let the inspector drive (half pay)", self.helper is not None)
        if changed:
            self.helper = R.Driver(s) if on else None
            self.helped = self.helped or on
        self.options()
        if imgui.button("Finish the run" if s.duty.kind == "free" else "Give up this duty", (-1, 38)):
            if s.duty.kind == "free":
                BADGES.add("far", self.driven / 1000.0)
            self.stop_sounds()
            self.arrive()
        imgui.end()

    def result_window(self, f):
        q = self.result
        self.window(f, q["title"])
        if q["failed"]:
            imgui.text_colored((1, 0.5, 0.4, 1), "That's the end of that duty.")
        else:
            imgui.text_colored((1, 0.85, 0.4, 1), "*" * q["stars"] + f"   {q['pay']} coins and {q['renown']} renown")
        for note in q["notes"]:
            imgui.bullet_text(note)
        for theme in q["new"]:
            imgui.text_colored((0.6, 0.9, 0.6, 1), f"{R.THEMES[theme]['title']} would like you to drive there.")
        on = imgui.button("The duty board", (-1, 44))
        imgui.set_item_default_focus()
        if on:
            self.stop_sounds()
            self.arrive()
        imgui.end()

    # -- each frame

    def draw(self, f):
        dt = min(f.dt, 0.05)
        self.t += dt
        playing = self.state == "play"
        ctl.update(playing=playing)
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.10, 0.09, 0.07, 1))
                ctl.end_frame()
                return
            self.then()
        was = self.state
        if playing:
            if "escape" in tapped or "p" in tapped or menu_btn.pressed:
                self.state = "pause"
                rumble.stop()
            else:
                self.drive(f, dt)
        self.radio.update(dt)
        self.msg_t -= dt
        self.fade = max(0.0, self.fade - dt * 1.4)
        self.mix()
        if self.tune is not None:
            self.tune.update()
        out = self.state in ("board", "play", "pause", "result")
        if out:
            self.fx.step(dt)
            self.draw_world(f, dt)
        else:
            scene.clear((0.10, 0.09, 0.07, 1))
        ui.new_frame(f)
        if out and self.state == "play":
            self.hud(f)
        if out and self.fade > 0:
            imgui.get_background_draw_list().add_rect_filled((0, 0), (f.width, f.height),
                                                             hud.col((14, 12, 10), self.fade))
        if was == self.state:                                       # (a key opens or shuts one menu)
            {"title": self.title, "board": self.board, "pause": self.pause,
             "result": self.result_window}.get(self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()

    def mix(self):
        """How loud the wheels, the wind and the motor are."""
        s, v = self.shift, self.loops
        on = self.state == "play" and s is not None
        fast, power = (min(1.0, abs(s.you.v) / 25.0), s.power) if on else (0.0, 0.0)
        for name, loud, pitch in (("roll", 0.16 * fast, 0.35 + 0.35 * fast),
                                  ("wind", 0.30 * fast ** 1.5, 0.9 + 0.3 * fast),
                                  ("motor", (0.10 + 0.25 * power) * on, 0.55 + 0.45 * power)):
            if v.get(name) is not None:
                v[name].volume, v[name].pitch = loud, pitch


def clock_left(seconds):
    seconds = int(abs(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


game = Game()
gl.run(view, game.draw)
