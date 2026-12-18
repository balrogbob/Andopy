"""Tests andopy_texel's native half (andopy_texel.c, built here with the system's C compiler): the face table
Python and C share, OKLab posterizing, quads from synthetic probe buffers (positions from depth, edge masks,
outlines, culling) and BVH ray casts, against numpy.

Run: python tests/texel/test_texel.py  (exits nonzero on failure; needs numpy)
"""
import os
import subprocess
import sys
import tempfile
import time
import traceback

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CPP = os.path.join(ROOT, "app", "src", "main", "cpp")
OUT = tempfile.mkdtemp(prefix="andopy-texel-")
LIB = os.path.join(OUT, "libandopy_voxel.so")

subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", "-Werror",
                "-fvisibility=hidden", "-I" + CPP, os.path.join(CPP, "andopy_texel.c"), "-o", LIB, "-lm"], check=True)
os.environ["ANDOPY_VOXEL_LIB"] = LIB
sys.path.insert(0, os.path.join(ROOT, "app", "src", "main", "python"))

import andopy_texel as tx  # noqa: E402

failures = []


def check(name, cond, detail=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, detail)


def test_faces():
    check("library loads", tx.available())
    native = tx.native_faces()
    check("Python's face table is C's", np.allclose(native, np.array(tx.FACES, np.float32)))
    for f, (F, R, U) in enumerate(native):
        check(f"face {f}: R = F x U", np.allclose(np.cross(F, U), R))
        v = tx.face_view(f, (1, 2, 3))
        check(f"face {f}: the view looks along F",
              np.allclose(v[2, :3], -F) and np.allclose(v @ [1, 2, 3, 1], [0, 0, 0, 1]))
    dirs = native[:, 0]
    check("six different directions", len({tuple(d) for d in dirs}) == 6 and np.allclose(dirs.sum(0), 0))


def test_posterize():
    rng = np.random.default_rng(1)
    c = rng.random((500, 3)).astype(np.float32)
    p = tx.posterize(c, 8)
    check("posterize keeps colours in range", p.min() >= 0 and p.max() <= 1)
    check("posterize keeps the shape", p.shape == c.shape)
    grey = np.linspace(0, 1, 200, dtype=np.float32)[:, None].repeat(3, 1)
    q = tx.posterize(grey, 8)
    check("8 bands make few greys", len(np.unique(np.round(q[:, 1], 3))) <= 10, len(np.unique(np.round(q[:, 1], 3))))
    check("no bands leaves colours alone", np.allclose(tx.posterize(c, 0), c, atol=1e-6))
    mid = np.array([[0.5, 0.5, 0.5]], np.float32)
    lo, hi = tx.posterize(mid, 16, -1)[0], tx.posterize(mid, 16, 1)[0]
    base = tx.posterize(mid, 16)[0]
    check("a negative shift darkens, a positive one lightens", lo.sum() < base.sum() < hi.sum(), (lo, base, hi))


def probe_buffers(n, depth_fn, id_fn, normal=(0.0, 1.0, 0.0), colour=(128, 160, 96)):
    """Synthetic glReadPixels bytes of a probe: depth_fn(f, x, y) in 0..1 (None: sky), id_fn(f, x, y)."""
    w = 6 * n
    col = np.zeros((n, w, 4), np.uint8)
    geo = np.zeros((n, w, 4), np.uint8)
    nrm = np.zeros((n, w, 4), np.uint8)
    a = np.asarray(normal, np.float64)
    a = a / np.abs(a).sum()
    e = a[:2] if a[2] >= 0 else (1 - np.abs(a[[1, 0]])) * np.where(a[:2] >= 0, 1, -1)
    q = np.round((e * 0.5 + 0.5) * 65535).astype(int)
    for f in range(6):
        for y in range(n):
            for x in range(n):
                d = depth_fn(f, x, y)
                if d is None:
                    continue
                v = int(round(d * 16777215))
                geo[y, f * n + x] = (v >> 16, (v >> 8) & 255, v & 255, id_fn(f, x, y))
                col[y, f * n + x] = (*colour, 255)
                nrm[y, f * n + x] = (q[0] >> 8, q[0] & 255, q[1] >> 8, q[1] & 255)
    return col.tobytes(), geo.tobytes(), nrm.tobytes()


