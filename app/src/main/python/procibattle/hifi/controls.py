"""What hands take hold of, in high detail: for virtual reality, where the player's own hands fly the ship, and for any
cockpit seen from close by. A flight wheel, a car's round one ("rim") and what's round its driver (cabin()), a
throttle, buttons, switches, handles and small screens, the hands themselves in gloves, and the marks and window frames
that float in front of one.

    c = controls.make("wheel", "league")         # a Control: parts {name: Solid}, and how they move
    c.parts["wheel"].arrays()                    # for a renderer, as everything in hifi
    c.at({"turn": 0.4, "push": 0.05})            # {part: 4x4 matrix} for what it's been moved to
    c.grips                                      # where hands take hold: [(part, place, the way of the bar)]
    a = controls.hand("fist")                    # a right hand's arrays(); mirror x for the left

Units are metres, +Y up and +Z ahead, away from who's using it; a control stands at the origin, facing back to them.
Nothing on them is written: what a button does is for the game to say (a label of its own beside it).
"""
import functools
import math

import numpy as np

from .geo import Solid, place, sides
from .sculpt import Field

KINDS = ("wheel", "rim", "throttle", "stick", "button", "switch", "handle", "screen", "dial")
RIM, LOCK = 0.180, 1.9                                    # a car's wheel: from its middle to its rim, and each way
SHAPES = ("point", "fist", "open", "hold")               # hold: round a bar at the origin, along Y
MARKS = ("target", "place", "way", "danger", "goal")
TIP = (-0.021, 0.022, 0.109)                              # a pointing forefinger's end, from the middle of the fist
# what each people's controls are made of: body, dark, metal, grip, and what glows
STYLES = {
    "league": (("composite", (0.30, 0.32, 0.36)), ("rubber", (0.07, 0.07, 0.08)), ("metal", (0.62, 0.64, 0.68)),
               (0.25, 0.75, 1.0)),
    "aumbrel": (("paint", (0.62, 0.60, 0.55)), ("rubber", (0.11, 0.09, 0.08)), ("metal", (0.75, 0.62, 0.38)),
                (0.35, 1.0, 0.85)),
    "grown": (("shell", (0.30, 0.22, 0.24)), ("shell", (0.12, 0.10, 0.11)), ("shell", (0.55, 0.46, 0.34)),
              (0.55, 1.0, 0.30)),
    "cut": (("crystal", (0.36, 0.30, 0.52)), ("rubber", (0.09, 0.07, 0.12)), ("crystal", (0.66, 0.58, 0.85)),
            (0.75, 0.50, 1.0)),
    "engine": (("metal", (0.34, 0.34, 0.36)), ("rubber", (0.06, 0.06, 0.06)), ("metal", (0.56, 0.52, 0.48)),
               (1.0, 0.42, 0.18)),
    "patched": (("plating", (0.42, 0.34, 0.26)), ("cloth", (0.16, 0.12, 0.09)), ("metal", (0.58, 0.48, 0.36)),
                (1.0, 0.72, 0.25)),
    "elegant": (("paint", (0.86, 0.85, 0.83)), ("cloth", (0.30, 0.08, 0.12)), ("metal", (0.80, 0.68, 0.45)),
                (1.0, 0.85, 0.60)),
}


class Control:
    """One of them. parts: {name: Solid}, each about its own pivot; hung: {name: (parent or "", where its pivot is)};
    moves: {value: (part, "turn" or "slide", axis, least, most)}; grips: [(part, place, the way of what's held)];
    push: (part, place, radius) of what a finger presses, if it's that kind; shows: a screen's (part, 4x4 matrix of its
    middle, width, height), seen from its -Z."""

    def __init__(self, kind, style):
        self.kind, self.style = kind, style
        self.parts, self.hung, self.moves, self.grips = {}, {}, {}, []
        self.push = self.shows = None

    def add(self, name, solid, at=(0.0, 0.0, 0.0), on="", pitch=0.0):
        self.parts[name] = solid
        self.hung[name] = on, place(at, pitch=pitch)
        return solid

    def at(self, values=None):
        """{part: matrix} when each value (of moves) is so much, in radians or metres; what isn't given is at rest."""
        out = {}
        for name, (on, m) in self.hung.items():           # (what's hung on another comes after it)
            m = m.copy()
            for v, (part, how, axis, lo, hi) in self.moves.items():
                k = (values or {}).get(v)
                if part != name or k is None:
                    continue
                k = max(lo, min(hi, float(k)))
                m = m @ (_turn(axis, k) if how == "turn" else place(np.asarray(axis, float) * k))
            out[name] = out[on] @ m if on else m
        return out

    @property
    def triangles(self):
        return sum(len(s) for s in self.parts.values())


def _turn(axis, a):
    x, y, z = axis
    c, s, k = math.cos(a), math.sin(a), 1 - math.cos(a)
    m = np.eye(4)
    m[:3, :3] = [[c + x * x * k, x * y * k - z * s, x * z * k + y * s],
                 [y * x * k + z * s, c + y * y * k, y * z * k - x * s],
                 [z * x * k - y * s, z * y * k + x * s, c + z * z * k]]
    return m


# --------------------------------------------------------------------------- the controls

