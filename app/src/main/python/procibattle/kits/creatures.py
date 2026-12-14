"""Creatures: beasts, bugs, flyers, slimes, the undead, monstrous humanoids
and golems, in the "folk" atlas (they share it with characters and items).

  creatures/beast     wolf, dire wolf, fox, boar, bear, great cat, giant rat, lizard, drake
  creatures/bug       spider, giant spider, scorpion, beetle
  creatures/flyer     bat, giant bat, crow
  creatures/slime     green, blue and purple slimes, an ooze with a skull inside
  creatures/undead    skeleton, skeleton warrior, skeleton archer, zombie, ghost
  creatures/humanoid  goblin, goblin archer, orc, orc brute, troll, ogre
  creatures/golem     stone, mossy, ice and crystal golems

Every creature has the clips idle, walk, run, attack, hit and die. The
first four groups are procibattle.beast body plans; the last three are
procibattle.figure rigs (so they share the characters' clips and sockets,
and the humanoids hold items). The seed varies the coat, colours, size and
weapons. meta["voice"] suggests foley sounds for alert, attack, hurt and
die as (name, pitch); meta["walk_speed"] and meta["run_speed"] are in m/s.
"""

import math

from .. import beast, figure
from ..mesh import Mesh, box, sphere
from ..registry import Param, register
from . import houses as H

LAYOUT = "folk"

# --------------------------------------------------------------------------- beasts

BEASTS = {
    "wolf": dict(spec=dict(length=1.05, shoulder=0.75, coat="fur_grey", belly="fur_white"),
                 coats=["fur_grey", "fur_grey", "fur_black", "fur_white", "fur_dark"],
                 voice=("howl", "growl", "growl", "howl")),
    "dire_wolf": dict(spec=dict(length=1.05, shoulder=0.75, coat="fur_black", belly="fur_grey", eyes="eye_red",
                                mane=True, chest=(0.2, 0.24)), size=1.55, coats=["fur_black", "fur_dark"],
                      voice=("howl", "growl", "growl", "howl")),
    "fox": dict(spec=dict(length=0.62, shoulder=0.36, chest=(0.07, 0.09), hips=(0.065, 0.075), neck=0.15,
                          neck_r=0.04, head=0.12, head_r=0.05, snout=0.1, snout_r=0.025, leg_r=0.022, paw=0.03,
                          ear=0.07, tail_len=0.42, tail_r=0.035, tail_lift=-0.3, coat="fur_tawny", belly="fur_white"),
                coats=["fur_tawny", "fur_tawny", "fur_grey", "fur_white"], voice=("squeak", "growl", "squeak", "hurt")),
    "boar": dict(spec=dict(length=1.2, shoulder=0.78, chest=(0.22, 0.28), hips=(0.19, 0.22), tuck=0.0, neck=0.18,
                           neck_r=0.15, neck_angle=0.15, head=0.24, head_r=0.12, snout=0.2, snout_r=0.07,
                           leg_r=0.055, paw=0.07, stance="straight", ears="small", ear=0.09, tail="thin",
                           tail_len=0.18, tail_r=0.02, tail_lift=-0.9, tail_curl=-0.3, tusks=0.08, fangs=False,
                           hooves=True,
                           coat="fur_dark", belly="hide", skin="skin_pink", feet="horn", eyes="eye_red"),
                 coats=["fur_dark", "fur_dark", "fur_black", "hide"], voice=("grunt", "grunt", "squeak", "grunt")),
    "bear": dict(spec=dict(length=1.6, shoulder=1.0, chest=(0.32, 0.36), hips=(0.3, 0.32), tuck=0.1, neck=0.25,
                           neck_r=0.17, neck_angle=0.2, head=0.3, head_r=0.15, snout=0.16, snout_r=0.07, leg_r=0.1,
                           paw=0.13, stance="straight", ears="round", ear=0.1, tail=None, coat="fur_dark",
                           belly="fur_dark", eyes="eye_red"),
                 coats=["fur_dark", "fur_dark", "fur_black", "fur_white", "fur_tawny"],
                 voice=("roar", "roar", "growl", "roar")),
    "great_cat": dict(spec=dict(length=1.3, shoulder=0.68, chest=(0.17, 0.22), hips=(0.15, 0.17), neck=0.22,
                                neck_r=0.09, neck_angle=0.35, head=0.2, head_r=0.1, snout=0.08, snout_r=0.06,
                                leg_r=0.055, paw=0.075, ears="round", ear=0.06, tail="thin", tail_len=0.8,
                                tail_r=0.035, tail_lift=-0.9, tail_curl=0.45, coat="fur_tawny", belly="fur_white"),
                      coats=["fur_tawny", "fur_tawny", "fur_black", "fur_white", "fur_grey"],
                      voice=("roar", "hiss", "growl", "roar")),
    "giant_rat": dict(spec=dict(length=0.75, shoulder=0.3, chest=(0.1, 0.11), hips=(0.13, 0.14), tuck=0.0,
                                neck=0.1, neck_r=0.06, neck_angle=0.2, head=0.13, head_r=0.06, snout=0.12,
                                snout_r=0.03, leg_r=0.025, paw=0.04, stance="straight", ears="round", ear=0.06,
                                tail="thin", tail_len=0.7, tail_r=0.025, tail_lift=-0.35, tail_curl=0.12,
                                tail_mat="skin_pink",
                                coat="fur_grey", belly="fur_white", skin="skin_pink", eyes="eye_red"),
                      coats=["fur_grey", "fur_dark", "fur_black"], voice=("squeak", "hiss", "squeak", "squeak")),
    "lizard": dict(spec=dict(length=1.1, shoulder=0.2, chest=(0.14, 0.09), hips=(0.13, 0.085), tuck=0.0,
                             neck=0.14, neck_r=0.07, neck_angle=0.15, head=0.18, head_r=0.06, snout=0.1,
                             snout_r=0.04, leg_r=0.035, paw=0.05, stance="sprawl", ears=None, tail="thick",
                             tail_len=1.0, tail_r=0.08, tail_lift=-0.12, tail_curl=0.03, fangs=False,
                             coat="scales_green",
                             belly="hide", eyes="eye_yellow"),
                   coats=["scales_green", "scales_green", "scales_black", "scales_red"],
                   voice=("hiss", "hiss", "hiss", "hiss")),
    "drake": dict(spec=dict(length=2.2, shoulder=1.25, chest=(0.36, 0.42), hips=(0.3, 0.33), tuck=0.1, neck=0.8,
                            neck_r=0.15, neck_angle=0.7, head=0.4, head_r=0.15, snout=0.3, snout_r=0.09, leg_r=0.11,
                            paw=0.15, ears=None, tail="thick", tail_len=2.0, tail_r=0.16, tail_lift=-0.3, tail_curl=0.1,
                            horns="back", horn=0.35, spines=7, wings=2.4, coat="scales_red", belly="scales_gold",
                            eyes="eye_yellow"),
                  coats=["scales_red", "scales_red", "scales_black", "scales_green", "scales_gold"],
                  voice=("roar", "roar", "growl", "roar")),
}

