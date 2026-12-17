"""Arenas: interior battlefields for real-time strategy games. One storey, no
roof, seen from above: big halls joined by wide corridors, narrow passages
for choke points, raised platforms with ramps for high ground, pillars for
cover, and a base hall and resource spots for each of 2 to 4 players, laid
out with rotational symmetry so every player gets the same map.

    a = arena.generate(players=2, seed=7, style="bunker")
    a.starts[0]["pos"]           # (x, z) of player 0's HQ site, in [0, size]
    a.height_at(x, z)            # 0 on the floor, 2 on a platform, between on a ramp
    a.walkable(x, z)
    a.line_clear(p, q)           # nothing in the way (walls, pillars, cliffs)
    field = a.field(goal)        # a distance field to goal (numpy, cached)
    a.steer(pos, goal)           # the point to head for now, on the way to goal
    a.path(p, q)                 # a list of points
    a.image()                    # a minimap (RGB)
    a.model()                    # the level, in the "rts" atlas
    a.to_dict()                  # the map as plain data (grids, starts, spots)

The arena lies on x and z in [0, size], its floor at y = 0. Players sit round
the middle: two in opposite corners (the first in the low-x, high-z one),
three a third of a turn apart, four in the corners. Between each pair of
neighbours is an expansion hall (resources under a raised shelf), and the
middle hall may have a dais with a ramp toward each player. The grid (cell 2
m) holds what is walkable and how high it is; corridors are at least 8 m
wide, so tanks get through, and their narrowest points are in `chokes`.
Only numpy is needed, so a game can use it as it runs.
"""

import math
import random

import numpy as np

from .mesh import Mesh, Model, flat_poly, wall

CELL = 2.0
WALL = 4.5          # the walls' height
PLATFORM = 2.0      # the platforms' height
RAMP = 8.0          # a ramp's length
STEP = 1.0          # the most a unit climbs from one cell to the next
SIZES = {2: 160, 3: 208, 4: 208}

STYLES = {
    "bunker": {"floor": "concrete", "wall": "panel", "skirt": "hazard", "cap": "grille", "top": "deck",
               "cliff": "metal", "ramp": "tread", "light": "glow", "props": ["crate", "crate_stack"],
               "node": "ore_node"},
    "foundry": {"floor": "metal", "wall": "rust", "skirt": "hazard", "cap": "char", "top": "gunmetal",
                "cliff": "rust", "ramp": "tread", "light": "glow", "props": ["crate_stack", "crate"],
                "node": "oil_seep"},
    "ruins": {"floor": "plaster", "wall": "brick", "skirt": "stone", "cap": "rubble", "top": "stone",
              "cliff": "stone", "ramp": "stone", "light": None, "props": ["rock", "boulders"],
              "node": "crystal_node"},
    "cavern": {"floor": "dirt", "wall": "rock", "skirt": "rock", "cap": "char", "top": "rock",
               "cliff": "rock", "ramp": "dirt", "light": None, "props": ["boulders", "rock"],
               "node": "crystal_node"},
}

N8 = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
      (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]


# --------------------------------------------------------------------------- shapes

class Shape:
    """A rectangle (cut corners optional), regular octagon or circle, turned by
    `ang` about its centre; coordinates are about the arena's middle."""

    def __init__(self, kind, cx, cz, hw, hd=None, ang=0.0, cham=0.0, **tags):
        self.kind, self.cx, self.cz, self.hw = kind, cx, cz, hw
        self.hd = hw if hd is None else hd
        self.ang, self.cham, self.tags = ang, cham, tags

    def local(self, x, z):
        c, s = math.cos(self.ang), math.sin(self.ang)
        dx, dz = x - self.cx, z - self.cz
        return dx * c + dz * s, -dx * s + dz * c

    def contains(self, x, z, grow=0.0):
        grow += 1e-6  # points exactly on an edge count as inside, whichever copy of a shape it is
        u, v = self.local(x, z)
        if self.kind == "circle":
            return u * u + v * v <= (self.hw + grow) ** 2
        au, av = abs(u), abs(v)
        if self.kind == "oct":
            r = self.hw + grow
            return (au <= r) & (av <= r) & (au + av <= r * math.sqrt(2))
        return (au <= self.hw + grow) & (av <= self.hd + grow) & (au + av <= self.hw + self.hd - self.cham + grow)

    def turned(self, a):
        """This shape turned by a about the arena's middle."""
        c, s = math.cos(a), math.sin(a)
        return Shape(self.kind, self.cx * c - self.cz * s, self.cx * s + self.cz * c, self.hw, self.hd,
                     self.ang + a, self.cham, **self.tags)

    def outline(self, segments=24):
        """The outline, counter-clockwise seen from above (x right, z down the page)."""
        if self.kind == "circle":
            pts = [(self.hw * math.cos(2 * math.pi * k / segments), self.hw * math.sin(2 * math.pi * k / segments))
                   for k in range(segments)]
        elif self.kind == "oct":
            r, t = self.hw, self.hw * math.tan(math.pi / 8)
            pts = [(r, -t), (r, t), (t, r), (-t, r), (-r, t), (-r, -t), (-t, -r), (t, -r)]
        else:
            w, d, k = self.hw, self.hd, min(self.cham, self.hw, self.hd)
            pts = [(w, -d + k), (w, d - k), (w - k, d), (-w + k, d), (-w, d - k), (-w, -d + k), (-w + k, -d),
                   (w - k, -d)] if k > 0 else [(w, -d), (w, d), (-w, d), (-w, -d)]
        c, s = math.cos(self.ang), math.sin(self.ang)
        return [(self.cx + u * c - v * s, self.cz + u * s + v * c) for u, v in pts]

    def ramp_height(self, x, z, top):
        """On a ramp (a rect rising toward its local +u): the height at (x, z)."""
        u, _ = self.local(x, z)
        return top * min(max((u + self.hw) / (2 * self.hw), 0.0), 1.0)


