"""How prototypes look (procibattle.prototypes): hulls.make("cruiser!league", "league") comes here. dress() has a ship
of its class painted as one that's still being worked on, and builds onto it what makes it one of a kind; colony() is
the asteroid the Reavers live in.
"""
import math

import numpy as np

from .. import deepspace, prototypes
from .geo import Loft, Solid, place, pointing
from .wild import rock

# what each gift glows with
HUES = {
    "gunner": (1.0, 0.72, 0.25), "veil": (0.55, 0.35, 1.0), "blink": (0.3, 0.9, 1.0), "jump": (0.35, 0.55, 1.0),
    "lance": (1.0, 0.35, 0.2), "decoy": (0.9, 0.5, 1.0), "mines": (1.0, 0.8, 0.1), "salvo": (1.0, 0.5, 0.15),
    "bubble": (0.4, 0.85, 1.0), "pulse": (0.75, 0.85, 1.0), "mender": (0.35, 1.0, 0.55), "flak": (1.0, 0.9, 0.5),
    "arc": (0.6, 0.75, 1.0), "leech": (0.95, 0.25, 0.6), "well": (0.5, 0.2, 1.0), "prow": (1.0, 0.45, 0.1),
    "hangar": (0.6, 0.85, 1.0), "dock": (0.45, 1.0, 0.8), "lands": (0.6, 1.0, 0.4), "swarm": (0.85, 1.0, 0.25),
    "boarders": (1.0, 0.3, 0.3), "eyes": (0.25, 1.0, 0.95), "foundry": (1.0, 0.55, 0.1), "quiet": (0.2, 0.4, 0.6)
}
SHARE = {"S": 0.040, "M": 0.032, "L": 0.022, "XL": 0.017, "XXL": 0.0145}  # what's built on, to the length of the ship


def paint(s):
    """Primer over half of it, bare dark metal, and one bright mark: before the hull is built."""
    look, hue = s.look, HUES.get(prototypes.gift(s.kind), (1.0, 0.6, 0.2))

    def mix(a, b, k):
        return tuple(float(p + (q - p) * k) for p, q in zip(a, b))

    dark = prototypes.gift(s.kind) in ("veil", "quiet")
    pale = ((0.07, 0.07, 0.10), 0.72) if dark else ((0.90, 0.88, 0.82), 0.5)
    s.look = dict(look, main=mix(look["main"], *pale), second=mix(look["second"], (0.10, 0.10, 0.13), 0.55),
                  mark=mix(hue, (0.9, 0.9, 0.9), 0.1), glow=hue)


class _Skin:
    """Where the outside of a ship is, from its plates."""

    def __init__(self, s):
        self.L = s.long
        p = np.concatenate([q[0] for q in s.body.parts])
        self.p = p
        lo, hi = p.min(0), p.max(0)
        self.z0, self.z1 = float(lo[2]), float(hi[2])

    def _cut(self, z, wide=0.035):
        return self.p[np.abs(self.p[:, 2] - z * self.L) < wide * self.L]

    def top(self, z, x=0.0, way=1):
        q = self._cut(z)
        q = q[np.abs(q[:, 0] - x * self.L) < 0.03 * self.L]
        if not len(q):
            return 0.02 * self.L * way
        return float(q[:, 1].max() if way > 0 else q[:, 1].min())

    def low(self, z, x=0.0):
        return self.top(z, x, -1)

    def side(self, z, y=0.0):
        q = self._cut(z)
        q = q[np.abs(q[:, 1] - y * self.L) < 0.02 * self.L]
        return float(np.quantile(np.abs(q[:, 0]), 0.98)) if len(q) else 0.05 * self.L

    def round(self, z):
        """How far out everything is, near there."""
        q = self._cut(z, 0.03)
        return float(np.quantile(np.hypot(q[:, 0], q[:, 1]), 0.9)) if len(q) else 0.05 * self.L

    def nose(self):
        """The middle of the foremost of it that's near the axis."""
        q = self.p[(np.abs(self.p[:, 0]) < 0.03 * self.L) & (np.abs(self.p[:, 1]) < 0.06 * self.L)]
        i = int(np.argmax(q[:, 2])) if len(q) else 0
        return (0.0, float(q[i, 1]), float(q[i, 2])) if len(q) else (0.0, 0.0, self.z1)


