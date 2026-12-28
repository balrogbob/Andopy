"""3D scenes on OpenGL ES for Andopy: meshes, shaders, textures, cameras and render targets.

    import numpy as np
    from andopy_gui import gl, scene

    view = gl.window("Cube")
    cam = scene.OrbitCamera(distance=4)
    cam.attach(view)                       # drag to orbit, pinch to zoom
    cube = None

    def draw(f):
        global cube
        if cube is None:
            cube = scene.Mesh.cube()
        scene.clear((0.1, 0.1, 0.15, 1))
        scene.draw(cube, cam, f, model=scene.rotate_y(f.time * 30), color=(0.9, 0.5, 0.2))

    gl.run(view, draw)

Matrices are numpy float32 4x4 arrays in the usual row-major math layout (column vectors:
p' = M @ p); Shader.set uploads them transposed, as GL expects. Angles are in degrees.
GL objects (Mesh, Shader, Texture, RenderTarget) must be made while GL is running: inside a draw
function, or after the first view.begin().
"""

import ctypes
import math
import os

import numpy as np

from andopy_gui import gl
from andopy_gui.gl import gles as g

__all__ = [
    "perspective", "middle", "sights", "Sights", "ortho", "look_at", "translate", "scale", "rotate",
    "rotate_x", "rotate_y", "rotate_z",
    "identity", "normalize", "normal_matrix", "Shader", "Mesh", "Texture", "RenderTarget", "Camera",
    "OrbitCamera", "default_shader", "draw", "clear", "load_obj",
]

# --------------------------------------------------------------------------- math


def _f32(m):
    return np.asarray(m, dtype=np.float32)


def identity():
    return np.identity(4, dtype=np.float32)


def normalize(v):
    v = np.asarray(v, dtype=np.float32)
    n = float(np.linalg.norm(v))
    return v / n if n else v


def perspective(fovy, aspect, near=0.1, far=100.0):
    """A perspective projection: fovy is the vertical field of view in degrees."""
    f = 1.0 / math.tan(math.radians(fovy) / 2)
    m = np.zeros((4, 4), dtype=np.float32)
    m[0, 0] = f / aspect
    m[1, 1] = f
    m[2, 2] = (far + near) / (near - far)
    m[2, 3] = 2 * far * near / (near - far)
    m[3, 2] = -1
    return m


def middle(w, h):
    """Where on a screen of w by h what's straight ahead is: its middle, but for a headset's (for a crosshair)."""
    return (w / 2, h / 2) if through is None else through.middle(w, h)


class Sights:
    """Where what's in the world is on the screen, for marks over it: boxes, names, reticles. In a headset those have
    all the player sees, not only the part the HUD's on, so ask this rather than whether a pixel's within the frame.

        S = scene.sights(frame, camera.fov)
        x, y, ok = S.spot(camera.view_matrix()[:3] @ (*point, 1))       # its pixel, and whether it's ahead
        if S.seen(x, y, ok, margin): ...                                # it's in view: draw the mark there
        else: x, y, dx, dy = S.pin(x, y, margin)                        # where to point to it from, and which way

    middle: straight ahead; per: pixels to one metre's width a metre away; rect: what's seen; pins: the edge."""

    def __init__(self, middle, per, rect, pins, turn=None):
        self.middle, self.per, self.rect, self.pins, self.turn = middle, per, rect, pins, turn

    def spot(self, v):
        """v: from the eye, as the camera has it (x right, y up, z back)."""
        x, y, z = map(float, v if self.turn is None else self.turn @ np.asarray(v, float))
        far = max(1e-6, abs(z))
        return self.middle[0] + x / far * self.per, self.middle[1] - y / far * self.per, z < 0

    def seen(self, x, y, ok=True, margin=0.0):
        a, b, c, d = self.rect
        return ok and a + margin <= x <= c - margin and b + margin <= y <= d - margin

    def pin(self, x, y, margin=0.0):
        a, b, c, d = self.pins
        cx, cy = (a + c) / 2, (b + d) / 2
        dx, dy = x - cx, y - cy
        n = math.hypot(dx, dy)
        if n < 1e-6:
            dx, dy, n = 0.0, 1.0, 1.0
        t = min(((c - a) / 2 - margin) / max(abs(dx), 1e-6), ((d - b) / 2 - margin) / max(abs(dy), 1e-6))
        return cx + dx * t, cy + dy * t, dx / n, dy / n


