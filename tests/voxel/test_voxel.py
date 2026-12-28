"""Tests andopy_voxel (the Python side) against the real C library (stb_voxel_render, stb_perlin and
stb_image), built here with the system's C compiler. No GL needed: terrain, blocks, light, fluids, rays,
movement, meshing, the shaders' source and saving.

Run: python tests/voxel/test_voxel.py  (exits nonzero on failure; needs numpy)
"""
import os
import subprocess
import sys
import tempfile
import traceback

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CPP = os.path.join(ROOT, "app", "src", "main", "cpp")
OUT = tempfile.mkdtemp(prefix="andopy-voxel-")
LIB = os.path.join(OUT, "libandopy_voxel.so")

subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O2", "-w", "-fvisibility=hidden", "-I" + CPP,
                os.path.join(CPP, "andopy_voxel.c"), os.path.join(CPP, "andopy_voxel_model.c"),
                os.path.join(CPP, "andopy_draw.c"), os.path.join(CPP, "andopy_surface.c"), "-o", LIB, "-lm"],
               check=True)
os.environ["ANDOPY_VOXEL_LIB"] = LIB
sys.path.insert(0, os.path.join(ROOT, "app", "src", "main", "python"))

import andopy_voxel as vx  # noqa: E402

failures = []


def check(name, cond, detail=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, detail)


def test_blocks():
    b = vx.default_blocks()
    check("default blocks", len(b) > 20 and b["stone"].solid and not b["water"].solid and b["glass"].solid)
    check("block props", b["stone"].hardness > 0 and b["stone"].drop == "cobblestone")
    check("texture layers", "grass_side" in b.textures())
    try:
        b.add("stone")
        check("a repeated name is refused", False)
    except vx.VoxelError:
        pass


def test_world():
    w = vx.World((64, 48, 64))
    w.generate(seed=3)
    names = {blk.name: int((w.ids == blk.id).sum()) for blk in w.blocks}
    check("generate: ground, water, trees, ore", names["stone"] > 1000 and names["grass"] > 200
          and names["log"] > 0 and names["coal_ore"] > 0, names)
    check("generate: bedrock floor", (w.ids[:, :, 0] == w.blocks.id("bedrock")).all())
    x, z = 20, 20
    y = w.top(x, z)
    check("top: on solid, under air", w.block(x, y - 1, z).solid and not w.block(x, y, z).solid)
    check("sky light outdoors", w.light_at(x, y + 1, z) == 15)
    w.fill((10, 40, 10), (12, 42, 12), "stone")
    check("fill", w.get(11, 41, 11) == w.blocks.id("stone"))
    check("roofs: rain stops on the top block", w.roofs()[11, 11] == 43 and w.roofs()[x, z] >= y)
    hit = w.raycast((11.5, 46.0, 11.5), (0, -1, 0), 10)
    check("raycast: hits the top", hit and hit.block == (11, 42, 11) and hit.before == (11, 43, 11), hit)
    pos, hits = w.move((11.5, 46.0, 11.5), (0, -10, 0))
    check("move: lands on the block", "ground" in hits and abs(pos[1] - 43.0) < 1e-3, (pos, hits))
    pos, hits = w.move((9.0, 40.0, 11.5), (2, 0, 0))
    check("move: stopped by a wall", "x" in hits and pos[0] < 9.75, (pos, hits))


