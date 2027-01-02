"""Houses, and whatever else stands still, built of parts: every part is a step, and the steps are the building.

    from procibattle.joinery import Building

    COLOURS = {"plaster": ("concrete", (0.80, 0.76, 0.66)), "oak": ("boards", (0.36, 0.22, 0.12)),
               "slate": ("shingles", (0.22, 0.25, 0.30)), "glass": ("glass", (0.45, 0.62, 0.70))}

    def build():
        b = Building("cottage", COLOURS)
        b.floor((0, 0, 0), (6, 0.2, 5), "oak")
        b.wall((0, 0.2, 2.4), (6, 2.6, 0.2), "plaster")                    # size: long, high, thick
        b.wall((0, 0.2, -2.4), (6, 2.6, 0.2), "plaster")
        b.wall((2.9, 0.2, 0), (4.6, 2.6, 0.2), "plaster", turn=90)
        b.wall((-2.9, 0.2, 0), (4.6, 2.6, 0.2), "plaster", turn=90)
        b.door((1, 0.2, 2.4), (0.9, 2.05, 0.2), "oak", "oak")              # it makes its own hole
        b.window((-1.2, 1.1, 2.4), (1.2, 1.1, 0.2), "glass", "oak", kind="arched")
        b.roof((0, 2.8, 0), (6, 1.8, 5), "slate", "plaster", kind="gable", over=0.3)
        b.can((2, 0, -1.5), (0.7, 6, 0.7), "plaster")
        b.can((2, 3, -1.5), (0.4, 4, 0.4), how="cut")                      # a chimney's flue
        return b

Metres, +Y up. `at` is the middle of a thing's foot; `size` is how wide (x), high (y) and deep (z); `turn` is degrees
about Y, or about Y, X and Z. What there is (SPEC has every number, and how far it goes):

    primitives    box, wedge, pyramid, can, ball, dome, torus, tube, prism, stairs, slab (any outline)
    parts         floor, wall, door, window, roof, column, rail
    ships         chamber, corridor, airlock, hatch, hangar, porthole, crawlway, shaft, lift, and what's in them
                  (hullparts.py)
    kit           any of procibattle's models, by its name: kit("kitbash/pipe", at)
    mesh          a form that's none of these, one of the building's own shapes: mesh("statue", at, colour)

how     "add" (it's just there), "cut" (it's taken out of all that came before), "join" (one solid with what came just
        before), "common" (of what came just before, only what's in this too). of="chimney" does that to the things of
        that name instead. A cut with no colour shows what it's cut out of
scale   so much bigger, each way: (2, 1, 1)
name    things of one name go together

b.prop("chair") says that the things named chair, together, stand there loose: they can be picked up and thrown.
shapes={"statue": text} are the free forms, in short texts (b.shape(name, points, triangles) makes one): housein.py
brings houses from other programs, and those are what's neither box nor slab in them.

A door or a window makes a hole in whatever its middle's in, whether that was there first or not.

    b.things()            [Thing]: what's to be seen, what's solid, and what moves
    b.solid()             a hifi.geo.Solid; b.made(): a made.Made, for the Game Maker, procgen.Rig and a .glb
    b.text()              this very file. b.break_up(i): a part's own primitives, in its place
    strip(b), rebuild(d)  to give it to others: names and numbers, and no code. What comes from others is checked, and
                          the file's written anew by whoever got it

A roof's foot is the top of the walls, and its size what they stand round; a dome or a cone is for a round room.

For building it: b.do(step), b.put(i, step), b.take(i), b.undo(), b.redo(), b.ray(at, way). Needs numpy.
"""
import base64
import json
import math
import re
import struct
import zlib

import numpy as np

from . import csg, hullparts, made, signing
from .hifi import surfaces

FAR = 200.0                                              # metres: nothing's further off, or bigger, than that
MOST_STEPS, MOST_COLOURS, MOST_POINTS, MOST_FACES = 3000, 64, 64, 400_000
MOST_WORK = 3_000_000                                    # sides looked at, for all that's cut and joined
MOST_SHAPES, MOST_TRIANGLES, MOST_TEXT = 1000, 60_000, 1_200_000           # free forms: how many; all together
CRUST, SOLID = 0.02, 160                                 # what's hollow is so thick, and to walk into, of so many sides
HOWS = ("add", "cut", "join", "common")
DOORS, WINDOWS = ("plain", "panelled", "glazed", "double", "opening", "arch"), ("plain", "arched", "round")
ROOFS = ("flat", "shed", "gable", "hip", "arched", "dome", "cone")
THIN = 0.012


class JoineryError(ValueError):
    """A step or a building that can't be, with why."""


# (field, how many numbers (-2: a row of pairs) or the words it can be, from, to, usually)
_AT, _TURN = ("at", 3, -FAR, FAR, None), ("turn", 3, -360.0, 360.0, (0.0, 0.0, 0.0))
_SIZE, _SCALE = ("size", 3, 0.001, FAR, None), ("scale", 3, 0.01, 100.0, (1.0, 1.0, 1.0))
_SHAPE = (_AT, _SIZE)
_LAST = (_TURN, _SCALE, ("how", HOWS, 0, 0, "add"))


def _whole(name, lo, hi, usual):
    return name, 1, lo, hi, usual


SPEC = {
    "box": (*_SHAPE, ("top", 2, 0.0, 10.0, (1.0, 1.0)), ("shift", 2, -FAR, FAR, (0.0, 0.0)), *_LAST),
    "wedge": (*_SHAPE, *_LAST),
    "pyramid": (*_SHAPE, _whole("sides", 3, 32, 4), *_LAST),
    "can": (*_SHAPE, ("top", 1, 0.0, 10.0, 1.0), _whole("sides", 3, 64, 24), *_LAST),
    "prism": (*_SHAPE, _whole("sides", 3, 32, 6), *_LAST),
    "ball": (*_SHAPE, _whole("sides", 6, 48, 20), *_LAST),
    "dome": (*_SHAPE, _whole("sides", 6, 48, 20), *_LAST),
    "torus": (*_SHAPE, ("arc", 1, 5.0, 360.0, 360.0), _whole("sides", 6, 64, 28), *_LAST),
    "tube": (*_SHAPE, ("thick", 1, 0.001, FAR, 0.1), ("arc", 1, 5.0, 360.0, 360.0), _whole("sides", 6, 64, 28),
             *_LAST),
    "stairs": (*_SHAPE, _whole("steps", 1, 60, 12), *_LAST),
    "slab": (_AT, ("outline", -2, -FAR, FAR, None), ("high", 1, 0.001, FAR, 0.2), *_LAST),
    "floor": (*_SHAPE, *_LAST),
    "wall": (*_SHAPE, *_LAST),
    "door": (*_SHAPE, ("kind", DOORS, 0, 0, "plain"), ("open", 1, -170.0, 170.0, 100.0), _TURN),
    "window": (*_SHAPE, ("kind", WINDOWS, 0, 0, "plain"), ("panes", 2, 1, 12, (2.0, 2.0)), _TURN),
    "roof": (*_SHAPE, ("kind", ROOFS, 0, 0, "gable"), ("over", 1, 0.0, 5.0, 0.3), ("thick", 1, 0.01, 2.0, 0.15), _TURN,
             _SCALE),
    "column": (*_SHAPE, _whole("sides", 3, 64, 20), _TURN),
    "rail": (*_SHAPE, ("every", 1, 0.03, 10.0, 0.12), _TURN),
    "hatch": (*_SHAPE, ("kind", hullparts.HATCHES, 0, 0, "double"), _TURN),
    "hangar": (*_SHAPE, ("kind", hullparts.HANGARS, 0, 0, "plain"), _TURN),
    "porthole": (*_SHAPE, ("kind", hullparts.PORTS, 0, 0, "round"), _TURN),
    "lift": (*_SHAPE, ("storey", 1, 2.5, 20.0, 3.0), _TURN),
    **{_k: (*_SHAPE, _TURN) for _k in hullparts.NAMES if _k not in ("hatch", "hangar", "porthole", "lift")},
    "kit": (_AT, _TURN, _SCALE),
    "mesh": (_AT, _TURN, _SCALE),
}
NAMES = tuple(SPEC)
PRIMITIVES, PARTS = NAMES[:NAMES.index("floor")], NAMES[NAMES.index("floor"):]
WHOLE = ("sides", "steps", "panes")
# materials that show on a building's model, and how many of their pictures (hifi.surfaces) go across a tile of its
# atlas
COVERS = {"brick": 2, "blocks": 1, "boards": 1, "tiles": 1, "shingles": 1, "concrete": 1, "rock": 1}
TRIMMED = ("door", "window", "roof", "column", "rail", *hullparts.NAMES)          # those have a second colour
_ASSET = re.compile(r"(?!mine/)[a-z0-9_]{1,40}/[a-z0-9_]{1,60}")


