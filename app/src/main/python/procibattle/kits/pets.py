"""Companion pets and their gear, in the "alien" atlas:

  pets/pet   dogs (retriever, shepherd, terrier, hound, herder, bulldog,
             dachshund), cats (shorthair, longhair, pointed), small pets
             (rabbit, guinea pig, hamster, ferret), a tortoise and birds
             (parrot, budgie). `coat` picks the colouring (any: one of the
             kind's), `collar` puts a collar with a plain tag on the dogs
             and cats, `size` scales it.
  pets/gear  dog bed, cat bed, food bowl, water bowl, kennel, scratching
             post, cat tree, hamster cage (its wheel spins), rabbit hutch,
             bird perch, birdcage, aquarium (its fish swim), litter tray,
             ball, chew bone and lead

The four-legged pets have procibattle.beast's clips (idle, walk, run,
attack, hit, die, eat) and a companion's (beast.PET: sit, lie, sleep, beg,
play, wag, scratch, sniff) and swim; the tortoise walks, eats, hides and
dies; birds fly (they hover at a shoulder's height: walk and run are their
flight) and have the beast flyer's clips.

meta["pet"] holds what a game needs to keep one at heel: how far behind
it follows, its walk and run speeds (m/s), its size class, and its sounds
(procibattle.foley names: bark, whine, meow, purr, chirp, squawk, squeak,
hiss) for alert, attack, hurt, die and happy. Models face +Z standing on
y = 0; gear has meta height and footprint. Standard library only.
"""

import copy
import math

from .. import beast
from .. import assembly as asm
from ..mesh import Mesh, Model, box, cylinder, rot_x, rot_z, scale, sphere, translate
from ..registry import Param, register
from . import houses as H
from .items import hoop

LAYOUT = "alien"
TAU = 2 * math.pi

_DOG = dict(length=0.8, shoulder=0.58, chest=(0.15, 0.19), hips=(0.13, 0.15), tuck=0.25, neck=0.2, neck_r=0.07,
            neck_angle=0.75, head=0.2, head_r=0.075, snout=0.12, snout_r=0.045, leg_r=0.04, paw=0.055,
            stance="digitigrade", ears="floppy", ear=0.09, tail="bushy", tail_len=0.4, tail_r=0.035, tail_lift=-0.4,
            tail_curl=0.2, fangs=False, skin="paint_black", eyes="eye_black", feet="claw", mouth="maw")
_CAT = dict(length=0.45, shoulder=0.26, chest=(0.07, 0.085), hips=(0.065, 0.075), tuck=0.3, neck=0.1, neck_r=0.04,
            neck_angle=0.7, head=0.09, head_r=0.045, snout=0.03, snout_r=0.03, leg_r=0.02, paw=0.028,
            stance="digitigrade", ears="pointy", ear=0.045, tail="thin", tail_len=0.32, tail_r=0.018, tail_lift=0.35,
            tail_curl=-0.25, fangs=False, skin="flesh_pale", eyes="eye_green", feet="claw", mouth="maw")
_SMALL = dict(stance="digitigrade", fangs=False, skin="flesh_pale", eyes="eye_black", feet="claw", mouth="maw",
              tuck=0.1, neck_angle=0.4)

