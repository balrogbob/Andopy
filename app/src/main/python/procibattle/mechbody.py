"""Bodies for the mech kits: one parametric armoured humanoid on the
procibattle.mechframe rig, built in design units (about ten to the
standing height) and scaled to metres, so a two-metre power suit, a
twelve-metre combat mech and a hundred-metre titan share one skeleton and
one walk. The kits pick proportions, a head, shoulders, a pack, weapons
and extras. Standard library only.

    m = humanoid("suit", "hangar", spec, k=0.23, rng=rng, mats=mats)

spec (design units): l1, l2 (thigh, shin), foot_h, foot_len, hip_w, pelvis
(w, h, d), waist, torso_h, chest (w, d), shoulder_w, l_up, l_fore, limb
(thickness), bulk (armour plate thickness), head ("helm", "dome",
"sensor", "crest", "hood" or "cockpit"), pauldron ("round", "block",
"layered" or None), pack ("pack", "jets", "reactor", "crane" or None),
right and left (a hand or a weapon: "hand", "rifle", "smg", "gatling",
"cannon", "claw", "blade", "shield", "beam", "drill", "fist",
"injector"), legs ("plantigrade" or "reverse"), tassets (bool), pods
(shoulder missile pods: bool), cannon (a back-mounted cannon over the
right shoulder: bool), mast (a sensor mast: bool), decals (bool).
mats: armour, trim, frame, glow, eye, metal and accent.
extras(m, spec, rng, mats): a hook to add more (in design units).
"""

import math

from . import assembly as asm
from . import mechframe as F
from .mesh import Mesh, box, cylinder, rot_x, sphere, translate, uv_density
from .shapes import rounded_rect

DEFAULT = dict(track_h=2.2, track_len=7.0, track_w=1.6, l1=2.3, l2=2.3, foot_h=0.45, foot_len=1.5, hip_w=0.75, pelvis=(1.5, 0.8, 1.0), waist=0.6,
               torso_h=2.6, chest=(2.4, 1.6), shoulder_w=1.55, l_up=1.7, l_fore=1.8, limb=0.55, bulk=0.22,
               head="helm", pauldron="round", pack="pack", right="rifle", left="hand", legs="plantigrade",
               tassets=True, pods=False, cannon=False, mast=False, decals=True, shell=True)


def _top(m):
    """The highest point of a model as it stands."""
    return round(max(p[1] for t in m.world_mesh().tris for p in t[:3]), 3)


def _ring(w, d, y, r=0.3, z=0.0):
    return [(x, y, z + zz) for x, zz in rounded_rect(w, d, min(r, w / 2 - 1e-3, d / 2 - 1e-3), 2)]


# --------------------------------------------------------------------------- limbs

def _segment(length, t, mats, bulk, front=True, back_ram=True, drum_top=True, taper=0.8):
    """A limb segment hanging from its pivot down to -length: a frame bar,
    armour shells front and sides, a joint drum at the pivot, a ram behind."""
    a = mats["armour"]
    m = box(t * 0.55, length, t * 0.55, mats["frame"], center=(0.0, -length / 2, 0.0))
    if drum_top:
        m.merge(F.drum(t * 0.42, t * 1.05, "x", (0.0, 0.0, 0.0), mats["frame"]))
    if front:
        m.merge(box(t * 1.05, length * 0.78, bulk * 1.2 + t * 0.4, {"default": a, "bottom": mats["frame"]},
                    center=(0.0, -length * 0.52, t * 0.12), top=(1.0 / taper, 1.0)))
        for s in (-1, 1):
            m.merge(F.plate(bulk * 0.8, length * 0.5, t * 0.8, a, (s * (t * 0.55 + bulk * 0.35), -length * 0.45, 0.0),
                            edge=mats["trim"]))
    if back_ram:
        m.merge(F.ram((0.0, -length * 0.12, -t * 0.42), (0.0, -length * 0.85, -t * 0.42), t * 0.12,
                      mats["frame"], "hydraulic"))
    return m


def _foot(spec, mats, reverse):
    """The foot: ankle drum at the pivot, sole under -foot_h, toe and heel plates (talons when reversed)."""
    t, fh, fl = spec["limb"], spec["foot_h"], spec["foot_len"]
    a = mats["armour"]
    m = F.drum(t * 0.38, t * 0.9, "x", (0.0, 0.0, 0.0), mats["frame"])
    m.merge(box(t * 1.2, fh * 0.35, fl, {"default": mats["frame"], "bottom": "rubber"},
                center=(0.0, -fh + fh * 0.175, fl * 0.18)))
    if reverse:
        for s in (-1, 0, 1):  # three splayed toes and a spur behind
            m.merge(box(t * 0.34, fh * 0.45, fl * 0.75, {"default": a, "bottom": "rubber"},
                        center=(s * t * 0.45, -fh * 0.72, fl * 0.42), top=(0.8, 0.7)))
        m.merge(box(t * 0.3, fh * 0.4, fl * 0.4, {"default": a, "bottom": "rubber"}, center=(0.0, -fh * 0.75, -fl * 0.3)))
    else:
        m.merge(F.plate(t * 1.15, fh * 0.55, fl * 0.55, a, (0.0, -fh * 0.5, fl * 0.42), edge=mats["trim"]))
        m.merge(F.plate(t * 1.0, fh * 0.6, fl * 0.3, a, (0.0, -fh * 0.48, -fl * 0.22), edge=mats["trim"]))
    m.merge(box(t * 0.8, fh * 0.55, t * 0.7, a, center=(0.0, -fh * 0.3, t * 0.12), top=(0.8, 0.8)))
    return m