def test_light():
    w = vx.World((32, 32, 32))
    w.fill((0, 0, 0), (31, 20, 31), "stone")
    w.fill((10, 10, 10), (14, 12, 14), "air")       # a closed cave
    w.step()
    check("a closed cave is dark", w.light_at(12, 11, 12) == 0)
    w.set(12, 10, 12, "torch")
    w.step()
    check("a torch lights it", w.light_at(12, 11, 12) >= 12 and w.light_at(14, 11, 14) > w.light_at(12, 11, 12) - 6)
    w.set(12, 10, 12, "air")
    w.step()
    check("taking it away darkens it", w.light_at(12, 11, 12) == 0)
    # sky and block light are kept apart, so night dims the sky but not the torches
    o = vx.World((32, 32, 32))
    o.fill((0, 0, 0), (31, 9, 31), "stone")
    o.set(5, 10, 5, "torch")
    o.step()
    check("light: two nibbles", o.sky_light_at(20, 12, 20) == 15 and o.block_light_at(20, 12, 20) == 0
          and o.block_light_at(5, 10, 5) >= 13 and int(o.light[20, 20, 12]) == 0xF0)
    for c in o.dirty_chunks((8, 8)):
        o.mesh_chunk(*c)
    check("meshed: nothing dirty", not o.dirty_chunks((8, 8)))
    o.daylight = o.day_level(0.0)
    check("night: the open ground darkens", o.light_at(20, 12, 20) == 6 and o.light_at(5, 10, 5) >= 13,
          (o.light_at(20, 12, 20), o.light_at(5, 10, 5)))
    check("night: daylight remeshes nothing (the shader draws light)", not o.dirty_chunks((8, 8)))
    check("night: brightness follows the light curve", o.brightness_at(5, 10, 5) > 4 * o.brightness_at(20, 12, 20))
    # colour and flicker: what the light texture holds, and what light_rgb gives models
    o.light_changes()
    o.set(25, 10, 25, "lava", 8)
    o.step()
    check("light changes: the relit box", o.light_changes() is not None and o.light_changes() is None)
    rgba, sky = o.light_texels(0, 0, 32, 32)
    torch, lava = rgba[5, 6, 10], rgba[25, 24, 10]
    check("texels: torch light is warm and flickers", torch[0] > torch[1] > torch[2] and torch[3] == 255, torch)
    check("texels: lava light is red-orange and flickers less", lava[0] > 2 * lava[1] and 0 < lava[3] < 128, lava)
    check("texels: sky light", sky[20, 20, 12] == 255 and sky[20, 20, 5] == 0)
    check("light source: the torch", o.blocks[_lib_source(o, 5, 11, 6)].name == "torch")
    near = [o.light_rgb((5.5, 11.5, 6.5), t / 20) for t in range(80)]
    k = [float(c[0]) for c in near]
    check("light_rgb: torch-coloured, flickering smoothly", all(c[0] > c[2] * 1.3 for c in near)
          and max(k) - min(k) > 0.05 and max(abs(a - b) for a, b in zip(k, k[1:])) < 0.05,
          (min(k), max(k), max(abs(a - b) for a, b in zip(k, k[1:]))))
    o.daylight = 15
    c = o.light_rgb((20.5, 12.5, 20.5))
    check("light_rgb: white by day in the open", abs(c[0] - c[2]) < 1e-3 and c[0] > 0.99, c)
    o.daylight = 0
    o.daylight = 15
    check("noon: sky light back", o.light_at(20, 12, 20) == 15)


def _lib_source(w, x, y, z):
    return vx._load().vx_light_source(w._w, x, y, z)


def test_sky():
    sky = vx.Sky()
    prev, jump = None, 0.0
    for k in range(2001):
        sky.at(k / 2000)
        c = np.concatenate([sky.zenith, sky.horizon, [sky.stars, sky.daylight / 4]])
        if prev is not None:
            jump = max(jump, float(np.abs(c - prev).max()))
        prev = c
    check("sky: colours change smoothly round the clock", jump < 0.02, jump)
    noon, midnight, dusk = vx.Sky(0.25), vx.Sky(0.75), vx.Sky(0.485)
    check("sky: blue by day, dark with stars at night", noon.zenith[2] > 0.8 and noon.stars == 0
          and midnight.zenith.max() < 0.05 and midnight.stars > 0.99)
    check("sky: a warm horizon at dusk", dusk.horizon[0] > dusk.horizon[2] + 0.3 and dusk.dusk > 0.5)
    check("sky: fog is the horizon, light shines down", dusk.fog == tuple(float(v) for v in dusk.horizon)
          and noon.sun[1] < 0 and midnight.sun[1] < 0)
    grey = vx.Sky(0.75, overcast=1.0)
    check("sky: overcast hides the stars", grey.stars == 0)
    # weather: smooth changes, rain waits to stop before it turns to snow, lightning, clouds on the wind
    w = vx.Sky(0.3, weather="clear", seed=2)
    covers, flashes = [], 0
    w.weather = "storm"
    for _ in range(3600):
        w.step(1 / 30)
        w.at(0.3)
        covers.append(w.cover)
        flashes += w.flash > 0.99
    check("weather: cover rises smoothly to a storm", covers[-1] > 0.97 and max(np.diff(covers)) < 0.01)
    check("weather: storms flash, and light the world", flashes >= 2)
    w.flash = 1.0
    check("weather: a flash lights the world", w.at(0.75).daylight > 0.8)
    w.weather = "snow"
    w.step(0.5)
    check("weather: rain stops before snow", not w.snow and w.precip < 1.0)
    for _ in range(1800):
        w.step(1 / 30)
    check("weather: then it snows", w.snow and w.precip > 0.6)
    check("weather: clouds drift with the wind", abs(w.drift[0] - 5.0 * (120 + 0.5 + 60)) < 0.1, w.drift)
    check("weather: rain greys the day and shortens the view", w.at(0.3).visibility < 0.7
          and vx.Sky(0.3).daylight > w.daylight)
    storm = vx.Sky(0.3, weather="storm", seed=5)
    for _ in range(30 * 120):
        storm.step(1 / 30)
    strikes = storm.take_strikes()
    check("weather: lightning comes with distances for the thunder", len(strikes) >= 5
          and all(200 < d < 9100 for d in strikes) and not storm.take_strikes(), strikes)
    rain, wind = storm.sound_levels()
    calm = vx.Sky(0.3).sound_levels()
    check("weather: storm sounds, calm by default", rain > 0.9 and wind > 0.7 and calm[0] == 0 and calm[1] < 0.2,
          (rain, wind, calm))
    w.weather = "snow"
    check("weather: snow makes no rain sound", w.sound_levels()[0] == 0.0)
    auto = vx.Sky(changes=True, seed=4)
    seen = {auto.step(5.0).weather for _ in range(2000)}
    check("weather: changes picks new weather", len(seen) >= 3, seen)


