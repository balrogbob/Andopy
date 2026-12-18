"""Texel splatting: 3D pixel art whose pixels stay put as the camera turns and moves.

The technique is Dylan Ebert's ("Texel Splatting: Perspective-Stable 3D Pixel Art", arXiv 2603.14587;
reference implementation MIT licensed, https://github.com/dylanebert/texel-splatting). The scene is rendered
into a small cube probe from an origin snapped to a world grid, every texel is shaded there (lit, outlined,
posterized in OKLab), and each texel is then drawn as a little world-space quad. A pixel belongs to a
direction from a fixed point, not to the screen, so turning the camera never makes pixels crawl; the origin
only jumps when the camera crosses a grid cell, and the old and new probes crossfade with a dither. A third
probe at the eye fills the gaps the grid probe can't see (behind pillars), drawn behind all the others.

andopy_texel.c (built into libandopy_voxel) does the per-texel work: world positions from the depth, edge
masks that decide how far a quad may grow, outlines, posterizing, culling to the view, and a BVH for game
ray casts. The GPU captures the probes (OpenGL ES 3, no compute shaders needed) and draws the quads.

    import andopy_texel as tx
    from andopy_gui import gl, procgen, scene

    view = gl.window("Texels")
    cam = scene.Camera(position=(0, 1.6, 6), target=(0, 1, 0), fov=70, near=0.05, far=80)
    world = {}

    def draw(f):
        if not world:
            s = world["scene"] = tx.Scene()
            s.add(procgen.Static(procgen.build("dungeon/props", "barrel", seed=2)), scene.translate(0, 0, 0))
            s.add_ground(40, (0.32, 0.4, 0.25))
            world["tx"] = tx.Splatter(s)
        world["tx"].render(cam, f)               # sky, then the splats; actors after, with depth
        r = world["tx"].actor_renderer()          # a procgen Renderer that posterizes the same way
        ...

Scene.add takes procgen Statics (or scene Meshes with a texture) placed by a matrix: the static world that
probes capture. Moving things (players, monsters, pickups) are actors: draw them each frame after render()
with actor_renderer(), or blocky with `with splatter.pixelated(cam, f, 3) as r:` (drawn at a third of the
resolution). Change lights (scene.lights: a procgen.Lights) or call scene.touch() after editing the scene:
the probes are captured again. scene.bvh() casts rays against the same triangles (ground, walls, sight).
"""

import ctypes

import numpy as np

# Face f looks along F; R = F x U is screen x, U screen y. The same table as andopy_texel.c (tx_faces).
FACES = (
    ((1, 0, 0), (0, 0, 1), (0, 1, 0)),
    ((-1, 0, 0), (0, 0, -1), (0, 1, 0)),
    ((0, 1, 0), (-1, 0, 0), (0, 0, -1)),
    ((0, -1, 0), (-1, 0, 0), (0, 0, 1)),
    ((0, 0, 1), (-1, 0, 0), (0, 1, 0)),
    ((0, 0, -1), (1, 0, 0), (0, 1, 0)),
)


class TexelError(RuntimeError):
    pass


class _Probe(ctypes.Structure):
    _fields_ = [("n", ctypes.c_int), ("faces", ctypes.c_int), ("origin", ctypes.c_float * 3),
                ("near", ctypes.c_float), ("far", ctypes.c_float), ("bands", ctypes.c_float),
                ("outlines", ctypes.c_int), ("expansion", ctypes.c_float), ("cull", ctypes.c_int),
                ("clip", ctypes.c_float * 16), ("margin", ctypes.c_float), ("slack", ctypes.c_float)]


class _Buffers(ctypes.Structure):
    _fields_ = [("colour", ctypes.c_char_p), ("geo", ctypes.c_char_p), ("normal", ctypes.c_char_p)]


_lib = None


def _load():
    global _lib
    if _lib is not None:
        return _lib
    from andopy_gui import _platform
    lib = _platform.load_library("andopy_voxel", "ANDOPY_VOXEL_LIB", TexelError)
    P, I, F, V = ctypes.c_void_p, ctypes.c_int, ctypes.c_float, None
    for name, res, args in (("tx_faces", ctypes.POINTER(F), []), ("tx_posterize", V, [P, I, F, F]),
                            ("tx_splat", I, [ctypes.POINTER(_Probe), ctypes.POINTER(_Buffers), P, I]),
                            ("tx_bvh_new", P, [P, I]), ("tx_bvh_free", V, [P]), ("tx_bvh_nodes", I, [P]),
                            ("tx_bvh_rays", I, [P, P, P, I, F, I, P, P, P])):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = res, args
    _lib = lib
    return lib


def available():
    """Whether the native library loads here."""
    try:
        _load()
        return True
    except (TexelError, OSError, AttributeError):
        return False


def native_faces():
    """The face table as the C library has it: (6, 3, 3) F, R, U."""
    p = _load().tx_faces()
    return np.array([p[i] for i in range(54)], dtype=np.float32).reshape(6, 3, 3)


def posterize(rgb, bands=32, shift=0.0):
    """sRGB colours (..., 3) in 0..1 quantized to bands OKLab lightness steps (shift: bands lighter/darker)."""
    a = np.array(rgb, dtype=np.float32)
    flat = np.ascontiguousarray(a.reshape(-1, 3))
    _load().tx_posterize(flat.ctypes.data, len(flat), float(bands), float(shift))
    return flat.reshape(a.shape)


def splat(n, colour, geo, normal, origin, near=0.05, far=80.0, bands=32, outlines=True, expansion=0.5,
          faces=0x3F, clip=None, margin=0.1, slack=0.5):
    """Quads of a captured probe: colour, geo and normal are glReadPixels bytes of a 6n x n image (see
    andopy_texel.c). Returns (quads, 4, 4) float32: x, y, z and, as a float, the colour's RGB8 bytes
    and the texel's object id (Scene.add's) as the fourth byte."""
    lib = _load()
    p = _Probe(n=n, faces=faces, near=near, far=far, bands=bands, outlines=int(bool(outlines)),
               expansion=expansion, cull=0 if clip is None else 1, margin=margin, slack=slack)
    p.origin[:] = [float(v) for v in origin]
    if clip is not None:
        p.clip[:] = [float(v) for v in np.asarray(clip, dtype=np.float32).ravel()]
    size = 6 * n * n * 4
    for b in (colour, geo, normal):
        if len(b) < size:
            raise TexelError(f"probe buffers need {size} bytes, got {len(b)}")
    bufs = _Buffers(bytes(colour), bytes(geo), bytes(normal))
    cap = 6 * n * n
    out = np.empty((cap, 4, 4), dtype=np.float32)
    count = lib.tx_splat(ctypes.byref(p), ctypes.byref(bufs), out.ctypes.data, cap)
    return out[:count]


# --------------------------------------------------------------------------------------------- rays