def _segment(a, b, width, **tags):
    """A corridor piece from a to b, `width` wide (ends overlapping by half a width)."""
    (ax, az), (bx, bz) = a, b
    n = math.hypot(bx - ax, bz - az)
    return Shape("rect", (ax + bx) / 2, (az + bz) / 2, n / 2 + width / 2, width / 2, math.atan2(bz - az, bx - ax),
                 **tags)


def _octilinear(a, b, diag_first):
    """Points of a path from a to b in straight and 45-degree runs."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    d = min(abs(dx), abs(dz))
    if d < 1e-6 or abs(abs(dx) - abs(dz)) < 1e-6:
        return [a, b]
    sx, sz = math.copysign(d, dx), math.copysign(d, dz)
    if diag_first:
        return [a, (a[0] + sx, a[1] + sz), b]
    return [a, (b[0] - sx, b[1] - sz), b]


# --------------------------------------------------------------------------- the arena

class Arena:
    """A generated interior battlefield: see the module docstring."""

    def __init__(self, players, size, seed, style):
        self.players, self.size, self.seed, self.style = players, float(size), seed, style
        self.cell = CELL
        self.n = int(round(size / CELL))
        self.floors, self.solids, self.platforms, self.ramps = [], [], [], []
        self.starts, self.resources, self.chokes, self.props, self.halls = [], [], [], [], []
        self._fields = {}

    # ---- coordinates

    def centre_of(self, i, j):
        return ((i + 0.5) * self.cell, (j + 0.5) * self.cell)

    def cell_of(self, x, z):
        return (min(max(int(x / self.cell), 0), self.n - 1), min(max(int(z / self.cell), 0), self.n - 1))

    def _rasterise(self):
        h = self.size / 2
        ax = (np.arange(self.n) + 0.5) * self.cell - h
        X, Z = np.meshgrid(ax, ax)     # [j, i]: rows are z, columns x
        self._X, self._Z = X, Z
        open_ = np.zeros((self.n, self.n), bool)
        for s in self.floors:
            open_ |= s.contains(X, Z)
        solid = np.zeros_like(open_)
        for s in self.solids:
            solid |= s.contains(X, Z)
        open_ &= ~solid
        open_[0, :] = open_[-1, :] = open_[:, 0] = open_[:, -1] = False
        height = np.zeros((self.n, self.n))
        for s in self.platforms:
            height[s.contains(X, Z)] = PLATFORM
        ramp = np.zeros_like(open_)
        for s in self.ramps:
            inside = s.contains(X, Z)
            ramp |= inside
            u, _ = s.local(X, Z)
            height[inside] = (PLATFORM * np.clip((u + s.hw) / (2 * s.hw), 0, 1))[inside]
        self.open = open_
        self.ramp = ramp & open_
        self.height = np.where(open_, height, 0.0)
        self.walk = open_.copy()
        for x, z, r in self.props_solid():  # every cell whose middle is under the prop
            self.walk &= (X + h - x) ** 2 + (Z + h - z) ** 2 > (r + 1e-6) ** 2
        near = np.zeros_like(open_)
        for di, dj, _ in N8:
            near |= ~np.roll(np.roll(self.walk, dj, 0), di, 1)
        self._cost = np.where(near, 2.5, 1.0)
        self._edges = []
        for di, dj, w in N8:  # which neighbour steps are allowed (both walkable, no cliff)
            other_w = np.roll(np.roll(self.walk, -dj, 0), -di, 1)
            other_h = np.roll(np.roll(self.height, -dj, 0), -di, 1)
            ok = self.walk & other_w & (np.abs(other_h - self.height) <= STEP)
            if di and dj:  # no cutting corners round walls
                ok &= np.roll(self.walk, -di, 1) & np.roll(self.walk, -dj, 0)
            self._edges.append((di, dj, w, ok))

    def props_solid(self):
        return [(p["pos"][0], p["pos"][1], p["radius"]) for p in self.props if p.get("solid", True)]

    # ---- queries

    def _local(self, x, z):
        return x - self.size / 2, z - self.size / 2

    def height_at(self, x, z):
        """The floor's height at (x, z): exact on ramps and platforms."""
        u, v = self._local(x, z)
        for s in self.ramps:
            if s.contains(u, v):
                return s.ramp_height(u, v, PLATFORM)
        for s in self.platforms:
            if s.contains(u, v):
                return PLATFORM
        return 0.0

    def walkable(self, x, z):
        if not (0 <= x < self.size and 0 <= z < self.size):
            return False
        i, j = self.cell_of(x, z)
        return bool(self.walk[j, i])

    def line_clear(self, a, b, step=None):
        """Whether a straight walk from a to b (x, z) stays on walkable cells without dropping off or
        climbing a cliff (shots use it too: walls and pillars block, low cliffs don't)."""
        step = step or self.cell * 0.5
        n = max(int(math.hypot(b[0] - a[0], b[1] - a[1]) / step), 1)
        prev = None
        for k in range(n + 1):
            x = a[0] + (b[0] - a[0]) * k / n
            z = a[1] + (b[1] - a[1]) * k / n
            if not self.walkable(x, z):
                return False
            i, j = self.cell_of(x, z)
            h = self.height[j, i]
            if prev is not None and abs(h - prev) > STEP:
                return False
            prev = h
        return True

    def sight_clear(self, a, b):
        """Whether nothing taller than a platform is between a and b (walls and pillars block a shot)."""
        n = max(int(math.hypot(b[0] - a[0], b[1] - a[1]) / (self.cell * 0.5)), 1)
        for k in range(1, n):
            x = a[0] + (b[0] - a[0]) * k / n
            z = a[1] + (b[1] - a[1]) * k / n
            i, j = self.cell_of(x, z)
            if not self.open[j, i]:
                return False
        return True

    def field(self, goal):
        """Distances (in cells, walls costing a little more to hug) from every cell to the cell of goal;
        unreachable cells are inf. Cached per goal cell."""
        gi, gj = self.cell_of(*goal)
        key = (gi, gj)
        if key in self._fields:
            return self._fields[key]
        if not self.walk[gj, gi]:  # aim for the nearest walkable cell
            gi, gj = self.nearest_walkable(gi, gj)
        d = np.full((self.n, self.n), np.inf)
        d[gj, gi] = 0.0
        for _ in range(self.n * 4):
            best = d
            for di, dj, w, ok in self._edges:
                # a cell can come from its neighbour (i + di, j + dj) if the step between them is allowed
                there = np.roll(np.roll(d, -dj, 0), -di, 1)
                cand = np.where(ok, there + w * self._cost, np.inf)
                best = np.minimum(best, cand)
            if np.array_equal(best, d):
                break
            d = best
        if len(self._fields) > 48:
            self._fields.pop(next(iter(self._fields)))
        self._fields[key] = d
        return d

    def nearest_walkable(self, i, j):
        js, is_ = np.nonzero(self.walk)
        k = int(np.argmin((is_ - i) ** 2 + (js - j) ** 2))
        return int(is_[k]), int(js[k])

    def _descend(self, d, i, j, steps):
        out = []
        for _ in range(steps):
            best, nxt = d[j, i], None
            for di, dj, w, ok in self._edges:
                if ok[j, i]:
                    ni, nj = (i + di) % self.n, (j + dj) % self.n
                    if d[nj, ni] < best:
                        best, nxt = d[nj, ni], (ni, nj)
            if nxt is None:
                break
            i, j = nxt
            out.append((i, j))
        return out

    def steer(self, pos, goal, look=10):
        """Where a unit at pos should head now to reach goal: goal itself if the way is clear, else the
        farthest point down the distance field that it can walk straight to."""
        if self.line_clear(pos, goal):
            return goal
        d = self.field(goal)
        i, j = self.cell_of(*pos)
        if not np.isfinite(d[j, i]):
            i, j = self.nearest_walkable(i, j)
            return self.centre_of(i, j)
        chain = self._descend(d, i, j, look)
        for c in reversed(chain):
            p = self.centre_of(*c)
            if self.line_clear(pos, p):
                return p
        return self.centre_of(*chain[0]) if chain else goal

    def path(self, a, b):
        """Points (x, z) from a to b, or None if b can't be reached."""
        d = self.field(b)
        i, j = self.cell_of(*a)
        if not np.isfinite(d[j, i]):
            return None
        cells = [(i, j)] + self._descend(d, i, j, self.n * self.n)
        pts, here = [tuple(a)], tuple(a)
        k = 0
        while k < len(cells):  # keep only the corners: the farthest cell in a straight line, each time
            far = k
            for m in range(len(cells) - 1, k, -1):
                if self.line_clear(here, self.centre_of(*cells[m])):
                    far = m
                    break
            here = self.centre_of(*cells[far])
            pts.append(here)
            k = far + 1
        pts.append(tuple(b))
        return pts

    # ---- output

    def image(self, scale=4):
        """A minimap, (n * scale) square RGB: walls dark, floor, platforms lighter, ramps, resource spots
        (gold) and the players' starts (their colours)."""
        img = np.zeros((self.n, self.n, 3), np.uint8)
        img[:] = (28, 30, 34)
        img[self.open] = (92, 96, 100)
        img[self.open & (self.height >= PLATFORM - 1e-6)] = (140, 146, 150)
        img[self.ramp] = (118, 122, 128)
        img[self.open & ~self.walk] = (70, 62, 50)
        img = np.repeat(np.repeat(img, scale, 0), scale, 1)
        colours = [(60, 120, 230), (220, 60, 50), (70, 190, 80), (180, 80, 220)]

        def dot(x, z, r, col):
            cx, cz = x / self.cell * scale, z / self.cell * scale
            yy, xx = np.mgrid[0:img.shape[0], 0:img.shape[1]]
            img[(xx - cx) ** 2 + (yy - cz) ** 2 <= (r * scale) ** 2] = col

        for s in self.resources:
            dot(*s["pos"], 1.6, (240, 200, 60))
        for k, s in enumerate(self.starts):
            dot(*s["pos"], 2.2, colours[k % 4])
        return img

    def to_dict(self):
        """The map as plain data: grids as rows of numbers, starts, resources, platforms, ramps, chokes."""
        return {"format": "procibattle.arena/1", "players": self.players, "size": self.size, "cell": self.cell,
                "seed": self.seed, "style": self.style, "wall_height": WALL, "platform_height": PLATFORM,
                "walk": self.walk.astype(int).tolist(), "height": np.round(self.height, 3).tolist(),
                "starts": self.starts, "resources": self.resources, "chokes": self.chokes,
                "halls": self.halls,
                "platforms": [[[round(x + self.size / 2, 3), round(z + self.size / 2, 3)] for x, z in s.outline()]
                              for s in self.platforms],
                "ramps": [{"outline": [[round(x + self.size / 2, 3), round(z + self.size / 2, 3)]
                                       for x, z in s.outline()],
                           "up": [round(math.cos(s.ang), 4), round(math.sin(s.ang), 4)]} for s in self.ramps],
                "props": self.props}

    def model(self, furnished=True, name=None):
        """The level as one model in the "rts" atlas (see build_model)."""
        return build_model(self, furnished, name)


