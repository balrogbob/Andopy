"""Robotic worlds (a procibattle.alien theme): machines all the way through.
Nothing here was ever flesh. Bodies are painted panels (white, yellow, red,
blue, black) over dark servo joints; heads are boxes with a screen for a
face or a lit visor slit; a chassis over the back, caps on every joint, a
glowing power core, a sensor dish, aerials, exhaust stacks (the robotic
and cybernetic parts in alien.PARTS, usable on any theme). Each species has
one light colour, sp["glow"].

The three folk races are intelligent machines: like procibattle.furrian's
folk they go on all fours, rear up to work and fight, and are dressed by
procibattle.civ for their era (tribal, modern, scifi or space). Out in
space they fly "lattice" ships (procibattle.fleet):

    from procibattle import alien
    rows = alien.roster("robotic", world=3)      # three races, then the machines that run wild
    m = alien.build(rows[0], 4, caste="warrior")

Their world's growths and wreckage are the "robotic" kit (solar trees,
conduit stalks, beacons, crystal arrays; factory shells, data spires,
wrecked walkers); its ground is the "robotic" region style: plated ground,
gravel and salt flats.
"""

PANELS = ["robo_white", "robo_yellow", "robo_red", "robo_blue", "robo_black"]
METALS = ["cyber_plate", "gunmetal", "chrome"]
BELLIES = ["servo", "robo_black", "gunmetal", "carbon"]
EYES = ["optic", "screen", "visor", "eye_glow"]
GLOWS = ["optic", "energy_blue", "energy_green", "energy_violet", "eye_glow"]

_FOLK = dict(plan="quadruped", role="folk", temperament="territorial", herd=(2, 6), folk=True, coat_pool=PANELS,
             bellies=BELLIES, eyes=EYES, vary=0.1,
             fixed=dict(hands=True, skin="servo", mouth="servo", feet="claw", mane=False),
             choose={"glow": GLOWS})


def _race(label, voice, size, spec, parts, **kw):
    return dict(_FOLK, label=label, voice=voice, size=size, spec=spec, parts=parts, **kw)


_FRAME = dict(length=1.05, shoulder=0.85, chest=(0.2, 0.24), hips=(0.17, 0.2), tuck=0.15, neck=0.28, neck_r=0.08,
              neck_angle=0.4, head=0.24, head_r=0.1, snout=0.08, snout_r=0.07, leg_r=0.06, paw=0.08, ears=None,
              tail="thin", tail_len=0.45, tail_r=0.04, fangs=False)

