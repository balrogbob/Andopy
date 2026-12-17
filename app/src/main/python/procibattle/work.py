"""Work: the resources, skills, tools, sources and recipes of the activity packs (mining, smithing,
farming, animal husbandry, herbalism and healing), for any game to build on. Pure data and a few
helpers, standard library only; the models are in kits/items.py (items/resource and items/tool), the
icons here (icon, icon_sheet; numpy), the work clips in figure.py and the sounds in foley.py.

    from procibattle import work
    work.RESOURCES["iron_ore"]            # {"label", "kind", "value", "skill", "model": (asset, variant)...}
    work.recipe("smelt_iron")             # {"inputs": {...}, "outputs": {...}, "station", "skill", "level",
                                          #  "time", "xp"}
    work.recipes(station="anvil")         # what an anvil makes
    work.level(xp), work.xp_for(level)    # skill levels from experience (1..MAX_LEVEL)

    bag = work.Inventory(capacity=40)
    bag.add("iron_ore", 3); bag.add("coal")
    skills = work.Skills()
    bag.craft("smelt_iron", skills)       # takes the inputs, gives the outputs and the xp; False if it can't

    rock = work.SOURCES["iron_vein"]      # how hard it is, which tool, what it yields, how fast it comes back
    got = work.gather("iron_vein", skills, rng=random.Random(3), tool="pickaxe")   # {"iron_ore": 1, ...}

    img = work.icon("iron_ore", 32)       # an RGBA icon (numpy uint8) for a resource, skill or tool
    sheet, where = work.icon_sheet(32)    # every icon on one sheet; where[name] = (x, y, w, h)
    work.activity("iron_vein")            # {"clip": "mine", "sound": "pick_rock", "loop": None, "done": "rock_break"}
    work.world_asset("iron_vein")         # ("work/rock", "iron_vein"): its model in the world (kits/work.py)

Kinds of resource: ore, bar, part, fuel, stone, seed, crop, food, herb, animal (animal produce), cloth,
potion, medical and gem. Every resource and recipe name is in snake_case; labels are for people.
"""

import math

# --------------------------------------------------------------------------- skills

SKILLS = {  # name: (label, colour (r, g, b) for icons and HUDs, what it covers)
    "mining": ("Mining", (150, 140, 130), "breaking rock and ore veins with a pickaxe"),
    "smithing": ("Smithing", (220, 110, 50), "smelting ore into bars and forging tools, parts and arms"),
    "farming": ("Farming", (110, 170, 60), "tilling, sowing, watering and harvesting crops; milling"),
    "husbandry": ("Husbandry", (200, 160, 110), "feeding, milking, shearing and caring for farm animals"),
    "herbalism": ("Herbalism", (90, 160, 140), "gathering herbs and brewing remedies at the apothecary's bench"),
    "healing": ("Healing", (220, 70, 80), "bandages, salves and treating the hurt and the sick"),
}
MAX_LEVEL = 30
_XP_BASE = 40.0


def xp_for(level):
    """The experience a skill needs to reach level (1 needs none)."""
    level = max(1, min(MAX_LEVEL, int(level)))
    return int(round(_XP_BASE * (level - 1) ** 2.2))


def level(xp):
    """The level (1..MAX_LEVEL) a skill with xp experience is at."""
    lv = 1
    while lv < MAX_LEVEL and xp >= xp_for(lv + 1):
        lv += 1
    return lv


class Skills:
    """A worker's skills: xp per skill. add(skill, xp) returns the new level if it went up, else None."""

    def __init__(self, xp=None):
        self.xp = {name: 0 for name in SKILLS}
        self.xp.update(xp or {})

    def level(self, skill):
        return level(self.xp.get(skill, 0))

    def add(self, skill, amount):
        if skill not in SKILLS:
            raise ValueError(f"unknown skill {skill!r}: use one of {sorted(SKILLS)}")
        before = self.level(skill)
        self.xp[skill] = self.xp.get(skill, 0) + max(0, int(amount))
        after = self.level(skill)
        return after if after > before else None

    def progress(self, skill):
        """How far (0..1) the skill is from its level to the next."""
        lv, xp = self.level(skill), self.xp.get(skill, 0)
        if lv >= MAX_LEVEL:
            return 1.0
        a, b = xp_for(lv), xp_for(lv + 1)
        return (xp - a) / max(1, b - a)

    def to_dict(self):
        return dict(self.xp)

    @classmethod
    def from_dict(cls, d):
        return cls(d)


# --------------------------------------------------------------------------- resources

def _r(label, kind, value, skill=None, model=None, colour=(160, 160, 160), stack=50, **more):
    d = {"label": label, "kind": kind, "value": value, "skill": skill, "model": model, "colour": colour,
         "stack": stack}
    d.update(more)
    return d


