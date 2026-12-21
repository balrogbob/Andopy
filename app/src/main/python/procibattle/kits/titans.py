"""Titan kit: kaiju-class war machines, tens to hundreds of metres tall,
with lit windows, hangar doors, reactors and, on the biggest, a town on
their shoulders ("hangar" atlas).

  titan/colossus  bastion (250 m, a fortress town on its shoulders), paladin (a gold knight with a great
                  sword), warden (four arms), seraph (wings and a halo of drones), ark (a walking city on
                  four legs), drake (four legs, a long neck and a tail)
                  (rigged on procibattle.mechframe: idle, walk, fire, die; slow and heavy)
  titan/wreck     head, arm, hand: a fallen titan's pieces half sunk in the ground (set dressing)

meta: height, speed, rig, mech_class ("titan"), crew, decks (the asset of
its insides: walkable/titan, a deck a variant, with titan=<this variant>). Sockets: muzzles,
"bridge" (where the command deck is) and hangar doors ("hangar_*").
"""

import math
import random

from .. import assembly as asm
from .. import mechbody as B
from .. import mechframe as F
from ..beast import tube
from ..mesh import Mesh, box, cylinder, rot_x, rot_y, rot_z, scale, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from .powerarmour import SCHEMES

LAYOUT = "hangar"
RETILE_BUDGET = 48000   # titans are bosses seen up close too: the retile pass may add this many triangles
CELL = 3.0  # metres per texture tile

TITANS = {
    "bastion": dict(k=26.0, armour="titan_hull", trim="mech_grey", eye="visor_amber",
                    spec=dict(head="dome", pauldron="block", right="cannon", left="fist", chest=(3.0, 2.0),
                              shoulder_w=1.9, limb=0.75, l1=2.0, l2=2.0, pelvis=(1.9, 0.9, 1.3), bulk=0.3,
                              pack="reactor", decals=False), town=True),
    "paladin": dict(k=10.0, armour="mech_gold", trim="mech_white", eye="visor_glow", blade="energy_blade",
                    spec=dict(head="crest", pauldron="layered", right="blade", left="shield", chest=(2.6, 1.7),
                              pack="reactor", decals=False)),
    "warden": dict(k=15.0, armour="titan_hull", trim="mech_red", eye="sensor_eye",
                   spec=dict(head="hood", pauldron="block", right="beam", left="cannon", chest=(2.9, 1.9),
                             limb=0.68, pods=True, decals=False), four_arms=True),
    "seraph": dict(k=11.0, armour="mech_white", trim="mech_teal", eye="visor_glow",
                   spec=dict(head="crest", pauldron="round", right="beam", left="hand", chest=(2.3, 1.5),
                             limb=0.52, pack="jets", decals=False), wings=True),
    "ark": dict(k=6.0, armour="titan_hull", trim="mech_sand", eye="visor_amber",
                multi=dict(n=4, body=(13.0, 4.0, 18.0), l1=6.5, l2=8.5, limb=1.6, hip_y=7.5, reach=0.95, turret=None,
                           gun="gatling", head="sensor", decals=False), city=True),
    "drake": dict(k=5.0, armour="mech_red", trim="mech_black", eye="sensor_eye",
                  multi=dict(n=4, body=(6.0, 3.0, 11.0), l1=5.5, l2=7.0, limb=1.1, hip_y=6.2, reach=1.05, turret=None,
                             gun="beam", head=None, guns=2, decals=False, spine=True), drake=True),
}


def _mats(variant, scheme):
    t = TITANS[variant]
    paint = t["armour"] if scheme == "auto" else SCHEMES[scheme]
    return dict(armour=paint, trim=t.get("trim", "frame_dark"), frame="frame_dark", glow="beam_glow",
                eye=t.get("eye", "visor_glow"), metal="steel", accent="hazard", badge="squad_emblem",
                decal="unit_marks", blade=t.get("blade", "energy_blade"))


