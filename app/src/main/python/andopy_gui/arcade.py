"""Small games of the arcade kind: a screen of big pixels, a stick and three buttons, chip sounds, and the best scores.

    from andopy_gui import arcade

    class Game:                                 # one go at it; the board makes a new one for each
        score, over = 0, False
        def __init__(self, board): ...
        def step(self, dt): ...                 # 60 times a second: board.stick, board.held, board.pressed
        def draw(self): ...                     # board.sprite(), text(), rect(), line(), disc()
        def bot(self): return (1, 0), {"a"}     # how it's played while nobody's there: (stick, buttons)

    board = arcade.Board("Mothfall", Game, buttons={"a": "Light"}, best=[(3000, "WIK"), (1500, "TAL")])
    board.pictures({"moth": [picture, picture], "tree": picture})     # numpy, a row for each row of pixels
    board.sounds({"zap": arcade.tone(900, 200, 0.12), "bang": arcade.crash(0.4)})
    board.play_forever()

(Go is a Game to build your own on: the goes that are left, what was won and where, and bits that fly.)

The board does the rest: the title, a go played by the bot, the scores, starting, pausing, three letters for a good
score, and keeping it. The stick is the arrow keys or W A S D, a gamepad's, or a thumb; the buttons are Z X C (or
Space), A B X, or on the glass. In the hub's game room it's a cabinet's own stick and buttons (andopy_gui.cabinet).

Pictures are small: paint them with paint("..#..|.###.", {"#": colour}), or any way you like. text() is in capitals of
seven pixels. The screen's 320 by 240, unless it's told otherwise, its top left (0, 0).
"""
import ctypes
import math
import random
import time

import numpy as np

from andopy_gui import controls, gl, imgui, prizes, procgen, saves, scene, touch
from andopy_gui.gl import gles as g

__all__ = ["Board", "Go", "paint", "flipped", "figure", "facets", "tone", "crash", "tune", "mixed", "RATE"]

RATE = 22050
STEP = 1 / 60
KEYS = {"a": ("z", "j", "space"), "b": ("x", "k"), "x": ("c", "l"), "start": ("return", "1")}
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ .!-"
KEPT = 8                                                 # scores on the table


# --------------------------------------------------------------------------- pictures and sounds

def paint(rows, colours, grow=1):
    """A picture from letters: rows of them, with | or a new line between; colours: {letter: (r, g, b)}, 0 to 255, and
    whatever has none is clear. grow: pixels to a letter."""
    rows = [r.strip() for r in rows.replace("|", "\n").strip().split("\n")]
    out = np.zeros((len(rows), max(map(len, rows)), 4), np.uint8)
    for y, r in enumerate(rows):
        for x, c in enumerate(r):
            if c in colours:
                out[y, x] = (*colours[c][:3], colours[c][3] if len(colours[c]) > 3 else 255)
    return out.repeat(grow, 0).repeat(grow, 1)


def flipped(picture):
    """The other way round, left to right."""
    return picture[:, ::-1]


def figure(variant, seed=0, clip="walk", high=64, kit="characters/everyday", team="blue", colours="woodland",
           turn=295.0):
    """One of procibattle's people in one of their clips (figure.CLIPS), as pictures for Board.pictures(): each stands
    with its feet on the point it's put at, and faces right (sprite(flip=True): left). high: pixels, for somebody of
    1.75 metres. They're kept from one run to the next: it takes a twentieth of a second to draw one. An animal's kit
    (creatures/beast, mountain/animal, ...) does too, with beast.CLIPS."""
    import hashlib
    import json
    import os

    from procibattle import pngio
    key = repr(("arcade", variant, seed, clip, high, kit, team, colours, turn))
    path = os.path.join(procgen.cache_dir(), "arcade_" + hashlib.sha1(key.encode()).hexdigest()[:16])
    try:
        sheet = pngio.read_png(path + ".png")
        with open(path + ".json", encoding="utf-8") as f:
            spots = json.load(f)
    except (OSError, ValueError):
        from procibattle import beast, registry, texgen, views
        from procibattle import figure as people
        asset, person = registry.get(kit), kit.startswith("characters/")
        m = asset.build(variant, seed, **({"style": "stylized"} if person else {}))
        atlas = texgen.atlas_image(colours, team, 64, layout=asset.layout)
        img, info = views.sheet((people if person else beast).clips(m, [clip]), atlas, "side", high / 1.75,
                                supersample=2, directions=[("e", turn)])
        (w, h), (ax, ay) = info["cell"], info["anchor"]
        cut, spots = [], []
        for i in range(info["rows"]):                    # (as small as each can be)
            a = img[i * h:(i + 1) * h]
            ys, xs = np.nonzero(a[..., 3])
            x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
            cut.append(a[y0:y1, x0:x1])
            spots.append([int(x1 - x0), int(y1 - y0), float(ax - x0), float(ay - y0)])
        sheet = np.zeros((max(q[1] for q in spots), sum(q[0] for q in spots), 4), np.uint8)
        x = 0
        for a in cut:
            sheet[:a.shape[0], x:x + a.shape[1]] = a
            x += a.shape[1]
        try:
            pngio.write_png(path + ".png", sheet)
            with open(path + ".json", "w", encoding="utf-8") as f:
                json.dump(spots, f)
        except OSError:
            pass
    out, x = [], 0
    for w, h, ax, ay in spots:
        out.append((sheet[:h, x:x + w], ax, ay))
        x += w
    return out


