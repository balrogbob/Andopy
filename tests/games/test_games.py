"""Tests andopy_gui.procgen (generated assets on OpenGL ES) and the three example games that use it,
offscreen on Mesa: each game runs for a few seconds of game time with scripted touches and keys, and
its frames and state are checked.

Run: python tests/games/test_games.py  (exits nonzero on failure; needs numpy, g++, libegl-dev, Mesa)
Saves the frames it checks in $ANDOPY_TEST_SHOTS if set (handy to look at).
"""
import math
import os
import sys
import traceback

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402  (sets up GL, ImGui and the fake GUI first)

from andopy_gui import gl, procgen, scene  # noqa: E402
from procibattle import pngio  # noqa: E402

SHOTS = os.environ.get("ANDOPY_TEST_SHOTS") or harness.OUT
os.makedirs(SHOTS, exist_ok=True)
failures = []


def check(name, cond):
    if not cond:
        failures.append(name)
        print("FAIL", name)


def shot(name):
    return os.path.join(SHOTS, name)


def busy(path):
    """How much a saved frame has going on: the spread of its pixel values (a blank frame is 0)."""
    return float(np.asarray(pngio.read_png(path), dtype=float)[..., :3].std())


# --------------------------------------------------------------------------- procgen

def test_build_and_convert():
    tank = procgen.build("rts/tank", "medium", seed=1)
    check("build gives a model with parts", {"hull", "turret", "gun"} <= set(tank.parts))
    a = procgen._arrays(tank.world_mesh().tris, "rts")
    check("one vertex per triangle corner", len(a["positions"]) == 3 * len(tank.world_mesh().tris))
    check("uvs inside the atlas", a["uvs"].min() >= 0 and a["uvs"].max() <= 1)
    check("normals are unit length", np.allclose(np.linalg.norm(a["normals"], axis=1), 1, atol=1e-3))
    check("kits lists the generators", "dungeon/dungeon" in procgen.kits() and "rts/tank" in procgen.kits())


def test_draw_static_and_rig():
    view = gl.OffscreenView(160, 120)
    cam = scene.Camera(position=(7, 5, 9), target=(0, 1.5, 0), fov=50, far=100)
    with view.frame() as f:
        r = procgen.renderer()
        scene.clear((0, 0, 0, 1))
        r.begin(cam, f)
        procgen.Static(procgen.build("rts/building", "barracks", seed=1)).draw(r)
        r.end()
        img = np.frombuffer(gl.gles.glReadPixels(0, 0, 160, 120, gl.gles.GL_RGBA, gl.gles.GL_UNSIGNED_BYTE),
                            np.uint8).reshape(120, 160, 4)
    check("a Static draws something", (img[..., :3].sum(axis=2) > 30).mean() > 0.1)
    knight = procgen.Rig(procgen.build("characters/fantasy", "knight", seed=1))
    check("characters get figure clips", {"idle", "walk", "attack", "die"} <= set(knight.clips))
    walk = [knight.matrices(knight.frame("walk", t))["upper_leg_l"] for t in (0.0, 0.2)]
    check("a walk clip moves the legs", not np.allclose(walk[0], walk[1]))


def test_joints_turns_and_sockets():
    tank = procgen.Rig(procgen.build("rts/tank", "heavy", seed=3))
    rest = tank.matrices()
    turned = tank.matrices(turn={"turret": math.pi / 2})
    check("turn turns the part", not np.allclose(rest["turret"], turned["turret"]))
    check("children follow", not np.allclose(rest["gun"], turned["gun"]))
    check("others stay", np.allclose(rest["hull"], turned["hull"]))
    from procibattle.kits import dungeon as kit
    door = procgen.Rig(kit.door("wood", 0))
    opened = door.matrices(joints={"leaf": -1.5})["leaf"]
    check("joints open a door", not np.allclose(opened, door.matrices()["leaf"]))
    crypt = procgen.build("dungeon/dungeon", "crypt", seed=2, size=20)
    socks = procgen.sockets(crypt)
    check("a dungeon has light sockets", any(n.endswith("/light") for n in socks))
    lo, hi = np.array(crypt.world_mesh().bounds())
    check("sockets lie inside the level", all(np.all(p >= lo - 1) and np.all(p <= hi + 1) for p in socks.values()))


def test_picking():
    cam = scene.Camera(position=(0, 20, 20), target=(0, 0, 0), fov=50)

    class F:
        width, height, aspect = 800, 600, 800 / 600

    p = procgen.project(cam, F, (3.0, 0.0, -2.0))
    o, d = procgen.screen_ray(cam, F, *p)
    hit = procgen.ray_plane(o, d, 0.0)
    check("screen_ray undoes project", hit is not None and np.allclose(hit, (3, 0, -2), atol=0.05))
    check("ray_box hits", procgen.ray_box(o, d, (2, -1, -3), (4, 1, -1)) is not None)
    check("ray_box misses", procgen.ray_box(o, d, (10, -1, 10), (12, 1, 12)) is None)


# --------------------------------------------------------------------------- the games

