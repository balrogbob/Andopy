"""Walkable-area grids for any model: where a walker of a given height and
width can stand, how the places join up, and paths between them. Needs numpy.

    grid = nav.from_model(registry.build("interior/room", "tavern", 0))
    grid = nav.for_asset("dungeon/dungeon", "crypt", 3, size=24)
    route = grid.path(start_xyz, goal_xyz)          # [(x, y, z), ...] or None
    grid.to_dict()                                   # JSON for an engine

The grid is layered: a cell (cell x cell metres, x east, z south) can hold
more than one floor, one above another (a tunnel under the ground, a
balcony over a hall). A floor is any face turned up no steeper than
max_slope with room for the walker above it (agent_height clear of
anything but what is within max_step of its feet). Floors in neighbouring
cells join when their heights differ by at most max_step, so stairs work
and table tops don't. The walkable area is then shrunk by agent_radius
from walls and drops.

Parts that move (doors, hatches, lids: the model's joints) are left out by
default, since they open; pass skip_joints=False to keep them. Parts the
model lists in meta["not_floor"] (roofs over solid rock, wall caps: tops no
walker gets onto) are never floors, though they still count as overhead.
Those in meta["not_solid"] (doors' frames) aren't in anybody's way, and
whoever goes through one may brush its sides: it's never too narrow.
"""

import heapq
import math

import numpy as np

DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
Y_BIN = 0.1  # metres per voxel step when looking for things overhead


def _triangles(model, skip_joints=True, skip=(), mask=None):
    """World-space triangles as an (n, 3, 3) array, without the parts that move.
    Given mask (part names), returns (triangles, marks) instead: marks says
    which triangles are of those parts or their children."""
    moving = set(skip)
    names = set(mask or ())
    if skip_joints:
        moving |= {j["part"] for j in model.meta.get("joints", [])}

    def under(name, names):
        while name is not None:
            if name in names:
                return True
            name = model.parts[name].parent
        return False

    pts, marks = [], []
    for name, part in model.parts.items():
        if under(name, moving) or not part.mesh.tris:
            continue
        m = np.array(model.world_matrix(name), float)
        tri = np.array([t[:3] for t in part.mesh.tris], float)  # (n, 3, 3)
        flat = tri.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
        pts.append(flat.reshape(-1, 3, 3))
        marks.append(np.full(len(tri), under(name, names)))
    tris = np.concatenate(pts) if pts else np.zeros((0, 3, 3))
    if mask is None:
        return tris
    return tris, (np.concatenate(marks) if marks else np.zeros(0, bool))


def _raster(tris, x0, z0, cell, w, d):
    """Flat-ish triangles sampled at the cell centres they cover: (iz, ix, y)."""
    out_iz, out_ix, out_y = [], [], []
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    lo = np.floor((np.minimum(np.minimum(a, b), c)[:, [0, 2]] - [x0, z0]) / cell - 0.5).astype(int) + 1
    hi = np.floor((np.maximum(np.maximum(a, b), c)[:, [0, 2]] - [x0, z0]) / cell - 0.5).astype(int)
    lo = np.maximum(lo, 0)
    hi = np.minimum(hi, [w - 1, d - 1])
    nx, nz = hi[:, 0] - lo[:, 0] + 1, hi[:, 1] - lo[:, 1] + 1
    keep = (nx > 0) & (nz > 0)
    a, b, c, lo, nx, nz = a[keep], b[keep], c[keep], lo[keep], nx[keep], nz[keep]
    if not len(a):
        return np.zeros(0, int), np.zeros(0, int), np.zeros(0)
    counts = nx * nz
    tri_id = np.repeat(np.arange(len(a)), counts)
    k = np.arange(counts.sum()) - np.repeat(np.cumsum(counts) - counts, counts)
    ix = lo[tri_id, 0] + k % nx[tri_id]
    iz = lo[tri_id, 1] + k // nx[tri_id]
    px, pz = x0 + (ix + 0.5) * cell, z0 + (iz + 0.5) * cell
    A, B, Cc = a[tri_id], b[tri_id], c[tri_id]
    det = (B[:, 2] - Cc[:, 2]) * (A[:, 0] - Cc[:, 0]) + (Cc[:, 0] - B[:, 0]) * (A[:, 2] - Cc[:, 2])
    ok = np.abs(det) > 1e-12
    det = np.where(ok, det, 1.0)
    l1 = ((B[:, 2] - Cc[:, 2]) * (px - Cc[:, 0]) + (Cc[:, 0] - B[:, 0]) * (pz - Cc[:, 2])) / det
    l2 = ((Cc[:, 2] - A[:, 2]) * (px - Cc[:, 0]) + (A[:, 0] - Cc[:, 0]) * (pz - Cc[:, 2])) / det
    l3 = 1 - l1 - l2
    inside = ok & (l1 >= -1e-9) & (l2 >= -1e-9) & (l3 >= -1e-9)
    y = l1 * A[:, 1] + l2 * B[:, 1] + l3 * Cc[:, 1]
    out_iz.append(iz[inside])
    out_ix.append(ix[inside])
    out_y.append(y[inside])
    return np.concatenate(out_iz), np.concatenate(out_ix), np.concatenate(out_y)


