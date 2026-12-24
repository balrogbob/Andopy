"""Encounters and loot for game levels: who waits where, what they carry,
what is in the chests and which key opens what. Works on any level-shaped
asset (dungeons, walkable buildings, castles, pyramids and tombs, megablock
storeys) or on a dungeon map, and gives plain dicts, JSON-ready.

    from procibattle import encounters, registry
    m = registry.build("tomb/pyramid", "great", 2)
    e = encounters.place(m, level=6, seed=1)
    e["encounters"][0]["spawns"][0]    # {"enemy": {rpg.enemy stats}, "pos": [x, y, z], "yaw": a, ...}
    e["loot"], e["keys"], e["locks"], e["boss"], e["hazards"], e["objectives"]
    encounters.for_asset("dungeon/dungeon", "crypt", 3, level=4)

How it works: the level is walked from its entrance (with procibattle.nav,
or over the cells of a dungeon map), so every area (a room, a passage, a
stretch of corridor) gets a depth, the metres walked to reach it, and a
danger from 0 at the door to 1 at the far end. Areas the walk can't reach
are left alone. Each area's level is the party level plus up to `spread`
more with danger.

Enemies come from a pool for the level's theme (crypt, tomb, cave, mine,
sewer, prison, castle, house, western, modern, cyber, dead_mall, dead_school,
dead_hospital, ship, derelict...; POOLS) and are
picked to suit the area's level (rpg.TIER_LEVELS). Groups are shaped by the
lead's behaviour: packs and swarms come in numbers, archers bring melee
friends, guardians stand alone. Kinds: "group" (in a room), "patrol" (along a
passage, with a route), "ambush" (in hiding, sprung when the player comes
near) and "guard" (at the level's guard spots). The deepest important room
(a tomb's burial chamber, the dungeon's exit room, else the deepest big
room) holds the "boss": an elite and its followers. Every spawn has its
stats (rpg.enemy: "model" names the asset to build), position, facing and
what it drops (rpg.loot, rolled).

Loot: the level's own loot spots and containers (chests, sarcophagi,
barrels and crates in dungeon maps), caches in quiet dead ends when there
are too few, and the boss's hoard. Contents are rolled with rpg.loot and
get better with danger. One door into the boss's room is locked, its key
carried by the strongest foe that can be reached without going through it
(or left lying about); the best chest is locked too, its key on the boss.
Open country (the region kit's levels) is parted into squares of land, some
with a group in them; the ones by the way in stay quiet.
Traps already in the level (pyramids and tombs) come back as "hazards" with
damage for the level.

Standard library plus procibattle.nav (numpy) for model levels.
"""

import heapq
import math
import random

from . import rpg
from .regioneras import ERAS as NEW_ERAS

FORMAT = "procibattle.encounters/1"
LAND = 32.0         # metres: a square of open country, which holds an encounter or not
DIFFICULTY = {"easy": 0.6, "normal": 1.0, "hard": 1.45, "deadly": 2.0}

POOLS = {
    "dungeon": ["goblin", "goblin_archer", "orc", "orc_brute", "skeleton", "giant_rat", "spider", "cultist", "ogre",
                "bandit", "troll"],
    "crypt": ["skeleton", "skeleton_warrior", "skeleton_archer", "zombie", "ghost", "giant_rat", "bat", "spider",
              "cultist", "dark_knight"],
    "tomb": ["skeleton", "skeleton_warrior", "skeleton_archer", "zombie", "ghost", "scorpion", "beetle",
             "giant_spider", "giant_bat", "stone"],
    "prison": ["bandit", "bandit_archer", "brigand", "orc", "giant_rat", "zombie", "cultist", "dark_knight"],
    "sewer": ["giant_rat", "slime", "slime_purple", "ooze", "spider", "zombie", "bandit", "giant_spider"],
    "cave": ["bat", "giant_bat", "spider", "giant_spider", "slime", "slime_blue", "bear", "lizard", "goblin",
             "troll", "ooze"],
    "mine": ["goblin", "goblin_archer", "orc", "orc_brute", "bat", "stone", "crystal", "giant_rat", "beetle"],
    "castle": ["bandit", "bandit_archer", "brigand", "cultist", "dark_knight", "orc", "orc_brute", "goblin_archer"],
    "house": ["bandit", "bandit_archer", "brigand", "cultist", "giant_rat", "dark_knight"],
    "western": ["outlaw", "desperado", "gunslinger", "scorpion", "giant_rat"],
    "modern": ["thug", "gunman", "enforcer", "giant_rat"],
    "dead_mall": ["zombie", "giant_rat", "thug", "gunman", "spider", "slime"],
    "dead_school": ["zombie", "ghost", "giant_rat", "spider", "slime", "thug"],
    "dead_hospital": ["zombie", "ghost", "slime", "giant_rat", "spider", "thug"],
    "cyber": ["ganger", "netrunner", "street_samurai", "corp_security", "giant_rat"],
    "ship": ["bandit", "bandit_archer", "brigand", "cultist", "giant_rat", "skeleton"],
    # the open country of a region's setting (procibattle.regioneras)
    "norse": ["wolf", "dire_wolf", "bear", "boar", "bandit", "brigand", "troll", "ice"],
    "classical": ["bandit", "bandit_archer", "brigand", "boar", "wolf", "great_cat", "stone"],
    "eastern": ["bandit", "bandit_archer", "brigand", "boar", "wolf", "bear", "ghost", "mossy"],
    "bazaar": ["bandit", "bandit_archer", "brigand", "scorpion", "lizard", "beetle", "great_cat"],
    "steampunk": ["outlaw", "desperado", "gunslinger", "giant_rat", "crow", "wolf"],
    "gothic": ["skeleton", "skeleton_warrior", "zombie", "ghost", "wolf", "dire_wolf", "bat", "crow", "cultist"],
    "wasteland": ["thug", "gunman", "enforcer", "giant_rat", "scorpion", "lizard", "slime"],
    "jungle": ["great_cat", "lizard", "giant_spider", "spider", "boar", "beetle", "giant_bat", "mossy"],
    "derelict": ["slime", "slime_purple", "ooze", "giant_spider", "zombie", "ghost"],
}
SETTING = {"western": "western", "modern": "modern", "cyber": "cyber", "dead_mall": "modern",
           "dead_school": "modern", "dead_hospital": "modern", "derelict": "cyber",
           "steampunk": "western", "wasteland": "modern"}   # else fantasy
