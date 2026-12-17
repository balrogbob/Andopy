"""Humanoid worlds (a procibattle.alien theme): people who stand on two legs
as we do, but are not us. Tall grey folk with long skulls and great black
eyes, scaled folk with crests and tails, blue amphibious folk with
tendrils for hair and fins for ears, short heavy three-eyed folk with
horns, and gold-skinned folk marked with pale lines; and, living wild
beside them, things that also took to two legs: long-legged striders,
hoppers, pack-hunting wildlings and great brutes.

The races stand upright on procibattle.figure's rig (hips, spine, chest,
neck, head, two arms and two legs) with an alien skin, an alien face
(a see-through decal: almond, slit, three-eyed, wide, marked or
four-eyed) and alien heads and bodies (HEAD_PARTS: a long cranium, a
crest of spikes, horns, ear fins, feelers, head tendrils, gills, a tail,
forearm spurs, shoulder spines). Like every folk race they have an era
(procibattle.civ: tribal, modern, scifi or space) and a culture; an
individual is dressed for its caste in figure's clothes (tunics,
uniforms, suits, spacesuits, armour, capes and robes), gets a helmet,
cap or circlet, and holds its caste's arms (civ.held_item). Their clips
are figure's (idle, walk, run, attack, hit, die, and wave, cast and work):

    from procibattle import alien
    rows = alien.roster("humanoid", world=4)          # three races, then the wild things
    m = alien.build(rows[0], 7, caste="warrior")      # dressed and armed
    clips = alien.clips(m)
    rows = alien.roster("humanoid", 4, era="space")   # the same world, spacefaring

Out in space they fly "crescent" ships (procibattle.fleet). Their world's
plants and stones are the "humanoid" kit (parasol trees, spiral trees,
lantern reeds, bloom shrubs; standing stones, arches, carved monoliths,
fallen statues) on the "humanoid" region style.
"""

import math

from . import civ, figure
from .atlas import HUMANOID_FACES
from .beast import cone, lowest, sheet, tube
from .kits import items
from .mesh import box, compose, cylinder, loft, rot_x, sphere, translate

SKINS = ["skin_blue", "skin_teal", "skin_violet", "skin_ash", "skin_jade", "skin_rose", "skin_gold", "skin_slate",
         "skin_freckled", "skin_marked"]
SCALED = ["scales_olive", "scales_teal", "scales_ochre", "scales_slate", "scales_violet", "scales_crimson",
          "banded_green"]
FACES = list(HUMANOID_FACES)
HAIRS = ["fur_black", "fur_white", "fur_red", "fur_brown", "fur_grey", "quills", "feathers", "tendril"]
GLOWS = ["energy_blue", "energy_violet", "eye_glow", "glow_pod"]


class Humanoid:
    """The body of a humanoid species: figure's rig in a style and body shape,
    `height` metres tall, the head, arms and neck scaled from a person's, an
    alien skin and face decal (see FACES), hair (figure.HAIR_STYLES) and
    whether it has a nose and ears."""

    DEFAULTS = dict(style="realistic", body="average", height=1.75, head=1.0, arms=1.0, neck=1.0, skin="skin_blue",
                    face="face_almond", hair="bald", hair_mat="fur_black", nose=False, ears=False, horn_mat="horn")
    LENGTHS = ("height",)

    def __init__(self, **kw):
        bad = set(kw) - set(self.DEFAULTS)
        if bad:
            raise TypeError(f"Humanoid has no {sorted(bad)}")
        self.__dict__.update(self.DEFAULTS)
        self.__dict__.update(kw)

    def scaled(self, k):
        out = Humanoid(**self.__dict__)
        out.height = self.height * k
        return out

    def figure_spec(self, seed=0):
        """The procibattle.figure.Spec of this body."""
        size = self.height / figure.PROPORTIONS[self.style]["height"]
        fs = figure.Spec(self.style, size, self.body, seed)
        d = fs.d
        d["head_w"] *= self.head
        for k in ("upper_arm", "lower_arm", "hand", "hand_w"):
            d[k] *= self.arms
        d["neck_r"] *= self.neck
        return fs


