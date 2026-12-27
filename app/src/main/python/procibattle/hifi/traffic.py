"""What drives about a cyber city, in high detail: cars on wheels, and cars that hover.

    s = traffic.make("saloon", 2, detail=1.0)        # a Car: .body (a geo.Solid), .lights, .size; its nose along +z,
                                                     #   the ground (or the air it rides on) at y = 0
    traffic.KINDS, traffic.HOVER, traffic.PAINTS     # what there is, which of them hover, and the colours

.lights: [(at, colour)] for glows. Designs are invented; there are no badges and no lettering."""
import math

import numpy as np

from .arcology import Piece
from .geo import place

# length, width, height, seats
KINDS = {"runabout": (3.6, 1.7, 1.55, 2), "saloon": (4.9, 1.95, 1.45, 4), "van": (5.6, 2.1, 2.45, 2),
         "hauler": (9.6, 2.5, 3.5, 2), "patrol": (5.0, 2.0, 1.5, 4), "skimmer": (4.4, 2.0, 1.2, 2),
         "glider": (5.6, 2.2, 1.45, 4), "lifter": (8.4, 2.9, 2.7, 2), "warden": (5.4, 2.2, 1.5, 4)}
HOVER = ("skimmer", "glider", "lifter", "warden")
LAW = ("patrol", "warden")
PAINTS = ((0.55, 0.56, 0.58), (0.09, 0.10, 0.12), (0.52, 0.07, 0.06), (0.10, 0.22, 0.42), (0.66, 0.47, 0.08),
          (0.10, 0.36, 0.33), (0.62, 0.60, 0.55), (0.34, 0.12, 0.38))
GLASS, WHITE, RED = ("paint", (0.022, 0.028, 0.036)), ("lit", (1.0, 0.96, 0.88), 3.2), ("lit", (1.0, 0.05, 0.06), 2.6)


