"""Hulls of somebody's own, drawn from what procibattle.designing says of them: hulls.make(designing.code("frigate",
{"fore": 14, "wings": 2}, "Long Night"), "aumbrel") comes here, with a hulls.Ship to fill, whose looks are its people's.
"""
import numpy as np

from .. import deepspace, designing
from .geo import Solid

# how wide and how high each size of ship is to its length, the plates on it, and how far its wings reach
SIZES = {
    "S": (0.090, 0.068, 0.042, 0.34), "M": (0.100, 0.078, 0.026, 0.30), "L": (0.090, 0.060, 0.026, 0.22),
    "XL": (0.105, 0.050, 0.019, 0.18), "XXL": (0.130, 0.050, 0.0145, 0.16)
}


def paint(s, v):
    """What its painter chose, in place of its people's colours."""
    new = {k: designing.HUES[v[k]] for k in ("main", "second", "mark") if v[k]}
    if v["glow"]:
        c = np.array(designing.HUES[v["glow"]], float)
        new["glow"] = tuple(float(q) for q in np.clip(c / c.max() * 0.95 + 0.05, 0.0, 1.0))
    s.look = dict(s.look, **new)


def draw(s, tower, trench, ramp):
    """Fills in a Ship. tower, trench and ramp are hulls' own."""
    v, L = designing.values(s.kind), s.long
    size = deepspace.spec_of(s.kind)["size"]
    paint(s, v)
    small, crewed, big = size == "S", size == "M", size not in "SM"
    wide, tall, plate, reach = SIZES[size]
    cell = max(0.5, L * plate)

    def of(k, low=0.55, high=1.45):
        return low + (high - low) * v[k] / 20.0

    w, h = wide, tall * of("high", 0.6, 1.4)
    q = s.look["n"]
    if v["square"] != 10:
        a = 1.05 * 6.5**(v["square"] / 20.0)
        q = (a, a * 0.95)
    aft, mid, fore, nose = w * of("aft"), w * of("mid"), w * of("fore"), v["nose"] / 20.0
    tip = fore * (0.10 + 0.62 * nose)
    f = s.loft([(-0.47, aft * 0.72, h * 0.72, h * 0.62), (-0.38, aft, h * 0.96, h * 0.86),
                (-0.20, (aft + mid) / 2, h, h * 0.95), (0.0, mid, h, h * 0.95),
                (0.18, (mid + fore) / 2, h * 0.92, h * 0.88),
                (0.34, fore * 0.80, h * (0.58 + 0.2 * nose), h * 0.68, -0.003),
                (0.44, fore * (0.42 + 0.42 * nose), h * (0.32 + 0.35 * nose), h * (0.42 + 0.2 * nose), -0.007),
                (0.50, tip, h * (0.10 + 0.5 * nose), h * (0.16 + 0.4 * nose), -0.010)], n=q)

    def on(z, t):
        """(place, the way out) of the hull, a share of its length along and a way round it."""
        p, n = f.spot(z * L, t)
        return tuple(float(c) for c in p), tuple(float(c) for c in n)

    # hangars in the sides of the largest, and of destroyers
    ranges = None
    if size in ("XL", "XXL") or deepspace.base(s.kind) == "destroyer":
        ranges = _bays(s, f, cell, size)
    s.clad(f, cell, ranges, stripe=(0.78, 0.82), windows=0.28 if not small else 0.0)
    top = h * 0.98
    seat = 0.02 + 0.017 * (v["seat"] - 10)
    if v["deck"] > 1:  # a deck above
        k = h * (0.16 + 0.045 * v["deck"])
        g = s.loft([(-0.43, aft * 0.34, k * 0.7, 0.004, h * 0.6), (-0.30, aft * 0.62, k, 0.004, h * 0.88),
                    (seat - 0.10, mid * 0.56, k * 0.95, 0.004, h * 0.9),
                    (seat + 0.02, mid * 0.34, k * 0.4, 0.004, h * 0.86)],
                   n=q)
        s.clad(g, cell * 0.85, [(0, 1, 0.22, 0.5)], main="second", windows=0.0 if small else 0.3)
        top = h * 0.88 + k * 0.95
    # where they fly it from
    if not big:
        z = seat + (0.10 if small else 0.15)
        y = f.at((z * L - f.z0) / f.length, 0.5)[1]
        long = 0.24 if small else 0.15
        k = min(mid, fore * 1.2)
        s.canopy(z * L, y - 0.24 * h * L, max(k * L * (1.0 if small else 0.85), 0.9), max(h * L * 0.8, 0.85), long * L,
                 3 if small else 5)
    else:
        high = {"L": 0.066, "XL": 0.052, "XXL": 0.044}[size] * L
        z = (seat - 0.18) * L
        tower(s, z, top * L * 0.96, high, cell)
        s.eye = (0.0, top * L + high * 0.95, z + high * 0.6)
        trench(s, f, 0.245 if ranges is None else 0.36, (-0.38, 0.22), cell)
    _wings(s, v, f, reach, aft, mid, h, cell, big)
    _engines(s, v, aft, h)
    _weapons(s, on, v, size, fore, h)
    # what's hung on it
    if v["kit"] in (1, 3):
        r = 0.013 * L * (1.0 if not big else 0.7)
        for i in range(2 if small else 3):
            z = -0.04 - i * (0.05 if small else 0.09)
            (x, y, _), n = on(z, 0.13)
            for e in (-1, 1):
                s.pod((e * (x + n[0] * r * 0.8), y + n[1] * r * 0.8, z * L), r * 8, r)
    if v["kit"] in (2, 3):
        s.masts([(mid * L * e, top * L * 0.97, z * L) for e, z in ((0.10, -0.30), (-0.14, -0.33), (0.0, -0.25))],
                (0.09 if small else 0.06 if crewed else 0.03) * L)
    p, _ = on(0.02 if not big else 0.22, 0.75)
    if ranges is not None:
        p, _ = on(0.24, 0.75)
    s.airlock(p, (-1.0, 0.0, 0.0), 0.026 * L if small else 1.7 if crewed else 2.6)
    x, y = mid * L, h * L
    if not big:
        s.docks.append(((0.0, -y * 0.93, -0.05 * L), (0.0, -1.0, 0.0)))
        foot = -y - (0.05 * L if small else max(2.2, 0.032 * L))
        s.legs([(0 if small else fore * 0.35 * L, -y * 0.55, 0.25 * L), (aft * L * 0.72, -y * 0.55, -0.28 * L)], foot,
               L * (0.007 if small else 0.0055))
        if crewed:
            ramp(s, 0.05 * L, -y * 0.9, foot)
    for z in (0.08, ) if not big else (-0.35, 0.0, 0.3):
        p, _ = on(z, 0.25)
        s.light((p[0] * 1.01, p[1], p[2]), (0.1, 1.0, 0.2), both=True)
    s.light((0, top * L * 1.02, -0.36 * L), (1.0, 1.0, 1.0), 1.0)
    s.light((0, -y, 0.0), (1.0, 0.2, 0.1), 1.6)


