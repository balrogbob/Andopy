"""Reads FBX files (7.0 on, that's from 2011; binary, or as text) into modelin's Scene. modelin.read() calls it.

    scene = fbxin.scene("robot.fbx")
    top = fbxin.tree(data)             the file as it is: Branch of Branches, each with its name and values

What comes along: meshes with their materials, pictures (beside the file or inside it), corner colours, skins and clips.
It's all turned to y up, in metres. No part of it trusts the file: sizes are checked before they're believed.
"""
import math
import os
import re
import struct
import zlib

import numpy as np

from .modelin import Clip, Material, ModelError, Node, Prim, Scene, near_file, picture, srgb

MAGIC = b"Kaydara FBX Binary  \0"
SECOND = 46186158000                                     # how long one is, in the file's time
DEEP, MANY, MOST = 64, 4_000_000, 1 << 30                # levels; branches; bytes an array may unpack to


class Branch:
    """One of the file's records: name, values (numbers, text, bytes or arrays), and those in it."""
    __slots__ = ("name", "values", "inner")

    def __init__(self, name, values=(), inner=()):
        self.name, self.values, self.inner = name, list(values), list(inner)

    def all(self, name):
        return [b for b in self.inner if b.name == name]

    def one(self, name):
        return next((b for b in self.inner if b.name == name), None)

    def value(self, name, usual=None):
        b = self.one(name)
        return b.values[0] if b is not None and b.values else usual

    def numbers(self, name, kind=float):
        """The array in it with that name (empty if there's none)."""
        v = self.value(name)
        b = self.one(name)
        if v is None:
            return np.zeros(0, kind)
        if not isinstance(v, np.ndarray):                # (written one by one)
            v = [q for q in b.values if isinstance(q, (int, float))]
        return np.asarray(v).astype(kind)


# --------------------------------------------------------------------------- the file

def _whole():
    return ModelError("this FBX file isn't whole: open it in Blender (free) and export it again, as FBX or as .glb")


def _old(version):
    return ModelError(f"this FBX file is of an old kind ({version / 1000:.1f}): open it in a program that reads it and "
                      "export it again as FBX 2011 or newer, or as .glb (Blender reads from 7.1 on)")


_ONE = {b"Y": "<h", b"C": "<?", b"I": "<i", b"F": "<f", b"D": "<d", b"L": "<q", b"B": "<?"}
_ROW = {b"f": "<f4", b"d": "<f8", b"l": "<i8", b"i": "<i4", b"b": "u1", b"c": "u1"}


class _Binary:
    def __init__(self, data):
        self.data, self.count = data, 0
        self.version = struct.unpack_from("<I", data, 23)[0]
        self.head = struct.Struct("<QQQB" if self.version >= 7500 else "<IIIB")

    def top(self):
        return Branch("", (), self._row(27, len(self.data), 0)[0])

    def _row(self, at, end, deep):
        """Branches from a place on, up to an empty one: (them, where that ends)."""
        if deep > DEEP:
            raise _whole()
        out = []
        while at + self.head.size <= end:
            stop, n, size, k = self.head.unpack_from(self.data, at)
            at += self.head.size
            if stop == 0:
                break
            self.count += 1
            if not at + k + size <= stop <= end or self.count > MANY or n > size:
                raise _whole()
            name = self.data[at:at + k].decode("latin-1")
            at += k
            values = self._values(at, at + size, n)
            at += size
            out.append(Branch(name, values, self._row(at, stop, deep + 1)[0] if at < stop else ()))
            at = stop
        return out, at

    def _values(self, at, end, n):
        d, out = self.data, []
        for _ in range(n):
            kind = d[at:at + 1]
            at += 1
            if kind in _ONE:
                out.append(struct.unpack_from(_ONE[kind], d, at)[0])
                at += struct.calcsize(_ONE[kind])
            elif kind in (b"S", b"R"):
                size = struct.unpack_from("<I", d, at)[0]
                raw = d[at + 4:at + 4 + size]
                at += 4 + size
                out.append(raw if kind == b"R" else raw.decode("utf-8", "replace"))
            elif kind in _ROW:
                many, packed, size = struct.unpack_from("<III", d, at)
                raw, t = d[at + 12:at + 12 + size], np.dtype(_ROW[kind])
                at += 12 + size
                want = many * t.itemsize
                if want > MOST:
                    raise _whole()
                if packed:
                    raw = zlib.decompressobj().decompress(raw, want + 1) if want else b""
                if len(raw) != want:
                    raise _whole()
                out.append(np.frombuffer(raw, t))
            else:
                raise _whole()
            if at > end:
                raise _whole()
        return out


