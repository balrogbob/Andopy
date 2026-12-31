"""Models written as code: what the files convert.py writes are made with, and good for writing one by hand.

    from procibattle.made import Made

    COLOURS = {"iron": ("metal", (0.20, 0.20, 0.22)), "flame": ("lit", (1.0, 0.8, 0.3), 1.0)}

    def build():
        m = Made("lantern", COLOURS, smooth=40)
        body = m.part("body")
        body.cylinder(0.12, 0.10, 0.03, "iron", sides=12, at=(0, 0.015, 0))
        for x, z in ((-0.08, -0.08), (0.08, -0.08), (0.08, 0.08), (-0.08, 0.08)):
            body.box((0.01, 0.2, 0.01), "iron", at=(x, 0.13, z))
        body.ball(0.03, "flame", at=(0, 0.12, 0))
        lid = m.part("lid", at=(0, 0.23, 0.08), parent="body")      # a part of its own turns about its `at`
        lid.box((0.2, 0.01, 0.2), "iron", at=(0, 0, -0.08))
        m.clip("open", {"lid": [(0.0, None, (0, 0, 0)), (0.5, None, (0, -70, 0))]}, loop=False)
        return m

Metres, +Y up, +Z ahead, -X to its right. A colour is (material, (red, green, blue)) or (material, colour, glow):
the materials are hifi.surfaces', colours 0 to 1 as on a screen. `at` is a shape's middle; `turn` is degrees
(about Y, then X, then Z). A Made gives

    m.model()             a mesh.Model with an atlas of its own, as the kits' are: for procgen.Rig and Static, the Game
                          Maker, the sprite renderer and the exporters. m.clips(): its clips, for a Rig
    m.solid()             a hifi.geo.Solid, for hifi_view; m.arrays() and m.pose(clip, t): with its bones
    register(path)        "mine/lantern" for registry.build and the Game Maker, from a file with a build() in it

Needs numpy.
"""
import base64
import hashlib
import math
import os
import re
import struct
import zlib

import numpy as np

from . import atlas, registry
from .mesh import Mesh, Model, triangulate

KIT = "mine"
PICTURE = 256                                            # pixels a side of a tile with a picture on it, at most


# --------------------------------------------------------------------------- places and turns

def turned(turn=(0.0, 0.0, 0.0)):
    """The 3x3 matrix of a turn: degrees about Z, then X, then Y (as hifi.geo.place has it; given as Y, X, Z)."""
    y, x, z = (math.radians(v) for v in turn)
    cy, sy, cx, sx, cz, sz = math.cos(y), math.sin(y), math.cos(x), math.sin(x), math.cos(z), math.sin(z)
    return (np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
            @ np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]))


def turn_of(m):
    """The turn (degrees about Y, X, Z) of a 3x3 matrix that only turns."""
    x = math.asin(min(1.0, max(-1.0, -m[1][2])))
    if abs(m[1][2]) < 0.999999:
        y, z = math.atan2(m[0][2], m[2][2]), math.atan2(m[1][0], m[1][1])
    else:
        y, z = math.atan2(-m[2][0], m[0][0]), 0.0
    return tuple(math.degrees(v) for v in (y, x, z))


def _euler(m):
    """mesh.euler's angles (radians) for a 3x3 matrix: the ones a mesh.Part keeps."""
    y = math.asin(min(1.0, max(-1.0, -m[2][0])))
    if abs(m[2][0]) < 0.999999:
        return math.atan2(m[2][1], m[2][2]), y, math.atan2(m[1][0], m[0][0])
    return math.atan2(-m[1][2], m[1][1]), y, 0.0


def _quat(m):
    """(x, y, z, w) of a 3x3 matrix that only turns."""
    k = np.array([[m[0, 0] - m[1, 1] - m[2, 2], 0, 0, 0],
                  [m[0, 1] + m[1, 0], m[1, 1] - m[0, 0] - m[2, 2], 0, 0],
                  [m[0, 2] + m[2, 0], m[1, 2] + m[2, 1], m[2, 2] - m[0, 0] - m[1, 1], 0],
                  [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], m[0, 0] + m[1, 1] + m[2, 2]]]) / 3.0
    return np.linalg.eigh(k)[1][:, -1]


def _unquat(q):
    x, y, z, w = q / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _mat(at, turn):
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = turned(turn), at
    return m


# --------------------------------------------------------------------------- shapes: (points, polygons), facing out