def dress(s):
    """Builds onto a Ship what its gift needs."""
    g = prototypes.gift(s.kind)
    f, size = _Skin(s), deepspace.spec_of(s.kind)["size"]
    r = SHARE[size] * s.long
    for k in (g, *prototypes.WITH.get(g, ())):
        globals()["_" + k](s, f, r, size)


def _ring(s, z, far, r, look, sides=48, tilt=0.0):
    m = place((0, 0, z), pitch=90 + tilt)
    s.body.lathe([(far - r, -r * 0.7), (far + r, -r * 0.7), (far + r * 1.25, 0), (far + r, r * 0.7), (far - r, r * 0.7),
                  (far - r * 1.2, 0), (far - r, -r * 0.7)], look, sides, m, 40.0)


def _stays(s, z, far, r, n=4, turn=45.0):
    """What holds a ring to the hull."""
    for i in range(n):
        a = math.radians(turn + 360.0 * i / n)
        x, y = math.cos(a), math.sin(a)
        s.body.tube([(x * far * 0.25, y * far * 0.25, z - r), (x * far, y * far, z)], r * 0.45, s.of("metal"), 8)


def _dome(s, p, up, r, look=None):
    m = pointing(p, up)
    s.body.lathe([(r * 1.25, -r * 0.4), (r * 1.25, r * 0.1), (r * 1.05, r * 0.22), (0, r * 0.22)], s.of("metal"), 28, m)
    b = Solid().ball(r * 0.92, look or s.shine, rows=8, sides=24, bottom=90.0)
    s.body.merge(b, m @ place((0, r * 0.2, 0)))


def _gunner(s, f, r, size):
    z = -0.10 if size == "S" else -0.02
    y, big = f.top(z), r * 1.9
    s.body.lathe([(big * 1.05, -big), (big * 1.05, big * 0.12), (big * 0.92, big * 0.22), (0, big * 0.22)],
                 s.of("second"),
                 36, place((0, y, z * s.long)))
    s.mount((0.0, y + big * 0.2, z * s.long), (0.0, 1.0, 0.0), big * 1.25)
    glass = Solid().ball(big * 0.42, ("lit", (0.35, 0.6, 0.75), 0.5), rows=10, sides=24)
    s.body.merge(glass, place((0, y + big * 0.72, z * s.long - big * 0.62)))


def _veil(s, f, r, size):
    for z in (-0.30, -0.16, -0.02, 0.12):
        w = f.side(z)
        for e in (-1, 1):
            m = place((e * (w - r * 0.3), 0.0, z * s.long), roll=-e * 24.0)
            s.body.box((r * 2.6, r * 0.10, r * 2.4), s.of("dark", "composite"), r * 0.03, (e * r * 1.1, 0, 0), (0.75,
                                                                                                                1),
                       (0, -r * 0.4), matrix=m)
            s.body.box((r * 0.10, r * 0.13, r * 2.2), s.shine, 0.0, (e * r * 2.35, 0, -r * 0.2), matrix=m)


def _quiet(s, f, r, size):
    for i in range(6):  # baffles round the engines
        far = f.round(-0.42) * (1.02 + 0.02 * i)
        _ring(s, (-0.40 - 0.018 * i) * s.long, far, r * 0.16, s.of("dark", "composite"), 24)
    _stays(s, -0.44 * s.long, f.round(-0.42), r * 0.6)
    _dome(s, (0, f.top(0.1), 0.1 * s.long), (0, 1, 0), r * 0.7, s.of("dark", "composite"))


def _blink(s, f, r, size):
    z = -0.14
    far = min(max(f.round(z), f.side(z)) * 1.08 + r, 0.25 * s.long)
    _ring(s, z * s.long, far, r * 0.55, s.of("second"))
    _ring(s, z * s.long + r * 0.55, far, r * 0.18, s.shine)
    _stays(s, z * s.long, far, r)
    for i in range(8):
        a = i * math.pi / 4
        s.body.box((r * 0.9, r * 1.5, r * 1.5), s.of("mark"), r * 0.1, matrix=place(
            (math.cos(a) * far, math.sin(a) * far, z * s.long), roll=math.degrees(a)))


