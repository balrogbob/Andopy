"""Power armour kit: man-sized armoured suits (about 2.2 to 2.6 m), their
weapons, and docks to park them in ("hangar" atlas).

  armour/suit    trooper, heavy, scout, engineer, medic, stealth, exo_frame, sentinel
                 (rigged on procibattle.mechframe: idle, walk, run, fire, die; boost with jump jets)
  armour/weapon  autocannon, rail_rifle, shield, power_fist, lance (props to hold or rack)
  armour/dock    gantry, rack, charging_pod

Every suit has a scheme parameter (its paint) and sockets: muzzle_l/r on
weapons, grip_l/r on hands, and "pilot" where a person stands in an open
frame. meta: height, speed (from the walk clip), rig.
"""

import math
import random

from .. import assembly as asm
from .. import mechbody as B
from .. import mechframe as F
from ..mesh import Mesh, box, cylinder, rot_x, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H

LAYOUT = "hangar"
K = 0.23  # metres per design unit: a 2.2 m suit
CELL = 0.5  # metres per texture tile

SCHEMES = {"olive": "mech_olive", "grey": "mech_grey", "white": "mech_white", "sand": "mech_sand",
           "navy": "mech_navy", "red": "mech_red", "orange": "mech_orange", "black": "mech_black",
           "teal": "mech_teal", "yellow": "mech_yellow", "camo": "mech_camo", "snow": "mech_snow",
           "gold": "mech_gold"}

SUITS = {
    "trooper": dict(scheme="olive", spec=dict(head="helm", pauldron="round", right="rifle", left="hand")),
    "heavy": dict(scheme="grey", spec=dict(head="dome", pauldron="block", right="gatling", left="fist",
                                           chest=(2.9, 1.9), shoulder_w=1.85, limb=0.68, l1=2.1, l2=2.1,
                                           cannon=True, pelvis=(1.8, 0.9, 1.2), bulk=0.3), k=0.25),
    "scout": dict(scheme="sand", spec=dict(head="crest", pauldron="layered", right="smg", left="hand",
                                           chest=(2.1, 1.4), limb=0.48, pack="jets", l1=2.4, l2=2.5,
                                           tassets=False), eye="visor_amber"),
    "engineer": dict(scheme="yellow", spec=dict(head="dome", pauldron="block", right="drill", left="claw",
                                                pack="crane", chest=(2.6, 1.7)), accent="hazard", trim="mech_grey"),
    "medic": dict(scheme="white", spec=dict(head="helm", pauldron="round", right="injector", left="hand"),
                  badge="medic_mark", decal="medic_mark", trim="mech_red", eye="visor_glow"),
    "stealth": dict(scheme="black", spec=dict(head="hood", pauldron=None, right="rifle", left="blade", mast=True,
                                              chest=(2.2, 1.4), limb=0.5, tassets=False, decals=False),
                    eye="sensor_eye", trim="mech_black", blade="energy_blade"),
    "exo_frame": dict(scheme="orange", spec=dict(head="cockpit", pauldron=None, right="claw", left="claw",
                                                 pack=None, tassets=False, decals=False, shell=False), frame_only=True),
    "sentinel": dict(scheme="snow", spec=dict(head="crest", pauldron="layered", right="beam", left="shield",
                                              pack="reactor", chest=(2.6, 1.7)), trim="mech_navy"),
}


def _mats(variant, scheme):
    s = SUITS[variant]
    paint = SCHEMES[scheme if scheme != "auto" else s["scheme"]]
    return dict(armour=paint, trim=s.get("trim", "frame_dark"), frame="frame_dark", glow="beam_glow",
                eye=s.get("eye", "visor_glow"), metal="steel", accent=s.get("accent", paint),
                badge=s.get("badge", "squad_emblem"), decal=s.get("decal", "unit_marks"), blade=s.get("blade", "energy_blade"))


