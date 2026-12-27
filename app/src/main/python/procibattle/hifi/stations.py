"""Stations in high detail, in the six ways of building of hulls.STYLES, to fly into, dock with and walk about in.

    port = stations.make("port", style="league", seed=2)         # detail 1.0, 0.5, 0.2
    port.body, port.lights, port.docks, port.bays ...            # as a hulls.Ship has them, its middle at (0, 0, 0)
    inn = port.inside()                                          # a rooms.Interior, built: its halls and shops
    port.frame                                                   # the matrix from the Interior's axes to the station's

KINDS: outpost (about 260 m), refinery, port (900 m), factory (1000 m: a hall for each of four lines, and what feeds
them), yard (1400 m: ships are built there) and citadel (2200 m). Their
hangars open ahead (+Z); past the gate at the back is the hall, with everything else off it. The hangar's own floor is a
room of the Interior too ("bay"), so one can step out of a ship and walk straight in.
"""
import math

import numpy as np

from ..noise import rng_for
from .geo import Loft, Solid, place
from .hulls import STYLES, Ship
from .rooms import Interior

# how big, its hangar (wide, high, deep), and the panels' size
KINDS = {
    "outpost": (260.0, (84.0, 26.0, 70.0), 6.0), "refinery": (720.0, (110.0, 34.0, 90.0), 10.0),
    "port": (900.0, (190.0, 52.0, 120.0), 13.0), "yard": (1400.0, (170.0, 48.0, 110.0), 16.0),
    "citadel": (2200.0, (230.0, 64.0, 140.0), 24.0), "factory": (1000.0, (150.0, 44.0, 110.0), 13.0),
    "genome": (600.0, (120.0, 44.0, 110.0), 6.0)  # (hifi.arcology builds it, in its own way whatever the style)
}
GATE = 6.0, 4.6