def _treads(m, sp, mats, hip_y):
    """Two tread units under the pelvis, with road wheels as parts (they spin in the walk clip)."""
    L, W, H = sp["track_len"], sp["track_w"], sp["track_h"]
    gap = sp["pelvis"][0] * 0.5 + W * 0.5
    base = Mesh()
    wheels = []
    for side in (-1, 1):
        x = side * gap
        prof = [(-L / 2, H * 0.3), (-L / 2 + H * 0.35, 0.0), (L / 2 - H * 0.35, 0.0), (L / 2, H * 0.3),
                (L / 2 - H * 0.15, H * 0.85), (-L / 2 + H * 0.15, H * 0.85)]
        from .mesh import extrude
        base.merge(extrude(prof, W, {"default": "tread", "left": mats["frame"], "right": mats["frame"]}, x)
                   .transformed(translate(0.0, -hip_y, 0.0)))
        base.merge(F.plate(W * 1.15, H * 0.28, L * 0.92, mats["armour"], (x, H * 0.95 - hip_y, 0.0),
                           edge=mats["trim"]))  # the track skirt
        base.merge(box(W * 0.3, H * 0.12, L * 0.2, "vent_slats", center=(x, H * 1.12 - hip_y, -L * 0.25)))
        for k in range(5):
            z = -L * 0.36 + k * L * 0.18
            name = f"wheel_{'l' if side > 0 else 'r'}{k}"
            w = cylinder(H * 0.24, H * 0.24, W * 0.25, mats["frame"], 10, "x", (0.0, 0.0, 0.0),
                         cap_mats=("joint_cap", "joint_cap"))
            m.add(name, w, (x + side * W * 0.5, H * 0.3 - hip_y, z), parent="pelvis")
            wheels.append(name)
    base.merge(F.plate(gap * 2 - W * 0.4, H * 0.5, L * 0.6, mats["frame"], (0.0, H * 0.75 - hip_y, 0.0)))
    m.parts["pelvis"].mesh.merge(base)
    return wheels


# --------------------------------------------------------------------------- hands and weapons (down -Y from the wrist)

def _hand(t, mats):
    m = box(t * 0.75, t * 0.7, t * 0.45, mats["frame"], center=(0.0, -t * 0.35, 0.0))
    for k in range(4):
        m.merge(box(t * 0.15, t * 0.45, t * 0.22, mats["metal"], center=(-t * 0.27 + k * t * 0.18, -t * 0.88, t * 0.08)))
    m.merge(box(t * 0.17, t * 0.4, t * 0.2, mats["metal"], center=(t * 0.42, -t * 0.55, t * 0.16)))
    m.merge(F.plate(t * 0.8, t * 0.5, t * 0.15, mats["armour"], (0.0, -t * 0.38, -t * 0.27), edge=mats["trim"]))
    return m


