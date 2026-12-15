"""Civilisations of the intelligent alien races (procibattle.alien's folk):
how far a race has come, its culture, its castes, and the gear and arms
that dress each individual. Any race whose archetype is folk uses it, so
every theme with people (furrian, horror...) gets every era.

Eras (development levels), with what the castes are called in each:

  tribal  stone, bronze or iron: spears, bows, axes, shields; tunics,
          harnesses, mantles, feathers     (worker, hunter, warrior, elder, chief)
  modern  industrial: rifles, shotguns, pistols; uniforms, flak vests,
          helmets, caps, backpacks, medals (worker, scout, soldier, elder, commander)
  scifi   energy arms: blasters, energy blades and shields; moulded
          armour, visored helmets, power packs  (technician, ranger, trooper, sage, commander)
  space   spacefaring: pressure suits, domed helmets and life-support
          packs over everything; their own ships and orbitals
          (procibattle.alien's space side)  (crew, pilot, marine, envoy, captain)

    from procibattle import alien
    sp = alien.species("furrian", 4, 0, era="scifi")
    m = alien.build(sp, 7, caste="warrior")      # a trooper with a blaster
    m.meta["title"], m.meta["held"]              # "trooper", {"right": "blaster", ...}

A culture is a plain dict made once per species and era (culture(rng,
era)): its cloth, leather, armour and metal, energy colour, ornament,
paint, and the arms and shields of each caste. dress() puts a caste's
gear on a built body: clothes and armour are merged into the parts they
sit on (body, neck, head, legs); what is held is its own part, held_r in
the right hand's socket, and a shield is the part `shield` on the left
forearm, so a game can hide or swap them.

Held items lie along the item's +Y from the grip, tilted forward by
beast.HELD_TILT; procibattle.beast's reared-up clips turn held_r at the
wrist so a spear is carried upright, a blow lands forward and a gun
(shoot_up) points ahead.
"""

import math

from .beast import HELD_TILT, cone, tube
from .mesh import Mesh, box, cylinder, rot_x, sphere

ERAS = ["tribal", "modern", "scifi", "space"]
CASTES = ["worker", "hunter", "warrior", "elder", "chief"]
WEIGHTS = {"worker": 4, "hunter": 3, "warrior": 3, "elder": 1, "chief": 0.5}
FIGHTERS = ["hunter", "warrior", "chief"]
TITLES = {
    "tribal": dict(worker="worker", hunter="hunter", warrior="warrior", elder="elder", chief="chief"),
    "modern": dict(worker="worker", hunter="scout", warrior="soldier", elder="elder", chief="commander"),
    "scifi": dict(worker="technician", hunter="ranger", warrior="trooper", elder="sage", chief="commander"),
    "space": dict(worker="crew", hunter="pilot", warrior="marine", elder="envoy", chief="captain"),
}

# --------------------------------------------------------------------------- materials

CLOTHS = ["cloth_red", "cloth_blue", "cloth_green", "cloth_purple", "cloth_white", "cloth_brown", "cloth_tan",
          "cloth_orange", "cloth_teal", "cloth_maroon", "cloth_woven", "linen", "canvas"]
UNIFORMS = ["uniform_khaki", "uniform_navy", "uniform_grey", "cloth_olive", "camo_cloth"]
SUITS = ["tech_suit", "suit_white", "uniform_grey", "uniform_navy", "armour_black"]
SPACESUITS = ["suit_white", "suit_orange", "tech_suit", "suit_white"]
ARMOURS = ["armour_white", "armour_black", "armour_red", "armour_blue"]
ENERGIES = ["energy_blue", "energy_red", "energy_green", "energy_violet"]
LEATHERS = ["leather", "leather_dark"]
WOODS = ["dark_wood", "wood_light"]
TECHS = {  # tribal metalwork: blade or head, fittings, armour, ornament
    "stone": dict(edge=["rock_grey", "obsidian", "bone"], fit=["rope", "bone"], armour=["leather", "leather_dark"],
                  ornament=["beads", "bone", "feathers", "amber"]),
    "bronze": dict(edge=["copper", "brass"], fit=["brass", "copper"], armour=["brass", "leather"],
                   ornament=["beads", "gold", "brass", "feathers"]),
    "iron": dict(edge=["steel", "iron"], fit=["iron", "brass"], armour=["iron", "steel"],
                 ornament=["gold", "silver", "beads"]),
}

# --------------------------------------------------------------------------- what each caste wears and carries

