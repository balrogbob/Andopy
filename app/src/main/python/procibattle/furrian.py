"""Furrian worlds (a procibattle.alien theme): intelligent four-legged folk,
animal-like people of invented races (hound-like, cat-like, bear-like,
horned, hare-like...) who go about on all fours and rear up, hunched, on
their hind legs to work, carry and fight; and the furred animals they
share their world with.

Each race is a procibattle.beast quadruped with hands on its forepaws,
so it has every clip twice: on all fours (beast.CLIPS) and reared up
(beast.UPRIGHT: idle_up, walk_up, run_up, attack_up, hit_up, die_up, and
rise and drop between the two). A race has a culture: the dyes of its
cloth, its leather, how far its metalwork has come (stone, bronze or iron),
its ornaments and the arms of each caste. An individual is the race, a
caste and a seed:

    from procibattle import alien
    rows = alien.roster("furrian", world=4)          # three races, then wildlife
    folk = rows[0]                                    # the world's main race
    m = alien.build(folk, seed=7, caste="warrior")   # dressed and armed
    clips = alien.clips(m)                            # both stances' clips

Castes: worker, hunter, warrior, elder, chief. Gear is merged into the
body, neck, head and leg parts it sits on; what is held is its own part
(held_r in the right hand, shield on the left forearm), so a game can hide
or swap it; meta["held"] names both.

This module holds the data and the dressing; procibattle.alien takes the
archetypes and theme from it.
"""

import math

from .beast import cone, tube
from .mesh import Mesh, box, cylinder, rot_x, sphere

# --------------------------------------------------------------------------- materials

FURS = ["fur_grey", "fur_black", "fur_white", "fur_tawny", "fur_dark", "fur_red", "fur_cream", "fur_brown",
        "fur_sand", "fur_tabby", "fur_spotted", "fur_brindle", "fur_patched"]
FUR_BELLIES = ["fur_cream", "fur_white", "fur_sand", "fur_grey"]
FUR_EYES = ["eye_yellow", "eye_amber", "eye_green", "eye_black"]
CLOTHS = ["cloth_red", "cloth_blue", "cloth_green", "cloth_purple", "cloth_white", "cloth_brown", "cloth_tan",
          "cloth_orange", "cloth_teal", "cloth_maroon", "cloth_woven", "linen", "canvas"]
LEATHERS = ["leather", "leather_dark"]
TECHS = {  # blade or head, fittings and armour, ornament
    "stone": dict(edge=["rock_grey", "obsidian", "bone"], fit=["rope", "bone"], armour=["leather", "leather_dark"],
                  ornament=["beads", "bone", "feathers", "amber"]),
    "bronze": dict(edge=["copper", "brass"], fit=["brass", "copper"], armour=["brass", "leather"],
                   ornament=["beads", "gold", "brass", "feathers"]),
    "iron": dict(edge=["steel", "iron"], fit=["iron", "brass"], armour=["iron", "steel"],
                 ornament=["gold", "silver", "beads"]),
}
WOODS = ["dark_wood", "wood_light"]

# --------------------------------------------------------------------------- archetypes
#
# The same shape as procibattle.alien.ARCHETYPES; "folk" marks a race.

_FOLK = dict(plan="quadruped", role="folk", temperament="territorial", herd=(2, 6), coats="furs", folk=True,
             bellies=FUR_BELLIES, eyes=FUR_EYES, vary=0.1,
             fixed=dict(hands=True, skin="paint_black", feet="claw"))


def _race(label, voice, size, spec, choose=None, **kw):
    return dict(_FOLK, label=label, voice=voice, size=size, spec=spec, choose=choose or {}, **kw)


