"""Brackmoor Company: lead a mech company for hire (procibattle's mechwar module for the machines, the battles and the
business, mechfield for the ground; its mech, armour, cockpit, military and nature kits for the art; drawn with
andopy_gui.procgen and a shader of its own for the land).

Pick a contract in the hangar, fit your mech with what it can carry, and go and earn your keep: raids, waves to hold
off, aces to hunt, lorries to see home. Legs and torso turn by themselves, every arm has its own armour and takes its
weapon along when it goes, and guns make heat: at a hundred you shut down, so let it cool, stand in water or flush
the coolant. Some gates are too narrow for a mech. Climb down and go in on foot in power armour, throw the switch or
fetch the case, and climb back up. Shut one of theirs down or shoot its legs out, and you can climb into that instead.

Touch: the left thumb walks, the right one looks; the buttons fire the right arm, the left arm and whatever's on your
back, and you can go on looking with a thumb that's on one. JETS lift you if you have them; USE is held to climb out
and in, throw switches and pick things up; COOL flushes coolant; ORDER sends your wing at what you're looking at, or
calls your mech over when you're on foot.
Keys and mouse: W A S D walk, the mouse looks, its left and right buttons fire the right and left arm, Q or the middle
one the back, Space jets or jumps, F is held to use, C flushes, V changes the view, G gives the order, the wheel (or
Z) looks closer, Escape opens the menu.
A gamepad: the sticks walk and look, RT and LT fire the arms, RB the back, A jets, X is held to use, B flushes, Y
changes the view, LB gives the order, a press on the right stick looks closer.
In a headset, from the cab: take hold of the two sticks with the grips. The left one walks and turns all of the mech,
the right one turns and tilts its body alone; each trigger fires its own arm. The first buttons step aside, and both at
once are the jets, or an order if it has none; the second ones choose the weapons, and the next target. A press on the
left stick flushes coolant, one on the right brings the body back to the middle.
"""
import math
import random
import textwrap
import threading

import numpy as np
from andopy_gui import awards, controls, gl, hud, imgui, procgen, rumble, saves, scene, talk, touch
from procibattle import hud as H
from procibattle import mechframe, mechfield, shields, voices
from procibattle import mechwar as W

# the ground's first colour, its second, bare rock, trodden earth, the bed of the water; the sky; how far you see
LOOKS = {
    "moor": ((0.27, 0.31, 0.13), (0.40, 0.33, 0.19), (0.36, 0.34, 0.31), (0.36, 0.30, 0.22), (0.12, 0.12, 0.09),
             "day", (150.0, 640.0)),
    "canyon": ((0.66, 0.38, 0.21), (0.76, 0.54, 0.32), (0.55, 0.26, 0.16), (0.62, 0.45, 0.30), (0.4, 0.3, 0.2),
               "day", (170.0, 680.0)),
    "fell": ((0.78, 0.82, 0.88), (0.62, 0.68, 0.76), (0.33, 0.34, 0.38), (0.55, 0.55, 0.57), (0.14, 0.18, 0.22),
             "overcast", (70.0, 460.0)),
    "ash": ((0.34, 0.29, 0.28), (0.47, 0.39, 0.35), (0.24, 0.21, 0.21), (0.45, 0.37, 0.32), (0.3, 0.16, 0.1),
            "dusk", (90.0, 520.0))}
TRACERS = {"rifle": (1.0, 0.85, 0.45), "gatling": (1.0, 0.75, 0.35), "smg": (1.0, 0.85, 0.5),
           "cannon": (1.0, 0.6, 0.25), "tank": (1.0, 0.6, 0.25), "turret": (1.0, 0.7, 0.3),
           "rocket": (1.0, 0.7, 0.4), "pods": (1.0, 0.7, 0.4)}
# each weapon's sound: which, how loud, how high, and how long before it's worth playing again
BANGS = {"rifle": ("gunshot", 0.42, 0.75, 0.0), "gatling": ("mg_burst", 0.42, 0.9, 0.33),
         "cannon": ("cannon", 0.6, 0.9, 0.0), "beam": ("magic_bolt", 0.5, 0.6, 0.0),
         "blade": ("sword_swing", 0.55, 0.5, 0.0), "fist": ("sword_swing", 0.5, 0.4, 0.0),
         "claw": ("sword_swing", 0.45, 0.5, 0.0), "drill": ("grind", 0.4, 1.3, 0.4),
         "pods": ("missile_launch", 0.55, 0.9, 0.0), "rocket": ("missile_launch", 0.45, 1.3, 0.0),
         "tank": ("cannon", 0.4, 1.2, 0.0), "smg": ("mg_burst", 0.3, 1.5, 0.25), "turret": ("gunshot", 0.4, 0.6, 0.0)}
SHORT = {"rifle": "AUTOCANNON", "gatling": "GATLING", "cannon": "CANNON", "beam": "BEAM", "blade": "BLADE",
         "fist": "FIST", "claw": "CLAW", "shield": "SHIELD", "pods": "MISSILES", "smg": "CARBINE",
         "drill": "DRILL", "rocket": "ROCKETS"}
SAYS = {
    "go": ["You're down and clear. Good hunting.", "All green from here. Off you go."],
    "foot": ["That gate's too narrow for you. You'll have to walk in."],
    "alarm": ["Somebody heard that. Company coming!", "Movement to your flank. They're not ours!"],
    "more": ["More of them inbound!", "They've called for help. Watch your back!"],
    "ambush": ["Ambush! Stay with the lorries!", "They're going for the convoy!"],
    "wave": ["Here they come!", "Next lot on the way in!"],
    "shut": ["You've cooked it! Reactor's down!", "You're shut down! Flush it, flush it!"],
    "hot": ["You're running hot.", "Mind your heat!"],
    "arm": ["You've lost an arm!", "Arm's gone!"], "lame": ["Your legs are gone! You're a sitting duck!"],
    "eject": ["Eject! Eject! Keep your head down!"],
    "prey": ["That one's helpless. It could be yours, if you're quick.", "It can't move! Get aboard it!"],
    "took": ["Is that one of theirs? I like your style."],
    "open": ["The field's down! Hit it now!"], "goal": ["That's one done.", "Nicely done. Next!"],
    "beacon": ["They're on the command post!", "The command post is taking hits!"],
    "supply": ["You're dry. There's a crate on its way."],
    "won": ["That's the job! Come home.", "Payday! Lovely work."], "lost": ["Get out of there. We'll fetch you."]}
MOODS = {"alarm": "scared", "more": "angry", "ambush": "angry", "shut": "scared", "eject": "scared", "won": "happy",
         "lost": "sad", "took": "happy", "goal": "happy", "arm": "scared", "lame": "scared"}
PRIORITY = {"won": 6, "lost": 6, "eject": 6, "open": 5, "foot": 5, "alarm": 5, "more": 5, "ambush": 5, "shut": 4,
            "wave": 4, "lame": 4, "arm": 3, "beacon": 3, "prey": 3, "took": 3, "supply": 3, "goal": 2, "go": 2,
            "hot": 1}
BADGES = awards.Awards("brackmoor_company", [
    awards.Award("first", "Open for Business", "Finish a contract", icon="quest"),
    awards.Award("foot", "Boots on the Ground", "Do ten jobs on foot that a mech couldn't", icon="player", goal=10),
    awards.Award("took", "Finders Keepers", "Climb into one of their mechs", icon="key"),
    awards.Award("arms", "Disarming", "Shoot off 25 arms", icon="attack", goal=25),
    awards.Award("cool", "Cool Head", "Finish a fight in your mech without ever shutting down", icon="shield"),
    awards.Award("david", "Small but Loud", "Finish off a mech while on foot", icon="trophy"),
    awards.Award("tread", "Mind Your Feet", "Tread on ten of them", icon="danger", goal=10),
    awards.Award("kinds", "Any Job Considered", "Do every kind of contract", icon="map", goal=6),
    awards.Award("stars", "Full Marks", "Finish a contract with three stars", icon="favourite"),
    awards.Award("bays", "Room for One More", "Own every kind of mech", icon="armour", goal=len(W.PLAYABLE)),
    awards.Award("crown", "Debt Collector", "Bring down the Iron Regent", icon="boss")])

view = gl.window("Brackmoor Company")
ui = imgui.Renderer(view)
pad = touch.layer(view)
right_btn = pad.button((0.88, 0.56, 1.0, 0.79), name="right")
left_btn = pad.button((0.76, 0.66, 0.88, 0.89), name="left")
back_btn = pad.button((0.88, 0.79, 1.0, 1.0), name="back")
jets_btn = pad.button((0.65, 0.80, 0.76, 1.0), name="jets")
use_btn = pad.button((0.76, 0.46, 0.88, 0.66), name="use")
cool_btn = pad.button((0.88, 0.38, 1.0, 0.56), name="cool")
order_btn = pad.button((0.55, 0.82, 0.65, 1.0), name="order")
view_btn = pad.button((0.80, 0.0, 0.90, 0.16), name="view")
menu_btn = pad.button((0.90, 0.0, 1.0, 0.16), name="menu")
TALL = {right_btn: (0.76, 0.66, 1.0, 0.78), left_btn: (0.52, 0.72, 0.76, 0.84), back_btn: (0.76, 0.78, 1.0, 0.89),
        jets_btn: (0.76, 0.89, 1.0, 1.0), use_btn: (0.52, 0.60, 0.76, 0.72), cool_btn: (0.76, 0.55, 1.0, 0.66),
        order_btn: (0.52, 0.89, 0.76, 1.0), view_btn: (0.68, 0.0, 0.84, 0.08), menu_btn: (0.84, 0.0, 1.0, 0.08)}
WIDE = {b: b.area for b in TALL}                                # (where the buttons go, held upright or on its side)
stick = pad.stick((0.0, 0.36, 0.42, 1.0), radius=62)
look = pad.drag((0.0, 0.0, 1.0, 1.0))
ctl = controls.Controls(view)
ctl.pads.bind({"rt": ("@right", "Right arm"), "lt": ("@left", "Left arm"), "rb": ("@back", "Back"),
               "a": ("@jets", "Jets"), "x": ("@use", "Use"), "b": ("@cool", "Coolant"), "y": ("@view", "View"),
               "lb": ("@order", "Order"), "rs": ("z", "Look closer"), "start": ("@menu", "Menu")})
tapped = ctl.tapped


# --------------------------------------------------------------------------- the land