# kind: (group, Quad spec, coats [(coat, belly)], follow distance (m), size class)
PETS = {
    "retriever": ("dog", dict(_DOG), [("fur_golden", "fur_cream"), ("fur_cream", "fur_white"),
                                      ("fur_black", "fur_black"), ("fur_chocolate", "fur_chocolate")], 1.4, "large"),
    "shepherd": ("dog", dict(_DOG, length=0.85, shoulder=0.62, ears="pointy", ear=0.1, snout=0.15, tail_lift=-0.7),
                 [("fur_tawny", "fur_cream"), ("fur_black", "fur_black"), ("fur_sand", "fur_cream")], 1.5, "large"),
    "terrier": ("dog", dict(_DOG, length=0.45, shoulder=0.3, chest=(0.08, 0.1), hips=(0.075, 0.085), neck=0.11,
                            neck_r=0.045, head=0.13, head_r=0.05, snout=0.07, snout_r=0.03, leg_r=0.025, paw=0.035,
                            ears="small", ear=0.05, tail="thin", tail_len=0.15, tail_r=0.02, tail_lift=0.9,
                            tail_curl=0.0),
                [("fur_white", "fur_white"), ("fur_brown", "fur_cream"), ("fur_tawny", "fur_cream")], 1.0, "small"),
    "hound": ("dog", dict(_DOG, length=0.78, shoulder=0.55, ear=0.14, tail="thin", tail_len=0.42, tail_r=0.025,
                          tail_lift=0.2, tail_curl=-0.1, snout=0.15),
              [("fur_patched", "fur_white"), ("fur_tawny", "fur_cream"), ("fur_brown", "fur_white")], 1.4, "large"),
    "herder": ("dog", dict(_DOG, length=0.7, shoulder=0.52, ears="pointy", ear=0.08, snout=0.13, snout_r=0.035,
                           tail_len=0.42),
               [("fur_merle", "fur_white"), ("fur_black", "fur_white"), ("fur_red", "fur_white")], 1.3, "medium"),
    "bulldog": ("dog", dict(_DOG, length=0.5, shoulder=0.36, chest=(0.16, 0.17), hips=(0.12, 0.13), tuck=0.1,
                            neck=0.08, neck_r=0.09, head=0.16, head_r=0.09, snout=0.04, snout_r=0.06, leg_r=0.045,
                            paw=0.05, stance="straight", ears="round", ear=0.04, tail="thin", tail_len=0.08,
                            tail_r=0.02, tail_lift=-0.6),
                [("fur_brindle", "fur_white"), ("fur_white", "fur_white"), ("fur_patched", "fur_white")], 1.1,
                "medium"),
    "dachshund": ("dog", dict(_DOG, length=0.55, shoulder=0.22, chest=(0.08, 0.09), hips=(0.07, 0.08), tuck=0.05,
                              neck=0.12, neck_r=0.04, head=0.15, head_r=0.045, snout=0.1, snout_r=0.03, leg_r=0.025,
                              paw=0.035, stance="straight", ear=0.08, tail="thin", tail_len=0.22, tail_r=0.02,
                              tail_lift=-0.2),
                  [("fur_chocolate", "fur_chocolate"), ("fur_red", "fur_red"), ("fur_black", "fur_tawny")], 1.0,
                  "small"),
    "cat_shorthair": ("cat", dict(_CAT), [("fur_tabby", "fur_cream"), ("fur_grey", "fur_white"),
                                          ("fur_black", "fur_black"), ("fur_red", "fur_cream"),
                                          ("fur_calico", "fur_white"), ("fur_white", "fur_white")], 1.0, "small"),
    "cat_longhair": ("cat", dict(_CAT, chest=(0.085, 0.1), hips=(0.08, 0.09), neck_r=0.055, tail="bushy",
                                 tail_r=0.03, tail_lift=-0.2, tail_curl=0.15, mane=True),
                     [("fur_cream", "fur_white"), ("fur_silver", "fur_white"), ("fur_white", "fur_white"),
                      ("fur_calico", "fur_white")], 1.0, "small"),
    "cat_pointed": ("cat", dict(_CAT, length=0.48, ear=0.055, eyes="eye_glow"), [("fur_points", "fur_cream")], 1.0,
                    "small"),
    "rabbit": ("small", dict(_SMALL, length=0.32, shoulder=0.17, chest=(0.075, 0.08), hips=(0.085, 0.095),
                             neck=0.05, neck_r=0.045, head=0.09, head_r=0.045, snout=0.03, snout_r=0.03,
                             leg_r=0.022, paw=0.045, ears="long", ear=0.11, tail="bushy", tail_len=0.04,
                             tail_r=0.03, tail_lift=0.6, tail_curl=0.0),
               [("fur_white", "fur_white"), ("fur_brown", "fur_cream"), ("fur_grey", "fur_white"),
                ("fur_patched", "fur_white"), ("fur_sand", "fur_cream")], 0.8, "small"),
    "guinea_pig": ("small", dict(_SMALL, length=0.2, shoulder=0.09, chest=(0.06, 0.06), hips=(0.065, 0.065),
                                 neck=0.04, neck_r=0.034, head=0.075, head_r=0.045, snout=0.025, snout_r=0.028,
                                 leg_r=0.012, paw=0.02, stance="straight", ears="round", ear=0.02, tail=None),
                   [("fur_patched", "fur_white"), ("fur_brown", "fur_cream"), ("fur_cream", "fur_white")], 0.6,
                   "tiny"),
    "hamster": ("small", dict(_SMALL, length=0.12, shoulder=0.06, chest=(0.04, 0.04), hips=(0.045, 0.045),
                              neck=0.025, neck_r=0.025, head=0.05, head_r=0.033, snout=0.015, snout_r=0.018,
                              leg_r=0.008, paw=0.013, stance="straight", ears="round", ear=0.015, tail=None),
                [("fur_sand", "fur_white"), ("fur_golden", "fur_white"), ("fur_cream", "fur_white"),
                 ("fur_patched", "fur_white")], 0.5, "tiny"),
    "ferret": ("small", dict(_SMALL, length=0.4, shoulder=0.12, chest=(0.045, 0.05), hips=(0.045, 0.05), tuck=0.0,
                             neck=0.08, neck_r=0.035, head=0.07, head_r=0.032, snout=0.035, snout_r=0.02,
                             leg_r=0.014, paw=0.022, stance="straight", ears="round", ear=0.02, tail="thin",
                             tail_len=0.2, tail_r=0.018, tail_lift=-0.15, tail_curl=0.05),
               [("fur_sand", "fur_cream"), ("fur_points", "fur_cream"), ("fur_chocolate", "fur_cream")], 0.8, "tiny"),
    "tortoise": ("tortoise", dict(_SMALL, length=0.3, shoulder=0.085, chest=(0.07, 0.05), hips=(0.07, 0.05), tuck=0.0,
                                  neck=0.08, neck_r=0.025, neck_angle=0.3, head=0.06, head_r=0.028, snout=0.02,
                                  snout_r=0.02, leg_r=0.028, paw=0.035, stance="straight", ears=None, tail="thin",
                                  tail_len=0.04, tail_r=0.015, tail_lift=-0.3, hooves=True, feet="horn"),
                 [("hide_olive", "hide_olive"), ("hide_brown", "hide_ash"), ("scales_sand", "scales_sand")], 0.6,
                 "small"),
    "parrot": ("bird", dict(body=(0.06, 0.06, 0.12), head=0.05, span=0.55, chord=0.15, hover=1.55, wing="bird",
                            ears=0.0, beak=0.04, tail=0.22, fangs=False, eyes="eye_black", beak_mat="horn",
                            feet="claw"),
               [("feathers_green", None), ("feathers_blue", None), ("feathers_grey", None),
                ("feathers_yellow", None)], 0.6, "small"),
    "budgie": ("bird", dict(body=(0.03, 0.03, 0.06), head=0.026, span=0.3, chord=0.08, hover=1.45, wing="bird",
                            ears=0.0, beak=0.012, tail=0.1, fangs=False, eyes="eye_black", beak_mat="horn",
                            feet="claw"),
               [("feathers_green", None), ("feathers_yellow", None), ("feathers_blue", None)], 0.5, "tiny"),
}
KINDS = list(PETS)
COATS = sorted({c for p in PETS.values() for c, _ in p[2]})
VOICE = {"dog": ("bark", "growl", "whine", "whine", "bark"), "cat": ("meow", "hiss", "meow", "hiss", "purr"),
         "small": ("squeak", "squeak", "squeak", "squeak", "squeak"),
         "tortoise": ("hiss", "hiss", "hiss", "hiss", "grunt"),
         "bird": ("squawk", "squawk", "chirp", "squawk", "chirp")}
