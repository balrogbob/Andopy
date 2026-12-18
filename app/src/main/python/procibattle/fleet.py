"""Race fleets: spaceships, orbital structures and space factions with
their NPCs, for space games. Everything is in the "alien" atlas.

A faction is a people out among the stars: humans, or a race of an alien
theme (procibattle.alien: furrian, horror, cybernetic, robotic, humanoid) in the
scifi or space era (procibattle.civ). Its race sets the look of everything
it builds (a hull STYLE: plated, sleek, grown, augmented or lattice), its
culture the trim and the colour of its drives:

    from procibattle import fleet
    f = fleet.faction("furrian", world=2, era="space", seed=1)
    m = fleet.ship("cruiser", 3, style=f["style"], trim=f["trim"], glow=f["glow"])
    m = fleet.orbital("habitat", 1, **fleet.look(f))
    group = fleet.encounter(f, "patrol", seed=5)    # ships with stats and pilots
    who = fleet.npc(f, "trader", seed=2)            # a name, a model, lines, wares

Ships are built along +z (bow) centred on the origin, not standing on
anything; y is up. meta["ship"] has the class, the style, the length, its
stats (hull, shield, speed, turn, cargo, crew, weapons, cost, threat) and
its hardpoints (guns, engines, a dock). Orbitals are centred on the origin
too; meta["orbital"] has the kind, size, docks and, for rings that turn,
meta["spin"] (part, axis, revolutions a minute).

Factions of a scifi era build smaller ships and fewer kinds of orbital
(SHIP_ERAS, ORBITAL_ERAS); tribal and modern peoples have none.
procibattle.galaxy gives each of its territories' factions a race:
fleet.galaxy_faction(galaxy, k) and fleet.presence(galaxy, system) give
what flies and orbits in a system.
"""

import math

from .beast import eye, tube
from .mesh import Mesh, box, compose, cylinder, rot_y, rot_z, scale, sphere, translate, uv_density, wing
from .names import Names
from .noise import rng_for

LAYOUT = "alien"
TAU = 2 * math.pi

# --------------------------------------------------------------------------- styles
#
# sides: the hull's cross-section (4 = boxy, 12 = round); stretch: its
# width and height; ribs: hoops round the hull; wings, engines, sensor:
# which of each; hull: the main plating and a second for panels; dark: the
# underside; glow: the drives by default; weapon: what its guns fire.

STYLES = {
    "plated": dict(doc="angular plated hulls, delta wings and nozzles (humans)", sides=8, stretch=(1.0, 0.75),
                   ribs=0, hull=["hull_light", "hull_grey"], dark="hull_dark", wings="delta", engines="nozzle",
                   sensor="dish", glow="energy_blue", weapon="laser", mods={}),
    "sleek": dict(doc="long rounded hulls, swept fins and ring drives (furrian races)", sides=12,
                  stretch=(1.15, 0.6), ribs=0, hull=["suit_white", "hull_light"], dark="hull_grey", wings="swept",
                  engines="ring", sensor="spire", glow="energy_blue", weapon="plasma",
                  mods=dict(speed=1.2, turn=1.2, hull=0.85)),
    "grown": dict(doc="ribbed biomechanical hulls trailing tentacles, eyes for sensors (horror races)", sides=9,
                  stretch=(1.0, 1.0), ribs=7, hull=["biomech_black", "biomech_oil"], dark="biomech_bone",
                  wings="tendrils", engines="ichor", sensor="eyes", glow="ichor_green", weapon="acid",
                  solar="membrane_dark",
                  mods=dict(hull=1.3, shield=0.0, regen=1.0)),
    "augmented": dict(doc="plated hulls with grafted flesh, cables and red drives (cybernetic races)", sides=8,
                      stretch=(1.0, 0.8), ribs=2, hull=["hull_grey", "flesh_grey"], dark="hull_dark",
                      wings="delta", engines="nozzle", sensor="eyes", glow="energy_red", weapon="railgun",
                      cables=True, mods=dict(hull=1.1, speed=0.95)),
    "lattice": dict(doc="boxy modules in open trusses, panel wings and block drives (robot races)", sides=4,
                    stretch=(1.0, 1.0), ribs=0, hull=["gunmetal", "chrome"], dark="carbon", wings="panels",
                    engines="block", sensor="array", glow="energy_green", weapon="ion", truss=True,
                    mods=dict(hull=1.25, speed=0.85, turn=0.8, cargo=1.3)),
    "crescent": dict(doc="smooth pale hulls, crescent wings, gold trim and violet ring drives (humanoid races)",
                     sides=10, stretch=(1.05, 0.7), ribs=1, hull=["armour_white", "hull_light"], dark="gold",
                     wings="crescent", engines="ring", sensor="spire", glow="energy_violet", weapon="beam",
                     mods=dict(shield=1.3, hull=0.9, speed=1.05)),
}
STYLE_NAMES = list(STYLES)
THEME_STYLES = {"human": "plated", "furrian": "sleek", "horror": "grown", "cybernetic": "augmented",
                "robotic": "lattice", "humanoid": "crescent"}
TRIMS = ["armour_red", "armour_blue", "armour_white", "armour_black", "gold", "brass", "cloth_red", "cloth_teal",
         "energy_violet"]
GLOWS = ["energy_blue", "energy_red", "energy_green", "energy_violet", "ichor_green", "ichor_violet"]
CRATES = ["armour_red", "armour_blue", "hull_grey", "cloth_orange"]  # cargo containers
DAMAGE = {"laser": "energy", "plasma": "fire", "acid": "acid", "railgun": "pierce", "ion": "energy", "beam": "energy"}

# --------------------------------------------------------------------------- ship classes
#
# L: length (m); r: the hull's radius as a fraction of L; profile: the
# radius along the hull, stern (0) to bow (1); wings: their size; engines;
# turrets; guns (fixed, forward); extras: what else it carries.

