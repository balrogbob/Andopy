"""Hands in the backrooms: in a headset everything's done with them, and the buttons do it too for whoever would sooner.

    hands = Hands(game)                 # a backrooms_play.Wanders
    hands.step(dt)                      # each frame, before the run's own step
    hands.draw()                        # what they hold and what's worn, with the rest of the place

A squeeze takes hold of what's there and keeps it for as long as it's squeezed: a door's handle, a drawer, a lever, the
rim of a wheel (turn it like one), the rungs of a ladder (hand over hand). The torch hangs at the left hip and shines
from there; taken in a hand it shines where that points, and the trigger puts it on and off. Batteries, drinks and an
anchor are in pouches along the belt (andopy_gui.belt): the trigger uses what's in the hand, and a drink can go to the
mouth, batteries to the torch. Loose things are picked up and thrown; a note's read for as long as it's held. In deep
water both arms pull you along, and what's under the surface is swum through the way you look.
"""
import math

import numpy as np

from andopy_gui import belt
from andopy_gui.maker import backrooms
from procibattle import backrooms as B

NEAR = 0.17                                     # how near its handle a hand has to be
RUNG, SHOULDERS = 0.30, 0.42                    # how far up and down a ladder counts; how far to the side of it
MOUTH = 0.17
STROKE = 1.15                                   # how far a stroke carries one, times how far the hand has gone
TURNS = 1.25                                    # a wheel's
MODEL = np.diag([-1.0, 1.0, -1.0, 1.0])


class _Held:
    """What a hand has hold of. what: "spot" (a Use), "ladder", "loose", "note" or "torch"."""

    def __init__(self, what, use=None, **more):
        self.what, self.use = what, use
        self.__dict__.update(more)