SAFE = {"entrance", "stairwell", "stairs", "lift", "shaft", "utility", "lobby", "well", "stairway"}
PASSAGES = {"corridor", "passage", "walkway", "tunnel", "gallery", "landing", "hall", "street"}
BOSS_ROOMS = ("burial", "throne", "great_hall", "solar", "keep", "penthouse", "boss")
#  dungeon map features that hold something: table
CONTAINERS = {"chest": "chest", "gold": "hoard", "sarcophagus": "undead", "barrel": "barrel", "crate": "crate",
              "urn": "barrel", "sacks": "crate", "weapon_rack": "humanoid", "skeleton": "undead"}
LOCKABLE = {"door", "wood", "iron", "slab", "glass", "metal", "hab", "security", "steel", "gate"}
KEY_NAMES = {"fantasy": ["Iron Key", "Bronze Key", "Bone Key", "Rusted Key", "Silver Key"],
             "western": ["Brass Key", "Strongbox Key"], "modern": ["Key Card", "Office Key", "Padlock Key"],
             "cyber": ["Access Chip", "Keycard", "Override Token"]}
RELICS = {"fantasy": ["idol", "crown", "goblet"], "western": ["gold_bar", "ring"], "modern": ["gem", "ring"],
          "cyber": ["data_chip", "gem"]}
CAPTIVES = {"fantasy": ("characters/fantasy", ["peasant", "merchant", "cleric"]),
            "western": ("characters/western", ["townsfolk", "rancher", "prospector"]),
            "modern": ("characters/modern", ["civilian", "office", "medic"]),
            "cyber": ("characters/cyber", ["corpo", "medtech", "netrunner"])}
TRAP_DAMAGE = {"pit": (8, 14, "pierce"), "spikes": (5, 10, "pierce"), "darts": (3, 6, "poison"),
               "blade": (7, 12, "slash"), "crusher": (12, 20, "blunt"), "boulder": (14, 24, "blunt")}


# ---------------------------------------------------------------- the walk

class _Field:
    """Where a walker can stand (points), how they join, how far each is from the entrance."""

    def __init__(self, pts, moves, sources):
        self.pts, self.moves = pts, moves
        self.dist = self.walk(sources)

    def walk(self, sources, blocked=()):
        dist = [math.inf] * len(self.pts)
        q = []
        for s in sources:
            if s not in blocked:
                dist[s] = 0.0
                q.append((0.0, s))
        heapq.heapify(q)
        while q:
            d, n = heapq.heappop(q)
            if d > dist[n]:
                continue
            for m, c in self.moves(n):
                if m in blocked:
                    continue
                if d + c < dist[m]:
                    dist[m] = d + c
                    heapq.heappush(q, (d + c, m))
        return dist


def _grid_field(model, cell):
    from . import nav
    meta = model.meta
    keep = {p for t in meta.get("traps", []) for p in t.get("parts", []) if "_blade" not in p}
    skip = [j["part"] for j in meta.get("joints", []) if j["part"] not in keep]
    skip += [s["part"] for s in meta.get("seals", []) + meta.get("secrets", [])]
    skip += [p for pl in meta.get("plugs", []) for p in pl["parts"]]
    skip += [p for d in meta.get("doors", []) for p in d.get("parts", [])]
    skip += [n for n in model.parts if "_blade" in n]
    g = nav.from_model(model, cell=cell, skip_joints=False, skip=[s for s in skip if s in model.parts])
    walkable = [n for n in range(len(g.node_y)) if g.walk[n]]
    index = {n: i for i, n in enumerate(walkable)}
    pts = [g.centre(n) for n in walkable]
    climbs = {}     # ladders: the foot and the head joined, at a cost by the height climbed
    for k in meta.get("links", []):
        if k.get("climb") and k.get("bottom") and k.get("top"):
            a, b = g.nearest(*k["bottom"][0][:3], radius=1.5), g.nearest(*k["top"][0][:3], radius=1.5)
            if a in index and b in index:
                c = 2.0 * abs(k["top"][0][1] - k["bottom"][0][1]) + 1.0
                climbs.setdefault(index[a], []).append((index[b], c))
                climbs.setdefault(index[b], []).append((index[a], c))

    def moves(i):
        for m, c in g._moves(walkable[i]):
            j = index.get(m)
            if j is not None:
                yield j, c
        yield from climbs.get(i, ())
    sources = []
    ent = (meta.get("spots") or {}).get("entrance") or []
    for e in ent:
        n = g.nearest(e[0], e[1], e[2], radius=3.0)
        if n is not None and n in index:
            sources.append(index[n])
    if not sources:     # a slice with no way in of its own: start from its stairs and lifts
        for r in meta.get("rooms", []):
            if r.get("kind") in ("stairwell", "stairs", "lift", "lobby", "entrance"):
                sources += [i for i, p in enumerate(pts) if _in_rect(p, r)]
    if not sources and _open_country(meta):     # no way in marked: from where levelpack stands the player
        from . import levelpack
        n = g.nearest(*levelpack.start_of(model, g)[:3], radius=3.0)
        if n in index:
            sources.append(index[n])
    if not sources and pts:
        lo = min(p[1] for p in pts)
        zmax = max(p[2] for p in pts if p[1] < lo + 0.5)
        sources = [min(range(len(pts)), key=lambda i: abs(pts[i][0]) + abs(pts[i][2] - zmax) + 5 * (pts[i][1] - lo))]
    return _Field(pts, moves, sources), g


