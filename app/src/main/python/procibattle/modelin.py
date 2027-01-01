"""Reads other programs' models: glTF 2 (.glb, .gltf), FBX (fbxin.py) and OBJ, into plain numpy arrays (convert.py
makes code of them).

    scene = modelin.read("chair.glb")
    scene.nodes       [Node]: name, parent (an index or None), matrix (4x4, local), prims [Prim], skin, mesh
    scene.materials   [Material]: name, colour (sRGB, 0 to 1), metal, rough, glow, picture, mask, both
    scene.clips       {name: Clip}: its length, and matrix(node, t)
    scene.notes       what couldn't be brought along, in words

Needs numpy; JPEG pictures need Pillow or Andopy (andopy_voxel reads them with stb_image).
"""
import base64
import io
import json
import math
import os
import struct
import urllib.parse

import numpy as np


class ModelError(ValueError):
    """A file that can't be read, with what to do about it."""


class Prim:
    """Triangles of one material: pos (n, 3), tris (t, 3), and uv, colour (n, 4), joints, weights (n, 4) or None."""

    def __init__(self, pos, tris, material=0, nor=None, uv=None, colour=None, joints=None, weights=None):
        self.pos, self.tris, self.material = np.asarray(pos, float), np.asarray(tris, np.int64), material
        self.nor, self.uv, self.colour, self.joints, self.weights = nor, uv, colour, joints, weights


class Node:
    def __init__(self, name, parent=None, matrix=None, prims=(), mesh=None, skin=None, trs=None):
        self.name, self.parent, self.prims, self.mesh, self.skin = name, parent, list(prims), mesh, skin
        self.trs = trs
        self.matrix = np.eye(4) if matrix is None else matrix


class Material:
    def __init__(self, name="plain", colour=(0.8, 0.8, 0.8), metal=0.0, rough=0.8, glow=0.0, picture=None, mask=False,
                 both=False, clear=False):
        self.name, self.colour, self.metal, self.rough, self.glow = name, tuple(colour), metal, rough, glow
        self.picture, self.mask, self.both, self.clear = picture, mask, both, clear
        self.known = True                                # (or there's nothing but its name)


class Clip:
    def __init__(self, nodes):
        self.nodes, self.tracks, self.length = nodes, {}, 0.0

    def matrix(self, i, t):
        node = self.nodes[i]
        tracks = self.tracks.get(i)
        if not tracks:
            return node.matrix
        at, turn, size = node.trs or (np.zeros(3), np.array([0, 0, 0, 1.0]), np.ones(3))
        got = {"translation": at, "rotation": turn, "scale": size}
        for path, (times, values, how) in tracks.items():
            got[path] = _at(times, values, how, t, path == "rotation")
        return _trs(got["translation"], got["rotation"], got["scale"])


class Scene:
    def __init__(self):
        self.nodes, self.materials, self.clips, self.skins, self.notes = [], [], {}, [], []

    def note(self, text):
        if text not in self.notes:
            self.notes.append(text)

    def worlds(self, clip=None, t=0.0):
        """Every node's 4x4 matrix in the scene."""
        out = [None] * len(self.nodes)

        def world(i):
            if out[i] is None:
                n = self.nodes[i]
                m = clip.matrix(i, t) if clip else n.matrix
                out[i] = m if n.parent is None else world(n.parent) @ m
            return out[i]
        for i in range(len(self.nodes)):
            world(i)
        return out