SHIPS = {
    "fighter": dict(L=10.0, r=0.1, profile=[(0, 0.6), (0.3, 1.0), (0.75, 0.75), (1, 0.12)], wings=1.0, engines=2,
                    turrets=0, guns=2, extras=["canopy"], role="fighter"),
    "scout": dict(L=14.0, r=0.08, profile=[(0, 0.5), (0.25, 1.0), (0.8, 0.8), (1, 0.1)], wings=0.6, engines=1,
                  turrets=0, guns=1, extras=["canopy", "sensor"], role="scout"),
    "gunship": dict(L=24.0, r=0.13, profile=[(0, 0.7), (0.2, 1.0), (0.8, 0.9), (1, 0.3)], wings=0.8, engines=2,
                    turrets=2, guns=4, extras=["canopy"], role="warship"),
    "shuttle": dict(L=18.0, r=0.16, profile=[(0, 0.8), (0.15, 1.0), (0.8, 1.0), (1, 0.45)], wings=0.45, engines=2,
                    turrets=0, guns=0, extras=["canopy", "hatch"], role="transport"),
    "freighter": dict(L=60.0, r=0.1, profile=[(0, 0.8), (0.1, 1.0), (0.85, 1.0), (1, 0.5)], wings=0.0,
                      engines=3, turrets=1, guns=0, extras=["cargo", "bridge"], role="trader"),
    "miner": dict(L=45.0, r=0.13, profile=[(0, 0.8), (0.15, 1.0), (0.8, 1.0), (1, 0.7)], wings=0.0, engines=2,
                  turrets=0, guns=0, extras=["drill", "arms", "bridge"], role="miner"),
    "frigate": dict(L=90.0, r=0.09, profile=[(0, 0.7), (0.15, 1.0), (0.7, 0.9), (1, 0.25)], wings=0.35, engines=3,
                    turrets=4, guns=2, extras=["bridge", "sensor"], role="warship"),
    "cruiser": dict(L=180.0, r=0.085, profile=[(0, 0.8), (0.1, 1.0), (0.6, 1.0), (0.9, 0.7), (1, 0.2)],
                    wings=0.3, engines=4, turrets=8, guns=2, extras=["bridge", "sensor", "spine"], role="warship"),
    "carrier": dict(L=240.0, r=0.1, profile=[(0, 0.8), (0.1, 1.0), (0.9, 1.0), (1, 0.6)], wings=0.2, engines=4,
                    turrets=4, guns=0, extras=["bridge", "hangar", "sensor"], role="carrier"),
    "colony": dict(L=200.0, r=0.07, profile=[(0, 0.9), (0.1, 1.0), (0.9, 1.0), (1, 0.5)], wings=0.0, engines=4,
                   turrets=0, guns=0, extras=["habring", "bridge"], role="colony"),
    # traders' ships: a small armed freighter, and a warship whose crew quarters became a hold
    "courier": dict(L=22.0, r=0.15, profile=[(0, 0.7), (0.15, 1.0), (0.85, 1.0), (1, 0.45)], wings=0.3, engines=2,
                    turrets=0, guns=2, extras=["canopy", "cargo"], role="trader"),
    "battleboat": dict(L=44.0, r=0.14, profile=[(0, 0.7), (0.2, 1.0), (0.8, 0.95), (1, 0.35)], wings=0.6,
                       engines=3, turrets=2, guns=4, extras=["bridge", "cargo"], role="warship"),
    # a trader's mobile base: holds, docking ports small ships land on, a drone bay, eight turrets
    "superfreighter": dict(L=220.0, r=0.13, profile=[(0, 0.85), (0.08, 1.0), (0.9, 1.0), (1, 0.6)], wings=0.0,
                           engines=5, turrets=8, guns=0, extras=["bridge", "hangar", "cargo", "drones"],
                           role="carrier"),
}
SHIP_CLASSES = list(SHIPS)
_SEED_ORDER = SHIP_CLASSES[:10]           # (classes added later draw their seeds after the orbitals', so a
#                                          faction's older ships and orbitals keep theirs)
# base stats: hull, shield, speed (m/s), turn (deg/s), cargo (t), crew, cost
BASE_STATS = {
    "fighter": (60, 40, 320, 120, 0, 1, 900), "scout": (40, 30, 380, 110, 2, 1, 700),
    "gunship": (220, 120, 220, 70, 5, 4, 3200), "shuttle": (120, 60, 180, 60, 20, 2, 1500),
    "freighter": (600, 200, 110, 20, 1200, 8, 9000), "miner": (700, 150, 90, 18, 600, 10, 8000),
    "frigate": (1400, 900, 140, 25, 80, 60, 30000), "cruiser": (4200, 2600, 100, 12, 200, 300, 120000),
    "carrier": (6000, 3200, 80, 8, 400, 900, 200000), "colony": (3000, 1500, 60, 6, 5000, 2000, 150000),
    "courier": (160, 70, 240, 65, 120, 2, 4000), "battleboat": (700, 520, 170, 40, 120, 6, 16000),
    "superfreighter": (7000, 5000, 70, 6, 3000, 40, 90000),
}
SHIP_ERAS = {"scifi": ["fighter", "scout", "gunship", "shuttle", "freighter", "miner", "frigate", "courier",
                       "battleboat", "superfreighter"],
             "space": SHIP_CLASSES}

ORBITALS = ["station", "habitat", "factory", "shipyard", "solar_farm", "defense", "depot", "outpost"]
ORBITAL_ERAS = {"scifi": ["station", "solar_farm", "depot", "outpost"], "space": ORBITALS}
WALKABLE_ORBITALS = ["station", "habitat", "depot", "outpost"]   # those with an inside (kits/orbital.py)


# --------------------------------------------------------------------------- shape helpers

def _section(points, radii, mats, sides, belly=None):
    """A hull section along points: tube() with (rx, ry) radii, belly underneath."""
    return tube(points, radii, mats, sides, belly=belly)


def hoop(z, rx, ry, thick, mat, sides=12, axis="z"):
    """A ring round an axis: along z (round a hull) or y (a station's ring)."""
    pts = []
    for k in range(sides + 1):
        a = TAU * k / sides
        if axis == "z":
            pts.append((math.cos(a) * rx, math.sin(a) * ry, z))
        else:
            pts.append((math.cos(a) * rx, z, math.sin(a) * ry))
    return tube(pts, [thick] * len(pts), mat, 5, caps=(False, False))


def truss(a, b, w, mat="gunmetal", bays=None):
    """An open square girder from a to b (straight along x, y or z), w across."""
    axis = max(range(3), key=lambda i: abs(b[i] - a[i]))
    L = abs(b[axis] - a[axis])
    mid = [(a[i] + b[i]) / 2 for i in range(3)]
    out = Mesh()
    t = w * 0.08
    others = [i for i in range(3) if i != axis]
    for s0 in (-1, 1):
        for s1 in (-1, 1):
            c = list(mid)
            c[others[0]] += s0 * w / 2
            c[others[1]] += s1 * w / 2
            size = [t, t, t]
            size[axis] = L
            out.merge(box(*size, mat, center=tuple(c)))
    n = bays or max(1, min(12, int(round(L / (w * 2.5)))))
    for k in range(n + 1):
        c = list(mid)
        c[axis] = min(a[axis], b[axis]) + L * k / n
        for o in others:
            size = [t, t, t]
            size[o] = w
            for s in (-1, 1):
                cc = list(c)
                other = [x for x in others if x != o][0]
                cc[other] += s * w / 2
                out.merge(box(*size, mat, center=tuple(cc)))
    return out


def _st(style):
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}: use one of {STYLE_NAMES}")
    return STYLES[style]


def _hull_body(L, r, profile, st, trim, z0=None, scale_y=1.0):
    """The main hull: a tube along z through the profile, plus ribs and trim bands."""
    sx, sy = st["stretch"]
    z0 = -L / 2 if z0 is None else z0
    pts = [(0.0, 0.0, z0 + t * L) for t, _ in profile]
    radii = [(max(0.02, f * r * L * sx), max(0.02, f * r * L * sy * scale_y)) for _, f in profile]
    m = _section(pts, radii, st["hull"][0], st["sides"], belly=st["dark"])
    for k in range(st["ribs"]):
        t = 0.15 + 0.7 * k / max(1, st["ribs"] - 1)
        f = _radius_at(profile, t)
        m.merge(hoop(z0 + t * L, f * r * L * sx * 1.04, f * r * L * sy * scale_y * 1.04, r * L * 0.06,
                     st["dark"], max(st["sides"], 8)))
    if trim:  # the faction's band round the bow
        t = 0.72
        f = _radius_at(profile, t)
        m.merge(hoop(z0 + t * L, f * r * L * sx * 1.02, f * r * L * sy * scale_y * 1.02, r * L * 0.05, trim,
                     st["sides"] if st["sides"] >= 8 else 8))
    return m


