"""Doors, cupboards, lids, drawers and levers that are moved by the player's own hands, in a headset: take hold with the
grip and they come along, push them with an open hand, give them a shove and they swing on by themselves. They're for a
physics.World, whose loose things they shove and carry.

    from andopy_gui.leaves import Leaves

    leaves = Leaves(world)                               # one for a physics.World
    door = leaves.add(boxes, base, "door", (0, 1, 0), (0.0, 1.6))  # its shapes, and a 4x4 matrix: where it is, shut;
                                                         # the axis it turns on (its own), its ends in radians
    drawer = leaves.add(boxes, base, "drawer", (0, 0, 1), (0.0, 0.4), slide=True)          # metres
    ...
    leaves.step(dt)                                      # each frame, before world.step()
    world.step(dt, eye)
    leaves.after()                                       # and after it: a hand that has hold of one is drawn on it
    draw(door_model, door.matrix)

    door.share                                           # 0 (shut) to 1; .value: in radians or metres
    door.set(share)                                      # moves it, as a game's own way of opening does
    door.locked = True                                   # it won't move by hand
    door.by_hand                                         # a hand has moved it, since set() last did
    leaves.events                                        # this frame's: ("take" | "let" | "end" | "locked", leaf)
"""
import math

import numpy as np

from andopy_gui import physics

__all__ = ["Leaf", "Leaves"]

REACH = 0.075                                            # how near a hand has to be to take hold, metres
PALM, TIP = 0.045, 0.014                                 # how thick a hand is that pushes, and the end of its finger
SLIPS = 0.40                                             # so far off, a hand has lost hold
DRAG = {"door": 2.2, "lid": 5.0, "drawer": 1.2, "lever": 30.0}     # how soon it stops by itself, a second for each


class Leaf:
    """One of them: see the module doc."""

    def __init__(self, world, shapes, base, kind="door", axis=(0, 1, 0), ends=(0.0, 1.5), slide=False, data=None):
        self.base, self.kind, self.slide, self.data = np.array(base, float), kind, slide, data
        self.axis = np.asarray(axis, float) / np.linalg.norm(axis)
        self.ends, self.value, self.speed = (float(ends[0]), float(ends[1])), 0.0, 0.0
        self.locked, self.by_hand, self.hold = False, False, [None, None]
        points = np.concatenate([_points(s) for s in shapes])
        self.lo, self.hi = points.min(0), points.max(0)
        size = self.hi - self.lo
        if slide:
            self.across = int(np.argmax(np.abs(self.axis)))
        else:                                            # which way it's flat, as a hand pushes it
            self.across = int(np.argmin(size + 1e3 * (np.abs(self.axis) > 0.7)))
        self.wide = float(np.linalg.norm(np.maximum(np.abs(self.lo), np.abs(self.hi))))
        self.wide += abs(self.ends[1]) if slide else 0.0         # (how far any of it can be from there)
        self._was = {}
        self.body = world.moved(shapes, self.matrix) if world is not None else None

    def at(self, value):
        m = np.eye(4)
        if self.slide:
            m[:3, 3] = self.axis * value
        else:
            m[:3, :3] = _about(self.axis, value)
        return self.base @ m

    @property
    def matrix(self):
        return self.at(self.value)

    @property
    def low(self):
        return min(self.ends)

    @property
    def high(self):
        return max(self.ends)

    @property
    def share(self):
        return (self.value - self.ends[0]) / (self.ends[1] - self.ends[0])

    def set(self, share):
        value = self.ends[0] + share * (self.ends[1] - self.ends[0])
        if abs(value - self.value) > 1e-6:
            self.value, self.speed, self.by_hand = value, 0.0, False
            self._go()

    def _go(self):
        if self.body is not None:
            self.body.go_to(self.matrix)

    def own(self, p):
        """A place in the world, as in the leaf's own axes now."""
        m = self.matrix
        return m[:3, :3].T @ (np.asarray(p, float) - m[:3, 3])

    def far(self, p):
        """How far a place is from it."""
        q = self.own(p)
        return float(np.linalg.norm(q - np.clip(q, self.lo, self.hi)))

    def _follow(self, spot, p):
        """The value that has a spot of its own nearest to a place in the world."""
        q = self.base[:3, :3].T @ (np.asarray(p, float) - self.base[:3, 3])
        if self.slide:
            return float(self.axis @ (q - spot))
        u, v = (w - self.axis * (self.axis @ w) for w in (np.asarray(spot, float), q))
        if np.linalg.norm(u) < 0.02 or np.linalg.norm(v) < 0.02:
            return self.value
        a = math.atan2(float(self.axis @ np.cross(u, v)), float(u @ v))
        return self.value + (a - self.value + math.pi) % (2 * math.pi) - math.pi

    def _pushed(self, key, p, r):
        """What a hand r thick at p makes of it: the value it has to have to be out of the hand's way."""
        n, q = self.across, self.own(p)
        mid, half = (self.lo[n] + self.hi[n]) / 2, (self.hi[n] - self.lo[n]) / 2 + r
        d = q[n] - mid
        others = [i for i in range(3) if i != n]
        over = all(self.lo[i] - 0.02 < q[i] < self.hi[i] + 0.02 for i in others)
        side = self._was.get(key)
        if not over or side is None or abs(d) > half + 0.25:
            self._was[key] = (1 if d > 0 else -1) if abs(d) >= half else None
            return None
        if d * side >= half:
            return None
        value = self.value                               # (it goes through to the far side of a thin door in a frame)
        for _ in range(3):
            m = self.at(value)
            e = (m[:3, :3].T @ (p - m[:3, 3]))[n] - mid - side * half
            k = self.at(value + 1e-3)
            slope = ((k[:3, :3].T @ (p - k[:3, 3]))[n] - mid - side * half - e) / 1e-3
            if abs(slope) < 0.08:                        # (at its hinges: it won't)
                return None
            value -= max(-0.4, min(0.4, e / slope))
        return value