GEAR = {
    "tribal": dict(worker=["belt", "satchel"], hunter=["harness", "belt", "quiver"],
                   warrior=["vest", "belt", "shoulders", "helmet"], elder=["mantle", "necklace", "headdress"],
                   chief=["mantle", "vest", "necklace", "circlet"]),
    "modern": dict(worker=["jacket", "trousers", "belt", "cap"],
                   hunter=["jacket", "trousers", "webbing", "backpack", "cap"],
                   warrior=["jacket", "trousers", "flak", "belt", "helmet_modern", "backpack"],
                   elder=["jacket", "coat", "medals"],
                   chief=["jacket", "trousers", "belt", "medals", "peaked_cap"]),
    "scifi": dict(worker=["jumpsuit", "toolbelt", "goggles"],
                  hunter=["jumpsuit", "armour_light", "visor_helmet", "powerpack"],
                  warrior=["jumpsuit", "armour", "shoulders_tech", "visor_helmet", "powerpack"],
                  elder=["jumpsuit", "robe", "circlet_tech"],
                  chief=["jumpsuit", "armour", "cape", "crest_helmet"]),
    "space": dict(worker=["spacesuit", "space_helmet", "lifepack"],
                  hunter=["spacesuit", "armour_light", "space_helmet", "lifepack"],
                  warrior=["spacesuit", "armour", "shoulders_tech", "space_helmet", "lifepack"],
                  elder=["jumpsuit", "robe", "circlet_tech"],
                  chief=["spacesuit", "armour", "cape", "crest_helmet"]),
}
ARMS = {
    "tribal": dict(worker=["tool", "tool", None], hunter=["spear", "bow"], warrior=["spear", "axe", "club", "sword"],
                   elder=["staff"], chief=["spear", "sword", "axe"]),
    "modern": dict(worker=["wrench", None], hunter=["rifle_scoped", "rifle"], warrior=["rifle", "shotgun", "rifle"],
                   elder=["cane"], chief=["pistol"]),
    "scifi": dict(worker=["scanner", "cutter"], hunter=["blaster"], warrior=["blaster", "energy_blade", "blaster"],
                  elder=["scepter"], chief=["energy_pistol", "energy_blade"]),
    "space": dict(worker=["cutter", "scanner"], hunter=["blaster", "energy_pistol"],
                  warrior=["blaster", "blaster", "energy_blade"], elder=["scepter"],
                  chief=["energy_pistol", "energy_blade"]),
}
SHIELDS = {"tribal": dict(warrior=0.7, chief=0.4), "modern": {}, "scifi": dict(warrior=0.35),
           "space": dict(warrior=0.25)}
DAMAGE = {"spear": "pierce", "bow": "pierce", "sword": "slash", "axe": "slash", "club": "blunt", "staff": "blunt",
          "tool": "blunt", "rifle": "pierce", "rifle_scoped": "pierce", "shotgun": "pierce", "pistol": "pierce",
          "wrench": "blunt", "cane": "blunt", "scanner": "blunt", "cutter": "fire", "blaster": "energy",
          "energy_pistol": "energy", "energy_blade": "energy", "scepter": "energy", None: "slash"}
RANGED = {"bow", "rifle", "rifle_scoped", "shotgun", "pistol", "blaster", "energy_pistol"}


def culture(rng, era="tribal"):
    """A race's culture in an era: its cloth, leather, armour and metal, energy
    colour, ornament, face paint, and the arms and shields of each caste
    (JSON-friendly)."""
    if era not in ERAS:
        raise ValueError(f"unknown era {era!r}: use one of {ERAS}")

    def pick(options):
        return options[int(rng.integers(len(options)))]
    c = {"era": era, "leather": pick(LEATHERS), "wood": pick(WOODS), "paint": pick([None, None, "paint_white",
                                                                                     "paint_red"])}
    if era == "tribal":
        tech = pick(["stone", "stone", "bronze", "bronze", "iron"])
        t = TECHS[tech]
        c.update(tech=tech, cloth=[pick(CLOTHS), pick(CLOTHS)], edge=pick(t["edge"]), fit=pick(t["fit"]),
                 armour=pick(t["armour"]), ornament=pick(t["ornament"]), glow=None)
    elif era == "modern":
        c.update(tech="modern", cloth=[pick(UNIFORMS), pick(CLOTHS)], edge="gunmetal", fit=pick(["brass", "gunmetal"]),
                 armour=pick(["gunmetal", "cloth_olive", "uniform_grey", "kevlar"]),
                 ornament=pick(["brass", "gold", "silver"]), glow=None)
    else:
        c.update(tech=era, cloth=[pick(SPACESUITS if era == "space" else SUITS), pick(SUITS + CLOTHS[:4])],
                 edge=pick(["gunmetal", "chrome", "carbon"]), fit="chrome", armour=pick(ARMOURS),
                 ornament=pick(["gold", "silver", "chrome"]), glow=pick(ENERGIES))
    arms, shields = {}, {}
    for caste in CASTES:
        options = [a for a in ARMS[era][caste] if not (a == "sword" and c["tech"] == "stone")] or [None]
        arms[caste] = pick(options)
        shields[caste] = bool(rng.random() < SHIELDS[era].get(caste, 0.0)) and arms[caste] not in RANGED | {
            "staff", "scepter"}
    c.update(arms=arms, shields=shields)
    return c


def pick_caste(rng):
    x, total = float(rng.random()) * sum(WEIGHTS.values()), 0.0
    for c, w in WEIGHTS.items():
        total += w
        if x < total:
            return c
    return CASTES[-1]


def title(era, caste):
    return TITLES[era][caste]


# --------------------------------------------------------------------------- shapes of the body

def _verts(mesh):
    return [p for t in mesh.tris for p in t[:3]]


