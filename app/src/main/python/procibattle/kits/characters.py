"""Characters: dressed, armed figures in four settings (fantasy, modern,
western, cyber), people of every age in everyday clothes (everyday, children,
elders), heroes and villains with powers (heroes), farm workers (farm), divers
and the crew of an underwater base (undersea) and a plain mannequin, in the
"folk" atlas.

Every archetype is built by procibattle.figure in one of three styles
(realistic, stylized, chibi) and five body shapes. The seed picks the
details (colours, hair, beards, which weapon or hat); parameters fix them.
Items come from the items kit and hang on the figure's sockets, which stay
free for more (recipes can hang anything on hand_l, back, hip_r ...).
Clips: idle, walk, run, attack, hit and die, plus wave, cast or work where
the archetype suits it; with moves=True also swim, tread, swim_under, dive,
ladder_up, ladder_down, ladder_idle, climb_wall, rope, hang, shimmy and
mantle (figure.MOVE_CLIPS; the moving ones carry their "speed" in m/s).

`age` makes anybody but the mannequin a toddler, a child, a teen or an elder.
Those under age never carry a weapon, whatever `armed` says, and have no
fighting clips (figure.clips_for).
"""

from .. import assembly as asm
from .. import atlas, figure
from ..registry import Param, register
from . import houses as H
from . import items

LAYOUT = "folk"

_SKIN_TONES = list(atlas.SKINS)
_NATURAL_HAIR = ["hair_black", "hair_brown", "hair_auburn", "hair_blonde", "hair_red", "hair_grey"]
_EVERYDAY = ["cloth_red", "cloth_blue", "cloth_green", "cloth_white", "cloth_grey", "cloth_yellow", "cloth_teal",
             "cloth_navy", "cloth_maroon", "cloth_orange", "plaid", "knit"]
_EARTHY = ["cloth_brown", "cloth_tan", "linen", "cloth_olive", "cloth_grey", "suede"]
_DARK = ["cloth_black", "leather_dark", "cloth_grey", "cloth_navy"]

_ATHLETE = dict(top=["cloth_red", "cloth_blue", "cloth_yellow", "cloth_white"], sleeves=["none", "short"],
                bottom=["cloth_black", "cloth_navy"], legs="shorts", shoes=["cloth_white", "plastic_grey"],
                hats=["cap", None], hair=["short", "ponytail", "buzz", "bun"], bodies=["slender", "broad"])

_PHONE = ("items/everyday", ["phone"])
_LONG_HAIR = ["long", "wavy", "bob", "bun", "ponytail", "braids", "curly", "afro", "cornrows"]
_ANY_HAIR = ["short", "swept", "curly", "afro", "wavy", "long", "bob", "bun", "ponytail", "braids", "dreads",
             "cornrows",
             "undercut", "fringe", "buzz", "balding", "bald"]
_SOCIAL = ["wave", "talk", "sit_talk", "cheer", "clap", "dance", "point", "shrug", "think"]
_CASUAL = dict(top=["cloth_white", "cloth_grey", "cloth_navy", "cloth_mint", "cloth_pink", "jersey_navy", "jersey_red",
                    "cloth_yellow", "plaid", "cloth_olive"], sleeves=["short", "long"],
               bottom=["denim", "denim_light", "denim_black", "cloth_tan", "cloth_black"],
               legs=["long", "long", "long", "knee"],
               shoes=["cloth_white", "cloth_red", "cloth_navy", "cloth_black"], sole="cloth_white", hair=_ANY_HAIR,
               beard=0.2, eyewear=["glasses", "round_glasses", None, None, None, None], clips=_SOCIAL)
_SMART = dict(top=["cloth_white", "cloth_blue", "cloth_check", "cloth_lilac", "cloth_mint"], sleeves="long",
              bottom=["cloth_tan", "cloth_navy", "cloth_grey", "cloth_black"], shoes=["leather_tan", "leather_dark"],
              hair=_ANY_HAIR, beard=0.2, eyewear=["glasses", "round_glasses", None, None, None],
              clips=["wave", "talk", "sit_talk", "clap", "point", "shrug", "think", "sit"])
_WINTER = dict(top=["knit", "fleece", "cloth_maroon"], bottom=["denim", "cloth_black", "denim_black"],
               shoes=["leather_tan", "leather_dark"], boots=0.5, gloves=["knit", "cloth_black", "cloth_red"],
               hats=["bobble_hat", "beanie", "earmuffs", None], hair=_ANY_HAIR,
               tools={"hand_r": ("items/everyday", ["coffee_cup"])}, clips=["wave", "talk", "clap"])
_PLAY = dict(top=["cloth_white", "cloth_yellow", "cloth_mint", "cloth_pink", "cloth_teal"], sleeves=["short", "long"],
             bottom=["denim", "denim_light", "cloth_red", "cloth_navy", "cloth_green"], legs=["shorts", "knee", "long"],
             shoes=["cloth_white", "cloth_red", "cloth_blue"], sole=["cloth_white", "cloth_yellow"],
             socks=("cloth_white", 0.35), eyewear=["glasses", None, None, None, None],
             hair=["short", "fringe", "curly", "afro", "pigtails", "braids", "bob", "ponytail", "cornrows", "spiky",
                   "wavy"],
             clips=["throw", "kick", "dance", "point", "clap"])
_ELDER = dict(top=["cloth_white", "cloth_check", "plaid", "cloth_blue", "cloth_lilac"],
              bottom=["cloth_grey", "cloth_brown",
                                                                                          "cloth_tan", "cloth_navy"],
              shoes=["leather_tan", "leather_dark"], hair=["short", "balding", "bun", "curly", "bob", "bald", "swept",
                                                           "afro"],
              beard=0.3, eyewear=["glasses", "round_glasses", None], clips=["talk", "sit_talk", "wave", "clap",
                                                                            "think", "sit"])
_SUIT = dict(top="@0", bottom="@0", hair=["short", "swept", "wavy", "long", "bob", "ponytail", "afro", "braids",
                                          "dreads",
                                          "undercut", "curly"], beard=0.1, bodies=["average", "broad", "slender"],
             schemes=[("hero_blue", "hero_gold", "hero_white", "emblem_sunrise"), ("hero_teal", "hero_orange",
                                                                                   "hero_white", "emblem_wave"),
                      ("hero_green", "hero_white", "hero_gold", "emblem_leaf"), ("hero_purple", "hero_silver",
                                                                                 "hero_teal", "emblem_orbit"),
                      ("hero_white", "hero_red", "hero_silver", "emblem_flame"), ("hero_orange", "hero_black",
                                                                                  "hero_white", "emblem_comet"),
                      ("hero_black", "hero_teal", "hero_silver", "emblem_peak"), ("hero_red", "hero_white",
                                                                                  "hero_silver", "emblem_comet"),
                      ("hero_gold", "hero_purple", "hero_white", "emblem_orbit"), ("hero_silver", "hero_blue",
                                                                                   "hero_orange", "emblem_flame")])
_VILLAIN = dict(_SUIT, schemes=[("hero_purple", "hero_black", "hero_silver", "emblem_hive"),
                                ("hero_black", "hero_orange", "gunmetal", "emblem_flame"),
                                ("hero_silver", "hero_purple", "hero_black", "emblem_orbit"),
                                ("hero_teal", "hero_black", "hero_gold", "emblem_hive"),
                                ("hero_black", "hero_red", "hero_silver", "emblem_peak")])

# An archetype: Look fields (a list means "pick one"), plus
#   extras [(piece, material or list, chance)], hats [headwear or None],
#   tools {socket: (asset, [variants])} always carried, arms {...} carried when armed,
#   hair [styles], beard (chance), beards [kinds], bodies [shapes], clips [extra clip names],
#   ages [the ages it comes in], schemes [(main, second, trim, emblem)] for "@0" "@1" "@2", chair [wheelchairs],
#   held {side: hold}, match (trousers like the top), suits (jacket and lapels like the trousers)
_DIVE = dict(top=["cloth_navy", "cloth_teal", "cloth_orange", "rubber"], sleeves="long", bottom="rubber",
             shoes="rubber", boots=0.4, gloves="rubber", hair=["short", "buzz"], beard=0.0, hats=["dive_hood"],
             eyewear=["dive_mask"],
             clips=["swim_under", "swim", "tread", "point"])
_CREW = dict(top=["cloth_teal", "cloth_navy", "cloth_orange"], bottom=None, match=True, shoes="rubber", boots=0.3,
             extras=[("belt", "polymer", 1.0), ("collar", "cloth_white", 0.7), ("lanyard", "cloth_yellow", 0.4)],
             clips=["talk", "phone", "carry", "wave"])