def test_fluids():
    w = vx.World((32, 16, 32))
    w.fill((0, 0, 0), (31, 2, 31), "stone")
    w.set(16, 3, 16, "water", 8)
    w.settle(400)
    wid = w.blocks.id("water")
    volume = int(w.meta[w.ids == wid].sum())
    check("water spreads", int((w.ids == wid).sum()) > 4)
    check("water is finite (no more than it started with)", 0 < volume <= 8, volume)
    check("it settles", not w.fluids_moving())
    w.set(10, 3, 10, "lava", 8)
    w.set(11, 3, 10, "water", 8)
    for _ in range(60):
        w.step()
    stone = {w.blocks.id("obsidian"), w.blocks.id("cobblestone")}
    check("water and lava make stone", any(w.get(x, 3, 10) in stone for x in range(6, 16)))
    check("fluids: a body in water", "water" in w.fluids((16.5, 3.0, 16.5)) or "water" in w.fluids((11.5, 3, 10.5)))


def test_snow():
    b = vx.default_blocks()
    w = vx.World((16, 32, 16), b)
    w.fill((0, 0, 0), (15, 9, 15), "dirt")
    w.set(3, 10, 3, "torch")
    w.set(8, 10, 8, "tall_grass")
    w.step()
    layer, snow = b.id("snow_layer"), b.id("snow")
    check("snow: settles in layers", w.snow(16 * 16 * 2) > 400 and (w.ids[:, :, 10] == layer).sum() > 150)
    check("snow: buries grass", w.get(8, 10, 8) in (layer, snow))
    check("snow: not by a torch", w.get(4, 10, 3) == 0 and w.get(3, 10, 3) == b.id("torch"))
    for _ in range(40):
        w.snow(16 * 16)
    above = (w.ids[:, :, 11] == snow) | (w.ids[:, :, 11] == layer)
    check("snow: sixteen layers make a block, and more layer on top",
          (w.ids[:, :, 10] == snow).sum() > 200 and above.sum() > 200)
    # standing on half a block of snow, stepping up onto a thinner drift
    w = vx.World((8, 16, 8), b)
    w.fill((0, 0, 0), (7, 4, 7), "dirt")
    for x in range(8):
        for z in range(4):
            w.set(x, 5, z, "snow_layer", 8)
    w.set(4, 5, 6, "snow_layer", 5)
    pos = np.array([4.0, 9.0, 2.0], np.float32)
    for _ in range(40):
        pos, hits = w.move(pos, np.array([0, -0.3, 0], np.float32))
    check("snow: stand on its top", abs(pos[1] - 5.5) < 0.01)
    pos = np.array([4.5, 5.0, 4.5], np.float32)
    for _ in range(10):
        pos, hits = w.move(pos, np.array([0, -0.1, 0.25], np.float32), step=0.6)
    check("snow: step up onto a drift", abs(pos[1] - (5 + 5 / 16)) < 0.06 and pos[2] > 6.0)
    w.mesh_chunk(0, 0)
    data, quads = w.layer_mesh()
    check("snow: its own quads, a sixteenth at a time", quads >= 33 and np.isclose(data[:, 2].max(), 5.5)
          and data.shape == (quads * 4, 9))
    w.snow(2000, melt=True)
    check("snow: melts away", not (w.ids == b.id("snow_layer")).any())
    # still water freezes over, snow settles on the ice, and it thaws back into water
    w = vx.World((16, 16, 16), b)
    w.fill((0, 0, 0), (15, 4, 15), "dirt")
    w.fill((0, 3, 0), (15, 4, 15), "water")
    w.step()
    ice, water = b.id("ice"), b.id("water")
    w.snow(16 * 16 * 4)
    check("ice: the pond freezes over", (w.ids[:, :, 4] == ice).sum() > 200 and (w.ids[:, :, 3] == water).all())
    check("ice: snow lies on it", (w.ids[:, :, 5] == b.id("snow_layer")).sum() > 100)
    pos, _ = w.move(np.array([8.0, 6.0, 8.0], np.float32), np.array([0, -1.5, 0], np.float32))
    check("ice: walk on it", pos[1] >= 5.0)
    w.set(8, 5, 8, "air")
    check("ice: slippery underfoot", w.ground(pos).name == "ice" and w.ground(pos).grip < 0.1
          and w.ground((8.5, 9.0, 8.5)) is None)
    # torches and lava melt the snow and ice near them, and nothing further off
    t = vx.World((24, 16, 16), b)
    t.fill((0, 0, 0), (23, 4, 15), "dirt")
    t.fill((0, 5, 0), (23, 5, 15), "snow")
    t.fill((0, 6, 0), (23, 6, 15), "snow_layer")
    for x in range(24):
        for z in range(16):
            t.set(x, 6, z, "snow_layer", 6)
    t.fill((0, 4, 0), (3, 4, 15), "water")
    t.fill((0, 4, 0), (3, 4, 15), "ice")
    t.set(5, 7, 8, "torch")
    t.set(20, 6, 8, "lava", 8)
    t.step()
    for _ in range(80):
        t.thaw()
        t.step()
    cold = {b.id("snow"), b.id("snow_layer"), ice}
    wet = (0, b.id("water"))
    check("thaw: torches melt the snow near them", t.get(5, 6, 8) in wet and t.get(6, 6, 8) in wet
          and t.get(5, 5, 8) in wet)
    check("thaw: no puddles by lava", all(t.get(20 + dx, y, 8 + dz) != b.id("water") for y in (5, 6)
                                          for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))))
    check("thaw: lava melts the snow round it", not any(t.get(20 + dx, 5, 8 + dz) in cold
                                                        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))))
    p = vx.World((8, 8, 8), b)
    p.fill((0, 0, 0), (7, 3, 7), "stone")
    p.set(3, 4, 3, "ice")
    p.set(4, 4, 3, "torch")
    p.step()
    for _ in range(20):
        p.thaw()
    check("thaw: and ice turns back into water", p.get(3, 4, 3) == b.id("water"))
    check("thaw: not far off", t.get(12, 6, 1) == b.id("snow_layer") and t.get(12, 5, 1) == snow
          and t.get(0, 4, 0) == ice)
    for _ in range(60):
        w.snow(16 * 16, melt=True)
    check("ice: thaws into water", not (w.ids == ice).any() and (w.ids[:, :, 4] == water).all())


