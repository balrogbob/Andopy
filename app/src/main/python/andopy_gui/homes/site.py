"""A building that's stood in (a procibattle.joinery.Building): solid, drawn, and its doors open. Whatever's changed
about it is so at the next update(), and only that's made again: it can be built while somebody's in it.

    site = Site(building, world)              # world: a physics.World, or None for one that's only looked at
    site.update()                             # each frame (it does nothing if nothing's changed)
    site.step(dt)                             # its doors, on their own; site.touch(eye, way) opens and shuts one
    view.draw(site.rows(back), 0.05, 200.0)   # view: a maker.hifi_view.View; back: the matrix to the picture's axes
    site.lamps(eye)                           # what glows in it, for view.lamps()

What the building says is loose (its props) lies there as a body of its own that can be taken, pushed and thrown, after
site.let(True); after let(False) each is back where it was put, and stays there.

base: where it stands (a 4x4 matrix, from the building's axes to the world's).
"""
import math

import numpy as np

from procibattle import hullparts

from andopy_gui import physics
from andopy_gui.leaves import Leaves

SOME = 16                                                # things that are drawn in one go
PIECES, DENSE, HEAVY, DEEP = 12, 400.0, 30.0, -6.0       # of a loose body; kg a cubic metre, kg; m
SWING = 1.5                                              # how fast a door opens that nobody has hold of, in a second
HAUL = 2.4                                               # a hangar's door goes up so fast: metres a second
LIFT, WAITS, BY = 1.7, 0.7, 1.3                          # a lift: metres a second; who WAITS that near has it come


def _key(b, t):
    """What a thing is, whichever number its step has: the same as long as nothing about it changes."""
    return ("kit", b.steps[t.step]) if t.mesh is not None else (id(t.shape), t.hinge)


def glowing(b, things, base):
    """What glows of a building's things: [(where, colour, how far it reaches)]."""
    looks, out, hulls = list(b.colours.values()), [], {}
    for t in things:
        c = looks[b.steps[t.step].colour] if t.mesh is None else ("", )
        if t.mesh is None and b.steps[t.step].name in hullparts.NAMES and t.hinge is None:
            if any(f.look == hullparts.LIGHT for f in t.shape.faces):
                hulls.setdefault(t.step, []).append(t.box)
        elif len(c) > 2 and c[2] > 0 and b.steps[t.step].name not in ("wall", "floor", "roof"):
            lo, hi = (np.array(v) for v in t.box)
            much = min(3.0, 0.6 + 1.2 * float(np.linalg.norm(hi - lo))) * min(2.0, c[2] / 2.5)
            up = max(0.0, float(lo[1]) - 2.0)            # (one that's high up is there to light the ground)
            out.append(((base @ (*((lo + hi) / 2), 1.0))[:3], np.array(c[1]) * much * (2.4 + 1.2 * up),
                        7.0 + 5.0 * much + up))
    for k, boxes in hulls.items():                       # (a room's, or a corridor's: one lamp for every few metres)
        s = b.steps[k]
        x, y, z = s["size"]
        rows = np.array(boxes).mean(1)
        a = int(np.argmax(np.ptp(rows, axis=0)))
        rows = rows[np.argsort(rows[:, a])]
        long, white = max(x, z) if s.name not in ("shaft", "lift") else y, np.array(hullparts.LOOKS[hullparts.LIGHT][1])
        for some in np.array_split(rows, min(len(rows), max(1, round(long / 6.0)))):
            p = some.mean(0) - (0.0, 0.35, 0.0)
            wide = min(long, 7.0)
            out.append(((base @ (*p, 1.0))[:3], white * (1.5 + 0.9 * wide), 5.0 + 1.4 * wide))
    return out


class _Lot:
    """Some things that are drawn together."""

    def __init__(self):
        self.keys, self.gpu, self.stale = [], None, True

    def delete(self):
        if self.gpu is not None:
            self.gpu.delete()
            self.gpu = None


class Door:
    """A leaf of one. want: how far it's to be open (0 to 1), or None if it's left as it is."""

    def __init__(self, leaf, gpu, step):
        self.leaf, self.gpu, self.step, self.want = leaf, gpu, step, None
        self.high = 0.0
        self.kind, self.group, self.waits = "turn", 0, 0.0       # (see joinery.Thing; how long somebody's been by it)
        self.away = np.eye(4)

    share = property(lambda self: self.leaf.share)


