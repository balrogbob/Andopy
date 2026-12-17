"""Voxel output: any model as voxels, written as MagicaVoxel .vox or as a
voxel-faced .glb.

    from procibattle import registry, texgen, voxel
    model = registry.build("construction/machine", "excavator")
    img = texgen.atlas_image(tile=64, layout=model.meta["atlas"])
    vox = voxel.voxelize(model, img, vpm=32)          # 32 voxels per metre
    voxel.write_vox(vox, "excavator.vox")
    vmodel, palette_png = voxel.voxel_model(model, img)  # parts and clips kept
    mesh.export_glb(vmodel, "excavator_vox.glb", texture_png=palette_png)

How it works: every triangle is sampled at under half a voxel's spacing; each
sample takes the atlas colour under it (see-through texels of cutout
materials leave no voxel) and lands in the voxel that holds it, nudged a hair
inside the surface, so a 1 m box is exactly `vpm` voxels across. Voxel colour
is the mean of its samples. Everything is sparse (sorted int64 keys), so a
50 m crane at 32 voxels per metre costs memory for its surface only.

fill: surfaces are shells. "thin" (the default) also fills enclosed cavities
no deeper than `thin` metres along some axis, so walls, slabs, panels and
tubes come out solid while rooms and cabs stay hollow. "solid" fills every
voxel enclosed along all three axes; "shell" fills nothing. Enclosure is
tested along the axes, not by flood fill.

Palette: 255 colours, in fixed ranges so a renderer can read the material
from the index: 1-223 diffuse, 224-239 emissive (the layout's unlit
materials: lamps, neon, glow), 240-255 glass. The .vox gets MATL chunks for
the emissive and glass entries.

Axes: models are +Y up, facing +Z; .vox is Z up, so (x, y, z) -> (x, -z, y),
and a model faces -Y in MagicaVoxel. A .vox model holds at most 256 voxels a
side, so bigger assets are split into chunks placed by the scene graph.
"""

import struct

import numpy as np

from . import atlas as atlas_mod

DIFFUSE, EMISSIVE, GLASS = 0, 1, 2
RANGES = {DIFFUSE: (1, 224), EMISSIVE: (224, 240), GLASS: (240, 256)}  # palette index [lo, hi)
GLASS_MATERIALS = {"glass", "office_glass"}
CHUNK = 256
_OFF = 1 << 19      # coordinate offset, so packed keys are non-negative
_B = 20             # bits per packed coordinate: 60-bit keys leave room for a face index
_MASK = (1 << _B) - 1


class Voxels:
    """Voxelized objects sharing one palette.

    objects: list of (name, ijk, index): ijk (N, 3) int32 voxel coordinates in
             model axes (x, y up, z; voxel ijk spans ijk/vpm .. (ijk+1)/vpm
             metres), index (N,) uint8 palette indices
    palette: (256, 4) uint8 RGBA, entry 0 unused (empty)
    """

    def __init__(self, objects, palette, vpm, name="model"):
        self.objects, self.palette, self.vpm, self.name = objects, palette, vpm, name

    def count(self):
        return sum(len(o[1]) for o in self.objects)

    def bounds(self):
        """(min ijk, max ijk) over every object."""
        allijk = np.concatenate([o[1] for o in self.objects if len(o[1])])
        return allijk.min(0), allijk.max(0)

    def material(self, index):
        """DIFFUSE, EMISSIVE or GLASS for a palette index."""
        return next(k for k, (lo, hi) in RANGES.items() if lo <= index < hi)


# --------------------------------------------------------------------------- packing

def _pack(ijk):
    o = ijk.astype(np.int64) + _OFF
    return (o[:, 0] << (2 * _B)) | (o[:, 1] << _B) | o[:, 2]


def _unpack(keys):
    return np.stack([(keys >> (2 * _B)) & _MASK, (keys >> _B) & _MASK, keys & _MASK], 1).astype(np.int64) - _OFF


# --------------------------------------------------------------------------- surface sampling

