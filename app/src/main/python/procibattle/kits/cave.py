"""Natural caves kit: caverns, tunnel pieces and whole cave systems carved
by procibattle.caves (chambers and tunnels that run into each other, flat
walkable floors, rough walls and roofs), mine galleries and shafts,
entrances; dripstone formations, crystals, glowing fungi, mine gear, props,
cave animals, small cave creatures and ground tiles, on the "cave" atlas
(the animals are beast rigs on "folk").

Cave meshes turn their faces into the air: inside, a cavern is closed;
seen from outside with back faces culled, it is a cutaway. Floors are flat
(walkable) and every opening is a tunnel end of radius caves.R / R here:
3 m across the floor and 2.8 m high, its floor at the opening's socket. An
opening's socket sits on the floor at the middle of the opening with its
normal pointing out of the piece (kind "cave"); mine openings are square
(kind "mine", 2.4 m wide and 2.6 m high). Pieces built here join edge to
edge when one's socket is attached to another's.

Hanging things (stalactites, curtains, straws, icicles, glowworms, a bat
roost) are modelled from y = 0 down, with meta["hangs"]; put them on a roof
point. Everything else stands on y = 0, facing +z. Standard library only.
"""

import math

from .. import assembly as asm
from .. import beast, caves
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import campfire, fin, floor, meta_size

LAYOUT = "cave"
TAU = N.TAU
R = 1.8                 # tunnel radius
CELL = caves.CELL
GALLERY = (3.2, 2.8)    # mine drive width and height


def _rng(*key):
    return N.rng_for("cave", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _snap(v):
    return round(v / CELL) * CELL


def _align(n):
    """A rotation matrix taking +y onto the unit vector n."""
    nx, ny, nz = n
    s = math.hypot(nx, nz)
    if s < 1e-6:
        return rot_x(0.0) if ny > 0 else rot_x(math.pi)
    kx, kz = nz / s, -nx / s
    c, t = ny, 1 - ny
    return [[c + kx * kx * t, -kz * s, kx * kz * t, 0.0],
            [kz * s, c, -kx * s, 0.0],
            [kx * kz * t, kx * s, c + kz * kz * t, 0.0],
            [0.0, 0.0, 0.0, 1.0]]


def _put(dst, mesh, p, n=(0.0, 1.0, 0.0), turn=0.0):
    dst.merge(mesh.transformed(translate(*p), _align(n), rot_y(turn)))


# --------------------------------------------------------------------------- formations (planted or hanging)

def _spike(rng, h, r, mat, down=False, sides=7):
    """A dripstone cone: knobbly growth rings narrowing to a point."""
    prof = [(r, 0.0)]
    for t in (0.25, 0.5, 0.75, 0.92):
        prof.append((r * (1 - t) ** 1.2 * rng.uniform(0.85, 1.15) + 0.01, h * t))
    prof.append((0.0, h))
    if down:
        prof = [(a, -b) for a, b in prof]
    return S.lathe(prof, sides, mat, caps=True)


def stalagmite(rng, h, r, mat="dripstone", base="flowstone"):
    m = _spike(rng, h, r, mat)
    m.merge(sphere(r * 1.5, base, 2, 8, (0.0, 0.0, 0.0), (1.0, 0.25, 1.0), hemisphere=True))
    return m


def stalactite(rng, h, r, mat="dripstone"):
    return _spike(rng, h, r, mat, down=True)


FORMATIONS = ["stalagmite", "stalactite", "column", "flowstone", "curtain", "soda_straws", "rimstone", "boulder",
              "rubble", "icicles", "ice_column", "basalt_columns", "lava_vent"]
HANGING = {"stalactite", "curtain", "soda_straws", "icicles"}


def formation(variant="stalagmite", seed=0, height=0.0):
    """Dripstone and rock. height 0 picks one from the seed."""
    rng = _rng("formation", variant, seed)
    m = _model(f"cave_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    h = height or {"stalagmite": 1.6, "stalactite": 1.4, "column": 4.0, "flowstone": 1.6, "curtain": 1.5,
                   "soda_straws": 0.6, "rimstone": 0.5, "boulder": 1.4, "rubble": 0.6, "icicles": 1.2,
                   "ice_column": 3.5, "basalt_columns": 2.5, "lava_vent": 1.0}[variant] * rng.uniform(0.75, 1.3)
    with uv_density(1.0):
        if variant == "stalagmite":
            b.merge(stalagmite(rng, h, h * 0.22))
            for _ in range(rng.randrange(0, 3)):                    # little ones at its foot
                a, d = rng.uniform(0, TAU), h * rng.uniform(0.25, 0.4)
                b.merge(stalagmite(rng, h * 0.35, h * 0.08).transformed(translate(math.cos(a) * d, 0.0, math.sin(a) * d)))
        elif variant == "stalactite":
            b.merge(stalactite(rng, h, h * 0.18))
            for _ in range(rng.randrange(1, 4)):
                a, d = rng.uniform(0, TAU), h * rng.uniform(0.2, 0.35)
                b.merge(stalactite(rng, h * rng.uniform(0.3, 0.6), h * 0.07).transformed(
                    translate(math.cos(a) * d, 0.0, math.sin(a) * d)))
        elif variant == "column":
            r = h * 0.12
            prof = [(r * 2.0, 0.0), (r * 1.2, h * 0.2), (r * 0.7, h * 0.45), (r * 0.55, h * 0.5), (r * 0.75, h * 0.6),
                    (r * 1.3, h * 0.85), (r * 2.2, h)]
            prof = [(a * rng.uniform(0.9, 1.1), y) for a, y in prof]
            b.merge(S.lathe(prof, 9, "dripstone", seg_mats=["flowstone", None, None, None, None, "flowstone"]))
            m.meta["roof"] = round(h, 3)
        elif variant == "flowstone":
            for k in range(rng.randrange(3, 6)):                     # a frozen cascade of lobes down a mound
                c = (rng.uniform(-0.5, 0.5), 0.0, rng.uniform(-0.5, 0.3))
                b.merge(sphere(h * rng.uniform(0.35, 0.55), "flowstone", 3, 9, (c[0], 0.0, c[2]),
                               (1.0, rng.uniform(0.7, 1.3), 0.8), hemisphere=True))
            b.merge(sphere(h * 0.75, "flowstone", 3, 10, (0.0, 0.0, -0.4), (1.2, 1.0, 0.7), hemisphere=True))
        elif variant == "curtain":
            w = h * 0.9
            pts = [(-w / 2 + w * i / 8, 0.0, 0.06 * math.sin(i * 1.7)) for i in range(9)]
            for i, (x, y, z) in enumerate(pts):
                d = h * (0.6 + 0.4 * math.sin(math.pi * i / 8)) * rng.uniform(0.8, 1.1)
                b.merge(N.limb([(x, 0.0, z), (x, -d * 0.6, z + 0.03), (x, -d, z)], [0.08, 0.06, 0.01], "flowstone", 5))
            fin(b, [(p[0], -0.02, p[2]) for p in pts] + [(w / 2, -h * 0.5, 0.0), (-w / 2, -h * 0.5, 0.0)], "flowstone")
        elif variant == "soda_straws":
            for _ in range(rng.randrange(10, 20)):
                x, z = rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5)
                L = h * rng.uniform(0.3, 1.0)
                b.merge(cylinder(0.012, 0.01, L, "calcite", 4, "y", (x, -L / 2, z)))
            b.merge(sphere(0.6, "calcite", 2, 8, (0.0, 0.0, 0.0), (1.0, -0.12, 1.0), hemisphere=True))
        elif variant == "rimstone":
            for k in range(3):                                       # terraced pools stepping down
                y = h * (1 - k / 3)
                c = (0.0, 0.0, k * 0.9)
                r = 0.7 + 0.15 * k
                b.merge(S.lathe([(r, 0.0), (r + 0.05, y), (r - 0.06, y), (r - 0.06, y - 0.05)], 12, "rimstone",
                                caps=False).transformed(translate(*c)))
                b.merge(cylinder(r - 0.06, r - 0.06, 0.02, "cave_pool", 12, "y", (c[0], y - 0.06, c[2]),
                                 cap_mats=("cave_pool", "cave_pool")))
                b.merge(cylinder(r, r, y - 0.05, "rimstone", 12, "y", (c[0], (y - 0.05) / 2, c[2])))
        elif variant == "boulder":
            b.merge(N.rock(rng, h * 0.7, rng.pick(["rock", "cave_wall", "limestone"]), 0.75, 0.25, 0.0, 4, 8))
        elif variant == "rubble":
            for _ in range(rng.randrange(6, 12)):
                a, d = rng.uniform(0, TAU), rng.uniform(0, 1.2)
                b.merge(N.rock(rng, rng.uniform(0.12, 0.4) * h, rng.pick(["rock", "cave_wall", "rubble"]), 0.7, 0.25,
                               0.0, 3, 6, (math.cos(a) * d, math.sin(a) * d)))
        elif variant == "icicles":
            for _ in range(rng.randrange(5, 10)):
                x, z = rng.uniform(-0.6, 0.6), rng.uniform(-0.3, 0.3)
                b.merge(_spike(rng, h * rng.uniform(0.3, 1.0), 0.07, "blue_ice", True, 5).transformed(translate(x, 0, z)))
        elif variant == "ice_column":
            r = h * 0.12
            b.merge(S.lathe([(r * 1.8, 0.0), (r, h * 0.3), (r * 0.7, h * 0.5), (r, h * 0.7), (r * 1.8, h)], 8,
                            "blue_ice"))
        elif variant == "basalt_columns":
            for k in range(rng.randrange(5, 9)):                     # hexagonal columns at different heights
                a, d = TAU * k / 7, 0.0 if k == 0 else 0.55
                hh = h * rng.uniform(0.4, 1.0)
                b.merge(cylinder(0.3, 0.3, hh, "basalt", 6, "y", (math.cos(a) * d, hh / 2, math.sin(a) * d),
                                 cap_mats=("basalt", "obsidian")))
        elif variant == "lava_vent":
            b.merge(S.lathe([(1.0, 0.0), (0.7, h * 0.6), (0.35, h), (0.3, h * 0.9)], 10, "basalt", caps=False))
            b.merge(cylinder(0.32, 0.32, 0.02, "magma", 10, "y", (0.0, h * 0.85, 0.0), cap_mats=("magma", "magma")))
            asm.add_socket(m, "smoke", (0.0, h, 0.0), (0.0, 1.0, 0.0), part="body", kind="smoke")
        else:
            raise ValueError(variant)
    if variant in HANGING:
        m.meta["hangs"] = True
    meta_size(m)
    return m


# --------------------------------------------------------------------------- decoration for cave meshes

def _lane_gap(p, lanes):
    """Horizontal distance from p to the nearest lane (a floor polyline)."""
    best = 1e9
    for lane in lanes:
        for a, b in zip(lane, lane[1:]):
            dx, dz = b[0] - a[0], b[2] - a[2]
            L2 = dx * dx + dz * dz or 1e-9
            t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[2] - a[2]) * dz) / L2))
            best = min(best, math.hypot(p[0] - a[0] - dx * t, p[2] - a[2] - dz * t))
    return best


