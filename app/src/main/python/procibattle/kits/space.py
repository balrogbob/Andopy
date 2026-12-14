"""Space kit (the "space" atlas): low-poly planets and stars, asteroids and
asteroid fields, space stations, warp gates, small things that float about,
and whole star systems laid out as one scene. Needs numpy.

    p = registry.build("space/planet", "terran", 3)            # biomes on facets, clouds, rings
    s = registry.build("space/station", "ring", 1)             # the ring spins (clip "spin")
    g = registry.build("space/warp_gate", "ring", 2)           # the field swirls (clip "active")
    f = registry.build("space/asteroid_field", "belt", 4)      # meta["field"]["rocks"] to instance
    sys = registry.build("space/system", "random", 7)          # procibattle.galaxy.system(7) as a scene

Sizes are in metres for stations, gates, asteroids and props (ships fly
through a gate along +z, dock where meta["station"]["docks"] says); planets
and stars take `size` (their radius in scene units), as they are drawn far
smaller than life. Station and gate names are invented.
"""

import math
from functools import lru_cache

import numpy as np

from .. import galaxy as G
from .. import space as S
from ..assembly import box_collider
from ..mesh import Mesh, Model, box, compose, cylinder, rot_x, rot_y, rot_z, translate, uv_density
from ..mesh import scale as mscale
from ..noise import rng_for
from ..registry import Param, register

LAYOUT = "space"
ASTEROIDS = ["rocky", "carbon", "metallic", "icy", "crystal", "mined"]
FIELDS = ["belt", "cluster", "ice_field", "debris", "crystal_field"]
PROPS = ["beacon", "nav_buoy", "satellite", "relay", "mine", "cargo_pod", "debris", "probe"]
SYSTEMS = ["random"] + S.STAR_KINDS


# --------------------------------------------------------------------------- shapes


def _ico(detail):
    return S.icosphere(detail)


def _faces(mesh, verts, faces, mats, outward=(0.0, 0.0, 0.0)):
    for (a, b, c), mat in zip(faces, mats):
        mesh.poly([verts[a], verts[b], verts[c]], mat, outward=outward)
    return mesh


def torus(R, r, seg=24, sides=8, mats="hab_module", axis="y"):
    """A ring of radius R, tube radius r, round `axis`."""
    m = Mesh()
    for i in range(seg):
        a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        for j in range(sides):
            b0, b1 = 2 * math.pi * j / sides, 2 * math.pi * (j + 1) / sides
            pts = []
            for a, b in ((a0, b0), (a1, b0), (a1, b1), (a0, b1)):
                rr = R + r * math.cos(b)
                pts.append((rr * math.cos(a), r * math.sin(b), rr * math.sin(a)))
            centre = (R * math.cos((a0 + a1) / 2), 0.0, R * math.sin((a0 + a1) / 2))
            mat = mats if isinstance(mats, str) else mats[j % len(mats)]
            m.poly(pts, mat, outward=centre)
    return _turn_axis(m, axis)


def _turn_axis(m, axis):
    if axis == "y":
        return m
    return m.transformed(rot_x(math.pi / 2)) if axis == "z" else m.transformed(rot_z(math.pi / 2))


def annulus(r0, r1, seg=32, mat="ring_dust", y=0.0, both=True, bands=1):
    """A flat ring in the x-z plane; the tile's u runs across it (r0 to r1)."""
    m = Mesh()
    for k in range(bands):
        ra, rb = r0 + (r1 - r0) * k / bands, r0 + (r1 - r0) * (k + 1) / bands
        ua, ub = k / bands, (k + 1) / bands
        for i in range(seg):
            a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
            pts = [(ra * math.cos(a0), y, ra * math.sin(a0)), (rb * math.cos(a0), y, rb * math.sin(a0)),
                   (rb * math.cos(a1), y, rb * math.sin(a1)), (ra * math.cos(a1), y, ra * math.sin(a1))]
            uvs = [(ua, 0.0), (ub, 0.0), (ub, 1.0), (ua, 1.0)]
            m.poly(pts, mat, outward=(0.0, y - 1.0, 0.0), uvs=uvs)
            if both:
                m.poly(pts[::-1], mat, outward=(0.0, y + 1.0, 0.0), uvs=uvs[::-1])
    return m


def disc(r, seg=24, mat="gate_energy", both=True):
    """A flat disc in the x-y plane (facing +z, and -z if both)."""
    m = Mesh()
    pts = [(r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), 0.0) for i in range(seg)]
    uvs = [(0.5 + 0.5 * math.cos(2 * math.pi * i / seg), 0.5 + 0.5 * math.sin(2 * math.pi * i / seg))
           for i in range(seg)]
    m.poly(pts, mat, outward=(0.0, 0.0, -1.0), uvs=uvs)
    if both:
        m.poly(pts[::-1], mat, outward=(0.0, 0.0, 1.0), uvs=uvs[::-1])
    return m


def dish(r, depth, mats=("white_paint", "gunmetal"), seg=14, rings=4):
    """A parabolic dish opening towards +z, its rim at z = depth."""
    m = Mesh()
    for k in range(rings):
        t0, t1 = k / rings, (k + 1) / rings
        for i in range(seg):
            a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
            pts = [(r * t * math.cos(a), r * t * math.sin(a), depth * t * t) for t, a in
                   ((t0, a0), (t1, a0), (t1, a1), (t0, a1))]
            m.poly(pts, mats[0], outward=(0.0, 0.0, depth * 2 + r))
            m.poly(pts[::-1], mats[1], outward=(0.0, 0.0, -r))
    m.merge(cylinder(r * 0.04, r * 0.04, depth * 1.6, "gunmetal", 6, "z", (0.0, 0.0, depth * 0.8)))
    return m


def truss_beam(a, b, w=1.2, mat="truss"):
    """A square open-lattice beam from a to b (cut-out faces, both sides)."""
    a, b = np.array(a, float), np.array(b, float)
    d = b - a
    L = float(np.linalg.norm(d))
    m = Mesh()
    with uv_density(w):
        core = box(w, w, L, mat, center=(0.0, 0.0, L / 2))
    m.merge(core)
    m.tris += [(a_, c_, b_, ua, uc, ub, mt) for a_, b_, c_, ua, ub, uc, mt in core.tris]  # seen from inside too
    yaw = math.atan2(d[0], d[2])
    pitch = -math.atan2(d[1], math.hypot(d[0], d[2]))
    return m.transformed(translate(*a), rot_y(yaw), rot_x(pitch))


def _lamp(mesh, pos, mat="lamp_red", s=0.5):
    mesh.merge(box(s, s, s, mat, center=pos))