class Bvh:
    """Ray casts against triangles ((n, 3, 3) world points), in native code: for ground, walls and sight."""

    def __init__(self, tris):
        self.lib = _load()
        self.tris = np.ascontiguousarray(np.asarray(tris, dtype=np.float32).reshape(-1, 9))
        self.handle = self.lib.tx_bvh_new(self.tris.ctypes.data, len(self.tris)) if len(self.tris) else None

    def __del__(self):
        h, self.handle = getattr(self, "handle", None), None
        if h and _lib is not None:
            _lib.tx_bvh_free(h)

    @property
    def nodes(self):
        return self.lib.tx_bvh_nodes(self.handle) if self.handle else 0

    def rays(self, origins, dirs, tmax=1e9, any=False):
        """(t, tri, normal) for each ray: t -1 where it misses (dirs needn't be unit: t is in their units)."""
        o = np.ascontiguousarray(np.asarray(origins, dtype=np.float32).reshape(-1, 3))
        d = np.ascontiguousarray(np.broadcast_to(np.asarray(dirs, dtype=np.float32).reshape(-1, 3), o.shape))
        n = len(o)
        t = np.full(n, -1.0, np.float32)
        tri = np.full(n, -1, np.int32)
        nrm = np.zeros((n, 3), np.float32)
        if self.handle and n:
            self.lib.tx_bvh_rays(self.handle, o.ctypes.data, d.ctypes.data, n, float(tmax), int(bool(any)),
                                 t.ctypes.data, tri.ctypes.data, nrm.ctypes.data)
        return t, tri, nrm

    def ray(self, origin, direction, tmax=1e9):
        """(t, normal) of the nearest hit, or (None, None)."""
        t, _, n = self.rays([origin], [direction], tmax)
        return (float(t[0]), n[0]) if t[0] >= 0 else (None, None)

    def blocked(self, a, b):
        """Whether anything lies between points a and b."""
        a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
        t, _, _ = self.rays([a], [b - a], 0.999, any=True)
        return bool(t[0] >= 0)

    def ground(self, x, z, top=50.0, depth=100.0):
        """The height of the first surface below (x, top, z), or None."""
        t, _ = self.ray((x, top, z), (0, -1, 0), top + depth)
        return None if t is None else top - t


# --------------------------------------------------------------------------------------------- scene


