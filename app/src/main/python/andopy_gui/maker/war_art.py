"""The pictures of a 2D strategy battle, on the graphics card: sprites of everything in procibattle's warfront kit,
seen sixteen ways round, made from their models the first time they're wanted and kept (procgen.cache_dir()).

    art = war_art.Art()
    yield from art.load(kinds)              # (fraction, words) for a procgen.Loader; kinds: "trooper", "node/ore"...
    n = art.cell("trooper", "walk", t, k)   # which picture: t seconds into a clip, facing k of 16
    b = art.batch                           # each frame:
    b.sprite(n, x, y, ...)                  # x across and y down a flat picture of the battlefield, in cells across
    b.draw(camera)                          # all of them in one go, in the order they were put in

Colours are kept with the picture's own light in them and no team's: a second, small texture says where a side's own
colour goes, so every side's troops share the same pictures. A shadow is part of the picture of whatever stands on the
ground; what flies has its own drawn below it.
"""
import math
import os

import numpy as np

from andopy_gui import procgen, scene
from andopy_gui.gl import gles as g
from procibattle import effects, fronttex, registry, warart
from procibattle.warkinds import BUILDINGS, UNITS

PPC = 48  # pixels to a cell in the pictures
FACINGS = warart.FACINGS
SLANT = math.radians(warart.SLANT)
SIN, COS = math.sin(SLANT), math.cos(SLANT)
LEVEL = warart.LEVEL
PAGE = 2048  # a texture's side
SUN = np.array([0.62, -1.0, -0.2])  # the way the light goes: shadows fall to the right, and a little behind
NEUTRAL = (228, 228, 228)
VERSION = 4  # changes when the pictures do
PEOPLES = ("compact", "skarn", "lattice")
WRECKS = {"compact": ("machine", "rubble"), "skarn": ("flesh", "nest"), "lattice": ("shards", "ruin")}
EFFECTS = {
    "explosion": 128, "smoke": 64, "dust": 64, "muzzle_flash": 48, "sparks": 64, "impact": 48, "scorch": 128,
    "splash": 64, "debris": 80, "fire": 64
}

# ------------------------------------------------------------------------------------------- what there are pictures of


def kinds_of(people):
    """The kinds with pictures that one people brings to a battle."""
    out = [k for k, s in {**UNITS, **BUILDINGS}.items() if s["people"] == people]
    return out + [f"site/{people}", *(f"wreck/{k}" for k in WRECKS[people])]


def source(kind):
    """{row: (models, fps, loop)} of a kind, and how many ways round it's seen."""
    if kind in UNITS or kind in BUILDINGS:
        return {k: (c["models"], c["fps"], c["loop"]) for k, c in warart.clips_of(kind).items()}, \
            FACINGS if kind in UNITS else 1
    what, variant = kind.split("/")
    make = lambda seed=0, **kw: registry.build(f"warfront/{what}", variant, seed, **kw)  # noqa: E731
    if what == "site":
        return {f"{size}": ([make(size=size, stage=k) for k in range(3)], 1, False) for size in (2, 3, 4, 5)}, 1
    if what == "wreck":
        return {
            f"{size}": ([make(k, size=float(size)) for k in range(3)], 1, False)
            for size in ((1, 2) if variant in ("machine", "flesh", "shards") else (2, 3, 5))
        }, 1
    if what == "node":
        if variant == "vent":
            return {"full": ([make()], 1, False)}, 1
        return {
            k: ([make(s, left=v) for s in range(4)], 1, False) for k, v in (("full", 1.0), ("half", 0.55), ("low", 0.2))
        }, 1
    return {"all": ([make(s) for s in range(5)], 1, False)}, 1


# ------------------------------------------------------------------------------------------------- drawing the models

