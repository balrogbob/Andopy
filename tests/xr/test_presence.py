"""Friends' heads and hands (andopy_gui.presence): what's sent, what's believed of it, and figures that do as they do.

    python tests/xr/test_presence.py          # ANDOPY_SHOTS=folder: pictures too, on a display
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "app", "src", "main", "python"))
if not os.environ.get("ANDOPY_SHOTS"):                   # (nothing's drawn, then: it needs no display)
    sys.path.insert(0, os.path.join(HERE, "..", "games"))
    import harness  # noqa: E402,F401

from andopy_gui import presence  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print("ok  " if ok else "FAIL", name, "" if ok else detail)
    if not ok:
        failures.append(name)


def turn(yaw=0.0, pitch=0.0):
    a, b = math.radians(yaw), math.radians(pitch)
    Y = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    return Y @ np.array([[1, 0, 0], [0, math.cos(b), math.sin(b)], [0, -math.sin(b), math.cos(b)]])


def row(p, R, *shape):
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = R, p
    return presence._row(m, np.zeros(3)) + list(shape)


class Rig:
    """What pose() needs of a procgen.Rig, without a graphics card."""

    def __init__(self, model):
        from andopy_gui import procgen
        self.model, self.clips = model, procgen.clips(model)
        self.matrices = lambda pose=None: procgen.Rig.matrices(self, pose)
        self.frame = lambda clip, t: procgen.Rig.frame(self, clip, t)


def test_rows():
    for yaw, pitch in ((0, 0), (90, 20), (180, -50), (-135, 80), (179.9, 0)):
        R = turn(yaw, pitch)
        check(f"a turn there and back: {yaw}, {pitch}", np.allclose(presence.turned(presence.quat(R)), R, atol=1e-6))
    them = presence.Seen()
    check("nobody yet", not them.here)
    good = [row((0, 1.6, 0), turn(30)), row((0.3, 1.2, 0.4), turn(), 1), None]
    them.heard(json.loads(json.dumps(good)))
    check("there", them.here and np.allclose(them.head((5, 0, 0))[:3, 3], (5, 1.6, 0)) and them.hand(1) is None and
          them.shapes[0] == "fist" and abs(them.looks()[0] - 30) < 0.2 and abs(them.facing - 30) < 0.2)
    check("small", len(json.dumps(good, separators=(",", ":"))) < 120, len(json.dumps(good)))
    nan = float("nan")
    for bad in (5, "x", [], [1, 2, 3], [good[0], good[1]], [None, None, None], [good[0][:6], None, None],
                [[9000] + good[0][1:], None, None], [[nan] + good[0][1:], None, None],
                [good[0][:3] + [0] * 4, None, None],
                [good[0], good[1][:7], None], [[True] + good[0][1:], None, None],
                [[10 ** 400] + good[0][1:], None, None],
                {"0": 1}):
        try:
            them.heard(bad)
            check(f"nonsense isn't believed: {str(bad)[:40]}", False)
        except (ValueError, OverflowError):
            pass
    check("and changes nothing", them.here and them.shapes[0] == "fist")
    them.heard([row((0, 1.6, 0), turn(130)), row((0.3, 1.2, 0.8), turn(), 0), None])
    them.step(0.02)
    check("smoothly on", 30 < them.looks()[0] < 100 and 0.4 < them.hand(0)[2, 3] < 0.6, them.looks())
    for _ in range(40):
        them.step(0.02)
    check("the body comes after", abs(them.looks()[0] - 130) < 1 and 85 < them.facing < 95, them.facing)
    for _ in range(40):
        them.step(0.05)
    check("and gone again", not them.here)


def test_figures():
    from andopy_gui import procgen
    for asset, variant in (("characters/fantasy", "knight"), ("characters/everyday", None)):
        _figure(asset, Rig(procgen.build(asset, variant, 1)))


def _figure(name, rig):
    """A hand held out goes there, level fingers and all; and a crouch keeps the feet on the ground."""
    them = presence.Seen()
    them.heard([row((0, 1.65, 0), turn(20)), row((0.25, 1.35, 0.45), turn(), 0), row((-0.25, 1.3, 0.4), turn(), 1)])
    still, now = rig.matrices(rig.frame("idle", 0)), presence.pose(rig, "idle", 0, them)
    a = math.radians(them.facing)
    face = np.array([math.sin(a), 0, math.cos(a)])
    k = now["head"][1, 3] / 1.55
    left = turn(them.facing) @ now["hand_l"][:3, 3]
    check(f"{name}: the hand's held out", left @ face > 0.25 * k and left[1] > 0.6 * now["head"][1, 3], left)
    check(f"{name}: its fingers ahead", (turn(them.facing) @ -now["hand_l"][:3, 1])[2] > 0.98, now["hand_l"])
    check(f"{name}: looking where they look", (turn(them.facing) @ now["head"][:3, 2]) @ (turn(20)[:, 2]) > 0.99)
    for a, b in (("upper_arm_l", "lower_arm_l"), ("lower_arm_l", "hand_l"), ("upper_leg_r", "lower_leg_r")):
        was, is_ = (float(np.linalg.norm(q[a][:3, 3] - q[b][:3, 3])) for q in (still, now))
        check(f"{name}: no limb's longer: {a}", abs(was - is_) < 1e-4, (was, is_))
    them.heard([row((0, 1.05, 0), turn(20)), None, None])
    for _ in range(60):
        them.step(0.02)
    low = presence.pose(rig, "idle", 0, them)
    check(f"{name}: down low", low["head"][1, 3] < still["head"][1, 3] - 0.25 * k, low["head"][1, 3])
    for s in "lr":
        check(f"{name}: a foot stays: {s}", np.allclose(low["foot_" + s], still["foot_" + s], atol=2e-3),
              low["foot_" + s][:3, 3] - still["foot_" + s][:3, 3])
        d = np.linalg.norm(low["lower_leg_" + s][:3, 3] - low["foot_" + s][:3, 3])
        check(f"{name}: a knee's still a knee: {s}",
              abs(d - np.linalg.norm(still["lower_leg_" + s][:3, 3] - still["foot_" + s][:3, 3])) < 1e-3)


def picture(path):
    """Some of them, side by side."""
    from andopy_gui import gl, procgen, scene
    view = gl.window("presence")
    r, cam = procgen.renderer(), scene.Camera(near=0.1, far=50.0, fov=38.0)
    rigs = [procgen.Rig(procgen.build(*a, 1)) for a in
            (("characters/fantasy", "knight"), ("characters/everyday", None))]
    poses = [((0, 1.65, 0), 0, (0.25, 1.35, 0.45), (-0.25, 1.35, 0.45)), ((0, 1.65, 0), 35, (0.6, 1.9, 0.1), None),
             ((0, 1.0, 0.1), 0, (0.2, 0.8, 0.5), (-0.2, 1.1, 0.4))]

    def draw(f):
        scene.clear((0.35, 0.42, 0.5, 1))
        cam.position, cam.target = np.array([0.0, 1.5, 6.5], np.float32), np.array([0.0, 0.9, 0.0], np.float32)
        r.begin(cam, f)
        for i, (head, yaw, left, right) in enumerate(poses * 2):
            them = presence.Seen()
            them.heard([row(head, turn(yaw)), left and row(left, turn(), 0), right and row(right, turn(), 1)])
            placed = presence.pose(rigs[i // 3], "idle", 0.0, them)
            rigs[i // 3].draw(r, procgen.yaw_matrix((i - 2.5) * 1.4, 0, 0, 25), placed=placed)
        r.end()
    os.environ.update(ANDOPY_FRAMES="4", ANDOPY_SCREENSHOT=path)
    gl.run(view, draw)


if __name__ == "__main__":
    tests = {k: t for k, t in list(globals().items()) if k.startswith("test_")}
    for n in sys.argv[1:] or tests:
        tests[n]()
    if os.environ.get("ANDOPY_SHOTS"):
        picture(os.path.join(os.environ["ANDOPY_SHOTS"], "presence.png"))
    print("FAILED: " + ", ".join(failures) if failures else "all presence tests passed")
    sys.exit(bool(failures))