_RES = ("items/resource", None)   # the model: items/resource with the resource's own name as variant
RESOURCES = {
    # mining
    "stone": _r("Stone", "stone", 1, "mining", colour=(140, 136, 130)),
    "coal": _r("Coal", "fuel", 3, "mining", colour=(44, 42, 44)),
    "copper_ore": _r("Copper ore", "ore", 4, "mining", colour=(190, 110, 70)),
    "tin_ore": _r("Tin ore", "ore", 4, "mining", colour=(170, 176, 180)),
    "iron_ore": _r("Iron ore", "ore", 6, "mining", colour=(150, 96, 80)),
    "silver_ore": _r("Silver ore", "ore", 12, "mining", colour=(200, 204, 214)),
    "gold_ore": _r("Gold ore", "ore", 20, "mining", colour=(230, 180, 60)),
    "rough_gem": _r("Rough gem", "gem", 30, "mining", colour=(120, 70, 200), stack=20),
    "clay": _r("Clay", "stone", 2, "mining", colour=(170, 110, 80)),
    # smithing
    "copper_bar": _r("Copper bar", "bar", 12, "smithing", colour=(210, 120, 70), stack=20),
    "bronze_bar": _r("Bronze bar", "bar", 18, "smithing", colour=(200, 150, 80), stack=20),
    "iron_bar": _r("Iron bar", "bar", 18, "smithing", colour=(140, 140, 146), stack=20),
    "steel_bar": _r("Steel bar", "bar", 30, "smithing", colour=(190, 196, 204), stack=20),
    "silver_bar": _r("Silver bar", "bar", 40, "smithing", colour=(214, 218, 226), stack=20),
    "gold_bar": _r("Gold bar", "bar", 70, "smithing", colour=(236, 190, 70), stack=20,
                   model=("items/treasure", "gold_bar")),
    "nails": _r("Nails", "part", 4, "smithing", colour=(130, 130, 136)),
    "horseshoe": _r("Horseshoe", "part", 10, "smithing", colour=(120, 120, 126), stack=20),
    "blade_blank": _r("Blade blank", "part", 24, "smithing", colour=(176, 180, 188), stack=10),
    "tool_head": _r("Tool head", "part", 16, "smithing", colour=(120, 120, 126), stack=10),
    "brick": _r("Brick", "stone", 3, "smithing", colour=(170, 80, 60)),
    "cut_gem": _r("Cut gem", "gem", 90, "smithing", colour=(160, 90, 230), stack=20),
    # farming
    "wheat_seed": _r("Wheat seed", "seed", 1, "farming", colour=(200, 170, 90), crop="wheat"),
    "carrot_seed": _r("Carrot seed", "seed", 1, "farming", colour=(220, 140, 60), crop="carrot"),
    "potato_seed": _r("Seed potato", "seed", 2, "farming", colour=(170, 130, 80), crop="potato"),
    "gourd_seed": _r("Gourd seed", "seed", 2, "farming", colour=(220, 190, 120), crop="gourd"),
    "flax_seed": _r("Flax seed", "seed", 1, "farming", colour=(140, 110, 70), crop="flax"),
    "wheat": _r("Wheat", "crop", 3, "farming", colour=(214, 180, 90)),
    "carrot": _r("Carrot", "crop", 3, "farming", colour=(230, 120, 40), food=6),
    "potato": _r("Potato", "crop", 3, "farming", colour=(180, 140, 90), food=6),
    "gourd": _r("Gourd", "crop", 8, "farming", colour=(230, 140, 40), stack=10, food=12),
    "flax": _r("Flax", "crop", 3, "farming", colour=(150, 170, 110)),
    "flour": _r("Flour", "food", 5, "farming", colour=(236, 230, 214)),
    "bread": _r("Bread", "food", 9, "farming", colour=(200, 140, 70), food=20, model=("items/consumable", "bread")),
    "feed": _r("Animal feed", "food", 2, "farming", colour=(190, 160, 90)),
    "linen": _r("Linen", "cloth", 10, "farming", colour=(214, 204, 176)),
    # husbandry
    "milk": _r("Milk", "animal", 4, "husbandry", colour=(240, 240, 232), stack=10),
    "egg": _r("Egg", "animal", 2, "husbandry", colour=(236, 222, 196), food=5),
    "wool": _r("Wool", "animal", 5, "husbandry", colour=(230, 226, 214)),
    "hide": _r("Hide", "animal", 8, "husbandry", colour=(150, 110, 80), stack=20),
    "leather": _r("Leather", "cloth", 16, "husbandry", colour=(120, 80, 50), stack=20),
    "yarn": _r("Yarn", "cloth", 8, "husbandry", colour=(210, 200, 180)),
    "cheese": _r("Cheese", "food", 14, "husbandry", colour=(236, 196, 80), food=18,
                 model=("items/consumable", "cheese")),
    "butter": _r("Butter", "food", 9, "husbandry", colour=(240, 220, 120), food=8),
    # herbalism: invented herbs
    "redleaf": _r("Redleaf", "herb", 3, "herbalism", colour=(190, 50, 50)),
    "bluecap": _r("Bluecap", "herb", 4, "herbalism", colour=(60, 100, 210)),
    "moonpetal": _r("Moonpetal", "herb", 9, "herbalism", colour=(210, 210, 240)),
    "bitterroot": _r("Bitterroot", "herb", 6, "herbalism", colour=(120, 90, 60)),
    "emberbloom": _r("Emberbloom", "herb", 14, "herbalism", colour=(240, 120, 40)),
    "vial": _r("Empty vial", "potion", 2, "herbalism", colour=(180, 210, 220), model=("items/consumable", "bottle")),
    "health_potion": _r("Health potion", "potion", 25, "herbalism", colour=(200, 30, 40), stack=10, heal=50,
                        model=("items/consumable", "health_potion")),
    "mana_potion": _r("Mana potion", "potion", 25, "herbalism", colour=(40, 80, 220), stack=10, mana=40,
                      model=("items/consumable", "mana_potion")),
    "antidote": _r("Antidote", "potion", 20, "herbalism", colour=(60, 190, 70), stack=10, cures=("poison",)),
    "warming_draught": _r("Warming draught", "potion", 30, "herbalism", colour=(240, 130, 40), stack=10, warmth=60),
    "tonic": _r("Tonic", "potion", 40, "herbalism", colour=(150, 60, 200), stack=10, cures=("sickness",), heal=20),
    # healing
    "bandage": _r("Bandage", "medical", 6, "healing", colour=(236, 232, 220), stack=20, heal=15),
    "salve": _r("Salve", "medical", 12, "healing", colour=(140, 180, 120), stack=20, heal=25),
    "splint": _r("Splint", "medical", 10, "healing", colour=(190, 150, 100), stack=10, cures=("broken_bone",)),
    "healer_kit": _r("Healer's kit", "medical", 60, "healing", colour=(220, 70, 80), stack=5, heal=80,
                     cures=("poison", "sickness", "broken_bone"), model=("items/consumable", "medkit")),
}
for _name, _d in RESOURCES.items():
    if _d["model"] is None:
        _d["model"] = (_RES[0], _name)
