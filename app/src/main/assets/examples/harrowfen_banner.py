"""Harrowfen Banner: turn-based tactics with a small warband (procibattle's tactics module for the ground, the fights
and the road; its characters, creatures, forest, frost, swamp, dungeon and medieval kits for the art; drawn with
andopy_gui.procgen and a shader of its own for the land).

Each turn everybody of yours can walk and then do one thing. Nothing is left to luck: what the panel says a blow will
do, it does. Get behind people, get above them, and look at what they're standing in: grass burns, oil barrels go up,
water freezes under frost and carries lightning, and a good shove over a ledge beats any sword. Between fights your
band sits round the fire: choose the next job, what people learn, what they carry, and who comes along.

Touch: tap one of yours, then a blue cell to walk there (UNDO takes it back) or a foe to go for them; tap a skill to
see where it reaches, tap a target to see what it would do, and tap it again, or DO IT. Drag to look about, pinch to
come closer, and the round arrows turn the field.
Keys and mouse: point at things to see what would happen and click to do it; the right button lets go. 1 to 7 are the
skills, Space does what's shown, Tab is the next of yours, U takes a walk back, X is enough for this one, R ends the
turn, W A S D look about, Q and E turn the field, the wheel comes closer, T shows where they could strike, Escape is the
menu.
A gamepad: the left stick points and A is a tap, B lets go, X does what's shown, Y is the next of yours, LB and RB turn
the field, the right stick looks about and the triggers come closer, Select ends the turn.
"""
import math
import random
import textwrap

import numpy as np
from andopy_gui import awards, controls, gl, hud, imgui, procgen, rumble, saves, scene, talk, touch
from procibattle import hud as H
from procibattle import tactics as T
from procibattle import shields, voices

CELL, STEP = T.CELL, T.STEP
WHITE = (240, 238, 228)
# the colours of the ground: each kind's
SOIL = {"grass": (0.25, 0.35, 0.12), "dirt": (0.40, 0.30, 0.19), "stone": (0.42, 0.41, 0.39),
        "sand": (0.70, 0.60, 0.40), "snow": (0.80, 0.84, 0.90), "mud": (0.24, 0.19, 0.13),
        "shallow": (0.20, 0.36, 0.38), "deep": (0.06, 0.17, 0.24), "bridge": (0.42, 0.29, 0.17),
        "ice": (0.68, 0.84, 0.92)}
# each theme: its rock, the sky, how far you see, the light's strength, and what grows and lies about in it
LOOKS = {
    "meadow": dict(rock=(0.44, 0.38, 0.30), sky="day", fog=(34.0, 62.0), sound="amb_wind", light=1.0,
                   tree=[("forest/tree", v) for v in ("oak", "birch", "maple", "blossom")],
                   brush=[("forest/bush", v) for v in ("round", "fern", "berry", "flowering")],
                   rock_=[("forest/rock", "boulder"), ("forest/rock", "cluster")],
                   crag=[("forest/rock", "standing_stone")]),
    "wood": dict(rock=(0.36, 0.33, 0.28), sky="dawn", fog=(28.0, 54.0), sound="amb_forest", light=1.9,
                 tree=[("forest/tree", v) for v in ("pine", "spruce", "oak", "birch")],
                 brush=[("forest/bush", v) for v in ("fern", "bramble", "juniper", "round")],
                 rock_=[("forest/rock", "mossy"), ("forest/rock", "boulder")],
                 crag=[("forest/rock", "standing_stone")]),
    "fell": dict(rock=(0.36, 0.37, 0.41), sky="overcast", fog=(26.0, 52.0), sound="amb_wind", light=1.0,
                 tree=[("frost/tree", v) for v in ("snowy_pine", "snowy_spruce", "krummholz")],
                 brush=[("forest/bush", "juniper")], rock_=[("frost/ice", "ice_boulder"), ("forest/rock", "boulder")],
                 crag=[("forest/rock", "standing_stone")]),
    "marsh": dict(rock=(0.30, 0.27, 0.21), sky="overcast", fog=(20.0, 46.0), sound="amb_night", light=1.05,
                  mist=(0.47, 0.53, 0.45),
                  tree=[("swamp/tree", v) for v in ("snag", "cypress", "snag")],
                  brush=[("forest/bush", v) for v in ("fern", "bramble")], rock_=[("forest/rock", "mossy")],
                  crag=[("forest/rock", "standing_stone")]),
    "crypt": dict(rock=(0.27, 0.26, 0.27), sky="night", fog=(24.0, 60.0), sound="amb_dungeon", light=1.0,
                  tree=[("dungeon/prop", "pillar")], brush=[("dungeon/prop", "rubble")],
                  rock_=[("dungeon/prop", "sarcophagus"), ("dungeon/prop", "coffin")],
                  crag=[("dungeon/prop", "pillar"), ("dungeon/prop", "statue")])}
THINGS = {"crate": ("dungeon/prop", "crate"), "barrel": ("dungeon/prop", "barrel"), "chest": ("dungeon/prop", "chest"),
          "cage": ("dungeon/prop", "cage"), "engine": ("medieval/siege", "catapult")}
FOLK = ["peasant", "farmer", "miner", "herder", "merchant", "apothecary"]
STATUS = {"guard": "shield", "goaded": "stun", "rage": "strength", "slow": "slow", "watch": "haste", "burning": "burn",
          "poison": "poison", "hidden": "hidden", "song": "regen", "stun": "stun"}
WHY = {"behind": "from behind", "side": "from the side", "high": "from above", "low": "uphill", "cover": "in cover",
       "weak": "can't bear it", "falls": "over the edge", "drenched": "into the water",
       "stopped": "into something hard", "struck": "knocked into", "roused": "back on their feet",
       "cleansed": "cleansed"}
SAYS = {
    "go": ["Let's get this done.", "Stay close.", "I've had worse mornings."],
    "me": ["Yes?", "Ready.", "What do you need?"], "hit": ["Have that!", "Mind out!", "Got them!"],
    "kill": ["One less.", "Down they go!", "Next!"], "hurt": ["Ow! That hurt.", "I'm all right. Mostly.", "Cheeky!"],
    "low": ["I could do with some help here!", "I can't take another of those."],
    "fell": ["No! They've gone down!", "Somebody's hurt!"], "heal": ["Better. Thank you.", "Oh, that's good."],
    "won": ["That's that, then.", "Drinks! Who's buying?", "We're still here!"], "freed": ["Come on, quickly now."],
    "lost": ["Fall back! Fall back!"], "more": ["More of them!", "Behind you! There's more!"]}
MOODS = {"hit": "angry", "kill": "happy", "hurt": "scared", "low": "scared", "fell": "sad", "heal": "happy",
         "won": "happy", "lost": "sad", "more": "scared"}
PRIORITY = {"won": 6, "lost": 6, "fell": 5, "more": 5, "low": 4, "kill": 3, "freed": 3, "heal": 2, "hurt": 2, "hit": 1,
            "go": 2, "me": 1}
TIPS = ["Tap one of yours. The blue cells are where they can walk.",
        "Tap a foe to go for them, or a skill to see where it reaches.",
        "Blows from behind hit half as hard again, and can't be answered.",
        "Foes have a back too: walk round before you strike.",
        "Shoot from high ground: it flies further, and hits harder."]
BADGES = awards.Awards("harrowfen_banner", [
    awards.Award("first", "Under the Banner", "Win a battle", icon="quest"),
    awards.Award("push", "Mind the Step", "Shove ten foes over a ledge or into deep water", icon="down", goal=10),
    awards.Award("back", "Behind You", "Land 25 blows from behind", icon="sword", goal=25),
    awards.Award("fire", "Playing with Fire", "Catch three foes in one burning barrel or fire", icon="torch"),
    awards.Award("whole", "Not a Scratch", "Win a battle with nobody hurt at all", icon="shield"),
    awards.Award("wire", "By a Thread", "Win with one of yours left standing", icon="health"),
    awards.Award("kinds", "All in a Day's Work", "Win every kind of battle", icon="map", goal=len(T.KINDS)),
    awards.Award("folk", "Everybody Home", "Bring ten captives out", icon="key", goal=10),
    awards.Award("master", "Old Hand", "Have somebody reach level eight", icon="level_up"),
    awards.Award("hard", "The Hard Way", "Win a captain's hunt on hard", icon="favourite"),
    awards.Award("crown", "Harrowfen's Banner", "Bring down the Harrow Drake", icon="boss")])

view = gl.window("Harrowfen Banner")
ui = imgui.Renderer(view)
pad = touch.layer(view)
ctl = controls.Controls(view, lock=False)
ctl.pads.bind({"b": ("mouse3", "Let go"), "x": ("space", "Do it"), "y": ("tab", "Next of yours"),
               "lb": ("q", "Turn left"), "rb": ("e", "Turn right"), "select": ("r", "End the turn"),
               "start": ("Escape", "Menu"), "up": ("t", "Danger"), "left": ("u", "Undo")}, pointer=True)
tapped = ctl.tapped