def _decorate(cave, style, rng, area, density=1.0, lanes=()):
    """Formations, crystals and fungi spread over a cave mesh's floor, roof
    and walls, leaving the lanes (floor polylines a walker follows) clear.
    Returns (mesh, light points)."""
    out, lights = Mesh(), []
    n = max(2, int(area / 14.0 * density))
    roof = caves.anchors(cave, "roof", 2.2, rng, n)
    flo = caves.anchors(cave, "floor", 2.4, rng, n)
    wall = caves.anchors(cave, "wall", 2.0, rng, n // 2)
    floors = {}                                   # floor heights by 1 m column, to keep 2 m of headroom
    for p, _ in caves.anchors(cave, "floor", 0.5):
        floors.setdefault((round(p[0]), round(p[2])), []).append(p[1])

    def room(p):
        below = [y for dx in (-1, 0, 1) for dz in (-1, 0, 1)
                 for y in floors.get((round(p[0]) + dx, round(p[2]) + dz), ()) if y < p[1]]
        return p[1] - max(below) - 2.0 if below else 0.0
    with uv_density(1.0):
        for p, nrm in roof:
            hang = min(1.4, room(p))
            if hang < 0.3:
                continue
            if style == "ice":
                _put(out, formation("icicles", rng.randrange(99), hang).parts["body"].mesh, p)
            elif style in ("limestone", "wet", "sandstone", "crystal") and rng.random() < 0.8:
                h = rng.uniform(0.3, hang)
                out.merge(stalactite(rng, h, h * 0.18).transformed(translate(*p)))
            elif style == "fungal" and rng.random() < 0.5:
                out.merge(_glowworms(rng, hang * 0.8).transformed(translate(*p)))
                lights.append(p)
        for p, nrm in flo:
            r = rng.random()
            if lanes and _lane_gap(p, lanes) < (2.0 if style == "lava" else 1.6):
                continue
            if style in ("limestone", "wet", "sandstone") and r < 0.45:
                h = rng.uniform(0.3, 1.2)
                out.merge(stalagmite(rng, h, h * 0.22).transformed(translate(*p)))
            elif style == "crystal" and r < 0.6:
                _put(out, crystal_cluster(rng, rng.pick(["amethyst", "quartz", "citrine"]), rng.uniform(0.4, 1.0)), p,
                     turn=rng.uniform(0, TAU))
            elif style == "fungal" and r < 0.65:
                _put(out, fungus_patch(rng, rng.pick(["glowcap_green", "glowcap_violet", "glowshroom"])), p,
                     turn=rng.uniform(0, TAU))
                lights.append(p)
            elif style == "lava" and r < 0.35:
                _put(out, formation("basalt_columns", rng.randrange(99), 1.2).parts["body"].mesh, p)
            elif style == "ice" and r < 0.3:
                _put(out, crystal_cluster(rng, "blue_ice", rng.uniform(0.4, 0.9)), p)
            elif r < 0.7:
                for _ in range(rng.randrange(2, 5)):
                    a, d = rng.uniform(0, TAU), rng.uniform(0, 0.8)
                    out.merge(N.rock(rng, rng.uniform(0.1, 0.3), "rubble" if style != "ice" else "blue_ice", 0.7, 0.25,
                                     0.0, 3, 5, (p[0] + math.cos(a) * d, p[2] + math.sin(a) * d)).transformed(
                                         translate(0.0, p[1], 0.0)))
        for p, nrm in wall:
            if nrm[1] < -0.2 or room((p[0], p[1] + 2.0, p[2])) < 0.4:
                continue
            if style == "crystal" or (style in ("limestone", "wet") and rng.random() < 0.15):
                _put(out, crystal_cluster(rng, rng.pick(["amethyst", "crystal_glow"]), rng.uniform(0.3, 0.7)), p, nrm)
                lights.append(p)
            elif style == "fungal":
                _put(out, shelf_cluster(rng, 0.5), p, nrm)
    return floor(out, 0.0) if out.tris else out, lights


# --------------------------------------------------------------------------- crystals and fungi (shared builders)

def crystal(r, h, mat, tip=0.35):
    """One hexagonal crystal standing on y = 0 with a pointed tip."""
    return S.lathe([(r, 0.0), (r, h * (1 - tip)), (0.0, h)], 6, mat, caps=True)


def crystal_cluster(rng, mat, size=1.0):
    m = Mesh()
    for k in range(rng.randrange(4, 9)):
        a = rng.uniform(0, TAU)
        lean = 0.0 if k == 0 else rng.uniform(0.25, 0.7)
        h = size * (1.0 if k == 0 else rng.uniform(0.35, 0.8))
        c = crystal(h * 0.14, h, mat)
        m.merge(c.transformed(translate(math.cos(a) * size * 0.12 * (k > 0), 0.0, math.sin(a) * size * 0.12 * (k > 0)),
                              rot_y(a), rot_x(lean)))
    m.merge(sphere(size * 0.3, "geode_rind", 2, 7, (0.0, 0.0, 0.0), (1.0, 0.35, 1.0), hemisphere=True))
    return m


def mushroom(h, cap, mat, stem="mushroom_brown", stem_mat=None):
    m = Mesh()
    m.merge(cylinder(cap * 0.18, cap * 0.22, h, stem_mat or "candle_wax", 6, "y", (0.0, h / 2, 0.0)))
    m.merge(sphere(cap, mat, 3, 8, (0.0, h, 0.0), (1.0, 0.55, 1.0), hemisphere=True))
    m.merge(cylinder(cap * 0.95, cap * 0.95, 0.01, mat, 8, "y", (0.0, h + 0.005, 0.0)))
    return m


def fungus_patch(rng, mat, size=1.0):
    m = Mesh()
    for _ in range(rng.randrange(4, 9)):
        a, d = rng.uniform(0, TAU), rng.uniform(0, 0.45) * size
        h = rng.uniform(0.08, 0.35) * size
        m.merge(mushroom(h, h * rng.uniform(0.5, 0.8), mat).transformed(translate(math.cos(a) * d, 0.0, math.sin(a) * d)))
    return m


def shelf_cluster(rng, size=1.0):
    """Bracket fungus stepping up a wall (built on y = 0, facing +y = out of the wall)."""
    m = Mesh()
    for k in range(rng.randrange(3, 6)):
        m.merge(sphere(size * rng.uniform(0.15, 0.25), "glowcap_violet" if k % 2 else "fungus", 2, 7,
                       (rng.uniform(-0.2, 0.2), 0.0, rng.uniform(-0.3, 0.3)), (1.0, 0.6, 0.3), hemisphere=True))
    return m


def _glowworms(rng, h):
    m = Mesh()
    for _ in range(rng.randrange(12, 22)):
        x, z = rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6)
        L = h * rng.uniform(0.3, 1.0)
        m.merge(cylinder(0.004, 0.004, L, "glowworm", 3, "y", (x, -L / 2, z)))
        m.merge(sphere(0.02, "glowworm", 2, 4, (x, -L, z)))
    return m


# --------------------------------------------------------------------------- carved pieces: caverns, tunnels, systems

def _exit_path(side, half, floor):
    """A tube path from inside a piece out through side ("-z", "+z", "+x",
    "-x") at E = half, with a straight run square to the opening; the
    opening's socket point and normal."""
    E = _snap(half)
    ax, sgn = (2, -1) if side == "-z" else (2, 1) if side == "+z" else (0, 1) if side == "+x" else (0, -1)

    def pt(t):
        return (0.0, floor, sgn * t) if ax == 2 else (sgn * t, floor, 0.0)
    path = [pt(max(0.0, E - 5.0)), pt(E - 2.5), pt(E + 1.0)]
    sock = pt(E)
    normal = (0.0, 0.0, float(sgn)) if ax == 2 else (float(sgn), 0.0, 0.0)
    return path, sock, normal, (ax, E * sgn, sgn < 0)


def _carved(name, kind, field, style, seed, clips=(), wet=None, swap=None, water=None, decor=True, density=1.0,
            area=None, lanes=()):
    """Mesh a field into a model: the rock ("body"), water or lava ("water"),
    decoration ("decor"); meta light points."""
    rng = _rng("decor", name, seed)
    m = _model(name, kind)
    body = caves.surface(field, caves.styler(style, seed, wet, swap=swap), clip=clips)
    m.add("body", body)
    if water:
        wm = Mesh()
        for y, mat, *where in water:
            caves.level(field, y, mat, wm, where=where[0] if where else None)
        m.add("water", wm, parent="body")
    lights = []
    if decor:
        lo, hi = body.bounds()
        d, lights = _decorate(body, style, rng, area or (hi[0] - lo[0]) * (hi[2] - lo[2]), density, lanes)
        if d.tris:
            m.add("decor", d, parent="body")
    m.meta.update(style=style, faces="inward")
    m.meta["not_floor"] = ["decor", "water"]
    for k, p in enumerate(lights[:8]):
        asm.add_socket(m, f"light_{k}", p, (0.0, 1.0, 0.0), part="body", kind="light")
    return m


CAVERNS = ["grotto", "hall", "lake", "geode", "fungal", "lava", "ice", "painted"]
CAVERN_STYLE = {"grotto": "limestone", "hall": "limestone", "lake": "wet", "geode": "crystal", "fungal": "fungal",
                "lava": "lava", "ice": "ice", "painted": "sandstone"}
SIDES = ["-z", "+z", "+x", "-x"]


def cavern(variant="grotto", seed=0, size=0.0, exits=2):
    """One cavern with exits (0..4) through its sides, in the order -z, +z,
    +x, -x: tunnel openings (sockets exit_0, exit_1, ...). size is its width
    in metres (0: its own)."""
    rng = _rng("cavern", variant, seed)
    style = CAVERN_STYLE[variant]
    size = size or {"grotto": 12.0, "hall": 24.0, "lake": 20.0, "geode": 10.0, "fungal": 16.0, "lava": 18.0,
                    "ice": 14.0, "painted": 14.0}[variant]
    size = max(8.0, size)
    half = _snap(size / 2 + 2.0)
    pooled = variant in ("lake", "lava")
    fl = 1.5 if pooled else 0.0
    height = {"hall": 0.55, "geode": 0.75}.get(variant, 0.42) * size + 2.0
    f = caves.Field((-half - CELL, -0.5, -half - CELL), (half + CELL, fl + height + 2.0, half + CELL))
    rx, rz = size * 0.5 * rng.uniform(0.85, 1.0), size * 0.5 * rng.uniform(0.75, 0.95)
    if variant == "geode":
        f.carve(caves.chamber((0.0, height * 0.45, 0.0), (rx, height * 0.55, rz), fl, seed, 0.3))
    else:
        f.carve(caves.chamber((0.0, fl + height * 0.4, 0.0), (rx, height * 0.62, rz), fl, seed, 0.6, 3.0))
        for k in range(rng.randrange(1, 4)):                          # side lobes
            a = rng.uniform(0, TAU)
            c = (math.cos(a) * rx * 0.6, fl + height * 0.3, math.sin(a) * rz * 0.6)
            f.carve(caves.chamber(c, (rx * 0.5, height * 0.45, rz * 0.5), fl, seed + k + 1, 0.6))
    water = None
    if pooled:
        a = rng.uniform(0, TAU)
        bc = (math.cos(a) * rx * 0.1, fl + 0.2, 0.0)
        f.carve(caves.basin(bc, (rx * 0.42, fl + 0.2, rz * 0.36), seed + 9, 0.3))      # a shore all round
        shore = [(bc[0] + math.cos(k * TAU / 16) * (rx * 0.42 + 1.6), fl, bc[2] + math.sin(k * TAU / 16) * (rz * 0.36 + 1.6))
                 for k in range(17)]                                   # kept clear of decor, a path round the pool
        water = [(fl - 0.35, "cave_lake" if variant == "lake" else "magma")]
    exits = max(0, min(4, int(exits)))
    clips, socks, lanes = [], [], [shore] if pooled else []
    for k, side in enumerate(SIDES[:exits]):
        path, sock, normal, clip = _exit_path(side, half, fl)
        f.carve(caves.tube(path, R, seed + 20 + k, open_ends=(False, True)))
        lanes.append([(0.0, fl, 0.0)] + list(path))
        clips.append(clip if clip[0] == 2 else clip)
        socks.append((sock, normal))
    clips = [(ax, v, low) for ax, v, low in clips]
    m = _carved(f"cave_{variant}_{seed}", "cave", f, style, seed, clips, wet=fl + 0.5 if variant == "lake" else None,
                water=water, density=1.3 if variant in ("geode", "fungal") else 1.0, lanes=lanes)
    for k, (p, n) in enumerate(socks):
        asm.add_socket(m, f"exit_{k}", p, n, part="body", kind="cave")
    centre = (0.0, fl, -rz * 0.7) if pooled else (0.0, fl, 0.0)      # on the shore, by the first exit
    asm.add_socket(m, "centre", centre, (0.0, 1.0, 0.0), part="body", kind="spawn")
    m.meta.update(floor=fl, exits=exits, walkable=True, size=size)
    if water:
        m.meta["water_level" if variant == "lake" else "lava_level"] = round(water[0][0], 3)
    meta_size(m)
    return m