class Station(Ship):
    """What make() gives (see the module doc)."""

    def __init__(self, kind, style, seed, detail):
        self.kind, self.style, self.seed, self.detail = kind, style, seed, detail
        self.long, self.bay, self.cell = KINDS[kind]
        self.look = STYLES[style]
        self.body, self.parts = Solid(), {}
        self.engines, self.guns, self.turrets, self.docks, self.bays, self.lights = [], [], [], [], [], []
        self.lofts, self.eye, self.foot = [], (0.0, 0.0, 0.0), 0.0
        self.rng = rng_for("hifi-station", kind, style, seed)
        self.macro = self.long / 40.0
        self._inside = None

    # its hulls: standing (their stations along +Y) or lying (along +Z)
    def tall(self, rows, at=(0.0, 0.0, 0.0), n=None, cell=None, main="main", windows=0.35, stripe=None, bits=1.0):
        """A hull that stands: rows of (y, radius) or (y, half width x, half width z), in metres."""
        k = n or self.look["n"]
        s = [(r[0], r[1], r[-1], r[-1], 0.0, k[0], k[1], 0.0) for r in rows]
        f = Loft(s, self.look["straight"] and len(rows) < 9, place(at, pitch=-90))
        self.lofts.append(f)
        self.body.merge(self.caps(f))
        self.clad(f, cell or self.cell, [(0, 1, 0, 1)], False, bits, main, windows=windows, stripe=stripe)
        return f

    def lying(self, rows, matrix=None, n=None, cell=None, mouth=False, main="main", windows=0.35, stripe=None):
        k = n or self.look["n"]
        f = Loft([(r[0], r[1], r[2], r[3] if len(r) > 3 else r[2], 0.0, k[0], k[1], 0.0) for r in rows],
                 self.look["straight"], matrix)
        self.lofts.append(f)
        self.body.merge(self.caps(f, mouth))
        self.clad(f, cell or self.cell, [(0, 1, 0, 1)], False, 1.0, main, windows=windows, stripe=stripe)
        return f

    def clad(self, f, cell, *a, **k):
        w = k.get("windows", 0.0)
        if w and self.look["windows"]:  # (windows on every side of these)
            keep, self.look = self.look, dict(self.look)
            try:
                return _all_round(self, f, cell, w, *a, **k)
            finally:
                self.look = keep
        return super().clad(f, cell, *a, **k)

    def ring(self, r, wide, high, y=0.0, spokes=6, n=None):
        """A wheel round its middle, on spokes."""
        s, k = self.body, self.look
        n = n or {"cut": 6, "engine": 8, "patched": 14}.get(self.style, 96 if self.detail > 0.4 else 40)
        flat = 5.0 if n < 20 else 30.0
        b = min(wide, high) * 0.18
        edge = [(r - wide / 2, y - high / 2 + b), (r - wide / 2 + b, y - high / 2), (r + wide / 2 - b, y - high / 2),
                (r + wide / 2, y - high / 2 + b), (r + wide / 2, y + high / 2 - b), (r + wide / 2 - b, y + high / 2),
                (r - wide / 2 + b, y + high / 2), (r - wide / 2, y + high / 2 - b), (r - wide / 2, y - high / 2 + b)]
        s.lathe(edge, self.of("main"), n, None, flat)
        for q, w in ((0.0, 0.34), (0.27, 0.10), (-0.27, 0.10)):
            if k["windows"]:
                s.lathe([(r + wide / 2 + 0.3, y + (q - w / 2) * high), (r + wide / 2 + 0.3, y + (q + w / 2) * high)],
                        ("windows", k["second"], 0.5), n)
            else:
                s.lathe([(r + wide / 2 + 0.3, y + (q - w / 6) * high), (r + wide / 2 + 0.3, y + (q + w / 6) * high)],
                        self.shine, n)
        s.lathe([(r + wide * 0.16, y + high / 2 + 0.4), (r - wide * 0.16, y + high / 2 + 0.4)], self.of("mark"), n)
        m = int(n * 1.5) if n > 20 else n * 4  # things all along it
        if self.detail > 0.4:
            t = (np.arange(m) + 0.5) / m * 2 * math.pi
            rng = self.rng
            pick = rng.random(m) < 0.6
            side = np.where(rng.random(m) < 0.5, 1.0, -1.0)
            size = rng.uniform(0.10, 0.34, (m, 3)) * (wide, high * 0.7, wide * 1.4)
            at = np.stack([np.sin(t) * r, y + side * (high / 2 + size[:, 1] * 0.3), np.cos(t) * r], -1)
            fr = np.stack([
                np.stack([np.sin(t), 0 * t, np.cos(t)], -1),
                np.stack([0 * t, 0 * t + 1, 0 * t], -1),
                np.stack([np.cos(t), 0 * t, -np.sin(t)], -1)
            ], 2)
            fr[:, :, 2] *= -1.0
            fr[:, :, 2] *= np.sign(np.linalg.det(fr))[:, None]
            for i, look in enumerate((self.of("second"), self.of("metal"), self.of("dark", "plating"))):
                w = pick & (np.arange(m) % 3 == i)
                s.boxes(at[w], size[w], look, wide * 0.01, frames=fr[w])
        for i in range(spokes):
            a = 2 * math.pi * (i + 0.5) / spokes
            m4 = place((0, y, 0), yaw=math.degrees(a))
            q = high * 0.22
            if self.style in ("league", "patched", "engine"):
                s.boxes([(x * q * 1.2, z * q * 1.2, r / 2) for x in (-1, 1) for z in (-1, 1)],
                        [(q * 0.4, q * 0.4, r)] * 4, self.of("metal"), q * 0.05, matrix=m4)
                c = max(3, int(r / (q * 5)))
                s.boxes([(0, 0, (j + 0.5) / c * r) for j in range(c)], [(q * 3.0, q * 3.0, q * 0.7)] * c,
                        self.of("second", "plating"), q * 0.1, matrix=m4)
            else:
                p = np.array([(0, 0, 0), (0, high * 0.35, r * 0.5), (0, 0, r)]) @ m4[:3, :3].T + m4[:3, 3]
                t = np.linspace(0, 1, 9)[:, None]
                p = (1 - t)**2 * p[0] + 2 * t * (1 - t) * p[1] + t**2 * p[2]
                s.tube(p, q * (1.2 - 0.6 * np.sin(t[:, 0] * math.pi)), self.of("second"),
                       6 if self.style == "cut" else 18)
            p = (math.sin(a) * (r + wide / 2), y, math.cos(a) * (r + wide / 2))
            self.light(p, k["glow"], 2.0 + 0.2 * i, r=max(0.8, self.long * 0.0018))
        self.wheels.append((r, wide, high, y))

    def holds(self, p, slack=0.0):
        p = np.asarray(p, float)
        out = super().holds(p, slack)
        for r, wide, high, y in self.wheels:
            q = np.hypot(p[..., 0], p[..., 2]) - r
            out |= (np.abs(q) < wide / 2 + slack) & (np.abs(p[..., 1] - y) < high / 2 + slack)
        return out

    def panels(self, at, wide, long, n=6):
        """Wings of cells that drink the light."""
        s = Solid()
        s.box((long, wide * 0.03, wide * 0.03), self.of("metal"), 0, (long / 2, 0, 0))
        for i in range(n):
            for z in (-1, 1):
                s.box((long / n * 0.9, wide * 0.008, wide * 0.44), ("crystal", (0.06, 0.10, 0.24)), wide * 0.002,
                      (long * (i + 0.5) / n, 0, z * wide * 0.25))
                s.box((long / n * 0.94, wide * 0.006, wide * 0.47), self.of("metal"), 0,
                      (long * (i + 0.5) / n, -wide * 0.006, z * wide * 0.25))
        self.body.merge(s, place(at))
        self.body.merge(s, np.diag([-1.0, 1.0, 1.0, 1.0]) @ place(at))

    # ------------------------------------------------------------------ inside
    def inside(self):
        """Its Interior, built the first time it's asked for."""
        if self._inside is None:
            self._inside = _inside(self)
        return self._inside


