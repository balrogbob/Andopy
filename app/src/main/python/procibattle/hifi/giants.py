"""Ships that are mechs, and the ship that carries them, for procibattle.hifi.hulls (rules: procibattle.colossus).

    s = hulls.make("colossus", "grown")      # as it hangs in space, its middle at the middle, facing +Z
    m, middle = giants.mech("colossus", "grown")   # what it's made from (hifi.mechs), to be posed; its middle's height
    s = hulls.make("bearer", "league")       # a bow and a block of engines, a spine between, and four thin arms
"""

import numpy as np

from .. import colossus
from .geo import Loft, Solid

WHO = {"league": "league", "patched": "combine", "aumbrel": "aumbrel", "grown": "grown", "cut": "cut",
       "engine": "engine"}
FLYING = dict(air=1.0, arms=0.55, lean=(0.10, 0.0))  # how one is in space
HOLD = colossus.hold_of("bearer")[0]  # where a colossus lies under a Bearer: its middle


def who(kind, style):
    return "genome" if kind == "chimera" else WHO.get(style, "league")


def mech(kind, style, detail=1.0):
    """(Mech, how high its middle is over its feet)."""
    from . import mechs
    m = mechs.make("colossus", who(kind, style), 1, detail)
    return m, m.height * 0.5


def walker(s):
    """A Ship out of a mech, in one pose."""
    m, mid = mech(s.kind, s.style, s.detail)
    pose = m.pose(**FLYING)
    a = m.arrays
    b = a["bones"][:, 0].astype(int)
    pos = np.einsum("nij,nj->ni", pose[b][:, :, :3], a["pos"]) + pose[b][:, :, 3] - (0.0, mid, 0.0)
    nor = np.einsum("nij,nj->ni", pose[b][:, :, :3], a["nor"])
    s.body = Solid()
    s.body.parts.append((pos, nor, a["uv"], a["col"], a["mat"], a["idx"].astype(np.int64)))
    s.body.n = len(pos)
    s.macro, s.foot = 0.0, -mid

    def at(p):
        return tuple(float(v) for v in np.asarray(p, float) - (0.0, mid, 0.0))

    for bone, p, _, r in m.jets:
        s.engines.append((at(m.spot(pose, m.names[bone], p)), r * m.scale))
    for q in m.mounts:
        if q not in ("dock", "blade.l"):
            s.guns.append(at((m.at(pose, q) @ (0, 0, 0.6 * m.scale, 1.0))[:3]))
    s.eye = at(m.seat(pose)[:3, 3])
    lo, hi = pos.min(0), pos.max(0)
    w = (hi - lo) / 2  # (what it takes up, near enough: a trunk, and its legs)
    up = np.array([[1.0, 0, 0, 0], [0, 0, 1.0, 0], [0, -1.0, 0, 0], [0, 0, 0, 1.0]])
    s.lofts = [Loft([(lo[1], w[0] * 0.40, w[2] * 0.3, w[2] * 0.3, 0, 2, 2, 0),
                     (0.0, w[0] * 0.50, w[2] * 0.6, w[2] * 0.6, 0, 2, 2, 0),
                     (hi[1] * 0.6, w[0] * 0.75, w[2] * 0.7, w[2] * 0.7, 0, 2, 2, 0),
                     (hi[1], w[0] * 0.2, w[2] * 0.25, w[2] * 0.25, 0, 2, 2, 0)], False, up)]
    s.lights += [((w[0] * e, hi[1] * 0.55, 0.0), c, 1.1) for e, c in ((1, (0.1, 1.0, 0.2)), (-1, (1.0, 0.08, 0.05)))]
    s.docks.append(((0.0, float(hi[1]) * 0.35, float(lo[2]) * 0.6), (0.0, 0.0, -1.0)))


def _limb(s, a, b, r, look, n=10):
    """A thin metal bar, collared at both ends."""
    s.body.tube([a, b], r, look, n)
    a, b = np.asarray(a, float), np.asarray(b, float)
    w = (b - a) / max(1e-6, float(np.linalg.norm(b - a)))
    for p in (a + w * r * 1.2, b - w * r * 1.2):
        s.body.tube([p - w * r * 1.1, p + w * r * 1.1], r * 1.5, s.of("metal"), n)