def sights(frame, fov):
    """The Sights of a frame, seen with so wide a lens (a Camera's fov; a headset has its own)."""
    if through is not None:
        return through.sights()
    w, h = frame.width, frame.height
    return Sights((w / 2, h / 2), h / 2 / math.tan(math.radians(fov / 2)), (0, 0, w, h), (0, 0, w, h))


def ortho(left, right, bottom, top, near=-1.0, far=1.0):
    m = identity()
    m[0, 0] = 2 / (right - left)
    m[1, 1] = 2 / (top - bottom)
    m[2, 2] = -2 / (far - near)
    m[0, 3] = -(right + left) / (right - left)
    m[1, 3] = -(top + bottom) / (top - bottom)
    m[2, 3] = -(far + near) / (far - near)
    return m


def look_at(eye, target, up=(0, 1, 0)):
    """A view matrix for a camera at eye looking at target."""
    eye = np.asarray(eye, dtype=np.float32)
    f = normalize(np.asarray(target, dtype=np.float32) - eye)
    s = normalize(np.cross(f, up))
    u = np.cross(s, f)
    m = identity()
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[0, 3], m[1, 3], m[2, 3] = -s @ eye, -u @ eye, f @ eye
    return m


def translate(x, y=None, z=None):
    """translate(x, y, z) or translate((x, y, z))."""
    if y is None:
        x, y, z = x
    m = identity()
    m[:3, 3] = (x, y, z)
    return m


def scale(x, y=None, z=None):
    """scale(s), scale(x, y, z) or scale((x, y, z))."""
    if y is None:
        x, y, z = (x, x, x) if np.isscalar(x) else x
    return np.diag([x, y, z, 1]).astype(np.float32)