def _all_round(s, f, cell, w, ranges=None, mirror=True, bits=1.0, main="main", second="second", windows=0.0,
               stripe=None):
    from .geo import skin
    rng = s.rng
    big = cell * s.look["plates"]
    mix = s.look.get("mix", 0.07)
    looks = [(0.97 - mix, s.of(main)), (mix, s.of(second)), (0.03, s.of("metal"))]
    if s.style == "patched":
        looks = [(0.40, s.of("main")), (0.24, s.of("second")), (0.12, ("paint", (0.36, 0.38, 0.40))),
                 (0.12, s.of("metal")), (0.12, s.of("dark", "plating"))]

    def pick(u, v, n, r):
        if stripe and stripe[0] < u < stripe[1]:
            return s.of("mark")
        # decks of windows, one in every few, rather than here and there
        deck = int(u * 26) % 4 == 1 or int(u * 26) % 9 == 6
        return ("windows", s.look["second"], 0.4) if deck and r < w * 2.2 else None

    plates = skin(s.body, f, looks, big, cell * 0.045 * s.look["high"], cell * 0.018, cell * 0.022, rng,
                  s.of("dark", "plating"), ranges, mirror, s.detail, pick)
    if s.detail > 0.45:
        s.bits(plates, cell, s.look["bits"] * bits * 0.8, mirror)
    return plates


def _dock_block(s, z0, y=0.0, face=1.35):
    """The block with the hangar in its face: from z0 to the mouth, a bay's depth and more ahead of it."""
    w, h, d = s.bay
    end = z0 + d + 14.0
    n = s.look["n"]
    n = n if n[0] > 3 else (max(n[0], 2.6), ) * 2
    k = face * (1.0 if n[0] > 3 else 1.22)
    f = s.lying([(z0 - h * 0.4, w * 0.5, h * 0.7), (z0 + 6, w * 0.5 * k, h * 0.5 * k * 1.35),
                 (end - 5, w * 0.5 * k, h * 0.5 * k * 1.35), (end, w * 0.5 * k * 0.97, h * 0.5 * k * 1.28)],
                place((0, y, 0)), n, mouth=True, stripe=(0.86, 0.92))
    v = np.linspace(0, 1, 65)
    edge = f.at(np.ones(65), v)
    way = edge - (0, y, end)
    way /= np.maximum(np.maximum(np.abs(way[:, :1]) / (w / 2), np.abs(way[:, 1:2]) / (h / 2)), 1e-9)
    s.body.grid(np.stack([edge, way * (1, 1, 0) + (0, y, end)]), s.of("second"), nor=np.broadcast_to((0.0, 0.0, 1.0),
                                                                                                     (2, 65, 3)))
    big = [(x * w, -d * q, size)
           for x, q, size in ((-0.26, 0.42, min(d * 0.68, w * 0.44)), (0.26, 0.42, min(d * 0.68, w * 0.44)))]
    small = min(20.0, w / 6)
    small_ = [((i - 1.5) * w * 0.235, -d + small * 0.62, small) for i in range(4)
              if abs(i - 1.5) > 0 and abs((i - 1.5) * w * 0.235) > 6 + small / 2]
    first = len(s.body.parts)
    s.hangar((0, y, end), (0, 0, 1), s.bay, s.cell, big + small_, GATE)
    s.keep = first, len(s.body.parts)
    s.floor = y - h / 2
    s.frame = place((0, s.floor, end))
    for x in (-1, 1):  # the way in, lit
        for i in range(5):
            p = (x * w * 0.5 * (1.0 + 0.10 * i), y - h * 0.5, end + 18.0 + 22.0 * i)
            s.body.box((1.2, 1.2, 5.0), s.of("metal"), 0.2, p)
            s.light((p[0], p[1] + 1.4, p[2]), (0.2, 1.0, 0.4) if x > 0 else (1.0, 0.2, 0.1), 0.8 + 0.1 * i, r=0.9)
    return end