# --------------------------------------------------------------------------- details at titan scale
# (all in design units: humanoid() scales them with the rest)

def _windows(mesh, x0, x1, y0, y1, z, face=1, d=0.02):
    """A band of lit windows on a face at depth z (facing +z, or -z with face=-1)."""
    mesh.merge(box(x1 - x0, y1 - y0, d, "titan_windows", center=((x0 + x1) / 2, (y0 + y1) / 2, z + face * d / 2)))


def _side_windows(mesh, x, y0, y1, z0, z1, face=1, d=0.02):
    mesh.merge(box(d, y1 - y0, z1 - z0, "titan_windows", center=(x + face * d / 2, (y0 + y1) / 2, (z0 + z1) / 2)))


def _hull_details(m, sp, rng, mats, t):
    """Windows, hangar doors and a command deck on a humanoid titan."""
    tor = m.parts["torso"].mesh
    wa, th = sp["waist"], sp["torso_h"]
    cw, cd = sp["chest"]
    bulk = sp["bulk"]
    front = cd * 0.5 + bulk * 0.9
    # windows above and below the chest plate, a hangar door in the belly
    _windows(tor, -cw * 0.28, cw * 0.28, wa + th * 0.9, wa + th * 0.96, front - bulk * 0.5)
    for s in (-1, 1):
        _side_windows(tor, s * cw * 0.47, wa + th * 0.55, wa + th * 0.62, -cd * 0.3, cd * 0.2, s, 0.02)
        _side_windows(tor, s * cw * 0.475, wa + th * 0.72, wa + th * 0.78, -cd * 0.25, cd * 0.15, s, 0.02)
    tor.merge(box(cw * 0.32, th * 0.16, 0.03, "titan_hangar", center=(0.0, wa + th * 0.27, cd * 0.39 + 0.015)))
    asm.add_socket(m, "hangar_belly", (0.0, wa + th * 0.27, cd * 0.4), (0.0, 0.0, 1.0), part="torso", size=0.3,
                   kind="hangar")
    asm.add_socket(m, "bridge", (0.0, wa + th * 0.93, cd * 0.3), (0.0, 1.0, 0.0), part="torso", size=0.15,
                   kind="seat")
    # window bands down the thighs and shins, lamps at the knees
    for tag in ("l", "r"):
        for part, length, tt in ((f"thigh_{tag}", sp["l1"], sp["limb"] * 1.1), (f"shin_{tag}", sp["l2"], sp["limb"])):
            if part not in m.parts:
                continue
            pm = m.parts[part].mesh
            zf = tt * 0.12 + (bulk * 1.2 + tt * 0.4) / 2
            _windows(pm, -tt * 0.3, tt * 0.3, -length * 0.62, -length * 0.56, zf)
            _windows(pm, -tt * 0.3, tt * 0.3, -length * 0.4, -length * 0.36, zf)
            pm.merge(box(tt * 0.25, tt * 0.12, 0.03, "lamp_red", center=(0.0, -length * 0.2, zf + 0.015)))
    # running lights on the shoulders
    for tag in ("l", "r"):
        up = m.parts[f"arm_{tag}"].mesh
        up.merge(box(t * 0.2, t * 0.2, t * 0.2, "lamp_red", center=(0.0, t * 1.3, 0.0)))