ARCHETYPES = {
    # the races
    "houndfolk": _race("houndfolk", ("howl", "growl", "grunt", "howl"), (0.95, 1.15),
                       dict(length=1.05, shoulder=0.82, chest=(0.2, 0.25), hips=(0.17, 0.2), tuck=0.25, neck=0.3,
                            neck_r=0.1, neck_angle=0.5, head=0.25, head_r=0.1, snout=0.17, snout_r=0.055,
                            leg_r=0.065, paw=0.075, ear=0.09, tail="bushy", tail_len=0.5, tail_r=0.055),
                       {"ears": ["pointy", "floppy", "pointy"], "fangs": [True, False]}),
    "pridefolk": _race("pridefolk", ("hiss", "roar", "hiss", "growl"), (0.9, 1.1),
                       dict(length=1.1, shoulder=0.78, chest=(0.19, 0.24), hips=(0.17, 0.2), tuck=0.3, neck=0.24,
                            neck_r=0.1, neck_angle=0.45, head=0.22, head_r=0.11, snout=0.08, snout_r=0.06,
                            leg_r=0.065, paw=0.08, ear=0.08, tail="thin", tail_len=0.85, tail_r=0.04,
                            tail_lift=-0.3, tail_curl=0.3),
                       {"ears": ["pointy", "tufted", "round"], "mane": [False, False, True]},
                       coat_pool=["fur_tawny", "fur_spotted", "fur_tabby", "fur_sand", "fur_black", "fur_grey"]),
    "ursafolk": _race("ursafolk", ("roar", "growl", "grunt", "roar"), (1.0, 1.25),
                      dict(length=1.25, shoulder=0.95, chest=(0.3, 0.34), hips=(0.27, 0.3), tuck=0.15, neck=0.24,
                           neck_r=0.15, neck_angle=0.25, head=0.28, head_r=0.14, snout=0.13, snout_r=0.08,
                           leg_r=0.1, paw=0.11, stance="straight", ears="round", ear=0.08, tail="thin",
                           tail_len=0.12, tail_r=0.05),
                      coat_pool=["fur_brown", "fur_dark", "fur_black", "fur_cream", "fur_white", "fur_red"]),
    "hornfolk": _race("hornfolk", ("bellow", "bellow", "grunt", "bellow"), (0.95, 1.2),
                      dict(length=1.15, shoulder=0.9, chest=(0.24, 0.29), hips=(0.22, 0.25), tuck=0.1, neck=0.3,
                           neck_r=0.12, neck_angle=0.35, head=0.3, head_r=0.11, snout=0.17, snout_r=0.075,
                           leg_r=0.075, paw=0.085, stance="straight", ears="small", ear=0.09, tail="thin",
                           tail_len=0.35, tail_r=0.035, horn=0.32, fangs=False),
                      {"horns": ["ram", "straight", "back", "antlers"], "mane": [False, True]},
                      coat_pool=["fur_brown", "fur_white", "fur_patched", "fur_sand", "fur_dark", "fur_grey"]),
    "burrowfolk": _race("burrowfolk", ("squeak", "hiss", "squeak", "squeak"), (0.75, 0.9),
                        dict(length=0.85, shoulder=0.55, chest=(0.18, 0.21), hips=(0.19, 0.22), tuck=0.2,
                             neck=0.12, neck_r=0.1, neck_angle=0.3, head=0.2, head_r=0.1, snout=0.09,
                             snout_r=0.055, leg_r=0.055, paw=0.065, ear=0.12, tail="thin", tail_len=0.55,
                             tail_r=0.03, tail_lift=-0.4, fangs=False),
                        {"ears": ["long", "round", "long"]},
                        coat_pool=["fur_grey", "fur_brown", "fur_sand", "fur_white", "fur_cream", "fur_patched"]),
    "slinkfolk": _race("slinkfolk", ("hiss", "growl", "squeak", "hiss"), (0.85, 1.0),
                       dict(length=1.35, shoulder=0.55, chest=(0.15, 0.17), hips=(0.15, 0.16), tuck=0.1,
                            neck=0.3, neck_r=0.085, neck_angle=0.35, head=0.2, head_r=0.085, snout=0.1,
                            snout_r=0.05, leg_r=0.055, paw=0.07, ears="small", ear=0.06, tail="thick",
                            tail_len=0.6, tail_r=0.07, tail_lift=-0.2, stance="straight"),
                       coat_pool=["fur_brown", "fur_dark", "fur_brindle", "fur_black", "fur_cream", "fur_red"]),
    "vulpfolk": _race("vulpfolk", ("howl", "hiss", "squeak", "howl"), (0.85, 1.0),
                      dict(length=0.95, shoulder=0.7, chest=(0.16, 0.2), hips=(0.15, 0.17), tuck=0.3, neck=0.26,
                           neck_r=0.085, neck_angle=0.5, head=0.22, head_r=0.09, snout=0.17, snout_r=0.045,
                           leg_r=0.055, paw=0.065, ears="pointy", ear=0.13, tail="bushy", tail_len=0.6,
                           tail_r=0.07, tail_lift=-0.25),
                      coat_pool=["fur_red", "fur_tawny", "fur_grey", "fur_white", "fur_black", "fur_sand"]),
    "stagfolk": _race("stagfolk", ("bellow", "honk", "grunt", "bellow"), (0.95, 1.15),
                      dict(length=1.1, shoulder=1.0, chest=(0.2, 0.26), hips=(0.18, 0.22), tuck=0.25, neck=0.4,
                           neck_r=0.09, neck_angle=0.7, head=0.28, head_r=0.09, snout=0.16, snout_r=0.055,
                           leg_r=0.055, paw=0.065, stance="straight", ears="pointy", ear=0.11, tail="thin",
                           tail_len=0.15, tail_r=0.05, horns="antlers", horn=0.45, fangs=False),
                      coat_pool=["fur_tawny", "fur_brown", "fur_sand", "fur_spotted", "fur_grey", "fur_red"]),

    # their world's animals
    "antlerbuck": dict(plan="quadruped", role="grazer", temperament="skittish", herd=(3, 9), size=(0.8, 1.3),
                       label="antlerbuck", voice=("honk", "bellow", "grunt", "bellow"), coats="furs",
                       bellies=FUR_BELLIES, eyes=FUR_EYES, fixed=dict(skin="paint_black", feet="horn"),
                       spec=dict(length=1.4, shoulder=1.15, chest=(0.22, 0.3), hips=(0.2, 0.26), tuck=0.3,
                                 neck=0.55, neck_r=0.09, neck_angle=0.75, head=0.32, head_r=0.09, snout=0.2,
                                 snout_r=0.06, leg_r=0.05, paw=0.06, stance="straight", ears="pointy", ear=0.13,
                                 tail="thin", tail_len=0.15, horns="antlers", horn=0.6, fangs=False,
                                 hooves=True),
                       choose={"horns": ["antlers", "antlers", "straight"]}),
    "woolback": dict(plan="quadruped", role="grazer", temperament="territorial", herd=(2, 7), size=(0.8, 1.3),
                     label="woolback", voice=("bellow", "bellow", "grunt", "bellow"), coats="furs",
                     bellies=FUR_BELLIES, eyes=FUR_EYES, fixed=dict(skin="paint_black", feet="horn"),
                     spec=dict(length=2.2, shoulder=1.6, chest=(0.5, 0.6), hips=(0.4, 0.45), tuck=0.05,
                               neck=0.4, neck_r=0.3, neck_angle=-0.05, head=0.5, head_r=0.2, snout=0.22,
                               snout_r=0.13, leg_r=0.13, paw=0.15, stance="straight", ears="small", ear=0.12,
                               tail="thin", tail_len=0.4, tail_r=0.05, horns="ram", horn=0.45, fangs=False,
                               hooves=True, mane=True),
                     choose={"horns": ["ram", "back", "straight"]},
                     coat_pool=["fur_brown", "fur_dark", "fur_cream", "fur_patched", "fur_grey"]),
    "prowler": dict(plan="quadruped", role="hunter", temperament="aggressive", herd=(1, 2), size=(0.9, 1.4),
                    label="prowler", voice=("growl", "roar", "hiss", "roar"), coats="furs", bellies=FUR_BELLIES,
                    eyes=FUR_EYES, fixed=dict(skin="paint_black", feet="claw"),
                    spec=dict(length=1.5, shoulder=0.85, chest=(0.22, 0.28), hips=(0.2, 0.24), tuck=0.35,
                              neck=0.25, neck_r=0.11, neck_angle=0.3, head=0.26, head_r=0.12, snout=0.1,
                              snout_r=0.07, leg_r=0.075, paw=0.09, ears="tufted", ear=0.08, tail="thin",
                              tail_len=0.95, tail_r=0.05, tail_lift=-0.5, tail_curl=0.35),
                    coat_pool=["fur_spotted", "fur_tabby", "fur_tawny", "fur_black", "fur_sand"]),
    "packhound": dict(plan="quadruped", role="hunter", temperament="aggressive", herd=(3, 7), size=(0.8, 1.2),
                      label="packhound", voice=("howl", "growl", "grunt", "howl"), coats="furs",
                      bellies=FUR_BELLIES, eyes=FUR_EYES, fixed=dict(skin="paint_black", feet="claw"),
                      spec=dict(length=1.15, shoulder=0.8, chest=(0.17, 0.23), hips=(0.15, 0.18), tuck=0.3,
                                neck=0.3, neck_r=0.09, neck_angle=0.5, head=0.25, head_r=0.09, snout=0.2,
                                snout_r=0.05, leg_r=0.055, paw=0.07, ears="pointy", ear=0.08, tail="bushy",
                                tail_len=0.5),
                      coat_pool=["fur_grey", "fur_brindle", "fur_black", "fur_dark", "fur_white", "fur_red"]),
    "burrower": dict(plan="quadruped", role="critter", temperament="skittish", herd=(2, 8), size=(0.8, 1.4),
                     label="burrower", voice=("squeak", "squeak", "squeak", "squeak"), coats="furs",
                     bellies=FUR_BELLIES, eyes=FUR_EYES, fixed=dict(skin="paint_black", feet="claw"),
                     spec=dict(length=0.35, shoulder=0.18, chest=(0.08, 0.09), hips=(0.09, 0.1), tuck=0.1,
                               neck=0.05, neck_r=0.05, neck_angle=0.3, head=0.09, head_r=0.045, snout=0.04,
                               snout_r=0.025, leg_r=0.02, paw=0.025, ear=0.06, tail="thin", tail_len=0.2,
                               tail_r=0.012, fangs=False, stance="straight"),
                     choose={"ears": ["long", "round", "small"]}),
    "duskwing": dict(plan="flyer", role="flyer", temperament="skittish", herd=(3, 10), size=(0.9, 1.6),
                     label="duskwing", voice=("screech", "screech", "squeak", "screech"), coats="furs",
                     eyes=FUR_EYES,
                     spec=dict(body=(0.09, 0.08, 0.15), head=0.07, span=0.9, chord=0.28, hover=2.2, wing="bat",
                               ears=0.07, fangs=True)),
}

