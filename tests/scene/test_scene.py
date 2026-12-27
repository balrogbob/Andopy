"""Tests andopy_gui.scene (3D on OpenGL ES) offscreen on Mesa: math, meshes, the default shader,
textures, OBJ loading, render targets and the orbit camera.

Run: python tests/scene/test_scene.py  (exits nonzero on failure; needs numpy, libegl-dev, Mesa)
"""
import math
import os
import subprocess
import sys
import tempfile
import traceback

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = tempfile.mkdtemp(prefix="andopy-scene-")
LIB = os.path.join(OUT, "libandopy_gl.so")
subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O1",
                os.path.join(ROOT, "app", "src", "main", "cpp", "andopy_gl.c"), "-o", LIB, "-lEGL", "-lpthread"],
               check=True)
os.environ["ANDOPY_GL_LIB"] = LIB
os.environ.setdefault("EGL_PLATFORM", "surfaceless")
sys.path.insert(0, os.path.join(ROOT, "app", "src", "main", "python"))

from andopy_gui import gl, scene  # noqa: E402
from andopy_gui.gl import gles as g  # noqa: E402

failures = []


def check(name, cond):
    if not cond:
        failures.append(name)
        print("FAIL", name)


def near(a, b, tol=0.02):
    return np.allclose(np.asarray(a, dtype=float), np.asarray(b, dtype=float), atol=tol)


def px(rgba, x, y):
    return tuple(int(c) for c in rgba[y, x])


def test_math():
    p = np.array([1, 0, 0, 1], dtype=np.float32)
    check("rotate_z 90", near(scene.rotate_z(90) @ p, [0, 1, 0, 1]))
    check("rotate_y 90", near(scene.rotate_y(90) @ p, [0, 0, -1, 1]))
    check("translate", near(scene.translate(1, 2, 3) @ p, [2, 2, 3, 1]))
    check("scale", near(scene.scale(2) @ p, [2, 0, 0, 1]))
    v = scene.look_at((0, 0, 5), (0, 0, 0))
    check("look_at moves the world", near(v @ np.array([0, 0, 0, 1]), [0, 0, -5, 1]))
    pr = scene.perspective(90, 1, 1, 10)
    clip = pr @ np.array([0, 0, -1, 1])
    check("near plane maps to -1", near(clip[2] / clip[3], -1))
    clip = pr @ np.array([0, 0, -10, 1])
    check("far plane maps to 1", near(clip[2] / clip[3], 1))


def test_lit_cube_and_depth():
    view = gl.OffscreenView(128, 128)
    cam = scene.Camera(position=(0, 0, 3))
    with view.frame() as f:
        cube = scene.Mesh.cube()
        scene.clear((0, 0, 0, 1))
        scene.draw(cube, cam, f, color=(1, 0, 0), lit=False)
        # a green plane behind the cube must be hidden where the cube is
        plane = scene.Mesh.plane(4, 4)
        scene.draw(plane, cam, f, model=scene.translate(0, 0, -1) @ scene.rotate_x(90), color=(0, 1, 0), lit=False)
        img = np.frombuffer(view.read_pixels(), np.uint8).reshape(128, 128, 4)
        check("cube in the middle", px(img, 64, 64) == (255, 0, 0, 255))
        check("plane around it", px(img, 10, 64) == (0, 255, 0, 255))
        # lighting: the front face, lit from the front-ish, is darker than full but not black
        scene.clear((0, 0, 0, 1))
        scene.draw(cube, cam, f, color=(1, 1, 1), light_dir=(0, 0, -1), ambient=(0.2, 0.2, 0.2), shininess=0)
        img = np.frombuffer(view.read_pixels(), np.uint8).reshape(128, 128, 4)
        check("lit front face bright", px(img, 64, 64)[0] > 240)
        scene.clear((0, 0, 0, 1))
        scene.draw(cube, cam, f, color=(1, 1, 1), light_dir=(0, 0, 1), ambient=(0.2, 0.2, 0.2), shininess=0)
        img = np.frombuffer(view.read_pixels(), np.uint8).reshape(128, 128, 4)
        check("back-lit face only ambient", 40 < px(img, 64, 64)[0] < 60)
        g.check_error("cube")
        cube.delete()
        plane.delete()
    view.close()