def weapon(kind, t, mats, rng=None):
    """A weapon or tool hanging from the wrist (pointing down -Y; it points
    ahead when the forearm is raised). Returns (mesh, muzzle y or None)."""
    m = Mesh()
    a, f, g = mats["armour"], mats["frame"], "barrel_steel"
    if kind == "hand":
        return _hand(t, mats), None
    if kind in ("rifle", "smg"):
        L = t * (4.2 if kind == "rifle" else 2.8)
        m.merge(_hand(t, mats))
        m.merge(box(t * 0.5, L * 0.5, t * 0.75, {"default": a, "front": mats["trim"]},
                    center=(0.0, -t * 0.8 - L * 0.2, t * 0.55)))
        m.merge(cylinder(t * 0.12, t * 0.12, L * 0.55, g, 8, "y", (0.0, -t * 0.8 - L * 0.6, t * 0.62)))
        m.merge(box(t * 0.28, t * 0.6, t * 0.35, f, center=(0.0, -t * 1.3, t * 1.0)))  # the magazine
        m.merge(box(t * 0.16, t * 0.5, t * 0.16, f, center=(0.0, -t * 1.1, t * 0.98)))
        return m, -t * 0.8 - L * 0.88
    if kind == "gatling":
        L = t * 3.2
        m.merge(cylinder(t * 0.55, t * 0.55, L * 0.35, a, 10, "y", (0.0, -L * 0.18, 0.0), cap_mats=(f, f)))
        for k in range(6):
            ang = TAU * k / 6
            m.merge(cylinder(t * 0.1, t * 0.1, L * 0.7, g, 6, "y",
                             (math.cos(ang) * t * 0.28, -L * 0.62, math.sin(ang) * t * 0.28)))
        m.merge(cylinder(t * 0.45, t * 0.45, t * 0.12, f, 10, "y", (0.0, -L * 0.9, 0.0)))
        m.merge(box(t * 0.5, t * 0.9, t * 0.6, f, center=(t * 0.6, -L * 0.25, 0.0)))  # the ammo feed
        return m, -L
    if kind == "cannon":
        L = t * 4.0
        m.merge(F.plate(t * 1.0, L * 0.35, t * 1.0, a, (0.0, -L * 0.18, 0.0), edge=mats["trim"]))
        m.merge(cylinder(t * 0.28, t * 0.24, L * 0.7, g, 10, "y", (0.0, -L * 0.6, 0.0)))
        m.merge(cylinder(t * 0.36, t * 0.36, t * 0.5, f, 10, "y", (0.0, -L * 0.92, 0.0)))  # the muzzle brake
        return m, -L * 1.0
    if kind == "beam":
        L = t * 3.6
        m.merge(F.plate(t * 0.9, L * 0.45, t * 0.9, a, (0.0, -L * 0.22, 0.0), edge=mats["trim"]))
        for k in range(3):  # coils round the emitter
            m.merge(cylinder(t * 0.34, t * 0.34, t * 0.16, mats["glow"], 10, "y", (0.0, -L * (0.5 + 0.1 * k), 0.0)))
        m.merge(cylinder(t * 0.22, t * 0.3, L * 0.38, f, 10, "y", (0.0, -L * 0.62, 0.0)))
        m.merge(cylinder(t * 0.18, t * 0.18, t * 0.06, mats["glow"], 10, "y", (0.0, -L * 0.82, 0.0)))
        return m, -L * 0.84
    if kind == "claw":
        m.merge(box(t * 0.8, t * 0.6, t * 0.6, f, center=(0.0, -t * 0.3, 0.0)))
        for s in (-1, 1):
            m.merge(box(t * 0.2, t * 1.4, t * 0.35, a, center=(s * t * 0.32, -t * 1.1, 0.0), top=(1.0, 1.0),
                        shift=(-s * t * 0.1, 0.0)))
            m.merge(box(t * 0.2, t * 0.5, t * 0.35, mats["metal"], center=(s * t * 0.2, -t * 1.95, 0.0),
                        top=(0.5, 0.8)))
        return m, None
    if kind == "drill":
        m.merge(cylinder(t * 0.5, t * 0.5, t * 0.6, f, 10, "y", (0.0, -t * 0.3, 0.0)))
        for k in range(4):
            r0 = t * (0.45 - 0.1 * k)
            m.merge(cylinder(r0, r0 - 0.1 * t, t * 0.5, mats["metal"], 10, "y", (0.0, -t * (0.85 + 0.5 * k), 0.0)))
        m.merge(cylinder(t * 0.08, t * 0.01, t * 0.4, mats["metal"], 6, "y", (0.0, -t * 2.85, 0.0)))
        return m, None
    if kind == "blade":
        m.merge(_hand(t, mats))
        m.merge(box(t * 0.4, t * 0.5, t * 0.4, f, center=(0.0, -t * 1.1, 0.0)))
        # the blade narrows towards its tip: a box tapered at the bottom, flipped
        m.merge(box(t * 0.12, t * 5.0, t * 0.6, mats.get("blade", "energy_blade"), center=(0.0, t * 3.8, 0.0),
                    top=(1.0, 0.3)).transformed(rot_x(math.pi)))
        m.merge(box(t * 1.2, t * 0.18, t * 0.3, mats["metal"], center=(0.0, -t * 1.35, 0.0)))  # the guard
        return m, None
    if kind == "shield":
        m.merge(_hand(t, mats))
        m.merge(F.plate(t * 2.6, t * 4.2, t * 0.28, a, (t * 0.2, -t * 1.2, -t * 0.65), edge=mats["trim"]))
        m.merge(box(t * 1.8, t * 3.2, t * 0.04, "shield_face", center=(t * 0.2, -t * 1.2, -t * 0.81)))
        return m, None
    if kind == "fist":
        m.merge(box(t * 1.1, t * 1.0, t * 0.8, {"default": a, "bottom": mats["frame"]}, center=(0.0, -t * 0.5, 0.0)))
        for k in range(4):
            m.merge(box(t * 0.24, t * 0.3, t * 0.5, mats["metal"], center=(-t * 0.39 + k * t * 0.26, -t * 1.12, 0.12 * t)))
        return m, None
    if kind == "injector":
        m.merge(_hand(t, mats))
        m.merge(cylinder(t * 0.22, t * 0.22, t * 1.0, "glass", 8, "y", (t * 0.5, -t * 0.4, -t * 0.1)))
        m.merge(cylinder(t * 0.14, t * 0.14, t * 0.8, mats["glow"], 8, "y", (t * 0.5, -t * 0.4, -t * 0.1)))
        return m, None
    raise ValueError(f"unknown weapon {kind!r}")


TAU = 2 * math.pi


# --------------------------------------------------------------------------- heads