_SKIP = re.compile(r"(?:\s+|;[^\n]*)*")
_KEY = re.compile(r"([A-Za-z_][\w|]*)[ \t]*:")
_TEXT = re.compile(r'"([^"]*)"')
_WORD = re.compile(r"\*?[^\s,{}\":;]+(?![ \t]*:)")


def _written(text):
    """A text file's branches."""
    top, at, count = Branch(""), 0, 0
    way = [top]
    while True:
        at = _SKIP.match(text, at).end()
        if at >= len(text):
            break
        if text[at] == "}":
            if len(way) == 1:
                raise _whole()
            way.pop()
            at += 1
            continue
        m = _KEY.match(text, at)
        count += 1
        if m is None or count > MANY:
            raise _whole()
        at, b = m.end(), Branch(m[1])
        way[-1].inner.append(b)
        if b.name == "a" and way[-1].values[:1] and str(way[-1].values[0]).startswith("*"):
            end = text.find("}", at)
            try:
                row = np.array(text[at:end].replace("\n", " ").split(","), float)
            except ValueError:
                raise _whole() from None
            if way[-1].name == "KeyAttrDataFloat" and (row == np.round(row)).all() and (abs(row) < 2 ** 32).all():
                row = row.astype(np.int64).astype(np.uint32).view(np.float32).astype(float)    # (their bits, in text)
            way[-1].values, way[-1].inner = [row], []
            at = end
            continue
        while True:
            line = len(text) if (k := text.find("\n", at)) < 0 else k
            at = re.compile(r"[ \t\r]*").match(text, at).end()
            q = _TEXT.match(text, at)
            w = None if q else _WORD.match(text, at, line)
            if q:
                b.values.append(q[1].replace("&quot;", '"'))
                at = q.end()
            elif w:
                b.values.append(_number(w[0]))
                at = w.end()
            else:
                break
            k = _SKIP.match(text, at).end()
            if text[k:k + 1] != ",":
                break
            at = _SKIP.match(text, k + 1).end()
        k = _SKIP.match(text, at).end()
        if text[k:k + 1] == "{":
            way.append(b)
            at = k + 1
            if len(way) > DEEP:
                raise _whole()
    if len(way) > 1:
        raise _whole()
    return top


def _number(w):
    for kind in (int, float):
        try:
            return kind(w)
        except ValueError:
            pass
    return w


def tree(data):
    """(the top Branch, the version: 7400 is 7.4) of a file's bytes."""
    if data.startswith(MAGIC):
        if len(data) < 27:
            raise _whole()
        q = _Binary(data)
        if q.version < 7000:
            raise _old(q.version)
        try:
            return q.top(), q.version
        except (struct.error, zlib.error, ValueError) as e:
            raise e if isinstance(e, ModelError) else _whole() from None
    text = data.decode("utf-8", "replace").lstrip("\ufeff")
    if not re.search(r"FBXHeaderExtension\s*:", text[:4000]):
        raise _whole()
    found = re.search(r"FBXVersion\s*:\s*(\d+)", text[:8000])
    version = int(found[1]) if found else 0
    if version < 7000:
        raise _old(version)
    return _written(text), version


# --------------------------------------------------------------------------- what's in it

def _turn(deg, order=0):
    """A 4x4 of three turns about x, y and z, in one of the file's orders."""
    m = np.eye(4)
    if not any(deg):
        return m
    for a in ("xyz", "xzy", "yzx", "yxz", "zxy", "zyx", "xyz")[order if 0 <= order < 7 else 0]:
        a = "xyz".index(a)
        r, (i, j) = math.radians(deg[a]), ((1, 2), (2, 0), (0, 1))[a]
        q = np.eye(4)
        q[i, i] = q[j, j] = math.cos(r)
        q[j, i] = math.sin(r)
        q[i, j] = -q[j, i]
        m = q @ m
    return m


def _move(v):
    m = np.eye(4)
    m[:3, 3] = v
    return m