ARCHETYPES = {
    # the races
    "boltfolk": _race("boltfolk", ("rattle", "buzz", "squeak", "rattle"), (0.95, 1.15), dict(_FRAME),
                      [("head_box", 1.0, {"face": ["screen", "screen", "visor"]}), ("chassis", 0.9, {}),
                       ("joint_caps", 0.8, {}), ("antenna_array", 0.5, {"count": (1, 2)})]),
    "sparkfolk": _race("sparkfolk", ("buzz", "squeak", "buzz", "screech"), (0.85, 1.05),
                       dict(_FRAME, length=0.95, chest=(0.17, 0.2), hips=(0.15, 0.17), neck=0.34, leg_r=0.05,
                            tail_len=0.8, tail_r=0.03),
                       [("head_box", 1.0, {"face": ["visor", "visor", "screen"]}), ("power_core", 1.0, {}),
                        ("antenna_array", 0.8, {"count": (2, 4), "size": (0.2, 0.35)}),
                        ("spine_rail", 0.5, {"count": (4, 7)}), ("joint_caps", 0.5, {})]),
    "framefolk": _race("framefolk", ("rattle", "growl", "rattle", "roar"), (1.05, 1.3),
                       dict(_FRAME, length=1.2, chest=(0.25, 0.3), hips=(0.2, 0.23), leg_r=0.075, paw=0.1,
                            tail_len=0.3),
                       [("head_box", 1.0, {"face": ["screen", "visor"]}), ("chassis", 1.0, {"size": (1.0, 1.15)}),
                        ("back_arm", 0.7, {"size": (0.45, 0.65), "side": [1, -1]}), ("sensor_dish", 0.6, {}),
                        ("joint_caps", 1.0, {}), ("leg_braces", 0.5, {"which": ["all"]})]),

    # the machines that run wild
    "hauler": dict(plan="quadruped", role="grazer", temperament="passive", herd=(2, 6), size=(0.8, 1.3),
                   label="hauler", voice=("rattle", "rattle", "buzz", "rattle"), coat_pool=PANELS, bellies=BELLIES,
                   eyes=EYES, choose={"glow": GLOWS}, fixed=dict(skin="servo", mouth="servo"),
                   spec=dict(length=2.2, shoulder=1.2, chest=(0.5, 0.6), hips=(0.45, 0.5), tuck=0.0, neck=0.3,
                             neck_r=0.22, neck_angle=-0.1, head=0.45, head_r=0.2, snout=0.1, snout_r=0.18, leg_r=0.13,
                             paw=0.18, stance="straight", ears=None, tail="thin", tail_len=0.3, tail_r=0.06,
                             fangs=False, hooves=True),
                   parts=[("chassis", 1.0, {"size": (1.0, 1.1)}), ("head_box", 1.0, {"face": ["visor"]}),
                          ("vents", 0.7, {"count": (2, 4)}), ("joint_caps", 0.8, {}),
                          ("sensor_dish", 0.4, {})]),
    "hunterbot": dict(plan="quadruped", role="hunter", temperament="aggressive", herd=(2, 4), size=(0.8, 1.2),
                      label="hunterbot", voice=("buzz", "screech", "rattle", "screech"),
                      coat_pool=["robo_black", "robo_red", "gunmetal"], bellies=BELLIES, eyes=EYES,
                      choose={"glow": GLOWS}, fixed=dict(skin="servo", mouth="servo"),
                      spec=dict(length=1.5, shoulder=0.85, chest=(0.22, 0.26), hips=(0.17, 0.19), tuck=0.4,
                                neck=0.35, neck_r=0.1, neck_angle=0.35, head=0.34, head_r=0.11, snout=0.18,
                                snout_r=0.07, leg_r=0.055, paw=0.08, ears=None, tail="thin", tail_len=0.9,
                                tail_r=0.04, fangs=True),
                      parts=[("cyber_eye", 1.0, {"side": [1, -1]}), ("jaw_plate", 1.0, {}),
                             ("spine_rail", 0.9, {"count": (6, 9)}), ("tail_blade", 0.8, {"size": (0.35, 0.5)}),
                             ("joint_caps", 1.0, {})]),
    "mite": dict(plan="quadruped", role="critter", temperament="skittish", herd=(3, 9), size=(0.8, 1.4),
                 label="mite", voice=("squeak", "buzz", "squeak", "buzz"), coat_pool=PANELS, bellies=BELLIES,
                 eyes=EYES, choose={"glow": GLOWS}, fixed=dict(skin="servo", mouth="servo"),
                 spec=dict(length=0.35, shoulder=0.15, chest=(0.09, 0.09), hips=(0.09, 0.1), tuck=0.0, neck=0.04,
                           neck_r=0.05, neck_angle=0.2, head=0.1, head_r=0.05, snout=0.03, snout_r=0.04, leg_r=0.02,
                           paw=0.03, ears=None, tail="thin", tail_len=0.15, tail_r=0.012, stance="straight"),
                 parts=[("head_box", 1.0, {"face": ["visor", "screen"]}),
                        ("antenna_array", 0.9, {"count": (1, 2), "size": (0.06, 0.1)})]),
    "titan": dict(plan="biped", role="apex", temperament="aggressive", herd=(1, 1), size=(0.7, 1.1),
                  label="titan", voice=("roar", "rattle", "rattle", "roar"), coats="robotic", bellies=BELLIES,
                  eyes=EYES, choose={"glow": GLOWS}, fixed=dict(skin="servo", mouth="servo"),
                  spec=dict(length=2.4, hip=2.4, chest=(0.8, 0.9), hips=(0.65, 0.7), pitch=0.15, neck=0.4,
                            neck_r=0.35, neck_angle=0.1, head=0.7, head_r=0.4, snout=0.2, snout_r=0.35, leg_r=0.3,
                            paw=0.4, arm=1.4, arm_r=0.16, tail_len=1.0, tail_r=0.3, tail_lift=0.0),
                  parts=[("head_box", 1.0, {"face": ["visor", "screen"]}), ("chassis", 1.0, {}),
                         ("power_core", 0.9, {"size": (0.8, 1.2)}), ("back_arm", 0.8, {"size": (1.4, 2.0),
                                                                                          "side": [1]}),
                         ("back_arm", 0.8, {"size": (1.4, 2.0), "side": [-1]}), ("vents", 0.6, {"count": (2, 2)}),
                         ("joint_caps", 1.0, {})]),
    "crawlbot": dict(plan="bug", role="hunter", temperament="aggressive", herd=(1, 3), size=(3.0, 6.0),
                     label="crawlbot", voice=("rattle", "buzz", "squeak", "rattle"), coats="robotic",
                     shell_pool=PANELS, eyes=EYES, choose={"glow": GLOWS},
                     spec=dict(thorax=(0.09, 0.06, 0.09), abdomen=(0.12, 0.09, 0.14), head=0.06, height=0.12,
                               reach=0.38, leg_r=0.014, eyes=2),
                     parts=[("chassis", 0.8, {}), ("joint_caps", 1.0, {}), ("power_core", 0.6, {}),
                            ("cyber_eye", 0.8, {"size": (0.02, 0.03), "side": [1, -1]})]),
    "drone": dict(plan="flyer", role="flyer", temperament="skittish", herd=(2, 6), size=(0.8, 1.4),
                  label="drone", voice=("buzz", "buzz", "squeak", "buzz"), coats="robotic", eyes=EYES,
                  choose={"glow": GLOWS},
                  spec=dict(body=(0.12, 0.1, 0.2), head=0.09, span=1.2, chord=0.35, hover=3.0, wing="bat",
                            ears=0.0, beak=0.0, tail=0.1, fangs=False),
                  parts=[("cyber_eye", 1.0, {"size": (0.03, 0.04), "side": [1, -1]}),
                         ("antenna_array", 0.7, {"count": (1, 2), "size": (0.1, 0.15)})], wings="metal"),
}

SLOTS = [("folk", ["boltfolk", "sparkfolk", "framefolk"]),
         ("folk", ["sparkfolk", "framefolk", "boltfolk"]),
         ("folk", ["framefolk", "boltfolk", "sparkfolk"]),
         ("grazer", ["hauler"]),
         ("hunter", ["hunterbot"]),
         ("hunter", ["crawlbot"]),
         ("apex", ["titan"]),
         ("critter", ["mite"]),
         ("flyer", ["drone"])]

THEME = dict(doc="machines all the way through: painted panels, screen faces, servo joints, power cores",
             archetypes=list(ARCHETYPES), slots=SLOTS, count=9)
COATS = {"robotic": PANELS + METALS}