class Loose:
    """A thing that isn't fixed: keys (which Things it's of), body, gpu, home (where it was put)."""

    def __init__(self, keys, middle):
        self.keys, self.middle, self.body, self.gpu, self.home = keys, middle, None, None, None
        self.away = np.eye(4)
        self.away[:3, 3] = -middle

    def drop(self):
        if self.body is not None:
            self.body.remove()
            self.body = None

    def delete(self):
        self.drop()
        if self.gpu is not None:
            self.gpu.delete()
            self.gpu = None


class Site:
    """See the module's doc."""

    def __init__(self, building, world=None, sound=lambda name, volume=0.5, pitch=1.0, at=None: None, base=None,
                 leaves=None):
        """leaves: the world's Leaves, if other sites have theirs in it too."""
        self.b, self.world, self.sound = building, world, sound
        self.base = np.eye(4) if base is None else np.array(base, float)
        self.shared = leaves is not None
        self.leaves = leaves or (Leaves(world) if world is not None else None)
        self.things, self.bodies, self.lots, self.doors, self.of = {}, {}, [], {}, {}
        self.loose, self.free, self._props = {}, False, None               # {label: Loose}
        self._steps = self._colours = self._lamps = None
        self.changed = False                             # whether the last update() found anything new

    def begin(self, building):
        """Another one stands there now."""
        self.clear()
        self.b = building

    def clear(self):
        for body in self.bodies.values():
            body.remove()
        for d in self.doors.values():
            self._off(d)
        for lot in [*self.lots, *self.loose.values()]:
            lot.delete()
        self.things, self.bodies, self.lots, self.doors, self.of, self.loose = {}, {}, [], {}, {}, {}
        self._steps = self._colours = None

    def _off(self, d):
        if d.leaf.body is not None:
            d.leaf.body.remove()
        if self.leaves is not None and d.leaf in self.leaves.all:
            self.leaves.all.remove(d.leaf)
            self.leaves._where = None
        if d.gpu is not None:
            d.gpu.delete()

    # ------------------------------------------------------------------ as it is now
    def update(self, draw=True):
        """What's new is there, and what's gone isn't. draw: False with nothing to draw on."""
        colours = tuple(self.b.colours.values())
        if self._steps is not self.b.steps or self._colours != colours or self._props != self.b.props:
            if self._props is not None and self._props != self.b.props:
                self.clear()
            self._props = set(self.b.props)
            if self._colours is not None and self._colours != colours:
                for lot in self.lots:
                    lot.stale = True
                for d in [*self.doors.values(), *self.loose.values()]:
                    if d.gpu is not None:
                        d.gpu.delete()
                        d.gpu = None
            self._steps, self._colours, self._lamps, self.changed = self.b.steps, colours, None, True
            self._again()
        else:
            self.changed = False
        if draw:
            self._paint()

    def _again(self):
        now, loose = {}, {}
        for t in self.b.things():
            k = _key(self.b, t)
            while k in now:                              # (two just alike, in one place)
                k = (*k, 0)
            now[k] = t
            if t.label in self.b.props and t.hinge is None:
                loose.setdefault(t.label, []).append(k)
        self._lay(loose, now)
        some = {k for keys in loose.values() for k in keys}
        for k in [k for k in self.things if k not in now]:
            if k in self.bodies:
                self.bodies.pop(k).remove()
            if k in self.doors:
                self._off(self.doors.pop(k))
            elif k in self.of:
                lot = self.of.pop(k)
                lot.keys.remove(k)
                lot.stale = True
        shares = {}                                      # (a door that's been painted is as far open as it was)
        for k, d in list(self.doors.items()):
            shares[d.step, tuple(np.round(d.leaf.base[:3, 3], 3))] = d.share
        for k, t in now.items():
            if k in self.things:
                if k in self.doors:
                    self.doors[k].step = t.step
                continue
            if t.hinge is not None:
                self.doors[k] = self._hang(t)
                continue
            if k in some:
                continue
            if self.world is not None:
                body = self._solid(t)
                if body is not None:
                    self.bodies[k] = body
            lot = next((q for q in self.lots if len(q.keys) < SOME), None)
            if lot is None:
                lot = _Lot()
                self.lots.append(lot)
            lot.keys.append(k)
            lot.stale, self.of[k] = True, lot
        self.things = now

    # ------------------------------------------------------------------ what's loose
    def _lay(self, loose, now):
        """Loose things that are new, or are of something else now."""
        for name in [n for n, q in self.loose.items() if loose.get(n) != q.keys]:
            self.loose.pop(name).delete()
        for name, keys in loose.items():
            if name not in self.loose:
                rows = [now[k] for k in keys]
                lo, hi = np.min([t.box[0] for t in rows], 0), np.max([t.box[1] for t in rows], 0)
                q = self.loose[name] = Loose(keys, (lo + hi) / 2)
                self._embody(name, q, rows)

    def _embody(self, name, q, rows):
        q.drop()
        if self.world is None:
            return
        m = np.eye(4)
        m[:3, 3] = q.middle
        q.home = self.base @ m
        some = [p for t in rows if t.mesh is None for p in t.shape.pieces]
        if len(some) == 0 or len(some) > PIECES or any(t.mesh is not None for t in rows):
            a = self.b.solid(rows).arrays()
            shapes = physics.fit(a["pos"] - q.middle, a["idx"], PIECES)
        else:
            shapes = [physics.Solid(np.array(p.points) - q.middle) for p in some]
        big = sum(float(np.prod(np.ptp(np.array(p.points), axis=0))) for p in some) or \
            0.2 * float(np.prod(np.ptp([c for t in rows for c in t.box], axis=0)))
        try:
            if self.free:
                q.body = self.world.free(shapes, q.home, mass=max(0.15, min(HEAVY, big * DENSE)), friction=0.6)
                q.body.data = name
                q.body.rest()
            else:
                q.body = self.world.fixed(shapes, q.home, friction=0.7)
        except (ValueError, RuntimeError):
            pass

    def settle(self, world=None, base=None, leaves=None):
        """It's in another world from now on, or in none, and stands there somewhere else. What's been drawn stays."""
        for body in self.bodies.values():
            body.remove()
        self.bodies, old = {}, self.doors
        for d in old.values():
            gpu, d.gpu = d.gpu, None
            self._off(d)
            d.gpu = gpu
        for q in self.loose.values():
            q.drop()
        self.world, self.base, self._lamps = world, np.eye(4) if base is None else np.array(base, float), None
        self.shared, self.leaves = leaves is not None, leaves or (Leaves(world) if world is not None else None)
        self.doors = {}
        for k, was in old.items():
            d = self.doors[k] = self._hang(self.things[k])
            d.gpu, d.step = was.gpu, was.step
            d.leaf.set(was.share)
        if world is not None:
            for k in self.of:
                body = self._solid(self.things[k])
                if body is not None:
                    self.bodies[k] = body
        for name, q in self.loose.items():
            self._embody(name, q, [self.things[k] for k in q.keys])

    def let(self, free):
        """Whether what's loose can be taken; if it can't, it's all where it was put."""
        if free != self.free:
            self.free = free
            for name, q in self.loose.items():
                self._embody(name, q, [self.things[k] for k in q.keys])

    stirring = property(lambda self: self.free and any(q.body is not None and not q.body.asleep
                                                       for q in self.loose.values()),
                        doc="Whether anything loose is on the move.")

    def _solid(self, t):
        if t.mesh is not None:
            p, _, a = t.mesh
            shapes = physics.fit(p, a["idx"])
        else:
            shapes = [physics.Solid(np.array(p.points)) for p in t.shape.pieces]
        body = None
        try:
            body = self.world.fixed(shapes, self.base, friction=0.7)
        except (ValueError, RuntimeError):               # (a sliver of something: nobody will bump into it)
            pass
        return body

    def _hang(self, t):
        place, way, far, *more = t.hinge
        kind, group = more or ("turn", 0)
        slide = kind in ("slide", "lift")
        base = np.eye(4)
        base[:3, 3] = place
        base = self.base @ base
        shapes = [physics.Solid(np.array(p.points) - place) for p in t.shape.pieces]
        a = far if slide else math.radians(far)
        name = {"slide": "drawer", "lid": "lid"}.get(kind, "door")
        if self.leaves is not None:
            leaf = self.leaves.add(shapes, base, name, way, (0.0, a), slide)
        else:
            from andopy_gui.leaves import Leaf
            leaf = Leaf(None, shapes, base, name, way, (0.0, a), slide)
        d = Door(leaf, None, t.step)
        d.kind, d.group, leaf.locked = kind, group, kind == "lift"
        if self.b.steps[t.step].name == "hangar":        # (no hand lifts that)
            d.high, leaf.locked = self.b.steps[t.step]["size"][1], True
        d.away[:3, 3] = [-v for v in place]
        return d

    def _paint(self):
        from andopy_gui.maker import hifi_view
        for lot in self.lots:
            if lot.stale:
                lot.delete()
                lot.stale = False
                if lot.keys:
                    a = self.b.solid([self.things[k] for k in lot.keys]).arrays()
                    lot.gpu = hifi_view.Thing(a) if len(a["idx"]) else None
        self.lots = [q for q in self.lots if q.keys]
        for k, d in self.doors.items():
            if d.gpu is None:
                d.gpu = hifi_view.Thing(self.b.solid([self.things[k]]).arrays())
        for q in self.loose.values():
            if q.gpu is None:
                q.gpu = hifi_view.Thing(self.b.solid([self.things[k] for k in q.keys]).arrays())

    @property
    def painted(self):
        """Whether all of it can be drawn."""
        return self._steps is self.b.steps and not any(q.stale for q in self.lots) and \
            all(d.gpu is not None for d in [*self.doors.values(), *self.loose.values()])

    def rows(self, back=np.eye(4)):
        """[(Thing, matrix)] of it all."""
        m = back @ self.base
        return [(q.gpu, m) for q in self.lots if q.gpu is not None] + \
            [(d.gpu, back @ d.leaf.matrix @ d.away) for d in self.doors.values() if d.gpu is not None] + \
            [(q.gpu, back @ (q.body.matrix @ q.away if q.body is not None else self.base))
             for q in self.loose.values() if q.gpu is not None]

    def lamps(self, eye):
        """[(place from the eye, colour, reach)] of what glows."""
        if self._lamps is None:
            self._lamps = glowing(self.b, self.things.values(), self.base)
        return [(tuple(p - eye), tuple(c), r) for p, c, r in self._lamps]

    # ------------------------------------------------------------------ doors
    def door(self, eye, way, far=2.4):
        """The one that's before you, or None."""
        best = None
        for d in self.doors.values():
            leaf = d.leaf                                # (what's slid out of the way is where it'd be if it were shut)
            m = np.linalg.inv(leaf.matrix if d.kind != "slide" else leaf.base)
            p, v = m[:3, :3] @ eye + m[:3, 3], m[:3, :3] @ way
            with np.errstate(divide="ignore", invalid="ignore"):
                a, b = (leaf.lo - 0.05 - p) / v, (leaf.hi + 0.05 - p) / v
            lo, hi = np.nanmax(np.minimum(a, b)), np.nanmin(np.maximum(a, b))
            if hi >= max(lo, 0.0) and lo < far and (best is None or lo < best[0]):
                best = lo, d
        if best is not None:
            return best[1]
        back = np.linalg.inv(self.base)                  # (or what opens a hangar's, that's gone up out of reach)
        hit = self.b.ray(back[:3, :3] @ eye + back[:3, 3], back[:3, :3] @ way, far)
        if hit is not None and self.b.steps[hit[3]].name == "hangar":
            return next((d for d in self.doors.values() if d.step == hit[3]), None)
        return None

    def touch(self, d):
        """Opens a door (its other half too), or shuts it."""
        if d.kind == "lift":
            return self.send(d)
        to = 0.0 if (d.share if d.want is None else d.want) > 0.5 else 1.0
        for q in self.doors.values():
            if q.step == d.step:
                if q.group == d.group:
                    q.want = to
                elif to:                                 # (an airlock's other hatch has to be shut first)
                    q.want = 0.0
        if d.kind == "slide":
            self.sound("lever", 0.35, 1.5, d.leaf.base[:3, 3])
        else:
            self.sound("footstep_wood", 0.35, 0.7, d.leaf.base[:3, 3])

    def floors(self, d):
        """How far up a lift each of its floors is, 0 to 1."""
        some = hullparts.stops(self.b.steps[d.step])
        return [v / max(some[-1], 1e-6) for v in some]

    def send(self, d, to=None):
        """A lift to one of its floors (by number), or to the next: up, and from the top all the way down."""
        some = self.floors(d)
        now = min(range(len(some)), key=lambda k: abs(some[k] - (d.share if d.want is None else d.want)))
        to = (now + 1) % len(some) if to is None else to
        if abs(some[to] - d.share) > 1e-3:
            d.want = some[to]
            self.sound("lever", 0.3, 0.8, d.leaf.matrix[:3, 3])

    def _comes(self, d, dt, who):
        """A lift comes to somebody who waits by it: who: the feet of all that are there."""
        s = self.b.steps[d.step]
        back, size, some = np.linalg.inv(self.base @ s.matrix), np.array(s["size"]), hullparts.stops(s)
        by = None
        for p in who:
            q = (back @ (*p, 1.0))[:3]
            if (np.abs(q[[0, 2]]) < size[[0, 2]] / 2).all() and -0.5 < q[1] < size[1]:
                d.waits = 0.0                            # (there's somebody in it)
                return
            k = min(range(len(some)), key=lambda k: abs(some[k] + hullparts.FLOOR - q[1]))
            if (np.abs(q[[0, 2]]) < size[[0, 2]] / 2 + BY).all() and abs(some[k] + hullparts.FLOOR - q[1]) < 0.6:
                by = k
        d.waits = d.waits + dt if by is not None and d.want is None else 0.0
        if d.waits > WAITS and abs(some[by] / max(some[-1], 1e-6) - d.share) > 1e-3:
            d.waits = 0.0
            self.send(d, by)

    def step(self, dt, who=()):
        """Before the world's own step(). who: where the feet are of everybody there, for lifts."""
        if self.leaves is not None and not self.shared:
            self.leaves.step(dt)
        if self.leaves is not None:
            for what, leaf in self.leaves.events:
                if what == "locked":                     # (a hand on a lift's panel)
                    for d in self.doors.values():
                        if d.leaf is leaf and d.want is None and (d.kind == "lift" or d.high):
                            (self.send if d.kind == "lift" else self.touch)(d)
                            break
                elif what == "end" and leaf.share < 0.01 and leaf.kind == "door" and \
                        any(d.leaf is leaf for d in self.doors.values()):
                    self.sound("footstep_wood", 0.4, 0.6, leaf.base[:3, 3])
        for q in self.loose.values() if self.free else ():
            if q.body is not None and q.body.p[1] < self.base[1, 3] + DEEP:     # (it's fallen out of the world)
                q.body.put(q.home)
        for d in self.doors.values():
            if any(h is not None for h in d.leaf.hold):
                d.want = None
            if d.want is not None:
                if d.want > 0 and d.kind == "slide" and any(q.step == d.step and q.group != d.group and q.share > 0.01
                                                            for q in self.doors.values()):
                    continue
                by, most = d.want - d.share, SWING * dt
                if d.high:                               # (a hangar's: all of its parts get there together)
                    most = HAUL * dt / d.high
                elif d.kind == "lift":
                    most = LIFT * dt / max(d.leaf.high, 0.01)
                d.leaf.set(d.share + max(-most, min(most, by)))
                if abs(by) <= most:
                    d.want = None
            elif d.kind == "lift":
                self._comes(d, dt, who)
            elif d.kind == "slide" and d.share > 0.01:   # (and by hand neither of them opens while the other is)
                for q in self.doors.values():
                    if q.step == d.step and q.group != d.group:
                        q.leaf.locked = True
            elif d.kind == "slide":
                for q in self.doors.values():
                    if q.step == d.step and q.group != d.group:
                        q.leaf.locked = any(r.step == d.step and r.group == d.group and r.share > 0.01
                                            for r in self.doors.values())