PITCH = {"large": 0.85, "medium": 1.0, "small": 1.35, "tiny": 1.8}


def _rng(*key):
    return H.rng_for("pets", *key)


def _collar(m, rng):
    """A band round the neck's base with a buckle and a round, blank tag."""
    neck = m.parts["neck"]
    r = max(neck.mesh.bounds()[1][0], 0.02) * 1.08
    colour = rng.pick(["cloth_red", "cloth_blue", "cloth_green", "leather", "cloth_purple", "cloth_orange"])
    z = m.meta.get("neck_len", 0.0) * 0.15
    neck.mesh.merge(hoop(r, r * 0.16, colour, 0.0, 12, "z", (0.0, 0.0, z), 1.1))
    neck.mesh.merge(sphere(r * 0.18, "brass", 3, 6, center=(0.0, r * 1.05, z)))  # the buckle
    tag = cylinder(r * 0.32, r * 0.32, r * 0.06, rng.pick(["brass", "silver", "gold"]), 10, "z")
    neck.mesh.merge(tag.transformed(translate(0.0, -r * 1.42, z + r * 0.05)))
    neck.mesh.merge(hoop(r * 0.12, r * 0.03, "steel", 0.0, 6, "z", (0.0, -r * 1.1, z + r * 0.02)))


def pet(variant="retriever", seed=0, coat="any", collar=True, size=1.0):
    group, spec, coats, follow, cls = PETS[variant]
    rng = _rng("one", variant, seed)
    pick = [c for c in coats if c[0] == coat] if coat != "any" else []
    skin, belly = pick[0] if pick else (rng.pick(coats) if coat == "any" else (coat, coat))
    k = size * (1.0 if not seed else rng.uniform(0.92, 1.08))
    name = f"{variant}_{seed}"
    if group == "bird":
        s = beast.Flyer(**dict(spec, coat=skin, wing_mat=skin)).scaled(k)
        s.hover = spec["hover"]  # at a shoulder's height whatever its size
        m = beast.flyer(s, name)
        beast.place(m, "floor")
    else:
        q = beast.Quad(**dict(spec, coat=skin, belly=belly or skin)).scaled(k)
        m = beast.quadruped(q, name)
        if group == "tortoise":  # a domed shell over the body, the scutes' rim low round it
            cy, w = q.chest[1], q.length * 0.45  # the shell's half width, wider than the legs
            body = m.parts["body"].mesh
            body.merge(sphere(1.0, "tortoise_shell", 4, 12, (0.0, -cy * 0.2, 0.0),
                              (w, cy * 3.0, q.length * 0.58), hemisphere=True))
            body.merge(cylinder(w * 1.04, w * 1.04, cy * 0.3, "tortoise_shell", 14, "y",
                                (0.0, -cy * 0.1, 0.0)).transformed(scale(1.0, 1.0, q.length * 0.58 / (w * 1.04))))
        m.meta["neck_len"] = q.neck
        if collar and group in ("dog", "cat"):
            _collar(m, rng)
        beast.place(m, "feet", beast._feet(m))
    (x0, _, z0), (x1, y1, z1) = m.world_mesh().bounds()
    m.meta.update(height=round(y1, 4), footprint=[round(x1 - x0, 3), round(z1 - z0, 3)], atlas=LAYOUT,
                  kind="creature", creature=variant)
    m.meta["rest"] = {n: p.rot for n, p in m.parts.items() if p.rot != beast.ZERO}
    pitch = PITCH[cls]
    names = VOICE[group]
    m.meta["voice"] = {w: (n, pitch) for w, n in zip(("alert", "attack", "hurt", "die"), names[:4])}
    m.meta["pet"] = {"group": group, "follow": round(follow * k, 2), "walk_speed": m.meta["walk_speed"],
                     "run_speed": m.meta["run_speed"], "size": cls, "coat": skin,
                     "sounds": dict(m.meta["voice"], happy=(names[4], pitch))}
    return m


