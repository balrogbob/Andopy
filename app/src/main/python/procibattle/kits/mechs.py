"""Combat mech kit: piloted war machines bigger than a tank and smaller
than a spaceship (about 7 to 15 m), their weapons and a hangar gantry
("hangar" atlas).

  mech/walker   assault, striker, bombard, raptor (reverse-jointed), strider, crab (four legs),
                spider (six legs), crawler (a tread unit under a torso), loader (a work mech)
                (rigged on procibattle.mechframe: idle, walk, run, fire, die; boost with jets)
  mech/weapon   gatling, missile_pod, beam_cannon, blade, shield (to arm, rack or salvage)
  mech/gantry   bay, repair_crane, drop_pad

Every walker has a scheme parameter, a "cockpit" socket (where the pilot
sits) and muzzle sockets on its guns. meta: height, speed, rig, mech_class.
right, left and back refit those with arms: procibattle.mechwar has the
rules for what a mech can carry and for fighting with it.
"""

import math
import random

from .. import assembly as asm
from .. import mechbody as B
from .. import mechframe as F
from ..mesh import Mesh, box, cylinder, rot_x, translate, uv_density
from ..registry import Param, register
from . import houses as H
from .powerarmour import SCHEMES

LAYOUT = "hangar"
CELL = 2.0  # metres per texture tile

WALKERS = {
    "assault": dict(scheme="olive", k=1.3, spec=dict(head="sensor", pauldron="block", right="gatling",
                                                     left="cannon", pods=True, chest=(2.7, 1.8), limb=0.62)),
    "striker": dict(scheme="white", k=1.2, trim="mech_red", eye="visor_glow",
                    spec=dict(head="crest", pauldron="layered", right="blade", left="shield", pack="reactor",
                              chest=(2.3, 1.5), limb=0.52, l1=2.5, l2=2.6)),
    "bombard": dict(scheme="grey", k=1.4, spec=dict(head="dome", pauldron="block", right="cannon", left="cannon",
                                                     pods=True, cannon=True, chest=(3.0, 2.0), limb=0.72,
                                                     l1=2.0, l2=2.0, pelvis=(1.9, 0.9, 1.3), bulk=0.3)),
    "raptor": dict(scheme="sand", k=1.05, eye="sensor_eye",
                   spec=dict(head="cockpit", pauldron=None, right="gatling", left="beam", legs="reverse",
                             chest=(2.6, 2.2), torso_h=2.2, tassets=False, pack="jets", l1=2.6, l2=2.8)),
    "strider": dict(scheme="navy", k=1.0, eye="visor_amber",
                    spec=dict(head="sensor", pauldron="round", right="rifle", left="hand", mast=True,
                              chest=(2.2, 1.5), limb=0.5, l1=3.0, l2=3.1, tassets=False)),
    "crab": dict(scheme="camo", k=1.0, multi=dict(n=4, turret="cannon", gun="gatling", pods=True)),
    "spider": dict(scheme="black", k=1.0, eye="sensor_eye", trim="mech_red",
                   multi=dict(n=6, turret="beam", gun="gatling", body=(5.0, 2.2, 8.0), l1=4.0, l2=5.5,
                              spine=True)),
    "crawler": dict(scheme="orange", k=1.1, spec=dict(head="sensor", pauldron="block", right="gatling",
                                                      left="claw", legs="tracked", pack="pack")),
    "loader": dict(scheme="yellow", k=0.85, accent="hazard", trim="mech_grey",
                   spec=dict(head="cockpit", pauldron=None, right="claw", left="claw", pack="crane", decals=False,
                             chest=(2.8, 2.2), torso_h=2.3, tassets=False, l1=2.0, l2=2.0, limb=0.65)),
}


def _mats(variant, scheme):
    w = WALKERS[variant]
    paint = SCHEMES[w["scheme"] if scheme == "auto" else scheme]
    return dict(armour=paint, trim=w.get("trim", "frame_dark"), frame="frame_dark", glow="beam_glow",
                eye=w.get("eye", "sensor_eye"), metal="steel", accent=w.get("accent", paint),
                badge="squad_emblem", decal="unit_marks", blade="energy_blade")