LAND_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
uniform mat4 view, projection;
out highp vec3 v_world;
out vec3 v_normal;
out vec2 v_uv;
void main() {
    v_world = position;
    v_normal = normal;
    v_uv = uv;
    gl_Position = projection * view * vec4(position, 1.0);
}
"""

LAND_FS = """#version 300 es
precision highp float;
in highp vec3 v_world;
in vec3 v_normal;
in vec2 v_uv;                // how trodden it is
uniform sampler2D noise;
uniform vec3 land, land2, rock, earth, bed;
uniform float water, white, embers, time;
uniform vec3 light_dir, light_color, ambient, fog_color, eye;
uniform float fog_near, fog_far;
out vec4 frag;
void main() {
    vec2 p = v_world.xz;
    float y = v_world.y, far = distance(eye, v_world);
    float fine = clamp(1.0 - far / 110.0, 0.0, 1.0);
    vec3 n1 = texture(noise, p * 0.17).rgb, n2 = texture(noise, p * 0.027).rgb, n3 = texture(noise, p * 0.0051).rgb;
    float grit = (texture(noise, p * 0.9).b + texture(noise, p.yx * 0.43).b - 1.0) * clamp(1.2 - far / 45.0, 0.0, 1.0);
    vec3 n = normalize(v_normal);
    vec3 c = mix(land, land2, clamp(n2.r * 1.6 - 0.4 + (n3.g - 0.5) * 1.6, 0.0, 1.0));
    c *= (0.78 + 0.40 * n2.g) * (1.0 + (n1.r - 0.5) * 0.5 * (0.35 + 0.65 * fine)) * (1.0 + grit * (0.6 - 0.4 * white));
    float steep = smoothstep(0.90, 0.72, n.y + (n2.b - 0.5) * 0.16);
    float bands = texture(noise, vec2(y * 0.045, p.x * 0.002 + p.y * 0.002)).g;
    vec3 stone = rock * (0.55 + 0.85 * bands) * (0.82 + 0.4 * n1.g) * (1.0 + grit * 0.5);
    c = mix(c, stone, steep);
    vec3 dirt = earth * (0.72 + 0.5 * n1.g) * (1.0 + grit * 0.7);
    c = mix(c, dirt, smoothstep(0.30, 0.75, v_uv.x + (n2.b - 0.5) * 0.7) * 0.85);
    if (embers > 0.0) {                                                            // cracks still glowing
        float crack = 1.0 - smoothstep(0.0, 0.035, abs(texture(noise, p * 0.013).r - 0.5));
        c += vec3(1.6, 0.38, 0.05) * crack * smoothstep(0.55, 0.7, n3.r) * embers * (0.8 + 0.2 * sin(time + p.x));
    }
    float wet = smoothstep(water + 1.3, water + 0.1, y + (n2.b - 0.5) * 0.8);
    c = mix(c, bed * (0.7 + 0.5 * n2.g), wet * 0.85);
    n.xz += (n1.rg - 0.5) * 0.35 * fine;
    float sun = max(dot(normalize(n), normalize(-light_dir)), 0.0);
    vec3 rgb = c * (ambient + light_color * sun);
    float fog = clamp((far - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    frag = vec4(mix(rgb, fog_color, fog), 1.0);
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


def dot_sheet():
    """Soft dot, disc, streak: shots, shadows, glows, beams."""
    n = 64
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    u, v = (x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1
    d = np.hypot(u, v)
    out = []
    for a in (np.clip(1 - d, 0, 1) ** 1.2, np.clip((0.95 - d) * 10, 0, 1),
              np.clip(1 - np.abs(u), 0, 1) ** 0.7 * np.clip((1 - np.abs(v)) * 6, 0, 1)):
        im = np.full((n, n, 4), 255, np.uint8)
        im[..., 3] = (a * 255).astype(np.uint8)
        out.append(im)
    return procgen.SpriteSheet(out)


SOFT, DISC, STREAK = range(3)


def seen(r, lo, hi, reach=1e9):
    """Whether a box is in view and near enough to draw."""
    cam = r.camera
    mid = (np.asarray(lo, float) + hi) / 2
    size = float(np.linalg.norm(np.asarray(hi, float) - mid))
    if np.linalg.norm(mid - np.asarray(cam.position, float)) - size > reach:
        return False
    m = r.planes
    return bool((m[:, :3] @ mid + m[:, 3] > -size * r.plane_size).all())


def frustum(r):
    cam = r.camera
    m = np.asarray(cam.projection_matrix(r.aspect), float) @ np.asarray(cam.view_matrix(), float)
    r.planes = np.array([m[3] + m[0], m[3] - m[0], m[3] + m[1], m[3] - m[1], m[3]])
    r.plane_size = np.linalg.norm(r.planes[:, :3], axis=1)


def scrap(what):
    """Gives a Static's or a Rig's meshes back to the graphics card: every contract makes a country of its own."""
    if what is not None:
        what.delete()


class Country:
    """A battlefield as it's drawn: the land, what's built on it, rocks and trees."""

    shader = noise = None
    CHUNK = 96.0

    def __init__(self, field):
        self.field, self.look = field, LOOKS[field.theme]
        self.land, self.sites, self.woods, self.falling, self.rubble = [], {}, {}, [], []
        self.models, self.still = {}, {}
        if Country.shader is None:
            Country.shader = scene.Shader(LAND_VS, LAND_FS)
            Country.noise = scene.Texture(noise_picture())

    def model(self, asset, variant, seed=1, **kw):
        k = asset, variant, seed
        if k not in self.models:
            self.models[k] = procgen.build(asset, variant, seed, **kw)
        return self.models[k]

    def make(self):
        yield 0.0, "Lie of the land"
        self.make_land()
        f = self.field
        self.water = None if f.water is None else procgen.Water(3000, 3000, f.water, colour=(
            30, 44, 42) if f.theme == "moor" else (70, 96, 116))
        yield 0.2, "Finding their bases"
        for n, b in enumerate(f.boxes):
            self.model(b.asset, b.variant)
            if n % 4 == 0:
                yield 0.2 + 0.3 * n / len(f.boxes), "Finding their bases"
        for s in f.sites:
            self.build_site(s)
        yield 0.55, "Counting the rocks"
        rocks = {}
        for q in f.rocks:
            m = procgen.yaw_matrix(q["x"], q["y"] - 0.4, q["z"], q["turn"], q["size"])
            here = rocks.setdefault(self.cell(q["x"], q["z"]), {})
            here.setdefault((q["asset"], q["variant"], q["seed"]), []).append(m)
        self.rocks = [procgen.Static.many([(self.model(*k), ms) for k, ms in here.items()]) for here in rocks.values()]
        yield 0.7, "Counting the trees"
        for t in f.trees:
            t["lies"] = None
            self.model(t["asset"], t["variant"], t["seed"])
        cells = {}
        for k, t in enumerate(f.trees):
            cells.setdefault(self.cell(t["x"], t["z"]), []).append(k)
        self.cells = cells
        for c in cells:
            self.build_wood(c)
        self.debris = self.model("rts/prop", "rubble_pile")
        self.crate = procgen.Static(self.model("rts/prop", "crate"))
        yield 1.0, "Ready"

    def cell(self, x, z):
        return int(x // self.CHUNK), int(z // self.CHUNK)

    def make_land(self):
        L, C = self.field.land, mechfield.CELL
        H0 = np.asarray(L.heights, float)
        xs = np.arange(len(H0)) * C - mechfield.HALF
        zs, h = xs.copy(), H0
        for d in (14.0, 40.0, 90.0, 200.0, 420.0):              # beyond the field it goes on, and rises
            h = np.pad(h, 1, mode="edge")
            xs = np.concatenate([[xs[0] - d], xs, [xs[-1] + d]])
            zs = np.concatenate([[zs[0] - d], zs, [zs[-1] + d]])
            for edge in (h[0], h[-1], h[:, 0], h[:, -1]):
                edge += 0.06 * d
        X, Z = np.meshgrid(xs, zs)
        n = np.stack([-np.gradient(h, xs, axis=1), np.ones_like(h), -np.gradient(h, zs, axis=0)], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        trod = np.zeros_like(h)
        for s in self.field.sites:
            trod = np.maximum(trod, np.clip((s.r + 8 - np.hypot(X - s.x, Z - s.z)) / 14, 0, 1))
        first, road = self.field.site("start")[0], self.field.road
        for a, b in zip([(first.x, first.z)] + road, road):
            q = np.array(b) - a
            t = np.clip(((X - a[0]) * q[0] + (Z - a[1]) * q[1]) / max(1e-6, q @ q), 0, 1)
            trod = np.maximum(trod, np.clip((9 - np.hypot(X - a[0] - q[0] * t, Z - a[1] - q[1] * t)) / 4, 0, 1))
        P, UV = np.stack([X, h, Z], -1), np.stack([trod, trod], -1)
        for j in range(0, len(zs) - 1, 22):
            for i in range(0, len(xs) - 1, 22):
                cut = slice(j, j + 23), slice(i, i + 23)
                p = P[cut].reshape(-1, 3)
                hh, w = P[cut].shape[:2]
                a = (np.arange(hh - 1)[:, None] * w + np.arange(w - 1)[None, :]).ravel()
                tris = np.stack([a, a + w + 1, a + 1, a, a + w, a + w + 1], 1).reshape(-1, 3)
                self.land.append(scene.Mesh(p, n[cut].reshape(-1, 3), UV[cut].reshape(-1, 2), indices=tris))

        box = np.array([m.bounds for m in self.land], float)
        self.reach = box.mean(1), np.linalg.norm(box[:, 1] - box[:, 0], axis=1) / 2

    def build_site(self, site):
        """What still stands at a place, as one mesh, and what's left of the rest."""
        groups = {}
        for b in self.field.boxes:
            if b.site is not site:
                continue
            x, y, z = b.at
            m = procgen.yaw_matrix(x, y, z, b.turn) @ scene.scale(*b.scale)
            if b.down:
                size = max(0.6, b.hx / 2.6), max(0.7, min(2.4, b.h * 0.22)), max(0.6, b.hz / 2.7)
                m = procgen.yaw_matrix(b.x, b.y, b.z) @ scene.scale(*size)
                groups.setdefault(("rts/prop", "rubble_pile"), []).append(m)
            else:
                groups.setdefault((b.asset, b.variant), []).append(m)
        if site.name == "start":
            groups[("mech/gantry", "drop_pad")] = [procgen.yaw_matrix(site.x, site.y - 0.35, site.z)]
        scrap(self.sites.get(site))
        self.sites[site] = procgen.Static.many([(self.model(*k), ms) for k, ms in groups.items()]) if groups else None

    def tree_matrix(self, t, lean=None):
        m = procgen.yaw_matrix(t["x"], t["y"] - 0.15, t["z"], 0.0)
        way = lean if lean is not None else t["lies"]
        if way is not None:
            deg = math.degrees(way[0])
            m = m @ scene.rotate_y(deg) @ scene.rotate_x(way[1]) @ scene.rotate_y(-deg)
        return m @ scene.rotate_y(t["turn"]) @ scene.scale(t["size"])

    def build_wood(self, c):
        groups = {}
        for k in self.cells[c]:
            t = self.field.trees[k]
            if t["up"] or t["lies"] is not None:
                groups.setdefault((t["asset"], t["variant"], t["seed"]), []).append(self.tree_matrix(t))
        scrap(self.woods.get(c))
        self.woods[c] = procgen.Static.many([(self.model(*k), ms) for k, ms in groups.items()]) if groups else None

    def close(self):
        for q in (*self.sites.values(), *self.woods.values(), *self.rocks, *self.still.values(), self.crate):
            scrap(q)
        for m in self.land:
            m.delete()
        if self.water is not None and self.water._gpu is not None:
            for m in (self.water._gpu[0], *self.water._gpu[1]):
                m.delete()

    def fell(self, k, way):
        t = self.field.trees[k]
        self.falling.append([k, way, 0.0])
        self.build_wood(self.cell(t["x"], t["z"]))

    def step(self, dt):
        keep = []
        for q in self.falling:
            q[2] += dt * (0.6 + q[2] * 2.2)
            if q[2] >= 1.0:
                t = self.field.trees[q[0]]
                t["lies"] = (q[1], 84.0)
                self.build_wood(self.cell(t["x"], t["z"]))
            else:
                keep.append(q)
        self.falling = keep

    def draw(self, r, t):
        s, L, look_ = self.shader.use(), r.lights, self.look
        for name, v in (("view", r.camera.view_matrix()), ("projection", r.camera.projection_matrix(r.aspect)),
                        ("light_dir", L.sun_dir), ("light_color", L.sun), ("ambient", L.ambient),
                        ("eye", r.camera.position), ("fog_color", L.fog), ("fog_near", L.fog_near),
                        ("fog_far", L.fog_far), ("time", t), ("noise", 0), ("land", look_[0]), ("land2", look_[1]),
                        ("rock", look_[2]), ("earth", look_[3]), ("bed", look_[4]),
                        ("water", -1e3 if self.field.water is None else self.field.water),
                        ("white", float(self.field.theme == "fell")), ("embers", float(self.field.theme == "ash"))):
            s.set(name, v)
        self.noise.bind(0)
        mid, size = self.reach
        inside = ((mid @ r.planes[:, :3].T + r.planes[:, 3]) > -size[:, None] * r.plane_size).all(1)
        for k in np.flatnonzero(inside):
            self.land[k].draw()
        r.resume()
        for group, reach in ((self.sites.values(), 700.0), (self.rocks, 600.0), (self.woods.values(), 430.0)):
            for q in group:
                if q is not None and seen(r, *q.bounds, reach):
                    q.draw(r)
        for k, way, a in self.falling:
            t_ = self.field.trees[k]
            key = t_["asset"], t_["variant"], t_["seed"]
            if key not in self.still:
                self.still[key] = procgen.Static(self.models[key])
            self.still[key].draw(r, self.tree_matrix(t_, (way, 84.0 * a)))
        if self.water is not None:
            self.water.draw(r, t)


# --------------------------------------------------------------------------- the machines

RIGS = {}


def mech_key(fit):
    """Which model a mech is, as it's fitted and painted."""
    c = W.CHASSIS[fit["chassis"]]
    arm = lambda w: "hand" if w == "none" else w  # noqa: E731
    kw = {} if c.get("fixed") else dict(right=arm(fit["right"]), left=arm(fit["left"]), back=fit["back"])
    return key("mech/walker", fit["chassis"], scheme=fit["paint"], **kw)


def key(asset, variant, **kw):
    return asset, variant, tuple(sorted(kw.items()))


def unit_key(u):
    if u.kind == "mech":
        return mech_key(u.fit)
    if u.kind == "suit":
        return key("armour/suit", u.name, scheme="auto" if u.side == 0 or u.role == "pilot" else "red")
    return key(*{"tank": ("rts/tank", "medium"), "turret": ("rts/building", "gun_turret"),
                 "truck": ("military/vehicle", "truck"), "target": ("military/prop", "target")}[u.kind])


def rig(k, wait=True):
    """A model by its key, made once. With wait=False a new one is made on a thread, and it's None until then
    (somebody turning up two hundred metres off can be a moment late, but the picture mustn't stop)."""
    got = RIGS.get(k)
    if isinstance(got, procgen.Rig):
        return got
    make = lambda: procgen.build(k[0], k[1], 1, **dict(k[2]))  # noqa: E731
    if wait:
        RIGS[k] = procgen.Rig(make(), clips={})
        return RIGS[k]
    if got is None:
        RIGS[k] = got = []
        threading.Thread(target=lambda: got.append(make()), daemon=True).start()
    if got:
        RIGS[k] = procgen.Rig(got[0], clips={})
        return RIGS[k]
    return None


def pose_walker(m, u, field=None, time=0.0):
    """Puts a mech or a suit the way its unit stands just now."""
    spec, s, c = m.meta["rig"], math.sin(u.yaw), math.cos(u.yaw)
    aim, kick = [], []
    for arm in spec.get("arms", []):
        slot = "back" if arm["upper"] == "cannon" else "left" if arm["side"] > 0 else "right"
        gun = u.guns.get(slot)
        up = u.raise_[slot] if gun is not None else 0.0
        if gun is not None and gun.spec.get("guard"):
            up = u.raise_[slot] * (1.0 if u.guarding else 0.3)
        aim.append(up)
        kick.append(gun.kick if gun is not None else 0.0)
    level = field is None or u.up >= 0.3 or spec["kind"] == "tracked"

    def floor(x, z):
        return max(-1.2, min(1.2, field.ground(u.x + c * x + s * z, u.z - s * x + c * z) - u.y))
    fall = min(1.0, u.gone / 1.5) if u.dead else 0.0
    mechframe.stand(m, u.phase, u.stride, W._turn(u.face - u.yaw), u.pitch if u.shut <= 0 else -0.5, aim, kick,
                    crouch=max(u.crouch, 0.35 if u.shut > 0 else 0.0), up=min(1.0, u.up / 2.0),
                    ground=None if level else floor,
                    spin=u.phase * 6.283, fall=fall, sway=0.10 * math.sin(time * 1.7) if u.lame else 0.0)


def lie(field, u):
    """The matrix of something on wheels or treads, tilted as the ground is."""
    s, c, a = math.sin(u.yaw), math.cos(u.yaw), u.r * 0.8
    pitch = math.atan2(field.ground(u.x - s * a, u.z - c * a) - field.ground(u.x + s * a, u.z + c * a), 2 * a)
    roll = math.atan2(field.ground(u.x + c * a, u.z - s * a) - field.ground(u.x - c * a, u.z + s * a), 2 * a)
    return procgen.yaw_matrix(u.x, u.y, u.z, math.degrees(u.yaw)) @ scene.rotate_x(math.degrees(pitch)) \
        @ scene.rotate_z(math.degrees(roll))


GRIPS = "Squeeze the grips by the two sticks"


def far_off(m):
    return f"{m / 1000:.1f} km" if m >= 1000 else f"{m:.0f} m"


# --------------------------------------------------------------------------- the game

class Game:
    def __init__(self):
        self.state = "title"            # title, loading, hangar, play, pause, result
        self.slot = saves.Slot("brackmoor_company")
        self.co = self.fight = self.land = self.loader = self.hall = None
        self.radio = talk.Radio(gap=14.0, priority=PRIORITY)
        self.opt = {"speak": True, "music": True, "level": "normal", "view": "behind", "assist": True}
        self.cam = scene.Camera(fov=62, near=0.3, far=1500)
        self.t, self.yaw, self.pitch, self.zoom, self.closer = 0.0, 0.0, 0.0, 1.0, False
        self.msg, self.msg_t, self.fade, self.shake, self.flash = "", 0.0, 0.0, 0.0, 0.0
        self.tune = self.jets = self.result = self.tab = None
        self.cabs, self.skies, self.last = {}, {}, {}
        self.beams, self.picks, self.smoke, self.fingers = [], [], {}, {}
        self.dist, self.autopilot, self.job = 1.0, None, None
        self.arms, self.hop, self.mid, self.seated = "arms", 0.0, False, False     # (with the sticks, in a headset)
        self.ready = self.tall = False

    # -- the hangar

    def begin(self, co):
        self.co = co
        self.control = voices.Barks(voices.voice("woman", 4), voices.Language(12), SAYS, True, MOODS, 4)
        self.loader, self.then, self.state = procgen.Loader(self.open_up(), "Opening the hangar"), self.home, "loading"

    def open_up(self):
        if not self.ready:
            yield 0.0, "Sweeping the floor"
            self.dots, self.fx, self.bubbles = dot_sheet(), procgen.Effects(), procgen.Shields()
            self.bay = procgen.Static(procgen.build("mech/gantry", "bay", 1))
            self.crane = procgen.Static(procgen.build("mech/gantry", "repair_crane", 1))
            yield 0.3, "Oiling the crane"
            self.make_hall()
            for name in ("stomp", "gunshot", "mg_burst", "cannon", "explosion", "small_explosion", "missile_launch",
                         "ricochet", "ui_click", "ui_confirm", "ui_error", "alarm", "steam_hiss"):
                procgen.sound(name)
            self.ready = True
        for n, m in enumerate(self.co.garage):
            yield 0.6 + 0.35 * n / len(self.co.garage), "Waking the mechs"
            rig(mech_key(m))
        yield 1.0, "Ready"

    def make_hall(self):
        """The hangar's floor and walls: plain boxes, seen from inside."""
        def slab(p, q, r_, uv):
            p, q, r_ = (np.array(v, np.float32) for v in (p, q, r_))
            n = np.cross(q - p, r_ - p)
            n /= np.linalg.norm(n)
            return scene.Mesh([p, q, q + r_ - p, r_], [n] * 4, [(0, 0), (uv[0], 0), uv, (0, uv[1])],
                              indices=[0, 1, 2, 0, 2, 3])
        rng = np.random.default_rng(4)
        n = 128
        base = noise_picture(n)[..., 1:2] * 0.25 + 0.75
        floor = np.ones((n, n, 3), np.float32) * (0.34, 0.35, 0.36) * base
        floor[:3], floor[:, :3] = 0.19, 0.19
        wall = np.ones((n, n, 3), np.float32) * (0.27, 0.31, 0.33) * base
        wall[:, ::16] *= 0.6
        wall[:6] = (0.45, 0.38, 0.14)
        stripe = np.where(((np.add.outer(np.arange(32), np.arange(128)) // 16) % 2)[..., None], (0.80, 0.62, 0.12),
                          (0.10, 0.10, 0.10)).astype(np.float32) * rng.uniform(0.8, 1.0, (32, 128, 1))
        F, U, S = scene.Texture(floor), scene.Texture(wall), scene.Texture(stripe.astype(np.float32))
        self.hall = [(slab((-80, 0, 40), (80, 0, 40), (-80, 0, -14), (20, 7)), F),
                     (slab((-80, 0, -9), (80, 0, -9), (-80, 26, -9), (13, 2)), U),
                     (slab((-80, 0.03, 6.9), (80, 0.03, 6.9), (-80, 0.03, 6.0), (40, 1)), S)]

    def home(self):
        self.state, self.fade, self.fight, self.autopilot = "hangar", 1.0, None, None
        self.jobs = self.co.offers()
        self.quiet()
        if self.opt["music"]:
            self.tune = procgen.Music("tavern", 6, volume=0.10)
        self.save()

    def save(self):
        c = self.co
        self.slot.write({"company": c.to_dict(), "opt": dict(self.opt)},
                        f"week {c.week + 1}, rank {c.rank}, {c.money:,} crowns")

    def clear_up(self):
        """Lets go of the last country, and of every machine that isn't in the hangar."""
        if self.land is not None:
            self.land.close()
            self.land = None
        ours = {mech_key(m) for m in self.co.garage}
        for k in [k for k, q in RIGS.items() if k not in ours and isinstance(q, procgen.Rig)]:
            scrap(RIGS.pop(k))

    def quiet(self):
        for name in ("tune", "jets"):
            v = getattr(self, name)
            if v is not None:
                v.stop()
            setattr(self, name, None)
        self.radio.stop()
        rumble.stop()

    # -- off to work

    def take(self, job):
        self.job = job
        self.quiet()
        self.loader = procgen.Loader(self.drop(job), f"{job['title']}, {job['place']}")
        self.then, self.state = self.land_, "loading"

    def drop(self, job):
        yield 0.0, "Reading the contract"
        self.clear_up()
        fight = self.co.battle(job, self.opt["level"])
        yield 0.05, "Lie of the land"
        land = Country(fight.field)
        for part, text in land.make():
            yield 0.05 + 0.5 * part, text
        for n, u in enumerate(fight.units):
            yield 0.55 + 0.25 * n / len(fight.units), "Watching them wake up"
            rig(unit_key(u))
        rig(key("armour/suit", fight.suit, scheme="auto"))
        for name in ("trooper", "heavy", "scout"):
            rig(key("armour/suit", name, scheme="red"))
        rig(key("rts/tank", "medium"))
        yield 0.82, "Looking at the sky"
        name = land.look[5]
        if name not in self.skies:
            self.skies[name] = procgen.Sky(name, 5)
        for e in ("explosion", "smoke", "sparks", "impact", "muzzle_flash", "dust", "fire", "debris"):
            procgen.effect(e)
        yield 0.9, "Climbing in"
        self.cab(fight.mech)
        self.cab(None)
        self.snow = procgen.Weather("snow", box=(50.0, 24.0, 50.0), limit=700) if job["theme"] == "fell" else None
        self.fight, self.land = fight, land
        yield 1.0, "Ready"

    def cab(self, u):
        """The seat to look from: a mech's, or inside a helmet (None)."""
        k = ("suit",) if u is None else ("combat", u.paint)
        if k not in self.cabs:
            try:
                kw = {} if u is None else {"paint": "mech_" + u.paint}
                self.cabs[k] = procgen.Cockpit("cockpit/mech", k[0], **kw)
            except (ValueError, KeyError):
                self.cabs[k] = procgen.Cockpit("cockpit/mech", k[0])
        return self.cabs[k]

    def land_(self):
        """Boots, or rather feet, on the ground."""
        b = self.fight
        self.state, self.fade = "play", 1.0
        self.yaw, self.pitch = b.mech.look, 0.0
        self.closer, self.zoom, self.dist = False, 1.0, 1.0
        self.arcs, self.numbers, self.feed = H.DamageArcs(), H.DamageNumbers(rise=4.0), H.Feed(limit=4)
        self.hit = [0.0, False]
        self.beams, self.smoke, self.last, self.shake, self.flash = [], {}, {}, 0.0, 0.0
        self.fx.live.clear()
        self.after, self.cooked, self.prey = 0.0, False, set()
        self.field_ = shields.Shield.spell(1e9, duration=1e9, radii=(24, 20, 20), colour=(255, 150, 60)) \
            if b.kind == "breach" else None
        if self.field_ is not None:
            self.field_.cast()
        if self.opt["music"]:
            self.tune = procgen.AdaptiveMusic("battle", 21, volume=0.20, intensity=0.1)
        self.jets = procgen.play("engine_jet", 0.0, 0.7, loop=True)
        self.say(self.job["about"], 7.0)
        self.talk("go")
        look.take()

    def say(self, text, seconds=3.0):
        self.msg, self.msg_t = text, seconds

    def talk(self, event):
        if self.opt["speak"]:
            self.radio.say(self.control, event, "Control")

    def bang(self, name, at, volume=0.6, pitch=1.0, reach=260.0):
        procgen.play(name, volume, pitch * random.uniform(0.94, 1.06), at=at, camera=self.cam, reach=reach)

    # -- playing

    def play(self, f, dt):
        b, you = self.fight, self.fight.you
        dx, dy = ctl.look(look)
        for btn in (right_btn, left_btn, back_btn):             # a thumb on a trigger can go on looking
            for q in btn.fingers:
                was = self.fingers.get(q.id)
                if was is not None:
                    dx, dy = dx + q.x - was[0], dy + q.y - was[1]
                self.fingers[q.id] = (q.x, q.y)
        if not any(btn.fingers for btn in (right_btn, left_btn, back_btn)):
            self.fingers.clear()
        k = 0.0052 / pad.scale / self.zoom
        self.yaw = W._turn(self.yaw - dx * k)
        self.pitch = max(-0.85, min(0.85, self.pitch - dy * k * 0.85))
        if ctl.wheel:
            self.closer = ctl.wheel > 0
        if "z" in tapped:
            self.closer = not self.closer
        self.zoom += ((2.4 if self.closer else 1.0) - self.zoom) * min(1.0, dt * 10)
        sx, sy = stick.value
        move = (sx + ctl.axis(("a", "left"), ("d", "right")), -sy + ctl.axis(("s", "down"), ("w", "up")))
        n = max(1.0, math.hypot(*move))
        move = move[0] / n, move[1] / n
        fire = (right_btn.held or ctl.down(1), left_btn.held or ctl.down(3), back_btn.held or ctl.down(2, "q"))
        if view_btn.pressed or "v" in tapped:
            self.opt["view"] = "cab" if self.opt["view"] == "behind" else "behind"
        way = W.ahead(self.yaw, self.pitch)
        origin = None
        if self.opt["view"] == "behind":                        # from where the picture is seen, past your own back
            e = np.asarray(self.cam.position, float)
            reach = self.behind(you)[0] * self.dist
            origin = tuple(e + np.array(way) * reach)
        aid = 0.0 if not self.opt["assist"] else 0.055 if ctl.touch else 0.045 if ctl.pads.active else 0.012
        args = dict(move=move, look=(self.yaw, self.pitch), fire=fire, jump=jets_btn.held or ctl.down("space"),
                    use=use_btn.held or ctl.down("f", "e"), flush=cool_btn.pressed or "c" in tapped, assist=aid,
                    aim_from=origin, order=order_btn.pressed or "g" in tapped)
        self.by_hand(you, args, dt)
        if self.autopilot is not None:
            args = self.autopilot.drive(dt)
            self.yaw, self.pitch = args["look"]
        b.step(dt, **args)
        self.yaw = W._turn(self.yaw + b.swung)
        for e in b.pop_events():
            self.event(e)
        if b.over:
            self.after += dt
            if self.after > (3.2 if b.won else 2.6):
                self.settle()

    def by_hand(self, you, args, dt):
        """In the cab, in a headset: its two sticks, in the player's own hands. Changes what play() was to tell it."""
        k = None
        if self.opt["view"] == "cab" and you.kind == "mech":
            k = self.cab(you).mech_sticks(view, self.t)
        if k is None:
            self.seated = False
            return
        b = self.fight
        if not self.seated:
            self.seated = True
            self.say(GRIPS, 5.0)
        if self.msg == GRIPS and (k.yaw is not None or k.walk is not None):
            self.msg_t = 0.0
        if k.yaw is not None:
            self.mid = self.mid and abs(k.yaw) + abs(k.nod) < 0.02 or k.middle
            self.yaw = W._turn(self.yaw - k.yaw * 1.3 * dt)
            self.pitch = max(-0.85, min(0.85, self.pitch + k.nod * 0.8 * dt))
        if self.mid:
            most, off = 2.4 * dt, W._turn(you.yaw - self.yaw)
            self.yaw = W._turn(self.yaw + max(-most, min(most, off)))
            self.pitch -= max(-most, min(most, self.pitch))
            self.mid = abs(off) + abs(self.pitch) > 0.02
        x, z = args["move"] if k.walk is None else (k.turn, k.walk)
        if k.weapon and "back" in you.guns:
            self.arms = {"arms": "back", "back": "all"}.get(self.arms, "arms")
            self.say({"arms": "Its arms", "back": "What's on its back", "all": "Everything"}[self.arms], 1.2)
        if k.mark:
            q = b.mark_next()
            self.say("Nobody in sight" if q is None else f"Marked: {q.title}", 1.4)
        self.hop = max(0.0, self.hop - dt)
        if k.both and you.spec["jets"]:
            self.hop = 0.4
        left, right = k.pulls
        arms, back = self.arms != "back", self.arms != "arms" and any(k.pulls)
        args.update(move=(k.side, z), legs=x, look=(self.yaw, self.pitch), assist=max(args["assist"], 0.045),
                    fire=(right and arms, left and arms, back or args["fire"][2]), flush=args["flush"] or k.cool,
                    jump=args["jump"] or self.hop > 0 or k.lift and bool(you.spec["jets"]),
                    order=args["order"] or k.both and not you.spec["jets"])

    def settle(self):
        b = self.fight
        if b.won:
            BADGES.unlock("first")
            if b.kind != "shakedown":
                BADGES.collect("kinds", b.kind)
            if not self.cooked and not b.lost_mech:
                BADGES.unlock("cool")
        self.result = self.co.settle(b)
        if self.result["stars"] == 3:
            BADGES.unlock("stars")
        if self.result["crowned"]:
            BADGES.unlock("crown")
        self.count_bays()
        self.state = "result"
        self.save()
        if self.jets is not None:
            self.jets.volume = 0.0

    def count_bays(self):
        for m in self.co.garage:
            BADGES.collect("bays", m["chassis"])

    def event(self, e):
        b, kind, fx, now = self.fight, e[0], self.fx, self.t
        you, eye = b.you, self.cam.position
        near = lambda p: max(0.0, 1.0 - math.dist((p[0], p[-1]), (eye[0], eye[2])) / 60.0)  # noqa: E731
        if kind in ("shot", "swing"):
            u, slot = e[1:]
            name = u.guns[slot].name if slot in u.guns else "rifle"
            sound, vol, pitch, rest = BANGS.get(name, ("gunshot", 0.4, 1.0, 0.0))
            at = u.muzzle(slot)
            if now - self.last.get((u.id, slot), -9.0) >= rest:
                self.last[u.id, slot] = now
                loud, high = (1.0, 1.0) if u.kind == "mech" else (0.6, 1.3)
                self.bang(sound, at, vol * loud, pitch * high)
            big = u.kind != "suit"
            if kind == "shot" and name != "beam":
                fx.spawn("muzzle_flash", at, (3.4 if name in ("cannon", "tank") else 1.8) * (1.0 if big else 0.35),
                         speed=1.6)
            if u is you:
                heavy = name in ("cannon", "pods") or slot == "back"
                self.shake = max(self.shake, 0.22 if heavy else 0.05)
                if heavy or rest == 0.0:
                    rumble.play("shot", 0.9 if heavy else 0.35)
        elif kind == "beam":
            u, a, z = e[1:]
            self.beams.append([np.array(a, np.float32), np.array(z, np.float32), 0.0, u.side])
        elif kind == "hit":
            x, y, z, what, name = e[1:]
            heavy = name in ("cannon", "tank", "pods", "rocket", "blade", "fist", "claw")
            if what == "ground":
                fx.spawn("dust", (x, y + 0.4, z), 4.0 if heavy else 1.5, speed=1.6)
            elif what == "field":
                if self.field_ is not None:
                    c = b.shell
                    d = np.array((x - c.x, y - c.y - 2, z - c.z), float)
                    self.field_.hit(tuple(d / max(1e-6, np.linalg.norm(d))), 0.5)
                    if now - self.last.get("field", -9.0) > 0.25:
                        self.last["field"] = now
                        self.bang("shield_hit", (x, y, z), 0.5)
            else:
                fx.spawn("sparks" if what == "metal" else "impact", (x, y, z), 3.2 if heavy else 1.5, speed=1.7)
                if now - self.last.get("tick", -9.0) > 0.12:
                    self.last["tick"] = now
                    self.bang("sword_hit" if name in ("blade", "fist", "claw") else "ricochet", (x, y, z), 0.3)
        elif kind == "boom":
            x, y, z, size = e[1:]
            fx.spawn("explosion", (x, y, z), size * 1.1, speed=1.4, seed=random.randrange(3))
            self.bang("small_explosion", (x, y, z), 0.6)
            self.shake = max(self.shake, 0.35 * near((x, z)))
        elif kind == "struck":
            q, part, harm = e[1:]
            self.hit = [1.0, False]
            top = (q.x, q.y + q.h + 0.5, q.z)
            self.numbers.add(top, harm, "crit" if harm > 40 else "damage", target=id(q))
        elif kind == "hurt":
            u, part, harm, way = e[1:]
            if u is you:
                if way is not None:
                    self.arcs.add((-(u.x - way[0] * 9), u.z - way[2] * 9), (-u.x, u.z),
                                  harm * (1 if u.kind == "mech" else 4))
                self.shake = max(self.shake, min(0.6, harm * 0.02))
                self.flash = max(self.flash, min(0.5, harm * (0.012 if u.kind == "mech" else 0.04)))
                rumble.play("hurt", min(1.0, 0.25 + harm / 40))
        elif kind == "guard":
            if now - self.last.get("guard", -9.0) > 0.15:
                self.last["guard"] = now
                self.bang("shield_block", e[1].middle(), 0.6, 0.6)
            if e[2]:
                self.say("Shield's done for now")
        elif kind == "step":
            u = e[1]
            if u.kind == "mech":
                k = near((u.x, u.z))
                if k > 0:
                    self.bang("stomp", (u.x, u.y, u.z), 0.5 if u is you else 0.4, 0.9 * 11 / u.h, reach=120.0)
                    self.shake = max(self.shake, 0.05 * k)
                deep = b.field.depth(u.x, u.z) > 0.3
                fx.spawn("splash" if deep else "dust", (u.x, u.y + 0.5, u.z), 4.0 if deep else 2.6, speed=1.3)
            elif u is you:
                self.bang("footstep_gravel", (u.x, u.y, u.z), 0.3, 0.8)
        elif kind == "land":
            u, v = e[1:]
            if u.kind == "mech":
                self.bang("stomp", (u.x, u.y, u.z), 0.8, 0.6)
                fx.spawn("dust", (u.x, u.y + 1, u.z), 9.0)
                self.shake = max(self.shake, 0.4 * near((u.x, u.z)))
                if u is you:
                    rumble.play("heavy", 0.7)
        elif kind == "tree":
            self.land.fell(e[1], e[2])
            t = b.field.trees[e[1]]
            self.bang("chop", (t["x"], t["y"], t["z"]), 0.5, 0.5, reach=140.0)
        elif kind == "part":
            u, part = e[1:]
            at = u.muzzle(part)
            fx.spawn("explosion", at, 4.5)
            fx.spawn("debris", at, 4.0)
            self.bang("explosion", at, 0.6, 1.2)
            if u is you:
                self.talk("arm")
                self.say(f"The {part} arm's gone")
                rumble.play("crash")
            elif u.side == 1:
                BADGES.add("arms")
        elif kind == "lame":
            u = e[1]
            fx.spawn("explosion", (u.x, u.y + 2, u.z), 6.0)
            self.bang("explosion", (u.x, u.y, u.z), 0.6)
            if u is you:
                self.talk("lame")
            elif u.side == 1 and u.name in W.PLAYABLE:
                self.talk("prey")
        elif kind == "shut":
            u = e[1]
            self.bang("steam_hiss", u.middle(), 0.7, 0.7)
            fx.spawn("smoke", u.middle(), 7.0, rise=2.0)
            if u is you:
                self.cooked = True
                self.talk("shut")
                procgen.play("alarm", 0.35)
                rumble.play("fail")
            elif u.side == 1 and u.name in W.PLAYABLE and math.hypot(u.x - you.x, u.z - you.z) < 90:
                self.talk("prey")
        elif kind == "flush":
            self.bang("steam_hiss", e[1].middle(), 0.8, 1.2)
            for k in range(5):
                a = k * 1.26
                fx.spawn("smoke", (e[1].x + 2 * math.cos(a), e[1].y + 5, e[1].z + 2 * math.sin(a)), 5.0, rise=3.0,
                         color=(0.9, 0.95, 1.0, 0.8))
        elif kind == "down":
            u, by = e[1:]
            self.gone(u)
            if u.side == 1 and by is you:
                self.hit = [1.0, True]
                self.feed.add(f"{u.title} down", (255, 220, 130))
                if u.kind == "mech" and you is b.pilot:
                    BADGES.unlock("david")
            elif u.side == 0 and u is not you:
                self.feed.add(f"{u.title} lost", (255, 130, 110))
        elif kind == "trod":
            if e[1].side == 1:
                BADGES.add("tread")
            self.bang("squelch", (e[1].x, e[1].y, e[1].z), 0.4, 0.7)
        elif kind == "fell":
            q = e[1]
            self.land.build_site(q.site)
            for k in range(3 + int(max(q.hx, q.hz) / 3)):
                at = (q.x + random.uniform(-q.hx, q.hx), q.y + random.uniform(1, q.h * 0.7),
                      q.z + random.uniform(-q.hz, q.hz))
                fx.spawn("explosion", at, random.uniform(5, 10), speed=random.uniform(0.7, 1.2), seed=k % 3)
            fx.spawn("smoke", (q.x, q.y + 5, q.z), 14.0, hold=14.0, rise=1.0)
            fx.spawn("debris", (q.x, q.y + 3, q.z), 12.0)
            self.bang("explosion", (q.x, q.y, q.z), 1.0, 0.7, reach=500.0)
            self.shake = max(self.shake, 0.9 * near((q.x, q.z)))
        elif kind == "goal":
            procgen.play("ui_confirm", 0.5)
            self.feed.add("Done: " + e[1].label.split(":")[-1].strip(), (150, 235, 150))
            if e[1].kind in ("use", "carry"):
                BADGES.add("foot")
            if any(not q.done for q in b.goals):
                self.talk("goal")
        elif kind == "goals":
            if b.t > 1:
                self.say(e[1][0].label, 4.0)
        elif kind == "say":
            self.talk(e[1])
            if e[1] in ("alarm", "more", "ambush"):
                procgen.play("alarm", 0.25)
        elif kind == "wave":
            self.say(f"Wave {e[1]} of {e[2]}", 3.0)
            self.talk("wave")
        elif kind in ("out", "eject", "in", "took"):
            self.dist, self.closer = 0.0, False
            if kind == "eject":
                self.talk("eject")
                self.say("You're out! Finish it on foot, or find another mech", 5.0)
                rumble.play("crash")
            elif kind == "took":
                self.talk("took")
                BADGES.unlock("took")
                self.say(f"This {e[1].title} is yours now", 4.0)
            else:
                self.bang("lever", (you.x, you.y, you.z), 0.6)
        elif kind == "case":
            procgen.play("pickup", 0.6)
            self.say("Got it. Back to the mech", 4.0)
        elif kind == "open":
            self.field_.drop()
            self.talk("open")
            self.bang("shield_down", (e[1].x, e[1].y, e[1].z), 1.0, reach=600.0)
        elif kind == "item":
            procgen.play("pickup", 0.6)
            self.say("Patched up" if e[1] == "mend" else "More ammunition")
        elif kind == "supply":
            self.talk("supply")
            self.say("Out of ammunition: there's a crate just ahead", 4.0)
        elif kind == "lock":
            procgen.play("chirp", 0.35, 1.4)
        elif kind == "incoming" and e[2] is you:
            procgen.play("alarm", 0.2, 1.6)
        elif kind == "dry" and e[1] is you:
            procgen.play("ui_error", 0.3)
        elif kind == "beacon":
            self.talk("beacon")
        elif kind == "order":
            self.feed.add({"come": "Your mech is coming", "stay": "Your mech stays put", "attack": "Wing: attacking",
                           "follow": "Wing: with you"}[e[1]], (170, 215, 250))
            procgen.play("ui_click", 0.4)
        elif kind in ("won", "lost"):
            self.talk(kind)
            self.say("Contract complete" if kind == "won" else e[1], 5.0)
            if self.tune is not None and self.opt["music"]:
                self.tune.stinger("victory" if kind == "won" else "defeat")
                self.tune.set(0.1)
            rumble.play("success" if kind == "won" else "fail")

    def gone(self, u):
        """One less on the field, and loudly."""
        fx, at = self.fx, u.middle()
        size = {"mech": 11.0, "suit": 1.6}.get(u.kind, 6.0)
        for k in range(5 if u.kind == "mech" else 1):
            fx.spawn("explosion", np.add(at, np.random.uniform(-1, 1, 3) * size * 0.2), size * random.uniform(0.6, 1.0),
                     speed=random.uniform(0.7, 1.3), seed=k % 3)
        if u.kind != "suit":
            fx.spawn("debris", at, size)
            self.smoke[u.id] = fx.spawn("smoke", (u.x, u.y + 2.5, u.z), size * 0.55, hold=40.0, rise=0.25,
                                        color=(0.35, 0.33, 0.32, 0.9))
            fx.spawn("fire", (u.x, u.y + 0.5, u.z), size * 0.3, hold=18.0, anchor=0.1)
        self.bang("explosion", at, 0.9 if u.kind == "mech" else 0.5, 0.8, reach=420.0)
        k = max(0.0, 1.0 - math.dist(at, self.cam.position) / 90.0)
        self.shake = max(self.shake, 0.8 * k * (u.kind == "mech"))

    # -- the camera

    def behind(self, u):
        """(how far back, how high the pivot, how far to the side) the outside view is of somebody."""
        if u.kind == "mech":
            return 13.0 + u.h * 0.45, u.h * 0.92, u.r * 1.15
        return 4.6, u.h * 0.95, 0.85

    def place_camera(self, dt):
        b, u, cam = self.fight, self.fight.you, self.cam
        self.dist = min(1.0, self.dist + dt * 1.8)
        s = self.shake
        self.shake = max(0.0, self.shake - dt * (0.8 + self.shake * 2.5))
        jolt = np.random.uniform(-s, s, 3) if s > 0.004 else np.zeros(3)
        way = np.array(W.ahead(self.yaw, self.pitch))
        cab = self.cab(u if u.kind == "mech" else None) if self.opt["view"] == "cab" else None
        for c in self.cabs.values():
            if c is not cab:
                c.leave(cam)
        if cab is not None:
            look_ = cab.model.meta["look"]
            bob = 0.10 * u.stride * math.cos(u.phase * 12.566) if u.kind == "mech" else 0.03 * u.stride
            ex, ey, ez = u.eye()
            m = procgen.yaw_matrix(ex, ey, ez, math.degrees(u.face))
            cab.seat(cam, m, at=(jolt[0] * 0.4, bob + jolt[1] * 0.4, 0.0), turn=-W._turn(self.yaw - u.face),
                     nod=self.pitch - look_)
            if scene.through is None:
                cam.fov /= self.zoom
            return cab
        far, high, side = self.behind(u)
        if self.tall:
            side *= 0.5
        k = self.dist * self.dist * (3 - 2 * self.dist)
        far = far * (0.35 + 0.65 * k) / (1 + 0.35 * (self.zoom - 1))
        pivot = np.array((u.x, u.y + high * (1 - 0.25 * u.crouch), u.z))
        right = np.array((-math.cos(self.yaw), 0.0, math.sin(self.yaw)))
        up = np.array((0.0, 1.0, 0.0))
        want = right * side - way * far + up * far * 0.10
        n = float(np.linalg.norm(want))
        room, _ = b.field.ray(pivot, want / n, n + 1.0)         # nothing between you and the picture
        eye = pivot + want * min(1.0, max(0.12, (room - 0.8) / n)) + jolt
        eye[1] = max(eye[1], b.field.ground(eye[0], eye[2]) + 0.6)
        cam.position, cam.target = eye, eye + way * 10.0
        cam.up = up
        cam.fov = 62.0 / self.zoom
        return None

    # -- drawing the fight

    def draw_fight(self, f, dt):
        b, r = self.fight, procgen.renderer()
        cab = self.place_camera(dt)
        sky = self.skies[self.land.look[5]]
        lights = sky.apply(procgen.Lights())
        lights.fog_near, lights.fog_far = self.land.look[6]
        if self.land.field.theme == "ash":                      # (dusk, but you can still see who's shooting)
            lights.ambient = tuple(c * 1.5 + 0.10 for c in lights.ambient)
            lights.sun = tuple(c * 1.5 for c in lights.sun)
        scene.clear(sky.clear_colour)
        r.lights = lights
        r.begin(self.cam, f)
        frustum(r)
        sky.draw(r)
        self.land.draw(r, self.t)
        self.draw_units(r, cab is not None)
        for i in b.items:
            m = procgen.yaw_matrix(i["x"], i["y"] + 1.0 + 0.3 * math.sin(self.t * 2), i["z"], self.t * 60, 2.2)
            self.land.crate.draw(r, m, (0.7, 1.3, 0.7, 1) if i["kind"] == "mend" else (1.4, 1.1, 0.6, 1))
        self.draw_shots(r, dt)
        if self.field_ is not None:
            c = b.shell
            self.field_.step(dt)
            self.bubbles.step(dt)
            self.bubbles.draw(r, self.field_, procgen.yaw_matrix(c.x, c.y, c.z), visible=0.5)
        if self.snow is not None:
            self.snow.step(dt, self.cam.position)
            self.snow.draw(r)
        self.fx.draw(r)
        if cab is not None:
            self.draw_cab(r, cab)
        r.end()

    def draw_units(self, r, inside):
        b, eye = self.fight, self.cam.position
        marks = []
        for u in b.units:
            if inside and u is b.you:
                continue
            if u.kind == "suit" and u.dead and u.gone > 6:
                continue
            h = u.h + 2
            if not seen(r, (u.x - h, u.y - 3, u.z - h), (u.x + h, u.y + h, u.z + h), 560.0 if u.r > 1 else 260.0):
                continue
            m = rig(unit_key(u), wait=False)
            if m is None:
                continue
            hot = 0.30 if u.dead and u.kind != "suit" else 1.0
            blink = 1.0 + 0.8 * max(0.0, 1.0 - (b.t - u.hurt_at) * 9.0) if not u.dead else hot
            tint = (blink, blink, blink, 1.0)
            if u.kind in ("mech", "suit"):
                pose_walker(m.model, u, b.field, self.t)
                gone = [p for p in ("right", "left") if u.kind == "mech" and u.hp[p] <= 0]
                hide = tuple(f"{a}_{p[0]}" for p in gone for a in ("arm", "forearm"))
                at = procgen.yaw_matrix(u.x, u.y, u.z, math.degrees(u.yaw))
                if m.model.meta["rig"]["kind"] == "tracked":
                    at = lie(b.field, u)
                m.draw(r, at, tint=tint, hide=hide)
            else:
                size = 1.7 if u.kind == "target" else 1.0
                at = lie(b.field, u) @ scene.scale(size) if u.kind != "turret" else \
                    procgen.yaw_matrix(u.x, u.y, u.z, math.degrees(u.yaw))
                if u.kind == "target" and u.dead:
                    at = at @ scene.rotate_x(-82.0)
                turn = {"turret": W._turn(u.face - u.yaw)} if u.kind in ("tank", "turret") else None
                m.draw(r, at, tint=tint, turn=turn)
            if not u.dead or u.kind == "mech":
                marks.append((u.x, u.z, u.r * (1.5 if u.kind == "mech" else 1.25), max(0.15, 0.55 - u.up * 0.03)))
            if u.kind == "mech" and not u.dead:
                self.trouble(u)
        q, col = [], []
        for x, z, s, a in marks:                                # soft shadows, lying on the ground
            if math.dist((x, z), (eye[0], eye[2])) < 300:
                q.append([(x + i * s, b.field.ground(x + i * s, z + j * s) + 0.12, z + j * s)
                          for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
                col.append((0, 0, 0, a))
        if q:
            r.quads(self.dots, np.array(q, np.float32), SOFT, col)

    def trouble(self, u):
        """Smoke, sparks and flames from what's been shot away, and from jets."""
        fx, k = self.fx, random.random()
        if u.whole < 0.45 and k < 0.10:
            fx.spawn("smoke", u.middle(), 3.5, rise=2.5, color=(0.3, 0.3, 0.3, 0.6))
        if (u.hp["right"] <= 0 or u.hp["left"] <= 0 or u.lame) and k > 0.965:
            part = next((p for p in ("right", "left") if u.hp[p] <= 0), None)
            at = u.middle() if part is None else u.muzzle(part)
            fx.spawn("sparks", ((at[0] + u.x) / 2, u.y + (2.5 if part is None else u.h * 0.7), (at[2] + u.z) / 2), 2.4)
        if u.shut > 0 and k < 0.2:
            fx.spawn("smoke", u.middle(), 4.0, rise=3.5, color=(0.9, 0.92, 0.95, 0.6))
        if u.jets_on and k < 0.75:
            s, c = math.sin(u.face), math.cos(u.face)
            for side in (-0.8, 0.8):
                fx.spawn("fire", (u.x - s * 1.6 + c * side, u.y + u.h * 0.52, u.z - c * 1.6 - s * side), 1.8,
                         rise=-14.0, speed=2.5)

    def draw_shots(self, r, dt):
        b, pos, size, axis, col = self.fight, [], [], [], []
        for s in b.shots:
            if s.age < 0:
                continue
            homing = s.spec.get("salvo", 1) > 1 or s.what == "rocket"
            heavy = s.what in ("cannon", "tank")
            if homing and random.random() < 0.7:
                self.fx.spawn("smoke", (s.x, s.y, s.z), 1.3, speed=1.8, color=(0.85, 0.85, 0.85, 0.55))
            long = 2.0 if homing else 7.0 if heavy else 5.0
            wide = 0.55 if homing or heavy else 0.22 if s.by.kind != "suit" else 0.12
            back = min(long, max(0.0, s.age) * s.v)
            pos.append((s.x - s.way[0] * back / 2, s.y - s.way[1] * back / 2, s.z - s.way[2] * back / 2))
            size.append((wide, max(0.3, back)))
            axis.append(s.way)
            c = TRACERS.get(s.what, (1.0, 0.8, 0.4))
            col.append((*c, 1.0) if s.side == 0 else (1.0, c[1] * 0.55, c[2] * 0.5, 1.0))
        keep = []
        for q in self.beams:
            q[2] += dt
            a, z, t, side = q
            fade = 1.0 - t / 0.28
            if fade <= 0:
                continue
            keep.append(q)
            d = z - a
            n = float(np.linalg.norm(d)) or 1.0
            c = (0.45, 0.85, 1.0) if side == 0 else (1.0, 0.35, 0.65)
            for wide, tone in ((0.9, c), (0.3, (1.0, 1.0, 1.0))):
                pos.append((a + z) / 2)
                size.append((wide * fade, n))
                axis.append(d / n)
                col.append((*tone, fade * 0.9))
        self.beams = keep
        if pos:
            r.sprites(self.dots, pos, np.array(size, np.float32), STREAK, col, axis=np.array(axis, np.float32))

    def draw_cab(self, r, cab):
        u = self.fight.you
        w = u.guns.get("right") or u.guns.get("left") or u.guns.get("back")
        ammo = 1.0 if w is None or w.ammo is None else w.ammo / w.spec["ammo"]
        rx, ry = (-math.sin(self.yaw - u.yaw), math.cos(self.yaw - u.yaw))
        go = u.v / max(1.0, u.top_speed)
        blink = float(self.t * 3 % 1 < 0.6)
        vals = dict(heat=u.heat / 100, ammo=ammo, speed=abs(u.v), heading=u.look % W.TAU, power=0.35 + 0.6 * abs(go),
                    lock=float(u.lock >= 1.0), warn=blink * float(u.heat > 75 or u.whole < 0.35),
                    shield_up=float(u.guarding), strafe=rx * go, walk=ry * go, pitch_stick=self.pitch,
                    hull=u.whole, radio=float(self.radio.busy()))
        dim = 0.35 if u.shut > 0 else 1.0
        cab.draw(r, {k: v for k, v in vals.items() if k in cab.values}, tint=(dim, dim, dim, 1.0))

    # -- the hangar, drawn

    def draw_hangar(self, f, dt):
        c, r, tall = self.co, procgen.renderer(), f.width < f.height
        lights = procgen.Lights((-0.35, -1.0, -0.65), (0.62, 0.60, 0.55), (0.34, 0.36, 0.40))
        lights.fog, lights.fog_near, lights.fog_far = (0.05, 0.06, 0.07), 38.0, 95.0
        at = c.active * 13.0
        self.bay_x = getattr(self, "bay_x", at)
        self.bay_x += (at - self.bay_x) * min(1.0, dt * 4)
        h = W.CHASSIS[c.mech["chassis"]]["h"]
        a = 0.35 * math.sin(self.t * 0.22)
        far = 35.0 if tall else 21.0
        cam = self.cam
        cam.fov, cam.up = 50.0, np.array((0.0, 1.0, 0.0))
        off = 0.0 if tall else far * 0.36 * min(1.4, f.width / f.height / 1.6)
        drop = far * 0.27 if tall else 0.0
        cam.position = np.array((self.bay_x + off + math.sin(a) * far, 5.0, math.cos(a) * far))
        cam.target = np.array((self.bay_x + off, h * 0.5 - drop, 0.0))
        r.lights = lights
        scene.clear((*lights.fog, 1))
        r.begin(cam, f)
        frustum(r)
        for mesh, tex in self.hall:
            r.draw(mesh, None, tex)
        for n, m in enumerate(c.garage):
            x = n * 13.0
            self.bay.draw(r, scene.translate(x, 0, -3.4))
            q = rig(mech_key(m))
            busy = 1.0 if n == c.active else 0.0
            mechframe.stand(q.model, twist=0.10 * math.sin(self.t * 0.5) * busy,
                            aim=[0.12] * len(q.model.meta["rig"].get("arms", [])))
            k = 1.0 if n == c.active else 0.75
            hide = tuple(f"{a_}_{p[0]}" for p in ("right", "left") if m["wear"][p] >= 1.0 for a_ in ("arm", "forearm"))
            q.draw(r, scene.translate(x, 0.3, 0.6), tint=(k, k, k, 1), hide=hide)
            if m["wear"]["torso"] > 0.5 and random.random() < 0.03:
                self.fx.spawn("sparks", (x + random.uniform(-1, 1), h * 0.6, 2.4), 1.6)
        self.crane.draw(r, scene.translate(-14.0, 0, -1))
        s = rig(key("armour/suit", c.suit, scheme="auto"))
        mechframe.stand(s.model, aim=[0.2] * len(s.model.meta["rig"].get("arms", [])))
        s.draw(r, procgen.yaw_matrix(at + (3.4 if tall else 4.6), 0.0, 4.6, -20))
        x = [n * 13.0 for n in range(len(c.garage))]
        r.quads(self.dots, np.array([[(q + i * 5, 0.05, 0.6 + j * 5) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                                     for q in x], np.float32), SOFT, (0, 0, 0, 0.5))
        self.fx.draw(r)
        r.end()

    # -- the fight's instruments

    def hud(self, f):
        b, u, w, h, k = self.fight, self.fight.you, f.width, f.height, pad.scale
        dl, tall, touch_ = imgui.get_background_draw_list(), f.width < f.height, ctl.touch
        white, dim = (240, 242, 238), (190, 198, 200)
        mech = u.kind == "mech"
        if self.flash > 0:
            dl.add_rect_filled((0, 0), (w, h), hud.col((200, 30, 20), self.flash * 0.6))
        # the sight
        cx, cy = w / 2, h / 2
        if self.seated and scene.through is not None:           # (their head's their own: it's where the guns point)
            (cx, cy), _ = hud.project(self.cam, f, self.cam.position + np.array(W.ahead(u.look, u.pitch)) * 200.0)
        guns = [q for s, q in u.guns.items() if s != "back"]
        aimed = u.target is not None
        col = (255, 120, 90) if aimed else (235, 240, 235)
        hud.crosshair(dl, (cx, cy), "brackets" if mech else "cross", 13 * k if mech else 7 * k, col, 11 * k, 2.2)
        dl.add_circle_filled((cx, cy), 1.8 * k, hud.col(col))
        for n, q in enumerate(guns[:2]):                        # what's still reloading, either side
            if q.spec.get("gap", 0) > 0.6 and q.ready < 1:
                x = cx + (30 if q.slot == "right" else -30) * k
                hud.bar(dl, (x - 2.5 * k, cy - 14 * k, x + 2.5 * k, cy + 14 * k), 1.0, colour=(60, 70, 74))
                dl.add_rect_filled((x - 2.5 * k, cy + (14 - 28 * q.ready) * k), (x + 2.5 * k, cy + 14 * k),
                                   hud.col((250, 210, 110)))
        if self.hit[0] > 0:
            hud.hit_marker(dl, (cx, cy), self.hit[0], self.hit[1], 13 * k)
        if aimed:
            self.target_box(f, dl, u, k)
        hud.damage_arcs(dl, (cx, cy), min(w, h) * 0.22, self.arcs.arcs(-math.degrees(self.yaw)))
        hud.damage_numbers(dl, self.cam, f, self.numbers, 17 * k)
        # what's to be done
        todo = [q for q in b.goals if not q.done]
        flat = lambda x, z: (-x, z)  # noqa: E731   (the instruments have north up and east to the right)
        things = []
        labels = []
        for q in todo:
            x, y, z = q.at()
            things.append({"pos": flat(x, z), "colour": (250, 205, 60)})
            if q.label not in labels:
                labels.append(q.label)
        for q in todo[:6]:
            x, y, z = q.at()
            y = b.field.ground(x, z) + 4.0 if y is None else y + 1.5
            d = math.hypot(x - u.x, z - u.z)
            if d > 12:
                hud.marker(dl, self.cam, f, (x, y, z), far_off(d), (250, 205, 60), margin=56 * k, size=8 * k)
        if b.pilot is not None and not b.mech.dead:
            m = b.mech
            d = math.hypot(m.x - u.x, m.z - u.z)
            if d > 8:
                hud.marker(dl, self.cam, f, (m.x, m.y + m.h + 1, m.z), "your mech " + far_off(d), (130, 210, 255),
                           margin=56 * k, size=8 * k)
            things.append({"pos": flat(m.x, m.z), "colour": (130, 210, 255)})
        for i in b.items:
            things.append({"pos": flat(i["x"], i["z"]), "colour": (130, 230, 130), "size": 2.5})
        strip = (w * 0.34, 8, w * 0.66, 8 + 26 * k) if not tall else (w * 0.05, 8, w * 0.62, 8 + 24 * k)
        marks = [t for t in things if "size" not in t]
        hud.compass(dl, strip, -math.degrees(self.yaw) % 360, marks, flat(u.x, u.z), 130.0)
        y = 8 if not tall else 58 * k
        wide = int(max(18, (w * 0.32 if not tall else w * 0.62) / (7.6 * k)))
        for n, label in enumerate(labels[:2]):
            left = sum(q.label == label for q in todo)
            words = label + (f"  ({left})" if left > 1 else "")
            for line in textwrap.wrap(words, wide):
                hud.text(dl, (12, y), (255, 226, 140) if n == 0 else dim, line, 15 * k)
                y += 18 * k
        for q in todo:
            share = q.box.hp / q.box.full if q.kind == "hold" and q.box else q.got if q.kind == "convoy" else None
            if share is None and b.beacon is not None:
                share, q = max(0.0, b.beacon.hp) / b.beacon.full, None
            if share is not None:
                hud.bar(dl, (12, y, 12 + 150 * k, y + 13 * k), share, colour=(110, 190, 240),
                        label="the road" if q is not None and q.kind == "convoy" else "command post")
                y += 18 * k
                break
        for n, q in enumerate(b.lorries):
            hud.bar(dl, (12 + n * 52 * k, y, 12 + (n * 52 + 46) * k, y + 9 * k), q.whole, colour=(130, 200, 120))
        if b.lorries:
            y += 15 * k
        self.doll(dl, 12, y + 4, k)
        # round about
        foes = [{"pos": flat(q.x, q.z), "colour": (255, 90, 70) if q.kind != "suit" else (255, 160, 90),
                 "size": 3.6 if q.r > 1 else 2.4} for q in b.foes() if q.kind != "target"]
        mates = [{"pos": flat(q.x, q.z), "colour": (110, 210, 130)} for q in b.foes(0) if q not in (u, b.pilot)]
        rad = 46 * k
        at = (w - rad - 12, rad + 10) if not touch_ else (w * 0.74, rad + 10)
        if tall:
            at = (w - rad - 10, h * 0.09 + rad)
        hud.radar(dl, at, rad, -math.degrees(self.yaw), flat(u.x, u.z), foes + mates + things, 170.0)
        self.weapons(dl, u, w, h, k, tall)
        self.prompts(f, dl, u, k, tall)
        if self.msg_t > 0:
            lines = textwrap.wrap(self.msg, 44 if tall else 64)
            size = min(21 * k, w * 1.75 / max(1, *map(len, lines)))
            for n, line in enumerate(lines):
                y = h * (0.375 if tall else 0.24) + n * size * 1.3
                hud.text(dl, (w / 2, y), (255, 240, 170), line, size, centre=True, alpha=min(1.0, self.msg_t * 2))
        if u.shut > 0:
            hud.text(dl, (w / 2, h * 0.38), (255, 120, 90), "SHUT DOWN", 34 * k, centre=True)
            hud.text(dl, (w / 2, h * 0.38 + 30 * k), white,
                     f"{u.shut:.1f} s" + (f"   {ctl.prompt('@cool', 'C', 'COOL')}: flush coolant" if b.flushes else ""),
                     16 * k, centre=True)
        self.feed.limit = 2 if tall else 4
        hud.feed(dl, (w - 14, at[1] + rad + 14 * k), self.feed, 15 * k)
        self.radio.draw(f, (w * 0.5, h * (0.31 if tall else 0.09) + 14 * k), w * 0.8 if tall else min(w * 0.36, 440))
        self.buttons(dl, u, k)
        ctl.hint(f, "Click to fight  -  Esc frees the mouse")

    def target_box(self, f, dl, u, k):
        """Corners round what you're looking at, how it's doing, and how nearly the missiles have it."""
        q = u.target
        (x, y), behind = hud.project(self.cam, f, q.middle())
        if behind:
            return
        d = math.dist(q.middle(), self.cam.position)
        s = max(16 * k, min(f.height * 0.4, q.h * 0.62 / max(1.0, d) * f.height / math.tan(
            math.radians(self.cam.fov / 2)) / 1.0))
        locked = u.lock >= 1.0
        col = (255, 90, 70) if locked else (255, 200, 110)
        c, n = hud.col(col), s * 0.3
        for i in (-1, 1):
            for j in (-1, 1):
                dl.add_line((x + i * s, y + j * s), (x + i * (s - n), y + j * s), c, 2.0)
                dl.add_line((x + i * s, y + j * s), (x + i * s, y + j * (s - n)), c, 2.0)
        top = y - s - 26 * k
        hud.text(dl, (x, top), (245, 240, 230), f"{q.title}  {far_off(d)}", 13 * k, centre=True)
        half = 34 * k
        hud.bar(dl, (x - half, top + 10 * k, x + half, top + 15 * k), q.whole, colour=(230, 90, 70))
        if 0 < u.lock:
            hud.text(dl, (x, y + s + 11 * k), col, "LOCKED" if locked else "locking", 13 * k, centre=True)
        elif q.helpless and q.name in W.PLAYABLE:
            hud.text(dl, (x, y + s + 11 * k), (150, 235, 150), "HELPLESS: board it on foot", 13 * k, centre=True)

    def doll(self, dl, x, y, k):
        """Your mech (or you) as boxes: green, yellow, red, gone."""
        b, u = self.fight, self.fight.you
        m = b.mech
        shade = lambda v: (110, 200, 120) if v > 0.6 else (240, 200, 80) if v > 0.3 else (240, 90, 60)  # noqa: E731
        dl.add_rect_filled((x, y), (x + 92 * k, y + 74 * k), hud.col((14, 20, 24), 0.5), 8)
        ox, oy = x + 46 * k, y + 6 * k
        for part, (x0, y0, x1, y1) in dict(torso=(-13, 0, 13, 28), right=(18, 2, 30, 34), left=(-30, 2, -18, 34),
                                           legs=(-13, 31, 13, 60)).items():
            v = m.hp[part] / m.full[part] if not m.dead else 0.0
            box = (ox + x0 * k, oy + y0 * k), (ox + x1 * k, oy + y1 * k)
            if v > 0:
                dl.add_rect_filled(*box, hud.col(shade(v), 0.35), 3)
                top = box[1][1] - (box[1][1] - box[0][1]) * v
                dl.add_rect_filled((box[0][0], top), box[1], hud.col(shade(v), 0.9), 3)
            else:
                dl.add_rect(*box, hud.col((130, 130, 130), 0.7), 3)
        if u is b.pilot:
            v = u.whole
            hud.bar(dl, (x, y + 80 * k, x + 92 * k, y + 92 * k), v, colour=shade(v), label="suit")

    def weapons(self, dl, u, w, h, k, tall):
        """Heat, coolant, jets, and each weapon with what it has left."""
        touch_ = ctl.touch
        mech = u.kind == "mech"
        n = max(1, len(u.guns))
        each = 104 * k
        x0 = w / 2 - n * each / 2
        y1 = h - 10
        if touch_:
            each = min(each, w * 0.24 / max(1, n) if not tall else w * 0.50 / max(2, n))
            x0 = w * 0.42 - n * each / 2 if not tall else 6
            y1 = h - 8
        keys = dict(right=("@right", "LMB"), left=("@left", "RMB"), back=("@back", "Q"))
        order = [s for s in ("left", "back", "right") if s in u.guns]
        for i, slot in enumerate(order):
            q = u.guns[slot]
            x = x0 + i * each
            box = (x + 3, y1 - 38 * k), (x + each - 3, y1)
            dry = q.dry
            dl.add_rect_filled(*box, hud.col((60, 20, 16) if dry else (14, 20, 24), 0.62), 6)
            if q.spec.get("guard"):
                share, left = q.guard / q.spec["guard"], f"{q.guard:.0f}"
            else:
                share, left = q.ready, "" if q.ammo is None else "EMPTY" if dry else str(q.ammo)
            dl.add_rect_filled((box[0][0], box[1][1] - 4 * k), (box[0][0] + (each - 6) * share, box[1][1]),
                               hud.col((120, 200, 230) if share >= 1 else (220, 170, 80)), 2)
            name = SHORT.get(q.name, q.name.upper())
            hud.text(dl, (x + each / 2, y1 - 27 * k), (235, 238, 234), name, min(12.5 * k, each * 1.5 / len(name)),
                     centre=True)
            hint = left if touch_ or ctl.pads.active and not left else f"{left}  [{ctl.prompt(*keys[slot])}]".strip()
            hud.text(dl, (x + each / 2, y1 - 13 * k), (255, 214, 130) if not dry else (255, 110, 90), hint, 12 * k,
                     centre=True)
        if not mech:
            return
        y = y1 - 56 * k
        half = max(n * each / 2, 70 * k) if not tall else w * 0.20
        cx = x0 + (n * each / 2 if not tall else half)
        hot = u.heat / 100
        col = (90, 170, 220) if hot < 0.5 else (240, 190, 80) if hot < 0.8 else (250, 80, 50)
        hud.bar(dl, (cx - half, y, cx + half, y + 11 * k), hot, colour=col, label="heat")
        for i in range(self.fight.flushes):
            dl.add_circle_filled((cx + half + (12 + i * 12) * k, y + 5 * k), 4 * k, hud.col((130, 215, 245)))
        if u.spec["jets"]:
            hud.bar(dl, (cx - half, y - 9 * k, cx + half, y - 4 * k), u.fuel, colour=(230, 160, 90))

    def prompts(self, f, dl, u, k, tall):
        """What holding use would do."""
        b = self.fight
        got = b.hand()
        if got is None:
            return
        what, _, about = got
        far = ""
        if what == "out":
            near = [q for q in b.goals if q.kind in ("use", "carry") and not q.done
                    and math.hypot(q.x - u.x, q.z - u.z) < 45]
            if not near:                                        # (you still can, but nobody needs telling)
                return
            far = "climb out: this one's on foot"
        words = {"out": far, "in": "climb in", "use": "throw the switch", "carry": "pick up the case",
                 "take": f"take this {getattr(about, 'title', '')}"}[what]
        words = f"Hold {ctl.prompt('@use', 'F', 'USE')}: {words}"
        x, y = f.width / 2, f.height * (0.66 if not tall else 0.575)
        hud.text(dl, (x, y), (240, 244, 236), words, 16 * k, centre=True)
        if b.using > 0:
            hud.bar(dl, (x - 70 * k, y + 14 * k, x + 70 * k, y + 22 * k), b.using, colour=(140, 220, 150))

    def buttons(self, dl, u, k):
        b = self.fight
        if not ctl.touch:
            return
        dark = (16, 28, 36)
        if stick.fingers:
            c, (sx, sy), r = stick.center, stick.value, stick.radius_px
        else:
            x0, y0, x1, y1 = stick.rect()
            c, (sx, sy), r = ((x0 + x1) / 2, y0 + (y1 - y0) * 0.62), (0.0, 0.0), stick.radius_px
        dl.add_circle(c, r, hud.col((230, 235, 235), 0.35), 40, 2.0)
        dl.add_circle_filled((c[0] + sx * r, c[1] + sy * r), r * 0.42, hud.col((230, 235, 235), 0.35))
        name = lambda s: SHORT.get(u.guns[s].name, "") if s in u.guns else ""  # noqa: E731
        hot = (b.hand() or ("out",))[0] != "out"
        shown = [(right_btn, name("right"), (150, 60, 40), "right" in u.guns),
                 (left_btn, name("left"), (150, 60, 40), "left" in u.guns),
                 (back_btn, name("back"), (150, 95, 30), "back" in u.guns),
                 (jets_btn, "JETS" if u.spec.get("jets") else "JUMP", dark, u.kind == "suit" or u.spec["jets"]),
                 (use_btn, "USE", (40, 120, 70) if hot else dark, True),
                 (cool_btn, f"COOL {b.flushes}", (30, 90, 120), u.kind == "mech"),
                 (order_btn, "ORDER", dark, b.wing is not None or u is b.pilot),
                 (view_btn, "VIEW", dark, True), (menu_btn, "MENU", dark, True)]
        for btn, label, col, on in shown:
            if on:
                x0, y0, x1, y1 = btn.rect()
                c, r = ((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.45
                dl.add_circle_filled(c, r, hud.col(col, 0.85 if btn.held else 0.55))
                hud.text(dl, c, (244, 244, 236), label, min(14 * k, r * 3.0 / max(4, len(label))), centre=True)

    # -- the menus

    def window(self, f, title, width=460, x=0.5, y=0.5, height=0):
        imgui.set_next_window_pos((f.width * x, f.height * y), imgui.Cond_.always, (x, y))
        imgui.set_next_window_size((min(width, f.width - 12), height))
        imgui.set_next_window_size_constraints((100, 0), (f.width, f.height - 8))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)

    def options(self):
        imgui.text("The other side:")
        for name in W.LEVELS:
            imgui.same_line()
            if imgui.radio_button(name, self.opt["level"] == name):
                self.opt["level"] = name
                if self.fight is not None:
                    self.fight.level = W.LEVELS[name]
        _, self.opt["assist"] = imgui.checkbox("Help me aim", self.opt["assist"])
        _, self.opt["speak"] = imgui.checkbox("Control talks on the radio", self.opt["speak"])
        was = self.opt["music"]
        _, self.opt["music"] = imgui.checkbox("Music", was)
        if was and not self.opt["music"] and self.tune is not None:
            self.tune.stop()
            self.tune = None
        controls.option(ctl)

    def title(self, f):
        self.window(f, "Brackmoor Company")
        imgui.text_wrapped("One mech, one hangar, and a stack of bills. The Marches always have work for somebody who "
                           "can walk through a wall.")
        pick = saves.menu(self.slot, "Open for business")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.opt.update(d.get("opt", {}))
                self.begin(W.Company.from_dict(d["company"]))
        elif pick == "new":
            self.begin(W.Company(random.randrange(1, 100000)))
        self.options()
        BADGES.menu()
        imgui.end()

    def hangar(self, f):
        c, tall = self.co, f.width < f.height
        title = f"Week {c.week + 1}    {c.money:,} crowns    rank {c.rank}###hangar"
        if tall:
            self.window(f, title, f.width - 12, 0.5, 1.0, f.height * 0.58)
        else:
            self.window(f, title, max(400, f.width * 0.52), 1.0, 0.5, f.height - 12)
        if imgui.begin_tab_bar("hangar"):
            for name, page in (("Contracts", self.page_jobs), ("Mech", self.page_mech), ("Market", self.page_market),
                               ("Crew", self.page_crew), ("Options", self.page_options)):
                flags = imgui.TabItemFlags_.set_selected if self.tab == name else 0
                if imgui.begin_tab_item(name, None, flags):
                    imgui.begin_child("page", (0, 0))
                    page(f)
                    imgui.end_child()
                    imgui.end_tab_item()
            self.tab = None
            imgui.end_tab_bar()
        imgui.end()

    def note(self, text, colour=(0.62, 0.66, 0.68, 1)):
        imgui.push_style_color(imgui.Col_.text, colour)
        imgui.text_wrapped(text)
        imgui.pop_style_color()

    def page_jobs(self, f):
        c = self.co
        m = c.mech
        ok = c.fit_to_go()
        if not ok:
            self.note("Your mech can't go like this: " + (
                "it's too heavy." if W.room(m) < 0 else "it's a wreck. Mend it first (see Mech)."), (1, 0.55, 0.4, 1))
        elif c.repair_cost() > 0:
            if imgui.button(f"Mend the {W.CHASSIS[m['chassis']]['title']}: {c.repair_cost():,}", (-1, 34)):
                self.mend()
        for n, job in enumerate(self.jobs):
            imgui.push_id(n)
            imgui.begin_disabled(not ok)
            if imgui.button(f"{job['title']}: {job['pay']:,} crowns", (-1, 42)):
                procgen.play("ui_confirm", 0.4)
                self.take(job)
            if n == 0:
                imgui.set_item_default_focus()
            imgui.end_disabled()
            best = c.best.get(job["kind"], 0)
            hard = "easy work" if job["rank"] < c.rank else "a fair fight" if job["rank"] == c.rank else "hard going"
            imgui.text_wrapped(job["about"])
            against = "" if job["kind"] == "shakedown" else f" Against {job['foe']}."
            self.note(f"{job['place']}, {hard}.{against} {'*' * best}")
            imgui.pop_id()

    def mend(self):
        procgen.play("build_complete", 0.5)
        self.co.mend()
        self.save()

    def page_mech(self, f):
        c = self.co
        for n, m in enumerate(c.garage):
            if n % 3:
                imgui.same_line()
            if imgui.radio_button(f"{W.CHASSIS[m['chassis']]['title']}##{n}", c.active == n):
                c.active = n
        m = c.mech
        spec = W.CHASSIS[m["chassis"]]
        self.note(spec["note"])
        used = W.weight(m)
        imgui.progress_bar(min(1.0, used / spec["tons"]), (-1, 0), f"{used} of {spec['tons']} tons")
        worn = ", ".join(f"{p} {100 - int(100 * v)}%" for p, v in m["wear"].items() if v > 0.01)
        if worn:
            if imgui.button(f"Mend: {c.repair_cost():,}", (150, 34)):
                self.mend()
            imgui.same_line()
            imgui.text_wrapped(worn)
        for slot, label, table in (("right", "Right arm", W.WEAPONS), ("left", "Left arm", W.WEAPONS),
                                   ("back", "Back", W.BACKS)):
            imgui.set_next_item_width(-90)
            if imgui.begin_combo(f"{label}##{slot}", table[m[slot]]["title"]):
                for name, w in table.items():
                    why = c.can_fit(slot, name)
                    if why == "not for sale":
                        continue
                    price = "" if name == "none" else "in the store" if not c.cost(slot, name) else f"{w['price']:,}"
                    words = f"{w['title']}   {w['tons']} t   {'fitted' if why == 'fitted' else price}" + (
                        f"   {why}" if why not in ("", "fitted") else "")
                    if imgui.selectable(f"{words}##{name}", why == "fitted",
                                        imgui.SelectableFlags_.disabled if why not in ("", "fitted") else 0):
                        if c.fit(slot, name):
                            procgen.play("equip", 0.5)
                            self.save()
                imgui.end_combo()
            self.note(self.facts(slot, m[slot]))
        for what, label, price in (("sinks", "Cooling", W.SINK), ("plate", "Armour plate", W.PLATE)):
            if imgui.button(f"-##{what}", (34, 30)) and c.tune(what, -1):
                procgen.play("ui_click", 0.4)
            imgui.same_line()
            imgui.begin_disabled(W.room(m) < 1 or c.money < price)
            if imgui.button(f"+##{what}", (34, 30)) and c.tune(what, 1):
                procgen.play("ui_click", 0.4)
            imgui.end_disabled()
            imgui.same_line()
            imgui.text(f"{label}: {m[what]} t  ({price} a ton)")
        imgui.text("Paint")
        for n, paint in enumerate(W.PAINTS):
            if n % 5:
                imgui.same_line()
            if imgui.radio_button(f"{paint}##paint", m["paint"] == paint):
                m["paint"] = paint

    def facts(self, slot, name):
        w = (W.BACKS if slot == "back" else W.WEAPONS)[name]
        if name == "none":
            return "Empty. Lighter, and cooler."
        if w.get("guard"):
            return f"{w['note']} Soaks up {w['guard']:.0f} at a time."
        reach = f"{w['reach']:.0f} m" if "reach" in w else f"{w['far']:.0f} m"
        ammo = "" if w.get("ammo") is None else f", {w['ammo']} rounds"
        harm, heat = w["harm"] * w.get("salvo", 1) / w["gap"], w["heat"] / w["gap"]
        return f"{w['note']} {harm:.0f} harm and {heat:.0f} heat a second, {reach}{ammo}."

    def page_market(self, f):
        c = self.co
        imgui.text(f"Mechs ({len(c.garage)} of {W.BAYS} bays full)")
        for name in W.PLAYABLE:
            spec = W.CHASSIS[name]
            if not spec["price"]:
                continue
            can = c.on_sale(name)
            imgui.begin_disabled(not can or spec["price"] > c.money or len(c.garage) >= W.BAYS)
            if imgui.button(f"{spec['title']}: {spec['price']:,}##{name}", (220, 34)) and c.buy(name):
                procgen.play("coin", 0.5)
                self.count_bays()
                self.save()
            imgui.end_disabled()
            self.note(spec["note"] if can else "Nobody here will show you one yet: make a bigger name.")
        if len(c.garage) > 1:
            m = c.mech
            if imgui.button(f"Sell the {W.CHASSIS[m['chassis']]['title']} (about {int(c.worth(m) * 0.4):,})", (-1, 32)):
                c.sell(c.active)
                procgen.play("coin", 0.5)
                self.save()
        if c.store:
            imgui.separator()
            imgui.text("In the store")
            for key, n in list(c.store.items()):
                slot, name = key.split(":")
                w = (W.BACKS if slot == "back" else W.WEAPONS)[name]
                if imgui.button(f"Sell##{key}", (70, 28)):
                    c.sell_part(key)
                    procgen.play("coin", 0.4)
                imgui.same_line()
                imgui.text(f"{w['title']} x{n}  ({int(w['price'] * 0.4):,} each)")

    def page_crew(self, f):
        c = self.co
        imgui.text("Your power armour")
        for name, s in W.SUITS.items():
            if name in c.suits:
                if imgui.radio_button(f"{s['title']}##suit", c.suit == name):
                    c.get_suit(name)
            else:
                imgui.begin_disabled(s["price"] > c.money)
                if imgui.button(f"{s['title']}: {s['price']:,}##suit", (180, 32)) and c.get_suit(name):
                    procgen.play("coin", 0.5)
                    self.save()
                imgui.end_disabled()
            self.note(s["note"])
        imgui.separator()
        imgui.text("A wing for the next job, paid when you're back")
        if imgui.radio_button("On my own", c.hired is None):
            c.hire(None)
        for name, chassis, fee, rank in W.WINGS:
            imgui.begin_disabled(c.rank < rank)
            if imgui.radio_button(f"{name}, {W.CHASSIS[chassis]['title']}: {fee:,}", c.hired == name):
                c.hire(name)
            imgui.end_disabled()
            if c.rank < rank:
                self.note(f"      Flies with nobody under rank {rank}.")

    def page_options(self, f):
        self.options()
        c = self.co
        imgui.text_wrapped(f"Contracts done: {c.wins}, and lost: {c.losses}. Theirs brought down: {c.kills}, and "
                           f"mechs taken: {c.taken}.")
        self.note("The company is saved after every contract and every purchase.")
        if imgui.button("Close up for the night", (-1, 40)):
            self.save()
            self.quiet()
            self.state = "title"

    def pause(self, f):
        self.window(f, self.job["title"])
        imgui.text_wrapped(self.job["about"])
        go = imgui.button("Back to it", (-1, 42))
        imgui.set_item_default_focus()
        if go or "escape" in tapped:
            self.state = "play"
            look.take()
        self.options()
        if imgui.button("Walk away from this one", (-1, 38)):
            self.fight.finish(False, "You walked away.")
            self.settle()
        imgui.end()

    def result_window(self, f):
        q = self.result
        self.window(f, self.job["title"] + "###result")
        if q["won"]:
            imgui.text_colored((1, 0.85, 0.4, 1), "Contract complete   " + "*" * q["stars"])
        else:
            imgui.text_colored((1, 0.5, 0.4, 1), q["reason"])
        rows = [("Pay", q["pay"]), ("Bounties", q["bounty"]), ("Your wing's fee", -q["fee"])]
        for label, n in rows:
            if n:
                imgui.text(f"{label}: {n:,}")
        for slot, name in q["salvage"]:
            imgui.bullet_text(f"Salvaged: {(W.BACKS if slot == 'back' else W.WEAPONS)[name]['title']}")
        for name in q["taken"]:
            imgui.bullet_text(f"Brought home: a {W.CHASSIS[name]['title']}")
        if q["repair"]:
            imgui.text(f"Repairs will come to {q['repair']:,}")
        if q["rank_up"]:
            imgui.text_colored((0.6, 0.9, 0.6, 1), f"The company's name is growing: rank {q['rank']}")
        if q["crowned"]:
            imgui.text_wrapped("The Iron Regent is scrap, and the Marches know your name. There's still work, if you "
                               "want it.")
        on = imgui.button("Back to the hangar", (-1, 44))
        imgui.set_item_default_focus()
        if on:
            self.loader, self.then = procgen.Loader(self.open_up(), "Home again"), self.home
            self.state = "loading"
        imgui.end()

    # -- each frame

    def draw(self, f):
        dt = min(f.dt, 0.05)
        self.t += dt
        playing = self.state == "play"
        self.tall = f.width < f.height
        places = TALL if self.tall else WIDE
        for btn, area in places.items():
            btn.area = area
        ctl.update(playing=playing)
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.07, 0.08, 0.09, 1))
                ctl.end_frame()
                return
            self.then()
        was = self.state
        if playing:
            if "escape" in tapped or "p" in tapped or menu_btn.pressed:
                self.state = "pause"
                rumble.stop()
                if self.jets is not None:
                    self.jets.volume = 0.0
            else:
                self.play(f, dt)
                for q in (self.arcs, self.numbers, self.feed):
                    q.step(dt)
                self.hit[0] = max(0.0, self.hit[0] - dt * 5)
                self.flash = max(0.0, self.flash - dt * 1.6)
                self.land.step(dt)
                self.mood()
        self.radio.update(dt)
        self.msg_t -= dt
        self.fade = max(0.0, self.fade - dt * 1.4)
        if self.tune is not None:
            self.tune.update(dt) if isinstance(self.tune, procgen.AdaptiveMusic) else self.tune.update()
        fighting = self.state in ("play", "pause", "result")
        if fighting or self.state == "hangar":
            if self.state != "pause":
                self.fx.step(dt)
            (self.draw_fight if fighting else self.draw_hangar)(f, dt if self.state != "pause" else 0.0)
        else:
            scene.clear((0.07, 0.08, 0.09, 1))
        ui.new_frame(f)
        if self.state == "play":
            self.hud(f)
        if fighting or self.state == "hangar":
            if self.fade > 0:
                imgui.get_background_draw_list().add_rect_filled((0, 0), (f.width, f.height),
                                                                 hud.col((10, 12, 14), self.fade))
        if was == self.state:                                   # (a key opens or shuts one menu)
            {"title": self.title, "hangar": self.hangar, "pause": self.pause,
             "result": self.result_window}.get(self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()

    def mood(self):
        """How tense the music is, and how loud the jets."""
        b, you = self.fight, self.fight.you
        if self.jets is not None:
            self.jets.volume = 0.35 if you.jets_on else 0.0
        if b.over or not isinstance(self.tune, procgen.AdaptiveMusic):
            return
        near = sum(1.0 if q.kind == "mech" else 0.5 for q in b.foes() if q.mind is not None and q.mind.alert
                   and math.hypot(q.x - you.x, q.z - you.z) < 220)
        self.tune.set(min(1.0, 0.12 + 0.22 * near + (0.2 if you.whole < 0.4 else 0.0)))


game = Game()
gl.run(view, game.draw)
