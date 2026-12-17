"""Alien species: whole sets of invented creatures for other worlds, built
from a library of body plans and parts. A world theme lists archetypes
(body shapes with a role: grazer, hunter, flyer...); a world's seed picks
a roster of species from them, and each species gets its own proportions,
skin, eyes and parts, so two worlds of the same theme have different
wildlife. Everything is in the "alien" atlas. Needs numpy only for the
textures.

    from procibattle import alien
    rows = alien.roster("prehistoric", world=7)       # a world's species (dicts)
    herds = alien.populate(region, "prehistoric", 7)  # where they live on a region.Region
    m = alien.build(rows[0], seed=3)                  # one animal of the first
    clips = alien.clips(m)                            # idle, walk, run, attack, hit, die
    m = alien.build(alien.species("prehistoric", 7, "tyrant"))

A species is a plain dict (JSON-friendly): its name, theme, archetype,
body plan, role, temperament, herd size, size, stats, the body spec, the
parts and the voice. build() makes the same animal from it every time; the
seed only varies an individual a little (size, a shade of its markings).

Body plans are procibattle.beast's: quadruped, biped, bug, crawler, flyer;
and humanoid (procibattle.humanoid, on procibattle.figure's rig).
Parts are added onto them by name (see PARTS): head frills, nose and brow
horns, tube and fan crests, skull domes, extra eyes, antennae; back
plates, sails, spikes, bony armour, quills, shoulder spikes; tail clubs,
tail spikes, tail fans and stings; a dragonfly's long abdomen; and the
horror parts: eye clusters, eyes along the body and on stalks, face and
back tentacles, ribbed pipes, bare ribs, an elongated crown, blisters,
mandibles and one mismatched limb (a scythe, a claw or tentacles); and
the cybernetic parts: a glowing optic, a jaw plate, riveted plating, a
lit metal spine, a machine arm on the back, exhaust vents, cables, leg
braces, aerials, a tail blade and grafted synthetic muscle; and the
robotic parts: a boxed head with a screen face, a chassis, joint caps, a
power core and a sensor dish; and, for humanoids, a long cranium, a crest,
head horns, ear fins, feelers, head tendrils, gills, a tail, forearm spurs
and shoulder spines.

Themes: "prehistoric" (big reptiles and giant bugs, no intelligent life),
"furrian" (four-legged folk of animal-like races who rear up on their
hind legs, and furred animals; see procibattle.furrian) and "horror"
(biomechanical cosmic horror: mismatched bodies, eyes by the dozen,
tentacles, ribbed pipes; see procibattle.horror) and "cybernetic"
(flesh and machine; see procibattle.cybernetic) and "robotic" (machines
all the way through; see procibattle.robotic) and "humanoid" (people on
two legs who are not us, on procibattle.figure's rig, and wild things on
two legs; see procibattle.humanoid). Folk species
(role "folk") have an era (procibattle.civ: tribal, modern, scifi or
space) and a culture, and an individual is also a caste: build(sp, seed,
caste="warrior") dresses and arms it, and clips() gives its clips on all
fours and reared up. roster(theme, world, era="space") gives the same
world's races at another level of development.
"""

import math

from . import beast, civ, cybernetic, figure, furrian, horror, humanoid, robotic
from .beast import cone, eye, sheet, tube
from .mesh import Mesh, box, cylinder, sphere
from .names import Names
from .noise import rng_for

LAYOUT = "alien"
PLANS = {"quadruped": (beast.Quad, beast.quadruped), "biped": (beast.Biped, beast.biped),
         "bug": (beast.Bug, beast.bug), "crawler": (beast.Crawler, beast.crawler),
         "flyer": (beast.Flyer, beast.flyer), "humanoid": (humanoid.Humanoid, humanoid.body)}
ROLES = ["grazer", "hunter", "apex", "critter", "flyer", "folk"]

# --------------------------------------------------------------------------- archetypes
#
# spec: the body at its usual size (metres); vary: fields whose value is
# jittered by up to this fraction (default 0.15); choose: fields picked from
# options; parts: (part, chance, {params: (lo, hi)}); size: the species'
# scale range; herd: how many go about together.

