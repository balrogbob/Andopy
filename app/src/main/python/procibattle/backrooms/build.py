"""From a chunk's plan to what a renderer draws.

    b = build(world, cx, cz)
    b["hard"]       # pos, nor, uv, col, mat, idx (shape.Shape.arrays): what's solid, in metres from the chunk's corner
    b["soft"]       # the same for what's blended over it: marks on walls, the glow about lamps
    b["over"]       # the water, or what else one wades in: its surface
    b["light"]      # (colour, way): (slices, 64, 64, 4) of uint8 each, [height, z, x]: how light it is in the air

The light is worked out beforehand, for the whole of the air and not for the walls: at each point its colour (the square
root of it over LIGHT; alpha: how much of that is from lamps that flicker) and which way it mostly comes from (alpha:
how open it is there). So whatever moves through the place is lit by the same lamps as the place itself.
"""
import math

import numpy as np

from .shape import FLICKER, Shape
from .world import N, OPEN, WALL

FINE = 2                                # points of light a cell
LIGHT = 4.0                             # the brightest there is


def _rects(key):
    """Covers equal cells of an array with rectangles: [(x0, z0, x1, z1, the value)]; 0 is left out."""
    key = np.array(key)
    out = []
    for x in range(key.shape[0]):
        for z in range(key.shape[1]):
            k = key[x, z]
            if not k:
                continue
            z1 = z + 1
            while z1 < key.shape[1] and key[x, z1] == k:
                z1 += 1
            x1 = x + 1
            while x1 < key.shape[0] and (key[x1, z:z1] == k).all():
                x1 += 1
            key[x:x1, z:z1] = 0
            out.append((x, z, x1, z1, k))
    return out


def _runs(p):
    """Stretches of wall, of step and of what hangs from the ceiling between a chunk's cells and their neighbours."""
    c = p.world.cell
    gx, gz = p.corner
    what, floor, top = (np.empty((N + 1, N + 1), a.dtype) for a in (p.what, p.floor, p.top))
    e, s = p.edges[1, 0], p.edges[0, 1]
    for big, own, from_e, from_s, corner in ((what, p.what, ~e.open, ~s.open, WALL),
                                             (floor, p.floor, e.floor, s.floor, 0),
                                             (top, p.top, e.top, s.top, 0)):
        big[:N, :N], big[N, :N], big[:N, N], big[N, N] = own, from_e, from_s, corner
    out = []
    for dx, dz, line, along in ((1, 0, N, N), (0, 1, N, N)):
        for a in range(line):
            for way in (1, -1):                          # 1: seen from the near cell, looking along +
                run = None
                for b in range(along + 1):
                    got = None
                    if b < along:
                        i, j = (a, b) if dx else (b, a)
                        k, m = i + dx, j + dz
                        if way < 0:
                            i, j, k, m = k, m, i, j
                        if what[i, j] == OPEN or what[i, j] == 2:
                            look = p.look[min(k, N - 1), min(m, N - 1)]
                            if what[k, m] != OPEN and what[i, j] == OPEN:
                                got = [("wall", floor[i, j], top[i, j], int(look), what[k, m] == 2)]
                            elif what[k, m] == OPEN and what[i, j] == OPEN:
                                got = []
                                if floor[k, m] > floor[i, j] + 1e-4:
                                    got.append(("riser", floor[i, j], floor[k, m], int(look), False))
                                if top[k, m] < top[i, j] - 1e-4:
                                    got.append(("drop", top[k, m], top[i, j], int(look), False))
                    if run is not None and got != run[0]:
                        for sort, y0, y1, look, ghost in run[0]:
                            nx, nz = -dx * way, -dz * way
                            lo, hi, at = run[1] * c, b * c, (a + 1) * c
                            ux, uz = nz, -nx             # to the right, for whoever looks at it
                            first = lo if ux + uz > 0 else hi
                            x, z = (at, first) if dx else (first, at)
                            out.append({"x": x, "z": z, "gx": x + gx % 96.0, "gz": z + gz % 96.0, "long": hi - lo,
                                        "y0": float(y0), "y1": float(y1), "nx": nx, "nz": nz, "sort": sort,
                                        "look": look,
                                        "ghost": bool(ghost),
                                        "on": (run[1] == 0, b == N) if ux + uz > 0 else (b == N, run[1] == 0)})
                        run = None
                    if run is None and got:
                        run = (got, b)
    return out


def _number(*arrays):
    """One whole number for every way the arrays' values go together, from 1."""
    flat = np.stack([np.asarray(a, float).ravel() for a in arrays], 1)
    _, inv = np.unique(np.round(flat, 4), axis=0, return_inverse=True)
    return inv.reshape(np.shape(arrays[0])) + 1