def head(style, s, mats, rng):
    """A head of size s sitting on y = 0 (its neck), facing +z."""
    a, f, eye = mats["armour"], mats["frame"], mats["eye"]
    m = cylinder(s * 0.22, s * 0.26, s * 0.3, f, 8, "y", (0.0, s * 0.15, 0.0))
    if style == "helm":
        m.merge(sphere(s * 0.5, a, 5, 10, (0.0, s * 0.62, 0.0), (0.9, 0.95, 1.0)))
        m.merge(F.plate(s * 0.78, s * 0.16, s * 0.3, eye, (0.0, s * 0.66, s * 0.38), bevel=s * 0.03, edge=f))
        m.merge(F.plate(s * 0.12, s * 0.42, s * 0.24, eye, (0.0, s * 0.45, s * 0.42), bevel=s * 0.03, edge=f))
        m.merge(F.plate(s * 0.7, s * 0.28, s * 0.3, a, (0.0, s * 0.3, s * 0.3), edge=mats["trim"]))  # the jaw
        for sd in (-1, 1):
            m.merge(F.drum(s * 0.14, s * 0.12, "x", (sd * s * 0.47, s * 0.62, 0.0), f))
    elif style == "dome":
        m.merge(sphere(s * 0.55, a, 5, 12, (0.0, s * 0.35, 0.0), (1.0, 0.9, 1.0), hemisphere=True))
        m.merge(box(s * 0.9, s * 0.1, s * 0.3, eye, center=(0.0, s * 0.6, s * 0.38), top=(0.8, 0.6)))
    elif style == "sensor":
        m.merge(F.plate(s * 0.9, s * 0.55, s * 0.8, a, (0.0, s * 0.55, 0.0), edge=mats["trim"]))
        for x, y, r in ((-0.2, 0.6, 0.12), (0.2, 0.6, 0.12), (0.0, 0.42, 0.08)):
            m.merge(F.lens((x * s, y * s, s * 0.42), r * s, 1.0, eye, f))
        m.merge(box(s * 0.05, s * 0.6, s * 0.05, mats["metal"], center=(s * 0.3, s * 1.1, -s * 0.2)))
    elif style == "crest":
        m.merge(F.plate(s * 0.75, s * 0.7, s * 0.85, a, (0.0, s * 0.62, 0.0), edge=mats["trim"]))
        m.merge(box(s * 0.08, s * 0.45, s * 0.9, mats["accent"], center=(0.0, s * 1.15, -s * 0.05), top=(1.0, 0.6),
                    shift=(0.0, -s * 0.15)))
        m.merge(F.plate(s * 0.66, s * 0.1, s * 0.12, eye, (0.0, s * 0.72, s * 0.44), bevel=s * 0.02, edge=f))
        m.merge(F.plate(s * 0.6, s * 0.3, s * 0.25, a, (0.0, s * 0.36, s * 0.38), edge=mats["trim"]))  # face guard
        for sd in (-1, 1):  # ear sensors
            m.merge(box(s * 0.1, s * 0.4, s * 0.2, mats["metal"], center=(sd * s * 0.42, s * 0.8, -s * 0.05),
                        top=(1.0, 0.5)))
    elif style == "hood":
        m.merge(F.plate(s * 1.1, s * 0.45, s * 0.9, a, (0.0, s * 0.45, -s * 0.05), edge=mats["trim"]))
        for k in range(3):
            m.merge(F.lens(((k - 1) * s * 0.26, s * 0.42, s * 0.42), s * 0.09, 1.0, eye, f))
    elif style == "cockpit":
        pass  # the canopy is on the chest
    else:
        raise ValueError(f"unknown head {style!r}")
    return m


# --------------------------------------------------------------------------- the body

def humanoid(name, layout, spec, k, rng, mats, extras=None, cell=1.0, kind="mech", **meta):
    """An armoured humanoid on the mechframe rig, `k` metres per design unit.
    cell: metres per texture tile."""
    sp = dict(DEFAULT, **spec)
    with uv_density(cell / k):
        m = _build(name, layout, sp, rng, mats, extras, kind, meta)
    out = asm.scaled(m, k)
    rig = out.meta["rig"]
    for key in ("hip_y", "stride", "lift"):
        rig[key] *= k
    for leg in rig["legs"]:
        leg["hip"] = [c * k for c in leg["hip"]]
        leg["rest"] = [c * k for c in leg["rest"]]
        for key in ("l1", "l2", "foot_h"):
            leg[key] *= k
    rig["cycle"] = round(1.0 * math.sqrt(k / 0.23), 3)
    F.rest(out)
    out.meta["height"] = _top(out)
    return out


