"""How the player holds themselves in a headset: crouching, leaning, and playing from a chair.

    from andopy_gui import posture
    posture.low(view)                    # metres the eyes are below where they'd be, standing up straight (0: none)
    posture.crouched(view)               # whether that's a crouch
    posture.head(view)                   # where the head is from the game's own eye, in the game's world: (x, y, z)
    posture.quiet(view)                  # 1, or less down low: for footsteps, and how near foes must be to notice

A game's camera stays where a standing player's eyes are: the view goes down and round corners by itself. These are
for its rules: who sees you, what hits you, what you fit under. All of them say 0 (or 1) in a seat, and seen from
outside. While crouched, the stick walks at half its speed.

On a screen there's a key for it, in a game that asks each frame:

    speed *= posture.keys(view, ctl, dt)                 # Ctrl held, or Z to go down and to get up; 1 in a headset
    eye = pos + (0, EYE - posture.sink(view), 0)         # how much lower to draw from: 0 in a headset (it does it)

Standing up, a crouch is a real one. Playing from a chair (vr.keep(seated=True), or the headset's own options), the
eyes are where a standing player's would be, however low the chair; pulling the right stick down crouches, and does
again to get up (or push it up). measure() takes the height the head's at now for standing up straight; the headset's
own recentring does too.

    posture.hold(view, 0.9)              # each frame there's no room to stand up: at least so low"""
import math

import numpy as np

CROUCH = 0.7                                             # m, how far down the stick takes you
DOWN, UP = 0.30, 0.20                                    # so low is a crouch; and it's one till you're this high again
SLOW, QUIET = 0.5, 0.5                                   # of the stick's speed, and of the noise, while crouched
SETTLE = 0.4                                             # s that the head's held to, for how high it is