def test_splat_floor():
    """A floor at y = -2 below a probe at the origin: every quad's corners lie on the floor."""
    n, near, far = 16, 0.05, 40.0
    F = tx.native_faces()

    def depth(f, x, y):
        u, v = (x + 0.5) / n, (y + 0.5) / n
        d = F[f, 0] + (2 * u - 1) * F[f, 1] + (2 * v - 1) * F[f, 2]
        if d[1] >= -1e-6:
            return None
        t = -2.0 / d[1]               # the ray o + d t meets y = -2; Chebyshev depth is t (d . F = 1)
        return None if t > far else (t - near) / (far - near)

    bufs = probe_buffers(n, depth, lambda f, x, y: 7)
    quads = tx.splat(n, *bufs, origin=(0, 0, 0), near=near, far=far, bands=0, outlines=False)
    check("floor quads made", len(quads) > n * n, len(quads))
    check("every quad reaches the floor", np.all(quads[:, :, 1].min(1) <= -2.0 + 1e-3)
          and np.all(quads[:, :, 1].max(1) >= -2.0 - 1e-3))
    rgba = quads[:, :, 3].copy().view(np.uint8)          # (quads, 16): RGBA of each corner
    check("colour and object id carried in the fourth float", tuple(rgba[0, :4]) == (128, 160, 96, 7), rgba[0, :4])
    face3 = tx.splat(n, *bufs, origin=(0, 0, 0), near=near, far=far, bands=0, outlines=False, faces=1 << 3)
    check("only the downward face when asked", len(face3) == n * n, len(face3))
    check("the downward face's corners lie on the floor", np.allclose(face3[:, :, 1], -2.0, atol=1e-4))
    shifted = tx.splat(n, *bufs, origin=(5, 1, -3), near=near, far=far, bands=0, outlines=False, faces=1 << 3)
    check("quads follow the origin", np.allclose(shifted[:, :, :3] - face3[:, :, :3], [5, 1, -3], atol=1e-4))
    # neighbours on one surface: quads barely grow past their texel; a lone texel grows by the expansion
    q = face3.reshape(n, n, 4, 4)[n // 2, n // 2, :, :3]
    width = np.linalg.norm(q[1] - q[0])
    texel = 2.0 * 2.0 / n                         # the down face spans 4 m at 2 m: n texels
    check("same-surface quads stay snug", texel * 1.0 < width < texel * 1.3, (width, texel))


def test_splat_edges_and_cull():
    n = 12

    def depth(f, x, y):            # face 4 only: a near box (id 2) in the middle of a far wall (id 1)
        if f != 4:
            return None
        inner = 4 <= x < 8 and 4 <= y < 8
        return 0.1 if inner else 0.5

    ids = lambda f, x, y: 2 if (4 <= x < 8 and 4 <= y < 8) else 1   # noqa: E731
    bufs = probe_buffers(n, depth, ids, normal=(0, 0, -1), colour=(150, 150, 150))
    plain = tx.splat(n, *bufs, origin=(0, 0, 0), near=0.1, far=10, bands=32, outlines=False)
    lined = tx.splat(n, *bufs, origin=(0, 0, 0), near=0.1, far=10, bands=32, outlines=True)
    check("one quad a texel", len(plain) == len(lined) == n * n, (len(plain), len(lined)))
    lum = lambda q: q[:, 0, 3].copy().view(np.uint8).reshape(-1, 4)[:, :3].astype(int).sum(1)  # noqa: E731
    darker = int((lum(lined) < lum(plain)).sum())
    check("the near box's rim is outlined", 8 <= darker <= 16, darker)
    # the box's border texels grow past the jump in depth; inner ones stay snug
    grid = plain.reshape(n, n, 4, 4)
    edge = np.linalg.norm(grid[4, 4, 1, :3] - grid[4, 4, 0, :3])
    inner = np.linalg.norm(grid[5, 5, 1, :3] - grid[5, 5, 0, :3])
    check("quads grow at depth jumps", edge > inner * 1.2, (edge, inner))
    # against the sky (nothing behind) a quad stays snug: it doesn't spill a texel of colour into the sky
    sky = probe_buffers(n, lambda f, x, y: (0.1 if 4 <= x < 8 and 4 <= y < 8 else None) if f == 4 else None,
                        lambda f, x, y: 2, normal=(0, 0, -1))
    lone = tx.splat(n, *sky, origin=(0, 0, 0), near=0.1, far=10, bands=0, outlines=False).reshape(4, 4, 4, 4)
    rim = np.linalg.norm(lone[0, 0, 1, :3] - lone[0, 0, 0, :3])
    mid = np.linalg.norm(lone[1, 1, 1, :3] - lone[1, 1, 0, :3])
    check("quads stay snug against the sky", abs(rim - mid) < mid * 0.05, (rim, mid))
    # culling to a camera looking away keeps nothing; looking at it keeps everything
    proj = perspective(60, 0.1, 100)
    at = proj @ look_at((0, 0, 0), (0, 0, 5))
    away = proj @ look_at((0, 0, 0), (0, 0, -5))
    kept = tx.splat(n, *bufs, origin=(0, 0, 0), near=0.1, far=10, clip=at, outlines=False)
    gone = tx.splat(n, *bufs, origin=(0, 0, 0), near=0.1, far=10, clip=away, outlines=False)
    check("culling keeps what's in view", n * n // 4 < len(kept) < n * n, len(kept))
    check("culling drops what's behind", len(gone) == 0, len(gone))


def perspective(fovy, near, far):
    f = 1 / np.tan(np.radians(fovy) / 2)
    return np.array([[f, 0, 0, 0], [0, f, 0, 0], [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)],
                     [0, 0, -1, 0]], np.float32)


def look_at(eye, target, up=(0, 1, 0)):
    eye = np.asarray(eye, np.float32)
    f = np.asarray(target, np.float32) - eye
    f /= np.linalg.norm(f)
    s = np.cross(f, up)
    s /= np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.identity(4, dtype=np.float32)
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def boxes(count, rng):
    tris = []
    for _ in range(count):
        c = rng.uniform(-20, 20, 3)
        s = rng.uniform(0.3, 2.0, 3)
        lo, hi = c - s, c + s
        v = np.array([[lo[0], lo[1], lo[2]], [hi[0], lo[1], lo[2]], [hi[0], hi[1], lo[2]], [lo[0], hi[1], lo[2]],
                      [lo[0], lo[1], hi[2]], [hi[0], lo[1], hi[2]], [hi[0], hi[1], hi[2]], [lo[0], hi[1], hi[2]]])
        for a, b, c2, d in ((0, 1, 2, 3), (5, 4, 7, 6), (4, 0, 3, 7), (1, 5, 6, 2), (3, 2, 6, 7), (4, 5, 1, 0)):
            tris += [[v[a], v[b], v[c2]], [v[a], v[c2], v[d]]]
    return np.array(tris, np.float32)


def brute(tris, o, d):
    """Nearest hit by Moller-Trumbore over every triangle, in numpy."""
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    e1, e2 = b - a, c - a
    p = np.cross(d, e2)
    det = (e1 * p).sum(1)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
    s = o - a
    u = (s * p).sum(1) * inv
    q = np.cross(s, e1)
    v = (q * d).sum(1) * inv
    t = (e2 * q).sum(1) * inv
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-6)
    return float(t[hit].min()) if hit.any() else -1.0