def _build(name, layout, sp, rng, mats, extras, kind, meta):
    from .mesh import Model
    reverse = sp["legs"] == "reverse"
    tracked = sp["legs"] == "tracked"
    l1, l2, fh = sp["l1"], sp["l2"], sp["foot_h"]
    hip_y = (l1 + l2) * (0.82 if reverse else 0.94) + fh
    if tracked:
        hip_y = sp["track_h"] + sp["pelvis"][1] * 0.6
    t, bulk = sp["limb"], sp["bulk"]
    pw, ph, pd = sp["pelvis"]
    m = Model(name, dict({"atlas": layout, "kind": kind}, **meta))
    a, trim, fr = mats["armour"], mats["trim"], mats["frame"]

    # pelvis: the hip block, a crotch plate, hip drums and tassets
    pel = F.plate(pw, ph, pd, fr, (0.0, 0.0, 0.0), edge=fr)
    pel.merge(F.plate(pw * 0.5, ph * 1.1, bulk * 2, a, (0.0, -ph * 0.15, pd / 2 + bulk * 0.6), edge=trim))
    pel.merge(F.plate(pw * 0.8, ph * 0.7, bulk * 1.5, a, (0.0, 0.0, -pd / 2 - bulk * 0.5), edge=trim))
    for s in (-1, 1):
        pel.merge(F.drum(t * 0.5, t * 0.5, "x", (s * (sp["hip_w"] + t * 0.1), -ph * 0.15, 0.0), fr))
        if sp["tassets"]:
            pel.merge(F.plate(t * 1.2, ph * 1.3, t * 1.3, a, (s * (sp["hip_w"] + t * 0.85), -ph * 0.6, 0.0),
                              edge=trim))
    m.add("pelvis", pel, (0.0, hip_y, 0.0))

    # torso: abdomen and a lofted chest; shoulders, collar, pack
    cw, cd = sp["chest"]
    th = sp["torso_h"]
    wa = sp["waist"]
    tor = cylinder(pw * 0.32, pw * 0.36, wa, fr, 10, "y", (0.0, wa / 2, 0.0))
    tor.merge(F.bellows((0.0, 0.05, 0.0), (0.0, wa, 0.0), pw * 0.36, "bellows", 2))
    rings = [_ring(cw * 0.62, cd * 0.75, wa, 0.25), _ring(cw * 0.86, cd * 0.92, wa + th * 0.35, 0.3),
             _ring(cw, cd, wa + th * 0.75, 0.35), _ring(cw * 0.82, cd * 0.86, wa + th, 0.3)]
    from .mesh import loft
    if sp["shell"]:
        tor.merge(loft(rings, a, cap_mats=(fr, a)))
    # a chest plate over the front and a spine block behind
    if sp["shell"]:
        tor.merge(F.plate(cw * 0.6, th * 0.5, bulk * 1.2, a, (0.0, wa + th * 0.62, cd * 0.5 + bulk * 0.3), edge=trim,
                      top=trim))
    tor.merge(box(cw * 0.2, th * 0.7, cd * 0.2, fr, center=(0.0, wa + th * 0.5, -cd * 0.48)))
    for s in (-1, 1):  # side vents and lamps
        if not sp["shell"]:
            break
        tor.merge(box(bulk * 0.3, th * 0.25, cd * 0.4, "vent_slats", center=(s * cw * 0.47, wa + th * 0.45, 0.0)))
        tor.merge(box(cw * 0.06, cw * 0.04, bulk * 0.3, "lamp_white", center=(s * cw * 0.18, wa + th * 0.9,
                                                                             cd * 0.43 + bulk * 0.12)))
    if sp["decals"] and sp["shell"]:
        tor.merge(box(cw * 0.22, cw * 0.22, 0.02, mats.get("decal", "unit_marks"),
                      center=(cw * 0.2, wa + th * 0.62, cd * 0.5 + bulk * 0.9 + 0.012)))
    neck_y = wa + th
    if sp["head"] == "cockpit":
        tor.merge(F.plate(cw * 0.6, th * 0.28, bulk * 1.2, "cockpit_glass", (0.0, wa + th * 0.86, cd * 0.48),
                          edge=fr))
        tor.merge(F.plate(cw * 0.66, th * 0.08, bulk * 1.6, a, (0.0, wa + th * 1.0, cd * 0.46), edge=trim))
    if sp["shell"] and sp["head"] != "cockpit":
        tor.merge(cylinder(cw * 0.2, cw * 0.24, th * 0.12, fr, 10, "y", (0.0, neck_y + th * 0.04, 0.0)))
    elif sp["shell"]:  # a sensor hump over the cockpit
        tor.merge(F.plate(cw * 0.45, th * 0.12, cd * 0.4, a, (0.0, neck_y + th * 0.05, -cd * 0.05), edge=trim))
        tor.merge(F.lens((cw * 0.12, neck_y + th * 0.07, cd * 0.15 + 0.05), cw * 0.04, 1.0, mats["eye"], fr))
    pack = sp["pack"]
    if pack:
        py = wa + th * 0.55
        tor.merge(F.plate(cw * 0.7, th * 0.7, cd * 0.45, a, (0.0, py, -cd * 0.62), edge=trim))
        tor.merge(box(cw * 0.5, th * 0.35, 0.02, "vent_slats", center=(0.0, py + th * 0.1, -cd * 0.85 - 0.011)))
        if pack in ("jets", "reactor"):
            for s in (-1, 1):
                tor.merge(cylinder(cw * 0.12, cw * 0.16, th * 0.4, fr, 10, "y",
                                   (s * cw * 0.25, py - th * 0.38, -cd * 0.75), cap_mats=("thruster_glow", fr)))
                tor.merge(cylinder(cw * 0.1, cw * 0.1, th * 0.04, "thruster_glow", 10, "y",
                                   (s * cw * 0.25, py - th * 0.6, -cd * 0.75)))
        if pack == "reactor":
            tor.merge(cylinder(cw * 0.2, cw * 0.2, cd * 0.12, "reactor_core", 12, "z",
                               (0.0, py, -cd * 0.86 - cd * 0.06), cap_mats=(fr, "reactor_core")))
        if pack == "crane":
            tor.merge(F.ram((cw * 0.3, py + th * 0.3, -cd * 0.7), (cw * 0.42, py + th * 1.2, -cd * 0.2), t * 0.15,
                            fr, "hydraulic"))
            tor.merge(box(t * 0.3, t * 0.3, cd * 0.9, mats["accent"], center=(cw * 0.42, py + th * 1.25, cd * 0.05)))
            tor.merge(box(t * 0.15, t * 0.8, t * 0.15, "cable", center=(cw * 0.42, py + th * 0.9, cd * 0.45)))
    if sp["pods"]:
        for s in (-1, 1):
            c = (s * cw * 0.42, neck_y + th * 0.12, -cd * 0.15)
            tor.merge(F.plate(cw * 0.32, th * 0.26, cd * 0.6, a, c, edge=trim))
            tor.merge(box(cw * 0.26, th * 0.2, 0.02, "missile_pod", center=(c[0], c[1], c[2] + cd * 0.3 + 0.011)))
    if sp["cannon"]:
        c = (-cw * 0.38, neck_y + th * 0.15, -cd * 0.4)
        tor.merge(F.plate(cw * 0.26, th * 0.3, cd * 0.7, a, c, edge=trim))
        tor.merge(cylinder(t * 0.22, t * 0.2, cd * 2.2, "barrel_steel", 10, "z", (c[0], c[1] + th * 0.05, cd * 0.6)))
        tor.merge(cylinder(t * 0.3, t * 0.3, cd * 0.3, fr, 10, "z", (c[0], c[1] + th * 0.05, cd * 1.65)))
    if sp["mast"]:
        tor.merge(box(t * 0.12, th * 0.9, t * 0.12, mats["metal"], center=(cw * 0.3, neck_y + th * 0.4, -cd * 0.5)))
        tor.merge(F.lens((cw * 0.3, neck_y + th * 0.85, -cd * 0.5 + t * 0.12), t * 0.2, 1.0, mats["eye"], fr))
    m.add("torso", tor, (0.0, ph * 0.4, 0.0), parent="pelvis")
    hs = cw * 0.42
    if sp["head"] != "cockpit":
        m.add("head", head(sp["head"], hs, mats, rng), (0.0, neck_y + th * 0.08, cd * 0.05), parent="torso")

    # arms
    arms = []
    for side, tag in ((1, "l"), (-1, "r")):
        up = _segment(sp["l_up"], t, mats, bulk, back_ram=False)
        pd_ = sp["pauldron"]
        if pd_ == "round":
            up.merge(sphere(t * 1.6, a, 4, 10, (side * t * 0.2, t * 0.2, 0.0), (1.0, 0.75, 1.0), hemisphere=True))
            up.merge(cylinder(t * 1.6, t * 1.6, t * 0.4, trim, 10, "y", (side * t * 0.2, t * 0.0, 0.0)))
        elif pd_ == "block":
            up.merge(F.plate(t * 2.6, t * 1.6, t * 2.6, a, (side * t * 0.35, t * 0.35, 0.0), edge=trim))
        elif pd_ == "layered":
            for j in range(3):
                up.merge(F.plate(t * (2.8 - 0.3 * j), t * 0.55, t * (2.6 - 0.2 * j), a,
                                 (side * t * (0.4 + 0.15 * j), t * (0.6 - 0.5 * j), 0.0), edge=trim))
        if sp["decals"] and pd_ and tag == "l":
            up.merge(box(0.02, t * 0.9, t * 0.9, mats.get("badge", "squad_emblem"),
                         center=(side * (t * 1.65 + 0.012) if pd_ != "round" else side * t * 1.25, t * 0.25, 0.0)))
        up.merge(F.drum(t * 0.45, t * 0.9, "x", (0.0, -sp["l_up"], 0.0), fr))
        shoulder = (side * sp["shoulder_w"], wa + th * 0.85, 0.0)
        m.add(f"arm_{tag}", up, shoulder, parent="torso")
        fore = _segment(sp["l_fore"], t * 1.1, mats, bulk, drum_top=False, taper=0.85)
        fore.merge(F.bellows((0.0, -sp["l_fore"] * 0.9, 0.0), (0.0, -sp["l_fore"], 0.0), t * 0.35, "bellows", 1))
        kind_ = sp["right"] if tag == "r" else sp["left"]
        wmesh, muzzle = weapon(kind_, t, mats, rng)
        fore.merge(wmesh.transformed(translate(0.0, -sp["l_fore"], 0.0)))
        m.add(f"forearm_{tag}", fore, (0.0, -sp["l_up"], 0.0), parent=f"arm_{tag}")
        armed = kind_ not in ("hand", "shield", "claw", "fist", "injector", "drill")
        if muzzle is not None:
            asm.add_socket(m, f"muzzle_{tag}", (0.0, -sp["l_fore"] + muzzle, t * (0.62 if kind_ in ("rifle", "smg")
                                                                                     else 0.0)),
                           (0.0, -1.0, 0.0), part=f"forearm_{tag}", size=t * 0.3, kind="muzzle")
        if kind_ in ("hand", "rifle", "smg", "blade", "shield", "injector"):
            asm.add_socket(m, f"grip_{tag}", (0.0, -sp["l_fore"] - t * 0.6, 0.0), (0.0, -1.0, 0.0),
                           part=f"forearm_{tag}", size=t * 0.4, kind="grip")
        rest = (0.12, -1.05) if armed else (0.08, -0.25)
        aim = (-0.45, -1.1) if armed else ((-0.9, -0.4) if kind_ in ("blade", "fist", "claw", "drill")
                                          else (-0.3, -0.9))
        arms.append({"upper": f"arm_{tag}", "fore": f"forearm_{tag}", "side": side, "rest": list(rest),
                     "aim": list(aim), "weapon": kind_, "splay": 0.06})

    # legs (or a tread unit)
    legs, wheels = [], []
    if tracked:
        wheels = _treads(m, sp, mats, hip_y)
    for side, tag in ((1, "l"), (-1, "r")):
        if tracked:
            break
        hip = (side * (sp["hip_w"] + t * 0.1), -ph * 0.15, 0.0)
        th_ = _segment(l1, t * 1.1, mats, bulk)
        th_.merge(F.drum(t * 0.5, t * 1.15, "x", (0.0, -l1, 0.0), fr))
        m.add(f"thigh_{tag}", th_, hip, parent="pelvis")
        sh = _segment(l2, t, mats, bulk, drum_top=False)
        sh.merge(F.plate(t * 1.2, t * 0.9, bulk * 2 + t * 0.4, a, (0.0, -t * 0.1, t * 0.35), edge=trim))  # knee cap
        sh.merge(F.bellows((0.0, -t * 0.05, -t * 0.25), (0.0, -t * 0.6, -t * 0.32), t * 0.22, "bellows", 2))
        m.add(f"shin_{tag}", sh, (0.0, -l1, 0.0), parent=f"thigh_{tag}")
        m.add(f"foot_{tag}", _foot(sp, mats, reverse), (0.0, -l2, 0.0), parent=f"shin_{tag}")
        legs.append({"thigh": f"thigh_{tag}", "shin": f"shin_{tag}", "foot": f"foot_{tag}", "coxa": None,
                     "hip": list(hip), "l1": l1, "l2": l2, "reverse": reverse, "foot_h": fh,
                     "rest": [hip[0] * 1.02, sp["foot_len"] * (0.05 if not reverse else -0.25)],
                     "phase": 0.0 if side > 0 else 0.5})
    m.meta["rig"] = {"kind": "tracked" if tracked else "biped", "hip_y": hip_y, "legs": legs, "arms": arms,
                     "torso": "torso", "head": "head" if sp["head"] != "cockpit" else None, "wheels": wheels,
                     "jets": sp["pack"] in ("jets", "reactor"), "stride": l1 * 0.85, "lift": l1 * 0.22}
    top = ph * 0.4 + wa + th + (hs * 1.1 if sp["head"] != "cockpit" else th * 0.1)
    m.meta["height"] = hip_y + top
    if extras:
        extras(m, sp, rng, mats)
    return m


