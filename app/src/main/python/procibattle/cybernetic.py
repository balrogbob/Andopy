"""Cybernetic worlds (a procibattle.alien theme): flesh and machine.
Living bodies rebuilt with machines: an eye swapped for a glowing optic,
a jaw under a bolted plate, riveted plates over the back, metal vertebrae
with lights in them, chrome struts down the legs, exhaust stacks over the
hips, cables from the skull into the shoulders, a working arm on the
back, a bladed tail, bands of bare synthetic muscle (the cybernetic parts
in alien.PARTS, usable on any theme).

The three folk races are intelligent: like procibattle.furrian's they go
on all fours, rear up to work and fight, and are dressed by
procibattle.civ for their era (tribal, modern, scifi or space). Out in
space they fly "augmented" ships (procibattle.fleet):

    from procibattle import alien
    rows = alien.roster("cybernetic", world=3)       # three races, then the beasts they rebuilt
    m = alien.build(rows[0], 4, caste="warrior")

Their world's plants and rocks are the "cybernetic" kit (wire trees,
antenna masts, scrap heaps, server stacks); its ground is the "cybernetic"
region style: slag, rust and oil.
"""

SKINS = ["cyber_skin", "cyber_skin_dark", "hide_ash", "hide_brown", "scales_slate"]
FURS = ["fur_grey", "fur_black", "fur_dark", "fur_brown", "fur_sand", "fur_patched"]
METALS = ["cyber_plate", "gunmetal", "carbon"]
BELLIES = ["cyber_skin", "belly_pale", "hide_ash", "synth_muscle"]
EYES = ["eye_red", "eye_yellow", "eye_black", "eye_green"]
SHELLS = ["chitin_dark", "cyber_plate", "carbon", "gunmetal", "chitin_blue"]
GLOWS = ["optic", "optic", "energy_blue", "energy_green", "energy_red"]

_FOLK = dict(plan="quadruped", role="folk", temperament="territorial", herd=(2, 6), folk=True, coat_pool=SKINS,
             bellies=BELLIES, eyes=EYES, vary=0.12, fixed=dict(hands=True, skin="maw", feet="claw", mane=False),
             choose={"glow": GLOWS})


def _race(label, voice, size, spec, parts, **kw):
    return dict(_FOLK, label=label, voice=voice, size=size, spec=spec, parts=parts, **kw)


_LEAN = dict(length=1.05, shoulder=0.8, chest=(0.19, 0.23), hips=(0.16, 0.19), tuck=0.3, neck=0.3, neck_r=0.09,
             neck_angle=0.45, head=0.25, head_r=0.1, snout=0.14, snout_r=0.06, leg_r=0.06, paw=0.07, ear=0.07,
             ears="pointy", tail="thin", tail_len=0.6, tail_r=0.045, fangs=False)