def rotate(angle, axis):
    """Rotation by angle degrees around axis (right-handed)."""
    x, y, z = normalize(axis)
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    t = 1 - c
    m = identity()
    m[:3, :3] = [[t * x * x + c, t * x * y - s * z, t * x * z + s * y],
                 [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
                 [t * x * z - s * y, t * y * z + s * x, t * z * z + c]]
    return m


def rotate_x(angle):
    return rotate(angle, (1, 0, 0))


def rotate_y(angle):
    return rotate(angle, (0, 1, 0))


def rotate_z(angle):
    return rotate(angle, (0, 0, 1))


def normal_matrix(model):
    """The 3x3 matrix that transforms normals for a model matrix."""
    return np.linalg.inv(_f32(model)[:3, :3]).T.astype(np.float32)


# --------------------------------------------------------------------------- shaders

_SETTERS = {
    g.GL_FLOAT: lambda loc, v: g.glUniform1f(loc, float(v)),
    g.GL_FLOAT_VEC2: lambda loc, v: g.glUniform2fv(loc, 1, _f32(v)),
    g.GL_FLOAT_VEC3: lambda loc, v: g.glUniform3fv(loc, 1, _f32(v)),
    g.GL_FLOAT_VEC4: lambda loc, v: g.glUniform4fv(loc, 1, _f32(v)),
    g.GL_INT: lambda loc, v: g.glUniform1i(loc, int(v)),
    g.GL_BOOL: lambda loc, v: g.glUniform1i(loc, int(bool(v))),
    g.GL_SAMPLER_2D: lambda loc, v: g.glUniform1i(loc, int(v)),
    g.GL_UNSIGNED_INT_SAMPLER_2D: lambda loc, v: g.glUniform1i(loc, int(v)),
    g.GL_SAMPLER_3D: lambda loc, v: g.glUniform1i(loc, int(v)),
    g.GL_SAMPLER_CUBE: lambda loc, v: g.glUniform1i(loc, int(v)),
    g.GL_SAMPLER_2D_ARRAY: lambda loc, v: g.glUniform1i(loc, int(v)),
    g.GL_INT_VEC2: lambda loc, v: g.glUniform2iv(loc, 1, np.asarray(v, dtype=np.int32)),
    g.GL_INT_VEC3: lambda loc, v: g.glUniform3iv(loc, 1, np.asarray(v, dtype=np.int32)),
    g.GL_INT_VEC4: lambda loc, v: g.glUniform4iv(loc, 1, np.asarray(v, dtype=np.int32)),
    g.GL_FLOAT_MAT3: lambda loc, v: g.glUniformMatrix3fv(loc, 1, g.GL_TRUE, _f32(v)),
    g.GL_FLOAT_MAT4: lambda loc, v: g.glUniformMatrix4fv(loc, 1, g.GL_TRUE, _f32(v)),
    g.GL_FLOAT_MAT2: lambda loc, v: g.glUniformMatrix2fv(loc, 1, g.GL_TRUE, _f32(v)),
}


class Shader:
    """A compiled program. set(name, value) works out the uniform's type (matrices are numpy row-major); an array
    of uniforms is set an element at a time, set("lamps[2]", value).

    Attribute locations used by Mesh: 0 position, 1 normal, 2 uv, 3 color."""

    ATTRIBUTES = {"position": 0, "normal": 1, "uv": 2, "color": 3}

    def __init__(self, vertex_source, fragment_source):
        self.program = gl.program(vertex_source, fragment_source, attributes=self.ATTRIBUTES)
        self.uniforms = {}
        count = g.glGetProgramiv(self.program, g.GL_ACTIVE_UNIFORMS)
        name = ctypes.create_string_buffer(256)
        length, size, utype = ctypes.c_int(), ctypes.c_int(), ctypes.c_uint()
        for i in range(count):
            g.glGetActiveUniform(self.program, i, 256, ctypes.byref(length), ctypes.byref(size),
                                 ctypes.byref(utype), name)
            n = name.value.decode()
            if n.endswith("[0]"):
                n = n[:-3]
            self.uniforms[n] = (g.glGetUniformLocation(self.program, n), utype.value)
            for k in range(size.value if size.value > 1 else 0):    # an array's elements: "lamps[2]"
                self.uniforms[f"{n}[{k}]"] = (g.glGetUniformLocation(self.program, f"{n}[{k}]"), utype.value)

    def use(self):
        g.glUseProgram(self.program)
        return self

    def has(self, name):
        return name in self.uniforms

    def set(self, name, value):
        """Sets a uniform of the program in use (call use() first). Unknown names are ignored."""
        u = self.uniforms.get(name)
        if u is None:
            return
        setter = _SETTERS.get(u[1])
        if setter is None:
            raise gl.GLError(f"uniform {name!r} has a type Shader.set doesn't handle; use glUniform*")
        setter(u[0], value)

    def delete(self):
        g.glDeleteProgram(self.program)


_DEFAULT_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec4 color;
uniform mat4 model, view, projection;
uniform mat3 normal_matrix;
out vec3 v_normal;
out vec3 v_world;
out vec2 v_uv;
out vec4 v_color;
void main() {
    vec4 world = model * vec4(position, 1.0);
    v_world = world.xyz;
    v_normal = normal_matrix * normal;
    v_uv = uv;
    v_color = color;
    gl_Position = projection * view * world;
}
"""

_DEFAULT_FS = """#version 300 es
precision mediump float;
in vec3 v_normal;
in vec3 v_world;
in vec2 v_uv;
in vec4 v_color;
uniform vec4 base_color;
uniform bool use_texture;
uniform bool use_vertex_color;
uniform bool lit;
uniform sampler2D tex;
uniform vec3 light_dir;
uniform vec3 light_color;
uniform vec3 ambient;
uniform vec3 eye;
uniform float shininess;
out vec4 frag;
void main() {
    vec4 c = base_color;
    if (use_vertex_color) c *= v_color;
    if (use_texture) c *= texture(tex, v_uv);
    if (lit) {
        vec3 n = normalize(v_normal);
        if (!gl_FrontFacing) n = -n;
        vec3 l = normalize(-light_dir);
        float diffuse = max(dot(n, l), 0.0);
        vec3 h = normalize(l + normalize(eye - v_world));
        float spec = shininess > 0.0 ? pow(max(dot(n, h), 0.0), shininess) * 0.4 : 0.0;
        c.rgb = c.rgb * (ambient + light_color * diffuse) + light_color * spec;
    }
    frag = c;
}
"""

_default = []


def default_shader():
    """The built-in shader: base color x vertex colors x texture, with one directional light."""
    if not _default:
        _default.append(Shader(_DEFAULT_VS, _DEFAULT_FS))
    return _default[0]


# --------------------------------------------------------------------------- meshes


class Mesh:
    """Vertex data on the GPU. positions: (n, 3); normals (n, 3), uvs (n, 2), colors (n, 3 or 4)
    optional; indices: triangles (m*3,) or None to draw vertices in order."""

    def __init__(self, positions, normals=None, uvs=None, colors=None, indices=None, mode=g.GL_TRIANGLES):
        self.positions = np.ascontiguousarray(positions, dtype=np.float32).reshape(-1, 3)
        self.count = len(self.positions)
        self.mode = mode
        self.vao = g.glGenVertexArrays(1)
        g.glBindVertexArray(self.vao)
        self.buffers = []
        self._attribute(0, self.positions, 3)
        self.has_normals = normals is not None
        self.has_uvs = uvs is not None
        self.has_colors = colors is not None
        if normals is not None:
            self._attribute(1, normals, 3)
        if uvs is not None:
            self._attribute(2, uvs, 2)
        if colors is not None:
            c = np.asarray(colors, dtype=np.float32)
            if c.shape[-1] == 3:
                c = np.concatenate([c.reshape(-1, 3), np.ones((len(c.reshape(-1, 3)), 1), np.float32)], axis=1)
            self._attribute(3, c, 4)
        else:
            g.glVertexAttrib4f(3, 1, 1, 1, 1)
        self.index_type = None
        if indices is not None:
            idx = np.asarray(indices).ravel()
            if idx.max(initial=0) < 65536:
                idx, self.index_type = idx.astype(np.uint16), g.GL_UNSIGNED_SHORT
            else:
                idx, self.index_type = idx.astype(np.uint32), g.GL_UNSIGNED_INT
            ebo = g.glGenBuffers(1)
            g.glBindBuffer(g.GL_ELEMENT_ARRAY_BUFFER, ebo)
            g.glBufferData(g.GL_ELEMENT_ARRAY_BUFFER, idx, g.GL_STATIC_DRAW)
            self.buffers.append(ebo)
            self.count = len(idx)
        g.glBindVertexArray(0)
        lo, hi = self.positions.min(axis=0), self.positions.max(axis=0)
        self.bounds = (lo, hi)

    def _attribute(self, loc, data, size):
        a = np.ascontiguousarray(data, dtype=np.float32).reshape(-1, size)
        vbo = g.glGenBuffers(1)
        g.glBindBuffer(g.GL_ARRAY_BUFFER, vbo)
        g.glBufferData(g.GL_ARRAY_BUFFER, a, g.GL_STATIC_DRAW)
        g.glEnableVertexAttribArray(loc)
        g.glVertexAttribPointer(loc, size, g.GL_FLOAT, g.GL_FALSE, 0, 0)
        self.buffers.append(vbo)

    def attribute(self, loc, data, size):
        """Another attribute for each vertex, for a shader of your own: size floats at location loc (4 or more)."""
        g.glBindVertexArray(self.vao)
        self._attribute(loc, data, size)
        g.glBindVertexArray(0)

    def draw(self):
        """Draws with whatever shader is in use."""
        g.glBindVertexArray(self.vao)
        if not self.has_colors:
            g.glVertexAttrib4f(3, 1, 1, 1, 1)
        if self.index_type is None:
            g.glDrawArrays(self.mode, 0, self.count)
        else:
            g.glDrawElements(self.mode, self.count, self.index_type, 0)
        g.glBindVertexArray(0)

    def delete(self):
        g.glDeleteBuffers(self.buffers)
        g.glDeleteVertexArrays([self.vao])

    # -- shapes

    @classmethod
    def cube(cls, size=1.0, colors=None):
        """A cube centered on the origin, with normals and uvs (24 vertices)."""
        h = size / 2
        faces = [((1, 0, 0), (0, 0, -1), (0, 1, 0)), ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
                 ((0, 1, 0), (1, 0, 0), (0, 0, -1)), ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
                 ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (-1, 0, 0), (0, 1, 0))]
        pos, nor, uv, idx = [], [], [], []
        for n, u, v in faces:
            n, u, v = np.array(n), np.array(u), np.array(v)
            base = len(pos)
            for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                pos.append((n + su * u + sv * v) * h)
                nor.append(n)
                uv.append(((su + 1) / 2, (sv + 1) / 2))
            idx += [base, base + 1, base + 2, base, base + 2, base + 3]
        return cls(pos, nor, uv, colors, idx)

    @classmethod
    def plane(cls, width=1.0, depth=1.0):
        """A flat square in the XZ plane, facing up (+Y)."""
        w, d = width / 2, depth / 2
        pos = [(-w, 0, d), (w, 0, d), (w, 0, -d), (-w, 0, -d)]
        return cls(pos, [(0, 1, 0)] * 4, [(0, 0), (1, 0), (1, 1), (0, 1)], None, [0, 1, 2, 0, 2, 3])

    @classmethod
    def sphere(cls, radius=0.5, segments=32, rings=16):
        """A UV sphere."""
        th = np.linspace(0, np.pi, rings + 1)
        ph = np.linspace(0, 2 * np.pi, segments + 1)
        t, p = np.meshgrid(th, ph, indexing="ij")
        n = np.stack([np.sin(t) * np.cos(p), np.cos(t), -np.sin(t) * np.sin(p)], axis=-1).reshape(-1, 3)
        uv = np.stack([p / (2 * np.pi), 1 - t / np.pi], axis=-1).reshape(-1, 2)
        idx = []
        cols = segments + 1
        for r in range(rings):
            for s in range(segments):
                a, b = r * cols + s, (r + 1) * cols + s
                idx += [a, b, a + 1, a + 1, b, b + 1]
        return cls(n * radius, n, uv, None, idx)

    @classmethod
    def from_obj(cls, path):
        """Loads a Wavefront .obj file (triangulated faces; positions, normals, uvs)."""
        return cls(**load_obj(path))


def load_obj(path):
    """Reads a Wavefront .obj: {"positions", "normals", "uvs", "indices"} as numpy arrays (missing
    normals are computed flat). Polygons are triangulated as fans; materials are ignored."""
    vs, vts, vns = [], [], []
    verts, index = {}, []
    out_p, out_t, out_n = [], [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            parts = line.split()
            if not parts:
                continue
            tag = parts[0]
            if tag == "v":
                vs.append([float(x) for x in parts[1:4]])
            elif tag == "vt":
                vts.append([float(x) for x in parts[1:3]])
            elif tag == "vn":
                vns.append([float(x) for x in parts[1:4]])
            elif tag == "f":
                corners = []
                for c in parts[1:]:
                    key = c
                    if key not in verts:
                        bits = (c.split("/") + ["", ""])[:3]
                        vi = int(bits[0])
                        out_p.append(vs[vi - 1 if vi > 0 else vi])
                        out_t.append(vts[int(bits[1]) - 1 if int(bits[1]) > 0 else int(bits[1])] if bits[1] else (0, 0))
                        out_n.append(vns[int(bits[2]) - 1 if int(bits[2]) > 0 else int(bits[2])] if bits[2] else None)
                        verts[key] = len(out_p) - 1
                    corners.append(verts[key])
                for k in range(1, len(corners) - 1):
                    index += [corners[0], corners[k], corners[k + 1]]
    positions = np.array(out_p, dtype=np.float32).reshape(-1, 3)
    indices = np.array(index, dtype=np.uint32)
    if any(n is None for n in out_n):
        normals = np.zeros_like(positions)
        tri = indices.reshape(-1, 3)
        fn = np.cross(positions[tri[:, 1]] - positions[tri[:, 0]], positions[tri[:, 2]] - positions[tri[:, 0]])
        for k in range(3):
            np.add.at(normals, tri[:, k], fn)
        lens = np.linalg.norm(normals, axis=1, keepdims=True)
        normals = normals / np.where(lens == 0, 1, lens)
    else:
        normals = np.array(out_n, dtype=np.float32)
    uvs = np.array(out_t, dtype=np.float32).reshape(-1, 2) if vts else None
    return {"positions": positions, "normals": normals.astype(np.float32), "uvs": uvs, "indices": indices}


# --------------------------------------------------------------------------- textures


class Texture:
    """A 2D texture from a numpy array (h, w, 3 or 4) of uint8 (or floats 0..1), or an image file
    (PNG/JPEG need Pillow installed; PPM/PGM/PAM always work). Row 0 is the top of the image."""

    def __init__(self, image=None, width=None, height=None, smooth=True, repeat=True, mipmaps=True):
        if isinstance(image, (str, os.PathLike)):
            image = _read_image(os.fspath(image))
        self.id = g.glGenTextures(1)
        g.glBindTexture(g.GL_TEXTURE_2D, self.id)
        if image is None:
            self.width, self.height = int(width), int(height)
            g.glTexImage2D(g.GL_TEXTURE_2D, 0, g.GL_RGBA, self.width, self.height, 0, g.GL_RGBA,
                           g.GL_UNSIGNED_BYTE, None)
            mipmaps = False
        else:
            a = np.asarray(image)
            if a.dtype != np.uint8:
                a = (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
            if a.ndim == 2:
                a = np.stack([a, a, a], axis=-1)
            if a.shape[2] == 3:
                a = np.concatenate([a, np.full(a.shape[:2] + (1,), 255, np.uint8)], axis=2)
            a = np.ascontiguousarray(a[::-1])  # GL's first row is the bottom
            self.height, self.width = a.shape[:2]
            g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
            g.glTexImage2D(g.GL_TEXTURE_2D, 0, g.GL_RGBA, self.width, self.height, 0, g.GL_RGBA,
                           g.GL_UNSIGNED_BYTE, a)
        wrap = g.GL_REPEAT if repeat else g.GL_CLAMP_TO_EDGE
        g.glTexParameteri(g.GL_TEXTURE_2D, g.GL_TEXTURE_WRAP_S, wrap)
        g.glTexParameteri(g.GL_TEXTURE_2D, g.GL_TEXTURE_WRAP_T, wrap)
        mag = g.GL_LINEAR if smooth else g.GL_NEAREST
        if mipmaps:
            g.glGenerateMipmap(g.GL_TEXTURE_2D)
            mn = g.GL_LINEAR_MIPMAP_LINEAR if smooth else g.GL_NEAREST_MIPMAP_NEAREST
        else:
            mn = mag
        g.glTexParameteri(g.GL_TEXTURE_2D, g.GL_TEXTURE_MIN_FILTER, mn)
        g.glTexParameteri(g.GL_TEXTURE_2D, g.GL_TEXTURE_MAG_FILTER, mag)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)

    def bind(self, unit=0):
        g.glActiveTexture(g.GL_TEXTURE0 + unit)
        g.glBindTexture(g.GL_TEXTURE_2D, self.id)

    def delete(self):
        g.glDeleteTextures([self.id])


def _read_image(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return np.asarray(im.convert("RGBA"))
    except ImportError:
        pass
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] in (b"P5", b"P6", b"P7"):
        return _read_netpbm(data)
    raise gl.GLError(f"can't read {os.path.basename(path)}: install Pillow for PNG/JPEG, or use PPM")


def _read_netpbm(data):
    import re
    if data[:2] == b"P7":
        end = data.index(b"ENDHDR\n") + 7
        head = dict(re.findall(rb"(WIDTH|HEIGHT|DEPTH|MAXVAL)\s+(\d+)", data[:end]))
        w, h, d = int(head[b"WIDTH"]), int(head[b"HEIGHT"]), int(head[b"DEPTH"])
        return np.frombuffer(data[end:end + w * h * d], np.uint8).reshape(h, w, d)
    m = re.match(rb"(P[56])\s+(?:#.*\s+)*(\d+)\s+(\d+)\s+(\d+)\s", data)
    w, h = int(m.group(2)), int(m.group(3))
    d = 3 if m.group(1) == b"P6" else 1
    a = np.frombuffer(data[m.end():m.end() + w * h * d], np.uint8).reshape(h, w, d)
    return a if d == 3 else a[:, :, 0]


# --------------------------------------------------------------------------- render targets


class RenderTarget:
    """Draw into a texture: `with target: ...draw...`, then use target.texture (e.g. in imgui.image
    with target.texture.id, or on a mesh). Has a depth buffer."""

    def __init__(self, width, height):
        self.width, self.height = int(width), int(height)
        self.texture = Texture(width=width, height=height, repeat=False)
        self.fbo = g.glGenFramebuffers(1)
        self.depth = g.glGenRenderbuffers(1)
        g.glBindRenderbuffer(g.GL_RENDERBUFFER, self.depth)
        g.glRenderbufferStorage(g.GL_RENDERBUFFER, g.GL_DEPTH24_STENCIL8, self.width, self.height)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.fbo)
        g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0, g.GL_TEXTURE_2D, self.texture.id, 0)
        g.glFramebufferRenderbuffer(g.GL_FRAMEBUFFER, g.GL_DEPTH_STENCIL_ATTACHMENT, g.GL_RENDERBUFFER, self.depth)
        status = g.glCheckFramebufferStatus(g.GL_FRAMEBUFFER)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)
        if status != g.GL_FRAMEBUFFER_COMPLETE:
            raise gl.GLError(f"render target incomplete (status {status:#x})")
        self._saved = []                 # what was drawn into before, for each `with` it's in (they nest)

    def __enter__(self):
        self._saved.append((g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING), _viewport()))
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.fbo)
        g.glViewport(0, 0, self.width, self.height)
        return self

    def __exit__(self, *exc):
        fbo, vp = self._saved.pop()
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, fbo)
        g.glViewport(*vp)
        return False

    @property
    def aspect(self):
        return self.width / self.height

    def read_pixels(self):
        """The target's pixels as a numpy (h, w, 4) uint8 array, top row first."""
        with self:
            raw = g.glReadPixels(0, 0, self.width, self.height, g.GL_RGBA, g.GL_UNSIGNED_BYTE)
        return np.frombuffer(raw, np.uint8).reshape(self.height, self.width, 4)[::-1]

    def delete(self):
        g.glDeleteFramebuffers([self.fbo])
        g.glDeleteRenderbuffers([self.depth])
        self.texture.delete()


def _viewport():
    v = (ctypes.c_int * 4)()
    g.glGetIntegerv(g.GL_VIEWPORT, v)
    return tuple(v)


# --------------------------------------------------------------------------- cameras


class Pane:
    """A part of the frame drawn as if it were all of it, for two players at one screen:

        for cam, pane in zip(cams, (scene.Pane(f, 0, 0, f.width / 2, f.height), ...)):
            with pane:                      # clears and draws land in it alone
                scene.clear()
                renderer.begin(cam, pane)

    x, y: its top left, in the frame's pixels. What's asked of a frame (width, height, aspect, dt, view) it has too,
    so project(camera, pane, point) counts from its own corner."""

    def __init__(self, frame, x, y, width, height):
        self.frame, self.x, self.y = frame, int(x), int(y)
        self.width, self.height = max(1, int(width)), max(1, int(height))

    def __getattr__(self, name):
        if name == "frame":
            raise AttributeError(name)
        return getattr(self.frame, name)

    @property
    def aspect(self):
        return self.width / self.height

    def __enter__(self):
        self._saved = _viewport()
        x, y, _, high = self._saved
        box = x + self.x, y + high - self.y - self.height, self.width, self.height
        g.glViewport(*box)
        g.glScissor(*box)
        g.glEnable(g.GL_SCISSOR_TEST)
        return self

    def __exit__(self, *exc):
        g.glDisable(g.GL_SCISSOR_TEST)
        g.glViewport(*self._saved)
        return False


through = None              # in a headset: what the player sees through any Camera (see andopy_gui.stereo)


class Camera:
    """A perspective camera: position, target, up, fov (degrees), near, far."""

    def __init__(self, position=(0, 0, 5), target=(0, 0, 0), up=(0, 1, 0), fov=60.0, near=0.1, far=100.0):
        self.position = np.array(position, dtype=np.float32)
        self.target = np.array(target, dtype=np.float32)
        self.up = np.array(up, dtype=np.float32)
        self.fov, self.near, self.far = fov, near, far

    def view_matrix(self):
        m = look_at(self.position, self.target, self.up)
        return m if through is None else through.view(self, m)

    def projection_matrix(self, aspect):
        m = perspective(self.fov, aspect, self.near, self.far)
        return m if through is None else through.projection(self, aspect, m)


class OrbitCamera(Camera):
    """A camera circling a target: yaw/pitch in degrees, distance. attach(view) lets one finger
    orbit and two fingers pinch to zoom."""

    def __init__(self, target=(0, 0, 0), distance=5.0, yaw=30.0, pitch=20.0, **kw):
        super().__init__(target=target, **kw)
        self.distance, self.yaw, self.pitch = distance, yaw, pitch
        self.min_distance, self.max_distance = 0.5, 100.0
        self.speed = 0.4  # degrees per Tk unit dragged
        self._fingers = {}
        self._pinch = None
        self._update()

    def _update(self):
        p, y = math.radians(self.pitch), math.radians(self.yaw)
        off = np.array([math.cos(p) * math.sin(y), math.sin(p), math.cos(p) * math.cos(y)], dtype=np.float32)
        self.position = self.target + off * self.distance

    def view_matrix(self):
        self._update()
        return super().view_matrix()

    def orbit(self, d_yaw, d_pitch):
        self.yaw = (self.yaw + d_yaw) % 360
        self.pitch = max(-89.0, min(89.0, self.pitch + d_pitch))

    def zoom(self, factor):
        self.distance = max(self.min_distance, min(self.max_distance, self.distance * factor))

    def attach(self, view, ui=None):
        """Turns the camera with fingers on view that nothing else took: one finger orbits, two
        pinch to zoom. It shares touch.layer(view), so Dear ImGui windows and touch regions made
        there keep their own fingers (ui is accepted for older code and not needed)."""
        from andopy_gui import touch
        self.name = "camera"
        self.touches = touch.layer(view)
        self.touches.add_owner(self)
        return self

    # touch-layer owner
    def claim(self, f):
        return True

    def finger_down(self, f):
        self._fingers[f.id] = f
        if len(self._fingers) == 2:
            self._pinch = self._spread()

    def _spread(self):
        a, b = list(self._fingers.values())[:2]
        return math.hypot(b.x - a.x, b.y - a.y) or 1.0

    def finger_move(self, f):
        if len(self._fingers) >= 2 and self._pinch:
            s = self._spread()
            self.zoom(self._pinch / s)
            self._pinch = s
        elif len(self._fingers) == 1:
            scale = self.touches.scale if getattr(self, "touches", None) else 1.0
            self.orbit(-(f.x - f._px) / scale * self.speed, (f.y - f._py) / scale * self.speed)

    def finger_up(self, f):
        self._fingers.pop(f.id, None)
        if len(self._fingers) < 2:
            self._pinch = None


# --------------------------------------------------------------------------- drawing


def clear(color=(0, 0, 0, 1), depth=True):
    """Clears the frame (and its depth buffer), and turns on depth testing."""
    g.glClearColor(*color)
    g.glClear(g.GL_COLOR_BUFFER_BIT | (g.GL_DEPTH_BUFFER_BIT if depth else 0))
    if depth:
        g.glEnable(g.GL_DEPTH_TEST)


def draw(mesh, camera, frame, model=None, color=(1, 1, 1, 1), texture=None, shader=None, lit=True,
         light_dir=(-0.4, -1.0, -0.6), light_color=(1, 1, 1), ambient=(0.25, 0.25, 0.28), shininess=32.0,
         aspect=None):
    """Draws a mesh with the default shader (or yours, given the same uniform names).

    frame is the current Frame (or a RenderTarget) for the aspect ratio; model is the mesh's 4x4
    matrix; color is RGB(A); texture a Texture; lit=False draws flat colors."""
    s = (shader or default_shader()).use()
    model = identity() if model is None else _f32(model)
    if aspect is None:
        aspect = frame.aspect if frame is not None else 1.0
    s.set("model", model)
    s.set("view", camera.view_matrix())
    s.set("projection", camera.projection_matrix(aspect))
    s.set("normal_matrix", normal_matrix(model))
    c = tuple(color) + (1.0,) * (4 - len(color))
    s.set("base_color", c)
    s.set("lit", lit and mesh.has_normals)
    s.set("use_vertex_color", mesh.has_colors)
    s.set("use_texture", texture is not None)
    if texture is not None:
        texture.bind(0)
        s.set("tex", 0)
    s.set("light_dir", light_dir)
    s.set("light_color", light_color)
    s.set("ambient", ambient)
    s.set("eye", camera.position)
    s.set("shininess", shininess)
    mesh.draw()