def _wheel(c, body, dark, metal, glow):
    """A flight wheel: a yoke with two upright grips, that turns, goes in and out, and shifts from side to side."""
    post = c.add("post", Solid())
    post.box((0.240, 0.088, 0.030), body, 0.010, (0, 0, 0.292))
    post.box((0.196, 0.030, 0.004), dark, 0.001, (0, 0, 0.276))                          # the slot it shifts along
    for x in (-1, 1):
        post.box((0.004, 0.052, 0.003), ("lit", glow, 0.5), 0, (x * 0.108, 0, 0.2765))
    k = c.add("carriage", Solid(), (0.0, 0.0, 0.0), "post")
    k.lathe([(0.044, 0.0), (0.044, 0.010), (0.034, 0.020), (0.034, 0.075), (0.026, 0.080)], dark, 24,
            place((0, 0, 0.276), pitch=-90))
    w = c.add("wheel", Solid(), (0.0, 0.0, 0.0), "carriage")
    w.lathe([(0.021, 0.0), (0.021, 0.27)], metal, 20)
    w.parts[-1] = _along_z(w.parts[-1])
    w.box((0.115, 0.080, 0.045), body, 0.014, (0, 0, 0.0), (0.86, 1.0))
    w.box((0.080, 0.046, 0.006), dark, 0.002, (0, 0.002, -0.0235))
    w.box((0.070, 0.036, 0.003), ("lit", tuple(0.10 * v for v in glow), 0.6), 0, (0, 0.002, -0.0275))
    w.tube([(-0.026, -0.006, -0.0295), (-0.010, 0.006, -0.0295), (0.004, 0.0, -0.0295), (0.026, 0.011, -0.0295)],
           0.0008, ("lit", glow, 1.2), 5)
    for x in (-1, 1):
        w.tube([(x * 0.045, -0.012, 0.002), (x * 0.085, -0.026, 0.0), (x * 0.125, -0.048, 0.0),
                (x * 0.150, -0.056, 0.0)], 0.0125, body, 14)
        g = [(x * 0.150, -0.062, 0.0), (x * 0.157, -0.030, -0.001), (x * 0.160, 0.010, -0.001),
             (x * 0.157, 0.050, 0.0), (x * 0.150, 0.078, 0.003)]
        w.tube(g, 0.0172, dark, 18)
        for k in (0.2, 0.4, 0.6):                        # where fingers sit
            p = np.array(g[1]) * (1 - k) + np.array(g[3]) * k
            w.lathe([(0.0176, -0.0035), (0.0192, 0.0), (0.0176, 0.0035)], dark, 18, place(p))
        w.ball(0.0185, body, g[0], 8, 14, (1, 0.55, 1))
        w.box((0.040, 0.026, 0.044), body, 0.010, (x * 0.150, 0.088, 0.002))
        w.box((0.012, 0.024, 0.012), metal, 0.004, (x * 0.154, 0.058, 0.0245))          # the trigger, behind
        for k, colour in ((-0.009, (1.0, 0.35, 0.22)), (0.009, glow)):                   # two for the thumb
            w.lathe([(0.0055, 0.0), (0.0055, 0.004), (0.004, 0.0055), (0.0, 0.0055)], ("lit", colour, 0.7), 14,
                    place((x * 0.150 + k, 0.101, -0.006)))
        c.grips.append(("wheel", (x * 0.159, 0.005, 0.0), (0.0, 1.0, 0.0)))
    c.moves = {"shift": ("carriage", "slide", (1.0, 0.0, 0.0), -0.05, 0.05),
               "push": ("wheel", "slide", (0.0, 0.0, 1.0), -0.07, 0.07),
               "turn": ("wheel", "turn", (0.0, 0.0, 1.0), -1.25, 1.25)}


def _rim(c, body, dark, metal, glow):
    """A car's steering wheel on its column, that turns about its Z: right is clockwise as its driver sees it."""
    post = c.add("post", Solid())
    post.lathe([(0.030, 0.0), (0.030, 0.10), (0.040, 0.12), (0.040, 0.26)], dark, 24, place((0, 0, 0.030), pitch=90))
    for x in (-1, 1):                                    # a stalk either side
        post.tube([(x * 0.03, 0.0, 0.085), (x * 0.09, 0.012, 0.080), (x * 0.150, 0.022, 0.070)],
                  [0.007, 0.0055, 0.0065], dark, 10)
    w = c.add("rim", Solid(), (0.0, 0.0, 0.0), "post")
    a = np.linspace(0, 2 * math.pi, 73)[:-1]
    path = np.stack([np.cos(a) * RIM, np.sin(a) * RIM, 0 * a], 1)
    w.tube(path, 0.0150, dark, 14, closed=True)
    for s in (0.0, math.pi):                             # thicker where hands go
        b = np.linspace(s - 0.42, s + 0.42, 15)
        w.tube(np.stack([np.cos(b) * RIM, np.sin(b) * RIM, 0 * b], 1),
               0.0150 + 0.0022 * np.cos(np.linspace(-1.45, 1.45, 15)), ("rubber", (0.11, 0.11, 0.12)), 14)
    b = np.linspace(math.pi / 2 - 0.05, math.pi / 2 + 0.05, 5)                       # which way's up
    w.tube(np.stack([np.cos(b) * RIM, np.sin(b) * RIM, 0 * b], 1), 0.0157, ("lit", glow, 0.6), 14)
    w.box((0.112, 0.078, 0.034), body, 0.014, (0, -0.004, 0.020), (0.86, 1.0))
    w.box((0.070, 0.044, 0.004), dark, 0.0015, (0, -0.002, 0.0015))
    w.box((0.026, 0.004, 0.002), ("lit", glow, 0.8), 0, (0, -0.002, -0.001))
    for s in (0.10, math.pi - 0.10, -math.pi / 2):       # three spokes, in towards the hub
        n = np.array([math.cos(s), math.sin(s), 0.0])
        out = np.array([-n[1], n[0], 0.0])
        for e in (-1, 1):
            w.tube([n * 0.038 + out * 0.014 * e + (0, 0, 0.022), n * 0.10 + out * 0.012 * e + (0, 0, 0.015),
                    n * (RIM - 0.006) + out * 0.009 * e], [0.0085, 0.0070, 0.0060], metal, 10)
        if n[1] > -0.5:                                  # with buttons for a thumb
            w.box((0.036, 0.030, 0.012), dark, 0.004, n * 0.105 + (0, 0, 0.006))
            for y in (-0.007, 0.007):
                w.box((0.020, 0.008, 0.004), ("lit", glow, 0.35), 0.0015, n * 0.105 + (0, y, -0.0015))
    for x in (-1, 1):
        c.grips.append(("rim", (x * RIM, 0.0, 0.0), (0.0, 1.0, 0.0)))
    c.moves = {"steer": ("rim", "turn", (0.0, 0.0, 1.0), -LOCK, LOCK)}