def _exo(m, sp, rng, mats):
    """An open frame: a cage round a pilot instead of a chest shell."""
    tor = m.parts["torso"].mesh
    wa, th = sp["waist"], sp["torso_h"]
    cw, cd = sp["chest"]
    for x in (-1, 1):  # a roll cage
        for z in (-1, 1):
            tor.merge(F.strut((x * cw * 0.42, wa, z * cd * 0.4), (x * cw * 0.4, wa + th, z * cd * 0.4), 0.08,
                              "hazard"))
        tor.merge(F.strut((x * cw * 0.4, wa + th, -cd * 0.4), (x * cw * 0.4, wa + th, cd * 0.4), 0.08, "hazard"))
    tor.merge(F.strut((-cw * 0.4, wa + th, -cd * 0.4), (cw * 0.4, wa + th, -cd * 0.4), 0.08, "hazard"))
    tor.merge(F.plate(cw * 0.7, th * 0.8, cd * 0.2, "frame_dark", (0.0, wa + th * 0.5, -cd * 0.45)))
    # the pilot, standing in the frame: flight suit, helmet, visor
    p = Mesh()
    p.merge(box(1.5, th * 0.75, 0.9, "flight_suit", center=(0.0, wa + th * 0.5, 0.0), top=(1.1, 1.0)))
    p.merge(cylinder(0.22, 0.25, 0.3, "flight_suit", 8, "y", (0.0, wa + th * 0.9, 0.0)))
    p.merge(sphere(0.52, "flight_suit", 4, 8, (0.0, wa + th + 0.35, 0.0)))
    p.merge(box(0.62, 0.3, 0.2, "helmet_glass", center=(0.0, wa + th + 0.4, 0.42), top=(0.9, 0.7)))
    for s in (-1, 1):  # the pilot's arms, reaching for the frame's controls
        p.merge(box(0.4, th * 0.55, 0.4, "flight_suit", center=(s * 1.0, wa + th * 0.5, 0.15)))
    tor.merge(p)
    asm.add_socket(m, "pilot", (0.0, wa + th * 0.25, 0.0), (0.0, 1.0, 0.0), part="torso", size=0.5, kind="seat")


def suit(variant="trooper", seed=0, scheme="auto"):
    s = SUITS[variant]
    rng = random.Random(seed * 7919 + 11)
    sp = dict(s["spec"])
    extras = _exo if s.get("frame_only") else None
    m = B.humanoid(f"armour_{variant}_{seed}", LAYOUT, sp, s.get("k", K), rng, _mats(variant, scheme), extras,
                   cell=CELL, kind="mech", mech_class="power_armour")
    h = m.meta["height"]
    asm.box_collider(m, "pelvis", (-0.45, -0.25, -0.3), (0.45, 0.2, 0.3))
    asm.box_collider(m, "torso", (-0.4, 0.0, -0.35), (0.4, h * 0.36, 0.35))
    m.meta.update(variant=variant, crew=1, armour={"heavy": 3, "scout": 1, "stealth": 1}.get(variant, 2))
    return m


def suit_clips(variant, seed=0, scheme="auto"):
    return F.walker_clips(suit(variant, seed, scheme), boost=variant == "scout")


# --------------------------------------------------------------------------- weapons

WEAPONS = ["autocannon", "rail_rifle", "shield", "power_fist", "lance"]


def _gun(variant, paint):
    """A hand-held gun along +z, grip at the origin, in metres. Returns (mesh, muzzle z)."""
    g = Mesh()
    g.merge(box(0.07, 0.16, 0.09, "rubber", center=(0.0, -0.08, 0.0), shift=(0.0, -0.03)))  # the grip
    if variant == "autocannon":
        g.merge(F.plate(0.16, 0.2, 0.62, paint, (0.0, 0.08, 0.12), edge="frame_dark"))
        g.merge(box(0.12, 0.16, 0.34, "frame_dark", center=(0.0, 0.06, -0.33), top=(1.0, 0.8)))  # the stock
        g.merge(cylinder(0.05, 0.05, 0.62, "barrel_steel", 10, "z", (0.0, 0.1, 0.74)))
        g.merge(cylinder(0.075, 0.075, 0.18, "frame_dark", 10, "z", (0.0, 0.1, 0.62)))  # the shroud
        g.merge(cylinder(0.065, 0.065, 0.1, "frame_dark", 10, "z", (0.0, 0.1, 1.08)))  # the muzzle brake
        g.merge(cylinder(0.11, 0.11, 0.1, "frame_dark", 12, "x", (0.0, -0.08, 0.2),
                         cap_mats=("missile_pod", "missile_pod")))  # a drum magazine
        g.merge(box(0.04, 0.06, 0.16, "steel", center=(0.0, 0.21, 0.16)))  # the sight
        g.merge(box(0.005, 0.05, 0.12, "warning_stencil", center=(0.0805, 0.08, 0.02)))
        return g, 1.13
    if variant == "rail_rifle":
        g.merge(F.plate(0.13, 0.15, 0.5, paint, (0.0, 0.07, 0.05), edge="frame_dark"))
        g.merge(box(0.1, 0.13, 0.3, "frame_dark", center=(0.0, 0.05, -0.36)))
        for x in (-0.035, 0.035):  # twin rails with coils between
            g.merge(box(0.025, 0.06, 0.9, "barrel_steel", center=(x, 0.09, 0.72)))
        for k in range(4):
            g.merge(box(0.1, 0.1, 0.05, "beam_glow", center=(0.0, 0.09, 0.4 + k * 0.17)))
        g.merge(cylinder(0.03, 0.03, 0.34, "steel", 8, "z", (0.0, 0.2, 0.1)))  # the scope
        g.merge(cylinder(0.022, 0.022, 0.01, "sensor_eye", 8, "z", (0.0, 0.2, 0.275)))
        g.merge(box(0.08, 0.05, 0.18, "panel_dark", center=(0.0, -0.03, 0.2)))  # the battery
        return g, 1.17
    raise ValueError(variant)


