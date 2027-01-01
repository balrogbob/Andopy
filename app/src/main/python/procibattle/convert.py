"""Turns another program's model into code: a .py that builds it, to read, change and keep (made.py).

    from procibattle import convert
    report = convert.convert("chair.glb", "chair.py")         # .glb, .gltf, .fbx or .obj
    print(report)

    python -m procibattle convert chair.glb --height 0.9

Its boxes, cylinders, balls, turned shapes and prisms are found and written as what they are, repeated ones as loops;
what's too free a form is written as points, or packed in a short text at the end of the file. Parts, colours, pictures,
skeletons and clips come along. The file's then run, and what it builds is measured against the model.

Needs numpy.
"""
import colorsys
import heapq
import math
import os
import re

import numpy as np

from . import made, modelin, shapefit

MOST = 20000                                             # triangles, unless more are asked for
BONES = 40                                               # (as many as hifi_view.Thing has)
FPS = 15

#  What a game looks for, and what other programs may call it.
CLIPS = (("idle", r"idle|stand|breath|rest"), ("walk", r"walk"), ("run", r"run|sprint|jog"),
         ("attack", r"attack|slash|swing|punch|strike|bite|shoot|fire"), ("hit", r"hit|hurt|damage|flinch|impact"),
         ("die", r"die|death|dead|dying"), ("jump", r"jump|leap"), ("swim", r"swim"), ("fly", r"fly|flap|hover"))
ONCE = r"attack|hit|die|death|jump|open|close|slash|punch|shoot|fall|land|draw|pick|throw"


class Report:
    """What came of it: made (the Made), path, shapes {kind: how many}, triangles (before, after), nearness (the worst
    and the mean distance from the model, as parts of its size), notes."""

    def __init__(self):
        self.made = self.path = None
        self.shapes, self.triangles, self.packed, self.worst, self.mean, self.notes = {}, (0, 0), 0, 0.0, 0.0, []
        self.size, self.clips = (0.0, 0.0, 0.0), []

    def __str__(self):
        n = sum(self.shapes.values())
        out = [f"{os.path.basename(self.path)}: {len(self.made.parts)} part{'s' * (len(self.made.parts) != 1)}, "
               f"{self.triangles[1]} triangles"
               + (f" (of {self.triangles[0]})" if self.triangles[0] > self.triangles[1] else
                  f" ({self.triangles[0]} in the file: some are seen from behind too)"
                  if self.triangles[0] < self.triangles[1] else ""),
               "  found: " + (", ".join(f"{k} {v}" for k, v in sorted(self.shapes.items(), key=lambda q: -q[1]))
                              if n else "no simple shapes")
               + (f"; {self.packed} triangles are in points of their own" if self.packed else ""),
               "  size: " + " x ".join(f"{v:.3g}" for v in self.size) + " m (across, up, along)",
               f"  nearness: within {self.worst * 100:.2g}% of its size everywhere, {self.mean * 100:.2g}% on average"]
        if self.clips:
            out.append("  clips: " + ", ".join(self.clips))
        return "\n".join(out + ["  note: " + t for t in self.notes])


def convert(path, out=None, name=None, height=None, scale=1.0, up="y", place=False, pictures=True, most=MOST,
            detail=made.PICTURE):
    """Writes out (default: beside the model: chair.py for Chair.glb) and returns a Report.

    height: metres it should be; or scale. up: "z" for a model that lies on its back. place: keep it where it is in the
    file, instead of standing it on the floor in the middle. pictures: False makes colours of them: fewer, plainer and
    easier to change. most: triangles; more are thinned out. detail: pixels a side of a picture, at most (bigger ones make
    a longer file: 256 is some 40 KB of text)."""
    scene = modelin.read(path)
    out = out or os.path.join(os.path.dirname(path), file_name(path))
    if os.path.abspath(out) == os.path.abspath(path):
        raise ValueError("that would write over the model")
    name = made.Made(name or os.path.splitext(os.path.basename(path))[0], {}).name
    r = Report()
    r.path, r.notes = out, scene.notes
    job = _Job(scene, name, r, height, scale, up, place, pictures, most, detail)
    text = job.write(os.path.basename(path))
    folder = os.path.dirname(os.path.abspath(out))
    os.makedirs(folder, exist_ok=True)
    part = out + ".part"
    with open(part, "w", encoding="utf-8") as f:
        f.write(text)
    try:
        r.made = made.load_text(text, out)
        job.measure(r)
        text = text.replace("@NEAR@", f"{max(r.worst * 100, 0.01):.2g}")
        with open(part, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(part, out)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return r


def file_name(path):
    """chair.py for "models/Chair.glb"."""
    return _word(os.path.splitext(os.path.basename(path))[0], "model") + ".py"


# --------------------------------------------------------------------------- the command line

def arguments(sp):
    """Gives an argparse parser convert's options (procibattle convert, andopy import)."""
    sp.add_argument("models", nargs="+", help=".glb, .gltf, .fbx or .obj files")
    sp.add_argument("-o", "--output", default="", help="the .py to write, or a folder (default: beside the model)")
    sp.add_argument("--name", default="", help="what to call it (default: the file's name)")
    sp.add_argument("--height", type=float, default=0.0, help="metres it should be")
    sp.add_argument("--scale", type=float, default=1.0, help="or how many times its size")
    sp.add_argument("--up", choices=("y", "z"), default="y", help="z: for a model that lies on its back")
    sp.add_argument("--place", action="store_true", help="keep it where it is, not on the floor in the middle")
    sp.add_argument("--colours", action="store_true", help="colours instead of pictures: plainer, easier to change")
    sp.add_argument("--triangles", type=int, default=MOST, help="thin it out above so many (default %(default)s)")
    sp.add_argument("--detail", type=int, default=made.PICTURE, help="pixels a side of a picture (default %(default)s)")
    sp.set_defaults(func=run)


def run(args):
    """Does what arguments' options say, and prints the reports. Returns the files written."""
    written = []
    for path in args.models:
        out = args.output or os.path.dirname(path)
        if len(args.models) > 1 or os.path.isdir(out) or not out.endswith(".py"):
            out = os.path.join(out, file_name(path))
        try:
            r = convert(path, out, args.name or None, args.height or None, args.scale, args.up, args.place,
                        not args.colours, args.triangles, args.detail)
        except (OSError, ValueError) as e:
            raise SystemExit(f"{path}: {e}")
        print(r)
        written.append(r.path)
    return written


# --------------------------------------------------------------------------- small things

def _rigid(m):
    """A matrix without its size: only turned and moved."""
    out = np.eye(4)
    x, y = m[:3, 0], m[:3, 1]
    if np.linalg.norm(x) < 1e-9 or np.linalg.norm(y) < 1e-9:
        out[:3, 3] = m[:3, 3]
        return out
    x = x / np.linalg.norm(x)
    y = y - x * (x @ y)
    if np.linalg.norm(y) < 1e-9:
        out[:3, 3] = m[:3, 3]
        return out
    y = y / np.linalg.norm(y)
    out[:3, 0], out[:3, 1], out[:3, 2], out[:3, 3] = x, y, np.cross(x, y), m[:3, 3]
    return out


def _word(text, spare="part"):
    text = re.sub(r"[^a-z0-9]+", "_", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(text)).lower()).strip("_")
    text = re.sub(r"^\d", lambda m: "n" + m.group(), text)
    return text[:32].strip("_") or spare


def _own(word, taken):
    """word, or word_2, word_3: one that isn't taken."""
    k, w = 2, word
    while w in taken:
        w = f"{word}_{k}"
        k += 1
    return w