def _triangles(mesh, matrix, layout):
    """(P (T,3,3) positions, UV (T,3,2) atlas uvs, C (T,) material class)."""
    tris = mesh.tris
    if not tris:
        return np.zeros((0, 3, 3)), np.zeros((0, 3, 2)), np.zeros(0, np.int8)
    P = np.array([t[:3] for t in tris], dtype=np.float64)
    if matrix is not None:
        M = np.array(matrix, dtype=np.float64)
        P = P @ M[:3, :3].T + M[:3, 3]
    UV = np.array([[layout.to_atlas(t[6], *t[3 + k]) for k in range(3)] for t in tris], dtype=np.float64)
    C = np.array([EMISSIVE if t[6] in layout.unlit else GLASS if t[6] in GLASS_MATERIALS else DIFFUSE
                  for t in tris], dtype=np.int8)
    return P, UV, C


_LAYER = 0.25  # voxels: samples this far under the outermost surface facing the same way are hidden by it


def _outermost(key2, level, *vals):
    """Group rows by key2 and keep those within _LAYER of the group's highest
    level; returns (unique key2, group level, summed vals...)."""
    u, inv = np.unique(key2, return_inverse=True)
    top = np.full(len(u), -np.inf)
    np.maximum.at(top, inv, level)
    k = level >= top[inv] - _LAYER
    return (u, top) + tuple(np.bincount(inv[k], v[k], len(u)) for v in vals)


