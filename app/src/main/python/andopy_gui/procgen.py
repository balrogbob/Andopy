"""Generated 3D assets on andopy_gui.scene: units, buildings, characters, dungeons and props from the
bundled procibattle generator (https://github.com/balrogbob/Procibattle), drawn with OpenGL ES.

    from andopy_gui import gl, procgen, scene

    view = gl.window("Generated")
    cam = scene.OrbitCamera(distance=6).attach(view)
    world = {}

    def draw(f):
        if not world:                                       # GL objects are made while GL runs
            tank = procgen.build("rts/tank", "heavy", seed=3)   # a procibattle Model (pure Python)
            world["tank"] = procgen.Rig(tank)               # on the GPU, one mesh per moving part
        r = procgen.renderer()
        scene.clear((0.5, 0.6, 0.7, 1))
        r.begin(cam, f)                                     # sun, fog and point lights: r.lights
        world["tank"].draw(r, scene.rotate_y(f.time * 20))
        r.end()

    gl.run(view, draw)

Models are built in Python by procibattle (`procgen.build(asset_id, variant, seed, **params)`, the
same ids as its registry: "rts/tank", "dungeon/dungeon", "characters/fantasy", ...; `procgen.kits()`
lists them). Each model is textured from an atlas of its kit's layout, painted once and cached on
disk (`procgen.texture(layout)`).

- `Static(model)` merges every part into one mesh per atlas: the cheapest to draw (levels, scenery,
  buildings). `Static.merge([(model, matrix), ...])` bakes many placed models into one.
- `Rig(model)` keeps its parts apart so they move: turrets turn, doors open, and clips play
  (`rig.draw(r, matrix, clip="walk", time=t)` with clips from `procgen.clips(model)`).
- `Renderer` draws them with a shader made for these assets: flat-shaded, a sun, up to 8 point lights,
  distance fog, cut-out materials (bars, leaves, cobwebs) and glowing materials that ignore light.

Helpers for games: `screen_ray` (a finger's ray into the world), `project` (a world point to the
screen, for labels and health bars), `ray_plane`, `ray_box` and `quad` (a flat textured square).
"""

import math
import os
import tempfile
import threading
import time

import numpy as np

from andopy_gui import scene, stereo
from andopy_gui.gl import gles as g

__all__ = ["build", "kits", "texture", "atlas_pixels", "Static", "Rig", "Renderer", "Lights", "renderer",
           "clips", "screen_ray", "project", "ray_plane", "ray_box", "quad", "cache_dir", "yaw_matrix", "sockets",
           "Loader", "audio", "samples", "sound", "play", "Music", "SpriteSheet", "effect", "Effects", "Decals",
           "Weather", "Sky", "Water", "landscape", "Terrain", "Viewmodel", "Lod", "lod_chain", "wreck", "emblem_image",
           "flag_image", "image_texture", "nav", "sheet2d_image", "Sheet2D", "Sheets2D",
           "Cutscene", "AdaptiveMusic", "Shields"]


def _pb():
    """procibattle, imported on first use (it is a big package)."""
    import procibattle.registry
    return procibattle


def build(asset_id, variant=None, seed=0, **params):
    """A procibattle Model: build("rts/tank", "heavy", 3), build("dungeon/room", "armory", width=6)."""
    return _pb().registry.build(asset_id, variant, seed, **params)


def kits():
    """{asset id: [variants]} of every generator."""
    return {a.id: list(a.variants) for a in _pb().registry.assets()}


def clips(model, kinds=None):
    """Animation clips of a model: for characters, figure clips (idle, walk, run, attack, hit, die and
    more); for anything with joints (doors, chests, turrets), the asset's own clips if it was built
    from the registry. {name: {"models": [frame models], "fps": n, "loop": bool}}."""
    pb = _pb()
    if getattr(model, "made", None) is not None:  # one of procibattle.made's, from another program's file
        return model.made.clips()
    if "hold" in model.meta:  # a figure (characters, humanoid and undead creatures)
        from procibattle import figure
        return figure.clips(model, kinds or figure.BASE_CLIPS)
    asset = model.meta.get("kit"), model.meta.get("asset")
    if all(asset):
        a = pb.registry.get(f"{asset[0]}/{asset[1]}")
        params = model.meta.get("params", {})
        return a.clips(model.meta.get("variant"), model.meta.get("seed", 0), **params) if a.clips_take_params \
            else a.clips(model.meta.get("variant"), model.meta.get("seed", 0))
    return {"idle": {"models": [model], "fps": 1, "loop": True}}


# --------------------------------------------------------------------------- atlases

def _revision():
    """The bundled procibattle's revision (from its VERSION file), so caches from an older one aren't used."""
    try:
        with open(os.path.join(os.path.dirname(_pb().__file__), "VERSION")) as f:
            return f.read().split()[1].strip(":")
    except (OSError, IndexError):
        return _pb().__version__