def bearer(s):
    """All bow, spine and engines: what she's for lies in the open between, in her arms."""
    L, cell = s.long, 12.0
    w, h = 0.066, 0.052
    y = 0.010  # (her bow and engines hang a little over what she carries)
    f = s.loft([(0.29, w * 0.66, h * 0.7, h * 0.9, y), (0.32, w, h, h * 1.15, y), (0.40, w * 0.94, h * 0.9, h, y),
                (0.47, w * 0.6, h * 0.5, h * 0.66, y), (0.5, w * 0.34, h * 0.22, h * 0.36, y)])
    s.clad(f, cell * 0.8, windows=0.32, stripe=(0.12, 0.22))
    t = s.loft([(-0.48, w * 0.9, h * 0.9, h * 1.0, y), (-0.45, w * 1.35, h * 1.25, h * 1.35, y),
                (-0.32, w * 1.35, h * 1.25, h * 1.35, y), (-0.27, w * 0.8, h * 0.8, h * 0.9, y)])
    s.clad(t, cell, windows=0.12, stripe=(0.80, 0.88))
    top = 0.040
    g = s.loft([(-0.30, w * 0.36, h * 0.34, h * 0.34, top), (0.34, w * 0.36, h * 0.34, h * 0.34, top)], n=(7, 7))
    s.clad(g, cell * 0.6, main="second", second="metal", windows=0.10)
    metal, dark, mark = s.of("metal"), s.of("dark", "metal"), s.of("mark")
    # girders under the spine
    zz = np.linspace(-0.27, 0.30, 12) * L
    x, y0, y1 = w * 0.55 * L, (top - h * 0.5) * L, (top - h * 0.95) * L
    for e in (-1, 1):
        s.body.box((1.8, 1.8, zz[-1] - zz[0]), metal, 0.2, (e * x, y1, (zz[0] + zz[-1]) / 2))
        for i, z in enumerate(zz):
            s.body.tube([(e * x, y1, z), (e * w * 0.28 * L, y0, z)], 0.8, metal, 6)
            if i + 1 < len(zz):
                s.body.tube([(e * x, y1, z), (e * w * 0.28 * L, y0, zz[i + 1])], 0.55, metal, 6)
    s.body.boxes([(0, y1, z) for z in zz], [(x * 2, 1.2, 1.2)] * len(zz), metal, 0.1)
    # four pairs of long thin arms, that close on it from both sides
    for z, reach in ((-0.13, 0.30), (-0.03, 0.42), (0.085, 0.46), (0.17, 0.30)):
        z, c = z * L, HOLD[1]
        for e in (-1, 1):
            root = np.array([e * w * 0.34 * L, y0 + 2.0, z])
            elbow = np.array([e * (62 + 60 * reach), c * 0.22, z + 6.0])
            wrist = np.array([e * (46 + 60 * reach), c - 14.0, z])
            hand = np.array([e * (8 + 92 * reach), c - 6.0, z])
            s.body.ball(6.2, dark, root, 10, 16)
            _limb(s, root, elbow, 2.6, metal)
            s.body.tube([root + (0, 5, 0), elbow + (0, 4.4, 0)], 0.9, dark, 6)
            s.body.ball(5.4, mark, elbow, 10, 16)
            _limb(s, elbow, wrist, 2.2, metal)
            s.body.ball(4.2, dark, wrist, 10, 14)
            _limb(s, wrist, hand, 1.9, metal)
            s.body.box((3.0, 10.0, 16.0), s.of("second", "plating"), 0.6, tuple(hand))
            s.body.box((1.6, 8.0, 13.0), ("rubber", (0.06, 0.06, 0.07)), 0.3, (hand[0] - e * 2.0, hand[1], hand[2]))
            s.light(tuple(elbow + (e * 5.6, 0, 0)), (1.0, 0.62, 0.15), 1.2, r=0.9)
    lamps = [(e * x, y1 - 1.4, z) for z in zz[2:-2:2] for e in (-1, 1)]
    s.body.boxes(lamps, [(1.6, 0.8, 5.0)] * len(lamps), s.shine, 0.1)
    from .hulls import _tower, _trench
    _tower(s, 0.355 * L, (y + h) * L * 0.98, 0.050 * L, cell)
    _trench(s, t, 0.30, (-0.44, -0.30), cell)
    for ex in (0.42, 1.02):
        for ey in (0.62, -0.62):
            s.nozzle((ex * w * L, (y + ey * h) * L, -0.485 * L), 0.021 * L, 0.05 * L)
    for z, v in ((0.34, 0.42), (0.34, 0.10), (-0.40, 0.42), (-0.33, 0.42), (-0.40, 0.10), (-0.33, 0.10)):
        q = f if z > 0 else t
        u = (z * L - q.z0) / q.length
        s.mount(tuple(q.at(u, v)), tuple(q.normal(u, v)), 0.0095 * L, True)
    for z in (-0.18, 0.06):
        s.mount((0.0, (top + h * 0.34) * L, z * L), (0, 1, 0), 0.0095 * L)
    s.airlock((-w * L * 0.97, y * L, 0.36 * L), (-1.0, 0.0, 0.0), 2.6)
    for z in (-0.42, 0.40):
        s.light((w * L * (1.36 if z < 0 else 0.98), y * L, z * L), (0.1, 1.0, 0.2), both=True, r=1.0)
    s.eye = (0.0, (y + h) * L + 0.045 * L, 0.37 * L)


__all__ = ["FLYING", "HOLD", "bearer", "mech", "walker", "who"]