def _samples(tris, spacing):
    """Points over each triangle, no further apart than `spacing`: (n, 3)."""
    edges = np.stack([np.linalg.norm(tris[:, 1] - tris[:, 0], axis=1), np.linalg.norm(tris[:, 2] - tris[:, 1], axis=1),
                      np.linalg.norm(tris[:, 0] - tris[:, 2], axis=1)], 1).max(1)
    ks = np.clip(np.ceil(edges / spacing).astype(int), 1, 400)
    out = []
    for k in np.unique(ks):
        sel = tris[ks == k]
        u, v = np.meshgrid(np.arange(k + 1), np.arange(k + 1))
        m = (u + v) <= k
        u, v = u[m] / k, v[m] / k
        pts = sel[:, None, 0] + u[None, :, None] * (sel[:, None, 1] - sel[:, None, 0]) + \
            v[None, :, None] * (sel[:, None, 2] - sel[:, None, 0])
        out.append(pts.reshape(-1, 3))
    return np.concatenate(out) if out else np.zeros((0, 3))


class NavGrid:
    """A layered walk grid. Nodes are floors: node_ix, node_iz (their cell),
    node_y (their height); walk[n] says whether a walker fits there; nbr[n, d]
    is the node through each of the 8 DIRS (or -1)."""

    def __init__(self, origin, cell, size, node_ix, node_iz, node_y, walk, nbr, agent):
        self.origin, self.cell, self.size = tuple(origin), cell, tuple(size)
        self.node_ix, self.node_iz, self.node_y = node_ix, node_iz, node_y
        self.walk, self.nbr, self.agent = walk, nbr, agent
        w, d = size
        self.layers = int(np.bincount(node_iz * w + node_ix, minlength=w * d).max()) if len(node_y) else 0
        self.by_cell = {}
        for n in range(len(node_y)):
            self.by_cell.setdefault((int(node_ix[n]), int(node_iz[n])), []).append(n)

    # ---------------------------------------------------------------- queries
    def cell_of(self, x, z):
        return int(math.floor((x - self.origin[0]) / self.cell)), int(math.floor((z - self.origin[1]) / self.cell))

    def centre(self, n):
        return (float(self.origin[0] + (self.node_ix[n] + 0.5) * self.cell), float(self.node_y[n]),
                float(self.origin[1] + (self.node_iz[n] + 0.5) * self.cell))

    def node_at(self, x, y, z, walkable=True):
        """The floor node under (x, y, z) nearest in height, or None."""
        cands = self.by_cell.get(self.cell_of(x, z), [])
        if walkable:
            cands = [n for n in cands if self.walk[n]]
        return min(cands, key=lambda n: abs(self.node_y[n] - y), default=None)

    def nearest(self, x, y, z, radius=2.0):
        """The walkable node nearest to a point (within `radius` metres across)."""
        cx, cz = self.cell_of(x, z)
        r = int(math.ceil(radius / self.cell))
        best, bd = None, None
        for ix in range(cx - r, cx + r + 1):
            for iz in range(cz - r, cz + r + 1):
                for n in self.by_cell.get((ix, iz), []):
                    if not self.walk[n]:
                        continue
                    px, py, pz = self.centre(n)
                    dd = (px - x) ** 2 + (pz - z) ** 2 + (py - y) ** 2 * 4
                    if bd is None or dd < bd:
                        best, bd = n, dd
        return best

    def is_walkable(self, x, y, z):
        n = self.node_at(x, y, z)
        return n is not None and abs(self.node_y[n] - y) <= self.agent["max_step"] * 2

    def height_at(self, x, z, y=0.0):
        n = self.node_at(x, y, z, walkable=False)
        return None if n is None else float(self.node_y[n])

    def _moves(self, n):
        for d, (dx, dz) in enumerate(DIRS):
            m = self.nbr[n, d]
            if m < 0 or not self.walk[m]:
                continue
            if dx and dz:  # no cutting corners
                a, b = self.nbr[n, DIRS.index((dx, 0))], self.nbr[n, DIRS.index((0, dz))]
                if a < 0 or b < 0 or not self.walk[a] or not self.walk[b]:
                    continue
            yield m, self.cell * (1.4142 if dx and dz else 1.0)

    def regions(self):
        """A region number for each walkable node (-1 where it can't stand):
        nodes in one region can reach each other."""
        label = np.full(len(self.node_y), -1)
        r = 0
        for s in range(len(self.node_y)):
            if not self.walk[s] or label[s] >= 0:
                continue
            label[s] = r
            stack = [s]
            while stack:
                n = stack.pop()
                for m, _ in self._moves(n):
                    if label[m] < 0:
                        label[m] = r
                        stack.append(m)
            r += 1
        return label

    def path(self, start, goal, smooth=True):
        """A* from start to goal (world points): [(x, y, z), ...] through
        cell centres (straightened where the line is clear), or None."""
        s, g = self.nearest(*start), self.nearest(*goal)
        if s is None or g is None:
            return None
        gx, gy, gz = self.centre(g)
        openq = [(0.0, 0, s)]
        came, cost = {s: -1}, {s: 0.0}
        k = 0
        while openq:
            _, _, n = heapq.heappop(openq)
            if n == g:
                break
            for m, step in self._moves(n):
                c = cost[n] + step + abs(float(self.node_y[m] - self.node_y[n]))
                if c < cost.get(m, 1e18):
                    cost[m] = c
                    came[m] = n
                    px, py, pz = self.centre(m)
                    k += 1
                    heapq.heappush(openq, (c + math.hypot(px - gx, pz - gz) + abs(py - gy), k, m))
        if g not in came:
            return None
        nodes = [g]
        while came[nodes[-1]] >= 0:
            nodes.append(came[nodes[-1]])
        nodes.reverse()
        if smooth:
            nodes = self._straighten(nodes)
        return [tuple(round(v, 3) for v in self.centre(n)) for n in nodes]

    def _clear(self, a, b):
        """Can a walker go straight from node a to node b (on walkable nodes all the way)?"""
        (ax, az), (bx, bz) = (self.node_ix[a], self.node_iz[a]), (self.node_ix[b], self.node_iz[b])
        steps = int(max(abs(bx - ax), abs(bz - az)) * 2) + 1
        n = a
        for i in range(1, steps + 1):
            t = i / steps
            cx, cz = int(round(ax + (bx - ax) * t)), int(round(az + (bz - az) * t))
            if (cx, cz) == (self.node_ix[n], self.node_iz[n]):
                continue
            dx, dz = cx - self.node_ix[n], cz - self.node_iz[n]
            if (dx, dz) not in DIRS:
                return False
            moved = [m for m, _ in self._moves(n) if (self.node_ix[m], self.node_iz[m]) == (cx, cz)]
            if not moved:
                return False
            n = moved[0]
        return n == b

    def _straighten(self, nodes):
        out = [nodes[0]]
        i = 0
        while i < len(nodes) - 1:
            j = len(nodes) - 1
            while j > i + 1 and not self._clear(nodes[i], nodes[j]):
                j -= 1
            out.append(nodes[j])
            i = j
        return out

    # ---------------------------------------------------------------- output
    def to_dict(self):
        """{"format", "origin", "cell", "size", "agent", "layers": [{"height":
        [[y or None, ...] per row], "walk": [[0/1, ...] per row]}], "regions"}:
        layer 0 holds each cell's lowest floor, layer 1 the next one up..."""
        w, d = self.size
        layers = [{"height": [[None] * w for _ in range(d)], "walk": [[0] * w for _ in range(d)]}
                  for _ in range(self.layers)]
        reg = self.regions()
        regions = [[[-1] * w for _ in range(d)] for _ in range(self.layers)]
        for (ix, iz), ns in self.by_cell.items():
            for k, n in enumerate(sorted(ns, key=lambda n: self.node_y[n])):
                layers[k]["height"][iz][ix] = round(float(self.node_y[n]), 3)
                layers[k]["walk"][iz][ix] = int(self.walk[n])
                regions[k][iz][ix] = int(reg[n])
        return {"format": "procibattle.nav/1", "origin": [round(v, 4) for v in self.origin], "cell": self.cell,
                "size": [w, d], "agent": self.agent, "layers": layers, "regions": regions}

    def image(self, scale=4, y=None):
        """A top view, RGB uint8: walkable floors shaded by height, floors too
        tight to stand on in red; in each cell the top floor, or the one
        nearest height y."""
        w, d = self.size
        img = np.zeros((d, w, 3), np.uint8) + np.array([28, 30, 34], np.uint8)
        if not len(self.node_y):
            return img
        lo, hi = float(self.node_y.min()), float(self.node_y.max())
        # the one shown in each cell drawn last
        order = np.argsort(self.node_y if y is None else -np.abs(self.node_y - y), kind="stable")
        for n in order:
            t = (self.node_y[n] - lo) / (hi - lo + 1e-9)
            col = (60 + 150 * t, 140 + 90 * t, 90 + 60 * t) if self.walk[n] else (150, 50, 50)
            img[self.node_iz[n], self.node_ix[n]] = col
        return np.repeat(np.repeat(img, scale, 0), scale, 1)

    def ascii(self, y=None):
        """'.' walkable, 'x' a floor too tight to stand on, ' ' nothing: the
        floor in each cell nearest height y (default: the lowest)."""
        w, d = self.size
        rows = [[" "] * w for _ in range(d)]
        for (ix, iz), ns in self.by_cell.items():
            n = min(ns, key=lambda n: self.node_y[n] if y is None else abs(self.node_y[n] - y))
            rows[iz][ix] = "." if self.walk[n] else "x"
        return "\n".join("".join(r) for r in rows)