del _name, _d

RESOURCE_KINDS = ("ore", "bar", "part", "fuel", "stone", "seed", "crop", "food", "herb", "animal", "cloth",
                  "potion", "medical", "gem")


def resources(kind=None, skill=None):
    """Resource names, of a kind and/or a skill."""
    return [n for n, d in RESOURCES.items() if (kind is None or d["kind"] == kind)
            and (skill is None or d["skill"] == skill)]


# --------------------------------------------------------------------------- tools

TOOLS = {  # tool (items/tool variant): (skill, power: how much a stroke does, label)
    "pickaxe": ("mining", 1.0, "Pickaxe"),
    "shovel": ("mining", 0.5, "Shovel"),
    "smith_hammer": ("smithing", 1.0, "Smith's hammer"),
    "tongs": ("smithing", 1.0, "Tongs"),
    "hoe": ("farming", 1.0, "Hoe"),
    "watering_can": ("farming", 1.0, "Watering can"),
    "sickle": ("farming", 1.0, "Sickle"),
    "pitchfork": ("husbandry", 1.0, "Pitchfork"),
    "shears": ("husbandry", 1.0, "Shears"),
    "milk_pail": ("husbandry", 1.0, "Milk pail"),
    "mortar": ("herbalism", 1.0, "Mortar and pestle"),
    "herb_knife": ("herbalism", 1.0, "Herb knife"),
    "healer_bag": ("healing", 1.0, "Healer's bag"),
}


# --------------------------------------------------------------------------- sources: what you gather from

def _s(kind, skill, level, tool, yields, hits=3, regrow=60.0, xp=10, **more):
    d = {"kind": kind, "skill": skill, "level": level, "tool": tool, "yields": yields, "hits": hits,
         "regrow": regrow, "xp": xp}
    d.update(more)
    return d


