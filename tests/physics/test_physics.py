"""Tests andopy_gui.physics (rigid bodies in andopy_phys.c) against the library, built here with the system's C
compiler: falls, stacks, friction, bounces, joints, switches, meshes, rays, hands that carry and throw, and speed.

Run: python tests/physics/test_physics.py [test names]  (exits nonzero on failure; needs numpy)
"""
import math
import os
import subprocess
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CPP = os.path.join(ROOT, "app", "src", "main", "cpp")
LIB = os.path.join(tempfile.mkdtemp(prefix="andopy-phys-"), "libandopy_voxel.so")

subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O2", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                "-fvisibility=hidden", os.path.join(CPP, "andopy_phys.c"), "-o", LIB, "-lm"], check=True)
os.environ["ANDOPY_VOXEL_LIB"] = LIB
sys.path[:0] = [os.path.join(ROOT, "app", "src", "main", "python"), os.path.join(ROOT, "tests")]

import numpy as np  # noqa: E402
import parts  # noqa: E402
from andopy_gui import physics as P  # noqa: E402

DT = 1 / 60
failures = []


def check(name, cond, detail=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, detail)


def near(a, b, tol=1e-3):
    return np.allclose(np.asarray(a, float), np.asarray(b, float), atol=tol)


def go(w, seconds, each=None):
    for k in range(round(seconds / DT)):
        if each is not None:
            each(k * DT)
        w.step(DT)


def floor(**kw):
    w = P.World()
    w.fixed(P.Floor(), **kw)
    return w


SHAPES = {"ball": P.Ball(0.2), "box": P.Box((0.4, 0.4, 0.4)), "rod": P.Rod((-0.3, 0, 0), (0.3, 0, 0), 0.2),
          "can": P.Can(0.2, 0.4), "solid": P.Solid([(x, y, z) for x in (-0.2, 0.2) for y in (-0.2, 0.2)
                                                    for z in (-0.2, 0.2)])}


def grid(n=8, size=8.0, height=None):
    a = np.linspace(-size / 2, size / 2, n + 1)
    x, z = np.meshgrid(a, a, indexing="ij")
    y = np.zeros_like(x) if height is None else height(x, z)
    p = np.stack([x, y, z], -1).reshape(-1, 3)
    t = []
    for i in range(n):
        for j in range(n):
            k = i * (n + 1) + j
            t += [(k, k + 1, k + n + 1), (k + 1, k + n + 2, k + n + 1)]
    return P.Mesh(p, t)


def test_falling():
    w = P.World()
    b = w.free(P.Ball(0.1), at=(0, 0, 0), slow=0.0)
    go(w, 1.0)
    check("a fall", near(b.p, (0, -9.81 / 2, 0), 0.03) and near(b.speed, (0, -9.81, 0), 1e-3), b.p)
    w.gravity = (0, 0, 0)
    b.put((0, 0, 0), (1, 2, 3), (0, 2, 0))
    go(w, 1.0)
    check("and with none", near(b.p, (1, 2, 3), 0.01), b.p)
    w.close()


def test_resting():
    """Everything, on every kind of floor, comes to lie on it and falls asleep."""
    floors = {"floor": P.Floor(), "box": P.Box((8, 1, 8), (0, -0.5, 0)), "mesh": grid()}
    for f, ground in floors.items():
        for name, s in SHAPES.items():
            w = P.World()
            w.fixed(ground)
            b = w.free(s, at=(0.3, 0.5, 0.2), mass=3)
            go(w, 4)
            check(f"a {name} on a {f} lies on it", abs(b.p[1] - 0.2) < 0.006, b.p)
            check(f"a {name} on a {f} is still", b.asleep, (b.speed, b.turning))
            check(f"a {name} on a {f} hasn't gone off", np.hypot(b.p[0] - 0.3, b.p[2] - 0.2) < 0.02, b.p)
            w.close()


