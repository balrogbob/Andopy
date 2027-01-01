"""Levels made from a project's level spec, ready to draw and to walk round: shared by the editor and the
game. procibattle builds the level asset and packs it (procibattle.levelpack: start, lights, doors, foes,
loot, keys, objectives and a walk grid); here it becomes GPU meshes, moving parts and a floor to walk on.

    steps = world.build(spec)              # a generator for procgen.Loader: (progress, what's next)
    loader = procgen.Loader(steps)
    ...
    level = loader.result                  # once loader.run() is True: a Level

The packed data and walk grid are cached on disk (procgen.cache_dir()/maker), keyed by everything they
depend on, so a level is generated once and then loads quickly.
"""

import hashlib
import json
import math
import os
import pickle

import numpy as np

from andopy_gui import procgen
from andopy_gui.maker import project as proj
from andopy_gui.maker import seafloor

FINE = 0.25         # metres: the walk grid's cells (a big level's are twice that)
BIG = 80.0          # metres: a level wider than this gets a coarser walk grid (faster to make)
STEP_UP = 0.6       # metres a walker steps up or down in one move
DOOR_WORDS = ("door", "gate", "hatch", "leaf", "portcullis", "shutter")
LID_WORDS = ("lid", "cover")
DARK_KITS = ("dungeon", "tomb")


def cell_for(model):
    lo, hi = model.world_mesh().bounds()
    return 2 * FINE if max(hi[0] - lo[0], hi[2] - lo[2]) > BIG else FINE


def _cache_path(spec, cell):
    key = {"generator": spec["generator"], "encounters": spec["encounters"], "cell": cell, "v": 2}
    if there := _standing(spec):
        key["buildings"] = there
    key = json.dumps(key, sort_keys=True)
    folder = os.path.join(procgen.cache_dir(), "maker")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, hashlib.sha1(key.encode()).hexdigest()[:20] + ".pkl")


def level_key(spec):
    """What a built level depends on (its generator and encounters, and the buildings that stand in it): levels with the
    same key are the same."""
    there = _standing(spec)
    return json.dumps([spec["generator"], spec["encounters"]] + ([there] if there else []), sort_keys=True)


def buildings(spec):
    """[(entity, its asset)]: the level's entities that are buildings of the project's own (models/*.py, made in the
    Buildings tab), and part of the level. A block world has none."""
    rows = [e for e in spec.get("entities", ()) if e.get("kind") == "building" and e.get("model")]
    if not rows or spec["generator"]["asset"].split("/")[0] == "voxel":
        return []
    from procibattle import registry
    out = []
    for e in rows:
        try:
            a = registry.get(e["model"].get("asset"))
        except (KeyError, ValueError):                   # (it's been deleted)
            continue
        if getattr(a, "made", None) is not None:
            out.append((e, a))
    return out


def _standing(spec):
    return [[e["model"]["asset"], a.made.mark, [round(float(v), 3) for v in e["pos"]],
             round(float(e.get("yaw", 0.0)), 2), round(float(e.get("scale", 1.0)), 3)] for e, a in buildings(spec)]


def with_buildings(model, spec):
    """(the level's model with its buildings in it, [(what one's parts are under, its own model, where: 4x4)]). In the
    whole one a building has the level's materials: it's for walking about in, and for other engines."""
    there = buildings(spec)
    if not there:
        return model, []
    from procibattle import assembly
    from procibattle.mesh import Model
    whole = Model(model.name, dict(model.meta))
    whole.parts.update(model.parts)
    for k in ("joints", "not_floor", "not_solid"):
        whole.meta[k] = list(model.meta.get(k, ()))
    placed = []
    for i, (e, a) in enumerate(there):
        own = a.build()
        size = float(e.get("scale", 1.0))
        if size != 1.0:
            own = assembly.scaled(own, size)
        name = f"building {i + 1}"
        assembly.place(whole, own, [float(v) for v in e["pos"]], math.radians(float(e.get("yaw", 0.0))), name)
        for k in ("not_floor", "not_solid"):
            whole.meta[k] += [f"{name}/{p}" for p in own.meta.get(k, ())]
        placed.append((name, own, np.array(whole.world_matrix(name), dtype=np.float32)))
    for k in ("colliders", "instances", "sockets"):      # (what place() notes isn't said of the level's own parts)
        whole.meta.pop(k, None)
        if k in model.meta:
            whole.meta[k] = model.meta[k]
    return whole, placed