TUNNELS = ["straight", "bend", "slope", "fork", "crossing", "squeeze", "dead_end", "stream"]


def tunnel(variant="straight", seed=0, length=0.0, rise=2.0, hand="left", style="limestone"):
    """Tunnel pieces: end_a at the origin facing -z, running along +z.
    length (0: 8 m) for straight, slope, squeeze and stream; rise for the
    slope; hand for the bend (left: turns towards +x)."""
    rng = _rng("tunnel", variant, seed)
    L = _snap(length or 8.0)
    sg = 1.0 if hand == "left" else -1.0
    opens = []                      # (floor path, socket, normal, clip)
    shapes = []
    if variant in ("straight", "stream", "squeeze"):
        if variant == "squeeze":
            shapes.append(caves.tube([(0, 0, -1), (0, 0, 2.5), (0, 0, L / 2), (0, 0, L - 2.5), (0, 0, L + 1)],
                                     [R, R, R * 0.72, R, R], seed, open_ends=(True, True)))
        else:
            mid = (rng.uniform(-0.6, 0.6), 0.0, L / 2)
            shapes.append(caves.tube([(0, 0, -1), (0, 0, 2.5), mid, (0, 0, L - 2.5), (0, 0, L + 1)], R, seed,
                                     open_ends=(True, True)))
        opens = [((0.0, 0.0, 0.0), (0.0, 0.0, -1.0), (2, 0.0, True)), ((0.0, 0.0, L), (0.0, 0.0, 1.0), (2, L, False))]
    elif variant == "slope":
        L = max(L, _snap(5.0 + abs(rise) / 0.35))                    # no steeper than a walker can climb
        shapes.append(caves.tube([(0, 0, -1), (0, 0, 2.5), (0, rise, L - 2.5), (0, rise, L + 1)], R, seed,
                                 open_ends=(True, True)))
        opens = [((0.0, 0.0, 0.0), (0.0, 0.0, -1.0), (2, 0.0, True)),
                 ((0.0, rise, L), (0.0, 0.0, 1.0), (2, L, False))]
    elif variant == "bend":
        X = Z = 6.0
        shapes.append(caves.tube([(0, 0, -1), (0, 0, 2.5), (sg * 1.2, 0, 4.6), (sg * 3.5, 0, Z), (sg * (X + 1), 0, Z)],
                                 R, seed, open_ends=(True, True)))
        opens = [((0.0, 0.0, 0.0), (0.0, 0.0, -1.0), (2, 0.0, True)),
                 ((sg * X, 0.0, Z), (sg, 0.0, 0.0), (0, sg * X, sg < 0))]
    elif variant in ("fork", "crossing"):
        Z, X = 6.0, 6.0
        shapes.append(caves.tube([(0, 0, -1), (0, 0, 2.5), (0, 0, Z)], R, seed, open_ends=(True, False)))
        shapes.append(caves.tube([(-X - 1, 0, Z), (-X + 2.5, 0, Z), (X - 2.5, 0, Z), (X + 1, 0, Z)], R, seed + 1,
                                 open_ends=(True, True)))
        opens = [((0.0, 0.0, 0.0), (0.0, 0.0, -1.0), (2, 0.0, True)),
                 ((X, 0.0, Z), (1.0, 0.0, 0.0), (0, X, False)), ((-X, 0.0, Z), (-1.0, 0.0, 0.0), (0, -X, True))]
        if variant == "crossing":
            shapes.append(caves.tube([(0, 0, Z), (0, 0, 2 * Z - 2.5), (0, 0, 2 * Z + 1)], R, seed + 2,
                                     open_ends=(False, True)))
            opens.append(((0.0, 0.0, 2 * Z), (0.0, 0.0, 1.0), (2, 2 * Z, False)))
    elif variant == "dead_end":
        shapes.append(caves.tube([(0, 0, -1), (0, 0, 2.5), (0.4, 0, 5.0)], R, seed, open_ends=(True, False)))
        shapes.append(caves.chamber((0.4, 1.6, 5.5), (2.2, 2.2, 2.0), 0.0, seed + 1, 0.5))
        opens = [((0.0, 0.0, 0.0), (0.0, 0.0, -1.0), (2, 0.0, True))]
    else:
        raise ValueError(variant)
    lo = [min(s.lo[i] for s in shapes) for i in range(3)]
    hi = [max(s.hi[i] for s in shapes) for i in range(3)]
    lanes = [s.path for s in shapes if getattr(s, "path", None)]
    f = caves.Field((lo[0], -0.5, lo[2]), (hi[0], hi[1], hi[2]))
    for s in shapes:
        f.carve(s)
    water = [(0.25, "cave_pool")] if variant == "stream" else None
    m = _carved(f"cave_tunnel_{variant}_{seed}", "cave", f, style, seed, [o[2] for o in opens],
                wet=0.6 if variant == "stream" else None, water=water, density=0.8, lanes=lanes)
    for name, (p, n, _) in zip(("end_a", "end_b", "end_c", "end_d"), opens):
        asm.add_socket(m, name, p, n, part="body", kind="cave")
    m.meta.update(walkable=True, ends=len(opens))
    if variant in ("straight", "stream", "squeeze", "slope"):
        m.meta["length"] = L
    if variant == "squeeze":
        m.meta["crawl"] = 1.2                      # stoop or crawl: room for a walker this tall
    meta_size(m)
    return m


SYSTEMS = ["limestone", "flooded", "crystal", "fungal", "lava", "ice", "painted", "mine"]


def _plan(rng, half, n):
    """Chamber centres spread over the square, the first nearest -z."""
    pts = []
    tries = 0
    while len(pts) < n and tries < 400:
        tries += 1
        p = (rng.uniform(-half + 5, half - 5), rng.uniform(-half + 5, half - 5))
        if all(math.dist(p, q) > 8.0 for q in pts):
            pts.append(p)
    pts.sort(key=lambda p: p[1])
    return pts


def _tree(pts, rng, extra=1):
    """Minimum spanning tree of the points plus a loop or two."""
    edges, inside = [], {0}
    while len(inside) < len(pts):
        best = min(((math.dist(pts[a], pts[b]), a, b) for a in inside for b in range(len(pts)) if b not in inside))
        edges.append((best[1], best[2]))
        inside.add(best[2])
    rest = sorted((math.dist(pts[a], pts[b]), a, b) for a in range(len(pts)) for b in range(a + 1, len(pts))
                  if (a, b) not in edges and (b, a) not in edges)
    edges += [(a, b) for _, a, b in rest[:extra]]
    return edges


