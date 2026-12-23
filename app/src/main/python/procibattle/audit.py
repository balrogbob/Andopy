"""Mesh quality checks for kit assets: z-fighting, texture stretch, uneven
texel scale and detail.

    from procibattle import audit
    report = audit.check(model)          # one model
    rows = audit.kit_report("city")      # every variant of every asset in a kit
    python -m procibattle audit city     # the same from the command line

`check` returns a dict:

  tris          triangle count
  materials     distinct materials used
  zfight        area (m^2) where two faces facing the same way lie in the same
                plane (within `eps`) and overlap: they flicker in a renderer
  zfight_frac   that area over the model's surface area
  stretch_frac  share of the surface whose texture is smeared: one axis of
                the tile is stretched more than `aniso` times the other
  coarse_frac   share of the surface on faces of 0.75 m or more where one tile
                covers more than `coarse` metres (blurry walls and floors)
  spread        log2 of the 90th / 10th percentile of metres-per-tile, area
                weighted, per material: 0 means every face of a material shows
                its pattern at the same size; 3 means bricks on one face are
                eight times the size of bricks on the next
  score         0..100, higher is better (see `score`)

Graphic materials (signs, liveries, faces), which are fitted on purpose, are
left out of the texture measures.
"""

import math

from . import atlas

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

EPS = 0.002       # metres: faces closer than this flicker
ANISO = 4.0
COARSE = 4.0      # metres per tile


def _arrays(model):
    tris = model.world_mesh().tris if hasattr(model, "world_mesh") else model.tris
    if not tris:
        return None
    P = np.array([t[:3] for t in tris], dtype=float)
    UV = np.array([t[3:6] for t in tris], dtype=float)
    M = [t[6] for t in tris]
    return P, UV, M


def _clip(subject, clipper):
    """Sutherland-Hodgman: subject polygon clipped by a convex CCW clipper (2D)."""
    out = subject
    n = len(clipper)
    for i in range(n):
        if not out:
            break
        ax, ay = clipper[i]
        bx, by = clipper[(i + 1) % n]
        inp, out = out, []

        def side(p):
            return (bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)

        for j in range(len(inp)):
            p, q = inp[j], inp[(j + 1) % len(inp)]
            sp, sq = side(p), side(q)
            if sp >= 0:
                out.append(p)
            if (sp >= 0) != (sq >= 0):
                t = sp / (sp - sq)
                out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out


def _poly_area(pts):
    s = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        s += x0 * y1 - x1 * y0
    return abs(s) / 2.0


def _sat_overlap(A, B, tol=1e-4):
    """For arrays of 2D triangles A, B (n, 3, 2): True where they overlap by
    more than `tol` along every separating-axis candidate (their six edge normals)."""
    ok = np.ones(len(A), dtype=bool)
    for T in (A, B):
        for k in range(3):
            e = T[:, (k + 1) % 3] - T[:, k]
            ax = np.stack([-e[:, 1], e[:, 0]], axis=1)
            ln = np.linalg.norm(ax, axis=1)
            ax = ax / np.maximum(ln, 1e-12)[:, None]
            pa = np.einsum("nij,nj->ni", A, ax)
            pb = np.einsum("nij,nj->ni", B, ax)
            over = np.minimum(pa.max(1), pb.max(1)) - np.maximum(pa.min(1), pb.min(1))
            ok &= over > tol
    return ok