def test_mass():
    w = P.World((0, 0, 0))
    b = w.free([P.Box((0.2, 1, 0.2)), P.Box((0.6, 0.2, 0.2), (0.4, 0.4, 0))], mass=4)      # a hammer
    b.knock((0, 0, 4))                                   # at its middle of mass: it doesn't turn
    go(w, 0.5)
    check("a push through the middle", near(b.speed, (0, 0, 1), 0.03) and near(b.turning, (0, 0, 0)), b.turning)
    ball, rod = w.free(P.Ball(0.5), at=(0, 9, 0), mass=2), w.free(P.Rod((0, -0.5, 0), (0, 0.5, 0), 0.1), (0, 5, 0), 1)
    ball.knock((0, 0, 1), (0.5, 9, 0))
    check("a ball's hardness to turn", near(ball.turning[1], -0.5 / (0.4 * 2 * 0.25), 0.1),
          ball.turning)
    rod.knock((0, 0, 1), (0, 5.5, 0))
    check("a rod's turns more across than round", 3 < abs(rod.turning[0]) < 8, rod.turning)
    w.close()


def test_friction_and_slopes():
    for deg, mu, slides in ((20, 0.6, False), (40, 0.5, True)):
        a = math.radians(deg)
        w = P.World()
        w.fixed(P.Floor(0, (math.sin(a), math.cos(a), 0)), friction=mu)
        m = np.eye(4)
        m[:3, :3] = [[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]]
        m[:3, 3] = np.array([math.sin(a), math.cos(a), 0]) * 0.2
        b = w.free(P.Box((0.6, 0.4, 0.6)), m, 5, friction=mu)
        go(w, 1.5)
        gone = float(np.linalg.norm(b.p - m[:3, 3]))
        want = 9.81 * (math.sin(a) - mu * math.cos(a)) * 1.5 ** 2 / 2 if slides else 0
        check(f"{deg} degrees", abs(gone - want) < 0.05 + 0.1 * want, (gone, want))
        w.close()