def _radius_at(profile, t):
    for (t0, f0), (t1, f1) in zip(profile, profile[1:]):
        if t0 <= t <= t1:
            return f0 + (f1 - f0) * (t - t0) / max(1e-6, t1 - t0)
    return profile[-1][1]


def _wings(st, L, r, size, trim, z):
    """A pair of wings (or what the style has instead) on the flanks at z."""
    out = Mesh()
    if size <= 0:
        return out
    sx, sy = st["stretch"]
    x0 = r * L * sx * 0.8
    span, chord = L * 0.35 * size, L * 0.3 * size
    kind = st["wings"]
    if kind in ("delta", "swept"):
        sweep = chord * (0.9 if kind == "delta" else 1.6)
        w = wing(chord, chord * (0.25 if kind == "delta" else 0.15), span, sweep=sweep, thickness=chord * 0.06,
                 mats=st["hull"][1], tip_mat=trim or st["dark"])
        r_w = w.transformed(compose(translate(x0, 0.0, z + chord * 0.3), rot_z(-0.06 if kind == "delta" else 0.12)))
        out.merge(r_w)
        out.merge(r_w.mirrored_x())
        if kind == "swept":  # a tall fin on top
            fin = wing(chord * 0.8, chord * 0.2, span * 0.5, sweep=chord * 1.2, thickness=chord * 0.05,
                       mats=st["hull"][1], tip_mat=trim or st["dark"])
            out.merge(fin.transformed(compose(translate(0.0, r * L * sy * 0.7, z + chord * 0.2), rot_z(math.pi / 2))))
    elif kind == "tendrils":
        for k in range(3):
            for sd in (1, -1):
                b = (sd * x0, (k - 1) * r * L * 0.5, z + chord * 0.4)
                pts = [b, (b[0] + sd * span * 0.3, b[1], b[2] - chord * 0.3),
                       (b[0] + sd * span * 0.45, b[1] - span * 0.1, b[2] - chord * 1.2),
                       (b[0] + sd * span * 0.35, b[1] - span * 0.15, b[2] - chord * 2.0)]
                rr = r * L * 0.12 * size
                out.merge(tube(pts, [rr, rr * 0.75, rr * 0.45, rr * 0.1], "tendril", 5))
    elif kind == "crescent":  # a blade of wing curving out and forward, edged in the trim
        for sd in (1, -1):
            pts, radii = [], []
            for i in range(6):
                t = i / 5
                pts.append((sd * (x0 + span * math.sin(t * math.pi / 2)), span * 0.08 * t,
                            z + chord * 0.3 - chord * 0.5 * math.sin(t * math.pi) + chord * 1.1 * t * t))
                radii.append((chord * 0.32 * (1.0 - 0.85 * t), chord * 0.035))
            out.merge(tube(pts, radii, st["hull"][1], 6))
            out.merge(sphere(chord * 0.06, trim or st["dark"], 2, 5, center=pts[-1]))
    elif kind == "panels":
        for sd in (1, -1):
            out.merge(box(span * 0.6, r * L * 0.08, r * L * 0.08, "gunmetal", center=(sd * (x0 + span * 0.3), 0.0, z)))
            out.merge(box(span * 0.7, chord * 0.02, chord * 0.9, "solar_panel",
                          center=(sd * (x0 + span * 0.65), 0.0, z)))
    return out


def _engine(st, x, y, z, R, glow):
    kind = st["engines"]
    out = Mesh()
    if kind == "nozzle":
        out.merge(cylinder(R * 0.8, R, R * 2.0, st["dark"], 10, "z", (x, y, z - R), cap_mats=(glow, st["dark"])))
    elif kind == "ring":
        out.merge(cylinder(R * 0.9, R * 0.9, R * 1.2, st["hull"][1], 12, "z", (x, y, z - R * 0.4),
                           cap_mats=(glow, st["hull"][1])))
        out.merge(hoop(z - R * 1.1, R * 1.25, R * 1.25, R * 0.18, glow, 12))
    elif kind == "ichor":
        out.merge(sphere(R, st["dark"], 4, 8, center=(x, y, z - R * 0.3), stretch=(1.0, 1.0, 1.4)))
        out.merge(sphere(R * 0.6, glow, 3, 7, center=(x, y, z - R * 1.4)))
    else:  # block
        out.merge(box(R * 2.0, R * 2.0, R * 2.0, {"default": st["dark"], "back": glow}, center=(x, y, z - R)))
    return out


def _sensor(st, x, y, z, R):
    kind = st["sensor"]
    out = Mesh()
    if kind == "dish":
        out.merge(cylinder(R * 0.08, R * 0.08, R * 0.8, "gunmetal", 6, "y", (x, y + R * 0.4, z)))
        out.merge(cylinder(R * 0.1, R * 0.9, R * 0.35, "hull_light", 10, "y", (x, y + R * 0.9, z),
                           cap_mats=("hull_light", "hull_grey")))
    elif kind == "spire":
        out.merge(cylinder(R * 0.15, R * 0.01, R * 2.2, st["hull"][1], 6, "y", (x, y + R * 1.1, z)))
    elif kind == "eyes":
        for k in range(5):
            a = TAU * k / 5
            p = (x + math.cos(a) * R * 0.4, y + R * 0.2 + math.sin(a) * R * 0.15, z + R * 0.2)
            out.merge(sphere(R * 0.22, "flesh_pale", 3, 6, center=p))
            out.merge(eye((p[0], p[1], p[2] + R * 0.2), (0.0, 0.2, 1.0), R * 0.2, ["eye_void", "eye_red", "eye_glow",
                                                                                     "eye_milky", "eye_yellow"][k]))
    else:  # array
        for i in range(3):
            for j in range(2):
                out.merge(box(R * 0.35, R * 0.35, R * 0.05, "solar_panel",
                              center=(x + (i - 1) * R * 0.4, y + R * 0.4 + j * R * 0.4, z)))
        out.merge(box(R * 0.1, R * 0.9, R * 0.1, "gunmetal", center=(x, y + R * 0.35, z - R * 0.1)))
    return out


def _turret(st, x, y, z, R, under=False):
    out = Mesh()
    sgn = -1 if under else 1
    if st["engines"] == "ichor":  # a spined pod that spits
        out.merge(sphere(R, st["dark"], 3, 7, center=(x, y + sgn * R * 0.5, z), stretch=(1.0, 0.7, 1.2)))
        out.merge(tube([(x, y + sgn * R * 0.6, z), (x, y + sgn * R * 0.7, z + R * 2.4)], [R * 0.25, R * 0.05],
                       "biomech_bone", 5))
        return out
    out.merge(cylinder(R, R * 0.85, R * 0.6, st["hull"][1], 8, "y", (x, y + sgn * R * 0.3, z)))
    for bx in (-0.3, 0.3):
        out.merge(cylinder(R * 0.12, R * 0.1, R * 2.4, "gunmetal", 6, "z", (x + bx * R, y + sgn * R * 0.6,
                                                                            z + R * 1.3)))
    return out


# --------------------------------------------------------------------------- ships

