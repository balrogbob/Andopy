"""The shapes of the ships that people didn't build (see hulls): each maker's are its own from a fighter to a
dreadnought, so they're told apart by their outline alone.

aumbrel: a drop with horns that curve ahead round it. grown: a broad back with ribs, mandibles, flippers and a tail.
cut: a sheaf of crystals that fly together, touching nowhere. engine: blocks on a spine, booms, and four engines on
arms. Each takes a hulls.Ship and fills it in; whatever has a hangar carries it in an open front.
"""
import math

import numpy as np

from .geo import Solid, place

BROAD = {
    "interceptor": 0.8, "fighter": 1.0, "bomber": 1.3, "scout": 0.85, "shuttle": 1.4, "courier": 0.9, "corvette": 1.0,
    "gunship": 1.25, "freighter": 1.5, "miner": 1.35, "frigate": 0.85, "destroyer": 0.9, "hauler": 1.5, "cruiser": 0.95,
    "constructor": 1.0, "marauder": 1.2,
    "carrier": 1.4, "supercarrier": 1.5, "dreadnought": 1.35
}
# (along the back, on the flanks, under it): how many turrets, the first two on both sides
TURRETS = {
    "bomber": (1, 0, 0), "courier": (1, 0, 0), "corvette": (1, 1, 0), "gunship": (2, 1, 1), "freighter": (1, 0, 0),
    "marauder": (1, 1, 0),
    "miner": (1, 0, 0), "frigate": (2, 1, 1), "destroyer": (3, 2, 1), "hauler": (1, 1, 0), "cruiser": (4, 3, 2),
    "constructor": (2, 2, 0),
    "carrier": (4, 4, 3), "supercarrier": (6, 5, 4), "dreadnought": (7, 5, 4)
}
CELLS = {
    "frigate": 5.0, "destroyer": 7.5, "hauler": 9.0, "cruiser": 12.0, "constructor": 14.0, "carrier": 20.0, "supercarrier": 32.0,
    "dreadnought": 34.0
}
BAYS = {
    "destroyer": (0.080, 0.030), "cruiser": (0.080, 0.030), "carrier": (0.170, 0.050), "supercarrier": (0.180, 0.050),
    "dreadnought": (0.100, 0.030)
}  # (wide, high), in shares of its length


def _size(s):
    L = s.long
    return "S" if L < 32 else "M" if L < 100 else "L"


def _cell(s):
    return CELLS.get(s.kind) or (s.long * 0.042 if _size(s) == "S" else max(0.9, s.long * 0.026))


def _bay(s, f, z, y, cell):
    """The hangar in the open front of a hull that ends at z."""
    w, h = (v * s.long for v in BAYS[s.kind])
    v = np.linspace(0, 1, 49)  # the hull's face round the mouth
    edge = f.at(np.ones(49), v)
    way = edge - (0, y, z)
    way /= np.maximum(np.maximum(np.abs(way[:, :1]) / (w / 2), np.abs(way[:, 1:2]) / (h / 2)), 1e-9)
    inner = way * (1, 1, 0) + (0, y, z)
    s.body.grid(np.stack([edge, inner]), s.of("second", "plating" if s.look["stuff"] == "plating" else None),
                nor=np.broadcast_to((0.0, 0.0, 1.0), (2, 49, 3)))
    deep = {"carrier": 0.42, "supercarrier": 0.44}.get(s.kind, 0.2) * s.long
    if s.kind in ("carrier", "supercarrier"):
        pads = 3, 6 if s.kind == "carrier" else 9, min(w / 3, 60.0) * 0.72
    else:
        big = min(h * 2.0, w * 0.8, deep * 0.45)
        pads = max(1, int(w / big * 0.7)), 2, big * 0.8
    s.hangar((0, y, z), (0, 0, 1), (w, h, deep), cell, pads)