def test_puddles():
    b = vx.default_blocks()
    water, layer = b.id("water"), b.id("snow_layer")
    w = vx.World((16, 16, 16), b)
    w.fill((0, 0, 0), (15, 4, 15), "dirt")
    for x in range(16):
        for z in range(16):
            w.set(x, 5, z, "snow_layer", 2)
    w.step()
    for _ in range(40):
        w.snow(16 * 16, melt=True)
    pud = (w.ids[:, :, 5] == water)
    check("puddles: melted snow leaves some", 40 < pud.sum() < 220 and not (w.ids == layer).any(),
          int(pud.sum()))
    check("puddles: a level of water", all(w.level(x, 5, z) == 1 for x, z in zip(*np.nonzero(pud))))
    for _ in range(20):
        w.step()
    check("puddles: the fluids leave them be", (w.ids[:, :, 5] == water).sum() == pud.sum()
          and not (w.ids[:, :, 6] == water).any())
    w.snow(16 * 16 * 3)
    check("puddles: snow soaks them up", (w.ids[:, :, 5] == water).sum() < pud.sum() // 3)
    w.snow(16 * 16 * 20, melt=True)
    left = (w.ids[:, :, 5] == water).sum()
    while w.dry(16 * 16):
        pass
    check("puddles: dry in the open", left > 0 and not (w.ids == water).any())
    # none under a roof by day, but a torch dries them
    r = vx.World((8, 12, 8), b)
    r.fill((0, 0, 0), (7, 3, 7), "stone")
    r.fill((0, 8, 0), (7, 8, 7), "stone")
    r.set(2, 4, 2, "water", 1)
    r.set(5, 4, 5, "water", 1)
    r.set(5, 4, 6, "torch")
    r.step()
    for _ in range(50):
        r.dry(64)
    check("puddles: by a torch, not in the dark", r.get(2, 4, 2) == water and r.get(5, 4, 5) == 0)
    o = vx.World((4, 8, 4), b)
    o.fill((0, 0, 0), (3, 3, 3), "stone")
    o.fill((0, 4, 0), (3, 4, 3), "snow_layer")
    o.puddles(0.0)
    o.snow(500, melt=True)
    check("puddles: puddles(0) turns them off", not (o.ids == layer).any() and not (o.ids == water).any())
    # a deeper pool beside it is no puddle
    p = vx.World((8, 8, 8), b)
    p.fill((0, 0, 0), (7, 3, 7), "stone")
    p.set(2, 4, 2, "water", 1)
    p.set(3, 4, 2, "water", 6)
    p.dry(5000, (2, 2, 3, 3))
    check("puddles: deeper water doesn't dry", p.get(2, 4, 2) == water)
    # drawn as a thin sheet with the layers, not as half a block of water
    m = vx.World((16, 8, 16), b)
    m.fill((0, 0, 0), (15, 3, 15), "stone")
    m.set(4, 4, 4, "water", 1)
    m.mesh_chunk(0, 0)
    data, quads = m.layer_mesh()
    check("puddles: a thin sheet", quads == 1 and np.allclose(data[:, 2], 4 + 1 / 16))
    m.set(4, 4, 4, "water", 6)
    m.mesh_chunk(0, 0)
    check("puddles: deeper water isn't", m.layer_mesh()[1] == 0)


def test_bits():
    """Little cubes: what a broken block bursts into (andopy_bits.h)."""
    b = vx.default_blocks()

    def yard(**how):
        w = vx.World((24, 16, 24), b)
        w.fill((0, 0, 0), (23, 3, 23), "stone")
        w._bits = vx.Bits(w, **how)
        return w

    def run(w, seconds, who=()):
        for _ in range(int(seconds * 60)):
            w.bits.step(1 / 60, who)

    def tops(rows):                                      # how high over the floor each one's middle is
        return rows[:, 1] - 4

    w = yard(life=30)
    w.set(12, 4, 12, "grass")
    old = w.smash(12, 4, 12)
    r = w.bits.look().copy()
    names = b.textures()
    check("bits: a block bursts", old == b.id("grass") and w.get(12, 4, 12) == 0 and len(w.bits) == len(r) == 125)
    check("bits: from where it was", (np.abs(r[:, :3] - (12.5, 4.5, 12.5)) < 0.5).all())
    check("bits: with its own textures", {names[int(i)] for i in r[:, 8]} == {"grass", "grass_side", "dirt"})
    run(w, 4)
    r = w.bits.look().copy()
    check("bits: they fall, and lie still", w.bits.awake == 0 and len(r) == 125, w.bits.awake)
    check("bits: on the floor, some on others", tops(r).min() > 0.03 and tops(r).max() < 0.5 and
          (tops(r) > 0.12).sum() > 5, (tops(r).min(), tops(r).max(), (tops(r) > 0.12).sum()))
    d = np.linalg.norm(r[:, None, :3] - r[None, :, :3], axis=2) + 9 * np.eye(len(r))
    check("bits: not in one another", d.min() > 1.6 * r[:, 3].min(), (d.min(), r[:, 3].min()))
    w.fill((8, 3, 8), (16, 3, 16), "air")                # the floor's dug away under them
    run(w, 4)
    low = tops(w.bits.look())
    check("bits: no floor, and they fall again", np.median(low) < -0.8 and low.min() > -1.0, np.median(low))
    w = yard(life=30)
    w.set(12, 4, 12, "stone")
    w.smash(12, 4, 12)
    run(w, 3)
    before = w.bits.look()[:, 0].mean()
    for k in range(90):                                  # somebody walks through
        w.bits.step(1 / 60, [((9 + k * 0.07, 4.0, 12.5), 0.3, 1.8)])
    after = w.bits.look()
    moved = after[:, 0].mean() - before
    check("bits: kicked aside", moved > 0.1 and tops(after).min() > 0, moved)
    # one's picked up, carried and thrown
    run(w, 3)
    p = w.bits.look()[0, :3].copy()
    i = w.bits.take(p)
    check("bits: taken", i > 0 and w.bits.take((3, 9, 3)) == 0)
    to = np.eye(4)
    to[:3, 3] = 6, 8, 6
    for _ in range(90):
        w.bits.hold(i, to)
        w.bits.step(1 / 60)
    check("bits: carried", np.abs(w.bits.where(i)[:3, 3] - (6, 8, 6)).max() < 0.02, w.bits.where(i)[:3, 3])
    w.bits.drop(i, (4, 1, 0))
    run(w, 2)
    m = w.bits.where(i)[:3, 3]
    check("bits: thrown", m[0] > 8 and m[1] < 4.2, m)
    # in water they float, in lava they burn, and in time they're gone
    w = yard(life=30)
    w.fill((8, 4, 8), (16, 6, 16), "water")
    w.set(12, 5, 12, "planks")
    w.smash(12, 5, 12, leave="water")
    run(w, 6)
    check("bits: they float", (tops(w.bits.look()) > 2.5).mean() > 0.9, tops(w.bits.look()).mean())
    w = yard()
    w.fill((8, 4, 8), (16, 5, 16), "lava")
    w.bits.burst((12, 6, 12), block="stone")
    run(w, 4)
    check("bits: lava has them", len(w.bits) == 0, len(w.bits))
    w = yard(life=2)
    w.bits.burst((12, 4, 12), block="glass")
    run(w, 4)
    check("bits: they go away", len(w.bits) == 0)
    # no more than there's room for; under a new block, none
    w = yard(most=300)
    n = [w.bits.burst((6 + 2 * k, 4, 12), block="dirt") for k in range(5)]
    check("bits: at most so many", len(w.bits) <= 300 and n[0] == 125, (n, len(w.bits)))
    w = yard(life=30)
    w.bits.burst((12, 4, 12), block="dirt")
    w.fill((8, 4, 8), (16, 8, 16), "stone")
    run(w, 2)
    r = w.bits.look()
    inside = [w.block(*np.floor(q[:3]).astype(int)).solid for q in r]
    check("bits: a wall where they were", not any(inside), sum(inside))
    w.fill((4, 4, 4), (4, 4, 4), "tall_grass")
    w.fill((5, 4, 4), (5, 4, 4), "snow_layer")
    n = w.bits.burst((4, 4, 4)), w.bits.burst((5, 4, 4)), w.bits.burst((3, 9, 3)), w.bits.burst((-1, 4, 3))
    check("bits: a little from plants and snow, none from air", n == (8, 25, 0, 0), n)
    bits = w.bits
    del w
    bits.world = None
    check("bits: nothing's left hanging", bits.step(0.1) >= 0)


def test_batch():
    """andopy_draw.c against the numpy it replaces, with fake GL functions that record what they're given."""
    import ctypes
    lib = vx._load()
    calls = []
    FP, P = ctypes.POINTER(ctypes.c_float), ctypes.c_void_p
    u3 = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_int, FP)(
        lambda loc, n, v: calls.append(("u3", loc, [v[i] for i in range(3 * n)])))
    u4 = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_int, FP)(
        lambda loc, n, v: calls.append(("u4", loc, [v[i] for i in range(4 * n)])))
    m4 = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_int, ctypes.c_ubyte, FP)(
        lambda loc, n, t, v: calls.append(("m4", loc, t, [v[i] for i in range(16 * n)])))
    bind = ctypes.CFUNCTYPE(None, ctypes.c_uint)(lambda a: calls.append(("bind", a)))
    draw = ctypes.CFUNCTYPE(None, ctypes.c_uint, ctypes.c_int, ctypes.c_uint, P)(
        lambda mode, n, t, off: calls.append(("draw", mode, n, t)))
    fns = [u3, u4, m4, bind, draw]
    lib.adr_init.argtypes = [ctypes.POINTER(P), ctypes.c_int]
    lib.adr_draw_list.argtypes = [ctypes.c_int, P, P, P, ctypes.c_int]
    lib.adr_draw_parts.argtypes = [ctypes.c_int] + [P] * 10
    procs = (P * 5)(*[ctypes.cast(f, P).value for f in fns])
    check("batch: init", lib.adr_init(procs, 5) == 1)
    vaos = np.array([7, 0, 9], np.uint32)
    idx = np.array([12, 6, 30], np.int32)
    tf = np.arange(27, dtype=np.float32)
    n = lib.adr_draw_list(3, vaos.ctypes.data, idx.ctypes.data, tf.ctypes.data, 5)
    check("batch: a draw list skips empty meshes", n == 2 and calls == [
        ("u3", 5, list(range(9))), ("bind", 7), ("draw", 4, 12, 0x1405),
        ("u3", 5, list(range(18, 27))), ("bind", 9), ("draw", 4, 30, 0x1405)])
    rng = np.random.default_rng(3)

    def rand_matrix():
        a = rng.normal(size=(4, 4)) * 0.3 + np.identity(4) * 1.5
        a[3] = (0, 0, 0, 1)
        return a.astype(np.float32)

    base, pv = rand_matrix(), rand_matrix()
    poses = np.array([rand_matrix(), rand_matrix()], np.float32)
    locals_ = np.array([rand_matrix(), rand_matrix()], np.float32)
    eye = np.array([3.0, 4.0, -2.0], np.float32)
    amb = rng.uniform(0.1, 1.0, (4, 4)).astype(np.float32)
    tfs = rng.normal(size=(2, 9)).astype(np.float32)
    locs = np.array([1, 2, 3, 4], np.int32)
    vaos, idx = np.array([5, 6], np.uint32), np.array([6, 12], np.int32)
    calls.clear()
    n = lib.adr_draw_parts(2, vaos.ctypes.data, idx.ctypes.data, base.ctypes.data, poses.ctypes.data,
                           locals_.ctypes.data, pv.ctypes.data, eye.ctypes.data, amb.ctypes.data, tfs.ctypes.data,
                           locs.ctypes.data)
    ok = n == 2 and len(calls) == 12
    for i in range(2):  # what VoxelModel.draw and Renderer._local work out in numpy
        placed = base.astype(np.float64) @ poses[i] @ locals_[i]
        inv = np.linalg.inv(placed)
        cam = (inv @ np.array([eye[0], eye[1], eye[2], 1.0]))[:3]
        sun = inv[:3, :3] @ np.array([amb[0, 0], amb[0, 2], amb[0, 1]])
        a = amb.astype(np.float64).copy()
        a[0, :3] = sun / np.linalg.norm(sun)
        a[3, 3] = amb[3, 3] * abs(np.linalg.det(placed[:3, :3])) ** (2.0 / 3.0)
        got = calls[6 * i:6 * i + 6]
        ok = ok and got[0][:3] == ("m4", 1, 1) and np.allclose(got[0][3], (pv @ placed).ravel(), atol=1e-4)
        ok = ok and got[1][:2] == ("u4", 2) and np.allclose(got[1][2][:3], cam, atol=1e-4)
        ok = ok and got[2][:2] == ("u4", 3) and np.allclose(got[2][2], a.ravel(), atol=1e-4)
        ok = ok and got[3][:2] == ("u3", 4) and np.allclose(got[3][2], tfs[i])
        ok = ok and got[4] == ("bind", vaos[i]) and got[5] == ("draw", 4, idx[i], 0x1405)
    check("batch: model parts get the matrices, camera, sun and fog numpy gave them", ok)