def make_model(gen):
    return procgen.build(gen["asset"], gen.get("variant"), seed=int(gen.get("seed", 0)), **(gen.get("params") or {}))


def pack(model, spec, cell=None):
    """(data, grid) for a built level model (with_buildings) and its spec, from the cache when it's there."""
    from procibattle import levelpack
    cell = cell or (FINE if buildings(spec) else cell_for(model))     # (a house's doors are no wider than a door)
    path = _cache_path(spec, cell)
    if os.path.exists(path):
        try:
            with open(path, "rb") as f:
                return pickle.load(f)
        except Exception:  # noqa: BLE001  an unreadable cache is made again
            pass
    enc = spec["encounters"]
    on = bool(enc.get("on", True))
    for c in (cell, FINE):
        data, grid = levelpack.pack(model, level=int(enc.get("level", 1)), encounters=on, cell=c,
                                    seed=int(spec["generator"].get("seed", 0)),
                                    difficulty=enc.get("difficulty", "normal"), density=float(enc.get("density", 0.6)))
        if c <= FINE or not on or not model.meta.get("rooms") or any(m["kind"] == "enemy" for m in data["markers"]):
            break           # else its doorways are too narrow for the coarse grid: nobody could get in
    try:
        with open(path + ".part", "wb") as f:
            pickle.dump((data, grid), f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(path + ".part", path)
    except OSError:
        pass
    return data, grid


def _world_matrices(model):
    """{part: its 4x4 world matrix as built}."""
    from procibattle.mesh import euler
    out = {}

    def world(name):
        if name in out:
            return out[name]
        p = model.parts[name]
        local = np.array(euler(list(p.rot)), dtype=np.float32)
        local[:3, 3] = p.offset
        out[name] = local if p.parent is None or p.parent not in model.parts else world(p.parent) @ local
        return out[name]

    for n in model.parts:
        world(n)
    return out


class Movers:
    """The parts of a level that move along joints (doors, gates, lids, hatches), each drawn on its own so it
    can open. items: [{"part", "kind" ("door" or "lid"), "pos" (world), "open" 0..1, "target" 0..1}]. placed:
    with_buildings()'s, whose doors look as they do in their own models."""

    def __init__(self, model, placed=()):
        from procibattle.mesh import euler
        self._euler = euler
        self.layout = procgen._layout(model)
        whose = {f"{name}/{n}": (p, procgen._layout(own)) for name, own, _ in placed for n, p in own.parts.items()}
        joints = model.meta.get("joints", [])
        world = _world_matrices(model) if joints else {}
        children = {}
        for n, p in model.parts.items():
            children.setdefault(p.parent, []).append(n)
        self.items = []
        self.parts = set()
        for j in joints:
            name = j["part"]
            low = name.lower()
            if name not in model.parts or name in self.parts or not any(w in low for w in DOOR_WORDS + LID_WORDS):
                continue    # trees sway, flags wave: only doors and lids move here
            sub, stack = [], [name]
            while stack:
                n = stack.pop()
                sub.append(n)
                stack.extend(children.get(n, []))
            self.parts.update(sub)
            p = model.parts[name]
            parent_w = world[p.parent] if p.parent in world else np.identity(4, dtype=np.float32)
            inv = np.linalg.inv(world[name])
            meshes = []
            for n in sub:
                part, layout = whose.get(n) or (model.parts[n], self.layout)
                if part.mesh is None:
                    continue
                arrays = procgen._arrays(part.mesh.tris, layout)
                if arrays is not None:
                    meshes.append((procgen._gpu(arrays), (inv @ world[n]).astype(np.float32), layout))
            lo, hi = (part_bounds(model, sub, world))
            self.items.append({
                "part": name, "kind": "door" if any(w in low for w in DOOR_WORDS) else "lid",
                "pos": (lo + hi) / 2, "parent": parent_w, "offset": list(p.offset), "rot": list(p.rot),
                "type": j.get("type", "rotate"), "axis": "xyz".index(j.get("axis", "y")),
                "range": float(j.get("range", [0.0, 1.5])[1]), "open": 0.0, "target": 0.0, "meshes": meshes,
                "locked": False})

    def step(self, dt, speed=2.0):
        for it in self.items:
            if it["open"] != it["target"]:
                d = it["target"] - it["open"]
                it["open"] += max(-speed * dt, min(speed * dt, d))

    def near(self, pos, radius, kind=None):
        p = np.asarray(pos, dtype=np.float32)
        return [it for it in self.items if (kind is None or it["kind"] == kind)
                and float(np.linalg.norm(it["pos"] - p)) < radius]

    def matrix(self, it):
        """Where a mover's part is now."""
        offset, rot = list(it["offset"]), list(it["rot"])
        (rot if it["type"] == "rotate" else offset)[it["axis"]] += it["open"] * it["range"]
        local = np.array(self._euler(rot), dtype=np.float32)
        local[:3, 3] = offset
        return it["parent"] @ local

    def draw(self, r, team="blue"):
        if not self.items:
            return
        for it in self.items:
            m = self.matrix(it)
            for mesh, rel, layout in it["meshes"]:
                r.draw(mesh, m @ rel, procgen.texture(layout, team=team))


def part_bounds(model, names, world):
    pts = []
    for n in names:
        part = model.parts[n]
        if part.mesh is None or not part.mesh.tris:
            continue
        a = np.asarray([t[0] + t[1] + t[2] for t in part.mesh.tris], dtype=np.float32).reshape(-1, 3)
        pts.append(a @ world[n][:3, :3].T + world[n][:3, 3])
    if not pts:
        c = world[names[0]][:3, 3]
        return c.copy(), c.copy()
    a = np.concatenate(pts)
    return a.min(axis=0), a.max(axis=0)


ICE_TOP = 0.03   # how far above the water a walker stands on ice
SWIM = 0.5       # how far below it a swimmer's feet are


def _uncrowded(lights, most=2.2):
    """Lamps close together turned down, so a room full of them isn't washed out: each keeps its share of `most`,
    what a few make together where it hangs. One on its own is left as it is."""
    out = []
    for pos, colour, reach in lights:
        near = sum(max(c) * max(0.0, 1.0 - float(np.linalg.norm(p - pos)) / r) for p, c, r in lights)
        k = min(1.0, most / max(near, 1e-6))
        out.append((pos, tuple(c * k for c in colour), reach))
    return out


class Level:
    """A built level: spec (the project's level dict), model, data (levelpack's dict), grid (procibattle's
    NavGrid), static (the level drawn as a few merged meshes), movers (doors and lids), lights
    [(pos, colour, range)], outdoor, dark, start (position as a numpy array, heading in degrees).

    Headings, here and on entities, are degrees about y with 0 facing +z (models face +z as built)."""
    outside = None   # maker.seafloor's sea floor, round an underwater base
    liquid = None    # maker.climate's liquid(x, z): None, or ("ice" | "thin" | "water", level)

    step_up = STEP_UP   # metres a walker steps up or down in one move

    def __init__(self, spec, model, data, grid, team="blue", placed=()):
        """model, placed: with_buildings()'s."""
        self.model, self.data, self.grid, self.placed = model, data, grid, placed
        self.standing = {e["id"] for e, _ in buildings(spec)} if placed else set()       # the buildings in it
        self.key = level_key(spec)
        self.asset = spec["generator"]["asset"]
        self.outdoor = proj.is_outdoor(self.asset) or self.asset.split("/")[0] == "castle"
        self.movers = Movers(model, placed)
        self._houses = self.houses()
        self.static = self.still(self.movers.parts, team)
        self.lights = _uncrowded([(np.array(li["pos"], dtype=np.float32),
                                   tuple(min(2.0, c * (0.6 + 0.6 * li.get("energy", 1.0))) for c in li["color"]),
                                   float(li.get("range", 6.0))) for li in data.get("lights", [])])
        lo, hi = data["bounds"]
        self.bounds = (np.array(lo, dtype=np.float32), np.array(hi, dtype=np.float32))
        self.centre = (self.bounds[0] + self.bounds[1]) / 2
        self.markers = data.get("markers", [])
        self.refresh(spec)

    def houses(self, but=()):
        """The buildings in it, but for their doors, and for some more of the level's parts: [(model, where)]."""
        from procibattle.views import without_parts
        out = []
        for name, own, at in self.placed:
            doors = [n for n in own.parts if f"{name}/{n}" in self.movers.parts or f"{name}/{n}" in but]
            out.append((without_parts(own, doors) if doors else own, at))
        return out

    def still(self, but=(), team="blue"):
        """A Static of the level without some of its parts: its buildings are in their own colours."""
        from procibattle.views import without_parts
        houses = self.houses(but) if but and self._houses else self._houses
        but = sorted({*but, *(name for name, _, _ in self.placed)})
        out = procgen.Static(without_parts(self.model, but) if but else self.model, team=team)
        if houses:
            more = procgen.Static.merge(houses, team=team)
            out.meshes += more.meshes
            out.triangles += more.triangles
            out.bounds = np.minimum(out.bounds[0], more.bounds[0]), np.maximum(out.bounds[1], more.bounds[1])
        return out

    def ground(self, x, z, y):
        """How high the level itself is at x, z, whatever's been built there: what's nearest to y. None where there's
        nothing."""
        if getattr(self, "_land", None) is None:
            from procibattle.views import without_parts
            but = sorted({name for name, _, _ in self.placed} | self.movers.parts)
            tris = (without_parts(self.model, but) if but else self.model).world_mesh().tris
            self._land = np.array([t[0] + t[1] + t[2] for t in tris], dtype=float).reshape(-1, 3, 3)
        a, b, c = (self._land[:, k][:, [0, 2]] - (x, z) for k in range(3))

        def side(p, q):
            return p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]
        u, v, w = side(b, c), side(c, a), side(a, b)
        much = u + v + w
        flat = np.abs(much) > 1e-7                       # (what's upright has nothing to stand on)
        by = np.stack([u, v, w]) / np.where(flat, much, 1.0)
        on = flat & (by.min(0) > -1e-4)                  # (nor is there a gap between two of them)
        if not on.any():
            return None
        high = (self._land[on, :, 1].T * by[:, on]).sum(0)
        return float(high[np.argmin(np.abs(high - y))])

    def refresh(self, spec):
        """Takes up spec's settings that don't need a rebuild (the start entity, darkness), and shuts every
        door and lid: called each time the level is played."""
        self.spec = spec
        env = spec["environment"]
        dark = env.get("dark", "auto")
        self.weightless = env.get("gravity") == "none"
        self.dark = (self.asset.split("/")[0] in DARK_KITS) if dark == "auto" else dark in (True, "yes", "on")
        for it in self.movers.items:
            it["open"] = it["target"] = 0.0
            it["locked"] = False
        s = self.data["start"]
        # a heading, as entities have (facing (sin, cos)); levelpack's yaw faces -z at 0, as Godot's markers do
        self.start = (np.array(s[:3], dtype=np.float32), (math.degrees(s[3]) if len(s) > 3 else 0.0) + 180.0)
        placed = next((e for e in spec["entities"] if e["kind"] == "start"), None)
        if placed is not None:
            self.start = (self.place(placed), float(placed.get("yaw", 0.0)))
        elif self.asset.startswith("walkable/") and (self.model.meta.get("spots") or {}).get("entrance"):
            self.start = (self.start[0], math.degrees(s[3]) % 360.0)    # at a building's door, facing in
        else:  # face the way into the level: the longest level run of floor from the start
            self.start = (self.start[0], self.open_heading(self.start[0], self.start[1]))

    # -- the floor
    def floor(self, pos, radius=4.0):
        """The nearest walkable point to pos (within radius metres), or None: ice too, with a climate."""
        w = self.liquid(float(pos[0]), float(pos[2])) if self.liquid is not None else None
        if w is not None and w[0] != "water":
            top = w[1] + ICE_TOP
            n = self.grid.node_at(float(pos[0]), top, float(pos[2]))
            if (n is None or float(self.grid.node_y[n]) < top + 0.3) and abs(top - float(pos[1])) <= 1.5:
                return np.array([pos[0], top, pos[2]], dtype=np.float32)
        n = self.grid.node_at(float(pos[0]), float(pos[1]), float(pos[2]))
        if n is None or abs(float(self.grid.node_y[n]) - float(pos[1])) > 1.5:
            n = self.grid.nearest(float(pos[0]), float(pos[1]), float(pos[2]), radius=radius)
        if n is None:
            return None
        x, y, z = self.grid.centre(n)
        if self.grid.node_at(float(pos[0]), y, float(pos[2])) == n:  # the same floor: keep x and z
            x, z = float(pos[0]), float(pos[2])
        return np.array([x, y, z], dtype=np.float32)

    def walk(self, pos, move):
        """pos moved by move (x, z; y follows the floor), sliding along walls; pos where it can't go."""
        p = np.asarray(pos, dtype=np.float32)
        swim = self.swimming(p)
        for dx, dz in ((move[0], move[2]), (move[0], 0.0), (0.0, move[2])):
            if dx == 0.0 and dz == 0.0:
                continue
            x, z = float(p[0] + dx), float(p[2] + dz)
            y = self.step_to(x, float(p[1]), z, swim)
            if y is not None and not self.barred(x, float(p[1]), z):
                return np.array([x, y, z], dtype=np.float32)
        return p

    def step_to(self, x, y, z, swimming=False):
        """The height a walker at height y stands at on stepping to (x, z), or None if it can't: the
        floor, or with a climate (self.liquid, set by maker.climate) the ice on frozen water; open water
        only to someone already swimming, who can also climb out onto ice or the shore."""
        n = self.grid.node_at(x, y, z)
        ny = None if n is None else float(self.grid.node_y[n])
        reach = self.step_up + (0.7 if swimming else 0.0)
        w = self.liquid(x, z) if self.liquid is not None else None
        if w is None:
            return ny if ny is not None and abs(ny - y) <= reach else None
        kind, level = w
        if ny is not None and ny > level + 0.3 and abs(ny - y) <= reach:
            return ny                                    # a bridge or a deck over the water
        if kind != "water":
            top = level + ICE_TOP
            return top if abs(top - y) <= reach + 0.15 else None
        if ny is not None and ny < level - 0.05 and abs(ny - y) <= reach:
            return ny                                    # a ford: the bed under shallow water
        return level - SWIM if swimming else None

    def swimming(self, pos):
        """Whether pos is in the water (fallen through the ice), with a climate."""
        if self.liquid is None:
            return False
        w = self.liquid(float(pos[0]), float(pos[2]))
        return w is not None and float(pos[1]) < w[1] - 0.2

    def _blockers(self):
        """World boxes (lo, hi arrays) of the level's smaller solid parts: trees, houses, props."""
        if getattr(self, "_boxes", None) is None:
            world = _world_matrices(self.model)
            lo, hi = [], []
            for n, part in self.model.parts.items():
                if part.mesh is None or not part.mesh.tris or n in self.movers.parts:
                    continue
                a, b = part_bounds(self.model, [n], world)
                e = b - a
                if max(e[0], e[2]) <= 20.0 and e[1] > 1.0:
                    lo.append(a)
                    hi.append(b)
            self._boxes = (np.array(lo, dtype=np.float32).reshape(-1, 3), np.array(hi, dtype=np.float32).reshape(-1, 3))
        return self._boxes

    def camera_reach(self, target, back, dist):
        """How far a camera can sit from target along the unit vector back (up to dist) before the level's
        trees and buildings, or indoors its walls, get in between."""
        lo, hi = self._blockers()
        reach = dist
        if len(lo):
            with np.errstate(divide="ignore", invalid="ignore"):
                inv = 1.0 / np.where(np.abs(back) < 1e-6, 1e-6, back)
                t1, t2 = (lo - target) * inv, (hi - target) * inv
                near = np.minimum(t1, t2).max(axis=1)
                far = np.maximum(t1, t2).min(axis=1)
            hit = (far >= np.maximum(near, 0.0)) & (near < reach) & (near > 0.0)
            if hit.any():
                reach = float(near[hit].min())
        if not self.outdoor:
            floor_y = float(target[1]) - 1.5
            d = 0.3
            while d < reach:
                q = target + back * d
                n = self.grid.node_at(float(q[0]), floor_y, float(q[2]))
                if n is None or abs(float(self.grid.node_y[n]) - floor_y) > 1.0:
                    reach = d
                    break
                d += 0.25
        return max(0.8, reach - 0.3)

    def barred(self, x, y, z):
        """True where a locked door stands (closed doors are otherwise walked through as they swing open)."""
        for it in self.movers.items:
            if it["locked"] and it["open"] < 0.5:
                c = it["pos"]
                if abs(float(c[0]) - x) < 0.9 and abs(float(c[2]) - z) < 0.9 and abs(float(c[1]) - y) < 2.5:
                    return True
        return False

    def open_heading(self, pos, prefer=0.0, reach=10.0):
        """The heading (degrees) from pos with the longest clear, level run of floor (up to reach metres)."""
        best, bl = prefer, -1.0
        for k in range(16):
            h = prefer + k * 22.5
            d = np.array([math.sin(math.radians(h)), 0.0, math.cos(math.radians(h))], dtype=np.float32)
            length = 0.0
            while length < reach and self.clear_line(pos, pos + d * (length + 0.5)):
                q = self.floor(pos + d * (length + 0.5), radius=0.3)
                if q is None or abs(float(q[1] - pos[1])) > 0.5:
                    break
                length += 0.5
            if length > bl + 0.25:
                best, bl = h, length
        return best % 360.0

    def anchor(self, name):
        """Where an anchor is: "start", "far" (a walkable point far from the start), "centre", or
        "spot:<name>:<k>" (the level model's spots, as procibattle names them: start, resource, choke...)."""
        if name in ("", None):
            return np.zeros(3, dtype=np.float32)
        if name == "start":
            return self.start[0].copy()
        if name == "far":
            far = self.far_point()
            return far if far is not None else self.start[0].copy()
        if name == "centre":
            return self.centre.copy()
        if name.startswith("spot:"):
            _, kind, *k = name.split(":")
            spots = (self.model.meta.get("spots") or {}).get(kind) or []
            if spots:
                return np.array(spots[int(k[0]) % len(spots) if k else 0][:3], dtype=np.float32)
        return self.start[0].copy()

    def place(self, entity):
        """Where an entity stands: its pos (plus its anchor's position, if it has one), on the nearest floor. A
        building stands where it's been put: it has floors of its own."""
        p = np.array(entity["pos"], dtype=np.float32)
        if entity.get("kind") == "building":
            return p
        if entity.get("anchor"):
            p = p + self.anchor(entity["anchor"])
        q = self.floor(p, radius=6.0)
        return q if q is not None else p

    def can_stand(self, pos):
        if self.liquid is not None:
            return self.step_to(float(pos[0]), float(pos[1]), float(pos[2]), self.swimming(pos)) is not None
        n = self.grid.node_at(float(pos[0]), float(pos[1]), float(pos[2]))
        return n is not None and abs(float(self.grid.node_y[n]) - float(pos[1])) <= self.step_up

    def open_to(self, pos):
        """Whether something that flies can be there: over a floor, or over what stands on it, and in no wall."""
        g, (x, y, z) = self.grid, (float(v) for v in pos)
        if any(0.0 <= y - float(g.node_y[n]) <= 3.0 for n in g.by_cell.get(g.cell_of(x, z), ())):
            return True                                  # (there's room over each of them, or it wouldn't be one)
        floor = g.height_at(x, z, y)
        return floor is not None and y >= floor and self.can_stand((x, floor, z))

    def path(self, a, b):
        return self.grid.path(tuple(float(v) for v in a), tuple(float(v) for v in b))

    def clear_line(self, a, b, step=0.4):
        """Whether a walker could go straight from a to b."""
        a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
        v = b - a
        n = max(1, int(math.hypot(v[0], v[2]) / step))
        y = float(a[1])
        for k in range(1, n + 1):
            q = a + v * (k / n)
            if self.liquid is not None:
                y = self.step_to(float(q[0]), y, float(q[2]))
                if y is None:
                    return False
                continue
            node = self.grid.node_at(float(q[0]), y, float(q[2]))
            if node is None or abs(float(self.grid.node_y[node]) - y) > self.step_up:
                return False
            y = float(self.grid.node_y[node])
        return True

    def far_point(self):
        """A walkable point far from the start (where an exit goes when none is placed)."""
        g = self.grid
        s = g.nearest(*[float(v) for v in self.start[0]], radius=4.0)
        if s is None:
            return None
        reg = getattr(self, "_regions", None)
        if reg is None:
            reg = self._regions = g.regions()
        same = np.nonzero(reg == reg[s])[0]
        if not len(same):
            return None
        sx, _, sz = g.centre(s)
        xs = g.origin[0] + (g.node_ix[same] + 0.5) * g.cell
        zs = g.origin[1] + (g.node_iz[same] + 0.5) * g.cell
        k = int(np.argmax((xs - sx) ** 2 + (zs - sz) ** 2))
        return np.array(g.centre(int(same[k])), dtype=np.float32)

    def draw(self, r, team="blue"):
        self.static.draw(r)
        self.movers.draw(r, team)


def build(spec, team="blue"):
    """Makes the level in spec a step at a time: a generator for procgen.Loader, yielding (progress, what's
    next); the Loader's result is the Level."""
    gen = spec["generator"]
    if gen["asset"].split("/")[0] == "voxel":
        from andopy_gui.maker import voxel_level
        return (yield from voxel_level.build(spec))
    yield 0.0, f"Building the {proj.level_label(gen['asset']).lower()}"
    model = make_model(gen)
    yield 0.25, "Painting its textures"
    procgen.texture(procgen._layout(model), team=team)
    if buildings(spec):
        yield 0.3, "Putting up its buildings"
    model, placed = with_buildings(model, spec)
    yield 0.35, "Finding the floors, placing foes and loot"
    data, grid = pack(model, spec)
    yield 0.8, "Making the meshes"
    level = Level(spec, model, data, grid, team, placed)
    if seafloor.wanted(gen["asset"]):
        yield 0.92, "Letting the sea in, outside"
        level.outside = seafloor.Seafloor(model, gen.get("seed", 0))
    yield 1.0, "Ready"
    return level
