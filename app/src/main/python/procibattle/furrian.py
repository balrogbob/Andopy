"""Furrian worlds (a procibattle.alien theme): intelligent four-legged folk,
animal-like people of invented races (hound-like, cat-like, bear-like,
horned, hare-like...) who go about on all fours and rear up, hunched, on
their hind legs to work, carry and fight; and the furred animals they
share their world with.

Each race is a procibattle.beast quadruped with hands on its forepaws,
so it has every clip twice: on all fours (beast.CLIPS) and reared up
(beast.UPRIGHT: idle_up, walk_up, run_up, attack_up, hit_up, die_up, and
rise and drop between the two). A race has a culture and an era
(procibattle.civ: tribal, modern, scifi or space), which dress and arm
each caste. An individual is the race, a caste and a seed:

    from procibattle import alien
    rows = alien.roster("furrian", world=4)          # three races, then wildlife
    folk = rows[0]                                    # the world's main race
    m = alien.build(folk, seed=7, caste="warrior")   # dressed and armed
    clips = alien.clips(m)                            # both stances' clips
    rows = alien.roster("furrian", 4, era="space")    # the same world, spacefaring

This module holds the races and animals; procibattle.alien takes the
archetypes and theme from it, procibattle.civ the culture and gear.
"""

# --------------------------------------------------------------------------- materials

FURS = ["fur_grey", "fur_black", "fur_white", "fur_tawny", "fur_dark", "fur_red", "fur_cream", "fur_brown",
        "fur_sand", "fur_tabby", "fur_spotted", "fur_brindle", "fur_patched"]
FUR_BELLIES = ["fur_cream", "fur_white", "fur_sand", "fur_grey"]
FUR_EYES = ["eye_yellow", "eye_amber", "eye_green", "eye_black"]

# --------------------------------------------------------------------------- archetypes
#
# The same shape as procibattle.alien.ARCHETYPES; "folk" marks a race.

_FOLK = dict(plan="quadruped", role="folk", temperament="territorial", herd=(2, 6), coats="furs", folk=True,
             bellies=FUR_BELLIES, eyes=FUR_EYES, vary=0.1,
             fixed=dict(hands=True, skin="paint_black", feet="claw"))


def _race(label, voice, size, spec, choose=None, **kw):
    return dict(_FOLK, label=label, voice=voice, size=size, spec=spec, choose=choose or {}, **kw)