_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec4 color;
out vec3 v_normal;
out vec2 v_uv;
out vec2 v_flags;
void main() {
    v_normal = normal;
    v_uv = uv;
    v_flags = color.rg;
    gl_Position = vec4(position, 1.0);
}
"""
_FS = """#version 300 es
precision highp float;
in vec3 v_normal;
in vec2 v_uv;
in vec2 v_flags;                    // lit, a side's colour
uniform sampler2D tex;
uniform vec3 to_light;
uniform float shadow;
layout(location = 0) out vec4 frag;
layout(location = 1) out vec4 mask;
void main() {
    if (shadow > 0.0) { frag = vec4(0.0, 0.0, 0.0, shadow); mask = vec4(0.0, 0.0, 0.0, shadow); return; }
    vec3 n = normalize(v_normal);
    vec3 c = texture(tex, v_uv).rgb;
    float sun = max(dot(n, to_light), 0.0), front = max(n.z, 0.0);
    vec3 light = vec3(0.40, 0.42, 0.50) + vec3(0.86, 0.80, 0.70) * sun + vec3(0.13) * front;
    frag = vec4(mix(c * 1.18, c * light, v_flags.x), 1.0);
    mask = vec4(v_flags.y, 0.0, 0.0, 1.0);
}
"""
_FLAT_VS = """#version 300 es
layout(location = 0) in vec3 position;
out vec2 v_uv;
void main() { v_uv = position.xy * 0.5 + 0.5; gl_Position = vec4(position, 1.0); }
"""
_FLAT_FS = """#version 300 es
precision mediump float;
in vec2 v_uv;
uniform sampler2D tex;
out vec4 frag;
void main() { frag = texture(tex, v_uv); }
"""


class _Easel:
    """Where models are drawn: twice the size, and then made smaller. Two pictures at once: the colours (their alpha
    already in them), and where the side's colour goes."""
    SIDE = 1024

    def __init__(self):
        self.shader, self.flat = scene.Shader(_VS, _FS), scene.Shader(_FLAT_VS, _FLAT_FS)
        n = self.SIDE * 2
        self.colour = scene.Texture(width=n, height=n, repeat=False)
        self.mask = scene.Texture(width=n, height=n, repeat=False)
        self.fbo, self.depth = g.glGenFramebuffers(1), g.glGenRenderbuffers(1)
        g.glBindRenderbuffer(g.GL_RENDERBUFFER, self.depth)
        g.glRenderbufferStorage(g.GL_RENDERBUFFER, g.GL_DEPTH_COMPONENT24, n, n)
        was = g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.fbo)
        for k, t in enumerate((self.colour, self.mask)):
            g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0 + k, g.GL_TEXTURE_2D, t.id, 0)
        g.glFramebufferRenderbuffer(g.GL_FRAMEBUFFER, g.GL_DEPTH_ATTACHMENT, g.GL_RENDERBUFFER, self.depth)
        g.glDrawBuffers([g.GL_COLOR_ATTACHMENT0, g.GL_COLOR_ATTACHMENT0 + 1])
        ok = g.glCheckFramebufferStatus(g.GL_FRAMEBUFFER) == g.GL_FRAMEBUFFER_COMPLETE
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, was)
        if not ok:
            raise RuntimeError("this graphics card can't draw the sprites")
        self.small = scene.RenderTarget(self.SIDE, self.SIDE)
        self.square = scene.Mesh(np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, -1, 0], [1, 1, 0], [-1, 1, 0]]))
        self.vao, self.vbo = g.glGenVertexArrays(1), g.glGenBuffers(1)
        g.glBindVertexArray(self.vao)
        g.glBindBuffer(g.GL_ARRAY_BUFFER, self.vbo)
        for loc, (size, at) in enumerate(((3, 0), (3, 12), (2, 24), (4, 32))):
            g.glEnableVertexAttribArray(loc)
            g.glVertexAttribPointer(loc, size, g.GL_FLOAT, g.GL_FALSE, 48, at)
        g.glBindVertexArray(0)
        self.team = procgen.texture("front", team="#%02x%02x%02x" % NEUTRAL)

    def draw(self, solid, shade):
        """(colours, mask) of triangles laid out over the whole easel, (n, 12) floats: solid, over their shade."""
        from andopy_gui.scene import _viewport
        was, vp = g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING), _viewport()
        n = self.SIDE * 2
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.fbo)
        g.glViewport(0, 0, n, n)
        g.glDisable(g.GL_BLEND)
        g.glDisable(g.GL_CULL_FACE)
        g.glDepthMask(True)
        g.glClearColor(0, 0, 0, 0)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        s = self.shader.use()
        s.set("tex", 0)
        to = -SUN / np.linalg.norm(SUN)
        s.set("to_light", (float(to[0]), float(to[1]), float(to[2] + 0.35)))
        self.team.bind(0)
        g.glBindVertexArray(self.vao)
        g.glBindBuffer(g.GL_ARRAY_BUFFER, self.vbo)
        for data, dark in ((shade, 0.4), (solid, 0.0)):
            if data is None or not len(data):
                continue
            (g.glDisable if dark else g.glEnable)(g.GL_DEPTH_TEST)
            s.set("shadow", dark)
            g.glBufferData(g.GL_ARRAY_BUFFER, np.ascontiguousarray(data, np.float32), g.GL_DYNAMIC_DRAW)
            g.glDrawArrays(g.GL_TRIANGLES, 0, len(data))
        g.glBindVertexArray(0)
        g.glDisable(g.GL_DEPTH_TEST)
        out = []
        self.flat.use().set("tex", 0)
        for t in (self.colour, self.mask):
            with self.small:
                t.bind(0)
                self.square.draw()
            self.flat.use()
            out.append(self.small.read_pixels())
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, was)
        g.glViewport(*vp)
        return out[0], out[1][..., 0]

    def delete(self):
        g.glDeleteFramebuffers([self.fbo])
        g.glDeleteRenderbuffers([self.depth])
        g.glDeleteBuffers([self.vbo])
        g.glDeleteVertexArrays([self.vao])
        for t in (self.colour, self.mask, self.small, self.square):
            t.delete()


