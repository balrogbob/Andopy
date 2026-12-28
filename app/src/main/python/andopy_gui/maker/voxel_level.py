"""Voxel worlds as maker levels: the "voxel/world" generator makes terrain of 1 m blocks with andopy_voxel
(hills, caves, rivers, trees, ore), drawn with stb_voxel_render's shaders. Foes and chests go on the
surface, the start in the middle; the walk grid is one node per block top with headroom, and walkers step up
a block at a time.

    steps = voxel_level.build(spec)     # what world.build hands on for asset "voxel/world"
    level = procgen.Loader(steps)...    # a VoxelLevel: a world.Level whose .voxels is the andopy_voxel.World

generator: {"asset": "voxel/world", "variant": one of VARIANTS, "seed": n, "params": {"size": one of SIZES,
"seams": False for no ore seams at the surface}}. Copper and tin run through the stone with coal, iron and
gold, and the player digs and mines the blocks (maker.digging); a few ore seams lie at the surface near the
start, for pickaxes and drills.

In the cold (the environment's temp, or snow and blizzards: maker.climate.level_temp below 0 C) still water
freezes into ice blocks and snow lies on the ground when the level starts (Ice, Game.block_ice). Walkers
cross the ice; foes and units crack it (sooner the bigger they are, at once a tank) and drop through into
icy water that hurts them until they swim out. Foes route over the ice and round open water. The player
cracks it too, if they stand still on it, and feels the cold as on other cold levels (maker.climate's
warmth): it drains out in the open (faster in the water, and in snow and blizzards) and comes back under
a roof (no sky above) and by torches, lava and other glowing blocks.
"""

import math
import random
from types import SimpleNamespace

import numpy as np

from andopy_gui.maker import climate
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


GIVE = 1.6      # seconds an ice block holds a foe of scale 1 before it cracks through
FREEZE = 6      # flakes per column that settle when a cold level starts: water freezes, a little snow lies


