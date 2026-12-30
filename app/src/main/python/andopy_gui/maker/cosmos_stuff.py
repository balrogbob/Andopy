"""What isn't fixed down in the rooms of a space game, for a player in a headset: cups, bottles, chairs, crates and
what's on the shelves can be picked up, stacked and thrown, aboard a ship, in a station, in a home, and in the middle
of storming somebody else's. Voyage.stuff is a Stuff, that does nothing till there's a headset. Nothing in a room has to
say what it does: procibattle.hifi's rooms remember which of their corners are a thing's own (geo.Solid.loose), and
everything else in them is what things lie on and bounce off.

    game.stuff.world                         # the physics.World, or None: in the rooms' own axes
    game.stuff.things                        # what's in it: each has a name, a body and whether it has moved
    game.stuff.takes(hand)                   # whether that hand has something, or something near enough to take

Lockers, drawers and the lever by a door that turns the room's lights down go with the hand that has hold of them, or
pushes (geo.Solid.hung, andopy_gui.leaves).

What hasn't been touched is drawn with the room, as ever. A thing that moves is taken out of the room's model and drawn
by itself, and put back when you leave.
"""
import math
import random

import numpy as np

from andopy_gui import physics, vr
from andopy_gui.gl import gles as g
from andopy_gui.leaves import Leaves
from andopy_gui.maker import hifi_view
from procibattle import homes, storming
from procibattle.hifi import rooms
from procibattle.hifi.geo import place

FOE = 8                                                  # people's layer: things strike them, hands go through
MOVABLE = {"chair": 6.0, "stool": 5.0}                   # furniture of your own that a hand can lift, and its kilograms
FRAGILE = {"cup", "bottle"}                              # (by the sound they make)
HARM = 4.0                                               # what physics.harm() comes to, beside the guns'
CROSS = ("Mind where you throw that!", "Do you mind?", "Ow! What was that for?", "Somebody call the watch.",
         "I'll have that back, thank you.", "Is that supposed to be funny?")


def _corners(solid):
    """(places, triangles) of a geo.Solid, packed or not."""
    a = getattr(solid, "a", None) or solid.arrays()
    return a["pos"], a["idx"]


def _shape(kind, points):
    """(shapes, kilograms) of a kind in rooms.LOOSE, from its corners in its own axes."""
    _, mass, form = rooms.LOOSE[kind]
    lo, hi = points.min(0).astype(float), points.max(0).astype(float)
    size, mid = hi - lo, (lo + hi) / 2
    if mass < 0:
        mass = max(0.2, -mass * float(np.prod(size)))
    if form == "can":
        return [physics.Can(float(max(size[0], size[2])) / 2, float(size[1]), mid)], mass
    if form == "box":
        return [physics.Box(size, mid)], mass
    return None, mass


class Thing:
    """Something loose: name, body; moved: whether it's been taken out of the room's model."""

    def __init__(self, kind, body, home, first=0, last=0, own=None):
        self.kind, self.name, self.body, self.home = kind, rooms.LOOSE[kind][0], body, home
        self.first, self.last = first, last              # its corners in the room's
        self.own = own                                   # or its place among a home's things
        self.moved, self.gpu, self.block = False, None, None


class Hung:
    """A door, a drawer or a lever of a room's: like a Thing, drawn with the room till it's moved."""

    own = None

    def __init__(self, leaf, home, first, last):
        self.leaf, self.home, self.first, self.last = leaf, home, first, last
        self.moved, self.gpu = False, None