def _along_z(part):
    """What was made along +Y, along +Z."""
    pos, nor, *rest = part
    turn = place(pitch=90)[:3, :3]
    return (pos @ turn.T, nor @ turn.T, *rest)


def _throttle(c, body, dark, metal, glow):
    """A lever in a quadrant: ahead is more. A trigger and two buttons at either end, for whichever hand has it."""
    q = c.add("quadrant", Solid())
    q.box((0.110, 0.050, 0.230), body, 0.012, (0, -0.030, 0))
    q.box((0.020, 0.004, 0.190), dark, 0.001, (0, -0.0045, 0))
    for i in range(9):                                   # how far it is, by the notches beside it
        z = -0.08 + 0.02 * i
        q.box((0.014 if i % 4 else 0.022, 0.003, 0.0035), ("lit", glow if i > 4 else (0.8, 0.8, 0.85), 0.5), 0,
              (0.034, -0.0045, z))
    lever = c.add("lever", Solid(), (0.0, -0.075, 0.0), "quadrant")
    lever.box((0.011, 0.150, 0.026), metal, 0.003, (0, 0.085, 0))
    lever.lathe([(0.0, -0.052), (0.017, -0.050), (0.0205, -0.040), (0.0205, 0.040), (0.017, 0.050), (0.0, 0.052)], dark,
                20, place((0, 0.172, 0), roll=90))
    for x in (-1, 1):
        lever.lathe([(0.0208, -0.003), (0.0222, 0.0), (0.0208, 0.003)], metal, 20,
                    place((x * 0.046, 0.172, 0), roll=90))
        lever.box((0.024, 0.012, 0.012), metal, 0.004, (x * 0.034, 0.170, 0.0245))       # the trigger, ahead
        lever.box((0.026, 0.046, 0.044), body, 0.010, (x * 0.064, 0.174, 0.0))
        for y, colour in ((0.183, (1.0, 0.35, 0.22)), (0.165, glow)):                    # two for the thumb, behind
            lever.lathe([(0.0055, 0.0), (0.0055, 0.004), (0.004, 0.0055), (0.0, 0.0055)], ("lit", colour, 0.7), 14,
                        place((x * 0.064, y, -0.0215), pitch=-90))
    c.grips.append(("lever", (0.0, 0.172, 0.0), (1.0, 0.0, 0.0)))
    c.moves = {"throttle": ("lever", "turn", (1.0, 0.0, 0.0), -0.55, 0.55)}


def _stick(c, body, dark, metal, glow):
    base = c.add("base", Solid())
    base.lathe([(0.065, -0.03), (0.065, 0.0), (0.050, 0.012), (0.036, 0.016)], body, 28)
    base.lathe([(0.036, 0.012), (0.030, 0.024), (0.034, 0.034), (0.024, 0.044), (0.016, 0.052)], dark, 24)
    s = c.add("stick", Solid(), (0.0, 0.02, 0.0), "base")
    s.tube([(0, 0.02, 0), (0, 0.09, -0.004), (0, 0.13, -0.002)], 0.011, metal, 14)
    s.tube([(0, 0.120, -0.002), (0, 0.160, -0.004), (0, 0.205, 0.002), (0, 0.232, 0.010)], 0.0185, dark, 18)
    s.box((0.040, 0.034, 0.048), body, 0.012, (0, 0.243, 0.010))
    s.box((0.012, 0.028, 0.012), metal, 0.004, (0, 0.212, 0.030))
    for k, colour in ((-0.010, (1.0, 0.35, 0.22)), (0.010, glow)):
        s.lathe([(0.0055, 0.0), (0.0055, 0.004), (0.004, 0.0055), (0.0, 0.0055)], ("lit", colour, 0.7), 14,
                place((k, 0.259, 0.0)))
    c.grips.append(("stick", (0.0, 0.180, 0.0), (0.0, 1.0, 0.0)))
    c.moves = {"pitch": ("stick", "turn", (1.0, 0.0, 0.0), -0.4, 0.4), "roll": ("stick", "turn", (0.0, 0.0, 1.0), -0.4,
                                                                             0.4)}