# --------------------------------------------------------------------------- archetypes
#
# The same shape as procibattle.alien.ARCHETYPES; plan "humanoid" builds on
# figure's rig (spec: Humanoid's fields). "folk" marks a race.

_FOLK = dict(plan="humanoid", role="folk", temperament="territorial", herd=(2, 6), folk=True, vary=0.06,
             coat_pool=SKINS)


def _race(label, voice, size, spec, parts, choose=None, **kw):
    return dict(_FOLK, label=label, voice=voice, size=size, spec=spec, parts=parts, choose=choose or {}, **kw)


def _wild(label, role, temperament, herd, voice, size, spec, parts, choose=None, **kw):
    return dict(plan="humanoid", role=role, temperament=temperament, herd=herd, label=label, voice=voice,
                size=size, spec=spec, parts=parts, choose=choose or {}, vary=0.08, **kw)


ARCHETYPES = {
    # the races
    "tallfolk": _race("tallfolk", ("howl", "hiss", "grunt", "howl"), (0.95, 1.08),
                      dict(body="slender", height=2.05, head=1.28, arms=1.12, neck=0.8),
                      [("cranium", 1.0, {"size": (0.9, 1.2)}), ("feelers", 0.25, {"size": (0.5, 0.8)})],
                      {"face": ["face_almond", "face_almond", "face_four"]},
                      coat_pool=["skin_ash", "skin_slate", "skin_violet", "skin_blue"]),
    "crestfolk": _race("crestfolk", ("hiss", "growl", "hiss", "hiss"), (0.95, 1.1),
                       dict(body="broad", height=1.9, head=1.0, arms=1.05, neck=1.15),
                       [("crest", 1.0, {"count": (5, 8), "size": (0.8, 1.3)}), ("tail", 0.9, {"size": (0.8, 1.2)}),
                        ("forearm_spurs", 0.4, {"size": (0.6, 1.0)}), ("head_horns", 0.25, {"size": (0.5, 0.8)})],
                       {"face": ["face_slit"]}, coat_pool=SCALED),
    "veilfolk": _race("veilfolk", ("squelch", "squeak", "squelch", "howl"), (0.9, 1.05),
                      dict(body="slender", height=1.8, head=1.05, arms=1.05, neck=1.1),
                      [("tendrils", 1.0, {"count": (5, 9), "size": (0.9, 1.4)}),
                       ("ear_fins", 0.8, {"size": (0.8, 1.2)}),
                       ("gills", 0.7, {"count": (2, 4)})],
                      {"face": ["face_wide", "face_marked", "face_wide"]},
                      coat_pool=["skin_teal", "skin_blue", "skin_jade", "skin_freckled"]),
    "stoutfolk": _race("stoutfolk", ("grunt", "bellow", "grunt", "roar"), (0.95, 1.1),
                       dict(style="stylized", body="heavy", height=1.35, head=1.05, arms=1.0, neck=1.2),
                       [("head_horns", 0.8, {"size": (0.6, 1.1)}), ("shoulder_spines", 0.3, {"size": (0.5, 0.8)})],
                       {"face": ["face_tri", "face_tri", "face_slit"], "hair": ["mohawk", "long", "bald", "bun"],
                        "hair_mat": ["fur_red", "fur_white", "fur_black", "quills"]},
                       coat_pool=["skin_rose", "skin_gold", "skin_ash", "skin_marked", "hide_brown"]),
    "lumefolk": _race("lumefolk", ("howl", "growl", "grunt", "howl"), (0.95, 1.08),
                      dict(body="slender", height=1.95, head=0.95, arms=1.0, neck=1.15),
                      [("feelers", 0.7, {"size": (0.7, 1.1)}), ("ear_fins", 0.4, {"size": (0.6, 0.9)})],
                      {"face": ["face_marked", "face_marked", "face_almond"], "hair": ["long", "ponytail", "bald"],
                       "hair_mat": ["fur_white", "feathers", "tendril"]},
                      coat_pool=["skin_gold", "skin_violet", "skin_marked", "skin_ash"]),

    # the wild things on two legs: humanoid brutes and wildlings, and beast-plan bipeds and flyers
    "brute": _wild("brute", "apex", "aggressive", (1, 2), ("roar", "bellow", "grunt", "roar"), (0.9, 1.15),
                   dict(body="heavy", height=3.2, head=0.85, arms=1.25, neck=1.5),
                   [("head_horns", 0.8, {"size": (0.8, 1.3)}), ("shoulder_spines", 0.7, {"size": (0.8, 1.2)}),
                    ("forearm_spurs", 0.7, {"size": (0.8, 1.2)}), ("tail", 0.3, {"size": (0.4, 0.6)})],
                   {"face": ["face_slit", "face_tri"], "hair": ["long", "bald", "mohawk"],
                    "hair_mat": ["fur_brown", "fur_black", "fur_grey", "quills"]},
                   coat_pool=["hide_ash", "hide_brown", "skin_slate", "hide_olive", "skin_rose"]),
    "wildling": _wild("wildling", "hunter", "aggressive", (3, 6), ("screech", "growl", "squeak", "screech"),
                      (0.85, 1.05), dict(body="slender", height=1.45, head=1.1, arms=1.22, neck=0.9),
                      [("tail", 0.7, {"size": (0.9, 1.3)}), ("ear_fins", 0.5, {"size": (0.7, 1.1)}),
                       ("forearm_spurs", 0.4, {"size": (0.5, 0.8)})],
                      {"face": ["face_slit", "face_wide", "face_four"], "hair": ["long", "spiky", "bald"],
                       "hair_mat": ["fur_black", "fur_red", "fur_brown", "quills"]},
                      coat_pool=["fur_tawny", "fur_grey", "skin_freckled", "hide_olive", "spotted_tan"]),
    "strider": dict(plan="biped", role="grazer", temperament="skittish", herd=(3, 8), size=(0.8, 1.3),
                    label="strider", voice=("honk", "honk", "squeak", "honk"),
                    spec=dict(length=1.1, hip=1.8, chest=(0.3, 0.34), hips=(0.26, 0.3), pitch=0.1, neck=1.3,
                              neck_r=0.07, neck_angle=1.2, head=0.22, head_r=0.08, snout=0.14, snout_r=0.045,
                              leg_r=0.07, paw=0.13, arm=0.25, arm_r=0.03, tail_len=0.5, tail_r=0.1, tail_lift=0.4,
                              fangs=False),
                    parts=[("crest_fan", 0.6, {"size": (0.08, 0.14)}), ("tail_fan", 0.5, {"size": (0.25, 0.4)})],
                    coats="hides"),
    "hopper": dict(plan="biped", role="critter", temperament="skittish", herd=(3, 8), size=(0.7, 1.2),
                   label="hopper", voice=("squeak", "squeak", "squeak", "squeak"),
                   spec=dict(length=0.35, hip=0.32, chest=(0.11, 0.12), hips=(0.13, 0.14), pitch=0.5, neck=0.08,
                             neck_r=0.05, neck_angle=0.6, head=0.11, head_r=0.05, snout=0.05, snout_r=0.03,
                             leg_r=0.035, paw=0.09, arm=0.1, arm_r=0.015, tail_len=0.45, tail_r=0.04,
                             tail_lift=0.1, fangs=False),
                   parts=[("antennae", 0.4, {"size": (0.06, 0.1)})], coats="downs"),
    "lasher": dict(plan="biped", role="hunter", temperament="aggressive", herd=(2, 4), size=(0.8, 1.3),
                   label="lasher", voice=("screech", "hiss", "screech", "screech"),
                   spec=dict(length=1.0, hip=0.95, chest=(0.17, 0.22), hips=(0.16, 0.19), pitch=0.2, neck=0.45,
                             neck_r=0.07, neck_angle=0.6, head=0.28, head_r=0.08, snout=0.2, snout_r=0.05,
                             leg_r=0.07, paw=0.1, arm=0.55, arm_r=0.035, tail_len=1.5, tail_r=0.08,
                             tail_lift=0.1),
                   parts=[("quill_crest", 0.6, {"count": (6, 10), "size": (0.1, 0.18)}),
                          ("tail_spikes", 0.5, {"size": (0.4, 0.7)})], coats="scales"),
    "glider": dict(plan="flyer", role="flyer", temperament="skittish", herd=(2, 6), size=(0.8, 1.4),
                   label="glider", voice=("screech", "squeak", "squeak", "screech"),
                   spec=dict(body=(0.12, 0.1, 0.3), head=0.1, span=2.0, chord=0.55, hover=3.5, wing="bat",
                             ears=0.0, beak=0.2, tail=0.3, fangs=False),
                   parts=[("crest_fan", 0.6, {"size": (0.1, 0.2)})], coats="downs"),
}