ARCHETYPES = {
    # big four-legged grazers
    "longneck": dict(plan="quadruped", role="grazer", temperament="passive", herd=(2, 6), size=(0.6, 1.3),
                     label="longneck", voice=("bellow", "grunt", "grunt", "bellow"),
                     spec=dict(length=4.2, shoulder=3.2, chest=(1.0, 1.2), hips=(0.95, 1.15), tuck=0.05, neck=4.2,
                               neck_r=0.34, neck_angle=0.95, head=0.62, head_r=0.24, snout=0.32, snout_r=0.15,
                               leg_r=0.4, paw=0.5, stance="straight", ears=None, tail="thick", tail_len=5.2,
                               tail_r=0.45, tail_lift=-0.25, tail_curl=0.06, fangs=False, hooves=True),
                     parts=[("osteoderms", 0.4, {"count": (6, 14)}), ("spikes", 0.25, {"count": (5, 9)}),
                            ("dome", 0.2, {"size": (0.5, 0.8)})]),
    "horned": dict(plan="quadruped", role="grazer", temperament="territorial", herd=(2, 5), size=(0.6, 1.25),
                   label="frillhorn", voice=("bellow", "roar", "grunt", "bellow"),
                   spec=dict(length=3.0, shoulder=1.7, chest=(0.75, 0.8), hips=(0.7, 0.75), tuck=0.05, neck=0.4,
                             neck_r=0.4, neck_angle=0.1, head=1.0, head_r=0.38, snout=0.55, snout_r=0.22,
                             leg_r=0.28, paw=0.34, stance="straight", ears=None, tail="thick", tail_len=1.4,
                             tail_r=0.3, tail_lift=-0.3, tail_curl=0.05, fangs=False, hooves=True),
                   parts=[("frill", 1.0, {"size": (0.9, 1.6)}), ("nose_horn", 0.7, {"size": (0.25, 0.7)}),
                          ("brow_horns", 0.75, {"size": (0.4, 1.0)})]),
    "plated": dict(plan="quadruped", role="grazer", temperament="territorial", herd=(1, 4), size=(0.6, 1.2),
                   label="plateback", voice=("grunt", "bellow", "grunt", "bellow"),
                   spec=dict(length=3.4, shoulder=1.9, chest=(0.6, 0.85), hips=(0.7, 1.0), tuck=0.1, neck=0.7,
                             neck_r=0.2, neck_angle=-0.15, head=0.5, head_r=0.15, snout=0.3, snout_r=0.1,
                             leg_r=0.25, paw=0.3, stance="straight", ears=None, tail="thick", tail_len=2.6,
                             tail_r=0.3, tail_lift=-0.05, tail_curl=0.02, fangs=False, hooves=True),
                   parts=[("plates", 1.0, {"count": (7, 13), "size": (0.5, 0.9)}),
                          ("tail_spikes", 0.85, {"size": (0.5, 0.9)})]),
    "armoured": dict(plan="quadruped", role="grazer", temperament="passive", herd=(1, 3), size=(0.6, 1.2),
                     label="shellback", voice=("grunt", "grunt", "grunt", "bellow"),
                     spec=dict(length=3.2, shoulder=1.05, chest=(0.95, 0.55), hips=(0.95, 0.55), tuck=0.0,
                               neck=0.35, neck_r=0.28, neck_angle=0.05, head=0.5, head_r=0.25, snout=0.2,
                               snout_r=0.17, leg_r=0.22, paw=0.28, stance="straight", ears=None, tail="thick",
                               tail_len=2.2, tail_r=0.28, tail_lift=-0.12, tail_curl=0.02, fangs=False,
                               hooves=True),
                     parts=[("osteoderms", 1.0, {"count": (16, 28)}), ("tail_club", 0.7, {"size": (0.35, 0.55)}),
                            ("tail_spikes", 0.3, {"size": (0.3, 0.5)}), ("shoulder_spikes", 0.6, {"size": (0.3, 0.6)}),
                            ("brow_horns", 0.3, {"size": (0.15, 0.3)})]),
    "sailback": dict(plan="quadruped", role="hunter", temperament="territorial", herd=(1, 2), size=(0.6, 1.3),
                     label="sailback", voice=("hiss", "roar", "hiss", "roar"),
                     spec=dict(length=2.4, shoulder=0.62, chest=(0.36, 0.3), hips=(0.33, 0.28), tuck=0.0,
                               neck=0.3, neck_r=0.17, neck_angle=0.15, head=0.55, head_r=0.17, snout=0.35,
                               snout_r=0.1, leg_r=0.1, paw=0.14, stance="sprawl", ears=None, tail="thick",
                               tail_len=2.2, tail_r=0.2, tail_lift=-0.1, tail_curl=0.03, fangs=True),
                     parts=[("sail", 1.0, {"size": (0.8, 1.4)})]),
    "lizard": dict(plan="quadruped", role="critter", temperament="skittish", herd=(2, 6), size=(0.5, 1.6),
                   label="scuttler", voice=("hiss", "hiss", "squeak", "hiss"),
                   spec=dict(length=0.7, shoulder=0.13, chest=(0.09, 0.06), hips=(0.085, 0.055), tuck=0.0,
                             neck=0.09, neck_r=0.045, neck_angle=0.2, head=0.12, head_r=0.04, snout=0.06,
                             snout_r=0.025, leg_r=0.022, paw=0.035, stance="sprawl", ears=None, tail="thick",
                             tail_len=0.7, tail_r=0.05, tail_lift=-0.1, tail_curl=0.04, fangs=False),
                   parts=[("frill", 0.35, {"size": (0.08, 0.14)}), ("spikes", 0.4, {"count": (4, 8)}),
                          ("sail", 0.15, {"size": (0.06, 0.1)})]),
    # two-legged
    "tyrant": dict(plan="biped", role="apex", temperament="aggressive", herd=(1, 1), size=(0.65, 1.25),
                   label="tyrant", voice=("roar", "roar", "growl", "roar"),
                   spec=dict(length=3.4, hip=2.6, chest=(0.75, 0.95), hips=(0.7, 0.85), pitch=0.12, neck=0.9,
                             neck_r=0.42, neck_angle=0.35, head=1.2, head_r=0.42, snout=0.65, snout_r=0.26,
                             leg_r=0.3, paw=0.4, arm=0.7, arm_r=0.08, tail_len=4.8, tail_r=0.5, tail_lift=0.05),
                   parts=[("brow_horns", 0.35, {"size": (0.15, 0.3)}), ("osteoderms", 0.3, {"count": (6, 12)}),
                          ("quill_crest", 0.25, {"count": (6, 10), "size": (0.3, 0.5)})]),
    "raptor": dict(plan="biped", role="hunter", temperament="aggressive", herd=(3, 6), size=(0.7, 1.5),
                   label="sicklefoot", voice=("screech", "hiss", "screech", "screech"),
                   spec=dict(length=0.9, hip=0.75, chest=(0.15, 0.2), hips=(0.15, 0.18), pitch=0.15, neck=0.38,
                             neck_r=0.06, neck_angle=0.7, head=0.24, head_r=0.07, snout=0.18, snout_r=0.045,
                             leg_r=0.06, paw=0.09, arm=0.42, arm_r=0.03, tail_len=1.3, tail_r=0.08,
                             tail_lift=0.12),
                   parts=[("quill_crest", 0.6, {"count": (6, 12), "size": (0.08, 0.16)}),
                          ("tail_fan", 0.5, {"size": (0.2, 0.35)}), ("crest_fan", 0.3, {"size": (0.06, 0.12)})],
                   coats="downs"),
    "crested": dict(plan="biped", role="grazer", temperament="skittish", herd=(4, 10), size=(0.6, 1.2),
                    label="crestbill", voice=("honk", "honk", "grunt", "honk"),
                    spec=dict(length=2.8, hip=2.0, chest=(0.55, 0.7), hips=(0.55, 0.65), pitch=0.2, neck=1.0,
                              neck_r=0.22, neck_angle=0.6, head=0.7, head_r=0.2, snout=0.5, snout_r=0.16,
                              leg_r=0.24, paw=0.3, arm=0.9, arm_r=0.08, tail_len=3.4, tail_r=0.4, tail_lift=0.0,
                              fangs=False),
                    parts=[("crest_tube", 0.6, {"size": (0.6, 1.3)}), ("crest_fan", 0.35, {"size": (0.3, 0.6)}),
                           ("dome", 0.15, {"size": (0.3, 0.45)})]),
    "runner": dict(plan="biped", role="grazer", temperament="skittish", herd=(3, 8), size=(0.6, 1.3),
                   label="striderbird", voice=("honk", "screech", "squeak", "honk"),
                   spec=dict(length=0.9, hip=1.3, chest=(0.25, 0.3), hips=(0.22, 0.26), pitch=0.25, neck=1.0,
                             neck_r=0.06, neck_angle=1.0, head=0.18, head_r=0.07, snout=0.14, snout_r=0.035,
                             leg_r=0.07, paw=0.11, arm=0.3, arm_r=0.03, tail_len=0.8, tail_r=0.1, tail_lift=0.3,
                             fangs=False),
                   parts=[("tail_fan", 0.6, {"size": (0.3, 0.5)}), ("crest_fan", 0.3, {"size": (0.06, 0.1)})],
                   coats="downs"),
    # giant bugs
    "beetle": dict(plan="bug", role="critter", temperament="passive", herd=(1, 4), size=(2.5, 6.0),
                   label="hornbeetle", voice=("buzz", "rattle", "squeak", "buzz"),
                   spec=dict(thorax=(0.12, 0.08, 0.09), abdomen=(0.17, 0.12, 0.2), head=0.06, height=0.1, legs=3,
                             reach=0.32, leg_r=0.016, jaws="mandibles", eyes=2, horn=0.12),
                   choose={"horn": [0.0, 0.08, 0.12, 0.18]}, coats="shells"),
    "spider": dict(plan="bug", role="hunter", temperament="aggressive", herd=(1, 2), size=(3.0, 7.0),
                   label="webstalker", voice=("hiss", "hiss", "squeak", "hiss"),
                   spec=dict(thorax=(0.09, 0.06, 0.09), abdomen=(0.13, 0.11, 0.15), head=0.05, height=0.13,
                             reach=0.36, leg_r=0.014),
                   choose={"eyes": [2, 4, 8]}, parts=[("extra_eyes", 0.4, {"count": (2, 4)})], coats="shells"),
    "scorpion": dict(plan="bug", role="hunter", temperament="territorial", herd=(1, 3), size=(3.0, 6.5),
                     label="stingtail", voice=("hiss", "rattle", "squeak", "hiss"),
                     spec=dict(thorax=(0.1, 0.05, 0.13), abdomen=(0.11, 0.06, 0.13), head=0.05, height=0.08,
                               reach=0.3, leg_r=0.014, jaws="mandibles", eyes=2, tail=5, tail_len=0.42,
                               pincers=0.26),
                     coats="shells"),
    "centipede": dict(plan="crawler", role="hunter", temperament="aggressive", herd=(1, 2), size=(2.0, 5.0),
                      label="hundredleg", voice=("hiss", "hiss", "squeak", "hiss"),
                      spec=dict(segments=12, seg=0.16, width=0.09, height=0.08, leg=0.16, antennae=0.22),
                      choose={"segments": [9, 11, 13, 15]}, coats="shells"),
    "millipede": dict(plan="crawler", role="grazer", temperament="passive", herd=(1, 3), size=(2.0, 4.5),
                      label="coilback", voice=("rattle", "rattle", "squeak", "rattle"),
                      spec=dict(segments=16, seg=0.1, width=0.08, height=0.07, leg=0.1, antennae=0.1,
                                fangs=False, cerci=0.0, spines=0.04),
                      choose={"segments": [14, 16, 20], "spines": [0.0, 0.04, 0.07]}, coats="shells"),
    # flyers
    "skywing": dict(plan="flyer", role="flyer", temperament="skittish", herd=(2, 6), size=(0.7, 1.6),
                    label="skywing", voice=("screech", "screech", "squeak", "screech"),
                    spec=dict(body=(0.17, 0.15, 0.36), head=0.14, span=2.8, chord=0.6, hover=3.0, wing="bat", ears=0.0,
                              beak=0.38, tail=0.0, fangs=False),
                    parts=[("crest_fan", 0.7, {"size": (0.15, 0.35)}), ("crest_tube", 0.25, {"size": (0.2, 0.4)})],
                    coats="hides"),
    "dragonfly": dict(plan="flyer", role="flyer", temperament="passive", herd=(3, 8), size=(1.0, 2.2),
                      label="glasswing", voice=("buzz", "buzz", "buzz", "buzz"),
                      spec=dict(body=(0.04, 0.04, 0.09), head=0.045, span=0.9, chord=0.13, hover=1.8, wing="bat",
                                ears=0.0, beak=0.0, tail=0.0, fangs=False),
                      parts=[("long_abdomen", 1.0, {"size": (0.45, 0.7)})], coats="shells", wings="glass"),
}

# skins each kind of coat draws from
SCALES = ["scales_olive", "scales_teal", "scales_ochre", "scales_rust", "scales_slate", "scales_violet",
          "scales_sand", "scales_crimson", "banded_green", "banded_orange", "banded_blue", "spotted_tan",
          "spotted_grey", "striped_dark"]
HIDES = ["hide_olive", "hide_brown", "hide_ash", "hide_ochre", "spotted_tan", "spotted_grey", "striped_dark"]
DOWNS = ["down_red", "down_blue", "down_brown", "feathers", "quills", "spotted_tan", "striped_dark"]
SHELLS = ["chitin_green", "chitin_amber", "chitin_blue", "chitin_dark", "scales_slate", "banded_orange"]
COATS = {"furs": furrian.FURS,
         "scales": SCALES + HIDES, "hides": HIDES + ["scales_ochre", "scales_slate"], "downs": DOWNS,
         "shells": SHELLS}
BELLIES = ["belly_cream", "belly_pale", "hide_ash", "scales_sand"]
EYES = ["eye_yellow", "eye_amber", "eye_green", "eye_red", "eye_black"]
ACCENTS = ["membrane_pale", "scales_crimson", "banded_orange", "banded_blue", "scales_teal", "horn", "down_red",
           "scales_ochre", "striped_dark"]
HORNS = ["horn", "bone", "claw"]

THEMES = {
    "prehistoric": dict(
        doc="big reptiles and giant bugs: no intelligent life, no buildings",
        archetypes=list(ARCHETYPES),
        # the slots of a roster: each is a role and the archetypes that can fill it
        slots=[("grazer", ["longneck", "horned", "plated", "armoured"]),
               ("grazer", ["longneck", "horned", "plated", "armoured", "crested"]),
               ("grazer", ["crested", "runner", "millipede"]),
               ("apex", ["tyrant"]),
               ("hunter", ["raptor", "sailback"]),
               ("hunter", ["spider", "scorpion", "centipede"]),
               ("critter", ["lizard", "beetle"]),
               ("flyer", ["skywing", "dragonfly"]),
               ("flyer", ["skywing", "dragonfly"]),
               ("critter", ["beetle", "lizard", "millipede"])],
        count=8),
    "furrian": furrian.THEME,
    "horror": horror.THEME,
    "cybernetic": cybernetic.THEME,
    "robotic": robotic.THEME,
    "humanoid": humanoid.THEME,
}
ARCHETYPES.update(furrian.ARCHETYPES)
ARCHETYPES.update(horror.ARCHETYPES)
ARCHETYPES.update(cybernetic.ARCHETYPES)
ARCHETYPES.update(robotic.ARCHETYPES)
ARCHETYPES.update(humanoid.ARCHETYPES)
COATS.update(horror.COATS)
COATS.update(cybernetic.COATS)
COATS.update(robotic.COATS)
COATS.update(humanoid.COATS)


# --------------------------------------------------------------------------- species

def _jitter(v, rng, amount):
    if isinstance(v, tuple):
        k = rng.uniform(1 - amount, 1 + amount)
        return tuple(round(x * k * rng.uniform(0.95, 1.05), 4) for x in v)
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v:
        return round(v * rng.uniform(1 - amount, 1 + amount), 4)
    return v


def _coat_fields(plan):
    return {"quadruped": ("coat", "belly"), "biped": ("coat", "belly"), "bug": ("shell", "belly"),
            "crawler": ("shell", "belly"), "flyer": ("coat", None), "humanoid": ("skin", None)}[plan]


