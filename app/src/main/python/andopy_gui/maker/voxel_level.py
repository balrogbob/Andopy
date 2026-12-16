"""Voxel worlds as maker levels: the "voxel/world" generator makes terrain of 1 m blocks with andopy_voxel
(hills, caves, rivers, trees, ore), drawn with stb_voxel_render's shaders. Foes and chests go on the
surface, the start in the middle; the walk grid is one node per block top with headroom, and walkers step up
a block at a time.

    steps = voxel_level.build(spec)     # what world.build hands on for asset "voxel/world"
    level = procgen.Loader(steps)...    # a VoxelLevel: a world.Level whose .voxels is the andopy_voxel.World

generator: {"asset": "voxel/world", "variant": one of VARIANTS, "seed": n, "params": {"size": one of SIZES}}.
"""

import math
import random
from types import SimpleNamespace

import numpy as np

from andopy_gui.maker import world as wmod

VARIANTS = {  # andopy_voxel.World.generate settings
    "hills": dict(sea=0.38, hills=1.0, trees=1.0),
    "islands": dict(sea=0.55, hills=0.8, trees=0.8),
    "mountains": dict(sea=0.3, hills=1.7, trees=0.7),
    "plains": dict(sea=0.3, hills=0.35, trees=0.5),
    "forest": dict(sea=0.35, hills=0.9, trees=2.5),
}
SIZES = {"small": (64, 48, 64), "medium": (96, 56, 96), "large": (128, 64, 128)}
FOES = [  # name, model, health, damage, from encounter level
    ("Zombie", ("creatures/undead", "zombie"), 30, (4, 7), 1), ("Slime", ("creatures/slime", "slime"), 20, (3, 5), 1),
    ("Skeleton", ("creatures/undead", "skeleton"), 30, (4, 8), 2),
    ("Giant spider", ("creatures/bug", "giant_spider"), 40, (5, 9), 3),
    ("Wolf", ("creatures/beast", "wolf"), 35, (5, 8), 2), ("Bear", ("creatures/beast", "bear"), 70, (8, 13), 5),
]
STEP = 1.05  # metres a walker steps up or down: a block
# the environment's sky setting -> (time of day 0..1, andopy_voxel.Sky weather) (the maker draws its own rain)
SKIES = {"night": (0.75, "clear"), "dusk": (0.485, "clear"), "dawn": (0.015, "clear"), "storm": (0.3, "storm"),
         "overcast": (0.3, "cloudy")}


def nav_grid(world, agent_height=1.8):
    """A procibattle NavGrid of a voxel world: a node on every solid block with room above it (agent_height
    of blocks that aren't solid), joined to the nodes beside it within a block's step. Nodes under water or
    lava are there but not walkable."""
    from procibattle.nav import DIRS, NavGrid
    sx, sy, sz = world.size
    solid = np.zeros(256, bool)
    fluid = np.zeros(256, bool)
    for b in world.blocks:
        solid[b.id] = b.solid
        fluid[b.id] = bool(b.fluid)
    s = solid[world.ids]                        # (sx, sz, sy)
    room = int(math.ceil(agent_height))
    pad = np.concatenate([s, np.zeros((sx, sz, room), bool)], axis=2)
    floor = s.copy()
    for k in range(1, room + 1):
        floor &= ~pad[:, :, k:k + sy]
    ix, iz, iy = np.nonzero(floor)
    node_y = (iy + 1).astype(np.float32)
    above = world.ids[ix, iz, np.minimum(iy + 1, sy - 1)]
    walk = ~fluid[above]
    n = len(node_y)
    by_cell = {}
    for k in range(n):
        by_cell.setdefault((int(ix[k]), int(iz[k])), []).append(k)
    nbr = np.full((n, 8), -1)
    for k in range(n):
        x, z, y = int(ix[k]), int(iz[k]), node_y[k]
        for d, (dx, dz) in enumerate(DIRS):
            best, bd = -1, STEP
            for m in by_cell.get((x + dx, z + dz), ()):
                diff = abs(node_y[m] - y)
                if diff <= bd:
                    best, bd = m, diff
            nbr[k, d] = best
    agent = {"height": agent_height, "radius": 0.3, "max_step": STEP, "max_slope": 45.0}
    return NavGrid((0.0, 0.0), 1.0, (sx, sz), ix.astype(np.int64), iz.astype(np.int64), node_y, walk, nbr, agent)


class _NoMovers:
    parts, items = {}, []

    def step(self, dt, speed=2.0):
        pass

    def near(self, pos, radius, kind=None):
        return []

    def draw(self, r, team="blue"):
        pass


