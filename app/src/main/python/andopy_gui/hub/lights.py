"""The lights on the hub's desk: under the keys, round the mouse's foot, and in the computer's tower. They all show the
same: a profile that moves, one of seven colours, or nothing. It's chosen on the hub's computer (app.py), and kept.

    lights = Lights()                         # as they were left
    lights.set("wave"), lights.set("cyan"), lights.set("off")
    how = lights.how(back)                    # for Glow.draw("lit" or "keys", ...): what they're like now
    case = Tower()
    case.solids(solid)                        # what of it is only lit by the room, into a geo.Solid
    case.glows(glow, back, lights)            # and what shines, with the glass over it
"""
import json
import math
import os
import time

import numpy as np

from andopy_gui import gamepad, scene
from andopy_gui.hub import house
from procibattle.hifi.geo import place

PROFILES = {"wave": "Rainbow wave", "cycle": "Colour cycle", "breathe": "Breathing", "aurora": "Aurora"}
COLOURS = {"red": (1.0, 0.07, 0.05), "amber": (1.0, 0.42, 0.03), "green": (0.10, 1.0, 0.16), "cyan": (0.05, 0.90, 1.0),
           "blue": (0.12, 0.26, 1.0), "violet": (0.62, 0.14, 1.0), "white": (1.0, 0.96, 0.90)}
CARD = "Inkel ARK"                                       # what's on the graphics card: a wink

TOP = 0.7575                                             # the desk's
AT, SIZE = (house.DESK[0] + 0.185, 0.74), (0.42, 0.46, 0.24)     # the tower's middle (x, z), and its size (x, y, z)
FAN, CARD_FAN = 0.062, 0.044                             # how big its fans are, from their middles
DARK, BODY = ("composite", (0.045, 0.05, 0.058)), ("composite", (0.085, 0.09, 0.10))
BOARD, STEEL = ("composite", (0.05, 0.12, 0.10)), ("paint", (0.62, 0.63, 0.66))


def _path():
    return os.path.join(os.path.dirname(gamepad._path()), "hub_lights.json")


class Lights:
    """now: a profile, a colour or "off"."""

    def __init__(self):
        self.now, self._since = "wave", time.perf_counter()
        try:
            with open(_path(), encoding="utf-8") as f:
                was = json.load(f)["now"]
            if was in PROFILES or was in COLOURS or was == "off":
                self.now = was
        except (OSError, ValueError, KeyError, TypeError):
            pass                                         # (there's none yet, or it's not ours)

    def set(self, now):
        if now not in PROFILES and now not in COLOURS and now != "off":
            raise ValueError(f"no such lights: {now!r}")
        self.now = now
        try:
            os.makedirs(os.path.dirname(_path()), exist_ok=True)
            with open(_path(), "w", encoding="utf-8") as f:
                json.dump({"now": now}, f)
        except OSError:
            pass                                         # (it's as it was, next time)

    @property
    def time(self):
        return time.perf_counter() - self._since

    def how(self, back):
        """back: from the house's axes to the picture's, as Desk.glows has it."""
        kind = 0 if self.now == "off" else 1 if self.now in COLOURS else 2 + list(PROFILES).index(self.now)
        desk = np.array((house.DESK[0], TOP, house.DESK[1]))
        return {"seed": float(kind), "time": self.time, "colour": COLOURS.get(self.now, (1.0, 1.0, 1.0)),
                "tint": tuple(-np.asarray(back)[:3, 3] - desk)}


def ring(inner, outer, sides=40, squash=1.0):
    """A flat ring that faces +z, for "lit"."""
    a = np.linspace(0, 2 * math.pi, sides + 1)
    pos = [(math.cos(t) * r * squash, math.sin(t) * r, 0.0) for t in a for r in (inner, outer)]
    idx = [i for k in range(sides) for i in (2 * k, 2 * k + 1, 2 * k + 3, 2 * k, 2 * k + 3, 2 * k + 2)]
    return scene.Mesh(pos, None, [(1.0, 1.0)] * len(pos), None, idx)