def structure(p, s):
    """Floors, ceilings and walls."""
    level, c = p.level, p.world.cell
    gx, gz = (q % 96.0 for q in p.corner)
    here = p.what != WALL
    for which, high, up in ((level.floors(p), p.floor, True), (level.ceilings(p), p.top, False)):
        marks, looks = which
        num = np.where(here & (marks > 0), _number(marks, high), 0)
        for x0, z0, x1, z1, _ in _rects(num):
            look, tint, *glow = looks[int(marks[x0, z0])]
            y, wide, deep = float(high[x0, z0]), (x1 - x0) * c, (z1 - z0) * c
            if up:
                s.quad((x0 * c, y, z1 * c), (wide, 0, 0), (0, 0, -deep), look, tint, *glow,
                       start=(gx + x0 * c, 96 - gz - z1 * c))
            else:
                s.quad((x0 * c, y, z0 * c), (wide, 0, 0), (0, 0, deep), look, tint, *glow,
                       start=(gx + x0 * c, gz + z0 * c))
    for run in _runs(p):
        level.wall(p, s, run)


def _blur(a, r):
    """A box blur, r points to either side, over the last two axes."""
    for ax in (-1, -2):
        pad = [(0, 0)] * a.ndim
        pad[ax] = (r + 1, r)
        s = np.cumsum(np.pad(a, pad, mode="edge"), axis=ax, dtype=np.float32)
        n = a.shape[ax]
        a = (np.take(s, np.arange(2 * r + 1, n + 2 * r + 1), ax) - np.take(s, np.arange(0, n), ax)) / (2 * r + 1)
    return a


def light(world, cx, cz):
    """See the module's doc."""
    level, c = world.level, world.cell
    v, m = c / FINE, N * FINE                            # metres a point, and points a chunk
    pad = m // 2                                         # (half of each neighbour)
    size = m + 2 * pad
    big = np.zeros((3 * N, 3 * N), bool)
    lamps = []
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            p = world.plan(cx + i, cz + j)
            if p is not None:
                big[(i + 1) * N:(i + 2) * N, (j + 1) * N:(j + 2) * N] = p.what == OPEN
                lamps += [(q[0] + i * N * c, q[1], q[2] + j * N * c, *q[3:]) for q in p.lamps]
    air = np.repeat(np.repeat(big, FINE, 0), FINE, 1)[m - pad:2 * m + pad, m - pad:2 * m + pad].T   # [z, x]
    open_ = air.astype(np.float32)
    k = level.slices
    ys = level.deep + (np.arange(k) + 0.5) / k * (level.tall - level.deep)
    total, way, wink = np.zeros((k, size, size, 3), np.float32), np.zeros((k, size, size, 3), np.float32), \
        np.zeros((k, size, size), np.float32)
    for x, y, z, r, g, b, reach, flick in lamps:
        px, pz = x / v + pad - 0.5, z / v + pad - 0.5
        w = reach / v
        x0, x1 = max(0, math.ceil(px - w)), min(size, math.floor(px + w) + 1)
        z0, z1 = max(0, math.ceil(pz - w)), min(size, math.floor(pz + w) + 1)
        if x0 >= x1 or z0 >= z1:
            continue
        gx, gz = np.arange(x0, x1, dtype=np.float32) - px, np.arange(z0, z1, dtype=np.float32) - pz
        n = max(4, int(w * 1.1))
        t = (np.arange(n, dtype=np.float32) + 0.5) / n
        ix = np.clip(np.rint(px + gx[None] * t[:, None]), 0, size - 1).astype(np.int32)
        iz = np.clip(np.rint(pz + gz[None] * t[:, None]), 0, size - 1).astype(np.int32)
        seen = air[iz[:, :, None], ix[:, None, :]].all(0)
        dx, dz = gx[None] * v, gz[:, None] * v
        flat = dx * dx + dz * dz
        for q, h in enumerate(ys):
            dy = y - h
            d2 = flat + dy * dy
            far = np.clip(1 - d2 / (reach * reach), 0, 1)
            d = np.sqrt(d2) + 1e-4
            e = seen * far * far / (d2 + 0.35)
            if dy > 0:                                   # it hangs from a ceiling, and shines down more than along it
                e = e * (0.30 + 0.70 * dy / d)
            part = np.s_[q, z0:z1, x0:x1]
            total[part] += e[..., None] * np.array((r, g, b), np.float32)
            wink[part] += e * flick * (r + g + b)
            e = e * (r + g + b) / 3
            way[part] += np.stack(np.broadcast_arrays(-dx * e / d, dy * e / d, -dz * e / d), -1)
    total *= world.tune["light"]
    whole = total.sum(-1)
    near = np.maximum(_blur(open_, 5), 0.05)             # what comes back off the walls and the floor
    bounce = np.stack([_blur(_blur(total[..., i] * open_, 5) / near, 4) for i in range(3)], -1)
    share = np.where(whole > 1e-5, wink / np.maximum(whole, 1e-5), 0)
    way = way * world.tune["light"] / np.maximum((whole + bounce.sum(-1) * 0.35) / 3, 1e-4)[..., None]
    total = total + bounce * 0.35 + np.array(level.ambient, np.float32)
    airy = _blur(open_, 2)
    # walls take after the air beside them, so that none leaks through
    for a, axes in ((total, 3), (way, 3)):
        w = np.maximum(_blur(open_, 1), 1e-3)
        for i in range(axes):
            spread = _blur(a[..., i] * open_, 1) / w
            a[..., i] = np.where(air, a[..., i], spread)
    cut = np.s_[:, pad:pad + m, pad:pad + m]
    colour = np.empty((k, m, m, 4), np.uint8)
    colour[..., :3] = np.clip(np.sqrt(np.clip(total[cut] / LIGHT, 0, 1)) * 255 + 0.5, 0, 255)
    colour[..., 3] = np.clip(share[cut] * 255, 0, 255)
    to = np.empty((k, m, m, 4), np.uint8)
    to[..., :3] = np.clip(way[cut] * 127.5 + 127.5, 0, 255)
    to[..., 3] = np.clip(airy[None, pad:pad + m, pad:pad + m] * 255, 0, 255)
    return colour, to