ARCHETYPES = {
    "fantasy": {
        "knight": dict(top=["plate", "plate_dark"], bottom="chainmail", shoes="plate", boots=1.0,
                       gloves="plate_dark", extras=[("tabard", ["crest_red", "crest_blue"], 0.8),
                                                    ("pauldrons", "plate", 1.0), ("belt", "leather_dark", 1.0)],
                       hats=["great_helm", "nasal_helm", None],
                       arms={"hand_r": ("items/melee", ["sword", "longsword", "mace"]),
                             "arm_l": ("items/shield", ["heater", "kite"])},
                       bodies=["average", "broad", "heavy"]),
        "guard": dict(top="chainmail", bottom=["cloth_brown", "cloth_grey"], shoes="leather_dark", boots=0.7,
                      extras=[("tabard", ["cloth_red", "cloth_blue", "cloth_green"], 1.0),
                              ("belt", "leather_dark", 1.0)],
                      hats=["nasal_helm", "nasal_helm", None],
                      arms={"hand_r": ("items/melee", ["spear", "halberd"]),
                            "arm_l": ("items/shield", ["round", "heater"])}),
        "archer": dict(top=["cloth_green", "leather", "cloth_brown"], bottom=_EARTHY, shoes="leather",
                       boots=0.65, gloves="leather", extras=[("belt", "leather_dark", 1.0),
                                                             ("bracers", "leather_dark", 0.7)],
                       hats=["hood", None], tools={"back": ("items/gear", ["quiver"])},
                       arms={"hand_l": ("items/ranged", ["shortbow", "longbow"])}, bodies=["average", "slender"]),
        "mage": dict(top=["cloth_purple", "cloth_blue", "cloth_red", "cloth_black"], skirt="robe",
                     extras=[("sash", ["trim_gold", "trim_silver"], 0.7), ("collar", "trim_gold", 0.3)],
                     hats=["wizard_hat", "wizard_hat", "hood", None], beard=0.6, hair=["long", "short", "bald"],
                     arms={"hand_r": ("items/magic", ["staff", "gnarled_staff", "crystal_staff"])},
                     tools={"hip_l": ("items/gear", ["pouch"])}, clips=["cast"]),
        "rogue": dict(top=["leather_dark", "cloth_black"], bottom=_DARK, shoes="leather_dark", boots=0.6,
                      gloves="leather_dark", extras=[("cape", ["cloth_black", "cloth_grey", "cloth_maroon"], 0.7),
                                                     ("belt", "leather_dark", 1.0)],
                      hats=["hood", "hood", None], tools={"hip_r": ("items/gear", ["pouch"])},
                      arms={"hand_r": ("items/melee", ["dagger"]), "hand_l": ("items/melee", ["dagger"])},
                      bodies=["slender", "average"]),
        "cleric": dict(top=["cloth_white", "linen"], skirt="robe", extras=[("tabard", ["crest_red", "crest_blue"], 0.8),
                                                                           ("belt", "rope", 1.0)],
                       hats=["circlet", None], arms={"hand_r": ("items/melee", ["mace", "warhammer"]),
                                                     "hand_l": ("items/magic", ["tome"])}, clips=["cast"]),
        "barbarian": dict(top="fur", sleeves="none", bottom=["leather", "fur", "cloth_brown"], shoes="fur", boots=0.5,
                          extras=[("belt", "leather_dark", 1.0), ("bracers", "leather", 0.8)],
                          hats=["horned_helm", None, None], beard=0.7, hair=["long", "ponytail", "mohawk", "bald"],
                          arms={"hand_r": ("items/melee", ["battleaxe", "greatsword", "axe", "club"])},
                          bodies=["broad", "heavy"]),
        "peasant": dict(top=["linen", "cloth_brown", "cloth_tan"], sleeves=["long", "elbow"], bottom=_EARTHY,
                        shoes="leather", extras=[("belt", "rope", 0.7), ("apron", "linen", 0.3)],
                        hats=["straw_hat", None], beard=0.4,
                        tools={"hand_r": ("items/tool", ["pitchfork", "shovel", "broom"])},
                        clips=["work", "hoe", "plant", "carry"]),
        "merchant": dict(top=["cloth_maroon", "cloth_green", "cloth_navy"], bottom=_EARTHY, shoes="leather",
                         extras=[("coat", ["cloth_maroon", "cloth_purple", "suede"], 0.7), ("belt", "leather", 1.0)],
                         hats=["hood", None], beard=0.4, bodies=["average", "heavy", "curvy"],
                         tools={"hip_r": ("items/gear", ["pouch"]), "back": ("items/gear", ["backpack"]),
                                "hand_l": ("items/treasure", ["coin_stack", "goblet"])}, clips=["wave"]),
        "blacksmith": dict(top="linen", sleeves="none", bottom=["leather", "cloth_brown"], shoes="leather_dark",
                           gloves="leather_dark", extras=[("apron", "leather_dark", 1.0)], beard=0.6,
                           hair=["short", "buzz", "bald"], bodies=["broad", "heavy"],
                           tools={"hand_r": ("items/tool", ["smith_hammer", "hammer"]),
                                  "hand_l": ("items/tool", ["tongs"])}, clips=["work", "hammer", "carry"]),
        # the trades of procibattle.work
        "miner": dict(top=["linen", "cloth_brown", "cloth_grey"], sleeves=["elbow", "none"], bottom=_EARTHY,
                      shoes="leather_dark", boots=0.7, gloves="leather", extras=[("belt", "leather_dark", 1.0)],
                      hats=["hood", None], beard=0.6, hair=["short", "buzz", "bald"], bodies=["broad", "heavy"],
                      tools={"hand_r": ("items/tool", ["pickaxe"]), "hip_r": ("items/gear", ["satchel", "pouch"])},
                      clips=["work", "mine", "carry", "push"]),
        "farmer": dict(top=["linen", "cloth_tan", "plaid"], sleeves=["elbow", "long"], bottom=_EARTHY,
                       shoes="leather", extras=[("belt", "rope", 0.8), ("apron", "linen", 0.3)],
                       hats=["straw_hat", "straw_hat", None], beard=0.4,
                       tools={"hand_r": ("items/tool", ["hoe", "sickle", "watering_can"])},
                       clips=["work", "hoe", "plant", "water", "carry"]),
        "herder": dict(top=["cloth_green", "cloth_brown", "knit"], bottom=_EARTHY, shoes="leather", boots=0.5,
                       extras=[("scarf", ["cloth_red", "cloth_green"], 0.4), ("belt", "leather", 0.8)],
                       hats=["straw_hat", "hood", None], beard=0.4,
                       tools={"hand_r": ("items/tool", ["shears", "milk_pail", "pitchfork"])},
                       clips=["work", "milk", "shear", "carry"]),
        "apothecary": dict(top=["cloth_green", "cloth_teal", "cloth_brown"], skirt="robe",
                           extras=[("apron", "linen", 0.8), ("belt", "leather", 1.0)], hats=["hood", None],
                           beard=0.3, hair=["long", "bun", "short"],
                           tools={"hand_r": ("items/tool", ["mortar", "herb_knife"]),
                                  "hip_l": ("items/gear", ["pouch"])}, clips=["grind", "stir", "plant"]),
        "bard": dict(top=["cloth_green", "cloth_maroon", "cloth_blue", "cloth_purple"], bottom=_EARTHY, shoes="leather",
                     boots=0.5, extras=[("cape", ["cloth_red", "cloth_green", "cloth_maroon"], 0.6),
                                        ("belt", "leather_dark", 1.0)], hats=["hood", None, None],
                     tools={"front": ("instruments/held", ["lute"])}, clips=["strum", "shake", "wave"]),
        "healer": dict(top=["cloth_white", "linen"], skirt="robe",
                       extras=[("sash", ["cloth_red", "medic_cross"], 0.6), ("belt", "rope", 1.0)],
                       hats=["hood", None], hair=["long", "bun", "short"],
                       tools={"hand_r": ("items/tool", ["healer_bag"])}, clips=["tend", "stir", "wave"]),
    },
    "modern": {
        "civilian": dict(top=_EVERYDAY, sleeves=["short", "long"], bottom=["denim", "cloth_black", "cloth_tan"],
                         legs=["long", "long", "shorts"], shoes=["plastic_grey", "leather_dark", "cloth_white"],
                         skirt=[None, None, "skirt"], skirt_mat=["denim", "cloth_black", "plaid"],
                         hats=["cap", "beanie", None, None], tools={"hand_r": ("items/consumable", ["bottle", "book"])},
                         clips=["wave"]),
        "worker": dict(top=["cloth_orange", "cloth_white", "plaid"], bottom="denim", shoes="leather", boots=0.35,
                       gloves="leather", extras=[("vest", "hi_vis", 1.0)], hats=["hard_hat"],
                       tools={"hand_r": ("items/tool", ["wrench", "hammer", "shovel", "pickaxe"])},
                       clips=["work", "carry", "push"]),
        "police": dict(top="cloth_navy", bottom="cloth_navy", shoes="leather_dark",
                       extras=[("badge", "badge", 1.0), ("belt", "leather_dark", 1.0)], hats=["police_cap", None],
                       tools={"hip_r": ("items/gear", ["holster"])},
                       arms={"hand_r": ("items/melee", ["baton"])}),
        "medic": dict(top=["cloth_teal", "cloth_white"], bottom=["cloth_teal", "cloth_white"],
                      shoes=["cloth_white", "plastic_grey"], extras=[("badge", "medic_cross", 1.0)],
                      tools={"hand_r": ("items/consumable", ["medkit"])}, clips=["tend"]),
        "chef": dict(top="cloth_white", bottom=["pinstripe", "cloth_black", "plaid"], shoes="cloth_black",
                     extras=[("apron", "cloth_white", 1.0), ("scarf", "cloth_red", 0.4)], hats=["chef_hat"],
                     tools={"hand_r": ("items/tool", ["frying_pan"])}, bodies=["average", "heavy"], clips=["work"]),
        "office": dict(top="cloth_white", bottom=["cloth_grey", "cloth_black", "cloth_navy", "pinstripe"],
                       shoes="leather_dark", extras=[("tie", ["cloth_red", "cloth_navy", "cloth_black"], 0.8),
                                                     ("coat", ["cloth_grey", "cloth_black", "cloth_navy"], 0.4)],
                       skirt=[None, "skirt"], skirt_mat=["cloth_grey", "cloth_black"],
                       tools={"hand_l": ("items/magic", ["tome"])}, clips=["wave"]),
        "guitarist": dict(top=["cloth_black", "denim", "cloth_grey", "plaid"], sleeves=["short", "none", "long"],
                          bottom=["denim", "cloth_black"], shoes=["leather_dark", "cloth_white"], hats=[None, "beanie"],
                          hair=["long", "short", "ponytail"],
                          tools={"front": ("instruments/held", ["guitar", "electric_guitar", "bass_guitar"])},
                          clips=["strum"]),
        "drummer": dict(top=["cloth_black", "cloth_white", "cloth_red"], sleeves=["none", "short"],
                        bottom=["denim", "cloth_black"], shoes="cloth_white",
                        tools={"hand_r": ("instruments/held", ["drumstick"]),
                               "hand_l": ("instruments/held", ["drumstick"])}, clips=["drum"]),
        "marching_drummer": dict(top=["cloth_red", "cloth_navy", "cloth_white"], sleeves="long",
                                 bottom=["cloth_black", "cloth_navy", "cloth_white"], shoes="leather_dark",
                                 extras=[("belt", "cloth_white", 1.0)], hats=["police_cap", None],
                                 tools={"front": ("instruments/held", ["marching_drum"]),
                                        "hand_r": ("instruments/held", ["drumstick"]),
                                        "hand_l": ("instruments/held", ["drumstick"])}, clips=["march_drum"]),
        "accordionist": dict(top=["cloth_white", "plaid", "knit"], bottom=["cloth_black", "cloth_brown"],
                             shoes="leather_dark", extras=[("vest", ["cloth_black", "cloth_red"], 0.7)],
                             hats=["cap", None], tools={"front": ("instruments/held", ["accordion"])},
                             clips=["squeeze"]),
        "horn_player": dict(top=["cloth_white", "cloth_navy", "cloth_black"], bottom=["cloth_black", "cloth_navy"],
                            shoes="leather_dark", extras=[("tie", ["cloth_black", "cloth_red"], 0.6)],
                            tools={"hand_r": ("instruments/held", ["trumpet"])}, clips=["horn"]),
        "pianist": dict(top="cloth_white", bottom="cloth_black", shoes="leather_dark",
                        extras=[("coat", "cloth_black", 0.7), ("tie", ["cloth_black", "cloth_red"], 0.6)],
                        skirt=[None, "skirt"], skirt_mat=["cloth_black"], clips=["keys_seated", "keys"]),
        "athlete": dict(_ATHLETE, clips=["kick", "throw", "shoot", "dribble", "lift", "board"]),
        "batter": dict(_ATHLETE, sleeves=["short", "long"], legs=["knee", "long"], hats=["cap"],
                       tools={"hand_r": ("sportsgear/held", ["bat"])}, clips=["bat_swing", "throw"]),
        "tennis_player": dict(_ATHLETE, top=["cloth_white", "cloth_yellow", "cloth_teal"], hats=["cap", None],
                              tools={"hand_r": ("sportsgear/held", ["racket"])}, clips=["forehand", "throw"]),
        "hockey_player": dict(_ATHLETE, sleeves=["long"], legs="long", gloves="leather_dark", hats=[None],
                              tools={"hand_r": ("sportsgear/held", ["hockey_stick"])}, clips=["slapshot"]),
        "golfer": dict(top=["cloth_white", "cloth_teal", "cloth_yellow", "cloth_red", "cloth_navy"], sleeves=["short"],
                       bottom=["cloth_tan", "cloth_grey", "cloth_navy", "cloth_white"], legs=["long", "long", "knee"],
                       shoes="leather", extras=[("belt", "leather_dark", 1.0), ("vest", ["knit", "cloth_navy"], 0.3)],
                       hats=["cap", "cap", None], tools={"hand_r": ("golf/gear", ["iron"])},
                       clips=["golf_address", "golf_swing", "golf_putt"]),
        "footballer": dict(_ATHLETE, hats=[None], clips=["kick", "throw", "dribble"]),
        "hooper": dict(_ATHLETE, sleeves=["none"], hats=[None], bodies=["slender"], clips=["dribble", "shoot"]),
        "skater": dict(_ATHLETE, top=["cloth_grey", "cloth_black", "cloth_teal", "denim"], sleeves=["short", "long"],
                       legs=["long", "knee"], bottom=["denim", "cloth_black"], hats=["beanie", "cap", None],
                       clips=["board"]),
        "lifter": dict(_ATHLETE, sleeves=["none"], bodies=["broad", "heavy"], hair=["buzz", "bald", "short"],
                       clips=["lift"]),
        "soldier": dict(top="camo_cloth", bottom="camo_cloth", shoes="leather_dark", boots=0.45, gloves="leather_dark",
                        extras=[("belt", "canvas", 1.0), ("vest", "canvas", 0.5), ("knee_pads", "rubber", 0.5)],
                        hats=["cap", "beanie"], tools={"back": ("items/gear", ["backpack", "bedroll"])},
                        arms={"hand_r": ("items/ranged", ["rifle", "smg", "shotgun"])},
                        hair=["buzz", "short", "bald"]),
    },
    "western": {
        "cowboy": dict(top=["plaid", "denim", "cloth_red"], bottom="denim", shoes="leather", boots=0.55,
                       extras=[("scarf", ["cloth_red", "cloth_blue"], 0.7), ("belt", "leather", 1.0)],
                       hats=["cowboy_hat"], tools={"hip_r": ("items/gear", ["holster"])},
                       arms={"hand_r": ("items/ranged", ["revolver"])}, beard=0.3),
        "sheriff": dict(top=["cloth_tan", "cloth_white"], bottom=["cloth_brown", "denim"], shoes="leather",
                        boots=0.55, extras=[("vest", "leather_dark", 1.0), ("badge", "star_badge", 1.0),
                                            ("belt", "leather_dark", 1.0)],
                        hats=["cowboy_hat"], beard=0.5, tools={"hip_r": ("items/gear", ["holster"])},
                        arms={"hand_r": ("items/ranged", ["revolver", "rifle"])}),
        "outlaw": dict(top=["cloth_black", "cloth_maroon"], bottom=["cloth_black", "denim"], shoes="leather_dark",
                       boots=0.55, extras=[("coat", ["leather_dark", "suede"], 0.8), ("scarf", "cloth_black", 0.8)],
                       hats=["cowboy_hat"], beard=0.6,
                       arms={"hand_r": ("items/ranged", ["revolver", "shotgun"])}),
        "rancher": dict(top=["plaid", "denim", "linen"], bottom="denim", shoes="leather", boots=0.5,
                        gloves="leather", hats=["cowboy_hat", "straw_hat"], beard=0.4,
                        tools={"hand_r": ("items/tool", ["pitchfork", "shovel"])},
                        clips=["work", "milk", "shear"]),
        "prospector": dict(top=["plaid", "linen"], bottom=["denim", "cloth_brown"], shoes="leather", boots=0.5,
                           extras=[("belt", "rope", 1.0)], hats=["straw_hat", "cowboy_hat"], beard=0.9,
                           hair=["short", "bald", "long"], tools={"hand_r": ("items/tool", ["pickaxe"]),
                                                                 "back": ("items/gear", ["bedroll"])},
                           clips=["work", "mine"]),
        "townsfolk": dict(top=["cloth_white", "cloth_blue", "cloth_maroon", "plaid"], bottom=["cloth_brown", "cloth_black"],
                          shoes="leather_dark", skirt=[None, "robe"], skirt_mat=["cloth_blue", "cloth_maroon",
                                                                                 "cloth_green", "plaid"],
                          extras=[("vest", ["cloth_black", "suede"], 0.4), ("apron", "cloth_white", 0.2)],
                          hats=["top_hat", "straw_hat", None], clips=["wave"]),
    },
    "cyber": {
        "netrunner": dict(top=["tech_suit", "cloth_black"], bottom=["tech_suit", "cloth_black"], shoes="rubber",
                          hats=["headset", "visor", "goggles"], hair_colours=["hair_blue", "hair_pink", "hair_black"],
                          hair=["short", "bob", "spiky", "ponytail"], tools={"hand_l": ("items/treasure", ["data_chip"])},
                          arms={"hand_r": ("items/ranged", ["smart_pistol"])}, clips=["cast"]),
        "street_samurai": dict(top="tech_suit", bottom=["cloth_black", "tech_suit"], shoes="rubber", boots=0.4,
                               extras=[("coat", ["leather_dark", "cloth_black", "leather_red"], 0.8)],
                               hats=["visor", None], hair=["ponytail", "bun", "short", "long"],
                               arms={"hand_r": ("items/melee", ["katana", "energy_blade"])}),
        "corpo": dict(top=["cloth_black", "cloth_grey", "cloth_white"], bottom=["pinstripe", "cloth_black"],
                      shoes="leather_dark", extras=[("tie", ["cloth_black", "neon_cyan", "cloth_red"], 0.7),
                                                    ("coat", ["cloth_black", "cloth_grey"], 0.5)],
                      hats=["visor", None, None], arms={"hand_r": ("items/ranged", ["smart_pistol", "pistol"])}),
        "punk": dict(top=["leather_dark", "leather_red", "cloth_black"], sleeves=["none", "short"],
                     bottom=["denim", "plaid", "camo_cloth"], shoes="leather_dark", boots=0.6,
                     extras=[("shoulder_pads", ["polymer", "rust"], 0.6), ("knee_pads", "polymer", 0.4),
                             ("collar", "chrome", 0.3)],
                     hats=["goggles", None], hair=["mohawk", "spiky", "buzz"],
                     hair_colours=["hair_pink", "hair_blue", "hair_red", "hair_blonde"],
                     arms={"hand_r": ("items/melee", ["baton", "club"])}),
        "medtech": dict(top=["cloth_white", "cloth_teal"], bottom=["tech_suit", "cloth_teal"], shoes="rubber",
                        gloves="rubber", extras=[("backplate", "polymer", 0.6), ("badge", "medic_cross", 1.0)],
                        hats=["visor", "headset", None], tools={"hand_r": ("items/consumable", ["stim", "medkit"])}),
        "enforcer": dict(top=["plate_dark", "polymer"], bottom="tech_suit", shoes="rubber", boots=0.7,
                         gloves="polymer", extras=[("backplate", "plate_dark", 1.0), ("shoulder_pads", "polymer", 1.0),
                                                   ("knee_pads", "polymer", 1.0), ("bracers", "plate_dark", 0.6)],
                         hats=["visor"], hair=["buzz", "bald"], bodies=["broad", "heavy"],
                         arms={"hand_r": ("items/ranged", ["rifle", "smg"])}),
    },
    "everyday": {
        "tshirt": dict(_CASUAL, sleeves=["short"], hats=["cap", None, None, None], chat=True),
        "hoodie": dict(_CASUAL, extras=[("hoodie", ["cloth_grey", "cloth_navy", "cloth_maroon", "cloth_teal",
                                                    "cloth_lilac",
                                                    "cloth_green", "cloth_black"], 1.0)],
                       hats=["beanie", "cap", None, None], tools={"hand_r": _PHONE}, clips=_SOCIAL + ["phone", "read"]),
        "denim_jacket": dict(_CASUAL, top=["cloth_white", "jersey_navy", "cloth_grey", "cloth_pink"],
                             bottom=["denim_black", "cloth_tan", "cloth_black"],
                             extras=[("jacket", ["denim", "denim_light", "denim_black"], 1.0)]),
        "leather_jacket": dict(_CASUAL, top=["cloth_white", "cloth_grey", "cloth_black"],
                               bottom=["denim_black", "denim"],
                               shoes="leather_dark", sole=None, boots=0.35, eyewear=["sunglasses", None],
                               extras=[("jacket", ["leather_dark", "leather_tan"], 1.0), ("lapels", "leather_dark",
                                                                                          1.0)],
                               hair=["swept", "undercut", "wavy", "short", "braids"]),
        "smart_casual": dict(_SMART, extras=[("jacket", ["cloth_navy", "cloth_grey", "suede", "cloth_teal"], 0.7),
                                             ("belt", "leather_dark", 1.0), ("watch", "leather_dark", 0.6)]),
        "suit": dict(_SMART, top=["cloth_white", "cloth_blue", "cloth_lilac"], bottom=["cloth_navy"],
                     extras=[("jacket", "cloth_navy", 1.0), ("lapels", "cloth_navy", 1.0),
                             ("tie", ["cloth_red", "cloth_teal", "cloth_maroon"], 0.7)], suits=True,
                     tools={"hand_l": ("items/everyday", ["briefcase"])}),
        "blouse_and_skirt": dict(_SMART, top=["cloth_white", "cloth_pink", "polka", "floral", "cloth_mint"],
                                 bottom=["cloth_navy", "cloth_grey", "cloth_maroon", "cloth_tan"], legs="shorts",
                                 skirt=["skirt", "long_skirt"], beard=0.0, hair=_LONG_HAIR,
                                 extras=[("belt", "leather_dark", 0.6), ("necklace", ["gold", "silver"], 0.5)],
                                 tools={"hand_l": ("items/everyday", ["handbag"])}),
        "summer_dress": dict(top=["floral", "polka", "cloth_yellow", "cloth_mint", "cloth_check", "cloth_pink"],
                             sleeves=["none", "short"], bottom=None, legs="shorts", skirt="dress", shoes=None,
                             sandals=["leather_tan", "cloth_white"], beard=0.0, hair=_LONG_HAIR,
                             hats=["sun_hat", None, None], eyewear=["sunglasses", None, None],
                             extras=[("belt", ["leather_tan", "cloth_white"], 0.5)], clips=_SOCIAL),
        "beach": dict(top=["cloth_white", "cloth_mint", "cloth_yellow", "jersey_red"], sleeves=["short", "none"],
                      bottom=["floral", "cloth_teal", "cloth_orange", "polka"], legs="shorts", shoes=None,
                      sandals="leather_tan", hats=["sun_hat", "bucket_hat", None], eyewear=["sunglasses", None],
                      tools={"hand_r": ("items/everyday", ["ice_cream", "ball", "tote_bag"])}, clips=_SOCIAL),
        "evening_dress": dict(top=["sequins", "cloth_maroon", "cloth_black", "cloth_teal"], sleeves=["none", "long"],
                              bottom=None, legs="shorts", skirt="gown", shoes="cloth_black", beard=0.0,
                              hair=["bun", "wavy", "bob", "curly", "long"],
                              extras=[("necklace", ["gold", "silver"], 1.0)], clips=_SOCIAL),
        "dinner_jacket": dict(top="cloth_white", bottom="cloth_black", shoes="leather_dark",
                              extras=[("jacket", "cloth_black", 1.0), ("lapels", "denim_black", 1.0),
                                      ("tie", "cloth_black", 1.0)], hair=["short", "swept", "curly", "bald",
                                                                          "cornrows"],
                              clips=_SOCIAL),
        "winter_coat": dict(_WINTER, extras=[("coat", ["cloth_maroon", "cloth_grey", "cloth_navy", "cloth_tan",
                                                       "cloth_black"],
                                              1.0), ("scarf", ["cloth_red", "knit", "cloth_yellow", "plaid"], 0.9)]),
        "puffer_jacket": dict(_WINTER, extras=[("puffer", ["puffer", "cloth_teal", "cloth_navy", "cloth_yellow",
                                                           "cloth_black"], 1.0), ("scarf", "knit", 0.3)]),
        "raincoat": dict(top="oilskin", bottom=["denim", "cloth_navy"], shoes=["cloth_red", "cloth_green",
                                                                               "cloth_navy"],
                         boots=0.7, extras=[("coat", "oilskin", 1.0)], hats=["rain_hood"],
                         tools={"hand_r": ("items/everyday", ["umbrella"])}),
        "cardigan": dict(_SMART, top=["cloth_white", "cloth_check", "polka", "cloth_mint"],
                         extras=[("jacket", ["knit", "cloth_maroon", "fleece", "cloth_olive"], 1.0)],
                         eyewear=["glasses", "round_glasses", None],
                         tools={"hand_r": ("items/everyday", ["coffee_cup"])}),
        "dungarees": dict(_CASUAL, top=["jersey_red", "jersey_navy", "cloth_white", "cloth_yellow"],
                          bottom=["denim", "denim_light", "denim_black"], extras=[("dungarees", None, 1.0)],
                          hats=["bucket_hat", None, None]),
        "tracksuit": dict(top=["cloth_navy", "cloth_red", "cloth_black", "cloth_teal"],
                          bottom=["cloth_black", "cloth_navy"],
                          shoes="cloth_white", sole="cloth_white", extras=[("collar", "cloth_white", 1.0)],
                          hats=["headphones", None, "cap"], clips=["dance", "clap"]),
        "gym": dict(top=["cloth_teal", "cloth_pink", "cloth_black", "cloth_orange"], sleeves=["none", "short"],
                    bottom=["cloth_black", "cloth_grey", "cloth_navy"], legs=["long", "shorts", "knee"],
                    shoes="cloth_white",
                    sole=["cloth_pink", "cloth_orange", "cloth_mint"], socks=("cloth_white", 0.25),
                    extras=[("watch", "polymer", 0.8)], hair=["ponytail", "buzz", "short", "cornrows", "bun"],
                    bodies=["average", "slender", "broad"], clips=["lift", "cheer"]),
        "pyjamas": dict(top=["cloth_check", "cloth_lilac", "jersey_navy", "plaid"], bottom=None, match=True,
                        shoes="fleece",
                        hair=["short", "long", "curly", "braids", "spiky"],
                        tools={"hand_r": ("items/everyday", ["coffee_cup", "teddy"])}, clips=_SOCIAL),
        "festival": dict(top=["cloth_orange", "floral", "cloth_lilac", "jersey_red"], sleeves=["short", "none"],
                         bottom=["denim_light", "cloth_olive", "cloth_maroon"], legs=["shorts", "long", "knee"],
                         shoes=["cloth_green", "leather_dark"], boots=0.65, hats=["bucket_hat", "sun_hat", None],
                         eyewear=["sunglasses", "round_glasses"], hair=["dreads", "braids", "wavy", "afro", "curly"],
                         extras=[("necklace", ["cloth_teal", "cloth_yellow"], 0.7)], clips=_SOCIAL),
        "hiker": dict(top=["cloth_red", "plaid", "cloth_teal"], sleeves=["elbow", "long"],
                      bottom=["cloth_tan", "cloth_olive"],
                      legs=["long", "knee"], shoes="leather_tan", boots=0.3, socks=("knit", 0.45),
                      extras=[("vest", ["cloth_olive", "cloth_navy", "fleece"], 0.6)], hats=["bucket_hat", "cap", None],
                      tools={"back": ("items/gear", ["backpack"])}, clips=["point", "wave", "read"]),
        "cyclist": dict(top=["cloth_yellow", "cloth_red", "cloth_teal", "cloth_orange"], sleeves=["short", "long"],
                        bottom="cloth_black", legs=["shorts", "long"], shoes="cloth_white", gloves="polymer",
                        socks=("cloth_black", 0.3), hats=["bike_helmet"], eyewear=["sunglasses", None],
                        bodies=["average", "slender"], clips=["wave"]),
        "shopper": dict(_CASUAL, extras=[("jacket", ["cloth_tan", "cloth_teal", "cloth_pink", "cloth_grey"], 0.7)],
                        tools={"hand_r": ("items/everyday", ["shopping_bag"]),
                               "hand_l": ("items/everyday", ["shopping_bag", "tote_bag"])}),
        "commuter": dict(_SMART, extras=[("coat", ["cloth_grey", "cloth_navy", "cloth_tan"], 0.7),
                                         ("lanyard", "cloth_blue", 0.6)],
                         hats=["headphones", None, None],
                         tools={"hand_r": ("items/everyday", ["phone", "coffee_cup"]),
                                "hand_l": ("items/everyday", ["briefcase", "folded_umbrella"])},
                         clips=["read", "phone", "sit"]),
        "student": dict(_CASUAL, extras=[("hoodie", ["cloth_grey", "cloth_maroon", "cloth_mint"], 0.6)],
                        eyewear=["glasses", "round_glasses", None], tools={"back": ("items/everyday", ["school_bag"]),
                                                                           "hand_l": ("items/consumable", ["book"])},
                        ages=["teen", "adult"], clips=["read", "think"]),
        "teacher": dict(_SMART, extras=[("jacket", ["knit", "suede", "cloth_navy"], 0.7), ("lanyard", "cloth_red",
                                                                                           0.8)],
                        eyewear=["glasses", "round_glasses", None], tools={"hand_l": ("items/everyday", ["clipboard"])},
                        clips=["talk", "point", "think", "clap"]),
        "barista": dict(_CASUAL, top=["cloth_black", "cloth_white", "cloth_check"], sleeves=["elbow", "short"],
                        extras=[("apron", ["cloth_brown", "cloth_green", "denim_black"], 1.0)],
                        tools={"hand_r": ("items/everyday", ["coffee_cup"])}, clips=["wave", "talk"]),
        "courier": dict(top=["cloth_orange", "cloth_teal", "cloth_yellow"], sleeves="short", bottom="cloth_navy",
                        legs=["shorts", "long"], shoes="cloth_black", sole="cloth_white", socks=("cloth_white", 0.4),
                        hats=["cap"], tools={"back": ("items/gear", ["backpack"]),
                                             "hand_l": ("items/everyday", ["clipboard"])}, clips=["wave", "carry"]),
        "reporter": dict(_SMART, extras=[("jacket", ["cloth_maroon", "cloth_teal", "cloth_navy"], 1.0),
                                         ("lapels", "cloth_grey", 0.4), ("lanyard", "cloth_white", 1.0)],
                         tools={"hand_r": ("items/everyday", ["microphone", "camera"])}, clips=["talk", "point"]),
        "singer": dict(_CASUAL, top=["sequins", "cloth_black", "cloth_white"], bottom=["leather_dark", "denim_black"],
                       tools={"hand_r": ("items/everyday", ["microphone"])}, clips=["dance", "cheer", "talk"]),
        "headscarf": dict(top=["cloth_teal", "cloth_lilac", "cloth_white", "cloth_tan", "cloth_navy"], sleeves="long",
                          bottom=["cloth_black", "cloth_navy", "cloth_tan"], skirt=["long_skirt", "gown", None],
                          shoes="leather_dark", hats=["headscarf"], beard=0.0, eyewear=["glasses", None, None],
                          tools={"hand_l": ("items/everyday", ["handbag", "tote_bag"])}, clips=_SOCIAL),
        "turban": dict(_SMART, hats=["turban"], beard=1.0, beards=["beard"], hair=["buzz"],
                       extras=[("jacket", ["cloth_navy", "cloth_grey", "cloth_tan"], 0.7)]),
        "wheelchair": dict(_CASUAL, extras=[("hoodie", ["cloth_grey", "cloth_teal", "cloth_maroon"], 0.4)],
                           gloves=[None, "polymer"],
                           chair=["wheelchair", "sports_wheelchair"], clips=_SOCIAL),
        "wheelchair_athlete": dict(_ATHLETE, sleeves=["none", "short"], legs="long", gloves="polymer", hats=[None],
                                   chair=["sports_wheelchair"], clips=["throw", "cheer", "clap"]),
        "prosthetic_leg": dict(_ATHLETE, prosthetics=[("leg_l",), ("leg_r",), ("leg_l", "leg_r")],
                                     sole="cloth_white", socks=("cloth_white", 0.2), clips=["cheer"]),
        "prosthetic_arm": dict(_CASUAL, sleeves=["short", "none"], prosthetics=[("arm_l",), ("arm_r",)]),
        "white_cane": dict(_SMART, eyewear=["sunglasses"], tools={"hand_r": ("items/mobility", ["white_cane"])}),
    },
    "children": {
        "toddler": dict(top=["jersey_red", "jersey_navy", "cloth_mint", "cloth_yellow"], sleeves=["short", "long"],
                        bottom=["denim_light", "cloth_red", "cloth_teal"], extras=[("dungarees", None, 0.6)],
                        shoes=["cloth_white", "cloth_red"], hair=["short", "curly", "pigtails", "fringe"],
                        ages=["toddler"],
                        tools={"hand_r": ("items/everyday", ["teddy", "balloon", "toy_windmill"])}),
        "schoolchild": dict(top="cloth_white", bottom=["cloth_grey", "cloth_navy"], legs=["shorts", "long"],
                            skirt=[None, "skirt"], skirt_mat=["cloth_grey", "plaid", "cloth_navy"],
                            shoes="leather_dark",
                            socks=("cloth_grey", 0.65), extras=[("jacket", ["cloth_navy", "cloth_green",
                                                                            "cloth_maroon"], 0.8),
                                                                ("tie", ["cloth_red", "cloth_yellow"], 0.6)],
                            eyewear=["glasses", None, None, None], tools={"back": ("items/everyday", ["school_bag"])},
                            clips=["point", "clap"]),
        "playground": dict(_PLAY, emblem=["print_rocket", "print_flower", "print_dino", "print_rainbow"]),
        "stripes": dict(_PLAY, top=["jersey_red", "jersey_navy"], hats=["cap", "bucket_hat", None, "hair_bow"]),
        "dungarees": dict(_PLAY, extras=[("dungarees", None, 1.0)], legs=["long", "knee"],
                          bottom=["denim", "denim_light"]),
        "hoodie": dict(_PLAY, extras=[("hoodie", ["cloth_red", "cloth_teal", "cloth_yellow", "cloth_lilac"], 1.0)],
                       legs="long"),
        "summer_dress": dict(top=["floral", "polka", "cloth_yellow", "cloth_check"], sleeves=["short", "none"],
                             bottom=None,
                             skirt="dress", legs="shorts", shoes=None, sandals=["cloth_red", "leather_tan"],
                             hair=["pigtails", "braids", "wavy", "bob", "curly"], hats=["sun_hat", "hair_bow", None],
                             tools={"hand_r": ("items/everyday", ["ice_cream", "bouquet", "balloon"])},
                             clips=["dance"]),
        "raincoat": dict(top="oilskin", bottom=["denim", "cloth_navy"], shoes=["cloth_red", "cloth_blue",
                                                                               "cloth_green"],
                         boots=0.75, extras=[("coat", "oilskin", 1.0)], hats=["rain_hood"],
                         tools={"hand_r": ("items/everyday", ["umbrella"])}),
        "snow_day": dict(_WINTER, extras=[("puffer", ["puffer", "cloth_teal", "cloth_yellow", "cloth_lilac"], 1.0),
                                          ("scarf", ["cloth_red", "cloth_yellow", "cloth_pink"], 0.8)],
                         hats=["bobble_hat"], tools={}),
        "footballer": dict(top=["cloth_red", "cloth_blue", "jersey_red", "cloth_yellow"], sleeves="short",
                           bottom=["cloth_white", "cloth_black"], legs="shorts", shoes="cloth_black",
                           socks=("cloth_white", 0.75), clips=["kick", "throw"]),
        "party": dict(top=["cloth_pink", "cloth_mint", "cloth_lilac", "polka"], sleeves="short",
                      bottom=["cloth_navy", "cloth_tan"],
                      skirt=[None, "dress"], legs="knee", shoes="leather_dark", hats=["party_hat"],
                      tools={"hand_r": ("items/everyday", ["gift", "balloon"])}, clips=["dance", "clap"]),
        "dress_up": dict(top=["hero_blue", "hero_green", "hero_orange", "hero_purple"],
                         bottom=["cloth_grey", "denim_light"],
                         shoes=["cloth_red", "cloth_yellow"], boots=0.6, mask=[("domino", "hero_red"),
                                                                               ("domino", "hero_black"), None],
                         extras=[("cape", ["cloth_yellow", "cloth_teal", "cloth_orange"], 1.0)],
                         emblem=["print_rocket", "print_rainbow", "emblem_comet", "emblem_sunrise"], clips=["dance"]),
        "pyjamas": dict(top=["jersey_navy", "cloth_mint", "cloth_check", "polka"], bottom=None, match=True,
                        shoes="fleece",
                        tools={"hand_r": ("items/everyday", ["teddy"])}),
        "wheelchair": dict(_PLAY, chair=["wheelchair", "sports_wheelchair"], legs=["long", "knee"],
                           clips=["clap", "throw"]),
        "village": dict(top=["linen", "cloth_tan", "cloth_green"], sleeves=["long", "elbow"],
                        bottom=["cloth_brown", "cloth_olive"],
                        legs=["knee", "long"], skirt=[None, "dress"], shoes=["leather", None],
                        extras=[("belt", "rope", 0.7), ("vest", ["suede", "cloth_brown"], 0.4)],
                        hats=["straw_hat", None, None],
                        hair=["short", "braids", "fringe", "curly", "ponytail"]),
        "frontier": dict(top=["plaid", "cloth_check", "linen"], bottom=["denim", "cloth_brown"], legs=["knee", "long"],
                         skirt=[None, "dress"], shoes="leather", extras=[("dungarees", None, 0.4)],
                         hats=["straw_hat", None], hair=["short", "braids", "fringe"]),
        "neon_city": dict(top=["tech_suit", "cloth_teal", "cloth_black"], bottom=["cloth_black", "denim_black"],
                          shoes="rubber", sole="neon_cyan", extras=[("hoodie", ["cloth_lilac", "cloth_orange",
                                                                                "cloth_grey"], 0.6)],
                          hats=["headphones", None], eyewear=["goggles", None, None],
                          hair_colours=["hair_blue", "hair_pink", "hair_black", "hair_brown"]),
        "teenager": dict(_CASUAL, extras=[("hoodie", ["cloth_black", "cloth_grey", "cloth_teal"], 0.5)], ages=["teen"],
                         hats=["headphones", "beanie", None], tools={"hand_r": _PHONE},
                         clips=["read", "phone", "shrug", "board"]),
    },
    "elders": {
        "cardigan": dict(_ELDER, extras=[("jacket", ["knit", "fleece", "cloth_maroon", "cloth_olive"], 1.0)]),
        "walking_stick": dict(_ELDER, extras=[("vest", ["suede", "knit"], 0.5),
                                              ("jacket", ["cloth_brown", "cloth_grey"], 0.6)],
                              hats=["flat_cap", None], tools={"hand_r": ("items/mobility", ["walking_stick"])}),
        "walking_frame": dict(_ELDER, extras=[("jacket", ["knit", "cloth_lilac"], 0.8)], held={"l": "walker"},
                              tools={"hand_r": ("items/mobility", ["walking_frame"])}, clips=["shrug"]),
        "overcoat": dict(_ELDER, extras=[("coat", ["cloth_tan", "cloth_grey", "cloth_navy"], 1.0),
                                         ("scarf", ["plaid", "knit"], 0.8)],
                         hats=["flat_cap", "bobble_hat", None],
                         tools={"hand_l": ("items/everyday", ["folded_umbrella", "tote_bag"])}),
        "housecoat": dict(_ELDER, top=["floral", "cloth_lilac", "polka"], bottom=None, skirt="dress", legs="shorts",
                          shoes="fleece", beard=0.0, hair=["curly", "bun", "bob"],
                          extras=[("apron", ["cloth_check", "cloth_white"], 0.6)],
                          tools={"hand_r": ("items/everyday", ["coffee_cup"])}),
        "best_suit": dict(_ELDER, top="cloth_white", bottom=["cloth_grey", "cloth_navy", "cloth_brown"], suits=True,
                          extras=[("jacket", "cloth_grey", 1.0), ("lapels", "cloth_grey", 1.0),
                                  ("tie", ["cloth_maroon", "cloth_teal"], 0.9)]),
        "gardener": dict(_ELDER, bottom=["denim", "cloth_olive"], shoes="cloth_green", boots=0.7, gloves="cloth_tan",
                         extras=[("apron", ["canvas", "cloth_green"], 0.7)], hats=["straw_hat", "sun_hat"],
                         tools={"hand_r": ("items/tool", ["watering_can", "hoe"])}, clips=["water", "plant", "hoe"]),
        "angler": dict(_ELDER, extras=[("vest", ["cloth_olive", "cloth_tan"], 1.0)], hats=["bucket_hat"], boots=0.8,
                       shoes="rubber",
                       tools={"hand_r": ("items/tool", ["fishing_rod"])}),
        "active": dict(top=["cloth_teal", "cloth_pink", "cloth_navy"], sleeves=["short", "long"], bottom="cloth_black",
                       shoes="cloth_white", sole="cloth_orange", hair=["bun", "short", "balding", "buzz"],
                       extras=[("watch", "polymer", 1.0)], clips=_SOCIAL),
        "wheelchair": dict(_ELDER, extras=[("jacket", ["knit", "fleece"], 1.0)], chair=["wheelchair"]),
        "village_elder": dict(top=["linen", "cloth_brown", "cloth_olive"], skirt="robe", shoes="leather",
                              extras=[("sash", ["trim_gold", "cloth_maroon"], 0.7), ("cape", ["cloth_brown", "fur"],
                                                                                     0.4)],
                              hair=["long", "balding", "bun"], beard=0.5, beards=["beard"],
                              tools={"hand_r": ("items/magic", ["gnarled_staff"])}, clips=["talk", "point", "think"]),
        "frontier": dict(top=["plaid", "linen"], bottom=["denim", "cloth_brown"], shoes="leather", boots=0.5,
                         extras=[("vest", ["suede", "leather_dark"], 0.8)], hats=["straw_hat", "cowboy_hat", None],
                         beard=0.6, beards=["beard", "moustache"], hair=["short", "balding", "bun"],
                         tools={"hand_r": ("items/mobility", ["walking_stick"])}, clips=["talk", "sit_talk"]),
    },
    # Suits come in schemes (main, second, trim, emblem); an archetype's fields name them "@0" "@1" "@2".
    "heroes": {
        "caped": dict(_SUIT, extras=[("cape", "@1", 1.0), ("belt", "@2", 1.0), ("boot_cuffs", "@1", 1.0)], shoes="@1",
                      boots=0.75, clips=["fly", "hover", "landing", "hero_pose", "slam"]),
        "masked": dict(_SUIT, mask=[("domino", "@1"), ("cowl", "@0")], extras=[("utility_belt", "@2", 1.0),
                                                                              ("gauntlets", "@1", 1.0)],
                       shoes="@1", gloves="@1", boots=0.6, clips=["landing", "hero_pose", "sneak"]),
        "speedster": dict(_SUIT, mask=[("cowl", "@0")], extras=[("belt", "@2", 1.0)], shoes="@2", sole="cloth_white",
                          boots=0.45, gloves="@2", bodies=["slender"], clips=["dash", "hero_pose"]),
        "powerhouse": dict(_SUIT, sleeves="none", extras=[("trunks", "@1", 1.0), ("belt", "@2", 1.0),
                                                          ("bracers", "@2", 1.0)],
                           shoes="@1", boots=0.6, bodies=["heavy", "broad"], hair=["buzz", "bald", "short", "mohawk"],
                           clips=["slam", "hero_pose", "landing"]),
        "flyer": dict(_SUIT, hats=["crest_helm"], extras=[("sash", "@2", 0.5), ("belt", "@2", 1.0),
                                                          ("backplate", "@1", 1.0)],
                      shoes="@1", gloves="@1", boots=0.8, clips=["fly", "hover", "landing", "hero_pose"]),
        "elemental": dict(_SUIT, extras=[("sash", "@2", 1.0), ("bracers", "@2", 1.0)], glow=True, shoes="@1", boots=0.5,
                          hair_colours=["hair_white", "hair_blue", "hair_pink", "hair_red"],
                          hair=["spiky", "long", "swept", "wavy"],
                          clips=["blast", "hover", "hero_pose"]),
        "gadgeteer": dict(_SUIT, hats=["goggles"], extras=[("jacket", "@1", 1.0), ("utility_belt", "leather_dark", 1.0),
                                                          ("gauntlets", "gunmetal", 1.0), ("knee_pads", "@2", 1.0)],
                          shoes="leather_dark", boots=0.6, clips=["blast", "think", "hero_pose"]),
        "mystic": dict(_SUIT, skirt=["robe", None], extras=[("high_collar", "@1", 1.0), ("cape", "@1", 1.0),
                                                            ("sash", "@2", 1.0)],
                       shoes="@2", boots=0.4, beard=0.4, hair=["long", "swept", "bald", "braids"],
                       clips=["cast", "hover", "blast", "hero_pose"]),
        "armoured": dict(_SUIT, top="@1", bottom="hero_scale", hats=["visor_helm"],
                         extras=[("breastplate", "@0", 1.0), ("shoulder_pads", "@0", 1.0), ("gauntlets", "@0", 1.0),
                                 ("boot_cuffs", "@0", 1.0), ("belt", "@2", 1.0)], shoes="@0", gloves="@0", boots=0.8,
                         clips=["fly", "blast", "landing", "hero_pose"]),
        "street": dict(_SUIT, bottom=["denim_black", "camo_cloth"], mask=[("domino", "@1")],
                       extras=[("hoodie", "@0", 1.0), ("knee_pads", "polymer", 0.7), ("bracers", "@2", 1.0)],
                       shoes="leather_dark",
                       boots=0.4, gloves="leather_dark", clips=["landing", "hero_pose", "sneak"]),
        "veteran": dict(_SUIT, ages=["elder"], mask=[("domino", "@1"), None], hair=["short", "swept", "balding"],
                        hair_colours=["hair_white", "hair_grey"],
                        extras=[("coat", "leather_dark", 1.0), ("belt", "@2", 1.0)], shoes="@1", boots=0.7,
                        clips=["hero_pose", "blast"]),
        "mastermind": dict(_VILLAIN, extras=[("high_collar", "@1", 1.0), ("coat", "@0", 1.0), ("lapels", "@1", 1.0)],
                           eyewear=["round_glasses", None], hair=["swept", "bald", "bob"], gloves="cloth_white",
                           shoes="leather_dark",
                           clips=["think", "talk", "point"]),
        "overlord": dict(_VILLAIN, hats=["horned_cowl"], extras=[("cape", "@1", 1.0), ("pauldrons", "@2", 1.0),
                                                                 ("belt", "@2", 1.0),
                                                                ("gauntlets", "@2", 1.0), ("boot_cuffs", "@2", 1.0)],
                         shoes="@1", gloves="@1", boots=0.8, bodies=["broad", "heavy"],
                         clips=["blast", "slam", "hero_pose", "hover"]),
        "trickster": dict(_VILLAIN, top="@0", bottom="@1", mask=[("full", "hero_white")],
                          extras=[("jacket", "@1", 1.0), ("lapels", "@0", 1.0), ("high_collar", "@2", 1.0)], shoes="@2",
                          boots=0.3, gloves="cloth_white", bodies=["slender"], clips=["dance", "clap", "shrug",
                                                                                      "blast"]),
        "brute": dict(_VILLAIN, top=["hero_black", "leather_dark"], sleeves="none",
                      mask=[("cowl", "@0"), ("domino", "hero_black")],
                      extras=[("shoulder_pads", "@2", 1.0), ("bracers", "gunmetal", 1.0), ("knee_pads", "gunmetal",
                                                                                           1.0),
                              ("belt", "@2", 1.0)], bodies=["heavy"], hair=["bald", "mohawk", "buzz"],
                              shoes="leather_dark",
                      boots=0.7, clips=["slam", "hero_pose"]),
        "henchperson": dict(_VILLAIN, top="@0", bottom="@0", mask=[("full", "hero_black")], hats=["beanie", None],
                            extras=[("utility_belt", "@1", 1.0), ("vest", "polymer", 0.6)], shoes="leather_dark",
                            boots=0.5,
                            gloves="polymer", emblem=[None], arms={"hand_r": ("items/melee", ["baton"])},
                            clips=["shrug", "point", "sneak"]),
    },
    "farm": {
        "farmer": dict(top=["plaid", "cloth_check", "cloth_olive"], sleeves=["long", "elbow"],
                       bottom=["denim", "denim_light"],
                       shoes=["cloth_green", "rubber"], boots=0.75, extras=[("dungarees", None, 0.6)],
                       hats=["flat_cap", "cap", "straw_hat"], beard=0.35, gloves=["leather", None],
                       tools={"hand_r": ("items/tool", ["pitchfork", "shovel"])},
                       clips=["work", "hoe", "wave", "point"]),
        "driver": dict(top=["cloth_navy", "cloth_green", "cloth_red"], bottom=None, match=True, shoes="leather",
                       boots=0.3,
                       extras=[("collar", "cloth_grey", 1.0), ("belt", "leather_dark", 0.5)],
                       hats=["cap", "beanie", None],
                       eyewear=["sunglasses", None, None], clips=["sit", "wave", "point", "talk"]),
        "farm_mechanic": dict(top=["cloth_blue", "cloth_grey", "cloth_navy"], bottom=None, match=True,
                              shoes="leather_dark", boots=0.35, gloves="leather_dark",
                              extras=[("utility_belt", "leather", 1.0)], hats=["cap", None],
                              tools={"hand_r": ("items/tool", ["wrench", "hammer"])},
                              clips=["hammer", "work", "think"]),
        "dairy_worker": dict(top=["cloth_white", "cloth_teal"], sleeves="short", bottom=["cloth_white", "cloth_navy"],
                             shoes="cloth_white", boots=0.8, gloves="cloth_blue",
                             extras=[("apron", ["cloth_teal", "cloth_navy"], 1.0)], hats=["beanie", "cap", None],
                             clips=["milk", "carry", "push"]),
        "shepherd": dict(top=["knit", "cloth_olive"], bottom=["cloth_brown", "cloth_tan"], shoes="cloth_green",
                         boots=0.8,
                         extras=[("jacket", ["oilskin", "cloth_olive"], 0.8), ("scarf", "plaid", 0.4)],
                         hats=["flat_cap", "bobble_hat"], beard=0.4,
                         tools={"hand_r": ("items/mobility", ["walking_stick"])}, clips=["shear", "point", "wave"]),
        "picker": dict(top=["cloth_check", "linen", "cloth_mint"], sleeves=["long", "short"],
                       bottom=["cloth_tan", "denim"],
                       shoes="leather", gloves=["cloth_tan", None], hats=["sun_hat", "straw_hat", "headscarf"],
                       extras=[("apron", "canvas", 0.5)], tools={"back": ("items/gear", ["backpack"])},
                       clips=["plant", "tend", "carry"]),
        "agronomist": dict(top=["cloth_white", "cloth_blue"], bottom="cloth_tan", shoes="cloth_green", boots=0.7,
                           extras=[("vest", ["cloth_olive", "fleece"], 1.0), ("lanyard", "cloth_green", 1.0)],
                           eyewear=["glasses", None], tools={"hand_l": ("items/everyday", ["phone"])},
                           clips=["phone", "think", "point", "tend"]),
        "beekeeper": dict(top="cloth_white", bottom="cloth_white", shoes="cloth_white", boots=0.7, gloves="cloth_tan",
                          extras=[("collar", "canvas", 1.0)], hats=["sun_hat"], mask=[("full", "cloth_grey")],
                          clips=["tend", "carry"]),
    },
    "undersea": {
        "diver": dict(_DIVE, extras=[("belt", "rubber", 1.0), ("fins", ["rubber", "cloth_yellow", "cloth_teal"], 1.0)],
                      tools={"back": ("items/diving", ["air_tank", "twin_tanks"])}),
        "research_diver": dict(_DIVE, top="cloth_teal", bottom="rubber",
                               extras=[("utility_belt", "rubber", 1.0), ("fins", "cloth_yellow", 1.0)],
                               tools={"back": ("items/diving", ["rebreather"]),
                                      "hand_l": ("items/diving", ["sample_case"]),
                                      "hand_r": ("items/diving", ["dive_torch"])}),
        "helmet_diver": dict(top=["cloth_tan", "cloth_orange"], bottom=None, match=True, shoes="gunmetal", boots=0.35,
                             gloves="leather", hair=["short", "buzz"], hats=["dive_helmet"], beard=0.0,
                             extras=[("belt", "gunmetal", 1.0), ("collar", "gunmetal", 1.0)],
                             tools={"back": ("items/diving", ["twin_tanks"]), "hand_r": ("items/tool", ["wrench"])},
                             clips=["work", "tread", "carry", "point"]),
        "harvester": dict(_DIVE, extras=[("belt", "rubber", 1.0), ("fins", "rubber", 1.0)],
                          tools={"back": ("items/diving", ["air_tank"]), "hand_l": ("items/diving", ["catch_bag"])}),
        "sub_pilot": dict(_CREW, top=["cloth_navy", "cloth_orange"], hats=["headset"],
                          tools={}, clips=["sit", "talk", "point", "wave"]),
        "crew": dict(_CREW, hats=["cap", "beanie", None, None]),
        "engineer": dict(_CREW, top="cloth_orange", extras=[("utility_belt", "leather_dark", 1.0),
                                                            ("knee_pads", "rubber", 0.7)],
                         gloves="leather_dark", hats=["hard_hat", None], tools={"hand_r": ("items/tool", ["wrench"])},
                         clips=["work", "hammer", "think"]),
        "marine_scientist": dict(_CREW, top=["cloth_teal", "cloth_navy"], match=False,
                                 bottom=["cloth_grey", "cloth_navy"],
                                 extras=[("coat", "cloth_white", 1.0), ("lanyard", "cloth_teal", 1.0)],
                                 eyewear=["glasses", "round_glasses", None],
                                 tools={"hand_l": ("items/diving", ["sample_case"])}, clips=["think", "talk", "point"]),
        "commander": dict(_CREW, top="cloth_navy", extras=[("collar", "cloth_white", 1.0), ("belt", "leather_dark",
                                                                                            1.0),
                                                           ("watch", "polymer", 1.0)],
                          hats=["beanie", None], clips=["talk", "point", "think"]),
        "cook": dict(top="cloth_white", bottom=["cloth_navy", "plaid"], shoes="rubber",
                     extras=[("apron", ["cloth_teal", "cloth_white"], 1.0)], hats=["chef_hat", "headscarf"],
                     tools={"hand_r": ("items/tool", ["frying_pan"])}, clips=["stir", "work", "talk"]),
    },
    "body": {
        "mannequin": dict(top=None, bottom=None, shoes=None, hair=["bald"], face=None, skin="plastic_grey"),
        "underwear": dict(top=["cloth_white", "cloth_grey"], sleeves="none", bottom=["cloth_white", "cloth_grey"],
                          legs="shorts", shoes=None),
    },
}