def _surface(P, UV, C, image, vpm, max_samples=6_000_000):
    """Sample triangles into voxels. Returns (voxel keys sorted unique, face
    table) where the face table holds, per voxel and face direction the
    samples look out of, the summed colour, sample count and class counts of
    the outermost surface facing that way (a window pane 1 cm in front of a
    wall hides the wall). Voxels whose samples are mostly see-through
    (cutout texels) are dropped."""
    empty = (np.zeros(0, np.int64), {k: np.zeros(0) for k in ("key", "face", "rgb", "n", "cls")})
    if not len(P):
        return empty
    H, W = image.shape[:2]
    has_alpha = image.shape[2] == 4
    h = 0.4 / vpm                                       # sample spacing, under half a voxel
    # start each triangle at an end of its shortest edge, so slivers stay cheap
    L = np.stack([np.linalg.norm(P[:, 1] - P[:, 2], axis=1), np.linalg.norm(P[:, 2] - P[:, 0], axis=1),
                  np.linalg.norm(P[:, 0] - P[:, 1], axis=1)], 1)
    k = L.argmin(1)                                     # vertex opposite the shortest edge
    ia, ib = (k + 1) % 3, (k + 2) % 3
    rows = np.arange(len(P))
    A, B, Cv = P[rows, ia], P[rows, ib], P[rows, k]
    UA, UB, UC = UV[rows, ia], UV[rows, ib], UV[rows, k]
    n = np.cross(B - A, Cv - A)
    nn = np.linalg.norm(n, axis=1)
    keep = nn > 1e-12
    n[keep] /= nn[keep, None]
    nb = np.maximum(np.ceil(np.linalg.norm(B - A, axis=1) / h), 1).astype(np.int64)
    nc = np.maximum(np.ceil(np.linalg.norm(Cv - A, axis=1) / h), 1).astype(np.int64)
    per = (nb + 1) * (nc + 1)
    centroid = (A + B + Cv) / 3.0

    counts, rows = [], []
    start = 0
    csum = np.cumsum(per)
    while start < len(P):
        stop = int(np.searchsorted(csum, (csum[start - 1] if start else 0) + max_samples, "right"))
        stop = max(stop, start + 1)
        sl = slice(start, stop)
        cnt = per[sl]
        tri = np.repeat(np.arange(start, stop), cnt)
        local = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        ncol = nc[tri] + 1
        s = (local // ncol) / nb[tri]
        t = (local % ncol) / nc[tri]
        over = s + t > 1.0
        st = s + t
        s = np.where(over, s / np.where(over, st, 1.0), s)   # points past the far edge land on it
        t = np.where(over, t / np.where(over, st, 1.0), t)
        p = A[tri] + s[:, None] * (B[tri] - A[tri]) + t[:, None] * (Cv[tri] - A[tri])
        uv = UA[tri] + s[:, None] * (UB[tri] - UA[tri]) + t[:, None] * (UC[tri] - UA[tri])
        px = np.clip((uv[:, 0] * W).astype(np.int64), 0, W - 1)
        py = np.clip((uv[:, 1] * H).astype(np.int64), 0, H - 1)
        texel = image[py, px]
        opaque = texel[:, 3] >= 128 if has_alpha else np.ones(len(texel), bool)
        # a hair inside the surface: a face on a voxel boundary belongs to the solid behind it,
        # and a hair toward the triangle's middle, so edges shared with the next face stay in this voxel
        pv = p * vpm
        d = centroid[tri] * vpm - pv
        dl = np.linalg.norm(d, axis=1)
        pv += d * (np.minimum(dl, 1e-3) / np.maximum(dl, 1e-9))[:, None]
        nt = n[tri]
        keys = _pack(np.floor(pv - nt * 1e-3).astype(np.int64))
        uk, inv = np.unique(keys, return_inverse=True)
        counts.append((uk, np.bincount(inv, minlength=len(uk)), np.bincount(inv, opaque, len(uk))))
        ax = np.abs(nt).argmax(1)
        neg = nt[np.arange(len(nt)), ax] < 0
        face = 2 * ax + neg                             # the voxel face the sample looks out of
        level = np.where(neg, -1.0, 1.0) * pv[np.arange(len(pv)), ax]
        o = opaque
        cl = C[tri][o]
        rows.append(_outermost(keys[o] * 8 + face[o], level[o], texel[o, 0].astype(np.float64),
                               texel[o, 1].astype(np.float64), texel[o, 2].astype(np.float64),
                               np.ones(o.sum()), (cl == 0) * 1.0, (cl == 1) * 1.0, (cl == 2) * 1.0))
        start = stop
    ck, inv = np.unique(np.concatenate([c[0] for c in counts]), return_inverse=True)
    total = np.bincount(inv, np.concatenate([c[1] for c in counts]), len(ck))
    opq = np.bincount(inv, np.concatenate([c[2] for c in counts]), len(ck))
    keep = (opq > 0) & (opq >= 0.4 * total)              # cutouts: mostly see-through voxels go
    vkeys = ck[keep]
    if not len(vkeys):
        return empty
    cols = [np.concatenate([r[i] for r in rows]) for i in range(len(rows[0]))]
    key2, _, r, g, b, nn, c0, c1, c2 = _outermost(*cols)
    vk = key2 >> 3
    pos = np.minimum(np.searchsorted(vkeys, vk), len(vkeys) - 1)
    m = vkeys[pos] == vk
    table = {"key": vk[m], "face": (key2 & 7)[m], "rgb": np.stack([r, g, b], 1)[m], "n": nn[m],
             "cls": np.stack([c0, c1, c2], 1)[m]}
    return vkeys, table


def _colour(skeys, table, all_keys):
    """Mean colour and class of surface voxels, from the samples facing their
    open sides (so a thin wall's inside face does not tint its outside)."""
    steps = np.array([1 << (2 * _B), 1 << _B, 1], np.int64)
    axis, neg = table["face"] // 2, table["face"] % 2
    nk = table["key"] + np.where(neg == 1, -1, 1) * steps[axis]
    pos = np.minimum(np.searchsorted(all_keys, nk), len(all_keys) - 1)
    open_ = (all_keys[pos] != nk).astype(np.float64)
    vi = np.searchsorted(skeys, table["key"])
    N = len(skeys)

    def acc(w):
        rgb = np.stack([np.bincount(vi, table["rgb"][:, c] * w, N) for c in range(3)], 1)
        return rgb, np.bincount(vi, table["n"] * w, N)

    rgb, cnt = acc(open_)
    all_rgb, all_cnt = acc(np.ones(len(vi)))
    none = cnt == 0                                     # buried, or only samples facing closed sides
    rgb[none], cnt[none] = all_rgb[none], all_cnt[none]
    cls = np.stack([np.bincount(vi, table["cls"][:, c], N) for c in range(3)], 1)
    return rgb / np.maximum(cnt, 1e-9)[:, None], cls.argmax(1).astype(np.int8)


# --------------------------------------------------------------------------- filling

def _axis_keys(ijk_off, axis):
    """Keys sorting voxels by line along `axis` (the other two coordinates), then by position on it."""
    a, b = [x for x in range(3) if x != axis]
    line = (ijk_off[:, a] << _B) | ijk_off[:, b]
    return (line << _B) | ijk_off[:, axis]


def _enclosed(sorted_keys, query):
    """For query keys (not in the set): is there a set voxel before and after on the same line?"""
    pos = np.searchsorted(sorted_keys, query)
    n = len(sorted_keys)
    line = query >> _B
    before = (pos > 0) & ((sorted_keys[np.maximum(pos - 1, 0)] >> _B) == line)
    after = (pos < n) & ((sorted_keys[np.minimum(pos, n - 1)] >> _B) == line)
    return before & after


def _fill(keys, mode, depth):
    """Interior voxels: (keys, source surface voxel index for colour)."""
    if mode == "shell" or len(keys) < 2:
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    if mode not in ("thin", "solid"):
        raise ValueError(f"fill must be shell, thin or solid, not {mode!r}")
    ijk = _unpack(keys) + _OFF
    sorted_by = []
    for axis in range(3):
        ak = _axis_keys(ijk, axis)
        order = np.argsort(ak, kind="stable")
        sorted_by.append((ak[order], order))
    found_k, found_src, found_gap = [], [], []
    for axis in (range(1) if mode == "solid" else range(3)):
        sk, order = sorted_by[axis]
        same = (sk[1:] >> _B) == (sk[:-1] >> _B)
        gap = sk[1:] - sk[:-1] - 1
        sel = same & (gap > 0)
        if mode == "thin":
            sel &= gap <= depth
        idx = np.nonzero(sel)[0]
        if not len(idx):
            continue
        lens = gap[idx]
        total = int(lens.sum())
        step = np.arange(total) - np.repeat(np.cumsum(lens) - lens, lens) + 1
        ck = np.repeat(sk[idx], lens) + step            # axis-ordered keys of the run voxels
        src = np.repeat(order[idx], lens)               # the surface voxel below the run gives the colour
        g = np.repeat(lens, lens)
        a, b = [x for x in range(3) if x != axis]
        cijk = np.empty((total, 3), np.int64)
        cijk[:, axis] = ck & _MASK
        cijk[:, a] = (ck >> (2 * _B)) & _MASK
        cijk[:, b] = (ck >> _B) & _MASK
        ok = np.ones(total, bool)
        for other in range(3):
            if other != axis:
                ok &= _enclosed(sorted_by[other][0], _axis_keys(cijk, other))
        found_k.append(_pack(cijk[ok] - _OFF))
        found_src.append(src[ok])
        found_gap.append(g[ok])
    if not found_k:
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    fk, fs, fg = np.concatenate(found_k), np.concatenate(found_src), np.concatenate(found_gap)
    order = np.lexsort((fg, fk))                        # per voxel, the thinnest axis wins the colour
    fk, fs = fk[order], fs[order]
    first = np.ones(len(fk), bool)
    first[1:] = fk[1:] != fk[:-1]
    return fk[first], fs[first]


# --------------------------------------------------------------------------- palette

def _median_cut(cols, w, n):
    boxes = [np.arange(len(cols))]

    def sse(b):
        c, ww = cols[b], w[b]
        mean = (c * ww[:, None]).sum(0) / ww.sum()
        return float((ww * ((c - mean) ** 2).sum(1)).sum())

    scores = [sse(boxes[0])]
    while len(boxes) < n:
        best = int(np.argmax(scores))
        if scores[best] <= 0 or len(boxes[best]) < 2:
            break
        b = boxes.pop(best)
        scores.pop(best)
        c = cols[b]
        ch = int(np.argmax(c.max(0) - c.min(0)))
        o = b[np.argsort(c[:, ch], kind="stable")]
        cw = np.cumsum(w[o])
        cut = int(np.clip(np.searchsorted(cw, cw[-1] / 2), 1, len(o) - 1))
        for half in (o[:cut], o[cut:]):
            boxes.append(half)
            scores.append(sse(half) if len(half) > 1 else 0.0)
    return np.array([np.average(cols[b], axis=0, weights=w[b]) for b in boxes])


def _nearest(cols, centres):
    out = np.empty(len(cols), np.int64)
    for s in range(0, len(cols), 16384):
        d = ((cols[s:s + 16384, None, :] - centres[None]) ** 2).sum(2)
        out[s:s + 16384] = d.argmin(1)
    return out


def _quantize(rgb, cls):
    """Palette indices (N,) uint8 and the (256, 4) RGBA palette."""
    palette = np.zeros((256, 4), np.uint8)
    index = np.zeros(len(rgb), np.uint8)
    q = np.clip(np.round(rgb), 0, 255).astype(np.int64)
    for c, (lo, hi) in RANGES.items():
        sel = np.nonzero(cls == c)[0]
        if not len(sel):
            continue
        bins = (q[sel, 0] >> 3) << 10 | (q[sel, 1] >> 3) << 5 | (q[sel, 2] >> 3)
        ub, binv, bw = np.unique(bins, return_inverse=True, return_counts=True)
        bcol = np.stack([np.bincount(binv, rgb[sel, k], len(ub)) for k in range(3)], 1) / bw[:, None]
        centres = _median_cut(bcol, bw.astype(np.float64), hi - lo)
        for _ in range(4):                              # a few k-means rounds
            lab = _nearest(bcol, centres)
            for j in range(len(centres)):
                m = lab == j
                if m.any():
                    centres[j] = np.average(bcol[m], axis=0, weights=bw[m])
        lab = _nearest(bcol, centres)
        palette[lo:lo + len(centres), :3] = np.clip(np.round(centres), 0, 255)
        palette[lo:lo + len(centres), 3] = 255
        index[sel] = lo + lab[binv]
    return index, palette


# --------------------------------------------------------------------------- voxelize

def _raw(model, image, vpm, fill, thin, parts, local):
    """[(object name, keys, rgb, class)] before the palette is chosen."""
    layout = atlas_mod.layout(model)
    if local:
        parts = True
    groups = []
    if parts:
        for name, part in model.parts.items():
            groups.append((name, [(part.mesh, None if local else model.world_matrix(name))]))
    else:
        groups.append((model.name, [(p.mesh, model.world_matrix(n)) for n, p in model.parts.items()]))
    depth = max(int(round(thin * vpm)), 1)
    raw = []
    for name, items in groups:
        tri = [_triangles(m, mat, layout) for m, mat in items]
        P = np.concatenate([t[0] for t in tri])
        UV = np.concatenate([t[1] for t in tri])
        C = np.concatenate([t[2] for t in tri])
        keys, table = _surface(P, UV, C, image, vpm)
        if not len(keys):
            raw.append((name, keys, np.zeros((0, 3)), np.zeros(0, np.int8)))
            continue
        fk, src = _fill(keys, fill, depth)
        all_keys = np.sort(np.concatenate([keys, fk]))
        rgb, cls = _colour(keys, table, all_keys)
        if len(fk):
            order = np.argsort(np.concatenate([keys, fk]), kind="stable")
            rgb = np.concatenate([rgb, rgb[src]])[order]
            cls = np.concatenate([cls, cls[src]])[order]
            keys = all_keys
        raw.append((name, keys, rgb, cls))
    return raw


def voxelize_frames(models, image, vpm=32, fill="thin", thin=0.5, parts=False, local=False):
    """voxelize() for several models (the frames of a clip, or a set of
    assets) with one shared palette. Returns a list of Voxels."""
    raws = [_raw(m, image, vpm, fill, thin, parts, local) for m in models]
    flat = [r for raw in raws for r in raw]
    all_rgb = np.concatenate([r[2] for r in flat]) if flat else np.zeros((0, 3))
    all_cls = np.concatenate([r[3] for r in flat]) if flat else np.zeros(0, np.int8)
    index, palette = _quantize(all_rgb, all_cls)
    out, at = [], 0
    for model, raw in zip(models, raws):
        objects = []
        for name, keys, _, _ in raw:
            objects.append((name, _unpack(keys).astype(np.int32), index[at:at + len(keys)]))
            at += len(keys)
        out.append(Voxels(objects, palette, vpm, model.name))
    return out


def voxelize(model, image, vpm=32, fill="thin", thin=0.5, parts=False, local=False):
    """Voxels of `model` coloured from its atlas `image` (texgen.atlas_image,
    any style). fill: shell, thin or solid (see the module doc); thin: the
    deepest cavity "thin" fills, in metres. parts: one object per part
    instead of one for the model; local: each part in its own frame (for a
    voxel .glb that keeps the part hierarchy and animations) instead of posed
    in model space."""
    return voxelize_frames([model], image, vpm, fill, thin, parts, local)[0]


# --------------------------------------------------------------------------- .vox

def _chunk(cid, content=b"", children=b""):
    return cid + struct.pack("<ii", len(content), len(children)) + content + children


def _string(s):
    b = s.encode("utf-8")
    return struct.pack("<i", len(b)) + b


def _dict(d):
    return struct.pack("<i", len(d)) + b"".join(_string(k) + _string(str(v)) for k, v in d.items())


def _to_vox_axes(ijk):
    """Model axes (x, y up, z) to .vox axes (x, y, z up): (x, -z - 1, y)."""
    return np.stack([ijk[:, 0], -ijk[:, 2] - 1, ijk[:, 1]], 1)


def vox_bytes(vox):
    """The .vox file (version 200, with a scene graph) as bytes."""
    models, shapes = [], []                             # shapes: (object index, translation)
    for oi, (name, ijk, idx) in enumerate(vox.objects):
        if not len(ijk):
            continue
        v = _to_vox_axes(ijk.astype(np.int64))
        cell = np.floor_divide(v - v.min(0), CHUNK)
        ckey = (cell[:, 0] << 40) | (cell[:, 1] << 20) | cell[:, 2]
        order = np.argsort(ckey, kind="stable")
        ckey, v, idx = ckey[order], v[order], idx[order]
        bounds = np.nonzero(np.diff(ckey))[0] + 1
        for s, e in zip(np.r_[0, bounds], np.r_[bounds, len(ckey)]):
            cv = v[s:e]
            lo = cv.min(0)
            size = cv.max(0) - lo + 1
            local = (cv - lo).astype(np.uint8)
            data = np.concatenate([local, idx[s:e, None].astype(np.uint8)], 1)
            models.append(_chunk(b"SIZE", struct.pack("<iii", *size.tolist()))
                          + _chunk(b"XYZI", struct.pack("<i", len(data)) + data.tobytes()))
            shapes.append((oi, lo + size // 2))         # a model is centred on its translation
    scene = []
    nid = [0]

    def new_id():
        nid[0] += 1
        return nid[0]

    # root transform 0 -> group 1 -> one transform + group per object -> transform + shape per chunk
    root_group = new_id()
    obj_nodes = []
    for oi, (name, _, _) in enumerate(vox.objects):
        mine = [(k, t) for k, (o, t) in enumerate(shapes) if o == oi]
        if not mine:
            continue
        t_id, g_id = new_id(), new_id()
        kids = []
        for model_id, t in mine:
            ct, cs = new_id(), new_id()
            scene.append(_chunk(b"nTRN", struct.pack("<i", ct) + _dict({}) + struct.pack("<iiii", cs, -1, 0, 1)
                                + _dict({"_t": f"{int(t[0])} {int(t[1])} {int(t[2])}"})))
            scene.append(_chunk(b"nSHP", struct.pack("<i", cs) + _dict({}) + struct.pack("<ii", 1, model_id)
                                + _dict({})))
            kids.append(ct)
        scene.append(_chunk(b"nTRN", struct.pack("<i", t_id) + _dict({"_name": name})
                            + struct.pack("<iiii", g_id, -1, 0, 1) + _dict({})))
        scene.append(_chunk(b"nGRP", struct.pack("<i", g_id) + _dict({}) + struct.pack("<i", len(kids))
                            + b"".join(struct.pack("<i", k) for k in kids)))
        obj_nodes.append(t_id)
    head = [_chunk(b"nTRN", struct.pack("<i", 0) + _dict({}) + struct.pack("<iiii", root_group, -1, -1, 1)
                   + _dict({})),
            _chunk(b"nGRP", struct.pack("<i", root_group) + _dict({}) + struct.pack("<i", len(obj_nodes))
                   + b"".join(struct.pack("<i", k) for k in obj_nodes))]
    layer = _chunk(b"LAYR", struct.pack("<i", 0) + _dict({"_name": "0"}) + struct.pack("<i", -1))
    rgba = _chunk(b"RGBA", vox.palette[1:].tobytes() + b"\x00\x00\x00\x00")   # entry i is index i + 1
    mats = []
    used = {int(i) for _, _, idx in vox.objects for i in np.unique(idx)}
    for i in sorted(used):
        kind = vox.material(i)
        if kind == EMISSIVE:
            props = {"_type": "_emit", "_weight": "1", "_emit": "1", "_flux": "1", "_ldr": "0"}
        elif kind == GLASS:
            props = {"_type": "_glass", "_weight": "1", "_alpha": "0.5", "_trans": "0.5", "_rough": "0.05",
                     "_ior": "0.5"}
        else:
            continue
        mats.append(_chunk(b"MATL", struct.pack("<i", i) + _dict(props)))
    body = b"".join(models) + b"".join(head) + b"".join(scene) + layer + rgba + b"".join(mats)
    return b"VOX " + struct.pack("<i", 200) + _chunk(b"MAIN", b"", body)


def write_vox(vox, path):
    with open(path, "wb") as f:
        f.write(vox_bytes(vox))
    return path


def read_vox(path):
    """A minimal reader (for tests and checks): (models [(size, xyzi uint8 (N,4))],
    palette (256, 4) with entry 0 empty, chunk ids in order, [(node id, translation)])."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"VOX ":
        raise ValueError("not a .vox file")
    pos, models, ids, size = 8 + 12, [], [], None
    palette = np.zeros((256, 4), np.uint8)
    transforms = []
    while pos < len(data):
        cid = data[pos:pos + 4]
        n, m = struct.unpack("<ii", data[pos + 4:pos + 12])
        body = data[pos + 12:pos + 12 + n]
        ids.append(cid.decode())
        if cid == b"SIZE":
            size = struct.unpack("<iii", body)
        elif cid == b"XYZI":
            count = struct.unpack("<i", body[:4])[0]
            models.append((size, np.frombuffer(body[4:4 + 4 * count], np.uint8).reshape(-1, 4)))
        elif cid == b"RGBA":
            palette[1:] = np.frombuffer(body, np.uint8).reshape(256, 4)[:255]
        elif cid == b"nTRN":
            node = struct.unpack("<i", body[:4])[0]
            if b"_t" in body:
                at = body.index(b"_t") + 2
                ln = struct.unpack("<i", body[at:at + 4])[0]
                transforms.append((node, tuple(int(x) for x in body[at + 4:at + 4 + ln].split())))
        pos += 12 + n + m
    return models, palette, ids, transforms


# --------------------------------------------------------------------------- voxel meshes (.glb)

def _palette_layout():
    if "voxel" not in atlas_mod.LAYOUTS:
        lo, hi = RANGES[EMISSIVE]
        atlas_mod.register_layout(atlas_mod.Layout(
            "voxel", [f"v{i}" for i in range(256)], cols=16, rows=16,
            unlit=[f"v{i}" for i in range(lo, hi)]))
    return atlas_mod.LAYOUTS["voxel"]


def palette_image(palette, cell=8):
    """The palette as a 16 x 16 grid of flat `cell`-pixel squares (the "voxel" atlas layout)."""
    img = np.zeros((16 * cell, 16 * cell, 4), np.uint8)
    for i in range(256):
        r, c = divmod(i, 16)
        img[r * cell:(r + 1) * cell, c * cell:(c + 1) * cell] = palette[i] if i else (0, 0, 0, 255)
    img[..., 3] = 255
    return img


_DIRS = [(0, 1), (0, -1), (1, 1), (1, -1), (2, 1), (2, -1)]   # (axis, sign) of a face normal


def _faces(ijk, idx, vpm):
    """Exposed voxel faces merged into rectangles: list of (corners (4,3) metres
    counter-clockwise seen from outside, palette index)."""
    keys = _pack(ijk)
    order = np.argsort(keys)
    keys, ijk, idx = keys[order], ijk[order].astype(np.int64), idx[order]
    steps = [1 << (2 * _B), 1 << _B, 1]
    quads = []
    for axis, sign in _DIRS:
        nk = keys + sign * steps[axis]
        pos = np.minimum(np.searchsorted(keys, nk), len(keys) - 1)
        open_ = keys[pos] != nk
        f, fc = ijk[open_], idx[open_].astype(np.int64)
        if not len(f):
            continue
        a, b = [x for x in range(3) if x != axis]
        sl, u, v = f[:, axis], f[:, a], f[:, b]
        # runs along u: same slice, row v and colour, consecutive u
        o = np.lexsort((u, fc, v, sl))
        sl, u, v, fc = sl[o], u[o], v[o], fc[o]
        brk = np.ones(len(u), bool)
        brk[1:] = (sl[1:] != sl[:-1]) | (v[1:] != v[:-1]) | (fc[1:] != fc[:-1]) | (u[1:] != u[:-1] + 1)
        r_start = np.nonzero(brk)[0]
        r_end = np.r_[r_start[1:], len(u)] - 1          # runs are sorted: the last voxel ends them
        r_sl, r_v, r_c, r_u0, r_u1 = sl[r_start], v[r_start], fc[r_start], u[r_start], u[r_end]
        # stack equal runs on consecutive rows
        o = np.lexsort((r_v, r_u1, r_u0, r_c, r_sl))
        r_sl, r_v, r_c, r_u0, r_u1 = r_sl[o], r_v[o], r_c[o], r_u0[o], r_u1[o]
        brk = np.ones(len(o), bool)
        brk[1:] = ((r_sl[1:] != r_sl[:-1]) | (r_c[1:] != r_c[:-1]) | (r_u0[1:] != r_u0[:-1])
                   | (r_u1[1:] != r_u1[:-1]) | (r_v[1:] != r_v[:-1] + 1))
        g_start = np.nonzero(brk)[0]
        g_v1 = r_v[np.r_[g_start[1:], len(r_v)] - 1]
        plane = (r_sl[g_start] + (1 if sign > 0 else 0)) / vpm
        u0, u1 = r_u0[g_start] / vpm, (r_u1[g_start] + 1) / vpm
        v0, v1 = r_v[g_start] / vpm, (g_v1 + 1) / vpm
        cols = r_c[g_start]
        for k in range(len(g_start)):
            corners = np.zeros((4, 3))
            corners[:, axis] = plane[k]
            corners[:, a] = (u0[k], u1[k], u1[k], u0[k])
            corners[:, b] = (v0[k], v0[k], v1[k], v1[k])
            # (a, b, axis) is right-handed for axis 0 and 2 and left-handed for 1
            ccw = (sign > 0) == (axis != 1)
            quads.append((corners if ccw else corners[::-1], int(cols[k])))
    return quads


def voxel_mesh(ijk, idx, vpm):
    """A Mesh of the voxels' exposed faces on the "voxel" palette layout."""
    from .mesh import Mesh
    _palette_layout()
    m = Mesh()
    centre = (0.5, 0.5)
    for c, col in _faces(ijk, idx, vpm):
        p = [tuple(float(x) for x in q) for q in c]
        mat = f"v{col}"
        m.tris.append((p[0], p[1], p[2], centre, centre, centre, mat))
        m.tris.append((p[0], p[2], p[3], centre, centre, centre, mat))
    return m


def voxel_model(model, image, vpm=32, fill="thin", thin=0.5):
    """A copy of `model` with each part's mesh replaced by its voxels (in the
    part's own frame, so the hierarchy, sockets and animation clips still
    apply), on the "voxel" atlas layout. Returns (model, palette PNG bytes)."""
    import copy
    from . import pngio
    vox = voxelize(model, image, vpm, fill, thin, local=True)
    out = copy.copy(model)
    out.parts = {}
    meshes = {name: voxel_mesh(ijk, idx, vpm) for name, ijk, idx in vox.objects}
    for name, part in model.parts.items():
        p = copy.copy(part)
        p.mesh = meshes[name]
        out.parts[name] = p
    out.meta = dict(model.meta, atlas="voxel", voxels_per_metre=vpm)
    return out, pngio.encode_png(palette_image(vox.palette))