def _jump(s, f, r, size):
    for z in (-0.24, 0.06):
        far = min(max(f.round(z), f.side(z)) * 1.12 + r * 1.2, 0.27 * s.long)
        _ring(s, z * s.long, far, r * 0.5, s.of("main"), tilt=0.0)
        _ring(s, z * s.long, far - r * 0.62, r * 0.14, s.shine)
        _stays(s, z * s.long, far, r, 3, 90.0)


def _lance(s, f, r, size):
    x, y, z = f.nose()
    long, y = s.long * 0.30, f.low(0.18) - r * 0.35
    z0 = 0.02 * s.long
    m = place((0, y, z0), pitch=90)
    k = r * 0.8
    s.body.lathe([(0, -k), (k * 1.3, -k * 0.6), (k * 1.3, long * 0.25), (k * 0.8, long * 0.3), (k * 0.7,
                                                                                                z - z0 + long * 0.2),
                  (k * 1.0, z - z0 + long * 0.21), (k * 1.0, z - z0 + long * 0.30), (k * 0.5, z - z0 + long * 0.30),
                  (k * 0.4, z - z0 + long * 0.16), (0, z - z0 + long * 0.16)], s.of("metal"), 32, m)
    for i in range(7):
        s.body.lathe([(k * 0.7, 0), (k * 1.15, k * 0.1), (k * 1.15, k * 0.5), (k * 0.7, k * 0.6)],
                     s.of("mark") if i % 2 else s.shine, 32, m @ place((0, long * 0.34 + i * (z - z0) * 0.11, 0)))
    for q in (0.2, 0.6):
        s.body.box((k * 0.6, r * 2.0, k * 2.4), s.of("second"), k * 0.1, (0, y + r * 0.9, z0 + long * q))
    s.guns.append((0.0, y, z + long * 0.3))


def _decoy(s, f, r, size):
    for z in (-0.25, -0.05, 0.15):
        for x in (-1, 1):
            q = f.side(z) * 0.55
            _dome(s, (x * q, f.top(z, x * q / s.long), z * s.long), (x * 0.35, 1, 0), r * 0.55)
    s.masts([(0, f.top(-0.1), -0.1 * s.long)], r * 4)


def _mines(s, f, r, size):
    w = f.side(-0.3)
    for e in (-1, 1):
        x = e * (w + r * 0.9)
        s.body.box((r * 1.8, r * 1.8, r * 7), s.of("second"), r * 0.15, (x, 0, -0.34 * s.long))
        s.body.box((r * 1.86, r * 0.4, r * 6.4), ("hazard", (1, 1, 1)), r * 0.02, (x, r * 0.4, -0.34 * s.long))
        for i in range(3):
            b = Solid().ball(r * 0.6, s.of("dark", "metal"), rows=8, sides=14)
            s.body.merge(b, place((x, 0, -0.34 * s.long - r * (3.9 + i * 1.25))))
            s.body.disc(r * 0.2, s.shine, (x, r * 0.6, -0.34 * s.long - r * (3.9 + i * 1.25)), sides=10)
        s.body.boxes([(x + d * r * 0.72, -r * 0.3, -0.34 * s.long - r * 5.2) for d in (-1, 1)],
                     [(r * 0.15, r * 0.15, r * 4)] * 2, s.of("metal"), 0.0)


def _salvo(s, f, r, size):
    w = f.side(0.0)
    for e in (-1, 1):
        x, z = e * (w + r * 1.1), 0.02 * s.long
        s.body.box((r * 0.9, r * 0.6, r * 2.0), s.of("metal"), r * 0.1, (e * w, 0, z))
        s.body.box((r * 2.3, r * 1.8, r * 4.2), s.of("main"), r * 0.16, (x, 0, z))
        s.body.box((r * 2.36, r * 0.25, r * 1.2), s.of("mark"), r * 0.02, (x, r * 0.5, z))
        for i in range(3):
            for j in range(2):
                p = (x + (i - 1) * r * 0.68, (j - 0.5) * r * 0.78, z + r * 2.12)
                s.body.disc(r * 0.29, s.of("dark"), p, (0, 0, 1), 16)
                s.body.disc(r * 0.14, s.shine, (p[0], p[1], p[2] + r * 0.02), (0, 0, 1), 12)