def _fit(s, f, cell, legs=None, eye=None):
    """What every ship has: turrets, an airlock, lights, and legs and a way down if it lands."""
    L, size = s.long, _size(s)
    back, flank, under = TURRETS.get(s.kind, (0, 0, 0))
    big = (0.026 if size != "L" else {"frigate": 0.020, "destroyer": 0.017, "cruiser": 0.014, "carrier": 0.010}.get(
        s.kind, 0.0085)) * L

    def on(u, v, k=1.0, both=True):
        s.mount(tuple(f.at(u, v)), tuple(f.normal(u, v)), big * k, both)

    if back == 1:
        on(0.45, 0.5, both=False)
    else:
        for u in np.linspace(0.25, 0.78, back):
            on(u, 0.42)
    for u in np.linspace(0.35, 0.7, flank) if flank else ():
        on(u, 0.27, 0.85)
    for u in np.linspace(0.3, 0.7, under) if under else ():
        on(u, 0.08, 0.85)
    if size == "S":
        s.airlock(tuple(f.at(0.42, 0.0)), (0, -1, 0), 0.026 * L)
    else:
        s.airlock(tuple(f.at(0.55, 0.75)), (-1.0, 0.0, 0.0), 1.7 if size == "M" else 2.6)
    if size == "M":
        s.docks.append((tuple(f.at(0.5, 0.0)), (0.0, -1.0, 0.0)))
    for u in (0.3, 0.75) if size == "L" else (0.5, ):
        p = f.at(u, 0.25)
        s.light((p[0] * 1.02, p[1], p[2]), (0.1, 1.0, 0.2), both=True)
    p = f.at(0.2, 0.5)
    s.light((p[0], p[1] + 0.004 * L, p[2]), (1.0, 1.0, 1.0), 1.0)
    if size == "L":
        q = f.at(0.8, 0.5)
        s.eye = eye or (0.0, float(q[1]) + 0.01 * L, float(q[2]))
        return
    low = float(min(f.at(u, 0.0)[1] for u in np.linspace(0.1, 0.9, 9)))
    foot = low - (0.045 * L if size == "S" else max(2.2, 0.032 * L))
    s.legs(legs, foot, L * (0.007 if size == "S" else 0.0055))
    if size == "M":
        z = float(f.z0 + f.length * 0.6)
        s.way_down(z, float(f.at(0.6, 0.0)[1]) + 0.1, foot)