ARMS = ["rifle", "gatling", "cannon", "beam", "blade", "shield", "fist", "claw", "hand"]
BACKS = ["none", "pods", "cannon"]


def fitted(variant, right="auto", left="auto", back="auto"):
    """A walker's body as described in WALKERS, with other weapons fitted: what's in each hand and on its back."""
    w = WALKERS[variant]
    if "multi" in w:
        return w                                                # its guns are part of the hull
    spec = dict(w["spec"])
    if right != "auto":
        spec["right"] = right
    if left != "auto":
        spec["left"] = left
    if back != "auto":
        spec.update(pods=back == "pods", cannon=back == "cannon")
    return dict(w, spec=spec)


def walker(variant="assault", seed=0, scheme="auto", right="auto", left="auto", back="auto"):
    w = fitted(variant, right, left, back)
    rng = random.Random(seed * 7919 + 23)
    mats = _mats(variant, scheme)
    name = f"mech_{variant}_{seed}"
    if "multi" in w:
        m = B.multiped(name, LAYOUT, w["multi"], w["k"], rng, mats, cell=CELL, kind="mech", mech_class="combat")
        hull = m.parts["pelvis"]
        lo, hi = hull.mesh.bounds()
        asm.box_collider(m, "pelvis", lo, hi)
        asm.add_socket(m, "cockpit", (0.0, hi[1] * 0.4, hi[2] * 0.5), (0.0, 1.0, 0.0), part="pelvis", size=1.0,
                       kind="seat")
    else:
        m = B.humanoid(name, LAYOUT, w["spec"], w["k"], rng, mats, cell=CELL, kind="mech", mech_class="combat")
        lo, hi = m.parts["torso"].mesh.bounds()
        asm.box_collider(m, "torso", lo, hi)
        lo, hi = m.parts["pelvis"].mesh.bounds()
        asm.box_collider(m, "pelvis", lo, hi)
        k = w["k"]
        sp = dict(B.DEFAULT, **w["spec"])
        asm.add_socket(m, "cockpit", (0.0, (sp["waist"] + sp["torso_h"] * 0.75) * k, sp["chest"][1] * 0.3 * k),
                       (0.0, 1.0, 0.0), part="torso", size=1.0, kind="seat")
    m.meta.update(variant=variant, crew=1 if variant != "bombard" else 2)
    return m


def walker_clips(variant, seed=0, scheme="auto", right="auto", left="auto", back="auto"):
    m = walker(variant, seed, scheme, right, left, back)
    return F.walker_clips(m, run=variant not in ("bombard", "loader"))


# --------------------------------------------------------------------------- weapons

WEAPONS = ["gatling", "missile_pod", "beam_cannon", "blade", "shield"]


def weapon(variant="gatling", seed=0, scheme="auto"):
    """A mech-scale weapon pointing +z, resting on the ground."""
    paint = SCHEMES["grey" if scheme == "auto" else scheme]
    mats = dict(armour=paint, trim="frame_dark", frame="frame_dark", glow="beam_glow", eye="sensor_eye",
                metal="steel", accent="hazard", blade="energy_blade")
    t = 0.75
    muzzle = None
    with uv_density(CELL):
        if variant == "missile_pod":
            mesh = F.plate(1.8, 1.4, 2.4, paint, (0.0, 0.0, 0.0))
            mesh.merge(box(1.5, 1.1, 0.04, "missile_pod", center=(0.0, 0.0, 1.22)))
            mesh.merge(box(1.9, 0.12, 0.6, "hazard", center=(0.0, 0.73, -0.6)))
            mesh.merge(F.drum(0.4, 0.6, "x", (1.2, 0.0, -0.4)))
            mesh.merge(box(0.4, 0.4, 0.01, "warning_stencil", center=(0.0, 0.0, -1.205)).transformed(
                translate(0.0, 0.0, 0.0)))
            muzzle = 1.25
        else:
            kind = {"gatling": "gatling", "beam_cannon": "beam", "blade": "blade", "shield": "shield"}[variant]
            raw, mz = B.weapon(kind, t, mats)
            mesh = raw.transformed(rot_x(-math.pi / 2))  # -y (down the arm) to +z
            muzzle = -mz if mz is not None else None
    m = H.one(f"mech_weapon_{variant}_{seed}", mesh, "prop", LAYOUT)
    lo, hi = mesh.bounds()
    m.parts["body"].offset = (0.0, -lo[1], 0.0)
    if muzzle is not None:
        asm.add_socket(m, "muzzle", (0.0, 0.0, muzzle), (0.0, 0.0, 1.0), part="body", size=0.3, kind="muzzle")
    asm.add_socket(m, "mount", (0.0, 0.0, lo[2]), (0.0, 0.0, -1.0), part="body", size=0.5, kind="mount")
    m.meta.update(length=round(hi[2] - lo[2], 2))
    return m