class Hands:
    """See the module's doc."""

    def __init__(self, game):
        self.game = game
        self.reset()

    def reset(self):
        self.held, self.was, self.near = [None, None], [None, None], [None, None]
        self.belt, self.swum = None, 0.0

    # ------------------------------------------------------------------ where they are
    def frame(self, h):
        """A hand in the world: a 4x4 matrix, its fingers along -Z."""
        g = self.game
        turn = g.stage.world.origin[:3, :3]
        m = np.eye(4)
        m[:3, :3] = turn @ h.aim.R
        m[:3, 3] = self.base() + turn @ h.grip.p
        return m

    def base(self):
        """Where the game has the player's eyes (their head goes about from there)."""
        r = self.game.run
        return np.array((r.x, r.y + backrooms.TALL, r.z), float)

    def buzz(self, hard, seconds):
        s = self.game.stage
        for h in s.hands if s is not None else ():
            h.buzz(hard, seconds)

    def torch(self):
        """Where the torch shines from, and which way."""
        g = self.game
        for h, held in zip(g.stage.hands, self.held):
            if held is not None and held.what == "torch" and h.here:
                m = self.frame(h)
                return m[:3, 3] - m[:3, 2] * 0.14, -m[:3, 2]
        m = self._hip()
        way = -m[:3, 2] + (0.0, 0.10, 0.0)
        return m[:3, 3] + way * 0.12, way

    def _hip(self):
        """Where the torch hangs, in the world: -Z ahead."""
        g = self.game
        b, turn = self.belt, g.stage.world.origin[:3, :3]
        m = np.eye(4)
        if b is None:
            m[:3, :3], m[:3, 3] = turn, self.base() - (0, 0.62, 0) - turn[:, 0] * 0.2
            return m
        at = b.place("hip_left")
        m[:3, :3], m[:3, 3] = turn @ at[:3, :3], self.base() + turn @ at[:3, 3]
        return m

    # ------------------------------------------------------------------ each frame
    def step(self, dt):
        g, r = self.game, self.game.run
        s = g.stage
        if s is None or r.next is not None or r.state != "in" or g.dim > 0.8:
            self.held = [None, None]
            return
        self._wear()
        uses = r.usable(*(g.eyes()[[0, 2]]), 2.0) if r.hidden is None else []
        for i, h in enumerate(s.hands):
            if not h.here:
                self._drop(i, h, True)
                self.was[i] = None
                continue
            m = self.frame(h)
            if self.held[i] is not None:
                if "grip" in h.held:
                    self._hold(i, h, m, dt)
                else:
                    self._drop(i, h)
            elif not h.busy and not h.keeps and not (self.belt is not None and self.belt.takes(h) and
                                                     not self._by_hip(h)):
                self._reach(i, h, m, uses)
            if self.held[i] is not None:
                h.keeps, h.busy, h.shape = True, True, "hold"
                h.pressed.discard("grip")
            self.was[i] = m[:3, 3].copy()
        self._ladder()
        if r.swims:
            self._swim(dt)

    def _by_hip(self, h):
        m = self._hip()
        return float(np.linalg.norm(self.frame(h)[:3, 3] - m[:3, 3])) < 0.16

    def _reach(self, i, h, m, uses):
        """An empty hand: what it could take, and taking it."""
        r, p = self.game.run, m[:3, 3]
        if r.hidden is not None:
            if "grip" in h.pressed:                      # (a push at the door)
                r.hide(None)
                h.pressed.discard("grip")
            return
        torch = self._by_hip(h) and not any(q is not None and q.what == "torch" for q in self.held)
        best = None
        for u in uses:
            if u.kind == "bell":
                if np.linalg.norm(u.at + (0, 0.02, 0) - p) < 0.12 or np.linalg.norm(
                        u.at - (m @ (0.0, 0.0, -0.10, 1.0))[:3]) < 0.08:
                    h.buzz(0.6, 0.06)
                    r.turn(u, 1.0)
                    return
                continue
            far = self._far(u, p)
            if far is not None and (best is None or far < best[0]):
                best = far, u
        got = "torch" if torch and best is None else best[1].kind if best else None
        if got is not None and got != self.near[i]:
            h.buzz(0.12, 0.012)
        self.near[i] = got
        if "grip" not in h.pressed or got is None:
            return
        h.buzz(0.4, 0.03)
        if got == "torch":
            self.held[i] = _Held("torch")
            return
        u = best[1]
        if u.kind == "hatch":
            if r.may(u, True):
                self.held[i] = _Held("ladder", u, at=p[1])
        elif u.kind in ("ladder", "slide", "poolrooms"):
            r.press(u)
        elif u.kind == "loose":
            if r.take(u):
                self.held[i], r.hand = _Held("loose", which=r.hand), None
        elif u.kind == "note":
            if r.take(u):
                self.held[i] = _Held("note")
        elif u.kind in backrooms.TAKEN:
            r.take(u)
        elif u.kind in ("valve", "locker", "drawers") or r.may(u, True):
            f = backrooms.frame_of(r.world, u.chunk, u.spot)
            self.held[i] = _Held("spot", u, frame=f, angle=self._angle(f, p), k=r.k.get(u.id, 0.0))

    def _far(self, u, p):
        """How far off a hand is from taking hold of something, or None if it can't."""
        d = u.at - p
        far = float(np.linalg.norm(d))
        if u.kind == "valve":                            # (anywhere round its rim)
            return far if far < 0.28 else None
        if u.kind == "hatch":
            f = backrooms.frame_of(self.game.run.world, u.chunk, u.spot)
            q = f[:3, :3].T @ (p - f[:3, 3])
            ok = abs(q[0]) < SHOULDERS and -0.08 < q[2] < 0.40 and q[1] > 0.25
            return abs(float(q[2]) - 0.14) if ok else None
        if u.kind in ("poolrooms", "slide", "ladder"):
            return far if far < 0.45 else None
        most = 0.22 if u.kind in backrooms.TAKEN else NEAR
        return far if far < most else None

    @staticmethod
    def _angle(f, p):
        """How far round a wheel a hand is."""
        q = f[:3, :3].T @ (p - f[:3, 3])
        return math.atan2(q[1] - 1.12, q[0])

    def _hold(self, i, h, m, dt):
        """A hand that has hold of something."""
        r, held, p = self.game.run, self.held[i], m[:3, 3]
        if held.what == "torch":
            if "trigger" in h.pressed:
                r.switch()
                h.buzz(0.3, 0.02)
            h.pressed.discard("trigger")
        elif held.what == "note":
            self.game.note_t = max(self.game.note_t, 0.3)
        elif held.what == "spot":
            u = held.use
            if u.kind == "valve":
                a = self._angle(held.frame, p)
                by = math.remainder(held.angle - a, 2 * math.pi)     # (clockwise, as one looks at it)
                held.angle = a
                before = held.k
                held.k = max(0.0, min(1.0, held.k + by / (2 * math.pi * TURNS)))
                if held.k > r.k.get(u.id, 0.0):
                    r.turn(u, held.k)
                if int(before * 20) != int(held.k * 20):
                    h.buzz(0.25, 0.015)
            else:
                q = held.frame[:3, :3].T @ (p - held.frame[:3, 3])
                k = min((n / 50 for n in range(51)), key=lambda n: float(np.linalg.norm(r.handle(u.kind, n) - q)))
                k = max(held.k - 4.0 * dt, min(held.k + 4.0 * dt, k))
                if abs(k - held.k) > 1e-4:
                    if int(k * 8) != int(held.k * 8):
                        h.buzz(0.15, 0.012)
                    held.k = k
                    r.turn(u, k)
                if np.linalg.norm(r.handle(u.kind, held.k) - q) > 0.55:
                    self._drop(i, h)
                    return
            if r.k.get(u.id, 0.0) >= 1.0 and u.kind in backrooms.WORKS:
                h.buzz(0.8, 0.10)
                self.held[i] = None

    def _drop(self, i, h, gone=False):
        """A hand opens."""
        r, held = self.game.run, self.held[i]
        self.held[i] = None
        if held is None:
            return
        if held.what == "loose":
            speed = self.game.stage.world.origin[:3, :3] @ np.asarray(h.speed, float)
            r.hand = held.which
            p = self.frame(h)[:3, 3] if not gone else None
            if float(np.linalg.norm(speed)) > 1.0 and not gone:
                r.throw(p, speed * 1.35)
            else:
                r.put_down(p)
        elif held.what == "note":
            self.game.note_up = ""
        elif held.what == "spot" and held.use.kind == "locker" and held.k > 0.55:
            r.hide(held.use)

    def _ladder(self):
        """Hand over hand up to a hatch."""
        r, s = self.game.run, self.game.stage
        on = [i for i, q in enumerate(self.held) if q is not None and q.what == "ladder"]
        if not on:
            return
        up = []
        for i in on:
            up.append(self.held[i].at - self.frame(s.hands[i])[1, 3])
        by = max(up, key=abs)
        ground = r.world.floor(r.x, r.z)
        r.y, r.rise = max(ground, r.y + max(-0.2, min(0.2, by))), 0.0
        r.hanging = True
        top = r.world.top(r.x, r.z)
        if self.game.eyes()[1] > top - 0.30:
            for i in on:
                s.hands[i].buzz(0.7, 0.10)
            self.held = [None, None]
            r.turn(self._hatch(r), 1.0)

    @staticmethod
    def _hatch(r):
        return next(u for u in r.usable(r.x, r.z, 3.0) if u.kind == "hatch")

    def _swim(self, dt):
        """Arms that pull through the water: one goes the other way."""
        r, s = self.game.run, self.game.stage
        turn = s.world.origin[:3, :3]
        go = np.zeros(3)
        for i, h in enumerate(s.hands):
            if h.here and self.held[i] is None and self.frame(h)[1, 3] < r.level.water:
                v = turn @ np.asarray(h.speed, float)
                fast = float(np.linalg.norm(v))
                if fast > 0.45 and ("grip" in h.held or "trigger" in h.held or fast > 0.9):
                    go -= v * STROKE
        look = turn @ -s.head.R[:, 2]
        if go @ look < 0:                                # (the way back of a stroke doesn't undo it)
            go *= 0.12
        r.push = np.clip(r.push + go * dt * 2.2, -2.2, 2.2)
        self.swum += float(np.linalg.norm(go)) * dt
        if self.swum > 1.1:
            self.swum = 0.0
            self.game.play("swim_stroke", 0.4)

    # ------------------------------------------------------------------ what's worn
    def _wear(self):
        """What's in the bag hangs on the belt."""
        g, r = self.game, self.game.run
        b = self.belt = belt.of(g.view)
        if b is None:
            return
        for e in b.events:
            if e[0] == "use":
                self._used(e[3].key, e[1])
        for i, had in enumerate(b.held):                 # a drink goes to the mouth, and batteries to the torch
            if had is None:
                continue
            h, key = g.stage.hands[i], had[1].key
            done = False
            if key == "drink" and np.linalg.norm(h.grip.p - g.stage.head.p + (0, 0.07, 0)) < MOUTH:
                done = r.drink()
            elif key == "battery":
                other = self.held[1 - i]
                at = g.stage.hands[1 - i].grip.p
                if other is not None and other.what == "torch" and np.linalg.norm(at - h.grip.p) < 0.14:
                    done = r.reload()
            if done:
                h.buzz(0.6, 0.06)
                b.held[i] = None
                b._spent[i] = True
        worn = {}
        for at, key, says in (("pouch_1", "battery", "Batteries"), ("pouch_2", "drink", "A drink"),
                              ("pouch_4", "anchor", "An anchor")):
            if r.bag[key]:
                worn[at] = belt.Item(key, f"{says} ({r.bag[key]})" if r.bag[key] > 1 else says, "use")
        b.wear(**worn)

    def _used(self, key, i):
        g, r = self.game, self.game.run
        if key == "battery":
            r.reload() or g.say("The torch is all right.", 2.0)
        elif key == "drink":
            r.drink()
        elif key == "anchor":
            p = self.frame(g.stage.hands[i])[:3, 3]
            r.set_anchor(float(p[0]), float(p[2]))

    def draw(self):
        """What's worn and what's held."""
        g, place = self.game, B.shape.place
        s, r, p = g.stage, g.run, g.place
        held = [q.what if q is not None else None for q in self.held]
        for h, q in zip(s.hands, self.held):
            if q is None or not h.here:
                continue
            m = self.frame(h)
            if q.what == "torch":
                p.thing(g.mesh("torch"), m)
            elif q.what == "loose":
                p.thing(g.loose(q.which), m @ place((0, 0, -0.04)))
            elif q.what == "note":
                p.thing(g.mesh("note"), m @ place((0, 0.09, -0.06), 0, -0.5), glow=0.05)
        if "torch" not in held and r.hidden is None:
            p.thing(g.mesh("torch"), self._hip() @ place((0, 0, 0), 0, -0.25))
        if self.belt is not None:
            for item, m, hand in self.belt.shown():
                mesh = g.mesh(item.key)
                if mesh is not None:
                    small = 0.6 if item.key == "anchor" and hand is None else 1.0
                    p.thing(mesh, m @ MODEL @ np.diag([small, small, small, 1.0]))