def aumbrel(s):
    L, a, size, cell, rng = s.long, BROAD[s.kind], _size(s), _cell(s), s.rng
    bay = s.kind in BAYS
    w, h = 0.062 * a, (0.050 if size != "L" else 0.040) * a
    if bay:
        w, h = BAYS[s.kind][0] * 0.66, BAYS[s.kind][1] * 0.95
    rows = [(-0.44, w * 0.16, h * 0.18, h * 0.16), (-0.36, w * 0.62, h * 0.62, h * 0.5), (-0.20, w, h, h * 0.9),
            (0.0, w * 1.02, h * 0.95, h * 0.9)]
    end = 0.20
    if bay:
        end = {"carrier": 0.16, "supercarrier": 0.18}.get(s.kind, 0.12)
        rows += [(end, BAYS[s.kind][0] * 0.60, BAYS[s.kind][1] * 0.78, BAYS[s.kind][1] * 0.78)]
    else:
        rows += [(0.12, w * 0.72, h * 0.62, h * 0.66), (0.22, w * 0.3, h * 0.2, h * 0.3, -0.004),
                 (0.26, w * 0.06, h * 0.05, h * 0.05, -0.006)]
    f = s.loft(rows, mouth=bay)
    s.clad(f, cell, stripe=(0.12, 0.16), windows=0.4 if size != "S" else 0.0)
    if bay:
        _bay(s, f, end * L, 0.0, cell)
    # the horns
    reach = float(rng.uniform(0.9, 1.1)) * (0.20 if size == "S" else 0.17) * (0.7 + 0.3 * a)
    if bay:
        reach = max(reach, w * 1.75)
    tiers = [0.0] if size == "S" or s.kind in ("courier", "frigate", "hauler", "shuttle") else [0.55, -0.55]
    if s.kind in ("supercarrier", "dreadnought"):
        tiers = [1.0, 0.0, -1.0]
    for t in tiers:
        k = 1.0 if t == 0 else 0.82
        y = t * h * 1.0
        thick = (0.030 if len(tiers) == 1 else 0.022) * (0.6 + 0.4 * a)
        horn = [(-0.40, thick * 0.3, 0.004, 0.004, y * 0.8, w * 0.62),
                (-0.33, thick * 1.2, 0.012, 0.012, y * 0.9, w * 0.85),
                (-0.20, thick * 1.5, 0.017, 0.015, y * 1.1, reach * k * 0.72),
                (-0.02, thick * 1.2, 0.016, 0.013, y * 1.35, reach * k),
                (0.18, thick * 0.85, 0.012, 0.010, y * 1.35, reach * k * 0.93),
                (0.36, thick * 0.5, 0.008, 0.007, y * 1.2, reach * k * 0.66),
                (0.50, thick * 0.08, 0.001, 0.001, y * 1.0, reach * k * 0.38)]
        g = s.loft(horn, mirrored=True)
        s.clad(g, cell * 0.8, [(0, 1, 0, 1)], stripe=(0.86, 0.93), windows=0.15 if size == "L" else 0.0)
        p = g.at(0.93, 0.0)
        if size != "L":
            s.gun((float(p[0]), float(p[1]), float(p[2])), 0.09 * L, 0.0045 * L)
            s.gun((-float(p[0]), float(p[1]), float(p[2])), 0.09 * L, 0.0045 * L)
        # a glowing line along the inside of the horn
        u = np.linspace(0.3, 0.9, 24)
        s.body.both(Solid().tube(g.at(u, np.full(24, 0.75)), 0.0016 * L, s.shine, 6))
    r = 0.044 * a * L if not bay else h * 0.8 * L
    s.nozzle((0, 0, -0.43 * L), r * (0.9 if size != "L" else 0.8), 0.05 * L)
    s.nozzle((w * 0.95 * L, 0, -0.36 * L), r * 0.42, 0.07 * L)
    if size != "S":
        s.nozzle((w * 0.5 * L, h * 0.75 * L, -0.38 * L), r * 0.30, 0.06 * L)
        s.nozzle((w * 0.5 * L, -h * 0.75 * L, -0.38 * L), r * 0.30, 0.06 * L)
    s.wing((w * 0.2 * L, h * 0.7 * L, -0.24 * L), (w * 0.9 * L, h * L + 0.10 * L, -0.38 * L), (0.18 * L, 0.05 * L),
           0.018 * L)
    if size != "L":
        z = 0.06 * L
        top = float(f.at((z - f.z0) / f.length, 0.5)[1])
        s.canopy(z, top - 0.018 * L, w * L * 1.05, h * L * (0.85 if size == "S" else 0.6),
                 0.24 * L if size == "S" else 0.15 * L, 3)
    else:
        z = -0.12 * L
        top = float(f.at((z - f.z0) / f.length, 0.5)[1])
        s.tower(z, top - 0.004 * L, 0.05 * L, cell)
    s.masts([(0, float(f.at(0.3, 0.5)[1]), -0.27 * L), (0.01 * L, float(f.at(0.5, 0.5)[1]), -0.1 * L)], 0.05 * L)
    _fit(s, f, cell, [(0.0, -h * 0.6 * L, 0.10 * L), (w * 0.7 * L, -h * 0.5 * L, -0.22 * L)])