def _tortoise_frames(m):
    """The tortoise's own clips: a slow walk, eating, hiding in its shell (head and legs drawn in)."""
    out = beast.clips(m, ["idle", "walk", "eat", "hit", "die"])
    w = out["walk"]
    w["fps"] = beast.FPS // 3  # a third of the pace
    hide = []
    for i in range(10):
        e = beast._ease(min(1.0, i / 6))
        r = {"neck": (0.9 * e, 0.0, 0.0), "head": (0.5 * e, 0.0, 0.0)}
        for leg in m.meta["legs"]:
            r[f"lower_{leg}"] = (0.0, 0.0, 0.0)
            r[f"upper_{leg}"] = (0.0, 0.0, (0.5 if leg.endswith("l") else -0.5) * e)
        hide.append(beast.place(beast.pose(m, r, {"neck": (0.0, 0.0, -m.meta["neck_len"] * 0.8 * e)}), "all"))
    out["hide"] = {"models": hide, "fps": beast.FPS, "loop": False, "rigid": True}
    return out


def pet_clips(variant, seed=0, **params):
    m = pet(variant, seed, **params)
    group = PETS[variant][0]
    if group == "bird":
        return beast.clips(m)
    if group == "tortoise":
        return _tortoise_frames(m)
    return beast.clips(m, beast.CLIPS + beast.GRAZE + beast.PET + beast.SWIM)


# --------------------------------------------------------------------------- gear

GEAR = ["dog_bed", "cat_bed", "food_bowl", "water_bowl", "kennel", "scratching_post", "cat_tree", "hamster_cage",
        "hutch", "perch", "birdcage", "aquarium", "litter_tray", "ball", "chew_bone", "lead"]


def _bowl(mesh, r, h, mat, fill=None, at=(0.0, 0.0, 0.0)):
    x, y, z = at
    mesh.merge(cylinder(r * 0.8, r, h, mat, 16, "y", (x, y + h / 2, z)))
    mesh.merge(hoop(r * 0.97, h * 0.12, mat, y + h, 16, "y", (x, 0.0, z)))
    if fill:
        mesh.merge(cylinder(r * 0.88, r * 0.88, 0.004, fill, 16, "y", (x, y + h * 0.75, z)))