def _bubble(s, f, r, size):
    for z in (-0.28, 0.0, 0.26):
        _dome(s, (0, f.top(z), z * s.long), (0, 1, 0), r * 0.9)
        _dome(s, (0, f.low(z), z * s.long), (0, -1, 0), r * 0.9)


def _pulse(s, f, r, size):
    for way, y in ((1, f.top(-0.12)), (-1, f.low(-0.12))):
        m = pointing((0, y, -0.12 * s.long), (0, way, 0))
        s.body.lathe([(r * 0.7, -r), (r * 0.7, r * 0.6), (r * 2.8, r * 1.0), (r * 2.9, r * 1.25), (r * 0.9, r * 1.1),
                      (0, r * 1.1)], s.of("metal"), 40, m)
        for k in (1.2, 1.9, 2.6):
            s.body.lathe([(r * (k - 0.09), r * 1.05 + k * r * 0.05), (r * k, r * 1.22 + k * r * 0.05),
                          (r * (k + 0.09), r * 1.05 + k * r * 0.05)], s.shine, 40, m)


def _arm(s, p, elbow, hand, r):
    s.body.ball(r * 0.6, s.of("metal"), p, 8, 14)
    s.body.tube([p, elbow], r * 0.32, s.of("mark"), 10)
    s.body.ball(r * 0.48, s.of("metal"), elbow, 8, 14)
    s.body.tube([elbow, hand], r * 0.24, s.of("mark"), 10)
    s.body.box((r * 0.7, r * 0.7, r * 0.9), s.of("metal"), r * 0.1, hand)
    s.light(hand, s.look["glow"], 0.0, r=r * 0.25)


def _mender(s, f, r, size):
    for e in (-1, 1):
        for z in (-0.18, 0.10):
            w, y = f.side(z), f.top(z) * 0.3
            _arm(s, (e * w, y, z * s.long), (e * (w + r * 2.4), y + r * 1.8, (z + 0.01) * s.long),
                 (e * (w + r * 3.4), y - r * 0.6, z * s.long + r * 2.2), r)
    _dome(s, (0, f.top(-0.05), -0.05 * s.long), (0, 1, 0), r * 1.1)


def _foundry(s, f, r, size):
    y = f.low(-0.1)
    for e in (-1, 1):
        s.body.lathe([(0, -r * 3), (r * 0.8, -r * 2.8), (r * 1.1, -r * 2), (r * 1.1, r * 2), (r * 0.8, r * 2.8),
                      (0, r * 3)],
                     s.of("metal"), 24, place((e * r * 1.25, y - r * 0.7, -0.1 * s.long), pitch=90))
        for i in (-1, 0, 1):
            s.body.lathe([(r * 1.1, 0), (r * 1.18, r * 0.04), (r * 1.18, r * 0.24), (r * 1.1, r * 0.28)],
                         s.shine if i == 0 else s.of("mark"), 24,
                         place((e * r * 1.25, y - r * 0.7, -0.1 * s.long + i * r * 1.3), pitch=90))
    z = 0.2
    y = f.low(z)
    s.body.box((r * 2.4, r * 1.6, r * 2.6), s.of("second"), r * 0.15, (0, y - r * 0.4, z * s.long))  # its mouth
    s.body.box((r * 1.8, r * 0.9, r * 0.1), ("lit", s.look["glow"], 2.0), 0.0, (0, y - r * 0.5, z * s.long + r * 1.32))
    for i in range(5):
        s.body.box((r * 0.16, r * 1.0, r * 0.3), s.of("metal"), 0.0, ((i - 2) * r * 0.42, y - r * 0.5,
                                                                     z * s.long + r * 1.45))
    _arm(s, (r * 1.2, y, z * s.long), (r * 2.6, y - r * 1.4, z * s.long + r * 1.4), (r * 0.9, y - r * 2.0,
                                                                                    z * s.long + r * 3.4), r * 0.8)


def _flak(s, f, r, size):
    for z in (-0.28, -0.08, 0.12, 0.28):
        w = f.side(z)
        s.mount((w * 0.92, f.top(z) * 0.45, z * s.long), (0.9, 0.5, 0.0), r * 0.75, True)
    s.body.lathe([(r * 0.3, 0), (r * 0.3, r * 1.4), (r * 1.3, r * 1.9), (r * 1.4, r * 2.1), (r * 0.3, r * 1.7),
                  (0, r * 1.7)],
                 s.of("metal"), 28, place((0, f.top(-0.2), -0.2 * s.long)))