class Scene:
    """The static world probes capture: procgen Statics (or scene Meshes) placed by matrices, and lights
    (a procgen.Lights: sun, ambient, up to 8 point lights, fog). sky is (zenith, horizon) colours."""

    def __init__(self, lights=None, sky=((0.36, 0.48, 0.72), (0.86, 0.72, 0.58))):
        from andopy_gui import procgen
        self.lights = lights or procgen.Lights(fog_far=0.0)
        self.sky = sky
        self.items = []       # (mesh, texture or None, matrix, tint, object id 1..255)
        self._keys = []       # the add() handle of each item
        self._tris = []       # (handle, world triangles)
        self._ids = {}        # handle: object id
        self._next = 0
        self.version = 0
        self._bvh = None
        self._bounds = None
        self._sig = None

    def add(self, thing, matrix=None, tint=(1, 1, 1, 1), texture=None, solid=True, same_as=None):
        """Adds a procgen Static (or a scene.Mesh, drawn with texture; texels with alpha under 0.5 are
        left out) at matrix; returns a handle for remove() and Splatter.tint(). Each thing gets an object
        id (1..255: neighbouring texels of different ids get an outline), or same_as's (another handle):
        no outline between them (decals on a floor). solid: rays hit it."""
        from andopy_gui import procgen, scene
        m = scene.identity() if matrix is None else np.asarray(matrix, dtype=np.float32)
        self._next += 1
        handle = self._next
        oid = self._ids[same_as] if same_as in self._ids else (handle - 1) % 255 + 1
        self._ids[handle] = oid
        if hasattr(thing, "meshes"):
            parts = [(mesh, procgen.texture(layout, style=thing.style, team=thing.team))
                     for layout, mesh in thing.meshes]
        else:
            parts = [(thing, texture)]
        for mesh, tex in parts:
            self.items.append((mesh, tex, m, tuple(tint) + (1.0,) * (4 - len(tint)), oid))
            self._keys.append(handle)
            if solid:
                p = np.asarray(mesh.positions, dtype=np.float32)
                p = p[:len(p) // 3 * 3]
                w = p @ m[:3, :3].T + m[:3, 3]
                self._tris.append((handle, w.reshape(-1, 3, 3)))
        self.touch()
        return handle

    def remove(self, handle):
        """Takes away what add() returned handle for (the probes are captured again)."""
        keep = [i for i, k in enumerate(self._keys) if k != handle]
        self.items = [self.items[i] for i in keep]
        self._keys = [self._keys[i] for i in keep]
        self._tris = [t for t in self._tris if t[0] != handle]
        self._ids.pop(handle, None)
        self.touch()

    def object_id(self, handle):
        """The object id (1..255) add() gave handle: what its splats carry."""
        return self._ids[handle]

    def add_ground(self, size=60.0, colour=(0.35, 0.42, 0.28), y=0.0, cells=24, rough=0.0, seed=1, height=None):
        """A square of ground centred on the origin: cells x cells quads at y, or height(x, z) (numpy arrays
        in, heights out: a hill), raised by up to rough metres of noise."""
        from andopy_gui import scene
        rng = np.random.default_rng(seed)
        k = cells + 1
        xs = np.linspace(-size / 2, size / 2, k, dtype=np.float32)
        h = (rng.random((k, k)).astype(np.float32) - 0.5) * 2 * rough + y
        if height is not None:
            gx, gz = np.meshgrid(xs, xs, indexing="ij")
            h += np.asarray(height(gx, gz), dtype=np.float32)
        quads = []
        for i in range(cells):
            for j in range(cells):
                a = (xs[i], h[i, j], xs[j])
                b = (xs[i + 1], h[i + 1, j], xs[j])
                c = (xs[i + 1], h[i + 1, j + 1], xs[j + 1])
                d = (xs[i], h[i, j + 1], xs[j + 1])
                quads += [a, d, c, a, c, b]
        p = np.array(quads, dtype=np.float32)
        tri = p.reshape(-1, 3, 3)
        nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
        cols = np.tile(np.array([*colour, 1.0], np.float32), (len(p), 1))
        shade = 0.9 + 0.2 * rng.random(len(tri)).astype(np.float32)   # a little per-triangle variety
        cols[:, :3] *= np.repeat(shade, 3)[:, None]
        mesh = scene.Mesh(p, np.repeat(nrm, 3, axis=0), np.zeros((len(p), 2), np.float32), cols)
        return self.add(mesh)

    def touch(self):
        """Call after changing the scene's items: probes are captured again."""
        self.version += 1
        self._bvh = None
        self._bounds = None

    def bvh(self):
        """A Bvh of every solid triangle (made again after changes)."""
        if self._bvh is None:
            tris = np.concatenate([t for _, t in self._tris]) if self._tris else np.zeros((0, 3, 3), np.float32)
            self._bvh = Bvh(tris)
        return self._bvh

    def bounds(self):
        if self._bounds is None:
            if self._tris:
                t = np.concatenate([t for _, t in self._tris]).reshape(-1, 3)
                self._bounds = (t.min(0), t.max(0))
            else:
                self._bounds = (np.full(3, -1.0, np.float32), np.ones(3, np.float32))
        return self._bounds

    def _check_lights(self):
        L = self.lights
        sig = (tuple(L.sun_dir), tuple(L.sun), tuple(L.ambient),
               tuple((tuple(np.round(np.asarray(p[0], float), 3)), tuple(p[1]), float(p[2])) for p in L.points[:8]))
        if sig != self._sig:
            if self._sig is not None:
                self.version += 1
            self._sig = sig


# --------------------------------------------------------------------------------------------- shaders

_POSTER = """
vec3 tx_lin(vec3 c) { return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(vec3(0.04045), c)); }
vec3 tx_srgb(vec3 c) {
    c = max(c, vec3(0.0));
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), c));
}
vec3 tx_posterize(vec3 rgb, float bands) {
    if (bands <= 0.0) return rgb;
    vec3 c = tx_lin(clamp(rgb, 0.0, 1.0));
    vec3 lms = vec3(0.4122214708 * c.r + 0.5363325363 * c.g + 0.0514459929 * c.b,
                    0.2119034982 * c.r + 0.6806995451 * c.g + 0.1073969566 * c.b,
                    0.0883024619 * c.r + 0.2817188376 * c.g + 0.6299787005 * c.b);
    lms = pow(max(lms, vec3(0.0)), vec3(1.0 / 3.0));
    vec3 lab = vec3(0.2104542553 * lms.x + 0.7936177850 * lms.y - 0.0040720468 * lms.z,
                    1.9779984951 * lms.x - 2.4285922050 * lms.y + 0.4505937099 * lms.z,
                    0.0259040371 * lms.x + 0.7827717662 * lms.y - 0.8086757660 * lms.z);
    lab.x = floor(clamp(lab.x, 0.0, 1.0) * bands + 0.5) / bands;
    lab.z += (lab.x - 0.5) * 0.05;
    vec3 q = vec3(lab.x + 0.3963377774 * lab.y + 0.2158037573 * lab.z,
                  lab.x - 0.1055613458 * lab.y - 0.0638541728 * lab.z,
                  lab.x - 0.0894841775 * lab.y - 1.2914855480 * lab.z);
    q = q * q * q;
    vec3 o = vec3(4.0767416621 * q.x - 3.3077115913 * q.y + 0.2309699292 * q.z,
                  -1.2684380046 * q.x + 2.6097574011 * q.y - 0.3413193965 * q.z,
                  -0.0041960863 * q.x - 0.7034186147 * q.y + 1.7076147010 * q.z);
    return clamp(tx_srgb(o), 0.0, 1.0);
}
"""

_PACK = """
vec3 tx_pack24(float d) {
    float v = floor(clamp(d, 0.0, 1.0) * 16777215.0 + 0.5);
    float r = floor(v / 65536.0);
    v -= r * 65536.0;
    float g = floor(v / 256.0);
    return vec3(r, g, v - g * 256.0) / 255.0;
}
float tx_unpack24(vec3 c) { vec3 b = floor(c * 255.0 + 0.5); return (b.r * 65536.0 + b.g * 256.0 + b.b) / 16777215.0; }
"""

_SHADOW_VS = """#version 300 es
layout(location = 0) in vec3 position;
uniform mat4 model, view_projection;
void main() { gl_Position = view_projection * model * vec4(position, 1.0); }
"""

_SHADOW_FS = """#version 300 es
precision highp float;
""" + _PACK + """
out vec4 frag;
void main() { frag = vec4(tx_pack24(gl_FragCoord.z), 1.0); }
"""

_CAPTURE_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec4 color;
uniform mat4 model, view, projection;
out vec3 v_normal;
out vec3 v_world;
out vec2 v_uv;
out vec3 v_rgb;
out float v_lit;
void main() {
    vec4 world = model * vec4(position, 1.0);
    v_world = world.xyz;
    v_normal = mat3(model) * normal;
    v_uv = uv;
    v_rgb = color.rgb;
    v_lit = color.a;
    gl_Position = projection * view * world;
}
"""

_CAPTURE_FS = """#version 300 es
precision highp float;
in vec3 v_rgb;
in vec3 v_normal;
in vec3 v_world;
in vec2 v_uv;
in float v_lit;
uniform sampler2D tex;
uniform sampler2D shadow;
uniform mat4 shadow_vp;
uniform float shadow_on;
uniform vec4 tint;
uniform vec3 light_dir;
uniform vec3 light_color;
uniform vec3 ambient;
uniform int n_points;
uniform vec3 point_pos[8];
uniform vec3 point_color[8];
uniform float point_range[8];
uniform vec3 origin;
uniform vec3 forward;
uniform float near, far;
uniform float object_id;
layout(location = 0) out vec4 o_colour;
layout(location = 1) out vec4 o_geo;
layout(location = 2) out vec4 o_normal;
""" + _PACK + """
vec2 tx_pack16(float x) {
    float v = floor(clamp(x * 0.5 + 0.5, 0.0, 1.0) * 65535.0 + 0.5);
    float hi = floor(v / 256.0);
    return vec2(hi, v - hi * 256.0) / 255.0;
}
float lit_by_sun(vec3 n) {
    if (shadow_on < 0.5) return 1.0;
    vec4 s = shadow_vp * vec4(v_world + n * 0.04, 1.0);
    vec3 p = s.xyz / s.w * 0.5 + 0.5;
    if (p.x <= 0.0 || p.y <= 0.0 || p.x >= 1.0 || p.y >= 1.0 || p.z >= 1.0) return 1.0;
    vec2 px = 1.0 / vec2(textureSize(shadow, 0));
    float lit = 0.0;
    for (int i = 0; i < 4; i++) {
        vec2 o = (vec2(float(i & 1), float(i >> 1)) - 0.5) * px;
        lit += p.z - 0.0015 <= tx_unpack24(texture(shadow, p.xy + o).rgb) ? 0.25 : 0.0;
    }
    return lit;
}
void main() {
    vec4 c = texture(tex, v_uv) * tint * vec4(v_rgb, 1.0);
    if (c.a < 0.5) discard;
    vec3 n = normalize(v_normal);
    if (!gl_FrontFacing) n = -n;
    vec3 rgb = c.rgb;
    if (v_lit > 0.5) {
        vec3 sun = normalize(-light_dir);
        float ndl = max(dot(n, sun), 0.0);
        vec3 light = ambient * (0.8 + 0.2 * n.y) + light_color * ndl * (ndl > 0.0 ? lit_by_sun(n) : 0.0);
        for (int i = 0; i < 8; i++) {
            if (i >= n_points) break;
            vec3 d = point_pos[i] - v_world;
            float k = max(1.0 - length(d) / point_range[i], 0.0);
            light += point_color[i] * k * k * max(dot(n, normalize(d)), 0.0);
        }
        rgb = c.rgb * light;
    }
    o_colour = vec4(clamp(rgb, 0.0, 1.0), 1.0);
    float d = (dot(v_world - origin, forward) - near) / (far - near);
    o_geo = vec4(tx_pack24(d), object_id / 255.0);
    vec3 a = n / (abs(n.x) + abs(n.y) + abs(n.z));
    vec2 e = a.z >= 0.0 ? a.xy : (1.0 - abs(a.yx)) * vec2(a.x >= 0.0 ? 1.0 : -1.0, a.y >= 0.0 ? 1.0 : -1.0);
    o_normal = vec4(tx_pack16(e.x), tx_pack16(e.y));
}
"""

_SPLAT_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 3) in vec4 color;
uniform mat4 view_projection;
uniform float bias;
uniform float behind;   // 1: squeeze depth into a band beyond every grid splat (the eye fill)
uniform vec2 band;      // that band: its nearest depth (NDC), and the distance mapped to its back
out vec4 v_color;
out vec3 v_world;
void main() {
    v_color = color;
    v_world = position;
    vec4 p = view_projection * vec4(position, 1.0);
    uint id = uint(gl_VertexID) / 4u;
    float h = float((id * 2654435761u) >> 24u) / 255.0;   // a per-texel nudge: overlapping quads never fight
    p.z += (h * 2e-6 + bias) * p.w;
    if (behind > 0.5)     // linear in distance: keeps its own front-to-back order, loses to every other splat
        p.z = mix(band.x, 1.0 - 2e-6, clamp(p.w / band.y, 0.0, 1.0)) * p.w;
    gl_Position = p;
}
"""

_SPLAT_FS = """#version 300 es
precision highp float;
in vec4 v_color;
in vec3 v_world;
uniform float fade_lo, fade_hi;
uniform vec3 eye;
uniform vec3 fog_color;
uniform float fog_near, fog_far;
uniform float bands;
uniform vec4 tints[8];    // (object id, r, g, b): those objects' splats multiplied (a hit flash)
uniform int n_tints;
uniform int sky_check;    // 1: drop fragments where the grid probe saw sky (the eye fill never covers sky)
uniform sampler2D sky_mask;   // the grid probe's depth + id target (id 0: sky)
uniform vec3 mask_origin;
uniform float mask_n;
out vec4 frag;
""" + _POSTER + """
bool grid_saw_sky(vec3 p) {     // the grid probe's texel in the direction of p: nothing there?
    vec3 d = p - mask_origin, a = abs(d);
    int f = a.x >= a.y && a.x >= a.z ? (d.x > 0.0 ? 0 : 1)
          : a.y >= a.z ? (d.y > 0.0 ? 2 : 3) : (d.z > 0.0 ? 4 : 5);
    vec3 R[6] = vec3[6](vec3(0, 0, 1), vec3(0, 0, -1), vec3(-1, 0, 0),     // FACES: right and up of each face
                        vec3(-1, 0, 0), vec3(-1, 0, 0), vec3(1, 0, 0));
    vec3 U[6] = vec3[6](vec3(0, 1, 0), vec3(0, 1, 0), vec3(0, 0, -1),
                        vec3(0, 0, 1), vec3(0, 1, 0), vec3(0, 1, 0));
    float fd = max(a.x, max(a.y, a.z));
    vec2 uv = clamp((vec2(dot(d, R[f]), dot(d, U[f])) / fd + 1.0) * 0.5, 0.0, 0.99999);
    vec2 t = vec2((float(f) * mask_n + floor(uv.x * mask_n) + 0.5) / (6.0 * mask_n),
                  (floor(uv.y * mask_n) + 0.5) / mask_n);
    return texture(sky_mask, t).a < 0.5 / 255.0;
}
float bayer4(vec2 p) {
    ivec2 q = ivec2(mod(p, 4.0));
    int m[16] = int[16](0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5);
    return (float(m[q.y * 4 + q.x]) + 0.5) / 16.0;
}
void main() {
    float b = bayer4(gl_FragCoord.xy);
    if (b < fade_lo || b >= fade_hi) discard;
    if (sky_check == 1 && grid_saw_sky(v_world)) discard;
    vec3 c = v_color.rgb;
    float id = floor(v_color.a * 255.0 + 0.5);
    for (int i = 0; i < n_tints; i++)
        if (abs(id - tints[i].x) < 0.5) c = tx_posterize(c * tints[i].yzw, bands);
    if (fog_far > fog_near) {
        float f = clamp((distance(eye, v_world) - fog_near) / (fog_far - fog_near), 0.0, 1.0);
        c = tx_posterize(mix(c, fog_color, f), bands);
    }
    frag = vec4(c, 1.0);
}
"""

_SKY_VS = """#version 300 es
out vec2 v_ndc;
void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2)) * 2.0 - 1.0;
    v_ndc = p;
    gl_Position = vec4(p, 0.9999, 1.0);
}
"""

_SKY_FS = """#version 300 es
precision highp float;
in vec2 v_ndc;
uniform mat4 inverse_vp;
uniform vec3 zenith, horizon, sun_dir, sun_color;
uniform float bands;
out vec4 frag;
""" + _POSTER + """
void main() {
    vec4 a = inverse_vp * vec4(v_ndc, -1.0, 1.0);
    vec4 b = inverse_vp * vec4(v_ndc, 1.0, 1.0);
    vec3 d = normalize(b.xyz / b.w - a.xyz / a.w);
    float up = clamp(d.y, -0.2, 1.0);
    vec3 c = mix(horizon, zenith, pow(max(up, 0.0), 0.6));
    if (up < 0.0) c = mix(horizon, horizon * 0.6, -up * 5.0);
    float s = max(dot(d, normalize(-sun_dir)), 0.0);
    c += sun_color * (pow(s, 600.0) * 2.0 + pow(s, 12.0) * 0.25);
    frag = vec4(tx_posterize(c, bands), 1.0);
}
"""

_COMPOSITE_FS = """#version 300 es
precision highp float;
in vec2 v_ndc;
uniform sampler2D colour;
uniform sampler2D depth;
out vec4 frag;
void main() {
    vec2 uv = v_ndc * 0.5 + 0.5;
    vec4 c = texture(colour, uv);
    if (c.a < 0.5) discard;
    gl_FragDepth = texture(depth, uv).r;
    frag = vec4(c.rgb, 1.0);
}
"""


def _poster_fs(fs):
    """procgen's fragment shader with its result posterized (uniform bands)."""
    head, main = fs.split("void main()", 1)
    main = main.replace("frag = vec4(mix(rgb, fog_color, fog), 1.0);",
                        "frag = vec4(tx_posterize(mix(rgb, fog_color, fog), bands), 1.0);")
    return head.replace("precision mediump float;", "precision highp float;") + \
        "uniform float bands;\n" + _POSTER + "void main()" + main


def face_view(f, origin):
    """The view matrix of face f of a probe at origin (rows R, U, -F)."""
    F, R, U = (np.array(v, dtype=np.float32) for v in FACES[f])
    o = np.asarray(origin, dtype=np.float32)
    m = np.identity(4, dtype=np.float32)
    m[0, :3], m[1, :3], m[2, :3] = R, U, -F
    m[0, 3], m[1, 3], m[2, 3] = -R @ o, -U @ o, F @ o
    return m


# --------------------------------------------------------------------------------------------- GL pieces


class _Capture:
    """A 6n x n framebuffer with three colour targets (lit colour, depth + id, normal) and a depth buffer."""

    def __init__(self, n):
        from andopy_gui.gl import gles as g
        self.n, self.w = n, 6 * n
        self.textures = [g.glGenTextures(1) for _ in range(3)]
        self.fbo = g.glGenFramebuffers(1)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.fbo)
        for i, t in enumerate(self.textures):
            g.glBindTexture(g.GL_TEXTURE_2D, t)
            g.glTexImage2D(g.GL_TEXTURE_2D, 0, g.GL_RGBA8, self.w, n, 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE, None)
            for p in (g.GL_TEXTURE_MIN_FILTER, g.GL_TEXTURE_MAG_FILTER):
                g.glTexParameteri(g.GL_TEXTURE_2D, p, g.GL_NEAREST)
            g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0 + i, g.GL_TEXTURE_2D, t, 0)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        self.depth = g.glGenRenderbuffers(1)
        g.glBindRenderbuffer(g.GL_RENDERBUFFER, self.depth)
        g.glRenderbufferStorage(g.GL_RENDERBUFFER, g.GL_DEPTH_COMPONENT24, self.w, n)
        g.glFramebufferRenderbuffer(g.GL_FRAMEBUFFER, g.GL_DEPTH_ATTACHMENT, g.GL_RENDERBUFFER, self.depth)
        g.glDrawBuffers([g.GL_COLOR_ATTACHMENT0, g.GL_COLOR_ATTACHMENT1, g.GL_COLOR_ATTACHMENT2])
        status = g.glCheckFramebufferStatus(g.GL_FRAMEBUFFER)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)
        if status != g.GL_FRAMEBUFFER_COMPLETE:
            raise TexelError(f"probe framebuffer incomplete (status {status:#x})")

    def read(self):
        from andopy_gui.gl import gles as g
        bound = g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.fbo)
        g.glPixelStorei(g.GL_PACK_ALIGNMENT, 1)
        out = []
        for i in range(3):
            g.glReadBuffer(g.GL_COLOR_ATTACHMENT0 + i)
            out.append(g.glReadPixels(0, 0, self.w, self.n, g.GL_RGBA, g.GL_UNSIGNED_BYTE))
        g.glReadBuffer(g.GL_COLOR_ATTACHMENT0)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, bound)
        return out

    def delete(self):
        from andopy_gui.gl import gles as g
        g.glDeleteFramebuffers([self.fbo])
        g.glDeleteRenderbuffers([self.depth])
        g.glDeleteTextures(self.textures)