def _town(m, sp, rng, mats):
    """A walled town on each shoulder: towers with lit windows, domes and masts."""
    t = sp["limb"]
    for tag in ("l", "r"):
        up = m.parts[f"arm_{tag}"].mesh
        side = 1 if tag == "l" else -1
        top = t * 1.15
        cx = side * t * 0.35
        up.merge(box(t * 2.3, t * 0.12, t * 2.3, {"default": "titan_hull", "top": "concrete"},
                     center=(cx, top, 0.0)))  # the deck
        for kk in range(rng.randint(6, 9)):
            w = t * rng.uniform(0.25, 0.45)
            h = t * rng.uniform(0.35, 1.3)
            x = cx + rng.uniform(-0.8, 0.8) * t
            z = rng.uniform(-0.8, 0.8) * t
            up.merge(box(w, h, w, {"default": "titan_windows", "top": "panel_dark"}, center=(x, top + 0.06 * t + h / 2, z)))
        up.merge(sphere(t * 0.4, "glass", 3, 10, (cx, top + 0.06 * t, -t * 0.6), hemisphere=True))
        up.merge(box(t * 0.04, t * 1.8, t * 0.04, "steel", center=(cx + t * 0.7, top + t * 0.9, t * 0.7)))
        up.merge(box(t * 0.1, t * 0.1, t * 0.1, "lamp_red", center=(cx + t * 0.7, top + t * 1.82, t * 0.7)))
        for s in (-1, 1):  # walls
            up.merge(box(t * 2.3, t * 0.25, t * 0.08, "titan_hull", center=(cx, top + t * 0.18, s * t * 1.12)))
            up.merge(box(t * 0.08, t * 0.25, t * 2.3, "titan_hull", center=(cx + s * t * 1.12, top + t * 0.18, 0.0)))


def _four_arms(m, sp, rng, mats):
    """A second, lower pair of arms (copies of the first) and their rig."""
    wa, th = sp["waist"], sp["torso_h"]
    rig_arms = []
    for tag, side in (("l", 1), ("r", -1)):
        up, fore = m.parts[f"arm_{tag}"], m.parts[f"forearm_{tag}"]
        m.add(f"arm_{tag}2", up.mesh.transformed(), (side * sp["shoulder_w"] * 0.95, wa + th * 0.5, 0.15), parent="torso")
        m.add(f"forearm_{tag}2", fore.mesh.transformed(), fore.offset, parent=f"arm_{tag}2")
        rig_arms.append({"upper": f"arm_{tag}2", "fore": f"forearm_{tag}2", "side": side, "rest": [0.2, -0.9],
                         "aim": [-0.3, -1.2], "weapon": "copy", "splay": 0.25})
        for name, sock in list(m.meta.get("sockets", {}).items()):
            if sock.get("part") == f"forearm_{tag}" and sock.get("kind") == "muzzle":
                asm.add_socket(m, f"{name}2", sock["pos"], sock["normal"], part=f"forearm_{tag}2", size=sock["size"],
                               kind="muzzle")
    m.meta["rig"]["arms"].extend(rig_arms)


def _wings(m, sp, rng, mats):
    """Wings of long vanes fanned from the back, and a halo of drones."""
    wa, th = sp["waist"], sp["torso_h"]
    cw, cd = sp["chest"]
    for tag, side in (("l", 1), ("r", -1)):
        w = Mesh()
        for j in range(5):
            ang = 0.35 + j * 0.28
            L = th * (2.2 - 0.22 * j)
            vane = F.plate(L, th * 0.22, 0.12, mats["armour"], (L / 2, 0.0, 0.0), edge=mats["trim"])
            vane.merge(box(L * 0.8, th * 0.05, 0.14, "thruster_glow", center=(L * 0.5, -th * 0.08, 0.0)))
            w.merge(vane.transformed(rot_z(ang - 0.9)))
        w.merge(F.drum(th * 0.15, 0.4, "z", (0.0, 0.0, 0.0), mats["frame"]))
        m.add(f"wing_{tag}", w.transformed(rot_y(0.0 if side > 0 else math.pi)), (side * cw * 0.3, wa + th * 0.75,
                                                                                -cd * 0.75), parent="torso")
    halo = Mesh()
    r = cw * 0.55
    for k in range(10):
        a = math.tau * k / 10
        halo.merge(F.plate(0.2, 0.08, 0.32, mats["armour"], (math.cos(a) * r, 0.0, math.sin(a) * r)).transformed())
        halo.merge(box(0.08, 0.04, 0.08, mats["glow"], center=(math.cos(a) * r, -0.05, math.sin(a) * r)))
    m.add("halo", halo.transformed(rot_x(-0.25)), (0.0, wa + th + cw * 0.55, -cd * 0.35), parent="torso")


