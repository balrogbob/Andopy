"""Humanoid figures: a rig of rigid, pivoted parts in three styles, dressed
by a look, holding and wearing items, with animation clips.

    from procibattle import figure
    spec = figure.Spec("chibi", size=1.0, body="average", seed=3)
    m = figure.build(spec, figure.Look(skin="skin_tan", top="cloth_red"))
    clips = figure.clips(lambda: figure.build(spec, look), ["idle", "walk"])

Styles (heights at size 1):

  realistic  7.5 heads, 1.75 m: real proportions, slim limbs
  stylized   5.5 heads, 1.7 m: a bigger head, big hands and feet, chunky limbs
  chibi      2.4 heads, 1.0 m: a huge head with big low eyes, a small body

Ages (Spec(age=...)): adult, elder (a little shorter, stooped, a short careful
step), teen, child (about 8) and toddler (about 3), each with the proportions
of its age: a child's head is nearly as big as a grown-up's on a much smaller
body. The young (YOUNG) are not given fighting clips (see clips_for).

The rig (bones are parts; "_l" is the figure's left, +X; it faces +Z):

  hips > spine > chest > neck > head
                 chest > upper_arm_l > lower_arm_l > hand_l   (and _r)
  hips > upper_leg_l > lower_leg_l > foot_l                   (and _r)

Each part's mesh hangs from its pivot (limbs along -Y), so a rotation about
X swings a limb forward (negative) or back (positive). meta["rig"] lists the
bones with their parents and the usual humanoid names (Mixamo and Unity),
for retargeting. Sockets: hand_r / hand_l (an item's "grip"), arm_l / arm_r
(a shield's "arm"), head and eyes (headwear), back, hip_l and hip_r (gear),
overhead (a name tag or marker) and base (the ground between the feet).

Clothes are materials along the body (sleeves, trousers, boots and gloves
end at a small lip) plus extra pieces: skirts and robes, coats, capes,
tabards, armour, belts and more (see Look).
"""

import copy
import math
import random

from . import assembly as asm
from .mesh import (Mesh, Model, add, apply, box, compose, cross, cylinder, dot, loft, mul, rot_x, rot_y, rot_z, sphere,
                   sub, translate)
from .kits import items

TAU = 2 * math.pi
STYLES = ["realistic", "stylized", "chibi"]
BODIES = ["average", "slender", "broad", "heavy", "curvy"]

# Proportions as fractions of the height (radii too). The leg lengths and the
# ankle height add up to hip_y; the head is `head_w` wide (see items.CROWN).
PROPORTIONS = {
    "realistic": dict(
        height=1.75, head_w=0.088, chin=0.85, pivot=0.6, eyes_v=0.46, face_w=0.79, face_top=0.29, face_h=1.14,
        shoulder_y=0.815, shoulder_x=0.112, chest_y=0.70, waist_y=0.615, hip_y=0.50, crotch_y=0.465,
        chest_w=0.095, chest_d=0.058, waist_w=0.075, waist_d=0.05, pelvis_w=0.09, pelvis_d=0.056, hip_x=0.055,
        neck_r=0.026, upper_arm=0.172, lower_arm=0.145, hand=0.105, hand_w=0.05, hand_t=0.018,
        r_s=0.03, r_u=0.024, r_e=0.019, r_f=0.021, r_w=0.0135,
        upper_leg=0.235, lower_leg=0.225, r_h=0.05, r_k=0.03, r_c=0.033, r_a=0.018,
        foot=0.15, foot_w=0.055, ankle_y=0.04, mitt=False, item=1.0),
    "stylized": dict(
        height=1.7, head_w=0.138, chin=0.75, pivot=0.55, eyes_v=0.5, face_w=0.9, face_top=0.27, face_h=1.02,
        shoulder_y=0.77, shoulder_x=0.125, chest_y=0.66, waist_y=0.57, hip_y=0.44, crotch_y=0.41,
        chest_w=0.11, chest_d=0.068, waist_w=0.082, waist_d=0.055, pelvis_w=0.095, pelvis_d=0.06, hip_x=0.058,
        neck_r=0.03, upper_arm=0.15, lower_arm=0.135, hand=0.085, hand_w=0.05, hand_t=0.022,
        r_s=0.036, r_u=0.03, r_e=0.025, r_f=0.028, r_w=0.019,
        upper_leg=0.2, lower_leg=0.195, r_h=0.055, r_k=0.036, r_c=0.042, r_a=0.026,
        foot=0.16, foot_w=0.065, ankle_y=0.045, mitt=False, item=0.95),
    "chibi": dict(
        height=1.0, head_w=0.376, chin=0.62, pivot=0.5, eyes_v=0.57, face_w=0.9, face_top=0.22, face_h=0.84,
        shoulder_y=0.53, shoulder_x=0.13, chest_y=0.45, waist_y=0.4, hip_y=0.27, crotch_y=0.23,
        chest_w=0.115, chest_d=0.09, waist_w=0.11, waist_d=0.085, pelvis_w=0.115, pelvis_d=0.085, hip_x=0.06,
        neck_r=0.045, upper_arm=0.11, lower_arm=0.095, hand=0.065, hand_w=0.07, hand_t=0.06,
        r_s=0.045, r_u=0.04, r_e=0.037, r_f=0.038, r_w=0.036,
        upper_leg=0.11, lower_leg=0.11, r_h=0.06, r_k=0.05, r_c=0.052, r_a=0.046,
        foot=0.15, foot_w=0.085, ankle_y=0.05, mitt=True, item=0.6),
}

# Ages scale a style's proportions: the height, how big the head is on it (by style), how much of the
# height is leg and arm, and how round the body and limbs are.
AGES = ["toddler", "child", "teen", "adult", "elder"]
YOUNG = ("toddler", "child", "teen")
AGE_SCALE = {
    "toddler": dict(height=0.55, head=(1.52, 1.4, 1.1), hip=0.84, arm=0.86, shoulders=0.95, waist=1.3, hips=1.06,
                    limb=1.16, item=0.75),
    "child": dict(height=0.73, head=(1.27, 1.21, 1.06), hip=0.95, arm=0.94, shoulders=0.93, waist=1.05, hips=0.93,
                  limb=0.97, item=0.87),
    "teen": dict(height=0.92, head=(1.08, 1.06, 1.02), hip=1.0, arm=0.99, shoulders=0.95, waist=0.94, hips=0.95,
                 limb=0.93, item=0.97),
    "elder": dict(height=0.965, head=(1.0, 1.0, 1.0), hip=0.985, arm=1.0, shoulders=0.96, waist=1.08, hips=1.02,
                  limb=0.95, item=1.0),
}
STOOP = 0.26        # how far an elder's back bends forward (radians)


def proportions(style, age="adult"):
    """The style's PROPORTIONS at an age."""
    p = dict(PROPORTIONS[style])
    if age == "adult":
        return p
    a = AGE_SCALE[age]
    k = a["head"][STYLES.index(style)]
    p["height"] *= a["height"]
    p["item"] *= a["item"]
    chin = 1.0 - (items.CROWN + p["chin"]) * p["head_w"]
    p["head_w"] *= k
    # the shoulders keep their distance below the chin; hips by the leg's share; the rest in between as before
    shoulder = 1.0 - (items.CROWN + p["chin"]) * p["head_w"] - (chin - p["shoulder_y"]) * 0.92
    hip = p["hip_y"] * a["hip"]
    was = p["shoulder_y"] - p["hip_y"]
    for key in ("chest_y", "waist_y"):
        p[key] = hip + (p[key] - p["hip_y"]) / was * (shoulder - hip)
    p["crotch_y"] = hip - (p["hip_y"] - p["crotch_y"])
    leg = (hip - p["ankle_y"]) / (p["hip_y"] - p["ankle_y"])
    p["upper_leg"], p["lower_leg"] = p["upper_leg"] * leg, p["lower_leg"] * leg
    p["hip_y"], p["shoulder_y"] = hip, shoulder
    for keys, by in ((("upper_arm", "lower_arm"), "arm"), (("shoulder_x", "chest_w"), "shoulders"),
                     (("waist_w", "waist_d"), "waist"), (("pelvis_w", "pelvis_d", "hip_x"), "hips"),
                     (("r_s", "r_u", "r_e", "r_f", "r_w", "r_h", "r_k", "r_c", "r_a"), "limb")):
        for key in keys:
            p[key] *= a[by]
    return p


# body shapes scale widths and radii
_ARM = ("r_s", "r_u", "r_e", "r_f", "r_w")
_LEG = ("r_h", "r_k", "r_c", "r_a")
BODY_SCALE = {
    "average": {},
    "slender": dict(shoulder_x=0.94, chest_w=0.88, chest_d=0.9, waist_w=0.86, waist_d=0.88, pelvis_w=0.9,
                    pelvis_d=0.9, **{k: 0.86 for k in _ARM + _LEG}),
    "broad": dict(shoulder_x=1.13, chest_w=1.15, chest_d=1.1, waist_w=1.05, **{k: 1.15 for k in _ARM},
                  **{k: 1.08 for k in _LEG}),
    "heavy": dict(shoulder_x=1.08, chest_w=1.25, chest_d=1.3, waist_w=1.45, waist_d=1.6, pelvis_w=1.25,
                  pelvis_d=1.25, hip_x=1.1, **{k: 1.25 for k in _ARM + _LEG}),
    "curvy": dict(shoulder_x=0.93, chest_w=0.95, chest_d=1.18, waist_w=0.86, waist_d=0.92, pelvis_w=1.17,
                  pelvis_d=1.08, hip_x=1.08, r_h=1.12, **{k: 0.9 for k in _ARM}),
}

BONES = [  # bone, parent, Mixamo, Unity humanoid
    ("hips", None, "Hips", "Hips"), ("spine", "hips", "Spine", "Spine"), ("chest", "spine", "Spine2", "Chest"),
    ("neck", "chest", "Neck", "Neck"), ("head", "neck", "Head", "Head"),
    ("upper_arm_l", "chest", "LeftArm", "LeftUpperArm"), ("lower_arm_l", "upper_arm_l", "LeftForeArm",
                                                            "LeftLowerArm"),
    ("hand_l", "lower_arm_l", "LeftHand", "LeftHand"),
    ("upper_arm_r", "chest", "RightArm", "RightUpperArm"), ("lower_arm_r", "upper_arm_r", "RightForeArm",
                                                             "RightLowerArm"),
    ("hand_r", "lower_arm_r", "RightHand", "RightHand"),
    ("upper_leg_l", "hips", "LeftUpLeg", "LeftUpperLeg"), ("lower_leg_l", "upper_leg_l", "LeftLeg", "LeftLowerLeg"),
    ("foot_l", "lower_leg_l", "LeftFoot", "LeftFoot"),
    ("upper_leg_r", "hips", "RightUpLeg", "RightUpperLeg"), ("lower_leg_r", "upper_leg_r", "RightLeg",
                                                              "RightLowerLeg"),
    ("foot_r", "lower_leg_r", "RightFoot", "RightFoot"),
]

HAIR_STYLES = ["bald", "buzz", "short", "spiky", "long", "ponytail", "bun", "bob", "mohawk",
               "fringe", "swept", "curly", "afro", "wavy", "braids", "pigtails", "dreads", "cornrows", "undercut",
               "balding"]
_UNDER_HATS = {"spiky": "short", "mohawk": "buzz", "bun": "short", "swept": "short", "curly": "short",
               "afro": "short", "cornrows": "buzz", "undercut": "buzz", "fringe": "short"}  # what stays under a hat


class Spec:
    """Dimensions (metres) of one figure: a style, a size (1 = the style's
    usual height at that age), a body shape, an age and small seeded
    variations. (The young have children's bodies: no curvy ones, and no
    broad ones before the teens.)"""

    def __init__(self, style="realistic", size=1.0, body="average", seed=0, age="adult"):
        if style not in PROPORTIONS:
            raise ValueError(f"unknown style {style!r}: use one of {STYLES}")
        if body not in BODY_SCALE:
            raise ValueError(f"unknown body {body!r}: use one of {BODIES}")
        if age not in AGES:
            raise ValueError(f"unknown age {age!r}: use one of {AGES}")
        if age in YOUNG and (body == "curvy" or body == "broad" and age != "teen"):
            body = "average"
        self.style, self.body, self.size, self.seed, self.age = style, body, size, seed, age
        p = proportions(style, age)
        rng = random.Random(f"figure-{style}-{body}-{seed}" + ("" if age == "adult" else f"-{age}"))
        self.H = p["height"] * size
        self.mitt = p["mitt"]
        self.item_scale = p["item"] * size
        widths = BODY_SCALE[body]
        self.d = {}
        for k, v in p.items():
            if isinstance(v, bool) or k in ("height", "item"):
                continue
            if k in ("chin", "pivot", "eyes_v", "face_w", "face_top", "face_h"):  # head units, not heights
                self.d[k] = v
                continue
            jit = rng.uniform(0.97, 1.03) if k.startswith(("r_", "chest", "waist", "pelvis", "shoulder_x")) else 1.0
            self.d[k] = v * widths.get(k, 1.0) * jit * self.H

    def __getattr__(self, k):
        try:
            return self.__dict__["d"][k]
        except KeyError:
            raise AttributeError(k) from None

    @property
    def rim(self):
        """Height of the head's brow line (where hats sit) above the ground."""
        return self.H - items.CROWN * self.head_w


class Look:
    """What a figure wears. Materials are folk-atlas names; None leaves skin.

    skin, face (a face decal, or None for a blank face), hair (a HAIR_STYLES name), hair_mat, beard
    (None, "beard", "stubble_chin" or "moustache");
    top (shirt or jacket), sleeves ("none", "short", "elbow" or "long"),
    bottom (trousers), legs ("long", "knee" or "shorts"), shoes, boots
    (0 = shoes .. 1 = to the knee), gloves;
    socks (None, or (material, how far up the shin 0..1)), sole (a trainer's
    white sole, say) and sandals (straps over the bare foot);
    skirt (None, "skirt", "robe", "kilt", "dress", "long_skirt" or "gown")
    and skirt_mat (robes, dresses and gowns are cut from the top);
    extras: a list of (piece, material) from EXTRAS;
    headwear: an items.HEADWEAR variant; carry: {socket: (asset, variant)}
    for held and worn items (hand_r, hand_l, arm_l, back, hip_l, hip_r);
    eyewear: glasses and such, worn along with a hat; mask: (kind, material)
    from MASKS (a domino mask, a cowl or a full mask, with blank white eyes);
    emblem: a cut-out tile (atlas.EMBLEMS or PRINTS) on the chest;
    prosthetics: limbs ("leg_l", "arm_r" ...) replaced below the knee or elbow;
    nose, ears: False leaves them off (procibattle.humanoid's aliens).
    """

    def __init__(self, skin="skin_light", face="face_real", hair="short", hair_mat="hair_brown", beard=None,
                 top="cloth_white", sleeves="long", bottom="cloth_brown", legs="long", shoes="leather_dark",
                 boots=0.0, gloves=None, skirt=None, skirt_mat=None, extras=(), headwear=None, carry=None, seed=0,
                 nose=True, ears=True, eyewear=None, mask=None, emblem=None, socks=None, sole=None, sandals=None,
                 prosthetics=()):
        self.skin, self.face, self.hair, self.hair_mat, self.beard = skin, face, hair, hair_mat, beard
        self.nose, self.ears = nose, ears
        self.top, self.sleeves, self.bottom, self.legs = top or skin, sleeves, bottom or skin, legs
        self.shoes, self.boots, self.gloves = shoes or skin, boots, gloves
        self.skirt = skirt
        self.skirt_mat = skirt_mat or (self.top if skirt in ("robe", "dress", "gown") else self.bottom)
        self.eyewear, self.mask, self.emblem = eyewear, mask, emblem
        self.socks, self.sole, self.sandals, self.prosthetics = socks, sole, sandals, tuple(prosthetics)
        self.extras = list(extras)
        self.headwear = headwear
        self.carry = dict(carry or {})
        self.seed = seed


EXTRAS = ["belt", "cape", "tabard", "coat", "vest", "apron", "breastplate", "pauldrons", "collar", "tie", "scarf",
          "shoulder_pads", "backplate", "knee_pads", "bracers", "sash", "badge",
          "jacket", "lapels", "hoodie", "puffer", "dungarees", "trunks", "gauntlets", "boot_cuffs", "utility_belt",
          "high_collar", "necklace", "lanyard", "watch", "fins"]
MASKS = ["domino", "cowl", "full"]
_JACKETS = ("vest", "breastplate", "coat", "jacket", "hoodie", "puffer")     # what covers the shirt
_SLEEVED = ("coat", "jacket", "hoodie", "puffer")


# --------------------------------------------------------------------------- mesh helpers

def _oval(y, rx, rz, cz=0.0, sides=10, x=0.0):
    """A horizontal ellipse ring; point 0 faces +Z (the front)."""
    return [(x + math.sin(k * TAU / sides) * rx, y, cz + math.cos(k * TAU / sides) * rz) for k in range(sides)]


def _limb(stations, cover, sides=8):
    """A limb hanging along -Y: stations [(y, radius), ...] from the pivot down;
    cover [(y_end, material, grow), ...] from the top, the last ending at the
    bottom station: each material runs down to its y_end, `grow` puffing it
    out (cloth over skin), and is lofted on its own so a sleeve or a boot
    ends at a small lip."""
    def radius(y):
        for (y0, r0), (y1, r1) in zip(stations, stations[1:]):
            if y1 <= y <= y0:
                return r0 + (r1 - r0) * ((y0 - y) / (y0 - y1) if y0 != y1 else 0.0)
        return stations[-1][1]

    out = Mesh()
    top = stations[0][0]
    for y_end, mat, grow in cover:
        if y_end >= top:
            continue
        ys = [top] + [y for y, _ in stations if y_end < y < top] + [y_end]
        out.merge(loft([_oval(y, radius(y) * grow, radius(y) * grow, sides=sides) for y in ys], mat))
        top = y_end
    return out


def _cover(length, ends):
    """Cover spans for a limb of `length` (top at 0) from [(fraction, material, grow)]."""
    return [(-length * f, mat, grow) for f, mat, grow in ends]


# --------------------------------------------------------------------------- the head

def _head_rings(spec):
    """Rings of the head in head space (y = 0 at the brow line): (y, rx, rz, cz) in head widths."""
    w = spec.head_w
    chin = spec.chin
    if spec.style == "chibi":
        lower = [(-chin, 0.25, 0.25, 0.1), (-chin * 0.8, 0.42, 0.48, 0.05), (-chin * 0.45, 0.5, 0.56, 0.02)]
    elif spec.style == "stylized":
        lower = [(-chin, 0.2, 0.2, 0.2), (-chin * 0.8, 0.4, 0.45, 0.08), (-chin * 0.47, 0.49, 0.54, 0.03)]
    else:
        lower = [(-chin, 0.15, 0.13, 0.27), (-chin * 0.85, 0.32, 0.42, 0.1), (-chin * 0.53, 0.47, 0.52, 0.04),
                 (-chin * 0.24, 0.5, 0.55, 0.02)]
    rings = [(y * w, rx * w, rz * w, cz * w) for y, rx, rz, cz in lower]
    a, c = w / 2, w / 2 * items.DEPTH
    rings.append((0.0, a, c, 0.0))
    for phi in (30, 55, 75, 88):
        t = math.radians(phi)
        rings.append((math.sin(t) * items.CROWN * w, a * math.cos(t), c * math.cos(t), 0.0))
    return rings


def _head(spec, look):
    """The head mesh in head space (y = 0 at the brow line), and the face decal."""
    w = spec.head_w
    sides = 12
    specs = _head_rings(spec)
    rings = [_oval(y, rx, rz, cz, sides) for y, rx, rz, cz in specs]
    whole = look.mask is not None and look.mask[0] == "full"
    cover = look.mask[1] if whole else look.skin
    m = loft(rings, cover)
    # the face: the front quads again, lifted off the skin, mapped onto the face tile
    top = spec.face_top * w
    height = spec.face_h * w
    fw = spec.face_w * w
    lift = max(w * 0.02, 0.004)  # clear of the skin, so the two never flicker
    centre = (0.0, 0.0, 0.0)
    for j in range(len(rings) - 1 if look.face and not whole else 0):
        if specs[j][0] > top:
            break
        for k in range(sides):
            k2 = (k + 1) % sides
            mid = (k + 0.5) * TAU / sides
            if math.cos(mid) < 0.25:
                continue
            quad = [rings[j][k], rings[j][k2], rings[j + 1][k2], rings[j + 1][k]]
            n = _normal(quad)
            pts = [(p[0] + n[0] * lift, p[1] + n[1] * lift, p[2] + n[2] * lift) for p in quad]
            # clamped to the tile: its border is transparent, so the edge quads stretch nothing visible
            uvs = [(min(max(0.5 + p[0] / fw, 0.0), 1.0), min(max((top - p[1]) / height, 0.0), 1.0)) for p in pts]
            m.poly(pts, look.face, outward=centre, uvs=uvs)
    if spec.style != "chibi" and look.nose and not whole:  # a nose and ears
        nose_y = -spec.chin * w * 0.5
        front = next(rz + cz for y, rx, rz, cz in specs if y >= nose_y)
        m.merge(box(w * 0.1, w * 0.2, w * 0.12, look.skin, center=(0.0, nose_y + w * 0.04, front + w * 0.03),
                    top=(0.5, 0.3), shift=(0.0, -w * 0.04)))
    if look.mask:
        m.merge(_mask(spec, *look.mask))
    for s in (-1, 1) if look.ears and not (look.mask and look.mask[0] != "domino") else ():
        r = w * (0.09 if spec.style != "chibi" else 0.07)
        m.merge(sphere(r, look.skin, 3, 6, center=(s * w * 0.49, -w * 0.22, -w * 0.02), stretch=(0.45, 1.3, 0.9)))
    return m