def shape_box(size, top=(1.0, 1.0), shift=(0.0, 0.0), bevel=0.0):
    """A box round the middle: its top may be smaller (x, z) and slid aside, or its edges cut off by bevel metres."""
    hx, hy, hz = (float(v) / 2 for v in size)
    if bevel:
        b, p, ids = float(bevel), [], {}
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    for a in range(3):                   # the corner's point on the face that looks along axis a
                        q = [sx * (hx - b), sy * (hy - b), sz * (hz - b)]
                        q[a] = (sx, sy, sz)[a] * (hx, hy, hz)[a]
                        ids[(sx, sy, sz), a] = len(p)
                        p.append(q)
        faces = []
        for a in range(3):
            u, v = (a + 1) % 3, (a + 2) % 3
            for s in (-1, 1):
                def corner(su, sv, a=a, s=s, u=u, v=v):
                    k = [0, 0, 0]
                    k[a], k[u], k[v] = s, su, sv
                    return tuple(k)
                loop = [(-1, -1), (1, -1), (1, 1), (-1, 1)][::s]
                faces.append([ids[corner(*c), a] for c in loop])
                for t in (-1, 1):                        # the cut edges along axis v, between the faces a and u
                    c0, c1 = [0, 0, 0], [0, 0, 0]
                    c0[a] = c1[a] = s
                    c0[u] = c1[u] = t
                    c0[v], c1[v] = -1, 1
                    c0, c1 = tuple(c0), tuple(c1)
                    faces.append([ids[c0, a], ids[c0, u], ids[c1, u], ids[c1, a]][::s * t])
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    faces.append([ids[(sx, sy, sz), a] for a in range(3)][::sx * sy * sz])
        return np.array(p), faces
    tx, tz = hx * top[0], hz * top[1]
    p = [(x * hx, -hy, z * hz) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    p += [(x * tx + shift[0], hy, z * tz + shift[1]) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return np.array(p, float), [[0, 1, 2, 3], [7, 6, 5, 4], [1, 0, 4, 5], [2, 1, 5, 6], [3, 2, 6, 7], [0, 3, 7, 4]]


def shape_lathe(profile, sides=16, ends=(True, True), phase=0.0, squash=(1.0, 1.0), loop=False):
    """A profile [(radius, height), ...] turned round Y. Going up, it faces out; going down, in. ends: whether the
    first and last rings are filled in. loop: the last joins the first (a tyre). phase: degrees to the first corner."""
    a = np.radians(phase) + 2 * np.pi * np.arange(sides) / sides
    p, rings = [], []
    for r, h in profile:
        if abs(r) < 1e-9:
            rings.append([len(p)] * sides)
            p.append((0.0, h, 0.0))
        else:
            rings.append(list(range(len(p), len(p) + sides)))
            p += [(r * c * squash[0], h, r * s * squash[1]) for c, s in zip(np.cos(a), np.sin(a))]
    faces = []
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if loop else [])
    for lo, hi in pairs:
        for i in range(sides):
            k = (i + 1) % sides
            q = [lo[i], hi[i], hi[k], lo[k]]
            q = [v for n, v in enumerate(q) if v != q[n - 1]]
            if len(q) > 2:
                faces.append(q)
    if not loop:
        if ends[0] and rings[0][0] != rings[0][1]:
            faces.append(list(rings[0]))
        if ends[1] and rings[-1][0] != rings[-1][1]:
            faces.append(list(rings[-1])[::-1])
    return np.array(p, float), faces


def shape_ball(radius, rows=8, sides=12, phase=0.0):
    """A ball, or with three radii an egg."""
    rx, ry, rz = (radius,) * 3 if np.isscalar(radius) else radius
    a = -np.pi / 2 + np.pi * np.arange(rows + 1) / rows
    r = np.cos(a)
    r[[0, -1]] = 0.0
    p, f = shape_lathe(list(zip(r, np.sin(a))), sides, phase=phase)
    return p * (rx, ry, rz), f


def shape_prism(outline, height):
    """An outline [(x, z), ...] of any shape, that thick, round the middle."""
    o = [(float(x), float(z)) for x, z in outline]
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(o, o[1:] + o[:1])) < 0:
        o.reverse()
    n, h = len(o), height / 2
    p = [(x, -h, z) for x, z in o] + [(x, h, z) for x, z in o]
    faces = [list(range(n)), list(range(2 * n - 1, n - 1, -1))]
    return np.array(p), faces + [[(i + 1) % n, i, i + n, (i + 1) % n + n] for i in range(n)]


def newell(p):
    """A polygon's normal, as long as twice its area."""
    q = np.roll(p, -1, 0)
    return np.cross(p - p[0], q - p[0]).sum(0)