class _Quads:
    """A vertex buffer of splat quads (16-byte vertices: position, RGBA8 colour)."""

    def __init__(self):
        from andopy_gui.gl import gles as g
        self.vao = g.glGenVertexArrays(1)
        self.vbo = g.glGenBuffers(1)
        self.count = 0
        self.capacity = 0

    def upload(self, quads, index):
        from andopy_gui.gl import gles as g
        self.count = len(quads)
        g.glBindVertexArray(self.vao)
        g.glBindBuffer(g.GL_ARRAY_BUFFER, self.vbo)
        data = np.ascontiguousarray(quads, dtype=np.float32)
        if self.count > self.capacity:
            self.capacity = max(self.count, 1024)
            g.glBufferData(g.GL_ARRAY_BUFFER, self.capacity * 64, None, g.GL_DYNAMIC_DRAW)
        if self.count:
            g.glBufferSubData(g.GL_ARRAY_BUFFER, 0, data)
        g.glEnableVertexAttribArray(0)
        g.glVertexAttribPointer(0, 3, g.GL_FLOAT, g.GL_FALSE, 16, 0)
        g.glEnableVertexAttribArray(3)
        g.glVertexAttribPointer(3, 4, g.GL_UNSIGNED_BYTE, g.GL_TRUE, 16, 12)
        g.glBindBuffer(g.GL_ELEMENT_ARRAY_BUFFER, index)
        g.glBindVertexArray(0)

    def draw(self):
        from andopy_gui.gl import gles as g
        if self.count:
            g.glBindVertexArray(self.vao)
            g.glDrawElements(g.GL_TRIANGLES, self.count * 6, g.GL_UNSIGNED_INT, 0)
            g.glBindVertexArray(0)

    def delete(self):
        from andopy_gui.gl import gles as g
        g.glDeleteBuffers([self.vbo])
        g.glDeleteVertexArrays([self.vao])


