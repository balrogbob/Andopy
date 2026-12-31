"""What the high-detail models are made of. Each material is a tiling picture, light grey for the model's own colour to
tint, with how rough, how metallic and how high it is:

    shade, relief = pictures(256)        # (materials, 256, 256, 4) of uint8 each
        shade: RGB, and height; relief: the normal's x and y, roughness, metal
    TILE[INDEX["paint"]]                 # how many metres a picture covers
"""
import numpy as np

# name: (metres a tile, roughness, metal)
MATERIALS = {
    "paint": (2.4, 0.42, 0.35), "metal": (1.6, 0.32, 1.0), "composite": (0.6, 0.72, 0.1), "plating": (3.2, 0.45, 0.6),
    "grille": (0.8, 0.5, 0.8), "glass": (4.0, 0.06, 0.0), "lit": (2.0, 0.6, 0.0), "windows": (24.0, 0.3, 0.2),
    "cloth": (0.16, 0.92, 0.0), "skin": (0.22, 0.55, 0.0), "rubber": (0.8, 0.85, 0.0), "concrete": (4.0, 0.9, 0.0),
    "rock": (6.0, 0.95, 0.0), "shell": (1.6, 0.35, 0.15), "crystal": (3.0, 0.12, 0.1), "plant": (1.0, 0.8, 0.0),
    "hair": (0.12, 0.8, 0.0), "foil": (1.0, 0.25, 1.0), "tread": (1.2, 0.55, 0.9), "hazard": (1.6, 0.6, 0.1),
    # what houses are of (new ones go at the end: their numbers are in what people have signed and sent)
    "brick": (0.96, 0.9, 0.0), "blocks": (2.4, 0.92, 0.0), "boards": (1.6, 0.62, 0.0), "tiles": (1.5, 0.75, 0.0),
    "shingles": (1.5, 0.9, 0.0)
}
NAMES = list(MATERIALS)
INDEX = {n: i for i, n in enumerate(NAMES)}
TILE = [MATERIALS[n][0] for n in NAMES]


class _Maker:

    def __init__(self, size, seed):
        self.n, self.rng = size, np.random.default_rng(seed)
        f = np.fft.fftfreq(size) * size
        self.fx, self.fy = np.meshgrid(f, f)
        self.y, self.x = np.mgrid[0:size, 0:size] / size

    def noise(self, low, high, slope=1.0, along=(1.0, 1.0)):
        """Tiling noise of so many waves a side, about -1 to 1."""
        r = np.hypot(self.fx * along[0], self.fy * along[1])
        low, high = min(low, self.n / 6), min(high, self.n / 2)
        keep = np.where((r >= low) & (r <= high), 1.0 / np.maximum(r, 1.0)**slope, 0.0)
        a = np.fft.ifft2(np.fft.fft2(self.rng.normal(size=(self.n, self.n))) * keep).real
        return a / (a.std() * 2.2 + 1e-12)

    def scratches(self, count, long=0.2):
        """Fine scratches, 0 to 1."""
        a, n = np.zeros((self.n, self.n)), self.n
        for _ in range(count):
            t = np.linspace(0, self.rng.uniform(0.2, 1.0) * long, int(n * long) + 2)
            x, y, w = self.rng.random(), self.rng.random(), self.rng.uniform(0, 6.28)
            i, j = ((y + np.sin(w) * t) * n).astype(int) % n, ((x + np.cos(w) * t) * n).astype(int) % n
            a[i, j] = np.maximum(a[i, j], self.rng.uniform(0.3, 1.0))
        return a

    def panels(self, count, line=0.006):
        """(heights, lines) of a square cut into plates that tile."""
        high, edge, todo = np.zeros((self.n, self.n)), np.zeros((self.n, self.n)), [(0.0, 1.0, 0.0, 1.0)]
        while len(todo) < count:
            todo.sort(key=lambda q: -(q[1] - q[0]) * (q[3] - q[2]))
            a, b, c, d = todo.pop(0)
            k = self.rng.choice((0.5, 0.33, 0.67, 0.25))
            if b - a > d - c:
                todo += [(a, a + (b - a) * k, c, d), (a + (b - a) * k, b, c, d)]
            else:
                todo += [(a, b, c, c + (d - c) * k), (a, b, c + (d - c) * k, d)]
        for a, b, c, d in todo:
            i = (self.x >= a) & (self.x < b) & (self.y >= c) & (self.y < d)
            high[i] = self.rng.random()
            far = np.minimum(np.minimum(self.x - a, b - self.x), np.minimum(self.y - c, d - self.y))
            edge[i] = np.clip(1.0 - far[i] / line, 0, 1)
        return high, edge


