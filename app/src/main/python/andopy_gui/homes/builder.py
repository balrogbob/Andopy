"""Building a house, whoever's doing it: with a hand in a headset, a mouse or a finger. It knows of a line from the eye
or the hand, and of a press, a drag and letting go; what comes of it are steps of a procibattle.joinery.Building.

    b = Builder(building)
    b.pick_kind("wall")                       # what's put there next: any of joinery's, or a kit's model
    b.tool = "put"                            # or "move", "copy", "size", "paint", "away" (TOOLS)
    b.aim(eye, way)                           # each frame: where the line meets what's there, or the ground
    b.press(); b.drag(); b.let_go()           # after aim()
    b.ghosts()                                # [Step]: what there'd be; b.fits: whether it can be
    b.turn(1), b.undo(), b.redo()
    b.grab(hand), b.carry(hand), b.stretch(k), b.let_go()      # by hand: 4x4 matrices, that point along -z

    b.pick_own("chair", building)             # a thing of your own (another Building) is put there next, loose

What stands loose (a Building's props) goes about, and goes away, as one thing, however many steps it has.

Walls and rails are drawn from one end to the other, and find the ends of those that are there. Floors, roofs and simple
shapes are drawn from corner to corner; with no more than a press they're of the usual size, and a roof or a floor
that's put on a wall is as big as the room is. Doors and windows set themselves in the wall they're put on. Moving a
wall takes along what's in it. Metres, +Y up.
"""
import math
import time

import numpy as np

from procibattle import housein, hullparts, joinery
from procibattle.joinery import JoineryError

TOOLS = (("put", "Build", "Puts one there: press, or draw it out"),
         ("move", "Move", "Takes hold of what's there"),
         ("copy", "Copy", "Another one like it"),
         ("size", "Size", "Press one, then draw its sides out"),
         ("paint", "Paint", "Gives it the colour that's chosen"),
         ("away", "Take away", "Undo has it back"))
RUN = ("wall", "rail", "corridor", "airlock", "crawlway", *hullparts.WALLS)            # drawn from end to end
SET = ("door", "window", *hullparts.SETS)                      # they go in a wall
USUAL = {  # how big they are to begin with, and what else there's to them
    "wall": dict(size=(3.0, 2.7, 0.2)), "floor": dict(size=(4.0, 0.2, 4.0)),
    "door": dict(size=(0.95, 2.1, 0.2), kind="panelled"), "window": dict(size=(1.2, 1.2, 0.2)),
    "roof": dict(size=(4.0, 1.6, 4.0)), "column": dict(size=(0.3, 2.7, 0.3)), "rail": dict(size=(2.0, 0.95, 0.08)),
    "stairs": dict(size=(1.0, 2.7, 3.4), steps=14), "box": dict(size=(1.0, 1.0, 1.0)),
    "wedge": dict(size=(1.0, 1.0, 1.0)), "pyramid": dict(size=(1.0, 1.0, 1.0)), "can": dict(size=(1.0, 1.0, 1.0)),
    "prism": dict(size=(1.0, 1.0, 1.0)), "ball": dict(size=(1.0, 1.0, 1.0)), "dome": dict(size=(1.0, 0.5, 1.0)),
    "torus": dict(size=(1.0, 0.2, 1.0)), "tube": dict(size=(1.0, 1.0, 1.0)), "kit": {},
    "own": {},
    # a ship's, or a base's
    "chamber": dict(size=(6.0, 3.0, 5.0)), "corridor": dict(size=(5.0, 2.8, 2.4)),
    "airlock": dict(size=(3.4, 2.8, 2.4)), "hatch": dict(size=(1.2, 2.1, 0.25)),
    "hangar": dict(size=(16.0, 7.0, 0.5)), "porthole": dict(size=(1.2, 1.2, 0.3), kind="round"),
    "crawlway": dict(size=(4.0, 1.3, 1.3)), "shaft": dict(size=(1.3, 5.0, 1.3)),
    "lift": dict(size=(2.4, 6.0, 2.4)), "bulkhead": dict(size=(3.0, 2.65, 0.12)),
    "plating": dict(size=(3.0, 3.0, 0.3)), "helm": dict(size=(1.8, 1.45, 1.0)),
    "console": dict(size=(1.6, 1.35, 0.8)), "screen": dict(size=(1.4, 0.9, 0.1)),
    "seat": dict(size=(0.75, 1.35, 0.8)), "sleeper": dict(size=(1.05, 1.05, 2.3)),
    "bunk": dict(size=(1.0, 2.1, 2.1)), "locker": dict(size=(0.8, 2.0, 0.55))
}
LOOKS = {  # what they're of, if the building has such: (the thing itself, its frame)
    "wall": ("plaster", None), "floor": ("oak", None), "door": ("door", "white"), "window": ("glass", "white"),
    "roof": ("tiles", "plaster"), "column": ("white", "white"), "rail": ("white", "white"), "stairs": ("oak", None),
    **{k: ("hull", "inside") for k in hullparts.NAMES}, "hatch": ("inside", "hull"),
    "hangar": ("hull", "steel"), "porthole": ("hull", "steel"), "bulkhead": ("inside", "hull"),
    "plating": ("hull", "steel")
}
HULL = {  # the colours those need, for a building that hasn't any such
    "hull": ("plating", (0.50, 0.53, 0.58)), "inside": ("composite", (0.66, 0.69, 0.73)),
    "steel": ("metal", (0.55, 0.57, 0.60))
}
GRIDS, ANGLES = (0.5, 0.25, 0.1, 0.05, 0.0), (90, 45, 15, 5)
FAR, NEAR = 60.0, 0.35                                   # how far off things can be put; and a wall's end is found
HANDLES = ((0, -1), (0, 1), (1, 1), (2, -1), (2, 1), (1, -1))         # which way (x, y, z), and which end