def _size(v):
    return np.diag([*v, 1.0])


def _whole_size(v):
    """v, with what's 0 nearly so: there's a way back from it."""
    v = np.asarray(v, float)
    return np.where(np.abs(v) < 1e-9, 1e-9, v)


class _Stand:
    """Where a node is in the one it's in, by the file's many numbers."""

    def __init__(self, p):
        def v(name, usual=(0.0, 0.0, 0.0)):
            return p(name, usual, 3)
        self.at, self.turned, self.sized = v("Lcl Translation"), v("Lcl Rotation"), v("Lcl Scaling", (1.0,) * 3)
        on = bool(p("RotationActive", 0))
        self.order = int(p("RotationOrder", 0)) if on else 0
        pivot, mid = v("RotationPivot"), v("ScalingPivot")
        self.before = _move(v("RotationOffset")) @ _move(pivot) @ (_turn(v("PreRotation")) if on else np.eye(4))
        self.after = (_turn(v("PostRotation")).T if on else np.eye(4)) @ _move(-pivot) @ _move(
            v("ScalingOffset")) @ _move(mid)
        self.back, self.inherit = _move(-mid), int(p("InheritType", 1))

    def matrix(self, at=None, turned=None, sized=None, over=None):
        """over: the size of the node it's in, which it may not take on as others do."""
        at, turned, sized = (a if b is None else b for a, b in
                             ((self.at, at), (self.turned, turned), (self.sized, sized)))
        turn, size = _turn(turned, self.order), _size(sized)
        m = _move(at) @ self.before @ turn @ self.after @ size @ self.back
        if over is not None and self.inherit != 1:       # (where it is stays as it was: only what's in it isn't sized)
            between = _size(over) if self.inherit == 0 else np.eye(4)
            m[:3, :3] = (_size(1.0 / _whole_size(over)) @ self.before @ turn @ between @ self.after @ size)[:3, :3]
        return m


class _Curve:
    """A number over time."""

    def __init__(self, b):
        self.t = b.numbers("KeyTime", np.int64) / SECOND
        self.v = b.numbers("KeyValueFloat")
        n = min(len(self.t), len(self.v))
        self.t, self.v = self.t[:n], self.v[:n]
        flags, data, many = b.numbers("KeyAttrFlags", np.int64), b.numbers("KeyAttrDataFloat"), \
            b.numbers("KeyAttrRefCount", np.int64)
        self.how, self.slopes = np.full(n, 4), np.zeros((n, 2))
        if len(flags) and len(many) == len(flags) and len(data) >= 4 * len(flags) and (many >= 0).all() \
                and many.sum() <= n:
            k = np.repeat(np.arange(len(flags)), many)
            self.how[:len(k)], self.slopes[:len(k)] = flags[k] & 14, data[:4 * len(flags)].reshape(-1, 4)[k, :2]
        good = np.isfinite(self.v).all() and np.isfinite(self.slopes).all() and (np.diff(self.t) >= 0).all()
        self.ok = n > 0 and bool(good)

    def at(self, t):
        ts, v = self.t, self.v
        k = int(np.searchsorted(ts, t, "right")) - 1
        if k < 0 or k >= len(ts) - 1:
            return float(v[min(max(k, 0), len(ts) - 1)])
        d = ts[k + 1] - ts[k]
        s = (t - ts[k]) / d
        if self.how[k] & 2:
            return float(v[k])
        if self.how[k] & 8:
            a, b = self.slopes[k] * d
            return float((2 * s**3 - 3 * s**2 + 1) * v[k] + (s**3 - 2 * s**2 + s) * a + (3 * s**2 - 2 * s**3) * v[k + 1]
                         + (s**3 - s**2) * b)
        return float(v[k] * (1 - s) + v[k + 1] * s)


_PATHS = {"Lcl Translation": "at", "Lcl Rotation": "turned", "Lcl Scaling": "sized"}


class _FbxClip(Clip):
    """tracks: {node: {path: (times, [the three curves, or numbers], None)}}."""

    def __init__(self, nodes, start):
        super().__init__(nodes)
        self.start = start

    def _numbers(self, i, t):
        return {path: [c if isinstance(c, float) else c.at(t) for c in curves]
                for path, (_, curves, _) in self.tracks.get(i, {}).items()}

    def matrix(self, i, t):
        n = self.nodes[i]
        over = None
        if n.stand.inherit != 1 and n.parent is not None:
            over = self._numbers(n.parent, t + self.start).get("sized", self.nodes[n.parent].stand.sized)
        elif i not in self.tracks:
            return n.matrix
        return n.first @ n.stand.matrix(over=over, **self._numbers(i, t + self.start))


