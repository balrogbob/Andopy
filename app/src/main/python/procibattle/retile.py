"""Even out texture scale on big faces: the retile pass that runs on every build.

Kits build big shapes from boxes and polygons that map one whole atlas tile
onto each face, so a 30 m wall shows one brick tile, smeared, beside a door
whose bricks are the right size. retile() finds those faces and cuts them
along a grid that is fixed in the part's own space, so the tile repeats at
the size the material has on the model's other faces (its "cell"), and the
pieces of neighbouring faces line up across their shared edges:

    from procibattle import retile
    retile.retile(model)                 # in place; returns how many faces changed
    retile.cells(model)                  # {material: metres per tile} it aims for

What it leaves alone:
  - graphic and unlit materials (signs, faces, windows fitted on purpose:
    see atlas.Layout), and materials listed in KEEP;
  - faces no bigger than one cell, and faces already within COARSE times
    their material's cell and not smeared more than ANISO times along one
    axis;
  - faces that lie on another face (audit.resolve moves those apart afterwards);
  - anything, when the result would not raise the model's audit score by GAIN points.

The pieces may add at most BUDGET times the model's triangles (or MIN_BUDGET, or the
model's meta["retile_budget"] when a kit sets one: titans allow 48,000). When that is not
enough, the cells of the whole model grow together (up to GROW_CAP metres), and then the faces,
or the whole materials, that gain most for their pieces go first: whichever does better is kept.

A material's cell is the area-weighted median tile size of its faces that are
already mapped well (between MIN_CELL and MAX_CELL metres a tile, not
smeared); with none, DEFAULT_CELL. Walls repeat along the wall and down from
the grid line above (the tile's top is up), floors and ceilings along x and z.
registry builds run it on every asset (registry.RETILE). Needs numpy (without it, retile does nothing).
"""

from . import atlas
from .mesh import _area2, _cells

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

COARSE = 1.6        # a face is redone when its tile is this many times its material's cell
ANISO = 4.0         # or when one axis of its tile is stretched this many times the other
MIN_CELL, MAX_CELL = 0.25, 4.0
DEFAULT_CELL = 2.0
BUDGET = 0.5        # added triangles: at most this share of the model's own (or MIN_BUDGET)
MIN_BUDGET = 12000
GROW_CAP = 3.4      # cells grown to fit the budget stop here (tilted faces show a little more)
GAIN = 0.5          # the retiled model must score at least this many points better (audit.score)
KEEP = set()        # materials never retiled (besides the layout's graphic and unlit ones)


def _metrics(P, UV):
    """Per triangle: area (m^2), metres per tile, anisotropy, normal."""
    from .audit import texture
    area, mpt, aniso, good = texture(P, UV, [None] * len(P))
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    return area, mpt, aniso, good, n


def _meshes(model):
    """The model's meshes not yet seen by retile (clip frames share them), and how many parts
    use each (a mesh repeated on eight wheels counts eight times, as the audit counts it)."""
    uses, out = {}, []
    for part in model.parts.values():
        if part.mesh is None or not part.mesh.tris or getattr(part.mesh, "_retiled", False):
            continue
        if id(part.mesh) not in uses:
            uses[id(part.mesh)] = 0
            out.append(part.mesh)
        uses[id(part.mesh)] += 1
    return out, [uses[id(m)] for m in out]


def _skip(model, layout):
    name = layout or getattr(model, "meta", {}).get("atlas")
    try:
        lay = atlas.layout(name) if name else None
    except (KeyError, ValueError):
        lay = None
    return (set(lay.graphic) | set(lay.unlit) if lay else set()) | KEEP


def _gather(model, layout):
    meshes, uses = _meshes(model)
    if not meshes:
        return None
    tris = [t for m in meshes for t in m.tris]
    P = np.array([t[:3] for t in tris], dtype=float)
    UV = np.array([t[3:6] for t in tris], dtype=float)
    mats = [t[6] for t in tris]
    rep = np.repeat(uses, [len(m.tris) for m in meshes])
    return meshes, uses, rep, tris, P, UV, mats, _skip(model, layout)


def _world(model, meshes, P):
    """World-space corners of every part's triangles (as model.world_mesh() lays them out), and
    which gathered triangle each is (-1 for meshes retile is not looking at)."""
    start, k = {}, 0
    for mesh in meshes:
        start[id(mesh)] = k
        k += len(mesh.tris)
    arrays, owner = [], []
    for name, part in model.parts.items():
        if part.mesh is None or not part.mesh.tris:
            continue
        n = len(part.mesh.tris)
        s0 = start.get(id(part.mesh), -1)
        local = P[s0:s0 + n] if s0 >= 0 else np.array([t[:3] for t in part.mesh.tris], dtype=float)
        m = np.array(model.world_matrix(name), dtype=float)
        w = local @ m[:3, :3].T + m[:3, 3]
        if np.linalg.det(m[:3, :3]) < 0:      # a mirrored part: merge() turns its triangles round
            w = w[:, [0, 2, 1]]
        arrays.append(w)
        owner.append(np.arange(s0, s0 + n) if s0 >= 0 else np.full(n, -1))
    return np.concatenate(arrays), np.concatenate(owner)


