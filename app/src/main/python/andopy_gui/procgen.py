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
- `Rig(model)` keeps a mesh per part so parts move: turrets turn, doors open, and clips play
  (`rig.draw(r, matrix, clip="walk", time=t)` with clips from `procgen.clips(model)`).
- `Renderer` draws them with a shader made for these assets: flat-shaded, a sun, up to 8 point lights,
  distance fog, cut-out materials (bars, leaves, cobwebs) and glowing materials that ignore light.

Helpers for games: `screen_ray` (a finger's ray into the world), `project` (a world point to the
screen, for labels and health bars), `ray_plane`, `ray_box` and `quad` (a flat textured square).
"""

import os
import tempfile

import numpy as np

from andopy_gui import scene
from andopy_gui.gl import gles as g

__all__ = ["build", "kits", "texture", "atlas_pixels", "Static", "Rig", "Renderer", "Lights", "renderer",
           "clips", "screen_ray", "project", "ray_plane", "ray_box", "quad", "cache_dir", "yaw_matrix", "sockets"]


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
    if "rig" in model.meta:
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

def cache_dir():
    """Where painted atlases are kept between runs ($ANDOPY_PROCGEN_CACHE, else ~/.cache/andopy_procgen)."""
    d = os.environ.get("ANDOPY_PROCGEN_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "andopy_procgen")
    try:
        os.makedirs(d, exist_ok=True)
        return d
    except OSError:
        d = os.path.join(tempfile.gettempdir(), "andopy_procgen")
        os.makedirs(d, exist_ok=True)
        return d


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
    """Flat-shaded vertex arrays of procibattle triangles: positions, normals, atlas uvs (GL's v up)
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
    colors = np.ones((n, 3, 4), dtype=np.float32)
    colors[:, :, 3] = np.where(glow[mat], 0.0, 1.0)[:, None]
    return {"positions": p.reshape(-1, 3), "normals": np.repeat(nrm, 3, axis=0).astype(np.float32),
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

    def draw(self, r, matrix=None, tint=(1, 1, 1, 1)):
        for layout, mesh in self.meshes:
            r.draw(mesh, matrix, texture(layout, style=self.style, team=self.team), tint)


class Rig:
    """A model with one GPU mesh per part, so parts can move. draw(r, matrix) draws the model as built;
    draw(r, matrix, pose=frame) takes part positions from another model with the same parts (a clip
    frame, or the model after asm.pose); draw(r, matrix, clip="walk", time=t) plays a clip from
    clips (procgen.clips(model) by default, made on first use)."""

    def __init__(self, model, team="blue", style="textured", clips=None):
        self.model, self.team, self.style = model, team, style
        self.layout = _layout(model)
        self.parts = {}
        for name, part in model.parts.items():
            a = _arrays(part.mesh.tris, self.layout) if part.mesh is not None else None
            if a is not None:
                self.parts[name] = _gpu(a)
        self._clips = clips
        lo, hi = model.world_mesh().bounds()
        self.bounds = (np.array(lo), np.array(hi))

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
             turn=None):
        """Draws the model placed by matrix: as built, in a pose, at a time of a clip, with parts moved
        along joints or turned (see matrices); parts whose names start with an entry of hide are left out."""
        if clip is not None:
            pose = self.frame(clip, time)
        base = scene.identity() if matrix is None else np.asarray(matrix, dtype=np.float32)
        tex = texture(self.layout, style=self.style, team=self.team)
        for name, m in self.matrices(pose, joints, turn).items():
            mesh = self.parts.get(name)
            if mesh is not None and not any(name.startswith(h) for h in hide):
                r.draw(mesh, base @ m, tex, tint)


# --------------------------------------------------------------------------- drawing

_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec4 color;
uniform mat4 model, view, projection;
out vec3 v_normal;
out vec3 v_world;
out vec2 v_uv;
out float v_lit;
void main() {
    vec4 world = model * vec4(position, 1.0);
    v_world = world.xyz;
    v_normal = mat3(model) * normal;
    v_uv = uv;
    v_lit = color.a;
    gl_Position = projection * view * world;
}
"""

_FS = """#version 300 es
precision mediump float;
in vec3 v_normal;
in vec3 v_world;
in vec2 v_uv;
in float v_lit;
uniform sampler2D tex;
uniform vec4 tint;
uniform vec3 light_dir;
uniform vec3 light_color;
uniform vec3 ambient;
uniform vec3 eye;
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

    def begin(self, camera, frame, lights=None, cull=True):
        s = self.shader.use()
        self.camera = camera
        self.aspect = frame.aspect
        L = lights or self.lights
        s.set("view", camera.view_matrix())
        s.set("projection", camera.projection_matrix(frame.aspect))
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

    def end(self):
        g.glDisable(g.GL_CULL_FACE)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        self._tex = None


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
    """A world point's pixel (x, y) on the frame, or None behind the camera."""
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

