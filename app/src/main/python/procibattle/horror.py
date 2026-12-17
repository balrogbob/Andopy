"""Horror worlds (a procibattle.alien theme): biomechanical cosmic horror.
Things put together wrong: a body with another creature's head or legs or
tail, one limb that belongs to something else, eyes by the dozen, mouths
ringed with tentacles, skulls drawn out into long ridged domes, ribbed pipes
of gristle and black metal running under the skin, ribs standing proud of
the flanks, blisters, glowing ichor.

Every species is mismatched by its seed (sp["mismatch"] names what each
borrowed part came from), so two worlds of horrors look nothing alike. The
three folk races are intelligent: like procibattle.furrian's, they go on
all fours, rear up to work and fight, and are dressed by procibattle.civ
for their era (tribal, modern, scifi or space):

    from procibattle import alien
    rows = alien.roster("horror", world=3)           # three races, then the things they live among
    m = alien.build(rows[0], 4, caste="warrior")
    rows = alien.roster("horror", 3, era="space")    # the same races, spacefaring

Their world's plants and rocks are the "horror" kit (eye stalks, tendril
bushes, vein trees, pods, ribbed pillars, egg clusters); its ground is the
"horror" region style.
"""

FLESH = ["flesh_red", "flesh_pale", "flesh_grey", "flesh_bruise", "veined"]
BIOMECH = ["biomech_black", "biomech_oil", "biomech_bone"]
SKINS = FLESH + BIOMECH + ["void_skin", "tendril"]
BELLIES = ["sinew", "flesh_red", "veined", "flesh_pale", "biomech_bone"]
EYES = ["eye_milky", "eye_void", "eye_red", "eye_glow"]
SHELLS = ["biomech_black", "biomech_oil", "chitin_dark", "flesh_bruise", "void_skin"]

# Body fields that can come from another archetype of the same plan (any
# theme), lengths scaled to this body: what makes a horror "mismatched".
MISMATCH = {
    "quadruped": dict(head=["head", "head_r", "snout", "snout_r", "ears", "ear", "horns", "horn", "fangs", "tusks"],
                      neck=["neck", "neck_r", "neck_angle"], legs=["leg_r", "paw", "stance", "hooves"],
                      tail=["tail", "tail_len", "tail_r", "tail_lift", "tail_curl"]),
    "biped": dict(head=["head", "head_r", "snout", "snout_r", "fangs"], neck=["neck", "neck_r", "neck_angle"],
                  arms=["arm", "arm_r"], tail=["tail_len", "tail_r", "tail_lift"]),
    "bug": dict(head=["head", "jaws", "horn"], tail=["tail", "tail_len"], claws=["pincers"]),
}
ANGLES = {"neck_angle", "tail_lift", "tail_curl"}  # not scaled

# --------------------------------------------------------------------------- archetypes

_FOLK = dict(plan="quadruped", role="folk", temperament="territorial", herd=(2, 6), folk=True, coat_pool=SKINS,
             bellies=BELLIES, eyes=EYES, vary=0.12, mismatch=0.5,
             fixed=dict(hands=True, skin="maw", feet="claw", mane=False))


def _race(label, voice, size, spec, parts, choose=None, **kw):
    return dict(_FOLK, label=label, voice=voice, size=size, spec=spec, parts=parts, choose=choose or {}, **kw)


_LEAN = dict(length=1.05, shoulder=0.8, chest=(0.18, 0.23), hips=(0.16, 0.19), tuck=0.3, neck=0.3, neck_r=0.09,
             neck_angle=0.45, head=0.25, head_r=0.1, snout=0.12, snout_r=0.06, leg_r=0.06, paw=0.07, ear=0.06,
             tail="thin", tail_len=0.6, tail_r=0.045)