def _bays(s, f, cell, size):
    """A hangar in each side: what's left of the hull to be plated."""
    L = s.long
    high = {"L": 0.022, "XL": 0.022, "XXL": 0.020}[size] * L
    wide = 0.10 * L
    zb = -0.03 * L
    u0, u1 = ((zb + q * wide / 2 - f.z0) / f.length for q in (-1, 1))
    edge = float(f.at((u0 + u1) / 2, 0.25)[0])
    deep, n = edge * 0.9, max(1, int(wide / 36))
    for e in (-1, 1):
        s.hangar((e * edge, 0.0, zb), (e, 0, 0), (wide, high, deep), cell,
                 (n, 1, min(high * 2.0, wide / n, deep) * 0.8))
    s.body.boxes([(e * edge * 0.985, y * high * 1.12, zb) for e in (-1, 1) for y in (-1, 1)],
                 [(edge * 0.05, high * 1.35, wide * 1.18)] * 4, s.of("second", "plating"), high * 0.05)
    return [(0, 1, 0, 0.17), (0, 1, 0.33, 0.5), (0, u0, 0.17, 0.33), (u1, 1, 0.17, 0.33)]


def _wings(s, v, f, reach, aft, mid, h, cell, big):
    L, span = s.long, reach * (0.35 + 0.065 * v["span"])
    end = (None, "gun", "pod", "light")[v["tips"]]
    back, lift = 0.020 * (v["sweep"] - 10), 0.045 * (v["lift"] - 10) / 10.0
    for i in range(v["wings"]):
        z = {1: (-0.16, ), 2: (0.02, -0.27), 3: (0.12, -0.08, -0.29)}[v["wings"]][i]
        k = 1.0 - 0.16 * abs(i - (v["wings"] - 1) / 2) * (1 if v["wings"] == 3 else 0) - (0.14 if i == 0 and
                                                                                             v["wings"] == 2 else 0.0)
        y = 0.0 if v["wings"] == 1 else (0.28 - 0.5 * i / (v["wings"] - 1)) * h
        x = float(f.at((z * L - f.z0) / f.length, 0.25)[0]) * 0.72
        out = max(x / L + 0.04, span * k)
        chord = (0.27 if v["wings"] == 1 else 0.19) * (0.8 if big else 1.0)
        s.wing((x, y * L, z * L), (out * L, (y + lift * (1 if i % 2 == 0 or v["wings"] < 3 else -1)) * L,
                                   max(-0.45, min(0.40, z - back)) * L), (chord * L, chord * 0.40 * L),
               (0.032 if not big else 0.020) * L, cell * (0.7 if big else 1.0) if big else None,
               end=end if i == (0 if v["wings"] < 3 else 1) or end == "light" else None)
    tall = 0.11 if not big else 0.06
    if v["fins"] in (1, 3):
        s.wing((0.0, h * 0.8 * L, -0.31 * L), (0.0008 * L, (h + tall) * L, -0.42 * L), (0.17 * L, 0.07 * L), 0.018 * L,
               cell * 0.8 if big else None, both=False)
    if v["fins"] in (2, 3):
        s.wing((aft * 0.62 * L, h * 0.55 * L, -0.32 * L), (aft * 1.05 * L, (h + tall * 0.85) * L, -0.42 * L),
               (0.15 * L, 0.07 * L), 0.018 * L, cell * 0.8 if big else None)