def _solar_wing(length, width, mat="solar_panel"):
    """A solar array along +x: a truss spine and panels either side."""
    m = Mesh()
    m.merge(truss_beam((0.0, 0.0, 0.0), (length, 0.0, 0.0), 0.6))
    n = max(1, int(length // (width * 1.1)))
    step = length / n
    for i in range(n):
        x = step * (i + 0.5)
        for s_ in (-1, 1):
            m.merge(box(step * 0.92, 0.12, width, {"top": mat, "bottom": "radiator", "default": "gunmetal"},
                        center=(x, 0.0, s_ * (width / 2 + 0.5))))
    return m


def _module(r, length, mat="hab_module", axis="z", centre=(0.0, 0.0, 0.0), sides=10, ends="hull_plate_dark"):
    return cylinder(r, r, length, mat, sides, axis, centre, cap_mats=(ends, ends))


# --------------------------------------------------------------------------- planets and stars


@lru_cache(maxsize=16)
def _planet(kind, seed):
    return S.planet(kind, seed)


def planet(variant="terran", seed=0, size=50.0, detail=3, clouds=True, rings=-1):
    """A planet of a space.PLANET_KINDS kind as low-poly facets, each in its biome's
    material, the land raised a little; a cloud shell of loose facets above, and
    rings (rings=-1: as the planet has them). Parts: axis (tilted), surface, clouds,
    rings. Clip "spin" turns it."""
    p = _planet(variant, seed)
    detail = int(max(1, min(5, detail)))
    verts, faces = _ico(detail)
    sea = p.k.get("sea") or 0.0
    relief = p.k.get("relief", 0.0) if not p.gas else 0.0
    if relief:
        rank = p.fields(verts)["rank"]
        lift = np.clip(rank - sea, 0, None) / max(1.0 - sea, 1e-6)
        vpos = verts * (1.0 + relief * lift)[:, None] * size
    else:
        vpos = verts * size
    cent = S._unit(verts[faces].mean(1))
    f = p.fields(cent)
    mats = [S.BIOMES[int(b)] for b in f["biome"]]
    m = Model(f"planet_{variant}_{seed}", {"atlas": LAYOUT, "kind": "planet"})
    m.add("axis", Mesh(), rot=(0.0, 0.0, math.radians(p.tilt)))
    with uv_density(size * 0.35):
        surf = _faces(Mesh(), [tuple(v) for v in vpos], faces, mats)
    m.add("surface", surf, parent="axis")
    if clouds and p.cloud_cover:
        cv, cf = _ico(max(1, min(detail - 1, 3)))
        cc = S._unit(cv[cf].mean(1))
        cover = p.cloud_cover_at(cc)
        keep = cover > 0.6
        mat = {"lava": "ash_cloud", "toxic": "toxic_cloud"}.get(variant, "cloud")
        r = size * (1.0 + relief + 0.035)
        with uv_density(size * 0.5):
            cm = Mesh()
            for (a, b, c), k in zip(cf, keep):
                if k:
                    cm.poly([tuple(cv[a] * r), tuple(cv[b] * r), tuple(cv[c] * r)], mat, outward=(0.0, 0.0, 0.0))
        m.add("clouds", cm, parent="axis")
    has_rings = p.rings is not None if rings == -1 else bool(rings)
    if has_rings:
        rr = p.rings or {"inner": 1.4, "outer": 2.2}
        mat = "ring_ice" if variant in ("ice_giant", "ice", "crystal") else "ring_dust"
        m.add("rings", annulus(size * rr["inner"], size * rr["outer"], 48, mat, bands=2), parent="axis")
    info = p.info()
    info.pop("biomes", None)
    m.meta["planet"] = dict(info, size=size, biomes=p.biome_share(1500) if not p.gas else {},
                            atmosphere_colour=list(p.atmosphere) if p.atmosphere else None)
    return m


def planet_clips(variant, seed):
    frames = []
    for k in range(8):
        m = planet(variant, seed)
        m.parts["surface"].rot = (0.0, 2 * math.pi * k / 8, 0.0)
        if "clouds" in m.parts:
            m.parts["clouds"].rot = (0.0, 2 * math.pi * k / 8 * 1.0, 0.0)
        frames.append(m)
    return {"spin": {"models": frames, "fps": 2, "loop": True, "rigid": True}}


def star(variant="yellow", seed=0, size=60.0, detail=3):
    """A star: a glowing (unlit) sphere in its class's colour; a neutron star has
    its two beams. meta["star"] has its class, temperature, colour and light."""
    st = S.star(variant, seed)
    verts, faces = _ico(int(max(1, min(4, detail))))
    rng = rng_for("star-model", variant, seed)
    bump = 1.0 + rng.uniform(-0.01, 0.01, len(verts))
    m = Model(f"star_{variant}_{seed}", {"atlas": LAYOUT, "kind": "star"})
    with uv_density(size * 0.4):
        mesh = _faces(Mesh(), [tuple(v * size * b) for v, b in zip(verts, bump)], faces, [st.material] * len(faces))
    m.add("body", mesh)
    if variant == "neutron":
        cone = cylinder(size * 0.2, size * 1.6, size * 8, "gate_energy", 10, "y", (0.0, size * 5, 0.0),
                        cap_mats=("gate_energy", "gate_energy"))
        beam = Mesh().merge(cone).merge(cone, mscale(1.0, -1.0, 1.0))
        m.add("beams", beam, rot=(0.0, 0.0, 0.35))
    m.meta["star"] = {"kind": variant, "kelvin": st.kelvin, "colour": list(st.colour), "radius_suns": st.radius,
                      "luminosity": st.luminosity, "size": size}
    m.meta["lights"] = [{"pos": [0.0, 0.0, 0.0], "colour": [c / 255 for c in st.colour], "range": size * 60,
                         "intensity": 2.0}]
    return m


# --------------------------------------------------------------------------- asteroids


def _rock_mesh(kind, seed, size, detail=2, crater=True):
    rng = rng_for("asteroid", kind, seed)
    nz = S.Noise3(int(rng.integers(1 << 30)))
    verts, faces = _ico(detail)
    stretch = np.array([1.0, rng.uniform(0.55, 0.9), rng.uniform(0.5, 0.85)])
    h = 1.0 + nz.fbm(verts * 1.3, 4) * 0.7 + nz.ridged(verts * 2.0, 2) * 0.12
    if crater:
        for _ in range(int(rng.integers(2, 6))):
            c = S._unit(rng.normal(size=3))
            r = rng.uniform(0.25, 0.6)
            ang = np.arccos(np.clip(verts @ c, -1, 1)) / r
            h -= np.where(ang < 1, 0.18 * (1 - ang ** 2), 0.0)
    pos = verts * stretch * h[:, None] * size / 2
    cent = S._unit(verts[faces].mean(1))
    tone = nz.fbm(cent * 2.5 + 7, 3)
    mats = {"rocky": ("rock_grey", "regolith"), "carbon": ("rock_dark", "regolith"),
            "metallic": ("metal_ore", "rock_dark"), "icy": ("ice_rock", "frost"),
            "crystal": ("rock_dark", "crystal"), "mined": ("rock_grey", "regolith")}[kind]
    picks = [mats[1] if t > 0.08 else mats[0] for t in tone]
    with uv_density(max(size * 0.3, 1.0)):
        mesh = _faces(Mesh(), [tuple(p) for p in pos], faces, picks)
    return mesh, pos, cent


def asteroid(variant="rocky", seed=0, size=12.0, detail=2):
    """A lumpy, cratered rock `size` metres across: rocky, carbon (dark), metallic
    (ore veins), icy, crystal (glowing crystals growing out) or mined (a drilling
    rig on it: part "rig")."""
    mesh, pos, cent = _rock_mesh(variant, seed, size, int(max(1, min(3, detail))))
    rng = rng_for("asteroid-extra", variant, seed)
    m = Model(f"asteroid_{variant}_{seed}", {"atlas": LAYOUT, "kind": "asteroid"})
    m.add("rock", mesh)
    if variant == "crystal":
        cm = Mesh()
        for _ in range(int(rng.integers(6, 14))):
            i = int(rng.integers(len(pos)))
            p = pos[i]
            n = S._unit(p)
            length, r = size * rng.uniform(0.15, 0.4), size * rng.uniform(0.03, 0.07)
            spike = cylinder(r, r * 0.15, length, ("crystal_glow" if rng.random() < 0.6 else "crystal"), 5, "y",
                             (0.0, length / 2, 0.0), cap_mats=("crystal", "crystal_glow"))
            yaw, pitch = math.atan2(n[0], n[2]), math.acos(np.clip(n[1], -1, 1))
            cm.merge(spike, compose(translate(*(p * 0.92)), rot_y(yaw), rot_x(pitch)))
        m.add("crystals", cm)
    if variant == "mined":
        top = pos[np.argmax(pos[:, 1])]
        rig = Mesh()
        y0 = float(top[1]) - 0.3
        rig.merge(box(size * 0.3, size * 0.12, size * 0.3, "hull_plate", center=(0.0, y0 + size * 0.06, 0.0)))
        rig.merge(truss_beam((0.0, y0, 0.0), (0.0, y0 + size * 0.5, 0.0), size * 0.06))
        rig.merge(cylinder(size * 0.05, size * 0.02, size * 0.3, "steel", 6, "y", (size * 0.12, y0 - size * 0.1, 0.0)))
        rig.merge(_solar_wing(size * 0.35, size * 0.1).transformed(translate(size * 0.15, y0 + size * 0.3, 0.0)))
        _lamp(rig, (0.0, y0 + size * 0.52, 0.0), "lamp_red", size * 0.03)
        _lamp(rig, (-size * 0.12, y0 + size * 0.13, size * 0.12), "lamp_amber", size * 0.025)
        m.add("rig", rig, offset=(float(top[0]), 0.0, float(top[2])))
    lo, hi = mesh.bounds()
    box_collider(m, "rock", lo, hi)
    m.meta["asteroid"] = {"kind": variant, "size": size, "ore": {"metallic": "metal", "icy": "water",
                                                                  "crystal": "crystal", "carbon": "carbon"}
                          .get(variant, "silicates")}
    return m


# --------------------------------------------------------------------------- fields


def _debris_piece(seed, size):
    rng = rng_for("debris", seed)
    m = Mesh()
    k = int(rng.integers(4))
    if k == 0:  # a bent hull plate
        m.merge(box(size, size * 0.06, size * 0.6, {"top": "hull_plate", "bottom": "pipe_run", "default": "rust"}))
        m.merge(box(size * 0.5, size * 0.06, size * 0.5, "hull_plate_dark", center=(size * 0.6, size * 0.15, 0.0))
                .transformed(rot_z(0.5)))
    elif k == 1:  # a broken girder
        m.merge(truss_beam((0, 0, 0), (size, size * 0.2, 0), size * 0.12))
    elif k == 2:  # a lost container
        m.merge(box(size * 0.4, size * 0.4, size * 0.9, rng.choice(["container_blue", "container_red",
                                                                    "container_green"])))
    else:  # a tank torn open
        m.merge(cylinder(size * 0.25, size * 0.25, size * 0.7, "hull_plate", 8, "x", cap_mats=("rust", "dead_panel")))
    return m


def asteroid_field(variant="belt", seed=0, count=40, radius=200.0, size=10.0):
    """Rocks scattered through `radius` metres: belt (a slab of a belt, thick in the
    middle), cluster (a ball), ice_field (icy rocks, spread thin), debris (wreckage:
    plates, girders, containers, tanks) or crystal_field. A handful of rock shapes are
    reused, turned and scaled; meta["field"]["rocks"] lists each (variant, seed, pos,
    rot, scale) for games that instance them, and their colliding radius."""
    rng = rng_for("field", variant, seed)
    kinds = {"belt": ["rocky", "carbon", "metallic"], "cluster": ["rocky", "carbon"], "ice_field": ["icy"],
             "debris": ["debris"], "crystal_field": ["crystal", "carbon"]}[variant]
    shapes = [(kinds[i % len(kinds)], int(rng.integers(1 << 20))) for i in range(6)]
    meshes = {}
    for kind, s in shapes:
        if kind == "debris":
            meshes[(kind, s)] = _debris_piece(s, 1.0)
        elif kind == "crystal":
            meshes[(kind, s)] = asteroid("crystal", s, 1.0, 1).world_mesh()
        else:
            meshes[(kind, s)] = _rock_mesh(kind, s, 1.0, 1)[0]
    m = Model(f"field_{variant}_{seed}", {"atlas": LAYOUT, "kind": "asteroid_field"})
    rocks, parts = [], {}
    tries = 0
    while len(rocks) < count and tries < count * 30:
        tries += 1
        if variant == "belt":
            p = np.array([rng.uniform(-1, 1), rng.normal(0, 0.12), rng.uniform(-1, 1)]) * radius
            if rng.random() > math.exp(-(p[2] / radius) ** 2 * 1.5):
                continue
        elif variant == "cluster":
            p = rng.normal(0, 0.4, 3) * radius
        else:
            p = rng.uniform(-1, 1, 3) * np.array([1.0, 0.35, 1.0]) * radius
        sc = size * float(rng.lognormal(0, 0.5)) * (0.5 if variant == "debris" else 1.0)
        if any(np.linalg.norm(p - np.array(r["pos"])) < (sc + r["scale"]) * 0.6 for r in rocks):
            continue
        kind, s = shapes[int(rng.integers(len(shapes)))]
        rot = tuple(float(v) for v in rng.uniform(0, 2 * math.pi, 3))
        rocks.append({"variant": kind, "seed": s, "pos": [round(float(v), 2) for v in p],
                      "rot": [round(v, 3) for v in rot], "scale": round(sc, 2), "radius": round(sc * 0.55, 2)})
        chunk = f"rocks_{int((p[0] + radius) // (radius * 0.67))}_{int((p[2] + radius) // (radius * 0.67))}"
        parts.setdefault(chunk, Mesh()).merge(meshes[(kind, s)],
                                              compose(translate(*p), rot_y(rot[1]), rot_x(rot[0]), rot_z(rot[2]),
                                                      mscale(sc)))
    for name in sorted(parts):
        m.add(name, parts[name])
    m.meta["field"] = {"kind": variant, "radius": radius, "rocks": rocks}
    return m


# --------------------------------------------------------------------------- stations


def _name(rng):
    from ..names import Names
    n = Names(int(rng.integers(1 << 30)), "grand")
    return f"{n.word().capitalize()} {['Station', 'Port', 'Hold', 'Reach', 'Spire'][int(rng.integers(5))]}"


def _dock(m, docks, pos, direction, part="docks"):
    """A docking collar at pos facing `direction` (a unit axis), lit."""
    d = np.array(direction, float)
    mesh = Mesh()
    collar = cylinder(2.4, 2.4, 2.5, "gunmetal", 10, "z", (0.0, 0.0, 1.25),
                      cap_mats=("airlock_door", "hull_plate_dark"))
    mesh.merge(collar)
    mesh.merge(annulus(2.5, 3.4, 16, "dock_lights", both=True).transformed(rot_x(math.pi / 2), translate(0, 0, 0)))
    yaw, pitch = math.atan2(d[0], d[2]), -math.asin(max(-1.0, min(1.0, d[1])))
    mat = compose(translate(*pos), rot_y(yaw), rot_x(pitch))
    if part not in m.parts:
        m.add(part, Mesh())
    m.parts[part].mesh.merge(mesh, mat)
    tip = np.array(pos) + d * 2.5
    docks.append({"pos": [round(float(v), 2) for v in tip], "dir": [round(float(v), 3) for v in d]})


def _ring_station(m, rng, docks, lights, rust=False):
    R = float(rng.uniform(38, 55))
    hub = Mesh()
    hub.merge(_module(7, 30, "hull_plate", "y", (0.0, 0.0, 0.0), 12))
    hub.merge(_module(4, 14, "hab_module", "y", (0.0, 20.0, 0.0)))
    hub.merge(_module(4, 10, "pipe_run", "y", (0.0, -18.0, 0.0)))
    for s_ in (-1, 1):
        hub.merge(_solar_wing(26, 5).transformed(translate(0.0, -20.0, 0.0), rot_y(0 if s_ > 0 else math.pi),
                                                 translate(4.5, 0.0, 0.0)))
    m.add("hub", hub)
    ring = Mesh()
    seg = 24
    ring.merge(torus(R, 5.5, seg, 8, ["hab_module", "station_windows", "hab_module", "hull_plate",
                                     "hull_plate", "hull_plate", "hab_module", "hab_module"]))
    for k in range(4):
        a = k * math.pi / 2 + math.pi / 4
        ring.merge(truss_beam((7 * math.cos(a), 0, 7 * math.sin(a)), ((R - 5) * math.cos(a), 0, (R - 5) * math.sin(a)),
                              2.2))
        ring.merge(_module(1.6, R - 12, "hull_plate", "x", ((R / 2 + 1), 0.0, 0.0), 8)
                   .transformed(rot_y(-a)))
    for k in range(seg):
        a = 2 * math.pi * k / seg
        if k % 3 == 0:
            _lamp(ring, ((R + 5.6) * math.cos(a), 0.0, (R + 5.6) * math.sin(a)),
                  "lamp_white" if k % 2 else "lamp_red", 0.8)
    m.add("ring", ring)
    _dock(m, docks, (0.0, 27.5, 0.0), (0, 1, 0))
    _dock(m, docks, (0.0, -24.0, 0.0), (0, -1, 0))
    lights.append({"pos": [0.0, 30.0, 0.0], "colour": [1.0, 0.95, 0.85], "range": 80.0, "intensity": 1.0})
    return R + 6


def _spindle(m, rng, docks, lights, broken=False):
    n = int(rng.integers(4, 7))
    z = 0.0
    core = Mesh()
    wings = Mesh()
    lengths = []
    for i in range(n):
        L = float(rng.uniform(10, 22))
        lengths.append((z, L))
        kind = rng.choice(["hab", "truss", "tank", "hab"])
        if broken and rng.random() < 0.3 and 0 < i < n - 1:
            core.merge(truss_beam((0, 0, z), (0, 0, z + L * 0.5), 2.0))  # snapped off
            z += L
            continue
        mat = "dead_panel" if broken else "hab_module"
        if kind == "hab":
            r = float(rng.uniform(5, 8))
            core.merge(_module(r, L, mat, "z", (0.0, 0.0, z + L / 2), 12))
            core.merge(_module(r + 0.3, 1.2, "station_windows" if not broken else "rust", "z",
                               (0.0, 0.0, z + L * 0.5), 12))
        elif kind == "tank":
            for a in range(4):
                ang = a * math.pi / 2
                core.merge(_module(2.6, L * 0.9, "hull_plate" if not broken else "rust", "z",
                                   (3.6 * math.cos(ang), 3.6 * math.sin(ang), z + L / 2), 8))
            core.merge(truss_beam((0, 0, z), (0, 0, z + L), 2.4))
        else:
            core.merge(truss_beam((0, 0, z), (0, 0, z + L), 3.0))
            if not (broken and rng.random() < 0.5):
                for s_ in (-1, 1):
                    wings.merge(_solar_wing(float(rng.uniform(18, 30)), 5.0).transformed(
                        translate(0.0, 0.0, z + L / 2), rot_z(0 if s_ > 0 else math.pi), translate(1.5, 0.0, 0.0)))
        if not broken and rng.random() < 0.5:
            wings.merge(box(1.0, 14, L * 0.6, "radiator", center=(0.0, 12.0, z + L / 2)))
        z += L
    m.add("core", core.transformed(translate(0.0, 0.0, -z / 2)))
    m.add("arrays", wings.transformed(translate(0.0, 0.0, -z / 2)))
    if not broken:
        _dock(m, docks, (0.0, 0.0, z / 2 + 0.2), (0, 0, 1))
        _dock(m, docks, (0.0, 0.0, -z / 2 - 0.2), (0, 0, -1))
        lights.append({"pos": [0.0, 0.0, z / 2 + 6], "colour": [1.0, 0.9, 0.8], "range": 60.0, "intensity": 1.0})
    return z / 2 + 4


def _outpost(m, rng, docks, lights):
    body = Mesh()
    body.merge(_module(5, 14, "hab_module", "z", (0.0, 0.0, 0.0), 12))
    body.merge(S_sphere(5.2, "glass", (0.0, 0.0, 7.0)))
    body.merge(_module(2, 8, "pipe_run", "y", (0.0, 7.0, -3.0), 8))
    body.merge(dish(5, 2).transformed(translate(0.0, 12.0, -3.0), rot_x(-0.9)))
    for s_ in (-1, 1):
        body.merge(_solar_wing(16, 4).transformed(rot_y(0 if s_ > 0 else math.pi), translate(5.0, 0.0, -4.0)))
    _lamp(body, (0.0, 11.5, -3.0), "lamp_red", 0.6)
    m.add("body", body)
    _dock(m, docks, (0.0, 0.0, -7.2), (0, 0, -1))
    lights.append({"pos": [0.0, 6.0, 0.0], "colour": [1.0, 0.9, 0.7], "range": 30.0, "intensity": 0.8})
    return 22.0


def S_sphere(r, mat, centre):
    from ..mesh import sphere
    return sphere(r, mat, 6, 10, centre)


def _shipyard(m, rng, docks, lights):
    L, W, H = float(rng.uniform(90, 130)), 34.0, 30.0
    frame = Mesh()
    for x in (-W / 2, W / 2):
        for y in (-H / 2, H / 2):
            frame.merge(truss_beam((x, y, -L / 2), (x, y, L / 2), 2.4))
    for z in np.linspace(-L / 2, L / 2, 6):
        for a, b in (((-W / 2, -H / 2), (W / 2, -H / 2)), ((-W / 2, H / 2), (W / 2, H / 2)),
                     ((-W / 2, -H / 2), (-W / 2, H / 2)), ((W / 2, -H / 2), (W / 2, H / 2))):
            frame.merge(truss_beam((a[0], a[1], z), (b[0], b[1], z), 2.0))
        for x in (-W / 2, W / 2):
            _lamp(frame, (x, H / 2 + 1.4, z), "lamp_white", 1.0)
            lights.append({"pos": [x, H / 2, round(float(z), 2)], "colour": [1, 1, 0.95], "range": 30.0,
                           "intensity": 0.6})
    m.add("frame", frame)
    hull = Mesh()  # a ship half built: ribs, some plating
    built = rng.uniform(0.3, 0.7)
    for k in range(14):
        z = -L * 0.4 + k * L * 0.8 / 13
        r = 9 * (1 - abs(k - 6) / 14)
        if k / 13 < built:
            hull.merge(_module(r, L * 0.8 / 13 + 0.1, "hull_plate", "z", (0.0, -2.0, z), 10))
        else:
            hull.merge(torus(r, 0.4, 12, 4, "steel", "z").transformed(translate(0.0, -2.0, z)))
    m.add("hull", hull)
    cab = Mesh()
    cab.merge(box(12, 8, 12, {"default": "hull_plate", "front": "station_windows"}, center=(0.0, H / 2 + 6, -L / 2)))
    m.add("control", cab)
    _dock(m, docks, (0.0, H / 2 + 6, -L / 2 - 6), (0, 0, -1))
    return math.hypot(L / 2, W / 2) + 8


def _trade_hub(m, rng, docks, lights):
    core = Mesh()
    core.merge(S_sphere(16, "hab_module", (0.0, 0.0, 0.0)))
    core.merge(_module(17, 4, "station_windows", "y", (0.0, 0.0, 0.0), 16))
    core.merge(cylinder(1.0, 0.4, 30, "gunmetal", 6, "y", (0.0, 30.0, 0.0)))
    _lamp(core, (0.0, 45.0, 0.0), "lamp_red", 1.2)
    m.add("core", core)
    arms = Mesh()
    n = int(rng.integers(4, 7))
    for k in range(n):
        a = 2 * math.pi * k / n
        d = np.array([math.cos(a), 0.0, math.sin(a)])
        arms.merge(truss_beam(d * 15, d * 48, 3.0))
        arms.merge(box(10, 1.0, 14, {"top": "grate_floor", "default": "hull_plate_dark"}, center=(0, -3, 0))
                   .transformed(translate(*(d * 52)), rot_y(-a)))
        for j in range(int(rng.integers(0, 4))):
            arms.merge(box(2.4, 2.4, 6, rng.choice(["container_blue", "container_red", "container_green"]),
                           center=(0, -1.3 + 2.4 * j, 0)).transformed(translate(*(d * 52)), rot_y(-a + 0.2)))
        _dock(m, docks, tuple(d * 50 + np.array([0.0, 2.0, 0.0])), (0, 1, 0))
    m.add("arms", arms)
    lights.append({"pos": [0.0, 0.0, 0.0], "colour": [1.0, 0.85, 0.6], "range": 90.0, "intensity": 1.2})
    return 62.0


def _mining(m, rng, docks, lights):
    rock = asteroid("metallic", int(rng.integers(1 << 20)), 70.0, 2)
    m.add("asteroid", rock.parts["rock"].mesh)
    top = max(t[1] for tri in rock.parts["rock"].mesh.tris for t in tri[:3])
    plant = Mesh()
    plant.merge(box(26, 10, 18, {"default": "hull_plate_dark", "front": "station_windows"}, center=(0.0, top + 2, 0.0)))
    for x in (-8, 0, 8):
        plant.merge(_module(3, 14, "hull_plate", "y", (x, top + 12, -4), 8))
    plant.merge(truss_beam((14, top, 0), (40, top + 18, 0), 2.6))
    plant.merge(box(6, 4, 6, "container_red", center=(40, top + 20, 0)))
    plant.merge(cylinder(2.5, 0.5, 18, "steel", 8, "y", (-16, top - 6, 6)))
    _lamp(plant, (0.0, top + 20, -4), "lamp_amber", 1.0)
    m.add("plant", plant)
    _dock(m, docks, (0.0, top + 7.3, 0.0), (0, 1, 0))
    lights.append({"pos": [0.0, top + 12, 0.0], "colour": [1.0, 0.8, 0.5], "range": 50.0, "intensity": 1.0})
    return 50.0


def _research(m, rng, docks, lights):
    body = Mesh()
    body.merge(torus(18, 3.5, 16, 6, ["hab_module", "station_windows", "hab_module", "hull_plate", "hull_plate",
                                     "hab_module"]))
    body.merge(_module(4, 24, "hull_plate", "y", (0.0, 0.0, 0.0), 10))
    for k in range(3):
        a = 2 * math.pi * k / 3
        body.merge(truss_beam((4 * math.cos(a), 0, 4 * math.sin(a)), (15 * math.cos(a), 0, 15 * math.sin(a)), 1.4))
    body.merge(_module(1.2, 12, "gunmetal", "y", (0.0, 17.0, 0.0), 8))
    body.merge(dish(14, 5).transformed(translate(0.0, 22.0, 0.0), rot_x(-math.pi / 2)))
    body.merge(_module(3, 26, "white_paint", "z", (0.0, -14.0, 10.0), 12))
    body.merge(disc(2.8, 12, "glass", False).transformed(translate(0.0, -14.0, 23.1)))
    for s_ in (-1, 1):
        body.merge(_solar_wing(22, 5).transformed(translate(0.0, -10.0, 0.0), rot_y(math.pi / 2 if s_ > 0 else
                                                                                       -math.pi / 2),
                                                  translate(4.0, 0.0, 0.0)))
    m.add("body", body)
    _dock(m, docks, (0.0, -12.0, -4.0), (0, 0, -1))
    lights.append({"pos": [0.0, 0.0, 0.0], "colour": [0.8, 0.9, 1.0], "range": 40.0, "intensity": 0.8})
    return 30.0


STATIONS = {"ring": _ring_station, "spindle": _spindle, "outpost": _outpost, "shipyard": _shipyard,
            "trade_hub": _trade_hub, "mining": _mining, "research": _research,
            "derelict": lambda m, rng, docks, lights: _spindle(m, rng, docks, lights, broken=True)}


def station(variant="ring", seed=0, lights=True):
    """A space station, its name invented: ring (a spinning habitat wheel on a hub),
    spindle (modules strung along a spine, solar wings, radiators), outpost (one
    module, a dome, a dish), shipyard (an open gantry round a half-built hull),
    trade_hub (docking arms round a sphere, cargo stacked on the pads), mining (a
    refinery dug into an asteroid), research (a lab ring, a big dish, a telescope),
    derelict (a broken spindle, dark and rusted). meta["station"]["docks"] are the
    docking collars (pos, dir: the way a ship comes in)."""
    rng = rng_for("station", variant, seed)
    m = Model(f"station_{variant}_{seed}", {"atlas": LAYOUT, "kind": "station"})
    docks, lamps = [], []
    with uv_density(4.0):
        radius = STATIONS[variant](m, rng, docks, lamps)
    if variant == "derelict":
        m.parts["core"].rot = tuple(float(v) for v in rng.uniform(-0.4, 0.4, 3))
        m.parts["arrays"].rot = m.parts["core"].rot
        for p in m.parts.values():
            p.mesh.tris = [t[:6] + (("rust" if t[6] in ("hab_module", "hull_plate") and
                                     hash(t[0]) % 3 == 0 else "dead_panel" if t[6] in ("station_windows",
                                                                                         "lamp_white", "lamp_red")
                                     else t[6]),) for t in p.mesh.tris]
    if not lights:
        for p in m.parts.values():
            p.mesh.tris = [t[:6] + (("dead_panel" if t[6] in ("station_windows", "dock_lights") else
                                     "gunmetal" if t[6].startswith("lamp_") else t[6]),) for t in p.mesh.tris]
    for name, part in m.parts.items():
        if part.mesh.tris:
            lo, hi = part.mesh.bounds()
            box_collider(m, name, lo, hi)
    m.meta["station"] = {"kind": variant, "name": _name(rng), "radius": round(radius, 1), "docks": docks,
                         "spins": ["ring"] if variant == "ring" else []}
    m.meta["lights"] = lamps if variant != "derelict" else []
    m.meta["spots"] = {"dock": [d["pos"] + [0.0] for d in docks]}
    return m


def station_clips(variant, seed):
    if variant != "ring":
        return {}
    frames = []
    for k in range(8):
        m = station(variant, seed)
        m.parts["ring"].rot = (0.0, 2 * math.pi * k / 8 / 4, 0.0)  # 4 spokes: a quarter turn loops
        frames.append(m)
    return {"spin": {"models": frames, "fps": 4, "loop": True, "rigid": True}}


# --------------------------------------------------------------------------- warp gates


def warp_gate(variant="ring", seed=0, radius=40.0, field=True, to=""):
    """A warp gate ships fly through along +z: ring (a segmented torus with emitter
    nodes), triad (three pylons round the field), arch (two towers and a lintel),
    hex (a six-sided frame) or derelict (a broken ring, dark). Parts frame and field
    (the energy across it, unlit; clip "active" turns it). meta["gate"] has the
    radius, the axis, and `to` (where it leads, from galaxy lanes)."""
    rng = rng_for("gate", variant, seed)
    R = radius
    m = Model(f"gate_{variant}_{seed}", {"atlas": LAYOUT, "kind": "warp_gate"})
    frame = Mesh()
    with uv_density(R * 0.15):
        if variant in ("ring", "derelict"):
            seg = 18
            for k in range(seg):
                if variant == "derelict" and rng.random() < 0.3:
                    continue
                a0, a1 = 2 * math.pi * k / seg, 2 * math.pi * (k + 1) / seg
                seg_mesh = torus(R + R * 0.1, R * 0.08, seg, 6,
                                 "gate_metal" if variant == "ring" else ["rust", "gate_metal", "dead_panel"], "z")
                def bearing(t):
                    return math.atan2(sum(p[1] for p in t[:3]) / 3, sum(p[0] for p in t[:3]) / 3) % (2 * math.pi)
                keep = [t for t in seg_mesh.tris if a0 <= bearing(t) < a1]
                frame.tris += keep
                if k % 3 == 0:
                    a = (a0 + a1) / 2
                    node = box(R * 0.14, R * 0.14, R * 0.3, {"default": "hull_plate_dark", "front": "glow",
                                                            "back": "glow"},
                               center=(0.0, 0.0, 0.0))
                    frame.merge(node, compose(translate((R + R * 0.1) * math.cos(a), (R + R * 0.1) * math.sin(a), 0.0),
                                              rot_z(a)))
        elif variant == "triad":
            for k in range(3):
                a = math.pi / 2 + 2 * math.pi * k / 3
                p = cylinder(R * 0.12, R * 0.04, R * 0.9, "gate_metal", 6, "y", (0.0, R * 0.45, 0.0),
                             cap_mats=("hull_plate_dark", "glow"))
                frame.merge(p, compose(translate(R * 1.45 * math.cos(a), R * 1.45 * math.sin(a), 0.0),
                                       rot_z(a + math.pi / 2)))
                frame.merge(box(R * 0.3, R * 0.3, R * 0.3, "hull_plate_dark",
                                center=(R * 1.5 * math.cos(a), R * 1.5 * math.sin(a), 0.0)))
        elif variant == "arch":
            for s_ in (-1, 1):
                frame.merge(box(R * 0.3, R * 2.4, R * 0.4, "gate_metal", center=(s_ * R * 1.1, 0.0, 0.0)))
                frame.merge(box(R * 0.5, R * 0.3, R * 0.6, "hull_plate_dark", center=(s_ * R * 1.1, -R * 1.25, 0.0)))
            frame.merge(box(R * 2.6, R * 0.3, R * 0.4, "gate_metal", center=(0.0, R * 1.2, 0.0)))
            frame.merge(box(R * 0.5, R * 0.2, R * 0.5, "glow", center=(0.0, R * 1.4, 0.0)))
        else:  # hex
            for k in range(6):
                a0, a1 = 2 * math.pi * k / 6, 2 * math.pi * (k + 1) / 6
                p0 = (R * 1.12 * math.cos(a0), R * 1.12 * math.sin(a0), 0.0)
                p1 = (R * 1.12 * math.cos(a1), R * 1.12 * math.sin(a1), 0.0)
                L = math.dist(p0, p1)
                bar = box(L, R * 0.16, R * 0.3, "gate_metal", center=(L / 2, 0.0, 0.0))
                frame.merge(bar, compose(translate(*p0), rot_z(math.atan2(p1[1] - p0[1], p1[0] - p0[0]))))
                frame.merge(box(R * 0.26, R * 0.26, R * 0.4, {"default": "hull_plate_dark", "front": "glow"},
                                center=p0))
    m.add("frame", frame)
    if field and variant != "derelict":
        fm = disc(R * (0.95 if variant != "arch" else 1.0), 24, "gate_energy")
        if variant == "arch":
            fm = fm.transformed(mscale(1.0, 1.15, 1.0))
        m.add("field", fm)
    m.meta["gate"] = {"kind": variant, "radius": R, "centre": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0],
                      "to": to or None, "active": bool(field and variant != "derelict")}
    if m.meta["gate"]["active"]:
        m.meta["lights"] = [{"pos": [0.0, 0.0, 0.0], "colour": [0.5, 0.8, 1.0], "range": R * 3, "intensity": 1.5}]
    lo, hi = frame.bounds()
    box_collider(m, "frame", lo, hi)
    return m


def gate_clips(variant, seed):
    if variant == "derelict":
        return {}
    frames = []
    for k in range(6):
        m = warp_gate(variant, seed)
        m.parts["field"].rot = (0.0, 0.0, 2 * math.pi * k / 6 / 4)
        frames.append(m)
    return {"active": {"models": frames, "fps": 8, "loop": True, "rigid": True}}


# --------------------------------------------------------------------------- small things


def prop(variant="beacon", seed=0):
    """Small things in space: beacon (a lit marker), nav_buoy (lights to steer by),
    satellite, relay (a comms relay with dishes), mine (a spiked sphere), cargo_pod,
    debris (wreckage), probe."""
    rng = rng_for("space-prop", variant, seed)
    m = Mesh()
    with uv_density(1.0):
        if variant == "beacon":
            m.merge(cylinder(0.6, 0.6, 4, "hull_plate", 8, "y", (0.0, 0.0, 0.0), cap_mats=("hazard", "hazard")))
            m.merge(S_sphere(0.7, "lamp_red", (0.0, 2.5, 0.0)))
            m.merge(cylinder(0.05, 0.05, 3, "gunmetal", 4, "y", (0.0, -3.0, 0.0)))
        elif variant == "nav_buoy":
            m.merge(S_sphere(1.4, "paint_orange", (0.0, 0.0, 0.0)))
            for s_ in (-1, 1):
                _lamp(m, (s_ * 1.6, 0.0, 0.0), "lamp_green" if s_ > 0 else "lamp_red", 0.4)
            m.merge(cylinder(0.08, 0.08, 2, "gunmetal", 4, "y", (0.0, 2.2, 0.0)))
            _lamp(m, (0.0, 3.3, 0.0), "lamp_white", 0.35)
        elif variant == "satellite":
            m.merge(box(1.6, 1.6, 2.4, {"default": "carbon", "front": "insignia"}))
            for s_ in (-1, 1):
                m.merge(box(5, 0.08, 1.6, {"top": "solar_panel", "bottom": "radiator", "default": "gunmetal"},
                            center=(s_ * 3.4, 0.0, 0.0)))
            m.merge(dish(0.9, 0.35).transformed(translate(0.0, 0.0, 1.2)))
        elif variant == "relay":
            m.merge(truss_beam((0, -6, 0), (0, 6, 0), 0.8))
            for y, a in ((5, 0.4), (-5, -0.6)):
                m.merge(dish(2.2, 0.8).transformed(translate(0.0, y, 0.4), rot_y(a)))
            m.merge(box(2, 2, 2, "hull_plate", center=(0.0, 0.0, 0.0)))
            _lamp(m, (0.0, 6.4, 0.0), "lamp_red", 0.3)
        elif variant == "mine":
            m.merge(S_sphere(1.0, "gunmetal", (0.0, 0.0, 0.0)))
            for d in S.fibonacci(10):
                spike = cylinder(0.12, 0.03, 0.7, "steel", 4, "y", (0.0, 0.35, 0.0))
                m.merge(spike, compose(translate(*(d * 0.95)), rot_y(math.atan2(d[0], d[2])),
                                       rot_x(math.acos(np.clip(d[1], -1, 1)))))
            m.merge(box(0.6, 0.15, 0.6, "lamp_red", center=(0.0, 1.0, 0.0)))
        elif variant == "cargo_pod":
            m.merge(box(2.4, 2.4, 6, {"default": str(rng.choice(["container_blue", "container_red",
                                                                 "container_green"]))}))
            m.merge(box(2.6, 2.6, 0.3, "hazard", center=(0.0, 0.0, 3.0)))
            _lamp(m, (0.0, 1.35, 2.8), "lamp_amber", 0.25)
        elif variant == "debris":
            m.merge(_debris_piece(seed, 5.0))
        else:  # probe
            m.merge(cylinder(0.5, 0.8, 2.0, "white_paint", 8, "z", cap_mats=("heat_tiles", "engine_glow")))
            m.merge(dish(1.0, 0.3).transformed(translate(0.0, 0.0, 1.0)))
            m.merge(cylinder(0.04, 0.04, 3, "gunmetal", 4, "x", (0.0, 0.0, -0.2)))
    model = Model(f"space_{variant}_{seed}", {"atlas": LAYOUT, "kind": "space_prop"})
    model.add("body", m)
    lo, hi = m.bounds()
    box_collider(model, "body", lo, hi)
    return model


# --------------------------------------------------------------------------- whole systems


def system(variant="random", seed=0, scale=1.0, detail=2, orbits=True, gates=True):
    """A star system (procibattle.galaxy.system(seed), its star of class `variant`)
    as one scene, squeezed by StarSystem.layout to about 1000 x scale across: the
    star, planets and moons at their size, belts of rocks, stations and gates shrunk
    to be seen, and orbit lines. Each body is a part named for it; meta["system"] is
    the system (galaxy.StarSystem.to_dict) and meta["bodies"] the layout."""
    s = G.system(seed, None if variant == "random" else variant)
    lay = s.layout(scale)
    m = Model(f"system_{variant}_{seed}", {"atlas": LAYOUT, "kind": "system"})
    for b in lay:
        name = f"{b['kind']}_{b['id']}"
        if b["kind"] == "star":
            sub = star(b["variant"], b["seed"], b["size"], detail)
        elif b["kind"] in ("planet", "moon"):
            sub = planet(b["variant"], b["seed"], b["size"], detail)
        elif b["kind"] == "belt":
            f = b["size"]
            rng = rng_for("system-belt", b["seed"])
            mesh = Mesh()
            n = int(120 * scale ** 0 * (1.0 if b["variant"] == "belt" else 0.6))
            kind = "icy" if b["variant"] == "ice_field" else "rocky"
            rocks = [_rock_mesh(kind, int(rng.integers(1 << 20)), 1.0, 1)[0] for _ in range(4)]
            for _ in range(n):
                a = rng.uniform(0, 2 * math.pi)
                r = f["radius"] + rng.normal(0, f["width"] / 3)
                mesh.merge(rocks[int(rng.integers(4))],
                           compose(translate(r * math.cos(a), rng.normal(0, f["width"] / 10), r * math.sin(a)),
                                   rot_y(rng.uniform(0, 6.3)), mscale(scale * rng.uniform(0.6, 2.2))))
            m.add(name, mesh)
            continue
        elif b["kind"] == "station":
            sub = station(b["variant"], b["seed"])
            k = b["size"] / max(sub.meta["station"]["radius"], 1.0)
            sub = _scaled(sub, k)
        else:
            if not gates:
                continue
            sub = warp_gate(b["variant"], b["seed"], to=str(b.get("to") or ""))
            sub = _scaled(sub, b["size"] / 40.0)
            ang = math.atan2(b["pos"][0], b["pos"][2])
            m.add(name, sub.world_mesh(), offset=b["pos"], rot=(0.0, ang, 0.0))
            continue
        m.add(name, sub.world_mesh(), offset=b["pos"])
    if orbits:
        om = Mesh()
        w = 0.9 * scale
        for b in lay:
            if b["kind"] in ("planet", "gate") and b["parent"] is None:
                r = math.hypot(b["pos"][0], b["pos"][2])
                om.merge(annulus(r - w, r + w, 96, "orbit_line", both=True))
        m.add("orbits", om)
    m.meta["system"] = s.to_dict()
    m.meta["bodies"] = lay
    m.meta["lights"] = [{"pos": [0.0, 0.0, 0.0], "colour": [c / 255 for c in s.star.colour],
                         "range": 2000.0 * scale, "intensity": 2.0}]
    return m


def _scaled(model, k):
    out = Model(model.name, dict(model.meta))
    for name, p in model.parts.items():
        out.add(name, Mesh(), tuple(v * k for v in p.offset), p.rot, p.parent)
        out.parts[name].mesh = p.mesh.transformed(mscale(k))
    return out


# --------------------------------------------------------------------------- registry

register("space", "planet", planet, S.PLANET_KINDS_LIST, ("space", "planet", "scenery"), LAYOUT, clips=planet_clips,
         params={"size": Param(50.0, 1.0, 5000.0, "radius in scene units"),
                 "detail": Param(3, 1, 5, "facets: 20 x 4^detail"),
                 "clouds": Param(True, doc="a cloud shell"),
                 "rings": Param(-1, -1, 1, "rings: -1 as the planet has them, 0 none, 1 always")})
register("space", "star", star, S.STAR_KINDS, ("space", "star", "light", "scenery"), LAYOUT,
         params={"size": Param(60.0, 1.0, 10000.0, "radius in scene units"),
                 "detail": Param(3, 1, 4, "facets: 20 x 4^detail")})
register("space", "asteroid", asteroid, ASTEROIDS, ("space", "asteroid", "rock", "prop"), LAYOUT,
         params={"size": Param(12.0, 1.0, 500.0, "metres across"), "detail": Param(2, 1, 3, "facets")})
register("space", "asteroid_field", asteroid_field, FIELDS, ("space", "asteroid", "field", "prefab"), LAYOUT,
         params={"count": Param(40, 1, 400, "how many rocks"), "radius": Param(200.0, 20.0, 5000.0, "metres"),
                 "size": Param(10.0, 1.0, 200.0, "a typical rock's size in metres")})
register("space", "station", station, G.STATION_KINDS, ("space", "station", "building"), LAYOUT, clips=station_clips,
         params={"lights": Param(True, doc="windows and lamps lit")})
register("space", "warp_gate", warp_gate, G.GATE_KINDS, ("space", "gate", "building"), LAYOUT, clips=gate_clips,
         params={"radius": Param(40.0, 5.0, 500.0, "metres to the frame"),
                 "field": Param(True, doc="the energy field across it"),
                 "to": Param("", doc="where it leads (a system's name)")})
register("space", "prop", prop, PROPS, ("space", "prop"), LAYOUT)
register("space", "system", system, SYSTEMS, ("space", "system", "prefab", "scenery"), LAYOUT,
         params={"scale": Param(1.0, 0.1, 100.0, "about 1000 x scale across"),
                 "detail": Param(2, 1, 3, "planet facets"), "orbits": Param(True, doc="orbit lines"),
                 "gates": Param(True, doc="the warp gates")})
