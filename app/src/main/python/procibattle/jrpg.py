"""2D role-playing game kits, top-down and isometric: overworlds, towns and dungeons on tile grids,
linked into a world, with people, shops, chests, doors and random-encounter zones, and the sprites to
draw them (small big-headed walkers in four directions, buildings, trees and props, battle sprites).
The turn-based battles themselves are procibattle.battle. Needs numpy.

    from procibattle import jrpg, tiles
    w = jrpg.world(seed=3)                       # overworld + towns + dungeon floors, linked
    m = w.maps[w.start_map]                      # a Map
    ts = tiles.tileset(32, "topdown", terrains=jrpg.TERRAINS)   # or view="iso" (64 wide diamonds)
    layers = m.layers(ts)                        # tile layers, as tiles.map_layers gives them
    m.walkable(x, y); m.exit_at(x, y); m.npc_at(x, y); m.object_at(x, y)
    foes = m.encounter(x, y, rng)                # rpg.enemy dicts, or None (roll it once per step)
    print(m.ascii())

A Map is a grid of tiles (x east, y south; a tile is CELL_M metres). Cells hold a terrain (TERRAINS)
and may be solid. objects are buildings, trees, props, chests, signs, town and dungeon markers:
{"id", "kind", "asset", "variant", "pos": [x, y] (the model's ground origin, in tiles), "footprint":
[x, y, w, h], "solid", "scale", ...}. npcs come from rpg.village: {"id", "name", "role", "cell",
"facing", "wander", "lines", "shop", "quest", "model"}. exits are {"cell", "kind" (gate, town,
dungeon, stairs, door), "to" (a map id or None), "at" (where you arrive), "facing"}; a door with
"to": None is a building's service ("inn", "shop", "smith", "chapel", "home"): the game opens its
shop or rests the party. zone[y][x] names an entry of zones: {"rate" (chance per step), "level",
"foes", "group": [min, max]}.

Views (VIEW_NAMES): "topdown" draws square tiles straight down and the sprites from a 40 degree tilt
(the usual look of the genre); "iso" draws 2:1 diamonds and sprites from 30 degrees, a quarter turn
round. screen() gives a point's pixel, depth() the draw order; walker_sheet(), object_sheet() and
battler_sheet() render sprites at the matching scale, preview() a whole map.
"""

import math
import random
from collections import deque

import numpy as np

from . import dungeon as dungeon_gen
from . import rpg, terrain, tiles, views

CELL_M = 0.7            # metres per tile: a walker is about a tile and a half tall
TERRAINS = ["water", "shallows", "sand", "mud", "dirt", "grass", "forest", "rock", "snow"]
CHAR = {"water": "~", "shallows": "-", "sand": ":", "mud": "m", "dirt": ".", "grass": ",", "forest": "T",
        "rock": "#", "snow": "*"}
NAME = {c: n for n, c in CHAR.items()}
BLOCKING = {"water", "shallows", "rock"}
# drawing priority, lowest first: where a tile corner is shared, the higher terrain wins, so what you
# walk on is never drawn smaller than it is
PRIORITY = {
    "overworld": ["water", "shallows", "rock", "snow", "sand", "mud", "grass", "forest", "dirt"],
    "town": ["water", "rock", "forest", "grass", "sand", "dirt"],
    "dungeon": ["water", "mud", "rock", "shallows", "dirt"],
}
DIRS = {"s": (0, 1), "w": (-1, 0), "n": (0, -1), "e": (1, 0)}
VIEW_NAMES = ["topdown", "iso"]
FACING_AZIMUTH = {"s": 0.0, "w": 90.0, "n": 180.0, "e": 270.0}       # topdown; iso adds 45
SCALE = {"building": 0.4, "tree": 0.28, "prop": 0.6, "town": 0.2, "dungeon": 0.16, "chest": 0.8,
         "stairs": 0.45, "walker": 1.0}
FRAMES = {"idle": 2, "walk": 4, "attack": 5, "hit": 3, "die": 5}      # frames kept per clip
SHADOW = (0.28, 0.22)    # shadow offset per metre of height: right, and down the ground

# encounter tables: biome -> foes (rpg.ENEMIES variants), the chance of a fight per step
BIOMES = {
    "plains": (["giant_rat", "slime", "crow", "fox", "wolf", "goblin", "boar", "goblin_archer", "orc",
                "dire_wolf", "bear", "troll"], 0.05),
    "forest": (["wolf", "spider", "bat", "goblin", "boar", "goblin_archer", "giant_spider", "dire_wolf",
                "great_cat", "mossy", "troll"], 0.08),
    "desert": (["scorpion", "lizard", "beetle", "giant_rat", "drake", "stone"], 0.07),
    "marsh": (["slime", "slime_blue", "giant_rat", "lizard", "zombie", "slime_purple", "ooze"], 0.08),
    "snow": (["wolf", "crow", "dire_wolf", "bear", "ice", "ogre"], 0.08),
    "dungeon": (["giant_rat", "bat", "goblin", "skeleton", "orc", "giant_bat", "orc_brute", "troll"], 0.07),
    "crypt": (["skeleton", "bat", "zombie", "skeleton_archer", "ghost", "skeleton_warrior"], 0.08),
    "prison": (["giant_rat", "skeleton", "goblin", "orc", "zombie", "orc_brute", "ogre"], 0.07),
    "sewer": (["giant_rat", "slime", "slime_blue", "beetle", "ooze", "slime_purple"], 0.08),
    "cave": (["bat", "spider", "slime", "giant_bat", "giant_spider", "stone", "crystal"], 0.08),
    "mine": (["giant_rat", "goblin", "beetle", "spider", "stone", "giant_spider", "crystal"], 0.07),
}
BIOME_OF = {"grass": "plains", "dirt": "plains", "forest": "forest", "sand": "desert", "mud": "marsh",
            "snow": "snow"}
BOSSES = {"dungeon": "orc_brute", "crypt": "skeleton_warrior", "prison": "ogre", "sewer": "ooze",
          "cave": "giant_spider", "mine": "troll"}
ENTRANCE = {"dungeon": "ruins", "crypt": "crypt", "prison": "tower", "sewer": "ruins", "cave": "cave",
            "mine": "cave"}      # interior/entrance variants that read well from above
BUSHES = ["round", "berry", "flowering", "juniper"]
BAND_LEVELS = {1: (1, 3), 2: (3, 6), 3: (6, 10), 4: (10, 16)}


def _tier(variant):
    return rpg.ENEMIES[variant][6]


# --------------------------------------------------------------------------------------- the map

