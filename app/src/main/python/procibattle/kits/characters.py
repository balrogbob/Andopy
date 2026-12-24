"""Characters: dressed, armed figures in four settings (fantasy, modern,
western, cyber) and a plain mannequin, in the "folk" atlas.

Every archetype is built by procibattle.figure in one of three styles
(realistic, stylized, chibi) and five body shapes. The seed picks the
details (colours, hair, beards, which weapon or hat); parameters fix them.
Items come from the items kit and hang on the figure's sockets, which stay
free for more (recipes can hang anything on hand_l, back, hip_r ...).
Clips: idle, walk, run, attack, hit and die, plus wave, cast or work where
the archetype suits it; with moves=True also swim, tread, swim_under, dive,
ladder_up, ladder_down, ladder_idle, climb_wall, rope, hang, shimmy and
mantle (figure.MOVE_CLIPS; the moving ones carry their "speed" in m/s).
"""

from .. import atlas, figure
from ..registry import Param, register
from . import houses as H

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

# An archetype: Look fields (a list means "pick one"), plus
#   extras [(piece, material or list, chance)], hats [headwear or None],
#   tools {socket: (asset, [variants])} always carried, arms {...} carried when armed,
#   hair [styles], beard (chance), bodies [shapes], clips [extra clip names]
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
    "body": {
        "mannequin": dict(top=None, bottom=None, shoes=None, hair=["bald"], face=None, skin="plastic_grey"),
        "underwear": dict(top=["cloth_white", "cloth_grey"], sleeves="none", bottom=["cloth_white", "cloth_grey"],
                          legs="shorts", shoes=None),
    },
}

STYLE_FACES = {"realistic": ("face_real", "face_real_stern"), "stylized": ("face_stylized", "face_stylized_smile"),
               "chibi": ("face_chibi", "face_chibi_happy")}

_CHOICE = ["random"]
PARAMS = {
    "style": Param("stylized", choices=list(figure.STYLES), doc="realistic, stylized or chibi proportions"),
    "size": Param(1.0, 0.3, 3.0, "scale of the style's usual height"),
    "body": Param("random", choices=_CHOICE + list(figure.BODIES), doc="body shape"),
    "skin": Param("random", choices=_CHOICE + _SKIN_TONES + ["skin_green", "skin_grey"], doc="skin tone"),
    "hair": Param("random", choices=_CHOICE + list(figure.HAIR_STYLES), doc="hair style"),
    "hair_colour": Param("random", choices=_CHOICE + list(atlas.HAIRS), doc="hair colour"),
    "face": Param("random", choices=_CHOICE + ["calm", "expressive"], doc="which of the style's faces"),
    "armed": Param(True, doc="carry the archetype's weapons and shield"),
    "moves": Param(False, doc="also give the swim, ladder, climb and ledge clips (figure.MOVE_CLIPS)"),
}


def _pick(rng, value):
    return rng.pick(value) if isinstance(value, list) else value


def look_for(kit, variant, seed=0, style="stylized", skin="random", hair="random", hair_colour="random",
             face="random", armed=True):
    """The figure.Look of an archetype for a seed (see ARCHETYPES)."""
    a = ARCHETYPES[kit][variant]
    rng = H.rng_for("characters", kit, variant, seed)
    calm, lively = STYLE_FACES[style]
    out = dict(
        skin=a.get("skin") or (rng.pick(_SKIN_TONES) if skin == "random" else skin),
        face=a["face"] if "face" in a else {"calm": calm, "expressive": lively}.get(face, rng.pick([calm, lively])),
        hair=rng.pick(a.get("hair", ["short", "short", "buzz", "long", "ponytail", "bob", "bun", "spiky", "bald"]))
        if hair == "random" else hair,
        hair_mat=rng.pick(a.get("hair_colours", _NATURAL_HAIR)) if hair_colour == "random" else hair_colour,
        beard=rng.pick(["beard", "moustache", "stubble_chin"]) if rng.random() < a.get("beard", 0.15) else None,
        seed=seed)
    for key in ("top", "sleeves", "bottom", "legs", "shoes", "boots", "gloves", "skirt", "skirt_mat"):
        if key in a:
            out[key] = _pick(rng, a[key])
    out["extras"] = [(piece, _pick(rng, mat)) for piece, mat, chance in a.get("extras", []) if rng.random() < chance]
    out["headwear"] = _pick(rng, a.get("hats", [None]))
    carry = dict(a.get("tools", {}))
    if armed:
        carry.update(a.get("arms", {}))
    out["carry"] = {sock: (asset, rng.pick(variants)) for sock, (asset, variants) in carry.items()}
    return figure.Look(**out)


def _builder(kit):
    def build(variant, seed=0, style="stylized", size=1.0, body="random", skin="random", hair="random",
              hair_colour="random", face="random", armed=True, moves=False):
        a = ARCHETYPES[kit][variant]
        if body == "random":
            body = H.rng_for("characters-body", kit, variant, seed).pick(a.get("bodies", figure.BODIES))
        spec = figure.Spec(style, size, body, seed)
        look = look_for(kit, variant, seed, style, skin, hair, hair_colour, face, armed)
        m = figure.build(spec, look, f"{kit}_{variant}_{seed}")
        m.meta["archetype"] = variant
        return m
    build.__name__ = f"{kit}_character"
    return build


def _clips(kit):
    build = _builder(kit)

    def clips(variant, seed=0, moves=False, **params):
        m = build(variant, seed, **params)
        extra = figure.MOVE_CLIPS if moves else []
        return figure.clips(m, figure.BASE_CLIPS + ARCHETYPES[kit][variant].get("clips", []) + extra)
    return clips


_DOCS = {"fantasy": "knights, guards, archers, mages, rogues, clerics, barbarians, bards and townsfolk",
         "modern": "civilians, workers, police, medics, chefs, office staff, musicians, athletes, players and soldiers",
         "western": "cowboys, sheriffs, outlaws, ranchers, prospectors and townsfolk",
         "cyber": "netrunners, street samurai, corpos, punks, medtechs and enforcers",
         "body": "an undressed figure to dress yourself with recipes"}
for _kit, _types in ARCHETYPES.items():
    register("characters", _kit, _builder(_kit), list(_types), ("character", _kit), LAYOUT, clips=_clips(_kit),
             doc=_DOCS[_kit], params=PARAMS)