SLOTS = [("folk", ["tallfolk", "crestfolk", "veilfolk", "stoutfolk", "lumefolk"]),
         ("folk", ["veilfolk", "stoutfolk", "lumefolk", "tallfolk", "crestfolk"]),
         ("folk", ["stoutfolk", "lumefolk", "crestfolk", "veilfolk", "tallfolk"]),
         ("grazer", ["strider"]),
         ("hunter", ["wildling"]),
         ("hunter", ["lasher"]),
         ("apex", ["brute"]),
         ("critter", ["hopper"]),
         ("flyer", ["glider"])]

THEME = dict(doc="people who stand on two legs as we do but are not us, and wild things that took to two legs",
             archetypes=list(ARCHETYPES), slots=SLOTS, count=9)
COATS = {"humanoid": SKINS + SCALED}


# --------------------------------------------------------------------------- building a body

# how each held item is held (figure.ARM_POSES), and how far (in item lengths, held_item's H)
# a long one slides down through the hand
HOLDS = {"spear": "upright", "staff": "upright", "scepter": "upright", "bow": "upright", "tool": "ready",
         "wrench": "ready", "axe": "ready", "club": "ready", "sword": "ready", "energy_blade": "ready",
         "scanner": "ready", "cutter": "ready", "cane": "relaxed", "rifle": "rifle", "rifle_scoped": "rifle",
         "shotgun": "rifle", "blaster": "rifle", "pistol": "aim", "energy_pistol": "aim"}