ARCHETYPES = {
    # the races
    "graftfolk": _race("graftfolk", ("growl", "howl", "squeak", "growl"), (0.95, 1.15), dict(_LEAN),
                       [("cyber_eye", 1.0, {"side": [1, -1]}), ("jaw_plate", 0.6, {}),
                        ("back_arm", 0.5, {"size": (0.4, 0.6), "side": [1, -1]}), ("cables", 0.7, {"count": (1, 2)}),
                        ("muscle_graft", 0.3, {"count": (1, 2)})],
                       coat_pool=FURS),
    "chromefolk": _race("chromefolk", ("rattle", "growl", "rattle", "hiss"), (1.0, 1.2),
                        dict(_LEAN, length=1.15, chest=(0.22, 0.27), ears="small", snout=0.16, tail_len=0.8),
                        [("plating", 1.0, {"count": (3, 5)}), ("spine_rail", 0.8, {"count": (5, 8)}),
                         ("cyber_eye", 0.8, {"side": [1, -1]}), ("antenna_array", 0.6, {"count": (1, 3)}),
                         ("leg_braces", 0.7, {"which": ["all", "front"]})],
                        coat_pool=["cyber_skin_dark", "hide_ash", "scales_slate", "fur_black"]),
    "wirefolk": _race("wirefolk", ("hiss", "squeak", "squeak", "screech"), (0.85, 1.05),
                      dict(_LEAN, length=0.95, chest=(0.17, 0.2), hips=(0.14, 0.17), neck=0.36, ear=0.09,
                           ears="floppy", tail_len=0.9, tail_r=0.035),
                      [("cables", 1.0, {"count": (2, 4)}), ("antenna_array", 0.9, {"count": (2, 4),
                                                                                  "size": (0.2, 0.35)}),
                       ("vents", 0.6, {"count": (1, 2)}), ("muscle_graft", 0.5, {"count": (1, 2)}),
                       ("cyber_eye", 0.5, {"side": [1, -1]})],
                      coat_pool=["cyber_skin", "cyber_skin_dark", "fur_grey", "fur_sand"]),

    # the beasts they rebuilt
    "plodder": dict(plan="quadruped", role="grazer", temperament="passive", herd=(2, 6), size=(0.8, 1.3),
                    label="plodder", voice=("bellow", "grunt", "grunt", "bellow"), coat_pool=SKINS + FURS[:3],
                    bellies=BELLIES, eyes=EYES, choose={"glow": GLOWS},
                    spec=dict(length=2.2, shoulder=1.3, chest=(0.5, 0.6), hips=(0.42, 0.46), tuck=0.0, neck=0.45,
                              neck_r=0.22, neck_angle=-0.15, head=0.5, head_r=0.2, snout=0.25, snout_r=0.14,
                              leg_r=0.12, paw=0.15, stance="straight", ears="floppy", ear=0.12, tail="thin",
                              tail_len=0.6, tail_r=0.06, fangs=False, hooves=True),
                    parts=[("plating", 0.9, {"count": (3, 5)}), ("vents", 0.7, {"count": (2, 4)}),
                           ("leg_braces", 0.8, {"which": ["all"]}), ("cyber_eye", 0.4, {"side": [1, -1]})]),
    "ripper": dict(plan="quadruped", role="hunter", temperament="aggressive", herd=(2, 4), size=(0.8, 1.2),
                   label="ripper", voice=("growl", "growl", "hiss", "howl"), coat_pool=FURS + ["cyber_skin_dark"],
                   bellies=BELLIES, eyes=EYES, choose={"glow": GLOWS},
                   spec=dict(length=1.5, shoulder=0.9, chest=(0.24, 0.28), hips=(0.18, 0.2), tuck=0.4, neck=0.35,
                             neck_r=0.11, neck_angle=0.35, head=0.36, head_r=0.12, snout=0.2, snout_r=0.07,
                             leg_r=0.06, paw=0.08, ears="pointy", ear=0.1, tail="thin", tail_len=0.8, tail_r=0.05,
                             fangs=True),
                   parts=[("cyber_eye", 1.0, {"side": [1, -1]}), ("jaw_plate", 0.8, {}),
                          ("spine_rail", 0.7, {"count": (5, 8)}), ("tail_blade", 0.7, {"size": (0.3, 0.5)}),
                          ("leg_braces", 0.4, {"which": ["front"]})]),
    "skitter": dict(plan="quadruped", role="critter", temperament="skittish", herd=(3, 9), size=(0.8, 1.4),
                    label="skitter", voice=("squeak", "squeak", "squeak", "screech"), coat_pool=FURS + SKINS,
                    bellies=BELLIES, eyes=EYES, choose={"glow": GLOWS},
                    spec=dict(length=0.35, shoulder=0.16, chest=(0.08, 0.09), hips=(0.09, 0.1), tuck=0.1,
                              neck=0.05, neck_r=0.05, neck_angle=0.3, head=0.1, head_r=0.05, snout=0.05,
                              snout_r=0.03, leg_r=0.02, paw=0.025, ears="round", ear=0.04, tail="thin",
                              tail_len=0.3, tail_r=0.012, stance="straight"),
                    parts=[("antenna_array", 0.9, {"count": (1, 2), "size": (0.06, 0.1)}),
                           ("cyber_eye", 0.8, {"size": (0.015, 0.02), "side": [1, -1]})]),
    "warframe": dict(plan="biped", role="apex", temperament="aggressive", herd=(1, 1), size=(0.7, 1.1),
                     label="warframe", voice=("roar", "growl", "growl", "roar"), coats="cybernetic", bellies=BELLIES,
                     eyes=EYES, choose={"glow": GLOWS},
                     spec=dict(length=2.6, hip=2.4, chest=(0.75, 0.85), hips=(0.6, 0.7), pitch=0.3, neck=0.5,
                               neck_r=0.35, neck_angle=0.2, head=0.85, head_r=0.4, snout=0.35, snout_r=0.3,
                               leg_r=0.27, paw=0.35, arm=1.3, arm_r=0.14, tail_len=2.0, tail_r=0.35, tail_lift=-0.1),
                     parts=[("plating", 1.0, {"count": (4, 6)}), ("back_arm", 0.9, {"size": (1.4, 2.0), "side": [1]}),
                            ("back_arm", 0.6, {"size": (1.4, 2.0), "side": [-1]}), ("vents", 0.8, {"count": (2, 4)}),
                            ("cyber_eye", 1.0, {"size": (0.12, 0.18), "side": [1, -1]}),
                            ("jaw_plate", 0.6, {}), ("tail_blade", 0.6, {"size": (0.8, 1.2)}),
                            ("leg_braces", 0.8, {"which": ["all"]})]),
    "drillmite": dict(plan="bug", role="hunter", temperament="aggressive", herd=(1, 3), size=(3.0, 6.0),
                      label="drillmite", voice=("buzz", "rattle", "squeak", "buzz"), coats="cybernetic_shells",
                      shell_pool=SHELLS, eyes=EYES, choose={"glow": GLOWS},
                      spec=dict(thorax=(0.09, 0.06, 0.09), abdomen=(0.14, 0.11, 0.16), head=0.06, height=0.12,
                                reach=0.35, leg_r=0.014, eyes=2),
                      parts=[("plating", 0.8, {"count": (2, 3)}), ("spine_rail", 0.6, {"count": (3, 5)}),
                             ("cyber_eye", 0.8, {"size": (0.02, 0.03), "side": [1, -1]}),
                             ("antenna_array", 0.5, {"count": (2, 2), "size": (0.08, 0.12)})]),
    "dronewing": dict(plan="flyer", role="flyer", temperament="skittish", herd=(2, 6), size=(0.8, 1.4),
                      label="dronewing", voice=("buzz", "screech", "squeak", "screech"), coats="cybernetic",
                      eyes=EYES, choose={"glow": GLOWS},
                      spec=dict(body=(0.12, 0.1, 0.2), head=0.09, span=1.4, chord=0.4, hover=3.0, wing="bat",
                                ears=0.0, beak=0.12, tail=0.2, fangs=False),
                      parts=[("cyber_eye", 1.0, {"size": (0.03, 0.04), "side": [1, -1]}),
                             ("antenna_array", 0.6, {"count": (1, 2), "size": (0.1, 0.15)})], wings="dark"),
}

SLOTS = [("folk", ["graftfolk", "chromefolk", "wirefolk"]),
         ("folk", ["chromefolk", "wirefolk", "graftfolk"]),
         ("folk", ["wirefolk", "graftfolk", "chromefolk"]),
         ("grazer", ["plodder"]),
         ("hunter", ["ripper"]),
         ("hunter", ["drillmite"]),
         ("apex", ["warframe"]),
         ("critter", ["skitter"]),
         ("flyer", ["dronewing"])]

THEME = dict(doc="flesh and machine: optics, plates, cables, braced legs and working arms grafted onto living bodies",
             archetypes=list(ARCHETYPES), slots=SLOTS, count=9)
COATS = {"cybernetic": SKINS + FURS[:2] + ["cyber_plate"], "cybernetic_shells": SHELLS}