def system(variant="limestone", seed=0, size=40.0, density=1.0):
    """A whole cave system in a size x size square: chambers joined by
    winding tunnels, an entrance tunnel out through the -z side (socket
    "entrance"), spawn sockets in every chamber and a "treasure" socket in
    the one farthest in. flooded has lakes, lava lava pools; mine is a
    worked mine of square drives, stopes and timber sets with a rail line."""
    rng = _rng("system", variant, seed)
    if variant == "mine":
        return _mine_system(rng, seed, size, density)
    style = {"flooded": "wet", "painted": "sandstone"}.get(variant, variant)
    size = max(24.0, min(96.0, size))
    half = _snap(size / 2)
    n = max(3, int(size * size / 260))
    pts = _plan(rng, half, n)
    shapes = []                                   # (x radius, y radius, z radius) of each chamber
    for _ in pts:
        r = rng.uniform(3.5, 6.0)
        shapes.append((r * rng.uniform(0.9, 1.2), rng.uniform(3.0, 4.5), r * rng.uniform(0.8, 1.1)))
    reach = [max(rr[0], rr[2]) + 0.6 for rr in shapes]
    gap = lambda a, b: math.dist(pts[a], pts[b]) - reach[a] - reach[b]  # noqa: E731  rock between two chambers
    group = list(range(len(pts)))                 # chambers that run into each other share a floor

    def root(i):
        while group[i] != i:
            i = group[i]
        return i
    for a in range(len(pts)):
        for b in range(a + 1, len(pts)):
            if gap(a, b) < 1.5:
                group[root(b)] = root(a)
    edges = _tree(pts, rng, 1 + len(pts) // 5)
    pooled = set()
    if variant in ("flooded", "lava"):            # pools go in dead ends of the tree, where they cut nothing off
        mst = edges[:len(pts) - 1]
        ends = [i for i in range(1, len(pts)) if sum(i in e for e in mst) == 1]
        pooled = set(rng.sample(ends, min(len(ends), 2 if variant == "flooded" else 1)))
        edges = mst + [e for e in edges[len(pts) - 1:] if not set(e) & pooled]
    floors = [None] * len(pts)
    for i in range(len(pts)):
        if root(i) == root(0):
            floors[i] = 0.0
    todo, keep, parent = [0], [], {0: None}
    while todo:                                   # floors step up or down along the tree, ramps no steeper than 0.4
        a = todo.pop(0)
        for e in edges:
            if a not in e:
                continue
            b = e[1] if e[0] == a else e[0]
            if b in parent:
                continue
            parent[b] = a
            if floors[b] is None:
                most = max(0.0, gap(a, b) - 1.0) * 0.4
                fl = floors[a] + rng.choice([-1.0, -0.5, 0.0, 0.5, 1.0, 1.5])
                fl = max(0.0, min(2.5, floors[a] + max(-most, min(most, fl - floors[a]))))
                fl = round(fl * 2) / 2
                for i in range(len(pts)):
                    if root(i) == root(b):
                        floors[i] = fl
            todo.append(b)
    mst = edges[:len(pts) - 1]
    for _ in range(40):                           # a tree edge too steep for its ramp: lower the higher side
        bad = [(a, b) for a, b in mst if abs(floors[a] - floors[b]) > max(0.0, gap(a, b) - 1.0) * 0.4 + 1e-6]
        if not bad:
            break
        for a, b in bad:
            hi = a if floors[a] > floors[b] else b
            fl = max(0.0, floors[hi] - 0.5)
            for i in range(len(pts)):
                if root(i) == root(hi):
                    floors[i] = fl
    for a, b in edges:                            # a loop too steep for its ramp is left out
        if abs(floors[a] - floors[b]) <= max(0.0, gap(a, b) - 1.0) * 0.4 + 1e-6:
            keep.append((a, b))
    lo_y = min(floors) - 2.0
    top = max(floors) + 9.0
    f = caves.Field((-half - CELL, lo_y, -half - CELL), (half + CELL, top, half + CELL))
    chambers, water, shore = [], [], {}
    for i, ((x, z), fl, rr) in enumerate(zip(pts, floors, shapes)):
        f.carve(caves.chamber((x, fl + rr[1] * 0.45, z), rr, fl, seed + i, 0.6, 3.0))
        if i in pooled:
            bx, bz = rr[0] * 0.5, rr[2] * 0.45
            f.carve(caves.basin((x, fl + 0.2, z), (bx, 1.6, bz), seed + 50 + i, 0.3))
            water.append((fl - 0.35, "cave_lake" if variant == "flooded" else "magma",
                          lambda px, pz, x=x, z=z, bx=bx, bz=bz: ((px - x) / (bx + 0.6)) ** 2 + ((pz - z) / (bz + 0.6)) ** 2 < 1))
            p = parent.get(i)
            d = (pts[p][0] - x, pts[p][1] - z) if p is not None else (0.0, -1.0)
            L = math.hypot(*d) or 1.0
            k = max(bx, bz) + 1.2
            shore[i] = (x + d[0] / L * k, fl, z + d[1] / L * k)   # a spawn point on the shore
        chambers.append(((x, fl, z), max(rr[0], rr[2])))
    lanes = []
    for a, b in keep:
        (xa, za), (xb, zb) = pts[a], pts[b]
        dx, dz = xb - xa, zb - za
        L = math.hypot(dx, dz) or 1.0
        ux, uz = dx / L, dz / L
        if gap(a, b) < 1.5:
            lane = [(xa, floors[a], za), (xb, floors[b], zb)]
        else:
            ea = (xa + ux * reach[a], floors[a], za + uz * reach[a])          # leaving a, still at a's floor
            eb = (xb - ux * reach[b], floors[b], zb - uz * reach[b])
            j = rng.uniform(-1.0, 1.0)
            mid = ((ea[0] + eb[0]) / 2 - uz * j, (ea[1] + eb[1]) / 2, (ea[2] + eb[2]) / 2 + ux * j)
            lane = [(xa, floors[a], za), ea, mid, eb, (xb, floors[b], zb)]
        f.carve(caves.tube(lane, rng.uniform(1.8, 2.2), seed + a * 7 + b))
        lanes.append(lane)
    x0 = _snap(pts[0][0])
    E = half
    lane = [(pts[0][0], 0.0, pts[0][1]), (x0, 0.0, -E + 2.5), (x0, 0.0, -E - 1.0)]
    f.carve(caves.tube(lane, R, seed + 99, open_ends=(False, True)))
    lanes.append(lane)
    m = _carved(f"cave_system_{variant}_{seed}", "cave", f, style, seed, [(2, -E, True)],
                wet=1.0 if variant == "flooded" else None, water=water or None, density=density,
                area=len(pts) * 70.0, lanes=lanes)
    asm.add_socket(m, "entrance", (x0, 0.0, -E), (0.0, 0.0, -1.0), part="body", kind="cave")
    far = max(range(len(pts)), key=lambda i: math.dist(pts[i], (x0, -E)))
    for i, (c, r) in enumerate(chambers):
        asm.add_socket(m, f"spawn_{i}", shore.get(i, c), (0.0, 1.0, 0.0), part="body", kind="spawn")
    x, fl, z = shore.get(far, chambers[far][0])
    asm.add_socket(m, "treasure", (x + 1.0, fl, z + 1.0), (0.0, 1.0, 0.0), part="body", kind="loot")
    m.meta.update(chambers=[{"centre": [round(c, 3) for c in p], "radius": round(r, 2), "pool": i in pooled}
                            for i, (p, r) in enumerate(chambers)], walkable=True, size=size * 1.0)
    deep = -m.parts["body"].mesh.bounds()[0][1]
    if deep > 0.05:
        m.meta["below"] = round(deep, 2)          # pool beds dug below the floor
    meta_size(m)
    return m


# --------------------------------------------------------------------------- mines

def timber_set(w=GALLERY[0], h=GALLERY[1], post=0.13):
    """Two posts and a cap with lagging boards across the top."""
    m = Mesh()
    for sx in (-1, 1):
        m.merge(box(post * 1.6, h, post * 1.6, "mine_timber", center=(sx * (w / 2 - post), h / 2, 0.0))
                .transformed(rot_z(sx * 0.04)))
    m.merge(box(w + 0.1, post * 1.8, post * 1.8, "mine_timber", center=(0.0, h - post, 0.0)))
    for dz in (-0.5, -0.25, 0.0, 0.25, 0.5):
        m.merge(box(w - 0.1, 0.04, 0.2, "planks", center=(0.0, h - post * 0.05, dz)))
    return m


def rails(L, gauge=0.6, mat="rail_rust"):
    """Narrow-gauge mine rails along +z on sleepers, from z = 0 to L."""
    m = Mesh()
    for sx in (-1, 1):
        m.merge(box(0.05, 0.08, L, mat, center=(sx * gauge / 2, 0.12, L / 2)))
    for i in range(int(L / 0.6) + 1):
        m.merge(box(gauge + 0.4, 0.08, 0.16, "sleeper", center=(0.0, 0.04, min(i * 0.6 + 0.1, L - 0.08))))
    return m


def _mine_system(rng, seed, size, density):
    size = max(24.0, min(96.0, size))
    half = _snap(size / 2)
    w, h = GALLERY
    f = caves.Field((-half - CELL, -0.5, -half - CELL), (half + CELL, 6.0, half + CELL))
    x0 = _snap(rng.uniform(-half / 3, half / 3))
    drives = [((x0, 0.0, -half - 1.0), (x0, 0.0, half - 4.0))]       # the main drive from the entrance
    for z in [_snap(-half + 8 + k * 10) for k in range(int((size - 12) / 10))]:
        side = rng.choice([-1, 1, 0])
        xa = x0 - (half - 4) if side <= 0 else x0
        xb = x0 + (half - 4) if side >= 0 else x0
        drives.append(((max(xa, -half + 4), 0.0, z), (min(xb, half - 4), 0.0, z)))
    for a, b in drives:
        f.carve(caves.gallery(a, b, w, h, seed), 0.2)
    stopes = []
    for a, b in drives[1:]:
        for x in (a[0], b[0]):
            if abs(x - x0) > 3 and rng.random() < 0.7:               # a worked-out stope at the drive's end
                c = (x, 0.0, a[2])
                f.carve(caves.chamber((c[0], 1.6, c[2]), (3.6, 3.2, 3.2), 0.0, seed + int(x * 7), 0.4), 0.6)
                stopes.append(c)
    ore = rng.choice(["vein_iron", "vein_copper", "vein_gold", "vein_silver"])
    m = _carved(f"cave_system_mine_{seed}", "cave", f, "mine", seed, [(2, -half, True)],
                swap={"vein_iron": ore}, decor=False)
    d = Mesh()
    with uv_density(1.0):
        for a, b in drives:
            L = math.dist(a, b)
            heading = math.atan2(b[0] - a[0], b[2] - a[2])
            for i in range(int(L / 2.5) + 1):
                t = min(L - 0.5, 0.8 + i * 2.5)
                p = (a[0] + math.sin(heading) * t, 0.0, a[2] + math.cos(heading) * t)
                crossing = (any(_lane_gap(p, [o]) < w / 2 + 0.8 for o in drives if o != (a, b))   # keep junctions
                            or any(math.dist(p, c) < 3.8 for c in stopes))                       # and stopes open
                if abs(p[0]) < half - 1 and abs(p[2]) < half - 1 and not crossing:
                    d.merge(timber_set(w, h).transformed(translate(*p), rot_y(heading)))
        L = drives[0][1][2] - (-half)
        d.merge(rails(L - 0.2).transformed(translate(x0, 0.0, -half + 0.1)))
        for k, c in enumerate(stopes):
            d.merge(mine_piece("ore_pile", seed + k).parts["body"].mesh.transformed(translate(c[0], 0.0, c[2] + 1.6)))
    m.add("decor", d, parent="body")
    cart = mine_piece("ore_cart", seed)
    park = (stopes[0][0], 0.0, stopes[0][2] - 1.8) if stopes else (x0, 0.0, drives[0][1][2] - 1.5)  # out of the way
    m.add("cart", cart.parts["body"].mesh, offset=park, parent="body")
    asm.add_socket(m, "entrance", (x0, 0.0, -half), (0.0, 0.0, -1.0), part="body", kind="mine")
    spots = [((a[0] + b[0]) / 2, 0.0, (a[2] + b[2]) / 2) for a, b in drives[1:]] + stopes
    for i, p in enumerate(spots):
        asm.add_socket(m, f"spawn_{i}", p, (0.0, 1.0, 0.0), part="body", kind="spawn")
    far = max(spots or [(x0, 0.0, 0.0)], key=lambda p: math.dist(p, (x0, 0.0, -half)))
    asm.add_socket(m, "treasure", far, (0.0, 1.0, 0.0), part="body", kind="loot")
    for k in range(min(8, len(drives))):
        a, b = drives[k]
        p = (a[0] + (b[0] - a[0]) * 0.3, h - 0.4, a[2] + (b[2] - a[2]) * 0.3)
        asm.add_socket(m, f"light_{k}", p, (0.0, -1.0, 0.0), part="body", kind="light")
    m.meta.update(ore=ore, walkable=True, size=size * 1.0, rails=[[x0, 0.0, -half], [x0, 0.0, drives[0][1][2]]])
    meta_size(m)
    return m


# --------------------------------------------------------------------------- entrances

ENTRANCES = ["cliff_mouth", "hillside", "sinkhole", "mine_adit", "boarded_adit"]


def entrance(variant="cliff_mouth", seed=0):
    """Ways in from the surface. The cave mouths open into a tunnel whose
    far end (socket "inside", facing +z) takes a tunnel piece's end_a or a
    system's entrance; the adits take a mine gallery. The sinkhole drops
    into a tunnel end 6 m down (meta["below"])."""
    rng = _rng("entrance", variant, seed)
    mine = variant in ("mine_adit", "boarded_adit")
    D = 8.0                                                           # depth of rock to the inside opening
    if variant == "sinkhole":
        return _sinkhole(rng, seed)
    hw = 7.0 if variant != "hillside" else 9.0
    H_ = 5.5 if variant == "hillside" else 6.5                       # rock well clear of the inside opening
    front = -2.0
    f = caves.Field((-hw - 2.0, -0.5, front - 6.0), (hw + 2.0, H_ + 3.0, D + CELL))
    cz = D * 0.55

    def hill(p):
        x, y, z = p
        if variant == "cliff_mouth":                                 # a steep face at z = front, rising behind
            face = (front + 0.4 * caves.rough(p, seed, 1.0, 2.0)) - z
            top = y - (H_ + caves.rough(p, seed + 1, 0.9, 3.0)) * (1 - max(0.0, (abs(x) - hw * 0.6) / (hw * 0.6)))
            return max(face, top, abs(x) - hw)
        k = math.sqrt((x / hw) ** 2 + ((z - cz) / D) ** 2 + (y / H_) ** 2) - 1.0
        return k * H_ * 0.7 + caves.rough(p, seed, 0.5, 2.5)

    f.carve(caves.Shape(lambda p: (max(-hill(p), -p[1]), 0.0), (-hw - 2.0, -0.5, front - 6.0),
                        (hw + 2.0, H_ + 3.0, D + 1.0)), 0.0)
    if mine:
        f.carve(caves.gallery((0.0, 0.0, front - 4.0), (0.0, 0.0, D + 1.0), GALLERY[0], GALLERY[1], seed, 0.0), 0.0)
        kind = "mine"
    else:
        # the mouth, then a plain tunnel the last few metres so the inside end matches a tunnel piece's end
        f.carve(caves.tube([(0.0, 0.0, front - 4.0), (0.3, 0.0, 1.5), (0.0, 0.0, 3.0)],
                           R * (1.25 if variant == "cliff_mouth" else 1.0), seed), 0.4)
        f.carve(caves.tube([(0.0, 0.0, 2.0), (0.0, 0.0, D - 2.5), (0.0, 0.0, D + 1.0)], R, seed + 1,
                           open_ends=(False, True)), 0.4)
        kind = "cave"
    inside = lambda c: c[2] > front + 1.2 and abs(c[0]) < 3.2 and c[1] < 3.4  # noqa: E731

    def pick(c, n):
        if inside(c):
            return ("gravel" if mine else "cave_floor") if n[1] > 0.55 else ("mine_wall" if mine else "cave_wall")
        if n[1] > 0.7:
            return "moss" if c[1] > 0.3 else ("gravel" if abs(c[0]) < 2.5 and c[2] < front + 1 else "dirt")
        if n[1] > 0.4:
            return "lichen"
        return "rock" if variant != "hillside" else "cave_wall"
    m = _model(f"cave_{variant}_{seed}", "building")
    body = caves.surface(f, pick, clip=[(2, D, False)])
    m.add("body", body)
    d = Mesh()
    with uv_density(1.0):
        if mine:
            gw, gh = GALLERY
            for z in (front - 0.3, front + 1.4):
                d.merge(timber_set(gw, gh, 0.16).transformed(translate(0.0, 0.0, z)))
            d.merge(box(gw + 1.0, 0.35, 0.35, "mine_timber", center=(0.0, gh + 0.1, front - 0.45)))
            d.merge(rails(D - front + 3.0).transformed(translate(0.0, 0.0, front - 3.0)))
            sign = Mesh()
            sign.merge(box(1.4, 0.4, 0.05, "weathered", center=(0.0, gh + 0.55, front - 0.65)))
            d.merge(sign)
            if variant == "boarded_adit":
                for k in range(5):
                    y = 0.4 + k * 0.45
                    d.merge(box(gw + 0.2, 0.22, 0.04, "weathered", center=(0.0, y, front - 0.55))
                            .transformed(rot_z(rng.uniform(-0.12, 0.12))))
                d.merge(box(0.5, 0.5, 0.05, "paint_red", center=(0.0, 1.4, front - 0.6)).transformed(rot_z(0.785)))
            else:
                d.merge(mine_piece("lamp", seed).parts["body"].mesh.transformed(translate(1.4, 0.0, front - 0.8)))
        else:
            for _ in range(rng.randrange(4, 8)):                     # boulders fallen at the mouth
                a = rng.uniform(-1.2, 1.2)
                c = (math.sin(a) * rng.uniform(2.5, 5.0), front - rng.uniform(1.0, 4.0))
                d.merge(N.rock(rng, rng.uniform(0.3, 0.8), "rock", 0.7, 0.25, 0.0, 3, 6, c))
            for _ in range(rng.randrange(3, 6)):
                x = rng.uniform(-hw * 0.8, hw * 0.8)
                d.merge(N.tuft(rng, 8, 0.5, 0.4, "moss", 0.03, 0.4, c=(x, front - rng.uniform(0.5, 3.0))))
    m.add("decor", d, parent="body")
    asm.add_socket(m, "inside", (0.0, 0.0, D), (0.0, 0.0, 1.0), part="body", kind=kind)
    asm.add_socket(m, "mouth", (0.0, 0.0, front - 2.0), (0.0, 0.0, -1.0), part="body", kind="path")
    m.meta.update(walkable=True, depth=D, not_floor=["decor"])
    meta_size(m)
    return m


def _sinkhole(rng, seed):
    depth, r = 6.0, 3.0
    half = 8.0
    f = caves.Field((-half, -depth - 1.0, -half), (half, 3.0, 8.0 + CELL))

    def air(p):
        x, y, z = p
        ground = -y                                                   # open air above the ground
        k = math.hypot(x, z) - (r + max(0.0, y) * 0.6 + caves.rough(p, seed, 0.5, 2.0) * (y < 0.2))
        pit = max(k, -depth - y)
        return min(ground, pit), None
    f.carve(caves.Shape(air, (-half, -depth - 1.0, -half), (half, 3.0, half)), 0.0)
    f.carve(caves.tube([(0.0, -depth, 0.0), (0.0, -depth, 2.0), (0.0, -depth, 8.0 - 2.5), (0.0, -depth, 9.0)], R,
                       seed, open_ends=(False, True)), 0.4)

    def pick(c, n):
        if c[1] > -0.2 and n[1] > 0.7:
            return "moss" if caves.noise3(c[0] / 3, 0, c[2] / 3, seed) > 0.5 else "dirt"
        if n[1] > 0.55:
            return "cave_floor"
        return "rock" if c[1] > -2.0 else "cave_wall"
    m = _model(f"cave_sinkhole_{seed}", "building")
    m.add("body", caves.surface(f, pick, clip=[(2, 8.0, False)]))
    d = Mesh()
    with uv_density(1.0):
        d.merge(prop("rope_ladder", seed, length=depth + 0.6).parts["body"].mesh.transformed(
            translate(-r + 0.4, -depth, 0.0), rot_y(math.pi / 2)))
        d.merge(box(0.12, 0.12, 1.2, "logs", center=(-r - 0.4, 0.06, 0.0)))
    m.add("decor", d, parent="body")
    asm.add_socket(m, "inside", (0.0, -depth, 8.0), (0.0, 0.0, 1.0), part="body", kind="cave")
    m.meta.update(below=depth, walkable=True, depth=depth, not_floor=["decor"])
    meta_size(m)
    return m


# --------------------------------------------------------------------------- crystals and fungi (assets)

CRYSTALS = ["amethyst", "quartz", "citrine", "glowing", "giant", "geode", "ice", "wall_cluster"]


def crystal_asset(variant="amethyst", seed=0, size=1.0):
    """Crystal clusters on a rock base; glowing ones light up (a "light"
    socket). The geode is a cracked-open hollow stone lined with points;
    wall_cluster grows out of a wall along +z."""
    rng = _rng("crystal", variant, seed)
    m = _model(f"cave_crystal_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    k = size * rng.uniform(0.85, 1.15)
    mat = {"amethyst": "amethyst", "quartz": "quartz", "citrine": "citrine", "glowing": "crystal_glow",
           "giant": rng.pick(["quartz", "amethyst", "crystal_glow"]), "ice": "blue_ice",
           "wall_cluster": "amethyst", "geode": "amethyst"}[variant]
    with uv_density(1.0):
        if variant == "giant":
            for j in range(rng.randrange(2, 4)):
                a, lean = rng.uniform(0, TAU), 0.15 + 0.35 * j
                h = k * (5.0 - j * 1.2)
                b.merge(crystal(h * 0.12, h, mat, 0.2).transformed(rot_y(a), rot_x(lean)))
            b.merge(N.rock(rng, k * 1.2, "rock", 0.5, 0.25, 0.0, 3, 7))
        elif variant == "geode":
            b.merge(S.lathe([(0.0, 0.0), (0.45 * k, 0.05), (0.6 * k, 0.35 * k), (0.55 * k, 0.6 * k),
                             (0.45 * k, 0.6 * k), (0.4 * k, 0.4 * k), (0.0, 0.3 * k)], 10, "geode_rind",
                            seg_mats=[None, None, None, "calcite", "amethyst", "amethyst"], follow=True))
            for j in range(10):
                a = TAU * j / 10
                c = (math.cos(a) * 0.3 * k, 0.4 * k, math.sin(a) * 0.3 * k)
                b.merge(crystal(0.04 * k, 0.18 * k, "amethyst").transformed(translate(*c), _align(
                    (-math.cos(a) * 0.8, 0.6, -math.sin(a) * 0.8))))
        elif variant == "wall_cluster":
            b.merge(crystal_cluster(rng, mat, k).transformed(rot_x(math.pi / 2)))
            m.meta["wall"] = True
        else:
            b.merge(crystal_cluster(rng, mat, k))
    if mat in ("crystal_glow",) or variant == "glowing":
        lo, hi = b.bounds()
        asm.add_socket(m, "light", (0.0, hi[1] * 0.6, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
        m.meta["glows"] = True
    if variant != "wall_cluster":
        m.parts["body"].mesh = _ground(b)
    meta_size(m)
    return m


def _ground(mesh, y=-0.04):
    lo, _ = mesh.bounds()
    return mesh.transformed(translate(0.0, y - lo[1], 0.0)) if lo[1] < y else mesh


FUNGI = ["glowcaps", "green_glowcaps", "violet_glowcaps", "giant_mushroom", "puffballs", "shelf_fungus", "glow_moss",
         "glowworms"]


def fungus(variant="glowcaps", seed=0):
    """Cave fungi. The glowing ones have a "light" socket; glowworms hang
    from a roof point and the shelf fungus sticks out of a wall along +z.
    The giant mushroom's cap sways in "sway"."""
    rng = _rng("fungus", variant, seed)
    m = _model(f"cave_{variant}_{seed}", "plant")
    b = Mesh()
    m.add("body", b)
    glows = True
    with uv_density(1.0):
        if variant in ("glowcaps", "green_glowcaps", "violet_glowcaps"):
            mat = {"glowcaps": "glowshroom", "green_glowcaps": "glowcap_green", "violet_glowcaps": "glowcap_violet"}
            b.merge(fungus_patch(rng, mat[variant], rng.uniform(0.9, 1.4)))
        elif variant == "giant_mushroom":
            h = rng.uniform(2.5, 4.0)
            b.merge(N.limb(N.bent((0.0, -0.04, 0.0), (0.0, h, 0.0), (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3))),
                           [0.3, 0.24, 0.2, 0.2, 0.22], "candle_wax", 8))
            cap = Mesh()
            cap.merge(sphere(h * 0.45, rng.pick(["glowcap_violet", "glowshroom", "mushroom_red"]), 3, 12, (0.0, 0.0, 0.0),
                             (1.0, 0.45, 1.0), hemisphere=True))
            cap.merge(cylinder(h * 0.43, h * 0.43, 0.02, "fungus", 12, "y", (0.0, 0.0, 0.0)))
            m.add("crown", cap, offset=(0.0, h, 0.0), parent="body")
            H.joint(m, "crown", "x", -0.04, 0.04)
            glows = "mushroom_red" not in {t[6] for t in cap.tris}
        elif variant == "puffballs":
            glows = False
            for _ in range(rng.randrange(4, 9)):
                a, d = rng.uniform(0, TAU), rng.uniform(0, 0.5)
                r = rng.uniform(0.06, 0.2)
                b.merge(sphere(r, "candle_wax", 3, 7, (math.cos(a) * d, r * 0.8, math.sin(a) * d), (1.0, 0.85, 1.0)))
        elif variant == "shelf_fungus":
            b.merge(shelf_cluster(rng, 1.0).transformed(rot_x(math.pi / 2)))
            m.meta["wall"] = True
        elif variant == "glow_moss":
            for _ in range(rng.randrange(3, 6)):
                c = (rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8))
                b.merge(sphere(rng.uniform(0.3, 0.6), "glow_moss", 2, 8, (c[0], -0.02, c[1]), (1.0, 0.18, 1.0),
                               hemisphere=True))
        elif variant == "glowworms":
            b.merge(_glowworms(rng, 1.2))
            m.meta["hangs"] = True
        else:
            raise ValueError(variant)
    if variant != "glowworms" and variant != "shelf_fungus":
        m.parts["body"].mesh = floor(m.parts["body"].mesh)
    if glows:
        asm.add_socket(m, "light", (0.0, -0.4 if variant == "glowworms" else 0.3, 0.0), (0.0, 1.0, 0.0),
                       part="body", kind="light")
    m.meta["glows"] = glows
    meta_size(m)
    return m


def fungus_clips(variant, seed=0):
    if variant == "giant_mushroom":
        return asm.joint_clips(lambda: fungus(variant, seed), 8, 3, "sway")
    return H.idle(lambda: fungus(variant, seed))


# --------------------------------------------------------------------------- mine gear

MINE = ["timber_set", "gallery", "shaft", "headframe", "ore_cart", "track", "winch", "ore_vein", "ore_pile",
        "dynamite_crate", "lamp", "ladder"]
ORES = ["iron", "copper", "gold", "silver", "coal", "gems"]


def mine_piece(variant="timber_set", seed=0, length=0.0, ore=""):
    """Mine gear. gallery: a timbered drive with rails along +z (length,
    end_a / end_b square openings, kind "mine"); shaft: a timbered shaft
    up from a gallery opening at its foot ("bottom") to its collar ("top")
    length metres up; headframe: the hoist over a shaft, its wheel turning
    and cage riding in "wind"; ore_cart: wheels roll in "roll"; track:
    rails (length); winch: its drum turns in "wind"; ore_vein and ore_pile
    take ore (iron, copper, gold, silver, coal, gems; "" from the seed)."""
    rng = _rng("mine", variant, seed)
    m = _model(f"cave_mine_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    ore = ore or rng.pick(ORES)
    w, h = GALLERY
    with uv_density(1.0):
        if variant == "timber_set":
            b.merge(timber_set(w, h))
        elif variant == "gallery":
            L = _snap(length or 8.0)
            f = caves.Field((-w / 2 - 1.0, -0.5, -CELL), (w / 2 + 1.0, h + 1.0, L + CELL))
            f.carve(caves.gallery((0.0, 0.0, -1.0), (0.0, 0.0, L + 1.0), w, h, seed, 0.0), 0.0)
            vein = {"iron": "vein_iron", "copper": "vein_copper", "gold": "vein_gold", "silver": "vein_silver",
                    "coal": "coal", "gems": "quartz"}[ore]
            body = caves.surface(f, caves.styler("mine", seed, swap={"vein_iron": vein}), clip=[(2, 0.0, True),
                                                                                            (2, L, False)])
            m.parts["body"].mesh = body
            d = Mesh()
            for i in range(int(L / 2.0)):
                d.merge(timber_set(w, h).transformed(translate(0.0, 0.0, 1.0 + i * 2.0)))
            d.merge(rails(L))
            m.add("decor", d, parent="body")
            asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (0.0, 0.0, -1.0), part="body", kind="mine")
            asm.add_socket(m, "end_b", (0.0, 0.0, L), (0.0, 0.0, 1.0), part="body", kind="mine")
            m.meta.update(length=L, walkable=True, ore=ore, faces="inward", not_floor=["decor"])
        elif variant == "shaft":
            depth = length or 12.0
            s = 1.2
            f = caves.Field((-s - 1.0, -0.5, -s - 1.0), (s + 1.0, depth + CELL, w / 2 + 4.0 + CELL))
            f.carve(caves.shaft((0.0, 0.0), depth + 1.0, 0.0, s), 0.0)
            f.carve(caves.gallery((0.0, 0.0, 0.0), (0.0, 0.0, s + 4.0 + 1.0), w, h, seed, 0.0), 0.3)
            body = caves.surface(f, caves.styler("mine", seed), clip=[(1, depth, False), (2, s + 4.0, False)])
            m.parts["body"].mesh = body
            d = Mesh()
            for y in range(0, int(depth), 2):                         # cribbing frames and a ladderway
                for sx in (-1, 1):
                    d.merge(box(0.16, 0.16, 2 * s, "mine_timber", center=(sx * (s - 0.08), y + 1.0, 0.0)))
                    d.merge(box(2 * s, 0.16, 0.16, "mine_timber", center=(0.0, y + 1.0, sx * (s - 0.08))))
            d.merge(mine_piece("ladder", seed, depth).parts["body"].mesh.transformed(translate(-s + 0.25, 0.0, 0.0),
                                                                                     rot_y(math.pi / 2)))
            m.add("decor", d, parent="body")
            asm.add_socket(m, "bottom", (0.0, 0.0, s + 4.0), (0.0, 0.0, 1.0), part="body", kind="mine")
            asm.add_socket(m, "top", (0.0, depth, 0.0), (0.0, 1.0, 0.0), part="body", kind="shaft")
            m.meta.update(depth=depth, walkable=True, faces="inward", not_floor=["decor"])
        elif variant == "headframe":
            H_ = 9.0
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.8, 0.0, sz * 1.8), (sx * 0.9, H_, sz * 0.9)], [0.14, 0.12], "mine_timber", 4,
                                   cap_mat="log_end"))
            for y in (2.5, 5.0, 7.5):
                t = y / H_
                r = 1.8 - 0.9 * t
                for sx in (-1, 1):
                    b.merge(box(2 * r, 0.14, 0.14, "mine_timber", center=(0.0, y, sx * r)))
                    b.merge(box(0.14, 0.14, 2 * r, "mine_timber", center=(sx * r, y, 0.0)))
            b.merge(N.limb([(0.0, 0.0, -5.0), (0.0, H_ * 0.85, -0.9)], [0.14, 0.12], "mine_timber", 4))   # back leg
            b.merge(box(2.6, 0.2, 2.6, "planks", center=(0.0, H_, 0.0)))
            b.merge(box(3.4, 0.3, 3.4, "mine_timber", center=(0.0, 0.15, 0.0)))   # the collar
            wheel = Mesh()
            wheel.merge(cylinder(1.0, 1.0, 0.12, "iron", 14, "x", (0.0, 0.0, 0.0), cap_mats=("rust", "rust")))
            wheel.merge(cylinder(0.12, 0.12, 0.4, "iron", 8, "x"))
            m.add("wheel", wheel, offset=(0.0, H_ + 1.1, 0.0), parent="body")
            H.joint(m, "wheel", "x", -math.pi, math.pi, spin=1.0)
            cage = Mesh()
            cage.merge(box(1.2, 0.08, 1.2, "galvanised", center=(0.0, 0.0, 0.0)))
            cage.merge(box(1.2, 0.08, 1.2, "galvanised", center=(0.0, 2.1, 0.0)))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    cage.merge(box(0.06, 2.1, 0.06, "galvanised", center=(sx * 0.57, 1.05, sz * 0.57)))
            cage.merge(cylinder(0.02, 0.02, H_ - 2.0, "rope", 4, "y", (0.0, 2.1 + (H_ - 2.0) / 2, 0.0)))
            m.add("cage", cage, offset=(0.0, 0.3, 0.0), parent="body")
            H.joint(m, "cage", "y", 0.0, 3.0, "slide")
            m.parts["body"].mesh = floor(b)
            asm.add_socket(m, "shaft", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), part="body", kind="shaft")
        elif variant == "ore_cart":
            body = Mesh()
            body.merge(S.lathe([(0.0, 0.0), (0.4, 0.0), (0.5, 0.6)], 4, "rust", caps=False, phase=math.pi / 4)
                       .transformed(translate(0.0, 0.25, 0.0), _scale(1.0, 1.0, 1.5)))
            body.merge(box(0.85, 0.06, 1.2, "iron", center=(0.0, 0.25, 0.0)))
            load = {"iron": "vein_iron", "copper": "vein_copper", "gold": "vein_gold", "silver": "vein_silver",
                    "coal": "coal", "gems": "quartz"}[ore]
            for _ in range(8):
                body.merge(N.rock(rng, rng.uniform(0.12, 0.2), load, 0.8, 0.25, 0.0, 3, 5,
                                  (rng.uniform(-0.3, 0.3), rng.uniform(-0.5, 0.5))).transformed(translate(0.0, 0.7, 0.0)))
            b.merge(body)
            for i, z in enumerate((-0.4, 0.4)):
                axle = Mesh()
                for sx in (-1, 1):
                    axle.merge(cylinder(0.14, 0.14, 0.06, "iron", 10, "x", (sx * 0.3, 0.0, 0.0), cap_mats=("rust", "rust")))
                axle.merge(cylinder(0.03, 0.03, 0.66, "iron", 6, "x"))
                m.add(f"axle_{i}", axle, offset=(0.0, 0.14, z), parent="body")
                H.joint(m, f"axle_{i}", "x", -math.pi, math.pi, spin=1.0)
            m.meta.update(gauge=0.6, ore=ore, vehicle=True)
            m.meta["kind"] = "vehicle"
        elif variant == "track":
            b.merge(rails(_snap(length or 4.0)))
            m.meta["length"] = _snap(length or 4.0)
        elif variant == "winch":
            for sx in (-1, 1):
                b.merge(box(0.12, 1.0, 0.8, "mine_timber", center=(sx * 0.6, 0.5, 0.0)))
            b.merge(box(1.4, 0.12, 1.0, "mine_timber", center=(0.0, 0.06, 0.0)))
            drum = Mesh()
            drum.merge(cylinder(0.28, 0.28, 1.0, "logs", 10, "x", cap_mats=("log_end", "log_end")))
            for k in range(6):
                drum.merge(cylinder(0.3, 0.3, 0.03, "rope", 10, "x", (-0.4 + k * 0.16, 0.0, 0.0)))
            drum.merge(box(0.06, 0.6, 0.06, "iron", center=(0.65, 0.3, 0.0)))
            m.add("drum", drum, offset=(0.0, 0.85, 0.0), parent="body")
            H.joint(m, "drum", "x", -math.pi, math.pi, spin=1.0)
        elif variant == "ore_vein":
            vein = {"iron": "vein_iron", "copper": "vein_copper", "gold": "vein_gold", "silver": "vein_silver",
                    "coal": "coal", "gems": "cave_wall"}[ore]
            b.merge(N.rock(rng, 1.0, vein, 0.8, 0.3, 0.0, 4, 8))
            if ore == "gems":
                for _ in range(5):
                    a = rng.uniform(0, TAU)
                    p = (math.cos(a) * 0.7, rng.uniform(0.2, 0.6), math.sin(a) * 0.7)
                    b.merge(crystal(0.05, 0.25, rng.pick(["gem_red", "gem_blue", "gem_green"])).transformed(
                        translate(*p), _align((math.cos(a), 0.4, math.sin(a)))))
            m.meta.update(ore=ore, minable=True)
        elif variant == "ore_pile":
            load = {"iron": "vein_iron", "copper": "vein_copper", "gold": "vein_gold", "silver": "vein_silver",
                    "coal": "coal", "gems": "rubble"}[ore]
            for _ in range(rng.randrange(10, 16)):
                a, d = rng.uniform(0, TAU), rng.uniform(0, 0.8)
                r = rng.uniform(0.12, 0.3)
                b.merge(N.rock(rng, r, load, 0.8, 0.25, 0.0, 3, 5, (math.cos(a) * d, math.sin(a) * d)).transformed(
                    translate(0.0, max(0.0, 0.5 - d * 0.6), 0.0)))
            m.meta["ore"] = ore
        elif variant == "dynamite_crate":
            b.merge(box(0.7, 0.4, 0.45, "crate", center=(0.0, 0.2, 0.0)))
            for k in range(3):
                b.merge(cylinder(0.035, 0.035, 0.3, "dynamite", 6, "x", (0.05, 0.44, -0.08 + k * 0.08)))
            b.merge(N.limb([(0.2, 0.44, 0.0), (0.4, 0.5, 0.2), (0.6, 0.02, 0.5)], [0.008] * 3, "rope", 3))
            m.meta["explosive"] = True
        elif variant == "lamp":
            b.merge(box(0.14, 2.0, 0.14, "mine_timber", center=(0.0, 1.0, 0.0)))
            b.merge(box(0.5, 0.08, 0.08, "iron", center=(0.25, 1.9, 0.0)))
            lamp = Mesh()
            lamp.merge(box(0.14, 0.2, 0.14, "glow", center=(0.0, -0.18, 0.0)))
            lamp.merge(cylinder(0.1, 0.02, 0.08, "rust", 4, "y", (0.0, -0.04, 0.0)))
            m.add("lantern", lamp, offset=(0.45, 1.86, 0.0), parent="body")
            H.joint(m, "lantern", "x", -0.15, 0.15)
            asm.add_socket(m, "light", (0.45, 1.68, 0.0), (0.0, -1.0, 0.0), part="body", kind="light")
        elif variant == "ladder":
            L = length or 3.0
            for sx in (-1, 1):
                b.merge(box(0.07, L, 0.07, "mine_timber", center=(sx * 0.22, L / 2, 0.0)))
            for i in range(int(L / 0.3)):
                b.merge(cylinder(0.025, 0.025, 0.44, "oak", 5, "x", (0.0, 0.25 + i * 0.3, 0.0)))
            m.meta.update(length=L, climbable=True)
        else:
            raise ValueError(variant)
    meta_size(m)
    return m