SLIDE = {"spear": 0.85, "staff": 0.95, "scepter": 0.6}


def body(q, name="humanoid", look=None, held=None, shield=None, culture=None, seed=0):
    """A humanoid body from a Humanoid spec q, dressed in `look` (figure.Look
    keywords; bare skin by default), holding `held` (a civ.ARMS item) in the
    right hand and a shield on the left arm if `shield` (with `culture`'s
    materials)."""
    fs = q.figure_spec(seed)
    kw = dict(skin=q.skin, face=q.face, hair=q.hair, hair_mat=q.hair_mat, top=None, sleeves="none", bottom=None,
              legs="shorts", shoes=None, nose=q.nose, ears=q.ears, seed=seed)
    kw.update(look or {})
    holds = {"r": HOLDS.get(held, "relaxed") if held else "relaxed", "l": "guard" if shield else "relaxed"}
    m = figure.build(fs, figure.Look(**kw), name, held=holds, fists=("r",) if held else ())
    w = fs.head_w
    m.meta.update(atlas="alien", plan="humanoid", root="hips")
    m.meta["humanoid"] = dict(w=round(w, 5), brow=round(fs.pivot * w, 5), chin=round(fs.chin * w, 5),
                              neck_r=round(fs.neck_r, 5), pelvis_d=round(fs.pelvis_d, 5), hip_y=round(fs.hip_y, 5),
                              H=round(fs.H, 5), lower_arm=round(fs.lower_arm, 5), r_f=round(fs.r_f, 5),
                              shoulder=round(fs.shoulder_y - fs.chest_y, 5), shoulder_x=round(fs.shoulder_x, 5),
                              chest_d=round(fs.chest_d, 5))
    leg = fs.upper_leg + fs.lower_leg
    m.meta["walk_speed"] = round(4 * leg * math.sin(0.42) / 1.0, 3)  # figure's walk: 12 frames at 12 fps
    m.meta["run_speed"] = round(4 * leg * math.sin(0.8) / (8 / 12), 3)
    if held:
        c = culture or {}
        mats = dict(wood="dark_wood", edge="steel", fit="iron", leather="leather", armour="armour_black",
                    ornament="gold", tech="iron", glow=None)
        mats.update(c)
        Hp = fs.H * 0.5  # held_item's size: a person's half height
        item = civ.held_item(held, Hp, mats).transformed(rot_x(-civ.HELD_TILT))
        slide = SLIDE.get(held, 0.0) * Hp
        # guns point along the fingers (figure.ARM_POSES), a cane hangs down; the rest run along the fist
        turn = math.pi if held == "cane" or HOLDS.get(held) in ("rifle", "aim") else math.pi / 2
        item = item.transformed(compose(rot_x(turn), translate(0.0, -slide, 0.0)))
        grip = m.meta["sockets"]["hand_r"]["pos"]
        m.add("held_r", item, tuple(grip), (0.0, 0.0, 0.0), parent="hand_r")
        low = lowest(m, ["held_r"])
        if low < 0.01:  # a cane or a long haft through the ground: slide it up the hand
            m.parts["held_r"].mesh = item.transformed(translate(0.0, 0.01 - low, 0.0))
    if shield:
        c = culture or {}
        r = fs.H * 0.15
        la, rf = fs.lower_arm, fs.r_f
        if c.get("glow"):  # an energy shield: a glowing disc in a rim
            sh = cylinder(r, r, rf * 0.25, c["glow"], 12, axis="x")
            sh.merge(cylinder(r * 1.06, r * 1.06, rf * 0.2, c.get("armour", "armour_black"), 12, axis="x"))
        else:
            wood = c.get("wood", "dark_wood") if c.get("tech") == "stone" else c.get("armour", "iron")
            sh = cylinder(r, r, rf * 0.6, wood, 10, axis="x")
            sh.merge(sphere(r * 0.25, c.get("fit", "iron"), 2, 6, center=(rf * 0.35, 0.0, 0.0)))
        m.add("shield", sh, (rf * 1.6, -la * 0.55, 0.0), (0.0, 0.0, 0.0), parent="lower_arm_l")
    return m