def ship(variant="frigate", seed=0, style="plated", trim="armour_red", glow=None):
    """A ship of a class (SHIPS) in a style (STYLES); trim: the faction's
    colour (a material, None for none); glow: its drives' (default the
    style's). See the module docstring."""
    if variant not in SHIPS:
        raise ValueError(f"unknown ship {variant!r}: use one of {SHIP_CLASSES}")
    st = _st(style)
    c = SHIPS[variant]
    rng = rng_for("fleet-ship", variant, style, seed)
    glow = glow or st["glow"]
    L = c["L"] * float(rng.uniform(0.9, 1.15))
    r = c["r"] * float(rng.uniform(0.9, 1.1))
    sx, sy = st["stretch"]
    R = r * L
    from .kits import houses as H
    m = H.model(f"fleet_{variant}_{style}_{seed}", "ship", LAYOUT)
    b, hab = Mesh(), None
    guns, engines = [], []
    with uv_density(0.5 if L > 40 else 2.0):
        b.merge(_hull_body(L, r, c["profile"], st, trim))
        if st.get("cables"):  # cables slung along the flanks
            for sd in (1, -1):
                pts = [(sd * R * sx * 0.95, -R * 0.3, -L * 0.4 + L * 0.8 * k / 5 + (0.0 if k % 2 else 0.0))
                       for k in range(6)]
                pts = [(p[0] + sd * R * 0.12 * (k % 2), p[1] - R * 0.15 * (k % 2), p[2]) for k, p in enumerate(pts)]
                b.merge(tube(pts, [R * 0.06] * len(pts), "ribbed_tube", 5))
        if st.get("truss"):  # an open girder spine beside the hull
            b.merge(truss((0.0, R * sy * 1.2, -L * 0.45), (0.0, R * sy * 1.2, L * 0.35), R * 0.6))
        b.merge(_wings(st, L, r, c["wings"] * float(rng.uniform(0.85, 1.15)), trim, -L * 0.25))
        n = c["engines"]
        er = R * (0.45 if n > 1 else 0.6)
        for k in range(n):
            if n == 1:
                x, y = 0.0, 0.0
            else:
                a = TAU * k / n + (math.pi / 2 if n % 2 else math.pi / n)
                x, y = math.cos(a) * R * sx * 0.55, math.sin(a) * R * sy * 0.55
            b.merge(_engine(st, x, y, -L / 2, er * (0.9 if n > 2 else 1.0), glow))
            engines.append([round(x, 2), round(y, 2), round(-L / 2 - er * 2, 2)])
        ex = c["extras"]
        if "canopy" in ex:
            mat = "eye_void" if style == "grown" else "glass" if style != "lattice" else "screen"
            b.merge(sphere(R * 0.55, mat, 4, 8, center=(0.0, R * sy * 0.55, L * 0.18), stretch=(0.8, 0.6, 1.8)))
        if "bridge" in ex:
            zb = -L * 0.22
            if style == "grown":
                b.merge(sphere(R * 0.6, st["dark"], 4, 8, center=(0.0, R * sy * 0.95, zb), stretch=(1.0, 0.7, 1.5)))
                b.merge(eye((0.0, R * sy * 1.2, zb + R * 0.6), (0.0, 0.3, 1.0), R * 0.3, "eye_void"))
            else:
                b.merge(box(R * 0.9, R * 0.6, R * 1.4, {"default": st["hull"][1], "top": st["hull"][0]},
                            center=(0.0, R * sy + R * 0.25, zb), top=(0.8, 0.8)))
                b.merge(box(R * 0.75, R * 0.12, R * 0.05, "screen", center=(0.0, R * sy + R * 0.38, zb + R * 0.72)))
        if "sensor" in ex:
            b.merge(_sensor(st, 0.0, R * sy * 0.9, L * 0.05, R * (0.5 if L < 40 else 0.8)))
        if "spine" in ex:
            b.merge(box(R * 0.3, R * 0.5, L * 0.6, st["dark"], center=(0.0, R * sy * 0.95, L * 0.05)))
        if "cargo" in ex:
            for k in range(5):
                z = -L * 0.3 + L * 0.13 * k
                for sd in (1, -1):
                    b.merge(box(R * 0.9, R * 0.9, L * 0.11, _pick(rng, CRATES + [trim or "hull_dark"]),
                                center=(sd * R * sx * 1.3, 0.0, z)))
                b.merge(box(R * 2.0, R * 0.12, R * 0.15, "gunmetal", center=(0.0, 0.0, z)))
        if "drill" in ex:
            b.merge(cylinder(R * 0.7, R * 0.05, R * 2.2, "steel", 8, "z", (0.0, 0.0, L / 2 + R * 1.0)))
        if "arms" in ex:
            for sd in (1, -1):
                pts = [(sd * R * sx, 0.0, L * 0.3), (sd * R * 1.8, -R * 0.3, L * 0.45), (sd * R * 1.2, -R * 0.6,
                                                                                         L * 0.55)]
                b.merge(tube(pts, [R * 0.15, R * 0.12, R * 0.08], "gunmetal", 6))
        if "hangar" in ex:
            b.merge(box(R * sx * 2.6, R * 0.25, L * 0.75, {"default": st["dark"], "top": st["hull"][1]},
                        center=(0.0, R * sy * 0.9, L * 0.05)))
            b.merge(box(R * 1.4, R * 0.7, R * 0.1, "window_lights", center=(0.0, 0.0, L / 2 * 0.97)))
        if "habring" in ex:
            ring = hoop(0.0, R * 4.0, R * 4.0, R * 0.55, "window_lights" if style != "grown" else "flesh_pale", 16)
            for k in range(4):
                a = TAU * k / 4
                ring.merge(tube([(0.0, 0.0, 0.0), (math.cos(a) * R * 4.0, math.sin(a) * R * 4.0, 0.0)],
                                [R * 0.15, R * 0.15], "gunmetal", 5))
            hab = ring
        for k in range(c["turrets"]):
            under = k % 2 == 1
            z = -L * 0.3 + L * 0.55 * (k // 2) / max(1, (c["turrets"] - 1) // 2)
            y = (-R * sy * 0.9) if under else R * sy * 0.9
            b.merge(_turret(st, 0.0, y, z, R * 0.22, under))
            guns.append({"kind": "turret", "pos": [0.0, round(y, 2), round(z, 2)]})
        for k in range(c["guns"]):
            x = (k - (c["guns"] - 1) / 2) * R * 0.8
            b.merge(cylinder(R * 0.06, R * 0.05, R * 1.2, "gunmetal", 6, "z", (x, -R * sy * 0.4, L * 0.32)))
            guns.append({"kind": "fixed", "pos": [round(x, 2), round(-R * sy * 0.4, 2), round(L * 0.35, 2)]})
    m.add("body", b)
    if hab is not None:  # the hab ring turns about the hull
        m.add("ring", hab, offset=(0.0, 0.0, L * 0.1), parent="body")
        m.meta["spin"] = {"part": "ring", "axis": "z", "rpm": round(60.0 / max(20.0, R * 4.0), 2)}
        H.joint(m, "ring", "z", 0.0, TAU, spin=TAU)
    from . import assembly as asm
    dock = (0.0, -R * sy, -L * 0.1) if L > 40 else (0.0, -R * sy, 0.0)
    asm.add_socket(m, "dock", dock, (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=max(2.0, R * 0.6),
                   kind="dock")
    m.meta["ship"] = {"class": variant, "style": style, "role": c["role"], "length": round(L, 1),
                      "stats": ship_stats(variant, style, seed), "guns": guns, "engines": engines,
                      "trim": trim, "glow": glow}
    lo, hi = m.world_mesh().bounds()
    m.meta.update(size=[round(hi[i] - lo[i], 2) for i in range(3)])
    return m


def ship_stats(variant, style="plated", seed=0):
    """A ship's game numbers: hull, shield, speed (m/s), turn (deg/s), cargo
    (t), crew, weapons (count and damage), cost and a threat rating."""
    hull, shield, speed, turn, cargo, crew, cost = BASE_STATS[variant]
    mods = STYLES[style]["mods"]
    c = SHIPS[variant]
    rng = rng_for("fleet-stats", variant, style, seed)
    j = float(rng.uniform(0.95, 1.05))
    weapons = c["turrets"] + c["guns"]
    per = {"fighter": 8, "scout": 4, "gunship": 12, "frigate": 30, "cruiser": 60, "carrier": 40}.get(variant, 10)
    out = {"hull": int(hull * mods.get("hull", 1.0) * j), "shield": int(shield * mods.get("shield", 1.0) * j),
           "regen": round(mods.get("regen", 0.0) * hull * 0.01, 1), "speed": int(speed * mods.get("speed", 1.0)),
           "turn": int(turn * mods.get("turn", 1.0)), "cargo": int(cargo * mods.get("cargo", 1.0)), "crew": crew,
           "weapons": weapons, "damage": per if weapons else 0, "damage_type": DAMAGE[STYLES[style]["weapon"]],
           "weapon": STYLES[style]["weapon"], "cost": int(cost * j)}
    out["threat"] = round((out["hull"] + out["shield"]) / 100.0 * (1 + weapons * per / 50.0), 1)
    return out


# --------------------------------------------------------------------------- orbitals

def orbital(variant="station", seed=0, style="plated", trim="armour_red", glow=None):
    """A structure in orbit, in a style (STYLES): station (a hub, docking arms
    and a turning ring), habitat (a long turning drum with windows and
    mirrors), factory (modules on a truss, glowing furnaces, containers),
    shipyard (an open frame round a hull being built), solar_farm (wide
    panel arrays), defense (a gun platform with a shield emitter), depot
    (fuel tanks round a spine), outpost (domes on a captured rock)."""
    if variant not in ORBITALS:
        raise ValueError(f"unknown orbital {variant!r}: use one of {ORBITALS}")
    st = _st(style)
    rng = rng_for("fleet-orbital", variant, style, seed)
    glow = glow or st["glow"]
    from . import assembly as asm
    from .kits import houses as H
    m = H.model(f"fleet_{variant}_{style}_{seed}", "orbital", LAYOUT)
    b, ring = Mesh(), Mesh()
    docks = []
    hull, panel, dark = st["hull"][0], st["hull"][1], st["dark"]
    solar = st.get("solar", "solar_panel")
    S = float(rng.uniform(0.85, 1.2))
    with uv_density(0.25):
        if variant == "station":
            R = 40.0 * S
            b.merge(_section([(0.0, -R * 0.9, 0.0), (0.0, -R * 0.4, 0.0), (0.0, R * 0.4, 0.0), (0.0, R * 0.9, 0.0)],
                             [R * 0.12, R * 0.22, R * 0.22, R * 0.1], hull, st["sides"]))
            b.merge(sphere(R * 0.3, panel, 4, 8, center=(0.0, 0.0, 0.0), stretch=(1.0, 0.8, 1.0)))
            if trim:
                b.merge(hoop(R * 0.25, R * 0.23, R * 0.23, R * 0.03, trim, 12, "y"))
            ring.merge(hoop(0.0, R, R, R * 0.09, "window_lights" if style != "grown" else "flesh_pale", 24, "y"))
            for k in range(4):
                a = TAU * k / 4
                ring.merge(tube([(0.0, 0.0, 0.0), (math.cos(a) * R, 0.0, math.sin(a) * R)], [R * 0.03, R * 0.03],
                                dark, 5))
            for k in range(3):  # docking arms
                a = TAU * k / 3 + 0.5
                end = (math.cos(a) * R * 0.55, -R * 0.6, math.sin(a) * R * 0.55)
                b.merge(tube([(0.0, -R * 0.55, 0.0), end], [R * 0.04, R * 0.04], dark, 6))
                b.merge(box(R * 0.08, R * 0.08, R * 0.08, glow, center=end))
                docks.append(end)
        elif variant == "habitat":
            R, L = 30.0 * S, 160.0 * S
            ring.merge(_section([(0.0, 0.0, -L / 2), (0.0, 0.0, L / 2)], [R, R], hull, max(12, st["sides"])))
            for k in range(3):  # window strips down the drum
                a = TAU * k / 3
                ring.merge(box(R * 0.35, R * 0.04, L * 0.9, "window_lights" if style != "grown" else "flesh_pale")
                           .transformed(compose(rot_z(a), translate(0.0, R * 1.0, 0.0))))
            for k in range(3):  # mirrors opening off the drum
                a = TAU * k / 3 + TAU / 6
                ring.merge(box(R * 0.9, R * 0.03, L * 0.8, solar).transformed(
                    compose(rot_z(a), translate(0.0, R * 1.6, 0.0), rot_z(0.5))))
            for z in (-L / 2, L / 2):
                b.merge(sphere(R * 0.5, panel, 4, 8, center=(0.0, 0.0, z), stretch=(1.0, 1.0, 0.6)))
            b.merge(cylinder(R * 0.15, R * 0.15, L * 1.2, dark, 8, "z", (0.0, 0.0, 0.0)))
            docks.append((0.0, 0.0, L * 0.62))
        elif variant == "factory":
            L = 140.0 * S
            b.merge(truss((0.0, 0.0, -L / 2), (0.0, 0.0, L / 2), 10.0 * S, dark))
            for k in range(5):
                z = -L * 0.4 + L * 0.2 * k
                side = 1 if k % 2 else -1
                b.merge(_section([(side * 14.0 * S, 0.0, z - 9.0 * S), (side * 14.0 * S, 0.0, z + 9.0 * S)],
                                 [(8.0 * S, 7.0 * S)] * 2, hull, st["sides"]))
                b.merge(box(6.0 * S, 1.0 * S, 1.0 * S, dark, center=(side * 7.0 * S, 0.0, z)))
                if k % 2 == 0:  # a furnace glowing through a slot
                    b.merge(box(2.0 * S, 10.0 * S, 1.2 * S, glow, center=(side * 14.0 * S, 0.0, z + 9.1 * S)))
                for j in range(3):  # containers stacked on the truss
                    b.merge(box(5.0 * S, 5.0 * S, 10.0 * S, _pick(rng, CRATES),
                                center=(-side * 9.0 * S, (j - 1) * 5.5 * S, z)))
            b.merge(box(30.0 * S, 1.0 * S, 18.0 * S, solar, center=(0.0, 14.0 * S, -L / 2)))
            docks.append((0.0, -8.0 * S, L / 2))
        elif variant == "shipyard":
            L, W = 200.0 * S, 60.0 * S
            for x in (-W / 2, W / 2):
                for y in (-W / 2, W / 2):
                    b.merge(truss((x, y, -L / 2), (x, y, L / 2), 4.0 * S, dark))
            for k in range(5):
                z = -L / 2 + L * k / 4
                b.merge(truss((-W / 2, W / 2, z), (W / 2, W / 2, z), 4.0 * S, dark))
                b.merge(truss((-W / 2, -W / 2, z), (W / 2, -W / 2, z), 4.0 * S, dark))
                b.merge(box(3.0 * S, 3.0 * S, 3.0 * S, glow, center=(0.0, W / 2 - 3.0 * S, z)))  # welding lights
            hull_ship = ship("cruiser", seed, style, trim, glow)
            frame = hull_ship.parts["body"].mesh
            lo, hi = frame.bounds()
            k = min(L * 0.8 / (hi[2] - lo[2]), W * 0.7 / max(1e-6, hi[0] - lo[0]))
            half = Mesh()
            for t in frame.tris:  # only the stern half is plated yet
                if max(p[2] for p in t[:3]) < (lo[2] + hi[2]) / 2:
                    half.tris.append(t)
            b.merge(half.transformed(compose(rot_y(0.0), scale(k))))
            sx, sy = st["stretch"]
            Rr = SHIPS["cruiser"]["r"] * SHIPS["cruiser"]["L"] * k
            for j in range(6):  # the bare ribs of the bow
                z = L * 0.05 + L * 0.06 * j
                b.merge(hoop(z, Rr * sx, Rr * sy, Rr * 0.05, dark, 10))
            b.merge(box(Rr * 0.3, Rr * 0.3, L * 0.4, dark, center=(0.0, -Rr * sy, L * 0.2)))
            docks.append((W / 2 + 6.0 * S, 0.0, 0.0))
        elif variant == "solar_farm":
            L = 220.0 * S
            b.merge(truss((-L / 2, 0.0, 0.0), (L / 2, 0.0, 0.0), 6.0 * S, dark))
            for k in range(8):
                x = -L * 0.45 + L * 0.9 * k / 7
                if abs(x) < 18.0 * S:
                    continue
                for sd in (1, -1):
                    b.merge(box(22.0 * S, 0.6 * S, 34.0 * S, {"default": solar, "bottom": dark},
                                center=(x, 0.0, sd * 22.0 * S)))
            b.merge(_section([(0.0, -10.0 * S, 0.0), (0.0, 10.0 * S, 0.0)], [(12.0 * S, 12.0 * S)] * 2, hull,
                             st["sides"]))
            b.merge(cylinder(1.0 * S, 1.0 * S, 30.0 * S, dark, 6, "y", (0.0, 25.0 * S, 0.0)))
            b.merge(sphere(3.0 * S, glow, 3, 6, center=(0.0, 40.0 * S, 0.0)))  # the beam emitter
            docks.append((0.0, -12.0 * S, 0.0))
        elif variant == "defense":
            R = 30.0 * S
            b.merge(_section([(0.0, -R * 0.25, 0.0), (0.0, R * 0.25, 0.0)], [(R, R), (R * 0.8, R * 0.8)], hull,
                             max(6, st["sides"])))
            for k in range(6):
                a = TAU * k / 6
                for under in (False, True):
                    t = _turret(st, math.cos(a) * R * 0.6, (-R * 0.25 if under else R * 0.2), math.sin(a) * R * 0.6,
                                R * 0.12, under)
                    b.merge(t.transformed(compose(translate(math.cos(a) * R * 0.6, 0.0, math.sin(a) * R * 0.6),
                                                  rot_y(math.pi / 2 - a),
                                                  translate(-math.cos(a) * R * 0.6, 0.0, -math.sin(a) * R * 0.6))))
            b.merge(sphere(R * 0.25, glow, 4, 8, center=(0.0, R * 0.45, 0.0)))  # the shield emitter
            if trim:
                b.merge(hoop(0.0, R * 1.0, R * 1.0, R * 0.04, trim, 16, "y"))
            docks.append((0.0, -R * 0.3, 0.0))
        elif variant == "depot":
            L = 90.0 * S
            b.merge(truss((0.0, -L / 2, 0.0), (0.0, L / 2, 0.0), 6.0 * S, dark))
            for k in range(4):
                y = -L * 0.35 + L * 0.7 * k / 3
                for j in range(4):
                    a = TAU * j / 4 + k * 0.4
                    b.merge(sphere(8.0 * S, _pick(rng, [hull, panel, trim or panel]), 4, 8,
                                   center=(math.cos(a) * 12.0 * S, y, math.sin(a) * 12.0 * S)))
            b.merge(box(8.0 * S, 8.0 * S, 8.0 * S, glow, center=(0.0, L / 2 + 4.0 * S, 0.0)))
            docks.append((0.0, -L / 2 - 3.0 * S, 0.0))
        else:  # outpost: domes and masts on a captured rock
            from .kits import nature as N
            R = 50.0 * S
            rock = N.rock(H.rng_for("fleet-rock", style, seed), R, "rock_dark", 0.8, 0.3, 0.0, 5, 9)
            lo, hi = rock.bounds()
            b.merge(rock.transformed(translate(0.0, -hi[1] + R * 0.05, 0.0)))  # its top a little above the origin
            for k in range(4):
                a = TAU * k / 4 + 0.3
                c = (math.cos(a) * R * 0.35, R * 0.05, math.sin(a) * R * 0.35)
                b.merge(sphere(R * 0.15, "glass" if style != "grown" else "veined", 4, 8, center=c, hemisphere=True))
                b.merge(cylinder(R * 0.16, R * 0.16, R * 0.06, panel, 10, "y", (c[0], c[1] - R * 0.02, c[2])))
            b.merge(cylinder(R * 0.02, R * 0.02, R * 0.7, dark, 6, "y", (0.0, R * 0.35, 0.0)))
            b.merge(_sensor(st, 0.0, R * 0.7, 0.0, R * 0.25))
            docks.append((R * 0.6, R * 0.1, 0.0))
    m.add("body", b)
    if len(ring):
        m.add("ring", ring, parent="body")
        m.meta["spin"] = {"part": "ring", "axis": "z" if variant == "habitat" else "y",
                          "rpm": round(60.0 / max(30.0, 2 * math.pi * 40.0 * S) * 9.5, 2)}
        H.joint(m, "ring", m.meta["spin"]["axis"], 0.0, TAU, spin=TAU)
    for k, d in enumerate(docks):
        asm.add_socket(m, f"dock_{k}", tuple(round(v, 2) for v in d), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0),
                       part="body", size=8.0, kind="dock")
    lo, hi = m.world_mesh().bounds()
    size = [round(hi[i] - lo[i], 1) for i in range(3)]
    m.meta.update(size=size)
    m.meta["orbital"] = {"kind": variant, "style": style, "size": size, "docks": len(docks), "trim": trim,
                         "glow": glow, "role": ORBITAL_ROLES[variant]}
    return m


ORBITAL_ROLES = {"station": "trade and docking", "habitat": "living space", "factory": "industry",
                 "shipyard": "builds ships", "solar_farm": "power", "defense": "defence", "depot": "fuel",
                 "outpost": "mining and watch"}


def _pick(rng, seq):
    return seq[int(rng.integers(len(seq)))]


# --------------------------------------------------------------------------- factions

TEMPERAMENTS = {  # how a faction behaves towards strangers: (attitude, what it does most)
    "expansionist": ("hostile", ["patrol", "fleet", "raid"]),
    "mercantile": ("friendly", ["convoy", "trader", "miner"]),
    "isolationist": ("neutral", ["patrol", "miner"]),
    "pious": ("neutral", ["convoy", "patrol"]),
    "predatory": ("hostile", ["raid", "fleet", "patrol"]),
}
CREW_CASTES = {"captain": "chief", "pilot": "hunter", "marine": "warrior", "crew": "worker", "envoy": "elder"}
HUMAN_CREW = {"captain": "corpo", "pilot": "netrunner", "marine": "street_samurai", "crew": "medtech",
              "envoy": "corpo"}
RACE_THEMES = ["human", "furrian", "horror", "cybernetic", "robotic", "humanoid"]  # each with a STYLE


def faction(theme="human", world=0, era="space", seed=0, name=None, temperament=None):
    """A spacefaring faction of a race: {"id", "name", "theme", "world", "era",
    "style", "trim", "glow", "colour", "temperament", "attitude", "race"
    (its main folk species' id, name and label; None for humans), "ships"
    and "orbitals" (what it builds: class: model ref), "interiors" (the
    orbitals you can walk through and land in: kind: a walkable/orbital
    ref in the faction's hull, the same seed as its outside), "crew" (role:
    model ref)}. theme: "human" or an alien theme with folk (procibattle.alien)."""
    from . import civ
    if era not in ("scifi", "space"):
        raise ValueError(f"only scifi and space factions go to space, not {era!r}")
    style = THEME_STYLES.get(theme)
    if style is None:
        raise ValueError(f"no ship style for theme {theme!r}: use one of {sorted(THEME_STYLES)}")
    rng = rng_for("fleet-faction", theme, world, era, seed)
    race = None
    trim = TRIMS[int(rng.integers(len(TRIMS)))]
    glow = STYLES[style]["glow"]
    if theme != "human":
        from . import alien
        folk = [sp for sp in alien.roster(theme, world, era=era) if sp.get("culture")]
        if not folk:
            raise ValueError(f"theme {theme!r} has no folk to fly ships")
        sp = folk[int(rng.integers(len(folk)))]
        race = {"id": sp["id"], "name": sp["name"], "label": sp["label"]}
        cult = sp["culture"]
        trim = cult.get("armour") if cult.get("armour") in civ.ARMOURS else trim
        if glow.startswith("energy_"):  # grown hulls keep their ichor
            glow = cult.get("glow") or glow
        crew = {role: alien.model_ref(sp, caste=caste) for role, caste in CREW_CASTES.items()}
    else:
        crew = {role: {"asset": "characters/cyber", "variant": v, "seed": int(rng.integers(1 << 20)), "params": {}}
                for role, v in HUMAN_CREW.items()}
    temperament = temperament or list(TEMPERAMENTS)[int(rng.integers(len(TEMPERAMENTS)))]
    words = Names(int(rng.integers(1 << 30)), ["hard", "clipped", "grand"][int(rng.integers(3))])
    if name is None:
        name = words.faction()
        if race and rng.random() < 0.5:
            name = f"{race['name']} {_pick(rng, ['Dominion', 'Concord', 'Hegemony', 'Reach', 'Swarm', 'Compact'])}"
    colour = [int(v) for v in rng.integers(60, 240, 3)]
    look = {"style": style, "trim": trim, "glow": glow}
    seeds = {k: int(rng.integers(1 << 20)) for k in _SEED_ORDER + ORBITALS + SHIP_CLASSES[10:]}
    return {"id": f"{theme}-{world}-{era}-{seed}", "name": name, "theme": theme, "world": world, "era": era,
            "style": style, "trim": trim, "glow": glow, "colour": colour, "temperament": temperament,
            "attitude": TEMPERAMENTS[temperament][0], "race": race, "names": words.style,
            "ships": {k: {"asset": "fleet/ship", "variant": k, "seed": seeds[k], "params": dict(look)}
                      for k in SHIP_ERAS[era]},
            "orbitals": {k: {"asset": "fleet/orbital", "variant": k, "seed": seeds[k], "params": dict(look)}
                         for k in ORBITAL_ERAS[era]},
            "interiors": {k: {"asset": "walkable/orbital", "variant": k, "seed": seeds[k], "params": {"look": style}}
                          for k in ORBITAL_ERAS[era] if k in WALKABLE_ORBITALS},
            "crew": crew}


def look(f):
    """The style, trim and glow of a faction, as keyword arguments for ship() and orbital()."""
    return {"style": f["style"], "trim": f["trim"], "glow": f["glow"]}


# --------------------------------------------------------------------------- encounters and NPCs

ENCOUNTERS = {  # kind: ([(class, count lo, hi)], attitude override or None, what they say)
    "patrol": ([("fighter", 2, 4), ("frigate", 0, 1)], None, "patrol"),
    "convoy": ([("freighter", 2, 4), ("gunship", 1, 2)], "neutral", "convoy"),
    "raid": ([("gunship", 2, 4), ("fighter", 2, 5)], "hostile", "raid"),
    "trader": ([("freighter", 1, 1), ("shuttle", 0, 1)], "friendly", "trader"),
    "miner": ([("miner", 1, 2), ("scout", 0, 1)], "neutral", "miner"),
    "fleet": ([("cruiser", 1, 1), ("frigate", 1, 3), ("fighter", 4, 8)], None, "fleet"),
    "flagship": ([("carrier", 1, 1), ("cruiser", 1, 2), ("frigate", 2, 3), ("fighter", 6, 10)], None, "fleet"),
    "colonists": ([("colony", 1, 1), ("frigate", 1, 2)], "neutral", "colonists"),
}
HAILS = {
    "hostile": ["Cut your drive and prepare to be boarded.", "You are trespassing in {faction} space.",
                "Nothing leaves this system without our leave.", "Your cargo or your hull. Choose."],
    "neutral": ["State your business, {player}.", "Keep your distance and your guns cold.",
                "{faction} vessel acknowledging. Proceed.", "We have no quarrel with you. Keep it so."],
    "friendly": ["Good to see a friendly hull out here.", "{faction} welcomes you, {player}. Dock if you need to.",
                 "We have goods to trade, if you have credit.", "Safe lanes, traveller."],
}
GOODS = ["fuel cells", "ore", "alloys", "medical supplies", "machine parts", "food", "water ice", "weapons",
         "luxuries", "data cores", "exotic matter", "crystals"]
STYLE_GOODS = {"grown": ["spawn sacs", "living hull", "ichor"], "sleek": ["furs", "spices", "fine cloth"],
               "augmented": ["implants", "neural lace", "grafts", "synthetic muscle"],
               "lattice": ["processors", "drone parts", "nanites"],
               "plated": ["electronics", "textiles"]}
NPC_ROLES = {  # role: (crew model, what they do)
    "captain": ("captain", "commands a ship"), "trader": ("crew", "buys and sells"),
    "envoy": ("envoy", "speaks for the faction"), "bounty_hunter": ("pilot", "hands out bounties"),
    "pirate": ("marine", "demands tribute"), "engineer": ("crew", "repairs and refits"),
    "quartermaster": ("crew", "sells ships and gear"), "pilot": ("pilot", "flies escort for hire"),
}


def encounter(f, kind="patrol", seed=0, player="traveller"):
    """A group of a faction's ships met in space: {"kind", "faction", "attitude",
    "hail", "ships": [{"class", "model" (ref), "stats", "offset" (metres,
    in formation), "pilot" (an npc)}]}. The faction's era limits the classes."""
    if kind not in ENCOUNTERS:
        raise ValueError(f"unknown encounter {kind!r}: use one of {list(ENCOUNTERS)}")
    rng = rng_for("fleet-encounter", f["id"], kind, seed)
    groups, attitude, _ = ENCOUNTERS[kind]
    attitude = attitude or f["attitude"]
    if kind == "raid":
        attitude = "hostile"
    allowed = SHIP_ERAS[f["era"]]
    ships = []
    for cls, lo, hi in groups:
        if cls not in allowed:
            cls = {"cruiser": "frigate", "carrier": "frigate", "colony": "freighter"}.get(cls, cls)
            if cls not in allowed:
                continue
        for _ in range(int(rng.integers(lo, hi + 1))):
            ref = dict(f["ships"][cls], seed=int(rng.integers(1 << 20)))
            k = len(ships)
            spacing = SHIPS[cls]["L"] * 2.5
            off = [round((k % 2 * 2 - 1) * spacing * ((k + 1) // 2) * 0.6, 1), round(float(rng.uniform(-1, 1)) *
                                                                                    spacing * 0.2, 1),
                   round(-spacing * ((k + 1) // 2), 1)]
            ships.append({"class": cls, "model": ref, "stats": ship_stats(cls, f["style"], ref["seed"]),
                          "offset": off if k else [0.0, 0.0, 0.0],
                          "pilot": npc(f, "captain" if not k else "pilot", int(rng.integers(1 << 20)), player)})
    lines = HAILS[attitude]
    hail = lines[int(rng.integers(len(lines)))].format(faction=f["name"], player=player)
    return {"kind": kind, "faction": f["id"], "faction_name": f["name"], "attitude": attitude, "hail": hail,
            "ships": ships, "threat": round(sum(s["stats"]["threat"] for s in ships), 1)}


def npc(f, role="trader", seed=0, player="traveller"):
    """Someone of a faction to talk to: {"name", "title", "role", "does",
    "model" (ref), "attitude", "lines", and by role "wares" (trader,
    quartermaster), "bounty" (bounty_hunter), "demand" (pirate)}."""
    if role not in NPC_ROLES:
        raise ValueError(f"unknown npc role {role!r}: use one of {list(NPC_ROLES)}")
    rng = rng_for("fleet-npc", f["id"], role, seed)
    words = Names(int(rng.integers(1 << 30)), f.get("names", "hard"))
    crew_role, does = NPC_ROLES[role]
    model = dict(f["crew"][crew_role])
    if model["asset"] == "alien/species":
        model["params"] = dict(model["params"], individual=int(rng.integers(1, 9999)))
    else:
        model["seed"] = int(rng.integers(1 << 20))
    attitude = f["attitude"]
    if role == "pirate":
        attitude = "hostile"
    elif role in ("trader", "quartermaster", "engineer") and attitude == "hostile":
        attitude = "neutral"  # business is business
    name = f"{words.word().capitalize()} {words.word().capitalize()}"
    title = {"captain": "Captain", "envoy": "Envoy", "bounty_hunter": "Hunter", "pirate": "Raider",
             "engineer": "Chief", "quartermaster": "Quartermaster", "pilot": "Pilot", "trader": "Merchant"}[role]
    lines = [HAILS[attitude][int(rng.integers(len(HAILS[attitude])))].format(faction=f["name"], player=player)]
    out = {"name": name, "title": title, "role": role, "does": does, "faction": f["id"], "model": model,
           "attitude": attitude, "lines": lines}
    goods = GOODS + STYLE_GOODS.get(f["style"], [])
    if role in ("trader", "quartermaster"):
        stock = []
        for g in sorted({goods[int(rng.integers(len(goods)))] for _ in range(5)}):
            stock.append({"item": g, "price": int(rng.integers(20, 400)), "amount": int(rng.integers(1, 60))})
        if role == "quartermaster":
            for cls in sorted({SHIP_ERAS[f["era"]][int(rng.integers(len(SHIP_ERAS[f["era"]])))] for _ in range(3)}):
                stock.append({"item": f"{cls} hull", "ship": cls, "price": ship_stats(cls, f["style"])["cost"],
                              "amount": 1})
        out["wares"] = stock
        out["lines"].append(f"I deal in {stock[0]['item']} mostly. Have a look.")
    elif role == "bounty_hunter":
        mark = f"{words.word().capitalize()} the {['Butcher', 'Ghost', 'Knife', 'Hollow', 'Red'][int(rng.integers(5))]}"
        out["bounty"] = {"target": mark, "reward": int(rng.integers(5, 60)) * 100, "ship": ["gunship", "fighter",
                                                                                          "frigate"][
            int(rng.integers(3))]}
        out["lines"].append(f"{mark} is worth {out['bounty']['reward']} to us. Bring proof.")
    elif role == "pirate":
        out["demand"] = int(rng.integers(5, 40)) * 50
        out["lines"].append(f"{out['demand']} credits and you fly on. Otherwise we take it from the wreck.")
    elif role == "envoy":
        out["lines"].append(f"{f['name']} remembers its friends, {player}. And its enemies.")
    return out


# --------------------------------------------------------------------------- in a galaxy

# how often a galaxy territory's faction is each race
GALAXY_RACES = {"human": 4, "furrian": 2, "horror": 2, "cybernetic": 2, "robotic": 2, "humanoid": 2}


def galaxy_faction(g, k):
    """The fleet.faction of territory k of a procibattle.galaxy.Galaxy (its
    race from g.factions[k]["race"]), named as the galaxy names it."""
    info = g.factions[k]
    race = info.get("race") or {"theme": "human", "era": "space", "world": 0}
    return faction(race["theme"], race["world"], race["era"], seed=g.seed * 31 + k, name=info["name"])


def presence(g, i, seed=0):
    """What flies and orbits in system i of a galaxy: {"owner" (a faction or
    None), "orbitals": [{"kind", "model", "near"}], "traffic": [encounters]}.
    Unclaimed systems get pirates and traders."""
    s = g.systems[i]
    rng = rng_for("fleet-presence", g.seed, i, seed)
    f = galaxy_faction(g, s["owner"]) if s.get("owner") is not None else None
    out = {"owner": f["id"] if f else None, "owner_name": f["name"] if f else None, "orbitals": [], "traffic": []}
    if f:
        kinds = ORBITAL_ERAS[f["era"]]
        capital = g.factions[s["owner"]]["capital"] == i
        n = int(rng.integers(3, 6)) if capital else int(rng.integers(1, 3))
        for j in range(n):
            kind = kinds[int(rng.integers(len(kinds)))] if j else ("station" if capital else kinds[
                int(rng.integers(len(kinds)))])
            ref = dict(f["orbitals"][kind], seed=int(rng.integers(1 << 20)))
            out["orbitals"].append({"kind": kind, "model": ref, "near": ["planet", "star", "belt"][
                int(rng.integers(3))]})
        likes = TEMPERAMENTS[f["temperament"]][1]
        for _ in range(int(rng.integers(1, 4))):
            out["traffic"].append(encounter(f, likes[int(rng.integers(len(likes)))], int(rng.integers(1 << 20))))
        if capital:
            out["traffic"].append(encounter(f, "flagship" if f["era"] == "space" else "fleet", seed))
    else:
        theme = RACE_THEMES[int(rng.integers(len(RACE_THEMES)))]
        pirates = faction(theme, int(rng.integers(100)), "space", seed=int(rng.integers(1 << 20)),
                          temperament="predatory")
        pirates["name"] = f"{pirates['name'].split()[0]} Raiders"
        out["traffic"].append(encounter(pirates, "raid", seed))
        if rng.random() < 0.5:
            traders = faction("human", 0, "space", seed=int(rng.integers(1 << 20)), temperament="mercantile")
            out["traffic"].append(encounter(traders, "trader", seed))
    return out