def _button(c, body, dark, metal, glow):
    """One to press, on whatever's behind it (its face to -Z)."""
    b = c.add("rim", Solid())
    turned = place(pitch=-90)                            # its height goes to -Z
    b.lathe([(0.0195, 0.0), (0.0195, 0.005), (0.0170, 0.0075), (0.0145, 0.0075), (0.0145, 0.002)], metal, 28, turned)
    b.disc(0.0148, dark, (0, 0, -0.0022), (0, 0, -1), 28)
    cap = c.add("cap", Solid(), (0.0, 0.0, 0.0), "rim")
    cap.lathe([(0.0132, 0.002), (0.0132, 0.0105), (0.0115, 0.0130), (0.0, 0.0138)], ("lit", glow, 0.45), 28, turned)
    c.push = "cap", (0.0, 0.0, -0.0138), 0.0195
    c.moves = {"press": ("cap", "slide", (0.0, 0.0, 1.0), 0.0, 0.0065)}


def _switch(c, body, dark, metal, glow):
    """A toggle to flick up or down, on whatever's behind it, between two guards."""
    p = c.add("plate", Solid())
    p.box((0.034, 0.058, 0.006), body, 0.002, (0, 0, -0.003))
    p.lathe([(0.0085, 0.006), (0.0085, 0.012), (0.006, 0.014)], metal, 6, place(pitch=-90), 5.0)
    for x in (-0.0145, 0.0145):
        p.tube([(x, -0.022, -0.006), (x, -0.012, -0.026), (x, 0.012, -0.026), (x, 0.022, -0.006)], 0.0018, metal, 8)
    p.box((0.006, 0.006, 0.003), ("lit", glow, 1.0), 0, (0, 0.0235, -0.007))
    t = c.add("toggle", Solid(), (0.0, 0.0, -0.010), "plate")
    t.tube([(0, 0, 0), (0, 0, -0.016), (0, 0, -0.026)], [0.0030, 0.0036, 0.0048], metal, 12)
    t.ball(0.0050, metal, (0, 0, -0.026), 8, 12)
    c.push = "toggle", (0.0, 0.0, -0.030), 0.018
    c.moves = {"flick": ("toggle", "turn", (1.0, 0.0, 0.0), -0.42, 0.42)}


def _dial(c, body, dark, metal, glow):
    b = c.add("rim", Solid())
    turned = place(pitch=-90)
    b.lathe([(0.026, 0.0), (0.026, 0.003), (0.024, 0.004), (0.0, 0.004)], dark, 32, turned)
    for i in range(11):
        a = math.radians(-135 + 27 * i)
        b.box((0.0018, 0.005, 0.001), ("lit", glow, 0.7), 0, matrix=place((math.sin(a) * 0.0225, math.cos(a) * 0.0225,
                                                                          -0.0043), roll=-math.degrees(a)))
    k = c.add("knob", Solid(), (0.0, 0.0, 0.0), "rim")
    k.lathe([(0.0165, 0.004), (0.0165, 0.018), (0.0145, 0.020), (0.0, 0.020)], metal, 24, turned)
    k.box((0.0022, 0.013, 0.002), ("lit", (1.0, 1.0, 1.0), 0.8), 0, (0, 0.008, -0.0205))
    c.push = "knob", (0.0, 0.0, -0.020), 0.020
    c.moves = {"turn": ("knob", "turn", (0.0, 0.0, 1.0), -2.35, 2.35)}


def _handle(c, body, dark, metal, glow):
    """A bar to hold on by, along X."""
    s = c.add("handle", Solid())
    for x in (-0.085, 0.085):
        s.box((0.034, 0.046, 0.010), body, 0.003, (x, 0, -0.005))
        s.tube([(x, 0, -0.006), (x, 0, -0.034), (x * 0.90, 0, -0.050)], 0.0095, metal, 12)
    s.tube([(-0.078, 0, -0.050), (0.078, 0, -0.050)], 0.0105, metal, 14)
    s.tube([(-0.060, 0, -0.050), (0.060, 0, -0.050)], 0.0150, dark, 18)
    c.grips.append(("handle", (0.0, 0.0, -0.050), (1.0, 0.0, 0.0)))


def _screen(c, body, dark, metal, glow, wide=0.42, high=0.30):
    """A small screen on an arm that comes up from behind it. The game draws on it (shows says where)."""
    s = c.add("screen", Solid())
    s.box((wide + 0.030, high + 0.030, 0.018), body, 0.006, (0, 0, 0.011))
    s.box((wide + 0.006, high + 0.006, 0.004), dark, 0.001, (0, 0, 0.001))
    s.box((wide, high, 0.001), ("lit", tuple(0.03 * v for v in glow), 0.5), 0, (0, 0, -0.0012))
    s.box((wide * 0.30, 0.050, 0.030), body, 0.008, (0, -high * 0.15, 0.030))
    s.boxes([(x, -high / 2 - 0.009, 0.001) for x in (-0.02, 0.0, 0.02)], [(0.008, 0.004, 0.003)] * 3,
            ("lit", glow, 0.9), 0)
    s.tube([(0, -high * 0.15, 0.040), (0, -high * 0.2, 0.075), (0, -high * 0.45, 0.105),
            (0, -high * 0.5 - 0.10, 0.115)], 0.013, metal, 14)
    s.lathe([(0.030, 0.0), (0.030, 0.012), (0.016, 0.020)], dark, 20, place((0, -high * 0.5 - 0.112, 0.115)))
    c.shows = "screen", place((0.0, 0.0, -0.002)), wide, high


_MAKE = {"wheel": _wheel, "rim": _rim, "throttle": _throttle, "stick": _stick, "button": _button, "switch": _switch,
         "dial": _dial, "handle": _handle, "screen": _screen}