def make_species(theme, archetype, seed=0, name=None, era=None):
    """A species of an archetype (see ARCHETYPES) with its own proportions,
    colours and parts, as a dict for build(). Folk also get an era (default
    tribal) and a culture for it; the body is the same in every era."""
    a = ARCHETYPES[archetype]
    rng = rng_for("alien", theme, archetype, seed)
    spec = {}
    for k, v in a["spec"].items():
        spec[k] = _jitter(v, rng, a.get("vary", 0.15)) if k not in ("legs", "segments", "eyes", "tail") else v
    for k, options in a.get("choose", {}).items():
        spec[k] = options[int(rng.integers(len(options)))]
    plan = a["plan"]
    took = {}
    if a.get("mismatch"):  # parts of other creatures (procibattle.horror)
        donors = {n: d["spec"] for n, d in ARCHETYPES.items() if d["plan"] == plan and n != archetype}
        took = horror.mismatch(spec, plan, rng_for("alien-mismatch", theme, archetype, seed), a["mismatch"], donors)
    coats = a.get("coat_pool") or COATS[a.get("coats", "scales")]
    coat = coats[int(rng.integers(len(coats)))]
    bellies, eye_pool = a.get("bellies", BELLIES), a.get("eyes", EYES)
    belly = bellies[int(rng.integers(len(bellies)))]
    accent = ACCENTS[int(rng.integers(len(ACCENTS)))]
    eyes = eye_pool[int(rng.integers(len(eye_pool)))]
    horn = HORNS[int(rng.integers(len(HORNS)))]
    cf, bf = _coat_fields(plan)
    spec[cf] = coat
    if plan in ("quadruped", "biped"):
        spec.update(belly=belly, skin="maw", eyes=eyes, horn_mat=horn, feet="claw")
    elif plan == "bug":
        spec.update(eye_mat=eyes if spec.get("eyes", 8) <= 2 else "eye_black", fang_mat="claw",
                    leg_mat=coat if rng.random() < 0.6 else "chitin_dark")
        if rng.random() < 0.5:
            shells = a.get("shell_pool", SHELLS)
            spec["shell_abdomen"] = shells[int(rng.integers(len(shells)))]
    elif plan == "crawler":
        spec.update(eye_mat="eye_black", fang_mat="claw", leg_mat=accent if rng.random() < 0.4 else None,
                    belly=belly if rng.random() < 0.5 else None)
    elif plan == "flyer":
        glass = a.get("wings") == "glass"
        wing = ("membrane_dark" if a.get("wings") == "dark" else coat if a.get("wings") == "metal"
                else "membrane" if rng.random() < 0.5 else "membrane_pale")
        spec.update(eyes="eye_compound" if glass else eyes, wing_mat="membrane_pale" if glass else wing,
                    beak_mat=horn, feet="claw")
    elif plan == "humanoid":
        spec.update(horn_mat=horn)
    spec.update(a.get("fixed", {}))
    glow = spec.pop("glow", None)  # the colour of machine parts' lights, not part of the body
    parts = []
    for part, chance, ranges in a.get("parts", []):
        if rng.random() < chance:
            p = {"part": part}
            for k, r in ranges.items():
                if isinstance(r, list):  # one of these
                    p[k] = r[int(rng.integers(len(r)))]
                    continue
                lo, hi = r
                p[k] = int(rng.integers(lo, hi + 1)) if isinstance(lo, int) else round(float(rng.uniform(lo, hi)), 3)
            parts.append(p)
    lo, hi = a["size"]
    size = round(float(rng.uniform(lo, hi)), 3)
    words = Names(int(rng.integers(1 << 30)), ["hard", "clipped", "grand"][int(rng.integers(3))])
    sp = {
        "name": name or words.word().capitalize(), "theme": theme, "archetype": archetype, "label": a["label"],
        "plan": plan, "role": a["role"], "temperament": a["temperament"], "herd": list(a["herd"]),
        "size": size, "spec": spec, "parts": parts, "accent": accent, "voice": list(a["voice"]), "seed": seed,
    }
    if took:
        sp["mismatch"] = took
    if glow:
        sp["glow"] = glow
    if a.get("folk"):
        era = era or "tribal"
        sp["era"] = era
        sp["culture"] = civ.culture(rng_for("alien-culture", theme, archetype, seed, era), era)
        sp["castes"] = list(civ.CASTES)
    sp["stats"] = _stats(sp)
    return sp


def _stats(sp):
    """Rough game numbers from the build: health from bulk, damage from role."""
    m = build(sp)
    h, (w, d) = m.meta["height"], m.meta["footprint"]
    bulk = max(0.05, h * w * d)
    if sp["plan"] == "humanoid" and not sp.get("culture"):  # wild ones: dense muscle on a slim frame
        bulk *= 4.0
    health = int(round(min(900, 10 + 25 * bulk ** 0.55)))
    hit = {"apex": 3.0, "hunter": 2.0, "grazer": 0.9, "critter": 0.5, "flyer": 0.7, "folk": 1.6}[sp["role"]]
    damage = int(round(max(1, hit * (2 + 3 * bulk ** 0.3))))
    return {"health": health, "damage": damage, "walk_speed": m.meta["walk_speed"], "run_speed": m.meta["run_speed"],
            "height": h, "footprint": [w, d]}


def roster(theme="prehistoric", world=0, count=None, era=None):
    """The species of a world of `theme`: one for each of the theme's slots
    (up to count), each a different archetype where it can be. era: how far
    the world's folk have come (procibattle.civ.ERAS; default tribal)."""
    t = THEMES[theme]
    rng = rng_for("alien-roster", theme, world)
    slots = list(t["slots"])
    count = t["count"] if count is None else int(count)
    keep = slots[:min(count, len(slots))]
    used, out = set(), []
    for k, (role, options) in enumerate(keep):
        fresh = [o for o in options if o not in used] or options
        arch = fresh[int(rng.integers(len(fresh)))]
        used.add(arch)
        sp = make_species(theme, arch, int(rng.integers(1 << 30)), era=era)
        sp["id"] = f"{theme}-{world}-{k}"
        out.append(sp)
    while len(out) < count:  # more than the theme's slots: any archetype again
        arch = t["archetypes"][int(rng.integers(len(t["archetypes"])))]
        sp = make_species(theme, arch, int(rng.integers(1 << 30)), era=era)
        sp["id"] = f"{theme}-{world}-{len(out)}"
        out.append(sp)
    return out


def species(theme="prehistoric", world=0, which=0, era=None):
    """One species of a world: by index in its roster, or by archetype (made
    for that world if its roster has none)."""
    if isinstance(which, int):
        return roster(theme, world, max(which + 1, THEMES[theme]["count"]), era)[which]
    for sp in roster(theme, world, era=era):
        if sp["archetype"] == which:
            return sp
    sp = make_species(theme, which, int(rng_for("alien-extra", theme, world, which).integers(1 << 30)), era=era)
    sp["id"] = f"{theme}-{world}-{which}"
    return sp


def build(sp, seed=0, caste=None):
    """The model of an animal of species sp (a dict from roster()/species()).
    seed varies the individual: a little in size. Folk (sp["culture"]) are
    dressed for a caste in their era (see procibattle.civ; by default a
    caste picked by the seed) and can rear up: meta["upright"]."""
    cls, make = PLANS[sp["plan"]]
    rng = rng_for("alien-one", sp.get("id"), seed)
    k = sp["size"] * (1.0 if not seed else float(rng.uniform(0.93, 1.07)))
    spec = cls(**{key: tuple(v) if isinstance(v, list) else v for key, v in sp["spec"].items()}).scaled(k)
    upright = sp["plan"] == "humanoid"  # stands on two legs already: dressed as it is built
    if sp.get("culture"):
        if caste is None:
            caste = civ.pick_caste(rng) if seed else "worker"
        elif caste not in civ.CASTES:
            raise ValueError(f"unknown caste {caste!r}: use one of {civ.CASTES}")
    if upright:
        m = humanoid.build(sp, spec, caste, rng, f"{sp['name'].lower()}_{seed}")
    else:
        m = make(spec, f"{sp['name'].lower()}_{seed}")
    for p in sp["parts"]:
        pspec = dict(sp["spec"], glow=sp["glow"]) if sp.get("glow") else sp["spec"]
        PARTS[p["part"]](m, k, sp["accent"], pspec, **{a: b for a, b in p.items() if a != "part"})
    if sp.get("culture") and not upright:
        civ.dress(m, sp, spec, caste, rng)
        m.meta.update(caste=caste, upright=True)
    m.meta["atlas"] = LAYOUT
    m.meta.update(creature=sp["archetype"], species=sp["name"], theme=sp["theme"], role=sp["role"],
                  temperament=sp["temperament"], voice=_voice(sp["voice"], k))
    if sp["plan"] == "flyer":
        beast.place(m, "floor")  # keep its hover
    elif not upright:  # figure's rig already stands on the ground
        beast.place(m, "feet", beast._feet(m))
    (x0, _, z0), (x1, y1, z1) = m.world_mesh().bounds()
    m.meta["height"] = round(y1, 4)
    m.meta["footprint"] = [round(x1 - x0, 3), round(z1 - z0, 3)]
    m.meta["rest"] = {n: p.rot for n, p in m.parts.items() if p.rot != beast.ZERO}
    m.meta["root_offset"] = m.parts[m.meta["root"]].offset
    if not upright:  # figure's rig keeps its humanoid bone names
        m.meta["rig"] = {"bones": [{"name": n, "parent": p.parent} for n, p in m.parts.items()]}
    return m


def clips(m, kinds=None):
    """idle, walk, run, attack, hit and die of a built animal (beast.clips);
    folk also have the reared-up clips (beast.UPRIGHT). Humanoids
    (procibattle.humanoid) have figure's clips; their folk also wave, cast and work."""
    if m.meta.get("plan") == "humanoid":
        if kinds is None:
            kinds = figure.BASE_CLIPS + (["wave", "cast", "work"] if m.meta.get("caste") else [])
        out = figure.clips(m, kinds)
        for clip in out.values():  # a tail, horns or a held haft must not go through the ground
            for f in clip["models"]:
                low = beast.lowest(f)
                if low < 0.0:
                    x, y, z = f.parts["hips"].offset
                    f.parts["hips"].offset = (x, y - low, z)
        return out
    if kinds is None:
        kinds = beast.CLIPS + (beast.UPRIGHT if m.meta.get("upright") else [])
    return beast.clips(m, kinds)