class _Shape:
    """A model's triangles for the easel, by its parts, so that a clip's frames only move them."""

    def __init__(self, model):
        self.made = {}
        for name, part in model.parts.items():
            tris = part.mesh.tris if part.mesh is not None else ()
            if tris:
                a = procgen._arrays(tris, "front")
                own = np.repeat([t[6] in fronttex.TEAMED for t in tris], 3).astype(np.float32)
                self.made[name] = (a["positions"], a["normals"], a["uvs"], a["colors"][:, 3], own)

    def posed(self, model):
        from procibattle.mesh import euler
        at, p, n, rest = {}, [], [], []
        for name, part in model.parts.items():
            m = np.array(euler(part.rot), dtype=np.float32)
            m[:3, 3] = part.offset
            at[name] = m = m if part.parent is None else at[part.parent] @ m
            if name in self.made:
                a = self.made[name]
                p.append(a[0] @ m[:3, :3].T + m[:3, 3])
                n.append(a[1] @ m[:3, :3].T)
                rest.append(
                    np.concatenate([a[2], a[3][:, None], a[4][:, None],
                                    np.zeros((len(a[0]), 2), np.float32)], 1))
        return np.concatenate(p), np.concatenate(n), np.concatenate(rest)


def _turned(p, k, n):
    a = math.tau * k / n
    c, s = math.cos(a), math.sin(a)
    return np.stack([p[:, 0] * c + p[:, 2] * s, p[:, 1], -p[:, 0] * s + p[:, 2] * c], 1)


def _seen(p):
    """Across, up and towards you, of points in the world."""
    return np.stack([p[:, 0], p[:, 1] * COS - p[:, 2] * SIN, p[:, 1] * SIN + p[:, 2] * COS], 1)