# --------------------------------------------------------------------------- generating

def generate(players=2, seed=0, style="bunker", size=None, base=60.0, tries=60):
    """An Arena for 2 to 4 players (see the module docstring). size defaults by players (160 m for two,
    208 m for three or four); base is the side of each player's base hall."""
    if players not in (2, 3, 4):
        raise ValueError("players must be 2, 3 or 4")
    if style not in STYLES:
        raise ValueError(f"style must be one of {sorted(STYLES)}")
    size = float(size or SIZES[players])
    size = round(size / 4) * 4  # the middle on a cell corner, so turns of 90 degrees map cells to cells
    for attempt in range(tries):
        rng = random.Random(f"arena-{players}-{style}-{seed}-{attempt}")
        a = _attempt(players, size, base, seed, style, rng)
        if a is not None:
            return a
    raise ValueError(f"no arena for {players} players, seed {seed}, size {size}")


def _fit(shape_at, players, half, margin):
    """The largest distance from the middle at which shape_at(r) (and its turned copies) stays inside."""
    lo, hi = 0.0, half
    for _ in range(30):
        mid = (lo + hi) / 2
        ok = True
        for k in range(players):
            pts = shape_at(mid).turned(2 * math.pi * k / players).outline()
            if any(abs(x) > half - margin or abs(z) > half - margin for x, z in pts):
                ok = False
                break
        lo, hi = (mid, hi) if ok else (lo, mid)
    return lo