def weapon(variant="autocannon", seed=0, scheme="auto"):
    """A suit's weapon pointing +z, resting on the ground (a prop to hold, rack or loot)."""
    paint = SCHEMES["grey" if scheme == "auto" else scheme]
    muzzle = None
    with uv_density(CELL):
        if variant in ("autocannon", "rail_rifle"):
            mesh, muzzle = _gun(variant, paint)
        elif variant == "shield":  # a tower shield, face up, its handle under it
            mesh = F.plate(0.62, 0.07, 1.0, paint, (0.0, 0.0, 0.3), edge="frame_dark")
            mesh.merge(box(0.42, 0.006, 0.7, "shield_face", center=(0.0, 0.038, 0.3)))
            mesh.merge(box(0.6, 0.02, 0.15, "lamp_white", center=(0.0, 0.04, 0.72)).transformed(translate(0, -0.01, 0)))
            mesh.merge(box(0.05, 0.05, 0.25, "rubber", center=(0.0, -0.06, 0.3)))
        elif variant == "power_fist":  # a gauntlet: cuff, knuckle plates, pistons
            mesh = cylinder(0.11, 0.13, 0.3, "frame_dark", 10, "z", (0.0, 0.0, -0.05))
            mesh.merge(F.plate(0.24, 0.22, 0.26, paint, (0.0, 0.0, 0.2), edge="frame_dark"))
            for k in range(4):
                mesh.merge(F.plate(0.055, 0.08, 0.1, "steel", (-0.09 + k * 0.06, 0.03, 0.37)))
            for x in (-0.1, 0.1):
                mesh.merge(F.ram((x, 0.1, -0.15), (x, 0.08, 0.15), 0.022))
            mesh.merge(box(0.12, 0.004, 0.1, "hazard", center=(0.0, 0.112, 0.18)))
        elif variant == "lance":
            mesh = cylinder(0.035, 0.035, 1.5, "frame_dark", 8, "z", (0.0, 0.0, 0.0))
            mesh.merge(cylinder(0.11, 0.11, 0.05, paint, 10, "z", (0.0, 0.0, 0.5)))  # the guard
            mesh.merge(cylinder(0.08, 0.01, 0.55, "steel", 8, "z", (0.0, 0.0, 1.02)))
            mesh.merge(cylinder(0.05, 0.05, 0.25, "rubber", 8, "z", (0.0, 0.0, 0.25)))
        else:
            raise ValueError(variant)
    m = H.one(f"armour_weapon_{variant}_{seed}", mesh, "prop", LAYOUT)
    lo, hi = mesh.bounds()
    m.parts["body"].offset = (0.0, -lo[1], 0.0)
    if muzzle is not None:
        asm.add_socket(m, "muzzle", (0.0, 0.1, muzzle), (0.0, 0.0, 1.0), part="body", size=0.05, kind="muzzle")
    asm.add_socket(m, "grip", (0.0, -0.08, 0.0), (0.0, -1.0, 0.0), part="body", size=0.08, kind="grip")
    m.meta.update(length=round(hi[2] - lo[2], 3))
    return m


# --------------------------------------------------------------------------- docks

DOCKS = ["gantry", "rack", "charging_pod"]