# --------------------------------------------------------------------------- bugs

BUGS = {
    "spider": dict(spec=dict(thorax=(0.09, 0.06, 0.09), abdomen=(0.13, 0.11, 0.15), head=0.05, height=0.13,
                             reach=0.36, leg_r=0.013, shell="chitin_black", shell_abdomen="chitin_red"),
                   shells=["chitin_black", "chitin_brown"], abdomens=["chitin_red", "chitin_black", "chitin_brown"],
                   voice=("hiss", "hiss", "squeak", "squeak")),
    "giant_spider": dict(spec=dict(thorax=(0.09, 0.06, 0.09), abdomen=(0.13, 0.11, 0.15), head=0.05, height=0.13,
                                   reach=0.36, leg_r=0.016, shell="chitin_black", leg_mat="fur_dark",
                                   shell_abdomen="fur_dark"), size=2.6, shells=["chitin_black"],
                         abdomens=["fur_dark", "fur_black", "chitin_red"], voice=("hiss", "hiss", "squeak", "hiss")),
    "scorpion": dict(spec=dict(thorax=(0.1, 0.05, 0.13), abdomen=(0.11, 0.06, 0.13), head=0.05, height=0.08,
                               reach=0.3, leg_r=0.014, jaws="mandibles", eyes=2, tail=5, tail_len=0.42,
                               pincers=0.26, shell="chitin_brown"),
                     shells=["chitin_brown", "chitin_black"], voice=("hiss", "rattle", "squeak", "hiss")),
    "beetle": dict(spec=dict(thorax=(0.12, 0.08, 0.09), abdomen=(0.17, 0.12, 0.2), head=0.06, height=0.1,
                             legs=3, reach=0.32, leg_r=0.016, jaws="mandibles", eyes=2, horn=0.12,
                             shell="chitin_black"),
                   shells=["chitin_black", "chitin_brown", "scales_green", "scales_gold"],
                   voice=("buzz", "rattle", "squeak", "buzz")),
}