SOURCES = {
    # rock: hits with the tool to break; yields {resource: (min, max)} (and chance, for rare extras);
    # regrow: seconds until the rock is back
    "boulder": _s("rock", "mining", 1, "pickaxe", {"stone": (2, 4)}, 3, 45.0, 6),
    "clay_bank": _s("rock", "mining", 1, "shovel", {"clay": (2, 3)}, 2, 40.0, 6),
    "coal_seam": _s("rock", "mining", 1, "pickaxe", {"coal": (1, 3), "stone": (0, 1)}, 4, 60.0, 10),
    "copper_vein": _s("rock", "mining", 1, "pickaxe", {"copper_ore": (1, 2), "stone": (0, 1)}, 4, 60.0, 12),
    "tin_vein": _s("rock", "mining", 3, "pickaxe", {"tin_ore": (1, 2), "stone": (0, 1)}, 4, 60.0, 12),
    "iron_vein": _s("rock", "mining", 6, "pickaxe", {"iron_ore": (1, 2), "stone": (0, 1)}, 5, 90.0, 18),
    "silver_vein": _s("rock", "mining", 12, "pickaxe", {"silver_ore": (1, 2)}, 6, 120.0, 30),
    "gold_vein": _s("rock", "mining", 18, "pickaxe", {"gold_ore": (1, 2)}, 7, 180.0, 45),
    "gem_geode": _s("rock", "mining", 22, "pickaxe", {"rough_gem": (1, 1), "stone": (1, 2)}, 8, 300.0, 70),
    # herbs: picked by hand or knife
    "redleaf_patch": _s("herb", "herbalism", 1, None, {"redleaf": (1, 3)}, 1, 90.0, 6),
    "bluecap_patch": _s("herb", "herbalism", 4, None, {"bluecap": (1, 2)}, 1, 120.0, 9),
    "bitterroot_patch": _s("herb", "herbalism", 8, "herb_knife", {"bitterroot": (1, 2)}, 2, 150.0, 14),
    "moonpetal_patch": _s("herb", "herbalism", 14, "herb_knife", {"moonpetal": (1, 2)}, 1, 240.0, 22,
                          night=True),
    "emberbloom_patch": _s("herb", "herbalism", 20, "herb_knife", {"emberbloom": (1, 1)}, 1, 300.0, 35, hot=True),
}
SOURCE_RARE = {"iron_vein": {"rough_gem": 0.02}, "silver_vein": {"rough_gem": 0.04}, "gold_vein": {"rough_gem": 0.06},
               "coal_seam": {"rough_gem": 0.01}}

# crops: grown from a seed in tilled soil; stages are the growth steps (each `grow` seconds of watered
# time); dry soil stops growth and after `wilt` dry seconds the crop withers
CROPS = {  # crop: (seed, level, stage seconds, stages, yield (min, max), seeds back (min, max), xp, regrows)
    "wheat": ("wheat_seed", 1, 40.0, 4, (2, 4), (1, 2), 8, False),
    "carrot": ("carrot_seed", 1, 35.0, 4, (2, 3), (0, 1), 8, False),
    "potato": ("potato_seed", 3, 45.0, 4, (2, 5), (1, 1), 10, False),
    "flax": ("flax_seed", 5, 50.0, 4, (2, 3), (1, 2), 12, False),
    "gourd": ("gourd_seed", 8, 60.0, 5, (1, 2), (1, 2), 18, True),
}
CROP_WILT = 120.0
CROP_STAGES = ("seed", "sprout", "young", "grown", "ripe", "wilted")


def crop(name):
    """A crop's numbers as a dict."""
    seed, lv, grow, stages, yld, back, xp, regrows = CROPS[name]
    return {"seed": seed, "level": lv, "grow": grow, "stages": stages, "yield": yld, "seeds": back, "xp": xp,
            "regrows": regrows, "wilt": CROP_WILT}


