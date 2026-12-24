"""Ground for mechs to fight over: half a kilometre of made-up country with bases, walled yards, rocks and
woods on it, and the questions a battle asks of it. No drawing. numpy.

    from procibattle import mechfield
    field = mechfield.Field("moor", "raid", seed=3)
    field.ground(x, z)                          # height, metres
    field.sees((x0, y0, z0), (x1, y1, z1))      # nothing solid between two points
    field.path((x0, z0), (x1, z1), r=3.0)       # [(x, z), ...] a way round what a body r metres wide can't pass
    field.boxes, field.rocks, field.trees       # what stands on it, each with the kit asset that shows it

procibattle.mechwar has the machines and the rules. Space is as everywhere: x and z level, y up, headings in
radians, 0 along +z and more toward +x. A walled yard's gates are GATE metres wide: a person in armour gets
through, a mech does not. The same theme, kind and seed make the same field.
"""

import heapq
import math

import numpy as np

from .landscape import Landscape, generate
from .noise import rng_for

SIZE, CELL = 96, 6.0                    # cells, metres
HALF = SIZE * CELL / 2
EDGE = HALF - 34.0                      # nobody goes past here
GATE = 3.2
STEEP, CLIMB = 0.9, 1.3                 # rise over run a mech and a person can climb
DEEP = 3.0                              # metres of water that stop a mech

THEMES = {
    "moor": dict(title="Brackmoor", style="hills", relief=46.0, water=0.06, cool=1.0,
                 trees=[("forest/tree", "oak", 1.2), ("forest/tree", "pine", 1.0), ("forest/tree", "birch", 1.0)],
                 rocks=[("forest/rock", "outcrop", 2.0, 5.0, 9.0), ("mountain/rock", "boulder", 2.2, 4.4, 5.6)],
                 count=(380, 16)),
    "canyon": dict(title="Redshelf", style="canyon", relief=46.0, water=None, cool=0.88,
                   trees=[("desert/cactus", "saguaro", 1.2), ("desert/tree", "mesquite", 1.3),
                          ("desert/tree", "dead", 1.2)],
                   rocks=[("desert/rock", "hoodoo", 3.0, 3.6, 13.0), ("desert/rock", "butte", 1.3, 10.5, 10.0)],
                   count=(170, 18)),
    "fell": dict(title="Whitescar", style="tundra", relief=52.0, water=0.05, cool=1.15,
                 trees=[("frost/tree", "snowy_spruce", 1.0), ("frost/tree", "snowy_pine", 1.3)],
                 rocks=[("frost/ice", "seracs", 1.6, 5.4, 10.0), ("mountain/rock", "boulder", 2.2, 4.4, 5.6)],
                 count=(380, 16)),
    "ash": dict(title="Cindermark", style="dunes", relief=30.0, water=None, cool=0.8,
                trees=[("volcanic/tree", "dead_tree", 1.5), ("volcanic/tree", "charred_stump", 1.6)],
                rocks=[("volcanic/rock", "basalt_columns", 2.4, 5.6, 10.0),
                       ("volcanic/rock", "tuff_pillar", 2.0, 2.2, 14.0)], count=(180, 22))}

# what a base is built of: asset, variant, its bounds on the ground (x0, x1, z0, z1), height, how much it takes
PLANS = {
    "barracks": ("military/building", "barracks", (-9.5, 9.5, -4.3, 5.2), 5.2, 90),
    "quonset": ("military/building", "quonset", (-3.8, 3.8, -7.6, 7.6), 3.6, 70),
    "command": ("military/building", "command_post", (-5.0, 5.0, -4.0, 6.4), 8.0, 160),
    "tower": ("military/building", "guard_tower", (-2.4, 2.4, -2.4, 2.4), 11.5, 50),
    "bunker": ("military/building", "ammo_bunker", (-6.0, 6.0, -7.0, 5.0), 6.5, 170),
    "radar": ("military/building", "radar_station", (-6.0, 4.8, -2.0, 2.0), 10.0, 110),
    "shed": ("military/building", "vehicle_shed", (-6.3, 6.3, -5.3, 6.0), 6.2, 100),
    "silos": ("industrial/building", "silos", (-11.6, 11.3, -2.7, 2.7), 18.6, 130),
    "workshop": ("industrial/building", "workshop", (-7.6, 4.9, -3.8, 3.8), 6.4, 80),
    "works": ("industrial/building", "factory", (-13.2, 16.8, -9.6, 9.6), 17.0, 420),
    "container": ("industrial/prop", "container", (-6.1, 6.2, -1.2, 1.2), 2.6, 30),
    "mast": ("military/prop", "radio_mast", (-1.2, 1.2, -1.2, 1.2), 15.7, 60),
    "tent": ("military/prop", "tent", (-3.5, 3.5, -3.2, 3.2), 2.6, 15),
    "crates": ("military/prop", "ammo_crates", (-1.0, 0.9, -0.5, 0.5), 0.8, 8),
    "panel": ("industrial/prop", "control_panel", (-0.8, 0.8, -0.4, 0.3), 3.0, None),
    "wall": ("rts/building", "wall", (-2.0, 2.0, -0.4, 0.4), 3.0, None)}


