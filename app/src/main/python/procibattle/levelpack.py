"""Ready-to-use levels: a built level asset written out with everything a game
needs to play it, for an engine. Needs numpy.

    python -m procibattle level dungeon/dungeon crypt --seed 3 --engine godot --out levels/crypt
    levelpack.write(registry.build("castle/castle", "fort", 2), "levels/fort", engine="unity")
    data, grid = levelpack.pack(model, level=4)      # just the data (a dict, as level.json)

Any level asset works: dungeon/dungeon, walkable/* (medieval, modern,
megablock), castle/*, tomb/*, arena/interior, interior/room. Every engine
gets, in one folder:

  level.glb     the level, textured (the atlas inside): one node per part,
                parts that move (doors, lids, hatches) keep their own nodes
  level.json    format "procibattle.level/1" (metres, y up, glTF axes): the
                player's start, lights, markers (each foe of each encounter,
                loot, keys, locks, objectives, traps), doors and their
                joints, rooms, the encounter placement in full, the ambient
                sound and music mood, and the navmesh
  navmesh.obj   the walkable area as convex polygons (the same as in level.json)
  README.txt    what is where and how to load it

and then, by engine:

  godot   level.glb's static parts end in "-col" (Godot's importer gives
          them trimesh collision), level.tscn (the level instanced, a
          NavigationRegion3D with the navmesh baked in, OmniLight3Ds, a
          WorldEnvironment, Marker3Ds with the data as metadata) and level.gd
          (markers("enemy"), player_start() and the json as `data`)
  unity   ProcibattleLevel.cs (adds lights, markers, mesh colliders and a
          navmesh Mesh at runtime; import level.glb with glTFast) and
          level_unity.json in Unity's axes (x mirrored), for JsonUtility
  web     index.html: a three.js viewer (orbit, or WASD to walk the navmesh),
          with the lights and markers; serve the folder over http
  gltf    the common files only

The navmesh comes from the walk grid (procibattle.nav): flat runs of cells
merged into rectangles, stairs kept a tread at a time, and every corner a
neighbour polygon puts on an edge included in it, so polygons meet edge to
edge (what Godot, Recast-style and most pathfinders want).
"""

import json
import math
import os

import numpy as np

from . import atlas, encounters as enc, nav as navmod
from .mesh import split_emissive

FORMAT = "procibattle.level/1"
ENGINES = ("godot", "unity", "web", "gltf")
LIGHT_BIN = 4.0      # metres: emissive surfaces are gathered into lights this far apart
MAX_LIGHTS = 96
SOUNDS = {  # kit -> (ambient loop, music mood)
    "dungeon": ("amb_dungeon", "dungeon"), "tomb": ("amb_cave", "dungeon"), "castle": ("amb_wind", "exploration"),
    "arena": ("amb_battle", "exploration"), "interior": ("amb_tavern", "tavern"), "sports": ("amb_wind", "exploration"),
}
WALKABLE_SOUNDS = {"medieval": ("amb_tavern", "village"), "modern": ("amb_wind", "exploration"),
                   "megablock": ("amb_rain", "exploration"), "mall": ("amb_tavern", "exploration"),
                   "school": ("amb_tavern", "exploration"), "hospital": ("amb_wind", "exploration"),
                   "station": ("amb_tavern", "exploration"), "ship": ("amb_river", "exploration"),
                   "spaceship": ("amb_wind", "exploration"), "orbital": ("amb_wind", "exploration"),
                   "seabase": ("amb_cave", "exploration"), "titan": ("amb_wind", "exploration")}


# ------------------------------------------------------------------ navmesh