def _cells(m, count):
    """Distances to the nearest and next nearest of points strewn over a tile."""
    p = m.rng.random((count, 2))
    p = np.concatenate([p + (i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)])
    d = np.full((2, m.n, m.n), 9.0)
    for px, py in p:
        if -0.3 < px < 1.3 and -0.3 < py < 1.3:
            q = np.hypot(m.x - px, m.y - py)
            d[1] = np.minimum(np.maximum(q, d[0]), d[1])
            d[0] = np.minimum(q, d[0])
    return d * np.sqrt(count)


def _courses(m, rows, across, gap, uneven=0.0):
    """Things laid in rows, every other one half a length along: (which one, 0 to 1 at random; how far in from its
    edge, 0 at the joint to 1; 0 to 1 along and up it)."""
    row = np.minimum((m.y * rows).astype(int), rows - 1)
    along = m.x * across + (row % 2) * 0.5
    if uneven:
        along = along + (m.rng.random(rows) * uneven)[row]
    k = np.floor(along).astype(int) % across
    u, v = along % 1.0, m.y * rows % 1.0
    edge = np.minimum(np.minimum(u, 1 - u) / across, np.minimum(v, 1 - v) / rows)
    return m.rng.random((rows, across))[row, k], np.clip(edge / gap, 0, 1), u, v