ARCHETYPES = {
    # the races
    "seerfolk": _race("seerfolk", ("hiss", "screech", "squeak", "screech"), (0.9, 1.1),
                      dict(_LEAN, ears=None, fangs=False),
                      [("eye_cluster", 1.0, {"count": (9, 16)}), ("face_tentacles", 0.8, {"count": (3, 6),
                                                                                          "size": (0.25, 0.4)}),
                       ("stalk_eyes", 0.3, {"count": (2, 3), "size": (0.25, 0.4)})],
                      coat_pool=FLESH + ["void_skin"]),
    "huskfolk": _race("huskfolk", ("rattle", "growl", "rattle", "hiss"), (0.95, 1.2),
                      dict(_LEAN, length=1.15, shoulder=0.9, chest=(0.22, 0.27), ears=None, snout=0.16,
                           snout_r=0.05, tail="thin", tail_len=0.9, tail_r=0.04, tail_lift=-0.2),
                      [("crown", 1.0, {"size": (0.35, 0.6)}), ("pipes", 0.8, {"count": (2, 4)}),
                       ("ribs", 0.6, {"count": (3, 5)}), ("eye_cluster", 0.3, {"count": (3, 5)})],
                      coat_pool=BIOMECH + ["flesh_grey"]),
    "mawfolk": _race("mawfolk", ("growl", "roar", "hiss", "roar"), (1.0, 1.25),
                     dict(_LEAN, length=1.2, shoulder=0.85, chest=(0.26, 0.3), hips=(0.2, 0.22), head=0.3,
                          head_r=0.13, snout=0.18, snout_r=0.09, ears="small", leg_r=0.075, tail="thick",
                          tail_len=0.5, tail_r=0.07),
                     [("mandibles", 1.0, {"size": (0.18, 0.28)}), ("back_tentacles", 0.6, {"count": (2, 4),
                                                                                          "size": (0.4, 0.7)}),
                      ("body_eyes", 0.6, {"count": (4, 8)}), ("pustules", 0.3, {"count": (4, 8)})],
                     coat_pool=["flesh_red", "flesh_bruise", "tendril", "void_skin", "biomech_oil"]),
    "wrongfolk": _race("wrongfolk", ("howl", "screech", "grunt", "howl"), (0.9, 1.15),
                       dict(_LEAN, ears="floppy", ear=0.09),
                       [("eye_cluster", 0.6, {"count": (4, 9)}), ("stalk_eyes", 0.4, {"count": (1, 3),
                                                                                    "size": (0.3, 0.5)}),
                        ("ribs", 0.5, {"count": (3, 5)}), ("face_tentacles", 0.4, {"count": (2, 4),
                                                                                  "size": (0.2, 0.35)})],
                       mismatch=1.0),

    # the things they live among
    "lurcher": dict(plan="quadruped", role="grazer", temperament="passive", herd=(2, 6), size=(0.7, 1.3),
                    label="lurcher", voice=("bellow", "grunt", "grunt", "bellow"), coat_pool=FLESH + ["tendril"],
                    bellies=BELLIES, eyes=EYES, mismatch=0.7,
                    spec=dict(length=2.2, shoulder=1.3, chest=(0.5, 0.6), hips=(0.4, 0.45), tuck=0.0, neck=0.5,
                              neck_r=0.22, neck_angle=-0.2, head=0.5, head_r=0.2, snout=0.25, snout_r=0.14,
                              leg_r=0.12, paw=0.15, stance="straight", ears=None, tail="thin", tail_len=0.6,
                              tail_r=0.06, fangs=False, hooves=True),
                    parts=[("pustules", 0.7, {"count": (6, 14)}), ("ribs", 0.5, {"count": (4, 6)}),
                           ("body_eyes", 0.6, {"count": (4, 10)}),
                           ("stalk_eyes", 0.6, {"count": (2, 4), "size": (0.4, 0.7)}),
                           ("face_tentacles", 0.4, {"count": (3, 6), "size": (0.4, 0.7)})]),
    "stalker": dict(plan="quadruped", role="hunter", temperament="aggressive", herd=(1, 2), size=(0.8, 1.3),
                    label="stalker", voice=("hiss", "screech", "hiss", "screech"), coat_pool=BIOMECH + ["void_skin"],
                    bellies=BELLIES, eyes=EYES, mismatch=0.5,
                    spec=dict(length=1.8, shoulder=1.5, chest=(0.22, 0.28), hips=(0.2, 0.22), tuck=0.4, neck=0.6,
                              neck_r=0.1, neck_angle=0.6, head=0.45, head_r=0.12, snout=0.3, snout_r=0.07,
                              leg_r=0.05, paw=0.06, ears=None, tail="thin", tail_len=1.6, tail_r=0.06,
                              tail_lift=-0.1, tail_curl=0.3, fangs=True),
                    parts=[("crown", 0.8, {"size": (0.6, 1.0)}), ("eye_cluster", 0.5, {"count": (3, 6)}),
                           ("odd_limb", 0.8, {"kind": ["scythe", "scythe", "claw"], "size": (0.6, 0.9),
                                              "side": [1, -1]}),
                           ("pipes", 0.6, {"count": (2, 4)}), ("tail_sting", 0.5, {"size": (0.3, 0.5)})]),
    "gnawer": dict(plan="quadruped", role="critter", temperament="skittish", herd=(3, 9), size=(0.8, 1.5),
                   label="gnawer", voice=("squeak", "squeak", "squeak", "screech"), coat_pool=FLESH + ["void_skin"],
                   bellies=BELLIES, eyes=EYES, mismatch=0.8,
                   spec=dict(length=0.35, shoulder=0.16, chest=(0.08, 0.09), hips=(0.09, 0.1), tuck=0.1, neck=0.05,
                             neck_r=0.05, neck_angle=0.3, head=0.1, head_r=0.05, snout=0.05, snout_r=0.03, leg_r=0.02,
                             paw=0.025, ears=None, tail="thin", tail_len=0.3, tail_r=0.012, stance="straight"),
                   parts=[("eye_cluster", 0.8, {"count": (4, 8)}), ("mandibles", 0.6, {"size": (0.04, 0.07)})]),
    "watcher": dict(plan="biped", role="apex", temperament="aggressive", herd=(1, 1), size=(0.7, 1.2),
                    label="watcher", voice=("roar", "screech", "growl", "roar"), coats="horror", bellies=BELLIES,
                    eyes=EYES, mismatch=0.6,
                    spec=dict(length=2.6, hip=2.4, chest=(0.7, 0.8), hips=(0.6, 0.7), pitch=0.35, neck=0.6,
                              neck_r=0.35, neck_angle=0.2, head=0.9, head_r=0.45, snout=0.3, snout_r=0.3, leg_r=0.26,
                              paw=0.35, arm=1.4, arm_r=0.12, tail_len=2.0, tail_r=0.35, tail_lift=-0.1),
                    parts=[("eye_cluster", 1.0, {"count": (12, 22)}), ("body_eyes", 0.7, {"count": (6, 12)}),
                           ("back_tentacles", 0.8, {"count": (3, 6), "size": (1.2, 2.0)}),
                           ("ribs", 0.5, {"count": (4, 6)}),
                           ("odd_limb", 0.6, {"kind": ["tentacles", "claw", "scythe"], "size": (1.0, 1.6),
                                              "side": [1, -1]}),
                           ("pipes", 0.4, {"count": (2, 4)})]),
    "weaver": dict(plan="bug", role="hunter", temperament="aggressive", herd=(1, 3), size=(3.0, 7.0),
                   label="weaver", voice=("hiss", "rattle", "squeak", "hiss"), coats="horror_shells", eyes=EYES,
                   mismatch=0.5,
                   spec=dict(thorax=(0.09, 0.06, 0.09), abdomen=(0.15, 0.13, 0.17), head=0.06, height=0.14,
                             reach=0.4, leg_r=0.013, eyes=8),
                   parts=[("body_eyes", 0.8, {"count": (4, 10)}), ("pustules", 0.5, {"count": (4, 8)}),
                          ("eye_cluster", 0.6, {"count": (5, 9)})]),
    "crawlmaw": dict(plan="crawler", role="hunter", temperament="aggressive", herd=(1, 2), size=(2.5, 5.0),
                     label="crawlmaw", voice=("rattle", "hiss", "squeak", "rattle"), coats="horror_shells",
                     spec=dict(segments=10, seg=0.17, width=0.11, height=0.09, leg=0.13, antennae=0.0, fangs=True,
                               spines=0.03),
                     choose={"segments": [8, 10, 12]},
                     parts=[("eye_cluster", 1.0, {"count": (5, 10)}), ("face_tentacles", 1.0, {"count": (4, 7),
                                                                                              "size": (0.25, 0.4)})]),
    "drifter": dict(plan="flyer", role="flyer", temperament="skittish", herd=(2, 6), size=(0.8, 1.6),
                    label="drifter", voice=("screech", "screech", "squeak", "screech"), coats="horror", eyes=EYES,
                    spec=dict(body=(0.14, 0.12, 0.2), head=0.1, span=1.6, chord=0.45, hover=3.0, wing="bat",
                              ears=0.0, beak=0.0, tail=0.0, fangs=True),
                    parts=[("face_tentacles", 1.0, {"count": (4, 7), "size": (0.5, 0.9)}),
                           ("eye_cluster", 0.8, {"count": (5, 10)})], wings="dark"),
}