def _engines(s, v, aft, h):
    """One to six of them, in the stern or out to the sides of it."""
    L, n, k = s.long, v["jets"], 0.75 + 0.025 * v["engine"]
    a, b = aft * 0.70, h * 0.62  # what there is of the stern
    side = v["spread"] / 20.0
    spots = {1: [(0.0, 0.0, 0.92)], 2: [(0.5, 0.0, 0.62)], 3: [(0.0, 0.0, 0.66), (0.72, 0.0, 0.46)],
             4: [(0.5, 0.45, 0.5), (0.5, -0.45, 0.5)], 5: [(0.0, 0.0, 0.52), (0.66, 0.48, 0.42), (0.66, -0.48, 0.42)],
             6: [(0.33, 0.45, 0.42), (0.33, -0.45, 0.42), (0.86, 0.0, 0.42)]}[n]
    for i, (x, y, r) in enumerate(spots):
        r = r * min(a * 0.95, b * 1.35) * k
        out = x and i == len(spots) - 1 and side > 0.08  # (the outermost pair, on pylons)
        if out:
            at = aft * (1.0 + 1.9 * side) + r
            q = Solid()
            q.box((at * L, r * 0.5 * L, 0.10 * L), s.of("second"), 0.004 * L, (at * L * 0.5, y * b * L, -0.33 * L))
            s.body.both(q)
            s.nozzle((at * L, y * b * L, -0.41 * L), r * 1.15 * L, 0.20 * L)
        else:
            s.nozzle((x * a * L, y * b * L, -0.475 * L), r * L, max(0.05 * L, r * 1.6 * L))


def _weapons(s, on, v, size, fore, h):
    """Its guns ahead and its turrets, as many as it has (the largest ships show some of theirs)."""
    from ..universe import SHIPS
    L, (guns, turrets) = s.long, SHIPS[s.kind][2:]
    guns -= 2 if s.guns else 0  # (those in its wings)
    r = {"S": 0.0055, "M": 0.0045, "L": 0.0035, "XL": 0.0028, "XXL": 0.0026}[size] * L
    for i in range(max(0, min(4, (guns + 1) // 2))):
        z = 0.30 - 0.05 * i
        (x, y, _), _ = on(z, 0.10 + 0.05 * i)
        for e in (-1, 1):
            s.gun((e * x, y - r * 0.6, z * L), 0.13 * L if size in "SM" else 0.06 * L, r)
    big = {"S": 0.040, "M": 0.028, "L": 0.018, "XL": 0.013, "XXL": 0.010}[size] * L
    spots = [(0.16, 0.42), (-0.30, 0.38), (0.12, 0.08), (0.24, 0.42), (-0.22, 0.10), (-0.39, 0.40), (0.30, 0.40),
             (0.22, 0.08), (-0.34, 0.10), (0.06, 0.40), (0.34, 0.09), (-0.12, 0.08)]
    left = min(turrets, 24)
    if left == 1:
        spots, left = [(-0.02, 0.0)], 1
    for z, t in spots:
        if left <= 0:
            break
        p, n = on(z, t)
        s.mount(p, n, big, left > 1)
        left -= 2


__all__ = ["SIZES", "draw", "paint"]