def cut(points, faces):
    """Polygons (flat, but not always convex) as triangles (t, 3) of points' numbers."""
    out = []
    for f in faces:
        if len(f) == 3:
            out.append(f)
            continue
        p = points[f]
        n = newell(p)
        if len(f) == 4 or not n.any():
            c = [np.dot(np.cross(p[i] - p[i - 1], p[(i + 1) % len(f)] - p[i]), n) for i in range(len(f))]
            if min(c) >= 0 or not n.any():
                out += [(f[0], f[i], f[i + 1]) for i in range(1, len(f) - 1)]
                continue
        a = int(np.argmax(np.abs(n)))
        u, v = ((1, 2), (2, 0), (0, 1))[a]
        flat = [(float(q[u]), float(q[v])) for q in p]
        if n[a] < 0:
            flat = [(x, -y) for x, y in flat]
        out += [(f[i], f[j], f[k]) for i, j, k in triangulate(flat)]
    return np.array(out, np.int64).reshape(-1, 3)


# --------------------------------------------------------------------------- data too big to write out

def pack(points, tris, uv=None, bones=None, weights=None):
    """Points and triangles (and places in a picture; and two bones for each point, with the second's weight) as a
    short text. Points come back to within 1/60000 of the whole."""
    p = np.asarray(points, float).reshape(-1, 3)
    lo, size = p.min(0), np.maximum(np.ptp(p, 0), 1e-9)
    flags = (uv is not None) | (bones is not None) << 1
    out = [struct.pack("<BII6f", flags, len(p), len(tris), *lo, *size)]
    q = np.round((p - lo) / size * 65535).astype("<u2")
    out.append(np.diff(q, axis=0, prepend=np.zeros((1, 3), "<u2")).astype("<u2").T.tobytes())
    out.append(np.diff(np.asarray(tris, "<i4").ravel(), prepend=0).astype("<i4").tobytes())
    if uv is not None:
        out.append(np.round(np.clip(uv, 0, 1) * 65535).astype("<u2").T.tobytes())
    if bones is not None:
        out.append(np.asarray(bones, np.uint8).T.tobytes())
        out.append(np.round(np.asarray(weights, float) * 255).astype(np.uint8).tobytes())
    return base64.b85encode(zlib.compress(b"".join(out), 9)).decode()


def unpack(text):
    """(points, triangles, uv, bones, weights) of pack's text; None for what wasn't given."""
    d = zlib.decompress(base64.b85decode(re.sub(r"\s", "", text)))
    flags, n, t, *box = struct.unpack_from("<BII6f", d)
    k = struct.calcsize("<BII6f")

    def take(kind, count):
        nonlocal k
        a = np.frombuffer(d, kind, count, k)
        k += a.nbytes
        return a
    q = np.cumsum(take("<u2", 3 * n).reshape(3, n).T.astype(np.int64), axis=0) % 65536
    p = q / 65535 * np.array(box[3:]) + np.array(box[:3])
    tris = np.cumsum(take("<i4", 3 * t).astype(np.int64)).reshape(-1, 3)
    uv = take("<u2", 2 * n).reshape(2, n).T / 65535 if flags & 1 else None
    bones = take(np.uint8, 2 * n).reshape(2, n).T.astype(np.int64) if flags & 2 else None
    return p, tris, uv, bones, take(np.uint8, n) / 255 if flags & 2 else None


def pack_picture(image, colours=64):
    """An (h, w, 3 or 4) uint8 picture as a short text, in that many colours."""
    h, w = image.shape[:2]
    a = image.reshape(-1, image.shape[2]).astype(float)
    if a.shape[1] == 3:
        a = np.column_stack([a, np.full(len(a), 255.0)])
    clear = a[:, 3] < 128
    pal, which = fewer(a[:, :3], colours - 1)
    which = np.where(clear, len(pal), which).astype(np.uint8)
    rgb = np.vstack([np.round(pal), a[clear, :3].mean(0).round()[None] if clear.any() else np.zeros((1, 3))])
    d = struct.pack("<HHB", w, h, len(rgb)) + rgb.astype(np.uint8).tobytes() + which.tobytes()
    return base64.b85encode(zlib.compress(d, 9)).decode()


def unpack_picture(text):
    """The (h, w, 4) uint8 picture of pack_picture's text."""
    d = zlib.decompress(base64.b85decode(re.sub(r"\s", "", text)))
    w, h, n = struct.unpack_from("<HHB", d)
    rgb = np.frombuffer(d, np.uint8, 3 * n, 5).reshape(n, 3)
    pal = np.column_stack([rgb, np.full(n, 255, np.uint8)])
    pal[-1, 3] = 0
    return pal[np.frombuffer(d, np.uint8, w * h, 5 + 3 * n)].reshape(h, w, 4)