def dock(variant="gantry", seed=0):
    """Where suits are parked: a lifting gantry over a 3 m pad, a weapons rack, a charging pod."""
    m = H.model(f"armour_dock_{variant}_{seed}", "building", LAYOUT)
    b = Mesh()
    m.add("body", b)
    with uv_density(CELL):
        if variant == "gantry":
            b.merge(box(3.0, 0.12, 3.0, {"default": "frame_dark", "top": "tread_plate"}, center=(0.0, 0.06, 0.0)))
            b.merge(box(2.4, 0.01, 0.12, "hazard", center=(0.0, 0.125, 1.35)))
            for x in (-1.3, 1.3):
                b.merge(F.plate(0.22, 3.2, 0.3, "mech_grey", (x, 1.72, -1.1)))
                b.merge(F.ram((x * 0.9, 0.4, -1.0), (x * 0.9, 2.2, -1.0), 0.06))
            b.merge(F.plate(2.84, 0.3, 0.4, "mech_grey", (0.0, 3.4, -1.1)))
            b.merge(box(2.0, 0.08, 0.06, "hazard", center=(0.0, 3.4, -0.88)))
            for x in (-0.5, 0.5):  # lifting arms holding a suit by its shoulders
                b.merge(box(0.12, 0.12, 1.0, "frame_dark", center=(x, 2.9, -0.55)))
                b.merge(box(0.04, 1.0, 0.04, "cable", center=(x, 2.4, -0.1)))
            b.merge(box(0.5, 0.35, 0.05, "screen", center=(1.3, 1.3, -0.93)))
            for k, c in enumerate(("lamp_amber", "lamp_white")):
                b.merge(box(0.12, 0.12, 0.08, c, center=(-1.3 + k * 2.6, 3.62, -1.1)))
            asm.add_socket(m, "suit", (0.0, 0.12, 0.0), (0.0, 1.0, 0.0), size=1.0, kind="dock")
            asm.box_collider(m, "body", (-1.5, 0.0, -1.5), (1.5, 0.12, 1.5))
        elif variant == "rack":
            b.merge(F.plate(2.6, 2.0, 0.4, "frame_dark", (0.0, 1.0, 0.0)))
            b.merge(box(2.3, 1.7, 0.02, "grate", center=(0.0, 1.05, 0.211)))
            for k, w in enumerate(WEAPONS[:4]):
                wm = weapon(w, seed).parts["body"]
                b.merge(wm.mesh.transformed(translate(-0.95 + k * 0.63, 0.58, 0.42), rot_x(-math.pi / 2)))
                b.merge(box(0.4, 0.04, 0.12, "steel", center=(-1.0 + k * 0.66, 1.75, 0.27)))
            b.merge(box(0.8, 0.12, 0.02, "warning_stencil", center=(0.0, 1.97, 0.211)))
            asm.box_collider(m, "body", (-1.3, 0.0, -0.2), (1.3, 2.0, 0.6))
        elif variant == "charging_pod":
            b.merge(cylinder(1.2, 1.25, 0.2, "frame_dark", 16, "y", (0.0, 0.1, 0.0), cap_mats=("tread_plate", "rubber")))
            b.merge(cylinder(0.9, 0.9, 0.02, "reactor_core", 16, "y", (0.0, 0.21, 0.0)))
            for k in range(5):  # a ring of pillars, open at the front
                a = math.pi * (0.25 + 1.5 * k / 4)
                x, z = math.sin(a) * 1.05, math.cos(a) * 1.05
                b.merge(F.plate(0.22, 2.9, 0.22, "mech_white", (x, 1.65, z)))
                b.merge(box(0.06, 2.2, 0.06, "glow", center=(x * 0.9, 1.6, z * 0.9)))
            b.merge(cylinder(1.2, 1.0, 0.35, "mech_white", 16, "y", (0.0, 3.25, 0.0), cap_mats=("panel_dark", "mech_white")))
            b.merge(cylinder(0.6, 0.6, 0.02, "lamp_blue", 12, "y", (0.0, 3.06, 0.0)))
            b.merge(F.bellows((0.0, 3.05, -0.4), (0.0, 2.3, -0.4), 0.1, "cable_bundle", 3))
            asm.add_socket(m, "suit", (0.0, 0.22, 0.0), (0.0, 1.0, 0.0), size=1.0, kind="dock")
            asm.box_collider(m, "body", (-1.25, 0.0, -1.25), (1.25, 3.45, 1.25))
        else:
            raise ValueError(variant)
    return m


register("armour", "suit", suit, list(SUITS), ("armour", "mech", "unit", "character"), LAYOUT, clips=suit_clips,
         params={"scheme": Param("auto", doc="the paint", choices=["auto"] + list(SCHEMES))},
         doc="power armour: a trooper, a heavy, a scout with jump jets, an engineer, a medic, a stealth suit, "
             "an open exo frame with its pilot and a sentinel")
register("armour", "weapon", weapon, WEAPONS, ("armour", "weapon", "prop"), LAYOUT,
         params={"scheme": Param("auto", doc="the paint", choices=["auto"] + list(SCHEMES))},
         doc="an autocannon, a rail rifle, a tower shield, a power fist and a lance")
register("armour", "dock", dock, DOCKS, ("armour", "building", "prop"), LAYOUT,
         doc="a lifting gantry, a weapons rack and a charging pod")
