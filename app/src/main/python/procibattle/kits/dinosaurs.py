"""Dinosaurs and other big reptiles of the deep past, in the "alien" atlas
(built on procibattle.alien's body plans and parts, so they share its
prehistoric worlds' skins):

  dinosaurs/dino      tyrannosaur, raptor, compy (a small, quick hunter),
                      spinosaur (a sail-backed fisher), ornithomimid (a
                      fast, toothless runner), pachycephalosaur (a domed
                      head-butter), hadrosaur (a tube-crested duckbill),
                      sauropod (a long-necked giant), ceratopsian (frill and
                      three horns), stegosaur (plates and tail spikes),
                      ankylosaur (bony armour and a tail club), pterosaur
                      (a crested flyer) and plesiosaur (a long-necked
                      swimmer with four flippers)
  dinosaurs/skeleton  the same, as a museum mount: fossil bones on iron
                      rods over a stone plinth (meta["display"])

Params: age ("adult", "juvenile" or "hatchling": smaller, with a bigger
head), coat ("any" or one of the kind's skins), saddle (tack and a
"rider" seat socket on the kinds big enough to ride: drop a figure posed
with figure's "ride" clip on it) and, for skeletons, the pose ("stand" or
"roar").

Clips: idle, walk, run, attack, hit, die and eat; the walkers also swim
(paddling, the back at the water line, y = 0) and the pterosaur flies
(walk and run are its flight). The plesiosaur swims everywhere: its belly
is on y = 0 at rest (lift it into the water); walk is a slow swim, run a
fast one, and "swim" is the same as walk. meta["dino"] has the kind's
diet, temperament, herd size and length, meta["voice"] suggests foley for
alert, attack, hurt and die, and meta["walk_speed"] / meta["run_speed"] are
in m/s. A mount's meta["mount"] has the seat height and speeds.
"""

import math

from .. import alien, beast
from .. import assembly as asm
from ..mesh import Mesh, Model, apply, box, cylinder, scale, sphere, translate
from ..registry import Param, register
from . import houses as H
from .items import hoop

LAYOUT = "alien"
TAU = 2 * math.pi
AGES = {"adult": (1.0, 1.0), "juvenile": (0.45, 1.3), "hatchling": (0.14, 1.75)}  # size, head size