# --------------------------------------------------------------------------- many legs

MULTI = dict(n=4, body=(6.0, 2.4, 7.0), l1=4.5, l2=6.0, limb=0.9, reach=1.35, hip_y=4.2, turret="cannon",
             head="sensor", pods=False, decals=True, guns=2, gun="gatling", spine=False)


def _leg_seg(length, t, mats, tip=False):
    """A multi leg's bone, along +z from its pivot."""
    m = _segment(length, t, mats, t * 0.3, back_ram=not tip, drum_top=True, taper=0.75 if tip else 0.85)
    if tip:  # a pointed foot with a rubber pad
        m.merge(cylinder(t * 0.4, t * 0.12, t * 1.2, mats["frame"], 8, "y", (0.0, -length + t * 0.3, 0.0)))
        m.merge(sphere(t * 0.3, "rubber", 3, 8, (0.0, -length - t * 0.25, 0.0)))
    else:
        m.merge(F.drum(t * 0.45, t * 1.1, "x", (0.0, -length, 0.0), mats["frame"]))
    return m.transformed(rot_x(-math.pi / 2))


def multiped(name, layout, spec, k, rng, mats, extras=None, cell=1.0, kind="mech", **meta):
    """A walker on four or six splayed legs (knees up), a hull and a turret,
    `k` metres per design unit. Legs walk in diagonal pairs (four) or
    tripods (six)."""
    sp = dict(MULTI, **spec)
    with uv_density(cell / k):
        m = _build_multi(name, layout, sp, rng, mats, extras, kind, meta)
    out = asm.scaled(m, k)
    rig = out.meta["rig"]
    for key in ("hip_y", "stride", "lift"):
        rig[key] *= k
    for leg in rig["legs"]:
        leg["hip"] = [c * k for c in leg["hip"]]
        leg["rest"] = [c * k for c in leg["rest"]]
        for key in ("l1", "l2", "foot_h"):
            leg[key] *= k
    rig["cycle"] = round(1.2 * math.sqrt(k / 0.23) * 0.5, 3)
    F.rest(out)
    out.meta["height"] = _top(out)
    return out