def _section(points, z, band):
    """(half width, lowest y, highest y) of the points within band of z."""
    near = [p for p in points if abs(p[2] - z) <= band] or points
    return max(abs(p[0]) for p in near), min(p[1] for p in near), max(p[1] for p in near)


def _ring(rx_ry, at, axis, mat, thick, sides=10):
    """A band round an axis: a closed tube along a circle (or ellipse)."""
    rx, ry = rx_ry
    pts = []
    for k in range(sides + 1):
        a = 2 * math.pi * k / sides
        u, v = math.cos(a) * rx, math.sin(a) * ry
        pts.append((at[0] + u, at[1] + v, at[2]) if axis == "z" else (at[0] + u, at[1], at[2] + v) if axis == "y"
                   else (at[0], at[1] + v, at[2] + u))
    return tube(pts, [thick] * len(pts), mat, 5, caps=(False, False))


def _band(body, z, length, grow, mat, sides=10):
    """A band of cloth or leather round the body at z (a short open tube)."""
    pts = _verts(body)
    out = []
    for dz in (-length / 2, length / 2):
        rx, y0, y1 = _section(pts, z + dz, max(length, 0.04))
        out.append(((0.0, (y0 + y1) / 2, z + dz), (rx * grow, (y1 - y0) / 2 * grow)))
    return tube([p for p, _ in out], [r for _, r in out], mat, sides, caps=(False, False))


def _wrap(body, zs, grow, mat, sides=10):
    """Cloth wrapped round the body over the stretch of zs (front to back)."""
    pts = _verts(body)
    rings, radii = [], []
    band = abs(zs[1] - zs[0]) * 0.6
    for z in zs:
        rx, y0, y1 = _section(pts, z, band)
        rings.append((0.0, (y0 + y1) / 2, z))
        radii.append((rx * grow, (y1 - y0) / 2 * grow))
    return tube(rings, radii, mat, sides, caps=(False, False))


def _sleeve(m, part, length, mat, start=0.0, end=0.85, grow=1.18):
    """A sleeve (or trouser leg) round a leg part that hangs along -Y."""
    pts = _verts(m.parts[part].mesh)
    rings, radii = [], []
    for f in (start, (start + end) / 2, end):
        y = -length * f
        near = [p for p in pts if abs(p[1] - y) <= length * 0.15] or pts
        cx = sum(p[0] for p in near) / len(near)
        cz = sum(p[2] for p in near) / len(near)
        r = max(math.hypot(p[0] - cx, p[2] - cz) for p in near)
        rings.append((cx, y, cz))
        radii.append(r * grow)
    m.parts[part].mesh.merge(tube(rings, radii, mat, 8, caps=(False, False)))


class _Ctx:
    def __init__(self, m, q, c, caste, rng):
        self.m, self.q, self.c, self.caste, self.rng = m, q, c, caste, rng
        self.L = q.length
        self.body = m.parts["body"].mesh
        self.shape = _verts(self.body)
        self.cloth = c["cloth"][int(rng.integers(2))] if caste in ("worker", "hunter") else c["cloth"][0]
        self.trim = c["cloth"][1]
        self.glow = c.get("glow") or "energy_blue"
        self.add = Mesh()
        self.legs = m.meta["legs"]

    def section(self, zf, band=0.06):
        return _section(self.shape, self.L * zf, self.L * band)


# --------------------------------------------------------------------------- gear: clothes, armour, packs

def _vest(g, mat, trim=None, zs=(-0.08, 0.36)):
    a, b = zs
    stations = [a + (b - a) * k / 3 for k in range(4)]
    g.add.merge(_wrap(g.body, [g.L * z for z in stations], 1.07, mat))
    if trim:
        g.add.merge(_band(g.body, g.L * (a - 0.02), g.L * 0.03, 1.1, trim))


def vest(g):  # a tunic, or a cuirass for warriors
    _vest(g, g.c["armour"] if g.caste == "warrior" else g.cloth, g.trim)


def harness(g):  # straps round the chest and along the back
    g.add.merge(_band(g.body, g.L * 0.28, g.L * 0.04, 1.06, g.c["leather"]))
    rx, y0, y1 = g.section(0.0, 0.1)
    g.add.merge(box(rx * 0.35, g.L * 0.02, g.L * 0.7, g.c["leather"], center=(0.0, y1 + g.L * 0.005, 0.0)))


def belt(g, mat=None, pouches=0.6):
    L = g.L
    z = -L * 0.2
    g.add.merge(_band(g.body, z, L * 0.05, 1.08, mat or g.c["leather"]))
    rx, y0, y1 = g.section(-0.2, 0.05)
    g.add.merge(box(rx * 0.3, rx * 0.25, L * 0.02, g.c["fit"], center=(0.0, y0 - rx * 0.03, z)))  # the buckle
    for s in (1, -1):
        if g.rng.random() < pouches:
            g.add.merge(box(L * 0.04, L * 0.09, L * 0.08, mat or g.c["leather"],
                            center=(s * rx * 1.12, (y0 + y1) / 2 - L * 0.02, z - L * 0.04)))