EYES = {"realistic": (0.19, 0.46, 0.085, 0.05), "stylized": (0.2, 0.5, 0.1, 0.08),
        "chibi": (0.22, 0.57, 0.11, 0.12)}      # on the face tile: how far out, how far down, half width and height


def _on_face(spec, u, v, lift):
    """The point of the head's front under the face tile's (u, v), lifted by `lift` (in head widths)."""
    w = spec.head_w
    x, y = (u - 0.5) * spec.face_w * w, (spec.face_top - v * spec.face_h) * w
    rings = _head_rings(spec)
    for (y0, rx0, rz0, cz0), (y1, rx1, rz1, cz1) in zip(rings, rings[1:]):
        if y0 <= y <= y1:
            t = (y - y0) / (y1 - y0)
            rx, rz, cz = rx0 + (rx1 - rx0) * t, rz0 + (rz1 - rz0) * t, cz0 + (cz1 - cz0) * t
            break
    else:
        _, rx, rz, cz = rings[0] if y < rings[0][0] else rings[-1]
    a = math.asin(min(max(x / rx, -0.97), 0.97))
    return (math.sin(a) * (rx + lift * w), y, cz + math.cos(a) * (rz + lift * w))


def _mask(spec, kind, mat):
    """A mask on the head, in head space: a domino round the eyes, a cowl that leaves the mouth and chin
    free, or (full) nothing more than the eyes, the head itself being covered. The eyes are blank."""
    w = spec.head_w
    ex, ey, rx, ry = EYES[spec.style]
    m = Mesh()
    lift = 0.045
    if kind == "domino":
        n = 12
        half = ex + rx * 1.75
        rows = []
        for i in range(n + 1):
            u = 0.5 + half * (2 * i / n - 1)
            off = abs(u - 0.5)
            t = min(off / half, 1.0)
            up = ry * 1.45 * (0.72 + 0.4 * t) if t < 0.94 else ry * 1.5     # winged out at the temples
            down = ry * 1.5 * (0.35 + 0.65 * math.sin(min(t * 1.35, 1.0) * math.pi / 2)) * (1.0 if t < 0.8 else 0.45)
            rows.append([_on_face(spec, u, ey - up, lift), _on_face(spec, u, ey, lift),
                         _on_face(spec, u, ey + down, lift)])
        for a, b in zip(rows, rows[1:]):
            for j in range(2):
                m.poly([a[j], b[j], b[j + 1], a[j + 1]], mat, outward=(0.0, 0.0, 0.0))
    elif kind == "cowl":
        m.merge(items._shell(w, 1.1, -spec.chin * w * 0.98, mat, open_front=0.8,
                             open_below=(spec.face_top - (ey + ry * 1.7) * spec.face_h) * w))
        lift = 0.1 if spec.style != "chibi" else 0.09
    for s in (-1, 1):
        c = (0.5 + s * ex, ey)
        ring = []
        for k in range(8):
            a = k * TAU / 8
            x, y = math.cos(a) * rx * 1.05, math.sin(a) * ry * (0.85 if math.sin(a) < 0 else 0.75)
            y += s * x * -0.35                                               # slanted up at the outer ends
            ring.append(_on_face(spec, c[0] + x, c[1] + y, lift + 0.03))
        m.poly(ring, "paint_white", outward=(0.0, 0.0, 0.0))
    return m


def _normal(quad):
    a, b, c = quad[0], quad[1], quad[2]
    u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    length = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2) or 1.0
    n = (n[0] / length, n[1] / length, n[2] / length)
    mid = [sum(p[i] for p in quad) / 4 for i in range(3)]
    return n if n[0] * mid[0] + n[1] * mid[1] + n[2] * mid[2] > 0 else (-n[0], -n[1], -n[2])


def _hair(spec, look, hatted):
    """Hair in head space."""
    w = spec.head_w
    style = _UNDER_HATS.get(look.hair, look.hair) if hatted else look.hair
    mat = look.hair_mat
    m = Mesh()
    if style == "bald":
        return m
    hairline = 0.22 * w  # the face stays clear below this, in front
    if style == "buzz":
        m.merge(_cap(w, 1.025, -0.3 * w, mat, hairline))
    elif style in ("short", "spiky", "ponytail", "bun", "mohawk"):
        m.merge(_cap(w, 1.055, -0.38 * w, mat, hairline))
    elif style == "bob":
        m.merge(_cap(w, 1.1, -spec.chin * w * 0.85, mat, hairline, open_side=1.25))
    elif style == "long":
        m.merge(_cap(w, 1.1, -spec.chin * w * 1.6, mat, hairline, open_side=1.2))
    elif style in ("fringe", "swept", "curly", "braids", "pigtails"):
        m.merge(_cap(w, 1.06, -0.38 * w, mat, 0.03 * w if style == "fringe" else hairline))
    elif style in ("undercut", "cornrows"):
        m.merge(_cap(w, 1.03, -0.3 * w, mat, hairline))
    elif style == "wavy":
        m.merge(_cap(w, 1.09, -spec.chin * w * 1.1, mat, hairline, open_side=1.2))
    elif style == "dreads":
        m.merge(_cap(w, 1.05, -0.3 * w, mat, hairline))
    elif style == "afro":
        m.merge(sphere(w * 0.76, mat, 7, 12, center=(0.0, w * 0.2, -w * 0.24), stretch=(1.0, 0.98, 1.0)))
    elif style == "balding":            # a horseshoe round the back and sides
        rings = [[(math.sin(a) * w * 0.5 * k, y * w, math.cos(a) * w * 0.5 * items.DEPTH * k)
                  for a in (1.15 + (TAU - 2.3) * i / 10 for i in range(11))]
                 for y, k in ((-0.38, 1.0), (-0.34, 1.07), (0.0, 1.09), (0.16, 1.05), (0.2, 0.93))]
        m.merge(_sheet(rings, mat))
    if style == "spiky":
        rng = random.Random(f"spikes-{look.seed}")
        for k in range(9):
            a = rng.uniform(-2.6, 2.6)
            el = rng.uniform(0.45, 1.25)
            d = (math.sin(a) * math.cos(el), math.sin(el), math.cos(a) * math.cos(el) * 1.1)
            base = (d[0] * w * 0.45, d[1] * items.CROWN * w * 0.9, d[2] * w * 0.5)
            tip = (base[0] + d[0] * w * 0.35, base[1] + d[1] * w * 0.3 + w * 0.05, base[2] + d[2] * w * 0.3)
            m.merge(items.tube([base, tip], [w * 0.13, w * 0.01], mat, 5))
    elif style == "mohawk":
        m.merge(box(w * 0.12, w * 0.3, w * 1.0, mat, center=(0.0, items.CROWN * w + w * 0.05, -w * 0.05),
                    top=(0.4, 0.8)))
    elif style == "ponytail":
        m.merge(items.tube([(0.0, w * 0.15, -w * 0.55), (0.0, -w * 0.1, -w * 0.72), (0.0, -w * 0.6, -w * 0.7)],
                           [w * 0.1, w * 0.09, w * 0.03], mat, 6))
    elif style == "bun":
        m.merge(sphere(w * 0.2, mat, 4, 6, center=(0.0, w * 0.45, -w * 0.45)))
    elif style == "swept":  # a wave of hair up and over from the front
        for k, x in enumerate((-0.24, -0.08, 0.08, 0.24)):
            m.merge(items.tube([(x * w, 0.27 * w, 0.44 * w), (x * w * 1.1 + 0.05 * w, 0.56 * w, 0.4 * w),
                                (x * w + 0.1 * w, 0.66 * w, 0.05 * w), (x * w + 0.06 * w, 0.52 * w, -0.3 * w)],
                               [w * 0.08, w * 0.13, w * 0.12, w * 0.04], mat, 6))
    elif style == "curly":
        rng = random.Random(f"curls-{look.seed}")
        for k in range(26):
            a = rng.uniform(-math.pi, math.pi)
            el = rng.uniform(0.05, 1.45) if abs(a) > 1.0 else rng.uniform(0.62, 1.45)
            r = w * rng.uniform(0.11, 0.16)
            m.merge(sphere(r, mat, 3, 6, center=(math.sin(a) * math.cos(el) * w * 0.5,
                                                 math.sin(el) * items.CROWN * w * 0.98,
                                                 math.cos(a) * math.cos(el) * w * 0.55)))
        for k in range(7):
            a = 1.25 + k * (TAU - 2.5) / 6
            m.merge(sphere(w * 0.13, mat, 3, 6, center=(math.sin(a) * w * 0.5, -w * 0.25, math.cos(a) * w * 0.55)))
    elif style == "wavy":
        for k in range(9):
            a = 1.3 + k * (TAU - 2.6) / 8
            x, z = math.sin(a) * w * 0.53, math.cos(a) * w * 0.58
            low = -spec.chin * w * 1.55
            m.merge(items.tube([(x, -w * 0.05, z), (x * 1.14, low * 0.45, z * 1.12), (x * 0.98, low * 0.75, z),
                                (x * 1.12, low, z * 1.1)], [w * 0.12, w * 0.13, w * 0.11, w * 0.03], mat, 6))
    elif style in ("braids", "pigtails"):
        for s in (-1, 1):
            if style == "pigtails":     # tied out at the sides
                m.merge(sphere(w * 0.085, "cloth_red", 3, 6, center=(s * w * 0.56, w * 0.05, -w * 0.12)))
                m.merge(items.tube([(s * w * 0.55, w * 0.05, -w * 0.12), (s * w * 0.78, -w * 0.02, -w * 0.14),
                                    (s * w * 0.8, -w * 0.4, -w * 0.12)], [w * 0.07, w * 0.14, w * 0.03], mat, 6))
            else:                       # plaits down over the shoulders
                pts = [(s * w * 0.5, -w * 0.3 - k * w * 0.13, w * (0.05 + 0.05 * k) - w * 0.1) for k in range(7)]
                m.merge(items.tube(pts, [w * (0.1 if k % 2 else 0.075) for k in range(7)], mat, 6))
                m.merge(sphere(w * 0.07, "cloth_red", 3, 6, center=pts[-1]))
    elif style == "dreads":
        rng = random.Random(f"dreads-{look.seed}")
        for k in range(17):
            a = 1.05 + k * (TAU - 2.1) / 16
            x, z = math.sin(a) * w * 0.5, math.cos(a) * w * 0.55
            low = -spec.chin * w * rng.uniform(1.15, 1.5)
            m.merge(items.tube([(x * 0.75, w * 0.36, z * 0.75), (x * 1.1, w * 0.05, z * 1.1),
                                (x * 1.16, low * 0.5, z * 1.14), (x * 1.1, low, z * 1.12)],
                               [w * 0.06, w * 0.065, w * 0.06, w * 0.035], mat, 5))
    elif style == "cornrows":
        for k in range(7):
            x = (k - 3) * 0.13
            reach = math.sqrt(max(0.0, 1.0 - (x / 0.52) ** 2))
            pts = [(x * w, math.sin(t) * items.CROWN * w * 1.03 * reach, math.cos(t) * w * 0.575 * reach)
                   for t in (0.5 + i * (math.pi - 0.4) / 7 for i in range(8))]
            m.merge(items.tube(pts, w * 0.04, mat, 5))
    elif style == "undercut":
        m.merge(sphere(w * 0.42, mat, 4, 10, center=(0.0, w * 0.36, w * 0.03), stretch=(1.0, 0.75, 1.3)))
    if look.beard == "beard":
        m.merge(sphere(w * 0.36, mat, 4, 8, center=(0.0, -spec.chin * w * 0.85, w * 0.2), stretch=(1.2, 0.8, 1.0)))
    elif look.beard == "moustache":
        m.merge(box(w * 0.32, w * 0.06, w * 0.08, mat, center=(0.0, -spec.chin * w * 0.68, w * 0.5), top=(0.8, 1.0)))
    elif look.beard == "stubble_chin":
        m.merge(box(w * 0.18, w * 0.16, w * 0.1, mat, center=(0.0, -spec.chin * w * 0.95, w * 0.3)))
    return m


def _cap(w, scale, y_low, mat, hairline, open_side=1.05):
    """A hair shell over the cranium, down to y_low behind and at the sides,
    the face left clear below the hairline (open_side: how far round, radians)."""
    return items._shell(w, scale, y_low, mat, open_front=open_side, open_below=hairline)


# --------------------------------------------------------------------------- the body

def _sheet(rings, mat):
    """Two-sided open surface through rings of equal length (skirts, capes)."""
    m = Mesh()
    for a, b in zip(rings, rings[1:]):
        for i in range(len(a) - 1):
            quad = [a[i], a[i + 1], b[i + 1], b[i]]
            m.poly(quad, mat)
            m.poly(list(reversed(quad)), mat)
    return m


def _arc(y, rx, rz, a0, a1, n=8, cz=0.0):
    """Points along an ellipse from angle a0 to a1 (radians from +Z, through +X)."""
    return [(math.sin(a0 + (a1 - a0) * k / n) * rx, y, cz + math.cos(a0 + (a1 - a0) * k / n) * rz)
            for k in range(n + 1)]


def _foot(spec, mat):
    """A shoe (or a bare foot) in foot space: the ankle at the origin, the sole on the ground."""
    a, f, w = spec.ankle_y, spec.foot, spec.foot_w
    rings = []
    for z, wf, hf in ((-0.25, 0.72, 1.25), (0.1, 0.95, 1.0), (0.5, 1.0, 0.62), (0.75, 0.78, 0.38)):
        hw, h = w / 2 * wf, a * hf
        rings.append([(x, y - a, z * f) for x, y in ((-hw, 0.0), (hw, 0.0), (hw, h * 0.6), (hw * 0.55, h),
                                                      (-hw * 0.55, h), (-hw, h * 0.6))])
    return loft(rings, mat)


def _sole(spec, mat):
    """A shoe's sole, a little wider than the shoe, down to the ground."""
    a, f, w = spec.ankle_y, spec.foot, spec.foot_w
    rings = []
    for z, wf in ((-0.27, 0.74), (0.1, 1.02), (0.5, 1.07), (0.77, 0.84)):
        hw = w / 2 * wf
        rings.append([(-hw, -a - 0.0015, z * f), (hw, -a - 0.0015, z * f), (hw, -a * 0.76, z * f),
                      (-hw, -a * 0.76, z * f)])
    return loft(rings, mat)


def _hand(spec, side, mat, fist):
    """A hand hanging from the wrist, palm in, thumb forward; returns (mesh, grip point)."""
    L, W, T = spec.hand, spec.hand_w, spec.hand_t
    s = 1 if side == "l" else -1
    m = Mesh()
    if spec.mitt:
        m.merge(sphere(W * 0.55, mat, 4, 8, center=(0.0, -L * 0.5, 0.0), stretch=(T / W * 1.2, L / W * 0.9, 1.0)))
        m.merge(sphere(W * 0.2, mat, 3, 6, center=(-s * T * 0.2, -L * 0.4, W * 0.45)))
        return m, (-s * T * 0.3, -L * 0.5, 0.0)
    m.merge(box(T, L * 0.5, W, mat, center=(0.0, -L * 0.25, 0.0)))
    if fist:
        m.merge(box(T * 2.2, L * 0.34, W * 0.92, mat, center=(-s * T * 0.6, -L * 0.62, 0.0)))
        m.merge(box(T * 0.9, L * 0.26, W * 0.3, mat, center=(-s * T * 0.9, -L * 0.42, W * 0.48)))
        return m, (-s * T * 0.75, -L * 0.6, 0.0)
    m.merge(box(T * 0.8, L * 0.45, W * 0.92, mat, center=(0.0, -L * 0.72, 0.0), top=(1.0, 1.0)))
    m.merge(box(T * 0.85, L * 0.32, W * 0.28, mat, center=(-s * T * 0.35, -L * 0.3, W * 0.55), top=(0.8, 0.8)))
    return m, (-s * T * 0.6, -L * 0.55, 0.0)


HAT_TILT = {"cowboy_hat": 0.22, "straw_hat": 0.2, "top_hat": 0.1, "wizard_hat": 0.08}  # radians, pushed back
SLEEVES = {"none": 0.0, "short": 0.5, "elbow": 1.1, "long": 2.0}  # how far down the arm (upper arm = 0..1)
LEGS = {"shorts": 0.45, "knee": 1.1, "long": 2.0}  # how far down the leg (upper leg = 0..1)