# --------------------------------------------------------------------------- the ground, as it's drawn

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
in vec2 v_uv;                  // what sort of face (0 land, 1 water, 2 ice, 3 a side, 4 a bridge), how far down a side
uniform sampler2D noise, cells;
uniform vec2 size, half_;      // the whole drawn ground, and half the field, in metres
uniform vec3 rock;
uniform float time, dark, grid, rough;
uniform vec3 light_dir, light_color, ambient, fog_color, eye;
uniform float fog_near, fog_far;
uniform int n_points;
uniform vec3 point_pos[8], point_color[8];
uniform float point_range[8];
out vec4 frag;
void main() {
    vec2 p = v_world.xz;
    float far = distance(eye, v_world), sort = floor(v_uv.x + 0.5);
    vec3 n1 = texture(noise, p * 0.21).rgb, n2 = texture(noise, p * 0.043).rgb, n3 = texture(noise, p * 0.9).rgb;
    vec3 n = normalize(v_normal), c;
    vec2 wander = (n1.rg - 0.5) * 0.75 + (n3.rg - 0.5) * 0.25;
    vec3 top = texture(cells, (p + wander) / size + 0.5).rgb;
    float inside = step(max(abs(p.x) - half_.x, abs(p.y) - half_.y), 0.0);
    float shine = 0.0;
    if (sort == 0.0) {
        float grit = (0.70 + 0.35 * n2.g + 0.55 * (n1.b - 0.3)) * (0.88 + 0.35 * (n3.b - 0.3));
        c = top * mix(0.95, grit, rough);
        n.xz += (n1.rg - 0.5) * 0.5 * rough;
    } else if (sort == 1.0) {
        c = texture(cells, p / size + 0.5).rgb;
        float a = texture(noise, p * 0.11 + vec2(time * 0.012, time * 0.02)).r
                + texture(noise, p * 0.16 - vec2(time * 0.02, time * 0.009)).g;
        c = c * (0.75 + 0.35 * a);
        shine = smoothstep(1.22, 1.70, a) * 0.22;
    } else if (sort == 2.0) {
        float crack = 1.0 - smoothstep(0.0, 0.03, abs(texture(noise, p * 0.12).r - 0.5));
        c = vec3(0.62, 0.79, 0.88) * (0.85 + 0.3 * n2.g) + crack * 0.22;
        shine = 0.1 * n1.g;
    } else if (sort == 3.0) {
        float along = p.x + p.y;
        float bands = texture(noise, vec2(along * 0.018, v_world.y * 0.33)).g;
        c = rock * (0.45 + 0.95 * bands) * (0.75 + 0.5 * texture(noise, vec2(along * 0.4, v_world.y * 0.55)).b);
        c = mix(top * 0.8, c, smoothstep(0.02, 0.16, v_uv.y + (n1.r - 0.5) * 0.16));
        c *= 0.62 + 0.38 * exp(-v_uv.y * 0.7);
    } else if (sort == 5.0) {                                   // a wall: courses of squared stone
        float along = p.x + p.y, course = floor(v_world.y / 0.34);
        vec2 b = vec2(fract(along / 0.72 + 0.5 * mod(course, 2.0)), fract(v_world.y / 0.34));
        float each = texture(noise, vec2(floor(along / 0.72 + 0.5 * mod(course, 2.0)) * 0.37, course * 0.21)).g;
        float joint = smoothstep(0.0, 0.05, b.x) * smoothstep(1.0, 0.95, b.x) * smoothstep(0.0, 0.1, b.y)
                    * smoothstep(1.0, 0.9, b.y);
        c = rock * (0.75 + 0.9 * each) * (0.8 + 0.5 * texture(noise, vec2(along, v_world.y) * 0.5).b);
        c *= 0.45 + 0.55 * joint;
    } else {
        float board = fract(p.y * 2.6);
        c = top * (0.75 + 0.4 * n1.g) * (0.55 + 0.45 * smoothstep(0.0, 0.09, board) * smoothstep(1.0, 0.93, board));
    }
    if (sort != 3.0) {                                          // the grid, faintly, and the edge of the field
        vec2 g = abs(fract((p + half_) / 1.6 + 0.5) - 0.5) * 1.6;
        c *= 1.0 - inside * grid * (1.0 - smoothstep(0.012, 0.035, min(g.x, g.y)));
    }
    c *= mix(0.55, 1.0, inside);
    vec3 lit = ambient + light_color * max(dot(normalize(n), normalize(-light_dir)), 0.0);
    for (int i = 0; i < n_points; i++) {
        vec3 to = point_pos[i] - v_world;
        float d = length(to), fall = clamp(1.0 - d / point_range[i], 0.0, 1.0);
        lit += point_color[i] * fall * fall * (0.35 + 0.65 * max(dot(n, to / max(d, 0.01)), 0.0));
    }
    vec3 rgb = c * lit + shine * (light_color + ambient);
    float fog = clamp((far - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    fog = max(fog, dark * smoothstep(-0.3, -3.6, v_world.y));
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


FILL, EDGE, RING, ARROW, SPOT, SOFT, CROSS = range(7)


def mark_sheet():
    """What's drawn on the ground: a filled cell, its edge, a ring, an arrow, a spot, a soft dot, crossed lines."""
    n = 96
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    u, v = (x + 0.5) / n * 2 - 1, 1 - (y + 0.5) / n * 2
    d, box = np.hypot(u, v), np.maximum(np.abs(u), np.abs(v))
    soft = lambda a: np.clip(a * n / 3, 0, 1)  # noqa: E731
    edge = soft(0.96 - box) * soft(box - 0.86)
    arrow = soft(np.minimum(0.55 - np.abs(v - 0.1 + np.abs(u)) * 1.6, 0.75 - np.abs(u)))
    out = []
    for a in (np.maximum(edge, soft(0.90 - box) * (0.42 + 0.25 * box)), edge, soft(0.95 - d) * soft(d - 0.78), arrow,
              soft(0.34 - d), np.clip(1 - d, 0, 1) ** 1.3,
              np.maximum(soft(0.12 - np.abs(u - v)), soft(0.12 - np.abs(u + v))) * soft(0.6 - box)):
        im = np.full((n, n, 4), 255, np.uint8)
        im[..., 3] = (a * 255).astype(np.uint8)
        out.append(im)
    return procgen.SpriteSheet(out)


def fitted(asset, variant, seed, wide, high):
    """(Static, the scale that fits it into so much width and height)."""
    k = asset, variant, seed
    if k not in fitted.kept:
        fitted.kept[k] = procgen.Static(procgen.build(asset, variant, seed))
    s = fitted.kept[k]
    lo, hi = s.bounds
    return s, min(wide / max(hi[0] - lo[0], hi[2] - lo[2]), high / (hi[1] - lo[1]))


fitted.kept = {}


class Board:
    """The field as it's drawn. It keeps its own idea of the ground, the things on it, fires and ice: what has been
    shown so far, which trails what the rules already know by an arrow's flight or two."""

    shader = noise = None
    grid = 0.26                                                 # how plain the lines between cells are
    WALL = 1.7                                                  # how high walls stand
    OUT = 9                                                     # cells of country drawn beyond the field

    def __init__(self, field):
        self.field, self.look = field, LOOKS[field.theme]
        self.out = 0 if field.theme == "crypt" else self.OUT
        self.things = {c: dict(t) for c, t in field.things.items()}
        self.fire, self.ice = set(field.fire), set(field.ice)
        self.ground = [list(r) for r in field.ground]
        self.mesh = self.colours = None
        self.stale, self.flames, self.far = True, {}, []
        rng = random.Random(field.seed)
        o = self.out
        self.rise = {}
        for y in range(-o, field.d + o):                        # the country beyond: as the edge is, and rising
            for x in range(-o, field.w + o):
                c = x, y
                if not field.inside(c):
                    q = min(field.w - 1, max(0, x)), min(field.d - 1, max(0, y))
                    n = max(abs(x - q[0]), abs(y - q[1]))
                    wet = field.ground[q[1]][q[0]] in ("deep", "shallow", "bridge")
                    self.rise[c] = field.h(q) + (0 if wet else max(0, n - 3) // 2 + (rng.random() < 0.25))
        if Board.shader is None:
            Board.shader = scene.Shader(LAND_VS, LAND_FS)
            Board.noise = scene.Texture(noise_picture())

    def h(self, c):
        return self.field.h(c) if self.field.inside(c) else self.rise[c]

    def kind(self, c):
        """The ground at a cell as it's shown."""
        f = self.field
        if f.inside(c):
            return "ice" if c in self.ice else self.ground[c[1]][c[0]]
        q = f.ground[min(f.d - 1, max(0, c[1]))][min(f.w - 1, max(0, c[0]))]
        return "deep" if q in ("bridge", "shallow") else q

    def top(self, c):
        return self.h(c) * STEP - {"deep": 0.22, "shallow": 0.22, "ice": 0.12}.get(self.kind(c), 0.0)

    def drawn(self, c):
        """How high a cell is drawn: a wall is a block of it."""
        return self.top(c) + (self.WALL if self.things.get(c, {}).get("kind") == "wall" else 0.0)

    def at(self, c, feet=False):
        """The middle of a cell's top; feet: where somebody standing there has theirs."""
        f = self.field
        x, y, z = (c[0] - (f.w - 1) / 2) * CELL, self.top(c), (c[1] - (f.d - 1) / 2) * CELL
        if feet:
            y -= {"deep": 0.75, "shallow": 0.22}.get(self.kind(c), 0.0)
        return np.array([x, y, z], np.float32)

    def build(self):
        """The land as a mesh, and its colours as a picture with a dot to a cell."""
        f, o = self.field, self.out
        P, N, UV = [], [], []
        quad = lambda a, b, c, d, n, uv: (P.extend((a, b, c, a, c, d)), N.extend([n] * 6), UV.extend(  # noqa: E731
            (uv[0], uv[1], uv[2], uv[0], uv[2], uv[3])))
        k = CELL / 2
        rng = random.Random(f.seed + 1)
        art = np.zeros((f.d + 2 * o, f.w + 2 * o, 3), np.float32)
        for y in range(-o, f.d + o):
            for x in range(-o, f.w + o):
                c = x, y
                kind, t = self.kind(c), self.drawn(c)
                wall = t - self.top(c) > 1.0
                burnt = f.inside(c) and kind == "dirt" and self.field.ground[y][x] == "grass"
                art[y + o, x + o] = np.array(SOIL[kind]) * rng.uniform(0.92, 1.08) * (0.5 if burnt else 1.0)
                cx, cz = (x - (f.w - 1) / 2) * CELL, (y - (f.d - 1) / 2) * CELL
                sort = {"shallow": 1.0, "deep": 1.0, "ice": 2.0, "bridge": 4.0}.get(kind, 0.0)
                quad((cx - k, t, cz + k), (cx + k, t, cz + k), (cx + k, t, cz - k), (cx - k, t, cz - k), (0, 1, 0),
                     [(sort, 0)] * 4)
                for dx, dy in T.DIRS:
                    q = x + dx, y + dy
                    there = -o <= q[0] < f.w + o and -o <= q[1] < f.d + o
                    low = self.drawn(q) if there else -4.0
                    if low < t - 1e-4:
                        mx, mz = cx + dx * k, cz + dy * k       # the middle of that side, and along it
                        ax, az = dy * k, -dx * k
                        deep = t - low
                        quad((mx - ax, low, mz - az), (mx + ax, low, mz + az), (mx + ax, t, mz + az),
                             (mx - ax, t, mz - az), (dx, 0, dy),
                             [(5 if wall else 3, v) for v in (deep, deep, 0, 0)])
        for old in (self.mesh, self.colours):
            if old is not None:
                old.delete()
        self.mesh = scene.Mesh(P, N, UV)
        self.colours = scene.Texture(art[::-1], repeat=False, mipmaps=False)
        self.stale = False

    def make(self):
        """The things about, one step at a time, and what grows outside."""
        self.build()
        yield 0.2
        f, rng = self.field, random.Random(self.field.seed + 2)
        for t in self.things.values():
            if t["kind"] != "wall":
                self.thing(t)
        yield 0.6
        if self.out:                                            # by side, so that what's in your way can be left out
            for side in range(4):
                groups = {}
                for c in self.rise:
                    x, y = c
                    n = [y - f.d + 1, x - f.w + 1, -y, -x][side]
                    if n < 1 or n < max(y - f.d + 1, x - f.w + 1, -y, -x) or self.kind(c) == "deep":
                        continue
                    r = rng.random()
                    if n > 2 and r < 0.24:
                        asset, wide, high = rng.choice(self.look["tree"]), 3.4, rng.uniform(4.4, 7.0)
                    elif r < 0.10:
                        asset, wide, high = rng.choice(self.look["brush"] + self.look["rock_"]), 1.6, 1.1
                    else:
                        continue
                    s, k = fitted(*asset, rng.randrange(1, 3), wide, high)
                    at = self.at(c)
                    m = procgen.yaw_matrix(at[0], at[1] - 0.05, at[2], rng.uniform(0, 360), k)
                    groups.setdefault(id(s), (s, []))[1].append(m)
                self.far.append((T.DIRS[side], list(groups.values())))
                yield 0.6 + 0.1 * side
        yield 1.0

    def thing(self, t):
        """(Static, scale, turn) of something standing on the field."""
        kind, v = t["kind"], t["variant"]
        if kind in THINGS:
            wide, high = {"crate": (1.1, 1.1), "barrel": (0.85, 1.05), "chest": (1.0, 0.75), "cage": (1.5, 2.3),
                          "engine": (2.0, 2.4)}[kind]
            s, k = fitted(*THINGS[kind], 1, wide, high)
            return s, k, t["turn"] * 90 if kind not in ("cage", "engine") else 180
        pool = self.look["rock_" if kind == "rock" else kind]
        wide, high = {"tree": (2.5, 3.9), "rock": (1.45, 1.0), "crag": (1.4, 2.6), "brush": (1.5, 0.85)}[kind]
        s, k = fitted(*pool[v % len(pool)], 1 + v % 2, wide, high)
        return s, k, v * 61.0 if self.field.theme != "crypt" else t["turn"] * 90

    def draw(self, r, t, eye_way):
        if self.stale:
            self.build()
        f, o = self.field, self.out
        s, L = self.shader.use(), r.lights
        for name, v in (("view", r.camera.view_matrix()), ("projection", r.camera.projection_matrix(r.aspect)),
                        ("light_dir", L.sun_dir), ("light_color", L.sun), ("ambient", L.ambient),
                        ("eye", r.camera.position), ("fog_color", L.fog), ("fog_near", L.fog_near),
                        ("fog_far", L.fog_far), ("time", t), ("noise", 0), ("cells", 1), ("rock", self.look["rock"]),
                        ("size", ((f.w + 2 * o) * CELL, (f.d + 2 * o) * CELL)),
                        ("half_", (f.w * CELL / 2, f.d * CELL / 2)), ("dark", float(o == 0)), ("grid", self.grid),
                        ("rough", 0.35 if f.theme == "fell" else 1.0),
                        ("n_points", len(L.points))):
            s.set(name, v)
        for i, (pos, colour, reach) in enumerate(L.points):
            s.set(f"point_pos[{i}]", tuple(float(v) for v in pos))
            s.set(f"point_color[{i}]", tuple(float(v) for v in colour))
            s.set(f"point_range[{i}]", float(reach))
        self.noise.bind(0)
        self.colours.bind(1)
        self.mesh.draw()
        self.noise.bind(0)
        r.resume()
        for (dx, dz), groups in self.far:
            if dx * eye_way[0] + dz * eye_way[1] > -0.25:        # (not what's between you and the field)
                for s, ms in groups:
                    for m in ms:
                        s.draw(r, m)
        for c, q in self.things.items():
            if q["kind"] == "wall":                             # (part of the land)
                continue
            s, k, turn = self.thing(q)
            at = self.at(c)
            tint = (0.35, 0.3, 0.28, 1) if c in self.fire else (1.25, 0.62, 0.42, 1) if q["kind"] == "barrel" else (
                1, 1, 1, 1)
            s.draw(r, procgen.yaw_matrix(at[0], at[1] - 0.03, at[2], turn, k), tint)

    def close(self):
        for q in (self.mesh, self.colours):
            if q is not None:
                q.delete()


# --------------------------------------------------------------------------- the people

RIGS = {}


def looks_like(kind, variant=0):
    """Which model somebody is: (asset, variant, seed)."""
    if kind == "folk":
        return "characters/fantasy", FOLK[variant % len(FOLK)], 1 + variant % 3
    if kind in T.CLASSES:
        return "characters/fantasy", kind, 1 + variant
    return (*T.FOES[kind]["asset"], 1 + variant % 2)


def rig(key):
    if key not in RIGS:
        RIGS[key] = procgen.Rig(procgen.build(*key))
        RIGS[key].clips                                         # (made now, while something else is on the screen)
    return RIGS[key]


def heading(face):
    return (0.0, 90.0, 180.0, 270.0)[face]


class Figure:
    """Somebody as they're shown: where, which way, doing what, and what they look to have left."""

    def __init__(self, u, board):
        self.key, self.unit = looks_like(u.kind, u.variant), u
        lo, hi = rig(self.key).bounds
        flat = u.kind in ("wolf", "spider", "ooze", "drake")
        self.size = min(1.0, (2.3 if u.kind == "drake" else 1.75) / max(hi[0] - lo[0], hi[2] - lo[2]) if flat else 9.0,
                        2.5 / (hi[1] - lo[1]))
        self.size *= 1.12 if u.boss else 1.0
        self.tall = max(0.9, float(hi[1]) * self.size) if u.kind != "bat" else 1.5
        self.lower = 0.9 if u.kind == "bat" else 0.0
        self.at, self.yaw = board.at(u.at, feet="floats" not in u.traits), heading(u.face)
        self.hp, self.ward, self.gone = u.hp, u.ward, u.down or u.gone
        self.clip, self.t, self.once = "idle", random.random() * 3, False
        self.fade, self.flash = 0.0, 0.0
        self.status = dict(u.status)
        self.bubble = None                                      # a ward, while there is one

    def warded(self, dt):
        """The ward's bubble as it is now, or None."""
        if self.ward > 0 and not self.gone and self.bubble is None:
            self.bubble = shields.Shield.spell(100, duration=1e9, cooldown=0.0, idle=0.3,
                                               radii=(0.75, self.tall * 0.62, 0.75), centre=(0, self.tall * 0.5, 0))
            self.bubble.cast()
        if self.bubble is not None:
            if self.ward <= 0 or self.gone:
                self.bubble.drop()
            self.bubble.step(dt)
            if not self.bubble.up and not self.bubble.hits:
                self.bubble = None
        return self.bubble

    def play(self, clip, once=True):
        if once or self.clip != clip:
            self.clip, self.t, self.once = clip, 0.0, once

    def length(self):
        return rig(self.key).clip_length(self.clip)

    def step(self, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt * 4)
        if self.clip == "die":
            if self.t > self.length() + 0.5:
                self.fade += dt
                self.gone = self.fade > 0.8
        elif self.once and self.t > self.length():
            self.clip, self.t, self.once = "idle", 0.0, False

    def turn_to(self, spot, dt=None):
        dx, dz = spot[0] - self.at[0], spot[2] - self.at[2]
        if dx * dx + dz * dz < 1e-4:
            return
        want = math.degrees(math.atan2(dx, dz))
        d = (want - self.yaw + 180) % 360 - 180
        self.yaw += d if dt is None else max(-900 * dt, min(900 * dt, d))

    def draw(self, r, tint=(1, 1, 1, 1)):
        q = rig(self.key)
        k = 1 + self.flash * 1.6
        tint = tint[0] * k, tint[1] * k, tint[2] * k, 1
        sink = -1.4 * self.fade - self.lower
        q.draw(r, procgen.yaw_matrix(self.at[0], self.at[1] + sink, self.at[2], self.yaw, self.size), clip=self.clip,
               time=self.t, tint=tint)


# --------------------------------------------------------------------------- the game

class Game:
    def __init__(self):
        self.state = "title"                                    # title, loading, camp, fight, pause, result
        self.slot = saves.Slot("harrowfen_banner")
        self.band = self.b = self.board = self.loader = self.script = self.job = self.result = None
        self.opt = {"level": "normal", "music": True, "speak": True, "mortal": False, "quick": False, "auto_end": True}
        self.cam = scene.Camera(fov=38, near=0.5, far=300)
        self.t, self.quarter, self.yaw, self.far = 0.0, 0, 30.0, 21.0
        self.look, self.want = np.zeros(3), np.zeros(3)
        self.radio = talk.Radio(gap=9.0, priority=PRIORITY)
        self.barks, self.figures, self.boxes, self.fingers, self.pressed = {}, {}, [], {}, {}
        self.tune = self.air = self.tab = self.held = self.who = None
        self.me = self.skill = self.aim = self.go = self.hover = self.eyed = None
        self.danger = self.auto = self.ready = self.shaken = False
        self.kept, self.version, self.fade, self.words, self.shots = {}, 0, 0.0, [], []
        self.msg, self.msg_t, self.tip_n, self.dt, self.tried = "", 0.0, 0, 0.0, 0
        self.numbers, self.skies = H.DamageNumbers(rise=1.4), {}

    # -- coming and going

    def begin(self, band, fight=None):
        self.band = band
        self.barks.clear()
        if fight is not None:
            self.resume(fight)
        else:
            self.to_camp()

    def load(self, steps, then, title):
        self.quiet()
        self.loader, self.then, self.state = procgen.Loader(steps, title), then, "loading"

    def basics(self):
        """What every screen needs, once."""
        if self.ready:
            return
        self.marks, self.fx, self.bubbles = mark_sheet(), procgen.Effects(), None
        for name in ("sword_swing", "sword_hit", "flesh_hit", "bow_shot", "arrow_hit", "fireball", "spell_cast", "heal",
                     "magic_bolt", "footstep_grass", "death_cry", "ui_click", "ui_confirm", "ui_error",
                     "small_explosion"):
            procgen.sound(name)
        for e in ("impact", "sparks", "smoke", "fire", "explosion", "dust", "splash", "magic_trail", "slash"):
            procgen.effect(e)
        self.ready = True

    def to_camp(self):
        self.load(self.pitch(), self.home, "Pitching camp")

    CAMP = ["bbT.T..TbT", "T.b....b.T", "b........b", "T........T", "...,,,,...", "...,,,,...", "b..,,,,..b",
            "..........", "T........b", "b.b....b.T"]

    def pitch(self):
        yield 0.0, "Finding a dry spot"
        self.clear_up()
        self.basics()
        f = T.Field.parse(self.CAMP, None, "meadow")
        self.board = Board(f)
        self.board.grid = 0.0
        for part in self.board.make():
            yield 0.1 + 0.4 * part, "Finding a dry spot"
        self.fire_ = procgen.Static(procgen.build("forest/camp", "campfire", 1))
        self.tent = procgen.Static(procgen.build("forest/camp", "tent", 1))
        for n, h in enumerate(self.band.heroes):
            yield 0.5 + 0.45 * n / len(self.band.heroes), "Putting the kettle on"
            rig(looks_like(h["cls"], h["look"]))
        if "camp" not in self.skies:
            self.skies["camp"] = procgen.Sky("dusk", 3)
        yield 1.0, "Ready"

    def home(self):
        self.state, self.fade, self.b, self.job = "camp", 1.0, None, None
        self.jobs, self.new = self.band.offers(), self.band.strangers()
        self.who = self.who if any(h["name"] == self.who for h in self.band.heroes) else self.band.heroes[0]["name"]
        self.look, self.want = np.array([0.0, 0.6, 0.0]), np.array([0.0, 0.6, 0.0])
        self.fx.live.clear()
        self.fx.spawn("fire", (0.0, 0.25, 0.0), 1.3, hold=1e9, anchor=0.05)
        self.fx.spawn("smoke", (0.0, 1.6, 0.0), 1.2, hold=1e9, color=(0.8, 0.8, 0.8, 0.25))
        if self.opt["music"]:
            self.tune = procgen.Music("tavern", 9, volume=0.12)
        self.air = procgen.play("amb_fire", 0.35, loop=True)
        self.save()

    def save(self, fight=False):
        w = self.band
        d = {"band": w.to_dict(), "opt": dict(self.opt)}
        if fight and self.b is not None and not self.b.over:
            d["fight"] = self.b.to_dict()
        where = f"stage {w.stage + 1} of {T.STAGES}" if w.stage < T.STAGES else f"{w.wins} battles won"
        self.slot.write(d, f"{where}, {len(w.heroes)} in the band" + (", mid-battle" if "fight" in d else ""))

    def quiet(self):
        for name in ("tune", "air"):
            v = getattr(self, name)
            if v is not None:
                v.stop()
            setattr(self, name, None)
        self.radio.stop()
        rumble.stop()

    def clear_up(self):
        """Lets go of the last field, and of everybody who isn't in the band."""
        if self.board is not None:
            for fx in self.board.flames.values():
                self.fx.stop(fx)
            self.board.close()
            self.board = None
        self.figures.clear()
        ours = {looks_like(h["cls"], h["look"]) for h in self.band.heroes}
        for k in [k for k in RIGS if k not in ours]:
            for m in RIGS.pop(k).parts.values():
                m.delete()

    def set_out(self, job):
        self.job = job
        self.load(self.march(job), self.begin_fight, f"{job['title']}, {job['place']}")

    def resume(self, d):
        self.job = d["mission"]
        self.load(self.march(self.job, d), self.begin_fight, f"{self.job['title']}, {self.job['place']}")

    def march(self, job, saved=None):
        yield 0.0, "On the road"
        self.clear_up()
        self.basics()
        self.fx.live.clear()
        b = T.Battle.from_dict(saved) if saved else self.band.battle(job, self.opt["level"])
        self.board = Board(b.field)
        for part in self.board.make():
            yield 0.05 + 0.45 * part, "The lie of the land"
        keys = [looks_like(u.kind, u.variant) for u in b.units]
        if b.waves:
            keys += [looks_like(name, v) for name in sorted(set(T.GANGS[job["gang"]])) for v in (0,)]
        if job["kind"] == "rescue":
            keys += [looks_like("folk", t["variant"]) for t in b.field.things.values() if t["kind"] == "cage"]
        for n, k in enumerate(keys):
            yield 0.5 + 0.4 * n / len(keys), "Counting heads"
            rig(k)
        yield 0.92, "Looking at the sky"
        name = self.board.look["sky"]
        if name not in self.skies:
            self.skies[name] = procgen.Sky(name, 5)
        self.snow = procgen.Weather("snow", box=(34.0, 14.0, 34.0), limit=500) if job["theme"] == "fell" else None
        self.b = b
        yield 1.0, "Ready"

    def begin_fight(self):
        b = self.b
        self.state, self.fade, self.auto, self.danger = "fight", 1.0, False, False
        self.figures = {u.id: Figure(u, self.board) for u in b.units if u.here}
        for c in b.field.fire:
            self.flame(c)
        self.numbers = H.DamageNumbers(rise=1.4)
        self.words, self.shots, self.script, self.bubbles = [], [], None, procgen.Shields()
        self.quarter, self.far, self.caught = 0, 21.0, 0
        self.let_go()
        self.look = np.array(self.board.at(b.heroes()[0].at), float)
        self.want = self.look.copy()
        if self.opt["music"]:
            self.tune = procgen.AdaptiveMusic("battle", 33, volume=0.2, intensity=0.15)
        air = self.board.look["sound"]
        self.air = procgen.play(air, 0.25, loop=True)
        self.say(self.job["about"], 6.0)
        first = b.heroes()[0]
        self.speak(first, "go")
        if b.side == 0:
            self.pick(first, pan=False)

    def say(self, text, seconds=3.0):
        self.msg, self.msg_t = text, seconds

    def speak(self, u, event, answer=False):
        if not self.opt["speak"] or u is None or u.side != 0:
            return
        if u.id not in self.barks:
            kind = "woman" if u.variant % 2 else "man"
            self.barks[u.id] = voices.Barks(voices.voice(kind, u.variant), voices.Language(14, style="soft"), SAYS,
                                            moods=MOODS, seed=u.variant)
        self.radio.say(self.barks[u.id], event, u.title, answer=answer)

    def sound(self, name, at, volume=0.5, pitch=1.0):
        procgen.play(name, volume, pitch * random.uniform(0.94, 1.06), at=at, camera=self.cam, reach=90.0)

    # -- showing what happened, one thing after another

    @property
    def busy(self):
        return self.script is not None

    def show(self):
        """Starts on whatever the rules have to tell."""
        if self.script is None:
            self.script = self.tell(self.b.pop_events())
            self.kept.clear()
            self.run_script()

    def run_script(self):
        try:
            next(self.script)
        except StopIteration:
            self.script = None

    def wait(self, seconds):
        while seconds > 0:
            yield
            seconds -= self.dt * self.pace

    @property
    def pace(self):
        """How fast things are shown: quicker when somebody holds a finger down on it."""
        return (1.7 if self.opt["quick"] else 1.15) * (2.5 if self.fingers else 1.0)

    def tell(self, events):
        for n, e in enumerate(events):
            after = events[n + 1][0] if n + 1 < len(events) else None
            yield from getattr(self, "on_" + e[0])(*e[1:], after=after) or ()

    def fig(self, u):
        if u.id not in self.figures:
            self.figures[u.id] = Figure(u, self.board)
        return self.figures[u.id]

    def see(self, spot, always=False):
        """Brings the camera round to something."""
        spot = np.asarray(spot, float)
        if always or np.hypot(*(spot - self.want)[[0, 2]]) > self.far * 0.22:
            self.want = spot.copy()

    def on_round(self, n, side, after=None):
        b = self.b
        if side == 0 and not b.over:
            left = f", {b.limit - n + 1} to hold" if b.limit else ""
            self.say(f"Round {n}{left}" if n > 1 else self.msg, 1.6 if n > 1 else self.msg_t)
            if n > 1:
                procgen.play("ui_confirm", 0.25, 0.8)
        for u in b.units:                                       # (what wore off, wore off)
            if u.id in self.figures:
                self.figures[u.id].status = dict(u.status)
        yield from self.wait(0.3 if n > 1 or side else 0.0)

    def on_walk(self, u, way, after=None):
        q = self.fig(u)
        floats = "floats" in u.traits
        self.see(self.board.at(way[-1]))
        q.play("run" if len(way) > 3 else "walk", False)
        q.once = False
        speed = 5.2 if len(way) > 3 else 3.6
        steps = 0.0
        for a, b in zip(way, way[1:]):
            p0, p1 = self.board.at(a, not floats), self.board.at(b, not floats)
            t, hop = 0.0, abs(float(p1[1] - p0[1]))
            while t < 1.0:
                yield
                t = min(1.0, t + self.dt * self.pace * speed / CELL)
                q.at = p0 + (p1 - p0) * t
                if hop > 0.2 and not floats:                    # up a step, or down one, in a hop
                    k = min(1.0, t * 1.7) if p1[1] > p0[1] else max(0.0, t * 1.7 - 0.7)
                    q.at[1] = p0[1] + (p1[1] - p0[1]) * k + 0.25 * math.sin(math.pi * t)
                q.turn_to(p1 + (p1 - p0), self.dt * self.pace)
                steps += self.dt * self.pace
                if steps > 0.3:
                    steps = 0.0
                    kind = self.board.kind(b)
                    wet = kind in ("shallow", "deep")
                    self.sound({"stone": "footstep_stone", "ice": "footstep_stone", "bridge": "footstep_wood",
                                "sand": "footstep_gravel", "snow": "footstep_gravel", "shallow": "footstep_water",
                                "deep": "footstep_water"}.get(kind, "footstep_grass"), q.at, 0.25)
                    if wet:
                        self.fx.spawn("splash", q.at + np.array([0, 0.3, 0]), 0.6, anchor=0.2)
        q.yaw = heading(u.face) if after is None else q.yaw
        q.play("idle", False)

    def on_back(self, u, c, after=None):
        q = self.fig(u)
        q.at, q.yaw = self.board.at(c, True), heading(u.face)
        self.kept.clear()

    def on_act(self, u, skill, c, watching, after=None):
        s, q = T.SKILLS[skill], self.fig(u)
        there = self.board.at(c)
        self.see((q.at + there) / 2 if u.side == 0 else there)
        q.turn_to(there)
        if u.side == 1 or watching:
            self.words.append([q.at + np.array([0, q.tall + 0.75, 0]), s["title"] + ("!" if watching else ""),
                               (255, 222, 150), 0.0])
            yield from self.wait(0.35)
        magic = s["kind"] in ("spell", "aid") and s["shape"] != "self"
        clips = rig(q.key).clips
        q.play("cast" if magic and "cast" in clips else "attack")
        mid = q.at + np.array([0, q.tall * 0.65, 0])
        if s["kind"] == "blow":
            self.sound("sword_swing" if q.key[0] == "characters/fantasy" else "growl", q.at, 0.4,
                       0.8 if "heavy" in u.traits else 1.1)
            yield from self.wait(min(0.42, q.length() * 0.5))
            if s["shape"] != "one":
                self.fx.spawn("slash", (mid + there) / 2 + np.array([0, 0.3, 0]), 2.4)
            return
        if s["shape"] == "self" or s["power"] <= 0:
            self.sound("spell_cast" if magic else "ui_confirm", q.at, 0.35)
            self.fx.spawn("magic_trail", mid, 1.6, color=(1, 0.95, 0.6, 0.9))
            yield from self.wait(0.35)
            return
        yield from self.wait(min(0.45, q.length() * 0.5))
        kind = s["element"] or ("knife" if s["kind"] == "shot" else "magic")
        self.sound({"fire": "fireball", "shock": "magic_bolt", "cold": "spell_cast", "holy": "spell_cast"}.get(
            kind, "bow_shot" if s["kind"] == "shot" else "spell_cast"), q.at, 0.45)
        far = float(np.linalg.norm(there - q.at))
        if s["shape"] == "line":                                # a breath, or a gust: a cloud down the line
            for k, x in enumerate(self.b.cells(u, skill, c)):
                self.fx.spawn("fire" if kind == "fire" else "dust", self.board.at(x) + np.array([0, 0.6, 0]), 1.8,
                              hold=0.4)
                yield from self.wait(0.07)
            return
        shot = [mid, there + np.array([0, 0.9, 0]), 0.0, far / (17.0 if s["kind"] == "shot" else 13.0) + 0.08,
                (0.35 if s["lobs"] else 0.10) * far if s.get("lobs") else 0.05 * far, kind]
        self.shots.append(shot)
        yield from self.wait(shot[3])
        if shot in self.shots:
            self.shots.remove(shot)
        if s["shape"] == "burst":
            self.fx.spawn("dust", there + np.array([0, 0.5, 0]), 3.0,
                          color=(0.75, 0.9, 1.0, 0.9) if kind == "cold" else (1, 1, 1, 0.8))

    def on_answer(self, by, u, after=None):
        q = self.fig(by)
        yield from self.wait(0.35)
        q.turn_to(self.fig(u).at)
        q.play("attack")
        self.sound("sword_swing", q.at, 0.35, 1.2)
        yield from self.wait(min(0.4, q.length() * 0.5))

    def on_hurt(self, u, harm, hp, notes, soaked, after=None):
        q = self.fig(u)
        was, q.hp, q.ward = q.hp, hp, max(0, q.ward - soaked)
        q.flash = 1.0
        at = q.at + np.array([0, q.tall * 0.6, 0])
        if soaked:
            self.numbers.add(tuple(q.at + np.array([0, q.tall + 0.2, 0])), soaked, "shield")
            self.sound("ward_hit" if q.ward else "ward_break", q.at, 0.5)
            if q.bubble is not None:
                q.bubble.hit((0.0, 0.3, 0.95), 0.9)
        if harm > 0:
            burnt = {"fire", "burning", "blast"} & set(notes)
            kind = "burn" if burnt else "poison" if "poison" in notes else "crit" if "behind" in notes else "damage"
            self.numbers.add(tuple(q.at + np.array([0, q.tall + 0.35, 0])), harm, kind)
            if hp > 0:
                q.play("hit")
            self.fx.spawn("splash" if "drenched" in notes else "impact", at, 1.0)
            self.sound("splash" if "drenched" in notes else "hiss" if burnt else "flesh_hit" if "dead" not in
                       u.traits else "blunt_hit", q.at, 0.5)
            if u.side == 0:
                rumble.play("hurt") if ctl.pads.active else None
                self.speak(u, "low" if hp and hp < u.full * 0.3 <= was else "hurt")
        why = next((WHY[n] for n in notes if n in ("behind", "falls", "drenched", "stopped", "weak")), None)
        if why:
            self.words.append([q.at + np.array([0, q.tall + 0.95, 0]), why, (255, 214, 150), 0.0])
        if u.side == 1 and "behind" in notes:
            BADGES.add("back")
        if u.side == 1 and {"falls", "drenched"} & set(notes):
            BADGES.add("push")
        if u.side == 1 and {"fire", "blast"} & set(notes):
            self.caught += 1
            if self.caught >= 3:
                BADGES.unlock("fire")
        if after not in ("hurt", "down", "burst", "broken"):
            self.caught = 0
            yield from self.wait(0.4)
        else:
            yield from self.wait(0.05)

    def on_down(self, u, by, after=None):
        q = self.fig(u)
        q.play("die")
        self.sound("death_cry", q.at, 0.4, 1.0 if "heavy" not in u.traits else 0.6)
        if u.side == 0:
            self.speak(next((h for h in self.b.heroes() if h.kind != "folk"), None), "fell")
            self.say(f"{u.title} is down!", 2.5)
        elif by is not None:
            self.speak(by, "kill")
        yield from self.wait(0.45)

    def on_push(self, u, way, notes, after=None):
        q = self.fig(u)
        p = [self.board.at(c, "floats" not in u.traits) for c in way]
        for a, b in zip(p, p[1:]):
            t = 0.0
            while t < 1.0:
                yield
                t = min(1.0, t + self.dt * self.pace * 7.0)
                q.at = a + (b - a) * t
                if b[1] < a[1] - 0.2:
                    q.at[1] = a[1] + (b[1] - a[1]) * t * t
        self.fx.spawn("dust", q.at + np.array([0, 0.3, 0]), 1.5)
        if "stopped" in notes:
            self.shaken = 0.25
            self.sound("blunt_hit", q.at, 0.5, 0.8)

    def on_jump(self, u, was, c, after=None):
        q = self.fig(u)
        a, b = self.board.at(was, True), self.board.at(c, True)
        t = 0.0
        while t < 1.0:
            yield
            t = min(1.0, t + self.dt * self.pace * 1.9)
            q.at = a + (b - a) * t
            q.at[1] += 2.2 * math.sin(math.pi * t)
        self.shaken = 0.4
        self.fx.spawn("dust", q.at + np.array([0, 0.3, 0]), 3.0)
        self.sound("blunt_hit", q.at, 0.6, 0.6)

    def on_blink(self, u, was, c, after=None):
        q = self.fig(u)
        for spot in (q.at, self.board.at(c, True)):
            self.fx.spawn("magic_trail", spot + np.array([0, 0.9, 0]), 2.4, color=(0.7, 0.6, 1.0, 1.0))
        q.at = self.board.at(c, True)
        yield from self.wait(0.25)

    def on_heal(self, u, n, hp, after=None):
        q = self.fig(u)
        q.hp = hp
        if n > 0:
            self.numbers.add(tuple(q.at + np.array([0, q.tall + 0.35, 0])), n, "heal")
        self.fx.spawn("magic_trail", q.at + np.array([0, 0.8, 0]), 2.0, color=(0.6, 1.0, 0.6, 1.0))
        self.sound("heal", q.at, 0.4)
        self.speak(u, "heal")
        yield from self.wait(0.3)

    def on_ward(self, u, n, after=None):
        q = self.fig(u)
        q.ward = n
        self.sound("ward_cast", q.at, 0.45)
        yield from self.wait(0.3)

    def on_status(self, u, name, after=None):
        q = self.fig(u)
        q.status = dict(u.status)
        words = {"roused": "Up again!", "doused": "Put out"}.get(name) or T.STATUS.get(name, name)
        bad = name in T.BAD
        self.words.append([q.at + np.array([0, q.tall + 0.7, 0]), words, (255, 170, 120) if bad else (190, 230, 255),
                           0.0])
        yield from self.wait(0.12)

    def flame(self, c):
        if c not in self.board.flames:
            at = self.board.at(c)
            size = 1.9 if c in self.board.things else 1.2
            self.board.flames[c] = self.fx.spawn("fire", at, size, hold=1e9, anchor=0.05,
                                                 speed=random.uniform(0.8, 1.2))

    def on_fire(self, c, after=None):
        self.board.fire.add(c)
        self.flame(c)
        self.sound("hiss", self.board.at(c), 0.25, 0.7)
        yield from self.wait(0.06)

    def on_quench(self, cells, after=None):
        for c in cells:
            self.board.fire.discard(c)
            fx = self.board.flames.pop(c, None)
            if fx is not None:
                self.fx.stop(fx)
                self.fx.spawn("smoke", self.board.at(c) + np.array([0, 0.5, 0]), 1.2, rise=0.5, color=(1, 1, 1, 0.5))
            self.board.ground[c[1]][c[0]] = self.b.field.ground[c[1]][c[0]]
        self.board.stale = True

    def on_ice(self, cells, after=None):
        self.board.ice.update(cells)
        self.board.stale = True
        self.level_feet()
        yield from self.wait(0.15)

    def on_thaw(self, cells, after=None):
        self.board.ice.difference_update(cells)
        self.board.stale = True
        self.level_feet()

    def level_feet(self):
        for q in self.figures.values():
            if not q.gone and q.unit.here:
                q.at = self.board.at(q.unit.at, "floats" not in q.unit.traits)

    def on_dent(self, c, harm, hp, after=None):
        at = self.board.at(c)
        self.board.things[c]["hp"] = hp
        self.numbers.add((at[0], at[1] + 1.6, at[2]), harm, "damage")
        self.fx.spawn("debris", at + np.array([0, 0.8, 0]), 1.4)
        self.sound("blunt_hit", at, 0.5)
        yield from self.wait(0.25)

    def on_broken(self, c, kind, after=None):
        self.board.things.pop(c, None)
        at = self.board.at(c) + np.array([0, 0.7, 0])
        self.fx.spawn("debris", at, 2.2)
        self.fx.spawn("dust", at, 2.0)
        self.sound("chop", at, 0.6, 0.8)
        yield from self.wait(0.05 if after == "burst" else 0.3)

    def on_burst(self, c, after=None):
        at = self.board.at(c)
        self.fx.spawn("explosion", at + np.array([0, 1.0, 0]), 4.6)
        self.sound("small_explosion", at, 0.8)
        self.shaken = 0.6
        yield from self.wait(0.25)

    def on_ashes(self, c, kind, after=None):
        self.board.things.pop(c, None)
        self.board.ground[c[1]][c[0]] = "dirt" if self.board.ground[c[1]][c[0]] == "grass" else \
            self.board.ground[c[1]][c[0]]
        self.board.stale = True

    def on_freed(self, u, c, after=None):
        self.board.things.pop(c, None)
        self.fig(u)
        self.sound("chest_open", self.board.at(c), 0.6)
        self.speak(self.me, "freed")
        self.say("Now get them back to where you came in: the green cells.", 4.0)
        yield from self.wait(0.4)

    def on_chest(self, c, gold, after=None):
        self.board.things.pop(c, None)
        at = self.board.at(c)
        self.words.append([at + np.array([0, 1.3, 0]), f"+{gold} gold", (255, 220, 110), -0.6])
        self.sound("chest_open", at, 0.6)
        self.sound("coin", at, 0.6)
        yield from self.wait(0.5)

    def on_spotted(self, u, after=None):
        q = self.fig(u)
        self.words.append([q.at + np.array([0, q.tall + 0.6, 0]), "!", (255, 120, 80), 0.0])
        yield from self.wait(0.05 if after == "spotted" else 0.25)

    def on_wave(self, units, after=None):
        if not units:
            return
        for u in units:
            q = self.fig(u)
            self.fx.spawn("dust", q.at + np.array([0, 0.6, 0]), 2.0)
        self.see(self.board.at(units[0].at), True)
        self.say("More of them!", 2.0)
        self.speak(next(iter(self.b.heroes()), None), "more")
        yield from self.wait(0.9)

    def on_away(self, u, after=None):
        q = self.fig(u)
        self.words.append([q.at + np.array([0, q.tall + 0.6, 0]), "Safe!", (150, 240, 150), 0.0])
        self.sound("quest_complete", q.at, 0.5)
        yield from self.wait(0.5)
        q.gone = True

    def on_over(self, won, reason, after=None):
        yield from self.wait(0.6)
        self.say(reason, 3.0)
        self.speak(next(iter(self.b.heroes()), None), "won" if won else "lost")
        yield from self.wait(1.8)
        self.settle()

    def settle(self):
        b, w = self.b, self.band
        if b.won:
            BADGES.unlock("first")
            BADGES.collect("kinds", b.kind)
            if b.saved:
                BADGES.add("folk", b.saved)
            ours = [u for u in b.units if u.hero]
            if all(u.hp == u.full for u in ours):
                BADGES.unlock("whole")
            if len(ours) > 2 and sum(not u.down for u in ours) == 1:
                BADGES.unlock("wire")
            if b.kind == "hunt" and b.level == "hard":
                BADGES.unlock("hard")
        w.mortal = self.opt["mortal"]
        self.result = w.settle(b)
        if self.result["crowned"]:
            BADGES.unlock("crown")
        if any(h["level"] >= 8 for h in w.heroes):
            BADGES.unlock("master")
        self.state = "result"
        if b.won:
            procgen.play("quest_complete", 0.5)
        self.save()

    # -- choosing

    def let_go(self):
        self.me = self.skill = self.aim = self.go = self.eyed = None

    def drop(self):
        """The right button, or B: one step back."""
        if self.skill is not None or self.go is not None:
            self.skill = self.aim = self.go = None
        elif self.eyed is not None:
            self.eyed = None
        else:
            self.me = None

    def pick(self, u, pan=True):
        self.skill = self.aim = self.go = self.eyed = None
        self.me = u
        if pan:
            self.see(self.board.at(u.at))
        procgen.play("ui_click", 0.25)

    def next_one(self):
        ours = self.b.heroes()
        if not ours:
            return
        k = ours.index(self.me) + 1 if self.me in ours else 0
        for u in ours[k:] + ours[:k]:
            if not u.done:
                self.pick(u)
                return

    def kept_(self, key, make):
        """Something about the battle, worked out once until something changes."""
        if key not in self.kept:
            self.kept[key] = make()
        return self.kept[key]

    def reach(self, u):
        return self.kept_(("reach", u.id), lambda: self.b.reach(u) if not u.moved and not u.acted else {})

    def targets(self, u, skill):
        return self.kept_(("targets", u.id, skill), lambda: self.b.targets(u, skill))

    def preview(self):
        """What the thing that's lined up would do: (its Effects, or [])."""
        if self.me is None or self.skill is None or self.aim is None:
            return []
        at = self.go
        return self.kept_(("preview", self.me.id, self.skill, self.aim, at),
                          lambda: self.b.preview(self.me, self.skill, self.aim, at))

    def choose(self, skill):
        """A skill's button."""
        u = self.me
        if u is None or u.done:
            return
        if self.skill == skill:                                 # again: yes, that
            if self.aim is not None and T.SKILLS[skill]["shape"] in ("self", "round"):
                self.act()
            else:
                self.skill = self.aim = self.go = None
            return
        why = self.b.ready(u, skill)
        if why:
            procgen.play("ui_error", 0.3)
            self.say({"walk first": "That's for after a walk."}.get(why, f"{T.SKILLS[skill]['title']} is {why}."), 1.5)
            return
        self.skill, self.aim, self.go = skill, None, None
        spots = self.targets(u, skill)
        if T.SKILLS[skill]["shape"] in ("self", "round"):
            self.aim = u.at if spots else None
        elif len(spots) == 1:
            self.aim = spots[0]
        if not spots:
            self.say("Nobody to use it on from here.", 1.5)
        procgen.play("ui_click", 0.3)

    def approach(self, foe):
        """Lines up the best plain attack on a foe, walking up to it if need be. Whether there is one."""
        u, b = self.me, self.b
        spots = [u.at] if u.moved else sorted(self.reach(u), key=lambda c: self.reach(u)[c])
        plain = [k for k in u.skills if T.SKILLS[k]["power"] > 0 and T.SKILLS[k]["shape"] == "one"
                 and T.SKILLS[k]["on"] == "foe" and not b.ready(u, k)]
        plain.sort(key=lambda k: (T.SKILLS[k]["cool"], -T.SKILLS[k]["hi"]))
        best = None
        for k in plain:
            far = T.SKILLS[k]["hi"] + 2
            for n, c in enumerate(spots):
                if T.apart(c, foe.at) > far or foe.at not in b.targets(u, k, c) or c in b.field.fire:
                    continue
                hits = b.preview(u, k, foe.at, c)
                v = sum(e.harm * (1 if e.unit is foe else -1.2 if e.unit is not None and e.unit.side == 0 else 0)
                        for e in hits) - n * 0.02 + (T.apart(c, foe.at) - 1) * (0.5 if far > 3 else 0)
                if best is None or v > best[0]:
                    best = v, k, c
            if best is not None:
                break
        if best is None:
            return False
        self.skill, self.aim = best[1], foe.at
        self.go = best[2] if best[2] != u.at else None
        (x, y), behind = hud.project(self.cam, self.frame, self.board.at(foe.at))
        if behind or not (0.12 < x / self.frame.width < 0.88 and 0.15 < y / self.frame.height < 0.68):
            self.see((self.board.at(foe.at) + self.board.at(best[2])) / 2, True)
        return True

    def act(self):
        """Does what's lined up."""
        u, b = self.me, self.b
        if u is None or self.busy or b.side != 0 or self.skill is None or self.aim is None:
            return
        skill, aim, go = self.skill, self.aim, self.go
        self.skill = self.aim = self.go = None
        self.tried = max(self.tried, 2)
        if go is not None and not (b.move(u, go) and u.at == go and u.here):
            self.show()                                         # (somebody was watching)
            return
        if b.use(u, skill, aim) and T.SKILLS[skill]["power"] > 0:
            self.speak(u, "hit")
        self.show()

    def tap(self, c, u):
        """A tap or a click on a cell, or on somebody."""
        b, me = self.b, self.me
        sure = not ctl.touch                                    # with a pointer you've seen what it does already
        if me is not None and self.skill is not None and not me.done:
            if self.go is not None:
                if u is not None and u.at == self.aim:
                    return self.act()
                self.skill = self.aim = self.go = None
            else:
                if c in self.targets(me, self.skill):
                    if sure or self.aim == c:
                        self.aim = c
                        return self.act()
                    self.aim = c
                    procgen.play("ui_click", 0.25)
                    return None
                self.skill = self.aim = None
        if u is not None and u.side == 0:
            if u is not me:
                self.pick(u, False)
                self.speak(u, "me", True)
            return None
        if u is not None:
            self.eyed = u
            if me is not None and not me.done and self.approach(u):
                procgen.play("ui_click", 0.25)
            return None
        self.eyed = None
        if me is not None and not me.moved and c is not None and c != me.at and c in self.reach(me):
            if b.move(me, c):
                self.tried = max(self.tried, 1)
                self.show()
            return None
        if c is not None and c in b.field.things and me is not None and "open" in b.skills(me) and \
                c in self.targets(me, "open"):
            self.skill, self.aim = "open", c
            return self.act()
        return None

    def undo(self):
        if self.me is not None and self.b.undo(self.me):
            self.skill = self.aim = self.go = None
            procgen.play("ui_click", 0.3, 0.8)
            self.show()

    def rest(self):
        if self.me is not None and not self.me.done:
            self.face_up(self.me)
            self.b.wait(self.me)
            self.kept.clear()
            self.after()

    def face_up(self, u):
        """Turns somebody to the nearest of the others: nobody waits with their back to them."""
        foes = self.b.foes(0)
        if foes and not u.acted:
            near = min(foes, key=lambda q: T.apart(q.at, u.at))
            self.b.turn(u, T.turned(u.at, near.at))
            self.fig(u).yaw = heading(u.face)

    def end_turn(self):
        if self.busy or self.b.side != 0 or self.b.over:
            return
        for u in self.b.heroes():
            self.face_up(u)
        self.let_go()
        self.b.end_turn()
        self.show()

    def after(self):
        """What comes next, when everything's been shown and it's your turn."""
        b = self.b
        if b.over or b.side != 0:
            return
        if all(u.done for u in b.heroes()):
            if self.opt["auto_end"] or self.auto:
                self.end_turn()
        elif self.me is None or self.me.done:
            self.next_one()

    def do(self, what):
        """A button on the screen."""
        kind, arg = what if isinstance(what, tuple) else (what, None)
        {"skill": self.choose, "hero": self.pick, "turn": self.swing}.get(kind, lambda a: {
            "act": self.act, "undo": self.undo, "wait": self.rest, "end": self.end_turn, "menu": self.menu,
            "danger": self.toggle, "stop": self.stop_auto}[kind]())(arg)

    def swing(self, way):
        self.quarter += way

    def toggle(self):
        self.danger = not self.danger

    def stop_auto(self):
        self.auto = False

    def menu(self):
        self.state = "pause"

    # -- fingers and the pointer

    def finger_down(self, f):
        if self.state != "fight":
            return
        self.fingers[f.id] = f
        self.pressed[f.id] = self.box_at(f.x, f.y)           # the button it came down on

    def box_at(self, x, y):
        return next((w for (x0, y0, x1, y1), w in reversed(self.boxes) if x0 <= x <= x1 and y0 <= y <= y1), None)

    def finger_move(self, f):
        if self.state != "fight" or f.id not in self.fingers or self.pressed.get(f.id) is not None:
            return
        if len(self.fingers) == 2:                              # a pinch
            a, b = self.fingers.values()
            now = math.hypot(a.x - b.x, a.y - b.y)
            was = math.hypot(a._px - b._px, a._py - b._py) if f is a else math.hypot(a.x - b._px, a.y - b._py)
            if now > 1 and was > 1:
                self.zoom(was / now)
        elif math.hypot(f.dx, f.dy) > 10 * pad.scale:
            self.pan(f._px - f.x, f._py - f.y, self.far * 0.0019 / max(0.5, self.frame.height / 720))

    def finger_up(self, f):
        box, known = self.pressed.pop(f.id, None), self.fingers.pop(f.id, None)
        if known is None or self.state != "fight":
            return
        moved = math.hypot(f.dx, f.dy) > 10 * pad.scale
        if box is not None:
            always = box in ("menu", "danger", "stop") or box[0] == "turn"
            if self.box_at(f.x, f.y) == box and (always or not self.busy):
                self.do(box)
        elif not moved and not self.fingers and not self.busy and self.b.side == 0 and not self.auto:
            self.tap(*self.under(f.x, f.y))

    def pan(self, dx, dy, k):
        a = math.radians(self.yaw)
        right, on = (-math.cos(a), math.sin(a)), (math.sin(a), math.cos(a))
        self.want[0] += (dx * right[0] - dy * on[0]) * k
        self.want[2] += (dx * right[1] - dy * on[1]) * k
        f = self.b.field
        for i, n in ((0, f.w), (2, f.d)):
            self.want[i] = max(-n * CELL / 2, min(n * CELL / 2, self.want[i]))
        self.look = self.want.copy()

    def zoom(self, k):
        self.far = max(11.0, min(34.0, self.far * k))

    def under(self, x, y):
        """(cell, unit) under a point on the screen: somebody if you touch them, else the ground."""
        o, d = procgen.screen_ray(self.cam, self.frame, x, y)
        o, d = np.asarray(o, float), np.asarray(d, float)
        f, best = self.b.field, (1e9, None, None)
        k = CELL / 2
        tops = self.kept_("tops", lambda: np.array([
            self.board.at(c) + (0, self.board.drawn(c) - self.board.top(c), 0)
            for c in ((n % f.w, n // f.w) for n in range(f.w * f.d))]))
        lo, hi = tops - (k, 0, k), tops + (k, 0, k)
        lo[:, 1] = -4.0
        inv = 1.0 / np.where(np.abs(d) < 1e-9, 1e-9, d)
        a, b = (lo - o) * inv, (hi - o) * inv
        near, far = np.minimum(a, b).max(1), np.maximum(a, b).min(1)
        near = np.where(far >= np.maximum(near, 0), near, 1e9)
        n = int(near.argmin())
        if near[n] < 1e8:
            best = near[n], (n % f.w, n // f.w), None
        for u in self.b.units:
            if u.here:
                q = self.fig(u)
                t = procgen.ray_box(o, d, q.at - (0.45, 0, 0.45), q.at + (0.45, q.tall, 0.45))
                if t is not None and t < best[0] + 0.3:
                    best = t, u.at, u
        c = best[1]
        return c, best[2] or (self.b.who(c) if c is not None else None)

    def pointer(self):
        """Where the mouse or the gamepad's pointer is, if there's one."""
        if ctl.pads.active and ctl.pads.pointer is not None:
            return ctl.pads.pointer
        return ctl.pointer if ctl.mouse else None

    def play(self, f, dt):
        """A frame of a battle."""
        b = self.b
        self.dt = dt
        keys = {"q": lambda: self.swing(-1), "e": lambda: self.swing(1), "t": self.toggle}
        for k, func in keys.items():
            if k in tapped:
                func()
        sx, sy = ctl.axis(("a", "left"), ("d", "right")), ctl.axis(("s", "down"), ("w", "up"))
        if sx or sy:
            self.pan(sx, -sy, dt * self.far * 0.8)
        if ctl.wheel:
            self.zoom(0.88 ** ctl.wheel)
        if self.script is not None:
            self.run_script()
            if self.script is None:
                self.idle()
        else:
            self.idle()
        self.hover = None
        if self.busy or b.side != 0 or b.over or self.state != "fight" or self.auto:
            return
        if tapped & {"tab"}:
            self.next_one()
        if tapped & {"space", "return"}:
            self.act()
        if tapped & {"u", "z", "backspace"}:
            self.undo()
        if "x" in tapped:
            self.rest()
        if "r" in tapped:
            self.end_turn()
        if 3 in ctl.clicked:
            self.drop()
        if self.me is not None:
            for n, k in enumerate(b.skills(self.me)):
                if str(n + 1) in tapped:
                    self.choose(k)
        at = self.pointer()
        if at is not None and self.box_at(*at) is None and not self.busy and not self.fingers:
            self.hover = self.under(*at)
            c, u = self.hover
            me = self.me
            if me is not None and self.skill is not None and self.go is None and \
                    T.SKILLS[self.skill]["shape"] not in ("self", "round"):
                self.aim = c if c in self.targets(me, self.skill) else self.aim

    def idle(self):
        """Nothing left to show: whose move is it?"""
        b = self.b
        if b.waiting:
            self.show()
        elif b.over:
            return
        elif b.side == 1:
            b.foe_step()
            if b.side == 0 and not b.over:
                self.save(True)
            self.show()
        elif self.auto:
            ours = [u for u in b.heroes() if not u.done]
            if ours:
                self.me = ours[0]
                T.Bot(b).play(ours[0])
                b.wait(ours[0])
                self.show()
            else:
                self.end_turn()
        else:
            self.after()

    # -- drawing

    def place_camera(self, dt):
        k = min(1.0, dt * 6)
        if self.state == "camp":
            tall = self.frame.width < self.frame.height
            want = self.t * 2.0
            self.yaw, pitch, far = want, 17.0, 12.5 if tall else 10.0
            a = math.radians(self.yaw)
            side = np.array([math.cos(a), 0, -math.sin(a)])
            aim = self.look + (np.array([0, -1.9, 0]) if tall else side * -2.4 + np.array([0, 0.5, 0]))
        else:
            want = 30.0 + 90.0 * self.quarter
            self.yaw += (want - self.yaw) * k
            self.look += (self.want - self.look) * k
            pitch, far = 46.0, self.far * (1.25 if self.frame.width < self.frame.height else 1.0)
            aim = self.look.copy()
            a = math.radians(self.yaw)
        p = math.radians(pitch)
        way = np.array([math.sin(a) * math.cos(p), -math.sin(p), math.cos(a) * math.cos(p)])
        if self.shaken:
            self.shaken = max(0.0, self.shaken - dt)
            aim = aim + np.random.default_rng(int(self.t * 60)).uniform(-0.25, 0.25, 3) * self.shaken
        self.cam.position, self.cam.target = aim - way * far, aim
        self.ahead = math.sin(a), math.cos(a)

    def lights(self, sky, board):
        L = sky.apply(procgen.Lights())
        L.fog_near, L.fog_far = board.look["fog"]
        if self.frame.width < self.frame.height:
            L.fog_near, L.fog_far = L.fog_near + 6, L.fog_far + 8
        k = board.look["light"]
        L.ambient, L.sun = tuple(c * k for c in L.ambient), tuple(c * k for c in L.sun)
        L.fog = board.look.get("mist", L.fog)
        return L

    def draw_camp(self, f, dt):
        r = procgen.renderer()
        self.place_camera(dt)
        sky = self.skies["camp"]
        L = self.lights(sky, self.board)
        L.fog_near, L.fog_far = 16.0, 34.0
        L.ambient = tuple(c * 0.9 for c in L.ambient)
        L.sun = tuple(c * 0.45 for c in L.sun)
        glow = 1.0 + 0.12 * math.sin(self.t * 9) + 0.08 * math.sin(self.t * 23)
        L.points = [((0.0, 1.3, 0.0), (2.6 * glow, 1.35 * glow, 0.5 * glow), 8.5)]
        scene.clear((*L.fog, 1))
        r.lights = L
        r.begin(self.cam, f)
        sky.draw(r)
        self.board.draw(r, self.t, self.ahead)
        self.fire_.draw(r, procgen.yaw_matrix(0, 0, 0, 20, 0.9))
        for n, (x, z, turn) in enumerate(((-5.0, 3.6, 125), (4.9, 3.9, 230))):
            self.tent.draw(r, procgen.yaw_matrix(x, 0, z, turn))
        people = [(looks_like(h["cls"], h["look"]), h) for h in self.band.heroes]
        spots, colours = [], []
        for n, (k, h) in enumerate(people):
            a = 2 * math.pi * (n + 0.5) / len(people)
            x, z = 2.5 * math.sin(a), 2.5 * math.cos(a)
            chosen = h["name"] == self.who and self.tab_now == "Band"
            rig(k).draw(r, procgen.yaw_matrix(x, 0, z, math.degrees(a) + 180), clip="idle", time=self.t + n * 0.7,
                        tint=(1.25, 1.2, 1.05, 1) if chosen else (1, 1, 1, 1))
            spots += [self.tile((x, 0.03, z), 0.8)]
            colours += [(0, 0, 0, 0.45)]
            if chosen:
                spots += [self.tile((x, 0.05, z), 1.0)]
                colours += [(1.0, 0.85, 0.4, 0.9)]
        frames = [RING if c[3] > 0.5 else SOFT for c in colours]
        r.quads(self.marks, spots, frames, colours)
        self.fx.draw(r)
        r.end()

    @staticmethod
    def tile(at, size=CELL * 0.96, turn=0.0):
        """A flat square's corners, on the ground."""
        a, k = math.radians(turn), size / 2
        s, c = math.sin(a), math.cos(a)
        x, y, z = at
        # bottom-left, bottom-right, top-right, top-left, as seen from above with up the way it's turned
        return [(x + (c * u + s * v) * k, y, z + (c * v - s * u) * k) for u, v in ((1, -1), (-1, -1), (-1, 1), (1, 1))]

    def draw_marks(self, r):
        """Everything that's drawn flat on the ground."""
        b, board = self.b, self.board
        spots, frames, colours = [], [], []

        def mark(c, frame, colour, size=CELL * 0.96, turn=0.0, up=0.03):
            at = board.at(c)
            spots.append(self.tile((at[0], at[1] + up, at[2]), size, turn))
            frames.append(frame)
            colours.append(colour)
        pulse = 0.75 + 0.25 * math.sin(self.t * 5)
        if b.kind in ("hold", "seize"):
            mark(b.field.marks[0], EDGE, (1.0, 0.82, 0.25, 0.95 * pulse))
            mark(b.field.marks[0], RING, (1.0, 0.82, 0.25, 0.6))
        if b.kind == "rescue":
            for c in b.field.exits:
                mark(c, EDGE, (0.4, 0.95, 0.45, 0.6))
        if self.danger and not self.busy:
            for c in self.kept_("threat", lambda: {c for c in b.threat(1) if not b.field.bars(c)}):
                mark(c, CROSS, (1.0, 0.25, 0.15, 0.6), up=0.025)
        me = self.me
        mine = me is not None and not self.busy and b.side == 0 and not b.over and me.here and self.state != "result"
        if mine and not self.auto:
            if self.skill is None:
                for c in self.reach(me):
                    mark(c, FILL, (0.30, 0.62, 1.0, 0.80))
                to = self.hover[0] if self.hover else None
                if to in self.reach(me) and to != me.at:
                    way = self.kept_(("path", me.id, to), lambda: b.path(me, to))
                    self.trail(mark, way)
            else:
                if self.go is not None:
                    self.trail(mark, self.kept_(("path", me.id, self.go), lambda: b.path(me, self.go)))
                    mark(self.go, FILL, (0.3, 0.6, 1.0, 0.7))
                good = T.SKILLS[self.skill]["on"] in ("ally", "self") or T.SKILLS[self.skill]["power"] <= 0
                colour = (0.35, 0.95, 0.5) if good else (1.0, 0.6, 0.15)
                s, a = T.SKILLS[self.skill], self.go or me.at
                if s["shape"] not in ("self", "round") and self.go is None:
                    for c in self.kept_(("span", me.id, self.skill), lambda: [
                            c for c in b._around(a, s["hi"] + 2) if b._in_range(me, self.skill, a, c)]):
                        mark(c, EDGE, (*colour, 0.35))
                    for c in self.targets(me, self.skill):
                        mark(c, FILL, (*colour, 0.55))
                if self.aim is not None:
                    for c in b.cells(me, self.skill, self.aim, self.go):
                        if b.field.inside(c):
                            mark(c, FILL, (*colour, 0.55 + 0.35 * pulse), up=0.04)
                    for e in self.preview():
                        if e.push:                              # where a shove would send them
                            c0 = e.unit.at
                            for c in e.push:
                                mark(c, ARROW, (1.0, 0.9, 0.4, 0.95), 1.1, heading(T.turned(c0, c)), 0.06)
        eyed = self.eyed if self.eyed is not None and self.eyed.here else None
        if eyed is not None and not self.busy and self.skill is None:
            for c in self.kept_(("eyed", eyed.id), lambda: b.reach(eyed)):
                mark(c, EDGE, (1.0, 0.35, 0.25, 0.7), up=0.035)
        for q in self.figures.values():                         # a shadow, whose they are, and which way they face
            if q.gone:
                continue
            u = q.unit
            y = q.at[1] + 0.05 if board.kind(u.at) not in ("shallow", "deep") else board.top(u.at) + 0.05
            colour = (0.35, 0.65, 1.0) if u.side == 0 else (1.0, 0.32, 0.22)
            dim = 0.45 if u.side == 0 and u.done and b.side == 0 else 1.0
            fade = max(0.0, 1 - q.fade)
            for frame, col, size, turn in ((SOFT, (0, 0, 0, 0.5 * fade), 1.4, 0.0),
                                           (RING, (*colour, 0.85 * dim * fade), 1.15, 0.0),
                                           (ARROW, (*colour, 1.0 * dim * fade), 0.62, q.yaw)):
                a = math.radians(q.yaw)
                off = 0.70 if frame == ARROW else 0.0
                spots.append(self.tile((q.at[0] + math.sin(a) * off, y, q.at[2] + math.cos(a) * off), size, turn))
                frames.append(frame)
                colours.append(col)
            if u is me and mine:
                spots.append(self.tile((q.at[0], y + 0.01, q.at[2]), 1.35 + 0.1 * pulse))
                frames.append(RING)
                colours.append((1.0, 0.95, 0.6, 0.95))
        if self.hover is not None and self.hover[0] is not None:
            mark(self.hover[0], EDGE, (1.0, 1.0, 0.9, 0.9), up=0.05)
        if spots:
            r.quads(self.marks, spots, frames, colours)

    @staticmethod
    def trail(mark, way):
        for a, c in zip(way, way[1:]):
            mark(c, SPOT if c != way[-1] else RING, (1.0, 1.0, 0.85, 0.95), 0.8, up=0.05)

    def draw_fight(self, f, dt):
        b, r = self.b, procgen.renderer()
        board = self.board
        self.place_camera(dt)
        sky = self.skies[board.look["sky"]]
        L = self.lights(sky, board)
        if b.field.theme == "crypt":                            # torchlight from nowhere in particular
            L.fog, L.ambient, L.sun = (0.035, 0.035, 0.05), (0.50, 0.48, 0.54), (0.62, 0.55, 0.45)
            L.sun_dir = (-0.45, -1.0, 0.35)
        lamps = [(board.at(c) + np.array([0, 1.2, 0]), (2.2, 1.0, 0.3), 5.0) for c in board.fire]
        lamps += [(s[0] + (s[1] - s[0]) * s[2], (1.8, 1.4, 1.0), 4.0) for s in self.shots if s[5] != "knife"]
        L.nearest(lamps, self.look, 8)
        scene.clear((*L.fog, 1))
        r.lights = L
        r.begin(self.cam, f)
        board.draw(r, self.t, self.ahead)
        if b.kind in ("hold", "seize"):
            c = b.field.marks[0]
            at = board.at(c)
            if b.kind == "hold":
                s, k = fitted("medieval/prop", "banner", 2, 2.0, 3.4)
                s.draw(r, procgen.yaw_matrix(at[0] + 0.55, at[1], at[2] + 0.55, 180, k))
            else:
                s, k = fitted("dungeon/prop", "throne", 1, 1.2, 1.7)
                s.draw(r, procgen.yaw_matrix(at[0], at[1], at[2] + 0.35, 180, k))
        self.draw_marks(r)
        for c, q in board.things.items():                       # who's in the cages
            if q["kind"] == "cage":
                at, k = board.at(c), looks_like("folk", q["variant"])
                rig(k).draw(r, procgen.yaw_matrix(at[0], at[1] + 0.12, at[2], 180, 0.8), clip="idle", time=self.t)
        for q in self.figures.values():
            if q.gone:
                continue
            u = q.unit
            tint = (0.62, 0.62, 0.66, 1) if u.side == 0 and u.done and b.side == 0 and not self.busy and not b.over \
                else (0.55, 0.55, 0.6, 1) if "hidden" in q.status else (1, 1, 1, 1)
            q.draw(r, tint)
        self.draw_shots(r)
        if self.snow is not None:
            self.snow.step(dt, self.cam.target)
            self.snow.draw(r)
        self.fx.draw(r)
        self.bubbles.step(dt)
        for q in self.figures.values():
            ward = q.warded(dt)
            if ward is not None:
                self.bubbles.draw(r, ward, procgen.yaw_matrix(*q.at, q.yaw, 1.0))
        r.end()

    def draw_shots(self, r):
        for s in self.shots:
            p = s[0] + (s[1] - s[0]) * s[2]
            p = p + np.array([0, 4 * s[4] * s[2] * (1 - s[2]), 0])
            if s[5] == "knife":
                way = s[1] - s[0] + np.array([0, 4 * s[4] * (1 - 2 * s[2]), 0])
                n = np.linalg.norm(way)
                r.sprites(self.marks, [p], [(0.07, 0.95)], SPOT, (0.95, 0.9, 0.8, 1), axis=[way / max(n, 1e-6)])
                r.sprites(self.marks, [p], [(0.16, 1.3)], SOFT, (1.0, 0.95, 0.8, 0.8), axis=[way / max(n, 1e-6)])
            else:
                colour = {"fire": (1.0, 0.55, 0.15, 1), "shock": (0.75, 0.75, 1.0, 1), "cold": (0.6, 0.9, 1.0, 1),
                          "holy": (1.0, 0.95, 0.6, 1)}.get(s[5], (0.8, 1.0, 0.8, 1))
                r.sprites(self.marks, [p, p], [1.1, 0.5], SOFT, [colour, (1, 1, 1, 1)])

    # -- what's written on the screen

    def button(self, dl, rect, words, what, k, on=False, dim=False, colour=(18, 26, 34), hint=""):
        x0, y0, x1, y1 = rect
        held = any(getattr(q, "box", None) == what for q in self.fingers.values())
        dl.add_rect_filled((x0, y0), (x1, y1), hud.col((70, 110, 60) if on else colour, 0.92 if held or on else 0.74),
                           7 * k)
        dl.add_rect((x0, y0), (x1, y1), hud.col((250, 225, 150) if on else (200, 205, 200), 0.75 if on else 0.3), 7 * k)
        lines = words if isinstance(words, list) else [words]
        size = min(14.5 * k, (x1 - x0 - 8) * 1.85 / max(1, *map(len, lines)))
        y = (y0 + y1) / 2 - (len(lines) - 1) * size * 0.55 - (5 * k if hint else 0)
        for line in lines:
            hud.text(dl, ((x0 + x1) / 2, y), (130, 134, 138) if dim else WHITE, line, size, centre=True)
            y += size * 1.1
        if hint:
            hud.text(dl, ((x0 + x1) / 2, y1 - 8 * k), (255, 220, 130) if not dim else (170, 150, 120), hint, 11 * k,
                     centre=True)
        self.boxes.append((rect, what))

    def hud(self, f):
        b, dl = self.b, imgui.get_background_draw_list()
        w, h = f.width, f.height
        tall = w < h
        k = max(0.78, min(2.6, min(w, h) / 400))
        self.boxes = []
        self.over_heads(f, dl, k)
        # what this is about
        hud.text(dl, (12, 8), (255, 226, 140), self.job["title"], 17 * k)
        y = 8 + 20 * k
        for line in self.progress():
            hud.text(dl, (12, y), (225, 226, 220), line, 13 * k)
            y += 16 * k
        # menu, what they can reach, and turning the field
        s, gap = 40 * k, 6 * k
        x = w - 10
        for words, what, on in (("Menu", "menu", False), ("Danger", "danger", self.danger)):
            self.button(dl, (x - 56 * k, 8, x, 8 + 32 * k), words, what, k, on)
            x -= 56 * k + gap
        y = self.roster(dl, w, h, k, tall, y + 6 * k)
        for n, way in enumerate((1, -1)):
            x1, y0 = w - 10 - n * (s + gap), y + 4 * k if tall else 8 + 38 * k
            box = (x1 - s, y0, x1, y0 + 32 * k)
            self.button(dl, box, "", ("turn", way), k)
            c, rad = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), 9 * k
            pts = [(c[0] + way * rad * math.sin(a), c[1] - rad * math.cos(a) * 0.8) for a in np.linspace(-2.2, 1.2, 12)]
            for p, q in zip(pts, pts[1:]):
                dl.add_line(p, q, hud.col(WHITE, 0.9), 2.2 * k)
            e = pts[-1]
            dl.add_triangle_filled((e[0] - 5 * k, e[1] - 1 * k), (e[0] + 5 * k, e[1] - 1 * k), (e[0], e[1] + 6 * k),
                                   hud.col(WHITE, 0.95))
        mine = b.side == 0 and not b.over
        if self.auto:
            self.button(dl, (w / 2 - 90 * k, h - 54 * k, w / 2 + 90 * k, h - 12), "Take over again", "stop", k)
        elif mine and not self.busy:
            self.controls_(f, dl, w, h, k, tall)
        elif not b.over:
            words = "Their turn" if b.side == 1 else ""
            hud.text(dl, (w / 2, h - 26 * k), (255, 170, 130), words, 17 * k, centre=True)
        said = h * (0.17 if tall else 0.08) + 14 * k            # where people's words go: anything else is under them
        under = max(h * (0.235 if tall else 0.20), said + 50 * k)
        if self.msg_t > 0:
            lines = textwrap.wrap(self.msg, 40 if tall else 60)
            size = min(20 * k, w * 1.75 / max(1, *map(len, lines)))
            for n, line in enumerate(lines):
                hud.text(dl, (w / 2, under + n * size * 1.3), (255, 240, 170), line, size,
                         centre=True, alpha=min(1.0, self.msg_t * 2))
        elif self.band.stage == 0 and mine and not self.busy and self.skill is None:
            hud.text(dl, (w / 2, under), (200, 225, 255),
                     TIPS[self.tried if self.tried < 2 else 2 + b.round % 3], min(15 * k, w / 34), centre=True)
        self.radio.draw(f, (w * 0.5, said), w * 0.8 if tall else min(w * 0.36, 440))

    def progress(self):
        """How the job's going, in a line or two."""
        b = self.b
        left = len(b.foes(0))
        if b.kind == "hold":
            return [f"Round {b.round} of {b.limit}: keep them off the banner", f"Foes about: {left}"]
        if b.kind == "rescue":
            caged = sum(t["kind"] == "cage" for t in b.field.things.values())
            loose = sum(q.kind == "folk" for q in b.heroes())
            return [f"Caged {caged}, with you {loose}, safe {b.saved}", f"Round {b.round}, foes {left}"]
        if b.kind == "wreck":
            n = sum(t["kind"] == "engine" for t in b.field.things.values())
            return [f"Engines standing: {n}", f"Round {b.round}, foes {left}"]
        if b.kind == "seize":
            return ["End a turn on their seat", f"Round {b.round}, foes {left}"]
        if b.kind == "hunt":
            boss = next((q for q in b.units if q.boss), None)
            return [f"Bring down {boss.title}" if boss else "", f"Round {b.round}, foes {left}"]
        return [f"Foes left: {left}", f"Round {b.round}"]

    def over_heads(self, f, dl, k):
        """What everybody has left, and what they'd have after what's lined up."""
        harm = {}
        if not self.busy:
            for e in self.preview():
                if e.unit is not None:
                    harm[e.unit.id] = harm.get(e.unit.id, 0) + e.harm
        for q in sorted((q for q in self.figures.values() if not q.gone and q.fade == 0), key=lambda q: -math.dist(
                q.at, self.cam.position)):
            u = q.unit
            (x, y), behind = hud.project(self.cam, f, (q.at[0], q.at[1] + q.tall + 0.28, q.at[2]))
            if behind:
                continue
            half = (26 if u.boss else 19) * k * min(1.25, 21 / self.far)
            thick = 5.5 * k
            colour = (90, 200, 110) if u.side == 0 else (225, 75, 60)
            dl.add_rect_filled((x - half - 1.5, y - 1.5), (x + half + 1.5, y + thick + 1.5), hud.col((0, 0, 0), 0.7), 2)
            now = max(0.0, q.hp / u.full)
            dl.add_rect_filled((x - half, y), (x - half + 2 * half * now, y + thick), hud.col(colour), 2)
            n = harm.get(u.id, 0)
            if n:
                after = max(0.0, min(1.0, (q.hp - max(0, n - q.ward) if n > 0 else q.hp - n) / u.full))
                a, b = sorted((now, after))
                blink = 0.55 + 0.45 * math.sin(self.t * 9)
                dl.add_rect_filled((x - half + 2 * half * a, y), (x - half + 2 * half * b, y + thick),
                                   hud.col((255, 240, 150) if n > 0 else (190, 255, 190), blink), 2)
                dead = n > 0 and after <= 0
                hud.text(dl, (x, y - 11 * k), (255, 120, 90) if dead else (255, 235, 150) if n > 0 else (170, 255, 170),
                         "falls" if dead else f"-{n}" if n > 0 else f"+{-n}", 16 * k, centre=True)
            if q.ward > 0:
                dl.add_rect_filled((x - half, y - 3.5 * k), (x - half + 2 * half * min(1.0, q.ward / max(
                    1, u.ward_full)), y - 1), hud.col((130, 200, 255)), 1)
            kinds = [STATUS[s] for s in q.status if s in STATUS]
            if kinds and not n:
                hud.status_icons(dl, (x - half, y - 17 * k), kinds[:4], 13 * k, gap=2)
            if u.side == 1 and not u.awake:
                hud.text(dl, (x, y - 9 * k), (190, 200, 215), "z z", 11 * k, centre=True)
        for c, t in self.board.things.items():
            full = T.THINGS[t["kind"]].get("hp", 0)
            if t["kind"] == "engine" and full:
                at = self.board.at(c)
                (x, y), behind = hud.project(self.cam, f, (at[0], at[1] + 2.3, at[2]))
                if not behind:
                    hud.bar(dl, (x - 18 * k, y, x + 18 * k, y + 5 * k), t["hp"] / full, colour=(230, 170, 70))
        hud.damage_numbers(dl, self.cam, f, self.numbers, 21 * k)
        for q in self.words:
            if q[3] < 0:
                continue
            (x, y), behind = hud.project(self.cam, f, (q[0][0], q[0][1] + q[3] * 0.5, q[0][2]))
            if not behind:
                hud.text(dl, (x, y), q[2], q[1], 13.5 * k, centre=True, alpha=min(1.0, (1.3 - q[3]) * 3))

    def roster(self, dl, w, h, k, tall, y):
        """Everybody of yours, down the side: tap one to take them up. Returns where it ends."""
        ours = [u for u in self.b.units if u.side == 0 and not u.gone]
        wide, high, gap = 92 * k, 23 * k, 4 * k
        if tall:
            wide = min(wide, (w - 20 - 3 * gap) / 4)
        elif len(ours) > 6:
            high = 19 * k
        for n, u in enumerate(ours):
            x, yy = (10 + (n % 4) * (wide + gap), y + (n // 4) * (high + gap)) if tall else (10, y + n * (high + gap))
            on = u is self.me
            done = u.done and self.b.side == 0
            dl.add_rect_filled((x, yy), (x + wide, yy + high), hud.col((62, 92, 120) if on else (16, 22, 28),
                                                                      0.85 if on else 0.6), 5)
            share = max(0.0, (self.figures[u.id].hp if u.id in self.figures else u.hp) / u.full)
            colour = (100, 200, 115) if share > 0.5 else (235, 190, 75) if share > 0.25 else (235, 85, 60)
            dl.add_rect_filled((x + 3, yy + high - 5 * k), (x + 3 + (wide - 6) * share, yy + high - 2 * k),
                               hud.col(colour), 1)
            name = u.title if not u.down else f"{u.title}, down"
            hud.text(dl, (x + 6 * k, yy + 2.5 * k), (120, 122, 125) if done or u.down else WHITE, name,
                     min(13 * k, (wide - 10) * 1.9 / len(name)))
            if not u.down:
                self.boxes.append(((x, yy, x + wide, yy + high), ("hero", u)))
        return y + (-(-len(ours) // 4) if tall else len(ours)) * (high + gap)

    def controls_(self, f, dl, w, h, k, tall):
        """Skills, and what else there is to press."""
        b, me = self.b, self.me
        high = 46 * k
        y1 = h - 8
        dark = (120, 52, 36)
        if tall:
            each = (w - 20 - 12 * k) / 3
            row = [(10 + n * (each + 6 * k), y1 - 40 * k, 10 + n * (each + 6 * k) + each, y1) for n in range(3)]
            y1 -= 46 * k
        else:
            x1, wide = w - 10, 88 * k
            row = [(x1 - wide, y1 - high - 5 * k - 32 * k * (2 - n) - 5 * k * (1 - n), x1,
                    y1 - high - 5 * k - 32 * k * (1 - n) - 5 * k * (1 - n)) for n in range(2)]
            row.append((x1 - wide, y1 - high, x1, y1))
        can = me is not None and b.may_undo(me)
        self.button(dl, row[0], "Undo", "undo", k, dim=not can)
        self.button(dl, row[1], "Enough", "wait", k, dim=me is None or me.done)
        left = sum(not u.done for u in b.heroes())
        self.button(dl, row[2], ["End turn"], "end", k, colour=dark, hint=f"{left} to go" if left and not tall else "")
        if me is None:
            self.panel(f, dl, (10, y1 - 60 * k, w * 0.6 if not tall else w - 10, y1), k, None)
            return
        names = b.skills(me)
        x0, x1 = (10, w - 10) if tall else (10, w - 10 - 88 * k - 8 * k)
        per = len(names) if not tall or len(names) <= 5 else 4
        rows = (len(names) + per - 1) // per
        each = min(96 * k, (x1 - x0 + 5 * k) / per)
        for n, name in enumerate(names):
            s = T.SKILLS[name]
            why = b.ready(me, name)
            x = x0 + (n % per) * each
            y = y1 - (rows - n // per) * (high + 5 * k) + 5 * k
            lines = textwrap.wrap(s["title"], 9)[:2]
            hint = f"{me.cool[name]} rounds" if me.cool.get(name) else str(n + 1) if ctl.mouse else ""
            self.button(dl, (x, y, x + each - 5 * k, y + high), lines, ("skill", name), k, self.skill == name,
                        bool(why) or not self.targets(me, name) and s["shape"] != "cell", hint=hint)
        y1 -= rows * (high + 5 * k)
        self.panel(f, dl, (x0, y1 - 76 * k, min(x1, x0 + 410 * k), y1), k, me)

    def panel(self, f, dl, box, k, me):
        """Who's chosen and how they are; or what a skill's for; or just what it would do."""
        x0, y0, x1, y1 = box
        lines = []
        u = self.eyed if self.eyed is not None and self.eyed.here and self.skill is None else None
        if u is None and self.hover is not None and self.skill is None and self.hover[1] is not None:
            u = self.hover[1]
        if me is not None and self.skill is not None:
            s = T.SKILLS[self.skill]
            lines.append((s["title"], (255, 226, 140)))
            got = self.preview()
            for e in got[:3]:
                lines.append(self.outcome(e))
            if len(got) > 3:
                lines.append((f"and {len(got) - 3} more", (190, 195, 195)))
            if not got:
                wide = int((x1 - x0) / (6.6 * k))
                lines += [(q, (215, 220, 215)) for q in textwrap.wrap(s["about"], wide)[:2]]
        else:
            u = u or me
            if u is None:
                return
            spec = T.CLASSES.get(u.kind) or T.FOES.get(u.kind) or T.FOLK
            what = spec["title"] if u.title != spec["title"] else ""
            lines.append((f"{u.title}{', ' + what.lower() if what else ''}, level {u.level}",
                          (255, 226, 140) if u.side == 0 else (255, 160, 130)))
            lines.append((f"{u.hp} of {u.full} health" + (f", ward {u.ward}" if u.ward else "")
                          + f"   hits for {u.atk:.0f}", WHITE))
            lines.append((f"armour {u.dfn:.0f}, against spells {u.res:.0f}, walks {u.steps}", (205, 210, 208)))
            state = ", ".join(T.STATUS[s] for s in u.status if s in T.STATUS)
            if state:
                lines.append((state, (190, 215, 255)))
            elif u.side == 1:
                lines.append(("Can: " + ", ".join(T.SKILLS[s]["title"].lower() for s in u.skills), (205, 210, 208)))
        doing = me is not None and self.skill is not None and self.aim is not None
        size = 13 * k
        y0 = y1 - (len(lines) * size * 1.25 + 14 * k)
        if doing:
            y0 = min(y0, y1 - 52 * k)
        dl.add_rect_filled((x0, y0), (x1, y1 - 5 * k), hud.col((12, 17, 22), 0.78), 7)
        room = (x1 - x0 - 16 * k) - (82 * k if doing else 0)
        for n, (text, colour) in enumerate(lines):
            hud.text(dl, (x0 + 8 * k, y0 + 5 * k + n * size * 1.25), colour, text,
                     min(size, room * 1.95 / max(1, len(text))))
        if doing:
            words = "DO IT" if ctl.touch else f"Do it [{ctl.prompt('space', 'Space')}]"
            self.button(dl, (x1 - 80 * k, y1 - 47 * k, x1 - 5 * k, y1 - 10 * k), words, "act", k, colour=(48, 105, 58))

    def outcome(self, e):
        """An Effect in words."""
        if e.unit is None:
            t = self.b.field.things.get(e.cell)
            name = T.THINGS[t["kind"]]["title"] if t else "It"
            if e.opens:
                return f"{name}: open it", (170, 240, 170)
            return f"{name}: {'breaks' if e.kills else f'takes {e.harm}'}", (240, 210, 150)
        name = e.unit.title
        why = ", ".join(WHY[n] for n in e.notes if n in WHY and n not in ("struck", "roused", "cleansed"))
        if e.back:
            return f"{name} takes {e.harm} back" + (" and falls!" if e.kills else ""), (255, 170, 140)
        if e.harm > 0:
            text = f"{name} takes {e.harm}" + (" and falls" if e.kills else "") + (f": {why}" if why else "")
            if e.status and not e.kills:
                text += f" ({T.STATUS[e.status[0]].lower()})"
            return text, (255, 150, 120) if e.unit.side == 0 else (255, 235, 160)
        if e.harm < 0:
            return f"{name} gets {-e.harm} back", (170, 240, 170)
        if e.ward:
            return f"{name}: a ward of {e.ward}", (150, 210, 255)
        if e.status:
            return f"{name}: {T.STATUS[e.status[0]].lower()}", (200, 220, 255)
        if "roused" in e.notes:
            return f"{name} can go again", (170, 240, 170)
        return name, WHITE

    # -- the menus

    def window(self, f, title, width=460, x=0.5, y=0.5, height=0):
        imgui.set_next_window_pos((f.width * x, f.height * y), imgui.Cond_.always, (x, y))
        imgui.set_next_window_size((min(width, f.width - 12), height))
        imgui.set_next_window_size_constraints((100, 0), (f.width, f.height - 8))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)

    def note(self, text, colour=(0.66, 0.68, 0.66, 1)):
        imgui.push_style_color(imgui.Col_.text, colour)
        imgui.text_wrapped(text)
        imgui.pop_style_color()

    def options(self):
        imgui.text("The other side:")
        for name in T.Battle.LEVELS:
            imgui.same_line()
            if imgui.radio_button(name, self.opt["level"] == name):
                self.opt["level"] = name
                if self.b is not None and not self.b.over:
                    self.b.level = name
                    self.kept.clear()
        for key, words in (("quick", "Quick about it"), ("auto_end", "End the turn when everybody's done"),
                           ("mortal", "The fallen are gone for good"), ("speak", "People say things")):
            _, self.opt[key] = imgui.checkbox(words, self.opt[key])
        was = self.opt["music"]
        _, self.opt["music"] = imgui.checkbox("Music", was)
        if was and not self.opt["music"] and self.tune is not None:
            self.tune.stop()
            self.tune = None
        controls.option(ctl)

    def title(self, f):
        self.window(f, "Harrowfen Banner")
        imgui.text_wrapped("Four people, one patched banner, and a drake on the old kings' seat. It's a long road to "
                           "Harrowfen, and everybody on it wants something.")
        pick = saves.menu(self.slot, "Raise the banner")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.opt.update(d.get("opt", {}))
                self.begin(T.Warband.from_dict(d["band"]), d.get("fight"))
        elif pick == "new":
            self.begin(T.Warband(random.randrange(1, 100000)))
        self.options()
        BADGES.menu()
        imgui.end()

    tab_now = "Road"

    def camp(self, f):
        w, tall = self.band, f.width < f.height
        act = T.ACTS[w.act()] if w.stage < T.STAGES else "Beyond Harrowfen"
        title = f"{act}    {w.gold} gold###camp"
        if tall:
            self.window(f, title, f.width - 12, 0.5, 1.0, f.height * 0.60)
        else:
            self.window(f, title, max(390, f.width * 0.50), 1.0, 0.5, f.height - 12)
        if imgui.begin_tab_bar("camp"):
            for name, page in (("Road", self.page_road), ("Band", self.page_band), ("Fire", self.page_fire),
                               ("Pedlar", self.page_pedlar), ("Options", self.page_options)):
                flags = imgui.TabItemFlags_.set_selected if self.tab == name else 0
                due = name == "Band" and any(w.may_learn(h) for h in w.heroes)
                if imgui.begin_tab_item(f"{name}{' !' if due else ''}###{name}", None, flags):
                    self.tab_now = name
                    imgui.begin_child("page", (0, 0))
                    page(f)
                    imgui.end_child()
                    imgui.end_tab_item()
            self.tab = None
            imgui.end_tab_bar()
        imgui.end()

    def page_road(self, f):
        w = self.band
        if w.stage < T.STAGES:
            imgui.progress_bar(w.stage / T.STAGES, (-1, 0), f"{w.stage} of {T.STAGES} on the way to Harrowfen")
        elif w.crowned:
            imgui.text_wrapped("The banner flies over Harrowfen. There's always another road.")
        going = w.going()
        self.note("Going: " + ", ".join(h["name"] for h in going) + f"  ({len(going)} of up to {w.most})")
        for n, job in enumerate(self.jobs):
            imgui.push_id(n)
            if imgui.button(f"{job['title']}: {job['pay']} gold", (-1, 44)):
                procgen.play("ui_confirm", 0.4)
                self.set_out(job)
            if n == 0:
                imgui.set_item_default_focus()
            imgui.text_wrapped(job["about"])
            who = {"goblins": "goblins and their kin", "outlaws": "outlaws", "dead": "the restless dead",
                   "wild": "whatever lives there"}[job["gang"]]
            self.note(f"{job['place']}, against {who}. Level {job['level']}.")
            imgui.pop_id()

    def page_band(self, f):
        w = self.band
        for n, h in enumerate(w.heroes):
            if n % 3:
                imgui.same_line()
            star = " !" if w.may_learn(h) else ""
            if imgui.radio_button(f"{h['name']}{star}##who", self.who == h["name"]):
                self.who = h["name"]
        h = w.hero(self.who)
        spec, u = T.CLASSES[h["cls"]], w.unit(h)
        imgui.separator()
        imgui.text(f"{h['name']}, {spec['title'].lower()}, level {h['level']}")
        self.note(spec["about"])
        imgui.progress_bar(h["xp"] / w.need(h), (-1, 0), f"{h['xp']} of {w.need(h)} to the next level")
        imgui.text_wrapped(f"Health {u.full}, hits for {u.atk:.0f}, armour {u.dfn:.0f}, against spells {u.res:.0f}, "
                           f"walks {u.walk}. Felled {h['kills']}.")
        if h["hurt"]:
            self.note("Hurt: has to sit the next one out.", (1, 0.6, 0.45, 1))
        else:
            go = h in w.going()
            changed, on = imgui.checkbox("Comes along", go)
            if changed and not (not on and len(w.going()) < 2):
                if on != w.pick(h["name"], on):
                    procgen.play("ui_error", 0.3)
                self.save()
        due = w.may_learn(h)
        if due:
            imgui.text_colored((1, 0.85, 0.4, 1), f"Can learn {due} more:")
            for s in spec["learns"]:
                if s not in h["skills"]:
                    if imgui.button(f"{T.SKILLS[s]['title']}##learn", (150, 34)) and w.learn(h, s):
                        procgen.play("level_up", 0.5)
                        self.save()
                    self.note(T.SKILLS[s]["about"])
        imgui.text("Knows")
        for s in h["skills"]:
            q = T.SKILLS[s]
            rest = f" Rests {q['cool']} round{'s' if q['cool'] > 1 else ''}." if q["cool"] else ""
            imgui.bullet_text(q["title"])
            self.note(f"{q['about']}{rest}")
        for what, names in (("weapon", T.WEAPONS), ("armour", T.ARMOUR)):
            price = w.price(h, what)
            imgui.text(f"{names[h[what]]} {what}")
            if price is not None:
                imgui.same_line()
                imgui.begin_disabled(price > w.gold)
                if imgui.button(f"{names[h[what] + 1]}: {price} gold##{what}", (190, 32)) and w.improve(h, what):
                    procgen.play("coin", 0.5)
                    self.save()
                imgui.end_disabled()
        imgui.set_next_item_width(-70)
        if imgui.begin_combo("Charm", T.CHARMS[h["charm"]]["title"] if h["charm"] else "none"):
            for c in [None] + sorted(set(w.charms)):
                if imgui.selectable(f"{T.CHARMS[c]['title'] if c else 'none'}##charm", h["charm"] == c)[0]:
                    w.wear(h, c)
                    self.save()
            imgui.end_combo()
        if h["charm"]:
            self.note(T.CHARMS[h["charm"]]["about"])

    def page_fire(self, f):
        w = self.band
        imgui.text_wrapped(f"Who's come to sit at the fire. There's room for {T.ROSTER} in the band.")
        for h in self.new:
            if any(q["name"] == h["name"] for q in w.heroes):
                continue
            spec = T.CLASSES[h["cls"]]
            imgui.begin_disabled(w.fee(h) > w.gold or len(w.heroes) >= T.ROSTER)
            words = f"{h['name']}, {spec['title'].lower()}, level {h['level']}: {w.fee(h)} gold"
            if imgui.button(words, (-1, 40)) and w.hire(h):
                procgen.play("coin", 0.5)
                rig(looks_like(h["cls"], h["look"]))
                self.save()
            imgui.end_disabled()
            self.note(spec["about"])
        if w.fallen:
            imgui.separator()
            self.note("Remembered: " + ", ".join(w.fallen))

    def page_pedlar(self, f):
        w = self.band
        imgui.text_wrapped("Charms, he says, and they do seem to work. Give them out under Band.")
        for c in w.on_sale():
            q = T.CHARMS[c]
            imgui.begin_disabled(q["price"] > w.gold)
            if imgui.button(f"{q['title']}: {q['price']} gold", (-1, 38)) and w.buy(c):
                procgen.play("coin", 0.5)
                self.save()
            imgui.end_disabled()
            self.note(q["about"])
        if w.charms:
            imgui.separator()
            imgui.text_wrapped("In the chest: " + ", ".join(T.CHARMS[c]["title"] for c in w.charms))

    def page_options(self, f):
        self.options()
        w = self.band
        imgui.text_wrapped(f"Battles won {w.wins}, lost {w.losses}, and foes felled {w.felled}.")
        self.note("The band is saved in camp, and a battle at the start of each of your turns.")
        if imgui.button("Turn in for the night", (-1, 40)):
            self.save()
            self.quiet()
            self.state = "title"

    def pause(self, f):
        self.window(f, self.job["title"] + "###pause")
        imgui.text_wrapped(self.job["about"])
        go = imgui.button("Back to it", (-1, 42))
        imgui.set_item_default_focus()
        if go or "escape" in tapped:
            self.state = "fight"
        if imgui.button("Let them fight it out", (-1, 36)):
            self.auto, self.state = True, "fight"
            self.skill = self.aim = self.go = None
        self.options()
        if imgui.button("Save, and leave it for now", (-1, 36)):
            if self.b.side == 0 and not self.busy:              # (else it's as it was when your turn began)
                self.save(True)
            self.quiet()
            self.state = "title"
        if imgui.button("Call them back: it's lost", (-1, 36)):
            self.b.give_up()
            self.script = None
            self.b.pop_events()
            self.settle()
        imgui.end()

    def result_window(self, f):
        q = self.result
        self.window(f, self.job["title"] + "###result")
        imgui.text_colored((1, 0.85, 0.4, 1) if q["won"] else (1, 0.55, 0.4, 1), q["reason"])
        if q["pay"]:
            imgui.text(f"Pay: {q['pay']} gold")
        if q["chests"]:
            imgui.text(f"Found: {q['chests']} gold")
        imgui.text(f"Experience: {q['xp']} each")
        for name in dict.fromkeys(q["levels"]):
            h = next((h for h in self.band.heroes if h["name"] == name), None)
            if h is not None:
                imgui.text_colored((0.6, 0.9, 0.6, 1), f"{name} is level {h['level']} now"
                                   + (", and can learn something" if self.band.may_learn(h) else ""))
        for name in q["hurt"]:
            imgui.bullet_text(f"{name} has to rest a while")
        for name in q["fallen"]:
            imgui.bullet_text(f"{name} isn't coming back")
        if q["crowned"]:
            imgui.text_wrapped("The drake is dead, and the banner goes up over Harrowfen. Nobody quite knows what to "
                               "do next, so somebody puts the kettle on.")
        on = imgui.button("Back to camp", (-1, 44))
        imgui.set_item_default_focus()
        if on:
            self.to_camp()
        imgui.end()

    # -- each frame

    def draw(self, f):
        dt = min(f.dt, 0.05)
        self.t += dt
        self.frame = f
        ctl.update(playing=self.state == "fight")
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.09, 0.08, 0.07, 1))
                ctl.end_frame()
                return
            self.then()
        was = self.state
        self.msg_t -= dt
        self.fade = max(0.0, self.fade - dt * 1.6)
        if self.state == "fight":
            if tapped & {"escape", "p"}:
                self.menu()
            else:
                self.play(f, dt)
        if self.state != "pause":
            self.radio.update(dt)
            self.numbers.step(dt)
            for q in self.figures.values():
                q.step(dt * (self.pace if self.busy else 1.0))
            for q in self.shots:
                q[2] = min(1.0, q[2] + dt * self.pace / q[3])
            for q in self.words:
                q[3] += dt
            self.words = [q for q in self.words if q[3] < 1.3]
            if self.ready:
                self.fx.step(dt)
        if self.tune is not None:
            if isinstance(self.tune, procgen.AdaptiveMusic):
                near = sum(u.awake for u in self.b.foes(0)) if self.b is not None else 0
                self.tune.set(min(1.0, 0.15 + 0.13 * near))
                self.tune.update(dt)
            else:
                self.tune.update()
        fighting = self.state in ("fight", "pause", "result") and self.b is not None and self.board is not None
        if fighting:
            self.draw_fight(f, dt if self.state != "pause" else 0.0)
        elif self.state == "camp":
            self.draw_camp(f, dt)
        else:
            scene.clear((0.09, 0.08, 0.07, 1))
        ui.new_frame(f)
        if self.state == "fight":
            self.hud(f)
        if (fighting or self.state == "camp") and self.fade > 0:
            imgui.get_background_draw_list().add_rect_filled((0, 0), (f.width, f.height),
                                                             hud.col((12, 11, 10), self.fade))
        if was == self.state:                                   # (a key opens or shuts one menu)
            {"title": self.title, "camp": self.camp, "pause": self.pause,
             "result": self.result_window}.get(self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()


game = Game()
pad.on_touch(down=game.finger_down, move=game.finger_move, up=game.finger_up, name="field")
gl.run(view, game.draw)