def zfight(P, eps=EPS, min_area=2e-5, limit=4000, big=48, exact=True):
    """(overlap area, pairs, [(i, j, area)...]) of coplanar same-facing overlaps.
    exact=False skips measuring each overlap (the area given is the smaller
    triangle's): quicker, for finding what to fix rather than scoring."""
    e1, e2 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
    n = np.cross(e1, e2)
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-9
    n[ok] /= ln[ok, None]
    d = np.einsum("ij,ij->i", n, P[:, 0])
    key = np.round(n * 40).astype(int)
    order = np.lexsort((d, key[:, 2], key[:, 1], key[:, 0]))
    ko, do = key[order], d[order]
    same = (ko[1:] == ko[:-1]).all(axis=1) & (np.diff(do) < eps)
    gid = np.concatenate(([0], np.cumsum(~same)))
    sizes = np.bincount(gid)
    # candidate pairs: within a group, at most `big` places apart in the order
    ii, jj = [], []
    small = sizes[gid] <= big
    for o in range(1, min(big, len(order))):
        m = (gid[o:] == gid[:-o]) & small[o:]
        if not m.any():
            break
        ii.append(order[:-o][m])
        jj.append(order[o:][m])
    pairs_i = np.concatenate(ii) if ii else np.zeros(0, int)
    pairs_j = np.concatenate(jj) if jj else np.zeros(0, int)
    # big groups (a tiled floor): pairs from a sweep along one axis
    for g in np.flatnonzero(sizes > big):
        idx = order[gid == g]
        nn = n[idx].mean(axis=0)
        ax = int(np.argmax(np.abs(nn)))
        cols = [c for c in range(3) if c != ax]
        lo, hi = P[idx][:, :, cols].min(axis=1), P[idx][:, :, cols].max(axis=1)
        srt = np.argsort(lo[:, 0], kind="stable")
        lo, hi = lo[srt], hi[srt]
        # partners of t: those after it in x order that start before t ends
        end = np.searchsorted(lo[:, 0], hi[:, 0] - 1e-6, side="left")
        cnt = np.maximum(end - np.arange(len(srt)) - 1, 0)
        a = np.repeat(np.arange(len(srt)), cnt)
        if len(a):
            start = np.cumsum(cnt) - cnt
            b = np.arange(len(a)) - np.repeat(start, cnt) + a + 1
            m = (hi[a, 1] > lo[b, 1] + 1e-6) & (hi[b, 1] > lo[a, 1] + 1e-6) & (hi[a, 0] > lo[b, 0] + 1e-6)
            ii.append(idx[srt[a[m]]])
            jj.append(idx[srt[b[m]]])
        pairs_i = np.concatenate(ii) if ii else pairs_i
        pairs_j = np.concatenate(jj) if jj else pairs_j
    if len(pairs_i) == 0:
        return 0.0, 0, []
    keep = (np.abs(d[pairs_i] - d[pairs_j]) < eps) & (np.einsum("ij,ij->i", n[pairs_i], n[pairs_j]) > 0.995)
    # boxes that don't meet can't overlap: a cheap cut before the full test
    lo, hi = P.min(axis=1), P.max(axis=1)
    keep &= ((np.minimum(hi[pairs_i], hi[pairs_j]) - np.maximum(lo[pairs_i], lo[pairs_j])) > -eps).all(axis=1)
    pairs_i, pairs_j = pairs_i[keep], pairs_j[keep]
    # project each pair onto the plane that drops its normal's largest axis
    ax = np.argmax(np.abs(n[pairs_i]), axis=1)
    cols = np.array([[1, 2], [0, 2], [0, 1]])[ax]
    A = np.take_along_axis(P[pairs_i], cols[:, None, :], axis=2)
    B = np.take_along_axis(P[pairs_j], cols[:, None, :], axis=2)
    hit = _sat_overlap(A, B, 1e-3 if not exact else 1e-4)
    total, count, worst = 0.0, 0, []
    if not exact:
        ar = ln / 2
        for k in np.flatnonzero(hit):
            a = float(min(ar[pairs_i[k]], ar[pairs_j[k]]))
            total += a
            count += 1
            if len(worst) < limit:
                worst.append((int(pairs_i[k]), int(pairs_j[k]), a))
        worst.sort(key=lambda w: -w[2])
        return total, count, worst
    for k in np.flatnonzero(hit):
        Ak = [tuple(p) for p in A[k]]
        Bk = [tuple(p) for p in B[k]]
        if _signed(Ak) < 0:
            Ak.reverse()
        if _signed(Bk) < 0:
            Bk.reverse()
        area = _poly_area(_clip(Ak, Bk))
        # the projection shrinks areas by the normal's largest component
        area /= max(abs(n[pairs_i[k], ax[k]]), 1e-9)
        if area > min_area:
            total += area
            count += 1
            if len(worst) < limit:
                worst.append((int(pairs_i[k]), int(pairs_j[k]), area))
    worst.sort(key=lambda w: -w[2])
    return total, count, worst


def _signed(pts):
    s = 0.0
    for k in range(len(pts)):
        x0, y0 = pts[k]
        x1, y1 = pts[(k + 1) % len(pts)]
        s += x0 * y1 - x1 * y0
    return s