def _snap(v, step=CELL):
    return round(v / step) * step


def _attempt(players, size, base, seed, style, rng):
    a = Arena(players, size, seed, style)
    half = size / 2
    phi0 = math.radians(135.0) if players in (2, 4) else math.radians(90.0)
    turns = [2 * math.pi * k / players for k in range(players)]
    square = players in (2, 4)
    bh = base / 2

    def at(phi, r):
        return (r * math.cos(phi), r * math.sin(phi))

    # the reference player's base hall, as far out as it fits
    rb = _fit(lambda r: Shape("rect", *at(phi0, r), bh, bh), players, half, CELL)
    bx, bz = at(phi0, rb)
    if square:
        bx, bz = _snap(bx), _snap(bz)
    base_hall = Shape("rect", bx, bz, bh, bh, cham=4.0, role="base")
    # the expansion hall between this player and the next (and, by symmetry, the previous)
    ew, ed = _snap(rng.uniform(0.11, 0.15) * size), _snap(rng.uniform(0.09, 0.12) * size)
    phie = phi0 + math.pi / players
    re_ = _fit(lambda r: Shape("rect", *at(phie, r), ew, ed), players, half, CELL)
    ex, ez = at(phie, re_)
    if square:
        ex, ez = _snap(ex), _snap(ez)
    exp_hall = Shape("rect", ex, ez, ew, ed, cham=4.0, role="expansion")
    # the middle hall
    rc = _snap(rng.uniform(0.1, 0.14) * size)
    mid = Shape("oct" if square else "circle", 0.0, 0.0, rc, role="centre")
    # corridors: base to middle, base to both neighbouring expansions, expansion to middle
    wide, narrow = _snap(rng.uniform(10, 14)), 8.0 + CELL * rng.randrange(0, 2)
    corridors = []

    def corridor(a_, b_, width, kind):
        pts = _octilinear(a_, b_, rng.random() < 0.5)
        segs = [_segment(p, q, width, role="corridor") for p, q in zip(pts, pts[1:])]
        corridors.append({"kind": kind, "width": width, "points": pts, "shapes": segs})

    corridor((bx, bz), (0.0, 0.0), wide, "main")
    prev_exp = Shape("rect", ex, ez, ew, ed).turned(-2 * math.pi / players)
    corridor((bx, bz), (ex, ez), narrow, "flank")
    corridor((bx, bz), (prev_exp.cx, prev_exp.cz), narrow, "flank")
    if rng.random() < 0.75:
        corridor((ex, ez), (0.0, 0.0), _snap(rng.uniform(8, 12)), "inner")
    # high ground: a shelf along the expansion hall's outer side, a ramp down from it
    out_x, out_z = ex, ez
    if abs(out_x) * ed >= abs(out_z) * ew:  # the shelf on the x side
        depth = _snap(rng.uniform(6, 8))
        sx = ex + math.copysign(ew - depth / 2, out_x)
        shelf = Shape("rect", sx, ez, depth / 2, ed, role="shelf")
        inward = (-math.copysign(1, out_x), 0.0)
        span = ed
    else:
        depth = _snap(rng.uniform(6, 8))
        sz = ez + math.copysign(ed - depth / 2, out_z)
        shelf = Shape("rect", ex, sz, ew, depth / 2, role="shelf")
        inward = (0.0, -math.copysign(1, out_z))
        span = ew
    along = rng.choice([-1, 1]) * (span - 6.0)
    rw = 6.0
    edge = (shelf.cx + inward[0] * shelf.hw, shelf.cz + inward[1] * shelf.hd)
    rcx = edge[0] + inward[0] * RAMP / 2 + (along if inward[0] == 0 else 0)
    rcz = edge[1] + inward[1] * RAMP / 2 + (along if inward[1] == 0 else 0)
    ramp = Shape("rect", rcx, rcz, RAMP / 2, rw / 2, math.atan2(-inward[1], -inward[0]), role="ramp")
    # the dais in the middle, with a ramp toward each player
    dais, dais_ramps = None, []
    if rng.random() < 0.7:
        rd = _snap(rc * rng.uniform(0.38, 0.5))
        dais = Shape("oct" if square else "circle", 0.0, 0.0, rd, role="dais")
        ang = phi0 + math.pi
        dist = rd + RAMP / 2 - 0.5
        dais_ramps.append(Shape("rect", *at(phi0, dist), RAMP / 2, 3.0, ang, role="ramp"))
    # pillars: cover in the middle and the expansion halls
    pillars = []
    for k in range(rng.randrange(0, 3)):
        r = rng.uniform(rc * 0.55, rc * 0.85) if dais is None else rng.uniform(dais.hw + 4, rc - 4)
        p = at(phi0 + rng.uniform(-math.pi / players, math.pi / players) * 0.8, r)
        if square:
            p = (_snap(p[0], 4.0), _snap(p[1], 4.0))
        pillars.append(Shape("rect", p[0], p[1], 2.0, 2.0, role="pillar"))
    for k in range(rng.randrange(0, 3)):
        px = ex + rng.uniform(-ew + 6, ew - 6)
        pz = ez + rng.uniform(-ed + 6, ed - 6)
        if square:
            px, pz = _snap(px, 4.0), _snap(pz, 4.0)
        pillars.append(Shape("rect", px, pz, 2.0, 2.0, role="pillar"))

    # every player's copy
    for k, t in enumerate(turns):
        a.floors += [base_hall.turned(t), exp_hall.turned(t)]
        for c in corridors:
            a.floors += [s.turned(t) for s in c["shapes"]]
        a.platforms.append(shelf.turned(t))
        a.ramps.append(ramp.turned(t))
        a.solids += [p.turned(t) for p in pillars]
        a.ramps += [r.turned(t) for r in dais_ramps]
    a.floors.append(mid)
    if dais is not None:
        a.platforms.append(dais)

    # no other player's corridor or pillar through a base hall; ramps and spots clear of pillars
    bases = [base_hall.turned(t) for t in turns]
    a._rasterise()
    X, Z = a._X, a._Z
    for k, b in enumerate(bases):
        inside = b.contains(X, Z)
        if not a.walk[inside].all() or (a.height[inside] != 0).any():
            return None
        for m, t in enumerate(turns):
            if m == k:
                continue
            for c in corridors:
                for s in c["shapes"]:
                    if (s.turned(t).contains(X, Z) & b.contains(X, Z, grow=4.0)).any():
                        return None
    for r in a.ramps:
        if (r.contains(X, Z) & ~a.walk).sum() > 2:
            return None
    for t in turns:  # a wall at least 4 m thick between the expansion halls and the base halls
        e = exp_hall.turned(t).contains(X, Z, grow=4.0)
        if any((e & b.contains(X, Z)).any() for b in bases):
            return None

    off = half

    def world(p):
        return (round(p[0] + off, 3), round(p[1] + off, 3))

    # starts, resources, halls, chokes
    for k, t in enumerate(turns):
        b = bases[k]
        toward = (-math.cos(phi0 + t), -math.sin(phi0 + t))
        a.starts.append({"player": k, "pos": world((b.cx, b.cz)), "toward": [round(toward[0], 4), round(toward[1], 4)],
                         "turn": round(t, 6),
                         "base": [round(min(x for x, _ in b.outline()) + off, 3),
                                  round(min(z for _, z in b.outline()) + off, 3),
                                  round(max(x for x, _ in b.outline()) + off, 3),
                                  round(max(z for _, z in b.outline()) + off, 3)]})
        far = 0.42 * base  # to one side of the hall, clear of the way out toward the middle
        side = (toward[1], -toward[0])
        a.resources.append({"kind": "main", "owner": k,
                            "pos": world((b.cx + side[0] * far, b.cz + side[1] * far))})
        e = exp_hall.turned(t)
        sh = shelf.turned(t)
        # the spot in the hall's floor, in front of the shelf
        d = (e.cx - sh.cx, e.cz - sh.cz)
        n = math.hypot(*d) or 1.0
        spot = (sh.cx + d[0] / n * (depth / 2 + 7.0), sh.cz + d[1] / n * (depth / 2 + 7.0))
        a.resources.append({"kind": "expansion", "owner": None, "pos": world(spot)})
        a.halls.append({"kind": "base", "player": k, "outline": [world(p) for p in b.outline()]})
        a.halls.append({"kind": "expansion", "outline": [world(p) for p in e.outline()]})
        for c in corridors:
            pts = [Shape("rect", x, z, 1, 1).turned(t) for x, z in c["points"]]
            p0, p1 = (pts[0].cx, pts[0].cz), (pts[-1].cx, pts[-1].cz)
            a.chokes.append({"kind": c["kind"], "width": c["width"], "a": world(p0), "b": world(p1)})
    a.halls.append({"kind": "centre", "outline": [world(p) for p in mid.outline()]})
    # props along the walls of the expansion halls and the middle (cover; they block)
    kinds = STYLES[style]["props"]
    ref_props = []
    for k in range(rng.randrange(2, 5)):
        side = rng.choice(["x", "z"])
        sgn = rng.choice([-1, 1])
        if side == "x":
            p = (ex + sgn * (ew - 2.0), ez + rng.uniform(-ed + 4, ed - 4))
        else:
            p = (ex + rng.uniform(-ew + 4, ew - 4), ez + sgn * (ed - 2.0))
        ref_props.append((p, rng.choice(kinds), rng.uniform(0, 360)))
    for k, t in enumerate(turns):
        c, s = math.cos(t), math.sin(t)
        for (px, pz), kind, yaw in ref_props:
            q = (px * c - pz * s, px * s + pz * c)
            a.props.append({"kind": kind, "pos": world(q), "yaw": round(yaw + math.degrees(t), 2), "radius": 1.6})
    for p in a.props:
        if any(r.contains(p["pos"][0] - off, p["pos"][1] - off, grow=2.5) for r in a.ramps):
            return None
    a._rasterise()
    # walkable, reachable (with room for a tank), and nothing on a spot
    fat = a.walk.copy()
    for di, dj, _ in N8:
        fat &= np.roll(np.roll(a.walk, dj, 0), di, 1)
    for p in a.props:
        for s in a.resources:
            if math.hypot(p["pos"][0] - s["pos"][0], p["pos"][1] - s["pos"][1]) < 12:
                return None
    d = a.field(a.starts[0]["pos"])
    for s in a.starts + a.resources:
        i, j = a.cell_of(*s["pos"])
        if not (a.walk[j, i] and np.isfinite(d[j, i])):
            return None
    for r in a.ramps:  # each platform can be climbed
        u = Shape("rect", r.cx + math.cos(r.ang) * r.hw, r.cz + math.sin(r.ang) * r.hw, 0.5, 0.5)
        i, j = a.cell_of(u.cx + off, u.cz + off)
        if not np.isfinite(d[j, i]):
            return None
    for s in a.starts:  # a tank fits from each base to every other
        i, j = a.cell_of(*s["pos"])
        if not fat[j, i]:
            return None
    fat_field = _fat_reach(a, fat)
    for s in a.starts:
        i, j = a.cell_of(*s["pos"])
        if not fat_field[j, i]:
            return None
    a._fields = {}
    return a