class Map:
    """One playable map (see the module docstring)."""

    def __init__(self, id, kind, width, height, seed=0, name="", fill="grass"):
        self.id, self.kind, self.width, self.height, self.seed, self.name = id, kind, width, height, seed, name
        self.ground = [[fill] * width for _ in range(height)]
        self.solid = [[False] * width for _ in range(height)]
        self.objects, self.npcs, self.exits = [], [], []
        self.zone = [[None] * width for _ in range(height)]
        self.zones = {}
        self.start, self.facing = [0, 0], "s"
        self.level = 1
        self.variant = None     # the dungeon variant
        self.priority = PRIORITY.get(kind, PRIORITY["overworld"])

    def __repr__(self):
        return f"Map({self.id!r}, {self.kind}, {self.width}x{self.height})"

    # ---- cells
    def inside(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def terrain(self, x, y):
        return self.ground[y][x] if self.inside(x, y) else "rock"

    def walkable(self, x, y, npcs=True):
        """Whether the party can step onto a tile: inside, not solid, and (npcs=True) nobody standing there."""
        if not self.inside(x, y) or self.solid[y][x]:
            return False
        return not (npcs and self.npc_at(x, y))

    def exit_at(self, x, y):
        for e in self.exits:
            if e["cell"][0] == x and e["cell"][1] == y:
                return e
        return None

    def npc_at(self, x, y):
        for n in self.npcs:
            if n["cell"][0] == x and n["cell"][1] == y:
                return n
        return None

    def object_at(self, x, y):
        """The object whose footprint covers the tile (the last drawn, if several)."""
        hit = None
        for o in self.objects:
            fx, fy, fw, fh = o["footprint"]
            if fx <= x < fx + fw and fy <= y < fy + fh:
                hit = o
        return hit

    def facing_tile(self, x, y, facing):
        dx, dy = DIRS[facing]
        return x + dx, y + dy

    def encounter(self, x, y, rng):
        """Roll for a random fight on stepping onto (x, y): a list of rpg.enemy dicts, or None.
        rng: a random.Random."""
        key = self.zone[y][x] if self.inside(x, y) else None
        z = self.zones.get(key)
        if not z or rng.random() >= z["rate"]:
            return None
        return group(z, rng)

    def reachable(self, start, npcs=False):
        seen = {tuple(start)}
        todo = deque([tuple(start)])
        while todo:
            x, y = todo.popleft()
            for dx, dy in DIRS.values():
                c = (x + dx, y + dy)
                if c not in seen and self.walkable(*c, npcs=npcs):
                    seen.add(c)
                    todo.append(c)
        return seen

    def path(self, a, b, npcs=False):
        """Shortest 4-way path of tiles from a to b (both included), or None."""
        a, b = tuple(a), tuple(b)
        prev = {a: None}
        todo = deque([a])
        while todo:
            c = todo.popleft()
            if c == b:
                out = []
                while c is not None:
                    out.append(list(c))
                    c = prev[c]
                return out[::-1]
            for dx, dy in DIRS.values():
                n = (c[0] + dx, c[1] + dy)
                if n not in prev and (n == b or self.walkable(*n, npcs=npcs)):
                    prev[n] = c
                    todo.append(n)
        return None

    # ---- drawing
    def layers(self, ts):
        """Tile layers for a tiles.tileset (which must hold this map's terrains), lowest first:
        [{"terrain", "data": [[tile id or -1]]}], drawn in this map's priority order."""
        return layers(self.ground, self.priority, ts)

    def drawables(self, view="topdown"):
        """Objects and people in draw order (back to front) for a view: [(depth, "object"|"npc", dict)].
        The party is not included: draw it at depth(view, x + 0.5, y + 0.5)."""
        out = [(object_depth(o, view), "object", o) for o in self.objects]
        out += [(depth(view, n["cell"][0] + 0.5, n["cell"][1] + 0.5), "npc", n) for n in self.npcs]
        out.sort(key=lambda t: t[0])
        return out

    def ascii(self):
        """The map as text: terrain characters, # solid, buildings B, trees ^, props o, chests $,
        people @, exits > (and < for the way you came), the start S."""
        rows = [[CHAR[t] for t in row] for row in self.ground]
        for y in range(self.height):
            for x in range(self.width):
                if self.solid[y][x] and self.ground[y][x] not in BLOCKING:
                    rows[y][x] = "#"
        for o in self.objects:
            mark = {"building": "B", "tree": "^", "chest": "$", "town": "H", "dungeon": "D"}.get(o["kind"], "o")
            fx, fy, fw, fh = o["footprint"]
            for y in range(fy, fy + fh):
                for x in range(fx, fx + fw):
                    if self.inside(x, y):
                        rows[y][x] = mark
        for e in self.exits:
            rows[e["cell"][1]][e["cell"][0]] = "<" if e["kind"] in ("gate", "stairs_up") else ">"
        for n in self.npcs:
            rows[n["cell"][1]][n["cell"][0]] = "@"
        rows[self.start[1]][self.start[0]] = "S"
        return "\n".join("".join(r) for r in rows)

    def to_dict(self):
        return {"format": "procibattle.jrpg/1", "id": self.id, "kind": self.kind, "name": self.name,
                "variant": self.variant, "seed": self.seed, "level": self.level, "cell_m": CELL_M,
                "width": self.width, "height": self.height, "priority": self.priority,
                "ground": ["".join(CHAR[t] for t in row) for row in self.ground],
                "solid": ["".join("#" if s else "." for s in row) for row in self.solid],
                "zone": self.zone, "zones": self.zones, "objects": self.objects, "npcs": self.npcs,
                "exits": self.exits, "start": list(self.start), "facing": self.facing}

    @classmethod
    def from_dict(cls, d):
        m = cls(d["id"], d["kind"], d["width"], d["height"], d.get("seed", 0), d.get("name", ""))
        m.ground = [[NAME[c] for c in row] for row in d["ground"]]
        m.solid = [[c == "#" for c in row] for row in d["solid"]]
        m.zone, m.zones = [list(r) for r in d["zone"]], dict(d["zones"])
        m.objects, m.npcs, m.exits = list(d["objects"]), list(d["npcs"]), list(d["exits"])
        m.start, m.facing, m.level = list(d["start"]), d.get("facing", "s"), d.get("level", 1)
        m.variant, m.priority = d.get("variant"), d.get("priority", m.priority)
        return m

    # ---- building helpers
    def _block(self, fx, fy, fw, fh, solid=True):
        for y in range(fy, fy + fh):
            for x in range(fx, fx + fw):
                if self.inside(x, y):
                    self.solid[y][x] = solid

    def _free(self, fx, fy, fw, fh, margin=0):
        for y in range(fy - margin, fy + fh + margin):
            for x in range(fx - margin, fx + fw + margin):
                if not self.inside(x, y) or self.solid[y][x] or self.exit_at(x, y) or self.npc_at(x, y):
                    return False
        return True

    def add_object(self, kind, asset, variant, pos, footprint, solid=True, **extra):
        o = {"id": f"{kind}{len(self.objects)}", "kind": kind, "asset": asset, "variant": variant,
             "pos": [round(float(pos[0]), 3), round(float(pos[1]), 3)], "footprint": [int(v) for v in footprint],
             "solid": bool(solid), "scale": SCALE.get(kind, 1.0)}
        o.update(extra)
        self.objects.append(o)
        if solid:
            self._block(*o["footprint"])
        return o


def group(zone, rng):
    """A random group of foes for a zone: rpg.enemy dicts at the zone's level."""
    lo, hi = zone.get("group", (1, 3))
    lv0, lv1 = zone.get("levels", (zone["level"], zone["level"]))
    out = []
    for i in range(rng.randint(lo, hi)):
        v = rng.choice(zone["foes"])
        e = rpg.enemy(v, rng.randint(lv0, lv1), seed=rng.randrange(10 ** 6))
        out.append(e)
    return out


def _zone(biome, band, rate=None):
    """A zone entry: foes of the biome up to the band's tier."""
    foes, base = BIOMES[biome]
    ok = [f for f in foes if _tier(f) <= band and _tier(f) >= band - 1] or [f for f in foes if _tier(f) <= band]
    lv = BAND_LEVELS[band]
    return {"biome": biome, "band": band, "rate": base if rate is None else rate, "level": lv[0], "levels": list(lv),
            "foes": ok or foes[:2], "group": [1, 2 if band == 1 else 3]}


# ---------------------------------------------------------------------------------- tile layers

def corners(ground, priority):
    """Priority rank at every tile corner ((h+1) x (w+1)): the most common of the up to four tiles
    touching it, ties going to the higher priority."""
    rank = {n: i for i, n in enumerate(priority)}
    ranks = np.array([[rank[t] for t in row] for row in ground])
    pad = np.pad(ranks, 1, mode="edge")
    quads = np.stack([pad[:-1, :-1], pad[:-1, 1:], pad[1:, :-1], pad[1:, 1:]], -1)
    k = len(priority)
    counts = np.stack([(quads == r).sum(-1) for r in range(k)], -1).astype(float) + np.arange(k) * 0.01
    return counts.argmax(-1)


def layers(ground, priority, ts, variety=0.12, seed=0):
    """Tile layers for a grid of terrain names, drawn in priority order (see Map.layers)."""
    c = corners(ground, priority)
    nw, ne, se, sw = c[:-1, :-1], c[:-1, 1:], c[1:, 1:], c[1:, :-1]
    rng = np.random.default_rng(seed)
    present = sorted(set(np.unique(c).tolist()))
    out = []
    for i, r in enumerate(present):
        name = priority[r]
        if name not in ts["terrains"]:
            raise ValueError(f"the tileset has no {name!r}: make it with terrains=jrpg.TERRAINS")
        row = ts["terrains"].index(name)
        bits = (nw >= r) * tiles.NW + (ne >= r) * tiles.NE + (se >= r) * tiles.SE + (sw >= r) * tiles.SW
        if i == 0:
            bits = np.full_like(bits, 15)
        if i + 1 < len(present):
            nxt = present[i + 1]
            bits = np.where((nw >= nxt) & (ne >= nxt) & (se >= nxt) & (sw >= nxt), 0, bits)
        roll = rng.random(bits.shape)
        cols = np.where((bits == 15) & (roll < variety), 16, bits)
        cols = np.where((bits == 15) & (roll < variety / 2), 17, cols)
        data = np.where(bits == 0, -1, row * tiles.COLUMNS + cols)
        out.append({"terrain": name, "data": data.astype(int).tolist()})
    return out


def tileset(tile=32, view="topdown", seed=0):
    """A tiles.tileset with every terrain these maps use. tile: the tile's width in pixels."""
    return tiles.tileset(tile, view, terrains=TERRAINS, seed=seed)


# ---------------------------------------------------------------------------------- screen space

def tile_size(view, tile):
    """(width, height) in pixels of a tile `tile` pixels wide."""
    return (tile, tile) if view == "topdown" else (tile, tile // 2)


def screen(view, x, y, tile=32, rows=0):
    """Pixel of a point (x, y in tiles; a tile's centre is x + 0.5) on a map drawn with tiles.render_layers.
    rows: the map's height (iso maps are shifted right by rows * tile / 2)."""
    if view == "topdown":
        return x * tile, y * tile
    return (x - y) * tile / 2 + rows * tile / 2, (x + y) * tile / 4


def to_tile(view, px, py, tile=32, rows=0):
    """The inverse of screen(): (x, y) in tiles, as floats."""
    if view == "topdown":
        return px / tile, py / tile
    a, b = (px - rows * tile / 2) * 2 / tile, py * 4 / tile
    return (a + b) / 2, (b - a) / 2


def depth(view, x, y):
    """Draw-order key of a point: draw smaller first."""
    return y if view == "topdown" else x + y


def object_depth(o, view):
    """An object sorts by its footprint's front edge (bottom in topdown, bottom corner in iso)."""
    fx, fy, fw, fh = o["footprint"]
    if view == "topdown":
        return fy + fh - 0.01
    return fx + fw + fy + fh - 1.02


def ppm(view, tile=32):
    """Pixels per metre that puts sprites to scale with tiles `tile` pixels wide."""
    return tile / CELL_M if view == "topdown" else tile / (CELL_M * math.sqrt(2))


def facings(view):
    """The four walking directions as sheet columns: [(name, azimuth)], s w n e."""
    turn = 45.0 if view == "iso" else 0.0
    return [(d, (FACING_AZIMUTH[d] + turn) % 360.0) for d in ("s", "w", "n", "e")]


def facing_of(dx, dy):
    if abs(dx) >= abs(dy) and dx:
        return "e" if dx > 0 else "w"
    return "s" if dy >= 0 else "n"


# ---------------------------------------------------------------------------------- generators

_FOOTPRINTS = {}


def footprint_m(asset, variant):
    """(x0, x1, z0, z1, height) of a model in metres, cached."""
    key = (asset, variant)
    if key not in _FOOTPRINTS:
        from . import registry
        from .render import model_arrays
        m = registry.build(asset, variant, 0)
        p = model_arrays(m)[0].reshape(-1, 3)
        _FOOTPRINTS[key] = (float(p[:, 0].min()), float(p[:, 0].max()), float(p[:, 2].min()), float(p[:, 2].max()),
                            float(p[:, 1].max()), list(m.meta.get("entrance") or [0.0, 0.0, 0.0]))
    return _FOOTPRINTS[key]


def _tiles_of(asset, variant, kind):
    """Footprint size (w, h) in tiles and the origin's offset from its north-west corner, in tiles."""
    x0, x1, z0, z1, _, _ = footprint_m(asset, variant)
    s = SCALE[kind] / CELL_M
    w, h = max(1, int(round((x1 - x0) * s))), max(1, int(round((z1 - z0) * s)))
    return w, h, -x0 * s * w / max((x1 - x0) * s, 1e-6), -z0 * s * h / max((z1 - z0) * s, 1e-6)


def _components(walk):
    h, w = walk.shape
    label = -np.ones((h, w), int)
    sizes = []
    for y in range(h):
        for x in range(w):
            if walk[y, x] and label[y, x] < 0:
                k = len(sizes)
                label[y, x] = k
                todo, n = deque([(x, y)]), 0
                while todo:
                    cx, cy = todo.popleft()
                    n += 1
                    for dx, dy in DIRS.values():
                        nx, ny = cx + dx, cy + dy
                        if 0 <= nx < w and 0 <= ny < h and walk[ny, nx] and label[ny, nx] < 0:
                            label[ny, nx] = k
                            todo.append((nx, ny))
                sizes.append(n)
    return label, sizes


def _dijkstra(cost, a, b):
    import heapq
    h, w = cost.shape
    dist = {a: 0.0}
    prev = {}
    pq = [(0.0, a)]
    while pq:
        d, c = heapq.heappop(pq)
        if c == b:
            break
        if d > dist.get(c, 1e18):
            continue
        for dx, dy in DIRS.values():
            n = (c[0] + dx, c[1] + dy)
            if 0 <= n[0] < w and 0 <= n[1] < h and cost[n[1], n[0]] < 1e9:
                nd = d + cost[n[1], n[0]]
                if nd < dist.get(n, 1e18):
                    dist[n], prev[n] = nd, c
                    heapq.heappush(pq, (nd, n))
    if b not in dist:
        return []
    out, c = [], b
    while c != a:
        out.append(c)
        c = prev[c]
    return [a] + out[::-1]


def overworld(seed=0, size=56, towns=3, dungeons=2, style="temperate", level=1, id="overworld", name=None):
    """A world map: terrain from terrain.generate, towns and dungeon entrances spread across the
    largest walkable land, roads between them and encounter zones that get harder away from the
    start. The town and dungeon exits have "to": None until world() links them."""
    tm = terrain.generate(size, players=1, style=style, seed=seed, prop_density=0)
    names = [terrain.TYPES[t] for t in range(len(terrain.TYPES))]
    ground = [[names[t] for t in row] for row in tm.types]
    m = Map(id, "overworld", size, size, seed, name or rpg.region(seed))
    m.level = level
    m.ground = ground
    rng = random.Random(f"jrpg-overworld-{seed}")
    # a blocking tile nobody would see (no corner of it drawn blocking) becomes its neighbours' ground
    c = corners(ground, m.priority)
    for y in range(size):
        for x in range(size):
            t = ground[y][x]
            if t in BLOCKING:
                quad = [c[y, x], c[y, x + 1], c[y + 1, x], c[y + 1, x + 1]]
                if all(m.priority[q] not in BLOCKING for q in quad):
                    ground[y][x] = m.priority[max(q for q in quad)]
            m.solid[y][x] = ground[y][x] in BLOCKING
    walk = ~np.array(m.solid)
    walk[0, :] = walk[-1, :] = walk[:, 0] = walk[:, -1] = False
    label, sizes = _components(walk)
    main = int(np.argmax(sizes)) if sizes else -1
    for y in range(size):
        for x in range(size):
            if label[y, x] != main:
                m.solid[y][x] = True
    land = [(x, y) for y in range(2, size - 2) for x in range(2, size - 2)
            if label[y, x] == main and all(label[y + dy, x + dx] == main for dx in (-1, 0, 1) for dy in (-1, 0, 1))]
    if not land:
        raise ValueError(f"overworld seed {seed} has no room for towns: try another seed or a bigger size")
    # sites: the first town near the map's start, then the farthest points from those chosen
    sx, sy = tm.starts[0] if tm.starts else (size // 2, size // 2)
    open_land = [p for p in land if ground[p[1]][p[0]] in ("grass", "dirt", "sand", "snow")] or land
    sites = [min(open_land, key=lambda p: (p[0] - sx) ** 2 + (p[1] - sy) ** 2)]

    def far(pool):
        return max(pool, key=lambda p: min((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 for q in sites)
                   + rng.random() * 4)
    for _ in range(towns - 1):
        sites.append(far(open_land))
    for _ in range(dungeons):
        sites.append(far(land))
    # roads: a chain through the sites, nearest first, on cheap ground
    cost = np.full((size, size), 1e10)
    step = {"grass": 1.0, "dirt": 1.0, "sand": 1.6, "snow": 2.0, "forest": 3.0, "mud": 3.0}
    for y in range(size):
        for x in range(size):
            if not m.solid[y][x]:
                cost[y, x] = step.get(ground[y][x], 2.0)
    done = [sites[0]]
    roads = set()
    for s in sorted(sites[1:], key=lambda p: (p[0] - sites[0][0]) ** 2 + (p[1] - sites[0][1]) ** 2):
        frm = min(done, key=lambda q: (q[0] - s[0]) ** 2 + (q[1] - s[1]) ** 2)
        for p in _dijkstra(cost, frm, s):
            roads.add(p)
            cost[p[1], p[0]] = min(cost[p[1], p[0]], 0.4)     # later roads join the earlier ones
        done.append(s)
    for x, y in roads:
        ground[y][x] = "dirt"
    # markers: towns and dungeon entrances, each entered from its own tile
    variants = list(ENTRANCE)
    rng.shuffle(variants)
    m.sites = []
    for i, (x, y) in enumerate(sites):
        is_town = i < towns
        kind = "town" if is_town else "dungeon"
        variant = rng.choice(["chapel", "tavern", "townhouse"]) if is_town else ENTRANCE[variants[(i - towns) % 6]]
        asset = "medieval/building" if is_town else "interior/entrance"
        m.add_object(kind, asset, variant, (x + 0.5, y + 0.15), (x, y - 1, 1, 1), solid=False,
                     site=i, dungeon=None if is_town else variants[(i - towns) % 6])
        if y - 1 >= 0:
            m.solid[y - 1][x] = True
        back = [x, y + 1] if not m.solid[y + 1][x] else next(
            [x + dx, y + dy] for dx, dy in DIRS.values() if not m.solid[y + dy][x + dx])
        m.exits.append({"cell": [x, y], "kind": kind, "to": None, "at": None, "facing": "n", "back": back,
                        "site": i, "name": rpg.town(seed * 31 + i) if is_town else None})
        m.sites.append({"cell": [x, y], "kind": kind, "back": back})
    m.start, m.facing = list(m.exits[0]["back"]), "s"
    # trees on the forests, rocks on some mountain edges (scenery, never in the way)
    for y in range(1, size - 1):
        for x in range(1, size - 1):
            t = ground[y][x]
            if (x, y) in roads or m.exit_at(x, y) or m.solid[y][x]:
                continue
            if t == "forest" and rng.random() < 0.55:
                v = "spruce" if style == "arctic" else rng.choice(["pine", "oak", "pine", "birch"])
                m.add_object("tree", "forest/tree", v, (x + 0.5, y + 0.7), (x, y, 1, 1), solid=False)
            elif t == "sand" and style == "desert" and rng.random() < 0.06:
                m.add_object("tree", "desert/cactus", rng.choice(["saguaro", "barrel"]), (x + 0.5, y + 0.6),
                             (x, y, 1, 1), solid=False)
    # zones: the biome, and the band by distance from the start along the ground
    dist = {}
    q = deque([tuple(m.start)])
    dist[tuple(m.start)] = 0
    while q:
        cx, cy = q.popleft()
        for dx, dy in DIRS.values():
            n = (cx + dx, cy + dy)
            if n not in dist and 0 <= n[0] < size and 0 <= n[1] < size and not m.solid[n[1]][n[0]]:
                dist[n] = dist[(cx, cy)] + 1
                q.append(n)
    far_d = max(dist.values()) or 1
    for (x, y), d in dist.items():
        if any(abs(x - s[0]) + abs(y - s[1]) <= 2 for s in sites[:towns]):
            continue
        band = min(4, 1 + int(4 * d / (far_d + 1)) + (level - 1) // 4)
        biome = BIOME_OF.get(ground[y][x], "plains")
        road = (x, y) in roads
        key = f"{biome}{band}{'_road' if road else ''}"
        if key not in m.zones:
            z = _zone(biome, band)
            if road:
                z["rate"] = round(z["rate"] * 0.4, 3)
            m.zones[key] = z
        m.zone[y][x] = key
    return m


TOWN_BUILDINGS = [("tavern", "inn", "innkeeper"), ("smithy", "smith", "blacksmith"),
                  ("market_hall", "shop", "merchant"), ("chapel", "chapel", "priest"),
                  ("townhouse", "magic", "mage"), ("cottage", "home", None), ("cottage", "home", None),
                  ("longhouse", "home", None), ("cottage", "home", None), ("barn", "home", None)]


def town(seed=0, level=1, width=34, height=30, id="town", name=None, buildings=None):
    """A walled-in village: two streets of buildings with their doors on the street, a square with a
    well and stalls, people from rpg.village (shopkeepers at their doors, the rest wandering) and a
    gate on the south edge (an exit with "to": None until world() links it)."""
    rng = random.Random(f"jrpg-town-{seed}")
    village = rpg.village(seed, level)
    m = Map(id, "town", width, height, seed, name or village["town"])
    m.level = level
    m.village = {k: village[k] for k in ("town", "tavern", "dungeon", "region", "quests")}
    cx = width // 2
    # ring of trees, with a gate in the south
    for x in range(width):
        for y in (0, height - 1):
            m.ground[y][x] = "forest"
    for y in range(height):
        for x in (0, width - 1):
            m.ground[y][x] = "forest"
    gate = [cx - 1, cx]
    # streets (dirt): two across, one up the middle to the gate
    a = 9
    b = 19
    for y in (a, a + 1, b, b + 1):
        for x in range(2, width - 2):
            m.ground[y][x] = "dirt"
    for y in range(a, height):
        for x in gate:
            m.ground[y][x] = "dirt"
    # the square
    sq = (cx - 4, b + 3, 8, 4)
    for y in range(sq[1], sq[1] + sq[3]):
        for x in range(sq[0], sq[0] + sq[2]):
            m.ground[y][x] = "dirt"
    for y in range(height):
        for x in range(width):
            if m.ground[y][x] == "forest":
                m.solid[y][x] = True
    ring = rng.choice(["oak", "pine", "maple", "birch"])
    for y in range(0, height, 2):
        for x in range(0, width, 2):
            edge = x in (0, width - 2) or y in (0, height - 2)
            if edge and not (y == height - 2 and gate[0] - 2 <= x <= gate[1] + 1):
                tx, ty = min(x + rng.random() * 0.8, width - 1), min(y + 0.4 + rng.random() * 0.8, height - 0.5)
                if x == width - 2 or y == height - 2:       # low bushes in front, so iso views see in
                    m.add_object("prop", "forest/bush", rng.choice(BUSHES), (tx + 0.3, ty + 0.3),
                                 (int(tx), int(ty), 1, 1), solid=False)
                else:
                    m.add_object("tree", "forest/tree", ring if rng.random() < 0.7 else "pine", (tx + 0.3, ty + 0.3),
                                 (int(tx), int(ty), 1, 1), solid=False)
    for x in gate:
        m.solid[height - 1][x] = False
        m.exits.append({"cell": [x, height - 1], "kind": "gate", "to": None, "at": None, "facing": "s"})
    m.start, m.facing = [cx - 1, height - 2], "n"
    # buildings: along the north side of each street, doors on the street
    plan = list(buildings or TOWN_BUILDINGS)
    roles = {}
    rows = [(a - 1, 2), (b - 1, 2)]
    slots = []
    for bottom, x in rows:
        slots.append([bottom, x])
    i = 0
    for variant, role, keeper in plan:
        w, h, ox, oz = _tiles_of("medieval/building", variant, "building")
        for slot in slots:
            bottom, x = slot
            x0 = x
            if x0 <= gate[1] and x0 + w > gate[0] - 1 and bottom == b - 1:
                x0 = gate[1] + 2                                # keep the middle street open
            if x0 + w > width - 2:
                continue
            fy = bottom - h + 1
            if fy < 1 or not m._free(x0, fy, w, h):
                continue
            ent = footprint_m("medieval/building", variant)[5]
            door_x = min(x0 + w - 1, max(x0, int(math.floor(x0 + ox + ent[0] * SCALE["building"] / CELL_M))))
            o = m.add_object("building", "medieval/building", variant, (x0 + ox, fy + oz), (x0, fy, w, h),
                             role=role, name=_building_name(role, village, rng))
            m.exits.append({"cell": [door_x, bottom], "kind": "door", "to": None, "role": role,
                            "building": o["id"], "facing": "n", "name": o["name"]})
            m.solid[bottom][door_x] = False      # the door is the tile you step onto
            slot[1] = x0 + w + 1
            if keeper:
                roles[keeper] = (door_x, bottom + 2)
            i += 1
            break
    # the square: a well and stalls
    wx, wy = cx - 1, sq[1] + 1
    m.add_object("prop", "medieval/prop", "well", (wx + 1.0, wy + 1.0), (wx, wy, 2, 2))
    for k, (px, py) in enumerate([(sq[0], sq[1] + 3), (sq[0] + sq[2] - 2, sq[1] + 3)]):
        m.add_object("prop", "medieval/prop", "market_stall", (px + 1.0, py + 0.6), (px, py, 2, 1))
    m.add_object("prop", "medieval/prop", "signpost", (gate[1] + 2.5, height - 3 + 0.5), (gate[1] + 2, height - 3, 1, 1))
    # scenery: trees, barrels and crates where nothing is in the way
    keep = [tuple(e["cell"]) for e in m.exits]

    def still_open():
        r = m.reachable(m.start)
        return all(k in r for k in keep)
    for _ in range(60):
        x, y = rng.randrange(2, width - 2), rng.randrange(2, height - 2)
        kind = rng.random()
        if m.ground[y][x] != "grass" or not m._free(x, y, 1, 1, margin=1):
            continue
        if any(abs(x - e[0]) + abs(y - e[1]) < 3 for e in keep):
            continue
        if kind < 0.45:
            o = m.add_object("tree", "forest/tree", rng.choice(["oak", "blossom", "birch", "maple"]),
                             (x + 0.5, y + 0.7), (x, y, 1, 1))
        else:
            v = rng.choice(["barrel", "crates", "woodpile", "haystack", "trough", "beehives"])
            o = m.add_object("prop", "medieval/prop", v, (x + 0.5, y + 0.6), (x, y, 1, 1),
                             loot="barrel" if v == "barrel" else ("crate" if v == "crates" else None))
        if not still_open():
            m.objects.remove(o)
            m._block(x, y, 1, 1, solid=False)
    # people
    street = [(x, y) for y in (a, a + 1, b, b + 1) for x in range(3, width - 3) if m.walkable(x, y)]
    for k, n in enumerate(village["npcs"]):
        cell = roles.get(n["role"])
        if cell is None or not m.walkable(*cell):
            cell = rng.choice([s for s in street if not m.npc_at(*s) and not m.exit_at(*s)])
            wander = 3
        else:
            wander = 0
        m.npcs.append({"id": f"npc{k}", "name": n["name"], "role": n["role"], "cell": list(cell),
                       "facing": "s", "wander": wander, "home": list(cell), "personality": n["personality"],
                       "lines": n["lines"], "tree": n.get("tree"), "shop": n["shop"], "quest": n["quest"],
                       "model": {"asset": n["asset"], "variant": n["variant"], "params": {"style": "chibi"},
                                 "seed": k}})
    return m


def _building_name(role, village, rng):
    if role == "inn":
        return village["tavern"]
    return {"smith": "Smithy", "shop": "General Store", "chapel": "Chapel", "magic": "Curios",
            "home": "House"}.get(role, role.title())


DUNGEON_PROPS = None


def dungeon_floor(seed=0, variant="crypt", depth=1, floors=1, level=3, size=24, id=None, name=None):
    """A dungeon floor from procibattle.dungeon, each of its 2 m cells made 2 x 2 tiles: rock walls,
    floors, water; its props as objects (chests hold loot), stairs up and down as exits (the stairs
    up of floor 1 lead outside), a boss in front of the last floor's way down, and an encounter zone
    over all of it."""
    d = dungeon_gen.generate(variant, seed=seed * 7 + depth, size=size)
    S = 2
    W, H = d.width * S, d.height * S
    m = Map(id or f"{variant}{depth}", "dungeon", W, H, seed, name or rpg.dungeon(seed))
    m.level, m.variant = level, variant
    m.depth, m.floors = depth, floors
    look = {dungeon_gen.SOLID: "rock", dungeon_gen.FLOOR: "dirt", dungeon_gen.WATER: "shallows",
            dungeon_gen.CHANNEL: "mud", dungeon_gen.CHASM: "water", dungeon_gen.LAVA: "mud"}
    for y in range(d.height):
        for x in range(d.width):
            t = look.get(d.at(x, y), "rock")
            for yy in range(S):
                for xx in range(S):
                    m.ground[y * S + yy][x * S + xx] = t
                    m.solid[y * S + yy][x * S + xx] = not d.walkable(x, y)
    band = max(1, min(4, 1 + (level - 1) // 3))
    biome = variant if variant in BIOMES else "dungeon"
    z = _zone(biome, band)
    z["level"], z["levels"] = level, [level, level + 1]
    m.zones["floor"] = z
    for y in range(H):
        for x in range(W):
            if not m.solid[y][x]:
                m.zone[y][x] = "floor"
    from . import registry
    props = set(registry.get("dungeon/prop").variants)
    rng = random.Random(f"jrpg-dungeon-{seed}-{variant}-{depth}")
    for f in d.features:
        x, y = f["cell"]
        kind = f["kind"]
        if kind in ("stairs_up", "stairs_down"):
            continue
        if kind not in props or f.get("wall"):
            continue
        blocking = kind in dungeon_gen.BLOCKING
        if kind == "chest":
            m.add_object("chest", "dungeon/prop", "chest", (x * S + 1.0, y * S + 1.0), (x * S, y * S, 2, 2),
                         loot="chest", level=level, opened=False)
        else:
            m.add_object("prop", "dungeon/prop", kind, (x * S + 1.0, y * S + 1.0), (x * S, y * S, 2, 2),
                         solid=blocking)
    up, down = d.start, d.exit
    ux, uy = up[0] * S, up[1] * S
    m.start, m.facing = [ux, uy], "s"
    m.exits.append({"cell": [ux, uy], "kind": "stairs_up", "to": None, "at": None, "facing": "s"})
    m.add_object("stairs", "dungeon/stairs", "up", (ux + 0.5, uy + 0.5), (ux, uy, 1, 1), solid=False)
    for yy in range(S):
        for xx in range(S):
            m.zone[uy + yy][ux + xx] = None
    dx, dy = down[0] * S, down[1] * S
    m.exits.append({"cell": [dx, dy], "kind": "stairs_down", "to": None, "at": None, "facing": "s",
                    "last": depth >= floors})
    m.add_object("stairs", "dungeon/stairs", "down", (dx + 0.5, dy + 0.5), (dx, dy, 1, 1), solid=False)
    # start one step off the stairs
    for nx, ny in ((ux + 1, uy), (ux, uy + 1), (ux - 1, uy), (ux, uy - 1)):
        if m.walkable(nx, ny):
            m.start = [nx, ny]
            break
    if depth >= floors:
        # the boss stands guard next to the last stairs, on the way in
        p = m.path(m.start, [dx, dy])
        spot = p[-3] if p and len(p) > 3 else [dx + 1, dy]
        boss = rpg.enemy(BOSSES.get(variant, "troll"), level + 2, elite=True, seed=seed)
        m.npcs.append({"id": "boss", "name": boss["name"], "role": "boss", "cell": list(spot), "facing": "s",
                       "wander": 0, "home": list(spot), "lines": {"greeting": [f"{boss['name']} blocks the way."]},
                       "shop": None, "quest": None, "foe": boss,
                       "model": {"asset": boss["asset"], "variant": boss["variant"], "params": {}, "seed": seed}})
    del rng
    return m


# ---------------------------------------------------------------------------------- the world

class World:
    """Maps linked by their exits: maps {id: Map}, start_map, and the party's arrival rules."""

    def __init__(self, seed, maps, start_map):
        self.seed, self.maps, self.start_map = seed, maps, start_map

    def arrive(self, exit):
        """(map, x, y, facing) where an exit leads."""
        m = self.maps[exit["to"]]
        x, y = exit["at"]
        return m, x, y, exit.get("arrive_facing", "s")

    def to_dict(self):
        return {"format": "procibattle.jrpg-world/1", "seed": self.seed, "start_map": self.start_map,
                "maps": {k: m.to_dict() for k, m in self.maps.items()}}

    @classmethod
    def from_dict(cls, d):
        return cls(d["seed"], {k: Map.from_dict(v) for k, v in d["maps"].items()}, d["start_map"])


def world(seed=0, towns=2, dungeons=2, floors=2, size=56, style="temperate"):
    """An overworld with its towns and dungeons, every exit linked both ways. The party starts by
    the first town. Dungeons get harder with distance (their level), and have floors floors."""
    ow = overworld(seed, size, towns, dungeons, style)
    maps = {ow.id: ow}
    for e in ow.exits:
        i = e["site"]
        back = e["back"]
        if e["kind"] == "town":
            t = town(seed * 13 + i, level=1 + i * 2, id=f"town{i}", name=e["name"])
            maps[t.id] = t
            e["to"], e["at"], e["arrive_facing"] = t.id, list(t.start), "n"
            for g in t.exits:
                if g["kind"] == "gate":
                    g["to"], g["at"], g["arrive_facing"] = ow.id, list(back), "s"
        else:
            obj = next(o for o in ow.objects if o.get("site") == i)
            variant = obj["dungeon"]
            band = ow.zones.get(ow.zone[back[1]][back[0]] or "", {}).get("band", 2)
            level = max(2, BAND_LEVELS[band][0] + 1)
            name = rpg.dungeon(seed * 17 + i)
            fl = []
            for k in range(1, floors + 1):
                f = dungeon_floor(seed * 19 + i, variant, k, floors, level + k - 1, id=f"dungeon{i}_{k}", name=name)
                maps[f.id] = f
                fl.append(f)
            e["to"], e["at"], e["arrive_facing"] = fl[0].id, list(fl[0].start), "s"
            e["name"] = name
            for k, f in enumerate(fl):
                up = next(x for x in f.exits if x["kind"] == "stairs_up")
                down = next(x for x in f.exits if x["kind"] == "stairs_down")
                if k == 0:
                    up["to"], up["at"], up["arrive_facing"] = ow.id, list(back), "s"
                else:
                    prev = fl[k - 1]
                    pd = next(x for x in prev.exits if x["kind"] == "stairs_down")
                    up["to"], up["at"] = prev.id, _beside(prev, pd["cell"])
                    pd["to"], pd["at"] = f.id, list(f.start)
                if k == len(fl) - 1:
                    down["to"], down["at"] = ow.id, list(back)     # the way out once the boss is beaten
    _local_quests(maps, ow)
    return World(seed, maps, ow.id)


def _local_quests(maps, ow):
    """Points the towns' quests at this world: its dungeons (and their foes and bosses) and region."""
    import json
    dungeons = []
    for e in ow.exits:
        if e["kind"] == "dungeon":
            floors = sorted((m for m in maps.values() if m.id.startswith(e["to"].rsplit("_", 1)[0] + "_")),
                            key=lambda m: m.depth)
            boss = next((n for n in floors[-1].npcs if n["role"] == "boss"), None)
            dungeons.append({"name": e["name"], "floors": [m.id for m in floors],
                             "foes": floors[0].zones["floor"]["foes"], "boss": boss})
    if not dungeons:
        return
    for k, t in enumerate(m for m in maps.values() if m.kind == "town"):
        v = t.village
        d = dungeons[k % len(dungeons)]
        swaps = [(v["dungeon"], d["name"]), (v["region"], ow.name), (v["town"], t.name)]
        for q in v["quests"]:
            q["dungeon"] = d["floors"][0]
            swaps.append((q["place"], d["name"]))
            obj = q["objectives"][0]
            if q["type"] in ("slay", "boss") and obj.get("target"):
                old = obj["target"]
                new = d["boss"]["foe"]["variant"] if q["type"] == "boss" and d["boss"] else d["foes"][0]
                old_name, new_name = rpg.enemy(old)["kind"].lower(), rpg.enemy(new)["kind"].lower()
                swaps += [(rpg._plural(old_name), rpg._plural(new_name)), (old_name, new_name)]
                obj["target"], obj["asset"] = new, rpg.enemy(new)["asset"]
                if q["type"] == "boss" and d["boss"]:
                    swaps.append((obj.get("elite", "\0"), d["boss"]["name"]))
                    obj["elite"] = d["boss"]["name"]
        text = json.dumps(v["quests"])
        npcs = json.dumps(t.npcs)
        for a, b in swaps:
            if a and a != b:
                text, npcs = text.replace(a, b), npcs.replace(a, b)
        v["quests"], t.npcs = json.loads(text), json.loads(npcs)
        v["town"], v["dungeon"], v["region"] = t.name, d["name"], ow.name


def _beside(m, cell):
    x, y = cell
    for dx, dy in ((0, 1), (1, 0), (-1, 0), (0, -1), (1, 1), (-1, 1)):
        if m.walkable(x + dx, y + dy) and not m.exit_at(x + dx, y + dy):
            return [x + dx, y + dy]
    return [x, y]


# ---------------------------------------------------------------------------------- sprites

def _atlas(layout):
    from . import texgen
    return texgen.atlas_image("woodland", "blue", 64, layout=layout)


def _thin(clip, n):
    """A clip cut down to n evenly spaced frames (the classic few-frame look, and much faster to draw)."""
    ms = clip["models"]
    if n is None or len(ms) <= n:
        return clip
    pick = [ms[int(i * len(ms) / n)] for i in range(n)]
    return dict(clip, models=pick, fps=max(1, round(clip["fps"] * n / len(ms))))


def walker_clips(asset="characters/fantasy", variant="knight", seed=0, params=None, battle=False, frames=FRAMES):
    """Clips for a walker: idle and walk (and attack, hit, die with battle=True), thinned to frames
    ({clip: count}, or None for every frame). Characters default to the chibi style."""
    from . import registry
    a = registry.get(asset)
    p = dict(params or {})
    if "style" in a.params and "style" not in p:
        p["style"] = "chibi"
    clips = a.clips(variant, seed, **p) if a.clips_take_params else a.clips(variant, seed)
    want = ["idle", "walk"] + (["attack", "hit", "die"] if battle else [])
    return {k: _thin(clips[k], (frames or {}).get(k)) for k in want if k in clips}, a.layout


def shadow_light(elevation):
    """The view-space light that casts short shadows (SHADOW) down and right, for a view's elevation."""
    e = math.radians(elevation)
    up = np.array([0.0, math.cos(e), math.sin(e)])           # the ground's normal, seen from the camera
    away = np.array([0.0, math.sin(e), -math.cos(e)])        # along the ground, up the screen
    return tuple(up + SHADOW[0] * np.array([-1.0, 0.0, 0.0]) + SHADOW[1] * away)


def _sheet(clips, layout, view, scale, directions, shadow="under", static=None, supersample=2):
    v = "iso" if view == "iso" else "oblique"
    return views.sheet(clips, _atlas(layout), v, scale, directions=directions, shadow=shadow, static=static,
                       supersample=supersample, shadow_light=shadow_light(views.VIEWS[v]["elevation"]))


def walker_sheet(variant="knight", view="topdown", tile=32, asset="characters/fantasy", seed=0, params=None,
                 frames=FRAMES, rows=None, directions=None):
    """A walking sprite sheet: rows idle then walk, columns s, w, n, e (views.sheet's info).
    rows: only these clips; directions: only these facings (names)."""
    clips, layout = walker_clips(asset, variant, seed, params, frames=frames)
    if rows is not None:
        clips = {k: clips[k] for k in rows}
    cols = [c for c in facings(view) if directions is None or c[0] in directions]
    return _sheet(clips, layout, view, ppm(view, tile), cols)


def object_sheet(asset, variant, view="topdown", tile=32, kind="prop", seed=0):
    """One still sprite of a building, tree, prop or marker at the map's scale (SCALE[kind])."""
    from . import registry
    a = registry.get(asset)
    model = a.build(variant, seed)
    if kind == "dungeon":                   # an entrance's ground slab would hide the map around it
        model = views.without_parts(model, ["ground"])
    clips = {"idle": {"models": [model], "fps": 1, "loop": False}}
    turn = 45.0 if view == "iso" else 0.0
    return _sheet(clips, a.layout, view, ppm(view, tile) * SCALE.get(kind, 1.0), [("s", turn)], static=True)


def battler_sheet(model, side="foe", ppm_=48.0):
    """A battle sprite: rows idle, attack, hit, die, one column. Foes face right and towards you,
    the party left (a three-quarter view from 35 degrees). model: {"asset", "variant", "params", "seed"},
    as Map npcs and rpg.enemy()["model"] give it."""
    clips, layout = walker_clips(model["asset"], model["variant"], model.get("seed", 0), model.get("params"),
                                 battle=True)
    az = 300.0 if side == "foe" else 60.0
    return views.sheet(clips, _atlas(layout), "rts", ppm_, directions=[(side, az)], shadow="under", supersample=2,
                       shadow_light=shadow_light(views.VIEWS["rts"]["elevation"]))


def models(m):
    """Every sprite a map needs: {(asset, variant, kind): None} for objects, and the people's models."""
    objs = sorted({(o["asset"], o["variant"], o["kind"]) for o in m.objects})
    people = []
    seen = set()
    for n in m.npcs:
        md = n["model"]
        key = (md["asset"], md["variant"], md.get("seed", 0))
        if key not in seen:
            seen.add(key)
            people.append(md)
    return objs, people


def _blit(out, img, x, y):
    h, w = img.shape[:2]
    H, W = out.shape[:2]
    x0, y0 = int(round(x)), int(round(y))
    sx0, sy0 = max(0, -x0), max(0, -y0)
    ex, ey = min(w, W - x0), min(h, H - y0)
    if ex <= sx0 or ey <= sy0:
        return
    src = img[sy0:ey, sx0:ex].astype(float)
    dst = out[y0 + sy0:y0 + ey, x0 + sx0:x0 + ex]
    a = src[..., 3:4] / 255.0
    dst[..., :3] = dst[..., :3] * (1 - a) + src[..., :3] * a
    dst[..., 3:4] = np.maximum(dst[..., 3:4], src[..., 3:4])


def preview(m, view="topdown", tile=24, people=True, ts=None):
    """The whole map as one RGBA image: ground, then objects and people back to front."""
    ts = ts or tileset(tile, view)
    out = tiles.render_layers(m.layers(ts), ts).astype(float)
    cache = {}

    def frame(key, make):
        if key not in cache:
            img, info = make()
            w, h = info["cell"]
            cache[key] = (img[:h, :w], info["anchor"])
        return cache[key]
    rows = m.height if view == "iso" else 0
    for _, what, d in m.drawables(view):
        if what == "object":
            img, anchor = frame(("o", d["asset"], d["variant"], d["kind"]),
                                lambda: object_sheet(d["asset"], d["variant"], view, tile, d["kind"]))
            x, y = d["pos"]
        else:
            if not people:
                continue
            md = d["model"]
            img, anchor = frame(("n", md["asset"], md["variant"], md.get("seed", 0)),
                                lambda: walker_sheet(md["variant"], view, tile, md["asset"], md.get("seed", 0),
                                                     md.get("params"), {"idle": 1}, ["idle"], ["s"]))
            x, y = d["cell"][0] + 0.5, d["cell"][1] + 0.5
        px, py = screen(view, x, y, tile, rows)
        _blit(out, img, px - anchor[0], py - anchor[1])
    return np.clip(out, 0, 255).astype(np.uint8)