def satchel(g):
    L = g.L
    rx, y0, y1 = g.section(-0.05)
    s = 1 if g.rng.random() < 0.5 else -1
    g.add.merge(box(L * 0.06, L * 0.16, L * 0.2, g.cloth, center=(s * rx * 1.18, (y0 + y1) / 2 - L * 0.03, -L * 0.05)))
    g.add.merge(_band(g.body, L * 0.15, L * 0.03, 1.07, g.c["leather"]))


def quiver(g):
    L = g.L
    rx, y0, y1 = g.section(0.05, 0.1)
    q0, q1 = (rx * 0.4, y1 + L * 0.03, L * 0.25), (-rx * 0.2, y1 + L * 0.08, -L * 0.2)
    g.add.merge(tube([q0, q1], [L * 0.045, L * 0.05], g.c["leather"], 7))
    for k in range(3):
        base = (q0[0] + (k - 1) * L * 0.02, q0[1], q0[2])
        g.add.merge(cone(base, (base[0], base[1] + L * 0.03, base[2] + L * 0.1), L * 0.02, "feathers", 3))


def _slab_over_back(g, mat, zfs=(0.42, 0.25, 0.05, -0.15, -0.28), wide=1.2):
    pts, rad = [], []
    for zf in zfs:
        rx, y0, y1 = g.section(zf)
        ry = (y1 - y0) * 0.22
        pts.append((0.0, y1 + g.L * 0.03 - ry, g.L * zf))
        rad.append((rx * wide, ry))
    g.add.merge(tube(pts, rad, mat, 10))


def mantle(g):  # a cloak over the shoulders and back
    mat = g.c["cloth"][0] if g.caste == "chief" else "cloth_woven" if g.rng.random() < 0.5 else g.c["cloth"][0]
    _slab_over_back(g, mat)


def coat(g):  # a long coat: a mantle down to the hips, in the second colour
    _slab_over_back(g, g.trim, (0.44, 0.2, -0.05, -0.3, -0.42), 1.16)


def cape(g):
    _slab_over_back(g, g.c["cloth"][1], (0.42, 0.2, -0.05, -0.3, -0.45), 1.25)


def robe(g):  # a mantle with a glowing hem
    _slab_over_back(g, g.c["cloth"][1], (0.44, 0.2, -0.05, -0.3, -0.42), 1.2)
    g.add.merge(_band(g.body, -g.L * 0.38, g.L * 0.03, 1.22, g.glow))


def shoulders(g, mat=None, size=2.0, glow=None):  # pauldrons on the forelegs
    q = g.q
    for side in ("l", "r"):
        s = 1 if side == "l" else -1
        mesh = sphere(q.leg_r * size, mat or g.c["armour"], 3, 7, center=(s * q.leg_r * 0.5, -q.leg_r * 0.3, 0.0),
                      stretch=(1.0, 0.75, 1.25), hemisphere=True)
        if glow:
            mesh.merge(box(q.leg_r * 0.2, q.leg_r * 0.3, q.leg_r * 1.6, glow,
                           center=(s * q.leg_r * (0.5 + size * 0.9), -q.leg_r * 0.2, 0.0)))
        g.m.parts[f"upper_f{side}"].mesh.merge(mesh)


def shoulders_tech(g):
    shoulders(g, g.c["armour"], 2.4, g.glow)


def necklace(g):
    if "neck" not in g.m.parts:
        return
    q = g.q
    nr = q.neck_r
    neck = g.m.parts["neck"].mesh
    neck.merge(_ring((nr * 1.3, nr * 1.35), (0.0, 0.0, q.neck * 0.12), "z", g.c["ornament"], nr * 0.18, 12))
    neck.merge(sphere(nr * 0.3, "amber" if g.c["ornament"] != "amber" else "gold", 3, 5,
                      center=(0.0, -nr * 1.45, q.neck * 0.12)))


def _head(g):
    return g.m.parts["head"].mesh, g.q.head, g.q.head_r


def helmet(g):
    head, hl, hr = _head(g)
    head.merge(sphere(hr * 1.18, g.c["armour"], 3, 8, center=(0.0, hr * 0.12, -hl * 0.02), stretch=(1.0, 0.85, 1.3),
                      hemisphere=True))
    if g.c["tech"] != "stone":
        head.merge(cone((0.0, hr * 1.0, -hl * 0.02), (0.0, hr * 1.6, -hl * 0.15), hr * 0.12, g.c["fit"], 4))


def circlet(g, gem=None):
    head, hl, hr = _head(g)
    head.merge(_ring((hr * 0.95, hl * 0.45), (0.0, hr * 0.62, -hl * 0.02), "y", "gold", hr * 0.06, 12))
    head.merge(sphere(hr * 0.12, gem or ("crystal_glow" if g.c["tech"] == "iron" else "amber"), 2, 4,
                      center=(0.0, hr * 0.7, hl * 0.42)))


def circlet_tech(g):
    circlet(g, g.glow)


def headdress(g):
    head, hl, hr = _head(g)
    for k in range(5):
        a = (k - 2) * 0.35
        base = (math.sin(a) * hr * 0.5, hr * 0.6, -hl * 0.15)
        head.merge(cone(base, (base[0] + math.sin(a) * hr * 0.9, base[1] + hr * 1.6, base[2] - hl * 0.4), hr * 0.13,
                        "feathers" if k % 2 == 0 else g.c["ornament"], 3))


