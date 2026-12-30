"""Getting about in a headset by pointing at where you want to be, for whoever gets ill from being moved by a stick.

It's one of the things a player likes or doesn't (vr.likes(); vr.keep(blink=True)), and it works in any game seen from
the player's own eyes, with nothing done for it. The left stick pushed ahead shows an arc from the left hand to a spot
on the ground; let go, and you're there. Pushed aside or back it's a step that way. The arc held up high goes nowhere.

It's still the game that walks you there, at its own pace, through its doors and up its stairs and no further than its
walls: what isn't shown is the going. The eyes stay where they are, and are somewhere further on a few times a second.

    camera.blinks = False                                  # while the stick isn't for walking (afloat, say)
"""
import math

import numpy as np

__all__ = ["Blink", "option", "wanted"]

SPEED, FALLS = 6.2, 9.8                                  # m/s the arc sets out at, and how it bends
STEP = 0.8                                               # metres, aside or back
EVERY = 0.30                                             # seconds from one place that's seen to the next
STUCK, LONG = 0.30, 6.0                                  # so long without getting nearer, or altogether: that's it
FAR = 1.5                                                # metres in a frame: that's no walking (a door, a new level)
ARC, NONE = (0.45, 0.85, 1.0, 1.0), (0.9, 0.35, 0.3, 1.0)


def wanted():
    from andopy_gui import vr
    return bool(vr.settings().get("blink"))


def option():
    """How the left stick moves the player, to choose, in an ImGui window (vr.likes() has it)."""
    from andopy_gui import imgui, vr
    imgui.text("The left stick moves you")
    for name, on in (("as you go", False), ("to where you point", True)):
        imgui.same_line()
        if imgui.radio_button(name, wanted() == on) and wanted() != on:
            vr.keep(blink=on)