def facets(variant, seed=0, clips=("idle",), kit="characters/everyday", team="blue", colours="woodland"):
    """One of procibattle's people boiled down to a few hundred flat facets, as they were in the first games with
    depth, for you to turn and to draw with Board.facets(): (the colour of each, 0 to 1; {clip: (its frames, each four
    corners of every facet in metres; how many frames a second)}). They look along +z, and up is +y."""
    from procibattle import figure as people
    from procibattle import atlas, registry, texgen
    asset = registry.get(kit)
    m = asset.build(variant, seed, style="stylized")
    lay = atlas.layout(m)
    sheet = np.asarray(texgen.atlas_image(colours, team, 32, layout=asset.layout), np.float32)[..., :3] / 255
    parts, hues = [], []
    for name, part in m.parts.items():
        if not part.mesh.tris or "/" in name and not name.startswith(("headwear", "hair")):      # (nothing held)
            continue
        q, hue = _boiled(part.mesh.tris, sheet, lay, 8 if name in ("head", "chest", "hips", "spine") else 5,
                         5 if name == "head" else 3)
        parts.append((name, q))
        hues.append(hue)
    out = {}
    for clip, made in people.clips(m, list(clips)).items():
        poses = []
        for f in made["models"]:
            at = {name: np.asarray(f.world_matrix(name), np.float32) for name, _ in parts}
            poses.append(np.concatenate([q @ at[name][:3, :3].T + at[name][:3, 3] for name, q in parts]))
        out[clip] = np.asarray(poses, np.float32), made["fps"]
    return np.concatenate(hues).astype(np.float32), out


def _boiled(tris, sheet, layout, sides, rings):
    """Some triangles as a tube with that many sides and rings, round whichever way they're longest: its facets'
    corners, and their colours from what was nearest."""
    p = np.array([t[:3] for t in tris], np.float32)
    h, w = sheet.shape[:2]
    uv = np.array([layout.to_atlas(t[6], *np.mean(t[3:6], axis=0)) for t in tris], np.float32)
    hue = sheet[np.clip((uv[:, 1] * h).astype(int), 0, h - 1), np.clip((uv[:, 0] * w).astype(int), 0, w - 1)]
    points = p.reshape(-1, 3)
    low, high = points.min(0), points.max(0)
    long = int(np.argmax((high - low) * (1.0, 1.15, 1.0)))
    a, c = [(1, 2), (2, 0), (0, 1)][long]
    # (more points, along the edges, so that every ring has some)
    more = np.concatenate([p + (np.roll(p, 1, 1) - p) * k for k in (0.0, 0.25, 0.5, 0.75)]).reshape(-1, 3)
    size = high[long] - low[long]
    levels = np.linspace(low[long], high[long], rings)
    turns = (np.arange(sides) + 0.5) / sides * math.tau
    way = np.stack((np.cos(turns), np.sin(turns)), 1)
    ring = []
    for i, y in enumerate(levels):
        near = more[np.abs(more[:, long] - y) <= size / (rings - 1) * (0.55 if 0 < i < rings - 1 else 0.3)]
        near = near if len(near) > 3 else more
        mid = (near.min(0) + near.max(0))[[a, c]] / 2
        flat = near[:, [a, c]] - mid
        out = np.maximum((flat @ way.T).max(0), 0.004) * (1.0 if 0 < i < rings - 1 else 0.86)
        q = np.empty((sides, 3), np.float32)
        q[:, long] = y
        q[:, [a, c]] = mid + way * out[:, None]
        ring.append(q)
    quads = []
    for r, s in zip(ring, ring[1:]):
        for i in range(sides):
            k = (i + 1) % sides
            quads.append((r[i], r[k], s[k], s[i]))
    for r, turned in ((ring[0], True), (ring[-1], False)):
        r = r[::-1] if turned else r
        for i in range(1, sides - 1, 2):
            quads.append((r[0], r[i], r[i + 1], r[min(i + 2, sides - 1)]))
    quads = np.array(quads, np.float32)
    mids, at = quads.mean(1), p.mean(1)
    area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) + 1e-7
    # (what's outermost is what shows: hair, not the head it's on)
    n = np.cross(quads[:, 2] - quads[:, 0], quads[:, 3] - quads[:, 1])
    n /= np.linalg.norm(n, axis=1)[:, None] + 1e-9
    n *= np.where(((mids - (low + high) / 2) * n).sum(1) < 0, -1, 1)[:, None]
    d = mids[:, None] - at[None]
    d = (d ** 2).sum(2) + 2.0 * np.maximum(0.0, (d * n[:, None]).sum(2) + 0.004) * max(size, 0.05)
    weigh = area[None] * np.exp(-d / (0.22 * max(size, 0.05) / rings) ** 2 / 2) + 1e-12 * (d == d.min(1)[:, None])
    return quads, (weigh @ hue) / weigh.sum(1)[:, None]


def _wave(kind, turn, duty):
    if kind == "square":
        return np.where(turn % 1.0 < duty, 1.0, -1.0)
    if kind == "saw":
        return 2.0 * (turn % 1.0) - 1.0
    if kind == "triangle":
        return 4.0 * np.abs(turn % 1.0 - 0.5) - 1.0
    return np.sin(2 * np.pi * turn)


def tone(top, low=None, seconds=0.12, wave="square", volume=0.3, duty=0.5, fade=2.0, wobble=0.0):
    """A note that goes from one pitch (Hz) to another, and dies away: fade 0 not at all, 1 evenly, 2 quickly."""
    n = int(RATE * seconds)
    k = np.arange(n) / max(1, n)
    f = top * (max(20.0, low if low is not None else top) / top) ** k
    if wobble:
        f = f * (1 + wobble * np.sin(2 * np.pi * 12.0 * k * seconds))
    out = _wave(wave, np.cumsum(f) / RATE, duty) * (1 - k) ** fade * volume
    return (out * np.minimum(1.0, (n - np.arange(n)) / 60.0)).astype(np.float32)


def crash(seconds=0.4, coarse=4, volume=0.4, fade=2.0, low=None):
    """Noise that dies away. coarse: how deep it is; low: how coarse it gets by its end."""
    n = int(RATE * seconds)
    k = np.arange(n) / max(1, n)
    turn = np.cumsum(1.0 / (coarse + ((low if low is not None else coarse) - coarse) * k)).astype(int)
    heads = np.random.default_rng(3).uniform(-1, 1, turn[-1] + 1 if n else 1)
    return (heads[turn] * (1 - k) ** fade * volume).astype(np.float32)


