"""Battlefields for the 2D real-time strategy rules (procibattle.warfront): a square of cells with cliffs, ramps, water
and rocks, the same for every side, with a place to start and places to expand to. Standard library only.

    from procibattle import warfield
    f = warfield.generate(seed=4, players=2, size=72, theme="rust")
    f.starts                    # [(x, y)]: where each side's base goes
    f.sites                     # places for a base, starts first: dict(x, y, start, rich)
    f.nodes                     # what's in the ground: dict(kind "ore" or "vent", x, y, w, h, amount)
    f.h[y][x], f.wall[y][x]     # how high a cell is (0 to 2; between, on a ramp), and what bars it: "" if nothing does
    f = warfield.parse(rows, ...)          # one laid out by hand (text() gives the rows of any field)
    warfield.Brush(warfield.blank(72), mirror=2)        # draws one

Every cell can be walked on or can't: the foot of a cliff is a cell of its own that can't, so nobody need ask about
steps between cells. What flies minds none of it. Two sides are a half turn apart, and four a quarter turn.
"""

import math
import random

THEMES = {                      # what the ground is like, for whoever draws it, and how much of it is water and rock
    "rust": dict(title="Rust flats", water=0.0, rock=0.045, pool="tar"),
    "glacier": dict(title="Glacier", water=0.07, rock=0.03, pool="ice"),
    "verdant": dict(title="Overgrown", water=0.09, rock=0.055, pool="water"),
    "ash": dict(title="Ashlands", water=0.08, rock=0.035, pool="lava"),
    "deck": dict(title="Station deck", water=0.05, rock=0.03, pool="void"),
}
SIZES = {2: (56, 72, 88), 4: (80, 96, 112)}
ORE, RICH, VENT = 1500, 1000, 2500
LETTERS = {"": ".", "cliff": "/", "pool": "~", "rock": "o", "edge": "#"}


class Field:
    """A battlefield: n cells a side."""

    def __init__(self, n, theme="rust", seed=0, players=2, name=""):
        self.n, self.theme, self.seed, self.players, self.name = n, theme, seed, players, name
        self.h = [[1.0] * n for _ in range(n)]
        self.wall = [[""] * n for _ in range(n)]
        self.starts, self.sites, self.nodes = [], [], []

    def inside(self, x, y):
        return 0 <= x < self.n and 0 <= y < self.n

    def level(self, x, y):
        """The level (0 to 2) a cell counts as: the top of a ramp is the upper one."""
        return int(self.h[y][x] + 0.5)

    def cliffs(self):
        """Marks the foot of every drop. Ramps are left open."""
        n, h = self.n, self.h
        for y in range(n):
            for x in range(n):
                if self.wall[y][x] == "cliff":
                    self.wall[y][x] = ""
        for y in range(n):
            for x in range(n):
                v = h[y][x]
                if v != int(v) or self.wall[y][x] in ("pool", "edge"):
                    continue
                if any(h[b][a] - v > 0.5 for b in range(max(0, y - 1), min(n, y + 2))
                       for a in range(max(0, x - 1), min(n, x + 2))):
                    self.wall[y][x] = "cliff"

    def reach(self, at):
        """The cells that can be walked to from a cell (nodes in the way or not)."""
        n, wall = self.n, self.wall
        full = {(nx + i, ny + j) for k in self.nodes for nx, ny in [(k["x"], k["y"])]
                for i in range(k["w"]) for j in range(k["h"])}
        seen, todo = {at}, [at]
        while todo:
            x, y = todo.pop()
            for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= c[0] < n and 0 <= c[1] < n and c not in seen and not wall[c[1]][c[0]] and c not in full:
                    seen.add(c)
                    todo.append(c)
        return seen

    def problems(self):
        """What would keep it from being a fair fight: a list of strings, empty if nothing."""
        out = []
        if len(self.starts) < 2:
            return ["it needs two places to start"]
        for i, (x, y) in enumerate(self.starts):
            if any(not self.inside(x + a, y + b) or self.wall[y + b][x + a] for a in range(-2, 3)
                   for b in range(-2, 3)):
                out.append(f"start {i + 1} has no room for a base")
            if not any(k["kind"] == "ore" and max(abs(k["x"] - x), abs(k["y"] - y)) < 11 for k in self.nodes):
                out.append(f"start {i + 1} has no ore by it")
        if out:
            return out
        ground = self.reach(self.starts[0])
        out += [f"start {i + 1} can't be reached" for i, s in enumerate(self.starts) if s not in ground]
        out += [f"the site at {s['x']}, {s['y']} can't be reached" for s in self.sites
                if (s["x"], s["y"]) not in ground]
        full = {(k["x"] + i, k["y"] + j) for k in self.nodes for i in range(k["w"]) for j in range(k["h"])}
        out += [f"there's no room for a base at {s['x']}, {s['y']}" for s in self.sites
                if any((s["x"] + a, s["y"] + b) in full for a in range(-3, 4) for b in range(-3, 4))]
        for k in self.nodes:
            if not any((x, y) in ground for x in range(k["x"] - 1, k["x"] + k["w"] + 1)
                       for y in range(k["y"] - 1, k["y"] + k["h"] + 1)):
                out.append(f"the {k['kind']} at {k['x']}, {k['y']} can't be reached")
        return out

    # -- as text, for games' files

    def text(self):
        """The ground as rows of two letters a cell: its height (0 to 2, or a to h up a ramp) and what bars it."""
        ramp = "abcdefgh"
        return ["".join((str(int(v)) if v == int(v) else ramp[min(7, int(v * 4))]) + LETTERS[w]
                        for v, w in zip(self.h[y], self.wall[y])) for y in range(self.n)]

    def to_dict(self):
        return dict(n=self.n, theme=self.theme, seed=self.seed, players=self.players, name=self.name, rows=self.text(),
                    starts=[list(s) for s in self.starts], sites=[dict(s) for s in self.sites],
                    nodes=[dict(k) for k in self.nodes])