def _build_multi(name, layout, sp, rng, mats, extras, kind, meta):
    from .mesh import Model, loft
    a, trim, fr = mats["armour"], mats["trim"], mats["frame"]
    bw, bh, bd = sp["body"]
    t = sp["limb"]
    n = sp["n"]
    m = Model(name, dict({"atlas": layout, "kind": kind}, **meta))
    hull = loft([_ring(bw * 0.7, bd * 0.7, -bh * 0.5, 0.5), _ring(bw, bd, -bh * 0.1, 0.6),
                 _ring(bw * 0.92, bd * 0.94, bh * 0.4, 0.5), _ring(bw * 0.7, bd * 0.75, bh * 0.5, 0.4)], a,
                cap_mats=(fr, a))
    hull.merge(F.plate(bw * 0.5, bh * 0.4, bd * 0.12, fr, (0.0, -bh * 0.05, bd * 0.48)))  # the bow plate
    hull.merge(box(bw * 0.4, bh * 0.2, 0.03, "vent_slats", center=(0.0, bh * 0.1, -bd * 0.47 - 0.015)))
    for s in (-1, 1):
        hull.merge(box(0.03, bh * 0.3, bd * 0.25, "heat_sink", center=(s * (bw * 0.46 + 0.015), bh * 0.1, -bd * 0.15)))
        hull.merge(box(bw * 0.06, bw * 0.06, 0.1, "lamp_amber", center=(s * bw * 0.3, -bh * 0.05, bd * 0.47)))
    if sp["spine"]:  # dorsal fins / a ridge
        for j in range(4):
            hull.merge(box(bw * 0.06, bh * 0.4, bd * 0.12, trim, center=(0.0, bh * 0.65, -bd * 0.3 + j * bd * 0.15),
                           top=(0.5, 0.5)))
    m.add("pelvis", hull, (0.0, sp["hip_y"], 0.0))

    # legs: hips round the hull's waist
    if n == 4:
        spots = [(1, 1), (-1, 1), (1, -1), (-1, -1)]
        phases = [0.0, 0.5, 0.5, 0.0]
    else:
        spots = [(1, 1), (-1, 1), (1, 0), (-1, 0), (1, -1), (-1, -1)]
        phases = [0.0, 0.5, 0.5, 0.0, 0.0, 0.5]
    legs = []
    reach = (sp["l1"] + sp["l2"]) * 0.5 * sp["reach"]
    for (sx, sz), ph in zip(spots, phases):
        tag = ("l" if sx > 0 else "r") + {1: "f", 0: "m", -1: "b"}[sz]
        hip = (sx * bw * 0.45, -bh * 0.15, sz * bd * 0.36)
        ang = math.atan2(sx * 1.0, sz * (0.9 if n == 4 else 0.45))  # splayed out, fore and aft
        coxa = F.drum(t * 0.8, t * 1.0, "y", (0.0, 0.0, 0.0), fr)
        coxa.merge(F.plate(t * 1.6, t * 0.9, t * 1.6, a, (0.0, t * 0.6, 0.0), edge=trim))
        m.add(f"coxa_{tag}", coxa, hip, parent="pelvis")
        femur = _leg_seg(sp["l1"], t * 1.1, mats)
        femur.merge(F.ram((0.0, t * 0.7, t * 0.3), (0.0, t * 0.75, sp["l1"] * 0.75), t * 0.16, fr, "hydraulic"))
        m.add(f"femur_{tag}", femur, (0.0, 0.0, 0.0), parent=f"coxa_{tag}")
        m.add(f"tibia_{tag}", _leg_seg(sp["l2"], t, mats, tip=True), (0.0, 0.0, sp["l1"]), parent=f"femur_{tag}")
        rest = (hip[0] + math.sin(ang) * reach, hip[2] + math.cos(ang) * reach)
        legs.append({"thigh": f"femur_{tag}", "shin": f"tibia_{tag}", "foot": None, "coxa": f"coxa_{tag}",
                     "hip": list(hip), "l1": sp["l1"], "l2": sp["l2"] + t * 0.55, "reverse": False,
                     "foot_h": 0.0, "rest": [rest[0], rest[1]], "phase": ph})

    # the turret with its guns
    tur = cylinder(bw * 0.3, bw * 0.34, bh * 0.25, fr, 12, "y", (0.0, bh * 0.12, 0.0))
    tur.merge(F.plate(bw * 0.55, bh * 0.55, bd * 0.45, a, (0.0, bh * 0.5, 0.0), edge=trim))
    if sp["head"]:
        hd = head(sp["head"], bw * 0.3, mats, rng)
        tur.merge(hd.transformed(translate(0.0, bh * 0.5, bd * 0.2)))
    if sp["decals"]:
        tur.merge(box(0.03, bh * 0.3, bh * 0.3, "unit_marks", center=(bw * 0.275 + 0.016, bh * 0.5, 0.0)))
    if sp["pods"]:
        for s in (-1, 1):
            c = (s * bw * 0.24, bh * 0.95, -bd * 0.08)
            tur.merge(F.plate(bw * 0.2, bh * 0.3, bd * 0.3, a, c, edge=trim))
            tur.merge(box(bw * 0.16, bh * 0.24, 0.03, "missile_pod", center=(c[0], c[1], c[2] + bd * 0.15 + 0.016)))
    m.add("torso", tur, (0.0, bh * 0.5, 0.0), parent="pelvis")
    arms = []
    for gi in range(sp["guns"]):
        side = 1 if gi == 0 else -1
        tag = "l" if side > 0 else "r"
        mount = F.drum(t * 0.55, t * 0.9, "x", (0.0, 0.0, 0.0), fr)
        gm, muzzle = weapon(sp["gun"], t * 0.9, mats, rng)
        mount.merge(gm.transformed(rot_x(-math.pi / 2), translate(0.0, 0.0, 0.0)))
        m.add(f"arm_{tag}", mount, (side * bw * 0.36, bh * 0.45, bd * 0.12), parent="torso")
        if muzzle is not None:
            asm.add_socket(m, f"muzzle_{tag}", (0.0, 0.0, -muzzle), (0.0, 0.0, 1.0), part=f"arm_{tag}", size=t * 0.3,
                           kind="muzzle")
        arms.append({"upper": f"arm_{tag}", "fore": None, "side": side, "rest": [0.0, 0.0], "aim": [-0.25, 0.0],
                     "weapon": sp["gun"], "splay": 0.0})
    if sp["turret"] == "cannon":
        g = F.drum(t * 0.6, bw * 0.2, "x", (0.0, 0.0, 0.0), fr)
        g.merge(cylinder(t * 0.35, t * 0.3, bd * 0.8, "barrel_steel", 10, "z", (0.0, 0.0, bd * 0.4)))
        g.merge(cylinder(t * 0.45, t * 0.45, t * 1.2, fr, 10, "z", (0.0, 0.0, bd * 0.8)))
        m.add("cannon", g, (0.0, bh * 0.65, bd * 0.2), parent="torso")
        asm.add_socket(m, "muzzle_main", (0.0, 0.0, bd * 0.8 + t * 0.6), (0.0, 0.0, 1.0), part="cannon", size=t * 0.4,
                       kind="muzzle")
        arms.append({"upper": "cannon", "fore": None, "side": 1, "rest": [0.0, 0.0], "aim": [-0.2, 0.0],
                     "weapon": "cannon", "splay": 0.0})
    elif sp["turret"] == "beam":
        g = F.drum(t * 0.6, bw * 0.2, "x", (0.0, 0.0, 0.0), fr)
        for kk in range(4):
            g.merge(cylinder(t * 0.55, t * 0.55, t * 0.25, mats["glow"], 10, "z", (0.0, 0.0, bd * 0.15 + kk * t * 0.6)))
        g.merge(cylinder(t * 0.32, t * 0.4, bd * 0.6, fr, 10, "z", (0.0, 0.0, bd * 0.35)))
        g.merge(cylinder(t * 0.25, t * 0.25, t * 0.08, mats["glow"], 10, "z", (0.0, 0.0, bd * 0.65)))
        m.add("cannon", g, (0.0, bh * 0.75, bd * 0.15), parent="torso")
        asm.add_socket(m, "muzzle_main", (0.0, 0.0, bd * 0.7), (0.0, 0.0, 1.0), part="cannon", size=t * 0.4,
                       kind="muzzle")
        arms.append({"upper": "cannon", "fore": None, "side": 1, "rest": [0.0, 0.0], "aim": [-0.15, 0.0],
                     "weapon": "beam", "splay": 0.0})
    m.meta["rig"] = {"kind": "multi", "hip_y": sp["hip_y"], "legs": legs, "arms": arms, "torso": "torso",
                     "head": None, "wheels": [], "jets": False, "stride": sp["l1"] * 0.5, "lift": sp["l1"] * 0.18}
    m.meta["height"] = sp["hip_y"] + bh * 1.2
    if extras:
        extras(m, sp, rng, mats)
    return m