def navmesh(grid, keep=None):
    """The walk grid as a navmesh: {"vertices": [[x, y, z]...], "polygons": [[i, ...]...]}, each polygon
    convex, wound clockwise seen from above (x east, z south: the order Godot and Recast use), and joined to
    its neighbours along whole shared edges. keep: a mask of the nodes to cover (default: every walkable one)."""
    n_nodes = len(grid.node_y)
    nbr, ys = grid.nbr, grid.node_y
    walk = grid.walk if keep is None else grid.walk & keep
    parent = np.arange(4 * n_nodes)

    def find(a):
        root = a
        while parent[root] != root:
            root = parent[root]
        while parent[a] != root:
            parent[a], a = root, parent[a]
        return root

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    # corners of a cell: 0 (x0, z0), 1 (x1, z0), 2 (x1, z1), 3 (x0, z1); neighbours share theirs
    for n in np.flatnonzero(walk):
        m = nbr[n, 0]  # +x
        if m >= 0 and walk[m]:
            union(4 * n + 1, 4 * m + 0)
            union(4 * n + 2, 4 * m + 3)
        m = nbr[n, 2]  # +z
        if m >= 0 and walk[m]:
            union(4 * n + 3, 4 * m + 0)
            union(4 * n + 2, 4 * m + 1)

    # flat runs of cells into rectangles (rows of nodes)
    used = np.zeros(n_nodes, bool)
    order = sorted(np.flatnonzero(walk), key=lambda n: (grid.node_iz[n], grid.node_ix[n]))

    def joins(a, d, b):
        return b >= 0 and nbr[a, d] == b and walk[b] and not used[b] and abs(ys[b] - ys[a]) < 0.01

    rects = []
    for n in order:
        if used[n]:
            continue
        row = [n]
        while len(row) < 64 and joins(row[-1], 0, nbr[row[-1], 0]):
            row.append(nbr[row[-1], 0])
        for k in row:
            used[k] = True
        rows = [row]
        while len(rows) < 64:
            below = [nbr[k, 2] for k in rows[-1]]
            if not all(joins(a, 2, b) for a, b in zip(rows[-1], below)) or \
                    not all(nbr[a, 0] == b for a, b in zip(below, below[1:])) or len(set(below)) < len(below):
                break
            for k in below:
                used[k] = True
            rows.append(below)
        rects.append(rows)

    corner = {find(4 * r[0][0] + 0) for r in rects} | {find(4 * r[0][-1] + 1) for r in rects} | \
        {find(4 * r[-1][-1] + 2) for r in rects} | {find(4 * r[-1][0] + 3) for r in rects}
    index, verts, sums = {}, [], []

    def vertex(cls, n, k):
        if cls not in index:
            index[cls] = len(verts)
            verts.append([0.0, 0.0])
            sums.append([0.0, 0])
            ix, iz = grid.node_ix[n] + (k in (1, 2)), grid.node_iz[n] + (k in (2, 3))
            verts[-1] = [grid.origin[0] + ix * grid.cell, grid.origin[1] + iz * grid.cell]
        return index[cls]

    polys = []
    for rows in rects:
        ring = [(rows[0][0], 0)]
        ring += [(k, 1) for k in rows[0][:-1]]          # along the top (z0), +x
        ring += [(rows[0][-1], 1)] + [(r[-1], 2) for r in rows[:-1]]  # down the right side, +z
        ring += [(rows[-1][-1], 2)] + [(k, 3) for k in reversed(rows[-1][1:])]  # along the bottom, -x
        ring += [(rows[-1][0], 3)] + [(r[0], 0) for r in reversed(rows[1:])]  # up the left side, -z
        poly, seen = [], set()
        for j, (n, k) in enumerate(ring):
            cls = find(4 * n + k)
            is_corner = j in (0, len(rows[0]), len(rows[0]) + len(rows), 2 * len(rows[0]) + len(rows))
            if cls in seen or not (is_corner or cls in corner):
                continue
            seen.add(cls)
            poly.append(vertex(cls, n, k))
        for n in (k for r in rows for k in r):
            for k in range(4):
                c = find(4 * n + k)
                if c in index:
                    sums[index[c]][0] += float(ys[n])
                    sums[index[c]][1] += 1
        if len(poly) >= 3:
            polys.append(poly)
    vertices = [[round(x, 4), round(s / max(c, 1), 4), round(z, 4)] for (x, z), (s, c) in zip(verts, sums)]
    return {"vertices": vertices, "polygons": polys}


def navmesh_components(mesh):
    """How many separate pieces a navmesh is in (polygons joined by a shared edge)."""
    edges, parent = {}, list(range(len(mesh["polygons"])))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for p, poly in enumerate(mesh["polygons"]):
        for a, b in zip(poly, poly[1:] + poly[:1]):
            q = edges.setdefault((min(a, b), max(a, b)), p)
            if q != p:
                parent[find(p)] = find(q)
    return len({find(p) for p in range(len(parent))})


def obj_text(mesh):
    """A navmesh as Wavefront OBJ text (polygons as faces, 1-based)."""
    lines = ["# procibattle navmesh: convex polygons, metres, y up"]
    lines += [f"v {x} {y} {z}" for x, y, z in mesh["vertices"]]
    lines += ["f " + " ".join(str(i + 1) for i in reversed(p)) for p in mesh["polygons"]]  # faces up (CCW)
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ lights