def test_mesh():
    w = vx.World((32, 24, 32))
    w.fill((0, 0, 0), (31, 4, 31), "dirt")
    w.fill((0, 5, 0), (31, 5, 31), "grass")
    (opaque, blend), t = w.mesh_chunk(0, 0)
    base = opaque[1]   # the top, and the sides at the world's edge (x = 0 and z = 0: 2 x 16 x 6)
    check("mesh: the top layer and the world's edge", base == 256 + 192 and t.shape == (3, 3), base)
    w.set(4, 6, 4, "tall_grass")
    w.set(6, 6, 6, "water", 8)
    (opaque, blend), _ = w.mesh_chunk(0, 0)
    check("mesh: plants add quads, and the ground under them stays", opaque[1] >= base + 2, opaque[1])
    check("mesh: water goes in the blended mesh, faces against the ground hidden", blend[1] == 5, blend[1])
    # shallow water is a lower slab: the ground under it must still be drawn (it showed the void)
    w.fill((10, 4, 10), (13, 5, 13), "air")
    w.fill((10, 4, 10), (13, 4, 13), "water")
    (deep, _), _ = w.mesh_chunk(0, 0)
    for x in range(10, 14):
        for z in range(10, 14):
            w.set(x, 4, z, "water", 3)
    (shallow, sb), _ = w.mesh_chunk(0, 0)
    check("mesh: the ground under shallow water stays", shallow[1] == deep[1])
    w.fill((10, 3, 10), (13, 3, 13), "water")
    (_, over), _ = w.mesh_chunk(0, 0)
    check("mesh: no floor between shallow water and the water under it", over[1] == sb[1])
    w.set(20, 6, 20, "stone")
    check("dirty chunks: the one a change touched", (1, 1) in w.dirty_chunks((8, 8)), w.dirty_chunks((8, 8)))
    lib = vx._load()
    check("shaders: GLSL ES 3.00", lib.vx_shader(0).decode().startswith("#version 300 es")
          and lib.vxm_shader(1).decode().startswith("#version 300 es"))


