"""Tests andopy_gui.procgen (generated assets on OpenGL ES) and the three example games that use it,
offscreen on Mesa: each game runs for a few seconds of game time with scripted touches and keys, and
its frames and state are checked.

Run: python tests/games/test_games.py  (exits nonzero on failure; needs numpy, g++, libegl-dev, Mesa)
Saves the frames it checks in $ANDOPY_TEST_SHOTS if set (handy to look at).
"""
import ast
import json
import math
import os
import random
import shutil
import sys
import tempfile
import time
import zlib
import traceback
import types

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import harness  # noqa: E402  (sets up GL, ImGui and the fake GUI first)
import parts  # noqa: E402

from andopy_gui import gl, hud, procgen, scene  # noqa: E402
from procibattle import pngio  # noqa: E402

SHOTS = os.environ.get("ANDOPY_TEST_SHOTS") or harness.OUT
os.makedirs(SHOTS, exist_ok=True)
failures = []


def check(name, cond, seen=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, seen)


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


def test_static_copies():
    """Static.copies places a model like Static.merge does."""
    model = procgen.build("golf/gear", "bench", 1)
    places = [scene.translate(3 * k, 0.5, -k) @ scene.rotate_y(40.0 * k) @ scene.scale(1 + k) for k in range(4)]
    with gl.OffscreenView(16, 16).frame():
        a = procgen.Static.copies(model, places)
        b = procgen.Static.merge([(model, m) for m in places])
        none = procgen.Static.copies(model, [])
    check("Static.copies matches Static.merge", a.triangles == b.triangles and np.allclose(
        a.meshes[0][1].positions, b.meshes[0][1].positions, atol=1e-4))
    check("its bounds too", np.allclose(a.bounds, b.bounds, atol=1e-4))
    check("no places, no triangles", none.triangles == 0 and not none.meshes)
    other = procgen.build("golf/gear", "flagstick", 1)
    with gl.OffscreenView(16, 16).frame():
        a = procgen.Static.many([(model, places), (other, places[:2]), (other, [])])
        b = procgen.Static.merge([(model, m) for m in places] + [(other, m) for m in places[:2]])
    check("Static.many matches Static.merge", a.triangles == b.triangles and np.allclose(a.bounds, b.bounds, atol=1e-4))
    check("one mesh for each atlas", len(a.meshes) == len(b.meshes) == 1, len(a.meshes))


def test_shader_arrays():
    """An array of uniforms is set an element at a time."""
    view = gl.OffscreenView(8, 8)
    with view.frame():
        sh = scene.Shader("""#version 300 es
layout(location = 0) in vec3 position;
void main() { gl_Position = vec4(position, 1.0); }
""", """#version 300 es
precision mediump float;
uniform vec4 lamps[3];
out vec4 frag;
void main() { frag = lamps[0] + lamps[1] + lamps[2]; }
""")
        sh.use()
        for k in range(3):
            sh.set(f"lamps[{k}]", tuple(float(i == k) for i in range(3)) + (0.0,))
        scene.clear((0, 0, 0, 0))
        scene.Mesh(np.array([(-1, -1, 0), (3, -1, 0), (-1, 3, 0)], np.float32)).draw()
        got = view.read_pixels()[:4]
    check("each element of a uniform array is set", got[:3] == bytes((255, 255, 255)), tuple(got))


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


def render(cam, draw, size=(160, 120)):
    """Draws a frame offscreen with draw(renderer) between begin and end; returns its pixels (top row first)."""
    w, h = size
    view = gl.OffscreenView(w, h)
    with view.frame() as f:
        r = procgen.renderer()
        scene.clear((0, 0, 0, 1))
        r.begin(cam, f)
        draw(r)
        r.end()
        img = np.frombuffer(gl.gles.glReadPixels(0, 0, w, h, gl.gles.GL_RGBA, gl.gles.GL_UNSIGNED_BYTE),
                            np.uint8).reshape(h, w, 4)[::-1]
    return img


def lit(img):
    return float((img[..., :3].astype(int).sum(axis=2) > 30).mean())


def test_loader():
    def steps():
        yield 0.0, "first"
        yield 0.5, "second"
        yield "third"
        return "made"

    loader = procgen.Loader(steps(), "Testing", budget=-1.0)  # a budget already spent: one step a run
    check("a loader steps once a run", not loader.run() and loader.label == "first")
    check("it keeps the fraction and label", not loader.run() and (loader.fraction, loader.label) == (0.5, "second"))
    check("a bare label keeps the fraction", not loader.run() and (loader.fraction, loader.label) == (0.5, "third"))
    check("it ends with the result", loader.run() and loader.done and loader.result == "made" and loader.fraction == 1)

    def broken():
        yield 0.1, "Carving"
        raise ValueError("no room")

    bad = procgen.Loader(broken(), budget=10.0)
    try:
        bad.run()
        check("a failing step raises", False)
    except ValueError as e:
        check("the error says which step", any("Carving" in n for n in getattr(e, "__notes__", [])))


def test_sky_terrain_and_water():
    land = procgen.landscape("hills", seed=2, size=16, cell=2.0)
    terrain = procgen.Terrain(land, chunks=2)
    check("terrain heights match the land", abs(terrain.height_at(3.0, -5.0) - land.height_at(3.0, -5.0)) < 1e-9)
    sky = procgen.Sky("dusk", 1, 128)
    lights = sky.apply(procgen.Lights())
    check("a sky sets the sun and fog", lights.fog_far > lights.fog_near > 0 and len(lights.sun) == 3)
    pond = procgen.Water(10, 10, land.water or 0.0, seed=1)
    top = max(float(land.heights.max()), 1.0)
    cam = scene.Camera(position=(0, top + 18, 22), target=(0, 0, 0), fov=60, far=200)
    img = render(cam, lambda r: (sky.draw(r), terrain.draw(r, 0.5), pond.draw(r, 0.5)))
    check("the sky fills the background", lit(img[:10]) > 0.9)
    check("the land is drawn", lit(img[60:]) > 0.9 and img[60:, :, :3].std() > 3)


def test_surface_weather():
    import andopy_surface as sf
    land = procgen.landscape("tundra", seed=3, size=32, cell=2.0)
    if land.water is None:
        land = procgen.landscape("island", seed=3, size=32, cell=2.0)
    terrain = procgen.Terrain(land, chunks=2)
    surf = sf.Surface.from_landscape(land)
    for _ in range(240):  # four minutes of play: four hours of a hard snowy frost
        surf.step(1.0, "snow", temp=-14, heat=[(0.0, 0.0, 6.0, 40.0)])
    check("surface: snow lies and water freezes", surf.stats()[0] > 100 and surf.ice.max() > sf.SUPPORT)
    check("surface: a fire keeps its ground bare", surf.at(0.0, 0.0).depth < 0.005)
    cover = sf.Cover(surf)
    top = float(land.heights.max())
    cam = scene.Camera(position=(0, top + 26, 34), target=(0, 0, 0), fov=60, far=300)
    bare = render(cam, lambda r: terrain.draw(r, 0.5), (240, 160))
    snowy = render(cam, lambda r: (terrain.draw(r, 0.5), cover.draw(r)), (240, 160))
    pngio.write_png(shot("surface_snow.png"), snowy[..., :3])
    ice, snow = cover.triangles()
    check("surface: cover triangles", ice > 0 and snow > 100)
    whiter = snowy[..., :3].astype(int).min(axis=2).mean() - bare[..., :3].astype(int).min(axis=2).mean()
    check("surface: the land turns white", whiter > 25)
    # a thaw on rolling ground: what the ground can't soak up stands in puddles in its hollows
    hills = procgen.landscape("plains", seed=5, size=32, cell=2.0, water=None)
    ground = procgen.Terrain(hills, chunks=2)
    wet = sf.Surface.from_landscape(hills)
    for _ in range(300):
        wet.step(1.0, "snow", temp=-6)
    for _ in range(600):
        wet.step(1.0, None, temp=9, sun=0.2)
    puddles = sf.Cover(wet)
    cam = scene.Camera(position=(0, float(hills.heights.max()) + 14, 24), target=(0, 0, 0), fov=60, far=300)
    dry = render(cam, lambda r: ground.draw(r, 0.5), (240, 160))
    img = render(cam, lambda r: (ground.draw(r, 0.5), puddles.draw(r)), (240, 160))
    pngio.write_png(shot("surface_puddles.png"), img[..., :3])
    check("surface: melted snow stands in puddles", wet.puddles() > 15 and puddles.puddle_triangles() > 15
          and wet.depth().max() == 0)
    changed = np.abs(img[..., :3].astype(int) - dry[..., :3]).max(axis=2) > 12
    check("surface: puddles show", changed.mean() > 0.01)


def test_sprites_effects_decals_weather():
    got = {}

    def scene_(r):  # sprite sheets are textures: made while GL runs, so inside the frame
        fx = got["fx"] = procgen.Effects()
        got["blast"] = fx.spawn("explosion", (0, 1, 0), 3.0)
        got["fire"] = fx.spawn("fire", (2, 0, 0), 1.5, hold=1e9, anchor=0.0)
        fx.step(0.3)
        marks = procgen.Decals(["scorch", "blood_splat", "rune_circle"], seed=1, size=32)
        marks.add("scorch", 0, 0, size=3)
        marks.add("rune_circle", -2, 1, size=2)
        rain = got["rain"] = procgen.Weather("rain", 1, box=(10, 8, 10), limit=300)
        for _ in range(10):
            rain.step(0.05, np.array([0.0, 4.0, 0.0]))
        got["sheet"] = procgen.SpriteSheet([np.full((8, 8, 4), 255, np.uint8)] * 4, fps=10)
        marks.draw(r)
        fx.draw(r)
        rain.draw(r)

    cam = scene.Camera(position=(0, 5, 9), target=(0, 0.5, 0), fov=60, far=100)
    img = render(cam, scene_)
    check("effects, decals and rain draw", lit(img) > 0.01)
    fx, rain, sheet = got["fx"], got["rain"], got["sheet"]
    check("effects play", len(fx.live) == 2 and got["blast"]["t"] > 0)
    check("weather makes particles", rain.particles.count > 50)
    lights = procgen.Lights()
    before = lights.sun
    rain.apply(lights)
    check("rain dims the sun", sum(lights.sun) < sum(before))
    fx.stop(got["fire"])
    for _ in range(100):
        fx.step(0.1)
    check("one-shot effects end; stopped loops go", not fx.live)
    check("a sprite sheet loops its frames", sheet.count == 4 and sheet.frame_at(0.25) == 2
          and sheet.frame_at(0.45) == 0)


def test_shields():
    from procibattle import shields
    bubbles = procgen.Shields(level=2)
    ship = shields.Shield.ship(100, radii=(2.0, 1.0, 3.0))
    ward = shields.Shield.spell(30, radii=(1.0, 1.2, 1.0))
    cam = scene.Camera(position=(0, 3, 9), target=(0, 0, 0), fov=60, far=100)
    left, right = scene.translate(-2.5, 0, 0), scene.translate(2.5, 0, 0)

    def ship_only(r):
        bubbles.draw(r, ship, left)

    check("a ship's shield is invisible until struck", lit(render(cam, ship_only)) == 0)
    fx = procgen.Effects()
    passed = bubbles.strike(ship, left, 30, source=(-2.5, 0, 9))
    check("the shield soaks the blow", passed == 0 and ship.value == 70)
    check("the hit lands on the side facing the attacker", ship.hits[0][0][2] > 0.9)
    events = bubbles.react(ship, left, fx, sounds=False)
    check("a hit throws up a blue flare", [e for e, _ in events] == ["hit"] and len(fx.live) == 1
          and fx.live[0]["pos"][2] > 2.5)
    check("a ward needs casting", not ward.up and ward.cast())
    check("and says so", [e for e, _ in bubbles.react(ward, right, fx, sounds=False)] == ["up"])
    ward.step(0.5)

    def both(r):
        bubbles.draw(r, ship, left)
        bubbles.draw(r, ward, right)
        fx.draw(r)

    img = render(cam, both)
    pngio.write_png(shot("shields.png"), img[..., :3])
    blue = img[..., 2].astype(int) - img[..., 0]
    check("struck shield and ward glow blue", (blue[:, :80] > 20).mean() > 0.002 and (blue[:, 80:] > 20).mean() > 0.01)
    passed = bubbles.strike(ward, right, 50, source=(9, 0, 0))
    check("a ward breaks under a heavy blow", passed == 20 and not ward.up)
    events = bubbles.react(ward, right, fx, sounds=False)
    check("and bursts", [e for e, _ in events] == ["hit", "break"] and len(fx.live) == 3)
    for _ in range(40):
        ship.step(0.1)
        ward.step(0.1)
    check("old hits fade and the bubble hides again", not ship.hits and lit(render(cam, ship_only)) == 0)


def test_creatures_viewmodels_lod_and_more():
    wolf = procgen.Rig(procgen.build("creatures/beast", "wolf", seed=1))
    check("four-legged creatures get their own clips", {"idle", "run", "attack", "die"} <= set(wolf.clips))
    check("creatures have voices", wolf.model.meta["voice"]["alert"][0] in ("howl", "growl"))
    staff = procgen.Viewmodel("fps/magic", "staff", seed=2)
    staff.play("cast")
    check("a viewmodel plays a clip", staff.busy)
    for _ in range(60):
        staff.update(0.05, moving=True)
    check("and goes back to idle", not staff.busy)
    tank = procgen.build("rts/tank", "light", seed=1)
    lod = procgen.Lod(tank, ratios=(1.0, 0.3), distances=(30.0,))
    near = scene.Camera(position=(0, 3, 8), target=(0, 0, 0))
    far = scene.Camera(position=(0, 3, 80), target=(0, 0, 0))
    picks = []
    for c in (near, far):
        view = gl.OffscreenView(32, 32)
        with view.frame() as f:
            r = procgen.renderer()
            r.begin(c, f)
            picks.append(lod.pick(r))
            r.end()
    check("lod picks fewer triangles far away", picks[0] is not picks[1])
    check("a wreck is still a model", procgen.wreck(tank, seed=1).world_mesh().tris)
    check("emblems and flags are images", procgen.emblem_image(1).shape[2] == 4 and procgen.flag_image(2).ndim == 3)
    room = procgen.build("interior/room", "tavern", seed=3, cutaway="front")
    grid = procgen.nav(room, cell=0.25, agent_radius=0.3)
    door, keeper = room.meta["spots"]["door"], room.meta["spots"]["keeper"]
    path = grid.path(door[:3], (keeper[0], 0.0, keeper[2] + 0.8))
    check("the tavern's floor leads from the door to the bar", path)


def test_cockpits():
    """Every family of cockpit seen from its seat, far from the origin and leaning; a picture on a screen; the
    camera's own lens back after."""
    from procibattle.kits import cockpits
    seats = [("cockpit/car", "sports", {"steer": 0.7, "speed": 30.0}), ("cockpit/truck", "digger", {}),
             ("cockpit/aircraft", "tourer", {"roll": 0.4, "altitude": 900.0}), ("cockpit/train", "steam", {}),
             ("cockpit/boat", "trawler", {"steer": -0.5}), ("cockpit/mech", "titan", {"hull": 0.4}),
             ("cockpit/spacecraft", "shuttle", {"throttle": 0.8})]

    def inside(r, cab, values):
        scene.clear((0.0, 1.0, 0.0, 1.0))
        cab.draw(r, values)

    away = procgen.yaw_matrix(4000.0, 60.0, -3000.0, 130.0) @ scene.rotate_z(12.0)
    render(scene.Camera(), lambda r: None)                      # a GL context first, as a program's window gives it
    for name, variant, values in seats:
        cab = procgen.Cockpit(name, variant)
        cam = scene.Camera(position=(0, 3, 9), target=(0, 0, 0), fov=61, far=300)
        images = []
        for m in (np.eye(4, dtype=np.float32), away):
            cab.seat(cam, m, at=cab.eye)
            images.append(render(cam, lambda r: inside(r, cab, values), (192, 108)).astype(int))
        sky = [((i[..., 1] > 200) & (i[..., 0] < 60) & (i[..., 2] < 60)) for i in images]
        check(f"{name}: a cab round a way to look out", 0.08 < sky[0].mean() < 0.9, sky[0].mean())
        check(f"{name}: just as steady kilometres away", (sky[0] != sky[1]).mean() < 0.01, (sky[0] != sky[1]).mean())
        still = sum(1 for n in cab.rig.names if n != "still")
        check(f"{name}: drawn in few pieces", still <= len(cab.model.meta["drives"]) + len(cab.model.meta["screens"]),
              still)
        cab.leave(cam)
        check(f"{name}: the camera's lens is given back", cam.fov == 61 and tuple(cam.up) == (0.0, 1.0, 0.0))
    cab = procgen.Cockpit("cockpit/mech", "titan")
    pink = scene.Texture(np.full((8, 8, 4), (255, 0, 255, 255), np.uint8))
    count = {}
    for shown in (None, {"radar": pink, "nothing_here": pink}):
        cab.seat(cam, np.eye(4, dtype=np.float32))
        i = render(cam, lambda r: cab.draw(r, pictures=shown), (192, 108)).astype(int)
        count[shown is not None] = int(((i[..., 0] > 180) & (i[..., 1] < 60) & (i[..., 2] > 180)).sum())
    check("a picture of the game's own on a screen", count[False] == 0 and count[True] > 100, count)
    check("the cockpit that goes with a car", procgen.Cockpit(procgen.build("racing/car", "kart", 1)).model.meta[
        "variant"] == "kart")
    try:
        procgen.Cockpit("boats/boat", "canoe")
        refused = False
    except ValueError:
        refused = True
    check("a canoe has none, and says so", refused and cockpits.suits("boats/boat", "canoe") is None)


def test_ears():
    """Sounds with places, on a screen: what moves is followed, footsteps, and engines that go past."""
    import hearing
    from andopy_gui import ears
    cam = scene.Camera((0.0, 0.0, 0.0), (0.0, 0.0, -1.0))

    class Thing:
        pos = np.array([5.0, 0.0, 0.0])
    with hearing.listen() as heard:
        v = procgen.play("growl", at=Thing, camera=cam, reach=20.0)
        check("on the right", np.allclose(v.spot[:3], (5, 0, 0), atol=1e-5), v.spot)
        Thing.pos = np.array([0.0, 0.0, -10.0])
        ears.frame()
        check("it's followed", np.allclose(v.spot[:3], (0, 0, -10), atol=1e-5) and 0.3 < v.spot[3] < 0.4, v.spot)
        cam.target = np.array([-1.0, 0.0, 0.0])
        ears.frame()
        check("the camera turns", np.allclose(v.spot[:3], (10, 0, 0), atol=1e-5), v.spot)
        check("too far off to hear", procgen.play("growl", at=(0, 0, 90), camera=cam) is None)
        loop = procgen.play("amb_fire", loop=True, at={"pos": (0, 0, 90)}, camera=cam)
        check("a loop waits till you're near", loop.spot[3] == 0.0)
        said = procgen.play_samples(np.zeros(100, np.float32), at=(0, 2, 0), camera=cam)
        check("a voice has a place too", np.allclose(said.spot[:3], (0, 2, 0), atol=1e-5), said.spot)
        n, steps = len(heard), ears.Steps(cam)
        for i in range(101):
            steps.step("a", (i * 0.05, 0, 3), "footstep_stone")
            steps.step("still", (1, 0, 1))
            steps.step("far", (i, 0, 80))
        check("footsteps", 3 <= len(heard) - n <= 5 and all(h.name == "footstep_stone" for h in heard[n:]),
              len(heard) - n)
        hums, pitch, n = ears.Hums(cam, reach=100.0, most=2), [], len(heard)
        for i in range(120):
            hums.update([("a", "engine_race", (i - 60, 0, 4), 0.5, 1.0), ("b", "engine_race", (90, 0, 0), 0.5, 1.0),
                         ("c", "engine_race", (95, 0, 0), 0.5, 1.0)], 1 / 30)
            pitch.append(hums.on["a"][0].pitch)
        check("the nearest two", set(hums.on) == {"a", "b"} and len(heard) - n == 2, set(hums.on))
        check("higher as it comes, lower as it goes", pitch[40] > 1.05 and pitch[100] < 0.95, (pitch[40], pitch[100]))
        hums.stop()
        check("and quiet", not hums.on and not heard[-1].on)


def test_sound_without_audio():
    data = procgen.samples("coin", 1)
    check("sounds are generated as samples", data.ndim >= 1 and len(data) > 1000)
    check("the same sound comes from the cache", np.array_equal(procgen.samples("coin", 1), data))
    if procgen.audio() is None:  # a desktop without andopy_audio: playing is quietly nothing
        check("play does nothing without audio", procgen.play("coin") is None)
        music = procgen.Music("village", 1)
        music.update()
        check("music waits quietly without audio", not music.ready)
    tune = procgen.AdaptiveMusic("stealth", 3)
    tune.set(0.1)
    tune.threat(0.95, hold=2.0)
    tune.stinger("alert")
    events = []
    for _ in range(80):                                          # four seconds
        events += tune.update(0.05)
    kinds = {e["type"] for e in events}
    check("adaptive music: the conductor keeps time and climbs to the top layer",
          {"beat", "bar", "layer", "stinger"} <= kinds and tune.layer == "alert" and tune.intensity > 0.75)
    check("adaptive music: every stem has its range", set(tune.score.stems) == set(tune.conductor.gains())
          and tune.score.layers == ["hidden", "wary", "alert"])
    tune.calm()
    for _ in range(200):
        tune.update(0.05)
    check("adaptive music: after the threat it settles back to rest", tune.layer == "hidden"
          and abs(tune.intensity - 0.1) < 0.02)
    tune.stop()
    check("the cache is kept per procibattle revision", os.path.basename(procgen.cache_dir()) == procgen._revision())


def test_weather_sounds():
    ws = procgen.WeatherSounds(warm=False)
    ws.thunder(686.0)        # two seconds away
    ws.thunder(5000.0)
    for _ in range(60):      # one second of rain in the open
        ws.update(1 / 60, rain=1.0, wind=0.3)
    check("weather sounds: rain outdoors, none on a roof", ws.levels["amb_rain"] > 0.5
          and ws.levels["amb_rain_roof"] < 0.01 and 0.1 < ws.levels["amb_wind"] < 0.3)
    check("weather sounds: no thunder before the sound arrives", not ws.heard)
    for _ in range(90):      # under a roof now
        ws.update(1 / 60, rain=1.0, wind=0.3, sheltered=1.0)
    check("weather sounds: thunder after distance / 343 s, a crack close by",
          [h[1] for h in ws.heard] == ["thunder"] and abs(ws.heard[0][0] - 2.0) < 0.05)
    check("weather sounds: rain drums on the roof under cover", ws.levels["amb_rain_roof"] > 0.4
          and ws.levels["amb_rain"] < 0.05)
    for _ in range(60 * 13):
        ws.update(1 / 60, muffled=1.0)
    check("weather sounds: far thunder rumbles, quieter", ws.heard[-1][1] == "thunder_far"
          and ws.heard[-1][2] < ws.heard[0][2] and max(ws.levels.values()) < 0.01)
    ws.stop()
    check("weather sounds: synthesized", len(procgen.samples("thunder", 0)) > 22050 * 4
          and len(procgen.samples("amb_rain_roof")) == 12 * 22050)


def test_hud():
    """Every andopy_gui.hud widget drawn on one screen (tests/games/hud_gallery.py)."""
    gallery = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hud_gallery.py")
    r = harness.run(gallery, frames=8, size=(960, 600), save={6: shot("hud_gallery.png")})
    s = r.globals["state"]
    check("hud: the gallery drew every frame", r.frames == 8 and s["drawn"] == 8)
    check("hud: numbers, bars and arcs keep their state", len(s["numbers"].items) == 3
          and s["bar"].ghost > s["bar"].value and len(s["arcs"].hits) == 2 and s["cool"].fraction > 0.9)
    check("hud: four status icons in a row", s["icons_end"] > 300 + 4 * 30)
    img = np.asarray(pngio.read_png(shot("hud_gallery.png")), dtype=int)
    reds = (img[..., 0] - img[..., 1] > 100).sum()
    check("hud: the gallery is drawn, red arcs and numbers and all", busy(shot("hud_gallery.png")) > 12
          and reds > 200)
    from andopy_gui import hud
    from procibattle.hud import DamageNumbers as Same
    check("hud: the bookkeeping is procibattle's", hud.DamageNumbers is Same)


def test_tales():
    """Lanternwick Tales: a generated quest chain played to its end through the game's own talk box."""
    from procibattle import story

    seen = {"acts": 0}

    def begin(view, g):
        g["begin"]("Silver Tongue", "relic", 5)
        seen["menu_ok"] = g["game"]["state"] == "play"

    def say(g, name, want, prefer):
        s = g["game"]
        g["travel"](g["where"](name))
        g["speak"](name)
        path = story._path(s["ch"]["talks"][name], s["st"], want, prefer)
        if path is None:
            s["box"].close()
            return
        for pos in path:
            if s["box"].conv is None:
                break
            s["box"].skip()
            s["box"].choose(max(pos, 0))
        s["box"].close()

    def act(view, g, prefer=("spared",)):
        s = g["game"]
        if s["state"] != "play":
            return
        seen["acts"] += 1
        s["box"].close()
        st = s["st"]
        seen["journal"] = max(seen.get("journal", 0), len(st.journal.log()))
        for q in st.journal.available():
            return say(g, q["giver"], f"start:{q['id']}", prefer)
        for q in st.journal.active():
            if q["state"] == "ready":
                return say(g, q["giver"], f"done:{q['id']}", prefer)
            o = g["current"](q)
            if o["type"] == "talk":
                return say(g, o["target"], f"notify:talk:{o['target']}", prefer)
            key = next(k for k, v in s["ch"]["places"].items() if v == o["place"])
            if key != s["at"]:
                return g["travel"](key)
            for label, kind, job in g["chores"]():
                if job is o:
                    seen.setdefault("chores", set()).add(kind)
                    return g["chore"](kind, job)
            return g["travel"]("town" if key != "town" else "wilds")

    def listen(view, g):
        s = g["game"]
        s["box"].close()
        g["travel"]("town")
        g["speak"](s["ch"]["cast"]["patron"]["name"])
        seen["typing"] = s["box"].typing

    def check_box(view, g):
        s = g["game"]
        box = s["box"]
        seen["options"] = [o["text"] for o in box.conv.options] if box.conv else []
        sp = box.speech
        seen["spoken"] = sp is not None and sp.made != sp.text and sp.seconds > 0.5 \
            and 0 < int(box.shown) == sp.chars_at(box._t) and box.conv.speaker in box.voices.cast
        chirps = g["talk"].Voices(mode="blip", every=2)
        chirps.typed("Ann", "Hello there", 0, 11)
        seen["blips"] = chirps._count

    def ward_takes(view, g):
        s = g["game"]
        seen["ward_up"] = s["ward"].up and not g["raise_ward"]()        # W raised it; it doesn't stack
        g["hurt"](10, "test")
        seen["soaked"] = s["hp"] == s["max_hp"] and s["warded"] == 10

    def ward_breaks(view, g):
        s = g["game"]
        g["hurt"](20, "test")                                           # 8 left in the ward: 12 get through
        seen["ward_broke"] = not s["ward"].up and s["hp"] == s["max_hp"] - 12 and s["ward"].cooldown_left > 0
        s["hp"] = s["max_hp"]
        s["ghost"].set(s["hp"])

    script = {k: [act] for k in range(12, 330) if not 20 <= k < 32}
    script.update({6: [begin], 8: [("keydown", "w")], 9: [("keyup", "w"), ward_takes], 11: [ward_breaks],
                   20: [listen], 30: [check_box]})
    r = harness.run("lanternwick_tales.py", frames=340, size=(1000, 640), script=script,
                    save={4: shot("tales_menu.png"), 10: shot("tales_ward.png"), 29: shot("tales_talk.png"),
                          338: shot("tales_end.png")})
    s = r.globals["game"]
    check("tales ran", r.frames == 340)
    check("tales: Begin starts a tale", seen.get("menu_ok"))
    check("tales: a line types itself out", seen.get("typing"))
    check("tales: the talk box offers its options", len(seen.get("options", [])) >= 2)
    check("tales: people speak a made-up language, the text keeping time", seen.get("spoken"))
    check("tales: blip voices chirp along as letters appear", seen.get("blips") == 10)
    check("tales: the journal lists what's under way", seen.get("journal", 0) >= 1)
    check("tales: W raises a ward that soaks the blows, then breaks and rests",
          seen.get("ward_up") and seen.get("soaked") and seen.get("ward_broke"))
    check("tales: fights and searches", {"fight", "boss", "search"} <= seen.get("chores", set()))
    check("tales: the tale reaches its ending", s["state"] == "ending" and s["ending"]["title"] == "The Hidden Way")
    check("tales: the choice was made in the talk", "spared" in s["st"].flags)
    check("tales: the menu, the ward, the talk and the ending are drawn", busy(shot("tales_menu.png")) > 8
          and busy(shot("tales_ward.png")) > 15
          and busy(shot("tales_talk.png")) > 15 and busy(shot("tales_end.png")) > 15)


# --------------------------------------------------------------------------- the games

def test_fps():
    def started(view, g):
        g["game"]["started"] = g["game"]["state"]

    def brawl(view, g):  # a bolt lands on a foe right beside you, and it hits back
        s = g["game"]
        foe = next(f for f in s["foes"] if f["state"] != "dead")
        foe["state"], foe["pos"], foe["hp"], foe["cool"] = "chase", s["pos"] + (1.2, 0.0, 0.0), 500, 0.0
        s["bolts"].append({"pos": foe["pos"] + (0.0, 0.5, 0.0), "vel": np.zeros(3), "life": 1.0})
        s["hp"], s["brawl"] = 100, foe

    # the Descend button, by touch, through Dear ImGui
    r = harness.run("fps_crypt.py", frames=90, save={4: shot("fps_menu.png"), 60: shot("fps_play.png"),
                                                       90: shot("fps_after.png")},
                    script={5: [("down", 480, 412)], 7: [("up", 480, 412)], 9: [started],
                            20: [("keydown", "w")], 60: [("keyup", "w"), ("keydown", "space")],
                            70: [brawl]})
    s = r.globals["game"]
    check("fps ran every frame", r.frames == 90)
    check("fps: a hit pops a damage number", s["brawl"]["hp"] < 500 and len(s["numbers"].items) == 1
          and s["numbers"].items[0]["amount"] == 500 - s["brawl"]["hp"])
    check("fps: being hit shows where from, and the health bar keeps a ghost", s["hp"] < 100
          and len(s["arcs"].hits) == 1 and s["ghost"].ghost > s["ghost"].value)
    check("fps: firing opens the crosshair", s["spread"].value > s["spread"].rest)
    check("fps: the Descend button starts a level", s.get("started") in ("loading", "play") and s["state"] == "play")
    check("fps: a level has foes, doors and lights", s["foes"] and s["lights"])
    check("fps: walking moves you", s["seen"] and len(s["seen"]) > 4)
    check("fps: firing launches bolts", s["bolts"] or s["flashes"] or s["cool"] > 0)
    check("fps: frames show the level", busy(shot("fps_play.png")) > 10)
    tune = r.globals["music"]["tune"]
    foe = s["foes"][0]
    foe["state"], foe["pos"] = "chase", s["pos"] + (1.5, 0.0, 0.0)  # a foe right beside you
    r.globals["step"](0.05)
    for _ in range(40):
        tune.update(0.05)
    check("fps: the dungeon music turns to danger as a foe closes in", isinstance(tune, procgen.AdaptiveMusic)
          and tune.conductor.wanted > 0.7 and tune.layer == "danger")


def test_fps_ward():
    """Crypt Crawler's ward: R raises it, a foe's blow bursts on it in blue flame and you take nothing."""
    seen = {}

    def brawl(view, g):
        s = g["game"]
        seen["cast"] = s["ward"].up
        foe = next(f for f in s["foes"] if f["state"] != "dead")
        foe["state"], foe["pos"], foe["hp"], foe["cool"] = "chase", s["pos"] + (0.0, 0.0, -1.3), 500, 0.0
        s["yaw"], s["pitch"], s["hp"] = 0.0, -10.0, 100

    def struck(view, g):
        s = g["game"]
        seen["flares"] = [fx["sheet"] is g["procgen"].effect("shield_flare") for fx in s["fx"].live]
        seen["hits"] = len(s["ward"].hits)

    r = harness.run("fps_crypt.py", frames=95, save={80: shot("fps_ward.png")},
                    script={5: [("down", 480, 412)], 7: [("up", 480, 412)], 40: [("keydown", "r")],
                            42: [("keyup", "r")], 50: [brawl], 80: [struck]})
    s = r.globals["game"]
    check("fps ward: R raises the ward", seen.get("cast"))
    check("fps ward: blows land on the ward, not you", s["hp"] == 100 and s["ward"].value < 45)
    check("fps ward: and burst in blue flame", any(seen.get("flares", [])) or seen.get("hits"))
    check("fps ward: the frame shows it", busy(shot("fps_ward.png")) > 10)


def test_fps_texel():
    """Crypt Crawler's texel look: the level and its marks splatted, foes drawn blocky over them."""
    seen = {}

    def pick(view, g):
        g["menu"]["look"], g["menu"]["blocky"] = 2, True

    def playing(view, g):
        lk = g["gpu"].get("look")
        seen["look"] = lk is not None and lk.blocky == 3 and lk.splatter.size == 128
        seen["splats"] = lk is not None and lk.stats["grid"] > 5000
        s = g["game"]
        foe = next(f for f in s["foes"] if f["state"] != "dead")
        foe["state"], foe["pos"], foe["hp"], foe["cool"] = "idle", s["pos"] + (0.0, 0.0, 2.5), 500, 1.0
        s["pitch"], seen["foe"] = -20.0, foe
        g["gpu"]["marks"].add("scorch", s["pos"][0], s["pos"][2], size=0.8)
        seen["objects"] = len(lk.scene.items)

    def marked(view, g):
        lk = g["gpu"]["look"]
        seen["marks_in"] = len(lk.scene.items) == seen["objects"]       # marks replaced, not stacked up
        seen["same_id"] = len(set(lk.scene._ids.values())) == 1         # the marks are the level's object

    def begin(view, g):
        from andopy_gui import imgui
        seen["undo"] = _press(imgui, "Descend")

    harness.run("fps_crypt.py", frames=70, script={3: [pick], 5: [begin], 6: [lambda view, g: seen["undo"]()],
                                                   50: [playing], 60: [marked]},
                save={49: shot("fps_texel.png"), 70: shot("fps_texel_foe.png")})
    check("fps texel: the menu's look gives the level a texel look", seen.get("look") and seen.get("splats"))
    check("fps texel: new marks go into the probes as part of the level", seen.get("marks_in")
          and seen.get("same_id"))
    check("fps texel: frames show the splatted level", busy(shot("fps_texel.png")) > 10
          and busy(shot("fps_texel_foe.png")) > 10)


def test_fps_mouse():
    """Crypt Crawler with keyboard and mouse: the mouse locks in play and looks, buttons fire and use, Esc
    frees it, and a click takes it back; the touch sticks take no fingers."""
    seen = {}

    def pick(view, g):
        g["ctl"].set_mode("mouse", save_it=False)

    def playing(view, g):
        s = g["game"]
        seen["locked"] = view.pointer_locked and g["pad"].suspended
        seen["regions_off"] = not g["pad"].regions_on
        seen["yaw"], seen["pitch"] = s["yaw"], s["pitch"]

    def looked(view, g):
        s = g["game"]
        seen["turned"] = s["yaw"] < seen["yaw"] - 5 and s["pitch"] < seen["pitch"]
        seen["bolts"] = len(s["bolts"]) + len(s["flashes"])

    def fired(view, g):
        s = g["game"]
        seen["fired"] = len(s["bolts"]) + len(s["flashes"]) > seen["bolts"] or s["cool"] > 0

    def escaped(view, g):
        seen["freed"] = not view.pointer_locked and not g["pad"].suspended and g["pause"].on

    def relocked(view, g):
        seen["relocked"] = view.pointer_locked and not g["pause"].on

    harness.run("fps_crypt.py", frames=64, script={
        3: [pick], 5: [("down", 480, 412)], 7: [("up", 480, 412)], 40: [playing],
        41: [("mouse", "motion", {"dx": 60.0, "dy": 25.0})], 43: [looked],
        44: [("mouse", "press", {"b": 1})], 50: [("mouse", "release", {"b": 1}), fired],
        52: [("key", "Escape")], 54: [escaped], 56: [("key", "Escape")], 60: [relocked]},
        save={39: shot("fps_mouse_menu.png"), 48: shot("fps_mouse.png")})
    check("fps mouse: the mouse locks in play; the touch regions are off", seen.get("locked")
          and seen.get("regions_off"))
    check("fps mouse: moving the mouse looks around", seen.get("turned"))
    check("fps mouse: the left button fires", seen.get("fired"))
    check("fps mouse: Esc frees the mouse and pauses, and going on locks it again", seen.get("freed")
          and seen.get("relocked"))


def test_voxel_mouse():
    """Blockhaven with keyboard and mouse: locked in play, the wheel picks from the hotbar, the mouse looks,
    the left button mines; the bag frees the mouse."""
    seen = {}

    def start(view, g):
        g["ctl"].set_mode("mouse", save_it=False)
        g["game"]["state"] = "loading"
        g["game"]["loader"] = g["procgen"].Loader(g["new_world"](5), "x")

    def ready(view, g):
        s = g["game"]
        seen["locked"] = view.pointer_locked
        seen["sel"], seen["yaw"] = s["sel"], s["yaw"]

    def looked(view, g):
        s = g["game"]
        seen["picked"] = s["sel"] == (seen["sel"] + 1) % g["HOTBAR"]
        seen["turned"] = s["yaw"] < seen["yaw"] - 5
        seen["mining"] = s["swing"] > 0 or s["mine"] is not None or s["cool"] > 0

    def bag(view, g):
        seen["freed"] = g["game"]["bag"] and not view.pointer_locked

    harness.run("voxel_survival.py", frames=48, script={
        2: [start], 30: [ready], 31: [("mouse", "wheel", {"d": -1.0}), ("mouse", "motion", {"dx": 70.0, "dy": 160.0}),
                                      ("mouse", "press", {"b": 1})],
        36: [looked, ("mouse", "release", {"b": 1})], 38: [("key", "e")], 42: [bag]},
        save={35: shot("voxel_mouse.png")})
    check("voxel mouse: the mouse locks in play", seen.get("locked"))
    check("voxel mouse: the wheel picks, the mouse looks, the left button mines", seen.get("picked")
          and seen.get("turned") and seen.get("mining"))
    check("voxel mouse: the bag frees the mouse", seen.get("freed"))


def test_rts():
    def select_army(view, g):
        w = g["world"]
        w["selected"] = [u for u in g["alive"](w["units"]) if u["team"] == "blue"]
        w["before"] = [u["pos"].copy() for u in w["selected"]]
        w["target0"] = list(w["target"])

    def box_on(view, g):
        g["world"]["box"] = True
        g["world"]["selected"] = []

    def field(view, g):
        g["start_battle"]("field", 5)

    r = harness.run("rts_skirmish.py", frames=160, dt=1 / 15, save={3: shot("rts_menu.png"), 150: shot("rts.png")},
                    script={4: [field], 10: [select_army],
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
    check("rts: the first screen offers the maps", busy(shot("rts_menu.png")) > 3)
    tune = r.globals["gpu"]["music"]
    tune.calm()
    blue = next(u for u in r.globals["alive"](w["units"]) if u["team"] == "blue")
    red = next(u for u in r.globals["alive"](w["units"]) if u["team"] != "blue")
    red["pos"] = blue["pos"] + (6.0, 0.0, 0.0)                # an enemy at the door
    r.globals["step"](0.05)
    for _ in range(40):
        tune.update(0.05)
    check("rts: the music climbs from calm as the enemy comes near", tune.score.layers == ["calm", "tension", "battle"]
          and tune.conductor.wanted >= 0.4 and tune.layer != "calm")
    before = w["credits"]["blue"] = 1000.0
    check("rts: training costs credits", r.globals["train"]("blue", "rifle") and w["credits"]["blue"] < before)


def test_rts_mouse():
    """Skirmish with keyboard and mouse: a left drag draws a box and picks the units in it, a right click
    orders them there, a left click on open ground lets them go, and the wheel zooms."""
    seen = {}

    def field(view, g):
        g["ctl"].set_mode("mouse", save_it=False)
        g["start_battle"]("field", 5)

    def before(view, g):
        w = g["world"]
        w["selected"] = []
        seen["zoom"] = w["zoom"]

    def boxed(view, g):
        w = g["world"]
        seen["picked"] = len(w["selected"]) > 0 and not w["box"]
        seen["at"] = [u["pos"].copy() for u in w["selected"]]
        seen["units"] = list(w["selected"])

    def ordered(view, g):
        moved = [float(np.linalg.norm(u["pos"] - p)) for u, p in zip(seen["units"], seen["at"])]
        seen["moved"] = bool(moved) and max(moved) > 5
        seen["kept"] = len(g["world"]["selected"]) == len(seen["units"])
        seen["zoomed"] = g["world"]["zoom"] < seen["zoom"]

    def let_go(view, g):
        seen["let_go"] = g["world"]["selected"] == []

    harness.run("rts_skirmish.py", frames=110, dt=1 / 15, script={
        4: [field], 10: [before],
        11: [("down", 10, 10)], 12: [("move", 400, 300)], 13: [("move", 950, 470)], 14: [("up", 950, 470)],
        16: [boxed], 17: [("mouse", "motion", {"x": 700, "y": 150}), ("mouse", "press", {"b": 3})],
        18: [("mouse", "release", {"b": 3}), ("mouse", "wheel", {"x": 480, "y": 200, "d": 2})],
        90: [ordered], 92: [("down", 700, 120)], 93: [("up", 700, 120)], 96: [let_go]},
        save={60: shot("rts_mouse.png")})
    check("rts mouse: a left drag picks the units in its box", seen.get("picked"))
    check("rts mouse: a right click orders them there, keeping them picked", seen.get("moved") and seen.get("kept"))
    check("rts mouse: the wheel zooms", seen.get("zoomed"))
    check("rts mouse: a left click on open ground lets them go", seen.get("let_go"))


def test_factory_mouse():
    """Tinmarsh Works with a mouse: the wheel zooms, the right button turns the piece to build."""
    seen = {}

    def pick(view, g):
        g["ctl"].set_mode("mouse", save_it=False)

    def ready(view, g):
        while not g["gpu"]["loader"].run():          # the sprite sheets (quick once they're cached)
            pass
        seen["zoom"], seen["dir"] = g["game"]["zoom"], g["game"]["dir"]

    def after(view, g):
        game = g["game"]
        seen["ok"] = (game["zoom"] > seen["zoom"], game["dir"] != seen["dir"], not g["pad"].regions_on)

    harness.run("factory_2d.py", frames=60, script={
        2: [pick], 50: [ready], 51: [("mouse", "wheel", {"x": 600, "y": 300, "d": 1}),
                                     ("mouse", "press", {"x": 600, "y": 300, "b": 3})],
        52: [("mouse", "release", {"x": 600, "y": 300, "b": 3})], 54: [after]})
    check("factory mouse: the wheel zooms and a right click turns", all(seen.get("ok", ())))


def test_rts_radio():
    """Skirmish's radio: units answer when picked and ordered, report in position, call fire on them and
    cheer a kill, each kind in its own voice; the base's voice reports attacks, losses, waves and the end."""
    seen = {}

    def field(view, g):
        g["start_battle"]("field", 5)

    def pick(view, g):  # a box round the whole screen: the units on it are picked, and one answers
        g["box_select"](0, 0, 5000, 5000)
        seen["picked"] = list(g["radio"].asked)

    def arrive(view, g):  # a short move order, carried out next step
        w = g["world"]
        u = w["selected"][0]
        u["goal"] = u["pos"] + (0.5, 0.0, 0.0)
        w["order"] = {"pos": u["goal"].copy(), "t": 0.0, "units": [u], "done": False}

    def kill(view, g):
        w = g["world"]
        seen["ordered"] = list(g["radio"].asked)
        blue = next(u for u in g["alive"](w["units"]) if u["team"] == "blue")
        red = next(u for u in g["alive"](w["units"]) if u["team"] == "red")
        red["pos"] = blue["pos"] + (8.0, 0.0, 0.0)
        g["hit"](red, 10000, "blue")
        w["blue"] = blue

    def hurt(view, g):
        g["hit"](g["world"]["blue"], 1, "red")

    def base(view, g):
        hq = next(b for b in g["world"]["buildings"] if b["team"] == "blue" and b["kind"] == "hq")
        g["hit"](hq, 1, "red")

    def on_air(view, g):
        seen["on_air"] = g["radio"].now

    def lost(view, g):
        g["hit"](g["world"]["blue"], 10000, "red")

    def wave(view, g):
        w = g["world"]
        seen["fought"] = list(g["radio"].asked)
        for u in g["alive"](w["units"]):
            if u["team"] == "red":
                u["goal"], u["target"] = None, None
        w["wave"], w["ai_t"], w["time"] = 0, 0.0, 200.0
        for k in range(8):
            g["spawn"]("red", "rifle", 120.0 + k, 40.0)
        g["enemy_ai"](0.1)

    def win(view, g):
        w = g["world"]
        for b in w["buildings"]:
            if b["team"] == "red":
                b["hp"] = 0
        g["step"](0.05)

    r = harness.run("rts_skirmish.py", frames=110, dt=1 / 15, save={24: shot("rts_radio.png")},
                    script={4: [field], 10: [pick], 12: [("down", 700, 150), ("up", 700, 150)], 14: [arrive],
                            18: [kill], 20: [hurt], 22: [base], 24: [on_air], 80: [lost], 82: [wave], 100: [win]})
    asked, labels = r.globals["radio"].asked, {u["label"] for u in r.globals["UNITS"].values()}
    barks = r.globals["voices"].BARKS
    adviser = r.globals["ADVISER"]

    def heard(log, who, lines):
        return any((who is None or w in who) and line in lines for w, line in log)

    check("rts radio ran", r.frames == 110)
    check("rts radio: a picked unit answers", heard(seen.get("picked", []), labels, barks["select"]))
    check("rts radio: an order is answered", heard(seen.get("ordered", []), labels, barks["move"]))
    check("rts radio: in position, it says so", heard(seen.get("ordered", []), labels, barks["done"]))
    fought = seen.get("fought", [])
    check("rts radio: a kill is cheered", heard(fought, labels, barks["kill"]))
    check("rts radio: a unit under fire calls it", heard(fought, labels, barks["hurt"]))
    check("rts radio: the base calls an attack on it", heard(fought, {"HQ"}, adviser["base"]))
    check("rts radio: a line is on the air, with its subtitle", seen.get("on_air") is not None
          and busy(shot("rts_radio.png")) > 10)
    lost_lines = [line.format(what="rifleman") for line in adviser["lost"]] + \
        [line.format(what=u["label"].lower()) for u in r.globals["UNITS"].values() for line in adviser["lost"]]
    check("rts radio: a unit lost is reported", heard(asked, {"HQ"}, lost_lines))
    check("rts radio: an enemy wave is called", heard(asked, {"HQ"}, adviser["wave"]))
    check("rts radio: and the victory", heard(asked, {"HQ"}, adviser["win"]))

def test_rts_arena():
    def bunker(view, g):
        g["start_battle"]("bunker", 3)

    def send(view, g):  # a tank to a resource site it can't see from where it is: walls in the way
        w = g["world"]
        a = w["arena"]
        tank = next(u for u in w["units"] if u["team"] == "blue" and u["tank"])
        here = (tank["pos"][0], tank["pos"][2])
        site = next(r["pos"] for r in a.resources if r["owner"] is None and not a.line_clear(here, r["pos"]))
        tank["goal"], tank["hunt"] = np.array([site[0], 0.0, site[1]]), False
        w["tank"], w["start"], w["goal"], w["track"] = tank, tank["pos"].copy(), tank["goal"].copy(), []
        w["selected"] = [tank]

    def follow(view, g):
        w = g["world"]
        w["track"].append(w["tank"]["pos"].copy())
        w["target"] = [float(w["tank"]["pos"][0]), float(w["tank"]["pos"][2])]

    script = {2: [bunker], 12: [send]}
    for k in range(13, 400, 4):
        script.setdefault(k, []).append(follow)
    r = harness.run("rts_skirmish.py", frames=400, dt=1 / 10, save={200: shot("rts_arena.png")}, script=script)
    g = r.globals
    w = g["world"]
    a = w["arena"]
    check("rts arena ran", r.frames == 400 and a is not None)
    check("rts arena: refineries stand on resource sites",
          all(any(math.hypot(b["pos"][0] - s["pos"][0], b["pos"][2] - s["pos"][1]) < 1 for s in a.resources)
              for b in w["buildings"] if b["kind"] == "refinery"))
    track = w["track"]
    check("rts arena: the tank stays out of the walls", track and all(a.walkable(p[0], p[2]) for p in track))
    goal = w["goal"]
    start_d = math.hypot(w["start"][0] - goal[0], w["start"][2] - goal[2])
    end = track[-1]
    check("rts arena: the tank finds its way round the walls", math.hypot(end[0] - goal[0], end[2] - goal[2])
          < start_d * 0.5 and not a.line_clear((w["start"][0], w["start"][2]), (goal[0], goal[2])))
    check("rts arena: frames show the level", busy(shot("rts_arena.png")) > 10)
    check("rts arena: a refinery can't go just anywhere", g["site_for"]("refinery", *g["HOMES"]["blue"]) is None)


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

    seen = {}

    def quarry(view, g):  # the work: no pickaxe, then one; mine a vein, pick redleaf, sell to the smith
        s = g["game"]
        rock = next(k for k, w in enumerate(s["works"]) if w["source"] == "copper_vein")
        herb = next(k for k, w in enumerate(s["works"]) if w["source"] == "redleaf_patch")
        g["start_work"](rock)
        seen["refused"] = s["job"] is None
        s["pickaxe"], gold = True, s["gold"]
        for k in (rock, herb):
            s["pos"] = s["works"][k]["pos"] + (1.5, 0, 0)
            seen.setdefault("near", []).append(g["near_work"]() == k)
            g["start_work"](k)
            seen.setdefault("strokes", []).append(s["job"]["n"])
            for _ in range(20):
                g["step_work"](0.5)
        seen["pack"] = dict(s["pack"])
        seen["xp"] = (s["skills"].xp["mining"], s["skills"].xp["herbalism"])
        seen["down"] = s["works"][rock]["down"] > 0 and g["near_work"]() is None
        seen["sold"] = g["sell"](("ore", "fuel", "stone"), "Bram")
        seen["gold"] = s["gold"] - gold
        seen["herbs_kept"] = s["pack"].get("redleaf", 0) > 0
        other = next(k for k, w in enumerate(s["works"]) if w["source"] == "copper_vein" and k != rock)
        s["pos"] = s["works"][other]["pos"] + (1.6, 0, 0.4)
        g["start_work"](other)                 # and leave the hero at it, for the picture
        s["cam_yaw"] = 160
        seen["clip"] = s["job"]["clip"]

    r = harness.run("rpg_village.py", frames=150, save={5: shot("rpg_menu.png"), 40: shot("rpg_village.png"),
                                                          47: shot("rpg_quarry.png"), 150: shot("rpg_camp.png")},
                    script={8: [start],
                            10: [("down", 150, 420)], 11: [("move", 150, 330)],  # push the stick up...
                            30: [("up", 150, 330), walked], 41: [quarry],          # ...for 20 frames
                            60: [to_camp], 61: [("keydown", "w")], 62: [("keydown", "r")], 64: [("keyup", "r")],
                            100: [("keyup", "w"), ("keydown", "space")], 140: [("key", "i")]})
    s = r.globals["game"]
    check("rpg ran", r.frames == 150)
    ward = s["ward"]
    check("rpg: R casts the ward", ward.up or ward.cooldown_left > 0)
    check("rpg: the ward takes the bandits' blows", ward.value < ward.capacity or not ward.up)
    check("rpg: the stick walks the hero", s["walked"] > 2)
    check("rpg: the bandits come for you", any(b["state"] in ("chase", "attack", "dead") for b in s["bandits"]))
    check("rpg: the bag opens", s["bag"])
    check("rpg: item icons were drawn", busy_texture(r.globals["gpu"]["icons"]["potion"]) > 5)
    check("rpg: frames show the village", busy(shot("rpg_village.png")) > 10)
    check("rpg: no mining without a pickaxe", seen.get("refused"))
    check("rpg: the quarry rock and herb patch are in reach", seen.get("near") == [True, True])
    pack = seen.get("pack", {})
    check("rpg: mining gives copper, picking gives redleaf", pack.get("copper_ore", 0) >= 1
          and pack.get("redleaf", 0) >= 1)
    check("rpg: Mining and Herbalism gain xp", min(seen.get("xp", (0, 0))) > 0)
    check("rpg: a mined-out rock rests", seen.get("down"))
    check("rpg: the smith buys ore", seen.get("sold", 0) >= 4 and seen.get("gold") == seen.get("sold")
          and seen.get("herbs_kept"))
    check("rpg: the hero mines with the mine clip", seen.get("clip") == "mine")
    check("rpg: the quarry is drawn", busy(shot("rpg_quarry.png")) > 10)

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


def test_rpg_texel():
    """Thornbury's texel look, picked on the menu: the village under the game's own sky, the tavern and the
    crypt each splatted, the people and beasts blocky."""
    seen = {}

    def pick(view, g):
        g["game"].update(look=2, blocky=True)

    def menu(view, g):
        lk = g["gpu"]["looks"].get(None)
        seen["village"] = lk is not None and lk.stats["grid"] > 10000 and lk.blocky == 3
        g["new_game"]("knight")
        g["go_inside"]("tavern")

    def tavern(view, g):
        lk = g["gpu"]["looks"].get("tavern")
        seen["tavern"] = lk is not None and lk.stats["grid"] > 5000
        g["go_inside"]("crypt")

    def crypt(view, g):
        lk = g["gpu"]["looks"].get("crypt")
        seen["crypt"] = lk is not None and lk.stats["grid"] > 5000
        g["game"]["look"] = 0

    def smooth(view, g):
        seen["smooth"] = g["gpu"]["looks"] == {} or g["texel"]("crypt") is None

    harness.run("rpg_village.py", frames=64, script={4: [pick], 20: [menu], 36: [tavern], 52: [crypt], 60: [smooth]},
                save={19: shot("rpg_texel_village.png"), 35: shot("rpg_texel_tavern.png"),
                      51: shot("rpg_texel_crypt.png")})
    check("rpg texel: the village is splatted under the sky", seen.get("village"))
    check("rpg texel: so are the tavern and the crypt, each with its own probes", seen.get("tavern")
          and seen.get("crypt"))
    check("rpg texel: the smooth look comes back", seen.get("smooth"))
    check("rpg texel: frames show them", all(busy(shot(n)) > 10 for n in
                                             ("rpg_texel_village.png", "rpg_texel_tavern.png", "rpg_texel_crypt.png")))


def test_rpg_mouse():
    """Thornbury with keyboard and mouse: the mouse turns the camera, the left button swings, the right talks
    (and the talk frees the mouse)."""
    seen = {}

    def begin(view, g):
        g["ctl"].set_mode("mouse", save_it=False)
        g["new_game"]("knight")

    def playing(view, g):
        s = g["game"]
        seen["locked"] = view.pointer_locked
        seen["cam"] = s["cam_yaw"]

    def swung(view, g):
        s = g["game"]
        seen["turned"] = s["cam_yaw"] < seen["cam"] - 5
        seen["swung"] = s["attack"] is not None
        npc = next(n for n in s["npcs"] if n["name"] == "Guard Hal")
        s["pos"] = npc["pos"] + np.array([0.0, 0.0, 1.2])

    def talking(view, g):
        s = g["game"]
        seen["talk"] = s["talking"] is not None or s["box"].open_now
        seen["freed"] = not view.pointer_locked

    harness.run("rpg_village.py", frames=40, script={
        8: [begin], 14: [playing], 15: [("mouse", "motion", {"dx": 60.0}), ("mouse", "press", {"b": 1})],
        17: [("mouse", "release", {"b": 1}), swung], 20: [("mouse", "press", {"b": 3})],
        21: [("mouse", "release", {"b": 3})], 26: [talking]}, save={18: shot("rpg_mouse.png")})
    check("rpg mouse: the mouse locks in play and turns the camera", seen.get("locked") and seen.get("turned"))
    check("rpg mouse: the left button swings", seen.get("swung"))
    check("rpg mouse: the right button talks, and the talk frees the mouse", seen.get("talk") and seen.get("freed"))


def test_rpg_crypt():
    """The crypt under Thornbury: its foes, loot, keys and boss come from procibattle.encounters."""
    def down(view, g):
        g["new_game"]("knight")
        s = g["game"]
        s["pos"] = g["CRYPT_MOUTH"].copy()

    def descend(view, g):
        g["game"]["placed"] = sum(len(e["spawns"]) for e in g["gpu"]["crypt_plan"]["encounters"])

    def to_foes(view, g):  # next to the first group that isn't the boss's, and set on fighting
        s, plan, grid = g["game"], g["gpu"]["crypt_plan"], g["gpu"]["crypt_nav"]
        e = next(e for e in plan["encounters"] if e["kind"] != "boss")
        x, _, z = e["spawns"][0]["pos"]
        s["pos"] = np.array(grid.centre(grid.nearest(x + 1.5, 0.0, z, radius=3.0)))
        s["hp"] = s["max_hp"] = 10000
        s["target"] = e["id"]

    def to_loot(view, g):
        s, plan, grid = g["game"], g["gpu"]["crypt_plan"], g["gpu"]["crypt_nav"]
        loot = next(lt for lt in plan["loot"] if not lt["locked"])
        s["pos"] = np.array(grid.centre(grid.nearest(*loot["pos"], radius=3.0)))
        s["loot_id"], s["gold_before"] = loot["id"], s["gold"]

    r = harness.run("rpg_village.py", frames=200, save={30: shot("rpg_crypt.png"), 120: shot("rpg_crypt_fight.png")},
                    script={8: [down], 10: [("key", "f")], 12: [descend], 40: [to_foes],
                            50: [("keydown", "space")], 150: [("keyup", "space")], 160: [to_loot],
                            163: [("key", "f")]})
    s, gpu = r.globals["game"], r.globals["gpu"]
    check("rpg crypt ran", r.frames == 200)
    check("rpg: TALK at the crypt's mouth goes down", s["inside"] == "crypt")
    check("rpg: every placed foe is in the crypt", len(s["crypt_foes"]) == s["placed"] > 3)
    check("rpg: the crypt's quest names the boss", isinstance(r.globals["slay_target"](), str))
    check("rpg: walking into a room wakes its foes", s["target"] in s["awake"])
    group = [b for b in s["crypt_foes"] if b["enc"] == s["target"]]
    check("rpg: the crypt's foes come and fight", all(b["state"] != "idle" for b in group))
    check("rpg: they can be struck down", any(b["state"] == "dead" for b in group))
    check("rpg: loot opens", s["loot_id"] in s["opened"])
    check("rpg: the crypt is drawn", busy(shot("rpg_crypt.png")) > 10)
    check("rpg: the crypt's floor is walkable", gpu["crypt_nav"].nearest(*gpu["crypt_stairs"]) is not None)


def test_rpg_beasts():
    """Thornbury's beasts and moves: a dog adopted from Sella that heels, sits, bites, swims and comes indoors;
    the strider hired and ridden; the calf coaxed home past the raptors; the grazers and the flock; and the
    lookout climbed on the keys, dived from, and the swim ashore."""
    seen = {}

    def run(g, seconds, each=None):
        for _ in range(int(seconds * 30)):
            g["step"](1 / 30)
            if each and each():
                return True
        return False

    def talk(g):
        g["tapped"].add("f")
        g["step"](1 / 30)
        g["tapped"].clear()

    def calm(g):
        for b in g["game"]["bandits"] + g["game"]["wolves"]:
            b.update(state="dead", hp=0)

    def adopt(view, g):
        g["new_game"]("knight")
        s = g["game"]
        s["gold"] = 100
        seen["sella"] = any(n["name"].startswith("Sella") for n in s["npcs"])
        s["pos"] = g["YARD"] + (-4.0, 0, 3.0)
        g["adopt"]("shepherd")
        dog = s["pets"]["shepherd"]
        s["cam_yaw"] = 200.0
        run(g, 2)
        s["pos"] = np.array([10.0, 0.0, 9.0])
        run(g, 6)
        seen["heels"] = float(np.linalg.norm(dog.pos - s["pos"])) < 3.5
        seen["others_stay"] = s["pets"]["terrier"].staying and np.linalg.norm(s["pets"]["terrier"].pos - g["YARD"]) < 9
        run(g, 1.5)
        seen["sits"] = dog.clip in ("sit", "scratch", "sniff", "wag", "play")
        seen["near_pat"] = s["near"] == ("pat", None)
        talk(g)
        seen["wag"] = dog.act == "wag"
        wolf = next(b for b in s["wolves"] if b["kind"] == "wolf")
        wolf.update(pos=s["pos"] + (6.0, 0, 0), home=s["pos"] + (6.0, 0, 0), state="chase")
        s["hp"] = s["max_hp"] = 10000
        seen["bites"] = run(g, 8, lambda: wolf["hp"] < 30)
        calm(g)
        g["go_inside"]("tavern")
        run(g, 1)
        seen["indoors"] = float(np.linalg.norm(dog.pos - s["pos"])) < 3.0
        g["go_inside"](None)
        s["pos"] = g["YARD"] + (-3.0, 0, 4.0)
        s["cam_yaw"], s["cam_pitch"] = 20.0, 14.0
        run(g, 3)

    def ride(view, g):
        s = g["game"]
        s["pos"] = g["STRIDER"] + (-1.6, 0, 0.6)
        run(g, 0.1)
        talk(g)
        seen["refused"] = s["mode"] is None and "Sella" in s["msg"]
        s["hired"] = True
        talk(g)
        seen["mounted"] = s["mode"] == "ride"
        s["cam_yaw"] = 90.0
        g["keys"].add("w")                 # west, across the village's south side
        s["pos"] = np.array([30.0, 0.0, 9.0])
        a = s["pos"].copy()
        run(g, 1.0)
        seen["rides"] = float(np.linalg.norm(s["pos"] - a)) > 8 and np.allclose(s["strider"]["pos"], s["pos"])
        seen["ride_clip"] = g["hero_pose"]()[0]
        s["cam_yaw"], s["cam_pitch"] = 40.0, 12.0

    def off(view, g):
        s = g["game"]
        g["keys"].discard("w")
        run(g, 0.2)
        talk(g)
        seen["off"] = s["mode"] is None and np.linalg.norm(s["strider"]["pos"] - s["pos"]) < 2.5

    def calf(view, g):
        s = g["game"]
        seen["raptors"] = sum(b["kind"] == "raptor" for b in s["wolves"])
        s["st"].journal.start("calf")
        s["pos"] = s["calf"].pos + (2.0, 0, 0)
        run(g, 0.1)
        talk(g)
        run(g, 0.1)
        seen["found"] = (s["calf_state"], g["todo"]("calf"))
        s["cam_yaw"], s["cam_pitch"] = 60.0, 10.0

    def home(view, g):
        s = g["game"]
        start = s["calf"].pos.copy()
        s["pos"] = s["pos"] + (12.0, 0, 0)
        run(g, 4)
        seen["follows"] = float(np.linalg.norm(s["calf"].pos - start)) > 5
        s["pos"] = g["YARD"].copy()
        run(g, 5)                          # too far behind: she turns up beside you
        g["catch_up"]()
        seen["home"] = (s["calf_state"], g["quest"]("calf"))
        s["pos"] = g["MEADOW"] + (9.5, 0, 6.0)
        s["cam_yaw"], s["cam_pitch"] = 60.0, 10.0
        run(g, 1)

    def flock(view, g):
        s = g["game"]
        small = [b for b in s["herd"] if not b["wide"]]
        seen["herd"] = (len(s["herd"]) - len(small), len(small))
        s["pos"] = small[0]["pos"] + (1.5, 0, 0)
        run(g, 1.5)
        seen["scatter"] = min(float(np.linalg.norm(b["pos"] - s["pos"])) for b in small) > 3.0
        big = s["herd"][0]
        s["pos"] = big["pos"] + (0.5, 0, 0.1)
        g["keys"].add("w")
        run(g, 0.5)
        g["keys"].discard("w")
        seen["solid"] = float(np.linalg.norm((s["pos"] - big["pos"])[[0, 2]])) > 1.5
        s["pos"] = g["LADDER"] + (0.8, 0, 0)
        run(g, 0.1)
        talk(g)
        seen["ladder"] = s["mode"] == "ladder"
        g["keys"].add("w")
        run(g, 1.2)
        seen["climbs"] = (s["pos"][1] > 1.0, g["hero_pose"]()[0])
        s["cam_yaw"], s["cam_pitch"] = 60.0, 10.0

    def deck(view, g):
        s = g["game"]
        seen["top"] = run(g, 6, lambda: s["mode"] == "deck")
        g["keys"].discard("w")
        s["cam_yaw"], s["cam_pitch"] = 20.0, 5.0
        s["pos"][0] = g["LOOKOUT"][0] - 0.6
        run(g, 0.1)
        seen["edge"] = s["near"] == ("dive", None)
        talk(g)
        seen["dives"] = s["mode"] == "dive"
        run(g, 0.75)

    def swim(view, g):
        s = g["game"]
        seen["in"] = run(g, 2, lambda: s["mode"] == "swim")
        seen["treads"] = g["hero_pose"]()[0]
        s["cam_yaw"], s["cam_pitch"] = 90.0, 18.0
        g["keys"].add("w")
        run(g, 1.5)
        seen["swims"] = (s["mode"], g["hero_pose"]()[0], abs(float(s["pos"][1]) - g["POND_LEVEL"]) < 1e-6)
        run(g, 1.0)
        dog = s["pets"]["shepherd"]
        seen["dog_swims"] = run(g, 4, lambda: dog.clip == "swim")

    def ashore(view, g):
        s = g["game"]
        seen["ashore"] = run(g, 15, lambda: s["mode"] is None)
        g["keys"].discard("w")
        run(g, 0.2)
        seen["ground"] = abs(float(s["pos"][1]) - g["height"](s["pos"][0], s["pos"][2])) < 1e-3
        s["pos"] = np.array([30.0, 0.0, 6.0]) + (0, 0, 1.5)
        s["talking"], s["shop"] = "Sella the beastkeeper", True

    r = harness.run("rpg_village.py", frames=60, size=(960, 600),
                    script={6: [adopt], 10: [ride], 14: [off], 18: [calf], 22: [home], 26: [flock], 30: [deck],
                            34: [swim], 38: [ashore]},
                    save={7: shot("rpg_yard.png"), 11: shot("rpg_strider.png"), 19: shot("rpg_calf.png"),
                          23: shot("rpg_meadow.png"), 27: shot("rpg_ladder.png"), 31: shot("rpg_dive.png"),
                          35: shot("rpg_swim.png"), 42: shot("rpg_sella.png")})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("rpg beasts ran", r.frames == 60)
    check("rpg: Sella keeps the yard", seen.get("sella") and seen.get("others_stay"))
    check("rpg: the dog comes to heel, then sits", seen.get("heels") and seen.get("sits"))
    check("rpg: TALK makes a fuss of it", seen.get("near_pat") and seen.get("wag"))
    check("rpg: the dog bites a wolf that's after you", seen.get("bites"))
    check("rpg: it comes into the tavern with you", seen.get("indoors"))
    check("rpg: the strider is hired before it's ridden", seen.get("refused") and seen.get("mounted"))
    check("rpg: the strider carries you, fast", seen.get("rides") and seen.get("ride_clip") == "ride_fast")
    check("rpg: and you get off beside it", seen.get("off"))
    check("rpg: two raptors hunt near the calf", seen.get("raptors") == 2)
    check("rpg: the calf is coaxed", seen.get("found") == ("found", "Lead her home to Sella's yard"))
    check("rpg: she follows you home", seen.get("follows") and seen.get("home") == ("home", "ready"))
    check("rpg: grazers, solid ones, and a flock that scatters", seen.get("herd") == (3, 6) and seen.get("solid")
          and seen.get("scatter"))
    check("rpg: W climbs the ladder", seen.get("ladder") and seen.get("climbs") == (True, "ladder_up"))
    check("rpg: onto the deck, and off its edge in a dive", seen.get("top") and seen.get("edge")
          and seen.get("dives"))
    check("rpg: into the pond, treading water, then swimming", seen.get("in") and seen.get("treads") == "tread"
          and seen.get("swims") == ("swim", "swim", True))
    check("rpg: the dog swims after you", seen.get("dog_swims"))
    check("rpg: and out the other side on foot", seen.get("ashore") and seen.get("ground"))
    check("rpg: frames show them", all(busy(shot(n)) > 10 for n in (
        "rpg_yard.png", "rpg_strider.png", "rpg_calf.png", "rpg_ladder.png", "rpg_swim.png")))


def test_rpg_quests():
    """Thornbury's quests on procibattle.story: the guard's strongbox taken, found and paid for through the
    talk box (keys, as a player would), Father Olin's crypt, the merchant's shop, and the journal."""
    seen = {}

    def guard(view, g):
        g["new_game"]("knight")
        s = g["game"]
        s["pos"], s["gold0"] = np.array([4.0, 0.0, 5.6]), s["gold"]

    def voiced(view, g):  # the guard says his line in Thornbury's tongue, the text keeping time with him
        box = g["game"]["box"]
        seen["voiced"] = (box.speech is not None and box.conv.speaker == "Guard Hal" and box.typing
                          and 0 < int(box.shown) == box.speech.chars_at(box._t))
        seen["cast"] = all(p["name"] in box.voices.cast for p in g["gpu"]["patrons"])

    def took(view, g):
        s = g["game"]
        seen["taken"] = (g["quest"]("strongbox"), s["talking"], s["msg"])
        s["pos"] = g["STRONGBOX"] + (1.2, 0, 0)
        s["hp"] = s["max_hp"] = 10000

    def found(view, g):
        s = g["game"]
        seen["found"] = (s["carrying"], g["quest"]("strongbox"), g["todo"]("strongbox"))
        s["pos"] = np.array([4.0, 0.0, 5.6])
        for b in s["bandits"] + s["wolves"]:
            b["state"] = "home"

    def paid(view, g):
        s = g["game"]
        seen["paid"] = (g["quest"]("strongbox"), s["carrying"], s["gold"] - s["gold0"], s["talking"])
        s["pos"] = np.array([2.0, 0.0, 18.2])

    def priest(view, g):  # Father Olin's offer, by the box's own choose: ask, go on, take it
        s, box = g["game"], g["game"]["box"]
        for _ in range(4):                  # ...and goodbye
            box.skip()
            box.choose(0)
        seen["crypt"] = g["quest"]("crypt")
        s["relic"] = True                   # the relic first: it waits for the boss to fall
        seen["early"] = g["quest"]("crypt")

    def boss(view, g):
        g["game"]["relic"] = True
        g["game"]["boss_dead"] = True

    def blessed(view, g):
        s, box = g["game"], g["game"]["box"]
        seen["ready"] = g["quest"]("crypt")
        s["gold1"] = s["gold"]
        box.skip()
        box.choose(0)                       # take the reward
        seen["done"] = (g["quest"]("crypt"), s["st"].gold - s["gold1"])  # the game takes it up next frame
        box.close()
        s["pos"] = np.array([8.5, 0.0, -1.6])

    def trade(view, g):
        box = g["game"]["box"]
        box.skip()
        box.choose(0)                       # Let's trade

    r = harness.run("rpg_village.py", frames=110, save={16: shot("rpg_talk.png"), 104: shot("rpg_journal.png")},
                    script={8: [guard], 10: [("key", "f")], 12: [voiced], 14: [("key", "space")], 16: [("key", "1")],
                            18: [("key", "space")], 20: [("key", "1")], 22: [("key", "space")],
                            23: [("key", "1")], 24: [took], 26: [("key", "f")], 30: [found], 32: [("key", "f")],
                            34: [("key", "space")], 36: [("key", "1")], 38: [("key", "space")], 39: [("key", "1")],
                            40: [paid], 44: [("key", "f")], 46: [priest], 50: [("key", "j")], 52: [boss],
                            56: [("key", "f")], 58: [blessed], 62: [("key", "f")], 64: [trade]})
    s = r.globals["game"]
    check("rpg quests ran", r.frames == 110)
    taken = seen.get("taken", ("", "", ""))
    check("rpg: the guard's talk starts the strongbox quest", taken[0] == "active" and taken[1] is None)
    check("rpg: and says so", "The stolen strongbox" in taken[2])
    check("rpg: the strongbox found readies the quest", seen.get("found") == (True, "ready", "Return to Guard Hal"))
    check("rpg: the guard takes it and pays 120", seen.get("paid") == ("done", False, 120, None))
    check("rpg: Father Olin's talk starts the crypt", seen.get("crypt") == "active")
    check("rpg: the relic waits for the boss", seen.get("early") == "active" and seen.get("ready") == "ready")
    check("rpg: and he pays 150", seen.get("done") == ("done", 150))
    check("rpg: Mira's talk opens her shop", s["shop"] and s["talking"] == "Mira the merchant")
    check("rpg: the journal opens", s["journal"])
    check("rpg: the talk box is drawn", busy(shot("rpg_talk.png")) > 10)
    check("rpg: the guard speaks his line, the text in time with it", seen.get("voiced"))
    check("rpg: the innkeeper and patrons have voices", seen.get("cast"))

def test_voxel_survival():
    seen = {}

    def start(view, g):  # the Start button, as the menu's own code does it
        g["game"]["state"] = "loading"
        g["game"]["loader"] = g["procgen"].Loader(g["new_world"](5), "x")

    def ready(view, g):
        s = g["game"]
        seen["state"], seen["mobs"] = s["state"], {m["kind"] for m in s["mobs"]}
        seen["icons"] = len(g["gpu"]["icons"])
        seen["start"] = s["pos"].copy()
        w, (cx, cy, cz) = s["world"], (int(v) for v in s["centre"])
        w.settle(300)
        seen["flooded"] = int((w.ids[cx - 20:cx + 21, cz - 20:cz + 21, cy:] == w.blocks.id("water")).sum())
        seen["veins"] = {n: int((w.ids == w.blocks.id(n)).sum()) for n in ("copper_ore", "tin_ore")}
        s["inv"][0] = ["stone_pickaxe", 1]  # Mining: xp for ore, and rock breaks quicker as it levels
        ore = g["blocks"]["copper_ore"]
        slow = g["break_time"](ore)
        ups = [g["trained"](ore, [("copper_ore", 1)]) for _ in range(40)]
        seen["mining"] = (s["skills"].level("mining"), [u for u in ups if u], slow, g["break_time"](ore))
        seen["untrained"] = g["trained"](g["blocks"]["dirt"], [("dirt", 1)]) is None
        seen["bronze"] = any(out == "bronze_ingot" and need == {"copper_ingot": 3, "tin_ingot": 1}
                             for _, need, out, _ in g["RECIPES"])
        s["pitch"] = -80.0         # look down at the ground to dig it
        s["inv"][0] = ["stone_shovel", 1]

    def dug(view, g):
        s = g["game"]
        seen["dirt"] = g["count"]("dirt") + sum(d["n"] for d in s["drops"] if d["item"] == "dirt")
        seen["fell"] = float(seen["start"][1] - s["pos"][1])
        s["pos"] = s["pos"] + np.array([0, 9.0, 0], np.float32)
        s["hp"] = 20.0

    def landed(view, g):
        seen["hp"] = g["game"]["hp"]

    def night(view, g):  # midnight, torches round you: the sky darkens, the torches don't
        s, w = g["game"], g["game"]["world"]
        s["clock"], s["pitch"], s["hp"] = 0.75, -20.0, 20.0
        cx, cz = int(s["centre"][0]) + 20, int(s["centre"][2])   # out of the hole, past the village
        s["pos"] = np.array([cx + 0.5, w.top(cx, cz), cz + 0.5], np.float32)
        s["mobs"] = [m for m in s["mobs"] if g["MOBS"][m["kind"]]["kind"] == "villager"]
        f = g["facing"]()
        f, side = f / max(1e-6, math.hypot(f[0], f[2])), (-f[2], f[0])
        for ahead, across in ((3, -2), (4, 2), (7, 0)):
            x = int(s["pos"][0] + f[0] * ahead + side[0] * across)
            z = int(s["pos"][2] + f[2] * ahead + side[1] * across)
            y = w.top(x, z)
            w.set(x, y, z, "torch")
            seen.setdefault("torches", []).append((x, y, z))
        for ahead, across in ((4, 5), (4, 6), (5, 5), (5, 6)):  # a lava pool, sunk into the ground
            x = int(s["pos"][0] + f[0] * ahead + side[0] * across)
            z = int(s["pos"][2] + f[2] * ahead + side[1] * across)
            w.set(x, w.top(x, z) - 1, z, "lava", 8)
            seen["lava"] = (x, w.top(x, z), z)

    def lit(view, g):
        w = g["game"]["world"]
        seen["daylight"] = w.daylight
        seen["torch_light"] = min(w.light_at(*t) for t in seen["torches"])
        seen["glow"] = w.light_rgb(np.array(seen["lava"], np.float32) + 0.5, 0.0)

    def look_up(clock):
        def go(view, g):  # face west, where the sun sets, and the sky above the horizon
            s = g["game"]
            s["clock"], s["pitch"], s["yaw"], s["hp"] = clock, 12.0, 90.0, 20.0
        return go

    def weather(name):
        def go(view, g):  # straight to it, without the half-minute change
            sky = g["SKY"]
            sky.weather = name
            sky.cover, sky.precip, sky.grey, sky.snow = sky.WEATHER[name]
            g["game"]["pitch"] = 5.0

        return go

    def falling(view, g):
        seen.setdefault("falling", []).append(g["gpu"]["r"].stats.get("falling", 0))

    def settling(view, g):  # three seconds of heavy snow round the player
        w = g["game"]["world"]
        before = int((w.ids == w.blocks.id("snow_layer")).sum())
        g["game"]["snow_t"] = 0.0
        g["settle_snow"](3.0)
        seen["settled"] = int((w.ids == w.blocks.id("snow_layer")).sum()) - before

    def slide(view, g):  # let go of the controls while running: you slide on ice, stop on stone
        s, w = g["game"], g["game"]["world"]
        x, y, z = (int(math.floor(c)) for c in s["pos"])
        for floor in ("ice", "stone"):
            w.fill((x - 12, y - 1, z - 2), (x + 12, y - 1, z + 2), floor)
            w.fill((x - 12, y, z - 2), (x + 12, y + 2, z + 2), "air")
            s["pos"] = np.array([x - 10.5, y, z + 0.5], np.float32)
            s["vel"][:] = (5.0, 0.0, 0.0)
            s["ground"] = True
            for _ in range(20):
                g["physics"](1 / 30)
            seen.setdefault("slid", []).append(float(s["pos"][0]) - (x - 10.5))
            # and a boar knocked along it
            s["pos"] = np.array([x + 11.5, y, z + 0.5], np.float32)
            s["mobs"] = []
            g["spawn_mob"]("boar", np.array([x - 10.5, y, z + 0.5], np.float32))
            m = s["mobs"][0]
            m["vel"][:], m["ground"], m["state"], m["want"][:] = (5.0, 0.0, 0.0), True, "idle", 0.0
            m["timer"] = 9.0                                # and it doesn't decide to wander off meanwhile
            for _ in range(20):
                g["mob_step"](m, 1 / 30)
            seen.setdefault("mob_slid", []).append(float(m["pos"][0]) - (x - 10.5))

    r = harness.run("voxel_survival.py", frames=200, save={1: shot("voxel_menu.png"), 40: shot("voxel_play.png"),
                                                           169: shot("voxel_night.png"), 177: shot("voxel_dusk.png"),
                                                           185: shot("voxel_day.png"), 191: shot("voxel_rain.png"),
                                                           198: shot("voxel_snow.png")},
                    script={2: [start], 30: [ready, ("keydown", "f")], 90: [("keyup", "f"), dug], 140: [landed],
                            141: [night], 168: [lit], 171: [look_up(0.485)], 179: [look_up(0.3)],
                            186: [weather("rain")], 190: [falling], 193: [weather("snow")], 197: [falling, settling],
                            199: [slide]})
    check("voxel ran every frame", r.frames == 200)
    check("voxel: chunks and models drawn by native batching", r.globals["gpu"]["r"].batched)
    check("voxel: rain and snow fall", len(seen.get("falling", [])) == 2 and min(seen["falling"]) > 100)
    check("voxel: snow settles in layers", seen.get("settled", 0) > 100)
    slid = seen.get("slid", [0, 1])
    check("voxel: ice is slippery", slid[0] > 1.5 and slid[0] > 3 * slid[1])
    slid = seen.get("mob_slid", [0, 1])
    check("voxel: mobs slide on ice too", slid[0] > 1.2 and slid[0] > 2 * slid[1])
    check("voxel: no water runs onto the village", seen.get("flooded") == 0)
    night_px = pngio.read_png(shot("voxel_night.png"))[:60, 300:900, :3].astype(int)
    stars = int(((night_px.min(axis=2) > 110) & (night_px.max(axis=2) - night_px.min(axis=2) < 50)).sum())
    check("voxel: stars at night", stars > 8)
    dusk = pngio.read_png(shot("voxel_dusk.png"))[:200, :, :3].astype(float).reshape(-1, 3).mean(0)
    day = pngio.read_png(shot("voxel_day.png"))[:120, :, :3].astype(float).reshape(-1, 3).mean(0)
    check("voxel: a warm sky at dusk, a blue one by day", dusk[0] > dusk[2] and day[2] > day[0] + 30)
    check("voxel: night dims the sky, torches still glow", seen.get("daylight") == 6
          and seen.get("torch_light", 0) >= 13)
    glow = seen.get("glow", np.ones(3))
    check("voxel: lava light is red-orange", glow[0] > 2 * glow[2] and glow[0] > 1.4 * glow[1])
    check("voxel: a world with villagers", seen.get("state") == "play" and
          {"peasant", "merchant", "blacksmith"} <= seen.get("mobs", set()))
    check("voxel: an icon for every item", seen.get("icons") == len(r.globals["ITEMS"]))
    check("voxel: digging gives dirt", seen.get("dirt", 0) >= 1)
    veins = seen.get("veins", {})
    check("voxel: copper and tin run through the stone", veins.get("copper_ore", 0) > 200
          and veins.get("tin_ore", 0) > 100)
    lv, ups, slow, quick = seen.get("mining", (1, [], 1, 1))
    check("voxel: mining ore trains Mining", lv >= 3 and ups == list(range(2, lv + 1)))
    check("voxel: rock breaks quicker as Mining goes up", quick < slow * 0.97)
    check("voxel: digging dirt doesn't train Mining", seen.get("untrained"))
    check("voxel: copper and tin make bronze", seen.get("bronze"))
    check("voxel: a long fall hurts", seen.get("hp", 20) < 20)
    check("voxel: frames show the world", busy(shot("voxel_play.png")) > 10)


def test_factory_2d():
    seen = {}

    def loaded(view, g):
        gpu, game = g["gpu"], g["game"]
        seen["sheets"] = all(n in gpu for n in g["SHEETS"]) and "icons" in gpu
        seen["columns"] = (len(gpu["belt"].info["columns"]), len(gpu["cart"].info["columns"]))
        game["works"].step(0.0)
        for _ in range(90 * 30):            # a minute and a half of work
            game["works"].step(1 / 30)
        fw = game["works"]
        seen["bars"] = fw.made.get("copper_bar", 0)
        seen["stored"] = fw.at(19, 10).store.get("copper_bar", 0)
        seen["on_belts"] = len(fw.items())

    def build(view, g):
        game = g["game"]
        t = g["tile_px"]()
        game["tool"], game["dir"] = "belt", 1
        g["tap"]((4.5 - game["scroll"][0]) * t, (8.5 - game["scroll"][1]) * t)
        p = game["works"].at(4, 8)
        seen["built"] = p is not None and p.kind == "belt" and p.dir == 1
        g["tap"]((9.5 - game["scroll"][0]) * t, (3.5 - game["scroll"][1]) * t)
        seen["picked"] = game["picked"] is not None and game["picked"].kind == "furnace"

    r = harness.run("factory_2d.py", frames=40, save={30: shot("factory_2d.png")},
                    script={3: [loaded], 20: [build]})
    check("factory 2d ran every frame", r.frames == 40)
    check("factory 2d: every sheet and the icons", seen.get("sheets"))
    check("factory 2d: four turns for pieces, one for the cart", seen.get("columns") == (4, 1))
    check("factory 2d: ore to bars, by belt and furnace", seen.get("bars", 0) > 3)
    check("factory 2d: the cart takes the bars to the crate", seen.get("stored", 0) > 0)
    check("factory 2d: items ride the belts", seen.get("on_belts", 0) > 0)
    check("factory 2d: a tap builds the chosen piece", seen.get("built"))
    check("factory 2d: a tap on a piece picks it", seen.get("picked"))
    check("factory 2d: frames show the works", busy(shot("factory_2d.png")) > 10)


# --------------------------------------------------------------------------- 2D role-playing games

def _jrpg_ready(view, g):
    """Runs the loading screen to the end and waits for the art the first map asked for."""
    game = g["game"]
    while not game.loader.run():
        pass
    game.art.wait(600)


def _jrpg_fight(game, seen, key):
    """Plays the battle on screen to the end: every hero attacks the first foe still standing."""
    F = game.fight
    for _ in range(4000):
        if game.mode != "battle":
            break
        if F["phase"] == "choose":
            game.act("attack", F["b"].targets(F["actor"], "attack")[0])
        elif F["phase"] == "end":
            seen[key] = (F["b"].result, F["spoils"]["xp"] if F["spoils"] else 0)
            game.end_battle()
            break
        game.step_battle(0.5)


def test_jrpg_topdown():
    """Thistlewick Saga: walking, the town's doors and people, a quest and a fight, top-down."""
    seen = {}

    def walk(view, g):
        game = g["game"]
        seen["start"] = (game.map.id, tuple(game.pos))
        seen["art"] = game.art.progress

    def walked(view, g):
        seen["walked"] = tuple(g["game"].pos) != seen["start"][1]

    def to_town(view, g):  # onto the first town's mark on the world map
        game = g["game"]
        e = next(e for e in game.map.exits if e["kind"] == "town")
        game.pos = list(e["cell"])
        game.arrived()
        seen["town"] = game.map.kind
        game.art.wait(600)

    def to_door(view, g):  # the tile below the inn's door, then a step up into it
        game = g["game"]
        d = next(e for e in game.map.exits if e.get("role") == "inn")
        x, y = d["cell"]
        game.pos, game.facing = [x, y + 1], "n"
        game.path = [(x, y)]

    def rest(view, g):
        game = g["game"]
        seen["service"] = (game.mode, (game.service or {}).get("role"))
        game.party[0]["hp"] = 1
        game.gold = 100
        game.rest()
        seen["rested"] = game.party[0]["hp"] == game.party[0]["health"] and game.gold < 100
        game.close()

    def talk(view, g):  # walk up to someone with a quest (a tap on them), and take it
        game = g["game"]
        n = next(n for n in game.map.npcs if n.get("quest"))
        n["wander"] = 0
        near = game.map.path(game.pos, n["cell"])
        game.pos = list(near[-4]) if near and len(near) > 4 else game.pos   # a few steps off
        game.go(*n["cell"])
        seen["going"] = bool(game.path) or game.mode == "talk"
        seen["npc"] = n["id"]

    def accept(view, g):
        game = g["game"]
        seen["talking"] = game.mode == "talk" and game.talking["id"] == seen["npc"]
        if game.mode == "talk":
            game.choose(next(o for o in game.talking["tree"]["start"]["options"] if o.get("next") == "quest"))
            opt = next(o for o in game.talking["tree"]["quest"]["options"] if "accept_quest" in (o.get("action") or ""))
            game.choose(opt)
        seen["journal"] = dict(game.journal)

    def fight(view, g):
        game = g["game"]
        game.close()
        w = game.world.maps[game.world.start_map]
        game.enter(w, *w.start)
        z = next(iter(w.zones.values()))
        import random
        game.start_battle(g["jrpg2d"].jrpg.group(z, random.Random(4)))
        game.art.wait(600)
        F = game.fight                                   # the mage wards the knight, and a foe strikes it
        b = F["b"]
        knight, mage = b.party[0], next(x for x in b.party if x.source["class"] == "mage")
        mage.mp = mage.max_mp
        F["events"] += b.act(mage, "ward", knight) + b.act(b.foes[0], "attack", knight)
        seen["warded"] = "ward" in knight.status or any(e.get("warded") for e in F["events"])
        F["wait"] = 0.0

    def ward_shown(view, g):
        F = g["game"].fight
        seen["ward_drawn"] = F is not None and (F["ward_hits"] or F["flares"] or F["log"])

    def won(view, g):
        _jrpg_fight(g["game"], seen, "fight")
        seen["party"] = [(h["level"], h["xp"]) for h in g["game"].party]

    r = harness.run("thistlewick_saga.py", frames=150,
                    save={16: shot("jrpg_topdown.png"), 60: shot("jrpg_topdown_town.png"),
                          95: shot("jrpg_topdown_talk.png"), 108: shot("jrpg_ward.png"),
                          125: shot("jrpg_topdown_battle.png")},
                    script={2: [_jrpg_ready], 4: [walk, ("keydown", "Right")], 10: [("keyup", "Right")],
                            14: [walked], 20: [to_town], 40: [to_door], 56: [rest], 62: [talk], 94: [accept],
                            100: [fight], 108: [ward_shown], 140: [won]})
    game = r.globals["game"]
    check("jrpg topdown ran", r.frames == 150)
    check("jrpg: the party starts on the world map", seen.get("start", ("",))[0] == "overworld")
    check("jrpg: the arrow keys walk", seen.get("walked"))
    check("jrpg: a town's mark leads into the town", seen.get("town") == "town")
    check("jrpg: a door opens its service", seen.get("service") == ("service", "inn"))
    check("jrpg: the inn heals for gold", seen.get("rested"))
    check("jrpg: a tap on someone walks up to them", seen.get("going"))
    check("jrpg: and talks to them", seen.get("talking"))
    check("jrpg: a quest can be taken", "accepted" in seen.get("journal", {}).values())
    check("jrpg: a ward wraps a hero and soaks a blow", seen.get("warded") and seen.get("ward_drawn"))
    check("jrpg: fights are won", (seen.get("fight") or ("",))[0] == "won")
    check("jrpg: and give xp", (seen.get("fight") or (0, 0))[1] > 0)
    check("jrpg: back on the map after", game.mode == "map")
    for name in ("jrpg_topdown.png", "jrpg_topdown_town.png", "jrpg_topdown_talk.png", "jrpg_topdown_battle.png"):
        check(f"jrpg: {name} is drawn", busy(shot(name)) > 10)


def test_jrpg_iso():
    """Quillmoor Ascent: the same game on diamond tiles; taps walk, and dungeons go down."""
    seen = {}

    def tap(view, g):  # a tap a few tiles away walks there
        game = g["game"]
        m, (x, y) = game.map, game.pos
        goal = next(((x + dx, y + dy) for dx, dy in ((3, 0), (0, 3), (-3, 0), (0, -3), (2, 2), (-2, -2))
                     if m.walkable(x + dx, y + dy) and not m.exit_at(x + dx, y + dy)), None)
        sx, sy = game.to_screen(game.frame_info, goal[0] + 0.5, goal[1] + 0.5)
        seen["back"] = game.to_tile(game.frame_info, sx, sy) == goal
        game.encounters = False
        game.tap(sx, sy)
        seen["goal"] = goal

    def tapped(view, g):
        seen["at"] = tuple(g["game"].pos)

    def down(view, g):  # into the first dungeon, and down its stairs
        game = g["game"]
        e = next(e for e in game.map.exits if e["kind"] == "dungeon")
        game.pos = list(e["cell"])
        game.arrived()
        seen["floor1"] = (game.map.kind, getattr(game.map, "depth", 0))
        st = next(e for e in game.map.exits if e["kind"] == "stairs_down")
        game.pos = list(st["cell"])
        game.arrived()
        seen["floor2"] = getattr(game.map, "depth", 0)
        game.art.wait(600)

    def chest(view, g):
        game = g["game"]
        o = next((o for o in game.map.objects if o.get("loot")), None)
        seen["chest"] = o is not None
        if o:
            x, y = o["footprint"][:2]
            gold = game.gold
            game.interact(x, y)
            seen["looted"] = o.get("opened") and (game.gold > gold or game.gear or sum(game.bag.values()) > 4)

    def boss(view, g):
        game = g["game"]
        while getattr(game.map, "depth", 0) < getattr(game.map, "floors", 1):
            st = next(e for e in game.map.exits if e["kind"] == "stairs_down")
            game.pos = list(st["cell"])
            game.arrived()
        n = next(n for n in game.map.npcs if n["role"] == "boss")
        for h in game.party:
            h.update(level=20, strength=h["strength"] * 5, dexterity=h["dexterity"] * 3, hp=h["health"] * 8,
                     health=h["health"] * 8)
        game.interact(*n["cell"])
        seen["boss"] = game.mode == "battle" and game.fight["boss"] is n
        game.art.wait(600)

    def beat(view, g):
        _jrpg_fight(g["game"], seen, "boss_fight")
        seen["bosses"] = set(g["game"].bosses)

    r = harness.run("quillmoor_ascent.py", frames=110,
                    save={14: shot("jrpg_iso.png"), 50: shot("jrpg_iso_dungeon.png"), 80: shot("jrpg_iso_boss.png")},
                    script={2: [_jrpg_ready], 6: [tap], 40: [tapped, down], 52: [chest], 60: [boss], 100: [beat]})
    game = r.globals["game"]
    check("jrpg iso ran", r.frames == 110)
    check("jrpg iso: screen and tile agree", seen.get("back"))
    check("jrpg iso: a tap walks there", seen.get("at") == seen.get("goal"))
    check("jrpg iso: a dungeon's mark goes in", seen.get("floor1") == ("dungeon", 1))
    check("jrpg iso: stairs go down", seen.get("floor2") == 2)
    check("jrpg iso: chests open", seen.get("looted"))
    check("jrpg iso: the boss waits at the bottom", seen.get("boss"))
    check("jrpg iso: and can be beaten", (seen.get("boss_fight") or ("",))[0] == "won")
    check("jrpg iso: beaten bosses are kept", seen.get("bosses"))
    check("jrpg iso: the boss is gone", not any(n["role"] == "boss" for n in game.map.npcs))
    for name in ("jrpg_iso.png", "jrpg_iso_dungeon.png", "jrpg_iso_boss.png"):
        check(f"jrpg iso: {name} is drawn", busy(shot(name)) > 10)


def test_ship_designer():
    """Ship Designer: fitting slots, tapping the ship, voxel tools and the cap, converting, saving, game rules."""
    import tempfile
    from andopy_gui import touch
    ws = tempfile.mkdtemp(prefix="andopy-ships-")
    os.environ["ANDOPY_WORKSPACE"] = ws
    seen = {}

    def finger(yard, x, y, k):
        t = touch.Finger(k, x, y, 0.0)
        yard._down(t)
        t.down = False
        yard._up(t)

    def standard(view, g):
        yard = g["app"]["yard"]
        seen["start"] = (yard.mode, yard.cls, yard.problems())
        speed = yard.stats()["speed"]
        yard.pick_slot("engine1")
        seen["choices"] = [p["id"] for p in yard.choices()]
        seen["fit"] = yard.fit("afterburner_s2") and yard.stats()["speed"] > speed
        seen["upgrade"] = yard.upgrade() and yard.design()["parts"]["engine1"] == "afterburner_s3"
        yard.pick_slot("weapon1")
        yard.fit("railgun_s1")
        seen["dps"] = yard.stats()["dps"] != yard.base_stats()["dps"]
        yard.slot = None
        at = yard._slot_points()["engine2"]
        x, y = procgen.project(yard.cam, yard.frame_, at)
        finger(yard, x, y, 1)
        seen["tap_slot"] = yard.slot

    def no_engine(view, g):
        yard = g["app"]["yard"]
        for sid in ("engine1", "engine2"):
            yard.fit(None, sid)
        seen["no_engine"] = any(p["where"] == "engine" for p in yard.problems())
        seen["cant_finish"] = not yard.finish(True) and yard.active
        yard.undo()
        yard.undo()
        seen["undone"] = not yard.problems()

    def voxel(view, g):
        yard = g["app"]["yard"]
        yard.set_mode("voxel")
        seen["voxel"] = yard.mode == "voxel" and "afterburner_s3" in [p["part"] for p in yard.v.parts]
        yard.frame_view()

    def tools(view, g):
        yard = g["app"]["yard"]
        f = yard.frame_
        v = yard.v
        x, y = None, None
        for cell in v.skin("top")[len(v.skin("top")) // 3:]:      # a spot on the top the camera sees
            p = procgen.project(yard.cam, f, v.centre(cell))
            if p and yard.target_at(*p):
                x, y = p
                break
        n = v.count()
        yard.set_tool("place")
        yard.kind, yard.brush, yard.mirror = "armour", 2, False
        finger(yard, x, y, 2)
        seen["placed"] = v.count() - n
        yard.set_tool("erase")
        finger(yard, x, y, 3)
        seen["erased"] = v.count() < n + seen["placed"]
        yard.set_tool("part")
        yard.family, yard.size, yard.tier, yard.facing = "turret", "S", 1, "auto"
        k = len(v.parts)
        want = g["shipyard"].NORMAL_FACING[yard.target_at(x, y)[1]]
        finger(yard, x, y, 4)
        seen["stamped"] = len(yard.v.parts) == k + 1 and yard.v.parts[-1]["facing"] == want
        seen["coat"] = yard.coat("bottom") > 0
        yard.undo()
        while yard.v.left() > 0 and yard.coat("top"):
            pass
        seen["cap"] = yard.v.count() <= yard.v.cap and "cap" in yard.msg
        while yard.v.left() <= 0:
            yard.undo()

    def back(view, g):
        yard = g["app"]["yard"]
        yard.set_mode("standard")
        seen["back"] = yard.mode == "standard" and yard.design()["parts"].get("engine1") == "afterburner_s3"
        yard.set_mode("voxel")
        yard.v.name = "Test Hawk"
        yard._changed()
        seen["done"] = yard.finish(True)

    def saved(view, g):
        path = os.path.join(ws, "ships", "Test_Hawk.json")
        seen["saved"] = os.path.exists(path) and os.path.exists(path[:-5] + ".vox")
        with open(path) as fh:
            seen["saved_mode"] = json.load(fh)["mode"]
        app = g["app"]
        seen["reopened"] = app["yard"].active and app["yard"].design()["name"] == "Test Hawk"
        app["game"] = True
        g["open_yard"]()

    def game(view, g):
        yard = g["app"]["yard"]
        r = yard.rules
        seen["rules"] = (r.credits, r.era, r.modes, r.classes)
        yard.set_mode("standard")
        seen["mode_kept"] = yard.mode == "voxel"
        seen["cost0"] = yard.cost()
        yard.set_tool("part")
        yard.family, yard.size, yard.tier = "cloak", "S", 1
        seen["cloak"] = yard.allowed_part()           # space era: not in a sci-fi game
        yard.family, yard.tier = "thruster", 3
        seen["tier"] = yard.allowed_part()            # Mk III is above max_tier 2
        seen["owned_ok"] = yard.problems() == []      # its own Mk III afterburner is the player's already
        yard.coat("port")
        seen["paid"] = yard.cost() > 0
        yard.rules.credits = 10
        yard._changed()
        seen["broke"] = [p["where"] for p in yard.problems()] == ["credits"] and not yard.finish(True)
        yard.rules.credits = 5000
        yard._changed()

    r = harness.run("ship_designer.py", frames=70, size=(1100, 640),
                    save={6: shot("ship_designer.png"), 26: shot("ship_designer_voxel.png"),
                          66: shot("ship_designer_game.png")},
                    script={4: [standard], 8: [no_engine], 12: [voxel], 18: [tools], 30: [back], 36: [saved],
                            40: [game]})
    check("ship designer ran", r.frames == 70)
    check("ship designer: starts on a stock fighter that flies", seen.get("start") == ("standard", "fighter", []))
    check("ship designer: lists parts for a slot", "afterburner_s2" in seen.get("choices", []))
    check("ship designer: fitting a part changes the stats", seen.get("fit") and seen.get("dps"))
    check("ship designer: upgrade fits the next tier", seen.get("upgrade"))
    check("ship designer: a tap on a slot marker picks it", seen.get("tap_slot") == "engine2")
    check("ship designer: no engine is a problem, and Done waits", seen.get("no_engine") and seen.get("cant_finish"))
    check("ship designer: undo", seen.get("undone"))
    check("ship designer: standard converts to voxel with its parts", seen.get("voxel"))
    check("ship designer: place adds voxels where tapped", seen.get("placed", 0) > 0)
    check("ship designer: erase takes them away", seen.get("erased"))
    check("ship designer: the part tool stamps facing the face", seen.get("stamped"))
    check("ship designer: coat and the voxel cap", seen.get("coat") and seen.get("cap"))
    check("ship designer: voxel converts back to slots", seen.get("back"))
    check("ship designer: done saves .json and .vox", seen.get("done") and seen.get("saved")
          and seen.get("saved_mode") == "voxel")
    check("ship designer: and reopens the saved ship", seen.get("reopened"))
    check("ship designer: game rules", seen.get("rules") == (5000, "scifi", ("voxel",), ["fighter"]))
    check("ship designer: game rules keep the mode", seen.get("mode_kept") and seen.get("cost0") == 0)
    check("ship designer: game rules limit parts", seen.get("cloak") is None and seen.get("tier") == "thruster_s2")
    check("ship designer: but not the parts the ship has", seen.get("owned_ok"))
    check("ship designer: a refit costs, and must be paid for", seen.get("paid") and seen.get("broke"))
    for name in ("ship_designer.png", "ship_designer_voxel.png", "ship_designer_game.png"):
        check(f"ship designer: {name} is drawn", busy(shot(name)) > 10)


def test_hollowstar_run():
    """Hollowstar Run: the space example saves its maker project, loads the start system and flies."""
    import tempfile
    ws = tempfile.mkdtemp(prefix="andopy-space-")
    os.environ["ANDOPY_WORKSPACE"] = ws
    seen = {}

    def ready(view, g):
        game = g["game"]
        seen["state"], seen["index"] = game.state, game.index
        seen["ship"] = game.ships.ship.get("name") if game.ships.ship else None
        seen["stations"], seen["gates"] = len(game.stations), len(game.gates)
        seen["pirates"] = len(game.pirates())
        seen["z0"] = list(game.craft.pos)
        seen["barge"] = [d["class"] for d in game.project.data["ships"]["designs"] if d["name"] == "Hearthbarge"]

    def flown(view, g):
        game = g["game"]
        seen["moved"] = math.dist(game.craft.pos, seen["z0"])
        seen["speed"] = game.craft.speed
        st = game.stations[0]                               # the comms: station control, the ship's computer
        game.craft.pos = st.pos + (st.reach * 0.5, 0.0, 0.0)
        game.use()
        game.undock()
        game.comms.update(10.0)
        game.craft.hurt(game.craft.shield + 1.0)
        game.step(0.05)
        seen["comms"] = (st.name, list(game.comms.asked))

    r = harness.run("hollowstar_run.py", frames=150, size=(960, 540),
                    save={148: shot("hollowstar_run.png")},
                    script={110: [ready, ("keydown", "w")], 140: [("keyup", "w")], 146: [flown]})
    folder = os.path.join(ws, "games", "hollowstar_run")
    check("hollowstar ran", r.frames == 150)
    check("hollowstar: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "hollowstar.py")))
    check("hollowstar: in the start system", seen.get("state") == "play" and seen.get("index") == 0)
    check("hollowstar: flying the Tern", seen.get("ship") == "Tern")
    check("hollowstar: stations and a gate", seen.get("stations", 0) >= 1 and seen.get("gates", 0) >= 1)
    check("hollowstar: W throttles up", seen.get("moved", 0) > 20 and seen.get("speed", 0) > 0)
    check("hollowstar: the frame is drawn", busy(shot("hollowstar_run.png")) > 10)
    name, heard = seen.get("comms") or ("", [])
    comms = r.globals["space_play"].COMMS
    check("hollowstar comms: station control clears you to dock",
          any(w == name and line in [x.format(name=name) for x in comms["control"]["dock"]] for w, line in heard))
    check("hollowstar comms: the Tern's computer calls the shields down",
          any(w == "Tern" and line in comms["computer"]["shields"] for w, line in heard))


def test_starling_gate():
    """Starling Gate: the tower defence example saves its maker project, and a battle is fought and kept."""
    import tempfile
    ws = tempfile.mkdtemp(prefix="andopy-tower-")
    os.environ["ANDOPY_WORKSPACE"] = ws
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(4)]
        game.go(0)

    def build(view, g):
        game = g["game"]
        b = game.battle
        seen["state"] = game.state
        b.gold = 2000
        near = sorted(b.pads, key=lambda p: min(math.dist(p, b.track.at(d)[:2]) for d in range(0, 30)))
        for i, p in enumerate(near[:9]):
            b.build(("arrow", "cannon", "frost")[i % 3], p)
        b.build("spikes", b.path_cells[3])
        game.speed = 3
        game.next_wave()

    def after(view, g):
        game = g["game"]
        b = game.battle
        seen["fight"] = (b.kills, b.lives, b.wave, len(b.towers))
        seen["errors"] = list(game.scripts.errors)

    r = harness.run("starling_gate.py", frames=420, size=(960, 540),
                    save={3: shot("starling_title.png"), 160: shot("starling_gate.png")},
                    script={4: [go], 90: [build], 419: [after]})
    folder = os.path.join(ws, "games", "starling_gate")
    check("starling ran", r.frames == 420)
    check("starling: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "starling.py")))
    check("starling: the first map is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False, False])
    check("starling: the first wave falls to the towers", seen.get("state") == "play" and seen["fight"][0] >= 6
          and seen["fight"][1] == 20 and seen["fight"][2] >= 1)
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("starling: no script errors", seen.get("errors") == [])
    check("starling: the frame is drawn", busy(shot("starling_gate.png")) > 10)


def test_lanternhook_inn():
    """Lanternhook Inn: the card and board game example saves its maker project; a piece is moved by touch, the rival
    answers, and the table's there again after the window's closed."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-table-")
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(3)]
        game.go(0)

    def tap(end):
        def run(view, g):
            t = g["game"].table
            m = t.g.moves()[0]
            seen.setdefault("cell", m.dst)
            x, y = t.middle(m.dst if end else m.src)
            harness.touch(view, "down", x, y)
            harness.touch(view, "up", x, y)
        return run

    def after(view, g):
        game = g["game"]
        seen["moves"], seen["errors"] = game.table.g.moves_made, list(game.scripts.errors)
        seen["board"] = list(game.table.g.board)

    r = harness.run("lanternhook_inn.py", frames=230, size=(960, 540),
                    save={3: shot("lanternhook_title.png"), 225: shot("lanternhook_inn.png")},
                    script={4: [go], 100: [tap(False)], 106: [tap(True)], 228: [after]})
    folder = os.path.join(ws, "games", "lanternhook_inn")
    check("lanternhook ran", r.frames == 230)
    check("lanternhook: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "lanternhook.py")))
    check("lanternhook: the first table is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False], seen)
    check("lanternhook: a move by touch, and the rival's answer", seen.get("moves", 0) == 2, seen)
    check("lanternhook: no script errors", seen.get("errors") == [], seen)

    def again(view, g):
        game = g["game"]
        seen["had"] = game.load()

    def there(view, g):
        seen["there"] = list(g["game"].table.g.board)

    harness.run("lanternhook_inn.py", frames=100, size=(960, 540), script={4: [again], 98: [there]}, keep_saves=True)
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("lanternhook: the table is there again", seen.get("had") and seen.get("there") == seen.get("board"), seen)
    check("lanternhook: the frame is drawn", busy(shot("lanternhook_inn.png")) > 10)



def test_stonewake_march():
    """Stonewake March: the titan example saves its maker project, starts aboard, and is where it was the next time."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-titan-")
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(3)]
        game.go(0)

    def sit(view, g):
        game = g["game"]
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)
        seen["aboard"] = game.aboard
        game.sit()
        game.keys.held.add("w")

    def after(view, g):
        game = g["game"]
        seen["ahead"], seen["errors"] = game.battle.ahead, list(game.scripts.errors)
        seen["at"] = game.battle.snapshot()["at"]

    r = harness.run("stonewake_march.py", frames=120, size=(960, 540), save={116: shot("stonewake_march.png")},
                    script={4: [go], 8: [sit], 118: [after]})
    folder = os.path.join(ws, "games", "stonewake_march")
    check("stonewake ran", r.frames == 120)
    check("stonewake: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "stonewake.py")))
    check("stonewake: the first mission is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False], seen)
    check("stonewake: aboard, then in the chair and walking", seen.get("aboard") and seen.get("ahead", 0) > 0, seen)
    check("stonewake: no script errors", seen.get("errors") == [], seen)

    def again(view, g):
        game = g["game"]
        seen["had"] = game.load()

    def there(view, g):
        game = g["game"]
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)
        seen["back"] = game.battle.snapshot()["at"]

    harness.run("stonewake_march.py", frames=12, size=(960, 540), script={4: [again], 8: [there]}, keep_saves=True)
    os.environ["ANDOPY_WORKSPACE"] = harness.WORKSPACE
    check("stonewake: the titan is where it stood", seen.get("had")
          and math.dist(seen["back"][:2], seen["at"][:2]) < 40, seen)
    check("stonewake: the frame is drawn", busy(shot("stonewake_march.png")) > 10)


def test_tamarisk_mail():
    """Tamarisk Mail: the planes and boats example saves its maker project; a boat gets under way from the start, and
    what's been done is there the next time."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-voyage-")
    seen = {}

    def ready(game):
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(3)]
        game.go(0)

    def off(view, g):
        game = g["game"]
        ready(game)
        game.count = 0.01
        game.keys.held.add("w")

    def after(view, g):
        game = g["game"]
        seen["speed"], seen["errors"] = game.trip.me.speed, list(game.scripts.errors)
        game.trip.gate = 2                                          # two gates done

    r = harness.run("tamarisk_mail.py", frames=120, size=(960, 540), save={116: shot("tamarisk_mail.png")},
                    script={4: [go], 8: [off], 118: [after]})
    folder = os.path.join(ws, "games", "tamarisk_mail")
    check("tamarisk ran", r.frames == 120)
    check("tamarisk: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "tamarisk.py")))
    check("tamarisk: the first trip is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False], seen)
    check("tamarisk: W gets the boat under way", seen.get("speed", 0) > 3, seen)
    check("tamarisk: no script errors", seen.get("errors") == [], seen)

    def again(view, g):
        seen["had"] = g["game"].load()

    def there(view, g):
        game = g["game"]
        ready(game)
        seen["gate"] = game.trip.gate

    harness.run("tamarisk_mail.py", frames=12, size=(960, 540), script={4: [again], 8: [there]}, keep_saves=True)
    os.environ["ANDOPY_WORKSPACE"] = harness.WORKSPACE
    check("tamarisk: the course is carried on", seen.get("had") and seen.get("gate") == 2, seen)
    check("tamarisk: the frame is drawn", busy(shot("tamarisk_mail.png")) > 10)


def test_rookery_lane():
    """Rookery Lane: the farming example saves its maker project; the tractor drives, and the farm's there the next
    time."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-farm-")
    seen = {}

    def ready(game):
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(3)]
        game.go(0)

    def off(view, g):
        ready(g["game"])
        g["game"].keys.held.add("w")

    def after(view, g):
        game = g["game"]
        seen["speed"], seen["errors"] = game.yard.me.v, list(game.scripts.errors)
        game.farm.coins = 777

    r = harness.run("rookery_lane.py", frames=80, size=(960, 540), save={76: shot("rookery_lane.png")},
                    script={4: [go], 8: [off], 78: [after]})
    folder = os.path.join(ws, "games", "rookery_lane")
    check("rookery ran", r.frames == 80)
    check("rookery: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "rookery.py")))
    check("rookery: the first farm is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False], seen)
    check("rookery: W gets the tractor going", seen.get("speed", 0) > 1, seen)
    check("rookery: no script errors", seen.get("errors") == [], seen)

    def again(view, g):
        seen["had"] = g["game"].load()

    def there(view, g):
        ready(g["game"])
        seen["coins"] = round(g["game"].farm.coins)

    harness.run("rookery_lane.py", frames=12, size=(960, 540), script={4: [again], 8: [there]}, keep_saves=True)
    os.environ["ANDOPY_WORKSPACE"] = harness.WORKSPACE
    check("rookery: the farm is carried on", seen.get("had") and seen.get("coins") == 777, seen)
    check("rookery: the frame is drawn", busy(shot("rookery_lane.png")) > 10)


def test_pennywort_waters():
    """Pennywort Waters: the fishing example saves its maker project; a cast is made, and the outing's there the next
    time."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-fish-")
    seen = {}

    def ready(game):
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(3)]
        game.go(0)

    def cast(view, g):
        ready(g["game"])
        g["game"].keys.held.add("space")
        g["game"].keys.tapped.add("space")

    def let_go(view, g):
        g["game"].keys.held.discard("space")

    def after(view, g):
        game = g["game"]
        seen["trip"], seen["errors"] = game.trip.state, list(game.scripts.errors)
        game.career.coins = 77

    r = harness.run("pennywort_waters.py", frames=80, size=(960, 540), save={76: shot("pennywort_waters.png")},
                    script={4: [go], 8: [cast], 28: [let_go], 78: [after]})
    folder = os.path.join(ws, "games", "pennywort_waters")
    check("pennywort ran", r.frames == 80)
    check("pennywort: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "pennywort.py")))
    check("pennywort: the first outing is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False], seen)
    check("pennywort: Space casts", seen.get("trip") in ("cast", "water"), seen)
    check("pennywort: no script errors", seen.get("errors") == [], seen)

    def again(view, g):
        seen["had"] = g["game"].load()

    def there(view, g):
        ready(g["game"])
        seen["coins"] = g["game"].career.coins

    harness.run("pennywort_waters.py", frames=12, size=(960, 540), script={4: [again], 8: [there]}, keep_saves=True)
    os.environ["ANDOPY_WORKSPACE"] = harness.WORKSPACE
    check("pennywort: the outing is carried on", seen.get("had") and seen.get("coins") == 77, seen)
    check("pennywort: the frame is drawn", busy(shot("pennywort_waters.png")) > 10)


def test_marlwick_line():
    """The Marlwick Line: the railway example saves its maker project; W pulls away, and the run's there the next
    time."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-rail-")
    seen = {}

    def ready(game):
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(3)]
        game.go(0)

    def power(view, g):
        ready(g["game"])
        g["game"].keys.held.add("w")

    def after(view, g):
        game = g["game"]
        seen["away"], seen["errors"] = (game.cab.lever > 0, game.shift.you.v > 0), list(game.scripts.errors)
        game.shift.t = 77.0

    r = harness.run("marlwick_line.py", frames=80, size=(960, 540), save={76: shot("marlwick_line.png")},
                    script={4: [go], 8: [power], 78: [after]})
    folder = os.path.join(ws, "games", "marlwick_line")
    check("marlwick ran", r.frames == 80)
    check("marlwick: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "marlwick.py")))
    check("marlwick: the first run is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False], seen)
    check("marlwick: W pulls away", seen.get("away") == (True, True), seen)
    check("marlwick: no script errors", seen.get("errors") == [], seen)

    def again(view, g):
        seen["had"] = g["game"].load()

    def there(view, g):
        ready(g["game"])
        seen["t"] = g["game"].shift.t

    harness.run("marlwick_line.py", frames=12, size=(960, 540), script={4: [again], 8: [there]}, keep_saves=True)
    os.environ["ANDOPY_WORKSPACE"] = harness.WORKSPACE
    check("marlwick: the run is carried on", seen.get("had") and 77 <= seen.get("t", 0) < 80, seen)
    check("marlwick: the frame is drawn", busy(shot("marlwick_line.png")) > 10)


def test_tallow_reach():
    """Tallow Reach: the space simulation example saves its maker project; a day on foot, and it's there next time."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-tallow-")
    seen = {}

    def ready(game):
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(5)]
        game.light = True
        game.go(1)

    def there(view, g):
        game = g["game"]
        ready(game)
        game.keys.set_mode("mouse", False)
        seen["foot"] = game.helm.mode, len(game.u.systems), game.helm.tale.stage(game.u)["title"]
        seen["at"] = [round(v, 1) for v in game.land.p]
        game.keys.held.add("w")

    def walked(view, g):
        game = g["game"]
        game.keys.held.discard("w")
        seen["far"] = math.dist(seen["at"], game.land.p)
        for what in ("gather", "gather", "build"):
            goal = game.helm.tale.job(game.u)["goal"]
            seen.setdefault("goals", []).append(goal["type"])
            game.u.note(goal["type"], goal["key"], goal["n"])
            game.helm.tale.step(game.helm)
        seen["next"], seen["stone"] = game.helm.tale.stage(game.u)["title"], game.u.you.pack.get("stone", 0)

    def after(view, g):
        game = g["game"]
        seen["errors"] = list(game.scripts.errors)

    r = harness.run("tallow_reach.py", frames=60, size=(960, 540), save={56: shot("tallow_reach.png")},
                    script={4: [go], 8: [there], 40: [walked], 58: [after]})
    folder = os.path.join(ws, "games", "tallow_reach")
    check("tallow ran", r.frames == 60)
    check("tallow: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "radio.py")))
    check("tallow: the first voyage is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False, False, False], seen)
    check("tallow: a voyage that begins on foot, on the only world there is", seen.get("foot") == (
        "foot", 1, "Something to stand on"), seen)
    check("tallow: W walks", seen.get("far", 0) > 0.5, seen)
    check("tallow: a story that stays on the ground", seen.get("goals") == ["gather", "gather", "build"]
          and seen["next"] == "Who lives here, then" and seen["stone"] >= 40, seen)
    check("tallow: no script errors", seen.get("errors") == [], seen)

    def again(view, g):
        seen["had"] = g["game"].load()

    def still(view, g):
        game = g["game"]
        ready(game)
        seen["on"] = game.index, game.helm.tale.stage(game.u)["title"], game.helm.mode

    harness.run("tallow_reach.py", frames=12, size=(960, 540), script={4: [again], 8: [still]}, keep_saves=True)
    os.environ["ANDOPY_WORKSPACE"] = harness.WORKSPACE
    check("tallow: the voyage is carried on", seen.get("had") and seen.get("on") == (
        1, "Who lives here, then", "foot"), seen)
    check("tallow: the frame is drawn", busy(shot("tallow_reach.png")) > 10)


def test_wintergate():
    """Wintergate: the strategy example saves its maker project; a battle's fought, and is there the next time."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-winter-")
    seen = {}

    def ready(game):
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(3)]
        game.go(0)

    def digging(view, g):
        ready(g["game"])
        for _ in range(600):                                    # (a minute of it)
            g["game"].world.step()

    def after(view, g):
        game = g["game"]
        seen["ore"], seen["t"] = game.world.sides[0].tally["ore"], game.world.t
        seen["errors"] = list(game.scripts.errors)

    r = harness.run("wintergate.py", frames=80, size=(960, 540), save={76: shot("wintergate.png")},
                    script={4: [go], 8: [digging], 78: [after]})
    folder = os.path.join(ws, "games", "wintergate")
    check("wintergate ran", r.frames == 80)
    check("wintergate: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "radio.py")))
    check("wintergate: the first battle is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False], seen)
    check("wintergate: the navvies dig", seen.get("ore", 0) >= 50, seen)
    check("wintergate: no script errors", seen.get("errors") == [], seen)

    def again(view, g):
        seen["had"] = g["game"].load()

    def there(view, g):
        ready(g["game"])
        seen["on"] = g["game"].world.t - seen["t"]

    harness.run("wintergate.py", frames=12, size=(960, 540), script={4: [again], 8: [there]}, keep_saves=True)
    os.environ["ANDOPY_WORKSPACE"] = harness.WORKSPACE
    check("wintergate: the battle is carried on", seen.get("had") and 0 <= seen.get("on", -1) < 20, seen)
    check("wintergate: the frame is drawn", busy(shot("wintergate.png")) > 10)


def test_lost_property():
    """Lost Property: the stealth example saves its maker project; W creeps in, and the night's there the next time."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-lost-")
    seen = {}

    def ready(game):
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(3)]
        game.go(0)

    def creep(view, g):
        ready(g["game"])
        g["game"].keys.held.add("w")
        seen["from"] = g["game"].night.you.x, g["game"].night.you.z

    def after(view, g):
        game = g["game"]
        y = game.night.you
        seen["in"] = math.dist((y.x, y.z), seen["from"]) > 0.5
        seen["errors"] = list(game.scripts.errors)
        game.took = 77.0

    r = harness.run("lost_property.py", frames=80, size=(960, 540), save={76: shot("lost_property.png")},
                    script={4: [go], 8: [creep], 78: [after]})
    folder = os.path.join(ws, "games", "lost_property")
    check("lost property ran", r.frames == 80)
    check("lost property: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "lostproperty.py")))
    check("lost property: the first job is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False], seen)
    check("lost property: W creeps in", seen.get("in"), seen)
    check("lost property: no script errors", seen.get("errors") == [], seen)

    def again(view, g):
        seen["had"] = g["game"].load()

    def there(view, g):
        ready(g["game"])
        seen["t"] = g["game"].took

    harness.run("lost_property.py", frames=12, size=(960, 540), script={4: [again], 8: [there]}, keep_saves=True)
    os.environ["ANDOPY_WORKSPACE"] = harness.WORKSPACE
    check("lost property: the night is carried on", seen.get("had") and 77 <= seen.get("t", 0) < 80, seen)
    check("lost property: the frame is drawn", busy(shot("lost_property.png")) > 10)


def test_thrumble_bells():
    """Thrumble Bells: the climbing example saves its maker project, and without a headset shows its cliffs."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-bells-")
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(3)]
        game.go(0)

    def ready(view, g):
        game = g["game"]
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)

    def after(view, g):
        game = g["game"]
        seen["play"], seen["errors"] = (game.state, game.crag.climb() == game.crag.top), list(game.scripts.errors)

    r = harness.run("thrumble_bells.py", frames=30, size=(960, 540), save={26: shot("thrumble_bells.png")},
                    script={4: [go], 8: [ready], 28: [after]})
    os.environ["ANDOPY_WORKSPACE"] = harness.WORKSPACE
    folder = os.path.join(ws, "games", "thrumble_bells")
    check("thrumble bells ran", r.frames == 30)
    check("thrumble bells: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "thrumble.py")))
    check("thrumble bells: the first cliff is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False], seen)
    check("thrumble bells: it's there, and there's a way up", seen.get("play") == ("play", True), seen)
    check("thrumble bells: no script errors", seen.get("errors") == [], seen)
    check("thrumble bells: the frame is drawn", busy(shot("thrumble_bells.png")) > 10)


def test_feathermoor():
    """Feathermoor, flat: things come when they're looked at and fetched, and all five feathers from the first spot."""
    seen = {}

    def play(view, g):
        yield
        yield
        fair = g["state"]["fair"]
        x0, y0, x1, y1 = g["fetch"].rect()
        at = (x0 + x1) / 2, (y0 + y1) / 2

        def aim(p):
            d = np.asarray(p, float) - fair.eye
            fair.yaw = float(np.degrees(np.arctan2(-d[0], -d[2])))
            fair.pitch = float(np.degrees(np.arctan2(d[1], np.hypot(d[0], d[2]))))

        def fetch(p, to=None, n=22):
            aim(p)
            yield
            yield
            harness.touch(view, "down", *at)
            for _ in range(n):
                yield
            if to is not None:
                aim(to)
                for _ in range(n):
                    yield
            harness.touch(view, "up", *at)
            yield
            yield

        for _ in range(20):
            yield
        seen["steady"] = sum(t.body.p[1] > 1.15 for t in fair.things if t.kind == "can"), fair.done.copy()
        seen["here"] = fair.pos.copy()
        yield from fetch(fair.doors["lever/arm"].matrix[:3] @ (0, 0.4, 0, 1))
        seen["lever"] = "lever" in fair.done
        for t in [t for t in fair.things if t.kind == "fruit"]:
            yield from fetch(t.body.p, (-0.85, 0.62, -0.75))
        for _ in range(20):
            yield
        seen["fruit"] = "fruit" in fair.done, tuple(int(n) for n in fair.count)
        yield "crate"
        yield from fetch(fair.doors["dresser/drawer_3"].matrix[:3] @ (0, 0.13, 0.04, 1))
        yield "drawer"
        yield from fetch(fair.plume.body.p)
        seen["drawer"] = "drawer" in fair.done
        for n, x in (("wardrobe/door_l", 0.45), ("wardrobe/door_r", -0.45)):
            yield from fetch(fair.doors[n].matrix[:3] @ (x, 1.0, 0.05, 1))
        yield from fetch(fair.bear.body.p, (0.85, 0.75, -0.75))
        for _ in range(30):
            yield
        seen["teddy"] = "teddy" in fair.done, fair.bear.body.p.tolist()
        for _ in range(12):
            up = [t for t in fair.things if t.kind == "can" and t.body.p[1] > 1.1]
            if not up:
                break
            yield from fetch(max(up, key=lambda t: t.body.p[1]).body.p, (1.5, 0.6, 0.5))
        seen["cans"], seen["all"] = "cans" in fair.done, sorted(fair.done)
        seen["stood"] = float(np.linalg.norm(fair.pos - seen["here"]))
        fair.yaw, fair.pitch = 0.0, 5.0
        yield
        yield "won"
        fair.again()
        yield
        seen["again"] = not fair.done and fair.count[0] == 0

    _pictures("feathermoor.py", play, "feathermoor", 4000)
    check("feathermoor: nothing's done, or falls, by itself", seen.get("steady") == (6, set()), seen)
    check("feathermoor: the lever", seen.get("lever"), seen)
    check("feathermoor: fruit comes, and goes in the crate", seen.get("fruit") == (True, (6, 6)), seen)
    check("feathermoor: out of the drawer", seen.get("drawer"), seen)
    check("feathermoor: the bear's on its stool", seen.get("teddy", (0, ))[0], seen)
    check("feathermoor: the cans", seen.get("cans"), seen)
    check("feathermoor: all of it from one spot", len(seen.get("all", ())) == 5 and seen["stood"] < 1e-6, seen)
    check("feathermoor: and back as it was", seen.get("again"), seen)


def test_feathermoor_headset():
    """Feathermoor in a headset: it's on from the start, fruit flies to the hand, a drawer and a lever go with it."""
    from andopy_gui import vr
    seen = {}

    def play(view, g):
        head = vr.Pretend(size=(480, 480))
        vr.settings().update(inside=True)
        s = vr.start(view, head, samples=1)
        try:
            head.grip[0] = head.aim[0] = vr.Pose((-0.3, -0.5, -0.2), np.eye(3))
            for _ in range(5):
                yield
            fair = g["state"]["fair"]

            def point(at, p=(0.2, -0.35, -0.4)):
                q = (np.linalg.inv(s.world.origin) @ (*at, 1.0))[:3]
                z = np.asarray(p, float) - q
                z /= np.linalg.norm(z)
                x = np.cross((0.0, 1.0, 0.0), z)
                x /= np.linalg.norm(x)
                head.grip[1] = head.aim[1] = vr.Pose(p, np.stack([x, np.cross(z, x), z], 1))

            def here():
                return (s.world.origin @ (*head.grip[1].p, 1.0))[:3]

            t = next(t for t in fair.things if t.kind == "fruit")
            for _ in range(8):
                point(t.body.p)
                yield
            side = fair.world.hands[1]
            seen["aimed"] = side.far is not None and side.far[0].i in {q.body.i for q in fair.things}
            yield "headset"
            head.squeeze[1] = 1.0
            for _ in range(30):
                yield
            seen["hand"] = side.held is not None and float(np.linalg.norm(side.held.p - here())) < 0.15
            crate = np.linalg.inv(s.world.origin) @ (-0.85, 0.95, -0.75, 1.0)
            was = head.grip[1].p.copy()
            for k in range(20):
                head.grip[1] = head.aim[1] = vr.Pose(was + (crate[:3] - was) * (k + 1) / 20, head.grip[1].R)
                yield
            for _ in range(5):
                yield
            head.squeeze[1] = 0.0
            for _ in range(30):
                yield
            seen["fruit"] = fair.count[0]
            for name, spot, way in (("dresser/drawer_3", (0, 0.13, 0.04, 1), (0, 0, 0.3)),
                                    ("lever/arm", (0, 0.4, 0, 1), (0, -0.4, 0.15))):
                leaf = fair.doors[name]
                for _ in range(4):
                    point(leaf.matrix[:3] @ spot)
                    yield
                head.squeeze[1] = 1.0
                yield
                yield
                was = head.grip[1].p.copy()
                for k in range(25):
                    head.grip[1] = head.aim[1] = vr.Pose(was + np.array(way) * (k + 1) / 25, head.grip[1].R)
                    yield
                seen[name] = leaf.share
                head.squeeze[1] = 0.0
                yield
                yield
            for _ in range(20):
                point(fair.plume.body.p)
                yield
            head.squeeze[1] = 1.0
            for _ in range(30):
                yield
            seen["done"] = sorted(fair.done)
        finally:
            vr.stop(view)

    _pictures("feathermoor.py", play, "feathermoor", 4000)
    check("feathermoor, headset: pointed at", seen.get("aimed"), seen)
    check("feathermoor, headset: in the hand", seen.get("hand"), seen)
    check("feathermoor, headset: in the crate", seen.get("fruit") == 1, seen)
    check("feathermoor, headset: the drawer and the lever go with the hand", seen.get("dresser/drawer_3", 0) > 0.8 and
          seen.get("lever/arm", 0) > 0.8, seen)
    check("feathermoor, headset: two feathers", seen.get("done") == ["drawer", "lever"], seen)


def test_underhum():
    """Underhum: the backrooms example saves its maker project and is played; started with start="funrooms", it comes
    in by the playrooms, and out by the slide."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-underhum-")

    def ready(game):
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)

    def once(start, seen, save):
        def drive(view, g):
            yield
            game = g["game"]
            seen["title"] = game.state
            if start is None:
                game.go(0)
            yield
            ready(game)
            for n in range(3, 2500):
                yield
                if game.state == "play" and game.dim < 0.02:
                    break
            save[n + 2] = shot(seen["picture"])
            r = game.run
            seen["level"], seen["who"] = r.level.name, set(game.who)
            for _ in range(5):
                yield
            if start is not None:
                r.slide()
                for _ in range(5):
                    yield
            seen["state"], seen["errors"] = r.state, list(game.scripts.errors)
        return drive

    was = os.environ.pop("ANDOPY_START", None)
    try:
        for start, picture in ((None, "underhum.png"), ("funrooms", "underhum_playrooms.png")):
            if start is not None:
                os.environ["ANDOPY_START"] = start
            seen, save = {"picture": picture}, {-1: ""}
            r = harness.run("underhum.py", frames=4000, size=(960, 540), save=save, drive=once(start, seen, save))
            want = ("yellow", "in") if start is None else ("playrooms", "funrooms")
            check(f"underhum ran ({start})", r.frames > 10)
            check(f"underhum: where it begins ({start})", (seen.get("level"), seen.get("state")) == want, seen)
            check(f"underhum: who's in there ({start})", seen.get("who", set()) >= {"people", "looks"}, seen)
            check(f"underhum: no script errors ({start})", seen.get("errors") == [], seen)
            check(f"underhum: {picture} is drawn", busy(shot(picture)) > 8)
    finally:
        os.environ.pop("ANDOPY_START", None)
        if was is not None:
            os.environ["ANDOPY_START"] = was
        os.environ["ANDOPY_WORKSPACE"] = harness.WORKSPACE
    folder = os.path.join(ws, "games", "underhum")
    check("underhum: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "underhum.py")))


def test_cuttlewick_sound():
    """Cuttlewick Sound: the submarine example saves its maker project; the boat puts to sea and drives, and the dive's
    there the next time."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-dive-")
    seen = {}

    def ready(game):
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(3)]
        game.go(0)

    def off(view, g):
        ready(g["game"])
        g["game"].helm.cast_off()
        g["game"].keys.held.add("w")

    def after(view, g):
        game = g["game"]
        seen["speed"], seen["errors"] = game.sea.v, list(game.scripts.errors)
        game.sea.coins = 777

    r = harness.run("cuttlewick_sound.py", frames=80, size=(960, 540), save={76: shot("cuttlewick_sound.png")},
                    script={4: [go], 8: [off], 78: [after]})
    folder = os.path.join(ws, "games", "cuttlewick_sound")
    check("cuttlewick ran", r.frames == 80)
    check("cuttlewick: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "cuttlewick.py")))
    check("cuttlewick: the first dive is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False], seen)
    check("cuttlewick: W gets the boat going", seen.get("speed", 0) > 1, seen)
    check("cuttlewick: no script errors", seen.get("errors") == [], seen)

    def again(view, g):
        seen["had"] = g["game"].load()

    def there(view, g):
        ready(g["game"])
        seen["coins"] = round(g["game"].sea.coins)

    harness.run("cuttlewick_sound.py", frames=12, size=(960, 540), script={4: [again], 8: [there]}, keep_saves=True)
    os.environ["ANDOPY_WORKSPACE"] = harness.WORKSPACE
    check("cuttlewick: the dive is carried on", seen.get("had") and seen.get("coins") == 777, seen)
    check("cuttlewick: the frame is drawn", busy(shot("cuttlewick_sound.png")) > 10)


def test_kettleford_watch():
    """The Kettleford Watch: the tactics example saves its maker project; one of the band walks, and the battle is there
    the next time."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = ws = tempfile.mkdtemp(prefix="andopy-tactics-")
    seen = {}

    def ready(game):
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game._enter(game.loader.result)

    def go(view, g):
        game = g["game"]
        seen["title"], seen["locked"] = game.state, [game.unlocked(k) for k in range(3)]
        game.go(0)

    def off(view, g):
        ready(g["game"])
        g["game"].scene.clear()

    def walk(view, g):
        game = g["game"]
        b = game.battle
        one = b.heroes()[0]
        b.move(one, max(b.reach(one), key=lambda c: (c[1], c)))
        seen["at"] = one.at

    def after(view, g):
        game = g["game"]
        seen["errors"], seen["foes"] = list(game.scripts.errors), len(game.battle.foes())

    r = harness.run("kettleford_watch.py", frames=90, size=(960, 540), save={86: shot("kettleford_watch.png")},
                    script={4: [go], 8: [off], 20: [walk], 88: [after]})
    folder = os.path.join(ws, "games", "kettleford_watch")
    check("kettleford ran", r.frames == 90)
    check("kettleford: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "kettleford.py")))
    check("kettleford: the first battle is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False], seen)
    check("kettleford: no script errors, and the goblins are there", seen.get("errors") == []
          and seen.get("foes") == 4, seen)

    def again(view, g):
        seen["had"] = g["game"].load()

    def there(view, g):
        game = g["game"]
        ready(game)
        seen["still"] = game.battle.heroes()[0].at

    harness.run("kettleford_watch.py", frames=12, size=(960, 540), script={3: [again], 6: [there]}, keep_saves=True)
    os.environ["ANDOPY_WORKSPACE"] = harness.WORKSPACE
    check("kettleford: the battle is carried on where it was left", seen.get("had") and seen.get("still") == seen["at"],
          seen)
    check("kettleford is drawn", busy(shot("kettleford_watch.png")) > 10)


def test_ironvale_watch():
    """Ironvale Watch: the titan example starts on the bridge, takes the chair to pilot, and gets up again."""
    seen = {}

    def aboard(view, g):
        cmd = g["game"]
        seen["start"] = (cmd.state, cmd.game.spec["name"] if cmd.game else None)
        seen["decks"] = list(cmd.decks)
        seat = [e for e in cmd.game.entities if e.kind == "seat"]
        seen["seat"] = len(seat)
        seat[0].use(cmd.game.player)

    def piloting(view, g):
        cmd = g["game"]
        seen["pilot"] = cmd.state
        seen["heading0"] = cmd.pilot.heading

    def turned(view, g):
        cmd = g["game"]
        # D turns the titan right: on screen, right of +z is -x, so the heading falls (as in every game)
        seen["turn_d"] = ((cmd.pilot.heading - seen["heading0"] + 180) % 360) - 180

    def stood(view, g):
        cmd = g["game"]
        seen["stood"] = (cmd.state, cmd.game.spec["name"] if cmd.game else None)

    r = harness.run("ironvale_watch.py", frames=320, size=(960, 540),
                    save={200: shot("ironvale_watch.png")},
                    script={60: [aboard], 198: [piloting], 199: [("keydown", "d")], 214: [("keyup", "d")],
                            216: [turned], 220: [("keydown", "f")], 222: [("keyup", "f")], 300: [stood]})
    check("ironvale ran", r.frames == 320)
    check("ironvale: starts aboard on the bridge", seen.get("start") == ("aboard", "Bridge"))
    check("ironvale: eight decks", len(seen.get("decks", [])) == 8)
    check("ironvale: the command chair is a seat", seen.get("seat") == 1)
    check("ironvale: the chair hands over the controls", seen.get("pilot") == "pilot")
    check("ironvale: D turns the titan right", seen.get("turn_d", 0) < -0.5)
    check("ironvale: the frame is drawn", busy(shot("ironvale_watch.png")) > 10)
    check("ironvale: F gets up, back on the bridge", seen.get("stood") == ("aboard", "Bridge"))


def test_farhaul_traders():
    """Farhaul Traders: the trading example saves its project, starts in the Wren with markets and traders."""
    import tempfile
    ws = tempfile.mkdtemp(prefix="andopy-trade-")
    os.environ["ANDOPY_WORKSPACE"] = ws
    seen = {}

    def ready(view, g):
        game = g["game"]
        seen["state"], seen["index"] = game.state, game.index
        seen["ship"] = game.ships.ship.get("name") if game.ships.ship else None
        seen["worlds"] = sorted(w.name for w in game.worlds)
        seen["traders"] = sum(1 for n in game.trade.npcs if n.team == "trader")
        seen["places"] = len(game.trade.places)
        seen["z0"] = list(game.craft.pos)
        seen["barge"] = [d["class"] for d in game.project.data["ships"]["designs"] if d["name"] == "Hearthbarge"]

    def flown(view, g):
        game = g["game"]
        seen["moved"] = math.dist(game.craft.pos, seen["z0"])
        seen["errors"] = game.scripts.errors
        c, st = game.craft, game.stations[0]                 # the comms: dock, undock, a pirate, the shields
        c.pos = st.pos + (st.reach * 0.5, 0.0, 0.0)
        game.use()
        game.undock()
        heard = list(game.comms.asked)
        p = game.spawn_pirate("fighter", near=c.pos + (600.0, 0.0, 0.0), name="Gristle Vane")
        p.angry = False
        game.step(0.05)
        heard += game.comms.asked[-1:]
        game.comms.update(10.0)
        c.hurt(c.shield + 1.0, p)
        game.step(0.05)
        heard += game.comms.asked[-1:]
        game.comms.update(10.0)
        game.trade.crime(2, "test")
        heard += game.comms.asked[-1:]
        seen["comms"] = (st.name, heard)
        seen["voiced"] = {k: b.v.kind for (who, k), b in game._callers.items()}
        game.foes.remove(p)

    r = harness.run("farhaul_traders.py", frames=150, size=(960, 540),
                    save={148: shot("farhaul_traders.png")},
                    script={110: [ready, ("keydown", "w")], 140: [("keyup", "w")], 146: [flown]})
    folder = os.path.join(ws, "games", "farhaul_traders")
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("farhaul ran", r.frames == 150)
    check("farhaul: saved as a maker project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "farhaul.py")))
    check("farhaul: in the start system in the Wren", seen.get("state") == "play" and seen.get("index") == 0
          and seen.get("ship") == "Wren")
    check("farhaul: Meadowreach and Ironhollow to land on", seen.get("worlds") == ["Ironhollow", "Meadowreach"])
    check("farhaul: traders fly, and the galaxy's markets are known", seen.get("traders", 0) >= 1
          and seen.get("places", 0) >= 10)
    check("farhaul: W throttles up", seen.get("moved", 0) > 20)
    check("farhaul: the Hearthbarge superfreighter is for sale", seen.get("barge") == ["superfreighter"])
    check("farhaul: no script errors", not seen.get("errors"))
    comms = r.globals["space_play"].COMMS
    name, heard = seen.get("comms") or ("", [])

    def said(who, lines, **words):
        return any(w == who and line in [x.format(**words) for x in lines] for w, line in heard)
    check("farhaul comms: station control clears you to dock and sees you off",
          said(name, comms["control"]["dock"], name=name) and said(name, comms["control"]["undock"], name=name))
    check("farhaul comms: a pirate taunts you", said("Gristle Vane", comms["pirate"]["taunt"]))
    check("farhaul comms: the ship's computer calls the shields down", said("Wren", comms["computer"]["shields"]))
    check("farhaul comms: the police order you to stop", any(w.endswith(" police") and line in comms["police"]["halt"]
                                                             for w, line in heard))
    check("farhaul comms: a robot computer, a woman police officer",
          seen.get("voiced", {}).get("computer") == "robot" and seen["voiced"].get("police") == "woman")
    check("farhaul: the frame is drawn", busy(shot("farhaul_traders.png")) > 10)



def test_galactic_research():
    """Galactic Dominion's research and shipyard: hulls locked until researched, the Research window, the
    shipyard on the researched hulls and parts, a design added to the base's build list, trained, and drawn
    from its own model."""
    from procibattle import dominion as D
    seen = {}

    def start(view, g):
        game = g["game"]
        game.race, game.rivals = "human", 1
        game.start(seed=8)
        while not game.loader.run():
            pass
        game.begin(game.loader.result)
        w, me = game.world, game.world.player
        for f in w.factions[1:]:
            f.ai = None
        me.alloy = me.energy = 20000
        base = me.bases()[0]
        seen["locked"] = not w.train(base, "frigate") and not me.can_build("cruiser")
        game.show_research = True
        seen["started"] = w.research(me, "frigate") and me.research[0] == "frigate"

    def learn(view, g):
        game = g["game"]
        w, me = game.world, game.world.player
        for _ in range(int(D.TECHS["frigate"]["time"] / 0.5) + 2):
            w.step(0.5)
        game.step(0.01)
        seen["learned"] = me.can_build("frigate") and "frigate" in me.known
        seen["heard"] = any(s == "Adviser" for s, _ in game.radio.asked)
        w.learn(me, "railgun")
        game.show_research = False
        game.pick = me.bases()[0]
        yard = game.open_yard("gunship")
        seen["rules"] = (yard.rules.unlocked == me.parts() and "frigate" in yard.rules.classes
                         and "cruiser" not in yard.rules.classes)

    def design(view, g):
        game = g["game"]
        yard = game.yard
        yard.pick_slot("weapon1")
        yard.fit("railgun_s1")
        yard.d["name"] = "Longshot"
        seen["done"] = yard.finish(True)

    def train(view, g):
        game = g["game"]
        w, me = game.world, game.world.player
        seen["designed"] = "Longshot" in me.designs and game.yard is None
        base = me.bases()[0]
        seen["queued"] = w.train(base, "Longshot")
        for _ in range(int(me.spec("Longshot")["time"] / 0.5) + 2):
            w.step(0.5)
        game.step(0.01)
        u = next((u for u in me.units(kind="gunship") if u.design == "Longshot"), None)
        seen["trained"] = u is not None and u.range > D.UNITS["gunship"]["range"]
        if u is not None:
            seen["model"] = game.models.ship(u) is game.models.design(me, "Longshot")
            game.centre = [u.pos[0], u.pos[1]]
            game.zoom = 400.0
            game.sel, game.pick = [u], None

    r = harness.run("galactic_dominion.py", frames=40, size=(960, 600),
                    save={8: shot("dominion_research.png"), 18: shot("dominion_shipyard.png"),
                          36: shot("dominion_design.png")},
                    script={3: [start], 12: [learn], 22: [design], 28: [train]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("dominion research ran", r.frames == 40)
    check("dominion research: frigates and cruisers are locked at first", seen.get("locked"))
    check("dominion research: research starts and finishes, and the adviser says so",
          seen.get("started") and seen.get("learned") and seen.get("heard"))
    check("dominion shipyard: researched hulls and parts only", seen.get("rules"))
    check("dominion shipyard: a design is added to the build list", seen.get("done") and seen.get("designed"))
    check("dominion shipyard: the design trains with its own numbers and model",
          seen.get("queued") and seen.get("trained") and seen.get("model"))


def test_galactic_mouse():
    """Galactic Dominion with keyboard and mouse: a left click picks a ship and never orders, a right click
    orders a move and keeps the pick, the wheel zooms, and a left click on space lets go."""
    seen = {}

    def start(view, g):
        game = g["game"]
        game.ctl.set_mode("mouse", save_it=False)
        game.start(seed=5)
        while not game.loader.run():
            pass
        game.begin(game.loader.result)
        ship = game.world.player.units(kind="gunship")[0]
        game.centre, game.zoom = [ship.pos[0], ship.pos[1]], 900.0
        seen["ship"] = ship

    def clicks(view, g):
        game, ship = g["game"], seen["ship"]
        game.tap(*game.screen(ship.pos), order=False)
        seen["picked"] = game.sel == [ship]
        x2, y2 = game.screen((ship.pos[0] + 120.0, ship.pos[1] + 60.0))
        seen["to"] = (float(x2), float(y2))
        game.tap(x2, y2, order=False)          # a left click on space: lets go, orders nothing
        seen["no_order"] = game.sel == [] and (ship.order is None or ship.order["kind"] != "move")
        game.tap(*game.screen(ship.pos), order=False)
        seen["zoom"] = game.zoom

    def right(view, g):
        game, ship = g["game"], seen["ship"]
        seen["ordered"] = ship.order is not None and ship.order["kind"] == "move" and game.sel == [ship]
        seen["zoomed"] = game.zoom < seen["zoom"]

    def go(view, g):
        x, y = seen["to"]
        harness.mouse(view, "motion", x, y)
        harness.mouse(view, "press", x, y, b=3)
        harness.mouse(view, "release", x, y, b=3)
        harness.mouse(view, "wheel", x, y, d=1)

    harness.run("galactic_dominion.py", frames=20, script={2: [start], 4: [clicks], 5: [go], 9: [right]})
    check("galactic mouse: a left click picks a ship; on space it lets go and orders nothing",
          seen.get("picked") and seen.get("no_order"))
    check("galactic mouse: a right click orders the move, keeping the pick; the wheel zooms",
          seen.get("ordered") and seen.get("zoomed"))


def test_galactic_dominion():
    """Galactic Dominion: the race menu, the system view (select, move, train, build), the galaxy view
    (send ships along a lane), AI rivals, and victory."""
    from procibattle import dominion as D
    seen = {}

    def start(view, g):
        game = g["game"]
        seen["menu"] = game.state == "menu"
        game.race, game.rivals = "robot", 2
        game.rival_races = ["horror", "furrian", "human"]
        game.difficulty = "hard"
        game.start(seed=5)
        while not game.loader.run():
            pass
        game.begin(game.loader.result)
        w = game.world
        seen["play"] = (game.state, game.mode, len(w.systems), [f.race for f in w.factions])
        seen["hard"] = w.difficulty == "hard" and w.factions[1].ai.need < 1.0
        me = w.player
        seen["home"] = game.sys == me.bases()[0].system and isinstance(game.pick, D.Base)
        me.alloy = me.energy = 20000
        w.learn(me, "frigate")
        w.learn(me, "own")
        w.pop_events()                          # a head start, not news
        seen["train"] = w.train(me.bases()[0], "frigate") and me.bases()[0].queue == ["frigate"]

    def select(view, g):
        game = g["game"]
        me = game.world.player
        ship = me.units(kind="gunship")[0]
        game.centre = [ship.pos[0], ship.pos[1]]
        game.zoom = 900.0
        seen["ship"] = ship

    def tap_ship(view, g):
        game = g["game"]
        ship = seen["ship"]
        x, y = game.screen(ship.pos)
        game.tap(x, y)
        seen["selected"] = game.sel == [ship]
        seen["picked"] = list(game.radio.asked)
        x2, y2 = game.screen((ship.pos[0] + 120.0, ship.pos[1] + 60.0))
        game.tap(x2, y2)
        seen["moving"] = ship.order is not None and ship.order["kind"] == "move"
        seen["ordered"] = list(game.radio.asked)

    def shield_fight(view, g):
        game = g["game"]
        w = game.world
        ship = seen["ship"]
        foe = w.spawn("frigate", w.factions[1], ship.system, (ship.pos[0] + 150.0, ship.pos[1]))
        seen["foe"] = foe
        hull, full = ship.hp, ship.shield
        foe.target = ship
        for _ in range(3):
            w._fire(0.1)
            game.shields_step(0.02)
        seen["soaked"] = ship.shield < full and ship.hp == hull and foe.shield < foe.max_shield
        b = game.lit.get(ship)
        if b is not None and b.hits:                  # on the side facing the foe
            at = game.bubbles.surface(b, game.model_of(ship)[1], b.hits[0][0])
            seen["lit"] = at[0] > ship.pos[0] and len(game.fx.live) > 0
        end = game.beam_end(foe, ship)              # the foe's fire stops at the shield wall
        seen["wall"] = end[0] > ship.pos[0] + 1.0 and abs(end[2] - ship.pos[1]) < ship.size * 2
        game.centre = [ship.pos[0] + 60.0, ship.pos[1]]
        game.zoom = 420.0

    def shield_down(view, g):
        game = g["game"]
        w, ship, foe = game.world, seen["ship"], seen["foe"]
        ship.hurt(ship.shield + 1.0, foe)
        seen["down"] = ship.shield == 0 and any(e[0] == "shield_down" for e in w.events)
        end = game.beam_end(foe, ship)              # and reaches the hull once the shield is down
        seen["through"] = abs(end[0] - ship.pos[0]) < 1e-3 and abs(end[2] - ship.pos[1]) < 1e-3
        foe.hurt(1e9)
        ship.hit_by = None
        game.radio.stop()                       # its "taking fire" call is over: the radio is free again
        game.radio._pending = None
        game.zoom = 900.0

    def galaxy(view, g):
        game = g["game"]
        w, me = game.world, game.world.player
        game.mode = "galaxy"
        game.sel = me.units(kind="fighter")
        to = next((k for k in w.neighbours(game.sys) if w.systems[k].owner is None), w.neighbours(game.sys)[0])
        seen["to"] = to

    def send(view, g):
        game = g["game"]
        s = game.world.systems[seen["to"]]
        x, y = game.screen((s.pos[0] * 14.0, s.pos[1] * 14.0))
        game.tap(x, y)
        seen["sent"] = bool(game.sel) and all(u.order and u.order["system"] == seen["to"] for u in game.sel)
        seen["jumped"] = list(game.radio.asked)

    def build(view, g):
        game = g["game"]
        w, me = game.world, game.world.player
        game.mode = "system"
        planet = w.systems[game.sys].planets[0]
        game.pick = planet
        builder = me.units(kind="constructor")[0]
        seen["build"] = w.order([builder], "build", planet=planet, building="mine")
        for _ in range(900):
            w.step(0.2)
        game.radio.update(10.0)                 # three minutes went by for the radio too: its last line is over
        seen["mine"] = [b.kind for b in planet.buildings if b.owner is me and b.built]
        seen["frigates"] = len(me.units(kind="frigate"))
        seen["lane"] = [u.system for u in me.units(kind="fighter")]
        seen["ai"] = [(f.race, len(f.units()), len(f.buildings())) for f in w.factions[1:]]

    def land(view, g):
        game = g["game"]
        seen["news"] = list(game.radio.asked)
        planet = game.world.systems[game.sys].planets[0]
        game.land(planet)
        seen["landed"] = game.mode == "planet" and game.planet is planet

    def plot(view, g):
        game = g["game"]
        w, me, planet = game.world, game.world.player, game.planet
        free = next(k for k in range(D.SLOTS) if k not in {b.slot for b in planet.buildings})
        x, y, z = game.site(planet)["plots"][free]
        c = procgen.project(game.cam, game.frame, np.array([x, y + 4.0, z], dtype=np.float32))
        game.tap(c[0], c[1])
        seen["plot"] = (game.plot, free)
        builder = me.units(kind="constructor")[0]
        seen["own_building"] = (w.order([builder], "build", planet=planet, building="foundry", slot=game.plot)
                                and not w.order([builder], "build", planet=planet, building="hive"))
        for _ in range(400):
            w.step(0.2)
            if builder.idle():
                break
        seen["foundry"] = [b.slot for b in planet.buildings if b.kind == "foundry" and b.built]
        base = me.bases()[0]
        seen["own_ship"] = w.train(base, "mender") and not w.train(base, "carrier")

    def demolish(view, g):
        game = g["game"]
        w, planet = game.world, game.planet
        mine = next(b for b in planet.buildings if b.kind == "mine")
        before = w.player.alloy
        seen["demolished"] = w.demolish(mine) and w.player.alloy > before
        game.step(0.01)
        game.mode = "system"

    def win(view, g):
        game = g["game"]
        w = game.world
        foe = w.factions[1].units()[0]
        w.player.bases()[0].hurt(1.0, foe)
        game.step(0.01)
        seen["alarm"] = list(game.radio.asked)
        for f in w.factions[1:]:
            for b in f.bases(built=False):
                b.hurt(1e9)
            for u in f.units(kind="constructor"):
                u.hurt(1e9)
        for _ in range(12):
            w.step(0.1)
        seen["over"] = (w.over, w.winner is w.player)

    r = harness.run("galactic_dominion.py", frames=70, size=(960, 600),
                    save={12: shot("dominion_system.png"), 16: shot("dominion_shields.png"),
                          28: shot("dominion_galaxy.png"),
                          36: shot("dominion_planet.png"), 46: shot("dominion_surface.png"),
                          66: shot("dominion_won.png")},
                    script={3: [start], 8: [select], 11: [tap_ship], 13: [shield_fight], 18: [shield_down],
                            20: [galaxy], 22: [send], 32: [build],
                            38: [land], 41: [plot], 50: [demolish], 60: [win]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print({k: v for k, v in seen.items() if k != "ship"})
    check("dominion ran", r.frames == 70)
    check("dominion: the race menu first", seen.get("menu"))
    check("dominion: robots against two rivals in four systems",
          seen.get("play") == ("play", "system", 4, ["robot", "horror", "furrian"]))
    check("dominion: starts looking at your base", seen.get("home"))
    check("dominion: the base trains ships", seen.get("train") and seen.get("frigates", 0) >= 1)
    check("dominion: tap a ship to select it, then space to move it", seen.get("selected") and seen.get("moving"))
    check("dominion: shields take fire before the hull", seen.get("soaked"))
    check("dominion: a struck shield lights up on the side facing the shooter", seen.get("lit"))
    check("dominion: a shield goes down", seen.get("down"))
    check("dominion: fire stops at a shield's wall, and reaches the hull once it's down",
          seen.get("wall") and seen.get("through"))
    check("dominion: the galaxy view sends ships along a lane", seen.get("sent")
          and seen.get("lane") and all(s == seen.get("to") for s in seen["lane"]))
    check("dominion: a constructor builds a mine", seen.get("build") and "mine" in seen.get("mine", []))
    check("dominion: AI rivals build up", all(n >= 3 for _, n, _b in seen.get("ai", [])))
    check("dominion: hard rivals", seen.get("hard"))
    check("dominion: the planet view opens", seen.get("landed"))
    check("dominion: tap a plot to pick it", seen.get("plot") and seen["plot"][0] == seen["plot"][1])
    check("dominion: robots build their own foundry, in the plot, and no hive",
          seen.get("own_building") and seen.get("foundry") == [seen["plot"][1]])
    check("dominion: robots train menders, not carriers", seen.get("own_ship"))
    check("dominion: demolishing gives half back", seen.get("demolished"))
    check("dominion: wiping out the rivals wins", seen.get("over") == (True, True))
    game, gd = r.globals["game"], r.globals

    def heard(asked, who, lines):
        return any(s in who and line in lines for s, line in asked)
    crew, adviser = gd["CREW"], gd["ADVISER"]
    check("dominion radio: robot crews and a robot adviser, in a harsh tongue",
          game.adviser.v.kind == "robot" and game.adviser.lang.style == "harsh")
    check("dominion radio: a picked ship answers", heard(seen.get("picked", []), {"Gunship"},
                                                         crew["warship"]["select"]))
    check("dominion radio: a move order is answered", heard(seen.get("ordered", []), {"Gunship"},
                                                            crew["warship"]["move"]))
    check("dominion radio: ships sent to another system jump",
          heard(seen.get("jumped", []), {"Fighter"}, crew["warship"]["jump"]))
    news = seen.get("news", [])
    check("dominion radio: new ships and buildings are reported",
          heard(news, {"Frigate", "Fighter", "Gunship", "Miner", "Constructor"},
                sum((c["ready"] for c in crew.values()), []) + crew["warship"]["done"])
          or any(s == "Adviser" for s, _ in news))
    check("dominion radio: the adviser calls an attack on the base",
          heard(seen.get("alarm", []), {"Adviser"}, [x.format(where=w) for x in adviser["base"]
                                                    for w in [s.name for s in game.world.systems]]))
    check("dominion radio: and the victory", heard(game.radio.asked, {"Adviser"}, adviser["win"]))
    for name in ("dominion_system.png", "dominion_galaxy.png", "dominion_planet.png", "dominion_surface.png",
                 "dominion_won.png"):
        check(f"dominion: {name} is drawn", busy(shot(name)) > 10)

def test_ashen_texel():
    """Ashen Spiral's texel look, picked in the Sanctum: the floor splatted at 256, foes blocky over it."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = tempfile.mkdtemp(prefix="andopy-ashen-texel-")
    seen = {}

    def start(view, g):
        g["looks"].update(pick=4, blocky=True)
        g["start_run"]()

    def playing(view, g):
        game, lk = g["game"], g["gpu"].get("look")
        seen["look"] = lk is not None and lk.splatter.size == 256 and lk.blocky == 3
        seen["splats"] = lk is not None and lk.stats["grid"] > 5000
        foe = game["foes"][0]
        game["pos"] = foe["pos"] + np.array([0.0, 0.0, 3.0])
        game["yaw"], game["pitch"] = 0.0, -10.0          # facing -z: at the foe
        seen["level"] = id(g["gpu"]["level"])

    harness.run("ashen_spiral.py", frames=60, size=(960, 540), script={3: [start], 40: [playing]},
                save={39: shot("ashen_texel.png"), 60: shot("ashen_texel_foe.png")})
    check("ashen texel: the Sanctum's look splats the floor", seen.get("look") and seen.get("splats"))
    check("ashen texel: frames show the splatted floor and a foe", busy(shot("ashen_texel.png")) > 10
          and busy(shot("ashen_texel_foe.png")) > 10)


def test_ashen_mouse():
    """Ashen Spiral with keyboard and mouse, chosen in the Sanctum: locked in play, the mouse looks and the
    left button attacks; a perk's window frees the mouse."""
    import tempfile
    os.environ["ANDOPY_WORKSPACE"] = tempfile.mkdtemp(prefix="andopy-ashen-mouse-")
    seen = {}

    def start(view, g):
        g["ctl"].set_mode("mouse", save_it=False)
        g["start_run"]()

    def playing(view, g):
        game = g["game"]
        seen["locked"] = view.pointer_locked
        seen["yaw"], seen["cool"] = game["yaw"], game["cool"]

    def looked(view, g):
        seen["turned"] = g["game"]["yaw"] < seen["yaw"] - 5
        seen["attacked"] = g["game"]["cool"] > 0 or g["run"]["ammo"] < g["magazine"](g["run"]["weapon"])

    def perk(view, g):
        g["run"]["offer"] = ["tough", "brutal", "quick"]

    def offered(view, g):
        seen["freed"] = not view.pointer_locked

    harness.run("ashen_spiral.py", frames=56, size=(960, 540), script={
        3: [start], 40: [playing], 41: [("mouse", "motion", {"dx": 80.0}), ("mouse", "press", {"b": 1})],
        44: [("mouse", "release", {"b": 1}), looked], 46: [perk], 50: [offered]},
        save={45: shot("ashen_mouse.png")})
    check("ashen mouse: the mouse locks in play", seen.get("locked"))
    check("ashen mouse: it looks around and the left button attacks", seen.get("turned") and seen.get("attacked"))
    check("ashen mouse: a perk's window frees the mouse", seen.get("freed"))


def test_ashen_spiral():
    """Ashen Spiral: the Sanctum's upgrades, a run's weapon, kills, perks, loot, a boss floor, death and embers."""
    import tempfile
    ws = tempfile.mkdtemp(prefix="andopy-ashen-")
    os.environ["ANDOPY_WORKSPACE"] = ws
    seen = {}

    def sanctum(view, g):
        seen["state0"] = g["game"]["state"]
        g["sanctum"]["embers"] = 30
        seen["bought"] = g["buy"]("vitality") and g["buy"]("armoury")
        seen["left"] = g["sanctum"]["embers"]
        seen["too_dear"] = not g["buy"]("second_wind")
        g["start_run"]()
        seen["hp"] = (g["run"]["hp"], g["max_hp"]())
        seen["rarity"] = g["run"]["weapon"]["rarity"]

    def fight(view, g):
        game, run = g["game"], g["run"]
        seen["playing"] = game["state"] == "play" and run["depth"] == 1
        seen["foes"] = len(game["foes"])
        foe = game["foes"][0]
        game["pos"] = foe["pos"] + np.array([0.0, 0.0, 3.0])
        game["yaw"], game["pitch"] = 0.0, 0.0          # facing -z: at the foe
        hp0 = foe["hp"]
        for _ in range(3):
            game["cool"], run["reload"] = 0.0, 0.0
            g["attack"]()
        for _ in range(40):
            g["bolts"](1 / 30)
        seen["shot"] = foe["hp"] < hp0 or foe["state"] == "dead"
        level = run["level"]
        for f in game["foes"]:
            if f["state"] != "dead":
                g["strike"](f, 1e5, run["weapon"])
        seen["kills"], seen["embers"] = run["kills"], run["embers"]
        seen["levelled"] = run["level"] > level and run["offer"] is not None
        seen["paused"] = game["time"]

    def perk(view, g):
        run = g["run"]
        seen["waited"] = g["game"]["time"] == seen.get("paused")
        hp = g["max_hp"]()
        g["take_perk"]("tough") if "tough" in run["offer"] else g["take_perk"](run["offer"][0])
        seen["perk"] = run["perks"]
        seen["tough"] = "tough" not in run["perks"] or g["max_hp"]() == hp + 20
        while run["offer"]:
            g["take_perk"](run["offer"][0])

    def loot(view, g):
        game, run = g["game"], g["run"]
        import random as _r
        w = g["roll_weapon"](_r.Random(5), boss=True)
        game["loot"].append({"w": w, "pos": game["pos"].copy()})
        g["pick_up"](0.0)
        seen["near"] = game["near"] is not None and game["near"][0] == "loot"
        old = run["weapon"]
        g["use"](*game["near"])
        seen["took"] = run["weapon"] is w and any(lt["w"] is old for lt in game["loot"])
        seen["boss_rarity"] = w["rarity"] in ("epic", "legendary")
        d = game["d"]
        ex, ey = d.exit
        game["pos"] = np.array([(ex + 0.5) * g["C"], 0.0, (ey + 0.5) * g["C"]])

    def stairs(view, g):
        game, run = g["game"], g["run"]
        seen["down"] = game["state"] == "down"
        run["gold"], flasks = 100, run["flasks"]
        seen["shrine"] = g["shrine"]("flask", 25) and run["flasks"] == flasks + 1 and run["gold"] == 75
        run["depth"] = 2
        g["deeper"]()

    def boss(view, g):
        game, run = g["game"], g["run"]
        seen["floor3"] = game["state"] == "play" and run["depth"] == 3
        b = next((f for f in game["foes"] if f["boss"]), None)
        seen["boss"] = b is not None and b["hp"] > 300
        if b is not None:
            b["state"] = "chase"
            game["pos"] = b["pos"] + np.array([0.0, 0.0, 4.0])
            game["yaw"] = 0.0
            ward, hp = run["ward"], run["hp"]
            seen["ward_cast"] = ward.cast() and not ward.ready
            g["hurt"](15, "test", b["pos"] + (0, 1.0, 0))    # the boss's blow, from in front
            seen["ward_soaked"] = run["hp"] == hp and ward.value == ward.capacity - 15 and ward.hits[0][0][2] < -0.5

    def dead(view, g):
        game, run = g["game"], g["run"]
        run["hp"] = -5
        g["step"](1 / 30)
        seen["dead"] = game["state"] == "dead"
        seen["banked"] = run.get("banked", 0) > 0 and g["sanctum"]["embers"] == seen["left"] + run["banked"]
        with open(g["SAVE"]) as f:
            saved = json.load(f)
        seen["saved"] = saved["ranks"] == {"vitality": 1, "armoury": 1} and saved["best"] == 3
        seen["heard"] = list(g["speech"].asked)

    r = harness.run("ashen_spiral.py", frames=150, size=(960, 540),
                    save={40: shot("ashen_spiral.png"), 52: shot("ashen_perk.png"), 118: shot("ashen_boss.png"),
                          140: shot("ashen_dead.png"), 148: shot("ashen_sanctum.png")},
                    script={3: [sanctum], 50: [fight], 54: [perk], 60: [loot], 66: [stairs], 110: [boss],
                            138: [dead], 144: [lambda view, g: g["game"].update(state="sanctum")]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("ashen spiral ran", r.frames == 150)
    check("ashen spiral: starts in the Sanctum", seen.get("state0") == "sanctum")
    check("ashen spiral: embers buy upgrades, not past what you have", seen.get("bought") and seen.get("left") == 7
          and seen.get("too_dear"))
    check("ashen spiral: upgrades shape the run", seen.get("hp") == (115, 115) and seen.get("rarity") == "uncommon")
    check("ashen spiral: a floor with foes", seen.get("playing") and seen.get("foes", 0) >= 3)
    check("ashen spiral: the weapon's bolts hit", seen.get("shot"))
    check("ashen spiral: kills earn embers and levels", seen.get("kills", 0) >= 3 and seen.get("embers", 0) > 0
          and seen.get("levelled"))
    check("ashen spiral: a perk, while the game waits", seen.get("perk") and seen.get("tough")
          and seen.get("waited"))
    check("ashen spiral: USE takes a dropped weapon, leaving yours", seen.get("near") and seen.get("took")
          and seen.get("boss_rarity"))
    check("ashen spiral: the stairs and their shrine", seen.get("down") and seen.get("shrine"))
    check("ashen spiral: every third floor has a boss", seen.get("floor3") and seen.get("boss"))
    check("ashen spiral: the ward soaks a blow on the side it came from", seen.get("ward_cast")
          and seen.get("ward_soaked"))
    check("ashen spiral: death banks the embers, saved", seen.get("dead") and seen.get("banked")
          and seen.get("saved"))
    heard, gl_ = seen.get("heard", []), r.globals

    def said(who, lines):
        return any(w == who and line in lines for w, line in heard)
    check("ashen spiral voices: the Keeper marks an upgrade", said("The Keeper", gl_["KEEPER"]["upgrade"]))
    check("ashen spiral voices: you call out a level", said("You", gl_["HERO"]["level"]))
    check("ashen spiral voices: the shrine keeper on the stairs", said("Shrine keeper", gl_["KEEPER"]["welcome"])
          and said("Shrine keeper", gl_["KEEPER"]["deeper"]))
    check("ashen spiral voices: the boss taunts you", any(line in gl_["BOSS"]["taunt"] and w.startswith("The ")
                                                          for w, line in heard))
    check("ashen spiral voices: and your last words", said("You", gl_["HERO"]["death"]))
    for name in ("ashen_spiral.png", "ashen_perk.png", "ashen_boss.png", "ashen_dead.png", "ashen_sanctum.png"):
        check(f"ashen spiral: {name} is drawn", busy(shot(name)) > 10)


def test_apexridge_racing():
    """Apexridge Racing: the menu, a generated kart track, the flyover cutscene (skipped with a key), the
    start lights, racing (gas, steering, the camera views, reset, pause) and the results once the race is run."""
    seen = {}

    def start(view, g):
        game = g["game"]
        seen["menu"] = game.state == "menu"
        game.style, game.laps, game.rivals, game.level = "kart", 1, 3, "easy"
        game.start(seed=2)
        while not game.loader.run():
            pass
        game.begin(game.loader.result)
        seen["grid"] = (game.state, len(game.racers), len(game.drivers), game.player.name)
        seen["back"] = game.player.place == len(game.racers) or game.player is game.racers[-1]
        seen["parts"] = game.road.triangles > 1000 and game.land.triangles > 100 and game.scenery is not None
        tl = game.intro.timeline
        low = min(tl.sample(t).position[1] - game.track.ground([tl.sample(t).position[[0, 2]]])[0]
                  for t in np.linspace(0, tl.duration, 30))
        seen["intro"] = ([s.name for s in tl.shots], low > 1.5, tl.subtitles[0]["text"].startswith("Kart"))
        game.intro.update(game.cam, 2.0)                    # into the opening arc, the title showing

    def skip(view, g):
        game = g["game"]
        seen["watching"] = game.state == "intro" and not game.intro.done and game.intro.frame.subtitle is not None
        g["tapped"].add("space")                            # any key skips the flyover

    def lights(view, g):
        game = g["game"]
        seen["skipped"] = game.intro.done and game.state == "countdown" and game.cam.fov == 68
        for _ in range(int(2.9 / 0.05)):
            game.step(0.05)
        seen["lights"] = (game.state, game.lights)

    def go(view, g):
        game = g["game"]
        game.go_at = 0.0
        game.step(0.05)
        seen["go"] = game.state == "race"
        seen["go_radio"] = list(game.radio.asked)
        g["keys"].add("up")
        for _ in range(40):
            game.step(1 / 30)
        seen["moving"] = game.player.speed > 5.0
        x0, y0, x1, y1 = g["drift_btn"].rect()
        harness.touch(view, "down", (x0 + x1) / 2, (y0 + y1) / 2, 9)

    def drifts(view, g):
        seen["drift"] = g["game"].handbrake()
        x0, y0, x1, y1 = g["drift_btn"].rect()
        harness.touch(view, "up", (x0 + x1) / 2, (y0 + y1) / 2, 9)

    def steer(view, g):
        game = g["game"]
        me = game.player
        yaw = me.yaw
        g["keys"].add("right")
        for _ in range(8):
            game.step(1 / 30)
        g["keys"].discard("right")
        seen["steered"] = me.yaw < yaw and game.steer > 0.3
        game.view = 2

    def views(view, g):
        game = g["game"]
        seen["bumper"] = game.cam.position[1] > game.player.pos[1]
        g["tapped"].add("c")
        game.step(1 / 30)
        g["tapped"].discard("c")
        seen["inside"] = g["VIEWS"][game.view]
        g["keys"].update({"right", "up"})
        for _ in range(6):
            game.step(1 / 30)
        g["keys"].difference_update({"right", "up"})

    def out(view, g):
        """Out of the cockpit again, once it has been drawn: the eyes were in the car, the wheel turned."""
        game, cab = g["game"], g["game"].cab
        me = game.player
        eye = game.cam.position - me.pos
        d = game.cam.target - game.cam.position
        ahead = float(d[0] * math.sin(me.yaw) + d[2] * math.cos(me.yaw)) / float(np.linalg.norm(d))
        turned = cab.kit.state(cab.model, steer=1.0)
        seen["seat"] = (float(np.linalg.norm(eye)) < 1.5, ahead > 0.9, game.cam.fov == cab.model.meta["fov"],
                        bool(turned) and turned != cab.kit.state(cab.model, steer=-1.0))
        g["tapped"].add("c")
        game.step(1 / 30)
        g["tapped"].discard("c")
        seen["view"] = (game.view, game.cam.fov, tuple(game.cam.up)) == (0, 68, (0.0, 1.0, 0.0))

    def reset(view, g):
        game = g["game"]
        me = game.player
        x, y, z = game.track.point(me.s, game.track.width / 2 + 2.0)
        me.pos[:] = (x, y, z)
        me.yaw += 2.0
        g["tapped"].add("r")
        game.step(1 / 30)
        seen["reset"] = abs(me.lateral) < 1.0 and abs(math.cos(me.yaw - game.track.yaw(me.s))) > 0.99
        g["tapped"].add("p")
        game.step(1 / 30)
        seen["paused"] = game.state == "paused"
        g["tapped"].add("p")

    def finish(view, g):
        game = g["game"]
        seen["resumed"] = game.state == "race"
        g["keys"].clear()
        game.controls = lambda dt: game.helper.drive()      # let the AI drive you home
        for _ in range(int(240 / (1 / 30))):
            game.step(1 / 30)
            if game.state == "results":
                break
        r = game.race
        seen["results"] = (game.state, len(r.finished), game.player.finished is not None)
        seen["places"] = sorted(c.place for c in r.racers)
        seen["best"] = game.player.best_lap
        seen["flag"] = (game.player.finished and game.race.finished.index(game.player) + 1, list(game.radio.asked))

    r = harness.run("apexridge_racing.py", frames=44, size=(960, 600),
                    save={4: shot("racing_intro.png"), 7: shot("racing_lights.png"), 12: shot("racing_chase.png"),
                          20: shot("racing_bumper.png"), 23: shot("racing_cockpit.png"),
                          42: shot("racing_results.png")},
                    script={3: [start], 5: [skip], 6: [lights], 8: [go], 11: [drifts], 14: [steer], 22: [views],
                            25: [out], 26: [reset], 30: [finish]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("racing ran", r.frames == 44)
    check("racing: the menu first", seen.get("menu"))
    check("racing: DRIFT is the handbrake", seen.get("drift"), seen)
    check("racing: four cars on the grid, you at the back", seen.get("grid") == ("intro", 4, 3, "You")
          and seen.get("back"))
    check("racing: the flyover cutscene stays above the land", seen.get("intro") == (
        ["establishing", "flyover", "grid"], True, True))
    check("racing: the intro plays with its title, then a key skips it", seen.get("watching") and seen.get("skipped"))
    check("racing: the road, the land and the scenery are built", seen.get("parts"))
    check("racing: the lights come on one by one", seen.get("lights") == ("countdown", 3))
    check("racing: lights out and away", seen.get("go") and seen.get("moving"))
    check("racing: steering right turns right", seen.get("steered"))
    check("racing: the bumper camera and C to change it", seen.get("bumper") and seen.get("view"))
    check("racing: the cockpit seats you in the car, and C gives the camera its own lens again",
          seen.get("inside") == "cockpit" and seen.get("seat") == (True, True, True, True), seen.get("seat"))
    check("racing: reset puts you back on the track", seen.get("reset"))
    check("racing: P pauses and resumes", seen.get("paused") and seen.get("resumed"))
    check("racing: everyone finishes, then the results", seen.get("results") == ("results", 4, True)
          and seen.get("places") == [1, 2, 3, 4] and seen.get("best"))
    pit, place = r.globals["PIT_WALL"], (seen.get("flag") or (0, []))[0]
    flag = [x.format(place=place) for x in pit["win" if place == 1 else "finish"]]
    check("racing radio: the pit wall calls lights out", any(w == "Pit wall" and line in pit["go"]
                                                             for w, line in seen.get("go_radio", [])))
    check("racing radio: and your place at the flag", any(w == "Pit wall" and line in flag
                                                          for w, line in seen.get("flag", (0, []))[1]))
    for name in ("racing_intro.png", "racing_lights.png", "racing_chase.png", "racing_bumper.png",
                 "racing_cockpit.png", "racing_results.png"):
        check(f"racing: {name} is drawn", busy(shot(name)) > 10)


def test_emberwing_sortie():
    """Emberwing Sortie: the hangar, dragging the ship, shots and their sounds, a bomb, the boss, the next stage,
    pausing, a save picked up again, the end and the score table, on a wide window and a tall one."""
    from procibattle import shooter
    seen = {}

    def load(game):
        while not game.loader.run():
            pass

    def hangar(view, g):
        game = g["game"]
        seen["title"] = game.state == "title" and not game.slot.exists()
        game.state = "hangar"

    def launch(view, g):
        game = g["game"]
        game.start(shooter.Run(3, "striker", "normal"))
        load(game)

    def ready(view, g):
        game = g["game"]
        seen["play"] = (game.state, game.wide, game.slot.exists())
        while game.run.t < 3.2:
            game.run.step(1 / 30)
        seen["x"], seen["z"] = game.run.player.x, game.run.player.z
        harness.touch(view, "down", 400, 300, 1)

    def drag(view, g):
        harness.touch(view, "move", 440, 260, 1)

    def dragged(view, g):
        game = g["game"]
        p = game.run.player
        seen["dragged"] = (p.x - seen["x"], p.z - seen["z"])        # up is across, right is ahead
        seen["shots"] = len(game.run.shots)
        harness.touch(view, "up", 440, 260, 1)
        game.auto = False
        game.run._orb(p.x + 6, 8.0, 0.0)
        seen["bombs"] = game.run.bombs
        harness.touch(view, "down", 905, 480, 2)

    def bombed(view, g):
        game = g["game"]
        harness.touch(view, "up", 905, 480, 2)
        seen["bomb"] = (game.run.bombs, len(game.run.orbs), game.flash > 0.1)
        game.run.waves, game.run.boss_at, game.run.next_wave = [], 0.0, 0
        game.run.foes.clear()
        while game.run.boss is None or not game.run.boss.ready:
            game.run.player.safe = 1.0
            game.run.step(1 / 30, fire=False)

    def boss(view, g):
        game = g["game"]
        seen["boss"] = (game.msg, [t for _, t in game.radio.asked][-1] in g["CONTROL"]["boss"])
        game.run._hurt(game.run.boss, 1e9)

    def cleared(view, g):
        game = g["game"]
        seen["cleared"] = (game.run.state, len(game.tally), game.msg)
        game.wait = 10.0

    def onward(view, g):
        load(g["game"])

    def second(view, g):
        game = g["game"]
        seen["second"] = (game.state, game.run.theme, game.slot.read()["stage"], game.run.score > 0)
        g["tapped"].add("p")

    def paused(view, g):
        game = g["game"]
        seen["paused"] = game.state
        score = game.run.score
        game.stop()
        game.state = "title"
        game.start(shooter.Run.load(game.slot.read()))
        load(game)
        seen["again"] = (game.run.theme, game.run.score == score)

    def lose(view, g):
        game = g["game"]
        game.run.lives, game.run.player.safe = 1, 0.0
        game.run.shield = 0
        game.run._struck()
        while game.run.state == "play":
            game.run.step(1 / 30)
        game.wait = 10.0

    def ended(view, g):
        game = g["game"]
        seen["end"] = (game.state, game.place, game.slot.exists(), len(game.book.read()["campaign normal"]))

    r = harness.run("emberwing_sortie.py", frames=42, size=(960, 540),
                    save={6: shot("emberwing_hangar.png"), 20: shot("emberwing_bomb.png"),
                          23: shot("emberwing_boss.png"), 40: shot("emberwing_end.png")},
                    script={4: [hangar], 7: [launch], 9: [ready], 10: [drag], 18: [dragged], 19: [bombed],
                            22: [boss], 25: [cleared], 26: [onward], 28: [second], 30: [paused], 33: [lose],
                            36: [ended]})
    check("emberwing ran", r.frames == 42)
    check("emberwing: the title, and no save yet", seen.get("title"), seen)
    check("emberwing: a wide screen flies right, and the run is saved", seen.get("play") == ("play", True, True), seen)
    check("emberwing: a drag up and right moves it across and ahead", min(seen["dragged"]) > 1.6
          and abs(seen["dragged"][0] - seen["dragged"][1]) < 0.01, seen)
    check("emberwing: it fires by itself", seen["shots"] > 5, seen)
    check("emberwing: a bomb clears the air", seen["bomb"] == (seen["bombs"] - 1, 0, True), seen)
    check("emberwing: the boss is announced", seen["boss"] == ("Grey Leviathan", True), seen)
    check("emberwing: the stage is cleared, and the next begins", seen["cleared"] == ("clear", 4, "Stage clear!")
          and seen["second"] == ("play", "forest", 1, True), seen)
    check("emberwing: P pauses, and the save goes on from there", seen["paused"] == "paused"
          and seen["again"] == ("forest", True), seen)
    check("emberwing: the end, the score kept and the save gone", seen["end"] == ("end", 1, False, 1), seen)
    for name in ("hangar", "bomb", "boss", "end"):
        check(f"emberwing: {name} is drawn", busy(shot(f"emberwing_{name}.png")) > 10)

    def tall(view, g):
        game = g["game"]
        game.start(shooter.Run(3, "delta"))
        load(game)

    def up(view, g):
        game = g["game"]
        f = game.metres
        seen["tall"] = game.wide, f
        a, b = (procgen.project(game.cam, g["game"].frame, (0, 0, z)) for z in (-5.0, 5.0))
        seen["ahead"] = b[1] < a[1] and abs(b[0] - a[0]) < 2

    harness.run("emberwing_sortie.py", frames=12, size=(400, 760), save={10: shot("emberwing_tall.png")},
                script={3: [tall], 9: [up]})
    check("emberwing: a tall screen flies up", seen["tall"][0] is False and seen["ahead"], seen)


def test_arcade_games():
    """Mothfall, Hailguard and Ropewalk Rumble: see _arcade."""
    _arcade(("mothfall", 25, 200), ("hailguard", 30, 400), ("ropewalk_rumble", 40, 100))


def test_arcade_games_upstairs():
    """And those in the hub's fun hall: Rindfall, Brolly Brawl, Bookworm Bop, Paper Squadron, and the two fights."""
    _arcade(("rindfall", 30, 100), ("brolly_brawl", 30, 500), ("bookworm_bop", 40, 100), ("paper_squadron", 25, 200),
            ("pier_pressure", 25, 50), ("shardlight", 25, 50))


def _arcade(*games):
    """Each: the title, a go that a bot plays, a pause, the end, three letters for a good score, and the table of the
    best, kept."""
    for name, secs, least in games:
        seen = {}

        def play(view, g, name=name, secs=secs):
            b = g["board"]
            while b.state == "loading":
                yield
            seen["title"] = b.state, len(b.best)
            for _ in range(12):
                yield
            harness.key(view, "Return")
            for _ in range(20):
                yield
                if b.state == "play":
                    break
            seen["started"] = b.state
            for _ in range(int(secs * 60)):              # (faster than it's shown)
                stick, held = b.game.bot()
                b._now = stick, b._ways(stick, held)
                b._step()
                if b.state != "play":
                    break
            seen["score"] = b.game.score
            b._now = (0.0, 0.0), set()
            for _ in range(4):
                yield
            seen["pictures"] = True
            if b.state == "play":
                yield from pressed(view, b, "Return")
                was = b.game.score
                for _ in range(5):
                    yield
                seen["paused"] = b.state, b.game.score == was
                yield from pressed(view, b, "z")
                seen["on"] = b.state
            b.game.score, b.game.over = 987654, True
            for _ in range(20):
                yield
            seen["letters"], seen["ended"] = b.state, b.game.score      # (its last step can still score)
            yield from pressed(view, b, "Up")
            for _ in range(3):
                yield from pressed(view, b, "z")
            seen["kept"] = b.state, b.best[0], b.slot.exists()
            for _ in range(4):
                yield

        def pressed(view, b, sym):
            harness.key(view, sym, "down")
            for _ in range(3):
                yield
            harness.key(view, sym, "up")
            for _ in range(14):
                yield
        saves = {n: shot(f"{name}_{n}.png") for n in (3, 30)}
        harness.run(name + ".py", frames=1200, size=(480, 360), dt=1 / 30, drive=play, save=saves)
        check(f"{name}: its title, with scores to beat", seen["title"] == ("title", 5), seen)
        check(f"{name}: Enter starts it", seen["started"] == "play", seen)
        check(f"{name}: it can be played", seen["score"] >= least, seen)
        if "paused" in seen:
            check(f"{name}: it pauses, and goes on", seen["paused"] == ("paused", True) and seen["on"] == "play", seen)
        check(f"{name}: a good score's letters are asked for", seen["letters"] == "letters", seen)
        check(f"{name}: and kept", seen["kept"][0] == "scores" and seen["kept"][1][0] == seen["ended"] >= 987654 and
              len(seen["kept"][1][1]) == 3 and seen["kept"][2], seen)


def test_bout_rules():
    """andopy_gui.bout, without a window: what each blow does, what stops it, the edge, and the rounds."""
    from unittest import mock
    from andopy_gui import bout

    class Fight(bout.Bout):
        WHO = [bout.Fighter(n) for n in ("One", "Two", "Three")]

    class Deep(Fight):
        DEEP, RING = True, 4.0

    def begin(kind=Fight, apart=0.8):
        g = kind(mock.MagicMock(size=(320, 240), clock=0.0, state="play", stick=(0.0, 0.0), pressed=()))
        g.choose(0)
        g.wits = lambda f, o, level, dt: (g.theirs, ())
        g.theirs = 0.0, 0.0
        g.mode, g.t, g.me.x, g.foe.x = "fight", 1.0, 0.0, apart
        return g

    def does(g, stick=(0.0, 0.0), press=(), secs=0.8):
        for i in range(int(secs * 60)):
            g.board.stick, g.board.pressed = stick, press if i == 0 else ()
            g.step(1 / 60)
        return 100 - g.foe.life

    plain = does(begin(), press=("a",))
    check("a jab counts", 3 <= plain <= 8, plain)
    check("not from far off", does(begin(apart=2.5), press=("a",)) == 0)
    g = begin()
    g.theirs = 1.0, 0.0                                  # (away from you)
    check("a block stops nearly all of it", does(g, press=("a",)) < plain / 2, g.foe.life)
    g = begin(apart=g.WALL)                              # (their back's to the wall)
    g.me.x, g.theirs = g.WALL - 0.7, (1.0, 0.0)
    check("but not a throw", does(g, (0.6, 0.0), ("b",)) > 10, g.foe.life)
    g = begin(apart=0.75)
    does(g, (0.0, 1.0), ("a",), 0.45)
    check("an uppercut lifts them", g.foe.y > 0.1 and g.foe.doing == "air", (g.foe.doing, g.foe.y))
    g = begin(Deep, 1.0)
    does(g, (0.0, 1.0), secs=0.5)
    far = math.hypot(g.foe.x - g.me.x, g.foe.z - g.me.z)
    check("with depth, down steps round them", abs(g.me.z) > 0.4 and 0.7 < far < 1.4, (g.me.x, g.me.z, far))
    g = begin(Deep)
    g.foe.x = 4.2
    does(g, secs=1.0)
    check("off the edge is out, and down", g.me.wins == 1 and g.foe.y < -0.5, (g.me.wins, g.foe.y))
    g = begin()
    g.me.wins, g.foe.life = 1, 1.0
    does(g, press=("a",), secs=6.0)
    check("two rounds, and it's the next one", g.stage == 1 and g.me.wins == 0 and g.foe.who.name == "Three", g.stage)


def test_arcade_touch_and_pad():
    """An arcade board under a thumb, a finger that aims, and a gamepad."""
    seen = {}

    def ready(view, g):
        b = g["board"]
        while b.state == "loading":
            yield
        for _ in range(12):
            yield

    def thumbs(view, g):
        b = g["board"]
        yield from ready(view, g)
        x, y, grow = b._place
        spot = lambda u, v: (x + u * grow, y + v * grow)  # noqa: E731
        harness.touch(view, "down", *spot(160, 60), 1)
        yield
        harness.touch(view, "up", *spot(160, 60), 1)
        for _ in range(12):
            yield
        seen["state"] = b.state
        harness.touch(view, "down", *spot(200, 60), 2)
        for _ in range(4):
            yield
        seen["aim"] = b.game.x, b.game.y
        harness.touch(view, "move", *spot(120, 90), 2)
        for _ in range(4):
            yield
        seen["moved"] = b.game.x, b.game.y
        harness.touch(view, "up", *spot(120, 90), 2)
        yield
    harness.run("hailguard.py", frames=300, size=(960, 540), drive=thumbs)
    check("hailguard: a touch starts it", seen["state"] == "play", seen)
    check("hailguard: a finger aims", math.dist(seen["aim"], (200, 60)) < 6 and math.dist(seen["moved"], (120, 90)) < 6,
          seen)

    def pad(view, g, p):
        b = g["board"]
        yield from ready(view, g)
        yield from p.wake()
        yield from p.tap("a")
        for _ in range(10):
            yield
        seen["pad"] = b.state
        at = b.game.x
        yield from p.hold(25, lx=-1.0)
        seen["went"] = at - b.game.x
        yield from p.tap("start")
        yield
        seen["pad paused"] = b.state
    harness.pad_run("mothfall.py", pad)
    check("mothfall: a gamepad plays it", seen["pad"] == "play" and seen["went"] > 8 and seen["pad paused"] == "paused",
          seen)


def test_gamepad_sortie():
    seen = {}

    def play(view, g, p):
        game = g["game"]
        yield from p.wake()
        yield from p.tap("a")
        seen["hangar"] = game.state
        yield from p.tap("a")
        yield from p.until(lambda: game.state == "play")
        game.auto = False
        yield from p.until(lambda: game.run.t > 3.0)
        x, z = game.run.player.x, game.run.player.z
        yield from p.hold(8, lx=0.5, ly=-0.5)
        seen["moved"] = game.run.player.x - x, game.run.player.z - z
        yield from p.until(lambda: not game.run.shots)
        p.axes(rt=1.0, lt=1.0)
        for _ in range(6):
            yield
        seen["fires"], seen["slow"] = len(game.run.shots), "shift_l" in g["keys"]
        p.axes()
        bombs = game.run.bombs
        yield from p.tap("x")
        seen["bomb"] = bombs - game.run.bombs
        yield from p.tap("start")
        seen["paused"] = game.state
        yield from p.tap("b")
        seen["resumed"] = game.state

    harness.pad_run("emberwing_sortie.py", play)
    check("gamepad: A starts and launches", seen["hangar"] == "hangar", seen)
    check("gamepad: the stick flies, half over at half speed", 0.5 < seen["moved"][0] < 3.5
          and 0.5 < seen["moved"][1] < 3.5, seen)
    check("gamepad: the triggers fire and slow, X bombs", seen["fires"] and seen["slow"] and seen["bomb"] == 1, seen)
    check("gamepad: Start pauses, B resumes", (seen["paused"], seen["resumed"]) == ("paused", "play"), seen)


def test_larkmoor_links():
    """Larkmoor Links: the fly-over, aiming by finger and by key, changing club, the three-press swing, a putt that
    drops, the card, a rival who plans a shot, a save picked up again, the end and the best rounds; then minigolf on a
    tall window, with its map."""
    from procibattle import golf
    seen = {}

    def load(game):
        while not game.loader.run():
            pass

    def setup(view, g):
        game = g["game"]
        seen["title"] = game.state == "title" and not game.slot.exists()
        game.state = "setup"

    def start(view, g):
        game = g["game"]
        game.begin(golf.Round(golf.course(5, "parkland", 3), [golf.Player("You"), golf.Player("Wren", "steady", 1)]))
        load(game)

    def intro(view, g):
        seen["intro"] = g["game"].state
        harness.touch(view, "down", 480, 300, 1)
        harness.touch(view, "up", 480, 300, 1)

    def aim(view, g):
        game = g["game"]
        seen["aim"] = (game.state, game.club, game.slot.exists())
        seen["heading"] = game.aim
        harness.touch(view, "down", 480, 250, 1)
        harness.touch(view, "move", 580, 250, 1)
        harness.touch(view, "up", 580, 250, 1)
        harness.touch(view, "down", 40, 480, 2)                 # a shorter club
        harness.touch(view, "up", 40, 480, 2)

    def aimed(view, g):
        game = g["game"]
        a = seen["heading"]
        way = math.sin(game.aim), math.cos(game.aim)
        seen["right"] = way[0] * -math.cos(a) + way[1] * math.sin(a)        # how far round to the right
        seen["club"] = game.club
        game.aim = game.round.bearing()
        harness.touch(view, "down", 860, 440, 3)

    def power(view, g):
        game = g["game"]
        harness.touch(view, "up", 860, 440, 3)
        seen["meter"] = game.meter
        game.meter_t = 0.9 / 0.85
        harness.touch(view, "down", 860, 440, 4)

    def line(view, g):
        game = g["game"]
        harness.touch(view, "up", 860, 440, 4)
        seen["line"] = (game.meter, round(game.power, 1))
        game.mark = 0.03
        harness.touch(view, "down", 860, 440, 5)

    def swinging(view, g):
        harness.touch(view, "up", 860, 440, 5)
        seen["swing"] = (g["game"].state, abs(g["game"].hit[3]) < 0.2)

    def flying(view, g):
        game = g["game"]
        seen["flying"] = (game.state, game.round.ball.state, game.round.ball.y > 1.0)

    def landed(view, g):
        game = g["game"]
        while game.round.state == "moving":
            game.round.step(1 / 30)
        game.wait, game.msg_t = 5.0, 0.0

    def rival(view, g):
        game = g["game"]
        seen["rival"] = (game.state, game.round.player.name, game.brain is not None)
        while game.shot is None:
            game.think()
        game.turned = -9.0
        game.aim = game.shot["aim"]

    def rival_swings(view, g):
        game = g["game"]
        seen["rival swings"] = game.state
        r = game.round
        r.state, r.turn, r.done[1] = "aim", 0, True
        x, z = r.hole.pin
        r.ball.place(x, z - 0.6)
        game.my_turn(True)

    def putt(view, g):
        game = g["game"]
        seen["putter"] = game.club
        game.aim = game.round.bearing()
        game.swing(1.1 / game.round.reach(), 0.0)

    def holed(view, g):
        game = g["game"]
        while game.state == "swing":
            game.swing_t = 9.0
            game.strike()
        while game.round.state == "moving":
            game.round.step(1 / 30)
        game.wait, game.msg_t = 5.0, 0.0

    def carded(view, g):
        game = g["game"]
        seen["card"] = (game.state, len(game.round.players[0].scores))
        game.next_hole()
        load(game)

    def second(view, g):
        game = g["game"]
        seen["second"] = (game.state, game.round.k)
        g["tapped"].add("p")

    def paused(view, g):
        game = g["game"]
        seen["paused"] = game.state
        game.my_turn()
        game.stop()
        game.begin(golf.Round.load(game.slot.read()))
        load(game)
        seen["again"] = (game.round.k, game.round.players[1].name, len(game.round.players[0].scores))
        for p in game.round.players:
            p.scores = [4, 4, 4]
        game.round.k = 2
        game.next_hole()

    def ended(view, g):
        game = g["game"]
        seen["end"] = (game.state, game.place, game.slot.exists(), len(game.book.read()["Parkland, 3 holes"]))

    r = harness.run("larkmoor_links.py", frames=90, size=(960, 540),
                    save={6: shot("larkmoor_setup.png"), 12: shot("larkmoor_intro.png"),
                          23: shot("larkmoor_tee.png"), 60: shot("larkmoor_flight.png"),
                          70: shot("larkmoor_green.png"), 76: shot("larkmoor_card.png"),
                          88: shot("larkmoor_end.png")},
                    script={3: [setup], 8: [start], 20: [intro], 22: [aim], 24: [aimed], 26: [power], 28: [line],
                            30: [swinging], 61: [flying], 62: [landed], 64: [rival], 66: [rival_swings], 71: [putt],
                            73: [holed], 76: [carded], 79: [second], 81: [paused], 86: [ended]})
    check("larkmoor ran", r.frames == 90)
    check("larkmoor: the title, and no save yet", seen.get("title"), seen)
    check("larkmoor: over the hole, then a tap to the tee, and it's saved", seen["intro"] == "intro"
          and seen["aim"] == ("aim", "driver", True), seen)
    check("larkmoor: a drag to the right aims right, and a tap changes club", seen["right"] > 0.05
          and seen["club"] == "wood3", seen)
    check("larkmoor: three presses swing", seen["meter"] == "power" and seen["line"] == ("line", 0.9)
          and seen["swing"] == ("swing", True), seen)
    check("larkmoor: the swing sends it off", seen["flying"] == ("moving", "air", True), seen)
    check("larkmoor: a rival plans and plays", seen["rival"] == ("aim", "Wren", True)
          and seen["rival swings"] in ("swing", "moving"), seen)
    check("larkmoor: a putt drops, and the card comes out", seen["putter"] == "putter"
          and seen["card"] == ("card", 1), seen)
    check("larkmoor: the second hole, a pause, and the save", seen["second"] == ("intro", 1)
          and seen["paused"] == "paused" and seen["again"] == (1, "Wren", 1), seen)
    check("larkmoor: the end, the round in the book and the save gone", seen["end"] == ("end", "You", False, 1), seen)
    for name in ("setup", "intro", "tee", "flight", "green", "card", "end"):
        check(f"larkmoor: {name} is drawn", busy(shot(f"larkmoor_{name}.png")) > 10)

    def mini(view, g):
        game = g["game"]
        c = golf.mini_course(2, 18)
        k = c.theme.index("windmill")
        game.begin(golf.Round(c, [golf.Player("You")], k))
        load(game)

    def look_down(view, g):
        game = g["game"]
        seen["mini"] = (game.state, game.club)
        harness.key(view, "m")

    def from_above(view, g):
        game = g["game"]
        seen["map"] = game.map and game.eye[1] > 3
        harness.key(view, "m")
        game.swing(0.5, 0.0)

    def rolling(view, g):
        game = g["game"]
        seen["rolls"] = (game.state, game.round.ball.z > 0.5)

    harness.run("larkmoor_links.py", frames=46, size=(400, 760),
                save={10: shot("larkmoor_mini.png"), 30: shot("larkmoor_map.png")},
                script={3: [mini], 9: [look_down], 32: [from_above], 44: [rolling]})
    check("larkmoor: minigolf, from above and rolling", seen["mini"] == ("aim", "putter") and seen["map"]
          and seen["rolls"] == ("moving", True), seen)
    for name in ("mini", "map"):
        check(f"larkmoor: {name} is drawn", busy(shot(f"larkmoor_{name}.png")) > 10)


def _angling(game, kind="pond", stand=0, hour=9.0, lure="worm", rod="willow", rich=False):
    """Begins at a water: a generator that waits for it to load."""
    from procibattle import fishing
    c = fishing.Career(4)
    c.hour, c.lure, c.rod = hour, lure, rod
    c.lures[lure] = 9
    if rod not in c.rods:
        c.rods.append(rod)
    if rich:
        c.waters, c.coins = list(fishing.WATERS), 500
    game.begin(c, kind, stand)
    while game.state == "loading":
        yield
    game.trip.fish, game.trip.legend = [], None


def _tempt(game, species, weight):
    """One fish, right by what's on the hook, that has already made up its mind."""
    from procibattle import fishing
    o = game.trip
    f = fishing.Fish(species, weight, o.x + 0.2, o.z, random.Random(3))
    f.y, f.home, f.goal = o.y, (o.x, o.z), (o.x, o.z)
    o.fish.append(f)
    f.state, f.patience, o.on = "look", 60.0, f
    return f


def _to_the_right(game, yaw):
    """How far a farm machine or a boat that headed yaw has turned to the right of the picture as it was, 0 to 1."""
    now = game.sea.heading if hasattr(game, "sea") else game.me.yaw
    ahead, to = (math.sin(yaw), math.cos(yaw)), (math.sin(now), math.cos(now))
    right = np.cross((ahead[0], 0.0, ahead[1]), (0.0, 1.0, 0.0))
    return float(right[0] * to[0] + right[2] * to[1])


def _middle(game, t):
    """The point of the screen a thing of the battle stands at."""
    return game.screen(*game.scene.ground.flat(t.x, t.y))


def _card(game, icon):
    """The middle of a button of the command card, by its picture."""
    s, f = game.ctl.pad.scale, game.frame
    slots = game.card()
    i = next(k for k, v in enumerate(slots) if v and v["icon"] == icon)
    b, gap = max(34 * s, min(f.height * 0.115, 60 * s, f.width * 0.088)), max(2.0, 3 * s)
    x, y = f.width - (5 * b + 6 * gap) - gap, f.height - (3 * b + 4 * gap) - gap        # (rows left out are at its top)
    return x + gap + i % 5 * (b + gap) + b / 2, y + gap + i // 5 * (b + gap) + b / 2


def _ready(game):
    """Until the battle that's behind the title, or the one to be played, is loaded."""
    while game.state == "loading" or not game.state and not game.show.done:
        yield


def test_skarnfall():
    seen = {}

    def play(view, g):
        game = g["game"]

        def tap(x, y):
            for a in ("down", "up"):
                harness.touch(view, a, x, y)
                yield
                yield
            yield
        yield from _ready(game)
        yield "title.png"
        for page in ("campaign", "skirmish"):
            game.page = page
            yield
            yield f"{page}.png"
        game.mission("boots")
        yield from _ready(game)
        w, me = game.w, game.me
        for _ in range(3):
            yield
        riggers = [u for u in w.units(me)]
        yield from tap(*_middle(game, riggers[0]))
        yield
        yield
        seen["tap"] = [w.things[i].kind for i in game.chosen]
        yield from tap(*_card(game, "build"))
        yield
        yield
        seen["page"] = game.building
        w.sides[me].ore = 1000
        yield
        yield from tap(*_card(game, "barracks"))
        yield
        yield
        seen["armed"] = game.arm
        home = w.of(me, "command")[0]
        spot = next((home.x + x, home.y + y) for y in (6, 5, 7) for x in (0, 3, -3, 5) if not w.cant_build(
            me, "barracks", home.x + x, home.y + y))
        at = game.screen(*game.scene.ground.flat(*spot))
        yield from tap(*at)
        yield
        yield
        seen["ghost"] = game.put is not None and game.arm is not None
        yield "ghost.png"
        yield from tap(*at)
        for _ in range(400):
            yield
            if w.of(me, "barracks"):
                break
        seen["laid"] = len(w.of(me, "barracks")), game.arm
        cam = list(game.cam)                                            # drag to look about
        harness.touch(view, "down", 500, 300)
        yield
        for k in range(8):
            harness.touch(view, "move", 500 - 20 * k, 300 - 10 * k)
            yield
        harness.touch(view, "up", 360, 230)
        yield
        seen["drag"] = game.cam[0] - cam[0], game.cam[1] - cam[1]
        zoom = game.zoom
        harness.touch(view, "down", 400, 300, 0)
        harness.touch(view, "down", 500, 300, 1)
        yield
        for k in range(1, 9):
            harness.touch(view, "move", 500 + 12 * k, 300, 1)
            yield
        harness.touch(view, "up", 400, 300, 0)
        harness.touch(view, "up", 596, 300, 1)
        yield
        seen["pinch"] = game.zoom / zoom
        game.cam[:] = game.scene.ground.flat(home.x, home.y)
        game.zoom = 27.0
        yield
        game.boxing = True                                              # the box button, and a drag round them all
        us = [_middle(game, u) for u in w.units(me)]
        x0, y0 = min(x for x, _ in us) - 20, min(y for _, y in us) - 30
        x1, y1 = max(x for x, _ in us) + 20, max(y for _, y in us) + 20
        harness.touch(view, "down", max(2, x0), max(2, y0))
        yield
        harness.touch(view, "move", x1, y1)
        yield
        harness.touch(view, "up", x1, y1)
        yield
        seen["box"] = len(game.chosen), len(w.units(me))
        ore = next(k for k in w.nodes.values() if k.kind == "ore" and w.known(me, *k.centre))
        yield from tap(*game.screen(*game.scene.ground.flat(*ore.centre)))
        for _ in range(8):
            yield
        seen["gather"] = sum(bool(u.orders) and u.orders[0][0] == "gather" for u in game.things())
        game.pause.open()
        t = w.t
        for _ in range(10):
            yield
        yield "pause.png"
        seen["paused"] = w.t - t
        game.pause.close()
        yield
        game.quit("left")                                               # kept, and gone on with
        seen["left"] = game.state, game.kept["battle"]["title"], game.page
        yield from _ready(game)
        d = game.slot.read()["battle"]
        again = g["warfront"].restore(d["world"])
        seen["kept"] = again.mark() == w.mark()
        game.playing = d["playing"]
        game.fight(again, d["title"], d["me"], True)
        yield from _ready(game)
        for _ in range(5):
            yield
        w = game.w
        for t in w.of(1):                                               # and won
            w._gone(t, None)
        for _ in range(900):
            yield
            if w.over and game.after > 3:
                break
        yield "won.png"
        seen["won"] = game.won, sorted(game.kept["done"]), g["BADGES"].has("first"), game.kept["battle"]
        game.quit("next")
        seen["next"] = game.page, game.pick
        yield from _ready(game)
        yield

    r = _pictures("skarnfall.py", play, "skarnfall", frames=9000)
    check("skarnfall: a tap chooses a rigger", seen["tap"] == ["rigger"], seen)
    check("skarnfall: BUILD opens its page, and a barracks is armed", seen["page"]
          and seen["armed"] == ("build", "barracks"), seen)
    check("skarnfall: one tap shows it, another builds it", seen["ghost"] and seen["laid"] == (1, None), seen)
    check("skarnfall: a drag moves the field with the finger", seen["drag"][0] > 1 and seen["drag"][1] > 0.4, seen)
    check("skarnfall: a pinch zooms in", 0.4 < seen["pinch"] < 0.8, seen)
    check("skarnfall: a box chooses everybody in it", seen["box"][0] == seen["box"][1] > 6, seen)
    check("skarnfall: a tap on ore sends them to it", seen["gather"] > 5, seen)
    check("skarnfall: a pause is one", seen["paused"] == 0, seen)
    check("skarnfall: a battle left is kept as it was", seen["left"] == ("", "First Boots", "campaign")
          and seen["kept"], seen)
    check("skarnfall: won, and marked so", seen["won"] == (True, ["boots"], True, None), seen)
    check("skarnfall: the next mission is chosen", seen["next"] == ("campaign", "convoy"), seen)
    for k in ("title", "campaign", "skirmish", "ghost", "pause", "won"):
        check(f"skarnfall: {k} is drawn", busy(shot(f"skarnfall_{k}.png")) > 15)
    check("skarnfall ran", r.frames > 300)


def test_mouse_skarnfall():
    seen = {}

    def play(view, g):
        game, ctl = g["game"], g["ctl"]
        yield
        ctl.set_mode("mouse", save_it=False)
        yield from _ready(game)
        game.playing = {"plan": game.plan()}
        w = g["warfront"].World(g["warfield"].generate(5, 2, 56, "rust"),
                                [dict(people="skarn"), dict(people="compact")], 1)
        game.fight(w, "Test")
        yield from _ready(game)
        me = game.me
        x, y = w.of(me, "heart")[0].x, w.of(me, "heart")[0].y
        for k in range(6):
            w.add(me, "nipper", x + 3 + k * 0.8, y + 5)
        w.add(me, "pod", x + 6, y - 2)
        for _ in range(4):
            yield

        def click(xy, b=1, to=None):
            harness.mouse(view, "motion", *xy)
            yield
            harness.mouse(view, "press", *xy, b=b)
            yield
            if to:
                for k in (0.5, 1.0):
                    harness.mouse(view, "motion", xy[0] + (to[0] - xy[0]) * k, xy[1] + (to[1] - xy[1]) * k)
                    yield
            harness.mouse(view, "release", *(to or xy), b=b)
            yield
            yield

        def press(k):
            harness.key(view, k)
            yield
            yield
        us = [_middle(game, u) for u in w.units(me) if u.kind == "nipper"]
        yield from click((min(x for x, _ in us) - 15, min(y for _, y in us) - 25), 1,
                         (max(x for x, _ in us) + 15, max(y for _, y in us) + 15))
        seen["box"] = sorted({w.things[i].kind for i in game.chosen}), len(game.chosen)
        harness.key(view, "Control_L", "down")
        yield from press("2")
        harness.key(view, "Control_L", "up")
        yield
        yield from click(_middle(game, w.of(me, "heart")[0]))
        seen["heart"] = [w.things[i].kind for i in game.chosen]
        larvae = len(w.of(me, "heart")[0].queue)
        yield from press("q")
        seen["q"] = len(w.of(me, "heart")[0].queue) - larvae
        yield from press("2")
        seen["group"] = len(game.chosen)
        there = game.scene.ground.flat(x + 6, y + 8)
        at = game.screen(*there)
        yield from click(at, 3)
        u = w.things[game.chosen[0]]
        seen["move"] = u.orders[0][0], math.dist(u.orders[0][1:3], (x + 6, y + 8)) < 3
        yield from press("a")
        seen["armed"] = game.arm
        yield from click(at)
        seen["attack"] = u.orders[0][0], game.arm
        yield from press("w")
        seen["stop"] = u.orders
        cam = game.cam[0]
        harness.key(view, "Right", "down")
        for _ in range(10):
            yield
        harness.key(view, "Right", "up")
        yield
        seen["right"] = game.cam[0] - cam
        zoom = game.zoom
        harness.mouse(view, "wheel", *at, d=1)
        yield
        yield
        seen["wheel"] = game.zoom / zoom
        yield from press("h")
        seen["home"] = [w.things[i].kind for i in game.chosen]
        yield from press("F1")
        yield from press("F2")
        seen["army"] = len(game.chosen)
        yield from press("Escape")
        seen["escape"] = game.chosen, game.pause.on
        yield from press("Escape")
        seen["pause"] = game.pause.on
        yield from press("Escape")
        seen["resume"] = game.pause.on

    harness.run("skarnfall.py", frames=5000, drive=play)
    check("mouse, skarnfall: a drag chooses the nippers in it", seen["box"] == (["nipper"], 6), seen)
    check("mouse, skarnfall: a click chooses the heart, and Q makes a tender", seen["heart"] == ["heart"]
          and seen["q"] == 1, seen)
    check("mouse, skarnfall: Control sets a group, and its number chooses it", seen["group"] == 6, seen)
    check("mouse, skarnfall: a right click sends them", seen["move"] == ("move", True), seen)
    check("mouse, skarnfall: A and a click attacks, W stops", seen["armed"] == ("attack",) and seen["attack"] == (
        "attack", None) and not seen["stop"], seen)
    check("mouse, skarnfall: right looks right, and the wheel zooms in", seen["right"] > 1
          and seen["wheel"] < 0.95, seen)
    check("mouse, skarnfall: H is home and F2 the army", seen["home"] == ["heart"] and seen["army"] == 6, seen)
    check("mouse, skarnfall: Escape lets go, then pauses, then goes on", seen["escape"] == ([], False) and seen["pause"]
          and not seen["resume"], seen)


def test_gamepad_skarnfall():
    seen = {}

    def play(view, g, p):
        game = g["game"]
        yield from p.wake()
        yield from _ready(game)
        game.mission("convoy")
        yield from _ready(game)
        w = game.w
        yield
        yield
        yield from p.tap("y")
        seen["y"] = len(game.chosen), len(game.army())
        x = game.ctl.pointer[0]
        yield from p.hold(12, lx=1.0)
        seen["pointer"] = game.ctl.pointer[0] - x
        yield from p.tap("x")
        seen["x"] = [w.things[i].orders[:1] for i in game.chosen]
        cam = game.cam[1]
        yield from p.hold(12, ry=1.0)
        seen["right stick"] = game.cam[1] - cam
        yield from p.tap("b")
        seen["b"] = len(game.chosen)
        yield from p.tap("start")
        seen["start"] = game.pause.on

    harness.pad_run("skarnfall.py", play, frames=4000, size=(960, 540))
    check("gamepad, skarnfall: Y chooses the army", seen["y"][0] == seen["y"][1] > 10, seen)
    check("gamepad, skarnfall: the left stick is the pointer and X sends them", seen["pointer"] > 20 and seen["x"]
          and seen["x"][0][0][0] in ("move", "kill"), seen)
    check("gamepad, skarnfall: the right stick moves the field", seen["right stick"] > 0.5, seen)
    check("gamepad, skarnfall: B lets go and Start pauses", seen["b"] == 0 and seen["start"], seen)


def war_guest(k, address):
    """The other end of test_skarnfall_room: takes the Skarn, gives orders, has its battle spoilt and mended, leaves."""
    net, seen = _online(int(k)), {}
    net._settings["name"] = "Ada"

    def play(view, g):
        game = g["game"]
        yield from _ready(game)
        game.page = "lobby"
        game.party.lobby.open(net.join("skarnfall/1", "Ada", address))
        yield from _until(lambda: game.party.room.state == "open")
        yield
        game.party.wish("skarn")
        yield from _until(lambda: game.state == "play", 60)
        w = game.w
        seen["people"], seen["me"] = w.sides[game.me].people, game.me
        us = w.units(game.me)
        game.choose([u.id for u in us[:3]])
        game.order(["move", w.n / 2, w.n / 2])
        yield from _until(lambda: us[0].orders and us[0].orders[0][0] == "move")
        seen["ordered"] = us[0].orders[0][:1]
        yield from _until(lambda: w.t > 120, 60)
        w.sides[0].ore += 7                                         # (as if it had gone wrong here)
        w.rng.random()
        yield from _until(lambda: game.w is not w, 60)
        seen["mended"] = game.w is not w
        w = game.w
        yield from _until(lambda: w.t >= 420, 60)
        yield "theirs.png"
        seen["marks"] = sorted(game.told.items())
        game.quit("left")
        yield
        seen["home"] = game.state, game.party.room is None

    def told(game_class):
        """Notes what each hundredth step came to."""
        one = game_class.one

        def noted(self):
            one(self)
            if self.w.t % 100 == 0:
                self.told[self.w.t] = self.w.mark()
        game_class.one, game_class.told = noted, {}
    from andopy_gui.maker import war_match
    told(war_match.Match)
    _pictures("skarnfall.py", play, "war_guest", 90000, size=(640, 360))
    print(json.dumps(seen))


def test_skarnfall_room():
    """Skarnfall between two programs: the same battle at both ends, one that went wrong is put right, and the computer
    goes on for a friend who leaves."""
    import subprocess
    net, seen = _online(9), {}
    other = []

    def play(view, g):
        game = g["game"]
        yield from _ready(game)
        game.page = "lobby"
        yield
        game.party.lobby.open(net.host("skarnfall/1", "Wren", seats=4))
        yield from _until(lambda: game.party.room.state == "open")
        env = dict(os.environ, ANDOPY_SAVES=os.path.join(SHOTS, "saves9"))
        other.append(subprocess.Popen(
            [sys.executable, os.path.abspath(__file__), "war_guest", "9", _here(game.party.room)], env=env,
            stdout=subprocess.PIPE, stderr=open(os.path.join(SHOTS, "war_guest9.log"), "w"), text=True))
        yield from _until(lambda: game.party.choice.get("p1") == "skarn", 60)
        yield
        yield "lobby.png"
        undo = _press(g["imgui"], "Start")
        yield
        undo()
        yield from _until(lambda: game.state == "play", 60)
        w, marks, one = game.w, {}, game.one

        def noted():                    # (as it's taken: a frame that catches up takes several steps)
            one()
            if not game.w.sides[1].ai and game.w.t % 100 == 0:
                marks[game.w.t] = game.w.mark()
        game.one = noted
        seen["sides"] = [(s.people, s.team, s.ai) for s in w.sides]
        while not w.sides[1].ai and w.t < 1500:
            time.sleep(0.004)
            yield
        seen["marks"], seen["left"] = marks, (w.sides[1].ai, len(w.minds))
        yield "alone.png"
        t = w.t
        yield from _until(lambda: w.t > t + 20)
        seen["goes on"] = w.t - t
        game.party.to_lobby()
        yield from _ready(game)
        seen["page"] = game.page

    _pictures("skarnfall.py", play, "war_room", 90000, size=(960, 540))
    try:
        out, _ = other[0].communicate(timeout=60)
    finally:
        other[0].kill()
    theirs = json.loads(out.strip().splitlines()[-1]) if out.strip() else {"error": "see its log"}
    both = seen, theirs
    check("war room: everybody has the people they chose", [s[0] for s in seen["sides"][:2]] == ["compact", "skarn"]
          and theirs.get("people") == "skarn" and theirs["me"] == 1, both)
    check("war room: friends are on one side, and the computer on the other", [s[1] for s in seen["sides"]] == [0, 0, 1]
          and seen["sides"][2][2] == "normal", both)
    check("war room: an order goes round and comes back", theirs.get("ordered") == ["move"], both)
    same = [t for t, m in theirs.get("marks", ()) if t in seen["marks"] and m == seen["marks"][t]]
    check("war room: the same battle at both ends, before it's spoilt and after it's mended", theirs.get("mended")
          and 100 in same and 400 in same, both)
    check("war room: the computer goes on for a friend who leaves", seen["left"] == ("normal", 2)
          and seen["goes on"] > 20, both)
    check("war room: and back", theirs.get("home") == ["", True] and seen["page"] == "lobby", both)
    for name in ("war_room_lobby.png", "war_room_alone.png", "war_guest_theirs.png"):
        check(f"war room: {name} is drawn", busy(shot(name)) > 10)


def test_bramblecombe_farm():
    seen = {}

    def play(view, g):
        game, F = g["game"], g["F"]
        at = lambda b: ((b.rect()[0] + b.rect()[2]) / 2, (b.rect()[1] + b.rect()[3]) / 2)  # noqa: E731
        put = lambda a, xy, n=0: harness.touch(view, a, *xy, n)  # noqa: E731

        def tap(b):
            put("down", at(game.btn[b]))
            yield
            put("up", at(game.btn[b]))
            yield
            yield
        yield
        game.begin(F.Farm(3))
        while game.state == "loading":
            yield
        farm, u = game.farm, game.me
        for _ in range(8):
            yield
        yield "yard.png"
        x0, x1, y0, y1 = game.stick.rect()[0], game.stick.rect()[2], game.stick.rect()[1], game.stick.rect()[3]
        mid, yaw = ((x0 + x1) / 2, (y0 + y1) / 2), u.yaw
        put("down", at(game.btn["go"]))
        put("down", mid, 1)
        yield
        put("move", (x1 - 10, mid[1]), 1)
        for _ in range(40):
            yield
        put("up", (x1 - 10, mid[1]), 1)
        seen["right"] = (_to_the_right(game, yaw), u.v)
        put("up", at(game.btn["go"]))
        for _ in range(80):
            yield
        x, z = u.x, u.z
        a = u.yaw
        put("down", at(game.btn["back"]))
        for _ in range(40):
            yield
        put("up", at(game.btn["back"]))
        seen["back"] = (u.x - x) * math.sin(a) + (u.z - z) * math.cos(a)
        f = farm.fields[0]                                      # plough a strip by hand
        farm.bring(u, f)
        u.x, u.z, u.yaw, u.v = *f.world(0.0, -f.l / 2 + 4), f.turn, 0.0
        farm._follow(u)
        yield from tap("work")
        put("down", at(game.btn["go"]))
        for _ in range(110):
            yield
        put("up", at(game.btn["go"]))
        seen["furrow"] = int((f.soil == F.PLOUGHED).sum())
        yield "furrow.png"
        yield from tap("work")
        yield from tap("hand")                              # and leave the rest to a hand
        seen["hand"] = u.hand is not None
        put("down", at(game.btn["fast"]))
        for _ in range(100):
            yield
        put("up", at(game.btn["fast"]))
        seen["hand did"] = int((f.soil == F.PLOUGHED).sum()) - seen["furrow"]
        yield from tap("hand")
        seen["took over"] = u.hand is None
        yield from tap("hitch")
        seen["dropped"] = u.towing
        yield from tap("hitch")
        seen["hitched"] = u.towing and farm.units[u.towing].name
        farm.fetch(farm.find("drill"))
        yield
        yield from tap("seed")
        seen["seed"] = farm.find("drill").seed
        for n in range(4):
            yield from tap("view")
            yield f"view{n}.png"
        yield from tap("menu")
        seen["menu"] = game.state
        farm.coins = 30000
        for tab in ("Fields", "Machines", "Shop", "Market", "Options"):
            game.tab = tab
            for _ in range(3):
                yield
            yield tab.lower() + ".png"
        game.state = "play"
        c = farm.buy("combine")                                 # a harvest: cut, emptied into the trailer, and tipped
        f.soil[:], f.crop[:], f.grown[:], farm.hour = F.SOWN, F.IDS.index("wheat"), 1.0, 9.0
        f.version += 1
        farm.fetch(farm.find("trailer"))
        t = farm.units[u.towing]
        farm.bring(u, f)
        farm.bring(c, f)
        c.load, c.crop = 6.0, "wheat"
        farm.hire(c, f)
        farm.hire(u, f)
        yield from tap("next")
        seen["next"] = game.me is c
        for n in range(4000):                                   # (most of it without drawing)
            farm.step(0.05)
            if n % 100 == 0:
                yield
            if t.load > 3:
                break
        for _ in range(12):
            yield
        yield "harvest.png"
        seen["poured"] = (t.crop, t.load > 3, c.load < 6)
        farm.dismiss(c)
        farm.dismiss(u)
        farm.at = u.id
        farm.bring(u, "merchant")
        farm.pop_events()
        game.eye, coins = None, farm.coins
        yield
        yield from tap("work")
        for _ in range(400):
            if not u.on:
                break
            yield "tip.png" if t.load < 2 and "tip" not in seen else None
            seen["tip"] = seen.get("tip") or t.load < 2
        yield
        seen["sold"] = (farm.coins > coins + 200, game.kinds)
        farm.at, day = u.id, farm.day
        game.sleep()
        while game.state == "night":
            yield
        seen["slept"] = (farm.day - day, farm.hour)
        for day, name in ((7, "autumn"), (10, "winter")):       # the look of the year
            farm.day, farm.hour, game.snow = day, 10.0, float(name == "winter")
            farm.bring(u, farm.fields[1])
            game.eye = None
            for _ in range(4):
                yield
            yield name + ".png"
        farm.hour = 21.5
        game.heavens.cut("night")
        for _ in range(3):
            yield
        yield "night.png"
        game.save()
        seen["saved"] = game.slot.head()["label"]

    r = _pictures("bramblecombe_farm.py", play, "bramblecombe", frames=6000)
    turn, v = seen["right"]
    check("bramblecombe: GO drives and the stick to the right turns right", turn > 0.2 and v > 0.5, seen)
    check("bramblecombe: BACK backs", seen["back"] < -0.5, seen)
    check("bramblecombe: WORK ploughs a furrow", seen["furrow"] > 10, seen)
    check("bramblecombe: a hand does the rest, and hands back", seen["hand"] and seen["hand did"] > 60 and seen[
        "took over"], seen)
    check("bramblecombe: HITCH lets go and takes hold", not seen["dropped"] and seen["hitched"] == "plough", seen)
    check("bramblecombe: SEED changes the seed, FARM opens the farm", seen["seed"] == "rape" and seen["menu"] == "menu",
          seen)
    check("bramblecombe: a harvest is cut, carted and sold", seen["next"] and seen["poured"] == ("wheat", True, True)
          and seen["sold"] == (True, {"wheat"}), seen)
    check("bramblecombe: a night goes by", seen["slept"] == (1, 6.0), seen)
    check("bramblecombe: the save says when", seen["saved"].startswith("winter 2, year 1, "), seen)
    check("bramblecombe ran", r.frames > 400)

    def again(view, g):
        game = g["game"]
        yield
        d = game.slot.read()
        game.begin(g["F"].Farm.from_dict(d["farm"]), d["kinds"])
        while game.state == "loading":
            yield
        yield
        seen["again"] = (game.farm.day, game.farm.find("combine") is not None, sorted(game.kinds))

    harness.run("bramblecombe_farm.py", frames=300, size=(480, 270), drive=again, keep_saves=True)
    check("bramblecombe: goes on from the save", seen["again"] == (10, True, ["wheat"]), seen)


def test_brinehollow_salvage():
    seen = {}

    def play(view, g):
        game, F = g["game"], g["F"]
        at = lambda b: ((b.rect()[0] + b.rect()[2]) / 2, (b.rect()[1] + b.rect()[3]) / 2)  # noqa: E731
        put = lambda a, xy, n=0: harness.touch(view, a, *xy, n)  # noqa: E731

        def press(b, frames=1):
            put("down", at(game.btn[b]))
            for _ in range(frames):
                yield
            put("up", at(game.btn[b]))
            yield
            yield

        def to(x, y, z, heading=math.pi / 2):
            sea.x, sea.y, sea.z, sea.heading, sea.v, sea.vy, game.eye = x, y, z, heading, 0.0, 0.0, None
            sea.hull = sea.charge = sea.air = 1.0
            game.bottom.tend(x, z, most=20)
        yield
        game.begin(F.Sea(7))
        while game.state == "loading":
            yield
        sea, hall = game.sea, game.inside
        for _ in range(4):
            yield
        yield "dock.png"
        x0, y0, x1, y1 = game.stick.rect()
        mid = ((x0 + x1) / 2, (y0 + y1) / 2)
        who = hall.folk[0]                                      # walk up to somebody and have a word
        n = hall.grid.nearest(who.x - 3, who.y, who.z, 2)
        game.me = list(hall.grid.centre(n))
        game.yaw = math.atan2(who.x - game.me[0], who.z - game.me[2])
        put("down", mid)
        yield
        put("move", (mid[0], y0 + 10))
        for _ in range(60):
            if math.hypot(who.x - game.me[0], who.z - game.me[2]) < 1.4:
                break
            yield
        put("up", (mid[0], y0 + 10))
        yield
        seen["walked"] = round(math.hypot(who.x - game.me[0], who.z - game.me[2]), 1)
        yield from press("dock")
        seen["trade"] = (game.state, who.talks > 0)
        yield "hold.png"
        for tab in ("Work", "Yard", "Chart", "Guide", "Logs", "Options"):
            game.tab = tab
            for _ in range(3):
                yield
            yield tab.lower() + ".png"
        game.state = "play"
        for room in ("concourse", "observation"):
            game.me = list(hall.stand(room, 3)[:3])
            game.eye = None
            for _ in range(3):
                yield
            yield room + ".png"
        game.me = list(hall.grid.centre(hall.grid.nearest(hall.hatch[0], hall.hatch[1], hall.hatch[2], 3)))
        yield from press("dock")                            # aboard
        seen["off"] = (sea.at, game.inside)
        yield "off.png"
        m = sea.moor("reach")
        to(m[0] - 40, m[1] + 12, m[2], -math.pi / 2)
        yaw = sea.heading
        put("down", mid)
        yield
        put("move", (x1 - 10, y0 + 10))
        for _ in range(40):
            yield
        put("up", (x1 - 10, y0 + 10))
        seen["right"] = (_to_the_right(game, yaw), sea.v, game.lean)
        y = sea.y
        yield from press("up", 30)
        seen["up"], y = sea.y - y, sea.y
        yield from press("down", 60)
        seen["down"] = sea.y - y
        yield from press("ping")
        seen["ping"] = len(sea.contacts)
        yield
        yield "ping.png"
        lamps = sea.lamps
        yield from press("lamps")
        seen["lamps"] = sea.lamps != lamps
        goose = next(s for s in sea.sites if s.wreck.finds and s.name.endswith("Goose"))
        to(goose.x - 40, goose.y + 12, goose.z)
        game.advice = "The Goose", (goose.x, goose.y + 3, goose.z)
        game.mark = None
        far = math.hypot(goose.x - sea.x, goose.z - sea.z)
        yield from press("auto")
        seen["auto"] = game.auto is not None
        for _ in range(100):
            yield
        seen["went"] = far - math.hypot(goose.x - sea.x, goose.z - sea.z)
        put("down", mid)
        yield
        put("move", (mid[0], y0 + 10))
        yield
        yield
        seen["took over"] = game.auto is None
        put("up", (mid[0], y0 + 10))
        yield "goose.png"
        arm = next(q for q in goose.finds if q.thing.how == "arm" and not q.log)
        log = next(q for q in goose.finds if q.log)
        for q in (arm, log):
            to(q.x - sea.kind.radius - 0.8, q.y + 1.2, q.z)
            put("down", at(game.btn["arms"]))
            for n in range(260):
                yield "arms.png" if n == 20 and q is arm else None
                if q.got:
                    break
            put("up", at(game.btn["arms"]))
            for _ in range(3):
                yield
        seen["took"] = (arm.got, log.got, len(sea.hold), game.state, len(sea.logs))
        yield "canister.png"
        put("down", (480, 330))
        game.state, game.page = "play", None                    # (its button is wherever the text ends)
        put("up", (480, 330))
        shoal = next(s for s in sea.shoals if s.kind == "turtle")
        x, y, z, _ = sea.animals(shoal)[0]
        to(x - 8, y - 1, z)
        yield
        yield from press("photo")
        for _ in range(3):
            yield
        seen["photo"] = dict(sea.photos)
        yield "turtle.png"
        for n in range(2):
            yield from press("view")
            for _ in range(3):
                yield
            yield f"view{n}.png"
        yield from press("view")
        sea.gear["hull"] = 3
        deep = min(sea.sites, key=lambda s: s.y)
        to(deep.x - 24, deep.y + 8, deep.z)
        sea.lamps = True
        for _ in range(12):
            yield
        yield "deep.png"
        m = sea.moor("green")
        to(m[0] - 2, m[1] + 0.6, m[2], F.OUT)
        for _ in range(3):
            yield
        yield "green.png"
        coins = sea.coins
        yield from press("dock")
        seen["green"] = (sea.at, game.inside.name, sea.hull)
        for _ in range(4):
            yield
        yield "colony.png"
        game.sold(sea.sell())
        seen["sold"] = sea.coins - coins
        game.cast_off()
        sea.gear["hull"] = 3
        m = sea.moor("harrow")
        to(m[0], m[1] + 0.5, m[2], F.OUT)
        yield
        yield from press("dock")
        for n, room in enumerate(g["V"].WRITINGS):
            x, y, z, _ = game.inside.stand(room, 1)
            game.me, game.eye = [x, y, z], None
            yield
            yield from press("dock")
            yield f"harrow{n}.png" if n == 1 else None
            game.state, game.page = "play", None
        seen["harrow"] = sorted(sea.harrow)
        game.save()
        seen["saved"] = game.slot.head()["label"]

    r = _pictures("brinehollow_salvage.py", play, "brinehollow", frames=6000)
    turn, v, lean = seen["right"]
    check("brinehollow: the stick walks you up to people, USE talks and trades", seen["walked"] < 2.2
          and seen["trade"] == ("menu", True), seen)
    check("brinehollow: USE at the hatch puts to sea", seen["off"] == ("", None) or seen["off"] == (None, None), seen)
    check("brinehollow: the stick drives, and to the right turns right", turn > 0.15 and v > 1, seen)
    check("brinehollow: UP goes up and DOWN down", seen["up"] > 0.3 and seen["down"] < -0.3, seen)
    check("brinehollow: PING hears things, LAMPS switches", seen["ping"] > 0 and seen["lamps"], seen)
    check("brinehollow: AUTO goes there, and the stick takes over", seen["auto"] and seen["went"] > 3
          and seen["took over"], seen)
    check("brinehollow: ARMS takes a thing, and a canister to read", seen["took"] == (True, True, 1, "read", 1), seen)
    check("brinehollow: PHOTO takes its picture", seen["photo"] == {"turtle": 1}, seen)
    check("brinehollow: DOCK ties up, and things sell", seen["green"] == ("green", "green", 1.0) and seen["sold"] > 0,
          seen)
    check("brinehollow: what's written in Harrow Deep", seen["harrow"] == [0, 1, 2], seen)
    check("brinehollow: the save says where", "Harrow Deep" in seen["saved"], seen)
    check("brinehollow ran", r.frames > 300)

    def again(view, g):
        game = g["game"]
        yield
        game.begin(g["F"].Sea.from_dict(game.slot.read()))
        while game.state == "loading":
            yield
        yield
        seen["again"] = (game.sea.at, len(game.sea.logs), sorted(game.sea.harrow), game.inside.name)

    harness.run("brinehollow_salvage.py", frames=3000, size=(480, 270), drive=again, keep_saves=True)
    check("brinehollow: goes on from the save", seen["again"] == ("harrow", 1, [0, 1, 2], "harrow"), seen)


def test_willowmere_waters():
    seen = {}

    def play(view, g):
        game, F = g["game"], g["F"]
        at = lambda b: ((b.rect()[0] + b.rect()[2]) / 2, (b.rect()[1] + b.rect()[3]) / 2)  # noqa: E731
        put = lambda a, xy, n=0: harness.touch(view, a, *xy, n)  # noqa: E731
        yield
        yield from _angling(game, rich=True)
        yield
        o, reel, strike = game.trip, at(game.btn["cast"]), at(game.btn["strike"])
        put("down", (300, 200))                                 # look to the left by dragging to it
        yield
        put("move", (220, 200))
        yield
        put("up", (220, 200))
        yield
        seen["looked"] = game.yaw
        yaw = game.yaw
        put("down", reel)                                       # draw it back, and let go
        for _ in range(18):
            yield
        charged = game.charge
        put("up", reel)
        while o.state != "water":
            yield
        far = math.dist((o.x, o.z), o.at[::2])
        seen["cast"] = (round(charged, 2), round(far, 1), abs(math.atan2(o.x - o.at[0], o.z - o.at[2]) - yaw) < 0.05)
        f = _tempt(game, "carp", 4.0)
        deep = o.float_depth
        put("down", at(game.btn["more"]))
        yield
        put("up", at(game.btn["more"]))
        yield
        seen["deeper"] = o.float_depth - deep
        events, step = [], game.event

        def heard(e):
            events.append(e[0])
            step(e)
        game.event = heard
        while f.state != "bite":
            yield
        yield
        yield "bite.png"
        put("down", strike)
        yield
        put("up", strike)
        yield
        seen["on"] = (o.state, "nibble" in events, "hooked" in events)
        winding, x, n = False, 480.0, 0
        put("down", (x, 200), 1)
        while o.state == "fight":                               # wind when it's easy, lean against its run
            n += 1
            want = o.tension < 0.75
            if want != winding:
                put("down" if want else "up", reel)
                winding = want
            to = 480.0 + (170.0 if o.side > 0 else -170.0) * (o.run > 0.5)
            if abs(to - x) > 1:
                x += max(-40.0, min(40.0, to - x))
                put("move", (x, 200), 1)
            if game.lean * o.side < -0.5 and o.run > 0.5:
                seen["leant"] = True
            yield "fight.png" if n == 25 else None
        put("up", (x, 200), 1)
        if winding:
            put("up", reel)
        seen["landed"] = (game.state, "caught" in events, game.card and game.card.species)
        for _ in range(22):
            yield
        yield "card.png"
        put("down", (480, 503))                                 # put it back
        yield
        yield
        put("up", (480, 503))
        yield
        yield
        seen["back"] = (game.state, game.career.renown > 0, game.career.coins, game.career.lures["worm"])
        put("down", at(game.btn["bag"]))
        yield
        put("up", at(game.btn["bag"]))
        yield
        seen["bag"] = game.state
        for tab in ("Waters", "Shop", "Wanted", "Journal", "Options"):
            game.tab = tab
            for _ in range(3):
                yield
            yield tab.lower() + ".png"
        game.state = "play"
        c = game.career
        game.start_match()
        yield
        game.match.t = game.match.seconds - 0.05
        game.match.add(F.Catch(F.Fish("carp", 15.0, 0, 0, random.Random(1)), "pond", "corn", 9))
        game.match.add(F.Catch(F.Fish("carp", 15.0, 0, 0, random.Random(1)), "pond", "corn", 9))
        coins = c.coins
        for _ in range(4):
            yield
        yield "result.png"
        seen["match"] = (game.state, game.result[0], c.coins > coins, c.cups.get("pond"))
        game.match, game.state = None, "play"
        day = c.day
        game.rest(5.5)
        yield
        seen["rested"] = (c.day - day, round(game.trip.hour, 1), game.state)
        seen["saved"] = game.slot.head()["label"]
        stood = seen["stood"] = []
        for kind in F.WATERS:                                   # every water, from everywhere you can stand
            game.visit(kind)
            while game.state == "loading":
                yield
            for n in range(3):
                game.go(n)
                stood.append(game.trip.stand == n and game.trip.cast(0.4, 0.0))
                for _ in range(5):
                    yield
                yield f"{kind}{n}.png" if n == {"lake": 2, "sea": 0}.get(kind, 1) else None
            seen[kind] = game.trip.state

    r = _pictures("willowmere_waters.py", play, "willowmere", frames=6000)
    check("willowmere: a drag to the left looks left", 0.1 < seen["looked"] < 1.0, seen)
    charged, far, true = seen["cast"]
    check("willowmere: held and let go, it casts", 0.3 < charged < 0.7 and 5 < far < 14 and true, seen)
    check("willowmere: the float is set deeper", 0.2 < seen["deeper"] < 0.3, seen)
    check("willowmere: it nibbles, bites and is struck", seen["on"] == ("fight", True, True), seen)
    check("willowmere: played and landed", seen["landed"] == ("card", True, "carp") and seen.get("leant"), seen)
    check("willowmere: put back for renown", seen["back"] == ("play", True, 500, 8), seen)
    check("willowmere: the bag, a match and a night's rest", seen["bag"] == "bag" and seen["match"] == (
        "result", 1, True, 1) and seen["rested"] == (1, 5.5, "play"), seen)
    check("willowmere: the save says the day and the kinds", seen["saved"] == "day 2, 1 of 14 kinds", seen)
    check("willowmere: every place to stand", len(seen["stood"]) == 15 and all(seen["stood"]), seen)
    check("willowmere: all five waters", all(seen[k] in ("cast", "water") for k in ("pond", "river", "lake", "ice",
                                                                                  "sea")), seen)
    check("willowmere ran", r.frames > 300)

    def again(view, g):
        game = g["game"]
        yield
        d = game.slot.read()
        game.begin(g["F"].Career.from_dict(d["career"]), d["kind"], d["stand"])
        while game.state == "loading":
            yield
        seen["again"] = (game.career.day, sorted(game.career.records), game.kind, game.career.rod)

    harness.run("willowmere_waters.py", frames=200, size=(480, 270), drive=again, keep_saves=True)
    check("willowmere: goes on from the save", seen["again"] == (2, ["carp"], "sea", "willow"), seen)


def _pictures(example, play, name, frames, **kw):
    """harness.run with a driver that yields the name of a picture when it wants one."""
    want = [None]

    class Saves(dict):
        def __contains__(self, n):
            self.now, want[0] = want[0], None
            return self.now is not None

        def __getitem__(self, n):
            return shot(f"{name}_{self.now}")

    def drive(view, g):
        for w in play(view, g):
            want[0] = w
            yield
    return harness.run(example, frames=frames, save=Saves(any=1), drive=drive, **kw)


def _soil(farm):
    return zlib.crc32(b"".join(f.soil.tobytes() + f.crop.tobytes() + f.lying.tobytes() for f in farm.fields))


def farm_guest(k, address):
    """The other end of test_farm_room, in a program of its own: comes to the farm, ploughs a furrow, sleeps, leaves."""
    net, seen = _online(int(k)), {}
    net._settings["name"] = "Ada"

    def play(view, g):
        game = g["game"]
        game.lobby.open(net.join("bramblecombe/1", "Ada", address))
        game.state = "lobby"
        yield from _until(lambda: game.state == "play" and game.shared is not None and game.farm.n >= 0, 60)
        farm, F = game.farm, g["F"]
        seen["in"], seen["host"] = game.me.name, len(farm.others)
        yield from _until(lambda: farm.find("plough").by is None, 30)
        farm.fetch(farm.find("plough"))
        yield from _until(lambda: game.me.towing == farm.find("plough").id)
        seen["fetched"] = game.me.towing is not None
        farm.bring(game.me, farm.fields[0])
        yield from _until(lambda: farm.field_at(game.me.x, game.me.z, 14) is farm.fields[0])

        def drive(dt):                                              # round into the field, and on across it
            u, f = game.me, farm.fields[0]
            off = g["F"].turned(math.atan2(f.x - u.x, f.z - u.z) - u.yaw)
            near = math.hypot(f.x - u.x, f.z - u.z) < 5
            game.throttle, game.steer = 1.0, 0.0 if near else max(-1.0, min(1.0, -2.0 * off))
        hands, game.hands = game.hands, drive
        yield from _until(lambda: farm.field_at(game.me.x, game.me.z, -5) is not None, 30)
        game.work()
        yield from _until(lambda: (farm.fields[0].soil == F.PLOUGHED).sum() > 20, 25)
        seen["on"] = bool(game.me.on)
        yield "theirs.png"
        game.hands = hands
        game.work()
        yield from _until(lambda: False, 0.6)
        seen["ploughed"] = int((farm.fields[0].soil == F.PLOUGHED).sum())
        coins = farm.coins
        farm.buy_cow()
        yield from _until(lambda: farm.herd == 1)
        seen["cow"] = farm.herd, round(coins - farm.coins)
        yield from _until(lambda: False, 1.0)
        seen["soil"] = _soil(farm)
        yield from _until(lambda: game.shared.beds, 30)             # the host's in bed: so are we
        game.sleep()
        yield from _until(lambda: game.state == "night")
        seen["night"] = game.state
        yield from _until(lambda: game.state == "play" and farm.n >= 0 and farm.days == 1, 60)
        seen["morning"] = farm.days, round(farm.hour), game.state
        seen["grown"] = [round(float(f.grown.sum()), 2) for f in farm.fields]
        game.shared.room.send(["do", "seed", "moon"], to=0)
        game.save()
        seen["kept"] = game.slot.exists()
        yield from _until(lambda: False, 0.5)
        game.go_home()
        yield
        seen["home"] = game.state

    _pictures("bramblecombe_farm.py", play, "farm_guest", 60000, size=(640, 360))
    print(json.dumps(seen))


def _tactician(game, T, seconds=150.0):
    """Plays whatever is ours to play in Harrowfen Banner's battle, as somebody would: one line-up and DO IT each, then
    the end of the turn. A generator, until the battle's over."""
    end = time.monotonic() + seconds
    while game.b is not None and not game.b.over and time.monotonic() < end:
        yield
        if game.busy or game.asked or game.state != "fight" or game.b.side != game.our or game.b.over:
            continue
        u = next((u for u in game.b.heroes(game.our) if not u.done and game.mine(u)), None)
        if u is None:
            continue
        game.pick(u)
        cell, skill, c = T.Bot(game.b).plan(u) or (u.at, None, None)
        if skill is not None:
            game.skill, game.aim, game.go = skill, c, cell if cell != u.at else None
            game.act()
        elif cell != u.at and not u.moved:
            game.order("walk", u.id, cell)
        else:
            game.rest()


def _battle_mark(game):
    """What must be the same at both ends."""
    return zlib.crc32(json.dumps(game.b.to_dict(), sort_keys=True).encode())


def _brisk(game):
    """Everything's shown as fast as it can be."""
    type(game).pace = 10.0


def _frail(game):
    """Everybody can take one good blow, so that a test's battle is a short one (at both ends alike)."""
    _brisk(game)
    for u in game.b.units:
        u.hp, game.figures[u.id].hp = min(u.hp, 9), min(u.hp, 9)


def banner_guest(k, address):
    """The other end of test_banner_room, in a program of its own."""
    net, seen = _online(int(k)), {}
    net._settings["name"] = "Ada"

    def play(view, g):
        game, T = g["game"], g["T"]
        game.party.lobby.open(net.join("harrowfen/1", "Ada", address))
        game.state = "lobby"
        yield from _until(lambda: game.state == "muster", 60)
        seen["bring"] = len(game.picks)
        game.picks[0].update(cls="rogue", skills=["dash"])
        undo = _press(g["imgui"], "These")
        yield
        undo()
        yield from _until(lambda: game.state == "fight", 60)
        _frail(game)
        seen["ours"] = [u.kind for u in game.b.heroes(game.our)]
        seen["began"], seen["side"] = _battle_mark(game), game.our
        first = next(u for u in game.b.heroes(1 - game.our))
        seen["not ours"] = game.mine(first)
        yield from _tactician(game, T)
        yield from _until(lambda: game.state == "after", 20)
        seen["over"], seen["won"], seen["rounds"] = _battle_mark(game), game.won, game.b.round
        yield
        yield "after.png"
        yield from _until(lambda: game.state == "lobby", 60)            # the host goes round again: side by side now
        yield from _until(lambda: game.state == "muster", 60)
        seen["way"] = game.deal["way"], len(game.picks)
        game.bring()
        yield from _until(lambda: game.state == "fight", 60)
        _brisk(game)
        game.menu()                                                     # (it goes on behind a menu)
        yield
        yield "menu.png"
        yield from _until(lambda: False, 0.5)
        game.state = "fight"
        turn = game.b.round
        for _ in _tactician(game, T):
            yield
            if game.b.round > turn:
                break
        yield from _until(lambda: not game.busy, 20)
        seen["together"], seen["round"] = _battle_mark(game), game.b.round
        seen["half"] = [game.mine(u) for u in game.b.units if u.side == 0]
        game.leave_friends()
        yield
        seen["home"] = game.state

    _pictures("harrowfen_banner.py", play, "banner_guest", 60000, size=(480, 270))
    print(json.dumps(seen))


def test_banner_room():
    """Harrowfen Banner with a friend, between two programs: a battle against each other to the end, the same at both,
    then one side by side that goes on when the friend has gone."""
    import subprocess
    net, seen, other = _online(8), {}, []

    def play(view, g):
        game, T = g["game"], g["T"]
        yield
        game.state = "lobby"
        game.party.lobby.open(net.host("harrowfen/1", "Wren", seats=2))
        yield from _until(lambda: game.party.room.state == "open")
        env = dict(os.environ, ANDOPY_SAVES=os.path.join(SHOTS, "saves8"))
        other.append(subprocess.Popen(
            [sys.executable, os.path.abspath(__file__), "banner_guest", "8", _here(game.party.room)], env=env,
            stdout=subprocess.PIPE, stderr=open(os.path.join(SHOTS, "banner_guest8.log"), "w"), text=True))
        yield from _until(lambda: len(game.party.room.people) == 2, 60)
        yield
        yield "lobby.png"
        undo = _press(g["imgui"], "Start")
        yield
        undo()
        yield from _until(lambda: game.state == "muster", 30)
        yield
        yield "muster.png"
        game.bring()
        yield
        # (it waits, unless the friend, a program of its own, was quicker and has chosen already)
        seen["waits"] = game.state == ("muster" if sum(map(bool, game.bands.values())) < 2 else "loading")
        yield from _until(lambda: game.state == "fight", 60)
        _frail(game)
        seen["began"], seen["side"] = _battle_mark(game), game.our
        yield from _until(lambda: False, 1.0)                           # (it fades in)
        yield "fight.png"
        seen["kinds"] = [u.kind for u in game.b.heroes(1 - game.our)]
        yield from _tactician(game, T)
        yield from _until(lambda: game.state == "after", 20)
        seen["over"], seen["won"], seen["rounds"] = _battle_mark(game), game.won, game.b.round
        yield from _until(lambda: False, 1.0)
        game.party.choice["way"] = "beside"
        game.party.choice["foes"] = "easy"
        undo = _press(g["imgui"], "Another battle")
        yield
        undo()
        seen["again"] = game.state
        yield from _until(lambda: False, 0.5)
        game.party.deal()
        yield from _until(lambda: game.state == "muster", 30)
        game.bring()
        yield from _until(lambda: game.state == "fight", 60)
        _brisk(game)
        seen["half"] = [game.mine(u) for u in game.b.units if u.side == 0]
        turn = game.b.round
        for _ in _tactician(game, T):
            yield
            if game.b.round > turn:
                break
        yield from _until(lambda: not game.busy, 20)
        seen["together"] = _battle_mark(game)
        yield from _until(lambda: len(game.party.here) == 1, 60)
        seen["all ours"] = all(game.mine(u) for u in game.b.units if u.side == 0)
        game.leave_friends()
        yield
        seen["home"], seen["kept"] = game.state, game.slot.exists()

    _pictures("harrowfen_banner.py", play, "banner_room", 60000, size=(800, 450))
    try:
        out, _ = other[0].communicate(timeout=60)
    finally:
        other[0].kill()
    theirs = json.loads(out.strip().splitlines()[-1]) if out.strip() else {"error": "see its log"}
    both = seen, theirs
    check("banner room: they choose, and wait for each other", seen.get("waits") is True
          and theirs.get("bring") == 4 and theirs["ours"][0] == "rogue" and seen["kinds"] == theirs["ours"], both)
    check("banner room: a side each, of the same battle", {seen.get("side"), theirs.get("side")} == {0, 1}
          and seen["began"] == theirs["began"] and theirs["not ours"] is False, both)
    check("banner room: it ends the same way at both ends", seen.get("over") == theirs.get("over") is not None
          and seen["won"] != theirs["won"] and seen["rounds"] == theirs["rounds"], both)
    check("banner room: another, side by side", seen.get("again") == "lobby"
          and theirs.get("way") == ["beside", 3], both)
    check("banner room: half the band each", seen.get("half") == [True, False] * 3
          and theirs.get("half") == [False, True] * 3, both)
    check("banner room: a round together comes out the same", theirs.get("round") == 2
          and theirs["together"] == seen["together"], both)
    check("banner room: who stays has them all", seen.get("all ours"), both)
    check("banner room: and nothing of the band's own is touched", seen.get("home") == theirs.get("home") == "title"
          and not seen["kept"], both)
    for name in ("banner_room_lobby.png", "banner_room_muster.png", "banner_room_fight.png", "banner_guest_after.png",
                 "banner_guest_menu.png"):
        check(f"banner room: {name} is drawn", busy(shot(name)) > 10)


def test_banner_trouble():
    """Harrowfen Banner for two: nonsense from a friend, moves that aren't theirs to make, giving up, somebody who goes
    before the battle or in it; and two on one device."""
    net, seen = _online(9), {}

    def play(view, g):
        game, T = g["game"], g["T"]
        yield
        game.state = "lobby"
        game.party.lobby.open(net.host("harrowfen/1", "Wren", seats=2))
        yield from _until(lambda: game.party.room.state == "open")
        party = game.party

        def friend():
            return _Friend(net.join("harrowfen/1", "Ada", _here(party.room)))

        def begins(ada, picks):
            yield from _until(lambda: len(party.room.people) == 2)
            yield
            party.deal()
            yield from _until(lambda: ada.hears(lambda m: "play" in m))
            ada.room.send({"ready": party.no}, to=0)
            yield from _until(lambda: game.state == "muster")
            for bad in (picks[:2], "everybody", [{"cls": "drake"}] * 4, [{"cls": "mage", "skills": ["guard"]}] * 4,
                        None):
                ada.room.send({"ask": ["band", bad], "no": party.no}, to=0)
            yield from _until(lambda: False, 0.4)
            seen["bad bands"] = seen.get("bad bands", True) and game.state == "muster" and not any(game.bands.values())

        ada = friend()
        picks = [{"cls": "knight"}] * 4
        yield from begins(ada, picks)
        ada.room.send({"ask": ["band", picks], "no": party.no}, to=0)
        game.bring()
        yield from _until(lambda: game.state == "fight", 30)
        b, me = game.b, party.me
        yield from _until(lambda: not game.busy and not game.b.waiting)
        was = _battle_mark(game)
        ours = b.heroes(game.our)[0]
        for bad in (["end"] if b.side == game.our else ["over"], ["walk", ours.id, [3, 3]], ["act", 1], ["act", ours.id,
                    None, "strike", None], [], {"end": 1}, "end" * 9, ["over"], ["done"], 5, None):
            ada.room.send({"ask": bad, "no": party.no}, to=0)
        yield from _until(lambda: False, 0.6)
        seen["nonsense"] = _battle_mark(game) == was and not b.over
        ada.room.send({"ask": ["give"], "no": party.no}, to=0)
        yield from _until(lambda: game.state == "after")
        seen["gives up"] = b.over and game.won
        yield
        yield "after.png"
        party.to_lobby()
        yield
        seen["lobby"] = game.state
        yield from begins(ada, picks)                                   # goes while they're choosing
        ada.room.close(0)
        yield from _until(lambda: game.party_words, 40)
        seen["gone"] = game.state, bool(game.party_words)
        undo = _press(g["imgui"], "Back to the lobby")
        yield
        undo()
        seen["back"] = game.state
        ada = friend()
        yield from begins(ada, picks)                                   # and in the middle of it
        ada.room.send({"ask": ["band", picks], "no": party.no}, to=0)
        game.bring()
        yield from _until(lambda: game.state == "fight", 30)
        ada.room.close(0)
        yield from _until(lambda: game.state == "after", 60)
        seen["left in it"] = game.won, me
        game.leave_friends()
        yield
        seen["home"] = game.state
        # two on one device
        for label, state in (("Two on this device", "here"), ("Choose the bands", "muster")):
            undo = _press(g["imgui"], label)
            yield
            undo()
            seen[label] = game.state == state
        yield
        yield "bands.png"
        game.bring()
        yield
        seen["second"] = game.state, len(game.bands)
        game.bring()
        yield from _until(lambda: game.state == "fight", 60)
        _frail(game)
        sides = set()
        for _ in _tactician(game, T):
            sides.add((game.our, game.quarter % 4))
            yield
            if len(sides) == 2 and "turned" not in seen and game.our == 1 and not game.busy:
                seen["turned"] = True
                yield "turned.png"
        yield from _until(lambda: game.state == "after", 20)
        seen["sides"] = sorted(sides)
        yield
        yield "one_device.png"

    _pictures("harrowfen_banner.py", play, "banner", 60000, size=(960, 540))
    check("banner: bands there can't be aren't taken", seen.get("bad bands"), seen)
    check("banner: nonsense and other people's moves do nothing", seen.get("nonsense"), seen)
    check("banner: a side can give up", seen.get("gives up") and seen["lobby"] == "lobby", seen)
    check("banner: somebody who goes before the battle", seen.get("gone") == ("muster", True)
          and seen["back"] == "lobby", seen)
    check("banner: and in it, leaves the field", seen.get("left in it", (0,))[0] is True
          and seen["home"] == "title", seen)
    check("banner: two on one device choose in turn", seen.get("Two on this device") and seen["Choose the bands"]
          and seen["second"] == ("muster", 1), seen)
    check("banner: and the field turns to whose turn it is", [q[0] for q in seen.get("sides", ())] == [0, 1]
          and seen["sides"][0][1] != seen["sides"][1][1], seen)
    for name in ("banner_after.png", "banner_bands.png", "banner_turned.png", "banner_one_device.png"):
        check(f"banner: {name} is drawn", busy(shot(name)) > 10)


def test_farm_room():
    """Bramblecombe Farm with a friend, between two programs: she comes with a tractor, ploughs with the host's plough,
    buys a cow with the host's money, sees the new day in, and takes her tractor home."""
    import subprocess
    net, seen = _online(6), {}
    other = []

    def play(view, g):
        game, F = g["game"], g["F"]
        game.state = "lobby"
        yield
        game.lobby.open(net.host("bramblecombe/1", "Wren", seats=4))
        yield from _until(lambda: game.lobby.room.state == "open")
        yield "lobby.png"
        undo = _press(g["imgui"], "Start")
        yield
        undo()
        yield from _until(lambda: game.state == "play", 60)
        farm = game.farm
        farm.coins = 2000
        seen["alone"] = len(farm.units), farm.driven == {farm.at}
        env = dict(os.environ, ANDOPY_SAVES=os.path.join(SHOTS, "saves6"))
        other.append(subprocess.Popen(
            [sys.executable, os.path.abspath(__file__), "farm_guest", "6", _here(game.lobby.room)], env=env,
            stdout=subprocess.PIPE, stderr=open(os.path.join(SHOTS, "farm_guest6.log"), "w"), text=True))
        yield from _until(lambda: farm.others, 60)
        seen["came"] = [farm.units[u].guest for u in farm.others.values()]
        farm.unhitch()
        ada = farm.units[farm.others[1]]
        yield from _until(lambda: ada.towing, 60)
        farm.bring(game.me, farm.fields[0])
        yield from _until(lambda: farm.herd == 1, 60)
        yield "both.png"
        f = farm.fields[0]
        seen["ploughed"] = int((f.soil == F.PLOUGHED).sum())
        seen["straight"] = ada.on
        yield from _until(lambda: False, 0.5)
        seen["soil"] = _soil(farm)
        game.open()
        game.tab = "Friends"
        yield
        yield "friends.png"
        yield from _until(lambda: False, 1.5)
        hour = farm.hour
        yield
        seen["goes on"] = farm.hour > hour and game.state == "menu"
        game.sleep()
        seen["beds"] = dict(game.shared.beds), game.state
        yield from _until(lambda: farm.days == 1 and game.state == "play", 60)
        seen["grown"] = [round(float(f.grown.sum()), 2) for f in farm.fields]
        yield from _until(lambda: not farm.others, 60)
        seen["gone"] = len(farm.units), farm.find("plough").by
        game.go_home()
        seen["home"] = game.state, game.slot.read()["farm"]["herd"]

    _pictures("bramblecombe_farm.py", play, "farm_room", 60000, size=(960, 540))
    try:
        out, _ = other[0].communicate(timeout=60)
    finally:
        other[0].kill()
    theirs = json.loads(out.strip().splitlines()[-1]) if out.strip() else {"error": "see its log"}
    both = seen, theirs
    check("farm room: the host may begin alone", seen.get("alone", ("", False))[1], both)
    check("farm room: she comes on a tractor of her own", seen.get("came") == [True] and theirs.get("in") == "classic"
          and theirs["host"] == 1, both)
    check("farm room: she fetches the plough and ploughs", theirs.get("fetched") and theirs["on"]
          and seen["ploughed"] > 12, both)
    check("farm room: the land's the same at both ends", theirs.get("soil") == seen.get("soil"), both)
    check("farm room: one purse", theirs.get("cow") == [1, 420], both)
    check("farm room: the farm goes on under the menu", seen.get("goes on"), both)
    check("farm room: it's night when both would sleep", seen.get("beds") == ({0: 1}, "menu") and theirs["night"]
          == "night" and theirs["morning"] == [1, 6, "play"], both)
    check("farm room: and the same morning", len(theirs.get("grown", ())) == 7 and np.allclose(
        theirs["grown"], seen["grown"], rtol=0.01, atol=0.5), both)
    check("farm room: her tractor goes home with her", seen.get("gone") == (seen["alone"][0], None), both)
    check("farm room: it's the host's farm that's kept", not theirs.get("kept") and seen["home"] == ("title", 1)
          and theirs["home"] == "title", both)
    for name in ("farm_room_lobby.png", "farm_room_both.png", "farm_room_friends.png", "farm_guest_theirs.png"):
        check(f"farm room: {name} is drawn", busy(shot(name)) > 10)


def test_farm_room_trouble():
    """What can go wrong on a shared farm: nonsense from a guest and from a host, machines that are taken, places that
    can't be, somebody who drops out, and a host who shuts up shop."""
    import random
    from andopy_gui.maker import farm_together as T
    net, seen = _online(7), {}
    friends = []

    def play(view, g):
        game, F = g["game"], g["F"]
        game.lobby.open(net.host("bramblecombe/1", "Wren", seats=4))
        yield from _until(lambda: game.lobby.room.state == "open")
        for name in ("Ada", "Bo"):
            friends.append(net.join("bramblecombe/1", name, _here(game.lobby.room)))
            yield from _until(lambda: len(game.lobby.room.people) == len(friends) + 1)
        ada, bo = friends
        farm = F.Farm(3)
        spare = farm.deliver("utility")
        game.begin(farm)
        yield from _until(lambda: game.state == "play" and game.shared, 60)
        shared = game.shared
        seen["seats"] = farm.others[1] == spare.id and farm.units[farm.others[2]].guest
        got = []

        def heard(room, kind):
            got.extend(q[2] for q in room.events() if q[0] == "msg")
            return next((m for m in reversed(got) if m[0] == kind), None)
        yield from _until(lambda: heard(ada, "units"))
        n = heard(ada, "units")[3]
        ada.send(["me", spare.id, n, spare.x + 3, spare.z, 0.0, 1.0, 0.0], to=0)
        yield from _until(lambda: 1 in farm.led)
        yield
        seen["led"] = 1 in farm.led
        ada.send(["me", spare.id, n, 300.0, 300.0, 0.0, 1.0, 0.0], to=0)     # nobody drives that fast
        yield from _until(lambda: shared.count[1] > n)
        seen["far"] = math.hypot(spare.x, spare.z) < 100 and 1 not in farm.led
        ada.send(["me", spare.id, n, spare.x + 1, spare.z, 0.0, 1.0, 0.0], to=0)     # said before they knew
        at, coins, owned = farm.at, farm.coins, len(farm.units)
        rng = random.Random(4)
        odd = (None, 1e99, -3, "moon", [], {}, [[]], True, farm.at, "home", "classic", 0.5, "\0")
        for what in ("on", "hitch", "unhitch", "fetch", "bring", "hire", "dismiss", "take", "seed", "sleep", "collect",
                     "sell", "buy", "field", "cow", "explode", None):
            for _ in range(6):
                bo.send(["do", what, *(rng.choice(odd) for _ in range(rng.randrange(3)))], to=0)
        for bad in (["me"], ["me", 1, 2, 3], ["me", *[float(1e300)] * 7], [], 7, {"x": 1}, "me", ["do"], None):
            bo.send(bad, to=0)
        yield from _until(lambda: False, 1.0)
        seen["sound"] = game.state in ("play", "night") and farm.at == at and farm.coins <= coins + 1 and \
            len(farm.units) >= owned - 1 and all(math.isfinite(u.x + u.z + u.yaw) for u in farm.units.values())
        shared.beds.clear()
        ada.send(["do", "take", farm.at], to=0)
        ada.send(["do", "sell", farm.at], to=0)
        yield from _until(lambda: False, 0.4)
        seen["mine"] = farm.others[1] == spare.id and farm.at in farm.units
        spare.on = False
        ada.send(["do", "on", True], to=0)                              # there's nothing behind it
        yield from _until(lambda: False, 0.3)
        seen["nothing on"] = not spare.on
        bo.close(0.2)
        yield from _until(lambda: 2 not in farm.others, 20)
        seen["left"] = 2 not in farm.others and not any(u.guest for u in farm.units.values())

        #  and a guest whose host talks nonsense
        parts, m = {}, T.Mirror.from_dict(farm.to_dict(True))
        room = types.SimpleNamespace(hosting=False, me=1, people={}, send=lambda *a, **k: None, state="open",
                                     events=lambda: [], close=lambda w: None, why="")
        yard = types.SimpleNamespace(farm=m, note=lambda *a: None, state="play", eye=None, sat_down=lambda: None,
                                     turn_in=lambda *a: None)
        theirs = T.Shared(yard, room)
        kinds = ("units", "cells", "state", "bales", "event", "note", "beds", "night", "field", "whole", "x", None)
        good = [q for q in got if q and q[0] in ("units", "cells", "state")]
        for _ in range(3000):
            msg = [rng.choice(kinds), *(rng.choice(odd) for _ in range(rng.randrange(5)))]
            if rng.random() < 0.4 and good:                             # nearly right
                msg = json.loads(json.dumps(rng.choice(good)))
                where = msg
                while isinstance(where, (list, dict)) and where and rng.random() < 0.75:
                    keys = list(range(len(where)) if isinstance(where, list) else where)
                    k = rng.choice(keys)
                    if not isinstance(where[k], (list, dict)) or rng.random() < 0.3:
                        where[k] = rng.choice(odd)
                        break
                    where = where[k]
            theirs.listen([("msg", 0, msg)])
            m.step(0.02, 1.0, 0.1)
        theirs.listen([("msg", 0, good[-1])])
        parts["sound"] = m.at in m.units and all(math.isfinite(u.x + u.z) for u in m.units.values())
        seen["nonsense from a host"] = parts["sound"]
        yield
        game.go_home()
        yield from _until(lambda: ada.state == "closed")
        seen["shut"] = ada.state, ada.why

    try:
        _pictures("bramblecombe_farm.py", play, "farm_trouble", 60000)
    finally:
        for r in friends:
            r.close(0)
    check("farm trouble: a seat for everybody", seen.get("seats"), seen)
    check("farm trouble: a guest's driving is believed, within reason", seen.get("led") and seen["far"], seen)
    check("farm trouble: nonsense from a guest does nothing", seen.get("sound"), seen)
    check("farm trouble: nobody takes what the host's in", seen.get("mine") and seen["nothing on"], seen)
    check("farm trouble: who leaves is gone", seen.get("left"), seen)
    check("farm trouble: nonsense from a host does no harm", seen.get("nonsense from a host"), seen)
    check("farm trouble: the host goes home, and so does everybody", seen.get("shut", ("",))[0] == "closed", seen)


def test_mouse_bramblecombe():
    seen = {}

    def play(view, g):
        game, F, ctl = g["game"], g["F"], g["ctl"]
        yield
        ctl.set_mode("mouse", save_it=False)
        game.begin(F.Farm(5))
        while game.state == "loading":
            yield
        farm, u = game.farm, game.me
        yield
        harness.mouse(view, "press", x=300, y=150, b=1)         # the first click takes the mouse
        yield
        harness.mouse(view, "release", x=300, y=150, b=1)
        yield
        yield
        yaw = game.yaw
        harness.mouse(view, "motion", dx=60.0, dy=0.0)
        yield
        yield
        seen["look"] = game.yaw < yaw

        def press(k, n=2):
            harness.key(view, k, "down")
            for _ in range(n):
                yield
            harness.key(view, k, "up")
            yield
        x, z, a = u.x, u.z, u.yaw
        yield from press("w", 30)
        seen["w"] = (u.x - x) * math.sin(a) + (u.z - z) * math.cos(a)
        harness.key(view, "w", "down")
        a = u.yaw
        yield from press("a", 30)
        seen["a"] = _to_the_right(game, a)
        a = u.yaw
        yield from press("d", 45)
        seen["d"] = _to_the_right(game, a)
        harness.key(view, "w", "up")
        yield from press("space")
        seen["on"] = u.on
        yield from press("space")
        u.v = 0.0
        yield from press("f")
        seen["dropped"] = u.towing
        yield from press("v")
        seen["view"] = game.view
        t = farm.hour
        yield from press("t", 20)
        seen["fast"] = farm.hour - t
        yield from press("Escape")                              # which lets the mouse go, and is only that
        seen["free"] = (game.state, ctl.locked)
        yield from press("Escape")
        seen["menu"] = game.state
        yield from press("Escape")
        seen["shut"] = game.state

    harness.run("bramblecombe_farm.py", frames=600, drive=play)
    check("mouse, bramblecombe: right looks right, W drives", seen["look"] and seen["w"] > 0.3, seen)
    check("mouse, bramblecombe: A steers left and D right", seen["a"] < -0.03 and seen["d"] > 0.03, seen)
    check("mouse, bramblecombe: Space works, F lets go, V looks from elsewhere", seen["on"] and not seen["dropped"]
          and seen["view"] == 1, seen)
    check("mouse, bramblecombe: T hurries, Escape opens and shuts the farm", seen["fast"] > 0.03 and seen["free"] == (
        "play", False) and seen["menu"] == "menu" and seen["shut"] == "play", seen)


def test_mouse_brinehollow():
    seen = {}

    def play(view, g):
        game, F, ctl = g["game"], g["F"], g["ctl"]
        yield
        ctl.set_mode("mouse", save_it=False)
        game.begin(F.Sea(5))
        while game.state == "loading":
            yield
        sea = game.sea
        yield
        while not ctl.locked:                                   # (it's taken as play begins)
            yield
        yaw = game.yaw
        harness.mouse(view, "motion", dx=60.0, dy=0.0)
        yield
        yield
        seen["look"] = game.yaw < yaw

        def press(k, n=2):
            harness.key(view, k, "down")
            for _ in range(n):
                yield
            harness.key(view, k, "up")
            yield
        hall = game.inside
        for room in hall.meta["rooms"]:                         # somewhere with room to walk to both sides
            game.me = list(hall.stand(room["kind"], 3)[:3])
            game.yaw = 0.0
            x, y, z = game.me
            if all(hall.grid.is_walkable(x + a, y, z + b) for a in (-1.5, -0.7, 0.7) for b in (0, 0.7, 1.5)):
                break
        yield from press("w", 12)
        seen["walk"] = game.me[2] - z
        x = game.me[0]
        yield from press("d", 12)
        seen["side"] = x - game.me[0]                           # (facing +z, right is -x)
        hx, hy, hz, way = hall.hatch
        game.me = list(hall.grid.centre(hall.grid.nearest(hx, hy, hz, 3)))
        yield from press("e")
        seen["off"] = game.inside is None
        m = sea.moor("reach")
        sea.x, sea.y, sea.z, game.eye = m[0] - 40, m[1] + 12, m[2], None
        x, z, a = sea.x, sea.z, sea.heading
        yield from press("w", 30)
        seen["w"] = (sea.x - x) * math.sin(a) + (sea.z - z) * math.cos(a)
        a = sea.heading
        harness.key(view, "w", "down")
        yield from press("a", 30)
        seen["a"] = _to_the_right(game, a)
        for _ in range(20):
            yield
        a = sea.heading
        yield from press("d", 40)
        seen["d"] = _to_the_right(game, a)
        harness.key(view, "w", "up")
        yield from press("space", 30)
        seen["space"] = sea.vy
        yield from press("c", 50)
        seen["c"] = sea.vy
        yield from press("q")
        seen["q"] = len(sea.contacts)
        yield from press("v")
        seen["v"] = game.view
        yield from press("b")
        seen["b"] = sea.blowing
        yield from press("b")
        yield from press("t")
        seen["t"] = game.auto is not None
        yield from press("Escape")                              # which lets the mouse go, and is only that
        seen["free"] = (game.state, ctl.locked)
        yield from press("Escape")
        seen["menu"] = game.state
        yield from press("Escape")
        seen["shut"] = game.state

    harness.run("brinehollow_salvage.py", frames=3000, size=(640, 360), drive=play)
    check("mouse, brinehollow: right looks right, W walks on and D to the right", seen["look"] and seen["walk"] > 0.3
          and seen["side"] > 0.3, seen)
    check("mouse, brinehollow: E at the hatch puts to sea, W drives", seen["off"] and seen["w"] > 0.5, seen)
    check("mouse, brinehollow: A steers left and D right", seen["a"] < -0.03 and seen["d"] > 0.03, seen)
    check("mouse, brinehollow: Space goes up and C down", seen["space"] > 0.2 and seen["c"] < -0.2, seen)
    check("mouse, brinehollow: Q pings, V changes the view, B blows, T goes there", seen["q"] and seen["v"] == 1
          and seen["b"] and seen["t"], seen)
    check("mouse, brinehollow: Escape opens and shuts the menu", seen["free"] == ("play", False)
          and seen["menu"] == "menu" and seen["shut"] == "play", seen)


def test_mouse_willowmere():
    seen = {}

    def play(view, g):
        game, ctl = g["game"], g["ctl"]
        yield
        ctl.set_mode("mouse", save_it=False)
        yield from _angling(game, hour=11.0)
        o = game.trip
        yield
        m = lambda a, **kw: harness.mouse(view, a, **kw)  # noqa: E731
        m("press", x=300, y=150, b=1)                           # the first click takes the mouse, and is only that
        yield
        m("release", x=300, y=150, b=1)
        yield
        yield
        seen["locked"] = (ctl.locked, o.state)
        yaw, pitch = game.yaw, game.pitch
        m("motion", dx=50.0, dy=-20.0)
        yield
        yield
        seen["look"] = (game.yaw < yaw, game.pitch > pitch)     # right is a smaller heading, up is up
        m("wheel", d=1)
        yield
        yield
        seen["wheel"] = o.float_depth
        m("press", b=1)
        for _ in range(16):
            yield
        m("release", b=1)
        while o.state != "water":
            yield
        f = _tempt(game, "perch", 0.8)
        while f.state != "nibble" or not f.t:
            yield
        m("press", b=3)                                         # too soon
        yield
        m("release", b=3)
        yield
        seen["early"] = (f.state, o.state)
        x, z = o.x, o.z
        m("press", b=1)
        for _ in range(12):
            yield
        seen["winds"] = math.dist((o.x, o.z), o.at[::2]) < math.dist((x, z), o.at[::2]) - 0.2
        m("release", b=1)
        yield
        harness.key(view, "r")
        yield
        yield
        seen["in"] = o.state
        harness.key(view, "2")
        yield
        yield
        seen["moved"] = (game.stand, o.stand)
        harness.key(view, "q")
        yield
        yield
        seen["box"] = (game.state, ctl.locked)
        harness.key(view, "q")
        yield
        yield
        yield
        for _ in range(2):                                      # (the first may only free the mouse)
            if game.state == "play":
                harness.key(view, "Escape")
                yield
                yield
        seen["bag"] = game.state

    harness.run("willowmere_waters.py", frames=3000, size=(640, 360), drive=play)
    check("mouse: the first click takes it and doesn't cast", seen["locked"] == (True, "ready"), seen)
    check("mouse: it looks about", seen["look"] == (True, True), seen)
    check("mouse: the wheel sets the depth", 0.8 < seen["wheel"] < 1.1 or 1.3 < seen["wheel"] < 1.6, seen)
    check("mouse: the right button strikes, here too soon", seen["early"] == ("flee", "water"), seen)
    check("mouse: the left button winds, R brings it in", seen["winds"] and seen["in"] == "ready", seen)
    check("mouse: keys move along and open the box", seen["moved"] == (1, 1) and seen["box"] == ("tackle", False), seen)
    check("mouse: Escape opens the bag", seen["bag"] == "bag", seen)


def test_gamepad_bramblecombe():
    seen = {}

    def play(view, g, p):
        game, F = g["game"], g["F"]
        yield from p.wake()
        game.begin(F.Farm(5))
        while game.state == "loading":
            yield
        farm, u = game.farm, game.me
        yield
        x, z, a = u.x, u.z, u.yaw
        yield from p.hold(30, rt=1.0)
        seen["rt"] = (u.x - x) * math.sin(a) + (u.z - z) * math.cos(a)
        a = u.yaw
        yield from p.hold(40, rt=1.0, lx=1.0)
        seen["right"] = _to_the_right(game, a)
        yield from p.hold(50, lt=1.0)
        seen["lt"] = u.v
        yield from p.tap("a")
        seen["a"] = u.on
        yield from p.tap("a")
        yield from p.tap("lb")
        seen["lb"] = game.view
        farm.bring(u, farm.fields[0])
        yield
        yield from p.tap("y")
        seen["y"] = u.hand is not None
        yield from p.tap("y")
        yield from p.tap("x")
        seen["x"] = u.towing
        yield from p.tap("start")
        seen["menu"] = game.state
        yield from p.tap("b")
        seen["shut"] = game.state

    harness.pad_run("bramblecombe_farm.py", play, frames=1500)
    check("gamepad, bramblecombe: RT drives, right is right, LT backs", seen["rt"] > 0.3 and seen["right"] > 0.05
          and seen["lt"] < 0, seen)
    check("gamepad, bramblecombe: A works, LB looks from elsewhere", seen["a"] and seen["lb"] == 1, seen)
    check("gamepad, bramblecombe: Y is a hand, X lets go", seen["y"] and not seen["x"], seen)
    check("gamepad, bramblecombe: Start opens the farm and B shuts it", seen["menu"] == "menu"
          and seen["shut"] == "play", seen)


def test_gamepad_brinehollow():
    seen = {}

    def play(view, g, p):
        game, F = g["game"], g["F"]
        yield from p.wake()
        game.begin(F.Sea(5))
        while game.state == "loading":
            yield
        sea, hall = game.sea, game.inside
        game.me = list(hall.grid.centre(hall.grid.nearest(*hall.hatch[:3], 3)))
        for _ in range(3):
            yield
        yield from p.tap("a")
        seen["off"] = game.inside is None
        m = sea.moor("reach")
        sea.x, sea.y, sea.z, game.eye = m[0] - 40, m[1] + 12, m[2], None
        a = sea.heading
        yield from p.hold(40, ly=-1.0, lx=0.8)
        seen["right"], seen["v"] = _to_the_right(game, a), sea.v
        yield from p.hold(30, rt=1.0)
        seen["rt"] = sea.vy
        yield from p.hold(50, lt=1.0)
        seen["lt"] = sea.vy
        yield from p.tap("rb")
        seen["rb"] = len(sea.contacts)
        lamps = sea.lamps
        yield from p.tap("b")
        seen["b"] = sea.lamps != lamps
        yield from p.tap("lb")
        seen["lb"] = game.view
        yield from p.tap("up")
        seen["up"] = game.auto is not None
        sea.x, sea.y, sea.z, sea.v, game.auto = m[0], m[1] + 0.5, m[2], 0.0, None
        yield
        yield from p.tap("x")
        seen["x"] = sea.at
        yield from p.tap("start")
        seen["menu"] = game.state
        yield from p.tap("b")
        seen["shut"] = game.state

    harness.pad_run("brinehollow_salvage.py", play, frames=3000)
    check("gamepad, brinehollow: A at the hatch, and the stick drives and steers right", seen["off"]
          and seen["right"] > 0.1 and seen["v"] > 0.5, seen)
    check("gamepad, brinehollow: RT goes up, LT down", seen["rt"] > 0.2 and seen["lt"] < -0.2, seen)
    check("gamepad, brinehollow: RB pings, B lamps, LB view, up goes there", seen["rb"] and seen["b"]
          and seen["lb"] == 1 and seen["up"], seen)
    check("gamepad, brinehollow: X ties up, Start opens the menu and B shuts it", seen["x"] == "reach"
          and seen["menu"] == "menu" and seen["shut"] == "play", seen)


def test_gamepad_willowmere():
    seen = {}

    def play(view, g, p):
        game = g["game"]
        yield from p.wake()
        yield from _angling(game, "lake", 0, 7.0, "spinner", "lake")
        o = game.trip
        yield
        yaw = game.yaw
        yield from p.hold(10, lx=1.0)
        seen["right"] = yaw - game.yaw
        yield from p.tap("y")
        seen["box"] = game.state
        yield from p.tap("b")
        seen["shut"] = game.state
        harness.pad(view, "down", "a")
        for _ in range(20):
            yield
        harness.pad(view, "up", "a")
        yield from p.until(lambda: o.state == "water")
        x, z = o.x, o.z
        f = _tempt(game, "bass", 2.0)
        harness.pad(view, "down", "a")                          # wound, a spinner is taken
        yield from p.until(lambda: f.state == "bite" or o.state != "water")
        seen["wound"] = math.dist((o.x, o.z), (x, z)) > 0.3
        harness.pad(view, "up", "a")
        yield from p.tap("x")
        seen["on"] = o.state
        side = o.side
        yield from p.until(lambda: o.state != "fight" or o.run > 0.5)
        side = o.side
        harness.pad(view, "axes", {"lx": 1.0 if side > 0 else -1.0})
        for _ in range(8):
            yield
        seen["lean"] = game.lean * side
        harness.pad(view, "axes")
        yield from p.tap("start")
        seen["bag"] = game.state
        yield from p.tap("b")
        seen["resumed"] = game.state

    harness.pad_run("willowmere_waters.py", play, frames=3000)
    check("gamepad: the stick looks right", 0.1 < seen["right"] < 0.6, seen)
    check("gamepad: Y opens the tackle box, B shuts it", (seen["box"], seen["shut"]) == ("tackle", "play"), seen)
    check("gamepad: A casts and winds, X strikes", seen["wound"] and seen["on"] == "fight", seen)
    check("gamepad: the stick leans the rod against its run", seen["lean"] < -0.5, seen)
    check("gamepad: Start opens the bag, B shuts it", (seen["bag"], seen["resumed"]) == ("bag", "play"), seen)


def _on_duty(game, R, kind, engine="tank", theme="vale", **duty):
    """A rested driver with every engine and line, on a duty."""
    c = R.Career(3)
    c.lines, c.engines, c.engine, c.coins = list(R.THEMES), list(R.ENGINES), engine, 300
    game.begin(c, theme)
    while game.state == "loading":
        yield
    d = dict(game.offers)[kind]
    for k, v in duty.items():
        setattr(d, k, v)
    game.start(kind, d)
    while game.state == "loading":
        yield
    game.radio.gap = 0.0


def test_tansy_vale():
    seen = {}

    def play(view, g):
        game, R = g["game"], g["R"]
        at = lambda b: ((b.rect()[0] + b.rect()[2]) / 2, (b.rect()[1] + b.rect()[3]) / 2)  # noqa: E731

        def tap(b):
            harness.touch(view, "down", *at(b))
            yield
            harness.touch(view, "up", *at(b))
            yield

        def on(limit, until=lambda: False):                     # the inspector's hands, between two pictures
            s = game.shift
            d, t = R.Driver(s), s.t
            while not s.over and s.t < t + limit and not until():
                s.step(0.05, **d.play(0.05))
            for e in s.pop_events():
                game.event(e)

        yield
        yield "title.png"
        yield from _on_duty(game, R, "local")
        s = game.shift
        fields = game.line.scenery()["fields"]                 # each half of a field: its top and its sides
        seen["farm"] = (len(fields), len(game.land.farm.items))
        yield
        yield "station.png"
        seen["look"] = (game.view, s.next_stop is not None)
        x, y0, y1 = at(game.btn["lever"])[0], game.btn["lever"].rect()[1], game.btn["lever"].rect()[3]
        harness.touch(view, "down", x, (y0 + y1) / 2)           # push the lever up
        yield
        harness.touch(view, "move", x, y0 + 30)
        for _ in range(50):
            yield
        seen["away"] = (game.lever > 0.7, s.you.v > 0.5)
        harness.touch(view, "move", x, y1 - 12)
        while s.you.v > 0:
            yield
        harness.touch(view, "up", x, y1 - 12)
        yield
        seen["stops"] = game.lever < -0.7                       # it stays where it's left
        yaw = game.yaw
        harness.touch(view, "down", 300, 200)
        yield
        harness.touch(view, "move", 200, 200)
        yield
        harness.touch(view, "up", 200, 200)
        yield
        seen["turned"] = game.yaw < yaw - 0.1
        views = [game.view]
        for _ in range(4):
            yield from tap(game.btn["view"])
            for _ in range(4):
                yield
            yield f"view_{game.view}.png"
            views.append(game.view)
        seen["views"] = views
        on(300, lambda: s.at_platform() == s.next_stop and s.next_stop != 0 and s.you.v == 0)
        yield
        game.lever = -1.0
        yield from tap(game.btn["doors"])
        seen["doors"] = s.open
        n = 0
        while s.boarding > 0:
            n += 1
            yield "boarding.png" if n == 30 else None
        yield from tap(game.btn["doors"])
        seen["called"] = (s.open, len(s.calls))
        r0, s0, _ = game.line.walk(s.you.pos, 90)[0]
        s.beasts = dict(road=r0, s=s0, gone=0.0, n=4)
        yield
        yield "beasts.png"
        yield from tap(game.btn["whistle"])
        seen["shoo"] = s.beasts is None or s.beasts["gone"] > 0
        yield from tap(game.btn["menu"])
        yield "pause.png"
        seen["pause"] = game.state
        game.state, game.helper, game.helped = "play", R.Driver(s), True
        harness.touch(view, "down", *at(game.btn["fast"]))         # the inspector drives, and time goes four times over
        t = s.t
        for _ in range(20):
            yield
        seen["fast"] = s.t - t > 2.0
        harness.touch(view, "up", *at(game.btn["fast"]))
        on(900)
        coins = game.career.coins
        while game.state != "result":
            yield
        yield
        yield "result.png"
        seen["done"] = (not s.failed, game.career.coins > coins, game.career.day,
                        "half pay" in game.result["notes"][-1])
        game.arrive()
        for tab in ("Duties", "Engines", "Lines", "Options"):
            game.tab = tab
            yield
            yield
            yield tab.lower() + ".png"

        kind, d = "sort", dict(game.offers)["sort"]             # the yard: over the points, on, off again
        game.start(kind, d)
        while game.state == "loading":
            yield
        s = game.shift
        yield
        yield "yard.png"
        seen["yard"] = game.view
        way = s.way
        yield from tap(game.btn["reverser"])
        seen["reverser"] = s.way == -way
        yield from tap(game.btn["points"])
        for _ in range(3):
            yield
        seen["points"] = any(p.set for p in s.line.points.values())
        on(200, lambda: game.behind() >= 2 and s.you.v == 0)
        yield
        n = game.behind()
        yield from tap(game.btn["more"])
        seen["count"] = game.count
        yield from tap(game.btn["uncouple"])
        seen["left"] = n - game.behind()
        game.arrive()
        game.start("sort", dict(game.offers)["sort"])
        while game.state == "loading":
            yield
        s = game.shift
        on(900)
        while game.state != "result":
            yield
        yield
        yield "sorted.png"
        seen["sorted"] = (s.order(s.line.yard["roads"][0]) == list(s.duty.want), game.result["stars"])

        seen["themes"] = {}
        for theme, kind, engine in (("shore", "express", "express"), ("canyon", "goods", "diesel"),
                                    ("fell", "free", "tank")):
            game.opt["fireman"] = theme != "fell"
            yield from _on_duty(game, R, kind, engine, theme, hour=21.5 if theme == "shore" else 12.0,
                                weather="snow" if theme == "fell" else "clear")
            s, L = game.shift, game.line
            on(20)
            yield f"{theme}.png"
            for what, where in (("tunnel", L.tunnels[0][0] + 40), ("bridge", L.bridges[0]["s0"] + 10)):
                for r in L.roads.values():                      # in the tunnel, and out on a bridge
                    if r.kind in ("main", "station") and L._to(r.s0, where) < r.length:
                        s.you.pos = (r.name, L._to(r.s0, where), 1)
                        break
                game.turn_view("cab" if what == "tunnel" else "beside")
                for _ in range(3):
                    yield
                yield f"{theme}_{what}.png"
                if what == "tunnel":
                    seen["themes"][theme] = game.dark < 0.4
        s.fire = 0.4
        yield from tap(game.btn["coal"])
        seen["coal"] = 0.45 < s.fire < 0.6
        game.arrive()
        yield
        seen["saved"] = game.slot.head()["label"]

    r = _pictures("tansy_vale_railway.py", play, "tansy", frames=6000)
    check("tansy: it starts beside the train with a stop to make", seen["look"] == ("beside", True), seen)
    check("tansy: fields beside the line", seen["farm"][0] > 3 and seen["farm"][1] == 4 * seen["farm"][0], seen)
    check("tansy: the lever pulls away and stops", seen["away"] == (True, True) and seen["stops"], seen)
    check("tansy: a drag looks about", seen["turned"], seen)
    check("tansy: the four views", seen["views"] == ["beside", "lineside", "above", "cab", "beside"], seen)
    check("tansy: doors open, people board, doors shut", seen["doors"] and seen["called"] == (False, 1), seen)
    check("tansy: a whistle clears the line", seen["shoo"], seen)
    check("tansy: the menu, and time passing faster", seen["pause"] == "pause" and seen["fast"], seen)
    check("tansy: a duty done, for half pay with the inspector", seen["done"] == (True, True, 2, True), seen)
    check("tansy: the yard is seen from above", seen["yard"] == "above", seen)
    check("tansy: reverser and points", seen["reverser"] and seen["points"], seen)
    check("tansy: leaves as many wagons as it's told", seen["count"] == 2 and seen["left"] == 2, seen)
    check("tansy: the yard sorted", seen["sorted"][0] and seen["sorted"][1] >= 2, seen)
    check("tansy: three more lines, with dark tunnels", seen["themes"] == dict(
        shore=True, canyon=True, fell=True), seen)
    check("tansy: a shovelful of coal", seen["coal"], seen)
    check("tansy: the save says how it's going", seen["saved"].startswith("day 1, 300 coins"), seen)
    check("tansy ran", r.frames > 200)

    def again(view, g):
        game = g["game"]
        yield
        d = game.slot.read()
        game.begin(g["R"].Career.from_dict(d["career"]), d["theme"])
        while game.state == "loading":
            yield
        seen["again"] = (game.state, game.line.theme, len(game.career.engines))

    harness.run("tansy_vale_railway.py", frames=400, size=(480, 270), drive=again, keep_saves=True)
    check("tansy: goes on from the save", seen["again"] == ("board", "fell", 4), seen)


def test_tansy_upright():
    """A phone held upright has its own places for the buttons, and none of them overlap."""
    seen = {}

    def play(view, g):
        game = g["game"]
        yield
        yield from _on_duty(game, g["R"], "goods")
        yield
        yield "goods.png"
        boxes = [b.rect() for b in game.btn.values()]
        seen["apart"] = all(a[2] <= b[0] + 1 or b[2] <= a[0] + 1 or a[3] <= b[1] + 1 or b[3] <= a[1] + 1
                            for i, a in enumerate(boxes) for b in boxes[:i])
        seen["small"] = min(min(b[2] - b[0], b[3] - b[1]) for b in boxes)

    _pictures("tansy_vale_railway.py", play, "tansy_tall", frames=400, size=(400, 760))
    check("tansy: upright, the buttons keep apart", seen["apart"] and seen["small"] >= 50, seen)


def test_mouse_tansy():
    seen = {}

    def play(view, g):
        game, ctl = g["game"], g["ctl"]
        yield
        ctl.set_mode("mouse", save_it=False)
        yield from _on_duty(game, g["R"], "free", "diesel")
        s = game.shift
        yield
        harness.key(view, "w", "down")
        while game.lever < 0.6 or s.you.v < 0.4:
            yield
        harness.key(view, "w", "up")
        yield
        kept = game.lever
        for _ in range(20):
            yield
        seen["power"] = (kept > 0.5, game.lever == kept, s.you.v > 0.3)
        harness.key(view, "s", "down")
        while game.lever > 0:
            yield
        for _ in range(8):
            yield
        seen["catch"] = game.lever                              # it catches in the middle until it's let go
        harness.key(view, "s", "up")
        yield
        harness.key(view, "s", "down")
        while s.you.v > 0 or game.lever > -0.3:
            yield
        harness.key(view, "s", "up")
        yield
        seen["brake"] = game.lever < -0.2
        way = s.way
        harness.key(view, "r")
        yield
        yield
        seen["back"] = s.way == -way
        n = game.behind()
        harness.key(view, "2")
        yield
        yield
        harness.key(view, "u")
        yield
        yield
        seen["left"] = (n, n - game.behind())
        m = lambda a, **kw: harness.mouse(view, a, **kw)  # noqa: E731
        m("press", x=300, y=150, b=1)
        yield
        m("release", x=300, y=150, b=1)
        yield
        yield
        yaw, far = game.yaw, game.far
        m("motion", dx=60.0, dy=0.0)
        yield
        yield
        m("wheel", d=1)
        yield
        yield
        seen["look"] = (ctl.locked, abs(game.yaw - yaw) > 0.05, game.far < far)
        harness.key(view, "c")
        yield
        yield
        seen["view"] = game.view
        for _ in range(2):                                      # (the first may only free the mouse)
            if game.state == "play":
                harness.key(view, "Escape")
                yield
                yield
        seen["menu"] = game.state

    harness.run("tansy_vale_railway.py", frames=2500, size=(640, 360), drive=play)
    check("mouse: W gives power, and it stays", seen["power"] == (True, True, True), seen)
    check("mouse: S comes back to the middle, then brakes", seen["catch"] == 0 and seen["brake"], seen)
    check("mouse: R reverses at a stand", seen["back"], seen)
    check("mouse: 2 and U leave two behind", seen["left"] == (2, 2), seen)
    check("mouse: it looks about and the wheel comes nearer", seen["look"] == (True, True, True), seen)
    check("mouse: C changes the view, Escape opens the menu", (seen["view"], seen["menu"]) == ("lineside", "pause"),
          seen)


def _off_to(game, W, kind, theme="moor", chassis="raptor", rank=2):
    """A company on its feet, straight into one contract (every other yield is a frame)."""
    co = W.Company(7)
    co.best["shakedown"], co.wins, co.money, co.renown = 3, 1, 40000, 20
    co.garage[0] = W.new_mech(chassis)
    game.begin(co)
    while game.state == "loading":
        yield
    game.take(co._job(kind, theme, rank, random.Random(5)))
    while game.state == "loading":
        yield
    yield
    game.fade = 0.0


def test_brackmoor():
    """The mech company, by touch: a first job, on foot and back, then each country and kind of work."""
    seen = {}

    def play(view, g):
        game, W = g["game"], g["W"]
        at = lambda b: ((b.rect()[0] + b.rect()[2]) / 2, (b.rect()[1] + b.rect()[3]) / 2)  # noqa: E731

        def tap(b, frames=1):
            harness.touch(view, "down", *at(b))
            for _ in range(frames):
                yield
            harness.touch(view, "up", *at(b))
            yield

        def on(limit, until=lambda: False):                     # somebody else at the controls, between two pictures
            b = game.fight
            pilot, t = W.Autopilot(b), b.t
            while not b.over and b.t < t + limit and not until():
                b.step(0.05, **pilot.drive(0.05))
                for e in b.pop_events():
                    game.event(e)
                game.land.step(0.05)
                game.fx.step(0.05)

        yield
        yield "title.png"
        game.begin(W.Company(7))
        while game.state == "loading":
            yield
        yield
        game.fade = 0.0
        yield
        yield "hangar.png"
        seen["first"] = [j["kind"] for j in game.jobs]
        game.take(game.jobs[0])
        while game.state == "loading":
            yield
        b, me = game.fight, game.fight.mech
        yield
        yield "down.png"
        x0, y0, x1, y1 = g["stick"].rect()
        x, y, start = (x0 + x1) / 2, (y0 + y1) / 2, (me.x, me.z)
        harness.touch(view, "down", x, y)
        yield
        harness.touch(view, "move", x, y - 60)
        for _ in range(40):
            yield
        ahead = W.ahead(game.yaw, 0.0)
        seen["walks"] = (me.x - start[0]) * ahead[0] + (me.z - start[1]) * ahead[2] > 4
        harness.touch(view, "up", x, y - 60)
        yaw, pitch = game.yaw, game.pitch
        harness.touch(view, "down", 480, 130)
        yield
        harness.touch(view, "move", 560, 90)
        yield
        harness.touch(view, "up", 560, 90)
        yield
        seen["looks"] = (game.yaw < yaw - 0.1, game.pitch > pitch + 0.05)   # to the right, and up
        right = me.guns["right"]
        shots, yaw = right.ammo, game.yaw
        x, y = at(g["right_btn"])
        harness.touch(view, "down", x, y)
        for _ in range(20):
            yield
        harness.touch(view, "move", x - 60, y)                  # the thumb on the trigger goes on looking
        yield
        yield
        harness.touch(view, "up", x - 60, y)
        yield
        seen["fires"] = (right.ammo < shots, game.yaw > yaw + 0.05)
        yield from tap(g["view_btn"])
        for _ in range(4):
            yield
        yield "cockpit.png"
        seen["cab"] = game.opt["view"]
        yield from tap(g["view_btn"])
        while abs(me.v) > 1:
            yield
        yield from tap(g["use_btn"], 60)                        # down the ladder, and up again
        seen["out"] = b.you is b.pilot and b.pilot is not None
        yield
        yield "foot.png"
        yield from tap(g["use_btn"], 60)
        seen["in"] = b.you is me and b.pilot is None
        me.heat = 60.0
        yield from tap(g["cool_btn"])
        yield
        seen["cool"] = (me.heat < 40, b.flushes)
        yield from tap(g["menu_btn"])
        yield "pause.png"
        seen["pause"] = game.state
        game.state = "play"
        money = game.co.money
        on(400)
        while game.state != "result":
            yield
        yield
        yield "result.png"
        seen["done"] = (game.result["won"], game.co.money > money, g["BADGES"].has("first"))
        game.loader, game.then, game.state = g["procgen"].Loader(game.open_up()), game.home, "loading"
        while game.state != "hangar":
            yield
        seen["jobs"] = len(game.jobs)
        game.co.money = 30000
        game.co.buy("assault")
        game.co.get_suit("scout")
        for tab in ("Contracts", "Mech", "Market", "Crew", "Options"):
            game.tab = tab
            yield
            yield
            yield tab.lower() + ".png"

        yield from _off_to(game, W, "raid", chassis="striker")
        b = game.fight
        stood = dict(game.land.sites)
        on(300, lambda: sum(q.down for q in b.field.boxes) >= 2)
        for _ in range(4):
            yield
        yield "raid.png"
        seen["rubble"] = any(game.land.sites[s] is not q for s, q in stood.items())
        k = next(k for k, t in enumerate(b.field.trees) if t["up"])
        b.field.trees[k]["up"] = False
        game.event(("tree", k, 0.5))
        for _ in range(60):
            yield
        seen["tree"] = b.field.trees[k]["lies"] is not None and not game.land.falling

        for u in b.units:
            u.dead = u.dead or u.side == 1
        q = b._foe_mech("strider", b.you.x + 30, b.you.z)
        if b.pilot is None:
            b._climb_out()
        q.shut = 60.0                                           # cooked, and yours if you're quick
        b.pilot.x, b.pilot.z = q.x + q.r + 1.0, q.z
        b.pilot.y = b.field.ground(b.pilot.x, b.pilot.z)
        yield
        seen["prompt"] = (b.hand() or ("",))[0]
        yield from tap(g["use_btn"], 60)
        seen["took"] = (b.you is q, g["BADGES"].has("took"))
        yield
        yield "taken.png"

        yield from _off_to(game, W, "breach", "canyon", "assault")
        b = game.fight
        yield "field.png"
        seen["field"] = game.field_.up
        b._climb_out()
        game.opt["view"] = "cab"
        yield
        yield
        yield "helmet.png"
        game.opt["view"] = "behind"
        for q in b.goals:                                       # both switches, thrown
            q.got = 1.0
        while game.field_.up:
            yield
        seen["open"] = not b.shell.guarded
        b.hurt(b.mech, 9999.0, "torso")                         # and what losing a mech looks like
        for _ in range(12):
            yield
        yield "lost.png"
        seen["lost"] = b.mech.dead
        yield from _off_to(game, W, "hold", "fell", "bombard")
        on(45)
        yield
        yield "hold.png"
        yield from _off_to(game, W, "hunt", "ash", "crawler")
        on(30)
        yield
        yield "hunt.png"
        yield from _off_to(game, W, "convoy", "moor", "strider")
        on(20)
        yield
        yield "convoy.png"
        game.opt["view"] = "cab"
        game.fight.finish(False, "The lorries are gone.")
        while game.state != "result":
            yield
        seen["failed"] = (game.result["won"], game.result["stars"])
        yield
        seen["saved"] = game.slot.head()["label"]

    r = _pictures("brackmoor_company.py", play, "brackmoor", frames=6000)
    check("brackmoor: the first job is a shakedown", seen["first"] == ["shakedown"], seen)
    check("brackmoor: the stick walks", seen["walks"], seen)
    check("brackmoor: a drag looks right and up", seen["looks"] == (True, True), seen)
    check("brackmoor: a trigger fires, and its thumb goes on looking", seen["fires"] == (True, True), seen)
    check("brackmoor: the cockpit", seen["cab"] == "cab", seen)
    check("brackmoor: out on foot, and in again", seen["out"] and seen["in"], seen)
    check("brackmoor: coolant", seen["cool"] == (True, 2), seen)
    check("brackmoor: the menu", seen["pause"] == "pause", seen)
    check("brackmoor: a job done and paid for", seen["done"] == (True, True, True) and seen["jobs"] == 3, seen)
    check("brackmoor: buildings come down, and trees", seen["rubble"] and seen["tree"], seen)
    check("brackmoor: takes one of theirs", seen["prompt"] == "take" and seen["took"] == (True, True), seen)
    check("brackmoor: the field comes down", seen["field"] and seen["open"], seen)
    check("brackmoor: a mech can be lost, and a job", seen["lost"] and seen["failed"] == (False, 0), seen)
    check("brackmoor: the save says how it's going", "rank" in seen["saved"] and "crowns" in seen["saved"], seen)
    check("brackmoor ran", r.frames > 200)

    def again(view, g):
        game = g["game"]
        yield
        game.begin(g["W"].Company.from_dict(game.slot.read()["company"]))
        while game.state == "loading":
            yield
        yield
        seen["again"] = (game.state, game.co.week, game.co.mech["chassis"])

    harness.run("brackmoor_company.py", frames=400, size=(480, 270), drive=again, keep_saves=True)
    check("brackmoor: goes on from the save", seen["again"][0] == "hangar" and seen["again"][2] == "strider", seen)


def test_brackmoor_weapons():
    """Changing a weapon in the hangar, by touch: each drop-down opens, and choosing in it fits what's chosen."""
    seen, rects = {}, {}

    def play(view, g):
        game, W, im = g["game"], g["W"], g["imgui"]
        real = im.begin_combo, im.selectable

        def spy(kind, make):
            def go(label, *a, **kw):
                out = make(label, *a, **kw)
                lo, hi = im.get_item_rect_min(), im.get_item_rect_max()
                rects[kind, label.split("##")[1]] = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2)
                return out
            return go

        def tap(at):
            harness.touch(view, "down", *at)
            yield
            harness.touch(view, "up", *at)
            for _ in range(3):
                yield
        game.begin(W.Company(7))
        while game.state != "hangar":
            yield
        game.co.money = 500000
        game.fade, game.tab = 0.0, "Mech"
        im.selectable = spy("choice", real[1])
        try:
            for slot in ("right", "left", "back"):
                shown = {}

                def combo(label, *a, shown=shown):
                    shown[label.split("##")[1]] = im.get_cursor_screen_pos()
                    return real[0](label, *a)
                im.begin_combo = combo
                while slot not in shown:
                    yield
                rects.clear()
                x, y = shown[slot]
                yield from tap((x + 40, y + 12))
                if slot == "right":
                    yield "weapons.png"
                was = game.co.mech[slot]
                may = [n for k, n in rects if k == "choice" and n != "none" and game.co.can_fit(slot, n) == ""]
                seen[slot, "open"] = sum(k == "choice" for k, n in rects)
                if may:                                         # (the lightest, to leave room for the next)
                    pick = min(may, key=lambda n: (W.BACKS if slot == "back" else W.WEAPONS)[n]["tons"])
                    yield from tap(rects["choice", pick])
                    seen[slot, "fitted"] = game.co.mech[slot] == pick != was
        finally:
            im.begin_combo, im.selectable = real
        yield

    _pictures("brackmoor_company.py", play, "brackmoor", 900)
    for slot in ("right", "left", "back"):
        check(f"brackmoor: the {slot} weapons drop down", seen.get((slot, "open"), 0) > 2, seen)
        check(f"brackmoor: another {slot} weapon is fitted", seen.get((slot, "fitted")), seen)


def _golf_unseen(game):
    """Golf without drawing the course, which is most of the time a test takes. Undone by what it returns."""
    real = game.draw_world
    game.draw_world = lambda f, dt: None

    def seen():
        game.draw_world = real
        game.eye, game.at = game.behind()
    return seen


def _golf_bot(g, seen, shots):
    """Plays whatever is this program's to play in Larkmoor Links, and goes on after each card, until the end."""
    game = g["game"]
    while game.state != "end":
        r = game.round
        if os.environ.get("ANDOPY_TEST_VERBOSE") and (game.state, r and r.shots) != seen.get("at"):
            seen["at"] = game.state, r and r.shots
            print(f"{time.monotonic() % 1000:.1f}", *seen["at"], r and (r.k, r.turn, r.state, round(r.t, 1)),
                  file=sys.stderr, flush=True)
        if game.state == "card" and game.room.hosting:
            game.next_hole()
        elif game.state == "intro":
            game.fly_t = 99.0
        elif game.state == "aim" and game.company.mine(r.turn) and game.meter is None:
            if r.shots not in shots:
                shots[r.shots] = _done(g["G"].think(r))
            q = shots[r.shots]
            game.club, game.aim = q["club"], q["aim"]
            game.swing(q["power"], q.get("error", 0.0) if not r.mini else 0.0, q["aim"])
        elif game.state == "lobby" and "in" in seen:
            seen["thrown out"] = game.lobby.error or "?"
            return
        time.sleep(0.001)
        yield


def _done(steps):
    """What a generator returns."""
    while True:
        try:
            next(steps)
        except StopIteration as e:
            return e.value


def golf_guest(k, address):
    """The other end of test_golf_room, in a program of its own: joins, plays, and prints the card."""
    net, seen = _online(int(k)), {}
    net._settings["name"] = "Ada"

    def play(view, g):
        game = g["game"]
        game.lobby.open(net.join("larkmoor/1", "Ada", address))
        game.state = "lobby"
        yield from _until(lambda: game.round is not None and game.state in ("intro", "aim"), 60)
        seen["in"] = True
        _golf_unseen(game)
        yield from _golf_bot(g, seen, {})
        seen["card"] = [q.scores for q in game.round.players]
        yield
        game.leave_room()

    harness.run("larkmoor_links.py", frames=60000, size=(480, 270), drive=play)
    print(json.dumps(seen))


def _golf_room(kind, theme, holes, k, name):
    """A round between two programs and a computer: both ends have the same card."""
    import subprocess
    net, seen = _online(k), {}
    other = []

    def play(view, g):
        game = g["game"]
        game.state = "lobby"
        yield
        game.lobby.open(net.host("larkmoor/1", "Wren", seats=4))
        yield from _until(lambda: game.room.state == "open")
        env = dict(os.environ, ANDOPY_SAVES=os.path.join(SHOTS, f"saves{k}"))
        other.append(subprocess.Popen(
            [sys.executable, os.path.abspath(__file__), "golf_guest", str(k), _here(game.room)], env=env,
            stdout=subprocess.PIPE, stderr=open(os.path.join(SHOTS, f"golf_guest{k}.log"), "w"), text=True))
        yield from _until(lambda: len(game.room.people) == 2, 60)
        game.kind, game.theme, game.holes, game.seed = kind, theme, holes, 7
        game.computers, game.skill = 1, "steady"
        yield f"{name}_lobby.png"
        undo = _press(g["imgui"], "Start")
        yield
        undo()
        seen["players"] = [q.name for q in game.round.players][:2]
        yield from _until(lambda: game.state in ("intro", "aim"), 60)
        show, shown = _golf_unseen(game), 0
        for _ in _golf_bot(g, seen, {}):
            if game.state == "moving" and game.round.turn == 1 and shown < 9:
                shown += 1
                if shown == 1:
                    show()
                if shown == 9:
                    yield f"{name}_theirs.png"
                    _golf_unseen(game)
            yield
        seen["card"] = [q.scores for q in game.round.players]
        yield
        yield f"{name}_end.png"
        yield from _until(lambda: len(game.room.people) == 1, 30)

    _pictures("larkmoor_links.py", play, "golf_room", 60000)
    try:
        out, _ = other[0].communicate(timeout=60)
    finally:
        other[0].kill()
    theirs = json.loads(out.strip().splitlines()[-1]) if out.strip() else {"error": "see its log"}
    check(f"golf room {kind}: who's playing", seen.get("players") == ["Wren", "Ada"], seen)
    check(f"golf room {kind}: played to the end", len(seen.get("card", [[]])[0]) == holes, seen)
    check(f"golf room {kind}: the same card at both ends", theirs.get("card") == seen.get("card"), (seen, theirs))


def test_golf_room():
    """Larkmoor Links with friends: three holes of golf between two programs, and a computer."""
    _golf_room("golf", "links", 3, 3, "golf")


def test_golf_room_mini():
    """The same at minigolf, windmills and all."""
    _golf_room("minigolf", "parkland", 9, 4, "mini")


def test_golf_room_trouble():
    """What can go wrong in a shared round: shots out of turn and nonsense, a ball nobody says the end of, a player
    who drops out and comes back, and one who leaves."""
    net, seen = _online(5), {}
    friends = []

    def play(view, g):
        game = g["game"]
        game.lobby.open(net.host("larkmoor/1", "Wren", seats=4))
        game.state = "lobby"
        yield from _until(lambda: game.room.state == "open")
        for name in ("Ada", "Bo"):
            friends.append(_Friend(net.join("larkmoor/1", name, _here(game.room))))
            yield from _until(lambda: len(game.room.people) == len(friends) + 1)
        ada, bo = friends
        game.kind, game.holes, game.seed = "minigolf", 9, 7
        game.company.begin(0, "steady")
        yield from _until(lambda: game.state == "aim", 60)
        r, show = game.round, _golf_unseen(game)
        yield from _until(lambda: bo.hears(lambda q: "round" in q))
        seen["sent"] = g["sent_round"](bo.hears(lambda q: "round" in q)["round"]).save() == r.save()
        for bad in ({"shot": ["putter", 1, 0, 0, 0], "n": 0}, {"fell": ["holed", 0, 1], "n": 1}, {"next": 0},
                    {"round": 5}, {"lobby": True}, {"own": [1], "players": ["x"], "skills": [None]}, [], 4):
            ada.room.send(bad)
        yield from _until(lambda: False, 0.4)
        seen["out of turn"] = r is game.round and r.shots == 0 and game.state == "aim" and r.k == 0
        while r.turn == 0:                                      # Wren gives up on this one
            if game.state == "aim":
                game.swing(0.03, 0.0, 3.0)
            yield
        yield from _until(lambda: game.state == "aim")
        n = r.shots
        for bad in (["driver", 0.5, 0, 0, 0], ["putter", 9, 0, 0, 0], ["putter", 0.5, "x", 0, 0], ["putter"], 3, None):
            ada.room.send({"shot": bad, "n": n})
        bo.room.send({"shot": ["putter", 0.5, 0, 0, 1], "n": n})
        yield from _until(lambda: False, 0.4)
        seen["bad shots"] = r.shots == n and game.state == "aim"
        ada.room.send({"aim": [0.4, "putter", r.t], "n": n}, key="aim")
        yield from _until(lambda: abs(game.aim - 0.4) < 0.01)
        seen["aim"] = abs(game.aim - 0.4) < 0.01
        ada.room.send({"shot": ["putter", 0.1, 0.0, 0.0, r.t], "n": n})
        yield from _until(lambda: r.state == "held")
        x = r.ball.x + 0.1
        ada.room.send({"fell": ["rest", x, r.ball.z], "n": n + 1})
        yield from _until(lambda: game.state == "aim")
        seen["fell"] = r.balls[1].x == x and r.shots == n + 1 and r.strokes[1] == 1
        ada.room.send({"shot": ["putter", 0.1, 0.0, 0.0, r.t], "n": n + 1})     # and says no more
        yield from _until(lambda: game.state == "moving")
        yield from _until(lambda: game.state == "aim")
        seen["silence"] = r.shots == n + 2 and r.strokes[1] == 2
        got = len(ada.got)
        yield from _until(lambda: ada.hears(lambda q: "round" in q and q["round"]["shots"] == n + 2))
        seen["put right"] = any("round" in q for q in ada.got[got:]) or got
        ada.room.close(0.2)
        yield from _until(lambda: len(game.room.people) == 2)
        yield
        seen["stand in"] = r.players[1].skill == "steady" and game.company.own == [0, -1, 2]
        yield from _until(lambda: r.turn == 2 and game.state == "aim", 60)
        seen["computer"] = r.done[1] and r.turn == 2
        show()
        yield
        yield "trouble.png"
        game.asked = True
        yield
        yield "asked.png"
        game.leave_room()
        yield from _until(lambda: bo.hears(lambda q: "lobby" in q))
        seen["lobby"] = game.state == "lobby" and not game.asked
        game.lobby.leave()
        yield

    _pictures("larkmoor_links.py", play, "golf_room", 40000)
    for q in friends:
        q.room.close(0)
    for name in ("sent", "out of turn", "bad shots", "aim", "fell", "silence", "put right", "stand in", "computer",
                 "lobby"):
        check(f"golf room: {name}", seen.get(name), seen)


def test_racing_headset():
    """A race in a headset: the player's hands take the wheel and turn it, the triggers are the pedals, and out of the
    cockpit it's all as it was."""
    from andopy_gui import holds, vr
    seen = {}

    def play(view, g):
        head = vr.Pretend(size=(480, 480))
        s = vr.start(view, head, samples=1)
        s.world.want = True
        game = g["game"]
        try:
            yield
            game.style, game.laps, game.rivals = "kart", 1, 1
            game.start(seed=2)
            yield from _until(lambda: game.state == "intro", 60)
            yield
            game.intro.skip()
            yield from _until(lambda: game.state == "countdown")
            game.view, game.assist = g["VIEWS"].index("cockpit"), False
            game.count_t, game.go_at = 6.0, 6.0
            for _ in range(4):
                yield
            me, cab = game.player, game.cab
            wheel = cab._holds["wheel"]
            seen["seat"] = game.state, s.world.kind, s.world.on, s.world.hands

            def at(side, a, r=1.0):
                """A hand on the rim, at an angle: 0 to the left, a quarter turn over the top."""
                p = wheel.at @ np.array([math.cos(a) * wheel.r * r, math.sin(a) * wheel.r * r, 0.0, 1.0])
                head.grip[side] = head.aim[side] = vr.Pose(holds.FLIP[:3, :3] @ p[:3], np.eye(3))
            at(0, 0.0)
            at(1, math.pi)
            yield
            at(0, 0.5)
            yield
            yield
            seen["bumped"] = me.steer, wheel.angle
            at(0, 0.0)
            yield
            head.squeeze[:], head.trigger[:] = [1.0, 1.0], [0.0, 1.0]
            yield
            yield
            seen["held"] = sorted(wheel.hands), [h.at is not None for h in s.hands], game.view, me.throttle
            for k in range(12):
                at(0, 0.06 * k)
                at(1, math.pi + 0.06 * k)
                yield
            yield
            seen["right"] = me.steer, wheel.angle, me.speed
            wide = np.linalg.norm(s.hands[0].at[:3, 3] - s.hands[0].grip.p)
            seen["on"] = wide
            yield "headset_drive"
            head.squeeze[0] = 0.0                       # one hand's enough, and lets the other one move up
            at(0, 0.0)
            yield
            seen["one"] = sorted(wheel.hands), wheel.angle
            for k in range(40):
                at(1, math.pi + 0.66 - 0.08 * k)
                yield
            seen["end"] = me.steer, wheel.angle
            for k in range(4):                          # (it slipped: turned back, it comes at once)
                at(1, math.pi + 0.66 - 0.08 * 39 + 0.08 * k)
                yield
            yield
            seen["back"] = wheel.angle
            head.buttons[1] = {"stick"}                 # a thumb on the handbrake
            yield
            yield
            seen["hand"] = me.hand
            head.buttons[1] = set()
            yield
            yield
            seen["hand off"] = me.hand
            head.squeeze[1], head.trigger[:] = 0.0, [1.0, 0.0]
            for _ in range(14):
                yield
            seen["let go"] = me.steer, wheel.angle, me.brake, game.view
            game.view = 0
            game.cab.leave(game.cam)
            yield
            yield
            seen["behind"] = s.holds is None, s.world.kind, s.world.hands
        finally:
            vr.stop(view)
    _pictures("apexridge_racing.py", play, "racing", 1200, size=(640, 480))
    check("racing, headset: a stick pressed in is the handbrake", (seen["hand"], seen["hand off"]) == (1.0, 0.0), seen)
    check("headset racing: in the driver's seat", seen["seat"] == ("race", "riding", True, True), seen)
    check("headset racing: a wheel that isn't gripped stays", seen["bumped"] == (0.0, 0.0), seen)
    check("headset racing: both hands on it, and the trigger's the gas", seen["held"][:2] == ([0, 1], [True, True]) and
          seen["held"][3] > 0.9, seen)
    check("headset racing: turned right, the car steers right", abs(seen["right"][1] - 0.66) < 0.02 and
          abs(seen["right"][0] - 0.66 / 1.2) < 0.01 and seen["right"][2] > 1, seen)
    check("headset racing: the hands are drawn on the rim", seen["on"] < 0.01, seen)
    check("headset racing: one hand has it", seen["one"][0] == [1] and abs(seen["one"][1] - 0.66) < 0.02, seen)
    check("headset racing: hard left, to its end, and back from there", seen["end"][0] == -1.0 and
          seen["back"] > seen["end"][1] + 0.15, seen)
    check("headset racing: let go, it straightens, and the other trigger brakes", abs(seen["let go"][1]) < 1e-6 and
          abs(seen["let go"][0]) < 0.05 and seen["let go"][2] > 0.9, seen)
    check("headset racing: from behind there's no wheel", seen["behind"][0] and seen["behind"][1] == "outside", seen)


def test_racing_two():
    """Two at one screen: a gamepad each, then the keyboard's two sides, then a thumb each on an upright phone."""
    seen = {}

    def play(view, g):
        game = g["game"]
        harness.pad(view, "gone")                               # whatever an earlier run left connected
        yield
        game.two, game.style, game.laps, game.rivals = True, "kart", 1, 1
        game.start(seed=2)
        yield from _until(lambda: game.state == "intro", 60)
        yield
        game.intro.skip()
        yield from _until(lambda: game.state == "countdown")
        game.count_t, game.go_at = 6.0, 6.0
        yield
        a, b = game.mine
        seen["two"] = game.state == "race" and [r.name for r in game.mine] == ["Player 1", "Player 2"]
        wide = game.frame.width > game.frame.height
        if wide:
            harness.pad(view, "axes", {"rt": 1.0, "lx": 0.9}, dev=1)
            harness.pad(view, "axes", {"rt": 0.5}, dev=2)
            for _ in range(20):
                yield
            seen["pads"] = a.speed > b.speed > 1 and a.steer > 0.5 and b.steer == 0
            harness.pad(view, "down", "y", dev=2)
            yield
            yield
            harness.pad(view, "up", "y", dev=2)
            yield
            seen["view"] = (game.view, game.seats[1]["view"])
            yield "two.png"
            harness.pad(view, "down", "start", dev=2)
            yield
            yield
            seen["pause"] = game.state == "paused"
            harness.pad(view, "gone", dev=1)
            harness.pad(view, "gone", dev=2)
            yield
            game.state = "race"
            yield
            harness.key(view, "Up", "down")
            harness.key(view, "s", "down")
            harness.key(view, "a", "down")
            yield
            yield
            seen["keys"] = a.throttle == 1 and a.brake == 0 and b.brake == 1 and b.steer < 0 and a.steer >= 0
            for k in ("Up", "s", "a"):
                harness.key(view, k, "up")
        else:
            for _ in range(5):
                yield
            seen["gas"] = a.throttle == b.throttle == 1
            both = g["halves"][False]
            mid = lambda q: ((q.rect()[0] + q.rect()[2]) / 2, (q.rect()[1] + q.rect()[3]) / 2)  # noqa: E731
            harness.touch(view, "down", *mid(both[0][1]), 1)
            harness.touch(view, "down", *mid(both[1][2]), 2)
            for _ in range(5):
                yield
            seen["thumbs"] = a.steer > 0 and a.brake == 0 and b.brake == 1 and b.steer == 0
            harness.touch(view, "down", *mid(both[0][3]), 3)
            for _ in range(3):
                yield
            hands = []
            for game.seat in (1, 0):
                hands.append(game.handbrake())
            seen["drift"] = hands
            harness.touch(view, "up", *mid(both[0][3]), 3)
            yield "two_tall.png"
            harness.touch(view, "up", *mid(both[0][1]), 1)
            harness.touch(view, "up", *mid(both[1][2]), 2)
        yield
        game.controls = lambda dt: game.helper.drive()
        game.draw_worlds = lambda f, dt: None
        for _ in range(6000):
            if game.state == "results":
                break
            yield
        seen["home"] = game.state == "results" and all(r.finished for r in game.mine) and game.seat == 0
        game.leave()
        game.two = False
        yield
        seen["after"] = g["gas_btn"].enabled and not both[0][0].enabled if not wide else True

    _pictures("apexridge_racing.py", play, "racing", 7000)
    check("racing: two cars at one screen", seen.pop("two", False), seen)
    check("racing: the second player's own view", seen.pop("view", None) == (0, 1), seen)
    for name in ("pads", "pause", "keys", "home"):
        check(f"racing for two: {name}", seen.get(name), seen)
    _pictures("apexridge_racing.py", play, "racing", 7000, size=(400, 760))
    for name in ("gas", "thumbs", "home", "after"):
        check(f"racing for two, upright: {name}", seen.get(name), seen)
    check("two racers: DRIFT is the handbrake of whoever taps it", seen.get("drift") == [False, True], seen)


def _race_bot(g, seen):
    """Drives this program's car to the flag, and waits for everybody else's."""
    game = g["game"]
    game.controls = lambda dt: game.helper.drive()
    game.assist = False
    yield from _until(lambda: game.state == "race", 90)
    yield from _until(lambda: game.race.over and all(r.finished for r in game.racers), 170)
    r = game.race
    seen["order"] = [q.name for q in r.standings()]
    seen["times"] = {q.name: round(q.finished or 0, 2) for q in game.racers}


def race_guest(k, address):
    """The other end of test_racing_room, in a program of its own."""
    net, seen = _online(int(k)), {}

    def play(view, g):
        game = g["game"]
        game.paint, game.number = 2, 8
        game.lobby.open(net.join("apexridge/1", "Ada", address))
        game.state = "lobby"
        yield from _until(lambda: game.state in ("intro", "countdown"), 90)
        game.draw_worlds = lambda f, dt: None
        yield from _race_bot(g, seen)
        seen["car"] = [(q["paint"], q["number"]) for q in game.field if q["name"] == "Ada"]
        yield from _until(lambda: False, 1.0)
        game.leave()
        yield

    harness.run("apexridge_racing.py", frames=90000, size=(480, 270), drive=play)
    print(json.dumps(seen))


def test_racing_room():
    """A race between two programs with a computer's car in it: both ends see the same order and times."""
    import subprocess
    net, seen, other = _online(6), {}, []

    def play(view, g):
        game = g["game"]
        game.state = "lobby"
        yield
        game.lobby.open(net.host("apexridge/1", "Wren", seats=6))
        yield from _until(lambda: game.room.state == "open")
        env = dict(os.environ, ANDOPY_SAVES=os.path.join(SHOTS, "saves6"))
        with open(os.path.join(SHOTS, "race_guest.log"), "w") as log:
            other.append(subprocess.Popen([sys.executable, os.path.abspath(__file__), "race_guest", "6",
                                           _here(game.room)], env=env, stdout=subprocess.PIPE, stderr=log, text=True))
        yield from _until(lambda: 1 in game.paddock.liveries, 60)
        game.style, game.laps, game.rivals, game.seed = "kart", 1, 1, 2
        yield "room_lobby.png"
        undo = _press(g["imgui"], "Start")
        yield
        undo()
        yield from _until(lambda: game.state == "countdown", 90)
        yield "room_lights.png"
        yield from _until(lambda: game.state == "race", 90)
        yield from _until(lambda: game.race.time > 3)
        ada = next(r for r in game.racers if r.name == "Ada")
        seen["moves"] = ada.far and ada.speed > 3 and not ada.lost
        yield "room.png"
        game.draw_worlds = lambda f, dt: None
        yield from _race_bot(g, seen)
        yield from _until(lambda: game.state == "results", 40)
        yield "room_results.png"
        yield from _until(lambda: len(game.room.people) == 1, 30)

    _pictures("apexridge_racing.py", play, "racing", 90000)
    try:
        out, _ = other[0].communicate(timeout=60)
    finally:
        other[0].kill()
    theirs = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
    check("racing room: the other car moves here", seen.get("moves"), seen)
    check("racing room: everybody's home", len(seen.get("order", [])) == 3, seen)
    check("racing room: the same order at both ends", theirs.get("order") == seen.get("order"), (seen, theirs))
    check("racing room: the same times", all(abs(t - theirs.get("times", {}).get(n, -9)) < 0.05
                                             for n, t in seen.get("times", {"": 0}).items()), (seen, theirs))
    check("racing room: Ada's own colours", theirs.get("car") == [[2, 8]], theirs)


def test_racing_room_trouble():
    """What can go wrong in a shared race: nonsense, somebody else's car, one who leaves, and the host's lobby."""
    net, seen, friends = _online(7), {}, []

    def play(view, g):
        game = g["game"]
        game.lobby.open(net.host("apexridge/1", "Wren", seats=6))
        game.state = "lobby"
        yield from _until(lambda: game.room.state == "open")
        for name in ("Ada", "Bo"):
            friends.append(_Friend(net.join("apexridge/1", name, _here(game.room))))
            yield from _until(lambda: len(game.room.people) == len(friends) + 1)
        ada, bo = friends
        for bad in ({"livery": [99, 1]}, {"livery": 3}, {"livery": ["a", "b"]}):
            ada.room.send(bad)
        game.draw_worlds = lambda f, dt: None
        game.style, game.laps, game.rivals, game.seed = "kart", 1, 0, 2
        game.paddock.deal()
        yield from _until(lambda: game.state == "intro", 60)
        yield from _until(lambda: False, 0.3)
        seen["waits"] = game.paddock.t0 is None
        no = game.paddock.no
        ada.room.send({"ready": no})
        bo.room.send({"ready": no})
        yield from _until(lambda: game.state == "race", 20)
        k, j = ([q["who"] for q in game.field].index(n) for n in (1, 2))
        car, me = game.racers[k], game.player
        x, _, z, yaw = game.track.grid(3)[0]
        good = [x, z, yaw, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0, None, None, None]
        for bad in ([k] + good[:-1], [k, "x"] + good[1:], [99] + good, [-1] + good,
                    [k, 1e9] + good[1:], [k] + good[:8] + [7, 0, None, None, None], [game.racers.index(me)] + good,
                    [j] + good, 5, []):
            ada.room.send({"cars": [bad], "t": 0.5, "no": no})
        for bad in ({"cars": 4, "t": 1, "no": no}, {"start": 0, "go": 5, "no": no}, {"lobby": 1}, {"race": 1}, 7, []):
            ada.room.send(bad)
        yield from _until(lambda: False, 0.5)
        seen["nonsense"] = car.said is None and game.racers[j].said is None and game.state == "race" \
            and game.paddock.no == no
        ada.room.send({"cars": [[k] + good], "t": round(game.race.time, 2), "no": no})
        yield from _until(lambda: car.said is not None)
        off = lambda: math.hypot(car.pos[0] - x, car.pos[2] - z)  # noqa: E731
        yield from _until(lambda: off() < 0.5)
        seen["told"] = car.said is not None and off() < 0.5
        g["tapped"].add("p")
        yield
        yield
        seen["asked"] = game.asked and game.state == "race"
        t = game.race.time
        yield from _until(lambda: game.race.time > t + 0.3)
        game.asked = False
        ada.room.close(0.2)
        yield from _until(lambda: not game.racers[k].far)
        yield from _until(lambda: game.racers[k].speed > 3)
        seen["stand in"] = game.racers[k].speed > 3 and len(game.drivers) == 1 and game.racers[k] in game.race.racers
        game.leave("lobby")
        yield from _until(lambda: bo.hears(lambda q: "lobby" in q))
        yield
        seen["lobby"] = game.state == "lobby" and bool(bo.hears(lambda q: "lobby" in q))
        game.lobby.leave()
        yield

    _pictures("apexridge_racing.py", play, "racing", 60000, size=(480, 270))
    for q in friends:
        q.room.close(0)
    for name in ("waits", "nonsense", "told", "asked", "stand in", "lobby"):
        check(f"racing room: {name}", seen.get(name), seen)


def test_brackmoor_headset():
    """The mech company from the cab, in a headset: its two sticks in the player's own hands."""
    from andopy_gui import vr
    seen = {}

    def play(view, g):
        head = vr.Pretend(size=(640, 640))
        s = vr.start(view, head, samples=1)
        s.world.want = True
        game, W = g["game"], g["W"]
        try:
            yield
            yield from _off_to(game, W, "hold", chassis="striker")
            b, me = game.fight, game.fight.mech
            b.units[:] = [me]
            b.goals, b.plot = [], iter(lambda: None, 0)
            game.opt["view"] = "cab"
            for _ in range(4):
                yield
            cab = game.cab(me)
            sticks = [cab._holds[n] for n in ("stick_left", "stick_right")]
            homes = [(c.at @ np.append(c._spot(), 1.0))[:3] for c in sticks]

            def lean(side, right, ahead):
                x, y, z = homes[side]
                head.grip[side] = vr.Pose((-x + sticks[side].long * math.sin(right), y,
                                           -z - sticks[side].long * math.sin(ahead)), np.eye(3))

            def go(frames):
                for _ in range(frames):
                    me.heat = 0.0
                    yield
            lean(0, 0, 0)
            lean(1, 0, 0)
            yield from go(3)
            head.squeeze[:] = [1.0, 1.0]
            yield from go(3)
            seen["held"] = [sorted(c.hands) for c in sticks], [h.at is not None for h in s.hands], s.world.kind
            yaw = me.yaw
            lean(0, 0.0, 0.25)
            lean(1, 0.22, 0.15)
            yield from go(25)
            seen["walks"] = me.v, W._turn(me.yaw - yaw), W._turn(me.look - me.yaw), me.pitch
            yield "headset_cab"
            lean(1, 0, 0)
            head.buttons[1] = {"stick"}
            yield
            head.buttons[1] = set()
            yield from go(30)
            seen["middle"] = W._turn(me.look - me.yaw), me.pitch
            lean(0, -0.25, 0.0)
            yaw = me.yaw
            yield from go(12)
            seen["turns"] = W._turn(me.yaw - yaw), W._turn(me.look - me.yaw)
            lean(0, 0, 0)
            yield from go(30)
            for side, name in enumerate(("left", "right")):
                for q in me.guns.values():
                    q.wait = q.kick = 0.0
                head.trigger[side] = 1.0
                shots = set()
                for _ in range(3):
                    yield from go(1)
                    shots |= {k for k, q in me.guns.items() if q.wait > 0}
                head.trigger[side] = 0.0
                yield from go(2)
                seen[name] = sorted(shots)
            foe = b.add("mech", "raptor", me.x + math.sin(me.yaw) * 60, me.z + math.cos(me.yaw) * 60, 0.0, 1)
            head.buttons[0] = {"second"}
            yield from go(2)
            head.buttons[0] = set()
            seen["marked"] = b.marked is foe
            foe.mind = None
            yield from go(2)
            yield "headset_target"
            b.units.remove(foe)
            head.buttons[1] = {"first"}
            yield from go(12)
            seen["aside"] = me.aside
            me.spec = {**me.spec, "jets": True}
            head.buttons[0] = {"first"}
            yield from go(10)
            seen["jets"] = me.jets_on, me.up
            head.buttons[:] = [set(), set()]
            head.squeeze[:] = [0.0, 0.0]
            yield from go(3)
            seen["let go"] = [sorted(c.hands) for c in sticks]
            game.opt["view"] = "behind"
            yield from go(3)
            seen["behind"] = game.seated, s.world.kind, s.holds
        finally:
            vr.stop(view)

    _pictures("brackmoor_company.py", play, "brackmoor", frames=900, size=(640, 360))
    check("brackmoor, headset: a stick in each hand", seen.get("held") == ([[0], [1]], [True, True], "riding"), seen)
    v, turned, twist, up = seen["walks"]
    check("brackmoor, headset: it walks straight on, and looks to the right", v > 1 and abs(turned) < 1e-6 and
          twist < -0.1 and up > 0.03, seen["walks"])
    check("brackmoor, headset: back to the middle", max(map(abs, seen["middle"])) < 0.05, seen["middle"])
    check("brackmoor, headset: all of it turns", seen["turns"][0] > 0.05 and abs(seen["turns"][1]) < 0.05, seen)
    check("brackmoor, headset: each trigger its own arm", seen["left"] == ["left"] and seen["right"] == ["right"], seen)
    check("brackmoor, headset: somebody marked", seen["marked"])
    check("brackmoor, headset: a step aside, and both are the jets", seen["aside"] > 0.5 and seen["jets"][0], seen)
    check("brackmoor, headset: let go of, and out of the cab", seen["let go"] == [[], []] and
          seen["behind"][0] is False and seen["behind"][1] == "outside" and seen["behind"][2] is None, seen)


def test_brackmoor_upright():
    """A phone held upright has its own places for the buttons, and none of them overlap."""
    seen = {}

    def play(view, g):
        game = g["game"]
        yield
        yield from _off_to(game, g["W"], "recover", "fell", "striker")
        for _ in range(5):
            yield
        yield "recover.png"
        boxes = [b.rect() for b in g["TALL"]]
        seen["apart"] = all(a[2] <= b[0] + 1 or b[2] <= a[0] + 1 or a[3] <= b[1] + 1 or b[3] <= a[1] + 1
                            for i, a in enumerate(boxes) for b in boxes[:i])
        seen["small"] = min(min(b[2] - b[0], b[3] - b[1]) for b in boxes)
        game.home()
        game.tab, game.fade = "Mech", 0.0
        for _ in range(3):
            yield
        yield "hangar.png"

    _pictures("brackmoor_company.py", play, "brackmoor_tall", frames=500, size=(400, 760))
    check("brackmoor: upright, the buttons keep apart", seen["apart"] and seen["small"] >= 50, seen)


def test_mouse_brackmoor():
    seen = {}

    def play(view, g):
        game, ctl, W = g["game"], g["ctl"], g["W"]
        yield
        ctl.set_mode("mouse", save_it=False)
        yield from _off_to(game, W, "hold", chassis="striker")
        b, me = game.fight, game.fight.mech
        m = lambda a, **kw: harness.mouse(view, a, **kw)  # noqa: E731
        m("press", x=300, y=150, b=1)                           # (the first click only takes the mouse)
        yield
        m("release", x=300, y=150, b=1)
        yield
        yield
        yaw, pitch = game.yaw, game.pitch
        m("motion", dx=80.0, dy=-40.0)
        yield
        yield
        seen["look"] = (ctl.locked, game.yaw < yaw - 0.1, game.pitch > pitch + 0.03)
        start, way = (me.x, me.z), W.ahead(game.yaw, 0.0)
        harness.key(view, "w", "down")
        for _ in range(40):
            yield
        harness.key(view, "w", "up")
        yield
        seen["walk"] = (me.x - start[0]) * way[0] + (me.z - start[1]) * way[2] > 4
        guns = me.guns
        for q in guns.values():
            q.wait = 0.0
        left = [guns[s].ready for s in ("right", "left")]
        for n in (1, 3):
            m("press", x=300, y=150, b=n)
            yield
            yield
            m("release", x=300, y=150, b=n)
            yield
        seen["arms"] = left == [1, 1] and all(guns[s].ready < 1 or guns[s].kick > 0 for s in ("right", "left"))
        harness.key(view, "space", "down")
        for _ in range(12):
            yield
        seen["jets"] = me.up > 0.5
        harness.key(view, "space", "up")
        while me.up > 0:
            yield
        m("wheel", d=1)
        for _ in range(12):
            yield
        seen["closer"] = game.zoom > 1.8
        m("wheel", d=-1)
        while abs(me.v) > 1:
            yield
        harness.key(view, "f", "down")
        for _ in range(60):
            yield
        harness.key(view, "f", "up")
        yield
        seen["out"] = b.you is not me
        harness.key(view, "g")
        yield
        yield
        seen["come"] = me.mind is not None and me.mind.follow is b.pilot
        harness.key(view, "v")
        yield
        yield
        seen["view"] = game.opt["view"]
        for _ in range(2):                                      # (the first may only free the mouse)
            if game.state == "play":
                harness.key(view, "Escape")
                yield
                yield
        seen["menu"] = game.state

    harness.run("brackmoor_company.py", frames=2500, size=(640, 360), drive=play)
    check("mouse: it looks about", seen["look"] == (True, True, True), seen)
    check("mouse: W walks the way you look", seen["walk"], seen)
    check("mouse: each button fires an arm", seen["arms"], seen)
    check("mouse: Space is the jets, the wheel looks closer", seen["jets"] and seen["closer"], seen)
    check("mouse: F climbs out, G calls the mech over", seen["out"] and seen["come"], seen)
    check("mouse: V changes the view, Escape opens the menu", (seen["view"], seen["menu"]) == ("cab", "pause"), seen)


def test_gamepad_tansy():
    seen = {}

    def play(view, g, p):
        game = g["game"]
        yield from p.wake()
        yield from _on_duty(game, g["R"], "free")
        s = game.shift
        yield
        def lever(until, **axes):                               # the lever moves by the clock, not the frame
            p.axes(**axes)
            yield from p.until(until)
            p.axes()
            yield
            yield

        yield from lever(lambda: game.lever > 0.5 and s.you.v > 0, rt=1.0)
        kept = game.lever
        yield
        seen["power"] = (kept > 0.4, game.lever == kept)
        yield from p.tap("a")
        yaw = game.yaw
        yield from p.hold(10, rx=1.0)
        seen["look"] = abs(game.yaw - yaw) > 0.1
        yield from lever(lambda: game.lever == 0, lt=1.0)
        yield from lever(lambda: game.lever < -0.5, lt=1.0)
        yield from p.until(lambda: s.you.v == 0)
        seen["brake"] = game.lever < -0.3
        way = s.way
        yield from p.tap("b")
        seen["back"] = s.way == -way
        yield from p.tap("rb")
        seen["left"] = game.behind()
        yield from p.tap("lb")
        seen["view"] = game.view
        yield from p.tap("start")
        seen["menu"] = game.state
        yield from p.tap("b")
        seen["shut"] = game.state

    harness.pad_run("tansy_vale_railway.py", play, frames=2500)
    check("gamepad: the right trigger gives power", seen["power"] == (True, True), seen)
    check("gamepad: the left one brakes", seen["brake"], seen)
    check("gamepad: the stick looks about", seen["look"], seen)
    check("gamepad: B reverses, RB uncouples", seen["back"] and seen["left"] == 1, seen)
    check("gamepad: LB changes the view", seen["view"] == "lineside", seen)
    check("gamepad: Start opens the menu, B shuts it", (seen["menu"], seen["shut"]) == ("pause", "play"), seen)


def test_gamepad_brackmoor():
    seen = {}

    def play(view, g, p):
        game, W = g["game"], g["W"]
        yield from p.wake()
        yield from _off_to(game, W, "hold", chassis="striker")
        b, me = game.fight, game.fight.mech
        yaw = game.yaw
        yield from p.hold(10, rx=1.0)
        seen["look"] = game.yaw < yaw - 0.1
        start, way = (me.x, me.z), W.ahead(game.yaw, 0.0)
        yield from p.hold(40, ly=-1.0)
        seen["walk"] = (me.x - start[0]) * way[0] + (me.z - start[1]) * way[2] > 4
        guns = me.guns
        for slot, axis in (("right", "rt"), ("left", "lt")):
            guns[slot].wait, guns[slot].kick = 0.0, 0.0
            p.axes(**{axis: 1.0})
            yield from p.until(lambda: guns[slot].kick > 0 or guns[slot].ready < 1)
            seen[slot] = guns[slot].kick > 0 or guns[slot].ready < 1
            p.axes()
            yield
        me.heat = 60.0
        yield from p.tap("b")
        seen["cool"] = b.flushes
        yield from p.tap("y")
        seen["view"] = game.opt["view"]
        yield from p.tap("start")
        seen["menu"] = game.state
        yield from p.tap("b")
        seen["shut"] = game.state

    harness.pad_run("brackmoor_company.py", play, frames=2500)
    check("gamepad: the sticks walk and look", seen["look"] and seen["walk"], seen)
    check("gamepad: the triggers are the arms", seen["right"] and seen["left"], seen)
    check("gamepad: B flushes coolant, Y changes the view", (seen["cool"], seen["view"]) == (2, "cab"), seen)
    check("gamepad: Start opens the menu, B shuts it", (seen["menu"], seen["shut"]) == ("pause", "play"), seen)


def _creep_into(game, key, **kw):
    """Quietfoot's shop opened, and one of the family's jobs begun (kw: what's different about it)."""
    S = game.stealth
    if game.firm is None:
        game.begin(S.Agency(3))
        while game.state == "loading":
            yield
    k = [q["key"] for q in S.JOBS].index(key)
    game.take(dict(game.firm._job(S.JOBS[k], 10 + k), **kw))
    while game.state == "loading":
        yield
    yield
    game.fade = 0.0


def test_quietfoot():
    """The sneaking game, by touch: walking, using, throwing, being caught and going back, and a job done."""
    seen = {}

    def play(view, g):
        game, S = g["game"], g["S"]
        game.stealth = S
        at = lambda b: ((b.rect()[0] + b.rect()[2]) / 2, (b.rect()[1] + b.rect()[3]) / 2)  # noqa: E731

        def tap(b, frames=1):
            harness.touch(view, "down", *at(b))
            for _ in range(frames):
                yield
            harness.touch(view, "up", *at(b))
            yield

        def stand(t):
            game.m.you.x, game.m.you.z = t.ax, t.az
            yield

        yield
        yield "title.png"
        yield from _creep_into(game, "units", guards=[])
        m, you = game.m, game.m.you
        yield "in.png"
        x0, y0, x1, y1 = game.stick.rect()
        x, y, start = (x0 + x1) / 2, (y0 + y1) / 2, (you.x, you.z)
        a = math.radians(game.yaw)
        harness.touch(view, "down", x, y)
        yield
        harness.touch(view, "move", x, y - 60)
        for _ in range(30):
            yield
        went = (you.x - start[0]) * math.sin(a) + (you.z - start[1]) * math.cos(a)
        seen["creeps"] = (0.8 < went < 2.2, you.gait)           # up the screen is away from the camera
        harness.touch(view, "down", *at(game.btn["run"]), 1)
        yield
        yield
        seen["runs"] = you.gait
        harness.touch(view, "up", *at(game.btn["run"]), 1)
        harness.touch(view, "up", x, y - 60)
        yield
        yaw = game.yaw
        harness.touch(view, "down", 480, 200)
        yield
        harness.touch(view, "move", 560, 200)
        yield
        harness.touch(view, "up", 560, 200)
        yield
        seen["turns"] = game.yaw < yaw - 5
        zoom = game.zoom                                        # two fingers apart: closer
        harness.touch(view, "down", 440, 160, 0)
        harness.touch(view, "down", 520, 160, 1)
        yield
        harness.touch(view, "move", 580, 160, 1)
        yield
        yield
        harness.touch(view, "up", 440, 160, 0)
        harness.touch(view, "up", 580, 160, 1)
        yield
        seen["closer"] = game.zoom > zoom * 1.3
        yield from tap(game.btn["walk"])
        seen["upright"] = game.upright
        yield from tap(game.btn["walk"])

        yield from tap(game.btn["throw"])                          # a penny, by a tap on the floor
        seen["aims"] = game.aim is not None
        yield
        yield "aim.png"
        yield from tap(game.btn["use"])                            # thinking better of it does nothing else
        seen["never mind"] = game.aim is None and m.kit["coin"] == 3 and you.busy is None
        yield from tap(game.btn["throw"])
        harness.touch(view, "down", 480, 180)
        yield
        harness.touch(view, "up", 480, 180)
        yield
        yield
        seen["throws"] = (m.kit["coin"], [q["kind"] for q in m.toys], game.aim)
        yield from tap(game.btn["next"])
        seen["next"] = game.hand

        s = m.site
        yield from stand(s.of("locker")[0])
        yield from tap(game.btn["use"], 16)
        seen["hides"] = m.hidden
        yield
        yield "locker.png"
        yield from tap(game.btn["use"], 2)
        seen["out"] = not m.hidden
        lamp = next(q for q in s.lamps if q.circuit == s.hall)
        under = s.nearest(lamp.x, lamp.z, s.main)
        for name in ("lit.png", "dark.png"):
            you.x, you.z = under
            for _ in range(20):
                yield
            yield name
            seen[name] = float(s.light[s.cell(*under)[::-1]])
            yield from stand(s.of("fuse")[0])
            yield from tap(game.btn["use"], 60)
        yield from tap(game.btn["menu"])
        yield "pause.png"
        seen["pause"] = game.state
        game.state = "play"

        yield from _creep_into(game, "gallery", guards=["watch", "captain", "clerk", "dog"])
        m, you = game.m, game.m.you
        s = m.site
        x, z = s.middle(s.hall)
        for n, q in enumerate(m.guards):                        # all of them, where you can see them
            q.x, q.z = s.nearest(x - 3 + n * 2.0, z + 1.0, s.main)
            q.yaw = q.eyes = 90.0 * n
            q.state, q.path, q.t = "pause", [], 0.0
        m.level = dict(m.level, sight=0.0)
        you.x, you.z = s.nearest(x, z - 1.2, s.main)
        m._sleep(m.guards[0])
        for _ in range(8):
            yield
        yield "people.png"
        seen["people"] = sorted(game.people[q.id].clip for q in m.guards)
        for q in m.guards[1:]:                                  # and caught by one
            q.stowed = True
            q.state, q.asleep = "sleep", 1e9
        m.kit.clear()
        q = m.guards[1]
        q.stowed, q.asleep, q.state, q.aware, q.t = False, 0.0, "chase", 1.0, 0.0
        q.x, q.z, q.sees, q.seen, q.since = you.x + 0.4, you.z, True, (you.x, you.z), 0.0
        m.level = S.LEVELS["normal"]
        for _ in range(120):
            if game.state == "caught":
                break
            yield
        yield
        yield "caught.png"
        seen["caught"] = game.state
        game.back()
        yield
        seen["back"] = (game.state, m.over, m.tries, (you.x, you.z) != (m.you.x, m.you.z) or m.you is not you)

        yield from _creep_into(game, "hotel", guards=[])        # beams and cameras
        m = game.m
        t = m.site.of("beam")[0]
        m.you.x, m.you.z = m.site.nearest(t.x + 1.4, t.z + 1.4, m.site.main)
        for n in range(600):                                    # (the camera comes along, and beams go on and off)
            yield
            if n > 40 and t.lit:
                break
        yield "beam.png"
        seen["beam"] = t.lit

        yield from _creep_into(game, "pub", guards=[])          # and one done
        money = game.firm.money
        game.autopilot = S.Bot(game.m)
        for _ in range(3000):
            if game.state == "result":
                break
            yield
        yield
        yield "result.png"
        seen["won"] = (game.result["won"], game.result["stars"], game.firm.money > money,
                       g["BADGES"].has("first"), g["BADGES"].has("ghost"))
        game.load(game.open_up(), game.home, "Home again")
        while game.state == "loading":
            yield
        game.firm.stars.update({q["key"]: 2 for q in S.JOBS[:7]})
        game.firm.money = 900
        game.jobs = game.firm.offers()
        for tab in ("Letters", "Satchel", "Again", "Options"):
            game.tab = tab
            yield
            yield
            yield tab.lower() + ".png"
        seen["saved"] = game.slot.head()["label"]

    r = _pictures("quietfoot_and_daughter.py", play, "quietfoot", frames=9000)
    check("quietfoot: creeps up the screen, and runs", seen["creeps"] == (True, "sneak")
          and seen["runs"] == "run", seen)
    check("quietfoot: a drag turns the view, a pinch comes closer", seen["turns"] and seen["closer"], seen)
    check("quietfoot: upright and back", seen["upright"], seen)
    check("quietfoot: aims, and can think better of it", seen["aims"] and seen["never mind"], seen)
    check("quietfoot: throws a penny at a tap", seen["throws"] == (2, ["coin"], None), seen)
    check("quietfoot: something else in hand", seen["next"] != "coin", seen)
    check("quietfoot: into a locker and out", seen["hides"] and seen["out"], seen)
    check("quietfoot: the fuse box", seen["lit.png"] > 0.6 and seen["dark.png"] < 0.3, seen)
    check("quietfoot: the menu", seen["pause"] == "pause", seen)
    check("quietfoot: a sleeper lies down", seen["people"].count("die") == 1, seen)
    check("quietfoot: caught, and back to a quiet moment", seen["caught"] == "caught"
          and seen["back"] == ("play", False, 1, True), seen)
    check("quietfoot: light beams", seen["beam"], seen)
    check("quietfoot: a job done", seen["won"] == (True, 3, True, True, True), seen)
    check("quietfoot: saved", "1 of 10" in seen["saved"], seen)
    red = pngio.read_png(shot("quietfoot_beam.png"))[120:420, 200:600].astype(int)
    red = ((red[..., 0] > 150) & (red[..., 1] < 90) & (red[..., 2] < 90)).sum()
    check("quietfoot: light beams can be seen", red > 100, red)
    lit, dark = pngio.read_png(shot("quietfoot_lit.png")), pngio.read_png(shot("quietfoot_dark.png"))
    check("quietfoot: pulling the fuse makes it darker", lit[..., :3].mean() > dark[..., :3].mean() + 4,
          (lit[..., :3].mean(), dark[..., :3].mean()))
    return r


def test_quietfoot_upright():
    """Held upright, and on a small screen: every button on screen, none over another."""
    seen = {}

    def play(view, g):
        game = g["game"]
        game.stealth = g["S"]
        yield from _creep_into(game, "office")
        yield
        yield "upright.png"
        seen["rects"] = {b.name: b.rect() for b in game.btn.values()}

    _pictures("quietfoot_and_daughter.py", play, "quietfoot", frames=900, size=(400, 760))
    rects = list(seen["rects"].items())
    for n, (a, p) in enumerate(rects):
        check(f"quietfoot upright: {a} on screen", p[0] >= 0 and p[1] >= 0 and p[2] <= 400 and p[3] <= 760, p)
        for b, q in rects[n + 1:]:
            apart = p[2] <= q[0] + 1 or q[2] <= p[0] + 1 or p[3] <= q[1] + 1 or q[3] <= p[1] + 1
            check(f"quietfoot upright: {a} and {b} apart", apart, (p, q))


def test_mouse_quietfoot():
    seen = {}

    def play(view, g):
        game, ctl = g["game"], g["ctl"]
        game.stealth = g["S"]
        yield
        ctl.set_mode("mouse", save_it=False)
        yield from _creep_into(game, "units", guards=[])
        m, you = game.m, game.m.you
        yield
        start, a = (you.x, you.z), math.radians(game.yaw)
        harness.key(view, "d", "down")
        for _ in range(20):
            yield
        harness.key(view, "d", "up")
        yield
        seen["right"] = -(you.x - start[0]) * math.cos(a) + (you.z - start[1]) * math.sin(a)
        harness.key(view, "Shift_L", "down")
        harness.key(view, "w", "down")
        yield
        yield
        seen["runs"] = you.gait
        harness.key(view, "Shift_L", "up")
        harness.key(view, "w", "up")
        harness.key(view, "c")
        yield
        seen["upright"] = game.upright
        yaw = game.yaw
        harness.mouse(view, "press", x=480, y=200, b=1)
        yield
        harness.mouse(view, "move", x=560, y=200)
        yield
        yield
        harness.mouse(view, "release", x=560, y=200, b=1)
        yield
        seen["turns"] = game.yaw < yaw - 5
        zoom = game.zoom
        harness.mouse(view, "wheel", x=560, y=200, d=1)
        yield
        yield
        seen["wheel"] = game.zoom > zoom
        harness.mouse(view, "move", x=480, y=220)
        harness.mouse(view, "press", x=480, y=220, b=3)
        yield
        harness.mouse(view, "release", x=480, y=220, b=3)
        yield
        seen["aims"] = game.aim is not None
        where = m.lands("coin", game.aim) if game.aim else None
        harness.mouse(view, "press", x=480, y=220, b=1)
        yield
        harness.mouse(view, "release", x=480, y=220, b=1)
        yield
        seen["throws"] = (m.kit["coin"], game.aim)
        q = m.toys[0] if m.toys else None
        seen["there"] = q is not None and math.hypot(q["x"] - where[0], q["z"] - where[1]) < 1.0
        t = m.site.of("locker")[0]
        you.x, you.z = t.ax, t.az
        harness.key(view, "f", "down")
        for _ in range(16):
            yield
        harness.key(view, "f", "up")
        yield
        seen["hides"] = m.hidden
        harness.key(view, "Escape")
        yield
        yield
        seen["pause"] = game.state
        harness.key(view, "Escape")
        yield
        yield
        seen["on"] = game.state

    harness.run("quietfoot_and_daughter.py", frames=900, drive=play)
    check("quietfoot: D goes right on the screen, Shift runs", seen["right"] > 0.4 and seen["runs"] == "run", seen)
    check("quietfoot: C, a drag and the wheel", seen["upright"] and seen["turns"] and seen["wheel"], seen)
    check("quietfoot: throws where the mouse points", seen["aims"] and seen["throws"] == (2, None)
          and seen["there"], seen)
    check("quietfoot: F uses, Escape stops and goes on", seen["hides"] and seen["pause"] == "pause"
          and seen["on"] == "play", seen)


def test_gamepad_quietfoot():
    seen = {}

    def play(view, g, p):
        game = g["game"]
        game.stealth = g["S"]
        yield from _creep_into(game, "units", guards=[])
        m, you = game.m, game.m.you
        yield from p.wake()
        start, a = (you.x, you.z), math.radians(game.yaw)
        yield from p.hold(20, ly=-1.0)
        seen["walks"] = (you.x - start[0]) * math.sin(a) + (you.z - start[1]) * math.cos(a) > 0.5
        yaw = game.yaw
        yield from p.hold(10, rx=1.0)
        seen["turns"] = game.yaw < yaw - 5
        yield from p.tap("x")
        seen["upright"] = game.upright
        yield from p.tap("b")
        aim = tuple(game.aim or ())
        yield from p.hold(10, ry=-1.0)
        seen["aims"] = len(aim) == 2 and math.dist(aim, game.aim) > 0.3
        yield from p.tap("b")
        seen["throws"] = m.kit["coin"]
        yield from p.tap("y")
        seen["next"] = game.hand
        yield from p.tap("start")
        seen["pause"] = game.state

    harness.pad_run("quietfoot_and_daughter.py", play)
    check("quietfoot: walks and turns by the sticks", seen["walks"] and seen["turns"], seen)
    check("quietfoot: X, B to aim and throw, Y", seen["upright"] and seen["aims"] and seen["throws"] == 2
          and seen["next"] != "coin", seen)
    check("quietfoot: Start is the menu", seen["pause"] == "pause", seen)


def _arena(g, rows, heroes, foes, heights=None, kind="rout", theme="meadow", skills=()):
    """Harrowfen Banner with everybody just where a test wants them (rows as tactics.Field.parse reads them)."""
    game, T = g["game"], g["T"]
    band = T.Warband(4)
    game.band = band
    game.basics()
    game.clear_up()
    job = dict(kind=kind, theme=theme, level=2, gang="goblins", seed=1, pay=100, title="A test", about="A test.",
               place="Nowhere", foes=list(foes))
    field = T.Field.parse(rows.split(), heights.split() if heights else None, theme, kind)
    team = [T.Unit(0, k, (0, 0), 3, h["name"], skills=list(skills) or None, hero=h["name"], variant=h["look"])
            for k, h in zip(heroes, band.heroes)]
    game.b, game.job, game.weather = T.Battle(job, team, field=field), job, None
    for u in game.b.foes(0):                                    # (nobody drops at the first blow)
        u.hp = u.full = 90
    game.board = g["V"].Board(field)
    for _ in game.board.make():
        pass
    for k in ("day", "overcast"):
        game.skies.setdefault(k, g["procgen"].Sky(k, 5))
    game.begin_fight()
    game.fade, game.opt["speak"], game.opt["auto_end"] = 0.0, False, False
    return game.b


def _spot(game, c, up=0.0):
    """Where a cell is on the screen."""
    x, y, z = game.board.at(c)
    return tuple(float(v) for v in hud.project(game.cam, game.frame, (x, y + up, z))[0])


def _calm(game, limit=900):
    """Waits until everything has been shown."""
    yield
    yield
    for _ in range(limit):
        if not game.busy and (game.b is None or game.b.over or game.b.side == 0):
            break
        yield


def test_harrowfen():
    """The tactics game, by touch: the camp, a walk and back, a blow as promised, every sort of skill, a save."""
    seen = {}

    def play(view, g):
        game, T = g["game"], g["T"]

        def tap(x, y):
            harness.touch(view, "down", x, y)
            yield
            harness.touch(view, "up", x, y)
            yield

        def press(what):
            rect = next(r for r, w in game.boxes if w == what)
            yield from tap((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2)

        def settled():
            yield from _calm(game)
            for _ in range(25):                                 # (and the camera has come to rest)
                yield
        yield
        yield "title.png"
        game.begin(T.Warband(4))
        while game.state == "loading":
            yield
        game.fade = 0.0
        for _ in range(4):
            yield
        yield "camp.png"
        seen["camp"] = (game.state, len(game.jobs), game.jobs[0]["kind"])
        game.set_out(game.jobs[0])
        while game.state == "loading":
            yield
        game.fade = 0.0
        yield from settled()
        yield "fight.png"
        b, me = game.b, game.me
        seen["me"] = me is b.heroes()[0]
        was, reach = me.at, game.reach(me)
        there = max((c for c in reach if all(16 < v < n - 16 for v, n in zip(_spot(game, c), (640, 360)))
                     and game.box_at(*_spot(game, c)) is None and game.under(*_spot(game, c)) == (c, None)),
                    key=lambda c: reach[c])
        yield from tap(*_spot(game, there))
        yield from settled()
        seen["walk"] = me.at == there != was and np.allclose(game.fig(me).at, game.board.at(there))
        yield from press("undo")
        yield from settled()
        seen["undo"] = (me.at == was, me.moved)
        look, far, quarter = game.want.copy(), game.far, game.quarter
        harness.touch(view, "down", 320, 150)
        yield
        harness.touch(view, "move", 380, 190)
        yield
        harness.touch(view, "up", 380, 190)
        yield
        seen["pan"] = float(np.hypot(*(game.want - look)[[0, 2]])) > 0.5 and me.at == was
        harness.touch(view, "down", 300, 150, p=0)
        harness.touch(view, "down", 340, 150, p=1)
        yield
        harness.touch(view, "move", 380, 150, p=1)
        yield
        harness.touch(view, "up", 380, 150, p=1)
        harness.touch(view, "up", 300, 150, p=0)
        yield
        seen["pinch"] = game.far < far
        yield from press(("turn", 1))
        seen["turn"] = game.quarter - quarter
        game.save(True)                                         # saved in the middle, and taken up again
        d = game.slot.read()
        before = b.to_dict()
        game.begin(T.Warband.from_dict(d["band"]), d["fight"])
        while game.state == "loading":
            yield
        yield
        seen["resumed"] = game.state == "fight" and game.b is not b and game.b.to_dict() == before
        # a blow, just as the panel says
        b = _arena(g, "....... ...x... ....... ...@... .......", ["knight"], ["orc"])
        yield from settled()
        me, orc = game.me, b.foes(0)[0]
        yield from tap(*_spot(game, orc.at, 0.6))
        seen["lined"] = (game.skill, game.aim == orc.at, game.go is not None, orc.hp == orc.full)
        hits = {e.unit: e.harm for e in game.preview()}
        yield
        yield "preview.png"
        want = {u: u.hp - n for u, n in hits.items()}
        yield from press("act")
        yield from _calm(game)
        seen["as said"] = len(want) > 0 and all(u.hp == n == game.fig(u).hp for u, n in want.items())
        # the elements
        b = _arena(g, "...o... ...x... .www... ....... ...@...", ["mage"], ["goblin"], skills=[
            "frost", "firebolt", "blink", "gust"])
        yield from settled()
        me = game.me
        yield from press(("skill", "frost"))
        game.aim = (2, 2)
        seen["water"] = game.board.kind((2, 2))
        game.skill, game.aim = "frost", next(iter(game.targets(me, "frost")))
        game.act()
        yield from _calm(game)
        seen["ice"] = game.board.kind((3, 2)) if game.board.ice else "none"
        me.acted, me.cool = False, {}
        game.kept.clear()
        game.pick(me)
        game.skill, game.aim = "firebolt", game.targets(me, "firebolt")[0]
        game.act()
        yield from _calm(game)
        b._break((3, 4), 9)
        game.show()
        yield from _calm(game)
        seen["fire"] = (bool(game.board.fire), set(game.board.flames) == game.board.fire,
                        game.board.fire == set(b.field.fire))
        yield "fire.png"
        me.acted, me.cool = False, {}
        me.hp = me.full
        game.pick(me)
        game.kept.clear()
        game.skill, game.aim = "blink", next(c for c in game.targets(me, "blink") if c[1] < 2)
        to = game.aim
        game.act()
        yield from _calm(game)
        seen["blink"] = me.at == to and np.allclose(game.fig(me).at, game.board.at(to))
        # a ward: a bubble that takes the blow
        b = _arena(g, "..... ..x.. ..@.. ..... .....", ["cleric"], ["goblin"], skills=["strike", "ward"])
        yield from settled()
        seen["put out"] = not any(e["hold"] > 1 for e in game.fx.live)      # (the last field's fires)
        me, q = game.me, game.fig(game.me)
        game.skill, game.aim = "ward", me.at
        game.act()
        yield from _calm(game)
        yield
        up, full = q.ward == me.ward > 0 and q.bubble is not None and q.bubble.up, me.hp
        yield "ward.png"
        b._hurt(me, me.ward, b.foes(0)[0])
        game.show()
        yield from settled()
        seen["ward"] = (up, me.hp == full, q.ward, q.bubble)
        # over the edge
        b = _arena(g, "..... ..x.. ..@.@ ..... .....", ["knight", "barbarian"], ["goblin"],
                   "00000 33333 33333 33333 33333")
        yield from settled()
        me, foe = game.me, b.foes(0)[0]
        yield from press(("skill", "bash"))
        seen["alone"] = game.aim == foe.at                      # (the only one it could be)
        yield
        yield "push.png"
        yield from tap(*_spot(game, foe.at, 0.5))
        yield from _calm(game)
        seen["fell"] = foe.at == (2, 4) and foe.hp < 90 and np.allclose(game.fig(foe).at, game.board.at((2, 4)))
        seen["turns"] = (b.round, b.side)
        yield from press("end")
        yield from _calm(game)
        seen["their turn"] = (b.round, b.side) == (2, 0)
        # and let them get on with it
        game.auto, game.opt["quick"] = True, True
        for u in b.foes(0):
            u.hp = 1
        for _ in range(2500):
            if game.state == "result":
                break
            yield
        yield
        yield "result.png"
        seen["over"] = (game.state, game.result["won"], g["BADGES"].has("first"))
        w = game.band
        w.gold, w.stage = 2000, 5
        for h in w.heroes:
            h["level"] = 5
        game.to_camp()
        while game.state == "loading":
            yield
        game.fade = 0.0
        for page in ("Band", "Fire", "Pedlar", "Options"):
            game.tab = page
            yield
            yield
            yield f"{page.lower()}.png"
        seen["home"] = game.state

    _pictures("harrowfen_banner.py", play, "harrowfen", frames=9000, size=(640, 360))
    check("harrowfen: the band sits at the fire, with a first job", seen["camp"] == ("camp", 1, "rout"), seen)
    check("harrowfen: a tap walks, UNDO takes it back", seen["me"] and seen["walk"] and seen["undo"] == (True, False),
          seen)
    check("harrowfen: a drag looks about, a pinch comes closer, the arrows turn", seen["pan"] and seen["pinch"]
          and seen["turn"] == 1, seen)
    check("harrowfen: a battle is saved in the middle", seen["resumed"], seen)
    check("harrowfen: a tap on a foe lines a blow up", seen["lined"] == ("strike", True, True, True), seen)
    check("harrowfen: and what it promises is what happens", seen["as said"], seen)
    check("harrowfen: water freezes, grass burns", (seen["water"], seen["ice"]) == ("deep", "ice")
          and seen["fire"] == (True, True, True) and seen["put out"], seen)
    check("harrowfen: blinking", seen["blink"], seen)
    check("harrowfen: a ward takes the blow, and bursts", seen["ward"] == (True, True, 0, None), seen)
    check("harrowfen: over the edge", seen["alone"] and seen["fell"], seen)
    check("harrowfen: the other side has its turn", seen["their turn"], seen)
    check("harrowfen: they can fight it out", seen["over"] == ("result", True, True) and seen["home"] == "camp", seen)


def test_harrowfen_upright():
    """On a phone held upright, nothing you press lies on anything else."""
    seen = {}

    def play(view, g):
        game = g["game"]
        yield
        b = _arena(g, "x...x.... ......... ......... ......... ..@@@@@@.", ["mage"] * 4, ["goblin", "wolf"], skills=[
            "spark", "firebolt", "frost", "shock", "gust"])
        yield from _calm(game)
        game.approach(b.foes(0)[0])
        for _ in range(20):
            yield
        yield "fight.png"
        seen["what"] = {w[0] if isinstance(w, tuple) else w for _, w in game.boxes}
        for name, size in (("tall", (400, 760)),):
            r = [q for q, _ in game.boxes]
            seen[name] = all(a[2] <= b[0] + 1 or b[2] <= a[0] + 1 or a[3] <= b[1] + 1 or b[3] <= a[1] + 1
                             for i, a in enumerate(r) for b in r[:i])
            seen["in"] = all(q[0] >= 0 and q[1] >= 0 and q[2] <= size[0] and q[3] <= size[1] for q in r)

    _pictures("harrowfen_banner.py", play, "harrowfen_tall", frames=900, size=(400, 760))
    check("harrowfen: upright, the buttons keep apart", seen["tall"] and seen["in"], seen)
    check("harrowfen: and they're all there", {"skill", "hero", "turn", "undo", "wait", "end", "menu"} <= seen["what"],
          seen)


def test_mouse_harrowfen():
    seen = {}

    def play(view, g):
        game, ctl = g["game"], g["ctl"]
        yield
        ctl.set_mode("mouse", save_it=False)
        b = _arena(g, "....... ..x.... ....... ....... ..@.@.. .......", ["knight", "archer"], ["orc"])
        m = lambda a, **kw: harness.mouse(view, a, **kw)  # noqa: E731

        def click(at, b_=1):
            m("motion", x=at[0], y=at[1])
            yield
            m("press", x=at[0], y=at[1], b=b_)
            yield
            m("release", x=at[0], y=at[1], b=b_)
            yield
        yield from _calm(game)
        for _ in range(20):
            yield
        me, orc = game.me, b.foes(0)[0]
        at = _spot(game, (2, 2))
        m("motion", x=at[0], y=at[1])
        yield
        yield
        seen["hover"] = game.hover is not None and game.hover[0] == (2, 2)
        yield from click(at)
        yield from _calm(game)
        seen["walk"] = me.at
        harness.key(view, "u")
        yield
        yield
        seen["undo"] = me.at
        harness.key(view, "Tab")
        yield
        yield
        seen["next"] = game.me is b.heroes()[1]
        harness.key(view, "1")
        yield
        yield
        for _ in range(20):
            yield
        at = _spot(game, orc.at, 0.6)
        m("motion", x=at[0], y=at[1])
        yield
        yield
        seen["one"] = (game.skill, game.aim)
        yield from click((at[0], at[1]), 3)
        seen["let go"] = game.skill
        far, look, q = game.far, game.want.copy(), game.quarter
        m("wheel", x=at[0], y=at[1], d=1)
        yield
        yield
        seen["wheel"] = game.far < far
        harness.key(view, "w", "down")
        for _ in range(6):
            yield
        harness.key(view, "w", "up")
        harness.key(view, "e")
        yield
        yield
        seen["about"] = (game.want[2] > look[2] + 0.2, game.quarter - q)
        harness.key(view, "t")
        yield
        yield
        seen["danger"] = game.danger
        hp = orc.hp
        game.choose("shoot")
        harness.key(view, "space")
        yield from _calm(game)
        seen["space"] = orc.hp < hp or orc.down
        harness.key(view, "r")
        yield from _calm(game)
        seen["round"] = b.round
        harness.key(view, "Escape")
        yield
        yield
        seen["menu"] = game.state

    harness.run("harrowfen_banner.py", frames=3000, size=(640, 360), drive=play)
    check("mouse: it points at cells, and a click walks", seen["hover"] and seen["walk"] == (2, 2), seen)
    check("mouse: U takes it back, Tab is the next", seen["undo"] != (2, 2) and seen["next"], seen)
    check("mouse: 1 is the first skill, pointing aims it, the right button lets go", seen["one"][0] == "shoot"
          and seen["one"][1] is not None and seen["let go"] is None, seen)
    check("mouse: the wheel, W and E look about", seen["wheel"] and seen["about"] == (True, 1) and seen["danger"], seen)
    check("mouse: Space does it, R ends the turn", seen["space"] and seen["round"] == 2, seen)
    check("mouse: Escape opens the menu", seen["menu"] == "pause", seen)


def test_gamepad_harrowfen():
    seen = {}

    def play(view, g, p):
        game = g["game"]
        yield from p.wake()
        b = _arena(g, "....... ..x.... ....... ....... ..@.@.. .......", ["knight", "archer"], ["orc"])
        yield from _calm(game)
        for _ in range(20):
            yield
        me, orc = game.me, b.foes(0)[0]
        yield from p.hold(4, lx=0.6)
        at = p.state.pointer
        yield from p.hold(6, lx=1.0)
        seen["points"] = at is not None and p.state.pointer[0] > at[0] + 10
        p.state.pointer = _spot(game, (2, 2))
        yield
        yield from p.tap("a")
        yield from _calm(game)
        seen["walk"] = me.at
        yield from p.tap("y")
        seen["next"] = game.me is b.heroes()[1]
        game.approach(orc)
        hp = orc.hp
        yield from p.tap("x")
        yield from _calm(game)
        seen["does"] = orc.hp < hp or orc.down
        q, far = game.quarter, game.far
        yield from p.tap("rb")
        seen["turn"] = game.quarter - q
        yield from p.hold(8, rt=1.0)
        seen["closer"] = game.far < far
        yield from p.tap("select")
        yield from _calm(game)
        seen["round"] = b.round
        yield from p.tap("start")
        seen["menu"] = game.state
        yield from p.tap("b")
        seen["shut"] = game.state

    harness.pad_run("harrowfen_banner.py", play, frames=3000, size=(640, 360))
    check("gamepad: the stick points and A walks", seen["points"] and seen["walk"] == (2, 2), seen)
    check("gamepad: Y is the next, X does it", seen["next"] and seen["does"], seen)
    check("gamepad: RB turns the field, RT comes closer", seen["turn"] == 1 and seen["closer"], seen)
    check("gamepad: Select ends the turn", seen["round"] == 2, seen)
    check("gamepad: Start opens the menu, B shuts it", (seen["menu"], seen["shut"]) == ("pause", "fight"), seen)


def test_gamepad_links():
    from procibattle import golf
    seen = {}

    def play(view, g, p):
        game = g["game"]
        yield from p.wake()
        game.begin(golf.Round(golf.course(5, "links", 3), [golf.Player("You")]))
        yield from p.until(lambda: game.state == "intro")
        for _ in range(12):
            yield
        yield from p.tap("a")
        yield from p.until(lambda: game.state == "aim")
        a = game.aim
        yield from p.hold(8, lx=1.0)
        seen["right"] = a - game.aim                            # to the right is a smaller heading
        yield from p.tap("lb")
        seen["shorter"] = game.club
        yield from p.tap("rb")
        seen["longer"] = game.club
        yield from p.tap("y")
        seen["map"] = game.map
        yield from p.tap("a")
        yield from p.until(lambda: game.power > 0.5)
        yield from p.tap("b")
        seen["back"] = game.meter
        yield from p.tap("a")
        yield from p.until(lambda: game.power > 0.6)
        yield from p.tap("a")
        yield from p.until(lambda: game.mark < 0.05)
        yield from p.tap("a")
        yield from p.until(lambda: game.state == "moving")
        seen["struck"] = game.round.strokes
        yield from p.tap("start")
        seen["paused"] = game.state
        yield from p.tap("b")
        seen["resumed"] = game.state

    harness.pad_run("larkmoor_links.py", play)
    check("gamepad: the stick aims right", 0.05 < seen["right"] < 0.5, seen)
    check("gamepad: LB and RB change club, Y is the map", seen["shorter"] == "wood3" and seen["longer"] == "driver"
          and seen["map"], seen)
    check("gamepad: A swings, B takes it back", seen["back"] is None and seen["struck"] == [1], seen)
    check("gamepad: Start pauses, B resumes", (seen["paused"], seen["resumed"]) == ("paused", "moving"), seen)


def test_mossmere_leap():
    """Mossmere Leap: the menu, a generated meadow level, running and jumping with the keys, a bonus block,
    a stomp, a fall into the void costing a life, the planner playing the level through, and the next stage."""
    seen = {}

    def start(view, g):
        game = g["game"]
        seen["menu"] = game.state == "menu"
        game.seed, game.movers = 4, False
        game.start(0)
        while not game.loader.run():
            pass
        game.begin(game.loader.result)
        lv = game.level
        seen["level"] = (game.state, lv.theme, bool(lv.route), len(game.foes) > 0, len(game.coins) > 10)
        seen["art"] = (len(game.pieces) >= 2 and game.hero.has("jump") and game.hero.has("climb")
                       and all(game.foe_sheets.values()))

    def run_right(view, g):
        game = g["game"]
        x = game.body.x
        g["keys"].add("right")
        for _ in range(30):
            game.step(1 / 60)
        seen["ran"] = game.body.x > x + 1.5 and game.body.on_ground
        g["keys"].add("space")
        y = top = game.body.y
        for _ in range(30):
            game.step(1 / 60)
            top = min(top, game.body.y)
        g["keys"].discard("space")
        g["keys"].discard("right")
        seen["jumped"] = y - top > 2.0

    def blocks_and_foes(view, g):
        game = g["game"]
        lv, b = game.level, game.body
        # a bonus block over the hero's head: jump into it
        c, r = int(b.x), int(b.y) - 3
        lv.grid[r][c] = "$"
        lv.blocks[(c, r)] = "coin"
        game.dynamic.append((c, r))
        coins = game.got["coins"]
        b.vx = 0.0
        g["keys"].add("space")
        for _ in range(40):
            game.step(1 / 60)
        g["keys"].discard("space")
        for _ in range(60):
            game.step(1 / 60)
        seen["block"] = lv.tile(c, r) == "U" and game.got["coins"] == coins + 1
        lv.grid[r][c] = "."                                     # (out of the planner's way)
        # a walker underfoot: land on it
        e = {"kind": "enemy", "type": "walker", "x": b.x, "y": b.y, "range": [b.x - 1, b.x + 1],
             "asset": "creatures/slime", "variant": "slime"}
        foe = g["P"].Foe(e)
        game.foes.append(foe)
        b.y -= 1.6
        b.vy, b.on_ground = 6.0, False
        for _ in range(20):
            game.step(1 / 60)
        seen["stomp"] = not foe.alive and game.got["foes"] >= 1

    def fall(view, g):
        game = g["game"]
        lives = game.lives
        game.body.y = game.level.height + 3
        for _ in range(int(1.6 * 60)):
            game.step(1 / 60)
        seen["fell"] = game.lives == lives - 1 and game.state == "play" and game.hearts == 3

    def autoplay(view, g):
        game = g["game"]
        game.autoplay = True
        game.spawn()
        for _ in range(int(240 * 60)):
            game.step(1 / 60)
            if game.state != "play":
                break
        seen["cleared"] = (game.state, game.body.x > game.level.goal[0] - 1)
        seen["score"] = game.score > 0

    def next_stage(view, g):
        g["tapped"].add("return")

    def stage_two(view, g):
        game = g["game"]
        while game.state == "loading" and not game.loader.run():
            pass
        if game.state == "loading":
            game.begin(game.loader.result)
        seen["stage2"] = (game.stage, game.theme, game.state)

    r = harness.run("mossmere_leap.py", frames=46, size=(960, 600),
                    save={2: shot("leap_menu.png"), 8: shot("leap_play.png"), 14: shot("leap_stomp.png"),
                          24: shot("leap_clear.png"), 44: shot("leap_cavern.png")},
                    script={3: [start], 5: [run_right], 10: [blocks_and_foes], 16: [fall], 18: [autoplay],
                            26: [next_stage], 30: [stage_two]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("leap ran", r.frames == 46)
    check("leap: the menu first", seen.get("menu"))
    check("leap: a meadow level with a route, foes and coins", seen.get("level") == ("play", "meadow", True, True,
                                                                                     True))
    check("leap: tiles, the hero's and the foes' sprites", seen.get("art"))
    check("leap: running and jumping", seen.get("ran") and seen.get("jumped"))
    check("leap: a bonus block gives a coin", seen.get("block"))
    check("leap: landing on a foe stomps it", seen.get("stomp"))
    check("leap: falling costs a life", seen.get("fell"))
    check("leap: the planner plays the level through", seen.get("cleared") == ("clear", True) and seen.get("score"))
    check("leap: on to stage 2, the cavern", seen.get("stage2") == (1, "cavern", "play"))
    for name in ("leap_menu.png", "leap_play.png", "leap_stomp.png", "leap_clear.png", "leap_cavern.png"):
        check(f"leap: {name} is drawn", busy(shot(name)) > 10)


def test_2d_mouse():
    """Mossmere Leap, Apexridge Racing and Saltreach Isles with keyboard and mouse: the on-screen thumbs take
    no fingers and aren't drawn, the mouse stays free (no look to lock), and the keys still drive."""
    seen = {}

    def leap(view, g):
        game, ctl = g["game"], g["ctl"]
        ctl.set_mode("mouse", save_it=False)
        game.seed, game.movers = 4, False
        game.start(0)
        while not game.loader.run():
            pass
        game.begin(game.loader.result)
        seen["leap_x"] = game.body.x

    def leap_ran(view, g):
        game = g["game"]
        seen["leap"] = (game.body.x > seen["leap_x"] + 1.0, not g["pad"].regions_on, not view.pointer_locked,
                        not g["jump_btn"].held)

    harness.run("mossmere_leap.py", frames=40, script={
        3: [leap], 5: [("keydown", "Right")], 6: [("down", 920, 500)], 30: [("keyup", "Right"), leap_ran],
        31: [("up", 920, 500)]}, save={29: shot("mossmere_mouse.png")})
    check("2d mouse: Mossmere runs on the keys; JUMP takes no finger; the mouse stays free",
          all(seen.get("leap", ())))

    def race(view, g):
        g["ctl"].set_mode("mouse", save_it=False)
        g["game"].start()

    def raced(view, g):
        seen["race"] = (g["game"].state != "menu", not g["pad"].regions_on, not view.pointer_locked)

    harness.run("apexridge_racing.py", frames=60, script={3: [race], 58: [raced]},
                save={57: shot("apexridge_mouse.png")})
    check("2d mouse: Apexridge races with the thumbs off", all(seen.get("race", ())))

    def sail(view, g):
        g["ctl"].set_mode("mouse", save_it=False)
        g["game"].start()

    def sailed(view, g):
        seen["sail"] = (g["game"].state != "menu", not g["pad"].regions_on, not view.pointer_locked)

    harness.run("saltreach_isles.py", frames=60, script={3: [sail], 58: [sailed]},
                save={57: shot("saltreach_mouse.png")})
    check("2d mouse: Saltreach sails with the thumbs off", all(seen.get("sail", ())))


def test_parlour():
    """Lamplight Parlour: the menu, then each table: patience (turning the stock, tapping cards home, the
    computer playing on), gem swap (a tap swap and a swipe), sudoku (a square and the number pad, then
    solving it), jigsaw (dragging a piece home, then the rest) and draughts against the computer."""
    seen = {}

    def patience(view, g):
        game = g["game"]
        seen["menu"] = game.state == "menu"
        game.seed = 41
        game.start("patience")
        while not game.loader.run():
            pass
        game.state = "menu"
        game.start("patience")
        seen["deck"] = len(game.deck.info["cards"]) == 52 and game.table.name == "patience"

    def patience_play(view, g):
        game = g["game"]
        t, k = game.table, game.table.g
        geo = t.geo
        game.tap(geo["xs"][0] + geo["cw"] / 2, geo["ytop"] + geo["ch"] / 2)
        seen["drew"] = len(k.waste) == 1
        moved = 0
        for _ in range(40):
            h = k.hint()
            if h is None:
                break
            if h == "draw":
                game.tap(geo["xs"][0] + geo["cw"] / 2, geo["ytop"] + geo["ch"] / 2)
                continue
            src, dst = h
            if src[0] == "waste":
                x, y = geo["xs"][1] + geo["cw"] * 0.4, geo["ytop"] + geo["ch"] / 2
            elif src[0] == "tab":
                x, y = geo["xs"][src[1]] + geo["cw"] / 2, t.pile_ys(src[1])[src[2]] + geo["ch"] * 0.1
            else:
                continue
            before = k.moves_made
            game.tap(x, y)
            moved += k.moves_made > before
        total = (sum(len(p) for p in k.tableau) + len(k.stock) + len(k.waste) + sum(len(f) for f in k.foundations))
        seen["tapped"] = moved >= 3 and total == 52
        t.auto = True
        home = sum(len(f) for f in k.foundations)
        for _ in range(600):
            t.update(0.2)
            if not t.auto:
                break
        seen["auto"] = sum(len(f) for f in k.foundations) > home or k.won()
        while k.history and len(k.history) > 20:
            k.undo()

    def gems(view, g):
        g["game"].start("gems")

    def gems_play(view, g):
        game = g["game"]
        t = game.table
        cs = t.cell

        def centre(rc):
            return t.bx + (rc[1] + 0.5) * cs, t.by + (rc[0] + 0.5) * cs
        a, b = t.m.moves()[0]
        game.tap(*centre(a))
        game.tap(*centre(b))
        seen["swap"] = t.m.score > 0 and t.moves == t.MOVES - 1
        a, b = t.m.moves()[0]
        game.drag(*centre(a), *centre(b))
        seen["swipe"] = t.moves == t.MOVES - 2 and not t.m.matches()

    def sudoku(view, g):
        g["game"].start("sudoku")

    def sudoku_play(view, g):
        game = g["game"]
        t = game.table
        cs = t.size / 9
        r, c = next((r, c) for r in range(9) for c in range(9) if not t.grid[r][c])
        game.tap(t.bx + (c + 0.5) * cs, t.by + (r + 0.5) * cs)
        v = t.p.solution[r][c]
        x0, y0, x1, y1 = t.key_rect(v)
        game.tap((x0 + x1) / 2, (y0 + y1) / 2)
        seen["entered"] = t.sel == (r, c) and t.grid[r][c] == v and not t.p.check(t.grid)

    def sudoku_finish(view, g):
        t = g["game"].table
        for r in range(9):
            for c in range(9):
                if not t.grid[r][c]:
                    t.sel = (r, c)
                    t.enter(t.p.solution[r][c])
        seen["solved"] = t.done

    def jigsaw(view, g):
        g["game"].start("jigsaw")

    def jigsaw_play(view, g):
        game = g["game"]
        t = game.table
        img = t.j.pieces[0]["image"]
        cx, cy = img.shape[1] / 2 * t.s, img.shape[0] / 2 * t.s
        i = next(i for i in reversed(t.order) if t.piece_at(t.pos[i][0] + cx, t.pos[i][1] + cy) == i)
        hx, hy = t.home(i)
        game.drag(t.pos[i][0] + cx, t.pos[i][1] + cy, hx + cx + 3, hy + cy - 2)
        seen["piece"] = t.placed[i] and t.pos[i] == [hx, hy] and sum(t.placed) == 1

    def jigsaw_finish(view, g):
        t = g["game"].table
        for i in range(len(t.placed)):
            if not t.placed[i]:
                t.pos[i] = list(t.home(i))
                t.drop(i)
        seen["jigsaw"] = t.done

    def draughts(view, g):
        game = g["game"]
        game.start("draughts")

    def draughts_play(view, g):
        game = g["game"]
        t = game.table
        sq = t.sq
        m = t.g.moves()[0]
        (r0, c0), (r1, c1) = m[0], m[-1]
        game.tap(t.bx + (c0 + 0.5) * sq, t.by + (r0 + 0.5) * sq)
        game.tap(t.bx + (c1 + 0.5) * sq, t.by + (r1 + 0.5) * sq)
        seen["moved"] = t.g.turn == 2 and t.g.board[r1][c1] == 1
        t.update(1.0)
        seen["reply"] = t.g.turn == 1 and len(t.g.history) == 2

    def back(view, g):
        g["game"].state = "menu"
        seen["back"] = True

    r = harness.run("parlour.py", frames=40, size=(960, 600),
                    save={2: shot("parlour_menu.png"), 8: shot("parlour_patience.png"), 14: shot("parlour_gems.png"),
                          20: shot("parlour_sudoku.png"), 27: shot("parlour_jigsaw.png"),
                          34: shot("parlour_draughts.png")},
                    script={3: [patience], 6: [patience_play], 10: [gems], 12: [gems_play], 16: [sudoku],
                            18: [sudoku_play], 21: [sudoku_finish], 23: [jigsaw], 25: [jigsaw_play],
                            28: [jigsaw_finish], 30: [draughts], 32: [draughts_play], 37: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("parlour ran", r.frames == 40)
    check("parlour: the menu first", seen.get("menu"))
    check("parlour: the deck is drawn", seen.get("deck"))
    check("parlour: the stock turns a card", seen.get("drew"))
    check("parlour: tapping cards moves them", seen.get("tapped"))
    check("parlour: the computer plays patience on", seen.get("auto"))
    check("parlour: gem swap by taps", seen.get("swap"))
    check("parlour: gem swap by a swipe", seen.get("swipe"))
    check("parlour: sudoku square and number pad", seen.get("entered"))
    check("parlour: sudoku solved", seen.get("solved"))
    check("parlour: a jigsaw piece snaps home", seen.get("piece"))
    check("parlour: the jigsaw is complete", seen.get("jigsaw"))
    check("parlour: draughts move", seen.get("moved"))
    check("parlour: the computer replies", seen.get("reply"))
    check("parlour: back to the menu", seen.get("back"))
    for name in ("parlour_menu.png", "parlour_patience.png", "parlour_gems.png", "parlour_sudoku.png",
                 "parlour_jigsaw.png", "parlour_draughts.png"):
        check(f"parlour: {name} is drawn", busy(shot(name)) > 10)


def _let_go(game):
    """Frames of a space game till the dock that has your ship lets go of it (faster than it's drawn)."""
    while game.sc.tow is not None:
        for _ in range(4):
            if game.sc.tow is not None:
                game.sc.step(1 / 30)
        yield


def _until(cond, seconds=15.0):
    """Frames of a driver (yield from this) until cond() holds, in real time: for what comes over the network."""
    end = time.monotonic() + seconds
    while not cond():
        if time.monotonic() > end:
            return False
        time.sleep(0.01)
        yield
    return True


def _online(k):
    """andopy_gui.net with its settings and its finding kept to this test. k: a number of the test's own."""
    from andopy_gui import net
    net._path = lambda: os.path.join(SHOTS, f"net{k}.json")
    net.FIND = 21000 + (os.getpid() * 7 + k) % 20000
    net._settings.clear()
    net._settings.update(name="Wren", relay="", password="", address="")
    return net


def _here(room):
    """The address of a room this program hosts."""
    return "127.0.0.1:" + (room.addresses[0].split(":") + ["47611"])[1]


class _Friend:
    """Somebody else in the room: a plain net.Room, and everything it has heard."""

    def __init__(self, room):
        self.room, self.got = room, []

    def hears(self, test=lambda m: True):
        """The latest message that passes test(message), or None."""
        self.got += [q[2] for q in self.room.events() if q[0] == "msg" and isinstance(q[2], dict)]
        return next((m for m in reversed(self.got) if test(m)), None)


def _press(module, label):
    """Presses the button of that name in the next frame's menu. Undone by the function it returns."""
    real = module.button

    def button(text, *a, **kw):
        real(text, *a, **kw)
        return str(text).split("##")[0] == label
    module.button = button
    return lambda: setattr(module, "button", real)


def test_parlour_boards():
    """Lamplight Parlour's reversi and four in a row: against the computer to the end, and two people at one
    screen, with nobody able to play somewhere the rules forbid."""
    seen = {}

    def tap(game, s):
        t = game.table
        x, y = t.corner(*s)
        game.tap(x + t.sq / 2, y + t.sq / 2)

    def play(view, g):
        game = g["game"]
        yield
        for name in ("reversi", "four"):
            game.start(name)
            while game.state != "play":
                yield
            yield
            t = game.table
            before = len(t.g.history)
            bad = (0, 0) if name == "reversi" else None
            if bad:
                tap(game, bad)
            seen[name, "refused"] = len(t.g.history) == before
            for n in range(1500):
                if t.done:
                    break
                if t.mine() and t.g.moves() != [None]:
                    m = t.g.moves()[0]
                    tap(game, m if name == "reversi" else (0, m))
                yield
                if n == 30:
                    yield f"{name}.png"
            seen[name, "over"] = t.done and t.g.winner() is not None
            yield
        for name in ("draughts", "reversi", "four"):            # two at one screen: both sides are played here
            t = game.table = g["MAKERS"][name](game, 5, g["FRIEND"])
            yield
            for n in range(4):
                m = t.g.moves()[-1]
                if name == "draughts":
                    tap(game, m[0])
                    tap(game, m[-1])
                else:
                    tap(game, m if name == "reversi" else (0, m))
                yield
            seen[name, "two"] = (len(t.g.history), t.status())
        yield "two.png"

    _pictures("parlour.py", play, "parlour", 4000)
    for name in ("reversi", "four"):
        check(f"parlour: {name} refuses a bad move", seen.get((name, "refused")), seen)
        check(f"parlour: {name} is played to its end", seen.get((name, "over")), seen)
    for name in ("draughts", "reversi", "four"):
        check(f"parlour: two play {name} at one screen", seen.get((name, "two"), (0,))[0] == 4, seen)
    for name in ("parlour_reversi.png", "parlour_four.png", "parlour_two.png"):
        check(f"parlour: {name} is drawn", busy(shot(name)) > 10)


def test_parlour_room():
    """Lamplight Parlour with friends, as the host: the lobby, a board game with somebody over the network whose
    moves are checked, one who comes in late, sudoku and a jigsaw together."""
    net, seen = _online(1), {}
    friends = []

    def play(view, g):
        game = g["game"]
        rules = g["B"]
        game.state = "lobby"
        yield
        yield "lobby.png"
        undo = _press(g["imgui"], "Host a game here")
        yield
        undo()
        room = game.room
        yield from _until(lambda: room.state == "open")
        at = _here(room)
        ada = _Friend(net.join("parlour/1", "Ada", at))
        friends.append(ada)
        yield from _until(lambda: len(room.people) == 2)
        game.choice["table"] = "reversi"
        yield "room.png"
        undo = _press(g["imgui"], "Start")
        yield
        undo()
        yield from _until(lambda: game.state == "play")
        yield from _until(lambda: ada.hears(lambda m: "table" in m))
        deal = ada.hears(lambda m: "table" in m)
        seen["dealt"] = deal and (deal["table"], deal["sides"])
        t = game.table
        no = {"no": deal["no"]}
        ada.room.send(dict(no, do={"move": [2, 3], "n": 0}))       # not Ada's turn
        yield from _until(lambda: False, 0.4)
        seen["turn"] = len(t.g.history) == 0
        m = t.g.moves()[0]
        x, y = t.corner(*m)
        game.tap(x + t.sq / 2, y + t.sq / 2)
        yield from _until(lambda: ada.hears(lambda q: "do" in q))
        seen["told"] = ada.hears(lambda q: "do" in q) == dict(no, do={"move": list(m), "n": 0})
        for bad in ({"move": [0, 0], "n": 1}, {"move": None, "n": 1}, {"move": [[[]]], "n": 1}, {"move": "x"}, 7, None,
                    [], {"move": list(t.g.moves()[0]), "n": 5}, {"move": {"a": 1}, "n": 1}, {"move": [3], "n": True}):
            ada.room.send(dict(no, do=bad))
        for bad in (3, [], "hello", {"table": "chess"}, {"do": 1}, {"look": 5, "no": 1}, {"lobby": True}):
            ada.room.send(bad)
        yield from _until(lambda: False, 0.5)
        seen["cheats"] = len(t.g.history) == 1 and game.table is t and game.state == "play"
        ada.room.send(dict(no, do={"move": list(t.g.moves()[0]), "n": 1}))
        yield from _until(lambda: len(t.g.history) == 2)
        seen["answered"] = len(t.g.history) == 2 and t.mine()
        bo = _Friend(net.join("parlour/1", "Bo", at))           # one who comes to watch
        friends.append(bo)
        yield from _until(lambda: bo.hears(lambda q: "table" in q))
        story = (bo.hears(lambda q: "table" in q) or {}).get("story") or []
        again = rules.Reversi()
        for q in story:
            again.play(tuple(q))
        seen["late"] = again.board == t.g.board
        yield "room_play.png"
        game.choice.update(table="sudoku", level="gentle")
        game.lay()
        yield
        t, no = game.table, {"no": game.game_no}
        r, c = next((r, c) for r in range(9) for c in range(9) if not t.grid[r][c])
        given = next((r, c) for r in range(9) for c in range(9) if t.grid[r][c])
        ada.room.send(dict(no, do=["put", r, c, t.p.solution[r][c]]))
        ada.room.send({"look": [r, c]}, key="look")
        yield from _until(lambda: t.grid[r][c] and 1 in t.eyes)
        seen["sudoku"] = t.grid[r][c] == t.p.solution[r][c] and t.eyes.get(1) == [r, c]
        was = [row[:] for row in t.grid]
        for bad in (["put", *given, 1], ["put", 9, 0, 1], ["put", -1, 0, 1], ["put", r, c, 11], ["put", 0.5, 0, 1]):
            ada.room.send(dict(no, do=bad))
        yield from _until(lambda: False, 0.4)
        seen["sudoku bad"] = t.grid == was
        yield "room_sudoku.png"
        game.choice.update(table="jigsaw", size="12 pieces")
        game.lay()
        yield
        yield
        t, no = game.table, {"no": game.game_no}
        for i in list(range(12)) + [3, 99, -1]:
            ada.room.send(dict(no, do=["home", i]))
        yield from _until(lambda: t.done)
        seen["jigsaw"] = t.done and "company" in g["CUPS"].done
        yield
        yield "room_jigsaw.png"
        game.leave_table()
        yield from _until(lambda: ada.hears(lambda q: "lobby" in q))
        seen["lobby"] = game.state == "lobby" and ada.hears(lambda q: "lobby" in q)
        game.lobby.leave()
        yield

    _pictures("parlour.py", play, "parlour", 9000)
    for q in friends:
        q.room.close(0)
    check("parlour room: the table is laid for both", seen.get("dealt") == ("reversi", [0, 1]), seen)
    for name in ("turn", "told", "cheats", "answered", "late", "sudoku", "sudoku bad", "jigsaw", "lobby"):
        check(f"parlour room: {name}", seen.get(name), seen)
    for name in ("parlour_lobby.png", "parlour_room.png", "parlour_room_play.png", "parlour_room_sudoku.png"):
        check(f"parlour room: {name} is drawn", busy(shot(name)) > 10)


def test_parlour_guest():
    """Lamplight Parlour with friends, as a guest: the board from the other side, a move that only counts once the
    host has said so, nonsense from the host, and the host leaving."""
    net, seen = _online(2), {}
    host = _Friend(net.host("parlour/1", "Ada", seats=4))

    def play(view, g):
        game = g["game"]
        yield from _until(lambda: host.room.state == "open")
        net.settings()["address"] = _here(host.room)
        game.lobby.open(net.join("parlour/1", "Wren", net.settings()["address"]))
        game.state = "lobby"
        yield from _until(lambda: game.room.state == "open")
        yield "guest_lobby.png"
        deal = {"table": "draughts", "seed": 4, "no": 1, "sides": [0, 1], "with": "friend"}
        host.room.send(deal)
        yield from _until(lambda: game.state == "play")
        t = game.table
        yield
        seen["side"] = t.side == 2 and t.flip and t.square_at(t.bx + 2, t.by + 2) == (7, 7)
        host.room.send({"no": 1, "do": {"move": [list(q) for q in t.g.moves()[0]], "n": 0}})
        yield from _until(lambda: t.g.turn == 2)
        m = t.g.moves()[0]
        for s in (m[0], m[-1]):
            x, y = t.corner(*s)
            game.tap(x + t.sq / 2, y + t.sq / 2)
        yield from _until(lambda: host.hears(lambda q: "do" in q))
        said = host.hears(lambda q: "do" in q)
        seen["asks"] = said == {"no": 1, "do": {"move": [list(q) for q in m], "n": 1}} and len(t.g.history) == 1
        host.room.send(said)
        yield from _until(lambda: len(t.g.history) == 2)
        seen["done"] = len(t.g.history) == 2
        yield "guest.png"
        for bad in ({"table": "sudoku", "seed": 1, "no": 2, "sides": [0, 1], "with": "nope"}, {"table": 4},
                    {"table": "four", "seed": "x", "no": 2, "sides": [0, 1]}, {"no": 1, "do": {"move": 3, "n": 2}},
                    {"table": "four", "seed": 1, "no": 2, "sides": 4, "with": 0}, [1], None):
            host.room.send(bad)
        yield from _until(lambda: False, 0.4)
        seen["nonsense"] = game.table is t and len(t.g.history) == 2
        host.room.close(0.2)
        yield from _until(lambda: game.state == "lobby")
        yield
        seen["over"] = game.state == "lobby" and game.room is None and game.lobby.error
        yield "guest_over.png"

    _pictures("parlour.py", play, "parlour", 6000, size=(400, 760))
    host.room.close(0)
    for name in ("side", "asks", "done", "nonsense", "over"):
        check(f"parlour guest: {name}", seen.get(name), seen)
    for name in ("parlour_guest_lobby.png", "parlour_guest.png", "parlour_guest_over.png"):
        check(f"parlour guest: {name} is drawn", busy(shot(name)) > 10)


def test_saltreach_isles():
    """Saltreach Isles: the menu, five generated islands with jetties and pads, a boat steered by AUTO to the
    next island's jetty (a delivery), a helicopter lifting off its pad on the collective, the floatplane
    taking off from the water, a crash and the rescue, the fishing fleet under way, and pausing."""
    seen = {}

    def start(view, g):
        game = g["game"]
        seen["menu"] = game.state == "menu"
        game.kind, game.weather = "rib", "calm"
        game.start(seed=3)
        while not game.loader.run():
            pass
        game.begin(game.loader.result)
        isl = game.islands
        seen["world"] = (game.state, len(isl), len(game.traffic), game.harbour.triangles > 500,
                         all(i.ground.triangles > 1000 for i in isl), game.trees is not None)
        seen["docks"] = all(i.height(*i.dock_end) < 0 and i.height(i.dock[0], i.dock[1]) > -1.0 for i in isl)
        seen["pads"] = all(i.pad[1] > 1.0 for i in isl)
        seen["job"] = game.job["to"] != game.home and game.job["what"] in game.msg
        seen["radio_job"] = game.radio.asked[-1:] == [("Control", game.radio.asked[-1][1])] \
            and game.islands[game.job["to"]].name in game.radio.asked[-1][1]

    def sail(view, g):
        game = g["game"]
        g["tapped"].add("t")
        game.step(1 / 30)
        seen["auto"] = game.auto
        first = game.job["to"]
        for _ in range(int(120 * 30)):
            game.step(1 / 30)
            if game.delivered:
                break
        seen["delivered"] = (game.delivered, game.home == first, game.earned > 0, game.job["to"] != first)
        heard = dict(game.radio.asked)
        seen["talked_in"] = f"{game.islands[first].name} harbour" in heard
        seen["paid_heard"] = any(who == "Control" and "shells" in line for who, line in game.radio.asked)
        seen.setdefault("heard", []).extend(game.radio.asked)
        seen["traffic"] = all(abs(b.speed) > 1.0 for b in game.traffic)

    def helm(view, g):
        g["game"].view = g["VIEWS"].index("cockpit")

    def heli(view, g):
        game = g["game"]
        game.view = 0
        game.board("light_heli")
        seen["on_pad"] = game.me.state == "parked" and game.me.altitude < 1.0
        g["keys"].add("w")
        for _ in range(int(4 * 30)):
            game.step(1 / 30)
        g["keys"].discard("w")
        seen["lifted"] = (game.me.state, game.me.altitude > 3.0)

    def floatplane(view, g):
        game = g["game"]
        game.board("floatplane")
        seen["on_water"] = game.ground(game.me.pos[0], game.me.pos[2])[1]
        g["tapped"].add("t")
        for _ in range(int(90 * 30)):
            game.step(1 / 30)
            if game.me.altitude > 40:
                break
        seen["flying"] = (game.me.state, game.me.altitude > 40)
        seen["airborne_heard"] = any(line in g["CONTROL"]["takeoff"] for _, line in game.radio.asked)
        game.view = 1

    def by_hand(view, g):
        """The floatplane flown on the keys: W opens the throttle, the up arrow lifts it off and climbs,
        the right arrow banks right and turns right on screen (the heading falls), the left one back."""
        game = g["game"]
        game.board("floatplane")
        game.auto = False
        g["keys"].update({"w", "up"})
        for _ in range(int(90 * 30)):
            game.step(1 / 30)
            if game.me.altitude > 25:
                break
        g["keys"].discard("up")
        seen["hand_climb"] = (game.me.state, game.me.altitude > 25)
        h0 = game.heading()
        g["keys"].add("right")
        for _ in range(int(3 * 30)):
            game.step(1 / 30)
        g["keys"].discard("right")
        dials, roll = game.dials(), game.cab.kit.state(game.cab.model, game.dials())
        seen["dials"] = (dials["roll"] > 0.05, dials["roll_stick"] >= 0, dials["altitude"] > 20, len(roll) > 5)
        seen["hand_right"] = (((game.heading() - h0 + 180) % 360) - 180 < -5, game.me.roll < -5)
        h0 = game.heading()
        g["keys"].add("left")
        for _ in range(int(5 * 30)):
            game.step(1 / 30)
        g["keys"].discard("left")
        g["keys"].discard("w")
        seen["hand_left"] = ((game.heading() - h0 + 180) % 360) - 180 > 5
        g["keys"].add("right")
        for _ in range(int(1.5 * 30)):
            game.step(1 / 30)
        g["keys"].discard("right")
        game.view = g["VIEWS"].index("cockpit")

    def aloft(view, g):
        game = g["game"]
        up = game.cam.up
        seen["leaning"] = (game.cam.fov == game.cab.model.meta["fov"], abs(float(up[1])) < 0.9999)

    def crash(view, g):
        game = g["game"]
        game.board("light_heli")
        game.me.pos[1] += 60.0
        game.me.state = "flying"
        game.me.lift = 0.0
        for _ in range(int(20 * 30)):
            game.step(1 / 30)
            if game.wreck_t is not None:
                break
        seen["crashed"] = game.wreck_t is not None and game.me.state in ("crashed", "ditched")
        seen["mayday"] = any(line in g["CONTROL"]["mayday"] for _, line in game.radio.asked)
        seen.setdefault("heard", []).extend(game.radio.asked)
        for _ in range(int(4 * 30)):
            game.step(1 / 30)
        seen["rescued"] = game.wreck_t is None and game.me.state == "parked"
        g["tapped"].add("p")
        game.step(1 / 30)
        seen["paused"] = game.state == "paused"
        g["tapped"].add("p")

    def resume(view, g):
        seen["resumed"] = g["game"].state == "play"

    r = harness.run("saltreach_isles.py", frames=30, size=(960, 600),
                    save={2: shot("saltreach_menu.png"), 6: shot("saltreach_boat.png"), 7: shot("saltreach_helm.png"),
                          10: shot("saltreach_heli.png"), 11: shot("saltreach_rotor.png"),
                          17: shot("saltreach_cockpit.png"),
                          13: shot("saltreach_floatplane.png"), 24: shot("saltreach_paused.png")},
                    script={3: [start], 5: [sail], 7: [helm], 8: [heli], 11: [helm], 12: [floatplane], 14: [by_hand],
                            18: [aloft, crash],
                            26: [resume]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("saltreach ran", r.frames == 30)
    check("saltreach: the menu first", seen.get("menu"))
    check("saltreach: five islands, the fleet, the jetties, pads and trees", seen.get("world") == (
        "play", 5, 3, True, True, True))
    check("saltreach: every jetty runs from the shore into the water", seen.get("docks"))
    check("saltreach: every helipad is on dry land", seen.get("pads"))
    check("saltreach: a load to carry to another island", seen.get("job"))
    check("saltreach: AUTO steers the boat to the jetty and the load is delivered", seen.get("auto")
          and seen.get("delivered") == (1, True, True, True))
    check("saltreach: the fishing fleet is under way", seen.get("traffic"))
    check("saltreach: the helicopter lifts off its pad", seen.get("on_pad") and seen.get("lifted") == ("flying", True))
    check("saltreach: the floatplane takes off from the water", seen.get("on_water")
          and seen.get("flying") == ("flying", True))
    check("saltreach: a crash, and you're fished out", seen.get("crashed") and seen.get("rescued"))
    check("saltreach: P pauses and resumes", seen.get("paused") and seen.get("resumed"))
    check("saltreach: Control gives out the load on the radio", seen.get("radio_job"))
    check("saltreach: the harbour talks you in, and Control pays", seen.get("talked_in") and seen.get("paid_heard"))
    check("saltreach: the boats and the mail plane chatter",
          any(who in ("Gull", "Stubborn", "Bluebell", "Mail plane") for who, _ in seen.get("heard", [])))
    check("saltreach: Control calls the take-off and the mayday", seen.get("airborne_heard") and seen.get("mayday"))
    check("saltreach: the cockpit leans with the plane, and its dials follow",
          seen.get("leaning") == (True, True) and seen.get("dials") == (True, True, True, True),
          (seen.get("leaning"), seen.get("dials")))
    for name in ("saltreach_menu.png", "saltreach_boat.png", "saltreach_heli.png", "saltreach_floatplane.png",
                 "saltreach_helm.png", "saltreach_rotor.png", "saltreach_cockpit.png",
                 "saltreach_paused.png"):
        check(f"saltreach: {name} is drawn", busy(shot(name)) > 10)
    check("saltreach: the up arrow lifts the floatplane off and climbs", seen.get("hand_climb") == ("flying", True))
    check("saltreach: the right arrow banks and turns right", seen.get("hand_right") == (True, True))
    check("saltreach: the left arrow turns left", seen.get("hand_left") is True)


def test_slow_loading():
    """On a slow phone a loader's time budget can run out on any step, the last one too, after the build has
    replaced the game's state (and its loader) with play: Cinderhill Vigil and Blockhaven go on into play."""
    from andopy_gui import procgen
    seen = {}
    real = procgen.Loader

    def slow(steps, title="Generating", budget=0.05):
        return real(steps, title, 0.0)          # every step overruns its budget

    def start_cinder(view, g):
        procgen.Loader = slow
        g["begin"](7)

    def cinder(view, g):
        seen["cinder"] = g["game"]["state"] == "play"

    def start_voxel(view, g):
        g["game"].update(state="loading", loader=slow(g["new_world"](g["menu"]["seed"]), "Making a world"))

    def voxel(view, g):
        seen["voxel"] = g["game"]["state"] == "play"

    try:
        harness.run("cinderhill_vigil.py", frames=60, script={2: [start_cinder], 58: [cinder]})
    finally:
        procgen.Loader = real
    check("slow loading: Cinderhill goes on into play", seen.get("cinder"))
    harness.run("voxel_survival.py", frames=120, script={2: [start_voxel], 118: [voxel]})
    check("slow loading: Blockhaven goes on into play", seen.get("voxel"))


def test_voxel_beasts():
    """Blockhaven's beasts: the stray won over with raw meat, at your heel and biting what comes for you; compies
    that bolt; a ceratopsian that charges only when struck."""
    seen = {}

    def start(view, g):
        g["game"]["state"] = "loading"
        g["game"]["loader"] = g["procgen"].Loader(g["new_world"](5), "x")

    def beasts(view, g):
        s, w = g["game"], g["game"]["world"]
        dog = next(m for m in s["mobs"] if m["kind"] == "dog")

        def run(seconds, until=None):
            for _ in range(int(seconds * 30)):
                s["hp"], s["food"] = 20.0, 20.0
                g["step"](1 / 30)
                if until and until():
                    return True
            return False

        def gap(m):
            return float(math.hypot(m["pos"][0] - s["pos"][0], m["pos"][2] - s["pos"][2]))

        def put(kind, dx, dz):
            x, z = int(s["pos"][0]) + dx, int(s["pos"][2]) + dz
            g["spawn_mob"](kind, np.array([x + 0.5, w.top(x, z), z + 0.5], np.float32))
            return s["mobs"][-1]

        seen["stray"] = not dog["tame"]
        g["use"](None, (dog, 1.0))
        seen["wary"] = not dog["tame"] and "meat" in s["msg"]
        g["give"]("raw_meat", 2)
        s["sel"] = next(k for k, slot in enumerate(s["inv"]) if slot and slot[0] == "raw_meat")
        g["use"](None, (dog, 1.0))
        seen["tame"] = (dog["tame"], g["count"]("raw_meat"))
        s["clock"] = 0.2
        cx, cz = int(s["centre"][0]) + 20, int(s["centre"][2])      # out in the open, past the village
        for x in range(cx - 9, cx + 12):
            for z in range(cz - 9, cz + 10):                         # flat grass to run about on
                y = w.top(cx, cz)
                w.set(x, y - 1, z, "grass")
                for up in range(8):
                    w.set(x, y + up, z, "air")
        s["pos"] = np.array([cx + 0.5, w.top(cx, cz), cz + 0.5], np.float32)
        dog["pos"] = s["pos"] + np.array([-7.0, 0.0, 3.0], np.float32)
        s["mobs"] = [m for m in s["mobs"] if m["kind"] in ("dog", "peasant", "merchant", "blacksmith")]
        seen["heels"] = run(8, lambda: gap(dog) < 3)
        zombie = put("zombie", 5, 0)
        seen["bites"] = run(8, lambda: zombie["hp"] < 18)
        zombie["state"], zombie["t"] = "die", 0.0
        s["mobs"].remove(zombie)
        s["mobs"].remove(dog)
        compy = put("compy", 3, 0)
        near = gap(compy)
        run(1.5)
        seen["bolts"] = gap(compy) > near + 1
        s["mobs"].remove(compy)
        big = put("ceratopsian", 4, 0)
        run(1.0)
        seen["peaceful"] = big["angry"] <= 0 and big["state"] in ("idle", "walk")
        g["strike"](big, 1.0, (0, 0, 0))
        seen["charges"] = run(6, lambda: big["state"] == "attack")
        dog["pos"] = s["pos"] + np.array([30.0, 5.0, 0.0], np.float32)
        s["mobs"].append(dog)
        big["angry"] = 0.0
        run(0.3)
        seen["turns_up"] = gap(dog) < 3
        for m, dx, dz in ((dog, 3.0, -1.2), (big, 5.5, 1.5)):       # where the picture can see them
            m["pos"] = s["pos"] + np.array([dx, 0.0, dz], np.float32)
        s["yaw"] = next(a for a in range(0, 360, 90) if not s.update(yaw=float(a)) and g["facing"]()[0] > 0.9)
        s["pitch"] = -12.0
        put("compy", 8, -2)

    harness.run("voxel_survival.py", frames=46, size=(960, 600), script={2: [start], 40: [beasts]},
                save={42: shot("voxel_beasts.png")})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("voxel: a stray that wants feeding", seen.get("stray") and seen.get("wary"))
    check("voxel: raw meat wins it over", seen.get("tame") == (True, 1))
    check("voxel: the dog comes to heel, and catches up", seen.get("heels") and seen.get("turns_up"))
    check("voxel: it bites the monsters that come for you", seen.get("bites"))
    check("voxel: compies bolt", seen.get("bolts"))
    check("voxel: a ceratopsian charges only when struck", seen.get("peaceful") and seen.get("charges"))


def _through_it(view, g, name, way, pos, face, frames=2):
    """Looks at a game's portal from where the player began, and walks through it. pos(): their feet; face(d): turns
    them that way."""
    m = way.matrix
    seen = {"stands": m is not None}
    if m is None:
        return seen
    to = m[:3, 3] - np.asarray(pos(), float)
    seen["near"], seen["level"] = math.hypot(to[0], to[2]), abs(to[1])
    for _ in range(frames):
        face(m[:3, 3] - np.asarray(pos(), float))
        yield
    seen["frame"] = np.asarray(way.view._wayback is not None)
    harness.key(view, "w", "down")
    for k in range(120):
        if way.gone:
            break
        face(m[:3, 3] + m[:3, 2] * -0.6 - np.asarray(pos(), float))
        yield
    seen["gone"], seen["after"] = way.gone, k
    return seen


def test_way_back():
    """The portal back to the hub, in the games that are walked about in: it's by where you begin, if they were opened
    from the hub and not otherwise, and through it the program's over."""
    picture = shot("hub_view.png")
    a = np.zeros((40, 64, 3), np.uint8)
    a[..., 0], a[..., 1], a[8:30, 10:50, 2] = 200, 120, 250
    pngio.write_png(picture, a)
    seen = {}

    def crypt(g):
        g["game"].update(state="loading", loading=("crypt", 3, 1), hp=100, gold=0, hard=0)

    def voxel(g):
        g["game"]["state"], g["game"]["loader"] = "loading", g["procgen"].Loader(g["new_world"](5), "x")

    def village(g):
        g["new_game"]("knight" if "knight" in g["CLASSES"] else next(iter(g["CLASSES"])))

    games = {
        "fps_crypt": (crypt, -1), "ashen_spiral": (lambda g: g["start_run"](), -1),
        "cinderhill_vigil": (lambda g: g["begin"](7), -1), "voxel_survival": (voxel, 0), "rpg_village": (village, 1)}
    for name, (begin, kind) in games.items():
        def play(view, g, name=name, begin=begin, kind=kind):
            s = g["game"]
            yield
            begin(g)
            while g["game"].get("state") != "play" or "pos" not in g["game"]:
                yield
            yield
            way = g["way"] if "way" in g else g["feet"].way
            seen[name] = {"on": way.on}
            if not way.on:
                seen[name]["stands"] = way.matrix is not None
                return

            def face(d):
                s = g["game"]
                if kind == -1:
                    s["yaw"], s["pitch"] = math.degrees(math.atan2(-d[0], -d[2])), 0.0
                elif kind == 1:
                    s["cam_yaw"] = math.degrees(math.atan2(-d[0], -d[2]))
                else:
                    for q in range(0, 360, 3):           # (whichever way its yaw goes)
                        s["yaw"], s["pitch"] = float(q), 0.0
                        if np.dot(g["facing"]()[[0, 2]], d[[0, 2]]) > 0.998 * math.hypot(d[0], d[2]):
                            break
            for key in ("foes", "mobs", "wolves", "bandits"):
                if key in s:
                    s[key] = []
            got = yield from _through_it(view, g, name, way, lambda: g["game"]["pos"], face)
            seen[name].update(got)
            check(f"way back: {name}: the window's closed for it", True)
            for _ in range(8):
                if not view.winfo_exists():
                    seen[name]["closed"] = True
                    break
                yield
        os.environ.update(ANDOPY_HUB="1", ANDOPY_HUB_PICTURE=picture)
        try:
            harness.run(name + ".py", frames=700, drive=play, save={})
        finally:
            del os.environ["ANDOPY_HUB"], os.environ["ANDOPY_HUB_PICTURE"]
        q = seen.get(name, {})
        check(f"way back: {name} has a portal by its start", q.get("stands") and 1.0 < q["near"] < 5.5
              and q["level"] < 0.8, q)
        check(f"way back: {name}: through it, and it's over", q.get("gone") and q.get("closed"), q)
        if name == "fps_crypt":
            harness.run(name + ".py", frames=300, drive=play)
            check("way back: there's none without the hub", seen[name] == {"on": False, "stands": False}, seen[name])


def test_way_back_by_hand():
    """The same portal in a headset: walked through with the stick, and stepped through across the room."""
    from andopy_gui import vr
    for how in ("stick", "room"):
        seen = {}

        def play(view, g):
            yield
            g["game"].update(state="loading", loading=("crypt", 3, 1), hp=100, gold=0, hard=0)
            while g["game"].get("state") != "play" or "pos" not in g["game"]:
                yield
            g["game"]["foes"] = []
            head = vr.Pretend(size=(320, 320))
            s, seen["quit"] = vr.start(view, head, samples=1), False
            s.quit = lambda: seen.update(quit=True)      # (there'd be no more frames)
            for _ in range(5):
                yield
            way, game = g["feet"].way, g["game"]
            m = way.matrix
            seen["stands"] = m is not None
            to = m[:3, 3] - game["pos"]
            if how == "room":                            # (right up to it first)
                game["pos"] = m[:3, 3] + m[:3, 2] * 0.5
                to = -m[:3, 2]
            game["yaw"], game["pitch"] = math.degrees(math.atan2(-to[0], -to[2])), 0.0
            for _ in range(4):
                yield
            seen["early"] = way.gone
            was = np.array(game["pos"], float)
            for k in range(150):
                if way.gone:
                    break
                if how == "stick":
                    head.stick[0] = (0.0, 1.0)
                else:
                    head.head = vr.Pose((0.0, 0.0, -0.02 * k), np.eye(3))
                yield
            seen["gone"], seen["moved"] = way.gone, float(np.linalg.norm(game["pos"] - was))
            vr.stop(view)
        os.environ["ANDOPY_HUB"] = "1"
        try:
            harness.run("fps_crypt.py", frames=500, drive=play)
        finally:
            del os.environ["ANDOPY_HUB"]
        check(f"way back by hand: through it ({how})", seen.get("gone") and not seen["early"] and seen["quit"], seen)
    check("way back by hand: it was your own steps", seen.get("moved", 9) < 0.7, seen)


def test_voyage_way_back():
    """The portal to the hub in a space game: in the hangar where you step out of your ship, clear of her."""
    seen = {}

    def play(view, g):
        game = g["game"]
        yield from _set_out(g, "pilot")
        yield from _made(game)
        while game._out() is False:
            yield
        yield from _made(game)
        way, d = game.way, game.deck
        m = way.matrix
        seen["stands"] = m is not None and game.way_deck is d
        d.folk = []
        seen["ship"] = game._in_ship((m[0, 3], m[2, 3]))
        seen["near"] = math.hypot(m[0, 3] - d.at[0], m[2, 3] - d.at[1])

        def face():
            d.yaw, d.pitch = math.atan2(m[0, 3] - m[0, 2] - d.at[0], m[2, 3] - m[2, 2] - d.at[1]), 0.0
        face()
        for _ in range(3):
            yield
        yield "way_back"
        harness.key(view, "w", "down")
        for _ in range(200):
            if way.gone:
                break
            face()
            yield
        seen["gone"] = way.gone
        for _ in range(5):
            if not view.winfo_exists():
                break
            yield
        seen["closed"] = not view.winfo_exists()
    os.environ["ANDOPY_HUB"] = "1"
    try:
        _pictures(VOYAGE, play, "voyage", 9000, size=(640, 360))
    finally:
        del os.environ["ANDOPY_HUB"]
    check("voyage: a portal in the hangar, clear of the ship", seen.get("stands") and not seen["ship"] and
          seen["near"] < 6.5, seen)
    check("voyage: through it, and it's over", seen.get("gone") and seen.get("closed"), seen)


def test_cinderhill_vigil():
    """Cinderhill Vigil: texel splatting (andopy_texel) draws the hill; walking, beacons, wisps, flares, dawn."""
    seen = {}

    def start(view, g):
        g["settings"]["pixel"] = 2
        g["begin"](7)

    def playing(view, g):
        game = g["game"]
        seen["playing"] = game["state"] == "play"
        st = game["splatter"].stats
        seen["splats"] = st["grid"] > 10000 and st["eye"] > 100
        seen["start"] = game["pos"].copy()
        game["yaw"] = 0.0                                    # facing -z: up over the summit

    def walked(view, g):
        game = g["game"]
        seen["walked"] = float(np.linalg.norm((game["pos"] - seen["start"])[[0, 2]])) > 1.0
        ground = game["scene"].bvh().ground(game["pos"][0], game["pos"][2])
        seen["on_ground"] = ground is not None and abs(game["pos"][1] - ground) < 0.2
        sp = game["splatter"]
        seen["probe_follows"] = sp.current[0] == sp.snap(g["cam"].position) or sp.pending is not None
        seen["version"], seen["captures"] = game["scene"].version, sp.stats["captures"]
        b = game["beacons"][0]
        g["kindle"](b)
        seen["lit_light"] = len(game["scene"].lights.points) == 1
        g["spawn_wisp"](game["pos"] + np.array([0.3, 0.0, 0.0], np.float32))       # touches you this step
        seen["kept_off"] = g["spawn_wisp"](b["pos"] + np.array([1.5, 0.0, 0.0], np.float32))

    def flared(view, g):
        game = g["game"]
        seen["touched"] = game["embers"] == 2
        w = seen["kept_off"]
        seen["pushed"] = float(np.linalg.norm((w["pos"] - game["beacons"][0]["pos"])[[0, 2]])) >= 4.9
        for dx in (2.0, -2.5):
            g["spawn_wisp"](game["pos"] + np.array([dx, 0.0, 1.0], np.float32))
        seen["flare"] = g["flare"]() >= 2 and g["flare"]() == 0       # then it has to recover

    def warded(view, g):
        game = g["game"]
        seen["ward_up"] = game["ward"].up and not g["raise_ward"]()      # R raised it; it can't stack
        seen["embers"] = game["embers"]
        g["spawn_wisp"](game["pos"] + np.array([0.4, 0.0, 0.0], np.float32))      # breaks on the ward

    def ward_held(view, g):
        game, ward = g["game"], g["game"]["ward"]
        near = [w for w in game["wisps"] if np.linalg.norm(w["pos"] - game["pos"]) < 1.5]
        seen["ward"] = (seen["ward_up"] and game["embers"] == seen["embers"] and ward.value < g["WARD"]
                        and ward.up and not near)

    def recaptured(view, g):
        game = g["game"]
        sp = game["splatter"]
        seen["relit"] = game["scene"].version > seen["version"] and sp.stats["captures"] > seen["captures"]
        seen["current"] = sp.current[1] == game["scene"].version
        b = game["beacons"][0]
        game["pos"] = b["pos"] + np.array([-6.0, 0.0, 0.0], np.float32)
        game["pos"][1] = game["scene"].bvh().ground(game["pos"][0], game["pos"][2])
        game["yaw"], game["pitch"] = -90.0, -8.0                # facing +x: at the lit beacon
        g["spawn_wisp"](b["pos"] + np.array([-1.0, 0.0, 7.0], np.float32))

    def smooth(view, g):
        g["settings"]["pixel"] = 0

    def last_beacons(view, g):
        game = g["game"]
        for b in game["beacons"]:
            if not b["lit"]:
                g["kindle"](b)
        seen["dawn"] = game["state"] == "dawn"

    def done(view, g):
        seen["won"] = g["game"]["state"] == "won"
        seen["sky"] = g["game"]["scene"].sky[0][2] > 0.8

    harness.run("cinderhill_vigil.py", frames=250, script={
        4: [start], 40: [playing, ("keydown", "w")], 70: [("keyup", "w"), walked], 72: [flared],
        74: [("keydown", "r")], 75: [("keyup", "r"), warded], 78: [ward_held], 100: [recaptured], 116: [smooth],
        120: [last_beacons], 249: [done]},
        save={3: shot("cinderhill_menu.png"), 69: shot("cinderhill_walk.png"), 79: shot("cinderhill_ward.png"),
              115: shot("cinderhill_beacon.png"), 118: shot("cinderhill_smooth.png"), 250: shot("cinderhill_dawn.png")})
    check("cinderhill: the vigil starts and the hill is splatted", seen.get("playing") and seen.get("splats"))
    check("cinderhill: you walk over the hill on the ground", seen.get("walked") and seen.get("on_ground"))
    check("cinderhill: the grid probe follows you", seen.get("probe_follows"))
    check("cinderhill: a beacon's light goes into the probes",
          seen.get("lit_light") and seen.get("relit") and seen.get("current"))
    check("cinderhill: a wisp's touch costs an ember; lit beacons keep wisps off",
          seen.get("touched") and seen.get("pushed"))
    check("cinderhill: a flare scatters the wisps near you, then recovers", seen.get("flare"))
    check("cinderhill: R raises the ward and a wisp breaks on it, not on an ember", seen.get("ward"))
    check("cinderhill: six beacons bring the dawn", seen.get("dawn") and seen.get("won") and seen.get("sky"))
    for name in ("cinderhill_menu.png", "cinderhill_walk.png", "cinderhill_ward.png", "cinderhill_beacon.png",
                 "cinderhill_smooth.png", "cinderhill_dawn.png"):
        check(f"cinderhill: {name} is drawn", busy(shot(name)) > 10)


def busy_texture(target):
    return float(target.read_pixels()[..., :3].astype(float).std())


def test_example_saves():
    """Thornbury, Blockhaven and Thistlewick keep their games: saved, started again and continued from the menu's
    own button."""
    def press(label):          # presses the menu's button of that name, for one frame
        def go(view, g):
            real = g["imgui"].button

            def button(text, *a):
                return real(text, *a) or text == label
            g["imgui"].button = button
            g["_real"] = real
        return go

    def release(view, g):
        g["imgui"].button = g["_real"]

    seen = {}

    def village(s):
        return {"cls": s["cls"], "gold": s["gold"], "hp": s["hp"], "pos": np.round(s["pos"], 1).tolist(),
                "pack": s["pack"], "xp": s["skills"].xp["mining"], "pet": s["pet"], "keys": sorted(s["keys"]),
                "inside": s["inside"], "box": s["st"].journal.state_of("strongbox"),
                "dead": [b["state"] == "dead" for b in s["bandits"]], "finds": len(s["finds"]), "calf": s["calf_state"]}

    def in_crypt(view, g):
        s = g["game"]
        s["st"].journal.start("strongbox")
        s.update(gold=88, hp=31, pack={"copper_ore": 3}, calf_state="home")
        s["skills"].add("mining", 50)
        s["bandits"][1].update(hp=0, state="dead")
        g["adopt"]("shepherd")
        g["go_inside"]("crypt")
        s["keys"].add("brass")
        g["save_game"]()
        seen["village"] = village(s)

    def village_back(view, g):
        g["_real_load"] = g["load_game"]

        def load():
            done = g["_real_load"]()
            seen["village_back"] = village(g["game"])
            return done
        g["load_game"] = load

    size = dict(size=(960, 540))
    a = harness.run("rpg_village.py", frames=32, script={
        24: [lambda view, g: g["new_game"]("rogue")], 30: [in_crypt]}, **size)
    b = harness.run("rpg_village.py", frames=60, keep_saves=True, save={20: shot("saves_village_menu.png"),
                                                                        58: shot("saves_village.png")},
                    script={22: [village_back, press("Continue")], 23: [release]}, **size)
    check("saves: Thornbury comes back in the crypt", seen["village"] == seen.get("village_back")
          and seen["village"]["inside"] == "crypt" and b.globals["game"]["state"] == "play" and a.frames == 32)

    def blocks(s):
        return {"seed": s["seed"], "inv": s["inv"][:4], "hp": s["hp"], "pos": np.round(s["pos"], 2).tolist(),
                "clock": round(s["clock"], 3), "xp": s["skills"].xp["mining"],
                "mobs": sorted((m["kind"], m["tame"]) for m in s["mobs"]),
                "built": s["world"].ids[seen["at"]].tolist(), "ids": int(s["world"].ids.astype(np.int64).sum())}

    def build(view, g):
        s = g["game"]
        x, z = int(s["pos"][0]) + 2, int(s["pos"][2])
        y = s["world"].top(x, z)
        for i in range(3):
            s["world"].set(x, y + i, z, "bricks")
        seen["at"] = (x, z, slice(y, y + 3))
        s["inv"][1] = ["iron_sword", 1]
        s["hp"], s["clock"], s["regen_t"] = 13.0, 0.3, 0.0       # (it saves on leaving too, a frame later)
        s["skills"].add("mining", 30)
        next(m for m in s["mobs"] if m["kind"] == "dog")["tame"] = True
        g["save_game"]()
        seen["blocks"] = blocks(s)

    def seeded(view, g):
        g["menu"]["seed"] = 5

    def blocks_ready(view, g):
        while not g["game"]["loader"].run():
            pass
        seen["blocks_back"] = blocks(g["game"])

    a = harness.run("voxel_survival.py", frames=200, script={2: [seeded, press("Start")], 3: [release],
                                                             199: [build]}, **size)
    check("saves: Blockhaven starts", a.globals["game"]["state"] == "play")
    b = harness.run("voxel_survival.py", frames=30, keep_saves=True, save={2: shot("saves_blocks_menu.png"),
                                                                           29: shot("saves_blocks.png")},
                    script={3: [press("Continue")], 4: [release, blocks_ready]}, **size)
    check("saves: Blockhaven's world comes back block for block", seen.get("blocks") == seen.get("blocks_back"))

    def quest(view, g):
        game = g["game"]
        game.gold = 432
        seen["quest"] = game.save(), game.map.id, list(game.pos)

    a = harness.run("thistlewick_saga.py", frames=30, script={29: [quest]}, **size)
    b = harness.run("thistlewick_saga.py", frames=30, keep_saves=True, save={2: shot("saves_saga_menu.png")},
                    script={2: [lambda view, g: seen.update(asked=g["game"].choosing)],
                            3: [press_in_jrpg("Continue")]}, **size)
    game = b.globals["game"]
    check("saves: Thistlewick offers Continue and goes on", seen.get("asked") and game.gold == 432
          and (True, game.map.id, list(game.pos)) == seen["quest"])


def press_in_jrpg(label):
    """Presses a button of a jrpg2d game's title screen (its ImGui is the module's, not the program's)."""
    def go(view, g):
        from andopy_gui import imgui
        real = imgui.button

        def button(text, *a):
            hit = real(text, *a) or text == label
            if text == label:
                imgui.button = real
            return hit
        imgui.button = button
    return go


# --------------------------------------------------------------------------- gamepads

def test_gamepad_crypt():
    seen = {}

    def play(view, g, p):
        s, ctl = g["game"], g["ctl"]
        seen["touch"] = ctl.touch
        yield from p.wake()                            # the main button is what's chosen to begin with
        seen["menu"] = p.state.active and not ctl.touch and g["ui"].io.nav_visible
        yield from p.tap("a")
        yield from p.until(lambda: s.get("state") == "play")
        yield
        at, yaw = np.array(s["pos"]), s["yaw"]
        yield from p.hold(12, ly=-0.6)
        step = float(np.linalg.norm(s["pos"] - at))
        yield from p.hold(12, ly=-1.0)
        seen["analog"] = 0 < step < 0.8 * float(np.linalg.norm(s["pos"] - at)) or step
        yield from p.hold(10, rx=1.0)
        seen["look"] = yaw - s["yaw"]
        p.axes(rt=1.0)
        yield
        yield
        seen["fire"] = s["cool"] > 0
        p.axes()
        yield from p.tap("b")
        seen["ward"] = s["ward"].up
        seen["prompt"] = ctl.prompt("@use", "F", "USE")
        harness.touch(view, "down", 100, 200)
        yield
        yield
        seen["finger"] = ctl.touch, ctl.prompt("@use", "F", "USE")
        harness.touch(view, "up", 100, 200)
        yield from p.hold(3, lx=1.0)
        seen["back"] = ctl.touch
        harness.pad(view, "gone")
        yield
        yield
        seen["gone"] = p.state.connected, ctl.touch

    harness.pad_run("fps_crypt.py", play)
    check("gamepad: it works the crypt's menu, and hides the thumbs", seen["touch"] and seen["menu"], seen)
    check("gamepad: the left stick walks, slower part of the way", seen["analog"] is True, seen)
    check("gamepad: the right stick looks right", seen["look"] > 20, seen)
    check("gamepad: RT fires and B raises the ward", seen["fire"] and seen["ward"], seen)
    check("gamepad: prompts name its button until a finger's down", seen["prompt"] == "X"
          and seen["finger"] == (True, "USE") and seen["back"] is False, seen)
    check("gamepad: unplugged, the thumbs are back", seen["gone"] == (False, True), seen)


def test_gamepad_mouse_mode():
    """With keyboard and mouse controls: the gamepad plays beside them, and Start frees nothing that's needed."""
    seen = {}

    def play(view, g, p):
        s, ctl = g["game"], g["ctl"]
        ctl.set_mode("mouse", save_it=False)
        yield from p.wake()
        yield from p.tap("a")
        yield from p.until(lambda: s.get("state") == "play")
        yield
        yaw, at = s["yaw"], np.array(s["pos"])
        yield from p.hold(10, rx=1.0)
        seen["look"] = yaw - s["yaw"]
        yield from p.hold(10, ly=-1.0)
        seen["walk"] = float(np.linalg.norm(s["pos"] - at))
        harness.key(view, "w", "down")
        yield
        yield
        seen["keys"] = p.state.active
        harness.key(view, "w", "up")
        yield

    harness.pad_run("fps_crypt.py", play)
    check("gamepad: with keyboard and mouse controls it still looks and walks", seen["look"] > 20
          and seen["walk"] > 0.3 and seen["keys"] is False, seen)


def test_gamepad_race():
    seen = {}

    def play(view, g, p):
        game = g["game"]
        yield from p.wake()
        yield from p.tap("a")
        yield from p.until(lambda: game.state == "intro")
        yield
        yield from p.tap("a")
        yield from p.until(lambda: game.state == "countdown", 20)
        p.axes(rt=0.5, lx=0.5)
        for _ in range(12):
            yield
        seen["half"] = game.controls(0.0)
        p.axes(rt=1.0, lx=-1.0)
        for _ in range(20):
            yield
        seen["full"] = game.controls(0.0)
        p.axes(lt=1.0)
        yield
        yield
        seen["brake"] = game.controls(0.0)[1]
        p.axes()
        harness.pad(view, "down", "ls")
        yield
        yield
        seen["hand"] = game.handbrake()
        harness.pad(view, "up", "ls")
        yield
        yield
        seen["hand off"] = game.handbrake()
        yield from p.tap("start")
        seen["paused"] = game.state
        yield from p.tap("b")
        seen["resumed"] = game.state

    harness.pad_run("apexridge_racing.py", play)
    t, b, steer = seen["half"]
    check("gamepad: half a trigger is half the throttle, half a stick part of the lock", 0.4 < t < 0.6 and b == 0
          and 0.2 < steer < 0.6, seen)
    check("gamepad: all of them is all of it", seen["full"][0] == 1.0 and seen["full"][2] == -1.0
          and seen["brake"] == 1.0, seen)
    check("gamepad: a stick pressed in is the handbrake", seen["hand"] and not seen["hand off"], seen)
    check("gamepad: Start pauses the race and B goes on", seen["paused"] == "paused"
          and seen["resumed"] == "countdown", seen)


def test_gamepad_leap_and_isles():
    seen = {}

    def leap(view, g, p):
        game = g["game"]
        yield from p.wake()
        yield from p.tap("a")
        yield from p.until(lambda: game.state == "play")
        for _ in range(20):
            yield
        x, y = game.body.x, game.body.y
        p.axes(hx=1.0)
        for _ in range(12):
            yield
        seen["run"] = game.body.x - x
        p.axes()
        harness.pad(view, "down", "a")
        top = y
        for _ in range(12):
            yield
            top = max(top, game.body.y, 2 * y - game.body.y)
        harness.pad(view, "up", "a")
        seen["jump"] = top - y
        yield from p.tap("start")
        seen["paused"] = game.state
        yield from p.tap("a")                          # Resume is chosen
        seen["resumed"] = game.state

    def isles(view, g, p):
        game = g["game"]
        yield from p.wake()
        yield from p.tap("a")
        yield from p.until(lambda: game.state == "play")
        p.axes(rt=1.0, lx=0.6)
        for _ in range(30):
            yield
        seen["stick"], seen["up"] = g["stick"].value, g["up_btn"].held
        p.axes()
        yield from p.tap("start")
        seen["isles"] = game.state
        yield from p.tap("b")
        seen["isles_on"] = game.state

    harness.pad_run("mossmere_leap.py", leap)
    harness.pad_run("saltreach_isles.py", isles)
    check("gamepad: the d-pad runs and A jumps in Mossmere", seen["run"] > 0.3 and seen["jump"] > 0.3, seen)
    check("gamepad: Start pauses, A resumes", (seen["paused"], seen["resumed"]) == ("paused", "play"), seen)
    check("gamepad: Saltreach's stick and throttle", 0.3 < seen["stick"][0] < 0.7 and seen["up"]
          and (seen["isles"], seen["isles_on"]) == ("paused", "play"), seen)


def test_gamepad_pointer():
    """The strategy games: the left stick moves a pointer, A clicks, X orders, the right stick scrolls."""
    seen = {}

    def rts(view, g, p):
        w = g["world"]
        yield from p.wake()
        yield from p.tap("a")
        yield from p.until(lambda: w.get("frame") is not None and g["alive"](w["units"]))
        yield
        at = p.state.pointer
        yield from p.hold(6, lx=1.0, ly=-0.5)
        seen["moved"] = at is not None and p.state.pointer[0] > at[0] + 20 and p.state.pointer[1] < at[1]
        yield from p.tap("y")
        seen["army"] = len(w["selected"])
        p.state.pointer = (300.0, 130.0)
        yield from p.tap("x")
        seen["orders"] = sum(1 for u in w["selected"] if u.get("goal") is not None)
        target, zoom = list(w["target"]), w["zoom"]
        yield from p.hold(10, rx=1.0)
        seen["pan"] = w["target"][0] - target[0]
        yield from p.hold(10, rt=1.0)
        seen["zoom"] = w["zoom"] / zoom
        harness.mouse(view, "motion", 10, 10)
        yield

    def galaxy(view, g, p):
        game = g["game"]
        yield from p.wake()
        yield from p.tap("a")
        yield from p.until(lambda: game.state == "play")
        yield
        yield from p.tap("y")
        seen["galaxy"] = game.mode

    def works(view, g, p):
        yield from p.until(lambda: g["game"]["t"] > 0.1)
        d = g["game"]["dir"]
        p.state.pointer = (300.0, 200.0)
        yield from p.hold(3, lx=1.0)
        n = len(g["game"]["works"].pieces)
        yield from p.tap("a")
        yield from p.tap("x")
        seen["works"] = g["game"]["dir"] != d or n

    harness.pad_run("rts_skirmish.py", rts, size=(640, 360))
    harness.pad_run("galactic_dominion.py", galaxy, size=(640, 360))
    harness.pad_run("factory_2d.py", works, size=(640, 360))
    check("gamepad: a pointer in the skirmish, and Y takes the whole army", seen["moved"] and seen["army"] > 0, seen)
    check("gamepad: X orders the army off", seen["orders"] > 0, seen)
    check("gamepad: the right stick scrolls and RT zooms in", seen["pan"] > 0 and seen["zoom"] < 0.95, seen)
    check("gamepad: Y shows the galaxy", seen["galaxy"] == "galaxy", seen)
    check("gamepad: X turns the next piece in the works", seen["works"] is True, seen)


def test_gamepad_village_and_blocks():
    seen = {}

    def village(view, g, p):
        s = g["game"]
        yield from p.until(lambda: s.get("state") == "menu" and s["loader"].done)
        yield from p.wake()
        yield from p.tap("a")
        yield from p.until(lambda: s["state"] != "menu", 30)
        s["box"].conv, s["talking"] = None, None
        yield
        at = np.array(s["pos"])
        yield from p.hold(15, ly=-1.0)
        seen["village"] = float(np.linalg.norm(s["pos"] - at))
        yield from p.tap("y")
        seen["bag"] = bool(s["bag"])
        yield from p.tap("b")
        seen["bag_shut"] = not s["bag"]
        yield from p.tap("rt")
        seen["swing"] = s["attack"] is not None

    def blocks(view, g, p):
        s = g["game"]
        yield from p.wake()
        yield from p.tap("a")
        yield from p.until(lambda: s["state"] == "play")
        yield
        sel = s["sel"]
        yield from p.tap("rb")
        seen["hotbar"] = s["sel"] - sel
        yield from p.tap("y")
        seen["blocks_bag"] = bool(s["bag"])
        yield from p.tap("y")
        seen["blocks_shut"] = not s["bag"]
        p.axes(rt=1.0)
        yield
        yield
        seen["mine"] = g["mine_btn"].held
        p.axes()
        yield

    harness.pad_run("rpg_village.py", village)
    harness.pad_run("voxel_survival.py", blocks)
    check("gamepad: Thornbury: walk, the bag and back, a swing", seen["village"] > 0.5 and seen["bag"]
          and seen["bag_shut"] and seen["swing"], seen)
    check("gamepad: Blockhaven: RB the next item, Y the bag, RT mines", seen["hotbar"] == 1 and seen["blocks_bag"]
          and seen["blocks_shut"] and seen["mine"], seen)


def test_gamepad_tales():
    """The tales, the parlour, the saga, the dungeon under the spiral and the vigil."""
    seen = {}

    def tales(view, g, p):
        s = g["game"]
        yield from p.wake()
        yield from p.tap("a")
        yield from p.until(lambda: s["state"] == "play", 30)
        for _ in range(4):
            yield
        if s["box"].open_now:
            s["box"].conv = None
        yield from p.tap("y")
        seen["tale_ward"] = s["ward"].up

    def parlour(view, g, p):
        game = g["game"]
        yield from p.wake()
        yield from p.tap("a")
        yield from p.until(lambda: game.state == "play")
        yield
        yield
        seen["table"] = game.table.name, p.state.pointer is not None
        yield from p.tap("b")
        seen["tables"] = game.state

    def saga(view, g, p):
        game = g["game"]
        yield from p.until(lambda: game.map is not None and game.mode == "map" and p.state.playing)
        at = list(game.pos)
        for ax in ({"lx": 1.0}, {"lx": -1.0}, {"ly": 1.0}, {"ly": -1.0}):
            yield from p.hold(12, **ax)
            if list(game.pos) != at:
                break
        seen["saga"] = list(game.pos) != at
        yield from p.tap("y")
        seen["party"] = game.mode
        yield from p.tap("b")
        seen["party_shut"] = game.mode

    def spiral(view, g, p):
        s = g["game"]
        yield from p.wake()
        yield from p.tap("a")
        yield from p.until(lambda: s["state"] == "play")
        yield
        yield from p.tap("rt")
        seen["spiral"] = g["use_word"]()

    def vigil(view, g, p):
        s = g["game"]
        yield from p.wake()
        yield from p.tap("a")
        yield from p.until(lambda: s.get("state") == "play")
        yield
        yield from p.tap("rt")
        yield from p.tap("b")
        seen["vigil"] = s["flare"] > 0, s["ward"].up

    for name, play in (("lanternwick_tales", tales), ("parlour", parlour), ("thistlewick_saga", saga),
                       ("ashen_spiral", spiral), ("cinderhill_vigil", vigil)):
        harness.pad_run(name + ".py", play)
    check("gamepad: Lanternwick's ward is on Y", seen["tale_ward"], seen)
    check("gamepad: a pointer at the parlour's tables, B leaves one", seen["table"][1]
          and seen["tables"] == "menu", seen)
    check("gamepad: Thistlewick: walk, Y the party, B back", seen["saga"] and seen["party"] == "party"
          and seen["party_shut"] == "map", seen)
    check("gamepad: the spiral's prompts name the gamepad's button", seen["spiral"] == "X", seen)
    check("gamepad: the vigil's flare and ward", seen["vigil"] == (True, True), seen)


def test_gamepad_layer():
    """The parts by themselves: dead zones, bindings, saved settings, a made-up source."""
    from andopy_gui import gamepad
    st = gamepad.State({"lx": 0.1, "ly": 0.05, "rx": 0.8, "ry": 0.8}, {"a"})
    x, y = st.stick("r")
    check("gamepad: a resting stick is at rest", st.stick("l") == (0.0, 0.0))
    check("gamepad: a stick never goes past 1", 0.99 < math.hypot(x, y) <= 1.0001, (x, y))

    class View:
        pass
    g = gamepad.Gamepad(View())
    try:
        g.bind({"z": "space"})
        check("gamepad: an unknown button is an error", False)
    except ValueError:
        pass
    old = os.environ.get("ANDOPY_WORKSPACE")
    os.environ["ANDOPY_WORKSPACE"] = tempfile.mkdtemp()
    try:
        gamepad._settings.clear()
        gamepad.settings().update(look=1.7, invert=True)
        gamepad.save_settings()
        gamepad._settings.clear()
        check("gamepad: the look's speed is remembered", gamepad.settings() == {"look": 1.7, "invert": True})
    finally:
        shutil.rmtree(os.environ.pop("ANDOPY_WORKSPACE"))
        if old is not None:
            os.environ["ANDOPY_WORKSPACE"] = old
        gamepad._settings.clear()


def _pausing(example, start, clock, leave, playing, lost=False, on=None, before=None, kept=None, size=(480, 270)):
    """Plays an example into its pause and out again by every way there is (P, Esc, a gamepad's Start and the II
    button), checks that nothing moves on meanwhile, then leaves, and goes on with what was kept if it keeps anything.
    start, leave, on: the names of the buttons that begin, leave and go on; clock(g): something that runs as play
    does; playing(g): whether it's in play; before(g): done before leaving; kept(g): what should come back."""
    from andopy_gui import imgui
    name, seen = example.split(".")[0], {}

    def drive(view, g):
        from andopy_gui import gamepad

        def wait(cond, n=900):
            for _ in range(n):
                if cond():
                    return
                yield
            raise TimeoutError(f"{example}: waited {n} frames")

        def click(label):
            undo = _press(imgui, label)
            yield
            undo()
            yield

        def frames(n):
            for _ in range(n):
                yield

        def still():
            was = clock(g)
            yield from frames(4)
            return pause.on and clock(g) == was

        yield from frames(3)
        ctl = gamepad.layer(view).controls
        pause = g["pause"] if "pause" in g else g["game"].pause
        ctl.set_mode("mouse", save_it=False)
        yield from click(start)
        yield from wait(lambda: playing(g))
        yield from frames(4)
        was = clock(g)
        yield from frames(4)
        seen["runs"] = clock(g) != was
        for key in ("p", "Escape") if pause.keys else ():
            harness.key(view, key)
            yield from frames(2)
            seen[key] = yield from still()
            harness.key(view, key)
            yield from frames(3)
            seen[key] = seen[key] and not pause.on
        ctl.set_mode("touch", save_it=False)
        yield from frames(2)
        x0, y0, x1, y1 = pause.button.rect()
        harness.touch(view, "down", (x0 + x1) / 2, (y0 + y1) / 2)
        yield
        harness.touch(view, "up", (x0 + x1) / 2, (y0 + y1) / 2)
        yield
        seen["II"] = yield from still()
        yield from click("Resume")
        seen["II"] = seen["II"] and not pause.on
        if not ctl.lock_wanted:                 # the mouse can click it too
            ctl.set_mode("mouse", save_it=False)
            for kind, b in (("motion", 0), ("press", 1), ("release", 1)):
                harness.mouse(view, kind, (x0 + x1) / 2, (y0 + y1) / 2, b=b)
                yield from frames(2)
            seen["II by mouse"] = yield from still()
            pause.close()
        if not ctl.pads.menu_binds:
            harness.pad(view, "axes", {"lx": 0.45})
            yield from frames(3)
            harness.pad(view, "axes", {})
            yield from frames(3)
            for held in ("down", "up"):
                harness.pad(view, held, "start")
                yield from frames(3)
            seen["Start"] = yield from still()
            harness.pad(view, "gone")
            yield from frames(2)
        if before is not None:
            pause.close()
            yield from frames(2)
            before(g)
            yield from frames(3)
        want = kept(g) if kept is not None else None
        pause.open()
        yield from frames(2)
        yield from click(leave)
        if lost:
            seen["asks"] = pause.asking and playing(g)
            yield from click(leave)
        yield from frames(3)
        seen["left"] = not pause.on and not playing(g)
        if on is not None:
            yield from click(on)
            yield from wait(lambda: playing(g))
            yield from frames(2)
            seen["back"] = kept(g) == want
            seen["kept"] = (want, kept(g))
    harness.run(example, frames=4000, size=size, drive=drive)
    bad = {k: v for k, v in seen.items() if v is False}
    check(f"{name}: pauses, stands still, and lets you leave" + (" and come back" if on else ""), not bad, seen)


def test_pause_dungeons():
    """The first-person games' pause, and the runs they keep."""
    _pausing("fps_crypt.py", "Descend", lambda g: g["game"]["time"], "Leave the crypt",
             lambda g: g["game"]["state"] == "play", lost=True, on="Continue",
             kept=lambda g: [g["game"][k] for k in ("seed", "variant", "depth", "hard")])
    _pausing("ashen_spiral.py", "Descend", lambda g: g["game"]["time"], "Leave for the Sanctum",
             lambda g: g["game"]["state"] == "play", lost=True, on="Go on with the run",
             kept=lambda g: (g["run"]["seed"], g["run"]["weapon"]["name"], g["run"]["flasks"], g["game"]["variant"]))
    _pausing("cinderhill_vigil.py", "Begin the vigil", lambda g: g["game"]["time"], "Leave the hill",
             lambda g: g["game"]["state"] == "play", lost=True)


def test_pause_village():
    """Thornbury's pause, and leaving it for the menu and coming back."""
    def rich(g):
        g["game"]["gold"] = 77
    _pausing("rpg_village.py", "Begin", lambda g: g["game"]["weather_t"], "Leave Thornbury",
             lambda g: g["game"]["state"] == "play", on="Continue", before=rich, kept=lambda g: g["game"]["gold"])


def test_pause_blocks():
    """Blockhaven's pause, and leaving the world and coming back."""
    def dig(g):
        g["game"]["world"].set(3, 40, 3, "planks")
    _pausing("voxel_survival.py", "Start", lambda g: g["game"]["time"], "Leave the world",
             lambda g: g["game"]["state"] == "play", on="Continue", before=dig,
             kept=lambda g: (g["game"]["seed"], g["game"]["world"].get(3, 40, 3)))


def test_pause_commanders():
    """The strategy games' pause; Galactic Dominion keeps its whole war."""
    _pausing("rts_skirmish.py", "Open field", lambda g: g["world"].get("time"), "Leave the battle",
             lambda g: "loader" in g["gpu"] and g["gpu"]["loader"].done, lost=True)

    def richer(g):
        g["game"].world.player.alloy = 4321.0
        g["game"].world.time = 104.0

    def state(g):
        w = g["game"].world
        return int(w.time) // 10, len(w.player.units()), int(w.player.alloy) // 100, [f.name for f in w.factions]
    _pausing("galactic_dominion.py", "Begin", lambda g: g["game"].world and g["game"].world.time, "Leave the galaxy",
             lambda g: g["game"].state == "play", on="Continue", before=richer, kept=state)


def test_pause_tale():
    """Lanternwick Tales' pause, a tale left and taken up again, and another begun after one ends."""
    from andopy_gui import imgui

    def go(g):
        g["travel"]("wilds" if "wilds" in g["PLACES"] else list(g["PLACES"])[1])
        g["game"]["st"].gold = 55
        g["raise_ward"]()

    def clock(g):
        if not g["game"]["ward"].up:
            g["game"]["ward"].charge = 0
            g["game"]["ward"].cast()
        return g["game"]["ward"].left
    _pausing("lanternwick_tales.py", "Begin", clock, "Leave the tale", lambda g: g["game"]["state"] == "play",
             on="Continue", before=go,
             kept=lambda g: (g["game"]["at"], g["game"]["st"].gold, g["game"]["ch"]["title"], g["game"]["calling"]))
    seen = {}

    def drive(view, g):
        yield
        g["begin"]()
        yield
        g["game"].update(state="ending", ending={"title": "Home", "text": "The end."})
        yield
        for label in ("Another tale", "Begin"):
            undo = _press(imgui, label)
            yield
            undo()
            yield
        seen["state"] = g["game"]["state"]
    harness.run("lanternwick_tales.py", frames=60, size=(480, 270), drive=drive)
    check("lanternwick: another tale begins after an ending", seen["state"] == "play", seen)


def test_pause_keys():
    """P and Esc stop the games with a pause of their own, and the same key goes on: it isn't one press for both."""
    for example in ("mossmere_leap.py", "saltreach_isles.py", "apexridge_racing.py"):
        seen = []

        def drive(view, g):
            game = g["game"]
            yield
            g["ctl"].set_mode("mouse", save_it=False)
            game.start()
            while game.state not in ("play", "race", "countdown"):
                if game.state == "intro":
                    game.intro.skip()
                yield
            yield
            for k in ("p", "p", "Escape", "Escape"):
                harness.key(view, k)
                yield
                yield
                seen.append(game.state == "paused")
        harness.run(example, frames=3000, size=(480, 270), drive=drive)
        check(f"{example}: P and Esc pause and go on", seen == [True, False, True, False], seen)


def test_pause_golf():
    """Larkmoor Links paused in the flight over a hole, before the first stroke, in a swing and as the ball flies:
    the world is drawn as it was, and the round goes on from there."""
    seen = {}

    def drive(view, g):
        game = g["game"]
        yield
        g["ctl"].set_mode("mouse", save_it=False)
        game.new_round()

        def pause(what):
            harness.key(view, "p")
            for _ in range(3):
                yield
            seen[what] = game.state == "paused" and game.resume_to == what
            harness.key(view, "p")
            for _ in range(2):
                yield
            seen[what] = seen[what] and game.state != "paused"
        while game.state != "intro":
            yield
        yield from pause("intro")
        game.my_turn()
        yield
        yield from pause("aim")
        game.swing(0.6, 0.0)
        yield
        yield from pause("swing")
        while game.state != "moving":
            yield
        yield from pause("moving")
    harness.run("larkmoor_links.py", frames=3000, size=(480, 270), drive=drive)
    check("larkmoor: pauses at any time", len(seen) == 4 and all(seen.values()), seen)


def test_journeys_kept():
    """Mossmere Leap's journey, Saltreach Isles' outing and Tinmarsh Works' factory are there next time."""
    from andopy_gui import imgui
    seen = {}

    def moss(view, g):
        game = g["game"]
        yield
        if "moss" not in seen:
            game.seed, game.lives, game.score = 5, 2, 340
            game.start(3)
        else:
            undo = _press(imgui, "Continue")
            yield
            undo()
        while game.state != "play":
            yield
        seen.setdefault("moss", []).append((game.seed, game.stage, game.lives, game.score))

    def salt(view, g):
        game = g["game"]
        yield
        if "salt" not in seen:
            game.kind, game.seed = "tug" if "tug" in g["CRAFTS"] else g["CRAFTS"][-1], 9
            game.start()
        else:
            undo = _press(imgui, "Continue")
            yield
            undo()
        while game.state != "play":
            yield
        if "salt" not in seen:
            game.home, game.delivered, game.earned = 2, 4, 210
            game.new_job()
        seen.setdefault("salt", []).append((game.kind, game.seed, game.home, game.delivered, game.earned,
                                            game.job["to"]))

    def works(view, g):
        while "works" not in g["game"]:
            yield
        fw = g["game"]["works"]
        if "works" not in seen:
            fw.place("crate", 20, 3, 0)
            fw.made["copper_bar"] = 42
        yield
        seen.setdefault("works", []).append((len(fw.pieces), fw.made.get("copper_bar", 0) >= 42, fw.at(20, 3).kind))
    for example, drive in (("mossmere_leap.py", moss), ("saltreach_isles.py", salt), ("factory_2d.py", works)):
        for again in (False, True):
            harness.run(example, frames=3000, size=(480, 270), drive=drive, keep_saves=again)
    for k, v in seen.items():
        check(f"kept: {k}", v[0] == v[1], v)


def test_rigs_out_of_view():
    """A figure out of the camera's view costs no drawing; one in view, at the edge of it or round the camera does."""
    seen = {}

    def frame(view, g):
        rig, r = procgen.Rig(procgen.build("characters/fantasy", "knight", seed=1)), procgen.renderer()
        f = types.SimpleNamespace(aspect=16 / 9)
        cam = scene.Camera(position=(0.0, 1.0, 5.0), target=(0.0, 1.0, 0.0), fov=60, near=0.1, far=50)
        r.begin(cam, f)
        real, drawn = r.draw, []
        r.draw = lambda *a, **kw: drawn.append(a)
        side = 5.0 * math.tan(math.radians(30)) * f.aspect          # the edge of the view, where the figure stands
        for name, at, size in (("ahead", (0, 0, 0), 1.0), ("edge", (side + 0.2, 0, 0), 1.0), ("here", (0, 0, 5), 1.0),
                               ("behind", (0, 0, 12), 1.0), ("aside", (side + 6, 0, 0), 1.0),
                               ("far", (0, 0, -60), 1.0), ("giant aside", (side + 6, 0, 0), 8.0)):
            drawn.clear()
            rig.draw(r, procgen.yaw_matrix(*at, 30.0, size), clip="walk", time=0.3)
            seen[name] = len(drawn)
        placed = rig.matrices(rig.frame("walk", 0.3))
        drawn.clear()
        rig.draw(r, clip="walk", time=0.3)
        rig.draw(r, pose=rig.frame("walk", 0.3))
        half = len(drawn) // 2
        seen["same"] = half == len([n for n in placed if n in rig.parts]) and all(
            a[0] is b[0] and np.allclose(a[1], b[1]) for a, b in zip(drawn[:half], drawn[half:]))
        r.draw = real
        r.end()
        #  in one go, or a part at a time (as a renderer with a draw of its own has it): the same picture
        tank = procgen.Rig(procgen.build("rts/tank", "heavy", seed=3))
        many = procgen.Rig(crowd(procgen.build("rts/tank", "heavy", seed=3), 24))
        joint = next((j["part"] for j in rig.model.meta.get("joints", [])), None)
        first = next(iter(tank.names))
        cases = {"clip": lambda: rig.draw(r, procgen.yaw_matrix(0, 0, 1, 30.0), clip="walk", time=0.3),
                 "as built": lambda: rig.draw(r, tint=(1.0, 0.5, 0.5, 1)),
                 "hidden": lambda: rig.draw(r, clip="idle", hide=(rig.names[0], rig.names[-1])),
                 "joint": lambda: rig.draw(r, clip="walk", time=0.5, joints={joint: 0.5} if joint else None),
                 "turned": lambda: tank.draw(r, turn={n: 0.8 for n in tank.names if n != first}),
                 "sixty and more": lambda: many.draw(r, scene.translate(0, 0, -8))}
        seen["parts"], seen["alike"], seen["calls"] = len(many.names), {}, {}
        glow = sum(q.count for q, _, _ in many._whole) // 3
        seen["triangles"] = glow == sum(len(p.mesh.tris) for p in many.model.parts.values() if p.mesh is not None)
        for name, what in cases.items():
            pictures = []
            for one in (False, True):
                n = []
                if one:
                    r.draw = lambda *a, **kw: (n.append(1), real(*a, **kw))
                else:
                    r.draw_parts = lambda *a, q=r.draw_parts: (n.append(1), q(*a))
                pictures.append(render(cam, lambda _: what(), (160, 90)).astype(int))
                seen["calls"].setdefault(name, []).append(len(n))
                for k in ("draw", "draw_parts"):
                    r.__dict__.pop(k, None)
            a, b = pictures
            seen["alike"][name] = float((np.abs(a - b).max(-1) > 24).mean()), float((a != a[0, 0]).any(-1).mean())

    def render(cam, draw, size):
        target = scene.RenderTarget(*size)
        with target:
            scene.clear((0.0, 1.0, 0.0, 1.0))
            r = procgen.renderer()
            r.begin(cam, types.SimpleNamespace(aspect=size[0] / size[1]))
            draw(r)
            r.end()
            return np.asarray(target.read_pixels())[..., :3].copy()

    def crowd(model, n):
        """n of a model as one, side by side, every part its own."""
        import copy
        out = copy.copy(model)
        out.parts = {}
        for k in range(n):
            for name, p in model.parts.items():
                q = copy.copy(p)
                if p.parent is None:
                    q.offset = (p.offset[0] + (k % 6 - 2.5) * 4.0, p.offset[1], p.offset[2] - k // 6 * 5.0)
                else:
                    q.parent = f"{p.parent}_{k}"
                out.parts[f"{name}_{k}"] = q
        return out
    path = os.path.join(harness.OUT, "rigs.py")
    with open(path, "w") as f:
        f.write("from andopy_gui import gl\nview = gl.window('Rigs')\ngl.run(view, lambda f: None)\n")
    harness.run(path, frames=4, script={2: [frame]})
    check("rigs: drawn in view, at its edge and round the camera", all(
        seen[k] for k in ("ahead", "edge", "here", "giant aside")), seen)
    check("rigs: not drawn out of view", not any(seen[k] for k in ("behind", "aside", "far")), seen)
    check("rigs: a clip's kept matrices are those of its frame", seen["same"])
    check("rigs: more parts than fit in one go", seen["parts"] > procgen.PLACES and seen["triangles"], seen)
    check("rigs: one draw a figure", all(v[0] == 1 for k, v in seen["calls"].items() if k != "sixty and more")
          and seen["calls"]["sixty and more"][0] == 2 and all(v[1] > 2 for v in seen["calls"].values()), seen)
    check("rigs: in one go they look as they do a part at a time", all(
        a < 0.004 and b > 0.005 for a, b in seen["alike"].values()), seen["alike"])


def test_pack():
    """saves.pack: a web of objects comes back as one, goes on as the first would have, and only from named modules."""
    from andopy_gui import saves
    from procibattle import dominion as D
    w = D.new_game(3, ["human", "horror"], player=0)
    for _ in range(300):
        w.step(0.1)
    d = json.loads(json.dumps(saves.encode(saves.pack(w, "procibattle.dominion"))))
    v = saves.unpack(saves.decode(d), "procibattle.dominion")
    check("pack: what's shared is shared still", v.player is v.factions[0] and v.factions[1].bases()[0].owner
          is v.factions[1])
    for x in (w, v):
        for _ in range(300):
            x.step(0.1)
    check("pack: it goes on the same", *(lambda a, b: (a == b, (a, b)))(*(
        [(f.alloy, f.energy, [tuple(u.pos) for u in f.units()]) for f in x.factions] for x in (w, v))))
    for what, job in (("an object of another module", lambda: saves.pack([harness.Result()], "procibattle.dominion")),
                      ("a class not asked for", lambda: saves.unpack(saves.decode(d), "procibattle.farmland"))):
        try:
            job()
            check(f"pack: refuses {what}", False)
        except (saves.Unsaveable, ValueError):
            pass


def test_forgotten_presses():
    """A button pressed while nobody asks about it doesn't go off later, and one that is asked about does."""
    path = os.path.join(tempfile.mkdtemp(), "press.py")
    with open(path, "w") as f:
        f.write("from andopy_gui import controls, gl, scene, touch\nview = gl.window('Press')\n"
                "ctl = controls.Controls(view, mode='touch')\n"
                "btn = touch.layer(view).button((0.5, 0.5, 1.0, 1.0))\nseen, asking = [], [False]\n"
                "def draw(f):\n    ctl.update(playing=True)\n    scene.clear((0, 0, 0, 1))\n"
                "    if asking[0]:\n        seen.append((btn.pressed, btn.released))\n    ctl.end_frame()\n"
                "gl.run(view, draw)\n")

    def drive(view, g):
        def tap():
            harness.touch(view, "down", 700, 400)
            yield
            harness.touch(view, "up", 700, 400)
            yield
        yield
        yield from tap()
        g["asking"][0] = True
        yield
        yield
        check("presses: one nobody asked about is forgotten", g["seen"] and not any(p or r for p, r in g["seen"]),
              g["seen"])
        del g["seen"][:]
        yield from tap()
        yield
        check("presses: one asked about counts once", [sum(p for p, r in g["seen"]), sum(r for p, r in g["seen"])]
              == [1, 1], g["seen"])
    try:
        harness.run(path, frames=60, drive=drive)
    finally:
        shutil.rmtree(os.path.dirname(path))


def test_rumble():
    """Vibration: where it goes, what the app is sent, what cuts in on what, and the player's choice."""
    from andopy_gui import rumble
    old = os.environ.get("ANDOPY_WORKSPACE")
    os.environ["ANDOPY_WORKSPACE"] = tempfile.mkdtemp()
    rumble._settings.clear()
    path = os.path.join(os.environ["ANDOPY_WORKSPACE"], "buzz.py")
    with open(path, "w") as f:
        f.write("from andopy_gui import controls, gl, imgui, scene\n"
                "view = gl.window('Buzz')\nui = imgui.Renderer(view)\nctl = controls.Controls(view)\n"
                "def draw(f):\n    ctl.update(playing=False)\n    scene.clear((0, 0, 0, 1))\n"
                "    ui.new_frame(f)\n    imgui.begin('w')\n    controls.option(ctl)\n    imgui.end()\n"
                "    ui.render()\n    ctl.end_frame()\ngl.run(view, draw)\n")
    seen, sent = {}, lambda: [c for c in harness.bridge.commands if c.get("op") == "rumble"]

    def play(view, g, p):
        ctl = g["ctl"]
        ctl.set_mode("touch")
        yield
        harness.bridge.commands.clear()
        seen["phone"] = rumble.play("hurt")
        view._app.conn.flush()
        seen["phone sent"] = sent()
        seen["faint"] = rumble.play("tick")                     # the blow is still going
        seen["hard"] = rumble.play("explosion")
        yield from (None for _ in range(40))
        seen["later"] = rumble.play("tick")
        seen["steady phone"] = rumble.steady(0.5)
        ctl.set_mode("mouse")
        yield from (None for _ in range(10))
        seen["mouse"] = rumble.play("explosion")
        yield from p.wake()
        harness.bridge.commands.clear()
        seen["pad"] = rumble.pulse(0.2, 0.5, 1.0)
        view._app.conn.flush()
        seen["pad sent"] = sent()
        yield from (None for _ in range(12))
        seen["steady"] = [rumble.steady(0.4, 0.1), rumble.steady(0.4, 0.1), rumble.play("tap")]
        yield from (None for _ in range(12))
        rumble.settings().update(on=False)
        seen["off"] = rumble.play("explosion")
        rumble.settings().update(on=True, strength=0.5)
        harness.bridge.commands.clear()
        rumble.play("explosion")
        view._app.conn.flush()
        seen["half"] = max(sent()[0]["strong"])
        rumble.save_settings()
        rumble._settings.clear()
        seen["kept"] = dict(rumble.settings())

    try:
        harness.pad_run(path, play)
    finally:
        shutil.rmtree(os.environ.pop("ANDOPY_WORKSPACE"))
        if old is not None:
            os.environ["ANDOPY_WORKSPACE"] = old
        rumble._settings.clear()
        rumble.set_sink(None)
    one = seen["phone sent"][0]
    check("rumble: the phone shakes for touch", seen["phone"] and "dev" not in one and one["ms"] == [140, 80]
          and one["strong"][0] == 204, seen)
    check("rumble: a tick doesn't cut a blow short, a blast does", not seen["faint"] and seen["hard"]
          and seen["later"], seen)
    check("rumble: nothing for a keyboard and mouse", not seen["mouse"] and not seen["steady phone"], seen)
    check("rumble: the gamepad shakes while it's used", seen["pad"] and seen["pad sent"][0]["dev"] == 7
          and seen["pad sent"][0]["weak"] == [255], seen)
    check("rumble: a steady shake is sent as needed, and gives way", seen["steady"] == [True, False, True], seen)
    check("rumble: off, half and remembered", not seen["off"] and seen["half"] == 128
          and seen["kept"] == {"on": True, "strength": 0.5}, seen)

    # a PC's gamepad: the parts go to the motors in turn, and end in silence
    m, out, clock = rumble._Motors(), [], {"t": 5.0}
    real, rumble._open = rumble._open, lambda name: lambda *a: out.append(a)
    perf, time.perf_counter = time.perf_counter, lambda: clock["t"]
    try:
        m.start(rumble.EFFECTS["hurt"], "Test pad")
        for _ in range(30):
            clock["t"] += 0.02
            m.frame()
    finally:
        rumble._open, time.perf_counter = real, perf
    check("rumble: a PC's motors get each part, then stop", out == [(0.8, 0.5, 0.14), (0.35, 0.1, 0.08), (0.0,) * 3],
          out)


def test_awards():
    """Achievements: reached once, counted, kept apart from the saved game, announced and listed."""
    from andopy_gui import awards, saves
    shutil.rmtree(os.environ["ANDOPY_SAVES"], ignore_errors=True)
    awards._queue.clear()

    def cups(**kw):
        return awards.Awards("tester", [
            awards.Award("boss", "Giant Slayer", "Bring down the giant of the northern hills", icon="boss"),
            awards.Award("gems", "Magpie", "Pick up 10 gems", icon="gem", goal=10),
            awards.Award("moon", "Moonstruck", "Dance at midnight", secret=True, icon="nonsense")], **kw)
    c = cups()
    check("awards: reached once", c.unlock("boss") and not c.unlock("boss") and c.has("boss") and c.got == 1)
    check("awards: counted", not c.add("gems", 3) and not c.add("gems") and c.count("gems") == 4
          and not c.best("gems", 2) and c.count("gems") == 4)
    c.write()
    saves.Slot("tester").clear()                                # a new game: they stay
    c = cups()
    check("awards: kept", c.has("boss") and c.count("gems") == 4 and len(awards._queue) == 1)
    check("awards: the goal", c.add("gems", 8) and c.has("gems") and c.count("gems") == 10 and not c.add("gems"))
    check("awards: only announced when trying a game out", cups(keep=False).got == 0
          and cups(keep=False).unlock("moon") and cups().got == 2)
    try:
        awards.Awards("x", [awards.Award("a", "A"), awards.Award("a", "B")])
        check("awards: ids are different", False)
    except ValueError:
        pass
    awards._queue[1:] = []

    path = os.path.join(tempfile.mkdtemp(), "cups.py")
    with open(path, "w") as f:
        f.write("from andopy_gui import gl, imgui, scene\nview = gl.window('Cups')\nui = imgui.Renderer(view)\n"
                "def draw(f):\n    scene.clear((0, 0, 0, 1))\n"
                "    ui.new_frame(f)\n    imgui.set_next_window_pos((0, 200))\n"
                "    imgui.set_next_window_size((300, 200))\n    imgui.begin('w')\n    cups.menu()\n    imgui.end()\n"
                "    ui.render()\ngl.run(view, draw)\n".replace("def draw", "cups = None\ndef draw"))
    shots = {n: os.path.join(SHOTS, f"awards_{n}.png") for n in (30, 230)}

    def play(view, g):
        g["cups"] = cups()
        g["cups"].best("moon", 0)
        for n in range(1, 260):
            # (still up for its picture, however slow the frames are)
            if n <= 30 and awards._queue:
                awards._queue[0][1] = min(awards._queue[0][1], 0.8)
            if n == 180:
                seen["over"] = not awards._queue
                harness.touch(view, "down", 100, 235)
            if n == 182:
                harness.touch(view, "up", 100, 235)
            yield
    seen = {}
    harness.run(path, 400, size=(480, 640), save=shots, drive=play, keep_saves=True)
    toast, rows = pngio.read_png(shots[30])[:200], pngio.read_png(shots[230])
    gold = (toast[..., 0] > 200) & (toast[..., 1] > 150) & (toast[..., 2] < 140)
    check("awards: announced at the top, then gone", gold.sum() > 100 and seen["over"], (gold.sum(), seen))
    gold = (rows[..., 0] > 200) & (rows[..., 1] > 150) & (rows[..., 2] < 140)
    check("awards: the list opens over the window", gold[:200].sum() > 100, gold.sum())


def test_awards_of_examples():
    """Every example's achievements: pictures that exist, words that fit, ids of their own, all of them earnable."""
    import re

    from procibattle import icons
    folder = os.path.join(harness.ROOT, "app", "src", "main", "assets", "examples")
    files = [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.endswith(".py")]
    files.append(os.path.join(harness.ROOT, "app", "src", "main", "python", "andopy_gui", "maker", "titan_play.py"))
    found = 0
    for path in files:
        with open(path) as f:
            text = f.read()
        rows = [c for c in ast.walk(ast.parse(text)) if isinstance(c, ast.Call) and c.args
                and (getattr(c.func, "attr", "") == "Award" or getattr(c.func, "id", "") == "A")]
        name = os.path.basename(path)
        for view in re.findall(r"^from andopy_gui[.]maker import .*?(\w+_view)\b", text, re.M):     # (what gives them)
            with open(os.path.join(os.path.dirname(files[-1]), view + ".py")) as f:
                text += f.read()
        ids = [c.args[0].value for c in rows]
        found += bool(ids)
        check(f"awards: {name}: ids of their own", len(set(ids)) == len(ids), ids)
        for c in rows:
            k, (title, about) = c.args[0].value, [a.value for a in c.args[1:3]]
            icon = next((w.value.value for w in c.keywords if w.arg == "icon"), "trophy")
            check(f"awards: {name}: {k}", icon in icons.ICONS and about and len(title) <= 32 and len(about) <= 90,
                  (icon, title, about))
            told = len(re.findall(f"[\"']{re.escape(k)}[\"']", text)) > 1       # named again where it's given
            check(f"awards: {name}: {k} can be earned", told or re.search(r"CUPS[.][a-z]+[(](?![\"'])", text))
    check("awards: in the example games", found >= 15, found)


def test_vibrations_there_are():
    """Every vibration a game asks for by name is one there is (asking for another is an error)."""
    from andopy_gui import rumble
    files = [os.path.join(harness.EXAMPLES, n) for n in sorted(os.listdir(harness.EXAMPLES)) if n.endswith(".py")]
    maker = os.path.join(harness.ROOT, "app", "src", "main", "python", "andopy_gui", "maker")
    files += [os.path.join(maker, n) for n in sorted(os.listdir(maker)) if n.endswith(".py")]
    asked = 0

    def given(node):
        """The strings a first argument may come to."""
        if isinstance(node, ast.IfExp):
            return given(node.body) + given(node.orelse)
        return [node.value] if isinstance(node, ast.Constant) and isinstance(node.value, str) else []
    for path in files:
        with open(path) as f:
            tree = ast.parse(f.read())
        for c in ast.walk(tree):
            if isinstance(c, ast.Call) and ast.unparse(c.func) == "rumble.play" and c.args:
                asked += 1
                for name in given(c.args[0]):
                    check(f"vibrations: {os.path.basename(path)}:{c.lineno}: {name}", name in rumble.EFFECTS)
    check("vibrations: the games ask for some", asked > 40, asked)


VOYAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "space_voyage.py")  # a bare game on cosmos_game


def _made(game, most=1500):
    """Until everything the picture asked for is there."""
    for i in range(most):
        store, pv = game.pic.store, game.pic.pv
        if i > 6 and not store.queue and not store.made and "making" not in store.asked.values() \
                and (pv is None or pv.ready > 0.97):
            return
        time.sleep(0.02)
        yield


def _set_out(g, start, u=None):
    """A space game (cosmos_game) from its title into the game."""
    from procibattle import universe
    game = g["game"]
    g["ctl"].set_mode("mouse", False)
    game.speak, game.light = False, True
    game.begin(u or universe.Universe(1), start)
    while game.state == "loading":
        yield


def _voyage(name):
    return shot(f"voyage_{name}")


def packed():
    """Space games with Andopy's Python packed in a zip, as the app on a phone has it: a folder of modules can't be
    listed or read there, and no other process helps. (test_voyage_packed runs this.)"""
    import andopy_gui
    seen = {"packed": ".zip" in andopy_gui.__file__}

    def play(view, g):
        game = g["game"]
        for start in ("pilot", "settler"):
            yield from _set_out(g, start)
            yield from _made(game)
            store = game.pic.store
            seen[start] = game.mode, len(store.models) > 5, sorted(map(repr, store.failed.items())), store.helped
            seen["kept"] = os.path.isdir(store.folder) and len(os.listdir(store.folder)) > 5
            game.stop_sounds()
        yield "packed"
    _pictures(VOYAGE, play, "voyage", 9000, size=(640, 360))

    def tallow(view, g):
        game = g["game"]
        yield
        game.light = True
        game.go(0)
        yield from _until(lambda: game.state == "play", 90)
        yield from _made(game.helm)
        seen["tallow"] = game.state, sorted(map(repr, game.helm.pic.store.failed.items()))
        yield
    _pictures("tallow_reach.py", tallow, "tallow", 9000, size=(640, 360))
    print(json.dumps(seen))


def test_voyage_packed():
    import py_compile
    import subprocess
    import zipfile
    app, z = os.path.join(harness.ROOT, "app", "src", "main", "python"), os.path.join(SHOTS, "packed.zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as out:
        for here, dirs, names in os.walk(app):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for n in names:
                at = os.path.join(here, n)
                if n.endswith(".py"):
                    pyc = py_compile.compile(at, os.path.join(SHOTS, "packed.pyc"), doraise=True)
                    out.write(pyc, os.path.relpath(at, app) + "c")
                elif not n.endswith(".pyc"):
                    out.write(at, os.path.relpath(at, app))
    env = dict(os.environ, ANDOPY_TEST_PYTHON=z, ANDOPY_NO_HELPERS="1",
               ANDOPY_WORKSPACE=os.path.join(SHOTS, "packed_workspace"))
    r = subprocess.run([sys.executable, os.path.abspath(__file__), "packed"], env=env, text=True, timeout=600,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    seen = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else {}
    check("voyage, packed: it runs", seen.get("packed"), (r.stdout + r.stderr)[-1500:])
    check("voyage, packed: everything's made", seen.get("pilot") == ["fly", True, [], False]
          and seen.get("settler") == ["foot", True, [], False], seen)
    check("voyage, packed: and kept for next time", seen.get("kept"), seen)
    check("voyage, packed: Tallow Reach too", seen.get("tallow") == ["play", []], seen)


def test_voyage_in_a_headset():
    """A space game through a headset: the wheel and the lever are taken hold of, a finger's put to the buttons and
    the screen, the hands are the player's own, and out of the seat they go where the player's do."""
    from andopy_gui import gamepad, imgui, vr
    from andopy_gui.maker import cosmos_helm as H
    seen, F = {}, H.FLIP[:3, :3]

    def play(view, g):
        head = vr.Pretend(size=(480, 480))
        kept, keeps, item = dict(vr.settings()), vr.keep, imgui.begin_tab_item
        vr.keep = lambda **what: vr.settings().update(what)
        vr.settings().update(inside=True, helm=True, swapped=False)
        s = vr.start(view, head, samples=1)
        game = g["game"]
        helm = game.helm

        def at(side, p, tilt=0.0, yaw=0.0):
            """A hand to a place about the seat (in the helm's axes)."""
            head.grip[side] = head.aim[side] = vr.Pose(F @ np.asarray(p, float), vr.turned(yaw, tilt))

        def finger(p, R):
            """The right one's end to a place in the headset's."""
            head.grip[1] = head.aim[1] = vr.Pose(np.asarray(p) - R @ np.array([0.0, 0.012, -0.105]), R)

        def wait(n):
            for _ in range(n):
                yield

        try:
            yield from _set_out(g, "pilot")
            yield from _made(game)
            yield from wait(4)
            sc = game.sc
            seen["seat"] = game.view, helm.fly, helm.seat, s.world.kind, s.grips, s._strip == H.STRIP
            there, said, put = [p.at.copy() for p in helm.dials], [], game.bar
            game.bar = lambda dl, x, y, *a: (said.append((x, y)), put(dl, x, y, *a))[1]
            glass = np.array(s.glasses.at)
            head.head = vr.Pose((0, 0, 0), vr.turned(30))
            yield from wait(2)
            seen["dials"] = [tuple(np.round(m[:3, 3], 2)) for m in there], len(helm.live), \
                all(p in s.more for p in helm.dials) and np.allclose(there, [p.at for p in helm.dials]), \
                bool(said) and all(helm.live[0][0] < x < helm.live[0][2] and y < helm.live[0][3] for x, y in said), \
                np.allclose(glass, s.glasses.at) and not s.glasses.head
            head.head, game.bar = vr.Pose(), put
            bars = helm.grips()
            right = min((0, 1), key=lambda i: bars["wheel", i][0, 3])       # (+X is to the left)
            wheel, lever = bars["wheel", right][:3, 3], bars["throttle", 0][:3, 3]
            at(1, wheel)
            at(0, lever)
            yield from wait(2)
            at(0, lever + (0.0, 0.0, 0.10))
            yield from wait(2)
            seen["bumped"] = helm.lever, helm.held == [None, None]          # nothing's moved without the grip
            at(0, lever)
            yield
            head.squeeze[:] = [1.0, 1.0]
            yield from wait(2)
            seen["held"] = [e and e[0][0] for e in helm.held], [h.shown for h in s.hands]
            at(0, lever + (0.0, -0.01, 0.11))                               # ahead: she casts off
            yield from _until(lambda: not game.parked, 60)
            seen["led"] = game.sc.tow is not None and game.sc.tow.out
            yield from _let_go(game)
            yield from _made(game, 300)
            yield from wait(4)
            seen["away"] = [e and e[0][0] for e in helm.held], game.acts["thrust"][2]
            acts = {}
            for name, off in (("turn", (0, -0.09, 0)), ("shift", (-0.045, 0, 0)), ("pull", (0, 0, -0.06)),
                              ("push", (0, 0, 0.06)), ("still", (0, 0, 0))):
                at(1, wheel + off)
                for _ in range(40):
                    yield
                    if abs(helm.wheel["turn"] - (0.602 if name == "turn" else 0.0)) < 0.02 and \
                            abs(helm.wheel["push"] - off[2]) < 0.003:
                        break
                yield
                acts[name] = game.acts["turn"]
            seen["acts"] = acts
            vr.settings()["swapped"] = True
            at(1, wheel + (0, -0.09, 0))
            yield from wait(12)
            seen["swapped"] = game.acts["turn"]
            vr.settings()["swapped"] = False
            at(1, wheel)
            yield from wait(8)
            head.trigger[1] = 1.0
            yield from wait(2)
            seen["fire"] = game.acts["fire"], game.acts["beam"]
            head.buttons[1] = {"first"}
            yield from wait(2)
            seen["beam"] = game.acts["fire"], game.acts["beam"]
            head.trigger[1], head.buttons[1] = 0.0, set()
            m = sc._mover("fighter", "reavers", sc.space.move(sc.ship.at, ds_mul(sc.ship.ahead, 1500.0)),
                          sc.ship.ahead, "Mark")
            head.buttons[0] = {"first"}
            yield from wait(2)
            seen["target"] = sc.target == m.id
            head.buttons[0], game.u.ship.missiles, sc.lock = {"second"}, 3, 0.0
            yield from wait(2)
            seen["missile"], head.buttons[0] = game.u.ship.missiles, set()
            for side in (1, 0):
                head.buttons[side] = {"stick"}
                yield from wait(2)
                seen[f"stick {side}"], head.buttons[side] = (game.acts["scan"], game.acts["boost"]), set()
                yield from wait(2)
            head.trigger[0] = 1.0
            yield from wait(2)
            seen["stride"], head.trigger[0] = game.stride or "stride" in game.msg, 0.0
            yield "headset_wheel"

            head.squeeze[1] = 0.0                       # let go: a finger on the board
            R, back = vr.turned(-30.0, -40.0), H.FLIP @ H.BOARD
            x, y = H.SPOTS[5]
            assist = sc.ship.assist
            for z in (-0.06, -0.03, -0.006, -0.006, -0.05):
                finger((back @ np.array([x, y, z, 1.0]))[:3], R)
                yield
            seen["button"] = assist, sc.ship.assist, helm.held[0] is not None
            tabs, tab = [], []

            def noted(name, *a):
                open_ = item(name, *a)
                if name == "Fleet":
                    tab[:] = [*imgui.get_item_rect_min(), *imgui.get_item_rect_max()]
                return open_
            imgui.begin_tab_item = noted
            page = game.page_map
            game.page_map = lambda f: (tabs.append(s.time), page(f))
            game.open("Map")                            # (the menu button's: it comes up on the screen)
            head.head = vr.Pose((0, 0, 0), vr.turned(-34, -8))
            yield from wait(3)
            seen["screen"] = game.state, len(tabs) >= 2, gamepad.layer(view).playing
            across, down = (tab[0] + tab[2]) / 2 - s.size[0], (tab[1] + tab[3]) / 2
            P = helm.screen.at @ np.array([(across / H.PAGE[0] - 0.5) * H.WIDE, (0.5 - down / H.PAGE[1]) * H.HIGH, 0,
                                           1.0])
            n = helm.screen.at[:3, 2]
            R = helm.screen.at[:3, :3]
            for z in (0.05, 0.02, -0.005, -0.005, 0.05, 0.05):
                finger(P[:3] + n * z, R)
                yield
            before = len(tabs)
            yield from wait(3)
            seen["touched"] = game.state, len(tabs) - before
            yield "headset_screen"

            game._aboard()                              # up, and about the ship
            yield from _until(lambda: game.mode == "aboard" and game.then is None, 60)
            yield from _made(game, 300)
            head.head = vr.Pose((0, 0, 0), np.eye(3))
            head.squeeze[:] = [0.0, 0.0]
            at(1, (-0.2, -0.3, 0.4))
            at(0, (0.2, -0.3, 0.4))
            yield from wait(4)
            seen["about"] = s.world.kind, helm.fly, helm.seat, s.grips, [h.shown for h in s.hands]
            yaw = game.deck.yaw
            head.head = vr.Pose((0, 0, 0), vr.turned(40))
            yield from wait(12)
            seen["looks"] = math.degrees(math.remainder(game.deck.yaw - yaw, 2 * math.pi))
            yield "headset_aboard"
            game.view = "chase"
            yield from wait(3)
            seen["behind"] = s.world.kind, [s._useful(h) for h in s.hands]
        finally:
            imgui.begin_tab_item, vr.keep = item, keeps
            vr.settings().update(kept)
            vr.stop(view)

    def ds_mul(v, k):
        return tuple(a * k for a in v)

    _pictures(VOYAGE, play, "voyage", 9000, size=(640, 360))
    check("headset: sticks pressed in: a scan at the wheel, boost at the lever", seen["stick 1"] == (True, False)
          and seen["stick 0"] == (False, True), (seen["stick 1"], seen["stick 0"]))
    check("headset: at the wheel, the pages on their screen", seen.get("seat") == (
        "cockpit", True, True, "riding", False, True), seen.get("seat"))
    d = seen.get("dials", ([(0, 0, 0)] * 2, 0, False, False, False))
    check("headset: her own two screens are live, before the seat", d[1:4] == (2, True, True) and
          d[0][0][0] < -0.3 and d[0][1][0] > 0.3 and all(-1.2 < p[2] < -0.7 for p in d[0]), d)
    check("headset: and the glass stays when the head turns", d[4], d)
    check("headset: what's bumped stays", seen.get("bumped") == (0.0, True), seen.get("bumped"))
    check("headset: the grip takes hold, with the player's own hands", seen.get("held") == (
        ["throttle", "wheel"], [False, False]), seen.get("held"))
    check("headset: the lever ahead casts off, and she goes", seen.get("away", [0, 0])[0] == ["throttle", "wheel"] and
          seen["away"][1] > 0.4, seen.get("away"))
    check("voyage vr: and the dock sends her out", seen.get("led"), seen.get("led"))
    a = seen.get("acts", {})
    check("headset: turned to the right, she yaws right", a.get("turn", (0, 0, 0))[1] < -0.3 and
          abs(a["turn"][2]) < 0.1, a)
    check("headset: shifted, she banks", a.get("shift", (0, 0, 0))[2] > 0.5 and abs(a["shift"][1]) < 0.1, a)
    check("headset: pulled, her nose comes up; pushed, it goes down",
          a.get("pull", (0, ))[0] > 0.5 and a.get("push", (0, ))[0] < -0.5, a)
    check("headset: let be, she's still", max(map(abs, a.get("still", (1, )))) < 0.05, a)
    check("headset: or the other way about", seen.get("swapped", (0, 1, 0))[1] == 0 and seen["swapped"][2] < -0.3,
          seen.get("swapped"))
    check("headset: the trigger's the guns', or the beam's", seen.get("fire") == (True, False) and
          seen.get("beam") == (False, True), (seen.get("fire"), seen.get("beam")))
    check("headset: the lever's buttons", seen.get("target") and seen.get("missile") == 2 and seen.get("stride"),
          [seen.get(k) for k in ("target", "missile", "stride")])
    check("headset: a finger on a button", seen.get("button") == (True, False, True), seen.get("button"))
    check("headset: pages while she flies", seen.get("screen") == ("play", True, True), seen.get("screen"))
    check("headset: and another by a touch", seen.get("touched") == ("play", 0), seen.get("touched"))
    check("headset: about the ship", seen.get("about") == ("inside", False, False, True, [False, False]),
          seen.get("about"))
    check("headset: the player looks where the head does", abs(seen.get("looks", 0) - 40) < 3, seen.get("looks"))
    check("headset: no hands in a view from behind", seen.get("behind") == ("outside", [False, False]),
          seen.get("behind"))


def test_voyage_headset_on_foot():
    """On a planet, where up is whichever way it is: what's carried is in the player's hand, and aimed by it."""
    from andopy_gui import imgui, vr
    from andopy_gui.maker import cosmos_game
    game_hud = cosmos_game.hud
    seen = {}

    def play(view, g):
        head = vr.Pretend(size=(480, 480))
        kept = dict(vr.settings())
        vr.settings().update(inside=True)
        s = vr.start(view, head, samples=1)
        game = g["game"]
        try:
            yield from _set_out(g, "settler")
            yield from _made(game)
            L = game.land
            head.grip[0] = head.aim[0] = vr.Pose((-0.25, -0.35, -0.35), np.eye(3))
            said, ends = [], []                          # (all that's written, and where: nothing far out)
            put = game_hud.text

            def text(dl, at, colour, words, size=14, **k):
                said.append(at)
                if not k.get("centre"):
                    ends.append(at[0] + imgui.calc_text_size(words)[0] * size / max(1.0, imgui.get_font_size()))
                return put(dl, at, colour, words, size, **k)
            game_hud.text = text
            yield
            game_hud.text = put
            w, h = game.shape
            seen["words"] = min(x for x, y in said) / w, min(y for x, y in said if x < w * 0.4) / h
            seen["ends"] = 1 - max(ends) / w
            for yaw, tilt in ((0, -5), (25, 10)):
                head.grip[1] = head.aim[1] = vr.Pose((0.15, -0.25, -0.45), vr.turned(yaw, tilt))
                for _ in range(16):
                    yield
                up = s.world.ground[:, 1]
                want = s.world.origin[:3, :3] @ head.aim[1].R @ np.array([0.0, 0.0, -1.0])
                aim = np.array(game.sc.space.bodies[L.body + 1].outside(L.aim()))
                seen[yaw] = s.world.armed, float(aim @ want), float(up @ np.array(L_up(game)))
                yield f"headset_foot{yaw}"
            seen["kind"], seen["hands"] = s.world.kind, [h.shown for h in s.hands]
            for steps in (True, False):
                vr.settings()["steps"] = steps
                head.stick[1] = (1.0, 0.0)
                was, turned = s.world.base, []
                for _ in range(6):
                    yield
                    turned.append((was - s.world.base + 180) % 360 - 180)
                head.stick[1] = (0.0, 0.0)
                for _ in range(8):
                    yield
                seen["step" if steps else "smooth"] = (was - s.world.base + 180) % 360 - 180
                seen["by"] = turned
            hand = head.head
            head.head = vr.Pose((0.25, -0.5, 0.0), hand.R)       # (down low and out to one side: the rules know)
            for _ in range(4):
                yield
            seen["low"] = L.low, float(np.linalg.norm(L.lean)), abs(float(np.dot(L.lean, L.up))), L.cover is not None
            rock = game.climb.world
            seen["rock"] = rock is not None and L.cover(up_by(L, 0.6), up_by(L, 9.0)) is None and \
                L.cover(up_by(L, 9.0), up_by(L, -3.0)) is not None
            head.head = hand
            yield
            yield
            seen["stood"] = L.low, L.cover
            at = L.p
            head.stick[0] = (0.0, 1.0)
            for _ in range(15):
                yield
            went = np.array(game.sc.space.bodies[L.body + 1].outside(tuple(b - a for a, b in zip(at, L.p))))
            ahead = s.world.origin[:3, :3] @ np.array([0.0, 0.0, -1.0])
            seen["walks"] = float(went @ ahead / max(1e-9, np.linalg.norm(went))), float(np.linalg.norm(went))
        finally:
            vr.settings().update(kept)
            vr.stop(view)

    def up_by(L, much):
        return tuple(p + much * u for p, u in zip(L.p, L.up))

    def L_up(game):
        return game.sc.space.bodies[game.land.body + 1].outside(game.land.up)

    _pictures(VOYAGE, play, "voyage", 9000, size=(640, 360))
    check("headset, on foot: from the player's own eyes", seen.get("kind") == "inside", seen)
    check("headset, on foot: words are well in from the lens's edge",
          seen["words"][0] > 0.09 and seen["words"][1] > 0.1, seen["words"])
    check("headset, on foot: on the right as far in as on the left", 0.09 < seen["ends"] < 0.13, seen["ends"])
    check("headset, on foot: up is the planet's", all(seen.get(k, (0, 0, 0))[2] > 0.9999 for k in (0, 25)), seen)
    check("headset, on foot: the gun's in the hand, and goes where it points",
          all(seen.get(k, (0, 0, 0))[0] == 1 and seen[k][1] > 0.998 for k in (0, 25)), seen)
    check("headset, on foot: down low, and out to one side", abs(seen["low"][0] - 0.5) < 0.01 and
          abs(seen["low"][1] - 0.25) < 0.02 and seen["low"][2] < 1e-3 and seen["low"][3] and seen["rock"] and
          seen["stood"] == (0.0, None), seen)
    check("headset, on foot: with arms of their own", seen.get("hands") == [False, False], seen.get("hands"))
    check("headset, on foot: a push of the stick's a step round", abs(abs(seen.get("step", 0)) - 30) < 1, seen)
    check("headset, on foot: or smoothly, as long as it's held", seen["smooth"] > 5 and
          all(0 < b - a < 8 for a, b in zip(seen["by"][1:], seen["by"][2:])), seen)
    check("headset, on foot: ahead's where they look", seen.get("walks", (0, 0))[0] > 0.9 and seen["walks"][1] > 0.3,
          seen.get("walks"))


def _by_hand(start, play):
    """For _pictures: a voyage in a pretend headset; play(game, head, stage) goes on from there. start: a generator."""
    from andopy_gui import vr

    def run(view, g):
        head, kept = vr.Pretend(size=(640, 640)), dict(vr.settings())
        vr.settings().update(inside=True, helm=True, swapped=False, nosed=False)
        s = vr.start(view, head, samples=1)
        try:
            yield from start(g, g["game"])
            yield from play(g["game"], head, s)
        finally:
            vr.settings().update(kept)
            vr.stop(view)
    return run


def _hold(game, head, side, bar):
    """The pretend hand goes to a place from the seat (model axes), and takes hold."""
    from andopy_gui import vr
    x, y, z = bar
    head.squeeze[side] = 0.0
    head.grip[side] = vr.Pose((-x, y, -z), np.eye(3))
    for _ in range(3):
        yield
    head.squeeze[side] = 1.0
    for _ in range(3):
        yield


def _eyes(head):
    """What a pretend headset's two eyes were last given: [(height, width, 3) floats], from the bottom row up."""
    from andopy_gui.gl import gles as g
    out, fbo = [], g.glGenFramebuffers(1)
    for t, (w, h) in zip(head.textures, head.sizes):
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, fbo)
        g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0, g.GL_TEXTURE_2D, t.id, 0)
        a = np.zeros((h, w, 4), np.uint8)
        g.glReadPixels(0, 0, w, h, g.GL_RGBA, g.GL_UNSIGNED_BYTE, a)
        out.append(a[:, :, :3].astype(float))
    g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)
    g.glDeleteFramebuffers(1, [fbo])
    return out


def test_voyage_wrist():
    """On your arm in a headset: how you are, what there's to do and what's about; and a menu there, if the game's
    author wrote one."""
    from andopy_gui import vr, wrist
    seen = {}

    def play(view, g):
        game = g["game"]
        yield from _set_out(g, "settler")
        yield from _made(game)
        kept = dict(vr.settings())
        try:
            vr.settings().update(inside=True, wrist="left")
            vr.start(view, vr.Pretend(size=(480, 480)), samples=1)
            for _ in range(4):
                yield
            w = wrist.of(view)
            seen["none"] = w.menu is None
            seen["bars"] = game.mode, [b[0] for b in w.bars], [b[0] for b in game.body_bars()]
            game.say("Hello there")
            yield
            seen["said"] = [t for t, _ in w.said]
            seen["about"] = len(game.arm._around(vr.stage(view))[0]), len(game.land.markers())
            drunk = []
            game.wrist_does = {"drink": drunk.append}
            game.wrist_menu = "{money} credits, {place}\nDrink -> drink water\nPack:\n    <- pack\nLog -> open Log\n"
            yield
            m = w.menu
            seen["menu"] = m.missing(), m.words("{money}") == str(int(game.u.you.money)), len(m.fills["pack"]()) > 0
            w.toggle(True)
            yield
            yield "wrist_foot"
            m.does["drink"]("water")
            m.does["open"]("Log")
            seen["does"] = drunk, game.state, game.tab, w.open
            yield
            game.shut()
            yield
            ups = []
            game.ctl.tapped.add("backspace")
            for _ in range(3):
                yield
                ups.append((w.open, game.state))
            seen["key"] = ups                            # (it goes again by itself, with the arm down)
        finally:
            vr.stop(view)
            vr.settings().clear()
            vr.settings().update(kept)

    _pictures(VOYAGE, play, "voyage_wrist", 40000, size=(640, 360))
    check("voyage wrist: no menu unless there's one written", seen.get("none"), seen)
    mode, there, own = seen.get("bars", ("", 0, 1))
    check("voyage wrist: how you are", mode == "foot" and there == own, seen)
    check("voyage wrist: what's said", seen.get("said", [0])[-1] == "Hello there", seen)
    check("voyage wrist: what's about", seen.get("about", (0, 1))[0] == min(12, seen["about"][1]) > 0, seen)
    check("voyage wrist: the author's menu", seen.get("menu") == ([], True, True), seen)
    check("voyage wrist: does what it says", seen.get("does") == (["water"], "menu", "Log", False), seen)
    check("voyage wrist: and on a key", (True, "play") in seen.get("key", ()), seen)


def test_voyage_ways():
    """What's steered to the right goes to the right of the picture, by mouse and keys and by the wheel in a headset;
    there, both eyes see planets, a menu leaves the world where it is, and in a dock you can get up and walk about."""
    from andopy_gui import imgui, vr
    from andopy_gui.maker import cosmos_helm as H
    seen = {}

    def play(view, g):
        game, ctl = g["game"], g["ctl"]
        yield from _set_out(g, "pilot")
        yield from _made(game)
        head, kept = vr.Pretend(size=(480, 480)), dict(vr.settings())

        def went(steer, frames=10):
            """Where what was ahead, and overhead, has gone in the picture: right and up."""
            s = game.sc.ship
            s.spin, game.aim = (0.0, 0.0, 0.0), [0.0, 0.0]
            a, t = np.array(s.ahead), np.array(s.top)
            for _ in range(frames):
                steer()
                yield
            m = game.pic.look.view[:3, :3]
            return m @ a, m @ t

        def by_mouse():
            game._turning = lambda: (0.05, 0.0)

        def by_key():
            ctl.axis = lambda lo, hi: 1.0 if hi == ("e", ) else type(ctl).axis(ctl, lo, hi)
        try:
            # ---- in a dock, up from the seat and back
            vr.settings().update(inside=True, helm=True, swapped=False, glasses=43)
            s = vr.start(view, head, samples=1)
            for _ in range(4):
                yield
            seen["parked"] = game.parked, game.mode
            from procibattle import skirmish
            p, made = game.u.places[game.u.you.place], game.hull_of()
            seen["feet"] = game.sc.inside(p, game.sc.ship.at)[1] + made.foot + skirmish.SHAPES[p.kind]["bay"][1] / 2
            ctl.tapped.add("u")
            for _ in range(2):
                yield
            ctl.tapped.add("u")
            yield from _until(lambda: game.mode == "aboard" and game.then is None, 60)
            yield from _made(game, 300)
            seen["up"] = game.mode, game.parked, s.world.kind
            at = game.deck.at
            game._moves = lambda: (0.0, -1.0)
            for _ in range(10):
                yield
            del game._moves
            seen["walked"] = math.dist(at, game.deck.at)
            yield "ways_aboard"
            # ---- a menu, and the head turned
            game.open("Map")
            for _ in range(3):
                yield
            before = game.pic.look.view[:3, :3].copy()
            head.head = vr.Pose((0, 0, 0), vr.turned(30.0))
            for _ in range(4):
                yield
            after = game.pic.look.view[:3, :3]
            turn = after @ before.T                              # (what was ahead goes to the right as you look left)
            seen["menu"] = math.degrees(math.atan2(*(turn @ np.array([0.0, 0.0, -1.0]))[[0, 2]] * (1, -1)))
            game.shut()
            for _ in range(12):
                yield
            still = game.pic.look.view[:3, :3] @ after.T
            seen["shut"] = math.degrees(math.acos(min(1.0, (np.trace(still) - 1) / 2)))
            head.head = vr.Pose()
            way = game.deck.inn.way_out
            game.deck.at = way
            yield
            seen["door"] = game._to_use_inside()
            game._use_inside(next(q for q in game.deck.spots if q.what == "helm"))
            yield
            seen["down"] = game.mode, game.parked
            # ---- a planet, for both eyes
            game._leave()
            for _ in range(3):
                yield
            sc, ship = game.sc, game.sc.ship
            b = max(sc.space.bodies[1:], key=lambda b: b.true)
            sc.movers.clear()                                    # (with the sun behind you)
            way = np.subtract(sc.space.bodies[0].at, b.at) + (0.0, 0.3 * math.dist(sc.space.bodies[0].at, b.at), 0.0)
            ship.at = b.above(tuple(way / np.linalg.norm(way)), b.small * 5.0)
            ship.vel, ship.spin = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
            look = np.asarray(sc.space.look(ship.at, b.at))
            from procibattle import deepspace as ds
            ship.q = ds.facing(tuple(look / np.linalg.norm(look)))
            ship.sense()
            game.free = [0.0, 0.0]
            yield from _made(game, 300)
            for _ in range(3):
                yield
            with_it = _eyes(head)
            sky, game.pic._sky = game.pic._sky, lambda look, near: None      # (and as it'd be without what's far off)
            for _ in range(2):
                yield
            game.pic._sky = sky
            seen["eyes"] = [float((abs(a - b).max(2) > 25)[230:330].mean()) for a, b in zip(with_it, _eyes(head))]
            yield "ways_planet"
            # ---- the wheel
            helm = game.helm
            bars = helm.grips()
            i = min((0, 1), key=lambda i: bars["wheel", i][0, 3])
            p = bars["wheel", i][:3, 3]

            def to(q, squeeze):
                head.grip[1] = head.aim[1] = vr.Pose(H.FLIP[:3, :3] @ q, np.eye(3))
                head.squeeze[1] = squeeze
            for k in (0.0, 0.0, 1.0, 1.0):
                to(p, k)
                yield
            seen["wheel"], _ = yield from went(lambda: to(p + (0.0, -0.09, 0.0), 1.0), 25)
            vr.settings()["swapped"] = True
            to(p, 1.0)
            for _ in range(20):
                yield
            _, seen["bank"] = yield from went(lambda: to(p + (0.0, -0.09, 0.0), 1.0), 25)
            # ---- Menu held down: the way out
            to(p, 0.0)
            spots, saved, press = {}, [], imgui.button

            def button(name, *a):
                hit = press(name, *a)
                spots[name] = np.add(tuple(imgui.get_item_rect_min()), tuple(imgui.get_item_rect_max())) / 2
                return hit
            imgui.button, was, game.save = button, game.save, lambda: saved.append(1)
            for n in range(2):                                   # (a short press after it's up: no, go on)
                head.buttons[0] = {"menu"}
                for _ in range(60):                              # (0.9 s of the game's, however long that takes)
                    if s.asking:
                        break
                    yield
                head.buttons[0] = set()
                for _ in range(3):
                    yield
                seen["asks", n] = s.asking, game.state
                if n == 0:
                    yield "ways_out"
                    head.buttons[0] = {"menu"}
                    yield
                    head.buttons[0] = set()
                    for _ in range(3):
                        yield
                    seen["goes on"] = s.asking, game.state
            x, y = spots["Save, and quit"]
            w, h = s.size
            q = s.menu.at @ np.array([(x / w - 0.5) * s.menu.wide, (0.5 - y / h) * s.menu.wide * h / w, 0.0, 1.0])
            hand = np.array((0.2, -0.3, -0.3))
            z = -(q[:3] - hand) / np.linalg.norm(q[:3] - hand)
            a = np.cross((0.0, 1.0, 0.0), z)
            a /= np.linalg.norm(a)
            head.grip[1] = head.aim[1] = vr.Pose(hand, np.column_stack([a, np.cross(z, a), z]))
            for _ in range(3):
                yield
            real, s.quit = s.quit, lambda: seen.update(quits=True)
            head.trigger[1] = 1.0
            for _ in range(2):
                yield
            head.trigger[1] = 0.0
            for _ in range(3):
                yield
            real()
            seen["ended"], s.quitting = (s.quitting, len(saved)), False
            imgui.button, game.save = press, was
            vr.stop(view)
            yield
            # ---- and with no headset
            for v in ("cockpit", "chase"):
                game.view = v
                yield
                seen[v, "mouse"], _ = yield from went(by_mouse)
                del game._turning
                _, seen[v, "key"] = yield from went(by_key)
                del ctl.axis
                yield
        finally:
            vr.settings().clear()
            vr.settings().update(kept)
            vr.stop(view)
        yield "ways"
    _pictures(VOYAGE, play, "voyage", 9000, size=(640, 360))
    check("ways: up from the seat in a dock, and about the ship", seen["parked"] == (True, "fly") and
          seen["up"] == ("aboard", True, "inside") and seen["walked"] > 0.3, seen)
    check("ways: out by the door, or back in the seat", seen["door"] == "out" and seen["down"] == ("fly", True), seen)
    check("ways: the world stays where it is with a menu up", abs(seen["menu"] - 30) < 2, seen["menu"])
    check("ways: and when it's shut", seen["shut"] < 3, seen["shut"])
    a, b = seen["eyes"]
    check("ways: your ship's feet are on the deck", 0 <= seen["feet"] < 0.08, seen["feet"])
    check("ways: both eyes see a planet", min(a, b) > 0.05 and abs(a - b) < 0.25 * max(a, b), seen["eyes"])
    # (steered right, what was ahead goes left; banked right, what was up leans left)
    check("ways: the wheel turned right goes right", seen["wheel"][0] < -0.02, seen["wheel"])
    check("ways: Menu held down is the way out", seen["asks", 0] == seen["asks", 1] == (True, "play") and
          seen["goes on"] == (False, "play"), seen)
    check("ways: saved, and quit", seen.get("quits") and seen["ended"] == (True, 1), seen.get("ended"))
    check("ways: or banks right", seen["bank"][0] < -0.02, seen["bank"])
    for v in ("cockpit", "chase"):
        check(f"ways: so does the mouse, {v}", seen[v, "mouse"][0] < -0.02, seen[v, "mouse"])
        check(f"ways: and the key that rolls right, {v}", seen[v, "key"][0] < -0.02, seen[v, "key"])


def test_voyage_headset_mech():
    """At a mech's two sticks, in a headset: the left one walks and turns it, the right one turns its body; each
    trigger fires its own side's weapons; both first buttons together are jets, or fire from the sky."""
    from andopy_gui import vr
    seen = {}

    def start(g, game):
        yield from _set_out(g, "settler")
        L = game.land
        L.go_to(L.put_flat(L.up, 400.0, 300.0))
        for i in [i for i, m in L.mobs.items() if not m.look.get("own")]:
            del L.mobs[i]
        q = seen["q"] = game.u.new_mech("heavy", "league")
        L.set_down_mech(q)
        assert L.climb(q)
        yield from _made(game)

    def play(game, head, s):
        L, r = game.land, game.reins
        seen["on"], seen["kind"] = r.on, s.world.kind
        spots = [(p[0], p[1] + 0.20, p[2]) for p in (cosmos_reins.LEGS, cosmos_reins.BODY)]
        for side, p in enumerate(spots):
            yield from _hold(game, head, side, p)
        seen["held"] = sorted(r.holds.values)
        seen["shown"] = [h.shown for h in s.hands]

        def lean(side, aside, ahead):
            x, y, z = spots[side]
            head.grip[side] = vr.Pose((-x + 0.18 * math.sin(aside), y, -z - 0.18 * math.sin(ahead)), np.eye(3))

        def go(frames):
            for _ in range(frames):
                L.mech["health"] = 1.0
                yield
        lean(0, 0.0, 0.3)
        lean(1, 0.25, 0.2)
        way, look = L.hips, L.pitch
        for _ in range(25):
            yield
        seen["straight"], seen["twist"], seen["up"] = _dot(way, L.hips), L.twist, L.pitch - look
        seen["walks"] = L.speed, _dot(L.vel, L.hips) / max(1e-6, L.speed)
        head.head = vr.Pose((0.0, 0.0, 0.0), vr.turned(tilt=-32))
        yield
        yield "headset_mech"
        head.head = vr.Pose()
        lean(1, 0.0, 0.0)
        head.buttons[1] = {"stick"}
        yield
        head.buttons[1] = set()
        yield from go(30)
        seen["middle"] = L.twist, L.pitch
        head.buttons[0] = {"stick"}
        yield from go(2)
        seen["scan"], head.buttons[0] = game.acts["scan"], set()
        lean(0, -0.3, 0.0)
        yield from go(12)
        right = np.cross(way, L.up)
        seen["left"] = float(np.dot(L.hips, right)), L.twist
        lean(0, 0.0, 0.0)
        for name, side in (("left", 0), ("right", 1)):
            L.cool.clear()
            L.kicks.clear()
            yield from go(10)
            L.cool.clear()
            L.kicks.clear()
            head.trigger[side] = 1.0
            yield from go(2)
            seen["fires " + name] = sorted(k for k, v in L.kicks.items() if v > 0)
            head.trigger[side] = 0.0
            yield from go(2)
        head.buttons[1] = {"second"}
        yield from go(2)
        seen["armed"] = L.armed
        head.buttons[1] = set()
        foe = L.add_mech("light", "reavers", L.put_flat(L.up, 0.0, 120.0))
        yield
        head.buttons[0] = {"second"}
        yield from go(2)
        head.buttons[0] = set()
        seen["marked"] = L.marked == foe.id
        yield from _made(game, 200)
        yield "headset_mech_marked"
        del L.mobs[foe.id]
        side = []
        for i, way in ((1, 1), (0, -1)):
            head.buttons[i] = {"first"}
            yield from go(3)
            side.append(game.acts["move"][0] * way)
            head.buttons[i] = set()
            yield from go(1)
        seen["steps"] = side
        called = []
        was, game._fire_support = game._fire_support, lambda: (called.append(1) if game.ctl.tap("t") else None, was())
        r.sticks.last = [-9.0, -9.0]
        for i in (0, 1):
            head.buttons[i] = {"first"}
            yield from go(2)
        seen["sky"] = len(called)
        head.buttons[0], head.buttons[1] = set(), set()
        yield from go(2)
        L.get_off()
        yield
        light = game.u.new_mech("light", "league")
        L.set_down_mech(light)
        L.climb(light)
        yield from _made(game)
        for side, p in enumerate(spots):
            yield from _hold(game, head, side, p)
        for i in (0, 1):
            head.buttons[i] = {"first"}
            yield from go(2)
        yield from go(15)
        seen["jets"] = L.jetting, len(called)
        yield "headset_mech_light"
        head.buttons[0], head.buttons[1] = set(), set()
        head.squeeze[0] = head.squeeze[1] = 0.0
        yield from go(40)
        seen["let go"] = L.jetting, dict(r.holds.values)
        game.view = "chase"
        yield from go(3)
        seen["chase"] = r.on, L.by_legs

    def _dot(a, b):
        return float(np.dot(a, b))
    from andopy_gui.maker import cosmos_reins
    _pictures(VOYAGE, _by_hand(start, play), "voyage", 9000, size=(640, 360))
    check("headset, a mech: at its sticks", seen.get("on") == "mech" and seen.get("held") == ["body", "legs"], seen)
    check("headset, a mech: with the player's own arms", seen.get("shown") == [False, False], seen)
    check("headset, a mech: its body turns, its legs go straight on",
          seen.get("straight", 0) > 0.999 and seen["twist"] < -0.15 and seen["up"] > 0.08, seen)
    check("headset, a mech: it walks", seen["walks"][0] > 1.0 and seen["walks"][1] > 0.95, seen["walks"])
    check("headset, a mech: the legs' stick pressed in scans", seen["scan"])
    check("headset, a mech: a stick pressed in, and its body's in the middle", abs(seen["middle"][0]) < 0.05 and
          abs(seen["middle"][1]) < 0.05, seen["middle"])
    check("headset, a mech: all of it turns", seen["left"][0] < -0.08 and abs(seen["left"][1]) < 0.05, seen["left"])
    check("headset, a mech: each side's weapons", seen["fires left"] == ["chest", "shoulder.l"] and
          seen["fires right"] == ["chest", "hand.r", "shoulder.r"], (seen["fires left"], seen["fires right"]))
    check("headset, a mech: one kind of weapon", seen["armed"] == "arms", seen["armed"])
    check("headset, a mech: somebody's marked", seen["marked"])
    check("headset, a mech: steps aside", all(v > 0.9 for v in seen["steps"]), seen["steps"])
    check("headset, a mech: both buttons, and it's the ship that fires", seen["sky"] == 1, seen["sky"])
    check("headset, a mech: or its jets", seen["jets"] == (True, 1) and seen["let go"] == (False, {}), seen)
    check("headset, a mech: from behind it's as it ever was", seen["chase"] == (None, None), seen["chase"])


def test_voyage_headset_driving():
    """By the wheel, in a headset: a car on the ground, a racing car, and a tube racer by its yoke."""
    from andopy_gui import vr
    seen = {}

    def start(g, game):
        yield from _set_out(g, "settler")
        L = game.land
        L.go_to(L.put_flat(L.up, 400.0, 300.0))
        for i in [i for i, m in L.mobs.items() if not m.look.get("own")]:
            del L.mobs[i]
        q = game.u.buy_car("coupe" if "coupe" in citycars.CARS else next(iter(citycars.CARS)), 2,
                           [L.system, L.body, *L.up])
        L._mechs_about()
        assert L.climb(q)
        yield from _made(game)

    def wheel(angle):
        """Both hands on it, turned so far (right)."""
        for side, a in ((0, 0.0), (1, math.pi)):
            x, y, z = (controls.WHEEL_AT @ np.array([controls.RIM * math.cos(a + angle),
                                                     controls.RIM * math.sin(a + angle), 0.0, 1.0]))[:3]
            G["head"].grip[side] = vr.Pose((-x, y, -z), np.eye(3))

    def play(game, head, s):
        G["head"] = head
        L, r = game.land, game.reins
        seen["on"] = r.on
        wheel(0.0)
        for _ in range(3):
            yield
        head.squeeze[0] = head.squeeze[1] = 1.0
        for _ in range(3):
            yield
        seen["held"] = len(r.holds["steer"].hands)
        head.trigger[1] = 1.0
        way = L.hips
        for _ in range(30):
            yield
        seen["straight"], seen["fast"] = float(np.dot(way, L.hips)), L.speed
        for i in range(12):
            wheel(0.9 * (i + 1) / 12)
            yield
        for _ in range(10):
            yield
        seen["wheel"], seen["right"] = r.holds["steer"].angle, float(np.dot(L.hips, np.cross(way, L.up)))
        yield from _made(game, 100)
        yield "headset_car"
        head.buttons[:] = [{"stick"}, set()]
        yield
        yield
        seen["scan"] = game.acts["scan"], game.acts["jump"]
        head.buttons[:] = [set(), {"stick"}]
        yield
        yield
        seen["handbrake"] = game.acts["scan"], game.acts["jump"]
        head.buttons[:] = [set(), set()]
        yield
        head.trigger[1], head.trigger[0] = 0.0, 1.0
        was = L.speed
        for _ in range(10):
            yield
        seen["slower"] = was - L.speed
        head.trigger[0] = 0.0
        for _ in range(200):
            if L.speed < 1:
                break
            yield
        head.buttons[0] = {"first"}
        yield
        yield
        head.buttons[0] = set()
        seen["out"] = L.mech is None
        u = game.u
        for name, kinds in (("tube", ("reef", "flare")), ("race", ("circuit", ))):
            head.squeeze[0] = head.squeeze[1] = 0.0
            p, way = next((p, w) for v in [u] for p in v.places.values() for w in v.raceways(p) if w["kind"] in kinds)
            u.you.money, u.you.system, u.ship.system, u.you.place, u.ship.place = 5e4, p.system, p.system, p.id, p.id
            g_ = game.view
            yield from _set_out(G, "pilot", u)
            yield from _made(game)
            game.view = g_
            assert game.enter_race(way, None)
            for _ in range(6000):
                yield
                if game.mode == "race" and game.then is None:
                    break
                time.sleep(0.01)
            yield from _made(game)
            seen[name] = r.on
            if name == "tube":
                for side, x in ((0, 1.0), (1, -1.0)):
                    at = next(m[1] for m in controls.make("wheel").grips if m[1][0] * x > 0)
                    yield from _hold(game, head, side, np.add(cosmos_reins.YOKE, at))
                a, b = head.grip[0].p.copy(), head.grip[1].p.copy()
                head.grip[0] = vr.Pose(a + (0.0, 0.07, 0.035), np.eye(3))
                head.grip[1] = vr.Pose(b + (0.0, -0.07, 0.035), np.eye(3))
            else:
                wheel(0.0)
                for _ in range(3):
                    yield
                head.squeeze[0] = head.squeeze[1] = 1.0
                for _ in range(3):
                    yield
                wheel(0.7)
            head.trigger[1] = 0.8
            for _ in range(6):
                yield
            seen[name + " acts"] = {k: game.acts.get(k) for k in ("steer", "lift", "throttle", "brake")}
            head.buttons[0] = {"stick"}
            yield
            yield
            seen[name + " stick"] = game.acts["boost"], game.acts["hand"], getattr(game.race.heat.me, "hand", None)
            head.buttons[0] = set()
            yield
            yield f"headset_{name}"
            head.trigger[1] = 0.0
            game.end_race()
            yield

    from andopy_gui.maker import cosmos_reins
    from procibattle import citycars
    from procibattle.hifi import controls
    G = {}

    def both(view, g):
        G.update(g)
        yield from _by_hand(start, play)(view, g)
    _pictures(VOYAGE, both, "voyage", 12000, size=(640, 360))
    check("headset, a car: two hands on its wheel", seen.get("on") == "car" and seen.get("held") == 2, seen)
    check("headset, a car: the sticks pressed in scan, and brake", seen["scan"] == (True, False)
          and seen["handbrake"] == (False, True), seen)
    check("headset, races: a stick pressed in is boost, or the handbrake", seen["tube stick"][0]
          and seen["race stick"][1], seen)
    check("headset, a car: straight on, and quick", seen["straight"] > 0.999 and seen["fast"] > 5, seen)
    check("headset, a car: turned right", abs(seen["wheel"] - 0.9) < 0.05 and seen["right"] > 0.05, seen)
    check("headset, a car: it brakes, and you get out", seen["slower"] > 2 and seen["out"], seen)
    t, c = seen.get("tube acts", {}), seen.get("race acts", {})
    check("headset, a tube racer: by its yoke", seen.get("tube") == "tube" and t["steer"] > 0.15 and t["lift"] > 0.2 and
          0.7 < t["throttle"] < 0.9, t)
    check("headset, a racing car: by its wheel", seen.get("race") == "race" and 0.2 < c["steer"] < 0.6 and
          0.7 < c["throttle"] < 0.9 and not c["brake"], c)


def _climbs(example, begin, feet, name, reach=9.0):
    """What comes of it when a player in a pretend headset jumps, and climbs the first thing to hold round about.
    begin(view, g): a generator that starts the game; reach: how far to look;
    feet(g): (the Feet, a function: where they are, or put there)."""
    from andopy_gui import vr
    seen = {}

    def play(view, g):
        yield from begin(view, g)
        head = vr.Pretend(size=(480, 480))
        head.grip[0] = head.aim[0] = head.grip[1] = head.aim[1] = vr.Pose((0.2, -0.6, -0.2), np.eye(3))
        s = vr.start(view, head, samples=1)
        s.world.want = True
        try:
            f, at = feet(g)
            for _ in range(3):
                yield
            floor, top = at()[1], 0.0
            head.buttons[1] = {"first"}
            for _ in range(60):
                yield
                head.buttons[1] = set()
                top = max(top, at()[1] + f.lift - floor)
            seen["jump"], seen["down"] = round(float(top), 2), round(float(at()[1] + f.lift - floor), 2)
            w, p, best = f.world, np.array(at(), float), None
            for r in np.arange(0.0, reach, 0.4 if reach < 10 else 0.7):
                for a in np.arange(0.0, 6.28, 0.52 if r else 7.0):
                    if best is not None:
                        break
                    q = p + (r * np.sin(a), 0, r * np.cos(a))
                    low = f.climber.floor(q)
                    if low is None or abs(low - p[1]) > 0.6 or not f.climber._room(np.array([q[0], low + 0.02, q[2]])):
                        continue
                    eye = np.array([q[0], low + f.tall, q[2]])
                    for b in np.arange(0.0, 6.28, 0.39):
                        for y in (1.7, 1.45, 1.2, 1.0):
                            h = np.array([q[0] + 0.5 * np.sin(b), low + y, q[2] + 0.5 * np.cos(b)])
                            got = w.hold(h, 0.1)
                            if got is not None and got[4] > 0 and got[2][1] > low + 0.6 and \
                                    not w.near(h, 0.03) and f.climber._clear(eye, h) and best is None:
                                best = np.array([q[0], low, q[2]]), h
            if best is None:
                seen["nothing"] = True
                return
            at(best[0])

            def to(h, side):
                rel = np.linalg.inv(s.world.origin[:3, :3]) @ (h - at() - (0, f.tall, 0))
                head.grip[side] = head.aim[side] = vr.Pose(rel, np.eye(3))
            for _ in range(4):
                to(best[1], 1)
                yield
            was = float(at()[1])
            head.squeeze[1] = 1.0
            yield
            yield
            seen["held"] = f.climber.held
            q = head.grip[1].p.copy()
            for k in range(40):
                head.grip[1] = head.aim[1] = vr.Pose(q - (0, 0.6 * (k + 1) / 40, 0), np.eye(3))
                yield
            seen["up"] = round(float(at()[1]) - was, 2)
            yield "climb"
            head.squeeze[1] = 0.0
            for _ in range(120):
                yield
            seen["then"], seen["off"] = round(float(at()[1]) - was, 2), f.climber.off and not f.climber.on
        finally:
            vr.stop(view)
        for _ in range(3):
            yield
        seen["gone"] = f.world is None

    _pictures(example, play, name, 4000, size=(640, 360))
    check(f"{name}: a jump, and down again", 0.4 < seen.get("jump", 0) < 1.6 and abs(seen["down"]) < 0.1, seen)
    check(f"{name}: a hold on something", seen.get("held"), seen)
    check(f"{name}: up by it", 0.45 < seen.get("up", 0) < 0.75, seen)
    check(f"{name}: let go of, and not left in the air", seen.get("off") is False and -1.5 < seen["then"] < 2.2, seen)
    check(f"{name}: out of the headset, no more of it", seen.get("gone"), seen)


def _played(call):
    """For _climbs: the game's own way in, till it's played."""
    def begin(view, g):
        call(g)
        for _ in range(1500):
            yield
            if g["game"].get("state") == "play":
                break
        for n in ("foes", "wisps", "mobs"):
            if n in g["game"]:
                g["game"][n] = []
    return begin


def _own_feet(g):
    s = g["game"]

    def at(p=None):
        if p is not None:
            s["pos"] = np.array(p, s["pos"].dtype)
        return s["pos"]
    return g["feet"], at


def test_climbing_crypt():
    """Fists on ledges in the games that have a player of their own (andopy_gui.afoot.Feet): a dungeon."""
    def start(g):
        g["game"].update(state="loading", loading=("crypt", 5, 1), hard=g["menu"]["hard"])
    _climbs("fps_crypt.py", _played(start), _own_feet, "climb_crypt")


def test_climbing_ashen():
    _climbs("ashen_spiral.py", _played(lambda g: g["start_run"]()), _own_feet, "climb_ashen")


def test_belt_ashen():
    """Flasks and clips on the belt, in a headset."""
    from andopy_gui import belt, vr
    seen = {}

    def play(view, g):
        yield from _played(lambda g: g["start_run"]())(view, g)
        head, run = vr.Pretend(size=(480, 480)), g["run"]
        head.grip[0] = head.aim[0] = vr.Pose((-0.3, -0.2, -0.4), np.eye(3))
        head.grip[1] = head.aim[1] = vr.Pose((0.2, -0.3, -0.4), np.eye(3))
        s = vr.start(view, head, samples=1)
        s.world.want = True
        try:
            run.update(flasks=2, ammo=1, hp=20.0)
            for role, name in (("rifle", "bow"), ("shotgun", "worn")):
                run["weapon"] = g["gear"].roll(role, g["ERA"], level=1, seed=3)
                g["gpu"].pop("hands", None)
                for _ in range(4):
                    yield
                seen[name] = sorted(s.belt.items)
            b = s.belt
            for name, to in (("pouch_1", (b.waist() @ np.append(belt.CHEST, 1.0))[:3]),
                             ("pouch_3", (0.19, -0.33, -0.46))):
                head.grip[0] = head.aim[0] = vr.Pose(b.place(name)[:3, 3], np.eye(3))
                yield
                yield
                head.squeeze[0] = 1.0
                yield
                yield
                head.grip[0] = head.aim[0] = vr.Pose((-0.25, -0.2, -0.45), np.eye(3))
                t = s.time
                while s.time - t < 0.4:
                    yield
                yield "belt_ashen_" + name
                head.grip[0] = head.aim[0] = vr.Pose(to, np.eye(3))
                yield
                yield
                head.squeeze[0] = 0.0
                yield
            seen["then"] = run["flasks"], run["hp"] > 60, run["ammo"] == g["magazine"](run["weapon"])
        finally:
            vr.stop(view)

    _pictures("ashen_spiral.py", play, "ashen", 4000, size=(480, 480))
    check("belt, ashen: a flask and a clip", seen.get("worn") == ["pouch_1", "pouch_3"], seen)
    check("belt, ashen: no clip for a bow, whose string's drawn", seen.get("bow") == ["pouch_1"], seen)
    check("belt, ashen: one's drunk, the other's in the gun", seen.get("then") == (1, True, True), seen)


def test_climbing_cinderhill():
    _climbs("cinderhill_vigil.py", _played(lambda g: g["begin"](3)), _own_feet, "climb_cinderhill", 24.0)


def test_climbing_blocks():
    """And a world of blocks."""
    def start(g):
        g["game"].update(state="loading", loader=g["procgen"].Loader(g["new_world"](5), "x"))
    _climbs("voxel_survival.py", _played(start), _own_feet, "climb_blocks")


def test_blocks_crawl():
    """In a headset, whoever crouches low enough gets through a gap one block high, and stays down till they're out."""
    from andopy_gui import posture, vr
    seen = {}

    def start(g):
        g["game"].update(state="loading", loader=g["procgen"].Loader(g["new_world"](5), "x"))

    def play(view, g):
        yield from _played(start)(view, g)
        s = g["game"]
        w = s["world"]
        x, z = int(s["centre"][0]) + 14, int(s["centre"][2])
        y = w.top(x, z)
        w.fill((x - 5, y - 1, z - 9), (x + 5, y - 1, z + 5), "stone")
        w.fill((x - 5, y, z - 9), (x + 5, y + 6, z + 5), "air")
        w.fill((x - 5, y, z - 4), (x + 5, y + 4, z), "stone")
        w.fill((x, y, z - 4), (x, y, z), "air")          # a tunnel, five blocks long
        s.update(clock=0.25, pos=np.array([x + 0.5, y, z + 2.5], np.float32), yaw=0.0, pitch=0.0, mobs=[])
        s["vel"][:] = 0.0
        head = vr.Pretend(size=(480, 480))
        head.grip[0] = head.aim[0] = head.grip[1] = head.aim[1] = vr.Pose((0.2, -0.6, -0.2), np.eye(3))
        stage = vr.start(view, head, samples=1)
        stage.world.want = True

        def walk(till, n=400):
            head.stick[0] = (0.0, 1.0)
            for _ in range(n):
                s["mobs"], s["hp"] = [], 20
                yield
                if s["pos"][2] < till:
                    break
            head.stick[0] = (0.0, 0.0)
            yield
        try:
            for _ in range(4):
                yield
            yield from walk(z - 9, 90)
            seen["tall"] = float(s["pos"][2]) - z, round(s["tall"], 2)
            head.head = vr.Pose((0.0, -0.75, 0.0))
            yield
            yield from walk(z - 1.5)
            seen["in"] = float(s["pos"][2]) - z, round(s["tall"], 2)
            yield "crawl"
            head.head = vr.Pose()                        # (stands up in there: the roof's in the way)
            for _ in range(20):
                yield
            seen["held"] = round(s["tall"], 2), round(posture.low(view), 2), round(float(g["sights"]()[1]) - y, 2)
            yield from walk(z - 5.5)
            for _ in range(30):
                yield
            seen["out"] = float(s["pos"][2]) - z, round(s["tall"], 2), round(posture.low(view), 2)
        finally:
            vr.stop(view)

    _pictures("voxel_survival.py", play, "blocks_crawl", 4000, size=(480, 300))
    check("crawling: not standing up", seen.get("tall", (0,))[0] > 1.0 and seen["tall"][1] == 1.8, seen)
    check("crawling: low enough, you're in", seen.get("in", (9,))[0] < -1.0 and seen["in"][1] == 0.95, seen)
    check("crawling: no standing up in there", seen.get("held", (0,))[0] == 0.95 and 0.6 < seen["held"][2] < 0.95, seen)
    check("crawling: up again on the far side", seen.get("out", (0,))[0] < -5 and seen["out"][1] == 1.8 and
          seen["out"][2] < 0.1, seen)


def test_sneaking_crypt():
    """In a headset, what sleeps in the crypt notices a crouching player later, and one who leans out sooner."""
    from andopy_gui import vr
    seen = {}

    def play(view, g):
        def start(g):
            g["game"].update(state="loading", loading=("crypt", 5, 1), hard=g["menu"]["hard"])
        kept = []
        for _ in range(3):
            yield
        start(g)
        for _ in range(1500):
            yield
            if g["game"].get("state") == "play":
                break
        s = g["game"]
        kept = s["foes"][:1]
        s["foes"] = kept
        foe = kept[0]
        head = vr.Pretend(size=(320, 320))
        stage = vr.start(view, head, samples=1)
        stage.world.want = True
        sight, asked = g["line_of_sight"], []
        g["line_of_sight"] = lambda a, b: (asked.append(np.array(b, float)), True)[1]
        try:
            for name, at in (("standing", (0.0, 0.0, 0.0)), ("crouched", (0.0, -0.6, 0.0)),
                             ("leaning", (0.3, 0.0, 0.0))):
                head.head = vr.Pose(at)
                foe["state"] = "chase"
                yield
                yield
                foe["pos"] = s["pos"] + np.array((0.0, 0.0, 8.0), s["pos"].dtype)
                foe["state"] = "idle"
                asked.clear()
                yield
                eyes = [a - s["pos"] for a in asked if abs(a[1] - s["pos"][1] - 1.5) < 0.01]   # (others look too)
                off = float(np.linalg.norm(eyes[0][[0, 2]])) if eyes else None
                seen[name] = foe["state"] != "idle", off
        finally:
            g["line_of_sight"] = sight
            vr.stop(view)

    _pictures("fps_crypt.py", play, "crypt_sneak", 4000, size=(480, 300))
    check("sneaking: 8 m off, standing, it hears you", seen.get("standing", (0,))[0] is True, seen)
    check("sneaking: crouched, it doesn't", seen.get("crouched", (1,))[0] is False, seen)
    check("sneaking: it looks for your head", seen.get("leaning", (0, 0))[0] and 0.2 < seen["leaning"][1] < 0.4, seen)


def test_crouch_key():
    """At a screen, Ctrl or Z crouches: you see from lower, walk slower, and what sleeps notices you later."""
    from andopy_gui import posture
    seen = {}

    def start(g):
        g["game"].update(state="loading", loading=("crypt", 5, 1), hard=g["menu"]["hard"])

    def play(view, g):
        for _ in range(3):
            yield
        start(g)
        for _ in range(1500):
            yield
            if g["game"].get("state") == "play":
                break
        s, ctl = g["game"], g["ctl"]
        s["foes"] = s["foes"][:1]
        foe = s["foes"][0]
        sight = g["line_of_sight"]
        g["line_of_sight"] = lambda a, b: True

        def rest(n):
            for _ in range(n):
                foe["pos"], foe["state"] = s["pos"] + np.array((0.0, 0.0, 8.0), s["pos"].dtype), "idle"
                yield
        try:
            for name in ("standing", "crouched", "up", "toggled", "again"):
                if name == "crouched":
                    ctl.held.add("control_l")
                elif name == "up":
                    ctl.held.discard("control_l")
                elif name in ("toggled", "again"):
                    ctl.tapped.add("z")
                yield from rest(40)
                seen[name] = (round(float(g["cam"].position[1] - s["pos"][1]), 2), posture.crouched(view),
                              foe["state"] != "idle")
        finally:
            g["line_of_sight"] = sight
            ctl.held.discard("control_l")

    _pictures("fps_crypt.py", play, "crypt_crouch", 4000, size=(480, 300))
    for name in ("standing", "up", "again"):
        check(f"crouch key: {name}, you're up, and heard", seen.get(name, (0, 1, 0))[0] > 1.5 and seen[name][1:] ==
              (False, True), seen)
    for name in ("crouched", "toggled"):
        check(f"crouch key: {name}, you're down, and not", seen.get(name, (9, 0, 1))[0] < 1.0 and seen[name][1:] ==
              (True, False), seen)


def test_crouch_button():
    """On a touch screen a tap of CROUCH goes down, and another gets up."""
    from andopy_gui import posture

    def blocks(g):
        g["game"].update(state="loading", loader=g["procgen"].Loader(g["new_world"](5), "x"))

    def crypt(g):
        g["game"].update(state="loading", loading=("crypt", 5, 1), hard=g["menu"]["hard"])

    for name, start in (("fps_crypt", crypt), ("ashen_spiral", lambda g: g["start_run"]()),
                        ("cinderhill_vigil", lambda g: g["begin"](3)), ("voxel_survival", blocks)):
        seen = {}

        def play(view, g):
            yield from _played(start)(view, g)
            for _ in range(5):
                yield
            x0, y0, x1, y1 = g["low_btn"].rect()
            seen["fits"] = [n.name for n in g["pad"]._regions if n.name not in ("crouch", "drag") and _over(
                n.rect(), (x0, y0, x1, y1))]
            for what in ("up", "down", "again"):
                if what != "up":
                    for how in ("down", "up"):
                        harness.touch(view, how, (x0 + x1) / 2, (y0 + y1) / 2, 7)
                        for _ in range(20):
                            yield
                seen[what] = posture.crouched(view), posture.sink(view) > 0.4
                if what == "down":
                    yield "down.png"
        _pictures(f"{name}.py", play, f"{name}_crouch", 4000, size=(960, 540))
        check(f"crouch button: {name}", seen == {"fits": [], "up": (False, False), "down": (True, True),
                                                 "again": (False, False)}, seen)


def _over(a, b):
    """Whether two rects (x0, y0, x1, y1) have any of the screen in common."""
    return min(a[2], b[2]) - max(a[0], b[0]) > 1 and min(a[3], b[3]) - max(a[1], b[1]) > 1


def test_blocks_crawl_by_key():
    """At a screen Ctrl gets you through a gap one block high; let go of in there, you stay down till you're out."""
    seen = {}

    def start(g):
        g["game"].update(state="loading", loader=g["procgen"].Loader(g["new_world"](5), "x"))

    def play(view, g):
        yield from _played(start)(view, g)
        s, keys = g["game"], g["ctl"].held
        w = s["world"]
        x, z = int(s["centre"][0]) + 14, int(s["centre"][2])
        y = w.top(x, z)
        w.fill((x - 5, y - 1, z - 9), (x + 5, y - 1, z + 5), "stone")
        w.fill((x - 5, y, z - 9), (x + 5, y + 6, z + 5), "air")
        w.fill((x - 5, y, z - 4), (x + 5, y + 4, z), "stone")
        w.fill((x, y, z - 4), (x, y, z), "air")          # a tunnel, five blocks long
        s.update(clock=0.25, pos=np.array([x + 0.5, y, z + 2.5], np.float32), yaw=0.0, pitch=0.0, mobs=[])
        s["vel"][:] = 0.0

        def walk(till, n=400):
            keys.add("w")
            for _ in range(n):
                s["mobs"], s["hp"] = [], 20
                yield
                if s["pos"][2] < till:
                    break
            keys.discard("w")
            yield
        try:
            yield from walk(z - 9, 90)
            seen["tall"] = float(s["pos"][2]) - z, round(s["tall"], 2)
            keys.add("control_l")
            for _ in range(20):
                yield
            yield from walk(z - 1.5)
            seen["in"] = float(s["pos"][2]) - z, round(s["tall"], 2)
            keys.discard("control_l")
            for _ in range(20):
                yield
            yield "crawl"
            seen["held"] = round(s["tall"], 2), round(float(g["cam"].position[1]) - y, 2)
            yield from walk(z - 5.5)
            for _ in range(30):
                yield
            seen["out"] = float(s["pos"][2]) - z, round(s["tall"], 2), round(float(g["cam"].position[1]) - y, 2)
        finally:
            keys.difference_update(("w", "control_l"))

    _pictures("voxel_survival.py", play, "blocks_crawl_key", 4000, size=(480, 300))
    check("crawling by key: not standing up", seen.get("tall", (0,))[0] > 1.0 and seen["tall"][1] == 1.8, seen)
    check("crawling by key: low enough, you're in", seen.get("in", (9,))[0] < -1.0 and seen["in"][1] == 0.95, seen)
    check("crawling by key: no getting up in there", seen.get("held", (0,))[0] == 0.95 and
          0.6 < seen["held"][1] < 0.95, seen)
    check("crawling by key: up again on the far side", seen.get("out", (0,))[0] < -5 and seen["out"][1:] == (1.8, 1.62),
          seen)


def test_blocks_burst():
    """What's dug up bursts into little cubes: they pile up, and in a headset a grip picks one up and throws it."""
    from andopy_gui import vr
    seen = {}

    def start(g):
        g["game"].update(state="loading", loader=g["procgen"].Loader(g["new_world"](5), "x"))

    def play(view, g):
        yield from _played(start)(view, g)
        s = g["game"]
        w = s["world"]
        x, z = int(s["centre"][0]) + 14, int(s["centre"][2])
        y = w.top(x, z)
        w.fill((x - 5, y - 1, z - 6), (x + 5, y - 1, z + 4), "grass")
        w.fill((x - 5, y, z - 6), (x + 5, y + 6, z + 4), "air")
        for k, name in enumerate(("stone", "log", "glass", "leaves", "bricks", "gold_ore")):
            w.set(x - 2 + k % 3 * 2, y + k // 3, z - 2, name)
        s.update(clock=0.25, pos=np.array([x + 0.5, y, z + 1.5], np.float32), yaw=0.0, pitch=-20.0, mobs=[])
        s["vel"][:] = 0.0
        for _ in range(12):
            yield
        w.set(x, y + 1, z - 1, "dirt")                   # this one by digging it
        s["pitch"] = 0.0
        view._dispatch("keydown", "f") if hasattr(view, "_dispatch") else g["keys"].add("f")
        for _ in range(60):
            yield
            if len(w.bits):
                break
        g["keys"].discard("f")
        seen["dug"] = len(w.bits), w.get(x, y + 1, z - 1)
        s["pitch"] = -20.0
        for k in range(6):
            w.smash(x - 2 + k % 3 * 2, y + k // 3, z - 2, push=(0, 1, 1))
        for _ in range(9):
            yield
        yield "burst"
        for _ in range(100):
            yield
        yield "pile"
        seen["pile"] = len(w.bits), w.bits.awake, g["gpu"]["r"].stats.get("bits", 0)
        head = vr.Pretend(size=(480, 480))
        head.grip[0] = head.aim[0] = head.grip[1] = head.aim[1] = vr.Pose((0.2, -0.6, -0.2), np.eye(3))
        stage = vr.start(view, head, samples=1)
        stage.world.want = True
        try:
            for _ in range(4):
                yield
            rows = w.bits.look()
            near = rows[np.argmin(np.linalg.norm(rows[:, :3] - (x + 0.5, y, z), axis=1)), :3].astype(float)

            def to(p):
                o = stage.world.origin
                head.grip[1] = head.aim[1] = vr.Pose(np.linalg.inv(o[:3, :3]) @ (p - o[:3, 3]), np.eye(3))
            to(near)
            yield
            to(near)
            head.squeeze[1] = 1.0
            yield
            yield
            seen["held"] = dict(w.bits._held).get(1) is not None, g["feet"].climbing
            i = w.bits._held[1][0] if seen["held"][0] else 0
            for k in range(20):
                to(near + (0, 0.05 * k, 0))
                yield
            seen["up"] = i and float(w.bits.where(i)[1, 3] - near[1])
            yield "held"
            for k in range(6):
                to(near + (0, 0.95, -0.09 * k))
                yield
            head.squeeze[1] = 0.0
            yield
            yield
            seen["left"] = not w.bits._held
            for _ in range(30):
                yield
            seen["thrown"] = i and w.bits.where(i) is not None and float(near[2] - w.bits.where(i)[2, 3])
        finally:
            vr.stop(view)

    _pictures("voxel_survival.py", play, "blocks_burst", 4000, size=(960, 600))
    check("blocks: digging one out bursts it", seen.get("dug") == (125, 0), seen)
    check("blocks: they pile up, and are drawn", seen.get("pile", (0,))[0] > 700 and seen["pile"][1] < 60 and
          seen["pile"][2] == seen["pile"][0], seen)
    check("blocks: a grip picks one up", seen.get("held") == (True, False) and 0.6 < seen["up"] < 1.2, seen)
    check("blocks: and throws it", seen.get("left") and seen["thrown"] > 0.5, seen)


def test_voyage_lockers():
    """Lockers, drawers and the lever that turns a room's lights down, by hand."""
    from andopy_gui import vr
    seen = {}

    def play(view, g):
        head = vr.Pretend(size=(480, 480))
        kept = dict(vr.settings())
        vr.settings().update(inside=True)
        s = vr.start(view, head, samples=1)
        game = g["game"]
        try:
            yield from _set_out(g, "pilot")
            yield from _made(game)
            while game._out() is False:
                yield
            yield from _made(game)
            stuff, d = game.stuff, game.deck
            head.grip[0] = head.aim[0] = vr.Pose((-0.3, -0.5, -0.2), np.eye(3))

            def to(p, side=1):
                rel = np.linalg.inv(np.linalg.inv(stuff.seen[1]) @ s.world.origin)
                head.grip[side] = head.aim[side] = vr.Pose((rel @ np.append(p, 1.0))[:3], np.eye(3))

            for _ in range(4):
                yield
            seen["kinds"] = sorted({t.leaf.kind for t in stuff.hung})
            for kind in seen["kinds"]:
                for t in (t for t in stuff.hung if t.leaf.kind == kind):
                    x = t.leaf
                    mid = np.array([(x.lo[0] + x.hi[0]) / 2, (x.lo[1] + x.hi[1]) / 2, x.hi[2]])
                    spot = {"door": np.array([x.hi[0] - 0.09, x.hi[1] * 0.5, x.hi[2]]), "drawer": mid,
                            "lever": np.array([0, 0, 0.165])}[kind]

                    def on(v):
                        m = x.at(v)
                        return m[:3, :3] @ spot + m[:3, 3]
                    out = x.base[:3, 2] * (1, 0, 1)
                    at = on(0.0) + out / np.linalg.norm(out) * 0.6
                    if d.inn.floor(at[0], at[2], 0.2) is not None:
                        break
                else:
                    continue
                d.at, d.yaw, d.pitch = (float(at[0]), float(at[2])), math.atan2(-out[0], -out[2]), -0.3
                for _ in range(4):
                    yield
                for _ in range(10):
                    to(on(0.0))
                    yield
                lit = max(max(c) for _, c, _ in stuff.lit(d.inn.lamps)[0]), stuff.lit(d.inn.lamps)[1]
                head.squeeze[1] = 1.0
                yield
                yield
                held, most = x.hold[1] is not None, x.ends[1] * 0.8
                for k in range(30):
                    to(on(most * (k + 1) / 30))
                    yield
                t0 = s.time
                while s.time - t0 < 0.3:
                    yield
                seen[kind] = held, round(x.share, 2), t.moved, game.near is None
                if kind == "lever":
                    room = d.inn.room_of(x.data)
                    now = [max(c) for (q, c, _), (_, w, _) in zip(stuff.lit(d.inn.lamps)[0], d.inn.lamps)
                           if d.inn.where(q[0], q[2]) is room and max(w) > 0]
                    seen["dim"] = lit[1], round(stuff.lit(d.inn.lamps)[1], 2), max(now) < lit[0] * 0.6
                yield "lockers_" + kind
                head.squeeze[1] = 0.0
                for _ in range(3):
                    yield
            hand, walls = head.head, 0                   # behind things: a shot's stopped there, and not in the open
            head.head = vr.Pose((0.2, -0.6, 0.0), hand.R)
            for _ in range(3):
                yield
            eye = np.array([d.at[0], 0.7, d.at[1]])
            for a in np.arange(0.0, 6.28, 0.3):
                got = d.cover(eye + (0.0, 0.0, 0.0), eye + (math.sin(a) * 30, 0.0, math.cos(a) * 30))
                walls += got is not None and 0.0 < math.hypot(got[0] - eye[0], got[2] - eye[2]) < 30
            seen["cover"] = round(d.low, 2), round(math.hypot(*d.lean), 2), walls, d.cover(eye, eye + 0.4)
            head.head = hand
            yield
            yield
            left = {i: t.leaf.share for i, t in enumerate(stuff.hung) if t.leaf.value}
            game.view = "chase"
            for _ in range(3):
                yield
            seen["off"] = stuff.world is None and not stuff.hung
            game.view = "eyes"
            for _ in range(6):
                yield
            back = {i: t.leaf.share for i, t in enumerate(stuff.hung) if t.leaf.value}
            seen["kept"] = len(left) > 0 and left.keys() == back.keys(), [t.moved for t in stuff.hung].count(True)
        finally:
            vr.settings().update(kept)
            vr.stop(view)

    _pictures(VOYAGE, play, "voyage", 9000, size=(640, 360))
    check("lockers: the rules know you're down low behind something", seen.get("cover", (0,))[0] == 0.6 and
          abs(seen["cover"][1] - 0.2) < 0.02 and 17 <= seen["cover"][2] and seen["cover"][3] is None, seen.get("cover"))
    check("lockers: there are all kinds", seen.get("kinds") == ["door", "drawer", "lever"], seen)
    for kind in seen.get("kinds", ()):
        got = seen.get(kind, (False, 0, False))
        check(f"lockers: a {kind} goes with the hand", got[0] and abs(got[1] - 0.8) < 0.06 and got[2], seen)
    check("lockers: the lever turns the lights down", seen.get("dim", (0, 1, 0))[1] < 0.5 and seen["dim"][2], seen)
    check("lockers: they're left as they were", seen.get("off") and seen.get("kept", (0, ))[0], seen)


def test_voyage_belt():
    """What's worn, in a headset: guns and a knife in their holsters, grenades and medkits on the belt, on a planet."""
    from andopy_gui import belt, vr
    seen = {}

    def ground(g, game):
        yield from _set_out(g, "settler")
        yield from _made(game)

    def play(game, head, s):
        from procibattle import deepspace as ds
        L, u, kit = game.land, game.u, game.kit
        L.f["guns"][:] = ["pistol", "rifle", "lance"]
        L.f["gun"] = "pistol"
        u.you.pack.update(medkit=2, grenade=2)
        L.f["health"], L.mobs = 40.0, {}

        def to(side, p, R=np.eye(3)):
            head.grip[side] = head.aim[side] = vr.Pose(p, R)

        def grab(side, name, away):
            to(side, b.place(name)[:3, 3])
            yield
            yield
            head.squeeze[side] = 1.0
            yield
            yield
            to(side, away)
            yield

        to(0, (-0.2, -0.35, -0.4))
        to(1, (0.2, -0.3, -0.4))
        for _ in range(20):
            yield
        b = kit.belt
        seen["worn"] = b is not None and dict(kit.where)
        head.head = vr.Pose((0.0, 0.0, 0.0), vr.turned(0.0, -50.0))
        for _ in range(4):
            yield
        yield "belt_worn"
        seen["rows"] = len(kit.rows(game.pic))
        head.head = vr.Pose((0.0, 0.0, 0.0), np.eye(3))
        yield from grab(1, "hip_right" if kit.where["lance"] == "hip_right" else "shoulder_right", (0.2, -0.3, -0.4))
        head.squeeze[1] = 0.0
        yield
        seen["drawn"] = L.f["gun"], dict(kit.where)
        yield from grab(1, kit.where["knife"], (0.15, -0.2, -0.4))
        head.squeeze[1] = 0.0
        for _ in range(4):
            yield
        seen["knife"] = kit.hand, game.in_hand(), len(kit.where)
        head.trigger[1] = 1.0
        yield
        yield
        head.trigger[1] = 0.0
        yield "belt_knife"
        m = L._beast(max(L.species, key=lambda q: q.bold), ds.add(L.p, L.ahead, 1.2))
        L.pitch, blows = 0.0, []

        def there():
            """In front of the hand, however small it is."""
            return ds.add(ds.add(L.eye(), L.ahead, 1.3), L.up, -0.45 - m.size * 0.5)
        for swing in range(2):
            m.health, m.mode = 500.0, "graze"
            to(1, (0.1, -0.45, -0.05))
            for k in range(20):                          # (it's drawn back slowly)
                yield
            t = s.time
            while s.time - t < 0.3:
                m.p, m.health = there(), min(m.health, 500.0)
                to(1, (0.1, -0.45, -0.05 - min(1.2, 9.0 * (s.time - t))))
                yield
                seen["fast"] = max(seen.get("fast", 0.0), round(float(np.linalg.norm(s.hands[1].speed)), 2))
            blows.append(500.0 - m.health)
            if not swing:                                # (or with the trigger, for a hand that's still)
                to(1, (0.1, -0.45, -0.3))
                for k in range(20):
                    yield
                m.p, m.health, head.trigger[1] = there(), 500.0, 1.0
                yield
                yield
                seen["thrust"], head.trigger[1] = 500.0 - m.health, 0.0
            for k in range(20):
                yield
        seen["cut"] = blows
        L.mobs = {}
        yield from grab(0, "pouch_1", (-0.3, -0.35, -0.45))
        t = s.time
        while s.time - t < 0.4:
            yield
        yield "belt_medkit"
        seen["held"] = b.held[0] is not None, u.you.pack.get("medkit")
        to(0, tuple((b.waist() @ np.append(belt.CHEST, 1.0))[:3]))
        yield
        yield
        seen["healed"] = L.f["health"], u.you.pack.get("medkit")
        head.squeeze[0] = 0.0
        yield
        yield
        yield from grab(0, "pouch_4", (-0.2, -0.3, -0.2))
        for k in range(8):
            to(0, (-0.2, -0.3 + 0.02 * k, -0.2 - 0.1 * k))
            yield
        head.squeeze[0] = 0.0
        yield
        yield
        q = L.shells[0] if L.shells else None
        seen["thrown"] = q is not None and (q.what, round(ds.dot(q.vel, L.ahead), 1), round(math.dist(q.p, L.eye()), 1),
                                            u.you.pack.get("grenade"))
        yield "belt_thrown"
        for _ in range(400):
            yield
            if not L.shells:
                break
        seen["burst"] = not L.shells
        game.view = "chase"
        yield
        yield
        seen["behind"] = kit.belt, kit.hand

    _pictures(VOYAGE, _by_hand(ground, play), "voyage", 9000, size=(640, 360))
    w = seen.get("worn") or {}
    check("belt: the guns that aren't in the hand, and a knife", sorted(w) == ["knife", "lance", "rifle"] and
          w["knife"] == "hip_left" and w["rifle"].startswith("shoulder"), seen)
    check("belt: all of it drawn", seen.get("rows") == 5, seen)
    check("belt: a long gun from the shoulder, and the pistol where it was",
          seen["drawn"][0] == "rifle" and seen["drawn"][1]["pistol"] == w["rifle"], seen)
    check("belt: the knife", seen["knife"] == ("knife", "knife", 3), seen)
    check("belt: a swing is a blow, once", len(seen["cut"]) == 2 and all(20 < n < 120 for n in seen["cut"]), seen)
    check("belt: and a pull of the trigger", 20 < seen["thrust"] < 60, seen)
    check("belt: a medkit in the hand", seen["held"] == (True, 2), seen)
    check("belt: used at the chest", seen["healed"][0] > 60 and seen["healed"][1] == 1, seen)
    check("belt: a grenade, thrown ahead", seen["thrown"] and seen["thrown"][0] == "grenade" and
          seen["thrown"][1] > 2 and seen["thrown"][2] < 4 and seen["thrown"][3] == 1, seen)
    check("belt: it bursts", seen["burst"], seen)
    check("belt: seen from behind, there's a gun in the hand", seen["behind"] == (None, "gun"), seen)


def test_voyage_climbing():
    """On your own feet: a jump indoors; and by hand, up the furniture of a station."""
    from andopy_gui import vr
    seen = {}

    def start(g, game):
        yield from _set_out(g, "pilot")
        yield from _made(game)
        while game._out() is False:
            yield
        yield from _made(game)

    def play(game, head, s):
        d = game.deck
        head.grip[0] = head.aim[0] = vr.Pose((-0.3, -0.6, -0.2), np.eye(3))
        d.folk = []
        floor, top = d.y, 0.0
        head.buttons[1] = {"first"}
        for k in range(60):
            yield
            head.buttons[1] = set()
            top = max(top, d.y - floor)
        seen["jump"] = round(top, 2), round(d.y - floor, 3)
        w, best = game.stuff.world, None
        for r in d.inn.rooms:                            # something to hold, as high as a chest, by where one can stand
            for x in np.arange(r.x0 + 0.4, r.x1 - 0.4, 0.45):
                for z in np.arange(r.z0 + 0.4, r.z1 - 0.4, 0.45):
                    if best is None and d.inn.floor(x, z, 0.3) is not None:
                        for a in np.arange(0, 6.28, 0.785):
                            way = np.array([np.sin(a), 0.0, np.cos(a)])
                            for y in (1.5, 1.1, 0.9):
                                p = np.array([x, r.y + y, z]) + way * 0.45
                                got = w.hold(p, 0.08)
                                if best is None and got is not None and got[4] > 60 and got[2][1] - r.y > 0.7 and \
                                        w.near(p, 0.03) == [] and game.climb.climber._clear(
                                            np.array([x, r.y + 1.66, z]), p):
                                    best = (x, z), float(a), p, got[2]
        (x, z), a, p, on = best
        d.at, d.yaw, d.pitch = (float(x), float(z)), a, 0.0
        for _ in range(4):
            yield

        def to(q, side):
            """A hand to a place in the rooms."""
            rel = np.linalg.inv(np.linalg.inv(game.stuff.seen[1]) @ s.world.origin)
            head.grip[side] = head.aim[side] = vr.Pose((rel @ np.append(q, 1.0))[:3], np.eye(3))
        game.near = None
        for _ in range(3):
            to(p, 1)
            yield
        head.squeeze[1] = 1.0
        yield
        yield
        c = game.climb.climber
        seen["held"], was = game.climb.held, d.y
        yield "climb_room"
        q = head.grip[1].p.copy()
        for k in range(40):                              # and down with the hand: up with the rest
            head.grip[1] = head.aim[1] = vr.Pose(q - (0, 0.7 * (k + 1) / 40, 0), np.eye(3))
            yield
        seen["up"] = round(d.y - was, 2), s.hands[1].shape
        yield "climb_room_up"
        head.squeeze[1] = 0.0
        for _ in range(90):
            yield
        seen["then"] = round(d.y - was, 2), c.on, c.off, d.inn.floor(*d.at, 0.28)
        head.stick[0] = (0.0, -1.0)
        for _ in range(200):
            yield
            if not c.off:
                break
        head.stick[0] = (0.0, 0.0)
        seen["back"] = round(d.y - was, 2), c.off

    _pictures(VOYAGE, _by_hand(start, play), "voyage", 9000, size=(640, 360))
    check("climbing: a jump indoors", 0.5 < seen.get("jump", (0, 1))[0] < 0.75 and seen["jump"][1] == 0, seen)
    check("climbing: a hold on the furniture", seen.get("held"), seen)
    check("climbing: up by it, as far as the hand came down", 0.6 < seen.get("up", (0, ))[0] < 0.75 and
          seen["up"][1] == "hold", seen)
    check("climbing: stood on something, then", seen.get("then", (0, 0))[1], seen)
    check("climbing: back on the floor", seen.get("back", (1, 1)) == (0.0, False), seen)


def test_voyage_weightless():
    """Aboard your own ship with her gravity off: you drift, what's loose does, and it all comes down again."""
    from andopy_gui import vr
    seen = {}

    def start(g, game):
        yield from _set_out(g, "pilot")
        yield from _made(game)
        game._leave()
        yield
        for _ in range(600):
            if game.mode == "aboard":
                break
            game._aboard()
            yield
        yield from _made(game)

    def play(game, head, s):
        d, c = game.deck, None
        head.grip[0] = head.aim[0] = vr.Pose((-0.3, -0.6, -0.2), np.eye(3))
        head.grip[1] = head.aim[1] = vr.Pose((0.3, -0.6, -0.2), np.eye(3))
        seen["where"] = game.mode, game.view, game.parked, game.adrift
        floor, game.weightless = d.y, True
        for _ in range(60):
            yield
        c = game.climb.climber
        seen["up"] = round(d.y - floor, 2), c is not None and c.adrift and c.off
        things = [t for t in game.stuff.things if t.own is None]
        seen["things"] = sum(t.moved for t in things), len(things)
        head.stick[0] = (0.0, 1.0)                       # the jets, till there's a wall
        was = d.at
        for _ in range(40):
            yield
        head.stick[0] = (0.0, 0.0)
        seen["jets"] = round(math.dist(d.at, was), 2)
        for _ in range(60):
            yield
        seen["inside"] = d.inn.where(*d.at) is not None
        yield "weightless"
        game.weightless = False
        for _ in range(120):
            yield
        y = d.inn.floor(*d.at, 0.28)
        seen["down"] = c.off, c.on, y is not None and round(d.y - y, 2)

    _pictures(VOYAGE, _by_hand(start, play), "voyage", 9000, size=(640, 360))
    check("weightless: aboard, out in space", seen.get("where") == ("aboard", "eyes", False, False), seen)
    check("weightless: you drift", seen["up"][0] > 0.02 and seen["up"][1], seen)
    check("weightless: so does what's loose", seen["things"][0] >= seen["things"][1] * 0.6, seen)
    check("weightless: little jets, and walls", seen["jets"] > 0.15 and seen["inside"], seen)
    check("weightless: and down again", seen["down"][1] or not seen["down"][0], seen)


def _by_a_rock(g, game, least=70.0, most=220.0):
    """Your ship stands by an asteroid, and the two of you wait till it's been made: yields, and gives the rock."""
    from procibattle import deepspace as ds
    yield from _set_out(g, "pilot")
    yield from _made(game)
    game._leave()
    for _ in range(5):
        yield
    sc, u = game.sc, game.u
    for s in u.systems:
        s.danger = 0
    p = next((p for p in u.spots() if p.kind == "belt" and p.body < 0), None)
    if p is None:
        p = next(p for p in u.places.values() if p.kind == "belt" and p.body < 0)
        u.you.system = p.system
        sc.enter(p.system)
    sc.ship.at, sc.ship.vel = p.at, (0.0, 0.0, 0.0)
    for _ in range(80):
        yield
    for m in list(sc.movers.values()):
        m.mode, m.quarry = "loop", -1
    k = min((k for k in sc.rocks if least < k.size < most), key=lambda k: ds.size(sc.rel(k.at)))
    way = ds.unit(sc.rel(k.at))
    sc.ship.at = sc.space.move(k.at, ds.mul(way, -k.size * 0.5 - 45.0))
    sc.ship.vel, sc.ship.q = (0.0, 0.0, 0.0), ds.facing(way, (0.0, 1.0, 0.1))
    for _ in range(200):
        yield
        if game.stones.shape(k) is not None:
            break
    return k


def test_voyage_asteroid():
    """An asteroid: scanned, held on to, pulled along, and dug into by hand till there's ore in the hold."""
    from andopy_gui import physics, vr
    from procibattle import deepspace as ds
    seen = {}

    def start(g, game):
        k = seen["rock"] = yield from _by_a_rock(g, game)
        sc = game.sc
        seen["made"] = game.stones.shape(k) is not None
        seen["lodes"] = len(sc.lodes_of(k))
        way = ds.unit((0.3, 0.5, 0.8))                  # (the same each time, however long it took to be made)
        w = sc.works[k.key]
        ways = [ds.unit(ds.add(way, (x / 2, y / 2, z / 2))) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)]
        way = min(ways, key=lambda d: float(w.whole(ds.mul(d, w._out(d) - 7.0))[0]))    # (not in a ridge's side)
        seen["why"], seen["ship"] = sc.may_walk(), game.u.ship
        t = sc.turned(k)                                 # (it's straight ahead of you then, however it's turned by now)
        sc.ship.q = ds.facing(ds.qturn(t, ds.mul(way, -1.0)), ds.qturn(t, (0.0, 1.0, 0.1)))
        game.get_out()
        for _ in range(5):                               # (the game turns you to your ship, a frame or two on)
            yield
        sc.ship.at = sc.space.move(k.at, ds.qturn(sc.turned(k), ds.mul(way, w._out(way) + 3.0)))
        game.walk.face(sc.rel(k.at))
        yield

    def play(game, head, s):
        sc, w, k, c = game.sc, game.walk, seen.pop("rock"), seen.pop("ship")
        for i, x in enumerate((-0.3, 0.3)):
            head.grip[i] = head.aim[i] = vr.Pose((x, -0.6, -0.2), np.eye(3))
        for _ in range(20):
            yield
        seen["by"] = w.on is k, w.mesh is not None, game.stones.tool(), round(w.far, 1)
        yield "rock_by.png"
        head.stick[0] = (0.0, 1.0)
        for _ in range(60):
            yield
        head.stick[0] = (0.0, 0.0)
        for _ in range(30):
            yield
        C = w.climber
        eye = C.p + (0, 1.66, 0)
        near = w.world.near(eye, 4.0, physics.THINGS)
        seen["stopped"] = round(near[0][1], 2) if near else None
        if near:
            q = near[0][2] + (eye - near[0][2]) / np.linalg.norm(eye - near[0][2]) * 0.05
            T = s.world.ground.T @ s.world.origin[:3, :3]
            head.grip[1] = head.aim[1] = vr.Pose((0.5, -0.5, 0.3), np.eye(3))    # (or the left takes the cutter's grip)
            head.grip[0] = head.aim[0] = vr.Pose(T.T @ (q - eye), np.eye(3))
            for _ in range(3):
                yield
            head.squeeze[0] = 1.0
            yield
            yield
            seen["held"], was = C.held, C.p.copy()
            h = head.grip[0].p.copy()
            for i in range(20):
                head.grip[0] = head.aim[0] = vr.Pose(h - (0, 0.3 * (i + 1) / 20, 0), np.eye(3))
                yield
            seen["pulled"] = np.round(C.p - was, 2).tolist()
            yield "rock_held.png"
            head.squeeze[0] = 0.0
            for i in range(20):                          # (and back)
                yield
        for i, x in enumerate((-0.3, 0.25)):
            head.grip[i] = head.aim[i] = vr.Pose((x, -0.3, -0.35), np.eye(3))
        C.v[:] = 0
        load = sum(c.cargo.values())
        work = sc.works[k.key]
        aim = game.stones._aims()[3]                     # (some ore's put where it'll be dug)
        seen["aims"], ahead = round(float(aim @ w.look()), 2), w.F @ aim
        work.lodes[0].at = tuple(map(float, np.asarray(w._from(k)) + ahead * (w.far + 4.0)))
        seen["solid"] = len(work.digs)
        head.trigger[1] = 1.0
        for i in range(260):                             # a tunnel, with the jets on, straight in
            head.stick[0] = (0.0, 0.5 if i > 60 else 0.0)
            yield
            if i == 30:
                yield "rock_cut.png"
        seen["beam"] = game.stones.beam is not None
        head.trigger[1] = 0.0
        head.stick[0] = (0.0, 0.0)
        for _ in range(20):
            yield
        yield "rock_in.png"
        mid = w._from(k)
        seen["digs"], seen["deep"] = len(work.digs), round(-float(work.whole(mid)[0]), 1)
        seen["open"] = round(float(work.at(mid)[0]), 2)
        seen["ore"] = round(sum(c.cargo.values()) - load, 2), {g: round(n, 2) for g, n in sc._cut.items()}
        seen["kept"] = len(sc.rock_kept(k)["digs"])
        head.head = vr.Pose(head.head.p, np.diag([-1.0, 1.0, -1.0]))     # (a look back at the way in)
        for _ in range(4):
            yield
        yield "rock_back.png"

    _pictures(VOYAGE, _by_hand(start, play), "asteroid", 9000, size=(640, 360))
    check("asteroid: you're by it, with the cutter", seen.get("made") and seen["by"][:3] == (True, True, "cutter"),
          seen)
    check("asteroid: it stops you, and can be held and climbed", seen["stopped"] is not None and seen["held"] and
          seen["pulled"][1] > 0.15, seen)
    check("asteroid: the cutter digs a way in", seen["digs"] > 7 and seen["deep"] > 1.0 and seen["open"] > 0, seen)
    check("asteroid: its ore is in your ship, and the hole's kept", seen["ore"][0] > 0.5 and
          seen["kept"] == seen["digs"], seen)


def test_voyage_clans():
    """The pirates: their page in the menu, a big base of theirs from near to, and its clan got rid of."""
    seen = {}

    def play(view, g):
        from procibattle import anchorage, clans, deepspace as ds
        yield from _set_out(g, "pilot")
        yield from _made(g["game"])
        game = g["game"]
        u, sc = game.u, game.sc
        game._leave()
        seen["some"] = len(u.clans), {c["stage"] for c in u.clans.values()}
        game.open("Pirates")
        for _ in range(12):
            yield
        yield "page.png"
        game.shut()
        i, c = next(iter(u.clans.items()))
        while c["stage"] < 5:
            c["ships"], c["hoard"] = clans.FULL[c["stage"]], clans.HOARD[c["stage"] + 1] + 1.0
            u._clans_step(5.0)
        for _ in range(40):
            u._clan_base_step(i, c)
        p = u.clan_base(i)
        u.you.ships[0].hull = 1e6
        seen["parts"] = sorted(r[0] for r in anchorage.rows(p))
        off = ds.mul(ds.unit((0.55, 0.35, 0.9)), 1500.0)
        u.you.system = p.system
        sc.enter(p.system, at=ds.add(p.at, off), ahead=ds.unit(ds.mul(off, -1.0)))
        sc.spared = True
        for _ in range(200):
            sc.ship.at, sc.ship.vel = ds.add(p.at, off), (0.0, 0.0, 0.0)
            yield
            k = sc.rock_of(p)
            if k is not None:
                break
        out = ds.unit(ds.sub(sc.rel(p.at), sc.rel(k.at)))  # (from its docks' side, with the sun on it)
        sun = ds.unit(ds.mul(sc.rel((0.0, 0.0, 0.0)), 1.0))
        off = ds.mul(ds.unit(ds.add(ds.add(out, sun, 0.7), (0.0, 1.0, 0.0), 0.25)), 1250.0)
        for _ in range(120):
            sc.ship.at, sc.ship.vel = ds.add(p.at, off), (0.0, 0.0, 0.0)
            sc.ship.q = ds.facing(ds.unit(ds.mul(off, -1.0)), (0.0, 1.0, 0.0))
            yield
        for m in list(sc.movers.values()):
            m.mode, m.quarry = "loop", -1
        yield from _made(game)
        game.view = "chase"
        yield "base.png"
        seen["rock"] = k is not None and round(k.size), sc.base_on(k) is not None
        u.clan_lost(i, c["ships"], "you")
        for _ in range(8):
            yield
        seen["won"] = u.rewards() == [i], bool(c["gone"])
        game.open("Pirates")
        for _ in range(12):
            yield
        yield "reward.png"
        u.take_reward(i, "base")
        seen["yours"] = p.owner, u.rewards()
        game.shut()
        for _ in range(10):
            yield

    _pictures(VOYAGE, play, "voyage_clans", 9000, size=(960, 540))
    check("pirates: clans begin small", seen["some"][0] >= 1 and seen["some"][1] <= {1}, seen["some"])
    check("pirates: a big clan's base has docks, a factory and a shipyard", {"factory", "yard"} <= set(seen["parts"]),
          seen["parts"])
    check("pirates: it stands on a big rock with rooms in it", seen["rock"][0] and seen["rock"][1], seen["rock"])
    check("pirates: with its last ship gone it's yours to have", seen["won"] == (True, True) and seen["yours"] == ("you", []),
          (seen["won"], seen["yours"]))


def test_voyage_hideout():
    """A base on an asteroid and in it: begun from a spacewalk, its airlock gone through, and a house in a cavern."""
    seen = {}

    def play(view, g):
        from procibattle import deepspace as ds, hideout, housein

        from andopy_gui.homes import shelf
        game = g["game"]
        k = yield from _by_a_rock(g, game)
        sc, w, hide, c = game.sc, game.walk, game.hide, game.u.ship
        c.cargo["construction"] = 8.0
        seen["out"] = game.go_outside()
        way = ds.unit(sc.in_rock(k, (0.0, 0.0, 0.0)))
        sc.ship.at = sc.space.move(k.at, ds.qturn(sc.turned(k), ds.mul(way, sc.work_on(k)._out(way) + 6.0)))
        w.face(sc.rel(k.at))

        def wait(n):
            for _ in range(n):
                yield

        def tap(key):
            game.ctl.tapped.add(key)
            yield from wait(3)

        def put(p, yaw):
            """You, at a place in the building's axes: your feet."""
            sc.ship.at = sc.space.move(k.at, ds.qturn(sc.turned(k), hide.base.out((p[0], p[1] + 1.0, p[2]))))
            w.yaw, w.pitch, w.climber.v = yaw, 0.0, np.zeros(3)
            yield

        for _ in range(4):                               # (you turn over as you look down at it)
            yield from wait(8)
            w.face(sc.rel(k.at))
        yield
        yield from tap("b")
        b = hide.base
        seen["begun"] = hide.building, b is not None and b.name, round(c.cargo["construction"], 1)
        up = ds.qturn(b.q, (0.0, 1.0, 0.0))
        seen["up"] = round(ds.dot(up, way), 2)
        seen["level"] = round(float(w.F[:, 1] @ up), 3)
        yield from wait(20)
        B = hide.builder
        plan = hideout.first()                           # a room, its airlock, a ladder down, and a cavern with a house
        plan.shaft((-1.8, -5.2, 0), (1.4, 5.4, 1.4), "hull", "black")
        plan.chamber((-1.8, -12.0, 5), (18, 7, 18), "hull", "inside")
        seen["fits"] = B._all([*plan.steps])
        yield from wait(3)
        housein.add(B.b, shelf.cottage(), (-3.0, -11.8, 7.0), 0.0, "house")
        seen["house"] = B._all([*B.b.steps])
        yield from wait(60)
        work = sc.works[k.key]
        seen["dug"] = round(float(work.at(np.array([b.out((-1.8, -8.0, 5))]))[0]), 1)
        seen["air"] = len(b.air.rooms), len(set(b.air.together()[0]))
        yield "begun.png"
        yield from tap("escape")
        seen["done"] = not hide.building
        yield from put((7.6, 0.2, 0.0), -math.pi / 2)
        yield from wait(10)
        seen["outside"] = hide.near, hide.weighs, sc.indoors, (hide.before() or ("", ))[0]
        yield "lock.png"
        yield from tap("f")
        yield from wait(60)
        game.ctl.held.add("w")
        for _ in range(150):
            yield
            if hide._own(1.0)[0] < 4.9:
                break
        game.ctl.held.discard("w")
        yield from wait(10)
        seen["vented"] = hide.weighs, sc.indoors, round(b.air.at(hide._own(1.0)), 1)
        w.yaw = math.pi / 2
        yield from wait(2)
        yield from tap("f")
        yield from wait(160)
        seen["filled"] = sc.indoors, round(b.air.at(hide._own(1.0)), 1), w.climber.on
        was = game.u.you.more["air"] = 100.0
        yield from wait(30)
        seen["breathes"] = sc.air > was + 5
        w.yaw = -math.pi / 2
        yield from wait(2)
        yield "inside_lock.png"
        yield from tap("f")
        yield from wait(60)
        game.ctl.held.add("w")
        yield from wait(60)
        game.ctl.held.discard("w")
        yield from wait(20)
        seen["room"] = [round(v, 1) for v in hide._own(0.0)], sc.indoors, b.air.kind(hide._own(1.0))
        w.yaw = math.pi / 3
        yield from wait(2)
        yield "room.png"
        yield from put((-1.8, -2.0, 0.0), 0.0)
        yield from wait(10)
        seen["shaft"] = hide.weighs, b.air.kind(hide._own(1.0))
        yield from put((-1.8, -11.7, -2.5), 0.0)
        yield from wait(60)
        seen["cavern"] = hide.weighs, w.climber.on, round(hide._own(0.0)[1], 2), sc.indoors
        yield "house.png"
        seen["marked"] = [(n, by) for _, n, by in sc.bases()]
        yield from tap("b")                              # (a hangar's door, and glass, in the big cavern)
        B = hide.builder
        B.b.hangar((-1.8, -11.8, 13.9), (9.0, 4.5, 0.5), "hull", "steel")
        B.b.porthole((-10.72, -11.0, 5.0), (5.0, 2.0, 0.3), "hull", "steel", kind="wall", turn=-90)
        B.b.porthole((-1.8, -10.5, -3.92), (1.6, 1.6, 0.3), "hull", "steel", turn=180)
        seen["glass"] = B._all([*B.b.steps]) if B.b.steps else None
        yield from wait(40)
        yield from tap("escape")
        yield from put((1.0, -11.7, 9.0), 0.0)
        yield from wait(30)
        yield "hangar.png"
        d = next(d for d in hide.site.doors.values() if d.high)
        hide.site.touch(d)
        air = b.air.at(hide._own(1.0))
        yield from wait(75)
        seen["hangar"] = round(d.share, 2), round(air, 1), round(b.air.at(hide._own(1.0)), 1)
        yield "hangar_open.png"
        i = d.step                                       # (and one with a field over it)
        b.building.put(i, b.building.steps[i].but(kind="shielded"))
        b.air.full[:] = [1.0] * len(b.air.full)
        yield from wait(5)
        for d in hide.site.doors.values():
            if d.high and d.share < 0.5 and d.want is None:
                hide.site.touch(d)
                break
        yield from wait(75)
        seen["shielded"] = round(b.air.at(hide._own(1.0)), 1)
        yield "hangar_field.png"
        yield from put((-7.6, -11.7, 2.4), -math.pi * 0.42)
        yield from wait(20)
        yield "glass.png"
        yield from put((9.0, 14.0, 20.0), -2.6)          # (from over it)
        w.pitch = -0.5
        yield from wait(40)
        seen["left"] = hide.near
        yield "over.png"

    _pictures(VOYAGE, play, "hideout", 9000, size=(960, 540))
    check("hideout: it's begun on the rock, for a few supplies, and up is away from it", seen["out"] and
          seen["begun"] == (True, "hideout", 3.0) and seen["up"] > 0.7 and seen["level"] > 0.999, seen)
    check("hideout: rooms make their own space, and have air", seen["fits"] and seen["house"] and seen["dug"] > 1 and
          seen["air"][0] == 4 and seen["air"][1] == 2, seen)
    check("hideout: in by the airlock, which loses its air and has it again", seen["done"] and
          seen["outside"] == (True, False, False, "open it") and seen["vented"][:2] == (True, False) and
          seen["filled"][0] and seen["filled"][2] and seen["breathes"], seen)
    check("hideout: you walk about in its rooms", seen["room"][1:] == (True, "chamber") and
          abs(seen["room"][0][1] - 0.2) < 0.15, seen)
    check("hideout: no pull in the shaft, and a house in the cavern", seen["shaft"] == (False, "shaft") and
          seen["cavern"][0] and seen["cavern"][1] and seen["cavern"][3], seen)
    check("hideout: a hangar's door goes up, and the air's gone", seen["hangar"] == (1.0, 1.0, 0.0) and
          seen["shielded"] == 1.0, seen)
    check("hideout: it's there to be found again", seen["marked"] == [("hideout", "")], seen)


def test_voyage_anchorage():
    """An asteroid station: a dock on a base's rock, more parts joined to it, its halls, and the way down again."""
    seen = {}

    def play(view, g):
        from procibattle import anchorage, deepspace as ds, hideout
        from procibattle.hifi import anchors
        game = g["game"]
        k = yield from _by_a_rock(g, game)
        sc, u, w, hide, c = game.sc, game.u, game.walk, game.hide, game.u.ship
        c.cargo = {"construction": 9000.0, "manufacture": 9000.0, "energy": 900.0}
        game.go_outside()
        way = ds.unit(sc.in_rock(k, (0.0, 0.0, 0.0)))
        sc.ship.at = sc.space.move(k.at, ds.qturn(sc.turned(k), ds.mul(way, sc.work_on(k)._out(way) + 6.0)))

        def wait(n):
            for _ in range(n):
                sc.movers = {i: m for i, m in sc.movers.items() if m.craft}
                yield

        for _ in range(4):
            w.face(sc.rel(k.at))
            yield from wait(8)
        game.ctl.tapped.add("b")
        yield from wait(3)
        hide.builder._all([*hideout.first().steps])
        yield from wait(20)
        seen["nowhere"] = hide.anchor("dock") is None, game.msg     # (that's among the rooms)
        work = sc.works[k.key]
        some = np.random.default_rng(3).normal(size=(80, 3))
        foot = next(q for v in some if (q := ds.mul(ds.unit(tuple(map(float, v))), work._out(ds.unit(tuple(v))))) and
                    not sc.may_anchor(k, "dock", q))
        hide._ground = lambda k, most=0: (foot, None)
        p = hide.anchor("dock")
        del hide._ground
        seen["begun"] = p is not None and (p.kind, p.was, p.name), sc.station_on(k) is p
        yield from wait(4)
        hide.done()

        def look(at, to, name):
            """From a place of the station's own axes, with the rest of the world's things out of the way."""
            E, q = sc.spot(p, at), sc.turned(p)
            for _ in range(3):
                sc.ship.at, sc.ship.vel = E, (0.0, 0.0, 0.0)
                w.face(ds.qturn(q, ds.sub(to, at)))
                yield from wait(5)
            yield from _made(game)
            sc.ship.at, sc.ship.vel = E, (0.0, 0.0, 0.0)
            yield from wait(2)
            yield name

        u.raise_part(p, [c.cargo], 75.0)
        yield from look((170.0, 90.0, 210.0), (0.0, -20.0, 0.0), "site.png")
        for _ in range(40):
            u.raise_part(p, [c.cargo], 5.0)
        seen["open"] = p.kind, p.dock
        for kind, slot in (("factory", (0, "fore")), ("yard", (0, "aft")), ("quarters", (0, "top")),
                           ("turret", (1, "roof")), ("stores", (1, "end"))):
            seen[kind] = game.join_part(p, kind, slot) or u.may_join(p, kind, slot)
            for _ in range(120 if kind != "stores" else 0):
                u.raise_part(p, [c.cargo], 5.0)
        hold, c.cargo, p.stock = c.cargo, {}, dict.fromkeys(p.stock, 0.0)  # (and that's all there is, for now)
        seen["parts"] = [(q.kind, q.done) for q in anchorage.parts_of(p)]
        yield from look((420.0, 190.0, 380.0), (0.0, 0.0, -40.0), "whole.png")
        yield from look((70.0, 130.0, -420.0), (0.0, 60.0, -150.0), "yard.png")
        m = sc.walked                                    # your ship's by her arm, and you by its end
        m.ship.at = sc.spot(p, (300.0, 30.0, 0.0))
        yield from look((94.0, 9.0, 12.0), (0.0, 0.0, 0.0), "arm.png")
        seen["hull"] = w.on is p, w.mesh is not None, round(w.far, 1)
        # back aboard her, and in
        sc.ship.at = sc.space.move(m.ship.at, (0.0, m.long * 0.4, 0.0))
        yield from wait(4)
        game._ask()
        yield from wait(6)
        seen["aboard"] = sc.suited, u.ship is c
        sc.ship.at = sc.spot(p, (900.0, 200.0, 100.0))
        sc.ship.vel = (0.0, 0.0, 0.0)
        game._ask()
        yield from wait(3)
        game.view = "chase"
        game._ask()
        for i in range(2400):
            if sc.docked:
                break
            yield from wait(1)
            for _ in range(4):
                if not sc.docked:
                    sc.step(1 / 60)
            if sc.tow is not None and sc.tow.stage == "down" and "towed" not in seen:
                seen["towed"] = True
                yield "alongside.png"
        yield from wait(10)
        seen["docked"] = sc.docked == p.id, game.parked, [round(v) for v in sc.inside(p)]
        yield "docked.png"
        for _ in range(900):
            if game.mode == "deck":
                break
            if game.then is None:
                game._dim(game._out)
            yield from wait(1)
        yield from _made(game)
        rooms = {"yard", "factory", "quarters", "stores"}
        seen["deck"] = game.mode, sorted({r.name for r in game.deck.inn.rooms} & rooms), \
            game._to_use_inside(), len(game.deck.folk) > 0
        yield "lock.png"
        d = game.deck
        d.at, d.yaw = (0.0, -20.0), 0.0
        yield from wait(20)
        yield "hall.png"
        r = next(r for r in d.inn.rooms if r.name == "yard")
        d.at = next((x, z) for x in np.linspace(r.x0 + 1, r.x1 - 1, 9) for z in np.linspace(r.z0 + 1, r.z1 - 1, 9)
                    if d.inn.floor(x, z, 0.4) is not None)
        d.yaw = math.atan2(r.middle[0] - d.at[0], r.middle[1] - d.at[1])
        yield from wait(20)
        yield "yard_room.png"
        for _ in range(120):                             # (the stores are finished while you're there)
            u.raise_part(p, [hold], 5.0)
        yield from wait(10)
        yield from _made(game)
        yield from wait(5)
        seen["more"] = any(r.name == "stores" for r in game.deck.inn.rooms), game.mode
        game.open("Asteroid station")
        game._anchor_state()["kind"] = "refinery"
        yield from wait(5)
        yield "page.png"
        game.shut()
        game.deck.at = anchors.GATES[1]
        yield from wait(3)
        seen["down"] = game._to_use_inside()
        game._use_inside("rock")
        yield from wait(60)
        seen["rock"] = sc.suited, sc.docked, game.mode, game.view, hide.near, round(hide.base.far(
            sc.in_rock(k, (0.0, 0.0, 0.0))), 1)
        yield "rock.png"
        game._ask()                                      # and up again
        yield from wait(20)
        seen["up"] = sc.docked == p.id, u.ship is c, game.parked

    _pictures(VOYAGE, play, "anchorage", 12000, size=(960, 540))
    check("asteroid station: begun on the rock, clear of the rooms", seen["nowhere"][0] and seen["begun"] ==
          (("site", "anchorage", "Hideout Station"), True) and seen["open"] == ("anchorage", True), seen)
    kinds = ("factory", "yard", "quarters", "turret", "stores")
    check("asteroid station: parts join on to it", all(seen[q] is True for q in kinds) and
          [d for _, d in seen["parts"]] == [True] * 5 + [False], seen)
    check("asteroid station: you can hold on to it", seen["hull"][:2] == (True, True), seen)
    check("asteroid station: the dock brings her alongside", seen["aboard"] == (False, True) and seen["towed"] and
          seen["docked"][:2] == (True, True) and abs(seen["docked"][2][0]) > 92, seen)
    check("asteroid station: its halls, and a room for each part", seen["deck"] ==
          ("deck", ["factory", "quarters", "yard"], "ship", True) and seen["more"] == (True, "deck"), seen)
    check("asteroid station: down to the rock, and back up", seen["down"] == "rock" and
          seen["rock"][:5] == (True, "", "fly", "eyes", True) and seen["up"] == (True, True, True), seen)


def test_voyage_dock_shield():
    """The field over a station's dock: from outside, on the way in, and from the deck behind it."""
    seen = {}

    def play(view, g):
        from procibattle import deepspace as ds, skirmish
        game = g["game"]
        yield from _set_out(g, "pilot")
        yield from _made(game)
        sc, u = game.sc, game.u
        p = u.places[u.you.place]
        mouth, (w, h) = skirmish.SHAPES[p.kind]["mouth"], skirmish.SHAPES[p.kind]["bay"][:2]
        pic, long, field = game.pic, sc.ship.spec["long"], mouth - 1.2

        def rings():
            """(the rings in the field over this dock, the shields that show), as they're drawn next."""
            kept, some = [], pic.veil
            add, some.add = some.add, lambda *a, **more: kept.append((a[1:3], more["rings"])) or add(*a, **more)
            skins = pic.skins.add
            pic.skins.add = lambda *a: kept.append(a) or skins(*a)
            yield
            del some.add, pic.skins.add
            seen["now"] = [r for a, r in (k for k in kept if len(k) == 2) if a == (w, h)], sum(len(k) > 2 for k in kept)

        game._leave()                                    # the dock lifts her, and sends her out through the field
        at, stages, most, i = [], [], 0, 0
        while sc.tow is not None and i < 300:
            yield from rings()
            for _ in range(0 if abs(sc.inside(p)[2] - field) < 3.0 else 4):      # (faster than it's drawn)
                if sc.tow is not None:
                    sc.step(1 / 60)
            at.append(sc.inside(p))
            stages.append(sc.tow.stage if sc.tow else "")
            most = max(most, len(seen["now"][0][0]) if seen["now"][0] else 0)
            i += 1
            if abs(at[-1][2] - field) < 3.0 and "out" not in seen:
                seen["out"] = True
                yield "leaving.png"
        seen["leaves"] = round(at[0][2] + long / 2 - field, 1), round(at[-1][2] - long / 2 - field, 1), most, \
            list(dict.fromkeys(stages)), round(ds.size(sc.ship.vel), 1), game.parked
        for m in list(sc.movers.values()):
            m.mode, m.quarry = "loop", -1
        q = sc.turned(p)

        def put(at, ahead):
            sc.movers.clear()                            # (nobody else goes through)
            sc.ship.at, sc.ship.vel, sc.ship.spin = sc.spot(p, at), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
            sc.ship.q = ds.facing(ds.qturn(q, ds.unit(ahead)), ds.qturn(q, (0.0, 1.0, 0.0)))

        for name, at in (("far", (w * 0.9, h * 0.8, mouth + w * 1.9)), ("nose", (4.0, 2.0, field + long * 0.36)),
                         ("middle", (4.0, 2.0, field)), ("tail", (4.0, 2.0, field - long * 0.36))):
            for _ in range(30):
                put(at, (-at[0], -at[1], mouth - 40.0 - at[2]) if name == "far" else (0.0, 0.0, -1.0))
                yield
            yield from rings()
            (some, ), skins = seen["now"][0], seen["now"][1]
            seen[name] = len(some), skins, [round(v, 2) for r in some for v in r[1]]
            yield f"{name}.png"
        for _ in range(40):                              # (across it: a side of her, from beside)
            put((0.0, 0.0, field), (1.0, 0.0, 0.0))
            yield
        yield "across.png"
        sc.ship.shield, sc.shield = 0.0, 0.0             # with none left, there's nothing to show
        for _ in range(4):
            sc.shield = 0.0
            put((4.0, 2.0, field), (0.0, 0.0, -1.0))
            yield
        pic.passing.clear()
        sc.shield = 0.0
        yield from rings()
        seen["bare"] = len(seen["now"][0][0]), seen.pop("now")[1]
        # in again: the dock takes her, stops her, turns her round and lowers her, with no darkness in between
        sc.shield, sc.asked, sc.auto, stages, dark, jump = 1.0, p.id, ("dock", p.id), [], 0.0, 0.0
        sc.ship.at, sc.ship.vel = sc.spot(p, (4.0, 2.0, field + long)), ds.qturn(q, (0.0, 0.0, -26.0))
        was = sc.inside(p)
        for i in range(260):
            if sc.docked:
                break
            yield
            for _ in range(4):
                if not sc.docked:
                    sc.step(1 / 60)
            now, was = was, sc.inside(p)
            jump, dark = max(jump, math.dist(now, was)), max(dark, game.black, game.fade)
            stage = sc.tow.stage if sc.tow else ""
            if stage and stage not in stages and sc.tow.t > sum(sc.tow.times[:len(stages)]) + \
                    sc.tow.times[len(stages)] * 0.45:
                stages.append(stage)
                yield f"tow_{stage}.png"
        yield
        x, y, z, _ = skirmish.SHAPES[p.kind]["pads"][0]
        seen["in"] = stages, round(jump, 2), round(dark, 2), sc.docked == p.id and game.parked, \
            round(math.dist(sc.inside(p), (x, y + game._tall(), z)), 2), \
            round(ds.dot(ds.qturn(sc.ship.q, (0.0, 0.0, 1.0)), ds.qturn(q, (0.0, 0.0, 1.0))), 3)
        for _ in range(20):
            yield
        yield "landed.png"

    _pictures(VOYAGE, play, "dock", 6000, size=(960, 540))
    check("dock shield: the dock lifts you, and sends you out through it", seen["leaves"][0] < 0 < seen["leaves"][1] and
          seen["leaves"][2] >= 1 and seen["leaves"][3][:2] == ["up", "out"] and seen["leaves"][4] > 15 and
          not seen["leaves"][5], seen)
    check("dock shield: it takes you in, turns you round and lands you, and nothing goes dark",
          seen["in"][0] == ["in", "turn", "down"] and seen["in"][1] < 4.0 and seen["in"][2] == 0.0 and
          seen["in"][3] and seen["in"][4] < 0.1 and seen["in"][5] > 0.999, seen)
    check("dock shield: your shield shows where you go through, and it's open there",
          seen["far"][1] == 0 and not any(seen["far"][2][3:4]) and
          all(seen[k][:2] == (1, 1) and seen[k][2][3] == 1.0 for k in ("nose", "middle", "tail")), seen)
    check("dock shield: not without a shield", seen["bare"] == (0, 0), seen)


def test_voyage_spacewalk():
    """Outside in a suit: your own eyes, hands on the real hull, and back aboard; she waits, and is still yours."""
    from andopy_gui import physics, vr
    seen = {}

    def start(g, game):
        yield from _set_out(g, "pilot")
        yield from _made(game)
        game._leave()
        for _ in range(5):
            yield
        game.sc.ship.vel = (0.0, 0.0, 0.0)
        for m in list(game.sc.movers.values()):
            m.mode, m.quarry = "loop", -1
        c = game.u.ship
        while game.pic.store.ship(c.kind, c.style, c.paint, 1.0) is None:
            yield
        for _ in range(400):
            why = game.sc.may_walk()
            if not why:
                break
            up = game.sc.ship.n if game.sc.ship.body is not None else (0.0, 1.0, 0.0)
            game.sc.ship.at = game.sc.space.move(game.sc.ship.at, tuple(v * 3.0e4 for v in up))
            game.sc.ship.vel = (0.0, 0.0, 0.0)
            yield
        seen["why"], seen["ship"] = why, c
        game.get_out()
        yield

    def play(game, head, s):
        sc, w, u, c = game.sc, game.walk, game.u, seen.pop("ship")
        for i, x in enumerate((-0.3, 0.3)):
            head.grip[i] = head.aim[i] = vr.Pose((x, -0.6, -0.2), np.eye(3))
        for _ in range(12):
            yield
        m = sc.walked
        seen["out"] = sc.suited, game.view, s.world.kind, c in u.you.ships, w.on is m, w.mesh is not None
        seen["far"] = round(w.far, 1)
        yield "walk_out"
        where = lambda: np.asarray(w._from(m)) if w.on is m else np.zeros(3)  # noqa: E731
        a = where()
        head.stick[0] = (0.0, 1.0)                       # the jets, till there's a hull before you
        for _ in range(150):
            yield
        head.stick[0] = (0.0, 0.0)
        for _ in range(40):
            yield
        b, C = where(), w.climber
        near = w.world.near(C.p + (0, 1.0, 0), 3.0, physics.THINGS)
        seen["jets"] = round(float(np.linalg.norm(b - a)), 1), round(near[0][1], 2) if near else None
        yield "walk_hull"
        if near:                                         # a hand on it, wherever it's nearest
            eye = C.p + (0, 1.66, 0)
            near = w.world.near(eye, 3.0, physics.THINGS)[0]
            q = near[2] + (eye - near[2]) / np.linalg.norm(eye - near[2]) * 0.05

            def to(q, side):
                T = s.world.ground.T @ s.world.origin[:3, :3]
                head.grip[side] = head.aim[side] = vr.Pose(T.T @ (q - C.p - (0, 1.66, 0)), np.eye(3))
            for _ in range(3):
                to(q, 1)
                yield
            head.squeeze[1] = 1.0
            yield
            yield
            seen["held"], was = C.held, C.p.copy()
            h = head.grip[1].p.copy()
            for k in range(30):
                head.grip[1] = head.aim[1] = vr.Pose(h - (0, 0.4 * (k + 1) / 30, 0), np.eye(3))
                yield
            seen["pulled"] = np.round(C.p - was, 2).tolist(), s.hands[1].shape
            yield "walk_pull"
            head.squeeze[1] = 0.0
            for _ in range(30):
                yield
        seen["still"] = round(float(np.linalg.norm(m.ship.vel)), 3), sc.air < 600
        game._ask()
        for _ in range(4):
            yield
        seen["back"] = u.ship is c, sc.suited, game.view, w.climber is None
        at = sc.space.move(sc.ship.at, tuple(v * 900.0 for v in sc.ship.ahead))
        e = sc._mover("fighter", "reavers", at, (1.0, 0.0, 0.0), "Rask")
        e.mode, e.quarry, e.think, sc.hull = "fight", 0, 99.0, 0.4
        sc.demand = e, 20.0                              # your ship or your life
        for _ in range(4):
            yield
        yield "demand"
        game._ask()
        yield
        seen["once"] = u.ship is c
        game._ask()
        for _ in range(4):
            yield
        seen["given"] = c in u.you.ships, sc.suited, game.view, sc._foe(e)

    _pictures(VOYAGE, _by_hand(start, play), "voyage", 9000, size=(640, 360))
    check("spacewalk: out in a suit, by her real hull", seen.get("out") == (True, "eyes", "inside", True, True, True),
          seen)
    check("spacewalk: jets take you to it, and it stops you", seen.get("jets", (0, None))[0] > 1.0 and
          seen["jets"][1] is not None and 0.1 < seen["jets"][1] < 1.5, seen)
    check("spacewalk: a hand on the hull pulls you along", seen.get("held") and seen["pulled"][1] == "hold" and
          0.2 < np.linalg.norm(seen["pulled"][0]) < 0.6, seen)
    check("spacewalk: she waits", seen.get("still") == (0.0, True), seen)
    check("spacewalk: your ship or your life, asked for twice", seen.get("once") is True and
          seen.get("given") == (False, True, "eyes", False), seen)
    check("spacewalk: and back at her wheel", seen.get("back") == (True, False, "cockpit", True), seen)


def test_voyage_blinking():
    """To where the left hand points, aboard your own ship and on a planet, where the world's drawn round your eyes."""
    from andopy_gui import vr
    seen = {}

    def aboard(g, game):
        yield from _set_out(g, "pilot")
        yield from _made(game)
        game._leave()
        yield
        for _ in range(600):
            if game.mode == "aboard":
                break
            game._aboard()
            yield
        yield from _made(game)

    def ground(g, game):
        yield from _set_out(g, "settler")
        yield from _made(game)

    def goes(head, s, where, name):
        b = s.blink
        vr.settings()["blink"] = True
        head.grip[1] = head.aim[1] = vr.Pose((0.3, -0.6, -0.2), np.eye(3))
        head.grip[0] = head.aim[0] = vr.Pose((-0.2, -0.3, -0.3), vr.turned(0, -55))
        for yaw in range(0, 360, 45):                    # (whichever way there's nothing in it)
            head.head = vr.Pose((0.0, 0.0, 0.0), vr.turned(yaw))
            head.grip[0] = head.aim[0] = vr.Pose(vr.turned(yaw) @ np.array([-0.2, -0.3, -0.3]), vr.turned(yaw, -55))
            head.stick[0] = (0.0, 1.0)
            for _ in range(4):
                yield
            was, far, spot = where(), math.hypot(b.spot[0], b.spot[2]) if b.spot is not None else 0.0, b.spot
            want = s.world.at + s.world.axes.T @ s.world.origin[:3, :3] @ (np.asarray(spot) * (1, 0, 1))
            yield name
            head.stick[0] = (0.0, 0.0)
            for _ in range(160):
                yield
                if b.goal is None and not b.aims:
                    break
            yield
            off = s.world.at - want
            seen[name] = b.on, round(far, 2), round(math.dist(where(), was), 2), round(float(np.linalg.norm(off)), 2)
            if seen[name][3] < 0.4:
                break
        vr.settings()["blink"] = False

    def ship(game, head, s):
        yield from goes(head, s, lambda: (*game.deck.at, game.deck.y), "blink_ship")

    def planet(game, head, s):
        yield from goes(head, s, lambda: tuple(game.land.p), "blink_planet")
        # and by the stick, long after it began: the legs go at once, and evenly, as one gets up speed
        helm, was, feet = game.helm, game.helm.body, []

        def body(pic, *how):
            out = was(pic, *how)
            if out:
                you = game.looks()
                who = pic.store.person(you["people"], you["role"], you.get("seed", 1), 1.0).made
                feet.append(float(who.joint(out[-1][2], "foot.l")[2]))
            return out
        helm.body = body
        game.pic.time += 3600.0
        for _ in range(20):
            yield
        n, head.stick[0] = len(feet), (0.0, 1.0)
        for _ in range(16):
            yield
        head.stick[0] = (0.0, 0.0)
        seen["feet"] = [round(q, 2) for q in feet[n - 1:]]
        for _ in range(12):
            yield
        # and by their own steps, about their room: m a frame, and how many
        for name, by, frames in (("lean", (0.0, -0.005), 20), ("on", (0.0, -0.035), 24), ("back", (0.0, 0.035), 24),
                                 ("aside", (0.035, 0.0), 24)):
            n = len(feet)
            for _ in range(frames):
                p = head.head.p + np.array([by[0], 0.0, by[1]])
                head.head = vr.Pose(p, np.eye(3))
                yield
            seen["steps " + name] = [round(q, 2) for q in feet[n:]], round(helm.steps.aside, 2), helm.steps.back
            for _ in range(20):
                yield
            seen["then " + name] = round(helm.steps.pace, 2), float(np.ptp(feet[-5:]))

    _pictures(VOYAGE, _by_hand(aboard, ship), "voyage", 9000, size=(640, 360))
    _pictures(VOYAGE, _by_hand(ground, planet), "voyage", 9000, size=(640, 360))
    for name in ("blink_ship", "blink_planet"):
        got = seen.get(name, (False, 0, 0, 9))
        check(name + ": there", got[0] and got[1] > 0.4 and got[2] > 0.3 and got[3] < 0.4, seen)
    feet = np.diff(seen.get("feet", (0, 9)))
    legs = {k: seen.get("steps " + k, ([0], 0, None)) for k in ("lean", "on", "back", "aside")}
    check("their own steps: a lean's none", np.ptp(legs["lean"][0]) < 0.03, seen)
    check("their own steps: the legs walk", all(np.ptp(legs[k][0]) > 0.25 for k in ("on", "back")) and
          np.ptp(legs["on"][0][:9]) > 0.05, seen)
    check("their own steps: on, back and aside", not legs["on"][2] and legs["back"][2] and legs["aside"][1] < -0.6 and
          abs(legs["on"][1]) < 0.2, seen)
    check("their own steps: they stop, too", all(seen.get("then " + k, (1, 1))[0] < 0.2 for k in legs), seen)
    check("the legs go at once, and never jump", np.abs(feet[:4]).max() > 0.05 and np.abs(feet).max() < 0.3, seen)


def test_voyage_big_asteroid():
    """Landing on a big asteroid by asking, a walk in its faint pull with long slow jumps, and off again."""
    seen = {}

    def play(view, g):
        from procibattle import deepspace as ds, perching
        game = g["game"]
        k = yield from _by_a_rock(g, game, perching.BIG, 1e9)
        sc, w, c = game.sc, game.walk, game.u.ship

        def wait(n, until=lambda: False):
            for _ in range(n):
                sc.movers = {i: m for i, m in sc.movers.items() if m.craft}
                if until():
                    return
                yield
        seen["asks"] = game._rock_below() is k
        yield from wait(4)
        yield "big_rock_over.png"
        game.ctl.tapped.add("f")
        yield from wait(3)
        seen["setting"] = sc.setting is not None
        low = []
        yield from wait(5000, lambda: low.append(sc.off_face(k)[0]) or sc.perched is not None)
        seen["down"] = sc.perched is k, min(low) > 0.3, sc.hull
        game.view = "chase"
        game.free = [0.6, -0.15]
        yield from wait(40)
        yield from _made(game)
        yield "big_rock_down.png"
        at = sc.ship.at
        up = ds.qturn(sc.rock_turned(k), perching.up_at(k, sc.work_on(k), sc.off_face(k)[1]))
        game.go_outside()
        yield from wait(3)
        seen["out"] = sc.suited, w.out
        yield from wait(600, lambda: w.light > 0 and w.climber.on)
        yield from wait(60)
        seen["stands"] = w.on is k, w.climber.on, len(w.also), round(sc.off_face(k)[0], 1)
        seen["upright"] = round(ds.dot(tuple(map(float, w.axes @ (0.0, 1.0, 0.0))), up), 2)
        w.face(sc.rel(at))
        yield from wait(5)
        seen["ship_stays"] = ds.size(sc.space.look(at, sc.walked.ship.at)) < 0.1
        w.face(ds.mul(sc.rel(at), -1.0))                 # (away from her, on foot)
        was = np.array(sc.ship.at)
        for _ in range(240):
            game.ctl.held.add("w")
            yield from wait(1)
        game.ctl.held.discard("w")
        far = sc.space.look(tuple(was), sc.ship.at)
        seen["walked"] = round(ds.size(far), 1), round(sc.off_face(k)[0], 1)
        yield from wait(30)
        w.face(sc.rel(at))
        yield from wait(10)
        yield "big_rock_walk.png"
        high, t = [w.climber.p[1]], 0
        game.ctl.tapped.add("space")
        yield from wait(2)
        while not w.climber.on and t < 900:
            high.append(sc.off_face(k)[0])
            t += 1
            yield from wait(1)
        seen["jump"] = round(max(high[1:]) - 1.0, 1), t
        for _ in range(150):
            game.ctl.held.add("r")
            yield from wait(1)
        game.ctl.held.discard("r")
        seen["jets"] = round(sc.off_face(k)[0], 1)
        sc.walk_in(True)
        yield from wait(10)
        seen["back"] = sc.perched is k, game.u.ship is c
        for _ in range(90):
            game.ctl.held.add("r")
            yield from wait(1)
        game.ctl.held.discard("r")
        seen["away"] = sc.perched is None, sc.off_face(k)[0] > 6.0, sc.hull
        yield "big_rock_away.png"
    _pictures(VOYAGE, play, "voyage", 9000, size=(960, 540))
    print(seen)
    assert seen["asks"] and seen["setting"] and seen["down"] == (True, True, 1.0)
    assert seen["out"] == (True, True) and seen["stands"][:2] == (True, True) and seen["upright"] > 0.85
    assert seen["ship_stays"] and seen["walked"][0] > 4.0 and seen["walked"][1] < 4.0
    assert 1.5 < seen["jump"][0] < 5.0 and seen["jets"] > 5.0
    assert seen["back"] == (True, True) and seen["away"] == (True, True, 1.0)


def _with_a_hangar(g, game, kind="fighter", door=(18.0, 8.0, 0.6), hall=(24.0, 11.0, 34.0), least=200.0, most=1e9):
    """You in a ship before an asteroid with a base and its hangar: yields, and gives (the rock, its Base)."""
    from procibattle import deepspace as ds, hangaring
    k = yield from _by_a_rock(g, game, least, most)
    sc, u = game.sc, game.u
    if u.ship.kind != kind:
        u.you.ship = u._craft(kind, "league", "Trial").id
        sc.new_ship()
    w, t = sc.work_on(k), sc.rock_turned(k)
    way = ds.unit(ds.qback(t, sc.space.look(k.at, sc.ship.at)))
    b = sc.found_base(k, ds.mul(way, w._out(way)), ds.facing(ds.unit(ds.cross(way, (0.3, 0.2, 1.0))), way), "den",
                      free=True)
    b.building.chamber((0, 0, 0), hall, "hull", "inside")
    b.building.hangar((0, 0.2, hall[2] / 2 - 0.1), door, "hull", "steel", kind="shielded")
    sc.base_done(k)
    gate, = hangaring.gates(b)
    t = sc.rock_turned(k)
    sc.ship.at = sc.space.move(k.at, ds.qturn(t, gate.out((25.0, 45.0, 110.0))))
    sc.ship.q, sc.ship.vel = ds.qunit(ds.qmul(t, ds.qmul(gate.q, hangaring.IN))), (0.0, 0.0, 0.0)
    for _ in range(400):
        sc.movers = {i: m for i, m in sc.movers.items() if m.craft}
        yield
        if game.hide.site is not None and game.hide.site.painted and hasattr(sc.ship, "girth") and \
                game.stones.shape(k) is not None and not game.stones.shape(k).work.stale:
            break
    return k, b, gate


def test_voyage_hangar():
    """Into the hangar of a base of your own by asking, out of the ship and aboard again, and off."""
    seen = {}

    def play(view, g):
        from procibattle import deepspace as ds
        game = g["game"]
        k, b, gate = yield from _with_a_hangar(g, game)
        sc, w, hide = game.sc, game.walk, game.hide
        by = lambda: [round(v, 1) for v in sc._seen_from(k, gate)[0]]           # noqa: E731
        door = lambda: round(hide.share(k.key, gate.step), 2)                   # noqa: E731

        def wait(n, until=lambda: False):
            for i in range(n):
                sc.movers = {i: m for i, m in sc.movers.items() if m.craft}
                if until():
                    return
                if i % 12 == 11 or n < 30:
                    yield
                else:
                    game.frame_begin(1 / 30)             # (most of it isn't drawn)

        game.view = "chase"
        yield from wait(20)
        seen["girth"] = [round(v, 1) for v in sc.ship.girth]
        seen["asks"] = game._hangar_here()[1] is not None, door()
        yield "hangar_before.png"
        game.ctl.tapped.add("f")
        yield from wait(3)
        stage = lambda: sc.setting.stage if sc.setting is not None else ""      # noqa: E731
        seen["over"] = stage()
        yield from wait(3000, lambda: stage() == "in")
        seen["opened"] = door()
        yield from wait(900, lambda: by()[2] < 4.0)
        seen["rings"] = len(game.pic.passing) > 0
        yield "hangar_in.png"
        yield from wait(900, lambda: stage() == "turn")
        yield from wait(75)
        yield "hangar_turn.png"
        yield from wait(3000, lambda: sc.perched is not None)
        seen["housed"] = sc.housed is not None, by(), sc.hull
        yield from wait(160)
        seen["shut"] = door()
        game.view = "chase"
        game.free = [0.7, -0.1]
        yield from wait(20)
        yield "hangar_down.png"
        game.view, game.free = "cockpit", [0.0, 0.0]
        yield from wait(20)
        yield "hangar_seat.png"
        ship, at = game.u.ship, sc.ship.at
        game.ctl.tapped.add("f")
        yield from wait(90, lambda: sc.suited)
        yield from wait(60)
        seen["out"] = sc.suited, w.out, hide.near, hide.weighs, w.climber.on, sc.indoors, by()[1]
        seen["solid"] = len(w.also)
        w.face(sc.rel(at))
        yield from wait(5)
        game.ctl.held.add("w")                           # (into her side: she's as solid as she looks)
        yield from wait(90)
        game.ctl.held.discard("w")
        seen["stays"] = ds.size(sc.space.look(at, sc.walked.ship.at)) < 0.1, by()
        seen["words"] = (hide.before() or ("", ))[0]
        w.yaw += math.pi
        game.ctl.held.add("w")
        yield from wait(50)
        game.ctl.held.discard("w")
        w.face(sc.rel(at))
        yield from wait(10)
        yield "hangar_foot.png"
        game.ctl.held.add("w")
        yield from wait(80, lambda: (hide.before() or ("", ))[0].startswith("go aboard"))
        game.ctl.held.discard("w")
        game.ctl.tapped.add("f")
        yield from wait(20)
        seen["aboard"] = game.u.ship is ship, sc.housed is not None
        game.view = "chase"
        game.ctl.held.add("r")
        yield from wait(3)
        game.ctl.held.discard("r")
        seen["leaving"] = stage()
        yield from wait(900, lambda: stage() == "out" and by()[2] > -4.0)
        yield "hangar_out.png"
        yield from wait(1500, lambda: sc.setting is None)
        seen["away"] = by()[2] > 15, sc.hull, sc.perched is None, round(ds.dot(sc.ship.vel, sc.ship.ahead), 1)
        yield from wait(200)
        seen["behind"] = door(), sc.hull

    _pictures(VOYAGE, play, "hangar", 12000, size=(640, 360))
    check("hangar: it's offered, and the door opens for her", seen["asks"] == (True, 0.0) and seen["over"] == "over" and
          seen["opened"] > 0.97 and seen["rings"], seen)
    check("hangar: she stands in it, and it's shut behind her", seen["housed"][0] and seen["housed"][1][2] < -9 and
          seen["housed"][2] == 1.0 and seen["shut"] == 0.0, seen)
    check("hangar: out of her onto its floor, in air, and she's solid", seen["out"][:6] == (True, ) * 6 and
          seen["solid"] == 1 and seen["stays"][0], seen)
    check("hangar: aboard again, and off through the door", seen["aboard"] == (True, True) and
          seen["leaving"] == "wait" and seen["away"][:3] == (True, 1.0, True) and seen["away"][3] > 5 and
          seen["behind"] == (0.0, 1.0), seen)


def test_voyage_hangar_by_hand():
    """A headset's wearer gets out in a hangar on a small asteroid: upright, on its floor, by the ship."""
    seen = {}

    def start(g, game):
        k, b, gate = seen["of"] = yield from _with_a_hangar(g, game, "interceptor", least=70.0, most=200.0)
        sc = game.sc
        assert sc.house(sc.may_house()[1]), sc.may_house()
        for _ in range(3000):
            sc.movers = {i: m for i, m in sc.movers.items() if m.craft}
            if sc.perched is not None:
                break
            game.frame_begin(1 / 30)
        yield
        game.go_outside()
        yield

    def play(game, head, s):
        sc, w, (k, b, gate) = game.sc, game.walk, seen.pop("of")
        for _ in range(60):
            yield
        top = w.axes @ s.world.ground.T @ s.world.origin[:3, :3] @ (0.0, 1.0, 0.0)
        from procibattle import deepspace as ds
        up = ds.qturn(sc.rock_turned(k), ds.qturn(gate.q, (0.0, 1.0, 0.0)))
        seen["stands"] = game.hide.near, w.climber.on, round(float(top @ up), 2), len(w.also)
        seen["at"] = [round(v, 1) for v in sc._seen_from(k, gate)[0]]
        w.face(sc.rel(sc.walked.ship.at))
        for _ in range(10):
            yield
        yield "hangar_vr.png"

    _pictures(VOYAGE, _by_hand(start, play), "voyage", 9000, size=(640, 360))
    check("hangar by hand: on your feet on its floor beside her", seen["stands"] == (True, True, 1.0, 1) and
          0.5 < seen["at"][1] < 1.6, seen)


def _over_the_sea(g, game, kind="fighter", deep=-120.0, up=40.0):
    """You in a ship over a sea that's so deep, by day, with supplies: yields, and gives which way (the planet's)."""
    from procibattle import deepspace as ds, outland
    yield from _set_out(g, "pilot")
    u = game.u
    if game.parked:
        game._leave()
    c = u._craft(kind, "league", "Trial")
    u.you.ship = c.id
    c.cargo["construction"] = 20.0
    game.sc.new_ship()
    sc, s = game.sc, game.sc.ship
    sc.near, sc.trouble, u.system.danger = [], 1e9, 0
    i, land = next((i, k) for i, k in ((i, outland.make_ground(u, u.you.system, i)) for i, p in
                                       sorted(game.pic.planets.items()) if not p.gas) if k.sea and k.liquid != "lava")
    b = sc.space.bodies[i + 1]
    d = np.random.default_rng(1).normal(size=(6000, 3))
    d /= np.linalg.norm(d, axis=1)[:, None]
    high, sun = land.height(d), ds.unit(ds.sub(sc.space.bodies[0].at, b.at))
    day = [k for k in range(len(d)) if 0.3 < ds.dot(b.outside(tuple(d[k])), sun) < 0.85]
    for k in sorted(day, key=lambda k: abs(high[k] - deep))[:40]:
        way = tuple(map(float, d[k]))
        s.at, s.landed, s.stride, s.vel = b.above(b.outside(way), up), False, 0.0, (0.0, 0.0, 0.0)
        s.sense()
        s.q = ds.facing(ds.unit(ds.cross(s.n, (0.3, 1.0, 0.2))), s.n)
        game.view = "chase"
        for _ in range(3):
            game.frame_begin(1 / 30)
            yield
        game._tall()
        if all(sc.may_moor(n) == "" for n in ("floating", "deep", "floor")):
            break
    for _ in range(300):
        if game.pic.pv is not None and game.pic.pv.ready > 0.98:
            break
        time.sleep(0.02)
        yield
    return way


def _sea_wait(game, n, until=lambda: False):
    """Time goes by, most of it not drawn, till something's so."""
    for i in range(n):
        game.sc.movers = {i: m for i, m in game.sc.movers.items() if m.craft}
        if until():
            return
        if i % 12 == 11 or n < 30:
            yield
        else:
            game.frame_begin(1 / 30)


def test_voyage_raft():
    """A floating base: begun from the page, landed on by asking, walked about on, off it into the sea and up again."""
    from procibattle import seaholds
    seen = {}

    def play(view, g):
        from procibattle import deepspace as ds
        game = g["game"]
        yield from _over_the_sea(g, game)
        sc, u, w, hide = game.sc, game.u, game.walk, game.hide
        wait = lambda *a: _sea_wait(game, *a)            # noqa: E731
        game.open("Bases")
        yield
        yield "page.png"
        game.shut()
        k = game.moor("floating")
        seen["begun"] = k is not None, u.ship.cargo["construction"]
        yield from wait(400, lambda: hide.site is not None and hide.site.painted)
        sc.hold(k)
        game.line, game.msg_t = None, 0.0
        yield from wait(20)
        yield "over.png"
        seen["asks"] = game._rock_below() is k
        game.ctl.tapped.add("f")
        yield from wait(3)
        seen["comes"] = sc.setting is not None
        yield from wait(3000, lambda: sc.perched is not None)
        seen["down"] = sc.perched is k, sc.hull
        yield from wait(60)
        game.free = [0.7, -0.15]
        game.line, game.msg_t = None, 0.0
        yield from wait(20)
        yield "down.png"
        game.free = [0.0, 0.0]
        game.ctl.tapped.add("f")
        yield from wait(90, lambda: sc.suited)
        yield from wait(90)
        feet = lambda: round(float(w.climber.at[1]), 1)                          # noqa: E731
        seen["stands"] = hide.near, hide.weighs, w.climber.on, feet(), len(w.also)
        air = sc.air
        yield from wait(30)
        seen["breathes"] = sc.air >= air
        w.face(sc.rel(sc.walked.ship.at))
        yield from wait(10)
        game.line, game.msg_t = None, 0.0
        yield "foot.png"
        p = w.climber.p
        side = 1 if p[0] > 0 else -1
        w.yaw, w.pitch = math.copysign(math.pi / 2, side), 0.0
        game.ctl.held.add("w")                           # (over the edge)
        yield from wait(900, lambda: feet() < -1.2)
        game.ctl.held.discard("w")
        yield from wait(60)
        seen["swims"] = hide.weighs, sc.ship.deep > 0.3, feet()
        w.pitch = -0.5
        x, z, low, top = min(k.legs, key=lambda q: math.hypot(q[0] - w.climber.p[0], q[1] - w.climber.p[2]))
        w.yaw = math.atan2(x - w.climber.p[0], z - w.climber.p[2])
        game.ctl.held.add("c")
        yield from wait(50)
        game.ctl.held.discard("c")
        w.pitch = -0.2
        yield from wait(20)
        yield "under.png"
        w.yaw, w.pitch = math.copysign(math.pi / 2, -side), 0.0
        game.ctl.held.add("r")                           # (jets, up out of the water)
        yield from wait(400, lambda: feet() > seaholds.DECK + 0.4)
        seen["rose"] = feet(), hide.weighs
        game.ctl.held.add("w")
        yield from wait(70)
        game.ctl.held.discard("r")
        yield from wait(60)
        game.ctl.held.discard("w")
        yield from wait(60)
        seen["back"] = hide.weighs, w.climber.on, feet()
        b = sc.base_on(k)                                # (a cellar, and the sea kept out of it)
        b.building.chamber((0, -2.0, 30.0), (10, 5, 10), "hull", "inside")
        b.building.porthole((0, -1.0, 35.0), (5, 2.2, 0.3), "glass", "inside", kind="wide")
        sc.base_done(k)
        for _ in range(3):
            yield
        sc.ship.at = sc.space.move(k.at, ds.qturn(k.q, (0.0, -0.75, 27.0)))
        yield from wait(60, lambda: hide.site.painted)
        w.yaw, w.pitch = 0.0, 0.0
        yield from wait(90)
        game.line, game.msg_t = None, 0.0
        seen["cellar"] = hide.weighs, sc.indoors, sc.ship.deep, feet(), len(game.pic.pv.hollows)
        yield "cellar.png"
        game.ctl.tapped.add("b")
        yield from wait(5)
        seen["builds"] = hide.building, hide.builder.deck
        yield "builds.png"
        hide.done()
        seen["legs"] = len(k.legs), len(game.stones.shape(k).near((x, low + 2.0, z), 5.0)) > 10

    _pictures(VOYAGE, play, "raft", 9000, size=(640, 360))
    check("raft: begun, for what it takes", seen["begun"] == (True, 15.0), seen)
    check("raft: she lands on its deck", seen["asks"] and seen["comes"] and seen["down"] == (True, 1.0), seen)
    check("raft: you stand on it by her, and breathe", seen["stands"] == (True, True, True, 3.0, 1) and
          seen["breathes"], seen)
    check("raft: over the edge you swim", seen["swims"][:2] == (False, True), seen)
    check("raft: and jets take you back up", seen["back"] == (True, True, 3.0), seen)
    check("raft: a room under the water's face is dry", seen["cellar"] == (True, True, 0.0, -1.8, 1), seen)
    check("raft: you can build on it", seen["builds"] == (True, seaholds.DECK), seen)
    check("raft: on its pylons", seen["legs"][0] >= 4 and seen["legs"][1], seen)


def test_voyage_deep():
    """A base under water: into its hangar through the field, out on foot in the dry, and what's open floods."""
    seen = {}

    def play(view, g):
        from procibattle import deepspace as ds, hangaring
        game = g["game"]
        yield from _over_the_sea(g, game, up=-45.0)
        sc, w, hide = game.sc, game.walk, game.hide
        wait = lambda *a: _sea_wait(game, *a)            # noqa: E731
        k = game.moor("floor")
        seen["begun"] = k is not None and len(k.legs) >= 4
        yield from wait(400, lambda: hide.site is not None and hide.site.painted)
        b = sc.base_on(k)
        gate, = hangaring.gates(b)
        game.line, game.msg_t = None, 0.0
        yield from wait(20)
        yield "before.png"
        seen["asks"] = game._hangar_here()[1] is not None
        game.ctl.tapped.add("f")
        yield from wait(3000, lambda: sc.setting is not None and sc.setting.stage == "in")
        yield from wait(40)
        yield "in.png"
        yield from wait(3000, lambda: sc.perched is not None)
        seen["housed"] = sc.housed is not None, sc.hull, sc.dry, sc.ship.deep
        yield from wait(100)
        game.line, game.msg_t = None, 0.0
        game.free = [0.7, -0.1]
        yield from wait(10)
        yield "down.png"
        game.free = [0.0, 0.0]
        game.ctl.tapped.add("f")
        yield from wait(90, lambda: sc.suited)
        yield from wait(60)
        seen["stands"] = hide.near, hide.weighs, w.climber.on, sc.indoors, sc.ship.deep
        w.face(sc.rel(sc.walked.ship.at))
        yield from wait(10)
        yield "foot.png"
        i = next(i for i, s in enumerate(b.building.steps) if s.name == "airlock")
        s = b.building.steps[i]
        out = next(n for n in (0, 1) if b.air.OUT in b.air.doors[i, n])
        doors = {d.group: d for d in hide.site.doors.values() if d.step == i}
        mid = (s.matrix @ (0.0, 1.3, 0.0, 1.0))[:3]      # (the lock)
        sc.ship.at = sc.space.move(k.at, ds.qturn(k.q, tuple(map(float, mid))))
        w.climber.v = np.zeros(3)
        e = (s.matrix @ ((-1.0, 1.0)[out], 0.0, 0.0, 0.0))[:3]
        w.yaw, w.pitch = math.atan2(e[0], e[2]), 0.0
        yield from wait(30)
        seen["lock"] = b.air.kind(hide._own(1.0)), hide.weighs
        doors[out].want = 1.0
        yield from wait(200, lambda: b.air.at(hide._own(1.0)) < 0.55)
        yield "flood.png"
        yield from wait(200, lambda: b.air.at(hide._own(1.0)) < 0.05)
        yield from wait(10)
        seen["floods"] = hide.weighs, sc.indoors, sc.ship.deep > 20, min(b.air.full) < 0.05 < 0.9 < max(b.air.full)
        game.ctl.held.add("w")
        yield from wait(300, lambda: b.air.kind(hide._own(1.0)) == "")
        yield from wait(45)
        game.ctl.held.discard("w")
        seen["outside"] = b.air.kind(hide._own(1.0)), sc.ship.deep > 20, sc.suited
        w.yaw += math.pi
        yield from wait(20)
        yield "out.png"

    _pictures(VOYAGE, play, "deep", 9000, size=(640, 360))
    check("deep: on the sea floor, on legs", seen["begun"], seen)
    check("deep: she's taken into its hangar, and it's dry", seen["asks"] and seen["housed"] == (True, 1.0, True, 0.0),
          seen)
    check("deep: on foot in there", seen["stands"] == (True, True, True, True, 0.0), seen)
    check("deep: what's open floods, and only that", seen["lock"] == ("airlock", True) and
          seen["floods"] == (False, False, True, True), seen)
    check("deep: and out through it you swim", seen["outside"] == ("", True, True), seen)


def test_voyage_raft_by_hand():
    """The same with a headset on: upright on the deck beside her, and in the sea your arms pull you along."""
    from andopy_gui import vr
    seen = {}

    def start(g, game):
        yield from _over_the_sea(g, game)
        k = seen["of"] = game.moor("floating")
        sc = game.sc
        assert sc.alight(k)
        yield from _sea_wait(game, 3000, lambda: sc.perched is not None)
        game.go_outside()
        yield

    def play(game, head, s):
        from procibattle import deepspace as ds
        sc, w, k = game.sc, game.walk, seen.pop("of")
        for i, x in enumerate((-0.3, 0.3)):
            head.grip[i] = head.aim[i] = vr.Pose((x, -0.6, -0.2), np.eye(3))
        for _ in range(60):
            yield
        top = w.axes @ s.world.ground.T @ s.world.origin[:3, :3] @ (0.0, 1.0, 0.0)
        seen["stands"] = game.hide.weighs, w.climber.on, round(float(top @ np.asarray(sc.ship.n)), 2)
        w.face(sc.rel(sc.walked.ship.at))
        for _ in range(10):
            yield
        yield "stands.png"
        sc.ship.at, sc.ship.vel = sc.space.move(k.at, ds.qturn(k.q, (40.0, -8.0, 0.0))), (0.0, 0.0, 0.0)
        for _ in range(20):
            yield
        ahead = w.axes @ w.look()
        was, most = sc.in_rock(k, (0.0, 0.0, 0.0)), 0.0
        for n in range(60):                              # (pulls back with both hands, and lets them go ahead slowly)
            t = (n % 30) / 30.0
            z = -0.6 + 0.6 * min(1.0, t * 2.5) if t < 0.5 else -0.6 * (t - 0.5) * 2
            for i, x in enumerate((-0.3, 0.3)):
                head.squeeze[i] = float(t < 0.5)
                head.grip[i] = head.aim[i] = vr.Pose((x, -0.3, z), np.eye(3))
            yield
            most = max(most, float(np.linalg.norm(w.swims.push)))
        went = ds.qturn(k.q, ds.sub(sc.in_rock(k, (0.0, 0.0, 0.0)), was))
        seen["swims"] = game.hide.weighs, sc.ship.deep > 4, round(float(ahead @ went), 1), round(most, 1)
        yield "swims.png"

    _pictures(VOYAGE, _by_hand(start, play), "raftvr", 9000, size=(640, 360))
    check("raft by hand: upright on the deck", seen["stands"] == (True, True, 1.0), seen)
    check("raft by hand: arms pull you through the water", seen["swims"][:2] == (False, True) and
          seen["swims"][2] > 0.5 and seen["swims"][3] > 0.3, seen)


def test_voyage_big_asteroid_by_hand():
    """The same rock with a headset on: upright on it, walking by stick, a jump, and a hand on it."""
    from andopy_gui import vr
    seen = {}

    def start(g, game):
        from procibattle import deepspace as ds, perching
        k = seen["rock"] = yield from _by_a_rock(g, game, perching.BIG, 1e9)
        sc = game.sc
        game._tall()
        assert sc.alight(k)
        sc.setting.t = sc.setting.times[0]               # (over the spot already)
        for _ in range(3000):
            sc.movers = {i: m for i, m in sc.movers.items() if m.craft}
            if sc.perched is not None:
                break
            yield
        game.go_outside()
        yield

    def play(game, head, s):
        from procibattle import deepspace as ds, perching
        sc, w, k = game.sc, game.walk, seen.pop("rock")
        for i, x in enumerate((-0.3, 0.3)):
            head.grip[i] = head.aim[i] = vr.Pose((x, -0.6, -0.2), np.eye(3))
        for _ in range(900):
            yield
            if w.light > 0 and w.climber.on:
                break
        for _ in range(60):
            yield
        up = ds.qturn(sc.rock_turned(k), perching.up_at(k, sc.work_on(k), w._from(k)))
        top = w.axes @ s.world.ground.T @ s.world.origin[:3, :3] @ (0.0, 1.0, 0.0)
        seen["stands"] = w.climber.on, w.on is k, round(float(top @ up), 2)
        was = w._from(k)
        head.stick[0] = (0.0, 1.0)
        for _ in range(120):
            yield
        head.stick[0] = (0.0, 0.0)
        yield
        seen["walked"] = round(float(np.linalg.norm(w._from(k) - was)), 1)
        yield "big_rock_vr.png"
        w.kick, high = True, 0.0
        for _ in range(500):
            yield
            high = max(high, sc.off_face(k)[0])
            if w.climber.on:
                break
        seen["jump"] = round(high, 1)
    _pictures(VOYAGE, _by_hand(start, play), "voyage", 9000, size=(640, 360))
    check("big asteroid: a headset's wearer stands upright on it, walks and jumps", seen["stands"][:2] == (True, True) and
          seen["stands"][2] > 0.85 and seen["walked"] > 1.5 and 2.0 < seen["jump"] < 7.0, seen)


def test_voyage_climbing_rocks():
    """By hand, on a planet: up a boulder, and a cliff."""
    from andopy_gui import vr
    seen = {}

    def ground(g, game):
        yield from _set_out(g, "settler")
        yield from _made(game)

    def planet(game, head, s):
        from procibattle import deepspace as ds
        L = game.land
        head.grip[0] = head.aim[0] = vr.Pose((-0.3, -0.6, -0.2), np.eye(3))
        yield
        n = max((n for n in L.nodes.values() if n.kind not in ("tree", "crystal")), key=lambda n: n.size)
        side = ds.unit(ds.cross(ds.unit(n.p), (0.3, 0.5, 0.8)))
        d = ds.unit(ds.add(n.p, side, n.size * 1.3 + 0.9))
        L.p, L.vel = ds.mul(d, L.R + L.high(d)), (0.0, 0.0, 0.0)
        L.ahead, L.pitch = L._flat(ds.sub(n.p, L.p), d), 0.0
        yield from _made(game)
        c = game.climb.climber
        seen["rock"] = round(n.size, 2), len(game.pic.firm)
        game.climb._fill()
        hits = [c.world.ray(game.climb._in(L.p) + (0, high, 0), game.climb.F.T @ np.asarray(L.ahead), 5.0)
                for high in np.arange(min(1.0, n.size * 0.6), 0.25, -0.1)]
        far = next(hit for hit in hits if hit is not None)[1] - 0.4      # (some are low)
        d = ds.unit(ds.add(L.p, L.ahead, float(far)))
        L.p = ds.mul(d, L.R + L.high(d))
        yield
        yield
        game.climb._fill()
        spot = None
        for y in np.arange(2.1, 0.5, -0.1):
            for far in np.arange(0.2, 0.75, 0.05):
                q = c.world.hold(game.climb._in(L.p) + (0, y, 0) +
                                 game.climb.F.T @ np.asarray(L.ahead) * far, 0.10)
                if spot is None and q is not None:
                    spot = game.climb._out(q[2] + q[3] * 0.03)
        seen["spot"] = spot is not None
        body = game.sc.space.bodies[L.body + 1]

        def to(q, side):
            p = np.asarray(body.outside(tuple(q - np.asarray(L.eye())))) @ s.world.origin[:3, :3]
            head.grip[side] = head.aim[side] = vr.Pose(p, np.eye(3))
        game.near = None
        for _ in range(3):
            to(spot, 1)
            yield
        gun = L.f["gun"]
        head.squeeze[1] = 1.0
        for _ in range(3):
            yield
        seen["rock held"], high = game.climb.held, ds.size(L.p)
        seen["gun"] = L.f["gun"] == gun
        yield "climb_rock"
        q = head.grip[1].p.copy()
        for k in range(40):
            head.grip[1] = head.aim[1] = vr.Pose(q - (0, 0.8 * (k + 1) / 40, 0), np.eye(3))
            yield
        seen["rock up"] = round(ds.size(L.p) - high, 2)
        yield "climb_rock_up"
        head.squeeze[1] = 0.0
        for _ in range(100):
            yield
        seen["rock then"] = L.hung is None or L.hung[2], round(ds.size(L.p) - high, 2)
        # a cliff: all the ground's steep here, if you ask it
        slope = L.slope
        L.slope = lambda d, step=1.2: ds.unit(ds.add(d, L.ahead, -2.0))
        d = ds.unit(ds.add(L.p, side, 12.0))
        L.p, L.vel, L.hung = ds.mul(d, L.R + L.high(d)), (0.0, 0.0, 0.0), None
        c.drop()
        for _ in range(3):
            to(np.asarray(ds.add(L.p, L.up, 0.05)) + np.asarray(L.ahead) * 0.4, 1)
            yield
        head.squeeze[1] = 1.0
        yield
        yield
        seen["cliff"] = game.climb.held
        head.squeeze[1], L.slope = 0.0, slope
        for _ in range(20):
            yield
        game.view = "chase"
        yield
        seen["gone"] = game.climb.land is None, L.hung is None

    _pictures(VOYAGE, _by_hand(ground, planet), "voyage", 9000, size=(640, 360))
    check("climbing: a hold on a boulder, and no other gun for it", seen.get("rock held") and seen["gun"], seen)
    check("climbing: up it", 0.6 < seen.get("rock up", 0) < 0.9, seen)
    check("climbing: and on it, or off", seen.get("rock then", (0, ))[0], seen)
    check("climbing: a cliff", seen.get("cliff"), seen)
    check("climbing: done with, seen from behind", seen.get("gone") == (True, True), seen)


def test_voyage_headset_picking_up():
    """In a station's rooms: what's on a table's taken, carried and thrown; it's all put back when you go."""
    from andopy_gui import vr
    seen = {}

    def play(view, g):
        head = vr.Pretend(size=(480, 480))
        kept = dict(vr.settings())
        vr.settings().update(inside=True)
        s = vr.start(view, head, samples=1)
        game = g["game"]
        said = []
        try:
            yield from _set_out(g, "pilot")
            yield from _made(game)
            while game._out() is False:
                yield
            yield from _made(game)
            stuff, d = game.stuff, game.deck
            head.grip[0] = head.aim[0] = vr.Pose((-0.3, -0.5, -0.2), np.eye(3))

            def to(p, side=1):
                """A hand to a place in the rooms."""
                rel = np.linalg.inv(np.linalg.inv(stuff.seen[1]) @ s.world.origin)
                q = rel @ np.append(p, 1.0)
                head.grip[side] = head.aim[side] = vr.Pose(q[:3], np.eye(3))

            for _ in range(4):
                yield
            seen["things"] = len(stuff.things), sorted({t.kind for t in stuff.things})
            inn = d.inn
            best = None
            for t in stuff.things:
                p = t.home[:3, 3]
                if t.kind not in ("cup", "bottle"):
                    continue
                for a in np.arange(0, 6.28, 0.3):
                    at = p[0] - 0.75 * np.sin(a), p[2] - 0.75 * np.cos(a)
                    if inn.floor(*at, 0.2) is not None and all(np.hypot(f.at[0] - at[0], f.at[1] - at[1]) > 0.8
                                                               for f in d.folk):
                        best = best or (t, at, float(a))
            t, at, a = best
            d.at, d.yaw, d.pitch = at, a, -0.6
            for _ in range(5):
                yield
            seen["near"] = stuff.things and t in stuff.things
            seen["still"] = sum(q.moved for q in stuff.things)
            high = t.home[:3, 3] + (0, 0.05, 0)
            for _ in range(12):
                to(high)
                yield
            head.squeeze[1] = 1.0
            for k in range(30):
                to(high + (0, 0.25 * k / 29, 0))
                yield
            hands = stuff.world.hands
            seen["held"] = hands[1].held is t.body, t.moved, float(t.body.p[1] - t.home[1, 3]), game.near is None
            yield "headset_took"
            # somebody to throw it at, a little way off, where there's nothing between
            f = d.folk[0]
            eye = np.array([d.at[0], d.y + 1.35, d.at[1]])

            def room(w):
                got = [stuff.world.ray(eye + (0, y, 0), w, 3.0, but=t.body) for y in (0.1, -0.3)]
                return min(3.0 if r is None else r[1] for r in got)
            ways = [np.array([np.sin(v), 0.0, np.cos(v)]) for v in np.arange(0, 6.28, 0.2)]
            ahead = -max(ways, key=room)
            seen["room"] = room(-ahead)
            f.at, f.path, f.stays, f.clip = (d.at[0] - 1.6 * ahead[0], d.at[1] - 1.6 * ahead[2]), [], True, "idle"
            game.said = lambda who, text, seconds=None: said.append((who, text))
            for k in range(20):
                to(eye + ahead * 0.35 * (1 - k / 19))
                yield
            for k in range(5):
                to(eye - ahead * 0.11 * k)
                yield
            head.squeeze[1] = 0.0
            for k in range(60):
                to(eye - ahead * min(0.6, 0.11 * (5 + k)))
                yield
            seen["thrown"] = hands[1].held is None, round(float(np.linalg.norm(t.body.p - t.home[:3, 3])), 2), \
                bool(said), len(stuff._people) > 0
            foe = types.SimpleNamespace(side="theirs", down=-1, wound=0.0, holds=True, id=7)
            fell, game.mode = [], "raid"
            d._hit, d.events = lambda who, yours: fell.append(who.id), []
            for harm in (4.0, 12.0):                     # (a bottle thrown hard, then a crate)
                stuff._struck_by(foe, harm, types.SimpleNamespace(p=(0.0, 0.0, 0.0)))
                seen[harm] = len(fell), foe.holds, len(d.events)
            game.mode = "deck"
            blocks = len(inn.blocks)
            model = stuff.model
            chair = next(q for q in stuff.things if q.kind == "chair")
            chair.body.put(chair.home @ np.array([[1, 0, 0, 0], [0, 1, 0, .3], [0, 0, 1, 0], [0, 0, 0, 1.0]]))
            yield
            yield
            seen["chair"] = chair.moved
            game.view = "chase"
            for _ in range(3):
                yield
            seen["back"] = stuff.world is None, not t.moved, len(inn.blocks) >= blocks, "inside" in model.things
        finally:
            vr.settings().update(kept)
            vr.stop(view)

    _pictures(VOYAGE, play, "voyage", 9000, size=(640, 360))
    check("headset, picking up: there's plenty to take", seen.get("things", (0, ))[0] > 100, seen)
    check("headset, picking up: it lies still till it's touched", seen.get("still") == 0, seen)
    check("headset, picking up: a cup's in the hand, and comes up with it",
          seen.get("held", (0, ))[0] and seen["held"][1] and 0.15 < seen["held"][2] < 0.4, seen)
    check("headset, picking up: thrown, it goes where it's thrown, and whoever it hits says so",
          seen.get("thrown", (0, 0))[0] and seen["thrown"][1] > 1.0 and seen["thrown"][2], seen)
    check("headset, picking up: what's thrown at the other side hurts them, by what it weighs",
          (seen.get(4.0), seen.get(12.0)) == ((0, False, 1), (1, False, 2)), seen)
    check("headset, picking up: a chair can be moved", seen.get("chair"), seen)
    check("headset, picking up: all as it was, once you've gone", seen.get("back") == (True, ) * 4, seen)


def test_voyage_headset_touching():
    """Hands on people and creatures: chosen in the menu, they turn round, come along, are carried and thrown."""
    from andopy_gui import handson, vr
    from andopy_gui.maker import cosmos_touch
    seen = {}

    def play(view, g):
        head = vr.Pretend(size=(480, 480))
        kept = dict(vr.settings())
        vr.settings().update(inside=True, people={})
        s = vr.start(view, head, samples=1)
        game = g["game"]
        said = []
        try:
            yield from _set_out(g, "pilot")
            yield from _made(game)
            while game._out() is False:
                yield
            yield from _made(game)
            game.said = lambda who, text, seconds=None: said.append((who, text))
            reach, d = game.reach, game.deck
            off = vr.Pose((-0.3, -0.5, -0.2), np.eye(3))
            head.grip[0] = head.aim[0] = head.grip[1] = head.aim[1] = off

            def to(p, side=1):
                """A hand to a place in the rules' axes."""
                q = np.linalg.inv(reach.W) @ np.append(np.asarray(p, float), 1.0)
                head.grip[side] = head.aim[side] = vr.Pose(q[:3], np.eye(3))

            f = next(f for f in d.folk if not f.stays)
            ways = [(np.sin(a), np.cos(a)) for a in np.arange(0, 6.28, 0.3)]

            def room(p, w):
                return sum(d.inn.floor(p[0] + w[0] * k, p[1] + w[1] * k, 0.4) is not None
                           for k in np.arange(0.2, 2.4, 0.2))
            w = max(ways, key=lambda w: room(f.at, w))
            d.folk = [f]
            f.path, f.t, f.clip = [], 99.0, "idle"
            d.at, d.yaw, d.pitch = (f.at[0] - 0.6 * w[0], f.at[1] - 0.6 * w[1]), math.atan2(*w), 0.0
            f.yaw = d.yaw
            for _ in range(3):
                yield
            seen["off"] = reach.where is None, handson.allowed()
            vr.keep(people={handson.afar.game(): True})
            yield
            yield
            chest = lambda: (f.at[0] - 0.2 * w[0], f.y + 1.2, f.at[1] - 0.2 * w[1])  # noqa: E731
            yaw = f.yaw
            for _ in range(20):
                to(chest())
                yield
            seen["turned"] = abs(math.remainder(f.yaw - yaw, math.tau)) > 0.5, len(said), said[:1]
            at, start = f.at, np.array(chest())
            head.squeeze[1] = 1.0
            for k in range(40):
                to(start - np.array([w[0], 0, w[1]]) * 0.012 * k)
                yield
                if k == 20:
                    seen["held"] = f.grip is not None, reach.takes(s.hands[1]), game.talking is None
                    yield "headset_holds"
            seen["came"] = round(math.dist(f.at, at), 2)
            head.squeeze[1] = 0.0
            yield
            yield
            seen["let"] = f.grip is None
            head.grip[1] = head.aim[1] = off
            yield
        finally:
            vr.settings().update(kept)
            vr.stop(view)

    def afield(view, g):
        head = vr.Pretend(size=(480, 480))
        kept = dict(vr.settings())
        vr.settings().update(inside=True, people={handson.afar.game(): True})
        s = vr.start(view, head, samples=1)
        game = g["game"]
        try:
            yield from _set_out(g, "settler")
            yield from _made(game)
            L, reach = game.land, game.reach
            off = vr.Pose((-0.3, -0.5, -0.2), np.eye(3))
            head.grip[0] = head.aim[0] = head.grip[1] = head.aim[1] = off
            from procibattle import outland as O
            L.mobs.clear()
            L._around = lambda: None
            small = O.Species("x", "Hob", "hopper", 3, 0.7, 0.3, 1, "temperate", False)
            m = L._beast(small, L.put(L.up, 0.0, 0.0))

            def before(far, high):
                return np.array(L.p) + np.array(L.ahead) * far + np.array(L.up) * high
            m.p, m.mode, m.t = tuple(before(0.6, 0.0)), "idle", 99.0
            yield from _made(game)

            def to(p, side=0):
                q = np.linalg.inv(reach.W) @ np.append(np.asarray(p, float), 1.0)
                head.grip[side] = head.aim[side] = vr.Pose(q[:3], np.eye(3))
            m.t, m.mode = 99.0, "idle"
            m.p = tuple(np.array(L.put(O.unit(tuple(before(0.6, 0.0))))))
            seen["free"] = s.world.armed
            for _ in range(3):
                to(np.array(m.p) + np.array(L.up) * 0.4)
                yield
            seen["touched"] = m.mode
            head.squeeze[0] = 1.0
            for k in range(30):
                to(np.array(m.p) + np.array(L.up) * 0.4 if k < 2 else before(0.55, 1.3))
                yield
            seen["carried"] = m.grip is not None and m.grip.how, \
                round(float(np.linalg.norm(np.array(m.p) - before(0.55, 0.9))), 2)
            yield "headset_carries"
            for k in range(5):
                to(before(0.55 + 0.10 * k, 1.3 + 0.03 * k))
                yield
            head.squeeze[0] = 0.0
            to(before(1.05, 1.45))
            yield
            seen["flies"] = m.grip is not None and m.grip.how
            for _ in range(60):
                yield
            seen["down"] = m.grip is None, m.mode, round(math.dist(m.p, L.p), 1)
        finally:
            vr.settings().update(kept)
            vr.stop(view)

    _pictures(VOYAGE, play, "voyage", 9000, size=(640, 360))
    _pictures(VOYAGE, afield, "voyage", 9000, size=(640, 360))
    check("headset, touching: nothing of the sort till it's chosen", seen.get("off") == (True, False), seen)
    check("headset, touching: a hand on a shoulder: they turn round, and say something",
          seen.get("turned", (0, ))[0] and seen["turned"][1] == 1 and
          seen["turned"][2][0][1] in cosmos_touch.TOUCHED + cosmos_touch.SLAPPED, seen)
    check("headset, touching: held by the arm they come along, and it isn't taken for talking to them",
          seen.get("held") == (True, True, True) and seen.get("came", 0) > 0.15 and seen.get("let"), seen)
    check("headset, touching: a small creature's picked up, and is where the hand is",
          seen.get("carried", ("", 9))[0] == "carry" and seen["carried"][1] < 0.3, seen)
    check("headset, touching: thrown, it flies, lands, and runs",
          seen.get("flies") == "flies" and seen.get("down", (0, 0))[:2] == (True, "flee") and seen["down"][2] > 1.0,
          seen)


def _brought():
    """The hub's bag, with four weapons in it."""
    from andopy_gui import carried
    b = carried.bag()
    b.things = [carried.weapon(*q) for q in (("rifle", "league"), ("knife", "cut"), ("grenade", "engine"),
                                             ("pistol", "grown"))]
    b.out = None
    return b


def _raider(L, far, health=400.0):
    """One before you on a planet, who's in no hurry."""
    from procibattle import outland as O
    L.mobs.clear()
    L._around = lambda: None
    m = L._mob("raider", L.put(O.unit(tuple(np.array(L.p) + np.array(L.ahead) * far))), 1, health, site="x",
               look=dict(people="human", role="guard"))
    m.mode, m.t, m.wait = "idle", 99.0, 1e9
    return m


def test_voyage_bag():
    """The hub's bag in a space game, on foot: on a planet and aboard."""
    from andopy_gui import carried
    from procibattle import cybernetics, outland as O, universe
    seen = {}

    def level(L, m):
        """The pitch that looks at the middle of m."""
        v = np.array(m.p) + np.array(O.unit(m.p)) * m.size * 0.5 - np.array(L.eye())
        return math.asin(float(v @ np.array(L.up)) / float(np.linalg.norm(v)))

    def screen(view, g):
        u = universe.Universe(3)
        game, b, ctl = g["game"], _brought(), g["ctl"]
        yield from _set_out(g, "settler", u)
        yield from _made(game)
        L, f = game.land, O.foot(game.u)
        game.view = "eyes"
        seen["plain"] = game.bag.name(), game.in_hand(), game.bag.out is None
        rifle, knife, bombs, _ = b.weapons
        cells = game.u.you.pack.get("cell", 0)
        for name, q, far in ("rifle", rifle, 9.0), ("knife", knife, 1.1), ("grenade", bombs, 9.0):
            m = _raider(L, far)
            b.take_out(q)
            yield
            game.bag.arms.wait = 0.0
            shots = q["shots"]
            for k in range(60):
                m.p, m.mode = tuple(np.array(L.put(O.unit(tuple(np.array(L.p) + np.array(L.ahead) * far))))), "idle"
                L.pitch = level(L, m) + (0.12 if name == "grenade" else 0.0)
                ctl.buttons.add(1)
                yield
                if k == 1:
                    yield f"bag_{name}"
                if name == "grenade":
                    ctl.buttons.discard(1)
                if m.health < 400.0 and k > 1:
                    break
            ctl.buttons.discard(1)
            seen[name] = round(400.0 - m.health, 1), None if shots is None else shots - q["shots"], game.in_hand()
            yield
        seen["cells"] = game.u.you.pack.get("cell", 0) == cells
        ctl.tapped.add("1")
        yield
        yield
        seen["back"] = b.out is None, game.in_hand() == "pistol" and f["gun"] == "pistol"
        game.building = "wall"
        b.take_out(rifle)
        yield
        yield
        seen["building"] = game.bag.out is None, game.in_hand()

    def aboard(view, g):
        u = universe.Universe(3)
        for q in u.systems:
            q.danger = 0
        settings = cybernetics.settings(u)
        settings["impostor"], settings["loiter"] = 0.0, 0.0
        game, b = g["game"], _brought()
        yield from _set_out(g, "pilot", u)
        yield from _made(game)
        settings["impostor"], u.impostor = 1.0, lambda q: True
        game._out()
        for _ in range(300):
            yield
            if game.mode == "raid":
                break
        d = game.deck
        w = d.wolf
        w.hits, w.at, w.cool = 9, d._spot_by(d.at, 2.5), 1e9
        d.folk = [w]
        yield from _made(game)
        b.take_out(b.weapons[0])
        for k in range(90):
            w.cool, w.path = 1e9, []
            a = d.eye()
            d.yaw = d._towards(d.at, w.at)
            d.pitch = math.atan2(w.y + 1.1 - a[1], math.dist(d.at, w.at))
            g["ctl"].buttons.add(1)
            yield
            if k == 3:
                yield "bag_aboard"
            if w.hits < 9:
                break
        g["ctl"].buttons.discard(1)
        seen["aboard"] = game.mode, w.hits, b.weapons[0]["shots"] < 90

    os.environ["ANDOPY_HUB"] = "1"
    try:
        _pictures(VOYAGE, screen, "voyage", 9000, size=(640, 360))
        _pictures(VOYAGE, aboard, "voyage", 9000, size=(640, 360))
    finally:
        del os.environ["ANDOPY_HUB"]
        carried.bag().out = None
    check("bag: till it's taken out, the game's own is in your hand", seen.get("plain") == ("Pistol", "pistol", True),
          seen)
    check("bag: the rifle hurts a foe, with its own shots", seen.get("rifle", (0, 0))[0] > 5 and
          seen["rifle"][1] >= 1 and seen["rifle"][2] == "" and seen.get("cells"), seen)
    check("bag: so does a blade", seen.get("knife", (0, ))[0] > 20, seen)
    check("bag: and a grenade", seen.get("grenade", (0, 0))[0] > 10 and seen["grenade"][1] == 1, seen)
    check("bag: a key brings back the game's own", seen.get("back") == (True, True), seen)
    check("bag: it's away while you build", seen.get("building") == (True, "pad"), seen)
    check("bag: aboard, too", seen.get("aboard", (0, 9))[0] == "raid" and seen["aboard"][1] < 9, seen)


def test_voyage_headset_bag():
    """And in a headset: worn, drawn, fired and put away."""
    from andopy_gui import carried, vr
    from procibattle import outland as O
    seen = {}

    def headset(view, g):
        head = vr.Pretend(size=(480, 480))
        kept = dict(vr.settings())
        vr.settings().update(inside=True)
        s = vr.start(view, head, samples=1)
        game, b = g["game"], _brought()
        del b.things[1]                                  # (there's room for no more than two, by the game's own)
        try:
            yield from _set_out(g, "settler")
            yield from _made(game)
            L = game.land
            off = vr.Pose((0.2, -0.3, -0.4), np.eye(3))
            head.grip[0] = head.aim[0] = vr.Pose((-0.3, -0.5, -0.2), np.eye(3))
            head.grip[1] = head.aim[1] = off
            for _ in range(4):
                yield
            belt = game.kit.belt
            pistol = b.weapons[2]
            seen["lent"] = sorted(v.key["kind"] if "kind" not in v.key["look"] else v.key["look"]["kind"]
                                  for v in belt.lent.values() if v)
            where = next(n for n, v in belt.lent.items() if v and v.key is pistol)

            def grab(name):
                head.squeeze[1] = 0.0
                head.grip[1] = head.aim[1] = vr.Pose(belt.place(name)[:3, 3], np.eye(3))
                yield
                yield
                head.squeeze[1] = 1.0
                yield
                yield
                head.squeeze[1] = 0.0
                head.grip[1] = head.aim[1] = off
                yield
                yield
            yield from grab(where)
            seen["drawn"] = b.out is pistol, game.in_hand(), game.kit.hand, \
                "pistol" in [v.key for v in belt.own.values() if v is not None]
            where = next((n for n, v in belt.lent.items() if v is None), where)
            m = _raider(L, 5.0)
            for k in range(90):
                m.p, m.mode = L.put(O.unit(tuple(np.array(L.p) + np.array(L.ahead) * 5.0))), "idle"
                at = np.linalg.inv(game.bag.place[1]) @ np.append(np.array(m.p) + np.array(L.up) * m.size * 0.5, 1.0)
                room = np.linalg.inv(np.array(s.world.origin)) @ at
                way = room[:3] - head.grip[1].p
                z = -way / np.linalg.norm(way)
                x = np.cross((0, 1, 0), z)
                x /= np.linalg.norm(x)
                head.grip[1] = head.aim[1] = vr.Pose(off.p, np.stack([x, np.cross(z, x), z], 1))
                head.trigger[1] = float(k % 4 == 3)
                yield
                if k == 5:
                    yield "bag_headset"
                if m.health < 400.0:
                    break
            head.trigger[1] = 0.0
            held = game.bag.arms._at
            hand = (np.array(s.world.origin) @ np.append(head.grip[1].p, 1.0))[:3]
            seen["shot"] = m.health < 400.0, pistol["shots"] < 40, float(np.linalg.norm(held[:3, 3] - hand)) < 0.3
            yield from grab(where)
            seen["holstered"] = b.out is None, game.in_hand()
            own = next(n for n, v in belt.own.items() if v is not None and v.key == "pistol")
            yield from grab(own)
            seen["own"] = b.out is None, game.in_hand()
        finally:
            vr.settings().update(kept)
            vr.stop(view)

    os.environ["ANDOPY_HUB"] = "1"
    try:
        _pictures(VOYAGE, headset, "voyage", 9000, size=(640, 360))
    finally:
        del os.environ["ANDOPY_HUB"]
        carried.bag().out = None
    check("bag: in a headset it's worn where there's room", {"pistol", "grenade"} <= set(seen.get("lent", ())), seen)
    check("bag: drawn, and the game's own goes into its holster", seen.get("drawn") == (True, "", "", True), seen)
    check("bag: it's in the hand, and hits what that points at", seen.get("shot") == (True, True, True), seen)
    check("bag: put away, your hand's empty; the game's own is there to draw", seen.get("holstered") == (True, "") and
          seen.get("own") == (True, "pistol"), seen)


def _warding(where, setup):
    """A blade in the hand, and shots at you: seen coming, blocked, sent back with a swing, or with the trigger for
    who'd rather. Without one they're there at once. setup: a generator, with tried(health, fires, hits) in it."""
    from andopy_gui import carried, vr
    seen, off = {}, np.array((0.22, -0.7, -0.05))        # (the hand by your hip)
    flat = np.array(((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))       # the blade across you

    def tried(game, head, s, health, fires, hits):
        """(what each way of holding it did to you, what it did to them), by name; fires(): they do, straight at you."""
        who = game.land if game.mode == "foot" else game.deck
        out, kit = {}, game.kit

        def hand(p, R=flat):
            head.grip[1] = head.aim[1] = vr.Pose(np.asarray(p, float), R)

        def until(done=lambda: not who.incoming, each=None):
            n = 0
            while not done() and n < 900:
                n += 1
                if each is not None:
                    each()
                yield

        def shot(name, each=None, picture=""):
            """One's fired, and that's done till it's come to something."""
            t = s.time
            while s.time - t < 0.5:                      # (till the hand's at rest)
                if each is not None:
                    each()
                yield
            them = hits()
            fires()
            flew = len(who.incoming)
            if picture:
                start = math.dist(who.incoming[0].p, who.eye())
                yield from until(lambda: not who.incoming or
                                 math.dist(who.incoming[0].p, who.eye()) < 0.6 * start, each)
                yield where + picture
            yield from until(each=each)
            out[name] = flew, round(90.0 - health(), 1), round(them - hits(), 1)
        kit.hand = "gun"
        hand(off, np.eye(3))
        yield from shot("gun")
        kit.hand = "knife"
        yield from shot("aside", lambda: hand(off, np.eye(3)))
        across = (0.12, -0.45, -0.42)                    # (before the chest)
        yield from shot("block", lambda: hand(across), "_block.png")

        def swings():
            """It's swung to and fro there, fast."""
            hand((0.12, -0.45 + 0.16 * math.sin(s.time * 24.0), -0.42))
        yield from shot("parry", swings)
        vr.settings()["blows"] = False                   # (they'd rather press a button)
        try:
            yield from shot("button_up", lambda: hand(off, np.eye(3)))

            def holds():
                hand(off, np.eye(3))
                head.trigger[1] = 1.0
            yield from shot("button", holds)
            head.trigger[1] = 0.0

            def pulls():
                hand(off, np.eye(3))
                head.trigger[1] = float(any(math.dist(q.p, who.eye()) < 4.5 and not q.back for q in who.incoming))
            yield from shot("button_back", pulls)
            head.trigger[1] = 0.0
        finally:
            vr.settings().pop("blows", None)
        kit.hand = "gun"
        yield
        yield
        seen[where] = out
        seen[where + "_away"] = who.ward is None

    def headset(view, g):
        head, kept = vr.Pretend(size=(320, 320)), dict(vr.settings())
        vr.settings().update(inside=True)
        vr.settings().pop("blows", None)
        s, game = vr.start(view, head, samples=1), g["game"]
        head.grip[0] = head.aim[0] = vr.Pose((-0.3, -0.7, 0.1), np.eye(3))
        try:
            yield from setup(g, game, head, lambda *how: tried(game, head, s, *how), seen)
        finally:
            vr.settings().clear()
            vr.settings().update(kept)
            vr.stop(view)

    os.environ["ANDOPY_HUB"] = "1"
    try:
        _pictures(VOYAGE, headset, "warding", 9000, size=(640, 360))
    finally:
        del os.environ["ANDOPY_HUB"]
        carried.bag().out = None
    w = seen.get(where) or {}
    check(f"warding, {where}: with a gun they're there at once", w and w["gun"][0] == 0 and w["gun"][1] > 0, seen)
    check(f"warding, {where}: seen coming, and they hit you", w["aside"][0] == 1 and w["aside"][1] > 0, seen)
    check(f"warding, {where}: a blade across stops one", w["block"] == (1, 0, 0), seen)
    check(f"warding, {where}: a swing sends it back", w["parry"][:2] == (1, 0) and w["parry"][2] > 0, seen)
    check(f"warding, {where}: or the trigger, held or just in time", w["button_up"][1] > 0 and
          w["button"] == (1, 0, 0) and w["button_back"][1] == 0 and w["button_back"][2] > 0, seen)
    check(f"warding, {where}: and no more once it's put away", seen[where + "_away"], seen)
    return seen


def test_voyage_headset_warding():
    """Shots met with a blade, on a planet: the game's own knife, and the hub's."""
    from andopy_gui import carried, vr
    from procibattle import deepspace as ds

    def setup(g, game, head, tried, seen):
        flat = np.array(((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))
        yield from _set_out(g, "settler")
        yield from _made(game)
        L = game.land
        m = _raider(L, 9.0, 1e4)
        m.mode = "down"                              # (it does nothing of itself)
        m.t = 1e9
        L.pitch, L.f["shield"] = 0.0, 0.0
        stands = m.p
        L._stands = lambda by: ds.add(stands, L.up, 1.1)
        L._paid = lambda by: setattr(m, "health", m.health - 30.0)

        def fires():
            L.f["health"], L.f["shield"], L.calm = 90.0, 0.0, 0.0
            a = ds.add(stands, L.up, 1.4)
            if not L._looses(a, L._middles()[0], True, 9.0, "Raider", m.id, "raider"):
                L.hurt(9.0, "Raider")
        L.f["health"] = 90.0
        yield from tried(lambda: L.f["health"], fires, lambda: m.health)
        b = _brought()                               # a knife from the hub does as well
        knife = next((w for w in b.weapons if w["speed"] <= 0), None) or carried.weapon("knife", "service")
        if knife not in b.weapons:
            b.things.append(knife)
        b.out = knife
        for _ in range(20):
            head.grip[1] = head.aim[1] = vr.Pose((0.12, -0.45, -0.42), flat)
            yield
        fires()
        n = len(L.incoming)
        for _ in range(900):
            if not L.incoming:
                break
            yield
        seen["hub"] = n, 90.0 - L.f["health"]
        b.out = None
    seen = _warding("foot", setup)
    check("warding: the hub's knife as well", seen["hub"] == (1, 0.0), seen)


def test_voyage_headset_warding_aboard():
    """And in a station's rooms, when you've stormed it."""
    from procibattle import crew, outland as O

    def setup(g, game, head, tried, seen):
        yield from _set_out(g, "pilot")
        yield from _made(game)
        u, sc = game.u, game.sc
        c = u.ship
        c.crew += [crew.Hand(800 + i, f"N{i}", "marine", 5) for i in range(20)]
        p = u.places[u.you.place]
        c.kind, c.style, u.you.likes[p.owner] = "marauder", "patched", 0.4
        c.place = u.you.place = p.id
        sc.enter(u.you.system)
        game._moved()
        game.parked = True
        yield from _made(game, 300)
        game.storm_in()
        game.storm_in()
        for _ in range(900):
            yield
            if game.mode == "raid":
                break
            time.sleep(0.01)
        d = game.deck
        seen["raid_on"] = game.mode
        f = d.up("theirs")[0]
        d.folk, d.theirs, d.yields, d.rest = [f], [], False, []
        d.pitch, d._fill, d.sees, d.rng.random = 0.0, lambda: None, lambda a, b: True, lambda: 0.0
        ways = [k * math.pi / 8 for k in range(16)]  # (whichever way there's room)
        d.yaw = max(ways, key=lambda a: sum(d.clear(d.at[0] + math.sin(a) * n, d.at[1] + math.cos(a) * n)
                                            for n in np.arange(0.3, 7.0, 0.3)))
        f.at = d.at[0] + math.sin(d.yaw) * 5.5, d.at[1] + math.cos(d.yaw) * 5.5
        f.hits, f.think, f.cool, f.foe, f.holds = 99, 1e9, 1e9, 0, True
        f.yaw, you = d.yaw + math.pi, O.foot(u)

        def shoots():
            you["health"], you["shield"], d.calm = 90.0, 0.0, 0.0
            d._fires(f, d, 5.5)
        you["health"], you["shield"] = 90.0, 0.0
        yield from tried(lambda: you["health"], shoots, lambda: f.hits)
    seen = _warding("raid", setup)
    check("warding: aboard", seen["raid_on"] == "raid", seen)


def test_voyage_in_space():
    """A space game: out of the harbour, its pages, a fight, rock cut, a gate gone through, about the ship."""
    from procibattle import crew, deepspace as ds, founding, outland as O, universe
    seen, held = {}, {}

    def nose(s, way):
        s.q, s.spin = ds.facing(ds.unit(way), (0.0, 1.0, 0.0)), (0.0, 0.0, 0.0)

    def play(view, g):
        game = g["game"]
        yield
        yield "title"
        yield from _set_out(g, "pilot")
        yield from _made(game)
        game._shoots = lambda name, *keys: name in held         # (the triggers)
        u, sc, s = game.u, game.sc, game.sc.ship
        seen["docked"] = game.parked, u.you.place
        yield "docked"
        for n in (640, 128):                        # in texels: they stay put on the stars as the eye turns
            game.looks_so(n)
            yield
            yield f"texels{n}"
        game.looks_so(0)
        seen["look"] = u.you.more["look"], game.pic.texels
        for page in ("Trade", "Jobs", "Ships", "Fleet", "Map", "Pack", "Log", "Options"):
            game.open(page)
            yield
            yield page.lower()
        c = u.ship
        kind, c.kind, c.drones = c.kind, "corvette", {"cargo drone": 1, "combat drone": 1, "freight drone": 1}
        c.flights = {"cargo drone:collect": 1, "combat drone:guard": 1}
        game.open("Drones")
        yield
        yield "drones"
        was = len(c.crew)
        for job in ("pilot", "gunner", "marine"):
            u.you.money += 5000.0
            u.hire_many(job, 2, c)
        game.open("Crew")
        yield
        yield "crew"
        seen["crew"] = len(c.crew) - was
        game.shut()
        game._leave()
        for _ in range(20):
            game.frame_begin(1 / 30)
        seen["afar"] = game._market() is not None                # (the freight drone could trade from here)
        s.at, s.vel = sc.space.move(s.at, ds.mul(s.n, 30000.0)), (0.0, 0.0, 0.0)
        s.sense()
        yield from _made(game, 300)
        yield "space"
        game.call_drones()
        for _ in range(60):
            game.frame_begin(1 / 30)
        seen["drones"] = sorted(m.kind for m in sc.out_drones())
        yield
        game.call_drones()
        for _ in range(900):
            if not sc.out_drones():
                break
            game.frame_begin(1 / 30)
        seen["home"] = len(sc.out_drones()), sum(c.drones.values())
        c.kind, c.drones, c.crew = "carrier", {}, c.crew[:1]
        wren = universe.Craft(9001, "fighter", c.style, "Wren", c.system, order="follow")
        u.you.ships.append(wren)
        u.stow(wren, c)
        sc.new_ship()
        game.open("Fleet")
        yield
        yield "fleet"
        game.shut()
        sc.launch()
        for _ in range(60):
            game.frame_begin(1 / 30)
        game.order_all("hold")
        seen["wing"] = u.hangar(c)[0], wren.task, [m.mode for m in sc.movers.values() if m.craft]
        game.order_all("land")
        for _ in range(1500):
            if wren.aboard:
                break
            game.frame_begin(1 / 30)
        seen["out"] = game.switch_to(wren), sc.ship.kind, game.sc.lands_on() is c
        yield
        game._ask()
        seen["in"] = u.ship is c, u.hangar(c)[0]
        u.you.ships.remove(wren)
        c.kind = kind
        sc.new_ship()
        game.get_out()
        for _ in range(8):
            game.frame_begin(1 / 30)
        yield
        yield "suit"
        seen["suit"] = sc.suited, sc.boards() is not None
        game._ask()
        seen["back"] = u.ship is c, sc.suited
        e = sc._mover("shuttle", "reavers", sc.space.move(sc.ship.at, (0.0, 60.0, 150.0)), (1.0, 0.0, 0.0), "Rask")
        sc.abandon(e)
        yield
        n = len(u.you.ships)
        game._ask()
        seen["claimed"] = len(u.you.ships) - n, u.you.ships[-1].prize
        u.you.ships.pop()
        sc.new_ship()
        c.crew += [crew.Hand(700 + i, f"M{i}", "marine", 5) for i in range(40)]
        e = sc._mover("frigate", "reavers", sc.space.move(sc.ship.at, (0.0, 200.0, 1500.0)), (1.0, 0.0, 0.0), "Rask")
        sc.target, e.shield, e.out, e.turrets, e.think = e.id, 0.0, 45.0, 1e9, 1e9
        yield
        seen["pods"] = sc.boardable(e), game._ask(), len(sc.raid.pods)
        for _ in range(60):
            game.frame_begin(1 / 30)
        yield
        yield "raid"
        for _ in range(9000):
            if sc.raid is None:
                break
            game.frame_begin(1 / 30)
        seen["taken"] = u.you.ships[-1].kind, u.you.ships[-1] is not c
        u.you.ships.pop()
        out = []  # and now with them: a pod flown over, the door, a fight, and her helm
        for go in range(2):
            sc.movers.clear()  # (somewhere quiet: a pod that's shot at doesn't always get there)
            sc.trouble = 1e9
            c.crew = [h for h in c.crew if h.job != "marine"]
            c.crew += [crew.Hand(800 + i, f"N{i}", "marine", 5) for i in range(20)]
            e = sc._mover("frigate", "reavers", sc.space.move(sc.ship.at, (0.0, 200.0, 900.0)), (1.0, 0.0, 0.0), "Rusk")
            sc.target, e.shield, e.out, e.turrets, e.think = e.id, 0.0, 45.0, 1e9, 1e9
            e.mode, e.ship.vel, e.sent, e.drones, e.missiles = "park", sc.ship.vel, 99, 0, 0
            yield
            asked = game.go_along(), sc.podded
            game.go_along()
            kept = game.slot.exists()
            sc.auto = "pod", e.id
            for _ in range(2400):
                game.frame_begin(1 / 30)
                if sc.clamped:
                    break
            yield
            if not go:
                yield "pod"
            for _ in range(1500):
                game.frame_begin(1 / 30)
                if game.mode == "raid":
                    break
                time.sleep(0.01)
            for _ in range(15):
                game.frame_begin(1 / 30)
            out.append((asked, kept, sc.podded, game.committed, game.mode, sc.raid.state))
            if go:
                break
            d = game.deck
            f = d.up("theirs")[0]
            f.at, f.holds = d._spot_by(d.at, 6.0), True
            d.yaw, cells = d._towards(d.at, f.at), u.you.pack["cell"]
            game.acts["fire"] = True
            game._raid_goes(0.01)
            seen["shot"] = u.you.pack["cell"] < cells, bool(game.tracers)
            yield from _made(game, 100)
            yield
            yield "storm"
            d.theirs = []
            for f in d.up("theirs"):
                f.level = f.hits = 1
                d._hit(f, True)
            for _ in range(8):
                game.frame_begin(1 / 30)
            d.at = next(s.at for s in d.spots if s.what == "helm")
            game.frame_begin(1 / 30)
            seen["overcome"] = d.over, game.near
            game._take_helm()
            seen["helm"] = u.ship.kind, u.ship.prize, game.mode, game.committed
            u.you.ships.remove(u.ship)
            u.you.ship = c.id
            sc.enter(u.you.system, at=sc.ship.at, ahead=sc.ship.ahead)
            game._moved()
        seen["along"] = out
        game.deck.hurt(900.0, "a reaver")
        game.frame_begin(1 / 30)
        yield
        yield "slain"
        seen["slain"] = game.state, game.slot.exists()
        game.state, game.slain = "play", ""
        O.foot(u)["health"], game.deck.over = 100.0, ""
        game.go_home()
        seen["backed"] = u.ship is c, game.mode, sc.raid
        sc.movers.clear()
        p = next(p for p in sc.near if p.kind == "port")  # and into a port from its own hangar
        was, likes = (sc.ship.at, sc.ship.ahead), dict(u.you.likes)
        old, owner = (c.kind, c.style), p.owner
        c.kind, c.style, u.you.likes[owner] = "marauder", "patched", 0.4
        c.place = u.you.place = p.id
        sc.enter(u.you.system)
        game._moved()
        game.parked = True
        yield from _made(game, 300)
        asked = game.storm_in(), game.storm_in()
        for _ in range(900):
            game.frame_begin(1 / 30)
            if game.mode == "raid":
                break
            time.sleep(0.01)
        d = game.deck
        yield from _made(game, 100)
        yield
        yield "ramp"
        seen["ramp"] = asked, game.mode, u.hostile("you", owner), d.chief in d.up("theirs"), game.committed
        d.chief.hits = 1
        d._hit(d.chief, True)
        for _ in range(4):
            game.frame_begin(1 / 30)
        game.go_home()
        seen["port"] = p.owner, sc.docked == p.id, game.mode, game.parked, game.committed
        game._leave()
        p.owner, (c.kind, c.style), u.you.likes = owner, old, likes
        c.crew = [h for h in c.crew if h.job != "marine"]
        c.place = u.you.place = ""
        sc.enter(u.you.system, *was)
        game._moved()
        c.crew = [h for h in c.crew if h.job != "marine"]
        game.new_draft()
        game.draft["name"] = "Night Heron"
        game.draft["parts"].update(wings=2, span=15, jets=3, main=11, mark=7, engine=13, hold=7)
        drawn = game.drawn(), game.draft["style"]
        game.open("Designs")
        yield
        yield
        for _ in range(400):
            if getattr(game.pic, "shown", None) == drawn:
                break
            time.sleep(0.05)
            yield
        yield "draft"
        seen["drawn"] = game.keep_draft(), u.design(drawn[0]) is not None, game.sample
        u.you.lore = 50.0
        seen["study"] = game.look_into("engine"), u.you.study[0]
        game.open("Research")
        yield
        yield
        was, owner, u.system.owner = c.kind, u.system.owner, ""
        c.kind, c.cargo, at = "constructor", {**founding.needs("outpost"), "energy": 200.0}, sc.ship.at
        sc.new_ship()
        sc.ship.at = ds.add(at, sc.ship.n, 90000.0)
        sc.ship.sense()
        game.open("Build")
        yield
        yield "build"
        site = game.found("outpost")
        seen["site"] = site.kind, site.was, sc.may_build("port")[:8]
        for _ in range(3000):
            sc.step(0.05)
            if site.dock:
                break
            if _ == 1500:
                yield
                yield "site"
        game.frame_begin(1 / 30)
        seen["open"] = site.kind, site.owner, "found" in game.done if hasattr(game, "done") else True
        c.cargo = {"construction": 200.0, "manufacture": 200.0}
        seen["made"] = sc.make(c, "fighter").order, sc.make(c, "cargo drone"), sc.make(c, "frigate")
        u.you.ships.pop()
        u.ruin(site)
        yield
        c.kind, c.cargo, c.drones, c.flights, u.system.owner = was, {}, {}, {}, owner
        sc.ship.at = at
        sc.new_ship()
        s = sc.ship
        for m in sc.ambush(["interceptor"], 700.0):
            m.nerve = True  # (this one stays to the end: now and then a beaten crew leaves its ship, and that's no kill)
        for i in range(2400):
            foes = [m for m in sc.movers.values() if sc._foe(m)]
            if not foes:
                break
            sc.target, sc.hull = foes[0].id, 1.0
            held["a"] = True
            nose(s, sc.lead(foes[0], 1400.0) or sc.rel(foes[0].ship.at))
            game.frame_begin(1 / 30)
            if i == 40:
                yield
                yield "fight"
        held.clear()
        seen["won"] = len(foes), game.counts.get("kill")
        belt = next(p for p in u.spots() if p.kind == "belt" and p.body < 0)
        s.at, s.vel = ds.add(belt.at, (900.0, 120.0, 300.0)), (0.0, 0.0, 0.0)
        s.sense()
        for _ in range(60):
            game.frame_begin(1 / 30)
        rock = min(sc.rocks, key=lambda r: ds.size(sc.rel(r.at)))
        v = sc.rel(rock.at)
        s.at, s.vel = ds.add(s.at, ds.mul(ds.unit(v), ds.size(v) - rock.size - 60.0)), (0.0, 0.0, 0.0)
        s.sense()
        for i in range(400):
            held["b"] = True
            nose(s, sc.rel(rock.at))
            game.frame_begin(1 / 30)
            if i == 30:
                yield from _made(game, 200)
                yield "rock"
        held.clear()
        seen["dug"] = dict(u.ship.cargo)
        gate = next(p for p in u.spots() if p.kind == "gate")
        game.set_course(("place", next(p.id for p in u.spots(gate.to) if p.dock)))
        s.at = ds.add(gate.at, ds.mul(ds.unit(ds.sub(s.at, gate.at)), 9000.0))
        s.vel = (0.0, 0.0, 0.0)
        s.sense()
        yield
        game.go_there()
        for i in range(4000):
            game.frame_begin(1 / 20)
            if u.you.system == gate.to:
                break
            if i % 100 == 0:
                yield
        seen["through"] = u.you.system == gate.to, i
        for i in range(1500):  # (and on to where the course leads, not back)
            game.frame_begin(1 / 20)
            if sc.docked:
                break
            if i % 100 == 0:
                yield
        seen["on"] = u.you.system == gate.to, sc.docked or sc.auto and sc.auto[0]
        if sc.docked:
            game._leave()
        sc.auto = None
        yield
        yield "beyond"
        for _ in range(600):
            game._aboard()
            if game.mode == "aboard":
                break
            time.sleep(0.02)
            yield
        seen["aboard"] = game.mode, game.deck and game.deck.y
        seen["hand"] = [f.name for f in game.deck.folk] == [h.name for h in u.ship.crew]
        yield
        yield "aboard"

        def fly(kind, near=0.0):
            """In one of a kind, out in the open, with somebody ahead."""
            u.you.ship = u.grant(kind).id
            u.ship.system = u.you.system
            sc.enter(u.you.system, at=sc.ship.at, ahead=sc.ship.ahead)
            game._moved()
            sc.movers.clear()
            sc.trouble = 1e9
            m = sc._mover("corvette", "reavers", sc.space.move(sc.ship.at, ds.mul(sc.ship.ahead, 1500.0)),
                          (0.0, 0.0, 1.0), "Rook", angry=True)
            sc.target = m.id
            game.frame_begin(0.02)
            return m
        fly("fighter!league")
        yield from _made(game, 300)
        game.view = "cockpit"
        was = game.trick(), sc.manned
        game._gunning(0.4, 0.0)
        turned = ds.dot(ds.unit(sc.gun), sc.ship.ahead)
        yield from _made(game, 100)
        yield
        yield "turret"
        seen["gun"] = was, 0.85 < turned < 0.96, game.trick(), sc.manned, game.view
        fly("fighter!aumbrel")
        yield from _made(game, 300)
        seen["dome"] = game.trick(), 0 in sc.safe or game.frame_begin(0.02) or 0 in sc.safe
        yield
        yield "dome"
        there = next(q for q in u.systems if q.owner not in ("", "you") and q.id not in u.capital.values())
        for p in [p for p in u.spots(there.id) if p.dock]:
            u.seize(p)
        game.open("Realm")
        yield
        yield
        game.banner.update(name="Tern Hollow", colour=(0.25, 0.75, 0.95))
        yield
        seen["realm"] = game.declare(), game.annex(there), there.owner, universe.FACTIONS["you"]["name"]
        yield
        yield "realm"
        game.whole, game.picked = True, ("system", there.id)
        game.open("Map")
        yield
        game.shut()
        fly("courier!league")
        came = u.you.system
        sc.movers.clear()
        game.course = None
        seen["jump"] = game.trick(), game.state, game.whole
        yield
        yield
        game.shut()
        to = sc.jumps()[-1]
        seen["jumped"] = game.trick(to), u.you.system == to, game.trick(to)
        yield from _made(game, 300)
        # everything that's yours, and by pod to another ship, somewhere else
        sc.movers.clear()
        sc.auto = ("hold", None)
        other = universe.Craft(990, "freighter", "league", "Long Way", came)
        u.you.ships.append(other)
        port = next(p for p in u.spots(came) if p.dock)
        u.you.likes[port.owner] = 0.5  # (now and then a people minds that you've begun your own)
        other.at = ds.add(port.at, (0.0, 9000.0, 20000.0))
        game.asset = "ship", other.id
        game.open("Assets")
        yield
        yield
        yield "assets"
        game.shut()
        game.view = "chase"
        seen["pod"] = [u.may_change(other), game.change_to(other), game.trip["stage"]]
        while game.trip["t"] < 0.5:
            yield
        yield "podout"
        for _ in range(4000):
            if game.trip is None or game.trip["stage"] == "in":
                break
            yield
        seen["pod"] += [game.trip and game.trip["stage"], u.ship is other, u.you.system == came]
        for _ in range(4000):
            if game.trip is None:
                break
            yield
        seen["pod"].append((game.trip, game.mode, game.parked))
        sc.movers.clear()
        u.ship.crew[:] = [crew.Hand(901, "Una", "pilot", 1)]
        game._aboard()
        for _ in range(400):
            if game.deck is not None and game.mode == "aboard":
                break
            yield
            game._aboard()
        free = next(s for i, s in enumerate(game.deck.spots) if s.kind == "sit" and i not in game.deck.taken)
        game._use_inside(free)
        yield
        seen["seat"] = [game.state, game.seat is not None, game.flown()]
        game.shut()
        game.set_course(("place", port.id))
        game.sc.auto = None
        game.go_there()
        yield
        seen["seat"] += [game.mode, game.sc.auto[0]]
        game.stand()
        seen["seat"].append(game.seat)
    _pictures(VOYAGE, play, "voyage", 6000, size=(640, 360))
    check("voyage: it starts in harbour", seen["docked"][0] and seen["docked"][1], seen)
    check("voyage: a look that's kept with the save", seen["look"] == ([0, True], None), seen["look"])
    a, b, c = (pngio.read_png(_voyage(n))[150:, :, :3].astype(int) for n in ("docked", "texels640", "texels128"))
    same = [float((abs(np.diff(p, axis=1)).max(2) == 0).mean()) for p in (a, b, c)]
    check("voyage: drawn in texels", same[2] > same[0] + 0.1 and abs(b - a).mean() < 12, (same, abs(b - a).mean()))
    check("voyage: a crew's hired, and one of them's aboard", seen["crew"] == 6 and seen["hand"], seen)
    check("voyage: a fighter launched, and told to hold", seen["wing"][:2] == (0, "hold"), seen["wing"])
    check("voyage: out in her, and back aboard", seen["out"] == (True, "fighter", True)
          and seen["in"] == (True, 1), (seen["out"], seen["in"]))
    check("voyage: out in a suit, and back", seen["suit"] == (True, True) and seen["back"] == (True, False),
          (seen["suit"], seen["back"]))
    check("voyage: an empty ship claimed", seen["claimed"] == (1, True), seen["claimed"])
    check("voyage: a hull of your own", seen["drawn"] == (True, True, None), seen["drawn"])
    check("voyage: research", seen["study"] == (True, "engine"), seen["study"])
    check("voyage: a station of your own", seen["site"] == ("site", "outpost", "Too near")
          and seen["open"][:2] == ("outpost", "you"), (seen["site"], seen["open"]))
    check("voyage: ships built aboard", seen["made"] == ("follow", True, None), seen["made"])
    check("voyage: marines take a frigate", seen["pods"] == ("", None, 4) and seen["taken"] == ("frigate", True),
          (seen["pods"], seen["taken"]))
    check("voyage: trade by drone", seen["afar"], seen)
    check("voyage: drones go out", seen["drones"][:2] == ["cargo drone", "combat drone"], seen["drones"])
    check("voyage: and come home", seen["home"] == (0, 3), seen["home"])
    check("voyage: a fight's won", seen["won"] == (0, 1), seen["won"])
    check("voyage: rock's cut", sum(seen["dug"].values()) > 0.2, seen["dug"])
    check("voyage: through the gate by itself", seen["through"][0], seen["through"])
    check("voyage: and on from there, not back", seen["on"][0] and seen["on"][1], seen["on"])
    pod = (False, False), True, True, True, "raid", "fight"
    check("voyage: over with them in a pod, asked twice", seen["along"] == [pod, pod], seen["along"])
    check("voyage: a fight aboard", seen["shot"] == (True, True) and seen["overcome"] == ("won", "helm"), seen)
    check("voyage: her helm's yours", seen["helm"] == ("frigate", True, "fly", False), seen["helm"])
    check("voyage: falling there is the end, save and all", seen["slain"] == ("slain", False), seen["slain"])
    check("voyage: and back by the pod's door", seen["backed"] == (True, "fly", None), seen["backed"])
    check("voyage: down the Marauder's ramp into a port",
          seen["ramp"] == ((False, True), "raid", True, True, True), seen["ramp"])
    check("voyage: and it's yours when whoever commands it falls",
          seen["port"] == ("you", True, "fly", True, False), seen["port"])
    check("voyage: about the ship", seen["aboard"] == ("aboard", 0.0), seen["aboard"])
    check("voyage: a turret manned, turned and left", seen["gun"] == ((True, True), True, True, False, "cockpit"),
          seen["gun"])
    check("voyage: a people, and a system of its own", seen["realm"] == (True, True, "you", "Tern Hollow"),
          seen["realm"])
    check("voyage: a dome", seen["dome"] == (True, True), seen["dome"])
    check("voyage: a jump asks where to", seen["jump"] == (False, "menu", True), seen["jump"])
    check("voyage: and goes there, and not again yet", seen["jumped"] == (True, True, False), seen["jumped"])
    check("voyage: by pod to another ship, systems away",
          seen["pod"] == ["", True, "out", "in", True, True, (None, "fly", False)], seen["pod"])
    check("voyage: in a free seat, with everything to hand, while your pilot flies her",
          seen["seat"] == ["menu", True, True, "aboard", "dock", None], seen["seat"])
    for name in ("turret", "dome", "title", "docked", "trade", "drones", "crew", "fleet", "suit", "raid", "pod",
                 "storm", "slain", "ramp", "assets", "podout", "draft", "build", "realm", "site",
                 "map", "pack", "fight", "rock", "beyond", "aboard"):
        a = pngio.read_png(_voyage(name))[:, :, :3].astype(float)
        check(f"voyage: {name} drawn", a.std() > 6.0, a.std())


def _under_ground(game, land, held, seen):
    """Down a cave, through its wall, out again, a pit, and a creature that comes along."""
    from procibattle import outland
    home, u = land.up, game.u
    cave = next(s for s in land.caves_near() if not s.owner)
    land.go_to(land.put_flat(cave.d, 0.0, 5.5))
    yield
    seen["mouth"] = land.near().kind
    game._use(land.near())
    for _ in range(60):
        game.frame_begin(1 / 30)
    land.mobs.clear()
    land.pitch, land.ahead = 0.0, land._flat(land.cave_axes[0])
    yield from _made(game, 200)
    yield "cave"
    land.nodes.clear()
    land.things.clear()
    for _ in range(60):  # (up to the wall)
        land.step(1 / 30, move=(0, 1))
    n, held["b"] = len(land.cave.dug), True
    for _ in range(240):
        game.frame_begin(1 / 30)
        land.mobs.clear()
    held.clear()
    yield
    game.to_dict()
    seen["cave"] = game.where(), len(land.cave.dug) > n, u.you.more["game"]["way"] == list(land.surface_way())
    seen["pieces"] = len(game.pic.walls[1])
    game._foot_events()
    land.come_up()
    land.go_to(land.put_flat(land.up, 0.0, -25.0))
    d, was = land.put_flat(land.up, 0.0, -12.0), 0
    low = land.high(d)
    while land.pit(d) == "dug":
        was += 1
    seen["pit"] = was, low - land.high(d)
    land.mobs.clear()
    m = land._beast(outland.Species("0:0:0", "Tessel", "strider", 3, 2.4, 0.1, 1, "warm", False),
                    land.put(land.up, 0.0, -3.0))
    u.you.pack["timber"] += 20
    while not land.pets:
        land.feed(m)
    game.view, land.pitch = "eyes", -0.4
    yield
    yield
    rows = [r[-1] for r in game.pic.outs if isinstance(r[-1], dict) and "cast" in r[-1]]
    seen["body"] = len(rows), game.pic.pv.shade is game.pic.view, game.pic.view.wide_at is not None
    seen["ride"] = land.near().name.split()[0]
    game._use(land.near())
    for _ in range(20):
        game.frame_begin(1 / 30)
    yield from _made(game, 400)
    yield "ride"
    seen["mount"] = land.mount is not None, land.riding
    land.get_off()
    game.open("Pack")
    yield
    yield
    game.shut()
    seen["off"] = land.riding, land.mount
    land.go_to(home)
    u.you.pack["ore"] = seen["ore"]
    yield


def test_voyage_ears():
    """A space game: voices come from who speaks, footsteps and engines from what makes them, and turn as you do."""
    import hearing
    from procibattle import deepspace as ds
    seen = {}

    def play(view, g):
        game = g["game"]
        yield
        with hearing.listen() as heard:
            yield from _set_out(g, "pilot")
            yield from _made(game)
            sc, s = game.sc, game.sc.ship
            game._leave()
            for _ in range(4):
                yield
            s.at, s.vel = sc.space.move(s.at, ds.mul(s.n, 30000.0)), (0.0, 0.0, 0.0)
            m = next(iter(sc.movers.values()), None)
            game.view = "cockpit"
            if m is None:
                raise AssertionError("nobody about")
            m.ship.at, m.ship.vel = sc.space.move(s.at, ds.mul(s.right, -90.0)), s.vel
            for _ in range(3):
                yield
            seen["hum"] = [h[0].spot for k, h in game.hums.on.items() if k == m.id]
            game.sound("explosion", 0.5, at=game.afar(ds.mul(s.ahead, 200.0)))
            seen["boom"] = heard[-1].name, heard[-1].spot
        yield
        with hearing.listen() as heard:
            yield from _set_out(g, "settler")
            yield from _made(game)
            land = game.land
            who = next((t for t in land.things.values() if t.kind == "folk"), None)
            seen["folk"] = who is not None
            if who is not None:
                m = land.mobs[who.more["mob"]]
                m.p = ds.add(land.p, land.right(), 3.0)
                game.view = "eyes"
                game.speak, game.radio.late = True, 60.0
                game._use(who)
                game.radio._pending["future"].result(60)         # (it's made on another thread)
                for _ in range(40):
                    m.p = ds.add(land.p, land.right(), 3.0)
                    yield
                    if any(h.name == "samples" and h.spot for h in heard):
                        break
                seen["voice"] = [h.spot for h in heard if h.name == "samples" and h.spot]      # (the rest: the radio)
                n = len(heard)
                for i in range(60):
                    m.p, m.speed = ds.add(ds.add(land.p, land.right(), -3.0), land.aim(), i * 0.08), 2.0
                    game.tread.camera = game.ear()
                    game._treads()
                seen["steps"] = [h.spot for h in heard[n:] if h.name.startswith("footstep")]
            game.stop_sounds()
        yield "ears"
    _pictures(VOYAGE, play, "voyage", 4000, size=(480, 270))
    at = seen["hum"][0] if seen["hum"] else (0, 0, 0)
    check("a ship beside you is heard there", at[0] > 60 and abs(at[2]) < 40, seen["hum"])
    check("what's ahead is ahead", seen["boom"][0] == "explosion" and seen["boom"][1][2] < -150, seen["boom"])
    check("somebody was there to talk to", seen["folk"])
    v = seen.get("voice") or [(0, 0, 0)]
    check("they speak from where they stand", v[0] is not None and 1.5 < v[0][0] < 4.5, v)
    n = seen.get("steps", ())
    check("steps on the left", len(n) >= 2 and all(p[0] < -1.0 for p in n), n)


def test_voyage_takeoff():
    """Off a town's pad: she winds up, rises, folds her legs and hangs there, with no darkness and no jump; and down."""
    from procibattle import deepspace as ds
    seen = {}

    def play(view, g):
        game = g["game"]
        yield from _set_out(g, "settler")
        yield from _made(game)
        game._board()
        game.view, sc, s = "chase", game.sc, game.sc.ship
        for _ in range(20):
            yield

        def fly(until, name="", at=(), stop=400):
            """[(how high, how far the eye is from where it was, how dark it is, her legs)]"""
            path, todo, eye = [], list(at), seen.pop("eye", None)
            for i in range(stop):
                game.frame_begin(1 / 30)                 # (most of it isn't drawn)
                game.eye()
                if i % 20 == 19:
                    yield
                e = s.body.inside(ds.sub(game.eye_at, s.body.at))
                path.append((s.height - game.under() - game._tall(), ds.size(ds.sub(e, eye or e)),
                             max(game.black, game.fade), game.pic.legs, len(game.pic.dirt.a)))
                eye = e
                if todo and path[-1][0] >= todo[0]:
                    yield
                    yield f"{name}_{todo.pop(0)}.png"
                    eye = None
                if until():
                    break
            seen["eye"] = eye
            return path

        where = game._pad(game.land, game.u.places[game.u.you.place])
        seen["stands"] = s.landed and game.parked, game.pic.legs
        game.free = [0.9, 0.0]                           # (from her side)
        game.ctl.tapped.add("space")
        yield
        up = yield from fly(lambda: sc.rising is None and not game.parked, "up", (0.0, 3.0, 12.0))
        seen["up"] = [round(f(p[i] for p in up), 2) for i, f in ((0, max), (1, max), (2, max), (3, min), (4, max))]
        seen["hangs"] = round(s.speed, 2), game.mode, game.parked, sc.ship.landed
        yield from fly(lambda: False, stop=40)
        seen["stays"] = s.height - game.under() > up[-1][0] - 2, game.pic.legs, game.u.you.place
        yield "aloft.png"
        here = s.body.outside(where)
        s.at, s.vel = s.body.above(here, s.height), (0.0, 0.0, 0.0)
        down = []
        for _ in range(900):                             # and by hand, down again
            s.vel = ds.mul(s.n, -max(1.5, min(9.0, (s.height - game.under() - game._tall()) * 0.5)))
            down += yield from fly(lambda: True, stop=1)
            if len(down) % 20 == 0:
                yield
            if down[-1][0] < 5.0 and "near" not in seen:
                seen["near"] = len(down)
                yield "down.png"
            if game.parked:
                break
        seen["down"] = game.parked, s.landed, max(p[2] for p in down), game.pic.legs, \
            round(max(p[1] for p in down), 2), max(p[4] for p in down)
        game.view = "cockpit"                            # from her seat, and taken before she's done
        for _ in range(10):
            yield
        game.ctl.tapped.add("space")
        yield
        r = sc.rising
        yield from fly(lambda: r.up > r.clear * 0.5)
        yield "seat.png"
        down_ = game.ctl.down
        game.ctl.down = lambda *k: "w" in k or down_(*k)
        seen["early"] = sc.rising is r
        path = yield from fly(lambda: sc.rising is None)
        seen["taken"] = round(r.up / r.top, 2), round(r.clear / r.top, 2), path[-1][2]
        yield from fly(lambda: False, stop=60)
        game.ctl.down = down_
        seen["away"] = ds.dot(s.vel, s.ahead) > 15, s.height - game.under() > r.clear

    _pictures(VOYAGE, play, "takeoff", 6000, size=(640, 360))
    check("take-off: she stands on her legs", seen["stands"] == (True, 1.0), seen)
    high, jump, dark, legs, dust = seen["up"]
    check("take-off: up, with no darkness and no jump", high > 12 and jump < 2.5 and dark == 0.0, seen)
    check("take-off: her legs go in, and the ground smokes", legs < 0.05 and dust > 30, seen)
    check("take-off: she hangs there, yours", seen["hangs"][0] < 1.0 and seen["hangs"][1:] == ("fly", False, False) and
          seen["stays"][0] and seen["stays"][1] == 0.0, seen)
    check("take-off: and down again, on her legs", seen["down"][:4] == (True, True, 0.0, 1.0) and
          seen["down"][4] < 2.5 and seen["down"][5] > 30, seen)
    check("take-off: had sooner by whoever asks, once she's clear", seen["early"] and
          seen["taken"][1] <= seen["taken"][0] < 0.8 and seen["taken"][2] == 0.0 and all(seen["away"]), seen)


def test_voyage_headset_takeoff():
    """Off the ground from her seat, in a headset: the lever's pushed ahead and held, she rises, and then flies ahead."""
    from andopy_gui import vr
    from andopy_gui.maker import cosmos_helm as H
    from procibattle import deepspace as ds
    seen, F = {}, H.FLIP[:3, :3]

    def play(view, g):
        head = vr.Pretend(size=(320, 320))
        kept, keeps = dict(vr.settings()), vr.keep
        vr.keep = lambda **what: vr.settings().update(what)
        vr.settings().update(inside=True, helm=True, swapped=False)
        vr.start(view, head, samples=1)
        game = g["game"]
        helm = game.helm

        def at(p):
            head.grip[0] = head.aim[0] = vr.Pose(F @ np.asarray(p, float), vr.turned(0.0, 0.0))

        try:
            yield from _set_out(g, "settler")
            yield from _made(game)
            game._board()
            game.view, sc, s = "cockpit", game.sc, game.sc.ship
            yield from _until(lambda: helm.fly and game.fade == 0.0, 5)     # (the game itself has faded in)
            yield
            lever = helm.grips()["throttle", 0][:3, 3]
            at(lever)
            yield
            yield
            head.squeeze[0] = 1.0
            yield
            yield
            seen["sits"] = helm.fly, s.landed, helm.held[0] is not None
            at(lever + (0.0, -0.01, 0.11))
            yield from _until(lambda: not game.parked, 5)
            r, dark, steps, was = sc.rising, 0.0, [], s.height
            seen["rises"] = r is not None
            for i in range(600):
                if sc.rising is None:
                    break
                game.frame_begin(1 / 30)
                dark, was = max(dark, game.black, game.fade), steps.append(s.height - was) or s.height
                if i % 30 == 29:
                    yield
            seen["hers"] = round(r.up / r.top, 2), round(max(steps), 2), dark
            yield "headset_takeoff"
            for i in range(60):
                game.frame_begin(1 / 30)
            yield
            seen["away"] = helm.lever > 0.25, ds.dot(s.vel, s.ahead) > 15, s.height - game.under() > r.clear
        finally:
            vr.keep = keeps
            vr.settings().clear()
            vr.settings().update(kept)
            vr.stop(view)

    _pictures(VOYAGE, play, "voyage", 6000, size=(480, 270))
    check("headset, taking off: in her seat on the ground, a hand on the lever", seen["sits"] == (True, True, True), seen)
    check("headset, taking off: she rises, with no darkness and no jump", seen["rises"] and seen["hers"][2] == 0.0 and
          0.4 < seen["hers"][0] < 0.9 and seen["hers"][1] < 1.0, seen)
    check("headset, taking off: and flies ahead, the lever still held", all(seen["away"]), seen)


def test_voyage_digging():
    """A planet dug into: a canyon, a pit, a tunnel into a hill, a base in a hall of it, and out again; all of it kept."""
    import json
    seen = {}

    def play(view, g):
        from procibattle import deepspace as ds, universe, worldground
        game = g["game"]
        yield
        yield from _set_out(g, "settler")
        yield from _made(game)
        land, u = game.land, game.u

        def wait(n):
            for _ in range(n):
                land.mobs.clear()
                yield

        def faces(way, pitch=0.0):
            land.ahead, land.pitch = land._flat(way), pitch

        ground, rng = land.ground, np.random.default_rng(3)
        sun = np.array(game.pic.pv.body.inside(tuple(map(float, game.pic.look.sun))))
        d = rng.normal(size=(200000, 3))                         # a canyon, if there is one by day
        d /= np.linalg.norm(d, axis=1)[:, None]
        d = d[(d @ sun > 0.35) & (d @ sun < 0.8)]
        k = int(np.argmax(ground.canyon(d) * (ground.elevation(d) > 30)))
        seen["canyon"] = round(float(ground.canyon(d[k:k + 1])[0]), 2)
        x = np.arange(-3000.0, 3000.0, 20.0)
        edge = ground.along(d[k], x, 0 * x)
        h = ground.elevation(edge)
        rim = np.nonzero(h > h[150] + 0.8 * (h.max() - h[150]))[0]
        i = int(rim[np.argmin(np.abs(rim - 150))])
        land.go_to(tuple(edge[i]))
        faces(ds.sub(tuple(edge[150]), tuple(edge[i])), -0.45)
        game.view = "chase"
        yield from _made(game, 500)
        yield "canyon.png"
        at = ground.along(np.array(land.up), rng.uniform(-9000, 9000, 4000), rng.uniform(-9000, 9000, 4000))
        rise = ground.elevation(ground.along(at, 0 * at[:, 0] + 70.0, 0 * at[:, 0])) - ground.elevation(at)
        rise = np.where((rise < 75) & (ground.elevation(at) > 20), rise, -1)
        land.go_to(tuple(at[int(np.argmax(rise))]))              # the foot of a hill
        seen["hill"] = round(float(rise.max()))
        land.things.clear()
        land.nodes.clear()
        east = tuple(worldground.east(np.array(land.up)))
        faces(east)
        yield from _made(game, 500)
        yield from wait(20)
        start, way = land.p, land.ahead
        for n in range(60):                                      # a tunnel into it
            land.bite(ds.add(ds.add(start, land.up, 1.3), way, 0.9 * n))
            if n % 4 == 0:
                yield
        yield from wait(40)
        land.p = ds.add(start, way, -9.0)
        yield from wait(20)
        faces(way, 0.05)
        yield from _made(game, 300)
        yield "mouth.png"
        land.p = ds.add(ds.add(start, way, 22.0), land.up, 0.4)
        yield from wait(50)
        faces(way)
        yield "tunnel.png"
        seen["in"] = round(game.roofed, 2), land.covered(), land.on
        faces(ds.mul(way, -1.0))
        game.view = "eyes"
        yield from wait(10)
        yield "out.png"
        land.p = ds.add(ds.add(start, way, 48.0), land.up, 0.4)
        yield from wait(50)
        faces(way)
        u.you.pack.update(stone=300, timber=200, metal=100)
        game._plan()
        b = land.base_near(60.0)
        seen["base"] = game.building, b is not None and b.get("under")
        yield from wait(30)
        seen["may"] = game._may_cut(), land.covered()
        game.building = None
        land.p = ds.add(land.p, land.right(), 9.0)
        faces(land.right())
        yield from wait(5)
        seen["room"] = game.cut_room("room")
        land.p = ds.add(land.p, land.ahead, -16.0)
        yield from wait(60)
        if b is not None:
            seen["built"] = [land.build(b, dict(kind=q, x=x, y=0, z=z, r=0)) for q, x, z in (
                ("floor", 0, 0), ("floor", 1, 0), ("crate", 1, 0), ("lamp", 0, 0))]
        game.view = "chase"
        yield from _made(game, 300)
        yield "hall.png"
        game.open("Bases")
        yield from wait(8)
        yield "page.png"
        game.shut()
        land.p = ds.add(start, way, -30.0)
        land.up = ds.unit(land.p)
        land.go_to(land.up)
        yield from wait(20)
        for n in range(6):
            land.bite(ds.add(ds.add(land.p, land.ahead, 5.0), land.up, 0.3 - 0.8 * n))
        faces(land.ahead, -0.6)
        yield from wait(40)
        yield "pit.png"
        seen["rows"] = len(land.dug())
        seen["ores"] = sorted({n.kind for n in land.nodes.values()})
        d = json.loads(json.dumps(game.to_dict()))
        yield from _set_out(g, None, universe.Universe.from_dict(d))
        yield from _made(game, 300)
        yield from wait(10)
        seen["again"] = len(game.land.dug()), len(game.pic.pv.holes), [q.get("under") for q in game.land.bases()]
        yield "again.png"

    _pictures(VOYAGE, play, "voyage_dig", 9000, size=(960, 540))
    check("digging: there's a canyon to be found", seen["canyon"] > 0.7, seen)
    check("digging: you walk about in the tunnel, and it's dark", seen["in"][0] > 0.6 and seen["in"][1:] == (True, True),
          seen)
    check("digging: a base under the rock, with more rooms", seen["base"][1] and seen["may"] == (True, True) and
          seen["room"], seen)
    check("digging: and things built in it", seen["built"][:2] == ["", ""], seen)
    check("digging: it's all there again", seen["again"][0] == seen["rows"] and seen["again"][1] >= 1 and
          seen["again"][2] == [True], seen)


def test_voyage_on_the_ground():
    """A space game: a settler cuts ore, builds, saves and comes back to it, flies up and lands by itself."""
    import json

    from andopy_gui import posture
    from andopy_gui.maker import cosmos_game
    from procibattle import deepspace as ds, universe
    seen, held = {}, {}

    def play(view, g):
        game = g["game"]
        yield
        yield from _set_out(g, "settler")
        yield from _made(game)
        game._shoots = lambda name, *keys: name in held
        land, u = game.land, game.u
        seen["start"] = game.mode, game.tale.stage(u)["title"]
        yield "town"

        def crouches():                                          # Ctrl: how much lower the eye, and what the rules know
            what, game.view = land if game.mode == "foot" else game.deck, "eyes"
            for down in (False, True, False):
                (g["ctl"].held.add if down else g["ctl"].held.discard)("control_l")
                for _ in range(20):
                    game.frame_begin(1 / 30)
                kept, eye, up = view._ducking, *(np.array(v, float) for v in game.eye()[::2][:2])
                view._ducking = None                             # (and where it'd be, standing there)
                off, view._ducking = round(float((np.array(game.eye()[0], float) - eye) @ up), 1), kept
                yield off, round(what.low, 1), game.pace
        seen["crouch"] = list(crouches())
        ctl, x = g["ctl"], game.btn["j"].rect()                  # a tap of the button; and the right stick, pressed
        ctl.set_mode("touch", save_it=False)
        for how in ("down", "up", "down", "up"):
            harness.touch(view, how, (x[0] + x[2]) / 2, (x[1] + x[3]) / 2, 7)
            for _ in range(15):
                yield
            if how == "up":
                seen.setdefault("button", []).append(posture.crouched(view))
                if len(seen["button"]) == 1:
                    yield "crouched.png"
        ctl.set_mode("mouse", save_it=False)
        seen["pad"] = cosmos_game.PADS["foot"]["rs"]
        house = next(t for t in land.things.values() if t.kind == "door")
        was = land.p                                             # up to it on your own feet, first
        land.p = land._outside(house.p, 0.6)
        land.ahead = land._flat(ds.sub(house.p, ds.add(land.p, land._flat(ds.sub(house.p, land.p)), -1.0)))
        for _ in range(3):
            game.frame_begin(1 / 30)
        seen["door"] = getattr(game.near, "kind", game.near), game.near is not None and game.near.more.get("building")
        yield
        land.p = was
        game._indoors(house)
        yield from _made(game, 200)
        seen["indoors"] = game.mode
        seen["crouch in"] = list(crouches())
        yield "indoors"
        game._outdoors()
        e = ds.unit((land.up[2], 0.0, -land.up[0]))
        land.go_to(ds.unit(ds.add(land.up, e, 700.0 / land.R)))
        yield from _made(game, 300)
        rock = min((n for n in land.nodes.values() if n.kind == "ore"), key=lambda n: ds.size(ds.sub(n.p, land.p)))
        way = land._flat(ds.sub(rock.p, land.p))
        land.p = ds.add(rock.p, way, -4.0)
        land.ahead, land.pitch = way, -0.15
        for i in range(260):
            held["b"] = True
            game.frame_begin(1 / 30)
            if i == 40:
                yield "ore"
        held.clear()
        seen["ore"] = u.you.pack.get("ore", 0)
        u.you.pack.update(stone=200, timber=100)
        for _ in range(12):
            game.building = None
            game._plan()
            if game.building:
                break
            land.go_to(ds.unit(ds.add(land.up, e, 150.0 / land.R)))
        b = land.base_near(60.0)
        why = [land.build(b, dict(kind="floor", x=x, y=0, z=z, r=0)) for x in range(2) for z in range(2)]
        why += [land.build(b, dict(kind="wall", x=0, y=0, z=0, r=2)),
                land.build(b, dict(kind="crate", x=1, y=0, z=1, r=0))]
        seen["built"] = why, len(b["pieces"])
        land.pitch = -0.4
        yield from _made(game, 300)
        yield "base"
        seen["ground"] = game.pic.pv.ground is land.ground, game.pic.pv.ready
        yield from _under_ground(game, land, held, seen)
        d = json.loads(json.dumps(game.to_dict()))
        yield from _set_out(g, None, universe.Universe.from_dict(d))
        bases = game.land.bases()
        seen["again"] = game.mode, len(bases), len(bases[0]["pieces"]), game.u.you.pack.get("ore", 0)
        g["ctl"].set_mode("touch", False)
        yield
        yield "touch"
        g["ctl"].set_mode("mouse", False)
        u, sc, s = game.u, game.sc, game.sc.ship
        town = next(p for p in u.spots() if p.kind == "town" and not u.hostile("you", p.owner))
        game._board()
        game._leave()
        yield
        body = sc.space.bodies[town.body + 1]
        n, h = body.up(town.at)
        s.at, s.vel = body.above(n, h + 500.0), (0.0, 0.0, 0.0)
        s.sense()
        game.set_course(("place", town.id))
        yield
        game.go_there()
        for i in range(6000):
            game.frame_begin(1 / 30)
            if game.parked:
                break
            if i % 200 == 0:
                yield
        seen["landed"] = game.parked, u.you.place == town.id, sc.hull
        yield
        yield "landed"
    _pictures(VOYAGE, play, "voyage", 6000, size=(640, 360))
    check("ground: a button crouches and gets up again, and the right stick does on a gamepad",
          seen.get("button") == [True, False] and seen["pad"] == ("z", "Crouch"), (seen.get("button"), seen.get("pad")))
    for name in ("crouch", "crouch in"):
        check(f"on the ground: {name}, by a key", seen.get(name) == [(0.0, 0.0, 1.0), (0.7, 0.7, 0.5),
                                                                          (0.0, 0.0, 1.0)], seen)
    check("voyage: a settler starts on foot, with a job", seen["start"] == ("foot", "Rocks"), seen["start"])
    check("voyage: a door in reach", seen["door"][0] == "door" and seen["door"][1], seen["door"])
    check("voyage: in at a door", seen["indoors"] == "deck", seen["indoors"])
    check("voyage: ore's cut", seen["ore"] >= 4, seen["ore"])
    check("voyage: a base is built", not any(seen["built"][0]) and seen["built"][1] == 6, seen["built"])
    check("voyage: and the ground under it made anew", seen["ground"][0] and seen["ground"][1] > 0.95,
          seen["ground"])
    check("voyage: down into a cave", seen["mouth"] == "mouth" and seen["pieces"] > 1 and all(seen["cave"]),
          (seen["mouth"], seen["pieces"], seen["cave"]))
    check("voyage: your own arms, legs and shadow", seen["body"] == (1, True, True), seen["body"])
    check("voyage: a pit, and a way down", seen["pit"][0] >= 8 and seen["pit"][1] > 4.5, seen["pit"])
    check("voyage: a creature of one's own, ridden", seen["ride"] == "ride" and seen["mount"] == (True, True) and
          seen["off"] == (False, None), (seen["ride"], seen["mount"], seen["off"]))
    check("voyage: saved, and back in it", seen["again"] == ("foot", 1, 6, seen["ore"]), seen)
    check("voyage: she lands by herself, unhurt", seen["landed"] == (True, True, 1.0), seen["landed"])
    for name in ("town", "indoors", "ore", "base", "cave", "ride", "touch", "landed"):
        a = pngio.read_png(_voyage(name))[:, :, :3].astype(float)
        check(f"voyage: {name} drawn", a.std() > 6.0, a.std())


def test_voyage_sea():
    """A space game: the sea stays there however near you come, the camera's kept out of it and out of the ground, and
    a ship can go in, down to the bottom, and out again."""
    seen = {}

    def play(view, g):
        from procibattle import deepspace as ds, outland
        game = g["game"]
        yield
        yield from _set_out(g, "pilot")
        u, sc, s = game.u, game.sc, game.sc.ship
        if game.parked:
            game._leave()
        sc.near, sc.trouble = [], 1e9
        i, land = next((i, k) for i, k in ((i, outland.make_ground(u, u.you.system, i)) for i, p in
                                           sorted(game.pic.planets.items()) if not p.gas) if k.sea and
                       k.liquid != "lava")
        b, r = sc.space.bodies[i + 1], np.random.default_rng(1)
        d = r.normal(size=(3000, 3))
        d /= np.linalg.norm(d, axis=1)[:, None]
        high, sun = land.height(d), ds.unit(ds.sub(sc.space.bodies[0].at, b.at))
        day = [k for k in range(3000) if ds.dot(b.outside(tuple(d[k])), sun) > 0.5]

        def over(want):
            return tuple(map(float, d[min(day, key=lambda k: abs(high[k] - want))]))

        def put(way, up, pitch=-0.35, down=0.0):
            s.at, s.landed, s.stride = b.above(b.outside(way), up), False, 0.0
            s.sense()
            s.vel = ds.mul(s.n, -down)
            s.q = ds.facing(ds.add(ds.unit(ds.cross(s.n, (0.3, 1.0, 0.2))), s.n, pitch), s.n)

        def camera():
            n, h = b.up(sc.space.move(s.at, game.pic.E))
            return h, h - game.land.high(b.inside(n))

        deep, dry = over(-700.0), over(120.0)
        for name, up in (("high", 90.0), ("low", 14.0)):
            for k in range(200):
                put(deep, up)
                game.frame_begin(1 / 60)
                yield
                if k > 4 and game.pic.pv is not None and game.pic.pv.ready > 0.98:
                    break
                time.sleep(0.02)
            put(deep, up)
            yield f"sea_{name}"
            pv = game.pic.pv  # (every patch of it that comes near is drawn with what's near)
            some, off, far = pv.there
            seen[name] = all(np.linalg.norm(p.origin / np.linalg.norm(p.origin) * land.R - p.origin) <= a
                             for p, a in zip(some, far) if p.sea is not None)
        eyes = []
        for pitch in (0.0, 0.5, 1.2, -0.6):  # the nose up: the camera's low behind her
            put(deep, 3.0, pitch)
            game.frame_begin(1 / 60)
            yield
            eyes.append(camera()[0] > 0.9)
            put(dry, float(land.height(np.array([dry]))[0]) + 5.0, pitch)
            game.frame_begin(1 / 60)
            yield
            eyes.append(camera()[1] > 1.0)
        seen["camera"] = eyes
        sc.shield = sc.hull = 1.0
        put(deep, 60.0, -0.9, 170.0)
        for _ in range(60):
            game.frame_begin(1 / 30)
        yield "sea_under"
        seen["in"] = s.deep > 5, sc.shield < 0.95, sc.hull > 0.9, s.speed < 55, camera()[0] < 0
        floor = float(land.height(np.array([deep]))[0])
        put(deep, floor + game._tall() + 1.0, 0.0, 2.0)
        for _ in range(120):
            s.vel = ds.mul(s.n, -2.0)
            game.frame_begin(1 / 30)
            if game.parked:
                break
        yield
        yield "sea_floor"
        seen["bed"] = game.parked, s.height < floor + 40, game.sea_over() > 600, bool(u.you.more.get("ship_deep"))
        game.save()
        game._leave()
        put(deep, -25.0, 1.5, -30.0)
        s.sense()
        for _ in range(90):
            s.vel = ds.mul(s.n, 30.0)
            game.frame_begin(1 / 30)
        yield
        seen["out"] = s.height > 5, not s.deep, "ship_deep" not in u.you.more
    _pictures(VOYAGE, play, "voyage", 6000, size=(480, 270))
    check("voyage: the sea's there, near and far", seen["high"] and seen["low"], seen)
    check("voyage: the camera's out of the water and the ground", all(seen["camera"]), seen["camera"])
    check("voyage: into the sea, hurt but whole", all(seen["in"]), seen["in"])
    check("voyage: she stands on the bottom", all(seen["bed"]), seen["bed"])
    check("voyage: and comes out again", all(seen["out"]), seen["out"])
    for name in ("sea_high", "sea_low"):
        a = pngio.read_png(_voyage(name))[150:180, 40:440, :3].astype(float)
        check(f"voyage: {name} is water, not sand", a[..., 2].mean() > a[..., 0].mean() + 25, a.mean((0, 1)))


def test_voyage_mechs():
    """A space game: a drop from orbit in a heavy mech, both views of it, shots, blows and what's built."""
    seen, held = {}, set()

    def play(view, g):
        game = g["game"]
        yield
        yield from _set_out(g, "pilot")
        yield from _made(game)
        u, sc, s = game.u, game.sc, game.sc.ship
        u.ship.kind = "cruiser"
        sc.new_ship()
        if game.parked:
            game._leave()
        town = next(p for p in u.spots() if p.kind == "town")
        b = sc.space.bodies[town.body + 1]
        s.at, s.vel = b.above(b.outside(town.way), 9.0e4), (0.0, 0.0, 0.0)
        s.sense()
        game.course = ("place", town.id)
        q, w = u.new_mech("heavy", "league"), u.new_mech("builder", "engine")
        seen["stowed"] = u.stow_mech(q, u.ship), u.stow_mech(w, u.ship)
        yield
        game.open("Mechs")
        yield
        yield "mech_page"
        game.shut()
        game.go_down(q)
        land = game.land
        game._shoots = lambda name, *keys: name in held
        for _ in range(1200):
            game.frame_begin(1 / 30)
            if not land.dropping:
                break
        seen["down"] = game.mode, land.mech is q, land.on, q["health"]
        for look in ("eyes", "chase"):
            game.view = look
            yield from _made(game, 300)
            yield f"mech_{look}"
        shots = []
        held.update("ab")
        for i in range(60):
            n = len(land.shells)
            game.frame_begin(1 / 30)
            shots.append(len(land.shells) > n)
            if i == 30:
                yield "mech_fires"
        held.clear()
        seen["shots"] = any(shots), land.blow()
        yield
        seen["called"] = land.call_fire(land.put_flat(land.up, 0.0, 150.0)) == "", len(land.coming)
        game.fetch_up()
        seen["up"] = game.mode, q["ship"] == u.ship.id
        game.go_down(w)
        land = game.land
        u.you.pack.update(stone=99, metal=99, circuit=20)
        yield
        seen["raised"] = land.mech is w, land.raise_work("tower")
        for _ in range(1300):
            game.frame_begin(1 / 30)
            if land.works[-1]["done"] >= 1:
                break
        yield from _made(game, 300)
        yield "mech_works"
        seen["works"] = land.works[-1]["done"]
    _pictures(VOYAGE, play, "voyage", 6000, size=(640, 360))
    check("voyage: mechs go aboard", seen["stowed"] == (True, True), seen["stowed"])
    check("voyage: dropped from orbit, on its feet", seen["down"] == ("foot", True, True, 1.0), seen["down"])
    check("voyage: a mech fires and strikes", seen["shots"] == (True, True), seen["shots"])
    check("voyage: your ship fires from orbit", seen["called"][0] and seen["called"][1] > 3, seen["called"])
    check("voyage: fetched up again", seen["up"] == ("fly", True), seen["up"])
    check("voyage: a builder puts up a tower", seen["raised"] == (True, "") and seen["works"] >= 1, seen)
    for name in ("page", "eyes", "chase", "fires", "works"):
        a = pngio.read_png(_voyage(f"mech_{name}"))[:, :, :3].astype(float)
        check(f"voyage: mech {name} drawn", a.std() > 6.0, a.std())


def test_voyage_giants():
    """A space game: a colossus out of its bearer's arms and down on a planet, and a Chimera that's a ship as
    well as a mech."""
    seen, held = {}, set()

    def play(view, g):
        from procibattle import deepspace as ds, genome
        game = g["game"]
        yield
        yield from _set_out(g, "pilot")
        yield from _made(game)
        u, sc = game.u, game.sc
        game._shoots = lambda name, *keys: name in held
        game._leave()
        host, a = u._craft("bearer", "league", "Long Arm"), u._craft("colossus", "grown", "Old Oak")
        seen["stowed"] = u.stow(a, host)
        town = next(p for p in u.spots() if p.kind == "town")
        b = sc.space.bodies[town.body + 1]
        up = ds.unit(ds.add(b.outside(town.way), (0.02, 0.01, 0.0)))
        for c in (host, a):
            c.system, c.place = u.you.system, ""
        u.you.ship, u.you.place = host.id, ""
        sc.enter(u.you.system, at=b.above(up, 1.5e5), ahead=ds.unit(ds.cross(up, (0.0, 1.0, 0.1))))
        game._moved()
        game.parked, game.mode, game.view = False, "fly", "chase"
        yield from _made(game, 600)
        yield "giant_bearer"
        seen["may"] = game.droppable() == [a]
        seen["taken"] = game.switch_to(a), u.ship is a
        sc.movers = {i: m for i, m in sc.movers.items() if m.craft == host.id}
        yield from _made(game, 600)
        yield "giant_colossus"
        foe = sc._mover("cruiser", "reavers", ds.add(sc.ship.at, ds.mul(sc.ship.ahead, 190.0)),
                        ds.cross(sc.ship.ahead, sc.ship.top), "Prey")
        foe.mode, was = "hold", (foe.hull, foe.shield)
        held.add("a")
        for _ in range(60):
            game.frame_begin(1 / 30)
        held.clear()
        seen["fist"] = (foe.hull, foe.shield) != was
        sc.movers.pop(foe.id, None)
        seen["fell"] = game.let_fall(a), game.mode, u.ship is host
        land = game.land
        for _ in range(1500):
            game.frame_begin(1 / 30)
            if not land.dropping:
                break
        q = land.mech
        seen["hole"] = len(land._craters()), q is not None and 300 < q["ends"] - u.time < 1210
        game.view = "chase"
        yield from _made(game, 300)
        yield "giant_down"
        q["ends"] = u.time
        for _ in range(3):
            game.frame_begin(1 / 30)
        seen["broken"] = land.mech is None and not u.mechs
        yield
        # the one that's a ship too
        c = u._craft("chimera", "engine", "Chimera")
        c.system = u.you.system
        u.you.more.pop("orbit", None)
        way = tuple(map(float, land.put_flat(land.up, 400.0, 0.0)))
        u.you.ship = c.id
        sc.enter(u.you.system, at=b.above(up, 1.5e5))
        u.you.more["ship_way"] = [u.you.system, town.body, *way]
        sc.set_down(town.body, way, max(land.high(way), 0.0), game._tall())
        game._board()
        game._moved()
        game._park()
        yield from _made(game, 1500)
        seen["still"] = game.pic.pv.ready, game.pic.pv.body is sc.ship.body
        yield "giant_parked"
        seen["feet"] = abs(sc.ship.height - game.under() - 54.5) < 1.0
        game._walk_on()
        land = game.land
        seen["walks"] = game.mode, land.mech and land.mech["kind"], land.arm_in()
        held.add("b")
        for _ in range(6):
            game.frame_begin(1 / 30)
        held.clear()
        seen["arm"] = land.arm_in()
        yield from _made(game, 1500)
        yield "giant_walks"
        kept = game.to_dict()
        seen["kept"] = kept["you"]["ship"] == c.id if "you" in kept else True
        for _ in range(900):
            land.step(1 / 30, jump=True)
            game.frame_begin(1 / 30)
            if game.mode == "fly":
                break
        seen["flies"] = game.mode, u.ship is c, not [q for q in u.mechs if q["kind"] == "giant"]
        yield "giant_flies"
        c.hull = 0.0
        seen["lives"] = genome.is_ship("chimera") and u.craft(c.id) is c
    _pictures(VOYAGE, play, "voyage", 6000, size=(640, 360))
    check("voyage: a colossus in its bearer's arms", seen["stowed"] and seen["may"], seen)
    check("voyage: into the colossus, and it punches", seen["taken"] == (True, True) and seen["fist"], seen)
    check("voyage: a colossus falls, and leaves a hole", seen["fell"] == (True, "foot", True) and
          seen["hole"] == (1, True), seen)
    check("voyage: and gives way in time", seen["broken"], seen)
    check("voyage: the ground stays put under another ship of yours", seen["still"][0] > 0.97 and
          seen["still"][1], seen["still"])
    check("voyage: the Chimera stands on its feet, and walks", seen["feet"] and
          seen["walks"][:2] == ("foot", "giant"), seen)
    check("voyage: her arm's a cannon, once a minute", seen["arm"] > 55, seen["arm"])
    check("voyage: she takes off again", seen["flies"] == ("fly", True, True), seen["flies"])
    for name in ("bearer", "colossus", "down", "parked", "walks", "flies"):
        a = pngio.read_png(_voyage(f"giant_{name}"))[:, :, :3].astype(float)
        check(f"voyage: giant {name} drawn", a.std() > 6.0, a.std())


def test_voyage_genome_ships():
    """A space game: a ship of Genome Corp's found adrift and taken, a suit round a fighter, and a frigate of
    theirs with four small ships outside."""
    seen, held = {}, set()

    def play(view, g):
        from procibattle import deepspace as ds, genomeships, outland
        game = g["game"]
        yield
        yield from _set_out(g, "pilot")
        yield from _made(game)
        u, sc = game.u, game.sc
        game._shoots = lambda name, *keys: name in held
        game._leave()
        # one of the two is a fighter, for now, and all there's to tell of it is told
        q = u._strays()[0]
        q[0] = "fighter!genome"
        for _ in range(4):
            u._tell_stray(0)
        kind, system, _, at, i = u.strays()[0]
        game.open("Mechs")
        yield
        yield "genome_told"
        game.shut()
        mine = u._craft("fighter", "league", "Wasp")
        u.you.system = u.ship.system = mine.system = system
        u.you.place = u.ship.place = mine.place = ""
        sc.enter(system, at=ds.add(at, (0.0, 40.0, -170.0)), ahead=(0.0, -0.2, 1.0))
        game.pic.arrive(sc)
        game._moved()
        game.parked, game.mode, game.view = False, "fly", "chase"
        game.frame_begin(1 / 30)
        for _ in range(20):
            sc.trouble = 1.0e9
            game.frame_begin(1 / 30)
        seen["guards"] = len([m for m in sc.movers.values() if m.name == "Warden"])
        sc.movers = {k: m for k, m in sc.movers.items() if m.kind == kind}
        m = next(iter(sc.movers.values()))
        seen["there"] = m.empty > 0
        yield from _made(game, 900)
        yield "genome_adrift"
        did, game.did = game.did, lambda what, n=None: (seen.setdefault("did", []).append(what), did(what, n))
        c = sc.claim(m, anywhere=True)
        seen["claimed"] = c.kind == kind, len(u.strays())
        yield
        game.did = did
        # into it, and its arms round a fighter
        seen["held"] = u.stow(mine, c), bool(game.go_over(c)), u.ship is c and u.rider(c) is mine
        sc.movers.clear()
        yield from _made(game, 900)
        seen["spec"] = sc.ship.spec["shield"] > 1.1 * genomeships.spec(kind)["shield"]
        foe = sc._mover("corvette", "reavers", ds.add(sc.ship.at, ds.mul(sc.ship.ahead, 260.0)),
                        ds.cross(sc.ship.ahead, sc.ship.top), "Prey")
        foe.mode, foe.shield, sc.target = "hold", 1.0e6, foe.id
        held.add("a")
        yield
        yield
        yield "genome_suit"
        held.clear()
        seen["hurt"] = foe.shield < 1.0e6
        sc.movers.clear()
        big = u._craft("frigate!genome", genomeships.STYLE, "Nucleus")
        some = [u._craft(k, s, k) for k, s in
                (("fighter", "grown"), ("interceptor", "cut"), ("scout", "aumbrel"), ("bomber", "league"))]
        seen["four"] = [u.stow(o, big) for o in some], u.clamped_on(big) == some
        big.system, u.you.ship = system, big.id
        sc.enter(system, at=sc.ship.at, ahead=(0.3, 0.0, 1.0))
        game._moved()
        sc.movers.clear()
        yield from _made(game, 1500)
        yield "genome_frigate"
        game.view = "cockpit"
        yield from _made(game, 900)
        yield "genome_bridge"
        # the car: down on a planet, and driven
        t = next(p for p in u.places.values() if p.kind == "town")
        car = u.claim(genomeships.CAR, genomeships.STYLE)
        u.you.system = car.system = t.system
        u.you.ship, u.you.place, car.place = car.id, "", ""
        land = outland.Outland(u, t.body, t.way)
        way = land.put_flat(t.way, 500.0, 300.0)
        sc.enter(t.system)
        b = sc.space.bodies[t.body + 1]
        sc.enter(t.system, at=b.above(b.outside(way), 5000.0))
        game.pic.arrive(sc)
        sc.set_down(t.body, way, land.high(way), game._tall())
        u.you.more["ship_way"] = [t.system, t.body, *map(float, way)]
        game._moved()
        game.parked, game.mode, game.view = True, "fly", "chase"
        yield from _made(game, 1500)
        seen["words"] = "drive" in game._ahead_words()
        game._great_ones(0.1, 1.0)
        for _ in range(60):
            yield
            if game.mode == "foot":
                break
        L = game.land
        seen["car"] = L.mech["kind"], game.can_mech("strike"), game.can_mech("jets")
        game._moves = lambda: (0.0, 1.0)
        for _ in range(60):
            game.frame_begin(1 / 30)
        seen["fast"] = L.speed
        yield from _made(game, 1500)
        yield "genome_car"
        game.view = "eyes"
        yield
        yield "genome_wheel"
        seen["way"] = game.to_dict()["you"]["more"]["ship_way"][2:] == list(L.up)
        step = L.step
        L.step = lambda dt, move, run, jump, *more: step(dt, move, run, True, *more)
        for _ in range(300):
            game.frame_begin(1 / 30)
            if game.mode != "foot":
                break
        seen["up"] = game.mode, sc.ship.landed, u.ship is car, len(u.mechs)
        del game._moves
        game.view = "cockpit"
        yield
        # another system entered, and the picture not told yet
        other = max(u.systems, key=lambda o: len(o.bodies))
        u.you.system = u.ship.system = other.id
        sc.enter(other.id, at=ds.add(sc.space.bodies[-1].at, (0.0, 0.0, 1.0e5)))
        last = len(other.bodies)
        sc.enter(other.id, at=sc.space.bodies[last].above((0.0, 1.0, 0.0), 9.0e4))
        for k in [k for k in game.pic.planets if k >= 1]:
            del game.pic.planets[k]
        game._near_ground()
        seen["jumped"] = sc.ship.body is sc.space.bodies[last]
    _pictures(VOYAGE, play, "voyage", 6000, size=(640, 360))
    check("voyage: the car can be driven", seen["words"] and seen["car"] == ("car", False, True) and
          20 < seen["fast"] < 80 and seen["way"], seen)
    check("voyage: and up it goes, a ship", seen["up"] == ("fly", False, True, 0), seen)
    check("voyage: a jump to the last planet of a big system", seen["jumped"], seen)
    check("voyage: a lost ship of Genome Corp's, guarded, with nobody aboard", seen["guards"] == 3 and
          seen["there"], seen)
    check("voyage: it's yours", seen["claimed"] == (True, 3) and "genome" in seen["did"], seen)
    check("voyage: a suit has its arms round a fighter", seen["held"] == (True, True, True) and seen["spec"], seen)
    check("voyage: and its beams hurt", seen["hurt"], seen)
    check("voyage: four small ships outside a frigate", seen["four"] == ([True] * 4, True), seen)
    for name in ("told", "adrift", "suit", "frigate", "bridge"):
        a = pngio.read_png(_voyage(f"genome_{name}"))[:, :, :3].astype(float)
        check(f"voyage: genome {name} drawn", a.std() > 6.0, a.std())


def test_voyage_working_ships():
    """A space game: a wreck taken into a salvager's dock and rebuilt, a pocket carrier with ships in clamps,
    and the police: an offer, a crime and a fine."""
    seen = {}

    def play(view, g):
        from procibattle import deepspace as ds, drones, workships
        game = g["game"]
        yield
        yield from _set_out(g, "pilot")
        yield from _made(game)
        u, sc = game.u, game.sc
        game._leave()
        for s in u.systems:
            s.danger = 0.0
        c = u._craft("salvager", "league", "Magpie")
        taxi = u._craft(workships.POCKET, "league", "Taxi", order="follow")
        some = [u._craft(k, "league", k, order="follow") for k in ("fighter", "interceptor")]
        seen["clamped"] = [u.stow(o, taxi) for o in some]
        u.you.ship, u.you.place, c.place = c.id, "", ""
        p = next(p for p in u.spots() if p.dock)
        sc.enter(u.you.system, at=ds.add(p.at, (0.0, 70000.0, 0.0)), ahead=(1.0, 0.0, 0.0))
        game.pic.arrive(sc)
        game._moved()
        game.parked, game.mode, game.view = False, "fly", "chase"
        sc.trouble = 1.0e9

        def off(way):
            return sc.space.move(sc.ship.at, ds.qturn(sc.ship.q, way))

        h = drones.Hulk(sc.next, off((0.0, -30.0, 170.0)), sc.ship.vel, "corvette", "patched", 7, 30.0)
        sc.next += 1
        sc.hulks.append(h)
        a = next(a for a in u.agents.values() if a.job == "police" and a.faction == u.system.owner)
        a.plan["held"] = "bomber"
        m = sc._mover(workships.POCKET, a.faction, off((-110.0, 30.0, 250.0)), sc.ship.ahead, a.name, agent=a.id,
                      mode="park")
        m.goal = m.ship.at
        sc._rack_up(m, a)
        u.live.add(a.id)
        yield
        yield from _made(game, 1500)
        yield "work_wreck"
        seen["words"] = game._toil_use(True)
        game._ask()
        seen["in"] = c.dock.get("kind"), list(sc.hulks)
        game.open("Dock")
        yield
        yield "work_page"
        game.shut()
        c.cargo.update({k: n + 1 for k, n in u.dock_needs(c).items()})
        seen["works"] = u.dock_work(c, "rebuild")
        c.dock["done"] = 0.3
        sc.target = m.id
        seen["police"] = game._toil_use(True)
        yield from _made(game, 900)
        yield "work_dock"
        game._ask()
        yield
        yield "work_police"
        sc.rng.random = lambda: 0.999
        u.you.money = 1.0e6
        seen["bribe"] = sc.bribe(m, 1.0)
        game.shut()
        game.frame_begin(1 / 30)
        seen["wanted"] = [n for n, _ in game._toil_pages()], game._toil_lines()[0][1]
        del sc.rng.random
        seen["paid"] = sc.settle(a.faction), sc._foe(m)
        did, game.did = game.did, lambda what, n=None: (seen.setdefault("did", []).append(what), did(what, n))
        c.dock["done"] = 0.9999
        for _ in range(400):
            game.frame_begin(1 / 30)
            if "rebuilt" in seen.get("did", ()):
                break
        game.did = did
        o = u.you.ships[-1]
        seen["raised"] = o.kind, o.worn, any(m.craft == o.id for m in sc.movers.values())
    _pictures(VOYAGE, play, "voyage", 6000, size=(640, 360))
    check("voyage: a wreck goes into the dock", seen["words"].startswith("take the wreck") and
          seen["in"] == ("corvette", []) and seen["works"] == "", seen)
    check("voyage: small ships in a pocket carrier's clamps", seen["clamped"] == [True, True], seen)
    check("voyage: the police can be called about what they've caught", "bomber" in seen["police"], seen)
    check("voyage: a bribe that isn't taken", seen["bribe"] == "" and
          seen["wanted"] == (["Dock", "Police"], "red"),
          seen)
    check("voyage: a fine", seen["paid"] == (True, False), seen)
    check("voyage: rebuilt", seen["raised"] == ("corvette", 0.8, True) and "rebuilt" in seen["did"], seen)
    for name in ("wreck", "page", "dock", "police"):
        a = pngio.read_png(_voyage(f"work_{name}"))[:, :, :3].astype(float)
        check(f"voyage: work {name} drawn", a.std() > 6.0, a.std())


def test_voyage_genome_station():
    """A space game: Genome Corp's station: built onto, walked about in, furnished, and taken elsewhere."""
    seen = {}

    def play(view, g):
        from procibattle import arcology, deepspace as ds, homes
        from procibattle.hifi import arcology as looks
        game = g["game"]
        yield
        yield from _set_out(g, "pilot")
        yield from _made(game)
        u, sc = game.u, game.sc
        for s in u.systems:
            s.danger, s.seen = 0.0, True
        s = u.system
        p = u._place(s, "site", "Karyon", u._berth_for(s), "you", 0, was="genome", built=0.0)
        u.raise_site(p, {k: 9e9 for k in arcology.PLAN_OF}, 1e5)

        def build(*m):
            p.stock.update({k: p.room[k] for k in arcology.PLAN_OF})
            got = game.raise_there(p, *m)
            if got is not None:
                p.has["modules"][-1][6] = 0.0
            return got is not None
        seen["built"] = [build(*m) for m in (
            ("concourse", (3, 0, 0)), ("turbolift", (4, 0, 0)), ("turbolift", (4, 1, 0)), ("gallery", (4, 1, -1)),
            ("turret", (3, 0, 1), 2), ("factory", (5, 0, 0), 3, 2), ("drive", (-3, 0, 0), 1), ("turret", (9, 9, 9)))]
        u._lines_there(p)
        u._stores(p)
        for kind in ("frigate", "corvette", "scout"):
            o = u._craft(kind, "league", kind)
            o.system, o.place = p.system, p.id
        # from outside, with one still going up
        p.stock.update({k: p.room[k] for k in arcology.PLAN_OF})
        game.raise_there(p, "garden", (3, 0, -1))
        game._leave()
        q = ds.add(p.at, ds.qturn(sc.turned(p), (420.0, 240.0, 420.0)))
        sc.enter(u.you.system, at=q)
        sc.ship.q = ds.facing(ds.unit(ds.sub(p.at, q)), (0.0, 1.0, 0.0))
        sc.ship.vel, game.view = (0.0, 0.0, 0.0), "cockpit"
        yield from _made(game, 900)
        yield "genome_station"
        seen["solid"] = game._solid(p, arcology.middle_of((5, 0, 0))), game._solid(p, (0.0, 0.0, 900.0))
        game.open("Station")
        game._arc_state().update(kind="turret")
        yield
        free = game._arc_places(p, "turret", 0)
        game._arc_state()["at"] = next(iter(free))
        yield
        yield "genome_page"
        seen["free"] = len(free) > 3 and all(not u.fits_there(p, "turret", c, t[0]) for c, t in free.items())
        game._arc_state()["at"] = (3, 0, 1)
        yield
        game.shut()
        # inside
        u.you.place = u.ship.place = p.id
        sc.enter(u.you.system)
        sc.docked, game.parked, game.mode = p.id, True, "fly"
        for _ in range(3000):
            if game._out():
                break
            time.sleep(0.01)
            yield
        seen["deck"] = game.mode, game.arc_level, game.near
        rooms = looks.home_rooms()
        d = game.deck
        d.at, d.yaw, d.pitch = (rooms[0][0] + 5.0, rooms[0][3] - 6.0), math.pi, -0.55
        game.view = "eyes"
        yield
        yield
        seen["home"], n = game.near, len(p.has["home"]["things"])
        money = u.you.money = 50000.0
        game.open("Home")
        yield
        yield
        game.carry("tree", 3)
        yield from _made(game, 900)
        yield "genome_home"
        seen["put"] = game.put_down(), len(p.has["home"]["things"]) - n, money - u.you.money
        x, z = p.has["home"]["things"][-1][1:3]
        yield
        seen["way"] = d.inn.floor(x, z, 0.3) is None and homes.price("tree")
        lift = next(s for s in d.spots if s.what == "lift" and s.room == "lift")
        d.at, d.yaw = lift.at, math.radians(lift.yaw)
        yield
        yield
        seen["lift"] = game._arc_words(game.near)
        game.open("Lift")
        yield
        game.shut()
        game.ride((4, 1, 0))
        for _ in range(3000):
            if game.arc_level == 1:
                break
            time.sleep(0.01)
            yield
        seen["up"] = game.arc_level, {r.kind for r in game.deck.inn.rooms}
        yield from _made(game, 900)
        yield "genome_up"
        # finished while you're there: there's a garden now
        game.ride((0, 0, 0))
        for _ in range(3000):
            if game.arc_level == 0 and game.then is None:
                break
            time.sleep(0.01)
            yield
        p.has["modules"][-1][6] = 0.0
        for _ in range(3000):
            if any(r.kind == "park" for r in game.deck.inn.rooms):
                break
            time.sleep(0.01)
            yield
        seen["grown"] = any(r.kind == "park" for r in game.deck.inn.rooms)
        to = next(q.id for q in u.systems if not u.may_leap(p, q.id) or q.id != p.system)
        p.stock["energy"] = 900.0
        seen["leap"] = u.may_leap(p, to), u.leap(p, to)
        for _ in range(500):
            game.frame_begin(0.1)
            if p.system == to:
                break
        for _ in range(4):
            yield
        seen["there"] = u.you.system == to and p.system == to and game.mode == "deck" and sc.docked == p.id
        again = type(u).from_dict(json.loads(json.dumps(u.to_dict())))
        seen["kept"] = again.places[p.id].has["home"] == p.has["home"] and \
            again.modules(again.places[p.id]) == u.modules(p)
        yield from _made(game, 900)
    _pictures(VOYAGE, play, "voyage", 20000, size=(640, 360))
    check("voyage: a Genome station is built onto", seen["built"] == [True] * 7 + [False], seen)
    check("voyage: its modules are solid, and the page knows where more could go",
          seen["solid"] == (True, False) and
          seen["free"], seen)
    check("voyage: one walks out into it", seen["deck"][0] == "deck", seen)
    check("voyage: the apartment's furnished", seen["home"] == "home" and seen["put"] == (True, 1, 320) and
          seen["way"] == 320, seen)
    check("voyage: its turbolifts go to other decks", seen["lift"] == "take the turbolift" and
          seen["up"] == (1, {"lift", "corridor", "lookout"}), seen)
    check("voyage: a deck grows while you're on it", seen["grown"], seen)
    check("voyage: the whole station goes to another system", seen["leap"] == ("", True) and seen["there"], seen)
    check("voyage: and it's all in the save", seen["kept"], seen)


def test_voyage_cyber_city():
    """A space game: a cyber city landed at, walked, lived in, driven through, worked in and saved in."""
    seen = {}

    def play(view, g):
        from procibattle import cybercity, universe
        game = g["game"]
        yield
        u = universe.Universe(3)
        p = u.cities()[0]
        u.you.money, u.you.system, u.ship.system, u.you.place, u.ship.place = 5e6, p.system, p.system, p.id, p.id
        for q in u.systems:
            q.danger = 0
        yield from _set_out(g, "pilot", u)
        yield from _made(game)
        seen["down"] = game.parked, game.where() == p.name
        game._out()
        for _ in range(5):
            yield
        L = game.land
        c, w = L.city.c, L.city
        seen["about"] = len(L.mobs) > 2, len(L.autos) > 2

        def go(d, off=2.5):
            a = math.radians(d.yaw)
            L.go_to(w.way(d.at[0] + math.sin(a) * off, d.at[1] + math.cos(a) * off))
            L.ahead = L._flat(w.turn(math.radians(d.yaw + 180)))
            for _ in range(4):
                game.frame_begin(1 / 30)

        go(next(q for q in c.doors if q.what == "guns"))
        hum = {}
        for _ in range(30):                              # the flying cars over the street
            yield
            for which, name, at, loud, _ in game._engines():
                if isinstance(which, tuple) and at() is not None:
                    hum.setdefault(which, []).append((*at(), loud))
        seen["over"] = [(len(h), math.dist(h[0][:3], h[-1][:3]), h[-1][1], h[-1][3]) for h in hum.values()]

        def enter(what):
            d = next(q for q in c.doors if q.what == what)
            go(d)
            t = game.near
            assert t is not None and t.kind == "door", (what, t)
            for _ in range(900):
                if game._indoors(t) is not False:
                    break
                yield
            for _ in range(4):
                yield

        x, z, yaw = c.near_street(*next(q for q in c.cells.values() if q.kind == "mega").at)
        L.go_to(w.way(x, z))
        L.ahead = L._flat(w.turn(math.radians(yaw)))
        for _ in range(30):
            game.frame_begin(1 / 30)
        yield from _made(game, 900)
        yield "city_street"
        game.open("City")
        yield
        yield "city_map"
        game.shut()
        yield from enter("guns")
        seen["shop"] = game.mode, bool(game.house), any(f.what for f in game.deck.folk)
        game.open("Shop")
        yield
        yield "city_shop"
        game.shut()
        kept = json.loads(json.dumps(game.to_dict()))
        seen["saved"] = kept["you"]["more"]["game"]["mode"]
        game._outdoors()
        yield
        seen["out"] = game.mode, L.city is not None
        yield from enter("mega")
        level = next(i for i, q in enumerate(cybercity.STOPS) if q[2] == "homes")
        game.ride_to(level)
        for _ in range(900):
            yield
            if game.level == level and game.then is None:
                break
        q = game.lodging()
        seen["flat"] = game.level == level, q is not None and u.rent_home(q) == "", len(u.lodgings())
        yield
        yield "city_flat"
        game.open("Assets")
        yield
        game.shut()
        top = len(cybercity.STOPS) - 1
        game.ride_to(top)
        for _ in range(900):
            yield
            if game.mode == "foot":
                break
        seen["roof"] = game.mode, w.inn(L.p)[1] > 150
        yield
        yield "city_roof"
        L.go_to(w.way(x, z))
        m = u.new_mech("saloon", "city", {})
        m["at"] = [L.system, L.body, *L.up]
        L.climb(m)
        was = L.p
        for _ in range(60):
            L.step(1 / 30, move=(0.0, 1.0))
        seen["drove"] = math.dist(was, L.p) > 15, L.mech is m
        yield
        yield "city_car"
        L.get_off()
        d = next(q for q in c.doors if q.what == "office")
        j = L.board(L.desk(d))[0]
        seen["job"] = L.accept(j), bool(game.goal_of(u.you.jobs[-1]))
        yield
        L.crime(1.0, sure=True)
        yield
        seen["wanted"] = L.heat > 0
        L.hurt(1000, "somebody")
        for _ in range(3):
            yield
        seen["woke"] = game.state, L.f["health"] > 0
        yield
        game.state = "play"
        yield
        again = type(u).from_dict(json.loads(json.dumps(game.to_dict())))
        seen["kept"] = len(again.lodgings()), len(again.you.jobs)
        yield from _set_out(g, "pilot", again)
        for _ in range(5):
            yield
        seen["again"] = game.mode, game.land.city is not None and game.land.city.p.id == p.id

    _pictures(VOYAGE, play, "voyage", 9000, size=(640, 360))
    check("voyage: a ship lands on a city's pad", seen["down"] == (True, True), seen)
    check("voyage: people and cars are about in it", seen["about"] == (True, True), seen)
    check("voyage: flying cars hum by overhead", any(n > 15 and 1 < way < 60 and high > 15 and 0.003 < loud <= 0.2
                                                     for n, way, high, loud in seen["over"]), seen)
    check("voyage: its shops are gone into", seen["shop"] == ("deck", True, True), seen)
    check("voyage: a save in there has you at the door", seen["saved"] == "foot", seen)
    check("voyage: and out again", seen["out"] == ("foot", True), seen)
    check("voyage: a flat up a megabuilding, rented", seen["flat"] == (True, True, 1), seen)
    check("voyage: its lift goes to the roof", seen["roof"] == ("foot", True), seen)
    check("voyage: a car drives", seen["drove"] == (True, True), seen)
    check("voyage: an office has work", seen["job"] == ("", True), seen)
    check("voyage: a crime is minded", seen["wanted"], seen)
    check("voyage: you wake in a hospital", seen["woke"] == ("read", True), seen)
    check("voyage: a city's things are kept", seen["kept"] == (1, 2) and seen["again"] == ("foot", True), seen)
    for name in ("street", "map", "shop", "flat", "roof", "car"):
        a = pngio.read_png(_voyage(f"city_{name}"))[:, :, :3].astype(float)
        check(f"voyage: city {name} drawn", a.std() > 6.0, a.std())


def test_voyage_racing():
    """A space game: signing on, a race in a tube to its end, a pipe on a planet, a circuit, and giving up."""
    seen = {}

    def play(view, g):
        from procibattle import universe
        game = g["game"]
        did = []
        was, game.did = game.did, lambda what, n=None: (did.append(what), was(what, n))
        yield

        def begin(kind):
            u = universe.Universe(1)
            for q in u.systems:
                q.danger = 0
            p, way = next((p, w) for p in u.places.values() for w in u.raceways(p) if w["kind"] == kind)
            u.you.money, u.you.system, u.ship.system, u.you.place, u.ship.place = 5e4, p.system, p.system, p.id, p.id
            yield from _set_out(g, "pilot", u)
            yield from _made(game)
            return u, p, way

        def enter(way, league):
            assert game.enter_race(way, league)
            for _ in range(6000):
                yield
                if game.mode == "race" and game.then is None:
                    break
                time.sleep(0.01)
            yield from _made(game)
            return game.race.heat

        def drive(h, frames):
            """Yours goes as a rival's does."""
            hands = game._race_hands

            def auto(dt):
                hands(dt)
                if h.race is not None:
                    return game.acts.update(throttle=0.5, steer=0.0, brake=0.0)
                h.me.skill = 0.9
                a = h.me.drive(1 / 60)
                h.me.skill = None
                game.acts.update(zip(("steer", "lift", "throttle", "brake", "boost", "hop"), a))

            game._race_hands = auto
            for _ in range(frames):
                yield
            del game._race_hands

        u, p, way = yield from begin("reef")
        game.open("Racing")
        yield
        yield
        yield "race_page"
        seen["page"] = [n for n, _ in game._race_pages()]
        seen["shut"] = game.enter_race(way, 1), u.you.money
        u.racing()["paint"] = 6
        h = yield from enter(way, 0)
        seen["grid"] = len(h.racers), h.me.paint, u.you.money, game.committed, len(game.race.things) > 5
        yield "race_grid"
        yield from drive(h, 190)
        yield "race_tube"
        seen["off"] = h.time > 1, h.me.speed > 60, h.me.s > 0
        game.view = "cockpit"
        yield
        yield "race_cockpit"
        h.me.s, h.me.gone, h.me.laps = h.laps * h.c.length - 150.0, h.laps - 1, h.laps - 1
        yield from drive(h, 30)
        for _ in range(400):
            yield
            if game.race is None:
                break
        seen["done"] = game.mode, game.state, u.racing()["wins"], u.you.money, "race" in did, "raced" in did
        seen["best"] = way["id"] in u.racing()["best"]
        game.state = "play"
        for kind in ("pipe", "circuit"):
            u, p, way = yield from begin(kind)
            mode = game.mode
            h = yield from enter(way, None)
            yield from drive(h, 200)
            yield f"race_{kind}"
            q = game._race_flat(h.pose(h.me)[0])
            over = math.hypot(*q) - game.land.R - game.land.high(tuple(v / math.hypot(*q) for v in q))
            seen[kind] = len(h.racers), h.me.speed > 5, over
            game.open()
            yield
            yield
            seen[kind + "_pages"] = [n for n, _ in game._race_pages()]
            game.shut()
            game._dim(game.end_race)
            for _ in range(60):
                yield
            seen[kind + "_back"] = game.race is None, game.mode == mode, game.state

    _pictures(VOYAGE, play, "race", 90000, size=(960, 540))
    check("race: a station with a course has a page for it", seen["page"] == ["Racing"], seen["page"])
    check("race: nobody's in the Masters before they've won", seen["shut"] == (False, 5e4), seen["shut"])
    check("race: sixteen on the grid, the fee paid, nothing saved", seen["grid"] == (16, 6, 49500.0, True, True),
          seen["grid"])
    check("race: and off they go", all(seen["off"]), seen["off"])
    check("race: won, paid, and back where you were", seen["done"] == ("fly", "read", [1, 0, 0], 54500.0, True, True),
          seen["done"])
    check("race: the best lap's kept", seen["best"])
    check("race: a pipe over the ground, by yourself", seen["pipe"][:2] == (1, True) and 0 < seen["pipe"][2] < 400,
          seen["pipe"])
    check("race: a car on the road", seen["circuit"][:2] == (1, True) and -2 < seen["circuit"][2] < 60, seen["circuit"])
    for k in ("pipe", "circuit"):
        check(f"race: {k}: its pages, and giving up", seen[k + "_pages"] == ["Race", "Options"] and
              seen[k + "_back"] == (True, True, "play"), (seen[k + "_pages"], seen[k + "_back"]))


def test_voyage_cybernetics():
    """A space game: a back alley surgeon, a full conversion, a robot gone wrong, and one that's no person."""
    seen = {}

    def play(view, g):
        from procibattle import crew, cybernetics, outland, universe
        game = g["game"]
        did = []
        was, game.did = game.did, lambda what, n=None: (did.append(what), was(what, n))
        yield
        u = universe.Universe(3)
        for q in u.systems:
            q.danger = 0
        settings = cybernetics.settings(u)
        settings["impostor"] = 0.0
        p = next(q for q in u.places.values() if u.surgeon(q) == "alley")
        u.you.money, u.you.system, u.ship.system, u.you.place, u.ship.place = 5e6, p.system, p.system, p.id, p.id
        u.ship.kind = "frigate"
        u.ship.crew += [crew.Hand(500 + i, f"Mara {i}", "marine", 2, make=("robot", "cyborg", "borg")[i % 3], seed=i)
                        for i in range(6)]
        yield from _set_out(g, "pilot", u)
        yield from _made(game)
        seen["hidden"] = "Body" not in [n for n, _ in game._cyber_pages()]
        while game._out() is False:
            yield
        for _ in range(4):
            yield
        d = game.deck
        t = d.doctor
        d.at = t.at[0] + 0.9, t.at[1] + 0.9
        d.yaw = math.atan2(t.at[0] - d.at[0], t.at[1] - d.at[1])
        game._use_inside(t)
        yield
        seen["page"] = game.state, [n for n, _ in game._cyber_pages()], "alley" in did
        yield from _made(game)
        yield "cyber_page"
        for part in list(u.implants(p))[:3]:
            game._fitted(u.implant(p, part), part["name"])
        seen["fitted"] = len(cybernetics.augments(u)) > 1, "augment" in did
        plain = game.body_bars()
        assert u.convert(p)
        seen["borg"] = game.looks()["people"], [b[0] for b in plain], [b[0] for b in game.body_bars()]
        f = outland.foot(u)
        f["health"] = 100.0
        u.you.pack["metal"] = 2
        seen["mend"] = game.heal(), f["health"]
        game.shut()
        game.view = "chase"
        yield from _made(game)
        yield "cyber_borg"
        game.view = "eyes"
        # somebody on the deck who isn't
        settings["impostor"], settings["loiter"] = 1.0, 0.0
        u.impostor = lambda q: q is p
        game._out()
        for _ in range(200):
            yield
            if game.mode == "raid":
                break
        d = game.deck
        seen["loose"] = game.mode, game.sc.rampage, d.wolf.hits, game.committed
        d.at, d.yaw = d.at, d._towards(d.at, d.wolf.at)
        yield from _made(game)
        yield "cyber_unmasked"
        while d.wolf.down < 0:
            d._hit(d.wolf, True)
        for _ in range(6):
            yield
        seen["stopped"] = game.mode, game.sc.rampage, "impostor" in did, len(cybernetics.spares(u))
        del u.impostor
        # one of the crew
        assert game._leave() is not False
        for _ in range(4):
            yield
        yield from _made(game)
        h = next(h for h in u.ship.crew if h.make == "robot")
        h.rogue = True
        for _ in range(900):
            game._aboard()
            if game.mode == "aboard":
                break
            yield
        assert u.snap(u.ship, h)
        yield
        game.open("Crew")
        yield
        yield "cyber_crew"
        game.shut()
        seen["hunt"] = game.hunt(), game.mode, game.deck.wolf.name == h.name
        for _ in range(4):
            outland.foot(u)["health"] = 100.0
            yield
        yield from _made(game)
        yield "cyber_hunt"
        d = game.deck
        while d.wolf.down < 0:
            d._hit(d.wolf, True)
        for _ in range(6):
            yield
        seen["over"] = game.mode, u.mutiny, h in u.ship.crew, "rogue" in did
        # and lost to one
        h = next(h for h in u.ship.crew if h.make == "robot")
        h.rogue = True
        u.snap(u.ship, h)
        assert game.hunt()
        f["health"], f["shield"] = 1.0, 0.0
        for _ in range(40):
            if game.deck.over:
                break
            game.deck.hurt(500.0, h.name)
        for _ in range(4):
            yield
        seen["woke"] = game.state, game.mode, u.mutiny, f["health"] > 50

    _pictures(VOYAGE, play, "voyage", 6000, size=(640, 360))
    check("voyage: a surgeon you have to find", seen["hidden"] and seen["page"] == ("menu", ["Body"], True), seen)
    check("voyage: parts fitted", seen["fitted"] == (True, True), seen)
    check("voyage: a full conversion runs on energy", seen["borg"] == (
        "borg", ["Health", "Shield"], ["Health", "Shield", "Energy"]) and seen["mend"] == (True, 135.0), seen)
    check("voyage: something that isn't a person", seen["loose"] == ("raid", "impostor", 20, True) and
          seen["stopped"][:3] == ("deck", "", True) and seen["stopped"][3] > 0, seen)
    check("voyage: a robot of yours hunted down", seen["hunt"] == (True, "raid", True) and
          seen["over"] == ("aboard", None, False, True), seen)
    check("voyage: losing to one costs a while in bed", seen["woke"] == ("read", "aboard", None, True), seen)
    for name in ("page", "borg", "unmasked", "crew", "hunt"):
        a = pngio.read_png(_voyage(f"cyber_{name}"))[:, :, :3].astype(float)
        check(f"voyage: cyber {name} drawn", a.std() > 6.0, a.std())


def test_voyage_base_of_a_colossus():
    """A space game: a colossus that fell is made into a base, which builds, and has docks for your ships."""
    seen = {}

    def play(view, g):
        from procibattle import deepspace as ds, outland, strongholds
        game = g["game"]
        yield
        yield from _set_out(g, "pilot")
        yield from _made(game)
        u, sc = game.u, game.sc
        town = next(p for p in u.spots() if p.kind == "town")
        land = outland.Outland(u, town.body, town.way)
        for n in range(80):
            way = land.put_flat(town.way, 1500.0 + 60 * n, 900.0 + 97 * (n % 7))
            if not land.sea or land.high(way) > 8:
                break
        c = u._craft("freighter", "league", "Mule")
        c.system, c.place, u.you.ship, u.you.place = u.you.system, "", c.id, ""
        c.cargo.update(construction=60.0, manufacture=40.0)
        sc.new_ship()
        game._leave()
        b, by = sc.space.bodies[town.body + 1], land.put_flat(way, 330.0, 100.0)
        sc.enter(u.you.system, at=b.above(b.outside(way), 5000.0))
        sc.set_down(town.body, by, land.high(by), game._tall())
        u.you.more["ship_way"] = [u.you.system, town.body, *map(float, by)]
        game._moved()
        game.parked, game.mode = True, "fly"
        yield
        game._out()
        for _ in range(20):
            yield
        land = game.land
        land.go_to(way)
        land.sites.clear()
        q = u.set_foot(u._craft("colossus", "aumbrel", "Old Oak"))
        q["at"] = [land.system, land.body, *way]
        land.set_down_mech(q)
        u.time = q["ends"] + 1
        land._mechs_about()
        land.go_to(land.put_flat(way, 0.0, 80.0))
        for _ in range(3):
            game.frame_begin(1 / 30)
        seen["wreck"] = game.near and game.near.kind, len(u.fallen), land.may_settle()
        game._use(game.near)
        yield
        yield "base_page"
        game.shut()
        p = game.make_base()
        seen["begun"] = p is not None and strongholds.is_one(p), u.fallen, c.cargo.get("construction")
        u.step(strongholds.RAISING + 10)
        p.stock.update(construction=90.0, manufacture=90.0)
        o = u._craft("corvette", "aumbrel", "Second")
        o.system, o.place = p.system, p.id
        seen["makes"] = game.make_there(p, "tank"), game.make_there(p, "shuttle")
        ships = len(u.you.ships)
        u.step(200)
        seen["made"] = [m["kind"] for m in u.mechs], len(u.you.ships) - ships
        eye = land.put_flat(way, -60.0, 330.0)
        land.go_to(eye)
        land.ahead, land.pitch = land._flat(ds.sub(ds.mul(way, land.R), land.p)), 0.2
        for _ in range(40):
            game.frame_begin(1 / 30)
        seen["berths"] = sorted((s.kind, k.kind) for s, k in land.berths(p))
        yield from _made(game, 900)
        yield "base_up"
        game.asset = ("place", p.id)
        game.open("Assets")
        yield
        yield "base_assets"
        game.shut()
        seen["listed"] = any(o.it is p for o in u.holdings())
        again = type(u).from_dict(json.loads(json.dumps(u.to_dict())))
        seen["kept"] = [s.name for s in again.strongholds()] == [p.name]
        pad = game._pad(land, p)
        small = u._craft("scout", "league", "Third")
        u.you.ship = small.id
        sc.new_ship()
        seen["pads"] = pad != game._pad(land, p) and land.high(game._pad(land, p)) > p.has["high"] + 0.1
    _pictures(VOYAGE, play, "voyage", 6000, size=(640, 360))
    check("voyage: a fallen colossus lies there to be used", seen["wreck"] == ("fallen", 1, ""), seen)
    check("voyage: a base is made of it", seen["begun"] == (True, [], 20.0), seen)
    check("voyage: it builds vehicles and small ships", seen["makes"] == (True, True) and
          seen["made"] == (["tank"], 1), seen)
    check("voyage: your ships stand in its docks", seen["berths"] ==
          [("pad", "shuttle"), ("pad dock", "corvette")],
          seen)
    check("voyage: it's on the assets page, and in the save", seen["listed"] and seen["kept"], seen)
    check("voyage: a small ship lands on the pad that's free", seen["pads"], seen)
    for name in ("page", "up", "assets"):
        a = pngio.read_png(_voyage(f"base_{name}"))[:, :, :3].astype(float)
        check(f"voyage: base {name} drawn", a.std() > 6.0, a.std())


def test_voyage_hollow_world():
    """A space game: the world that rings is woken and gone into, built in, its lance fired, and moved."""
    seen = {}

    def play(view, g):
        from procibattle import deepspace as ds, hollow
        game = g["game"]
        yield
        yield from _set_out(g, "pilot")
        yield from _made(game)
        u, sc = game.u, game.sc
        for s in u.systems:
            s.danger = 0.0
        w, h = u.well(), u.hollow
        seen["hidden"] = [n for n, _ in game._world_pages()], w.known
        h["told"] = 2

        def go(system, at, to):
            u.you.system = u.ship.system = system
            u.you.place = u.ship.place = ""
            sc.docked = ""
            sc.enter(system, at=at, ahead=ds.unit(ds.sub(to, at)))
            game.pic.arrive(sc)
            game.land, game.parked, game.mode = None, False, "fly"

        go(w.system, ds.add(w.at, (400.0, 4200.0, -5200.0)), w.at)
        for _ in range(3):
            yield
        seen["asleep"] = game._world_use(True), [n for n, _ in game._world_pages()]
        yield from _made(game, 900)
        game.open("World")
        yield
        yield "hol_asleep"
        game.shut()
        u.ship.cargo = {"energy": 300.0, "circuits": 60.0}
        seen["ready"] = game._world_use(True)
        game._ask()
        yield
        seen["woken"] = h["state"], u.ship.cargo
        yield from _made(game, 900)
        yield "hol_well"
        # what it takes to finish the lance, and something to point it at
        p = u._place(u.systems[u.within_id], "port", "Halfway Down", (9.0e5, 2.0e5, 1.0e5), "you", -1)
        u._stores(p)
        p.has["style"] = "league"
        p.stock.update(hollow.LANCE)
        seen["arm"] = u.arm_lance(), h["lance"] > 0
        u.step(ds.DAY * 1.01)
        seen["built"] = h["lance"]
        p.stock["energy"] = hollow.CHARGE
        o = u._place(u.system, "outpost", "Lantern Hold", ds.add(w.at, (9.0e4, 3.0e4, 5.0e4)), "reavers", -1)
        u._stores(o)
        game.open("World")
        yield
        game.aimed = "place", o.id
        yield
        yield "hol_awake"
        seen["fired"] = game.fire_lance(("place", o.id)), o.kind, game.state
        yield
        seen["beam"] = len(game.pic.rays) > 3
        # down the well
        go(w.system, ds.add(w.at, (0.0, 1500.0, 0.0)), w.at)
        for _ in range(400):
            sc.ship.vel = (0.0, -500.0, 0.0)
            game.frame_begin(1 / 30)
            if u.you.system == u.within_id:
                break
        seen["in"] = u.you.system == u.within_id, sc.space.wall == hollow.WALL
        yield from _made(game, 900)
        yield "hol_in"
        # as far as the ground lets you
        go(u.within_id, (0.0, 0.0, hollow.WALL - 2.0e4), (0.0, 0.0, hollow.WALL))
        for _ in range(60):
            sc.ship.vel = (0.0, 0.0, 9.0e4)
            game.frame_begin(1 / 30)
        seen["wall"] = ds.size(sc.ship.at) < hollow.WALL
        k = u._grey_ship(h["system"])
        seen["said"] = [words for words, _ in game._world_lines()]
        u.agents.pop(k.id)
        to = next(s.id for s in u.systems if s.bodies and s.id != h["system"])
        u._world_leaps(to)
        for _ in range(3):
            yield
        seen["moved"] = w.system == to and u.you.system == u.within_id and u.system.gates == [to]
        again = type(u).from_dict(json.loads(json.dumps(u.to_dict())))
        seen["kept"] = again.hollow == u.hollow and again.systems[u.within_id].inside
    _pictures(VOYAGE, play, "voyage", 6000, size=(640, 360))
    check("voyage: the world that rings is a secret at first", seen["hidden"] == ([], False), seen)
    check("voyage: its ring says what it lacks", "short of" in seen["asleep"][0] and
          seen["asleep"][1] == ["World"],
          seen)
    check("voyage: and opens for what it takes", seen["ready"] == "open the ring" and
          seen["woken"] == ("awake", {}), seen)
    check("voyage: the lance is built, and fired", seen["arm"] == (True, True) and seen["built"] == 1.0 and
          seen["fired"] == (True, "ruin", "play") and seen["beam"], seen)
    check("voyage: the way in is down the well", seen["in"] == (True, True), seen)
    check("voyage: there's ground at the end of it", seen["wall"], seen)
    check("voyage: the grey are announced", len(seen["said"]) == 1 and "grey" in seen["said"][0], seen)
    check("voyage: the whole world goes elsewhere, you in it", seen["moved"] and seen["kept"], seen)
    for name in ("asleep", "well", "awake", "in"):
        a = pngio.read_png(_voyage(f"hol_{name}"))[:, :, :3].astype(float)
        check(f"voyage: hollow {name} drawn", a.std() > 6.0, a.std())


def test_voyage_prometheus():
    """A space game: beating the grey brings the Prometheus, an end that needn't be one, and all there is to do
    aboard: her deck, her pocket, her guns and her captain's quarters."""
    seen = {}

    def play(view, g):
        from procibattle import deepspace as ds, prometheus as P
        from procibattle.universe import Craft
        game = g["game"]
        yield
        yield from _set_out(g, "pilot")
        yield from _made(game)
        u, sc = game.u, game.sc
        for s in u.systems:
            s.danger = 0.0
        w, h = u.well(), u.hollow
        u.you.system = u.ship.system = w.system
        u.you.place = u.ship.place = ""
        u.ship.cargo = {"energy": 300.0, "circuits": 60.0}
        u.you.at = u.ship.at = ds.add(w.at, (400.0, 4200.0, -5200.0))
        u.waken()
        h["beaten"] = True
        c = u._prize()
        for i, kind in enumerate(("corvette", "fighter", "scout")):
            o = Craft(900 + i, kind, "league", f"Ember {i}", c.system, order="aboard", aboard=c.id, home=c.id)
            u.you.ships.append(o)
            if i < 2:
                seen[kind] = u.to_pad(o)
        sc.docked = ""
        sc.enter(w.system, at=ds.add(w.at, (400.0, 9000.0, -12000.0)), ahead=(0.0, 0.0, 1.0))
        game.pic.arrive(sc)
        game.land, game.parked, game.mode = None, False, "fly"
        for _ in range(240):
            yield
            if game.finale:
                break
        her = next(m for m in sc.movers.values() if m.craft == c.id)
        seen["met"] = c.order, ds.size(her.last) < 1500, game.state
        yield from _made(game, 900)
        yield "pro_end"
        game._end_finale()
        yield
        seen["on"] = game.state, game.finale, bool(u.you.more["ended"])
        sc.ship.at, sc.ship.vel = sc.space.move(her.ship.at, (0.0, 160.0, 0.0)), her.ship.vel
        yield
        yield
        seen["over"] = game.go_over(c), u.ship is c, [o and o.kind for o in u.on_pads(c)]
        yield from _made(game, 900)
        out = next(o for o in u.you.ships if o.kind == "scout")
        seen["pocket"] = u.pocket(c), sc.beam_out(out), u.pocket(c), out.aboard
        game.open("Prometheus")
        yield
        yield
        yield "pro_page"
        game.shut()
        seen["gun"] = game.man_gun("starboard"), sc.manned, bool(sc.seat)
        yield
        yield
        game.trick()
        seen["up"] = sc.manned
        game._aboard()
        for _ in range(200):
            yield
            if game.deck is not None:
                break
        yield from _made(game, 900)
        d = game.deck
        spots = {s.what: s for s in d.spots}
        seen["spots"] = sorted(spots)
        for name, at in (("deck", ((-4, 86), 20)), ("bar", ((-26, 8), 20)), ("home", ((21, 40), 130))):
            d.at, d.yaw, d.pitch = at[0], math.radians(at[1]), -0.05
            for _ in range(3):
                yield
            yield from _made(game, 900)
            yield f"pro_{name}"
            seen[name] = d.inn.where(*d.at).kind
        game._flag_use(spots["gun port"])
        yield
        seen["seat"] = game.mode, sc.manned
        game.trick()
        yield
        seen["back"] = game.mode, game.deck is d
        small = u.on_pads(c)[1]
        game.switch_to(small)
        for _ in range(6):
            yield
        seen["off"] = u.ship is small, game.mode, u.on_pads(c)[1]
        again = type(u).from_dict(json.loads(json.dumps(u.to_dict())))
        seen["kept"] = again.prometheus().kind == P.KIND and again.you.more["ended"] == u.you.more["ended"]
    _pictures(VOYAGE, play, "voyage", 8000, size=(640, 360))
    check("voyage: the Prometheus comes to whoever beat the grey", seen["met"] == ("follow", True, "menu"), seen)
    check("voyage: that's an end, but not the end", seen["on"] == ("play", None, True), seen)
    check("voyage: ships stand on her deck", seen["over"] == (True, True, ["corvette", "fighter", None]), seen)
    check("voyage: and are beamed out of her pocket", seen["pocket"] == ((1, 200), "", (0, 200), 0), seen)
    check("voyage: her guns are taken, and left", seen["gun"][0] and seen["gun"][1] and not seen["up"], seen)
    check("voyage: or taken on foot, and it's back to the room", seen["seat"][0] == "fly" and seen["seat"][1]
          and seen["back"] == ("aboard", True), seen)
    check("voyage: she has a deck, a bar and quarters to walk about in", [seen[k] for k in (
        "deck", "bar", "home")] == ["flightdeck", "embers", "home"] and {"gun port", "gun starboard"} <= set(
            seen["spots"]), seen)
    check("voyage: a fighter's flown off her deck", seen["off"] == (True, "fly", None), seen)
    check("voyage: a save keeps her", seen["kept"], seen)
    for name in ("end", "page", "deck", "bar", "home"):
        a = pngio.read_png(_voyage(f"pro_{name}"))[:, :, :3].astype(float)
        check(f"voyage: Prometheus's {name} drawn", a.std() > 6.0, a.std())


def test_voyage_radar():
    """A space game: the radar, boxes round the ships in the colours of their sides, those out of view along the
    edge, and arrows to the target and to where you're going."""
    from andopy_gui.maker import cosmos_radar
    seen, boxes = {}, []

    def play(view, g):
        from procibattle import deepspace as ds
        game = g["game"]
        yield
        yield from _set_out(g, "pilot")
        yield from _made(game)
        u, sc = game.u, game.sc
        game._leave()
        p = next(p for p in u.spots() if p.dock)
        sc.enter(u.you.system, at=ds.add(p.at, (0.0, 3000.0, -22000.0)), ahead=(0.0, -0.1, 1.0))
        game.pic.arrive(sc)
        game._moved()
        game.parked, game.mode, game.view = False, "fly", "chase"
        sc.trouble = 1.0e9
        sc.movers.clear()
        u.you.likes["combine"] = -0.9

        def put(kind, side, way, name):
            m = sc._mover(kind, side, sc.space.move(sc.ship.at, ds.qturn(sc.ship.q, way)), sc.ship.ahead, name,
                          mode="park")
            m.goal = m.ship.at
            return m

        put("corvette", "combine", (-200.0, 60.0, 900.0), "Ahead")
        put("corvette", "league", (-900.0, 150.0, 2600.0), "Watch")
        put("corvette", "you", (150.0, 60.0, 600.0), "Mine")
        behind = put("frigate", "combine", (-6000.0, 0.0, -6000.0), "Behind")  # (that's to the right)
        for i in range(3):
            put("fighter", "combine", (6000.0, 100.0 * i, -6000.0), f"Left {i}")
        game.course = ("place", p.id)
        sc.target = behind.id
        for _ in range(3):
            yield
        yield from _made(game, 900)
        game.line, game.msg_t = None, 0.0                # (no words over the boxes)
        box, game._box = game._box, lambda dl, x, y, r, colour, *a, **kw: (
            boxes.append((x, y, r, colour)), box(dl, x, y, r, colour, *a, **kw))
        yield "radar"
        del game._box
        w = game.shape[0]
        seen["kept"] = game.kept[0] > w / 2
        left = [h for h in game.crowds if h[0] < w / 2]
        seen["crowd"] = len(left) <= 2 and sum(h[5] for h in left) >= 3
        seen["stands"] = {c.name: c.stand for c in game.contacts if c.name in ("Ahead", "Watch", "Mine", "Behind")}
        seen["goal"] = game._aim_of_it()[0] == game.course_name()
        game.hits = {"m"}
        game._scope_step(0.0)
        game.hits = set()
        for _ in range(200):
            sc.trouble = 1.0e9
            game.frame_begin(1 / 30)
            if sc.pinged:
                break
        seen["ping"] = sc.pinged > 50, game._scope_step(0.0)
        yield
        yield "radar_ping"
    _pictures(VOYAGE, play, "voyage", 6000, size=(640, 360))
    check("voyage: whose side they're on", seen["stands"] == {
        "Ahead": "foe", "Watch": "neutral", "Mine": "yours", "Behind": "foe"}, seen)
    check("voyage: what's behind you to the right is marked on the right", seen["kept"], seen)
    check("voyage: ships out of view crowd together at the edge", seen["crowd"], seen)
    check("voyage: where you're going", seen["goal"], seen)
    check("voyage: a tap on the radar scans", seen["ping"] == (True, False), seen)
    a = pngio.read_png(_voyage("radar"))[:, :, :3].astype(int)
    most = {}
    for x, y, r, colour in boxes:                        # (a line that's between two pixels is fainter, not greyer)
        x0, y0, x1, y1 = (int(v) for v in (max(0, x - r - 2), max(0, y - r - 2), x + r + 3, y + r + 3))
        part, i = a[y0:y1, x0:x1], int(np.argmax(colour))
        tint = (part[:, :, i] - np.delete(part, i, 2).max(2) > 25).sum()
        most[colour] = max(most.get(colour, 0), tint / (8 * r * (1.0 if r < 17 else 0.55)))
    got = [round(float(most.get(cosmos_radar.COLOURS[who], 0.0)), 2) for who in ("foe", "yours")]
    check("voyage: red and green boxes", min(got) > 0.25, (got, len(boxes)))


def test_prizes():
    """The fun hall's nickel and rainbow cube (andopy_gui.prizes): what's kept, and what a death and a level ask."""
    from andopy_gui import prizes
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "new", "hub_prizes.json")
        a, b = prizes.Shelf(path), prizes.Shelf(path)
        check("prizes: nothing at first", (a.nickels, a.cube, a.toys) == (0, 0, {}) and not a.spend("nickel"))
        check("prizes: won, and there for the next game", a.win("nickel") and a.win("cube") and a.win("duck")
              and (b.read().nickels, b.cube, b.toys) == (1, 27, {"duck": 1}))
        check("prizes: spent in one, gone in the other", b.spend("nickel") and not a.spend("nickel"))
        check("prizes: 27 levels, and then no more", all(a.spend("cube") for _ in range(27)) and not a.spend("cube"))
        with open(path, "w") as f:
            f.write('{"nickels": "many"')
        check("prizes: a spoilt file is no prizes", a.read().nickels == 0)
        check("prizes: 27 little cubes, the hidden one last", len(set(prizes.ORDER)) == 27
              and prizes.ORDER[-1] == (0, 0, 0) and prizes.LEFT(1) == ((0, 0, 0), ) and len(prizes.LEFT(27)) == 27)
        real, prizes._shelf = prizes._shelf, a
        try:
            said = []
            die, live = lambda: said.append("die"), lambda: said.append("live")
            check("prizes: no nickel, no question", not prizes.death(die, live) and said == ["die"])
            a.win("nickel")
            check("prizes: not with friends", not prizes.death(die, live, True) and a.read().nickels == 1)
            check("prizes: asked once, however often it's said", prizes.death(die, live) and prizes.death(die, live)
                  and prizes.frozen() and len(said) == 2)
            prizes.answer(False)
            check("prizes: no keeps it", said[2:] == ["die"] and a.read().nickels == 1 and not prizes.frozen())
            prizes.death(die, live)
            prizes.answer(True)
            check("prizes: yes spends it", said[3:] == ["live"] and a.read().nickels == 0)
            prizes.levels(lambda: die)
            check("prizes: no cube, no clearing", not prizes.use_cube() and prizes.clears() is None)
            a.win("cube")
            check("prizes: one little cube for a level", prizes.use_cube() and a.read().cube == 26 and len(said) == 5)
            prizes.levels(lambda: None)
            check("prizes: nothing to clear, nothing spent", not prizes.use_cube() and a.read().cube == 26)
        finally:
            prizes._shelf = real
            prizes.levels(None)


def _spend():
    """No nickel or cube left, for the tests that come after."""
    from andopy_gui import prizes
    mine = prizes.shelf()
    mine.nickels = mine.cube = 0
    mine.keep()


def _prized(example, begin, kill, alive, cleared=None):
    """A game of examples with two nickels and a whole cube: killed and bought back, killed and let go, and (cleared)
    a level cleared from the pause. begin(g): a generator, till it's played."""
    from andopy_gui import prizes
    seen, name = {}, example.split(".")[0]

    def drive(view, g):
        shelf = prizes.shelf()
        shelf.win("nickel")
        shelf.nickels, shelf.cube, shelf.toys = 2, 27, {}
        shelf.keep()
        yield from begin(g)
        for _ in range(3):
            yield
        if cleared is not None:
            prizes.playing = False
            clear = prizes.clears()
            seen["offered"] = clear is not None
            seen["used"] = prizes.use_cube(), shelf.read().cube
            for _ in range(3):
                yield
            seen["cleared"] = cleared(g)
            yield from begin(g)
            for _ in range(3):
                yield
        for say in (True, False):
            kill(g)
            for _ in range(200):
                yield
                if prizes.asking():
                    break
            seen["asked", say] = prizes.asking()
            for _ in range(24):                          # (nothing goes on meanwhile, and nothing's fired at)
                yield
            prizes.answer(say)
            for _ in range(4):
                yield
            seen["alive", say] = alive(g)
        seen["left"] = shelf.read().nickels

    random.seed(3)
    harness.run(example, frames=4000, drive=drive)
    prizes.levels(None)
    _spend()
    check(f"{name}: the end of it asks for the nickel", seen["asked", True] and seen["asked", False], seen)
    check(f"{name}: yes, and you're up again", seen["alive", True], seen)
    check(f"{name}: no, and it's over, the nickel kept", not seen["alive", False] and seen["left"] == 1, seen)
    if cleared is not None:
        check(f"{name}: the cube clears a level", seen["offered"] and seen["used"] == (True, 26) and seen["cleared"],
              seen)


def _state(*which):
    return lambda g: g["game"]["state"] in which


def _prize_ready(call):
    def begin(g):
        call(g)
        for _ in range(1500):
            yield
            if g["game"].get("state") == "play":
                return
    return begin


def test_carried():
    """The hub's bag (andopy_gui.carried): what's kept of it, what a line hits, and what charms do."""
    from andopy_gui import carried
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "new", "hub_bag.json")
        a = carried.Bag(path)
        check("carried: nothing at first", a.things == [] and a.out is None)
        a.things = [carried.weapon("rifle", "cut", 5), carried.weapon("knife", "league"), carried.charm("strength")]
        a.take_out(a.things[1])
        check("carried: kept", a.keep() and carried.Bag(path).things == a.things)
        b = carried.Bag(path)
        check("carried: and what's in the hand", b.out is b.things[1])
        check("carried: five shots, and no more", [b.spend(b.things[0]) for _ in range(6)] == [True] * 5 + [False]
              and b.spend(b.things[1]))
        with open(path) as f:
            text = f.read()
        for bad in (text.replace('"rifle"', '"cannon"'), text.replace("0.22", "NaN"), text.replace("75.0", "1e999")):
            with open(path, "w") as f:
                f.write(bad)
            check("carried: what makes no sense is left out", len(carried.Bag(path).things) == 2, bad)
        with open(path, "w") as f:
            f.write('{"things": 3')
        check("carried: a spoilt file is an empty bag", carried.Bag(path).things == [])
        wall = lambda p: p[2] < -5.0  # noqa: E731
        foes = [("near", (0.1, 0, -3), 0.5), ("far", (0, 0, -9), 0.5), ("behind", (0, 0, 4), 0.5)]
        d, foe = carried.first((0, 0, 0), (0, 0, -1), 20.0, wall, foes)
        check("carried: the first along the way", foe == "near" and 2.4 < d < 2.6, d)
        d, foe = carried.first((0, 0, 0), (0, 0, -1), 20.0, wall, foes[1:])
        check("carried: nobody through a wall", foe is None and 5.0 <= d < 5.2, d)
        check("carried: nor what's behind", carried.first((0, 0, 0), (0, 0, -1), 2.0, wall, foes) == (None, None))
        real, carried._bag, was = carried._bag, carried.Bag(os.path.join(folder, "b.json")), carried.here
        carried.here = False
        try:
            os.environ.pop("ANDOPY_HUB", None)
            check("carried: nothing without the hub", not carried.give(carried.charm("pace")) and carried.pace() == 1.0)
            os.environ["ANDOPY_HUB"] = "1"
            carried.earned("Good Dog")
            check("carried: an achievement's a charm", len(carried.bag().charms) == 1)
            check("carried: which does nothing in the bag", carried.strength() * carried.pace() * carried.soak() == 1.0)
            carried.bag().things = [dict(carried.charm(k), on=True) for k in carried.CHARMS]
            check("carried: worn, it does", carried.strength() > 1.2 and carried.pace() > 1.2 and carried.soak() < 0.8)
        finally:
            os.environ.pop("ANDOPY_HUB", None)
            carried._bag, carried.here = real, was


def _pieces(folder):
    """A folder of things made by hand, with a wand in it, and the wand."""
    from andopy_gui import pieces
    from procibattle import clay
    os.environ[pieces.FOLDER] = folder
    p = clay.Piece("tin wand", {"wood": ("composite", (0.4, 0.24, 0.13)), "glow": ("lit", (0.3, 0.9, 1.0), 3.0)},
                   grid=0.006, use="weapon")
    a = p.part("body")
    a.can((0, 0, 0.12), (0.014, 0.014, 0.46), "wood", turn=(0, 90, 0))
    a.ball((0, 0, 0.38), (0.04, 0.04, 0.04), "glow")
    return pieces.Shelf(folder), p


def test_pieces():
    """What's made by hand (andopy_gui.pieces): kept as a program, sent to a friend, and what's not to be let in."""
    import json
    import zlib
    from andopy_gui import carried, pieces
    from procibattle import clay
    with tempfile.TemporaryDirectory() as folder:
        shelf, wand = _pieces(os.path.join(folder, "mine"))
        path = shelf.keep(wand, "Robin")
        check("pieces: kept", shelf.names == ["tin wand"] and os.path.basename(path) == "tin_wand.py", shelf.names)
        same = shelf.open("tin wand")
        check("pieces: and the same again", same.text() == wand.text() and shelf.cards["tin wand"]["mine"])
        # a program that's changed by hand is what's opened
        with open(path) as f:
            text = f.read()
        with open(path, "w") as f:
            f.write(text.replace("0.4, 0.24, 0.13", "0.9, 0.24, 0.13"))
        other = pieces.Shelf(shelf.where)
        check("pieces: a changed program counts", other.open("tin wand").colours["wood"][1][0] == 0.9)
        # to a friend, and from one
        parcel = pieces.pack(wand, "Robin")
        check("pieces: a parcel's small", len(parcel) < 1500, len(parcel))
        piece, card = pieces.unpack(parcel)
        check("pieces: a parcel", piece.text() == wand.text() and card["by"] == "Robin" and card["mine"], card)
        theirs = pieces.Shelf(os.path.join(folder, "theirs"))
        name, _ = theirs.take_in(parcel)
        name2, _ = theirs.take_in(parcel)
        check("pieces: let in, once", name == name2 == "tin wand" and theirs.names == ["tin wand"], theirs.names)
        d = json.loads(zlib.decompress(parcel))
        stranger = clay.strip(wand, "Robin", bytes(range(32)))
        _, card = pieces.unpack(zlib.compress(json.dumps(stranger).encode()))
        check("pieces: somebody else's by the same name", card["borrowed"] and not card["mine"] and not card["known"],
              card)
        name, _ = theirs.take_in(zlib.compress(json.dumps(stranger).encode()))
        check("pieces: is another", name == "tin wand 2" and len(theirs.names) == 2, theirs.names)

        def spoilt(what):
            try:
                pieces.unpack(what)
            except clay.ClayError:
                return True
            return False
        changed = json.loads(json.dumps(d).replace("tin wand", "tin wond"))
        check("pieces: not one that's been changed", spoilt(zlib.compress(json.dumps(changed).encode())))
        check("pieces: nor nonsense", all(spoilt(q) for q in (b"", b"x" * 40, zlib.compress(b"[1]"), zlib.compress(
            b"{}"), zlib.compress(b"[" * 100000), parcel[:-30], zlib.compress(bytes(pieces.MOST + 9)))))
        # one that's only put in the folder
        with open(os.path.join(theirs.where, "gift.clay"), "w") as f:
            json.dump(d, f)
        theirs.look()
        theirs.open("gift")
        with open(theirs.path("gift")) as f:
            check("pieces: its program's written here", f.read() == wand.text("Robin"))
        # in the bag, and worn
        it = carried._sound_item(pieces.weapon(wand, "pistol"))
        check("pieces: a weapon", it["look"]["maker"] == "craft" and carried.glow_of(it)[2] == 1.0 and it["long"],
              it)
        it["look"]["glow"] = ["x"]
        check("pieces: its look is checked", carried._sound_item(it) is None)
        check("pieces: what isn't there has none", pieces.model("nobody") is None and pieces.model("tin wand"))
        from procibattle.hifi import people
        who = people.make("human", "civilian", 7, 1.0)
        hat = clay.Piece("hat", {"red": ("paint", (0.7, 0.1, 0.1))}, grid=0.02, use="outfit")
        hat.part("cap").ball((0, 1.62, 0), (0.12, 0.08, 0.12), "red")
        gloves = hat.part("hands")
        for x in (-1, 1):
            gloves.ball(who.joints[people.AT["hand.l"]] * (x, 1, 1), (0.07, 0.07, 0.07), "red")
        a = pieces.body(hat, who)
        on, want = set(a["bones"][:, 0].astype(int).tolist()), {people.AT[n] for n in ("head", "hand.l", "hand.r")}
        check("pieces: clothes go with the bones they're on", on == want, (on, want))
    os.environ.pop(pieces.FOLDER)


def _armed(example, begin, foes, before):
    """A game of examples, opened from the hub with a rifle, a knife and grenades in the bag: each does its work, and
    the game's own is in the hand again after it. foes(g): how much health its foes have, all of them; before(g): stands
    one before the player, and looks at it."""
    from andopy_gui import carried, pieces
    seen, name = {}, example.split(".")[0]
    folder = tempfile.mkdtemp()
    shelf, wand = _pieces(folder)
    shelf.keep(wand)

    class Pictures(dict):
        """Says that there's one to be taken, of the frame that's next, when it's asked for."""
        next = None

        def __bool__(self):
            return True

        def __contains__(self, n):
            return self.next is not None

        def __getitem__(self, n):
            took, self.next = self.next, None
            return shot(f"{name}_carried_{took}.png")
    pictures = Pictures()

    def drive(view, g):
        b, arms = carried.bag(), g["arms"]
        b.things = [carried.weapon(*q) for q in (("rifle", "league"), ("knife", "cut"), ("grenade", "engine"))]
        b.things[1] = pieces.weapon(wand, "blade")       # (made by hand)
        b.out = b.things[0]
        yield from begin(g)
        for kind, q in zip(("rifle", "knife", "grenade"), b.weapons):
            before(g)
            b.take_out(q)
            for _ in range(8):
                yield
            before(g)
            pictures.next = kind
            was, full = foes(g), q["shots"]
            arms.wait = 0.0
            for _ in range(60):
                before(g)                                # (it comes nearer, and is followed)
                g["ctl"].buttons.add(1)
                yield
                if arms.bolts:
                    pictures.next = kind
                if foes(g) < was:
                    break
            g["ctl"].buttons.discard(1)
            seen[kind] = foes(g) < was, full is None or q["shots"] < full, arms._at is not None
            for _ in range(12):
                yield
        b.weapons[0]["shots"] = 0
        b.take_out(b.weapons[0])
        before(g)
        yield
        arms.wait, arms._was = 0.0, False
        seen["empty"] = not arms.fire(b.out) and "Empty" in carried._note
        carried.showing = True
        yield
        yield
        pictures.next = "bag"
        yield
        yield
        carried.showing = False
        yield
        arms.away()
        yield
        seen["away"] = arms.out is None and b.out is None
        b.take_out(b.weapons[0])
        for _ in range(6):
            yield

    random.seed(3)
    os.environ["ANDOPY_HUB"] = "1"
    try:
        harness.run(example, frames=4000, drive=drive, save=pictures)
    finally:
        os.environ.pop("ANDOPY_HUB", None)
        os.environ.pop(pieces.FOLDER, None)
        shutil.rmtree(folder, ignore_errors=True)
        carried.bag().things, carried.bag().out = [], None
        carried.bag().keep()
    check(f"{name}: the hub's weapons hurt its foes", all(seen[k][0] for k in ("rifle", "knife", "grenade")), seen)
    check(f"{name}: by shots", all(seen[k][1] for k in ("rifle", "knife", "grenade")), seen)
    check(f"{name}: they're seen", all(seen[k][2] for k in ("rifle", "knife", "grenade")) and seen["empty"]
          and seen["away"], seen)


def test_carried_crypts():
    """The hub's weapons in Crypt Crawler and the Ashen Spiral."""
    def crypt(g):
        for old in ("loader", "ward"):
            g["game"].pop(old, None)
        g["game"].update(state="loading", loading=("crypt", 3, 1), hp=100, hard=1, gold=0)

    def before(g):
        s = g["game"]
        foe = s["foes"][0]
        s["foes"] = [foe]
        foe.update(hp=60.0, state="chase")
        for k in range(16):                              # (whichever way there's room)
            a = k * math.pi / 8
            to = s["pos"] + np.array((-math.sin(a), 0.0, -math.cos(a))) * 1.5
            if g["line_of_sight"](s["pos"] + (0, 1, 0), to + (0, 1, 0)):
                break
        foe["pos"] = to
        s["yaw"], s["pitch"], s["ward"] = math.degrees(a), 0.0, s.get("ward")
        tall = (foe.get("rig") or g["foe_rig"](foe["kind"])).bounds[1][1] * foe.get("scale", 1.0)
        s["pitch"] = -math.degrees(math.atan2(g["EYE"] - tall * 0.5, 1.5))
        if "hp" in s:
            s["hp"] = 100
        else:
            g["run"]["hp"] = g["max_hp"]()
    total = lambda g: sum(q["hp"] for q in g["game"]["foes"])  # noqa: E731
    _armed("fps_crypt.py", _prize_ready(crypt), total, before)
    _armed("ashen_spiral.py", _prize_ready(lambda g: g["start_run"]()), total, before)


def test_carried_blockhaven():
    """The hub's weapons in Blockhaven."""
    def before(g):
        s, w = g["game"], g["game"]["world"]
        s["hp"], s["clock"] = 20.0, 0.4
        x, z = (int(math.floor(c)) for c in s["pos"][[0, 2]])
        y = w.top(x, z)
        for dx in range(-2, 3):                          # (a clearing, whatever grew there)
            for dz in range(-4, 2):
                for dy in range(1, 6):
                    w.set(x + dx, y + dy, z + dz, 0)
                w.set(x + dx, y, z + dz, "stone")
        s["pos"], s["vel"] = np.array((x + 0.5, y + 1.01, z + 0.5), np.float32), np.zeros(3, np.float32)
        s["mobs"] = []
        g["spawn_mob"]("zombie", s["pos"] + (0, 0, -1.6))
        s["mobs"][0]["hp"] = 60.0
        s["yaw"], s["pitch"] = 0.0, -8.0
    _armed("voxel_survival.py", _prize_ready(lambda g: g["game"].update(
        state="loading", loader=g["procgen"].Loader(g["new_world"](5), "x"))),
        lambda g: sum(m["hp"] for m in g["game"]["mobs"]), before)


def test_blockhaven_headset():
    """Blockhaven in a headset: what you hold is in your hand; a pickaxe swung into a block breaks it, a sword hits who
    it's swung through, and held across it stops blows and arrows."""
    from andopy_gui import vr
    seen = {}

    def play(view, g):
        head = vr.Pretend(size=(480, 480))
        st = vr.start(view, head, samples=1)
        st.world.want = True
        s = g["game"]

        def hand(tipped, turned=0.0, at=(0.1, -0.35, -0.3)):
            head.grip[1] = head.aim[1] = vr.Pose(at, vr.turned(turned, tipped))

        def wait(seconds):
            t = st.time
            while st.time - t < seconds:
                s["clock"], s["hp"] = 0.4, 20.0
                yield

        def swing(a, b, seconds=0.25):
            """From one angle to another, and there it stays a moment."""
            t = st.time
            while (k := (st.time - t) / seconds) < 1.0:
                hand(*(p + (q - p) * k for p, q in zip(a, b)))
                yield
            hand(*b)
            yield from wait(0.15)

        try:
            yield
            hand(0.0)
            s.update(state="loading", loader=g["procgen"].Loader(g["new_world"](5), "x"))
            while s["state"] != "play":
                yield
            w = s["world"]
            x, z = (int(math.floor(c)) for c in s["pos"][[0, 2]])
            y = w.top(x, z)
            for dx in range(-5, 6):                      # (a clearing, whatever grew there)
                for dz in range(-5, 6):
                    for dy in range(1, 6):
                        w.set(x + dx, y + dy, z + dz, 0)
                    w.set(x + dx, y, z + dz, "stone")
            s["pos"], s["vel"] = np.array((x + 0.5, y + 1.01, z + 0.5), np.float32), np.zeros(3, np.float32)
            s["mobs"], s["spawn_t"] = [], 1e9
            way = (st.world.origin[:3, :3] @ (0.0, 0.0, -1.0)).round().astype(np.float32)        # where the seat faces
            s["inv"][:3] = [["wood_pickaxe", 1], ["iron_sword", 1], ["bread", 2]]
            s["sel"], rock = 0, (x + int(way[0]), y + 2, z + int(way[2]))
            w.set(*rock, "stone")
            s["pos"] -= way * 0.2
            yield from wait(1.0)
            b = st.blows
            seen["armed"] = st.world.armed, b.on, [round(float(np.linalg.norm(e)), 2) for e in b.ends]
            yield "hand.png"
            yield from swing((40.0,), (38.0,), 0.3)
            seen["still"] = s["mine"] is None and w.block(*rock).name == "stone"
            blows_ = 0
            while w.block(*rock).name == "stone" and blows_ < 12:
                yield from swing((20.0,), (-75.0,))
                if blows_ == 0:
                    seen["chipped"] = s["mine"] is not None and s["mine"][0] == rock
                    yield "chip.png"
                blows_ += 1
                yield from swing((-75.0,), (20.0,), 0.5)
            seen["broken"] = w.block(*rock).name, blows_, len(s["drops"]) + g["count"]("cobblestone")
            s["sel"] = 1
            g["spawn_mob"]("zombie", s["pos"] + way)
            m = s["mobs"][0]

            def put():
                m.update(pos=s["pos"] + way, hp=60.0, cool=99.0, vel=np.zeros(3, np.float32))
            put()
            hand(-70.0, -60.0)
            yield from wait(0.6)
            put()
            yield from swing((-70.0, -60.0), (-70.0, 60.0), 0.3)
            seen["cut"] = m["hp"]
            yield "cut.png"

            def theirs(tipped, turned, at):
                """They strike: what it costs."""
                hand(tipped, turned, at)
                yield from wait(1.2)
                put()
                lost, m["cool"] = [], 0.0
                hurt, g["hurt"] = g["hurt"], lambda n, why: lost.append(n)
                for _ in range(20):
                    m["pos"] = s["pos"] + way * 0.9
                    yield
                    if lost:
                        break
                g["hurt"] = hurt
                seen.setdefault("lost", []).append(lost[:1])
            yield from theirs(-150.0, 0.0, (0.35, -0.6, -0.1))
            yield from theirs(-70.0, 75.0, (0.35, -0.3, -0.4))
            s["mobs"] = []
            mid = b.middle.astype(float)
            s["arrows"] = [{"pos": (mid + way * 3.0).astype(np.float32), "vel": way * -16.0 + np.float32((0, 0.9, 0)),
                            "t": 0.0}]
            for _ in range(12):
                yield
            seen["arrow"] = len(s["arrows"]), s["hp"]
            s["sel"] = 2
            yield from wait(0.3)
            seen["bread"] = st.world.armed, b.on
            yield "bread.png"
        finally:
            vr.stop(view)

    _pictures("voxel_survival.py", play, "haven", 20000, size=(640, 400))
    check("haven, headset: the pickaxe is in the hand", seen["armed"][:2] == (1, True), seen)
    check("haven, headset: resting, it breaks nothing", seen["still"], seen)
    check("haven, headset: a swing chips at the block it runs into", seen["chipped"], seen)
    check("haven, headset: a few break it", seen["broken"][0] == "air" and 1 <= seen["broken"][1] < 8 and
          seen["broken"][2] > 0, seen)
    check("haven, headset: a sword cuts who it goes through", 40 < seen["cut"] < 60, seen)
    check("haven, headset: a blow's felt, or stopped", seen["lost"][0] and seen["lost"][1] and
          seen["lost"][1][0] < 0.3 * seen["lost"][0][0], seen)
    check("haven, headset: an arrow's stopped", seen["arrow"] == (0, 20.0), seen)
    check("haven, headset: bread's in the hand too", seen["bread"] == (1, False), seen)


def _hands_about(head, s, game, eye):
    """For the three below: (to, wait, off): a hand to a place in the game (the left), seconds of the game's to go by,
    and where it's out of the way."""
    from andopy_gui import vr
    off = vr.Pose((-0.5, -0.9, 0.3), np.eye(3))
    head.grip[0] = head.aim[0] = off
    head.grip[1] = head.aim[1] = vr.Pose((0.5, -0.9, 0.3), np.eye(3))

    def to(p):
        q = s.world.origin[:3, :3].T @ (np.asarray(p, float) - game["pos"] - (0, eye, 0))
        head.grip[0] = head.aim[0] = vr.Pose(q, np.eye(3))

    def wait(seconds, each=None):
        t = game["time"]
        while game["time"] - t < seconds:
            if each is not None:
                each(game["time"] - t)
            yield
    return to, wait, off


def _hands_on_foes(example, begin, name, new):
    """The left hand on a crypt's foes: off till it's chosen; one wakes and is led till it's loose; a slime is carried,
    bites, and is thrown. new(g, kind, pos): a foe."""
    from andopy_gui import handson, vr
    seen = {}

    def play(view, g):
        kept = dict(vr.settings())
        vr.settings().update(people={})
        yield from begin(view, g)
        head = vr.Pretend(size=(480, 480))
        s, game = vr.start(view, head, samples=1), g["game"]
        s.world.want = True
        hurt, felt = g["hurt"], []
        g["hurt"] = lambda n, why, *a: felt.append(why)
        folk = g["folk"]
        to, wait, off = _hands_about(head, s, game, g["EYE"])
        try:
            game["foes"][:] = []
            yield from wait(0.3)
            way = s.world.origin[:3, :3] @ (0.0, 0.0, -1.0)
            at = game["pos"] + way * 0.7
            big = new(g, 1, at.copy())                  # (a skeleton)
            big.update(state="idle", t=0.0, cool=99.0, hp=1e4)
            game["foes"][:] = [big]
            posture, g["posture"].quiet = g["posture"].quiet, lambda v: 0.0      # (it's sound asleep)
            chest = lambda foe: foe["pos"] + (0, 1.1, 0) - way * 0.18            # noqa: E731
            yield from wait(0.2, lambda t: to(chest(big)))
            seen["off"] = big["state"], handson.allowed()
            to(chest(big) - way * 0.5)
            vr.keep(people={handson.afar.game(): True})
            yield from wait(0.1)
            yield from wait(0.1, lambda t: to(chest(big)))
            seen["woken"] = big["state"]
            head.squeeze[0] = 1.0
            yield
            yield
            seen["held"] = folk.how(big)
            start, had = chest(big), big["pos"].copy()
            yield from wait(1.0, lambda t: to(start - way * 0.35 * min(1.0, t)))
            yield "held.png"
            big["cool"] = 0.0                           # (it would strike, if it could)
            seen["led"] = float((had - big["pos"]) @ way), folk.how(big)
            yield from wait(0.6, lambda t: to(big["pos"] + (0, 1.1, 0) - way * 0.18))
            seen["still"] = big["state"], list(felt)
            yield from wait(1.6)
            seen["loose"] = folk.how(big)
            head.squeeze[0] = 0.0
            head.grip[0] = head.aim[0] = off
            slime = new(g, 0, game["pos"] + way * 0.6)
            slime.update(state="idle", t=0.0, cool=99.0, hp=1e4)
            felt.clear()
            game["foes"][:] = [slime]
            yield from wait(0.2)
            top = slime["pos"] + (0, 0.45, 0)
            yield from wait(0.1, lambda t: to(top))
            head.squeeze[0] = 1.0
            yield
            yield from wait(1.1, lambda t: to(top + (0, 0.9 * min(1.0, t * 2), 0)))
            seen["carried"] = folk.how(slime), float(slime["pos"][1]), len(felt)
            yield "carried.png"
            up = top + (0, 0.9, 0)
            yield from wait(0.15, lambda t: to(up + way * 4.0 * t))
            head.squeeze[0] = 0.0
            to(up + way * 0.6)
            yield
            yield
            seen["thrown"] = folk.how(slime), float(slime["pos"][1])
            head.grip[0] = head.aim[0] = off
            slime["cool"] = 99.0
            put, n = slime["pos"].copy(), 0
            while folk.how(slime) and n < 2000:
                n += 1
                yield
            seen["down"] = float(slime["pos"][1]), float((slime["pos"] - put) @ way), not g["solid"](
                *g["cell_of"](slime["pos"]))
            slime["hp"] = 1.0
            g["posture"].quiet = posture
        finally:
            g["hurt"] = hurt
            vr.settings().clear()
            vr.settings().update(kept)
            vr.stop(view)

    _pictures(example, play, name, 20000, size=(480, 300))
    check(f"{name}: off till it's chosen", seen["off"] == ("idle", False), seen)
    check(f"{name}: a touch wakes it", seen["woken"] == "chase", seen)
    check(f"{name}: it's held, and comes along", seen["held"] == "limb" and seen["led"][0] > 0.05, seen)
    check(f"{name}: and can't strike", seen["still"] == ("chase", []), seen)
    check(f"{name}: till it's loose", seen["loose"] == "", seen)
    check(f"{name}: a slime's picked up, and bites", seen["carried"][0] == "carry" and seen["carried"][1] > 0.6 and
          seen["carried"][2] == 1, seen)
    check(f"{name}: and thrown", seen["thrown"][0] == "flies" and seen["down"][0] == 0.0 and seen["down"][1] > 0.1 and
          seen["down"][2], seen)


def test_hands_on_crypt_foes():
    def begin(view, g):
        for old in ("loader", "ward"):
            g["game"].pop(old, None)
        g["game"].update(state="loading", hard=1, hp=100, gold=0, loader=g["procgen"].Loader(g["new_level"]("crypt", 3, 1), "x"))
        while g["game"]["state"] != "play":
            yield

    def new(g, kind, pos):
        return {"kind": kind, "speed": 2.0, "dmg": 6, "pos": pos, "yaw": 0.0, "hit": 0.0}
    _hands_on_foes("fps_crypt.py", begin, "crypt_hands", new)


def test_hands_on_spiral_foes():
    _hands_on_foes("ashen_spiral.py", _played(lambda g: g["start_run"]()), "spiral_hands",
                   lambda g, kind, pos: g["new_foe"](kind, pos, 1, random.Random(1)))


def test_hands_on_blockhaven():
    """Blockhaven's people and creatures under a hand: a villager turns round, trades at a tap and is led along; a fox
    is picked up and thrown; a ceratopsian won't be held."""
    from andopy_gui import handson, vr
    seen = {}

    def play(view, g):
        kept = dict(vr.settings())
        head = vr.Pretend(size=(480, 480))
        st, s, folk = vr.start(view, head, samples=1), g["game"], g["folk"]
        st.world.want = True
        vr.settings().update(people={handson.afar.game(): True})
        to, wait, off = _hands_about(head, st, s, g["EYE"])
        try:
            yield
            s.update(state="loading", loader=g["procgen"].Loader(g["new_world"](5), "x"))
            while s["state"] != "play":
                yield
            w = s["world"]
            x, z = (int(math.floor(c)) for c in s["pos"][[0, 2]])
            y = w.top(x, z)
            for dx in range(-7, 8):                      # (a clearing, whatever grew there)
                for dz in range(-7, 8):
                    for dy in range(1, 6):
                        w.set(x + dx, y + dy, z + dz, 0)
                    w.set(x + dx, y, z + dz, "stone")
            s["pos"], s["vel"] = np.array((x + 0.5, y + 1.01, z + 0.5), np.float32), np.zeros(3, np.float32)
            s["spawn_t"], s["msg_t"] = 1e9, 0.0
            way = (st.world.origin[:3, :3] @ (0.0, 0.0, -1.0)).round().astype(np.float32)

            def one(kind, far):
                s["mobs"][:] = []
                g["spawn_mob"](kind, s["pos"] + way * far)
                m = s["mobs"][0]
                m.update(timer=99.0, yaw=math.degrees(math.atan2(way[0], way[2])))       # (its back to you)
                return m
            m = one("peasant", 0.8)
            yield from wait(0.5)
            chest = lambda: m["pos"] + (0, 1.1, 0) - way * 0.22                  # noqa: E731
            yield from wait(0.5, lambda t: to(chest()))
            round_ = (m["yaw"] - math.degrees(math.atan2(way[0], way[2])) + 180) % 360 - 180
            seen["turned"] = m["talk"] > 0, abs(round_), s["msg"]
            head.squeeze[0] = 1.0
            yield from wait(0.12, lambda t: to(chest()))
            head.squeeze[0] = 0.0
            yield
            yield
            seen["trade"] = s["trade"] is m
            s["trade"] = None
            head.grip[0] = head.aim[0] = off
            yield from wait(0.2)
            to(chest())
            yield
            yield
            head.squeeze[0] = 1.0
            start, had = chest(), m["pos"].copy()
            yield from wait(1.5, lambda t: to(start + np.array((way[2], 0, way[0])) * 0.3 * min(1.0, t)))
            seen["led"] = folk.how(m), float(np.linalg.norm(m["pos"] - had)), s["trade"] is None
            yield "led.png"
            head.squeeze[0] = 0.0
            yield
            yield
            seen["let"] = folk.how(m)
            head.grip[0] = head.aim[0] = off
            m = one("fox", 0.6)
            yield from wait(0.5)
            back = m["pos"] + (0, 0.45, 0)
            yield from wait(0.1, lambda t: to(back))
            head.squeeze[0] = 1.0
            yield
            yield from wait(0.8, lambda t: to(back + (0, 0.8 * min(1.0, t * 2), 0)))
            seen["carried"] = folk.how(m), float(m["pos"][1] - s["pos"][1])
            yield "fox.png"
            up = back + (0, 0.8, 0)
            yield from wait(0.15, lambda t: to(up + way * 4.0 * t))
            head.squeeze[0] = 0.0
            to(up + way * 0.6)
            put = m["pos"].copy()
            yield
            yield
            seen["thrown"] = folk.how(m), float(m["vel"] @ way)
            head.grip[0] = head.aim[0] = off
            n = 0
            while not m["ground"] and n < 2000:
                n += 1
                yield
            seen["down"] = m["ground"], float((m["pos"] - put) @ way)
            m = one("ceratopsian", 1.1)
            yield from wait(0.3)
            to(m["pos"] + (0, 0.5, 0))
            yield
            head.squeeze[0] = 1.0
            yield from wait(0.3, lambda t: to(m["pos"] + (0, 0.5, 0)))
            seen["big"] = folk.how(m), m["angry"] <= 0, folk.hands.on[0] is m
            head.squeeze[0] = 0.0
        finally:
            vr.settings().clear()
            vr.settings().update(kept)
            vr.stop(view)

    _pictures("voxel_survival.py", play, "haven_hands", 20000, size=(480, 300))
    check("haven hands: a villager turns round, and says so", seen["turned"][0] and seen["turned"][1] > 90 and
          seen["turned"][2].startswith("Peasant:"), seen)
    check("haven hands: a tap trades", seen["trade"], seen)
    check("haven hands: led along", seen["led"][0] == "limb" and seen["led"][1] > 0.05 and seen["led"][2], seen)
    check("haven hands: and let go of", seen["let"] == "", seen)
    check("haven hands: a fox is picked up", seen["carried"][0] == "carry" and seen["carried"][1] > 0.5, seen)
    check("haven hands: and thrown", seen["thrown"][0] == "" and seen["thrown"][1] > 1.5 and seen["down"][0] and
          seen["down"][1] > 0.3, seen)
    check("haven hands: too big to hold", seen["big"] == ("", True, True), seen)


def test_prizes_crypts():
    """The nickel and the cube in Crypt Crawler and the Ashen Spiral."""
    def crypt(g):
        for old in ("loader", "ward"):
            g["game"].pop(old, None)
        g["game"].update(state="loading", loading=("crypt", 3, 1), hp=100, hard=1, gold=0)
    _prized("fps_crypt.py", _prize_ready(crypt),
            lambda g: g["game"].update(hp=0), _state("play"), _state("down"))

    def hit(g):
        g["run"].update(hp=1, second=0)
        g["prizes"].death(g["fallen"], g["risen"])
    _prized("ashen_spiral.py", _prize_ready(lambda g: g["start_run"]()), hit, _state("play"),
            lambda g: g["game"]["state"] != "play" or g["run"].get("offer") is not None)


def test_prizes_outdoors():
    """The nickel in Cinderhill Vigil, Blockhaven and Thornbury."""
    _prized("cinderhill_vigil.py", _prize_ready(lambda g: g["begin"](3)), lambda g: g["game"].update(embers=0),
            _state("play"))
    _prized("voxel_survival.py", _prize_ready(lambda g: g["game"].update(
        state="loading", loader=g["procgen"].Loader(g["new_world"](5), "x"))),
        lambda g: g["hurt"](99, "You fell"), _state("play"))

    def village(g):
        while not g["game"].get("loader") or not g["game"]["loader"].done:
            yield
        g["new_game"]("knight")
        while g["game"].get("state") != "play" or "mode" not in g["game"]:
            yield
        yield
    _prized("rpg_village.py", village, lambda g: g["game"].update(hp=0, gold=100), lambda g: g["game"]["gold"] == 100)


def test_prizes_lanternwick():
    """The nickel in Lanternwick Tales: up where you fell, with your gold."""
    def tale(g):
        g["begin"](arc="any", seed=3)
        yield
        g["game"]["ward"].up = False
        g["game"]["st"].gold = 100
    _prized("lanternwick_tales.py", tale, lambda g: g["hurt"](999, "It went badly."),
            lambda g: g["game"]["st"].gold == 100 and g["game"]["hp"] == g["game"]["max_hp"])


def test_prizes_underhum():
    """The nickel in the backrooms: the last chance gone, one wakes where it's light after all."""
    def begin(g):
        game = g["game"]
        game.go(0)
        while game.state == "loading":
            yield
        game.run.chances = 1

    def caught(g):
        r = g["game"].run
        r.shut = 0.0
        r.taken_by(None)
    was, os.environ["ANDOPY_WORKSPACE"] = os.environ["ANDOPY_WORKSPACE"], tempfile.mkdtemp(prefix="andopy-underhum-")
    try:
        _prized("underhum.py", begin, caught, lambda g: g["game"].run.state == "in" and g["game"].run.chances == 1)
    finally:
        os.environ["ANDOPY_WORKSPACE"] = was


def test_prizes_side_on():
    """The nickel and the cube in Mossmere Leap and Emberwing Sortie."""
    def leap(g):
        game = g["game"]
        game.seed, game.movers = 4, False
        game.start(0)
        for _ in range(1500):
            yield
            if game.state == "play":
                return

    def fall(g):
        game = g["game"]
        game.lives = 0
        game.lose_life()
    _prized("mossmere_leap.py", leap, fall, lambda g: g["game"].state == "play" and g["game"].hearts > 0,
            lambda g: g["game"].state == "clear")

    def fly(g):
        from procibattle import shooter
        game = g["game"]
        game.start(shooter.Run(4))
        for _ in range(1500):
            yield
            if game.state == "play":
                return

    def lose(g):
        run = g["game"].run
        run.lives, run.player.safe, run.shield = 1, 0.0, 0
        run._struck()
    _prized("emberwing_sortie.py", fly, lose, lambda g: g["game"].run.state == "play" and g["game"].run.lives > 0,
            lambda g: g["game"].run.state == "clear")


def test_prizes_cabinets():
    """The nickel and the cube on the arcade cabinets, asked on the cabinet's own screen."""
    _prized_board("mothfall", "hailguard", "ropewalk_rumble", "rindfall")


def test_prizes_cabinets_upstairs():
    _prized_board("brolly_brawl", "bookworm_bop", "paper_squadron", "pier_pressure", "shardlight")


def _prized_board(*names):
    from andopy_gui import prizes
    def pressed(view, b, sym):
        harness.key(view, sym, "down")
        for _ in range(3):
            yield
        harness.key(view, sym, "up")
        for _ in range(14):
            yield

    for name in names:
        seen = {}

        def play(view, g, seen=seen):
            b, shelf = g["board"], prizes.shelf()
            shelf.win("nickel")
            shelf.nickels, shelf.cube = 2, 27
            shelf.keep()
            while b.state == "loading":
                yield
            for _ in range(14):
                yield
            harness.key(view, "Return")
            for _ in range(30):
                yield
                if b.state == "play":
                    break

            if getattr(b.game, "mode", None) == "choose":
                b.game.choose(0)

            def at():
                ways = "night", "storm", "stage", "sheet", "round"
                return next((getattr(b.game, k) for k in ways if hasattr(b.game, k)), b.state)
            was = at()
            for _ in range(20):
                yield
            yield from pressed(view, b, "Return")
            seen["paused"] = b.state
            yield from pressed(view, b, "c")
            for _ in range(5):
                yield
            seen["cleared"] = b.state, at() - was, shelf.read().cube
            for say, k in ((True, "z"), (False, "x")):
                b.game.over = True
                for _ in range(45):
                    yield
                seen["asked", say] = b.state
                yield from pressed(view, b, k)
                for _ in range(8):
                    yield
                seen["said", say] = b.state, b.game.over, shelf.read().nickels

        harness.run(name + ".py", frames=1500, size=(480, 360), drive=play)
        _spend()
        check(f"{name}: the cube clears its level", seen["cleared"] == ("play", 1, 26), seen)
        check(f"{name}: the nickel gives one more go", seen["asked", True] == "coin"
              and seen["said", True] == ("play", False, 1), seen)
        check(f"{name}: or it's over, and the nickel's kept", seen["asked", False] == "coin"
              and seen["said", False][0] in ("scores", "letters") and seen["said", False][2] == 1, seen)


def main():
    tests = parts.chosen([v for k, v in sorted(globals().items()) if k.startswith("test_")])
    for t in tests:
        began = time.time()
        try:
            t()
            print(f"ok {t.__name__} {time.time() - began:.0f}s", flush=True)
        except Exception:
            failures.append(t.__name__)
            traceback.print_exc()
        net = sys.modules.get("andopy_gui.net")
        if net is not None and net.current() is not None:                # (the next one plays alone)
            net.current().close()
    if failures:
        print(f"{len(failures)} failure(s): " + ", ".join(failures))
        sys.exit(1)
    print(f"all {len(tests)} game tests passed")


if __name__ == "__main__":
    if sys.argv[1:] and (sys.argv[1].endswith("_guest") or sys.argv[1] == "packed"):     # (run by a test above)
        globals()[sys.argv[1]](*sys.argv[2:])
    else:
        main()