def box_of(s, b=None):
    """What a step takes up, in its own metres: (least corner, most corner). b: the Building, for its free forms."""
    if s.name == "mesh":
        p = b.points(s.asset)
        return p.min(0).astype(float), p.max(0).astype(float)
    if s.name == "kit":
        p = joinery._kit(s.asset)[1]["pos"]
        return p.min(0).astype(float), p.max(0).astype(float)
    if s.name == "slab":
        p = np.array(s["outline"])
        return np.array((p[:, 0].min(), 0.0, p[:, 1].min())), np.array((p[:, 0].max(), s["high"], p[:, 1].max()))
    x, y, z = s["size"]
    return np.array((-x / 2, 0.0, -z / 2)), np.array((x / 2, y, z / 2))


def box_all(steps, b):
    """What steps take up together, in the building's metres."""
    rows = []
    for s in steps:
        lo, hi = box_of(s, b)
        rows += [(s.matrix @ (*[(lo, hi)[c >> a & 1][a] for a in range(3)], 1.0))[:3] for c in range(8)]
    return np.min(rows, 0), np.max(rows, 0)


def moved(steps, m, yaw, size=1.0):
    """Steps taken elsewhere by a matrix, that turns them by yaw and makes them so many times as big."""
    out = []
    for q in steps:
        y, x, z = q["turn"]
        more = {"at": tuple((m @ (*q["at"], 1.0))[:3]), "turn": (_less(y + yaw), x, z)}
        if size != 1.0:
            if "size" in q.fields:
                more["size"] = tuple(np.array(q["size"]) * size)
            else:
                more["scale"] = tuple(np.array(q["scale"]) * size)
        out.append(q.but(**more))
    return out


def _yaw(way):
    return math.degrees(math.atan2(way[0], way[2]))


def _turned(yaw):
    a = math.radians(yaw)
    return np.array(((math.cos(a), 0.0, math.sin(a)), (0.0, 1.0, 0.0), (-math.sin(a), 0.0, math.cos(a))))


def _less(a):
    """An angle, from -180 to 180."""
    return (a + 180.0) % 360.0 - 180.0