class _Pixelated:
    """Actors drawn at 1/scale of the screen, then put on it with their depth (blocky, like the splats)."""

    def __init__(self, splatter, camera, frame, scale, lights=None):
        self.s, self.camera, self.frame, self.scale = splatter, camera, frame, max(1, int(scale))
        self.lights = lights

    def __enter__(self):
        from andopy_gui import scene
        from andopy_gui.gl import gles as g
        s = self.s
        w, h = max(1, self.frame.width // self.scale), max(1, self.frame.height // self.scale)
        s._low_target(w, h)
        self._saved = (g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING), scene._viewport())
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, s._low[0])
        g.glViewport(0, 0, w, h)
        g.glClearColor(0, 0, 0, 0)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        r = s.actor_renderer()
        r.begin(self.camera, self.frame, self.lights)
        return r

    def __exit__(self, *exc):
        from andopy_gui.gl import gles as g
        s = self.s
        fbo, vp = self._saved
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, fbo)
        g.glViewport(*vp)
        sh = s._composite.use()
        g.glActiveTexture(g.GL_TEXTURE0)
        g.glBindTexture(g.GL_TEXTURE_2D, s._low[1])
        g.glActiveTexture(g.GL_TEXTURE1)
        g.glBindTexture(g.GL_TEXTURE_2D, s._low[2])
        sh.set("colour", 0)
        sh.set("depth", 1)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthFunc(g.GL_LESS)
        g.glDisable(g.GL_CULL_FACE)
        g.glBindVertexArray(s._empty)
        g.glDrawArrays(g.GL_TRIANGLES, 0, 3)
        g.glBindVertexArray(0)
        g.glActiveTexture(g.GL_TEXTURE0)
        return False


# --------------------------------------------------------------------------------------------- the renderer


