"""Larkmoor Links: golf and minigolf on courses made from a seed (procibattle's golf module for the rules, the ball
and the other players; its golf kit, trees and characters for the art; drawn with andopy_gui.procgen and a shader
of its own for the grass).

Golf: 3, 9 or 18 holes over parkland, links, desert or highland. Read the wind, pick a club, aim, and swing with
three presses: one starts the meter, one sets the power, one as the marker comes back to the line keeps it
straight (or choose the easy swing: two presses). On the green, dots run downhill to show the slope.
Minigolf: thirteen kinds of hole, with windmills, ramps, a castle, corners to bank off and a block that slides across.
Play alone, with up to three friends taking turns on one screen, or against players who plan their own shots; or
with friends on the same Wi-Fi or over the internet (andopy_gui.net). Everyone sees every shot: a player's own program
says how it ended, and the host's keeps the round going.

Touch: drag sideways to aim, the arrows change club, SWING plays, MAP looks down from above.
Keys: left and right aim (Shift for a little), up and down change club, Space swings, M is the map, Escape pauses.
The mouse drags to aim and its wheel changes club. A gamepad: left stick aims, LB and RB change club, A swings, Y is the
map.
"""
import collections
import math
import random
import time

import numpy as np
from andopy_gui import awards, controls, friends, gl, hud, imgui, net, procgen, rumble, saves, scene, talk, touch
from procibattle import golf as G
from procibattle import voices

SPAN = 2.0                          # the painted edges' distances are kept up to this far either side (m)
CARTOON = {"parkland": "day", "links": "overcast", "desert": "day", "highland": "dawn"}
COLOURS = {  # rough, fairway, green, sand, waste
    "parkland": ((0.20, 0.37, 0.13), (0.33, 0.55, 0.20), (0.42, 0.68, 0.30), (0.90, 0.83, 0.62), (0.5, 0.45, 0.3)),
    "links": ((0.47, 0.45, 0.24), (0.42, 0.55, 0.25), (0.45, 0.66, 0.31), (0.93, 0.87, 0.70), (0.5, 0.45, 0.3)),
    "desert": ((0.36, 0.47, 0.18), (0.36, 0.58, 0.22), (0.43, 0.70, 0.32), (0.96, 0.92, 0.80), (0.78, 0.60, 0.40)),
    "highland": ((0.24, 0.38, 0.16), (0.33, 0.53, 0.22), (0.41, 0.66, 0.31), (0.86, 0.82, 0.70), (0.5, 0.45, 0.3))}
RIVALS = ["Wren", "Ode", "Tam", "Isolde", "Fenn", "Marlo", "Pip", "Greta"]
LENGTHS = {"golf": [3, 9, 18], "minigolf": [9, 18]}
KINDS = ["nobody", "person", "casual", "steady", "sharp"]
CADDIE = {
    "tee": ["Nice and easy off the tee.", "Pick your spot and swing through it.", "Mind the wind on this one."],
    "good": ["Oh, that's a lovely strike.", "Right down the middle!", "That'll do nicely."],
    "green": ["On the green! Bring the putter.", "That's on the dance floor.", "Putting from there. Well played."],
    "sand": ["In the sand. Take plenty of club.", "Bunker. We've got a rake, at least."],
    "water": ["Splash. That one's for the fish.", "Wet, I'm afraid. We'll take a drop."],
    "out": ["Out of bounds. Drop another.", "That's gone. We'll not go looking."],
    "tree": ["Timber!", "Ninety percent air, they say."],
    "birdie": ["Birdie! Beautiful golf!", "That's one under. Lovely!"],
    "eagle": ["An eagle! I don't believe it!", "What a hole! Write that one down!"],
    "ace": ["It's in! It's in! A hole in one!"],
    "par": ["Par. Solid golf.", "Steady as you like."],
    "bogey": ["We'll get it back on the next.", "Never mind. It's a long round."],
    "lip": ["Oh! Round the lip!", "So close!"]}
MOODS = {"water": "sad", "out": "sad", "birdie": "happy", "eagle": "happy", "ace": "happy", "good": "happy"}
CUPS = awards.Awards("larkmoor_links", [
    awards.Award("par", "Steady as You Like", "Make par on a golf hole", icon="confirm"),
    awards.Award("birdie", "Lark", "Make a birdie", icon="up"),
    awards.Award("eagle", "Bigger Bird", "Make an eagle or better", icon="level_up"),
    awards.Award("ace", "In One", "Hole in one at golf", icon="trophy"),
    awards.Award("aces", "Windmill Whisperer", "Ten holes in one at minigolf", icon="refresh", goal=10),
    awards.Award("sand", "Beach Day", "Hole out from a bunker", icon="treasure"),
    awards.Award("round", "Nineteenth Hole", "Finish an 18-hole round", icon="inn"),
    awards.Award("under", "In the Red", "Finish nine holes or more under par", icon="time"),
    awards.Award("themes", "Four Seasons Ticket", "Finish a round on all four kinds of course", icon="map", goal=4),
    awards.Award("sharp", "Giant Killer", "Beat a sharp rival over nine holes or more", icon="attack"),
    awards.Award("wet", "For the Fish", "Put ten balls in the water", icon="fish", goal=10),
    awards.Award("company", "Good Company", "Finish a round with friends in a room", icon="party")])
PRIORITY = {"ace": 5, "eagle": 5, "birdie": 4, "par": 3, "bogey": 3, "water": 3, "out": 3, "sand": 2, "green": 2,
            "lip": 2, "tree": 2, "good": 1, "tee": 1}

view = gl.window("Larkmoor Links")
ui = imgui.Renderer(view)
pad = touch.layer(view)
swing_btn = pad.button((0.80, 0.66, 1.0, 1.0), name="swing")
less_btn = pad.button((0.0, 0.80, 0.09, 1.0), name="less")
more_btn = pad.button((0.24, 0.80, 0.33, 1.0), name="more")
map_btn = pad.button((0.90, 0.14, 1.0, 0.28), name="map")
pause_btn = pad.button((0.92, 0.0, 1.0, 0.13), name="pause")
touched = []                        # fingers that have come down on the scene since the last frame
look = pad.drag((0.0, 0.0, 1.0, 1.0), on_down=touched.append)
ctl = controls.Controls(view, lock=False)
ctl.pads.bind({"a": ("space", "Swing"), "lb": ("down", "Shorter club"), "rb": ("up", "Longer club"),
               "y": ("m", "Map"), "b": ("backspace", "Take back"), "start": ("Escape", "Pause")})
keys, tapped = ctl.held, ctl.tapped


# --------------------------------------------------------------------------- the ground