@functools.lru_cache(64)
def make(kind="wheel", style="league", glow=None, size=None):
    """One of KINDS, as one of STYLES makes them. glow: a colour of its own for what's lit (a button's cap). size: a
    screen's (width, height). Kept: don't change what it gives."""
    if kind not in _MAKE:
        raise ValueError(f"no control {kind!r}: use one of {', '.join(KINDS)}")
    body, dark, metal, lit = STYLES.get(style, STYLES["league"])
    c = Control(kind, style)
    more = {"wide": size[0], "high": size[1]} if kind == "screen" and size else {}
    _MAKE[kind](c, body, dark, metal, tuple(glow or lit), **more)
    return c


@functools.lru_cache(16)
def cabin(style="league", paint=(0.30, 0.34, 0.40), wide=1.44):
    """What's round a car's driver: arrays(), in metres from their eye. The wheel (make("rim")) goes at WHEEL_AT."""
    body, dark, metal, glow = STYLES.get(style, STYLES["league"])
    skin, soft, s, w = ("paint", tuple(paint)), ("cloth", (0.10, 0.10, 0.11)), Solid(), wide / 2
    s.box((wide, 0.13, 0.46), dark, 0.035, (0, -0.355, 0.86), (1.0, 0.82), (0, 0.03))       # the dash, and its top
    s.box((wide - 0.06, 0.30, 0.16), body, 0.030, (0, -0.55, 0.80))
    s.box((wide - 0.16, 0.012, 0.006), ("lit", glow, 0.45), 0.002, (0, -0.435, 0.652))
    s.box((0.40, 0.125, 0.15), dark, 0.035, (0, -0.265, 0.70), (0.90, 0.9))                  # the hood over the dials
    back = place((0, -0.268, 0.622), pitch=14)
    for x in (-0.085, 0.085):
        s.disc(0.050, ("lit", tuple(0.05 * v for v in glow), 0.5), (back @ (x, 0, -0.001, 1))[:3],
               (0, 0.24, -0.97), 32)
        for k in range(11):
            a = math.radians(-130 + 26 * k)
            s.box((0.003, 0.009, 0.001), ("lit", glow if k < 8 else (1.0, 0.35, 0.2), 0.9), 0,
                  (0, 0.042, -0.003), matrix=back @ place((x, 0, 0)) @ place(roll=math.degrees(a)))
    s.box((0.26, 0.11, 0.012), dark, 0.006, (-0.42, -0.355, 0.630))                          # a screen, and vents
    s.box((0.235, 0.088, 0.002), ("lit", tuple(0.06 * v for v in glow), 0.6), 0, (-0.42, -0.355, 0.622))
    for x in (0.50, -0.62):
        for k in range(4):
            s.box((0.12, 0.006, 0.02), metal, 0.002, (x, -0.325 - 0.017 * k, 0.632))
    for e in (-1, 1):
        s.tube([(e * w, -0.30, 1.06), (e * w * 0.97, -0.02, 0.80), (e * w * 0.90, 0.24, 0.44),
                (e * w * 0.84, 0.325, 0.10), (e * w * 0.84, 0.34, -0.50)], [0.040, 0.036, 0.034, 0.034, 0.034], skin,
               12)                                       # its posts
        s.box((0.09, 0.46, 1.50), skin, 0.030, (e * (w + 0.03), -0.54, 0.20))                # its doors
        s.box((0.05, 0.34, 1.20), soft, 0.020, (e * (w - 0.03), -0.58, 0.14))
        s.tube([(e * (w - 0.075), -0.50, 0.42), (e * (w - 0.10), -0.47, 0.30), (e * (w - 0.10), -0.47, 0.06),
                (e * (w - 0.075), -0.50, -0.06)], 0.016, metal, 10)
        s.tube([(e * w * 0.97, -0.30, -0.42), (e * w * 0.84, 0.34, -0.50)], 0.045, skin, 12)
    s.tube([(-w * 0.88, 0.262, 0.40), (0, 0.300, 0.46), (w * 0.88, 0.262, 0.40)], 0.034, skin, 12)     # over the glass
    s.box((wide * 0.86, 0.03, 0.92), soft, 0.012, (0, 0.372, -0.05))
    s.box((0.20, 0.055, 0.02), dark, 0.010, (-0.36, 0.205, 0.50), matrix=place(yaw=0.0))                # a mirror
    s.box((0.18, 0.040, 0.002), ("metal", (0.55, 0.60, 0.66)), 0, (-0.36, 0.205, 0.488))
    s.box((wide, 0.05, 1.9), soft, 0.010, (0, -1.16, 0.20))                                  # the floor, and a seat
    for e in (-1, 1):                                    # and shut all round: the car's own hull isn't for these eyes
        s.box((0.04, 0.50, 1.94), soft, 0.010, (e * (w - 0.01), -0.93, 0.20))
    s.box((wide, 0.80, 0.04), soft, 0.010, (0, -0.78, 1.10))
    s.box((wide, 0.86, 0.04), soft, 0.010, (0, -0.75, -0.74))
    s.box((0.52, 0.16, 0.54), soft, 0.05, (0, -0.86, 0.02))
    s.box((0.50, 0.70, 0.14), soft, 0.05, (0, -0.52, -0.30))
    s.box((0.20, 0.30, 0.90), body, 0.03, (-0.40, -0.98, 0.25))
    return s.arrays()


WHEEL_AT = place((0.0, -0.335, 0.455), pitch=24.0)         # where a driver has it, from their eye


# --------------------------------------------------------------------------- hands

