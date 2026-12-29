"""On your own two feet, for any game seen from the eyes: jumping, and climbing with your own hands in a headset.

    feet = Feet(view, lambda: [level_model])      # all of it, for a game with a player of its own; and each frame:
    at = feet.step(dt, pos, ahead, want, jump, floor)            # feet; the way you look; how fast you'd walk
    if at is not None: pos = at                   # it moves you now; None: walk on as the game always does
    eye = pos + (0, 1.6 + feet.lift, 0)
    feet.way.draw(cam, f, lights)                 # the portal back to the hub, if it was opened from there (wayback)

or, a piece at a time (as the Game Maker does it, whose rooms have a physics world already):

    hop = Hop()                                   # over a floor the game looks after
    if tapped: hop.jump()
    eye[1] += hop.step(dt)                        # how far off the floor you are; hop.landed: just now

    climber = Climber(world, floor)               # world: a physics.World with hands in it; floor(p): how high the
                                                  # game's own ground is under p (feet), or None if it has none there
    at = climber.step(dt, feet, ahead, want, jump, buttons)     # each frame, before world.step()
    if at is not None: feet = at

A hand that's squeezed on anything fingers can close over (world.hold(): an edge, a ledge, a rung, a rail, whatever juts
out) has hold of it, and then the hand stays and it's you that moves. Hand over hand goes up; both let go, you fall, or
fly on as fast as you were pulling; over a ledge you're stood on it. From then on you walk, jump and fall by what's in
the world (a table's top, a roof) till you're back on the game's own floor, and it takes over.

Metres, seconds, +Y up. A game whose up is another way gives places in a frame of its own (as physics.World's are).
"""
import math

import numpy as np

from andopy_gui import physics, wayback

__all__ = ["Feet", "Hop", "Climber", "Blocks", "JUMP"]

JUMP = 3.6                                               # m/s off the floor: about 0.66 m up
UP = np.array([0.0, 1.0, 0.0])


class Hop:
    """A jump over a floor that's the game's. lift: how far off it you are; rise: m/s; landed: whether that's just
    now, and as hard as fell (m/s)."""

    def __init__(self, gravity=9.8):
        self.gravity, self.lift, self.rise, self.landed, self.fell = gravity, 0.0, 0.0, False, 0.0

    def jump(self, strength=1.0):
        """Off the floor, if you're on it. Whether you are."""
        if self.lift > 0 or self.rise > 0:
            return False
        self.rise = JUMP * strength
        return True

    def step(self, dt, room=math.inf):
        """dt seconds more; room: how far up you can go before your head's against something. The lift."""
        self.landed = False
        if self.lift > 0 or self.rise > 0:
            self.lift += self.rise * dt - self.gravity * dt * dt / 2
            self.rise -= self.gravity * dt
            if self.lift > room:
                self.lift, self.rise = max(0.0, room), min(0.0, self.rise)
            if self.lift <= 0 and self.rise <= 0:
                self.landed, self.fell = True, -self.rise
                self.lift = self.rise = 0.0
        return self.lift