SLOTS = [("folk", ["seerfolk", "huskfolk", "mawfolk", "wrongfolk"]),
         ("folk", ["huskfolk", "mawfolk", "wrongfolk", "seerfolk"]),
         ("folk", ["mawfolk", "wrongfolk", "seerfolk", "huskfolk"]),
         ("grazer", ["lurcher"]),
         ("hunter", ["stalker"]),
         ("hunter", ["weaver", "crawlmaw"]),
         ("apex", ["watcher"]),
         ("critter", ["gnawer"]),
         ("flyer", ["drifter"])]

THEME = dict(doc="biomechanical cosmic horror: mismatched bodies, eyes by the dozen, tentacles, ribbed pipes",
             archetypes=list(ARCHETYPES), slots=SLOTS, count=9)
COATS = {"horror": SKINS, "horror_shells": SHELLS}


def mismatch(spec, plan, rng, chance, donors):
    """Swap groups of body fields (MISMATCH) for another archetype's, scaled
    to this body, each with probability `chance`. donors: {archetype: spec}
    of the same plan. Returns {group: donor archetype}."""
    groups = MISMATCH.get(plan)
    if not groups or not donors or chance <= 0:
        return {}
    names = sorted(donors)
    size_key = {"quadruped": "length", "biped": "length", "bug": "head"}[plan]
    took = {}
    for group, fields in groups.items():
        if rng.random() >= chance:
            continue
        donor = names[int(rng.integers(len(names)))]
        d = donors[donor]
        mine, theirs = spec.get(size_key), d.get(size_key)
        k = (mine / theirs) if isinstance(mine, (int, float)) and isinstance(theirs, (int, float)) and theirs else 1.0
        for f in fields:
            if f not in d:
                continue
            v = d[f]
            if isinstance(v, (int, float)) and not isinstance(v, bool) and f not in ANGLES:
                v = round(v * k, 4)
            spec[f] = v
        took[group] = donor
    return took