def cache_dir():
    """Where painted atlases, sounds and music are kept between runs ($ANDOPY_PROCGEN_CACHE, else
    ~/.cache/andopy_procgen), in a folder for the bundled procibattle's revision."""
    base = os.environ.get("ANDOPY_PROCGEN_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "andopy_procgen")
    global _cache
    if _cache is None:
        for root in (base, os.path.join(tempfile.gettempdir(), "andopy_procgen")):
            d = os.path.join(root, _revision())
            try:
                os.makedirs(d, exist_ok=True)
            except OSError:
                continue
            _cache = d
            _prune(root, d)
            break
        else:
            raise OSError("no writable cache folder for procgen")
    return _cache


_cache = None


def _prune(root, keep):
    """Removes what older procibattle revisions cached in root (their .npy files), keeping keep."""
    for name in os.listdir(root):
        path = os.path.join(root, name)
        try:
            if name.endswith(".npy") and os.path.isfile(path):
                os.remove(path)
            elif os.path.isdir(path) and path != keep:
                for f in os.listdir(path):
                    if f.endswith(".npy"):
                        os.remove(os.path.join(path, f))
                os.rmdir(path)
        except OSError:
            pass


def atlas_pixels(layout="rts", tile=64, style="textured", team="blue", scheme="woodland"):
    """The atlas image of a layout as a numpy (h, w, 4) uint8 array, painted once and cached on disk."""
    path = os.path.join(cache_dir(), f"{layout}_{style}_{team}_{scheme}_{tile}.npy")
    if os.path.exists(path):
        try:
            return np.load(path)
        except (OSError, ValueError):
            pass
    from procibattle import texgen
    img = np.asarray(texgen.atlas_image(scheme=scheme, team=team, tile=tile, layout=layout, style=style))
    if img.shape[2] == 3:
        img = np.concatenate([img, np.full(img.shape[:2] + (1,), 255, np.uint8)], axis=2)
    img = np.ascontiguousarray(img.astype(np.uint8))
    try:
        np.save(path, img)
    except OSError:
        pass
    return img


_textures = {}


def texture(layout="rts", tile=64, style="textured", team="blue", scheme="woodland"):
    """A scene.Texture of a layout's atlas (made once per GL context and kept)."""
    key = (layout, tile, style, team, scheme)
    if key not in _textures:
        _textures[key] = scene.Texture(atlas_pixels(layout, tile, style, team, scheme), smooth=True, repeat=False)
    return _textures[key]


# --------------------------------------------------------------------------- meshes


def _arrays(tris, layout):
    """Vertex arrays of procibattle triangles, flat-shaded unless a made model asks for less: positions, normals,
    atlas uvs (GL's v up)
    and a per-vertex light flag in the color's alpha (0 for glowing materials)."""
    from procibattle import atlas
    lay = atlas.layout(layout)
    n = len(tris)
    if not n:
        return None
    p = np.array([t[0] + t[1] + t[2] for t in tris], dtype=np.float32).reshape(n, 3, 3)
    uv = np.array([t[3] + t[4] + t[5] for t in tris], dtype=np.float32).reshape(n, 3, 2)
    names = sorted({t[6] for t in tris})
    index = {m: i for i, m in enumerate(names)}
    mat = np.array([index[t[6]] for t in tris])
    span = 1.0 - 2.0 * atlas.PAD
    cells = np.array([lay.cell(m) for m in names], dtype=np.float32)  # (col, row) of each material
    glow = np.array([m in lay.unlit for m in names])
    uv = np.clip(uv, 0.0, 1.0)
    u = (cells[mat, 0][:, None] + atlas.PAD + uv[:, :, 0] * span) / lay.cols
    v = (cells[mat, 1][:, None] + atlas.PAD + uv[:, :, 1] * span) / lay.rows
    uvs = np.stack([u, 1.0 - v], axis=-1)  # atlas v runs down the image; GL's runs up
    nrm = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    nrm = np.repeat(nrm, 3, axis=0)
    if getattr(lay, "smooth", 0):             # a model of one's own (procibattle.made) can be round to look at
        from procibattle.made import crease_normals
        nrm = crease_normals(p, lay.smooth).reshape(-1, 3)
    colors = np.ones((n, 3, 4), dtype=np.float32)
    colors[:, :, 3] = np.where(glow[mat], 0.0, 1.0)[:, None]
    return {"positions": p.reshape(-1, 3), "normals": nrm.astype(np.float32),
            "uvs": uvs.reshape(-1, 2).astype(np.float32), "colors": colors.reshape(-1, 4)}


def _gpu(arrays):
    return scene.Mesh(arrays["positions"], arrays["normals"], arrays["uvs"], arrays["colors"])


def _layout(model):
    return model.meta.get("atlas", "rts")


class Static:
    """A model (or many placed models) baked into one GPU mesh per atlas layout. Draw with
    static.draw(renderer, matrix). bounds is ((x, y, z) min, max) in the model's space."""

    def __init__(self, model=None, team="blue", style="textured", _parts=None):
        self.team, self.style = team, style
        groups = _parts if _parts is not None else {_layout(model): model.world_mesh().tris}
        self.meshes = []
        lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
        for layout, tris in groups.items():
            a = _arrays(tris, layout)
            if a is None:
                continue
            lo, hi = np.minimum(lo, a["positions"].min(0)), np.maximum(hi, a["positions"].max(0))
            self.meshes.append((layout, _gpu(a)))
        self.bounds = (lo, hi) if self.meshes else (np.zeros(3), np.zeros(3))
        self.triangles = sum(len(t) for t in groups.values())

    @classmethod
    def merge(cls, placed, team="blue", style="textured"):
        """One Static from [(model, 4x4 matrix), ...]: a whole level in a few draw calls."""
        from procibattle.mesh import Mesh
        groups = {}
        for model, matrix in placed:
            m = Mesh().merge(model.world_mesh(), np.asarray(matrix, dtype=float).tolist())
            groups.setdefault(_layout(model), []).extend(m.tris)
        return cls(team=team, style=style, _parts=groups)

    @classmethod
    def copies(cls, model, matrices, team="blue", style="textured"):
        """One Static of many copies of a model, each placed by a 4x4 matrix (a wood, a crowd of stones): made
        with numpy, so that hundreds take milliseconds, and drawn in one call."""
        return cls.many([(model, matrices)], team, style)

    @classmethod
    def many(cls, groups, team="blue", style="textured"):
        """One Static of many models and their copies, [(model, matrices), ...]: a village, a wood of mixed trees.
        Like copies(), it's quick, and it's drawn in one call for each atlas the models use."""
        out = cls(team=team, style=style, _parts={})
        by = {}
        for model, matrices in groups:
            m = np.asarray(matrices, dtype=np.float32).reshape(-1, 4, 4)
            a = _arrays(model.world_mesh().tris, _layout(model)) if len(m) else None
            if a is None:
                continue
            rot = m[:, :3, :3].transpose(0, 2, 1)
            nrm = (a["normals"] @ rot).reshape(-1, 3)
            nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
            by.setdefault(_layout(model), []).append((
                (a["positions"] @ rot + m[:, None, :3, 3]).reshape(-1, 3), nrm,
                np.tile(a["uvs"], (len(m), 1)), np.tile(a["colors"], (len(m), 1))))
        if not by:
            return out
        for layout, parts in by.items():
            out.meshes.append((layout, scene.Mesh(*(np.concatenate(q) for q in zip(*parts)))))
        ends = [mesh.bounds for _, mesh in out.meshes]
        out.bounds = (np.min([q[0] for q in ends], 0), np.max([q[1] for q in ends], 0))
        out.triangles = sum(mesh.count for _, mesh in out.meshes) // 3
        return out

    def draw(self, r, matrix=None, tint=(1, 1, 1, 1)):
        for layout, mesh in self.meshes:
            r.draw(mesh, matrix, texture(layout, style=self.style, team=self.team), tint)

    def delete(self):
        """Gives the meshes back to the graphics card."""
        for _, mesh in self.meshes:
            mesh.delete()
        self.meshes = []


class Rig:
    """A model whose parts can move, all drawn in one go however many it has. draw(r, matrix) draws the model as built;
    draw(r, matrix, pose=frame) takes part positions from another model with the same parts (a clip
    frame, or the model after asm.pose); draw(r, matrix, clip="walk", time=t) plays a clip from
    clips (procgen.clips(model) by default, made on first use).

    names are the parts with something to draw, and parts ({name: scene.Mesh}) a mesh of each on its own, made when
    it's asked for: for drawing one somewhere else."""

    def __init__(self, model, team="blue", style="textured", clips=None):
        self.model, self.team, self.style = model, team, style
        self.layout = _layout(model)
        made = {}
        for name, part in model.parts.items():
            a = _arrays(part.mesh.tris, self.layout) if part.mesh is not None else None
            if a is not None:
                made[name] = a
        self.names = list(made)
        self._index = {n: k for k, n in enumerate(self.names)}
        self._parts, self._hidden = None, {}
        self._whole = []                      # [(a mesh, the first of its parts, the end of them), ...]
        self._back = None                     # a skin's: what takes its bones back from where they're built
        if model.meta.get("soft") and len(model.parts) <= PLACES:
            self._skin(model)
        for k in range(0, len(made) if self._back is None else 0, PLACES):
            some = [made[n] for n in self.names[k:k + PLACES]]
            mesh = _gpu({q: np.concatenate([a[q] for a in some]) for q in some[0]})
            mesh.attribute(4, np.repeat(np.arange(len(some), dtype=np.float32), [len(a["positions"]) for a in some]), 1)
            self._whole.append((mesh, k, k + len(some)))
        self._clips = clips
        lo, hi = model.world_mesh().bounds()
        self.bounds = (np.array(lo), np.array(hi))
        self._reach = float(np.linalg.norm(self.bounds[1] - self.bounds[0]))   # twice what it fills as built, for
        self._middle = np.array([*(self.bounds[0] + self.bounds[1]) / 2, 1.0], np.float32)    # a clip's stretches
        self._still = {}                      # {id of a clip's frame: (the frame, its parts' places)}

    def _skin(self, model):
        """One mesh in the model's space for a model with a skin that bends (procibattle.made): each corner follows one
        part, or two."""
        self.names = list(model.parts)
        self._index = {n: k for k, n in enumerate(self.names)}
        at = self.matrices()
        tris, follow = [], []
        for name, part in model.parts.items():
            m = at[name].astype(float)
            t = part.mesh.tris if part.mesh is not None else []
            if not t:
                continue
            p = np.array([q[:3] for q in t], float) @ m[:3, :3].T + m[:3, 3]
            tris += [(*map(tuple, c), *q[3:]) for c, q in zip(p.tolist(), t)]
            for f in getattr(part.mesh, "soft", None) or [((name, name, 0.0),) * 3] * len(t):
                follow += [(self._index[a], self._index[b] + 1 + 0.99 * w if w > 0 else 0.0) for a, b, w in f]
        arrays = _arrays(tris, self.layout)
        if arrays is None:
            return
        self._back = np.array([np.linalg.inv(at[n].astype(float)) for n in self.names])
        mesh = _gpu(arrays)
        mesh.attribute(4, np.array(follow, np.float32), 2)
        self._whole.append((mesh, 0, len(self.names)))

    @property
    def parts(self):
        if self._parts is None:
            tris = self.model.parts
            arrays = {n: _arrays(tris[n].mesh.tris, self.layout) for n in self.names if tris[n].mesh is not None}
            self._parts = {n: _gpu(a) for n, a in arrays.items() if a is not None}
        return self._parts

    def delete(self):
        """Gives the meshes back to the graphics card."""
        for mesh in [q[0] for q in self._whole] + list((self._parts or {}).values()):
            mesh.delete()
        self._whole, self._parts = [], None

    @property
    def clips(self):
        if self._clips is None:
            self._clips = clips(self.model)
        return self._clips

    def matrices(self, pose=None, joints=None, turn=None):
        """{part: 4x4 matrix in the model's space} for a pose model (default: as built).

        joints moves parts along the model's joints ({part: amount}, radians or metres as
        meta["joints"] says: a door leaf, a chest lid, spikes); turn turns parts about their own
        y axis ({part: radians}: a turret, a head)."""
        from procibattle.mesh import euler
        src = pose or self.model
        moves = {}
        for j in self.model.meta.get("joints", []):
            if joints and j["part"] in joints:
                moves[j["part"]] = (j.get("type", "rotate"), "xyz".index(j["axis"]), joints[j["part"]])
        out = {}
        for name in src.parts:
            part = src.parts[name]
            offset, rot = list(part.offset), list(part.rot)
            if name in moves:
                kind, axis, amount = moves[name]
                (rot if kind == "rotate" else offset)[axis] += amount
            if turn and name in turn:
                rot[1] += turn[name]
            local = np.array(euler(rot), dtype=np.float32)
            local[:3, 3] = offset
            out[name] = local if part.parent is None else out[part.parent] @ local
        return out

    def sockets(self, matrix=None):
        """{name: world position} of the model's sockets (lights, muzzles, hands), placed by matrix."""
        base = scene.identity() if matrix is None else np.asarray(matrix, dtype=np.float32)
        mats = self.matrices()
        return {n: (base @ mats[s["part"]] @ np.array([*s["pos"], 1.0], dtype=np.float32))[:3]
                for n, s in self.model.meta.get("sockets", {}).items() if s["part"] in mats}

    def frame(self, clip, t):
        """The frame model of a clip at time t (seconds); clips that don't loop hold their last frame."""
        c = self.clips.get(clip) or self.clips["idle"]
        frames = c["models"]
        k = int(t * c.get("fps", 8))
        k = k % len(frames) if c.get("loop", True) else min(k, len(frames) - 1)
        return frames[k]

    def clip_length(self, clip):
        c = self.clips.get(clip) or self.clips["idle"]
        return len(c["models"]) / c.get("fps", 8)

    def draw(self, r, matrix=None, pose=None, clip=None, time=0.0, tint=(1, 1, 1, 1), hide=(), joints=None,
             turn=None, placed=None):
        """Draws the model placed by matrix: as built, in a pose, at a time of a clip, with parts moved
        along joints or turned (see matrices); parts whose names start with an entry of hide are left out.
        Nothing is drawn of a model that's out of the renderer's view."""
        base = scene.identity() if matrix is None else np.asarray(matrix, dtype=np.float32)
        sees = getattr(r, "sees", None)
        if sees is not None:
            size = float(np.sqrt((base[:3, :3] ** 2).sum(axis=0).max()))
            if not sees((base @ self._middle)[:3].tolist(), self._reach * size):
                return
        if clip is not None:
            pose = self.frame(clip, time)
        if placed is not None:                # {part: 4x4 matrix}, worked out already (presence.pose)
            places = self._places(placed)
        elif clip is not None and not joints and not turn:
            places = self._posed(pose)
        else:
            places = self._places(self.matrices(pose, joints, turn))
        if hide:
            hide = tuple(hide)
            gone = self._hidden.get(hide)
            if gone is None:
                gone = self._hidden[hide] = [k for k, n in enumerate(self.names) if n.startswith(hide)]
            if gone:
                places = places.copy()
                places[gone] = 0.0
        tex = texture(self.layout, style=self.style, team=self.team)
        if getattr(r, "whole", False):
            if self._back is not None:
                whole = np.zeros((len(places), 4, 4))
                whole[:, :3], whole[:, 3, 3] = places, 1.0
                places = (whole @ self._back)[:, :3].astype(np.float32)
                places[~whole[:, :3].any((1, 2))] = 0.0
            for mesh, a, b in self._whole:
                r.draw_parts(mesh, places[a:b], base, tex, tint)
            return
        parts = self.parts                    # a renderer that draws its own way: a part at a time
        for k, name in enumerate(self.names):
            if name in parts and places[k].any():
                m = np.eye(4, dtype=np.float32)
                m[:3] = places[k]
                r.draw(parts[name], base @ m, tex, tint)

    def _places(self, placed):
        """The top three rows of each part's matrix, in the order of names; nothing but 0 for one that isn't there."""
        out = np.zeros((len(self.names), 3, 4), np.float32)
        for name, m in placed.items():
            k = self._index.get(name)
            if k is not None:
                out[k] = m[:3]
        return out

    def _posed(self, frame):
        """The places of the parts in a clip's frame, worked out once."""
        got = self._still.get(id(frame))
        if got is None:
            got = self._still[id(frame)] = (frame, self._places(self.matrices(frame)))
        return got[1]


# --------------------------------------------------------------------------- drawing

PLACES = 60          # how many parts are drawn in one go: 180 of the 256 vectors every OpenGL ES 3 has

#  For a Renderer's vertex shader: placed() is where to put a vertex, for model alone or for one part of a Rig.
#  part: which of them, and for a skin 1 and the second it follows, and how much (0 to 0.99): 0 for none.
PLACED = f"""layout(location = 4) in highp vec2 part;
uniform mat4 model;
uniform bool in_parts;
uniform highp vec4 places[{3 * PLACES}];      // the top three rows of each part's matrix
mat4 placed() {{
    if (!in_parts) return model;
    int k = int(part.x + 0.5) * 3;
    vec4 a = places[k], b = places[k + 1], c = places[k + 2];
    if (part.y > 0.5) {{
        k = (int(part.y) - 1) * 3;
        float w = fract(part.y) / 0.99;
        a = mix(a, places[k], w), b = mix(b, places[k + 1], w), c = mix(c, places[k + 2], w);
    }}
    return model * transpose(mat4(a, b, c, vec4(0.0, 0.0, 0.0, 1.0)));
}}
"""

_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec4 color;
""" + PLACED + """
uniform mat4 view, projection;
out vec3 v_normal;
out vec3 v_world;
out vec2 v_uv;
out float v_lit;
void main() {
    mat4 at = placed();
    vec4 world = at * vec4(position, 1.0);
    v_world = world.xyz;
    v_normal = mat3(at) * normal;
    v_uv = uv;
    v_lit = color.a;
    gl_Position = projection * view * world;
}
"""

_FS = """#version 300 es
precision mediump float;
in vec3 v_normal;
in highp vec3 v_world;   // highp: distances past 256 m overflow mediump when squared (fog)
in vec2 v_uv;
in float v_lit;
uniform sampler2D tex;
uniform vec4 tint;
uniform vec3 light_dir;
uniform vec3 light_color;
uniform vec3 ambient;
uniform highp vec3 eye;
uniform int n_points;
uniform vec3 point_pos[8];
uniform vec3 point_color[8];
uniform float point_range[8];
uniform vec3 fog_color;
uniform float fog_near;
uniform float fog_far;
uniform float glow;
out vec4 frag;
void main() {
    vec4 c = texture(tex, v_uv) * tint;
    if (c.a < 0.5) discard;
    vec3 n = normalize(v_normal);
    if (!gl_FrontFacing) n = -n;
    vec3 light = ambient + light_color * max(dot(n, normalize(-light_dir)), 0.0);
    for (int i = 0; i < 8; i++) {
        if (i >= n_points) break;
        vec3 d = point_pos[i] - v_world;
        float k = max(1.0 - length(d) / point_range[i], 0.0);
        light += point_color[i] * k * k * max(dot(n, normalize(d)), 0.0);
    }
    float lit = v_lit * clamp(1.0 - glow, 0.0, 1.0);  // glow 1 or more: shines whatever the light
    vec3 rgb = mix(c.rgb * (1.0 + glow), c.rgb * light, lit);
    float fog = clamp((distance(eye, v_world) - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    frag = vec4(mix(rgb, fog_color, fog), 1.0);
}
"""


class Lights:
    """What a Renderer lights with: a sun (direction it shines, color), ambient light, up to 8 point
    lights [(position, color, range)], and fog (color, near, far: far=0 turns it off)."""

    def __init__(self, sun_dir=(-0.4, -1.0, -0.55), sun=(0.85, 0.82, 0.75), ambient=(0.38, 0.4, 0.45),
                 fog=(0.6, 0.7, 0.8), fog_near=40.0, fog_far=0.0):
        self.sun_dir, self.sun, self.ambient = sun_dir, sun, ambient
        self.fog, self.fog_near, self.fog_far = fog, fog_near, fog_far
        self.points = []

    def nearest(self, lights, to, count=8):
        """Keeps the count point lights of lights nearest to a point (a camera or a player)."""
        to = np.asarray(to, dtype=np.float32)
        self.points = sorted(lights, key=lambda L: float(np.sum((np.asarray(L[0]) - to) ** 2)))[:count]
        return self


class Renderer:
    """Draws procgen meshes. Between begin(camera, frame) and end(), draw(mesh, matrix, texture, tint)
    as often as you like: the camera, lights and fog are set once per begin."""

    def __init__(self):
        self.shader = scene.Shader(_VS, _FS)
        self.lights = Lights()
        self.white = scene.Texture(np.full((2, 2, 4), 255, np.uint8), smooth=False, mipmaps=False)
        self._tex = None
        self.camera = None
        self._sprite = None

    def begin(self, camera, frame, lights=None, cull=True):
        self.camera = camera
        self.aspect = frame.aspect
        self._view = np.asarray(camera.view_matrix(), dtype=np.float32)
        self._proj = np.asarray(camera.projection_matrix(frame.aspect), dtype=np.float32)
        self._L, self._cull = lights or self.lights, cull
        return self.resume()

    def look(self, view, projection):
        """Draws through these matrices from here on, until the next begin() or resume()."""
        self.shader.set("view", view)
        self.shader.set("projection", projection)
        clip = stereo.wide(np.asarray(projection)) @ np.asarray(view)  # its six sides, facing in
        sides = np.concatenate([clip[3] + clip[:3], clip[3] - clip[:3]])
        self._sides = (sides / np.maximum(np.linalg.norm(sides[:, :3], axis=1, keepdims=True), 1e-9)).tolist()

    def sees(self, centre, radius):
        """Whether any of a ball in the world could be in view: what isn't needn't be drawn."""
        x, y, z = centre
        return all(a * x + b * y + c * z + d >= -radius for a, b, c, d in self._sides)

    def resume(self):
        """Sets the renderer's shader and state up again (after drawing with another shader)."""
        s = self.shader.use()
        camera, L, cull = self.camera, self._L, self._cull
        self.look(self._view, self._proj)
        s.set("light_dir", L.sun_dir)
        s.set("light_color", L.sun)
        s.set("ambient", L.ambient)
        s.set("eye", camera.position)
        s.set("fog_color", L.fog)
        s.set("fog_near", L.fog_near)
        s.set("fog_far", L.fog_far if L.fog_far > 0 else 1e9)
        s.set("glow", 0.0)
        pts = L.points[:8]
        s.set("n_points", len(pts))
        if pts:
            for name, k in (("point_pos", 0), ("point_color", 1)):
                g.glUniform3fv(s.uniforms[name][0], len(pts), np.array([p[k] for p in pts], dtype=np.float32).ravel())
            g.glUniform1fv(s.uniforms["point_range"][0], len(pts), np.array([p[2] for p in pts], dtype=np.float32))
        s.set("tex", 0)
        self._tex = None
        g.glEnable(g.GL_DEPTH_TEST)
        if cull:
            g.glEnable(g.GL_CULL_FACE)
            g.glCullFace(g.GL_BACK)
        else:
            g.glDisable(g.GL_CULL_FACE)
        return self

    def draw(self, mesh, matrix=None, tex=None, tint=(1, 1, 1, 1), glow=None):
        """Draws a scene.Mesh (a procgen one, or scene.Mesh.cube()/sphere() with tex None: plain tint)."""
        s = self.shader
        tex = tex or self.white
        if tex is not self._tex:
            tex.bind(0)
            self._tex = tex
        s.set("model", scene.identity() if matrix is None else matrix)
        s.set("tint", tuple(tint) + (1.0,) * (4 - len(tint)))
        if glow is not None:
            s.set("glow", glow)
        mesh.draw()
        if glow is not None:
            s.set("glow", 0.0)

    @property
    def whole(self):
        """Whether a Rig can be drawn in one go: not by a renderer with a draw() of its own, or a vertex shader that
        doesn't use PLACED."""
        return getattr(self.draw, "__func__", None) is Renderer.draw and "places" in self.shader.uniforms

    def draw_parts(self, mesh, places, matrix=None, tex=None, tint=(1, 1, 1, 1)):
        """Draws a mesh made of parts (each vertex's part is its attribute 4), up to PLACES of them, each put in its
        place by the top three rows of its matrix: places, (n, 3, 4). Rig.draw uses it."""
        s = self.shader
        g.glUniform4fv(s.uniforms["places"][0], 3 * len(places), places)
        s.set("in_parts", True)
        self.draw(mesh, matrix, tex, tint)
        s.set("in_parts", False)

    def quads(self, sheet, corners, frames=0, colors=(1, 1, 1, 1)):
        """Draws pictures from a SpriteSheet on quads, blended (sheet.blend) and not hiding what's behind:
        corners (n, 4, 3) world points (the picture's bottom-left, bottom-right, top-right, top-left),
        frames (n,) or one, colors (n, 4) or one RGBA tint."""
        corners = np.asarray(corners, dtype=np.float32).reshape(-1, 4, 3)
        n = len(corners)
        if not n:
            return
        frames = np.broadcast_to(np.asarray(frames, dtype=int) % sheet.count, (n,))
        rc = sheet.rects[frames]
        uv4 = np.stack([rc[:, [0, 1]], rc[:, [2, 1]], rc[:, [2, 3]], rc[:, [0, 3]]], 1)
        order = [0, 1, 2, 0, 2, 3]
        cols = np.broadcast_to(np.asarray(colors, dtype=np.float32).reshape(-1, 4), (n, 4))
        if self._sprite is None:
            self._sprite = (scene.Shader(_SPRITE_VS, _SPRITE_FS), _Batch())
        shader, batch = self._sprite
        s = shader.use()
        L = self._L
        s.set("view", self._view)
        s.set("projection", self._proj)
        s.set("eye", self.camera.position)
        s.set("fog_color", L.fog)
        s.set("fog_near", L.fog_near)
        s.set("fog_far", L.fog_far if L.fog_far > 0 else 1e9)
        additive = sheet.blend == "additive"
        s.set("additive", 1.0 if additive else 0.0)
        s.set("tex", 0)
        sheet.texture.bind(0)
        g.glEnable(g.GL_BLEND)
        if additive:
            g.glBlendFunc(g.GL_ONE, g.GL_ONE)
        else:
            g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glDepthMask(False)
        g.glDisable(g.GL_CULL_FACE)
        batch.draw(corners[:, order].reshape(-1, 3), uv4[:, order].reshape(-1, 2), np.repeat(cols, 6, axis=0))
        g.glDepthMask(True)
        g.glDisable(g.GL_BLEND)
        self.resume()

    def sprites(self, sheet, centres, sizes=1.0, frames=0, colors=(1, 1, 1, 1), axis=None, anchor=0.5):
        """Camera-facing pictures from a SpriteSheet (smoke, sparks, rain, leaves, flags...): centres
        (n, 3); sizes (n,) widths in metres (height from the frame's shape) or (n, 2) widths and
        heights; axis: a direction (or (n, 3)) to stand them along, turning only about it (rain
        along its fall, flags and trees upright); anchor: where the centre is, up the picture
        (0.5 the middle, 0 its foot)."""
        c = np.asarray(centres, dtype=np.float32).reshape(-1, 3)
        n = len(c)
        if not n:
            return
        sz = np.asarray(sizes, dtype=np.float32)
        if sz.ndim == 2:
            w, h = sz[:, 0], sz[:, 1]
        else:
            w = np.broadcast_to(sz, (n,)).astype(np.float32)
            h = w / sheet.aspect
        if axis is None:
            right = np.broadcast_to(self._view[0, :3], (n, 3))
            up = np.broadcast_to(self._view[1, :3], (n, 3))
        else:
            up = np.broadcast_to(np.asarray(axis, dtype=np.float32).reshape(-1, 3), (n, 3))
            up = up / np.maximum(np.linalg.norm(up, axis=1, keepdims=True), 1e-6)
            right = np.cross(up, np.asarray(self.camera.position, dtype=np.float32) - c)
            ln = np.linalg.norm(right, axis=1, keepdims=True)
            right = np.where(ln > 1e-6, right / np.maximum(ln, 1e-6), self._view[0, :3])
        a = np.broadcast_to(np.asarray(anchor, dtype=np.float32), (n,))
        foot = c - up * (h * a)[:, None]
        top = foot + up * h[:, None]
        half = right * (w / 2)[:, None]
        self.quads(sheet, np.stack([foot - half, foot + half, top + half, top - half], 1), frames, colors)

    def end(self):
        g.glDisable(g.GL_CULL_FACE)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        self._tex = None


_SPRITE_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec4 color;
uniform mat4 view, projection;
out vec2 v_uv;
out vec4 v_color;
out vec3 v_world;
void main() {
    v_uv = uv;
    v_color = color;
    v_world = position;
    gl_Position = projection * view * vec4(position, 1.0);
}
"""

_SPRITE_FS = """#version 300 es
precision mediump float;
in vec2 v_uv;
in vec4 v_color;
in highp vec3 v_world;   // highp: distances past 256 m overflow mediump when squared (fog)
uniform sampler2D tex;
uniform highp vec3 eye;
uniform vec3 fog_color;
uniform float fog_near;
uniform float fog_far;
uniform float additive;
out vec4 frag;
void main() {
    vec4 c = texture(tex, v_uv) * v_color;
    if (c.a < 0.004) discard;
    float fog = clamp((distance(eye, v_world) - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    if (additive > 0.5) frag = vec4(c.rgb * c.a * (1.0 - fog), 1.0);
    else frag = vec4(mix(c.rgb, fog_color, fog), c.a);
}
"""


class _Batch:
    """Vertex buffers refilled on every draw: for sprites and quads, which change each frame."""

    def __init__(self):
        self.vao = g.glGenVertexArrays(1)
        g.glBindVertexArray(self.vao)
        self.vbos = []
        for loc, size in ((0, 3), (2, 2), (3, 4)):
            vbo = g.glGenBuffers(1)
            g.glBindBuffer(g.GL_ARRAY_BUFFER, vbo)
            g.glBufferData(g.GL_ARRAY_BUFFER, np.zeros((3, size), np.float32), g.GL_DYNAMIC_DRAW)
            g.glEnableVertexAttribArray(loc)
            g.glVertexAttribPointer(loc, size, g.GL_FLOAT, g.GL_FALSE, 0, 0)
            self.vbos.append(vbo)
        g.glBindVertexArray(0)

    def draw(self, positions, uvs, colors):
        g.glBindVertexArray(self.vao)
        for vbo, data in zip(self.vbos, (positions, uvs, colors)):
            g.glBindBuffer(g.GL_ARRAY_BUFFER, vbo)
            g.glBufferData(g.GL_ARRAY_BUFFER, np.ascontiguousarray(data, dtype=np.float32), g.GL_DYNAMIC_DRAW)
        g.glDrawArrays(g.GL_TRIANGLES, 0, len(positions))
        g.glBindVertexArray(0)


_renderer = []


def renderer():
    """The shared Renderer (made on first use, while GL runs)."""
    if not _renderer:
        _renderer.append(Renderer())
    return _renderer[0]


def quad(size=1.0):
    """A flat square in the XZ plane facing up, uvs 0..1 (for ground, decals, shadows and markers),
    with normals and light: draw it with renderer.draw(mesh, matrix, texture, tint)."""
    h = size / 2
    pos = [(-h, 0, h), (h, 0, h), (h, 0, -h), (-h, 0, h), (h, 0, -h), (-h, 0, -h)]
    uvs = [(0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)]
    return scene.Mesh(pos, [(0, 1, 0)] * 6, uvs, [(1, 1, 1, 1)] * 6)


# --------------------------------------------------------------------------- picking

def screen_ray(camera, frame, x, y):
    """The ray (origin, unit direction) under the pixel (x, y) of the frame (0, 0 is top-left)."""
    ndc = np.array([2 * x / frame.width - 1, 1 - 2 * y / frame.height, 1, 1], dtype=np.float32)
    inv = np.linalg.inv(camera.projection_matrix(frame.aspect) @ camera.view_matrix())
    far = inv @ ndc
    far = far[:3] / far[3]
    origin = np.asarray(camera.position, dtype=np.float32)
    return origin, scene.normalize(far - origin)


def project(camera, frame, point):
    """A world point's pixel (x, y) on the frame, or None behind the camera. (In a headset it may be seen beyond the
    frame's edges: scene.sights tells.)"""
    if scene.through is not None:
        x, y, ok = scene.sights(frame, camera.fov).spot((camera.view_matrix() @ np.array([*point, 1.0]))[:3])
        return (x, y) if ok else None
    p = camera.projection_matrix(frame.aspect) @ camera.view_matrix() @ np.array([*point, 1.0], dtype=np.float32)
    if p[3] <= 1e-6:
        return None
    return (p[0] / p[3] + 1) / 2 * frame.width, (1 - p[1] / p[3]) / 2 * frame.height


def ray_plane(origin, direction, height=0.0):
    """Where a ray meets the horizontal plane y = height, or None."""
    if abs(direction[1]) < 1e-6:
        return None
    t = (height - origin[1]) / direction[1]
    return None if t < 0 else origin + direction * t


def ray_box(origin, direction, lo, hi):
    """Distance along a ray to an axis-aligned box (lo, hi corners), or None if it misses."""
    with np.errstate(divide="ignore", invalid="ignore"):
        inv = 1.0 / np.where(np.abs(direction) < 1e-9, 1e-9, direction)
    t1, t2 = (np.asarray(lo) - origin) * inv, (np.asarray(hi) - origin) * inv
    near, far = float(np.max(np.minimum(t1, t2))), float(np.min(np.maximum(t1, t2)))
    if far < max(near, 0.0):
        return None
    return max(near, 0.0)


def sockets(model):
    """{name: world position} of a procibattle model's sockets: in a prefab, every placed model's
    sockets too ("door_3_4/light", "brazier_2_7/light", "room_0", "start")."""
    out = {}
    for n, s in model.meta.get("sockets", {}).items():
        if s["part"] in model.parts:
            m = np.array(model.world_matrix(s["part"]), dtype=np.float32)
            out[n] = (m @ np.array([*s["pos"], 1.0], dtype=np.float32))[:3]
    return out


def yaw_matrix(x, y, z, yaw_deg=0.0, size=1.0):
    """translate(x, y, z) @ rotate_y(yaw) @ scale(size): where most game objects stand."""
    m = scene.translate(x, y, z) @ scene.rotate_y(yaw_deg)
    return m if size == 1.0 else m @ scene.scale(size)



# --------------------------------------------------------------------------- loading screens

class Loader:
    """Runs a long job a little each frame, so a game can show a progress bar while it generates.

        def make_level():                       # a generator: yield (fraction 0..1, what comes next)
            yield 0.0, "Painting textures"
            procgen.texture("dungeon")
            yield 0.5, "Carving the dungeon"
            world["level"] = procgen.Static(procgen.build("dungeon/dungeon", "crypt", 3))

        loader = procgen.Loader(make_level())

        def draw(f):
            if not loader.done:
                loader.run()                     # steps until about budget seconds have gone (at least one)
                loader.screen(f, ui)             # clears and draws the progress window
                return
            ...

    run() returns True once the generator has finished (its return value is in result). A step that
    raises passes its error on, with a note of the step it was in."""

    def __init__(self, steps, title="Generating", budget=0.05):
        self.steps = iter(steps)
        self.title, self.budget = title, budget
        self.fraction, self.label = 0.0, ""
        self.done, self.result = False, None
        self.started = time.perf_counter()

    def run(self, budget=None):
        if self.done:
            return True
        start = time.perf_counter()
        while True:
            try:
                got = next(self.steps)
            except StopIteration as stop:
                self.done, self.fraction, self.result = True, 1.0, stop.value
                return True
            except Exception as e:  # noqa: BLE001  (say which step failed, then pass it on)
                e.add_note(f"(procgen.Loader, while: {self.label or 'starting'})")
                raise
            if isinstance(got, tuple):
                self.fraction, self.label = float(got[0]), str(got[1])
            elif isinstance(got, str):
                self.label = got
            elif got is not None:
                self.fraction = float(got)
            if time.perf_counter() - start >= (self.budget if budget is None else budget):
                return False

    def window(self, f, note=None):
        """The progress window, centred (call between ui.new_frame(f) and ui.render())."""
        from andopy_gui import imgui
        width = min(460.0, f.width * 0.8)
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((width, 0))
        imgui.begin(self.title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_saved_settings)
        if note:
            imgui.text_wrapped(note)
        imgui.progress_bar(min(1.0, max(0.0, self.fraction)), (-1, 0), f"{int(self.fraction * 100)}%")
        dots = "." * (1 + int((time.perf_counter() - self.started) * 2) % 3)
        imgui.text(f"{self.label}{dots}" if self.label else dots)
        imgui.end()

    def screen(self, f, ui, colour=(0.05, 0.05, 0.06, 1), note=None):
        """A whole loading frame: clears the screen and draws the progress window with ui (an imgui.Renderer)."""
        scene.clear(colour)
        ui.new_frame(f)
        self.window(f, note)
        ui.render()


class Cutscene:
    """Plays a procibattle.cutscene Timeline on a scene.Camera and draws its letterbox bars, fades,
    subtitles and a skip hint over the picture.

        from procibattle import cutscene
        intro = procgen.Cutscene(cutscene.track_intro(track, seed), on_cue=handle)

        def draw(f):
            if not intro.done:
                intro.update(cam, f.dt, actors={"hero": hero_pos})   # moves cam, fires the cues
                ...draw the world with cam...
                ui.new_frame(f)
                intro.overlay(f)
                ui.render()

    Cues named "sound" play their sound (cue data: sound, volume, pitch); every cue also goes to on_cue
    (a function taking the cue dict). skip() jumps to the end and passes the cues that had not fired yet,
    other than sounds, to on_cue, so the game ends up where the cutscene would have left it."""

    def __init__(self, timeline, on_cue=None, sounds=True, actors=None, skip_hint="Tap to skip"):
        from procibattle import cutscene as _cs
        self.timeline, self.on_cue, self.sounds = timeline, on_cue, sounds
        self.playback = _cs.Playback(timeline, actors)
        self.frame, self.skip_hint = None, skip_hint
        self.done = False

    @property
    def t(self):
        return self.playback.t

    def _fire(self, cue, sound=True):
        if cue["name"] == "sound" and self.sounds and sound and cue.get("sound"):
            try:
                play(cue["sound"], cue.get("volume", 0.8), cue.get("pitch", 1.0))
            except Exception:  # noqa: BLE001  (no audio device: the picture goes on)
                pass
        if self.on_cue is not None:
            self.on_cue(cue)

    def apply(self, camera, frame=None):
        """Puts a cutscene frame (the latest by default) on a camera."""
        fr = frame or self.frame
        if fr is None:
            fr = self.frame = self.timeline.sample(self.playback.t, self.playback.actors)
        camera.position = np.array(fr.position, np.float32)
        camera.target = np.array(fr.target, np.float32)
        camera.up = np.array(fr.up, np.float32)
        camera.fov = float(fr.fov)

    def update(self, camera, dt, actors=None):
        """Steps dt seconds, moves the camera and fires the cues due; returns them."""
        if self.done:
            return []
        self.frame, cues = self.playback.step(dt, actors)
        for c in cues:
            self._fire(c)
        self.apply(camera)
        self.done = self.playback.done
        return cues

    def skip(self):
        """Ends the cutscene now (the rest of its cues, but no sounds, still go to on_cue)."""
        if self.done:
            return
        for c in self.playback.skip():
            self._fire(c, sound=False)
        self.frame = self.timeline.sample(self.timeline.duration, self.playback.actors)
        self.done = True

    def overlay(self, f, draw_list=None):
        """Letterbox bars, the fade, the subtitle and the skip hint (between ui.new_frame and ui.render)."""
        from andopy_gui import imgui
        fr = self.frame
        if fr is None:
            return
        dl = draw_list or imgui.get_foreground_draw_list()
        w, h = float(f.width), float(f.height)
        bar = fr.letterbox * h
        if bar > 0.5:
            black = imgui.color_u32(0, 0, 0, 1)
            dl.add_rect_filled((0, 0), (w, bar), black)
            dl.add_rect_filled((0, h - bar), (w, h), black)
        if fr.fade > 0.003:
            c = fr.fade_colour
            dl.add_rect_filled((0, 0), (w, h), imgui.color_u32(c[0], c[1], c[2], min(1.0, fr.fade)))
        sub = fr.subtitle
        if sub and sub["alpha"] > 0:
            size = max(16.0, min(34.0, h * 0.034))
            text = sub["text"][:max(1, int(round(len(sub["text"]) * sub["reveal"])))]
            scale = size / max(1.0, imgui.get_font_size())
            lines = _wrap_lines(text, w * 0.8, lambda s: imgui.calc_text_size(s)[0] * scale)
            y = h - max(bar, h * 0.08) * 0.5 - len(lines) * size * 0.6
            if sub.get("speaker"):
                y -= size * 0.55
            a = sub["alpha"]
            if sub.get("speaker"):
                name = str(sub["speaker"])
                nw = imgui.calc_text_size(name)[0] * scale * 0.8
                _text(dl, ((w - nw) / 2, y - size * 0.4), imgui.color_u32(1.0, 0.82, 0.45, a), name, size * 0.8)
                y += size * 0.75
            for ln in lines:
                lw = imgui.calc_text_size(ln)[0] * scale
                x = (w - lw) / 2
                _text(dl, (x + 2, y + 2), imgui.color_u32(0, 0, 0, a * 0.8), ln, size)
                _text(dl, (x, y), imgui.color_u32(1, 1, 1, a), ln, size)
                y += size * 1.15
        if self.skip_hint and fr.t > 0.8 and not self.done:
            size = max(13.0, h * 0.022)
            hw = imgui.calc_text_size(self.skip_hint)[0] * size / max(1.0, imgui.get_font_size())
            _text(dl, (w - hw - size, max(bar, size) * 0.5 - size * 0.5 + 2), imgui.color_u32(1, 1, 1, 0.55),
                  self.skip_hint, size)


def _wrap_lines(text, width, measure):
    out, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}" if cur else word
        if cur and measure(trial) > width:
            out.append(cur)
            cur = word
        else:
            cur = trial
    return out + ([cur] if cur else [])


def _text(dl, pos, col, text, size):
    try:
        from andopy_gui import imgui
        dl.add_text_font_ptr(imgui.get_font(), size, pos, col, text)
    except Exception:  # noqa: BLE001  (older bindings: the plain size)
        dl.add_text(pos, col, text)


# --------------------------------------------------------------------------- sound

_audio = []
_sounds = {}


def audio():
    """The andopy_audio module, or None where there's no sound (a desktop without it)."""
    if not _audio:
        try:
            import andopy_audio as a
            a.sample_rate()
        except (ImportError, OSError, AttributeError, RuntimeError):
            a = None
        _audio.append(a)
    return _audio[0]


def samples(name, seed=0):
    """A procibattle sound as float32 samples at 22050 Hz (mono), made once and kept on disk. Names:
    battle sounds (gunshot, cannon, explosion, ricochet, engine_tank, ui_click, ack_move...), fantasy
    ones (sword_swing, sword_hit, bow_shot, door_creak, chest_open, coin, potion_drink, spell_cast,
    magic_bolt, fireball, heal, growl, roar, hiss, hurt, death_cry, footstep_stone, level_up...) and
    weather (thunder, thunder_far) and ambient loops (amb_dungeon, amb_cave, amb_forest, amb_night, amb_rain,
    amb_rain_roof, amb_wind, amb_river, amb_tavern, amb_fire, amb_battle)."""
    path = os.path.join(cache_dir(), f"sfx_{name}_{seed}.npy")
    if os.path.exists(path):
        try:
            return np.load(path)
        except (OSError, ValueError):
            pass
    from procibattle import sfx
    data = np.asarray(sfx.make(name, seed), dtype=np.float32)
    try:
        np.save(path, data)
    except OSError:
        pass
    return data


def sound(name, seed=0):
    """An andopy_audio Sound of a procibattle sound (made once), or None without audio."""
    a = audio()
    if a is None:
        return None
    key = (name, seed)
    if key not in _sounds:
        from procibattle import sfx
        _sounds[key] = a.Sound.from_samples(samples(name, seed), rate=sfx.RATE, channels=1)
    return _sounds[key]


def play(name, volume=1.0, pitch=1.0, pan=0.0, loop=False, seed=0, at=None, camera=None, reach=35.0):
    """Plays a procibattle sound (see samples() for names) and returns its Voice, or None without audio.
    With at (a world point) and camera it's there: it fades with distance (silent past reach metres), and is heard
    from its side, or in a headset from all round, however the player moves and turns meanwhile (see
    andopy_gui.ears). at may be something that moves: anything with a .pos, or a function giving a point."""
    snd = sound(name, seed)
    if snd is None:
        return None
    if at is not None and camera is not None:
        return _placed(snd, volume, pitch, loop, at, camera, reach)
    return snd.play(volume=volume, pan=pan, pitch=pitch, loop=loop)


def _placed(snd, volume, pitch, loop, at, camera, reach):
    from andopy_gui import ears
    place = ears.Place(at, camera, reach)
    now = place.now()
    if now[3] <= 0.0 and not loop:
        return None
    return ears.follow(snd.play(volume=volume, pitch=pitch, loop=loop, place=now), place)


def play_samples(data, volume=1.0, pan=0.0, pitch=1.0, rate=22050, at=None, camera=None, reach=35.0):
    """Plays generated mono float32 samples once (a voices.speak() line, an emote, any procibattle sound
    made by hand) and returns its Voice, or None without audio. at, camera, reach: as play() has them."""
    a = audio()
    if a is None or data is None or not len(data):
        return None
    snd = a.Sound.from_samples(np.asarray(data, dtype=np.float32), rate=rate, channels=1)
    if at is not None and camera is not None:
        return _placed(snd, volume, pitch, False, at, camera, reach)
    return snd.play(volume=volume, pan=pan, pitch=pitch)


class Music:
    """A looping piece for a place, from procibattle's music moods: "village", "tavern", "dungeon",
    "exploration" (layer: "calm" or the busier one, "busy"/"danger"...). The first time, it is
    composed and rendered in the background (that takes a while on a phone) and kept on disk; call
    update() each frame and it starts as soon as it's ready. Silent where there's no audio."""

    def __init__(self, mood, seed=0, layer=None, volume=0.4):
        self.mood, self.seed, self.layer, self.volume = mood, seed, layer, volume
        self.voice, self._data, self.wanted = None, None, True
        if audio() is None:
            return
        path = os.path.join(cache_dir(), f"music_{mood}_{seed}_{layer or 'first'}.npy")
        if os.path.exists(path):
            try:
                self._data = np.load(path)
                return
            except (OSError, ValueError):
                pass
        threading.Thread(target=self._render, args=(path,), daemon=True).start()

    def _render(self, path):
        from procibattle import music
        song = music.compose_mood(self.mood, self.seed)
        tracks = song.layers[self.layer] if self.layer in song.layers else next(iter(song.layers.values()))
        x = music.mix(song, tracks, loop=True, reverb=song.reverb, seed=self.seed)
        data = np.ascontiguousarray((np.clip(x, -1, 1) * 32767).astype(np.int16))
        try:
            np.save(path, data)
        except OSError:
            pass
        self._data = data

    @property
    def ready(self):
        return self._data is not None

    def update(self):
        if self.voice is None and self.wanted and self._data is not None:
            from procibattle import music
            snd = audio().Sound.from_samples(self._data, rate=music.RATE, channels=2)
            self.voice = snd.play(volume=self.volume, loop=True)

    def stop(self, fade=1.5):
        self.wanted = False
        if self.voice is not None:
            self.voice.fade(0.0, fade)
            self.voice = None


class AdaptiveMusic:
    """Music that follows the action: procibattle.adaptive's stems played together, each at the volume the
    conductor gives it, so instruments join as danger grows and drop out as it passes.

        tune = procgen.AdaptiveMusic("stealth", seed)    # battle, stealth, boss, dungeon, exploration...
        tune.set(0.1)                                    # the resting level
        tune.threat(adaptive.danger(attacking=2))        # a fight: up to the top layer, held, then easing
        for event in tune.update(dt): ...                # each frame: beats, bars, layer changes, stingers

    The stems and stingers are rendered in the background the first time (kept on disk) and start
    together, in time, as soon as they're ready; the conductor runs from the first frame either way, so
    tune.intensity and tune.layer are there with no audio device too. Stingers play on their bar or
    beat; tune.stinger("rise") asks for one."""

    def __init__(self, mood="battle", seed=0, volume=0.4, intensity=0.0, **conductor):
        from procibattle import adaptive, music
        song = music.compose(seed) if mood == "battle" else music.compose_mood(mood, seed)
        self.mood, self.seed, self.volume = mood, seed, float(volume)
        self.score = adaptive.Score(song)
        self.conductor = adaptive.Conductor(self.score, intensity, **conductor)
        self.voices, self._gains = {}, {}
        self._stems = self._stings = None
        self._sting_sounds = {}
        self.wanted, self.playing_stingers = True, []
        if audio() is None:
            return
        names = [f"stem_{t}" for t in self.score.stems] + [f"sting_{k}" for k in music.STINGERS]
        paths = {n: os.path.join(cache_dir(), f"adaptive_{mood}_{seed}_{n}.npy") for n in names}
        if all(os.path.exists(p) for p in paths.values()):
            try:
                got = {n: np.load(p) for n, p in paths.items()}
                self._take(got)
                return
            except (OSError, ValueError):
                pass
        threading.Thread(target=self._render, args=(paths,), daemon=True).start()

    def _take(self, got):
        self._stings = {n[6:]: v for n, v in got.items() if n.startswith("sting_")}
        self._stems = {n[5:]: v for n, v in got.items() if n.startswith("stem_")}

    def _render(self, paths):
        from procibattle import adaptive
        stems = adaptive.render_stems(self.score, self.seed)
        stings = adaptive.render_stingers(self.score, seed=self.seed)
        got = {}
        for name, x in list(stems.items()) + list(stings.items()):
            key = f"stem_{name}" if name in stems else f"sting_{name}"
            data = np.ascontiguousarray((np.clip(x, -1, 1) * 32767).astype(np.int16))
            try:
                np.save(paths[key], data)
            except OSError:
                pass
            got[key] = data
        self._take(got)

    @property
    def ready(self):
        return self._stems is not None

    @property
    def intensity(self):
        return self.conductor.intensity

    @property
    def layer(self):
        return self.conductor.layer

    def set(self, intensity):
        self.conductor.set(intensity)

    def threat(self, intensity, hold=None):
        self.conductor.threat(intensity, hold)

    def calm(self):
        self.conductor.calm()

    def stinger(self, kind, at="bar"):
        self.conductor.stinger(kind, at)

    def _start(self):
        from procibattle import music
        a = audio()
        gains = self.conductor.gains()
        self._sounds = {name: a.Sound.from_samples(data, rate=music.RATE, channels=2)
                        for name, data in self._stems.items()}
        for name, snd in self._sounds.items():      # ready every voice first, then start them back to back
            v = self.voices[name] = snd.voice()
            v.loop, v.volume = True, self.volume * gains.get(name, 0.0)
            self._gains[name] = gains.get(name, 0.0)
        for v in self.voices.values():
            v.play()

    def update(self, dt):
        """Steps the conductor, sets each stem's volume and plays the stingers due. Returns the events."""
        if not self.voices and self.wanted and self._stems is not None:
            self._start()
        lead = next(iter(self.voices.values()), None)
        clock = lead.position if lead is not None else None
        events = self.conductor.step(dt, clock=clock)
        gains = self.conductor.gains()
        for name, v in self.voices.items():
            g = gains.get(name, 0.0)
            if abs(g - self._gains.get(name, -1.0)) > 0.004:
                v.volume = self.volume * g
                self._gains[name] = g
        for e in events:
            if e["type"] == "stinger" and self.voices and self._stings and e["kind"] in self._stings:
                snd = self._sting_sounds.get(e["kind"])
                if snd is None:
                    from procibattle import music
                    snd = self._sting_sounds[e["kind"]] = audio().Sound.from_samples(
                        self._stings[e["kind"]], rate=music.RATE, channels=2)
                self.playing_stingers = [v for v in self.playing_stingers if v.playing]
                self.playing_stingers.append(snd.play(volume=self.volume))
            elif e["type"] == "loop" and lead is not None:      # keep the stems sample-close
                for v in self.voices.values():
                    if v is not lead and abs(v.position - lead.position) > 0.03:
                        v.position = lead.position
        return events

    def stop(self, fade=1.5):
        self.wanted = False
        for v in list(self.voices.values()) + self.playing_stingers:
            v.fade(0.0, fade)
        self.voices, self.playing_stingers = {}, []


class WeatherSounds:
    """Rain, wind and thunder for the weather. update(dt, rain, wind, sheltered, muffled) every frame fades
    three loops to fit: rain outdoors, rain drumming on the roof when sheltered (0..1: under a roof), and
    wind; muffled (0..1: deep indoors or underground) quietens it all. thunder(distance) rolls in after
    the time sound takes to come that far (343 m a second): a crack and roll close by, a low rumble far
    off. Silent, but still keeping time, where there's no audio."""

    LOOPS = ("amb_rain", "amb_rain_roof", "amb_wind")
    SPEED = 343.0             # metres a second
    NEAR = 1200.0             # closer than this, thunder cracks

    def __init__(self, volume=0.8, seed=0, warm=True):
        self.volume = volume
        self.levels = {n: 0.0 for n in self.LOOPS}
        self.voices = {}
        self.pending = []     # [time due, sound name, volume, pitch, seed]
        self.heard = []       # (time, name, volume) of the thunder played, the last few
        self.t = 0.0
        self._rng = np.random.default_rng(seed)
        if warm and audio() is not None:   # make the sounds now, not when the first bolt strikes
            threading.Thread(target=self._warm, daemon=True).start()

    def _warm(self):
        for name in self.LOOPS:
            samples(name)
        for k in range(3):
            samples("thunder", k)
            samples("thunder_far", k)

    def thunder(self, distance):
        """Lightning distance metres away: its thunder arrives distance / 343 seconds from now."""
        d = max(0.0, float(distance))
        name = "thunder" if d < self.NEAR else "thunder_far"
        loud = float(np.clip(1.25 - d / 3000.0, 0.2, 1.0))
        self.pending.append([self.t + d / self.SPEED, name, loud, float(self._rng.uniform(0.85, 1.1)),
                             int(self._rng.integers(3))])
        self.pending.sort(key=lambda p: p[0])

    def update(self, dt, rain=0.0, wind=0.0, sheltered=0.0, muffled=0.0):
        self.t += max(0.0, float(dt))
        quiet = 1.0 - 0.85 * float(np.clip(muffled, 0, 1))
        cover = float(np.clip(sheltered, 0, 1))
        want = {"amb_rain": rain * (1 - cover), "amb_rain_roof": rain * cover * 0.9,
                "amb_wind": wind * (1 - 0.6 * cover)}
        k = 1.0 - math.exp(-max(0.0, float(dt)) / 0.4)
        a = audio()
        for name in self.LOOPS:
            target = float(np.clip(want[name], 0, 1)) * quiet * self.volume
            level = self.levels[name] = self.levels[name] + (target - self.levels[name]) * k
            v = self.voices.get(name)
            if a is None:
                continue
            if level > 0.004 and v is None:
                v = self.voices[name] = play(name, volume=level, loop=True)
            elif v is not None and level < 0.002:
                v.stop()
                del self.voices[name]
            elif v is not None:
                v.volume = level
        while self.pending and self.pending[0][0] <= self.t:
            _, name, loud, pitch, seed = self.pending.pop(0)
            vol = loud * self.volume * (1.0 - 0.6 * float(np.clip(muffled, 0, 1)))
            self.heard = (self.heard + [(self.t, name, vol)])[-8:]
            if a is not None:
                play(name, volume=vol, pitch=pitch, seed=seed)

    def stop(self, fade=1.0):
        for v in self.voices.values():
            v.fade(0.0, fade)
        self.voices.clear()
        self.pending.clear()
        self.levels = {n: 0.0 for n in self.LOOPS}


# --------------------------------------------------------------------------- sprites: effects, weather, decals

class SpriteSheet:
    """Frames (RGBA images of one size) packed into one texture: animations (fps, loop) or variants to
    pick from. blend is "alpha" or "additive" (fire, sparks, glows). Draw with renderer.sprites() or
    renderer.quads(); made while GL runs."""

    def __init__(self, frames, columns=None, blend="alpha", fps=12, loop=True, smooth=True):
        frames = [np.asarray(fr) for fr in frames]
        frames = [fr if fr.shape[2] == 4 else np.concatenate([fr, np.full(fr.shape[:2] + (1,), 255, np.uint8)], 2)
                  for fr in frames]
        n = len(frames)
        h, w = frames[0].shape[:2]
        cols = columns or max(1, int(math.ceil(math.sqrt(n))))
        rows = (n + cols - 1) // cols
        sheet = np.zeros((rows * h, cols * w, 4), np.uint8)
        rects = []
        for k, fr in enumerate(frames):
            r, c = divmod(k, cols)
            sheet[r * h:(r + 1) * h, c * w:(c + 1) * w] = fr
            du, dv = 0.5 / (cols * w), 0.5 / (rows * h)  # half a texel in, so neighbours never bleed
            rects.append((c / cols + du, 1 - (r + 1) / rows + dv, (c + 1) / cols - du, 1 - r / rows - dv))
        self.rects = np.array(rects, dtype=np.float32)  # u0, v0 (bottom), u1, v1 (top)
        self.texture = scene.Texture(sheet, smooth=smooth, repeat=False, mipmaps=False)
        self.count, self.blend, self.fps, self.loop = n, blend, fps, loop
        self.aspect = w / h

    def frame_at(self, t):
        k = int(t * self.fps)
        return k % self.count if self.loop else min(k, self.count - 1)

    @property
    def length(self):
        return self.count / self.fps


_sheets = {}


def effect(name, seed=0, size=None):
    """The SpriteSheet of a procibattle effect (made once): explosion, smoke, dust, fire, muzzle_flash,
    splash, sparks, debris, impact, scorch, tracer... with its fps, loop and blend."""
    key = ("effect", name, seed, size)
    if key not in _sheets:
        from procibattle import effects
        frames, info = effects.make(name, size, seed)
        _sheets[key] = SpriteSheet(frames, blend=info.get("blend", "alpha"), fps=info.get("fps", 16),
                                   loop=info.get("loop", False))
    return _sheets[key]


class Effects:
    """Effects playing in the world, drawn as camera-facing sprites:

        fx = procgen.Effects()
        fx.spawn("explosion", pos, size=5)          # plays once
        fire = fx.spawn("fire", pos, size=1.5, hold=1e9, anchor=0.0)   # loops until fx.stop(fire)
        each frame: fx.step(dt); between renderer.begin and end: fx.draw(r)"""

    def __init__(self):
        self.live = []

    def spawn(self, name, pos, size=1.0, hold=0.0, rise=0.0, color=(1, 1, 1, 1), anchor=0.5, speed=1.0, seed=0):
        """hold: seconds to keep a looping effect going (0: play it once); rise: metres a second it drifts up."""
        sheet = effect(name, seed)
        fx = {"sheet": sheet, "pos": np.array(pos, dtype=np.float32), "size": size, "t": 0.0, "hold": hold,
              "rise": rise, "color": color, "anchor": anchor, "speed": speed}
        self.live.append(fx)
        return fx

    def stop(self, fx):
        self.live = [x for x in self.live if x is not fx]

    def step(self, dt):
        keep = []
        for fx in self.live:
            fx["t"] += dt * fx["speed"]
            fx["pos"][1] += fx["rise"] * dt
            if fx["t"] < max(fx["hold"], fx["sheet"].length):
                keep.append(fx)
        self.live = keep

    def draw(self, r):
        groups = {}
        for fx in self.live:
            groups.setdefault(id(fx["sheet"]), []).append(fx)
        for fxs in groups.values():
            sheet = fxs[0]["sheet"]
            r.sprites(sheet, [fx["pos"] for fx in fxs], [fx["size"] for fx in fxs],
                      [sheet.frame_at(fx["t"]) if fx["hold"] or not sheet.loop else
                       min(int(fx["t"] * sheet.fps), sheet.count - 1) for fx in fxs],
                      [fx["color"] for fx in fxs], anchor=[fx["anchor"] for fx in fxs])


class Shields:
    """Force fields from procibattle.shields drawn round ships and casters: a hex-cell bubble, additive
    and see-through, bright at its edges, with ripples and a flash spreading from every hit. A ship's
    shield (Shield.ship) is invisible until struck; a ward (Shield.spell) shows faintly while up.

        bubbles = procgen.Shields()
        shield = shields.Shield.ship(120, radii=(3, 1.5, 6))      # from procibattle.shields
        passed = bubbles.strike(shield, ship_matrix, damage, source=attacker_pos)   # shield takes what it can
        each frame: shield.step(dt); bubbles.react(shield, ship_matrix, fx, camera)  # sounds, flares
        between renderer.begin and end: bubbles.draw(r, shield, ship_matrix)

    The bubble is the shield's unit sphere scaled by shield.radii, moved to shield.centre, then placed
    by the owner's matrix (position, turn and size), so it turns with the ship."""

    def __init__(self, level=3):
        self.level = level
        self._gl = None
        self.time = 0.0

    def _ready(self):
        if self._gl is None:
            from procibattle import shields
            h = shields.hex_sphere(self.level)
            mesh = scene.Mesh(h["positions"], h["normals"], h["uvs"], h["colors"], h["indices"])
            self._gl = (scene.Shader(_SHIELD_VS, _SHIELD_FS), mesh)
        return self._gl

    @staticmethod
    def bubble(shield, matrix=None):
        """The bubble's model matrix: the owner's matrix, then the shield's centre and radii."""
        m = scene.identity() if matrix is None else np.asarray(matrix, dtype=np.float32)
        return m @ scene.translate(*shield.centre) @ scene.scale(*shield.radii)

    def local(self, shield, matrix, point):
        """A world point's direction on the shield (a unit vector in the bubble's own frame)."""
        inv = np.linalg.inv(self.bubble(shield, matrix))
        d = (inv @ np.append(np.asarray(point, dtype=np.float32), 1.0))[:3]
        n = float(np.linalg.norm(d))
        return tuple(float(v) for v in (d / n if n > 1e-6 else np.array((0.0, 0.0, 1.0))))

    def surface(self, shield, matrix, direction):
        """The world point on the bubble for a local direction."""
        return (self.bubble(shield, matrix) @ np.append(np.asarray(direction, dtype=np.float32), 1.0))[:3]

    def strike(self, shield, matrix, damage, source=None):
        """A blow from `source` (the attacker or the shot, a world point): the shield soaks what it can
        on the side facing it. Returns the damage that gets through."""
        d = self.local(shield, matrix, source) if source is not None else (0.0, 0.0, 1.0)
        return shield.absorb(damage, d)

    def react(self, shield, matrix, fx=None, camera=None, size=None, sounds=True, volume=0.8, reach=60.0):
        """Plays the shield's events since the last call: its sound for each, a shield_flare (Effects)
        where a hit landed and a shield_break when it gives way. size: the flare's size (default a
        third of the bubble's smallest radius times the owner's scale, at least 0.6)."""
        events = shield.pop_events()
        if not events:
            return events
        m = self.bubble(shield, matrix)
        centre = m[:3, 3].copy()
        span = float(np.min(np.linalg.norm(m[:3, :3], axis=0)))
        for name, d in events:
            at = self.surface(shield, matrix, d) if d is not None else centre
            if fx is not None and name == "hit":
                fx.spawn("shield_flare", at, size or max(0.6, span * 0.7))
            elif fx is not None and name == "break":
                fx.spawn("shield_break", centre, span * 2.4)
            snd = shield.sound(name)
            if sounds and snd:
                play(snd, volume, at=at if camera is not None else None, camera=camera, reach=reach)
        return events

    def step(self, dt):
        """Moves the shimmer on (call once a frame; shields themselves step with shield.step(dt))."""
        self.time += dt

    def draw(self, r, shield, matrix=None, colour=None, visible=None):
        """Draws one bubble (nothing when it is down and has no fresh hits). colour: RGB 0..1 (default
        the shield's); visible: overrides how much shows while idle (0 hides all but the hits)."""
        if not shield.up and not shield.hits:
            return
        shader, mesh = self._ready()
        s = shader.use()
        L = r._L
        model = self.bubble(shield, matrix)
        s.set("model", model)
        s.set("normal_matrix", scene.normal_matrix(model))
        s.set("view", r._view)
        s.set("projection", r._proj)
        s.set("eye", r.camera.position)
        s.set("fog_near", L.fog_near)
        s.set("fog_far", L.fog_far if L.fog_far > 0 else 1e9)
        c = colour or tuple(v / 255.0 for v in shield.colour)
        s.set("colour", tuple(c[:3]))
        idle = shield.idle if visible is None else visible
        s.set("idle", float(idle * shield.rise) if shield.up else 0.0)
        s.set("time", self.time)
        hits = shield.hits[-8:]
        from procibattle.shields import HIT_LIFE
        data = np.zeros((8, 4), np.float32)
        power = np.zeros(8, np.float32)
        for k, (d, age, strength) in enumerate(hits):
            data[k] = (d[0], d[1], d[2], age / HIT_LIFE)
            power[k] = strength
        g.glUniform4fv(s.uniforms["hits"][0], 8, data.ravel())
        g.glUniform1fv(s.uniforms["power"][0], 8, power)
        s.set("n_hits", len(hits))
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthMask(False)
        g.glDisable(g.GL_CULL_FACE)
        mesh.draw()
        g.glDepthMask(True)
        g.glDisable(g.GL_BLEND)
        r.resume()


_SHIELD_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 3) in vec4 color;
uniform mat4 model, view, projection;
uniform mat3 normal_matrix;
out vec3 v_local;
out vec3 v_world;
out vec3 v_normal;
out vec2 v_cell;
void main() {
    v_local = position;
    vec4 w = model * vec4(position, 1.0);
    v_world = w.xyz;
    v_normal = normal_matrix * normal;
    v_cell = color.rg;
    gl_Position = projection * view * w;
}
"""

_SHIELD_FS = """#version 300 es
precision mediump float;
in vec3 v_local;
in highp vec3 v_world;   // highp: distances past 256 m overflow mediump when squared (fog)
in vec3 v_normal;
in vec2 v_cell;
uniform vec3 colour;
uniform highp vec3 eye;
uniform float fog_near;
uniform float fog_far;
uniform float idle;
uniform float time;
uniform vec4 hits[8];
uniform float power[8];
uniform int n_hits;
out vec4 frag;
void main() {
    float rim = v_cell.x;
    float line = smoothstep(0.78, 0.97, rim);
    vec3 V = normalize(eye - v_world);
    float facing = abs(dot(normalize(v_normal), V));
    float fres = pow(1.0 - facing, 2.5);
    float twinkle = 0.5 + 0.5 * sin(time * 2.3 + v_cell.y * 40.0);
    float a = idle * (0.12 + 0.9 * fres + line * (0.35 + 0.8 * fres) * (0.6 + 0.4 * twinkle));
    vec3 dir = normalize(v_local);
    float hot = 0.0;
    for (int i = 0; i < 8; i++) {
        if (i >= n_hits) break;
        float t = clamp(hits[i].w, 0.0, 1.0);
        float d = acos(clamp(dot(dir, hits[i].xyz), -1.0, 1.0));
        float fade = 1.0 - t;
        float spot = exp(-pow(d / (0.28 + 0.22 * t), 2.0)) * fade * fade;
        float front = 0.15 + t * 0.85;
        float ring = exp(-pow((d - front) / 0.12, 2.0)) * fade * fade;
        hot += power[i] * (spot * (0.35 + 1.4 * line) + ring * (0.1 + 0.9 * line));
    }
    hot = min(hot, 1.6);
    a += hot * (0.55 + 0.45 * fres);
    float fog = clamp((distance(eye, v_world) - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    vec3 c = colour * a + vec3(0.7, 0.85, 1.0) * hot * line * 0.5;
    frag = vec4(c * (1.0 - fog), 1.0);
}
"""


class Decals:
    """Marks lying on surfaces: blood_splat, blood_pool, crack, scorch, puddle, oil_stain, moss, leaves,
    dirt, snow, footprints, paw_prints, tyre_tracks, claw_marks, rune_circle (glows), slime,
    paint_splat, bullet_hole (procibattle's decals). add() one, draw(r) them all; past limit the
    oldest go."""

    def __init__(self, names=None, seed=0, size=128, limit=300):
        from procibattle import decals as D
        self.names = list(names or D.NAMES)
        self._frames, self.info = [], {}
        for n in self.names:
            img, info = D.make(n, size, seed)
            self._frames.append(img)
            self.info[n] = info
        self.sheet, self.limit, self.items = None, limit, []
        self._rng = np.random.default_rng(seed)
        self._cache = None

    def add(self, name, x, z, y=0.0, size=None, yaw=None, normal=(0.0, 1.0, 0.0), color=(1, 1, 1, 1)):
        """Puts a decal centred on (x, y, z), lying on a surface facing normal (the ground by default),
        size metres across (default: the decal's own), turned yaw degrees (default: at random)."""
        size = size or self.info[name]["size_m"]
        yaw = math.radians(self._rng.uniform(0, 360) if yaw is None else yaw)
        n = scene.normalize(np.asarray(normal, dtype=np.float32))
        ref = np.array([0, 1, 0], np.float32) if abs(n[1]) < 0.9 else np.array([0, 0, -1], np.float32)
        a = scene.normalize(np.cross(ref, n))
        b = np.cross(n, a)
        a, b = a * math.cos(yaw) + b * math.sin(yaw), b * math.cos(yaw) - a * math.sin(yaw)
        c = np.array([x, y, z], np.float32) + n * 0.02
        h = size / 2
        corners = [c - a * h - b * h, c + a * h - b * h, c + a * h + b * h, c - a * h + b * h]
        self.items.append((self.names.index(name), corners, color, self.info[name]["blend"]))
        self.items = self.items[-self.limit:]
        self._cache = None

    def clear(self):
        self.items, self._cache = [], None

    def draw(self, r):
        if not self.items:
            return
        if self.sheet is None:
            self.sheet = SpriteSheet(self._frames, blend="alpha")
            self.glow = SpriteSheet(self._frames, blend="additive")
        if self._cache is None:
            self._cache = {}
            for blend in ("alpha", "additive"):
                got = [it for it in self.items if it[3] == blend]
                if got:
                    self._cache[blend] = (np.array([it[1] for it in got], np.float32), [it[0] for it in got],
                                          [it[2] for it in got])
        for blend, (corners, frames, colors) in self._cache.items():
            r.quads(self.sheet if blend == "alpha" else self.glow, corners, frames, colors)


class Weather:
    """Weather from procibattle's presets (clear, drizzle, rain, storm, snow, blizzard, hail, fog,
    sandstorm, ashfall, embers, autumn): particles in a box round the camera, fog and dimmer light,
    and lightning. step(dt, camera_pos) and draw(r) each frame, apply(r.lights) before begin().
    preset["ambient"] names the ambient loop to play (amb_rain, amb_wind...); struck is True on the
    frame lightning strikes."""

    def __init__(self, name="rain", seed=0, box=(36.0, 18.0, 36.0), limit=1500):
        from procibattle import weather
        self.name, self.preset = name, weather.preset(name)
        self.particles = weather.Particles(name, seed, box, limit=limit)
        self._frames = weather.sprite(self.preset["sprite"], 32, seed) if self.preset["sprite"] else None
        self.strikes = list(weather.lightning_times(name, 3600, seed))
        self.sheet, self.t, self.flash, self.struck = None, 0.0, 0.0, False

    @staticmethod
    def sky_for(name):
        """The sky a weather preset goes with (overcast for snow, storm for storms), or None."""
        from procibattle import weather
        try:
            return weather.preset(name).get("sky")
        except KeyError:
            return None

    def step(self, dt, centre):
        self.particles.step(dt, centre)
        self.t += dt
        self.struck = bool(self.strikes) and self.strikes[0] <= self.t
        while self.strikes and self.strikes[0] <= self.t:
            self.strikes.pop(0)
        self.flash = 1.0 if self.struck else max(0.0, self.flash - dt * 3.0)

    def apply(self, lights):
        """Darkens and fogs lights (a procgen.Lights) for the weather: call after setting them for clear skies."""
        p = self.preset
        k = p["light"]
        lights.sun = tuple(c * k for c in lights.sun)
        lights.ambient = tuple(c * (0.75 + 0.25 * k) + self.flash * 0.8 for c in lights.ambient)
        if p["fog"]:
            far = min(lights.fog_far or 1e9, 3.0 / p["fog"])
            lights.fog_far, lights.fog_near = far, far * 0.1
            if p.get("fog_colour"):
                lights.fog = tuple(v / 255.0 for v in p["fog_colour"])
        return lights

    def draw(self, r):
        P = self.particles
        if not P.count or self._frames is None:
            return
        if self.sheet is None:
            frames, info = self._frames
            self.sheet = SpriteSheet(frames, blend=info.get("blend", "alpha"), fps=info.get("fps", 1),
                                     loop=info.get("loop", True))
        sprite = self.preset["sprite"]
        n = P.count
        if sprite in ("rain", "hail"):
            speed = np.linalg.norm(P.vel, axis=1)
            axis = P.vel / np.maximum(speed, 1e-6)[:, None]
            length = np.maximum(P.size * 3, speed * (0.05 if sprite == "rain" else 0.012))
            sizes = np.stack([P.size * (1.5 if sprite == "rain" else 3.0), length], 1)
            colors = (0.75, 0.8, 0.88, 0.5) if sprite == "rain" else (0.9, 0.92, 0.95, 0.9)
            r.sprites(self.sheet, P.pos, sizes, P.variant, colors, axis=axis)
        else:
            frames = P.variant if not self.sheet.loop else (P.variant + int(self.t * self.sheet.fps)) % self.sheet.count
            r.sprites(self.sheet, P.pos, P.size * (2.0 if sprite in ("snow", "ash", "ember") else 1.0),
                      frames[:n], (1, 1, 1, 0.9))


# --------------------------------------------------------------------------- sky, water and terrain

_SKY_VS = """#version 300 es
layout(location = 0) in vec3 position;
uniform mat4 view_rot, projection;
out vec3 v_dir;
void main() {
    v_dir = position;
    vec4 p = projection * view_rot * vec4(position, 1.0);
    gl_Position = p.xyww;
}
"""

_SKY_FS = """#version 300 es
precision mediump float;
in vec3 v_dir;
uniform sampler2D tex;
out vec4 frag;
void main() {
    vec3 d = normalize(v_dir);
    float u = atan(d.x, -d.z) / 6.2831853 + 0.5;
    float v = 1.0 - acos(clamp(d.y, -1.0, 1.0)) / 3.1415927;
    frag = vec4(texture(tex, vec2(u, v)).rgb, 1.0);
}
"""


class Sky:
    """A procibattle sky (day, dawn, dusk, night, overcast, storm): drawn behind everything, with the
    sun, clouds or stars, and the light to match. apply(r.lights) before begin(), draw(r) first
    after it; clear_colour is its horizon."""

    def __init__(self, preset="day", seed=0, width=512, cover=None, sun=None):
        """sun: where it is, if not where the preset has it: degrees (up, round)."""
        from procibattle import sky
        s = sky.make(preset, seed, cover, sun)
        self.preset, self.pixels, self.lighting = preset, s.panorama(width), s.lighting()
        self.clear_colour = tuple(self.lighting["clear_colour"]) + (1.0,)
        self._gpu = None

    def apply(self, lights, fog=True):
        L = self.lighting
        lights.sun_dir = tuple(-v for v in L["sun_dir"])
        k = 0.35 + 0.9 * L["sun_intensity"]
        lights.sun = tuple(c * k for c in L["sun_colour"])
        lights.ambient = tuple(0.5 * a + 0.2 * g_ for a, g_ in zip(L["ambient"], L["ground"]))
        if fog:
            lights.fog = L["fog"]
            far = min(600.0, 3.0 / max(L["fog_density"], 1e-4))
            lights.fog_near, lights.fog_far = far * 0.25, far
        return lights

    def draw(self, r):
        if self._gpu is None:
            self._gpu = (scene.Shader(_SKY_VS, _SKY_FS), scene.Mesh.cube(2.0),
                         scene.Texture(self.pixels, smooth=True, repeat=True, mipmaps=False))
        shader, cube, tex = self._gpu
        s = shader.use()
        rot = np.array(r._view, dtype=np.float32)
        rot[:3, 3] = 0
        s.set("view_rot", rot)
        s.set("projection", r._proj)
        s.set("tex", 0)
        tex.bind(0)
        g.glDepthMask(False)
        g.glDepthFunc(g.GL_LEQUAL)
        g.glDisable(g.GL_CULL_FACE)
        cube.draw()
        g.glDepthFunc(g.GL_LESS)
        g.glDepthMask(True)
        r.resume()


class Water:
    """A flat, animated water surface width x depth metres at height level, centred on centre (x, z),
    its texture tiling every tile metres. draw(r, time)."""

    def __init__(self, width, depth, level=0.0, centre=(0.0, 0.0), seed=0, tile=6.0, colour=(36, 86, 132)):
        from procibattle import landscape
        self.frames = landscape.water_frames(128, 16, seed, colour, alpha=255)
        self.size, self.level, self.centre, self.tile = (width, depth), level, centre, tile
        self._gpu = None

    def draw(self, r, time=0.0, fps=8):
        if self._gpu is None:
            (w, d), (cx, cz), y = self.size, self.centre, self.level
            pos = [(cx - w / 2, y, cz + d / 2), (cx + w / 2, y, cz + d / 2), (cx + w / 2, y, cz - d / 2),
                   (cx - w / 2, y, cz + d / 2), (cx + w / 2, y, cz - d / 2), (cx - w / 2, y, cz - d / 2)]
            u, v = w / self.tile, d / self.tile
            uvs = [(0, 0), (u, 0), (u, v), (0, 0), (u, v), (0, v)]
            self._gpu = (scene.Mesh(pos, [(0, 1, 0)] * 6, uvs, [(1, 1, 1, 1)] * 6),
                         [scene.Texture(fr, smooth=True, repeat=True) for fr in self.frames])
        mesh, texs = self._gpu
        r.draw(mesh, None, texs[int(time * fps) % len(texs)])


def landscape(style="hills", seed=0, size=64, cell=2.0, **kw):
    """A procibattle Landscape (plains, hills, mountains, island, canyon, dunes, swamp, tundra): heights,
    height_at(x, z), normal_at, scatter(...) for where trees go. Draw it with procgen.Terrain."""
    from procibattle import landscape as L
    return L.generate(style, seed, size, cell, **kw)


class Terrain:
    """A Landscape on the GPU: its ground (textured from the wilds atlas, in chunks) and its water."""

    def __init__(self, land, chunks=4):
        self.land = land
        self.ground = Static(land.model(chunks, water=False))
        self.water = None if land.water is None else Water(land.extent, land.extent, land.water, seed=land.seed)

    def height_at(self, x, z):
        return self.land.height_at(x, z)

    def draw(self, r, time=0.0):
        self.ground.draw(r)
        if self.water is not None:
            self.water.draw(r, time)


# --------------------------------------------------------------------------- first-person weapons, LOD, wrecks

class Viewmodel:
    """A first-person weapon held in a pair of arms (procibattle's "fps/..." kit: fps/gun pistol, rifle,
    shotgun, crossbow...; fps/bow; fps/melee sword, axe...; fps/magic staff, wand, orb; fps/tool
    torch, lantern, pickaxe; fps/fists) and its clips.

        hands = procgen.Viewmodel("fps/magic", "staff")
        hands.play("cast")                  # plays once, then back to idle (walk while moving)
        hands.update(dt, moving)            # each frame
        hands.draw(r)                       # last: clears depth and draws in front of the camera
        hands.socket(r, "focus")            # where the shot leaves (muzzle, tip, focus)"""

    def __init__(self, asset_id, variant=None, seed=0, team="blue", **params):
        self.model = build(asset_id, variant, seed, **params)
        self.rig = Rig(self.model, team=team)
        self.fov, self.near = self.model.meta.get("fov", 65.0), self.model.meta.get("near", 0.03)
        self.clip = "draw" if "draw" in self.rig.clips else "idle"
        self.t = 0.0
        self._grip = self._fists = None

    def _in_hand(self):
        """In a headset the weapon is in the player's own hand: (where to draw it, what of it isn't), or None."""
        world = scene.through
        if world is None or not hasattr(world, "carry"):
            return None
        if self._grip is None:
            parts, rest = self.model.parts, self.rig.matrices(self.rig.frame("idle", 0.0))
            left = "hand_l" in parts and "hand_r" in parts and any(abs(v) > 0.01 for v in parts["hand_r"].offset)
            hand = "hand_l" if left or "hand_r" not in parts else "hand_r"
            muzzle = self.model.meta.get("sockets", {}).get("muzzle")
            back = np.eye(4)
            if hand in parts and parts[hand].mesh is not None:
                at = np.mean([p for t in parts[hand].mesh.tris for p in t[:3]], axis=0)
                back[:3, 3] = -(np.asarray(rest[hand], float) @ np.array([*at, 1.0]))[:3]
            if muzzle is not None:                       # what shoots points where the hand does
                way = np.asarray(rest[muzzle["part"]], float)[:3, :3] @ np.asarray(muzzle["normal"], float)
                turn = np.eye(4)
                turn[:3, :3] = self._ahead(way)
                back = turn @ back
            if "string" in self.model.meta:              # (nor does a bow point any other way)
                turn = np.eye(4)
                turn[:3, :3] = self._ahead(np.asarray(rest["weapon"], float)[:3, 2])
                back = turn @ back
            meta = self.model.meta
            swings = muzzle is None and (meta.get("asset", "").split("/")[-1] in ("melee", "fists", "tool") or
                                         meta.get("variant") == "melee")
            fists = {k: np.asarray(v, float) for k, v in self.model.meta.get("fists", {}).items()}
            fists = {k: v if v.shape == (4, 4) else np.vstack([v, (0, 0, 0, 1)]) for k, v in fists.items()}
            others = ("arm_", "hand_l" if hand == "hand_r" else "hand_r", *([hand] if hand in fists else ()))
            pair = self.model.meta.get("family") not in ("bow", "fists")         # (those aren't held with both)
            self._fists = fists.get(hand), fists.get(others[1]) if pair else None, hand, others[1]
            self._string, self._still = fists.get(others[1]), rest
            self._grip = int(hand == "hand_r"), swings, back, others
            if "skin" in self.model.meta:                # (the player's other hand is like the ones on it)
                world.stage.dress(like=(self.model.meta["skin"], self.model.meta.get("sleeve", "")))
        side, swings, back, others = self._grip
        m = world.carry(side, swings)
        return None if m is None else ((m @ back).astype(np.float32), others, swings)

    @staticmethod
    def _ahead(way):
        """What turns that way to -z, and keeps it level."""
        z = -way / np.linalg.norm(way)
        x = np.cross((0.0, 1.0, 0.0), z)
        x /= np.linalg.norm(x)
        return np.stack([x, np.cross(z, x), z])

    @property
    def busy(self):
        """Playing something other than idle or walk."""
        return self.clip not in ("idle", "walk")

    def play(self, clip):
        if clip not in self.rig.clips:
            return False
        self.clip, self.t = clip, 0.0
        return True

    def update(self, dt, moving=False):
        self.t += dt
        base = "walk" if moving and "walk" in self.rig.clips else "idle"
        if not self.busy:
            self.clip = base
        elif not self.rig.clips[self.clip].get("loop", False) and self.t >= self.rig.clip_length(self.clip):
            self.clip, self.t = base, 0.0

    _at = None                                           # where it was drawn in a headset's hand, else None

    def _base(self, r):
        return np.linalg.inv(np.asarray(r._view, dtype=np.float32))

    def draw(self, r, tint=(1, 1, 1, 1)):
        held = self._in_hand()
        if held is not None:
            clip, t = ("idle", 0.0) if held[2] or self.clip == "walk" else (self.clip, self.t)
            self._at = held[0], clip, t
            one, two, a, b = self._fists
            mats, back, works = self.rig.matrices(self.rig.frame(clip, t)), self._grip[2], scene.through.stage.works
            mine, hide = works.seen(self, back @ self._still["weapon"]), held[1]
            if held[2]:
                scene.through.stage.blows.seen(self, back @ self._still["weapon"], (back @ self._still[a])[:3, 3])
            if mine and works.bow:                       # drawn by hand (andopy_gui.handling)
                clip, t = "idle", 0.0
                mats = self.rig.matrices(self.rig.frame(clip, t))
                two, hide = self._string, (*hide, "string")
            elif mine and works.each and clip == "fire":
                was = mats["weapon"] @ np.linalg.inv(self._still["weapon"])
                mats.update({k: was @ self._still[k] for k in ("action", b) if k in mats})
            for name, m in works.moves().items() if mine else ():
                mats[name] = mats[name] @ m
            if one is not None:                          # finer hands than its own, where those are
                scene.through.fits(back @ mats[a] @ one, None if two is None else back @ mats[b] @ two)
            self.rig.draw(r, held[0], placed=mats, tint=tint, hide=hide)
            if mine and works.bow:
                works.string(r, held[0] @ mats["weapon"])
            return
        self._at = None
        if any(h.keeps for h in getattr(getattr(scene.through, "stage", None), "hands", ())):    # (it's put away)
            return
        g.glClear(g.GL_DEPTH_BUFFER_BIT)
        self.rig.draw(r, self._base(r), clip=self.clip, time=self.t, tint=tint)

    def socket(self, r, name):
        """The world position of a socket of the weapon (muzzle, tip, focus) as it is drawn now, or None."""
        s = self.model.meta.get("sockets", {}).get(name)
        if s is None:
            return None
        base, clip, t = self._at or (self._base(r), self.clip, self.t)
        mats = self.rig.matrices(self.rig.frame(clip, t))
        return (base @ mats[s["part"]] @ np.array([*s["pos"], 1.0], dtype=np.float32))[:3]


class Cockpit:
    """The view from a vehicle's own seat: a cab round the camera (procibattle's "cockpit/..." kit) whose
    wheel, sticks, needles and lamps follow the game.

        cab = procgen.Cockpit(car_model)            # the one that goes with a vehicle, in its paint
        cab = procgen.Cockpit("cockpit/car", "gt")  # or one by name
        cab.seat(camera, matrix)                    # each frame: the camera to the driver's eyes
        ...draw the world, without the vehicle itself...
        cab.draw(r, speed=41.0, steer=0.3)          # last, before r.end(): over all else
        cab.leave(camera)                           # when the view changes: the camera's own lens again
        got = cab.by_hand(view)                     # {"steer": 0.4}: what the player holds, in a headset

    matrix is the vehicle's, standing on the ground (or the water) and facing +z, as its model is drawn.
    The values are procibattle.kits.cockpits' (cab.values lists what this one shows); a cab passes over
    those it has no use for. pictures={"map": texture} puts a scene.Texture on one of its screens."""

    def __init__(self, vehicle, variant=None, seed=0, team="blue", **params):
        from procibattle.kits import cockpits
        name = vehicle if isinstance(vehicle, str) else ""
        if not name.startswith("cockpit/"):
            found = cockpits.suits(vehicle, variant)
            if found is None:
                raise ValueError(f"no cockpit goes with {name or vehicle.name}")
            name, variant, own = found
            params = {**own, **params}
        self.kit, self.model = cockpits, build(name, variant, seed, **params)
        self._made, self._team = (name, variant, seed, params), team
        self._bare = self._holds = self._sticks = None          # (without painted hands; what's to be taken hold of)
        meta = self.model.meta
        self.values = cockpits.values(self.model)
        self.scales = cockpits.scales(self.model)
        self.eye = np.array(meta["eye"], dtype=np.float32)
        self.height = float(meta["eye_height"])
        self.rig = Rig(self._still_as_one(self.model), team=team, clips={})
        self._screens = {}
        self._lens = None
        self._turn = np.eye(3, dtype=np.float32)

    @staticmethod
    def _still_as_one(m):
        """A model with everything that never moves joined into one part, to draw it at one go."""
        from procibattle.mesh import Mesh, Model
        moving = {d["part"] for d in m.meta["drives"]}

        def still(name):
            while name is not None:
                if name in moving:
                    return False
                name = m.parts[name].parent
            return True
        keep = {s["part"] for s in m.meta["screens"].values()}
        out, whole = Model(m.name, m.meta), Mesh()
        for name, p in m.parts.items():
            fixed = still(name) and name not in keep
            if fixed and p.mesh is not None and len(p.mesh):
                whole.merge(p.mesh, m.world_matrix(name))
            out.add(name, Mesh() if fixed else p.mesh, p.offset, p.rot, p.parent)
        out.add("still", whole)
        return out

    def seat(self, camera, matrix, height=None, at=None, turn=0.0, nod=0.0):
        """Puts the camera at the driver's eyes, looking ahead, leaning as the vehicle does. height: of the
        eyes above the vehicle's origin (default: the real thing's); at: their place in the vehicle's space
        instead; turn and nod: looking round, radians to the right and up."""
        m = np.asarray(matrix, dtype=np.float32)
        axes = m[:3, :3] / np.maximum(np.linalg.norm(m[:3, :3], axis=0), 1e-9)
        place = (self.eye[0], self.height if height is None else height, 0.0) if at is None else at
        eye = (m @ np.array([*place[:3], 1.0], dtype=np.float32))[:3]
        if self._lens is None:
            self._lens = (camera.fov, np.array(camera.up, dtype=np.float32))
        camera.kind, camera.scale, camera.hands = "riding", 1.0, self._bare is not None
        if scene.through is not None and scene.through.want:         # (their own head does the looking)
            camera.position, camera.target, camera.up = eye, eye + axes[:, 2] * 10.0, axes[:, 1].copy()
            self._turn = axes
            return
        nod = max(-1.4, min(1.4, nod + self.model.meta["look"]))
        ahead = np.array([-math.sin(turn) * math.cos(nod), math.sin(nod), math.cos(turn) * math.cos(nod)], np.float32)
        camera.position = eye
        camera.target = eye + axes @ ahead * 10.0
        camera.up = axes[:, 1].copy()
        camera.fov = self.model.meta["fov"]
        self._turn = axes

    def leave(self, camera):
        """Gives the camera back the lens it had before seat(); does nothing if it was not in the seat."""
        if self._lens is not None:
            camera.fov, camera.up = self._lens
            camera.kind = camera.scale = camera.hands = None
            camera.rides = False
            self._lens = None
        if self._holds is not None:
            self._holds.drop()

    def _controls(self, stays):
        """Its wheels, sticks and levers, as andopy_gui.holds has them."""
        from andopy_gui import holds
        out, m = [], self.model
        joints = {d["part"]: 0.0 for d in m.meta["drives"]}         # (with everything in its middle)
        mats, off = self.rig.matrices(joints=joints), np.eye(4)
        off[:3, 3] = -self.eye
        done = set()
        for e in m.meta.get("grips", []):
            name = e["part"]
            if any(v in done for v in e["values"]):         # (the other seat's)
                continue
            done |= set(e["values"])
            at = off @ np.asarray(mats[name], float)
            if e["kind"] == "wheel":
                c = holds.Wheel(name, at, e["r"], e["turn"])
            elif e["kind"] == "yoke":
                c = holds.Yoke(name, at, e["at"], e["turn"], e["slide"])
            elif e["kind"] == "stick":
                keeps = [k for k, v in zip(("aside", "ahead"), e["values"]) if v in stays]
                c = holds.Stick(name, at, e["at"][0][1], e["lean"], keeps)
            else:
                d = next(d for d in m.meta["drives"] if d["part"] == name)
                c = holds.Lever(name, at, e["at"][0][1], max(abs(v) for v in d["out"]), e["bar"])
            c.values, c.drive = e["values"], [d for d in m.meta["drives"] if d["value"] in e["values"]]
            out.append(c)
        return out

    def by_hand(self, view, stays=()):
        """In a headset, the player's own hands take hold of its wheel, sticks and levers (andopy_gui.holds): what
        they do with them, {value: how much}, as draw() has them; only what's held. Call it each frame they're in the
        seat, before draw(). stays: values of a stick that keeps where it's put ("walk")."""
        from andopy_gui import holds, vr
        if vr.stage(view) is None:
            return {}
        if self._holds is None:
            self._holds = holds.Holds(self._controls(stays))
        if not self._holds.keep(view):
            return {}
        if self._bare is None:
            name, variant, seed, params = self._made
            self._bare = Rig(self._still_as_one(build(name, variant, seed, **{**params, "hands": "none"})),
                             team=self._team, clips={})
        out = {}
        for c in self._holds.controls:
            if c.hands:
                got = c.value if isinstance(c.value, tuple) else (c.value, )
                for name, v in zip(c.values, got):
                    out[name] = self._worth(c, name, v)
        return out

    def mech_sticks(self, view, t):
        """by_hand(), for a mech's seat: what its two sticks and their buttons say (andopy_gui.holds.MechSticks), or
        None without a headset. t: the game's time in seconds. A hand that has a stick is no gamepad meanwhile."""
        from andopy_gui import holds
        self.by_hand(view)
        if self._holds is None or self._holds.stage is None:
            return None
        if self._sticks is None:
            name = {v: c.name for c in self._holds.controls for v in c.values}
            if "walk" not in name or "pitch_stick" not in name:
                return None
            self._holds.quiet = "held"
            self._sticks = holds.MechSticks(self._holds, name["walk"], name["pitch_stick"])
        self._sticks.step(t)
        return self._sticks

    def _worth(self, c, name, v):
        """What a value is, when what it drives has gone v of its way (-1 to 1: to the right, or ahead)."""
        if hasattr(c, "across"):
            d = next(d for d in c.drive if d["value"] == name)
            (i0, i1), (o0, o1) = d["in"], d["out"]
            return min(max(i0 + (v * c.lean - o0) / (o1 - o0) * (i1 - i0), min(i0, i1)), max(i0, i1))
        return -v if name == "pitch_stick" else v        # (back is nose up)

    def _by_hand(self, joints):
        """The parts that hands have moved, as they are."""
        from andopy_gui import holds
        for c in self._holds.controls:
            if isinstance(c, holds.Stick):
                moved = {c.values[0]: c.aside, c.values[1]: c.ahead}
            elif isinstance(c, holds.Yoke):
                moved = {c.values[0]: c.angle, c.values[1]: c.push}
            else:
                moved = {c.values[0]: c.ahead if isinstance(c, holds.Lever) else c.angle}
            if c.hands or not isinstance(c, holds.Lever) and any(abs(v) > 1e-3 for v in moved.values()):
                for d in c.drive:
                    if d["part"].startswith("arm_"):
                        continue
                    joints[d["part"]] = moved[d["value"]]

    def _screen(self, name):
        if name not in self._screens:
            s = self.model.meta["screens"][name]
            a, b, c, d = [np.array(p, dtype=np.float32) for p in s["corners"]]
            pos = np.stack([d, c, b, d, b, a])
            n = np.cross(c - d, b - d)
            uv = np.array([(0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)], dtype=np.float32)
            col = np.tile(np.array([1, 1, 1, 0], dtype=np.float32), (6, 1))    # it shines
            self._screens[name] = scene.Mesh(pos, np.tile(n / np.linalg.norm(n), (6, 1)), uv, col), s["part"]
        return self._screens[name]

    def draw(self, r, values=None, tint=(1, 1, 1, 1), pictures=None, **more):
        """Draws the cab over what is on the screen, its parts moved by the values."""
        g.glClear(g.GL_DEPTH_BUFFER_BIT)
        joints = self.kit.state(self.model, values, **more)
        head = scene.through if self._bare is not None else None
        rig = self._bare if head is not None else self.rig
        if head is not None and self._holds is not None:
            self._by_hand(joints)
        cam, s = r.camera, r.shader.use()
        # drawn round the origin rather than out in the world, so a cab a kilometre away does not tremble
        view = np.array(r._view, dtype=np.float32)
        view[:3, 3] = 0.0
        if scene.through is not None:                    # (but the player's head may be anywhere about the seat)
            v = np.asarray(r._view, float)
            view[:3, 3] = v[:3, 3] + v[:3, :3] @ np.asarray(cam.position, float)
        lens = scene.perspective(cam.fov, r.aspect, self.model.meta["near"], 60.0)
        if scene.through is not None:
            scene.through.lens = lens                    # (what's drawn next, hands and all, is in there too)
        r.look(view, lens)
        s.set("eye", (0.0, 0.0, 0.0))
        s.set("n_points", 0)
        base = np.eye(4, dtype=np.float32)
        base[:3, :3] = self._turn
        base[:3, 3] = -self._turn @ self.eye
        shown = {n: t for n, t in (pictures or {}).items() if n in self.model.meta["screens"]}
        hide = [self.model.meta["screens"][n]["part"] for n in shown]
        rig.draw(r, base, joints=joints, tint=tint, hide=hide)
        if shown:
            mats = rig.matrices(joints=joints)
            for n, tex in shown.items():
                mesh, part = self._screen(n)
                r.draw(mesh, base @ mats[part], tex)
        r.resume()


class Lod:
    """Levels of detail of a model: as built, then simplified (procibattle's lod.simplify keeps the parts,
    so rigs still move), each a Static (or a Rig with rig=True), picked by the camera's distance:
    the first level nearer than distances[0], the next up to distances[1]... draw(r, matrix, **kw)."""

    def __init__(self, model, ratios=(1.0, 0.45, 0.2), distances=(40.0, 90.0), rig=False, team="blue",
                 style="textured", chain=None):
        """chain: the models already simplified (procgen.lod_chain(model)), to share between Lods."""
        kind = Rig if rig else Static
        self.levels = [kind(m, team=team, style=style) for m in (chain or lod_chain(model, ratios))]
        self.distances = distances
        self.bounds = self.levels[0].bounds

    def pick(self, r, matrix=None):
        at = np.zeros(3) if matrix is None else np.asarray(matrix)[:3, 3]
        d = float(np.linalg.norm(np.asarray(r.camera.position) - at))
        return self.levels[min(sum(d > x for x in self.distances), len(self.levels) - 1)]

    def draw(self, r, matrix=None, **kw):
        self.pick(r, matrix).draw(r, matrix, **kw)


def lod_chain(model, ratios=(1.0, 0.45, 0.2)):
    """[model, simplified copies...] for each ratio, largest first (procibattle's lod.lod_chain)."""
    from procibattle import lod
    return lod.lod_chain(model, ratios)


def wreck(model, seed=0, burn=0.65):
    """A burnt, broken copy of a unit, building or prop model (procibattle's damage.wreck)."""
    from procibattle import damage
    return damage.wreck(model, seed, burn)


def emblem_image(seed=0, primary=None, size=128):
    """A faction emblem (RGBA numpy image; procibattle's emblems.emblem)."""
    from procibattle import emblems
    return np.asarray(emblems.emblem(seed, primary, size)[0])


def flag_image(seed=0, primary=None, width=128):
    """A faction flag (RGBA numpy image) to go with emblem_image's emblem of the same seed."""
    from procibattle import emblems
    return np.asarray(emblems.flag(seed, primary, width)[0])


def image_texture(pixels, smooth=True):
    """A scene.Texture of an image (numpy, RGB or RGBA): procibattle.ui panels, bars, markers and
    selection circles, emblems, portraits... for imgui.image(tex.id, size, (0, 1), (1, 0)) or a quad."""
    return scene.Texture(np.asarray(pixels), smooth=smooth, repeat=False, mipmaps=False)


# --------------------------------------------------------------------------- 2D sprite sheets

def sheet2d_image(asset, variant=None, view="topdown", ppm=28, rows=None, directions=None):
    """A procibattle.sprites2d sheet (RGBA numpy image, info), rendered once and kept on disk. Rows are
    the asset's clips and states (a rock's cracked and rubble, a belt's left and right corners, a cart's
    half and full loads...), columns the ways it faces: r0, r90, r180, r270 turn it clockwise on screen
    (eight directions for animals). rows / directions: only those (see sprites2d.sheet). Seconds of work
    the first time: use Sheets2D to have it done in the background."""
    import hashlib
    import json
    from procibattle import pngio, sprites2d
    key = repr((asset, variant, view, ppm, rows, directions))
    name = f"sheet2d_{asset.replace('/', '_')}_{variant}_{hashlib.sha1(key.encode()).hexdigest()[:10]}"
    path = os.path.join(cache_dir(), name)
    try:
        img = pngio.read_png(path + ".png")
        with open(path + ".json", encoding="utf-8") as fh:
            return img, json.load(fh)
    except (OSError, ValueError):
        pass
    img, info = sprites2d.sheet(asset, variant, view, ppm, rows=rows, directions=directions)
    try:
        pngio.write_png(path + ".png", img)
        with open(path + ".json", "w", encoding="utf-8") as fh:
            json.dump(info, fh)
    except OSError:
        pass
    return img, info


class Sheet2D:
    """A 2D sprite sheet to draw with a Dear ImGui draw list. The texture is made on the first draw (so
    make one anywhere, draw it while GL runs). Points are on screen, in pixels; scale is screen pixels to
    a sheet pixel (sheets are drawn at ppm pixels to the metre, so a tile T pixels across is T / ppm).

        belt = procgen.Sheet2D(*procgen.sheet2d_image("factory/belt", "belt"))
        belt.draw(dl, "work_left", x, y, scale, column=1, frame=belt.frame_at("work_left", t))
    """

    def __init__(self, image, info):
        self.image, self.info = image, info
        self._tex = None

    @property
    def texture(self):
        if self._tex is None:
            self._tex = image_texture(self.image)
        return self._tex

    def has(self, row):
        return row in self.info["animations"]

    def frame_at(self, row, t):
        """The frame of a row's animation t seconds in (it loops, or holds its last frame)."""
        a = self.info["animations"][row]
        n = int(t * a["fps"])
        return n % a["frames"] if a.get("loop", True) else min(n, a["frames"] - 1)

    def uv(self, row, frame=0, column=0):
        """The uv corners of a cell (GL images are upside down: v runs up)."""
        h, w = self.image.shape[:2]
        cw, ch = self.info["cell"]
        r = self.info["animations"][row]["row"] + frame
        return (column * cw / w, 1 - r * ch / h), ((column + 1) * cw / w, 1 - (r + 1) * ch / h)

    def draw(self, dl, row, x, y, scale, column=0, frame=0, tint=0xFFFFFFFF):
        """Draws a cell with its anchor (the model's origin) at screen point (x, y)."""
        ax, ay = self.info["anchor"]
        cw, ch = self.info["cell"]
        uv0, uv1 = self.uv(row, frame, column)
        dl.add_image(self.texture.id, (x - ax * scale, y - ay * scale),
                     (x + (cw - ax) * scale, y + (ch - ay) * scale), uv0, uv1, tint)

    def draw_turned(self, dl, row, x, y, scale, clockwise, column=0, frame=0, tint=0xFFFFFFFF):
        """Draws a cell turned clockwise degrees on screen about its anchor. Top-down, with +x right and +z
        down, a thing heading yaw (0 toward +z) is column r0 turned by -yaw."""
        ax, ay = self.info["anchor"]
        cw, ch = self.info["cell"]
        a = math.radians(clockwise)
        c, s = math.cos(a), math.sin(a)
        pts = [(x + (u * c - v * s) * scale, y + (u * s + v * c) * scale)
               for u, v in ((-ax, -ay), (cw - ax, -ay), (cw - ax, ch - ay), (-ax, ch - ay))]
        (u0, v0), (u1, v1) = self.uv(row, frame, column)
        dl.add_image_quad(self.texture.id, *pts, (u0, v0), (u1, v0), (u1, v1), (u0, v1), tint)


class Sheets2D:
    """2D sprite sheets rendered in a background thread, so a game goes on while they're made: get()
    gives the Sheet2D, or None while it's still being drawn (ask again next frame).

        sheets = procgen.Sheets2D(ppm=28)
        rock = sheets.get("work/rock", "copper_vein")          # None at first
        sheets.progress                                       # (done, asked for)
    """

    def __init__(self, view="topdown", ppm=28):
        self.view, self.ppm = view, ppm
        self.ready, self.failed = {}, {}
        self._queue, self._asked = [], []
        self._lock = threading.Lock()
        self._thread = None

    def _key(self, asset, variant, rows, directions):
        return (asset, variant, tuple(rows) if rows else None,
                tuple(tuple(d) for d in directions) if directions else None)

    def get(self, asset, variant=None, rows=None, directions=None):
        k = self._key(asset, variant, rows, directions)
        got = self.ready.get(k)
        if got is not None or k in self.failed:
            return got
        with self._lock:
            if k not in self._asked:
                self._asked.append(k)
                self._queue.append(k)
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._work, name="sheets2d", daemon=True)
                self._thread.start()
        return None

    def _work(self):
        while True:
            with self._lock:
                if not self._queue:
                    self._thread = None
                    return
                k = self._queue[0]
            asset, variant, rows, dirs = k
            try:
                img, info = sheet2d_image(asset, variant, self.view, self.ppm, list(rows) if rows else None,
                                          [tuple(d) for d in dirs] if dirs else None)
                self.ready[k] = Sheet2D(img, info)
            except Exception as e:  # noqa: BLE001  no such asset or state: it's drawn without
                self.failed[k] = e
            with self._lock:
                self._queue.pop(0)

    @property
    def progress(self):
        return len(self.ready) + len(self.failed), len(self._asked)

    @property
    def busy(self):
        return bool(self._queue)

    def wait(self, timeout=None):
        """Blocks until everything asked for is drawn (tests, loading screens); False on a timeout."""
        end = None if timeout is None else time.monotonic() + timeout
        while self._queue:
            if end is not None and time.monotonic() > end:
                return False
            time.sleep(0.01)
        return True


def nav(model, **kw):
    """The walkable-area grid of a model (procibattle.nav.from_model: cell, agent_height, agent_radius,
    max_step...): is_walkable(x, y, z), height_at(x, z), nearest(x, y, z), path(start, goal)."""
    from procibattle import nav as N
    return N.from_model(model, **kw)