def test_fps():
    def started(view, g):
        g["game"]["started"] = g["game"]["state"]

    # the Descend button, by touch, through Dear ImGui
    r = harness.run("fps_crypt.py", frames=90, save={4: shot("fps_menu.png"), 60: shot("fps_play.png"),
                                                       90: shot("fps_after.png")},
                    script={5: [("down", 480, 368)], 7: [("up", 480, 368)], 9: [started],
                            20: [("keydown", "w")], 60: [("keyup", "w"), ("keydown", "space")]})
    s = r.globals["game"]
    check("fps ran every frame", r.frames == 90)
    check("fps: the Descend button starts a level", s.get("started") in ("loading", "play") and s["state"] == "play")
    check("fps: a level has foes, doors and lights", s["foes"] and s["lights"])
    check("fps: walking moves you", s["seen"] and len(s["seen"]) > 4)
    check("fps: firing launches bolts", s["bolts"] or s["flashes"] or s["cool"] > 0)
    check("fps: frames show the level", busy(shot("fps_play.png")) > 10)


def test_rts():
    def select_army(view, g):
        w = g["world"]
        w["selected"] = [u for u in g["alive"](w["units"]) if u["team"] == "blue"]
        w["before"] = [u["pos"].copy() for u in w["selected"]]
        w["target0"] = list(w["target"])

    def box_on(view, g):
        g["world"]["box"] = True
        g["world"]["selected"] = []

    r = harness.run("rts_skirmish.py", frames=160, dt=1 / 15, save={150: shot("rts.png")},
                    script={10: [select_army],
                            20: [("down", 700, 150), ("up", 700, 150)],                  # tap: move there
                            60: [("down", 500, 250)], 61: [("move", 420, 300)], 62: [("up", 420, 300)],  # drag
                            # box select: the rectangle is drawn while the finger is down
                            100: [box_on], 101: [("down", 80, 60)], 102: [("move", 400, 300)],
                            104: [("move", 900, 500)], 106: [("up", 900, 500)]})
    w = r.globals["world"]
    moved = [float(np.linalg.norm(u["pos"] - p)) for u, p in zip(w["selected"], w["before"])]
    check("rts ran", r.frames == 160)
    check("rts: a tap sends the selected units", moved and max(moved) > 5)
    check("rts: dragging scrolls the map", w["target"] != w["target0"])
    check("rts: income comes in", w["credits"]["blue"] > 0)
    check("rts: a box drag selects and switches box mode off", w["selected"] and not w["box"])
    check("rts: frames show the battlefield", busy(shot("rts.png")) > 10)
    before = w["credits"]["blue"] = 1000.0
    check("rts: training costs credits", r.globals["train"]("blue", "rifle") and w["credits"]["blue"] < before)


def test_rpg():
    def start(view, g):
        g["new_game"]("barbarian")
        g["game"]["start"] = g["game"]["pos"].copy()

    def walked(view, g):
        g["game"]["walked"] = float(np.linalg.norm(g["game"]["pos"] - g["game"]["start"]))

    def to_camp(view, g):
        s = g["game"]
        s["pos"] = g["CAMP"] + (-8.0, 0, 8.0)
        s["cam_yaw"] = 315

    r = harness.run("rpg_village.py", frames=150, save={5: shot("rpg_menu.png"), 40: shot("rpg_village.png"),
                                                          150: shot("rpg_camp.png")},
                    script={8: [start],
                            10: [("down", 150, 420)], 11: [("move", 150, 330)],  # push the stick up...
                            30: [("up", 150, 330), walked],                        # ...for 20 frames
                            60: [to_camp], 61: [("keydown", "w")], 100: [("keyup", "w"), ("keydown", "space")],
                            140: [("key", "i")]})
    s = r.globals["game"]
    check("rpg ran", r.frames == 150)
    check("rpg: the stick walks the hero", s["walked"] > 2)
    check("rpg: the bandits come for you", any(b["state"] in ("chase", "attack", "dead") for b in s["bandits"]))
    check("rpg: the bag opens", s["bag"])
    check("rpg: item icons were drawn", busy_texture(r.globals["gpu"]["icons"]["potion"]) > 5)
    check("rpg: frames show the village", busy(shot("rpg_village.png")) > 10)

    # turned buildings collide with their own walls, not a box around them
    push_out = r.globals["push_out"]
    turned = [b for b in s["boxes"] if abs(math.sin(2 * b[2])) > 0.5]
    check("rpg: some buildings stand at an angle", turned)
    for cx, cz, angle, x0, z0, x1, z1 in turned:
        place = scene.translate(cx, 0, cz) @ scene.rotate_y(math.degrees(angle))

        def world(lx, lz):
            return (place @ np.array([lx, 0.0, lz, 1.0]))[:3].copy()

        off = world(x1 + 2.0, (z0 + z1) / 2)  # 2 m out from a side wall
        check("rpg: a point beside a turned wall stays put", np.allclose(push_out(off.copy(), 0.45), off))
        inside = push_out(world((x0 + x1) / 2, (z0 + z1) / 2), 0.45)
        local = np.linalg.inv(place) @ np.append(inside, 1.0)
        out = local[0] <= x0 - 0.44 or local[0] >= x1 + 0.44 or local[2] <= z0 - 0.44 or local[2] >= z1 + 0.44
        check("rpg: a point inside a turned building pops out", out)


def busy_texture(target):
    return float(target.read_pixels()[..., :3].astype(float).std())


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
    print("all game tests passed")


if __name__ == "__main__":
    main()