def lights(model, image=None):
    """Point lights where the model glows (its unlit materials: fire, candles, lamps, light panels, neon):
    emissive surfaces gathered every LIGHT_BIN metres, brighter and wider the more of them there is.
    [{"pos", "color" (0..1), "energy", "range", "part"}]; colours sampled from the atlas image if given."""
    lay = atlas.layout(model)
    bins = {}
    for name, part in model.parts.items():
        glow = split_emissive(part.mesh.tris, lay)[1]
        if not glow:
            continue
        w = np.array(model.world_matrix(name), float)
        for a, b, c, ua, ub, uc, mat in glow:
            p = np.array([a, b, c], float) @ w[:3, :3].T + w[:3, 3]
            area = 0.5 * float(np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])))
            if area <= 1e-6:
                continue
            centre = p.mean(0)
            key = (int(centre[0] // LIGHT_BIN), int(centre[1] // 2.5), int(centre[2] // LIGHT_BIN))
            col = (1.0, 0.75, 0.45)
            if image is not None:
                h, wd = image.shape[:2]
                u, v = lay.to_atlas(mat, (ua[0] + ub[0] + uc[0]) / 3, (ua[1] + ub[1] + uc[1]) / 3)
                px = image[min(h - 1, int(v * h)), min(wd - 1, int(u * wd))][:3] / 255.0
                col = tuple(float(x) for x in px)
            acc = bins.setdefault(key, {"sum": np.zeros(3), "col": np.zeros(3), "area": 0.0, "part": name})
            acc["sum"] += centre * area
            acc["col"] += np.array(col) * area
            acc["area"] += area
    whole = []                          # a lamp across the edge between two bins is still one lamp
    for acc in sorted(bins.values(), key=lambda x: -x["area"]):
        at = acc["sum"] / acc["area"]
        same = next((o for o in whole if np.linalg.norm(o["sum"] / o["area"] - at) < LIGHT_BIN * 0.4), None)
        if same is None:
            whole.append(acc)
        else:
            for k in ("sum", "col", "area"):
                same[k] = same[k] + acc[k]
    out = []
    for acc in whole:
        if acc["area"] < 0.004:
            continue
        pos = acc["sum"] / acc["area"]
        col = acc["col"] / acc["area"]
        col = col / max(col.max(), 1e-6)  # the hue, at full brightness
        size = math.sqrt(acc["area"])
        out.append({"pos": [round(float(v), 3) for v in pos + (0, 0.2, 0)],
                    "color": [round(float(v), 3) for v in col], "energy": round(min(2.5, 0.6 + size * 1.5), 3),
                    "range": round(min(10.0, 3.0 + size * 4.0), 2), "part": acc["part"]})
    out.sort(key=lambda L: -L["energy"])
    return out[:MAX_LIGHTS]


# ------------------------------------------------------------------ the level's data

def _jsonable(v):
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, set):
        return sorted(_jsonable(x) for x in v)
    return v


def moving_parts(model):
    """Parts that move (the model's joints) and everything they carry."""
    moving = {j["part"] for j in model.meta.get("joints", [])}
    changed = True
    while changed:
        changed = False
        for name, part in model.parts.items():
            if name not in moving and part.parent in moving:
                moving.add(name)
                changed = True
    return moving


def start_of(model, grid):
    """The player's start [x, y, z, yaw]: the level's entrance spot, a dungeon's stairs, or the walk grid's
    biggest open area."""
    spots = model.meta.get("spots") or {}
    for key in ("entrance", "start", "player"):
        if spots.get(key):
            s = list(spots[key][0]) + [0.0] * 4
            n = grid.nearest(s[0], s[1], s[2], radius=4.0)
            if n is not None:
                x, y, z = grid.centre(n)
                return [x, y, z, float(s[3])]
    m = model.meta.get("map")
    if isinstance(m, dict) and m.get("start"):
        ox, _, oz = model.meta.get("origin", (0, 0, 0))
        x, z = ox + (m["start"][0] + 0.5) * m["cell"], oz + (m["start"][1] + 0.5) * m["cell"]
        n = grid.nearest(x, 0.0, z, radius=4.0)
        if n is not None:
            return list(grid.centre(n)) + [0.0]
    reg = grid.regions()
    if not len(reg) or reg.max() < 0:
        raise ValueError("nowhere to stand in this level")
    big = np.bincount(reg[reg >= 0]).argmax()
    nodes = np.flatnonzero(reg == big)
    n = nodes[len(nodes) // 2]
    return list(grid.centre(n)) + [0.0]


def markers(placement, start):
    """Points a game puts things at: [{"name", "kind", "pos", "yaw", "data"}]. Kinds: start, enemy (one per
    foe; data: the rpg enemy, its encounter, trigger, drops and any key it carries), loot, key (on the ground),
    lock, objective, hazard."""
    out = [{"name": "PlayerStart", "kind": "start", "pos": start[:3], "yaw": start[3], "data": {}}]
    if not placement:
        return out
    for e in placement["encounters"]:
        for k, s in enumerate(e["spawns"]):
            out.append({"name": f"Enemy_e{e['id']}_{k}", "kind": "enemy", "pos": s["pos"], "yaw": s.get("yaw", 0.0),
                        "data": {"enemy": s["enemy"], "encounter": e["id"], "encounter_kind": e["kind"],
                                 "trigger": e["trigger"], "patrol": e.get("patrol"), "leader": k == 0,
                                 "boss": e["kind"] == "boss" and k == 0, "drops": s.get("drops"),
                                 "carries": s.get("carries")}})
    for lt in placement["loot"]:
        out.append({"name": f"Loot_{lt['id']}", "kind": "loot", "pos": lt["pos"], "yaw": lt.get("yaw", 0.0),
                    "data": lt})
    for key in placement["keys"]:
        if key.get("pos"):
            out.append({"name": f"Key_{key['id']}", "kind": "key", "pos": key["pos"], "yaw": 0.0, "data": key})
    for k, lk in enumerate(placement["locks"]):
        if lk.get("pos"):
            out.append({"name": f"Lock_{k}", "kind": "lock", "pos": lk["pos"], "yaw": 0.0, "data": lk})
    for o in placement["objectives"]:
        if o.get("pos"):
            out.append({"name": f"Objective_{o['id']}", "kind": "objective", "pos": o["pos"], "yaw": 0.0, "data": o})
    for k, h in enumerate(placement.get("hazards", [])):
        if h.get("pos"):
            out.append({"name": f"Hazard_{k}", "kind": "hazard", "pos": h["pos"], "yaw": 0.0, "data": h})
    return out


def pack(model, level=1, seed=0, difficulty="normal", density=0.6, encounters=True, cell=0.25, agent_radius=0.3,
         image=None, setting=None):
    """The level's data (what level.json holds) and its walk grid: (data, grid). encounters: False for an
    empty level, or a placement made already (encounters.place)."""
    grid = navmod.from_model(model, cell=cell, agent_radius=agent_radius)
    start = start_of(model, grid)
    placement = None
    if encounters is True:
        placement = enc.place(model, level=level, seed=seed, difficulty=difficulty, density=density,
                              setting=setting, cell=cell)
    elif isinstance(encounters, dict):
        placement = encounters
    # the navmesh covers where the player can get to, and anywhere a marker stands (not the tops of walls)
    reg = grid.regions()
    wanted = set()
    for m in markers(placement, start):
        n = grid.nearest(*m["pos"][:3], radius=2.0)
        if n is not None:
            wanted.add(int(reg[n]))
    mesh = navmesh(grid, np.isin(reg, sorted(wanted - {-1})))
    kit, asset = model.meta.get("kit"), model.meta.get("asset")
    ambient, mood = WALKABLE_SOUNDS.get(asset, ("amb_wind", "exploration")) if kit == "walkable" else \
        SOUNDS.get(kit, (None, None))
    if kit == "region" and asset == "alien":   # a race's town: wind, and the music of a strange land
        ambient, mood = "amb_wind", "exploration"
    if max(model.meta.get(k, {}).get("decay", 0) for k in ("mall", "school", "hospital", "station",
                                                           "spaceship", "orbital", "seabase")) >= 0.5:
        # a dead mall, school, hospital or derelict: wind through it
        ambient, mood = "amb_wind", "dungeon"
    lo, hi = model.world_mesh().bounds()
    moving = moving_parts(model)
    rooms = []
    for r in model.meta.get("rooms", []):
        rooms.append({k: r[k] for k in ("id", "kind", "rect", "y", "floor", "theme", "x", "w", "h", "centre")
                      if k in r})
    data = {
        "format": FORMAT, "name": f"{kit}_{asset}_{model.meta.get('variant')}_{model.meta.get('seed', 0)}",
        "asset": f"{kit}/{asset}", "variant": model.meta.get("variant"), "seed": model.meta.get("seed", 0),
        "params": model.meta.get("params", {}), "units": "metres", "up": "y",
        "bounds": [[round(v, 3) for v in lo], [round(v, 3) for v in hi]],
        "start": [round(v, 4) for v in start], "ambient": ambient, "music": mood,
        "lights": lights(model, image), "markers": markers(placement, start),
        "doors": [dict(j, moving=True) for j in model.meta.get("joints", [])],
        "moving_parts": sorted(moving), "colliders": model.meta.get("colliders", []), "rooms": rooms,
        "nav": {"cell": cell, "agent": grid.agent, "pieces": len(wanted - {-1}), "vertices": mesh["vertices"],
                "polygons": mesh["polygons"]},
        "encounters": placement,
    }
    return _jsonable(data), grid


def image(data, scale=6, y=None, dy=1.5):
    """A top view of a level's data (rows z, columns x; RGB uint8): the navmesh shaded by height with its
    polygons outlined, lights (yellow rings) and markers (start green, enemies red, loot gold, keys cyan,
    locks blue, objectives white, hazards orange). y: only what is within dy of that height."""
    nav = data["nav"]
    V = np.array(nav["vertices"], float).reshape(-1, 3)
    (x0, _, z0), (x1, _, z1) = data["bounds"]
    w, h = int((x1 - x0) * scale) + 2, int((z1 - z0) * scale) + 2
    img = np.zeros((h, w, 3), np.uint8) + np.array([24, 26, 30], np.uint8)
    if not len(V):
        return img
    lo, hi = V[:, 1].min(), V[:, 1].max()

    def px(x, z):
        return int((x - x0) * scale), int((z - z0) * scale)

    for poly in sorted(nav["polygons"], key=lambda p: V[p, 1].mean()):
        pts = V[poly]
        if y is not None and abs(pts[:, 1].mean() - y) > dy:
            continue
        t = (pts[:, 1].mean() - lo) / (hi - lo + 1e-9)
        a, b = px(pts[:, 0].min(), pts[:, 2].min())
        c, d = px(pts[:, 0].max(), pts[:, 2].max())
        img[b:d, a:c] = (50 + 120 * t, 110 + 100 * t, 80 + 60 * t)
        img[b:d, a] = img[b, a:c] = (30, 60, 45)
    colours = {"start": (60, 255, 90), "enemy": (240, 50, 50), "loot": (255, 200, 40), "key": (60, 230, 255),
               "lock": (40, 120, 255), "objective": (255, 255, 255), "hazard": (255, 140, 20)}
    for L in data["lights"]:
        if y is None or abs(L["pos"][1] - y) < dy + 2:
            cx, cz = px(L["pos"][0], L["pos"][2])
            r = max(2, scale // 2)
            for k in range(24):
                a = k / 24 * math.tau
                i, j = cz + int(round(math.sin(a) * r)), cx + int(round(math.cos(a) * r))
                if 0 <= i < h and 0 <= j < w:
                    img[i, j] = (255, 230, 120)
    for m in data["markers"]:
        if y is not None and abs(m["pos"][1] - y) > dy:
            continue
        cx, cz = px(m["pos"][0], m["pos"][2])
        r = max(1, scale // 3) + (1 if m["kind"] in ("start", "objective") or m["data"].get("boss") else 0)
        img[max(0, cz - r):cz + r + 1, max(0, cx - r):cx + r + 1] = colours.get(m["kind"], (255, 0, 255))
    return img


# ------------------------------------------------------------------ writing

def write(model, out, engine="gltf", level=1, seed=0, difficulty="normal", density=0.6, encounters=True,
          cell=0.25, agent_radius=0.3, tile=128, style="textured", res_root="res://", setting=None):
    """Write a ready-to-use level folder for engine (see the module doc). Returns the level data."""
    if engine not in ENGINES:
        raise ValueError(f"unknown engine {engine!r}: use one of {ENGINES}")
    from . import gltf, pngio, texgen
    os.makedirs(out, exist_ok=True)
    image = texgen.atlas_image(tile=tile, layout=model.meta["atlas"], style=style)
    data, grid = pack(model, level, seed, difficulty, density, encounters, cell, agent_radius, image, setting)
    png = pngio.encode_png(image)
    if engine == "godot":
        moving = set(data["moving_parts"])
        model = _renamed(model, {n: n if n in moving or not model.parts[n].mesh.tris else n + "-col"
                                 for n in model.parts})
    gltf.export(model, os.path.join(out, "level.glb"), png, extras={"procibattle_level": FORMAT})
    with open(os.path.join(out, "level.json"), "w") as f:
        json.dump(data, f, separators=(",", ":"))
    with open(os.path.join(out, "navmesh.obj"), "w") as f:
        f.write(obj_text(data["nav"]))
    if engine == "godot":
        res_dir = res_root if res_root.endswith("/") else res_root + "/"
        with open(os.path.join(out, "level.tscn"), "w") as f:
            f.write(godot_scene(data, res_dir))
        with open(os.path.join(out, "level.gd"), "w") as f:
            f.write(GODOT_SCRIPT)
    elif engine == "unity":
        with open(os.path.join(out, "level_unity.json"), "w") as f:
            json.dump(unity_data(data), f, separators=(",", ":"))
        with open(os.path.join(out, "ProcibattleLevel.cs"), "w") as f:
            f.write(UNITY_SCRIPT)
    elif engine == "web":
        with open(os.path.join(out, "index.html"), "w") as f:
            f.write(WEB_PAGE)
    with open(os.path.join(out, "README.txt"), "w") as f:
        f.write(readme(data, engine, res_root))
    return data


def for_asset(asset_id, variant=None, seed=0, out=".", engine="gltf", level=1, difficulty="normal", density=0.6,
              encounters=True, **params):
    """Build a level asset and write it (see write)."""
    from . import registry
    return write(registry.build(asset_id, variant, seed, **params), out, engine, level, seed, difficulty, density,
                 encounters)


def _renamed(model, names):
    """A shallow copy of model with parts renamed (meshes shared)."""
    from .mesh import Model, Part
    m = Model(model.name, dict(model.meta))
    for n, p in model.parts.items():
        m.parts[names[n]] = Part(names[n], p.mesh, p.offset, p.rot, names[p.parent] if p.parent else None)
    socks = {}
    for k, s in (model.meta.get("sockets") or {}).items():
        socks[k] = dict(s, part=names.get(s.get("part"), s.get("part")))
    m.meta["sockets"] = socks
    return m


# ------------------------------------------------------------------ Godot

def _gd(v):
    """A value in Godot's text format (JSON is nearly it)."""
    return json.dumps(v, ensure_ascii=False)


def _transform(pos, yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    rows = [c, 0, s, 0, 1, 0, -s, 0, c]
    return "Transform3D(" + ", ".join(f"{v:.6g}" for v in rows + list(pos)) + ")"


def _safe(name):
    return "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in name)


def godot_scene(data, res_dir="res://"):
    """level.tscn: the level, its navmesh, lights, an environment and markers."""
    nav = data["nav"]
    verts = ", ".join(f"{v:.4g}" for p in nav["vertices"] for v in p)
    polys = ", ".join("PackedInt32Array(" + ", ".join(map(str, p)) + ")" for p in nav["polygons"])
    out = ['[gd_scene load_steps=5 format=3]', '',
           f'[ext_resource type="PackedScene" path="{res_dir}level.glb" id="1_glb"]',
           f'[ext_resource type="Script" path="{res_dir}level.gd" id="2_gd"]', '',
           '[sub_resource type="NavigationMesh" id="NavigationMesh_1"]',
           f'vertices = PackedVector3Array({verts})', f'polygons = [{polys}]',
           f'cell_size = {nav["cell"]}', f'agent_radius = {nav["agent"]["radius"]}',
           f'agent_height = {nav["agent"]["height"]}', f'agent_max_climb = {nav["agent"]["max_step"]}', '',
           '[sub_resource type="Environment" id="Environment_1"]',
           'background_mode = 1', 'background_color = Color(0.04, 0.04, 0.05, 1)',
           'ambient_light_source = 2', 'ambient_light_color = Color(0.55, 0.55, 0.62, 1)',
           'ambient_light_energy = 0.6', 'tonemap_mode = 2', '',
           '[node name="Level" type="Node3D"]', 'script = ExtResource("2_gd")',
           f'metadata/asset = {_gd(data["asset"])}', f'metadata/variant = {_gd(data["variant"])}',
           f'metadata/seed = {_gd(data["seed"])}', f'metadata/ambient = {_gd(data["ambient"])}',
           f'metadata/music = {_gd(data["music"])}', '',
           '[node name="Geometry" parent="." instance=ExtResource("1_glb")]', '',
           '[node name="Navigation" type="NavigationRegion3D" parent="."]',
           'navigation_mesh = SubResource("NavigationMesh_1")', '',
           '[node name="Environment" type="WorldEnvironment" parent="."]',
           'environment = SubResource("Environment_1")', '',
           '[node name="Lights" type="Node3D" parent="."]', '']
    for k, L in enumerate(data["lights"]):
        r, g, b = L["color"]
        out += [f'[node name="Light{k}" type="OmniLight3D" parent="Lights"]', f'transform = {_transform(L["pos"], 0)}',
                f'light_color = Color({r}, {g}, {b}, 1)', f'light_energy = {L["energy"]}',
                f'omni_range = {L["range"]}', '']
    out += ['[node name="Markers" type="Node3D" parent="."]', '']
    groups = sorted({m["kind"] for m in data["markers"]})
    for g in groups:
        out += [f'[node name="{g.title()}" type="Node3D" parent="Markers"]', '']
    for m in data["markers"]:
        out += [f'[node name="{_safe(m["name"])}" type="Marker3D" parent="Markers/{m["kind"].title()}"]',
                f'transform = {_transform(m["pos"], m["yaw"])}', f'metadata/kind = {_gd(m["kind"])}',
                f'metadata/data = {_gd(m["data"])}', '']
    return "\n".join(out)


GODOT_SCRIPT = '''extends Node3D
## A level from procibattle: the geometry (static parts have trimesh collision),
## the navmesh in Navigation, lights, and Marker3Ds under Markers/<Kind> whose
## metadata "data" holds what to put there (an enemy's stats, loot's contents...).

var data := {}  ## level.json, read when the level is ready


func _ready() -> void:
	var path := scene_file_path.get_base_dir().path_join("level.json")
	if FileAccess.file_exists(path):
		data = JSON.parse_string(FileAccess.get_file_as_string(path))


## Marker3Ds of one kind: start, enemy, loot, key, lock, objective, hazard.
func markers(kind: String) -> Array[Marker3D]:
	var out: Array[Marker3D] = []
	var group := get_node_or_null("Markers/" + kind.capitalize())
	if group:
		for child in group.get_children():
			if child is Marker3D:
				out.append(child)
	return out


func player_start() -> Transform3D:
	var starts := markers("start")
	return starts[0].global_transform if starts else global_transform


## A path over the navmesh (call once the navigation map has synced: a frame after _ready).
func path(from: Vector3, to: Vector3) -> PackedVector3Array:
	return NavigationServer3D.map_get_path(get_world_3d().navigation_map, from, to, true)
'''


# ------------------------------------------------------------------ Unity

def unity_data(data):
    """level_unity.json: what ProcibattleLevel.cs reads with JsonUtility, in Unity's axes (glTF importers
    mirror x, so x is negated and turns reversed); marker data stays as JSON text."""
    def p(v):
        return [-v[0], v[1], v[2]]
    nav = data["nav"]
    tris = []
    for poly in nav["polygons"]:
        for k in range(1, len(poly) - 1):
            tris += [poly[0], poly[k], poly[k + 1]]  # clockwise from above once x is mirrored: Unity's front
    return {"name": data["name"], "asset": data["asset"], "start": p(data["start"][:3]) + [-data["start"][3]],
            "ambient": data["ambient"] or "", "music": data["music"] or "",
            "lights": [{"pos": p(L["pos"]), "color": L["color"], "energy": L["energy"], "range": L["range"]}
                       for L in data["lights"]],
            "markers": [{"name": m["name"], "kind": m["kind"], "pos": p(m["pos"]), "yaw": -m["yaw"],
                         "data": json.dumps(m["data"])} for m in data["markers"]],
            "moving": data["moving_parts"],
            "nav": {"vertices": [c for v in nav["vertices"] for c in p(v)], "triangles": tris}}


UNITY_SCRIPT = '''// A level from procibattle. Import level.glb with glTFast (or any glTF importer),
// put it in the scene, add this component to it and give it level_unity.json.
// On Awake it adds the lights, a Marker child per marker (kind and data as
// JSON text: an enemy's stats, loot's contents...), mesh colliders on the
// parts that don't move, and builds the navmesh as a Mesh (NavMesh).
using System;
using System.Collections.Generic;
using UnityEngine;

[Serializable] public class ProcibattleLight {
    public float[] pos; public float[] color; public float energy; public float range;
}
[Serializable] public class ProcibattleMarkerData {
    public string name; public string kind; public float[] pos; public float yaw; public string data;
}
[Serializable] public class ProcibattleNav { public float[] vertices; public int[] triangles; }
[Serializable] public class ProcibattleLevelData {
    public string name; public string asset; public float[] start; public string ambient; public string music;
    public ProcibattleLight[] lights; public ProcibattleMarkerData[] markers; public string[] moving;
    public ProcibattleNav nav;
}

public class ProcibattleMarker : MonoBehaviour {
    public string kind;
    [TextArea] public string data;  // JSON: parse with your JSON library of choice
}

public class ProcibattleLevel : MonoBehaviour {
    public TextAsset levelJson;
    public bool addLights = true, addColliders = true, addMarkers = true;
    public ProcibattleLevelData level;
    public Mesh navMesh;

    void Awake() {
        level = JsonUtility.FromJson<ProcibattleLevelData>(levelJson.text);
        if (addLights) {
            var group = new GameObject("Lights").transform;
            group.SetParent(transform, false);
            foreach (var l in level.lights) {
                var go = new GameObject("Light");
                go.transform.SetParent(group, false);
                go.transform.localPosition = V(l.pos);
                var light = go.AddComponent<Light>();
                light.type = LightType.Point;
                light.color = new Color(l.color[0], l.color[1], l.color[2]);
                light.intensity = l.energy;
                light.range = l.range;
            }
        }
        if (addMarkers) {
            var group = new GameObject("Markers").transform;
            group.SetParent(transform, false);
            foreach (var m in level.markers) {
                var go = new GameObject(m.name);
                go.transform.SetParent(group, false);
                go.transform.localPosition = V(m.pos);
                go.transform.localRotation = Quaternion.Euler(0, m.yaw * Mathf.Rad2Deg, 0);
                var mk = go.AddComponent<ProcibattleMarker>();
                mk.kind = m.kind;
                mk.data = m.data;
            }
        }
        if (addColliders) {
            var moving = new HashSet<string>(level.moving);
            foreach (var mf in GetComponentsInChildren<MeshFilter>()) {
                if (!moving.Contains(mf.gameObject.name) && mf.GetComponent<Collider>() == null)
                    mf.gameObject.AddComponent<MeshCollider>().sharedMesh = mf.sharedMesh;
            }
        }
        navMesh = new Mesh { name = "navmesh", indexFormat = UnityEngine.Rendering.IndexFormat.UInt32 };
        var nv = level.nav.vertices;
        var verts = new Vector3[nv.Length / 3];
        for (int i = 0; i < verts.Length; i++)
            verts[i] = new Vector3(nv[3 * i], nv[3 * i + 1], nv[3 * i + 2]);
        navMesh.vertices = verts;
        navMesh.triangles = level.nav.triangles;
        navMesh.RecalculateNormals();
    }

    public List<ProcibattleMarker> Markers(string kind) {
        var list = new List<ProcibattleMarker>();
        foreach (var m in GetComponentsInChildren<ProcibattleMarker>())
            if (m.kind == kind) list.Add(m);
        return list;
    }

    public Vector3 PlayerStart => transform.TransformPoint(V(level.start));

    static Vector3 V(float[] p) => new Vector3(p[0], p[1], p[2]);
}
'''


# ------------------------------------------------------------------ the web

WEB_PAGE = '''<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>procibattle level</title>
<style>body{margin:0;background:#111;color:#ddd;font:13px sans-serif;overflow:hidden}
#info{position:absolute;left:10px;top:8px;background:#0008;padding:6px 10px;border-radius:4px}</style>
<script type="importmap">{"imports":{"three":"https://unpkg.com/three@0.160.0/build/three.module.js",
"three/addons/":"https://unpkg.com/three@0.160.0/examples/jsm/"}}</script></head>
<body><div id="info">loading... (serve this folder over http: python -m http.server)</div>
<script type="module">
import * as THREE from "three";
import {GLTFLoader} from "three/addons/loaders/GLTFLoader.js";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
const COLORS = {start: 0x40ff60, enemy: 0xff3030, loot: 0xffc020, key: 0x30e0ff, lock: 0x2080ff,
                objective: 0xffffff, hazard: 0xff8000};
const renderer = new THREE.WebGLRenderer({antialias: true});
renderer.setSize(innerWidth, innerHeight);
document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0c0c10);
scene.add(new THREE.HemisphereLight(0xb0b8c8, 0x302820, 1.2));
const camera = new THREE.PerspectiveCamera(60, innerWidth / innerHeight, 0.1, 1000);
const orbit = new OrbitControls(camera, renderer.domElement);
const data = await (await fetch("level.json")).json();
const [lo, hi] = data.bounds;
const centre = new THREE.Vector3((lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2);
const size = Math.max(hi[0] - lo[0], hi[2] - lo[2]);
camera.position.set(centre.x + size * 0.6, centre.y + size * 0.7, centre.z + size * 0.6);
orbit.target.copy(centre);
new GLTFLoader().load("level.glb", g => scene.add(g.scene));
for (const l of data.lights) {
  const light = new THREE.PointLight(new THREE.Color(...l.color), l.energy * 4, l.range, 1.5);
  light.position.set(...l.pos);
  scene.add(light);
}
const ball = new THREE.SphereGeometry(0.25, 12, 8);
for (const m of data.markers) {
  const mesh = new THREE.Mesh(ball, new THREE.MeshBasicMaterial({color: COLORS[m.kind] ?? 0xff00ff}));
  mesh.position.set(m.pos[0], m.pos[1] + 0.6, m.pos[2]);
  scene.add(mesh);
}
const nav = new THREE.BufferGeometry();
const idx = [];
for (const p of data.nav.polygons) for (let k = 1; k < p.length - 1; k++) idx.push(p[0], p[k + 1], p[k]);
nav.setAttribute("position", new THREE.Float32BufferAttribute(data.nav.vertices.flat(), 3));
nav.setIndex(idx);
const navView = new THREE.Mesh(nav, new THREE.MeshBasicMaterial({color: 0x20ff80, wireframe: true,
                                                                 transparent: true, opacity: 0.25}));
navView.position.y = 0.03;
navView.visible = false;
scene.add(navView);
const counts = {};
for (const m of data.markers) counts[m.kind] = (counts[m.kind] || 0) + 1;
document.getElementById("info").innerHTML = `<b>${data.asset} ${data.variant}</b> seed ${data.seed}<br>` +
  Object.entries(counts).map(([k, v]) => `${v} ${k}`).join(", ") + `<br>${data.lights.length} lights, ` +
  `${data.nav.polygons.length} navmesh polygons (N to show)`;
addEventListener("keydown", e => { if (e.key === "n") navView.visible = !navView.visible; });
addEventListener("resize", () => { camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix();
                                   renderer.setSize(innerWidth, innerHeight); });
renderer.setAnimationLoop(() => { orbit.update(); renderer.render(scene, camera); });
</script></body></html>
'''


def readme(data, engine, res_root="res://"):
    counts = {}
    for m in data["markers"]:
        counts[m["kind"]] = counts.get(m["kind"], 0) + 1
    lines = [f"{data['asset']} {data['variant']} (seed {data['seed']}): a ready-to-use level from procibattle", "",
             "level.glb    the level, textured; one node per part (parts that move keep their own node)",
             "level.json   " + FORMAT + ": start, lights, markers, doors, rooms, encounters, navmesh",
             "navmesh.obj  the walkable area, convex polygons", "",
             "Markers: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items())),
             f"Lights: {len(data['lights'])}   Navmesh: {len(data['nav']['polygons'])} polygons   "
             f"Ambient: {data['ambient']}   Music mood: {data['music']}", ""]
    if engine == "godot":
        lines += [f"Godot 4: copy this folder to {res_root} in your project (or export with --res-root to match",
                  "where it goes), let Godot import level.glb, then instance level.tscn. Static parts end in",
                  "-col, so they collide; doors and lids don't. Markers/<Kind>/* carry metadata 'data';",
                  "level.gd has markers(kind), player_start() and path(from, to)."]
    elif engine == "unity":
        lines += ["Unity: add glTFast (com.unity.cloud.gltfast), drop the folder into Assets, put level.glb in",
                  "the scene, add ProcibattleLevel to it and give it level_unity.json (axes already Unity's).",
                  "Bake a NavMeshSurface over the colliders, or use the navMesh it builds."]
    elif engine == "web":
        lines += ["Web: serve this folder (python -m http.server) and open index.html (three.js from unpkg)."]
    else:
        lines += ["Any engine with a glTF loader: load level.glb, read level.json for the rest."]
    return "\n".join(lines) + "\n"


__all__ = ["ENGINES", "FORMAT", "for_asset", "godot_scene", "image", "lights", "markers", "moving_parts", "navmesh",
           "navmesh_components", "obj_text", "pack", "start_of", "unity_data", "write"]