STYLE_FACES = {"realistic": ("face_real", "face_real_stern"), "stylized": ("face_stylized", "face_stylized_smile"),
               "chibi": ("face_chibi", "face_chibi_happy")}
CHILD_FACES = {"realistic": ("face_child", "face_child_smile"),
               "stylized": ("face_child_stylized", "face_child_stylized_smile"),
               "chibi": ("face_chibi", "face_chibi_happy")}
ELDER_FACES = {"realistic": ("face_elder", "face_elder_smile"),
               "stylized": ("face_elder_stylized", "face_elder_stylized_smile"),
               "chibi": ("face_elder_chibi", "face_elder_chibi_happy")}
KIT_AGE = {"children": ["child"], "elders": ["elder"]}      # everybody else is grown up, unless their archetype says

_CHOICE = ["random"]
PARAMS = {
    "style": Param("stylized", choices=list(figure.STYLES), doc="realistic, stylized or chibi proportions"),
    "size": Param(1.0, 0.3, 3.0, "scale of the style's usual height"),
    "body": Param("random", choices=_CHOICE + list(figure.BODIES), doc="body shape"),
    "skin": Param("random", choices=_CHOICE + _SKIN_TONES + ["skin_green", "skin_grey"], doc="skin tone"),
    "hair": Param("random", choices=_CHOICE + list(figure.HAIR_STYLES), doc="hair style"),
    "hair_colour": Param("random", choices=_CHOICE + list(atlas.HAIRS), doc="hair colour"),
    "face": Param("random", choices=_CHOICE + ["calm", "expressive"], doc="which of the style's faces"),
    "age": Param("default", choices=["default"] + list(figure.AGES),
                 doc="toddler, child, teen, adult or elder (default: the archetype's own); the young are never armed"),
    "armed": Param(True, doc="carry the archetype's weapons and shield"),
    "moves": Param(False, doc="also give the swim, ladder, climb and ledge clips (figure.MOVE_CLIPS)"),
}