def build(spec, look, name="figure", held=None, fists=()):
    """A dressed figure (see the module docstring). `held` overrides the hold
    pose of each hand ({"r": kind, "l": kind}); by default it follows the items.
    fists: sides ("l", "r") whose hand is a fist though it carries no item
    (something held is added afterwards)."""
    from . import registry  # the kits import this module

    H = spec.H
    w = spec.head_w
    m = Model(name, {"atlas": "folk", "kind": "character", "style": spec.style, "body": spec.body, "age": spec.age,
                     "height": round(H, 4)})
    if spec.age == "elder":
        m.meta["stoop"] = STOOP
    torso_top = look.top
    for piece, mat in look.extras:
        if piece in _JACKETS:
            torso_top = mat
    sleeve_mat = next((mat for piece, mat in look.extras if piece in _SLEEVED), look.top)

    # ---- torso: hips > spine > chest, each ring a little inside the one below a joint
    hip_y, waist_y, chest_y, sh_y = spec.hip_y, spec.waist_y, spec.chest_y, spec.shoulder_y
    head_pivot = spec.rim - spec.pivot * w
    neck_base = sh_y + (head_pivot - sh_y) * 0.25
    chest_hi = chest_y + (sh_y - chest_y) * 0.7
    bust = 0.012 * H if spec.body == "curvy" else 0.0
    hip_top = hip_y + (waist_y - hip_y) * 0.3

    def ring(y, rx, rz, cz=0.0, k=1.0):
        return _oval(y, rx * k, rz * k, cz)
    bottom = look.skirt_mat if look.skirt in ("robe", "dress", "gown") else look.bottom
    hips = loft([ring(spec.crotch_y - hip_y, spec.pelvis_w * 0.62, spec.pelvis_d * 0.85),
                 ring(hip_top - hip_y, spec.pelvis_w, spec.pelvis_d),
                 ring(waist_y - hip_y, spec.waist_w, spec.waist_d)], bottom)
    spine = loft([ring(-0.012 * H, spec.waist_w, spec.waist_d, k=0.96),
                  ring(chest_y - waist_y, spec.chest_w * 0.95, spec.chest_d * 0.95)], torso_top)
    chest = loft([ring(-0.012 * H, spec.chest_w * 0.95, spec.chest_d * 0.95, k=0.96),
                  ring(chest_hi - chest_y, spec.chest_w, spec.chest_d, cz=bust),
                  ring(sh_y + 0.008 * H - chest_y, spec.shoulder_x * 0.85, spec.chest_d * 0.72),
                  ring(neck_base - chest_y, spec.neck_r * 1.35, spec.neck_r * 1.25)], torso_top)
    m.add("hips", hips, (0.0, hip_y, 0.0))
    m.add("spine", spine, (0.0, waist_y - hip_y, 0.0), parent="hips")
    m.add("chest", chest, (0.0, chest_y - waist_y, 0.0), parent="spine")
    neck_len = head_pivot - neck_base
    neck_mat = torso_top if any(p in ("collar", "scarf") for p, _ in look.extras) else look.skin
    m.add("neck", cylinder(spec.neck_r, spec.neck_r * 0.95, neck_len + w * 0.2, neck_mat, 8, "y",
                           (0.0, (neck_len + w * 0.2) / 2 - 0.01 * H, 0.0)), (0.0, neck_base - chest_y, 0.0),
          parent="chest")

    # ---- head: the skull and face, hair, headwear
    head = _head(spec, look)
    if not (look.mask and look.mask[0] != "domino"):
        head.merge(_hair(spec, look, look.headwear is not None))
    m.add("head", head.transformed(translate(0.0, spec.pivot * w, 0.0)), (0.0, neck_len, 0.0), parent="neck")
    eye_y = (spec.face_top - spec.eyes_v * spec.face_h) * w
    asm.add_socket(m, "head", (0.0, spec.pivot * w, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "head", w / 2,
                   kind="head")
    asm.add_socket(m, "eyes", (0.0, spec.pivot * w + eye_y, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "head", w / 2,
                   kind="eyes")
    asm.add_socket(m, "overhead", (0.0, spec.pivot * w + items.CROWN * w + 0.08 * H, 0.0), (0.0, 1.0, 0.0),
                   (0.0, 0.0, 1.0), "head", 0.1)

    # ---- arms
    carry = dict(look.carry)
    holds = {}
    for side, s in (("l", 1), ("r", -1)):
        ua, la = spec.upper_arm, spec.lower_arm
        reach = SLEEVES[look.sleeves]
        skin = look.skin
        sleeve_end = min(max(reach - 1.0, 0.0), 1.0)  # down the forearm
        bracer = next((mat for p, mat in look.extras if p == "bracers"), None)
        lower_spans = [(sleeve_end, sleeve_mat, 1.08)]
        if bracer:  # from mid-forearm to the wrist, over whatever is under it
            lower_spans += [(0.45, skin, 1.0), (1.0, bracer, 1.2)]
        lower_spans.append((1.0, skin, 1.0))
        metal_arm = f"arm_{side}" in look.prosthetics
        if metal_arm:       # a carbon forearm and a metal hand below the elbow
            lower_spans = [(sleeve_end, sleeve_mat, 1.08), (0.82, "carbon", 1.0), (1.0, "chrome", 0.95)]
        upper = _limb([(0.0, spec.r_s), (-0.3 * ua, spec.r_u * 1.05), (-0.75 * ua, spec.r_u), (-ua, spec.r_e)],
                      _cover(ua, [(min(reach, 1.0), sleeve_mat, 1.08), (1.0, skin, 1.0)]))
        upper.merge(sphere(spec.r_s * (1.02 if reach > 0 else 0.97), sleeve_mat if reach > 0 else skin, 4, 8))
        lower = _limb([(0.0, spec.r_e), (-0.25 * la, spec.r_f), (-la, spec.r_w)], _cover(la, lower_spans))
        lower.merge(sphere(spec.r_e * (1.08 if reach > 1.0 else 1.0), sleeve_mat if reach > 1.0 else skin, 3, 8))
        item = carry.get(f"hand_{side}")
        hand, grip_at = _hand(spec, side, look.gloves or ("gunmetal" if metal_arm else skin),
                              item is not None or side in fists)
        m.add(f"upper_arm_{side}", upper, (s * spec.shoulder_x, sh_y - chest_y, 0.0), parent="chest")
        m.add(f"lower_arm_{side}", lower, (0.0, -ua, 0.0), parent=f"upper_arm_{side}")
        m.add(f"hand_{side}", hand, (0.0, -la, 0.0), parent=f"lower_arm_{side}")
        asm.add_socket(m, f"hand_{side}", grip_at, (0.0, 0.0, 1.0), (0.0, -1.0, 0.0), f"hand_{side}", spec.hand_w,
                       kind="grip")
        asm.add_socket(m, f"arm_{side}", (s * spec.r_f, -0.55 * la, 0.0), (s, 0.0, 0.0), (0.0, 0.0, 1.0),
                       f"lower_arm_{side}", spec.r_f * 2, kind="arm")

    # ---- legs
    for side, s in (("l", 1), ("r", -1)):
        ul, ll = spec.upper_leg, spec.lower_leg
        reach = LEGS[look.legs]
        trouser, skin = look.bottom, look.skin
        upper = _limb([(0.0, spec.r_h), (-0.15 * ul, spec.r_h * 0.95), (-0.6 * ul, spec.r_h * 0.78), (-ul, spec.r_k)],
                      _cover(ul, [(min(reach, 1.0), trouser, 1.04), (1.0, skin, 1.0)]))
        upper.merge(sphere(spec.r_h * 0.9, trouser, 3, 8))
        boot_top = 1.0 - look.boots * 0.92
        spans = [(min(max(reach - 1.0, 0.0), boot_top), trouser, 1.04), (boot_top, skin, 1.0),
                 (1.0, look.shoes, 1.14)]  # spans already covered are skipped
        if look.socks and look.boots < look.socks[1]:
            spans[1:] = [(1.0 - look.socks[1], skin, 1.0), (max(boot_top, 1.0 - look.socks[1]), look.socks[0], 1.07),
                         (0.97, look.socks[0], 1.07), (1.0, look.shoes, 1.14)]
        elif look.sandals:
            spans[1:] = [(1.0, skin, 1.0)]
        pads = next((mat for p, mat in look.extras if p == "knee_pads"), None)
        lower = _limb([(0.0, spec.r_k), (-0.28 * ll, spec.r_c), (-0.85 * ll, spec.r_a * 1.1), (-ll, spec.r_a)],
                      _cover(ll, spans))
        lower.merge(sphere(spec.r_k * 1.04, trouser if reach > 1.0 else skin, 3, 8))
        if f"leg_{side}" in look.prosthetics:   # a carbon cup under the knee, a steel shin into the shoe
            covered = min(max(reach - 1.0, 0.0), 0.96)
            lower = _limb([(0.0, spec.r_k), (-0.3 * ll, spec.r_c * 0.95), (-ll, spec.r_a)],
                          _cover(ll, [(covered, trouser, 1.04), (max(covered, 0.34), "carbon", 1.05)]))
            lower.merge(sphere(spec.r_k * 1.04, trouser if reach > 1.0 else "carbon", 3, 8))
            lower.merge(cylinder(spec.r_a * 0.55, spec.r_a * 0.55, ll * 0.72, "chrome", 8, "y", (0.0, -ll * 0.64, 0.0)))
        if pads:
            lower.merge(box(spec.r_k * 2.0, spec.r_k * 2.2, spec.r_k * 0.8, pads,
                            center=(0.0, -0.05 * ll, spec.r_k * 1.0)))
        m.add(f"upper_leg_{side}", upper, (s * spec.hip_x, 0.0, 0.0), parent="hips")
        m.add(f"lower_leg_{side}", lower, (0.0, -ul, 0.0), parent=f"upper_leg_{side}")
        foot = _foot(spec, look.skin if look.sandals else look.shoes)
        if look.sole or look.sandals:
            foot.merge(_sole(spec, look.sole or look.sandals))
        if look.sandals:
            for z in (0.3, 0.02):
                k = 1.0 - 0.45 * z / 0.5
                foot.merge(box(spec.foot_w * 1.08, spec.ankle_y * k * 0.95, spec.foot * 0.09, look.sandals,
                               center=(0.0, spec.ankle_y * (k * 0.5 - 1.0) + 0.002, spec.foot * z), top=(0.72, 1.0)))
        m.add(f"foot_{side}", foot, (0.0, -ll, 0.0), parent=f"lower_leg_{side}")

    # ---- skirts and extra pieces
    _dress(m, spec, look)

    # ---- sockets on the body
    asm.add_socket(m, "back", (0.0, (sh_y - chest_y) * 0.4, -spec.chest_d * 0.98), (0.0, 0.0, -1.0),
                   (0.0, 1.0, 0.0), "chest", spec.chest_w, kind="back")
    # a strap across the chest: a guitar, an accordion or a drum hangs here (procibattle.kits.instruments)
    asm.add_socket(m, "front", (0.0, (sh_y - chest_y) * 0.3, spec.chest_d * 0.98), (0.0, 0.0, 1.0),
                   (0.0, 1.0, 0.0), "chest", spec.chest_w, kind="front")
    for side, s in (("l", 1), ("r", -1)):
        asm.add_socket(m, f"hip_{side}", (s * spec.pelvis_w * 1.02, (waist_y - hip_y) * 0.15, 0.0), (s, 0.0, 0.0),
                       (0.0, 1.0, 0.0), "hips", spec.pelvis_d, kind="hip")
    asm.add_socket(m, "base", (0.0, -hip_y, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "hips", spec.shoulder_x * 2)

    # ---- items: the hands' holds follow what they hold; the figure is posed before
    # anything is attached, so a long item can slide up its grip off the ground
    things = []
    for sock, (asset, variant) in carry.items():
        item = registry.get(asset).build(variant, look.seed)
        if spec.item_scale != 1.0:
            item = asm.scaled(item, spec.item_scale)
        things.append((sock, item))
        if sock.startswith("hand_"):
            holds[sock[-1]] = HOLDS.get(item.meta.get("hold"), "ready")
        elif sock == "arm_l":
            holds["l"] = "guard"
    holds.update(held or {})
    m.meta["hold"] = {"l": holds.get("l", "relaxed"), "r": holds.get("r", "relaxed")}
    m.meta["rig"] = {"bones": [{"name": b, "parent": p, "mixamo": f"mixamorig:{mx}", "unity": u}
                               for b, p, mx, u in BONES]}
    m.meta["footprint"] = [round(spec.shoulder_x * 2.6, 3), round(spec.foot * 1.6, 3)]
    m.meta["legs"] = [spec.upper_leg, spec.lower_leg, spec.ankle_y, spec.pelvis_d, spec.chest_d]
    set_pose(m, hold_pose(spec.style, m.meta["hold"]))
    if look.headwear:
        sock = "eyes" if look.headwear in items.EYEWEAR else "head"
        tilt = HAT_TILT.get(look.headwear, 0.0)
        if tilt:  # pushed back about the back of its rim, so the brim clears the eyes
            back = w / 2 * items.DEPTH
            asm.add_socket(m, "head", (0.0, spec.pivot * w + back * math.sin(tilt), back * (math.cos(tilt) - 1.0)),
                           (0.0, math.cos(tilt), -math.sin(tilt)), (0.0, math.sin(tilt), math.cos(tilt)), "head",
                           w / 2, kind="head")
        asm.attach(m, sock, items.headwear(look.headwear, look.seed, size=w), sock, prefix="headwear/")
    if look.eyewear:
        asm.attach(m, "eyes", items.headwear(look.eyewear, look.seed, size=w), "eyes", prefix="eyewear/")
    for sock, item in things:
        kind = asm.sockets(m)[sock].get("kind")
        asm.attach(m, sock, item, kind if kind in asm.sockets(item) else "grip", prefix=f"{sock}/")
        if sock.startswith("hand_"):
            _clear_ground(m, sock, 0.01 * H)
    return m


def _clear_ground(m, sock, gap):
    """Slide a held item up its grip (along the hand's fist axis) until it clears the ground."""
    prefix = sock + "/"
    low = min((apply(m.world_matrix(n), p)[1] for n in m.parts if n.startswith(prefix)
               for tri in m.parts[n].mesh.tris for p in tri[:3]), default=0.0)
    axis = apply(m.world_matrix(sock), (0.0, 0.0, 1.0))[1] - apply(m.world_matrix(sock), (0.0, 0.0, 0.0))[1]
    if low >= gap or axis < 0.3:  # clear already, or the grip does not point up
        return
    lift = (gap - low) / axis
    for n, part in m.parts.items():
        if n.startswith(prefix) and part.parent == sock:
            part.offset = (part.offset[0], part.offset[1], part.offset[2] + lift)


def _ring_at(spec, y):
    """The torso's outline (rx, rz, cz) at height y above the ground."""
    bust = 0.012 * spec.H if spec.body == "curvy" else 0.0
    rows = [(spec.hip_y + (spec.waist_y - spec.hip_y) * 0.3, spec.pelvis_w, spec.pelvis_d, 0.0),
            (spec.waist_y, spec.waist_w, spec.waist_d, 0.0),
            (spec.chest_y, spec.chest_w * 0.95, spec.chest_d * 0.95, 0.0),
            (spec.chest_y + (spec.shoulder_y - spec.chest_y) * 0.7, spec.chest_w, spec.chest_d, bust),
            (spec.shoulder_y + 0.008 * spec.H, spec.shoulder_x * 0.85, spec.chest_d * 0.72, 0.0)]
    y = min(max(y, rows[0][0]), rows[-1][0])
    for a, b in zip(rows, rows[1:]):
        if y <= b[0]:
            t = (y - a[0]) / (b[0] - a[0])
            return tuple(a[i] + (b[i] - a[i]) * t for i in (1, 2, 3))


def _patch(m, spec, y0, y1, half, mat, lift=1.035, centre=0.0, decal=False):
    """A piece of cloth lying on the torso's front from height y0 to y1 (above the ground), `half` metres
    to each side of `centre` (one width all the way, or (at y0, at y1)): on the chest, and on the spine
    below it. decal: the material's whole tile, once."""
    lo, hi = half if isinstance(half, tuple) else (half, half)
    levels = sorted({y0, y1} | {y for y in (spec.waist_y, spec.chest_y, spec.chest_y
                                            + (spec.shoulder_y - spec.chest_y) * 0.7) if y0 < y < y1})
    rows = []
    for y in levels:
        rx, rz, cz = _ring_at(spec, y)
        h = lo + (hi - lo) * (y - y0) / (y1 - y0)
        row = []
        for k in range(5):
            x = centre + h * (k / 2 - 1)
            row.append((x, y, cz + rz * lift * math.sqrt(max(0.05, 1.0 - (x / (rx * lift)) ** 2))))
        rows.append(row)
    for a, b in zip(rows, rows[1:]):
        part, base = (("chest", spec.chest_y) if (a[0][1] + b[0][1]) / 2 >= spec.chest_y else
                      ("spine", spec.waist_y) if (a[0][1] + b[0][1]) / 2 >= spec.waist_y else ("hips", spec.hip_y))
        for k in range(4):
            quad = [a[k], a[k + 1], b[k + 1], b[k]]
            uvs = [((p[0] - centre) / (2 * max(lo, hi)) + 0.5, (y1 - p[1]) / (y1 - y0)) for p in quad]
            m.parts[part].mesh.poly([(p[0], p[1] - base, p[2]) for p in quad], mat, outward=(0.0, quad[0][1] - base,
                                                                                             0.0),
                                    **({"uvs": uvs} if decal else {}))


def _dress(m, spec, look):
    """Skirts and the extra pieces of a look, merged into the body's parts."""
    H = spec.H
    hip_y = spec.hip_y
    waist = spec.waist_y - hip_y  # in hips space
    hip_top = waist * 0.3
    knee = -spec.upper_leg  # in hips space
    to_chest = hip_y - spec.chest_y  # hips space -> chest space
    sh = spec.shoulder_y - spec.chest_y  # the shoulders, in chest space
    top = spec.chest_y + (spec.shoulder_y - spec.chest_y) * 0.7 - spec.chest_y  # the chest's widest ring
    hips, chest = m.parts["hips"].mesh, m.parts["chest"].mesh
    if look.skirt:
        mat = look.skirt_mat
        hem, flare = {"skirt": (knee * 0.7, 1.3), "kilt": (knee * 0.8, 1.2),
                      "dress": (knee * 0.95, 1.4), "long_skirt": (knee - spec.lower_leg * 0.6, 1.45),
                      "gown": (spec.ankle_y * 1.3 - hip_y, 1.7),
                      "robe": (spec.ankle_y * 1.3 - hip_y, 1.75)}[look.skirt]
        hips.merge(loft([_oval(waist, spec.waist_w * 1.07, spec.waist_d * 1.07),
                         _oval(hip_top, spec.pelvis_w * 1.08, spec.pelvis_d * 1.1),
                         _oval(hem, spec.pelvis_w * flare, spec.pelvis_d * flare * 1.1)], mat, caps=(False, True)))
    for piece, mat in look.extras:
        if piece == "belt":
            y = (waist + hip_top) / 2
            rx, rz = (spec.waist_w + spec.pelvis_w) / 2 * 1.1, (spec.waist_d + spec.pelvis_d) / 2 * 1.12
            hips.merge(loft([_oval(y - 0.012 * H, rx, rz), _oval(y + 0.012 * H, rx, rz)], mat))
            hips.merge(box(0.035 * H, 0.03 * H, 0.01 * H, "brass", center=(0.0, y, rz)))
        elif piece == "cape":
            rows = [(sh + 0.01 * H, spec.shoulder_x * 1.1, spec.chest_d * 1.1, 0.0),
                    (0.0, spec.shoulder_x * 1.25, spec.chest_d * 1.25, -0.01 * H),
                    (knee + to_chest, spec.shoulder_x * 1.55, spec.chest_d * 1.6, -0.06 * H)]
            chest.merge(_sheet([_arc(y, rx, rz, math.pi * 0.42, math.pi * 1.58, 8, cz) for y, rx, rz, cz in rows],
                               mat))
        elif piece in ("tabard", "apron"):
            y1 = top if piece == "tabard" else 0.0
            y0 = knee * 0.6 + to_chest
            for z in ((spec.chest_d, -spec.chest_d) if piece == "tabard" else (spec.chest_d,)):
                chest.merge(box(spec.chest_w * 1.3, y1 - y0, 0.006 * H, mat,
                                center=(0.0, (y0 + y1) / 2, z * 1.04)))
        elif piece == "coat":
            rows = [(waist, spec.waist_w * 1.12, spec.waist_d * 1.12), (hip_top, spec.pelvis_w * 1.12,
                                                                        spec.pelvis_d * 1.15),
                    (knee * 0.85, spec.pelvis_w * 1.35, spec.pelvis_d * 1.45)]
            hips.merge(_sheet([_arc(y, rx, rz, 0.3, TAU - 0.3, 10) for y, rx, rz in rows], mat))
        elif piece in ("pauldrons", "shoulder_pads"):
            for side, s in (("l", 1), ("r", -1)):
                arm = m.parts[f"upper_arm_{side}"].mesh
                if piece == "pauldrons":
                    arm.merge(sphere(spec.r_s * 1.7, mat, 3, 8, center=(s * spec.r_s * 0.3, -spec.r_s * 0.6, 0.0),
                                     stretch=(1.0, 0.9, 1.1), hemisphere=True))
                else:
                    arm.merge(box(spec.r_s * 2.4, spec.r_s * 0.7, spec.r_s * 2.6, mat,
                                  center=(s * spec.r_s * 0.3, spec.r_s * 0.75, 0.0), top=(0.8, 0.8)))
        elif piece in ("collar", "scarf"):
            y = sh + 0.015 * H
            r = spec.neck_r * (1.5 if piece == "collar" else 1.8)
            chest.merge(loft([_oval(y - 0.02 * H, r, r), _oval(y + 0.025 * H, r * 0.9, r * 0.9)], mat))
            if piece == "scarf":
                chest.merge(box(0.04 * H, 0.16 * H, 0.012 * H, mat,
                                center=(spec.neck_r * 0.8, y - 0.08 * H, spec.chest_d * 0.95)))
        elif piece == "tie":
            y0, y1 = 0.0, sh - 0.005 * H
            chest.merge(box(0.022 * H, y1 - y0, 0.006 * H, mat, center=(0.0, (y0 + y1) / 2, spec.chest_d * 0.92),
                            top=(0.5, 1.0), shift=(0.0, -spec.chest_d * 0.2)))
        elif piece == "backplate":
            chest.merge(box(spec.chest_w * 1.4, sh * 0.9, 0.03 * H, mat,
                            center=(0.0, sh * 0.4, -spec.chest_d * 0.98)))
        elif piece == "sash":
            band = box(spec.chest_w * 2.3, 0.035 * H, spec.chest_d * 2.15, mat)
            chest.merge(band.transformed(translate(0.0, top * 0.4, 0.0), rot_z(0.65)))
        elif piece == "badge":
            chest.merge(box(0.03 * H, 0.035 * H, 0.006 * H, mat,
                            center=(spec.chest_w * 0.45, top, spec.chest_d * 0.98)))
        elif piece in ("jacket", "hoodie", "puffer"):   # the body and sleeves are its cloth already
            sheets = [(waist, spec.waist_w * 1.1, spec.waist_d * 1.12),
                      (hip_top * 0.9, spec.pelvis_w * 1.09, spec.pelvis_d * 1.12)]
            gap = 0.3 if piece == "jacket" else 0.0
            hips.merge(_sheet([_arc(y, rx, rz, gap, TAU - gap, 12) for y, rx, rz in sheets], mat))
            if piece == "jacket":       # worn open over the shirt
                _patch(m, spec, spec.waist_y - 0.005 * H, spec.shoulder_y + 0.006 * H,
                       (spec.waist_w * 0.3, spec.neck_r * 0.95), look.top)
            elif piece == "hoodie":     # the hood down the back of the neck, a pocket and two cords
                r = spec.neck_r * 2.0
                chest.merge(sphere(r, mat, 4, 10, center=(0.0, sh + 0.004 * H, -spec.chest_d * 0.62),
                                   stretch=(1.15, 0.62, 0.8)))
                chest.merge(loft([_oval(sh - 0.012 * H, spec.neck_r * 1.75, spec.neck_r * 1.7),
                                  _oval(sh + 0.026 * H, spec.neck_r * 1.35, spec.neck_r * 1.35)], mat))
                _patch(m, spec, spec.waist_y + 0.004 * H, spec.waist_y + (spec.chest_y - spec.waist_y) * 0.95,
                       (spec.waist_w * 0.72, spec.waist_w * 0.42), mat, 1.09)
                for s in (-1, 1):
                    _patch(m, spec, spec.chest_y + sh * 0.45, spec.chest_y + sh * 0.98, 0.0035 * H, "cloth_white",
                           1.07, centre=s * spec.neck_r * 0.6)
            else:                       # quilted rolls round the body and the arms
                spine = m.parts["spine"].mesh
                up = spec.chest_y - spec.waist_y
                for part, base, y, step in ((spine, spec.waist_y, up * 0.1, up * 0.8), (chest, spec.chest_y, 0.0,
                                                                                        sh * 0.34),
                                            (chest, spec.chest_y, sh * 0.35, sh * 0.34)):
                    rx, rz, cz = _ring_at(spec, base + y + step / 2)
                    part.merge(loft([_oval(y + step * t, rx * k, rz * k * 1.05, cz) for t, k in
                                     ((0.0, 0.98), (0.25, 1.13), (0.75, 1.13), (1.0, 0.98))], mat))
                for side in ("l", "r"):
                    for bone, length, r0, r1 in (("upper_arm", spec.upper_arm, spec.r_s, spec.r_e),
                                                 ("lower_arm", spec.lower_arm, spec.r_f, spec.r_w * 1.3)):
                        for t in (0.1, 0.5):
                            r = (r0 + (r1 - r0) * t) * 1.32
                            m.parts[f"{bone}_{side}"].mesh.merge(
                                loft([_oval(-length * (t + q), r * k, r * k, sides=8) for q, k in
                                      ((0.0, 0.82), (0.1, 1.0), (0.28, 1.0), (0.38, 0.8))], mat))
        elif piece == "lapels":         # turned back beside the opening of a jacket or coat
            for s in (-1, 1):
                a = (s * spec.waist_w * 0.24, 0.0)
                pts = [a, (s * spec.chest_w * 0.5, sh * 0.62), (s * spec.neck_r * 1.35, sh * 1.0),
                       (s * spec.neck_r * 0.8, sh * 1.0)]
                quad = []
                for x, y in pts:
                    rx, rz, cz = _ring_at(spec, spec.chest_y + y)
                    quad.append((x, y, cz + rz * 1.075 * math.sqrt(max(0.05, 1.0 - (x / (rx * 1.075)) ** 2))))
                chest.poly(quad, mat, outward=(0.0, sh * 0.5, 0.0))
        elif piece == "dungarees":      # the trousers' bib and straps over the shirt
            _patch(m, spec, spec.waist_y - 0.01 * H, spec.chest_y + sh * 0.55, (spec.waist_w * 0.8, spec.chest_w * 0.5),
                   mat, 1.06)
            for s in (-1, 1):
                x = s * spec.chest_w * 0.42
                _patch(m, spec, spec.chest_y + sh * 0.5, spec.shoulder_y + 0.007 * H, 0.011 * H, mat, 1.08, centre=x)
                back = [(x * 0.4 + x * 0.6 * t, y, -rz * 1.07 * math.sqrt(1.0 - (x * 0.7 / rx) ** 2))
                        for t, y, (rx, rz, _) in ((t, sh * t + (1 - t) * 0.02 * H,
                                                   _ring_at(spec, spec.chest_y + sh * t)) for t in (0.0, 0.7, 1.0))]
                chest.merge(items.tube(back + [(x, sh + 0.012 * H, 0.0)], 0.009 * H, mat, 4))
                chest.merge(box(0.02 * H, 0.02 * H, 0.008 * H, "brass",
                                center=(x, sh * 0.5, _ring_at(spec, spec.chest_y + sh * 0.5)[1] * 1.0)))
        elif piece == "trunks":
            hips.merge(loft([_oval(spec.crotch_y - hip_y - 0.004 * H, spec.pelvis_w * 0.66, spec.pelvis_d * 0.93),
                             _oval(hip_top, spec.pelvis_w * 1.05, spec.pelvis_d * 1.06),
                             _oval(waist * 0.8, spec.waist_w * 1.08, spec.waist_d * 1.08)], mat))
            for side in ("l", "r"):
                ul = spec.upper_leg
                m.parts[f"upper_leg_{side}"].mesh.merge(
                    loft([_oval(0.12 * spec.r_h, spec.r_h * 1.09, spec.r_h * 1.09, sides=8),
                          _oval(-0.2 * ul, spec.r_h * 1.07, spec.r_h * 1.07, sides=8)], mat))
        elif piece in ("gauntlets", "boot_cuffs"):      # flared towards the elbow or the knee
            for side in ("l", "r"):
                if piece == "gauntlets":
                    part, ln, r0, r1 = f"lower_arm_{side}", spec.lower_arm, spec.r_f, spec.r_w
                    spans = ((-0.42, 1.55), (-0.5, 1.5), (-1.0, 1.2))
                else:
                    part, ln, r0, r1 = f"lower_leg_{side}", spec.lower_leg, spec.r_c, spec.r_a
                    top_ = -(1.0 - look.boots * 0.92)
                    spans = ((top_ + 0.03, 1.42), (top_ - 0.03, 1.38), (top_ - 0.12, 1.12))
                m.parts[part].mesh.merge(loft([_oval(ln * t, (r0 + (r1 - r0) * -t) * k, (r0 + (r1 - r0) * -t) * k,
                                                     sides=8)
                                               for t, k in spans], mat))
        elif piece == "fins":          # blades out past the toes
            for side in ("l", "r"):
                y, L = -spec.ankle_y + 0.012 * H, spec.foot * 1.25
                blade = box(spec.foot_w * 1.9, 0.012 * H, L, mat, center=(0.0, 0.0, L / 2))
                for x in (-0.85, 0.0, 0.85):
                    blade.merge(box(spec.foot_w * 0.14, 0.02 * H, L * 0.95, mat,
                                    center=(x * spec.foot_w, 0.004 * H, L / 2)))
                at = translate(0.0, y, spec.foot * 0.55)
                m.parts[f"foot_{side}"].mesh.merge(blade.transformed(at))
                m.parts[f"foot_{side}"].mesh.merge(box(spec.foot_w * 1.2, spec.ankle_y * 0.75, spec.foot * 0.55, mat,
                                                       center=(0.0, -spec.ankle_y * 0.55, spec.foot * 0.36),
                                                       top=(0.8, 0.8)))
        elif piece == "utility_belt":
            y = (waist + hip_top) / 2
            rx, rz = (spec.waist_w + spec.pelvis_w) / 2 * 1.1, (spec.waist_d + spec.pelvis_d) / 2 * 1.12
            hips.merge(loft([_oval(y - 0.014 * H, rx, rz), _oval(y + 0.014 * H, rx, rz)], mat))
            for a in (0.0, 0.55, -0.55, 1.1, -1.1, 2.1, -2.1):
                wide = 0.034 * H if a == 0.0 else 0.024 * H
                pouch = box(wide, 0.032 * H, 0.016 * H, "hero_silver" if a == 0.0 else mat)
                hips.merge(pouch.transformed(translate(math.sin(a) * rx * 1.04, y, math.cos(a) * rz * 1.04),
                                             rot_y(math.atan2(math.sin(a) / rx, math.cos(a) / rz))))
        elif piece == "high_collar":    # standing up behind the neck, open at the front
            r = spec.neck_r
            chest.merge(_sheet([_arc(sh - 0.012 * H, r * 2.1, r * 2.0, 0.75, TAU - 0.75, 10),
                                _arc(sh + 0.05 * H, max(r * 2.5, spec.head_w * 0.62),
                                     max(r * 2.3, spec.head_w * 0.68), 0.95, TAU - 0.95, 10, -0.008 * H)], mat))
        elif piece in ("necklace", "lanyard"):
            low = sh * (0.68 if piece == "necklace" else 0.25)
            pts = []
            for k in range(9):
                t = abs(k - 4) / 4
                x = (k - 4) / 4 * spec.neck_r * 1.25
                y = low + (sh * 1.0 - low) * t ** 1.3
                rx, rz, cz = _ring_at(spec, spec.chest_y + y)
                pts.append((x, y, cz + rz * 1.05 * math.sqrt(max(0.05, 1.0 - (x / rx) ** 2))))
            chest.merge(items.tube(pts, 0.0032 * H, mat, 4))
            if piece == "necklace":
                chest.merge(sphere(0.008 * H, mat, 3, 6, center=(0.0, low - 0.004 * H, pts[4][2] + 0.003 * H)))
            else:                       # a plain pass on a strap
                chest.merge(box(0.034 * H, 0.046 * H, 0.004 * H, "paint_white",
                                center=(0.0, low - 0.026 * H, pts[4][2] + 0.004 * H)))
        elif piece == "watch":
            la, r = spec.lower_arm, spec.r_w
            arm = m.parts["lower_arm_l"].mesh
            arm.merge(cylinder(r * 1.25, r * 1.25, 0.012 * H, mat, 8, "y", (0.0, -la * 0.93, 0.0)))
            arm.merge(cylinder(0.009 * H, 0.009 * H, 0.004 * H, "paint_black", 8, "x", (r * 1.3, -la * 0.93, 0.0)))
        # vest, breastplate, bracers and knee_pads are drawn with the body
    if look.emblem:
        printed = look.emblem.startswith("print_")
        h = sh * (0.4 if printed else 0.33)
        mid = spec.chest_y + sh * (0.36 if printed else 0.5)
        _patch(m, spec, mid - h, mid + h, h, look.emblem, 1.05, decal=True)


# --------------------------------------------------------------------------- poses

HOLDS = {"one_hand": "ready", "two_hand": "two_hand", "staff": "upright", "torch": "upright", "lantern": "upright",
         "bow": "upright", "item": "upright", "book": "upright", "orb": "upright", "aim": "aim", "rifle": "rifle",
         "shield": "guard", "cane": "cane", "walker": "walker", "phone": "upright", "bag": "carry_low"}

# (upper arm, lower arm, hand) rotations of the right arm in each hold; the left mirrors them
ARM_POSES = {
    "relaxed": ((0.0, 0.0, 0.0), (-0.15, 0.0, 0.0), (0.0, 0.0, 0.0)),
    "ready": ((-0.15, 0.0, -0.1), (-0.55, 0.0, 0.0), (0.0, 0.0, 0.0)),
    "two_hand": ((-0.3, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
    "upright": ((-0.25, 0.0, 0.0), (-1.25, 0.0, 0.0), (0.0, 0.0, 0.0)),
    "aim": ((-0.5, 0.0, 0.0), (-0.5, 0.0, 0.0), (0.0, 0.0, 0.0)),  # a gun points along the fingers
    "rifle": ((-0.4, 0.0, -0.1), (-1.15, 0.0, 0.0), (0.0, 0.0, 0.0)),
    "guard": ((-0.35, 0.0, -0.05), (-1.5, 1.2, 0.0), (0.0, 0.0, 0.0)),
    "cane": ((-0.25, 0.0, -0.06), (-0.5, 0.0, 0.0), (-0.82, 0.0, 0.0)),    # its tip on the ground beside the foot
    "walker": ((-0.55, 0.0, 0.0), (-0.75, 0.0, 0.0), (-0.27, 0.0, 0.0)),   # a frame in front, both hands on it
    "carry_low": ((0.0, 0.0, -0.05), (-0.1, 0.0, 0.0), (-1.47, 0.0, 0.0)),  # a bag hanging from the fingers
    "reach": ((-1.35, 0.0, 0.12), (-0.15, 0.0, 0.0), (0.2, 0.0, 0.0)),  # both arms out in front (the undead)
}
SPREAD = {"realistic": 0.1, "stylized": 0.14, "chibi": 0.3}  # the rest pose's arms, away from the body


def _mirror(r):
    return (r[0], -r[1], -r[2])


def _plus(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def hold_pose(style, holds):
    """Bone rotations for holds {"l": name, "r": name} (ARM_POSES names)."""
    rots = {}
    for side in ("l", "r"):
        upper, lower, hand = ARM_POSES[holds.get(side, "relaxed")]
        upper = _plus(upper, (0.0, 0.0, -SPREAD[style]))
        if side == "l":
            upper, lower, hand = _mirror(upper), _mirror(lower), _mirror(hand)
        rots[f"upper_arm_{side}"], rots[f"lower_arm_{side}"], rots[f"hand_{side}"] = upper, lower, hand
    return rots


def set_pose(m, rots, dy=0.0, dz=0.0, hips_rot=None):
    """Set every bone's rotation (missing bones go straight) and the hips' place:
    dy, dz from where they stand at rest."""
    stoop = m.meta.get("stoop", 0.0)
    if stoop and abs(rots.get("hips", (0.0, 0.0, 0.0))[0]) < 0.8:   # a bent back, the head still up
        rots = dict(rots)
        for bone, k in (("spine", 0.55), ("chest", 0.45), ("neck", -0.8), ("upper_arm_l", -0.9), ("upper_arm_r", -0.9)):
            rots[bone] = _plus(rots.get(bone, (0.0, 0.0, 0.0)), (stoop * k, 0.0, 0.0))
    for bone, _, _, _ in BONES:
        m.parts[bone].rot = tuple(rots.get(bone, (0.0, 0.0, 0.0)))
    legs = m.meta["legs"]
    m.parts["hips"].offset = (0.0, legs[0] + legs[1] + legs[2] + dy, dz)
    return m


def _stand(m, rots):
    """How far the hips drop so the lower foot stays on the ground."""
    ul, ll = m.meta["legs"][:2]
    reach = 0.0
    for side in ("l", "r"):
        u = rots.get(f"upper_leg_{side}", (0.0, 0.0, 0.0))[0]
        k = rots.get(f"lower_leg_{side}", (0.0, 0.0, 0.0))[0]
        reach = max(reach, ul * math.cos(u) + ll * math.cos(u + k))
    return reach - ul - ll


def _frame(m, rots, dy=0.0, dz=0.0):
    """A posed copy of m sharing its meshes."""
    f = Model(m.name, m.meta)
    for name, part in m.parts.items():
        f.parts[name] = copy.copy(part)
    return set_pose(f, rots, dy, dz)


# --------------------------------------------------------------------------- clips

def _ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def _keyed(keys, t):
    """Interpolate keyed poses [(time, {bone: (rx, ry, rz)}, dy)] at t."""
    for (t0, a, y0), (t1, b, y1) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            e = _ease((t - t0) / (t1 - t0))
            out = {}
            for bone in set(a) | set(b):
                p, q = a.get(bone, (0.0, 0.0, 0.0)), b.get(bone, (0.0, 0.0, 0.0))
                out[bone] = tuple(p[i] + (q[i] - p[i]) * e for i in range(3))
            return out, y0 + (y1 - y0) * e
    return dict(keys[-1][1]), keys[-1][2]


def _gait(t, swing, knee, arm, elbow, lean, holds):
    """One step cycle at phase t: leg swing, knee bend, arm swing (held arms barely move)."""
    a, c = math.sin(TAU * t), math.cos(TAU * t)
    d = {"upper_leg_l": (-swing * a, 0.0, 0.0), "upper_leg_r": (swing * a, 0.0, 0.0),
         "lower_leg_l": (knee * max(0.0, c) + 0.1, 0.0, 0.0), "lower_leg_r": (knee * max(0.0, -c) + 0.1, 0.0, 0.0),
         "spine": (lean, 0.06 * a, 0.0), "chest": (0.0, 0.04 * a, 0.0)}
    for side in ("l", "r"):
        leg = d[f"upper_leg_{side}"][0] + d[f"lower_leg_{side}"][0]
        d[f"foot_{side}"] = (-leg, 0.0, 0.0)
        free = holds.get(side, "relaxed") == "relaxed"
        k = -1.0 if side == "l" else 1.0
        d[f"upper_arm_{side}"] = (k * a * (arm if free else arm * 0.25), 0.0, 0.0)
        if free:
            d[f"lower_arm_{side}"] = (-elbow, 0.0, 0.0)
    return d


def _swing_keys(holds):
    """An attack for the right hand's hold."""
    r = holds.get("r", "relaxed")
    if r in ("aim", "rifle"):
        up = {"upper_arm_r": (-1.0, 0.0, 0.0), "lower_arm_r": (0.5, 0.0, 0.0)}  # the arm straight out
        if r == "rifle":
            up = {"upper_arm_r": (-1.0, 0.0, 0.1), "lower_arm_r": (1.0, 0.0, 0.0),
                  "upper_arm_l": (-1.2, 0.0, -0.35), "lower_arm_l": (-0.3, 0.0, 0.0)}
        kick = dict(up, hand_r=(-0.3, 0.0, 0.0), upper_arm_r=_plus(up["upper_arm_r"], (-0.1, 0.0, 0.0)))
        return [(0.0, {}, 0.0), (0.3, up, 0.0), (0.5, up, 0.0), (0.58, kick, 0.0), (0.75, up, 0.0), (1.0, {}, 0.0)]
    if r == "upright":  # cast: lift and thrust, the free hand too
        lift = {"upper_arm_r": (-0.9, 0.0, 0.0), "lower_arm_r": (0.4, 0.0, 0.0), "upper_arm_l": (-1.0, 0.0, 0.2),
                "lower_arm_l": (-0.4, 0.0, 0.0), "spine": (-0.08, 0.0, 0.0)}
        thrust = {"upper_arm_r": (-1.2, 0.0, 0.0), "lower_arm_r": (0.9, 0.0, 0.0), "upper_arm_l": (-1.4, 0.0, -0.1),
                  "lower_arm_l": (0.1, 0.0, 0.0), "spine": (0.12, 0.0, 0.0)}
        return [(0.0, {}, 0.0), (0.4, lift, 0.0), (0.6, thrust, 0.0), (0.75, thrust, 0.0), (1.0, {}, 0.0)]
    # a swing from over the shoulder (two-handed: both arms)
    wind = {"upper_arm_r": (-1.6, 0.0, -0.3), "lower_arm_r": (-0.8, 0.0, 0.0), "spine": (-0.05, -0.3, 0.0)}
    hit = {"upper_arm_r": (-0.3, 0.0, 0.1), "lower_arm_r": (0.4, 0.0, 0.0), "spine": (0.12, 0.35, 0.0)}
    if r == "two_hand":
        wind.update(upper_arm_l=(-1.6, 0.0, -0.5), lower_arm_l=(-0.8, 0.0, 0.0))
        hit.update(upper_arm_l=(-0.6, 0.0, -0.4), lower_arm_l=(-0.2, 0.0, 0.0))
    return [(0.0, {}, 0.0), (0.4, wind, 0.0), (0.6, hit, -0.01), (0.75, hit, -0.01), (1.0, {}, 0.0)]


def _clip_frames(kind, m, holds):
    """[(delta rotations, dy, dz)] for one clip, its fps and whether it loops."""
    H = m.meta["height"]
    out = []
    if kind == "idle":
        for i in range(12):
            a = math.sin(TAU * i / 12)
            out.append(({"chest": (0.015 * a, 0.0, 0.0), "head": (-0.015 * a, 0.03 * a, 0.0),
                         "upper_arm_l": (0.0, 0.0, 0.02 * a), "upper_arm_r": (0.0, 0.0, -0.02 * a)}, 0.0, 0.0))
        return out, 12, True
    if kind in ("walk", "run"):
        n = 12 if kind == "walk" else 8
        args = (0.42, 0.75, 0.38, 0.25, 0.04) if kind == "walk" else (0.8, 1.4, 0.7, 1.2, 0.2)
        if m.meta.get("age") == "elder":        # short, careful steps; a run is a hurried walk
            args = (0.25, 0.42, 0.22, 0.3, 0.02) if kind == "walk" else (0.45, 0.85, 0.42, 0.8, 0.08)
        for i in range(n):
            d = _gait(i / n, *args, holds)
            bob = 0.02 * H * abs(math.sin(TAU * i / n)) if kind == "run" else 0.0
            out.append((d, _stand(m, d) + bob, 0.0))
        return out, 12, True
    if kind == "sneak":            # a walk bent low, on quiet feet (stands still as "crouch")
        low = dict(_legs(-0.95, 1.45, -0.95, 1.45), spine=(0.42, 0.0, 0.0), head=(-0.34, 0.0, 0.0))
        for i in range(14):
            d = _gait(i / 14, 0.42, 0.5, 0.22, 0.45, 0.0, holds)
            d = {b: _plus(low.get(b, (0.0, 0.0, 0.0)), d.get(b, (0.0, 0.0, 0.0))) for b in sorted(set(low) | set(d))}
            out.append((d, _stand(m, d), 0.0))
        return out, 12, True
    if kind in ("attack", "cast", "work"):
        keys = _swing_keys(holds if kind != "cast" else dict(holds, r="upright"))
        for i in range(10):
            d, dy = _keyed(keys, i / 9)
            out.append((d, dy * H, 0.0))
        return out, 12, kind == "work"
    if kind == "hit":
        keys = [(0.0, {}, 0.0), (0.25, {"spine": (-0.25, 0.1, 0.0), "head": (-0.25, 0.0, 0.0),
                                        "upper_arm_l": (0.0, 0.0, 0.25), "upper_arm_r": (0.0, 0.0, -0.25)}, -0.02),
                (1.0, {}, 0.0)]
        for i in range(6):
            d, dy = _keyed(keys, i / 5)
            out.append((d, dy * H, -0.03 * H * math.sin(math.pi * i / 5)))
        return out, 12, False
    if kind == "die":
        ul, ll, ankle, pelvis_d, chest_d = m.meta["legs"]
        lie = max(pelvis_d, chest_d) * 1.05 - (ul + ll + ankle)
        for i in range(12):
            t = i / 11
            fall = _ease(t / 0.8)
            buckle = math.sin(math.pi * min(t / 0.8, 1.0))
            d = {"hips": (-math.pi / 2 * fall, 0.0, 0.0), "spine": (-0.1 * fall, 0.0, 0.0),
                 "head": (0.35 * fall, 0.0, 0.0),
                 "upper_leg_l": (-0.5 * buckle, 0.0, 0.05), "upper_leg_r": (-0.4 * buckle, 0.0, -0.05),
                 "lower_leg_l": (1.0 * buckle + 0.1, 0.0, 0.0), "lower_leg_r": (0.8 * buckle + 0.1, 0.0, 0.0),
                 "upper_arm_l": (-0.4 * fall, 0.0, 0.9 * fall), "upper_arm_r": (-0.4 * fall, 0.0, -0.9 * fall)}
            out.append((d, _stand(m, d) * (1 - fall) + lie * fall,
                        -0.15 * H * fall))
        return out, 12, False
    if kind == "wave":
        for i in range(12):
            a = math.sin(TAU * i / 12)
            out.append(({"upper_arm_r": (-0.2, 0.0, -2.5), "lower_arm_r": (0.0, 0.0, -0.5 + 0.45 * a),
                         "head": (0.0, -0.1, 0.0)}, 0.0, 0.0))
        return out, 12, True
    if kind in WORK_CLIPS or kind in SEATED_CLIPS:
        return _work_frames(kind, m, holds)
    if kind in PLATFORM_CLIPS:
        return _platform_frames(kind, m)
    if kind in MOVE_CLIPS:
        return _move_frames(kind, m)
    if kind in SPORT_CLIPS:
        return _sport_frames(kind, m)
    if kind in PLAY_CLIPS:
        return _play_frames(kind, m)
    if kind in PEOPLE_CLIPS:
        return _people_frames(kind, m, holds)
    if kind in HERO_CLIPS:
        return _hero_frames(kind, m)
    if kind in BRAWL_CLIPS:
        return _brawl_frames(kind, m)
    raise ValueError(f"unknown clip {kind!r}: use one of {CLIPS}")


# --------------------------------------------------------------------------- moving through water and up walls

def _part_top(m, rots, dy, parts):
    """The highest point of the named parts with the figure posed (hips dy from rest)."""
    f = _frame(m, rots, dy)
    top = -math.inf
    for n in parts:
        mat = f.world_matrix(n)
        for tri in f.parts[n].mesh.tris:
            for p in tri[:3]:
                top = max(top, apply(mat, p)[1])
    return top


def _hip_y(m):
    return sum(m.meta["legs"][:3])


def _hang_pose(a=0.0, legs=0.0):
    """Hanging by both hands from a ledge overhead: arms straight up, legs dangling."""
    return dict(_legs(-0.1 - 0.1 * legs, 0.15 + 0.15 * legs, -0.05 + 0.1 * legs, 0.1, foot=False),
                upper_arm_l=(-2.95, 0.0, 0.25 + a), lower_arm_l=(-0.15, 0.0, 0.0),
                upper_arm_r=(-2.95, 0.0, -0.25 + a), lower_arm_r=(-0.15, 0.0, 0.0),
                foot_l=(0.35, 0.0, 0.0), foot_r=(0.35, 0.0, 0.0), head=(-0.15, 0.0, 0.0))


def _ladder_pose(a):
    """On a ladder at phase a (-1..1): opposite hand and foot high, the body close to the rungs."""
    hi, lo = -2.45, -1.85
    lift = 0.5 + 0.5 * a
    return dict(_legs(-0.35 - 0.75 * lift, 0.45 + 0.9 * lift, -0.35 - 0.75 * (1 - lift), 0.45 + 0.9 * (1 - lift)),
                upper_arm_l=(lo + (hi - lo) * (1 - lift), 0.0, 0.18), lower_arm_l=(-0.55 - 0.3 * lift, 0.0, 0.0),
                upper_arm_r=(lo + (hi - lo) * lift, 0.0, -0.18), lower_arm_r=(-0.55 - 0.3 * (1 - lift), 0.0, 0.0),
                hand_l=(0.4, 0.0, 0.0), hand_r=(0.4, 0.0, 0.0), spine=(0.06, 0.0, 0.0), head=(-0.2, 0.0, 0.0))


def _move_frames(kind, m):
    """Swimming, diving, ladders, climbing, ropes and ledges: [(rotations, dy, dz)], fps, loop.

    In the water the origin is the surface: swim and tread float at it, swim_under has the hips
    on the origin (put it anywhere under water). On ladders, walls and ropes the figure faces +Z
    at what it climbs and stays in place (move it at the clip's speed). hang and shimmy hang the
    hands' grip on the origin: put it on the ledge's edge; mantle starts there and ends standing
    on the ledge (its top at y = 0), a little way in along +Z."""
    H = m.meta["height"]
    hip = _hip_y(m)
    P = proportions(m.meta["style"], m.meta.get("age", "adult"))
    out = []
    if kind == "swim":  # front crawl at the surface: arms windmill, a flutter kick, a roll to breathe
        for i in range(12):
            t = i / 12
            a = TAU * t
            roll = 0.22 * math.sin(a)
            d = {"hips": (math.pi / 2 - 0.08, 0.0, roll), "spine": (0.0, 0.0, 0.0),
                 "head": (-0.35, 0.35 * max(0.0, math.sin(a)) ** 2, 0.0),
                 "upper_arm_l": (-a, 0.0, 0.12), "lower_arm_l": (-0.25 - 0.35 * max(0.0, math.sin(a)), 0.0, 0.0),
                 "upper_arm_r": (-a - math.pi, 0.0, -0.12),
                 "lower_arm_r": (-0.25 - 0.35 * max(0.0, -math.sin(a)), 0.0, 0.0)}
            k = 0.28 * math.sin(2 * a)
            d.update(_legs(k, 0.15 + 0.15 * max(0.0, k), -k, 0.15 + 0.15 * max(0.0, -k), foot=False))
            d["foot_l"], d["foot_r"] = (0.9, 0.0, 0.0), (0.9, 0.0, 0.0)
            out.append((d, -0.03 * H - hip, -0.1 * H))
        return out, 12, True
    if kind == "tread":  # upright, head out of the water, hands sculling, legs cycling
        shoulders = (P["shoulder_y"] - P["hip_y"]) * H
        for i in range(12):
            a = math.sin(TAU * i / 12)
            c = math.cos(TAU * i / 12)
            d = dict(_legs(-0.75 - 0.35 * a, 1.0 + 0.4 * a, -0.75 + 0.35 * a, 1.0 - 0.4 * a, foot=False),
                     upper_arm_l=(-0.55, 0.35 * c, 0.95 + 0.2 * a), lower_arm_l=(-0.5, 0.0, 0.0),
                     upper_arm_r=(-0.55, -0.35 * c, -0.95 - 0.2 * a), lower_arm_r=(-0.5, 0.0, 0.0),
                     hand_l=(0.0, 0.0, 0.3 * c), hand_r=(0.0, 0.0, -0.3 * c),
                     spine=(0.08, 0.0, 0.0), head=(-0.12, 0.0, 0.0))
            d["foot_l"], d["foot_r"] = (0.6, 0.0, 0.0), (0.6, 0.0, 0.0)
            out.append((d, -shoulders - 0.04 * H - hip + 0.015 * H * a, 0.0))
        return out, 10, True
    if kind == "swim_under":  # breaststroke under water: glide, pull out and round, frog kick
        glide = dict(_legs(0.0, 0.05, 0.0, 0.05, foot=False), upper_arm_l=(-3.05, 0.0, 0.08),
                     upper_arm_r=(-3.05, 0.0, -0.08), foot_l=(1.0, 0.0, 0.0), foot_r=(1.0, 0.0, 0.0),
                     head=(-0.25, 0.0, 0.0))
        pull = dict(_legs(-0.15, 0.3, -0.15, 0.3, foot=False), upper_arm_l=(-2.3, 0.0, 0.95),
                    lower_arm_l=(-0.4, 0.0, 0.0), upper_arm_r=(-2.3, 0.0, -0.95), lower_arm_r=(-0.4, 0.0, 0.0),
                    foot_l=(0.9, 0.0, 0.0), foot_r=(0.9, 0.0, 0.0), head=(-0.5, 0.0, 0.0))
        tuck = dict(upper_leg_l=(-0.9, 0.0, 0.45), lower_leg_l=(2.0, 0.0, 0.0), upper_leg_r=(-0.9, 0.0, -0.45),
                    lower_leg_r=(2.0, 0.0, 0.0), foot_l=(-0.4, 0.0, 0.0), foot_r=(-0.4, 0.0, 0.0),
                    upper_arm_l=(-1.2, 0.0, 0.4), lower_arm_l=(-1.7, 0.0, 0.0), upper_arm_r=(-1.2, 0.0, -0.4),
                    lower_arm_r=(-1.7, 0.0, 0.0), head=(-0.55, 0.0, 0.0))
        keys = [(0.0, glide, 0.0), (0.3, glide, 0.0), (0.55, pull, 0.0), (0.75, tuck, 0.0), (1.0, glide, 0.0)]
        for i in range(12):
            d, _ = _keyed(keys, i / 12)
            d["hips"] = (math.pi / 2, 0.0, 0.0)
            out.append((d, -hip, -0.1 * H))
        return out, 10, True
    if kind == "dive":  # from the edge: crouch with the arms up, spring, and in head first (the edge at y = 0)
        crouch = dict(_legs(-0.75, 1.3, -0.75, 1.3), spine=(0.55, 0.0, 0.0), head=(-0.3, 0.0, 0.0),
                      upper_arm_l=(-2.4, 0.0, 0.1), upper_arm_r=(-2.4, 0.0, -0.1))
        spring = dict(_legs(0.05, 0.05, 0.05, 0.05, foot=False), foot_l=(0.9, 0.0, 0.0), foot_r=(0.9, 0.0, 0.0),
                      upper_arm_l=(-3.0, 0.0, 0.08), upper_arm_r=(-3.0, 0.0, -0.08), head=(0.15, 0.0, 0.0),
                      hips=(0.55, 0.0, 0.0))
        enter = dict(spring, hips=(2.35, 0.0, 0.0), head=(0.05, 0.0, 0.0))
        down = dict(enter, hips=(2.75, 0.0, 0.0))
        keys = [(0.0, {}, (0.0, 0.0)), (0.3, crouch, (_stand(m, crouch), 0.0)), (0.5, spring, (0.1 * H, 0.25 * H)),
                (0.8, enter, (-0.35 * H, 0.85 * H)), (1.0, down, (-1.1 * H, 1.1 * H))]
        for i in range(12):
            t = i / 11
            for (t0, a, (y0, z0)), (t1, b, (y1, z1)) in zip(keys, keys[1:]):
                if t0 <= t <= t1:
                    e = _ease((t - t0) / (t1 - t0))
                    d = {bone: tuple(a.get(bone, (0.0,) * 3)[j] + (b.get(bone, (0.0,) * 3)[j]
                                                                    - a.get(bone, (0.0,) * 3)[j]) * e
                                     for j in range(3)) for bone in set(a) | set(b)}
                    out.append((d, y0 + (y1 - y0) * e, z0 + (z1 - z0) * e))
                    break
        return out, 14, False
    if kind in ("ladder_up", "ladder_down", "ladder_idle"):
        if kind == "ladder_idle":  # holding on, breathing, looking about
            return [(dict(_ladder_pose(0.0), head=(-0.2, 0.25 * math.sin(TAU * i / 8), 0.0),
                          chest=(0.02 * math.sin(TAU * i / 8), 0.0, 0.0)), 0.0, 0.0) for i in range(8)], 6, True
        frames = [(_ladder_pose(math.sin(TAU * i / 8)), 0.0, 0.0) for i in range(8)]
        return (frames if kind == "ladder_up" else frames[::-1]), 8, True
    if kind == "climb_wall":  # free climbing: limbs spread wide, one reach at a time
        for i in range(12):
            t = i / 12
            a, c = math.sin(TAU * t), math.cos(TAU * t)
            lift = 0.5 + 0.5 * a
            d = {"upper_leg_l": (-0.5 - 0.7 * lift, 0.0, 0.5), "lower_leg_l": (0.7 + 0.9 * lift, 0.0, 0.0),
                 "upper_leg_r": (-0.5 - 0.7 * (1 - lift), 0.0, -0.5), "lower_leg_r": (0.7 + 0.9 * (1 - lift), 0.0, 0.0),
                 "foot_l": (0.3, 0.0, 0.0), "foot_r": (0.3, 0.0, 0.0),
                 "upper_arm_l": (-2.0 - 0.5 * (1 - lift), 0.0, 0.55),
                 "lower_arm_l": (-0.7 + 0.4 * (1 - lift), 0.0, 0.0),
                 "upper_arm_r": (-2.0 - 0.5 * lift, 0.0, -0.55), "lower_arm_r": (-0.7 + 0.4 * lift, 0.0, 0.0),
                 "hand_l": (0.5, 0.0, 0.0), "hand_r": (0.5, 0.0, 0.0),
                 "spine": (0.05, 0.0, 0.06 * c), "head": (-0.35, 0.15 * c, 0.0)}
            out.append((d, 0.0, 0.0))
        return out, 8, True
    if kind == "rope":  # hand over hand up a rope in front of the face, the feet clamping it
        for i in range(8):
            a = math.sin(TAU * i / 8)
            lift = 0.5 + 0.5 * a
            d = {"upper_arm_l": (-2.25 - 0.55 * lift, 0.0, -0.32), "lower_arm_l": (-0.9 + 0.5 * lift, 0.0, 0.0),
                 "upper_arm_r": (-2.25 - 0.55 * (1 - lift), 0.0, 0.32), "lower_arm_r": (-0.4 - 0.5 * lift, 0.0, 0.0),
                 "hand_l": (0.3, 0.0, 0.0), "hand_r": (0.3, 0.0, 0.0), "head": (-0.25, 0.0, 0.0)}
            d.update(_legs(-0.85 - 0.2 * a, 1.25 + 0.2 * a, -0.85 - 0.2 * a, 1.25 + 0.2 * a, foot=False))
            d["upper_leg_l"], d["upper_leg_r"] = (d["upper_leg_l"][0], 0.0, -0.12), (d["upper_leg_r"][0], 0.0, 0.12)
            d["foot_l"], d["foot_r"] = (0.5, 0.0, 0.0), (0.5, 0.0, 0.0)
            out.append((d, 0.0, 0.0))
        return out, 8, True
    if kind in ("hang", "shimmy"):
        top = _part_top(m, _hang_pose(), 0.0, ("hand_l", "hand_r"))
        n = 12 if kind == "hang" else 8
        for i in range(n):
            a = math.sin(TAU * i / n)
            if kind == "hang":  # still, the legs swinging a little
                d = _hang_pose(0.0, a)
                d["hips"] = (0.05 * a, 0.0, 0.0)
            else:  # sideways along the ledge to +X: the hands part and close, the hips swing after them
                d = _hang_pose(0.0, 0.3 * a)
                d["upper_arm_l"] = (-2.95, 0.0, 0.25 + 0.3 * max(0.0, a))
                d["upper_arm_r"] = (-2.95, 0.0, -0.25 - 0.3 * max(0.0, -a))
                d["hips"] = (0.0, 0.0, 0.08 * a)
            out.append((d, -top, 0.0))
        return out, 8, True
    if kind == "mantle":  # from hanging to standing on the ledge: pull up, press over, knee up, stand
        top = _part_top(m, _hang_pose(), 0.0, ("hand_l", "hand_r"))
        hang = _hang_pose()
        pull = dict(_legs(-0.35, 0.6, -0.2, 0.35, foot=False), upper_arm_l=(-1.0, 0.0, 0.5),
                    lower_arm_l=(-2.3, 0.0, 0.0), upper_arm_r=(-1.0, 0.0, -0.5), lower_arm_r=(-2.3, 0.0, 0.0),
                    spine=(0.2, 0.0, 0.0), head=(-0.3, 0.0, 0.0))
        press = dict(_legs(-1.5, 1.9, 0.2, 0.3, foot=False), upper_arm_l=(0.2, 0.0, 0.3), lower_arm_l=(0.0, 0.0, 0.0),
                     upper_arm_r=(0.2, 0.0, -0.3), lower_arm_r=(0.0, 0.0, 0.0), spine=(0.6, 0.0, 0.0),
                     head=(-0.4, 0.0, 0.0))
        crouch = dict(_legs(-1.1, 1.7, -1.1, 1.7), spine=(0.4, 0.0, 0.0), head=(-0.2, 0.0, 0.0),
                      upper_arm_l=(-0.4, 0.0, 0.2), upper_arm_r=(-0.4, 0.0, -0.2))
        keys = [(0.0, hang, (-top, -0.12 * H)), (0.35, pull, (-top + 0.42 * H, -0.08 * H)),
                (0.6, press, (-hip + 0.32 * H, 0.08 * H)), (0.8, crouch, (_stand(m, crouch), 0.22 * H)),
                (1.0, {}, (0.0, 0.3 * H))]
        for i in range(14):
            t = i / 13
            for (t0, a, (y0, z0)), (t1, b, (y1, z1)) in zip(keys, keys[1:]):
                if t0 <= t <= t1:
                    e = _ease((t - t0) / (t1 - t0))
                    d = {bone: tuple(a.get(bone, (0.0,) * 3)[j] + (b.get(bone, (0.0,) * 3)[j]
                                                                    - a.get(bone, (0.0,) * 3)[j]) * e
                                     for j in range(3)) for bone in set(a) | set(b)}
                    out.append((d, y0 + (y1 - y0) * e, z0 + (z1 - z0) * e))
                    break
        return out, 12, False
    raise ValueError(f"unknown clip {kind!r}")


# --------------------------------------------------------------------------- work clips (procibattle.work)

_KNEEL = {"upper_leg_l": (-1.35, 0.0, 0.05), "lower_leg_l": (1.35, 0.0, 0.0), "foot_l": (0.0, 0.0, 0.0),
          "upper_leg_r": (0.05, 0.0, -0.05), "lower_leg_r": (1.5, 0.0, 0.0), "foot_r": (0.6, 0.0, 0.0)}
_CROUCH = {"upper_leg_l": (-1.25, 0.0, 0.15), "lower_leg_l": (2.0, 0.0, 0.0), "foot_l": (-0.75, 0.0, 0.0),
           "upper_leg_r": (-1.25, 0.0, -0.15), "lower_leg_r": (2.0, 0.0, 0.0), "foot_r": (-0.75, 0.0, 0.0)}


def _both(upper, lower, spread=0.15):
    """Both arms alike: upper and lower arm rotations (x), the arms spread by spread."""
    return {"upper_arm_r": (upper, 0.0, -spread), "lower_arm_r": (lower, 0.0, 0.0),
            "upper_arm_l": (upper, 0.0, spread), "lower_arm_l": (lower, 0.0, 0.0)}


def _legs(ul, ll, ur, lr, foot=True):
    """Both legs: thigh (x, negative forward) and knee bend for left and right, the feet kept level."""
    d = {"upper_leg_l": (ul, 0.0, 0.04), "lower_leg_l": (ll, 0.0, 0.0),
         "upper_leg_r": (ur, 0.0, -0.04), "lower_leg_r": (lr, 0.0, 0.0)}
    if foot:
        d["foot_l"], d["foot_r"] = (-(ul + ll), 0.0, 0.0), (-(ur + lr), 0.0, 0.0)
    return d


def _platform_frames(kind, m):
    """A side-scroller's moves: jump (crouch, spring, tuck: in the air the feet lift off the ground
    line), fall (arms up and out), climb (a ladder, hand over hand) and crouch."""
    H = m.meta["height"]
    out = []
    if kind == "jump":
        crouch = dict(_legs(-0.6, 1.1, -0.6, 1.1), spine=(0.25, 0.0, 0.0), upper_arm_l=(0.5, 0.0, 0.1),
                      upper_arm_r=(0.5, 0.0, -0.1))
        spring = dict(_legs(0.1, 0.05, 0.25, 0.1), spine=(-0.1, 0.0, 0.0), upper_arm_l=(-1.3, 0.0, 0.2),
                      upper_arm_r=(-1.3, 0.0, -0.2))
        tuck = dict(_legs(-1.1, 1.3, -0.4, 0.9), spine=(0.12, 0.0, 0.0), upper_arm_l=(-1.5, 0.0, 0.35),
                    lower_arm_l=(-0.5, 0.0, 0.0), upper_arm_r=(-1.5, 0.0, -0.35), lower_arm_r=(-0.5, 0.0, 0.0))
        out.append((crouch, _stand(m, crouch), 0.0))
        out.append((spring, 0.02 * H, 0.0))
        out.append((tuck, 0.04 * H, 0.0))
        out.append((tuck, 0.04 * H, 0.0))
        return out, 12, False
    if kind == "fall":
        for i in range(2):
            w = 0.12 if i else -0.12
            out.append((dict(_legs(-0.35, 0.45, 0.25, 0.3), upper_arm_l=(-0.3, 0.0, 1.5 + w),
                             lower_arm_l=(0.0, 0.0, 0.3), upper_arm_r=(-0.3, 0.0, -1.5 - w),
                             lower_arm_r=(0.0, 0.0, -0.3), head=(-0.15, 0.0, 0.0)), 0.0, 0.0))
        return out, 6, True
    if kind == "climb":
        for i in range(4):
            a = math.sin(TAU * i / 4 + 0.7)
            hi, lo = -2.7, -1.7
            out.append((dict(_legs(-0.55 - 0.4 * a, 0.8 + 0.4 * a, -0.55 + 0.4 * a, 0.8 - 0.4 * a),
                             upper_arm_l=(lo + (hi - lo) * (0.5 + 0.5 * a), 0.0, 0.1), lower_arm_l=(-0.5, 0.0, 0.0),
                             upper_arm_r=(lo + (hi - lo) * (0.5 - 0.5 * a), 0.0, -0.1), lower_arm_r=(-0.5, 0.0, 0.0),
                             spine=(0.1, 0.0, 0.0)), 0.0, 0.0))
        return out, 8, True
    if kind == "crouch":
        d = dict(_legs(-1.2, 1.9, -1.2, 1.9), spine=(0.35, 0.0, 0.0), head=(-0.3, 0.0, 0.0))
        out.append((d, _stand(m, d), 0.0))
        return out, 1, True
    raise ValueError(f"unknown clip {kind!r}")


def _work_frames(kind, m, holds):
    """[(delta rotations, dy, dz)], fps, loop for a work clip (all loop: a worker keeps at it)."""
    H = m.meta["height"]
    out = []
    if kind in ("mine", "hoe"):     # an overhead two-handed chop down to the ground (a hoe's is lower)
        big = kind == "mine"
        wind = dict(_both(-2.3 if big else -1.3, -0.5 if big else -0.3), spine=(-0.12, 0.0, 0.0))
        hit = dict(_both(-0.45 if big else -0.1, -0.05), spine=(0.5 if big else 0.35, 0.0, 0.0),
                   upper_leg_l=(-0.25, 0.0, 0.0), lower_leg_l=(0.4, 0.0, 0.0), foot_l=(-0.15, 0.0, 0.0),
                   upper_leg_r=(-0.25, 0.0, 0.0), lower_leg_r=(0.4, 0.0, 0.0), foot_r=(-0.15, 0.0, 0.0))
        keys = [(0.0, {}, 0.0), (0.45, wind, 0.0), (0.62, hit, -0.02), (0.78, hit, -0.02), (1.0, {}, 0.0)]
        for i in range(12):
            d, dy = _keyed(keys, i / 12)
            out.append((d, _stand(m, d) + dy * H, 0.0))
        return out, 12 if big else 14, True
    if kind == "hammer":           # a smith's short blows: the hammer hand up and down, tongs held still
        up = {"upper_arm_r": (-1.4, 0.0, -0.15), "lower_arm_r": (-1.1, 0.0, 0.0), "spine": (0.08, 0.0, 0.0),
              "upper_arm_l": (-0.7, 0.0, 0.2), "lower_arm_l": (-0.9, 0.0, 0.0)}
        down = dict(up, upper_arm_r=(-0.55, 0.0, -0.1), lower_arm_r=(-0.35, 0.0, 0.0), spine=(0.18, 0.0, 0.0))
        keys = [(0.0, up, 0.0), (0.55, up, 0.0), (0.7, down, -0.005), (0.8, down, -0.005), (1.0, up, 0.0)]
        for i in range(10):
            d, dy = _keyed(keys, i / 10)
            out.append((d, dy * H, 0.0))
        return out, 14, True
    if kind in ("plant", "tend"):  # kneeling: one hand (planting) or both (tending the hurt) at the ground
        for i in range(12):
            a = math.sin(TAU * i / 12)
            d = dict(_KNEEL, spine=(0.55, 0.0, 0.0), head=(-0.2, 0.0, 0.0))
            if kind == "plant":
                d.update(upper_arm_r=(-0.9 - 0.25 * a, 0.0, -0.1), lower_arm_r=(-0.25 + 0.2 * a, 0.0, 0.0),
                         upper_arm_l=(-0.3, 0.0, 0.25), lower_arm_l=(-0.6, 0.0, 0.0))
            else:
                d.update(_both(-0.85 + 0.12 * a, -0.55 - 0.15 * a, 0.25))
                d["lower_arm_l"] = (-0.55 + 0.15 * a, 0.0, 0.0)
            out.append((d, _stand(m, d), 0.0))
        return out, 10, True
    if kind in ("milk", "shear"):  # crouched at an animal's side, hands busy low in front
        for i in range(12):
            a = math.sin(TAU * i / (6 if kind == "milk" else 12))
            d = dict(_CROUCH, spine=(0.35, 0.0, 0.0), head=(-0.25, 0.0, 0.0))
            if kind == "milk":
                d.update(upper_arm_r=(-0.75, 0.0, -0.1), lower_arm_r=(-0.5 - 0.3 * a, 0.0, 0.0),
                         upper_arm_l=(-0.75, 0.0, 0.1), lower_arm_l=(-0.5 + 0.3 * a, 0.0, 0.0))
            else:
                d.update(upper_arm_r=(-1.0 + 0.2 * a, 0.0, -0.1), lower_arm_r=(-0.4, 0.0, 0.0),
                         hand_r=(0.0, 0.0, 0.3 * math.sin(TAU * i / 3)),
                         upper_arm_l=(-0.9, 0.0, 0.3), lower_arm_l=(-0.4, 0.0, 0.0))
            out.append((d, _stand(m, d), 0.0))
        return out, 12, True
    if kind == "water":            # standing, the can held out and tipping
        for i in range(12):
            a = math.sin(TAU * i / 12)
            out.append(({"upper_arm_r": (-0.95, 0.0, -0.1), "lower_arm_r": (-0.15, 0.0, 0.0),
                         "hand_r": (0.0, 0.0, 0.35 + 0.15 * a), "spine": (0.12, 0.0, 0.0),
                         "head": (-0.15, 0.0, 0.0)}, 0.0, 0.0))
        return out, 10, True
    if kind in ("grind", "stir"):  # at a bench: a pestle (both hands) or a spoon (one) going round
        for i in range(12):
            a, c = math.sin(TAU * i / 12), math.cos(TAU * i / 12)
            if kind == "grind":
                d = _both(-0.65 + 0.08 * a, -1.15, 0.2)
                d["upper_arm_r"] = (-0.65 + 0.08 * a, 0.08 * c, -0.2)
                d["upper_arm_l"] = (-0.65 + 0.08 * a, 0.08 * c, 0.2)
            else:
                d = {"upper_arm_r": (-0.7 + 0.12 * a, 0.0, -0.15 + 0.15 * c), "lower_arm_r": (-0.9, 0.0, 0.0),
                     "upper_arm_l": (-0.5, 0.0, 0.3), "lower_arm_l": (-1.2, 0.0, 0.0)}
            d["spine"] = (0.22, 0.0, 0.0)
            d["head"] = (-0.12, 0.0, 0.0)
            out.append((d, 0.0, 0.0))
        return out, 12, True
    if kind in ("ride", "ride_fast", "sit"):  # seated: the origin is the seat, under the hips
        seat = m.meta["legs"][3] * 0.55 - sum(m.meta["legs"][:3])
        fast = kind == "ride_fast"
        n = 8 if fast else 12
        for i in range(n):
            a = math.sin(TAU * i / n)
            if kind == "sit":  # on a bench or a chair: knees forward, shins down, hands in the lap
                d = {"upper_leg_l": (-1.5, 0.0, 0.06), "lower_leg_l": (1.45, 0.0, 0.0),
                     "upper_leg_r": (-1.5, 0.0, -0.06), "lower_leg_r": (1.45, 0.0, 0.0),
                     "spine": (0.02 * a, 0.0, 0.0), "head": (-0.02 * a, 0.03 * a, 0.0)}
                d.update(_both(-0.55, -0.75, 0.12))
                out.append((d, seat, 0.0))
                continue
            # astride: thighs spread over the barrel, shins back to the stirrups, hands forward on the reins
            lean = 0.32 if fast else 0.08
            d = {"upper_leg_l": (-1.05, 0.0, 0.42), "lower_leg_l": (1.25, 0.0, -0.1), "foot_l": (-0.2, 0.0, 0.0),
                 "upper_leg_r": (-1.05, 0.0, -0.42), "lower_leg_r": (1.25, 0.0, 0.1), "foot_r": (-0.2, 0.0, 0.0),
                 "spine": (lean + (0.06 if fast else 0.025) * a, 0.0, 0.0), "head": (-lean * 0.8, 0.0, 0.0)}
            d.update(_both(-0.55 - lean * 0.6, -0.95 + lean * 0.4, 0.14))
            bob = (0.035 if fast else 0.015) * m.meta["height"] * abs(a)
            out.append((d, seat + bob, 0.0))
        return out, 12, True
    # carry and push: walking with the arms out in front (a load held, a cart pushed)
    lean = 0.08 if kind == "carry" else 0.35
    for i in range(12):
        d = _gait(i / 12, 0.36, 0.65, 0.0, 0.0, lean, {"l": "held", "r": "held"})
        if kind == "carry":
            d.update(_both(-0.85, -1.0, 0.25))
        else:
            d.update(_both(-1.25, -0.25, 0.2))
        out.append((d, _stand(m, d), 0.0))
    return out, 12, True


# --------------------------------------------------------------------------- sports (procibattle.kits.sportsgear)

_STANCE = _legs(-0.25, 0.45, -0.1, 0.35)   # knees soft, one foot a little ahead


def _sport_keys(kind):
    """Keyed poses [(t, rotations, dy as a share of height)] for a one-shot sport clip."""
    if kind == "bat_swing":   # two hands on the bat: cocked by the back shoulder, round, through
        load = dict(_STANCE, spine=(0.05, -0.6, 0.0), upper_arm_r=(-1.5, 0.0, -0.5), lower_arm_r=(-1.4, 0.0, 0.0),
                    upper_arm_l=(-1.4, 0.0, -0.9), lower_arm_l=(-1.2, 0.0, 0.0))
        hit = dict(_STANCE, spine=(0.12, 0.3, 0.0), upper_arm_r=(-1.25, 0.0, 0.1), lower_arm_r=(-0.15, 0.0, 0.0),
                   upper_arm_l=(-1.3, 0.0, -0.25), lower_arm_l=(-0.1, 0.0, 0.0))
        follow = dict(_STANCE, spine=(0.05, 0.95, 0.0), upper_arm_r=(-2.0, 0.0, 0.7), lower_arm_r=(-1.3, 0.0, 0.0),
                      upper_arm_l=(-1.7, 0.0, 0.4), lower_arm_l=(-1.1, 0.0, 0.0))
        return [(0.0, _STANCE, 0.0), (0.35, load, 0.0), (0.55, hit, 0.0), (0.8, follow, 0.0), (1.0, _STANCE, 0.0)]
    if kind == "forehand":    # one hand: the racket taken back low, swung up and across
        load = dict(_STANCE, spine=(0.08, -0.55, 0.0), upper_arm_r=(-0.4, 0.0, -0.9), lower_arm_r=(-0.4, 0.0, 0.0),
                    upper_arm_l=(-1.0, 0.0, 0.4), lower_arm_l=(-0.3, 0.0, 0.0))
        hit = dict(_STANCE, spine=(0.12, 0.15, 0.0), upper_arm_r=(-1.2, 0.0, -0.45), lower_arm_r=(-0.25, 0.0, 0.0),
                   upper_arm_l=(-0.6, 0.0, 0.5), lower_arm_l=(-0.4, 0.0, 0.0))
        follow = dict(_STANCE, spine=(0.05, 0.7, 0.0), upper_arm_r=(-2.1, 0.0, 0.35), lower_arm_r=(-1.3, 0.0, 0.0),
                      upper_arm_l=(-0.3, 0.0, 0.3), lower_arm_l=(-0.5, 0.0, 0.0))
        return [(0.0, _STANCE, 0.0), (0.35, load, 0.0), (0.55, hit, 0.0), (0.8, follow, 0.0), (1.0, _STANCE, 0.0)]
    if kind == "kick":        # the kicking leg drawn back, swung through the ball, the arms out for balance
        arms = {"upper_arm_l": (-0.5, 0.0, 0.7), "upper_arm_r": (0.3, 0.0, -0.6), "lower_arm_l": (-0.3, 0.0, 0.0)}
        plant = dict(arms, upper_leg_l=(-0.15, 0.0, 0.04), lower_leg_l=(0.3, 0.0, 0.0), foot_l=(-0.15, 0.0, 0.0))
        lift = dict(plant, upper_leg_r=(0.2, 0.0, -0.04), lower_leg_r=(0.6, 0.0, 0.0), foot_r=(-0.6, 0.0, 0.0))
        back = dict(plant, upper_leg_r=(0.6, 0.0, -0.04), lower_leg_r=(1.5, 0.0, 0.0), foot_r=(-0.8, 0.0, 0.0),
                    spine=(-0.1, 0.15, 0.0))
        tuck = dict(plant, upper_leg_r=(-0.2, 0.0, -0.04), lower_leg_r=(1.3, 0.0, 0.0), foot_r=(-0.3, 0.0, 0.0))
        hit = dict(plant, upper_leg_r=(-0.8, 0.0, -0.04), lower_leg_r=(0.15, 0.0, 0.0), foot_r=(0.4, 0.0, 0.0),
                   spine=(0.05, -0.1, 0.0))
        follow = dict(hit, upper_leg_r=(-1.35, 0.0, -0.04), lower_leg_r=(0.35, 0.0, 0.0), spine=(-0.15, -0.2, 0.0))
        down = dict(plant, upper_leg_r=(-0.5, 0.0, -0.04), lower_leg_r=(0.9, 0.0, 0.0), foot_r=(-0.4, 0.0, 0.0))
        return [(0.0, {}, 0.0), (0.15, lift, 0.0), (0.35, back, 0.0), (0.45, tuck, 0.0), (0.55, hit, 0.0),
                (0.72, follow, 0.0), (0.88, down, 0.0), (1.0, {}, 0.0)]
    if kind == "throw":       # overarm: the ball taken back past the ear, the body turning through the release
        load = dict(_STANCE, spine=(-0.15, -0.5, 0.0), upper_arm_r=(-2.3, 0.0, -0.5), lower_arm_r=(-1.6, 0.0, 0.0),
                    upper_arm_l=(-1.4, 0.0, 0.0), lower_arm_l=(-0.2, 0.0, 0.0))
        release = dict(_STANCE, spine=(0.25, 0.3, 0.0), upper_arm_r=(-2.4, 0.0, -0.2), lower_arm_r=(-0.2, 0.0, 0.0),
                       upper_arm_l=(-0.6, 0.0, 0.3), lower_arm_l=(-0.6, 0.0, 0.0))
        follow = dict(_STANCE, spine=(0.4, 0.5, 0.0), upper_arm_r=(-0.6, 0.0, 0.4), lower_arm_r=(-0.3, 0.0, 0.0),
                      upper_arm_l=(-0.2, 0.0, 0.3), lower_arm_l=(-0.6, 0.0, 0.0))
        return [(0.0, _STANCE, 0.0), (0.4, load, 0.0), (0.58, release, 0.0), (0.8, follow, 0.0), (1.0, _STANCE, 0.0)]
    if kind == "shoot":       # a jump shot: dip, spring up with the ball overhead, flick it away at the top
        dip = dict(_legs(-0.8, 1.4, -0.8, 1.4), spine=(0.25, 0.0, 0.0), **_both(-1.3, -1.6, 0.15))
        rise = dict(_legs(-0.1, 0.2, -0.1, 0.2), **_both(-2.5, -1.5, 0.15))
        flick = dict(_legs(-0.15, 0.35, -0.15, 0.35), **_both(-2.8, -0.2, 0.1))
        flick["hand_r"] = (0.6, 0.0, 0.0)
        return [(0.0, _STANCE, 0.0), (0.25, dip, -0.0), (0.5, rise, 0.14), (0.62, flick, 0.16), (0.85, flick, 0.03),
                (1.0, _STANCE, 0.0)]
    if kind == "slapshot":    # a stick shot: wound up high behind, bent over through the puck, followed through
        knees = _legs(-0.5, 0.8, -0.4, 0.7)
        load = dict(knees, spine=(0.3, -0.75, 0.0), upper_arm_r=(-1.6, 0.0, -0.9), lower_arm_r=(-0.8, 0.0, 0.0),
                    upper_arm_l=(-1.8, 0.0, -1.0), lower_arm_l=(-0.6, 0.0, 0.0))
        hit = dict(knees, spine=(0.55, 0.0, 0.0), upper_arm_r=(-0.6, 0.0, -0.2), lower_arm_r=(-0.15, 0.0, 0.0),
                   upper_arm_l=(-0.9, 0.0, -0.3), lower_arm_l=(-0.2, 0.0, 0.0))
        follow = dict(knees, spine=(0.35, 0.6, 0.0), upper_arm_r=(-1.5, 0.0, 0.3), lower_arm_r=(-0.3, 0.0, 0.0),
                      upper_arm_l=(-1.5, 0.0, 0.1), lower_arm_l=(-0.3, 0.0, 0.0))
        return [(0.0, knees, 0.0), (0.4, load, 0.0), (0.58, hit, 0.0), (0.8, follow, 0.0), (1.0, knees, 0.0)]
    raise ValueError(kind)


def _sport_frames(kind, m):
    """[(rotations, dy, dz)], fps, loop for a sport clip (the arms are the clip's own)."""
    H = m.meta["height"]
    out = []
    if kind == "dribble":     # crouched a little, the right hand pushing the ball down and meeting it again
        for i in range(12):
            a = math.cos(TAU * i / 12)  # 1: the hand at the top, -1: the push at the bottom
            d = dict(_legs(-0.45, 0.8, -0.3, 0.6), spine=(0.3, 0.1, 0.0), head=(-0.25, 0.0, 0.0),
                     upper_arm_r=(-0.55 + 0.15 * a, 0.0, -0.25), lower_arm_r=(-0.7 + 0.45 * (1 - a) / 2 * -1, 0.0, 0.0),
                     hand_r=(0.35 * (1 - a) / 2, 0.0, 0.0), upper_arm_l=(-0.9, 0.0, 0.35), lower_arm_l=(-0.7, 0.0, 0.0))
            out.append((d, _stand(m, d), 0.0))
        return out, 16, True
    if kind == "lift":        # squats with a bar held across the front of the shoulders
        for i in range(16):
            k = 0.5 - 0.5 * math.cos(TAU * i / 16)
            d = {"upper_leg_l": (-1.25 * k, 0.0, 0.2), "lower_leg_l": (2.0 * k, 0.0, 0.0),
                 "foot_l": (-0.75 * k, 0.0, 0.0), "upper_leg_r": (-1.25 * k, 0.0, -0.2),
                 "lower_leg_r": (2.0 * k, 0.0, 0.0), "foot_r": (-0.75 * k, 0.0, 0.0), "spine": (0.35 * k, 0.0, 0.0)}
            d.update(_both(-1.35, -1.9, 0.35))
            out.append((d, _stand(m, d), 0.0))
        return out, 12, True
    if kind == "board":       # riding sideways on a board (the hips turned a quarter), knees soft, arms out
        for i in range(12):
            a = math.sin(TAU * i / 12)
            d = {"hips": (0.0, math.pi / 2, 0.0), "upper_leg_l": (-0.35, 0.0, 0.32), "lower_leg_l": (0.6, 0.0, 0.0),
                 "foot_l": (-0.25, 0.0, -0.3), "upper_leg_r": (-0.35, 0.0, -0.32), "lower_leg_r": (0.6, 0.0, 0.0),
                 "foot_r": (-0.25, 0.0, 0.3), "spine": (0.15 + 0.04 * a, 0.0, 0.03 * a), "head": (0.0, -1.2, 0.0),
                 "upper_arm_r": (-0.2, 0.0, -1.0 - 0.1 * a), "lower_arm_r": (-0.3, 0.0, 0.0),
                 "upper_arm_l": (-0.2, 0.0, 1.0 - 0.1 * a), "lower_arm_l": (-0.3, 0.0, 0.0)}
            out.append((d, _stand(m, d) - 0.008 * H * (1 + a), 0.0))
        return out, 10, True
    if kind.startswith("golf"):
        return _golf_frames(kind, m)
    keys = _sport_keys(kind)
    for i in range(14):
        d, dy = _keyed(keys, i / 13)
        # a kick stands on the left foot (the right one swings clear of the ground)
        stand = _stand(m, {k: v for k, v in d.items() if not k.endswith("_r")}) if kind == "kick" else _stand(m, d)
        out.append((d, stand + dy * H, 0.0))
    return out, 18, False


GOLF_BALL = 0.43     # how far in front of the feet the ball lies, as a share of the height


def _unit(v):
    n = math.sqrt(dot(v, v)) or 1.0
    return (v[0] / n, v[1] / n, v[2] / n)


def _local(parent, y, z):
    """The rotation (rx, ry, rz) that turns a bone's own y axis along y (and its z toward z) in the model's space,
    under a parent placed by the matrix `parent`."""
    x = _unit(cross(y, z))
    z = cross(x, y)
    # the parent's rotation, undone: R = P^T @ [x y z]
    R = [[sum(parent[k][i] * a[k] for k in range(3)) for a in (x, y, z)] for i in range(3)]
    return (math.atan2(R[2][1], R[2][2]), -math.asin(max(-1.0, min(1.0, R[2][0]))), math.atan2(R[1][0], R[0][0]))


def _golf_pose(m, turn, cock, bend, sink):
    """Both hands on a club, side on to the ball (which lies ahead of the feet; the hole is to the left, +x):
    turn: how far round the swing plane the hands are (radians, back is negative), cock: how much further
    round the club is."""
    H = m.meta["height"]
    d = dict(_legs(-0.32 - sink, 0.55 + sink * 1.7, -0.32 - sink, 0.55 + sink * 1.7))
    through = max(0.0, turn)
    d["upper_leg_l"], d["upper_leg_r"] = (d["upper_leg_l"][0], 0.0, 0.16), (d["upper_leg_r"][0], 0.0, -0.16)
    d["foot_l"], d["foot_r"] = (d["foot_l"][0], 0.0, -0.16), (d["foot_r"][0] + 0.12 * min(1.0, through / 2), 0.0, 0.16)
    body = max(-1.0, min(1.35, turn * 0.5))
    lean = bend - 0.12 * through
    d["spine"] = euler_of(compose(rot_x(lean), rot_y(body)))
    d["head"] = (0.1, -body if turn < 0.6 else -body + (turn - 0.6) * 0.55, 0.0)
    dy = _stand(m, d)
    f = _frame(m, d, dy, 0.0)
    ball = (0.0, 0.0, GOLF_BALL * H)
    sh = {k: apply(f.world_matrix(f"upper_arm_{k}"), (0.0, 0.0, 0.0)) for k in "lr"}
    rest = _frame(m, dict(d, spine=(bend, 0.0, 0.0)), dy, 0.0)      # the plane is set by how you stand to the ball
    top = [apply(rest.world_matrix(f"upper_arm_{k}"), (0.0, 0.0, 0.0)) for k in "lr"]
    pivot = tuple((a + b) / 2 for a, b in zip(*top))
    down = _unit(sub(ball, pivot))
    along = lambda a: tuple(math.cos(a) * down[i] + math.sin(a) * (1.0, 0.0, 0.0)[i] for i in range(3))  # noqa: E731
    ua, la = -m.parts["lower_arm_r"].offset[1], -m.parts["hand_r"].offset[1]
    ln = ua + la
    club = along(turn + cock)
    hands = add(pivot, mul(along(turn), ln * 0.93))
    for k, back in (("l", 0.045), ("r", -0.045)):           # the left hand above the right on the grip
        at = sub(hands, mul(club, back * H * 0.55))
        way = sub(at, sh[k])
        far = min(math.sqrt(dot(way, way)), ln * 0.995)
        way = _unit(way)
        a = (ua * ua - la * la + far * far) / (2 * far)
        h = math.sqrt(max(0.0, ua * ua - a * a))
        pole = (0.35 if k == "l" else -0.35, -1.0, -0.25)
        pole = _unit(sub(pole, mul(way, dot(pole, way))))
        elbow = add(sh[k], add(mul(way, a), mul(pole, h)))
        wrist = add(sh[k], mul(way, far))
        up, low = _unit(sub(sh[k], elbow)), _unit(sub(elbow, wrist))
        fold = mul(pole, -1.0)                              # the forearm folds away from where the elbow points
        d[f"upper_arm_{k}"] = _local(f.world_matrix(f.parts[f"upper_arm_{k}"].parent), up, fold)
        g = _frame(m, d, dy, 0.0)
        d[f"lower_arm_{k}"] = _local(g.world_matrix(f"upper_arm_{k}"), low, fold)
        g = _frame(m, d, dy, 0.0)
        y = _unit(sub(low, mul(club, dot(low, club) * 0.999)))     # a held thing points along the hand's z
        d[f"hand_{k}"] = _local(g.world_matrix(f"lower_arm_{k}"), y, club)
    return d, dy


def euler_of(R):
    """The (rx, ry, rz) that euler() makes a rotation matrix of."""
    return (math.atan2(R[2][1], R[2][2]), -math.asin(max(-1.0, min(1.0, R[2][0]))), math.atan2(R[1][0], R[0][0]))


def _golf_frames(kind, m):
    out = []
    if kind == "golf_address":                              # over the ball, a waggle of the club
        for i in range(16):
            a = math.sin(TAU * i / 16)
            d, dy = _golf_pose(m, -0.02 - 0.02 * a, -0.05 - 0.07 * a, 0.42, 0.0)
            out.append((d, dy, 0.0))
        return out, 8, True
    if kind == "golf_putt":
        for i in range(24):
            t = i / 23
            back, through = 7 / 23, 17 / 23
            a = -0.24 * _ease(t / back) if t < back else -0.24 + 0.5 * _ease((t - back) / (through - back)) \
                if t < through else 0.26 - 0.1 * _ease((t - through) / (1 - through))
            d, dy = _golf_pose(m, a, 0.0, 0.56, 0.0)
            out.append((d, dy, 0.0))
        return out, 18, False
    n = 38                                                  # back, held at the top, down fast, and round to the finish
    top, start, hit, end = 14, 17, SPORT_CONTACT["golf_swing"], 29
    for i in range(n):
        if i <= start:
            k = _ease(i / top)
            a, c = -2.15 * k, -1.35 * _ease((i - 3) / (top - 3))
        elif i <= hit:
            k = (i - start) / (hit - start)
            a, c = -2.15 * (1 - k ** 1.5), -1.35 * (1 - k ** 3)
        else:
            k = 1 - (1 - min(1.0, (i - hit) / (end - hit))) ** 2.2
            a, c = 2.25 * k, 1.5 * _ease(k * 1.1 - 0.1)
        d, dy = _golf_pose(m, a, c, 0.42, 0.08 * math.exp(-((i - hit) / 4.0) ** 2))
        out.append((d, dy, 0.0))
    return out, 26, False


SPORT_CLIPS = ["bat_swing", "forehand", "kick", "throw", "shoot", "dribble", "slapshot", "lift", "board",
               "golf_address", "golf_swing", "golf_putt"]
# the frame where a one-shot sport clip strikes or lets go of the ball (a game spawns or hits it there)
SPORT_CONTACT = {"bat_swing": 7, "forehand": 7, "kick": 7, "throw": 8, "shoot": 8, "slapshot": 8, "dribble": 6,
                 "golf_swing": 21, "golf_putt": 12}


# --------------------------------------------------------------------------- playing music (kits/instruments.py)

def _seated_legs():
    return {"upper_leg_l": (-1.5, 0.0, 0.1), "lower_leg_l": (1.45, 0.0, 0.0),
            "upper_leg_r": (-1.5, 0.0, -0.1), "lower_leg_r": (1.45, 0.0, 0.0)}


def _play_frames(kind, m):
    """[(rotations, dy, dz)], fps, loop for a play clip: every one loops on the beat (12 frames)."""
    seat = m.meta["legs"][3] * 0.55 - sum(m.meta["legs"][:3])
    out = []
    for i in range(12):
        a = math.sin(TAU * i / 12)
        b = math.sin(TAU * 2 * i / 12)          # twice a loop: strums, strokes, beats
        nod = {"head": (0.04 * b, 0.0, 0.0)}
        if kind == "strum":      # the right hand strums over the body, the left frets up the neck
            d = dict(nod, upper_arm_r=(-0.25 + 0.06 * b, 0.0, 0.35), lower_arm_r=(-1.25 - 0.2 * b, -0.3, 0.0),
                     hand_r=(0.25 * b, 0.0, 0.0), upper_arm_l=(-0.75, 0.0, 0.45),
                     lower_arm_l=(-1.1 + 0.05 * a, 0.9, 0.0),
                     spine=(0.04, 0.05, 0.0))
        elif kind == "squeeze":  # an accordion's left end pumped in and out, the right hand on the keys
            d = dict(nod, upper_arm_r=(-0.3, 0.0, 0.25), lower_arm_r=(-1.3, -0.35, 0.0),
                     upper_arm_l=(-0.3, 0.0, 0.3 + 0.12 * a), lower_arm_l=(-1.3, 0.35 - 0.2 * a, 0.0))
        elif kind == "march_drum":   # sticks beating down in turn on a drum at the waist, marching on the spot
            d = dict(_legs(-0.4 * max(a, 0.0), 0.8 * max(a, 0.0), -0.4 * max(-a, 0.0), 0.8 * max(-a, 0.0)),
                     upper_arm_r=(-0.3, 0.0, 0.15), lower_arm_r=(-1.0 - 0.45 * max(b, 0.0), 0.0, 0.0),
                     upper_arm_l=(-0.3, 0.0, -0.15), lower_arm_l=(-1.0 - 0.45 * max(-b, 0.0), 0.0, 0.0),
                     hand_r=(1.6, 0.0, 0.0), hand_l=(1.6, 0.0, 0.0))
            out.append((d, _stand(m, d), 0.0))
            continue
        elif kind == "fiddle":   # the violin on the left shoulder, the bow arm sawing across it
            d = dict(head=(0.1, 0.3, 0.25), upper_arm_l=(-1.3, 0.0, 0.35), lower_arm_l=(-1.2, 0.9, 0.0),
                     upper_arm_r=(-0.9, 0.0, -0.55 + 0.3 * a), lower_arm_r=(-1.0 + 0.3 * a, -0.4, 0.0))
        elif kind == "flute":    # held out sideways to the right, both hands on it, fingers moving
            d = dict(head=(0.05, -0.25, -0.1), upper_arm_r=(-0.9, 0.0, -0.5), lower_arm_r=(-1.4, 0.0, 0.0),
                     upper_arm_l=(-1.0, 0.0, -0.1), lower_arm_l=(-1.6, -0.6, 0.0), hand_r=(0.08 * b, 0.0, 0.0),
                     hand_l=(0.08 * b, 0.0, 0.0))
        elif kind == "horn":     # a horn (or clarinet) raised to the lips, rocking with the tune
            d = dict(head=(-0.05 - 0.05 * a, 0.0, 0.0), spine=(-0.06 - 0.04 * a, 0.0, 0.0),
                     upper_arm_r=(-1.1, 0.0, 0.2), lower_arm_r=(-1.85, -0.2, 0.0), hand_r=(1.4 + 0.06 * b, 0.0, 0.0),
                     upper_arm_l=(-1.1, 0.0, -0.2), lower_arm_l=(-1.85, 0.2, 0.0), hand_l=(1.4, 0.0, 0.0))
        elif kind == "shake":    # maracas or a tambourine shaken in front, a little dance in the knees
            d = dict(_legs(-0.12 - 0.08 * b, 0.25 + 0.15 * b, -0.12 - 0.08 * b, 0.25 + 0.15 * b), **nod,
                     upper_arm_r=(-0.7, 0.0, -0.2), lower_arm_r=(-0.9 - 0.35 * b, 0.0, 0.0),
                     upper_arm_l=(-0.7, 0.0, 0.2), lower_arm_l=(-0.9 + 0.35 * b, 0.0, 0.0))
            out.append((d, _stand(m, d), 0.0))
            continue
        elif kind in ("keys", "keys_seated"):   # both hands on a keyboard in front, moving along it
            d = dict(nod, upper_arm_r=(-0.45, 0.0, 0.1 + 0.1 * a), lower_arm_r=(-0.9 - 0.08 * b, 0.0, 0.0),
                     upper_arm_l=(-0.45, 0.0, -0.1 + 0.1 * a), lower_arm_l=(-0.9 - 0.08 * b, 0.0, 0.0),
                     spine=(0.08, 0.06 * a, 0.0))
            if kind == "keys_seated":
                d.update(_seated_legs())
                out.append((d, seat, 0.0))
                continue
        elif kind in ("drum", "mallets"):   # sticks or mallets struck in turn (a drummer sits, the right foot works)
            d = dict(upper_arm_r=(-0.5, 0.0, -0.05 + 0.1 * a), lower_arm_r=(-0.8 - 0.5 * max(b, 0.0), 0.0, 0.0),
                     upper_arm_l=(-0.5, 0.0, 0.05 + 0.1 * a), lower_arm_l=(-0.8 - 0.5 * max(-b, 0.0), 0.0, 0.0),
                     spine=(0.1, 0.1 * a, 0.0), head=(0.05 * b, 0.0, 0.0))
            if kind == "drum":
                d.update(_seated_legs())
                d["upper_leg_r"] = (-1.4 - 0.08 * max(b, 0.0), 0.0, -0.1)
                out.append((d, seat, 0.0))
                continue
        elif kind == "cello":    # seated behind a cello: the left hand high on its neck, the bow across low
            d = dict(_seated_legs(), upper_leg_l=(-1.5, 0.0, 0.35), upper_leg_r=(-1.5, 0.0, -0.35),
                     upper_arm_l=(-0.9, 0.0, 0.2), lower_arm_l=(-1.2, 0.5, 0.0),
                     upper_arm_r=(-0.5, 0.0, -0.3 + 0.25 * a), lower_arm_r=(-0.7, -0.5 + 0.25 * a, 0.0),
                     head=(0.1, 0.15, 0.0))
            out.append((d, seat, 0.0))
            continue
        elif kind == "harp":     # seated, the harp leaning on the right shoulder, both hands plucking
            d = dict(_seated_legs(), upper_arm_r=(-0.6, 0.0, 0.1), lower_arm_r=(-1.0 - 0.1 * b, 0.0, 0.0),
                     upper_arm_l=(-0.8, 0.0, 0.05), lower_arm_l=(-0.6 + 0.1 * b, 0.0, 0.0), hand_l=(0.15 * b, 0.0, 0.0),
                     hand_r=(-0.15 * b, 0.0, 0.0), head=(0.0, -0.15, 0.0))
            out.append((d, seat, 0.0))
            continue
        else:
            raise ValueError(kind)
        out.append((d, 0.0, 0.0))
    return out, 12, True


# play clips; "keys_seated", "drum", "cello" and "harp" are seated (the origin at the seat, like "sit")
PLAY_CLIPS = ["strum", "squeeze", "march_drum", "fiddle", "flute", "horn", "shake", "keys", "keys_seated", "drum",
              "mallets", "cello", "harp"]


# --------------------------------------------------------------------------- everyday life

def _people_frames(kind, m, holds):
    """[(rotations, dy, dz)], fps, loop for what people do all day."""
    H = m.meta["height"]
    seat = m.meta["legs"][3] * 0.55 - _hip_y(m)
    big = {"realistic": 0.0, "stylized": 0.3, "chibi": 0.75}[m.meta["style"]]    # hands clear a bigger head
    out = []
    for i in range(12):
        a, b, c = math.sin(TAU * i / 12), math.sin(TAU * 2 * i / 12), math.cos(TAU * i / 12)
        dy = 0.0
        if kind in ("talk", "sit_talk"):    # both hands making the point, in turn
            d = {"upper_arm_r": (-0.35 - 0.12 * a, 0.0, -0.12), "lower_arm_r": (-1.15 - 0.3 * b, 0.25, 0.0),
                 "upper_arm_l": (-0.3 + 0.1 * a, 0.0, 0.1), "lower_arm_l": (-0.95 + 0.25 * c, -0.25, 0.0),
                 "head": (0.05 * b, 0.12 * a, 0.03 * c), "chest": (0.01 * a, 0.04 * a, 0.0)}
        elif kind == "phone":               # a call: the phone at the ear, a little pacing of the weight
            d = {"upper_arm_r": (-0.75 - 0.3 * big, 0.0, -0.35 - 0.55 * big), "lower_arm_r": (-2.25 + 0.3 * big, 0.0,
                                                                                              0.0),
                 "hand_r": (0.0, 0.0, 0.0), "lower_arm_l": (-0.4 - 0.15 * a, 0.0, 0.0),
                 "head": (0.05 + 0.03 * b, 0.1 * a, -0.08), "spine": (0.0, 0.05 * a, 0.0)}
        elif kind == "read":                # looking down at a phone, a book or a map
            d = {"upper_arm_r": (-0.45, 0.0, 0.1), "lower_arm_r": (-1.55 - 0.04 * b, 0.0, 0.0),
                 "upper_arm_l": (-0.4, 0.0, -0.1), "lower_arm_l": (-1.5, 0.0, 0.0),
                 "head": (0.32 + 0.02 * a, 0.04 * a, 0.0)}
        elif kind == "cheer":               # both arms up, hopping
            hop = abs(a)
            d = dict(_legs(-0.35 * (1 - hop), 0.65 * (1 - hop), -0.35 * (1 - hop), 0.65 * (1 - hop)),
                     upper_arm_r=(-2.75, 0.0, -0.35 - 0.12 * b), lower_arm_r=(-0.35, 0.0, 0.0),
                     upper_arm_l=(-2.75, 0.0, 0.35 + 0.12 * b), lower_arm_l=(-0.35, 0.0, 0.0), head=(-0.18, 0.0, 0.0))
            dy = _stand(m, d) + 0.06 * H * max(0.0, hop - 0.35)
        elif kind == "clap":
            w = 0.5 + 0.5 * math.cos(TAU * 3 * i / 12)
            d = {"upper_arm_r": (-0.75, 0.0, 0.12 - 0.22 * w), "lower_arm_r": (-1.05, 0.55 - 0.35 * w, 0.0),
                 "upper_arm_l": (-0.75, 0.0, -0.12 + 0.22 * w), "lower_arm_l": (-1.05, -0.55 + 0.35 * w, 0.0),
                 "head": (0.03 * b, 0.0, 0.0)}
        elif kind == "point":               # look, over there
            d = {"upper_arm_r": (-1.5 + 0.03 * b, 0.0, -0.1), "lower_arm_r": (-0.05, 0.0, 0.0),
                 "head": (-0.02, -0.06 + 0.12 * a, 0.0), "spine": (0.0, 0.08, 0.0)}
        elif kind == "shrug":
            k = _ease(1.4 * math.sin(math.pi * i / 11)) if i else 0.0
            d = {"upper_arm_r": (-0.15 * k, 0.0, -0.32 * k), "lower_arm_r": (-1.25 * k, -0.85 * k, 0.0),
                 "upper_arm_l": (-0.15 * k, 0.0, 0.32 * k), "lower_arm_l": (-1.25 * k, 0.85 * k, 0.0),
                 "hand_r": (0.0, 0.0, -0.4 * k), "hand_l": (0.0, 0.0, 0.4 * k), "head": (0.04 * k, 0.0, 0.16 * k)}
        elif kind == "think":               # a hand to the chin, the other arm folded under it
            d = {"upper_arm_r": (-0.7 - 0.2 * big, 0.0, 0.22 - 0.3 * big), "lower_arm_r": (-2.05 + 0.25 * big, 0.25,
                                                                                           0.0),
                 "upper_arm_l": (-0.35, 0.0, -0.05), "lower_arm_l": (-1.45, -1.0, 0.0),
                 "head": (0.08 + 0.02 * a, 0.14 * a, 0.07)}
        elif kind == "dance":               # weight from foot to foot, the hips and shoulders going with it
            d = {"hips": (0.0, 0.14 * a, 0.05 * a), "spine": (0.03, -0.2 * a, -0.09 * a),
                 "head": (0.06 * b, 0.0, -0.06 * a),
                 "upper_arm_r": (-0.55 - 0.25 * a, 0.0, -0.4), "lower_arm_r": (-1.45 + 0.35 * b, 0.0, 0.0),
                 "upper_arm_l": (-0.55 + 0.25 * a, 0.0, 0.4), "lower_arm_l": (-1.45 - 0.35 * b, 0.0, 0.0)}
            lift = (max(0.0, a), max(0.0, -a))
            for side, k in zip(("l", "r"), lift):
                s = 1 if side == "l" else -1
                d.update({f"upper_leg_{side}": (-0.15 - 0.4 * k, 0.0, s * 0.12),
                          f"lower_leg_{side}": (0.3 + 0.65 * k, 0.0, 0.0),
                          f"foot_{side}": (-0.15 - 0.25 * k, 0.0, -s * 0.12)})
            dy = _stand(m, d)
        elif kind == "skip":                # a step and a hop on each foot
            d = _gait(i / 12, 0.55, 1.35, 0.85, 0.35, 0.03, holds)
            dy = _stand(m, d) + 0.075 * H * abs(b)
        else:
            raise ValueError(kind)
        if kind == "sit_talk":
            d.update(_seated_legs())
            dy = seat
        out.append((d, dy, 0.0))
    return out, 12, kind != "shrug"


# --------------------------------------------------------------------------- heroes

def _hero_frames(kind, m):
    """[(rotations, dy, dz)], fps, loop for people with powers. fly has the hips on the origin (like
    swim_under: put it anywhere in the air); hover floats a little above the ground at the origin."""
    H = m.meta["height"]
    hip = _hip_y(m)
    out = []
    if kind == "hero_pose":     # fists on the hips, chest out, looking to the horizon
        for i in range(12):
            a = math.sin(TAU * i / 12)
            d = {"upper_arm_r": (0.15, 0.0, -0.85), "lower_arm_r": (-0.35, 0.0, 1.65), "hand_r": (0.0, 0.0, 0.3),
                 "upper_arm_l": (0.15, 0.0, 0.85), "lower_arm_l": (-0.35, 0.0, -1.65), "hand_l": (0.0, 0.0, -0.3),
                 "chest": (-0.09 + 0.015 * a, 0.0, 0.0), "head": (0.02, 0.22 + 0.05 * a, 0.0),
                 "upper_leg_l": (0.0, 0.0, 0.16), "upper_leg_r": (0.0, 0.0, -0.16),
                 "foot_l": (0.0, 0.0, -0.16), "foot_r": (0.0, 0.0, 0.16)}
            out.append((d, (math.cos(0.16) - 1.0) * (hip - m.meta["legs"][2]), 0.0))
        return out, 8, True
    if kind == "hover":
        for i in range(16):
            a, c = math.sin(TAU * i / 16), math.cos(TAU * i / 16)
            d = {"upper_leg_l": (-0.5 - 0.05 * a, 0.0, 0.04), "lower_leg_l": (0.95 + 0.06 * a, 0.0, 0.0),
                 "upper_leg_r": (0.05, 0.0, -0.05), "lower_leg_r": (0.2 + 0.04 * c, 0.0, 0.0),
                 "foot_l": (0.6, 0.0, 0.0), "foot_r": (0.6, 0.0, 0.0),
                 "upper_arm_r": (0.12 + 0.03 * c, 0.0, -0.42 - 0.04 * a), "lower_arm_r": (-0.4, 0.0, 0.0),
                 "upper_arm_l": (0.12 + 0.03 * c, 0.0, 0.42 + 0.04 * a), "lower_arm_l": (-0.4, 0.0, 0.0),
                 "chest": (-0.05, 0.0, 0.0), "head": (0.12, 0.05 * a, 0.0)}
            out.append((d, (0.16 + 0.025 * a) * H, 0.0))
        return out, 12, True
    if kind == "fly":           # stretched out flat, one fist ahead, the other arm along the side
        for i in range(12):
            a, b = math.sin(TAU * i / 12), math.sin(TAU * 2 * i / 12)
            d = {"hips": (1.38 + 0.02 * a, 0.05 * a, 0.0), "chest": (-0.12, 0.0, 0.0), "neck": (-0.45, 0.0, 0.0),
                 "head": (-0.5, 0.0, 0.0), "upper_arm_r": (-2.95, 0.0, -0.05), "lower_arm_r": (-0.08, 0.0, 0.0),
                 "upper_arm_l": (0.12 + 0.03 * b, 0.0, 0.1), "lower_arm_l": (-0.15, 0.0, 0.0),
                 "upper_leg_l": (0.1 + 0.02 * b, 0.0, 0.02), "lower_leg_l": (0.12, 0.0, 0.0),
                 "upper_leg_r": (-0.12 - 0.02 * b, 0.0, -0.02), "lower_leg_r": (0.5, 0.0, 0.0),
                 "foot_l": (0.95, 0.0, 0.0), "foot_r": (0.95, 0.0, 0.0)}
            out.append((d, -hip + 0.01 * H * a, 0.0))
        return out, 12, True
    if kind == "dash":          # a run bent far forward, arms swept back, twice as quick
        for i in range(8):
            d = _gait(i / 8, 1.0, 1.7, 0.0, 0.1, 0.62, {})
            d.update(upper_arm_l=(0.95, 0.0, 0.3), upper_arm_r=(0.95, 0.0, -0.3), lower_arm_l=(-0.05, 0.0, 0.0),
                     lower_arm_r=(-0.05, 0.0, 0.0), head=(-0.5, 0.0, 0.0))
            out.append((d, _stand(m, d) + 0.03 * H * abs(math.sin(TAU * i / 8)), 0.0))
        return out, 24, True
    if kind == "landing":       # down out of the sky onto one knee and a fist, then up
        air = {"upper_leg_l": (-0.7, 0.0, 0.1), "lower_leg_l": (1.2, 0.0, 0.0), "upper_leg_r": (0.1, 0.0, -0.05),
               "lower_leg_r": (0.5, 0.0, 0.0), "upper_arm_r": (-2.4, 0.0, -0.3), "upper_arm_l": (0.3, 0.0, 0.9),
               "foot_l": (0.4, 0.0, 0.0), "foot_r": (0.6, 0.0, 0.0)}
        down = dict(_CROUCH, **{"upper_leg_l": (-1.75, 0.0, 0.25), "lower_leg_l": (2.05, 0.0, 0.0),
                                "foot_l": (-0.75, 0.0, 0.0), "upper_leg_r": (-0.35, 0.0, -0.2),
                                "lower_leg_r": (1.9, 0.0, 0.0), "foot_r": (1.15, 0.0, 0.0),
                                "spine": (0.6, 0.0, 0.0), "chest": (0.3, 0.0, 0.0), "head": (-0.55, 0.0, 0.0),
                                "upper_arm_r": (-1.25, 0.0, -0.05), "lower_arm_r": (-0.1, 0.0, 0.0),
                                "upper_arm_l": (0.95, 0.0, 0.7), "lower_arm_l": (-0.2, 0.0, 0.0)})
        low = _stand(m, down)
        for t, (d, dy) in [(i / 13, _keyed([(0.0, air, 0.9 * H), (0.3, down, low), (0.62, down, low), (1.0, {}, 0.0)],
                                           i / 13)) for i in range(14)]:
            out.append((d, max(dy, _stand(m, d)) if t > 0.3 else dy, 0.0))
        return out, 14, False
    if kind == "blast":         # both palms thrust out: power leaves the hands at the contact frame
        draw = {"upper_arm_r": (0.35, 0.0, -0.15), "lower_arm_r": (-2.0, 0.0, 0.0), "upper_arm_l": (0.35, 0.0, 0.15),
                "lower_arm_l": (-2.0, 0.0, 0.0), "spine": (-0.12, 0.0, 0.0), **_legs(-0.3, 0.45, 0.05, 0.25)}
        out_ = {"upper_arm_r": (-1.5, 0.0, 0.1), "lower_arm_r": (-0.05, 0.0, 0.0), "hand_r": (-1.2, 0.0, 0.0),
                "upper_arm_l": (-1.5, 0.0, -0.1), "lower_arm_l": (-0.05, 0.0, 0.0), "hand_l": (-1.2, 0.0, 0.0),
                "spine": (0.16, 0.0, 0.0), "head": (-0.1, 0.0, 0.0), **_legs(-0.55, 0.7, 0.3, 0.2)}
        keys = [(0.0, {}, 0.0), (0.35, draw, 0.0), (0.5, out_, 0.0), (0.8, out_, 0.0), (1.0, {}, 0.0)]
    else:                       # "slam": both fists from over the head to the ground
        up = {"upper_arm_r": (-2.9, 0.0, 0.1), "lower_arm_r": (-0.5, 0.0, 0.0), "upper_arm_l": (-2.9, 0.0, -0.1),
              "lower_arm_l": (-0.5, 0.0, 0.0), "spine": (-0.2, 0.0, 0.0), **_legs(0.0, 0.1, 0.0, 0.1)}
        hit = {"upper_arm_r": (-1.35, 0.0, 0.05), "lower_arm_r": (-0.1, 0.0, 0.0), "upper_arm_l": (-1.35, 0.0, -0.05),
               "lower_arm_l": (-0.1, 0.0, 0.0), "spine": (0.75, 0.0, 0.0), "chest": (0.35, 0.0, 0.0),
               "head": (-0.5, 0.0, 0.0), **_both(-1.35, 1.9)}
        keys = [(0.0, {}, 0.0), (0.4, up, 0.0), (0.55, hit, 0.0), (0.8, hit, 0.0), (1.0, {}, 0.0)]
    for i in range(12):
        d, _ = _keyed(keys, i / 11)
        out.append((d, _stand(m, d), 0.0))
    return out, 14, False


# --------------------------------------------------------------------------- in a wheelchair

# --------------------------------------------------------------------------- fists and feet (side-scrolling brawls)

def _brawl_keys(kind):
    """[(time, pose, dy)] of a move, and its frames: from the guard, and back to it."""
    legs = _legs(-0.38, 0.42, 0.30, 0.38)                # the left foot forward, the knees soft
    fists = {"upper_arm_l": (-0.95, 0.0, -0.05), "lower_arm_l": (-1.75, 0.0, 0.0),
             "upper_arm_r": (-0.60, 0.0, 0.05), "lower_arm_r": (-2.05, 0.0, 0.0)}
    guard = dict(legs, **fists, spine=(0.10, 0.25, 0.0), head=(-0.05, -0.22, 0.0))
    if kind == "jab":
        out = dict(guard, spine=(0.20, -0.30, 0.0), head=(-0.15, 0.25, 0.0), upper_arm_l=(-1.62, 0.0, 0.0),
                   lower_arm_l=(-0.04, 0.0, 0.0))
        return [(0.0, guard, 0.0), (0.35, out, 0.0), (0.6, out, 0.0), (1.0, guard, 0.0)], 6
    if kind == "cross":
        back = dict(guard, spine=(0.05, -0.35, 0.0), upper_arm_r=(-0.2, 0.0, -0.1))
        out = dict(guard, spine=(0.28, 0.75, 0.0), head=(-0.2, -0.65, 0.0), upper_arm_r=(-1.68, 0.0, 0.0),
                   lower_arm_r=(-0.03, 0.0, 0.0), **_legs(-0.62, 0.75, 0.55, 0.15))
        return [(0.0, guard, 0.0), (0.22, back, 0.0), (0.5, out, 0.0), (0.68, out, 0.0), (1.0, guard, 0.0)], 7
    if kind == "uppercut":
        low = dict(guard, spine=(0.45, 0.45, 0.0), upper_arm_r=(0.35, 0.0, -0.05), lower_arm_r=(-1.5, 0.0, 0.0),
                   **_legs(-0.95, 1.35, -0.35, 1.25))
        up = dict(guard, spine=(-0.22, 0.65, 0.0), head=(-0.15, -0.5, 0.0), upper_arm_r=(-2.75, 0.0, 0.0),
                  lower_arm_r=(-0.35, 0.0, 0.0), **_legs(-0.15, 0.1, 0.22, 0.05))
        return [(0.0, guard, 0.0), (0.28, low, 0.0), (0.55, up, 0.03), (0.75, up, 0.02), (1.0, guard, 0.0)], 9
    if kind == "high_kick":
        lift = dict(guard, spine=(0.0, -0.2, 0.0), **_legs(-0.05, 0.25, -1.25, 1.9))
        out = dict(guard, spine=(-0.42, -0.45, 0.0), head=(0.25, 0.4, 0.0), upper_arm_r=(0.35, 0.0, -0.3),
                   lower_arm_r=(-0.6, 0.0, 0.0), **_legs(0.05, 0.15, -1.85, 0.12, False))
        return [(0.0, guard, 0.0), (0.28, lift, 0.0), (0.5, out, 0.0), (0.68, out, 0.0), (0.84, lift, 0.0),
                (1.0, guard, 0.0)], 9
    if kind == "flying_kick":
        tuck = dict(guard, **_legs(-1.1, 1.9, -1.0, 1.8, False))
        out = dict(guard, spine=(-0.25, -0.35, 0.0), head=(0.15, 0.3, 0.0), upper_arm_l=(-0.7, 0.0, 0.5),
                   lower_arm_l=(-0.9, 0.0, 0.0), upper_arm_r=(0.5, 0.0, -0.5), lower_arm_r=(-0.5, 0.0, 0.0),
                   **_legs(-0.85, 2.05, -1.62, 0.08, False))
        return [(0.0, tuck, 0.0), (0.5, out, 0.0), (1.0, out, 0.0)], 5
    if kind == "grab":
        out = dict(guard, spine=(0.18, 0.0, 0.0), head=(-0.1, 0.0, 0.0), **_both(-1.45, -0.35, 0.18))
        return [(0.0, guard, 0.0), (0.5, out, 0.0), (1.0, out, 0.0)], 5
    if kind == "heave":                                  # from the grab: up and over, to throw them behind
        hold = dict(guard, spine=(0.18, 0.0, 0.0), **_both(-1.45, -0.35, 0.18))
        low = dict(guard, spine=(0.5, 0.0, 0.0), head=(-0.3, 0.0, 0.0), **_both(-1.3, -0.5, 0.18),
                   **_legs(-1.0, 1.4, -0.75, 1.4))
        over = dict(guard, spine=(-0.45, 0.0, 0.0), head=(-0.2, 0.0, 0.0), **_both(-3.0, -0.25, 0.18),
                    **_legs(-0.2, 0.25, 0.1, 0.3))
        return [(0.0, hold, 0.0), (0.25, low, 0.0), (0.6, over, 0.0), (0.8, over, 0.0), (1.0, guard, 0.0)], 9
    if kind == "guard":
        up = dict(guard, spine=(0.13, 0.25, 0.0), **_legs(-0.46, 0.60, 0.24, 0.56))
        return [(0.0, guard, 0.0), (0.5, up, 0.0), (1.0, guard, 0.0)], 6
    raise ValueError(kind)


def _brawl_frames(kind, m):
    """[(rotations, dy, dz)], fps, loop for a move of a fist fight."""
    H, out = m.meta["height"], []
    if kind == "advance":                                # a walk with the fists up
        up = {"upper_arm_l": (-0.95, 0.0, -0.05), "lower_arm_l": (-1.75, 0.0, 0.0),
              "upper_arm_r": (-0.60, 0.0, 0.05), "lower_arm_r": (-2.05, 0.0, 0.0), "spine": (0.10, 0.20, 0.0),
              "head": (-0.05, -0.18, 0.0)}
        for i in range(8):
            d = dict(_gait(i / 8, 0.50, 0.85, 0.0, 0.0, 0.0, {}), **up)
            k = 0.06 * math.sin(TAU * i / 8)
            d["upper_arm_l"], d["upper_arm_r"] = (-0.95 + k, 0.0, -0.05), (-0.60 - k, 0.0, 0.05)
            out.append((d, _stand(m, d), 0.0))
        return out, 12, True
    keys, n = _brawl_keys(kind)
    air = kind == "flying_kick"
    loop = kind == "guard"
    for i in range(n):
        d, dy = _keyed(keys, i / (n if loop else n - 1))
        # (a kick stands on the left foot)
        on = {k: v for k, v in d.items() if not k.endswith("_r")} if kind == "high_kick" else d
        out.append((d, dy * H if air else _stand(m, on) + dy * H, 0.0))
    return out, 8 if loop else 18, loop


def seat_in(m, chair):
    """Sit figure m in a wheelchair (items/mobility): the chair becomes part of it, and every clip of
    figure.clips then plays seated, walk and run pushing the wheels round."""
    seat = asm.socket_matrix(chair, "seat")[1][3]
    high = seat + m.meta["legs"][3] * 0.55
    for name, part in chair.parts.items():
        part = copy.copy(part)
        if part.parent is None:
            part.parent = "hips"
            part.offset = (part.offset[0], part.offset[1] - high, part.offset[2])
        else:
            part.parent = "chair/" + part.parent
        m.parts["chair/" + name] = part
    m.meta["seated"] = round(high, 4)
    m.meta["wheel_radius"] = chair.meta["wheel_radius"]
    asm.sockets(m)["base"]["pos"] = [0.0, round(-high, 5), 0.0]     # the ground under the chair
    rots = dict(hold_pose(m.meta["style"], m.meta["hold"]), **_seated_legs())
    return set_pose(m, rots, high - _hip_y(m))


_WHEEL_TURN = math.radians(240)     # each push turns the wheels this far (their spokes stand 30 degrees apart)


def _seated_frames(kind, m, holds):
    """A clip as it goes in a wheelchair: the arms, back and head do what they do standing."""
    dy = m.meta["seated"] - _hip_y(m)
    legs = _seated_legs()
    out = []
    if kind in ("walk", "run"):
        lean = 0.1 if kind == "walk" else 0.24
        for i in range(12):
            t = i / 12
            push = _ease(t / 0.55) if t < 0.55 else 1.0 - _ease((t - 0.55) / 0.45)  # forward on the rim, back over it
            lift = 0.0 if t < 0.55 else math.sin(math.pi * (t - 0.55) / 0.45)
            x, e = 0.45 - 1.0 * push, -1.15 + 0.55 * push - 0.25 * lift
            d = dict(legs, spine=(lean * (0.4 + 0.6 * push), 0.0, 0.0), head=(-lean * 0.6, 0.0, 0.0),
                     upper_arm_l=(x, 0.0, 0.2 + 0.1 * lift), lower_arm_l=(e, 0.0, 0.0),
                     upper_arm_r=(x, 0.0, -0.2 - 0.1 * lift), lower_arm_r=(e, 0.0, 0.0))
            out.append((d, dy, 0.0))
        return out, 12 if kind == "walk" else 20, True
    if kind == "die":           # slumped forward
        end = dict(legs, spine=(0.55, 0.0, 0.0), chest=(0.35, 0.0, 0.0), neck=(0.3, 0.0, 0.0), head=(0.3, 0.0, 0.1),
                   upper_arm_l=(-0.7, 0.0, 0.1), upper_arm_r=(-0.7, 0.0, -0.1))
        return [(_keyed([(0.0, legs, 0.0), (0.7, end, 0.0), (1.0, end, 0.0)], i / 11)[0], dy, 0.0)
                for i in range(12)], 12, False
    frames, fps, loop = _clip_frames(kind, m, holds)
    for d, _, _ in frames:
        d = {b: r for b, r in d.items() if b != "hips" and not b.startswith(("upper_leg", "lower_leg", "foot"))}
        out.append((dict(d, **legs), dy, 0.0))
    return out, fps, loop


WORK_CLIPS = ["mine", "hoe", "hammer", "plant", "tend", "milk", "shear", "water", "grind", "stir", "carry", "push"]
PLATFORM_CLIPS = ["jump", "fall", "climb", "crouch"]    # for side-scrollers (procibattle.platformer)
SEATED_CLIPS = ["ride", "ride_fast", "sit"]              # the origin at the seat: drop it on a "seat" socket
# swimming, diving, ladders, walls, ropes and ledges (see _move_frames for where each one's origin is)
MOVE_CLIPS = ["swim", "tread", "swim_under", "dive", "ladder_up", "ladder_down", "ladder_idle", "climb_wall", "rope",
              "hang", "shimmy", "mantle"]
# how fast (m/s, for a 1.75 m figure: scaled by its height) a moving clip goes along its way: forward
# (+Z) in the water, up a ladder, wall or rope (down for ladder_down), sideways (+X) for shimmy
MOVE_SPEED = {"swim": 1.1, "swim_under": 0.8, "ladder_up": 0.5, "ladder_down": 0.6, "climb_wall": 0.25, "rope": 0.45,
              "shimmy": 0.35}
_OWN_ARMS = {"wave", "carry", "push", "fall", "climb", "ride", "ride_fast", "sit"} | set(MOVE_CLIPS)  # own arms
_OWN_ARMS |= set(SPORT_CLIPS) | set(PLAY_CLIPS)
PEOPLE_CLIPS = ["talk", "sit_talk", "phone", "read", "cheer", "clap", "point", "shrug", "think", "dance", "skip"]
HERO_CLIPS = ["hero_pose", "hover", "fly", "dash", "landing", "blast", "slam"]
HERO_CONTACT = {"landing": 4, "blast": 6, "slam": 6}    # when the power leaves the hands, or the ground shakes
# a fist fight, to be seen from the side: each begins and ends in the guard ("floored" is "die"; get up backwards)
BRAWL_CLIPS = ["guard", "advance", "jab", "cross", "uppercut", "high_kick", "flying_kick", "grab", "heave"]
BRAWL_CONTACT = {"jab": 2, "cross": 3, "uppercut": 5, "high_kick": 4, "flying_kick": 2, "grab": 2, "heave": 5}
TRAVEL_SPEED = dict(MOVE_SPEED, skip=1.9, dash=11.0, fly=16.0)
_OWN_ARMS |= (set(PEOPLE_CLIPS) - {"skip"}) | set(HERO_CLIPS) | set(BRAWL_CLIPS)
FIGHT_CLIPS = {"attack", "hit", "die", "cast"} | set(HERO_CLIPS) | set(BRAWL_CLIPS)

CLIPS = (["idle", "walk", "run", "sneak", "attack", "hit", "die", "wave", "cast", "work"] + WORK_CLIPS + PLATFORM_CLIPS
         + SEATED_CLIPS + MOVE_CLIPS + SPORT_CLIPS + PLAY_CLIPS + PEOPLE_CLIPS + HERO_CLIPS + BRAWL_CLIPS)
BASE_CLIPS = ["idle", "walk", "run", "attack", "hit", "die"]


def clips_for(age, kinds):
    """The clips of `kinds` that suit an age: the YOUNG don't fight, get hurt or die; they wave, cheer,
    skip and sit instead."""
    if age not in YOUNG:
        return list(dict.fromkeys(kinds))
    return list(dict.fromkeys([k for k in kinds if k not in FIGHT_CLIPS] + ["wave", "cheer", "skip", "sit"]))


def clips(m, kinds=BASE_CLIPS):
    """Animation clips of a built figure: rigid frames that share its meshes. The YOUNG get none of the
    FIGHT_CLIPS, asked for or not."""
    if m.meta.get("age") in YOUNG:
        kinds = [k for k in kinds if k not in FIGHT_CLIPS]
    holds = m.meta["hold"]
    base = hold_pose(m.meta["style"], holds)
    out = {}
    for kind in kinds:
        seated = "seated" in m.meta
        frames, fps, loop = (_seated_frames if seated else _clip_frames)(kind, m, holds)
        models = []
        for d, dy, dz in frames:
            if kind in _OWN_ARMS or seated and kind in ("walk", "run"):  # waving, carrying, pushing arms let go
                rots = dict(base, **d)
            else:
                rots = dict(base)
                for bone, r in d.items():
                    rots[bone] = _plus(rots.get(bone, (0.0, 0.0, 0.0)), r)
            models.append(_frame(m, rots, dy, dz))
        if seated and kind in ("walk", "run"):
            for i, f in enumerate(models):
                for wheel in ("chair/wheel_l", "chair/wheel_r"):
                    f.parts[wheel].rot = (_WHEEL_TURN * i / len(models), 0.0, 0.0)
        elif kind == "die" and not seated:  # lift the fall so the head (or a hat) ends on the ground, not under it
            low = models[-1].world_mesh().bounds()[0][1]
            for f in models:
                fall = -f.parts["hips"].rot[0] / (math.pi / 2)
                x, y, z = f.parts["hips"].offset
                f.parts["hips"].offset = (x, y - low * fall, z)
        elif kind == "landing":             # kneeling on whatever is lowest
            for f in models:
                x, y, z = f.parts["hips"].offset
                f.parts["hips"].offset = (x, y - min(0.0, f.world_mesh().bounds()[0][1]), z)
        out[kind] = {"models": models, "fps": fps, "loop": loop, "rigid": True}
        if kind in TRAVEL_SPEED:
            out[kind]["speed"] = round(TRAVEL_SPEED[kind] * m.meta["height"] / 1.75, 3)
        if seated and kind in ("walk", "run"):
            out[kind]["speed"] = round(_WHEEL_TURN * m.meta["wheel_radius"] * fps / len(models), 3)
        if kind in SPORT_CONTACT or kind in HERO_CONTACT or kind in BRAWL_CONTACT:
            out[kind]["contact"] = {**SPORT_CONTACT, **HERO_CONTACT, **BRAWL_CONTACT}[kind]
        if kind.startswith("golf"):
            out[kind]["ball"] = [0.0, 0.0, round(GOLF_BALL * m.meta["height"], 3)]
    return out