def texture(P, UV, M, skip=()):
    """Per-triangle (area, metres per tile, anisotropy), graphic materials skipped."""
    e1, e2 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
    area = np.linalg.norm(np.cross(e1, e2), axis=1) / 2
    # local 2D frame per triangle
    l1 = np.linalg.norm(e1, axis=1)
    ux = e1 / np.maximum(l1, 1e-12)[:, None]
    x2 = np.einsum("ij,ij->i", e2, ux)
    y2 = np.linalg.norm(e2 - x2[:, None] * ux, axis=1)
    du1, du2 = UV[:, 1] - UV[:, 0], UV[:, 2] - UV[:, 0]
    # J maps local (x, y) to uv: [du1 du2] = J [[l1, x2], [0, y2]]
    det = l1 * y2
    good = (det > 1e-12) & np.array([m not in skip for m in M])
    inv = np.zeros((len(P), 2, 2))
    inv[good, 0, 0] = 1 / l1[good]
    inv[good, 0, 1] = -x2[good] / det[good]
    inv[good, 1, 1] = 1 / y2[good]
    D = np.stack([du1, du2], axis=2)  # (N, 2 uv, 2 edges)
    J = D @ inv
    sv = np.linalg.svd(J, compute_uv=False)  # tiles per metre along two axes
    smax, smin = sv[:, 0], sv[:, 1]
    aniso = np.where(smin > 1e-9, smax / np.maximum(smin, 1e-12), 1e9)
    mpt = 1.0 / np.maximum(np.sqrt(np.maximum(smax * smin, 0)), 1e-9)  # metres per tile
    return area, mpt, aniso, good


def _wpct(x, w, q):
    o = np.argsort(x)
    c = np.cumsum(w[o])
    if c[-1] <= 0:
        return float("nan")
    return float(x[o][min(np.searchsorted(c, q * c[-1]), len(o) - 1)])


def _texture_stats(area, mpt, an, good, M, skip, aniso=ANISO, coarse=COARSE):
    """(stretch share, coarse share, spread) of a mesh's texture: see check()."""
    ga = area * good
    gsum = float(ga.sum()) or 1.0
    stretch = float(ga[an > aniso].sum()) / gsum
    big = np.sqrt(area * 2) > 0.75  # a stretched tile only shows on a face this big
    coarse_f = float(ga[(mpt > coarse) & big].sum()) / gsum
    spreads, wsum = 0.0, 0.0
    mats = np.array(M, dtype=object)
    for m in set(M) - set(skip):
        sel = good & (mats == m)
        w = area[sel]
        if w.sum() <= 0 or sel.sum() < 3:
            continue
        lo, hi = _wpct(mpt[sel], w, 0.1), _wpct(mpt[sel], w, 0.9)
        spreads += math.log2(max(hi, 1e-9) / max(lo, 1e-9)) * w.sum()
        wsum += w.sum()
    return stretch, coarse_f, (spreads / wsum if wsum else 0.0)


def texture_penalty(P, UV, M, skip=(), weight=None):
    """The points score() takes off for smeared, uneven and coarse texture (not z-fighting).
    `weight` counts each triangle that many times (a mesh shared by several parts)."""
    area, mpt, an, good = texture(P, UV, M, skip)
    if weight is not None:
        area = area * weight
    st, co, sp = _texture_stats(area, mpt, an, good, M, skip)
    return min(25.0, 60.0 * st) + min(20.0, 6.0 * max(0.0, sp - 0.5)) + min(15.0, 30.0 * co)


def check(model, layout=None, eps=EPS, aniso=ANISO, coarse=COARSE):
    arr = _arrays(model)
    if arr is None:
        return {"tris": 0, "score": 0}
    P, UV, M = arr
    lay = atlas.layout(layout or getattr(model, "meta", {}).get("atlas", "rts"))
    skip = set(lay.graphic) | set(lay.unlit)
    za, zp, worst = zfight(P, eps)
    area, mpt, an, good = texture(P, UV, M, skip)
    surf = float(area.sum()) or 1.0
    stretch, coarse_f, spread = _texture_stats(area, mpt, an, good, M, skip, aniso, coarse)
    rep = {"tris": len(M), "materials": len(set(M)), "surface": surf, "zfight": za, "zpairs": zp,
           "zfight_frac": za / surf, "stretch_frac": stretch, "coarse_frac": coarse_f, "spread": spread,
           "worst": [(M[i], M[j], a, P[i].mean(axis=0).round(3).tolist()) for i, j, a in worst[:8]]}
    rep["score"] = score(rep)
    return rep