def _pick(rng, value):
    return rng.pick(value) if isinstance(value, list) else value


def age_of(kit, variant, seed=0, age="default"):
    """The age an archetype comes out at: `age`, or its own."""
    if kit == "body":
        return "adult"
    if age != "default":
        return age
    own = ARCHETYPES[kit][variant].get("ages") or KIT_AGE.get(kit, ["adult"])
    return H.rng_for("characters-age", kit, variant, seed).pick(own)


def clip_names(kit, variant, age="adult", moves=False):
    """The names of the clips an archetype has at an age."""
    a = ARCHETYPES[kit][variant]
    names = figure.clips_for(age, figure.BASE_CLIPS + a.get("clips", []) + (
        figure.MOVE_CLIPS if moves and not a.get("chair") else []))
    return [n for n in names if n != "skip"] if a.get("chair") else names


def look_for(kit, variant, seed=0, style="stylized", skin="random", hair="random", hair_colour="random",
             face="random", armed=True, age="default"):
    """The figure.Look of an archetype for a seed (see ARCHETYPES)."""
    a = ARCHETYPES[kit][variant]
    age = age_of(kit, variant, seed, age)
    young = age in figure.YOUNG
    rng = H.rng_for("characters", kit, variant, seed)
    faces = CHILD_FACES if age in ("toddler", "child") else ELDER_FACES if age == "elder" else STYLE_FACES
    calm, lively = faces[style]
    out = dict(
        skin=a.get("skin") or (rng.pick(_SKIN_TONES) if skin == "random" else skin),
        face=a["face"] if "face" in a else {"calm": calm, "expressive": lively}.get(face, rng.pick([calm, lively])),
        hair=rng.pick(a.get("hair", ["short", "short", "buzz", "long", "ponytail", "bob", "bun", "spiky", "bald"]))
        if hair == "random" else hair,
        hair_mat=rng.pick(a.get("hair_colours", _NATURAL_HAIR)) if hair_colour == "random" else hair_colour,
        beard=rng.pick(a.get("beards", ["beard", "moustache",
                                        "stubble_chin"])) if rng.random() < a.get("beard", 0.15) else None,
        seed=seed)
    for key in ("top", "sleeves", "bottom", "legs", "shoes", "boots", "gloves", "skirt", "skirt_mat"):
        if key in a:
            out[key] = _pick(rng, a[key])
    out["extras"] = [(piece, _pick(rng, mat)) for piece, mat, chance in a.get("extras", []) if rng.random() < chance]
    out["headwear"] = _pick(rng, a.get("hats", [None]))
    carry = dict(a.get("tools", {}))
    if armed and not young:
        carry.update(a.get("arms", {}))
    if young:       # nor anything else that isn't for them
        carry = {sock: (asset, [v for v in vs if v != "bottle"]) for sock, (asset, vs) in carry.items()}
    out["carry"] = {sock: (asset, rng.pick(variants)) for sock, (asset, variants) in carry.items()}
    _finish(rng, a, out, age, hair, hair_colour)
    return figure.Look(**out)