def bake(kind, easel, ppc=PPC):
    """Draws a kind: dict(rows, ppc, boxes (n, 4) x0, y0, x1, y1 in pixels from where it stands, pixels, mask)."""
    rows, facings = source(kind)
    air = kind in UNITS and UNITS[kind]["air"]
    jobs, table, shapes, todo = [], {}, {}, []
    if kind in UNITS and UNITS[kind]["size"] >= 0.75:
        ppc = int(ppc * 0.75)  # (the big ones have less need of it, and take the most room)
    for name, (models, fps, loop) in rows.items():
        ways = max(1, facings // 2) if name == "die" else facings
        table[name] = [len(todo), len(models), fps, bool(loop), ways]
        for m in models:
            todo += [(len(jobs), k * facings // ways) for k in range(ways)]
            key = name if "/" in kind else ""  # (the frames of a clip share their triangles; variants don't)
            if key not in shapes or "/" in kind:
                shapes[key] = _Shape(m)
            jobs.append(shapes[key].posed(m))
    r = 0.0
    lo, hi = 1e9, -1e9
    for p, _, _ in jobs:  # how big a square holds every one of them, and its shadow
        flat = float(np.sqrt((p[:, 0]**2 + p[:, 2]**2).max()))
        y0, y1 = float(p[:, 1].min()), float(p[:, 1].max())
        r = max(r, flat + (0.0 if air else max(0.0, y1) * SUN[0]))
        lo, hi = min(lo, y0 * COS - flat * SIN), max(hi, y1 * COS + flat * SIN)
    half, mid = max(r, (hi - lo) / 2) + 2.5 / ppc, (lo + hi) / 2
    side = int(math.ceil(half * ppc)) * 2
    side = min(side, easel.SIDE)
    half = side / 2 / ppc
    across = easel.SIDE // side
    each = across * across
    deep = 2 * (half + abs(mid)) + 4.0
    boxes, pixels, masks = [], [], []
    for start in range(0, len(todo), each):
        solid, shade = [], []
        for i, (j, k) in enumerate(todo[start:start + each]):
            p, n, rest = jobs[j]
            w = _turned(p, k, facings)
            cx, cy = (i % across + 0.5) * side, (i // across + 0.5) * side
            offset = np.array([cx / easel.SIDE * 2 - 1, 1 - cy / easel.SIDE * 2, 0.0])
            scale = np.array([2 * ppc / easel.SIDE, 2 * ppc / easel.SIDE, -1 / deep])
            v = _seen(w) - (0.0, mid, 0.0)
            solid.append(np.concatenate([v * scale + offset, _turned(n, k, facings), rest], 1))
            if not air:
                h = np.maximum(w[:, 1], 0.0)
                f = np.stack([w[:, 0] + h * SUN[0], np.zeros(len(w)), w[:, 2] + h * SUN[2]], 1)
                v = _seen(f) - (0.0, mid, 0.0)
                shade.append(np.concatenate([v * scale * (1, 1, 0) + offset, n, rest], 1))
        rgba, own = easel.draw(np.concatenate(solid), np.concatenate(shade) if shade else None)
        rgba = _outlined(rgba)
        for i in range(len(todo[start:start + each])):
            y, x = i // across * side, i % across * side
            a = rgba[y:y + side, x:x + side]
            ys, xs = np.flatnonzero(a[..., 3].any(1)), np.flatnonzero(a[..., 3].any(0))
            if not len(ys):
                boxes.append((0, 0, 0, 0))
                continue
            y0, y1, x0, x1 = ys[0], ys[-1] + 1, xs[0], xs[-1] + 1
            foot = side / 2 + mid * ppc  # where it stands, down the square
            boxes.append((x0 - side / 2, y0 - foot, x1 - side / 2, y1 - foot))
            pixels.append(a[y0:y1, x0:x1].reshape(-1, 4))
            masks.append(own[y + y0:y + y1, x + x0:x + x1].reshape(-1))
    return dict(rows=table, boxes=np.array(boxes, np.float32), pixels=np.concatenate(pixels),
                mask=np.concatenate(masks), ppc=ppc)


def _outlined(a):
    """A thin dark line round everything solid, to tell it from the ground and its neighbours."""
    a = a.copy()
    alpha = a[..., 3]
    solid = alpha > 150
    near = np.zeros_like(solid)
    near[1:] |= solid[:-1]
    near[:-1] |= solid[1:]
    near[:, 1:] |= solid[:, :-1]
    near[:, :-1] |= solid[:, 1:]
    rim = near & ~solid
    a[rim] = (a[rim] * 0.35).astype(np.uint8)
    a[rim, 3] = np.maximum(alpha[rim], 205)
    return a


def _kept(kind, ppc):
    return os.path.join(procgen.cache_dir(), f"war{VERSION}_{kind.replace('/', '_')}_{ppc}.npy")


def pictures(kind, easel, ppc=PPC):
    """bake()'s dict, from the cache if it's there. easel: a function that gives one."""
    path = _kept(kind, ppc)
    try:
        d = np.load(path, allow_pickle=False)
        head = int(d[:4].view(np.int32)[0])
        import json
        info = json.loads(d[4:4 + head].tobytes())
        at = 4 + head
        n, m = info.pop("n"), info.pop("m")
        boxes = np.frombuffer(d[at:at + n * 16].tobytes(), np.float32).reshape(n, 4)
        at += n * 16
        return dict(info, boxes=boxes, pixels=d[at:at + m * 4].reshape(m, 4), mask=d[at + m * 4:at + m * 5])
    except (OSError, ValueError, KeyError, IndexError):
        pass
    got = bake(kind, easel(), ppc)
    import json
    head = json.dumps(dict(rows=got["rows"], ppc=got["ppc"], n=len(got["boxes"]), m=len(got["mask"]))).encode()
    raw = np.concatenate([
        np.frombuffer(b, np.uint8) for b in (np.int32(len(head)).tobytes(), head, got["boxes"].tobytes(),
                                             got["pixels"].tobytes(), got["mask"].tobytes())
    ])
    try:
        tmp = path[:-4] + ".part.npy"
        np.save(tmp, raw)
        os.replace(tmp, path)
    except OSError:
        pass
    return got


# ------------------------------------------------------------------------------------------------------ all together


class Art:
    """See the module doc. rows[kind][row] = [first, frames, fps, loop, how many ways round]."""

    def __init__(self, ppc=PPC):
        self.ppc, self.rows = ppc, {}
        self.boxes = np.zeros((0, 4), np.float32)  # of each picture, in cells across from where it stands
        self.uvs = np.zeros((0, 5), np.float32)  # u0, v0, u1, v1, layer
        self.pages = self.masks = None
        self.layers = 0
        self.have, self.batch, self.easel = set(), None, None

    def _easel(self):
        if self.easel is None:
            self.easel = _Easel()
        return self.easel

    def load(self, kinds, share=(0.0, 1.0)):
        """Makes the pictures of these kinds (and lets go of any others): a generator for procgen.Loader."""
        self.easel = None
        a, b = share
        want = list(dict.fromkeys(kinds))
        if self.pages is not None and set(want) <= self.have:
            return
        have = {}
        for i, kind in enumerate(want):
            yield a + (b - a) * 0.85 * i / len(want), "Drawing " + label(kind)
            have[kind] = pictures(kind, self._easel, self.ppc)
        yield a + (b - a) * 0.86, "Lighting fuses"
        have["effects"] = _effects(self.ppc)
        if self.easel is not None:
            self.easel.delete()
            self.easel = None
        yield a + (b - a) * 0.9, "Putting it all together"
        self._pack(have)
        if self.batch is None:
            self.batch = Batch(self)
        yield b, "Ready"

    def _pack(self, have):
        self.have = set(have)
        boxes, self.rows, first = [], {}, 0
        sizes, source_ = [], []
        for kind, d in have.items():
            n = len(d["boxes"])
            wh = (d["boxes"][:, 2:] - d["boxes"][:, :2]).round().astype(int)
            at = np.concatenate([[0], np.cumsum(wh[:, 0] * wh[:, 1])])
            for i in range(n):
                sizes.append((int(wh[i, 1]), int(wh[i, 0])))
                source_.append((d, int(at[i])))
            rows = {k: [v[0] + first, *v[1:]] for k, v in d["rows"].items()}
            if kind == "effects":  # (each is a kind of its own)
                for k, v in rows.items():
                    self.rows["fx/" + k] = {"all": v}
            else:
                self.rows[kind] = rows
            boxes.append(d["boxes"] / d["ppc"])
            first += n
        self.boxes = np.concatenate(boxes)
        order = sorted((i for i in range(len(sizes)) if sizes[i][0]), key=lambda i: (-sizes[i][0], -sizes[i][1]))
        spots, x, y, tall, layer = {}, 0, 0, 0, 0
        for i in order:  # along shelves, the tallest first
            h, w = sizes[i]
            if x + w + 1 > PAGE:
                x, y, tall = 0, y + tall + 1, 0
            if y + h + 1 > PAGE:
                x, y, tall, layer = 0, 0, 0, layer + 1
            tall = max(tall, h)
            spots[i] = (layer, x, y)
            x += w + 1
        layers = layer + 1
        self.uvs = np.zeros((first, 5), np.float32)
        if self.pages is None or layers != self.layers:
            self._delete()
            self.pages = _array(g.GL_RGBA8, g.GL_RGBA, layers)
            self.masks = _array(g.GL_R8, g.GL_RED, layers)
            self.layers = layers
        page, mask, now = np.zeros((PAGE, PAGE, 4), np.uint8), np.zeros((PAGE, PAGE), np.uint8), 0
        for i in order:
            layer, x, y = spots[i]
            if layer != now:
                self._send(now, page, mask)
                page[:], mask[:], now = 0, 0, layer
            (h, w), (d, at) = sizes[i], source_[i]
            page[y:y + h, x:x + w] = d["pixels"][at:at + w * h].reshape(h, w, 4)
            mask[y:y + h, x:x + w] = d["mask"][at:at + w * h].reshape(h, w)
            self.uvs[i] = (x / PAGE, y / PAGE, (x + w) / PAGE, (y + h) / PAGE, layer)
        self._send(now, page, mask)

    def _send(self, layer, page, mask):
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        for tex, form, data in ((self.pages, g.GL_RGBA, page), (self.masks, g.GL_RED, mask)):
            g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, tex)
            g.glTexSubImage3D(g.GL_TEXTURE_2D_ARRAY, 0, 0, 0, layer, PAGE, PAGE, 1, form, g.GL_UNSIGNED_BYTE, data)
        g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, 0)

    def _delete(self):
        if self.pages is not None:
            g.glDeleteTextures([self.pages, self.masks])
            self.pages = None

    def delete(self):
        """Gives the graphics card its memory back."""
        self._delete()
        self.have, self.layers = set(), 0

    def has(self, kind, row):
        return row in self.rows.get(kind, ())

    def length(self, kind, row):
        """How long a clip lasts."""
        _, n, fps, *_ = self.rows[kind][row]
        return n / fps

    def cell(self, kind, row, t=0.0, facing=0):
        """The number of a picture: t seconds into a clip that goes round, or stays on its last frame."""
        first, n, fps, loop, ways = self.rows[kind][row]
        k = int(t * fps)
        return first + (k % n if loop else min(max(k, 0), n - 1)) * ways + facing * ways // FACINGS

    def frame(self, kind, row, k):
        """The number of a picture: the k-th of a row."""
        first, n, _, _, ways = self.rows[kind][row]
        return first + min(max(k, 0), n - 1) * ways


def label(kind):
    if kind in UNITS or kind in BUILDINGS:
        return {**UNITS, **BUILDINGS}[kind]["title"].lower()
    return {"node": "ore", "site": "scaffolds", "wreck": "wrecks", "doodad": "rocks"}.get(kind.split("/")[0], kind)


def facing_of(fx, fy):
    """Which of the sixteen ways round something is seen that faces along fx, fy (y down the map)."""
    return int(math.atan2(fx, fy) / math.tau * FACINGS + FACINGS + 0.5) % FACINGS


def _array(inside, form, layers):
    t = g.glGenTextures(1)
    g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, t)
    g.glTexImage3D(g.GL_TEXTURE_2D_ARRAY, 0, inside, PAGE, PAGE, layers, 0, form, g.GL_UNSIGNED_BYTE, None)
    for k, v in ((g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR), (g.GL_TEXTURE_MAG_FILTER, g.GL_LINEAR),
                 (g.GL_TEXTURE_WRAP_S, g.GL_CLAMP_TO_EDGE), (g.GL_TEXTURE_WRAP_T, g.GL_CLAMP_TO_EDGE)):
        g.glTexParameteri(g.GL_TEXTURE_2D_ARRAY, k, v)
    g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, 0)
    return t


