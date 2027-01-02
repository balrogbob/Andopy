"""Outside your ship in a suit, from your own eyes (andopy_gui.afoot, with nothing that weighs anything): jets the way
you look, hands that hold on to a hull and pull you along it, and legs that kick off from it.

A ship's or a station's own shape is there within 20 metres of it: what's near you of it is put in a physics world that
goes along with her, however she's turned. Further off she's as she is for anybody else (procibattle.skirmish). The rules
say who may go out, how long the air lasts, and who has you back (procibattle.bailing); this only says where you are."""
import math

import numpy as np

from andopy_gui import afoot, physics, posture, vr
from andopy_gui.maker.cosmos_art import matrix
from procibattle import anchorage, colossus, deepspace as ds, perching, skirmish

TALL, MID = 1.66, 1.0                                    # metres from your feet: your eyes, and the middle of the suit
HULL, GONE = 20.0, 26.0                                  # how near a hull is when it's really there; when it isn't again
NEAR, AGAIN = 9.0, 3.0                                   # metres round you that's in the world; when it's redone
SLOW, FAST = (5.0, 12.0), (25.0, 80.0)                   # m/s, and in a hurry: by a hull; far from any
SWIM = 2.5, 6.0                                          # and under water
HARD = 12.0                                              # m/s that a suit takes on a hull
WALK, RUN, FLY = 2.2, 4.6, 3.2                           # m/s, where there's a pull; and building, through anything
LEAP = 3.2                                               # metres up that a jump gets you, on a big asteroid
SINK, HIGH = 2.5, 5.0                                    # m/s down at most, while the jets hold; metres: past hopping
LEVEL = 0.6                                              # radians: with a headset, more than that is cut to
UP = np.array([0.0, 1.0, 0.0])


def nearest(p, v):
    """How far a place is from the nearest of some triangles, (n, 3, 3)."""
    if not len(v):
        return math.inf
    v = v - np.asarray(p, float)
    n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    best, inside = math.inf, np.ones(len(v), bool)
    for i in range(3):
        a, e = v[:, i], v[:, (i + 1) % 3] - v[:, i]
        k = np.clip(-(a * e).sum(1) / np.maximum((e * e).sum(1), 1e-12), 0.0, 1.0)
        best = min(best, float(np.linalg.norm(a + e * k[:, None], axis=1).min()))
        inside &= (np.cross(e, -a) * n).sum(1) >= 0
    long = np.linalg.norm(n, axis=1)
    inside &= long > 1e-9
    if inside.any():
        best = min(best, float((np.abs((v[inside, 0] * n[inside]).sum(1)) / long[inside]).min()))
    return best