# kind: the alien archetype it starts from, changes to its spec, its parts [(part, {params})], skins,
# belly, accent (frills, crests, plates), size, role, temperament, herd, diet, rideable
DINOS = {
    "tyrannosaur": dict(arch="tyrant", spec=dict(snout=0.75, head=1.3), parts=[("brow_horns", {"size": 0.16})],
                        coats=["dino_mottle", "hide_brown", "dino_stripe", "dino_dusk"], belly="belly_cream",
                        accent="horn", size=1.1, role="apex", temperament="aggressive", herd=(1, 2),
                        diet="meat", ride=True),
    "raptor": dict(arch="raptor", parts=[("quill_crest", {"count": 9, "size": 0.12}), ("tail_fan", {"size": 0.3})],
                   coats=["down_brown", "feathers_grey", "dino_stripe", "down_red", "feathers_blue"],
                   belly="belly_pale", accent="down_red", size=1.8, role="hunter", temperament="aggressive",
                   herd=(3, 6), diet="meat", ride=True),
    "compy": dict(arch="raptor", spec=dict(arm=0.3, tail_len=1.5), parts=[("crest_fan", {"size": 0.05})],
                  coats=["scales_olive", "dino_mottle", "scales_ochre", "down_brown"], belly="belly_cream",
                  accent="dino_crest", size=0.42, role="critter", temperament="skittish", herd=(4, 10),
                  diet="meat", ride=False),
    "spinosaur": dict(arch="tyrant", spec=dict(snout=1.15, snout_r=0.17, head=1.25, head_r=0.3, neck=1.1, arm=1.1,
                                               arm_r=0.12, hip=2.2, tail_len=5.2, tail_r=0.42),
                      parts=[("sail", {"size": 1.7}), ("crest_fan", {"size": 0.15})],
                      coats=["dino_dusk", "scales_teal", "dino_mottle", "scales_slate"], belly="belly_pale",
                        accent="dino_crest", size=1.0, role="apex", temperament="territorial", herd=(1, 1),
                      diet="fish", ride=False),
    "ornithomimid": dict(arch="runner", spec=dict(length=1.2, hip=1.35, chest=(0.34, 0.4), hips=(0.32, 0.38), neck=0.95,
                                                 neck_r=0.08, tail_len=1.7, tail_r=0.16, arm=0.5),
                         parts=[("tail_fan", {"size": 0.35})],
                         coats=["down_brown", "feathers_grey", "dino_stripe", "spotted_tan"], belly="belly_cream",
                         accent="down_brown", size=1.1, role="grazer", temperament="skittish", herd=(4, 12),
                         diet="plants", ride=True),
    "pachycephalosaur": dict(arch="crested", spec=dict(length=1.7, hip=1.25, chest=(0.36, 0.46), hips=(0.36, 0.44),
                                                       neck=0.5, head=0.5, snout=0.25, tail_len=2.2),
                             parts=[("dome", {"size": 0.42}), ("brow_horns", {"size": 0.08})],
                             coats=["hide_olive", "dino_stripe", "hide_ochre", "dino_mottle"], belly="belly_cream",
                             accent="osteoderm", size=1.0, role="grazer", temperament="territorial", herd=(2, 6),
                             diet="plants", ride=True),
    "hadrosaur": dict(arch="crested", parts=[("crest_tube", {"size": 1.0})],
                      coats=["dino_stripe", "hide_olive", "scales_ochre", "dino_mottle"], belly="belly_cream",
                      accent="dino_crest", size=1.15, role="grazer", temperament="skittish", herd=(6, 14),
                      diet="plants", ride=True),
    "sauropod": dict(arch="longneck", spec=dict(neck=5.0, tail_len=6.4), parts=[],
                     coats=["hide_ash", "hide_olive", "dino_mottle", "hide_brown"], belly="belly_pale",
                     accent="osteoderm", size=1.35, role="grazer", temperament="passive", herd=(3, 8),
                     diet="plants", ride=True),
    "ceratopsian": dict(arch="horned", parts=[("frill", {"size": 1.3}), ("nose_horn", {"size": 0.35}),
                                              ("brow_horns", {"size": 0.95})],
                        coats=["hide_brown", "dino_stripe", "hide_ochre", "dino_mottle"], belly="belly_cream",
                        accent="dino_crest", size=1.05, role="grazer", temperament="territorial", herd=(3, 8),
                        diet="plants", ride=True),
    "stegosaur": dict(arch="plated", parts=[("plates", {"count": 11, "size": 0.8}), ("tail_spikes", {"size": 0.7})],
                      coats=["dino_mottle", "hide_olive", "dino_stripe", "hide_ochre"], belly="belly_cream",
                      accent="dino_crest", size=1.15, role="grazer", temperament="territorial", herd=(2, 5),
                      diet="plants", ride=False),
    "ankylosaur": dict(arch="armoured", parts=[("osteoderms", {"count": 26}), ("tail_club", {"size": 0.5}),
                                               ("shoulder_spikes", {"size": 0.45})],
                       coats=["hide_brown", "dino_mottle", "hide_ash", "hide_ochre"], belly="belly_pale",
                       accent="osteoderm", size=1.1, role="grazer", temperament="passive", herd=(1, 3),
                       diet="plants", ride=True),
    "pterosaur": dict(arch="skywing", spec=dict(span=4.2, beak=0.6, hover=5.0), parts=[("crest_fan", {"size": 0.35})],
                      coats=["hide_ash", "dino_dusk", "hide_ochre", "down_brown"], belly="belly_pale",
                      accent="dino_crest", size=1.0, role="flyer", temperament="skittish", herd=(2, 8),
                      diet="fish", ride=False),
    "plesiosaur": dict(arch=None, coats=["dino_dusk", "scales_slate", "hide_ash", "scales_teal"], belly="belly_pale",
                       accent="dino_dusk", size=1.0, role="hunter", temperament="territorial", herd=(1, 3),
                       diet="fish", ride=False),
}
KINDS = list(DINOS)
COATS = sorted({c for d in DINOS.values() for c in d["coats"]})
VOICES = {"apex": ("roar", "roar", "growl", "roar"), "hunter": ("screech", "hiss", "screech", "screech"),
          "critter": ("squeak", "hiss", "squeak", "squeak"), "grazer": ("bellow", "grunt", "grunt", "bellow"),
          "flyer": ("screech", "screech", "squeak", "screech")}