def _arc(s, f, r, size):
    for i in range(4):
        a = math.radians(45 + 90 * i)
        w, far = f.round(0.15), f.round(0.15) + r * 1.6
        tip = (math.cos(a) * far * 0.9, math.sin(a) * far * 0.9, 0.15 * s.long + r * 5.5)
        s.body.tube([(math.cos(a) * w * 0.5, math.sin(a) * w * 0.5, 0.10 * s.long),
                     (math.cos(a) * far, math.sin(a) * far, 0.15 * s.long + r), tip], r * 0.3, s.of("metal"), 10)
        s.body.ball(r * 0.55, s.shine, tip, 10, 18)
        for q in range(4):
            k = 0.2 + q * 0.2
            p = tuple(float(u + (v - u) * k) for u, v in zip((math.cos(a) * far, math.sin(a) * far,
                                                              0.15 * s.long + r), tip))
            s.body.lathe([(r * 0.3, -r * 0.1), (r * 0.62, 0), (r * 0.3, r * 0.1)], s.of("mark"), 18, place(p, pitch=90))


def _leech(s, f, r, size):
    x, y, z = f.nose()
    for i in range(3):
        far = r * (2.6 - 0.55 * i) + f.side(0.3) * 0.4
        _ring(s, z - r * (3.4 - 1.5 * i), far, r * 0.3, s.of("metal") if i != 1 else s.of("mark"))
        _ring(s, z - r * (3.4 - 1.5 * i) + r * 0.3, far, r * 0.12, s.shine)
        _stays(s, z - r * (3.4 - 1.5 * i), far, r * 0.7, 4)


def _well(s, f, r, size):
    z = -0.10 * s.long
    y = f.top(-0.10) + r * 2.6
    s.body.ball(r * 1.3, ("lit", (0.05, 0.02, 0.12), 0.2), (0, y, z), 14, 28)
    for pitch, roll in ((0, 0), (90, 0), (0, 90), (45, 45)):
        s.body.lathe([(r * 1.9, -r * 0.14), (r * 2.15, 0), (r * 1.9, r * 0.14), (r * 1.8, 0), (r * 1.9, -r * 0.14)],
                     s.shine if pitch == 45 else s.of("metal"), 40, place((0, y, z), pitch=pitch, roll=roll))
    s.body.lathe([(r * 1.5, -r * 3), (r * 0.8, -r * 1.9), (0, -r * 1.7)], s.of("second"), 24, place((0, y, z)))


def _prow(s, f, r, size):
    x, y, z = f.nose()
    w = max(f.side(0.3), r * 2)
    long = r * 7
    for e in (-1, 1):  # two great plates that meet ahead
        m = place((e * w * 0.52, y, z - long * 0.42), yaw=-e * math.degrees(math.atan2(w * 1.0, long)))
        s.body.box((r * 0.7, r * 3.2, long * 1.12), s.of("metal"), r * 0.12, top=(1.0, 0.8), matrix=m)
        s.body.box((r * 0.76, r * 0.5, long * 0.7), ("hazard", (1, 1, 1)), r * 0.02, (0, 0, -long * 0.05), matrix=m)
    s.body.box((r * 0.9, r * 3.9, r * 1.8), s.of("mark"), r * 0.2, (0, y, z + long * 0.1), (0.4, 0.6))
    for q in (-1, 1):
        s.body.tube([(0, y + q * r * 1.2, z + long * 0.05), (0, y + q * r * 0.8, z - long)], r * 0.35, s.of("metal"),
                    10)