def colour_name(rgb):
    """A plain word or two for a colour."""
    h, li, s = colorsys.rgb_to_hls(*(min(max(float(v), 0), 1) for v in rgb))
    if li > 0.93:
        return "white"
    if li < 0.07:
        return "black"
    if s < 0.12:
        return "light_grey" if li > 0.65 else "dark_grey" if li < 0.3 else "grey"
    h *= 360
    if 18 <= h < 50 and li >= 0.45 and s < 0.65:
        return "light_tan" if li > 0.7 else "tan"
    if 12 <= h < 48 and li < 0.45 and (s < 0.75 or li < 0.3):
        word = "brown"
    else:
        word = next(w for top, w in ((12, "red"), (42, "orange"), (66, "yellow"), (165, "green"), (195, "teal"),
                                     (255, "blue"), (290, "purple"), (340, "pink"), (361, "red")) if h < top)
    return ("light_" if li > 0.7 else "dark_" if li < 0.25 else "") + word


def _material(m):
    """The hifi material for one of the scene's."""
    if m.glow > 0:
        return "lit"
    if m.clear:
        return "glass"
    for words, kind in ((r"glass|window", "glass"), (r"cloth|fabric|leather|cotton|wool", "cloth"),
                        (r"skin|face|flesh", "skin"), (r"hair|fur", "hair"), (r"rubber|tyre|tire", "rubber"),
                        (r"rock|stone|cliff", "rock"), (r"concrete|brick|plaster", "concrete"),
                        (r"leaf|leaves|grass|plant|foliage", "plant")):
        if re.search(words, m.name.lower()):
            return kind
    return "metal" if m.metal > 0.5 else "paint" if m.rough < 0.55 else "composite"


def _smaller(img, most):
    """A picture no more than so many pixels a side, averaged down."""
    h, w = img.shape[:2]
    a = img.astype(float)
    a[..., :3] *= a[..., 3:] / 255.0
    for axis, n in ((0, h), (1, w)):
        k = min(n, most)
        if k < n:
            at = np.linspace(0, n, k + 1)
            c = np.concatenate([np.zeros_like(np.take(a, [0], axis)), np.cumsum(a, axis)], axis)
            i = np.minimum(at.astype(int), n - 1)
            f = (at - i).reshape([-1, 1, 1] if axis == 0 else [1, -1, 1])
            c = np.take(c, i, axis) + f * np.take(a, i, axis)
            a = np.diff(c, axis=axis) * (k / n)
    a[..., :3] /= np.maximum(a[..., 3:] / 255.0, 1e-3)
    return np.clip(np.round(a), 0, 255).astype(np.uint8)


_INSIDE = np.random.default_rng(5).dirichlet((1.2, 1.2, 1.2), 14)               # places in a triangle, in no pattern


_ALL_OVER = np.random.default_rng(6).dirichlet((1, 1, 1), 300)


def _seen(img, uv, places=_INSIDE):
    """Colours (t, 14, 4) of a picture at places in each of the triangles whose uv (t, 3, 2) these are."""
    at = np.einsum("kj,tjc->tkc", places, uv) % 1.0
    h, w = img.shape[:2]
    return img[np.minimum((at[..., 1] * h).astype(int), h - 1), np.minimum((at[..., 0] * w).astype(int), w - 1)]


def _gather(rgb, weight, near=14.0, most=24):
    """(colours, which each is): those nearly alike made one, and no more than so many."""
    q, back = np.unique(np.round(rgb).astype(np.int64), axis=0, return_inverse=True)
    if len(q) > 2000:
        return made.fewer(rgb, most, weight)
    w = np.bincount(back.ravel(), weight)
    heads, of = [], np.zeros(len(q), np.int64)
    for k in np.argsort(-w):
        d = [float(np.abs(q[k] - q[j]).max()) for j in heads]
        if d and min(d) <= near:
            of[k] = int(np.argmin(d))
        else:
            of[k] = len(heads)
            heads.append(k)
    if len(heads) > most:
        return made.fewer(rgb, most, weight)
    return q[heads].astype(float), of[back.ravel()]


def _regions(uv):
    """Which piece of a picture each of the triangles whose uv (t, 3, 2) these are shows, if the picture's many small
    ones in one, few of them used: numbers from 0; all 0 if it's better kept whole."""
    none = np.zeros(len(uv), np.int64)
    uv = uv - np.floor(uv.min(1) + 1e-4)[:, None]
    if uv.max() > 1 + 1e-3:
        return none
    n = 512
    lo, hi = np.floor(uv.min(1) * n + 0.4).astype(int), np.ceil(uv.max(1) * n - 0.4).astype(int)
    lo = np.clip(lo, 0, n - 1)
    boxes, back = np.unique(np.column_stack([lo, np.clip(np.maximum(hi, lo + 1), 1, n)]), axis=0, return_inverse=True)
    if len(boxes) > 4000:
        return none
    seen, up = np.full((n, n), -1), list(range(len(boxes)))

    def top(k):
        while up[k] != k:
            k = up[k]
        return k
    for k, (a, b, c, d) in enumerate(boxes.tolist()):
        for j in {top(j) for j in np.unique(seen[b:d, a:c]).tolist() if j >= 0}:
            up[j] = k
        seen[b:d, a:c] = k
    group = np.unique([top(k) for k in range(len(boxes))], return_inverse=True)[1].ravel()
    used = [boxes[group == k] for k in range(group.max() + 1)]
    area = sum(float(np.prod(q[:, 2:].max(0) - q[:, :2].min(0))) for q in used)
    if len(used) > 24 or area > 0.5 * float(np.prod(boxes[:, 2:].max(0) - boxes[:, :2].min(0))):
        return none
    return group[back.ravel()]


def _split_uv(pos, uv, extra):
    """Triangles cut along the edges of a repeated picture, so that each is in one copy of it. pos (t, 3, 3), uv
    (t, 3, 2), extra (t, 3, k). None if there'd be far too many."""
    low = np.floor(uv.min(1) + 1e-4)
    uv = uv - low[:, None]
    over = (uv.max(1) > 1 + 1e-3).any(1)
    if not over.any():
        return pos, np.clip(uv, 0, 1), extra
    tiles = np.prod(np.ceil(uv[over].max(1)), 1).sum()
    if tiles > max(4 * len(pos), 200) or tiles > 20000:
        return None
    rows = [np.concatenate([pos[~over], uv[~over], extra[~over]], 2)]
    for tri in np.concatenate([pos[over], uv[over], extra[over]], 2):
        pieces = [tri]
        for a in (3, 4):
            cutup = []
            for p in pieces:
                for k in range(int(math.floor(p[:, a].min() + 1e-4)), max(int(math.ceil(p[:, a].max() - 1e-4)), 1)):
                    q = _half(_half(p, a, k, 1), a, k + 1, -1)
                    if len(q) > 2:
                        q = q.copy()
                        q[:, a] -= k
                        cutup.append(q)
            pieces = cutup
        for p in pieces:
            rows.append(np.stack([np.stack([p[0], p[i], p[i + 1]]) for i in range(1, len(p) - 1)]))
    a = np.concatenate(rows)
    return a[..., :3], np.clip(a[..., 3:5], 0, 1), a[..., 5:]


def _half(p, axis, value, side):
    out = []
    d = (p[:, axis] - value) * side
    for i in range(len(p)):
        j = (i + 1) % len(p)
        if d[i] >= -1e-9:
            out.append(p[i])
        if d[i] * d[j] < 0 and abs(d[i]) > 1e-9 and abs(d[j]) > 1e-9:
            out.append(p[i] + (p[j] - p[i]) * (d[i] / (d[i] - d[j])))
    return np.array(out).reshape(-1, p.shape[1])