def crop_stage(name, grown):
    """The stage name of a crop that has had `grown` seconds of watered growth."""
    c = crop(name)
    k = int(grown // c["grow"])
    if k >= c["stages"]:
        return "ripe"
    return CROP_STAGES[min(k, 3)]


# farm animals (invented breeds): what they give, how often (seconds, once fed), with which tool,
# what they eat and how much they're worth
ANIMALS = {  # animal: (label, produce, tool, every, feed, level, xp, value)
    "dappled_cow": ("Dappled cow", {"milk": (1, 2)}, "milk_pail", 90.0, "feed", 1, 10, 120),
    "woolback_sheep": ("Woolback sheep", {"wool": (1, 3)}, "shears", 150.0, "feed", 2, 12, 80),
    "speckled_hen": ("Speckled hen", {"egg": (1, 1)}, None, 60.0, "wheat_seed", 1, 4, 15),
    "tusked_hog": ("Tusked hog", {"hide": (1, 1)}, None, 300.0, "potato", 4, 16, 90),
    "shaggy_goat": ("Shaggy goat", {"milk": (1, 1), "wool": (0, 1)}, "milk_pail", 100.0, "feed", 3, 11, 70),
}


def animal(name):
    label, produce, tool, every, feed, lv, xp, value = ANIMALS[name]
    return {"label": label, "produce": produce, "tool": tool, "every": every, "feed": feed, "level": lv, "xp": xp,
            "value": value}


# --------------------------------------------------------------------------- stations and recipes

STATIONS = {  # station: (label, skill, fuel or None, what it's for)
    "smelter": ("Smelter", "smithing", "coal", "ore and fuel into bars"),
    "forge": ("Forge", "smithing", "coal", "heats metal for the anvil; fires bricks"),
    "anvil": ("Anvil", "smithing", None, "bars into nails, horseshoes, blades and tool heads"),
    "grindstone": ("Grindstone", "smithing", None, "sharpening and cutting gems"),
    "workbench": ("Workbench", None, None, "putting tools and simple things together"),
    "mill": ("Mill", "farming", None, "grain into flour and feed"),
    "oven": ("Oven", "farming", "coal", "baking bread"),
    "loom": ("Loom", "farming", None, "flax into linen, yarn into cloth"),
    "spinning_wheel": ("Spinning wheel", "husbandry", None, "wool into yarn"),
    "churn": ("Butter churn", "husbandry", None, "milk into butter"),
    "cheese_press": ("Cheese press", "husbandry", None, "milk into cheese"),
    "tanning_rack": ("Tanning rack", "husbandry", None, "hides into leather"),
    "apothecary_bench": ("Apothecary's bench", "herbalism", None, "grinding herbs and brewing potions"),
    "alembic": ("Alembic", "herbalism", "coal", "distilling the stronger draughts"),
    "drying_rack": ("Drying rack", "herbalism", None, "drying herbs for salves"),
    "healer_table": ("Healer's table", "healing", None, "making bandages, splints and kits"),
    "healer_cot": ("Healer's cot", "healing", None, "where a healer treats the hurt and the sick"),
}


def _c(inputs, outputs, station, skill, lv=1, time=4.0, xp=10, tool=None):
    return {"inputs": inputs, "outputs": outputs, "station": station, "skill": skill, "level": lv, "time": time,
            "xp": xp, "tool": tool}


RECIPES = {
    # smithing
    "smelt_copper": _c({"copper_ore": 2, "coal": 1}, {"copper_bar": 1}, "smelter", "smithing", 1, 5.0, 12),
    "smelt_bronze": _c({"copper_ore": 1, "tin_ore": 1, "coal": 1}, {"bronze_bar": 1}, "smelter", "smithing", 3, 6.0,
                       16),
    "smelt_iron": _c({"iron_ore": 2, "coal": 1}, {"iron_bar": 1}, "smelter", "smithing", 6, 6.0, 20),
    "smelt_steel": _c({"iron_bar": 1, "coal": 2}, {"steel_bar": 1}, "smelter", "smithing", 12, 8.0, 32),
    "smelt_silver": _c({"silver_ore": 2, "coal": 1}, {"silver_bar": 1}, "smelter", "smithing", 12, 7.0, 30),
    "smelt_gold": _c({"gold_ore": 2, "coal": 1}, {"gold_bar": 1}, "smelter", "smithing", 18, 8.0, 45),
    "fire_bricks": _c({"clay": 2, "coal": 1}, {"brick": 3}, "forge", "smithing", 1, 5.0, 8),
    "forge_nails": _c({"iron_bar": 1}, {"nails": 10}, "anvil", "smithing", 6, 4.0, 14, "smith_hammer"),
    "forge_horseshoe": _c({"iron_bar": 1}, {"horseshoe": 2}, "anvil", "smithing", 7, 5.0, 16, "smith_hammer"),
    "forge_tool_head": _c({"bronze_bar": 1}, {"tool_head": 1}, "anvil", "smithing", 4, 5.0, 16, "smith_hammer"),
    "forge_blade_blank": _c({"steel_bar": 2}, {"blade_blank": 1}, "anvil", "smithing", 14, 8.0, 40, "smith_hammer"),
    "cut_gem": _c({"rough_gem": 1}, {"cut_gem": 1}, "grindstone", "smithing", 20, 10.0, 60),
    # tools at the workbench (their models are items/tool)
    "make_pickaxe": _c({"tool_head": 1, "stone": 1}, {"pickaxe": 1}, "workbench", "smithing", 4, 4.0, 10),
    "make_hoe": _c({"tool_head": 1}, {"hoe": 1}, "workbench", "smithing", 4, 4.0, 10),
    "make_shears": _c({"iron_bar": 1}, {"shears": 1}, "workbench", "smithing", 6, 4.0, 12),
    # farming
    "mill_flour": _c({"wheat": 3}, {"flour": 1}, "mill", "farming", 1, 4.0, 6),
    "mill_feed": _c({"wheat": 1, "carrot": 1}, {"feed": 3}, "mill", "farming", 1, 3.0, 4),
    "bake_bread": _c({"flour": 1, "egg": 1}, {"bread": 2}, "oven", "farming", 3, 6.0, 10),
    "weave_linen": _c({"flax": 3}, {"linen": 1}, "loom", "farming", 5, 6.0, 12),
    # husbandry
    "spin_yarn": _c({"wool": 2}, {"yarn": 1}, "spinning_wheel", "husbandry", 2, 4.0, 8),
    "churn_butter": _c({"milk": 2}, {"butter": 1}, "churn", "husbandry", 1, 5.0, 8),
    "press_cheese": _c({"milk": 3}, {"cheese": 1}, "cheese_press", "husbandry", 4, 8.0, 14),
    "tan_leather": _c({"hide": 1}, {"leather": 1}, "tanning_rack", "husbandry", 5, 10.0, 16),
    # herbalism
    "brew_health": _c({"redleaf": 2, "vial": 1}, {"health_potion": 1}, "apothecary_bench", "herbalism", 1, 5.0, 12,
                      "mortar"),
    "brew_mana": _c({"bluecap": 2, "vial": 1}, {"mana_potion": 1}, "apothecary_bench", "herbalism", 4, 5.0, 14,
                    "mortar"),
    "brew_antidote": _c({"bitterroot": 1, "redleaf": 1, "vial": 1}, {"antidote": 1}, "apothecary_bench",
                        "herbalism", 8, 6.0, 18, "mortar"),
    "distil_warming": _c({"emberbloom": 1, "bitterroot": 1, "vial": 1}, {"warming_draught": 1}, "alembic",
                         "herbalism", 20, 10.0, 40),
    "distil_tonic": _c({"moonpetal": 2, "bluecap": 1, "vial": 1}, {"tonic": 1}, "alembic", "herbalism", 14, 10.0,
                       32),
    "blow_vial": _c({"stone": 1, "coal": 1}, {"vial": 2}, "forge", "herbalism", 1, 4.0, 4),
    "mix_salve": _c({"redleaf": 1, "butter": 1}, {"salve": 2}, "drying_rack", "herbalism", 6, 6.0, 12),
    # healing
    "roll_bandages": _c({"linen": 1}, {"bandage": 3}, "healer_table", "healing", 1, 3.0, 8),
    "make_splint": _c({"linen": 1, "nails": 2}, {"splint": 1}, "healer_table", "healing", 4, 4.0, 10),
    "pack_healer_kit": _c({"bandage": 3, "salve": 2, "antidote": 1, "splint": 1}, {"healer_kit": 1}, "healer_table",
                          "healing", 12, 8.0, 30),
}
for _name, _d in RECIPES.items():
    for _n in list(_d["inputs"]) + list(_d["outputs"]):
        if _n not in RESOURCES and _n not in TOOLS:
            raise ValueError(f"recipe {_name!r} uses unknown {_n!r}")
    if _d["station"] not in STATIONS:
        raise ValueError(f"recipe {_name!r}: unknown station {_d['station']!r}")
del _name, _d, _n


def recipe(name):
    try:
        return RECIPES[name]
    except KeyError:
        raise ValueError(f"unknown recipe {name!r}") from None


def recipes(station=None, skill=None, makes=None, uses=None):
    """Recipe names filtered by station, skill, an output it makes or an input it uses."""
    return [n for n, r in RECIPES.items() if (station is None or r["station"] == station)
            and (skill is None or r["skill"] == skill) and (makes is None or makes in r["outputs"])
            and (uses is None or uses in r["inputs"])]


def value(name):
    """What a resource (or tool) is worth in coin."""
    if name in RESOURCES:
        return RESOURCES[name]["value"]
    if name in TOOLS:
        return 20
    raise ValueError(f"unknown resource {name!r}")


def label(name):
    """A resource's, tool's, skill's, station's, source's, crop's or animal's name for people."""
    if name in RESOURCES:
        return RESOURCES[name]["label"]
    if name in TOOLS:
        return TOOLS[name][2]
    if name in SKILLS:
        return SKILLS[name][0]
    if name in STATIONS:
        return STATIONS[name][0]
    if name in ANIMALS:
        return ANIMALS[name][0]
    return name.replace("_", " ").capitalize()


# --------------------------------------------------------------------------- shops

SHOPS = {  # profession: (what they sell, what they buy (kinds))
    "miner": (["pickaxe", "shovel", "coal", "stone", "clay"], ("ore", "gem", "stone", "fuel")),
    "blacksmith": (["smith_hammer", "tongs", "pickaxe", "hoe", "shears", "nails", "horseshoe", "iron_bar",
                    "bronze_bar"], ("ore", "bar", "part", "fuel")),
    "farmer": (["hoe", "watering_can", "sickle", "wheat_seed", "carrot_seed", "potato_seed", "flax_seed", "feed",
                "bread"], ("crop", "seed", "food")),
    "rancher": (["pitchfork", "shears", "milk_pail", "feed", "milk", "egg", "wool", "cheese"], ("animal", "food",
                                                                                                 "cloth")),
    "apothecary": (["mortar", "herb_knife", "vial", "health_potion", "mana_potion", "antidote", "redleaf"],
                   ("herb", "potion")),
    "healer": (["healer_bag", "bandage", "salve", "splint", "healer_kit"], ("medical", "cloth", "herb")),
}


def shop(profession, markup=1.5, buyback=0.4):
    """A profession's shop: {"sells": {item: price}, "buys": {kind: share of value paid}}."""
    if profession not in SHOPS:
        raise ValueError(f"unknown profession {profession!r}: use one of {sorted(SHOPS)}")
    sells, buys = SHOPS[profession]
    return {"sells": {n: max(1, int(round(value(n) * markup))) for n in sells}, "buys": {k: buyback for k in buys}}


# --------------------------------------------------------------------------- inventory and doing the work

class Inventory:
    """Counts of resources and tools, at most capacity distinct stacks (each stack holds a resource's
    "stack" of it). add() returns how many fitted."""

    def __init__(self, capacity=40, items=None):
        self.capacity = capacity
        self.items = {}
        for k, v in (items or {}).items():
            self.add(k, v)

    def _stack(self, name):
        return RESOURCES[name]["stack"] if name in RESOURCES else 1

    def stacks(self):
        return sum(math.ceil(n / self._stack(k)) for k, n in self.items.items() if n > 0)

    def room_for(self, name):
        """How many more of name fit."""
        st = self._stack(name)
        have = self.items.get(name, 0)
        free = self.capacity - self.stacks()
        partial = (-have) % st if have else 0
        return partial + max(0, free) * st

    def add(self, name, n=1):
        if name not in RESOURCES and name not in TOOLS:
            raise ValueError(f"unknown resource {name!r}")
        n = min(int(n), self.room_for(name))
        if n > 0:
            self.items[name] = self.items.get(name, 0) + n
        return max(0, n)

    def count(self, name):
        return self.items.get(name, 0)

    def has(self, needs):
        """Whether it holds every {name: count}."""
        return all(self.count(k) >= v for k, v in needs.items())

    def take(self, name, n=1):
        """Takes up to n; returns how many it took."""
        got = min(self.count(name), int(n))
        if got:
            self.items[name] -= got
            if not self.items[name]:
                del self.items[name]
        return got

    def can_craft(self, name, skills=None):
        r = recipe(name)
        if skills is not None and r["skill"] and skills.level(r["skill"]) < r["level"]:
            return False
        if r["tool"] and not self.count(r["tool"]):
            return False
        return self.has(r["inputs"])

    def craft(self, name, skills=None):
        """Makes a recipe once: takes its inputs, adds its outputs and gives its xp. False if it can't."""
        if not self.can_craft(name, skills):
            return False
        r = recipe(name)
        for k, v in r["inputs"].items():
            self.take(k, v)
        for k, v in r["outputs"].items():
            self.add(k, v)
        if skills is not None and r["skill"]:
            skills.add(r["skill"], r["xp"])
        return True

    def worth(self):
        return sum(value(k) * n for k, n in self.items.items())

    def to_dict(self):
        return {"capacity": self.capacity, "items": dict(self.items)}

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("capacity", 40), d.get("items"))