SLOTS = [("folk", ["houndfolk", "pridefolk", "ursafolk", "hornfolk", "stagfolk"]),
         ("folk", ["burrowfolk", "slinkfolk", "vulpfolk", "pridefolk", "houndfolk"]),
         ("folk", ["burrowfolk", "slinkfolk", "vulpfolk", "hornfolk", "ursafolk"]),
         ("grazer", ["antlerbuck", "woolback"]),
         ("grazer", ["woolback", "antlerbuck"]),
         ("hunter", ["prowler", "packhound"]),
         ("critter", ["burrower"]),
         ("flyer", ["duskwing"]),
         ("hunter", ["packhound", "prowler"])]

THEME = dict(doc="four-legged folk of animal-like races who rear up to work and fight, and furred animals",
             archetypes=list(ARCHETYPES), slots=SLOTS, count=8)

# --------------------------------------------------------------------------- culture and castes

CASTES = {  # how often each is met, its gear and what it may carry (right hand, shield chance)
    "worker": dict(weight=4, gear=["belt", "satchel"], arms=["tool", "tool", None], shield=0.0),
    "hunter": dict(weight=3, gear=["harness", "belt", "quiver"], arms=["spear", "bow"], shield=0.0),
    "warrior": dict(weight=3, gear=["vest", "belt", "shoulders", "helmet"], arms=["spear", "axe", "club", "sword"],
                    shield=0.7),
    "elder": dict(weight=1, gear=["mantle", "necklace", "headdress"], arms=["staff"], shield=0.0),
    "chief": dict(weight=0.5, gear=["mantle", "vest", "necklace", "circlet"], arms=["spear", "sword", "axe"],
                  shield=0.4),
}
FIGHTERS = ["hunter", "warrior", "chief"]
DAMAGE = {"spear": "pierce", "bow": "pierce", "sword": "slash", "axe": "slash", "club": "blunt", "staff": "blunt",
          "tool": "blunt", None: "slash"}