def _rng(*key):
    return H.rng_for("dinosaurs", *key)


def _coat(d, coat, rng):
    if coat in (None, "any"):
        return rng.pick(d["coats"])
    return coat


def species(kind, seed=0, age="adult", coat="any"):
    """The alien-style species dict (procibattle.alien) of a dinosaur kind."""
    d = DINOS[kind]
    a = alien.ARCHETYPES[d["arch"]]
    size, head = AGES[age]
    rng = _rng("coat", kind, seed)
    spec = dict(a["spec"], **d.get("spec", {}))
    for f in ("head", "head_r", "snout", "snout_r"):
        if f in spec:
            spec[f] = spec[f] * head
    if "eyes" not in spec and a["plan"] != "flyer":
        spec["eyes"] = "eye_amber" if d["role"] in ("apex", "hunter") else "eye_black"
    skin = _coat(d, coat, rng)
    if a["plan"] == "flyer":
        spec.update(coat=skin, wing_mat="membrane", eyes="eye_black", beak_mat="horn", feet="claw")
    else:
        spec.update(coat=skin, belly=d["belly"], skin="maw", horn_mat="horn", feet="claw")
        spec.setdefault("eyes", "eye_amber")
    voice = VOICES[d["role"]]
    return {"name": kind, "theme": "prehistoric", "archetype": d["arch"], "label": kind, "plan": a["plan"],
            "role": d["role"], "temperament": d["temperament"], "herd": list(d["herd"]), "size": d["size"] * size,
            "spec": spec, "accent": d["accent"], "voice": list(voice), "seed": seed, "id": f"dino-{kind}",
            "parts": [dict(p, part=n) for n, p in d.get("parts", [])]}


# --------------------------------------------------------------------------- tack

def _back_top(m, z, skins):
    """The top (y) and half width of the body's back around z (body space), measured on its skin only
    (not the spikes, plates or studs on it): the rings of the body nearest z."""
    pts = [p for tri in m.parts["body"].mesh.tris if tri[6] in skins for p in tri[:3]]
    band = 0.12 * max(0.5, m.meta.get("length", 1.0))
    near = []
    while not near:
        near = [p for p in pts if abs(p[2] - z) < band]
        band *= 1.5
    return max(p[1] for p in near), max(abs(p[0]) for p in near)