def gather(source, skills=None, rng=None, tool=None):
    """What breaking or picking a source once gives: {resource: count}; {} if the tool or the skill
    falls short. Higher skill gives a little more. Gives the skill its xp."""
    import random
    s = SOURCES[source]
    if s["tool"] and tool != s["tool"]:
        return {}
    lv = skills.level(s["skill"]) if skills is not None else 1
    if lv < s["level"]:
        return {}
    rng = rng or random.Random()
    bonus = (lv - s["level"]) / MAX_LEVEL
    out = {}
    for k, (lo, hi) in s["yields"].items():
        n = rng.randint(lo, hi) + (1 if rng.random() < bonus * 0.5 else 0)
        if n > 0:
            out[k] = n
    for k, p in SOURCE_RARE.get(source, {}).items():
        if rng.random() < p * (1 + bonus):
            out[k] = out.get(k, 0) + 1
    if skills is not None:
        skills.add(s["skill"], s["xp"])
    return out


def hits(source, skills=None, tool_power=1.0):
    """Strokes it takes to break a source at a skill level (fewer as the skill grows)."""
    s = SOURCES[source]
    lv = skills.level(s["skill"]) if skills is not None else 1
    return max(1, int(math.ceil(s["hits"] / tool_power * (1.0 - 0.4 * (lv - 1) / MAX_LEVEL))))