class Step:
    """One thing that was put there: s["at"], s["size"]..., s.name, s.colour and s.trim (numbers in the building's
    colours, or -1), s.label (its name), s.of, and for a kit's model s.asset."""
    __slots__ = ("name", "colour", "trim", "fields", "label", "of", "asset", "key")

    def __init__(self, name, colour, trim, fields, label="", of="", asset=""):
        self.name, self.colour, self.trim, self.fields = name, colour, trim, fields
        self.label, self.of, self.asset = label, of, asset
        self.key = name, colour, trim, tuple(fields.values()), label, of, asset

    def __getitem__(self, field):
        return self.fields[field]

    how = property(lambda self: self.fields.get("how", "add"))

    def but(self, colour=None, trim=None, label=None, of=None, **fields):
        """The same, with something else about it."""
        return step(self.name, self.colour if colour is None else colour, self.trim if trim is None else trim,
                    self.label if label is None else label, self.of if of is None else of, self.asset,
                    **{**self.fields, **fields})

    def __eq__(self, other):
        return isinstance(other, Step) and self.key == other.key

    def __hash__(self):
        return hash(self.key)

    def __repr__(self):
        return f"<{self.name} {self.label} at {self.fields.get('at')}>"

    @property
    def matrix(self):
        """From its own metres to the building's, 4x4."""
        m = np.eye(4)
        m[:3, :3] = _turned(self["turn"]) * np.array(self.fields.get("scale", (1.0, 1.0, 1.0)))
        m[:3, 3] = self["at"]
        return m


def _turned(turn):
    return made.turned(turn)


def step(name, colour=-1, trim=-1, label="", of="", asset="", **fields):
    """A Step, checked, and rounded to a tenth of a millimetre: what's kept is what's built."""
    if name not in SPEC:
        raise JoineryError(f"there's no {name!r}: it's one of {', '.join(NAMES)}")
    got = {}
    for field, n, lo, hi, usual in SPEC[name]:
        v = fields.pop(field, usual)
        if v is None:
            raise JoineryError(f"{name}: how about its {field}?")
        if isinstance(n, tuple):
            if v not in n:
                raise JoineryError(f"{name}: {field} is one of {', '.join(n)}, not {str(v)[:30]!r}")
            got[field] = v
            continue
        try:
            v = [float(q) for q in np.asarray(v, float).ravel()]
        except (TypeError, ValueError):
            raise JoineryError(f"{name}: {field} is made of numbers") from None
        if len(v) == 1 and n == 3:
            v = [v[0], 0.0, 0.0] if field == "turn" else v * 3
        if n == -2 and (len(v) % 2 or not 6 <= len(v) <= 2 * MOST_POINTS) or n > 0 and len(v) != n:
            much = f"{n} numbers" if n > 0 else f"3 to {MOST_POINTS} places (x, z)"
            raise JoineryError(f"{name}: {field} is {much}")
        if not all(math.isfinite(q) and lo - 1e-9 <= q <= hi + 1e-9 for q in v):
            raise JoineryError(f"{name}: {field} is from {lo} to {hi}")
        v = [round(q) if field in WHOLE else round(q, 4) + 0.0 for q in v]
        got[field] = v[0] if n == 1 else tuple(v) if n > 0 else tuple(zip(v[::2], v[1::2]))
    if fields:
        raise JoineryError(f"{name} has no {', '.join(fields)}")
    if name == "kit" and not _ASSET.fullmatch(str(asset)):
        raise JoineryError(f"{str(asset)[:40]!r} is none of the kits' models")
    if name == "mesh" and not _label(asset):
        raise JoineryError("mesh: which of the building's shapes?")
    if name == "tube" and got["thick"] >= min(got["size"][0], got["size"][2]) / 2 - 1e-4:
        raise JoineryError("tube: it's thicker than there's room for")
    if name == "torus" and got["size"][1] >= min(got["size"][0], got["size"][2]) / 2:
        raise JoineryError("torus: its bar (as thick as it's high) has to leave a hole")
    if name in hullparts.NAMES and any(a < b for a, b in zip(got["size"], hullparts.LEAST.get(name, (0.1, 0.1, 0.02)))):
        raise JoineryError(f"{name}: it's too small to be one")
    if name == "slab":
        try:
            csg.slab(got["outline"], got["high"], 0)
        except ValueError as e:
            raise JoineryError(f"slab: {e}") from None
    how = got.get("how", "add")
    if name != "kit" and colour < 0 and how != "cut":
        raise JoineryError(f"{name}: what colour?")
    if of and how == "add":
        raise JoineryError(f"{name}: of what, to do what to it?")
    return Step(name, int(colour) if name != "kit" else -1, int(trim) if name in TRIMMED else -1, got,
                _label(label), _label(of), str(asset) if name in ("kit", "mesh") else "")


def _label(s):
    if s and not re.fullmatch(r"[a-z0-9][a-z0-9 _-]{0,31}", str(s)):
        raise JoineryError(f"a name is up to 32 small letters, numbers and spaces, not {str(s)[:40]!r}")
    return str(s or "")


# --------------------------------------------------------------------------- what each step is, on its foot at 0, 0, 0

