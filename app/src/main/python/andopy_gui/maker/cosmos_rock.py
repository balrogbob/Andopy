"""The asteroids of a space game, near to: drawn and held on to as they are (procibattle.rockwork), and cut by hand.

    game.stones.step(dt)                                 # each frame, before the walk
    game.stones.shape(k)                                 # a rock's real shape, for cosmos_walk
    game.stones.rows(k, M)                               # and for the picture: [(Thing, matrix)], or None

A rock that somebody comes near is made in full by a thread of its own; till then, and from far off, the picture's usual
one does. Where it's dug, only the pieces that changed are made again, the nearest first.

The cutter is in your hand on a spacewalk whenever there's rock about: fire, or the right hand's trigger, and hold."""
import math
import threading

import numpy as np

from andopy_gui.maker import cosmos_sea, hifi_view
from procibattle import deepspace as ds, rockwork
from procibattle.skirmish import Rock

NEAR, KNOWN = 900.0, 4000.0                              # metres from its face: when it's made in full; once dug
SOME = 6                                                 # pieces made again in a frame
REACH, BITE, EACH = 7.0, 1.3, 0.24                       # metres: how far the cutter cuts, and what; seconds: how often
SPAN = rockwork.C * rockwork.CELL


class Stone:
    """One of them, made."""

    def __init__(self, rock, work, skin=None):
        self.rock, self.work, self.version = rock, work, 0
        self.things, self.sides, self.turn, self.body = {}, {}, -1, None
        self.skin = skin
        self._edges()

    def _edges(self):
        a = self.skin if self.skin is not None else self.work.skin()
        self.skin, self.turn = a, self.work.turn
        v = a["pos"][a["idx"]]
        self.faces = v, v.min(1), v.max(1)
        self.version += 1
        self.new = True                                  # (the picture has to be told)

    def step(self, near):
        """What's changed is made again: the pieces nearest a place (in its own axes) first."""
        w = self.work
        if w.turn != self.turn:
            self.skin = None
            self._edges()
        if not w.stale:
            return
        todo = sorted(w.stale, key=lambda k: sum(((i + 0.5) * SPAN - x)**2 for i, x in zip(k, near)))
        empty = 0
        for k in todo:
            a = w.arrays(k)
            v = a["pos"][a["idx"]]
            self.sides[k] = (v, v.min(1), v.max(1)) if len(v) else None
            self._drop(k)
            self.things[k] = a if len(v) else None
            empty += len(v) > 0
            if empty >= SOME:
                break
        self.version += 1

    def _drop(self, k):
        t = self.things.pop(k, None)
        if isinstance(t, hifi_view.Thing):
            t.delete()

    def near(self, p, r):
        """Its triangles that may be within r of a place: (n, 3, 3)."""
        p = np.asarray(p, np.float32)
        out = [self._some(self.faces, p, r)]
        for k, q in self.sides.items():
            if q is not None and all(i * SPAN - r - 1 < x < (i + 1) * SPAN + r + 1 for i, x in zip(k, p)):
                out.append(self._some(q, p, r))
        return np.concatenate(out).astype(float)

    @staticmethod
    def _some(q, p, r):
        v, lo, hi = q
        return v[((lo < p + r) & (hi > p - r)).all(1)]

    def rows(self, M):
        """For the picture."""
        if self.new:
            if self.body is not None:
                self.body.delete()
            self.body, self.new = hifi_view.Thing(self.skin), False
        for k, t in self.things.items():
            if isinstance(t, dict):
                self.things[k] = hifi_view.Thing(t)
        return [(t, M) for t in (self.body, *self.things.values()) if t is not None]

    def delete(self):
        for k in list(self.things):
            self._drop(k)
        if self.body is not None:
            self.body.delete()