class VoxelLevel(wmod.Level):
    """A world.Level made of blocks: voxels (the andopy_voxel.World), drawn by an andopy_voxel.Renderer."""
    step_up = STEP

    def __init__(self, spec, voxels, data, grid):
        self.voxels, self.data, self.grid = voxels, data, grid
        self.model = SimpleNamespace(meta={"spots": {}})
        self.key = wmod.level_key(spec)
        self.asset = spec["generator"]["asset"]
        self.outdoor = True
        self.movers = _NoMovers()
        self.lights = []
        lo, hi = data["bounds"]
        self.bounds = (np.array(lo, dtype=np.float32), np.array(hi, dtype=np.float32))
        self.centre = (self.bounds[0] + self.bounds[1]) / 2
        self.markers = data.get("markers", [])
        self._renderer = None
        self.refresh(spec)

    def camera_reach(self, target, back, dist):
        hit = self.voxels.raycast(target, back, dist)
        return dist if hit is None else max(0.8, hit.distance - 0.3)

    def anchor(self, name):
        if isinstance(name, str) and name.startswith("spot:"):
            return self.start[0].copy()
        return super().anchor(name)

    def draw(self, r, team="blue"):
        import andopy_voxel as vx
        if self._renderer is None:
            self._renderer = vx.Renderer(self.voxels.blocks, remesh=12)
        vr = self._renderer
        frame = SimpleNamespace(width=1000.0 * r.aspect, height=1000.0)
        sky = self.spec["environment"].get("sky", "auto")
        clock, weather = SKIES.get(sky, (0.3, "clear"))
        if getattr(self, "_sky", None) is None or self._sky.weather != weather:
            self._sky = vx.Sky(weather=weather)
        self._sky.precip = 0.0
        self._sky.step(1 / 60).at(clock)
        self.voxels.daylight = vx.World.day_level(self._sky.daylight)
        vr.begin(r.camera, frame, sky=self._sky.fog, sun=self._sky.sun, daylight=self._sky.daylight,
                 fog=r.camera.far)
        vr.draw_sky(self._sky)   # the block world's own sky, stars at night, over the level's backdrop
        vr.draw_world(self.voxels)
        vr.end()
        r.resume()


def _markers(world, grid, start, enc, seed):
    """Foes and chests on the surface, away from the start, where the start can walk to."""
    if not enc.get("on", True):
        return []
    rng = random.Random(seed)
    level = int(enc.get("level", 1))
    mult = {"easy": 0.7, "normal": 1.0, "hard": 1.4}.get(enc.get("difficulty", "normal"), 1.0)
    reg = grid.regions()
    s = grid.nearest(*start[:3], radius=6.0)
    if s is None:
        return []
    tops = {}
    for k in np.nonzero(grid.walk & (reg == reg[s]))[0]:
        key = (int(grid.node_ix[k]), int(grid.node_iz[k]))
        if key not in tops or grid.node_y[k] > grid.node_y[tops[key]]:
            tops[key] = k
    far = [k for k in tops.values()
           if math.hypot(grid.node_ix[k] + 0.5 - start[0], grid.node_iz[k] + 0.5 - start[2]) > 14]
    rng.shuffle(far)
    density = float(enc.get("density", 0.6))
    pool = [f for f in FOES if f[4] <= level] or FOES[:1]
    out = []
    n_foes = int(round((4 + 10 * density) * min(1.5, (world.size[0] / 96) ** 2)))
    for k, node in enumerate(far[:n_foes]):
        name, (asset, variant), hp, dmg, _ = rng.choice(pool)
        grow = 1 + 0.12 * (level - 1)
        out.append({"name": f"Foe_{k}", "kind": "enemy", "pos": list(grid.centre(int(node))),
                    "yaw": rng.uniform(0, 2 * math.pi),
                    "data": {"enemy": {"name": name, "model": {"asset": asset, "variant": variant},
                                       "health": hp * grow * mult, "damage": [v * grow * mult for v in dmg],
                                       "attack_range": 1.6, "attack_rate": 1.0, "aggro_range": 12.0},
                             "encounter": k, "leader": False, "boss": False, "drops": {"gold": 3 + level}}})
    for k, node in enumerate(far[n_foes:n_foes + max(1, n_foes // 3)]):
        out.append({"name": f"Loot_{k}", "kind": "loot", "pos": list(grid.centre(int(node))),
                    "yaw": rng.uniform(0, 2 * math.pi),
                    "data": {"id": f"loot_{k}", "kind": "chest", "contents": {"gold": rng.randint(10, 30) * level}}})
    return out


def build(spec):
    """Makes a voxel level a step at a time (for procgen.Loader); the result is a VoxelLevel."""
    import andopy_voxel as vx
    gen = spec["generator"]
    seed = int(gen.get("seed", 0))
    size = SIZES.get((gen.get("params") or {}).get("size", "medium"), SIZES["medium"])
    yield 0.0, "Painting the blocks"
    blocks = vx.default_blocks()
    yield 0.1, "Shaping the land"
    w = vx.World(size, blocks)
    w.generate(seed, **VARIANTS.get(gen.get("variant") or "hills", VARIANTS["hills"]))
    yield 0.4, "Finding the floors"
    grid = nav_grid(w)
    cx, cz = size[0] // 2, size[2] // 2
    start = None
    for r in range(0, max(size[0], size[2]) // 2):  # the nearest dry ground to the middle
        for dx, dz in ((r, 0), (-r, 0), (0, r), (0, -r), (r, r), (-r, -r)):
            x, z = cx + dx, cz + dz
            y = w.top(x, z)
            if w.inside(x, y, z) and not w.block(x, y, z).fluid and w.block(x, y - 1, z).solid:
                start = [x + 0.5, float(y), z + 0.5, 0.0]
                break
        if start:
            break
    start = start or [cx + 0.5, float(w.top(cx, cz)), cz + 0.5, 0.0]
    yield 0.6, "Placing foes and loot"
    markers = _markers(w, grid, start, spec["encounters"], seed)
    data = {"bounds": [[0.0, 0.0, 0.0], [float(size[0]), float(size[1]), float(size[2])]], "start": start,
            "lights": [], "markers": markers, "music": "exploration", "ambient": "amb_forest"}
    yield 1.0, "Ready"
    return VoxelLevel(spec, w, data, grid)