def test_bvh():
    rng = np.random.default_rng(4)
    tris = boxes(200, rng)
    bvh = tx.Bvh(tris)
    check("bvh has nodes", 1 < bvh.nodes < 2 * len(tris), bvh.nodes)
    o = rng.uniform(-25, 25, (400, 3)).astype(np.float32)
    d = rng.normal(size=(400, 3)).astype(np.float32)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    t, tri, nrm = bvh.rays(o, d)
    want = np.array([brute(tris, o[i], d[i]) for i in range(len(o))])
    hit = want >= 0
    check("some rays hit", 20 < hit.sum() < 400, hit.sum())
    check("hits and misses match brute force", np.array_equal(t >= 0, hit))
    check("hit distances match", np.allclose(t[hit], want[hit], atol=1e-3), np.abs(t[hit] - want[hit]).max())
    check("hit normals face the ray", np.all((nrm[hit] * d[hit]).sum(1) <= 1e-5))
    check("triangle ids given", np.all(tri[hit] >= 0) and np.all(tri[~hit] == -1))
    any_t, _, _ = bvh.rays(o, d, any=True)
    check("any-hit agrees on what hits", np.array_equal(any_t >= 0, hit))
    floor = np.array([[[-50, 0, -50], [50, 0, -50], [50, 0, 50]],
                      [[-50, 0, -50], [50, 0, 50], [-50, 0, 50]]], np.float32)
    g = tx.Bvh(floor)
    check("ground height", abs(g.ground(10, 10) - 0.0) < 1e-4, g.ground(10, 10))
    check("blocked by the floor", g.blocked((0, 1, 0), (0, -1, 0)) and not g.blocked((0, 1, 0), (5, 1, 5)))
    check("an empty bvh hits nothing", tx.Bvh(np.zeros((0, 3, 3))).ray((0, 0, 0), (0, -1, 0)) == (None, None))
    t0 = time.perf_counter()
    big = tx.Bvh(boxes(3000, rng))
    o = rng.uniform(-25, 25, (20000, 3)).astype(np.float32)
    d = rng.normal(size=(20000, 3)).astype(np.float32)
    big.rays(o, d)
    took = time.perf_counter() - t0
    print(f"36k triangles: build and 20k rays in {took * 1000:.0f} ms")
    check("fast enough", took < 5.0, took)


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
            except Exception:
                traceback.print_exc()
                failures.append(name)
    if failures:
        print("FAILED:", failures)
        sys.exit(1)
    print("all texel tests passed")


if __name__ == "__main__":
    main()