def shape_of(s):
    """A primitive's csg.Shape, before it's turned and put anywhere."""
    f, c = s.fields, s.colour if s.colour >= 0 else None
    if s.name == "slab":
        return csg.slab(f["outline"], f["high"], c)
    x, y, z = f["size"]

    def oval(shape, wide=1.0):
        return shape.moved(np.diag((x / wide, 1.0, z / wide, 1.0)))
    if s.name == "box":
        return csg.box((x, y, z), c, f["top"], f["shift"])
    if s.name in ("floor", "wall"):
        return csg.box((x, y, z), c)
    if s.name == "wedge":
        return csg.wedge((x, y, z), c)
    if s.name == "pyramid":
        return csg.pyramid((x, y, z), c, f["sides"])
    if s.name == "can":
        return oval(csg.can(0.5, 0.5 * f["top"], y, f["sides"], c))
    if s.name == "prism":
        return oval(csg.can(0.5, 0.5, y, f["sides"], c, smooth=False))
    if s.name in ("ball", "dome"):
        rows = max(4, f["sides"] // 2 // 2 * 2)
        return csg.ball((x, y, z), c, f["sides"], rows, half=s.name == "dome")
    if s.name == "torus":
        return oval(csg.torus((x - y) / 2, y / 2, c, f["arc"], f["sides"], max(6, f["sides"] // 2 // 2 * 2)), x)
    if s.name == "tube":
        return oval(csg.tube(x / 2, x / 2 - f["thick"], y, c, f["arc"], f["sides"]), x)
    return csg.stairs((x, y, z), f["steps"], c)


def _bow(kind, wide, high, deep):
    """The outline of an opening as primitives: [(name, at, size, fields)], from its foot."""
    if kind == "round":
        return [("can", (0, high / 2, -deep / 2), (wide, deep, high), {"turn": (0, 90, 0), "sides": 32})]
    if kind != "arched":
        return [("box", (0, 0, 0), (wide, high, deep), {})]
    r = min(wide / 2, high - 0.01)
    round_ = [math.pi * k / 16 for k in range(17)]
    outline = [(-wide / 2, 0), (wide / 2, 0)] + [(wide / 2 * math.cos(a), high - r + r * math.sin(a)) for a in round_]
    return [("slab", (0, 0, deep / 2), None, {"turn": (0, -90, 0), "outline": outline, "high": deep})]


def _part(s):
    """A part's primitives: ([(name, at, size, colour, fields)] that are taken out of what it's in, those that stay,
    those that swing: [(its hinge, how far, rows)])."""
    f, c, t = s.fields, s.colour, s.trim if s.trim >= 0 else s.colour
    x, y, z = f["size"]
    holes, stay, swing = [], [], []

    def put(name, at, size, colour, **more):
        stay.append((name, at, size, colour, more))

    def hole(kind, wide, high):
        for name, at, size, more in _bow(kind, wide, high, max(z * 3, 0.6)):
            holes.append((name, at, size, -1, more))

    def frame(kind, wide, high, w, deep, foot):
        """Round an opening, inside it."""
        if kind == "round":
            put("tube", (0, high / 2, -deep / 2), (wide, deep, high), t, thick=w, sides=32, turn=(0, 90, 0))
            return
        r = min(wide / 2, high - 0.01) if kind == "arched" else 0.0
        up = high - r - (0 if r else w) - (w if foot else 0)
        for a in (-1, 1) if up > 0.002 else ():          # (a low, wide arch springs from its sill)
            put("box", (a * (wide - w) / 2, w if foot else 0, 0), (w, up, deep), t)
        if foot:
            put("box", (0, 0, 0), (wide, w, deep), t)
        if r:                                            # (half a pipe on its side, over the uprights)
            put("tube", (0, high - r, deep / 2), (wide, deep, 2 * r), t, thick=w, arc=180, sides=32, turn=(0, -90, 0))
        else:
            put("box", (0, high - w, 0), (wide, w, deep), t)

    if s.name == "door":
        kind, w, deep = f["kind"], min(0.07, x / 8, y / 8), z + 0.03
        shape = "arched" if kind == "arch" else "plain"
        hole(shape, x, y)
        frame(shape, x, y, w, deep, False)
        if kind not in ("opening", "arch"):
            wide, high, thin = x - 2 * w - 0.008, y - w - 0.010, min(0.045, z)
            leaves = [(1, wide)] if kind != "double" else [(1, wide / 2 - 0.002), (-1, wide / 2 - 0.002)]
            for a, lw in leaves:                         # a: it hangs on the left (-x) as one looks at +z, or the right
                pin = (-a * wide / 2, 0.004, 0.0)
                swing.append((pin, a * f["open"], _leaf(kind, a, lw, high, thin, c, t)))
    elif s.name == "window":
        kind, w, deep = f["kind"], min(0.06, x / 8, y / 8), z + 0.03
        hole(kind, x, y)
        frame(kind, x, y, w, deep, True)
        g = min(0.012, z)
        for name, at, size, more in _bow(kind, x - w, y - w, g):
            put(name, (at[0], at[1] + w / 2, at[2]), size, c, **more)
        nx, ny = f["panes"]
        r = min(x / 2, y - 0.01)
        for k in range(1, nx):
            a = x * (k / nx - 0.5)
            lo, hi = w, y - w
            if kind == "arched":
                hi = y - r + r * math.sqrt(max(0.0, 1 - (a / (x / 2)) ** 2)) - w * 0.8
            elif kind == "round":
                h = y / 2 * math.sqrt(max(0.0, 1 - (a / (x / 2)) ** 2)) - w * 0.8
                lo, hi = y / 2 - h, y / 2 + h
            put("box", (a, lo, 0), (w / 2, max(0.01, hi - lo), min(deep * 0.5, 0.05)), t)
        for k in range(1, ny):
            b = y * k / ny
            wide = x - 2 * w
            if kind == "round" or kind == "arched" and b > y - r:
                up = (b - y / 2) / (y / 2) if kind == "round" else (b - (y - r)) / r
                wide = x * math.sqrt(max(0.0, 1 - up * up)) - 1.6 * w
            put("box", (0, b - w / 4, 0), (max(0.01, wide), w / 2, min(deep * 0.5, 0.05) - 0.004), t)
        if kind == "plain":
            put("box", (0, -0.04, deep / 2 + 0.03), (x + 0.12, 0.04, 0.10), t)
    elif s.name == "column":
        foot = min(y * 0.12, x * 0.35)
        put("box", (0, 0, 0), (x, foot, z), t)
        put("can", (0, foot, 0), (x * 0.8, y - 2 * foot, z * 0.8), c, top=0.86, sides=f["sides"])
        put("box", (0, y - foot, 0), (x, foot, z), t)
    elif s.name == "rail":
        top = min(0.06, y / 5)
        put("box", (0, y - top, 0), (x, top, z), t)
        many = max(1, round(x / f["every"]))
        many = min(many, 400)
        for k in range(many + 1):
            post = k in (0, many)
            w = min(z * (0.9 if post else 0.5), f["every"] * 0.8)
            put("box", ((x - w) * (k / many - 0.5), 0, 0), (w, y - top, w), t if post else c)
    return holes, stay, swing


def _leaf(kind, a, wide, high, thin, c, t):
    """A door's leaf, from its hinge: a is which way it goes from there."""
    rows, mid = [], a * wide / 2

    def put(name, at, size, colour, **more):
        rows.append((name, at, size, colour, more))
    if kind == "glazed":
        w = min(0.10, wide / 5)
        for k in (0, 1):
            put("box", (a * (w / 2 + k * (wide - w)), 0, 0), (w, high, thin), t)
        for y0, h in ((0, w * 2), (high - w, w)):
            put("box", (mid, y0, 0), (wide - 2 * w, h, thin), t)
        put("box", (mid, w * 2, 0), (wide - 2 * w, high - 3 * w, 0.01), c)
    else:
        put("box", (mid, 0, 0), (wide, high, thin), c)
        if kind != "plain":
            for y0, h in ((0.10, 0.34), (0.50, 0.42)):
                for k in (-1, 1):
                    for z in (-1, 1):
                        put("box", (mid + k * wide * 0.22, high * y0, z * thin / 2), (wide * 0.32, high * h, THIN), t)
    for z in (-1, 1):
        put("ball", (a * (wide - 0.07), min(1.0, high * 0.5) - 0.03, z * (thin / 2 + 0.035)), (0.06, 0.06, 0.06), t,
            sides=12)
        put("can", (a * (wide - 0.07), min(1.0, high * 0.5), z * thin / 2), (0.022, 0.03, 0.022), t, sides=8,
            turn=(0 if z > 0 else 180, 90, 0))
    return rows


def _roof(s):
    """A roof as csg shapes: [(shape, colour)]. Its foot is the top of the walls."""
    f, c, t = s.fields, s.colour, s.trim if s.trim >= 0 else s.colour
    (x, y, z), over, thick, kind = f["size"], f["over"], f["thick"], f["kind"]
    wide, deep = x + 2 * over, z + 2 * over

    def along(outline, long, look):                      # an outline [(z, y)], drawn along x
        n = len(outline)
        pts = [(e * long / 2, v, u) for e in (-1, 1) for u, v in outline]
        return csg.convex(pts, [tuple(range(n)), tuple(range(n, 2 * n))] +
                          [(k, (k + 1) % n, (k + 1) % n + n, k + n) for k in range(n)], look)

    def lid(corners):                                    # a slope: its corners from below, and as thick upright
        n = len(corners)
        pts = list(corners) + [(a, b + thick, d) for a, b, d in corners]
        return csg.convex(pts, [tuple(range(n)), tuple(range(n, 2 * n))] +
                          [(k, (k + 1) % n, (k + 1) % n + n, k + n) for k in range(n)], c)
    inner = min(0.2, x / 4)
    if kind == "flat":
        out = [csg.box((wide, thick, deep), c)]
        if y > thick + 0.02:                             # (with a wall round it, if there's height for one)
            w = min(0.2, wide / 6, deep / 6)
            ring = csg.cut(csg.box((wide, y - thick, deep), t), csg.box((wide - 2 * w, y + 1, deep - 2 * w), None)
                           .moved(_lift(-0.5)), t)
            out.append(ring.moved(_lift(thick)))
        return out
    if kind == "shed":
        k = y / z
        low, high = -over * k, y + over * k
        out = [along([(-deep / 2, low), (deep / 2, high), (deep / 2, high + thick), (-deep / 2, low + thick)], wide, c)]
        for e in (-1, 1):
            out.append(along([(-z / 2, 0), (z / 2, 0), (z / 2, y)], inner, t).moved(_lift(0, e * (x - inner) / 2)))
        if y > 0.02:
            out.append(csg.box((x - 2 * inner, y * (1 - inner / z), inner), t, ).moved(_lift(0, 0, (z - inner) / 2)))
        return out
    if kind == "gable":
        k = 2 * y / z
        low = -over * k
        out = [along([(0, y), (e * deep / 2, low), (e * deep / 2, low + thick), (0, y + thick)], wide, c)
               for e in (-1, 1)]
        for e in (-1, 1):
            out.append(along([(-z / 2, 0), (z / 2, 0), (0, y)], inner, t).moved(_lift(0, e * (x - inner) / 2)))
        return out
    if kind == "hip":
        turn = x < z                                     # (its ridge goes the long way)
        a, b = (z, x) if turn else (x, z)
        k = 2 * y / b
        A, B, low, ridge = a / 2 + over, b / 2 + over, -over * k, (a - b) / 2
        flat = ridge < 1e-3
        out = []
        for e in (-1, 1):
            out.append(lid([(-A, low, e * B), (A, low, e * B)] + ([(0, y, 0)] if flat else
                                                                  [(ridge, y, 0), (-ridge, y, 0)])))
            out.append(lid([(e * A, low, -B), (e * A, low, B), (e * max(ridge, 0), y, 0)]))
        return [q.moved([[0, 0, 1, 0], [0, 1, 0, 0], [-1, 0, 0, 0], [0, 0, 0, 1]]) for q in out] if turn else out
    if kind == "arched":
        half = csg.tube(0.5, 0.5 * (1 - 2 * thick / deep), wide, c, 180, 32)
        up = [[0, 1, 0, -wide / 2], [0, 0, 2 * (y + thick), 0], [deep, 0, 0, 0], [0, 0, 0, 1]]
        out, tall = [half.moved(up)], (y + thick) * (1 - 2 * thick / deep)
        for e in (-1, 1):
            end = csg.tube(0.5, 0.0, inner, t, 180, 32)
            up = [[0, 1, 0, e * (x - inner) / 2 - inner / 2], [0, 0, 2 * tall, 0], [deep - 2 * thick, 0, 0, 0],
                  [0, 0, 0, 1]]
            out.append(end.moved(up))
        return out
    if kind == "dome":
        shell = csg.ball((wide, y + thick, deep), c, 28, 14, half=True)
        return [csg.cut(shell, csg.ball((wide - 2 * thick, y, deep - 2 * thick), None, 28, 14, half=True), c)]
    return [csg.can(0.5, 0.0, y + thick, 28, c).moved(np.diag((wide, 1.0, deep, 1.0)))]


def _lift(y, x=0.0, z=0.0):
    return [[1, 0, 0, x], [0, 1, 0, y], [0, 0, 1, z], [0, 0, 0, 1]]


def _prim(row):
    """A part's row as a Step."""
    name, at, size, colour, more = row
    more = dict(more)
    if colour < 0:
        more["how"] = "cut"
    if size is not None:
        more["size"] = size
    return step(name, colour, at=at, **more)


# --------------------------------------------------------------------------- the building

def unpacked(text):
    """(points, triangles) of a free form's text (made.pack's), from whoever it is: a JoineryError if it's none."""
    try:
        z = zlib.decompressobj()
        d = z.decompress(base64.b85decode(re.sub(r"\s", "", text)), 24 * MOST_TRIANGLES)
        flags, n, many = struct.unpack_from("<BII", d)
        if flags or z.unconsumed_tail or not 3 <= n <= 3 * MOST_TRIANGLES or not 1 <= many <= MOST_TRIANGLES or \
                len(d) != struct.calcsize("<BII6f") + 6 * n + 12 * many:
            raise ValueError
        p, tris = made.unpack(text)[:2]
        if not np.isfinite(p).all() or np.abs(p).max() > FAR or tris.min() < 0 or tris.max() >= n:
            raise ValueError
    except (ValueError, TypeError, struct.error, zlib.error):
        raise JoineryError("a shape's text is none") from None
    return p, tris


def _free(p, tris):
    """A free form's csg.Shape: what's seen are its triangles, and what's solid is a crust under them (or all of it, if
    it bulges nowhere inwards)."""
    n = np.cross(p[tris[:, 1]] - p[tris[:, 0]], p[tris[:, 2]] - p[tris[:, 0]])
    size = np.linalg.norm(n, axis=1)
    tris, n, size = tris[size > 1e-9], n[size > 1e-9], size[size > 1e-9]
    if not len(tris):
        raise JoineryError("a shape has nothing to it")
    way = n / size[:, None]
    # round where it bends little: a corner's normal is that of the faces round it that lie much as this one does
    order = np.argsort(tris.ravel(), kind="stable")
    ends = np.searchsorted(tris.ravel()[order], np.arange(len(p) + 1))
    faces = []
    for k, t in enumerate(tris.tolist()):
        nor, bent = [], False
        for v in t:
            near = order[ends[v]:ends[v + 1]] // 3
            near = near[way[near] @ way[k] > 0.8]
            q = n[near].sum(0)
            q = q / max(float(np.linalg.norm(q)), 1e-12)
            bent |= float(q @ way[k]) < 0.9999
            nor.append(tuple(q.tolist()))
        faces.append(csg.Face([tuple(p[v].tolist()) for v in t], 0, nor if bent else None))
    far = (way * p[tris[:, 0]]).sum(1)
    size = float(np.linalg.norm(np.ptp(p, 0)))
    if len(tris) <= 400 and (way @ p.T <= far[:, None] + 2e-4 * size).all() and \
            abs((n * p[tris[:, 0]]).sum()) / 6 > 1e-3 * float(np.prod(np.ptp(p, 0))):
        return csg.Shape(faces, [csg.Convex(faces)])
    if len(tris) > SOLID:
        from .convert import thin
        tris = thin(p, tris, SOLID)
    pieces = []
    for t in tris.tolist():
        a = p[t]
        n = np.cross(a[1] - a[0], a[2] - a[0])
        long = float(np.linalg.norm(n))
        if long < 1e-5:
            continue
        b = a - n / long * CRUST
        pieces += csg.convex([tuple(q) for q in np.concatenate([a, b]).tolist()],
                             [(0, 1, 2), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)], 0).pieces
    return csg.Shape(faces, pieces)


class Thing:
    """Something in a building: step (which one it's from), label, shape (a csg.Shape, in the building's metres), and
    if it moves, hinge: (a place on it, the way it goes, how far it opens in degrees), and for a hull's also its kind
    ("turn", "lid", or in metres "slide", "lift") and its group (an airlock's two hatches are 0 and 1).
    mesh: a kit's model instead of a
    shape: (points, normals, triangles, colours (red, green, blue, glow) of each triangle)."""
    __slots__ = ("step", "label", "shape", "hinge", "mesh")

    def __init__(self, step, label, shape, hinge=None, mesh=None):
        self.step, self.label, self.shape, self.hinge, self.mesh = step, label, shape, hinge, mesh

    @property
    def box(self):
        if self.mesh is not None:
            return tuple(self.mesh[0].min(0)), tuple(self.mesh[0].max(0))
        return self.shape.box


_KITS = {}


def _kit(asset):
    """A kit's model, once: (points, normals, triangles, colours)."""
    if asset not in _KITS:
        from . import clay, registry
        try:
            registry.get(asset)
        except (KeyError, ValueError):
            raise JoineryError(f"there's no {asset!r} in the kits") from None
        m = clay.kit(asset, colours=16)
        s = m.solid()
        a = s.arrays()
        if len(_KITS) > 200:
            _KITS.clear()
        _KITS[asset] = m, a
    return _KITS[asset]


class Building:
    """See the module's doc. steps, colours: [Step], {name: (material, colour) or (material, colour, glow)}. shapes:
    {name: text}; props: the names of what stands there loose."""

    def __init__(self, name, colours, steps=(), shapes=None):
        self.name = _label(name) or "house"
        self.shapes, self.props, self._free = {}, set(), {}
        self.colours, self.steps = {}, []
        for k, c in colours.items():
            self.colour(k, *c)
        self._undone, self._did, self._memo, self._things = [], [], {}, None
        for k, v in (shapes or {}).items():
            self.shape(k, v)
        for s in steps:
            self.do(s)
        self._did.clear()

    def copy(self, name=None, steps=None):
        """Another one just like it: by another name, or of other steps, if they're given."""
        b = Building(name or self.name, self.colours)
        b.shapes, b._free, b.props = dict(self.shapes), dict(self._free), set(self.props)
        b.steps, b._memo = [b._of(s) for s in (self.steps if steps is None else steps)], dict(self._memo)
        return b

    # ------------------------------------------------------------------ free forms, and what's loose
    def shape(self, name, points, triangles=None):
        """A free form of its own, for mesh(): its points and triangles, or their text. Its name."""
        text = re.sub(r"\s", "", points) if triangles is None else made.pack(points, triangles)
        name = _label(name)
        if not name:
            raise JoineryError("a shape has a name")
        if self.shapes.get(name) == text:
            return name
        got = unpacked(text)
        if name not in self.shapes and len(self.shapes) >= MOST_SHAPES:
            raise JoineryError(f"at most {MOST_SHAPES} shapes")
        if sum(len(q[1]) for k, q in self._free.items() if k != name) + len(got[1]) > MOST_TRIANGLES or \
                sum(len(q) for k, q in self.shapes.items() if k != name) + len(text) > MOST_TEXT:
            raise JoineryError("those shapes are too much for one building")
        self.shapes[name], self._free[name] = text, got
        self._memo, self._things = {k: v for k, v in self._memo.items() if k[0] != "mesh" or k[1].asset != name}, None
        return name

    def points(self, shape):
        """The points of one of its shapes."""
        return self._free[shape][0]

    def mesh(self, shape, at, colour, **more):
        """One of the building's own shapes."""
        return self.add("mesh", at, colour=colour, asset=shape, **more)

    def prop(self, name, loose=True):
        """The things of that name, together, stand there loose (or no longer do)."""
        name = _label(name)
        if name and loose:
            self.props.add(name)
        else:
            self.props.discard(name)

    # ------------------------------------------------------------------ colours
    def colour(self, name, material, rgb, glow=0.0):
        """Another colour, or that one changed. Its number."""
        name = _label(name)
        rgb = tuple(round(float(q), 4) for q in rgb)
        if material not in surfaces.INDEX:
            raise JoineryError(f"there's no {str(material)[:30]!r}: it's one of {', '.join(surfaces.NAMES)}")
        if not name or len(rgb) != 3 or not all(0 <= q <= 1 for q in rgb) or not 0 <= float(glow) <= 20:
            raise JoineryError("a colour is a name and red, green and blue from 0 to 1 (and how much it glows, to 20)")
        if name not in self.colours and len(self.colours) >= MOST_COLOURS:
            raise JoineryError(f"at most {MOST_COLOURS} colours")
        self.colours[name] = (material, rgb, round(float(glow), 3)) if glow else (material, rgb)
        self._things = None
        return self.number(name)

    def number(self, colour):
        if colour is None:
            return -1
        if isinstance(colour, (int, np.integer)):
            if not -1 <= colour < len(self.colours):
                raise JoineryError(f"there's no colour {colour}")
            return int(colour)
        try:
            return list(self.colours).index(colour)
        except ValueError:
            raise JoineryError(f"there's no colour {str(colour)[:40]!r}") from None

    # ------------------------------------------------------------------ putting things there
    def add(self, what, at, size=None, colour=None, trim=None, name="", of="", asset="", **fields):
        """Any of them, by its name. The Step."""
        if size is not None:
            fields["size"] = size
        s = step(what, self.number(colour), self.number(trim), name, of, asset, at=at, **fields)
        self.do(s)
        return s

    def slab(self, at, outline, high, colour=None, **more):
        """An outline [(x, z)], drawn upwards."""
        return self.add("slab", at, None, colour, outline=outline, high=high, **more)

    def kit(self, asset, at, **more):
        """One of procibattle's models."""
        return self.add("kit", at, asset=asset, **more)

    def walls(self, corners, high, thick, colour, base=0.0, closed=True, **more):
        """A wall from each corner (x, z) to the next, and back to the first: steps of their own."""
        n = len(corners)
        for k in range(n if closed else n - 1):
            a, b = np.array(corners[k], float), np.array(corners[(k + 1) % n], float)
            long = float(np.linalg.norm(b - a))
            if long < 1e-3:
                raise JoineryError("two corners are in one place")
            way = (b - a) / long
            on = 0.0 if not closed and k == n - 2 else thick / 2         # (each reaches past its far corner, and
            off = 0.0 if not closed and k == 0 else thick / 2            #  begins where the one before it ends)
            mid = (a + way * off + b + way * on) / 2
            turn = math.degrees(math.atan2(-way[1], way[0]))
            self.add("wall", (mid[0], base, mid[1]), (long + on - off, high, thick), colour, turn=turn, **more)

    def _of(self, s):
        """A step, if its numbers are any of this building's."""
        for c in (s.colour, s.trim):
            if c >= len(self.colours):
                raise JoineryError(f"there's no colour {c}")
        if s.name == "mesh" and s.asset not in self.shapes:
            raise JoineryError(f"there's no shape {s.asset!r} here")
        return s

    def do(self, s):
        if len(self.steps) >= MOST_STEPS:
            raise JoineryError(f"at most {MOST_STEPS} things")
        self._change(self.steps + [self._of(s)])

    def put(self, i, s):
        """Another in the place of the one numbered i: moved, scaled, of another colour."""
        self._change(self.steps[:i] + [self._of(s)] + self.steps[i + 1:])

    def take(self, i):
        self._change(self.steps[:i] + self.steps[i + 1:])

    def all(self, steps):
        """All of its steps at once: one thing to undo."""
        self._change([self._of(s) for s in steps])

    def _change(self, steps):
        self._did.append(self.steps)
        del self._did[:-200]
        self._undone.clear()
        self.steps, self._things = steps, None

    def undo(self):
        if self._did:
            self._undone.append(self.steps)
            self.steps, self._things = self._did.pop(), None
            return True
        return False

    def redo(self):
        if self._undone:
            self._did.append(self.steps)
            self.steps, self._things = self._undone.pop(), None
            return True
        return False

    def break_up(self, i):
        """A part's primitives in the place of it: from then on each is a thing of its own. How many there are. (A
        door's stay shut; a roof is of pieces that are all of one kind of slab, so it stays as it is.)"""
        s = self.steps[i]
        if s.name in ("floor", "wall"):
            rows = [step("box", s.colour, label=s.label, of=s.of, **s.fields)]
        elif s.name in ("door", "window", "column", "rail"):
            holes, stay, swing = _part(s)
            rows, turn = [], s.matrix
            for row, off in [(r, (0, 0, 0)) for r in holes + stay] + [(r, pin) for pin, _, q in swing for r in q]:
                p = _prim(row)
                m = turn @ np.array(_lift(off[1], off[0], off[2])) @ p.matrix
                from .made import turn_of
                rows.append(p.but(at=tuple(m[:3, 3]), turn=turn_of(m[:3, :3] / np.array(p["scale"])),
                                  label=s.label or s.name))
        else:
            return 0
        self._change(self.steps[:i] + rows + self.steps[i + 1:])
        return len(rows)

    # ------------------------------------------------------------------ what it comes to
    def _kept(self, key, make):
        got = self._memo.get(key)
        if got is None:
            got = make()
        self._fresh[key] = got
        return got

    def things(self):
        """[Thing]: only what has changed is worked out again."""
        if self._things is not None:
            return self._things
        self._fresh, self._effort, out, holes, hulls = {}, 0, [], [], []
        for i, s in enumerate(self.steps):
            if s.name == "kit":
                out.append([i, s.label, None, None, self._kept(("kit", s), lambda s=s: self._model(s)), (s, ), False])
            elif s.name == "mesh":
                q = self._kept(("mesh", s), lambda s=s: _free(*self._free[s.asset]).moved(s.matrix))
                out.append([i, s.label, q, None, None, (s, ), False])
            elif s.name == "roof":
                for k, q in enumerate(self._kept(("roof", s), lambda s=s: [q.moved(s.matrix) for q in _roof(s)])):
                    out.append([i, s.label, q, None, None, (s, k), True])
            elif s.name in hullparts.NAMES:
                q = self._kept(("hull", s), lambda s=s: self._hull(s))
                hulls.append((i, s, q))
                for k, shape in enumerate(q.shells):
                    out.append([i, s.label, shape, None, None, (s, "shell", k), "hull"])
                for k, shape in enumerate(q.fit):
                    out.append([i, s.label, shape, None, None, (s, "fit", k), "fit"])
                for k, shape in enumerate(q.stay):
                    out.append([i, s.label, shape, None, None, (s, "stay", k), False])
                for k, (hinge, shape) in enumerate(q.move):
                    out.append([i, s.label, shape, hinge, None, (s, "swing", k), False])
            elif s.name in ("door", "window", "column", "rail"):
                taken, stay, swing = self._kept(("part", s), lambda s=s: self._built(s))
                holes += taken
                for k, q in enumerate(stay):
                    out.append([i, s.label, q, None, None, (s, "stay", k), False])
                for k, (hinge, q) in enumerate(swing):
                    out.append([i, s.label, q, hinge, None, (s, "swing", k), False])
            else:
                q = self._kept(("shape", s), lambda s=s: shape_of(s).moved(s.matrix))
                if s.how == "add":
                    out.append([i, s.label, q, None, None, (s, ), True])
                    continue
                some = [t for t in out if t[2] is not None and t[1] == s.of] if s.of else \
                    [t for t in out if t[2] is not None and self.steps[t[0]].name != "mesh"]
                if s.how != "cut" and not s.of:
                    last = max((t[0] for t in some), default=-1)
                    some = [t for t in some if t[0] == last]
                if s.how == "join" and some:             # (all of those, and this, are one)
                    first = some[0]
                    for t in some[1:]:
                        self._work(first, "join", t[2], t[5])
                        out.remove(t)
                    self._work(first, "join", q, (s, ))
                elif s.how == "join":
                    out.append([i, s.label, q, None, None, (s, ), True])
                else:
                    for t in some:
                        self._work(t, s.how, q, (s, ))
        self._opened(out, hulls)
        for key, mid, q in holes:
            for t in out:
                if t[6] and t[2] is not None and t[2].holds(mid):
                    self._work(t, "cut", q, key)
        self._memo = self._fresh
        self._things = [Thing(i, label, q, hinge, mesh) for i, label, q, hinge, mesh, _, _ in out
                        if mesh is not None or q.pieces]
        return self._things

    def _opened(self, out, hulls):
        """What's hollow makes room for the rest of it, and is open where it meets: see hullparts."""
        rooms = [(i, s, q.void) for i, s, q in hulls if q.void is not None]
        for i, s, void in rooms:
            for t in out:
                if t[0] != i and t[6] in ("hull", "fit"):
                    self._work(t, "cut", void, (s, "void"))
        for i, s, q in hulls:
            for k, mouth in enumerate(q.mouths):
                if not mouth.always:
                    by = [(o, v) for j, o, v in hulls if j != i and v.void is not None and
                          not csg._apart(mouth.hole.box, v.shells[0].box)]
                    if not by or not self._kept((s, k, "meets", *[o for o, _ in by]),
                                                lambda m=mouth, by=by: [self._meets(m, [v for _, v in by])])[0]:
                        continue
                for t in out:
                    if t[0] != i and t[6] or t[0] == i and mouth.own and t[6] == "hull":
                        self._work(t, "cut", mouth.hole, (s, "mouth", k))

    @staticmethod
    def _meets(mouth, others):
        """Whether all of a mouth comes out in others, with nothing between them."""
        return all(any(v.void.holds(p) for v in others) for p in mouth.far) and \
            all(any(v.void.holds(p) or v.shells[0].holds(p) for v in others) for p in mouth.near)

    def _hull(self, s):
        """A ship's part, in the building's metres: see hullparts.Part."""
        q = hullparts.part(s, s.trim if s.trim >= 0 else s.colour, s.colour)
        m = s.matrix

        def made(row, at=None):
            p = _prim(row)
            return shape_of(p).moved(m @ (p.matrix if at is None else at @ p.matrix))
        q.shells = [v.moved(m) for v in q.shells]
        q.void = None if q.void is None else q.void.moved(m)
        q.mouths = [h.moved(m) for h in q.mouths]
        q.stay, q.fit = ([made(r) for r in rows if min(r[2]) >= 0.001] for rows in (q.stay, q.fit))
        moves = []
        for pin, far, rows, way, kind, group in q.move:
            got = [made(r) for r in rows if min(r[2]) >= 0.001]
            hinge = (tuple(float(v) for v in (m @ (*pin, 1))[:3]), tuple(float(v) for v in m[:3, :3] @ way), far, kind,
                     group)
            moves.append((hinge, csg.Shape([f for g in got for f in g.faces], [p for g in got for p in g.pieces])))
        q.move = moves
        return q

    def _work(self, t, how, q, key):
        if how == "cut" and (t[2].box is None or q.box is None or csg._apart(t[2].box, q.box)):
            return
        t[5] = (how, t[5], key)
        shape = t[2]
        self._effort += (len(shape.faces) + len(shape.pieces)) * len(q.pieces)
        if self._effort > MOST_WORK:
            raise JoineryError("there's more to cut there than can be worked out: use fewer sides, or fewer cuts")
        look = shape.faces[0].look if shape.faces else None
        t[2] = self._kept(t[5], lambda: csg.cut(shape, q, look) if how == "cut" else getattr(csg, how)(shape, q))

    @staticmethod
    def _built(s):
        holes, stay, swing = _part(s)
        m = s.matrix
        y = s["size"][1]
        mid = tuple((m @ (0, y / 2, 0, 1))[:3])

        def made(row, at=np.eye(4)):
            p = _prim(row)
            return shape_of(p).moved(m @ at @ p.matrix)
        out = [((s, "hole", k), mid, made(row)) for k, row in enumerate(holes)]
        doors = []
        for pin, far, rows in swing:
            at = np.array(_lift(pin[1], pin[0], pin[2]))
            got = [made(row, at) for row in rows]
            hinge = tuple(float(v) for v in (m @ (*pin, 1))[:3]), tuple(float(v) for v in m[:3, 1]), far
            doors.append((hinge, csg.Shape([f for q in got for f in q.faces], [p for q in got for p in q.pieces])))
        return out, [made(row) for row in stay], doors

    @staticmethod
    def _model(s):
        a = _kit(s.asset)[1]
        m = s.matrix
        n = a["nor"] @ np.linalg.inv(m[:3, :3])
        return a["pos"] @ m[:3, :3].T + m[:3, 3], n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9), a

    @property
    def bounds(self):
        """(least corner, most corner), or None."""
        some = [t.box for t in self.things()]
        return (np.min([b[0] for b in some], 0), np.max([b[1] for b in some], 0)) if some else None

    def ray(self, at, way, far=100.0, but=()):
        """What a ray meets first: (how far off, where, the way that side faces, which step), or None. but: the steps
        it goes through."""
        best, at, way = None, tuple(map(float, at)), tuple(map(float, way))
        for t in self.things():
            if t.step in but:
                continue
            box = t.box
            near, end = 0.0, best[0] if best else far
            for k in range(3):                           # (does it meet the box round it at all?)
                if abs(way[k]) < 1e-12:
                    if not box[0][k] <= at[k] <= box[1][k]:
                        end = -1.0
                    continue
                a, b = sorted(((box[0][k] - at[k]) / way[k], (box[1][k] - at[k]) / way[k]))
                near, end = max(near, a - 1e-6), min(end, b + 1e-6)
            if near > end:
                continue
            if t.mesh is not None:
                if best is None or near < best[0]:
                    best = near, tuple(a + b * near for a, b in zip(at, way)), tuple(-v for v in way), t.step
                continue
            for p in t.shape.pieces:
                lo, hi, face = 0.0, best[0] if best else far, None
                for f in p.sides:
                    d, off = csg._dot(f.way, way), f.far - csg._dot(f.way, at)
                    if abs(d) < 1e-12:
                        if off < 0:
                            break
                    elif d < 0:
                        if off / d > lo:
                            lo, face = off / d, f.way
                    else:
                        hi = min(hi, off / d)
                    if lo > hi:
                        break
                else:
                    if face is not None and lo < hi:
                        best = lo, tuple(a + b * lo for a, b in zip(at, way)), face, t.step
        return best

    def look(self, n):
        """A colour's as hifi.geo has them."""
        return hullparts.LOOKS[n] if n >= hullparts.FIRST else list(self.colours.values())[n]

    def solid(self, things=None):
        """A hifi.geo.Solid of it all; or of some of its Things."""
        from .hifi.geo import Solid
        s = Solid()
        rows, many = {}, 0
        for t in self.things() if things is None else things:
            if t.mesh is not None:
                p, n, a = t.mesh
                more = Solid()
                more.merge(_kit(self.steps[t.step].asset)[0].solid(), self.steps[t.step].matrix)
                s.merge(more)
                continue
            for f in t.shape.faces:
                rows.setdefault(f.look or 0, []).append(f)
                many += 1
        if many > MOST_FACES:
            raise JoineryError("that's more than can be drawn")
        for look, faces in rows.items():
            pos, nor, uv, idx, n = [], [], [], [], 0
            for f in faces:
                m = len(f.points)
                pos += f.points
                nor += f.normals or [f.way] * m
                uv += _laid(f)
                idx += [(n, n + k, n + k + 1) for k in range(1, m - 1)]
                n += m
            s.add(np.array(pos, float), np.array(nor, float), self.look(look), np.array(idx, int), np.array(uv, float))
        return s

    def solids(self, still=True):
        """What's solid: [(which step, its corners, n x 3)], convex each, for physics. still: not the doors."""
        out = []
        for t in self.things():
            if t.hinge is not None and still:
                continue
            if t.mesh is not None:
                lo, hi = (np.array(v) for v in t.box)
                out.append((t.step, np.array([[(lo, hi)[k >> a & 1][a] for a in range(3)] for k in range(8)])))
            else:
                out += [(t.step, np.array(p.points)) for p in t.shape.pieces]
        return out

    def made(self):
        """A made.Made: the building is one part, a roof that slopes is another, so are the doors' frames, and so is
        each door's leaf, with a clip "open" and a joint (where it hangs straight), so that who walks about in it can
        open it. Each thing that stands there loose is one too, about its middle: meta["props"] has their names."""
        from .made import Made
        colours, kits = dict(self.colours), {}
        for t in self.things():
            if t.mesh is not None:
                asset = self.steps[t.step].asset
                m = _kit(asset)[0]
                for k, c in m.colours.items():
                    kits[asset, k] = f"{asset.split('/')[-1]} {k}"
                    colours[kits[asset, k]] = c
        names = {**dict(enumerate(self.colours)), **hullparts.NAMED}
        for k in {f.look for t in self.things() if t.mesh is None for f in t.shape.faces
                  if (f.look or 0) >= hullparts.FIRST}:
            colours[names[k]] = hullparts.LOOKS[k]
        m = Made(self.name.replace(" ", "_").replace("-", "_"), colours, smooth=30)
        body, top, frames, doors = m.part("building"), None, None, {}
        props = {}
        for name in self._loose():
            some = [t.box for t in self.things() if t.label == name and t.hinge is None]
            if some:
                mid = (np.min([b[0] for b in some], 0) + np.max([b[1] for b in some], 0)) / 2
                props[name] = m.part(f"prop {name}", at=[float(v) for v in mid]), [float(v) for v in mid]
        for t in self.things():
            if t.mesh is not None:
                asset = self.steps[t.step].asset
                at = self.steps[t.step].matrix
                kit = _kit(asset)[0]
                part, off = props.get(t.label, (body, (0.0, 0.0, 0.0)))
                for n, place in kit.places().items():
                    for tris, _, c in kit.parts[n].shapes:
                        p = tris.reshape(-1, 3) @ (at @ place)[:3, :3].T + (at @ place)[:3, 3]
                        part.mesh(p - off, np.arange(len(p)).reshape(-1, 3), kits[asset, c])
                continue
            part, off, s = body, (0.0, 0.0, 0.0), self.steps[t.step]
            if s.name == "roof" and s["kind"] != "flat":
                part = top = top or m.part("roof")
            elif s.name == "door":                       # (nobody gets stuck on one)
                part = frames = frames or m.part("frames")
            if t.hinge is not None:
                off = t.hinge[0]
                part = m.part(f"door {len(doors) + 1}", at=off)
                doors[part.name] = t.hinge
            elif t.label in props:
                part, off = props[t.label]
            rows = {}
            for f in t.shape.faces:
                rows.setdefault(f.look or 0, []).append(f)
            for look, faces in rows.items():
                pts, polys, uv, over = [], [], [], COVERS.get(self.look(look)[0])
                if over:
                    m.covered[names[look]] = over
                    size = surfaces.MATERIALS[self.look(look)[0]][0] * over
                for f in faces:
                    for piece in _tiled(f.points, _laid(f), size) if over else [[(p, (0.5, 0.5)) for p in f.points]]:
                        polys.append(tuple(range(len(pts), len(pts) + len(piece))))
                        pts += [tuple(a - b for a, b in zip(p, off)) for p, _ in piece]
                        uv += [q for _, q in piece]
                part.mesh(pts, polys, names[look], uv=uv)
        if doors:
            from .made import turn_of
            tracks = {}
            for n, (pin, way, far, *kind) in doors.items():
                if kind and kind[0] in ("slide", "lift"):
                    tracks[n] = [(0.6 * k / 4, tuple(p + w * far * k / 4 for p, w in zip(pin, way)), None)
                                 for k in range(5)]
                    continue
                tracks[n] = [(0.6 * k / 4, None, turn_of(_about(way, far * k / 4))) for k in range(5)]
                if way[1] > 0.999:
                    m.meta.setdefault("joints", []).append({"part": n, "type": "rotate", "axis": "y",
                                                            "range": [0.0, math.radians(far)]})
            m.clip("open", tracks, loop=False)
        if top is not None:
            m.meta["not_floor"] = [top.name]
        if frames is not None:
            m.meta["not_solid"] = [frames.name]
        if props:
            m.meta["props"] = [q.name for q, _ in props.values()]
        m.building = self
        return m

    def _loose(self):
        names = {s.label for s in self.steps}
        return sorted(k for k in self.props if k in names)

    # ------------------------------------------------------------------ its program
    def text(self, by=None):
        """The program that builds it."""
        out = [f'"""{self.name.capitalize()}: built with Andopy' + (f", by {_person(by)}" if by else "") +
               '. Change it, and that\'s how it is."""', "from procibattle.joinery import Building", "", "COLOURS = {"]
        out += [f"    {_quoted(k)}: {_code(c)}," for k, c in self.colours.items()]
        used = {s.asset: self.shapes[s.asset] for s in self.steps if s.name == "mesh"}
        out += ["}", "", "", "def build():",
                f"    b = Building({_quoted(self.name)}, COLOURS{', shapes=SHAPES' if used else ''})"]
        names = list(self.colours)
        for s in self.steps:
            out += ["    " + r for r in _line(s, names)]
        out += [f"    b.prop({_quoted(k)})" for k in self._loose()] + ["    return b", "", ""]
        if used:                                         # (made.pack's texts: points and triangles)
            out.append("SHAPES = {")
            for k, v in used.items():
                rows = [v[i:i + 108] for i in range(0, len(v), 108)]
                out += [f"    {_quoted(k)}:"] + [f'        "{q}"' for q in rows[:-1]] + [f'        "{rows[-1]}",']
            out += ["}", "", ""]
        return "\n".join(out + ['if __name__ == "__main__":',
                                "    from procibattle import made", "    made.show(lambda: build().made())", ""])


def _laid(f):
    """Where a face's points are on what it's covered with, in metres: along it level, and up it."""
    x, y, z = f.way
    flat = math.hypot(x, z)
    if flat < 0.05:                                      # (floors and ceilings: along x and z)
        return [(p[0], -p[2] if y > 0 else p[2]) for p in f.points]
    u = (z / flat, 0.0, -x / flat)
    v = csg._cross(f.way, u)
    if f.normals is None:
        return [(csg._dot(u, p), csg._dot(v, p)) for p in f.points]
    # round: as far round as it is, so that it goes on from one side to the next
    mid = math.atan2(x, z)
    turn = [(math.atan2(n[0], n[2]) - mid + math.pi) % (2 * math.pi) - math.pi if math.hypot(n[0], n[2]) > 1e-3 else 0.0
            for n in f.normals]
    along = [csg._dot(u, p) for p in f.points]
    wide, bent = max(along) - min(along), max(turn) - min(turn)
    if bent < 1e-4:
        return [(a, csg._dot(v, p)) for a, p in zip(along, f.points)]
    r = wide / bent * (1 if (along[turn.index(max(turn))] > along[turn.index(min(turn))]) else -1)
    return [((mid + t) * r, csg._dot(v, p)) for t, p in zip(turn, f.points)]


def _tiled(points, laid, size):
    """A face cut up along the edges of a picture that's size metres across: [[(point, where on the picture, 0 to 1),
    ...], ...]. The picture's bigger on one that would be in more than a thousand bits."""
    wide = [max(q[a] for q in laid) - min(q[a] for q in laid) for a in (0, 1)]
    size *= max(1, math.ceil(math.sqrt(wide[0] * wide[1]) / size / 32), math.ceil(max(wide) / size / 1000))
    out = [[(tuple(p), tuple(v / size for v in q)) for p, q in zip(points, laid)]]
    for a in (0, 1):
        cut, out = out, []
        for piece in cut:
            lo, hi = min(q[a] for _, q in piece), max(q[a] for _, q in piece)
            first, last = math.floor(lo + 1e-6), max(math.floor(lo + 1e-6) + 1, math.ceil(hi - 1e-6))
            for k in range(first, last):
                bit = piece
                for edge, way in ((k, 1), (k + 1, -1)):
                    if (edge > first or way < 0) and (edge < last or way > 0):
                        bit = _side(bit, a, edge, way)
                if len(bit) > 2:
                    out.append([(p, tuple(min(max(v - k, 0.0), 1.0) if b == a else v for b, v in enumerate(q)))
                                for p, q in bit])
    return out


def _side(piece, a, edge, way):
    """What of a convex piece is on one side of a line."""
    out = []
    for i, (p, q) in enumerate(piece):
        o, r = piece[i - 1]
        d, e = (r[a] - edge) * way, (q[a] - edge) * way
        if (d > 0) != (e > 0) and abs(d) > 1e-9 and abs(e) > 1e-9:
            t = d / (d - e)
            out.append((tuple(u + (v - u) * t for u, v in zip(o, p)), tuple(u + (v - u) * t for u, v in zip(r, q))))
        if e >= -1e-9:
            out.append((p, q))
    return out


def _primitive(kind):
    def put(self, at, size, colour=None, trim=None, **more):
        return self.add(kind, at, size, colour, trim, **more)
    put.__name__ = kind
    put.__doc__ = f"A {kind}: " + ", ".join(f[0] for f in SPEC[kind]) + (", and a second colour" if kind in TRIMMED
                                                                         else "")
    return put


for _kind in NAMES:
    if _kind not in ("slab", "kit", "mesh"):
        setattr(Building, _kind, _primitive(_kind))


def _about(way, degrees):
    """The 3x3 matrix of a turn about any way."""
    x, y, z = csg._unit(way)
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + s * k + (1 - c) * k @ k


def _person(name):
    if not re.fullmatch(r"\w[\w '_-]{0,23}", str(name)):
        raise JoineryError(f"by: a name is up to 24 letters, numbers and spaces, not {str(name)[:40]!r}")
    return str(name)


def _quoted(s):
    return json.dumps(s)


def _code(v):
    if isinstance(v, str):
        return _quoted(v)
    if isinstance(v, (tuple, list, np.ndarray)):
        return "(" + ", ".join(_code(q) for q in v) + ("," if len(v) == 1 else "") + ")"
    v = round(float(v), 5) + 0.0
    return str(int(v)) if v == int(v) else repr(v)


def _line(s, names):
    """A step as a line of the program, or more if it's long."""
    words = [_quoted(s.asset)] if s.name in ("kit", "mesh") else []
    words.append(_code(s["at"]))
    if s.name == "slab":
        words += ["[" + ", ".join(_code(q) for q in s["outline"]) + "]", _code(s["high"])]
    elif s.name not in ("kit", "mesh"):
        words.append(_code(s["size"]))
    if s.colour >= 0:
        words.append(_quoted(names[s.colour]))
    if s.trim >= 0:
        words.append(_quoted(names[s.trim]))
    for field, _, _, _, usual in SPEC[s.name]:
        v = s[field]
        if field in ("at", "size", "outline", "high") or v == usual:
            continue
        if field == "turn" and not v[1] and not v[2]:
            v = v[0]
        words.append(f"{field}={_code(v)}")
    words += [f"{k}={_quoted(v)}" for k, v in (("of", s.of), ("name", s.label)) if v]
    rows, row = [], f"b.{s.name}("
    for k, w in enumerate(words):
        for bit in re.split(r"(?<=\),) ", w + (")" if k == len(words) - 1 else ",")):
            if len(row) + len(bit) > 113 and row.strip():
                rows.append(row.rstrip())
                row = " " * 4
            row += bit + " "
    return rows + [row.rstrip()]


# --------------------------------------------------------------------------- to and from others

def strip(b, by="", secret=None):
    """What's sent of a building: a dict of plain names and numbers, for json. With a secret key (signing.new_key) it
    says whose it is, and shows if it's been changed since."""
    d = {"joinery": 1, "name": b.name,
         "colours": [[k, surfaces.INDEX[c[0]], *c[1], c[2] if len(c) > 2 else 0.0] for k, c in b.colours.items()],
         "steps": [_row(s) for s in b.steps]}
    shapes = {s.asset: b.shapes[s.asset] for s in b.steps if s.name == "mesh"}
    if shapes:
        d["shapes"] = [[k, v] for k, v in shapes.items()]
    if b._loose():
        d["props"] = b._loose()
    if by:
        d["by"] = _person(by)
    if secret is not None:
        d["key"] = signing.public_key(secret).hex()
        d["mark"] = signing.sign(secret, _told(d)).hex()
    return d


def _row(s):
    """[its kind's name, colour, trim, name, of, asset, [its fields, in SPEC's order]]"""
    return [s.name, s.colour, s.trim, s.label, s.of, s.asset,
            [v if not isinstance(v, tuple) else [list(q) if isinstance(q, tuple) else q for q in v]
             for v in s.fields.values()]]


def _told(d):
    """What's signed: all of it but the mark, always written the same way."""
    return b"andopy joinery 1\n" + json.dumps({k: v for k, v in d.items() if k != "mark"}, sort_keys=True,
                                             separators=(",", ":"), allow_nan=False).encode()


def signed(d):
    """Whose it is: the key (hex) it's signed with, None if it isn't signed. JoineryError if it was changed after."""
    if "mark" not in d and "key" not in d:
        return None
    try:
        key, mark = bytes.fromhex(d["key"]), bytes.fromhex(d["mark"])
        good = signing.verify(key, _told(d), mark)
    except (KeyError, TypeError, ValueError):
        good = False
    if not good:
        raise JoineryError("it was changed after it was signed")
    return d["key"].lower()


def rebuild(d):
    """The Building of a dict from somebody else, or a JoineryError that says what's wrong with it. Nothing in it is
    ever run: it's names that are looked up here, and numbers, each of which is checked."""
    def number(v, what):
        if type(v) not in (int, float) or not math.isfinite(v):
            raise JoineryError(f"{what}: that's no number")
        return v
    if not isinstance(d, dict) or d.get("joinery") != 1:
        raise JoineryError("that's no building, or one from a newer Andopy")
    extra = set(d) - {"joinery", "name", "colours", "steps", "by", "key", "mark", "shapes", "props"}
    if extra:
        raise JoineryError(f"there's something in it that doesn't belong: {sorted(map(str, extra))[0][:20]}")
    if not isinstance(d.get("name"), str) or not isinstance(d.get("by", ""), str):
        raise JoineryError("it has no name")
    if d.get("by"):
        _person(d["by"])
    if not isinstance(d.get("colours"), list) or not 1 <= len(d["colours"]) <= MOST_COLOURS:
        raise JoineryError(f"1 to {MOST_COLOURS} colours")
    b = Building(d["name"], {})
    for row in d["colours"]:
        if not isinstance(row, list) or len(row) != 6 or not isinstance(row[0], str) or row[0] in b.colours:
            raise JoineryError("a colour is a name of its own and five numbers")
        m, red, green, blue, glow = (number(v, "a colour") for v in row[1:])
        if m not in range(len(surfaces.NAMES)):
            raise JoineryError("a colour's of no material")
        b.colour(row[0], surfaces.NAMES[int(m)], (red, green, blue), glow)
    shapes, props = d.get("shapes", []), d.get("props", [])
    if not isinstance(shapes, list) or len(shapes) > MOST_SHAPES or not isinstance(props, list) or \
            len(props) > MOST_STEPS or not all(isinstance(k, str) and k for k in props):
        raise JoineryError("its shapes or its props are none")
    for row in shapes:
        if not isinstance(row, list) or len(row) != 2 or not all(isinstance(v, str) for v in row) or \
                row[0] in b.shapes or len(row[1]) > MOST_TEXT:
            raise JoineryError("a shape is a name of its own and a text")
        b.shape(*row)
    for k in props:
        b.prop(k)
    if not isinstance(d.get("steps"), list) or len(d["steps"]) > MOST_STEPS:
        raise JoineryError(f"at most {MOST_STEPS} things")
    steps = []
    for row in d["steps"]:
        if not isinstance(row, list) or len(row) != 7 or not all(isinstance(row[k], str) for k in (0, 3, 4, 5)) or \
                type(row[1]) is not int or type(row[2]) is not int or row[0] not in SPEC or \
                not isinstance(row[6], list) or len(row[6]) != len(SPEC[row[0]]) or \
                not all(-1 <= c < len(b.colours) for c in row[1:3]):
            raise JoineryError("there's a thing in it that isn't one")
        fields = {}
        for (field, n, *_), v in zip(SPEC[row[0]], row[6]):
            if isinstance(n, tuple):
                if not isinstance(v, str):
                    raise JoineryError(f"{row[0]}: {field} is a word")
            elif isinstance(v, list):
                for q in v:
                    for u in q if isinstance(q, list) and n < 0 and len(q) == 2 else [q]:
                        number(u, f"{row[0]}: {field}")
            else:
                number(v, f"{row[0]}: {field}")
            fields[field] = v
        steps.append(step(row[0], row[1], row[2], row[3], row[4], row[5], **fields))
    b.all(steps)
    b._did.clear()
    return b