def test_texture_and_vertex_colors():
    view = gl.OffscreenView(64, 64)
    cam = scene.Camera(position=(0, 0, 1))
    with view.frame() as f:
        # a 2x2 texture: top row red/green, bottom row blue/white; a quad filling the view
        tex = scene.Texture(np.array([[[255, 0, 0], [0, 255, 0]], [[0, 0, 255], [255, 255, 255]]], np.uint8),
                            smooth=False, mipmaps=False)
        quad = scene.Mesh([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], uvs=[(0, 0), (1, 0), (1, 1), (0, 1)],
                          indices=[0, 1, 2, 0, 2, 3])
        scene.clear()
        ortho_cam = scene.Camera()
        ortho_cam.view_matrix = scene.identity
        ortho_cam.projection_matrix = lambda aspect: scene.identity()
        scene.draw(quad, ortho_cam, f, texture=tex, lit=False)
        img = np.frombuffer(view.read_pixels(), np.uint8).reshape(64, 64, 4)
        check("texture top-left red", px(img, 8, 8) == (255, 0, 0, 255))
        check("texture top-right green", px(img, 56, 8) == (0, 255, 0, 255))
        check("texture bottom-left blue", px(img, 8, 56) == (0, 0, 255, 255))
        tri = scene.Mesh([(-1, -1, 0), (3, -1, 0), (-1, 3, 0)], colors=[(0, 1, 1)] * 3)
        scene.clear()
        scene.draw(tri, ortho_cam, f, lit=False)
        img = np.frombuffer(view.read_pixels(), np.uint8).reshape(64, 64, 4)
        check("vertex colors", px(img, 32, 32) == (0, 255, 255, 255))
        g.check_error("texture")
    view.close()


def test_obj_and_render_target():
    path = os.path.join(OUT, "tri.obj")
    with open(path, "w") as fobj:
        fobj.write("# a quad\nv -1 -1 0\nv 1 -1 0\nv 1 1 0\nv -1 1 0\nf 1 2 3 4\n")
    data = scene.load_obj(path)
    check("obj triangulated", data["indices"].tolist() == [0, 1, 2, 0, 2, 3])
    check("obj normals computed", near(data["normals"][0], [0, 0, 1]))
    view = gl.OffscreenView(16, 16)
    with view.frame():
        mesh = scene.Mesh.from_obj(path)
        target = scene.RenderTarget(32, 32)
        cam = scene.Camera(position=(0, 0, 1.5), fov=90)
        with target:
            scene.clear((0, 0, 0, 1))
            scene.draw(mesh, cam, target, color=(1, 1, 0), lit=False)
        img = target.read_pixels()
        check("render target drawn", px(img, 16, 16) == (255, 255, 0, 255) and px(img, 0, 0) == (0, 0, 0, 255))
        was = g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING)
        with target:                                 # looked at while drawn into, then back to the view
            inside = target.read_pixels()
            check("render target read while drawn into", g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING) == target.fbo
                  and np.array_equal(inside, img))
        check("render target gives the view back", g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING) == was != target.fbo)
        sphere = scene.Mesh.sphere()
        check("sphere has normals", sphere.has_normals and sphere.count > 100)
        g.check_error("obj")
    view.close()


def test_orbit_camera():
    cam = scene.OrbitCamera(distance=5, yaw=0, pitch=0)
    check("orbit start", near(cam.position, [0, 0, 5]))
    cam.orbit(90, 0)
    cam.view_matrix()
    check("orbit yaw", near(cam.position, [5, 0, 0], 0.05))
    cam.zoom(0.5)
    cam.view_matrix()
    check("zoom", math.isclose(float(np.linalg.norm(cam.position)), 2.5, rel_tol=1e-3))

    from andopy_gui.touch import Finger
    a, b = Finger(0, 0, 0, 0.0), Finger(1, 100, 0, 0.0)
    cam.finger_down(a)
    cam.finger_down(b)
    b._px, b.x = b.x, 200
    cam.finger_move(b)
    check("pinch zooms in when fingers spread", cam.distance < 2.5)


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        try:
            t()
            print("ok", t.__name__)
        except Exception:
            failures.append(t.__name__)
            traceback.print_exc()
    if failures:
        print(f"{len(failures)} failure(s)")
        sys.exit(1)
    print("all scene tests passed")


if __name__ == "__main__":
    main()