def score(r):
    """100 minus penalties: z-fighting weighs most, then smeared texture,
    uneven texel scale and coarse tiles."""
    s = 100.0
    s -= min(40.0, 400.0 * r["zfight_frac"] + 2.0 * min(r["zpairs"], 10))
    s -= min(25.0, 60.0 * r["stretch_frac"])
    s -= min(20.0, 6.0 * max(0.0, r["spread"] - 0.5))
    s -= min(15.0, 30.0 * r["coarse_frac"])
    return round(max(0.0, s), 1)


def kit_report(kit, seed=1, variants=None, progress=None):
    """[(asset id, variant, report)] for every variant of every asset in `kit`."""
    from . import registry
    rows = []
    for asset in registry.assets(kit=kit):
        for v in (variants or asset.variants):
            if v not in asset.variants:
                continue
            try:
                model = asset.build(v, seed)
            except Exception as exc:  # pragma: no cover - reported, not raised
                rows.append((asset.id, v, {"error": repr(exc), "score": 0}))
                continue
            rows.append((asset.id, v, check(model, asset.layout)))
            if progress:
                progress(asset.id, v, rows[-1][2])
    return rows


def summary(rows):
    """Per-kit means of the report fields."""
    keys = ["score", "tris", "zfight_frac", "zpairs", "stretch_frac", "coarse_frac", "spread"]
    ok = [r for _, _, r in rows if "error" not in r and r.get("tris")]
    if not ok:
        return {}
    out = {k: sum(r[k] for r in ok) / len(ok) for k in keys}
    out["n"] = len(ok)
    out["errors"] = len(rows) - len(ok)
    return out


LIFT = 0.003  # metres a smaller overlapping patch is moved off the face it lies in