def _in_rect(p, r, dy=1.2):
    x0, z0, x1, z1 = r["rect"]
    return x0 - 1e-6 <= p[0] <= x1 + 1e-6 and z0 - 1e-6 <= p[2] <= z1 + 1e-6 and \
        abs(p[1] - r.get("y", 0.0)) < r.get("tall", dy)


def _map_field(mp, origin):
    cell = mp["cell"]
    ox, oz = origin
    cells = [(i, j) for j, row in enumerate(mp["grid"]) for i, ch in enumerate(row) if ch != "#"]
    index = {c: k for k, c in enumerate(cells)}
    pts = [(ox + (i + 0.5) * cell, 0.0, oz + (j + 0.5) * cell) for i, j in cells]

    def moves(k):
        i, j = cells[k]
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            m = index.get((i + di, j + dj))
            if m is not None:
                yield m, cell
    start = index.get(tuple(mp["start"]))
    return _Field(pts, moves, [start] if start is not None else [0]), cells, index


# ---------------------------------------------------------------- areas

def _areas_from_rooms(field, rooms):
    """Each meta room as an area, holding the walk points inside it."""
    out = []
    owner = [None] * len(field.pts)
    for r in rooms:
        if "rect" not in r:
            continue
        a = {"id": len(out), "room": r.get("id"), "kind": r.get("kind", "room"), "floor": r.get("floor", 0),
             "y": float(r.get("y", 0.0)), "rect": [round(v, 3) for v in r["rect"]], "nodes": []}
        out.append(a)
    # assign points (rooms can share edges: first wins, by height then rect)
    by_y = sorted(out, key=lambda a: a["y"])
    for k, p in enumerate(field.pts):
        for a in by_y:
            if _in_rect(p, a):
                a["nodes"].append(k)
                owner[k] = a["id"]
                break
    return out, owner


def _open_country(meta):
    """Whether a level is a region's chunk: a town and the land round it, with no rooms of its own."""
    return meta.get("kit") == "region" and "region" in meta and not meta.get("rooms") and \
        meta["region"].get("era") == meta.get("asset", "").split("/")[-1]


def _areas_outdoors(field, model):
    """Open country in squares of LAND metres; the ones round the way in are the "entrance"."""
    lo, hi = model.world_mesh().bounds()
    nx, nz = (max(1, round((hi[k] - lo[k]) / LAND)) for k in (0, 2))
    sx, sz = (hi[0] - lo[0]) / nx, (hi[2] - lo[2]) / nz
    squares, owner = {}, [None] * len(field.pts)
    for k, p in enumerate(field.pts):
        if field.dist[k] < math.inf:
            squares.setdefault((min(nx - 1, int((p[0] - lo[0]) / sx)), min(nz - 1, int((p[2] - lo[2]) / sz))),
                               []).append(k)
    out = []
    for (i, j), nodes in sorted(squares.items()):
        ys = [field.pts[k][1] for k in nodes]
        y = (min(ys) + max(ys)) / 2
        for k in nodes:
            owner[k] = len(out)
        out.append({"id": len(out), "room": None, "floor": 0, "y": round(y, 3), "tall": max(ys) - y + 1.2,
                    "kind": "entrance" if min(field.dist[k] for k in nodes) < LAND / 3 else "land", "nodes": nodes,
                    "rect": [round(v, 3) for v in (lo[0] + i * sx, lo[2] + j * sz,
                                                   lo[0] + (i + 1) * sx, lo[2] + (j + 1) * sz)]})
    return out, owner


def _areas_from_map(field, mp, cells):
    out, owner = [], [None] * len(field.pts)
    rooms = {r["id"]: r for r in mp.get("rooms", [])}
    reg = mp.get("region")
    for rid, r in rooms.items():
        out.append({"id": len(out), "room": rid, "kind": r.get("theme", "room"), "floor": 0, "y": 0.0, "nodes": []})
    slot = {a["room"]: a for a in out}
    loose = []
    for k, (i, j) in enumerate(cells):
        rid = reg[j][i] if reg else -1
        if rid in slot:
            slot[rid]["nodes"].append(k)
            owner[k] = slot[rid]["id"]
        else:
            loose.append(k)
    # corridors: connected runs of the cells outside rooms, cut into stretches of about 10 cells
    left = set(loose)
    while left:
        s = min(left)
        run, stack = [], [s]
        left.discard(s)
        while stack:
            n = stack.pop()
            run.append(n)
            for m, _ in field.moves(n):
                if m in left:
                    left.discard(m)
                    stack.append(m)
        run.sort(key=lambda n: field.dist[n])
        for c0 in range(0, len(run), 10):
            part = run[c0:c0 + 10]
            a = {"id": len(out), "room": None, "kind": "corridor", "floor": 0, "y": 0.0, "nodes": part}
            for n in part:
                owner[n] = a["id"]
            out.append(a)
    half = mp["cell"] / 2
    for a in out:
        if a["nodes"]:
            xs = [field.pts[n][0] for n in a["nodes"]]
            zs = [field.pts[n][2] for n in a["nodes"]]
            a["rect"] = [min(xs) - half, min(zs) - half, max(xs) + half, max(zs) + half]
        else:
            a["rect"] = [0.0, 0.0, 0.0, 0.0]
    return out, owner