# --------------------------------------------------------------------------- flyers

FLYERS = {
    "bat": dict(spec=dict(body=(0.05, 0.045, 0.07), head=0.04, span=0.5, chord=0.15, hover=1.5, ears=0.045,
                          coat="fur_dark"), coats=["fur_dark", "fur_black", "fur_grey"],
                voice=("squeak", "squeak", "squeak", "squeak")),
    "giant_bat": dict(spec=dict(body=(0.05, 0.045, 0.07), head=0.04, span=0.5, chord=0.15, hover=0.75, ears=0.045,
                                coat="fur_dark", eyes="eye_red"), size=2.6, coats=["fur_dark", "fur_black"],
                      voice=("squeak", "hiss", "squeak", "squeak")),
    "crow": dict(spec=dict(body=(0.06, 0.055, 0.1), head=0.045, span=0.6, chord=0.16, hover=1.7, wing="bird",
                           ears=0.0, beak=0.06, tail=0.12, fangs=False, coat="feathers", wing_mat="feathers",
                           eyes="eye_yellow", beak_mat="paint_black", feet="paint_black"),
                 coats=["feathers"], voice=("squeak", "squeak", "squeak", "squeak")),
}

# --------------------------------------------------------------------------- slimes

SLIMES = {
    "slime": dict(spec=dict(radius=0.3, height=0.38, mat="slime_green")),
    "slime_blue": dict(spec=dict(radius=0.3, height=0.4, mat="slime_blue", eyes="eye_yellow")),
    "slime_purple": dict(spec=dict(radius=0.34, height=0.44, mat="slime_purple", core="gem")),
    "ooze": dict(spec=dict(radius=0.7, height=0.42, mat="slime_green", eyes=None, core="skull")),
}
SLIME_VOICE = ("squelch", "squelch", "squelch", "squelch")


def _voice(names, size):
    """(sound, pitch) for alert, attack, hurt and die: bigger creatures sound lower."""
    pitch = round(min(2.0, max(0.5, size ** -0.5)), 2)
    return dict(zip(("alert", "attack", "hurt", "die"), ((n, pitch) for n in names)))


def _rng(kind, variant, seed):
    return H.rng_for("creatures", kind, variant, seed)


PLAN_PARAMS = {
    "size": Param(1.0, 0.25, 4.0, "scale of the creature's usual size"),
    "coat": Param("random", doc="material of the coat, shell or body (any folk material), or random"),
}


def _plan_builder(kind, table, make, cls):
    def build(variant, seed=0, size=1.0, coat="random"):
        d = table[variant]
        rng = _rng(kind, variant, seed)
        k = size * d.get("size", 1.0) * rng.uniform(0.92, 1.08)
        spec = cls(**d["spec"]).scaled(k)
        choices = d.get("coats") or d.get("shells")
        if coat != "random":
            _set_coat(spec, coat)
        elif choices:
            _set_coat(spec, rng.pick(choices))
        if "abdomens" in d:
            spec.shell_abdomen = rng.pick(d["abdomens"])
        m = make(spec, f"{variant}_{seed}")
        m.meta["creature"] = variant
        m.meta["voice"] = _voice(d.get("voice", SLIME_VOICE), k)
        return m
    build.__name__ = f"{kind}_creature"
    return build


def _set_coat(spec, mat):
    for field in ("coat", "shell", "mat"):
        if field in spec.__dict__:
            setattr(spec, field, mat)
            return


def _plan_clips(build):
    def clips(variant, seed=0, **params):
        return beast.clips(build(variant, seed, **params))
    return clips


# --------------------------------------------------------------------------- figure-based monsters