def parse(d):
    """A Field from to_dict()'s dict."""
    f = Field(int(d["n"]), d.get("theme", "rust"), d.get("seed", 0), d.get("players", 2), d.get("name", ""))
    names = {v: k for k, v in LETTERS.items()}
    if len(d["rows"]) != f.n or any(len(r) != 2 * f.n for r in d["rows"]):
        raise ValueError(f"a field of {f.n} needs {f.n} rows of {2 * f.n} letters")
    for y, row in enumerate(d["rows"]):
        for x in range(f.n):
            a, b = row[2 * x], row[2 * x + 1]
            if a not in "012abcdefgh" or b not in names:
                raise ValueError(f"row {y + 1}: {a + b!r} isn't a cell")
            f.h[y][x] = float(a) if a.isdigit() else "abcdefgh".index(a) / 4 + 0.125
            f.wall[y][x] = names[b]
    f.starts = [tuple(s) for s in d["starts"]]
    f.sites = [dict(s) for s in d["sites"]]
    f.nodes = [dict(k) for k in d["nodes"]]
    return f


# ---------------------------------------------------------------------------------------------------- making them


class _Noise:
    """Smooth noise, about 0 to 1."""

    def __init__(self, rng, n, period):
        self.p, m = period, int(n / period) + 3
        self.g = [[rng.random() for _ in range(m)] for _ in range(m)]

    def at(self, x, y):
        x, y = x / self.p, y / self.p
        i, j = int(x), int(y)
        u, v = x - i, y - j
        u, v, g = u * u * (3 - 2 * u), v * v * (3 - 2 * v), self.g
        return (g[j][i] * (1 - u) + g[j][i + 1] * u) * (1 - v) + (g[j + 1][i] * (1 - u) + g[j + 1][i + 1] * u) * v


def _turned(n, players, x, y):
    """A cell and what stands for it on the other sides."""
    m = n - 1
    if players == 1:
        return [(x, y)]
    if players <= 2:
        return [(x, y), (m - x, m - y)]
    return [(x, y), (m - y, x), (m - x, m - y), (y, m - x)]


def _disc(f, cx, cy, r, level):
    for y in range(max(1, int(cy - r)), min(f.n - 1, int(cy + r) + 2)):
        for x in range(max(1, int(cx - r)), min(f.n - 1, int(cx + r) + 2)):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                for a, b in _turned(f.n, f.players, x, y):
                    f.h[b][a], f.wall[b][a] = float(level), ""