def _effects(ppc):
    """Explosions and the like from procibattle.effects, and a few plain shapes, as bake() gives a kind. What's added
    to what's behind it (fire, glows) has no alpha of its own."""
    rows, boxes, pixels, first = {}, [], [], 0

    def put(name, frames, fps, loop, add, size=1.0):
        """size: how many cells across it is."""
        nonlocal first
        rows[name] = [first, len(frames), fps, loop, 1]
        for fr in frames:
            fr = np.asarray(fr).astype(np.float32)
            a = fr[..., 3:] / 255.0
            out = np.concatenate([fr[..., :3] * a, fr[..., 3:] * (0.0 if add else 1.0)], 2)
            n = fr.shape[0]
            pixels.append(np.clip(out, 0, 255).astype(np.uint8).reshape(-1, 4))
            boxes.append((-n / 2, -n / 2, n / 2, n / 2))
            first += 1

    for name, size in EFFECTS.items():
        frames, info = effects.make(name, size)
        frames = [np.asarray(f) for f in frames]
        if frames[0].shape[0] != size:  # (as near as they come)
            k = frames[0].shape[0] / size
            at = np.minimum((np.arange(size) * k).astype(int), frames[0].shape[0] - 1)
            frames = [f[at][:, at] for f in frames]
        put(name, frames, info["fps"], bool(info["loop"]), info["blend"] == "additive")
    n = 64
    y, x = (np.mgrid[0:n, 0:n] + 0.5) / n * 2 - 1
    d = np.hypot(x, y)
    white = np.full((n, n, 3), 255.0)
    dot = np.concatenate([white, np.clip(1 - d, 0, 1)[..., None]**2 * 255], 2)
    put("glow", [dot], 1, True, True)
    ring = np.clip(1 - np.abs(d - 0.9) / 0.09, 0, 1)
    put("ring", [np.concatenate([white, ring[..., None] * 255], 2)], 1, True, False)
    y2, x2 = (np.mgrid[0:192, 0:192] + 0.5) / 96 - 1
    hoop = np.clip(1.6 - np.abs(np.hypot(x2, y2) - 0.96) / 0.014, 0, 1)
    put("hoop", [np.concatenate([np.full((192, 192, 3), 255.0), hoop[..., None] * 255], 2)], 1, True, False)
    put("disc", [np.concatenate([white, (np.clip((1 - d) * 12, 0, 1) * 255)[..., None]], 2)], 1, True, False)
    put("plain", [np.full((8, 8, 4), 255.0)], 1, True, False)
    line = np.clip(1 - np.abs(y), 0, 1)**1.5
    put("line", [np.concatenate([white, line[..., None] * 255], 2)], 1, True, True)
    pixels = np.concatenate(pixels)
    return dict(rows=rows, boxes=np.array(boxes, np.float32), pixels=pixels, mask=np.zeros(len(pixels), np.uint8),
                ppc=ppc)