def mixed(*sounds):
    """Several at once: a sound, or (when it begins, sound)."""
    parts = [s if isinstance(s, tuple) else (0.0, s) for s in sounds]
    out = np.zeros(max(int(t * RATE) + len(s) for t, s in parts), np.float32)
    for t, s in parts:
        out[int(t * RATE):int(t * RATE) + len(s)] += s
    return np.clip(out, -1, 1)


_NOTES = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}


def tune(*parts, pace=0.15):
    """Music, for sounds(): each part is (its notes, wave, volume). Notes are a step each, pace seconds long:
    "c4 e4 g4 -" (- is a rest, _ holds the one before, # and b come after the letter: "f#3"), and "x" is a drum."""
    out = []
    for notes, wave, volume in parts:
        words, part, i = notes.split(), [], 0
        while i < len(words):
            w, n = words[i], 1
            while i + n < len(words) and words[i + n] == "_":
                n += 1
            long = pace * n
            if w == "x":
                s = crash(min(0.09, long), 3, volume)
            elif w in ("-", "_"):
                s = np.zeros(0, np.float32)
            else:
                half = _NOTES[w[0]] + w.count("#") - w[1:].count("b") + 12 * (int(w[-1]) + 1)
                s = tone(440 * 2 ** ((half - 69) / 12), None, long * 0.96, wave, volume, 0.25, 0.7)
            part.append((i * pace, s))
            i += n
        part.append((len(words) * pace, np.zeros(0, np.float32)))
        out.append((0.0, mixed(*part)))
    return mixed(*out)


# --------------------------------------------------------------------------- the board

_VS = """#version 300 es
layout(location=0) in vec2 at; layout(location=1) in vec2 uv; layout(location=2) in vec4 colour;
uniform vec2 size; uniform float up;
out vec2 v_uv; out vec4 v_colour;
void main() {
    v_uv = uv; v_colour = colour;
    vec2 p = at / size * 2.0 - 1.0;
    gl_Position = vec4(p.x, p.y * up, 0.0, 1.0);
}
"""
_FS = """#version 300 es
precision highp float;
in vec2 v_uv; in vec4 v_colour; uniform sampler2D picture; out vec4 frag;
void main() {
    vec4 t = texture(picture, v_uv);
    frag = vec4(t.rgb * t.a, t.a) * vec4(v_colour.rgb, 1.0) * abs(v_colour.a);
    if (v_colour.a < 0.0) frag.a = 0.0;                  // (light: it only adds)
}
"""
# the glass: each of the screen's rows has a bright middle, its pixels' edges are soft, and bright ones shine a little
_GLASS = """#version 300 es
precision highp float;
in vec2 v_uv; in vec4 v_colour; uniform sampler2D picture; uniform vec2 pixels; uniform float zoom; out vec4 frag;
void main() {
    vec2 p = v_uv * pixels, k = floor(p) + 0.5, d = p - k;
    // (soft edges: a pixel's colour, blended with the next one's across one pixel of the real screen)
    vec2 q = k + sign(d) * clamp((abs(d) - 0.5) * zoom + 0.5, 0.0, 0.5);
    vec3 c = texture(picture, q / pixels).rgb;
    vec2 a = vec2(1.4, 0.0) / pixels, b = vec2(0.0, 1.4) / pixels;
    vec3 near = texture(picture, v_uv + a).rgb + texture(picture, v_uv - a).rgb + texture(picture, v_uv + b).rgb
              + texture(picture, v_uv - b).rgb;
    float lit = max(c.r, max(c.g, c.b));
    float row = zoom < 2.5 ? 1.0 : 1.0 - 0.30 * smoothstep(0.18, 0.5, abs(d.y)) * (1.0 - 0.5 * lit);
    vec2 e = v_uv - 0.5;
    frag = vec4((c * row + near * near * 0.035) * (1.06 - 0.45 * dot(e, e)), 1.0);
}
"""


class Go:
    """What one go at most of these games keeps, to build your own on: the score, the goes that are left and the next
    one for points, what was won written where it was won (words), and what flies about (bits). In step(): if
    self.tick(dt): return. In draw(): self.over_all() last."""
    GOES, MORE, AGAIN, END = 3, 20000, 30000, "GAME OVER"

    def __init__(self, b):
        self.board, self.rng = b, random.Random(4 if b.state == "demo" else None)
        self.score, self.over, self.goes, self.more = 0, False, self.GOES, self.MORE
        self.words, self.bits, self.ended = [], [], 0.0

    def tick(self, dt):
        """Moves the words and the bits. True when it's all over, and there's nothing else to do."""
        for q in self.bits:
            q[0], q[1], q[3], q[4] = q[0] + q[2] * dt, q[1] + q[3] * dt, q[3] + q[6] * dt, q[4] - dt
        self.bits = [q for q in self.bits if q[4] > 0]
        for q in self.words:
            q[1], q[3] = q[1] - 12 * dt, q[3] - dt
        self.words = [q for q in self.words if q[3] > 0]
        if self.ended:
            self.ended += dt
            self.over = self.ended > 2.6
        return bool(self.ended)

    def won(self, n, x, y, colour=(1.0, 0.95, 0.7)):
        self.score += n
        self.words.append([x, y, str(n), 0.9, colour])
        if self.score >= self.more:
            self.more += self.AGAIN
            self.goes += 1
            self.words.append([self.board.size[0] / 2, 112, "ANOTHER GO", 1.8, (1.0, 0.9, 0.5)])
            self.board.play("more")

    def burst(self, x, y, hues, many=16, fast=80, falls=90):
        """Bits, from there, in those colours."""
        for i in range(many):
            a, v = self.rng.uniform(0, math.tau), self.rng.uniform(fast * 0.2, fast)
            self.bits.append([x, y, math.cos(a) * v, math.sin(a) * v - falls * 0.2, self.rng.uniform(0.25, 0.9),
                              hues[i % len(hues)], falls])

    def spent(self):
        """One go gone. True when it was the last."""
        self.goes -= 1
        if self.goes <= 0:
            self.ended = 0.001
            self.board.music()
            self.board.play("end")
        return self.goes <= 0

    def bought(self):
        """For revive(): one more, bought with a nickel (andopy_gui.prizes)."""
        self.goes, self.over, self.ended = 1, False, 0.0

    def over_all(self, right=None, big=None):
        """The bits, the words, the score; what's at the top on the right, and in big letters across the middle."""
        b, (w, _) = self.board, self.board.size
        for x, y, _, _, t, c, _ in self.bits:
            b.rect(round(x), round(y), 2 if t > 0.3 else 1, 2, (*c, min(1.0, t * 3)))
        for x, y, text, t, c in self.words:
            b.text(min(w - 18, max(18, x)), y, text, (*c, min(1.0, t * 3)), at="middle")
        b.text(6, 4, f"{self.score:,}")
        if right:
            b.text(w - 6, 4, right, (0.78, 0.80, 0.95), at="right")
        if self.ended or big:
            b.text(w / 2, 108, self.END if self.ended else big, (1.0, 0.7, 0.6) if self.ended else (1.0, 0.9, 0.5), 2,
                   "middle")