def jacket(g):  # cloth over the body and the upper forelegs
    _vest(g, g.cloth, None, (-0.22, 0.4))
    for side in ("l", "r"):
        _sleeve(g.m, f"upper_f{side}", g.legs[f"f{side}"]["upper"], g.cloth, 0.0, 0.9)
    g.add.merge(_band(g.body, g.L * 0.41, g.L * 0.03, 1.12, g.trim))  # the collar


def trousers(g):
    for side in ("l", "r"):
        _sleeve(g.m, f"upper_b{side}", g.legs[f"b{side}"]["upper"], g.cloth, 0.0, 0.95, 1.12)


def jumpsuit(g):
    jacket(g)
    trousers(g)
    for leg in ("fl", "fr", "bl", "br"):
        _sleeve(g.m, f"lower_{leg}", g.legs[leg]["lower"], g.cloth, 0.05, 0.8, 1.15)


def spacesuit(g):  # sealed: every limb covered, cuffs and a collar ring
    suit = g.c["cloth"][0]
    _vest(g, suit, None, (-0.45, 0.42))
    for leg in ("fl", "fr", "bl", "br"):
        _sleeve(g.m, f"upper_{leg}", g.legs[leg]["upper"], suit, 0.0, 1.0, 1.15)
        _sleeve(g.m, f"lower_{leg}", g.legs[leg]["lower"], suit, 0.0, 0.95, 1.2)
        _sleeve(g.m, f"lower_{leg}", g.legs[leg]["lower"], g.c["armour"], 0.8, 0.95, 1.3)  # cuffs
    g.add.merge(_band(g.body, g.L * 0.41, g.L * 0.05, 1.15, g.c["armour"]))


def flak(g):
    _vest(g, "kevlar", g.c["armour"], (0.0, 0.36))


def webbing(g):
    harness(g)
    belt(g, "cloth_olive" if g.cloth != "cloth_olive" else "uniform_khaki", 1.0)


def backpack(g, mat="canvas", cells=None):
    L = g.L
    rx, y0, y1 = g.section(0.15, 0.1)
    g.add.merge(box(rx * 1.2, L * 0.14, L * 0.26, mat, center=(0.0, y1 + L * 0.06, L * 0.12)))
    if cells:
        for s in (1, -1):
            g.add.merge(cylinder(L * 0.03, L * 0.03, L * 0.2, cells, 8, "z", (s * rx * 0.35, y1 + L * 0.14, L * 0.12)))
    else:
        g.add.merge(box(rx * 0.9, L * 0.06, L * 0.08, "rubber" if mat != "rubber" else "canvas",
                        center=(0.0, y1 + L * 0.06, L * 0.27)))


def powerpack(g):
    backpack(g, g.c["armour"], g.glow)


def lifepack(g):  # air tanks, a pack and two little thrusters
    L = g.L
    backpack(g, g.c["armour"], None)
    rx, y0, y1 = g.section(0.15, 0.1)
    for s in (1, -1):
        c = (s * rx * 0.45, y1 + L * 0.16, L * 0.1)
        g.add.merge(cylinder(L * 0.04, L * 0.04, L * 0.3, "chrome", 8, "z", c))
        g.add.merge(cone((c[0], c[1], c[2] - L * 0.15), (c[0], c[1], c[2] - L * 0.24), L * 0.035, "gunmetal", 6))
    g.add.merge(box(rx * 0.4, L * 0.02, L * 0.05, g.glow, center=(0.0, y1 + L * 0.14, L * 0.26)))


def armour(g, light=False):  # moulded plates over the chest and back, edged with light
    _vest(g, g.c["armour"], None, (0.02, 0.36) if light else (-0.12, 0.38))
    g.add.merge(_band(g.body, g.L * (0.0 if light else -0.14), g.L * 0.025, 1.12, g.glow))


def armour_light(g):
    armour(g, True)


def toolbelt(g):
    belt(g, "rubber", 1.0)
    rx, y0, y1 = g.section(-0.2, 0.05)
    g.add.merge(box(g.L * 0.03, g.L * 0.05, g.L * 0.03, g.glow, center=(rx * 1.15, (y0 + y1) / 2, -g.L * 0.28)))


def medals(g):
    rx, y0, y1 = g.section(0.4, 0.05)
    for k in range(3):
        g.add.merge(box(rx * 0.14, rx * 0.2, g.L * 0.02, g.c["ornament"],
                        center=(rx * (0.25 - 0.2 * k), (y0 + y1) / 2 + rx * 0.2, g.L * 0.44)))


def cap(g, mat=None, brim=True):
    head, hl, hr = _head(g)
    mat = mat or g.cloth
    head.merge(sphere(hr * 1.02, mat, 3, 8, center=(0.0, hr * 0.35, -hl * 0.05), stretch=(1.0, 0.6, 1.15),
                      hemisphere=True))
    if brim:
        head.merge(box(hr * 1.4, hr * 0.06, hl * 0.4, mat, center=(0.0, hr * 0.38, hl * 0.35)))