# --------------------------------------------------------------------------- activities: clip and sound per action

# what a worker does, for games to animate and voice it: the character clip (figure.WORK_CLIPS),
# the sound played on each stroke (sfx.make name), and the loop to play while near (or None)
ACTIVITIES = {
    "mine": ("mine", "pick_rock", None),
    "break_rock": ("mine", "rock_break", None),
    "dig": ("hoe", "dig", None),
    "till": ("hoe", "dig", None),
    "plant": ("plant", "dig", None),
    "water": ("water", "pour", None),
    "harvest": ("plant", "harvest", None),
    "reap": ("hoe", "chop", None),
    "chop": ("hammer", "chop", None),
    "milk": ("milk", "milk", None),
    "shear": ("shear", "snip", None),
    "feed": ("plant", "harvest", None),
    "gather_herb": ("plant", "snip", None),
    "smelt": ("work", "bellows", "amb_forge"),
    "forge": ("hammer", "anvil", "amb_forge"),
    "quench": ("work", "quench", "amb_forge"),
    "sharpen": ("grind", "grind", None),
    "saw": ("push", "saw", None),
    "grind": ("grind", "grind", None),
    "brew": ("stir", "bubble", None),
    "pour": ("work", "pour", None),
    "bake": ("work", "bellows", "amb_fire"),
    "weave": ("work", "saw", None),
    "churn": ("stir", "bubble", None),
    "treat": ("tend", "heal", None),
    "bandage": ("tend", "page_turn", None),
    "carry": ("carry", None, None),
    "push": ("push", None, None),
}
_STATION_ACTIVITY = {"smelter": "smelt", "forge": "forge", "anvil": "forge", "grindstone": "sharpen",
                     "workbench": "saw", "mill": "grind", "oven": "bake", "loom": "weave", "spinning_wheel": "weave",
                     "churn": "churn", "cheese_press": "churn", "tanning_rack": "sharpen",
                     "apothecary_bench": "grind", "alembic": "brew", "drying_rack": "gather_herb",
                     "healer_table": "bandage", "healer_cot": "treat"}