_BAR = np.array([0.023, 0.0, 0.004])                      # the middle of what's held, from the hand's own


def _bones(shape):
    """A right hand's: [(finger's joints)], thumb's joints; +Z ahead, thumb up, its palm to +X. The middle of what it
    holds is the origin."""
    out = []
    for i in range(4):                                   # from the forefinger down
        y = 0.030 - 0.0200 * i
        long = (1.0, 1.08, 1.0, 0.82)[i]
        k = np.array([-0.020, y, 0.018 - 0.004 * abs(i - 1)])
        if shape == "point" and i == 0:
            joints = [k, (-0.013, 0.026, 0.060), (-0.006, 0.024, 0.086), (0.0, 0.022, 0.104)]
        elif shape == "open":
            s = 1.0 - 0.12 * i
            joints = [k, k + np.array([0.004, 0.004 * (1.5 - i), 0.043]) * long,
                      k + np.array([0.013, 0.006 * (1.5 - i), 0.068]) * long,
                      k + np.array([0.025, 0.007 * (1.5 - i), 0.086]) * long * max(0.9, s)]
        elif shape == "hold":                            # round a bar as thick as the grips here
            joints = [k, (0.007, k[1], 0.029), (0.041, k[1] - 0.001, 0.028), (0.053, k[1] - 0.002, 0.002)]
        else:                                            # shut, a finger's length from joint to joint
            f = 1.0
            joints = [k, k + np.array([0.006, 0.0, 0.034]) * long, k + np.array([0.034 * f, -0.001, 0.032]) * long,
                      k + np.array([0.040 * f, -0.002, 0.008]) * long]
        out.append([np.asarray(j, float) for j in joints])
    if shape == "open":
        thumb = [(-0.004, 0.028, -0.046), (0.014, 0.048, -0.020), (0.024, 0.060, 0.010), (0.028, 0.064, 0.032)]
    elif shape == "hold":
        thumb = [(-0.004, 0.028, -0.046), (0.016, 0.044, -0.026), (0.034, 0.045, -0.014), (0.050, 0.043, 0.001)]
    else:
        thumb = [(-0.004, 0.028, -0.046), (0.018, 0.044, -0.022), (0.026, 0.046, 0.006), (0.022, 0.043, 0.028)]
    return [[j - _BAR for j in f] for f in out], [np.asarray(j, float) - _BAR for j in thumb]


class Curl:
    """Bends a hand into its shape. A mesh can't tell two fingers apart (or a finger from the palm) where they're
    closer than it is fine: there it joins them with threads. So a hand is made with its fingers straight and spread,
    where nothing's near anything else, and then what's been made is bent.

        c = Curl(rows, thumb, thick)                     # the joints it's to have, and how thick each finger is
        m = field(c.rows, c.thumb).mesh(step)            # made straight,
        pos, nor = c.bend(m["pos"], m["nor"])            # and bent
    """
    WIDE = 0.0095                                        # how far from a joint it begins to turn

    def __init__(self, rows, thumb, thick, spread=0.2):
        self.wrist, n = np.array([-0.033, -0.004, -0.079]), len(rows)
        self.chains = [self._chain(j, (0.05, spread * ((n - 1) / 2 - i), 1.0), r, True)
                       for i, (j, r) in enumerate(zip(rows, thick))]
        self.chains.append(self._chain(thumb, (0.50, 0.55, 0.67), 0.0125, False))
        *self.rows, self.thumb = [c[0] for c in self.chains]

    @staticmethod
    def _chain(joints, way, thick, finger):
        joints = np.asarray(joints, float)
        steps = np.diff(joints, axis=0)
        long = np.linalg.norm(steps, axis=1)
        way = np.asarray(way, float) / np.linalg.norm(way)
        at = np.concatenate([[0.0], np.cumsum(long)])

        def frame(z):
            x = np.cross((0.0, 1.0, 0.0), z)
            x = x / np.linalg.norm(x)
            return np.stack([x, np.cross(z, x), z], 1)

        turns, now = [np.eye(3)], way
        for s, k in zip(steps, long):
            z = s / k
            if finger:                                   # (they bend about y: their soft side stays inside)
                turns.append(frame(z) @ frame(way).T)
            else:
                turns.append(_swing(np.cross(now, z), math.acos(max(-1.0, min(1.0, float(now @ z))))) @ turns[-1])
                now = z
        return list(joints[0] + at[:, None] * way), joints, at, way, turns, thick, 0.020 if not finger else None

    def bend(self, p, n):
        """Places (n, 3) and their normals, where they come to be."""
        far, moved, turned = [], [], []
        for k, (old, new, at, way, turns, thick, wide) in enumerate(self.chains):
            t = (p - old[0]) @ way
            d = np.linalg.norm(p - old[0] - np.clip(t, 0.0, at[3])[:, None] * way, axis=1) - thick
            if k < len(self.chains) - 1:                 # (what's in the palm goes with the finger it leads to)
                ray = old[0] - self.wrist
                s = np.clip((p - self.wrist) @ ray / (ray @ ray), 0.0, 1.0)
                d = np.minimum(d, np.linalg.norm(p - self.wrist - s[:, None] * ray, axis=1) - 0.0135)
            q, m = p.copy(), n.copy()
            for j in range(3):
                w = wide if wide and j == 0 else self.WIDE
                on = t > at[j] - w
                s = np.clip((t[on] - at[j]) / (2 * w) + 0.5, 0.0, 1.0)
                s = s * s * (3.0 - 2.0 * s)
                by = turns[j].T @ turns[j + 1]
                angle = math.acos(max(-1.0, min(1.0, (np.trace(by) - 1.0) / 2)))
                axis = np.array([by[2, 1] - by[1, 2], by[0, 2] - by[2, 0], by[1, 0] - by[0, 1]])
                axis = axis / max(float(np.linalg.norm(axis)), 1e-9)
                q[on] = new[j] + _about(axis, angle * s, p[on] - old[j]) @ turns[j].T
                m[on] = _about(axis, angle * s, n[on]) @ turns[j].T
            far.append(d)
            moved.append(q)
            turned.append(m)
        far = np.array(far)
        share = np.exp(-(far - far.min(0)) / 0.0015)
        share = (share / share.sum(0))[..., None]
        q, m = (np.array(moved) * share).sum(0), (np.array(turned) * share).sum(0)
        return q, m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)