class Splatter:
    """Draws a Scene as texel splats. Call render(camera, frame) once a frame (it clears and draws the sky
    and the splats), then draw actors with actor_renderer() or pixelated().

    size: probe texels per face side (the pixel size: bigger is finer and slower); grid: the cell (metres)
    the probe origin snaps to; eye: also capture a small probe at the camera every frame to fill what the
    grid probe can't see (eye_size texels, faces in view only); bands: OKLab lightness steps; outlines;
    blend: crossfade seconds between an old and a new grid probe; faces_per_frame: probe faces captured
    per frame while a new grid probe builds (6: all at once)."""

    def __init__(self, scene, size=128, eye_size=48, grid=1.0, near=0.05, far=80.0, bands=32, outlines=True,
                 eye=True, blend=0.5, expansion=0.5, faces_per_frame=2, shadow_size=1024):
        self.lib = _load()
        self.scene = scene
        self.size, self.eye_size, self.grid = int(size), int(eye_size), float(grid)
        self.near, self.far, self.bands, self.outlines = near, far, bands, outlines
        self.eye, self.blend, self.expansion = eye, blend, expansion
        self.faces_per_frame, self.shadow_size = max(1, int(faces_per_frame)), int(shadow_size)
        self._gl = False
        self.stats = {"grid": 0, "previous": 0, "eye": 0, "captures": 0, "faces": 0}
        self._tints = {}
        self.current = None      # (origin, version) of the grid probe shown
        self.pending = None      # (origin, version, faces done) of the grid probe being captured
        self.fade = 1.0
        self._actors = None
        self._low = None
        self._shadow_version = None

    # ----------------------------------------------------------------- GL setup
    def _setup(self):
        from andopy_gui import scene
        from andopy_gui.gl import gles as g
        self._capture_shader = scene.Shader(_CAPTURE_VS, _CAPTURE_FS)
        self._shadow_shader = scene.Shader(_SHADOW_VS, _SHADOW_FS)
        self._splat_shader = scene.Shader(_SPLAT_VS, _SPLAT_FS)
        self._sky = scene.Shader(_SKY_VS, _SKY_FS)
        self._composite = scene.Shader(_SKY_VS, _COMPOSITE_FS)
        self._empty = g.glGenVertexArrays(1)
        self._white = scene.Texture(np.full((2, 2, 4), 255, np.uint8), smooth=False, mipmaps=False)
        self._mask = g.glGenTextures(1)      # the current grid probe's depth + id, for the eye fill's sky check
        self._mask_origin = None
        # a probe is 6 faces side by side: keep it within what this GPU can render to (a phone may stop at 2048)
        limit = min(int(g.glGetIntegerv(g.GL_MAX_TEXTURE_SIZE) or 2048),
                    int(g.glGetIntegerv(g.GL_MAX_RENDERBUFFER_SIZE) or 2048))
        if 6 * self.size > limit:
            self.size = limit // 6
        self._grid_cap = _Capture(self.size)
        self._eye_cap = _Capture(self.eye_size) if self.eye else None
        self._shadow = scene.RenderTarget(self.shadow_size, self.shadow_size)
        g.glBindTexture(g.GL_TEXTURE_2D, self._shadow.texture.id)
        for p in (g.GL_TEXTURE_MIN_FILTER, g.GL_TEXTURE_MAG_FILTER):
            g.glTexParameteri(g.GL_TEXTURE_2D, p, g.GL_NEAREST)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        self._index = g.glGenBuffers(1)
        self._index_quads = 0
        self._grid_q, self._prev_q, self._eye_q = _Quads(), _Quads(), _Quads()
        self._gl = True

    def _ensure_index(self, quads):
        from andopy_gui.gl import gles as g
        if quads <= self._index_quads:
            return
        n = max(quads, 6 * self.size * self.size)
        base = (np.arange(n, dtype=np.uint32) * 4)[:, None]
        idx = (base + np.array([0, 1, 2, 0, 2, 3], dtype=np.uint32)).ravel()
        g.glBindVertexArray(self._empty)
        g.glBindBuffer(g.GL_ELEMENT_ARRAY_BUFFER, self._index)
        g.glBufferData(g.GL_ELEMENT_ARRAY_BUFFER, idx, g.GL_STATIC_DRAW)
        g.glBindVertexArray(0)
        self._index_quads = n

    def _low_target(self, w, h):
        from andopy_gui.gl import gles as g
        if self._low is not None and self._low[3:] == (w, h):
            return
        if self._low is not None:
            g.glDeleteFramebuffers([self._low[0]])
            g.glDeleteTextures([self._low[1], self._low[2]])
        fbo, colour, depth = g.glGenFramebuffers(1), g.glGenTextures(1), g.glGenTextures(1)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, fbo)
        for tex, internal, fmt, typ, att in ((colour, g.GL_RGBA8, g.GL_RGBA, g.GL_UNSIGNED_BYTE,
                                               g.GL_COLOR_ATTACHMENT0),
                                              (depth, g.GL_DEPTH_COMPONENT24, g.GL_DEPTH_COMPONENT,
                                               g.GL_UNSIGNED_INT, g.GL_DEPTH_ATTACHMENT)):
            g.glBindTexture(g.GL_TEXTURE_2D, tex)
            g.glTexImage2D(g.GL_TEXTURE_2D, 0, internal, w, h, 0, fmt, typ, None)
            for p in (g.GL_TEXTURE_MIN_FILTER, g.GL_TEXTURE_MAG_FILTER):
                g.glTexParameteri(g.GL_TEXTURE_2D, p, g.GL_NEAREST)
            for p in (g.GL_TEXTURE_WRAP_S, g.GL_TEXTURE_WRAP_T):
                g.glTexParameteri(g.GL_TEXTURE_2D, p, g.GL_CLAMP_TO_EDGE)
            g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, att, g.GL_TEXTURE_2D, tex, 0)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        status = g.glCheckFramebufferStatus(g.GL_FRAMEBUFFER)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)
        if status != g.GL_FRAMEBUFFER_COMPLETE:
            raise TexelError(f"actor framebuffer incomplete (status {status:#x})")
        self._low = (fbo, colour, depth, w, h)

    # ----------------------------------------------------------------- capture
    def _shadow_vp(self):
        from andopy_gui import scene
        lo, hi = self.scene.bounds()
        centre = (lo + hi) / 2
        radius = float(np.linalg.norm(hi - lo)) / 2 + 1.0
        d = scene.normalize(self.scene.lights.sun_dir)
        up = (0, 0, 1) if abs(d[1]) > 0.95 else (0, 1, 0)
        view = scene.look_at(centre - d * radius * 2, centre, up)
        proj = scene.ortho(-radius, radius, -radius, radius, 0.1, radius * 4)
        return proj @ view

    def _render_shadow(self):
        from andopy_gui.gl import gles as g
        self._svp = self._shadow_vp()
        s = self._shadow_shader.use()
        s.set("view_projection", self._svp)
        with self._shadow:
            g.glClearColor(1, 1, 1, 1)
            g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
            g.glEnable(g.GL_DEPTH_TEST)
            g.glDisable(g.GL_CULL_FACE)
            for mesh, _tex, m, _tint, _id in self.scene.items:
                s.set("model", m)
                mesh.draw()
        self._shadow_version = self.scene.version

    def _capture(self, cap, origin, faces, clear_all=False):
        """Draws the scene into faces (a list) of a capture framebuffer, from origin."""
        from andopy_gui import scene
        from andopy_gui.gl import gles as g
        n, L = cap.n, self.scene.lights
        s = self._capture_shader.use()
        s.set("projection", scene.perspective(90.0, 1.0, self.near, self.far))
        s.set("light_dir", L.sun_dir)
        s.set("light_color", L.sun)
        s.set("ambient", L.ambient)
        pts = L.points[:8]
        s.set("n_points", len(pts))
        if pts:
            for name, k in (("point_pos", 0), ("point_color", 1)):
                g.glUniform3fv(s.uniforms[name][0], len(pts), np.array([p[k] for p in pts], np.float32).ravel())
            g.glUniform1fv(s.uniforms["point_range"][0], len(pts), np.array([p[2] for p in pts], np.float32))
        s.set("origin", tuple(float(v) for v in origin))
        s.set("near", self.near)
        s.set("far", self.far)
        s.set("shadow_vp", self._svp)
        s.set("shadow_on", 1.0)
        s.set("tex", 0)
        s.set("shadow", 1)
        g.glActiveTexture(g.GL_TEXTURE1)
        g.glBindTexture(g.GL_TEXTURE_2D, self._shadow.texture.id)
        g.glActiveTexture(g.GL_TEXTURE0)
        saved = (g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING), scene._viewport())
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, cap.fbo)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthFunc(g.GL_LESS)
        g.glDisable(g.GL_CULL_FACE)
        g.glDisable(g.GL_BLEND)
        g.glEnable(g.GL_SCISSOR_TEST)
        zero = (ctypes.c_float * 4)(0, 0, 0, 0)
        one = (ctypes.c_float * 1)(1.0)
        if clear_all:
            g.glScissor(0, 0, cap.w, n)
            for i in range(3):
                g.glClearBufferfv(g.GL_COLOR, i, zero)
        for f in faces:
            g.glViewport(f * n, 0, n, n)
            g.glScissor(f * n, 0, n, n)
            for i in range(3):
                g.glClearBufferfv(g.GL_COLOR, i, zero)
            g.glClearBufferfv(g.GL_DEPTH, 0, one)
            s.set("view", face_view(f, origin))
            s.set("forward", FACES[f][0])
            bound = None
            for mesh, tex, m, tint, oid in self.scene.items:
                tex = tex or self._white
                if tex is not bound:
                    tex.bind(0)
                    bound = tex
                s.set("model", m)
                s.set("tint", tint)
                s.set("object_id", float(oid))
                mesh.draw()
            self.stats["faces"] += 1
        g.glDisable(g.GL_SCISSOR_TEST)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, saved[0])
        g.glViewport(*saved[1])

    def _splat(self, cap, origin, faces=0x3F, clip=None, outlines=None, mask=False):
        colour, geo, normal = cap.read()
        self.stats["captures"] += 1
        if mask:
            self._upload_mask(cap, geo, origin)
        return splat(cap.n, colour, geo, normal, origin, self.near, self.far, self.bands,
                     self.outlines if outlines is None else outlines, self.expansion, faces, clip)

    def snap(self, position):
        """The grid probe origin for a camera position (the middle of its grid cell)."""
        p = np.asarray(position, dtype=np.float64)
        return tuple(float(v) for v in (np.floor(p / self.grid) + 0.5) * self.grid)

    def invalidate(self):
        """Captures the grid probe again from scratch (e.g. after a teleport)."""
        self.current = self.pending = None

    def _update_grid(self, camera, dt):
        origin, version = self.snap(camera.position), self.scene.version
        want = (origin, version)
        if self.current is None:
            self.pending = None
            self._capture(self._grid_cap, origin, range(6), clear_all=True)
            self._finish(origin, version, fade=False)
            return
        if self.current != want and self.pending is None:    # one at a time: a new one never starves
            self.pending = (origin, version, 0)
        if self.pending is not None:
            o, v, done = self.pending
            k = min(6, done + self.faces_per_frame)
            self._capture(self._grid_cap, o, range(done, k), clear_all=done == 0)
            if k < 6:
                self.pending = (o, v, k)
            else:
                self.pending = None
                self._finish(o, v, fade=True)
        if self.fade < 1.0:
            speed = float(np.linalg.norm(getattr(self, "_velocity", np.zeros(3))))
            self.fade = min(1.0, self.fade + max(1.0 / max(self.blend, 1e-3), speed / self.grid) * dt)

    def _upload_mask(self, cap, geo, origin):
        from andopy_gui.gl import gles as g
        g.glBindTexture(g.GL_TEXTURE_2D, self._mask)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        g.glTexImage2D(g.GL_TEXTURE_2D, 0, g.GL_RGBA8, cap.w, cap.n, 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE,
                       np.frombuffer(bytes(geo), np.uint8))       # glReadPixels rows: bottom first, as GL's
        for p in (g.GL_TEXTURE_MIN_FILTER, g.GL_TEXTURE_MAG_FILTER):
            g.glTexParameteri(g.GL_TEXTURE_2D, p, g.GL_NEAREST)
        for p in (g.GL_TEXTURE_WRAP_S, g.GL_TEXTURE_WRAP_T):
            g.glTexParameteri(g.GL_TEXTURE_2D, p, g.GL_CLAMP_TO_EDGE)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        self._mask_origin = tuple(float(v) for v in origin)

    def _finish(self, origin, version, fade):
        quads = self._splat(self._grid_cap, origin, mask=True)
        self._ensure_index(len(quads))
        self._grid_q, self._prev_q = self._prev_q, self._grid_q
        self._grid_q.upload(quads, self._index)
        self.stats["grid"], self.stats["previous"] = len(quads), self._prev_q.count if fade else 0
        if not fade:
            self._prev_q.count = 0
        self.current = (origin, version)
        self.fade = 0.0 if fade and self.blend > 0 else 1.0

    def _update_eye(self, camera, vp):
        fwd = np.asarray(camera.target, np.float32) - np.asarray(camera.position, np.float32)
        fwd /= max(float(np.linalg.norm(fwd)), 1e-9)
        behind = int(np.argmax([float(np.dot(F, -fwd)) for F, _, _ in FACES]))
        faces = [f for f in range(6) if f != behind]
        origin = tuple(float(v) for v in camera.position)
        self._capture(self._eye_cap, origin, faces, clear_all=True)
        mask = sum(1 << f for f in faces)
        quads = self._splat(self._eye_cap, origin, mask, clip=vp, outlines=False)
        self._ensure_index(len(quads))
        self._eye_q.upload(quads, self._index)
        self.stats["eye"] = len(quads)

    # ----------------------------------------------------------------- drawing
    def render(self, camera, frame, clear=True, sky=True):
        """Captures what needs capturing, then draws the sky (unless sky is False: the game drew its own
        first, with clear False) and the splats for camera."""
        from andopy_gui.gl import gles as g
        if not self._gl:
            self._setup()
        self.scene._check_lights()
        pos = np.asarray(camera.position, np.float32)
        last = getattr(self, "_last_pos", None)
        dt = max(float(getattr(frame, "dt", 1 / 60) or 1 / 60), 1e-4)
        self._velocity = (pos - last) / dt if last is not None else np.zeros(3, np.float32)
        self._last_pos = pos.copy()
        if self._shadow_version != self.scene.version or not hasattr(self, "_svp"):
            self._render_shadow()
        view = np.asarray(camera.view_matrix(), np.float32)
        proj = np.asarray(camera.projection_matrix(frame.aspect), np.float32)
        vp = proj @ view
        self._update_grid(camera, dt)
        if self.eye:
            self._update_eye(camera, vp)
        if clear:
            g.glClearColor(0, 0, 0, 1)
            g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        L = self.scene.lights
        # sky
        g.glDisable(g.GL_CULL_FACE)
        g.glDisable(g.GL_BLEND)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthFunc(g.GL_LEQUAL)
        g.glDepthMask(False)
        if sky:
            sk = self._sky.use()
            sk.set("inverse_vp", np.linalg.inv(vp).astype(np.float32))
            sk.set("zenith", self.scene.sky[0])
            sk.set("horizon", self.scene.sky[1])
            sk.set("sun_dir", L.sun_dir)
            sk.set("sun_color", L.sun)
            sk.set("bands", float(self.bands))
            g.glBindVertexArray(self._empty)
            g.glDrawArrays(g.GL_TRIANGLES, 0, 3)
            g.glBindVertexArray(0)
        g.glDepthMask(True)
        g.glDepthFunc(g.GL_LESS)
        # splats
        s = self._splat_shader.use()
        s.set("view_projection", vp)
        s.set("eye", tuple(float(v) for v in pos))
        s.set("fog_color", L.fog)
        s.set("fog_near", L.fog_near)
        s.set("fog_far", L.fog_far if L.fog_far > 0 else 0.0)
        s.set("bands", float(self.bands))
        tints = list(self._tints.items())[:8]
        self._tints = {}
        s.set("n_tints", len(tints))
        if tints:
            g.glUniform4fv(s.uniforms["tints"][0], len(tints),
                           np.array([(oid, *rgb[:3]) for oid, rgb in tints], np.float32).ravel())
        if self._mask_origin is not None:
            g.glActiveTexture(g.GL_TEXTURE0)
            g.glBindTexture(g.GL_TEXTURE_2D, self._mask)
            s.set("sky_mask", 0)
            s.set("mask_origin", self._mask_origin)
            s.set("mask_n", float(self._grid_cap.n))
        reach = 2.0 * self.far          # past any grid splat; the band runs from there to the far plane
        c = proj @ np.array([0.0, 0.0, -reach, 1.0], np.float32)
        s.set("band", (min(float(c[2] / c[3]), 1.0 - 4e-5), reach))
        # the eye fill goes last and behind everything else: it shows only where no grid splat landed (the
        # gaps), so its big near texels never spill over the grid splats' edges
        for quads, lo, hi, bias in ((self._grid_q, 0.0, self.fade + 1e-6 if self.fade < 1 else 2.0, 0.0),
                                    (self._prev_q, self.fade, 2.0, 0.0),
                                    (self._eye_q, 0.0, 2.0, 0.0)):
            if quads is self._prev_q and self.fade >= 1.0:
                continue
            if quads is self._eye_q and not self.eye:
                continue
            s.set("fade_lo", lo)
            s.set("fade_hi", hi)
            s.set("bias", bias)
            s.set("behind", 1.0 if quads is self._eye_q else 0.0)
            s.set("sky_check", 1 if quads is self._eye_q and self._mask_origin is not None else 0)
            quads.draw()
        self.camera, self.frame = camera, frame
        return self

    def tint(self, handle, rgb):
        """Multiplies the splats of what Scene.add returned handle for by rgb in the next render() only,
        without capturing again: call it each frame of a hit flash. Up to 8 objects at once (things added
        same_as one another share their splats' id, and so their tint)."""
        self._tints[self.scene.object_id(handle)] = tuple(float(v) for v in rgb)

    def actor_renderer(self):
        """A procgen Renderer whose colours are posterized like the splats (for actors: begin, draw, end)."""
        if self._actors is None:
            from andopy_gui import procgen, scene
            r = procgen.Renderer()
            r.shader = scene.Shader(procgen._VS, _poster_fs(procgen._FS))
            bands, resume = self.bands, r.resume

            def posterized_resume():
                out = resume()
                r.shader.set("bands", float(bands))
                return out
            r.resume = posterized_resume
            self._actors = r
        self._actors.lights = self.scene.lights
        return self._actors

    def pixelated(self, camera, frame, scale=3, lights=None):
        """`with splatter.pixelated(camera, frame, 3) as r: r.draw(...)`: actors at 1/scale resolution
        (lit by lights, a procgen.Lights, or else the probes' lights)."""
        if not self._gl:
            self._setup()
        return _Pixelated(self, camera, frame, scale, lights)

    def delete(self):
        if not self._gl:
            return
        from andopy_gui.gl import gles as g
        for c in (self._grid_cap, self._eye_cap):
            if c is not None:
                c.delete()
        for q in (self._grid_q, self._prev_q, self._eye_q):
            q.delete()
        g.glDeleteBuffers([self._index])
        self._shadow.delete()
        if self._low is not None:
            g.glDeleteFramebuffers([self._low[0]])
            g.glDeleteTextures([self._low[1], self._low[2]])
            self._low = None
        for sh in (self._capture_shader, self._shadow_shader, self._splat_shader, self._sky, self._composite):
            sh.delete()
        g.glDeleteVertexArrays([self._empty])
        self._white.delete()
        g.glDeleteTextures([self._mask])
        self._actors = None
        self._gl = False