# --------------------------------------------------------------------------- the hangar

GANTRIES = ["bay", "repair_crane", "drop_pad"]


def gantry(variant="bay", seed=0):
    """A mech hangar bay (a 10 x 8 m pad between two towers with catwalks),
    a gantry crane over a repair pit, or a marked drop pad."""
    m = H.model(f"mech_gantry_{variant}_{seed}", "building", LAYOUT)
    b = Mesh()
    m.add("body", b)
    with uv_density(CELL):
        if variant == "bay":
            b.merge(box(10.0, 0.3, 8.0, {"default": "concrete", "top": "tread_plate"}, center=(0.0, 0.15, 0.0)))
            for x in (-4.2, 4.2):
                b.merge(box(0.2, 0.01, 7.0, "hazard", center=(x * 0.8, 0.305, 0.0)))
            for x in (-4.6, 4.6):  # towers with catwalk decks at three heights
                for z in (-3.4, 0.0):
                    b.merge(box(0.5, 16.0, 0.5, "frame_dark", center=(x, 8.3, z)))
                for y in (5.0, 10.0, 15.0):
                    b.merge(box(1.6, 0.18, 4.0, {"default": "frame_dark", "top": "grate_floor"},
                                center=(x - math.copysign(0.4, x), y, -1.7)))
                    b.merge(box(0.06, 1.0, 4.0, "hazard", center=(x - math.copysign(1.2, x), y + 0.6, -1.7)))
                    b.merge(box(0.6, 0.4, 0.06, "lamp_amber", center=(x, y + 1.5, 0.27)))
                b.merge(box(0.6, 1.0, 0.1, "screen", center=(x - math.copysign(0.4, x), 1.8, 0.3)))
            b.merge(F.plate(10.0, 1.0, 1.0, "mech_grey", (0.0, 16.6, -1.7)))
            b.merge(box(6.0, 0.4, 0.05, "warning_stencil", center=(0.0, 16.6, -1.17)))
            for x in (-2.0, 2.0):  # umbilicals hanging to the mech's back
                b.merge(F.bellows((x, 16.1, -1.7), (x * 0.5, 9.0, -2.0), 0.25, "cable_bundle", 6))
            asm.add_socket(m, "mech", (0.0, 0.3, 0.5), (0.0, 1.0, 0.0), size=4.0, kind="dock")
            asm.box_collider(m, "body", (-5.0, 0.0, -4.0), (5.0, 0.3, 4.0))
        elif variant == "repair_crane":
            b.merge(box(12.0, 0.3, 12.0, {"default": "concrete", "top": "concrete"}, center=(0.0, 0.15, 0.0)))
            b.merge(box(6.0, 0.02, 6.0, "grate_floor", center=(0.0, 0.31, 0.0)))
            for x in (-5.5, 5.5):
                for z in (-5.5, 5.5):
                    b.merge(F.plate(0.7, 14.0, 0.7, "mech_yellow", (x, 7.3, z)))
                b.merge(F.plate(0.8, 0.9, 12.0, "mech_yellow", (x, 14.6, 0.0)))
            b.merge(F.plate(12.0, 1.0, 1.2, "mech_yellow", (0.0, 15.4, 0.0)))  # the bridge
            b.merge(box(1.6, 1.2, 1.6, "frame_dark", center=(1.0, 14.4, 0.0)))  # the trolley
            b.merge(box(0.08, 8.0, 0.08, "cable", center=(1.0, 9.8, 0.0)))
            b.merge(box(0.9, 0.6, 0.6, "hazard", center=(1.0, 5.6, 0.0)))  # the hook block
            b.merge(cylinder(0.25, 0.08, 0.7, "steel", 6, "y", (1.0, 4.95, 0.0)))
            for x, z in ((-4.5, -4.5), (4.5, 4.5)):
                b.merge(cylinder(0.2, 0.2, 0.1, "lamp_amber", 8, "y", (x, 15.95, z)))
            b.merge(box(2.0, 1.4, 1.0, {"default": "panel_dark", "front": "radar_screen"}, center=(-4.4, 1.0, 5.0)))
            asm.add_socket(m, "mech", (0.0, 0.3, 0.0), (0.0, 1.0, 0.0), size=4.0, kind="dock")
            asm.box_collider(m, "body", (-6.0, 0.0, -6.0), (6.0, 0.3, 6.0))
        elif variant == "drop_pad":
            b.merge(cylinder(9.0, 9.4, 0.4, "concrete", 24, "y", (0.0, 0.2, 0.0), cap_mats=("concrete", "tread_plate")))
            b.merge(cylinder(7.0, 7.0, 0.02, "hazard", 24, "y", (0.0, 0.41, 0.0)))
            b.merge(cylinder(6.6, 6.6, 0.02, "tread_plate", 24, "y", (0.0, 0.42, 0.0)))
            b.merge(cylinder(2.0, 2.0, 0.02, "squad_emblem", 16, "y", (0.0, 0.43, 0.0)))
            for k in range(8):
                a = math.tau * k / 8
                x, z = math.sin(a) * 8.4, math.cos(a) * 8.4
                b.merge(box(0.4, 0.3, 0.4, "frame_dark", center=(x, 0.55, z)))
                b.merge(box(0.3, 0.12, 0.3, "lamp_blue" if k % 2 else "lamp_white", center=(x, 0.76, z)))
            asm.add_socket(m, "mech", (0.0, 0.43, 0.0), (0.0, 1.0, 0.0), size=4.0, kind="dock")
            asm.box_collider(m, "body", (-9.0, 0.0, -9.0), (9.0, 0.4, 9.0))
        else:
            raise ValueError(variant)
    return m


register("mech", "walker", walker, list(WALKERS), ("mech", "unit", "vehicle"), LAYOUT, clips=walker_clips,
         params={"scheme": Param("auto", doc="the paint", choices=["auto"] + list(SCHEMES)),
                 "right": Param("auto", doc="what its right arm carries (not the crab or the spider)",
                                choices=["auto"] + ARMS),
                 "left": Param("auto", doc="what its left arm carries", choices=["auto"] + ARMS),
                 "back": Param("auto", doc="missile pods or a cannon on its back", choices=["auto"] + BACKS)},
         doc="combat mechs, 7 to 15 m: an assault mech, a striker with a blade, a bombard, a reverse-jointed "
             "raptor, a strider, a four-legged crab, a six-legged spider, a crawler on treads and a loader")
register("mech", "weapon", weapon, WEAPONS, ("mech", "weapon", "prop"), LAYOUT,
         params={"scheme": Param("auto", doc="the paint", choices=["auto"] + list(SCHEMES))},
         doc="a gatling, a missile pod, a beam cannon, a blade and a shield")
register("mech", "gantry", gantry, GANTRIES, ("mech", "building"), LAYOUT,
         doc="a hangar bay with catwalks, a repair crane and a drop pad")