def build(world, cx, cz, lit=True):
    """See the module's doc."""
    p = world.plan(cx, cz)
    hard, soft = Shape(world.level.index), Shape(world.level.index)
    structure(p, hard)
    world.level.dress(p, hard, soft)
    for look, at, u, v, flip, tint, glow in p.marks:
        soft.quad(at, u, v, look, tint, glow, fit=True, flip=flip)
    over, lies = Shape({"plain": 0}), world.level.surface(p)
    if lies is not None:
        c = world.cell
        for x0, z0, x1, z1, _ in _rects(np.asarray(lies[0]).astype(int)):
            over.quad((x0 * c, lies[1], z1 * c), ((x1 - x0) * c, 0, 0), (0, 0, (z0 - z1) * c), "plain",
                      *lies[2:])
    return {"hard": hard.arrays(), "soft": soft.arrays(), "over": over.arrays(),
            "light": light(world, cx, cz) if lit else None}


def start(world, near=(0, 0)):
    """Where somebody can begin: (x, z, which way to look), with room before them, and some light."""
    p = world.plan(*near)
    x0, z0 = p.corner
    spots, balls = [], p.level.balls
    dry = lambda i, j: balls is not None and bool(p.floor[i, j] > balls)     # (out of the balls, if there's a way to)
    over = [(q[0], q[2]) for s in p.data.get("slides", ()) for q in s[0] if q[1] < 4.0]      # (what's low overhead)
    for i in range(3, N - 3):
        for j in range(3, N - 3):
            if not (p.what[i - 1:i + 2, j - 1:j + 2] == OPEN).all() or p.low[i - 1:i + 2, j - 1:j + 2].any() or \
                    (i, j) in p.data.get("kept", ()) or not (abs(p.floor[i, j] - p.level.ground) <= 0.3 or dry(i, j)):
                continue
            mx, mz = p.middle(i, j)
            for dx, dz in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                k = 0
                while k < 24 and not world.solid(x0 + mx + dx * k * world.cell, z0 + mz + dz * k * world.cell):
                    k += 1
                room = (p.what[max(0, i - 3):i + 4, max(0, j - 3):j + 4] == OPEN).mean()
                spots.append((k + 14 * room - 0.25 * (abs(i - N / 2) + abs(j - N / 2)) + 40 * dry(i, j)
                              - 12 * any(math.hypot(mx - a, mz - b) < 1.3 for a, b in over),
                              x0 + mx, z0 + mz, dx, dz))
    if not spots:
        i, j = min(zip(*np.nonzero((p.what == OPEN) & ~p.low)), key=lambda c: abs(c[0] - N / 2) + abs(c[1] - N / 2))
        mx, mz = p.middle(int(i), int(j))
        return x0 + mx, z0 + mz, 0.0
    lit = lambda q: 16 * world.bright(q[1], q[2]) + 10 * world.bright(q[1] + 2.4 * q[3], q[2] + 2.4 * q[4])
    spots = sorted(spots, key=lambda q: -round(q[0], 6))[:90]
    _, x, z, dx, dz = max(spots, key=lambda q: round(q[0] + lit(q), 6))
    return x, z, math.atan2(-dx, -dz)


__all__ = ["FLICKER", "LIGHT", "build", "light", "start", "structure"]