def _city(m, sp, rng, mats):
    """A walking city: terraced blocks, towers, domes and a landing pad on the hull."""
    hull = m.parts["pelvis"].mesh
    bw, bh, bd = sp["body"]
    top = bh * 0.5
    hull.merge(box(bw * 0.68, 0.15, bd * 0.72, {"default": "titan_hull", "top": "concrete"}, center=(0.0, top + 0.075, 0.0)))
    top += 0.15
    for kk in range(34):
        x = rng.uniform(-0.3, 0.3) * bw
        z = rng.uniform(-0.32, 0.25) * bd
        w = rng.uniform(0.8, 2.0)
        h = rng.uniform(1.0, 4.5) * (1.5 if abs(x) < bw * 0.12 else 1.0)
        hull.merge(box(w, h, w, {"default": "titan_windows", "top": "panel_dark"}, center=(x, top + h / 2, z)))
    hull.merge(cylinder(1.0, 0.7, 10.0, "titan_windows", 8, "y", (0.0, top + 5.0, -bd * 0.05),
                        cap_mats=("panel_dark", "panel_dark")))  # the spire
    hull.merge(cylinder(0.08, 0.08, 3.0, "steel", 6, "y", (0.0, top + 11.5, -bd * 0.05)))
    hull.merge(box(0.3, 0.3, 0.3, "lamp_red", center=(0.0, top + 13.1, -bd * 0.05)))
    for s in (-1, 1):
        hull.merge(sphere(2.0, "glass", 4, 12, (s * bw * 0.22, top, bd * 0.24), hemisphere=True))
    hull.merge(cylinder(2.2, 2.2, 0.15, "tread_plate", 12, "y", (0.0, top + 0.08, -bd * 0.3),
                        cap_mats=("frame_dark", "squad_emblem")))  # a landing pad
    for s in (-1, 1):
        _side_windows(hull, s * bw * 0.5, -bh * 0.05, bh * 0.15, -bd * 0.3, bd * 0.3, s, 0.03)
    hull.merge(box(bw * 0.3, bh * 0.3, 0.04, "titan_hangar", center=(0.0, -bh * 0.05, bd * 0.5 + 0.02)))
    asm.add_socket(m, "hangar_bow", (0.0, -bh * 0.05, bd * 0.5), (0.0, 0.0, 1.0), part="pelvis", size=1.0, kind="hangar")
    asm.add_socket(m, "bridge", (0.0, top + 6.0, -bd * 0.05), (0.0, 1.0, 0.0), part="pelvis", size=0.5, kind="seat")