class Walk:
    """One for a Voyage. on: what you're beside (a skirmish Mover, Place or Rock), or None."""

    def __init__(self, game):
        self.game, self.world, self.swims = game, None, afoot.Strokes()
        self._none()

    def _none(self):
        self.climber = self.on = self.hull = self.mesh = self.at = None
        self.F = np.eye(3)                               # your axes (up is over your head) in its own, or the chart's
        self.yaw = self.pitch = 0.0
        self.push, self.fast, self.kick, self.took, self.was = np.zeros(3), False, False, [], "chase"
        self.version, self.low, self.pulls = 0, 0.0, False
        self.light, self.also, self.had = 0.0, [], ()    # m/s2: a big rock's pull; what's on it, and was put in
        self.roll, self.slip = 0.0, np.zeros(3)          # what the picture still has to turn and go, to be level
        self.far, self.since, self.hulls = math.inf, 9.0, {}     # (how near what you're beside is)

    @property
    def out(self):
        """Whether you're out there, and see with your own eyes."""
        g = self.game
        return g.mode == "fly" and g.view == "eyes" and g.sc is not None and g.sc.suited and not g.parked and \
            not g.sc.docked

    @property
    def walks(self):
        """Whether there's something under your feet to walk on, and a pull towards it."""
        return self.pulls or self.light > 0 and (self.climber.on or self.far < 2.5)

    # ------------------------------------------------------------------ what you're beside
    @staticmethod
    def _middle(q):
        """(where it is, how it goes) in the chart, of a Mover or a Place."""
        return (q.ship.at, q.ship.vel) if hasattr(q, "ship") else (q.at, (0.0, 0.0, 0.0))

    def _turn(self, q):
        """How it's turned: 3x3, from its own axes to the chart's."""
        if q is None:
            return np.eye(3)
        return matrix(q.ship.q if hasattr(q, "ship") else self.game.sc.turned(q), (0.0, 0.0, 0.0))[:3, :3]

    def _from(self, q):
        """Where the middle of you is, in its own axes."""
        return -self._turn(q).T @ np.asarray(self.game.sc.rel(self._middle(q)[0]), float)

    def _thing(self, q):
        """The hull's own picture, or None if it's not been made."""
        g = self.game
        if hasattr(q, "ship"):
            c = g.u.craft(q.craft) if q.craft else None
            style, seed = (c.style, c.paint) if c is not None else g.sc.style_of(q)
            m = g.pic.store.ship(q.kind, style, seed, 1.0)
        elif isinstance(q, skirmish.Rock):
            return g.stones.shape(q)
        elif q.kind == anchorage.KIND:
            return g.anchor_hull(q)
        else:
            m = g.pic.store.station(q.kind, q.looks, q.seed, 1.0)
        return m.things.get("body") if m is not None else None

    def _all(self):
        """What there is about that somebody could take hold of, and how long it is."""
        sc = self.game.sc
        for m in sc.movers.values():
            if not (m.fort or m.ghost or colossus.stands(m.kind) or sc.unseen(m.id) or m.kind == "suit"):
                yield m, m.long
        for p in sc.near:
            if p.dock and not p.was and (p.kind in skirmish.SHAPES or p.kind == anchorage.KIND):
                yield p, skirmish.p_reach(p) * 2.0
        for k in (*sc.rocks, *sc.moorings):
            yield k, k.size

    def _hull(self, t):
        """(corners, triangles, the least and the most of each) of a hull's picture; kept for the few that are near."""
        got = self.hulls.pop(id(t), None)
        if got is None or got[0] is not t:
            pos, idx = t.corners
            pos, idx = np.asarray(pos, np.float32), np.asarray(idx, np.int64).reshape(-1, 3)
            v = pos[idx] if len(idx) else np.zeros((0, 3, 3), np.float32)
            got = t, pos, idx, v.min(1), v.max(1)
        self.hulls[id(t)] = got
        while len(self.hulls) > 4:
            self.hulls.pop(next(iter(self.hulls)))
        return got[1:]

    def _within(self, t, p, r):
        """Its triangles that may be within r of p: (n, 3, 3)."""
        if hasattr(t, "near"):                           # (an asteroid, as it's been dug)
            return t.near(p, r)
        pos, idx, lo, hi = self._hull(t)
        p = p.astype(np.float32)
        return pos[idx[((lo < p + r) & (hi > p - r)).all(1)]].astype(float)

    def _beside(self, dt):
        """Finds what you're beside now: your own axes go along with it from then on."""
        self.since += dt
        sc, best = self.game.sc, None
        if self.game.hide.near:                          # (in a base, or by it: that's where you are)
            if self.since > 0.25:
                self.since, self.also = 0.0, [
                    (q, t) for q, long in self._all() if hasattr(q, "ship") and ds.size(q.ship.vel) < 0.5 and
                    ds.size(sc.rel(q.ship.at)) < long + 20.0 and (t := self._thing(q)) is not None and
                    nearest(p := self._from(q), self._within(t, p, HULL)) < HULL]
            return
        gone = self.on is not None and hasattr(self.on, "ship") and sc.movers.get(self.on.id) is not self.on
        if not gone and (self.climber.held or self.since < 0.25 and self.since * np.linalg.norm(self.climber.v) < 2.0):
            return
        self.since, self.also = 0.0, []
        for q, long in self._all():
            if ds.size(sc.rel(self._middle(q)[0])) > long + 60.0 or (t := self._thing(q)) is None:
                continue
            p, stays = self._from(q), q is self.on
            r = GONE if stays else HULL
            far = min(nearest(p, self._within(t, p, r)), 1e3)        # (a base that floats may have nothing under it)
            holds = isinstance(q, skirmish.Rock) and self.game.hide.holds(q)
            first = far - 3.0 * stays - 1e3 * (isinstance(q, skirmish.Rock) and perching.pull_of(q) > 0) - 1e4 * holds
            if far < r or holds:
                self.also.append((q, t))
                if best is None or first < best[0]:
                    best, self.far = (first, q, t), far
        q, t = best[1:] if best is not None else (None, None)
        big = isinstance(q, skirmish.Rock) and (perching.pull_of(q) > 0 or self.game.hide.holds(q))
        self.also = [(o, h) for o, h in self.also if o is not q and big and ds.size(self._middle(o)[1]) < 0.5]
        if t is not self.hull:
            self.hull, self.at = t, None
        if q is not self.on:
            old = self._turn(self.on)
            self.on = q
            self.F, self.at = self._turn(q).T @ old @ self.F, None
            self.climber.holds = [None, None]

    def _fill(self, mid):
        """What's near of the hull goes in the world, if it isn't in there."""
        new = getattr(self.hull, "version", 0)
        have = tuple(id(h) for _, h in self.also)
        if self.at is not None and np.linalg.norm(mid - self.at) < AGAIN and new == self.version and have == self.had:
            return
        self.at, self.version, self.had = mid, new, have
        if self.mesh is not None:
            self.mesh.remove()
            self.mesh = None
        some = self._within(self.hull, mid, NEAR) if self.hull is not None else ()
        for q, t in self.also:                           # (a ship on a rock's as solid as the rock)
            R = self._turn(self.on).T @ self._turn(q)
            p = self._from(q)
            some = np.concatenate([some, (self._within(t, p, NEAR) - p) @ R.T + mid])
        if len(some):
            points, tris = np.unique(some.reshape(-1, 3), axis=0, return_inverse=True)
            self.mesh = self.world.fixed(physics.Mesh(points, tris.reshape(-1, 3)))
            self._put()

    def _put(self):
        if self.mesh is not None:
            m = np.eye(4)
            m[:3, :3] = self.F.T
            self.mesh.put(m)

    # ------------------------------------------------------------------ you
    def _begin(self):
        g, s = self.game, self.game.sc.ship
        self._none()
        self.was = "cockpit" if self._headset() is not None else "chase"
        self.world = physics.World(gravity=(0.0, 0.0, 0.0), view=g.gl)
        self.climber = afoot.Climber(self.world, tall=TALL, gravity=0.0, feel=self._feel)
        self.F = matrix(s.q, (0.0, 0.0, 0.0))[:3, :3]
        self.climber.off = True

    def _headset(self):
        s = vr.stage(self.game.gl)
        return s if s is not None and s.world.on and s.world.want else None

    def _feel(self, q):
        """A glove holds on to anything."""
        return bool(self.world.near(q, afoot.Climber.REACH, physics.THINGS))

    def face(self, way):
        """Turns you to look some way of the chart's, the way you're up."""
        if self.climber is None:
            self._begin()
        x, y, z = (self._turn(self.on) @ self.F).T @ np.asarray(way, float)
        self.yaw, self.pitch = math.atan2(x, z), math.atan2(y, math.hypot(x, z))

    def hands(self, dx, dy, x, rise, z, roll, fast, kick):
        """The player's: how far the look goes, right, up and ahead (-1 to 1), a turn to the right, and a kick off."""
        self.yaw = math.remainder(self.yaw - dx, 2 * math.pi)
        self.pitch -= dy
        over = self.pitch - max(-1.3, min(1.3, self.pitch))
        self.pitch -= over
        loose = not self.game.hide.near and not self.light and self._headset() is None
        if loose and self.climber is not None and not self.climber.held:
            if over:                                     # (nothing says which way's up: over you go)
                self._tip((-math.cos(self.yaw), 0.0, math.sin(self.yaw)), over)
            if roll:
                self._tip(self.look(), roll)
        self.push, self.fast, self.kick = np.array((x, rise, z), float), fast, self.kick or kick

    def look(self):
        """Which way you look, in your own axes."""
        c = math.cos(self.pitch)
        return np.array((math.sin(self.yaw) * c, math.sin(self.pitch), math.cos(self.yaw) * c))

    def _tip(self, axis, by):
        """Turns you and your axes about one of them, by the eyes."""
        c = self.climber
        R = matrix(ds.qabout(tuple(map(float, axis)), by), (0.0, 0.0, 0.0))[:3, :3]
        mid = c.p + UP * MID
        self.F = self.F @ R
        c.p, c.v = R.T @ mid - UP * MID, R.T @ c.v
        self._put()

    def level(self, R):
        """Your axes are a base's from now on. R: those, in its rock's: 3x3."""
        look, top, eye = (self.F @ d for d in (self.look(), UP, UP * (TALL - MID)))
        c, mid = self.climber, self.F @ (self.climber.p + UP * MID)
        v, self.F = self.F @ c.v, R
        c.p, c.v, c.holds = R.T @ mid - UP * MID, R.T @ v, [None, None]
        look, top = R.T @ look, R.T @ top
        self.yaw, self.pitch = math.atan2(look[0], look[2]), max(-1.3, min(1.3, math.asin(max(-1, min(1, look[1])))))
        if self._headset() is not None:                  # (no world turns over round anybody's head)
            self.game.fade = max(self.game.fade, 1.0)
        else:
            look = self.look()
            a, b = (d - look * float(d @ look) for d in (UP, top))
            self.roll = math.atan2(float(look @ np.cross(a, b)), float(a @ b)) if np.linalg.norm(b) > 0.05 else 0.0
            self.slip = R.T @ eye - UP * (TALL - MID)
        self._put()

    def _pulled(self, on):
        """There's a pull from now on, or there isn't any more: your eyes stay where they are."""
        c = self.climber
        self.pulls, c.gravity = on, 9.8 if on else 0.0
        if on:
            eye = c.p + UP * TALL
            got = self.world.ray(eye, -UP, TALL, physics.THINGS)
            if got is not None:                          # (legs were drawn in: on your feet, over the floor)
                c.slack = UP * (c.p[1] - got[2][1])
                c.p = c.p - c.slack
            c.on, c.off = False, True
        else:
            c.p, c.slack, c.on = c.at - UP * self.low, np.zeros(3), False
            self.low = 0.0
        c.low = self.low

    def _weighs(self, dt):
        """A big asteroid has a faint pull, where you're near it: up is away from it, and you're turned that way."""
        g, c, q = self.game, self.climber, self.on
        was, self.light = self.light, 0.0
        if isinstance(q, skirmish.Rock) and not g.hide.near:
            self.light = perching.pull_of(q)
        if not self.pulls:
            c.gravity = self.light
        if not self.light:
            if was:
                c.hop = afoot.JUMP
                if not self.pulls:
                    c.p, c.slack, c.on = c.at - UP * self.low, np.zeros(3), False
                    self.low = c.low = 0.0
            return
        if not was:
            c.on, c.off, c.hop = False, True, math.sqrt(2.0 * self.light * LEAP)
        up = self.F.T @ perching.up_at(q, g.sc.work_on(q), self._from(q))
        angle = math.acos(max(-1.0, min(1.0, float(up[1]))))
        axis = np.cross(UP, up)
        long = float(np.linalg.norm(axis))
        if angle < 1e-4 or c.held and angle < 0.2:
            return
        axis = axis / long if long > 1e-6 else np.array((0.0, 0.0, 1.0))
        if self._headset() is not None and angle > LEVEL:
            self.level(self.F @ matrix(ds.qabout(tuple(map(float, axis)), angle), (0.0, 0.0, 0.0))[:3, :3])
        elif not c.held:
            self._tip(axis, min(angle, dt * (max(0.25, angle * 3.0) if self._headset() is None else 0.12)))

    def _faintly(self, dt, want, turn, free):
        """On a big asteroid: long slow jumps, and jets for going up, or anywhere once you're up."""
        s, c, (x, rise, z) = self.game.sc.ship, self.climber, self.push
        if not c.held and (rise > 0 or not c.on and (rise < 0 or self.far > HIGH and (x or z))):
            c.on, self.kick = False, False
            c.v = c.v + (want - c.v) * min(1.0, dt * 1.5) + UP * self.light * dt
            x = z = 0.0
        elif not c.on and not c.held and s.assist:
            k = math.exp(-dt * 0.5)
            c.v = np.array((c.v[0] * k, max(c.v[1], -SINK), c.v[2] * k))
        self._afoot(dt, x, z, turn, free)

    def _afoot(self, dt, x, z, turn, free):
        """In a room with a pull: walking about, as anywhere."""
        g, c, flat = self.game, self.climber, self._headset() is None
        ahead = np.array((math.sin(self.yaw), 0.0, math.cos(self.yaw)))
        want = (ahead * z + np.cross(ahead, UP) * x) / max(1.0, math.hypot(x, z)) * (RUN if self.fast else WALK)
        if flat:
            to = max(posture.sink(g.gl), 0.75 if g.hide.tight() else 0.0)
            by = to - self.low
            low = self.low + max(-dt * 3.5, min(dt * 3.5, by))
            if low < self.low and not c._room(c.p):      # (there's something over you)
                low = self.low
            self.low = c.low = low
            c.landed, c.holds, c.took = 0.0, [None, None], []
            c._go(dt, want, self.kick)
        else:
            self.low = 0.0
            c.step(dt, c.p, ahead, want, self.kick, free, turn)
        if c.on:
            g._footsteps(dt, float(np.linalg.norm(c.v[[0, 2]])), "footstep_stone")

    def step(self, dt):
        """Before the rules' own step: where you go in it."""
        g, sc = self.game, self.game.sc
        self.took = []
        if not self.out:
            self.close()
            return
        if self.climber is None:
            self._begin()
        s, c, stage = sc.ship, self.climber, self._headset()
        self._beside(dt)
        q = self.on
        T = self._turn(q) @ self.F
        mid = self._from(q) if q is not None else np.zeros(3)
        p = self.F.T @ mid - UP * MID
        v = T.T @ np.asarray(ds.sub(s.vel, self._middle(q)[1]) if q is not None else s.vel, float)
        free = not c.held and not self.pulls and not self.light
        if free or np.linalg.norm(p - c.at) > 0.05:      # (something else may have moved you)
            c.p, c.v, c.slack = p, v, np.zeros(3)
        ease = math.exp(-dt * 5.0)
        self.roll, self.slip = self.roll * ease, self.slip * ease
        if g.hide.weighs != self.pulls:
            self._pulled(g.hide.weighs)
        self._weighs(dt)
        self.world.gravity = (0.0, -9.81 if g.hide.near else -self.light, 0.0)
        self._fill(mid)
        x, rise, z = self.push
        look, turn, free = self.look(), None, (False, False)
        right = np.array((-math.cos(self.yaw), 0.0, math.sin(self.yaw)))
        if stage is not None:
            turn = stage.world.ground.T @ stage.world.origin[:3, :3]
            free = [h.here for h in stage.hands]
            if stage.world.kind != "inside":             # (not a frame's been seen of it yet)
                turn, free = T, (False, False)
        way = look * z + right * x + UP * rise
        n = max(1.0, float(np.linalg.norm(way)))
        top = (SWIM if s.deep else SLOW if q is not None else FAST)[bool(self.fast)]
        want = way / n * top + self._strokes(dt, stage, turn)
        if self.light and not self.pulls:
            pass
        elif s.assist:                                   # the jets hold you where you are, and slow you by a hull
            fast = float(np.linalg.norm(c.v))
            if fast > top * 1.1:
                c.v = c.v * max(top / fast, math.exp(-dt * 6.0))
            elif not want.any():
                c.v = c.v * math.exp(-dt * 1.6)
        elif want.any():
            want = c.v + want * 0.6
        if g.hide.building:
            c.p, c.v, c.holds, c.landed, c.took = c.p + way / n * (FLY * (2.5 if self.fast else 1.0)) * dt, \
                np.zeros(3), [None, None], 0.0, []
        elif self.pulls:
            self._afoot(dt, x, z, turn, free)
        elif self.light:
            self._faintly(dt, want, turn, free)
        else:
            c.tucked = g.hide.tight()
            c.step(dt, c.p, look, want, self.kick, free, turn)
        self.kick, self.took = False, list(c.took)
        for _ in self.took:
            g.sound("footstep_wood", 0.35, 1.5)
        if c.landed > 1.0:
            g.sound("footstep_wood", min(0.8, 0.12 * c.landed), 0.8)
        if c.landed > HARD:
            sc.hurt_you((c.landed - HARD) * 0.03 * s.spec["hull"], shield=False)
        ahead, top = (self._turn(q) @ self.F @ d for d in (look, UP))
        sc.strolls(q, *(tuple(map(float, self.F @ d)) for d in (c.at + UP * MID, c.v)),
                   ds.facing(tuple(map(float, ahead)), tuple(map(float, top))), [o for o, _ in self.also])

    def _strokes(self, dt, stage, turn):
        """With a headset, arms pull you through the water too."""
        s = self.game.sc.ship
        if stage is None or turn is None or s.sea is None or self.pulls:
            self.swims.stop()
            return np.zeros(3)
        high, up = s.height + TALL - MID, self.axes.T @ np.asarray(s.n, float)
        v = self.swims.step(dt, stage.hands, turn, -(turn @ stage.head.R)[:, 2], lambda q: high + float(q @ up) < 0.0)
        if self.swims.pulled:
            self.game.sound("swim_stroke", 0.4)
        return v

    def after(self, dt):
        """Once the rules have been: where the hands are."""
        if self.climber is not None and not self.out:
            self.close()
        if self.climber is not None and self.game.state == "play":
            frame = np.eye(4)
            frame[:3, :3] = self._turn(self.on) @ self.F
            leaves = self.world.leaves
            if leaves is not None:
                leaves.step(dt, frame)
            self.world.step(dt, self.climber.at + UP * TALL, frame)
            if leaves is not None:
                leaves.after()

    def close(self):
        """You're not out there any more, or watch from behind."""
        if self.world is not None:
            self.game.hide.off()
            self.world.close()
            self.world = None
        g = self.game
        if self.climber is not None:
            if g.sc is not None:
                g.sc.stroll = g.sc.hugs = None
            if g.view == "eyes" and g.mode == "fly":
                g.view = self.was
            self._none()

    # ------------------------------------------------------------------ for the picture
    @property
    def axes(self):
        """Yours, in the picture: 3x3."""
        return self._turn(self.on) @ self.F

    def eye(self):
        """(where from the middle of you, ahead, up) in the chart's axes."""
        T, look, up = self.axes, self.look(), UP
        if self.roll:
            side = np.cross(look, UP)
            up = UP - look * float(UP @ look)
            up = up * math.cos(self.roll) + side * math.sin(self.roll)
        return tuple(tuple(map(float, T @ d)) for d in (UP * (TALL - MID - self.low) + self.slip, look, up))

    def stands(self):
        """Where you stand, as a matrix from your feet (+Z ahead) to the picture round your eyes."""
        m = np.eye(4)
        s, k = math.sin(self.yaw), math.cos(self.yaw)
        T = self.axes
        m[:3, :3] = T @ np.array(((k, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, k)))
        m[:3, 3] = T @ UP * (self.low - TALL)
        return m
