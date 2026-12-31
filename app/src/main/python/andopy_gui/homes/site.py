"""A building that's stood in (a procibattle.joinery.Building): solid, drawn, and its doors open. Whatever's changed about
it is so at the next update(), and only that's made again: it can be built while somebody's in it.

    site = Site(building, world)              # world: a physics.World, or None for one that's only looked at
    site.update()                             # each frame (it does nothing if nothing's changed)
    site.step(dt)                             # its doors, on their own; site.touch(eye, way) opens and shuts one
    view.draw(site.rows(back), 0.05, 200.0)   # view: a maker.hifi_view.View; back: the matrix to the picture's axes
    site.lamps(eye)                           # what glows in it, for view.lamps()

base: where it stands (a 4x4 matrix, from the building's axes to the world's).
"""
import math

import numpy as np

from andopy_gui import physics
from andopy_gui.leaves import Leaves

SOME = 16                                                # things that are drawn in one go
SWING = 1.5                                              # how fast a door opens that nobody has hold of, in a second


def _key(b, t):
    """What a thing is, whichever number its step has: the same as long as nothing about it changes."""
    return ("kit", b.steps[t.step]) if t.mesh is not None else (id(t.shape), t.hinge)


def glowing(b, things, base):
    """What glows of a building's things: [(where, colour, how far it reaches)]."""
    looks, out = list(b.colours.values()), []
    for t in things:
        c = looks[b.steps[t.step].colour] if t.mesh is None else ("", )
        if len(c) > 2 and c[2] > 0 and b.steps[t.step].name not in ("wall", "floor", "roof"):
            lo, hi = (np.array(v) for v in t.box)
            much = min(3.0, 0.6 + 1.2 * float(np.linalg.norm(hi - lo))) * min(2.0, c[2] / 2.5)
            up = max(0.0, float(lo[1]) - 2.0)            # (one that's high up is there to light the ground)
            out.append(((base @ (*((lo + hi) / 2), 1.0))[:3], np.array(c[1]) * much * (2.4 + 1.2 * up),
                        7.0 + 5.0 * much + up))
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
        self.away = np.eye(4)

    share = property(lambda self: self.leaf.share)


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
        for lot in self.lots:
            lot.delete()
        self.things, self.bodies, self.lots, self.doors, self.of = {}, {}, [], {}, {}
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
        if self._steps is not self.b.steps or self._colours != colours:
            if self._colours is not None and self._colours != colours:
                for lot in self.lots:
                    lot.stale = True
                for d in self.doors.values():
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
        now = {}
        for t in self.b.things():
            k = _key(self.b, t)
            while k in now:                              # (two just alike, in one place)
                k = (*k, 0)
            now[k] = t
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
        place, way, far = t.hinge
        base = np.eye(4)
        base[:3, 3] = place
        base = self.base @ base
        shapes = [physics.Solid(np.array(p.points) - place) for p in t.shape.pieces]
        a = math.radians(far)
        if self.leaves is not None:
            leaf = self.leaves.add(shapes, base, "door", way, (0.0, a))
        else:
            from andopy_gui.leaves import Leaf
            leaf = Leaf(None, shapes, base, "door", way, (0.0, a))
        d = Door(leaf, None, t.step)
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

    @property
    def painted(self):
        """Whether all of it can be drawn."""
        return self._steps is self.b.steps and not any(q.stale for q in self.lots) and \
            all(d.gpu is not None for d in self.doors.values())

    def rows(self, back=np.eye(4)):
        """[(Thing, matrix)] of it all."""
        m = back @ self.base
        return [(q.gpu, m) for q in self.lots if q.gpu is not None] + \
            [(d.gpu, back @ d.leaf.matrix @ d.away) for d in self.doors.values() if d.gpu is not None]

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
            leaf = d.leaf
            m = np.linalg.inv(leaf.matrix)
            p, v = m[:3, :3] @ eye + m[:3, 3], m[:3, :3] @ way
            with np.errstate(divide="ignore", invalid="ignore"):
                a, b = (leaf.lo - 0.05 - p) / v, (leaf.hi + 0.05 - p) / v
            lo, hi = np.nanmax(np.minimum(a, b)), np.nanmin(np.maximum(a, b))
            if hi >= max(lo, 0.0) and lo < far and (best is None or lo < best[0]):
                best = lo, d
        return best[1] if best is not None else None

    def touch(self, d):
        """Opens a door (its other half too), or shuts it."""
        to = 0.0 if (d.share if d.want is None else d.want) > 0.5 else 1.0
        for q in self.doors.values():
            if q.step == d.step:
                q.want = to
        self.sound("footstep_wood", 0.35, 0.7, d.leaf.base[:3, 3])

    def step(self, dt):
        """Before the world's own step()."""
        if self.leaves is not None and not self.shared:
            self.leaves.step(dt)
        if self.leaves is not None:
            for what, leaf in self.leaves.events:
                if what == "end" and leaf.share < 0.01 and any(d.leaf is leaf for d in self.doors.values()):
                    self.sound("footstep_wood", 0.4, 0.6, leaf.base[:3, 3])
        for d in self.doors.values():
            if any(h is not None for h in d.leaf.hold):
                d.want = None
            if d.want is not None:
                by = d.want - d.share
                d.leaf.set(d.share + max(-SWING * dt, min(SWING * dt, by)))
                if abs(by) <= SWING * dt:
                    d.want = None