def _scale(x, y, z):
    from ..mesh import scale
    return scale(x, y, z)


def mine_clips(variant, seed=0, **params):
    build = lambda: mine_piece(variant, seed, **params)  # noqa: E731
    if variant in ("headframe", "winch"):
        return asm.joint_clips(build, 12, 8, "wind")
    if variant == "ore_cart":
        return asm.joint_clips(build, 8, 8, "roll")
    if variant == "lamp":
        return asm.joint_clips(build, 8, 4, "swing")
    return H.idle(build)


# --------------------------------------------------------------------------- props

PROPS = ["camp", "rope_ladder", "lost_explorer", "chest", "lantern", "cairn", "bones", "plank_bridge", "altar"]


def prop(variant="camp", seed=0, length=0.0):
    """Things people brought or left: an explorer's camp (fire, bedroll,
    pack; a "light" socket), a rope ladder (length, hung from its top), a
    lost explorer's bones and pack, a treasure chest whose lid opens in
    "open", a lantern, a cairn, scattered bones, a plank bridge over a
    crevice (length, end_a / end_b) and a little stone altar."""
    rng = _rng("prop", variant, seed)
    m = _model(f"cave_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "camp":
            flame = campfire(rng, b)
            m.add("flame", flame, parent="body")
            b.merge(box(0.7, 0.1, 1.8, "canvas", center=(1.4, 0.05, 0.3)).transformed(rot_y(0.2)))   # a bedroll
            b.merge(cylinder(0.14, 0.14, 0.7, "cloth_blue", 8, "x", (1.4, 0.14, 1.25)))
            b.merge(box(0.45, 0.55, 0.3, "leather", center=(-1.2, 0.28, 0.6)))   # the pack
            b.merge(cylinder(0.12, 0.12, 0.5, "rope", 8, "y", (-1.2, 0.25, 0.25)))
            asm.add_socket(m, "light", (0.0, 0.5, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
        elif variant == "rope_ladder":
            L = length or 5.0
            for sx in (-1, 1):
                b.merge(N.limb([(sx * 0.2, 0.0, 0.0), (sx * 0.21, L / 2, 0.03), (sx * 0.2, L, 0.0)], [0.015] * 3, "rope", 4))
            for i in range(int(L / 0.35)):
                b.merge(cylinder(0.02, 0.02, 0.44, "oak", 5, "x", (0.0, 0.2 + i * 0.35, 0.02)))
            b.merge(box(0.08, 0.08, 0.6, "iron", center=(0.0, L, -0.25)))
            asm.add_socket(m, "top", (0.0, L, 0.0), (0.0, 1.0, 0.0), part="body", kind="climb")
            m.meta.update(length=L, climbable=True)
        elif variant == "lost_explorer":
            b.merge(sphere(0.11, "bone", 3, 7, (0.0, 0.1, 0.5), (1.0, 0.9, 1.15)))
            for k in range(6):
                b.merge(N.limb([(-0.15, 0.05, 0.2 - k * 0.08), (0.0, 0.12, 0.2 - k * 0.08), (0.15, 0.05, 0.2 - k * 0.08)],
                               [0.012] * 3, "bone", 3))
            for sx in (-1, 1):
                b.merge(N.limb([(sx * 0.1, 0.04, -0.3), (sx * 0.15, 0.04, -0.75), (sx * 0.12, 0.04, -1.15)], [0.02] * 3,
                               "bone", 3))
            b.merge(box(0.4, 0.5, 0.25, "leather", center=(0.5, 0.25, 0.1)).transformed(rot_y(0.4)))
            b.merge(box(0.12, 0.2, 0.12, "glass", center=(-0.4, 0.1, 0.4)))
            b.merge(box(0.25, 0.02, 0.2, "parchment", center=(-0.3, 0.01, 0.0)))
            asm.add_socket(m, "loot", (0.5, 0.3, 0.1), (0.0, 1.0, 0.0), part="body", kind="loot")
        elif variant == "chest":
            b.merge(box(0.9, 0.5, 0.55, "dark_wood", center=(0.0, 0.25, 0.0)))
            for x in (-0.35, 0.35):
                b.merge(box(0.06, 0.52, 0.57, "iron", center=(x, 0.25, 0.0)))
            lid = Mesh()
            lid.merge(S.lathe([(0.0, -0.45), (0.27, -0.45), (0.27, 0.45), (0.0, 0.45)], 8, "dark_wood")
                      .transformed(rot_z(math.pi / 2), _scale(1.0, 0.8, 1.0)).transformed(translate(0.0, 0.0, 0.27)))
            lid.merge(box(0.1, 0.12, 0.04, "gold", center=(0.0, -0.02, 0.56)))
            m.add("lid", lid, offset=(0.0, 0.5, -0.27), parent="body")
            H.joint(m, "lid", "x", -1.6, 0.0)
            for _ in range(8):
                b.merge(sphere(0.04, "coin", 2, 6, (rng.uniform(-0.3, 0.3), 0.48, rng.uniform(-0.15, 0.15)),
                               (1.0, 0.3, 1.0)))
            asm.add_socket(m, "loot", (0.0, 0.5, 0.0), (0.0, 1.0, 0.0), part="body", kind="loot")
        elif variant == "lantern":
            b.merge(box(0.22, 0.04, 0.22, "iron", center=(0.0, 0.02, 0.0)))
            b.merge(box(0.18, 0.26, 0.18, "glow", center=(0.0, 0.17, 0.0)))
            b.merge(cylinder(0.14, 0.03, 0.1, "iron", 4, "y", (0.0, 0.35, 0.0)))
            b.merge(N.limb([(-0.08, 0.4, 0.0), (0.0, 0.5, 0.0), (0.08, 0.4, 0.0)], [0.008] * 3, "iron", 3))
            asm.add_socket(m, "light", (0.0, 0.2, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
        elif variant == "cairn":
            for k in range(rng.randrange(5, 8)):
                r = 0.35 * (1 - k * 0.11)
                b.merge(N.rock(rng, r, "rock", 0.55, 0.2, 0.0, 3, 6).transformed(translate(0.0, k * r * 0.9, 0.0)))
        elif variant == "bones":
            for _ in range(rng.randrange(6, 12)):
                a = rng.uniform(0, TAU)
                c = (rng.uniform(-0.8, 0.8), 0.03, rng.uniform(-0.8, 0.8))
                L = rng.uniform(0.2, 0.5)
                b.merge(N.limb([c, (c[0] + math.cos(a) * L, 0.03, c[2] + math.sin(a) * L)], [0.02, 0.018], "bone", 4))
            b.merge(sphere(0.12, "bone", 3, 7, (0.2, 0.1, -0.2), (1.2, 0.8, 1.0)))
        elif variant == "plank_bridge":
            L = length or 4.0
            for i in range(int(L / 0.25)):
                b.merge(box(1.0, 0.05, 0.22, "weathered", center=(0.0, 0.12, 0.12 + i * 0.25))
                        .transformed(rot_y(rng.uniform(-0.04, 0.04))))
            for sx in (-1, 1):
                b.merge(box(0.1, 0.1, L, "logs", center=(sx * 0.4, 0.05, L / 2)))
                b.merge(N.limb([(sx * 0.55, 0.9, 0.0), (sx * 0.55, 0.75, L / 2), (sx * 0.55, 0.9, L)], [0.015] * 3,
                               "rope", 3))
                for z in (0.0, L):
                    b.merge(box(0.08, 0.95, 0.08, "logs", center=(sx * 0.55, 0.47, z)))
            asm.add_socket(m, "end_a", (0.0, 0.15, 0.0), (0.0, 0.0, -1.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (0.0, 0.15, L), (0.0, 0.0, 1.0), part="body", kind="path")
            m.meta.update(length=L, walkable=True)
        elif variant == "altar":
            b.merge(box(1.2, 0.8, 0.7, "limestone", center=(0.0, 0.4, 0.0)))
            b.merge(box(1.4, 0.12, 0.85, "limestone", center=(0.0, 0.86, 0.0)))
            for x in (-0.5, 0.5):
                b.merge(cylinder(0.05, 0.05, 0.12, "candle_wax", 6, "y", (x, 0.98, 0.1)))
                b.merge(sphere(0.03, "fire", 2, 4, (x, 1.07, 0.1), (1.0, 1.6, 1.0)))
            b.merge(box(0.5, 0.25, 0.04, "cave_paint", center=(0.0, 0.45, 0.36)))
            asm.add_socket(m, "light", (0.0, 1.1, 0.1), (0.0, 1.0, 0.0), part="body", kind="light")
        else:
            raise ValueError(variant)
    meta_size(m)
    return m


def prop_clips(variant, seed=0, **params):
    build = lambda: prop(variant, seed, **params)  # noqa: E731
    if variant == "chest":
        return asm.joint_clips(build, 8, 6, "open")
    return H.idle(build)


# --------------------------------------------------------------------------- animals (beast rigs, folk atlas)

ANIMALS = {
    "bat": ("flyer", dict(body=(0.06, 0.05, 0.09), head=0.045, span=0.6, chord=0.18, hover=2.2, wing="bat", ears=0.05,
                          coat="fur_dark", wing_mat="membrane", eyes="eye_red", fangs=True),
            ["fur_dark", "fur_grey", "fur_black"], ("screech", "screech", "squeak", "squeak"), (0.0, 0.0)),
    "giant_bat": ("flyer", dict(body=(0.16, 0.14, 0.26), head=0.12, span=2.2, chord=0.55, hover=2.4, wing="bat",
                                ears=0.12, coat="fur_dark", wing_mat="membrane", eyes="eye_red", fangs=True),
                  ["fur_dark", "fur_black", "fur_grey"], ("screech", "screech", "screech", "screech"), (0.0, 0.0)),
    "cave_bear": ("quad", dict(length=2.0, shoulder=1.05, chest=(0.42, 0.5), hips=(0.38, 0.45), tuck=0.1, neck=0.3,
                               neck_r=0.2, neck_angle=0.2, head=0.4, head_r=0.18, snout=0.2, snout_r=0.09, leg_r=0.13,
                               paw=0.14, stance="straight", ears="round", ear=0.07, tail="stub", coat="fur",
                               eyes="eye_yellow"),
                  ["fur", "fur_dark", "fur_black"], ("growl", "roar", "growl", "roar"), (1.2, 6.5)),
    "giant_salamander": ("quad", dict(length=1.8, shoulder=0.22, chest=(0.22, 0.12), hips=(0.2, 0.11), tuck=0.0,
                                      neck=0.12, neck_r=0.12, neck_angle=0.0, head=0.3, head_r=0.13, snout=0.15,
                                      snout_r=0.1, leg_r=0.05, paw=0.08, stance="sprawl", ears=None, tail="thick",
                                      tail_len=1.0, tail_r=0.13, tail_lift=-0.05, coat="skin_pale", belly="skin_pale",
                                      eyes="eye_yellow", fangs=False),
                         ["skin_pale"], ("hiss", "hiss", "hiss", "hiss"), (0.4, 1.6)),
}


def animal(variant="bat", seed=0):
    """Cave animals on procibattle.beast rigs (in the "folk" atlas)."""
    rng = _rng("animal", variant, seed)
    plan, kw, coats, voice, speeds = ANIMALS[variant]
    cls = beast.Flyer if plan == "flyer" else beast.Quad
    spec = cls(**kw)
    spec.coat = rng.pick(coats)
    spec = spec.scaled(rng.uniform(0.9, 1.1))
    m = (beast.flyer if plan == "flyer" else beast.quadruped)(spec, f"cave_{variant}_{seed}")
    beast._finish(m)
    names = ("alert", "attack", "hurt", "die")
    m.meta.update(kind="animal", animal=variant, voice={k: (v, 1.0) for k, v in zip(names, voice)})
    if speeds[0]:
        m.meta.update(walk_speed=speeds[0], run_speed=speeds[1])
    return m


def animal_clips(variant, seed=0):
    return beast.clips(animal(variant, seed))


# --------------------------------------------------------------------------- small cave creatures (cave atlas)

CRITTERS = ["olm", "cave_fish", "cave_cricket", "cave_spider", "crayfish", "bat_roost"]


def _chain(m, rng, n, seg, r, mat, y, joint=0.35, head=None):
    """A body of n segments along -z from the head; each bends about y."""
    parent = "body"
    for i in range(n):
        s = Mesh()
        rr = r * (1 - i / (n + 1))
        s.merge(sphere(rr, mat, 3, 7, (0.0, 0.0, -seg / 2), (1.0, 0.8, seg / rr * 0.6)))
        m.add(f"seg_{i}", s, offset=(0.0, 0.0 if i else y, -seg if i else -seg * 0.3), parent=parent)
        H.joint(m, f"seg_{i}", "y", -joint, joint)
        parent = f"seg_{i}"
    return parent


def critter(variant="olm", seed=0):
    """Small cave creatures facing +z: the olm (a pale blind salamander)
    and the cave fish wriggle in "swim", the cricket hops, the spider and
    the crayfish walk; the bat roost (bats hanging from a roof point,
    meta["hangs"]) stirs in "stir"."""
    rng = _rng("critter", variant, seed)
    k = rng.uniform(0.9, 1.1)
    m = _model(f"cave_{variant}_{seed}", "creature")
    b = Mesh()
    m.add("body", b)
    clip = "walk"
    with uv_density(0.4):
        if variant == "olm":
            L = 0.3 * k
            b.merge(sphere(0.025 * k, "olm_skin", 3, 7, (0.0, 0.03, 0.03), (1.0, 0.7, 2.0)))
            for sx in (-1, 1):                                       # feathery red gills
                b.merge(sphere(0.012, "crayfish", 2, 4, (sx * 0.025, 0.035, 0.0), (1.0, 1.6, 0.6)))
                b.merge(N.limb([(sx * 0.02, 0.02, 0.0), (sx * 0.05, 0.0, -0.01)], [0.004, 0.003], "olm_skin", 3))
            _chain(m, rng, 5, L / 6, 0.022 * k, "olm_skin", 0.03, 0.3)
            clip = "swim"
        elif variant == "cave_fish":
            b.merge(sphere(0.03 * k, "cavefish", 3, 7, (0.0, 0.0, 0.0), (0.7, 1.0, 1.8)))
            m.parts["body"].offset = (0.0, 0.3, 0.0)
            last = _chain(m, rng, 3, 0.04 * k, 0.026 * k, "cavefish", 0.0, 0.35)
            tail = Mesh()
            fin(tail, [(0.0, 0.0, 0.01), (0.0, 0.035, -0.045), (0.0, -0.035, -0.045)], "cavefish")
            m.add("tail", tail, offset=(0.0, 0.0, -0.04 * k), parent=last)     # from the last segment's tip
            clip = "swim"
            m.meta["swims"] = True
        elif variant == "cave_cricket":
            b.merge(sphere(0.02 * k, "cricket", 3, 7, (0.0, 0.03, 0.0), (0.8, 0.8, 1.6)))
            for sx in (-1, 1):
                b.merge(N.limb([(sx * 0.008, 0.04, 0.03), (sx * 0.06, 0.08, 0.15), (sx * 0.1, 0.02, 0.25)], [0.0015] * 3,
                               "cricket", 3))                         # long feelers
                for z in (0.01, -0.005):
                    b.merge(N.limb([(sx * 0.01, 0.025, z), (sx * 0.035, 0.04, z), (sx * 0.045, 0.0, z)], [0.002] * 3,
                                   "cricket", 3))
                leg = Mesh()
                leg.merge(N.limb([(0.0, 0.0, 0.0), (sx * 0.02, 0.05, -0.03), (sx * 0.025, -0.02, -0.07)], [0.004, 0.003,
                                                                                                          0.002],
                                 "cricket", 3))
                m.add(f"leg_{'l' if sx < 0 else 'r'}", leg, offset=(sx * 0.012, 0.03, -0.01), parent="body")
                H.joint(m, f"leg_{'l' if sx < 0 else 'r'}", "x", -0.6, 0.2)
            clip = "hop"
        elif variant in ("cave_spider", "crayfish"):
            spider = variant == "cave_spider"
            s = (0.05 if spider else 0.06) * k
            mat = "spider_cave" if spider else "crayfish"
            if spider:
                b.merge(sphere(s * 0.6, mat, 3, 7, (0.0, s * 0.7, s * 0.5)))
                b.merge(sphere(s, mat, 3, 8, (0.0, s * 0.8, -s * 0.8), (1.0, 0.85, 1.2)))
            else:
                for i in range(5):
                    b.merge(sphere(s * (0.55 - i * 0.07), mat, 3, 7, (0.0, s * 0.4, s * 0.4 - i * s * 0.5),
                                   (1.0, 0.7, 0.8)))
                for sx in (-1, 1):                                   # claws
                    b.merge(N.limb([(sx * s * 0.3, s * 0.4, s * 0.7), (sx * s * 0.7, s * 0.4, s * 1.3),
                                    (sx * s * 0.6, s * 0.4, s * 1.9)], [s * 0.08, s * 0.12, s * 0.06], mat, 4))
                    b.merge(N.limb([(sx * s * 0.1, s * 0.5, s * 0.8), (sx * s * 0.8, s * 0.6, s * 2.6)], [s * 0.02] * 2,
                                   mat, 3))                           # feelers
            for i in range(4):
                for sx in (-1, 1):
                    name = f"leg_{i}_{'l' if sx < 0 else 'r'}"
                    leg = Mesh()
                    reach = s * (2.0 if spider else 1.0)
                    leg.merge(N.limb([(0.0, 0.0, 0.0), (sx * reach * 0.6, s * (0.8 if spider else 0.3), 0.0),
                                      (sx * reach, -s * (0.7 if spider else 0.35), 0.0)], [s * 0.06] * 3, mat, 3))
                    m.add(name, leg, offset=(sx * s * 0.3, s * (0.7 if spider else 0.4), s * (0.5 - i * 0.35)),
                          parent="body")
                    H.joint(m, name, "y", -0.3, 0.3)
            m.meta["venomous"] = spider
        elif variant == "bat_roost":
            for j in range(rng.randrange(5, 10)):
                x, z = rng.uniform(-0.6, 0.6), rng.uniform(-0.5, 0.5)
                bat = Mesh()
                bat.merge(sphere(0.05, "chitin_black", 3, 6, (0.0, -0.12, 0.0), (0.8, 1.6, 0.8)))    # wrapped wings
                bat.merge(sphere(0.03, "chitin_black", 2, 6, (0.0, -0.24, 0.0)))
                bat.merge(cylinder(0.004, 0.004, 0.04, "bone", 3, "y", (0.0, -0.02, 0.0)))
                m.add(f"bat_{j}", bat, offset=(x, 0.0, z), parent="body")
                H.joint(m, f"bat_{j}", "z", -0.15, 0.15)
            b.merge(box(0.02, 0.02, 0.02, "chitin_black", center=(0.0, -0.01, 0.0)))
            m.meta["hangs"] = True
            clip = "stir"
        else:
            raise ValueError(variant)
    m.meta.update(animal=variant, clip=clip)
    meta_size(m)
    return m


def critter_clips(variant, seed=0):
    m = critter(variant, seed)
    fps = {"hop": 8, "swim": 6, "stir": 3}.get(m.meta["clip"], 8)
    return asm.joint_clips(lambda: critter(variant, seed), 8, fps, m.meta["clip"])


# --------------------------------------------------------------------------- ground tiles

GROUNDS = ["cave_floor", "cave_mud", "guano", "cave_sand", "gravel", "calcite", "basalt", "blue_ice", "lava_crust",
           "cave_pool"]


def ground(variant="cave_floor", seed=0):
    """An 8 x 8 m tile, its top at y = 0.05. lava_crust has glowing cracks;
    cave_pool is water (meta["water"])."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    with uv_density(1.0):
        N.ground_tile(m, variant, 0.05, 4.0 if variant == "cave_pool" else 2.0)
        if variant == "lava_crust":
            for _ in range(rng.randrange(4, 8)):
                a = rng.uniform(0, TAU)
                c = (rng.uniform(-3, 3), rng.uniform(-3, 3))
                L = rng.uniform(1.0, 3.0)
                k = lambda v: max(-3.8, min(3.8, v))      # noqa: E731  cracks stay on the tile
                pts = [(c[0], 0.052, c[1]), (k(c[0] + math.cos(a) * L * 0.5 + rng.uniform(-0.3, 0.3)), 0.052,
                                             k(c[1] + math.sin(a) * L * 0.5)), (k(c[0] + math.cos(a) * L), 0.052,
                                                                              k(c[1] + math.sin(a) * L))]
                N.strip(pts, [0.12, 0.18, 0.05], "magma", (math.sin(a), 0.0, -math.cos(a)), m)
        elif variant in ("guano", "cave_floor", "gravel"):
            for _ in range(rng.randrange(3, 7)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.rock(rng, rng.uniform(0.08, 0.25), "rubble", 0.6, 0.25, 0.0, 3, 5, c),
                        translate(0.0, 0.05, 0.0))
    return H.one(f"cave_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0], water=variant == "cave_pool")


# --------------------------------------------------------------------------- register

_SIZE = {"size": Param(0.0, 0.0, 60.0, "width in metres (0: its own)"),
         "exits": Param(2, 0, 4, "openings through the sides: -z, +z, +x, -x in that order")}
register("cave", "cavern", cavern, CAVERNS, ("cave", "building", "walkable"), LAYOUT, params=_SIZE,
         doc="one cavern (grotto, hall, lake, geode, fungal, lava, ice, painted) with tunnel exits")
register("cave", "tunnel", tunnel, TUNNELS, ("cave", "building", "walkable"), LAYOUT,
         params={"length": Param(0.0, 0.0, 40.0, "length in metres (0: 8 m)"),
                 "rise": Param(2.0, -6.0, 6.0, "the slope's climb in metres"),
                 "hand": Param("left", choices=["left", "right"], doc="which way the bend turns"),
                 "style": Param("limestone", choices=list(caves.STYLES), doc="rock and floor materials")},
         doc="tunnel pieces that join edge to edge: straight, bend, slope, fork, crossing, squeeze, dead end, stream")
register("cave", "system", system, SYSTEMS, ("cave", "building", "walkable", "level"), LAYOUT,
         params={"size": Param(40.0, 24.0, 96.0, "side of the square in metres"),
                 "density": Param(1.0, 0.0, 3.0, "more or fewer formations")},
         doc="whole cave systems: chambers, winding tunnels, an entrance, spawn and treasure sockets; or a worked mine")
register("cave", "entrance", entrance, ENTRANCES, ("cave", "building"), LAYOUT,
         doc="a cave mouth in a cliff or a hillside, a sinkhole, a mine adit (open or boarded up)")
register("cave", "formation", formation, FORMATIONS, ("cave", "prop", "rock"), LAYOUT,
         params={"height": Param(0.0, 0.0, 10.0, "height in metres (0: from the seed)")},
         doc="stalagmites, stalactites, columns, flowstone, curtains, straws, rimstone pools, boulders, ice, basalt")
register("cave", "crystal", crystal_asset, CRYSTALS, ("cave", "prop", "mineral"), LAYOUT,
         params={"size": Param(1.0, 0.2, 4.0, "scale")}, doc="crystal clusters, a giant crystal, a geode")
register("cave", "fungus", fungus, FUNGI, ("cave", "plant", "vegetation"), LAYOUT, clips=fungus_clips,
         doc="glowing mushrooms, a giant mushroom, puffballs, shelf fungus, glowing moss, glowworms")
register("cave", "mine", mine_piece, MINE, ("cave", "prop", "mine"), LAYOUT, clips=mine_clips,
         params={"length": Param(0.0, 0.0, 60.0, "gallery or track length, shaft depth, ladder height (0: its own)"),
                 "ore": Param("", choices=[""] + ORES, doc="the ore (empty: from the seed)")},
         doc="timber sets, galleries, a shaft, a headframe, an ore cart, track, a winch, ore, dynamite, a lamp, a ladder")
register("cave", "prop", prop, PROPS, ("cave", "prop"), LAYOUT, clips=prop_clips,
         params={"length": Param(0.0, 0.0, 30.0, "rope ladder or bridge length (0: its own)")},
         doc="an explorer's camp, a rope ladder, a lost explorer, a chest, a lantern, a cairn, bones, a bridge, an altar")
register("cave", "animal", animal, list(ANIMALS), ("cave", "animal", "creature"), "folk", clips=animal_clips,
         doc="a bat, a giant bat, a cave bear and a giant salamander on beast rigs")
register("cave", "critter", critter, CRITTERS, ("cave", "animal", "creature"), LAYOUT, clips=critter_clips,
         doc="an olm, a cave fish, a cave cricket, a cave spider, a crayfish and a bat roost")
register("cave", "ground", ground, GROUNDS, ("cave", "tile"), LAYOUT)
