"""Shared procedural-noise and colour helpers (numpy).

All noise here is periodic, so anything built from it tiles seamlessly.
Used by the texture, effects, emblem, terrain and UI generators.
"""

import numpy as np

# --------------------------------------------------------------------------- noise


def rng_for(*key):
    """A numpy Generator seeded from any mix of values (strings, ints...)."""
    import hashlib
    h = hashlib.sha256("-".join(str(k) for k in key).encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "little"))


def value_noise(size, period, rng):
    """Tileable smooth value noise in [0, 1] (period = lattice cells across)."""
    period = max(1, int(period))
    grid = rng.random((period, period))
    coords = np.arange(size) * period / size
    i0 = np.floor(coords).astype(int)
    f = coords - i0
    f = f * f * (3.0 - 2.0 * f)
    i0 %= period
    i1 = (i0 + 1) % period
    y0, y1, fy = i0[:, None], i1[:, None], f[:, None]
    x0, x1, fx = i0[None, :], i1[None, :], f[None, :]
    top = grid[y0, x0] * (1 - fx) + grid[y0, x1] * fx
    bottom = grid[y1, x0] * (1 - fx) + grid[y1, x1] * fx
    return top * (1 - fy) + bottom * fy


def fbm(size, rng, period=4, octaves=5, gain=0.5, stretch=(1, 1)):
    """Fractal noise in [0, 1]. stretch=(sy, sx) multiplies the period per axis
    (e.g. (1, 8) gives streaks along x for brushed metal or wood grain)."""
    out = np.zeros((size, size))
    amp, total = 1.0, 0.0
    for o in range(octaves):
        p = period * (2 ** o)
        if stretch == (1, 1):
            n = value_noise(size, p, rng)
        else:
            n = value_noise_aniso(size, max(1, int(p * stretch[0])), max(1, int(p * stretch[1])), rng)
        out += n * amp
        total += amp
        amp *= gain
    return out / total


def value_noise_aniso(size, py, px, rng):
    grid = rng.random((py, px))

    def axis(period):
        c = np.arange(size) * period / size
        i0 = np.floor(c).astype(int)
        f = c - i0
        return i0 % period, (i0 + 1) % period, f * f * (3 - 2 * f)

    ya, yb, fy = axis(py)
    xa, xb, fx = axis(px)
    fy, fx = fy[:, None], fx[None, :]
    top = grid[ya[:, None], xa[None, :]] * (1 - fx) + grid[ya[:, None], xb[None, :]] * fx
    bot = grid[yb[:, None], xa[None, :]] * (1 - fx) + grid[yb[:, None], xb[None, :]] * fx
    return top * (1 - fy) + bot * fy


def worley(size, cells, rng, jitter=1.0):
    """Tileable cellular noise. Returns (F1, F2, cell_id) with distances in cell units."""
    pts = rng.random((cells, cells, 2)) * jitter + (1 - jitter) / 2
    ids = rng.permutation(cells * cells).reshape(cells, cells)
    c = (np.arange(size) + 0.5) * cells / size
    gy, gx = np.meshgrid(c, c, indexing="ij")
    cy, cx = np.floor(gy).astype(int), np.floor(gx).astype(int)
    f1 = np.full((size, size), 9.0)
    f2 = np.full((size, size), 9.0)
    cell = np.zeros((size, size), dtype=int)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            ny, nx = cy + dy, cx + dx
            wy, wx = ny % cells, nx % cells
            py = ny + pts[wy, wx, 0]
            px = nx + pts[wy, wx, 1]
            d = np.sqrt((gy - py) ** 2 + (gx - px) ** 2)
            closer = d < f1
            f2 = np.where(closer, f1, np.minimum(f2, d))
            cell = np.where(closer, ids[wy, wx], cell)
            f1 = np.where(closer, d, f1)
    return f1, f2, cell


def warp(field, dx, dy, amount):
    """Sample `field` at positions offset by (dx, dy) * amount pixels, wrapping."""
    size = field.shape[0]
    yy, xx = np.mgrid[0:size, 0:size]
    sy = ((yy + (dy - 0.5) * amount).astype(int)) % size
    sx = ((xx + (dx - 0.5) * amount).astype(int)) % size
    return field[sy, sx]


def stretch(f):
    """Rescale a field to span exactly [0, 1]."""
    lo, hi = f.min(), f.max()
    return (f - lo) / (hi - lo + 1e-12)


def blur(img, radius=1):
    """Wrap-around box blur (keeps tiling)."""
    out = img.astype(float)
    for axis in (0, 1):
        acc = np.zeros_like(out)
        for k in range(-radius, radius + 1):
            acc += np.roll(out, k, axis=axis)
        out = acc / (2 * radius + 1)
    return out


# --------------------------------------------------------------------------- colour helpers

def rgb(c):
    return np.asarray(c, dtype=float).reshape(1, 1, 3)


def mix(a, b, t):
    t = np.asarray(t, dtype=float)
    if t.ndim == 2:
        t = t[:, :, None]
    return a * (1 - t) + b * t


def shade(img, factor):
    f = np.asarray(factor, dtype=float)
    if f.ndim == 2:
        f = f[:, :, None]
    return img * f


def palette(t, stops):
    """Map t in [0, 1] through colour stops [(position, (r, g, b)), ...]."""
    t = np.clip(t, 0, 1)
    pos = np.array([p for p, _ in stops])
    cols = np.array([c for _, c in stops], dtype=float)
    out = np.empty(t.shape + (3,))
    for ch in range(3):
        out[..., ch] = np.interp(t, pos, cols[:, ch])
    return out


def finish(img):
    return np.clip(img, 0, 255).astype(np.uint8)


def speckle(size, rng, strength=10.0):
    return (rng.random((size, size)) - 0.5) * strength