def grown(s):
    L, a, size, cell, rng = s.long, BROAD[s.kind], _size(s), _cell(s), s.rng
    bay = s.kind in BAYS
    w, h = (0.125 if size == "S" else 0.105) * (0.55 + 0.45 * a), (0.050 if size != "L" else 0.036) * (0.5 + 0.5 * a)
    if bay:
        w, h = max(w, BAYS[s.kind][0] * 0.85), max(h, BAYS[s.kind][1] * 1.1)
    bend = float(rng.uniform(0.01, 0.03))
    rows = [(-0.50, 0.003, 0.003, 0.003, bend * 2.0), (-0.40, 0.012, 0.012, 0.012, bend * 1.3),
            (-0.28, w * 0.30, h * 0.5, h * 0.4, bend * 0.5), (-0.14, w * 0.86, h * 0.95, h * 0.6),
            (0.04, w, h, h * 0.65), (0.18, w * 0.80, h * 0.85, h * 0.62, -0.004)]
    end = 0.24
    if bay:
        rows += [(end, BAYS[s.kind][0] * 0.60, BAYS[s.kind][1] * 0.8, BAYS[s.kind][1] * 0.8)]
    else:
        rows += [(0.28, w * 0.48, h * 0.6, h * 0.5, -0.008), (0.36, w * 0.22, h * 0.3, h * 0.25, -0.012),
                 (0.39, w * 0.05, 0.004, 0.004, -0.014)]
    f = s.loft(rows, mouth=bay)
    s.clad(f, cell, stripe=(0.86, 0.90) if not bay else None)
    if bay:
        _bay(s, f, end * L, 0.0, cell)
    # ribs over the back
    n = {"S": 7, "M": 9, "L": 13}[size]
    for u in np.linspace(0.30, 0.82, n):
        v = np.linspace(0.16, 0.84, 25)
        p, nn = f.at(np.full(25, u), v), f.normal(np.full(25, u), v)
        fat = L * 0.0055 * (1.0 if size != "L" else 0.8)
        s.body.tube(p + nn * fat * 0.5, fat * (0.35 + 0.65 * np.sin(np.linspace(0, math.pi, 25))),
                    s.of("mark", "shell"), 8)
    # mandibles, and more of them on what's big
    out = w * 0.55 if not bay else BAYS[s.kind][0] * 0.62
    for i, y in enumerate((0.0, ) if size != "L" else (0.6, -0.6)):
        q = [(0.16, 0.010, 0.016, 0.014, y * h, out * 1.0), (0.26, 0.016, 0.018, 0.016, y * h * 1.1, out * 1.30),
             (0.38, 0.012, 0.013, 0.012, y * h * 0.9, out * 1.22), (0.47, 0.005, 0.006, 0.006, y * h * 0.4, out * 0.75),
             (0.50, 0.001, 0.001, 0.001, y * h * 0.2, out * 0.52)]
        g = s.loft(q, mirrored=True)
        s.clad(g, cell * 0.6, [(0, 1, 0, 1)], main="second")
        p = g.at(0.55, 0.05)
        if size != "L":
            s.gun((float(p[0]), float(p[1]), float(p[2])), 0.10 * L, 0.005 * L)
            s.gun((-float(p[0]), float(p[1]), float(p[2])), 0.10 * L, 0.005 * L)
        for u in (0.35, 0.55, 0.72):  # its teeth
            p = g.at(u, 0.75)
            s.body.both(Solid().lathe([(0.007 * L, 0), (0.004 * L, 0.012 * L), (0, 0.028 * L)], s.of("metal", "shell"),
                                      8, place(tuple(p), roll=70, pitch=-20)))
    # flippers
    r = (0.17 + 0.05 * a) * L
    s.wing((w * 0.75 * L, 0, 0.06 * L), (w * L + r * 0.62, -0.05 * L, -0.12 * L), (0.20 * L, 0.05 * L), 0.024 * L)
    s.wing((w * 0.7 * L, 0, -0.10 * L), (w * L + r * 0.42, -0.07 * L, -0.30 * L), (0.14 * L, 0.03 * L), 0.020 * L)
    s.wing((w * 0.4 * L, h * 0.6 * L, -0.14 * L), (w * 0.9 * L, h * L + 0.07 * L, -0.30 * L), (0.13 * L, 0.03 * L),
           0.016 * L, mark=False)
    # engines under the tail, and lights along its sides like eyes
    r = h * L * (0.42 if size != "L" else 0.36)
    s.nozzle((w * 0.42 * L, -h * 0.05 * L, -0.24 * L), r, 0.07 * L)
    if size != "S":
        s.nozzle((w * 0.70 * L, -h * 0.05 * L, -0.19 * L), r * 0.7, 0.06 * L)
    for u in np.linspace(0.44, 0.74, 5 if size != "L" else 12):
        p, q = f.at(u, 0.22), f.normal(u, 0.22)
        s.body.both(Solid().ball(0.0042 * L * (1.0 if size != "L" else 0.6), s.shine, tuple(p + q * 0.001 * L), 6, 10))
    if size != "L":
        z = 0.24 * L
        top = float(f.at((z - f.z0) / f.length, 0.5)[1])
        s.canopy(z, top - 0.02 * L, w * L * 0.55, h * L * 0.7, 0.16 * L if size == "S" else 0.10 * L, 2)
    else:
        s.tower(-0.02 * L, h * 0.92 * L, 0.05 * L, cell)
    s.masts([(0, float(f.at(u, 0.5)[1]) * 0.98, float(f.at(u, 0.5)[2])) for u in np.linspace(0.3, 0.7, 5)], 0.045 * L)
    _fit(s, f, cell, [(w * 0.3 * L, -h * 0.3 * L, 0.18 * L), (w * 0.6 * L, -h * 0.35 * L, -0.12 * L)])