def _voice(names, size):
    pitch = round(min(2.0, max(0.4, size ** -0.5)), 2)
    return dict(zip(("alert", "attack", "hurt", "die"), ((n, pitch) for n in names)))


# --------------------------------------------------------------------------- living on a world

# the ground types (procibattle.region) each role lives on, and herds per km2 of it
HABITAT = {"grazer": ({"grass", "field", "scrub", "marsh", "park"}, 5.0),
           "hunter": ({"forest", "grass", "scrub"}, 2.5), "apex": ({"grass", "forest", "scrub"}, 0.8),
           "critter": ({"grass", "forest", "scrub", "rock", "sand", "shore", "marsh"}, 7.0),
           "flyer": ({"grass", "forest", "shore", "water", "rock", "marsh"}, 3.0),
           "folk": ({"grass", "forest", "scrub", "field", "park"}, 0.6)}  # bands out hunting
CRAWLS = {"forest", "rock", "scrub"}  # where crawlers and bugs keep to


def model_ref(sp, world=None, caste=None):
    """How to build a species through the registry: {"asset", "variant", "seed", "params"}
    (folk: in their era, of a caste if given)."""
    theme, w, k = sp["id"].split("-")[:3]
    params = {"index": int(k)}
    if sp.get("era") and sp["era"] != "tribal":
        params["era"] = sp["era"]
    if caste:
        params["caste"] = caste
    return {"asset": "alien/species", "variant": theme, "seed": int(w if world is None else world), "params": params}


def populate(region, theme="prehistoric", world=0, seed=0, density=1.0, keep_clear=None, count=None, era=None):
    """Herds of a world's species over a procibattle.region.Region, each on
    the ground its role lives on: [{"species", "name", "archetype", "role",
    "temperament", "model" (model_ref), "pos", "members": [{"pos", "yaw",
    "individual"}]}], positions in the region's frame (metres, y the ground).
    density scales how many; keep_clear: ((x, y, z), radius) to leave empty
    (a landing zone); era: the folk's (procibattle.civ)."""
    import numpy as np
    from . import region as R
    rng = rng_for("alien-populate", theme, world, region.seed, seed)
    area_km2 = (region.size * R.CELL / 1000.0) ** 2
    names = np.array(R.TYPES)
    kinds = names[region.types]
    out = []
    for sp in roster(theme, world, count, era):
        ground, per_km2 = HABITAT[sp["role"]]
        if sp["plan"] in ("bug", "crawler") and sp["role"] != "critter":
            ground = ground & CRAWLS or ground
        js, is_ = np.nonzero(np.isin(kinds, list(ground)))
        if not len(js):
            continue
        n = int(rng.poisson(per_km2 * area_km2 * density))
        lo, hi = sp["herd"]
        spread = max(4.0, sp["stats"]["footprint"][1] * 2.5)
        for _ in range(n):
            k = int(rng.integers(len(js)))
            cx, cz = region.cell_xz(int(is_[k]), int(js[k]))
            cx += float(rng.uniform(-R.CELL / 2, R.CELL / 2))
            cz += float(rng.uniform(-R.CELL / 2, R.CELL / 2))
            if keep_clear is not None:
                (kx, _, kz), kr = keep_clear
                if math.hypot(cx - kx, cz - kz) < kr + spread:
                    continue
            members = []
            folk = sp.get("culture") is not None
            for j in range(int(rng.integers(lo, hi + 1))):
                a, d = float(rng.uniform(0, 2 * math.pi)), spread * math.sqrt(float(rng.random())) * (1 if j else 0)
                x, z = cx + math.cos(a) * d, cz + math.sin(a) * d
                if abs(x) > region.half or abs(z) > region.half:
                    continue
                if sp["role"] != "flyer" and region.type_at(x, z) in ("water", "river"):
                    continue
                member = {"pos": [round(x, 2), round(float(region.height_at(x, z)), 2), round(z, 2)],
                          "yaw": round(float(rng.uniform(0, 360)), 1), "individual": int(rng.integers(1, 9999))}
                if folk:  # a hunting party: hunters, led by a warrior when there are enough of them
                    member["caste"] = "warrior" if j == 0 and hi > 3 else "hunter"
                members.append(member)
            if not members:
                continue
            out.append({"species": sp["id"], "name": sp["name"], "archetype": sp["archetype"], "role": sp["role"],
                        "temperament": sp["temperament"], "model": model_ref(sp, world),
                        "pos": members[0]["pos"], "members": members})
    return out


# --------------------------------------------------------------------------- as foes (procibattle.rpg)

BEHAVIOUR = {"passive": "slow", "skittish": "skittish", "territorial": "territorial", "aggressive": "pack"}
LOOT = {"grazer": "beast", "hunter": "beast", "apex": "hoard", "critter": "vermin", "flyer": "beast"}


def enemy(sp, level=None, elite=False, seed=0):
    """rpg.enemy-style stats for a species (see register_foes)."""
    from . import rpg
    register_foes([sp])
    return rpg.enemy(sp["id"], level, elite, seed)


def register_foes(species_list):
    """Add species to procibattle.rpg's creatures (and procibattle.encounters'
    pools, one per world: "<theme>-<world>"), so rpg.enemy and
    encounters.place(..., theme="prehistoric-7") use them. Returns their ids."""
    from . import encounters, rpg
    ids = []
    for sp in species_list:
        if sp.get("culture"):
            ids += _register_folk(sp)
            continue
        v = sp["id"]
        st = sp["stats"]
        hp = st["health"]
        lo, hi = max(1, int(st["damage"] * 0.7)), max(2, int(st["damage"] * 1.3))
        tier = 1 if hp < 60 else 2 if hp < 160 else 3 if hp < 500 else 4
        behaviour = BEHAVIOUR[sp["temperament"]]
        if sp["role"] == "apex":
            behaviour = "boss" if tier == 4 else "territorial"
        elif sp["archetype"] in ("raptor",) or (sp["role"] == "critter" and sp["herd"][1] >= 5):
            behaviour = "pack" if sp["role"] != "critter" else "swarm"
        dtype = "pierce" if sp["plan"] in ("bug", "crawler") or sp["role"] in ("hunter", "apex") else "crush"
        reach = round(max(1.0, min(5.0, st["footprint"][1] * 0.35)), 2)
        rpg.ENEMIES[v] = (hp, (lo, hi), max(0, int(math.log2(hp)) - 3), 1.0 if tier < 3 else 0.8, reach,
                          int(hp * 0.5 + st["damage"] * 2), tier, behaviour, dtype, set(), set(), LOOT[sp["role"]])
        rpg.ENEMY_ASSET[v] = "alien/species"
        rpg.ENEMY_MODEL[v] = model_ref(sp)
        rpg.DISPLAY[v] = f"{sp['name']} ({sp['label']})"
        theme, world, _ = v.split("-")
        pool = encounters.POOLS.setdefault(f"{theme}-{world}", [])
        if v not in pool:
            pool.append(v)
        ids.append(v)
    return ids


ERA_POWER = {"tribal": 1.0, "modern": 1.6, "scifi": 2.0, "space": 2.2}  # how much harder their arms hit
FOLK_FOES = {  # caste: (health, damage, behaviour, tier step, loot)
    "hunter": (1.0, 1.0, "pack", 0, "humanoid"),
    "warrior": (1.4, 1.3, "aggressive", 1, "humanoid"),
    "chief": (2.6, 1.6, "boss", 2, "elite"),
}


def _register_folk(sp):
    """A folk species' fighting castes as foes: "<id>-hunter", "<id>-warrior",
    "<id>-chief" (in a later era "<id>-<era>-<caste>")."""
    from . import encounters, rpg
    st, c = sp["stats"], sp["culture"]
    era = sp.get("era", "tribal")
    theme, world, _ = sp["id"].split("-")[:3]
    pool = encounters.POOLS.setdefault(f"{theme}-{world}", [])
    ids = []
    for caste, (kh, kd, behaviour, step, loot) in FOLK_FOES.items():
        v = f"{sp['id']}-{caste}" if era == "tribal" else f"{sp['id']}-{era}-{caste}"
        hp = int(st["health"] * kh * (1.0 if era == "tribal" else 1.2))
        dmg = st["damage"] * kd * ERA_POWER[era]
        held = c["arms"][caste]
        if held in civ.RANGED and caste != "chief":
            behaviour = "ranged"
        tier = min(4, (1 if hp < 60 else 2 if hp < 160 else 3) + step)
        reach = 12.0 if behaviour == "ranged" else round(max(1.2, min(3.0, st["height"] * 0.9)), 2)
        armour = {"stone": 1, "bronze": 2, "iron": 3, "modern": 3, "scifi": 4, "space": 4}[c["tech"]] * (
            2 if caste != "hunter" else 1)
        rpg.ENEMIES[v] = (hp, (max(1, int(dmg * 0.7)), max(2, int(dmg * 1.3))), armour, 1.0, reach,
                          int(hp * 0.6 + dmg * 2), tier, behaviour, civ.DAMAGE[held], set(), set(), loot)
        rpg.ENEMY_ASSET[v] = "alien/species"
        rpg.ENEMY_MODEL[v] = model_ref(sp, caste=caste)
        rpg.DISPLAY[v] = f"{sp['name']} {civ.title(era, caste)} ({sp['label']})"
        if v not in pool:
            pool.append(v)
        ids.append(v)
    return ids


# --------------------------------------------------------------------------- the parts library

def _verts(mesh):
    return [p for t in mesh.tris for p in t[:3]]


def _top(mesh, z, band):
    """The highest point of a mesh (or a list of its points) within `band`
    of z (along its length)."""
    pts = mesh if isinstance(mesh, list) else _verts(mesh)
    best = None
    for p in pts:
        if abs(p[2] - z) <= band and (best is None or p[1] > best):
            best = p[1]
    if best is None:
        return max(p[1] for p in pts) if pts else 0.0
    return best


def _part_mesh(m, *names):
    for n in names:
        if n in m.parts:
            return n, m.parts[n].mesh
    return None, None