def test_big_model():
    """A model with more faces than the mesher's buffer holds (32768) comes out whole: every face, once."""
    lib = vx._load()
    nx, ny, nz = 44, 46, 91
    grid = np.zeros((nx, nz, ny, 4), np.uint8)
    on = np.random.default_rng(1).random((nx - 2, nz - 2, ny - 2)) < 0.5
    grid[1:-1, 1:-1, 1:-1, 3] = on * 255
    full = grid[..., 3] > 0
    faces = sum(int((full & ~np.roll(full, d, axis)).sum()) for axis in range(3) for d in (1, -1))
    m = lib.vxm_new()
    quads = lib.vxm_mesh(m, grid.ctypes.data, nx, ny, nz)
    lib.vxm_free(m)
    check("a big model fills the buffer several times over", faces > 4 * 32768)
    check("and every face of it is meshed", quads == faces)


def test_dense_chunk():
    """A chunk with more faces than the mesher's buffer (a chequered block of stone) comes out whole too."""
    w = vx.World((32, 96, 32))
    stone = w.blocks.id("stone")
    n = 0
    for x in range(1, 15):
        for z in range(1, 15):
            for y in range(2, 90):
                if (x + y + z) % 2:
                    w.set(x, y, z, stone)
                    n += 1
    (opaque, _), _ = w.mesh_chunk(0, 0)
    check("a dense chunk is meshed whole", opaque[1] == n * 6 and n * 6 > 32768, (opaque[1], n * 6))


def test_save():
    w = vx.World((32, 24, 32))
    w.generate(seed=9)
    path = os.path.join(OUT, "w.npz")
    w.save(path)
    v = vx.World.load(path)
    check("save and load", (v.ids == w.ids).all() and v.size == w.size)


def test_image():
    from procibattle import pngio
    path = os.path.join(OUT, "t.png")
    img = np.zeros((4, 6, 3), np.uint8)
    img[1, 2] = (255, 10, 20)
    pngio.write_png(path, img)
    with open(path, "rb") as f:
        rgba = vx.load_image(f.read())
    check("stb_image decodes a png", rgba.shape == (4, 6, 4) and tuple(rgba[1, 2, :3]) == (255, 10, 20))


def main():
    for t in (test_blocks, test_world, test_light, test_sky, test_fluids, test_snow, test_puddles, test_bits,
              test_batch,
              test_mesh, test_big_model, test_dense_chunk, test_save, test_image):
        try:
            t()
        except Exception:
            traceback.print_exc()
            failures.append(t.__name__)
    print("FAILED: " + ", ".join(failures) if failures else "all voxel tests passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
