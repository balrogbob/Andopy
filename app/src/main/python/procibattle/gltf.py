"""glTF 2.0 export with animations (standard library only).

    from procibattle import anim, gltf
    clips = anim.clips("soldier", "rifle")
    gltf.export(clips["idle"]["models"][0], "soldier.glb", texture_png=png, clips=clips)
    gltf.export(model, "soldier.gltf", texture_png=png, clips=clips, skinned=True)

Two layouts:

  nodes (default)  one node and mesh per part, animations move the nodes.
                   Godot, Blender, three.js, Babylon and most custom engines.
  skinned=True     one mesh skinned to a skeleton with one joint per part
                   (each vertex fully on its part's joint). Use this for
                   raylib, whose glTF loader only plays skeletal animation;
                   it also works in Godot, Blender and three.js.

The file extension picks the container: .glb (one binary file, texture
embedded) or .gltf (JSON plus a .bin and a .png beside it, easy to inspect
and to load in custom engines).

Every clip whose frames only move parts (anim clips with "rigid": True)
becomes a named animation, sampled at the clip's fps; looping clips get a
closing keyframe equal to the first so they loop cleanly.
"""

import json
import math
import os
import struct
from array import array

from . import atlas
from .mesh import cross, euler_to_quat, gltf_materials, normalize, split_emissive, sub, used_materials

# --------------------------------------------------------------------------- small matrix helpers (4x4 row-major)


def _m4(m):
    rows = [list(r) for r in m]
    while len(rows) < 4:
        rows.append([0.0, 0.0, 0.0, 1.0])
    return rows


def _mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _inv_rigid(m):
    r = [[m[j][i] for j in range(3)] for i in range(3)]  # transpose of the rotation
    t = [m[0][3], m[1][3], m[2][3]]
    nt = [-(r[i][0] * t[0] + r[i][1] * t[1] + r[i][2] * t[2]) for i in range(3)]
    return [r[0] + [nt[0]], r[1] + [nt[1]], r[2] + [nt[2]], [0.0, 0.0, 0.0, 1.0]]