def peaked_cap(g):
    cap(g, g.c["cloth"][0])
    head, hl, hr = _head(g)
    head.merge(box(hr * 0.3, hr * 0.2, hr * 0.06, g.c["ornament"], center=(0.0, hr * 0.62, hl * 0.32)))


def helmet_modern(g):
    head, hl, hr = _head(g)
    head.merge(sphere(hr * 1.2, g.c["armour"], 3, 8, center=(0.0, hr * 0.2, -hl * 0.05), stretch=(1.05, 0.8, 1.3),
                      hemisphere=True))
    head.merge(_ring((hr * 1.25, hl * 0.62), (0.0, hr * 0.2, -hl * 0.05), "y", g.c["armour"], hr * 0.06, 12))


def goggles(g):
    head, hl, hr = _head(g)
    for s in (1, -1):
        head.merge(cylinder(hr * 0.2, hr * 0.2, hr * 0.15, "glass", 8, "z", (s * hr * 0.35, hr * 0.75, hl * 0.2)))
    head.merge(_ring((hr * 0.98, hl * 0.48), (0.0, hr * 0.62, -hl * 0.02), "y", "rubber", hr * 0.05, 12))


def visor_helmet(g, crest=False):
    head, hl, hr = _head(g)
    head.merge(sphere(hr * 1.25, g.c["armour"], 3, 8, center=(0.0, hr * 0.15, -hl * 0.05), stretch=(1.05, 0.95, 1.35),
                      hemisphere=True))
    head.merge(box(hr * 1.6, hr * 0.28, hl * 0.12, "visor", center=(0.0, hr * 0.45, hl * 0.32), top=(1.0, 0.6)))
    if crest:
        head.merge(box(hr * 0.12, hr * 0.7, hl * 0.9, g.c["cloth"][1] if g.c["cloth"][1] in ARMOURS else g.glow,
                       center=(0.0, hr * 1.25, -hl * 0.05), top=(1.0, 0.5)))


def crest_helmet(g):
    visor_helmet(g, True)


def space_helmet(g):  # a tinted dome over the whole head and muzzle, on a collar ring
    head, hl, hr = _head(g)
    q = g.q
    front = hl * 0.45 + q.snout
    length = front + hl * 0.4
    r = max(hr * 1.35, length * 0.55)
    head.merge(sphere(r, "helmet_glass", 5, 10, center=(0.0, hr * 0.1, (front - hl * 0.4) / 2),
                      stretch=(hr * 1.4 / r, hr * 1.5 / r, length * 0.62 / r)))
    head.merge(_ring((hr * 1.3, hr * 1.3), (0.0, -hr * 0.05, -hl * 0.38), "z", g.c["armour"], hr * 0.16, 12))


GEAR_PIECES = {f.__name__: f for f in (
    vest, harness, belt, satchel, quiver, mantle, coat, cape, robe, shoulders, shoulders_tech, necklace, helmet,
    circlet, circlet_tech, headdress, jacket, trousers, jumpsuit, spacesuit, flak, webbing, backpack, powerpack,
    lifepack, armour, armour_light, toolbelt, medals, cap, peaked_cap, helmet_modern, goggles, visor_helmet,
    crest_helmet, space_helmet)}


# --------------------------------------------------------------------------- dressing

def dress(m, sp, q, caste, rng):
    """Put a caste's gear (in the species' era) on a built folk body: clothes
    and ornaments merged into the parts they sit on, the held item and shield
    as parts of their own. Returns m with meta caste, title, era, held,
    damage_type and ranged."""
    c = sp["culture"]
    era = c.get("era", "tribal")
    g = _Ctx(m, q, c, caste, rng)
    for name in GEAR[era][caste]:
        GEAR_PIECES[name](g)
    m.parts["body"].mesh.merge(g.add)
    head, hl, hr = _head(g)
    if c["paint"] and era in ("tribal", "modern") and caste in ("warrior", "chief", "elder"):
        for s in (1, -1):  # stripes of face paint along the muzzle
            head.merge(box(hr * 0.12, hr * 0.04, hl * 0.4, c["paint"], center=(s * hr * 0.55, hr * 0.62, hl * 0.25)))

    held = c["arms"][caste]
    if held and "foot_fr" in m.parts:
        grip = m.meta["sockets"]["hand_r"]["pos"]
        m.add("held_r", held_item(held, q.shoulder, c), tuple(grip), (0.0, 0.0, 0.0), parent="foot_fr")
    shield = c["shields"][caste]
    if shield and "lower_fl" in m.parts:
        info = m.meta["legs"]["fl"]
        r = q.shoulder * 0.28
        if c.get("glow"):  # an energy shield: a glowing disc in a rim
            sh = cylinder(r, r, q.leg_r * 0.2, c["glow"], 12, axis="x")
            sh.merge(_ring((r, r), (0.0, 0.0, 0.0), "x", c["armour"], r * 0.08, 12))
        else:
            sh = cylinder(r, r, q.leg_r * 0.5, c["wood"] if c["tech"] == "stone" else c["armour"], 10, axis="x")
            sh.merge(sphere(r * 0.25, c["fit"], 2, 6, center=(q.leg_r * 0.3, 0.0, 0.0)))
        m.add("shield", sh, (q.leg_r * 1.7, -info["lower"] * 0.45, 0.0), (0.0, 0.0, 0.0), parent="lower_fl")
    m.meta["held"] = {"right": held, "left": "shield" if shield else None}
    m.meta.update(caste=caste, title=title(era, caste), era=era, damage_type=DAMAGE[held], ranged=held in RANGED)
    return m