def _finish(rng, a, out, age, hair, hair_colour):
    """What an age and the newer fields of an archetype settle, after everything else is picked (so the
    archetypes without them come out as they always did)."""
    if age in figure.YOUNG:
        out["beard"] = None
        if hair == "random" and out["hair"] in ("bald", "balding"):
            out["hair"] = "short"
        if hair_colour == "random" and out["hair_mat"] in ("hair_grey", "hair_white"):
            out["hair_mat"] = rng.pick(["hair_brown", "hair_black"])
    elif age == "elder" and hair_colour == "random":
        out["hair_mat"] = rng.pick(["hair_grey", "hair_white", "hair_white", "hair_grey", out["hair_mat"]])
    for key in ("sole", "sandals", "eyewear", "mask", "prosthetics"):
        if key in a:
            out[key] = _pick(rng, a[key]) or (() if key == "prosthetics" else None)
    if a.get("socks"):
        out["socks"] = a["socks"]
    if a.get("match"):
        out["bottom"] = out["top"]
    if a.get("suits"):          # a suit's jacket and lapels are cut from the trousers' cloth
        out["extras"] = [(p, out["bottom"] if p in ("jacket", "lapels") else mat) for p, mat in out["extras"]]
    out["extras"] = [(p, mat or out["bottom"]) for p, mat in out["extras"]]     # dungarees
    if a.get("emblem"):
        out["emblem"] = _pick(rng, a["emblem"])
    if "schemes" in a:
        main, second, trim, emblem = rng.pick(a["schemes"])
        swap = {"@0": main, "@1": second, "@2": trim}
        for key, v in list(out.items()):
            if isinstance(v, str):
                out[key] = swap.get(v, v)
        out["extras"] = [(p, swap.get(mat, mat)) for p, mat in out["extras"]]
        if out.get("mask"):
            out["mask"] = (out["mask"][0], swap.get(out["mask"][1], out["mask"][1]))
        if "emblem" not in a:
            out["emblem"] = emblem