def fewer(rgb, most, weights=None):
    """(colours, which each is): at most so many colours for (n, 3) of them, by halving the widest box."""
    rgb = np.asarray(rgb, float)
    q, back = np.unique(np.round(rgb).astype(np.int64), axis=0, return_inverse=True)
    w = np.bincount(back.ravel(), weights)
    boxes = [np.arange(len(q))]
    while len(boxes) < most:
        spread = [np.ptp(q[b], 0).max() * math.sqrt(w[b].sum()) if len(b) > 1 else 0 for b in boxes]
        k = int(np.argmax(spread))
        if spread[k] <= 0:
            break
        b = boxes.pop(k)
        a = int(np.argmax(np.ptp(q[b], 0)))
        b = b[np.argsort(q[b, a], kind="stable")]
        c = np.cumsum(w[b])
        at = min(max(int(np.searchsorted(c, c[-1] / 2)), 1), len(b) - 1)
        boxes += [b[:at], b[at:]]
    pal, which = [], np.zeros(len(q), np.int64)
    for k, b in enumerate(boxes):
        ww = np.maximum(w[b], 1e-9)
        pal.append((q[b] * ww[:, None]).sum(0) / ww.sum())
        which[b] = k
    return np.array(pal), which[back.ravel()]


# --------------------------------------------------------------------------- normals