class Climber:
    """See the module's doc. off: whether it's this that moves you now; holds: what each hand has hold of (a place, or
    None); on: whether you stand on something; v: how fast you go; landed: how hard you've just come down (m/s), or 0;
    took: the hands that have just taken hold."""

    REACH, STEP, WIDE = 0.12, 0.42, 0.22                 # a hand's; how high feet step up; how wide you are
    LEAP = 4.6                                           # m/s, the fastest arms throw you

    def __init__(self, world, floor=None, tall=1.66, gravity=9.8, feel=None):
        """feel(p): what a hand there could hold that isn't in the world (rock the game makes up): truthy if it can."""
        self.world, self.floor, self.tall, self.gravity, self.feel = world, floor, tall, gravity, feel
        self.off, self.on, self.holds, self.took = False, True, [None, None], []
        self.p, self.v, self.slack, self.landed = np.zeros(3), np.zeros(3), np.zeros(3), 0.0
        self._past, self._since = [], 0.0
        self.low = 0.0                                   # how far the player's crouching (andopy_gui.posture)

    at = property(lambda self: self.p + self.slack, doc="Where your feet would be, for your eyes to be where they are.")
    held = property(lambda self: any(h is not None for h in self.holds))

    def drop(self):
        """Lets go of everything, and the game has you back."""
        self.off, self.holds = False, [None, None]
        self.v, self.slack, self._past = np.zeros(3), np.zeros(3), []

    # ------------------------------------------------------------------ what's there
    def _ground(self, p, up=None):
        """How high the highest thing under feet at p is, that they could step on to."""
        up = self.STEP if up is None else up
        got = self.world.ray(p + UP * up, -UP, up + 60.0, physics.THINGS)
        if got is not None and got[0].kind == physics.FREE:      # (a cup on the floor isn't the floor)
            got = self.world.ray(p + UP * up, -UP, up + 60.0, physics.THINGS, got[0])
        best = got[2][1] if got is not None else -math.inf
        own = self.floor(p) if self.floor is not None else None
        return own if own is not None and best < own <= p[1] + up else best

    def _apart(self, p, spots, r, flat=False):
        """p, moved so that balls of r at these heights over it are out of what's solid."""
        p = p.copy()
        for _ in range(4):
            most = 0.0
            for y in spots:
                c = p + UP * y
                for b, far, on in self.world.near(c, r, physics.THINGS):
                    if b.kind == physics.FREE or far >= r:
                        continue
                    n = c - on
                    if flat:
                        n[1] = 0.0
                    d = float(np.linalg.norm(n))
                    if d < 1e-6:
                        continue
                    by = r - far if far >= 0 else r
                    p, c = p + n / d * by, c + n / d * by
                    most = max(most, by)
            if most < 1e-3:
                break
        return p

    def _room(self, p):
        """Whether somebody could stand there."""
        tall = self.tall - self.low
        for y, r in ((min(0.55, tall), 0.12), (min(1.1, tall), 0.16), (tall, 0.12)):
            if any(b.kind != physics.FREE and far < r for b, far, _ in self.world.near(p + UP * y, r, physics.THINGS)):
                return False
        got = self.world.ray(p + UP * 0.35, UP, tall - min(0.2, self.low), physics.THINGS)
        return got is None or got[0].kind == physics.FREE

    def _clear(self, a, b, short=0.0):
        """Whether nothing's between two places."""
        way = b - a
        far = float(np.linalg.norm(way))
        if far - short <= 1e-3:
            return True
        got = self.world.ray(a, way / far, far - short, physics.THINGS)
        return got is None or got[0].kind == physics.FREE

    # ------------------------------------------------------------------ each frame
    def step(self, dt, p, ahead=(0.0, 0.0, 1.0), want=(0.0, 0.0, 0.0), jump=False, free=(True, True), turn=None):
        """dt seconds more. p: where the game has your feet; ahead: the way you look; want: how fast you'd walk; free:
        which hands may take hold (not one with something else to do); turn: how the seat's turned in the world (3x3).
        Where your feet are now, or None if the game's to say."""
        self.took, self.landed = [], 0.0
        hands = self.world.hands if self.world is not None else None
        if hands is None or dt <= 0:
            if self.off and hands is None:
                self.drop()
            return None
        dt = min(dt, 0.1)
        p, want, ahead = (np.array(q, float) for q in (p, want, ahead))
        if not self.off:
            self.p, self.slack = p, np.zeros(3)
            self.v = want
        turn = hands.stage.world.origin[:3, :3] if turn is None else np.asarray(turn, float)
        eye = self.at + UP * self.tall
        self.low = min(hands.stage.posture.low, self.tall - 0.6)
        hands.stage.posture.walls(self.world, eye, turn, physics.THINGS)
        reach = [turn @ s.hand.grip.p for s in hands.sides]
        had = self.held
        for i, s in enumerate(hands.sides):
            h = s.hand
            if self.holds[i] is not None and (not h.here or "grip" not in h.held):
                self.holds[i] = None
            elif self.holds[i] is None and h.here and "grip" in h.pressed and free[i] and not h.busy and \
                    s.held is None and s.grip.nearest() is None:
                self._take(i, h, eye + reach[i], eye + turn @ hands.stage.head.p)
        if self.held:
            if not had:
                self._past = []
                self.off, self.on = True, False
            if jump:                                     # a push off with the legs
                self.holds = [None, None]
                self._past = []
                self.v = UP * JUMP + ahead * (1, 0, 1) * 1.2
            else:
                self._hang(dt, reach, eye)
                for i, s in enumerate(hands.sides):
                    if self.holds[i] is not None:
                        s.hand.shape, s.hand.keeps, s.hand.hangs = "hold", True, True
                return self.at
        elif had:
            self._let_go(ahead, eye + turn @ hands.stage.head.p)
        if not self.off:
            return None
        self._go(dt, want, jump and not had)
        own = self.floor(self.p) if self.floor is not None else None
        if self.on and own is not None and abs(self.p[1] - own) < 0.08 and not self.slack.any():
            self.off = False                             # back where the game knows its way about
            return np.array([self.p[0], own, self.p[2]])
        return self.at

    def _take(self, i, h, q, head):
        if self.world.leaves is not None and self.world.leaves.near(q) is not None:
            return                                       # (a drawer or a lever: that's what the hand's for)
        got = self.world.hold(q, self.REACH)
        ok = got is not None and got[4] > 0 and got[0].kind != physics.FREE and self._clear(head, q, 0.12)
        if ok or self.feel is not None and self.feel(q):
            self.holds[i] = q
            self.took.append(i)
            h.buzz(0.55, 0.045)

    def _hang(self, dt, reach, eye):
        """The hands stay where they are, and you go where that puts you."""
        some = [h - (eye + r) for h, r in zip(self.holds, reach) if h is not None]
        by = sum(some) / len(some)
        self.slack *= max(0.0, 1.0 - dt * 6)
        was = self.p.copy()
        low = self._ground(self.p)
        over = self.p[1] >= low - 0.05
        n = max(1, math.ceil(float(np.linalg.norm(by)) / 0.1))
        for _ in range(min(n, 8)):                       # (your head and chest stay out of the wall; legs tuck in)
            self.p = self._apart(self.p + by / n, (self.tall - 0.02,), 0.13)
            self.p = self._apart(self.p, (self.tall - 0.45,), 0.12, True)
        if over:
            self.p[1] = max(self.p[1], self._ground(np.array([self.p[0], was[1], self.p[2]])))
        self._past.append((dt, self.p - was))
        while len(self._past) > 2 and sum(d for d, _ in self._past[1:]) > 0.09:
            self._past.pop(0)
        self.v, self.on = np.zeros(3), False

    def _let_go(self, ahead, head):
        """Both hands are off it: up on the ledge, if you're over one; or away."""
        t = sum(d for d, _ in self._past)
        v = sum((q for _, q in self._past), np.zeros(3)) / t if t > 0 else np.zeros(3)
        fast = float(np.linalg.norm(v))
        self.v, self._past = v * min(1.0, self.LEAP / max(fast, 1e-6)), []
        flat = ahead * (1, 0, 1)
        flat /= max(1e-6, float(np.linalg.norm(flat)))
        mine, best = self._ground(self.p, 0.05), None
        for far in (0.0, 0.2, 0.4, 0.55, 0.7):
            top = head + flat * far
            if far and not self._clear(head, top):
                break
            got = self.world.ray(top, -UP, self.tall, physics.THINGS)
            if got is None or got[0].kind == physics.FREE or got[3][1] < 0.6 or got[1] < 0.3:
                continue
            spot = np.array([top[0], got[2][1], top[2]])
            if spot[1] < self.p[1] + 0.05 or spot[1] < mine + 0.2 or not self._room(spot):
                continue                                 # (your feet are over that already)
            best = spot
            if self._ground(spot - flat * 0.17) > spot[1] - 0.1:     # (and not on the very edge, if there's more)
                break
        if best is not None:
            self.slack = self.at - best
            self.p, self.v, self.on = best, np.zeros(3), True

    def _go(self, dt, want, jump):
        """Walking, jumping and falling, by what's in the world."""
        k = float(np.linalg.norm(self.slack))
        self.slack = self.slack * max(0.0, k - dt * max(2.2, k * 5)) / k if k > 1e-3 else np.zeros(3)
        if self.on:
            self.v = np.array([want[0], 0.0, want[2]])
            if jump:
                self.v[1], self.on = JUMP, False
        else:
            self.v += np.array([want[0] - self.v[0], 0.0, want[2] - self.v[2]]) * min(1.0, dt * 1.5) * \
                (1.0 if want.any() else 0.0)
            self.v[1] = max(-40.0, self.v[1] - self.gravity * dt)
        n, tall = max(1, math.ceil(float(np.linalg.norm(self.v)) * dt / 0.1)), self.tall - self.low
        spots = tuple(min(y, tall - 0.1) for y in (0.62, 1.05, self.tall - 0.1))
        for _ in range(n):
            was, up = self.p.copy(), self.v[1] * dt / n
            self.p = self._apart(self.p + self.v * (1, 0, 1) * dt / n, spots, self.WIDE, True)
            if up > 0:
                got = self.world.ray(was + UP * tall, UP, up + 0.15, physics.THINGS)
                if got is not None and got[0].kind != physics.FREE:
                    up, self.v[1] = max(0.0, got[1] - 0.15), 0.0
            low = self._ground(self.p)
            if self.on and self.p[1] - low < 0.3:      # down a step, or up one
                self.p[1] += max(-4.0 * dt, min(4.0 * dt, low - self.p[1]))
            elif self.p[1] + up <= low and self.v[1] <= 0:
                self.landed, self.p[1], self.on = max(0.01, -self.v[1]), low, True
                self.v[1] = 0.0
                break
            else:
                self.on = False
                self.p[1] += up