_GOBLIN_GEAR = ["sacks", "leather", "cloth_brown", "leather_dark"]
UNDEAD = {
    "skeleton": dict(style="realistic", size=1.0, body="slender", bones="bone",
                     carry={"hand_r": ("items/melee", ["sword", "axe", "club", "mace"])},
                     voice=("rattle", "rattle", "rattle", "rattle")),
    "skeleton_warrior": dict(style="realistic", size=1.05, body="average", bones="bone", hats=["nasal_helm",
                                                                                                "horned_helm"],
                             carry={"hand_r": ("items/melee", ["sword", "longsword", "axe"]),
                                    "arm_l": ("items/shield", ["round", "heater", "kite"])},
                             voice=("rattle", "rattle", "rattle", "rattle")),
    "skeleton_archer": dict(style="realistic", size=1.0, body="slender", bones="bone", hats=["hood", None],
                            carry={"hand_l": ("items/ranged", ["shortbow", "longbow"])},
                            voice=("rattle", "rattle", "rattle", "rattle")),
    "zombie": dict(style="realistic", size=1.0, body="average", skins=["skin_grey", "skin_green"],
                   look=dict(face="face_real_stern", hair=["bald", "long", "short"],
                             hair_mat=["hair_grey", "hair_black"],
                             top=["linen", "cloth_grey", "cloth_brown", "plaid"], sleeves=["short", "elbow", "none"],
                             bottom=["cloth_brown", "denim", "cloth_grey"], legs=["knee", "long"], shoes=None),
                   held={"l": "reach", "r": "reach"}, voice=("growl", "growl", "hurt", "death_cry")),
    "ghost": dict(style="realistic", size=1.0, body="slender", skins=["ecto"], hover=0.25,
                  look=dict(face="face_real_stern", hair=["long"], hair_mat=["hair_white"], top="ecto",
                            bottom="ecto", skirt="robe", skirt_mat="ecto", shoes=None),
                  hats=["hood", None], voice=("howl", "hiss", "howl", "howl")),
}
HUMANOIDS = {
    "goblin": dict(style="stylized", size=0.62, body="slender", skins=["skin_green"], ears=1.6,
                   look=dict(face="face_stylized", hair=["bald", "mohawk", "spiky"], hair_mat=["hair_black"],
                             top=_GOBLIN_GEAR, sleeves="none", bottom=_GOBLIN_GEAR, legs="shorts", shoes=None,
                             extras=[("belt", "rope")]),
                   carry={"hand_r": ("items/melee", ["dagger", "club", "axe", "spear"])},
                   voice=("grunt", "grunt", "hurt", "death_cry")),
    "goblin_archer": dict(style="stylized", size=0.62, body="slender", skins=["skin_green"], ears=1.6,
                          look=dict(face="face_stylized", hair=["bald", "mohawk"], hair_mat=["hair_black"],
                                    top=["leather", "cloth_green"], sleeves="none", bottom=_GOBLIN_GEAR,
                                    legs="shorts", shoes=None, extras=[("belt", "rope")]),
                          hats=["hood", None], carry={"hand_l": ("items/ranged", ["shortbow"]),
                                                      "back": ("items/gear", ["quiver"])},
                          voice=("grunt", "grunt", "hurt", "death_cry")),
    "orc": dict(style="stylized", size=1.08, body="broad", skins=["skin_green"], tusks=0.5, ears=1.2,
                look=dict(face="face_stylized", hair=["mohawk", "ponytail", "bald"],
                          hair_mat=["hair_black", "hair_brown"],
                          top=["leather_dark", "fur", "chainmail"], sleeves="none", bottom=["leather", "cloth_brown"],
                          shoes="leather_dark", boots=0.6, extras=[("belt", "leather_dark"), ("bracers", "rust")]),
                carry={"hand_r": ("items/melee", ["axe", "battleaxe", "club", "mace"])},
                voice=("roar", "grunt", "hurt", "death_cry")),
    "orc_brute": dict(style="stylized", size=1.22, body="heavy", skins=["skin_green"], tusks=0.7, ears=1.2,
                      look=dict(face="face_stylized", hair=["bald", "mohawk"], hair_mat=["hair_black"],
                                top=["plate_dark", "chainmail"], sleeves="none", bottom="leather_dark",
                                shoes="leather_dark", boots=0.8,
                                extras=[("pauldrons", "plate_dark"), ("belt", "leather_dark")]),
                      hats=["horned_helm", None], carry={"hand_r": ("items/melee", ["battleaxe", "greatsword",
                                                                                    "warhammer"])},
                      voice=("roar", "roar", "hurt", "death_cry")),
    "troll": dict(style="realistic", size=1.5, body="heavy", skins=["skin_grey", "skin_green"], tusks=0.8, ears=1.4,
                  look=dict(face="face_real_stern", hair=["long", "bald"], hair_mat=["hair_grey", "hair_black"],
                            top=None, bottom="fur", legs="shorts", shoes=None, extras=[("belt", "rope")]),
                  carry={"hand_r": ("items/melee", ["club"])}, voice=("roar", "roar", "growl", "roar")),
    "ogre": dict(style="stylized", size=1.65, body="heavy", skins=["skin_tan", "skin_olive", "skin_brown"],
                 look=dict(face="face_stylized", hair=["bald", "short"], hair_mat=["hair_brown", "hair_black"],
                           top=None, bottom="leather", legs="shorts", shoes=None, extras=[("belt", "rope")]),
                 carry={"hand_r": ("items/melee", ["club", "warhammer"])}, voice=("roar", "grunt", "growl", "roar")),
}
GOLEMS = {
    "stone": dict(rock="rock", patches="moss", eyes="eye_glow", core="rune_glow"),
    "mossy": dict(rock="rock", patches="moss", eyes="eye_yellow", core="magic_green", moss=0.6),
    "ice": dict(rock="ice", patches="ice", eyes="eye_glow", core="magic_blue"),
    "crystal": dict(rock="rock", patches="crystal", eyes="eye_glow", core="magic_purple"),
}