def _finish_areas(field, areas, cell, level, spread):
    far = max((d for d in field.dist if d < math.inf), default=1.0) or 1.0
    for a in areas:
        reach = [n for n in a["nodes"] if field.dist[n] < math.inf]
        a["reachable"] = bool(reach)
        a["nodes"] = reach
        a["size"] = round(len(reach) * cell * cell, 2)
        if reach:
            near = min(reach, key=lambda n: field.dist[n])
            a["entry"] = [round(v, 3) for v in field.pts[near]]
            a["depth"] = round(field.dist[near], 2)
            a["danger"] = round(min(1.0, (field.dist[near] + 0.5 * cell) / far), 3)
            cx = sum(field.pts[n][0] for n in reach) / len(reach)
            cz = sum(field.pts[n][2] for n in reach) / len(reach)
            mid = min(reach, key=lambda n: (field.pts[n][0] - cx) ** 2 + (field.pts[n][2] - cz) ** 2)
            a["centre"] = [round(v, 3) for v in field.pts[mid]]
        else:
            a["entry"], a["depth"], a["danger"], a["centre"] = None, None, None, None
        a["level"] = max(1, level + round(spread * (a["danger"] or 0.0)))
    return far


# ---------------------------------------------------------------- choosing foes

def _stats(variant):
    return rpg.FOES[variant] if variant in rpg.FOES else rpg.ENEMIES[variant]


def _suits(pool, level):
    """The pool's foes for a level: those whose tier covers it, else the nearest tiers."""
    def gap(v):
        lo, hi = rpg.TIER_LEVELS[_stats(v)[6]]
        return 0 if lo <= level <= hi else min(abs(level - lo), abs(level - hi))
    best = min(gap(v) for v in pool)
    return [v for v in pool if gap(v) == best]