def culture(rng):
    """A race's culture: its dyes, leather, metalwork, ornament and the arms
    each caste carries (JSON-friendly)."""
    def pick(options):
        return options[int(rng.integers(len(options)))]
    tech = pick(["stone", "stone", "bronze", "bronze", "iron"])
    t = TECHS[tech]
    cloth = [pick(CLOTHS), pick(CLOTHS)]
    arms, shields = {}, {}
    for caste, c in CASTES.items():
        options = [a for a in c["arms"] if not (a == "sword" and tech == "stone")] or [None]
        arms[caste] = pick(options)
        shields[caste] = bool(rng.random() < c["shield"]) and arms[caste] not in ("bow", "staff")
    return {"tech": tech, "cloth": cloth, "leather": pick(LEATHERS), "edge": pick(t["edge"]), "fit": pick(t["fit"]),
            "armour": pick(t["armour"]), "ornament": pick(t["ornament"]), "wood": pick(WOODS),
            "paint": pick([None, None, "paint_white", "paint_red"]), "arms": arms, "shields": shields}


def pick_caste(rng):
    names = list(CASTES)
    w = [CASTES[c]["weight"] for c in names]
    x, total = float(rng.random()) * sum(w), 0.0
    for c, wc in zip(names, w):
        total += wc
        if x < total:
            return c
    return names[-1]