def _road(f, points, wide):
    """A way that can be walked between points: level, or up and down by ramps, whatever was there."""
    line = []
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        k = max(1, int(math.sqrt((bx - ax) ** 2 + (by - ay) ** 2) * 2))
        line += [(ax + (bx - ax) * i / k, ay + (by - ay) * i / k) for i in range(k)]
    line.append(points[-1])
    raw = [float(f.level(min(f.n - 1, int(x + 0.5)), min(f.n - 1, int(y + 0.5)))) for x, y in line]
    for i in range(1, len(raw) - 1):                    # (no bump shorter than a ramp or two)
        if raw[i] != raw[i - 1] and raw[i] not in raw[i + 1:i + 14][-1:]:
            raw[i] = raw[i - 1]
    up, slope = list(raw), 1 / 8.0                      # two steps of the line to a cell: a level in four cells
    for i in range(1, len(up)):
        up[i] = min(up[i - 1] + slope, max(up[i - 1] - slope, up[i]))
    cells = {}
    for (px, py), v in zip(line, up):
        for y in range(int(py - wide) - 1, int(py + wide) + 2):
            for x in range(int(px - wide) - 1, int(px + wide) + 2):
                d = (x - px) ** 2 + (y - py) ** 2
                if d <= wide * wide and 1 < x < f.n - 2 and 1 < y < f.n - 2 and d < cells.get((x, y), (1e9,))[0]:
                    cells[(x, y)] = (d, v)
    for (x, y), (_, v) in cells.items():
        v = round(v * 4 - 0.5) / 4 + 0.125 if abs(v - round(v)) > 0.07 else float(round(v))
        for a, b in _turned(f.n, f.players, x, y):
            f.h[b][a], f.wall[b][a] = v, ""


def _lode(f, x, y, away, ore, vents, rich, keep):
    """Ore in an arc behind a base, and vents at its ends."""
    ang = math.atan2(away[1], away[0])
    spots = [(ang + (i - (ore - 1) / 2) * 0.31, 6.6 + (i % 2) * 0.9, "ore") for i in range(ore)]
    spots += [(ang + s * (ore / 2 * 0.31 + 0.42), 7.0, "vent") for s in (1, -1)[:vents]]
    full = set()
    for a, r, kind in spots:
        w, h = (2, 1) if kind == "ore" else (3, 3)
        r = max(r, (6.4 if kind == "ore" else 6.8) / max(abs(math.cos(a)), abs(math.sin(a))))   # (clear of the base)
        cx, cy = int(x + math.cos(a) * r - (w - 1) / 2 + 0.5), int(y + math.sin(a) * r - (h - 1) / 2 + 0.5)
        cells = {(cx + i, cy + j) for i in range(w) for j in range(h)}
        if cells & full or any(not 2 <= c < f.n - 2 for cell in cells for c in cell):
            continue
        full |= cells
        m = f.n - 1
        turns = [(cx, cy, w, h), (m - cx - w + 1, m - cy - h + 1, w, h)] if f.players <= 2 else [
            (cx, cy, w, h), (m - cy - h + 1, cx, h, w), (m - cx - w + 1, m - cy - h + 1, w, h), (cy, m - cx - w + 1,
                    h, w)]
        for tx, ty, tw, th in turns:
            f.nodes.append(dict(kind=kind, x=tx, y=ty, w=tw, h=th, rich=rich and kind == "ore",
                                amount=VENT if kind == "vent" else RICH if rich else ORE))
    for a, b in full:
        for t in _turned(f.n, f.players, a, b):
            keep.add(t)