def _about(axis, angle, v):
    """Vectors turned about an axis, each by its own angle."""
    c, s = np.cos(angle)[:, None], np.sin(angle)[:, None]
    return v * c + np.cross(axis, v) * s + (v @ axis)[:, None] * (1.0 - c) * axis


def _swing(axis, angle):
    k = float(np.linalg.norm(axis))
    return np.eye(3) if k < 1e-9 else _about(np.asarray(axis) / k, np.full(3, angle), np.eye(3)).T


def shade(f, p, n):
    """How open to the sky places on a Field are: less so in a crease, or where a finger lies on another."""
    out = np.ones(len(p))
    for r, k in ((0.004, 0.25), (0.02, 0.40), (0.06, 0.35)):
        out -= k * np.clip(1.0 - f(p + n * r) / r, 0.0, 1.0)
    return np.clip(out, 0.15, 1.0)


_THICK = (0.0098, 0.0101, 0.0096, 0.0086)


def _gloved(fingers, thumb, wrist, fat):
    """A gloved hand's Field."""
    f = Field()
    for i, j in enumerate(fingers):                      # the palm, a ray to each finger
        a = wrist + (0.0, 0.016 - 0.011 * i, 0.012)
        f.cone(a, j[0], 0.0150 * fat, 0.0128 * fat, melt=0.016)
    f.ball(np.array([-0.010, 0.0, -0.030]) - _BAR, np.array((0.016, 0.036, 0.038)) * fat, melt=0.016)
    f.cone(wrist, wrist + (0.0, -0.002, -0.05), 0.0265, 0.0300, melt=0.02, flat=(0.84, 1.0, 1.0))
    for i, j in enumerate(fingers):
        r = _THICK[i] * fat
        for a, b, k in zip(j[:-1], j[1:], (1.04, 0.98, 0.90)):
            f.cone(a, b, r * k, r * (k - 0.05), melt=0.0035)
            f.ball(b, r * k * 1.01, melt=0.003)
    for a, b, k in zip(thumb[:-1], thumb[1:], (0.0150, 0.0118, 0.0106)):
        f.cone(a, b, k * fat, k * 0.90 * fat, melt=0.007)
    return f


@functools.lru_cache(16)
def hand(shape="point", glove=(0.27, 0.29, 0.33), trim=(0.74, 0.76, 0.80), glow=(0.25, 0.75, 1.0), step=0.0024,
         joints=None, fat=1.0, sleeve=True, cloth="cloth"):
    """A right hand in a glove, as arrays(): one of SHAPES. Mirror x for a left one. glow: a light along its back, or
    None. step: how fine (metres); joints: its own, as hands.joints() gives them; fat: how thick; sleeve: with a
    piece of its arm; cloth: what it's made of. (hifi.hands has bare ones, and what people wear.)"""
    if joints is not None:
        fingers, thumb = [j for j, _ in joints[0]], joints[1]
    elif shape in SHAPES:
        fingers, thumb = _bones(shape)
    else:
        raise ValueError(f"no hand {shape!r}: use one of {', '.join(SHAPES)}")
    wrist = np.array([-0.010, -0.004, -0.078]) - _BAR
    curl = Curl(fingers, thumb, [r * fat for r in _THICK[:len(fingers)]])
    m, f = _gloved(curl.rows, curl.thumb, wrist, fat).mesh(step), _gloved(fingers, thumb, wrist, fat)
    v, n, idx = m["pos"], m["nor"], m["idx"]
    s = Solid()
    # gripping rubber where it holds, cloth over the back
    inner = np.clip(n[:, 0] * 2.0 + 0.2, 0.0, 1.0)[:, None]
    v, n, uv, idx, tint = sides(v, n, idx, np.asarray(glove) * (1.0 - 0.55 * inner))
    v, n = curl.bend(v, n)
    s.add(v, n, (cloth, glove), idx, uv, shade(f, v, n), tint)
    steel, dark = ("composite", trim), ("rubber", tuple(0.5 * c for c in glove))
    for i, j in enumerate(fingers):                      # a plate over each knuckle, and one on the finger behind it
        out = np.array([-1.0, 0.0, 0.0])
        for a, b, big in ((j[0], j[1], 0.0165 - 0.001 * i), (j[1], j[2], 0.0125 - 0.001 * i)):
            way = b - a
            back = out - way * (out @ way) / (way @ way)
            back = back / np.linalg.norm(back) if np.linalg.norm(back) > 0.15 else None
            if back is None:
                continue
            at = _onto(f, a + way * (0.10 if big > 0.0129 else 0.50), back)
            z = way / np.linalg.norm(way)
            m = np.eye(4)
            m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = np.cross(back, z), back, z, at
            s.box((big * 0.92, 0.0040, big * 1.15), steel, 0.0016, matrix=m, top=(0.7, 0.7))
    plate = place(_onto(f, np.array([-0.010, 0.0, -0.030]) - _BAR, (-1.0, 0.0, 0.0)), roll=90)
    s.box((0.044, 0.0075, 0.044), steel, 0.0022, matrix=plate, top=(0.82, 0.80))
    if glow:
        s.box((0.004, 0.0015, 0.030), ("lit", glow, 1.2), 0, (0.0, 0.0042, 0.0), matrix=plate)
    cuff = place(wrist + (0.0, -0.001, -0.018), pitch=-90)
    s.lathe([(0.0285, -0.004), (0.0325, 0.0), (0.0335, 0.010), (0.0345, 0.028), (0.0315, 0.034), (0.0300, 0.038)], dark,
            28, cuff, squash=(0.88, 1.0))
    s.lathe([(0.0338, 0.011), (0.0360, 0.013), (0.0366, 0.022), (0.0346, 0.025)], steel, 28, cuff, squash=(0.88, 1.0))
    if sleeve:
        s.lathe([(0.0310, 0.034), (0.0345, 0.060), (0.0365, 0.120), (0.0330, 0.121), (0.0, 0.121)],
                ("cloth", glove), 28, cuff, squash=(0.90, 1.0))
    return s.arrays()