def _hangar(s, f, r, size):
    if s.kind.split("!")[0] in ("carrier", "supercarrier"):
        return
    L = s.long
    big = {"M": 0.24, "L": 0.13, "XL": 0.085, "XXL": 0.05}[size] * L
    w, h, d = big * 1.35, big * 0.42, big * 1.5
    y = min(f.low(z) for z in (-0.15, -0.05, 0.05)) - h * 0.55
    z = -0.05 * L
    for x, yy, a, b in ((0, h * 0.62, w * 1.12, h * 0.24), (0, -h * 0.62, w * 1.12, h * 0.24),
                        (-w * 0.56, 0, w * 0.12, h * 1.0), (w * 0.56, 0, w * 0.12, h * 1.0)):
        s.body.box((a, b, d * 1.02), s.of("main", "plating"), h * 0.04, (x, y + yy, z))
    s.body.box((w * 1.1, h * 1.3, h * 0.2), s.of("second", "plating"), h * 0.04, (0, y, z - d * 0.56))
    s.hangar((0, y, z + d * 0.5), (0, 0, 1), (w, h, d), h * 0.3, (2, 2 if size != "M" else 1, w * 0.42))
    s.body.boxes([(e * w * 0.3, y + h * 0.95, z) for e in (-1, 1)], [(w * 0.16, h * 0.7, d * 0.7)] * 2, s.of("metal"),
                 h * 0.03)


def _dock(s, f, r, size):
    """One great frame out to one side, with room in it for a capital ship."""
    L = s.long
    w = max(f.side(z) for z in (-0.2, 0.0, 0.2))
    deep, a, y = 0.13 * L, 0.006 * L, 0.0
    x0, x1, z0, z1 = w * 0.8, w + deep, -0.28 * L, 0.28 * L
    m, mark = s.of("metal"), s.of("mark")
    for z in (z0, (z0 + z1) / 2, z1):  # out,
        for yy in (-1, 1):
            s.body.boxes([((x0 + x1) / 2, y + yy * a * 2.2, z + e * a * 1.4) for e in (-1, 1)],
                         [(x1 - x0, a * 0.7, a * 0.7)] * 2, m, a * 0.08)
        n = 14
        xs = np.linspace(x0, x1, n)
        for i in range(n - 1):
            e = 1 if i % 2 else -1
            s.body.tube([(xs[i], y - e * a * 2.2, z), (xs[i + 1], y + e * a * 2.2, z)], a * 0.25, m, 6)
        _arm(s, (x1, y, z), (x1 - a * 4, y + a * 9, z + a * 3), (x1 - deep * 0.45, y + a * 5, z + a * 5), a * 2.2)
    for yy in (-1, 1):  # and along
        s.body.box((a * 1.4, a * 1.4, z1 - z0 + a * 4), m, a * 0.15, (x1, y + yy * a * 2.2, 0))
    for i in range(12):
        z = z0 + (z1 - z0) * (i + 0.5) / 12
        s.body.box((a * 1.2, a * 5.2, a * 1.2), mark if i % 3 == 0 else m, a * 0.1, (x1, y, z))
        s.light((x1 - a, y, z), s.look["glow"], 1.4 if i % 3 == 0 else 0.0, r=a * 0.4)
    s.airlock((x0 + deep * 0.35, a * 3, 0.0), (0, 1, 0), a * 2.0)


def _lands(s, f, r, size):
    L = s.long
    low = min(f.low(z) for z in np.linspace(-0.4, 0.4, 9))
    foot = low - 0.035 * L
    w = max(f.side(-0.25), r * 2) * 0.62
    spots = [(w, low * 0.4, -0.30 * L), (w, low * 0.4, -0.02 * L), (w * 0.7, low * 0.4, 0.26 * L)]
    s.legs(spots, foot, r * 0.42)
    s.way_down(0.05 * L, f.low(0.05) + 0.1, foot)
    for x, y, z in spots:
        for e in (-1, 1):  # what it comes down on
            m = place((e * (x + r * 1.5), low * 0.35, z + r * 2.4))
            s.body.lathe([(0, r * 0.9), (r * 0.9, r * 0.7), (r * 1.0, -r * 0.5), (r * 1.15, -r * 1.1), (r * 0.85,
                                                                                                        -r * 1.1),
                          (r * 0.6, -r * 0.5), (0, -r * 0.5)], s.of("second", "metal"), 24, m)
            s.body.disc(r * 0.6, s.shine, (e * (x + r * 1.5), low * 0.35 - r * 0.55, z + r * 2.4), (0, -1, 0), 20)