def _fat_reach(a, fat):
    """Cells reachable from the first start through cells with walkable room all round (no cliffs)."""
    i, j = a.cell_of(*a.starts[0]["pos"])
    seen = np.zeros_like(fat)
    seen[j, i] = True
    while True:
        grow = seen.copy()
        for di, dj, w, ok in a._edges:
            grow |= np.roll(np.roll(seen & ok, dj, 0), di, 1) & fat
        if np.array_equal(grow, seen):
            return seen
        seen = grow


# --------------------------------------------------------------------------- the model

def _march(mask, joined):
    """Marching squares over the cell centres of mask: for each 2 x 2 block of samples, the polygon of
    the inside (saddles joined or split) and the contour segments [(a, b, inside point)]."""
    n = mask.shape[0]
    polys, segs = [], []
    for j in range(n - 1):
        row0, row1 = mask[j], mask[j + 1]
        for i in range(n - 1):
            c = (bool(row0[i]), bool(row0[i + 1]), bool(row1[i + 1]), bool(row1[i]))
            k = sum(1 << b for b in range(4) if c[b])
            if k == 0:
                continue
            x0, z0 = i + 0.5, j + 0.5   # in cells
            corners = [(x0, z0), (x0 + 1, z0), (x0 + 1, z0 + 1), (x0, z0 + 1)]
            if k == 15:
                polys.append(corners)
                continue
            mids = [((corners[b][0] + corners[(b + 1) % 4][0]) / 2, (corners[b][1] + corners[(b + 1) % 4][1]) / 2)
                    for b in range(4)]
            if k in (5, 10) and not joined:
                for b in range(4):
                    if c[b]:
                        polys.append([corners[b], mids[b], mids[(b - 1) % 4]])
                        segs.append((mids[b], mids[(b - 1) % 4], corners[b]))
                continue
            pts, kinds = [], []
            for b in range(4):
                if c[b]:
                    pts.append(corners[b])
                    kinds.append("c")
                if c[b] != c[(b + 1) % 4]:
                    pts.append(mids[b])
                    kinds.append("m")
            polys.append(pts)
            inner = corners[c.index(True)]
            for q in range(len(pts)):
                if kinds[q] == "m" and kinds[(q + 1) % len(pts)] == "m":
                    segs.append((pts[q], pts[(q + 1) % len(pts)], inner))
    return polys, segs