class Stuff:
    """See the module doc."""

    def __init__(self, game):
        self.game, self.world, self.model = game, None, None
        self.things, self.seen, self.fits = [], None, {}
        self._people, self._struck, self._sign, self._missing = {}, {}, (), []
        self.leaves, self.hung = None, []

    # ------------------------------------------------------------------ from the picture
    def draw(self, model, B):
        """The rooms' model and matrix, as they're drawn. Rows for the picture: what's been moved in them."""
        self.seen = model, np.array(B, float)
        if self.world is None or model is not self.model:
            return []
        out = [t for t in self.things if t.moved and t.own is None]
        rows = [(self._gpu(t), B @ t.leaf.matrix) for t in self.hung if t.moved]
        if not out:
            return rows
        return rows + [(self._gpu(t), B @ m) for t, m in zip(out, self.world.matrices([t.body for t in out]))]

    def lit(self, lamps):
        """The rooms' lamps, turned down where a hand has turned them down."""
        down = {t.leaf.data: 1.0 - 0.94 * t.leaf.share for t in self.hung if t.leaf.kind == "lever" and t.leaf.value}
        if not down or self.model is None:
            return lamps, 1.0
        inn, d, out = self.model.interior, self.game.deck, []
        for at, c, r in lamps:
            room = inn.where(at[0], at[2])
            k = down.get(room.name, 1.0) if room is not None else 1.0
            out.append((at, tuple(v * k for v in c), r))
        room = inn.where(d.at[0], d.at[1]) if d is not None else None
        return out, 0.15 + 0.85 * down.get(room.name, 1.0) if room is not None else 1.0

    def place(self, i):
        """Where the i-th thing of a home is, if a hand has moved it: a matrix in the rooms' axes, else None."""
        t = next((t for t in self.things if t.own == i and t.moved), None)
        return t.body.matrix if t is not None else None

    def _gpu(self, t):
        if t.gpu is None:
            a = self.model.interior.solid.arrays()
            idx = a["idx"]
            mine = (idx[:, 0] >= t.first) & (idx[:, 0] < t.last)
            part = {k: v[t.first:t.last] for k, v in a.items() if k != "idx"}
            R = t.home[:3, :3]
            part["pos"] = ((part["pos"] - t.home[:3, 3]) @ R).astype(np.float32)
            part["nor"] = (part["nor"] @ R).astype(np.float32)
            t.gpu = hifi_view.Thing(dict(part, idx=idx[mine] - t.first))
        return t.gpu

    # ------------------------------------------------------------------ making it
    @property
    def wanted(self):
        """The Model of the rooms you're in, if there are hands to reach about in it."""
        g_, stage = self.game, vr.stage(self.game.gl)
        there = stage is not None and stage.world.want and stage.world.on
        if not there and not g_.adrift or self.seen is None or g_.deck is None or \
                g_.mode not in ("deck", "aboard", "raid") or g_.view != "eyes":
            return None
        m = self.seen[0]
        return m if m.interior is g_.deck.inn and "inside" in m.things else None

    def open(self, model):
        self.close()
        self.model, self.deck = model, self.game.deck
        self.world = w = physics.World(view=self.game.gl)
        w.afar = self.game.takes_afar
        inn = model.interior
        pos, idx = _corners(inn.solid)
        still = np.ones(len(pos), bool)
        sat = [f.at for f in self.deck.folk if f.clip == "sit"]
        for kind, a, b, at in getattr(inn.solid, "loose", ()):
            if b <= a or kind == "chair" and any(math.dist(p, at[[0, 2], 3]) < 0.5 for p in sat):
                continue                                 # (there's somebody in it)
            own = (pos[a:b] - at[:3, 3]) @ at[:3, :3]
            shapes, mass = _shape(kind, own)
            if shapes is None:                           # (one chair's like another)
                key = kind, b - a, tuple(np.round(np.ptp(own, axis=0), 3).tolist())
                if key not in self.fits:
                    mine = (idx[:, 0] >= a) & (idx[:, 0] < b)
                    self.fits[key] = physics.fit(own, idx[mine].astype(np.int64) - a, most=6)
                shapes = self.fits[key]
            still[a:b] = False
            t = Thing(kind, w.free(shapes, at, mass), at, a, b)
            t.body.data = t
            if rooms.LOOSE[kind][2] == "can":            # (a hand closes round it)
                lo, hi = own.min(0), own.max(0)
                t.body.grips = [((lo + hi) / 2 * (1.0, 0.8, 1.0), (0.0, 1.0, 0.0))]
            elif kind in ("pistol", "rifle", "tool"):
                t.body.grips = [((0.0, -0.045, -0.01), (0.0, 1.0, 0.0))]
            t.body.rest()
            self.things.append(t)
        self.leaves, self.hung = Leaves(w), []
        left = getattr(inn, "left", {})
        for i, (kind, a, b, at, axis, ends, slide, what) in enumerate(getattr(inn.solid, "hung", ())):
            own = (pos[a:b] - at[:3, 3]) @ at[:3, :3]
            key = kind, b - a, tuple(np.round(np.ptp(own, axis=0), 3).tolist())
            if key not in self.fits:
                mine = (idx[:, 0] >= a) & (idx[:, 0] < b)
                self.fits[key] = physics.fit(own, idx[mine].astype(np.int64) - a, most=6)
            still[a:b] = False
            t = Hung(self.leaves.add(self.fits[key], at, kind, axis, ends, slide, what), at, a, b)
            if left.get(i):                              # (as you left it)
                t.leaf.set(left[i])
            self.hung.append(t)
        w.fixed(physics.Mesh(pos, idx[still[idx[:, 0]]]))
        for r in inn.rooms:
            if r.kind == "bay" or r.name == "out":       # (a hangar's floor is the station's, not the room's)
                (x, z), (wide, deep) = r.middle, r.size
                w.fixed(physics.Box((wide, 0.5, deep), (x, r.y - 0.25, z)))
        self.low = min((r.y for r in inn.rooms), default=0.0) - 5.0
        self.homes = np.array([t.home for t in self.things], np.float32).reshape(-1, 4, 4)
        self.furniture = []
        self._sign, self._missing = (), []

    def weigh(self, on):
        """Things have weight again; or none, and they drift off from where they stand."""
        w = self.world
        w.gravity = (0.0, -9.81, 0.0) if on else (0.0, 0.0, 0.0)
        for t in self.things:
            r, m = random.Random(t.body.i), t.body.mass
            at = t.body.matrix[:3, 3] + [r.uniform(-0.03, 0.03) for _ in range(3)]
            up = 0.01 if on else r.uniform(0.04, 0.16)
            t.body.knock([m * r.uniform(-0.07, 0.07) * (not on), m * up, m * r.uniform(-0.07, 0.07) * (not on)], at)

    def _home(self):
        """What's in a home of your own stands in the way of things, and its chairs can be lifted."""
        g_ = self.game
        home = g_._home_at()[0]
        things = tuple(map(tuple, home["things"])) if home else ()
        if things != self._sign:
            for b in self.furniture:
                b.remove()
            self.things = [t for t in self.things if t.own is None]
            self.furniture, self._sign, self._missing = [], things, list(enumerate(things))
        hues, later = list(homes.COLOURS.values()), []
        for i, (kind, x, z, turn, hue) in self._missing:
            m = g_.pic.store.models.get(("furniture", kind, hues[hue % len(hues)]))
            if m is None:
                later.append((i, (kind, x, z, turn, hue)))
                continue
            pos, idx = _corners(m.made)
            if not len(idx) or kind in homes.FLAT:
                continue
            at = place((x, 0.0, z), yaw=turn)
            if kind in MOVABLE:
                if kind not in self.fits:
                    self.fits[kind] = physics.fit(pos, idx, most=6)
                b = self.world.free(self.fits[kind], at, MOVABLE[kind])
                b.rest()
                t = b.data = Thing(kind, b, at, own=i)
                self.things.append(t)
            else:
                b = self.world.fixed(physics.Mesh(pos, idx), at)
            self.furniture.append(b)
        self._missing = later

    def close(self):
        if self.world is None:
            return
        for t in self.things:
            if t.moved:
                self._back(t)
            if t.gpu is not None:
                t.gpu.delete()
        self.model.interior.left = {i: t.leaf.share for i, t in enumerate(self.hung) if t.leaf.value}
        for t in self.hung:
            if t.moved:
                self._corners_of(t, _corners(self.model.interior.solid)[0][t.first:t.last])
            if t.gpu is not None:
                t.gpu.delete()
        self.hung, self.leaves = [], None
        self.world.close()
        self.world, self.model, self.things = None, None, []
        self._people, self._struck, self.seen = {}, {}, None

    # ------------------------------------------------------------------ in the room's model, and out of it
    def _corners_of(self, t, values):
        inside = self.model.things.get("inside")
        if inside is not None and t.own is None:
            g.glBindVertexArray(0)
            g.glBindBuffer(g.GL_ARRAY_BUFFER, inside.buffers[0])
            g.glBufferSubData(g.GL_ARRAY_BUFFER, t.first * 12, np.ascontiguousarray(values, np.float32))
            g.glBindBuffer(g.GL_ARRAY_BUFFER, 0)

    def _out(self, t):
        """It's not where it was: the room's model does without it, and so do feet."""
        t.moved = True
        self._corners_of(t, np.zeros((t.last - t.first, 3), np.float32))
        x, z = t.home[0, 3], t.home[2, 3]
        if t.kind in ("chair", "crate") and t.own is None:
            blocks = self.model.interior.blocks
            t.block = next((b for b in blocks if abs((b[0] + b[2]) / 2 - x) < 0.02 and
                            abs((b[1] + b[3]) / 2 - z) < 0.02), None)
            if t.block is not None:
                blocks.remove(t.block)
        if t.kind in ("chair", "stool"):                 # (nor can it be sat on, where it stood)
            for i, s in enumerate(self.deck.spots):
                if s.kind == "sit" and i not in self.deck.taken and math.dist(s.at, (x, z)) < 0.3:
                    self.deck.taken.add(i)
                    t.spot = i

    def _back(self, t):
        t.moved = False
        pos, _ = _corners(self.model.interior.solid)
        self._corners_of(t, pos[t.first:t.last])
        blocks = self.model.interior.blocks
        if t.block is not None and t.block not in blocks:
            blocks.append(t.block)
        t.block = None
        self.deck.taken.discard(getattr(t, "spot", None))

    # ------------------------------------------------------------------ each frame, once you've moved
    def step(self, dt):
        g_ = self.game
        m = self.wanted
        if m is None:
            self.close()
            return
        if m is not self.model or g_.deck is not self.deck:
            seen = self.seen
            self.open(m)
            self.seen = seen
        if g_.state != "play":
            return
        d, w = g_.deck, self.world
        self._home()
        self._folk()
        self._swing(dt)
        w.step(dt, (d.at[0], d.y + (1.2 if g_.seat is not None else 1.66), d.at[1]), self.seen[1])
        self.leaves.after()
        loose = [t for t in self.things if t.own is None]
        if loose:
            off = np.abs(w.matrices([t.body for t in loose]) - self.homes).max((1, 2))
            for i in np.nonzero(off > 2e-3)[0]:
                if not loose[i].moved:
                    self._out(loose[i])
        for t in self.things:
            if t.own is not None and not t.moved and not t.body.asleep:
                self._out(t)
            if t.moved and not t.body.asleep and t.body.p[1] < self.low:
                t.body.put(t.home)                       # (it's gone through a wall: there's another where it was)
        self._hits()

    def _swing(self, dt):
        """Lockers, drawers and levers."""
        self.leaves.step(dt, self.seen[1])
        for t in self.hung:
            if not t.moved and t.leaf.value:             # (the room's model does without it)
                t.moved = True
                self._corners_of(t, np.zeros((t.last - t.first, 3), np.float32))
        for what, x in self.leaves.events:
            shut, p = x.share < 0.5, x.matrix[:3, 3]
            if what == "end":
                self._heard("lever" if x.kind == "lever" else "door_slam", 0.35 if shut else 0.2, 1.4, p)
            elif what == "take" and x.kind != "lever":
                self._heard("lever", 0.2, 1.5, p)

    def _folk(self):
        """Things strike people."""
        d, w, here = self.game.deck, self.world, set()
        for f in d.folk:
            if getattr(f, "down", -1) >= 0 or math.dist(f.at, d.at) > 14.0:
                continue
            here.add(id(f))
            at = physics.matrix((f.at[0], f.y, f.at[1]))
            b = self._people.get(id(f))
            if b is None:
                high = 1.25 if f.clip == "sit" else 1.75
                b = self._people[id(f)] = w.moved(physics.Rod((0, 0.25, 0), (0, high - 0.25, 0), 0.23), at, layer=FOE,
                                                  hits=physics.THINGS)
                b.data = f
            b.go_to(at)
        for k in [k for k in self._people if k not in here]:
            self._people.pop(k).remove()

    def takes(self, hand):
        """Whether a hand of the stage's has something, or something near enough to take."""
        hands = self.world.hands if self.world is not None else None
        side = hands[hand.side] if hands is not None else None
        if side is None:
            return False
        if side.held is not None or side.took is not None or self.leaves.holding(hand.side) is not None:
            return True
        return side.grip.nearest() is not None or self.leaves.near(side.body.p) is not None

    def hand(self, side):
        """Where a hand is to be seen, as from the seat: (matrix, whether it holds something), or None."""
        hands = self.world.hands if self.world is not None else None
        h = hands[side] if hands is not None else None
        return (h.hand.at, h.held is not None) if h is not None and h.hand.here and h.hand.at is not None else None

    # ------------------------------------------------------------------ what comes of it
    def _hits(self):
        now = self.game.t
        for h in self.world.hits:
            if h.speed < 0.8:
                continue
            for who, thing in ((h.a, h.b), (h.b, h.a)):
                if who is None or thing is None or not isinstance(thing.data, Thing) or \
                        self._people.get(id(who.data)) is not who:
                    continue
                if not (thing.held or thing.thrown is not None) or now - self._struck.get((who.i, thing.i), -9) < 0.4:
                    continue
                self._struck[who.i, thing.i] = now
                self._struck_by(who.data, h.harm(who), h)
            if now - self._struck.get("sound", -9.0) > 0.05 and h.push > 0.03:
                self._struck["sound"] = now
                self._sound(h)

    def _struck_by(self, f, harm, h):
        g_, d = self.game, self.game.deck
        if harm <= 0:
            return
        self._heard("blunt_hit", 0.6, 1.0, h.p)
        if g_.mode == "raid":
            if getattr(f, "side", "") == "theirs" and f.down < 0:
                f.wound += harm * HARM
                f.holds = False                          # (they know you're there)
                while f.wound >= storming.LIFE and f.down < 0:
                    f.wound -= storming.LIFE
                    d._hit(f, True)
                d.events.append(("hit", f.id))
        elif g_.t - self._struck.get("said", -9.0) > 3.0 and f.name:
            self._struck["said"] = g_.t
            g_.said(f.name, CROSS[(f.seed + int(g_.t)) % len(CROSS)])

    def _sound(self, h):
        kinds = {b.data.kind for b in (h.a, h.b) if b is not None and isinstance(b.data, Thing)}
        loud = min(0.6, 0.06 + 0.09 * h.speed)
        heavy = min(1.0, h.push / 15.0)
        if kinds & FRAGILE:
            self._heard("piece_tap", loud, 1.5, h.p)
        elif kinds & {"pistol", "rifle", "tool", "tin"}:
            self._heard("weights_clank", loud * 0.8, 1.7 - 0.6 * heavy, h.p)
        elif kinds != {"pillow"}:
            self._heard("footstep_wood", loud, 1.4 - 0.7 * heavy, h.p)

    def _heard(self, name, loud, pitch, p):
        d = self.game.deck
        far = math.hypot(p[0] - d.at[0], p[2] - d.at[1])
        self.game.sound(name, loud / (1.0 + far / 6.0), pitch, at=self.game.aboard(tuple(map(float, p))))