class Posture:
    """A vr.Stage's. rest: how high (from the headset's own middle) the eyes are, standing up straight or sitting;
    low, crouched: see the module; dark: how far the head is into a wall, 0 to 1."""

    def __init__(self, stage):
        self.stage = stage
        self.rest, self.sunk, self.low, self.crouched, self.down = 0.0, 0.0, 0.0, False, False
        self.dark, self._wall, self._held, self._ready = 0.0, None, 0.0, True
        self._recentred, self._asked = None, None        # how often it was; [seconds left, heights] of a measure()
        self._seated = None

    @property
    def seated(self):
        from andopy_gui import vr
        return bool(vr.settings().get("seated"))

    def measure(self):
        """The way the player's head is now is up straight (or sitting up)."""
        self._asked = [SETTLE, []]
        self.down = False

    @property
    def afoot(self):
        """Whether it's a game seen from the player's own eyes, on their feet: there's something to crouch for."""
        s, w = self.stage, self.stage.world
        return w.on and w.kind == "inside" and s.holds is None and abs(w.scale - 1.0) < 0.01

    def step(self, c, dt):
        """A new frame of the headset's, c: how much higher the player is than the game is to know (metres)."""
        dt, real, seated = min(dt, 0.1), float(c.head[1]), self.seated
        if self._recentred is None:
            self._recentred = c.recentred
        if seated != self._seated or c.recentred != self._recentred:
            first, self._recentred = self._seated is None, c.recentred
            self._seated = seated
            if seated:
                self.measure()
            elif not first:                              # (it's the middle that's moved: that's where they stand)
                self.rest, self._asked, self.down = 0.0, None, False
        if self._asked is not None and c.draw:
            self._asked[0] -= dt
            self._asked[1].append(real)
            if self._asked[0] <= 0:
                last = self._asked[1][-max(1, len(self._asked[1]) // 2):]
                self.rest, self._asked = sorted(last)[len(last) // 2], None
        elif seated and not self.down and abs(real - self.rest) < 0.2:
            self.rest += (real - self.rest) * min(1.0, dt / 30.0)        # (one sinks into a chair)
        on = self.afoot
        self._toggle(c, on and seated and not self.stage.lend)
        want = CROUCH if self.down else 0.0
        if on and self._held:                            # there's a roof over them: down, whatever they do
            want = max(want, self._held - (0.0 if seated else max(0.0, self.rest - real)))
        self._held = 0.0
        self.sunk += max(-dt * 3.0, min(dt * 3.0, want - self.sunk))
        self.low = 0.0
        if on:
            self.low = self.sunk if seated else max(0.0, self.sunk + self.rest - real)
        self.crouched = self.low > (UP if self.crouched else DOWN)
        self.dark += ((self._wall or 0.0) - self.dark) * min(1.0, dt * 14)
        self._wall = None
        return self.rest + self.sunk

    def _toggle(self, c, on):
        x, y = c.hand[1].stick
        hands = self.stage.hands
        if not on:
            self.down, self._ready = False, abs(y) < 0.4
            return
        if abs(y) < 0.4:
            self._ready = True
        elif self._ready and abs(y) > 0.75 and abs(x) < 0.45 and c.hand[1].here:
            self._ready = False
            if any("menu" in h.held or h.hangs or h.steers for h in hands) or \
                    hands[1].on is not None or self.stage._menus:
                return                                   # (it's for something else; or they hang by a hand)
            was, self.down = self.down, y < 0 and not self.down
            if was != self.down:
                hands[1].buzz(0.3, 0.03)

    @property
    def pace(self):
        return SLOW if self.crouched else 1.0

    def walls(self, world, eye, turn, layers):
        """What of the player's head is in a wall: world is a physics.World, eye the game's own in it, and turn how
        the player's room is turned there. It gets dark in there."""
        by = turn @ self.stage.head.p
        up = turn[:, 1]
        high = float(by @ up)
        start, aside = eye + up * high, by - up * high
        far = float(np.linalg.norm(aside))
        self._wall = 0.0
        if far < 0.03:
            return
        got = world.ray(start, aside / far, far + 0.10, layers)
        if got is not None and got[0].mass == math.inf and got[1] > 1e-4:
            self._wall = min(1.0, max(0.0, (far + 0.10 - got[1]) / 0.12))


class Ducking:
    """A crouch by keys, for a player at a screen."""

    def __init__(self):
        self.low, self.crouched, self.down, self._held = 0.0, False, False, 0.0

    def step(self, ctl, dt, can=True, tap=False):
        if not can:
            self.down = False
        elif ctl.tap("z") or tap:
            self.down = not self.down
        want = CROUCH if can and (self.down or ctl.down("control_l", "control_r")) else 0.0
        want = max(want, self._held)
        self.low += max(-4.0 * dt, min(4.0 * dt, want - self.low))
        self.crouched = self.low > (UP if self.crouched else DOWN)
        self._held = 0.0


def keys(view, ctl, dt, can=True, tap=False):
    """Each frame of a game that's seen from the player's own eyes: they crouch while Ctrl's held (ctl: the
    controls.Controls), or from a Z till the next, or from one tap of the game's own button on a touch screen (tap: its
    pressed) till the next. can: False when there's nothing to crouch for (in a seat, say). How
    much of their speed they walk at. In a headset it's 1, and nothing: there the player crouches."""
    if getattr(view, "_vr", None) is not None:
        view._ducking = None
        return 1.0
    d = getattr(view, "_ducking", None)
    if d is None:
        d = view._ducking = Ducking()
    d.step(ctl, dt, can, tap)
    return SLOW if d.crouched else 1.0


def sink(view):
    """How much lower than a standing player's eyes the game is to draw from (metres): what keys() has made it."""
    d = _duck(view)
    return d.low if d is not None else 0.0


def _duck(view):
    return getattr(view, "_ducking", None) if getattr(view, "_vr", None) is None else None


def of(view):
    """The Posture of a view that's shown in a headset, or None."""
    s = getattr(view, "_vr", None)
    return s.posture if s is not None else None


def low(view):
    p = of(view) or _duck(view)
    return p.low if p is not None else 0.0


def crouched(view):
    p = of(view) or _duck(view)
    return p is not None and p.crouched


def quiet(view):
    return QUIET if crouched(view) else 1.0


def head(view):
    """Where the player's head is from the game's own eye, in the game's world."""
    p = of(view)
    if p is None:
        return np.array([0.0, -sink(view), 0.0])
    if not p.afoot:
        return np.zeros(3)
    return p.stage.world.origin[:3, :3] @ p.stage.head.p


def hold(view, much):
    """There's no room to stand up, this frame: the player's at least so far down (metres)."""
    p = of(view) or _duck(view)
    if p is not None:
        p._held = max(p._held, float(much))


def options():
    """Standing or sitting, to choose, in an ImGui window (vr.likes() has it)."""
    from andopy_gui import imgui, vr
    seated = bool(vr.settings().get("seated"))
    imgui.text("You play")
    for name, on in (("standing up", False), ("sitting down", True)):
        imgui.same_line()
        if imgui.radio_button(name, seated == on) and seated != on:
            vr.keep(seated=on)
    p = _now[0]
    if p is not None:
        imgui.same_line()
        if imgui.small_button("This is how high I am"):
            p.measure()
    if seated:
        imgui.text_disabled("Pull the right stick down to crouch, and again to get up")


_now = [None]                                            # the Posture of the stage there is