def _last_tail(m):
    tail = m.meta.get("tail") or []
    if tail:
        return tail[-1]
    segs = [n for n in m.parts if n.startswith("seg_")]
    return segs[-1] if segs else None


def frill(m, k, accent, spec, size=1.0, spikes=True):
    """A bony shield fanning up and back from the back of the skull, its rim spiked."""
    name, mesh = _part_mesh(m, "head")
    (x0, y0, z0), (x1, y1, z1) = mesh.bounds()
    R = size * k
    c = (0.0, y0 + (y1 - y0) * 0.65, z0 + (z1 - z0) * 0.22)
    tilt = 0.9
    pts = []
    for i in range(13):
        a = math.radians(-105 + 210 * i / 12)
        up = math.cos(a) * R
        pts.append((math.sin(a) * R, c[1] + up * math.cos(tilt), c[2] - up * math.sin(tilt) - R * 0.1))
    out = Mesh()
    for a, b in zip(pts, pts[1:]):
        out.merge(sheet([c, a, b], accent))
    if spikes:
        for p in pts[1:-1:2]:
            d = (p[0] - c[0], p[1] - c[1], p[2] - c[2])
            out.merge(cone(p, (p[0] + d[0] * 0.18, p[1] + d[1] * 0.18, p[2] + d[2] * 0.18), R * 0.05,
                           spec.get("horn_mat", "horn"), 4))
    mesh.merge(out)


def nose_horn(m, k, accent, spec, size=0.4):
    name, mesh = _part_mesh(m, "head")
    (_, _, z0), (_, _, z1) = mesh.bounds()
    z = z1 - (z1 - z0) * 0.18
    y = _top(mesh, z, (z1 - z0) * 0.08)
    s = size * k
    mesh.merge(cone((0.0, y - s * 0.1, z), (0.0, y + s, z + s * 0.25), s * 0.2, spec.get("horn_mat", "horn"), 6))


def brow_horns(m, k, accent, spec, size=0.6):
    name, mesh = _part_mesh(m, "head")
    (x0, _, z0), (x1, _, z1) = mesh.bounds()
    z = z0 + (z1 - z0) * 0.35
    y = _top(mesh, z, (z1 - z0) * 0.1)
    s = size * k
    for sd in (1, -1):
        b = (sd * (x1 - x0) * 0.25, y - s * 0.05, z)
        mesh.merge(cone(b, (b[0] + sd * s * 0.15, b[1] + s * 0.45, b[2] + s * 0.85), s * 0.12,
                        spec.get("horn_mat", "horn"), 6))


def crest_tube(m, k, accent, spec, size=0.8):
    """A hollow-looking tube crest sweeping up and back from the skull."""
    name, mesh = _part_mesh(m, "head")
    (x0, _, z0), (x1, y1, z1) = mesh.bounds()
    s = size * k
    base = (0.0, y1 * 0.9, z0 + (z1 - z0) * 0.55)
    pts = [base, (0.0, base[1] + s * 0.35, base[2] - s * 0.35), (0.0, base[1] + s * 0.55, base[2] - s * 0.8),
           (0.0, base[1] + s * 0.6, base[2] - s * 1.1)]
    r = (x1 - x0) * 0.16
    mesh.merge(tube(pts, [r, r * 1.1, r, r * 0.55], accent, 7))


def crest_fan(m, k, accent, spec, size=0.4):
    """A thin fin along the top of the skull."""
    name, mesh = _part_mesh(m, "head")
    (_, _, z0), (_, y1, z1) = mesh.bounds()
    s = size * k
    zb, zf = z0 + (z1 - z0) * 0.05, z0 + (z1 - z0) * 0.75
    yb, yf = _top(mesh, zb, (z1 - z0) * 0.12), _top(mesh, zf, (z1 - z0) * 0.12)
    mesh.merge(sheet([(0.0, yf - s * 0.05, zf), (0.0, yb - s * 0.05, zb), (0.0, yb + s * 0.9, zb - s * 0.5),
                      (0.0, (yb + yf) / 2 + s * 0.7, (zb + zf) / 2)], accent))


def dome(m, k, accent, spec, size=0.4):
    """A thick, rounded dome of bone on top of the head."""
    name, mesh = _part_mesh(m, "head")
    (x0, _, z0), (x1, y1, z1) = mesh.bounds()
    r = (x1 - x0) * 0.45 * size / 0.4
    zc = z0 + (z1 - z0) * 0.3
    mesh.merge(sphere(r, spec.get("horn_mat", "horn"), 4, 8, center=(0.0, _top(mesh, zc, (z1 - z0) * 0.1), zc),
                      stretch=(1.0, 0.75, 1.1)))


def extra_eyes(m, k, accent, spec, count=2):
    """More eyes in a row along each side of the head."""
    name, mesh = _part_mesh(m, "head")
    (x0, y0, z0), (x1, y1, z1) = mesh.bounds()
    r = (x1 - x0) * 0.09
    mat = spec.get("eye_mat") or spec.get("eyes") or "eye_black"
    for i in range(count):
        z = z1 - (z1 - z0) * (0.35 + 0.15 * i)
        for sd in (1, -1):
            mesh.merge(eye((sd * (x1 - x0) * 0.42, y0 + (y1 - y0) * 0.65, z), (sd, 0.4, 0.2), r, mat))


def antennae(m, k, accent, spec, size=0.3):
    name, mesh = _part_mesh(m, "head")
    (x0, _, z0), (x1, y1, z1) = mesh.bounds()
    s = size * k
    for sd in (1, -1):
        b = (sd * (x1 - x0) * 0.2, y1 * 0.9, z1 - (z1 - z0) * 0.2)
        mesh.merge(tube([b, (b[0] + sd * s * 0.3, b[1] + s * 0.5, b[2] + s * 0.4),
                         (b[0] + sd * s * 0.5, b[1] + s * 0.6, b[2] + s * 0.9)],
                        [s * 0.025, s * 0.02, s * 0.008], accent, 4))


def _back(m):
    name, mesh = _part_mesh(m, "body", "thorax", "seg_0")
    (x0, _, z0), (x1, _, z1) = mesh.bounds()
    return name, mesh, x1 - x0, z0, z1


def plates(m, k, accent, spec, count=9, size=0.7):
    """Two staggered rows of upright plates down the back, biggest over the hips."""
    name, mesh, w, z0, z1 = _back(m)
    shape = _verts(mesh)
    s = size * k
    for i in range(count):
        f = (i + 0.5) / count
        z = z1 - (z1 - z0) * (0.08 + 0.86 * f)
        y = _top(shape, z, (z1 - z0) * 0.06)
        h = s * (0.45 + 0.55 * math.sin(math.pi * min(1.0, f * 1.15)))
        b = h * 0.8
        x = (1 if i % 2 else -1) * w * 0.07
        mesh.merge(sheet([(x, y - h * 0.1, z + b * 0.5), (x, y + h * 0.55, z + b * 0.55), (x, y + h, z - b * 0.1),
                          (x, y + h * 0.5, z - b * 0.55), (x, y - h * 0.1, z - b * 0.5)], accent))


def sail(m, k, accent, spec, size=1.0):
    """A skin sail held up by long spines along the back."""
    name, mesh, w, z0, z1 = _back(m)
    s = size * k
    n = 9
    tops = []
    for i in range(n):
        f = i / (n - 1)
        z = z1 - (z1 - z0) * (0.15 + 0.7 * f)
        y = _top(mesh, z, (z1 - z0) * 0.06)
        tops.append(((0.0, y - s * 0.05, z), (0.0, y + s * (0.25 + 0.75 * math.sin(math.pi * f)), z - s * 0.08)))
    for (b0, t0), (b1, t1) in zip(tops, tops[1:]):
        mesh.merge(sheet([b0, t0, t1, b1], accent))
    for b, t in tops:
        mesh.merge(tube([b, t], [s * 0.02, s * 0.008], spec.get("horn_mat", "horn"), 4))


def spikes(m, k, accent, spec, count=6, size=None):
    """A row of spines down the middle of the back."""
    name, mesh, w, z0, z1 = _back(m)
    shape = _verts(mesh)
    s = (size or 0.12) * k if size else w * 0.25
    for i in range(count):
        z = z1 - (z1 - z0) * (0.12 + 0.76 * i / max(count - 1, 1))
        y = _top(shape, z, (z1 - z0) * 0.06)
        mesh.merge(cone((0.0, y - s * 0.1, z), (0.0, y + s, z - s * 0.4), s * 0.22, spec.get("horn_mat", "horn"), 5))