def _pick(rng, v):
    return rng.pick(v) if isinstance(v, list) else v


def _figure(kind, d, variant, seed, size):
    """Build the figure of a monster from its table entry."""
    rng = _rng(kind, variant, seed)
    spec = figure.Spec(d["style"], size * d["size"] * rng.uniform(0.95, 1.05), d["body"], seed)
    lk = {k: _pick(rng, v) for k, v in d.get("look", {}).items() if k != "extras"}
    lk["extras"] = d.get("look", {}).get("extras", [])
    if "bones" in d:  # a mannequin: the bones replace the body afterwards
        lk.update(top=None, bottom=None, shoes=None, hair="bald", face=None, skin=d["bones"])
    else:
        lk["skin"] = rng.pick(d["skins"])
    lk["headwear"] = _pick(rng, d.get("hats", [None]))
    lk["carry"] = {sock: (asset, rng.pick(vs)) for sock, (asset, vs) in d.get("carry", {}).items()}
    m = figure.build(spec, figure.Look(seed=seed, **lk), f"{variant}_{seed}", held=d.get("held"))
    m.meta["creature"] = variant
    m.meta["voice"] = _voice(d["voice"], spec.H / 1.75)
    _figure_speeds(m, spec)
    return m, spec, lk["skin"]


def _figure_speeds(m, spec):
    """The figure clips walk 12 frames and run 8 a cycle (two steps), legs swinging 0.42 and 0.8 radians."""
    leg = spec.upper_leg + spec.lower_leg
    m.meta["walk_speed"] = beast.speed(4 * leg * math.sin(0.42), 12)
    m.meta["run_speed"] = beast.speed(4 * leg * math.sin(0.8), 8)


def _head_extras(m, spec, d, skin):
    """Pointed ears and tusks, added to the head (in its own space)."""
    w = spec.head_w
    head = m.parts["head"].mesh
    y = spec.pivot * w - w * 0.22
    if d.get("ears"):
        e = w * 0.3 * d["ears"]
        for s in (1, -1):
            base = (s * w * 0.46, y, -w * 0.02)
            head.merge(beast.cone(base, (s * (w * 0.46 + e), y + e * 0.35, -w * 0.12), w * 0.08, skin, 4))
    if d.get("tusks"):
        t = w * 0.25 * d["tusks"]
        for s in (1, -1):
            base = (s * w * 0.18, y - w * 0.3, w * 0.38)
            head.merge(beast.cone(base, (s * w * 0.24, y - w * 0.3 + t, w * 0.42), w * 0.05, "claw", 4))