def _swarm(s, f, r, size):
    for e in (-1, 1):
        for i in range(5):
            z = (-0.22 + 0.085 * i)
            w = f.side(z)
            for j in (-1, 1):
                p = (e * (w + r * 0.25), j * r * 0.62, z * s.long + j * r * 0.35)
                m = pointing(p, (e, 0, 0))
                s.body.lathe([(r * 0.72, -r), (r * 0.72, r * 0.1), (r * 0.6, r * 0.16), (r * 0.52, r * 0.02),
                              (0, r * 0.02)],
                             s.of("second" if (i + j) % 2 else "mark"), 6, m, 5.0)
                s.body.disc(r * 0.3, s.shine, (p[0] + e * r * 0.04, p[1], p[2]), (e, 0, 0), 6)


def _boarders(s, f, r, size):
    for e in (-1, 1):
        for i in range(4):
            z = -0.2 + 0.1 * i
            p = (e * (f.side(z) + r * 0.55), f.low(z) * 0.35, z * s.long)
            s.pod(p, r * 3.0, r * 0.62)
            s.body.lathe([(r * 0.62, 0), (r * 0.8, r * 0.3), (r * 0.62, r * 0.6), (r * 0.45, r * 0.35)],
                         s.of("metal"), 12,
                         place((p[0], p[1], p[2] + r * 1.3), pitch=90), 5.0)
            s.body.box((r * 0.9, r * 0.35, r * 0.6), s.of("metal"), r * 0.05, (p[0] - e * r * 0.6, p[1], p[2]))


def _eyes(s, f, r, size):
    z = -0.14
    y = f.top(z)
    s.body.tube([(0, y - r, z * s.long), (0, y + r * 1.6, z * s.long)], r * 0.35, s.of("metal"), 12)
    m = place((0, y + r * 2.4, z * s.long), pitch=62)
    s.body.lathe([(0, -r * 0.8), (r * 1.4, -r * 0.45), (r * 2.4, r * 0.25), (r * 2.45, r * 0.35), (r * 2.3, r * 0.32),
                  (r * 1.3, -r * 0.3), (0, -r * 0.6)], s.of("main"), 44, m)
    s.body.tube([(0, 0, 0), (0, 0, r * 0.01)], r * 0.01, s.of("metal"), 6)
    tip = m @ np.array([0, r * 1.1, 0, 1.0])
    s.body.tube([tuple((m @ np.array([0, -r * 0.6, 0, 1.0]))[:3]), tuple(tip[:3])], r * 0.12, s.of("metal"), 8)
    s.body.ball(r * 0.3, s.shine, tuple(map(float, tip[:3])), 8, 14)
    for e in (-1, 1):
        s.masts([(e * f.side(z) * 0.6, f.top(z, e * f.side(z) * 0.5 / s.long), (z - 0.1) * s.long)], r * 3.2)