def _trs(at, q, size):
    x, y, z, w = np.asarray(q, float) / max(float(np.linalg.norm(q)), 1e-12)
    m = np.eye(4)
    m[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * size
    m[:3, 3] = at
    return m


def _at(times, values, how, t, turn):
    k = int(np.searchsorted(times, t, "right")) - 1
    if how == "CUBICSPLINE":
        values = values.reshape(len(times), 3, -1)
        if k < 0 or k >= len(times) - 1:
            return values[min(max(k, 0), len(times) - 1), 1]
        d = times[k + 1] - times[k]
        s = (t - times[k]) / d
        return ((2 * s**3 - 3 * s**2 + 1) * values[k, 1] + d * (s**3 - 2 * s**2 + s) * values[k, 2]
                + (-2 * s**3 + 3 * s**2) * values[k + 1, 1] + d * (s**3 - s**2) * values[k + 1, 0])
    if k < 0 or k >= len(times) - 1:
        return values[min(max(k, 0), len(times) - 1)]
    if how == "STEP":
        return values[k]
    a, b = values[k], values[k + 1]
    s = (t - times[k]) / max(times[k + 1] - times[k], 1e-9)
    if turn:
        d = float(a @ b)
        if d < 0:
            b, d = -b, -d
        if d < 0.9995:
            w = math.acos(min(d, 1.0))
            return (math.sin((1 - s) * w) * a + math.sin(s * w) * b) / math.sin(w)
    return a * (1 - s) + b * s


def srgb(v):
    """Light (0 to 1) as a screen's numbers."""
    v = np.clip(np.asarray(v, float), 0, 1)
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9)**(1 / 2.4) - 0.055)


def picture(data):
    """An (h, w, 4) uint8 picture from the bytes of a PNG or JPEG file, by whatever can read it here; or None."""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            return np.asarray(im.convert("RGBA")).copy()
    except Exception:  # noqa: BLE001  (no Pillow, or not a kind it knows: the next may)
        pass
    try:
        import andopy_voxel
        return andopy_voxel.load_image(data)
    except Exception:  # noqa: BLE001
        pass
    if data[:4] == b"\x89PNG":
        import tempfile
        from . import pngio
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.png")
            with open(path, "wb") as f:
                f.write(data)
            try:
                return pngio.read_png(path)
            except Exception:  # noqa: BLE001  (a broken one)
                pass
    return None


def read(path):
    """A Scene from a .glb, .gltf, .fbx or .obj file."""
    kind = os.path.splitext(path)[1].lower()
    if kind not in (".glb", ".gltf", ".fbx", ".obj"):
        raise ModelError(f"can't read {kind or 'that'} files: use .glb, .gltf, .fbx or .obj")
    if kind == ".fbx":
        from . import fbxin
        scene = fbxin.scene(path)
    else:
        scene = _obj(path) if kind == ".obj" else _Gltf(path).scene()
    if not any(len(p.tris) for n in scene.nodes for p in n.prims):
        raise ModelError(f"{os.path.basename(path)} has no triangles in it")
    return scene


def near_file(path, names, more=()):
    """The first of some files named in another one that's there: in its folder or under it, and nowhere else; more:
    folders beside it where such things are put."""
    folder = os.path.dirname(os.path.abspath(path))
    for name in names:
        name = name.replace("\\", "/")
        near = os.path.normpath(os.path.join(folder, name))
        rows = [near] if near.startswith(os.path.join(folder, "")) else []  # (not elsewhere)
        for file in rows + [os.path.join(folder, k, os.path.basename(name)) for k in ("", *more)]:
            if os.path.isfile(file):
                return file
    return None


# --------------------------------------------------------------------------- glTF

_KINDS = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
_COUNTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
_PACKED = {"KHR_draco_mesh_compression": "Draco", "EXT_meshopt_compression": "meshopt",
           "KHR_meshopt_compression": "meshopt"}