def _bars(mesh, w, d, y0, y1, gap, mat="steel", r=0.003, x0=0.0, z0=0.0):
    """Upright wire bars round a w x d box from y0 to y1."""
    for side in range(4):
        span = w if side < 2 else d
        n = max(2, int(span / gap))
        for i in range(n + 1):
            t = -span / 2 + span * i / n
            if side < 2:
                x, z = x0 + t, z0 + (d / 2 if side == 0 else -d / 2)
            else:
                x, z = x0 + (w / 2 if side == 2 else -w / 2), z0 + t
            mesh.merge(cylinder(r, r, y1 - y0, mat, 4, "y", (x, (y0 + y1) / 2, z)))
    for y in (y0, y1, (y0 + y1) / 2):
        mesh.merge(box(w, r * 2, r * 2, mat, center=(x0, y, z0 + d / 2)))
        mesh.merge(box(w, r * 2, r * 2, mat, center=(x0, y, z0 - d / 2)))
        mesh.merge(box(r * 2, r * 2, d, mat, center=(x0 + w / 2, y, z0)))
        mesh.merge(box(r * 2, r * 2, d, mat, center=(x0 - w / 2, y, z0)))


def _gable(mesh, w, d, y, rise, mat, over=0.05):
    """A pitched roof over a w x d box whose walls end at y, its ridge along z."""
    half = w / 2 + over
    slope = math.hypot(half, rise)
    a = math.atan2(rise, half)
    for s in (1, -1):
        slab = box(slope, 0.02, d + over * 2, mat, center=(0.0, 0.0, 0.0))
        mesh.merge(slab.transformed(rot_z(-s * a)).transformed(translate(s * half / 2, y + rise / 2, 0.0)))