def from_model(model, cell=0.25, agent_height=1.8, agent_radius=0.3, max_step=0.35, max_slope=40.0,
               skip_joints=True, skip=(), bounds=None):
    """Build the NavGrid of a model (see the module doc). bounds: ((x0, z0),
    (x1, z1)) to limit it to part of the model."""
    roofs = [p for p in model.meta.get("not_floor", []) if p in model.parts]
    frames = [p for p in model.meta.get("not_solid", []) if p in model.parts]
    skip = [*skip, *frames]
    tris, roof = _triangles(model, skip_joints, skip, mask=roofs)
    agent = {"height": agent_height, "radius": agent_radius, "max_step": max_step, "max_slope": max_slope}
    if bounds is None:
        if not len(tris):
            raise ValueError("the model has no geometry")
        lo, hi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0)
        (x0, z0), (x1, z1) = (lo[0], lo[2]), (hi[0], hi[2])
    else:
        (x0, z0), (x1, z1) = bounds
    x0, z0 = math.floor(x0 / cell) * cell, math.floor(z0 / cell) * cell
    w, d = int(math.ceil((x1 - x0) / cell - 1e-9)) or 1, int(math.ceil((z1 - z0) / cell - 1e-9)) or 1
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(nrm, axis=1)
    keep = ln > 1e-12
    tris, nrm, ln, roof = tris[keep], nrm[keep], ln[keep], roof[keep]
    ny = nrm[:, 1] / ln
    flatish = np.abs(ny) >= math.cos(math.radians(max_slope))
    up = (ny >= math.cos(math.radians(max_slope))) & ~roof  # not_floor parts still block, but are not stood on

    # floors: up faces at each cell centre, merged into layers
    fz, fx, fy = _raster(tris[up], x0, z0, cell, w, d)
    order = np.lexsort((fy, fz * w + fx))
    fz, fx, fy = fz[order], fx[order], fy[order]
    cid = fz * w + fx
    new = np.ones(len(fy), bool)
    new[1:] = (cid[1:] != cid[:-1]) | (fy[1:] - fy[:-1] > 0.2)
    group = np.cumsum(new) - 1
    node_y = np.full(group[-1] + 1 if len(group) else 0, -np.inf)
    np.maximum.at(node_y, group, fy)
    first = np.flatnonzero(new)
    node_ix, node_iz = fx[first], fz[first]

    # everything else, in voxels, to see what is overhead
    oz, ox, oy = _raster(tris[flatish], x0, z0, cell, w, d)
    pts = _samples(tris[~flatish], cell * 0.5)
    sx = np.floor((pts[:, 0] - x0) / cell).astype(int)
    sz = np.floor((pts[:, 2] - z0) / cell).astype(int)
    inb = (sx >= 0) & (sx < w) & (sz >= 0) & (sz < d)
    ox = np.concatenate([ox, sx[inb]])
    oz = np.concatenate([oz, sz[inb]])
    oy = np.concatenate([oy, pts[inb, 1]])
    ylo = (min(oy.min(), node_y.min()) if len(oy) and len(node_y) else 0.0) - 1.0
    yhi = (max(oy.max(), node_y.max()) if len(oy) and len(node_y) else 0.0) + agent_height + 1.0
    nb = int(math.ceil((yhi - ylo) / Y_BIN)) + 1
    occ = np.zeros((d, w, nb + 1), np.int32)
    np.add.at(occ, (oz, ox, np.floor((oy - ylo) / Y_BIN).astype(int) + 1), 1)
    cs = occ.cumsum(axis=2)
    b0 = np.floor((node_y + max_step - ylo) / Y_BIN).astype(int) + 1  # the first bin above the step
    b1 = np.floor((node_y + agent_height - ylo) / Y_BIN).astype(int) + 1
    blocked = cs[node_iz, node_ix, np.minimum(b1, nb)] - cs[node_iz, node_ix, np.minimum(b0, nb)] > 0
    # a floor with another floor over it in the same cell, closer than a head
    # (the ground under the first tread of a stair), is covered too
    same = np.flatnonzero((node_iz[1:] == node_iz[:-1]) & (node_ix[1:] == node_ix[:-1]))
    low = same[node_y[same + 1] - node_y[same] < agent_height]
    blocked[low] = True
    walk = ~blocked

    # neighbours: the floor in the next cell within a step, a clear one before
    # a covered one (the floor under a flight of stairs), then the nearest in height
    n = len(node_y)
    idx = {}
    for k in range(n):
        idx.setdefault((int(node_ix[k]), int(node_iz[k])), []).append(k)
    nbr = np.full((n, 8), -1)
    for k in range(n):
        for dd, (dx, dz) in enumerate(DIRS):
            best, bd = -1, (2, 0.0)
            for m in idx.get((int(node_ix[k]) + dx, int(node_iz[k]) + dz), ()):
                diff = abs(node_y[m] - node_y[k])
                if diff <= max_step + 1e-9 and (int(blocked[m]), diff) < bd:
                    best, bd = m, (int(blocked[m]), diff)
            nbr[k, dd] = best

    # shrink by the walker's radius: away from walls, drops and edges
    for _ in range(int(math.ceil(agent_radius / cell - 0.5))):
        ok = walk.copy()
        has = nbr >= 0
        nwalk = np.where(has, walk[np.maximum(nbr, 0)], False)
        ok &= nwalk.all(axis=1)
        walk = ok
    if frames:                                           # (doorways: whatever's clear, and the step on either side)
        around, marks = _triangles(model, False, mask=frames)
        pts = _samples(around[marks], cell * 0.5)
        sx, sz = np.floor((pts[:, 0] - x0) / cell).astype(int), np.floor((pts[:, 2] - z0) / cell).astype(int)
        near = {}                                        # cell: how high the lowest and highest bits of a frame are
        for k in np.unique(np.stack([sx, sz]), axis=1).T:
            y = pts[(sx == k[0]) & (sz == k[1]), 1]
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    c = (int(k[0]) + dx, int(k[1]) + dz)
                    lo, hi = near.get(c, (math.inf, -math.inf))
                    near[c] = min(lo, float(y.min())), max(hi, float(y.max()))
        for c, (lo, hi) in near.items():
            for m in idx.get(c, ()):
                if not blocked[m] and lo - 2 * max_step < node_y[m] < hi - agent_height * 0.5:
                    walk[m] = True
    return NavGrid((x0, z0), cell, (w, d), node_ix, node_iz, node_y, walk, nbr, agent)


def for_asset(asset_id, variant=None, seed=0, cell=0.25, agent=None, **params):
    """Build an asset from the registry and its NavGrid; agent: from_model's
    keyword arguments (agent_height, agent_radius, max_step...)."""
    from . import registry

    model = registry.build(asset_id, variant, seed, **params)
    return from_model(model, cell, **(agent or {}))