# --------------------------------------------------------------------------- dressing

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
        pts.append((at[0] + u, at[1] + v, at[2]) if axis == "z" else (at[0] + u, at[1], at[2] + v))
    return tube(pts, [thick] * len(pts), mat, 5, caps=(False, False))


def _band(body, z, length, grow, mat, sides=10):
    """A band of cloth or leather round the body at z (a short open tube)."""
    pts = _verts(body)
    out = []
    for dz in (-length / 2, length / 2):
        rx, y0, y1 = _section(pts, z + dz, max(length, 0.04))
        out.append(((0.0, (y0 + y1) / 2, z + dz), (rx * grow, (y1 - y0) / 2 * grow)))
    return tube([p for p, _ in out], [r for _, r in out], mat, sides, caps=(False, False))


def dress(m, sp, q, caste, rng):
    """Put a caste's gear on a built Furrian: clothes and ornaments merged into
    the parts they sit on, the held item and shield as parts of their own."""
    c = sp["culture"]
    L = q.length
    gear = CASTES[caste]["gear"]
    body = m.parts["body"].mesh
    shape = _verts(body)
    cloth = c["cloth"][int(rng.integers(2))] if caste in ("worker", "hunter") else c["cloth"][0]
    trim = c["cloth"][1]
    add = Mesh()
    if "vest" in gear:  # a sleeveless tunic or a cuirass for the warriors
        mat = c["armour"] if caste == "warrior" else cloth
        rings = [-0.08, 0.08, 0.24, 0.36]
        for a, b in zip(rings, rings[1:]):
            add.merge(_band(body, L * (a + b) / 2, L * (b - a), 1.07, mat))
        add.merge(_band(body, L * -0.1, L * 0.03, 1.1, trim))
    if "harness" in gear:  # straps round the chest and along the back
        add.merge(_band(body, L * 0.28, L * 0.04, 1.06, c["leather"]))
        rx, y0, y1 = _section(shape, L * 0.0, L * 0.1)
        add.merge(box(rx * 0.35, L * 0.02, L * 0.7, c["leather"], center=(0.0, y1 + L * 0.005, L * 0.0)))
    if "belt" in gear:
        z = -L * 0.2
        add.merge(_band(body, z, L * 0.05, 1.08, c["leather"]))
        rx, y0, y1 = _section(shape, z, L * 0.05)
        add.merge(box(rx * 0.3, rx * 0.25, L * 0.02, c["fit"], center=(0.0, y0 - rx * 0.03, z)))  # the buckle
        for s in (1, -1):  # pouches
            if rng.random() < 0.6:
                add.merge(box(L * 0.04, L * 0.09, L * 0.08, c["leather"], center=(s * rx * 1.12, (y0 + y1) / 2 -
                                                                                     L * 0.02, z - L * 0.04)))
    if "satchel" in gear:
        rx, y0, y1 = _section(shape, -L * 0.05, L * 0.06)
        s = 1 if rng.random() < 0.5 else -1
        add.merge(box(L * 0.06, L * 0.16, L * 0.2, cloth, center=(s * rx * 1.18, (y0 + y1) / 2 - L * 0.03, -L * 0.05)))
        add.merge(_band(body, L * 0.15, L * 0.03, 1.07, c["leather"]))
    if "quiver" in gear:
        rx, y0, y1 = _section(shape, L * 0.05, L * 0.1)
        q0, q1 = (rx * 0.4, y1 + L * 0.03, L * 0.25), (-rx * 0.2, y1 + L * 0.08, -L * 0.2)
        add.merge(tube([q0, q1], [L * 0.045, L * 0.05], c["leather"], 7))
        for k in range(3):
            tip = (q0[0] + (k - 1) * L * 0.02, q0[1] + L * 0.03, q0[2] + L * 0.1)
            add.merge(cone((q0[0] + (k - 1) * L * 0.02, q0[1], q0[2]), tip, L * 0.02, "feathers", 3))
    if "mantle" in gear:  # a cloak over the shoulders and back: a flattened slab above the body
        pts, rad = [], []
        for zf in (0.42, 0.25, 0.05, -0.15, -0.28):
            rx, y0, y1 = _section(shape, L * zf, L * 0.06)
            ry = (y1 - y0) * 0.22
            pts.append((0.0, y1 + L * 0.03 - ry, L * zf))
            rad.append((rx * 1.2, ry))
        mantle = c["cloth"][0] if caste == "chief" else "cloth_woven" if rng.random() < 0.5 else c["cloth"][0]
        add.merge(tube(pts, rad, mantle, 10))
    body.merge(add)

    if "shoulders" in gear:  # pauldrons on the forelegs
        for side in ("l", "r"):
            leg = m.parts[f"upper_f{side}"]
            s = 1 if side == "l" else -1
            leg.mesh.merge(sphere(q.leg_r * 2.0, c["armour"], 3, 7, center=(s * q.leg_r * 0.5, -q.leg_r * 0.3, 0.0),
                                  stretch=(1.0, 0.75, 1.25), hemisphere=True))
    if "necklace" in gear and "neck" in m.parts:
        nr = q.neck_r
        neck = m.parts["neck"].mesh
        neck.merge(_ring((nr * 1.3, nr * 1.35), (0.0, 0.0, q.neck * 0.12), "z", c["ornament"], nr * 0.18, 12))
        neck.merge(sphere(nr * 0.3, "amber" if c["ornament"] != "amber" else "gold", 3, 5,
                          center=(0.0, -nr * 1.45, q.neck * 0.12)))
    head = m.parts["head"].mesh
    hl, hr = q.head, q.head_r
    if "helmet" in gear:
        head.merge(sphere(hr * 1.18, c["armour"], 3, 8, center=(0.0, hr * 0.12, -hl * 0.02), stretch=(1.0, 0.85, 1.3),
                          hemisphere=True))
        if c["tech"] != "stone":
            head.merge(cone((0.0, hr * 1.0, -hl * 0.02), (0.0, hr * 1.6, -hl * 0.15), hr * 0.12, c["fit"], 4))
    if "circlet" in gear:
        head.merge(_ring((hr * 0.95, hl * 0.45), (0.0, hr * 0.62, -hl * 0.02), "y", "gold", hr * 0.06, 12))
        head.merge(sphere(hr * 0.12, "crystal_glow" if c["tech"] == "iron" else "amber", 2, 4,
                          center=(0.0, hr * 0.7, hl * 0.42)))
    if "headdress" in gear:
        for k in range(5):
            a = (k - 2) * 0.35
            base = (math.sin(a) * hr * 0.5, hr * 0.6, -hl * 0.15)
            head.merge(cone(base, (base[0] + math.sin(a) * hr * 0.9, base[1] + hr * 1.6, base[2] - hl * 0.4),
                            hr * 0.13, "feathers" if k % 2 == 0 else c["ornament"], 3))
    if c["paint"] and caste in ("warrior", "chief", "elder"):  # stripes of face paint along the muzzle
        for s in (1, -1):
            head.merge(box(hr * 0.12, hr * 0.04, hl * 0.4, c["paint"],
                           center=(s * hr * 0.55, hr * 0.62, hl * 0.25), top=(1.0, 1.0)))

    held = c["arms"][caste]
    if held and "foot_fr" in m.parts:
        item = _held(held, q, c)
        grip = m.meta["sockets"]["hand_r"]["pos"]
        m.add("held_r", item, tuple(grip), (0.0, 0.0, 0.0), parent="foot_fr")
    shield = c["shields"][caste]
    if shield and "lower_fl" in m.parts:
        info = m.meta["legs"]["fl"]
        r = q.shoulder * 0.28
        sh = cylinder(r, r, q.leg_r * 0.5, c["wood"] if c["tech"] == "stone" else c["armour"], 10, axis="x")
        sh.merge(sphere(r * 0.25, c["fit"], 2, 6, center=(q.leg_r * 0.3, 0.0, 0.0)))
        m.add("shield", sh, (q.leg_r * 1.7, -info["lower"] * 0.45, 0.0), (0.0, 0.0, 0.0), parent="lower_fl")
    m.meta["held"] = {"right": held, "left": "shield" if shield else None}
    m.meta["damage_type"] = DAMAGE[held]
    return m