# --------------------------------------------------------------------------- held items

def held_item(kind, H, c):
    """An item in the hand's frame: its grip at the origin, its length along
    +Y (a gun's muzzle at the far end, its top toward -Z), tilted forward by
    HELD_TILT. H is the size of the body holding it (its shoulder height)."""
    wood, edge, fit = c["wood"], c["edge"], c["fit"]
    glow = c.get("glow") or "energy_blue"
    armour = c["armour"]
    m = Mesh()
    r = H * 0.022
    if kind == "spear":
        L = H * 2.0
        m.merge(cylinder(r, r * 0.85, L, wood, 6, center=(0.0, L / 2, 0.0)))
        m.merge(cone((0.0, L, 0.0), (0.0, L + H * 0.22, 0.0), r * 2.6, edge, 4))
        m.merge(cylinder(r * 1.4, r * 1.4, H * 0.05, fit, 6, center=(0.0, L, 0.0)))
    elif kind == "club":
        L = H * 0.9
        m.merge(cylinder(r, r * 2.4, L, wood, 7, center=(0.0, L / 2, 0.0)))
        m.merge(sphere(r * 3.0, wood, 3, 6, center=(0.0, L, 0.0)))
        for k in range(4):
            a = k * math.pi / 2
            p = (math.cos(a) * r * 2.6, L * 0.92, math.sin(a) * r * 2.6)
            m.merge(cone(p, (p[0] * 1.6, p[1] + r, p[2] * 1.6), r * 0.6, edge, 3))
    elif kind == "axe":
        L = H * 1.1
        m.merge(cylinder(r, r, L, wood, 6, center=(0.0, L / 2, 0.0)))
        m.merge(box(H * 0.05, H * 0.22, H * 0.25, edge, center=(0.0, L * 0.88, H * 0.12), top=(1.0, 0.6)))
        m.merge(cylinder(r * 1.5, r * 1.5, H * 0.1, fit, 6, center=(0.0, L * 0.88, 0.0)))
    elif kind in ("sword", "energy_blade"):
        L = H * 1.0
        energy = kind == "energy_blade"
        m.merge(cylinder(r * 1.1, r * 1.1, H * 0.2, armour if energy else c["leather"], 6, center=(0.0, H * 0.1, 0.0)))
        m.merge(box(H * 0.05, H * 0.04, H * 0.26 if not energy else H * 0.12, fit, center=(0.0, H * 0.21, 0.0)))
        m.merge(box(H * 0.02 if not energy else H * 0.035, L, H * 0.09 if not energy else H * 0.05,
                    glow if energy else edge, center=(0.0, H * 0.23 + L / 2, 0.0), top=(1.0, 0.3)))
    elif kind == "staff":
        L = H * 2.1
        m.merge(cylinder(r * 1.1, r * 0.9, L, wood, 6, center=(0.0, L / 2, 0.0)))
        if c["tech"] == "stone":
            for k in range(3):
                a = k * 2.1
                m.merge(cone((0.0, L * 0.97, 0.0), (math.cos(a) * H * 0.12, L + H * 0.2, math.sin(a) * H * 0.12),
                             r * 1.5, "feathers", 3))
        else:
            m.merge(cone((0.0, L, 0.0), (0.0, L + H * 0.25, 0.0), r * 3.0, "crystal_glow", 5))
            m.merge(cone((0.0, L, 0.0), (0.0, L - H * 0.12, 0.0), r * 3.0, "crystal_glow", 5))
    elif kind == "scepter":
        L = H * 1.6
        m.merge(cylinder(r * 1.1, r * 0.9, L, fit, 8, center=(0.0, L / 2, 0.0)))
        m.merge(sphere(r * 3.2, glow, 3, 8, center=(0.0, L + r * 2.5, 0.0)))
        for k in range(3):
            a = k * 2.1
            m.merge(cone((0.0, L - r, 0.0), (math.cos(a) * r * 4, L + r * 5, math.sin(a) * r * 4), r * 0.6, armour, 3))
    elif kind == "bow":  # strung, held upright in the middle
        L = H * 1.4
        pts = [(0.0, L * (k / 6 - 0.5), -H * 0.12 * math.cos(math.pi * (k / 6 - 0.5))) for k in range(7)]
        m.merge(tube(pts, [r * (1.4 - abs(k - 3) * 0.25) for k in range(7)], wood, 5))
        m.merge(cylinder(r * 0.25, r * 0.25, L, "linen", 3, center=(0.0, 0.0, 0.0)))
    elif kind == "tool":  # a mallet
        L = H * 1.0
        m.merge(cylinder(r, r, L, wood, 6, center=(0.0, L / 2, 0.0)))
        m.merge(box(H * 0.1, H * 0.1, H * 0.2, edge if c["tech"] != "stone" else "rock_grey", center=(0.0, L, H * 0.03)))
    elif kind == "wrench":
        L = H * 0.6
        m.merge(box(H * 0.05, L, H * 0.025, "chrome", center=(0.0, L / 2, 0.0)))
        m.merge(box(H * 0.14, H * 0.08, H * 0.03, "chrome", center=(0.0, L, 0.0)))
        m.merge(box(H * 0.05, H * 0.08, H * 0.035, "gunmetal", center=(0.0, L + H * 0.03, 0.0)))
    elif kind == "cane":
        L = H * 1.1
        m.merge(cylinder(r * 0.8, r * 0.7, L, wood, 6, center=(0.0, L / 2 - H * 0.2, 0.0)))
        m.merge(sphere(r * 1.8, c["ornament"], 2, 6, center=(0.0, L - H * 0.2, 0.0)))
    elif kind in ("rifle", "rifle_scoped", "shotgun"):
        # pistol grip at the hand; stock behind (toward -Y), barrel ahead; magazine toward +Z (below), sights -Z
        m.merge(box(H * 0.05, H * 0.2, H * 0.07, wood, center=(0.0, -H * 0.08, -H * 0.03)))  # the stock
        m.merge(box(H * 0.05, H * 0.36, H * 0.07, "gunmetal", center=(0.0, H * 0.18, -H * 0.04)))  # receiver
        br = r * (0.75 if kind != "shotgun" else 1.1)
        m.merge(cylinder(br, br, H * 0.5, "gunmetal", 6, center=(0.0, H * 0.6, -H * 0.04)))
        m.merge(box(H * 0.045, H * 0.22, H * 0.05, wood, center=(0.0, H * 0.48, -H * 0.005)))  # fore-end
        if kind == "shotgun":
            m.merge(cylinder(br * 0.8, br * 0.8, H * 0.4, "gunmetal", 6, center=(0.0, H * 0.58, -H * 0.005)))
        else:
            m.merge(box(H * 0.035, H * 0.07, H * 0.12, "gunmetal", center=(0.0, H * 0.26, H * 0.04), top=(1.0, 0.8),
                        shift=(0.0, 0.03 * H)))
        if kind == "rifle_scoped":
            m.merge(cylinder(r * 0.8, r * 0.8, H * 0.22, "gunmetal", 8, center=(0.0, H * 0.26, -H * 0.1)))
            m.merge(cylinder(r * 0.6, r * 0.6, H * 0.01, "glass", 8, center=(0.0, H * 0.375, -H * 0.1)))
    elif kind in ("pistol", "energy_pistol"):
        energy = kind == "energy_pistol"
        m.merge(box(H * 0.04, H * 0.08, H * 0.08, "rubber" if not energy else armour, center=(0.0, 0.0, H * 0.0)))
        m.merge(box(H * 0.045, H * 0.24, H * 0.07, "gunmetal" if not energy else armour,
                    center=(0.0, H * 0.1, -H * 0.05)))
        if energy:
            m.merge(cylinder(r * 0.9, r * 0.6, H * 0.08, glow, 8, center=(0.0, H * 0.25, -H * 0.05)))
            m.merge(box(H * 0.05, H * 0.03, H * 0.02, glow, center=(0.0, H * 0.08, -H * 0.088)))
    elif kind == "blaster":
        m.merge(box(H * 0.05, H * 0.18, H * 0.07, "carbon", center=(0.0, -H * 0.06, -H * 0.03)))
        m.merge(box(H * 0.07, H * 0.4, H * 0.1, armour, center=(0.0, H * 0.2, -H * 0.05), top=(0.8, 0.8)))
        m.merge(cylinder(r * 1.1, r * 0.9, H * 0.35, "gunmetal", 8, center=(0.0, H * 0.55, -H * 0.06)))
        for k in range(3):  # cooling rings that glow
            m.merge(cylinder(r * 1.6, r * 1.6, H * 0.025, glow, 8, center=(0.0, H * (0.45 + 0.08 * k), -H * 0.06)))
        m.merge(box(H * 0.03, H * 0.12, H * 0.08, armour, center=(0.0, H * 0.2, H * 0.04)))  # the power cell
        m.merge(box(H * 0.034, H * 0.06, H * 0.02, glow, center=(0.0, H * 0.2, H * 0.08)))
    elif kind == "scanner":
        m.merge(box(H * 0.12, H * 0.16, H * 0.03, armour, center=(0.0, H * 0.06, 0.0)))
        m.merge(box(H * 0.1, H * 0.1, H * 0.005, "screen", center=(0.0, H * 0.08, -H * 0.017)))
    elif kind == "cutter":
        m.merge(cylinder(r * 1.4, r * 1.2, H * 0.35, armour, 8, center=(0.0, H * 0.12, 0.0)))
        m.merge(cylinder(r * 0.6, r * 0.3, H * 0.1, "chrome", 6, center=(0.0, H * 0.34, 0.0)))
        m.merge(cone((0.0, H * 0.39, 0.0), (0.0, H * 0.48, 0.0), r * 0.7, glow, 5))
    return m.transformed(rot_x(HELD_TILT))