def _arms(s, y, r, n):
    """Arms for what's too big to come in: each ends in an airlock."""
    for i in range(n):
        a = math.radians(90 + 180 * (i % 2)) + (i // 2) * 0.55 * (1 if i % 2 else -1) * (-1)**(i // 2)
        w = np.array([math.sin(a), 0.0, math.cos(a)])
        p, q = w * r * 0.35 + (0, y, 0), w * r + (0, y, 0)
        t = s.long * 0.006 + 2.0
        s.body.tube([p, q], t, s.of("second"), 6 if s.style == "cut" else 20)
        for j in range(1, 7):
            c = p + (q - p) * j / 7
            s.body.boxes([c], [(t * 2.5, t * 2.5, t * 0.8)], s.of("metal"), t * 0.1, frames=np.array([_frame(w)]))
        s.airlock(tuple(q), tuple(w), 3.2)
        s.light(tuple(q + (0, t * 1.4, 0)), (1.0, 0.75, 0.2), 1.0, r=1.0)


def _frame(w):
    x = np.cross((0.0, 1.0, 0.0), w)
    x /= np.linalg.norm(x)
    return np.stack([x, np.cross(w, x), w], 1)


def _build(s):
    L, k, rng, cell = s.long, s.kind, s.rng, s.cell
    s.wheels = []
    w, h, d = s.bay
    core = max(w * 0.42, L * 0.085)
    z0 = core * 0.55
    end = _dock_block(s, z0)
    top = {"outpost": 0.34, "refinery": 0.26, "port": 0.42, "yard": 0.30, "citadel": 0.40, "factory": 0.24}[k] * L
    low = top * float(rng.uniform(0.7, 0.95))
    style = s.style
    if style == "aumbrel":
        s.tall([(-low, core * 0.05), (-low * 0.6, core * 0.30), (-h, core * 0.95), (h, core * 1.0),
                (top * 0.45, core * 0.42), (top * 0.8, core * 0.16), (top, core * 0.02)], stripe=(0.62, 0.66))
        for i in range(5 if k != "outpost" else 3):  # petals that close over it
            a = 2 * math.pi * (i + 0.5) / (5 if k != "outpost" else 3) + math.pi
            m = place(yaw=math.degrees(a)) @ place(pitch=-90)
            r = core * 1.5
            f = Loft([(-low * 0.55, r * 0.05, r * 0.02, r * 0.02, -r * 0.7, 2, 2, 0),
                      (-low * 0.2, r * 0.34, r * 0.05, r * 0.05, -r * 1.25, 2, 2, 0),
                      (top * 0.25, r * 0.42, r * 0.06, r * 0.05, -r * 1.55, 2, 2, 0),
                      (top * 0.7, r * 0.22, r * 0.04, r * 0.03, -r * 1.2, 2, 2, 0),
                      (top * 0.98, r * 0.02, r * 0.01, r * 0.01, -r * 0.65, 2, 2, 0)], False, m)
            if abs(math.degrees(a) % 360) < 30 or abs(math.degrees(a) % 360 - 360) < 30:
                continue
            s.lofts.append(f)
            s.clad(f, cell, [(0, 1, 0, 1)], False, 0.4, windows=0.2)
    elif style == "grown":
        s.tall([(-low, core * 0.10), (-low * 0.55, core * 0.42), (-h, core * 1.10), (h * 0.6, core * 1.25),
                (top * 0.35, core * 0.80), (top * 0.55, core * 0.86), (top * 0.8, core * 0.4), (top, core * 0.06)])
        n = 9
        for i in range(n):
            a = 2 * math.pi * (i + 0.5) / n
            if math.cos(a) > 0.75:
                continue
            o = np.array([math.sin(a), 0, math.cos(a)])
            t = np.linspace(0, 1, 15)[:, None]
            r = L * float(rng.uniform(0.22, 0.34))
            p = o * (core * 0.8 + r * np.sin(t * 1.9)) + np.array(
                [0, 1, 0]) * (-h * 0.3 - low * 0.9 * t**1.6 + top * 0.25 * np.sin(t * 5 + i))
            s.body.tube(p, core * 0.20 * (1.05 - t[:, 0]), s.of("second"), 16)
            s.light(tuple(p[-1]), s.look["glow"], 1.5 + 0.2 * i, r=L * 0.003)
        for y in np.linspace(-low * 0.4, top * 0.7, 9):
            r = core * 1.35 * math.cos((y / (top * 1.05)) * 1.3)**0.6
            a = np.linspace(0.75, 2 * math.pi - 0.75, 40)
            s.body.tube(np.stack([np.sin(a) * r, np.full(40, y), np.cos(a) * r], -1), core * 0.035,
                        s.of("mark", "shell"), 10)
    elif style == "cut":
        s.tall([(-low, 1.0), (-h, core * 0.95), (h, core * 1.05), (top, 1.0)], n=(1.1, 1.1), stripe=(0.45, 0.48))
        for i in range({"outpost": 6, "citadel": 16}.get(k, 11)):
            a = 2 * math.pi * i * 0.381966 + 0.8
            if math.cos(a) > 0.6:
                a += math.pi
            r, hh = L * float(rng.uniform(0.14, 0.32)), top * float(rng.uniform(0.35, 0.8))
            o = np.array([math.sin(a) * r, float(rng.uniform(-0.3, 0.3)) * top, math.cos(a) * r])
            q = core * float(rng.uniform(0.18, 0.42))
            s.tall([(-hh * 0.8, 0.5), (0, q), (hh, 0.5)], tuple(o), (1.1, 1.1), main="main" if i % 2 else "second",
                   windows=0)
            s.body.tube([o * 0.35 * (1, 0.6, 1), o * (0.97, 1, 0.97)], q * 0.07, s.shine, 6)
    elif style == "engine":
        b = core * 1.05
        s.tall([(-low * 0.55, b * 0.8), (-low * 0.5, b), (top * 0.4, b), (top * 0.45, b * 0.8)], n=(9, 9),
               stripe=(0.80, 0.84))
        for y in (-1, 1):
            for i in range(4):
                a = math.radians(45 + 90 * i)
                o = np.array([math.sin(a) * L * 0.20, y * top * 0.42, math.cos(a) * L * 0.20 - core * 0.6])
                q = b * 0.45
                s.tall([(-q, q), (q, q)], tuple(o), (9, 9), main="second")
                for e in (-0.3, 0.3):
                    s.body.tube([(math.sin(a) * b * 0.7 + e * q, o[1] * 0.75, math.cos(a) * b * 0.7),
                                 (o[0] * 0.95 + e * q, o[1], o[2] * 0.95)], q * 0.14, s.of("metal"), 8)
        s.tall([(top * 0.45, b * 0.3), (top, b * 0.12)], n=(9, 9), main="dark")
    else:  # league and patched: a spindle and its wheels
        s.tall([(-low, core * 0.18), (-low * 0.93, core * 0.34), (-low * 0.6, core * 0.42), (-low * 0.5, core * 0.74),
                (-h * 0.9, core * 0.95), (h * 0.9, core), (top * 0.42, core * 0.72), (top * 0.5, core * 0.46),
                (top * 0.8, core * 0.36), (top * 0.86, core * 0.52), (top * 0.94, core * 0.5), (top, core * 0.2)],
               n=(2, 2), stripe=(0.74, 0.77))
        if style == "patched":  # and whatever else has been tied on
            for i in range(9):
                a = float(rng.uniform(0.9, 5.4))
                o = np.array([math.sin(a), 0, math.cos(a)]) * core * float(rng.uniform(1.2, 1.9)) + (
                    0, float(rng.uniform(-0.7, 0.8)) * low, 0)
                q = core * rng.uniform(0.16, 0.42, 2)
                s.lying([(-q[1] * 1.8, q[0] * 0.8, q[0] * 0.8), (-q[1] * 1.5, q[0], q[0]), (q[1] * 1.5, q[0], q[0]),
                         (q[1] * 1.8, q[0] * 0.7, q[0] * 0.7)],
                        place(o, yaw=float(rng.uniform(0, 360)), pitch=float(rng.uniform(-20, 20))), (4, 4),
                        main=str(rng.choice(["main", "second"])))
                s.body.tube([o, (0, o[1] * 0.8, 0)], q[0] * 0.16, s.of("metal"), 8)
    # wheels
    if k in ("port", "citadel") and style not in ("grown", "cut"):
        r = end * 0.82 if style != "aumbrel" else end * 0.90
        r = max(r, L * 0.36)
        s.ring(r, L * 0.045, L * 0.038, h * 1.75, 6)
        if k == "citadel":
            s.ring(r * 0.66, L * 0.034, L * 0.03, -h * 2.0, 5)
            s.ring(r * 0.5, L * 0.03, L * 0.026, top * 0.55, 5)
    elif k == "outpost" and style in ("league", "patched"):
        s.ring(L * 0.34, L * 0.05, L * 0.04, h * 1.25, 4)
    if k == "yard":  # frames round what's being built, both sides
        long = L * 0.62
        for side in (-1, 1):
            x = side * (core + L * 0.155)
            rr = L * 0.095
            for i in range(9):
                z = (i / 8 - 0.5) * long - L * 0.05
                sides = 6 if style in ("cut", "engine") else 12
                a = np.linspace(0, 2 * math.pi, sides + 1)
                s.body.tube(np.stack(
                    [x + np.sin(a) * rr, np.cos(a) * rr, np.full(sides + 1, z)], -1), L * 0.0045,
                            s.of("main" if i % 2 else "mark", "paint"), 8)
                s.light((x, rr, z), (1.0, 0.8, 0.4), 1.2 + 0.1 * i, r=2.0)
            for i in range(6):
                a = math.pi * 2 * i / 6
                s.body.tube([(x + math.sin(a) * rr, math.cos(a) * rr, q * long / 2 - L * 0.05) for q in (-1, 1)],
                            L * 0.004, s.of("metal"), 8)
            s.body.tube([(0, 0, -L * 0.05), (x - side * rr, 0, -L * 0.05)], L * 0.012, s.of("second"), 12)
        s.building = [((side * (core + L * 0.155), 0.0, -L * 0.05), L * 0.075) for side in (-1, 1)]
    if k == "factory":  # four halls on a cross of girders behind, silos between, and fins to lose the heat by
        n = s.look["n"] if s.look["n"][0] > 1.5 else (1.6, 1.6)
        for i, x in enumerate((-1, 1, -1, 1)):
            y, w1, h1 = (-0.055 if i < 2 else 0.075) * L, L * 0.072, L * 0.042
            at = np.array([x * L * 0.235, y, -L * 0.06])
            s.lying([(-L * 0.20, w1 * 0.8, h1 * 0.8), (-L * 0.185, w1, h1), (L * 0.13, w1, h1),
                     (L * 0.15, w1 * 0.75, h1 * 0.7)], place(at), n, main="main" if i % 3 else "second",
                    windows=0.12, stripe=(0.84, 0.88))
            for z in (-0.12, 0.0, 0.09):  # what holds it, and carries things in and out
                a = at + (0, 0, z * L)
                s.body.tube([a, (x * core * 0.5, y * 0.5, a[2])], L * 0.011, s.of("second"), 10)
                s.body.boxes([(x * (core * 0.5 + L * 0.14 * q), y * (0.5 + 0.4 * q), a[2]) for q in (0.3, 0.7)],
                             [(L * 0.012, L * 0.036, L * 0.036)] * 2, s.of("mark"), L * 0.002)
            out = at + (0, 0, L * 0.151)  # the door things leave by, lit
            s.body.box((w1 * 1.0, h1 * 0.8, 1.0), ("lit", s.look["glow"], 0.9), 0, tuple(out))
            for j in range(5):  # stacks along its back
                p = at + (0, h1 * (0.9 if y > 0 else -0.9), L * (-0.15 + 0.055 * j))
                up = 1 if y > 0 else -1
                s.body.tube([p, p + (0, up * L * 0.035, 0)], L * 0.0085, s.of("metal"), 14)
                s.light(tuple(p + (0, up * L * 0.037, 0)), (1.0, 0.45, 0.12), 0.0, r=L * 0.0028)
        for x in (-1, 1):  # silos, one each side
            for j in range(3):
                o = np.array([x * L * 0.135, L * 0.012, -L * (0.17 - 0.075 * j)])
                r = L * 0.028
                s.body.lathe([(0, -r * 1.9), (r * 0.7, -r * 1.8), (r, -r * 1.4), (r, r * 1.4), (r * 0.7, r * 1.8),
                              (0, r * 1.9)], s.of("second" if j % 2 else "main"), 32, place(o))
                s.body.lathe([(r * 1.0, r * 0.5), (r * 1.04, r * 0.54), (r * 1.04, r * 0.8), (r, r * 0.84)],
                             s.of("mark"), 32, place(o))
        for j in range(7):
            z = -L * (0.10 + 0.032 * j)
            s.body.box((L * 0.20, L * 0.004 + 0.6, L * 0.022), s.of("dark", "grille"), 0.2, (0, top * 0.98, z))
        s.body.tube([(0, top * 0.5, -L * 0.05), (0, top * 0.98, -L * 0.10), (0, top * 0.98, -L * 0.31)], L * 0.010,
                    s.of("metal"), 12)
    if k == "refinery":  # tanks, and pipes between them
        for i in range(10):
            a = 2 * math.pi * (i + 0.5) / 10
            if math.cos(a) > 0.72:
                continue
            o = np.array([math.sin(a), 0, math.cos(a)]) * L * 0.27
            r = L * 0.055
            if i % 2:
                s.body.ball(r, s.of("main"), tuple(o + (0, 0, 0)), 20, 36)
                s.body.lathe([(r * 1.0, -r * 0.1), (r * 1.06, -r * 0.08), (r * 1.06, r * 0.08), (r * 1.0, r * 0.1)],
                             s.of("mark"), 36, place(o))
            else:
                s.body.lathe([(0, -r * 2), (r * 0.6, -r * 1.9), (r * 0.85, -r * 1.6), (r * 0.85, r * 1.6),
                              (r * 0.6, r * 1.9), (0, r * 2)], s.of("second"), 32, place(o))
                s.body.lathe([(r * 0.86, r * 0.9), (r * 0.9, r * 0.92), (r * 0.9, r * 1.1), (r * 0.86, r * 1.12)],
                             s.of("mark"), 32, place(o))
            s.lofts.append(
                Loft([(o[2] - r, r * 0.9, r, r, o[1], 2, 2, o[0]), (o[2] + r, r * 0.9, r, r, o[1], 2, 2, o[0])]))
            for y in (-0.4, 0.4):
                s.body.tube([o + (0, y * r, 0), o * 0.6 + (0, y * r * 2, 0), o * 0.2 + (0, y * r * 2, 0)], r * 0.09,
                            s.of("metal"), 10)
        s.body.tube([(0, top, 0), (0, top * 1.35, 0)], L * 0.008, s.of("metal"), 12)
        s.light((0, top * 1.36, 0), (1.0, 0.5, 0.15), 0.0, r=L * 0.006)
    if style in ("league", "patched", "aumbrel"):
        s.panels((core * 0.5, -low * 0.72, 0), L * 0.09, L * 0.30)
    _arms(s, -h * 0.95 - 8.0, max(L * 0.21, core * 1.9), {"outpost": 2, "refinery": 2}.get(k, 4))
    if k in ("citadel", "port"):  # it can look after itself
        big = L * 0.006
        for i in range(12 if k == "citadel" else 6):
            a = 2 * math.pi * (i + 0.5) / (12 if k == "citadel" else 6)
            o = np.array([math.sin(a), 0, math.cos(a)])
            y = h * 1.2 if i % 2 else -h * 1.5
            p = o * core * 1.02 + (0, y, 0)
            s.mount(tuple(p), tuple(o), big)
    y = max(float(p[0][:, 1].max()) for p in s.body.parts)
    s.masts([(core * 0.04 * i, y * 0.985, core * 0.03 * (i % 3 - 1)) for i in range(-2, 3)], L * 0.05)
    s.light((0, y + L * 0.03, 0), (1.0, 0.2, 0.12), 1.6, r=L * 0.0025)
    _hollow(s)
    return s


def _hollow(s):
    """Clears the hull out of its own hangar and halls."""
    w, h, d = s.bay
    inn, at = s.inside(), s.frame[:3, 3]
    boxes = [((-w / 2 + 0.5, 0.3, -d + 0.5), (w / 2 - 0.5, h - 0.3, -2.5))]
    boxes += [((r.x0 - 0.3, r.y - 0.1, r.z0 - 0.3), (r.x1 + 0.3, r.y + r.high + 0.2, r.z1 + 0.3)) for r in inn.rooms
              if r.kind != "bay"]
    s.body.parts = cut_out(s.body.parts, [(np.add(a, at), np.add(b, at)) for a, b in boxes], s.keep)


def cut_out(parts, boxes, keep=(0, 0)):
    """A Solid's parts without the triangles that reach into any of the boxes (low corner, high corner); those from
    keep[0] up to keep[1] stay as they are."""
    out, base = [], 0
    for i, p in enumerate(parts):
        if not keep[0] <= i < keep[1] and len(p[5]):
            t = p[0][p[5] - base]
            lo, hi = t.min(1), t.max(1)
            hit = np.zeros(len(t), bool)
            for a, b in boxes:
                hit |= ((lo < b) & (hi > a)).all(1)
            if hit.any():
                p = (*p[:5], p[5][~hit])
        out.append(p)
        base += len(p[0])
    return out


def _inside(s):
    """The halls behind a station's hangar."""
    w, h, d = s.bay
    k = s.kind
    if k == "genome":
        from . import arcology
        return arcology.deck(s.seed, s.detail)
    inn = Interior(s.style, f"{s.kind}-{s.seed}", s.detail)
    inn.room("bay", -w / 2 + 1, -d, w / 2 - 1, -1.5, high=h, name="bay")
    big = {
        "outpost": (16, 22, 5.0), "refinery": (16, 24, 5.0), "port": (24, 46, 8.0), "yard": (22, 40, 7.5),
        "citadel": (30, 60, 10.0), "factory": (24, 44, 9.0)
    }[k]
    z1 = -d - 0.6
    hall = inn.room("hall", -big[0] / 2, z1 - big[1], big[0] / 2, z1, high=big[2])
    inn.door(inn.rooms[0], hall, GATE[0], GATE[1], at=0.0, open_=True)
    x = big[0] / 2 + 0.4
    out = []

    def off(kind, side, a, b, wide, high=3.4, windows=(), name=""):
        r = inn.room(kind, side * x, z1 - a, side * (x + wide), z1 - b, high, windows, name)
        inn.door(hall, r, 2.6 if kind in ("market", "bar") else 1.9, open_=kind in ("market", "garden"))
        out.append(r)
        return r

    n = big[1]
    if k in ("outpost", "refinery"):
        off("market" if k == "outpost" else "cargo", 1, 1, n * 0.52, 12)
        off("office", 1, n * 0.56, n - 0.5, 7)
        off("bar", -1, 1, n * 0.52, 11)
        off("workshop" if k == "refinery" else "medbay", -1, n * 0.56, n - 0.5, 8)
    elif k == "factory":
        off("market", 1, 1, n * 0.40, 16, 5.0)
        off("office", 1, n * 0.43, n * 0.62, 9)
        off("engine", 1, n * 0.65, n - 0.5, 12, 6.0)
        off("workshop", -1, 1, n * 0.30, 14, 4.0)
        off("cargo", -1, n * 0.33, n * 0.60, 14, 5.0)
        off("bar", -1, n * 0.63, n - 0.5, 12)
    else:
        off("market", 1, 1, n * 0.40, 20, 5.0)
        off("office", 1, n * 0.43, n * 0.62, 9)
        off("yard", 1, n * 0.65, n - 0.5, 14, 5.0)
        off("bar", -1, 1, n * 0.36, 16, 4.0)
        off("workshop", -1, n * 0.39, n * 0.56, 10)
        off("medbay", -1, n * 0.59, n * 0.76, 10)
        off("guard", -1, n * 0.79, n - 0.5, 9)
    z = z1 - n - 0.4
    lounge = inn.room("corridor", -2.2, z - (10 if k != "citadel" else 16), 2.2, z, 3.0)
    inn.door(hall, lounge, 2.4, open_=True)
    zz = lounge.z0
    a = inn.room("quarters", 2.6, zz + 0.5, 10.5, z - 0.6, 3.0)
    inn.door(lounge, a)
    g = inn.room("garden", -14.0, zz + 0.2, -2.6, z - 0.4, 4.0)
    inn.door(lounge, g, 2.2, open_=True)
    c = inn.room("bridge", -7, zz - 12.4, 7, zz - 0.4, 4.5, (), "command")
    inn.door(lounge, c)
    return inn.build()


_made = {}


def make(kind="port", style="league", seed=0, detail=1.0):
    """A Station (see the module doc); the same one each time for the same words."""
    if kind not in KINDS:
        raise ValueError(f"unknown station {kind!r}: use one of {list(KINDS)}")
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}: use one of {list(STYLES)}")
    key = kind, style, seed, round(detail, 2)
    if key not in _made and kind == "genome":
        from . import arcology
        _made[key] = arcology.build(Station(kind, "aumbrel", seed, detail))
    if key not in _made:
        _made[key] = _build(Station(kind, style, seed, detail))
    return _made[key]