def _held(kind, q, c):
    """An item in the hand's frame: its grip at the origin, angled up and forward."""
    H = q.shoulder  # everything is in proportion to the body
    wood, edge, fit = c["wood"], c["edge"], c["fit"]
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
    elif kind == "sword":
        L = H * 1.0
        m.merge(cylinder(r * 1.1, r * 1.1, H * 0.2, c["leather"], 6, center=(0.0, H * 0.1, 0.0)))
        m.merge(box(H * 0.05, H * 0.04, H * 0.26, fit, center=(0.0, H * 0.21, 0.0)))
        m.merge(box(H * 0.02, L, H * 0.09, edge, center=(0.0, H * 0.23 + L / 2, 0.0), top=(1.0, 0.3)))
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
    elif kind == "bow":  # strung, held upright in the middle
        L = H * 1.4
        pts = [(0.0, L * (k / 6 - 0.5), -H * 0.12 * math.cos(math.pi * (k / 6 - 0.5))) for k in range(7)]
        m.merge(tube(pts, [r * (1.4 - abs(k - 3) * 0.25) for k in range(7)], wood, 5))
        m.merge(cylinder(r * 0.25, r * 0.25, L, "linen", 3, center=(0.0, 0.0, 0.0)))
    elif kind == "tool":  # a mallet or a hoe
        L = H * 1.0
        m.merge(cylinder(r, r, L, wood, 6, center=(0.0, L / 2, 0.0)))
        m.merge(box(H * 0.1, H * 0.1, H * 0.2, edge if c["tech"] != "stone" else "rock_grey",
                    center=(0.0, L, H * 0.03)))
    # angle it up and forward from the paw: upright on all fours, forward when the arm is raised
    return m.transformed(rot_x(0.55))
