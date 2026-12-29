"""Whether the hub's house can be seen out of: from everywhere somebody can stand, every way they can look."""
import math

import numpy as np
from procibattle.hifi.geo import Solid, place

from andopy_gui import scene
from andopy_gui.gl import gles as g
from andopy_gui.hub import house

N, FAR = 192, 80.0
VS = """#version 300 es
in vec3 a_position; uniform mat4 m; void main() { gl_Position = m * vec4(a_position, 1.0); }"""
FS = """#version 300 es
precision mediump float; out vec4 c; void main() { c = vec4(0.0, 1.0, 0.0, 1.0); }"""


def _mesh(solid):
    a = solid.arrays()
    return scene.Mesh(a["pos"], None, None, None, a["idx"].ravel())


def pictures(h):
    """What's drawn in the house besides its parts: behind the portals, the armoury's mist and the mirror."""
    s, (w, top), t = Solid(), house.PORTAL, np.radians(np.linspace(-84.0, 84.0, 17))

    def add(q, m):
        s.quads([[(m @ (*p, 1.0))[:3] for p in q]], house.OAK)
    for arch in (*h.arches, h.here, h.new):
        row = [(math.sin(a) * 0.795, 0.06 - math.cos(a) * 0.95) for a in t]
        for (x0, z0), (x1, z1) in zip(row, row[1:]):
            add([(x0, -0.02, z0), (x1, -0.02, z1), (x1, top + 0.03, z1), (x0, top + 0.03, z0)], arch.matrix)
        add([(-0.79, 0.012, -0.9), (0.79, 0.012, -0.9), (0.79, 0.012, 0.1), (-0.79, 0.012, 0.1)], arch.matrix)
    w, top = house.DOOR
    add([(-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, top, 0), (-w / 2, top, 0)], h.mist.matrix)
    w, top = house.MIRROR
    s.box((0.02, top + 0.1, w + 0.02), house.OAK, 0, (house.GLASS - 0.05, 0.12 + top / 2, 0))
    return s


def spots(h, step):
    """Where eyes can be: (x, y, z), a step apart, over all its floors."""
    out = []
    for kind, *q in h._areas:
        x0, x1, z0, z1 = (-house.R, house.R, -house.R, house.R) if kind == "round" else q
        out += [(x, 1.6, z) for x in np.arange(x0, x1 + 1e-6, step) for z in np.arange(z0, z1 + 1e-6, step)
                if h.inside(x, z)]
    return out + h.fun.spots(step * 1.6)


def look(h, step=0.9):
    """[(eye, way, how many of the picture's N * N pixels are of nothing)], for those where there are any."""
    meshes = [_mesh(s) for s in (*h.parts.values(), h.dome, pictures(h))]
    shader, target, out = scene.Shader(VS, FS), scene.RenderTarget(N, N), []
    p = np.zeros((4, 4))
    p[0, 0] = p[1, 1] = 1.0
    p[2, 2], p[2, 3], p[3, 2] = -(FAR + 0.02) / (FAR - 0.02), -2 * FAR * 0.02 / (FAR - 0.02), -1.0
    for eye in spots(h, step):
        for yaw, pitch in ((0, 0), (90, 0), (180, 0), (270, 0), (0, 90), (0, -90)):
            with target:
                g.glClearColor(1, 0, 0, 1)
                g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
                g.glEnable(g.GL_DEPTH_TEST)
                g.glDisable(g.GL_CULL_FACE)
                shader.use().set("m", (p @ np.linalg.inv(place(eye, yaw, pitch))).astype(np.float32))
                for m in meshes:
                    m.draw()
                n = int((target.read_pixels()[..., 0] > 128).sum())
            if n:
                out.append((tuple(round(float(q), 1) for q in eye), (yaw, pitch), n))
    target.delete()
    return out
