"""Tests andopy_gui.afoot (jumping, and climbing with the hands of a headset that isn't there) in worlds of boxes.

Run: python tests/physics/test_afoot.py [test names]  (exits nonzero on failure; needs numpy and a C compiler)
"""
import math
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "games")]

import harness  # noqa: E402,F401  (nothing's drawn: it needs no display)
import numpy as np  # noqa: E402
from test_physics import P, failures, main  # noqa: E402  (it builds the library)
from andopy_gui import afoot  # noqa: E402

DT = 1 / 72


def check(name, cond, detail=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, detail)


class Pose:
    """As vr.Pose (which wants a display)."""

    def __init__(self, p=(0, 0, 0)):
        self.p, self.R = np.array(p, float), np.eye(3)

    matrix = property(lambda self: P.matrix(self.p))


class Hand:
    def __init__(self, side):
        self.side, self.here, self.busy, self.keeps, self.shape, self.at = side, False, False, False, "point", None
        self.grip, self.aim, self.held, self.pressed = Pose(), Pose(), set(), set()

    def buzz(self, *a):
        pass


class Body:
    """Somebody in a headset, in a World."""

    def __init__(self, w, p, floor=lambda p: 0.0, ahead=(0, 0, -1), **more):
        stage = types.SimpleNamespace(head=Pose())
        stage.world = types.SimpleNamespace(on=True, kind="inside", scale=1.0, origin=np.eye(4), armed=None)
        stage.hands = [Hand(k) for k in (0, 1)]
        stage.posture = types.SimpleNamespace(low=0.0, walls=lambda *a: None)
        stage.afar = types.SimpleNamespace(reach=lambda far: 0.0)       # (nothing's taken from afar here)
        for h in stage.hands:
            h.stage = stage
        self.w, self.stage, self.p, self.ahead = w, stage, np.array(p, float), np.array(ahead, float)
        w.view = types.SimpleNamespace(_vr=stage)
        self.climber = afoot.Climber(w, floor, **more)
        self.hands, self.grips, self.led = [np.array((s * 0.2, -0.4, -0.3)) for s in (-1, 1)], [False, False], 0
        self.go(0.05)

    eye = property(lambda self: self.p + (0, self.climber.tall, 0))

    def frame(self, want=(0, 0, 0), jump=False):
        for h, p, g in zip(self.stage.hands, self.hands, self.grips):
            was, h.here, h.grip = h.held, True, Pose(p)
            h.held = {"grip"} if g else set()
            h.pressed = h.held - was
        at = self.climber.step(DT, self.p, self.ahead, want, jump)
        if at is not None:
            self.p, self.led = at, self.led + 1
        else:
            self.p = self.p + np.array(want, float) * DT
        self.w.step(DT, self.eye)

    def go(self, seconds, **k):
        for _ in range(round(seconds / DT)):
            self.frame(**k)

    def put(self, side, place):
        """A hand to a place in the world."""
        self.hands[side] = np.array(place, float) - self.eye

    def pull(self, side, by, seconds=0.5):
        n = round(seconds / DT)
        for _ in range(n):
            self.hands[side] = self.hands[side] + np.array(by, float) / n
            self.frame()


def world(*boxes):
    w = P.World()
    w.fixed(P.Floor())
    for size, at in boxes:
        w.fixed(P.Box(size, at))
    return w


def test_hop():
    h, top, n = afoot.Hop(), 0.0, 0
    check("off it goes", h.jump())
    while not h.landed and n < 500:
        top, n = max(top, h.step(DT)), n + 1
        check("not twice", not h.jump() or h.landed)
    check("as high as it should", abs(top - 0.66) < 0.01, top)
    check("as long as it should", abs(n * DT - 2 * afoot.JUMP / 9.8) < 0.03, n * DT)
    h = afoot.Hop()
    h.jump()
    check("under a low roof", max(h.step(DT, 0.3) for _ in range(40)) == 0.3)
    check("and down again", h.lift == 0 and not h.rise)


def test_ledge():
    """Up on something higher than your head, hand over hand."""
    w = world(((3, 2.2, 2), (0, 1.1, -1.5)))             # its front at z -0.5, its top at 2.2
    b = Body(w, (0, 0, -0.1))
    check("the game walks", b.led == 0)
    b.put(0, (-0.2, 1.4, -0.47))
    b.grips[0] = True
    b.go(0.1)
    check("not a flat wall", not b.climber.off)
    b.grips[0] = False
    b.go(0.1)
    for i, x in ((0, -0.2), (1, 0.2)):
        b.put(i, (x, 2.23, -0.5))
        b.grips[i] = True
    b.go(0.1)
    check("both hands have it", all(h is not None for h in b.climber.holds), b.climber.holds)
    for _ in range(70):
        b.hands = [h - (0, 0.0135, 0) for h in b.hands]
        b.frame()
    check("up by your arms", abs(b.p[1] - 0.945) < 0.05, b.p)
    check("out of the wall", b.eye[2] > -0.42 or b.eye[1] > 2.2, b.eye)
    b.grips = [False, False]
    was = b.eye.copy()
    b.frame()
    check("no jolt", np.linalg.norm(b.eye - was) < 0.12, (b.eye, was))
    b.go(1.0)
    check("stood on it", abs(b.p[1] - 2.2) < 0.01 and b.p[2] < -0.5 and b.climber.on, b.p)
    b.go(0.5, want=(0, 0, -1.5))
    check("and walk there", b.p[2] < -1.2 and abs(b.p[1] - 2.2) < 0.01, b.p)
    b.go(1.5, want=(0, 0, 2.0))
    check("down again, and the game's", abs(b.p[1]) < 1e-6 and not b.climber.off, b.p)