def test_stacks():
    w = floor()
    tower = [w.free(P.Box((0.4, 0.4, 0.4)), (0, 0.2 + 0.4 * k, 0), 4) for k in range(10)]
    wall = [w.free(P.Box((0.5, 0.25, 0.25)), (3 + 0.51 * i + 0.15 * (j % 2), 0.125 + 0.25 * j, 0), 3)
            for j in range(5) for i in range(5)]
    go(w, 5)
    check("ten boxes stand", near(tower[-1].p, (0, 3.8, 0), 0.04), tower[-1].p)
    low = max(abs(b.p[1] - 0.125 - 0.25 * (k // 5)) for k, b in enumerate(wall))
    check("a wall stands", low < 0.02, low)
    check("all asleep", w.step(DT) == 0)
    was = tower[-1].p
    ball = w.free(P.Ball(0.25), (-3, 1.2, 0), 30)
    ball.go((12, 0, 0))
    go(w, 3)
    check("till something's thrown at them", np.linalg.norm(tower[-1].p - was) > 1, tower[-1].p)
    lows = [b.p[1] for b in tower + wall]
    check("and nothing goes through the floor", min(lows) > 0.1, min(lows))
    w.close()


def test_uneven_stack():
    """A heavy thing on light ones doesn't crush them into the floor."""
    w = floor()
    a, b = w.free(P.Box((0.3, 0.3, 0.3)), (0, 0.15, 0), 1), w.free(P.Box((0.6, 0.6, 0.6)), (0, 0.6, 0), 40)
    go(w, 4)
    check("forty times as heavy", abs(a.p[1] - 0.15) < 0.02 and abs(b.p[1] - 0.6) < 0.03, (a.p, b.p))
    w.close()


def test_bounce():
    for e in (0.0, 0.8):
        w = floor(bounce=0.0)
        b = w.free(P.Ball(0.1), (0, 1.1, 0), 1, bounce=e)
        top, low = [0.0], [9.0]

        def each(_):
            low[0] = min(low[0], b.p[1])
            if low[0] < 0.13 and b.speed[1] > 0:
                top[0] = max(top[0], b.p[1] - 0.1)
        go(w, 1.4, each)
        check(f"a bounce of {e}", abs(top[0] - e * e) < 0.08, top)
        w.close()


def test_fast_things():
    """A thrown thing doesn't go through a wall, however fast and thin."""
    wall = P.Mesh([(3, 0, -4), (3, 5, -4), (3, 5, 4), (3, 0, 4)], [(0, 1, 2), (0, 2, 3)])
    for name, thing in (("mesh", wall), ("box", P.Box((0.04, 5, 8), (3, 2.5, 0)))):
        for s, shape in SHAPES.items():
            for v in (8, 25, 60):
                w = P.World()
                w.fixed(thing)
                b = w.free(shape, (0, 2, 0), 0.5)
                b.go((v, 0, 0), (3, 5, 1))
                go(w, 0.6)
                check(f"a {s} at {v} m/s and a wall ({name})", b.p[0] < 3, b.p)
                w.close()


def test_mesh_ground():
    w = P.World()
    w.fixed(grid(24, 24, lambda x, z: 0.4 * np.sin(x * 0.7) * np.cos(z * 0.6)))
    rng = np.random.default_rng(3)
    all_ = [w.free(s, (*rng.uniform(-6, 6, 1), 2, *rng.uniform(-6, 6, 1)), 2) for s in list(SHAPES.values()) * 6]
    go(w, 6)
    for b in all_:
        x, y, z = b.p
        h = 0.4 * math.sin(x * 0.7) * math.cos(z * 0.6)
        check("it lies on the hills", y > h + 0.08 or max(abs(x), abs(z)) > 11.5, (b.shapes, b.p, h))
    # a box sliding over a floor of triangles isn't caught by their edges
    w = P.World()
    w.fixed(grid(16, 16), friction=0.0)
    b = w.free(P.Box((0.5, 0.3, 0.5)), (-5, 0.151, 0.13), 3, friction=0.0, slow=0.0, turn_slow=0.0)
    ball = w.free(P.Ball(0.2), (-5, 0.2, -3.1), 3, friction=0.0, slow=0.0)
    ball.go((4, 0, 0.3))
    b.go((4, 0, 0))
    go(w, 2.4)
    check("so does a ball", ball.speed[0] > 3.95 and abs(ball.p[1] - 0.2) < 0.01, (ball.speed, ball.p))
    check("it slides smoothly", b.speed[0] > 3.9 and abs(b.p[1] - 0.15) < 0.01 and np.abs(b.turning).max() < 0.05,
          (b.speed, b.turning, b.p))
    w.close()


def test_joints():
    w = floor()
    # a door, pushed open as far as it goes
    door = w.free(P.Box((0.9, 2.0, 0.05), (0.45, 0, 0)), (0, 1.05, 0), 25)
    h = w.hinge(None, door, (0, 1.05, 0), (0, 1, 0), ends=(-1.5, 0.0), friction=1.0)
    go(w, 0.5)
    check("a door stays shut", abs(h.value) < 0.01, h.value)
    go(w, 3, lambda t: door.push((0, 0, 60), at=door.matrix[:3, :3] @ (0.85, 0, 0) + door.p) if t < 1.5 else None)
    check("a door opens to its end", abs(h.value + 1.5) < 0.05, h.value)
    check("on its hinge", near(door.p, (0, 1.05, 0), 0.02), door.p)
    # a drawer
    d = w.free(P.Box((0.4, 0.2, 0.5)), (3, 1, 0), 3)
    s = w.slide(None, d, (0, 0, 1), ends=(0, 0.4), friction=5)
    d.knock((0, 0, 9))
    go(w, 1.5)
    check("a drawer slides out to its end", 0.1 < s.value < 0.41 and near(d.p[:2], (3, 1), 0.01), (s.value, d.p))
    check("and says how far", abs(s.share - s.value / 0.4) < 1e-6)
    # a switch: it goes to whichever end is nearer
    lever = w.free(P.Rod((0, 0, 0), (0, 0.1, 0), 0.01), (-2, 1, 0), 0.05)
    sw = w.hinge(None, lever, (-2, 1, 0), (1, 0, 0), ends=(-0.4, 0.4), snap=True, spring=6)
    lever.go(turning=(-1, 0, 0))
    go(w, 0.6)
    check("a switch is off", abs(sw.value + 0.4) < 0.03, sw.value)
    go(w, 0.25, lambda t: lever.push((0, 0, 1.5), at=lever.matrix[:3, :3] @ (0, 0.1, 0) + lever.p))
    go(w, 0.6)
    check("flipped, it's on, and stays", abs(sw.value - 0.4) < 0.03, sw.value)
    # a button: a spring brings it back
    b = w.free(P.Can(0.02, 0.02), (-4, 1, 0), 0.05, weight=0)
    k = w.slide(None, b, (0, 1, 0), ends=(-0.01, 0.0), spring=8, most=20)
    go(w, 0.2, lambda t: b.push((0, -30, 0)))
    down = k.value
    go(w, 0.6)
    check("a button goes in, and comes back", down < -0.008 and abs(k.value) < 0.001, (down, k.value))
    # a chain, and a weld
    last, links = None, []
    for i in range(6):
        c = w.free(P.Rod((0, 0, 0), (0.2, 0, 0), 0.03), (6 + 0.25 * i, 3, 0), 0.5, slow=1.5)
        w.pin(last, c, (6 + 0.25 * i - 0.025, 3, 0))
        links.append(c)
        last = c
    go(w, 6)
    check("a chain hangs", abs(links[-1].p[0] - 5.975) < 0.25 and links[-1].p[1] < 1.9, links[-1].p)
    gaps = [np.linalg.norm(a.matrix[:3, :3] @ (0.225, 0, 0) + a.p - (b.matrix[:3, :3] @ (-0.025, 0, 0) + b.p))
            for a, b in zip(links, links[1:])]
    check("and holds together", max(gaps) < 0.01, gaps)
    x, y = w.free(P.Box((0.2, 0.2, 0.2)), (0, 3, 5), 1), w.free(P.Box((0.2, 0.2, 0.2)), (0.5, 3, 5), 1)
    w.weld(x, y, (0.25, 3, 5))
    go(w, 2)
    check("a weld", abs(np.linalg.norm(x.p - y.p) - 0.5) < 0.01)
    w.close()


def test_moved():
    """A lift takes what's on it up, and a pusher pushes what's before it."""
    w = floor()
    lift = w.moved(P.Box((2, 0.2, 2)), (0, 0.1, 0))
    box = w.free(P.Box((0.4, 0.4, 0.4)), (0, 0.4, 0), 5)
    go(w, 2)
    check("asleep on it", box.asleep)
    go(w, 2, lambda t: lift.go_to((0, 0.1 + t, 0)))
    check("up it goes", abs(box.p[1] - lift.p[1] - 0.3) < 0.02 and box.p[1] > 2, (box.p, lift.p))
    w.close()


def test_what_goes_through_what():
    w = floor(layer=P.THINGS)
    a = w.free(P.Box((0.4, 0.4, 0.4)), (0, 0.2, 0), 1, group=3)
    b = w.free(P.Box((0.4, 0.4, 0.4)), (0.1, 1, 0), 1, group=3)
    ghost = w.free(P.Ball(0.2), (3, 1, 0), 1, hits=P.HAND)
    go(w, 1.5)
    check("a group goes through itself", abs(b.p[1] - 0.2) < 0.02 and abs(a.p[1] - 0.2) < 0.02, (a.p, b.p))
    check("and layers", ghost.p[1] < -2)
    a.remove()
    check("gone", len(w.bodies) == 3)
    w.close()


def test_questions():
    w = floor()
    for k, s in enumerate(SHAPES.values()):
        w.free(s, (k * 2, 0.2, 0), 1).data = k
    w.fixed(grid(4, 2), (0, 5, 0)).data = "roof"
    for k in range(len(SHAPES)):
        got = w.ray((k * 2, 3, 0), (0, -1, 0))
        check("a line down", got is not None and got[0].data == k and abs(got[1] - 2.6) < 1e-6 and
              near(got[3], (0, 1, 0)), (k, got))
        got = w.near((k * 2, 0.5, 0), 0.3)
        check("what's near", got and got[0][0].data == k and abs(got[0][1] - 0.1) < 1e-6 and
              near(got[0][2], (k * 2, 0.4, 0)), (k, got))
    check("the floor", w.ray((1, 1, 0), (0, -1, 0))[1] == 1.0)
    check("a mesh, from below", w.ray((0.1, 3, 0.1), (0, 1, 0))[0].data == "roof")
    check("nothing", w.ray((0, 3, 9), (0, 1, 0)) is None and w.near((0, 3, 0), 0.5) == [])
    w.close()


def _can(r, high, sides=16):
    """An upright pipe, as triangles."""
    a = np.arange(sides + 1) * 2 * math.pi / sides
    p = np.concatenate([np.stack([np.cos(a) * r, a * 0 + y, np.sin(a) * r], 1) for y in (0, high)])
    n = sides + 1
    return P.Mesh(p, [t for k in range(sides) for t in ((k, k + n, k + 1), (k + 1, k + n, k + n + 1))])


def _crate(x, y, z, at):
    """A box as triangles, facing out."""
    c = np.array([(i, j, k) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)], float) * (x / 2, y / 2, z / 2) + at
    quads = (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)
    return P.Mesh(c, [t for a, b, d, e in quads for t in ((a, b, d), (a, d, e))])


def test_holds():
    for name, crate in (("mesh", _crate(2, 1, 2, (0, 0.5, 0))), ("solid", P.Box((2, 1, 2), (0, 0.5, 0)))):
        w = floor()
        w.fixed(crate)
        got = w.hold((1.05, 1.03, 0.3))
        check(f"a ledge: {name}", got and got[4] > 80 and near(got[2], (1, 1, 0.3), 0.08), got)
        got = w.hold((1.05, 0.5, 0.3))
        check(f"a wall's too flat: {name}", got and got[4] == 0 and near(got[3], (1, 0, 0)), got)
        got = w.hold((0.2, 1.05, 0.3))
        check(f"so is a table's middle: {name}", got and got[4] == 0 and near(got[3], (0, 1, 0)), got)
        check(f"nothing there: {name}", w.hold((1.5, 0.5, 0)) is None)
        got = w.hold((1.04, 0.6, 1.04))
        check(f"a corner of it: {name}", got and got[4] > 80, got)
        w.close()
    w = floor()
    w.fixed(_can(0.025, 3))
    w.fixed(_can(0.6, 3), (5, 0, 0))
    check("a rung", w.hold((0.06, 1.5, 0))[4] > 40)
    check("not a tank", w.hold((5.65, 1.5, 0))[4] == 0)
    # the corner of a room: nothing to hold, whichever way in; and a wall with a back to it
    p = [(0, 0, 0), (3, 0, 0), (3, 0, 3), (0, 0, 3), (0, 3, 0), (0, 3, 3)]
    w.fixed(P.Mesh(p, [(0, 2, 1), (0, 3, 2), (0, 4, 5), (0, 5, 3)]), (0, 0, 10))
    for q in ((0.03, 0.05, 11.5), (0.05, 0.03, 11.5)):
        check("a room's corner", w.hold(q)[4] == 0, w.hold(q))
    w.fixed(_crate(0.04, 3, 4, (0, 1.5, 0)), (20, 0, 0))
    check("a thin wall's side", w.hold((20.05, 1.5, 0))[4] == 0, w.hold((20.05, 1.5, 0)))
    check("and its top", w.hold((20.03, 3.03, 0))[4] > 80)
    w.close()
    # quick, in a place with a lot in it
    w = P.World()
    w.fixed(grid(300, 300))
    t = time.perf_counter()
    for k in range(200):
        w.hold((k * 0.1, 0.05, 0.03))
        w.near((k * 0.1, 0.05, 0.03), 0.3)
    t = (time.perf_counter() - t) / 200 * 1000
    check("quick", t < 1.0, t)
    print(f"  a hold and what's near among 180000 triangles: {t:.3f} ms")
    w.close()


def test_fit():
    def box(size, at):
        c = np.array([(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)]) * size + at
        f = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6),
                      (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
        return c, f

    parts_ = [box((0.5, 0.05, 0.5), (0, 0.5, 0)), box((0.5, 0.5, 0.05), (0, 0.8, -0.22))] + \
        [box((0.05, 0.47, 0.05), (x, 0.236, z)) for x in (-0.2, 0.2) for z in (-0.2, 0.2)]
    p, t, n = [], [], 0
    for c, f in parts_:
        p.append(c[f].reshape(-1, 3))                    # (every triangle with corners of its own, as kits have them)
        t.append(np.arange(36).reshape(-1, 3) + n)
        n += 36
    p, t = np.concatenate(p), np.concatenate(t)
    got = P.fit(p, t)
    check("a chair is six boxes", len(got) == 6 and all(isinstance(s, P.Box) for s in got), got)
    check("no more than it's told", len(P.fit(p, t, 3)) == 3)
    w = floor()
    chair = w.free(got, (0, 0.05, 0), 4)
    ball = w.free(P.Ball(0.06), (0, 0.2, 0.0), 0.2)      # under the seat, between the legs
    go(w, 2)
    check("it stands, with room under it", near(chair.p, (0, 0, 0), 0.02) and near(ball.p, (0, 0.06, 0), 0.02),
          (chair.p, ball.p))
    a = np.arange(400) * 2.399963
    y = np.linspace(-1, 1, 400)
    r = np.sqrt(1 - y * y)
    round_ = P.fit(np.stack([np.cos(a) * r, y, np.sin(a) * r], 1) * 0.3)
    b = w.free(round_, (4, 0.4, 0), 1)
    go(w, 3)
    check("something round", 0.2 < b.p[1] < 0.31, b.p)
    w.close()


def pose(p, yaw=0.0):
    a = math.radians(yaw) / 2
    return P.matrix(p, (0, math.sin(a), 0, math.cos(a)))


def test_grips():
    w = floor()
    w.fixed(P.Box((1, 0.05, 1), (0, 0.8, 0)))            # a table
    mug = w.free(P.Can(0.04, 0.1), (0, 0.88, 0), 0.3)
    go(w, 1)
    g = P.Grip(w)
    g.at(pose((0.4, 1.2, 0)), DT)
    check("nothing in reach", g.take() is None)
    g.at(pose((0.06, 0.88, 0)), DT)
    check("a mug", g.take() is mug and g.held is mug)

    def lift(t):
        g.at(pose((0.06, 0.88 + min(t, 0.5), 0), yaw=40 * min(t, 0.5)), DT)
    go(w, 0.9, lift)
    check("it goes with the hand", abs(mug.p[1] - 1.38) < 0.02 and near(g.shown[:3, 3], g.matrix[:3, 3], 0.02), mug.p)

    def swing(t):
        g.at(pose((0.06, 1.38, -8 * t)), DT)
    go(w, 0.15, swing)
    check("let go", g.drop() is mug and g.held is None and mug.thrown is g)
    check("it's thrown", 6.5 < -mug.speed[2] < 9.5, mug.speed)
    strong = []
    who = w.moved(P.Rod((0, 0.3, 0), (0, 1.6, 0), 0.25), (0.06, 0, -4), layer=P.PLAYER)      # someone in the way

    def look(_):
        strong.extend(h for h in w.hits if h.other(who) is mug)
    for _ in range(60):
        w.step(DT)
        look(0)
    check("and strikes them", len(strong) >= 1 and strong[0].speed > 6, strong)
    check("a light thing, tossed", strong and strong[0].harm(who) == 2.0, strong and strong[0].harm(who))
    check("more for heavier and faster", P.harm(3, 5) > P.harm(0.5, 5) and P.harm(20, 12) > P.harm(20, 5))
    check("set down, nothing", P.harm(50, 1.0) == 0.0)
    # a bar to hold it by, and something too heavy to lift
    pan = w.free([P.Can(0.12, 0.05), P.Rod((0.12, 0, 0), (0.35, 0, 0), 0.012)], (0.2, 0.86, 0.2), 1.2)
    pan.grips = [((0.25, 0, 0), (1, 0, 0))]
    go(w, 0.5)
    g.at(pose((0.46, 0.90, 0.2), yaw=90), DT)
    check("by its handle", g.take() is pan)
    way = pan.matrix[:3, :3].T @ g.shown[:3, 1]
    check("its bar along the hand's", abs(way[0]) > 0.99, way)
    g.drop()
    safe = w.free(P.Box((0.5, 0.5, 0.5)), (3, 0.25, 0), 300)
    go(w, 1)
    g.at(pose((3, 0.52, 0)), DT)
    check("hold of a safe", g.take() is safe)
    go(w, 1, lambda t: g.at(pose((3, 0.52 + t, 0)), DT))
    check("too heavy to lift", safe.p[1] < 0.27, safe.p)
    g.drop()
    # a lever that turns on a hinge goes along with the hand, and stays on its hinge
    lever = w.free(P.Rod((0, 0, 0), (0, 0.3, 0), 0.015), (-3, 1, 0), 0.5)
    j = w.hinge(None, lever, (-3, 1, 0), (1, 0, 0), ends=(-0.8, 0.8), friction=1.0)
    g.at(pose((-3, 1.3, 0)), DT)
    check("a lever", g.take() is lever)
    go(w, 1, lambda t: g.at(pose((-3, 1.3, -0.25 * t)), DT))
    check("pulled over", -0.8 < j.value < -0.5 and near(lever.p, (-3, 1, 0), 0.01), (j.value, lever.p))
    g.drop()
    go(w, 1)
    check("it stays where it's left", -0.8 < j.value < -0.5, j.value)
    w.close()


def test_two_hands():
    w = floor()
    plank = w.free(P.Box((1.6, 0.05, 0.2)), (0, 0.5, 0), 15)
    a, b = P.Grip(w), P.Grip(w)
    a.at(pose((-0.7, 0.5, 0)), DT)
    b.at(pose((0.7, 0.5, 0)), DT)
    check("both have it", a.take() is plank and b.take() is plank)

    def each(t):
        a.at(pose((-0.7, 0.5 + 0.5 * min(t, 1), 0)), DT)
        b.at(pose((0.7, 0.5 + 0.8 * min(t, 1), 0)), DT)
    go(w, 1.8, each)
    lift = plank.matrix[:3, :3] @ (1, 0, 0)
    check("and it's as they are", abs(plank.p[1] - 1.15) < 0.03 and abs(lift[1] - 0.3 / 1.43) < 0.05, (plank.p, lift))
    a.drop()
    plank.remove()
    check("taken away while it's held", b.held is None)
    w.close()


def test_speed():
    w = floor()
    rng = np.random.default_rng(1)
    for k in range(200):
        s = list(SHAPES.values())[k % 5]
        w.free(s, (*rng.uniform(-2.5, 2.5, 1), 0.3 + 0.25 * (k // 8), *rng.uniform(-2.5, 2.5, 1)), 2)
    t, worst = time.perf_counter(), 0.0
    for _ in range(300):
        u = time.perf_counter()
        w.step(DT)
        worst = max(worst, time.perf_counter() - u)
    each = (time.perf_counter() - t) / 300 * 1000
    print(f"    200 things in a heap: {each:.2f} ms a step, {worst * 1000:.2f} at the worst")
    check("fast enough", each < 12, each)
    check("none through the floor", min(b.p[1] for b in w.bodies.values() if b.kind == P.FREE) > 0.12)
    for _ in range(900):
        w.step(DT)
    u = time.perf_counter()
    awake = w.step(DT)
    print(f"    {awake} awake after 20 s; a step of them {(time.perf_counter() - u) * 1000:.3f} ms")
    check("most fall asleep", awake < 60, awake)
    w.close()


def main(tests):
    for t in parts.chosen(tests):
        try:
            t()
            print("done", t.__name__)
        except Exception:
            traceback.print_exc()
            failures.append(t.__name__)
    print("FAILED: " + ", ".join(failures) if failures else "all passed")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main([v for k, v in list(globals().items()) if k.startswith("test_")])