# ------------------------------------------------------------------------------------------------------- drawing them

_BATCH_VS = """#version 300 es
layout(location = 0) in vec2 at;
layout(location = 1) in vec3 uv;
layout(location = 2) in vec4 team;      // its colour, and how much of the picture shows
layout(location = 3) in vec4 tint;      // times this, and this much white over it
uniform vec4 view;                      // the middle of the screen, and how much of it a cell is
out vec3 v_uv;
out vec4 v_team;
out vec4 v_tint;
void main() {
    v_uv = uv;
    v_team = team;
    v_tint = tint;
    gl_Position = vec4((at.x - view.x) * view.z, (view.y - at.y) * view.w, 0.0, 1.0);
}
"""
_BATCH_FS = """#version 300 es
precision mediump float;
precision mediump sampler2DArray;
in highp vec3 v_uv;
in vec4 v_team;
in vec4 v_tint;
uniform sampler2DArray pages;
uniform sampler2DArray masks;
out vec4 frag;
void main() {
    vec4 c = texture(pages, v_uv);
    float own = texture(masks, v_uv).r;
    c.rgb = mix(c.rgb, c.rgb * v_team.rgb * 1.12, own) * v_tint.rgb;
    c.rgb = mix(c.rgb, vec3(c.a), v_tint.a);
    frag = c * v_team.a;
}
"""
MOST = 6000