class _Fbx:
    def __init__(self, path, data):
        self.path, self.out = path, Scene()
        self.top, _ = tree(data)
        says = [b.value("Creator") for b in (self.top, self.top.one("FBXHeaderExtension") or Branch(""))]
        self.blender = any(isinstance(s, str) and s.startswith("Blender") for s in says)     # (it has its own habits)
        self.objects, self.usual, self.kids, self.pictures, self.meshes, self.skins = {}, {}, {}, {}, {}, {}
        for b in (self.top.one("Objects") or Branch("")).inner:
            if b.values and isinstance(b.values[0], int):
                self.objects[b.values[0]] = b
        for b in (self.top.one("Definitions") or Branch("")).all("ObjectType"):
            t = b.one("PropertyTemplate")
            if b.values and t is not None:
                self.usual[b.values[0]] = self._told(t)
        for c in (self.top.one("Connections") or Branch("")).all("C"):
            if len(c.values) > 2 and all(isinstance(v, int) for v in c.values[1:3]):
                self.kids.setdefault(c.values[2], []).append((c.values[1], c.values[3] if len(c.values) > 3 else None))

    @staticmethod
    def _told(b):
        """A branch's properties: {name: its values}."""
        rows = b.one("Properties70")
        return {p.values[0]: p.values[4:] for p in (rows.all("P") if rows is not None else ()) if len(p.values) > 4}

    def told(self, b, own=False):
        """What looks a branch's properties up: f(name, what it is if nothing's said, how many numbers)."""
        mine, usual = self._told(b), {} if own else self.usual.get(b.name, {})

        def f(name, other=None, many=1):
            v = mine.get(name, usual.get(name))
            if v is None or len(v) < many or not all(isinstance(q, (int, float)) and math.isfinite(q)
                                                     for q in v[:many]):
                return other if many == 1 else np.array(other, float)
            return v[0] if many == 1 else np.array(v[:many], float)
        return f

    def under(self, i, kind, prop=None):
        """[(number, branch)] of what's of that kind and joined to object i."""
        return [(k, self.objects[k]) for k, p in self.kids.get(i, ()) if k in self.objects
                and self.objects[k].name == kind and (prop is None or p == prop)]

    @staticmethod
    def called(b, usual="node"):
        name = b.values[1] if len(b.values) > 1 and isinstance(b.values[1], str) else ""
        name = name.split("\0")[0] if "\0" in name else name.split("::", 1)[-1]
        return name.rsplit(":", 1)[-1] or usual

    # ----------------------------------------------------------------- the whole
    def scene(self):
        out = self.out
        first = self._first()
        out.materials.append(Material(both=True))
        self.looks, self.where = {None: 0}, {}
        models = {i: b for i, b in self.objects.items() if b.name == "Model"}
        for i, b in models.items():
            p = self.told(b)
            n = Node(self.called(b))
            n.stand, n.first, n.seen = _Stand(p), np.eye(4), bool(p("Visibility", 1)) and bool(p("Show", 1))
            self.where[i] = len(out.nodes)
            out.nodes.append(n)
        for i in models:
            for k, _ in self.under(i, "Model"):
                a, b = self.where[k], self.where[i]
                up = b
                while up is not None and up != a:        # (never round in a ring)
                    up = out.nodes[up].parent
                if up is None and out.nodes[a].parent is None:
                    out.nodes[a].parent = b
        for n in out.nodes:
            if n.parent is None:
                n.first = first
            n.matrix = n.first @ n.stand.matrix(over=None if n.parent is None else out.nodes[n.parent].stand.sized)
        far = self._not_near(models)
        for i, b in models.items():
            n = out.nodes[self.where[i]]
            for g, mesh in self.under(i, "Geometry"):
                if not len(mesh.numbers("PolygonVertexIndex", np.int64)):
                    out.note("curves and lines are left out: only surfaces come along")
                elif not n.seen:
                    out.note("what's hidden in the file is left out")
                elif i not in far:
                    self._put(i, b, n, g, mesh)
        for i, b in self.objects.items():
            if b.name == "AnimationStack":
                self._clip(i, b)
        return out

    def _first(self):
        """The file's way up and size, as a matrix to y up and metres."""
        b = self.top.one("GlobalSettings")
        p = self.told(b if b is not None else Branch(""))
        m = np.zeros((4, 4))
        for row, name, usual in ((0, "Coord", 0), (1, "Up", 1), (2, "Front", 2)):
            a = int(p(name + "Axis", usual))
            m[row, a if 0 <= a < 3 else usual] = -1.0 if p(name + "AxisSign", 1) < 0 else 1.0
        m[3, 3] = 1.0
        if abs(abs(np.linalg.det(m)) - 1) > 1e-6:
            m = np.eye(4)
        size = float(p("UnitScaleFactor", 1.0))
        return _size([(size if 1e-6 < size < 1e6 else 1.0) / 100] * 3) @ m

    def _not_near(self, models):
        """Models that are only for when it's seen from far off."""
        out = set()
        for i in models:
            if any(len(b.values) > 2 and b.values[2] == "LodGroup" for _, b in self.under(i, "NodeAttribute")) \
                    or models[i].values[2:3] == ["LodGroup"]:
                todo = [k for k, _ in self.under(i, "Model")][1:]
                while todo:
                    k = todo.pop()
                    if k not in out:
                        out.add(k)
                        todo += [q for q, _ in self.under(k, "Model")]
        if out:
            self.out.note("of models for near and for far, only the nearest came along")
        return out

    # ----------------------------------------------------------------- what's seen
    def _put(self, i, b, n, g, mesh):
        p = self.told(b)
        own = _move(p("GeometricTranslation", (0, 0, 0), 3)) @ _turn(p("GeometricRotation", (0, 0, 0), 3)) @ _size(
            p("GeometricScaling", (1, 1, 1), 3))
        looks = tuple(self._look(k, m) for k, m in self.under(i, "Material"))
        if (g, looks) not in self.meshes:
            self.meshes[g, looks] = self._prims(mesh, looks)
        prims = self.meshes[g, looks]
        skin = self._skin(g, mesh, self.where[i])
        if any(True for _, d in self.under(g, "Deformer") if d.values[2:3] == ["BlendShape"]):
            self.out.note("shape keys (morph targets) don't move here")
        straight = np.allclose(own, np.eye(4))
        for q, corner in prims:
            pos, nor = q.pos, q.nor
            if not straight:
                pos = pos @ own[:3, :3].T + own[:3, 3]
                if nor is not None:
                    nor = nor @ np.linalg.pinv(own[:3, :3])
            r = Prim(pos, q.tris, q.material, nor, q.uv, q.colour)
            if skin is not None:
                r.joints, r.weights = skin[1][corner], skin[2][corner]
            n.prims.append(r)
        if skin is not None and n.skin is None:
            n.skin = skin[0]

    def _layer(self, mesh, kind, data, index, wide, which, name=None):
        """(rows, which of them each corner has) of a layer of a mesh, or None. which: {how it's told: numbers}"""
        rows = mesh.all("LayerElement" + kind)
        b = next((r for r in rows if name and r.value("Name") == name), rows[0] if rows else None)
        if b is None:
            return None
        d = b.numbers(data)
        d = d[:len(d) // wide * wide].reshape(-1, wide)
        k = which.get(b.value("MappingInformationType"))
        if k is None or not len(d):
            return None
        if b.value("ReferenceInformationType") != "Direct":
            to = b.numbers(index, np.int64)
            if not len(to) and index:
                return None
            k = to[k] if k.max() < len(to) else None
        if k is None or k.max() >= len(d) or k.min() < 0 or not np.isfinite(d).all():
            self.out.note(f"a mesh's {kind.lower()}s make no sense: they're left out")
            return None
        return d, k

    def _prims(self, mesh, looks):
        """[(Prim, which of the mesh's points each of its own is)], one for each material."""
        v = mesh.numbers("Vertices")
        v = v[:len(v) // 3 * 3].reshape(-1, 3)
        raw = mesh.numbers("PolygonVertexIndex", np.int64)
        last = np.flatnonzero(raw < 0)
        raw = raw[:last[-1] + 1] if len(last) else raw[:0]
        at = np.where(raw < 0, ~raw, raw)
        if not len(at) or at.max() >= len(v) or not np.isfinite(v).all():
            raise _whole()
        begin = np.concatenate([[0], last[:-1] + 1])
        many = last + 1 - begin
        face = np.repeat(np.arange(len(begin)), many)
        corners = np.arange(len(at))
        which = dict(ByPolygonVertex=corners, ByVertice=at, ByVertex=at, ByPolygon=face, AllSame=np.zeros_like(at))
        nor = self._layer(mesh, "Normal", "Normals", "NormalsIndex", 3, which)
        col = self._layer(mesh, "Color", "Colors", "ColorIndex", 4, which)
        of = np.zeros(len(begin), np.int64)
        b = mesh.one("LayerElementMaterial")
        if b is not None:
            k = b.numbers("Materials", np.int64)
            if b.value("MappingInformationType") == "ByPolygon" and len(k) >= len(of):
                of = k[:len(of)]
            elif len(k):
                of[:] = k[0]
        of = np.where((of >= 0) & (of < len(looks)), of, -1)
        out = []
        for m in np.unique(of):
            look = looks[m] if m >= 0 else 0
            mat = self.out.materials[look]
            uv = None
            if mat.picture is not None:
                uv = self._layer(mesh, "UV", "UV", "UVIndex", 2, which, mat.uvset)
            mine = np.flatnonzero((of[face] == m) & (many[face] >= 3))
            if not len(mine):
                continue
            keys = [at[mine]]
            for layer in (nor, uv, col):
                if layer is not None:
                    d, k = layer
                    _, same = np.unique(np.round(d, 6), axis=0, return_inverse=True)
                    keys.append(same.reshape(-1)[k[mine]])
            _, one, to = np.unique(np.stack(keys, 1), axis=0, return_index=True, return_inverse=True)
            one = mine[one]
            number = np.full(len(at), -1)
            number[mine] = to.reshape(-1)
            pos = v[at[one]]
            tris = self._cut(pos, number, begin, many, np.flatnonzero((of == m) & (many >= 3)))
            q = None
            if uv is not None:
                q = uv[0][uv[1][one]]
                if mat.shift is not None:
                    q = q @ mat.shift[:2, :2].T + mat.shift[:2, 2]
                q = np.column_stack([q[:, 0], 1.0 - q[:, 1]])
            c = None if col is None else np.clip(col[0][col[1][one]], 0, 1)
            if c is not None and not c[:, 3].any():      # (many programs leave it at nothing)
                c[:, 3] = 1.0
            out.append((Prim(pos, tris, look, None if nor is None else nor[0][nor[1][one]], q, c), at[one]))
        return out

    @staticmethod
    def _cut(pos, number, begin, many, faces):
        """Faces as triangles: those of three and four corners all at once."""
        from .made import cut
        out, n = [np.zeros((0, 3), np.int64)], many[faces]
        out.append(number[begin[faces[n == 3]][:, None] + np.arange(3)])
        f = number[begin[faces[n == 4]][:, None] + np.arange(4)]
        odd = np.zeros((0, 4), np.int64)
        if len(f):
            p = pos[f]
            up = np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 1])
            turns = np.cross(p - np.roll(p, 1, 1), np.roll(p, -1, 1) - p)
            fine = (np.einsum("ijk,ik->ij", turns, up) >= 0).all(1)
            out += [f[fine][:, [0, 1, 2]], f[fine][:, [0, 2, 3]]]
            odd = f[~fine]
        rows = [r.tolist() for r in odd] + [number[begin[k]:begin[k] + many[k]].tolist() for k in faces[n > 4]]
        if rows:
            out.append(cut(pos, rows))
        return np.concatenate(out)

    def _look(self, i, b):
        """The number of a material."""
        if i in self.looks:
            return self.looks[i]
        p, own = self.told(b), self.told(b, own=True)

        def first(names, usual, many=1):
            for name in names:
                v = own(name, None) if many == 1 else own(name, (-1.0,) * many, many)
                if v is not None and (many == 1 or v.min() >= 0):
                    return v
            return usual
        new = ("Maya|base_color", "Maya|baseColor", "3dsMax|Parameters|base_color", "base_color", "baseColor")
        colour = first(new, None, 3)
        if colour is None:
            colour = p("DiffuseColor", (0.8,) * 3, 3) * p("DiffuseFactor", 1.0)
            shine = p("Shininess", p("ShininessExponent", 20.0))
            rough = 1.0 - math.sqrt(min(max(shine, 0.0), 100.0)) / 10
            metal = p("ReflectionFactor", 0.0) if self.blender else first(("ReflectionFactor", ), 0.0)
        else:
            rough, metal = (first([n.replace("base_color", w).replace("baseColor", o) for n in new], u) for w, o, u in
                            (("roughness", "specularRoughness", 0.5), ("metallic", "metalness", 0.0)))
        m = Material(self.called(b, "plain"), srgb(np.clip(colour, 0, 1)), float(np.clip(metal, 0, 1)),
                     float(np.clip(rough, 0, 1)), both=True)
        m.uvset, m.shift = None, None
        glow = p("EmissiveColor", (0, 0, 0), 3) * p("EmissiveFactor", 1.0)
        shown = {k for k, _ in self.kids.get(i, ()) if k in self.objects}
        props = {prop for k, prop in self.kids.get(i, ()) if k in shown}
        if glow.max() > 0.05:
            if "EmissiveColor" in props:
                self.out.note("a picture of what glows is left out: that material is lit like the rest")
            else:
                m.glow = float(min(glow.max(), 4.0))
                m.colour = tuple(np.maximum(np.array(m.colour) * (0.25 if m.glow > 0.4 else 1.0),
                                            srgb(glow / max(glow.max(), 1.0))))
        solid = own("Opacity", None)
        if solid is None:
            solid = 1.0 - p("TransparencyFactor", 0.0) * float(p("TransparentColor", (1, 1, 1), 3).mean())
        m.clear = solid < 0.9
        m.mask = bool(props & {"TransparentColor", "TransparencyFactor", "Opacity"}) and not m.clear
        for prop in ("DiffuseColor", "DiffuseFactor", *new, *(n + "_map" for n in new), "Maya|TEX_color_map"):
            got = [k for k, q in self.kids.get(i, ()) if q == prop and k in self.objects]
            if got and self._picture(m, got[0]):
                break
        self.looks[i] = len(self.out.materials)
        self.out.materials.append(m)
        return self.looks[i]

    def _picture(self, m, i):
        """A texture's picture for a material. Whether there was one."""
        b = self.objects[i]
        if b.name == "LayeredTexture":
            rows = self.under(i, "Texture")
            if not rows:
                return False
            self.out.note("of pictures laid over one another, only the first came along")
            i, b = rows[0]
        if b.name != "Texture":
            return False
        names = [b.value("RelativeFilename"), b.value("FileName")]
        inside = None
        for _, v in self.under(i, "Video"):
            names += [v.value("RelativeFilename"), v.value("Filename"), v.value("FileName")]
            got = v.value("Content")
            if isinstance(got, str):                     # (a text file has it in letters)
                import base64
                try:
                    got = base64.b64decode("".join(q for q in v.one("Content").values if isinstance(q, str)))
                except ValueError:
                    got = None
            inside = inside or (got if isinstance(got, bytes) and len(got) else None)
        names = [n for n in names if isinstance(n, str) and n]
        key = id(inside) if inside else names[0] if names else None
        if key not in self.pictures:
            data = inside
            if data is None:
                stem = os.path.splitext(os.path.basename(self.path))[0]
                file = near_file(self.path, names, (stem + ".fbm", "textures", "Textures"))
                if file:
                    with open(file, "rb") as f:
                        data = f.read()
            self.pictures[key] = None if data is None else picture(data)
            if self.pictures[key] is None:
                name = re.split(r"[\\/]", names[0])[-1] if names else "nameless"
                self.out.note(f"the picture {name!r} isn't there or can't be read: its material is one colour")
        if self.pictures[key] is None:
            return False
        p = self.told(b)
        m.picture, m.colour = self.pictures[key], (1.0, 1.0, 1.0)
        m.uvset = b.value("UVSet") if isinstance(b.value("UVSet"), str) else self._told(b).get("UVSet", [None])[0]
        at, size, turn = p("Translation", (0, 0, 0), 3), p("Scaling", (1, 1, 1), 3), p("Rotation", (0, 0, 0), 3)
        if at.any() or (size != 1).any() or turn.any():
            to = _move(at) @ _turn(turn) @ _size(_whole_size(size))
            back = np.linalg.inv(to)                     # (it says where the picture's put, not the corners)
            if self.blender:
                back[:3, 3] = at
            m.shift = np.array([[back[0, 0], back[0, 1], back[0, 3]], [back[1, 0], back[1, 1], back[1, 3]], [0, 0, 1]])
        return True

    def _skin(self, g, mesh, me):
        """(the skin's number, bones (n, 4), weights (n, 4)) of a mesh's points, or None."""
        if (g, me) in self.skins:
            return self.skins[g, me]
        n = len(mesh.numbers("Vertices")) // 3
        joints, back, rows = [me], [np.eye(4)], []
        for s, d in self.under(g, "Deformer"):
            if d.values[2:3] != ["Skin"]:
                continue
            for c, q in self.under(s, "Deformer"):
                bone = self.under(c, "Model")
                i, w, to = q.numbers("Indexes", np.int64), q.numbers("Weights"), q.numbers("Transform")
                k = min(len(i), len(w))
                i, w = i[:k], w[:k]
                good = (i >= 0) & (i < n) & np.isfinite(w) & (w > 0)
                if not bone or len(to) != 16 or not good.any() or not np.isfinite(to).all():
                    continue
                rows.append(np.stack([i[good], np.full(good.sum(), len(joints)), w[good]], 1))
                joints.append(self.where[bone[0][0]])
                back.append(to.reshape(4, 4).T)
        got = None
        if rows:
            r = np.concatenate(rows)
            r = r[np.lexsort((-r[:, 2], r[:, 0]))]
            i = r[:, 0].astype(int)
            begin = np.searchsorted(i, np.arange(n))
            place = np.arange(len(i)) - begin[i]
            r, i, place = r[place < 4], i[place < 4], place[place < 4]
            bones, much = np.zeros((n, 4), np.int64), np.zeros((n, 4))
            bones[i, place], much[i, place] = r[:, 1], r[:, 2]
            much[:, 0] += much.sum(1) == 0               # (what no bone holds goes with the mesh itself)
            self.out.skins.append((joints, np.array(back)))
            got = len(self.out.skins) - 1, bones, much / much.sum(1, keepdims=True)
        self.skins[g, me] = got
        return got

    # ----------------------------------------------------------------- what moves
    def _clip(self, i, b):
        layers = [k for k, _ in self.under(i, "AnimationLayer")]
        start = self.told(b)("LocalStart", 0) / SECOND
        clip = _FbxClip(self.out.nodes, start)
        to = {}                                          # {a curve's node: (the model, what of it)}
        for m, n in self.where.items():
            for k, prop in self.kids.get(m, ()):
                if prop in _PATHS:
                    to.setdefault(k, (n, _PATHS[prop]))
        done = 0
        for layer in layers:
            any_ = False
            for k, c in self.under(layer, "AnimationCurveNode"):
                if k not in to:
                    continue
                n, path = to[k]
                p = self.told(c, own=True)
                usual = getattr(self.out.nodes[n].stand, path)
                curves = [float(p("d|" + a, usual[j])) for j, a in enumerate("XYZ")]
                times = []
                for q, prop in self.kids.get(k, ()):
                    if q in self.objects and self.objects[q].name == "AnimationCurve" and prop in ("d|X", "d|Y", "d|Z"):
                        curve = _Curve(self.objects[q])
                        if curve.ok:
                            curves["XYZ".index(prop[-1])] = curve
                            times.append(curve.t)
                if times and path not in clip.tracks.get(n, {}):
                    t = np.unique(np.concatenate(times)) - start
                    clip.tracks.setdefault(n, {})[path] = t[t >= 0], curves, None
                    clip.length = max(clip.length, float(t[-1]))
                    any_ = True
            done += any_
        if done > 1:
            self.out.note("clips laid over one another aren't added up: the first counts")
        if clip.tracks:
            name = self.called(b, "clip")
            short = name.rsplit("|", 1)[-1] or name
            name = short if short not in self.out.clips else name
            while name in self.out.clips:
                name += "_"
            self.out.clips[name] = clip


def scene(path):
    """A modelin.Scene of a file."""
    with open(path, "rb") as f:
        data = f.read()
    return _Fbx(path, data).scene()
