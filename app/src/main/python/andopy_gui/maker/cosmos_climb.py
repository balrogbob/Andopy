"""Climbing by hand in the space game, in a headset (andopy_gui.afoot): in rooms, whatever sticks out in them; on a
planet, steep rock, boulders, trees, houses, towers, ships and the walls of caves.

In rooms it goes by the world their loose things are in (maker.cosmos_stuff). On a planet there's none till a hand's
squeezed: then what's drawn within a few metres is put in one (what isn't far is all anybody can hold), and again as you
get on. Off what you've climbed, the planet's own rules have you back, jets and all.

Aboard your own ship, out in space, her gravity can be put off (the Ship page): then you drift, on a screen too, and
pull yourself along by what your hands hold. In a planet's sea arms pull you through the water."""
import math

import numpy as np

from andopy_gui import afoot, physics, posture, vr
from andopy_gui.scene import normalize as _unit
from procibattle import cybernetics, deepspace as ds

HIGH = 1.25                                              # a hand up here climbs, even if there's something to use
NEAR, AGAIN = 6.5, 2.0                                   # metres round you in a planet's world; when it's redone
STEEP = 0.72                                             # rock that leans less than this (a cosine) is for walking on


class Climbs:
    """One for a Voyage. took: which hands took hold of something in this frame."""

    def __init__(self, game):
        self.game, self.took, self.last = game, [], None
        self.strokes = afoot.Strokes()
        self.rooms = self.land = None                    # (what the Climber's for, it)
        self.world, self.mesh, self.at, self.F, self.O = None, [None, None], None, np.eye(3), np.zeros(3)
        self.jumped = False

    # ------------------------------------------------------------------ whose turn it is
    @property
    def _stage(self):
        """The headset's, if you're on your own feet and see with your own eyes."""
        g = self.game
        s = vr.stage(g.gl)
        return s if s is not None and s.world.on and s.world.want and g.view == "eyes" and s.world.kind == "inside" \
            else None

    @property
    def climber(self):
        if self.game.walk.climber is not None:
            return self.game.walk.climber
        who = self.land if self.game.mode == "foot" else self.rooms
        return who[1] if who is not None else None

    held = property(lambda self: self.climber is not None and self.climber.held)

    def takes(self, hand):
        """Whether a squeeze of this hand is for climbing, though there's something to be used."""
        c, s = self.climber, self._stage
        if c is None or s is None or c.world.hands is None or not hand.here:
            return False
        if c.off:
            return True
        q = s.world.origin[:3, :3] @ hand.grip.p         # (from the eyes)
        if self.game.mode == "foot":
            up = np.asarray(self.pic_turn()) @ self.F[:, 1]
        else:
            up = s.world.ground[:, 1]
        return c.tall + float(q @ up) > HIGH and self._could(c, hand)

    def _could(self, c, hand):
        got = c.world.hands[hand.side].grip.matrix[:3, 3]
        if self.game.mode == "foot":
            self._fill()
        there = c.world.hold(got, c.REACH)
        return there is not None and there[4] > 0 or c.feel is not None and c.feel(got)

    def _free(self, stage):
        busy = self.game.near is not None
        return [h.here and (not busy or self.takes(h)) for h in stage.hands]

    def _heard(self, c, on):
        g = self.game
        for _ in self.took:
            g.sound("footstep_wood" if not on else "footstep_gravel", 0.35, 1.5)
        if c.landed > 2.0:
            g.sound("footstep_wood" if not on else "footstep_gravel", min(0.8, 0.12 * c.landed), 0.8)

    # ------------------------------------------------------------------ in rooms
    def indoors(self, dt, move, run, jump):
        """In place of Deck.walk(). Whether it was."""
        g = self.game
        d, w, stage = g.deck, g.stuff.world, self._stage
        self.took = []
        if w is None or g.stuff.deck is not d or (stage is None or w.hands is None) and not g.adrift:
            self.rooms = None
            return False
        if self.rooms is None or self.rooms[0] is not w:
            self.rooms = w, afoot.Climber(w, lambda p: d.inn.floor(p[0], p[2], 0.28))
        c = self.rooms[1]
        if c.adrift != g.adrift:                         # (her gravity's been put off, or on)
            c.gravity = 0.0 if g.adrift else 9.8
            g.stuff.weigh(not g.adrift)
        if g.adrift:
            return self._drift(dt, c, d, stage, move, jump)
        x, z = move
        n = max(1.0, math.hypot(x, z))
        top = (5.2 if run else 2.9) / n
        s, k = math.sin(d.yaw), math.cos(d.yaw)
        if not c.off:
            self.last = d.at, d.y - d.lift
        at = c.step(dt, (d.at[0], d.y, d.at[1]), (s, 0.0, k), ((-x * k + z * s) * top, 0.0, (x * s + z * k) * top),
                    jump, self._free(stage), stage.world.ground.T @ stage.world.origin[:3, :3])
        self.took = list(c.took)
        self._heard(c, False)
        if at is None:
            return False
        if at[1] < self.last[1] - 8.0:                   # (out of the world: back where you last stood)
            c.drop()
            at = (self.last[0][0], self.last[1], self.last[0][1])
        d.speed = math.dist(d.at, (at[0], at[2])) / max(dt, 1e-6) if c.on else 0.0
        d.at, d.y = (float(at[0]), float(at[2])), float(at[1])
        if not c.off:
            d.under, d.lift, d.rise = d.y, 0.0, 0.0
        return True

    def _drift(self, dt, c, d, stage, move, jump):
        """Aboard, and nothing weighs anything: little jets the way you look, and what your hands do."""
        s, k, up, flat = math.sin(d.yaw), math.cos(d.yaw), math.sin(d.pitch), math.cos(d.pitch)
        look = np.array((s * flat, up, k * flat))
        want = (look * move[1] + np.array((-k, 0.0, s)) * move[0]) * 1.6
        turn, free = None, (False, False)
        if stage is not None:
            turn = stage.world.ground.T @ stage.world.origin[:3, :3]
            look, free = -(turn @ stage.head.R)[:, 2], self._free(stage)
        if not c.off:
            self.last = d.at, d.y - d.lift
        at = c.step(dt, (d.at[0], d.y, d.at[1]), look, want, jump, free, turn)
        if at is None:
            return False
        self.took = list(c.took)
        self._heard(c, False)
        if d.inn.where(float(at[0]), float(at[2])) is None and d.inn.floor(float(at[0]), float(at[2])) is None:
            at, c.v = np.array((d.at[0], d.y, d.at[1])), c.v * 0     # (not out through the hull)
            c.p = at
        d.speed, d.lift, d.rise = 0.0, 0.0, 0.0
        d.at, d.y = (float(at[0]), float(at[2])), float(at[1])
        d.under = d.y
        return True

    def _paddle(self, dt, L, stage):
        """Arms that pull you through a sea."""
        L.pull = (0.0, 0.0, 0.0)
        if stage is None or L.water <= 0.9 or L.mech is not None or L.riding:
            self.strokes.stop()
            return
        turn = self.pic_turn().T @ stage.world.origin[:3, :3]        # (the planet's axes)
        up, deep = np.asarray(L.up, float), L.water - 1.7
        v = self.strokes.step(dt, stage.hands, turn, -(turn @ stage.head.R)[:, 2], lambda q: q @ up < deep + 0.1)
        L.pull = tuple(v.tolist())
        if self.strokes.pulled:
            self.game.sound("swim_stroke", 0.4)

    # ------------------------------------------------------------------ on a planet
    def pic_turn(self):
        """How the planet's axes are turned in the picture."""
        on = self.game.pic.on
        return on[0][:3, :3] if on is not None else np.eye(3)

    def _in(self, q):
        return self.F.T @ (np.asarray(q, float) - self.O)

    def _out(self, p):
        return self.F @ np.asarray(p, float) + self.O

    def _floor(self, p):
        L = self.game.land
        q = tuple(self._out(p))
        far = math.sqrt(ds.dot(q, q))
        h = L.R + (L.footing(q) if L.delfs and L.cave is None else L.high(ds.unit(q)))
        deck = L._floor(q)
        return float(p[1]) + (max(h, deck) if deck is not None else h) - far

    def _rock(self, p):
        """Whether there's a boulder, or bark, or a steep bit of the ground, or of a cave's walls, under a hand."""
        L = self.game.land
        if self.mesh[1] is not None and any(b is self.mesh[1] for b, _, _ in self.world.near(p, afoot.Climber.REACH)):
            return True
        q = tuple(self._out(p))
        if L.cave is not None:
            x, y, z = L.in_cave(q)
            a = L.cave.air
            if not -0.35 < a(x, y, z) < 0.16:
                return False
            n = [a(x + 0.25, y, z) - a(x - 0.25, y, z), a(x, y + 0.25, z) - a(x, y - 0.25, z),
                 a(x, y, z + 0.25) - a(x, y, z - 0.25)]
            return n[1] < STEEP * max(1e-6, math.hypot(*n))
        got = L._delf_at(q) if L.delfs else None
        if got is not None:                              # (the side of what's been dug)
            w, (x, y, z) = got[0], got[1]
            if not -0.35 < w.air((x, y, z)) < 0.16:
                return False
            n = [w.air((x + 0.25, y, z)) - w.air((x - 0.25, y, z)), w.air((x, y + 0.25, z)) - w.air((x, y - 0.25, z)),
                 w.air((x, y, z + 0.25)) - w.air((x, y, z - 0.25))]
            return n[1] < STEEP * max(1e-6, math.hypot(*n))
        d = ds.unit(q)
        lean = ds.dot(L.slope(d, 0.5), d)
        off = (math.sqrt(ds.dot(q, q)) - L.R - L.high(d)) * lean
        return lean < STEEP and -0.35 < off < 0.16

    def _settle(self, L):
        """The world's frame, straight up from where you are: not while there's something in your hands."""
        p, c = np.asarray(L.p, float), self.land[1]
        old, was = (self.F, self.O), c.off
        self.F = np.stack([np.asarray(v, float) for v in _axes(L.up)], 1)
        self.O, self.at = p, None
        if was:
            turn = self.F.T @ old[0]
            c.p, c.v, c.slack = self._in(old[0] @ c.p + old[1]), turn @ c.v, turn @ c.slack

    def _fill(self):
        """What's drawn about you goes in the world, if it isn't in there."""
        c, pic = self.land[1], self.game.pic
        here = c.at + (0.0, 1.0, 0.0)
        if pic.on is None or self.at is not None and np.linalg.norm(here - self.at[0]) < AGAIN and \
                self.at[1] == len(pic.firm):
            return
        self.at = here, len(pic.firm)
        for b in self.mesh:
            if b is not None:
                b.remove()
        T, eye, scale = pic.on
        back = self.F.T @ T[:3, :3].T / scale            # from the picture's axes
        mid = np.linalg.inv(back) @ (here - self.F.T @ (np.asarray(eye, float) - self.O))
        points, tris, n = ([], []), ([], []), [0, 0]
        for t, M, rough in pic.firm:
            k = float(np.linalg.norm(M[:3, 0]))
            if t.skin or np.linalg.norm(M[:3, :3] @ t.middle + M[:3, 3] - mid) > t.radius * k + NEAR:
                continue
            pos, idx = t.corners
            lo = np.linalg.solve(M[:3, :3], mid - M[:3, 3])          # (you, in its own axes)
            near = np.zeros(len(pos), bool)
            q = np.abs(pos - lo.astype(np.float32)).max(1)
            near[:] = q < NEAR / k + 0.01
            some = idx[near[idx].any(1)]
            big = idx[~near[idx].any(1)]                 # (one that goes right past you has no corner near)
            if len(big):
                a = pos[big]
                big = big[((a.min(1) < lo + NEAR / k) & (a.max(1) > lo - NEAR / k)).all(1)]
                some = np.concatenate([some, big])
            if not len(some):
                continue
            used, some = np.unique(some, return_inverse=True)
            points[rough].append((pos[used].astype(float) @ M[:3, :3].T + M[:3, 3]) @ back.T +
                                 self.F.T @ (np.asarray(eye, float) - self.O))
            tris[rough].append(some.reshape(-1, 3) + n[rough])
            n[rough] += len(used)
        self.mesh = [self.world.fixed(physics.Mesh(np.concatenate(p), np.concatenate(t))) if p else None
                     for p, t in zip(points, tris)]

    def outside(self, dt, move, run, jump):
        """Before Outland.step(): it has you hang (or stand) where your hands have put you, if they have."""
        g = self.game
        L, stage = g.land, self._stage
        self.took = []
        L.hung = None
        self._paddle(dt, L, stage if g.pic.on is not None else None)
        if stage is None or L.mech is not None or L.riding or g.pic.on is None:
            self.close()
            return
        if self.land is None or self.land[0] is not L:
            self.close()
            self.world = physics.World(view=g.gl)
            self.land = L, afoot.Climber(self.world, self._floor, tall=1.7, gravity=L.gravity, feel=self._rock)
        c = self.land[1]
        if not c.held and np.linalg.norm(np.asarray(L.p, float) - self.O) > (25.0 if not c.off else 60.0):
            self._settle(L)
        F = self.F
        x, z = move
        n = max(1.0, math.hypot(x, z))
        top = (6.4 if run else 3.4) * cybernetics.body(g.u)["run"] / n
        ahead, right = np.asarray(L.ahead, float), np.asarray(L.right(), float)
        if c.off or any("grip" in h.pressed for h in stage.hands):
            self._fill()
        was = c.off
        vel = F.T @ np.asarray(L.vel, float)
        at = c.step(dt, self._in(L.p), F.T @ ahead, F.T @ (right * x * top + ahead * z * top), jump and not self.jumped,
                    self._free(stage), F.T @ self.pic_turn().T @ stage.world.origin[:3, :3])
        self.jumped, self.took = jump, list(c.took)
        self._heard(c, True)
        if at is None:
            return
        if not c.held and not c.on:
            wet = L.sea and L.cave is None and ds.size(L.p) < L.R - 0.5
            under = self.world.ray(c.p + (0, 0.4, 0), (0, -1, 0), 60.0, physics.THINGS)
            own = self._floor(c.p)
            jets = jump and was and c.v[1] < 2.0 and L.f["jet"] > 0.02
            if wet or jets or under is None or under[2][1] < own:
                v = c.v if was else vel
                c.drop()                                 # nothing under you but the ground: it's the planet's to say
                L.p, L.vel = tuple(self._out(at)), tuple(F @ v)
                return
        if c.landed > 11.0:
            L.hurt((c.landed - 11.0) * 7, "fall")
        if not c.off:
            L.p, L.vel = tuple(self._out(at)), (0.0, 0.0, 0.0)
            return
        L.hung = tuple(self._out(at)), tuple(F @ c.v), c.on

    def hold_yourself(self):
        """Tells the rules how low you are, how far you lean, and what's between you and a shot."""
        g, s = self.game, self._stage
        d, L = g.deck, g.land
        on = s is not None and s.posture.afoot
        lean = s.world.origin[:3, :3] @ s.head.p if on else None
        low = s.posture.low if on else posture.low(g.gl) if s is None else 0.0
        if d is not None:
            w = g.stuff.world if on and g.stuff.deck is d else None
            by = s.world.ground.T @ lean if on else (0.0, 0.0, 0.0)
            d.low, d.lean = low, (float(by[0]), float(by[2]))
            d.cover = None if w is None else lambda a, b: _between(w, a, b)
        if L is not None and g.mode == "foot":
            on = on and L.mech is None and not L.riding and g.pic.on is not None
            L.low, L.lean, L.cover = low if on or s is None else 0.0, (0.0, 0.0, 0.0), None
            if on:
                by = self.pic_turn().T @ lean
                up = np.asarray(L.up, float)
                L.lean = tuple(map(float, by - up * (by @ up)))
                if self.land is not None and self.land[0] is L and s.posture.crouched:
                    self._fill()                         # (boulders to be behind)
                    L.cover = self._stopped

    def _stopped(self, a, b):
        if self.world is None or self.land is None:
            return None
        got = _between(self.world, self._in(a), self._in(b))
        return None if got is None else tuple(map(float, self._out(got)))

    def step(self, dt):
        """Each frame, once you've moved: where the hands are, on a planet."""
        g = self.game
        if self.land is None:
            return
        if g.mode != "foot" or g.land is not self.land[0] or self._stage is None:
            self.close()
            return
        if g.state == "play" and g.pic.on is not None:
            frame = np.eye(4)
            frame[:3, :3] = self.pic_turn() @ self.F
            self.world.step(dt, self._in(g.land.eye()), frame)

    def hand(self, side):
        """Where a hand that has hold of a rock is to be seen, as Stuff.hand()."""
        c = self.climber
        if c is None or not c.off or c.world.hands is None:
            return None
        h = c.world.hands[side].hand
        return (h.at, c.holds[side] is not None) if h.here and h.at is not None else None

    def close(self):
        if self.world is not None:
            self.world.close()
        if self.land is not None:
            self.land[0].hung = None
        self.world = self.land = self.at = None
        self.mesh = [None, None]


def _between(world, a, b):
    """Where something that doesn't move is, on a shot's way from a to b (a World's own axes), or None."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    far = float(np.linalg.norm(b - a))
    if far < 1.0:
        return None
    got = world.ray(a, (b - a) / far, far - 0.3, physics.THINGS)
    return tuple(map(float, got[2])) if got is not None and got[0].kind != physics.FREE else None


def _axes(up):
    """East, up and a third, for a frame straight up from the ground."""
    up = _unit(np.asarray(up, float))
    e = np.cross(up, (0.31, 0.2, 0.93) if abs(up[2]) < 0.9 else (1.0, 0.0, 0.0))
    e /= np.linalg.norm(e)
    return e, up, np.cross(e, up)