def _group(r, pool, level, size, kind, mult):
    """[(variant, elite)] for one encounter."""
    lead = r.choice(_suits(pool, level))
    beh = _stats(lead)[7]
    room = max(1, round(size / 14.0 * mult))
    grow = mult ** 0.5      # harder: bigger crowds too
    if beh in ("guardian", "territorial", "boss", "regenerating"):
        n = 1 if size < 40 else 2
        out = [lead] * n
    elif beh in ("swarm",):
        out = [lead] * min(round(9 * grow), room + 2)
    elif beh in ("pack",):
        out = [lead] * min(round(6 * grow), max(2, room + 1))
    elif beh == "ranged":
        friends = [v for v in _suits(pool, level) if _stats(v)[7] != "ranged"] or [lead]
        n = min(round(5 * grow), max(2, room))
        out = [lead] * ((n + 1) // 2) + [r.choice(friends) for _ in range(n // 2)]
    else:
        out = [lead] * min(round(4 * grow), max(1, room))
    if kind == "patrol":
        out = out[:3]
    elif kind == "ambush":
        out = out[:4]
    return [(v, False) for v in out]


def _boss_group(r, pool, level, size):
    lead = max(_suits(pool, level + 2), key=lambda v: (_stats(v)[6], _stats(v)[5], v))
    lesser = [v for v in _suits(pool, max(1, level - 2)) if v != lead] or [lead]
    n = max(1, min(4, round(size / 20.0)))
    return [(lead, True)] + [(r.choice(lesser), False) for _ in range(n)]


def _spread(r, field, nodes, n, gap=1.2, far_from=None):
    """n points among `nodes`, at least `gap` apart where possible."""
    order = list(nodes)
    r.shuffle(order)
    if far_from is not None:
        order.sort(key=lambda k: -((field.pts[k][0] - far_from[0]) ** 2 + (field.pts[k][2] - far_from[2]) ** 2))
        order = order[:max(n * 3, len(order) // 3)]
        r.shuffle(order)
    got = []
    for k in order:
        p = field.pts[k]
        if all((p[0] - q[0]) ** 2 + (p[2] - q[2]) ** 2 >= gap * gap for q in got):
            got.append(p)
            if len(got) == n:
                break
    while got and len(got) < n:
        got.append(got[len(got) % max(1, len(got))])
    return got


def _yaw(p, q):
    return round(math.atan2(q[0] - p[0], q[2] - p[2]), 4)


# ---------------------------------------------------------------- the placer

def _theme(meta):
    kit, variant = meta.get("kit"), meta.get("variant")
    if kit == "dungeon" or "map" in meta:
        return variant if variant in POOLS else "dungeon"
    if kit == "region" and meta.get("region", {}).get("era") in NEW_ERAS:
        return meta["region"]["era"]
    if kit == "tomb":
        return "tomb"
    if kit == "castle":
        return "castle"
    if kit == "walkable":
        style = meta.get("style")
        if variant in ("arcology", "hab_stack", "corp_spire", "vertical_slum") or "megablock" in meta:
            return "cyber"
        if "mall" in meta:
            return "dead_mall" if meta["mall"].get("decay", 0) >= 0.5 else "modern"
        if "school" in meta:
            return "dead_school" if meta["school"].get("decay", 0) >= 0.5 else "modern"
        if "hospital" in meta:
            return "dead_hospital" if meta["hospital"].get("decay", 0) >= 0.5 else "modern"
        if "ship" in meta:
            return "ship" if meta["ship"].get("era") == "medieval" else "modern"
        if "spaceship" in meta or "orbital" in meta:
            return "derelict" if meta.get("spaceship", meta.get("orbital"))["decay"] >= 0.5 else "cyber"
        if "station" in meta:
            return "dead_school" if meta["station"].get("decay", 0) >= 0.5 else "modern"
        if style in ("modern", "office", "apartment") or "building" in meta:
            return "modern"
        if style == "western":
            return "western"
        return "house"
    tags = set(meta.get("tags", ()))
    for t in ("cyber", "modern", "western"):
        if t in tags:
            return t
    return "dungeon"


def place(level_or_map, level=1, seed=0, difficulty="normal", density=0.6, spread=3, theme=None, setting=None,
          cell=0.25, luck=0.0):
    """Encounters, loot, keys and locks for a built level (a Model from a
    level asset) or a dungeon map dict (see the module docstring).

    level: the party's level at the door; spread: how many levels harder the
    far end is; difficulty: easy, normal, hard or deadly (bigger groups);
    density: about how many of the rooms hold something (0 to 1); theme:
    a POOLS name (default: from the asset); cell: walk-grid size in metres."""
    if difficulty not in DIFFICULTY:
        raise ValueError(f"unknown difficulty {difficulty!r}: use one of {list(DIFFICULTY)}")
    mult = DIFFICULTY[difficulty]
    is_map = isinstance(level_or_map, dict)
    meta = {"map": level_or_map} if is_map else level_or_map.meta
    theme = theme or _theme(meta)
    if theme not in POOLS:
        raise ValueError(f"unknown theme {theme!r}: use one of {list(POOLS)}")
    setting = setting or SETTING.get(theme, "fantasy")
    pool = POOLS[theme]
    name = f"{meta.get('asset', 'map')}:{meta.get('variant', '')}:{meta.get('seed', '')}"
    base = f"encounters-{name}-{seed}-{level}-{theme}"
    r = random.Random(base)

    mp = meta.get("map")
    if mp is not None:
        origin = meta.get("origin") or [-mp["width"] * mp["cell"] / 2, 0.0, -mp["height"] * mp["cell"] / 2]
        field, cells, cindex = _map_field(mp, (origin[0], origin[2]))
        areas, owner = _areas_from_map(field, mp, cells)
        step = mp["cell"]
    else:
        field, _ = _grid_field(level_or_map, cell)
        areas, owner = _areas_outdoors(field, level_or_map) if _open_country(meta) else \
            _areas_from_rooms(field, meta.get("rooms", []))
        step = cell
    _finish_areas(field, areas, step, level, spread)
    live = [a for a in areas if a["reachable"]]

    # where the boss is
    boss_area = None
    chambers = meta.get("chambers") or {}
    if "burial" in chambers:
        boss_area = next((a for a in live if a["room"] == chambers["burial"]), None)
    if boss_area is None and mp is not None and mp.get("exit"):
        k = cindex.get(tuple(mp["exit"]))
        if k is not None and owner[k] is not None and areas[owner[k]]["reachable"]:
            boss_area = areas[owner[k]]
            if boss_area["kind"] == "corridor":
                boss_area = None
    if boss_area is None:
        named = [a for a in live if a["kind"] in BOSS_ROOMS and a["size"] >= 12]
        big = [a for a in live if a["kind"] not in SAFE | PASSAGES and a["size"] >= 16] or \
            [a for a in live if a["kind"] not in SAFE] or live
        boss_area = max(named or big, key=lambda a: (a["depth"], a["size"])) if (named or big) else None

    spots = meta.get("spots") or {}
    guard_spots = [s for s in spots.get("guard", [])]
    encounters, enc_of_area = [], {}

    def roll_spawns(e, group, pts, face, ra):
        e["spawns"] = []
        for k, ((variant, elite), p) in enumerate(zip(group, pts)):
            s = ra.randrange(10 ** 6)
            foe = rpg.enemy(variant, e["level"] + (1 if elite else 0), elite=elite, seed=s)
            e["spawns"].append({"enemy": foe, "pos": [round(v, 3) for v in p], "yaw": _yaw(p, face),
                                "drops": rpg.loot(foe["loot"], foe["level"], s, luck, setting)})
        e["xp"] = sum(sp["enemy"]["xp"] for sp in e["spawns"])

    def new(area, kind, group, pts, face, ra):
        e = {"id": len(encounters), "area": area["id"], "kind": kind, "level": area["level"],
             "trigger": {"kind": "enter", "rect": area["rect"], "y": area["y"]}}
        roll_spawns(e, group, pts, face, ra)
        encounters.append(e)
        enc_of_area.setdefault(area["id"], []).append(e["id"])
        return e

    boss = None
    if boss_area is not None:
        group = _boss_group(r, pool, boss_area["level"], boss_area["size"])
        lead_spot = spots.get("burial", [None])[0] if "burial" in chambers else None
        pts = _spread(r, field, boss_area["nodes"], len(group), 1.5, far_from=boss_area["entry"])
        if lead_spot is not None:
            pts[0] = tuple(lead_spot[:3])
        boss = new(boss_area, "boss", group, pts, boss_area["entry"], r)

    traps = meta.get("traps") or []
    trap_areas = {}
    for t in traps:
        p = t.get("pos")
        if p is None:
            continue
        for a in live:
            if _in_rect(p, a):
                trap_areas.setdefault(a["id"], []).append(t)
                break
    open_ = [a for a in live if a is not boss_area and a["kind"] not in SAFE and a["depth"] >= 4.0 and a["size"] >= 3.0]
    rooms_ = [a for a in open_ if a["kind"] not in PASSAGES]
    halls = [a for a in open_ if a["kind"] in PASSAGES]

    def pick(cands, n):      # weighted by danger, without replacement
        keyed = sorted(cands, key=lambda a: -r.random() ** (1.0 / (0.35 + a["danger"])))
        return keyed[:n]
    chosen = pick(rooms_, max(1 if rooms_ and density > 0 else 0, round(density * len(rooms_)))) + \
        pick(halls, round(density * 0.5 * len(halls)))
    for a in sorted(chosen, key=lambda a: (a["depth"], a["id"])):
        ra = random.Random(f"{base}-area-{a['id']}")      # each area its own dice: difficulty only scales
        passage = a["kind"] in PASSAGES
        guards = [s for s in guard_spots if _in_rect(s, a)]
        beh_kind = "patrol" if passage and a["size"] >= 12 else "ambush" if a["id"] in trap_areas or passage else \
            "guard" if guards else "group"
        group = _group(ra, pool, a["level"], min(a["size"], 45.0) if "tall" in a else a["size"], beh_kind, mult)
        if beh_kind == "ambush" or _stats(group[0][0])[7] == "ambush":
            beh_kind = "ambush"
            pts = _spread(ra, field, a["nodes"], len(group), far_from=a["entry"])
        elif beh_kind == "guard":
            pts = [tuple(s[:3]) for s in guards[:len(group)]]
            pts += _spread(ra, field, a["nodes"], len(group) - len(pts))
        else:
            pts = _spread(ra, field, a["nodes"], len(group))
        e = new(a, beh_kind, group, pts, a["entry"], ra)
        if beh_kind == "ambush":
            e["trigger"] = {"kind": "near", "pos": a["entry"], "radius": 4.0}
        if beh_kind == "patrol":
            far = max(a["nodes"], key=lambda k: (field.pts[k][0] - a["entry"][0]) ** 2 +
                      (field.pts[k][2] - a["entry"][2]) ** 2)
            e["patrol"] = [a["entry"], [round(v, 3) for v in field.pts[far]]]
        if ra.random() < 0.12 + 0.25 * a["danger"] and e["spawns"]:     # a named leader now and then
            lead = e["spawns"][0]
            s = ra.randrange(10 ** 6)
            lead["enemy"] = rpg.enemy(lead["enemy"]["variant"], e["level"] + 1, elite=True, seed=s)
            lead["drops"] = rpg.loot(lead["enemy"]["loot"], lead["enemy"]["level"], s, luck, setting)
            e["xp"] = sum(sp["enemy"]["xp"] for sp in e["spawns"])

    # ------------------------------------------------------------ loot
    loot = []

    def chest(area, pos, yaw, table, kind, source=None):
        lv = area["level"] if area else level
        s = r.randrange(10 ** 6)
        got = rpg.loot(table, lv, s, luck + 0.3 * ((area or {}).get("danger") or 0.0), setting)
        item = {"id": len(loot), "area": area["id"] if area else None, "kind": kind, "table": table,
                "pos": [round(v, 3) for v in pos], "yaw": round(yaw, 4), "level": lv, "locked": False,
                "contents": got, "value": got["gold"] + sum(i.get("value", 0) for i in got["items"])}
        if source:
            item["source"] = source
        loot.append(item)
        return item

    def area_at(p):
        return next((a for a in live if _in_rect(p, a)), None)
    treasure_rooms = {chambers.get(k) for k in ("treasury", "burial")} - {None}
    for s in spots.get("loot", []):
        a = area_at(s)
        if a is None:
            continue
        rich = a["room"] in treasure_rooms
        chest(a, s[:3], s[3] if len(s) > 3 else 0.0, "hoard" if rich and r.random() < 0.5 else "chest",
              "hoard" if rich else "chest", "spot")
    if mp is not None:
        for f in mp.get("features", []):
            table = CONTAINERS.get(f["kind"])
            k = cindex.get(tuple(f["cell"]))
            if table is None or k is None or owner[k] is None or not areas[owner[k]]["reachable"]:
                continue
            chest(areas[owner[k]], field.pts[k], 0.0, table, f["kind"], "feature")
    want = max(2, len([a for a in live if a["kind"] not in SAFE | PASSAGES]) // 3)
    if len([q for q in loot if q["table"] in ("chest", "hoard")]) < want:
        has = {q["area"] for q in loot}
        quiet = sorted([a for a in live if a["id"] not in has and a is not boss_area and a["kind"] not in SAFE and
                        a["size"] >= 4 and a["depth"] > 6.0], key=lambda a: -a["depth"])
        for a in quiet[:want - len(loot)]:
            p = _spread(r, field, a["nodes"], 1, far_from=a["entry"])[0]
            chest(a, p, _yaw(p, a["entry"]), "chest" if setting == "fantasy" else "crate", "cache", "cache")
    if boss is not None and boss["spawns"]:
        lead = boss["spawns"][0]
        hoard = chest(boss_area, lead["pos"], lead["yaw"], "hoard", "hoard", "boss")
        hoard["guarded_by"] = boss["id"]

    # ------------------------------------------------------------ locks and keys
    keys, locks = [], []

    def key(opens, holder=None, pos=None):
        names = KEY_NAMES.get(setting, KEY_NAMES["fantasy"])
        k = {"id": f"key_{len(keys) + 1}", "name": r.choice(names), "opens": opens,
             "held_by": holder, "pos": pos}
        if setting == "fantasy":
            k["item"] = rpg.item("key", level, None, r.randrange(10 ** 6))
        keys.append(k)
        return k
    if boss_area is not None:
        door = None
        for d in meta.get("doors") or []:
            rooms = d.get("rooms") or []
            if boss_area["room"] in rooms and d.get("kind") in LOCKABLE and d.get("part"):
                door = {"part": d["part"], "pos": d.get("pos"), "kind": d.get("kind")}
                break
        if door is None and mp is not None:
            for d in mp.get("doors", []):
                if d.get("room") == boss_area["room"] and d.get("kind") in LOCKABLE:
                    k = cindex.get(tuple(d["cell"]))
                    door = {"cell": list(d["cell"]), "dir": d.get("dir"), "kind": d["kind"],
                            "pos": [round(v, 3) for v in field.pts[k]] if k is not None else None}
                    break
        if door is not None:
            # who can be reached without going through the boss's room
            blocked = set(boss_area["nodes"])
            sources = [n for n in range(len(field.pts)) if field.dist[n] == 0.0 and n not in blocked]
            free = field.walk(sources, blocked)
            ok = [e for e in encounters if e is not boss and any(free[n] < math.inf for n in areas[e["area"]]["nodes"])]
            holder = max(ok, key=lambda e: (max(sp["enemy"]["elite"] for sp in e["spawns"]), e["xp"], -e["id"])) \
                if ok else None
            pos = None
            if holder is None:
                places = [n for n in range(len(field.pts)) if free[n] < math.inf and free[n] > 3.0]
                pos = [round(v, 3) for v in field.pts[r.choice(places)]] if places else None
            k = key({"door": door}, holder["id"] if holder else None, pos)
            if holder is not None:
                holder["spawns"][0]["carries"] = k["id"]
            locks.append(dict(door, key=k["id"], what="door"))
    rich = [q for q in loot if q["table"] in ("chest", "hoard") and q["source"] != "boss"]
    if rich and boss is not None:
        best = max(rich, key=lambda q: (q["value"], q["id"]))
        best["locked"] = True
        k = key({"loot": best["id"]}, boss["id"])
        best["key"] = k["id"]
        boss["spawns"][0]["carries"] = boss["spawns"][0].get("carries") or k["id"]
        if boss["spawns"][0]["carries"] != k["id"]:
            boss["spawns"][0]["carries_also"] = k["id"]
        locks.append({"what": "loot", "loot": best["id"], "pos": best["pos"], "key": k["id"]})

    # ------------------------------------------------------------ objectives
    objectives = []
    if boss is not None:
        lead = boss["spawns"][0]
        objectives.append({"id": "slay", "kind": "slay", "encounter": boss["id"], "target": lead["enemy"]["name"],
                           "area": boss["area"], "pos": lead["pos"], "xp": boss["xp"]})
    deep = sorted([a for a in live if a is not boss_area and a["kind"] not in SAFE and a["size"] >= 4],
                  key=lambda a: -a["depth"])
    if deep or boss_area is not None:
        a = deep[0] if deep else boss_area
        p = _spread(r, field, a["nodes"], 1, far_from=a["entry"])[0]
        relic = rpg.item(r.choice(RELICS.get(setting, RELICS["fantasy"])), a["level"], "rare", r.randrange(10 ** 6))
        objectives.append({"id": "retrieve", "kind": "retrieve", "item": relic, "area": a["id"],
                           "pos": [round(v, 3) for v in p]})
    held = [s[:3] for s in spots.get("prisoner", [])]
    if mp is not None:
        for room in mp.get("rooms", []):
            if room.get("theme") == "cells":
                a = next((q for q in live if q["room"] == room["id"]), None)
                if a is not None:
                    held.append(_spread(r, field, a["nodes"], 1, far_from=a["entry"])[0])
    held = [h for h in held if area_at(h) is not None]
    if held:
        h = r.choice(held)
        a = area_at(h)
        asset, roles = CAPTIVES.get(setting, CAPTIVES["fantasy"])
        culture = "common" if setting != "fantasy" else r.choice(["common", "common", "dwarven", "elven"])
        objectives.append({"id": "rescue", "kind": "rescue", "name": rpg.person(r.randrange(10 ** 6), culture),
                           "model": {"asset": asset, "variant": r.choice(roles)}, "area": a["id"],
                           "pos": [round(v, 3) for v in h], "guarded_by": enc_of_area.get(a["id"], [])})
    if mp is not None and mp.get("exit") and cindex.get(tuple(mp["exit"])) is not None:
        objectives.append({"id": "exit", "kind": "reach", "pos": [round(v, 3) for v in
                                                                 field.pts[cindex[tuple(mp["exit"])]]]})
    else:
        src = next((n for n in range(len(field.pts)) if field.dist[n] == 0.0), None)
        if src is not None:
            objectives.append({"id": "escape", "kind": "reach", "pos": [round(v, 3) for v in field.pts[src]]})

    # ------------------------------------------------------------ hazards
    hazards = []
    for t in traps:
        lo, hi, dtype = TRAP_DAMAGE.get(t["kind"], (5, 10, "blunt"))
        a = area_at(t["pos"]) if t.get("pos") else None
        lv = a["level"] if a else level
        k = 1.0 + 0.12 * (lv - 1)
        hazards.append({"kind": t["kind"], "pos": t.get("pos"), "trigger": t.get("trigger"),
                        "area": a["id"] if a else None,
                        "damage": [round(lo * k), round(hi * k)], "damage_type": dtype,
                        "spot_dc": 10 + lv // 2 + (2 if t["kind"] in ("pit", "darts") else 0),
                        "disarm_dc": 12 + lv // 2, "parts": t.get("parts", [])})

    for a in areas:
        a.pop("nodes", None)
        a["encounters"] = enc_of_area.get(a["id"], [])
    enemies = [sp for e in encounters for sp in e["spawns"]]
    return {"format": FORMAT, "asset": meta.get("asset"), "variant": meta.get("variant"), "seed": seed,
            "level": level, "difficulty": difficulty, "theme": theme, "setting": setting,
            "areas": areas, "encounters": encounters, "boss": boss["id"] if boss else None,
            "loot": loot, "keys": keys, "locks": locks, "hazards": hazards, "objectives": objectives,
            "totals": {"encounters": len(encounters), "enemies": len(enemies), "xp": sum(e["xp"] for e in encounters),
                       "gold": sum(q["contents"]["gold"] for q in loot) +
                       sum(sp["drops"]["gold"] for sp in enemies),
                       "items": sum(len(q["contents"]["items"]) for q in loot) +
                       sum(len(sp["drops"]["items"]) for sp in enemies)}}


def for_asset(asset_id, variant=None, seed=0, level=1, difficulty="normal", density=0.6, spread=3, theme=None,
              encounter_seed=None, **params):
    """Build a level asset and place its encounters: (model, placement)."""
    from . import registry
    m = registry.build(asset_id, variant, seed, **params)
    return m, place(m, level, seed if encounter_seed is None else encounter_seed, difficulty, density, spread, theme)


# ---------------------------------------------------------------- a picture

def image(placement, scale=6, y=None, dy=1.5):
    """A top view (rows z, columns x; an RGB uint8 array): areas shaded by
    danger, then hazards (orange), loot (gold), keys (cyan), objectives (the
    relic white, a captive green, the way out pale green), enemies (red;
    elites larger) and the boss (purple). y: only what is within dy of it."""
    import numpy as np
    areas = [a for a in placement["areas"] if a.get("reachable") and (y is None or abs(a["y"] - y) < dy)]
    if not areas:
        return np.zeros((8, 8, 3), np.uint8)
    x0 = min(a["rect"][0] for a in areas) - 2
    z0 = min(a["rect"][1] for a in areas) - 2
    x1 = max(a["rect"][2] for a in areas) + 2
    z1 = max(a["rect"][3] for a in areas) + 2
    w, h = int((x1 - x0) * scale) + 1, int((z1 - z0) * scale) + 1
    img = np.zeros((h, w, 3), float)
    img[:] = (24, 26, 32)

    def px(x, z):
        return int((x - x0) * scale), int((z - z0) * scale)
    for a in sorted(areas, key=lambda a: (a["kind"] != "corridor", a["y"])):
        d = a["danger"] or 0.0
        c = np.array((70 + 120 * d, 120 - 40 * d, 110 - 50 * d))
        ax, az = px(a["rect"][0], a["rect"][1])
        bx, bz = px(a["rect"][2], a["rect"][3])
        img[az:bz, ax:bx] = c
        img[az:bz, ax:ax + 1] = img[az:bz, bx - 1:bx] = c * 0.6
        img[az:az + 1, ax:bx] = img[bz - 1:bz, ax:bx] = c * 0.6

    def dot(p, col, rad):
        if p is None or (y is not None and abs(p[1] - y) > dy):
            return
        cx, cz = px(p[0], p[2])
        yy, xx = np.ogrid[:h, :w]
        img[(xx - cx) ** 2 + (yy - cz) ** 2 <= rad * rad] = col
    for t in placement["hazards"]:
        dot(t["pos"], (240, 140, 40), scale * 0.5)
    for q in placement["loot"]:
        dot(q["pos"], (250, 210, 60), scale * (0.55 if q["kind"] != "hoard" else 0.8))
    for k in placement["keys"]:
        dot(k.get("pos"), (80, 230, 240), scale * 0.45)
    for o in placement.get("objectives", []):
        col = {"retrieve": (250, 250, 250), "rescue": (60, 220, 90), "reach": (150, 240, 150)}.get(o["kind"])
        if col:
            dot(o["pos"], col, scale * (0.6 if o["kind"] != "reach" else 0.45))
    for e in placement["encounters"]:
        for sp in e["spawns"]:
            col = (170, 70, 230) if e["kind"] == "boss" else (230, 50, 50)
            dot(sp["pos"], col, scale * (0.6 if sp["enemy"]["elite"] else 0.4))
    return img.clip(0, 255).astype(np.uint8)