class Board:
    """See the module's doc. state: "title", "demo", "scores", "play", "paused", "letters"; and "loading", if there's a
    prepare(board): a generator that makes its pictures and sounds, and yields how far on it is. game: the go that's on.

    stick: (x, y), -1 to 1, right and down; held, pressed: buttons ("a", "b", "x", "start", and "up", "down", "left",
    "right" for the stick). pointer: where on the screen a finger is or the mouse was last
    moved to, or None. clock: seconds since it was switched on. best: the scores, best first: (score, letters)."""

    def __init__(self, title, game, buttons=None, best=(), name=None, size=(320, 240), about="", art=None,
                 prepare=None, view=None):
        self.title, self.make, self.about, self.art = title, game, about, art
        self.buttons = dict(buttons or {"a": "Fire"})
        self.size = self.wide, self.high = size
        self.view = view or gl.window(title)
        self.ui, self.pad = imgui.Renderer(self.view), touch.layer(self.view)
        self.thumb = self.pad.stick((0.0, 0.35, 0.45, 1.0), radius=56, name="move")
        self.glass = {}
        n = len(self.buttons)
        for i, b in enumerate(self.buttons):
            x = 1.0 - 0.13 * (n - i)
            self.glass[b] = self.pad.button((x, 0.62 - 0.10 * (i % 2), x + 0.13, 0.92 - 0.10 * (i % 2)), name=b)
        self.glass["start"] = self.pad.button((0.86, 0.0, 1.0, 0.14), name="start")
        self.keys = controls.Controls(self.view, lock=False)
        arrows = {"up": "Up", "down": "Down", "left": "Left", "right": "Right"}
        self.keys.pads.bind({"a": ("z", self.buttons.get("a", "")), "b": ("x", self.buttons.get("b", "")),
                             "x": ("c", self.buttons.get("x", "")), "y": ("c", ""), "rb": ("x", ""), "rt": ("z", ""),
                             "start": ("Return", "Start"), "select": ("Escape", "Leave"),
                             **{k: (v, "") for k, v in arrows.items()}})
        self.slot = saves.Slot(name or title.lower().replace(" ", "_"))
        kept = self.slot.read() or {}
        rows = [tuple(q) for q in kept.get("best", ())] or [tuple(q) for q in best]
        self.best = sorted(rows, key=lambda q: -q[0])[:KEPT]
        self.stick, self.held, self.pressed = (0.0, 0.0), set(), set()
        self.pointer, self._mouse, self._place = None, None, (0.0, 0.0, 1.0)
        self._taps = set()
        self.sky = self.pad.region((0.0, 0.0, 1.0, 1.0), name="point")
        self.state, self.clock, self.since, self.game = "title", 0.0, 0.0, None
        self.letters, self.at, self.running, self.rng = [0, 0, 0], 0, True, random.Random()
        self._left = self._repeat = 0.0
        self._now, self._was, self._bots = ((0.0, 0.0), set()), set(), set()
        self._steps, self.done = (prepare(self), 0.0) if prepare is not None else (None, 1.0)
        if self._steps is not None:
            self.state = "loading"
        self._sounds, self._made, self._music = {}, {}, None
        self._images, self._where, self._texture = {}, {}, None
        self._quads, self.target = [], None

    # ------------------------------------------------------------------ what it's made of
    def pictures(self, more):
        """{name: a picture, or a list of them (its frames)}. A picture can be (picture, x, y): the point in it that
        sprite() puts where it's told to."""
        self._images.update({k: list(v) if isinstance(v, (list, tuple)) else [v] for k, v in more.items()})
        if self._texture is not None:
            self._texture.delete()
            self._texture = None

    def sounds(self, more):
        """{name: samples (tone(), crash(), tune(), or your own at RATE)}."""
        self._sounds.update(more)

    def frames(self, name):
        return len(self._images[name])

    def extent(self, name, frame=0):
        """(how wide, how high) a picture is."""
        a = self._images[name][frame]
        h, w = (a[0] if isinstance(a, tuple) else a).shape[:2]
        return w, h

    def _pack(self):
        """Every picture, and the letters, on one sheet."""
        from procibattle import fonts
        f = fonts.font("pixel", size=7)
        cells, self._points = [], {}
        for k, v in self._images.items():
            for i, a in enumerate(v):
                if isinstance(a, tuple):
                    self._points[(k, i)] = a[1], a[2]
                    a = a[0]
                cells.append(((k, i), a))
        for c, q in f.glyphs.items():
            cells.append((("text", c), np.asarray(f.image[q["y"]:q["y"] + q["h"], q["x"]:q["x"] + q["w"]])))
        n = np.arange(64) - 31.5
        d = np.hypot(n[:, None], n[None])
        disc = np.full((64, 64, 4), 255, np.uint8)
        disc[..., 3] = np.clip(32.0 - d, 0, 1) * 255
        soft = disc.copy()
        soft[..., 3] = np.clip(1.0 - d / 32.0, 0, 1) ** 1.6 * 255
        cells += [(("disc", 0), disc), (("glow", 0), soft), (("white", 0), np.full((4, 4, 4), 255, np.uint8))]
        self._glyphs, self._line = f.glyphs, f
        cells.sort(key=lambda q: -q[1].shape[0])
        wide = 512
        while True:
            x = y = row = 0
            spots = {}
            for k, a in cells:
                h, w = a.shape[:2]
                if x + w + 2 > wide:
                    x, y, row = 0, y + row, 0
                spots[k] = x + 1, y + 1, w, h
                x, row = x + w + 2, max(row, h + 2)
            if y + row <= wide and max(a.shape[1] for _, a in cells) + 2 <= wide:
                break
            wide *= 2
        sheet = np.zeros((wide, wide, 4), np.uint8)
        for k, a in cells:
            x, y, w, h = spots[k]
            if a.shape[2] == 3:
                a = np.dstack((a, np.full((h, w), 255, np.uint8)))
            sheet[y:y + h, x:x + w] = a
        self._where = {k: (x / wide, 1 - y / wide, (x + w) / wide, 1 - (y + h) / wide, w, h)
                       for k, (x, y, w, h) in spots.items()}
        u0, v0, u1, v1, *_ = self._where[("white", 0)]
        self._white = (u0 + u1) / 2, (v0 + v1) / 2
        self._texture = scene.Texture(sheet, smooth=False, repeat=False, mipmaps=False)

    # ------------------------------------------------------------------ to draw with
    def _quad(self, corners, uv, colour):
        u0, v0, u1, v1 = uv
        c = colour if len(colour) == 4 else (*colour, 1.0)
        (ax, ay), (bx, by), (cx, cy), (dx, dy) = corners
        self._quads += (ax, ay, u0, v0, *c, bx, by, u1, v0, *c, cx, cy, u1, v1, *c, dx, dy, u0, v1, *c)

    def facets(self, corners, colours):
        """Many flat pieces at once: (n, 4, 2) where their corners are, and (n, 3) or (n, 4) their colours, 0 to 1.
        What comes later is in front. (facets(), the function, makes people of them.)"""
        if self._texture is None:
            self._pack()
        n = len(corners)
        if n:
            a = np.empty((n, 4, 8), np.float32)
            a[..., :2], a[..., 2:4], a[..., 7] = corners, self._white, 1.0
            a[..., 4:4 + colours.shape[1]] = colours[:, None]
            self._quads.extend(a.ravel().tolist())

    def sprite(self, name, x, y, frame=0, flip=False, colour=(1, 1, 1, 1), grow=1.0, turn=0.0, foot=False, wide=None):
        """A picture with its middle at (x, y), or with foot=True its foot's middle. grow: how much bigger (wide:
        across, if that's not the same); turn: degrees; colour: 0 to 1, and how solid."""
        if self._texture is None:
            self._pack()
        k = name, int(frame) % len(self._images[name])
        u0, v0, u1, v1, w, h = self._where[k]
        across = grow if wide is None else wide
        if k in self._points:
            px, py = self._points[k]
            x, y = x + (w / 2 - px) * across * (-1 if flip else 1), y + (h / 2 - py) * grow
        elif foot:
            y -= h * grow / 2
        w, h = w * across, h * grow
        if flip:
            u0, u1 = u1, u0
        if turn:
            c, s = math.cos(math.radians(turn)) / 2, math.sin(math.radians(turn)) / 2
            a, b = (w * c, w * s), (-h * s, h * c)
            at = [(x + a[0] * i + b[0] * j, y + a[1] * i + b[1] * j) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        else:
            x0, y0 = round(x - w / 2), round(y - h / 2)
            at = (x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)
        self._quad(at, (u0, v0, u1, v1), colour)

    def rect(self, x, y, w, h, colour):
        """A filled rectangle, from its top left."""
        if self._texture is None:
            self._pack()
        self._quad(((x, y), (x + w, y), (x + w, y + h), (x, y + h)), self._white * 2, colour)

    def line(self, x0, y0, x1, y1, colour, thick=1.0):
        if self._texture is None:
            self._pack()
        d = math.hypot(x1 - x0, y1 - y0) or 1.0
        nx, ny = -(y1 - y0) / d * thick / 2, (x1 - x0) / d * thick / 2
        self._quad(((x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)), self._white * 2,
                   colour)

    def disc(self, x, y, r, colour, high=None):
        """A filled circle; high: its other radius, if it's an ellipse."""
        if self._texture is None:
            self._pack()
        h = r if high is None else high
        self._quad(((x - r, y - h), (x + r, y - h), (x + r, y + h), (x - r, y + h)), self._where[("disc", 0)][:4],
                   colour)

    def glow(self, x, y, r, colour, strong=0.7):
        """Light, that falls off from (x, y) to r away."""
        if self._texture is None:
            self._pack()
        self._quad(((x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r)), self._where[("glow", 0)][:4],
                   (*colour[:3], -strong))

    def width(self, text, grow=1):
        if self._texture is None:
            self._pack()
        return sum(self._glyphs.get(c, self._glyphs["?"])["xadvance"] for c in str(text)) * grow

    def text(self, x, y, text, colour=(1, 1, 1, 1), grow=1, at="left", shadow=True):
        """Words, their capitals' top at y. at: "left", "middle" or "right": which of them x is."""
        text, w = str(text), self.width(text, grow)
        x = round(x - (w / 2 if at == "middle" else w if at == "right" else 0))
        c = colour if len(colour) == 4 else (*colour, 1.0)
        for dx, look in ((grow, (0, 0, 0, c[3] * 0.8)), (0, c)) if shadow else ((0, c),):
            across = x + dx
            for ch in text:
                q = self._glyphs.get(ch, self._glyphs["?"])
                u0, v0, u1, v1, gw, gh = self._where[("text", ch if ch in self._glyphs else "?")]
                if ch != " ":
                    x0, y0 = across + q["xoffset"] * grow, y + dx + (q["yoffset"] - self._cap) * grow
                    x1, y1 = x0 + gw * grow, y0 + gh * grow
                    self._quad(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), (u0, v0, u1, v1), look)
                across += q["xadvance"] * grow

    @property
    def _cap(self):
        return self._glyphs["H"]["yoffset"]

    def _flush(self, size, up):
        """What's been drawn, on the GPU."""
        if not self._quads:
            return
        a = np.array(self._quads, np.float32).reshape(-1, 8)
        self._quads = []
        if self._gpu is None:
            self._gpu = g.glGenVertexArrays(1), g.glGenBuffers(1), g.glGenBuffers(1), [0]
        vao, vbo, ibo, room = self._gpu
        g.glBindVertexArray(vao)
        g.glBindBuffer(g.GL_ARRAY_BUFFER, vbo)
        g.glBufferData(g.GL_ARRAY_BUFFER, a.nbytes, a, g.GL_DYNAMIC_DRAW)
        g.glBindBuffer(g.GL_ELEMENT_ARRAY_BUFFER, ibo)
        n = len(a) // 4
        if n > room[0]:
            room[0] = n * 2
            i = (np.arange(room[0], dtype=np.uint32)[:, None] * 4 + np.array((0, 1, 2, 0, 2, 3), np.uint32)).ravel()
            g.glBufferData(g.GL_ELEMENT_ARRAY_BUFFER, i.nbytes, i, g.GL_STATIC_DRAW)
        for loc, many, off in ((0, 2, 0), (1, 2, 8), (2, 4, 16)):
            g.glEnableVertexAttribArray(loc)
            g.glVertexAttribPointer(loc, many, g.GL_FLOAT, False, 32, ctypes.c_void_p(off))
        s = self._shader.use()
        s.set("size", size)
        s.set("up", up)
        s.set("picture", 0)
        self._texture.bind(0)
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_CULL_FACE)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glDrawElements(g.GL_TRIANGLES, n * 6, g.GL_UNSIGNED_INT, ctypes.c_void_p(0))
        g.glDisable(g.GL_BLEND)
        g.glBindVertexArray(0)

    _gpu = None

    # ------------------------------------------------------------------ to be heard
    def play(self, name, volume=1.0, pitch=1.0, pan=0.0):
        """One of its sounds (not while it plays by itself: nobody's there)."""
        if self.state == "demo":
            return None
        s = self._sound(name)
        return s.play(volume=volume, pitch=pitch, pan=pan) if s is not None else None

    def _sound(self, name):
        if name not in self._made:
            a = procgen.audio()
            self._made[name] = None if a is None or name not in self._sounds else \
                a.Sound.from_samples(self._sounds[name], rate=RATE, channels=1)
        return self._made[name]

    def music(self, name=None, volume=0.5):
        """Goes round and round till there's another, or none."""
        if self._music is not None:
            if self._music[0] == name:
                return
            self._music[1].stop()
        self._music = None
        if name is not None and self.state != "demo":
            s = self._sound(name)
            if s is not None:
                self._music = name, s.play(volume=volume, loop=True)

    # ------------------------------------------------------------------ the stick and the buttons
    def _read(self):
        k, held = self.keys, set()
        x, y = self.thumb.value
        x += k.axis(("a", "left"), ("d", "right"))
        y += k.axis(("w", "up"), ("s", "down"))
        n = max(1.0, math.hypot(x, y))
        for b, names in KEYS.items():
            if k.down(*names) or b in self.glass and self.glass[b].held:
                held.add(b)
            if k.tap(*names) or b in self.glass and self.glass[b].pressed:
                self._taps.add(b)                        # (however short: it's there for the step that comes)
        if k.touch and self.sky.fingers and self.state in ("title", "demo", "scores"):
            held.add("start")                            # (anywhere will do)
        self._put((x / n, y / n), held)
        self._point()

    def _point(self):
        """Where a finger or the mouse is, on the screen."""
        k, at = self.keys, None
        if k.touch and self.sky.fingers:
            at = self.sky.fingers[0].x, self.sky.fingers[0].y
        elif not k.touch and k.pointer != self._mouse:
            at, self._mouse = k.pointer if self._mouse is not None else None, k.pointer
        if self._now[0] != (0.0, 0.0):
            self.pointer = None                          # (they've gone back to the stick)
        elif at is not None:
            x, y, grow = self._place
            self.pointer = (at[0] - x) / grow, (at[1] - y) / grow
        if not k.touch and self.pointer is not None:
            for n, b in ((1, "a"), (3, "b")):
                if n in k.buttons:
                    self._now[1].add(b)

    def _put(self, stick, held):
        self._now = stick, self._ways(stick, held)

    @staticmethod
    def _ways(stick, held):
        """The buttons held, and the ways the stick's pushed."""
        held = set(held)
        for name, on in zip(("left", "right", "up", "down"),
                            (stick[0] < -0.5, stick[0] > 0.5, stick[1] < -0.5, stick[1] > 0.5)):
            if on:
                held.add(name)
        return held

    def _feel(self):
        """What's newly pressed, for the step that comes."""
        self.stick, held = self._now
        self.held, self._taps = held | self._taps, set()
        self.pressed, self._was = self.held - self._was, set(self.held)

    # ------------------------------------------------------------------ what goes on
    def _go(self, state):
        self.state, self.since = state, 0.0

    def _load(self):
        """Some more of what prepare() makes."""
        till = time.perf_counter() + 0.04
        while time.perf_counter() < till:
            try:
                self.done = next(self._steps)
            except StopIteration:
                self._steps, self._left = None, 0.0
                self._go("title")
                return

    def start(self):
        """A new go."""
        self._go("play")
        self.game = self.make(self)

    def _step(self):
        self._feel()
        self.clock += STEP
        self.since += STEP
        s, any_ = self.state, self.pressed & {"a", "b", "x", "start"}
        if s in ("title", "demo", "scores"):
            if any_ and self.since > 0.25:
                self._chirp()
                self.start()
            elif s == "demo":
                self.stick, held = self.game.bot()
                self.held = self._ways(self.stick, held)
                self.pressed, self._bots = self.held - self._bots, set(self.held)
                self.game.step(STEP)
                if self.since > 25.0 or self.game.over:
                    self._go("scores")
            elif self.since > (9.0 if s == "title" else 7.0):
                if s == "title":
                    self._go("demo")
                    self.game = self.make(self)
                else:
                    self._go("title")
        elif s == "play":
            if "start" in self.pressed and self.since > 0.25:
                self._go("paused")
                return
            self.game.step(STEP)
            if self.game.over and hasattr(self.game, "revive") and prizes.shelf().read().nickels:
                self._go("coin")
            elif self.game.over:
                self._finished()
        elif s == "coin":
            if self.since > 0.6 and self.pressed & {"a", "b"}:
                if "a" in self.pressed and prizes.shelf().spend("nickel"):
                    self._chirp()
                    self.game.revive()
                    self._go("play")
                else:
                    self._finished()
        elif s == "paused":
            if "start" in self.pressed or "a" in self.pressed:
                self._go("play")
            elif "x" in self.pressed and self._cube() and prizes.shelf().spend("cube"):
                self._chirp()
                self.game.skip()
                self._go("play")
            elif "b" in self.pressed:
                self.music()
                self._go("title")
        elif s == "letters":
            self._initials()

    def _cube(self):
        """How many of the rainbow cube's uses are left, for a game with levels (andopy_gui.prizes)."""
        return prizes.shelf().cube if hasattr(self.game, "skip") else 0

    def _finished(self):
        """The game's over: is it one of the best?"""
        self.music()
        if self.game.score > 0 and (len(self.best) < KEPT or self.game.score > self.best[-1][0]):
            self.at = 0
            self._go("letters")
        else:
            self._go("scores")

    def _chirp(self):
        a = procgen.audio()
        if a is not None:
            procgen.play_samples(mixed(tone(660, 660, 0.07), (0.07, tone(990, 990, 0.16))), 0.6)

    def _initials(self):
        """Up and down for a letter, across or a button for the next."""
        by = ("down" in self.held) - ("up" in self.held)
        if self.pressed & {"up", "down"}:
            self._repeat = 0.35
        elif by:
            self._repeat -= STEP
            by = by if self._repeat <= 0 else 0
            self._repeat = 0.09 if by else self._repeat
        if by:
            self.letters[self.at] = (self.letters[self.at] + by) % len(LETTERS)
        if "left" in self.pressed:
            self.at = max(0, self.at - 1)
        elif "right" in self.pressed:
            self.at = min(2, self.at + 1)
        elif self.pressed & {"a", "b", "x", "start"} and self.since > 0.4:
            self.at += 1
            if self.at > 2:
                self.keep(self.game.score, "".join(LETTERS[i] for i in self.letters))
                self._go("scores")

    def keep(self, score, letters):
        """Puts a score on the table."""
        self.last = int(score), letters
        self.best = sorted([*self.best, self.last], key=lambda q: -q[0])[:KEPT]
        self.slot.write({"best": [list(q) for q in self.best]}, letters)

    last = None

    # ------------------------------------------------------------------ what's seen
    def _show(self):
        W, H, s = self.wide, self.high, self.state
        if s in ("play", "paused", "demo", "letters", "coin") and self.game is not None:
            self.game.draw()
        else:
            self.rect(0, 0, W, H, (0.03, 0.03, 0.07))
            if self.art is not None and s != "loading":
                self.art(self)
        blink = self.clock % 1.0 < 0.65
        if s == "loading":
            self._name(H * 0.17)
            self.rect(W / 2 - 51, H * 0.70, 102, 7, (0.35, 0.38, 0.5))
            self.rect(W / 2 - 50, H * 0.70 + 1, 100, 5, (0.03, 0.03, 0.07))
            self.rect(W / 2 - 50, H * 0.70 + 1, 100 * self.done, 5, (1.0, 0.75, 0.35))
        elif s == "title":
            self._name(H * 0.17)
            y = H * 0.17 + 34
            for row in self._lines(self.about, W - 40):
                self.text(W / 2, y, row, (0.80, 0.84, 0.95), at="middle")
                y += 11
            if blink:
                self.text(W / 2, H * 0.72, "PRESS START", (1.0, 0.9, 0.45), at="middle")
            self.text(W / 2, H - 13, "   ".join(f"{self._called(b)}: {w}" for b, w in self.buttons.items()),
                      (0.62, 0.68, 0.80), at="middle")
        elif s == "scores":
            self._name(H * 0.08)
            self.text(W / 2, H * 0.08 + 34, "THE BEST", (1.0, 0.9, 0.45), at="middle")
            for i, (n, who) in enumerate(self.best):
                y, mine = H * 0.08 + 52 + i * 14, (n, who) == self.last
                c = (1.0, 0.9, 0.45) if mine and blink else (0.95, 0.95, 1.0) if i < 3 else (0.70, 0.74, 0.86)
                self.text(W / 2 - 76, y, f"{i + 1}", c)
                self.text(W / 2 - 50, y, who, c)
                self.text(W / 2 + 76, y, f"{n:,}", c, at="right")
            if blink:
                self.text(W / 2, H - 16, "PRESS START", (0.80, 0.84, 0.95), at="middle")
        elif s == "demo":
            if blink:
                self.text(W / 2, H * 0.5, "PRESS START", (1.0, 0.9, 0.45), at="middle")
        elif s == "paused":
            self.rect(0, 0, W, H, (0, 0, 0, 0.55))
            self.text(W / 2, H * 0.40, "PAUSED", (1, 1, 1), 2, "middle")
            self.text(W / 2, H * 0.55, f"{self._called('a')}: go on    {self._called('b')}: give up", (0.8, 0.85, 1.0),
                      at="middle")
            if self._cube():
                self.text(W / 2, H * 0.64, f"{self._called('x')}: the rainbow cube clears this level ({self._cube()})",
                          prizes.COLOURS[int(self.clock * 6) % len(prizes.COLOURS)], at="middle")
        elif s == "coin":
            self.rect(0, 0, W, H, (0, 0, 0.02, 0.72))
            self.text(W / 2, H * 0.30, "ONE MORE GO?", (1.0, 0.9, 0.45), 2, "middle")
            for r, c in ((15, (0.40, 0.42, 0.46)), (14, (0.80, 0.82, 0.86)), (12, (0.60, 0.62, 0.67))):
                self.disc(W / 2, H * 0.50, r, c)
            self.text(W / 2, H * 0.50 - 3, "1UP", (1, 1, 1), at="middle")
            self.text(W / 2, H * 0.64, f"{self._called('a')}: use your nickel    {self._called('b')}: keep it",
                      (0.8, 0.85, 1.0), at="middle")
        elif s == "letters":
            self.rect(0, 0, W, H, (0, 0, 0.02, 0.72))
            self.text(W / 2, H * 0.20, "ONE OF THE BEST!", (1.0, 0.9, 0.45), 2, "middle")
            self.text(W / 2, H * 0.32, f"{self.game.score:,}", (1, 1, 1), 2, "middle")
            for i, n in enumerate(self.letters):
                x, on = W / 2 + (i - 1) * 34, i == self.at
                self.text(x, H * 0.52, LETTERS[n], (1.0, 0.9, 0.45) if on else (1, 1, 1), 3, "middle")
                if on:
                    for y, way in ((H * 0.52 - 12, -1), (H * 0.52 + 32, 1)):
                        for q in range(4):
                            self.rect(x - 4 + q, y + (q if way > 0 else -q), 8 - 2 * q, 1, (1.0, 0.9, 0.45))
            self.text(W / 2, H * 0.78, "Your letters: the stick, then a button", (0.8, 0.85, 1.0), at="middle")

    def _called(self, b):
        """What a button's called on what they're playing with."""
        k = self.keys
        return b.upper() if k.pads.active or k.touch else {"a": "Z", "b": "X", "x": "C", "start": "Enter"}[b]

    def _name(self, y):
        """The title, its letters bobbing."""
        grow = 3 if self.width(self.title, 3) < self.wide - 16 else 2
        x = self.wide / 2 - self.width(self.title, grow) / 2
        for i, c in enumerate(self.title):
            k = 0.5 + 0.5 * math.sin(self.clock * 2.4 - i * 0.45)
            self.text(x, y + round(2 * k), c, (1.0, 0.62 + 0.30 * k, 0.25 + 0.45 * k), grow)
            x += self.width(c, grow)

    def _lines(self, text, room):
        out, row = [], ""
        for w in text.split():
            if row and self.width(row + " " + w) > room:
                out.append(row)
                row = w
            else:
                row = (row + " " + w).strip()
        return out + [row] if row else out

    def _thumbs(self, f):
        """Where thumbs go, for somebody without a stick."""
        if not self.keys.touch or self.keys.pads.active:
            return
        r = self.thumb.radius_px
        c = self.thumb.center or (f.width * 0.15, f.height * 0.76)
        vx, vy = self.thumb.value
        self.disc(*c, r, (1, 1, 1, 0.12))
        self.disc(c[0] + vx * r, c[1] + vy * r, r * 0.42, (1, 1, 1, 0.35))
        grow = max(1, round(self.pad.scale * 2))
        for n, b in self.glass.items():
            x0, y0, x1, y1 = b.rect()
            x, y = (x0 + x1) / 2, (y0 + y1) / 2
            r = min(x1 - x0, y1 - y0) * 0.45
            self.disc(x, y, r, (1, 1, 1, 0.34 if b.held else 0.14))
            self.text(x, y - 3.5 * grow, "II" if n == "start" and self.state == "play" else n.upper(), (1, 1, 1, 0.8),
                      grow, "middle", False)

    def frame(self, f):
        """One frame, for gl.run()."""
        if self.target is None:
            self._shader = scene.Shader(_VS, _FS)
            self._tube = scene.Shader(_VS, _GLASS)
            self.target = scene.RenderTarget(self.wide, self.high)
            if self._texture is None:
                self._pack()
        self.keys.update(playing=True)
        self._read()
        if self.keys.tap("escape"):
            if self.state in ("play", "paused"):
                self._go("title" if self.state == "paused" else "paused")
                if self.state == "title":
                    self.music()
            else:
                self.running = False
        self._left = min(self._left + f.dt, 0.1)
        if self.state == "loading":
            self._load()
        while self._left >= STEP and self.state != "loading":
            self._left -= STEP
            self._step()
        self._show()
        with self.target:
            scene.clear((0, 0, 0, 1))
            self._flush(self.size, -1.0)
        scene.clear((0.012, 0.012, 0.018, 1))
        k = min(f.width / self.wide, f.height / self.high)
        w, h = self.wide * k, self.high * k
        x, y = (f.width - w) / 2, (f.height - h) / 2 if f.width >= f.height * 0.9 else f.height * 0.06
        self._quads, self._place = [], (x, y, k)
        self._quad(((x, y), (x + w, y), (x + w, y + h), (x, y + h)), (0.0, 1.0, 1.0, 0.0), (1, 1, 1, 1))
        kept = self._shader, self._texture
        self._shader, self._texture = self._tube, self.target.texture
        s = self._tube.use()
        s.set("pixels", self.size)
        s.set("zoom", max(1.0, k))
        self._flush((f.width, f.height), -1.0)
        self._shader, self._texture = kept
        self._thumbs(f)
        self._flush((f.width, f.height), -1.0)
        self.ui.new_frame(f)                             # (for whatever else has something to say)
        self.ui.render()
        self.keys.end_frame()
        return self.running

    def play_forever(self):
        """Till its window's closed."""
        gl.run(self.view, self.frame)