# --------------------------------------------------------------------------- dressing by era and caste

def outfit(c, caste):
    """figure.Look keywords for a caste in a culture (procibattle.civ), and
    the headgear (HEADGEAR) over them."""
    era = c.get("era", "tribal")
    cloth, trim = c["cloth"]
    leather, armour, orn = c["leather"], c["armour"], c["ornament"]
    look = dict(top=cloth, sleeves="short", bottom=leather, legs="knee", shoes=leather, boots=0.35, extras=[])
    ex = look["extras"]
    head = None
    if era == "tribal":
        ex.append(("belt", leather))
        if caste == "worker":
            look.update(sleeves="none")
        elif caste == "hunter":
            look.update(top=leather, sleeves="none")
            ex += [("bracers", leather), ("sash", trim)]
        elif caste == "warrior":
            ex += [("breastplate", armour), ("pauldrons", armour), ("bracers", leather)]
            head = "helmet"
        elif caste == "elder":
            look.update(top=trim, skirt="robe", skirt_mat=trim, sleeves="long")
            ex += [("sash", orn)]
            head = "headdress"
        else:
            ex += [("cape", trim), ("pauldrons", orn), ("collar", orn)]
            head = "circlet"
    elif era == "modern":
        look.update(top=cloth, sleeves="long", bottom=cloth, legs="long", shoes="leather_dark", boots=0.5)
        if caste == "worker":
            look.update(top=trim, boots=0.3)
            ex.append(("belt", leather))
        elif caste == "hunter":
            ex += [("vest", "kevlar"), ("belt", leather)]
            head = "cap"
        elif caste == "warrior":
            ex += [("vest", armour), ("knee_pads", "rubber"), ("belt", "leather_dark")]
            head = "helmet_modern"
        elif caste == "elder":
            look.update(top=trim, boots=0.0)
            ex += [("coat", cloth), ("tie", "cloth_maroon")]
        else:
            ex += [("coat", cloth), ("badge", orn), ("belt", leather)]
            head = "peaked_cap"
    else:  # scifi and space: suits
        space = era == "space"
        look.update(top=cloth, sleeves="long", bottom=cloth, legs="long", shoes=armour, boots=0.9,
                    gloves=armour if space else None)
        if space and caste in ("worker", "hunter", "warrior"):
            ex += [("collar", "chrome"), ("backplate", "gunmetal")]
            head = "space"
        if caste == "worker":
            ex.append(("belt", "gunmetal"))
        elif caste == "hunter":
            ex += [("shoulder_pads", armour), ("bracers", armour)]
            head = head or "visor"
        elif caste == "warrior":
            ex += [("breastplate", armour), ("shoulder_pads", armour), ("knee_pads", armour)]
            head = head or "visor"
        elif caste == "elder":
            look.update(top=trim, skirt="robe", skirt_mat=trim)
            ex.append(("collar", orn))
            head = "circlet"
        else:
            ex += [("breastplate", armour), ("cape", trim), ("pauldrons", armour)]
            head = "crest"
    return look, head