class Blink:
    """A vr.Stage's. aims: the stick's ahead; arc: its points, from the seat; spot: where it ends, or None; goal: where
    the eyes are being walked to, in the axes the game's camera has its place in; dark: 0 to 1, for a moment each time
    that they're elsewhere."""

    def __init__(self, stage):
        self.stage = stage
        self.aims, self.arc, self.spot, self.goal, self.dark = False, (), None, None, 0.0
        self.walks = True                                # what the game's camera says (camera.blinks)
        self._really = self._seen = None                 # where the game has the eyes, and where they're shown
        self._since = self._still = self._long = 0.0
        self._best, self._ready = 0.0, True

    @property
    def on(self):
        """Whether the stick is for this now."""
        s = self.stage
        return wanted() and self.walks and s.posture.afoot and not s.world.sits and not s._menus and not s.lend and \
            not any(h.keeps and h.hangs for h in s.hands)

    # ------------------------------------------------------------------ the stick
    def stick(self, x, y):
        """What the game gets for the left stick at x (right) and y (ahead)."""
        far = math.hypot(x, y)
        if far < 0.35:
            if self.aims and self.spot is not None:
                self._go(self.spot - self.stage.head.p * (1, 0, 1))
            self.aims, self._ready = False, True
        elif self._ready and far > 0.6:
            self._ready = False
            if y > 0.5 * abs(x):
                self.aims = True
            else:
                yaw = math.atan2(self.stage.head.R[0, 2], self.stage.head.R[2, 2])
                way = np.array([x, 0.0, -y]) / far * STEP
                c, s = math.cos(yaw), math.sin(yaw)
                self._go(np.array([c * way[0] + s * way[2], 0.0, c * way[2] - s * way[0]]))
        return self._way()

    def _go(self, by):
        """Off to so far from the seat."""
        o = self.stage.world.origin
        up, by = o[:3, 1] / np.linalg.norm(o[:3, 1]), o[:3, :3] @ by
        self.goal = self.shown + self.stage.world.axes.T @ (by - up * float(up @ by))
        self._best, self._still, self._long = 1e9, 0.0, 0.0
        self.stage.hands[0].buzz(0.4, 0.03)

    def _way(self):
        """The stick that walks there, as the game's camera is turned."""
        w = self.stage.world
        if self.goal is None or self._really is None or w._raws is None:
            return 0.0, 0.0
        d = w.ground.T @ w.axes @ (self.goal - self._really)
        far, yaw = math.hypot(d[0], d[2]), math.radians(w._raws[0])
        k = min(1.0, max(0.35, far / 0.5)) / max(1e-6, far)
        ahead, right = (-math.sin(yaw), -math.cos(yaw)), (math.cos(yaw), -math.sin(yaw))
        return k * (d[0] * right[0] + d[2] * right[1]), k * (d[0] * ahead[0] + d[2] * ahead[1])

    # ------------------------------------------------------------------ a frame
    def step(self, dt):
        """The stage calls it, with the hands where they are now."""
        self.dark = max(0.0, self.dark - dt * 5.0)
        if not self.on:
            self.aims, self.goal, self._seen = False, None, None
            return
        if self.aims:
            self._aim()
        if self.goal is None or self._really is None:
            return
        w = self.stage.world
        d = w.ground.T @ w.axes @ (self.goal - self._really)
        far = math.hypot(d[0], d[2])
        self._long += dt
        self._still = 0.0 if far < self._best - 0.02 else self._still + dt
        if self._still == 0.0:
            self._best = far
        if far < 0.10 or self._still > STUCK or self._long > LONG:
            self.goal = None

    def _aim(self):
        """Where the arc goes, from the left hand (or the eyes, if it's busy)."""
        s = self.stage
        h = s.hands[0]
        p, way = (h.aim.p, h.aim.ahead) if h.here and not h.keeps else (s.head.p - (0, 0.2, 0), -s.head.R[:, 2])
        floor, v = -s.world.tall, np.asarray(way, float) * SPEED
        high = max(0.05, float(p[1]) - floor)
        t = (v[1] + math.sqrt(v[1] * v[1] + 2 * FALLS * high)) / FALLS
        at = np.linspace(0.0, t, 16)[:, None]
        self.arc = np.asarray(p, float) + v * at - np.array([0.0, FALLS / 2, 0.0]) * at * at
        self.spot = self.arc[-1] if way[1] < 0.8 else None

    @property
    def shown(self):
        """Where the eyes are shown."""
        return self._seen if self._seen is not None else self._really

    def seen(self, at):
        """The game's camera is at a place: how far from there the eyes are shown (a World asks, for its first)."""
        was, self._really = self._really, np.array(at, float)
        if self.goal is None and self._seen is None:
            return np.zeros(3)
        jumped = was is not None and np.linalg.norm(self._really - was) > FAR
        self._since += self.stage.took
        if self._seen is None or jumped or self.goal is None or self._since >= EVERY:
            if self._seen is not None and np.linalg.norm(self._seen - self._really) > 0.05:
                self.dark = 0.55
            self._since = 0.0
            self._seen = None if self.goal is None or jumped else self._really
            if jumped:
                self.goal = None
            return np.zeros(3)
        return self.stage.world.axes @ (self._seen - self._really)

    # ------------------------------------------------------------------ what's seen of it
    def draw(self, eye):
        s = self.stage
        if not s.world.on or not self.on:
            return
        from andopy_gui import vr
        if self.aims and len(self.arc):
            colour = ARC if self.spot is not None else NONE
            for p in self.arc[1:-1]:
                s.solid(eye, s._dot, vr.place(p) @ np.diag([0.022, 0.022, 0.022, 1.0]), colour, 0.0)
            if self.spot is not None:
                self._ring(eye, self.spot)
        if self.goal is not None:
            p = s.world.origin[:3, :3].T @ s.world.axes @ (self.goal - self.shown)
            self._ring(eye, p - (0.0, s.world.tall, 0.0))

    def _ring(self, eye, p):
        s = self.stage
        from andopy_gui import vr
        for wide, high, k in ((0.62, 0.012, 1.0), (0.46, 0.020, 0.25), (0.12, 0.028, 1.0)):
            s.solid(eye, s._dot, vr.place(p + (0.0, 0.01, 0.0)) @ np.diag([wide, high, wide, 1.0]),
                    (*(c * k for c in ARC[:3]), 1.0), 0.0)
