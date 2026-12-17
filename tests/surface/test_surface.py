"""Tests andopy_surface (surface weather: snow, ice, glaze, grip) against the real C library, built here with
the system's C compiler. No GL needed: settling, shelter, slopes, heat, melting, ice on water, glaze,
queries, the cover's triangles and making a surface from a landscape or a level.

Run: python tests/surface/test_surface.py  (exits nonzero on failure; needs numpy)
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
OUT = tempfile.mkdtemp(prefix="andopy-surface-")
LIB = os.path.join(OUT, "libandopy_voxel.so")

subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O2", "-w", "-fvisibility=hidden", "-I" + CPP]
               + [os.path.join(CPP, s) for s in ("andopy_voxel.c", "andopy_voxel_model.c", "andopy_draw.c",
                                                  "andopy_surface.c")]
               + ["-o", LIB, "-lm"], check=True)
os.environ["ANDOPY_VOXEL_LIB"] = LIB
sys.path.insert(0, os.path.join(ROOT, "app", "src", "main", "python"))

import andopy_surface as sf  # noqa: E402

failures = []


def check(name, cond):
    if not cond:
        failures.append(name)
        print("FAIL", name)


def flat(n=16, cell=1.0, **kw):
    return sf.Surface(np.zeros((n, n)), cell, (0.0, 0.0), **kw)


def run(s, minutes, *args, **kw):
    """minutes of play, a second at a time (an hour of weather a minute at the default speed)."""
    for _ in range(int(minutes * 60)):
        s.step(1.0, *args, **kw)


def test_settle():
    check("library loads", sf.available())
    s = flat()
    run(s, 1, "snow", temp=-6)
    d1 = s.depth()
    check("snow settles everywhere open", (d1 > 0.01).all())
    check("an hour of snow is a few cm", 0.01 < d1.mean() < 0.15)
    run(s, 1, "blizzard", temp=-10)
    d2 = s.depth()
    check("a blizzard piles more on", d2.mean() > d1.mean() * 1.8)
    swe = s.swe.copy()
    run(s, 2, None, temp=-10, sun=0.0)
    check("snow compacts: thinner, same water", s.depth().mean() < d2.mean() * 0.95 and np.allclose(s.swe, swe))
    check("compacted snow is denser", s.dens.mean() > 0.12)
    n, deepest = s.stats(0.01)
    check("stats", n == 256 and abs(deepest - s.depth().max()) < 1e-4)
    check("warm snowfall doesn't settle", (lambda w: (run(w, 1, "snow", temp=5), w.depth().max())[1] == 0)(flat()))


def test_shelter_slope_heat():
    o = np.ones((16, 16))
    o[4:8, 4:8] = 0.0
    s = flat(open=o)
    run(s, 1, "snow", temp=-6, heat=[(12.0, 12.0, 3.0, 30.0)])
    d = s.depth()
    check("no snow under a roof", d[4:8, 4:8].max() == 0 and d[0, 0] > 0.01)
    check("sheltered_at", s.sheltered_at(5.0, 5.0) and not s.sheltered_at(0.0, 0.0))
    check("no snow by a fire", d[12, 12] == 0 and d[12, 2] > 0.01)
    ramp = np.cumsum(np.concatenate([np.zeros((16, 8)), np.full((16, 8), 2.0)], 1), 1)
    t = sf.Surface(ramp, 1.0)
    run(t, 1, "snow", temp=-6)
    check("snow slides off steep slopes", t.depth()[:, 12].max() == 0 and t.depth()[:, 3].min() > 0.01)
    run(s, 2, None, temp=-6, heat=[(2.0, 2.0, 4.0, 40.0)])
    check("a new fire melts the snow round it", s.depth()[2, 2] < 0.002 and s.depth()[14, 14] > 0.01)


def test_melt():
    s = flat()
    run(s, 1, "snow", temp=-6)
    run(s, 3, None, temp=8, sun=1.0)
    check("warm sun melts the snow", s.depth().max() == 0)
    t = flat()
    run(t, 1, "snow", temp=-6)
    run(t, 1, "rain", temp=4)
    u = flat()
    run(u, 1, "snow", temp=-6)
    run(u, 1, None, temp=4, sun=0.0)
    check("rain melts snow faster than mild air", t.swe.mean() < u.swe.mean())


def test_ice():
    g = np.zeros((16, 16))
    g[4:12, 4:12] = -1.5
    s = sf.Surface(g, 1.0, water=-0.3)
    check("unfrozen water: swim", not s.frozen_at(8.0, 8.0) and s.at(8.0, 8.0).water is not None)
    run(s, 1, None, temp=-12)
    check("ice skins over cold water", 0.003 < s.ice[8, 8] < sf.SUPPORT)
    check("no ice on land", s.ice[0, 0] == 0)
    run(s, 6, None, temp=-12)
    check("ice thickens until it holds a walker", s.frozen_at(8.0, 8.0) and s.grip_at(8.0, 8.0) < 0.1)
    check("surface_at: on the ice", abs(s.surface_at(8.0, 8.0, -1.5) - (-0.27)) < 1e-3)
    thin = s.ice[8, 8]
    run(s, 1, "snow", temp=-12)
    check("snow lies on the ice", s.depth()[8, 8] > 0.01)
    check("snow on ice gives some grip back", s.grip_at(8.0, 8.0) > 0.3)
    check("Stefan's law: growth slows as it thickens", s.ice[8, 8] - thin < thin)
    run(s, 10, None, temp=10, sun=1.0)
    check("ice melts when warm", s.ice[8, 8] == 0 and not s.frozen_at(8.0, 8.0))
    w = sf.Surface(g, 1.0, water=-0.3)
    run(w, 1, "snow", temp=-6)
    check("snow on open water melts in", w.depth()[8, 8] == 0 and w.depth()[0, 0] > 0.01)


def test_glaze():
    s = flat()
    run(s, 1, "rain", temp=5)
    check("rain wets the ground", s.wet.min() > 0.5 and abs(s.grip_at(3.0, 3.0) - 0.85) < 1e-6)
    run(s, 1, None, temp=-6, sun=0.0)
    check("wet ground freezes to glaze", s.glaze.min() > 0 and s.grip_at(3.0, 3.0) < 0.2)
    t = flat()
    run(t, 1, "rain", temp=-3)
    check("freezing rain glazes", t.glaze.min() > 0 and t.grip_at(3.0, 3.0) < 0.2)
    run(t, 3, None, temp=8, sun=1.0)
    check("glaze melts and dries", t.glaze.max() == 0 and t.grip_at(3.0, 3.0) == 1.0)


def test_puddles():
    g = np.zeros((16, 16))
    g[6:10, 6:10] = -0.1                               # a hollow
    s = sf.Surface(g, 1.0)
    run(s, 5, "snow", temp=-6)
    check("no puddles in the cold", s.puddles() == 0 and s.at(8.0, 8.0).puddle == 0)
    run(s, 13, None, temp=8, sun=0.2)
    check("melting snow soaks the ground, then stands in puddles", s.depth().max() == 0 and s.puddles() > 100)
    hollow, level = s.at(8.0, 8.0).puddle, s.at(2.0, 2.0).puddle
    check("puddles run down into hollows", hollow > 0.04 and hollow > 3 * level)
    check("a puddle's grip", s.at(8.0, 8.0).grip == 0.75)
    m = s.mesh("puddles")
    check("puddle triangles, see-through, on the water", len(m) and m[:, 9].max() < 0.9
          and abs(m[(np.abs(m[:, 0] - 8) < 1e-6) & (np.abs(m[:, 2] - 8) < 1e-6)][0, 1] - (-0.1 + hollow + 0.01)) < 1e-3)
    st = s.state()
    check("puddles are saved", "pool" in st and st["pool"].max() > 0)
    t = sf.Surface(g, 1.0)
    t.restore(st)
    run(s, 3, None, temp=12, sun=1.0)
    check("the sun dries the shallow ones first", s.puddles() < 40 and s.at(8.0, 8.0).puddle > 0)
    run(t, 2, None, temp=-8)
    check("puddles freeze into glaze", t.at(8.0, 8.0).grip < 0.2 and t.glaze[8, 8] > 0
          and t.pool[8, 8] < hollow)
    u = flat()
    run(u, 1, "rain", temp=5)
    run(u, 2, "storm", temp=8, sun=0.0)
    check("heavy rain puddles too", u.puddles() > 0)


def test_query():
    s = flat(cell=2.0)
    s.swe[:, :8], s.dens[:, :8] = 0.01, 0.1
    q = s.query([(4.0, 4.0), (15.0, 4.0), (-10.0, 0.0), (100.0, 100.0)])
    check("query shape", q.shape == (4, 6))
    check("query depth", abs(q[0, 0] - 0.1) < 1e-5)
    check("bilinear between nodes", 0.0 < q[1, 0] < 0.1)
    check("off the grid: bare", q[2, 0] == 0 and q[2, 1] == 1 and q[3, 4] < -1e29)
    check("snow grip", 0.6 < q[0, 1] < 0.85)
    d = sf.drag([0.0, 0.3, 0.5, 1.0, 5.0])
    check("drag", d[0] == 1 and d[1] > d[2] > d[3] >= d[4] == 0.25 and 0.4 < d[2] < 0.6)
    check("vehicles: a bigger knee drags less", sf.drag(0.5, knee=1.2) > sf.drag(0.5))
    c = sf.conditions("blizzard")
    check("conditions", c["temp"] < -5 and c["snowfall"] > 0 and c["wind"] > 0.5 and c["rain"] == 0)
    check("conditions: rain", sf.conditions("storm")["rain"] > 0 and sf.conditions(None)["temp"] > 0)
    st = s.state()
    s2 = flat(cell=2.0)
    s2.restore(st)
    check("state and restore", np.allclose(s2.depth(), s.depth()) and s2.version == 1)


def test_mesh():
    g = np.zeros((16, 16))
    g[4:12, 4:12] = -1.5
    s = sf.Surface(g, 1.0, water=-0.3)
    check("nothing to draw yet", len(s.mesh("snow")) == 0 and len(s.mesh("ice")) == 0)
    run(s, 1, "snow", temp=-8)
    m = s.mesh("snow", lift=0.03)
    check("snow triangles", len(m) > 0 and len(m) % 3 == 0 and m.shape[1] == 10)
    corner = m[(np.abs(m[:, 0]) < 1e-6) & (np.abs(m[:, 2]) < 1e-6)]
    check("raised by depth and lift", len(corner) and abs(corner[0, 1] - (s.depth()[0, 0] + 0.03)) < 1e-4)
    check("flat snow faces up", np.allclose(m[m[:, 0] < 3][:, 3:6], [0, 1, 0], atol=0.08))
    check("snow is white and opaque where deep", (m[:, 6:9] > 0.8).all() and m[:, 9].max() == 1.0)
    ice = s.mesh("ice")
    check("ice triangles only over the water", len(ice) > 0 and (np.abs(ice[:, 1] - (-0.28)) < 1e-4).all())
    check("ice is see-through", ice[:, 9].max() < 1.0)
    part = s.mesh("snow", region=(0.0, 0.0, 4.0, 4.0))
    check("a region draws less", 0 < len(part) < len(m) and part[:, 0].max() <= 4.0)
    tiers = np.zeros((8, 8))
    tiers[:, 4:] = 6.0
    t = sf.Surface(tiers, 1.0)
    run(t, 1, "snow", temp=-8, wind=0.0)
    mt = t.mesh("snow")
    check("no snow sheet down a wall", len(mt) and not ((mt[:, 0] > 3.0) & (mt[:, 0] < 4.0)).any())


def test_makers():
    from procibattle import landscape
    land = landscape.generate("tundra", seed=2, size=24, cell=3.0)
    s = sf.Surface.from_landscape(land)
    check("from_landscape: its vertices", s.ground.shape == land.heights.shape and s.cell == 3.0
          and s.origin == (-land.half, -land.half))
    run(s, 1, "snow", temp=-8)
    x, z = land.to_world(5, 7)
    check("from_landscape: snow follows the ground", abs(s.at(x, z).depth - s.depth()[7, 5]) < 1e-5)
    f = sf.Surface.from_function(lambda x, z: x * 0.1, (0.0, 0.0), (10.0, 4.0), cell=2.0)
    check("from_function", f.ground.shape == (3, 6) and abs(f.ground[0, 5] - 1.0) < 1e-6)
    g = sf.Surface.from_function(lambda x, z: 1.0 if x < 1 else 2.0, (0.0, 0.0), (2.0, 2.0), cell=1.0)
    check("from_function: per node", g.ground[0, 0] == 1 and g.ground[0, 2] == 2)

    class Grid:
        origin, cell = (0.0, 0.0), 0.5
        node_ix = np.repeat(np.arange(16), 16)
        node_iz = np.tile(np.arange(16), 16)
        node_y = np.zeros(256)
        walk = np.ones(256, bool)

    from procibattle.mesh import Mesh, Model
    roof = Model("roof", {})
    mesh = Mesh()
    mesh.poly([(1.0, 3.0, 1.0), (1.0, 3.0, 4.0), (4.0, 3.0, 4.0), (4.0, 3.0, 1.0)], "stone", outward=(0, 1e6, 0))
    roof.add("roof", mesh)

    class Level:
        grid, model = Grid(), roof

    lv = sf.Surface.from_level(Level(), cell=1.0)
    check("from_level: the floor", np.nanmax(lv.ground) == 0 and np.isfinite(lv.ground).sum() >= 49)
    check("from_level: a roof shelters", lv.sheltered_at(2.5, 2.5) and not lv.sheltered_at(6.5, 6.5))
    run(lv, 1, "snow", temp=-8)
    check("from_level: snow outside only", lv.at(2.5, 2.5).depth == 0 and lv.at(6.5, 6.5).depth > 0.01)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
            except Exception:
                failures.append(name)
                traceback.print_exc()
    print("FAILED: " + ", ".join(failures) if failures else "all surface tests passed")
    sys.exit(1 if failures else 0)