def _layered(model, meshes, P, pick):
    """Faces that lie on another face of the model (audit.zfight, in world space): audit.resolve
    moves one of each such pair apart after retile, which is surer on whole faces than on pieces.
    Only triangles in the planes of the picked faces are looked at."""
    from .audit import EPS, zfight
    W, owner = _world(model, meshes, P)
    n = np.cross(W[:, 1] - W[:, 0], W[:, 2] - W[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    d = np.einsum("ij,ij->i", n, W[:, 0])
    key = np.round(n * 40).astype(np.int64)
    step = 4 * EPS
    cell = np.floor(d / step).astype(np.int64)
    mine = (owner >= 0) & pick[np.maximum(owner, 0)]
    planes = {(tuple(kk), c + o) for kk, c in zip(key[mine].tolist(), cell[mine].tolist()) for o in (-1, 0, 1)}
    near = np.array([(tuple(kk), c) in planes for kk, c in zip(key.tolist(), cell.tolist())], dtype=bool)
    out = np.zeros(len(P), dtype=bool)
    sub = np.nonzero(near)[0]
    if len(sub) < 2:
        return out
    _, _, pairs = zfight(W[sub], exact=False, limit=1 << 30)
    for i, j, _ in pairs:
        for x in (owner[sub[i]], owner[sub[j]]):
            if x >= 0:
                out[x] = True
    return out


def _targets(mats, area, mpt, aniso, good, skip):
    """Each material's cell: the weighted median tile size of its well-mapped faces."""
    out = {}
    M = np.array(mats, dtype=object)
    for mat in set(mats) - skip:
        sel = good & (M == mat) & (mpt >= MIN_CELL) & (mpt <= MAX_CELL) & (aniso <= 2.0)
        w = area[sel]
        if w.sum() <= 0:
            out[mat] = DEFAULT_CELL
            continue
        x = mpt[sel]
        o = np.argsort(x)
        c = np.cumsum(w[o])
        out[mat] = float(min(max(x[o][np.searchsorted(c, 0.5 * c[-1])], MIN_CELL), MAX_CELL))
    return out


def cells(model, layout=None):
    """{material: metres per tile} that retile() aims for on this model."""
    if np is None or not hasattr(model, "parts"):
        return {}
    g = _gather(model, layout)
    if g is None:
        return {}
    _, _, rep, _, P, UV, mats, skip = g
    area, mpt, aniso, good, _ = _metrics(P, UV)
    return _targets(mats, area * rep, mpt, aniso, good, skip)


def _frame(n):
    """The axis a face is projected along, and the two it keeps as (u, v), with their signs:
    walls read left to right from outside with the tile's top up, floors along x and z."""
    ax = int(np.argmax(np.abs(n)))
    s = 1.0 if n[ax] >= 0 else -1.0
    if ax == 1:
        return ax, (0, 1.0), (2, s)
    if ax == 2:
        return ax, (0, s), (1, -1.0)
    return ax, (2, -s), (1, -1.0)


def _split(tri, n, cell):
    """The pieces of one triangle on the grid: [(points, uvs)]."""
    ax, (iu, su), (iv, sv) = _frame(n)
    p0 = tri[0]
    d = float(np.dot(n, p0))
    poly = [(su * p[iu], sv * p[iv]) for p in tri]
    if _area2(poly) < 0:
        poly = poly[::-1]
    out = []
    for piece, (cu, cv) in _cells(poly, cell, cell):
        pts, uvs = [], []
        for u, v in piece:
            q = [0.0, 0.0, 0.0]
            q[iu], q[iv] = u * su, v * sv
            q[ax] = (d - n[iu] * q[iu] - n[iv] * q[iv]) / n[ax]
            pts.append(tuple(float(c) for c in q))
            uvs.append((min(max((u - cu) / cell, 0.0), 1.0), min(max((v - cv) / cell, 0.0), 1.0)))
        out.append((pts, uvs))
    return out


def retile(model, layout=None, coarse=COARSE, aniso=ANISO, budget=BUDGET):
    """Re-map the model's big coarse or smeared faces to repeat at their material's cell, in place.
    Returns how many triangles were replaced."""
    if np is None or not hasattr(model, "parts"):
        return 0
    g = _gather(model, layout)
    if g is None:
        return 0
    meshes, uses, rep, tris, P, UV, mats, skip = g
    area, mpt, an, good, normal = _metrics(P, UV)
    target = _targets(mats, area * rep, mpt, an, good, skip)
    cell = np.array([target.get(m, 0.0) for m in mats])
    side = np.sqrt(area * 2)
    pick = good & (cell > 0) & (side > cell) & ((mpt > coarse * np.maximum(cell, 1e-9)) | (an > aniso))
    if pick.any():
        pick &= ~_layered(model, meshes, P, pick)
    if not pick.any():
        for mesh in meshes:
            mesh._retiled = True
        return 0
    # a face cut on the grid gives about two triangles per grid square its outline's box covers, less
    # the one it replaces
    idx = np.nonzero(pick)[0]
    nrm = np.abs(normal[idx])
    ax = np.argmax(nrm, axis=1)
    span = P[idx].max(axis=1) - P[idx].min(axis=1)
    span[np.arange(len(idx)), ax] = 0.0
    du, dv = np.sort(span, axis=1)[:, 2], np.sort(span, axis=1)[:, 1]
    room = max(getattr(model, "meta", {}).get("retile_budget", MIN_BUDGET), budget * float(rep.sum()))
    base = cell[idx]
    cap = np.maximum(base, GROW_CAP)

    def cost(c):
        return np.maximum((du / c + 1) * (dv / c + 1) * 1.6 - 1.0, 0.0) * rep[idx]

    # first the cells of the whole model grow together (never past MAX_CELL, where a tile would
    # count as coarse again: audit.COARSE) ...
    grow = 1.0
    c = base
    for _ in range(80):
        c = np.minimum(base * grow, cap)
        if float(cost(c).sum()) <= room or (c >= cap).all():
            break
        grow *= 1.12
    # ... and if that is not enough, either the faces or the whole materials that gain the most for
    # their pieces go first; whichever evens the texture out more is kept, and nothing is if neither does
    want = (mpt[idx] > coarse * c) | (an[idx] > aniso)
    k = cost(c)
    picks = [want]
    if float(k[want].sum()) > room:
        gain = area[idx] * rep[idx] * np.log2(np.maximum(mpt[idx] / c, 1.0) + (an[idx] > aniso))
        picks = [_fill(want, k, gain, room, np.arange(len(idx))),
                 _fill(want, k, gain, room, np.array([mats[i] for i in idx], dtype=object))]
    from .audit import texture_penalty
    best, before = None, texture_penalty(P, UV, mats, skip, rep)
    for w in picks:
        if not w.any():
            continue
        pieces = _pieces(P, normal, dict(zip(idx[w].tolist(), c[w].tolist())), mats)
        keep = np.ones(len(P), dtype=bool)
        keep[idx[w]] = False
        new = [t for ts in pieces.values() for t in ts]
        new_rep = [rep[i] for i, ts in pieces.items() for _ in ts]
        pen = texture_penalty(_stack(P[keep], [t[:3] for t in new]), _stack(UV[keep], [t[3:6] for t in new]),
                              [m for m, k in zip(mats, keep) if k] + [t[6] for t in new], skip,
                              np.concatenate([rep[keep], np.array(new_rep, dtype=float)]))
        if pen <= before - GAIN and (best is None or pen < best[0]):
            best = (pen, pieces)
    for mesh in meshes:
        mesh._retiled = True
    if best is None:
        return 0
    pieces, i = best[1], 0
    for mesh in meshes:
        ts = []
        for t in mesh.tris:
            ts.extend(pieces.get(i, (t,)))
            i += 1
        mesh.tris[:] = ts
    return len(pieces)


def _fill(want, k, gain, room, group):
    """The faces to retile within `room` added triangles, taking whole groups (faces, or
    materials) best gain per triangle first."""
    names = list(dict.fromkeys(group[want].tolist()))
    tot_k = {g: 0.0 for g in names}
    tot_g = {g: 0.0 for g in names}
    for j in np.nonzero(want)[0]:
        tot_k[group[j]] += k[j]
        tot_g[group[j]] += gain[j]
    names.sort(key=lambda g: -tot_g[g] / max(tot_k[g], 1.0))
    used, take = 0.0, set()
    for g in names:
        if used + tot_k[g] <= room:
            take.add(g)
            used += tot_k[g]
    return want & np.array([g in take for g in group.tolist()], dtype=bool)


def _stack(old, new):
    return np.concatenate([old, np.array(new, dtype=float).reshape((-1,) + old.shape[1:])])


def _pieces(P, normal, face_cell, mats):
    """{face index: its triangles cut on the grid} for the faces in face_cell {index: cell}."""
    out = {}
    for i, c in face_cell.items():
        n = normal[i]
        nx, ny, nz = float(n[0]), float(n[1]), float(n[2])
        ts = []
        for pts, uvs in _split(P[i], n, c):
            a, ua = pts[0], uvs[0]
            for j in range(1, len(pts) - 1):
                b, cc, ub, uc = pts[j], pts[j + 1], uvs[j], uvs[j + 1]
                e1 = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
                e2 = (cc[0] - a[0], cc[1] - a[1], cc[2] - a[2])
                ex = e1[1] * e2[2] - e1[2] * e2[1]
                ey = e1[2] * e2[0] - e1[0] * e2[2]
                ez = e1[0] * e2[1] - e1[1] * e2[0]
                if ex * ex + ey * ey + ez * ez < 1e-16:      # a sliver the grid left: no surface to see
                    continue
                # the original winding's facing, so the pieces face the same way
                if ex * nx + ey * ny + ez * nz < 0:
                    b, cc, ub, uc = cc, b, uc, ub
                ts.append((a, b, cc, ua, ub, uc, mats[i]))
        out[i] = ts
    return out
