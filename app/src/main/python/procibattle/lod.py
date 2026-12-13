"""Level of detail: simplified copies of a model for distant or crowded views.

Uses vertex clustering on each connected piece of a mesh: vertices are
snapped together inside a grid of cells and triangles that collapse are
dropped. Small details (antennas, rivets, missiles) disappear first, while
larger pieces keep a coarse version of their shape.
Standard library only.

    far = lod.simplify(units.tank("heavy"), ratio=0.3)   # about 30% of the triangles
    chain = lod.lod_chain(model, (1.0, 0.5, 0.25))
"""

from .mesh import Mesh, Model, cross, length, sub


def _components(mesh):
    """Split a mesh into connected pieces (triangles sharing vertex positions),
    which are the primitives it was built from."""
    parent = {}

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    def key(p):
        return (round(p[0], 5), round(p[1], 5), round(p[2], 5))

    tri_keys = []
    for tri in mesh.tris:
        ks = [key(p) for p in tri[:3]]
        for k in ks:
            parent.setdefault(k, k)
        r0 = find(ks[0])
        for k in ks[1:]:
            rk = find(k)
            if rk != r0:
                parent[rk] = r0
        tri_keys.append(ks[0])
    groups = {}
    for tri, k in zip(mesh.tris, tri_keys):
        groups.setdefault(find(k), []).append(tri)
    return list(groups.values())


def _cluster_tris(tris, cells, out, seen):
    """Snap the vertices of `tris` to a grid with cell size cells[axis] per axis."""
    origin = tuple(min(p[i] for t in tris for p in t[:3]) for i in range(3))
    cx, cy, cz = cells

    def key(p):
        return (int((p[0] - origin[0]) // cx), int((p[1] - origin[1]) // cy), int((p[2] - origin[2]) // cz))

    sums = {}
    for tri in tris:
        for p in tri[:3]:
            s = sums.setdefault(key(p), [0.0, 0.0, 0.0, 0])
            s[0] += p[0]
            s[1] += p[1]
            s[2] += p[2]
            s[3] += 1
    rep = {k: (s[0] / s[3], s[1] / s[3], s[2] / s[3]) for k, s in sums.items()}
    for a, b, c, ua, ub, uc, mat in tris:
        ka, kb, kc = key(a), key(b), key(c)
        if ka == kb or kb == kc or ka == kc:
            continue
        ra, rb, rc = rep[ka], rep[kb], rep[kc]
        if length(cross(sub(rb, ra), sub(rc, ra))) < 1e-10:
            continue
        sig = (rb, rc, ra) if min((ra, rb, rc)) == rb else ((rc, ra, rb) if min((ra, rb, rc)) == rc else (ra, rb, rc))
        if sig in seen:  # an identical triangle is already there
            continue
        seen.add(sig)
        out.tris.append((ra, rb, rc, ua, ub, uc, mat))


def cluster(mesh, cell, keep=0.0):
    """Simplify a mesh with a clustering grid of `cell`-sized cells.

    Each connected piece is simplified on its own: pieces smaller than about
    half a cell are dropped (they would be invisible at this distance), and
    along each axis the cell is capped at half the piece's size on that axis,
    so a barrel or a head turns into a coarse box, and a wide flat piece such
    as a turret keeps its top and bottom instead of collapsing flat and
    vanishing. Pieces at least `keep` long are never dropped.
    """
    if cell <= 0 or not mesh.tris:
        return mesh
    out = Mesh()
    seen = set()
    for tris in _components(mesh):
        pts = [p for t in tris for p in t[:3]]
        extent = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
        largest = max(extent)
        if largest < cell * 0.6 and largest < keep:
            continue
        # a flat axis (a plate or a single quad) has nothing to keep apart
        floor = largest * 1e-3
        _cluster_tris(tris, [min(cell, e / 2.0) if e > floor else cell for e in extent], out, seen)
    return out


def simplify_with_cell(model, cell, keep=0.0):
    out = Model(model.name, dict(model.meta))
    for name, part in model.parts.items():
        out.add(name, cluster(part.mesh, cell, keep), part.offset, part.rot, part.parent)
    return out


def simplify(model, ratio=0.5, iterations=18):
    """A copy of `model` with about `ratio` of its triangles. The cell size is
    found by bisection; parts and pivots are kept. Very simple models may
    stop above the target, because every visible piece keeps a coarse shape."""
    total = model.triangle_count()
    if ratio >= 1.0 or total == 0:
        return model
    lo_b, hi_b = model.world_mesh().bounds()
    diag = length(sub(hi_b, lo_b))
    target = max(4, int(total * ratio))
    lo, hi = diag / 2000.0, diag / 2.0
    keep = diag * 0.08  # pieces this big stay visible at any distance
    best = simplify_with_cell(model, hi, keep)
    for _ in range(iterations):
        mid = (lo + hi) / 2
        candidate = simplify_with_cell(model, mid, keep)
        if candidate.triangle_count() <= target:
            best, hi = candidate, mid
        else:
            lo = mid
    best.meta = dict(model.meta, lod_ratio=ratio, lod_cell=round(hi, 4))
    return best


def lod_chain(model, ratios=(1.0, 0.5, 0.25)):
    """[model, simplified copies...] for each ratio, largest first."""
    return [model if r >= 1.0 else simplify(model, r) for r in ratios]