def _merge_rows(polys):
    """Join runs of whole squares along x into long rectangles (fewer, larger polygons)."""
    full, rest = {}, []
    for p in polys:
        if len(p) == 4 and p[2][0] - p[0][0] == 1 and p[2][1] - p[0][1] == 1 and p[1][1] == p[0][1]:
            full.setdefault(p[0][1], []).append(p[0][0])
        else:
            rest.append(p)
    for z, xs in full.items():
        xs.sort()
        start = prev = xs[0]
        for x in xs[1:] + [None]:
            if x is not None and x == prev + 1:
                prev = x
                continue
            rest.append([(start, z), (prev + 1, z), (prev + 1, z + 1), (start, z + 1)])
            if x is not None:
                start = prev = x
    return rest


def build_model(a, furnished=True, name=None):
    """The level: the floor, the walls (faced, with a skirt and strip lights) and their tops, the
    platforms and ramps, and (furnished) the props and resource deposits (meta "nodes": their x, z).
    meta carries to_dict()'s map (without the grids) and "spots": start, resource, choke."""
    st = STYLES[a.style]
    c = a.cell
    m = Model(name or f"arena_{a.players}p_{a.style}_{a.seed}", {"atlas": "rts", "kind": "arena"})
    floor, walls, caps, high = Mesh(), Mesh(), Mesh(), Mesh()

    def w(p):
        return (p[0] * c, p[1] * c)

    polys, _ = _march(a.open, joined=True)
    for p in _merge_rows(polys):
        flat_poly([w(q) for q in p], 0.0, st["floor"], cell=4.0, mesh=floor)
    solid = ~a.open
    polys, _ = _march(solid, joined=False)
    for p in _merge_rows(polys):
        flat_poly([w(q) for q in p], WALL, st["cap"], cell=4.0, mesh=caps)
    _, segs = _march(a.open, joined=True)
    skirt = 0.6
    for k, (p, q, inner) in enumerate(segs):
        pa, pb, pi = w(p), w(q), w(inner)
        wall(pa, pb, 0.0, skirt, st["skirt"], cell=(4.0, skirt), outside=pi, mesh=walls)
        wall(pa, pb, skirt, WALL, st["wall"], cell=(4.0, WALL - skirt), outside=pi, mesh=walls)
        if st["light"] and k % 5 == 0 and abs((pb[0] - pa[0]) * (pb[1] - pa[1])) < 1e-6:
            mx, mz = (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2
            nx, nz = pi[0] - mx, pi[1] - mz
            nn = math.hypot(nx, nz) or 1.0
            off = 0.03
            sa = (pa[0] + nx / nn * off, pa[1] + nz / nn * off)
            sb = (pb[0] + nx / nn * off, pb[1] + nz / nn * off)
            wall(sa, sb, 3.2, 3.4, st["light"], outside=pi, mesh=walls)
    off = a.size / 2
    for s in a.platforms:
        pts = [(x + off, z + off) for x, z in s.outline()]
        flat_poly(pts, PLATFORM, st["top"], cell=4.0, mesh=high)
        for p, q in zip(pts, pts[1:] + pts[:1]):
            mx, mz = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            wall(p, q, 0.0, PLATFORM, st["cliff"], cell=(4.0, PLATFORM),
                 outside=(mx + (mx - s.cx - off), mz + (mz - s.cz - off)), mesh=high)
    for s in a.ramps:
        pts = [(x + off, z + off) for x, z in s.outline()]   # (+u,-v), (+u,+v), (-u,+v), (-u,-v)
        y = [PLATFORM, PLATFORM, 0.0, 0.0]
        quad = [(p[0], yy, p[1]) for p, yy in zip(pts, y)]
        high.poly(quad, st["ramp"], outward=(s.cx + off, -1.0, s.cz + off),
                  uvs=[(1.0, 0.0), (1.0, 1.0), (0.0, 1.0), (0.0, 0.0)])
        for a_, b_ in ((0, 3), (1, 2)):  # the sides: triangles down to the floor
            pa, pb = pts[a_], pts[b_]
            tri = [(pa[0], PLATFORM, pa[1]), (pa[0], 0.0, pa[1]), (pb[0], 0.0, pb[1])]
            high.poly(tri, st["cliff"], outward=(s.cx + off, PLATFORM / 2, s.cz + off))
    m.add("floor", floor)
    m.add("walls", walls)
    m.add("wall_tops", caps)
    m.add("platforms", high)
    if furnished:
        from . import registry
        from . import assembly as asm
        cache = {}
        for k, p in enumerate(a.props):
            key = (p["kind"], k % 3)
            if key not in cache:
                cache[key] = registry.build("rts/prop", p["kind"], key[1])
            x, z = p["pos"]
            asm.place(m, cache[key], (x, a.height_at(x, z), z), math.radians(p["yaw"]), f"prop_{k}")
        node, nodes = st["node"], []
        for k, s in enumerate(a.resources):
            x, z = s["pos"]
            for q in range(3):  # a few deposits round the site, its middle left for a refinery
                ang = q * 2 * math.pi / 3 + k
                px, pz = x + math.cos(ang) * 10.5, z + math.sin(ang) * 10.5
                if not a.walkable(px, pz):
                    continue
                key = (node, q)
                if key not in cache:
                    cache[key] = registry.build("rts/prop", node, q)
                asm.place(m, cache[key], (px, a.height_at(px, pz), pz), ang, f"resource_{k}_{q}")
                nodes.append([round(px, 3), round(pz, 3)])
        m.meta["nodes"] = nodes
    d = a.to_dict()
    for g in ("walk", "height"):
        d.pop(g)
    m.meta.update(arena=d, spots={
        "start": [[s["pos"][0], 0.0, s["pos"][1], math.atan2(s["toward"][0], s["toward"][1])] for s in a.starts],
        "resource": [[s["pos"][0], a.height_at(*s["pos"]), s["pos"][1], 0.0] for s in a.resources],
        "choke": [[(ch["a"][0] + ch["b"][0]) / 2, 0.0, (ch["a"][1] + ch["b"][1]) / 2, 0.0] for ch in a.chokes]})
    return m