def _attempt(rng, players, n, theme, seed):
    f = Field(n, theme, seed, players)
    look, mid = THEMES[theme], (n - 1) / 2
    big, fine = _Noise(rng, n, n / 5.0), _Noise(rng, n, 5.0)
    for y in range(n):
        for x in range(n):                              # (the first of the turned cells speaks for them all)
            turns = _turned(n, players, x, y)
            v = big.at(*min(turns)) * 0.75 + fine.at(*min(turns)) * 0.25
            f.h[y][x] = 0.0 if v < 0.36 else 2.0 if v > 0.66 else 1.0
            if f.h[y][x] == 0.0 and v < 0.20 + look["water"]:
                f.wall[y][x] = "pool"
    # a home on high ground in a corner, another below it, and a third place further off
    sx, sy = int(n * 0.17) + rng.randint(0, 1), int(n * 0.17) + rng.randint(0, 1)
    side = rng.choice((0, 1))
    reach = 17 if n < 64 else 19
    nx, ny = (sx + reach, sy + rng.randint(-1, 3)) if side else (sx + rng.randint(-1, 3), sy + reach)
    if players <= 2:                                    # (across the map's empty corners)
        tx, ty = (int(n * 0.80), int(n * 0.2)) if side else (int(n * 0.2), int(n * 0.80))
        if rng.random() < 0.5:
            tx, ty = n - 1 - ty, n - 1 - tx
    else:
        tx, ty = int(mid), int(n * 0.30)
    _disc(f, sx, sy, 10.5, 2)
    _disc(f, nx, ny, 8.5, 1)
    third = players <= 2 or n >= 90                     # (four on a small field have two places each)
    if third:
        _disc(f, tx, ty, 8.0, rng.choice((0, 1)))
    rich = n >= 72
    _disc(f, mid, mid, 6.5 if rich else 5.0, rng.choice((0, 1, 1)))
    inward = (mid + (nx - mid) * 0.4, mid + (ny - mid) * 0.4)
    _road(f, [(sx, sy), (nx, ny)], 2.3)
    _road(f, [(nx, ny), inward, (mid, mid)], 3.2)
    if third:
        _road(f, [(tx, ty), (mid + (tx - mid) * 0.35, mid + (ty - mid) * 0.35)], 2.8)
        _road(f, [(mid + (tx - mid) * 0.45, mid + (ty - mid) * 0.45), inward], 2.8)
    keep = set()
    f.starts = _turned(n, players, sx, sy)
    f.sites = [dict(x=a, y=b, start=True, rich=False) for a, b in f.starts]
    _lode(f, sx, sy, (sx - mid, sy - mid), 8, 1, False, keep)
    out = (nx - mid, ny - mid)
    edge = (1.0, 0.0) if min(nx, n - nx) < min(ny, n - ny) else (0.0, 1.0)
    out = (math.copysign(edge[0], out[0]), math.copysign(edge[1], out[1]))
    _lode(f, nx, ny, out, 7, 1, False, keep)
    f.sites += [dict(x=a, y=b, start=False, rich=False) for a, b in _turned(n, players, nx, ny)]
    if third:
        _lode(f, tx, ty, (tx - mid, ty - mid), 6, 1, False, keep)
        f.sites += [dict(x=a, y=b, start=False, rich=False) for a, b in dict.fromkeys(_turned(n, players, tx, ty))]
    f.sites = [s for i, s in enumerate(f.sites) if all((s["x"], s["y"]) != (o["x"], o["y"]) for o in f.sites[:i])]
    seen, nodes = set(), []                             # (a place that's its own image has its ore once)
    for k in f.nodes:
        cells = {(k["x"] + i, k["y"] + j) for i in range(k["w"]) for j in range(k["h"])}
        if not cells & seen:
            seen |= cells
            nodes.append(k)
    f.nodes = nodes
    for y in range(n):                                  # the edge of the world
        for x in range(n):
            if min(x, y, n - 1 - x, n - 1 - y) < 1:
                f.wall[y][x], f.h[y][x] = "edge", f.h[min(max(y, 1), n - 2)][min(max(x, 1), n - 2)]
    for a, b in keep:
        f.wall[b][a] = ""
    f.cliffs()
    # rocks, where nobody needs to go
    homes = [(s["x"], s["y"]) for s in f.sites]
    for _ in range(int(n * n * look["rock"] / players)):
        x, y = rng.randint(2, n - 3), rng.randint(2, n - 3)
        blob = [(x, y)] + [(x + rng.randint(-1, 1), y + rng.randint(-1, 1)) for _ in range(rng.randint(0, 3))]
        for c in blob:
            for a, b in _turned(n, players, *c):
                v = f.h[b][a]
                if v == int(v) and not f.wall[b][a] and (a, b) not in keep and all(
                        (a - p) ** 2 + (b - q) ** 2 > 110 for p, q in homes):
                    f.wall[b][a] = "rock"
    return f