def _quat(m):
    """Unit quaternion (x, y, z, w) of a rotation matrix's upper 3x3."""
    m00, m01, m02 = m[0][:3]
    m10, m11, m12 = m[1][:3]
    m20, m21, m22 = m[2][:3]
    tr = m00 + m11 + m22
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        w, x, y, z = 0.25 * s, (m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2
        w, x, y, z = (m21 - m12) / s, 0.25 * s, (m01 + m10) / s, (m02 + m20) / s
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2
        w, x, y, z = (m02 - m20) / s, (m01 + m10) / s, 0.25 * s, (m12 + m21) / s
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2
        w, x, y, z = (m10 - m01) / s, (m02 + m20) / s, (m12 + m21) / s, 0.25 * s
    n = math.sqrt(x * x + y * y + z * z + w * w)
    return (x / n, y / n, z / n, w / n)


def _local_poses(bind, frame):
    """Each bind part's local (translation, rotation) in `frame`, relative to its
    bind-pose parent (so a frame may even re-parent parts, as poses sometimes do)."""
    world = {n: _m4(frame.world_matrix(n)) for n in frame.parts}
    out = {}
    for n, p in bind.parts.items():
        w = world.get(n)
        if w is None:  # part missing in this frame: keep the bind pose
            q = euler_to_quat(*p.rot)
            out[n] = (tuple(p.offset), q)
            continue
        local = _mul(_inv_rigid(world[p.parent]), w) if p.parent is not None and p.parent in world else w
        out[n] = ((local[0][3], local[1][3], local[2][3]), _quat(local))
    return out


# --------------------------------------------------------------------------- writer

class _Buffer:
    def __init__(self):
        self.blob = bytearray()
        self.views = []
        self.accessors = []

    def view(self, data, target=None):
        while len(self.blob) % 4:
            self.blob.append(0)
        v = {"buffer": 0, "byteOffset": len(self.blob), "byteLength": len(data)}
        if target:
            v["target"] = target
        self.blob.extend(data)
        self.views.append(v)
        return len(self.views) - 1

    def accessor(self, arr, ctype, count, kind, target=None, minmax=False, comps=1):
        acc = {"bufferView": self.view(arr.tobytes(), target), "componentType": ctype, "count": count, "type": kind}
        if minmax:
            acc["min"] = [min(arr[i::comps]) for i in range(comps)]
            acc["max"] = [max(arr[i::comps]) for i in range(comps)]
        self.accessors.append(acc)
        return len(self.accessors) - 1


def _vertices(tris, matrix=None, layout=None):
    lay = atlas.layout(layout)
    pos, nor, tex = array("f"), array("f"), array("f")
    from .mesh import apply
    for a, b, c, ua, ub, uc, mat in tris:
        if matrix is not None:
            a, b, c = apply(matrix, a), apply(matrix, b), apply(matrix, c)
        n = normalize(cross(sub(b, a), sub(c, a)))
        for p, uv in ((a, ua), (b, ub), (c, uc)):
            pos.extend(p)
            nor.extend(n)
            tex.extend(lay.to_atlas(mat, *uv))
    return pos, nor, tex


def export(model, path, texture_png=None, texture_uri="atlas.png", clips=None, skinned=False, extras=None,
           godot_colliders=False):
    """Write `model` (its bind pose) with the rigid `clips` as animations.
    texture_png: PNG bytes (embedded in .glb, written beside a .gltf); without
    it the material points at texture_uri. Sockets become empty nodes named
    socket_<name>. godot_colliders adds a box mesh per collider named
    "<part>_col<k>-convcolonly", which Godot's importer turns into a static
    collision shape (other engines would draw it, so it is off by default)."""
    binary = path.lower().endswith(".glb")
    buf = _Buffer()
    names = list(model.parts)
    index = {n: i for i, n in enumerate(names)}
    nodes, meshes = [], []

    def part_node(n, p):
        node = {"name": n}
        if any(p.offset):
            node["translation"] = list(p.offset)
        if any(p.rot):
            node["rotation"] = list(euler_to_quat(*p.rot))
        children = [index[c] for c, q in model.parts.items() if q.parent == n]
        if children:
            node["children"] = children
        return node

    lay = atlas.layout(model)

    def add_primitive(pos, nor, tex, extra_attrs=None, material=0):
        count = len(pos) // 3
        attrs = {"POSITION": buf.accessor(pos, 5126, count, "VEC3", 34962, minmax=True, comps=3),
                 "NORMAL": buf.accessor(nor, 5126, count, "VEC3", 34962),
                 "TEXCOORD_0": buf.accessor(tex, 5126, count, "VEC2", 34962)}
        attrs.update(extra_attrs or {})
        return {"attributes": attrs, "material": material, "mode": 4}

    roots = [index[n] for n, p in model.parts.items() if p.parent is None]
    skins = []
    if not skinned:
        shared = {}
        for n, p in model.parts.items():
            node = part_node(n, p)
            if id(p.mesh) in shared:  # the same mesh placed again (prefabs): write it once
                node["mesh"] = shared[id(p.mesh)]
                nodes.append(node)
                continue
            prims = [add_primitive(*_vertices(tris, None, model), material=k)
                     for k, tris in enumerate(split_emissive(p.mesh.tris, lay)) if tris]
            if prims:
                meshes.append({"name": n, "primitives": prims})
                node["mesh"] = len(meshes) - 1
                shared[id(p.mesh)] = node["mesh"]
            nodes.append(node)
        scene_nodes = roots
    else:
        for n, p in model.parts.items():
            nodes.append(part_node(n, p))
        # one primitive per material (lit, emissive, cutout), each skinned to every part
        groups = [[array("f"), array("f"), array("f"), array("H")] for _ in range(3)]
        ibm = array("f")
        for n, p in model.parts.items():
            w = _m4(model.world_matrix(n))
            for g, tris in zip(groups, split_emissive(p.mesh.tris, lay)):
                ppos, pnor, ptex = _vertices(tris, w, model)
                g[0].extend(ppos)
                g[1].extend(pnor)
                g[2].extend(ptex)
                g[3].extend([index[n], 0, 0, 0] * (len(ppos) // 3))
            inv = _inv_rigid(w)
            ibm.extend([inv[r][c] for c in range(4) for r in range(4)])  # column-major
        prims = []
        for k, (pos, nor, tex, joints) in enumerate(groups):
            count = len(pos) // 3
            if not count:
                continue
            weights = array("f", [1.0, 0.0, 0.0, 0.0] * count)
            extra = {"JOINTS_0": buf.accessor(joints, 5123, count, "VEC4", 34962),
                     "WEIGHTS_0": buf.accessor(weights, 5126, count, "VEC4", 34962)}
            prims.append(add_primitive(pos, nor, tex, extra, material=k))
        meshes.append({"name": model.name, "primitives": prims})
        skins.append({"name": "skeleton", "joints": list(range(len(names))), "skeleton": roots[0],
                      "inverseBindMatrices": buf.accessor(ibm, 5126, len(names), "MAT4")})
        nodes.append({"name": model.name, "mesh": 0, "skin": 0})
        scene_nodes = roots + [len(nodes) - 1]

    from . import assembly

    def child(part, node):
        nodes.append(node)
        nodes[index[part]].setdefault("children", []).append(len(nodes) - 1)

    for part, name, pos, quat in assembly.socket_nodes(model):
        if part in index:
            child(part, {"name": name, "translation": list(pos), "rotation": list(quat)})
    if godot_colliders:
        for k, c in enumerate(assembly.colliders(model)):
            if c["part"] not in index:
                continue
            cpos, cnor, ctex = _vertices(assembly.collider_mesh(c).tris, None, model)
            meshes.append({"name": f"{c['part']}_col{k}", "primitives": [add_primitive(cpos, cnor, ctex)]})
            child(c["part"], {"name": f"{c['part']}_col{k}-convcolonly", "mesh": len(meshes) - 1})

    animations = []
    for clip_name, clip in (clips or {}).items():
        frames = clip["models"]
        if not clip.get("rigid", True) or not frames:
            continue
        if any(set(f.parts) != set(model.parts) for f in frames):
            continue
        fps = clip.get("fps") or 1
        poses = [_local_poses(model, f) for f in frames]
        if clip.get("loop") and len(poses) > 1:
            poses.append(poses[0])
        if len(poses) == 1:  # a held pose: two equal keys so every engine sees a duration
            poses.append(poses[0])
            times = [0.0, 0.5]
        else:
            times = [i / fps for i in range(len(poses))]
        t_acc = buf.accessor(array("f", times), 5126, len(times), "SCALAR", minmax=True)
        samplers, channels = [], []
        for n in names:
            # every part gets keys in every clip, even when it holds still: the
            # held pose may differ from the bind pose, and switching clips stays clean
            tr = array("f")
            ro = array("f")
            prev = None
            for pz in poses:
                tr.extend(pz[n][0])
                q = pz[n][1]
                if prev is not None and sum(a * b for a, b in zip(prev, q)) < 0:
                    q = tuple(-v for v in q)  # keep the shortest path between keys
                ro.extend(q)
                prev = q
            for path_, data, kind in (("translation", tr, "VEC3"), ("rotation", ro, "VEC4")):
                out_acc = buf.accessor(data, 5126, len(times), kind)
                samplers.append({"input": t_acc, "output": out_acc, "interpolation": "LINEAR"})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": index[n], "path": path_}})
        if channels:
            animations.append({"name": clip_name, "samplers": samplers, "channels": channels,
                               "extras": {"fps": fps, "loop": bool(clip.get("loop"))}})

    stem = os.path.splitext(os.path.basename(path))[0]
    if texture_png is not None and binary:
        image = {"bufferView": buf.view(bytes(texture_png)), "mimeType": "image/png"}
    elif texture_png is not None:
        image = {"uri": f"{stem}.png"}
        with open(os.path.join(os.path.dirname(os.path.abspath(path)), f"{stem}.png"), "wb") as f:
            f.write(bytes(texture_png))
    else:
        image = {"uri": texture_uri}
    while len(buf.blob) % 4:
        buf.blob.append(0)

    doc = {
        "asset": {"version": "2.0", "generator": "procibattle"},
        "scene": 0,
        "scenes": [{"name": model.name, "nodes": scene_nodes, "extras": dict(model.meta, **(extras or {}))}],
        "nodes": nodes, "meshes": meshes,
        "materials": gltf_materials(),
        "textures": [{"sampler": 0, "source": 0}],
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
        "images": [image],
        "buffers": [{"byteLength": len(buf.blob)}],
        "bufferViews": buf.views, "accessors": buf.accessors,
    }
    used_materials(doc)
    if skins:
        doc["skins"] = skins
    if animations:
        doc["animations"] = animations
    if binary:
        js = json.dumps(doc, separators=(",", ":")).encode()
        js += b" " * ((4 - len(js) % 4) % 4)
        with open(path, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(js) + 8 + len(buf.blob)))
            f.write(struct.pack("<I4s", len(js), b"JSON") + js)
            f.write(struct.pack("<I4s", len(buf.blob), b"BIN\x00") + bytes(buf.blob))
    else:
        doc["buffers"][0]["uri"] = f"{stem}.bin"
        with open(os.path.join(os.path.dirname(os.path.abspath(path)), f"{stem}.bin"), "wb") as f:
            f.write(bytes(buf.blob))
        with open(path, "w") as f:
            json.dump(doc, f, indent=1)
    return {"animations": [a["name"] for a in animations], "skinned": skinned, "nodes": len(nodes)}