class Box:
    """Something square standing on the field. x, z: its middle; hx, hz: half its size along the axes; y: the
    ground under it; h: its height. asset, variant, at (x, y, z), turn (degrees) and scale (x, y, z) are how to
    draw it. hp None can't be broken."""

    def __init__(self, name, x, y, z, turn=0, scale=(1.0, 1.0, 1.0)):
        self.name = name
        self.asset, self.variant, (x0, x1, z0, z1), h, hp = PLANS[name]
        self.at, self.turn, self.scale = (x, y, z), int(turn) % 360, scale
        x0, x1, z0, z1 = x0 * scale[0], x1 * scale[0], z0 * scale[2], z1 * scale[2]
        a = math.radians(self.turn)
        c, s = round(math.cos(a)), round(math.sin(a))
        mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
        self.x, self.z = x + mx * c + mz * s, z - mx * s + mz * c
        hx, hz = (x1 - x0) / 2, (z1 - z0) / 2
        self.hx, self.hz = (hz, hx) if s else (hx, hz)
        self.y, self.h, self.hp, self.full = y, h * scale[1], hp, hp
        self.down = False
        self.guarded = False                                    # nothing hurts it for now
        self.side = 1                                           # whose it is (1: theirs)

    @property
    def solid(self):
        return not self.down


class Site:
    """A place on the field: name, x, z, y and r (the level ground's radius)."""

    def __init__(self, name, x, z, y, r):
        self.name, self.x, self.z, self.y, self.r = name, x, z, y, r


# where the places are, by the kind of battle: name, how far across and along, the level ground's radius
LAYOUTS = {
    "shakedown": [("start", 0, -120, 22), ("range", 0, 10, 44), ("yard", 70, 90, 34)],
    "raid": [("start", 0, -195, 22), ("depot", 0, 130, 62), ("post", -95, 0, 24)],
    "hold": [("start", 0, -40, 26), ("relay", 0, 20, 52)],
    "hunt": [("start", 0, -200, 22), ("lair", 40, 120, 40), ("post", -100, 10, 24)],
    "recover": [("start", 0, -195, 22), ("yard", -120, 40, 34), ("yard", 110, 110, 34), ("post", 20, 0, 24)],
    "breach": [("start", 0, -195, 22), ("yard", -120, 60, 34), ("yard", 120, 60, 34), ("works", 0, 165, 50)],
    "convoy": [("start", -190, -170, 24), ("goal", 180, 170, 34), ("post", 60, -30, 24)]}


def _smooth(t):
    return t * t * (3 - 2 * t)