HEADGEAR = ["helmet", "headdress", "circlet", "cap", "helmet_modern", "peaked_cap", "visor", "crest", "space"]


def headgear(m, kind, c):
    """Put a helmet, cap, circlet or space helmet on a built humanoid's head."""
    h = m.meta["humanoid"]
    w, brow = h["w"], h["brow"]
    a, d, top = w / 2, w / 2 * items.DEPTH, items.CROWN * w
    armour, orn = c.get("armour", "iron"), c.get("ornament", "gold")
    glow = c.get("glow") or "visor"
    head = m.parts["head"].mesh

    def dome(mat, grow=1.1, low=0.12):
        return sphere(a * grow, mat, 4, 10, center=(0.0, brow - w * low, 0.0),
                      stretch=(1.0, (top + w * low) / a, d / a), hemisphere=True)

    def band(mat, y, grow=1.06, h_=0.07):
        return loft([figure._oval(y - w * h_ / 2, a * grow, d * grow),
                     figure._oval(y + w * h_ / 2, a * grow, d * grow)], mat)
    if kind == "helmet":  # tribal: a pot helmet with a nose guard
        head.merge(dome(armour))
        head.merge(box(w * 0.08, w * 0.3, w * 0.05, armour, center=(0.0, brow - w * 0.15, d * 1.08)))
    elif kind == "headdress":  # a band with feathers standing round the back
        head.merge(band(orn, brow + w * 0.05))
        for k in range(7):
            t = math.pi * (0.15 + 0.7 * k / 6)
            x, z = -math.cos(t) * a * 1.02, -math.sin(t) * d * 0.95
            head.merge(cone((x, brow + w * 0.05, z), (x * 1.4, brow + w * 0.85, z * 1.5), w * 0.06, "feathers", 4))
    elif kind == "circlet":
        head.merge(band(orn, brow + w * 0.08, 1.04, 0.05))
        head.merge(sphere(w * 0.05, glow if c.get("glow") else "amber", 2, 6, center=(0.0, brow + w * 0.1, d * 1.05)))
    elif kind in ("cap", "peaked_cap"):
        mat = c["cloth"][0]
        head.merge(dome(mat, 1.07, 0.02 if kind == "cap" else -0.05))
        head.merge(box(a * 1.2, w * 0.03, w * 0.35, mat if kind == "cap" else "leather_dark",
                       center=(0.0, brow - w * 0.02, d * 1.1)))
        if kind == "peaked_cap":
            head.merge(band(orn, brow + w * 0.1, 1.1, 0.04))
    elif kind == "helmet_modern":
        head.merge(dome(armour, 1.15, 0.2))
        head.merge(band("rubber", brow - w * 0.15, 1.12, 0.05))
    elif kind in ("visor", "crest"):
        head.merge(dome(armour, 1.12, 0.25))
        head.merge(box(a * 1.6, w * 0.14, w * 0.1, glow, center=(0.0, brow - w * 0.2, d * 1.02), top=(0.95, 1.0)))
        if kind == "crest":
            head.merge(box(w * 0.08, w * 0.25, d * 1.6, c.get("cloth", ["cloth_red"])[1],
                           center=(0.0, brow + top + w * 0.1, -w * 0.05), top=(1.0, 0.7)))
    elif kind == "space":  # a glass bubble over the whole head, on a collar ring
        head.merge(sphere(w * 0.82, "helmet_glass", 5, 12, center=(0.0, brow - w * 0.02, w * 0.02),
                          stretch=(1.0, 1.08, 1.05)))
        head.merge(band("chrome", brow - h["chin"] * 1.05, 1.25, 0.12))
    m.meta["headgear"] = kind
    return m