def _make(name, m):
    """(shade 0 to 1 or RGB, height 0 to 1, roughness, metal, how strong the relief is)."""
    _, rough, metal = MATERIALS[name]
    one = np.ones((m.n, m.n))
    x, y = m.x, m.y
    if name == "paint":
        s, dirt = m.scratches(40, 0.12), np.clip(m.noise(2, 14), 0, 1)
        return 0.86 + 0.05 * m.noise(1, 6) - 0.07 * dirt + 0.1 * s, 0.5 + 0.04 * m.noise(20, 90, 0.2) - 0.2 * s, \
            rough + 0.18 * dirt + 0.05 * m.noise(8, 60, 0.3), metal + 0.5 * s, 0.5
    if name == "metal":
        g = m.noise(20, 128, 0.2, (0.06, 1.0))
        return 0.8 + 0.09 * g + 0.05 * m.noise(1, 8), 0.5 + 0.1 * g, rough + 0.1 * g + 0.1 * m.noise(1, 8), one, 0.4
    if name == "composite":
        w = np.sin(x * 2 * np.pi * 32) * np.sin(y * 2 * np.pi * 32)
        return 0.8 + 0.06 * w + 0.06 * m.noise(2, 20), 0.5 + 0.12 * w, rough + 0.1 * m.noise(2, 30), metal * one, 0.5
    if name == "plating":
        h, e = m.panels(46)
        h2, e2 = m.panels(9, 0.004)
        line = np.maximum(e, e2)
        return 0.68 + 0.26 * h - 0.34 * line + 0.05 * m.noise(4, 60, 0.6), 0.35 + 0.35 * h + 0.2 * h2 - 0.35 * line, \
            rough + 0.25 * (h2 - 0.5), metal * one, 2.2
    if name == "grille":
        s = np.abs(((y * 16) % 1.0) - 0.5) * 2
        gap = np.clip((s - 0.45) * 5, 0, 1)
        return 0.25 + 0.6 * gap, gap, one * rough, metal * one, 2.0
    if name == "glass":
        return 0.9 + 0.03 * m.noise(1, 5), one * 0.5, rough + 0.02 * m.noise(1, 9), metal * one, 0.0
    if name == "lit":
        return 0.95 + 0.03 * m.noise(1, 8), one * 0.5, one * rough, metal * one, 0.0
    if name == "windows":  # decks of small windows, some lit; the glow is in the shade's brightness
        r, c = (y * 8).astype(int), (x * 32).astype(int)
        on = m.rng.random((8, 32)) < np.repeat(m.rng.uniform(0.15, 0.85, (8, 1)), 32, 1)
        fy, fx = (y * 8) % 1.0, (x * 32) % 1.0
        pane = (np.abs(fy - 0.5) < 0.16) & (np.abs(fx - 0.5) < 0.3)
        warm = m.rng.uniform(0.5, 1.0, (8, 32))[r, c]
        shade = np.where(pane, np.where(on[r, c], warm, 0.06), 0.42 + 0.03 * m.noise(4, 60))
        return shade, np.where(pane, 0.3, 0.6), np.where(pane, 0.1, 0.5), np.where(pane, 0.0, 0.5), 1.2
    if name == "cloth":
        w = np.sin(x * 2 * np.pi * 64) * 0.5 + np.sin(y * 2 * np.pi * 64) * 0.5
        return 0.84 + 0.07 * w + 0.06 * m.noise(1, 12), 0.5 + 0.25 * w + 0.1 * m.noise(1, 8), one * rough, 0 * one, 0.7
    if name == "skin":
        p = m.noise(30, 110, 0.1)
        return 0.92 + 0.03 * p + 0.04 * m.noise(1, 7), 0.5 + 0.2 * p, rough + 0.06 * p, 0 * one, 0.5
    if name == "rubber":
        p = m.noise(20, 128, 0.0)
        return 0.85 + 0.05 * p, 0.5 + 0.12 * p, one * rough, 0 * one, 0.6
    if name == "concrete":
        p = m.noise(2, 128, 0.8)
        pit = np.clip(m.noise(30, 100, 0.2) - 0.75, 0, 1)
        return 0.82 + 0.09 * p - 0.4 * pit, 0.55 + 0.12 * p - 0.6 * pit, one * rough, 0 * one, 0.9
    if name == "rock":
        a, b = _cells(m, 40)
        crack = np.clip(1.0 - (b - a) * 5, 0, 1)
        p = m.noise(1, 128, 1.0)
        return 0.74 + 0.16 * p - 0.22 * crack, 0.55 + 0.28 * p - 0.25 * crack, one * rough, 0 * one, 2.2
    if name == "shell":
        a, b = _cells(m, 60)
        edge = np.clip((b - a) * 2.2, 0, 1)
        return 0.62 + 0.3 * edge + 0.05 * m.noise(3, 40), 0.2 + 0.6 * np.sqrt(edge), rough + 0.3 * (1 - edge), \
            metal * one, 1.8
    if name == "crystal":
        a, _ = _cells(m, 26)
        return 0.75 + 0.2 * np.clip(1 - a, 0, 1) + 0.06 * m.noise(2, 20), 0.5 + 0.2 * m.noise(1, 5), \
            rough + 0.08 * m.noise(2, 12), metal * one, 0.8
    if name == "plant":
        v = np.abs(((x * 8) % 1.0) - 0.5) * 2
        return 0.78 + 0.14 * m.noise(3, 60, 0.7) + 0.08 * v, 0.5 + 0.2 * v + 0.1 * m.noise(4, 40), one * rough, \
            0 * one, 0.8
    if name == "hair":
        g = m.noise(10, 128, 0.1, (1.0, 0.05))
        return 0.72 + 0.2 * g, 0.5 + 0.3 * g, one * rough, 0 * one, 1.2
    if name == "foil":
        a, b = _cells(m, 70)
        return 0.85 + 0.12 * m.noise(2, 20), 0.5 + 0.3 * a - 0.1 * b, rough + 0.1 * m.noise(3, 20), one, 2.2
    if name == "tread":
        d = np.where((((x * 8).astype(int) + (y * 8).astype(int)) % 2) == 0, (x * 8) % 1.0 + (y * 8) % 1.0 - 1.0,
                     (x * 8) % 1.0 - (y * 8) % 1.0)
        bump = np.clip(1.0 - np.abs(d) * 6, 0, 1) * (np.abs((x * 8) % 1 - 0.5) < 0.32)
        return 0.7 + 0.2 * bump + 0.05 * m.noise(2, 40), 0.4 + 0.5 * bump, rough - 0.15 * bump, metal * one, 1.6
    if name in ("brick", "blocks"):
        which, edge, _, _ = _courses(m, 12, 4, 0.008) if name == "brick" else _courses(m, 6, 3, 0.012, 0.6)
        p, face = m.noise(3, 110, 0.7), np.clip(edge * 1.6 - 0.6, 0, 1)
        shade = np.where(edge > 0.55, 0.62 + 0.30 * which + 0.09 * p, 0.90 + 0.05 * p)
        if name == "blocks":
            shade = np.where(edge > 0.55, 0.70 + 0.18 * which + 0.12 * p, 0.55 + 0.05 * p)
        rgb = np.repeat(shade[..., None], 3, 2)
        if name == "brick":                              # (the mortar's pale, whatever colour the bricks are)
            rgb = np.where((edge > 0.55)[..., None], rgb * (1.0, 0.94, 0.92), 1.0)
        return rgb, 0.25 + 0.5 * face + 0.10 * p * face, one * rough, 0 * one, 1.7
    if name == "boards":
        which, edge, u, _ = _courses(m, 10, 1, 0.004, 1.0)
        g = m.noise(6, 128, 0.3, (0.05, 1.0))
        nail = np.minimum(np.abs(u - 0.02), np.abs(u - 0.98)) < 0.0022
        return (0.66 + 0.26 * which + 0.13 * g) * (0.35 + 0.65 * edge) * (1 - 0.4 * nail), \
            0.2 + 0.5 * edge + 0.08 * g, rough + 0.1 * g, 0 * one, 1.0
    if name in ("tiles", "shingles"):
        rows, across = (6, 8) if name == "tiles" else (10, 9)
        which, _, u, v = _courses(m, rows, across, 0.004)
        side = np.clip(np.minimum(u, 1 - u) * 14, 0, 1)
        round_ = np.sqrt(np.clip(1 - (2 * u - 1) ** 2, 0, 1)) if name == "tiles" else side
        lip = np.clip(v * 9, 0, 1)                       # (each lies on the row below it: dark under its edge)
        p = m.noise(4, 90, 0.6)
        return (0.66 + 0.24 * which + 0.08 * p) * (0.45 + 0.55 * lip) * (0.6 + 0.4 * side), \
            (0.15 + 0.45 * round_ + 0.35 * (1 - v)) * lip, one * rough, 0 * one, 1.6
    s = ((x + y) * 4) % 1.0 < 0.5  # hazard
    wear = np.clip(m.noise(4, 60, 0.5) - 0.7, 0, 1)
    rgb = np.where(s[..., None], (0.93, 0.70, 0.10), (0.07, 0.07, 0.08)) * (1 - 0.5 * wear)[..., None]
    return rgb, one * 0.5, one * rough, metal * one, 0.2


_made = {}


def pictures(size=256, seed=0):
    """(shade, relief): see the module doc."""
    if (size, seed) not in _made:
        shade, relief = (np.zeros((len(NAMES), size, size, 4), np.uint8) for _ in "ab")
        for i, name in enumerate(NAMES):
            c, h, r, met, deep = _make(name, _Maker(size, seed * 100 + i))
            c = np.asarray(c)
            c = np.repeat(c[..., None], 3, 2) if c.ndim == 2 else c
            nx, ny = ((np.roll(h, 1, a) - np.roll(h, -1, a)) * deep * size / 256.0 * 1.5 for a in (1, 0))
            k = 1.0 / np.sqrt(1 + nx * nx + ny * ny)
            bump = np.dstack([nx * k * 0.5 + 0.5, ny * k * 0.5 + 0.5, r, met])
            for a, v in ((shade, np.dstack([c, h])), (relief, bump)):
                a[i] = np.clip(v * 255.0 + 0.5, 0, 255).astype(np.uint8)
        _made[size, seed] = shade, relief
    return _made[size, seed]
