"""Race tracks: closed circuits for racing games, and what a game needs to race on them.

    from procibattle import racetrack as RT
    t = RT.Track("circuit", seed=4)             # styles: circuit, street, oval, kart, rally
    RT.Track("kart", corners=[(0, 0), (120, 0), (120, 60), (0, 60)])    # or laid out by hand
    t.length, t.width, t.grid(8)                # metres; start slots (x, y, z, yaw) behind the line
    line = t.racing_line("gt")                  # the fast way round: points, speeds, a lap time
    car = RT.Racer(t, "gt", *t.grid(1)[0])      # an arcade car on the track
    ai = RT.Driver(t, car, skill=0.9)
    race = RT.Race(t, [car], laps=3)
    while not race.over:
        car.control(*ai.drive())                # throttle, brake, steer
        race.step(1 / 60)
    race.events                                 # [("lap", racer, lap, time), ("finish", racer, place), ...]

A track is a centreline sampled every `ds` metres (x, z on the ground, y up), with:
- a tangent and a normal to the driver's left at each sample, the signed curvature (positive: a left
  turn), the height and the cant (how much the road rises per metre to the left: banking);
- the road (`width`, its surface: asphalt, or dirt for rally), a 1.2 m band at each edge (a kerb in the
  corners), the run-off beyond it (gravel traps, grass, a concrete apron) and the barrier (`barrier_l`,
  `barrier_r`, metres from the centreline; armco, walls or tyres);
- the start line at s = 0 on the longest straight, a grid behind it, sectors (thirds of a lap) and, on
  circuits, street tracks and ovals, a pit lane beside the start straight.

Layouts by style: circuit (straights joined by corners of all radii, gentle hills), street (right-angle
city blocks, walls close by), oval (two straights and two banked turns), kart (short, narrow and twisty)
and rally (a long, hilly dirt loop). Every layout is checked: no part of the track comes near another.

racing_line(class) finds the line with the least curvature between the kerbs and its speed profile for a
car class (CLASSES): corner speeds from grip, then braking and acceleration. Racer is a simple, stable
arcade car: grip by surface, slides, bounces off barriers; Driver steers one along the racing line; Race
counts laps, sectors and places. scenery() lists where the trackside models go (racing kit: grandstands,
pit garages, the start gantry, billboards, marshal posts, light towers, trees). Needs numpy; deterministic
for a seed.

Coordinates: metres; yaw in radians, 0 facing +z, as procgen's yaw_matrix (forward is (sin yaw, cos yaw)).
"""

import math
import random

import numpy as np

G = 9.81
STYLES = {  # length range (m), road width, corners, tightest radius, hills (m), max grade, surface, edges
    "circuit": dict(length=(2600, 4200), width=13.0, corners=(8, 13), radius=(16.0, 90.0), hills=9.0,
                    grade=0.07, surface="asphalt", runoff=("gravel", "lawn"), barrier="armco", pit=True, ds=2.0,
                    out_wide=12.0, in_wide=6.0, cant=0.03),
    "street": dict(length=(2000, 3200), width=11.0, corners=(8, 14), radius=(11.0, 26.0), hills=3.0,
                   grade=0.05, surface="asphalt", runoff=("asphalt", "asphalt"), barrier="wall", pit=True, ds=2.0,
                   out_wide=2.5, in_wide=1.5, cant=0.0),
    "oval": dict(length=(1400, 2600), width=16.0, corners=(4, 4), radius=(110.0, 260.0), hills=0.0,
                 grade=0.0, surface="asphalt", runoff=("apron", "apron"), barrier="wall", pit=True, ds=2.0,
                 out_wide=1.5, in_wide=9.0, cant=0.0, bank=math.radians(18.0)),
    "kart": dict(length=(650, 1100), width=8.0, corners=(9, 15), radius=(7.0, 30.0), hills=1.5, grade=0.04,
                 surface="asphalt", runoff=("lawn", "lawn"), barrier="tyres", pit=False, ds=1.0, out_wide=4.0,
                 in_wide=3.0, cant=0.0),
    "rally": dict(length=(2400, 4000), width=8.5, corners=(11, 17), radius=(14.0, 70.0), hills=24.0,
                  grade=0.11, surface="dirt", runoff=("lawn", "lawn"), barrier="none", pit=False, ds=2.0,
                  out_wide=4.0, in_wide=3.0, cant=0.02),
}
KERB = 1.2                      # the band at each road edge: a kerb in the corners
KERB_CURVE = 1.0 / 140.0        # curvature from which a corner has kerbs
CLASSES = {  # top speed (m/s), acceleration and braking (m/s2), grip (g), wheelbase, half width and length
    "formula": dict(vmax=88.0, accel=12.0, brake=32.0, grip=2.7, base=3.4, half_w=1.0, half_l=2.6, dirt=0.55),
    "gt": dict(vmax=78.0, accel=9.0, brake=24.0, grip=1.75, base=2.7, half_w=1.0, half_l=2.3, dirt=0.6),
    "touring": dict(vmax=64.0, accel=7.0, brake=18.0, grip=1.35, base=2.7, half_w=0.95, half_l=2.3, dirt=0.65),
    "stock": dict(vmax=84.0, accel=8.0, brake=18.0, grip=1.45, base=2.8, half_w=1.0, half_l=2.5, dirt=0.6),
    "kart": dict(vmax=33.0, accel=6.5, brake=13.0, grip=1.6, base=1.05, half_w=0.7, half_l=1.0, dirt=0.6),
    "rally": dict(vmax=56.0, accel=8.0, brake=17.0, grip=1.3, base=2.6, half_w=0.95, half_l=2.1, dirt=1.0),
}
TREES = ["oak", "birch", "maple", "pine", "spruce"]
STYLE_CLASS = {"circuit": "gt", "street": "touring", "oval": "stock", "kart": "kart", "rally": "rally"}
SURFACES = {  # grip and rolling drag (1/s) of what a wheel is on
    "asphalt": (1.0, 0.02), "kerb": (0.92, 0.04), "apron": (0.95, 0.03), "pit": (1.0, 0.02),
    "dirt": (0.62, 0.05), "lawn": (0.5, 0.35), "gravel": (0.38, 1.3), "sand": (0.35, 1.5),
}


def _wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


# --------------------------------------------------------------------------- layouts

def _polar(rng, n):
    """A loop of n corner points round the middle: some pulled in, so the loop has bays and dents."""
    pts = []
    for k in range(n):
        a = 2 * math.pi * (k + rng.uniform(-0.3, 0.3)) / n
        r = rng.uniform(0.5, 1.0) if rng.random() < 0.75 else rng.uniform(0.32, 0.5)
        pts.append((r * math.cos(a) * 1.25, r * math.sin(a)))
    return pts