class Blocks:
    """What's round you in a block world (an andopy_voxel.World), solid in a physics.World: the faces that show of the
    blocks within so far, made again as you get on, or as blocks come and go."""

    FACES = [((1, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 0), (0, 0, 1), (0, 1, 0)),
             ((0, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0)), ((0, -1, 0), (0, 0, 0), (1, 0, 0), (0, 0, 1)),
             ((0, 0, 1), (0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (0, 0, 0), (0, 1, 0), (1, 0, 0))]

    def __init__(self, world, voxels, far=12):
        """far: how many blocks each way."""
        self.world, self.voxels, self.far = world, voxels, far
        self.body = self._at = self._were = None
        self._solid = np.array([b.solid and b.shape != "layer" for b in voxels.blocks.list], bool)

    def step(self, p):
        """p: where you are."""
        at = tuple(int(math.floor(float(c) / 3.0)) * 3 + 1 for c in p)
        lo = [max(0, c - self.far) for c in at]
        hi = [min(n, c + self.far) for c, n in zip(at, self.voxels.size)]
        ids = self.voxels.ids[lo[0]:hi[0], lo[2]:hi[2], lo[1]:hi[1]]
        if self._at == at and np.array_equal(ids, self._were):
            return
        self._at, self._were, old = at, ids.copy(), self.body
        points, tris = self.mesh(self._solid[ids].transpose(0, 2, 1))
        self.body = self.world.fixed(physics.Mesh(points + lo, tris)) if len(tris) else None
        if old is not None:
            old.remove()

    @classmethod
    def mesh(cls, solid):
        """(corners, triangles) of the faces that show, of a box of blocks [x, y, z] that are solid or not."""
        round_ = np.pad(solid, 1)
        points = [np.zeros((0, 3))]
        for (dx, dy, dz), at, u, v in cls.FACES:
            next_ = round_[1 + dx:round_.shape[0] - 1 + dx, 1 + dy:round_.shape[1] - 1 + dy,
                           1 + dz:round_.shape[2] - 1 + dz]
            c = np.argwhere(solid & ~next_).astype(float) + at
            points.append((c[:, None] + np.array([(0, 0, 0), u, np.add(u, v), v], float)).reshape(-1, 3))
        points = np.concatenate(points)
        k = np.arange(0, len(points), 4)[:, None]
        return points, np.concatenate([k + (0, 1, 2), k + (0, 2, 3)])


class Feet:
    """A first-person game's own player, jumping and climbing: see the module's doc. lift: how far off the floor a
    jump has you; landed: how hard you've just come down (m/s), or 0; climbing: whether it's this that moves you; way:
    the portal to the hub (andopy_gui.wayback.Way), by where you first step after reset(), or where way.at() puts it."""

    def __init__(self, view, solid, tall=1.6, gravity=9.8, hops=True):
        """solid(): what's to be climbed: a list of models (procibattle's), or (corners, triangles), or a block world
        (andopy_voxel.World); it's asked for when there's a headset. hops: False for a game that has jumps already."""
        self.view, self.solid, self.tall, self.gravity, self.hops = view, solid, tall, gravity, hops
        self.hop, self.world, self.climber, self.blocks, self.landed = Hop(gravity), None, None, None, 0.0
        self.jumped, self._safe, self.way = False, np.zeros(3), wayback.Way(view)

    lift = property(lambda self: self.hop.lift)
    climbing = property(lambda self: self.climber is not None and self.climber.off)
    held = property(lambda self: self.climber is not None and self.climber.held)

    def reset(self):
        """You're somewhere else: another level, say."""
        self._close()
        self.way.reset()

    def _close(self):
        if self.world is not None:
            self.world.close()
        self.world = self.climber = self.blocks = None
        self.hop = Hop(self.gravity)

    def _open(self):
        self.world = physics.World(gravity=(0.0, -self.gravity, 0.0), view=self.view)
        self.climber = Climber(self.world, None, self.tall, self.gravity)
        got = self.solid()
        if hasattr(got, "ids"):
            self.blocks = Blocks(self.world, got)
            return
        if isinstance(got, tuple):
            points, tris = got
        else:
            points = [np.array([t[0] + t[1] + t[2] for t in m.world_mesh().tris], float).reshape(-1, 3) for m in got]
            points = np.concatenate([np.zeros((0, 3)), *points])
            tris = np.arange(len(points)).reshape(-1, 3)
        if len(tris):
            self.world.fixed(physics.Mesh(points, tris))

    def step(self, dt, p, ahead=(0.0, 0.0, 1.0), want=(0.0, 0.0, 0.0), jump=False, floor=None, free=(True, True)):
        """dt seconds more. p: your feet, on the floor the game knows; ahead, want, free: as Climber.step has them;
        floor(p): how high the game's own floor is under p, or None. Your feet, if you're climbing or off the game's
        floor; or None: walk. jumped: whether you've just jumped."""
        if self.way.on and self.way.matrix is None:
            self.way.at(p, ahead, floor)
        at = self._step(dt, p, ahead, want, jump, floor, free)
        self.way.step(p if at is None else at, ahead)
        return at

    def _step(self, dt, p, ahead, want, jump, floor, free):
        from andopy_gui import vr
        stage = vr.stage(self.view)
        self.landed, self.jumped = 0.0, False
        if stage is None or not stage.world.want:
            if self.world is not None:
                self._close()
        elif self.world is None:
            self._open()
        at = None
        if self.world is not None:
            c, p = self.climber, np.array(p, float)
            c.floor = floor
            if not c.off:
                self._safe = p.copy()
            if self.blocks is not None:
                self.blocks.step(p)
            was = c.off
            at = c.step(dt, p + UP * self.lift, ahead, want, jump and (c.off or not self.hops), free)
            if at is not None and at[1] < self._safe[1] - 60.0:      # (there was nothing under that)
                c.drop()
                at = self._safe
            self.world.step(dt, (at if at is not None else p + UP * self.lift) + UP * self.tall)
            if at is not None:
                self.hop, self.landed = Hop(self.gravity), c.landed
                self.jumped = jump and was
                return at
        if self.hops:
            self.jumped = jump and self.hop.jump()
            self.hop.step(dt)
            self.landed = self.hop.fell if self.hop.landed else 0.0
        return None