def _short(f):
    """How far it is between the first two starts on foot, in cells (nothing if it can't be walked)."""
    at, dist, todo = f.starts[0], {f.starts[0]: 0}, [f.starts[0]]
    ground = f.reach(at)
    for c in todo:
        for d in ((c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1)):
            if d in ground and d not in dist:
                dist[d] = dist[c] + 1
                todo.append(d)
    return dist.get(f.starts[1 if f.players < 3 else 2])


def generate(seed=0, players=2, size=None, theme=None):
    """A field for 2 to 4 sides (three share one made for four), checked to be playable."""
    if not 2 <= players <= 4:
        raise ValueError("a field is for 2 to 4 sides")
    if theme is not None and theme not in THEMES:
        raise ValueError(f"unknown theme {theme!r}: use one of {sorted(THEMES)}")
    rng = random.Random(f"warfield {seed} {players}")
    theme = theme or rng.choice(sorted(THEMES))
    turns = 2 if players == 2 else 4
    n = size or SIZES[turns][1]
    if not 56 <= n <= 144 or n % 2:
        raise ValueError("a field is an even 56 to 144 cells a side")
    for k in range(60):
        f = _attempt(random.Random(f"warfield {seed} {players} {n} {k}"), turns, n, theme, seed)
        if not f.problems() and _short(f) is not None:
            f.name = _name(rng)
            return f
    raise RuntimeError(f"no field came of seed {seed}")


def _name(rng):
    first = "Cinder Hollow Pale Ember Brass Salt Quiet Broken Long Copper Glass Widow's Ninth Far"
    last = "Terrace Causeway Basin Shelf Crossing Reach Steps Divide Anvil Garden Verge Gantry"
    return rng.choice(first.split()) + " " + rng.choice(last.split())


# ---------------------------------------------------------------------------------------------------- drawing them


def blank(n=72, theme="rust", level=1):
    """An empty field, level all over, to draw on with a Brush."""
    if not 32 <= n <= 144:
        raise ValueError("a field is 32 to 144 cells a side")
    f = Field(n, theme)
    f.h = [[float(level)] * n for _ in range(n)]
    for i in range(n):
        for a, b in ((i, 0), (i, n - 1), (0, i), (n - 1, i)):
            f.wall[b][a] = "edge"
    return f