class Stones:
    """One for a Voyage."""

    def __init__(self, game):
        self.game, self.made, self.ready = game, {}, []
        self.sea = {}                                    # (what's under bases at sea: cosmos_sea.Bottom)
        self.making = None
        self.wait, self.beam, self.scene = 0.0, None, None

    def shape(self, k):
        s = (self.sea if k.sea else self.made).get(k.key)
        return s if s is not None and s.work is self.game.sc.works.get(k.key) else None

    def rows(self, k, M):
        s = self.shape(k)
        return s.rows(M) if s is not None else None

    def about(self):
        """The rocks worth making in full, the nearest first."""
        sc = self.game.sc
        out = []
        for k in sc.rocks:
            far = ds.size(sc.rel(k.at)) - k.size * 0.5
            if far < (KNOWN if k.key in sc.works or sc.rock_kept(k) else NEAR):
                out.append((far, k))
        return [k for _, k in sorted(out, key=lambda q: q[0])[:6]]

    def step(self, dt):
        """Rocks that are near are made, and what's changed about them is made again."""
        g, sc = self.game, self.game.sc
        if sc is None or sc is not self.scene:
            self.clear()
            self.scene = sc
            if sc is None:
                return
            from andopy_gui.maker.cosmos_view import VEIN
            sc.rock_hue = lambda good: VEIN.get(good, VEIN["ore"])
        some = self.about() if g.mode in ("fly", "aboard", "raid") and not sc.docked else []
        keys = {k.key for k in some}
        for key in [k for k in self.made if k not in keys]:
            self.made.pop(key).delete()
        self._seas(g.mode in ("fly", "aboard", "raid") and not sc.docked)
        if self.ready:
            s = self.ready.pop()
            if s.rock.key in keys:
                sc.works.setdefault(s.rock.key, s.work)
                if sc.works[s.rock.key] is s.work:
                    self.made[s.rock.key] = s
            self.making = None
        for k in some:
            s = self.made.get(k.key)
            if s is not None and sc.works.get(k.key) is s.work:
                s.step(sc.in_rock(k, (0.0, 0.0, 0.0)))
            elif self.making is None:
                if s is not None:
                    self.made.pop(k.key).delete()
                self._make(k)

    def _seas(self, on):
        sc = self.game.sc
        some = {k.key: k for k in sc.moorings if ds.size(sc.rel(k.at)) < KNOWN + k.size} if on else {}
        for key in [n for n, s in self.sea.items() if some.get(n) is not s.rock or sc.works.get(n) is not s.work]:
            self.sea.pop(key).delete()
        for key, k in some.items():
            s = self.sea.get(key)
            if s is None:
                s = self.sea[key] = cosmos_sea.Bottom(k, sc.work_on(k))
            s.step(None)

    def _make(self, k):
        sc = self.game.sc
        w = sc.works.get(k.key)
        if w is not None:                                # (it's wanted now: somebody's shot at it)
            self.made[k.key] = Stone(k, w)
            return
        place, kept = self.game.u.places.get(k.key[0]), sc.rock_kept(k)
        has, hue = dict(place.has) if place else None, sc.rock_hue
        kept = {n: list(v) if isinstance(v, list) else v for n, v in kept.items()} if kept else None

        def work():
            try:
                self.ready.append(Stone(k, rockwork.Work(k.seed, k.size, k.good, has, vein=hue, kept=kept)))
            except Exception:
                self.making = None
                raise

        self.making = threading.Thread(target=work, daemon=True)
        self.making.start()

    def clear(self):
        for s in (*self.made.values(), *self.sea.values()):
            s.delete()
        self.sea = {}
        self.made, self.ready, self.making, self.beam = {}, [], None, None

    # ------------------------------------------------------------------ the cutter
    @property
    def rock(self):
        """The rock you're beside, outside in your suit, or None."""
        w = self.game.walk
        return w.on if w.climber is not None and w.out and isinstance(w.on, Rock) else None

    def tool(self):
        """What's in your right hand out there."""
        c = self.game.walk.climber
        h, k = self.game.hide, self.rock
        return "cutter" if k is not None and not k.sea and c.holds[1] is None and not (h.building or h.weighs) else None

    def _aims(self):
        """(whether it's on, where it's held, which way it points) in your own axes."""
        g, w = self.game, self.game.walk
        eye, stage = w.climber.p + (0.0, 1.66, 0.0), w._headset()
        if stage is None:
            way = w.look()
            side = np.array((-math.cos(w.yaw), 0.0, math.sin(w.yaw)))
            return g._shoots("a", 1), eye, eye + side * 0.22 - (0, 0.2, 0) + way * 0.5, way
        h = stage.hands[1]
        turn = stage.world.ground.T @ stage.world.origin[:3, :3]
        at, way = eye + turn @ h.aim.p, turn @ -h.aim.R[:, 2]
        return h.here and h.trigger > 0.5 and not h.busy, at, at + way * 0.25, way

    def cut(self, dt):
        """The cutter, if it's on: into whatever rock is before it."""
        g, k, self.beam = self.game, self.rock, None
        self.wait = max(0.0, self.wait - dt)
        if k is None or self.tool() is None or g.state != "play" or self.shape(k) is None:
            return
        on, at, tip, way = self._aims()
        if not on:
            return
        F, T = g.walk.F, g.walk.axes
        p, d = F @ at, F @ way
        far = self.shape(k).work.meets(p, d, REACH)
        mid = F @ (g.walk.climber.p + (0.0, 1.0, 0.0))
        end = p + d * (far if far is not None else REACH)
        show = lambda q: tuple(map(float, T @ F.T @ (q - mid)))  # noqa: E731
        self.beam = show(F @ tip), show(end), far is not None
        if far is None or self.wait > 0:
            return
        self.wait = EACH
        got = g.sc.cut_rock(k, tuple(map(float, end + d * 0.25)), BITE)
        if got is None:
            return
        g.did("dig")
        g.pic.chips(self.beam[1], tuple(map(float, -2.5 * (T @ F.T @ d))),
                    any(n > 0 for w, n in got.items() if w))
        g.sound("dig", 0.3, 0.9 + 0.2 * (g.t * 7 % 1))
        stage = g.walk._headset()
        if stage is not None:
            stage.hands[1].buzz(0.35, 0.05)