def build(sp, spec, caste, rng, name):
    """An individual of a humanoid species sp at spec (already scaled): for
    folk, dressed and armed for caste (procibattle.civ); else bare."""
    seed = int(rng.integers(1 << 30))
    c = sp.get("culture")
    if not c:
        return body(spec, name, seed=seed)
    look, head = outfit(c, caste)
    held = c["arms"][caste]
    shield = c["shields"][caste]
    m = body(spec, name, look, held, shield, c, seed)
    if head:
        headgear(m, head, c)
    era = c.get("era", "tribal")
    m.meta["held"] = {"right": held, "left": "shield" if shield else None}
    m.meta.update(caste=caste, title=civ.title(era, caste), era=era, damage_type=civ.DAMAGE.get(held, "blunt"),
                  ranged=held in civ.RANGED)
    return m


# --------------------------------------------------------------------------- parts (alien.PARTS)

def _info(m):
    return m.meta["humanoid"]


def _skin(spec):
    return spec.get("skin", "skin_blue")


def cranium(m, k, accent, spec, size=1.0):
    """A long skull swelling back and up behind the head."""
    h = _info(m)
    w, brow = h["w"], h["brow"]
    m.parts["head"].mesh.merge(sphere(w * 0.42 * size, _skin(spec), 5, 10,
                                      center=(0.0, brow + w * 0.32 * size, -w * 0.3 * size),
                                      stretch=(0.95, 0.9, 1.45)))


def crest(m, k, accent, spec, count=6, size=1.0):
    """A row of spikes from the brow over the skull to the back of the head."""
    h = _info(m)
    w, brow = h["w"], h["brow"]
    top, d = items.CROWN * w, w / 2 * items.DEPTH
    for i in range(count):
        t = -0.25 + 1.9 * i / max(1, count - 1)  # from just in front of the top to behind
        base = (0.0, brow + top * math.cos(t) * 0.95, -d * math.sin(t) * 0.95)
        n = (0.0, math.cos(t), -math.sin(t))
        L = w * 0.45 * size * (1.0 - 0.6 * abs(i / max(1, count - 1) - 0.4))
        tip = (0.0, base[1] + n[1] * L + w * 0.04, base[2] + n[2] * L - L * 0.35)
        m.parts["head"].mesh.merge(cone(base, tip, w * 0.08 * size, accent, 4))


def head_horns(m, k, accent, spec, size=1.0):
    """Two horns from the top of the brow, sweeping up and back."""
    h = _info(m)
    w, brow = h["w"], h["brow"]
    mat = spec.get("horn_mat", "horn")
    for s in (1, -1):
        pts = [(s * w * 0.3, brow + w * 0.3, w * 0.22), (s * w * 0.42, brow + w * (0.55 + 0.2 * size), -w * 0.05),
               (s * w * 0.46, brow + w * (0.6 + 0.35 * size), -w * 0.55 * size)]
        m.parts["head"].mesh.merge(tube(pts, [w * 0.1, w * 0.065, w * 0.008], mat, 6))


def ear_fins(m, k, accent, spec, size=1.0):
    """A fan of fin where the ears would be, swept back."""
    h = _info(m)
    w, brow = h["w"], h["brow"]
    for s in (1, -1):
        x = s * w * 0.47
        pts = [(x, brow - w * 0.05, w * 0.05), (x + s * w * 0.3 * size, brow + w * 0.25 * size, -w * 0.4 * size),
               (x + s * w * 0.25 * size, brow - w * 0.4, -w * 0.45 * size), (x, brow - w * 0.42, -w * 0.05)]
        m.parts["head"].mesh.merge(sheet(pts, accent))