def _blocks(rng, n):
    """A street layout: the outline of n city blocks joined into one shape (right angles only)."""
    for _ in range(200):
        cells = {(0, 0)}
        while len(cells) < n:
            x, z = rng.choice(sorted(cells))
            dx, dz = rng.choice([(1, 0), (-1, 0), (0, 1), (0, -1)])
            cells.add((x + dx, z + dz))
        xs = [c[0] for c in cells]
        zs = [c[1] for c in cells]
        x0, x1, z0, z1 = min(xs) - 1, max(xs) + 1, min(zs) - 1, max(zs) + 1
        out, todo = set(), [(x0, z0)]                    # fill holes: what the outside can't reach is inside
        while todo:
            c = todo.pop()
            if c in out or c in cells or not (x0 <= c[0] <= x1 and z0 <= c[1] <= z1):
                continue
            out.add(c)
            todo += [(c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1)]
        cells = {(x, z) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1) if (x, z) not in out}
        pinch = any(((x, z) in cells) == ((x + 1, z + 1) in cells) and ((x + 1, z) in cells) == ((x, z + 1) in cells)
                    and ((x, z) in cells) != ((x + 1, z) in cells) for x in range(x0, x1) for z in range(z0, z1))
        if pinch:
            continue
        edges = {}
        for x, z in cells:                               # each cell's edges anticlockwise; shared ones cancel
            for a, b in (((x, z), (x + 1, z)), ((x + 1, z), (x + 1, z + 1)), ((x + 1, z + 1), (x, z + 1)),
                         ((x, z + 1), (x, z))):
                if (b, a) in edges:
                    del edges[(b, a)]
                else:
                    edges[(a, b)] = True
        nxt = {a: b for a, b in edges}
        start = min(nxt)
        loop, p = [start], nxt[start]
        while p != start:
            loop.append(p)
            p = nxt[p]
        if len(loop) != len(nxt):
            continue
        keep = [loop[i] for i in range(len(loop))         # corners only
                if (loop[i - 1][0] - loop[i][0]) * (loop[(i + 1) % len(loop)][1] - loop[i][1])
                != (loop[i - 1][1] - loop[i][1]) * (loop[(i + 1) % len(loop)][0] - loop[i][0])]
        if len(keep) >= 6:
            return [(float(x), float(z)) for x, z in keep]
    return [(0.0, 0.0), (2.0, 0.0), (2.0, 1.0), (1.0, 1.0), (1.0, 2.0), (0.0, 2.0)]


def _perimeter(pts):
    return sum(math.dist(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts)))


def _segments(pts, radii, rmin):
    """Straights and arcs: each corner of the polygon rounded with its radius (smaller where the straights
    either side are short). None if a corner can't be rounded to at least rmin."""
    n = len(pts)
    corners = []
    for i in range(n):
        a, p, b = np.array(pts[i - 1]), np.array(pts[i]), np.array(pts[(i + 1) % n])
        d1, d2 = p - a, b - p
        l1, l2 = np.linalg.norm(d1), np.linalg.norm(d2)
        if l1 < 1e-6 or l2 < 1e-6:
            return None
        d1, d2 = d1 / l1, d2 / l2
        th = math.atan2(d1[0] * d2[1] - d1[1] * d2[0], float(d1 @ d2))
        if abs(th) < 1e-3:
            corners.append((p, p, None, 0.0, 0.0, d1))
            continue
        r = radii[i]
        t = r * math.tan(abs(th) / 2)
        tmax = 0.47 * min(l1, l2)
        if t > tmax:
            t = tmax
            r = t / math.tan(abs(th) / 2)
        if r < rmin or abs(th) > math.radians(165):
            return None
        s, e = p - d1 * t, p + d2 * t
        perp = np.array([-d1[1], d1[0]]) * (1 if th > 0 else -1)
        c = s + perp * r
        a0 = math.atan2(s[1] - c[1], s[0] - c[0])
        corners.append((s, e, c, r, th, a0))
    segs = []
    for i in range(n):
        s0, e0, c, r, th, a0 = corners[i]
        if c is not None:
            segs.append(("arc", c, r, a0, th))
        nxt = corners[(i + 1) % n][0]
        if np.linalg.norm(nxt - e0) > 1e-6:
            segs.append(("line", e0, nxt))
    return segs


def _seg_len(sg):
    return float(np.linalg.norm(sg[2] - sg[1])) if sg[0] == "line" else abs(sg[2] * sg[4])


def _sample(segs, ds):
    """Points, tangent angles and curvature (positive: to the driver's left) every ~ds metres."""
    lens = [_seg_len(sg) for sg in segs]
    total = sum(lens)
    n = max(64, int(round(total / ds)))
    s = np.arange(n) * total / n
    pts, phi, k = np.zeros((n, 2)), np.zeros(n), np.zeros(n)
    bounds = np.cumsum([0.0] + lens)
    j = 0
    for i, si in enumerate(s):
        while j < len(segs) - 1 and si >= bounds[j + 1]:
            j += 1
        sg, u = segs[j], si - bounds[j]
        if sg[0] == "line":
            d = sg[2] - sg[1]
            d = d / np.linalg.norm(d)
            pts[i] = sg[1] + d * u
            phi[i] = math.atan2(d[1], d[0])
        else:
            _, c, r, a0, th = sg
            sgn = 1 if th > 0 else -1
            a = a0 + sgn * u / r
            pts[i] = c + r * np.array([math.cos(a), math.sin(a)])
            phi[i] = a + sgn * math.pi / 2
            k[i] = -sgn / r                 # turning anticlockwise on the x, z plane is a right turn
    return pts, phi, k, total


def _smooth(v, w):
    """A circular moving average over w samples."""
    w = max(1, int(w))
    if w <= 1:
        return v.copy()
    kern = np.ones(w) / w
    pad = np.concatenate([v[-w:], v, v[:w]])
    return np.convolve(pad, kern, mode="same")[w:-w]