def cut(s):
    L, a, size, cell, rng = s.long, BROAD[s.kind], _size(s), _cell(s), s.rng
    bay = s.kind in BAYS
    w, h = 0.066 * a, 0.060 * a
    if bay:
        w, h = max(0.06, BAYS[s.kind][0] * 0.95), max(0.05, BAYS[s.kind][1] * 1.4)
        end = 0.16
        rows = [(-0.42, w * 0.16, h * 0.16, h * 0.16), (-0.14, w * 1.05, h * 1.05, h * 0.95), (end, w, h, h)]
    else:
        rows = [(-0.42, w * 0.18, h * 0.18, h * 0.18), (-0.12, w, h, h * 0.8), (0.14, w * 0.62, h * 0.62, h * 0.55),
                (0.46, 0.0015, 0.0015, 0.0015)]
    f = s.loft(rows, mouth=bay)
    s.clad(f, cell, stripe=(0.60, 0.66))
    if bay:
        _bay(s, f, end * L, 0.0, cell)
    # the others round it: as many on one side as the other, each its own length
    n = {"S": 2, "M": 3, "L": 4}[size] + (s.kind in ("dreadnought", "supercarrier", "hauler"))
    for i in range(n):
        t = math.radians(-62 + 124 * (i + 0.5) / n + float(rng.uniform(-7, 7)))
        out = (w * 1.75 + float(rng.uniform(0.0, 0.03))) if abs(math.sin(t)) < 0.6 else w * 1.6
        x, y = out * math.cos(t) + 0.012, max(h, w) * 1.75 * math.sin(t)
        k = float(rng.uniform(0.75, 1.2)) * (0.028 if size == "S" else 0.024) * (0.6 + 0.4 * a)
        long = float(rng.uniform(0.34, 0.56)) + (0.14 + 0.12 * (i == n // 2) if bay else 0.0)
        z = float(rng.uniform(-0.40, -0.26)) + (0.10 if abs(math.sin(t)) < 0.5 else 0.0)
        tilt = float(rng.uniform(0.0, 0.03))
        q = [(z, k * 0.15, k * 0.15, k * 0.15, y - tilt * (y > 0) + tilt * (y < 0), x - tilt),
             (z + long * 0.34, k, k * 1.25, k * 1.1, y, x), (z + long * 0.6, k * 0.7, k * 0.8, k * 0.75, y, x),
             (z + long, 0.001, 0.001, 0.001, y * 0.9, x * 0.93)]
        g = s.loft(q, mirrored=True)
        s.clad(g, cell * 0.85, [(0, 1, 0, 1)], main="main" if i % 2 else "second", stripe=(0.9, 1.0))
        c = f.at((min(max((z + long * 0.34) * L, f.z0), f.z1) - f.z0) / f.length, 0.25 + 0.2 * math.sin(t))
        c, e = np.asarray(c), np.array([x * L, y * L, (z + long * 0.34) * L])
        s.body.both(Solid().tube([c * 0.99, (c + e) / 2 + (0, 0, 0.01 * L), e], 0.0022 * L, s.shine,
                                 5))  # what holds them
        s.nozzle((x * L - tilt * L, (y - tilt * np.sign(y)) * L, z * L), k * 0.42 * L, 0.02 * L)
        if size != "L" and i < 2:
            s.guns += [(x * 0.93 * L, y * 0.9 * L, (z + long) * L), (-x * 0.93 * L, y * 0.9 * L, (z + long) * L)]
    s.nozzle((0, 0, -0.42 * L), w * 0.45 * L, 0.05 * L)
    if size != "L":
        z = 0.08 * L
        top = float(f.at((z - f.z0) / f.length, 0.5)[1])
        s.canopy(z, top - 0.03 * L, w * L * 0.62, h * L * 0.62, 0.24 * L if size == "S" else 0.15 * L, 2)
    else:
        s.tower(-0.1 * L, h * 0.9 * L, 0.05 * L, cell)
    s.masts([(0, float(f.at(0.3, 0.5)[1]) * 0.95, -0.2 * L)], 0.07 * L)
    _fit(s, f, cell, [(0.0, -h * 0.4 * L, 0.12 * L), (w * 0.45 * L, -h * 0.4 * L, -0.20 * L)])


def engine(s):
    L, a, size, cell, rng = s.long, BROAD[s.kind], _size(s), _cell(s), s.rng
    bay = s.kind in BAYS
    w, h = 0.070 * a, 0.062 * (0.6 + 0.4 * a)
    if bay:
        w, h = max(w, BAYS[s.kind][0] * 0.66), max(h, BAYS[s.kind][1] * 0.95)
    end = 0.22 if bay else 0.30
    f = s.loft([(-0.10, w * 0.8, h * 0.8, h * 0.8), (-0.07, w, h, h), (end - 0.03, w, h, h),
                (end, w * (0.92 if bay else 0.75), h * 0.9, h * 0.9)], mouth=bay)
    s.clad(f, cell, stripe=(0.70, 0.76))
    if bay:
        _bay(s, f, end * L, 0.0, cell)
    else:  # a face: a plate with one great eye
        s.body.box((w * 1.4 * L, h * 1.7 * L, 0.012 * L), s.of("dark", "plating"), 0.002 * L, (0, 0, end * L))
        m = place((0, 0, (end + 0.004) * L), pitch=90)
        r = h * 0.52 * L
        s.body.lathe([(r * 1.35, 0), (r * 1.35, r * 0.25), (r * 1.05, r * 0.45), (r, r * 0.2)], s.of("metal"), 32, m)
        s.body.ball(r * 1.0, ("lit", s.look["glow"], 0.9), (0, 0, (end + 0.004) * L), 10, 28, (1, 1, 0.45))
        s.body.ball(r * 0.4, ("lit", (1.0, 0.9, 0.8), 4.0), (0, 0, (end + 0.004) * L + r * 0.36), 8, 16, (1, 1, 0.5))
    # the spine, the block at its back, and square frames between
    g = s.loft([(-0.26, w * 0.34, h * 0.34, h * 0.34), (-0.06, w * 0.34, h * 0.34, h * 0.34)])
    s.clad(g, cell * 0.7, main="dark", second="metal", bits=1.4)
    b = s.loft([(-0.44, w * 0.7, h * 0.75, h * 0.75), (-0.41, w * 0.95, h, h), (-0.27, w * 0.95, h, h),
                (-0.25, w * 0.7, h * 0.75, h * 0.75)])
    s.clad(b, cell, main="second", second="main")
    t = 0.008 * L
    for z in np.linspace(-0.225, -0.115, 4 if size != "S" else 3) * L:
        x, y = w * 0.8 * L, h * 0.85 * L
        s.body.boxes([(0, y, z), (0, -y, z), (x, 0, z), (-x, 0, z)],
                     [(2 * x + t, t, t * 1.3)] * 2 + [(t, 2 * y, t * 1.3)] * 2, s.of("main", "plating"), t * 0.15)
    s.body.boxes([(i * w * 0.8 * L, j * h * 0.85 * L, -0.17 * L) for i in (-1, 1) for j in (-1, 1)],
                 [(t, t, 0.18 * L)] * 4, s.of("metal"), t * 0.15)
    # booms ahead
    reach = float(rng.uniform(0.44, 0.5))
    for y in (0.0, ) if size == "S" or bay else (0.55, -0.55):
        q = s.loft([(0.02, 0.013, h * 0.40, h * 0.40, y * h, w + 0.014),
                    (reach - 0.05, 0.012, h * 0.32, h * 0.32, y * h, w + 0.014),
                    (reach, 0.007, h * 0.12, h * 0.12, y * h, w + 0.014)], mirrored=True)
        s.clad(q, cell * 0.7, [(0, 1, 0, 1)], stripe=(0.93, 1.0))
        if size != "L":
            s.gun(((w + 0.014) * L, y * h * L, (reach - 0.01) * L), 0.09 * L, 0.006 * L)
            s.gun((-(w + 0.014) * L, y * h * L, (reach - 0.01) * L), 0.09 * L, 0.006 * L)
    # four engines on arms
    out = (0.15 if size == "S" else 0.12) * (0.7 + 0.3 * a) + w * 0.6
    r = (0.036 if size == "S" else 0.030) * (0.6 + 0.4 * a) * L
    for j in (1, -1):
        e = np.array([out * 0.86, j * out * 0.62, -0.30]) * L
        s.wing((w * 0.6 * L, j * h * 0.5 * L, -0.34 * L), (e[0], e[1], -0.30 * L), (0.10 * L, 0.08 * L), 0.028 * L,
               cell * 0.8, mark=False)
        q = s.loft([(-0.38, r / L, r / L, r / L, e[1] / L, e[0] / L), (-0.18, r / L, r / L, r / L, e[1] / L, e[0] / L),
                    (-0.14, r * 0.6 / L, r * 0.6 / L, r * 0.6 / L, e[1] / L, e[0] / L)], mirrored=True, n=(4, 4))
        s.clad(q, cell * 0.7, [(0, 1, 0, 1)], stripe=(0.80, 0.86))
        s.nozzle((e[0], e[1], -0.385 * L), r * 0.82, 0.02 * L)
        s.body.both(Solid().boxes([(e[0], e[1], v * L) for v in (-0.145, )], [(r * 1.0, r * 1.0, 0.012 * L)],
                                  s.of("dark", "grille")))
    if size == "L":
        s.nozzle((w * 0.4 * L, 0, -0.45 * L), h * 0.45 * L, 0.03 * L)
        s.tower(0.0, h * 0.98 * L, 0.045 * L, cell)
    s.masts([(w * 0.5 * L, h * 0.97 * L, 0.05 * L), (-w * 0.4 * L, h * 0.97 * L, 0.1 * L),
             (w * 0.2 * L, h * 0.97 * L, -0.3 * L)], 0.05 * L)
    if size != "L":
        s.eye = (0.0, h * 0.55 * L, (end - 0.02) * L)
    _fit(s, f, cell, [(w * 0.6 * L, -h * 0.8 * L, 0.20 * L), (w * 0.6 * L, -h * 0.8 * L, -0.33 * L)])


FORMS = {"aumbrel": aumbrel, "grown": grown, "cut": cut, "engine": engine}