def gear(variant="dog_bed", seed=0):
    rng = _rng("gear", variant, seed)
    m = H.model(f"{variant}_{seed}", "prop", LAYOUT)
    mesh = Mesh()
    if variant == "dog_bed":  # a round cushion inside a padded rim
        r = rng.uniform(0.38, 0.5)
        fabric = rng.pick(["pet_fleece", "cloth_red", "cloth_brown", "cloth_teal"])
        mesh.merge(cylinder(r, r, 0.06, "canvas", 20, "y", (0.0, 0.03, 0.0)))
        mesh.merge(cylinder(r * 0.8, r * 0.8, 0.05, "pet_fleece", 20, "y", (0.0, 0.085, 0.0)))
        mesh.merge(hoop(r * 0.9, 0.08, fabric, 0.12, 20, "y"))
    elif variant == "cat_bed":  # a covered cave bed with a round doorway
        r = 0.24
        mesh.merge(cylinder(r, r, 0.04, "pet_fleece", 16, "y", (0.0, 0.02, 0.0)))
        shell = sphere(r, rng.pick(["cloth_purple", "cloth_tan", "cloth_teal", "carpet_post"]), 6, 14,
                       (0.0, 0.03, 0.0), (1.0, 1.15, 1.0), hemisphere=True)
        door = (0.0, 0.11, r)
        shell.tris = [t for t in shell.tris
                      if math.dist(tuple(sum(p[i] for p in t[:3]) / 3 for i in range(3)), door) > 0.11]
        mesh.merge(shell)
        mesh.merge(hoop(0.11, 0.015, "pet_fleece", 0.0, 12, "z", (0.0, 0.12, r * 0.88)))
    elif variant in ("food_bowl", "water_bowl"):
        _bowl(mesh, 0.1, 0.06, rng.pick(["steel", "plastic_teal", "cloth_red"]) if variant == "food_bowl" else "steel",
              "kibble" if variant == "food_bowl" else "glass")
    elif variant == "kennel":  # a wooden dog house: plank walls, a round-topped doorway, a pitched roof
        w, d, h = 0.8, 1.0, 0.7
        wood = rng.pick(["wood_light", "dark_wood", "logs"])
        mesh.merge(box(w, 0.06, d, "dark_wood", center=(0.0, 0.03, 0.0)))
        for s in (1, -1):
            mesh.merge(box(0.04, h, d, wood, center=(s * (w / 2 - 0.02), 0.06 + h / 2, 0.0)))
        mesh.merge(box(w, h, 0.04, wood, center=(0.0, 0.06 + h / 2, -d / 2 + 0.02)))
        dw, dh = 0.38, 0.46
        for s in (1, -1):  # the front wall either side of the door, and above it
            mesh.merge(box((w - dw) / 2, h, 0.04, wood,
                           center=(s * (dw / 2 + (w - dw) / 4), 0.06 + h / 2, d / 2 - 0.02)))
        mesh.merge(box(dw, h - dh, 0.04, wood, center=(0.0, 0.06 + dh + (h - dh) / 2, d / 2 - 0.02)))
        rise = 0.32
        for z in (d / 2 - 0.02, -d / 2 + 0.02):  # the gable ends
            tri = Mesh()
            tri.poly([(-w / 2, 0.06 + h, z), (w / 2, 0.06 + h, z), (0.0, 0.06 + h + rise, z)], wood,
                     outward=(0.0, 0.0, 1.0 if z > 0 else -1.0))
            mesh.merge(tri)
        _gable(mesh, w, d, 0.06 + h, rise, rng.pick(["roof_tile", "roof_metal", "thatch"]))
        _bowl(mesh, 0.1, 0.06, "steel", "glass", (0.25, 0.0, d / 2 + 0.25))
        m.add("body", mesh)
        asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h + 0.06, d / 2))
        return _gear_finish(m)
    elif variant in ("scratching_post", "cat_tree"):
        base = 0.45 if variant == "scratching_post" else 0.6
        mesh.merge(box(base, 0.05, base, "carpet_post", center=(0.0, 0.025, 0.0)))
        levels = [(0.0, 0.0, 0.7)] if variant == "scratching_post" else [(-0.12, -0.1, 0.55), (0.12, 0.1, 1.05),
                                                                          (-0.1, 0.05, 1.45)]
        y0 = 0.05
        for x, z, top in levels:
            mesh.merge(cylinder(0.05, 0.05, top - y0, "rope", 10, "y", (x, (top + y0) / 2, z)))
            mesh.merge(box(0.32, 0.04, 0.32, "carpet_post", center=(x, top + 0.02, z)))
            y0 = 0.05
        if variant == "cat_tree":  # a cubby box on the middle level and a dangling toy
            mesh.merge(box(0.3, 0.26, 0.3, "carpet_post", center=(0.12, 1.22, 0.1)))
            mesh.merge(cylinder(0.003, 0.003, 0.2, "rope", 3, "y", (-0.1, 1.35, 0.2)))
            mesh.merge(sphere(0.025, "cloth_red", 3, 6, center=(-0.1, 1.24, 0.2)))
    elif variant == "hamster_cage":  # a plastic tray, wire bars, a wheel that turns, a house and a bottle
        w, d = 0.6, 0.38
        mesh.merge(box(w, 0.1, d, "plastic_teal", center=(0.0, 0.05, 0.0)))
        mesh.merge(box(w - 0.02, 0.02, d - 0.02, "sawdust", center=(0.0, 0.09, 0.0)))
        _bars(mesh, w, d, 0.1, 0.42, 0.025)
        mesh.merge(box(0.12, 0.08, 0.1, "plastic_teal", center=(-0.18, 0.14, -0.08)))
        mesh.merge(cylinder(0.02, 0.02, 0.14, "glass", 8, "y", (0.27, 0.3, 0.15)))
        m.add("body", mesh)
        wheel = Mesh()
        wheel.merge(hoop(0.09, 0.006, "steel", 0.0, 16, "x"))
        wheel.merge(hoop(0.09, 0.006, "steel", 0.0, 16, "x", (0.04, 0.0, 0.0)))
        for i in range(12):
            a = TAU * i / 12
            wheel.merge(box(0.04, 0.004, 0.006, "steel", center=(0.02, 0.09 * math.cos(a), 0.09 * math.sin(a))))
        for i in range(4):
            a = TAU * i / 4
            wheel.merge(box(0.004, 0.18, 0.004, "steel").transformed(rot_x(a)))
        m.add("wheel", wheel, (0.12, 0.21, 0.02), parent="body")
        mesh.merge(box(0.01, 0.12, 0.01, "steel", center=(0.11, 0.15, 0.02)))
        m.meta["spin"] = {"part": "wheel", "axis": "x"}
        asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, 0.42, d / 2))
        return _gear_finish(m)
    elif variant == "hutch":  # a raised wooden hutch: a closed sleeping end and a wire-fronted run
        w, d, h = 1.2, 0.6, 0.55
        wood = rng.pick(["wood_light", "dark_wood"])
        for x in (-w / 2 + 0.04, w / 2 - 0.04):
            for z in (-d / 2 + 0.04, d / 2 - 0.04):
                mesh.merge(box(0.06, 0.3, 0.06, wood, center=(x, 0.15, z)))
        mesh.merge(box(w, 0.04, d, wood, center=(0.0, 0.32, 0.0)))
        mesh.merge(box(w - 0.06, 0.01, d - 0.06, "sawdust", center=(0.0, 0.345, 0.0)))
        mesh.merge(box(w, h, 0.03, wood, center=(0.0, 0.34 + h / 2, -d / 2 + 0.015)))
        for x in (-w / 2 + 0.015, w / 2 - 0.015, -w * 0.1):
            mesh.merge(box(0.03, h, d, wood, center=(x, 0.34 + h / 2, 0.0)))
        mesh.merge(box(w * 0.4 - 0.03, h, 0.03, wood, center=(-w * 0.3, 0.34 + h / 2, d / 2 - 0.015)))
        _bars(mesh, w * 0.6 - 0.04, 0.01, 0.34, 0.34 + h, 0.03, "steel", 0.002, w * 0.2, d / 2 - 0.015)
        _gable(mesh, d, w, 0.34 + h, 0.12, "roof_metal")
        m.add("body", mesh)
        asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, 0.34 + h, d / 2))
        return _gear_finish(m)
    elif variant == "perch":  # a stand: weighted base, a pole and a T perch with cups
        mesh.merge(cylinder(0.25, 0.28, 0.05, "dark_wood", 14, "y", (0.0, 0.025, 0.0)))
        mesh.merge(cylinder(0.025, 0.025, 1.3, "wood_light", 8, "y", (0.0, 0.7, 0.0)))
        mesh.merge(cylinder(0.018, 0.018, 0.55, "wood_light", 8, "x", (0.0, 1.36, 0.0)))
        for s in (1, -1):
            _bowl(mesh, 0.05, 0.04, "steel", "kibble" if s > 0 else "glass", (s * 0.3, 1.32, 0.0))
        asm.add_socket(m, "bird", (0.0, 1.38, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body",
                       size=0.1, kind="perch")
    elif variant == "birdcage":  # a round cage with a domed top, a swing perch, on a stand
        r, y0, y1 = 0.25, 1.0, 1.55
        mesh.merge(cylinder(0.22, 0.26, 0.04, "dark_wood", 14, "y", (0.0, 0.02, 0.0)))
        mesh.merge(cylinder(0.02, 0.02, y0 - 0.04, "brass", 8, "y", (0.0, (y0 + 0.04) / 2, 0.0)))
        mesh.merge(cylinder(r, r, 0.06, "brass", 16, "y", (0.0, y0, 0.0)))
        for i in range(24):
            a = TAU * i / 24
            mesh.merge(cylinder(0.003, 0.003, y1 - y0, "brass", 4, "y",
                                (r * math.cos(a), (y0 + y1) / 2, r * math.sin(a))))
            arc = [(r * math.cos(a) * math.cos(t), y1 + r * 0.7 * math.sin(t), r * math.sin(a) * math.cos(t))
                   for t in (0.0, 0.5, 1.0, math.pi / 2)]
            mesh.merge(beast.tube(arc, [0.003] * 4, "brass", 3))
        for y in (y0 + 0.2, y1):
            mesh.merge(hoop(r, 0.004, "brass", y, 16, "y"))
        mesh.merge(hoop(0.03, 0.006, "brass", y1 + r * 0.72, 8, "x"))
        mesh.merge(cylinder(0.008, 0.008, 0.3, "wood_light", 6, "x", (0.0, y0 + 0.25, 0.0)))
        asm.add_socket(m, "bird", (0.0, y0 + 0.26, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body",
                       size=0.1, kind="perch")
    elif variant == "aquarium":  # a glass tank of water on a cabinet: gravel, weed, a rock and fish
        w, d, h = 0.9, 0.38, 0.45
        mesh.merge(box(w + 0.04, 0.7, d + 0.04, "dark_wood", center=(0.0, 0.35, 0.0)))
        y0 = 0.7
        mesh.merge(box(w, 0.06, d, "gravel_tank", center=(0.0, y0 + 0.03, 0.0)))
        for s in (1, -1):  # the glass sides
            mesh.merge(box(w, h, 0.008, "glass", center=(0.0, y0 + h / 2, s * d / 2)))
            mesh.merge(box(0.008, h, d, "glass", center=(s * w / 2, y0 + h / 2, 0.0)))
        mesh.merge(box(w + 0.02, 0.04, d + 0.02, "carbon", center=(0.0, y0 + h + 0.02, 0.0)))  # the lid
        for i in range(5):
            x = rng.uniform(-w * 0.4, w * 0.4)
            mesh.merge(beast.tube([(x, y0 + 0.06, -d * 0.3), (x + 0.03, y0 + 0.2, -d * 0.32),
                                   (x - 0.02, y0 + rng.uniform(0.3, 0.4), -d * 0.3)], [0.012, 0.009, 0.003],
                                  "fern", 4))
        mesh.merge(sphere(0.08, "rock_grey", 3, 8, (w * 0.25, y0 + 0.06, -d * 0.1), (1.3, 0.8, 1.0)))
        m.add("body", mesh)
        fish = Mesh()
        for i in range(4):  # a school circling the middle of the tank
            a = TAU * i / 4 + rng.uniform(-0.3, 0.3)
            c = (w * 0.3 * math.cos(a), rng.uniform(-0.06, 0.06), d * 0.22 * math.sin(a))
            colour = rng.pick(["cloth_orange", "feathers_yellow", "cloth_red", "feathers_blue"])
            body = sphere(0.02, colour, 3, 6, c, (0.5, 0.8, 1.4))
            body.merge(beast.sheet([(c[0], c[1], c[2] - 0.02), (c[0], c[1] + 0.015, c[2] - 0.045),
                                    (c[0], c[1] - 0.015, c[2] - 0.045)], colour))
            fish.merge(body)
        m.add("fish", fish, (0.0, y0 + h * 0.5, 0.0), parent="body")
        m.meta["spin"] = {"part": "fish", "axis": "y"}
        asm.box_collider(m, "body", (-w / 2 - 0.02, 0.0, -d / 2 - 0.02), (w / 2 + 0.02, y0 + h + 0.04, d / 2 + 0.02))
        return _gear_finish(m)
    elif variant == "litter_tray":
        mesh.merge(box(0.5, 0.03, 0.38, "plastic_teal", center=(0.0, 0.015, 0.0)))
        for s in (1, -1):
            mesh.merge(box(0.5, 0.11, 0.02, "plastic_teal", center=(0.0, 0.07, s * 0.18)))
            mesh.merge(box(0.02, 0.11, 0.38, "plastic_teal", center=(s * 0.24, 0.07, 0.0)))
        mesh.merge(box(0.46, 0.02, 0.34, "sawdust", center=(0.0, 0.08, 0.0)))
    elif variant == "ball":
        mesh.merge(sphere(0.034, rng.pick(["cloth_red", "feathers_yellow", "cloth_blue", "cloth_green"]), 5, 10,
                          (0.0, 0.034, 0.0)))
        mesh.merge(hoop(0.034, 0.003, "paint_white", 0.034, 14, "x"))
    elif variant == "chew_bone":  # a knotted chew: a shaft with two knobs at each end
        mesh.merge(cylinder(0.016, 0.016, 0.16, "bone", 8, "x", (0.0, 0.02, 0.0)))
        for x in (-0.085, 0.085):
            for z in (-0.016, 0.016):
                mesh.merge(sphere(0.022, "bone", 3, 8, (x, 0.022, z)))
    elif variant == "lead":  # a coiled lead with its loop handle and clip
        colour = rng.pick(["cloth_red", "cloth_blue", "leather", "cloth_green"])
        for i in range(3):
            mesh.merge(hoop(0.09 - i * 0.012, 0.007, colour, 0.008 + i * 0.012, 14, "y"))
        mesh.merge(hoop(0.05, 0.007, colour, 0.0, 10, "x", (0.0, 0.06, 0.1)))
        mesh.merge(box(0.02, 0.012, 0.035, "steel", center=(0.08, 0.008, -0.06)))
    else:
        raise ValueError(f"unknown gear {variant!r}: use one of {GEAR}")
    m.add("body", mesh)
    return _gear_finish(m)


def _gear_finish(m):
    (x0, _, z0), (x1, y1, z1) = m.world_mesh().bounds()
    m.meta.update(height=round(y1, 3), footprint=[round(x1 - x0, 3), round(z1 - z0, 3)])
    return m


def gear_clips(variant, seed=0):
    m = gear(variant, seed)
    out = H.idle(lambda: m)
    spin = m.meta.get("spin")
    if spin:
        frames = []
        n = 12
        for i in range(n):
            f = Model(m.name, m.meta)
            for name, part in m.parts.items():
                f.parts[name] = copy.copy(part)
            a = TAU * i / n * (1 if spin["axis"] == "x" else -1)
            f.parts[spin["part"]].rot = (a, 0.0, 0.0) if spin["axis"] == "x" else (0.0, a, 0.0)
            frames.append(f)
        out["spin" if spin["part"] == "wheel" else "swim"] = {"models": frames, "fps": 12 if spin["axis"] == "x"
                                                               else 4, "loop": True, "rigid": True}
    return out


register("pets", "pet", pet, KINDS, ("pet", "companion", "animal", "creature"), LAYOUT, clips=pet_clips,
         doc="dogs, cats, rabbits, guinea pigs, hamsters, ferrets, a tortoise and birds",
         params={"coat": Param("any", choices=["any"] + COATS, doc="the colouring (any: one of the kind's)"),
                 "collar": Param(True, doc="a collar and blank tag on dogs and cats"),
                 "size": Param(1.0, 0.3, 3.0, "scale")})
register("pets", "gear", gear, GEAR, ("pet", "prop", "interior"), LAYOUT, clips=gear_clips,
         doc="beds, bowls, a kennel, scratching posts, cages, hutch, perch, birdcage, aquarium, litter tray and toys")