class _Gltf:
    def __init__(self, path):
        self.folder, self.name = os.path.dirname(os.path.abspath(path)), os.path.basename(path)
        with open(path, "rb") as f:
            data = f.read()
        self.blob = None
        try:
            if data[:4] == b"glTF":
                version, size = struct.unpack_from("<II", data, 4)
                if version != 2:
                    raise ModelError(f"{self.name} is glTF {version}: only glTF 2 can be read")
                k, doc = 12, None
                while k + 8 <= min(size, len(data)):
                    n, kind = struct.unpack_from("<I4s", data, k)
                    if kind == b"JSON":
                        doc = data[k + 8:k + 8 + n]
                    elif kind == b"BIN\0" and self.blob is None:
                        self.blob = data[k + 8:k + 8 + n]
                    k += 8 + n
                self.doc = json.loads(doc)
            else:
                self.doc = json.loads(data)
        except (ValueError, TypeError, struct.error) as e:
            if isinstance(e, ModelError):
                raise
            raise ModelError(f"{self.name} isn't a whole glTF file: {e}") from None
        if not str(self.doc.get("asset", {}).get("version", "2")).startswith("2"):
            raise ModelError(f"{self.name} isn't glTF 2")
        for ext in self.doc.get("extensionsRequired", []):
            if ext in _PACKED:
                raise ModelError(f"{self.name} is squeezed with {_PACKED[ext]}: export it again without compression")
        self.buffers = {}
        self.out = Scene()

    def _uri(self, uri):
        if uri.startswith("data:"):
            return base64.b64decode(uri.split(",", 1)[1])
        path = os.path.normpath(os.path.join(self.folder, urllib.parse.unquote(uri)))
        if ":" in uri or os.path.isabs(uri) or os.path.relpath(path, self.folder).startswith(".."):
            raise ModelError(f"{self.name} asks for {uri!r}, which isn't beside it")
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            raise ModelError(f"{self.name} needs {uri!r} beside it") from None

    def _view(self, i):
        v = self.doc["bufferViews"][i]
        b = v["buffer"]
        if b not in self.buffers:
            uri = self.doc["buffers"][b].get("uri")
            if uri is None and self.blob is None:
                raise ModelError(f"{self.name} has lost its data")
            self.buffers[b] = self.blob if uri is None else self._uri(uri)
        k = v.get("byteOffset", 0)
        return self.buffers[b][k:k + v["byteLength"]], v.get("byteStride")

    def _get(self, i, real=True):
        """Accessor i as an (n, k) array; real: as floats, with the scale of normalized numbers."""
        a = self.doc["accessors"][i]
        kind, k, n = np.dtype(_KINDS[a["componentType"]]), _COUNTS[a["type"]], a["count"]

        def take(view, offset, kind, k, n):
            data, stride = self._view(view)
            size = kind.itemsize * k
            stride = stride or size
            if n and offset + stride * (n - 1) + size > len(data):
                raise ModelError(f"{self.name} is cut short")
            raw = np.frombuffer(data, np.uint8)
            rows = raw[offset + np.arange(n)[:, None] * stride + np.arange(size)]
            return np.frombuffer(rows.tobytes(), kind).reshape(n, k).copy()
        out = take(a["bufferView"], a.get("byteOffset", 0), kind, k, n) if "bufferView" in a else np.zeros((n, k), kind)
        if "sparse" in a:
            s = a["sparse"]
            at = take(s["indices"]["bufferView"], s["indices"].get("byteOffset", 0),
                      np.dtype(_KINDS[s["indices"]["componentType"]]), 1, s["count"])[:, 0]
            out[at] = take(s["values"]["bufferView"], s["values"].get("byteOffset", 0), kind, k, s["count"])
        if real and kind.kind in "iu" and a.get("normalized"):
            return np.maximum(out / float(np.iinfo(kind).max), -1.0)
        return out.astype(float) if real else out.astype(np.int64)

    def scene(self):
        d, out = self.doc, self.out
        self.images = {}
        out.materials = [self._material(m, i) for i, m in enumerate(d.get("materials", []))]
        out.materials.append(Material(colour=(1.0, 1.0, 1.0)))
        meshes = {}
        for i, m in enumerate(d.get("meshes", [])):
            meshes[i] = [p for p in (self._prim(q) for q in m.get("primitives", [])) if p is not None]
        for i, n in enumerate(d.get("nodes", [])):
            trs = (np.array(n.get("translation", (0, 0, 0)), float), np.array(n.get("rotation", (0, 0, 0, 1)), float),
                   np.array(n.get("scale", (1, 1, 1)), float))
            matrix = np.array(n["matrix"], float).reshape(4, 4).T if "matrix" in n else _trs(*trs)
            mesh = n.get("mesh")
            name = n.get("name") or (d["meshes"][mesh].get("name") if mesh is not None else None) or f"node_{i}"
            out.nodes.append(Node(name, None, matrix, meshes.get(mesh, []), mesh, n.get("skin"), trs))
        for i, n in enumerate(d.get("nodes", [])):
            for c in n.get("children", []):
                out.nodes[c].parent = i
        if d.get("scenes"):                              # only what's in the scene
            keep, todo = set(), list(d["scenes"][d.get("scene", 0)].get("nodes", []))
            while todo:
                i = todo.pop()
                if i not in keep:
                    keep.add(i)
                    todo += d["nodes"][i].get("children", [])
            for i, n in enumerate(out.nodes):
                if i not in keep:
                    n.prims = []
        for s in d.get("skins", []):
            m = self._get(s["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1) \
                if "inverseBindMatrices" in s else np.tile(np.eye(4), (len(s["joints"]), 1, 1))
            out.skins.append((list(s["joints"]), m))
        for i, a in enumerate(d.get("animations", [])):
            c = Clip(out.nodes)
            for ch in a.get("channels", []):
                node, path = ch["target"].get("node"), ch["target"]["path"]
                if path == "weights":
                    out.note("shape keys (morph targets) don't move here")
                    continue
                if node is None or path not in ("translation", "rotation", "scale"):
                    continue
                s = a["samplers"][ch["sampler"]]
                times, values = self._get(s["input"])[:, 0], self._get(s["output"])
                if len(times):
                    c.tracks.setdefault(node, {})[path] = times, values, s.get("interpolation", "LINEAR")
                    c.length = max(c.length, float(times[-1]))
            if c.tracks:
                out.clips[a.get("name") or f"clip_{i + 1}"] = c
        return out

    def _prim(self, q):
        a = q["attributes"]
        if "POSITION" not in a:
            return None
        if any(e in q.get("extensions", {}) for e in _PACKED):
            raise ModelError(f"{self.name} is squeezed: export it again without compression")
        mode = q.get("mode", 4)
        if mode < 4:
            self.out.note("points and lines are left out: only surfaces come along")
            return None
        pos = self._get(a["POSITION"])
        idx = self._get(q["indices"], False)[:, 0] if "indices" in q else np.arange(len(pos))
        if mode == 4:
            tris = idx[:len(idx) // 3 * 3].reshape(-1, 3)
        elif mode == 5:
            tris = np.stack([idx[:-2], idx[1:-1], idx[2:]], 1)
            tris[1::2] = tris[1::2][:, [1, 0, 2]]
        else:
            tris = np.stack([np.full(len(idx) - 2, idx[0]), idx[1:-1], idx[2:]], 1)
        if len(tris) and (tris.max() >= len(pos) or tris.min() < 0):
            raise ModelError(f"{self.name} has triangles with corners that aren't there")
        if q.get("targets"):
            self.out.note("shape keys (morph targets) don't move here")
        mat = q.get("material", len(self.doc.get("materials", [])))
        m = self.out.materials[mat]
        uv = self._get(a[f"TEXCOORD_{m.uvset}"]) if m.picture is not None and f"TEXCOORD_{m.uvset}" in a else None
        if uv is not None and m.shift is not None:
            uv = uv @ m.shift[:2, :2].T + m.shift[:2, 2]
        col = None
        if "COLOR_0" in a:
            col = self._get(a["COLOR_0"])
            col = np.column_stack([srgb(col[:, :3]), col[:, 3] if col.shape[1] > 3 else np.ones(len(col))])
        joints = weights = None
        if "JOINTS_0" in a and "WEIGHTS_0" in a:
            joints, weights = self._get(a["JOINTS_0"], False), self._get(a["WEIGHTS_0"])
            if "JOINTS_1" in a and "WEIGHTS_1" in a:
                joints = np.column_stack([joints, self._get(a["JOINTS_1"], False)])
                weights = np.column_stack([weights, self._get(a["WEIGHTS_1"])])
        nor = self._get(a["NORMAL"]) if "NORMAL" in a else None
        return Prim(pos, tris, mat, nor, uv, col, joints, weights)

    def _image(self, tex):
        t = self.doc["textures"][tex]
        k = t.get("source")
        for e in t.get("extensions", {}).values():
            if k is None and isinstance(e, dict):
                k = e.get("source")
        if k is None:
            return None
        if k not in self.images:
            im = self.doc["images"][k]
            try:
                data = self._uri(im["uri"]) if "uri" in im else self._view(im["bufferView"])[0]
            except ModelError as e:
                self.out.note(f"{e}: its material is one colour")
                return None
            self.images[k] = picture(bytes(data))
            if self.images[k] is None:
                name = im.get("name") or im.get("uri", k)
                self.out.note(f"the picture {name!r} is of a kind that can't be read here "
                              "(PNG and JPEG can, with Andopy or Pillow): its material is one colour")
        return self.images[k]

    def _material(self, m, i):
        pbr, ext = m.get("pbrMetallicRoughness", {}), m.get("extensions", {})
        base, tex = pbr.get("baseColorFactor", (1, 1, 1, 1)), pbr.get("baseColorTexture")
        metal, rough = pbr.get("metallicFactor", 1.0), pbr.get("roughnessFactor", 1.0)
        old = ext.get("KHR_materials_pbrSpecularGlossiness")
        if old and not pbr:
            base, tex = old.get("diffuseFactor", (1, 1, 1, 1)), old.get("diffuseTexture")
            metal, rough = 0.0, 1.0 - old.get("glossinessFactor", 1.0)
        if "metallicRoughnessTexture" in pbr:            # (a picture says where: mostly not metal)
            metal *= 0.3
        glow = np.array(m.get("emissiveFactor", (0, 0, 0)), float)
        strong = float(glow.max()) * float(ext.get("KHR_materials_emissive_strength", {}).get("emissiveStrength", 1.0))
        colour = srgb(base[:3])
        if strong > 0.05 and "emissiveTexture" in m:
            if tex is None and max(base[:3]) < 0.05:
                tex = m["emissiveTexture"]
                colour = srgb(glow)
            else:
                strong = 0.0
                self.out.note("a picture of what glows is left out: that material is lit like the rest")
        elif strong > 0.05:
            colour = np.maximum(colour * 0.25 if strong > 0.4 else colour, srgb(glow / max(glow.max(), 1.0)))
        if "KHR_materials_unlit" in ext:
            strong = 1.0
        mode = m.get("alphaMode", "OPAQUE")
        clear = mode == "BLEND" and base[3] < 0.9 or "KHR_materials_transmission" in ext
        out = Material(m.get("name") or f"material_{i + 1}", colour, metal, rough, min(strong, 4.0) if strong > 0.05
                       else 0.0, None, mode != "OPAQUE" and not clear, m.get("doubleSided", False), clear)
        out.uvset, out.shift = 0, None
        if tex is not None:
            out.picture = self._image(tex["index"])
            out.uvset = tex.get("texCoord", 0)
            t = tex.get("extensions", {}).get("KHR_texture_transform")
            if t:
                out.uvset = t.get("texCoord", out.uvset)
                (ox, oy), (sx, sy), r = t.get("offset", (0, 0)), t.get("scale", (1, 1)), t.get("rotation", 0.0)
                c, s = math.cos(r), math.sin(r)
                out.shift = np.array([[c * sx, s * sy, ox], [-s * sx, c * sy, oy], [0, 0, 1]])
        return out


Material.uvset, Material.shift = 0, None


# --------------------------------------------------------------------------- OBJ

def _mtl(path, scene, found):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        scene.note(f"{os.path.basename(path)} isn't beside it: its colours are missing")
        return
    m = None
    for line in lines:
        w = line.split("#")[0].split()
        if not w:
            continue
        key, rest = w[0].lower(), w[1:]
        try:
            if key == "newmtl":
                m = Material(line.split(None, 1)[1].strip(), metal=0.0, both=True)
                found[m.name] = len(scene.materials)
                scene.materials.append(m)
            elif m is None:
                continue
            elif key == "kd":
                m.colour = tuple(float(v) for v in rest[:3])
            elif key == "ke" and max(float(v) for v in rest[:3]) > 0.05:
                m.glow, m.colour = max(float(v) for v in rest[:3]), tuple(min(float(v), 1.0) for v in rest[:3])
            elif key == "d":
                m.clear = float(rest[-1]) < 0.9
            elif key == "tr":
                m.clear = float(rest[-1]) > 0.1
            elif key == "pm":
                m.metal = float(rest[0])
            elif key == "pr":
                m.rough = float(rest[0])
            elif key == "ns":
                m.rough = min(1.0, math.sqrt(2.0 / (float(rest[0]) + 2.0)))
            elif key == "map_kd":
                name = line.split(None, 1)[1].strip()
                if name.startswith("-"):                 # (options first: the name's the last word)
                    name = rest[-1]
                file = near_file(path, [name])
                if file:
                    with open(file, "rb") as f:
                        m.picture = picture(f.read())
                if m.picture is None:
                    scene.note(f"the picture {name!r} isn't there or can't be read: its material is one colour")
                elif max(m.colour) < 0.02:
                    m.colour = (1.0, 1.0, 1.0)
        except (ValueError, IndexError):
            continue


def _obj(path):
    scene, found = Scene(), {}
    v, vt, vn, vc = [], [], [], []
    groups, name, mat = {}, "body", None
    bad = 0
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read().replace("\\\n", " ")
    for line in text.splitlines():
        w = line.split()
        if not w:
            continue
        key = w[0]
        try:
            if key == "v":
                v.append([float(q) for q in w[1:4]])
                if len(w) >= 7:
                    vc.append([float(q) for q in w[4:7]])
            elif key == "vt":
                vt.append((float(w[1]), 1.0 - float(w[2]) if len(w) > 2 else 0.0))
            elif key == "vn":
                vn.append([float(q) for q in w[1:4]])
            elif key == "f":
                corners = []
                for q in w[1:]:
                    q = q.split("/")
                    a = int(q[0])
                    b = int(q[1]) if len(q) > 1 and q[1] else 0
                    c = int(q[2]) if len(q) > 2 and q[2] else 0
                    corners.append((a - 1 if a > 0 else len(v) + a, b - 1 if b > 0 else len(vt) + b if b else -1,
                                    c - 1 if c > 0 else len(vn) + c if c else -1))
                if len(corners) < 3 or not all(0 <= a < len(v) and b < len(vt) and c < len(vn)
                                               for a, b, c in corners):
                    bad += 1
                    continue
                groups.setdefault((name, mat), []).append(corners)
            elif key in ("o", "g"):
                name = " ".join(w[1:]) or "body"
            elif key == "usemtl":
                mat = line.split(None, 1)[1].strip()
            elif key == "mtllib":
                _mtl(os.path.join(os.path.dirname(os.path.abspath(path)), os.path.basename(
                    line.split(None, 1)[1].strip().replace("\\", "/"))), scene, found)
        except (ValueError, IndexError):
            bad += 1
    if bad:
        scene.note(f"{bad} lines of the file made no sense and were passed over")
    plain = len(scene.materials)
    shaded = len(vc) == len(v) and len(v) > 0
    scene.materials.append(Material(colour=(1.0,) * 3 if shaded else (0.8,) * 3, both=True))
    v = np.array(v, float).reshape(-1, 3)
    vt = np.array(vt, float).reshape(-1, 2)
    vc = np.array(vc, float) if len(vc) == len(v) and len(v) else None
    nodes = {}
    from .made import cut
    for mat in dict.fromkeys(q for _, q in groups):      # (the file that says what they're like isn't there)
        if mat and mat not in found and not shaded:
            found[mat] = len(scene.materials)
            scene.materials.append(Material(mat, both=True))
            scene.materials[-1].known = False
    for (name, mat), faces in groups.items():
        both = {}
        rows = [[both.setdefault(c, len(both)) for c in f] for f in faces]
        keys = np.array(list(both), np.int64)
        p = v[keys[:, 0]]
        m = found.get(mat, plain)
        seen = scene.materials[m].picture is not None and (keys[:, 1] >= 0).all()
        uv = vt[keys[:, 1]] if seen else None
        col = None if vc is None else np.column_stack([vc[keys[:, 0]], np.ones(len(p))])
        if name not in nodes:
            nodes[name] = Node(name, mesh=len(nodes))
            scene.nodes.append(nodes[name])
        nor = np.array(vn, float).reshape(-1, 3)[keys[:, 2]] if len(vn) and (keys[:, 2] >= 0).all() else None
        nodes[name].prims.append(Prim(p, cut(p, rows), m, nor, uv, col))
    return scene