# ------------------------------------------------------------------------------------------------ the Reavers' own
def colony(s, turret):
    """A mountain with engines on it, and a town dug into it."""
    L, rng = s.long, s.rng
    big = rock(7, 1.0, 2.0 * s.detail, (0.37, 0.32, 0.28), None, 14)
    stone = Solid()
    lo, hi = big.bounds()
    k = np.array([0.52, 0.46, 1.0]) * L / (hi - lo)
    c = (lo + hi) / 2
    stone.merge(big, np.diag([*k, 1.0]) @ place(tuple(-c)))
    stone.parts = [(q[0], q[1], q[2] * 22.0, *q[3:]) for q in stone.parts]  # (its grain, for something so large)
    s.body.merge(stone)
    p = np.concatenate([q[0] for q in stone.parts])
    s.lofts.append(Loft([(z * L, w * L, w * L * 0.9, w * L * 0.9, 0.0, 2.0, 2.0, 0.0)
                         for z, w in ((-0.47, 0.03), (-0.3, 0.17), (0.0, 0.21), (0.3, 0.16), (0.47, 0.03))], False))
    s.macro = 0.0

    def out(way):
        """(place, way) of the rock's face, a way out from its middle."""
        way = np.asarray(way, float) / np.linalg.norm(way)
        q = p / np.linalg.norm(p, axis=1, keepdims=True)
        near = p[np.argsort(-(q @ way))[:5]]
        return near.mean(0), way

    r = 0.012 * L
    for i in range(9):  # engines let into its stern
        a = i * 2 * math.pi / 8
        x, y = (0.0, 0.0) if i == 8 else (math.cos(a) * 0.085 * L, math.sin(a) * 0.075 * L)
        near = p[(np.hypot(p[:, 0] - x, p[:, 1] - y) < 0.05 * L) & (p[:, 2] < 0)]
        z = float(near[:, 2].min()) if len(near) else -0.4 * L
        s.body.lathe([(0, -r * 5), (r * 2.4, -r * 5), (r * 2.6, r * 1.5), (r * 2.2, r * 2.2), (0, r * 2.2)],
                     s.of("second", "plating"), 14, place((x, y, z + r), pitch=-90), 10.0)
        lofts, s.lofts = s.lofts, []
        s.nozzle((x, y, z - r * 2), r * (2.0 if i < 8 else 2.8), r * 5, both=False)
        s.lofts = lofts
    for i in range(46):  # what's been built on it
        way = rng.normal(size=3) * (1.0, 1.0, 0.8)
        at, n = out(way)
        t = pointing(tuple(at), tuple(n))
        w, h = float(rng.uniform(1.2, 4.0)) * r, float(rng.uniform(0.8, 4.2)) * r
        s.body.box((w * 1.4, r * 1.6, w * 1.4), s.of("dark", "plating"), r * 0.1, matrix=t)
        for j in range(int(rng.integers(1, 4))):
            q = float(rng.uniform(0.4, 0.9))
            o = float(rng.uniform(-0.4, 0.4)) * w
            s.body.box((w * q, h * (1 + j * 0.4), w * q), s.of("main" if j % 2 else "second", "plating"), r * 0.08,
                       (o, h * 0.4 * (1 + j * 0.4), -o), matrix=t)
        s.body.boxes([(w * 0.2 * e, h * 0.7, w * 0.46) for e in (-1, 0, 1)], [(w * 0.1, h * 0.06, w * 0.1)] * 3,
                     ("lit", (1.0, 0.72, 0.35), 2.5), matrix=t)
        if i % 5 == 0:
            s.light(tuple(at + n * h * 1.8), (1.0, 0.25, 0.1), 1.5, r=r * 0.3)
    for z in (-0.18, 0.04, 0.22):  # bands that hold it together
        ring = []
        for i in range(37):
            a = i * math.pi / 18
            q = p[np.abs(p[:, 2] - z * L) < 0.03 * L]
            u = np.stack([q[:, 0], q[:, 1]], 1) @ np.array([math.cos(a), math.sin(a)])
            far = float(u.max()) + r * 0.3
            ring.append((math.cos(a) * far, math.sin(a) * far, z * L))
        s.body.tube(ring, r * 0.55, s.of("metal"), 8)
        for q in ring[::3]:
            s.body.box((r * 2.4, r * 2.4, r * 2.0), s.of("mark"), r * 0.1, matrix=pointing(
                q, (q[0], q[1], 0.0)))
    for way in ((1, 0.1, 0.25), (-1, 0.1, 0.1), (1, -0.1, -0.35), (-1, -0.05, -0.25)):  # the ways in
        at, n = out(way)
        w, h, d = 0.075 * L, 0.030 * L, 0.055 * L
        e = 1 if way[0] > 0 else -1
        x = e * (abs(float(at[0])) + 0.012 * L)
        for yy, a in ((h * 0.66, h * 0.32), (-h * 0.66, h * 0.32)):
            s.body.box((d * 2.0, a, w * 1.25), s.of("second", "plating"), h * 0.03, (x - e * d, float(at[1]) + yy,
                                                                                    float(at[2])))
        for zz in (-0.56, 0.56):
            s.body.box((d * 2.0, h * 1.02, w * 0.13), s.of("second", "plating"), h * 0.03,
                       (x - e * d, float(at[1]), float(at[2]) + zz * w))
        s.hangar((x, float(at[1]), float(at[2])), (e, 0, 0), (w, h, d), h * 0.3, (4, 2, w * 0.18))
    for i in range(24):
        at, n = out(rng.normal(size=3))
        s.mount(tuple(at - n * r * 0.4), tuple(n), r * 1.5)
    at, n = out((0, 1, 0.55))
    turret(s, float(at[2]), float(at[1]) - r, 0.030 * L, r)
    s.eye = (0.0, float(at[1]) + 0.028 * L, float(at[2]) + 0.02 * L)
    at, n = out((-1, 0.4, 0.45))
    s.airlock(tuple(at), (-1.0, 0.0, 0.0), 2.6)


__all__ = ["HUES", "colony", "dress", "paint"]