def thin(points, tris, most):
    """Fewer triangles for a mesh: corners pulled into their neighbours where it shows least. Its rims stay as they
    are. Returns (triangles, which use the same points)."""
    if len(tris) <= most:
        return tris
    n = np.cross(points[tris[:, 1]] - points[tris[:, 0]], points[tris[:, 2]] - points[tris[:, 0]])
    area = np.linalg.norm(n, axis=1, keepdims=True)
    n = n / np.maximum(area, 1e-20)
    plane = np.column_stack([n, -(n * points[tris[:, 0]]).sum(1)])
    quad = np.einsum("ti,tj->tij", plane, plane) * area[:, None]
    q = np.zeros((len(points), 4, 4))
    for k in range(3):
        np.add.at(q, tris[:, k], quad)
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    pair, count = np.unique(np.sort(e, 1), axis=0, return_counts=True)
    rim = np.zeros(len(points), bool)
    rim[pair[count != 2].ravel()] = True
    faces = {k: t for k, t in enumerate(tris.tolist())}
    round_ = [set() for _ in range(len(points))]
    for k, t in faces.items():
        for v in t:
            round_[v].add(k)
    h = np.column_stack([points, np.ones(len(points))])
    p = points.tolist()

    def cost(u, v):                                      # of pulling u into v
        m = q[u] + q[v]
        return float(h[v] @ m @ h[v])
    heap = []
    a, b = pair[:, 0], pair[:, 1]
    both = q[a] + q[b]
    for u, v in ((a, b), (b, a)):
        c = np.einsum("ni,nij,nj->n", h[v], both, h[v])
        ok = ~rim[u]
        heap += list(zip(c[ok].tolist(), u[ok].tolist(), v[ok].tolist()))
    heapq.heapify(heap)
    stamp = [0] * len(points)
    heap = [(c, u, v, 0) for c, u, v in heap]

    def normal(t):
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = p[t[0]], p[t[1]], p[t[2]]
        bx, by, bz, cx, cy, cz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
        return by * cz - bz * cy, bz * cx - bx * cz, bx * cy - by * cx
    left = len(faces)
    while left > most and heap:
        c, u, v, s = heapq.heappop(heap)
        if s != stamp[u] + stamp[v] or not round_[u] or not round_[v]:
            continue
        gone = round_[u] & round_[v]
        if len(gone) != 2:
            continue
        near_u = {w for k in round_[u] for w in faces[k]}
        near_v = {w for k in round_[v] for w in faces[k]}
        if len(near_u & near_v) != 4:                    # (it would fold up)
            continue
        fine = True
        for k in round_[u] - gone:
            t = faces[k]
            n0, n1 = normal(t), normal([v if w == u else w for w in t])
            d = n0[0] * n1[0] + n0[1] * n1[1] + n0[2] * n1[2]
            if d <= 0.2 * math.sqrt((n0[0]**2 + n0[1]**2 + n0[2]**2) * (n1[0]**2 + n1[1]**2 + n1[2]**2)):
                fine = False                             # (one would turn over)
                break
        if not fine:
            continue
        for k in gone:
            for w in faces.pop(k):
                round_[w].discard(k)
            left -= 1
        for k in round_[u]:
            faces[k] = [v if w == u else w for w in faces[k]]
            round_[v].add(k)
        round_[u] = set()
        q[v] += q[u]
        stamp[v] += 1
        for w in {w for k in round_[v] for w in faces[k]} - {v}:
            if not rim[v]:
                heapq.heappush(heap, (cost(v, w), v, w, stamp[v] + stamp[w]))
            if not rim[w]:
                heapq.heappush(heap, (cost(w, v), w, v, stamp[v] + stamp[w]))
    return np.array(list(faces.values()), np.int64).reshape(-1, 3)


# --------------------------------------------------------------------------- the job

class _Lump:
    """Triangles of one colour in one part: pos (t, 3, 3), uv (t, 3, 2) or None, and for a skin its bones (t, 3, 2) and
    weights (t, 3)."""

    def __init__(self, part, colour, both, pos, uv=None, bones=None, weights=None):
        self.part, self.colour, self.both, self.pos, self.uv = part, colour, both, pos, uv
        self.bones, self.weights = bones, weights