def test_crouching():
    """Under a beam there's only room for somebody who's down low."""
    w = world(((3, 0.3, 3), (0, 1.35, -1.0)))            # from 1.2 to 1.5 m up
    b, under = Body(w, (0, 0, 2.0)), np.array((0.0, 0.02, -1.0))
    check("not standing", not b.climber._room(under))
    b.stage.posture.low = 0.7
    b.frame()
    check("but crouched", b.climber.low == 0.7 and b.climber._room(under))
    b.stage.posture.low = 9.0
    b.frame()
    check("nobody's flatter than that", abs(b.climber.low - (b.climber.tall - 0.6)) < 1e-9, b.climber.low)


def test_ladder():
    """Rungs, a wall behind them: one hand at a time."""
    rungs = [((0.5, 0.03, 0.03), (0, 0.3 * k, -0.5)) for k in range(1, 16)]
    w = world(((3, 4.5, 0.2), (0, 2.25, -0.75)), *rungs)
    b, side = Body(w, (0, 0, 0)), 0
    b.put(0, (-0.1, 1.5, -0.47))
    b.grips[0] = True
    b.go(0.1)
    check("on the ladder", b.climber.held)
    for _ in range(7):
        b.pull(side, (0, -0.3, 0), 0.3)
        up, side = b.climber.holds[side][1], 1 - side
        b.put(side, (0.1 * (2 * side - 1), up + 0.3, -0.47))
        b.grips[side] = True
        b.frame()
        b.grips[1 - side] = False
        b.go(0.05)
        check("the next rung", b.climber.holds[side] is not None, up)
    check("up it", 1.8 < b.p[1] < 2.4, b.p)
    b.grips = [False, False]
    b.go(0.25)
    check("and off it", b.climber.off and b.p[1] < 2.1 and b.climber.v[1] < -1, (b.p, b.climber.v))
    top = 0
    for _ in range(60):
        b.frame()
        top = max(top, b.climber.landed)
    check("to the floor", b.p[1] == 0 and not b.climber.off and 5 < top < 8, (b.p, top))


def test_leap():
    """What you pull with takes you on; and a jump lets go."""
    w = world(((3, 2.2, 2), (0, 1.1, -1.5)))
    b = Body(w, (0, 0, 0))
    b.put(0, (0, 2.0, -0.49))
    b.put(1, (0, 2.22, -0.49))
    b.grips[1] = True
    b.go(0.05)
    b.pull(1, (0, -0.5, 0), 0.15)
    b.grips[1] = False
    b.frame()
    check("flung up", 2.5 < b.climber.v[1] < 3.8, b.climber.v)
    b = Body(w, (0, 0, 0))
    b.put(1, (0, 2.22, -0.49))
    b.grips[1] = True
    b.go(0.05)
    b.frame(jump=True)
    check("a jump off it", not b.climber.held and b.climber.v[1] > 3.4, b.climber.v)


def test_what_it_wont():
    w = world(((2, 0.75, 0.8), (0, 0.375, -0.8)), ((6, 0.2, 6), (0, 2.6, 0)))
    cup = w.free(P.Ball(0.05), (0.3, 0.8, -0.6), 0.3)
    b = Body(w, (0, 0, -0.1))
    b.put(1, (0.3, 0.83, -0.55))
    b.grips[1] = True
    b.go(0.1)
    check("a cup's for picking up", not b.climber.off and w.hands[1].held is cup)
    b.grips[1] = False
    b.go(0.1)
    # a table: hold its edge and push yourself about; not through the floor, nor up through the ceiling
    b.put(0, (-0.5, 0.76, -0.42))
    b.grips[0] = True
    b.go(0.1)
    check("its edge will do", b.climber.held)
    b.pull(0, (0, 0.6, 0))
    check("not into the floor", b.p[1] > -1e-6, b.p)
    b.grips[0] = False
    b.go(0.1)
    b.put(0, (-0.5, 0.76, -0.42))
    b.grips[0] = True
    b.go(0.1)
    b.pull(0, (0, -1.6, 0), 1.0)
    check("nor through the ceiling", b.eye[1] < 2.5, b.eye)
    b.grips[0] = False
    b.go(1.5)
    check("back on something", b.climber.on and (abs(b.p[1]) < 1e-6 or abs(b.p[1] - 0.75) < 0.01), b.p)
    # through a wall, or with a hand that has something else to do
    w = world(((3, 3, 0.1), (0, 1.5, -0.35)), ((1, 0.1, 0.3), (0, 1.5, -0.7)))
    b = Body(w, (0, 0, 0))
    b.put(0, (0, 1.57, -0.54))
    b.grips[0] = True
    b.go(0.1)
    check("not through a wall", not b.climber.off)


def test_rock():
    """What isn't in the world, but the game says can be held; and the game's own floor under it."""
    slope = lambda p: max(0.0, -p[2] - 0.5) * 3.0                                      # noqa: E731
    w = P.World()
    b = Body(w, (0, 0, 0), slope, feel=lambda q: q[2] < -0.5 and abs(q[1] - slope(q)) < 0.3)
    b.put(0, (0, 1.5, -0.95))
    b.grips[0] = True
    b.go(0.1)
    check("rock", b.climber.held)
    b.pull(0, (0, -0.4, 0))
    check("up it", b.p[1] > 0.35, b.p)
    b.grips[0] = False
    b.go(1.5)
    check("and down", abs(b.p[1] - slope(b.p)) < 1e-6 and not b.climber.off and not math.isnan(b.p[0]), b.p)


if __name__ == "__main__":
    main([v for k, v in list(globals().items()) if k.startswith("test_")])