GROUND_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
uniform mat4 view, projection;
uniform vec4 area;
out highp vec3 v_world;
out vec3 v_normal;
out highp vec2 v_uv;
void main() {
    v_world = position;
    v_normal = normal;
    v_uv = (position.xz - area.xy) / area.zw;
    gl_Position = projection * view * vec4(position, 1.0);
}
"""

GROUND_FS = """#version 300 es
precision highp float;
in highp vec3 v_world;
in vec3 v_normal;
in highp vec2 v_uv;
uniform sampler2D map_a;     // how far inside the green, the fairway, the sand and the water
uniform sampler2D map_b;     // the tee, the waste, the shade of the trees
uniform sampler2D noise;
uniform vec3 rough, fairway, green, sand, waste;
uniform vec3 light_dir, light_color, ambient, fog_color, eye;
uniform float fog_near, fog_far;
uniform vec4 cup;            // x, z, radius, the line of play
out vec4 frag;
float inside(float d) {      // a crisp edge however near
    float w = max(fwidth(d), 0.002);
    return smoothstep(0.5 - w, 0.5 + w, d);
}
void main() {
    vec4 a = texture(map_a, v_uv), b = texture(map_b, v_uv);
    vec2 p = v_world.xz;
    vec3 n1 = texture(noise, p * 0.31).rgb, n2 = texture(noise, p * 0.043).rgb, n3 = texture(noise, p * 0.0071).rgb;
    float far = distance(eye, v_world);
    float blade = (texture(noise, p * 1.9).b + texture(noise, p.yx * 0.83).b - 1.0) * clamp(1.4 - far / 16.0, 0.0, 1.0);
    float fine = clamp(1.0 - far / 60.0, 0.0, 1.0);
    vec3 c = rough * (0.72 + 0.36 * n2.r + 0.24 * n3.g) * (1.0 + (n1.r - 0.5) * 0.7 * (0.3 + 0.7 * fine));
    vec3 w = waste * (0.86 + 0.2 * n2.g + 0.12 * n3.r) * (1.0 + (n1.g - 0.5) * 0.35);
    float wa = inside(b.g + (n2.b - 0.5) * 0.5);
    c = mix(c, w, wa);
    vec2 along = vec2(sin(cup.w), cos(cup.w));
    float s = dot(p, along), t = dot(p, vec2(along.y, -along.x));
    float band = smoothstep(-0.08, 0.08, sin(t * 0.52)) * 2.0 - 1.0;
    vec3 f = fairway * (0.93 + 0.055 * band + 0.1 * n2.r) * (1.0 + (n1.r - 0.5) * 0.3 * fine);
    float fa = max(inside(a.g), inside(b.r));
    c = mix(c, f, fa);
    c = mix(c, f * 0.93, inside(a.r + 0.22) * (1.0 - inside(a.r)));               // the collar
    float check = (smoothstep(-0.12, 0.12, sin(s * 1.9)) + smoothstep(-0.12, 0.12, sin(t * 1.9))) - 1.0;
    vec3 g = green * (0.98 + 0.028 * check + 0.05 * n2.g) * (1.0 + (n1.b - 0.5) * 0.12 * fine);
    c = mix(c, g, inside(a.r));
    float sa = inside(a.b);
    float ripple = 0.5 + 0.5 * sin(dot(p, vec2(3.1, 5.3)) * 2.6 + n2.r * 9.0);
    vec3 sd = sand * (0.9 + 0.07 * ripple * fine + 0.1 * n1.g);
    sd *= mix(0.72, 1.0, smoothstep(0.5, 0.62, a.b));                             // the lip's shadow
    c = mix(c, sd, sa);
    c = mix(c, vec3(0.30, 0.27, 0.18), inside(a.a + 0.1));                        // mud by the water
    float h = distance(p, cup.xy), e = max(fwidth(h), 0.001);
    c = mix(c, vec3(0.93), 1.0 - smoothstep(cup.z * 1.12 - e, cup.z * 1.12 + e, h));
    c = mix(c, vec3(0.03), 1.0 - smoothstep(cup.z - e, cup.z + e, h));
    vec3 n = normalize(v_normal);
    n.xz += (n1.rg - 0.5) * 0.22 * fine * (1.0 - inside(a.r));
    float sun = max(dot(normalize(n), normalize(-light_dir)), 0.0) * (1.0 - 0.62 * b.b);
    c *= 1.0 + blade * mix(0.75, 0.28, inside(a.r)) * (1.0 - 0.6 * sa);
    vec3 rgb = c * (ambient * (1.0 - 0.25 * b.b) + light_color * sun);
    float fog = clamp((far - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    frag = vec4(mix(rgb, fog_color, fog * fog), 1.0);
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


class Ground:
    """A hole's land: its grid of heights as one mesh, painted by a shader from maps of how far each point is from the
    edges of the green, the fairway, the sand and the water, so that they're sharp from anywhere. Without a hole:
    a flat lawn."""

    shader = noise = None

    def __init__(self, hole=None, colours=COLOURS["parkland"]):
        self.colours = colours
        if hole is None:
            H, x0, z0 = np.full((9, 9), -0.02), -80.0, -80.0
            step, self.cup, layers = 20.0, (0.0, 0.0, -1.0, 0.0), None
        else:
            H, x0, z0, step = hole.H, hole.x0, hole.z0, G.CELL
            self.cup = (*hole.pin, G.CUP, hole.at(hole.length * 0.7)[2])
            layers = hole.layers()
        nz, nx = H.shape
        self.area = (x0, z0, (nx - 1) * step, (nz - 1) * step)
        xs, zs = x0 + np.arange(nx) * step, z0 + np.arange(nz) * step
        # beyond the hole the land goes on, level with its edge at first and then rolling away into the haze
        for d in (30.0, 90.0, 240.0, 700.0):
            H = np.pad(H, 1, mode="edge")
            xs, zs = np.concatenate([[x0 - d], xs, [xs[-1] + d]]), np.concatenate([[z0 - d], zs, [zs[-1] + d]])
            if hole is not None:
                k = min(1.0, d / 240.0)
                for edge in (H[0], H[-1], H[:, 0], H[:, -1]):
                    edge[:] = edge * (1 - 0.7 * k) + H.mean() * 0.7 * k + d * 0.012
        X, Z = np.meshgrid(xs, zs)
        gx, gz = np.gradient(H, xs, axis=1), np.gradient(H, zs, axis=0)
        n = np.stack([-gx, np.ones_like(H), -gz], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        h, w = H.shape
        a = (np.arange(h - 1)[:, None] * w + np.arange(w - 1)[None, :]).ravel()
        tris = np.stack([a, a + w + 1, a + 1, a, a + w, a + w + 1], 1)               # the rules' own triangles
        self.mesh = scene.Mesh(np.stack([X, H, Z], -1).reshape(-1, 3), n.reshape(-1, 3), indices=tris)
        self.maps = self._maps(hole, layers)
        if Ground.shader is None:
            Ground.shader = scene.Shader(GROUND_VS, GROUND_FS)
            Ground.noise = scene.Texture(noise_picture())

    def _maps(self, hole, layers):
        if hole is None:
            flat = np.zeros((2, 2, 4), np.uint8)
            return [scene.Texture(flat, mipmaps=False, repeat=False) for _ in range(2)]
        enc = lambda d: np.clip(0.5 - d / (2 * SPAN), 0, 1)  # noqa: E731
        shade = np.zeros(layers["green"].shape, np.float32)
        x0, z0 = hole.x0, hole.z0
        for t in hole.trees:                                    # the trees' shade, thrown away from the sun
            r = max(t["crown"], 0.5)
            cx, cz = t["x"] + 0.25 * t["height"], t["z"] + 0.35 * t["height"]
            i0, i1 = int((cx - r - x0) * 2), int((cx + r - x0) * 2) + 2
            j0, j1 = int((cz - r - z0) * 2), int((cz + r - z0) * 2) + 2
            if i0 < 0 or j0 < 0 or i1 > shade.shape[1] or j1 > shade.shape[0]:
                continue
            jj, ii = np.mgrid[j0:j1, i0:i1]
            d = np.hypot(ii / 2 + x0 - cx, jj / 2 + z0 - cz) / r
            shade[j0:j1, i0:i1] = np.maximum(shade[j0:j1, i0:i1], np.clip((1.05 - d) * 2.5, 0, 1))
        one = np.ones_like(shade)
        a = np.stack([enc(layers[k]) for k in ("green", "fairway", "bunker", "water")], -1)
        b = np.stack([enc(layers["tee"]), enc(layers["waste"]), shade, one], -1)
        return [scene.Texture((m[::-1] * 255).astype(np.uint8), mipmaps=False, repeat=False) for m in (a, b)]

    def draw(self, r):
        s, L = self.shader.use(), r.lights
        for name, v in (("view", r.camera.view_matrix()), ("projection", r.camera.projection_matrix(r.aspect)),
                        ("light_dir", L.sun_dir), ("light_color", L.sun), ("ambient", L.ambient),
                        ("eye", r.camera.position), ("fog_color", L.fog), ("fog_near", L.fog_near),
                        ("fog_far", L.fog_far or 1e9),
                        ("area", self.area), ("cup", self.cup), ("map_a", 0), ("map_b", 1), ("noise", 2)):
            s.set(name, v)
        for name, c in zip(("rough", "fairway", "green", "sand", "waste"), self.colours):
            s.set(name, c)
        for k, t in enumerate((*self.maps, self.noise)):
            t.bind(k)
        self.mesh.draw()
        r.resume()


class Pond:
    """Water with a pond's own outline."""

    frames = None

    def __init__(self, blob, level):
        if Pond.frames is None:
            Pond.frames = [scene.Texture(f, smooth=True, repeat=True)
                           for f in procgen.Water(1, 1, colour=(40, 92, 120)).frames]
        pts = []
        for k in range(41):                                     # out from the middle till it's past the edge
            a = math.tau * k / 40
            d, step = 0.0, 0.25
            while float(blob.d(blob.x + math.cos(a) * d, blob.z + math.sin(a) * d)) < 0.5:
                d += step
            pts.append((blob.x + math.cos(a) * d, level, blob.z + math.sin(a) * d))
        c = (blob.x, level, blob.z)
        tri = np.array([p for a, b in zip(pts, pts[1:]) for p in (c, b, a)], np.float32)
        self.mesh = scene.Mesh(tri, np.tile((0.0, 1.0, 0.0), (len(tri), 1)), tri[:, [0, 2]] / 5.0)

    def draw(self, r, t):
        r.draw(self.mesh, None, self.frames[int(t * 8) % len(self.frames)])


def dot_sheet():
    """A soft dot, a ring and an arrow head, for marks on the ground."""
    n = 64
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    x, y = (x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1
    d = np.hypot(x, y)
    out = []
    for a in (np.clip(1 - d, 0, 1) ** 1.2, np.clip(1 - np.abs(d - 0.8) / 0.12, 0, 1),
              np.clip((y + 0.95 - np.abs(x) * 2.2) * 9, 0, 1) * np.clip((0.45 + np.abs(x) - y) * 9, 0, 1),
              np.clip((0.95 - d) * 10, 0, 1)):
        im = np.full((n, n, 4), 255, np.uint8)
        im[..., 3] = (a * 255).astype(np.uint8)
        out.append(im)
    return procgen.SpriteSheet(out)


SOFT, RING, ARROW, DISC = range(4)


def knock(low, seconds, click=0.5, air=0.0):
    """A club meeting a ball: a click, a short low note, and the swish of the shaft before it."""
    t = np.arange(int(22050 * seconds)) / 22050
    rng = np.random.default_rng(int(low))
    x = np.sin(2 * np.pi * low * t) * np.exp(-t * 60) + click * rng.standard_normal(len(t)) * np.exp(-t * 420)
    x += 0.5 * np.sin(2 * np.pi * low * 2.7 * t) * np.exp(-t * 110)
    if air:
        s = np.convolve(rng.standard_normal(len(t)), np.ones(6) / 6, "same")
        x += air * s * np.exp(-((t - 0.09) / 0.05) ** 2)
    return (x / np.abs(x).max() * 15000).astype(np.int16)


class Sounds:
    def __init__(self):
        a = procgen.audio()
        mk = (lambda d: a.Sound.from_samples(d, rate=22050, channels=1)) if a is not None else lambda d: None
        self.made = {"driver": mk(knock(620, 0.3, 0.9, 0.3)), "iron": mk(knock(430, 0.25, 0.7, 0.2)),
                     "sand": mk(knock(160, 0.3, 1.4, 0.4)), "putter": mk(knock(950, 0.09, 0.4)),
                     "wall": mk(knock(300, 0.1, 0.5)), "thud": mk(knock(110, 0.12, 0.3)),
                     "cup": mk(np.concatenate([knock(720, 0.07, 0.5), knock(640, 0.06, 0.5) // 2,
                                               knock(560, 0.2, 0.4) // 3]))}

    def play(self, name, volume=0.5):
        s = self.made.get(name)
        if s is not None:
            s.play(volume=max(0.0, min(1.0, volume)))


# --------------------------------------------------------------------------- a round over the network

def numbers(xs, n, most=5000.0):
    """Whether xs is a list of n numbers, none of them silly."""
    return isinstance(xs, list) and len(xs) == n and all(
        type(x) in (int, float) and -most < x < most for x in xs)               # (a NaN is no number here either)


def sent_round(d):
    """The Round a host has sent, or None if it isn't one."""
    n = len(d["players"])
    if not (1 <= n <= 4 and d["holes"] in LENGTHS["minigolf" if d["mini"] else "golf"] and type(d["seed"]) is int
            and 0 < d["seed"] < 10000 and (d["mini"] or d["theme"] in G.THEMES) and type(d["k"]) is int
            and 0 <= d["k"] < d["holes"] and d["turn"] in range(n) and sorted(d["order"]) == list(range(n))
            and type(d["shots"]) is int and len(d["done"]) == len(d["balls"]) == n
            and all(numbers(b, 2) for b in d["balls"]) and numbers(d["strokes"], n)):
        return None
    for q in d["players"]:
        q[0] = net.clean(q[0])
        if not (q[1] is None or q[1] in G.SKILLS) or q[2] not in range(4) or \
                not numbers(q[3], d["k"] + bool(d["card"])):
            return None
    return G.Round.load(d)


class Company:
    """The others in a round over the network (game.room says there are any). own: who plays each player, by their
    number in the room; the host plays the computer's.

    What's said: the host's {"round", "own", "t"} starts one, or catches somebody up; {"next": hole}; {"own",
    "players"} when a computer takes over from somebody who has left; {"lobby"}. Whoever's turn it is:
    {"aim": [aim, club, time], "n": shots so far}, {"shot": [club, power, aim, error, time], "n"}, and once
    the ball's at rest {"fell": [how, x, z], "n"}."""

    def __init__(self, game):
        self.game = game
        self.own, self.mail = [], collections.deque(maxlen=300)
        self.fell, self.asked_t, self.aimed, self.held = None, 0.0, None, 0.0
        self.behind = set()                                     # who has to be sent the whole round (by the host)
        self.goal = None                                        # the aim of whoever we're watching

    def mine(self, i):
        """Whether player i is somebody here."""
        room = self.game.room
        if room is None:
            return self.game.round.players[i].skill is None
        return i < len(self.own) and self.own[i] == room.me

    def drives(self, i):
        """Whether this program plays player i's shots."""
        room = self.game.room
        return room is None or self.mine(i) or room.hosting and self.game.round.players[i].skill is not None

    # -- the host

    def begin(self, computers, skill):
        """The host starts a round for everybody in the room."""
        g, room = self.game, self.game.room
        people = [p for p in room.people.values() if not p.away][:4]
        names = iter(random.Random(g.seed).sample(RIVALS, len(RIVALS)))
        players = [G.Player(p.name, None, n) for n, p in enumerate(people)]
        while len(players) < 4 and computers > 0:
            players.append(G.Player(next(names), skill, len(players)))
            computers -= 1
        self.own = [p.id for p in people] + [-1] * (len(players) - len(people))
        room.lock()
        self.mail.clear()
        r = G.Round(g.make_course(), players)
        self.tell_all(None, r)
        g.begin(r)

    def tell_all(self, to=None, r=None):
        r = r or self.game.round
        self.game.room.send({"round": r.save(), "own": self.own, "t": r.t}, to=to)

    def catch_up(self):
        """Between shots, whoever has missed something gets it all again."""
        for who in self.behind:
            if who in self.game.room.people:
                self.tell_all(who)
        self.behind.clear()

    # -- whose shot it is

    def show_aim(self):
        """The others see where we're aiming."""
        g = self.game
        what = [round(g.aim, 4), g.club]
        if g.room is not None and (g.t > self.asked_t + 1.5 or what != self.aimed and g.t > self.asked_t + 0.08):
            self.asked_t, self.aimed = g.t, what
            g.room.send({"aim": what + [round(g.round.t, 3)], "n": g.round.shots}, key="aim")

    def watch(self, dt):
        """Somebody else is choosing a shot."""
        g = self.game
        look.take()
        if self.goal is not None:
            turn = (self.goal - g.aim + math.pi) % math.tau - math.pi
            g.aim += turn * min(1.0, dt * 8)

    def rested(self, dt):
        """The ball of somebody else's shot has stopped here: how did it end for them?"""
        g, r = self.game, self.game.round
        if self.fell is not None and self.fell[0] == r.shots:
            r.settle(*self.fell[1])
            self.fell = None
            return
        self.held += dt
        who = self.own[r.turn]
        p = g.room.people.get(who) if g.room is not None else None
        if g.room is None or g.room.hosting and (p is None or p.away or self.held > 6.0):
            r.settle(*r.outcome())                              # (they can't say: it's as we saw it)
            if g.room is not None:
                g.room.send({"fell": list(r.fell), "n": r.shots})
                self.behind.add(who)

    # -- what the others say

    def listen(self):
        g = self.game
        room = g.room
        if room is None:
            return
        for what, who, msg in room.events():
            name = room.people[who].name if who in room.people else "Somebody"
            if what == "msg" and isinstance(msg, dict):
                if who == 0 and "round" in msg:
                    self.mail.clear()                           # (whatever came before is in it)
                if "aim" in msg:
                    self.see_aim(who, msg)
                else:
                    self.mail.append((who, msg))
            elif what == "back" and room.hosting:
                g.say(f"{name} is back")
                self.behind.add(who)
                if g.state in ("intro", "aim", "card"):         # (or else between shots)
                    self.catch_up()
            elif what == "away":
                g.say("The connection dropped. Trying again..." if who == room.me else f"{name} has dropped out", 4.0)
            elif what == "left" and room.hosting:
                self.stand_in(who)
            elif what == "closed" and g.state != "title":
                g.stop()
                g.state = "lobby"                               # (it says why)
                self.mail.clear()
                return
        while self.mail:
            try:
                if not self.take(*self.mail[0]):
                    return                                      # (its time hasn't come)
            except (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError):
                pass                                            # (nonsense)
            if self.mail:
                self.mail.popleft()

    def see_aim(self, who, msg):
        r = self.game.round
        if self.game.state in ("aim", "intro") and r and who in (0, self.own[r.turn]) and not self.drives(r.turn) \
                and msg.get("n") == r.shots and isinstance(msg["aim"], list) and len(msg["aim"]) == 3:
            aim, club, t = msg["aim"]
            if numbers([aim, t], 2, 1e6) and club in G.CLUBS:
                self.goal, self.game.club = aim, club if club in r.clubs() else self.game.club
                if abs(r.t - t) > 0.15:                         # (the windmill stands as they see it)
                    r.t = float(t)

    def take(self, who, msg):
        """Does what somebody said. False if it's too soon for it."""
        g, r = self.game, self.game.round
        if "round" in msg:
            new = sent_round(msg["round"]) if who == 0 and not g.room.hosting else None
            own = msg["own"]
            if new is not None and len(own) == len(new.players) and all(type(k) is int for k in own):
                self.own, self.fell, self.goal = own, None, None
                new.t = float(msg["t"]) if numbers([msg["t"]], 1, 1e6) else 0.0
                g.begin(new)
            return True
        if who == 0 and "lobby" in msg:
            g.stop()
            g.state = "lobby"
            return True
        if r is None or g.state in ("loading", "lobby", "title", "end"):
            return g.state != "loading"
        if who == 0 and "players" in msg:
            for k, (i, name, skill) in enumerate(zip(msg["own"], msg["players"], msg["skills"])):
                if type(i) is int and (skill is None or skill in G.SKILLS) and k < len(r.players):
                    self.own[k], r.players[k].name, r.players[k].skill = i, net.clean(name), skill
            return True
        if who == 0 and "next" in msg:
            if g.state != "card":
                return msg["next"] != r.k
            if msg["next"] == r.k:
                g.next_hole()
            return True
        if "n" not in msg or type(msg["n"]) is not int or not 0 <= msg["n"] - r.shots <= 2:
            return True                                         # (that's past, or never was)
        if "shot" in msg:
            if g.state == "intro" and msg["n"] == r.shots:
                g.my_turn()
            if g.state != "aim" or msg["n"] != r.shots:
                return False
            club, power, aim, error, t = msg["shot"]
            if who in (0, self.own[r.turn]) and not self.drives(r.turn) and club in r.clubs() \
                    and numbers([power, aim, error, t], 4, 1e6) and 0 <= power <= 1.1 and abs(error) <= 1:
                r.t, g.club, self.goal, self.held = float(t), club, None, 0.0
                g.swing(power, error, aim)
            return True
        if "fell" in msg:
            if g.state == "aim" and msg["n"] <= r.shots:
                return True
            if msg["n"] != r.shots + (g.state == "swing"):
                return False
            how, x, z = msg["fell"]
            x0, z0, x1, z1 = r.hole.bounds
            if who in (0, self.own[g.was_turn if g.state == "moving" else r.turn]) and numbers([x, z], 2) and \
                    how in ("rest", "holed", "water", "out") and x0 - 60 < x < x1 + 60 and z0 - 60 < z < z1 + 60:
                self.fell = (msg["n"], (how, float(x), float(z)))
            return True
        return True

    def stand_in(self, who):
        """Somebody has left for good: a computer plays on for them."""
        g, r = self.game, self.game.round
        if r is None or who not in self.own or g.state in ("title", "lobby", "end"):
            return
        k = self.own.index(who)
        g.say(f"{r.players[k].name} has left. A computer plays on.", 4.0)
        self.own[k] = -1
        r.players[k].skill = "steady"
        g.room.send({"own": self.own, "players": [p.name for p in r.players], "skills": [p.skill for p in r.players]})
        if g.state == "aim" and r.turn == k:
            g.my_turn()


# --------------------------------------------------------------------------- the game

class Game:
    def __init__(self):
        self.state = "title"            # title, setup, records, loading, intro, aim, swing, moving, card, end, paused
        self.slot = saves.Slot("larkmoor_links")
        self.book = saves.Slot("larkmoor_links_records")
        self.records = self.book.read() or {}
        self.kind, self.theme, self.holes, self.seed = "golf", "parkland", 9, random.randrange(1, 1000)
        self.who = ["person", "steady", "nobody", "nobody"]
        self.easy, self.speak = False, True
        self.cam = scene.Camera(fov=50, near=0.1, far=900)
        self.eye, self.at = np.zeros(3), np.zeros(3)
        self.t = 0.0
        self.round = self.loader = self.sounds = self.sheet = self.caddie = self.tune = None
        self.radio = talk.Radio(gap=10.0, priority=PRIORITY)
        self.models, self.golfers = {}, {}
        self.club, self.aim, self.meter = "putter", 0.0, None
        self.meter_t, self.power, self.map = 0.0, 0.0, False
        self.msg, self.msg_t = "", 0.0
        self.path, self.path_key, self.trail = [], None, []
        self.brain = self.shot = None
        self.was_turn = 0
        self.resume_to = "aim"
        self.lobby = net.Lobby("larkmoor/1", "Larkmoor Links", 4, self.house_rules)
        self.company = Company(self)
        self.computers, self.skill, self.asked = 0, "steady", False     # asked: the menu is up over a shared round
        self.laid = None                                        # which hole the scenery is of

    @property
    def room(self):
        return self.lobby.room

    def make_course(self):
        return G.mini_course(self.seed, self.holes) if self.kind == "minigolf" else \
            G.course(self.seed, self.theme, self.holes)

    # -- starting

    def begin(self, r):
        self.round, self.asked = r, False
        if self.caddie is None:
            self.caddie = voices.Barks(voices.voice("man", 11), voices.Language(11, style="soft"), CADDIE,
                                       False, MOODS, 11)
        self.load()

    def new_round(self):
        names = iter(random.Random(self.seed).sample(RIVALS, len(RIVALS)))
        players, people = [], 0
        for n, k in enumerate(self.who):
            if k == "person":
                people += 1
                players.append(G.Player(f"Player {people}" if self.who.count("person") > 1 else "You", None, n))
            elif k != "nobody":
                players.append(G.Player(next(names), k, n))
        self.begin(G.Round(self.make_course(), players or [G.Player("You")]))

    def load(self):
        r = self.round
        this = (r.mini, r.course.seed, "" if r.mini else r.course.theme, r.k)
        if this == self.laid:                                   # (caught up with the others on the same hole)
            return self.arrive()
        self.laid = None
        what = G.MINI_NAMES[r.course.theme[r.k]] if r.mini else G.THEME_NAMES[r.course.theme]
        self.loader = procgen.Loader(self.build(), f"Hole {r.k + 1}: {what}")
        self.state = "loading"

    def build(self):
        """Makes the hole a step at a time: a generator for procgen.Loader."""
        r = self.round
        hole = r.hole
        yield 0.0, "Mowing the greens"
        if self.sounds is None:
            self.sounds, self.sheet = Sounds(), dot_sheet()
            self.fx = procgen.Effects()
        for v in ("ball", "flagstick", "driver", "iron", "wedge", "putter"):
            if v not in self.models:
                self.models[v] = procgen.Rig(procgen.build("golf/gear", v))
        self.ponds, self.woods, self.lane = [], [], None
        if r.mini:
            yield 0.2, "Painting the windmill"
            self.sky = procgen.Sky("day", 2)
            self.ground = Ground()
            self.lane = procgen.Rig(procgen.build("golf/minigolf", hole.kind, hole.seed))
            yield from self.garden(hole)
        else:
            theme = r.course.theme
            self.sky = procgen.Sky(CARTOON[theme], 5)
            yield 0.15, "Shaping the land"
            self.ground = Ground(hole, COLOURS[theme])
            self.ponds = [Pond(b, level) for b, level in hole.waters]
            yield 0.4, "Planting the trees"
            kinds = {}
            for t in hole.trees:                                # a mesh for each kind on each stretch of the hole
                kinds.setdefault((t["asset"], t["variant"], t["id"] % 2, int(t["z"] // 90)), []).append(t)
            for n, ((asset, variant, seed, _), ts) in enumerate(sorted(kinds.items())):
                if n % 3 == 0:
                    yield 0.4 + 0.4 * n / len(kinds), "Planting the trees"
                self.woods.append(procgen.Static.copies(procgen.build(asset, variant, seed), [
                    scene.translate(t["x"], t["y"] - 0.08, t["z"]) @ scene.rotate_y(t["yaw"]) @ scene.scale(t["size"])
                    for t in ts]))
            yield 0.85, "Setting up the tee"
            marker = procgen.build("golf/gear", "tee_marker", 1)
            tee = [(marker, scene.translate(x, hole.height(x, 0.6), 0.6)) for x in (-2.4, 2.4)]
            for asset, variant, x, z, yaw in (("golf/gear", "bench", 7.5, -3.0, 90.0),
                                              ("golf/gear", "ball_washer", 6.6, 1.0, 0.0),
                                              ("golf/vehicle", "cart", 9.0, -8.5, 30.0)):
                tee.append((procgen.build(asset, variant, 2), procgen.yaw_matrix(x, hole.height(x, z), z, yaw)))
            if r.k == 0:
                x, z = -24.0, hole.bounds[1] - 8.0
                tee.append((procgen.build("golf/building", "clubhouse"),
                            procgen.yaw_matrix(x, hole.height(x, z) - 0.1, z, 20.0)))
            self.woods.append(procgen.Static.merge(tee))
            yield 0.92, "Finding the players"
            for p in r.players:
                if p.look not in self.golfers:
                    kinds = ("golf_address", "golf_swing", "golf_putt", "idle")
                    m = procgen.build("characters/modern", "golfer", 3 + p.look * 5 + r.course.seed % 5)
                    self.golfers[p.look] = procgen.Rig(m, clips=procgen.clips(m, kinds))
                yield 0.95, "Finding the players"
        for name in ("splash", "crowd_cheer", "ui_click", "rock_break"):
            procgen.sound(name)
        self.laid = (r.mini, r.course.seed, "" if r.mini else r.course.theme, r.k)
        yield 1.0, "Ready"

    def garden(self, hole):
        """Flowers and trees round a minigolf hole."""
        rng = random.Random(hole.seed)
        x0, z0, x1, z1 = hole.bounds
        plants = (("forest/tree", "blossom", 5.5, 1.0), ("forest/bush", "flowering", 1.7, 0.8),
                  ("forest/bush", "round", 1.6, 0.8), ("forest/tree", "maple", 8.0, 0.9),
                  ("forest/plant", "wildflowers", 1.0, 1.0), ("forest/plant", "grass", 0.8, 1.0))
        for n, (asset, variant, off, size) in enumerate(plants):
            yield 0.4 + 0.08 * n, "Planting the flowers"
            at = []
            for _ in range(10 if off > 3 else 34):
                side, reach = rng.randrange(4), rng.uniform(off, off + (16 if off > 3 else 7))
                u, v = rng.uniform(x0 - reach, x1 + reach), rng.uniform(z0 - reach, z1 + reach)
                x, z = ((x0 - reach, v), (x1 + reach, v), (u, z1 + reach), (u, z0 - reach))[side]
                if z < z0 + 1:                                  # nothing behind the tee, where you look from
                    continue
                at.append(scene.translate(x, -0.03, z) @ scene.rotate_y(rng.uniform(0, 360))
                          @ scene.scale(size * rng.uniform(0.8, 1.2)))
            self.woods.append(procgen.Static.copies(procgen.build(asset, variant), at))
        hut = [(procgen.build("golf/building", "halfway_hut"), procgen.yaw_matrix(x1 + 5.0, -0.05, z1 + 4.0, 215.0)),
               (procgen.build("golf/gear", "bench"), procgen.yaw_matrix(x0 - 2.0, 0.0, z0 + 2.0, 90.0))]
        self.woods.append(procgen.Static.merge(hut))

    def arrive(self):
        """The hole is ready: fly over it, unless there's nothing to see."""
        r = self.round
        r.pop_events()
        self.trail, self.meter, self.map, self.brain, self.shot = [], None, False, None, None
        if self.tune is None:
            self.tune = procgen.Music("village", 4, volume=0.18)
        self.fly_t = 0.0
        fresh = not any(r.strokes) and r.state == "aim"
        self.state = "intro" if fresh and not r.mini else "aim"
        name = G.MINI_NAMES[r.hole.kind] if r.mini else f"{r.hole.length:.0f} m"
        self.say(f"Hole {r.k + 1}: {name}, par {r.par}", 4.5)
        if r.state == "card":
            self.state = "card"
        elif self.state == "aim":
            self.my_turn(True)

    def my_turn(self, cut=False):
        """The next shot is set up: a club, an aim at the pin, and the camera behind the ball."""
        r = self.round
        self.state, self.meter, self.map = "aim", None, False
        self.club, self.path_key = r.suggest(), None
        self.aim = r.bearing()
        if not r.mini and r.distance() > r.reach(self.club) * 1.15 and self.club != "putter":
            s = float(r.hole.off_line(r.ball.x, r.ball.z)[0]) + r.reach(self.club)
            x, z, _ = r.hole.at(s)
            self.aim = G.heading(r.ball.x, r.ball.z, x, z)
        elif r.mini and len(r.hole.path) > 1 and r.strokes[r.turn] == 0:
            self.aim = 0.0
        self.trail, self.turned = [], self.t
        self.brain = G.think(r) if r.player.skill and self.company.drives(r.turn) else None
        self.shot = self.company.goal = self.company.aimed = None
        self.keep()
        if len(r.players) > 1:
            self.say(f"{r.player.name}: stroke {r.strokes[r.turn] + 1}", 2.2)
        look.take()
        if cut:
            self.eye, self.at = self.behind()

    def keep(self):
        """The round is saved between shots; one with others in a room is brought up to date instead."""
        r = self.round
        if self.room is None:
            self.slot.write(r.save(), f"hole {r.k + 1} of {len(r.course)}")
        elif self.room.hosting:
            self.company.catch_up()

    def say(self, text, seconds=2.5):
        self.msg, self.msg_t = text, seconds

    def talk(self, event):
        self.radio.mode = "speak" if self.speak else "text"
        self.radio.say(self.caddie, event, "Caddie", PRIORITY[event] >= 4)

    def stop(self):
        self.radio.stop()
        if self.tune is not None:
            self.tune.stop()
            self.tune = None

    # -- playing

    def clubs(self):
        return self.round.clubs()

    def change_club(self, by):
        have = self.clubs()
        i = have.index(self.club) if self.club in have else 0
        new = have[max(0, min(len(have) - 1, i + by))]
        if new != self.club:
            self.club = new
            procgen.play("ui_click", 0.3)

    def play_aim(self, f, dt):
        r = self.round
        if not self.company.drives(r.turn):
            return self.company.watch(dt)
        self.company.show_aim()
        if r.player.skill:
            return self.think()
        if self.asked:
            look.take()
            return
        press = "space" in tapped or "return" in tapped or swing_btn.pressed
        if self.meter is None:
            dx, _ = look.take()
            fine = 0.25 if self.club == "putter" else 0.5
            slow = 0.2 if "shift_l" in keys or "shift_r" in keys else 1.0
            pads = ctl.pads
            side = ("right" in keys or "d" in keys) - ("left" in keys or "a" in keys)
            if pads.active:
                sx = pads.state.stick("l")[0]
                side = sx * abs(sx) if abs(sx) > 0.05 else side
            if pads.active or not ctl.touch or side:
                self.aim -= side * slow * fine * dt * 1.6
            self.aim -= dx / max(f.width, 1) * fine * 2.2
            up = ("up" in tapped or "w" in tapped or more_btn.pressed) + max(0.0, ctl.wheel)
            down = ("down" in tapped or "s" in tapped or less_btn.pressed) + max(0.0, -ctl.wheel)
            if up or down:
                self.change_club(-1 if up else 1)
            if "m" in tapped or map_btn.pressed:
                self.map = not self.map
            if press:
                self.meter, self.meter_t, self.power, self.map = "power", 0.0, 0.0, False
            return
        look.take()
        if "backspace" in tapped:
            self.meter = None
            return
        self.meter_t += dt
        rate = 0.85 if self.club != "putter" else 0.65
        if self.meter == "power":
            k = self.meter_t * rate
            self.power = k if k < 1 else 2 - k
            if k >= 2:
                self.meter = None                               # let it go by: no shot
            elif press and self.power > 0.02:
                if self.easy or self.club == "putter":
                    self.swing(self.power, 0.0)
                else:
                    self.meter, self.mark = "line", self.power
        else:
            self.mark -= dt * rate * 1.15
            if press or self.mark < -0.14:
                off = self.mark / 0.14
                self.swing(self.power, 0.0 if abs(off) < 0.12 else max(-1.0, min(1.0, off)))

    def think(self):
        """Another player's turn: a few milliseconds of planning each frame, then their shot."""
        r = self.round
        if self.shot is None:
            end = 0.006 + time.perf_counter()
            try:
                while time.perf_counter() < end:
                    next(self.brain)
            except StopIteration as e:
                self.shot = e.value
                self.club = self.shot["club"]
        else:
            turn = (self.shot["aim"] - self.aim + math.pi) % math.tau - math.pi
            self.aim += turn * 0.12
            if r.mini:
                at, beat = self.shot["at"], self.shot["beat"]
                late = r.t - at if not beat else (r.t - at) % beat
                if r.t >= at and self.t - self.turned > 1.2 and (not beat or late < 0.03):
                    self.swing(self.shot["power"], 0.0, self.shot["aim"])
            elif self.t - self.turned > 1.6 and abs(turn) < 0.02:
                self.swing(self.shot["power"], self.shot.get("error", 0.0), self.shot["aim"])

    def swing(self, power, error, aim=None):
        self.hit = (self.club, power, self.aim if aim is None else aim, error)
        if self.room is not None and self.company.drives(self.round.turn):
            self.room.send({"shot": list(self.hit) + [self.round.t], "n": self.round.shots})
        self.aim = self.hit[2]
        self.stood = _Spot(self.round.ball.x, self.round.ball.y, self.round.ball.z)
        self.meter, self.state, self.swing_t = None, "swing", 0.0
        if self.round.mini:
            self.strike()

    def swing_clip(self):
        g = self.golfers[self.round.player.look]
        name = "golf_putt" if self.club == "putter" else "golf_swing"
        return g, name, g.clips[name]

    def strike(self):
        """The club meets the ball."""
        r = self.round
        club, power, aim, error = self.hit
        self.was_turn = r.turn
        lie, p = r.lie(), (r.ball.x, r.ball.y, r.ball.z)
        r.hold, r.fell = not self.company.drives(r.turn), None
        r.strike(club, power, aim, error)
        self.state, self.trail, self.from_d = "moving", [p], r.distance()
        name = "putter" if club == "putter" else "sand" if lie == "bunker" else \
            "driver" if G.CLUBS[club][1] < 15 else "iron"
        self.sounds.play(name, 0.25 + 0.6 * power)
        self.lie = lie
        if self.company.mine(self.was_turn):
            rumble.play("tap" if club == "putter" else "strike", 0.35 + 0.65 * power)
        if club != "putter":
            what, colour = ("dust", (0.95, 0.88, 0.65, 0.9)) if lie == "bunker" else ("dust", (0.45, 0.55, 0.3, 0.6))
            self.fx.spawn(what, p, 1.6 if lie == "bunker" else 0.8, color=colour, speed=1.5)
        self.true = abs(error) < 0.2 and power > 0.6 and club != "putter"
        self.fly = np.array([math.sin(aim), math.cos(aim)])

    def event(self, e):
        b = self.round.balls[self.was_turn]
        kind = e[0]
        if kind == "bounce":
            if e[1] == "bunker":
                self.fx.spawn("dust", (b.x, b.y, b.z), 1.4, color=(0.95, 0.88, 0.65, 0.9))
                self.talk("sand")
            self.sounds.play("thud", min(0.5, e[2] * 0.02))
        elif kind == "wall":
            self.sounds.play("wall", min(0.7, 0.1 + e[1] * 0.15))
        elif kind in ("tree", "leaves"):
            procgen.play("rock_break" if kind == "tree" else "footstep_grass", 0.4)
            self.talk("tree")
        elif kind == "splash":
            procgen.play("splash", 0.6)
            self.fx.spawn("splash", (b.x, b.y + 0.4, b.z), 2.5)
            if self.company.mine(self.was_turn):
                CUPS.add("wet")
        elif kind == "drop":
            self.say(("In the water" if e[1] == "water" else "Out of bounds") + ": a stroke and a drop", 3.0)
            self.talk(e[1])
        elif kind == "lip":
            self.talk("lip")
        elif kind in ("holed", "gave_up"):
            self.result(kind, e[1])

    def result(self, kind, n):
        """Someone has finished the hole."""
        who = "" if len(self.round.players) == 1 else f"{self.round.players[self.was_turn].name}: "
        if kind == "gave_up":
            self.say(f"{who}picked up at {n}", 3.0)
            return self.talk("bogey")
        self.sounds.play("cup", 0.8)
        r = self.round
        if self.company.mine(self.was_turn):
            rumble.play("success" if n < r.par or n == 1 else "tap")
            if r.mini:
                CUPS.add("aces", n == 1)
            else:
                for name, got in (("par", n <= r.par), ("birdie", n < r.par), ("eagle", n < r.par - 1),
                                  ("ace", n == 1), ("sand", self.lie == "bunker")):
                    if got:
                        CUPS.unlock(name)
        self.say(f"{who}{G.score_name(n, self.round.par)}!", 3.0)
        under = self.round.par - n
        self.talk("ace" if n == 1 else "eagle" if under > 1 else "birdie" if under == 1 else
                  "par" if under == 0 else "bogey")
        if under > 0 or n == 1:
            procgen.play("crowd_cheer", 0.5)

    def play_moving(self, f, dt):
        r = self.round
        ball = r.balls[self.was_turn]
        quick = "space" in keys or swing_btn.held
        if r.state == "moving":
            for _ in range(3 if quick and not r.mini and self.t - self.turned > 1.0 and ball.air > 1.0 else 1):
                r.step(dt)
            self.trail.append((ball.x, ball.y, ball.z))
            if r.fell is not None and self.room is not None:    # our own ball, at rest
                self.room.send({"fell": list(r.fell), "n": r.shots})
        if r.state == "held":
            self.company.rested(dt)
        self.wait = 0.0 if r.state in ("moving", "held") else self.wait + dt
        for e in r.pop_events():
            if e[0] not in ("strike", "turn", "hole", "over"):
                self.event(e)
        if self.wait > (1.9 if self.msg_t > 0.8 else 1.1) or (self.wait > 0.3 and quick):
            if self.true and ball.state == "rest" and ball.lie in ("fairway", "green"):
                self.talk("green" if ball.lie == "green" else "good")
            if r.state == "card":
                self.state = "card"
                self.keep()
            else:
                self.my_turn()

    def next_hole(self):
        r = self.round
        if self.room is not None and self.room.hosting:
            self.company.catch_up()
            self.room.send({"next": r.k})
        r.next_hole()
        if r.state == "over":
            self.finish()
        else:
            self.load()

    def finish(self):
        """The round is over: the best of the people here goes in the book."""
        r = self.round
        if self.room is None:
            self.slot.clear()
        elif len(self.room.people) > 1:
            CUPS.unlock("company")
        self.stop()
        key = f"{'minigolf' if r.mini else G.THEME_NAMES[r.course.theme]}, {len(r.course)} holes"
        self.place = None
        for i, p in enumerate(r.players):
            if self.company.mine(i):
                self.trophies(r, i)
                table = self.records.setdefault(key, [])
                entry = [r.to_par(i), p.name, r.course.seed]
                table.append(entry)
                table.sort(key=lambda e: e[0])
                del table[5:]
                if entry is table[0]:
                    self.place = p.name
        self.book.write(self.records)
        if self.place:
            procgen.play("crowd_cheer", 0.6)
        self.state = "end"

    def trophies(self, r, i):
        """The achievements a finished round can bring player i."""
        n = len(r.course)
        if n >= 18:
            CUPS.unlock("round")
        if n >= 9 and r.to_par(i) < 0:
            CUPS.unlock("under")
        if not r.mini:
            CUPS.collect("themes", r.course.theme)
        if n >= 9 and any(p.skill == "sharp" and r.to_par(k) > r.to_par(i) for k, p in enumerate(r.players)):
            CUPS.unlock("sharp")

    # -- the camera

    def behind(self):
        """Where to stand to look along the shot: (eye, target)."""
        r, b = self.round, self.round.ball
        s, c = math.sin(self.aim), math.cos(self.aim)
        if r.mini:
            back, up, on = 2.3, 1.55, 1.6
        elif self.club == "putter":
            back, up, on = 2.6 + min(2.5, r.distance() * 0.12), 1.25 + min(1.0, r.distance() * 0.05), 3.0
        else:
            back, up, on = 4.6, 1.75, 14.0
        eye = np.array((b.x - s * back - c * 0.25, b.y + up, b.z - c * back + s * 0.25))
        if not r.mini:
            eye[1] = max(eye[1], r.hole.height(eye[0], eye[2]) + 0.8)
        y = b.y + (0.1 if r.mini or self.club == "putter" else 1.1)
        return eye, np.array((b.x + s * on, y, b.z + c * on))

    def camera(self, f, dt):
        r, hole = self.round, self.round.hole
        b = r.balls[self.was_turn] if self.state == "moving" else r.ball
        ease, fov = 5.0, 50.0
        if self.state == "intro":                               # from behind the green, back down the hole to the tee
            k = min(1.0, self.fly_t / (3.0 + hole.length / 110))
            k = k * k * (3 - 2 * k)
            x, z, a = hole.at(hole.length * (1 - k) + 6)
            eye0, at0 = self.behind()
            up = 5.0 + 20 * math.sin(math.pi * min(1.0, k * 0.9 + 0.12))
            eye = np.array((x - math.sin(a) * 26, max(hole.height(x, z), 0.0) + up, z - math.cos(a) * 26))
            at = np.array((x + math.sin(a) * 14, hole.height(x, z) + 1.0, z + math.cos(a) * 14))
            mix = max(0.0, (k - 0.85) / 0.15)
            self.eye, self.at = eye * (1 - mix) + eye0 * mix, at * (1 - mix) + at0 * mix
        elif self.map and self.state == "aim":                  # from above, the way you're going up the screen
            x0, z0, x1, z1 = hole.bounds
            if r.mini:
                mid = np.array(((x0 + x1) / 2, 0.0, (z0 + z1) / 2))
                size = max((x1 - x0) / max(0.6, f.aspect), z1 - z0) + 3
            else:
                mid = np.array(((b.x + hole.pin[0]) / 2, 0.0, (b.z + hole.pin[1]) / 2))
                size = max(30.0, r.distance() * 1.3)
            up = size * 1.12
            eye, at, ease = mid + np.array((0, up, -up * 0.16)), mid, 6.0
            if not r.mini:
                a = r.bearing()
                eye = mid + np.array((-math.sin(a) * up * 0.2, up, -math.cos(a) * up * 0.2))
            self.eye += (eye - self.eye) * min(1, dt * ease)
            self.at += (at - self.at) * min(1, dt * ease)
        elif self.state == "moving" and not r.mini and self.hit[0] != "putter":
            p = np.array((b.x, b.y, b.z))
            if b.air > 0.35 or b.state != "air":
                v = np.array((b.vx, b.vz))
                if np.hypot(*v) > 1.0:
                    self.fly += (v / np.hypot(*v) - self.fly) * min(1, dt * 1.5)
                near = b.state != "air"
                back, up = (7.0, 3.2) if near else (13.0, 3.5)
                eye = p - np.array((self.fly[0] * back, -up, self.fly[1] * back))
                eye[1] = max(eye[1], hole.height(eye[0], eye[2]) + 1.6)
                ease = 2.6
                self.eye += (eye - self.eye) * min(1, dt * ease)
            self.at += (p - self.at) * min(1, dt * 9.0)
        elif self.state == "moving" and r.mini:
            p = np.array((b.x, b.y, b.z))
            v = np.array((b.vx, b.vz))
            if np.hypot(*v) > 0.8:
                self.fly += (v / np.hypot(*v) - self.fly) * min(1, dt * 1.2)
            eye = p + np.array((-self.fly[0] * 2.6, 2.3, -self.fly[1] * 2.6))
            self.eye += (eye - self.eye) * min(1, dt * 2.5)
            self.at += (p - self.at) * min(1, dt * 7.0)
        elif self.state == "moving":
            p = np.array((b.x, b.y, b.z))
            self.at += (p - self.at) * min(1, dt * 4.0)
            eye = np.array((hole.pin[0], 0, hole.pin[1])) - self.at
            eye = self.at - eye / max(1.0, np.linalg.norm(eye[[0, 2]])) * 2.4
            eye[1] = b.y + 1.3
            if self.t - self.turned > 1.0:
                self.eye += (eye - self.eye) * min(1, dt * 1.2)
        elif self.state in ("aim", "swing", "paused", "card"):
            eye, at = self.behind()
            self.eye += (eye - self.eye) * min(1, dt * ease)
            self.at += (at - self.at) * min(1, dt * ease)
        self.cam.position, self.cam.target = self.eye.astype(np.float32), self.at.astype(np.float32)
        self.cam.fov = fov + (16 if f.height > f.width else 0)
        self.cam.near = 0.05 if r.mini else 0.15

    # -- drawing

    def flat(self, r, points, sizes, frame, colours, ahead=(0.0, 1.0)):
        """Marks lying on the ground: at points (x, y, z), half sizes, pointing `ahead` (dx, dz)."""
        p = np.asarray(points, np.float32).reshape(-1, 3)
        if not len(p):
            return
        n = len(p)
        s = np.broadcast_to(np.asarray(sizes, np.float32).reshape(-1, 1), (n, 1))
        a = np.broadcast_to(np.asarray(ahead, np.float32).reshape(-1, 2), (n, 2))
        a = a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-6)
        zero = np.zeros((n, 1), np.float32)
        up = np.concatenate([a[:, :1], zero, a[:, 1:]], 1) * s
        side = np.concatenate([-a[:, 1:], zero, a[:, :1]], 1) * s
        r.quads(self.sheet, np.stack([p - up - side, p - up + side, p + up + side, p + up - side], 1), frame, colours)

    def slopes(self, r):
        """Arrows that creep downhill round the ball and the pin: the steeper, the longer and the redder."""
        R = self.round
        hole, b = R.hole, R.ball
        mx, mz = (b.x + hole.pin[0]) / 2, (b.z + hole.pin[1]) / 2
        reach = min(11.0, R.distance() / 2 + 2.5)
        pts, colours, ways, sizes = [], [], [], []
        n = int(reach) + 1
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                x, z = round(mx) + i, round(mz) + j
                if (x - mx) ** 2 + (z - mz) ** 2 > reach ** 2 or hole.lie(x, z) != "green":
                    continue
                gx, gz = hole.slope(x, z)
                g = math.hypot(gx, gz)
                k = (self.t * 0.55 + (x * 7 + z * 3) * 0.13) % 1.0
                d = k * min(1.0, g * 28)
                x, z = x - gx / (g + 1e-6) * d, z - gz / (g + 1e-6) * d
                pts.append((x, hole.height(x, z) + 0.02, z))
                hot = min(1.0, g / 0.045)
                colours.append((0.1 + 0.9 * hot, 0.25 + 0.1 * hot, 0.85 - 0.8 * hot, 0.8 * math.sin(math.pi * k)))
                ways.append((-gx, -gz))
                sizes.append(0.09 + 0.09 * hot)
        if pts:
            self.flat(r, pts, sizes, ARROW, colours, ways)

    def plan_marks(self, r):
        """The shot as it would go: a line for a putt, and where a full shot would come down."""
        R = self.round
        if not self.company.mine(R.turn) or self.state != "aim":
            return
        power = self.power if self.meter == "power" else 1.0
        if self.meter == "line":
            power = self.power
        key = (self.club, round(self.aim, 4), round(power, 2) if self.club != "putter" else 0, R.shots,
               round(R.t, 1) if R.mini else 0)
        if key != self.path_key:
            self.path_key = key
            p = 0.55 if self.club == "putter" and R.mini else power
            self.path = R.preview(self.club, max(p, 0.05), self.aim, self.easy)
        s, c = math.sin(self.aim), math.cos(self.aim)
        if self.club == "putter":
            pts, last, run = [], self.path[0], 0.0
            for p in self.path[1:]:
                run += math.dist(p, last)
                last = p
                if run > (2.6 if R.mini else 3.2):
                    break
                pts.append((p[0], p[1] + 0.012, p[2]))
            fade = [(1, 1, 1, a) for a in np.linspace(0.95, 0.1, max(1, len(pts)))]
            self.flat(r, pts, 0.018 if R.mini else 0.03, DISC, fade)
            if self.club == "putter" and not R.mini:
                d = R.reach() * (self.power if self.meter else 0.0)
                if d:
                    x, z = R.ball.x + s * d, R.ball.z + c * d
                    self.flat(r, [(x, R.hole.height(x, z) + 0.02, z)], 0.12, RING, (1, 0.9, 0.3, 0.9))
            return
        x, y, z = self.path[-1]
        size = 1.2 + R.distance() * 0.012
        self.flat(r, [(x, y + 0.15, z)], size, RING, (1, 1, 1, 0.9))
        self.flat(r, [(x, y + 0.15, z)], size * 0.3, DISC, (1, 0.9, 0.3, 0.9))
        pts = [(p[0], p[1], p[2]) for p in self.path[3::5]]
        far = [0.012 * math.dist(p, self.eye) * 0.35 + 0.02 for p in pts]
        r.sprites(self.sheet, np.array(pts, np.float32), np.array(far, np.float32), DISC, (1, 1, 1, 0.55))

    def draw_ball(self, r, b, who, mine):
        if b.state == "holed" and not mine:
            return
        d = math.dist((b.x, b.y, b.z), self.eye)
        size = max(1.0, d * (0.055 if self.round.mini else 0.085))                  # never too small to see
        y = b.y
        if b.state != "holed":
            ground = self.round.hole.height(b.x, b.z)
            wide = G.BALL * size * (1.5 + min(3.0, (y - ground) * 0.15))
            self.flat(r, [(b.x, ground + 0.006 + 0.0006 * d, b.z)], wide, SOFT, (0, 0, 0, 0.55))
        self.models["ball"].draw(r, scene.translate(b.x, y, b.z) @ scene.scale(size)
                                 @ scene.translate(0, G.BALL, 0) @ scene.rotate_x(b.z * 900.0)
                                 @ scene.rotate_z(-b.x * 900.0)
                                 @ scene.translate(0, -G.BALL, 0), tint=TINTS[who % 4])

    def draw_golfer(self, r):
        """Whoever's shot it is, over the ball."""
        R, b = self.round, self.round.ball
        if R.mini:                                              # just the putter, drawn back as the power grows
            if self.state not in ("aim", "paused"):
                return
            back = (self.power if self.meter else 0.0) * 32.0
            y = b.y + 0.012
            m = scene.translate(b.x, y, b.z) @ scene.rotate_y(math.degrees(self.aim)) \
                @ scene.translate(0, 0.86, -0.05) @ scene.rotate_x(back) @ scene.translate(-0.05, -0.86, 0)
            self.models["putter"].draw(r, m)
            return
        g, name, clip = self.swing_clip()
        t = 0.0
        if self.state == "swing":
            t = self.swing_t
        elif self.state == "moving":
            t = self.swing_t
            if t > 6:
                return
            b = self.stood
        else:
            name, t = "golf_address", self.t
            self.stood = _Spot(b.x, b.y, b.z)
        pose = g.frame(name, t)
        ball = g.clips[name]["ball"][2]
        m = scene.translate(b.x, b.y, b.z) @ scene.rotate_y(math.degrees(self.hit[2] if self.state != "aim" and
                                                                         self.state != "paused" else self.aim) - 90.0) \
            @ scene.translate(0.0, 0.0, -ball)
        g.draw(r, m, pose=pose, hide=("hand_r/",))
        mats = g.matrices(pose)
        held = next((n for n in mats if n.startswith("hand_r/")), None)
        if held is not None:                                    # the club that was picked, in place of the model's own
            club = self.models[G.CLUB_MODEL[self.club if self.state == "aim" else self.hit[0]]]
            grip = club.model.meta["sockets"]["grip"]["pos"][1]
            club.draw(r, m @ mats[held] @ scene.translate(0.0, 0.83 - grip, 0.0))

    def draw_world(self, f, dt):
        self.camera(f, dt)
        R, r = self.round, procgen.renderer()
        r.lights = self.sky.apply(procgen.Lights())
        if not R.mini:
            if R.course.theme == "highland":                    # a brighter dawn than the sky's own
                r.lights.sun = tuple(1.7 * v for v in r.lights.sun)
                r.lights.ambient = tuple(1.6 * v for v in r.lights.ambient)
            r.lights.fog_near, r.lights.fog_far = 160.0, 760.0
        scene.clear(self.sky.clear_colour)
        r.begin(self.cam, f, r.lights)
        self.sky.draw(r)
        self.ground.draw(r)
        for p in self.ponds:
            p.draw(r, self.t)
        way = self.at - self.eye
        way = way / max(1e-6, np.linalg.norm(way))
        for w in self.woods:                                    # leave out what's wholly behind
            lo, hi = np.asarray(w.bounds[0]), np.asarray(w.bounds[1])
            if ((np.where(way > 0, hi, lo) - self.eye) * way).sum() > 0:
                w.draw(r)
        hole = R.hole
        if self.lane is not None:
            t = R.ball.t if self.state == "moving" else R.t
            move = {}
            for m in hole.movers:
                move["sails" if m["kind"] == "sails" else "slider"] = m["spin"] * t if m["kind"] == "sails" \
                    else m["swing"] * math.sin(math.tau * t / m["period"])
            self.lane.draw(r, joints=move)
        else:
            y = hole.height(*hole.pin)
            near = math.dist((hole.pin[0], y, hole.pin[1]), self.eye)
            size = max(1.0, near / 90.0)                        # and the flag is seen from the tee
            wind = math.degrees(math.atan2(*hole.wind))
            if not (self.state == "moving" and self.hit[0] == "putter" and R.distance() < 1.2):
                self.models["flagstick"].draw(r, scene.translate(hole.pin[0], y, hole.pin[1]) @ scene.rotate_y(wind)
                                              @ scene.scale(size, max(1.0, size * 0.75), size),
                                              joints={"flag": 0.25 * math.sin(self.t * 5)})
        if self.state in ("aim", "swing", "moving", "paused") and self.club == "putter" and not R.mini \
                and self.company.mine(R.turn):
            self.slopes(r)
        if self.state != "intro":
            self.plan_marks(r)
            for i, b in enumerate(R.balls):
                if i == R.turn or R.strokes[i]:
                    self.draw_ball(r, b, R.players[i].look, i == R.turn)
            self.draw_golfer(r)
        if len(self.trail) > 2 and self.state == "moving":
            pts = np.array(self.trail[-70:], np.float32)
            if np.linalg.norm(pts[-1] - pts[0]) > 0.3:
                far = np.linalg.norm(pts - self.eye, axis=1)
                a = np.linspace(0, 0.5, len(pts))
                r.sprites(self.sheet, pts, far * (0.006 if R.mini else 0.01) + 0.01, DISC,
                          np.stack([np.ones_like(a), np.ones_like(a), np.ones_like(a), a], 1).astype(np.float32))
        self.fx.draw(r)
        r.end()

    # -- what's on the screen

    def hud(self, f):
        R, w, h = self.round, f.width, f.height
        hole = R.hole
        dl = imgui.get_foreground_draw_list()
        k = max(0.8, min(1.5, min(w, h) / 560))
        white, dim = (244, 244, 236), (190, 198, 205)
        i = self.was_turn if self.state == "moving" else R.turn
        dl.add_rect_filled((8, 8), (8 + 178 * k, 8 + 76 * k), hud.col((10, 24, 16), 0.55), 8)
        hud.text(dl, (18, 13), white, f"Hole {R.k + 1}   par {R.par}", 17 * k)
        what = G.MINI_NAMES[hole.kind] if R.mini else f"{hole.length:.0f} m"
        hud.text(dl, (18, 13 + 21 * k), dim, what, 14 * k)
        n = max(1, R.strokes[i] + (self.state in ("aim", "swing")))
        hud.text(dl, (18, 13 + 40 * k), white, f"{R.players[i].name}  stroke {n}  ({_par(R.to_par(i))})", 14 * k)
        if self.state == "intro":
            hud.text(dl, (w / 2, h * 0.86), dim, ctl.prompt("space", "Tap to tee off"), 16 * k, centre=True)
        if not R.mini and self.state in ("aim", "swing", "moving"):
            self.wind_dial(dl, (w - 40 * k, h * 0.36), 26 * k, k)
            d = hole.to_pin(R.balls[i].x, R.balls[i].z)
            at = procgen.project(self.cam, f, (hole.pin[0], hole.height(*hole.pin) + 2.4 * max(
                1.0, math.dist((*hole.pin, 0), (self.eye[0], self.eye[2], 0)) / 90.0 * 0.75), hole.pin[1]))
            if at is not None and 0 < at[0] < w and 0 < at[1] < h and d > 0.5:
                rise = hole.height(*hole.pin) - R.balls[i].y if self.state == "aim" else 0.0
                text = f"{d:.0f} m" if d > 15 else f"{d:.1f} m"
                if abs(rise) > (1.0 if d > 30 else 0.05):
                    text += f"  {'up' if rise > 0 else 'down'} {abs(rise):.0f} m" if d > 30 else \
                        f"  {'up' if rise > 0 else 'down'} {abs(rise) * 100:.0f} cm"
                self.label(dl, (at[0], at[1] - 20 * k), text, 15 * k)
        if self.state in ("aim", "swing") and self.company.mine(R.turn):
            self.meter_bar(dl, w, h, k)
        elif self.state == "aim":
            does = "is thinking" if R.player.skill else "is choosing a shot"
            hud.text(dl, (w / 2, h * 0.9), dim, f"{R.player.name} {does}" + "." * (int(self.t * 3) % 4), 16 * k,
                     centre=True)
        if self.map and self.state == "aim":
            self.map_marks(f, dl, k)
        if self.state == "moving" and not R.mini and self.hit[0] != "putter":
            b = R.balls[i]
            far = math.dist(self.trail[0][::2], (b.x, b.z)) if self.trail else 0.0
            hud.text(dl, (w / 2, h * 0.88), white, f"{far:.0f} m", 24 * k, centre=True)
            hud.text(dl, (w / 2, h * 0.88 + 26 * k), dim, "in the air" if b.state == "air" else {"tee": "fairway"}.get(
                b.lie, b.lie), 14 * k, centre=True)
        if self.msg_t > 0:
            hud.text(dl, (w / 2, h * 0.17), (255, 240, 170), self.msg, 28 * k, centre=True,
                     alpha=min(1.0, self.msg_t * 2))
        self.radio.draw(f, (w * 0.5, 48 * k if w > h else h * 0.27), min(w * 0.5, 440) if w > h else w * 0.9)
        self.buttons(dl, k)

    def label(self, dl, at, text, size):
        """Words over the scene, on a dark plate."""
        half = len(text) * size * 0.27 + size * 0.5
        dl.add_rect_filled((at[0] - half, at[1] - size * 0.8), (at[0] + half, at[1] + size * 0.8),
                           hud.col((10, 24, 16), 0.5), size * 0.5)
        hud.text(dl, at, (244, 244, 236), text, size, centre=True)

    def map_marks(self, f, dl, k):
        """On the map: the ball, the pin, and where the club would send it."""
        R = self.round
        see = lambda x, z: procgen.project(self.cam, f, (x, R.hole.height(x, z) + 0.05, z))  # noqa: E731
        ball, pin = see(R.ball.x, R.ball.z), see(*R.hole.pin)
        if ball is None or pin is None:
            return
        far = min(R.reach(self.club), R.distance() * 1.2) if not R.mini else 1.5
        to = see(R.ball.x + math.sin(self.aim) * far, R.ball.z + math.cos(self.aim) * far)
        if to is not None:
            dl.add_line(ball[:2], to[:2], hud.col((255, 255, 255), 0.7), 2 * k)
        dl.add_circle_filled(ball[:2], 5 * k, hud.col((255, 255, 255)))
        x, y = pin[:2]
        dl.add_line((x, y), (x, y - 20 * k), hud.col((255, 255, 255)), 2 * k)
        dl.add_triangle_filled((x, y - 20 * k), (x + 13 * k, y - 15 * k), (x, y - 10 * k), hud.col((230, 60, 50)))

    def buttons(self, dl, k):
        mine = self.state == "aim" and self.company.mine(self.round.turn)
        shown = [(pause_btn, "II", True)]
        if ctl.touch:
            shown.append((swing_btn, "SWING" if self.meter is None else "NOW", mine))
        else:
            shown = []
        shown.append((map_btn, "MAP", mine and ctl.touch))
        if len(self.clubs()) > 1 and self.meter is None and mine:
            shown += [(less_btn, "-", True), (more_btn, "+", True)] if ctl.touch else []
        for btn, label, on in shown:
            if on:
                x0, y0, x1, y1 = btn.rect()
                c, r = ((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.42
                col = (40, 110, 60) if btn is swing_btn else (20, 34, 26)
                dl.add_circle_filled(c, r, hud.col(col, 0.8 if btn.held else 0.5))
                hud.text(dl, c, (244, 244, 236), label, 15 * k, centre=True)

    def wind_dial(self, dl, c, size, k):
        """The wind as it blows across the way you face."""
        wx, wz = self.round.hole.wind
        v = math.hypot(wx, wz)
        way = self.at - self.eye
        a = math.atan2(wx, wz) - math.atan2(way[0], way[2])
        dl.add_circle_filled(c, size, hud.col((10, 24, 16), 0.55))
        if v > 0.3:
            dx, dy = -math.sin(a), -math.cos(a)                 # on the screen: up is ahead
            tip = (c[0] + dx * size * 0.75, c[1] + dy * size * 0.75)
            tail = (c[0] - dx * size * 0.6, c[1] - dy * size * 0.6)
            col = hud.col((255, 220, 120) if v < 5 else (255, 140, 90))
            dl.add_line(tail, tip, col, 3 * k)
            for s in (-1, 1):
                e = (tip[0] - dx * size * 0.45 + dy * s * size * 0.32, tip[1] - dy * size * 0.45 - dx * s * size * 0.32)
                dl.add_line(tip, e, col, 3 * k)
        hud.text(dl, (c[0], c[1] + size + 10 * k), (244, 244, 236), f"{v:.0f} m/s", 13 * k, centre=True)

    def meter_bar(self, dl, w, h, k):
        """The club, how far it goes, and the swing meter."""
        R = self.round
        x0, x1, y = w * 0.36, w * 0.77, h - 34 * k
        reach = R.reach(self.club)
        need = R.distance() / max(reach, 0.1)
        if not R.mini:
            name = G.CLUB_NAMES[self.club]
            hud.text(dl, (w * 0.165, h * 0.9 - 9 * k), (244, 244, 236), name, 16 * k, centre=True)
            hud.text(dl, (w * 0.165, h * 0.9 + 11 * k), (190, 198, 205), f"{reach:.0f} m", 14 * k, centre=True)
            lie = {"rough": "in the rough", "bunker": "in the sand", "waste": "on the waste"}.get(R.lie())
            if lie:
                hud.text(dl, (w * 0.165, h * 0.9 + 29 * k), (235, 200, 120), lie, 13 * k, centre=True)
        dl.add_rect_filled((x0 - 24 * k, y - 6 * k), (x1 + 6 * k, y + 20 * k), hud.col((10, 24, 16), 0.6), 6)
        three = not self.easy and self.club != "putter"
        zero = x0 + (x1 - x0) * (0.14 if three else 0.0)
        at = lambda p: zero + (x1 - zero) * p  # noqa: E731
        dl.add_rect_filled((zero, y), (x1, y + 14 * k), hud.col((70, 84, 76)), 3)
        if self.meter or self.state == "swing":
            p = self.power
            dl.add_rect_filled((zero, y), (at(p), y + 14 * k), hud.col((int(90 + 165 * p), int(210 - 90 * p), 80)), 3)
        for q in (0.25, 0.5, 0.75):
            dl.add_line((at(q), y), (at(q), y + 14 * k), hud.col((255, 255, 255), 0.3), 1)
        if three:
            dl.add_rect_filled((zero - 6 * k, y - 3 * k), (zero + 6 * k, y + 17 * k), hud.col((250, 250, 250), 0.35))
            dl.add_line((zero, y - 4 * k), (zero, y + 18 * k), hud.col((255, 255, 255)), 2)
            if self.meter == "line":
                x = at(self.mark)
                dl.add_line((x, y - 5 * k), (x, y + 19 * k), hud.col((255, 230, 90)), 3 * k)
        if need < 1.02 and not R.mini:                          # where the pin is on the meter
            x = at(min(1.0, need))
            dl.add_triangle_filled((x - 6 * k, y - 10 * k), (x + 6 * k, y - 10 * k), (x, y - 1 * k),
                                   hud.col((255, 90, 80)))
        if not ctl.touch:
            space = ctl.prompt("space", "Space")
            step = {None: f"{space}: swing", "power": f"{space}: set the power",
                    "line": f"{space}: on the line!"}[self.meter]
            hud.text(dl, ((x0 + x1) / 2, y - 22 * k), (220, 225, 215), step, 14 * k, centre=True)

    # -- the menus

    def window(self, f, title, width=440):
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(width, f.width - 16), 0))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)

    def options(self):
        _, self.easy = imgui.checkbox("easy swing (two presses, always straight)", self.easy)
        _, self.speak = imgui.checkbox("a caddie who talks", self.speak)
        controls.option(ctl)

    def title(self, f):
        self.window(f, "Larkmoor Links")
        imgui.text_wrapped("Courses that were never walked before, and a windmill with opinions.")
        pick = saves.menu(self.slot, "Play")
        if pick == "continue":
            data = self.slot.read()
            if data is not None:
                self.begin(G.Round.load(data))
        elif pick == "new":
            self.state = "setup"
        if imgui.button("Play with friends", (-1, 40)):
            self.state = "lobby"
        if imgui.button("Best rounds", (-1, 40)):
            self.state = "records"
        self.options()
        CUPS.menu()
        imgui.end()

    def course_menu(self):
        """What kind of round."""
        for k in ("golf", "minigolf"):
            if imgui.radio_button(k, self.kind == k):
                self.kind = k
                self.holes = 9
            if k == "golf":
                imgui.same_line()
        if self.kind == "golf":
            names = list(G.THEMES)
            _, i = imgui.combo("course", names.index(self.theme), [G.THEME_NAMES[t] for t in names])
            self.theme = names[i]
        lengths = LENGTHS[self.kind]
        i = lengths.index(self.holes) if self.holes in lengths else 0
        _, i = imgui.combo("holes", i, [str(n) for n in lengths])
        self.holes = lengths[i]
        _, n = imgui.input_int("layout number", self.seed)
        self.seed = max(1, min(9999, n))

    def house_rules(self, room):
        """What the lobby's host chooses."""
        if not room.hosting:
            return
        self.course_menu()
        spare = 4 - len(room.people)
        if spare:
            _, self.computers = imgui.combo("computers", min(spare, self.computers), [str(n) for n in range(spare + 1)])
            if self.computers:
                _, i = imgui.combo("they play", KINDS[2:].index(self.skill), KINDS[2:])
                self.skill = KINDS[2 + i]

    def leave_room(self):
        """Out of a shared round: a host takes everybody back to the lobby."""
        self.stop()
        self.asked = False
        if self.room is not None and self.room.hosting:
            self.room.send({"lobby": True})
            self.room.lock(False)
            self.state = "lobby"
        else:
            self.lobby.leave()
            self.state = "title"

    def setup(self, f):
        self.window(f, "A new round")
        self.course_menu()
        imgui.separator_text("Who's playing")
        for k in range(4):
            options = KINDS[1:] if k == 0 else KINDS
            _, i = imgui.combo(f"player {k + 1}", options.index(self.who[k]), options)
            self.who[k] = options[i]
        go = imgui.button("To the first tee", (-1, 48))
        imgui.set_item_default_focus()
        if go:
            self.new_round()
        if imgui.button("Back", (-1, 36)) or "escape" in tapped:
            self.state = "title"
        imgui.end()

    def wait_lobby(self, f):
        got = self.lobby.draw(f)
        if got == "start":
            self.company.begin(self.computers, self.skill)
        elif got == "back":
            self.state = "title"

    def record_window(self, f):
        self.window(f, "Best rounds")
        if not self.records:
            imgui.text_disabled("None yet.")
        for key, rows in self.records.items():
            imgui.separator_text(key)
            for n, (par, name, seed) in enumerate(rows):
                imgui.text(f"{n + 1}.  {_par(par):>4}   {name}, layout {seed}")
        if imgui.button("Back", (-1, 40)) or "escape" in tapped:
            self.state = "title"
        imgui.set_item_default_focus()
        imgui.end()

    def card_table(self, nine):
        """The card for nine holes: par and everyone's strokes."""
        R = self.round
        holes = range(nine * 9, min(len(R.course), nine * 9 + 9))
        if imgui.begin_table(f"card{nine}", len(holes) + 2, imgui.TableFlags_.borders_inner_v
                             | imgui.TableFlags_.row_bg):
            rows = [["Hole"] + [str(k + 1) for k in holes] + [""], ["Par"] + [str(R.course.pars[k]) for k in holes]
                    + [str(sum(R.course.pars[k] for k in holes))]]
            for p in R.players:
                got = [p.scores[k] if k < len(p.scores) else None for k in holes]
                rows.append([p.name] + ["" if s is None else str(s) for s in got] + [str(sum(s or 0 for s in got))])
            for n, row in enumerate(rows):
                imgui.table_next_row()
                for c, cell in enumerate(row):
                    imgui.table_next_column()
                    par = R.course.pars[holes[c - 1]] if 0 < c <= len(holes) else None
                    if n > 1 and cell and par is not None and int(cell) != par:
                        under = int(cell) < par
                        imgui.text_colored((1.0, 0.75, 0.3, 1) if under else (0.6, 0.7, 0.85, 1), cell)
                    else:
                        imgui.text(cell)
            imgui.end_table()

    def card(self, f):
        R = self.round
        self.window(f, f"After hole {R.k + 1}", 600)
        self.card_table(R.k // 9)
        for i in R.leaders():
            imgui.text(f"{R.players[i].name}: {_par(R.to_par(i))}")
        last = R.k + 1 >= len(R.course)
        if self.room is not None and not self.room.hosting:
            go = False
            imgui.text_disabled("The host goes on when everybody's ready.")
            if imgui.button("Leave", (-1, 36)):
                self.leave_room()
        else:
            go = imgui.button("Finish the round" if last else "Next hole", (-1, 48))
            imgui.set_item_default_focus()
        imgui.end()
        if go:
            self.next_hole()

    def paused(self, f):
        self.window(f, "Paused" if self.room is None else "Still playing", 360)
        go = imgui.button("Resume", (-1, 44))
        imgui.set_item_default_focus()
        if go or "p" in tapped or "escape" in tapped:
            self.asked = False
            if self.room is None:
                self.state = self.resume_to
        self.options()
        if self.room is not None:
            if imgui.button("Everybody to the lobby" if self.room.hosting else "Leave the round", (-1, 40)):
                self.leave_room()
            imgui.end()
            return
        imgui.text_wrapped("The round is saved before each shot.")
        if imgui.button("Quit to the title", (-1, 40)):
            self.stop()
            self.state = "title"
        imgui.end()

    def end(self, f):
        R = self.round
        self.window(f, "The nineteenth", 600)
        for nine in range((len(R.course) + 8) // 9):
            self.card_table(nine)
        for n, i in enumerate(R.leaders()):
            imgui.text(f"{n + 1}.  {R.players[i].name}   {R.total(i)}   ({_par(R.to_par(i))})")
        if self.place:
            imgui.text_colored((1, 0.85, 0.35, 1), f"{self.place}: the best round yet!")
        if self.room is not None:
            if imgui.button("Back to the lobby" if self.room.hosting else "Leave", (-1, 48)):
                self.leave_room()
            imgui.end()
            return
        again = imgui.button("Another round", (-1, 48))
        imgui.set_item_default_focus()
        if again:
            self.seed = random.randrange(1, 1000)
            self.state = "setup"
        if imgui.button("Title", (-1, 40)):
            self.state = "title"
        imgui.end()

    # -- each frame

    def draw(self, f):
        dt = min(f.dt, 0.05)
        self.t += dt
        self.frame = f
        playing = self.state in ("intro", "aim", "swing", "moving")
        ctl.update(playing=playing)
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.05, 0.12, 0.08, 1))
                ctl.end_frame()
                return
            self.arrive()
        self.company.listen()
        if self.room is None and self.state != "lobby" and friends.wanted(
                self.lobby, self.state not in ("title", "setup", "records", "end")):
            self.leave_room()                                   # (a friend from the hub is waiting there)
            self.state = "lobby"
        was, asked = self.state, self.asked
        playing = self.state in ("intro", "aim", "swing", "moving")
        if playing and self.room is not None and ("escape" in tapped or "p" in tapped or pause_btn.pressed) \
                and not self.asked:
            self.asked = True                                   # (it goes on without us)
        if playing and self.room is None and ("escape" in tapped or "p" in tapped or pause_btn.pressed):
            self.resume_to, self.state = self.state, "paused"
        elif self.state == "intro":
            self.fly_t += dt
            if self.fly_t > 3.4 + self.round.hole.length / 110 or (self.fly_t > 0.3 and (
                    "space" in tapped or "return" in tapped or swing_btn.pressed or touched)):
                self.my_turn()
                self.talk("tee")
        elif self.state == "aim":
            self.round.step(dt)
            self.play_aim(f, dt)
        elif self.state == "swing":
            self.swing_t += dt
            clip = self.swing_clip()[2]
            if self.swing_t >= (clip["contact"] + 0.5) / clip["fps"]:
                self.strike()
        elif self.state == "moving":
            self.swing_t += dt
            self.play_moving(f, dt)
        self.radio.update(dt)
        self.msg_t -= dt
        if self.tune is not None:
            self.tune.update()
        out = self.round is not None and self.state in ("intro", "aim", "swing", "moving", "card", "paused")
        if out:
            now = self.state
            if now == "paused":                                 # the world as it was, standing still
                self.state, dt = self.resume_to, 0.0
            self.fx.step(dt)
            self.draw_world(f, dt)
            self.state = now
        else:
            scene.clear((0.05, 0.12, 0.08, 1))
        ui.new_frame(f)
        if out and self.state != "card":
            self.hud(f)
        if was == self.state:                                   # (a key opens or shuts one menu)
            {"title": self.title, "setup": self.setup, "records": self.record_window, "paused": self.paused,
             "card": self.card, "end": self.end, "lobby": self.wait_lobby}.get(self.state, lambda f: None)(f)
            if asked and self.asked and self.state in ("intro", "aim", "swing", "moving"):
                self.paused(f)
        ui.render()
        ctl.end_frame()
        touched.clear()


TINTS = [(1, 1, 1, 1), (1, 0.85, 0.35, 1), (1, 0.55, 0.6, 1), (0.55, 0.85, 1, 1)]


class _Spot:
    """Where the golfer stood."""

    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z


def _par(n):
    return "level" if n == 0 else f"{n:+d}"


game = Game()
gl.run(view, game.draw)