def blades(inner, outer, n):
    """A fan's, that face +z: brighter towards their ends."""
    pos, uv, idx = [], [], []
    for b in range(n):
        for i in range(6):
            t = i / 5
            r, turn = inner + (outer - inner) * t, 2 * math.pi * b / n + 0.55 * t
            for side in (-0.5, 0.5):
                a = turn + side * 2 * math.pi / n * 0.72
                pos.append((math.cos(a) * r, math.sin(a) * r, 0.0))
                uv.append((0.55, 0.10 + 0.40 * t))
            if i:
                k = len(pos) - 4
                idx += [k, k + 1, k + 3, k, k + 3, k + 2]
    return scene.Mesh(pos, None, uv, None, idx)


def strips(boxes):
    """Lit bars, one mesh: [(middle, size)]."""
    pos, idx = [], []
    for at, size in boxes:
        n = len(pos)
        pos += [tuple(at[k] + (i >> k & 1) * size[k] - size[k] / 2 for k in range(3)) for i in range(8)]
        idx += [n + i for q in ((0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5))
                for i in (q[0], q[1], q[2], q[0], q[2], q[3])]
    return scene.Mesh(pos, None, [(1.0, 1.0)] * len(pos), None, idx)


class Tower:
    """The computer itself, right of its screen: glass on both sides, three fans in front, and what's in it."""

    def __init__(self):
        self.parts = None
        (x, z), (long, _, wide) = AT, SIZE
        self.front, self.near = x - long / 2, z - wide / 2           # its front's x, and the side's z you see into
        self.fans = [(self.front - 0.0015, TOP + 0.022 + 0.0725 + 0.145 * i, z) for i in range(3)]
        self.card = (x + 0.02, TOP + 0.170, self.near + 0.075)       # the graphics card's middle
        self.spins = [(self.card[0] + s * 0.066, self.card[1] - 0.017, self.card[2] - 0.0225) for s in (-1, 1)]
        self.pump = (x + 0.02, TOP + 0.345, z + 0.045)
        self.sticks = [(x + 0.085 + 0.013 * i, TOP + 0.345, z + 0.062) for i in range(4)]

    def solids(self, s):
        (x, z), (long, high, wide) = AT, SIZE
        back, far = x + long / 2, z + wide / 2
        for q in (-1, 1):
            for p in (-1, 1):
                s.box((0.05, 0.012, 0.03), DARK, 0.003, (x + p * 0.15, TOP + 0.006, z + q * 0.09))
                s.box((0.012, high - 0.012, 0.012), BODY, 0.002,
                      (x + p * (long / 2 - 0.006), TOP + 0.012 + (high - 0.012) / 2, z + q * (wide / 2 - 0.006)))
            s.box((0.025, high - 0.03, 0.05), BODY, 0.003, (self.front + 0.0125, TOP + 0.012 + (high - 0.012) / 2,
                                                            z + q * (wide / 2 - 0.025)))
        s.box((long, 0.010, wide), BODY, 0.003, (x, TOP + 0.017, z))
        s.box((long, 0.010, wide), BODY, 0.003, (x, TOP + high - 0.005, z))
        s.box((0.006, high - 0.03, wide - 0.02), DARK, 0.0, (back - 0.004, TOP + 0.012 + (high - 0.012) / 2, z))
        for fx, fy, fz in self.fans:
            s.box((0.024, 0.142, 0.142), DARK, 0.004, (self.front + 0.0125, fy, fz))
        s.box((long - 0.04, 0.075, wide - 0.012), BODY, 0.003, (x + 0.012, TOP + 0.0595, z))     # (over the supply)
        s.box((0.31, 0.33, 0.004), BOARD, 0.0, (x + 0.03, TOP + 0.27, far - 0.016))
        for p, size in (((0.155, 0.355), (0.05, 0.13)), ((0.02, 0.425), (0.10, 0.022)), ((-0.05, 0.345), (0.022, 0.10)),
                        ((0.03, 0.225), (0.16, 0.030)), ((-0.07, 0.17), (0.07, 0.07))):          # its coolers
            s.box((*size, 0.016), STEEL, 0.003, (x + p[0], TOP + p[1], far - 0.025))
        for at in self.sticks:
            s.box((0.006, 0.105, 0.040), DARK, 0.001, at)
        s.lathe([(0.0, 0.0), (0.036, 0.0), (0.036, 0.040), (0.033, 0.043), (0.0, 0.043)], DARK, 32,
                place(self.pump) @ _toward_you(True))
        # two pipes from it, to over the fans
        for q in (0, 1):
            px, py, pz = self.pump
            y = py + 0.012 * q
            s.tube([(px - 0.03, y, pz), (px - 0.075, y + 0.02 + 0.008 * q, pz - 0.02),
                    (px - 0.12, y + 0.06, pz - 0.03),
                    (self.front + 0.03, y + 0.066, pz - 0.03)], 0.0065, ("rubber", (0.02, 0.02, 0.022)), 10)
        s.box((0.275, 0.128, 0.040), BODY, 0.007, self.card)
        s.box((0.262, 0.006, 0.043), STEEL, 0.001, (self.card[0], self.card[1] + 0.033, self.card[2]))
        s.box((0.006, 0.125, 0.036), STEEL, 0.001, (self.card[0] + 0.139, self.card[1], self.card[2]))

    def _make(self):
        from andopy_gui.hub import place as shown
        cx, cy, cz = self.card
        lit = [((x, y + 0.054, z - 0.004), (0.0066, 0.004, 0.036)) for x, y, z in self.sticks]
        lit += [((x, y, z - 0.0205), (0.0066, 0.108, 0.002)) for x, y, z in self.sticks]
        lit += [((cx, cy + 0.0645, cz - 0.012), (0.262, 0.0025, 0.004)),
                ((AT[0] + 0.012, TOP + 0.098, self.near + 0.008), (0.37, 0.002, 0.003))]
        name = scene.Texture(shown.lettered(CARD, 512, 64, (255, 255, 255), "rounded"), repeat=False)
        self.parts = {
            "ring": ring(FAN, FAN + 0.007), "blades": blades(0.020, FAN - 0.002, 9), "hub": ring(0.0, 0.007, 20),
            "small ring": ring(CARD_FAN, CARD_FAN + 0.0025), "small blades": blades(0.014, CARD_FAN - 0.001, 11),
            "pump": ring(0.026, 0.031), "strips": strips(lit), "name": shown.quad(0.192, 0.024, -0.012),
            "pane": shown.quad(SIZE[0] - 0.024, SIZE[1] - 0.036)}
        self.name = name

    def glows(self, glow, back, lights):
        if self.parts is None:
            self._make()
        P, how, t = self.parts, lights.how(back), lights.time

        def spin(angle):
            m = np.eye(4)
            m[0, 0] = m[1, 1] = math.cos(angle)
            m[1, 0] = math.sin(angle)
            m[0, 1] = -m[1, 0]
            return m
        glow.draw("lit", P["strips"], back, **how)
        glow.draw("lit", P["pump"], back @ place((self.pump[0], self.pump[1], self.pump[2] - 0.0436)) @ _toward_you(),
                  **how)
        for i, at in enumerate(self.fans):
            m = back @ place(at, yaw=-90.0)
            glow.draw("lit", P["ring"], m, **how)
            glow.draw("lit", P["hub"], m, **how)
            glow.draw("lit", P["blades"], m @ spin(-5.0 * t - i), clear=True, **how)
        for i, at in enumerate(self.spins):
            m = back @ place(at) @ _toward_you()
            glow.draw("lit", P["small ring"], m, **how)
            glow.draw("lit", P["small blades"], m @ spin(-4.0 * t - i), clear=True, **how)
        name = back @ place((self.card[0] - 0.040, self.card[1] + 0.049, self.card[2] - 0.0207)) @ _toward_you()
        glow.draw("name", P["name"], name, self.name, clear=True, **how)
        for z in sorted((self.near, self.near + SIZE[2]), key=lambda z: -abs(z + back[2, 3])):   # (the far one first)
            glow.draw("pane", P["pane"], back @ place((AT[0], TOP + 0.022, z)), clear=True)


def _toward_you(up=False):
    """From facing +z to facing -z, where whoever's at the desk looks into the tower from; up: from +y to it."""
    m = np.eye(4)
    if up:
        m[:3, 1], m[:3, 2] = (0, 0, -1), (0, 1, 0)
    else:
        m[0, 0] = m[2, 2] = -1.0
    return m