class Brush:
    """Draws on a field, for an editor: everything's done once (mirror 1), a half turn round as well (2) or on all four
    sides (4), so that a field stays as fair as it was. Cliffs are put right after each stroke.

        b = Brush(blank(72, "ash"), mirror=2)
        b.ground(12, 12, 9, 2)                  # high ground
        b.road([(12, 12), (36, 36)], 2.5)       # a way down from it, with ramps where they're needed
        b.base(12, 12)                          # somewhere to start, with ore and gas behind it
        b.bar(30, 20, 3, "pool")
    """

    def __init__(self, field, mirror=1):
        if mirror not in (1, 2, 4):
            raise ValueError("mirror is 1, 2 or 4")
        self.f, self.mirror = field, mirror

    def _as(self, fn):
        f = self.f
        was, f.players = f.players, self.mirror
        try:
            fn(f)
        finally:
            f.players = was
        f.cliffs()
        f.players = 2 if len(f.starts) <= 2 else 4

    def _cells(self, x, y, r):
        n = self.f.n
        for b in range(max(1, int(y - r)), min(n - 1, int(y + r) + 2)):
            for a in range(max(1, int(x - r)), min(n - 1, int(x + r) + 2)):
                if (a - x) ** 2 + (b - y) ** 2 <= r * r + 0.01:
                    yield from _turned(n, self.mirror, a, b)

    def ground(self, x, y, r, level):
        """Level ground, 0 to 2, with nothing on it."""
        def fn(f):
            for a, b in self._cells(x, y, r):
                f.h[b][a], f.wall[b][a] = float(level), ""
        self._as(fn)

    def road(self, points, wide=2.4):
        """A way through whatever's there, up and down by ramps."""
        self._as(lambda f: _road(f, [(float(x), float(y)) for x, y in points], wide))

    def bar(self, x, y, r, what):
        """Pools or rocks, or "" to clear them away."""
        if what not in ("pool", "rock", ""):
            raise ValueError(f"{what!r} can't be drawn: pool, rock, or nothing")

        def fn(f):
            full = {(k["x"] + i, k["y"] + j) for k in f.nodes for i in range(k["w"]) for j in range(k["h"])}
            for a, b in self._cells(x, y, r):
                if (a, b) not in full:
                    f.wall[b][a] = what
                    if what == "pool":
                        f.h[b][a] = float(int(f.h[b][a]))
        self._as(fn)

    def deposit(self, x, y, kind="ore", rich=False):
        """Ore, or a vent of gas, if there's room for it: whether there was."""
        n, m = self.f.n, self.f.n - 1
        w, h = (2, 1) if kind == "ore" else (3, 3)
        x, y = int(x), int(y)
        turns = [(x, y, w, h)]
        if self.mirror > 1:
            turns.append((m - x - w + 1, m - y - h + 1, w, h))
        if self.mirror > 2:
            turns += [(m - y - h + 1, x, h, w), (y, m - x - w + 1, h, w)]
        full = {(k["x"] + i, k["y"] + j) for k in self.f.nodes for i in range(k["w"]) for j in range(k["h"])}
        for a, b, c, d in turns:
            cells = {(a + i, b + j) for i in range(c) for j in range(d)}
            if cells & full or any(not 2 <= v < n - 2 for cell in cells for v in cell) or \
                    len({self.f.h[q][p] for p, q in cells}) > 1 or any(self.f.wall[q][p] for p, q in cells):
                return False
            full |= cells
        for a, b, c, d in turns:
            self.f.nodes.append(dict(kind=kind, x=a, y=b, w=c, h=d, rich=bool(rich and kind == "ore"),
                                     amount=VENT if kind == "vent" else RICH if rich else ORE))
        return True

    def base(self, x, y, start=True, ore=8, vents=1, rich=False):
        """A place for a base (start: where a side begins), cleared and levelled, with ore and gas behind it."""
        x, y, n = int(x), int(y), self.f.n
        places = list(dict.fromkeys(_turned(n, self.mirror, x, y)))
        near = [s for s in self.f.sites for p in places if (s["x"] - p[0]) ** 2 + (s["y"] - p[1]) ** 2 < 18 ** 2]
        if near or not 9 <= x < n - 9 or not 9 <= y < n - 9 or start and len(self.f.starts) + len(places) > 4:
            return False
        if any((a - c) ** 2 + (b - d) ** 2 < 18 ** 2 for i, (a, b) in enumerate(places) for c, d in places[:i]):
            return False

        def fn(f):
            _disc(f, x, y, 10.0, f.level(x, y))
            f.nodes = [k for k in f.nodes if all((k["x"] - a) ** 2 + (k["y"] - b) ** 2 > 11 ** 2 for a, b in places)]
            keep, mid = set(), (n - 1) / 2
            _lode(f, x, y, (x - mid or 0.1, y - mid), ore, vents, rich, keep)
            for a, b in keep:
                f.wall[b][a] = ""
            if start:
                f.starts += places
            f.sites += [dict(x=a, y=b, start=bool(start), rich=bool(rich)) for a, b in places]
        self._as(fn)
        return True

    def lift(self, x, y, r=0.7):
        """Takes away the ore, vents and bases at a place (not the ground): whether there were any."""
        f = self.f
        cells = set(self._cells(x, y, r)) | set(_turned(f.n, self.mirror, int(x), int(y)))

        def on(k):
            return any((k["x"] + i, k["y"] + j) in cells for i in range(k["w"]) for j in range(k["h"]))
        nodes = [k for k in f.nodes if not on(k)]
        sites = [s for s in f.sites if all((s["x"] - a) ** 2 + (s["y"] - b) ** 2 > 6 for a, b in cells)]
        starts = [s for s in f.starts if all((s[0] - a) ** 2 + (s[1] - b) ** 2 > 6 for a, b in cells)]
        gone = len(nodes) < len(f.nodes) or len(sites) < len(f.sites) or len(starts) < len(f.starts)
        f.nodes, f.sites, f.starts = nodes, sites, starts
        return gone


__all__ = ["Field", "Brush", "THEMES", "SIZES", "generate", "blank", "parse"]