class Batch:
    """Sprites for one drawing, in the order they're put in. Places are in cells across, down a flat picture."""

    def __init__(self, art):
        self.art = art
        self.shader = scene.Shader(_BATCH_VS, _BATCH_FS)
        self.vao, self.vbo, ebo = g.glGenVertexArrays(1), g.glGenBuffers(1), g.glGenBuffers(1)
        g.glBindVertexArray(self.vao)
        g.glBindBuffer(g.GL_ARRAY_BUFFER, self.vbo)
        for loc, (size, at) in enumerate(((2, 0), (3, 8), (4, 20), (4, 36))):
            g.glEnableVertexAttribArray(loc)
            g.glVertexAttribPointer(loc, size, g.GL_FLOAT, g.GL_FALSE, 52, at)
        quads = np.arange(MOST, dtype=np.uint16)[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3], np.uint16)
        g.glBindBuffer(g.GL_ELEMENT_ARRAY_BUFFER, ebo)
        g.glBufferData(g.GL_ELEMENT_ARRAY_BUFFER, quads.astype(np.uint16).ravel(), g.GL_STATIC_DRAW)
        g.glBindVertexArray(0)
        self.rows, self.lines = [], []

    def sprite(self, n, x, y, team=(1.0, 1.0, 1.0), alpha=1.0, light=1.0, flash=0.0, scale=1.0, tint=None):
        """Picture n standing at x, y. light: how bright (fog); flash: how white; tint: a colour in place of light."""
        r, gr, b = tint or (light, light, light)
        self.rows.append((n, x, y, scale, scale, *team, alpha, r, gr, b, flash))

    def stretched(self, n, x, y, w, h, tint=(1.0, 1.0, 1.0), alpha=1.0):
        """One of the effects made w by h cells, with its middle at x, y."""
        k = self.art.boxes[n]
        self.rows.append((n, x, y, w / (k[2] - k[0]), h / (k[3] - k[1]), 1.0, 1.0, 1.0, alpha, *tint, 0.0))

    def beam(self, n, x0, y0, x1, y1, wide, tint=(1.0, 1.0, 1.0), alpha=1.0):
        """A picture laid along a line, wide across it: drawn after everything else."""
        self.lines.append((n, x0, y0, x1, y1, wide, *tint, alpha))

    def draw(self, view):
        """Draws them, and forgets them. view: (x, y of the middle of the screen, how much of it a cell is across, and
        down)."""
        parts = []
        if self.rows:
            r = np.array(self.rows, np.float32)
            n = r[:, 0].astype(int)
            box, uv = self.art.boxes[n], self.art.uvs[n]
            x0, x1 = r[:, 1] + box[:, 0] * r[:, 3], r[:, 1] + box[:, 2] * r[:, 3]
            y0, y1 = r[:, 2] + box[:, 1] * r[:, 4], r[:, 2] + box[:, 3] * r[:, 4]
            v = np.empty((len(r), 4, 13), np.float32)
            v[:, :, 0] = np.stack([x0, x1, x1, x0], 1)
            v[:, :, 1] = np.stack([y0, y0, y1, y1], 1)
            v[:, :, 2] = uv[:, [0, 2, 2, 0]]
            v[:, :, 3] = uv[:, [1, 1, 3, 3]]
            v[:, :, 4] = uv[:, 4:5]
            v[:, :, 5:] = r[:, None, 5:]
            parts.append(v)
        if self.lines:
            r = np.array(self.lines, np.float32)
            uv = self.art.uvs[r[:, 0].astype(int)]
            d = r[:, 3:5] - r[:, 1:3]
            long = np.maximum(np.sqrt((d**2).sum(1, keepdims=True)), 1e-6)
            side = np.stack([-d[:, 1], d[:, 0]], 1) / long * r[:, 5:6] / 2
            v = np.ones((len(r), 4, 13), np.float32)
            for k, (end, s) in enumerate(((1, -1), (3, -1), (3, 1), (1, 1))):
                v[:, k, :2] = r[:, end:end + 2] + side * s
            v[:, :, 2] = uv[:, [0, 2, 2, 0]]
            v[:, :, 3] = uv[:, [1, 1, 3, 3]]
            v[:, :, 4] = uv[:, 4:5]
            v[:, :, 8] = r[:, 9:10]
            v[:, :, 9:12] = r[:, None, 6:9]
            v[:, :, 12] = 0.0
            parts.append(v)
        self.rows, self.lines = [], []
        if not parts:
            return 0
        v = np.concatenate(parts)
        s = self.shader.use()
        s.set("view", tuple(float(q) for q in view))
        s.set("pages", 0)
        s.set("masks", 1)
        for unit, tex in ((1, self.art.masks), (0, self.art.pages)):
            g.glActiveTexture(g.GL_TEXTURE0 + unit)
            g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, tex)
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_CULL_FACE)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glBindVertexArray(self.vao)
        g.glBindBuffer(g.GL_ARRAY_BUFFER, self.vbo)
        for k in range(0, len(v), MOST):
            some = np.ascontiguousarray(v[k:k + MOST])
            g.glBufferData(g.GL_ARRAY_BUFFER, some, g.GL_DYNAMIC_DRAW)
            g.glDrawElements(g.GL_TRIANGLES, 6 * len(some), g.GL_UNSIGNED_SHORT, 0)
        g.glBindVertexArray(0)
        g.glDisable(g.GL_BLEND)
        g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, 0)
        return len(v)