def _bounds(mesh):
    (x0, y0, z0), (x1, y1, z1) = mesh.bounds()
    return (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2, x1 - x0, y1 - y0, z1 - z0


def _skeletal(m, spec, mat):
    """Swap a figure's flesh for bones of the same proportions."""
    w = spec.head_w
    for bone, _, _, _ in figure.BONES:
        part = m.parts[bone]
        cx, cy, cz, sx, sy, sz = _bounds(part.mesh)
        out = Mesh()
        if bone == "head":
            skull_c = (cx, cy + sy * 0.05, cz)
            out.merge(sphere(w * 0.47, mat, 5, 10, center=skull_c, stretch=(0.85, 1.0, 1.0)))
            out.merge(box(w * 0.55, w * 0.22, w * 0.45, mat, center=(cx, cy - sy * 0.32, cz + w * 0.12)))
            for s in (1, -1):  # dark sockets with a glow in each
                c = (cx + s * w * 0.17, cy + sy * 0.02, cz + w * 0.4)
                out.merge(box(w * 0.2, w * 0.17, w * 0.04, "paint_black", center=c))
                out.merge(beast.eye((c[0], c[1], c[2] + w * 0.02), (0.0, 0.0, 1.0), w * 0.05, "eye_glow"))
        elif bone == "chest":  # a ribcage: hoops round a breastbone
            for k in range(4):
                y = cy + sy * (0.3 - k * 0.2)
                out.merge(beast.tube([(cx, y, cz - sz * 0.35 + k * 0.01), (cx, y - sy * 0.06, cz + sz * 0.38)],
                                     [(sx * 0.48 - k * sx * 0.04, sx * 0.012 + w * 0.02)] * 2, mat, 8))
            out.merge(box(w * 0.08, sy * 0.8, w * 0.06, mat, center=(cx, cy, cz + sz * 0.38)))
            out.merge(box(sx * 0.85, w * 0.08, w * 0.12, mat, center=(cx, cy + sy * 0.42, cz)))  # collarbones
            out.merge(box(w * 0.1, sy, w * 0.1, mat, center=(cx, cy, cz - sz * 0.3)))  # spine
        elif bone in ("spine", "neck"):
            out.merge(box(w * 0.11, sy, w * 0.11, mat, center=(cx, cy, cz - (sz * 0.2 if bone == "spine" else 0.0))))
        elif bone == "hips":
            out.merge(box(sx * 0.85, sy * 0.35, sz * 0.5, mat, center=(cx, cy + sy * 0.1, cz)))
        elif bone.startswith(("hand", "foot")):
            out.merge(box(sx * 0.7, sy * 0.6, sz * 0.8, mat, center=(cx, cy, cz)))
        else:  # a long bone with a knob at the top
            r = min(sx, sz) * 0.16
            out.merge(beast.tube([(cx, cy + sy * 0.45, cz), (cx, cy - sy * 0.5, cz)], [r, r * 0.85], mat, 6))
            out.merge(sphere(r * 1.7, mat, 3, 6, center=(cx, cy + sy * 0.45, cz)))
        part.mesh = out


def _golem_body(m, spec, d, rng):
    """Swap a figure's body for chunks of rock (or ice, or crystal)."""
    w = spec.head_w
    rock = d["rock"]
    for name, _, _, _ in figure.BONES:
        part = m.parts[name]
        cx, cy, cz, sx, sy, sz = _bounds(part.mesh)
        out = Mesh()
        grow = 1.45 if name in ("chest", "hips", "upper_arm_l", "upper_arm_r", "lower_arm_l", "lower_arm_r") else 1.2
        pieces = 1 if name.startswith(("hand", "foot", "neck")) else 2
        for k in range(pieces):
            h = sy / pieces
            y = cy + sy / 2 - h * (k + 0.5)
            jit = [rng.uniform(0.85, 1.1) for _ in range(3)]
            top = (rng.uniform(0.7, 0.95), rng.uniform(0.7, 0.95))
            out.merge(box(sx * grow * jit[0], h * 1.05 * jit[1], sz * grow * jit[2], rock, center=(cx, y, cz),
                          top=top))
        if name in ("chest", "upper_arm_l", "upper_arm_r") or rng.random() < d.get("moss", 0.25):
            out.merge(box(sx * grow * 0.7, sy * 0.25, sz * grow * 0.7, d["patches"],
                          center=(cx, cy + sy * 0.42, cz)))
        if name == "chest":  # a glowing core
            out.merge(box(w * 0.4, w * 0.4, w * 0.1, d["core"], center=(cx, cy, cz + sz * grow * 0.5)))
        if name == "head":
            for s in (1, -1):
                out.merge(beast.eye((cx + s * w * 0.18, cy, cz + sz * grow * 0.5), (0.0, 0.0, 1.0), w * 0.08,
                                    d["eyes"]))
        part.mesh = out


FIGURE_PARAMS = {"size": Param(1.0, 0.3, 3.0, "scale of the creature's usual size")}


def _monster_builder(kind, table):
    def build(variant, seed=0, size=1.0):
        d = table[variant]
        m, spec, skin = _figure(kind, d, variant, seed, size)
        if "bones" in d:
            _skeletal(m, spec, d["bones"])
        else:
            _head_extras(m, spec, d, skin)
        if d.get("hover"):  # a ghost drifts with no legs under its robe
            for side in ("l", "r"):
                for bone in ("upper_leg", "lower_leg", "foot"):
                    m.parts[f"{bone}_{side}"].mesh = Mesh()
            m.meta["hover"] = d["hover"] * spec.H
            x, y, z = m.parts["hips"].offset
            m.parts["hips"].offset = (x, y + m.meta["hover"], z)
        return m
    build.__name__ = f"{kind}_creature"
    return build


def _golem_build(variant, seed=0, size=1.0):
    d = GOLEMS[variant]
    rng = _rng("golem", variant, seed)
    spec = figure.Spec("realistic", 1.7 * size * rng.uniform(0.95, 1.08), "heavy", seed)
    m = figure.build(spec, figure.Look(skin="rock", face=None, hair="bald", top=None, bottom=None, shoes=None,
                                       seed=seed), f"golem_{variant}_{seed}")
    _golem_body(m, spec, d, rng)
    m.meta["creature"] = f"{variant}_golem"
    m.meta["voice"] = _voice(("grunt", "roar", "grunt", "roar"), spec.H / 1.75)
    _figure_speeds(m, spec)
    return m


def _figure_clips(build):
    """The figure clips, stood on the monster's own feet (rock or bone ones are
    not the figure's), a ghost drifting above the ground."""
    def clips(variant, seed=0, **params):
        m = build(variant, seed, **params)
        m.meta["root"] = "hips"
        out = figure.clips(m)
        lift = m.meta.get("hover", 0.0)
        for kind, clip in out.items():
            n = len(clip["models"])
            for i, f in enumerate(clip["models"]):
                if kind == "die":
                    beast.place(f, "floor")
                elif lift:
                    x, y, z = f.parts["hips"].offset
                    f.parts["hips"].offset = (x, y + lift * (1.0 + 0.04 * math.sin(2 * math.pi * i / n)), z)
                else:
                    beast.place(f, "feet", ("foot_l", "foot_r"))
        return out
    return clips


# --------------------------------------------------------------------------- registration

for _name, _table, _make, _cls, _doc in (
        ("beast", BEASTS, beast.quadruped, beast.Quad, "wolves, foxes, boars, bears, big cats, rats, lizards, drakes"),
        ("bug", BUGS, beast.bug, beast.Bug, "spiders, a giant spider, a scorpion and a horned beetle"),
        ("flyer", FLYERS, beast.flyer, beast.Flyer, "bats and crows that hover and flap"),
        ("slime", SLIMES, beast.blob, beast.Blob, "slimes that wobble, hop and melt, and an ooze")):
    _b = _plan_builder(_name, _table, _make, _cls)
    register("creatures", _name, _b, list(_table), ("creature", _name), LAYOUT, clips=_plan_clips(_b), doc=_doc,
             params=PLAN_PARAMS)

for _name, _table, _doc in (("undead", UNDEAD, "skeletons (armed, armoured, archers), zombies and ghosts"),
                            ("humanoid", HUMANOIDS, "goblins, orcs, trolls and ogres carrying weapons")):
    _b = _monster_builder(_name, _table)
    register("creatures", _name, _b, list(_table), ("creature", _name), LAYOUT, clips=_figure_clips(_b), doc=_doc,
             params=FIGURE_PARAMS)

register("creatures", "golem", _golem_build, list(GOLEMS), ("creature", "golem"), LAYOUT,
         clips=_figure_clips(_golem_build), doc="stone, mossy, ice and crystal golems with glowing cores",
         params=FIGURE_PARAMS)