class Builder:
    """See the module's doc. tool, kind, how ("add", "cut", "join", "common"), grid, angle, facing (degrees);
    chosen: the step that's being looked at more closely, or None; spot: (how far, where, its side's way, which step
    or None)."""

    def __init__(self, building, sound=lambda name, volume=0.5, pitch=1.0: None):
        self.sound = sound
        self.tool, self.kind, self.how, self.grid, self.angle = "put", "wall", "add", 0.25, 90
        self.facing, self.asset, self.frame = 0.0, "", False           # frame: it's their frames that are painted
        self.own = None                                  # (its name, its steps in this building, what they take up)
        self.usual = {k: dict(v) for k, v in USUAL.items()}
        self.said, self._said_at = "", -99.0
        self.begin(building)

    def begin(self, building):
        """Another one."""
        self.b, self.chosen, self.spot, self.fits, self.changed = building, None, None, True, False
        self._from = self._held = self._side = self.own = None
        if self.kind == "own":
            self.kind = "wall"
        names = list(building.colours)
        self.looks = {k: tuple(names.index(n) if n in names else -1 for n in LOOKS.get(k, (None, None)))
                      for k in USUAL}
        self.eye, self.way = np.zeros(3), np.array((0.0, 0.0, -1.0))

    def say(self, words):
        self.said, self._said_at = str(words), time.perf_counter()

    fresh = property(lambda self: time.perf_counter() - self._said_at < 6.0, doc="Whether that's just been said.")
    busy = property(lambda self: self._from is not None or self._held is not None or self._side is not None,
                    doc="Whether something's being drawn out, or carried.")

    # ------------------------------------------------------------------ what's done
    def _all(self, steps, chosen=None):
        """Has the building of those steps, if there can be such a one: whether there can."""
        was = self.b.steps
        try:
            self.b.all(steps)
            self.b.things()
        except JoineryError as e:
            if self.b.steps is not was:
                self.b.undo()
                self.b._undone.clear() if hasattr(self.b, "_undone") else None
            self.say(str(e)[:1].upper() + str(e)[1:])
            self.sound("ui_error", 0.4)
            return False
        self.chosen, self.changed = chosen, True
        self._again()
        return True

    def _again(self):
        """What it's pointed at, now that there's something else there."""
        if self.spot is not None:
            self.spot = self.meet()

    def undo(self):
        self.drop()
        if self.b.undo():
            self.changed = True
            self._again()
            self.sound("ui_click", 0.4, 0.8)
        self.chosen = None

    def redo(self):
        self.drop()
        if self.b.redo():
            self.changed = True
            self._again()
            self.sound("ui_click", 0.4, 1.2)
        self.chosen = None

    def pick_kind(self, kind, asset=""):
        """What's to be put there next."""
        if kind != self.kind or asset != self.asset:
            self.drop()
        self.kind, self.asset, self.tool = kind, asset or self.asset, "put"
        if kind in hullparts.NAMES and min(self.looks[kind]) < 0:
            try:
                for n in LOOKS[kind]:
                    if n not in self.b.colours:
                        self.b.colour(n, *HULL[n])
                self.looks[kind] = tuple(map(self.b.number, LOOKS[kind]))
            except JoineryError as e:                    # (it has as many colours as there can be)
                self.say(e)

    def pick_own(self, name, other, loose=True):
        """A Building that's to be put into this one next, as one thing: it brings its colours and its shapes."""
        self.drop()
        b, n = self.b.copy(), len(self.b.steps)
        try:
            label = housein.add(b, other, (0, 0, 0), 0.0, name)
        except JoineryError as e:
            self.sound("ui_error", 0.4)
            return self.say(f"{name}: {e}")
        for k, c in b.colours.items():
            if k not in self.b.colours:
                self.b.colour(k, *c)
        for k, v in b.shapes.items():
            self.b.shape(k, v)
        steps = b.steps[n:]
        if steps:
            self.own = label, steps, box_all(steps, self.b), loose
            self.kind, self.tool = "own", "put"

    def pick_tool(self, tool):
        if tool != self.tool:
            self.drop()
            self.tool = tool

    def pick_colour(self, name):
        """For what's put there next, and for the brush."""
        n = self.b.number(name)
        one, two = self.looks[self.kind]
        self.looks[self.kind] = (one, n) if self.frame else (n, two)
        self.brush = n

    brush = None
    deck = 0.0                                           # how high the ground is that's built on

    @property
    def colour(self):
        """The number of the colour that's chosen."""
        if self.tool == "paint" and self.brush is not None:
            return min(self.brush, len(self.b.colours) - 1)
        return max(0, self.looks[self.kind][1 if self.frame else 0])

    def turn(self, by=1):
        """By one step round: what's put there next, or what's held, or chosen."""
        if self._held is not None:
            self._held["turn"] += by * self.angle
            return self._carried()
        if self.tool == "size" and self.chosen is not None:
            s = self.b.steps[self.chosen]
            y, x, z = s["turn"]
            return self.change(turn=(_less(y + by * self.angle), x, z))
        self.facing = _less(self.facing + by * self.angle)
        self.sound("ui_click", 0.25, 1.1)

    def raise_(self, by):
        """What's held, or chosen, up or down by so many metres."""
        if self._held is not None:
            self._held["up"] += by
            return self._carried()
        if self.chosen is not None:
            x, y, z = self.b.steps[self.chosen]["at"]
            who = self.whole(self.chosen)
            if len(who) > 1:
                steps = list(self.b.steps)
                try:
                    for k in who:
                        x, y, z = steps[k]["at"]
                        steps[k] = steps[k].but(at=(x, y + by, z))
                except JoineryError as e:
                    return self.say(e)
                return self._all(steps, self.chosen)
            self.change(at=(x, y + by, z))

    def change(self, colour=None, trim=None, **fields):
        """The chosen step, with something else about it."""
        if self.chosen is None:
            return False
        steps, i = list(self.b.steps), self.chosen
        try:
            steps[i] = steps[i].but(colour, trim, **fields)
        except JoineryError as e:
            self.say(e)
            return False
        return steps[i] == self.b.steps[i] or self._all(steps, i)

    def remove(self, i=None):
        """A step, and what's in it."""
        i = self.chosen if i is None else i
        if i is None:
            return
        gone = {i, *self.with_it(i)}
        if self._all([s for k, s in enumerate(self.b.steps) if k not in gone]):
            self.sound("dig", 0.4)

    def break_up(self):
        """The chosen one, into the shapes it's made of."""
        if self.chosen is not None:
            n = self.b.break_up(self.chosen)
            self.say(f"It's {n} shapes now" if n else "That one stays as it is")
            self.changed, self.chosen = self.changed or bool(n), None
            self._again()

    def with_it(self, i):
        """Which other steps go where that one goes: doors and windows that are in it, and what's cut out of it."""
        s = self.b.steps[i]
        if s.label in self.b.props or s.of in self.b.props:
            return [k for k in self.whole(i) if k != i]
        if s.name in SET or s.how == "cut":
            return []
        back, (lo, hi), out = np.linalg.inv(s.matrix), box_of(s, self.b), []
        for k, q in enumerate(self.b.steps):
            if k != i and (q.name in SET or q.how == "cut" and k > i) and q.of not in self.b.props:
                a, b = box_of(q, self.b)
                mid = (back @ q.matrix @ (*((a + b) / 2), 1.0))[:3]
                if (mid > lo - 0.02).all() and (mid < hi + 0.02).all():
                    out.append(k)
        return out

    def whole(self, i):
        """The steps of the loose thing that a step's part of; or that one alone."""
        s, all_ = self.b.steps[i], self.b.props
        name = s.label if s.label in all_ else s.of if s.of in all_ else None
        return [i] if not name else [k for k, q in enumerate(self.b.steps) if name in (q.label, q.of)]

    def loose(self, on):
        """Whether the chosen one can be picked up, or stands where it's been put."""
        i = self.chosen
        s = self.b.steps[i] if i is not None else None
        if s is None or s.name in SET or s.how != "add":
            return
        if on and not s.label:
            name = self._name(name_of(s))
            steps = list(self.b.steps)
            steps[i] = s.but(label=name)
            if not self._all(steps, i):
                return
            s = self.b.steps[i]
        self.b.prop(s.label, on)
        self.changed = True

    def _name(self, name):
        """That, or if there's something of that name already, another like it."""
        there, n, to = {q.label for q in self.b.steps} | self.b.props, 2, name
        while to in there:
            to, n = f"{name} {n}", n + 1
        return to

    def _another(self, steps):
        """A loose thing's steps, by a name of their own."""
        name = next((q.label for q in steps if q.label in self.b.props), None)
        if name is None:
            return steps
        to = self._name(name.rstrip("0123456789 ") or name)
        self.b.prop(to)
        return [q.but(label=to if q.label == name else None, of=to if q.of == name else None) for q in steps]

    # ------------------------------------------------------------------ where it's pointed
    def aim(self, eye, way):
        """From the eye or the hand, along a way."""
        self.eye, self.way = np.asarray(eye, float), np.asarray(way, float) / np.linalg.norm(way)
        self.spot = self.meet(self._held["who"] if self._held is not None else ())

    def meet(self, but=()):
        """What the line comes to: see spot. None if there's nothing."""
        hit = self.b.ray(self.eye, self.way, FAR, but)
        if self.way[1] < -1e-4 and self.eye[1] > self.deck:
            t = (self.deck - self.eye[1]) / self.way[1]
            if t < (hit[0] if hit is not None else FAR):
                return t, self.eye + self.way * t, np.array((0.0, 1.0, 0.0)), None
        return None if hit is None else (hit[0], np.array(hit[1]), np.array(hit[2]), hit[3])

    def _level(self, y):
        """Where the line comes to a height, no further off than FAR."""
        t = (y - self.eye[1]) / self.way[1] if abs(self.way[1]) > 1e-6 else math.inf
        if not 0 < t < FAR:
            flat = self.way * (1, 0, 1)
            n = float(np.linalg.norm(flat))
            if n < 1e-6:
                return None
            t = FAR * 0.5
            p = self.eye + flat / n * t
            return np.array((p[0], y, p[2]))
        return self.eye + self.way * t

    def on_grid(self, v, k=1.0):
        g = self.grid * k
        return np.round(np.asarray(v, float) / g) * g if g else np.asarray(v, float)

    def _snapped(self, p):
        x, _, z = self.on_grid(p)
        return np.array((x, p[1], z))

    def ends(self, but=()):
        """Where walls and rails end, in the middle of them, at their foot."""
        out = []
        for k, s in enumerate(self.b.steps):
            if s.name in RUN and k not in but:
                x, _, z = s["size"]
                for a in (-1, 1):
                    out.append((s.matrix @ (a * max(0.0, x / 2 - z / 2), 0, 0, 1))[:3])
        return out

    def _foot(self, p):
        """A place on the side of a wall, down at its foot."""
        if self.spot is not None and self.spot[3] is not None and abs(self.spot[2][1]) < 0.5:
            s = self.b.steps[self.spot[3]]
            if s.name in RUN or s.name in hullparts.HOLLOW:
                return np.array((p[0], s["at"][1], p[2]))
        return p

    def _end(self, p):
        """The end of a wall that's by a place, or None."""
        some = [q for q in self.ends() if math.hypot(q[0] - p[0], q[2] - p[2]) < NEAR and abs(q[1] - p[1]) < 0.35]
        return min(some, key=lambda q: math.dist(q, p), default=None)

    # ------------------------------------------------------------------ what's put there
    def _step(self, at, size=None, turn=None, **more):
        """The step there'd be."""
        f = {**self.usual[self.kind], **more, "at": tuple(at), "turn": self.facing if turn is None else turn}
        if self.kind == "own":                           # (a box that stands for it till it's there)
            return joinery.step("box", 0, size=(1, 1, 1), **f)
        if size is not None:
            f["size"] = tuple(size)
        if self.kind == "kit":
            return joinery.step("kit", asset=self.asset, **f)
        if self.kind in joinery.PRIMITIVES:
            f["how"] = self.how
        one, two = self.looks[self.kind]
        if self.how == "cut" and self.kind in joinery.PRIMITIVES:
            one = -1
        elif one < 0:
            one = 0
        return joinery.step(self.kind, one, two if self.kind in joinery.TRIMMED else -1, **f)

    def planned(self):
        """The steps that a press (or letting go) would put there. fits: whether they can be."""
        return self._all_of(self._plan())

    def _all_of(self, steps):
        """What a step stands for: itself, or all of a thing of your own."""
        if self.kind != "own" or not steps:
            return steps
        s, m = steps[0], np.eye(4)
        m[:3, :3], m[:3, 3] = _turned(s["turn"][0]), s["at"]
        try:
            return moved(self.own[1], m, s["turn"][0])
        except JoineryError:
            self.fits = False
            return []

    def _plan(self):
        self.fits = True
        if self.spot is None and self._from is None or self.kind == "kit" and not self.asset or \
                self.kind == "own" and self.own is None:
            return []
        try:
            s = self._drawn() if self._from is not None else self._usual()
        except JoineryError:
            self.fits = False
            return []
        return [] if s is None else [s]

    def _usual(self):
        """One of the usual size, where it's pointed."""
        _, p, n, i = self.spot
        size = self.usual[self.kind].get("size")
        if self.kind in SET:
            got = self._set_in(self.spot, size)
            if got is None:
                self.fits = False
                return self._step(self._snapped(p))
            return self._step(got[0], got[1], got[2])
        if self.kind in ("roof", "floor") and i is not None:
            got = self._over(i, p)
            if got is not None:
                at, (x, z), turn = got
                if self.kind == "floor":
                    return self._step(at, (x, size[1], z), turn)
                kind = self.usual["roof"].get("kind", "gable")
                high = 0.2 if kind == "flat" else max(0.8, min(5.0, 0.32 * min(x, z)))
                if kind in ("cone", "dome"):
                    high = min(x, z) * (0.9 if kind == "cone" else 0.5)
                if z > x + 0.05 and kind not in ("cone", "dome", "flat"):          # (its ridge goes the long way)
                    x, z, turn = z, x, _less(turn + 90.0)
                return self._step(at, (x, high, z), turn)
        if self.kind == "kit":
            lo, hi = joinery._kit(self.asset)[1]["pos"].min(0), joinery._kit(self.asset)[1]["pos"].max(0)
            size = hi - lo
        if self.kind == "own":
            size = self.own[2][1] - self.own[2][0]
        if self.kind in RUN:
            p = self._foot(p)
            end = self._end(p)
            p = self._snapped(p) if end is None else end
            return self._step(p)
        size = np.asarray(size, float)
        if self.kind not in ("floor", "roof", "stairs"):
            if self.how == "cut" and self.kind in joinery.PRIMITIVES:        # (it goes into what's there)
                q = self.on_grid(p, 0.5) - (0, size[1] / 2, 0)
                return self._step(q, turn=_yaw(n) if abs(n[1]) < 0.5 else None)
            if abs(n[1]) < 0.5 and i is not None and self.kind in hullparts.HOLLOW and \
                    self.b.steps[i].name in hullparts.HOLLOW:          # (side by side, their floors level)
                q = self._foot(p + n * (size[2] / 2))
                along = np.array((n[2], 0.0, -n[0]))
                return self._step(q + along * (self.on_grid(q @ along) - q @ along), turn=_yaw(n))
            if abs(n[1]) < 0.5 and i is not None:        # against a wall
                q = p + n * (size[2] / 2)
                along = np.array((n[2], 0.0, -n[0]))
                q = q + along * (self.on_grid(q @ along, 0.5) - q @ along)
                q[1] = max(self.deck, float(self.on_grid(p[1] - size[1] / 2, 0.5)))
                return self._step(q, turn=_yaw(n))
            if n[1] < -0.5:                              # under a ceiling
                return self._step(self._snapped(p) - (0, size[1], 0))
        return self._step(self._snapped(p))

    def _set_in(self, spot, size):
        """Where a door or a window goes in what's there: (at, size, turn), or None."""
        _, p, n, i = spot
        if i is None or abs(n[1]) > 0.3:
            return None
        s, (w, h, _) = self.b.steps[i], size
        name = self.kind if self._held is None else self._held["steps"][0].name
        door = name in ("door", "hatch", "hangar")
        if s.name in SET:                                # (the wall it's in, then)
            i = next((k for k, q in enumerate(self.b.steps) if q.name not in SET and i in self.with_it(k)), None)
            if i is None:
                return None
            s = self.b.steps[i]
        if s.name in ("chamber", "corridor", "airlock", "lift"):
            m, half = s.matrix, np.array(s["size"]) / 2
            q, face = (np.linalg.inv(m) @ (*p, 1.0))[:3], m[:3, :3].T @ n
            a = 0 if abs(face[0]) > abs(face[2]) else 2
            e = 1.0 if q[a] > 0 else -1.0
            if name in ("hangar", "porthole"):           # (as much of it as there's wall for)
                w = min(w, max(0.5, 2 * (half[2 - a] - hullparts.WALL) - (1.4 if s.name == "chamber" else 0.5)))
                h = min(h, max(0.5, s["size"][1] - hullparts.WALL - hullparts.FLOOR - 0.35))
            room = max(0.0, half[2 - a] - hullparts.WALL - w / 2)
            q[2 - a] = max(-room, min(room, float(self.on_grid(q[2 - a], 0.5))))
            q[a] = e * (half[a] - (0.05 if a == 0 and s.name != "chamber" else hullparts.WALL / 2))
            low = hullparts.FLOOR + (0.0 if name != "porthole" else 0.15)
            most = s["size"][1] - hullparts.WALL - 0.15 - h if name == "porthole" else 1e9
            q[1] = hullparts.FLOOR if door else max(low, min(most, float(self.on_grid(q[1] - h / 2, 0.5))))
            face = np.zeros(3)
            face[a] = e if self.kind != "window" else -e
            return (m @ (*q, 1.0))[:3], (w, h, max(0.25, size[2])), _yaw(m[:3, :3] @ face)
        if s.name in ("wall", "box", *hullparts.WALLS):
            m, k = s.matrix, np.array(s.fields.get("scale", (1, 1, 1)))
            x, y, z = np.array(s["size"]) * k
            q = (np.linalg.inv(m) @ (*p, 1.0))[:3] * k
            face = (np.linalg.inv(m)[:3, :3] @ n) * k
            if abs(face[2]) < abs(face[0]):              # (its narrow end)
                return None
            u = float(self.on_grid(q[0], 0.5))
            room = max(0.0, (x - w) / 2)
            u = max(-room, min(room, u))
            v = 0.0 if door else float(self.on_grid(q[1] - h / 2, 0.5))
            v = max(0.0, min(max(0.0, y - h), v))
            at = (m @ (*(np.array((u, v, 0.0)) / k), 1.0))[:3]
            return at, (w, h, z), _less(s["turn"][0] + (180.0 if face[2] < 0 else 0.0))
        at = p - n * 0.1 - (0, h / 2, 0)
        if door:
            at[1] = self.b.things() and min(t.box[0][1] for t in self.b.things() if t.step == i)
        else:
            at[1] = max(self.deck, float(self.on_grid(at[1], 0.5)))
        return at, (w, h, 0.4), _yaw(n)

    def room(self, i):
        """The walls that go on from a wall, end to end, itself among them."""
        def two(k):
            s = self.b.steps[k]
            x, _, z = s["size"]
            return [(s.matrix @ (a * max(0.0, x / 2 - z / 2), 0, 0, 1))[:3] for a in (-1, 1)]
        walls = {k: two(k) for k, s in enumerate(self.b.steps) if s.name == "wall"}
        got, todo = {i}, [i]
        while todo:
            a = todo.pop()
            wide = self.b.steps[a]["size"][2]
            for k, q in walls.items():
                if k not in got and any(math.dist(u, v) < wide * 1.6 + 0.15 for u in walls[a] for v in q):
                    got.add(k)
                    todo.append(k)
        return sorted(got)

    def _over(self, i, p):
        """What's to go on top of what's there: (at, (how long, how deep), turn), or None."""
        s = self.b.steps[i]
        if s.name in SET:
            return None
        if s.name == "wall":
            turn, rows = s["turn"][0], []
            back = _turned(turn).T
            for k in self.room(i):
                q = self.b.steps[k]
                lo, hi = box_of(q, self.b)
                for c in range(8):
                    rows.append(back @ (q.matrix @ (*[(lo, hi)[c >> a & 1][a] for a in range(3)], 1.0))[:3])
            rows = np.array(rows)
            lo, hi = rows.min(0), rows.max(0)
        elif s.name in ("floor", "roof", "stairs", "kit", "mesh") or s["turn"][1:] != (0.0, 0.0):
            return None
        else:
            lo, hi = box_of(s, self.b)
            turn, k = s["turn"][0], np.array(s.fields.get("scale", (1, 1, 1)))
            off = _turned(turn).T @ np.array(s["at"])
            lo, hi = lo * k + off, hi * k + off
        mid = _turned(turn) @ ((lo[0] + hi[0]) / 2, hi[1], (lo[2] + hi[2]) / 2)
        return mid, (float(hi[0] - lo[0]), float(hi[2] - lo[2])), turn

    def _drawn(self):
        """What's been drawn out, from where it was pressed to where it's pointed now."""
        a, size = self._from["at"], self.usual[self.kind].get("size")
        b = self._level(a[1])
        if b is None or size is None or not self._from["out"]:
            return self._from["one"]
        d = b - a
        if self.kind in RUN:
            q = self._foot(self.spot[1]) if self.spot is not None else b
            end = self._end(q if abs(q[1] - a[1]) < 0.35 else b)
            if end is not None and math.dist(end, a) > 0.2:
                d = end - a
            else:
                yaw, far = math.degrees(math.atan2(-d[2], d[0])), math.hypot(d[0], d[2])
                step = min(self.angle, 45)
                if self.grid:
                    yaw, far = round(yaw / step) * step, float(self.on_grid(far))
                d = np.array((math.cos(math.radians(yaw)), 0.0, -math.sin(math.radians(yaw)))) * far
            far = math.hypot(d[0], d[2])
            if far < 0.2:
                return self._from["one"]
            turn = math.degrees(math.atan2(-d[2], d[0]))
            return self._step(a + d / 2, (far + size[2], size[1], size[2]), turn)       # (round the corner, too)
        back = _turned(self.facing).T
        q = self.on_grid(back @ d) if self.grid else back @ d
        if max(abs(q[0]), abs(q[2])) < 0.2:
            return self._from["one"]
        x, z = (max(abs(q[0]), self.grid or 0.05), max(abs(q[2]), self.grid or 0.05))
        q = np.array((math.copysign(x, q[0] or 1.0), 0.0, math.copysign(z, q[2] or 1.0)))
        return self._step(a + _turned(self.facing) @ q / 2, (x, size[1], z), self.facing)

    # ------------------------------------------------------------------ pressed, drawn, let go
    def press(self):
        """The tool, on what it's pointed at. Whether anything came of it."""
        spot = self.spot
        if self.busy:
            self.drop()
        if self.tool == "size":
            side = self.handle()
            if side is not None:
                self._side = dict(side=side, step=self.b.steps[self.chosen], now=self.b.steps[self.chosen])
                return True
        if spot is None:
            return False
        i = spot[3]
        if self.tool == "put":
            one = self._plan()
            if not one:
                return False
            wall = self.kind in SET or self.kind in ("column", "kit", "own") or \
                abs(spot[2][1]) < 0.5 and self.kind not in RUN
            fits = self.fits
            at = np.array(one[0]["at"]) if self.kind in RUN else self._snapped(spot[1])
            at[1] = one[0]["at"][1] if self.kind in RUN else spot[1][1]
            self._from = dict(at=at, one=one[0], out=False, still=wall, fits=fits, was=np.array(spot[1]))
            return True
        if i is None:
            self.chosen = None
            return False
        if self.tool == "size":
            self.chosen = i
            self.sound("ui_click", 0.3)
        elif self.tool == "paint":
            s = self.b.steps[i]
            frame = self.frame and s.name in joinery.TRIMMED
            q = s if s.name == "kit" else s.but(trim=self.colour) if frame else s.but(colour=self.colour)
            if s.name == "kit":
                self.say("Those have colours of their own")
            elif q != s:
                steps = list(self.b.steps)
                steps[i] = q
                if self._all(steps):
                    self.sound("ui_click", 0.35, 1.3)
        elif self.tool == "away":
            self.remove(i)
        elif self.tool in ("move", "copy"):
            self._take(i, np.array(spot[1]), "line")
        return True

    def drag(self):
        """After aim(), while it's held."""
        if self._from is not None:
            f = self._from
            if not f["still"] and not f["out"]:
                q = self._level(f["was"][1])
                f["out"] = q is not None and math.dist(q, f["was"]) > max(0.25, self.grid * 0.8)
            if f["still"]:                               # (it goes along, till it's let go)
                one = self._usual_or_none()
                if one is not None:
                    f["one"], f["fits"] = one, self.fits
        elif self._side is not None:
            self._pull()
        elif self._held is not None and self._held["by"] == "line":
            self._carried()

    def _usual_or_none(self):
        if self.spot is None:
            return None
        self.fits = True
        try:
            return self._usual()
        except JoineryError:
            self.fits = False
            return None

    def let_go(self):
        """What's been drawn out, or carried, is there now."""
        done = None
        if self._from is not None:
            try:
                s, fits = self._drawn(), self._from["fits"] or self._from["out"]
            except JoineryError as e:
                s, fits = None, True
                self.say(e)
            self._from = None
            if not fits:
                self.say(f"A {self.kind} goes in a wall")
                self.sound("ui_error", 0.4)
            elif s is not None:
                rows = self._all_of([s])
                if self.kind == "own" and self.own[3]:
                    name = self._name(self.own[0].rstrip("0123456789 ") or self.own[0])
                    self.b.prop(name)
                    rows = [q.but(label=name if q.label else None, of=name if q.of else None) for q in rows]
                done = bool(rows) and self._all([*self.b.steps, *rows])
        elif self._side is not None:
            q, i = self._side["now"], self.chosen
            self._side = None
            if q != self.b.steps[i]:
                steps = list(self.b.steps)
                steps[i] = q
                done = self._all(steps, i)
        elif self._held is not None:
            h, self._held = self._held, None
            steps = list(self.b.steps)
            if not h["fits"]:
                self.say(f"A {h['steps'][0].name} goes in a wall")
                self.sound("ui_error", 0.4)
            elif h["copy"]:
                if h["now"] != h["steps"]:
                    done = self._all(steps + self._another(h["now"]))
            elif h["now"] != h["steps"]:
                for k, s in zip(h["who"], h["now"]):
                    steps[k] = s
                done = self._all(steps)
        if done:
            self.sound("piece_tap", 0.6)
        return bool(done)

    def drop(self):
        """As if it had never been pressed."""
        self._from = self._held = self._side = None

    # ------------------------------------------------------------------ carried
    def _take(self, i, at, by, copy=None):
        """Has hold of a step, and what goes with it. by: "line" or "hand"."""
        who = [i, *self.with_it(i)]
        steps = [self.b.steps[k] for k in who]
        s = steps[0]
        foot = np.array(s["at"])
        copy = self.tool == "copy" if copy is None else copy
        self._held = dict(who=who if not copy else [], steps=steps, now=steps, at=at, by=by, turn=0.0, up=0.0,
                          copy=copy, fits=True, size=1.0, rests=self._under(foot, who) is not None)
        self.sound("ui_click", 0.35, 0.9)

    def _under(self, p, but, up=0.05, down=0.05):
        """How high what's under a place is, if that's near its height."""
        hit = self.b.ray(np.asarray(p, float) + (1e-4, up, 1e-4), (0.0, -1.0, 0.0), up + down, but)
        best = hit[1][1] if hit is not None else None
        if p[1] - down <= self.deck and best is None:
            best = self.deck
        return best

    def _carried(self):
        """Where what's held is now, by the line."""
        h = self._held
        if h["by"] != "line":
            return self._placed(h["m"])
        s = h["steps"][0]
        if s.name in SET and len(h["steps"]) == 1:
            got = self._set_in(self.spot, np.array(s["size"])) if self.spot is not None else None
            h["fits"] = got is not None or h["now"] is h["steps"]
            if got is not None:
                h["now"] = [s.but(at=got[0], size=got[1], turn=got[2])]
            return
        p = self._level(h["at"][1])
        if p is None:
            return
        self._put((p - h["at"]) * (1, 0, 1), h["turn"])

    def _put(self, by, yaw, exact=False):
        """What's held, so far from where it was, and turned about the first one's foot."""
        h = self._held
        s = h["steps"][0]
        foot = np.array(s["at"])
        to = foot + by
        if not exact:
            to = foot + self.on_grid(by) if self._off_grid(foot) else self.on_grid(to)
            to[1] = foot[1] + by[1]
        if h["rests"] and not exact and h["by"] == "line":
            low = self._under(to + (0, 0.6, 0), h["who"], 0.0, 60.0)
            to[1] = low if low is not None else self.deck
        to[1] += h["up"]
        m = np.eye(4)
        m[:3, :3] = _turned(yaw) * h["size"]
        m[:3, 3] = to - m[:3, :3] @ foot
        try:
            h["now"] = moved(h["steps"], m, yaw, h["size"])
        except JoineryError:                             # (further off, or bigger, than can be: it stays)
            pass

    def _off_grid(self, p):
        return bool(self.grid) and np.abs(self.on_grid(p) - p)[[0, 2]].max() > 1e-3

    def grab(self, hand, copy=False):
        """By hand: what's at its end, or what it points at. Whether there's anything."""
        m = np.asarray(hand, float)
        self.drop()
        near = [t for t in self.b.things() if t.shape is not None and t.shape.holds(m[:3, 3])]
        if near:
            i = near[0].step
        else:
            self.eye, self.way = m[:3, 3], -m[:3, 2]
            spot = self.meet()
            if spot is None or spot[3] is None or spot[0] > 12.0:
                return False
            i = spot[3]
        self._take(i, m[:3, 3].copy(), "hand", copy)
        self._held["first"] = self._held["m"] = m.copy()
        return True

    def carry(self, hand):
        """It goes where the hand takes it, and turns as that turns."""
        if self._held is not None and self._held["by"] == "hand":
            self._held["m"] = np.asarray(hand, float).copy()
            self._placed(self._held["m"])

    def _placed(self, m):
        h = self._held
        by = m @ np.linalg.inv(h["first"])
        s = h["steps"][0]
        if s.name in SET and len(h["steps"]) == 1:       # (from wall to wall, by where it's pointed)
            self.eye, self.way = m[:3, 3], -m[:3, 2]
            self.spot = self.meet(h["who"])
            h["by"] = "line"
            self._carried()
            h["by"] = "hand"
            return
        ahead = by[:3, :3] @ (0.0, 0.0, 1.0)
        yaw = _yaw(ahead) if math.hypot(ahead[0], ahead[2]) > 0.3 else 0.0
        yaw = round(yaw / self.angle) * self.angle + h["turn"]
        foot = np.array(s["at"])
        to = (by @ (*foot, 1.0))[:3]
        g = self.grid * 0.5
        d = to - foot
        if g:
            d = np.round((to if not self._off_grid(foot) else d) / g) * g - (foot if not self._off_grid(foot) else 0)
        low = self._under(foot + d, h["who"], 0.25, 0.15)        # (near enough, it stands on what's there)
        if low is not None:
            d[1] = low - foot[1]
        self._put(d, yaw, True)

    def stretch(self, k):
        """What's held in both hands: so many times as big as it was."""
        if self._held is not None:
            size = max(0.05, min(20.0, float(k)))
            self._held["size"] = round(size * 20) / 20 if self.grid else size
            self._placed(self._held["m"]) if self._held["by"] == "hand" else self._carried()

    # ------------------------------------------------------------------ made bigger, by its sides
    def handles(self):
        """What the chosen one can be drawn out by: [(place, which way (x, y, z), which end)]."""
        if self.chosen is None or self.chosen >= len(self.b.steps):
            return []
        s = self._side["now"] if self._side is not None else self.b.steps[self.chosen]
        m, (lo, hi) = s.matrix, box_of(s, self.b)
        mid, out = (lo + hi) / 2, []
        for a, end in HANDLES:
            if s.name in SET and a == 2 or s.name in ("kit", "mesh") and end < 0:
                continue
            p = mid.copy()
            p[a] = (lo, hi)[end > 0][a]
            out.append(((m @ (*p, 1.0))[:3], a, end))
        return out

    def handle(self):
        """The one that's pointed at, or None: (place, which way, which end)."""
        best = None
        for q in self.handles():
            d = q[0] - self.eye
            t = float(d @ self.way)
            if t > 0:
                off = float(np.linalg.norm(d - self.way * t)) / (0.09 + 0.018 * t)
                if off < 1.0 and (best is None or off < best[0]):
                    best = off, q
        return best[1] if best is not None else None

    def _pull(self):
        q = self._side
        s, (p, a, end) = q["step"], q["side"]
        m = s.matrix
        n = m[:3, a] / np.linalg.norm(m[:3, a])
        w = p - self.eye                                 # where the side's own line is nearest to the one that points
        b, d, e = float(n @ self.way), float(n @ w), float(self.way @ w)
        k = 1.0 - b * b
        if k < 1e-3:
            return
        far = float((b * e - d) / k) * end
        lo, hi = box_of(s, self.b)
        size = (hi - lo)[a] * float(np.linalg.norm(m[:3, a]))
        want = size + far
        want = float(self.on_grid(want)) if self.grid else want
        want = max(self.grid or 0.02, want) if size > 0.3 or want > 0.3 else max(0.02, size + round(far / 0.05) * 0.05)
        by = n * end * (want - size)
        # the other end stays where it is; and its foot's what it stands on
        at = np.array(s["at"]) + (by / 2 if a != 1 else by if end < 0 else 0)
        try:
            if "size" in s.fields:
                v = np.array(s["size"])
                v[a] *= want / size
                q["now"] = s.but(at=tuple(at), size=tuple(v))
            elif s.name == "slab" and a == 1:
                q["now"] = s.but(at=tuple(at), high=s["high"] * want / size)
            else:
                v = np.array(s["scale"])
                v[a] *= want / size
                at = np.array(s["at"])                   # (a model's foot isn't in its middle)
                v = v if s.name not in ("kit", "mesh") else np.array(s["scale"]) * want / size
                q["now"] = s.but(at=tuple(at), scale=tuple(v))
        except JoineryError as e:
            self.say(e)

    # ------------------------------------------------------------------ what's to be seen of it
    def ghosts(self):
        """[Step]: what there'd be, to be drawn as something that's not there yet."""
        if self._held is not None:
            self.fits = self._held["fits"]
            return self._held["now"]
        if self._side is not None:
            self.fits = True
            return [self._side["now"]]
        if self.tool != "put":
            return []
        if self._from is not None:
            try:
                out = [self._drawn()]
            except JoineryError:
                out = []
            out = self._all_of(out)
            self.fits = self._from["fits"] or self._from["out"]
            return out
        return self.planned()

    def marked(self):
        """The step that a press would do something to, or None."""
        if self.busy or self.tool == "put":
            return None
        if self.tool == "size" and self.handle() is not None:
            return self.chosen
        return self.spot[3] if self.spot is not None else None

    def words(self):
        """What it's about to do, in a few words."""
        if self.fresh and self.said:
            return self.said
        if self._from is not None or self._side is not None or self._held is not None:
            s = (self.ghosts() or [None])[0]
            if s is not None and "size" in s.fields:
                return f"{s.name.capitalize()}: " + " x ".join(f"{v:.2f}" for v in s["size"]) + " m"
        i = self.marked()
        if i is not None and i < len(self.b.steps):
            return dict((k, n) for k, n, _ in TOOLS)[self.tool] + f": {name_of(self.b.steps[i])}"
        return ""


def name_of(s):
    """What a step's called, for people."""
    if s.label:
        return s.label
    if s.name == "mesh":
        return s.asset
    if s.name == "kit":
        return s.asset.split("/")[-1].replace("_", " ")
    return {"can": "cylinder", "torus": "ring", "tube": "pipe", "ball": "sphere", "chamber": "room",
            "shaft": "ladder shaft", "bulkhead": "inner wall", "plating": "outer wall", "screen": "panel"
            }.get(s.name, s.name)