def crease_normals(p, degrees):
    """Corner normals (t, 3, 3) of triangles p (t, 3, 3): smooth where they meet at less than so many degrees."""
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]).astype(float)
    unit = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    out = np.repeat(unit[:, None], 3, 1)
    if degrees <= 0 or not len(p):
        return out
    flat = p.reshape(-1, 3).astype(float)
    grain = max(float(np.ptp(flat, 0).max()) * 2e-6, 1e-7)
    _, spot = np.unique(np.round(flat / grain).astype(np.int64), axis=0, return_inverse=True)
    order = np.argsort(spot.ravel(), kind="stable")
    count = np.bincount(spot.ravel())
    start = np.concatenate([[0], np.cumsum(count)[:-1]])
    mine = np.repeat(np.arange(len(flat)), count[spot.ravel()])          # each corner with each at the same spot
    first = np.repeat(start[spot.ravel()], count[spot.ravel()])
    step = np.arange(len(mine)) - np.repeat(np.cumsum(count[spot.ravel()]) - count[spot.ravel()], count[spot.ravel()])
    other = order[first + step]
    near = np.einsum("ij,ij->i", unit[mine // 3], unit[other // 3]) > math.cos(math.radians(degrees))
    e1 = flat[other - other % 3 + (other + 1) % 3] - flat[other]
    e2 = flat[other - other % 3 + (other + 2) % 3] - flat[other]
    wide = np.arccos(np.clip((e1 * e2).sum(1) / np.maximum(
        np.linalg.norm(e1, axis=1) * np.linalg.norm(e2, axis=1), 1e-20), -1, 1))      # (by how wide its corner is)
    add = unit[other // 3] * (wide * near)[:, None]
    total = np.stack([np.bincount(mine, add[:, k], len(flat)) for k in range(3)], 1)
    size = np.linalg.norm(total, axis=1, keepdims=True)
    return np.where(size > 1e-9, total / np.maximum(size, 1e-12), out.reshape(-1, 3)).reshape(-1, 3, 3)


# --------------------------------------------------------------------------- a model

class Piece:
    """A part of a Made: shapes in its own space, that move as one. Every shape takes a colour's name; at (where its
    middle goes), turn (degrees about Y, X, Z) and, for sheets seen from behind too, both=True."""

    def __init__(self, made, name, at, turn, parent):
        self.made, self.name, self.at, self.turn, self.parent = made, name, tuple(at), tuple(turn), parent
        self.shapes = []                                 # [(triangles (t, 3, 3), uv (t, 3, 2) or None, colour)]

    def _add(self, shape, colour, at, turn, both=False, uv=None, mirror=False):
        self.made.look(colour)
        p, faces = shape
        tris = cut(p, faces) if isinstance(faces, list) else faces
        if mirror:
            p, tris = p * (-1, 1, 1), tris[:, ::-1]
        q = (p @ turned(turn).T + at)[tris]
        uv = None if uv is None else np.asarray(uv)[tris]
        self.shapes.append((q, uv, colour))
        if both:
            self.shapes.append((q[:, ::-1], None if uv is None else uv[:, ::-1], colour))
        return self

    def box(self, size, colour, at=(0, 0, 0), turn=(0, 0, 0), top=(1, 1), shift=(0, 0), bevel=0.0):
        """size (x, y, z); top: how much of its (x, z) the top keeps; shift: how far the top's slid; bevel: metres."""
        return self._add(shape_box(size, top, shift, bevel), colour, at, turn)

    def cylinder(self, bottom, top, height, colour, sides=16, at=(0, 0, 0), turn=(0, 0, 0), ends=(True, True),
                 phase=0.0, squash=(1, 1), both=False):
        """Radii at the bottom and top (0: a cone), along Y. ends: whether it's closed there."""
        s = shape_lathe([(bottom, -height / 2), (top, height / 2)], sides, ends, phase, squash)
        return self._add(s, colour, at, turn, both)

    def lathe(self, profile, colour, sides=16, at=(0, 0, 0), turn=(0, 0, 0), ends=(True, True), phase=0.0,
              squash=(1, 1), loop=False, both=False):
        """[(radius, height), ...] turned round Y: going up it faces out, going down in. loop: a ring, as a tyre is."""
        return self._add(shape_lathe(profile, sides, ends, phase, squash, loop), colour, at, turn, both)

    def ball(self, radius, colour, rows=8, sides=12, at=(0, 0, 0), turn=(0, 0, 0), phase=0.0):
        """radius: one number, or (x, y, z)."""
        return self._add(shape_ball(radius, rows, sides, phase), colour, at, turn)

    def prism(self, outline, height, colour, at=(0, 0, 0), turn=(0, 0, 0)):
        """An outline [(x, z), ...] so thick along Y."""
        return self._add(shape_prism(outline, height), colour, at, turn)

    def flat(self, points, colour, at=(0, 0, 0), turn=(0, 0, 0), both=False):
        """One flat polygon, [(x, y, z), ...] anticlockwise seen from its front."""
        return self._add((np.array(points, float), [list(range(len(points)))]), colour, at, turn, both)

    def mesh(self, points, faces, colour, at=(0, 0, 0), turn=(0, 0, 0), both=False, uv=None, mirror=False):
        """Anything: points [(x, y, z), ...] and faces [(a, b, c, ...), ...]. uv: a place in the picture for each
        point. mirror: left for right."""
        return self._add((np.array(points, float).reshape(-1, 3), [list(f) for f in faces]), colour, at, turn, both,
                         uv, mirror)

    def packed(self, text, colour, at=(0, 0, 0), turn=(0, 0, 0), both=False, mirror=False):
        """mesh, from pack's text."""
        p, tris, uv, _, _ = unpack(text)
        return self._add((p, tris), colour, at, turn, both, uv, mirror)


class Made:
    """See the module. colours: {name: (material, (r, g, b)[, glow])}; pictures: {name: pack_picture's text}, used as
    colours are; smooth: edges bent less than so many degrees are drawn round (0: every face flat)."""

    def __init__(self, name, colours, pictures=None, smooth=0.0):
        self.name, self.smooth = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "model", float(smooth)
        self.colours, self._texts = dict(colours), dict(pictures or {})
        self.pictures = {k: unpack_picture(v) for k, v in self._texts.items()}
        self.parts, self.motions, self.skins = {}, {}, []
        self._layout = self._model = self._clips = None
        self.meta = {}                                   # what else its models say of themselves (joints, not_floor)
        self.covered = {}                                # colours that are drawn as what they're of: {name: how many
        #                                                  of hifi.surfaces' pictures a tile is across}
        self.building, self.mark = None, ""              # the joinery.Building it's of; and of its file's text

    def look(self, colour):
        """(material, (r, g, b), glow) of a colour's name."""
        if colour in self.pictures:
            return "paint", (1.0, 1.0, 1.0), 0.0
        try:
            c = self.colours[colour]
        except KeyError:
            raise KeyError(f"{self.name} has no colour {colour!r}: use one of {sorted(self.colours)}") from None
        return c[0], tuple(c[1]), float(c[2]) if len(c) > 2 else 0.0

    def part(self, name, at=(0, 0, 0), turn=(0, 0, 0), parent=None):
        """A new part: at and turn place it in its parent's space."""
        if name in self.parts:
            raise ValueError(f"{self.name} has a part {name!r} already")
        if parent is not None and parent not in self.parts:
            raise ValueError(f"part {name!r}: there's no parent {parent!r} (yet)")
        p = self.parts[name] = Piece(self, name, at, turn, parent)
        return p

    def skin(self, text, bones, colour, both=False):
        """A skin over parts used as bones: pack's text, in the model's space as built, with two of `bones` a point."""
        self.look(colour)
        p, tris, uv, b, w = unpack(text)
        for n in bones:
            if n not in self.parts:
                raise ValueError(f"skin: there's no part {n!r}")
        self.skins.append((p, tris, uv, b, w, list(bones), colour, both))

    def clip(self, name, tracks, loop=True, length=None):
        """How it moves: {part: [(seconds, at or None, turn or None), ...]}, each in place of the part's own."""
        for n in tracks:
            if n not in self.parts:
                raise ValueError(f"clip {name!r}: there's no part {n!r}")
        end = max([k[-1][0] for k in tracks.values() if k], default=0.0)
        self.motions[name] = (tracks, loop, float(length or end or 1.0))

    # ----------------------------------------------------------------------- places
    def places(self, clip=None, t=0.0):
        """{part: 4x4 matrix in the model's space}, as built or at a time of a clip."""
        tracks, loop, length = self.motions[clip] if clip else ({}, False, 1.0)
        t = t % length if loop else min(max(t, 0.0), length)
        out = {}
        for n, p in self.parts.items():
            m = self._local(p, tracks.get(n), t)
            out[n] = m if p.parent is None else out[p.parent] @ m
        return out

    @staticmethod
    def _local(p, keys, t):
        if not keys:
            return _mat(p.at, p.turn)
        k = 0
        while k + 1 < len(keys) and keys[k + 1][0] <= t:
            k += 1
        a = keys[k]
        b = keys[min(k + 1, len(keys) - 1)]
        f = min(max((t - a[0]) / (b[0] - a[0]), 0.0), 1.0) if b[0] > a[0] else 0.0
        at = [np.asarray(p.at if q[1] is None else q[1], float) for q in (a, b)]
        ta, tb = (p.turn if q[2] is None else q[2] for q in (a, b))
        m = np.eye(4)
        m[:3, 3] = at[0] * (1 - f) + at[1] * f
        if tuple(ta) == tuple(tb) or f == 0.0:
            m[:3, :3] = turned(ta)
        else:
            qa, qb = _quat(turned(ta)), _quat(turned(tb))
            m[:3, :3] = _unquat(qa * (1 - f) + (qb if qa @ qb > 0 else -qb) * f)
        return m

    # ----------------------------------------------------------------------- as a mesh.Model
    @property
    def layout(self):
        """Its own atlas: a tile for each colour and picture. The name has a sum of what's in it, for what's kept."""
        if self._layout is None:
            names = list(self.colours) + [n for n in self.pictures if n not in self.colours]
            cols = max(1, math.ceil(math.sqrt(len(names))))
            key = hashlib.sha1(repr((names, sorted(self.colours.items()), sorted(self._texts.items()),
                                     *([sorted(self.covered.items())] if self.covered else []))).encode())
            colours = {n: tuple(int(round(min(max(v, 0), 1) * 255)) for v in self.look(n)[1]) for n in self.colours}
            for n, img in self.pictures.items():
                seen = img[img[..., 3] > 127][:, :3]
                colours[n] = tuple(int(v) for v in (seen.mean(0) if len(seen) else (128, 128, 128)))
            lay = atlas.Layout(
                f"made_{self.name}_{key.hexdigest()[:10]}", names, cols, max(1, math.ceil(len(names) / cols)), colours,
                unlit={n for n in self.colours if self.look(n)[2] > 0}, graphic=set(self.pictures),
                cutout={n for n, img in self.pictures.items() if (img[..., 3] < 128).any()})
            lay.smooth, lay.paint = self.smooth, self._paint
            self._layout = atlas.register_layout(lay)
        return self._layout

    def _paint(self, tile=64, style="textured"):
        """The atlas's picture (texgen.atlas_image asks for it)."""
        lay = self.layout
        if self.pictures:
            tile = min(max(tile, max(max(i.shape[:2]) for i in self.pictures.values())),
                       max(32, 4096 // max(lay.cols, lay.rows)))
        if self.covered and style == "textured":
            tile = max(tile, min(256, 2048 // max(lay.cols, lay.rows)))
        out = np.full((lay.rows * tile, lay.cols * tile, 4 if lay.cutout else 3), 255, np.uint8)
        at = np.clip(((np.arange(tile) + 0.5) / tile - atlas.PAD) / (1 - 2 * atlas.PAD), 0, 0.9999)
        for n in lay.slots:
            c, r = lay.cell(n)
            to = out[r * tile:(r + 1) * tile, c * tile:(c + 1) * tile]
            if style == "clay":
                to[..., :3] = 190
            elif n in self.pictures and style == "textured":
                img = self.pictures[n]
                j, i = (at * img.shape[0]).astype(int), (at * img.shape[1]).astype(int)
                to[:] = img[j][:, i, :to.shape[2]]
            else:
                to[..., :3] = lay.colours[n]
                if n in self.covered and style == "textured":
                    to[..., :3] = np.clip(to[..., :3] * self._cover(n, tile)[..., None], 0, 255)
        return out

    def _cover(self, n, tile):
        """How light each pixel of a colour's tile is: its material's picture, lit from above; round its edges too."""
        from .hifi import surfaces
        shade, relief = surfaces.pictures()
        k, size = surfaces.INDEX[self.look(n)[0]], shade.shape[1]
        light = shade[k, ..., :3].mean(2) / 255.0 * np.clip(1.0 + 0.8 * (relief[k, ..., 1] / 127.5 - 1.0), 0.3, 1.5)
        fine = max(1, round(size * self.covered[n] / tile))                          # (pixels of it to one of these)
        at = ((np.arange(tile * fine) + 0.5) / (tile * fine) - atlas.PAD) / (1 - 2 * atlas.PAD) * self.covered[n]
        at = np.floor(at * size).astype(int) % size
        return light[at][:, at].reshape(tile, fine, tile, fine).mean((1, 3))

    def _pieces(self):
        """{part: [(triangles, uv or None, colour, bones or None), ...]}: skins cut up between the bones they follow
        most, each corner knowing (the first, the second, the second's weight)."""
        out = {n: [(*s, None) for s in p.shapes] for n, p in self.parts.items()}
        if not self.skins:
            return out
        back = {n: np.linalg.inv(m) for n, m in self.places().items()}
        for p, tris, uv, b, w, bones, colour, both in self.skins:
            main = np.where(w > 0.5, b[:, 1], b[:, 0])[tris]
            own = np.where((main[:, 1] == main[:, 2]), main[:, 1], main[:, 0])
            for k in np.unique(own):
                t = tris[own == k]
                for turn in (t, t[:, ::-1])[:2 if both else 1]:
                    m = back[bones[k]]
                    soft = [[(bones[b[v, 0]], bones[b[v, 1]], float(w[v])) for v in f] for f in turn]
                    out[bones[k]].append(((p @ m[:3, :3].T + m[:3, 3])[turn], None if uv is None else uv[turn],
                                          colour, soft))
        return out

    def model(self):
        """A mesh.Model (a new one every time; its meshes are shared)."""
        if self._model is None:
            meshes = {}
            for n, shapes in self._pieces().items():
                mesh, soft = Mesh(), []
                for q, uv, colour, s in shapes:
                    q = q.tolist()
                    uv = [((0.5, 0.5),) * 3] * len(q) if uv is None else uv.tolist()
                    mesh.tris += [(tuple(a), tuple(b), tuple(c), tuple(ua), tuple(ub), tuple(uc), colour)
                                  for (a, b, c), (ua, ub, uc) in zip(q, uv)]
                    soft += s or [((n, n, 0.0),) * 3] * len(q)
                if self.skins:
                    mesh.soft = soft
                meshes[n] = mesh
            self._model = meshes
        return self._framed(self.places())

    def _framed(self, places):
        m = Model(self.name, {"atlas": self.layout.name, "kit": KIT, "asset": self.name, "variant": "default",
                              "seed": 0, "soft": bool(self.skins), **self.meta})
        m.made = self                                    # (procgen.clips asks it for its clips)
        for n, p in self.parts.items():
            local = places[n] if p.parent is None else np.linalg.inv(places[p.parent]) @ places[n]
            m.add(n, self._model[n], tuple(local[:3, 3].tolist()), _euler(local[:3, :3].tolist()), p.parent)
        return m

    def clips(self, fps=15):
        """{name: {"models", "fps", "loop"}} for a Rig: always with an "idle"."""
        if self._clips is None:
            self.model()
            out = {}
            for name, (_, loop, length) in self.motions.items():
                n = max(1, int(round(length * fps))) + (0 if loop else 1)
                out[name] = {"models": [self._framed(self.places(name, k / fps)) for k in range(n)], "fps": fps,
                             "loop": loop, "rigid": True}
            out.setdefault("idle", {"models": [self.model()], "fps": 1, "loop": True, "rigid": True})
            self._clips = out
        return self._clips

    # ----------------------------------------------------------------------- as a hifi Solid
    def _corners(self):
        """[(triangles in the model's space, uv, colour, part, soft), ...]"""
        at = self.places()
        return [(q @ at[n][:3, :3].T + at[n][:3, 3], uv, colour, n, soft)
                for n, shapes in self._pieces().items() for q, uv, colour, soft in shapes]

    def _lit(self):
        """(corners, normals): of everything, smooth across shapes that touch."""
        c = self._corners()
        if not c:
            return [], []
        nor = crease_normals(np.concatenate([q[0] for q in c]), self.smooth)
        return c, np.split(nor, np.cumsum([len(q[0]) for q in c])[:-1])

    def solid(self):
        """A hifi.geo.Solid of it as built. A picture becomes a colour at each corner."""
        from .hifi.geo import Solid
        s = Solid()
        for (q, uv, colour, _, _), nor in zip(*self._lit()):
            tint = None
            if uv is not None and colour in self.pictures:
                img = self.pictures[colour]
                j = np.minimum((np.clip(uv, 0, 1) * (img.shape[1], img.shape[0])).astype(int),
                               (img.shape[1] - 1, img.shape[0] - 1)).reshape(-1, 2)
                tint = img[j[:, 1], j[:, 0], :3] / 255.0
            s.add(q.reshape(-1, 3), nor.reshape(-1, 3), self.look(colour), np.arange(3 * len(q)), tint=tint)
        return s

    def arrays(self):
        """solid().arrays(), with "bones" and "weights" (n, 4): its parts, in order (see pose). For hifi_view.Thing."""
        a = self.solid().arrays()
        index = {n: k for k, n in enumerate(self.parts)}
        bones, weights = [], []
        for q, _, _, n, soft in self._corners():
            for f in soft or [((n, n, 0.0),) * 3] * len(q):
                for i, j, w in f:
                    bones.append((index[i], index[j], 0, 0))
                    weights.append((1.0 - w, w, 0, 0))
        a["bones"], a["weights"] = np.array(bones, np.float32), np.array(weights, np.float32)
        return a

    def pose(self, clip=None, t=0.0):
        """(parts, 3, 4) matrices that take it from as built to a time of a clip."""
        now, was = self.places(clip, t), self.places()
        return np.array([(now[n] @ np.linalg.inv(was[n]))[:3] for n in self.parts], np.float32)

    def bounds(self):
        """((x, y, z) least, most)."""
        p = np.concatenate([q[0].reshape(-1, 3) for q in self._corners()] or [np.zeros((1, 3))])
        return p.min(0), p.max(0)

    @property
    def triangles(self):
        return sum(len(q[0]) for q in self._corners())


# --------------------------------------------------------------------------- files

class _Asset(registry.Asset):
    """A Made in the registry. It's built as it's written: nothing is tidied or retiled."""

    def __init__(self, made, path):
        self.made, self.path = made, path
        super().__init__(KIT, made.name, lambda variant, seed: made.model(), ["default"], ("mine",), made.layout.name,
                         clips=lambda variant, seed: made.clips(), doc=f"made in {os.path.basename(path)}")

    def build(self, variant=None, seed=0, **kwargs):
        return self.made.model()

    def clips(self, variant=None, seed=0, **params):
        return self.made.clips()


def load(path):
    """The Made of a file with a build() in it. (It's a program: it's run.)"""
    with open(path, encoding="utf-8") as f:
        return load_text(f.read(), path)


def load_text(text, path="a model"):
    """The Made of such a file's text. Its build() may return a joinery.Building too: it's the .building of what this
    returns."""
    space = {"__name__": "procibattle_made", "__file__": path}
    exec(compile(text, path, "exec"), space)
    made = space["build"]() if callable(space.get("build")) else None
    if not isinstance(made, Made) and callable(getattr(made, "made", None)):
        made = made.made()
    if not isinstance(made, Made):
        raise ValueError(f"{path} has no build() that returns a Made or a Building")
    made.mark = hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]
    return made


def register(path):
    """Puts a file's model in the registry, as "mine/" and its name, in place of one of that name. Returns the asset."""
    registry.kits()                                      # (the rest first: they load when they're first asked for)
    a = _Asset(load(path), path)
    registry._ASSETS[a.id] = a
    return a


def forget():
    """Takes every "mine/" model out of the registry."""
    for k in [k for k, a in registry._ASSETS.items() if a.kit == KIT]:
        del registry._ASSETS[k]


def show(build):
    """What `python that_file.py` does: turns the model about in a window with Andopy, or writes it as a .glb."""
    import sys
    made = build()
    if len(sys.argv) < 2:
        try:
            from andopy_gui import bringin
        except ImportError:
            pass
        else:
            return bringin.show(made)
    out = sys.argv[1] if len(sys.argv) > 1 else made.name + ".glb"
    write_glb(made, out)
    print("wrote", out)


def write_glb(made, path):
    from . import gltf, pngio
    png = pngio.encode_png(made._paint())
    gltf.export(made.model(), path, texture_png=png, clips=made.clips() if made.motions else None)