def _patches(tris, P=None, only=None):
    """Patch id per triangle: triangles of one material in one plane joined
    edge to edge. With `only` (triangle indices), just the planes those lie
    in are joined up; every other triangle is a patch of its own."""
    if not tris:
        return []
    if P is None:
        P = np.array([t[:3] for t in tris], dtype=float)
    parent = list(range(len(tris)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    ln = np.linalg.norm(n, axis=1)
    ok = ln >= 1e-12
    n = n / np.maximum(ln, 1e-12)[:, None]
    nk = np.round(n * 40).astype(np.int64)
    dk = np.round(np.einsum("ij,ij->i", n, P[:, 0]) / EPS).astype(np.int64)
    code = ((nk[:, 0] + 64) * 128 + nk[:, 1] + 64) * 128 + nk[:, 2] + 64
    code = code * (1 << 36) + dk
    idx = np.flatnonzero(ok)
    if only is not None:
        want = np.unique(code[list(only)])
        idx = idx[np.isin(code[idx], want)]
    Q = np.round(P[idx], 5).tolist()
    codes = code[idx].tolist()
    seen = {}
    for i, q3, c in zip(idx.tolist(), Q, codes):
        plane = (tris[i][6], c)
        q = [tuple(v) for v in q3]
        for e in ((q[0], q[1]), (q[1], q[2]), (q[2], q[0])):
            k = (plane, min(e), max(e))
            if k in seen:
                ra, rb = find(i), find(seen[k])
                if ra != rb:
                    parent[ra] = rb
            else:
                seen[k] = i
    return [find(i) for i in range(len(tris))]


def resolve(model, max_tris=40000, lift=LIFT):
    """Part by part, where two faces lie in one plane facing the same way and
    overlap, move the smaller patch `lift` off the other: outward, or into the
    body when it faces down (so nothing drops through the ground). Done in
    each part's own space, so every pose of the model gets the same fix.
    Overlaps between parts are fixed too, in models up to `max_tris`
    (bigger ones are fixed where they are built).
    Returns how many patches moved."""
    if np is None or not hasattr(model, "parts"):
        return 0
    across = model.triangle_count() <= max_tris
    parts = [p for p in model.parts.values() if len(p.mesh.tris) >= 2]
    if not parts:
        return 0
    # every part at once, each set far apart along x so no two parts can
    # pair up: one search instead of one per part
    sizes = [len(p.mesh.tris) for p in parts]
    starts = np.cumsum([0] + sizes)
    local = np.array([t[:3] for p in parts for t in p.mesh.tris], dtype=float)
    span = float(np.abs(local).max()) * 2 + 10.0
    allP = local.copy()
    allP[:, :, 0] += np.repeat(np.arange(len(parts)) * span, sizes)[:, None]
    _, count, pairs = zfight(allP, limit=10 ** 7, exact=False)
    by_part = {}
    for i, j, ar in pairs:
        k = int(np.searchsorted(starts, i, side="right")) - 1
        by_part.setdefault(k, []).append((i - starts[k], j - starts[k], ar))
    moved = 0
    for k, local_pairs in by_part.items():
        moved += _fix_part(parts[k], local[starts[k]:starts[k + 1]], local_pairs, lift)
    if not across or len(parts) < 2:
        return moved
    if moved:   # some faces moved: read the parts again
        local = np.array([t[:3] for p in parts for t in p.mesh.tris], dtype=float)
    return moved + _resolve_across(model, lift, parts, local, starts)


def _fix_part(part, P, pairs, lift):
    """Move patches of one part apart, given its overlapping pairs (local)."""
    tris = part.mesh.tris
    patch = _patches(tris, P, {i for ij in pairs for i in ij[:2]})
    e1, e2 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
    cr = np.cross(e1, e2)
    area = np.linalg.norm(cr, axis=1) / 2
    normal = cr / np.maximum(area * 2, 1e-12)[:, None]
    size = {}
    for i, pid in enumerate(patch):
        size[pid] = size.get(pid, 0.0) + area[i]
    shift = {}
    for i, j, _ in pairs:
        pi, pj = patch[i], patch[j]
        if pi == pj:
            # one surface folded onto itself (two sweeps from one edge):
            # lift the smaller triangle on its own, a step too small to see
            k = i if (area[i], i) < (area[j], j) else j
            if ("t", k) not in shift:
                n = normal[k]
                patch[k] = ("t", k)
                size[patch[k]] = area[k]
                shift[patch[k]] = n * (-lift if n[1] < -0.7 else lift)
            continue
        if pi in shift or pj in shift:
            continue
        k = i if (size[pi], i) < (size[pj], j) else j
        n = normal[k]
        shift[patch[k]] = n * (-lift if n[1] < -0.7 else lift)
    if not shift:
        return 0
    out = []
    for i, t in enumerate(tris):
        v = shift.get(patch[i])
        if v is None:
            out.append(t)
        else:
            out.append(tuple(tuple(float(c) for c in P[i, q] + v) for q in range(3)) + tuple(t[3:]))
    part.mesh.tris = out
    return len(shift)


def _resolve_across(model, lift, parts, local, starts):
    """The same fix for overlaps between two parts, found in the rest pose:
    the smaller patch moves along its world normal, turned back into its own
    part's space, so the step stays a rigid 3 mm nudge whatever the pose."""
    byname = {id(p): n for n, p in model.parts.items()}
    names = [byname[id(p)] for p in parts]
    rots, world, owner, local_i = {}, [], [], []
    for k, n in enumerate(names):
        m = np.array(model.world_matrix(n), dtype=float)
        rots[n] = m[:3, :3]
        L = local[starts[k]:starts[k + 1]]
        world.append(L @ m[:3, :3].T + m[:3, 3])
        owner += [n] * len(L)
        local_i += range(len(L))
    P = np.concatenate(world)
    _, count, pairs = zfight(P, limit=10 ** 7, exact=False)
    if not count:
        return 0
    pairs = [(i, j) for i, j, _ in pairs if owner[i] != owner[j]]
    if not pairs:
        return 0
    involved = {owner[i] for ij in pairs for i in ij}
    mine = {}
    for i, j in pairs:
        mine.setdefault(owner[i], set()).add(local_i[i])
        mine.setdefault(owner[j], set()).add(local_i[j])
    patches = {n: _patches(model.parts[n].mesh.tris, local[starts[k]:starts[k + 1]], mine[n]) if n in involved
               else None for k, n in enumerate(names)}
    e1, e2 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
    cr = np.cross(e1, e2)
    area = np.linalg.norm(cr, axis=1) / 2
    normal = cr / np.maximum(area * 2, 1e-12)[:, None]
    size = {}
    for k, n in enumerate(names):
        if patches[n] is None:
            continue
        for i, pid in zip(range(starts[k], starts[k + 1]), patches[n]):
            size[(n, pid)] = size.get((n, pid), 0.0) + area[i]
    shift = {}
    for i, j in pairs:
        ki = (owner[i], patches[owner[i]][local_i[i]])
        kj = (owner[j], patches[owner[j]][local_i[j]])
        if ki in shift or kj in shift:
            continue
        k, key = (i, ki) if (size[ki], i) < (size[kj], j) else (j, kj)
        n = normal[k]
        shift[key] = rots[key[0]].T @ (n * (-lift if n[1] < -0.7 else lift))
    for name in {k[0] for k in shift}:
        part = model.parts[name]
        pid = patches[name]
        out = []
        for i, t in enumerate(part.mesh.tris):
            v = shift.get((name, pid[i]))
            if v is None:
                out.append(t)
            else:
                out.append(tuple(tuple(float(c) + float(dv) for c, dv in zip(p, v)) for p in t[:3]) + tuple(t[3:]))
        part.mesh.tris = out
    return len(shift)


# --------------------------------------------------------------------------- lettering

def _text_problems(e):
    """What is wrong with one logged string or block of small print (procibattle.lettering rules)."""
    from . import lettering, ui
    out = []
    n = e["tile"]
    k = lettering.TILE / n          # sizes are judged at the tile size games use
    if e["under"] is not None:
        c = lettering.contrast(e["colour"], e["under"])
    else:
        c = 21.0
    if e["kind"] == "pseudo":
        if e["line_px"] * k < 1:
            out.append(f"small print {e['line_px'] * k:.1f} px")
        if c < lettering.PSEUDO_CONTRAST:
            out.append(f"contrast {c:.1f}")
        if e["words"] < e["lines"]:
            out.append("empty lines")
        return out
    s = e["text"]
    cap = e["cap_px"] * k
    if cap < lettering.READABLE_PX:
        out.append(f"{cap:.0f} px tall")
    if c < lettering.MIN_CONTRAST:
        out.append(f"contrast {c:.1f}")
    if e["clipped"]:
        out.append("clipped")
    if e.get("crowd", 0.0) > lettering.MAX_CROWD:
        out.append("crowded")
    missing = sorted({ch for ch in s.upper() if ch not in ui.FONT_CHARS})
    if missing:
        out.append("no glyph for " + "".join(missing))
    if s != s.upper():
        out.append("lower case")
    kind = lettering.classify(s)
    if kind == "jumble":
        out.append("jumble")
    b = lettering.blocked(s)
    if b:
        out.append(f"blocked word {b}")
    for brit, us in lettering.SPELLINGS.items():
        if us in s.upper().split():
            out.append(f"{us} (write {brit})")
    return out


def _overlaps(entries):
    """Pairs of strings in one tile whose boxes overlap."""
    boxes = [(i, e["box"]) for i, e in enumerate(entries) if e["kind"] == "text"]
    hit = set()
    for a in range(len(boxes)):
        for b in range(a + 1, len(boxes)):
            (i, (x0, y0, w0, h0)), (j, (x1, y1, w1, h1)) = boxes[a], boxes[b]
            if x0 < x1 + w1 and x1 < x0 + w0 and y0 < y1 + h1 and y1 < y0 + h0:
                hit.update((i, j))
    return hit


def text_report(tile=None, seed=0, materials=None):
    """Every string and block of small print the atlas painters draw, with its problems:

        rows = audit.text_report()        # [{layout, material, kind, text, px, contrast, problems}]
        python -m procibattle audit text  # the same, problems first

    tile: the tile size to paint at (default lettering.TILE, 64 px); sizes are judged as if at 64."""
    from . import atlas, lettering, texgen, urbantex
    tile = tile or lettering.TILE
    rows, done = [], set()
    for lay in atlas.LAYOUTS.values():
        if lay.name == "rts":
            continue
        for name in lay.slots:
            if name in done or (materials and name not in materials):
                continue
            done.add(name)
            painter = texgen.painter_for(name)
            if painter is None:
                continue
            with urbantex.text_log() as log:
                painter(tile, texgen._rng("atlas", lay.name, seed, name))
            over = _overlaps(log)
            for i, e in enumerate(log):
                problems = _text_problems(e) + (["overlaps other text"] if i in over else [])
                c = lettering.contrast(e["colour"], e["under"]) if e["under"] is not None else 21.0
                rows.append({"layout": lay.name, "material": name, "kind": e["kind"],
                             "text": e.get("text", f"{e.get('lines')} lines"),
                             "px": (e["cap_px"] if e["kind"] == "text" else e["line_px"]) * lettering.TILE / tile,
                             "contrast": round(float(c), 2), "problems": problems})
    return rows