def osteoderms(m, k, accent, spec, count=12):
    """Bony studs over the back in three rows."""
    name, mesh, w, z0, z1 = _back(m)
    shape = _verts(mesh)
    r = w * 0.07
    per = max(1, count // 3)
    for row in (-1, 0, 1):
        for i in range(per):
            z = z1 - (z1 - z0) * (0.1 + 0.8 * (i + 0.5 * (row != 0)) / per)
            y = _top(shape, z, (z1 - z0) * 0.05)
            x = row * w * 0.22
            mesh.merge(cone((x, y - r * 0.6 - abs(row) * w * 0.06, z), (x, y + r * 1.2 - abs(row) * w * 0.06, z),
                            r, "osteoderm", 5))


def shoulder_spikes(m, k, accent, spec, size=0.4):
    name, mesh, w, z0, z1 = _back(m)
    s = size * k
    z = z1 - (z1 - z0) * 0.25
    y = _top(mesh, z, (z1 - z0) * 0.08) - w * 0.25
    for sd in (1, -1):
        for j in range(2):
            b = (sd * w * 0.42, y - j * w * 0.12, z - j * s * 0.5)
            mesh.merge(cone(b, (b[0] + sd * s, b[1] + s * 0.2, b[2] - s * 0.15), s * 0.16,
                            spec.get("horn_mat", "horn"), 5))


def quill_crest(m, k, accent, spec, count=8, size=0.3):
    """Long quills (or feathers) raised along the neck and back."""
    s = size * k
    for name in ("neck", "body"):
        if name not in m.parts:
            continue
        mesh = m.parts[name].mesh
        shape = _verts(mesh)
        (x0, _, z0), (x1, _, z1) = mesh.bounds()
        n = max(2, count // 2)
        for i in range(n):
            z = z0 + (z1 - z0) * (0.15 + 0.7 * i / (n - 1))
            y = _top(shape, z, (z1 - z0) * 0.08)
            mesh.merge(cone((0.0, y - s * 0.05, z), (0.0, y + s * 0.6, z - s * 0.8), s * 0.06, "quills", 4))


def tail_club(m, k, accent, spec, size=0.4):
    name = _last_tail(m)
    if name is None:
        return
    mesh = m.parts[name].mesh
    (_, _, z0), _ = mesh.bounds()
    r = size * k
    mesh.merge(sphere(r * 0.6, "osteoderm", 4, 8, center=(0.0, 0.0, z0 + r * 0.2), stretch=(1.3, 0.7, 1.0)))


def tail_spikes(m, k, accent, spec, size=0.6):
    """Two pairs of long spikes near the end of the tail."""
    name = _last_tail(m)
    if name is None:
        return
    mesh = m.parts[name].mesh
    (_, _, z0), (_, _, z1) = mesh.bounds()
    s = size * k
    for j, f in enumerate((0.25, 0.6)):
        z = z0 + (z1 - z0) * f
        for sd in (1, -1):
            b = (sd * s * 0.05, s * 0.05, z)
            mesh.merge(cone(b, (sd * s * 0.75, s * (0.5 - 0.15 * j), z - s * 0.3), s * 0.08,
                            spec.get("horn_mat", "horn"), 5))


def tail_fan(m, k, accent, spec, size=0.3):
    """A fan of feathers spread at the tip of the tail."""
    name = _last_tail(m)
    if name is None:
        return
    mesh = m.parts[name].mesh
    (_, _, z0), _ = mesh.bounds()
    s = size * k
    tip = (0.0, 0.0, z0 + s * 0.2)
    for i in range(5):
        a = math.radians(-50 + 25 * i)
        p = (math.sin(a) * s, 0.0, tip[2] - math.cos(a) * s)
        q = (math.sin(a + 0.2) * s * 0.9, 0.0, tip[2] - math.cos(a + 0.2) * s * 0.9)
        mesh.merge(sheet([tip, p, q], accent if accent.startswith("down") else "feathers"))


def tail_sting(m, k, accent, spec, size=0.3):
    name = _last_tail(m)
    if name is None:
        return
    mesh = m.parts[name].mesh
    (_, _, z0), _ = mesh.bounds()
    s = size * k
    mesh.merge(cone((0.0, 0.0, z0 + s * 0.1), (0.0, s * 0.3, z0 - s), s * 0.12, "claw", 5))


def long_abdomen(m, k, accent, spec, size=0.5):
    """A long thin abdomen behind a flyer's body, in segments (a dragonfly's)."""
    name, mesh = _part_mesh(m, "body")
    (x0, _, z0), (x1, _, _) = mesh.bounds()
    s = size * k
    r = (x1 - x0) * 0.25
    pts = [(0.0, 0.0, z0 + r)] + [(0.0, -s * 0.04 * i, z0 - s * i / 4) for i in range(1, 5)]
    mesh.merge(tube(pts, [r, r * 0.9, r * 0.8, r * 0.7, r * 0.4], spec.get("coat", "chitin_green"), 6))


# --------------------------------------------------------------------------- horror parts
#
# Eyes by the dozen, tentacles, biomechanical pipes and ribs, an elongated
# skull, blisters, and a single mismatched limb: added onto any body plan.

HORROR_EYES = ["eye_milky", "eye_void", "eye_red", "eye_yellow", "eye_glow", "eye_black"]


def _head(m):
    return _part_mesh(m, "head", "seg_0", "thorax", "body")


def _ellipsoid_point(lo, hi, d):
    c = [(a + b) / 2 for a, b in zip(lo, hi)]
    r = [(b - a) / 2 for a, b in zip(lo, hi)]
    n = math.sqrt(sum(v * v for v in d)) or 1.0
    d = [v / n for v in d]
    return tuple(c[i] + d[i] * r[i] * 0.92 for i in range(3)), tuple(d)


def _rand_dir(rng, up=0.0, front=0.0):
    while True:
        d = [float(v) for v in rng.normal(size=3)]
        d[1] += up
        d[2] += front
        if d[1] > -0.2:
            return d


def eye_cluster(m, k, accent, spec, count=8, seed=0):
    """A crowd of eyes of every size over the top and front of the head, each a different kind."""
    name, mesh = _head(m)
    lo, hi = mesh.bounds()
    rng = rng_for("eye-cluster", m.name, count, seed)
    big = min(hi[0] - lo[0], hi[1] - lo[1]) * 0.24
    out = Mesh()
    for i in range(count):
        p, d = _ellipsoid_point(lo, hi, _rand_dir(rng, 0.6, 0.8))
        own = spec.get("eyes") if isinstance(spec.get("eyes"), str) else spec.get("eye_mat", "eye_milky")
        mat = HORROR_EYES[int(rng.integers(len(HORROR_EYES)))] if i else own
        out.merge(eye(p, d, big * float(rng.uniform(0.45, 1.1)), mat))
    mesh.merge(out)


def body_eyes(m, k, accent, spec, count=6, seed=0):
    """Eyes opening along the flanks and back."""
    name, mesh = _part_mesh(m, "body", "abdomen", "thorax", "seg_1", "seg_0")
    lo, hi = mesh.bounds()
    rng = rng_for("body-eyes", m.name, count, seed)
    big = (hi[1] - lo[1]) * 0.15
    for _ in range(count):
        d = _rand_dir(rng, 0.5)
        d[2] *= 0.3
        p, d = _ellipsoid_point(lo, hi, d)
        mesh.merge(eye(p, d, big * float(rng.uniform(0.6, 1.2)), HORROR_EYES[int(rng.integers(3))]))


def stalk_eyes(m, k, accent, spec, count=3, size=0.4):
    """Eyes on long bending stalks from the top of the head."""
    name, mesh = _head(m)
    (x0, _, z0), (x1, y1, z1) = mesh.bounds()
    s = size * k
    r = s * 0.04
    for i in range(count):
        a = -0.9 + 1.8 * (i + 0.5) / count
        b = (math.sin(a) * (x1 - x0) * 0.3, y1 * 0.9, z0 + (z1 - z0) * 0.5)
        mid = (b[0] + math.sin(a) * s * 0.35, b[1] + s * 0.55, b[2] + s * 0.1)
        tip = (b[0] + math.sin(a) * s * 0.6, b[1] + s * 0.8, b[2] + s * 0.35)
        mesh.merge(tube([b, mid, tip], [r * 1.3, r, r * 0.8], "tendril", 5))
        mesh.merge(sphere(r * 2.2, "flesh_pale", 3, 6, center=tip))
        mesh.merge(eye((tip[0], tip[1], tip[2] + r * 1.6), (0.0, 0.2, 1.0), r * 2.0,
                       HORROR_EYES[i % len(HORROR_EYES)]))


def face_tentacles(m, k, accent, spec, count=4, size=0.5):
    """Tentacles hanging from round the mouth, curling at the tips."""
    name, mesh = _part_mesh(m, "jaw", "jaw_l", "head", "seg_0")
    (x0, y0, z0), (x1, y1, z1) = mesh.bounds()
    s = size * k
    r = max((x1 - x0) * 0.07, s * 0.035)
    for i in range(count):
        a = math.pi * (i + 0.5) / count - math.pi / 2
        b = (math.sin(a) * (x1 - x0) * 0.35, y0 + (y1 - y0) * 0.3, z1 - (z1 - z0) * 0.15)
        curl = 1 if i % 2 else -1
        pts = [b, (b[0] + math.sin(a) * s * 0.1, b[1] - s * 0.35, b[2] + s * 0.12),
               (b[0] + math.sin(a) * s * 0.15, b[1] - s * 0.7, b[2] + s * 0.05),
               (b[0] + math.sin(a) * s * 0.15 + curl * s * 0.12, b[1] - s * 0.85, b[2] - s * 0.1)]
        mesh.merge(tube(pts, [r, r * 0.8, r * 0.5, r * 0.15], "tendril", 5))


def back_tentacles(m, k, accent, spec, count=4, size=1.0):
    """Long tentacles rising from the back and arching over it."""
    name, mesh, w, z0, z1 = _back(m)
    s = size * k
    r = max(w * 0.06, s * 0.03)
    for i in range(count):
        z = z0 + (z1 - z0) * (0.3 + 0.45 * i / max(1, count - 1))
        sd = 1 if i % 2 else -1
        y = _top(mesh, z, (z1 - z0) * 0.08)
        b = (sd * w * 0.15, y - r, z)
        pts = [b, (b[0] + sd * s * 0.15, b[1] + s * 0.45, b[2] - s * 0.05),
               (b[0] + sd * s * 0.35, b[1] + s * 0.7, b[2] - s * 0.3),
               (b[0] + sd * s * 0.45, b[1] + s * 0.55, b[2] - s * 0.6),
               (b[0] + sd * s * 0.4, b[1] + s * 0.35, b[2] - s * 0.7)]
        mesh.merge(tube(pts, [r, r * 0.85, r * 0.6, r * 0.35, r * 0.1], "tendril", 5))


def pipes(m, k, accent, spec, count=2):
    """Ribbed pipes, half gristle and half machine, running from the shoulders into the hips."""
    name, mesh, w, z0, z1 = _back(m)
    r = w * 0.07
    for i in range(count):
        sd = 1 if i % 2 == 0 else -1
        x = sd * w * (0.22 + 0.12 * (i // 2))
        yf, yb = _top(mesh, z1 - (z1 - z0) * 0.2, (z1 - z0) * 0.1), _top(mesh, z0 + (z1 - z0) * 0.2, (z1 - z0) * 0.1)
        zf, zb = z1 - (z1 - z0) * 0.18, z0 + (z1 - z0) * 0.18
        hump = w * (0.25 + 0.1 * i)
        pts = [(x * 0.8, yf - r, zf), (x, yf + hump * 0.8, zf - (zf - zb) * 0.25),
               (x * 1.1, max(yf, yb) + hump, (zf + zb) / 2), (x, yb + hump * 0.8, zb + (zf - zb) * 0.25),
               (x * 0.8, yb - r, zb)]
        mesh.merge(tube(pts, [r] * len(pts), "ribbed_tube", 6))


def ribs(m, k, accent, spec, count=5):
    """Ribs showing through: bony arches standing proud of the flanks."""
    name, mesh, w, z0, z1 = _back(m)
    (_, y0, _), (_, y1, _) = mesh.bounds()
    mat = "biomech_bone" if spec.get("coat", "").startswith("biomech") else "bone"
    for i in range(count):
        z = z1 - (z1 - z0) * (0.25 + 0.4 * i / max(1, count - 1))
        y = _top(mesh, z, (z1 - z0) * 0.06)
        for sd in (1, -1):
            pts = [(sd * w * 0.08, y + w * 0.03, z), (sd * w * 0.48, y - (y1 - y0) * 0.1, z - w * 0.05),
                   (sd * w * 0.56, y0 + (y1 - y0) * 0.45, z - w * 0.1), (sd * w * 0.42, y0 + (y1 - y0) * 0.15,
                                                                         z - w * 0.12)]
            mesh.merge(tube(pts, [w * 0.04, w * 0.035, w * 0.03, w * 0.02], mat, 5))


def crown(m, k, accent, spec, size=0.6):
    """The skull drawn out into a long, ridged dome sweeping back over the neck."""
    name, mesh = _part_mesh(m, "head")
    if mesh is None:
        return
    (x0, y0, z0), (x1, y1, z1) = mesh.bounds()
    s = size * k
    r = (x1 - x0) * 0.42
    base = (0.0, y0 + (y1 - y0) * 0.6, z0 + (z1 - z0) * 0.55)
    pts = [base, (0.0, base[1] + s * 0.15, base[2] - s * 0.4), (0.0, base[1] + s * 0.25, base[2] - s * 0.8),
           (0.0, base[1] + s * 0.3, base[2] - s * 1.1)]
    mat = spec.get("coat") if str(spec.get("coat", "")).startswith("biomech") else "biomech_black"
    mesh.merge(tube(pts, [r, r * 0.85, r * 0.55, r * 0.12], mat, 7))


def pustules(m, k, accent, spec, count=8, seed=0):
    """Swollen blisters over the back and flanks."""
    name, mesh = _part_mesh(m, "body", "abdomen", "seg_1", "seg_0")
    lo, hi = mesh.bounds()
    rng = rng_for("pustules", m.name, count, seed)
    big = (hi[1] - lo[1]) * 0.14
    for _ in range(count):
        p, d = _ellipsoid_point(lo, hi, _rand_dir(rng, 0.8))
        mesh.merge(sphere(big * float(rng.uniform(0.5, 1.2)), "pustule", 3, 6, center=p))


def mandibles(m, k, accent, spec, size=0.3):
    """Hooked mandibles either side of the mouth, opening sideways."""
    name, mesh = _part_mesh(m, "jaw", "jaw_l", "head")
    (x0, y0, z0), (x1, y1, z1) = mesh.bounds()
    s = size * k
    for sd in (1, -1):
        b = (sd * (x1 - x0) * 0.45, y0 + (y1 - y0) * 0.4, z1 - (z1 - z0) * 0.3)
        pts = [b, (b[0] + sd * s * 0.35, b[1], b[2] + s * 0.4), (b[0] + sd * s * 0.1, b[1] - s * 0.05, b[2] + s * 0.8)]
        mesh.merge(tube(pts, [s * 0.08, s * 0.06, s * 0.01], "biomech_bone", 5))


def odd_limb(m, k, accent, spec, kind="scythe", size=0.8, side=1):
    """One limb that belongs to something else: a scythe, a crab's claw or a
    bundle of tentacles, growing from one shoulder only."""
    name, mesh, w, z0, z1 = _back(m)
    (_, y0, _), (_, y1, _) = mesh.bounds()
    s = size * k
    b = (side * w * 0.45, y0 + (y1 - y0) * 0.65, z1 - (z1 - z0) * 0.2)
    r = max(w * 0.07, s * 0.05)
    if kind == "scythe":  # folded forward like a mantis's
        elbow = (b[0] + side * s * 0.2, b[1] + s * 0.55, b[2] + s * 0.25)
        tip = (elbow[0] + side * s * 0.05, elbow[1] - s * 0.2, elbow[2] + s * 0.6)
        mesh.merge(tube([b, elbow], [r, r * 0.8], "biomech_black", 6))
        mesh.merge(tube([elbow, (elbow[0], elbow[1] + s * 0.1, elbow[2] + s * 0.3), tip], [r * 0.8, r * 0.5, r * 0.05],
                        "biomech_bone", 5))
    elif kind == "claw":  # a heavy pincer held up
        elbow = (b[0] + side * s * 0.35, b[1] + s * 0.2, b[2] + s * 0.3)
        hand = (elbow[0], elbow[1] + s * 0.05, elbow[2] + s * 0.35)
        mesh.merge(tube([b, elbow, hand], [r, r * 0.9, r * 1.4], spec.get("shell_mat", "chitin_dark"), 6))
        for j, up in enumerate((1, -1)):
            mesh.merge(tube([hand, (hand[0], hand[1] + up * s * 0.12, hand[2] + s * 0.25),
                             (hand[0], hand[1] + up * s * 0.02, hand[2] + s * 0.45)],
                            [r * 1.1, r * 0.7, r * 0.05], "chitin_dark" if j else "claw", 5))
    else:  # a bundle of tentacles
        for j in range(3):
            a = (j - 1) * 0.5
            pts = [b, (b[0] + side * s * 0.25, b[1] + s * 0.1 + a * s * 0.2, b[2] + s * 0.3),
                   (b[0] + side * s * 0.35, b[1] - s * 0.25 + a * s * 0.3, b[2] + s * 0.55),
                   (b[0] + side * s * 0.3, b[1] - s * 0.45 + a * s * 0.2, b[2] + s * 0.5)]
            mesh.merge(tube(pts, [r * 0.7, r * 0.55, r * 0.35, r * 0.08], "tendril", 5))


# --------------------------------------------------------------------------- cybernetic parts
#
# Machines grafted onto flesh: optics, plates, rails and vents, braced legs,
# cables, a working arm on the back, a bladed tail. Metals are "cyber_plate",
# "gunmetal" and "chrome"; the light is "optic" (or spec["glow"]).

def _glow(spec):
    return spec.get("glow", "optic")


def cyber_eye(m, k, accent, spec, size=0.06, side=1):
    """One eye replaced by a glowing optic in a round metal housing."""
    name, mesh = _head(m)
    lo, hi = mesh.bounds()
    p, n = _ellipsoid_point(lo, hi, (side * 0.55, 0.35, 0.75))
    r = max(size * k, (hi[0] - lo[0]) * 0.14)
    back = (p[0] - n[0] * r * 0.4, p[1] - n[1] * r * 0.4, p[2] - n[2] * r * 0.4)
    tip = (p[0] + n[0] * r * 0.5, p[1] + n[1] * r * 0.5, p[2] + n[2] * r * 0.5)
    mesh.merge(tube([back, tip], [r, r * 0.9], "gunmetal", 8))
    mesh.merge(eye(tip, n, r * 0.75, _glow(spec)))


def jaw_plate(m, k, accent, spec):
    """A steel plate bolted over the jaw and the front of the muzzle."""
    name, mesh = _part_mesh(m, "jaw", "jaw_l", "head")
    (x0, y0, z0), (x1, y1, z1) = mesh.bounds()
    w, h, d = (x1 - x0) * 1.08, (y1 - y0) * 0.55, (z1 - z0) * 0.6
    mesh.merge(box(w, h, d, "cyber_plate", center=((x0 + x1) / 2, y0 + h * 0.4, z1 - d * 0.45), top=(0.85, 0.9)))


def plating(m, k, accent, spec, count=4):
    """Riveted plates over the back and shoulders, overlapping like armour."""
    name, mesh, w, z0, z1 = _back(m)
    shape = _verts(mesh)
    L = z1 - z0
    for i in range(count):
        z = z1 - L * (0.15 + 0.7 * i / max(1, count - 1))
        y = _top(shape, z, L * 0.06)
        mesh.merge(box(w * 0.75, w * 0.07, L * 0.2, "cyber_plate", center=(0.0, y + w * 0.01, z), top=(0.8, 0.9)))


def spine_rail(m, k, accent, spec, count=7):
    """Metal vertebrae along the spine, a light in each."""
    name, mesh, w, z0, z1 = _back(m)
    shape = _verts(mesh)
    L = z1 - z0
    s = w * 0.12
    for i in range(count):
        z = z1 - L * (0.1 + 0.8 * i / max(1, count - 1))
        y = _top(shape, z, L * 0.05)
        mesh.merge(box(s * 1.4, s, s * 1.2, "gunmetal", center=(0.0, y + s * 0.3, z)))
        mesh.merge(box(s * 0.5, s * 0.25, s * 0.5, _glow(spec), center=(0.0, y + s * 0.9, z)))


def back_arm(m, k, accent, spec, size=0.6, side=1):
    """A jointed machine arm mounted on the shoulders, ending in a claw."""
    name, mesh, w, z0, z1 = _back(m)
    shape = _verts(mesh)
    L = z1 - z0
    s = size * k
    zb = z1 - L * 0.25
    b = (side * w * 0.25, _top(shape, zb, L * 0.05), zb)
    elbow = (b[0] + side * s * 0.15, b[1] + s * 0.55, b[2] - s * 0.1)
    wrist = (elbow[0] + side * s * 0.05, elbow[1] + s * 0.05, elbow[2] + s * 0.55)
    r = max(w * 0.06, s * 0.05)
    mesh.merge(sphere(r * 1.6, "chrome", 3, 6, center=b))
    mesh.merge(tube([b, elbow], [r, r * 0.9], "gunmetal", 6))
    mesh.merge(sphere(r * 1.3, "chrome", 3, 6, center=elbow))
    mesh.merge(tube([elbow, wrist], [r * 0.9, r * 0.7], "gunmetal", 6))
    for a in (-1, 1):
        mesh.merge(cone(wrist, (wrist[0] + a * s * 0.08, wrist[1] - s * 0.06, wrist[2] + s * 0.22), r * 0.5,
                        "steel", 4))
    mesh.merge(tube([b, (b[0], b[1] - r, b[2] - L * 0.2)], [r * 0.4, r * 0.4], "cable", 5))


def vents(m, k, accent, spec, count=2):
    """Exhaust stacks over the hips, glowing inside."""
    name, mesh, w, z0, z1 = _back(m)
    shape = _verts(mesh)
    L = z1 - z0
    r = w * 0.09
    for i in range(count):
        sd = 1 if i % 2 == 0 else -1
        z = z0 + L * (0.3 + 0.08 * (i // 2))
        y = _top(shape, z, L * 0.05)
        c = (sd * w * 0.22, y + r * 1.2, z)
        mesh.merge(cylinder(r, r * 1.15, r * 3.0, "carbon", 8, "y", c))
        mesh.merge(cylinder(r * 0.8, r * 0.8, r * 0.1, _glow(spec), 8, "y", (c[0], c[1] + r * 1.5, c[2])))


def cables(m, k, accent, spec, count=2):
    """Cables slung from the back of the skull down into the shoulders."""
    hname, head = _head(m)
    name, mesh, w, z0, z1 = _back(m)
    shape = _verts(mesh)
    L = z1 - z0
    r = w * 0.045
    for i in range(count):
        sd = 1 if i % 2 == 0 else -1
        zf = z1 - L * 0.05
        zb = z1 - L * (0.35 + 0.1 * i)
        yf, yb = _top(shape, zf, L * 0.05), _top(shape, zb, L * 0.05)
        x = sd * w * (0.15 + 0.08 * i)
        pts = [(x * 0.6, yf + r, zf + L * 0.04), (x, max(yf, yb) + w * 0.15, (zf + zb) / 2), (x, yb, zb)]
        mesh.merge(tube(pts, [r] * 3, "cable", 5))


def leg_braces(m, k, accent, spec, which="all"):
    """Chrome struts with pistons down the outside of each leg."""
    for n, part in m.parts.items():
        if not (n.startswith("upper_") or n.startswith("lower_")):
            continue
        if which == "front" and not n.endswith(("fl", "fr")):
            continue
        mesh = part.mesh
        (x0, y0, z0), (x1, y1, z1) = mesh.bounds()
        sd = 1 if n.endswith(("l", "fl", "bl")) else -1
        x = x1 if sd > 0 else x0
        zc = (z0 + z1) / 2
        r = max(0.006, (x1 - x0) * 0.12)
        mesh.merge(tube([(x, y1 - (y1 - y0) * 0.1, zc), (x, y0 + (y1 - y0) * 0.1, zc)], [r, r], "chrome", 5))
        mesh.merge(box(r * 3, (y1 - y0) * 0.15, r * 3, "gunmetal", center=(x, y0 + (y1 - y0) * 0.5, zc)))


def antenna_array(m, k, accent, spec, count=2, size=0.25):
    """Thin aerials from the back of the skull, each tipped with a light."""
    name, mesh = _head(m)
    lo, hi = mesh.bounds()
    s = size * k
    for i in range(count):
        a = (i - (count - 1) / 2) * 0.5
        p, n = _ellipsoid_point(lo, hi, (a, 1.0, -0.6))
        tip = (p[0] + a * s * 0.3, p[1] + s, p[2] - s * 0.35)
        mesh.merge(tube([p, tip], [s * 0.025, s * 0.012], "chrome", 4))
        mesh.merge(sphere(s * 0.04, _glow(spec), 2, 5, center=tip))


def tail_blade(m, k, accent, spec, size=0.3):
    """The tail ends in a flat blade."""
    name = _last_tail(m)
    if name is None:
        return
    mesh = m.parts[name].mesh
    (_, y0, z0), (_, y1, _) = mesh.bounds()
    s = size * k
    yc = (y0 + y1) / 2
    mesh.merge(box(s * 0.04, s * 0.3, s * 0.2, "gunmetal", center=(0.0, yc, z0 + s * 0.05)))
    mesh.merge(box(s * 0.02, s * 0.35, s * 0.8, "steel", center=(0.0, yc, z0 - s * 0.4), top=(1.0, 0.2),
                   shift=(0.0, -s * 0.3)))


def muscle_graft(m, k, accent, spec, count=2):
    """Bands of bare synthetic muscle along the flanks, stapled at the ends."""
    name, mesh, w, z0, z1 = _back(m)
    (_, y0, _), (_, y1, _) = mesh.bounds()
    L = z1 - z0
    for i in range(count):
        sd = 1 if i % 2 == 0 else -1
        y = y0 + (y1 - y0) * (0.55 - 0.1 * (i // 2))
        pts = [(sd * w * 0.47, y, z1 - L * 0.25), (sd * w * 0.53, y, z1 - L * 0.5), (sd * w * 0.46, y, z1 - L * 0.75)]
        mesh.merge(tube(pts, [w * 0.05, w * 0.08, w * 0.05], "synth_muscle", 6))
        for p in (pts[0], pts[-1]):
            mesh.merge(box(w * 0.04, w * 0.12, w * 0.04, "chrome", center=p))


# --------------------------------------------------------------------------- robotic parts
#
# Whole machines: a boxed head with a screen for a face, a chassis over the
# back, caps over every joint, a glowing power core, a sensor dish. They
# take the body's coat (a painted panel) and the species' light, spec["glow"].

def head_box(m, k, accent, spec, face="screen"):
    """The head inside a box, its front a screen (face "screen") or a visor slit ("visor")."""
    name, mesh = _part_mesh(m, "head", "thorax")
    (x0, y0, z0), (x1, y1, z1) = mesh.bounds()
    w, h, d = (x1 - x0) * 1.1, (y1 - y0) * 0.85, (z1 - z0) * 0.75
    c = ((x0 + x1) / 2, y0 + (y1 - y0) * 0.55, z1 - d * 0.55)
    coat = spec.get("coat") or spec.get("shell") or "robo_white"
    mesh.merge(box(w, h, d, {"default": coat, "front": "servo"}, center=c, top=(0.9, 0.9)))
    if face == "visor":
        mesh.merge(box(w * 0.8, h * 0.18, d * 0.05, _glow(spec), center=(c[0], c[1] + h * 0.1, c[2] + d * 0.5)))
    else:
        mesh.merge(box(w * 0.75, h * 0.6, d * 0.04, "screen", center=(c[0], c[1], c[2] + d * 0.5)))
        for sd in (-1, 1):
            mesh.merge(box(w * 0.12, h * 0.12, d * 0.05, _glow(spec), center=(c[0] + sd * w * 0.18, c[1] + h * 0.08,
                                                                           c[2] + d * 0.52)))


def chassis(m, k, accent, spec, size=1.0):
    """A boxy shell over the back: the body becomes a machine's frame."""
    name, mesh, w, z0, z1 = _back(m)
    (_, y0, _), (_, y1, _) = mesh.bounds()
    L = z1 - z0
    yc = y0 + (y1 - y0) * 0.62
    coat = spec.get("coat") or spec.get("shell") or "robo_white"
    mesh.merge(box(w * 1.08 * size, (y1 - y0) * 0.5, L * 0.72, {"default": coat, "bottom": "servo"},
                   center=(0.0, yc, (z0 + z1) / 2 + L * 0.03), top=(0.85, 0.92)))
    mesh.merge(box(w * 0.3, (y1 - y0) * 0.06, L * 0.5, spec.get("belly", "robo_black"),
                   center=(0.0, yc + (y1 - y0) * 0.27, (z0 + z1) / 2)))


def joint_caps(m, k, accent, spec):
    """A ball of servo over the top of every limb joint."""
    for n, part in m.parts.items():
        if not n.startswith(("upper_", "lower_", "arm_", "femur_")):
            continue
        mesh = part.mesh
        (x0, y0, z0), (x1, y1, z1) = mesh.bounds()
        r = max(0.01, max(x1 - x0, z1 - z0) * 0.55)
        top = ((x0 + x1) / 2, y1 - r * 0.4, (z0 + z1) / 2)
        mesh.merge(sphere(r, "servo", 3, 6, center=top))


def power_core(m, k, accent, spec, size=0.2):
    """A glowing core in a ring frame, set into the chest or the back."""
    name, mesh, w, z0, z1 = _back(m)
    shape = _verts(mesh)
    L = z1 - z0
    z = z1 - L * 0.4
    y = _top(shape, z, L * 0.06)
    r = max(w * 0.2, size * k * 0.3)
    mesh.merge(cylinder(r * 1.25, r * 1.25, r * 0.35, "chrome", 10, "y", (0.0, y + r * 0.1, z)))
    mesh.merge(cylinder(r, r, r * 0.45, _glow(spec), 10, "y", (0.0, y + r * 0.15, z)))


def sensor_dish(m, k, accent, spec, size=0.3):
    """A small dish on a mast over the hips."""
    name, mesh, w, z0, z1 = _back(m)
    shape = _verts(mesh)
    L = z1 - z0
    z = z0 + L * 0.3
    y = _top(shape, z, L * 0.06)
    s = max(w * 0.4, size * k)
    mesh.merge(cylinder(s * 0.05, s * 0.05, s * 0.6, "servo", 6, "y", (0.0, y + s * 0.3, z)))
    mesh.merge(cylinder(s * 0.08, s * 0.5, s * 0.18, "cyber_plate", 10, "y", (0.0, y + s * 0.7, z),
                        cap_mats=("chrome", "cyber_plate")))
    mesh.merge(sphere(s * 0.06, _glow(spec), 2, 5, center=(0.0, y + s * 0.9, z)))


PARTS = {f.__name__: f for f in (frill, nose_horn, brow_horns, crest_tube, crest_fan, dome, extra_eyes, antennae,
                                  plates, sail, spikes, osteoderms, shoulder_spikes, quill_crest, tail_club,
                                  tail_spikes, tail_fan, tail_sting, long_abdomen, eye_cluster, body_eyes,
                                  stalk_eyes, face_tentacles, back_tentacles, pipes, ribs, crown, pustules,
                                  mandibles, odd_limb, cyber_eye, jaw_plate, plating, spine_rail, back_arm,
                                  vents, cables, leg_braces, antenna_array, tail_blade, muscle_graft, head_box,
                                  chassis, joint_caps, power_core, sensor_dish)}
PARTS.update(humanoid.HEAD_PARTS)