def _drake(m, sp, rng, mats):
    """A long neck with a sensor head, a tail of plates and a back of vents."""
    bw, bh, bd = sp["body"]
    a, fr = mats["armour"], mats["frame"]
    ny, nz = bh * 1.9, bd * 0.42
    neck = tube([(0.0, 0.0, 0.0), (0.0, ny * 0.55, nz * 0.45), (0.0, ny, nz)], [bw * 0.2, bw * 0.17, bw * 0.14], fr, 10)
    for j in range(5):
        f = 0.1 + 0.2 * j
        neck.merge(F.plate(bw * 0.36, bh * 0.2, bd * 0.08, a, (0.0, ny * f + bw * 0.15, nz * f), edge=mats["trim"]))
    hd = Mesh()
    hd.merge(F.plate(bw * 0.5, bh * 0.5, bd * 0.3, a, (0.0, 0.0, bd * 0.1), edge=mats["trim"]))
    hd.merge(box(bw * 0.36, bh * 0.2, bd * 0.3, a, center=(0.0, -bh * 0.2, bd * 0.3), top=(0.8, 0.8)))  # the jaw
    hd.merge(box(bw * 0.3, bh * 0.08, bd * 0.02, "thruster_glow", center=(0.0, -bh * 0.08, bd * 0.255)))
    for s in (-1, 1):
        hd.merge(F.lens((s * bw * 0.14, bh * 0.08, bd * 0.25), bw * 0.05, 1.0, mats["eye"], fr))
        hd.merge(box(bw * 0.06, bh * 0.5, bd * 0.16, mats["trim"], center=(s * bw * 0.2, bh * 0.4, -bd * 0.02),
                     top=(0.5, 0.4), shift=(0.0, -bd * 0.1)))  # horn vanes
    m.add("neck", neck, (0.0, bh * 0.1, bd * 0.42), parent="pelvis")
    m.add("head", hd, (0.0, ny, nz), parent="neck")
    m.meta["rig"]["head"] = "head"
    pts = [(0.0, 0.0, 0.0), (0.0, -bh * 0.1, -bd * 0.4), (0.0, -bh * 0.5, -bd * 0.8), (0.0, -bh * 0.9, -bd * 1.2)]
    tail = tube(pts, [bw * 0.2, bw * 0.15, bw * 0.1, bw * 0.04], fr, 8)
    for j in range(6):
        tt = j / 6
        p = (0.0, -bh * 0.08 - bh * 0.7 * tt * tt, -bd * (0.05 + 1.0 * tt))
        tail.merge(F.plate(bw * (0.3 - 0.035 * j), bh * 0.1, bd * 0.08, a, (p[0], p[1] + bw * (0.12 - 0.015 * j), p[2]),
                           edge=mats["trim"]))
    m.add("tail", tail, (0.0, 0.0, -bd * 0.48), parent="pelvis")


# --------------------------------------------------------------------------- the titans

def colossus(variant="bastion", seed=0, scheme="auto"):
    t = TITANS[variant]
    rng = random.Random(seed * 7919 + 41)
    mats = _mats(variant, scheme)
    name = f"titan_{variant}_{seed}"
    if "multi" in t:
        def extras(m, sp, rng_, mats_):
            if t.get("city"):
                _city(m, sp, rng_, mats_)
            if t.get("drake"):
                _drake(m, sp, rng_, mats_)
        m = B.multiped(name, LAYOUT, t["multi"], t["k"], rng, mats, extras, cell=CELL, kind="mech", mech_class="titan")
        lo, hi = m.parts["pelvis"].mesh.bounds()
        asm.box_collider(m, "pelvis", lo, hi)
    else:
        def extras(m, sp, rng_, mats_):
            _hull_details(m, sp, rng_, mats_, sp["limb"])
            if t.get("town"):
                _town(m, sp, rng_, mats_)
            if t.get("four_arms"):
                _four_arms(m, sp, rng_, mats_)
            if t.get("wings"):
                _wings(m, sp, rng_, mats_)
        m = B.humanoid(name, LAYOUT, t["spec"], t["k"], rng, mats, extras, cell=CELL, kind="mech", mech_class="titan")
        for part in ("torso", "pelvis"):
            lo, hi = m.parts[part].mesh.bounds()
            asm.box_collider(m, part, lo, hi)
    # titans are heavy: slower cycles than the frame's square-root rule
    m.meta["rig"]["cycle"] = round(m.meta["rig"]["cycle"] * 1.3, 3)
    m.meta.update(variant=variant, crew={"bastion": 4000, "ark": 12000}.get(variant, 300),
                  # its insides: procibattle.kits.titandecks, one level a deck
                  decks="walkable/titan", retile_budget=RETILE_BUDGET)
    return m


def colossus_clips(variant, seed=0, scheme="auto"):
    return F.walker_clips(colossus(variant, seed, scheme), run=False, boost=False)


# --------------------------------------------------------------------------- wrecks

WRECKS = ["head", "arm", "hand"]


def _sink(mesh, depth, tilt):
    """Turn a piece over and sink it into the ground."""
    g = mesh.transformed(rot_z(tilt[2]), rot_x(tilt[0]))
    lo, hi = g.bounds()
    return g.transformed(translate(-(lo[0] + hi[0]) / 2, -lo[1] - (hi[1] - lo[1]) * depth, -(lo[2] + hi[2]) / 2))