class Ice(climate.Exposure):
    """The ice on a cold voxel level's water (see the module's doc): Game.block_ice. Sets level.liquid, so
    Level.step_to and swimming see ice blocks (stand on them) and deep water (swim in it)."""

    def __init__(self, game, level, temp, env=None):
        env = env or {}
        self.game, self.level, self.temp = game, level, temp
        self.weather = env.get("weather", "none")
        hz = env.get("hazards", "auto")
        self.hazards = hz == "on" or (hz == "auto" and temp < 4.0)
        self.cause, self.swimming, self.thin_t = "cold", False, 0.0
        w = level.voxels
        self.world = w
        ice = [b for b in w.blocks if b.props.get("thaws")]
        self.ice_id = ice[0].id if ice else 0
        self.water_id = w.blocks.id(ice[0].thaws) if ice else 0
        if not getattr(level, "_frozen", False):          # the world is kept between plays: freeze it once
            sx, _, sz = w.size
            w.snow(sx * sz * FREEZE)
            w.step(None)
            level._frozen = True
        self._stamp, self._cells = None, {}
        self._scan()
        level.liquid = self.liquid

    @classmethod
    def make(cls, game, level, env):
        """An Ice for a voxel level whose air is below freezing, or None (and level.liquid None)."""
        if not hasattr(level, "voxels"):
            return None
        level.liquid = None
        temp = climate.level_temp(level, env)
        freezes = temp < 0.0 and any(b.props.get("thaws") for b in level.voxels.blocks)
        return cls(game, level, temp, env) if freezes else None

    def _scan(self):
        """kind[x, z]: 0 dry (the walk grid's), 1 ice, 2 water (the walk grid has no floor there either: only
        swimmers, who fell through the ice, go in); top[x, z] its level."""
        w = self.world
        ids = w.ids                                       # [x, z, y]
        sx, sz, sy = ids.shape
        skip = np.zeros(256, bool)
        for b in w.blocks:
            skip[b.id] = b.id == 0 or b.plant or b.shape == "layer"
        filled = ~skip[ids]
        y = sy - 1 - np.argmax(filled[:, :, ::-1], axis=2)
        y[~filled.any(axis=2)] = 0
        top_id = np.take_along_axis(ids, y[:, :, None], axis=2)[:, :, 0]
        self.kind = np.zeros((sx, sz), np.uint8)
        self.top = np.zeros((sx, sz), np.float32)
        is_ice = (top_id == self.ice_id) & (self.ice_id > 0)
        self.kind[is_ice] = 1
        self.top[is_ice] = y[is_ice] + 1 - wmod.ICE_TOP
        wet = top_id == self.water_id
        self.kind[wet] = 2
        self.top[wet] = y[wet] + 0.9
        self._stamp = None

    def liquid(self, x, z):
        """("ice" | "water", level) at (x, z), or None on dry ground (as maker.climate's)."""
        i, k = int(math.floor(x)), int(math.floor(z))
        if not (0 <= i < self.kind.shape[0] and 0 <= k < self.kind.shape[1]):
            return None
        kind = self.kind[i, k]
        if kind == 0:
            return None
        return ("ice" if kind == 1 else "water"), float(self.top[i, k])

    def break_ice(self, x, z, radius=0):
        """Turns the ice in the columns within radius blocks of (x, z) back into water (and its snow off)."""
        w, changed = self.world, False
        i0, k0 = int(math.floor(x)), int(math.floor(z))
        for i in range(i0 - radius, i0 + radius + 1):
            for k in range(k0 - radius, k0 + radius + 1):
                if not (0 <= i < self.kind.shape[0] and 0 <= k < self.kind.shape[1]) or self.kind[i, k] != 1:
                    continue
                y = int(round(self.top[i, k] + wmod.ICE_TOP)) - 1
                if w.block(i, y + 1, k) is not None and w.block(i, y + 1, k).shape == "layer":
                    w.set(i, y + 1, k, 0)
                w.smash(i, y, k, leave=self.water_id, fine=3)
                self.kind[i, k] = 2
                self.top[i, k] = y + 0.9
                changed = True
        if changed:
            self.game.company.order("ice", [float(x), 0.0, float(z)], radius)
            w.step(None)
            self._stamp = None
            self._cells.clear()
        return changed

    def step(self, dt):
        """Each frame: thin luck for foes on the ice, and anyone left standing over open water drops in."""
        g = self.game
        for e in g.entities:
            if not e.alive or e.kind not in ("enemy", "unit") or e.puppet:
                continue
            w = self.liquid(float(e.pos[0]), float(e.pos[2]))
            t0 = getattr(e, "_thin_t", 0.0)
            if w is not None and w[0] == "ice" and abs(float(e.pos[1]) - (w[1] + wmod.ICE_TOP)) < 0.3:
                tank = getattr(e, "tank", False)
                e._thin_t = t0 + dt * (8.0 if tank else max(0.5, e.scale))
                if int(t0 / 0.5) != int(e._thin_t / 0.5):
                    g.play("footstep_gravel", 0.5, random.uniform(0.35, 0.5), at=e.pos)
                if e._thin_t >= GIVE:
                    e._thin_t = 0.0
                    self.break_ice(e.pos[0], e.pos[2], 1 if (tank or e.scale >= 1.5) else 0)
                    g.say(f"The ice gives way under {e.name}!")
                continue
            e._thin_t = 0.0
            if self.level.swimming(e.pos) and self.temp < 15.0:     # icy water: a hit every second
                e._chill = getattr(e, "_chill", 0.0) + dt
                if e._chill >= 1.0:
                    e._chill -= 1.0
                    e.hurt(max(1.0, (15.0 - self.temp) * 0.25))
        walkers = [e for e in g.entities if e.alive and e.kind in ("enemy", "unit", "npc")]
        if g.player.alive:
            walkers.append(g.player)
        for e in walkers:                                 # over water that was ice a moment ago: in you go
            w = self.liquid(float(e.pos[0]), float(e.pos[2]))
            if w is not None and w[0] == "water" and float(e.pos[1]) > w[1] - 0.2:
                e.pos = e.pos.copy()
                e.pos[1] = w[1] - wmod.SWIM
                if getattr(e, "_vel", None) is not None:
                    e._vel = e._vel * 0.2
                g.play("splash", 0.9, random.uniform(0.75, 0.95), at=e.pos)
                g.effect("splash", e.pos + np.array([0, 0.5, 0], dtype=np.float32), 1.6)
                if e is g.player:
                    g.say("The ice gives way! Swim for the shore.", 3.0)

    # -- the player (as maker.climate's)
    def ice_under(self, player, dt):
        """Ice under the player creaks while they stand still on it and breaks if they stay."""
        g, p = self.game, player
        w = self.liquid(float(p.pos[0]), float(p.pos[2]))
        on = w is not None and w[0] == "ice" and abs(float(p.pos[1]) - (w[1] + wmod.ICE_TOP)) < 0.3
        moving = float(np.hypot(p.vel[0], p.vel[2])) > 0.5 if getattr(p, "vel", None) is not None else False
        if on and p.alive and not moving:
            before = self.thin_t
            self.thin_t += dt
            if int(before / 0.5) != int(self.thin_t / 0.5):
                g.play("footstep_gravel", 0.6, random.uniform(0.35, 0.5))
            if before == 0.0 and g.msg_t <= 0:
                g.say("The ice creaks under you. Keep moving!", 1.5)
            if self.thin_t >= GIVE * 1.5:
                self.thin_t = 0.0
                self.break_ice(p.pos[0], p.pos[2])            # step() drops them in
        else:                                             # moving on lets the ice settle
            self.thin_t = 0.0 if not on else max(0.0, self.thin_t - dt)
        self.swimming = self.level.swimming(p.pos)

    def feels(self, pos):
        """The air at pos (C): wind chill under the sky in snow, warmer under a roof and by glowing blocks."""
        w = self.world
        x, y, z = (int(math.floor(float(v))) for v in pos)
        t = self.temp
        if w.sky_light_at(x, y + 1, z) < 15:
            t += 12.0
        elif self.weather in ("blizzard", "snow", "storm"):
            t -= {"blizzard": 10.0, "snow": 3.0, "storm": 5.0}[self.weather]
        heat = max(w.block_light_at(x, y, z), w.block_light_at(x, y + 1, z))
        return t + 40.0 * min(1.0, max(0.0, (heat - 6) / 7.0))

    def expose(self, player, dt):
        """Warms or chills the player for dt seconds; hurts them at 0 warmth."""
        if not self.hazards or not player.alive:
            player.warmth = min(100.0, player.warmth + 10.0 * dt)
            return
        t = self.feels(player.pos)
        if self.swimming:
            t -= 15.0                     # icy water takes the heat out of you fast
            player.warmth -= (15.0 - self.temp) * 0.3 * dt
        self.warm(player, t, dt)

    def overlay(self, f, dl, imgui, player):
        if self.weather == "blizzard":
            x, y, z = (int(math.floor(float(v))) for v in player.pos)
            if self.world.sky_light_at(x, y + 1, z) >= 15:
                dl.add_rect_filled((0, 0), (f.width, f.height), imgui.color_u32(0.92, 0.94, 0.97, 0.22))
        self.frost(f, dl, imgui, player)

    # -- routes (as maker.climate's, for Game's flow fields)
    def ice_stamp(self):
        if self._stamp is None:
            self._stamp = hash(self.kind.tobytes())
            self._cells.clear()
        return self._stamp

    def water_cells(self, coarse):
        """(ice, water): coarse route cells of ice walkers can cross and of open water they can't."""
        got = self._cells.get(coarse)
        if got is not None:
            return got
        sx, sz = self.kind.shape
        ci = np.floor((np.arange(sx) + 0.5) / coarse).astype(int)[:, None].repeat(sz, 1)
        cj = np.floor((np.arange(sz) + 0.5) / coarse).astype(int)[None, :].repeat(sx, 0)
        keys = np.stack([ci.ravel(), cj.ravel()], 1)
        uniq, inv = np.unique(keys, axis=0, return_inverse=True)
        inv = inv.ravel()
        k = self.kind.ravel()
        n_ice = np.bincount(inv, k == 1, len(uniq))
        n_water = np.bincount(inv, k == 2, len(uniq))
        n_dry = np.bincount(inv, k == 0, len(uniq))
        ice = {tuple(c) for c in uniq[(n_ice > 0) & (n_water == 0)].tolist()}
        water = {tuple(c) for c in uniq[n_water > n_dry].tolist()}
        got = self._cells[coarse] = (ice, water)
        return got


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
        self.highlight = None       # the block outlined (maker.digging: the one the player would work)
        self._renderer = None
        self.refresh(spec)

    def step_to(self, x, y, z, swimming=False):
        """As world.Level's; water (Ice.liquid) has no ford: it is for swimmers only."""
        if self.liquid is not None:
            w = self.liquid(x, z)
            if w is not None and w[0] == "water":
                return w[1] - wmod.SWIM if swimming else None
        return super().step_to(x, y, z, swimming)

    def blocks_changed(self):
        """After blocks are taken out or put in (maker.digging): a new walk grid."""
        self.grid = nav_grid(self.voxels)

    def crumbs(self, dt, game):
        """The little cubes of broken blocks (andopy_voxel.Bits): whoever's about pushes them aside."""
        bits = self.voxels._bits
        if not bits:
            return
        near = game.player.pos
        who = [(e.pos, e.radius, 1.7) for e in game.entities
               if e.alive and e.kind in ("enemy", "npc", "unit", "animal") and np.linalg.norm(e.pos - near) < 30]
        bits.step(dt, [(near + np.array((0, getattr(game.player, "lift", 0.0), 0)), 0.35, 1.7), *who])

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
        frame = SimpleNamespace(width=1000.0 * r.aspect, height=1000.0, aspect=r.aspect)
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
        if self.highlight is not None:
            vr.draw_outline(self.highlight)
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
    yield 0.35, "Laying the ore"
    from andopy_gui.maker import digging
    digging.sprinkle(w, seed)
    w.touched()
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
    if (gen.get("params") or {}).get("seams", True):
        if digging.seams(w, grid, start, seed):
            w.touched()
            grid = nav_grid(w)
    yield 0.6, "Placing foes and loot"
    markers = _markers(w, grid, start, spec["encounters"], seed)
    data = {"bounds": [[0.0, 0.0, 0.0], [float(size[0]), float(size[1]), float(size[2])]], "start": start,
            "lights": [], "markers": markers, "music": "exploration", "ambient": "amb_forest"}
    yield 1.0, "Ready"
    return VoxelLevel(spec, w, data, grid)