ARCHETYPES = {
    # the races
    "houndfolk": _race("houndfolk", ("howl", "growl", "grunt", "howl"), (0.95, 1.15),
                       dict(length=1.05, shoulder=0.82, chest=(0.2, 0.25), hips=(0.17, 0.2), tuck=0.25, neck=0.3,
                            neck_r=0.1, neck_angle=0.5, head=0.25, head_r=0.1, snout=0.17, snout_r=0.055,
                            leg_r=0.065, paw=0.075, ear=0.09, tail="bushy", tail_len=0.5, tail_r=0.055),
                       {"ears": ["pointy", "floppy", "pointy"], "fangs": [True, False]}),
    "pridefolk": _race("pridefolk", ("hiss", "roar", "hiss", "growl"), (0.9, 1.1),
                       dict(length=1.1, shoulder=0.78, chest=(0.19, 0.24), hips=(0.17, 0.2), tuck=0.3, neck=0.24,
                            neck_r=0.1, neck_angle=0.45, head=0.22, head_r=0.11, snout=0.08, snout_r=0.06,
                            leg_r=0.065, paw=0.08, ear=0.08, tail="thin", tail_len=0.85, tail_r=0.04,
                            tail_lift=-0.3, tail_curl=0.3),
                       {"ears": ["pointy", "tufted", "round"], "mane": [False, False, True]},
                       coat_pool=["fur_tawny", "fur_spotted", "fur_tabby", "fur_sand", "fur_black", "fur_grey"]),
    "ursafolk": _race("ursafolk", ("roar", "growl", "grunt", "roar"), (1.0, 1.25),
                      dict(length=1.25, shoulder=0.95, chest=(0.3, 0.34), hips=(0.27, 0.3), tuck=0.15, neck=0.24,
                           neck_r=0.15, neck_angle=0.25, head=0.28, head_r=0.14, snout=0.13, snout_r=0.08,
                           leg_r=0.1, paw=0.11, stance="straight", ears="round", ear=0.08, tail="thin",
                           tail_len=0.12, tail_r=0.05),
                      coat_pool=["fur_brown", "fur_dark", "fur_black", "fur_cream", "fur_white", "fur_red"]),
    "hornfolk": _race("hornfolk", ("bellow", "bellow", "grunt", "bellow"), (0.95, 1.2),
                      dict(length=1.15, shoulder=0.9, chest=(0.24, 0.29), hips=(0.22, 0.25), tuck=0.1, neck=0.3,
                           neck_r=0.12, neck_angle=0.35, head=0.3, head_r=0.11, snout=0.17, snout_r=0.075,
                           leg_r=0.075, paw=0.085, stance="straight", ears="small", ear=0.09, tail="thin",
                           tail_len=0.35, tail_r=0.035, horn=0.32, fangs=False),
                      {"horns": ["ram", "straight", "back", "antlers"], "mane": [False, True]},
                      coat_pool=["fur_brown", "fur_white", "fur_patched", "fur_sand", "fur_dark", "fur_grey"]),
    "burrowfolk": _race("burrowfolk", ("squeak", "hiss", "squeak", "squeak"), (0.75, 0.9),
                        dict(length=0.85, shoulder=0.55, chest=(0.18, 0.21), hips=(0.19, 0.22), tuck=0.2,
                             neck=0.12, neck_r=0.1, neck_angle=0.3, head=0.2, head_r=0.1, snout=0.09,
                             snout_r=0.055, leg_r=0.055, paw=0.065, ear=0.12, tail="thin", tail_len=0.55,
                             tail_r=0.03, tail_lift=-0.4, fangs=False),
                        {"ears": ["long", "round", "long"]},
                        coat_pool=["fur_grey", "fur_brown", "fur_sand", "fur_white", "fur_cream", "fur_patched"]),
    "slinkfolk": _race("slinkfolk", ("hiss", "growl", "squeak", "hiss"), (0.85, 1.0),
                       dict(length=1.35, shoulder=0.55, chest=(0.15, 0.17), hips=(0.15, 0.16), tuck=0.1,
                            neck=0.3, neck_r=0.085, neck_angle=0.35, head=0.2, head_r=0.085, snout=0.1,
                            snout_r=0.05, leg_r=0.055, paw=0.07, ears="small", ear=0.06, tail="thick",
                            tail_len=0.6, tail_r=0.07, tail_lift=-0.2, stance="straight"),
                       coat_pool=["fur_brown", "fur_dark", "fur_brindle", "fur_black", "fur_cream", "fur_red"]),
    "vulpfolk": _race("vulpfolk", ("howl", "hiss", "squeak", "howl"), (0.85, 1.0),
                      dict(length=0.95, shoulder=0.7, chest=(0.16, 0.2), hips=(0.15, 0.17), tuck=0.3, neck=0.26,
                           neck_r=0.085, neck_angle=0.5, head=0.22, head_r=0.09, snout=0.17, snout_r=0.045,
                           leg_r=0.055, paw=0.065, ears="pointy", ear=0.13, tail="bushy", tail_len=0.6,
                           tail_r=0.07, tail_lift=-0.25),
                      coat_pool=["fur_red", "fur_tawny", "fur_grey", "fur_white", "fur_black", "fur_sand"]),
    "stagfolk": _race("stagfolk", ("bellow", "honk", "grunt", "bellow"), (0.95, 1.15),
                      dict(length=1.1, shoulder=1.0, chest=(0.2, 0.26), hips=(0.18, 0.22), tuck=0.25, neck=0.4,
                           neck_r=0.09, neck_angle=0.7, head=0.28, head_r=0.09, snout=0.16, snout_r=0.055,
                           leg_r=0.055, paw=0.065, stance="straight", ears="pointy", ear=0.11, tail="thin",
                           tail_len=0.15, tail_r=0.05, horns="antlers", horn=0.45, fangs=False),
                      coat_pool=["fur_tawny", "fur_brown", "fur_sand", "fur_spotted", "fur_grey", "fur_red"]),

    # their world's animals
    "antlerbuck": dict(plan="quadruped", role="grazer", temperament="skittish", herd=(3, 9), size=(0.8, 1.3),
                       label="antlerbuck", voice=("honk", "bellow", "grunt", "bellow"), coats="furs",
                       bellies=FUR_BELLIES, eyes=FUR_EYES, fixed=dict(skin="paint_black", feet="horn"),
                       spec=dict(length=1.4, shoulder=1.15, chest=(0.22, 0.3), hips=(0.2, 0.26), tuck=0.3,
                                 neck=0.55, neck_r=0.09, neck_angle=0.75, head=0.32, head_r=0.09, snout=0.2,
                                 snout_r=0.06, leg_r=0.05, paw=0.06, stance="straight", ears="pointy", ear=0.13,
                                 tail="thin", tail_len=0.15, horns="antlers", horn=0.6, fangs=False,
                                 hooves=True),
                       choose={"horns": ["antlers", "antlers", "straight"]}),
    "woolback": dict(plan="quadruped", role="grazer", temperament="territorial", herd=(2, 7), size=(0.8, 1.3),
                     label="woolback", voice=("bellow", "bellow", "grunt", "bellow"), coats="furs",
                     bellies=FUR_BELLIES, eyes=FUR_EYES, fixed=dict(skin="paint_black", feet="horn"),
                     spec=dict(length=2.2, shoulder=1.6, chest=(0.5, 0.6), hips=(0.4, 0.45), tuck=0.05,
                               neck=0.4, neck_r=0.3, neck_angle=-0.05, head=0.5, head_r=0.2, snout=0.22,
                               snout_r=0.13, leg_r=0.13, paw=0.15, stance="straight", ears="small", ear=0.12,
                               tail="thin", tail_len=0.4, tail_r=0.05, horns="ram", horn=0.45, fangs=False,
                               hooves=True, mane=True),
                     choose={"horns": ["ram", "back", "straight"]},
                     coat_pool=["fur_brown", "fur_dark", "fur_cream", "fur_patched", "fur_grey"]),
    "prowler": dict(plan="quadruped", role="hunter", temperament="aggressive", herd=(1, 2), size=(0.9, 1.4),
                    label="prowler", voice=("growl", "roar", "hiss", "roar"), coats="furs", bellies=FUR_BELLIES,
                    eyes=FUR_EYES, fixed=dict(skin="paint_black", feet="claw"),
                    spec=dict(length=1.5, shoulder=0.85, chest=(0.22, 0.28), hips=(0.2, 0.24), tuck=0.35,
                              neck=0.25, neck_r=0.11, neck_angle=0.3, head=0.26, head_r=0.12, snout=0.1,
                              snout_r=0.07, leg_r=0.075, paw=0.09, ears="tufted", ear=0.08, tail="thin",
                              tail_len=0.95, tail_r=0.05, tail_lift=-0.5, tail_curl=0.35),
                    coat_pool=["fur_spotted", "fur_tabby", "fur_tawny", "fur_black", "fur_sand"]),
    "packhound": dict(plan="quadruped", role="hunter", temperament="aggressive", herd=(3, 7), size=(0.8, 1.2),
                      label="packhound", voice=("howl", "growl", "grunt", "howl"), coats="furs",
                      bellies=FUR_BELLIES, eyes=FUR_EYES, fixed=dict(skin="paint_black", feet="claw"),
                      spec=dict(length=1.15, shoulder=0.8, chest=(0.17, 0.23), hips=(0.15, 0.18), tuck=0.3,
                                neck=0.3, neck_r=0.09, neck_angle=0.5, head=0.25, head_r=0.09, snout=0.2,
                                snout_r=0.05, leg_r=0.055, paw=0.07, ears="pointy", ear=0.08, tail="bushy",
                                tail_len=0.5),
                      coat_pool=["fur_grey", "fur_brindle", "fur_black", "fur_dark", "fur_white", "fur_red"]),
    "burrower": dict(plan="quadruped", role="critter", temperament="skittish", herd=(2, 8), size=(0.8, 1.4),
                     label="burrower", voice=("squeak", "squeak", "squeak", "squeak"), coats="furs",
                     bellies=FUR_BELLIES, eyes=FUR_EYES, fixed=dict(skin="paint_black", feet="claw"),
                     spec=dict(length=0.35, shoulder=0.18, chest=(0.08, 0.09), hips=(0.09, 0.1), tuck=0.1,
                               neck=0.05, neck_r=0.05, neck_angle=0.3, head=0.09, head_r=0.045, snout=0.04,
                               snout_r=0.025, leg_r=0.02, paw=0.025, ear=0.06, tail="thin", tail_len=0.2,
                               tail_r=0.012, fangs=False, stance="straight"),
                     choose={"ears": ["long", "round", "small"]}),
    "duskwing": dict(plan="flyer", role="flyer", temperament="skittish", herd=(3, 10), size=(0.9, 1.6),
                     label="duskwing", voice=("screech", "screech", "squeak", "screech"), coats="furs",
                     eyes=FUR_EYES,
                     spec=dict(body=(0.09, 0.08, 0.15), head=0.07, span=0.9, chord=0.28, hover=2.2, wing="bat",
                               ears=0.07, fangs=True)),
}

SLOTS = [("folk", ["houndfolk", "pridefolk", "ursafolk", "hornfolk", "stagfolk"]),
         ("folk", ["burrowfolk", "slinkfolk", "vulpfolk", "pridefolk", "houndfolk"]),
         ("folk", ["burrowfolk", "slinkfolk", "vulpfolk", "hornfolk", "ursafolk"]),
         ("grazer", ["antlerbuck", "woolback"]),
         ("grazer", ["woolback", "antlerbuck"]),
         ("hunter", ["prowler", "packhound"]),
         ("critter", ["burrower"]),
         ("flyer", ["duskwing"]),
         ("hunter", ["packhound", "prowler"])]

THEME = dict(doc="four-legged folk of animal-like races who rear up to work and fight, and furred animals",
             archetypes=list(ARCHETYPES), slots=SLOTS, count=8)