class _Job:

    def __init__(self, scene, name, report, height, scale, up, place, pictures, most,
                 detail=made.PICTURE):
        self.scene, self.name, self.report, self.pictures, self.most = scene, name, report, pictures, most
        self.colours, self.images, self.shared = {}, {}, {}
        self.detail = min(max(int(detail), 8), 2048)
        self.rest = scene.worlds()
        lay = np.eye(4)
        if up == "z":
            lay[:3, :3] = [[1, 0, 0], [0, 0, 1], [0, -1, 0]]
        self.fix = lay
        soup = [self._built(i, p) for i, n in enumerate(scene.nodes) for p in n.prims]
        every = np.concatenate([q for q in soup if len(q)] or [np.zeros((1, 3))])
        if not np.isfinite(every).all():
            raise modelin.ModelError("the model has corners that are nowhere (not numbers)")
        lo, hi = every.min(0), every.max(0)
        if height:
            if hi[1] - lo[1] < 1e-9:
                raise ValueError("the model is flat: use scale, not height")
            scale = height / (hi[1] - lo[1])
        move = np.zeros(3) if place else -np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])
        if np.abs(move).max() < 0.002 * np.linalg.norm(hi - lo):
            move[:] = 0
        big = np.diag([scale, scale, scale, 1.0])
        go = np.eye(4)
        go[:3, 3] = move
        self.fix = big @ go @ lay
        report.size = tuple((hi - lo) * scale)
        self.size = max(float(np.linalg.norm(hi - lo)) * scale, 1e-9)
        if max(report.size) > 60 and height is None and scale == 1.0:
            report.notes.append(f"it's {max(report.size):.0f} m across: if that isn't right, give its height in metres")
        elif max(report.size) < 0.01 and height is None and scale == 1.0:
            report.notes.append("it's under a centimetre: if that isn't right, give its height in metres")
        self.near = self.size * 1e-5
        self.digits = max(0, math.ceil(-math.log10(self.size * 2e-5)))
        self._parts()
        self._lumps()
        self._thin()

    # ----------------------------------------------------------------------- where things are
    def _skinned(self, i, prim, worlds=None):
        joints, back = self.scene.skins[self.scene.nodes[i].skin]
        worlds = worlds or self.rest
        m = np.array([worlds[j] @ b for j, b in zip(joints, back)])
        w = np.maximum(prim.weights, 0)
        w = w / np.maximum(w.sum(1, keepdims=True), 1e-9)
        h = np.column_stack([prim.pos, np.ones(len(prim.pos))])
        j = np.minimum(prim.joints, len(joints) - 1)
        return np.einsum("nk,nkab,nb->na", w, m[j], h)[:, :3]

    def _is_skin(self, i, prim):
        return self.scene.nodes[i].skin is not None and prim.joints is not None

    def _built(self, i, prim):
        """A prim's corners in the scene as built, fixed."""
        p = self._skinned(i, prim) if self._is_skin(i, prim) else \
            prim.pos @ self.rest[i][:3, :3].T + self.rest[i][:3, 3]
        return p @ self.fix[:3, :3].T + self.fix[:3, 3]

    def _parts(self):
        """Which nodes are parts: those with something to draw, and the bones that skins follow."""
        nodes, weight = self.scene.nodes, {}
        fixed = [i for i, n in enumerate(nodes) if any(not self._is_skin(i, p) and len(p.tris) for p in n.prims)]
        for i, n in enumerate(nodes):
            for p in n.prims:
                if self._is_skin(i, p):
                    joints = self.scene.skins[n.skin][0]
                    used = np.bincount(np.minimum(p.joints, len(joints) - 1).ravel(), p.weights.ravel(), len(joints))
                    for k, w in zip(joints, used):
                        if w > 0:
                            weight[k] = weight.get(k, 0.0) + float(w)
        self.fold = {}                                   # {a bone that's gone: the one that has its place}

        def above(i, among):
            i = nodes[i].parent
            while i is not None and i not in among:
                i = nodes[i].parent
            return i
        many = len(weight)
        while len(weight) > BONES:                       # fingers and toes go into the hands and feet
            tips = {i for i in weight if above(i, weight) is not None} - {above(i, weight) for i in weight}
            if not tips:
                break
            i = min(tips, key=weight.get)
            to = above(i, weight)
            weight[to] += weight.pop(i)
            self.fold[i] = to
        if many > len(weight):
            self.report.notes.append(f"{many} bones: the {many - len(weight)} least of them (fingers, mostly) "
                                     "move with the ones they hang from")
        moving = {i for c in self.scene.clips.values() for i in c.tracks}

        def moves(i):
            while i is not None:
                if i in moving:
                    return True
                i = nodes[i].parent
            return False
        still = [i for i in fixed if not moves(i) and i not in weight]
        self.into = {}                                   # {a node: the node whose part has its shapes}
        if len(still) > 60:                              # a whole scene: what never moves is one part
            self.into = {i: still[0] for i in still}
            fixed = [i for i in fixed if self.into.get(i, i) == i]
        keep = set(fixed) | set(weight)
        order, done = [], set()

        def put(i):
            if i in done:
                return
            up = above(i, keep)
            if up is not None:
                put(up)
            done.add(i)
            order.append((i, up))
        for i in sorted(keep):
            put(i)
        self.names, self.order, taken = {}, order, set()
        for i, _ in order:
            w = "body" if i in self.into and len(order) == 1 else _word(re.sub(r"^mixamorig\d*:?", "", nodes[i].name))
            self.names[i] = _own(w, taken)
            taken.add(self.names[i])
        self.frames = {i: _rigid(self.fix @ self.rest[i]) for i, _ in order}

    # ----------------------------------------------------------------------- colours
    def _colour(self, m, rgb=None):
        """The name of a colour: a material's own, or one seen in its picture."""
        rgb = np.clip(m.colour if rgb is None else np.asarray(rgb) / 255.0, 0, 1)
        look = [_material(m), tuple(round(float(v), 3) for v in rgb)]
        if m.glow > 0:
            look.append(round(m.glow, 2))
        look = tuple(look)
        for n, c in self.colours.items():
            if c == look:
                return n
        plain = _word(m.name, "plain")
        spare = m.picture is not None or re.fullmatch(r"(default_?)?(material|mat|plain|lambert|phong|blinn|none|"
                                                      r"surface|default)?[_\d]*", plain)
        n = _own(colour_name(rgb) if spare else plain, set(self.colours) | set(self.images))
        self.colours[n] = look
        return n

    def _lumps(self):
        self.lumps, soups, self.normals = [], {}, []
        nodes = self.scene.nodes
        before = 0
        for i, n in enumerate(nodes):
            for p in n.prims:
                if not len(p.tris):
                    continue
                before += len(p.tris)
                pos = self._built(i, p)
                tris = p.tris
                if not self._is_skin(i, p) and np.linalg.det((self.fix @ self.rest[i])[:3, :3]) < 0:
                    tris = tris[:, ::-1]                 # (mirrored: inside out)
                size = np.linalg.norm(np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]]),
                                      axis=1)
                keep = size > (self.size * 1e-7)**2
                tris, size = tris[keep], size[keep]
                if not len(tris):
                    continue
                if p.nor is not None:
                    self.normals.append((pos[tris], np.asarray(p.nor, float)[tris]))
                extra = np.zeros((len(tris), 3, 0))
                part = self.names.get(self.into.get(i, i))
                if self._is_skin(i, p):
                    extra, part = self._two_bones(i, p)[tris], None
                soups.setdefault(p.material, []).append(
                    (part, pos[tris], None if p.uv is None else p.uv[tris],
                     None if p.colour is None else p.colour[tris], extra, size))
        for mat, rows in soups.items():
            self._dress(self.scene.materials[mat], rows)
        self.report.triangles = (before, 0)

    def _two_bones(self, i, p):
        """(n, 3): the two bones each corner follows most, as places in self.order, and the second's weight."""
        joints = self.scene.skins[self.scene.nodes[i].skin][0]
        where = {k: a for a, (k, _) in enumerate(self.order)}
        to = []
        for k in joints:
            while k in self.fold:
                k = self.fold[k]
            to.append(where.get(k, 0))
        j = np.array(to)[np.minimum(p.joints, len(joints) - 1)]
        full = np.zeros((len(j), len(self.order)))
        np.add.at(full, (np.arange(len(j))[:, None], j), np.maximum(p.weights, 0))
        two = np.argsort(-full, 1, kind="stable")[:, :2]
        if two.shape[1] < 2:
            two = np.column_stack([two, two])
        w = np.take_along_axis(full, two, 1)
        share = np.round(w[:, 1] / np.maximum(w.sum(1), 1e-9), 2)
        share = np.where((share < 0.03) | (two[:, 0] == two[:, 1]), 0.0, share)
        two[:, 1] = np.where(share > 0, two[:, 1], two[:, 0])
        return np.column_stack([two, share]).astype(float)

    def _dress(self, m, rows):
        """Sorts a material's triangles by colour, or by whether they show a picture."""
        tint = np.array(m.colour) * 255.0
        img = m.picture
        t = [len(r[1]) for r in rows]
        size = np.concatenate([r[5] for r in rows])
        rgb, busy = np.tile(tint, (sum(t), 1)), np.zeros(sum(t), bool)
        uv = shade = None
        if img is not None and all(r[2] is not None for r in rows):
            uv = np.concatenate([r[2] for r in rows])
            seen = _seen(img, uv).astype(float)
            solid = seen[..., 3] >= 128 if m.mask else np.ones(seen.shape[:2], bool)
            w = solid / np.maximum(solid.sum(1, keepdims=True), 1)
            mean = (seen[..., :3] * w[..., None]).sum(1)
            rgb = mean * tint / 255.0
            rough = np.sqrt((((seen[..., :3] - mean[:, None])**2) * w[..., None]).sum(1)).max(1)
            busy = rough > 16                            # (a grain in the wood isn't worth a picture; a face is)
            if m.mask:
                busy |= ~solid.all(1)
            share = float(size[busy].sum() / max(size.sum(), 1e-20))
            if share < 0.02 and not m.mask:
                busy[:] = False
            elif share > 0.5 or m.mask and busy.any():
                busy[:] = True
            if self.pictures and not busy.all() and np.median(rough[~busy]) > 2 and \
                    len(_gather(rgb[~busy], size[~busy], most=17)[0]) > 16:
                busy[:] = True                           # (colours that run on from face to face)
        if any(r[3] is not None for r in rows):
            col = np.concatenate([np.ones((len(r[1]), 3, 4)) if r[3] is None else r[3] for r in rows])
            shade = col[..., :3].mean(1)
            rgb = rgb * shade
            if np.ptp(col[..., :3], axis=1).max() > 0.1:
                self.scene.note("colours that run into one another across a face are one colour a face")
        pictured, region = None, np.zeros(sum(t), np.int64)
        shade = np.broadcast_to(1.0 if shade is None else shade, rgb.shape)
        if busy.any():
            if self.pictures:
                region[busy] = _regions(uv[busy])
                pictured = [self._picture(m, img, uv, busy & (region == k)) for k in range(int(region.max()) + 1)]
                pictured = None if None in pictured else pictured
            if pictured is None:                         # the whole of what's on each, as one colour
                for k in np.array_split(np.nonzero(busy)[0], busy.sum() // 2000 + 1):
                    seen = _seen(img, uv[k], _ALL_OVER).astype(float)
                    w = seen[..., 3:] >= 128 if m.mask else np.ones(seen.shape[:2] + (1,))
                    rgb[k] = (seen[..., :3] * w).sum(1) / np.maximum(w.sum(1), 1) * tint / 255.0 * shade[k]
                busy[:] = False
                if m.mask:
                    self.scene.note("see-through pictures became solid colours")
        flat = ~busy
        which, pal = np.zeros(len(rgb), np.int64), []
        if flat.any():
            if img is None and not any(r[3] is not None for r in rows):
                pal = [self._colour(m)]
            else:
                shades, got = _gather(rgb[flat], size[flat])
                which[flat] = got
                pal = [self._colour(m, c) for c in shades]
        start = 0
        for (part, pos, puv, _, extra, _), n in zip(rows, t):
            sel = slice(start, start + n)
            start += n
            for k, name in enumerate(pal):
                ok = flat[sel] & (which[sel] == k)
                if ok.any():
                    self._lump(part, name, m, pos[ok], None, extra[ok])
            for k, (name, lo, wide) in enumerate(pictured or ()):
                ok = busy[sel] & (region[sel] == k)
                if not ok.any():
                    continue
                got = _split_uv(pos[ok], puv[ok], extra[ok])
                self._lump(part, name, m, got[0], np.clip((got[1] - lo) / wide, 0, 1), got[2])

    def _picture(self, m, img, uv, busy):
        """(name, corner, size) of the piece of a picture that's shown; None if it repeats too often to keep."""
        got = _split_uv(np.zeros((int(busy.sum()), 3, 3)), uv[busy], np.zeros((int(busy.sum()), 3, 0)))
        if got is None:
            self.scene.note(f"the picture on {m.name!r} repeats too many times: it became its colours")
            return None
        lo, hi = got[1].reshape(-1, 2).min(0), got[1].reshape(-1, 2).max(0)
        h, w = img.shape[:2]
        a = np.clip(np.floor(lo * (w, h)), 0, (w - 1, h - 1)).astype(int)
        b = np.maximum(np.minimum(np.ceil(hi * (w, h)), (w, h)).astype(int), a + 1)
        piece = img[a[1]:b[1], a[0]:b[0]].copy()
        piece[..., :3] = np.clip(np.round(piece[..., :3] * np.array(m.colour)), 0, 255).astype(np.uint8)
        if not m.mask:
            piece[..., 3] = 255
        key = (id(img), tuple(a), tuple(b), tuple(m.colour), m.mask)
        if key not in self.shared:
            n = _own(_word(m.name, "picture"), set(self.colours) | set(self.images))
            self.images[n] = made.pack_picture(_smaller(piece, self.detail), 96)
            self.shared[key] = n
        return self.shared[key], a / (w, h), (b - a) / (w, h)

    def _lump(self, part, colour, m, pos, uv, extra):
        if part is not None:
            self._join(_Lump(part, colour, m.both, self._to(part, pos), uv))
            return
        bones, w = extra[..., :2].astype(np.int64), extra[..., 2]
        # what's all on one bone is a plain shape of that part's (a robot's arm); the rest is skin
        p, t = shapefit.weld(pos.reshape(-1, 3), np.arange(3 * len(pos)).reshape(-1, 3), self.near)
        lost = len(t) != len(pos)
        whole = np.zeros(len(pos), np.int64) if lost else shapefit.islands(len(p), t)
        stiff = (w == 0).all(1) & (bones[..., 0] == bones[:, :1, 0]).all(1)
        for k in np.unique(whole):
            own = whole == k
            if stiff[own].all() and np.ptp(bones[own][..., 0]) == 0:
                name = self.names[self.order[int(bones[own][0, 0, 0])][0]]
                self._join(_Lump(name, colour, m.both, self._to(name, pos[own]), None if uv is None else uv[own]))
            else:
                self._join(_Lump(None, colour, m.both, pos[own], None if uv is None else uv[own], bones[own], w[own]))

    def _join(self, new):
        for a in self.lumps:
            if (a.part, a.colour, a.both, a.uv is None) == (new.part, new.colour, new.both, new.uv is None):
                a.pos = np.concatenate([a.pos, new.pos])
                for k in ("uv", "bones", "weights"):
                    if getattr(a, k) is not None:
                        setattr(a, k, np.concatenate([getattr(a, k), getattr(new, k)]))
                return
        self.lumps.append(new)

    def _to(self, part, pos):
        i = next(i for i, n in self.names.items() if n == part)
        m = np.linalg.inv(self.frames[i])
        return pos @ m[:3, :3].T + m[:3, 3]

    # ----------------------------------------------------------------------- shapes
    def _thin(self):
        """Finds the shapes, and thins out what's left if there's too much of it."""
        self.found, self.rest_, self.skins = [], [], []  # [(part, Fit, colour, both)], [(part, colour, both, p, t, uv)]
        for a in self.lumps:
            if a.bones is not None:
                self._skin(a)
            elif a.uv is not None:
                p, t, uv = self._welded(a.pos, a.uv)
                self.rest_.append([a.part, a.colour, a.both and not shapefit.shell(p, t, self.near), p, t, uv])
            else:
                self._fit(a)
        total = sum(len(q[4]) for q in self.rest_) + sum(len(q[3]) for q in self.skins)
        if total > self.most:
            share = self.most / total
            for q in self.rest_:
                q[4] = self._fewer(q[3], q[4], share)
                q[3], q[4], q[5] = self._only(q[3], q[4], q[5])
            for q in self.skins:
                q[3] = self._fewer(q[2], q[3], share)
                q[2], q[3], q[4], q[5], q[6] = self._only(q[2], q[3], q[4], q[5], q[6])
        self._copies()

    def _fewer(self, p, t, share):
        most = max(int(len(t) * share), 40)
        if len(t) > 12 * most and len(t) > 200000:       # (far too many to go through one by one: on a grid first)
            cell = np.linalg.norm(np.ptp(p, 0)) / math.sqrt(6 * most)
            cells = np.round(p / cell).astype(np.int64)
            _, first, back = np.unique(cells, axis=0, return_index=True, return_inverse=True)
            t = first[back.ravel()][t]
            t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
            t = t[np.unique(np.sort(t, 1), axis=0, return_index=True)[1]]
        return thin(p, t, most)

    @staticmethod
    def _only(p, t, *more):
        used, back = np.unique(t, return_inverse=True)
        return (p[used], back.reshape(-1, 3), *(None if q is None else q[used] for q in more))

    def _welded(self, pos, *more):
        """(points, triangles, ...) with a point for each place and what else is known there."""
        flat = pos.reshape(-1, 3)
        rest = [np.asarray(q, float).reshape(len(flat), -1) for q in more]
        key = np.column_stack([np.round(flat / self.near)] + [np.round(q * 4096) for q in rest]).astype(np.int64)
        _, first, back = np.unique(key, axis=0, return_index=True, return_inverse=True)
        order = np.argsort(np.argsort(first))
        first, t = np.sort(first), order[back.ravel()].reshape(-1, 3)
        t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
        return self._only(flat[first], t, *(q[first] for q in rest))

    def _skin(self, a):
        with_uv = [] if a.uv is None else [a.uv]
        got = self._welded(a.pos, np.concatenate([a.bones, a.weights[..., None]], 2), *with_uv)
        p, t, b = got[:3]
        self.skins.append([a.colour, a.both and not shapefit.shell(p, t, self.near), p, t,
                           got[3] if with_uv else None, b[:, :2].astype(np.int64), b[:, 2]])

    def _fit(self, a):
        p, t = shapefit.weld(a.pos.reshape(-1, 3), np.arange(3 * len(a.pos)).reshape(-1, 3), self.near)
        if not len(t):
            return
        which = shapefit.islands(len(p), t)
        many = int(which.max()) + 1
        order = np.argsort(which, kind="stable")
        ends = np.cumsum(np.bincount(which))
        loose = []
        for k in range(many):
            q, s = shapefit.tidy(p, t[order[ends[k - 1] if k else 0:ends[k]]])
            size = float(np.linalg.norm(np.ptp(q, 0)))
            near = min(max(size * 1e-3, self.near * 2), self.size * 5e-4)
            f = shapefit.fit(q, s, near) if k < 1500 and size > 20 * self.near else None
            if f is None or f.call == "flat" and not 4 <= len(f.args["points"]) <= 40:
                loose.append((q, s))
            else:
                self.found.append((a.part, f, a.colour, a.both and f.call in ("flat", "lathe", "cylinder")
                                   and not shapefit.closed(s)))
        for q, s in loose:
            self.rest_.append([a.part, a.colour, a.both and not shapefit.shell(q, s, self.near), q, s, None])

    def _copies(self):
        """Loose shapes that are others over again: self.mesh = [(part, colour, both, points, triangles, uv, [(at, turn,
        mirrored), ...]), ...]; and small lone ones joined."""
        self.mesh, heads = [], {}
        for part, colour, both, p, t, uv in self.rest_:
            key = (part, colour, both, len(p), len(t))
            done = False
            for head in heads.get(key, ())[:40] if uv is None and len(t) > 5 else ():
                if np.array_equal(head[4], t):
                    size = float(np.linalg.norm(np.ptp(p, 0)))
                    got = shapefit.copy_of(head[3], p, max(size * 2e-3, self.near * 2))
                    if got:
                        head[6].append(got)
                        done = True
                        break
            if not done:
                head = [part, colour, both, p, t, uv, []]
                heads.setdefault(key, []).append(head)
                self.mesh.append(head)
        out, lone = [], {}
        for q in self.mesh:
            if q[6] or q[5] is not None:
                out.append(q)
                continue
            k = tuple(q[:3])
            if k in lone:
                a = lone[k]
                a[3], a[4] = np.concatenate([a[3], q[3]]), np.concatenate([a[4], q[4] + len(a[3])])
            else:
                lone[k] = q
                out.append(q)
        self.mesh = out

    def _smooth(self):
        """The least bend between faces that the model draws sharp, in degrees."""
        round_, sharp = [], []
        for pos, nor in self.normals:
            if len(pos) > 60000:
                pos, nor = pos[:60000], nor[:60000]
            face = np.cross(pos[:, 1] - pos[:, 0], pos[:, 2] - pos[:, 0])
            face /= np.maximum(np.linalg.norm(face, axis=1, keepdims=True), 1e-30)
            key = np.round(pos / self.near).astype(np.int64).reshape(-1, 3)
            spot = np.unique(key, axis=0, return_inverse=True)[1].reshape(-1, 3)
            i = np.concatenate([np.arange(len(pos))] * 3)
            a = np.concatenate([spot[:, 0], spot[:, 1], spot[:, 2]])
            b = np.concatenate([spot[:, 1], spot[:, 2], spot[:, 0]])
            na = np.concatenate([nor[:, 0], nor[:, 1], nor[:, 2]])
            nb = np.concatenate([nor[:, 1], nor[:, 2], nor[:, 0]])
            swap = a > b
            na[swap], nb[swap] = nb[swap], na[swap].copy()
            edge = np.minimum(a, b) * (int(spot.max()) + 1) + np.maximum(a, b)
            order = np.argsort(edge, kind="stable")
            same = edge[order][1:] == edge[order][:-1]
            j, k = order[:-1][same], order[1:][same]
            bend = np.degrees(np.arccos(np.clip((face[i[j]] * face[i[k]]).sum(1), -1, 1)))
            one = ((na[j] * na[k]).sum(1) > 0.995) & ((nb[j] * nb[k]).sum(1) > 0.995)
            real = bend > 1.0
            round_.append(bend[real & one])
            sharp.append(bend[real & ~one])
        if not self.normals:
            return 40
        round_, sharp = np.concatenate(round_), np.concatenate(sharp)
        if len(round_) < 0.03 * (len(round_) + len(sharp)):
            return 0
        tries = np.arange(10, 181, 5)
        wrong = [(round_ >= v).sum() + (sharp < v).sum() for v in tries]
        best = [int(v) for v, w in zip(tries, wrong) if w == min(wrong)]
        return best[len(best) // 2]

    # ----------------------------------------------------------------------- clips
    def _tracks(self, clip):
        """{part: [(seconds, at or None, turn or None), ...]} and whether it goes round."""
        n = max(2, int(math.ceil(clip.length * FPS)) + 1)
        times = np.linspace(0.0, max(clip.length, 1.0 / FPS), n)
        own = np.unique(np.concatenate([t for q in clip.tracks.values() for t, _, _ in q.values()]).round(4))
        if len(own) < 2 * n:                             # (the moments its maker chose, too)
            times = np.unique(np.concatenate([times.round(4), own[own >= 0]]))
        at, turn = {i: [] for i, _ in self.order}, {i: [] for i, _ in self.order}
        grown = False
        for t in times:
            world = self.scene.worlds(clip, float(t))
            f = {i: _rigid(self.fix @ world[i]) for i, _ in self.order}
            for i, up in self.order:
                m = f[i] if up is None else np.linalg.inv(f[up]) @ f[i]
                at[i].append(m[:3, 3])
                turn[i].append(m[:3, :3])
                grown = grown or abs(np.linalg.norm(world[i][:3, 0]) / max(np.linalg.norm(self.rest[i][:3, 0]), 1e-9)
                                     - 1) > 0.02
        if grown:
            self.scene.note("parts that grow or shrink in a clip keep their size")
        out, slack = {}, self.size * 1e-3
        round_ = True
        for i, _ in self.order:
            p, r = np.array(at[i]), np.array(turn[i])
            q = np.array([made._quat(m) for m in r])
            for k in range(1, len(q)):
                if q[k] @ q[k - 1] < 0:
                    q[k] = -q[k]
            home_at, home_turn = self._home(i)
            stays = np.abs(p - home_at).max() < slack
            still = np.degrees(np.arccos(np.clip((np.einsum("nij,ij->n", r, home_turn) - 1) / 2, -1, 1))).max() < 0.3
            round_ = round_ and np.abs(p[0] - p[-1]).max() < 20 * slack and abs(q[0] @ q[-1]) > 0.995
            if stays and still:
                continue
            keep = _keys(times, p, q, slack, 0.4)
            out[self.names[i]] = [(float(times[k]), None if stays else p[k], None if still else made.turn_of(r[k]))
                                  for k in keep]
        return out, round_

    def _home(self, i):
        up = dict(self.order)[i]
        m = self.frames[i] if up is None else np.linalg.inv(self.frames[up]) @ self.frames[i]
        return m[:3, 3], m[:3, :3]

    # ----------------------------------------------------------------------- writing
    def num(self, v, digits=None):
        d = self.digits if digits is None else digits
        text = f"{float(v):.{d}f}"
        text = text.rstrip("0").rstrip(".") if "." in text else text
        return "0" if text in ("-0", "") else text

    def nums(self, v, digits=None):
        return "(" + ", ".join(self.num(q, digits) for q in v) + ("," if len(v) == 1 else "") + ")"

    def _value(self, key, v):
        if key in ("sides", "rows"):
            return str(int(v))
        if key in ("phase",):
            return self.num(v, 2)
        if key in ("top", "squash") and isinstance(v, tuple):
            return self.nums(v, 4)
        if key in ("ends",):
            return repr(tuple(v))
        if key in ("loop",):
            return "True"
        if key in ("profile", "outline", "points"):
            return "[" + ", ".join(self.nums(q) for q in v) + "]"
        return self.nums(v) if isinstance(v, (tuple, list)) else self.num(v)

    _FIRST = {"box": ("size",), "cylinder": ("bottom", "top", "height"), "lathe": ("profile",), "ball": ("radius",),
              "prism": ("outline", "height"), "flat": ("points",)}

    def _call(self, call, args, colour):
        """The start of a shape's call, up to its place."""
        first = self._FIRST[call]
        if call == "cylinder" and "squash" not in args:
            args = dict(args)
        text = [self._value("radius" if k in ("bottom", "top") and call == "cylinder" else k, args[k]) for k in first]
        rest = [f"{k}={self._value(k, v)}" for k, v in args.items() if k not in first]
        return ", ".join(text + [repr(colour)] + rest)

    def _write_found(self, var, rows):
        """Shapes of one part: the same ones in different places as a loop."""
        groups = {}
        for _, f, colour, both in rows:
            text = self._call(f.call, f.args, colour) + (", both=True" if both else "")
            groups.setdefault((f.call, text), []).append((f.at, f.turn))
        out = []
        for (call, text), places in groups.items():
            out += self._placed(var, call, text, [(a, t, False) for a, t in places])
        return out

    def _placed(self, var, call, text, places):
        """Lines that put a shape at [(at, turn, mirrored), ...]."""
        def where(a, t, m):
            s = "" if not np.round(a, self.digits).any() else f", at={self.nums(a)}"
            s += "" if not np.round(t, 2).any() else f", turn={self.nums(t, 2)}"
            return s + (", mirror=True" if m else "")
        if len(places) == 1:
            return [f"    {var}.{call}({text}{where(*places[0])})"]
        turns = {self.nums(t, 2) for _, t, _ in places}
        flips = {m for _, _, m in places}
        tail = "" if len(turns) > 1 or turns == {"(0, 0, 0)"} else f", turn={turns.pop()}"
        many_turns, many_flips = len(turns) > 1, len(flips) > 1
        if not many_flips and flips == {True}:
            tail += ", mirror=True"
        if not many_turns and not many_flips:
            a = np.array([p[0] for p in places])
            row = self._row(a)
            if row is not None:
                first, step = row
                at = ", ".join(self.num(f) if abs(s) < self.near * 5 else
                               f"{self.num(f)} {'+' if s > 0 else '-'} {self.num(abs(s), self.digits + 1)} * k"
                               for f, s in zip(first, step))
                return [f"    for k in range({len(places)}):", f"        {var}.{call}({text}, at=({at}){tail})"]
            return _loop("at", [self.nums(q) for q in a]) + [f"        {var}.{call}({text}, at=at{tail})"]
        names, items = ["at"], []
        if many_turns:
            names.append("turn")
            tail += ", turn=turn"
        if many_flips:
            names.append("mirror")
            tail += ", mirror=mirror"
        for a, t, m in places:
            items.append("(" + ", ".join([self.nums(a)] + ([self.nums(t, 2)] if many_turns else [])
                                         + ([str(bool(m))] if many_flips else [])) + ")")
        return _loop(", ".join(names), items) + [f"        {var}.{call}({text}, at=at{tail})"]

    def _row(self, a):
        """(the first, the step) of four or more places that are evenly spaced along a line."""
        if len(a) < 4:
            return None
        way = a[np.argmax(np.linalg.norm(a - a[0], axis=1))] - a[0]
        b = a[np.argsort(a @ way)]
        step = (b[-1] - b[0]) / (len(b) - 1)
        if np.linalg.norm(step) < 10 * self.near or \
                np.abs(b - b[0] - step * np.arange(len(b))[:, None]).max() > 10 * self.near:
            return None
        return b[0], step

    def _write_mesh(self, var, rows, data):
        out = []
        for part, colour, both, p, t, uv, copies in rows:
            tail = ", both=True" if both else ""
            places = [(np.zeros(3), (0.0, 0.0, 0.0), False)]
            if copies:
                mid = p.mean(0)
                p, places = p - mid, [(mid, (0.0, 0.0, 0.0), False)] + copies
            self.report.packed += len(t) * len(places)
            if uv is None and len(p) <= 24:
                faces = shapefit.polygons(p, t)
                text = ("[" + ", ".join(self.nums(q) for q in p) + "], ["
                        + ", ".join("(" + ", ".join(map(str, f)) + ")" for f in faces) + f"], {colour!r}{tail}")
                out += self._placed(var, "mesh", text, places)
                continue
            text = made.pack(p, t, uv)
            n = next((k for k, _, had in data if had == text), None)
            if n is None:
                n = _own(f"{part}_{colour}".upper(), {k for k, _, _ in data} | {"COLOURS", "PICTURES"})
                data.append((n, f"{len(t)} triangles of {part}, in {colour}", text))
            out += self._placed(var, "packed", f"{n}, {colour!r}{tail}", places)
        return out

    def write(self, source):
        """The program's text."""
        r, data = self.report, []
        source = re.sub(r"[^\w .()+-]", "_", source)
        body = [f"    m = Made({self.name!r}, COLOURS" + (", PICTURES" if self.images else "")
                + (f", smooth={self._smooth()}" if self._smooth() else "") + ")"]
        taken = {"m", "k", "at", "turn", "mirror", "build", "show", "Made", "name", "place", "way"}
        blocks = []                                      # [[parent, lines (with @ for the part), [(name, at, turn)]]]
        for i, up in self.order:
            name = self.names[i]
            at, turn = self._home(i)
            turn = shapefit.straight(made.turn_of(turn))
            lines = self._write_found("@", [f for f in self.found if f[0] == name])
            lines += self._write_mesh("@", [q for q in self.mesh if q[0] == name], data)
            place = (name, self.nums(at) if np.round(at, self.digits).any() else "(0, 0, 0)", self.nums(turn, 2))
            same = next((q for q in blocks if lines and q[0] == up and q[1] == lines), None)
            if same:
                same[2].append(place)
            else:
                blocks.append([up, lines, [place]])
        for up, lines, places in blocks:
            tail = f", parent={self.names[up]!r})" if up is not None else ")"
            name, at, turn = places[0]
            if len(places) == 1:
                text = f"m.part({name!r}" + (f", at={at}" if at != "(0, 0, 0)" else "")
                text += (f", turn={turn}" if turn != "(0, 0, 0)" else "") + tail
                if not lines:
                    body += _wrap(f"    {text}")
                    continue
                var = _own(name if name not in _KEYWORDS else name + "_", taken)
                taken.add(var)
                lines = [q for t in lines for q in _wrap(t.replace("@", var))]
                body += ([""] if len(body) > 1 else []) + _wrap(f"    {var} = {text}") + lines
                continue
            ways = {t for _, _, t in places}             # the same part several times over
            var = _own(re.sub(r"_(\d+|l|r|left|right)$", "", name), taken | _KEYWORDS)
            taken.add(var)
            way = "" if ways == {"(0, 0, 0)"} else ", turn=way" if len(ways) > 1 else f", turn={turn}"
            items = [f"({n!r}, {a}" + (f", {t})" if len(ways) > 1 else ")") for n, a, t in places]
            body += ([""] if len(body) > 1 else []) + _loop("name, place" + (", way" if len(ways) > 1 else ""), items)
            body += _wrap(f"        {var} = m.part(name, at=place{way}{tail}")
            body += [q for t in lines for q in _wrap("    " + t.replace("@", var))]
        for _, f, _, _ in self.found:
            r.shapes[f.call] = r.shapes.get(f.call, 0) + 1
        if self.skins:
            names = [self.names[i] for i, _ in self.order]
            body.append("")
            for colour, both, p, t, uv, b, w in self.skins:
                used, back = np.unique(b, return_inverse=True)
                n = _own(f"skin_{colour}".upper(), {k for k, _, _ in data})
                data.append((n, f"{len(t)} triangles of skin, in {colour}",
                             made.pack(p, t, uv, back.reshape(-1, 2), w)))
                r.packed += len(t)
                bones = "[" + ", ".join(repr(names[k]) for k in used) + "]"
                body += _wrap(f"    m.skin({n}, {bones}, {colour!r}" + (", both=True" if both else "") + ")")
        clips, taken = [], set()
        for title, c in self.scene.clips.items():
            tracks, round_ = self._tracks(c)
            word = _word(title.split("|")[-1], "clip")
            game = next((n for n, pattern in CLIPS if re.search(pattern, word) and n not in taken), None)
            name = game or _own(word, taken)
            taken.add(name)
            if not tracks:
                self.scene.note(f"the clip {title!r} moves nothing that's drawn: it's left out")
                continue
            r.clips.append(name)
            const = _own(f"clip_{name}".upper(), {k for k, _, _ in data})
            clips.append((const, title, tracks))
            loop = round_ and not re.search(ONCE, word) or name in ("idle", "walk", "run")
            body += _wrap(f"    m.clip({name!r}, {const}" + ("" if loop else ", loop=False")
                          + f", length={self.num(c.length or 1.0 / FPS, 3)})")
        colours = [f"    {n!r}: ({c[0]!r}, {self.nums(c[1], 3)}"
                   + (f", {self.num(c[2], 2)}" if len(c) > 2 else "") + "),"
                   for n, c in self.colours.items()]
        n = sum(r.shapes.values())
        head = f'"""{self.name}: made from {source} by procibattle.convert.'
        about = (f"{n} shape{'s' * (n != 1)} found in it" if n else "No simple shapes were found in it") + \
            (f", and {r.packed} triangles kept as points" if r.packed else "") + \
            "; it's within @NEAR@% of the model's size everywhere. Change what you like: " \
            "`python this_file.py` shows it."
        glows = "; and how it glows" if any(len(c) > 2 for c in self.colours.values()) else ""
        out = [head, ""] + _fill(about) + [
            "", "Metres, +Y up, +Z ahead. See procibattle.made for what the shapes take.", '"""',
            "from procibattle.made import Made, show", "",
            f"COLOURS = {{                # a material (hifi.surfaces) and red, green, blue, 0 to 1{glows}"]
        out += colours + ["}", "", "", "def build():"] + body + ["    return m", ""]
        late = []
        for const, title, tracks in clips:
            title = re.sub(r"[^\w .|-]", "_", title)
            late += ["", f"# {title}: seconds, place, turn", f"{const} = {{"]
            for part, keys in tracks.items():
                rows = ["(" + self.num(t, 2) + ", " + ("None" if a is None else self.nums(a)) + ", "
                        + ("None" if u is None else self.nums(u, 1)) + ")" for t, a, u in keys]
                late += _wrap(f"    {part!r}: [" + ", ".join(rows) + "],")
            late.append("}")
        for n, what, text in data:
            late += ["", f"# {what}", f'{n} = """'] + _lines(text) + ['"""']
        if self.images:
            late += ["", "# made.unpack_picture reads these", "PICTURES = {"]
            for n, text in self.images.items():
                late += [f'    {n!r}: """'] + _lines(text) + ['""",']
            late.append("}")
        out += late + ["", 'if __name__ == "__main__":', "    show(build)", ""]
        return "\n".join(out)

    # ----------------------------------------------------------------------- how near it is
    def measure(self, r, count=1500):
        """Fills in a Report's nearness: from places on the model to what's made, and back."""
        now = np.concatenate([q[0] for q in r.made._corners()] or [np.zeros((0, 3, 3))])
        was = []
        for i, n in enumerate(self.scene.nodes):
            for p in n.prims:
                if len(p.tris):
                    was.append(self._built(i, p)[p.tris])
        was = np.concatenate(was)
        r.triangles = (r.triangles[0], len(now))
        a, b = _away(_strewn(was, count), now), _away(_strewn(now, count), was)
        d = np.concatenate([a, b]) / self.size
        r.worst, r.mean = float(d.max()), float(d.mean())


_KEYWORDS = set("False None True and as assert async await break class continue def del elif else except finally for "
                "from global if import in is lambda nonlocal not or pass raise return try while with yield".split())


def _keys(times, p, q, slack, degrees):
    """The keys to keep so that what's between them is as good as the rest."""
    keep, todo = {0, len(times) - 1}, [(0, len(times) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        s = ((times[a + 1:b] - times[a]) / (times[b] - times[a]))[:, None]
        off = np.abs(p[a] * (1 - s) + p[b] * s - p[a + 1:b]).max(1) / slack
        m = q[a] * (1 - s) + (q[b] if q[a] @ q[b] > 0 else -q[b]) * s
        m = m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)
        bend = 2 * np.degrees(np.arccos(np.clip(np.abs((m * q[a + 1:b]).sum(1)), 0, 1))) / degrees
        worst = np.maximum(off, bend)
        k = int(np.argmax(worst))
        if worst[k] > 1:
            keep.add(a + 1 + k)
            todo += [(a, a + 1 + k), (a + 1 + k, b)]
    return sorted(keep)


def _strewn(tris, count):
    """Places spread evenly over triangles."""
    rng = np.random.default_rng(7)
    area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
    if not area.sum():
        return tris[:, 0]
    k = rng.choice(len(tris), count, p=area / area.sum())
    u, v = rng.random((2, count, 1))
    over = u + v > 1
    u, v = np.where(over, 1 - u, u), np.where(over, 1 - v, v)
    t = tris[k]
    return t[:, 0] + (t[:, 1] - t[:, 0]) * u + (t[:, 2] - t[:, 0]) * v


def _away(points, tris):
    """How far each point is from the nearest triangle."""
    if not len(tris):
        return np.full(len(points), np.inf)
    mid = tris.mean(1)
    wide = np.linalg.norm(tris - mid[:, None], axis=2).max(1)
    a, ab, ac = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    n = np.cross(ab, ac)
    nn = np.maximum((n * n).sum(1), 1e-30)
    out = np.empty(len(points))
    step = max(1, int(2e6 // len(tris)))
    for k in range(0, len(points), step):
        some = points[k:k + step]
        d2 = (some**2).sum(1)[:, None] + (mid**2).sum(1) - 2 * some @ mid.T
        d = np.sqrt(np.maximum(d2, 0))
        i, j = np.nonzero(d - wide <= (d + wide).min(1)[:, None] + 1e-9)      # (no others can be the nearest)
        p, m = some[i], n[j]
        ap = p - a[j]
        v = (np.cross(ap, ac[j]) * m).sum(1) / nn[j]
        w = (np.cross(ab[j], ap) * m).sum(1) / nn[j]
        best = np.where((v >= 0) & (w >= 0) & (v + w <= 1), (ap * m).sum(1)**2 / nn[j], np.inf)
        for c in range(3):
            o = tris[j, c]
            e = tris[j, (c + 1) % 3] - o
            q = p - o
            s = np.clip((q * e).sum(1) / np.maximum((e * e).sum(1), 1e-30), 0, 1)
            best = np.minimum(best, ((q - s[:, None] * e)**2).sum(1))
        least = np.full(len(some), np.inf)
        np.minimum.at(least, i, best)
        out[k:k + step] = np.sqrt(least)
    return out


# --------------------------------------------------------------------------- lines of code

WIDE = 112


def _wrap(line, wide=WIDE):
    """A long call or list over several lines, broken after commas: never inside a point, nor inside a string."""
    if len(line) <= wide:
        return [line]
    inset = len(line) - len(line.lstrip())
    opens, points, quote = [], [], False                 # (a point: brackets with nothing in brackets inside them)
    breaks, inner = [], []
    for k, c in enumerate(line):
        if c == "'":
            quote = not quote
        elif quote:
            continue
        elif c in "([{":
            if inner:
                inner[-1] = False
            opens.append(k)
            inner.append(True)
        elif c in ")]}" and opens:
            start = opens.pop()
            if inner.pop() and k - start < wide - inset - 12:
                points.append((start, k))
        elif c == "," and line[k + 1:k + 2] == " ":
            breaks.append(k + 1)
    inside = np.zeros(len(line) + 1, bool)
    for a, b in points:
        inside[a:b] = True
    breaks = [k for k in breaks if not inside[k - 1]]
    out, start, pad = [], 0, ""
    while len(pad) + len(line) - start > wide:
        fits = [k for k in breaks if start < k <= start + wide - len(pad)]
        if not fits:
            break
        out.append(pad + line[start:fits[-1]])
        start, pad = fits[-1] + 1, " " * (inset + 8)
    return out + [pad + line[start:]]


def _loop(names, items):
    out = ["    for " + names + " in ("]
    for k, item in enumerate(items):
        item += "," if k < len(items) - 1 or len(items) == 1 else ""
        if len(out[-1]) + len(item) + 3 > WIDE and k:
            out.append(" " * 12)
        out[-1] += ("" if out[-1].endswith(("(", " " * 12)) and not out[-1].endswith(", ") else " ") + item
    return out[:-1] + _wrap(out[-1] + "):")


def _lines(text, wide=110):
    return [text[k:k + wide] for k in range(0, len(text), wide)]


def _fill(text, wide=112):
    out, line = [], ""
    for w in text.split():
        if len(line) + len(w) + 1 > wide:
            out.append(line)
            line = ""
        line = (line + " " + w).strip()
    return out + [line]