def _builder(kit):
    def build(variant, seed=0, style="stylized", size=1.0, body="random", skin="random", hair="random",
              hair_colour="random", face="random", armed=True, moves=False, age="default"):
        a = ARCHETYPES[kit][variant]
        age = age_of(kit, variant, seed, age)
        if body == "random":
            body = H.rng_for("characters-body", kit, variant, seed).pick(a.get("bodies", figure.BODIES))
        spec = figure.Spec(style, size, body, seed, age)
        look = look_for(kit, variant, seed, style, skin, hair, hair_colour, face, armed, age)
        m = figure.build(spec, look, f"{kit}_{variant}_{seed}", held=a.get("held"))
        if a.get("chair"):
            chair = items.mobility(H.rng_for("characters-chair", kit, variant, seed).pick(a["chair"]), seed)
            figure.seat_in(m, asm.scaled(chair, spec.H / 1.72 if style != "chibi" else spec.H / 1.45))
        m.meta["archetype"] = variant
        return m
    build.__name__ = f"{kit}_character"
    return build


def _clips(kit):
    build = _builder(kit)

    def clips(variant, seed=0, moves=False, **params):
        m = build(variant, seed, **params)
        return figure.clips(m, clip_names(kit, variant, m.meta["age"], moves))
    return clips