class Leaves:
    """See the module doc."""

    def __init__(self, world):
        self.world, self.all, self.events, self._where = world, [], [], None
        world.leaves = self                              # (a hand by one of them isn't climbing: andopy_gui.afoot)

    _pushes = None                                       # what each hand may be pushing

    def add(self, shapes, base, kind="door", axis=(0, 1, 0), ends=(0.0, 1.5), slide=False, data=None):
        leaf = Leaf(self.world, shapes, base, kind, axis, ends, slide, data)
        self.all.append(leaf)
        self._where = None
        return leaf

    def _about(self, p, far):
        """Those that may be as near to a place as that."""
        if self._where is None or len(self._where[0]) != len(self.all):
            self._where = (np.array([x.base[:3, 3] for x in self.all]).reshape(-1, 3),
                           np.array([x.wide for x in self.all]))
        at, wide = self._where
        d = at - p
        return [self.all[i] for i in np.nonzero(np.einsum("ij,ij->i", d, d) < (wide + far)**2)[0]]

    def near(self, p, most=REACH):
        """The leaf a hand at p would take, or None."""
        best = min(((x.far(p), x) for x in self._about(p, most)), key=lambda b: b[0], default=None)
        return best[1] if best is not None and best[0] < most else None

    def spots(self, p, way, far):
        """Those a hand at p that points some way could take from there: [(Leaf, the place, how big)]."""
        out = []
        for x in self._about(np.asarray(p, float), far):
            if not x.locked:
                m, near = x.matrix, x.own(p + way * x.far(p))
                q = np.clip(near, x.lo, x.hi)
                if not x.slide:                          # (well away from what it turns on)
                    n = [i for i in range(3) if i != x.across and abs(x.axis[i]) < 0.7]
                    for i in n:
                        q[i] = (x.lo if abs(x.lo[i]) > abs(x.hi[i]) else x.hi)[i] * 0.85
                out.append((x, m[:3, :3] @ q + m[:3, 3], min(0.4, float((x.hi - x.lo).max()) / 2)))
        return out

    def holding(self, side):
        """What a hand (0 or 1) has hold of, or None."""
        return next((x for x in self.all if x.hold[side] is not None), None)

    def step(self, dt, frame=None):
        """frame: as World.step() has it."""
        if self._pushes is None:
            self._pushes = [[], []]
        self.events = []
        hands = self.world.hands
        if hands is None or dt <= 0:
            for x in self.all:
                x.hold = [None, None]
            return
        origin = hands.stage.world.origin
        if frame is not None:
            origin = np.linalg.inv(np.asarray(frame, float)) @ origin
        wants = {}
        for i, side in enumerate(hands.sides):
            h = side.hand
            if not h.here:
                self._let(i)
                continue
            m = origin @ h.grip.matrix
            p = m[:3, 3]
            got = self.holding(i)
            if got is not None:
                p = side.reaches(p)
            if got is None and "grip" in h.pressed and not h.busy and side.held is None:
                got = self.near(p)
                if got is not None and got.far(p) > 0.02 and side.grip.nearest() is not None:
                    got = None                           # (what lies in the drawer, before the drawer)
                if got is None and side.far is not None and isinstance(side.far[0], Leaf):
                    got, side.rig, p = side.far[0], (p.copy(), side.far[1]), side.far[1]
                if got is not None and got.locked:
                    self.events.append(("locked", got))
                    h.buzz(0.5, 0.04)
                    got = None
                elif got is not None:
                    got.hold[i] = np.clip(got.own(p), got.lo, got.hi), np.linalg.inv(got.matrix) @ m
                    self.events.append(("take", got))
                    h.buzz(0.35, 0.02)
            elif got is not None and "grip" not in h.held:
                self._let(i)
                got = None
            if got is not None:
                spot = got.hold[i][0]
                w = got.matrix
                slips = SLIPS * (1 if side.rig is None else 3)
                if np.linalg.norm(w[:3, :3] @ spot + w[:3, 3] - p) > slips or got.locked:
                    self._let(i)
                    continue
                h.busy = h.keeps = True
                h.shape = "hold"
                side._free = 0.0                         # (it isn't in its own way)
                wants.setdefault(got, []).append(got._follow(spot, p))
            elif side.held is None and not h.busy:
                tip = origin @ h.grip.matrix @ np.array([0.0, 0.012, -0.10, 1.0])
                near = self._about(p, 0.4)
                for x in self._pushes[i]:
                    if x not in near:                    # (it's gone: it comes from wherever it comes next)
                        x._was.pop((i, 0), None)
                        x._was.pop((i, 1), None)
                self._pushes[i] = near
                for x in near:
                    if x.locked or any(v is not None for v in x.hold):
                        continue
                    for key, q, r in (((i, 0), p, PALM), ((i, 1), tip[:3], TIP)):
                        value = x._pushed(key, q, r)
                        if value is not None:
                            wants.setdefault(x, []).append(value)
        for x in self.all:
            was = x.value
            if x in wants:
                value = sum(wants[x]) / len(wants[x])
                x.by_hand = True
                x.value = min(x.high, max(x.low, value))
                x.speed += ((x.value - was) / dt - x.speed) * min(1.0, 18.0 * dt)
                x.speed = max(-6.0, min(6.0, x.speed))
            elif abs(x.speed) > 0.02:                    # it swings on
                x.value = min(x.high, max(x.low, x.value + x.speed * dt))
                x.speed *= math.exp(-DRAG.get(x.kind, 2.0) * dt)
                if x.value in (x.low, x.high):
                    x.speed *= -0.15 if x.kind == "door" else 0.0
            else:
                x.speed = 0.0
            if x.value != was:
                x._go()
                if x.value in (x.low, x.high):
                    self.events.append(("end", x))
                    for i, side in enumerate(hands.sides):
                        if x.hold[i] is not None:
                            side.hand.buzz(0.4, 0.02)

    def _let(self, i):
        if self.world.hands is not None and self.holding(i) is not None:
            self.world.hands.sides[i].rig = None
        for x in self.all:
            if x.hold[i] is not None:
                x.hold[i] = None
                self.events.append(("let", x))

    def after(self):
        """Hands that have hold are drawn where they have it."""
        hands = self.world.hands
        if hands is None:
            return
        for i, side in enumerate(hands.sides):
            x = self.holding(i)
            if x is not None and side.hand.here:
                m = x.matrix @ x.hold[i][1]
                side.body.put(m)
                side.hand.at = np.linalg.inv(side._origin) @ m


def _points(shape):
    """Corners round a physics shape."""
    if isinstance(shape, physics.Box):
        h = np.asarray(shape.size, float) / 2
        p = np.array([h * (x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)])
        at = np.zeros(3) if shape.at is None else np.asarray(shape.at, float)
        return p + at if at.shape == (3,) else p @ at[:3, :3].T + at[:3, 3]
    return np.asarray(shape.points, float).reshape(-1, 3)


def _about(axis, a):
    x, y, z = axis
    c, s, t = math.cos(a), math.sin(a), 1 - math.cos(a)
    return np.array([[t * x * x + c, t * x * y - s * z, t * x * z + s * y],
                     [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
                     [t * x * z - s * y, t * y * z + s * x, t * z * z + c]])