class Track:
    """A closed race track (see the module doc). style: circuit, street, oval, kart or rally; length: about
    how long, in metres (0: the style's range). corners: a layout by hand, the corner points in driving order
    ([(x, z) or (x, z, radius), ...], metres); the straights between them are joined by arcs, drawn in where
    there's no room for the radius. A layout that can't be raced on raises ValueError saying why. A generated
    track has its own in .corners, to start from."""

    def __init__(self, style="circuit", seed=0, length=0, corners=None):
        if style not in STYLES:
            raise ValueError(f"unknown track style {style!r}: use one of {sorted(STYLES)}")
        self.style, self.seed = style, int(seed)
        st = self.spec = STYLES[style]
        rng = random.Random(f"racetrack-{style}-{seed}")
        want = float(length) if length else rng.uniform(*st["length"])
        self.width = st["width"]
        self.surface = st["surface"]
        self.barrier = st["barrier"]
        self.by_hand = bool(corners)
        if corners:
            self.ds = st["ds"]
            self._build(self._by_hand(corners), rng)
            if not self._clear():
                raise ValueError("two parts of the track are too close together")
            self.attempts, self._lines = 1, {}
            return
        for attempt in range(80):
            segs = self._layout(rng, want)
            if segs is None:
                continue
            self.ds = st["ds"]
            self._build(segs, rng)
            if self._clear():
                break
        else:
            raise RuntimeError(f"no {style} layout found for seed {seed}")
        self.attempts = attempt + 1
        self._lines = {}

    # ---- making the layout
    def _by_hand(self, corners):
        """The straights and arcs through corner points given by hand."""
        if len(corners) < 3:
            raise ValueError("a track needs at least 3 corners")
        lo, hi = self.spec["radius"]
        pts = [(float(c[0]), float(c[1])) for c in corners]
        radii = [max(lo * 0.9, float(c[2])) if len(c) > 2 and c[2] else lo + (hi - lo) * 0.3 for c in corners]
        for i in range(len(pts)):                          # one at a time, to say which corner is the trouble
            a, p, b = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
            short = min(math.dist(a, p), math.dist(p, b))
            th = abs(_wrap(math.atan2(b[1] - p[1], b[0] - p[0]) - math.atan2(p[1] - a[1], p[0] - a[0])))
            if short < 1.0:
                raise ValueError(f"corner {i + 1} is on top of the next")
            if th > math.radians(165) or th > 1e-3 and 0.47 * short / math.tan(th / 2) < lo * 0.9:
                raise ValueError(f"corner {i + 1} is too tight: open it out, or move its neighbours away")
        segs = _segments(pts, radii, lo * 0.9)
        if segs is None:
            raise ValueError("a corner is too tight")
        lines = [(i, _seg_len(sg)) for i, sg in enumerate(segs) if sg[0] == "line"]
        i, ln = max(lines, key=lambda x: x[1], default=(0, 0.0))
        need = 45.0 if self.style == "kart" else 100.0
        if ln < need:
            raise ValueError(f"the start needs a straight of {need:.0f} metres")
        self._straight = (i, ln)
        self.corners = [[round(x, 2), round(z, 2), round(r, 2)] for (x, z), r in zip(pts, radii)]
        return segs

    def _layout(self, rng, want):
        st = self.spec
        if self.style == "oval":
            r = rng.uniform(*st["radius"])
            straight = max(260.0, (want - 2 * math.pi * r) / 2)
            a, b = np.array([-straight / 2, -r]), np.array([straight / 2, -r])
            segs = [("line", a, b), ("arc", np.array([straight / 2, 0.0]), r, -math.pi / 2, math.pi),
                    ("line", np.array([straight / 2, r]), np.array([-straight / 2, r])),
                    ("arc", np.array([-straight / 2, 0.0]), r, math.pi / 2, math.pi)]
            self._straight = (0, straight)
            x = straight / 2 + r
            self.corners = [[round(float(a), 2), round(float(b), 2), round(float(r), 2)]
                            for a, b in ((-x, -r), (x, -r), (x, r), (-x, r))]
            return segs
        n = rng.randint(*st["corners"])
        pts = _blocks(rng, max(3, n // 2)) if self.style == "street" else _polar(rng, n)
        if self.style != "street":
            keep = []                                     # drop near-straight corners: they make long straights
            for i, p in enumerate(pts):
                a, b = pts[i - 1], pts[(i + 1) % len(pts)]
                t = abs(_wrap(math.atan2(b[1] - p[1], b[0] - p[0]) - math.atan2(p[1] - a[1], p[0] - a[0])))
                if t > math.radians(14) or rng.random() < 0.3:
                    keep.append(p)
            pts = keep
            if len(pts) < 4:
                return None
        scale = want / _perimeter(pts)
        pts = [(x * scale, z * scale) for x, z in pts]
        lo, hi = st["radius"]
        radii = [lo + (hi - lo) * rng.random() ** 1.6 for _ in pts]
        if self.style == "circuit":                       # a fast sweeper or two
            for i in rng.sample(range(len(pts)), min(2, len(pts))):
                radii[i] = rng.uniform(140.0, 260.0)
        segs = _segments(pts, radii, lo * 0.9)
        if segs is None:
            return None
        lines = [(i, _seg_len(sg)) for i, sg in enumerate(segs) if sg[0] == "line"]
        if not lines:
            return None
        i, ln = max(lines, key=lambda x: x[1])
        if ln < (60.0 if self.style == "kart" else 180.0):
            return None
        self._straight = (i, ln)
        self.corners = [[round(x, 2), round(z, 2), round(r, 2)] for (x, z), r in zip(pts, radii)]
        return segs

    def _build(self, segs, rng):
        st = self.spec
        i0, ln = self._straight
        pts, phi, k, total = _sample(segs, self.ds)
        n = len(pts)
        start_s = sum(_seg_len(sg) for sg in segs[:i0]) + ln * (0.66 if st["pit"] else 0.5)
        shift = int(round(start_s / (total / n))) % n                     # the start line at s = 0
        pts, phi, k = np.roll(pts, -shift, 0), np.roll(phi, -shift), np.roll(k, -shift)
        self.length, self.n = float(total), n
        self.ds = total / n
        self.s = np.arange(n) * self.ds
        self.xz = pts
        self.phi = phi
        self.tangent = np.stack([np.cos(phi), np.sin(phi)], 1)
        self.normal = np.stack([np.sin(phi), -np.cos(phi)], 1)             # to the driver's left
        self.curvature = _smooth(k, 6.0 / self.ds)
        self.straight = (float((self.length - start_s + sum(_seg_len(sg) for sg in segs[:i0])) % self.length),
                         float(ln))                                       # where the start straight begins
        # hills: a few waves round the loop, scaled to the steepest grade the style allows
        y = np.zeros(n)
        if st["hills"] > 0:
            for f in range(1, 5):
                y += rng.uniform(0.2, 1.0) / f * np.sin(2 * math.pi * f * self.s / self.length + rng.uniform(0, 6.3))
            y *= st["hills"] / max(1e-6, np.ptp(y))
            grade = np.abs(np.diff(np.append(y, y[0]))) / self.ds
            if grade.max() > st["grade"]:
                y *= st["grade"] / grade.max()
            y -= y[0]
        self.y = y
        # banking: the outside of a corner raised (ovals steeply, others a little)
        bank = st.get("bank", 0.0)
        kk = _smooth(self.curvature, 40.0 / self.ds)
        if bank:
            amount = np.clip(np.abs(kk) * 150.0, 0, 1) * math.tan(bank)
        else:
            amount = np.clip(np.abs(kk) * 40.0, 0, 1) * st["cant"]
        self.cant = -np.sign(kk) * amount                                  # rise per metre to the left
        # kerbs, run-off and barriers on each side
        corner = _smooth((np.abs(self.curvature) > KERB_CURVE).astype(float), 16.0 / self.ds) > 0.05
        self.kerb = corner
        outside_l = self.curvature < 0                                     # a right turn: left is outside
        wide_l = np.where(corner & outside_l, st["out_wide"], st["in_wide"])
        wide_r = np.where(corner & ~outside_l, st["out_wide"], st["in_wide"])
        if self.style == "oval":
            wide_l, wide_r = np.full(n, st["in_wide"]), np.full(n, st["out_wide"])
            if np.mean(self.curvature) < 0:
                wide_l, wide_r = wide_r, wide_l
        half = self.width / 2 + KERB
        self.barrier_l = half + _smooth(wide_l, 30.0 / self.ds)
        self.barrier_r = half + _smooth(wide_r, 30.0 / self.ds)
        trap, grass = st["runoff"]
        self.runoff_l = np.where(corner & outside_l, trap, grass).astype(object)
        self.runoff_r = np.where(corner & ~outside_l, trap, grass).astype(object)
        # the pit lane: beside the start straight, on the inside of the loop
        self.pit = None
        self.inside = 1 if float(np.sum(self.curvature)) > 0 else -1      # +1: the loop turns left
        if st["pit"]:
            a = self.straight[0] + 30.0
            b = a + self.straight[1] - 60.0
            if b - a > 160.0:
                self.pit = {"side": self.inside, "start": a % self.length, "end": b % self.length,
                            "inner": self.width / 2 + KERB + 2.0, "width": 10.0, "limit": 22.0, "blend": 60.0}
                side = self.barrier_l if self.inside > 0 else self.barrier_r
                along = self._along(a, b)
                side[along] = np.maximum(side[along], self.pit["inner"] + self.pit["width"] + 3.0)
                if self.inside > 0:
                    self.barrier_l = _smooth(self.barrier_l, 8.0 / self.ds)
                else:
                    self.barrier_r = _smooth(self.barrier_r, 8.0 / self.ds)
        self.sectors = [0.0, self.length / 3, 2 * self.length / 3]

    def _along(self, a, b):
        """Samples with s between a and b (round the loop)."""
        s = self.s
        return (s >= a) & (s <= b) if a <= b else (s >= a) | (s <= b)

    def _clear(self):
        """True if no part of the track (barriers included) comes near another part."""
        step = max(1, int(round(4.0 / self.ds)))
        p, nrm = self.xz[::step], self.normal[::step]
        bl, br = self.barrier_l[::step], self.barrier_r[::step]
        v = p[None, :, :] - p[:, None, :]                       # from i to j
        d = np.linalg.norm(v, axis=2)
        left = np.einsum("ijk,ik->ij", v, nrm) > 0               # j is to i's left
        reach_i = np.where(left, bl[:, None], br[:, None])
        reach = np.maximum(reach_i, reach_i.T)                    # the wider of the two sides facing
        idx = np.arange(len(p)) * step * self.ds
        gap = np.abs(idx[:, None] - idx[None, :])
        gap = np.minimum(gap, self.length - gap)
        need = reach_i + reach_i.T + 4.0
        far = gap > reach * math.pi + 30.0
        return not np.any((d < need) & far)

    # ---- queries
    def at(self, s):
        """The centreline at distance s: index, (x, z), tangent angle (math), y, cant."""
        s = s % self.length
        i = int(s / self.ds) % self.n
        j = (i + 1) % self.n
        t = (s - self.s[i]) / self.ds
        p = self.xz[i] * (1 - t) + self.xz[j] * t
        y = self.y[i] * (1 - t) + self.y[j] * t
        return i, p, self.phi[i] + _wrap(self.phi[j] - self.phi[i]) * t, y, self.cant[i] * (1 - t) + self.cant[j] * t

    def point(self, s, lateral=0.0):
        """(x, y, z) on the road at distance s, lateral metres to the left."""
        i, p, phi, y, cant = self.at(s)
        n = np.array([math.sin(phi), -math.cos(phi)])
        q = p + n * lateral
        return float(q[0]), float(y + cant * max(-self.width / 2, min(self.width / 2, lateral))), float(q[1])

    def yaw(self, s):
        """The yaw (radians, 0 = +z) of a car pointing along the track at s."""
        return math.pi / 2 - self.at(s)[2]

    def locate(self, pos, hint=None):
        """Where a point (x, z) is: (index, s, lateral to the left of the centreline). hint: the last index,
        to search near it."""
        p = np.asarray(pos[:2] if len(pos) == 2 else (pos[0], pos[2]), float)
        if hint is not None:
            idx = (int(hint) + np.arange(-40, 80)) % self.n
            d = np.sum((self.xz[idx] - p) ** 2, 1)
            i = int(idx[int(np.argmin(d))])
            if d.min() > (max(self.barrier_l[i], self.barrier_r[i]) + 20.0) ** 2:
                hint = None
        if hint is None:
            i = int(np.argmin(np.sum((self.xz - p) ** 2, 1)))
        v = p - self.xz[i]
        along = float(v @ self.tangent[i])
        if along < 0:
            i = (i - 1) % self.n
            v = p - self.xz[i]
            along = float(v @ self.tangent[i])
        along = max(0.0, min(self.ds, along))
        return i, (self.s[i] + along) % self.length, float(v @ self.normal[i])

    def in_pit(self, s, lateral):
        p = self.pit
        if p is None or not self._along(p["start"], p["end"])[int(s / self.ds) % self.n]:
            return False
        lat = lateral * p["side"]
        return p["inner"] <= lat <= p["inner"] + p["width"]

    def under(self, s, lateral, i=None):
        """What's under a wheel: the road's surface, kerb, the run-off's, pit or wall (past the barrier)."""
        i = int(s / self.ds) % self.n if i is None else i
        a = abs(lateral)
        edge = self.barrier_l[i] if lateral > 0 else self.barrier_r[i]
        if a <= self.width / 2:
            return self.surface
        if a > edge:
            return "wall"
        if self.in_pit(s, lateral):
            return "pit"
        if a <= self.width / 2 + KERB:
            return "kerb" if self.kerb[i] else (self.runoff_l[i] if lateral > 0 else self.runoff_r[i])
        return self.runoff_l[i] if lateral > 0 else self.runoff_r[i]

    def height(self, pos, hint=None):
        i, s, lat = self.locate(pos, hint)
        return self.point(s, lat)[1]

    def ground(self, pts):
        """The land's height at points (an (m, 2) array of x, z): just under the road and its run-off near
        the track (banking and slope included), blending smoothly between the parts of the track further
        out, so the land never comes up through the road."""
        p = np.atleast_2d(np.asarray(pts, float))
        k = max(1, int(round(4.0 / self.ds)))
        idx = np.arange(0, self.n, k)
        c, hw = self.xz[idx], self.width / 2
        grade = (np.roll(self.y, -1) - self.y)[idx] / self.ds
        low = self.y[idx] - np.abs(self.cant[idx]) * hw - 0.3
        reach = np.maximum(self.barrier_l, self.barrier_r)[idx] + 6.0
        out = np.empty(len(p))
        for a in range(0, len(p), 2048):
            q = p[a:a + 2048]
            d2 = np.sum((q[:, None, :] - c[None]) ** 2, 2)
            j = np.argmin(d2, 1)
            v = q - c[j]
            along = np.sum(v * self.tangent[idx][j], 1)
            lat = np.sum(v * self.normal[idx][j], 1)
            road = self.y[idx][j] + grade[j] * along + self.cant[idx][j] * np.clip(lat, -hw, hw) - 0.3
            w = 1.0 / (d2 + 100.0) ** 2
            far = np.sum(w * low[None], 1) / np.sum(w, 1)
            t = np.clip((np.abs(lat) - reach[j]) / 40.0, 0.0, 1.0)
            out[a:a + 2048] = road * (1 - t) + far * t
        return out

    def terrain(self, cell=8.0, margin=100.0):
        """A heightfield of the land round the track: {"x0", "z0", "cell", "heights" (nz + 1, nx + 1)}."""
        lo, hi = self.xz.min(0) - margin, self.xz.max(0) + margin
        nx, nz = int(math.ceil((hi[0] - lo[0]) / cell)), int(math.ceil((hi[1] - lo[1]) / cell))
        xs, zs = lo[0] + np.arange(nx + 1) * cell, lo[1] + np.arange(nz + 1) * cell
        gx, gz = np.meshgrid(xs, zs)
        h = self.ground(np.stack([gx.ravel(), gz.ravel()], 1)).reshape(nz + 1, nx + 1)
        return {"x0": float(lo[0]), "z0": float(lo[1]), "cell": float(cell), "heights": h}

    def grid(self, n=8):
        """Start slots behind the line, two by two, staggered: [(x, y, z, yaw)], pole first."""
        out = []
        for k in range(n):
            row, col = divmod(k, 2)
            back = 10.0 + row * 9.0 + col * 4.5
            lat = self.width / 4 * (1 if col == 0 else -1) * self.inside
            s = (-back) % self.length
            x, y, z = self.point(s, lat)
            out.append((x, y, z, self.yaw(s)))
        return out

    def racing_line(self, car="gt"):
        """The line of least curvature between the kerbs and the speeds a car of class `car` (CLASSES) can
        take round it: {"xz", "lateral", "speed", "s", "lap_time"} (arrays per sample)."""
        if car in self._lines:
            return self._lines[car]
        spec = CLASSES[car]
        if "lateral" not in self._lines:
            lim = self.width / 2 - spec["half_w"] - 0.4
            o = np.zeros(self.n)
            c, nrm = self.xz, self.normal
            for _ in range(900):
                p = c + nrm * o[:, None]
                mid = (np.roll(p, 1, 0) + np.roll(p, -1, 0)) / 2
                o = np.clip(np.sum((mid - c) * nrm, 1), -lim, lim)
            self._lines["lateral"] = _smooth(o, 3)
        o = self._lines["lateral"]
        p = self.xz + self.normal * o[:, None]
        seg = np.linalg.norm(np.roll(p, -1, 0) - p, axis=1)
        a, b = np.roll(p, 1, 0) - p, np.roll(p, -1, 0) - p
        cross = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
        den = np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1) * np.linalg.norm(a - b, axis=1)
        kappa = _smooth(np.abs(2 * cross / np.maximum(den, 1e-9)), 3)
        grip = spec["grip"] * (spec["dirt"] if self.surface == "dirt" else 1.0)
        bank_help = 1.0 + np.abs(self.cant) * 2.5
        v = np.minimum(spec["vmax"], np.sqrt(grip * bank_help * G / np.maximum(kappa, 1e-6)))
        for _ in range(2):                                 # accelerate out of corners, brake into them
            for i in range(self.n):
                j = i - 1
                v[i] = min(v[i], math.sqrt(v[j] ** 2 + 2 * spec["accel"] * (1 - v[j] / spec["vmax"]) * seg[j]))
            for i in range(self.n - 1, -1, -1):
                j = (i + 1) % self.n
                v[i] = min(v[i], math.sqrt(v[j] ** 2 + 2 * spec["brake"] * seg[i]))
        out = {"xz": p, "lateral": o, "speed": v, "s": self.s, "lap_time": float(np.sum(seg / np.maximum(v, 1)))}
        self._lines[car] = out
        return out

    # ---- what goes round it
    def scenery(self, seed=0):
        """Placements for the racing kit's trackside models: [{"asset", "variant", "seed", "pos", "yaw",
        "role"}] (pos (x, y, z); yaw radians, the model's front facing the track)."""
        rng = random.Random(f"racetrack-scenery-{self.style}-{self.seed}-{seed}")
        out = []

        def put(asset, variant, s, lat, role):
            x, y, z = self.point(s, lat)
            y = float(self.ground([(x, z)])[0])                        # on the land beside the track
            yaw = self.yaw(s) + (-math.pi / 2 if lat > 0 else math.pi / 2)    # facing the track
            out.append({"asset": asset, "variant": variant, "seed": rng.randrange(1000),
                        "pos": (round(x, 2), round(y, 2), round(z, 2)), "yaw": float(round(yaw, 4)), "role": role})

        x, y, z = self.point(0.0)
        out.append({"asset": "racing/gantry", "variant": "lights" if self.style != "rally" else "arch",
                  "seed": 0, "pos": (round(x, 2), round(y, 2), round(z, 2)), "yaw": float(round(self.yaw(0.0), 4)),
                  "params": {"span": round(self.width + 2 * KERB + 2.0, 2)}, "role": "start"})
        outside = -self.inside
        st0, ln = self.straight
        if self.pit is not None:                                       # garages along the pit lane
            p = self.pit
            lat = p["side"] * (p["inner"] + p["width"] + 9.0)
            put("racing/pit_building", "garages", (p["start"] + p["end"]) / 2 if p["start"] < p["end"]
                else (p["start"] + (p["end"] + self.length - p["start"]) / 2) % self.length, lat, "pit")

        def stand_lat(s):
            return outside * (self._edge(s, outside) + 7.0)
        if self.style in ("circuit", "oval", "street"):                  # grandstands opposite the pits
            n = 3 if self.style != "oval" else 6
            for k in range(n):
                s = (st0 + ln * (0.25 + 0.6 * k / max(1, n - 1))) % self.length
                put("racing/grandstand", "covered" if k % 2 == 0 else "open", s, stand_lat(s), "stand")
        tight = np.argsort(-np.abs(self.curvature))                      # a stand at the big corners
        used = []
        for i in tight:
            if len(used) >= (2 if self.style in ("circuit", "street") else 0):
                break
            if any(min(abs(self.s[i] - u), self.length - abs(self.s[i] - u)) < 300 for u in used):
                continue
            used.append(self.s[i])
            side = -1 if self.curvature[i] > 0 else 1                    # the outside of the corner
            put("racing/grandstand", "open", self.s[i], side * (self._edge(self.s[i], side) + 8.0), "stand")
        every = {"circuit": 160.0, "street": 120.0, "oval": 140.0, "kart": 90.0, "rally": 0.0}[self.style]
        if every:
            s = rng.uniform(40, 80)
            while s < self.length - 40:
                i = int(s / self.ds) % self.n
                if abs(self.curvature[i]) < 1 / 300:
                    side = outside if rng.random() < 0.7 else -outside
                    if not (self.pit and side == self.pit["side"] and self.in_pit(s, side * self.pit["inner"])):
                        put("racing/billboard", "banner" if self.style == "kart" else "board", s,
                            side * (self._edge(s, side) + 1.5), "billboard")
                s += every * rng.uniform(0.8, 1.3)
        if self.style in ("circuit", "rally"):                            # marshal posts
            for k in range(int(self.length // 380)):
                s = (k + 0.5) * self.length / max(1, int(self.length // 380))
                side = -1 if self.curvature[int(s / self.ds) % self.n] > 0 else 1
                put("racing/marshal_post", "post", s, side * (self._edge(s, side) + 2.5), "marshal")
        if self.style == "oval":                                         # light towers round the outside
            for k in range(int(self.length // 130)):
                s = k * 130.0
                put("racing/light_tower", "tower", s, outside * (self._edge(s, outside) + 4.0), "light")
        if self.style in ("kart", "rally"):                              # sector arches
            for s in self.sectors[1:]:
                x, y, z = self.point(s)
                out.append({"asset": "racing/gantry", "variant": "arch", "seed": 1, "pos": (x, y, z),
                            "yaw": float(round(self.yaw(s), 4)), "params": {"span": round(self.width + 3.0, 2)},
                            "role": "sector"})
        if self.style in ("circuit", "rally", "kart"):                   # trees beyond the barriers
            count = int(self.length / (25.0 if self.style == "rally" else 45.0))
            reach = np.maximum(self.barrier_l, self.barrier_r)
            for _ in range(count):
                s = rng.uniform(0, self.length)
                side = rng.choice((-1, 1))
                lat = side * (self._edge(s, side) + rng.uniform(8.0, 40.0))
                x, y, z = self.point(s, lat)
                d = np.sqrt(np.sum((self.xz - (x, z)) ** 2, 1))
                if np.all(d > reach + 6.0):
                    y = float(self.ground([(x, z)])[0])
                    out.append({"asset": "forest/tree", "variant": rng.choice(TREES), "seed": rng.randrange(50),
                                "pos": (round(x, 2), round(y, 2), round(z, 2)),
                                "yaw": float(round(rng.uniform(0, 6.28), 3)),
                                "role": "tree"})
        return out

    def _edge(self, s, side):
        i = int(s / self.ds) % self.n
        return float(self.barrier_l[i] if side > 0 else self.barrier_r[i])

    def image(self, size=256, pad=10):
        """A map of the track: size x size x 4 uint8 (transparent round it), the road white, the start red."""
        img = np.zeros((size, size, 4), np.uint8)
        lo, hi = self.xz.min(0), self.xz.max(0)
        sc = (size - 2 * pad) / max(hi - lo)
        off = (size - (hi - lo) * sc) / 2
        q = (self.xz - lo) * sc + off
        r = max(1.5, self.width * sc / 2 + 1)
        yy, xx = np.mgrid[0:size, 0:size]
        step = max(1, int(r * 0.5 / max(sc * self.ds, 1e-6)))
        for (x, z) in q[::step]:
            m = (xx - x) ** 2 + (yy - z) ** 2 <= r * r
            img[m] = (235, 235, 235, 255)
        x, z = q[0]
        img[(xx - x) ** 2 + (yy - z) ** 2 <= (r + 2) ** 2] = (230, 40, 40, 255)
        return img

    def map_xy(self, pos, size=256, pad=10):
        """Where a point (x, z) falls on image(size, pad)."""
        lo, hi = self.xz.min(0), self.xz.max(0)
        sc = (size - 2 * pad) / max(hi - lo)
        off = (size - (hi - lo) * sc) / 2
        return float((pos[0] - lo[0]) * sc + off[0]), float((pos[1] - lo[1]) * sc + off[1])

    def to_dict(self):
        return {"style": self.style, "seed": self.seed, "corners": self.corners,
                "length": round(self.length, 1), "width": self.width,
                "surface": self.surface, "barrier": self.barrier, "ds": self.ds,
                "centreline": [[round(float(x), 2), round(float(y), 2), round(float(z), 2)]
                               for (x, z), y in zip(self.xz, self.y)],
                "sectors": self.sectors, "pit": self.pit, "grid": self.grid(8)}


# --------------------------------------------------------------------------- cars and racing

class Racer:
    """An arcade car on a track: pos (x, y, z), yaw, velocity (x, z), speed; control(throttle, brake, steer, hand)
    each frame (0..1, 0..1, -1 left .. 1 right, 0..1), then the Race steps it. hand: the handbrake, which locks the
    back wheels: turned into a bend with it on, the tail comes round. spec: CLASSES[kind]."""

    def __init__(self, track, kind="gt", x=0.0, y=0.0, z=0.0, yaw=0.0, name="", colour=None):
        self.track, self.kind, self.spec = track, kind, CLASSES[kind]
        self.pos = np.array([x, y, z], float)
        self.yaw = float(yaw)
        self.vel = np.zeros(2)
        self.throttle = self.brake = self.steer = self.hand = 0.0
        self.name, self.colour = name, colour
        self.index, self.s, self.lateral = track.locate((x, z))
        self.on = track.under(self.s, self.lateral, self.index)
        self.hit = 0.0                      # the last barrier impact's speed (m/s), for sounds
        self.slip = 0.0                     # sideways speed (m/s): tyre squeal, smoke
        self.drifts = False                 # sliding from its handbrake
        self.wheel = 0.0                    # the front wheels' angle (radians), for drawing
        self.laps, self.lap_start, self.last_lap, self.best_lap = 0, 0.0, None, None
        self.sector, self.finished, self.place = 0, None, 0
        self.wrong = 0.0

    far = False                             # whether another program drives it (FarRacer)

    def state(self):
        """What a FarRacer needs to know of this car: plain numbers (and None)."""
        n = [round(float(v), 3) for v in (self.pos[0], self.pos[2], self.yaw, *self.vel, self.steer, self.throttle,
                                          self.brake)]
        times = [t if t is None else round(float(t), 3) for t in (self.finished, self.best_lap, self.last_lap)]
        return n + [self.laps, self.sector] + times

    @property
    def speed(self):
        return float(np.hypot(*self.vel))

    @property
    def forward(self):
        return np.array([math.sin(self.yaw), math.cos(self.yaw)])

    def control(self, throttle=0.0, brake=0.0, steer=0.0, hand=0.0):
        self.throttle = min(1.0, max(0.0, float(throttle)))
        self.brake = min(1.0, max(0.0, float(brake)))
        self.steer = min(1.0, max(-1.0, float(steer)))
        self.hand = min(1.0, max(0.0, float(hand)))

    def step(self, dt):
        sp, t = self.spec, self.track
        f = self.forward
        right = np.array([f[1], -f[0]])
        vf, vr = float(self.vel @ f), float(self.vel @ right)
        grip_s, drag = SURFACES.get(self.on, (0.5, 0.5))
        if self.on in ("dirt", "gravel", "lawn", "sand"):
            grip_s = max(grip_s, sp["dirt"] * (1.0 if self.on == "dirt" else 0.75)) if self.kind == "rally" \
                else grip_s
        grip = sp["grip"] * grip_s * G
        # engine and brakes along the car
        hand = self.hand
        acc = self.throttle * (1.0 - 0.8 * hand) * sp["accel"] * max(0.0, 1.0 - max(0.0, vf) / sp["vmax"])
        if self.brake > 0:
            if vf > 0.5:
                acc -= self.brake * sp["brake"] * min(1.0, grip_s + 0.2)
            else:
                acc -= self.brake * sp["accel"] * 0.5 * (1 + min(0.0, vf) / 10.0)   # reverse, slowly
        acc -= drag * vf + 0.0004 * vf * abs(vf)
        vf += acc * dt
        if hand:                                                # the back wheels drag, whichever way it rolls
            vf -= math.copysign(min(abs(vf), hand * 0.35 * grip * dt), vf)
        if self.throttle == 0 and self.brake == 0 and abs(vf) < 0.3:
            vf = 0.0
        # steering: less lock at speed; the yaw rate the tyres can hold is limited by grip
        lock = 0.55 / (1.0 + abs(vf) / 18.0)
        self.wheel = self.steer * lock
        rate = -vf / sp["base"] * math.tan(self.wheel)          # steering right turns the yaw down
        cap = grip * 1.15 / max(abs(vf), 1.0)
        if hand and vf > 3.0:                                   # with them locked the tail comes round
            swing = hand * max(0.0, 1.0 - math.atan2(max(0.0, vr * self.steer), vf) / 1.1)
            rate, cap = rate * 1.9 * swing, cap * (1.0 + 1.3 * swing)
        rate = max(-cap, min(cap, rate))
        self.yaw += rate * dt
        # the tyres pull the sideways speed down at up to their grip: past it, the car slides
        pull = grip * dt * (1.0 - 0.7 * hand)
        going, f = f * vf + right * vr, self.forward
        right = np.array([f[1], -f[0]])
        if hand:                                                # it goes on the way it was going, not where it points
            vf += (float(going @ f) - vf) * hand
            vr += (float(going @ right) - vr) * hand
        was, vr = abs(vr), vr - max(-pull, min(pull, vr))
        self.drifts = abs(vr) > 0.3 and (hand > 0 or self.drifts)
        if self.drifts and not hand and vf > 0:                 # out of a slide, the tyres send it where it points
            vf += (was - abs(vr)) * (0.35 + 0.35 * self.throttle)
        self.vel = f * vf + right * vr
        self.slip = abs(vr)
        self.pos[0] += self.vel[0] * dt
        self.pos[2] += self.vel[1] * dt
        self.index, self.s, self.lateral = t.locate((self.pos[0], self.pos[2]), self.index)
        # barriers: push back and lose the speed into them
        self.hit = 0.0
        edge = (t.barrier_l if self.lateral > 0 else t.barrier_r)[self.index] - sp["half_w"]
        if t.barrier != "none" and abs(self.lateral) > edge:
            n = t.normal[self.index] * (1 if self.lateral > 0 else -1)
            into = float(self.vel @ n)
            back = abs(self.lateral) - edge
            self.pos[0] -= n[0] * back
            self.pos[2] -= n[1] * back
            if into > 0:
                self.hit = into
                self.vel = (self.vel - n * into * 1.35) * (0.92 if into < 6 else 0.75)
            self.index, self.s, self.lateral = t.locate((self.pos[0], self.pos[2]), self.index)
        self.on = t.under(self.s, self.lateral, self.index)
        if self.on == "wall":
            self.on = t.runoff_l[self.index] if self.lateral > 0 else t.runoff_r[self.index]
        self.pos[1] = t.point(self.s, self.lateral)[1]
        going = float(self.forward @ t.tangent[self.index])
        self.wrong = self.wrong + dt if (going < -0.3 and self.speed > 3.0) else 0.0

    def pitch_roll(self):
        """The body's (pitch, roll) in radians from the road's slope and banking under it."""
        t, i = self.track, self.index
        j = (i + 1) % t.n
        grade = (t.y[j] - t.y[i]) / t.ds
        along = float(self.forward @ t.tangent[i])
        cant = t.cant[i] if abs(self.lateral) <= t.width / 2 else 0.0
        return -math.atan(grade * along), math.atan(cant * along)


class FarRacer(Racer):
    """A car that another program drives, in a race over a network: tell() what that program last said of it, and
    step(dt) moves it on from there, smoothly. racer.state() is what to send, about 15 times a second; time is on
    a clock all of them share."""

    far = True
    LOST = 1.0                              # seconds without a word before it's no longer really there

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.clock, self.said, self._turn = 0.0, None, 0.0

    @property
    def lost(self):
        return self.said is None or self.clock - self.said[0] > self.LOST

    def tell(self, time, state):
        """What its driver's program says: state() there, at a time on the shared clock."""
        x, z, yaw, vx, vz, self.steer, self.throttle, self.brake, self.laps, self.sector, self.finished, \
            self.best_lap, self.last_lap = state
        if self.said is not None and time > self.said[0]:
            turn = _wrap(yaw - self.said[1][2]) / max(0.02, time - self.said[0])
            self._turn = max(-3.0, min(3.0, turn))
        self.said = (time, (x, z, yaw, vx, vz))

    def step(self, dt):
        self.clock += dt
        self.hit = 0.0
        if self.said is None:
            return
        t, (x, z, yaw, vx, vz) = self.said
        late = max(0.0, min(0.5, self.clock - t))
        turned = self._turn * late                          # where it must be by now: on round the bend it was in
        c, s = math.cos(turned / 2), math.sin(turned / 2)
        x, z = x + (vx * c + vz * s) * late, z + (vz * c - vx * s) * late
        c, s = math.cos(turned), math.sin(turned)
        still = max(0.0, 1.0 - max(0.0, self.clock - t - 0.5) * 2)
        self.vel = np.array([vx * c + vz * s, vz * c - vx * s]) * still
        self.pos[0] += self.vel[0] * dt
        self.pos[2] += self.vel[1] * dt
        dx, dz = x - self.pos[0], z - self.pos[2]
        k = 1.0 if math.hypot(dx, dz) > 12.0 else min(1.0, dt * 9.0)
        self.pos[0] += dx * k
        self.pos[2] += dz * k
        self.yaw += _wrap(yaw + turned - self.yaw) * min(1.0, dt * 12.0)
        right = np.array([math.cos(self.yaw), -math.sin(self.yaw)])
        self.slip = abs(float(self.vel @ right))
        self.wheel = self.steer * 0.55 / (1.0 + self.speed / 18.0)
        self.index, self.s, self.lateral = self.track.locate((self.pos[0], self.pos[2]), self.index)
        self.on = self.track.under(self.s, self.lateral, self.index)
        if self.on == "wall":
            self.on = "asphalt"
        self.pos[1] = self.track.point(self.s, self.lateral)[1]


def take_over(far):
    """The Racer a FarRacer becomes when this program has to drive it from now on, with a Driver of its own."""
    r = Racer(far.track, far.kind, *far.pos, far.yaw, name=far.name, colour=far.colour)
    r.vel[:] = far.vel
    r.laps, r.sector, r.finished, r.place = far.laps, far.sector, far.finished, far.place
    r.best_lap, r.last_lap = far.best_lap, far.last_lap
    r._last_s = r.s
    return r


class Driver:
    """Drives a Racer along the racing line. skill 0..1: how close to the line's speeds it goes (0.5 a
    beginner, 1.0 flat out); drive() gives (throttle, brake, steer)."""

    def __init__(self, track, racer, skill=0.9, seed=0):
        self.track, self.car = track, racer
        self.skill = skill
        self.line = track.racing_line(racer.kind)
        self.rng = random.Random(seed)
        self.offset = 0.0                    # metres off the line, to pass a car ahead
        self.others = []

    def drive(self):
        t, c, line = self.track, self.car, self.line
        v = c.speed
        ahead = 6.0 + v * 0.55
        i = int((c.s + ahead) / t.ds) % t.n
        lat = line["lateral"][i] + self.offset
        tx, _, tz = t.point(t.s[i], lat)
        want = math.atan2(tx - c.pos[0], tz - c.pos[2])
        err = _wrap(want - c.yaw)
        steer = max(-1.0, min(1.0, -err * 2.6 / (0.55 / (1.0 + v / 18.0)) / 3.0))
        brake_look = int((c.s + 4.0 + v * v / (2 * c.spec["brake"])) / t.ds) % t.n
        here = int(c.s / t.ds) % t.n
        target = min(line["speed"][here], line["speed"][brake_look] + 2.0) * (0.62 + 0.38 * self.skill)
        if c.wrong > 1.0:                             # turned round: steer back the right way
            steer = 1.0 if _wrap(t.yaw(c.s) - c.yaw) < 0 else -1.0
            return 0.6, 0.0, steer
        throttle = 1.0 if v < target - 1 else max(0.0, (target - v + 1) / 2)
        brake = 0.0 if v < target + 1.5 else min(1.0, (v - target) / 6.0)
        self._pass()
        return throttle, brake, steer

    def _pass(self):
        """Move off the line to get by a slower car close ahead; drift back when clear."""
        c, t = self.car, self.track
        block = None
        for o in self.others:
            if o is c:
                continue
            gap = (o.s - c.s) % t.length
            if 0 < gap < 14.0 + c.speed * 0.4 and abs(o.lateral - c.lateral) < 2.6:
                block = o
                break
        if block is not None:
            side = 1.0 if block.lateral < 0 else -1.0
            lim = t.width / 2 - c.spec["half_w"] - 0.5
            self.offset = max(-lim, min(lim, self.offset + side * 0.25))
        else:
            self.offset *= 0.97


class Race:
    """Laps, sectors and places for racers on a track. step(dt) moves every car (and keeps them apart);
    events: ("sector", racer, k, time), ("lap", racer, lap, lap_time), ("best", racer, lap_time),
    ("finish", racer, place), ("hit", racer, speed), ("wrong_way", racer).

    FarRacers among them say themselves what laps they've done; they push the others, and aren't pushed."""

    def __init__(self, track, racers, laps=3):
        self.track, self.racers, self.laps = track, list(racers), int(laps)
        self.time = 0.0
        self.events = []
        self.over = False
        self.finished = []
        self.best = None
        for r in self.racers:
            r.laps, r.lap_start, r.sector = 0, 0.0, 0
            r._last_s = r.s

    def pop_events(self):
        out, self.events = self.events, []
        return out

    def step(self, dt):
        t = self.track
        self.time += dt
        for r in self.racers:
            if r.finished is not None:
                r.control(0.0, 0.6, 0.0)
            r.step(dt)
            if r.far:
                self._follow(r)
                continue
            if r.hit > 4.0:
                self.events.append(("hit", r, r.hit))
            if r.wrong > 2.0 and r.wrong - dt <= 2.0:
                self.events.append(("wrong_way", r))
            last, now = r._last_s, r.s
            r._last_s = now
            if r.sector < 2 and last < t.sectors[r.sector + 1] <= now and now - last < 50:
                r.sector += 1
                self.events.append(("sector", r, r.sector, self.time - r.lap_start))
            if last > t.length - 60 and now < 60 and r.sector == 2:     # crossed the line, having done the lap
                lap = self.time - r.lap_start
                r.laps += 1
                r.lap_start, r.sector, r.last_lap = self.time, 0, lap
                self.events.append(("lap", r, r.laps, lap))
                if r.best_lap is None or lap < r.best_lap:
                    r.best_lap = lap
                if self.best is None or lap < self.best:
                    self.best = lap
                    self.events.append(("best", r, lap))
                if r.laps >= self.laps and r.finished is None:
                    r.finished = self.time
                    self._home(r)
            elif last < 60 and now > t.length - 60 and r.sector == 0 and r.laps == 0:
                pass                                                    # rolling back over the line at the start
        self._apart()
        order = sorted(self.racers, key=lambda r: (r.finished is None, r.finished or 0, -self.progress(r)))
        for k, r in enumerate(order):
            r.place = k + 1
        if self.finished and (len(self.finished) == len(self.racers)
                              or self.time - self.finished[0].finished > 60.0):
            self.over = True

    def _home(self, r):
        self.finished.append(r)
        self.finished.sort(key=lambda q: q.finished)
        self.events.append(("finish", r, self.finished.index(r) + 1))

    def _follow(self, r):
        """What a far car's own program says it has done."""
        if r.best_lap is not None and (self.best is None or r.best_lap < self.best):
            self.best = r.best_lap
            self.events.append(("best", r, r.best_lap))
        if r.finished is not None and r not in self.finished:
            self._home(r)

    def progress(self, r):
        """Metres raced: laps done, then the distance into this lap."""
        s = r.s if not (r.sector == 0 and r.s > self.track.length * 0.66) else r.s - self.track.length
        if r.far and r.sector == 2 and r.s < self.track.length * 0.2:       # over the line, before word of it
            s += self.track.length
        return r.laps * self.track.length + s

    def standings(self):
        return sorted(self.racers, key=lambda r: r.place)

    def _apart(self):
        rs = self.racers
        for a in range(len(rs)):
            for b in range(a + 1, len(rs)):
                p, q = rs[a], rs[b]
                if (p.far and (q.far or p.lost)) or (q.far and q.lost):
                    continue
                d = np.array([q.pos[0] - p.pos[0], q.pos[2] - p.pos[2]])
                dist = float(np.hypot(*d))
                need = p.spec["half_w"] + q.spec["half_w"] + 0.9
                if 1e-6 < dist < need:
                    n = d / dist
                    push = (need - dist) / 2
                    if not p.far:
                        p.pos[0] -= n[0] * push
                        p.pos[2] -= n[1] * push
                    if not q.far:
                        q.pos[0] += n[0] * push
                        q.pos[2] += n[1] * push
                    rel = float((q.vel - p.vel) @ n)
                    if rel < 0:
                        if not p.far:
                            p.vel += n * rel * 0.5
                        if not q.far:
                            q.vel -= n * rel * 0.5
                        if -rel > 4.0:
                            self.events.append(("hit", q if p.far else p, -rel))


def race_field(track, n=8, kind=None, player=True, seed=0):
    """A grid of n racers of a class (the track style's by default): the first the player's (no driver),
    the rest with AI drivers of mixed skill. Returns (racers, drivers)."""
    kind = kind or STYLE_CLASS[track.style]
    rng = random.Random(f"race-field-{seed}")
    racers, drivers = [], []
    for k, (x, y, z, yaw) in enumerate(track.grid(n)):
        r = Racer(track, kind, x, y, z, yaw, name=f"Car {k + 1}")
        racers.append(r)
        if k or not player:
            drivers.append(Driver(track, r, skill=rng.uniform(0.82, 0.97), seed=seed * 31 + k))
    for d in drivers:
        d.others = racers
    return racers, drivers