_DOCS = {"fantasy": "knights, guards, archers, mages, rogues, clerics, barbarians, bards and townsfolk",
         "modern": "civilians, workers, police, medics, chefs, office staff, musicians, athletes, players and soldiers",
         "western": "cowboys, sheriffs, outlaws, ranchers, prospectors and townsfolk",
         "cyber": "netrunners, street samurai, corpos, punks, medtechs and enforcers",
         "everyday": "today's clothes: jeans and hoodies, suits, dresses, coats, gym and beach wear, people using "
                     "wheelchairs, prosthetics and white canes",
         "children": "toddlers to teenagers at school, at play, in the rain and snow, and in other settings",
         "elders": "older people: cardigans, overcoats, walking sticks and frames, gardeners and village elders",
         "heroes": "people with powers in original suits, emblems and masks, and the villains they face",
         "farm": "farmers, drivers, mechanics, dairy workers, shepherds, pickers and beekeepers of today",
         "undersea": "divers in wetsuits and hard helmets, submarine pilots, scientists and an underwater base's crew",
         "body": "an undressed figure to dress yourself with recipes"}
for _kit, _types in ARCHETYPES.items():
    register("characters", _kit, _builder(_kit), list(_types), ("character", _kit), LAYOUT, clips=_clips(_kit),
             doc=_DOCS[_kit], params={k: p for k, p in PARAMS.items() if k != "age" or _kit != "body"})