SOURCE_ACTIVITY = {"rock": "mine", "herb": "gather_herb"}
ANIMAL_CALLS = {"dappled_cow": "moo", "woolback_sheep": "baa", "speckled_hen": "cluck", "tusked_hog": "snort",
                "shaggy_goat": ("baa", 1.35)}  # sfx name, or (name, pitch)


def activity(name):
    """{"clip", "sound", "loop"} for an activity, a station, a source (by its kind) or a recipe (by its station).
    Also gives "done": the sound when it finishes ("rock_break", "craft_done" or None)."""
    done = None
    if name in RECIPES:
        name, done = _STATION_ACTIVITY[RECIPES[name]["station"]], "craft_done"
    elif name in STATIONS:
        name, done = _STATION_ACTIVITY[name], "craft_done"
    elif name in SOURCES:
        kind = SOURCES[name]["kind"]
        name, done = SOURCE_ACTIVITY[kind], ("rock_break" if kind == "rock" else None)
    elif name in ANIMALS:
        tool = ANIMALS[name][2]
        name = {"milk_pail": "milk", "shears": "shear"}.get(tool, "feed")
    clip, sound, loop = ACTIVITIES[name]
    return {"clip": clip, "sound": sound, "loop": loop, "done": done}


def world_asset(name):
    """The work-kit asset that shows a source, crop, animal, station or a field in the world:
    (asset id, variant), e.g. ("work/rock", "iron_vein"). Build it with registry.build."""
    if name in SOURCES:
        return ("work/rock" if SOURCES[name]["kind"] == "rock" else "work/herb", name)
    if name in CROPS:
        return ("work/crop", name)
    if name in ANIMALS:
        return ("work/animal", name)
    if name in STATIONS:
        return ("work/station", name)
    if name == "field":
        return ("work/field", "plot")
    raise ValueError(f"{name!r} is not a source, crop, animal or station")


# --------------------------------------------------------------------------- icons

ICON_NAMES = list(SKILLS) + list(RESOURCES) + list(TOOLS)


def icon(name, size=32):
    """An RGBA icon (numpy uint8, size x size) for a skill, resource or tool: a drawn glyph in its colour."""
    from . import workicons
    return workicons.icon(name, size)


def icon_sheet(size=32, names=None, columns=16):
    """Every icon (or names) on one RGBA sheet: (image, {name: (x, y, w, h)})."""
    import numpy as np
    names = list(names or ICON_NAMES)
    rows = (len(names) + columns - 1) // columns
    sheet = np.zeros((rows * size, columns * size, 4), np.uint8)
    where = {}
    for k, n in enumerate(names):
        x, y = (k % columns) * size, (k // columns) * size
        sheet[y:y + size, x:x + size] = icon(n, size)
        where[n] = (x, y, size, size)
    return sheet, where