def part(s, left, seed=0, grow=False):
    """What there is of a station that's being built (grow: from the middle outwards) or has been shot to pieces: a
    Solid. left: how much of it, 0 to 1. Its plates have an inside, and girders show where they're missing."""
    out, L, rng = Solid(), s.long, rng_for("hifi-part", s.kind, s.style, seed)
    parts = s.body.parts
    pts = np.concatenate([p[0] for p in parts])
    lo, hi = pts.min(0), pts.max(0)
    cell = L * (0.035 if grow else 0.07)
    big = max(hi - lo)

    def high(c):
        k = np.floor(c / cell).astype(np.int64)
        h = (k[:, 0] * 73856093 ^ k[:, 1] * 19349663 ^ k[:, 2] * 83492791 ^ (seed + 1) * 2654435) & 0xffff
        h = h / 65535.0
        if grow:
            far = np.linalg.norm(c - (lo + hi) / 2, axis=1) / (big * 0.55)
            return far + 0.25 * (h - 0.5)
        w = np.sin(c[:, 0] / big * 13 + seed) + np.sin(c[:, 1] / big * 17 + seed * 2) + np.sin(c[:, 2] / big * 15 + 1)
        return (w / 6 + 0.5) * 0.7 + h * 0.3

    level = left**0.6 * 1.12
    if not grow:
        level = np.quantile(np.concatenate([high(p[0][::7]) for p in parts if len(p[5])]), left)

    base = 0
    for pos, nor, uv, col, mat, idx in parts:
        i = idx - base
        base += len(pos)
        if not len(i):
            continue
        i = i[high(pos[i].mean(1)) < level]
        if not len(i):
            continue
        used, i = np.unique(i, return_inverse=True)
        i = i.reshape(-1, 3)
        c, m = col[used].copy(), mat[used].copy()
        if grow:
            c[:, :3] = c[:, :3] * 0.6 + 0.4 * np.array([0.44, 0.40, 0.33])  # (primer)
        else:
            c[:, :3] *= 0.42
        m[:, 1] = 0.0  # nobody's lit anything
        out.parts.append((pos[used], nor[used], uv[used], c, m, i + out.n))
        out.n += len(used)
        c = c.copy()
        c[:, :3] = 0.05
        out.parts.append((pos[used] - nor[used] * 0.4, -nor[used], uv[used], c, m, i[:, ::-1] + out.n))
        out.n += len(used)
    # girders: a lattice inside the hull that was, or will be
    n, look = 13, ("metal", (0.40, 0.36, 0.30) if grow else (0.12, 0.11, 0.10))
    gap = big * 0.92 / (n - 1)
    mid, r = (lo + hi) / 2, L * 0.0016
    g = np.stack(np.meshgrid(*[np.arange(n)] * 3, indexing="ij"), -1).reshape(-1, 3)
    at = mid + (g - (n - 1) / 2) * gap
    near = np.zeros(len(at), bool)
    for f in s.lofts:
        near |= f.holds(at, gap * 0.45)
    ok = {tuple(k) for k, e in zip(g, near) if e}
    for k in sorted(ok):
        for d in ((1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0), (0, 1, 1)):
            j = tuple(np.add(k, d))
            if j in ok and rng.random() < (0.8 if grow else 0.5):
                p, q = (mid + (np.array(e) - (n - 1) / 2) * gap for e in (k, j))
                out.tube([p, q], r * (1.0 if sum(d) == 1 else 0.6), look, 6)
    return out


def ruin(kind, style="league", seed=0, detail=0.5):
    """A station that's been destroyed: a Solid."""
    return part(make(kind, style, seed, detail), 0.55, seed)


def site(kind, style="league", seed=0, stage=1, detail=0.5):
    """A station that's being built, at stage 0 to 4: a Solid."""
    return part(make(kind, style, seed, detail), (0.02, 0.16, 0.34, 0.56, 0.80)[stage], seed, True)