class Field:
    def __init__(self, theme="moor", kind="raid", seed=0):
        self.theme, self.kind, self.seed = theme, kind, seed
        self.look = THEMES[theme]
        rng = self.rng = rng_for("mechfield", theme, kind, seed)
        mirror = -1 if rng.random() < 0.5 else 1
        relief = self.look["relief"]
        for attempt in range(6):
            land = generate(self.look["style"], seed * 31 + attempt, SIZE, CELL, relief=relief,
                            water=self.look["water"])
            self._level(land, rng, mirror)
            self._stand(rng)
            if self._joined():
                break
            relief *= 0.75                                      # too broken up to cross: gentler
        self._plant(rng)
        self._ready()

    # -- making it

    def _level(self, land, rng, mirror):
        """Level ground for each place, blended into the country round it."""
        h = land.heights.copy()
        j, i = np.mgrid[0:SIZE + 1, 0:SIZE + 1]
        X, Z = i * CELL - HALF, j * CELL - HALF
        self.sites = []
        for name, x, z, r in LAYOUTS[self.kind]:
            x = mirror * x + rng.uniform(-22, 22)
            z = z + rng.uniform(-14, 14)
            x, z = round(x / CELL) * CELL, round(z / CELL) * CELL
            d = np.hypot(X - x, Z - z)
            y = float(np.median(h[d < r]))
            if land.water is not None:
                y = max(y, land.water + 2.0)
            k = _smooth(np.clip((r + 46.0 - d) / 46.0, 0.0, 1.0))
            h = h * (1 - k) + y * k
            self.sites.append(Site(name, x, z, y, r))
        self.land = Landscape(h, CELL, land.water, land.snow, land.palette, self.seed, land.style)
        self.water = land.water
        self.h = h.tolist()

    def site(self, name):
        return [s for s in self.sites if s.name == name]

    def _put(self, name, site, dx, dz, turn=0, scale=(1.0, 1.0, 1.0)):
        b = Box(name, site.x + dx, site.y, site.z + dz, turn, scale)
        b.site = site
        self.boxes.append(b)
        return b

    def _stand(self, rng):
        """The buildings."""
        self.boxes, self.rocks, self.trees, self.road = [], [], [], []
        for s in self.sites:
            if s.name == "yard":
                self._yard(s, rng)
            elif s.name == "depot":
                spots = [("command", 0, 22, 180), ("bunker", -34, 14, 90), ("bunker", 34, 14, 270),
                         ("silos", 0, -20, 0), ("shed", -30, -22, 0), ("radar", 32, -20, 90), ("barracks", 0, 44, 180),
                         ("tower", -48, -34, 0), ("tower", 48, -34, 0), ("container", -14, 0, 90),
                         ("container", 16, 2, 90)]
                for name, dx, dz, turn in spots:
                    self._put(name, s, dx, dz, turn)
            elif s.name == "relay":
                self._put("command", s, 0, 0, 180)
                self._put("radar", s, -18, 14, 0)
                self._put("mast", s, 18, 12)
                for dx, dz, turn in ((-26, -14, 90), (26, -14, 90), (0, 30, 0)):
                    self._put("container", s, dx, dz, turn)
            elif s.name == "works":
                self._put("works", s, 0, 0, 180)
                self._put("silos", s, -32, 10, 90)
                self._put("workshop", s, 34, 8, 270)
                for dx in (-22, 22):
                    self._put("tower", s, dx, -26)
            elif s.name == "lair":
                self._put("shed", s, -18, 16, 180)
                self._put("quonset", s, 18, 14, 0)
                self._put("tent", s, 0, 24)
                self._put("container", s, 26, -10, 90)
            elif s.name == "post":
                self._put("tent", s, -8, 6)
                self._put("tower", s, 9, 5)
                self._put("crates", s, 0, 8)
            elif s.name == "range":
                self._put("quonset", s, -30, 18)
                self._put("container", s, 26, 22, 0)
                self._put("container", s, 32, 8, 90)
            elif s.name == "goal":
                self._put("barracks", s, 0, 22, 180)
                self._put("shed", s, -22, 4, 90)
                self._put("tower", s, 20, -18)
        self._grids = {}
        self._pack()

    def _yard(self, s, rng):
        """Four walls with a gate in the middle of each, too narrow for a mech, and something worth the walk inside."""
        k = 1.7                                                 # the kit's wall, as high as a mech's hip
        long_, half = 4.0 * k, GATE / 2 + 4.0 * k
        for turn, ox, oz, ax, az in ((0, 0, -half, 1, 0), (0, 0, half, 1, 0), (90, -half, 0, 0, 1),
                                     (90, half, 0, 0, 1)):
            for side in (-1, 1):
                o = side * (GATE / 2 + long_ / 2)
                self._put("wall", s, ox + ax * o, oz + az * o, turn, (k, k, k))
        s.half = half
        s.panel = self._put("panel", s, 0.0, 0.0, 180)
        self._put("crates", s, -4.6, 4.4, int(rng.integers(0, 2)) * 90)
        self._put("crates", s, 4.6, -4.2, int(rng.integers(0, 2)) * 90)

    def _joined(self):
        """Whether a mech can walk from the start to everywhere it's needed."""
        start = self.site("start")[0]
        for s in self.sites[1:]:
            to = (s.x, s.z - s.r * 0.75)
            if self.path((start.x, start.z), to, 3.0, strict=True) is None:
                return False
        if self.kind == "convoy":
            goal = self.site("goal")[0]
            road = self.path((start.x + 14, start.z), (goal.x, goal.z), 5.0, strict=True)
            self.road = road or []
        return True

    def _plant(self, rng):
        """Rocks to hide behind, and woods."""
        many, few = self.look["count"]
        L = self.land
        slope = L.slope()

        def spots(n, room, flat):
            out = []
            for _ in range(n * 12):
                if len(out) >= n:
                    break
                x, z = rng.uniform(-EDGE, EDGE, 2)
                if slope[int((z + HALF) / CELL), int((x + HALF) / CELL)] > flat:
                    continue
                y = L.height_at(x, z)
                if self.water is not None and y < self.water + 0.8:
                    continue
                if any(math.hypot(x - s.x, z - s.z) < s.r + room for s in self.sites):
                    continue
                if self.road and min(math.hypot(x - a, z - b) for a, b in self.road) < 9.0 + room:
                    continue
                out.append((float(x), float(y), float(z)))
            return out

        for x, y, z in spots(few, 10.0, 0.45):
            if all(math.hypot(x - q["x"], z - q["z"]) > 26 for q in self.rocks):
                asset, variant, size, r, h = self.look["rocks"][int(rng.integers(len(self.look["rocks"])))]
                self.rocks.append(dict(asset=asset, variant=variant, size=size, r=r, h=h, x=x, y=y, z=z,
                                       turn=float(rng.uniform(0, 360)), seed=int(rng.integers(3))))
        groves = rng.uniform(-EDGE, EDGE, (9, 2))
        for x, y, z in spots(many, 3.0, 0.7):
            near = np.min(np.hypot(groves[:, 0] - x, groves[:, 1] - z))
            if near > 55 and rng.random() < 0.7:
                continue
            if any(math.hypot(x - q["x"], z - q["z"]) < q["r"] + 3 for q in self.rocks):
                continue
            asset, variant, size = self.look["trees"][int(rng.integers(len(self.look["trees"])))]
            self.trees.append(dict(asset=asset, variant=variant, size=size * float(rng.uniform(0.8, 1.25)), x=x, y=y,
                                   z=z, turn=float(rng.uniform(0, 360)), seed=int(rng.integers(3)), up=True))

    def _pack(self):
        """The boxes and rocks as arrays, to ask about all of them at once."""
        rows = [(b.x - b.hx, b.y - 2.0, b.z - b.hz, b.x + b.hx, b.y + b.h, b.z + b.hz) for b in self.boxes]
        rows += [(q["x"] - q["r"] * 0.8, q["y"] - 3.0, q["z"] - q["r"] * 0.8, q["x"] + q["r"] * 0.8, q["y"] + q["h"],
                  q["z"] + q["r"] * 0.8) for q in self.rocks]
        a = np.array(rows, float).reshape(-1, 6)
        self._lo, self._hi = a[:, :3], a[:, 3:]
        self._up = np.array([b.solid for b in self.boxes] + [True] * len(self.rocks), bool)

    def _ready(self):
        self._pack()
        self._grids = {}
        self._wood = {}
        for k, t in enumerate(self.trees):
            self._wood.setdefault((int(t["x"] // 12), int(t["z"] // 12)), []).append(k)

    # -- asking

    def ground(self, x, z):
        """The ground's height."""
        gx = min(SIZE - 1e-6, max(0.0, (x + HALF) / CELL))
        gz = min(SIZE - 1e-6, max(0.0, (z + HALF) / CELL))
        i, j = int(gx), int(gz)
        fx, fz = gx - i, gz - j
        a, b = self.h[j], self.h[j + 1]
        return (a[i] * (1 - fx) + a[i + 1] * fx) * (1 - fz) + (b[i] * (1 - fx) + b[i + 1] * fx) * fz

    def grade(self, x, z, dx, dz, over=3.0):
        """Rise over run going from (x, z) the way (dx, dz), a unit vector."""
        return (self.ground(x + dx * over, z + dz * over) - self.ground(x, z)) / over

    def depth(self, x, z):
        """How deep the water is there (0: dry)."""
        return 0.0 if self.water is None else max(0.0, self.water - self.ground(x, z))

    def ray(self, origin, way, far=400.0, ground=True):
        """How far a straight line goes before something solid, and what: (distance, "ground"), (distance, a Box),
        (distance, a rock) or (far, None). way is a unit vector."""
        o, d = np.asarray(origin, float), np.asarray(way, float)
        best, what = far, None
        if len(self._lo):
            with np.errstate(divide="ignore", invalid="ignore"):
                inv = 1.0 / np.where(np.abs(d) < 1e-9, 1e-9, d)
                a, b = (self._lo - o) * inv, (self._hi - o) * inv
            near, away = np.minimum(a, b).max(1), np.maximum(a, b).min(1)
            t = np.where(self._up & (away >= np.maximum(near, 0.0)), np.maximum(near, 0.0), np.inf)
            k = int(np.argmin(t))
            if t[k] < best:
                best = float(t[k])
                what = self.boxes[k] if k < len(self.boxes) else self.rocks[k - len(self.boxes)]
        if not ground:
            return best, what
        ox, oy, oz = map(float, origin)
        dx, dy, dz = map(float, way)
        t, was = 0.0, 0.0
        while t < best:
            gap = oy + dy * t - self.ground(ox + dx * t, oz + dz * t)
            if gap < 0.0:
                lo, hi = was, t
                for _ in range(7):
                    mid = (lo + hi) / 2
                    if oy + dy * mid < self.ground(ox + dx * mid, oz + dz * mid):
                        hi = mid
                    else:
                        lo = mid
                return hi, "ground"
            was = t
            t += min(16.0, max(1.2, gap * 0.8))
        return best, what

    def sees(self, a, b):
        d = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        far = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2)
        if far < 1e-6:
            return True
        return self.ray(a, (d[0] / far, d[1] / far, d[2] / far), far - 0.5)[0] >= far - 0.51

    def push(self, x, z, r, y=None, was=None):
        """(x, z) moved out of whatever solid thing a body r wide there would be in (one above it all is not).
        was: where it was a moment ago, and stays if it doesn't fit."""
        lo, hi = self._lo, self._hi
        for go in range(3):
            px, pz = np.clip(x, lo[:, 0], hi[:, 0]), np.clip(z, lo[:, 2], hi[:, 2])
            d2 = (px - x) ** 2 + (pz - z) ** 2
            hit = self._up & (d2 < r * r)
            if y is not None:
                hit &= hi[:, 1] > y + 0.4
            found = np.nonzero(hit)[0]
            if not len(found):
                break
            if go == 2:                                         # squeezed between two things
                if was is not None and d2[found].min() < (r - 0.05) ** 2:
                    x, z = was
                break
            k = int(found[np.argmin(d2[found])])
            d = math.sqrt(d2[k])
            if d > 1e-6:
                x, z = float(px[k] + (x - px[k]) / d * r), float(pz[k] + (z - pz[k]) / d * r)
            else:                                               # right inside: out by the nearest side
                outs = [(x - lo[k, 0], -1, 0), (hi[k, 0] - x, 1, 0), (z - lo[k, 2], 0, -1), (hi[k, 2] - z, 0, 1)]
                over, sx, sz = min(outs)
                x, z = float(x + sx * (over + r)), float(z + sz * (over + r))
        return max(-EDGE, min(EDGE, x)), max(-EDGE, min(EDGE, z))

    def wreck(self, box):
        """A building comes down: it is in nobody's way any more."""
        box.down = True
        self._up[self.boxes.index(box)] = False
        self._grids.clear()

    def fell(self, x, z, r):
        """The trees standing within r of a point go down; returns their numbers."""
        out = []
        for i in range(int((x - r) // 12), int((x + r) // 12) + 1):
            for j in range(int((z - r) // 12), int((z + r) // 12) + 1):
                for k in self._wood.get((i, j), ()):
                    t = self.trees[k]
                    if t["up"] and (t["x"] - x) ** 2 + (t["z"] - z) ** 2 < r * r:
                        t["up"] = False
                        out.append(k)
        return out

    # -- finding the way

    def free(self, x, z, r=3.0):
        """Whether a body r wide could stand there."""
        cell = 6.0 if r > 1.5 else 1.6
        stop = self._grid(r, cell)
        n = len(stop)
        i, j = int((x + HALF) / (2 * HALF) * n), int((z + HALF) / (2 * HALF) * n)
        return 0 <= i < n and 0 <= j < n and not stop[j, i]

    def _grid(self, r, cell):
        """Which squares a body r wide can't stand on."""
        key = (r, cell)
        if key not in self._grids:
            n = int(round(2 * HALF / cell))
            c = (np.arange(n) + 0.5) * cell - HALF
            X, Z = np.meshgrid(c, c)
            stop = np.maximum(np.abs(X), np.abs(Z)) > EDGE
            for k in np.nonzero(self._up)[0]:
                lo, hi = self._lo[k], self._hi[k]
                i0, i1 = np.searchsorted(c, (lo[0] - r, hi[0] + r))
                j0, j1 = np.searchsorted(c, (lo[2] - r, hi[2] + r))
                dx = np.maximum(np.maximum(lo[0] - c[i0:i1], c[i0:i1] - hi[0]), 0)
                dz = np.maximum(np.maximum(lo[2] - c[j0:j1], c[j0:j1] - hi[2]), 0)
                stop[j0:j1, i0:i1] |= dx[None, :] ** 2 + dz[:, None] ** 2 < r * r
            H = self.land.height_at(X, Z)
            if cell == CELL:                                    # the steepest edge of each square
                h = self.land.heights
                dx, dz = np.abs(np.diff(h, axis=1)) / CELL, np.abs(np.diff(h, axis=0)) / CELL
                rise = np.hypot(np.maximum(dx[1:], dx[:-1]), np.maximum(dz[:, 1:], dz[:, :-1]))
            else:
                gz, gx = np.gradient(H, cell)
                rise = np.hypot(gx, gz)
            stop |= rise > (STEEP * 0.95 if r > 1.5 else CLIMB * 0.85)
            if self.water is not None:
                stop |= H < self.water - (0.5 if r > 4 else DEEP - 0.9 if r > 1.5 else 0.8)
            self._grids[key] = stop
        return self._grids[key]

    def path(self, a, b, r=3.0, cell=None, strict=False):
        """A way from a to b for a body r wide, as points to walk between (b last). Without one: straight there, or
        None with strict."""
        cell = cell or (6.0 if r > 1.5 else 1.6)
        stop = self._grid(r, cell)
        n = len(stop)
        size = 2 * HALF

        def square(p):
            i, j = (min(n - 1, max(0, int((q + HALF) / size * n))) for q in p)
            if stop[j, i]:                                      # the nearest one that's free
                for reach in range(1, 9):
                    ring = [(max(abs(di), abs(dj)) != reach, di * di + dj * dj, i + di, j + dj)
                            for di in range(-reach, reach + 1) for dj in range(-reach, reach + 1)
                            if 0 <= i + di < n and 0 <= j + dj < n and not stop[j + dj, i + di]]
                    if ring:
                        return min(ring)[2:]
            return i, j

        start, goal = square(a), square(b)
        gi, gj = goal
        best, came, heap = {start: 0.0}, {}, [(0.0, start)]
        shut = set()
        while heap:
            _, at = heapq.heappop(heap)
            if at == goal:
                break
            if at in shut:
                continue
            shut.add(at)
            i, j = at
            for di, dj, step in ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, 1.414), (1, -1, 1.414),
                                 (-1, 1, 1.414), (-1, -1, 1.414)):
                p, q = i + di, j + dj
                if not (0 <= p < n and 0 <= q < n) or stop[q, p] or (di and dj and (stop[j, p] or stop[q, i])):
                    continue
                far = best[at] + step
                if far < best.get((p, q), 1e9):
                    best[p, q], came[p, q] = far, at
                    dx, dy = abs(gi - p), abs(gj - q)
                    heapq.heappush(heap, (far + (dx + dy - 0.586 * min(dx, dy)) * 1.02, (p, q)))
        if goal not in best:
            return None if strict else [tuple(b)]
        cells = [goal]
        while cells[-1] != start:
            cells.append(came[cells[-1]])
        cells.reverse()

        def clear(p, q):                                        # nothing in the way between two squares
            steps = max(abs(q[0] - p[0]), abs(q[1] - p[1])) * 2
            return all(not stop[int(p[1] + (q[1] - p[1]) * k / steps + 0.5),
                                int(p[0] + (q[0] - p[0]) * k / steps + 0.5)] for k in range(1, steps))

        out, k = [], 0
        while k < len(cells) - 1:
            far = k + 1
            while far + 1 < len(cells) and far - k < 12 and clear(cells[k], cells[far + 1]):
                far += 1
            k = far
            i, j = cells[k]
            out.append(((i + 0.5) * cell - HALF, (j + 0.5) * cell - HALF))
        end = stop[min(n - 1, max(0, int((b[1] + HALF) / size * n))), min(n - 1, max(0, int((b[0] + HALF) / size * n)))]
        if not end:
            out = out[:-1] + [tuple(b)]
        return out or [tuple(b)]
