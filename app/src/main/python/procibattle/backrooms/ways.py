"""Corridors: for levels that are more way than room. The long ones run on from chunk to chunk along x; others cross
them.

    edge(level, e, rng, wide)               # an edge's openings: mostly in line with those of its row
    lay(p, rng, wide)                       # carves what joins them; p.data["ways"] says where: (x0, z0, x1, z1, axis)
"""
import math

from ..noise import rng_for
from .world import N, OPEN, WALL


def _line(level, e, wide):
    """Where the corridor of an edge's row (or column) mostly runs."""
    row = e.cz if e.axis == 0 else e.cx
    return int(rng_for("backrooms-row", level.name, e.seed, e.axis, row).integers(3, (N - wide - 3) // 2)) * 2


def edge(level, e, rng, wide, cross=0.62, stray=0.14):
    at = _line(level, e, wide)
    if rng.random() < stray:
        at = int(rng.integers(3, (N - wide - 3) // 2)) * 2
    e.data["at"] = at
    e.open[at:at + wide] = True
    if e.axis == 1 and rng.random() > cross:             # (no way across here; what lies either side has others)
        e.open[:] = False
        e.data["shut"] = True


def lay(p, rng, wide):
    w, e, n, s = (p.edges[k] for k in ((-1, 0), (1, 0), (0, -1), (0, 1)))
    p.fill(0, 0, N, N, WALL)
    ways = p.data["ways"] = []

    def carve(x0, z0, x1, z1, axis):
        p.fill(x0, z0, x1, z1, OPEN)
        ways.append((x0, z0, x1, z1, axis))

    a, b = w.data["at"], e.data["at"]
    m = int(rng.integers(3, (N - wide - 3) // 2)) * 2
    if a == b:
        carve(0, a, N, a + wide, 0)
    else:
        carve(0, a, m + wide, a + wide, 0)
        carve(m, b, N, b + wide, 0)
        carve(m, min(a, b), m + wide, max(a, b) + wide, 1)
    for edge_, north in ((n, True), (s, False)):
        if edge_.data.get("shut"):
            continue
        x = edge_.data["at"]
        z = a if x < m else b                            # the long corridor's row, there
        if north:
            carve(x, 0, x + wide, z + 1, 1)
        else:
            carve(x, z, x + wide, N, 1)
    return ways


def rooms(p, rng, deep=(4, 8), long=(5, 10), door=2, chance=0.8, most=3):
    """Rooms off the corridors, each behind a doorway: [(x0, z0, x1, z1, (door x0, z0, x1, z1), (dx, dz))]."""
    out = p.data["rooms"] = []
    tries = [w for w in p.data["ways"] if (w[2] - w[0] if w[4] == 0 else w[3] - w[1]) > 8]
    for _ in range(14):
        if not tries or len(out) >= most or rng.random() > chance:
            break
        x0, z0, x1, z1, axis = tries[int(rng.integers(len(tries)))]
        d, w = int(rng.integers(*deep)), int(rng.integers(*long))
        side = 1 if rng.random() < 0.5 else -1
        lo, hi = (x0, x1) if axis == 0 else (z0, z1)
        lo, hi = max(3, lo + 1), min(N - 3, hi - 1) - w
        if hi <= lo:
            continue
        at = int(rng.integers(lo, hi))
        k = int(rng.integers(at + 1, at + w - door))
        if axis == 0:
            box = (at, z1 + 1, at + w, z1 + 1 + d) if side > 0 else (at, z0 - 1 - d, at + w, z0 - 1)
            gap, to = ((k, z1, k + door, z1 + 1) if side > 0 else (k, z0 - 1, k + door, z0)), (0, side)
        else:
            box = (x1 + 1, at, x1 + 1 + d, at + w) if side > 0 else (x0 - 1 - d, at, x0 - 1, at + w)
            gap, to = ((x1, k, x1 + 1, k + door) if side > 0 else (x0 - 1, k, x0, k + door)), (side, 0)
        if box[0] < 2 or box[1] < 2 or box[2] > N - 2 or box[3] > N - 2:
            continue
        near = p.what[box[0] - 1:box[2] + 1, box[1] - 1:box[3] + 1]
        if (near != WALL).any():
            continue
        p.fill(*box, OPEN)
        p.fill(*gap, OPEN)
        p.top[gap[0]:gap[2], gap[1]:gap[3]] = 2.12
        out.append((*box, gap, to))
    return out


def doors(p, rng, chance=1.0):
    """Hangs doors in the doorways of the rooms. They're shut, and open by hand."""
    c = p.world.cell
    for *_, gap, (dx, dz) in p.data["rooms"]:
        if rng.random() < chance:
            cells = [(x, z) for x in range(gap[0], gap[2]) for z in range(gap[1], gap[3])]
            for x, z in cells:
                p.shut[x, z] = p.blind[x, z] = True
            p.spot("room_door", (gap[0] + gap[2]) / 2 * c, 0.0, (gap[1] + gap[3]) / 2 * c, math.atan2(-dx, -dz),
                   cells=cells)


def lamps(p, every, off=0):
    """Places along the middles of the corridors, every so many cells, in step from chunk to chunk: [(x, z in metres,
    axis)]."""
    c, out = p.world.cell, []
    for x0, z0, x1, z1, axis in p.data["ways"]:
        lo, hi = (x0, x1) if axis == 0 else (z0, z1)
        for k in range(lo + (off - lo) % every, hi, every):
            q = ((k + 0.5) * c, (z0 + z1) / 2 * c) if axis == 0 else ((x0 + x1) / 2 * c, (k + 0.5) * c)
            if all(abs(q[0] - o[0]) + abs(q[1] - o[1]) > every * c * 0.6 for o in out):
                out.append((*q, axis))
    return out