class _Blocky:
    def __init__(self, look):
        camera, frame, L = look._last
        self.look, self.inner = look, look.splatter.pixelated(camera, frame, look.blocky, L)

    def __enter__(self):
        return self.inner.__enter__()

    def __exit__(self, *exc):
        self.inner.__exit__(*exc)
        camera, frame, L = self.look._last
        self.look.splatter.actor_renderer().begin(camera, frame, L)     # frame()'s renderer again
        return False


class Look:
    """Texel splatting for a game that already draws with procgen, in a few lines. Add the world's still
    things once, then each frame:

        r = look.frame(cam, f, L, steady=torches, lamp=((0.75, 0.6, 0.45), 7.0))
        ...draw what moves with r (foes, doors, effects, the hands)...
        r.end()

    L is the game's procgen.Lights (sun, ambient, fog and every point light, for the actors). The probes
    take L's sun, ambient and fog, the steady point lights nearest the probe (steady: (pos, colour, range)
    lights that stay put, such as torches) and a lamp the player carries (colour, range), held at the probe
    origin so walking about doesn't recapture every frame. Moving lights (bolts, flashes) light only actors.
    decals(d) keeps a procgen.Decals in the probes (marks then sit on the splatted floor, not over it).
    size, outlines, eye, far: the Splatter's; blocky 2-4: pixelated() draws actors at that fraction."""

    def __init__(self, size=128, outlines=True, eye=True, far=60.0, blocky=0, sky=None, eye_size=40):
        self.scene = Scene(sky=sky or ((0.02, 0.02, 0.03), (0.02, 0.02, 0.03)))
        self.splatter = Splatter(self.scene, size=size, eye_size=eye_size, far=far, outlines=outlines, eye=eye)
        self.blocky = int(blocky or 0)
        self.first = None
        self._decals = {}      # id(decals): (key, handle)

    def add(self, thing, matrix=None, tint=(1, 1, 1, 1), texture=None, solid=True, same_as=None):
        """Adds a still thing (procgen Static or scene Mesh); returns its handle (remove(), tint()).
        same_as: another handle, whose object id it shares (no outline between them)."""
        handle = self.scene.add(thing, matrix, tint, texture, solid, same_as)
        if self.first is None:
            self.first = handle
        return handle

    def remove(self, handle):
        self.scene.remove(handle)

    def tint(self, handle, rgb):
        """Tints a still thing's splats for this frame (a hit flash)."""
        self.splatter.tint(handle, rgb)

    def decals(self, d):
        """Puts procgen.Decals d's marks into the probes as cut-out quads (again whenever they change)."""
        from andopy_gui import procgen, scene
        key = (len(d.items), id(d.items[-1]) if d.items else None)
        old = self._decals.get(id(d))
        if old is not None and old[0] == key:
            return
        if old is not None:
            self.scene.remove(old[1])
        handle = None
        if d.items:
            if d.sheet is None:
                d.sheet = procgen.SpriteSheet(d._frames, blend="alpha")
                d.glow = procgen.SpriteSheet(d._frames, blend="additive")
            corners = np.array([it[1] for it in d.items], np.float32)           # (n, 4, 3)
            rc = d.sheet.rects[[it[0] for it in d.items]]
            uv4 = np.stack([rc[:, [0, 1]], rc[:, [2, 1]], rc[:, [2, 3]], rc[:, [0, 3]]], 1)
            order = [0, 1, 2, 0, 2, 3]
            pos = corners[:, order].reshape(-1, 3)
            uv = uv4[:, order].reshape(-1, 2)
            nrm = np.cross(corners[:, 1] - corners[:, 0], corners[:, 3] - corners[:, 0])
            nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
            col = np.array([it[2] for it in d.items], np.float32).reshape(-1, 4)
            mesh = scene.Mesh(pos, np.repeat(nrm, 6, axis=0), uv, np.repeat(col, 6, axis=0))
            handle = self.scene.add(mesh, texture=d.sheet.texture, solid=False, same_as=self.first)
        self._decals[id(d)] = (key, handle)

    def frame(self, camera, frame, lights, steady=(), lamp=None, backdrop=None):
        """Draws the sky and the splats (clearing the screen) and returns the actor renderer, begun with
        lights: draw what moves with it, then end() it. backdrop(r), when given, draws the game's own sky
        (a procgen.Sky, say) with the actor renderer r, in place of the probes' sky colours."""
        S, L = self.scene.lights, lights
        S.sun_dir, S.sun, S.ambient = tuple(L.sun_dir), tuple(L.sun), tuple(L.ambient)
        S.fog, S.fog_near, S.fog_far = tuple(L.fog), L.fog_near, L.fog_far
        origin = np.array(self.splatter.snap(camera.position), np.float32)
        points = [(origin + np.array([0, 0.3, 0], np.float32), tuple(lamp[0]), float(lamp[1]))] if lamp else []
        near = sorted(steady, key=lambda p: float(np.sum((np.asarray(p[0]) - origin) ** 2)))
        S.points = points + list(near[:8 - len(points)])
        r = self.splatter.actor_renderer()
        if backdrop is not None:
            from andopy_gui.gl import gles as g
            g.glClearColor(*S.fog, 1.0)
            g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
            r.begin(camera, frame, L)
            backdrop(r)
            r.end()
        self.splatter.render(camera, frame, clear=backdrop is None, sky=backdrop is None)
        self._last = (camera, frame, L)
        r.begin(camera, frame, L)
        return r

    def pixelated(self):
        """After frame(): a context giving a renderer that draws actors blocky (`with look.pixelated() as
        br:`), after which frame()'s renderer carries on; None when blocky is off."""
        return _Blocky(self) if self.blocky >= 2 else None

    @property
    def stats(self):
        return self.splatter.stats

    def delete(self):
        self.splatter.delete()