def feelers(m, k, accent, spec, size=1.0):
    """Two feelers from the top of the head, each with a lit tip."""
    h = _info(m)
    w, brow = h["w"], h["brow"]
    glow = spec.get("glow") or "eye_glow"
    for s in (1, -1):
        pts = [(s * w * 0.12, brow + w * 0.45, w * 0.1), (s * w * 0.25, brow + w * (0.5 + 0.55 * size), w * 0.15),
               (s * w * 0.38, brow + w * (0.5 + 0.9 * size), -w * 0.05)]
        m.parts["head"].mesh.merge(tube(pts, [w * 0.045, w * 0.03, w * 0.02], _skin(spec), 5))
        m.parts["head"].mesh.merge(sphere(w * 0.06, glow, 2, 6, center=pts[-1]))


def tendrils(m, k, accent, spec, count=6, size=1.0):
    """Head tendrils for hair: thick at the scalp, hanging down the back of the neck."""
    h = _info(m)
    w, brow = h["w"], h["brow"]
    a, d = w / 2, w / 2 * items.DEPTH
    for i in range(count):
        t = math.pi * (0.1 + 0.8 * i / max(1, count - 1))
        x, z = -math.cos(t) * a * 0.85, -math.sin(t) * d * 0.85
        drop = w * (0.9 + 0.5 * abs(math.cos(t))) * size
        pts = [(x, brow + w * 0.3, z), (x * 1.15, brow - w * 0.1, z * 1.25), (x * 1.2, brow - drop * 0.7, z * 1.35),
               (x * 1.1, brow - drop, z * 1.2)]
        m.parts["head"].mesh.merge(tube(pts, [w * 0.12, w * 0.1, w * 0.06, w * 0.02], _skin(spec), 5))


def gills(m, k, accent, spec, count=3):
    """Slits down each side of the neck."""
    h = _info(m)
    r = h["neck_r"]
    for s in (1, -1):
        for i in range(count):
            m.parts["neck"].mesh.merge(box(r * 0.12, r * 0.14, r * 0.9, "membrane_dark",
                                           center=(s * r * 0.98, r * (0.5 + 0.45 * i), 0.0)))


def tail(m, k, accent, spec, size=1.0):
    """A tail from the base of the spine, curving down behind to near the ground."""
    h = _info(m)
    H, pd, hip_y = h["H"], h["pelvis_d"], h["hip_y"]
    L = H * 0.55 * size
    drop = min(hip_y * 0.85, L * 0.8)
    pts = [(0.0, -0.01 * H, -pd * 0.7), (0.0, -0.05 * H, -pd - L * 0.3), (0.0, -drop * 0.6, -pd - L * 0.62),
           (0.0, -drop, -pd - L * 0.95)]
    m.parts["hips"].mesh.merge(tube(pts, [pd * 0.55, pd * 0.42, pd * 0.25, pd * 0.05], _skin(spec), 7))


def forearm_spurs(m, k, accent, spec, size=1.0):
    """A bony spur along the back of each forearm, pointing to the elbow."""
    h = _info(m)
    la, rf = h["lower_arm"], h["r_f"]
    mat = spec.get("horn_mat", "horn")
    for side, s in (("l", 1), ("r", -1)):
        base = (s * rf * 0.3, -la * 0.6, -rf * 0.8)
        tip = (s * rf * 0.6, -la * (0.6 - 0.45 * size), -rf * (1.1 + 1.6 * size))
        m.parts[f"lower_arm_{side}"].mesh.merge(cone(base, tip, rf * 0.45, mat, 4))


def shoulder_spines(m, k, accent, spec, size=1.0):
    """Spines standing up from the shoulders, angled out."""
    h = _info(m)
    sx, sh, cd = h["shoulder_x"], h["shoulder"], h["chest_d"]
    mat = spec.get("horn_mat", "horn")
    for s in (1, -1):
        for j, z in enumerate((cd * 0.2, -cd * 0.4)):
            base = (s * sx * 0.75, sh * 0.9, z)
            L = sx * 0.7 * size * (1.0 if j == 0 else 0.8)
            m.parts["chest"].mesh.merge(cone(base, (base[0] + s * L * 0.5, base[1] + L, z - L * 0.3), sx * 0.12, mat,
                                             4))


HEAD_PARTS = {f.__name__: f for f in (cranium, crest, head_horns, ear_fins, feelers, tendrils, gills, tail,
                                      forearm_spurs, shoulder_spines)}