def wreck(variant="head", seed=0, scheme="auto"):
    """A fallen titan's head, arm or hand, half buried, with rubble round it (tens of metres across)."""
    rng = random.Random(seed * 31 + 5)
    src = colossus({"head": "warden", "arm": "warden", "hand": "seraph"}[variant], seed, scheme)
    if variant == "head":
        piece = _sink(src.parts["head"].mesh, 0.3, (0.3, 0.0, 0.5))
    elif variant == "arm":
        g = src.parts["arm_l"].mesh.transformed()
        g.merge(src.parts["forearm_l"].mesh, translate(*src.parts["forearm_l"].offset))
        piece = _sink(g, 0.25, (math.pi / 2 - 0.15, 0.0, 0.2))
    elif variant == "hand":
        fore = src.parts["forearm_l"].mesh
        lo, hi = fore.bounds()
        cut = Mesh()
        cut.tris = [tr for tr in fore.tris if min(p[1] for p in tr[:3]) < lo[1] + (hi[1] - lo[1]) * 0.45]
        piece = _sink(cut.transformed(scale(2.0)), 0.3, (-math.pi * 0.7, 0.0, 0.5))  # a bigger titan's hand
    else:
        raise ValueError(variant)
    lo, hi = piece.bounds()
    span = max(hi[0] - lo[0], hi[2] - lo[2])
    with uv_density(CELL):
        for _ in range(int(14 + span)):  # rubble, plates and torn frame
            a = rng.uniform(0, math.tau)
            r = span * rng.uniform(0.3, 0.6)
            s = span * rng.uniform(0.02, 0.07)
            mat = rng.choice(["concrete", "titan_hull", "frame_dark", "rust"])
            piece.merge(box(s * 1.6, s, s * 1.2, mat, center=(0.0, s * 0.3, 0.0)).transformed(
                translate(math.cos(a) * r, 0.0, math.sin(a) * r), rot_y(rng.uniform(0, math.pi)), rot_z(rng.uniform(-0.3, 0.3))))
        for _ in range(4):
            a = rng.uniform(0, math.tau)
            p0 = (math.cos(a) * span * 0.3, 0.0, math.sin(a) * span * 0.3)
            p1 = (p0[0] * 1.5, span * rng.uniform(0.1, 0.25), p0[2] * 1.5)
            piece.merge(F.strut(p0, p1, span * 0.012))
        piece.merge(cylinder(span * 0.6, span * 0.65, 0.3, "concrete", 16, "y", (0.0, -0.1, 0.0),
                             cap_mats=("concrete", "concrete")))  # broken ground
        piece.merge(cylinder(span * 0.45, span * 0.45, 0.02, "hull_plate_dark", 16, "y", (0.0, 0.06, 0.0)))  # scorching
    m = H.one(f"titan_wreck_{variant}_{seed}", piece, "prop", LAYOUT)
    lo, hi = piece.bounds()
    asm.box_collider(m, "body", (lo[0], 0.0, lo[2]), hi)
    m.meta.update(height=round(hi[1], 2), span=round(span, 2), retile_budget=RETILE_BUDGET)
    return m


register("titan", "colossus", colossus, list(TITANS), ("titan", "mech", "unit", "boss"), LAYOUT,
         clips=colossus_clips, params={"scheme": Param("auto", doc="the paint", choices=["auto"] + list(SCHEMES))},
         doc="kaiju-class titans: a 250 m bastion with a town on its shoulders, a gold paladin with a great sword, "
             "a four-armed warden, a winged seraph, an ark (a walking city) and a drake with a neck and tail")
register("titan", "wreck", wreck, WRECKS, ("titan", "prop", "ruin"), LAYOUT,
         params={"scheme": Param("auto", doc="the paint", choices=["auto"] + list(SCHEMES))},
         doc="a fallen titan's head, arm and hand, half buried in rubble")