def _saddle(m, rng, skins):
    """A blanket, seat, cantle and pommel, straps and stirrups on the back, and a "rider" socket."""
    plan = m.meta["plan"]
    L = m.meta["length"]
    z = L * (0.22 if plan == "biped" else 0.12 if m.meta["creature"] == "longneck" else 0.02)
    if plan == "flyer":
        z = 0.0
    top, half = _back_top(m, z, skins)
    cloth = rng.pick(["cloth_red", "cloth_blue", "cloth_green", "cloth_woven", "cloth_maroon"])
    body = m.parts["body"].mesh
    w = min(half * 1.6, 0.62)
    body.merge(box(w, 0.025, 0.7, cloth, center=(0.0, top + 0.005, z)))
    for s in (1, -1):  # the blanket's flaps
        body.merge(box(0.02, 0.28, 0.6, cloth, center=(s * (w / 2 + 0.005), top - 0.12, z)))
    body.merge(box(0.4, 0.07, 0.5, "leather", center=(0.0, top + 0.05, z)))
    body.merge(box(0.36, 0.12, 0.06, "leather_dark", center=(0.0, top + 0.12, z - 0.22)))  # cantle
    body.merge(box(0.18, 0.13, 0.06, "leather_dark", center=(0.0, top + 0.13, z + 0.23)))  # pommel
    body.merge(sphere(0.035, "brass", 3, 6, center=(0.0, top + 0.21, z + 0.23)))
    for s, side in ((1, "l"), (-1, "r")):  # straps down the flanks and the stirrups
        x = s * (w / 2 + 0.03)
        foot = top - 0.62
        body.merge(box(0.015, top - foot, 0.04, "leather_dark", center=(x, (top + foot) / 2, z)))
        body.merge(hoop(0.06, 0.01, "iron", 0.0, 10, "x", (x, foot, z), 1.15))
        asm.add_socket(m, f"stirrup_{side}", (x, foot - 0.05, z), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body",
                       size=0.1, kind="foot")
    seat = (0.0, top + 0.09, z)
    asm.add_socket(m, "rider", seat, (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=0.4, kind="seat")
    world = apply(m.world_matrix("body"), seat)
    m.meta["mount"] = {"seat": round(world[1], 3), "walk_speed": m.meta["walk_speed"],
                       "run_speed": m.meta["run_speed"], "carry": int(min(400, 60 + 40 * world[1]))}


# --------------------------------------------------------------------------- the plesiosaur

PLESIO_GAIT = {"walk": (16, 0.35), "run": (10, 0.6), "swim": (16, 0.35)}  # frames, stroke


def _plesiosaur(sp, k, name):
    """A barrel body, a long neck of four segments, a small toothy head, four flippers and a short tail.
    Faces +Z, its belly on y = 0."""
    coat, belly = sp["spec"]["coat"], sp["spec"]["belly"]
    L = 3.2 * k
    r = 0.55 * k
    m = Model(name, {"atlas": LAYOUT, "kind": "creature", "plan": "swimmer", "root": "body", "length": L})
    pts = [(0.0, 0.0, z * L) for z in (-0.5, -0.35, -0.1, 0.15, 0.38, 0.5)]
    radii = [(r * a, r * b) for a, b in ((0.35, 0.3), (0.8, 0.7), (1.0, 0.82), (1.0, 0.82), (0.75, 0.65),
                                          (0.4, 0.36))]
    m.add("body", beast.tube(pts, radii, coat, 12, belly=belly), (0.0, r * 0.82, 0.0))
    seg = 0.62 * k
    parent, at = "body", (0.0, r * 0.15, L * 0.5)
    neck = []
    for i in range(4):
        r0, r1 = r * (0.38 - 0.06 * i), r * (0.32 - 0.06 * i)
        m.add(f"neck_{i}", beast.tube([(0.0, 0.0, 0.0), (0.0, 0.0, seg * 1.05)], [r0, r1], coat, 8, belly=belly),
              at, (-0.18 if i == 0 else 0.03, 0.0, 0.0), parent=parent)
        neck.append(f"neck_{i}")
        parent, at = f"neck_{i}", (0.0, 0.0, seg)
    h = 0.34 * k
    head = beast.tube([(0.0, 0.0, 0.0), (0.0, 0.02 * k, h * 0.6), (0.0, -0.02 * k, h * 1.3)],
                      [r * 0.15, r * 0.17, r * 0.06], coat, 8, belly=belly)
    beast._eyes(head, (0.0, r * 0.12, h * 0.55), r * 0.12, 0.035 * k, "eye_black")
    m.add("head", head, at, (0.15, 0.0, 0.0), parent=parent)
    jaw = beast.tube([(0.0, 0.0, 0.0), (0.0, 0.0, h * 1.15)], [r * 0.11, r * 0.04], belly, 6)
    for i in range(5):
        for s in (1, -1):
            c = (s * r * 0.07, r * 0.02, h * (0.35 + 0.15 * i))
            jaw.merge(beast.cone(c, (c[0], c[1] + 0.05 * k, c[2] + 0.01 * k), 0.012 * k, "teeth", 3))
    m.add("jaw", jaw, (0.0, -r * 0.08, h * 0.1), parent="head")
    for leg, z, size in (("f", L * 0.2, 1.0), ("b", -L * 0.22, 0.85)):
        for side, s in (("l", 1), ("r", -1)):
            span = 1.15 * k * size
            fl = Mesh()
            fl.merge(beast.sheet([(0.0, 0.0, 0.18 * k * size), (s * span, -0.02 * k, -0.08 * k * size),
                                  (s * span * 0.6, 0.0, -0.2 * k * size), (0.0, 0.0, -0.16 * k * size)], coat))
            fl.merge(beast.tube([(0.0, 0.0, 0.0), (s * span * 0.95, -0.02 * k, -0.06 * k)],
                                [0.07 * k * size, 0.02 * k], coat, 5))
            m.add(f"flipper_{leg}{side}", fl, (s * r * 0.8, -r * 0.25, z), (0.0, 0.0, -s * 0.2), parent="body")
    tail = beast.tube([(0.0, 0.0, 0.0), (0.0, 0.0, -0.7 * k), (0.0, 0.0, -1.2 * k)], [r * 0.3, r * 0.18, r * 0.04],
                      coat, 7, belly=belly)
    m.add("tail_0", tail, (0.0, 0.0, -L * 0.48), (0.04, 0.0, 0.0), parent="body")
    m.meta.update(neck=neck, tail=["tail_0"], flippers=[n for n in m.parts if n.startswith("flipper_")])
    m.meta["rest"] = {n: p.rot for n, p in m.parts.items() if p.rot != beast.ZERO}
    m.meta["root_offset"] = m.parts["body"].offset
    m.meta["rig"] = {"bones": [{"name": n, "parent": p.parent} for n, p in m.parts.items()]}
    m.meta["walk_speed"], m.meta["run_speed"] = round(0.7 * L / 3.2 * 2, 3), round(2.2 * L / 3.2 * 2, 3)
    return m


def _plesio_clips(m, kinds):
    neck, flippers = m.meta["neck"], m.meta["flippers"]
    L = m.meta["length"]
    out = {}

    def stroke(t, amount, r):
        for n in flippers:
            front, s = n[-2] == "f", 1 if n.endswith("l") else -1
            a = TAU * (t + (0.0 if front else 0.5))
            r[n] = (amount * 0.6 * math.sin(a + 0.5), 0.0, s * amount * math.sin(a))
        return r

    for kind in kinds:
        frames = []
        loop = kind in ("idle", "walk", "run", "swim")
        if kind == "idle":
            for i in range(16):
                t = i / 16
                r = stroke(t, 0.12, {"tail_0": (0.0, 0.1 * math.sin(TAU * t), 0.0)})
                for j, n in enumerate(neck):
                    r[n] = (0.0, 0.08 * math.sin(TAU * t - j * 0.6), 0.0)
                frames.append(beast.pose(m, r, {"body": (0.0, 0.02 * L * math.sin(TAU * t), 0.0)}))
        elif kind in PLESIO_GAIT:
            n_, amount = PLESIO_GAIT[kind]
            for i in range(n_):
                t = i / n_
                r = stroke(t, amount, {"tail_0": (0.0, 0.15 * math.sin(TAU * t), 0.0),
                                       "body": (0.03 * math.sin(TAU * t * 2), 0.0, 0.0)})
                for j, n in enumerate(neck):
                    r[n] = (0.0, 0.05 * math.sin(TAU * t - j * 0.7), 0.0)
                frames.append(beast.pose(m, r))
        elif kind == "attack":  # the neck draws back in an S, then strikes, jaws wide
            back = {neck[0]: (-0.35, 0.0, 0.0), neck[1]: (0.4, 0.0, 0.0), neck[2]: (0.35, 0.0, 0.0),
                    neck[3]: (-0.3, 0.0, 0.0), "jaw": (0.3, 0.0, 0.0)}
            strike = {neck[0]: (0.05, 0.0, 0.0), neck[1]: (-0.05, 0.0, 0.0), "head": (0.1, 0.0, 0.0),
                      "jaw": (0.7, 0.0, 0.0)}
            bite = dict(strike, jaw=(0.0, 0.0, 0.0))
            keys = [(0.0, {}, {}), (0.35, back, {}), (0.55, strike, {}), (0.7, bite, {}), (1.0, {}, {})]
            for i in range(10):
                r, mv = beast._keyed(keys, i / 9)
                frames.append(beast.pose(m, r, mv))
        elif kind == "hit":
            keys = [(0.0, {}, {}), (0.3, {neck[0]: (-0.3, 0.0, 0.0), "jaw": (0.4, 0.0, 0.0), "body": (0.0, 0.0, 0.2)},
                                    {}), (1.0, {}, {})]
            for i in range(6):
                r, mv = beast._keyed(keys, i / 5)
                frames.append(beast.pose(m, r, mv))
        elif kind == "die":  # rolls belly up, the neck sagging
            for i in range(12):
                e = beast._ease(min(1.0, i / 9))
                r = {"body": (0.0, 0.0, math.pi * e), "jaw": (0.4 * e, 0.0, 0.0)}
                for n in neck:
                    r[n] = (0.15 * e, 0.0, 0.0)
                frames.append(beast.pose(m, r, {"body": (0.0, 0.5 * L * 0.17 * e, 0.0)}))
        elif kind == "eat":  # snapping at fish: quick sideways darts of the head
            for i in range(12):
                t = i / 12
                r = stroke(t, 0.1, {neck[3]: (0.0, 0.4 * math.sin(TAU * t * 2), 0.0),
                                    "jaw": (0.4 * max(0.0, math.sin(TAU * t * 4)), 0.0, 0.0)})
                frames.append(beast.pose(m, r))
        else:
            raise ValueError(f"unknown clip {kind!r}")
        out[kind] = {"models": frames, "fps": beast.FPS, "loop": loop, "rigid": True}
    return out


# --------------------------------------------------------------------------- the assets

def dino(variant="tyrannosaur", seed=0, age="adult", coat="any", saddle=False):
    d = DINOS[variant]
    rng = _rng("one", variant, seed)
    size, head = AGES[age]
    if variant == "plesiosaur":
        sp = {"spec": {"coat": _coat(d, coat, _rng("coat", variant, seed)), "belly": d["belly"]}}
        k = d["size"] * size * (1.0 if not seed else rng.uniform(0.93, 1.07))
        m = _plesiosaur(sp, k, f"plesiosaur_{seed}")
        m.meta["head_scale"] = head
        if head != 1.0:
            m.parts["head"].mesh = m.parts["head"].mesh.transformed(_scale3(head))
            m.parts["jaw"].mesh = m.parts["jaw"].mesh.transformed(_scale3(head))
        m.meta["voice"] = alien._voice(VOICES["hunter"], k)
    else:
        sp = species(variant, seed, age, coat)
        m = alien.build(sp, seed)
    m.name = f"{variant}_{age}_{seed}" if age != "adult" else f"{variant}_{seed}"
    m.meta.update(kind="creature", dino=variant, age=age,
                  diet=d["diet"], role=d["role"], temperament=d["temperament"], herd=list(d["herd"]))
    if saddle and d["ride"] and age == "adult":
        _saddle(m, rng, {sp["spec"]["coat"], sp["spec"].get("belly")})
    (x0, y0, z0), (x1, y1, z1) = m.world_mesh().bounds()
    m.meta["height"] = round(y1, 4)
    m.meta["footprint"] = [round(x1 - x0, 3), round(z1 - z0, 3)]
    m.meta["length_m"] = round(z1 - z0, 2)
    return m


def _scale3(k):
    return scale(k, k, k)


CLIP_KINDS = {"quadruped": beast.CLIPS + beast.GRAZE + beast.SWIM, "biped": beast.CLIPS + beast.GRAZE + beast.SWIM,
              "flyer": beast.CLIPS, "swimmer": beast.CLIPS + beast.GRAZE + ["swim"]}


def dino_clips(variant, seed=0, **params):
    m = dino(variant, seed, **params)
    kinds = CLIP_KINDS[m.meta["plan"]]
    if m.meta["plan"] == "swimmer":
        return _plesio_clips(m, kinds)
    return beast.clips(m, kinds)


# --------------------------------------------------------------------------- museum skeletons

def _bone(a, b, r, mat="fossil"):
    """A bone from a to b: a shaft with knobbed ends."""
    out = beast.tube([a, b], [r, r * 0.8], mat, 6)
    out.merge(sphere(r * 1.35, mat, 3, 6, center=a))
    out.merge(sphere(r * 1.2, mat, 3, 6, center=b))
    return out


def _skeleton_of(m):
    """Fossil bones for a posed model: skulls and frills kept (turned to bone), the spine as a run of
    vertebrae with ribs, and each limb, neck and tail bone as a knobbed shaft. One mesh, world space."""
    out = Mesh()
    parts = m.parts
    kids = {}
    for n, p in parts.items():
        kids.setdefault(p.parent, []).append(n)
    W = {n: m.world_matrix(n) for n in parts}
    org = {n: apply(W[n], (0.0, 0.0, 0.0)) for n in parts}
    keep = {"head", "jaw"}
    dark = {"eye_amber", "eye_black", "eye_yellow", "eye_green", "eye_red", "maw"}
    for n in parts:
        if n in keep:
            for a, b, c, ua, ub, uc, mat in parts[n].mesh.tris:
                pa, pb, pc = (apply(W[n], q) for q in (a, b, c))
                out.tris.append((pa, pb, pc, ua, ub, uc, "rock_dark" if mat in dark else "fossil"))
    # the body: vertebrae along its length and ribs hanging round the chest
    (bx0, by0, bz0), (bx1, by1, bz1) = parts["body"].mesh.bounds()
    L = bz1 - bz0
    r = max(0.015, L * 0.025, (m.meta.get("footprint") or [0.0])[0] * 0.006)
    nv = 14
    spine = []
    for i in range(nv + 1):
        z = bz0 + L * (0.04 + 0.92 * i / nv)
        top, half = -math.inf, 0.0
        lo = math.inf
        for tri in parts["body"].mesh.tris:
            for p in tri[:3]:
                if abs(p[2] - z) < L * 0.05:
                    top, lo, half = max(top, p[1]), min(lo, p[1]), max(half, abs(p[0]))
        if top == -math.inf:
            continue
        mid = top - (top - lo) * 0.18
        spine.append((z, mid, top, lo, half))
    for (z0, y0, *_), (z1, y1, *_) in zip(spine, spine[1:]):
        out.merge(_bone(apply(W["body"], (0.0, y0, z0)), apply(W["body"], (0.0, y1, z1)), r))
    for z, mid, top, lo, half in spine:
        a = apply(W["body"], (0.0, mid, z))
        out.merge(cylinder(r * 0.5, r * 0.4, (top - mid) * 0.9, "fossil", 4, "y",
                           apply(W["body"], (0.0, (top + mid) / 2, z))))  # the spine's upright process
        if bz0 + L * 0.3 < z < bz0 + L * 0.85:  # ribs: down and round each side to the belly
            for s in (1, -1):
                pts = [a]
                for t in (0.35, 0.7, 1.0):
                    ang = t * math.pi * 0.62
                    pts.append(apply(W["body"], (s * half * 0.92 * math.sin(ang), mid - (mid - lo) * 0.9 *
                                                 (1 - math.cos(ang)) / (1 - math.cos(math.pi * 0.62)), z)))
                out.merge(beast.tube(pts, [r * 0.45, r * 0.4, r * 0.32, r * 0.2], "fossil", 4))
    # limbs, necks, tails and wings: each bone from its joint to its child's (or along its own mesh)
    for n in parts:
        if n in keep or n == "body":
            continue
        rr = r * (1.4 if n.startswith(("upper_", "lower_")) else 0.9)
        ends = [org[c] for c in kids.get(n, []) if c not in keep and c != "jaw"]
        if not ends:  # a foot, a tail's tip, a hand, a wingtip: to the far end of its mesh
            (x0, y0, z0), (x1, y1, z1) = parts[n].mesh.bounds()
            far = max([(x0, y0, z0), (x1, y1, z1), ((x0 + x1) / 2, y0, (z0 + z1) / 2), ((x0 + x1) / 2, y1, z1),
                       ((x0 + x1) / 2, (y0 + y1) / 2, z0), ((x0 + x1) / 2, (y0 + y1) / 2, z1)],
                      key=lambda q: q[0] * q[0] + q[1] * q[1] + q[2] * q[2])
            ends = [apply(W[n], far)]
        for e in ends:
            out.merge(_bone(org[n], e, rr))
    return out


def skeleton(variant="tyrannosaur", seed=0, pose="stand"):
    """A museum mount: the kind's bones on iron rods over a stone plinth."""
    m = dino(variant, 0, "adult", DINOS[variant]["coats"][0])
    if pose == "roar":
        clip = beast.clips(m, ["attack"])["attack"]["models"] if m.meta["plan"] != "swimmer" else \
            _plesio_clips(m, ["attack"])["attack"]["models"]
        m = clip[len(clip) // 2]
    if variant == "pterosaur":  # mounted wings spread, at head height
        beast._lift(m, 2.2 - m.parts["body"].offset[1])
    elif variant == "plesiosaur":
        beast._lift(m, 1.2)
    bones = _skeleton_of(m)
    (x0, y0, z0), (x1, y1, z1) = bones.bounds()
    ph = min(0.4, 0.1 + 0.06 * max(x1 - x0, z1 - z0))  # the plinth's height
    lift = ph + 0.05 - y0 + {"pterosaur": 1.6, "plesiosaur": 0.5}.get(variant, 0.05)  # flyers and swimmers held up
    out = Model(f"{variant}_skeleton_{seed}", {"atlas": LAYOUT, "kind": "display"})
    mount = Mesh()
    mount.merge(bones, translate(0.0, lift, 0.0))
    margin = min(1.0, 0.2 + 0.15 * max(x1 - x0, z1 - z0))
    pw, pd = (x1 - x0) + margin, (z1 - z0) + margin
    rng = _rng("plinth", variant, seed)
    stone = rng.pick(["ashlar", "concrete", "fieldstone"])
    base = Mesh()
    base.merge(box(pw, ph, pd, stone, center=((x0 + x1) / 2, ph / 2, (z0 + z1) / 2)))
    base.merge(box(pw + 0.12, 0.06, pd + 0.12, "basalt", center=((x0 + x1) / 2, 0.03, (z0 + z1) / 2)))
    base.merge(box(min(0.5, pw * 0.4), ph * 0.6, 0.02, "brass", center=((x0 + x1) / 2, ph * 0.5,
                                                                      (z0 + z1) / 2 + pd / 2 + 0.011)))
    # iron rods up to the hips, the chest and the neck (or the wings)
    holds = [n for n in ("body", "neck", "neck_1", "tail_1", "head") if n in m.parts]
    for n in holds:
        x, y, z = apply(m.world_matrix(n), (0.0, 0.0, 0.0))
        top = y + lift - (0.0 if n != "body" else 0.05)
        if top > ph + 0.05:
            rod = min(0.025, 0.004 + 0.003 * max(x1 - x0, z1 - z0))
            base.merge(cylinder(rod, rod, top - ph, "iron", 6, "y", (x, (top + ph) / 2, z)))
    out.add("plinth", base)
    out.add("bones", mount)
    asm.box_collider(out, "plinth", ((x0 + x1) / 2 - pw / 2, 0.0, (z0 + z1) / 2 - pd / 2),
                     ((x0 + x1) / 2 + pw / 2, ph, (z0 + z1) / 2 + pd / 2))
    (a0, _, c0), (a1, b1, c1) = out.world_mesh().bounds()
    out.meta.update(display=variant, pose=pose, height=round(b1, 3), footprint=[round(a1 - a0, 3), round(c1 - c0, 3)])
    return out


register("dinosaurs", "dino", dino, KINDS, ("dinosaur", "creature", "prehistoric"), LAYOUT, clips=dino_clips,
         doc="tyrannosaur, raptor, compy, spinosaur, ornithomimid, pachycephalosaur, hadrosaur, sauropod, "
             "ceratopsian, stegosaur, ankylosaur, pterosaur and plesiosaur",
         params={"age": Param("adult", choices=list(AGES), doc="adult, juvenile or hatchling"),
                 "coat": Param("any", choices=["any"] + COATS, doc="the skin (any: one of the kind's own)"),
                 "saddle": Param(False, doc="tack and a rider seat (the rideable kinds, adults)")})
register("dinosaurs", "skeleton", skeleton, KINDS, ("dinosaur", "prop", "museum"), LAYOUT,
         doc="museum mounts: fossil bones on rods over a plinth",
         params={"pose": Param("stand", choices=["stand", "roar"], doc="standing, or mid-roar")})