def _onto(f, at, way):
    """Where one comes out of a Field, from a place inside it."""
    at, way = np.asarray(at, float), np.asarray(way, float)
    for _ in range(12):
        at = at - way * float(f(at[None])[0])
    return at


# --------------------------------------------------------------------------- what floats

def mark(kind="place", colour=(0.4, 0.85, 1.0), size=1.0):
    """A mark to float over a place or round a thing, about its middle, facing -Z: one of MARKS. It's lit by itself.
    A Solid, a metre or so across at size 1."""
    s, lit = Solid(), ("lit", tuple(colour), 1.6)
    if kind == "target":                                 # four corners round it
        for x in (-1, 1):
            for y in (-1, 1):
                s.box((0.16, 0.022, 0.022), lit, 0.004, (x * 0.42, y * 0.5, 0))
                s.box((0.022, 0.16, 0.022), lit, 0.004, (x * 0.5, y * 0.42, 0))
    elif kind == "place":                                # a stone, cut to a point, over a ring
        s.lathe([(0.0, -0.30), (0.13, 0.0), (0.0, 0.22)], lit, 6, place((0, 0.22, 0)), 5.0)
        s.lathe([(0.20, -0.010), (0.235, 0.0), (0.20, 0.010), (0.185, 0.0), (0.20, -0.010)], lit, 36,
                place((0, -0.12, 0)))
    elif kind == "way":                                  # chevrons that point up
        for i in range(3):
            y = -0.28 + 0.24 * i
            s.tube([(-0.26, y - 0.13, 0), (0, y + 0.09, 0), (0.26, y - 0.13, 0)], 0.024 + 0.006 * i, lit, 8,
                   smooth=False)
    elif kind == "danger":                               # a three-sided one, with a bar in it
        p = [(math.sin(a) * 0.5, math.cos(a) * 0.5, 0.0) for a in np.radians([0, 120, 240])]
        s.tube(p, 0.026, lit, 8, closed=True, smooth=False)
        s.tube([(0, 0.18, 0), (0, -0.04, 0)], 0.026, lit, 8)
        s.ball(0.032, lit, (0, -0.135, 0), 8, 12)
    elif kind == "goal":                                 # a ring round a star
        s.tube([(math.sin(a) * 0.46, math.cos(a) * 0.46, 0.0) for a in np.linspace(0, 2 * math.pi, 48, False)], 0.022,
               lit, 8, closed=True)
        s.lathe([(0.0, -0.20), (0.075, 0.0), (0.0, 0.20)], lit, 4, place(), 5.0)
        s.lathe([(0.0, -0.20), (0.075, 0.0), (0.0, 0.20)], lit, 4, place(roll=90), 5.0)
    else:
        raise ValueError(f"no mark {kind!r}: use one of {', '.join(MARKS)}")
    if size != 1.0:
        out = Solid()
        return out.merge(s, place(size=size))
    return s


def window(wide=1.0, high=0.7, colour=(0.4, 0.85, 1.0), bar=True):
    """The frame of a window that floats in the air, facing -Z: thin edges, bright corners and, under it, a bar to take
    hold of it by. The middle of what's shown in it is the origin."""
    s, dim, lit = Solid(), ("composite", (0.10, 0.12, 0.15)), ("lit", tuple(colour), 1.2)
    w, h, r = wide / 2 + 0.006, high / 2 + 0.006, 0.004
    s.boxes([(0, h, 0), (0, -h, 0), (-w, 0, 0), (w, 0, 0)],
            [(2 * w, r, r * 2), (2 * w, r, r * 2), (r, 2 * h, r * 2), (r, 2 * h, r * 2)], dim, 0.001)
    k = min(wide, high) * 0.10
    for x in (-1, 1):
        for y in (-1, 1):
            s.boxes([(x * (w - k / 2), y * h, 0), (x * w, y * (h - k / 2), 0)], [(k, r * 1.5, r * 2.6),
                                                                                 (r * 1.5, k, r * 2.6)], lit, 0.001)
    if bar:
        s.tube([(-wide * 0.14, -h - 0.030, 0), (wide * 0.14, -h - 0.030, 0)], 0.008, lit, 12)
    return s