class Car(Piece):
    """What make() gives (see the module doc)."""

    def __init__(self, kind, paint, detail):
        super().__init__(kind, paint, detail, KINDS[kind][0])
        self.size, self.hover, self.macro = KINDS[kind][:3], kind in HOVER, 0.0
        c = PAINTS[paint % len(PAINTS)] if kind not in LAW else (0.70, 0.72, 0.76)
        self.look = dict(self.look, main=c, second=tuple(0.35 * v for v in c), dark=(0.05, 0.05, 0.06),
                         metal=(0.52, 0.53, 0.55), glow=(0.25, 0.75, 1.0) if paint % 2 else (1.0, 0.45, 0.15))
        self.coat, self.trim = ("paint", c), ("composite", (0.07, 0.07, 0.08))
        self.fine = detail > 0.6

    def shell(self, rows, look, n=(3.4, 3.0), k=None):
        """(A sheet of its points.) A smooth hull through rows of (z, half width, top, bottom, middle's height)."""
        return self._sheet(rows, n, look, np.linspace(rows[0][0], rows[-1][0], k or (26 if self.fine else 11)),
                           36 if self.fine else 16)

    def _sheet(self, rows, n, look, zs, m):
        r = np.array([q[:5] for q in rows], float)
        zz = np.asarray(zs)
        # rounder between the rows than straight lines are
        cols = []
        for i in range(1, 5):
            v = np.interp(zz, r[:, 0], r[:, i])
            for _ in range(2):
                v[1:-1] = (v[:-2] + 2 * v[1:-1] + v[2:]) / 4
            cols.append(v)
        w, top, low, mid = cols
        a = np.linspace(0, 2 * math.pi, m + 1)
        c, s = np.cos(a), np.sin(a)
        x = np.sign(c) * np.abs(c)**(2 / n[0])
        y = np.sign(s) * np.abs(s)**(2 / n[1])
        p = np.stack([w[:, None] * x, mid[:, None] + np.where(y > 0, y * top[:, None], y * low[:, None]),
                      np.repeat(zz[:, None], m + 1, 1)], -1)
        self.body.grid(p, look, round_=True)
        for k, way in ((0, -1), (-1, 1)):
            q = p[k][:-1]
            mid_ = q.mean(0)
            tri = np.stack([np.repeat(mid_[None], m, 0), q, np.roll(q, -1, 0), np.roll(q, -1, 0)], 1)
            self.body.quads(tri if way > 0 else tri[:, [0, 2, 1, 1]], look)
        return p

    def roof(self, p, a, b, wide=0.8):
        """The top of a cabin, from a to b along it (shares), and the frames that go down from it. Gives how high."""
        n, m = p.shape[0], p.shape[1] - 1
        i, j = round(a * (n - 1)), round(b * (n - 1)) + 1
        k = max(1, round(m / 4 * wide))
        up = np.array([0, 0.012, 0])
        self.body.grid((p[i:j, m // 4 - k:m // 4 + k + 1] + up)[:, ::1], self.coat)
        for q in (i, (i + j) // 2, j - 1):
            for e in (0, 1):
                t = p[q, :m // 4 + 1] if e else p[q, m // 4:m // 2 + 1]
                self.body.tube(t + np.where(t[:, :1] > 0, 0.008, -0.008) * (1, 0, 0), 0.03, self.coat, 5)
        return float(p[(i + j) // 2, :, 1].max())

    def patch(self, p, a, b, mid, half, look, off=0.012):
        """Some of a sheet over again, in another look: a to b along it, `half` either side of a way round it (0.25: its
        top)."""
        n, m = p.shape[0], p.shape[1] - 1
        i, j, c, k = round(a * (n - 1)), round(b * (n - 1)) + 1, round(mid * m), max(1, round(half * m))
        q = p[i:j, c - k:c + k + 1].copy()
        q[:, :, 1] += off
        q[:, :, 2] += off * 1.5
        self.body.grid(q, look)

    def wheel(self, x, z, r, w):
        n = 28 if self.fine else 10
        for e in (-1, 1):
            m = place((e * x, r, z), roll=-90 * e)
            self.body.lathe([(r * 0.62, -w / 2), (r * 0.94, -w / 2), (r, -w * 0.32), (r, w * 0.32), (r * 0.94, w / 2),
                             (r * 0.66, w / 2)], ("rubber", (0.06, 0.06, 0.065)), n, m)
            self.body.lathe([(r * 0.66, w * 0.46), (r * 0.60, w * 0.30), (r * 0.20, w * 0.34), (0, w * 0.40)],
                            ("metal", (0.45, 0.46, 0.48)), n, m)
            if self.fine:
                for i in range(5):
                    self.body.box((r * 0.10, 0.03, r * 0.50), ("metal", (0.70, 0.70, 0.72)), 0.008,
                                  matrix=m @ place((0, w * 0.36, 0), yaw=72 * i) @ place((0, 0, r * 0.38)))
                self.body.lathe([(r * 0.64, w * 0.47), (r * 0.67, w * 0.51), (r * 0.70, w * 0.47)], self.shine, n, m)

    def pod(self, x, z, r, y=0.0):
        """What holds it up, if it hasn't wheels."""
        n = 26 if self.fine else 10
        for e in (-1, 1):
            m = place((e * x, y, z))
            self.body.lathe([(r * 0.55, 0.06), (r * 0.98, 0.02), (r, 0.12), (r * 0.86, 0.34), (r * 0.40, 0.42),
                             (0, 0.42)],
                            self.trim, n, m)
            self.body.lathe([(0, 0.10), (r * 0.56, 0.07)], self.shine, n, m)
            if self.fine:
                self.body.lathe([(r * 0.97, 0.13), (r * 1.03, 0.16), (r * 0.98, 0.19)], self.shine, n, m)

    def lamps(self, x, y, z, w, back, yb, h=0.07):
        for e in (-1, 1):
            self.body.box((w, h, 0.10), WHITE, 0.01, matrix=place((e * x, y, z), yaw=e * 14))
            self.body.box((w * 1.1, h, 0.08), RED, 0.01, matrix=place((e * x, yb, back), yaw=-e * 8))
            self.lights += [((e * x, y, z + 0.1), (1.0, 0.96, 0.88)), ((e * x, yb, back - 0.1), (1.0, 0.05, 0.06))]


def make(kind, paint=0, detail=1.0):
    """A Car (see the module doc)."""
    if kind not in KINDS:
        raise ValueError(f"unknown car {kind!r}: use one of {tuple(KINDS)}")
    s = Car(kind, int(paint), detail)
    b, (L, W, H) = s.body, s.size
    h, w = L / 2, W / 2
    if kind in ("runabout", "saloon", "patrol"):
        r = 0.36 if kind != "runabout" else 0.33
        low, belt = 0.24, H * 0.60
        mid = (low + belt) / 2
        t = (belt - low) / 2
        s.shell([(-h, w * 0.80, t * 0.60, t * 0.55, mid + 0.06), (-h * 0.86, w * 0.95, t * 0.98, t * 0.92, mid),
                 (-h * 0.3, w, t, t, mid), (h * 0.3, w, t * 0.96, t, mid), (h * 0.78, w * 0.95, t * 0.72, t * 0.95,
                                                                            mid),
                 (h, w * 0.74, t * 0.30, t * 0.70, mid - 0.05)], s.coat, (5.0, 3.6))
        long = 0.62 if kind != "runabout" else 0.72
        c = -0.06 * L
        cab = s.shell([(c - h * long, w * 0.66, 0.05, 0.1, belt - 0.02), (c - h * long * 0.55, w * 0.78, H - belt, 0.1,
                                                                          belt - 0.02),
                 (c + h * long * 0.12, w * 0.78, H - belt, 0.1, belt - 0.02),
                 (c + h * long * 0.92, w * 0.72, 0.05, 0.1, belt - 0.02)], GLASS, (3.6, 2.6))
        roof = s.roof(cab, 0.24, 0.62)
        for z in (-h * 0.62, h * 0.62):
            s.wheel(w - 0.08, z, r, 0.24)
            if s.fine:
                for e in (-1, 1):  # arches
                    b.lathe([(r * 1.08, -0.02), (r * 1.22, -0.02), (r * 1.22, 0.05), (r * 1.08, 0.05)], s.trim, 20,
                            place((e * (w - 0.02), r, z), roll=-90 * e))
        b.box((W * 0.98, 0.10, L * 0.72), s.trim, 0.03, (0, low + 0.03, 0))
        s.lamps(w * 0.66, mid + 0.02, h * 0.965, W * 0.24, -h * 0.985, mid + 0.12)
        b.box((W * 0.52, 0.12, 0.06), ("grille", (0.10, 0.10, 0.11)), 0.01, (0, mid - 0.14, h * 0.99))
        if s.fine:
            for e in (-1, 1):
                b.box((0.20, 0.12, 0.10), s.coat, 0.03, (e * (w + 0.05), belt + 0.06, c + h * long * 0.62))
                b.box((0.02, 0.03, L * 0.40), ("metal", (0.5, 0.5, 0.52)), 0, (e * (w + 0.001), belt - 0.10, c))
                b.box((0.02, 0.035, 0.18), ("metal", (0.6, 0.6, 0.62)), 0.005, (e * (w + 0.01), belt - 0.16, c - 0.1))
            b.box((W * 0.7, 0.05, 0.05), s.shine, 0.01, (0, belt - 0.05, -h * 0.995))
    elif kind in ("van", "hauler"):
        r, cab = (0.40, 1.9) if kind == "van" else (0.52, 2.3)
        top = H if kind == "van" else H * 0.86
        z0 = h - cab
        nose = s.shell([(z0, w, (top - 0.35) / 2, (top - 0.35) / 2, 0.35 + (top - 0.35) / 2),
                 (h - 0.7, w, (top - 0.40) / 2, (top - 0.35) / 2, 0.35 + (top - 0.40) / 2),
                 (h - 0.1, w * 0.95, (top - 1.2) / 2, (top - 0.9) / 2, 0.35 + (top - 1.1) / 2),
                 (h, w * 0.9, 0.35, 0.35, 0.80)], s.coat, (7, 6))
        s.patch(nose, 0.70, 0.93, 0.25, 0.12, GLASS)
        for e in (-1, 1):
            b.box((0.05, top * 0.24, cab * 0.42), GLASS, 0.01, (e * w * 1.0, top * 0.70, h - cab * 0.55))
        size = (W, H - 0.55, L - cab - 0.12)
        b.box(size, ("plating", s.look["main"]) if kind == "hauler" else s.coat, 0.08,
              (0, 0.5 + size[1] / 2, -cab / 2 - 0.05))
        b.box((W * 0.9, 0.24, L * 0.92), s.trim, 0.02, (0, 0.46, -0.1))
        for z in ((-h * 0.60, h * 0.62) if kind == "van" else (-h * 0.78, -h * 0.52, h * 0.70)):
            s.wheel(w - 0.14, z, r, 0.30)
        s.lamps(w * 0.72, 0.85, h * 0.985, 0.40, -h + 0.0, 0.85, 0.12)
        b.box((W * 0.7, 0.30, 0.06), ("grille", (0.10, 0.10, 0.11)), 0.01, (0, 0.62, h * 0.995))
        if s.fine:
            b.box((W * 0.92, 0.05, 0.05), s.shine, 0.01, (0, H - 0.12, -h + 0.02))
            for e in (-1, 1):
                b.box((0.05, 0.05, size[2] * 0.96), s.shine, 0, (e * w * 1.005, 0.62, -cab / 2))
    else:
        big = kind == "lifter"
        y = 0.18
        if big:
            s.shell([(-h, w * 0.80, 0.5, 0.4, 0.85), (-h * 0.8, w * 0.90, 0.75, 0.55, 0.9),
                     (h * 0.5, w * 0.90, 0.75, 0.6, 0.9),
                     (h * 0.9, w * 0.70, 0.45, 0.5, 0.75), (h, w * 0.45, 0.2, 0.3, 0.7)], s.coat, (4, 3.4))
            b.box((W * 0.74, H - 1.55, L * 0.60), ("plating", s.look["main"]), 0.08,
                  (0, 1.5 + (H - 1.55) / 2, -L * 0.14))
            s.shell([(h * 0.28, w * 0.66, 0.9, 0.2, 1.4), (h * 0.50, w * 0.66, 0.85, 0.2, 1.4),
                     (h * 0.84, w * 0.5, 0.05, 0.2,
                                                                                                  1.35)], GLASS)
        else:
            t = 0.30
            s.shell([(-h, w * 0.42, 0.10, 0.10, y + 0.42), (-h * 0.82, w * 0.72, t * 0.9, t * 0.8, y + 0.38),
                     (-h * 0.2, w * 0.80, t * 1.1, t, y + 0.36), (h * 0.4, w * 0.70, t * 0.8, t * 0.9, y + 0.32),
                     (h * 0.86, w * 0.46, t * 0.36, t * 0.5, y + 0.26), (h, w * 0.20, 0.05, 0.08, y + 0.22)], s.coat,
                    (3.2, 2.6))
            top = H - y - 0.60
            c, k = (-0.05 * L, 0.52) if kind != "skimmer" else (-0.08 * L, 0.46)
            cab = s.shell([(c - h * k, w * 0.30, 0.05, 0.1, y + 0.62), (c - h * k * 0.4, w * 0.58, top, 0.1, y + 0.60),
                     (c + h * k * 0.2, w * 0.58, top * 0.96, 0.1, y + 0.60), (c + h * k * 1.05, w * 0.34, 0.04, 0.1,
                                                                             y + 0.54)], GLASS, (2.6, 2.3))
            roof = s.roof(cab, 0.20, 0.52, 0.5)
            for e in (-1, 1):
                b.box((0.05, 0.36 if kind != "skimmer" else 0.26, 0.80), s.coat, 0.02, matrix=place(
                    (e * w * 0.62, y + 0.78, -h * 0.80), roll=-e * 14, pitch=-16))
        rad = 0.52 if big else 0.42
        for z in ((-h * 0.66, 0.0, h * 0.62) if big else (-h * 0.58, h * 0.48)):
            s.pod(w - rad * 0.9, z, rad, 0.02)
            for e in (-1, 1):  # and what holds it on
                b.tube([(e * (w - rad * 0.9), 0.34, z), (e * w * 0.42, y + 0.40, z * 0.94)], [rad * 0.62, 0.22], s.coat,
                       14 if s.fine else 6)
        for e in (-1, 1):
            b.box((0.05, 0.05, L * 0.42), s.shine, 0.01, (e * w * (0.92 if big else 0.80), y + 0.36, 0))
        s.lamps(w * 0.34, y + (0.36 if not big else 0.55), h * (0.90 if not big else 0.965), W * 0.18, -h * 0.94,
                y + 0.50, 0.05)
        b.lathe([(0.16, 0), (0.20, 0.25), (0.15, 0.25), (0.12, 0.05), (0, 0.05)], ("metal", (0.3, 0.3, 0.32)), 20,
                place((0, y + 0.42, -h + 0.1), pitch=-90))
        b.disc(0.13, s.shine, (0, y + 0.42, -h - 0.02), (0, 0, -1), 16)
    if kind in LAW:  # its lights, one of each colour, and a dark band round it
        y = roof + 0.06
        z = -0.10 * L
        b.box((W * 0.62, 0.10, 0.26), s.trim, 0.02, (0, y, z))
        for e, c in ((-1, (1.0, 0.08, 0.08)), (1, (0.10, 0.30, 1.0))):
            b.box((W * 0.24, 0.13, 0.20), ("lit", c, 3.0), 0.03, (e * W * 0.17, y + 0.06, z))
            s.lights.append(((e * W * 0.17, y + 0.2, z), c))
        for e in (-1, 1):
            b.box((0.02, 0.20, L * 0.46), ("paint", (0.05, 0.13, 0.36)), 0,
                  (e * (w * (1.002 if kind == "patrol" else 0.80)), H * (0.48 if kind == "patrol" else 0.40),
                   -0.05 * L))
    return s


__all__ = ["HOVER", "KINDS", "LAW", "PAINTS", "Car", "make"]
