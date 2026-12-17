"""RPG content: names, item stats with rarity and affixes, enemy stats, loot,
quests and NPC dialogue, all plain dicts (JSON-ready) tied to the items,
creatures and characters kits by asset id. Standard library only.

    from procibattle import rpg
    sword = rpg.item("longsword", level=5, rarity="rare", seed=2)
    wolf = rpg.enemy("dire_wolf", level=6)
    drop = rpg.loot(wolf["loot"], level=6, seed=9)
    job = rpg.quest(seed=4, level=3)
    smith = rpg.npc("blacksmith", seed=1, quest=job)
    smith["tree"]["start"]["options"]            # dialogue choices and their actions

Every function takes a seed, and the same arguments give the same result.
Items name their model as {"asset": "items/melee", "variant": "longsword"};
enemies as {"asset": "creatures/beast", "variant": "dire_wolf"}; NPCs as a
characters-kit variant.
"""

import random

# ---------------------------------------------------------------- names

CULTURES = {
    "common": (["Al", "Bren", "Cor", "Da", "Ed", "Fen", "Gar", "Hal", "Is", "Jor", "Kel", "Lin", "Mar", "Nel",
                "Os", "Per", "Ros", "Sam", "Tam", "Wil", "El", "An", "Bea", "Mae", "Ro", "Tes"],
               ["ric", "a", "wyn", "den", "mund", "ia", "on", "ard", "ella", "win", "ley", "ett", "ias", "mer"],
               ["Ash", "Black", "Brook", "Cobble", "Fair", "Green", "Hill", "Mill", "Stone", "Thorn", "Wood", "Hay",
                "Bright", "Oak", "Marsh", "Holt"],
               ["wood", "smith", "well", "ford", "field", "ley", "wright", "more", "dale", "by", "hollow", "croft"]),
    "elven": (["Ae", "Ela", "Fae", "Ili", "Lae", "Syl", "Tha", "Ny", "Cael", "Ere", "Lua", "Vae", "Ith"],
              ["riel", "wen", "thas", "nor", "lith", "sae", "dhel", "ian", "ara", "nil", "ven", "lis"],
              ["Silver", "Moon", "Star", "Dawn", "Willow", "Mist", "Leaf", "Sun", "Dusk", "River"],
              ["song", "shade", "whisper", "bough", "glade", "light", "brook", "veil", "wind"]),
    "dwarven": (["Bal", "Dur", "Gor", "Kar", "Mor", "Thr", "Bor", "Dag", "Hel", "Rur", "Bram", "Gun"],
                ["in", "ak", "im", "rik", "grim", "dun", "ok", "li", "da", "na", "dis", "rek"],
                ["Iron", "Stone", "Copper", "Deep", "Anvil", "Granite", "Ember", "Gold", "Coal", "Flint"],
                ["fist", "beard", "delve", "hammer", "forge", "shield", "vein", "helm", "brow"]),
    "orcish": (["Gr", "Ur", "Kr", "Mak", "Zug", "Thr", "Gor", "Rag", "Snag", "Bol", "Duk", "Yaz"],
               ["ukk", "ash", "og", "nak", "gul", "oth", "ar", "ub", "rak", "gash", "uz"],
               ["Skull", "Bone", "Blood", "Gut", "Tusk", "Rot", "Black", "Broken"],
               ["splitter", "biter", "crusher", "eater", "fang", "maw", "hide", "jaw"]),
}
EPITHETS = ["the Red", "the Cruel", "the Patient", "the Unbroken", "Ironhide", "the Grim", "the Hungry",
            "the Old", "Halfear", "the Mangler", "Oathbreaker", "the Pale", "the Restless", "Longtooth"]
TOWN_HEADS = ["Ash", "Bright", "Cold", "Elder", "Fair", "Green", "High", "Lake", "Mill", "Oak", "Raven", "Red",
              "Stone", "Thorn", "West", "Wolf", "Briar", "Marsh", "Iron", "Barley", "Hollow", "Swan", "Kings"]
TOWN_TAILS = ["ford", "bury", "wick", "ton", "stead", "field", "haven", "moor", "dale", "brook", "vale", "gate",
              "cross", "mere", "well", "hold"]
TAVERN_ADJ = ["Drunken", "Golden", "Sleeping", "Rusty", "Laughing", "Crooked", "Silver", "Wandering", "Lucky",
              "Hungry", "Weary", "Merry", "Blind", "Jolly", "Three-Legged", "Singing"]
TAVERN_NOUN = ["Goose", "Stag", "Boar", "Lantern", "Barrel", "Dragon", "Fox", "Kettle", "Anchor", "Wheel",
               "Badger", "Crow", "Tankard", "Pig", "Hound", "Owl"]
DUNGEON_ADJ = ["Sunken", "Forgotten", "Whispering", "Black", "Drowned", "Howling", "Hollow", "Shattered",
               "Silent", "Weeping", "Crimson", "Buried"]
DUNGEON_NOUN = ["Crypt", "Halls", "Deep", "Vault", "Warrens", "Pit", "Catacombs", "Barrow", "Mine", "Caverns",
                "Keep", "Sanctum"]
REGION_ADJ = ["Grey", "Wild", "Thorny", "Misty", "Broken", "Golden", "Bleak", "Green", "Northern", "Ember",
              "Whispering", "High"]
REGION_NOUN = ["Woods", "Marches", "Downs", "Fells", "Wastes", "Moors", "Reach", "Hills", "Fen", "Weald", "Coast"]
LEGEND_HEADS = ["Dawn", "Storm", "Frost", "Ember", "Night", "Grave", "Star", "Oath", "Soul", "Wolf", "Thunder",
                "Ash", "Moon", "Blood", "Iron", "Doom", "Sun", "Shadow"]
LEGEND_TAILS = ["breaker", "fang", "bane", "edge", "song", "reaver", "cleaver", "brand", "caller", "ward",
                "whisper", "fall", "bringer", "keeper"]


def _rng(*key):
    return random.Random("-".join(str(k) for k in key))


def person(seed=0, culture="common", surname=True):
    """A person's name in a CULTURES style."""
    heads, tails, fam_heads, fam_tails = CULTURES[culture]
    r = _rng("person", culture, seed)
    first = r.choice(heads) + r.choice(tails)
    if not surname:
        return first
    head = r.choice(fam_heads)
    tail = r.choice([t for t in fam_tails if t not in head.lower()])  # no Woodwood
    return f"{first} {head}{tail}"


def town(seed=0):
    r = _rng("town", seed)
    head, tail = r.choice(TOWN_HEADS), r.choice(TOWN_TAILS)
    return head + (tail[1:] if head[-1] == tail[0] else tail)


def tavern(seed=0):
    r = _rng("tavern", seed)
    return f"The {r.choice(TAVERN_ADJ)} {r.choice(TAVERN_NOUN)}"


def dungeon(seed=0):
    r = _rng("dungeon", seed)
    if r.random() < 0.5:
        return f"the {r.choice(DUNGEON_ADJ)} {r.choice(DUNGEON_NOUN)}"
    return f"{town(seed + 7919)} {r.choice(DUNGEON_NOUN)}"


def region(seed=0):
    r = _rng("region", seed)
    return f"the {r.choice(REGION_ADJ)} {r.choice(REGION_NOUN)}"


def legend(seed=0):
    """A name for a legendary item: Stormbrand, Gravewhisper..."""
    r = _rng("legend", seed)
    return r.choice(LEGEND_HEADS) + r.choice(LEGEND_TAILS)


# ---------------------------------------------------------------- items

# rarity: colour (UI text), number of affixes, value multiplier, drop weight
RARITIES = {
    "common": dict(colour=(200, 200, 200), affixes=0, value=1.0, weight=60),
    "uncommon": dict(colour=(90, 200, 90), affixes=1, value=1.4, weight=25),
    "rare": dict(colour=(80, 140, 240), affixes=2, value=2.0, weight=10),
    "epic": dict(colour=(170, 90, 220), affixes=3, value=3.2, weight=4),
    "legendary": dict(colour=(240, 160, 40), affixes=4, value=5.0, weight=1),
}
SETTINGS = ["fantasy", "western", "modern", "cyber"]
F, W, M, C = "fantasy", "western", "modern", "cyber"

#  melee: damage (min, max), attacks per second, reach (m), hands, damage type
MELEE = {
    "sword": ((6, 10), 1.2, 1.4, 1, "slash", {F}), "longsword": ((8, 13), 1.0, 1.6, 1, "slash", {F}),
    "greatsword": ((12, 20), 0.75, 2.0, 2, "slash", {F}), "dagger": ((3, 6), 1.8, 0.9, 1, "pierce", {F, W, M}),
    "katana": ((8, 12), 1.15, 1.6, 2, "slash", {F, C}), "scimitar": ((7, 11), 1.2, 1.4, 1, "slash", {F}),
    "axe": ((7, 12), 1.0, 1.3, 1, "slash", {F, W}), "battleaxe": ((13, 21), 0.7, 1.8, 2, "slash", {F}),
    "mace": ((8, 12), 0.95, 1.3, 1, "blunt", {F}), "warhammer": ((14, 22), 0.65, 1.8, 2, "blunt", {F}),
    "spear": ((8, 13), 1.0, 2.5, 2, "pierce", {F}), "halberd": ((13, 20), 0.75, 2.8, 2, "slash", {F}),
    "club": ((5, 8), 1.0, 1.2, 1, "blunt", {F, W}), "baton": ((4, 7), 1.3, 1.0, 1, "blunt", {M, C}),
    "energy_blade": ((10, 15), 1.3, 1.5, 1, "energy", {C}),
}
#  ranged: damage, shots per second, range (m), hands, damage type, magazine (0: single shot)
RANGED = {
    "shortbow": ((5, 9), 1.2, 25, 2, "pierce", 0, {F}), "longbow": ((8, 13), 0.8, 40, 2, "pierce", 0, {F}),
    "crossbow": ((12, 16), 0.5, 35, 2, "pierce", 0, {F}), "revolver": ((10, 14), 1.5, 30, 1, "pierce", 6, {W}),
    "pistol": ((8, 12), 2.0, 25, 1, "pierce", 12, {M}), "rifle": ((18, 26), 0.8, 80, 2, "pierce", 5, {W, M}),
    "shotgun": ((20, 36), 0.7, 12, 2, "pierce", 2, {W, M}), "smg": ((5, 8), 8.0, 20, 2, "pierce", 30, {M, C}),
    "smart_pistol": ((9, 13), 2.2, 30, 1, "energy", 15, {C}),
}
#  magic: spell power, melee damage, hands
MAGIC = {
    "staff": (8, (3, 6), 2), "gnarled_staff": (10, (3, 6), 2), "crystal_staff": (14, (2, 5), 2),
    "wand": (6, (1, 2), 1), "orb": (9, (1, 2), 1), "tome": (12, (1, 2), 1),
}
#  shields: armour, block chance
SHIELDS = {
    "round": (4, 0.25, {F}), "kite": (6, 0.3, {F}), "heater": (5, 0.28, {F}), "tower": (9, 0.4, {F}),
    "buckler": (2, 0.18, {F}), "riot": (8, 0.35, {M}), "energy": (7, 0.4, {C}),
}
#  headwear: armour, spell power
HEADWEAR = {
    "nasal_helm": (3, 0, {F}), "great_helm": (5, 0, {F}), "horned_helm": (4, 0, {F}), "circlet": (1, 3, {F}),
    "hood": (1, 0, {F}), "wizard_hat": (1, 4, {F}), "cowboy_hat": (1, 0, {W}), "hard_hat": (2, 0, {M}),
    "police_cap": (1, 0, {M}), "headset": (0, 2, {C}), "visor": (2, 1, {C}), "goggles": (1, 0, {W, M, C}),
}
#  consumables: effect, amount, seconds (0: instant)
CONSUMABLES = {
    "health_potion": ("heal", 50, 0, {F}), "mana_potion": ("mana", 40, 0, {F}), "elixir": ("all_stats", 2, 120, {F}),
    "poison": ("coat_poison", 5, 6, {F}), "bread": ("heal", 10, 0, {F, W}), "apple": ("heal", 5, 0, {F, W, M}),
    "cheese": ("heal", 8, 0, {F, W}), "ham": ("heal", 20, 0, {F, W}), "scroll": ("spell", 1, 0, {F}),
    "book": ("xp", 50, 0, {F, W, M}), "bottle": ("heal", 5, 0, {W}), "medkit": ("heal", 60, 0, {M, C}),
    "stim": ("haste", 30, 15, {M, C}), "ration": ("heal", 25, 0, {M, C}),
}
# base values of consumables whose amount isn't points of health, mana or xp (the rest: 3 + amount * 0.6)
CONSUMABLE_VALUES = {"elixir": 90, "scroll": 40, "poison": 18, "stim": 35}
#  treasure: value in gold
TREASURE = {
    "coin": (1, {F, W}), "coin_stack": (10, {F, W}), "coin_pile": (50, {F, W}), "gem": (80, {F, W, M, C}),
    "gold_bar": (120, {F, W}), "ring": (60, {F, W, M}), "crown": (400, {F}), "goblet": (90, {F}),
    "key": (0, {F, W, M}), "idol": (250, {F}), "data_chip": (70, {C}),
}
#  tools: what they do, how much, hands
TOOLS = {
    "torch": ("light_radius", 8.0, 1, {F, W}), "lantern": ("light_radius", 12.0, 1, {F, W}),
    "pickaxe": ("mining", 1.0, 2, {F, W, M}), "shovel": ("digging", 1.0, 2, {F, W, M}),
    "hammer": ("repair", 1.0, 1, {F, W, M}), "smith_hammer": ("smithing", 1.0, 1, {F}),
    "wrench": ("repair", 1.0, 1, {M, C}), "saw": ("woodcutting", 1.0, 1, {F, W, M}),
    "pitchfork": ("farming", 1.0, 2, {F, W}), "fishing_rod": ("fishing", 1.0, 2, {F, W, M}),
    "frying_pan": ("cooking", 1.0, 1, {F, W, M}), "broom": ("sweeping", 1.0, 2, {F, W, M}),
}
SPELLS = ["firebolt", "frost_nova", "heal", "lightning", "shield", "blink", "light", "summon_wisp"]

#  affix: (name, stat, per-level amount at level 1, which categories may roll it)
PREFIXES = [
    ("Keen", "crit_chance", 0.03, {"melee", "ranged"}), ("Heavy", "damage_pct", 0.12, {"melee"}),
    ("Swift", "speed_pct", 0.08, {"melee", "ranged"}), ("Flaming", "fire_damage", 3, {"melee", "ranged", "magic"}),
    ("Frozen", "cold_damage", 3, {"melee", "ranged", "magic"}), ("Venomous", "poison_damage", 2, {"melee", "ranged"}),
    ("Vampiric", "life_steal", 0.03, {"melee"}), ("Blessed", "vs_undead_pct", 0.25, {"melee", "magic"}),
    ("Sturdy", "armour", 2, {"shield", "headwear"}), ("Arcane", "spell_power", 2, {"magic", "headwear"}),
    ("Gleaming", "value_pct", 0.3, {"treasure"}), ("Precise", "range_pct", 0.15, {"ranged"}),
]
SUFFIXES = [
    ("of the Bear", "strength", 1, {"melee", "shield", "headwear", "treasure"}),
    ("of the Fox", "dexterity", 1, {"melee", "ranged", "headwear", "treasure"}),
    ("of Wisdom", "intellect", 1, {"magic", "headwear", "treasure"}),
    ("of Vigour", "max_health", 6, {"shield", "headwear", "treasure", "melee"}),
    ("of Haste", "move_speed_pct", 0.04, {"headwear", "treasure", "ranged"}),
    ("of Warding", "block_pct", 0.04, {"shield"}), ("of Thorns", "reflect", 2, {"shield"}),
    ("of the Moon", "mana_regen", 0.5, {"magic", "treasure"}),
    ("of Slaying", "vs_beasts_pct", 0.25, {"melee", "ranged"}),
]


def _base(variant):
    """(category, asset id, settings) of an item variant."""
    for cat, table, asset in (("melee", MELEE, "items/melee"), ("ranged", RANGED, "items/ranged"),
                              ("magic", MAGIC, "items/magic"), ("shield", SHIELDS, "items/shield"),
                              ("headwear", HEADWEAR, "items/headwear"), ("consumable", CONSUMABLES, "items/consumable"),
                              ("tool", TOOLS, "items/tool"),
                              ("treasure", TREASURE, "items/treasure")):
        if variant in table:
            entry = table[variant]
            settings = {F} if cat == "magic" else entry[-1]
            return cat, asset, settings
    raise KeyError(f"no item stats for {variant!r}")


def item_variants(category=None, setting=None):
    """Every item variant with stats, optionally of one category and setting."""
    out = []
    for table in (MELEE, RANGED, MAGIC, SHIELDS, HEADWEAR, CONSUMABLES, TOOLS, TREASURE):
        for v in table:
            cat, _, settings = _base(v)
            if (category is None or cat == category) and (setting is None or setting in settings):
                out.append(v)
    return out


def _title(variant):
    return variant.replace("_", " ").title()


def _scale(level):
    return 1.0 + 0.1 * (level - 1)


def _roll_rarity(r, luck=0.0):
    weights = [spec["weight"] * (1.0 + luck) ** i for i, spec in enumerate(RARITIES.values())]
    return r.choices(list(RARITIES), weights)[0]


def item(variant, level=1, rarity=None, seed=0, luck=0.0):
    """One item: its model, stats scaled by level, and affixes by rarity."""
    r = _rng("item", variant, level, rarity, seed)
    cat, asset, settings = _base(variant)
    if cat in ("consumable", "tool") or variant in ("key", "coin", "coin_stack", "coin_pile"):
        rarity = "common"
    rarity = rarity or _roll_rarity(r, luck)
    k = _scale(level)
    stats = {}
    value = 10.0
    if cat == "melee":
        (lo, hi), rate, reach, hands, dtype, _ = MELEE[variant]
        stats = dict(damage=[round(lo * k), round(hi * k)], attack_rate=rate, reach=reach, hands=hands,
                     damage_type=dtype)
        value = (lo + hi) * rate * 3
    elif cat == "ranged":
        (lo, hi), rate, rng_m, hands, dtype, mag, _ = RANGED[variant]
        stats = dict(damage=[round(lo * k), round(hi * k)], attack_rate=rate, range=rng_m, hands=hands,
                     damage_type=dtype, magazine=mag)
        value = (lo + hi) * min(rate, 3.0) * 3
    elif cat == "magic":
        power, (lo, hi), hands = MAGIC[variant]
        stats = dict(spell_power=round(power * k), damage=[round(lo * k), round(hi * k)], hands=hands,
                     damage_type="blunt", spell=r.choice(SPELLS))
        value = power * 5
    elif cat == "shield":
        armour, block, _ = SHIELDS[variant]
        stats = dict(armour=round(armour * k), block_chance=block, hands=1)
        value = armour * 6
    elif cat == "headwear":
        armour, power, _ = HEADWEAR[variant]
        stats = dict(armour=round(armour * k), slot="head")
        if power:
            stats["spell_power"] = round(power * k)
        value = 4 + (armour + power) * 6
    elif cat == "consumable":
        effect, amount, secs, _ = CONSUMABLES[variant]
        stats = dict(effect=effect, amount=round(amount * k) if effect in ("heal", "mana", "xp") else amount,
                     seconds=secs, stack=20)
        if effect == "spell":
            stats["spell"] = r.choice(SPELLS)
        value = CONSUMABLE_VALUES.get(variant, 3 + amount * 0.6)
    elif cat == "tool":
        use, amount, hands, _ = TOOLS[variant]
        stats = {use: amount, "hands": hands}
        if use == "light_radius":
            stats["seconds"] = 600 if variant == "torch" else 0
        value = 2 if variant == "torch" else 12
    elif cat == "treasure":
        value = TREASURE[variant][0]
        stats = dict(stack=99 if variant.startswith("coin") else 1)
    affixes = []
    if cat not in ("consumable", "tool"):
        pre = [a for a in PREFIXES if cat in a[3]]
        suf = [a for a in SUFFIXES if cat in a[3]]
        n = RARITIES[rarity]["affixes"]
        picks = r.sample(pre, min(len(pre), (n + 1) // 2)) + r.sample(suf, min(len(suf), n // 2))
        for name, stat, amount, _ in picks[:n]:
            val = amount * k * r.uniform(0.8, 1.25)
            val = round(val, 3) if isinstance(amount, float) else max(1, round(val))
            affixes.append({"name": name, "stat": stat, "value": val})
            stats[stat] = stats.get(stat, 0) + val
    if rarity == "legendary":
        name = f"{legend(r.randrange(10 ** 6))}, {_title(variant)}"
    else:
        pre = next((a["name"] for a in affixes if not a["name"].startswith("of ")), "")
        suf = next((a["name"] for a in affixes if a["name"].startswith("of ")), "")
        name = " ".join(p for p in (pre, _title(variant), suf) if p)
    value = max(0, round(value * k * RARITIES[rarity]["value"] * (1 + 0.3 * len(affixes))))
    if variant.startswith("coin") or variant == "key":
        value = TREASURE[variant][0]
    return {"name": name, "variant": variant, "asset": asset, "category": cat, "level": level, "rarity": rarity,
            "colour": RARITIES[rarity]["colour"], "stats": stats, "affixes": affixes, "value": value,
            "weight": _WEIGHTS.get(cat, 0.5) * (2 if stats.get("hands") == 2 else 1), "settings": sorted(settings)}


_WEIGHTS = {"melee": 3.0, "ranged": 3.0, "magic": 2.0, "shield": 5.0, "headwear": 2.0, "consumable": 0.3,
            "tool": 1.5, "treasure": 0.1}


_STAND_IN = {"magic": "tool", "shield": "headwear"}   # for settings without magic or shields


def random_item(level=1, seed=0, category=None, setting="fantasy", luck=0.0):
    """Any item of a setting (and category), rolled at a level. A category
    the setting has nothing in (magic out west) gives its stand-in
    (_STAND_IN), else anything of the setting."""
    r = _rng("random_item", level, seed, category, setting)
    pool = item_variants(category, setting) or item_variants(_STAND_IN.get(category), setting) or \
        item_variants(None, setting)
    return item(r.choice(pool), level, None, r.randrange(10 ** 6), luck)


# ---------------------------------------------------------------- enemies

#  hp, damage (min, max), armour, attack rate, attack range (m), xp, tier,
#  behaviour, damage type, resist, weak, loot table
ENEMIES = {
    "wolf": (30, (4, 7), 1, 1.2, 1.2, 15, 1, "pack", "pierce", {}, {"fire"}, "beast"),
    "dire_wolf": (70, (9, 14), 3, 1.1, 1.5, 45, 3, "pack", "pierce", {}, {"fire"}, "beast"),
    "fox": (15, (2, 4), 0, 1.4, 1.0, 6, 1, "skittish", "pierce", {}, set(), "beast"),
    "boar": (55, (6, 10), 4, 0.8, 1.3, 25, 2, "charger", "pierce", {}, set(), "beast"),
    "bear": (130, (12, 18), 5, 0.7, 1.8, 70, 3, "territorial", "slash", {"cold"}, {"fire"}, "beast"),
    "great_cat": (85, (10, 15), 2, 1.3, 1.6, 55, 3, "ambush", "slash", {}, set(), "beast"),
    "giant_rat": (12, (2, 4), 0, 1.5, 0.9, 4, 1, "swarm", "pierce", {"poison"}, set(), "vermin"),
    "lizard": (40, (5, 8), 4, 1.0, 1.4, 20, 2, "ambush", "pierce", {}, {"cold"}, "beast"),
    "drake": (260, (18, 28), 10, 0.7, 3.0, 220, 4, "boss", "fire", {"fire"}, {"cold"}, "hoard"),
    "spider": (20, (3, 5), 1, 1.3, 1.0, 10, 1, "ambush", "poison", {"poison"}, {"fire"}, "bug"),
    "giant_spider": (95, (10, 16), 4, 1.0, 1.8, 65, 3, "ambush", "poison", {"poison"}, {"fire"}, "bug"),
    "scorpion": (50, (6, 10), 7, 1.0, 1.5, 30, 2, "territorial", "poison", {"poison"}, {"blunt"}, "bug"),
    "beetle": (45, (5, 8), 9, 0.8, 1.2, 25, 2, "territorial", "pierce", {"slash"}, {"blunt"}, "bug"),
    "bat": (10, (2, 3), 0, 1.6, 0.8, 5, 1, "swarm", "pierce", {}, set(), "vermin"),
    "giant_bat": (40, (5, 9), 1, 1.3, 1.2, 25, 2, "swarm", "pierce", {}, {"fire"}, "beast"),
    "crow": (8, (1, 3), 0, 1.5, 0.8, 4, 1, "skittish", "pierce", {}, set(), "vermin"),
    "slime": (25, (3, 5), 0, 0.8, 1.0, 10, 1, "slow", "acid", {"blunt"}, {"fire"}, "slime"),
    "slime_blue": (45, (5, 8), 0, 0.8, 1.0, 22, 2, "slow", "cold", {"blunt", "cold"}, {"fire"}, "slime"),
    "slime_purple": (80, (8, 13), 1, 0.8, 1.2, 50, 3, "slow", "poison", {"blunt", "poison"}, {"fire"}, "slime"),
    "ooze": (180, (12, 20), 2, 0.6, 1.6, 140, 4, "slow", "acid", {"blunt", "pierce"}, {"fire"}, "slime"),
    "skeleton": (28, (4, 7), 2, 1.0, 1.4, 14, 1, "aggressive", "slash", {"pierce", "poison"}, {"blunt", "holy"},
                 "undead"),
    "skeleton_warrior": (75, (9, 14), 6, 1.0, 1.6, 50, 3, "aggressive", "slash", {"pierce", "poison"},
                         {"blunt", "holy"}, "undead"),
    "skeleton_archer": (24, (5, 9), 1, 0.7, 25.0, 22, 2, "ranged", "pierce", {"pierce", "poison"}, {"blunt", "holy"},
                        "undead"),
    "zombie": (60, (6, 10), 1, 0.7, 1.3, 24, 2, "slow", "blunt", {"poison"}, {"fire", "holy"}, "undead"),
    "ghost": (55, (8, 12), 0, 0.9, 1.5, 55, 3, "haunting", "cold", {"slash", "pierce", "blunt", "poison"},
              {"holy", "fire"}, "spirit"),
    "goblin": (22, (3, 6), 1, 1.2, 1.3, 12, 1, "pack", "slash", {}, set(), "humanoid"),
    "goblin_archer": (18, (4, 7), 0, 0.8, 22.0, 15, 2, "ranged", "pierce", {}, set(), "humanoid"),
    "orc": (65, (8, 13), 4, 1.0, 1.6, 35, 2, "aggressive", "slash", {}, set(), "humanoid"),
    "orc_brute": (120, (13, 20), 6, 0.75, 1.9, 80, 3, "charger", "blunt", {}, set(), "humanoid"),
    "troll": (220, (16, 24), 5, 0.7, 2.2, 160, 4, "regenerating", "blunt", {"poison"}, {"fire"}, "brute"),
    "ogre": (260, (18, 28), 6, 0.6, 2.4, 180, 4, "charger", "blunt", {}, set(), "brute"),
    "stone": (160, (12, 18), 14, 0.6, 1.8, 110, 3, "guardian", "blunt", {"slash", "pierce", "poison", "fire"},
              {"blunt"}, "golem"),
    "mossy": (150, (11, 17), 11, 0.6, 1.8, 100, 3, "guardian", "blunt", {"pierce", "poison"}, {"fire", "slash"},
              "golem"),
    "ice": (190, (14, 21), 12, 0.6, 1.9, 150, 4, "guardian", "cold", {"cold", "pierce", "poison"}, {"fire", "blunt"},
            "golem"),
    "crystal": (210, (15, 24), 15, 0.6, 2.0, 190, 4, "guardian", "energy", {"slash", "pierce", "poison"},
                {"blunt"}, "golem"),
}
ENEMY_ASSET = {}
ENEMY_MODEL = {}  # variant -> {"asset", "variant", "seed", "params"} where the variant alone doesn't build it
for _plan, _names in (("beast", "wolf dire_wolf fox boar bear great_cat giant_rat lizard drake"),
                      ("bug", "spider giant_spider scorpion beetle"), ("flyer", "bat giant_bat crow"),
                      ("slime", "slime slime_blue slime_purple ooze"),
                      ("undead", "skeleton skeleton_warrior skeleton_archer zombie ghost"),
                      ("humanoid", "goblin goblin_archer orc orc_brute troll ogre"),
                      ("golem", "stone mossy ice crystal")):
    for _v in _names.split():
        ENEMY_ASSET[_v] = "creatures/" + _plan
TIER_LEVELS = {1: (1, 3), 2: (3, 6), 3: (6, 10), 4: (10, 20)}
#  human foes, played by characters-kit models: the same stats as ENEMIES, by setting
FOES = {
    "bandit": (28, (4, 7), 2, 1.1, 1.4, 14, 1, "pack", "slash", {}, set(), "humanoid"),
    "bandit_archer": (22, (4, 8), 1, 0.8, 22.0, 16, 2, "ranged", "pierce", {}, set(), "humanoid"),
    "brigand": (90, (10, 15), 5, 0.9, 1.8, 60, 3, "charger", "blunt", {}, set(), "brute"),
    "cultist": (35, (5, 9), 1, 0.9, 18.0, 24, 2, "ranged", "fire", {"fire"}, {"holy"}, "spirit"),
    "dark_knight": (150, (12, 19), 10, 0.9, 1.7, 120, 4, "aggressive", "slash", {"slash"}, {"holy"}, "elite"),
    "outlaw": (30, (5, 9), 1, 1.0, 20.0, 18, 1, "ranged", "pierce", {}, set(), "humanoid"),
    "desperado": (45, (6, 10), 2, 1.1, 1.4, 26, 2, "pack", "blunt", {}, set(), "humanoid"),
    "gunslinger": (70, (10, 15), 2, 1.3, 22.0, 60, 3, "ranged", "pierce", {}, set(), "elite"),
    "thug": (35, (4, 8), 1, 1.1, 1.3, 14, 1, "pack", "blunt", {}, set(), "humanoid"),
    "gunman": (45, (7, 12), 3, 1.0, 25.0, 30, 2, "ranged", "pierce", {}, set(), "humanoid"),
    "enforcer": (110, (10, 16), 8, 1.0, 1.7, 80, 3, "charger", "blunt", {"blunt"}, set(), "brute"),
    "ganger": (35, (5, 9), 1, 1.2, 1.4, 16, 1, "pack", "slash", {}, set(), "humanoid"),
    "netrunner": (30, (6, 11), 0, 0.8, 20.0, 30, 2, "ranged", "energy", {}, set(), "humanoid"),
    "street_samurai": (95, (11, 17), 4, 1.3, 1.7, 80, 3, "aggressive", "slash", {}, set(), "elite"),
    "corp_security": (120, (10, 16), 9, 1.0, 25.0, 100, 4, "ranged", "energy", {"pierce"}, {"energy"}, "elite"),
}
FOE_MODEL = {"bandit": ("fantasy", "rogue"), "bandit_archer": ("fantasy", "archer"),
             "brigand": ("fantasy", "barbarian"), "cultist": ("fantasy", "mage"), "dark_knight": ("fantasy", "knight"),
             "outlaw": ("western", "outlaw"),
             "desperado": ("western", "townsfolk"), "gunslinger": ("western", "cowboy"), "thug": ("modern", "worker"),
             "gunman": ("modern", "soldier"), "enforcer": ("modern", "athlete"), "ganger": ("cyber", "punk"),
             "netrunner": ("cyber", "netrunner"), "street_samurai": ("cyber", "street_samurai"),
             "corp_security": ("cyber", "enforcer")}
FOE_SETTING = {v: m[0] for v, m in FOE_MODEL.items()}
DISPLAY = {"stone": "Stone Golem", "mossy": "Mossy Golem", "ice": "Ice Golem", "crystal": "Crystal Golem",
           "slime_blue": "Frost Slime", "slime_purple": "Venom Slime"}
ELITE_TITLES = {
    "beast": ["Old {A}{B}", "{A}{B} the Elder"], "vermin": ["the {A} Queen", "King {A}{B}"],
    "bug": ["the {A} Matriarch", "{A}{B}"], "slime": ["the Gurgling {A}", "the {A} Mass"],
    "undead": ["{P} the Restless", "the Hollow {T}"], "spirit": ["the Weeping {T}", "{P} the Pale"],
    "humanoid": ["{O} {E}", "Warchief {O}"], "brute": ["{O} {E}", "Big {O}"],
    "golem": ["the {A} Sentinel", "the {A} Warden"],
    "hoard": ["{L} the Wyrm", "the {A} Drake"],
    "human": ["{P} {E}", "Captain {P}", "{P} the {A}"],
    "human_western": ["{P} \"{A}\" {S}", "Big {P}", "{P} {S}"],
    "human_modern": ["{P} {S}", "Boss {P}", "{P} \"the {A}\" {S}"],
    "human_cyber": ["{A}{B}", "{P} \"{A}{B}\" {S}", "Ghost {P}"],
}
_ELITE_A = ["Grey", "Iron", "Black", "Red", "Ash", "Frost", "Bone", "Scar", "Moss", "Deep", "Gloom", "Ember"]
_ELITE_B = ["muzzle", "fang", "claw", "back", "hide", "maw", "tooth", "eye"]
_ELITE_T = ["King", "Bride", "Knight", "Abbot", "Watcher", "Warden"]


def _elite_name(r, family, seed):
    pattern = r.choice(ELITE_TITLES[family])
    return pattern.format(A=r.choice(_ELITE_A), B=r.choice(_ELITE_B), T=r.choice(_ELITE_T),
                          P=person(seed, "common", surname=False), O=person(seed, "orcish", surname=False),
                          E=r.choice(EPITHETS), L=legend(seed), S=person(seed + 1, "common").split()[-1])


def enemy_variants(tier=None, level=None):
    """Creature variants with stats, optionally of one tier or suited to a level."""
    out = []
    for v, e in ENEMIES.items():
        lo, hi = TIER_LEVELS[e[6]]
        if (tier is None or e[6] == tier) and (level is None or lo <= level <= hi):
            out.append(v)
    return out


def foe_variants(setting=None, tier=None, level=None):
    """Human foes (FOES), optionally of one setting, tier or suited to a level."""
    out = []
    for v, e in FOES.items():
        lo, hi = TIER_LEVELS[e[6]]
        if (setting is None or FOE_SETTING[v] == setting) and (tier is None or e[6] == tier) and \
                (level is None or lo <= level <= hi):
            out.append(v)
    return out


def enemy(variant, level=None, elite=False, seed=0):
    """Stats for a creatures-kit variant, or a human foe (FOES), at a level
    (default: its tier's lowest). Elites are named, tougher and drop better
    loot. "model" names the asset and variant to build for it."""
    foe = variant in FOES
    hp, (lo, hi), armour, rate, reach, xp, tier, behaviour, dtype, resist, weak, table = \
        FOES[variant] if foe else ENEMIES[variant]
    level = TIER_LEVELS[tier][0] if level is None else level
    r = _rng("enemy", variant, level, elite, seed)
    k_hp, k_dmg = 1.0 + 0.25 * (level - 1), 1.0 + 0.12 * (level - 1)
    if elite:
        k_hp, k_dmg = k_hp * 2.5, k_dmg * 1.4
    if foe:
        family = "human" if FOE_SETTING[variant] == "fantasy" else "human_" + FOE_SETTING[variant]
        asset, model = "characters/" + FOE_MODEL[variant][0], FOE_MODEL[variant][1]
    else:
        family = table if table in ELITE_TITLES else ENEMY_ASSET[variant].split("/")[1]
        asset, model = ENEMY_ASSET[variant], variant
    if table == "elite":
        table = "humanoid"
    name = DISPLAY.get(variant, _title(variant))
    return {"name": _elite_name(r, family, seed) if elite else name, "kind": name, "variant": variant,
            "asset": asset, "model": dict(ENEMY_MODEL.get(variant) or {"asset": asset, "variant": model}),
            "level": level, "tier": tier, "elite": elite,
            "health": round(hp * k_hp), "damage": [round(lo * k_dmg), round(hi * k_dmg)], "armour": armour + level // 3,
            "attack_rate": rate, "attack_range": reach, "damage_type": dtype, "behaviour": behaviour,
            "resist": sorted(resist), "weak": sorted(weak),
            "xp": round(xp * (1.0 + 0.2 * (level - 1)) * (3 if elite else 1)),
            "loot": "elite" if elite and table not in ("hoard",) else table,
            "aggro_range": 6.0 if behaviour in ("skittish", "slow") else 12.0,
            "flees_below": 0.3 if behaviour in ("skittish", "pack") else 0.0}


# ---------------------------------------------------------------- loot

#  (weight, drop): "nothing", "gold", "item:<variant>", "category:<name>", "treasure"
LOOT_TABLES = {
    "beast": [(50, "nothing"), (40, "item:ham"), (10, "treasure")],
    "vermin": [(80, "nothing"), (15, "gold"), (5, "item:cheese")],
    "bug": [(70, "nothing"), (20, "item:poison"), (10, "treasure")],
    "slime": [(50, "nothing"), (30, "gold"), (15, "treasure"), (5, "category:magic")],
    "undead": [(30, "nothing"), (35, "gold"), (15, "category:melee"), (10, "category:shield"), (10, "treasure")],
    "spirit": [(30, "nothing"), (30, "gold"), (25, "treasure"), (15, "category:magic")],
    "humanoid": [(20, "nothing"), (40, "gold"), (15, "category:melee"), (10, "category:ranged"),
                 (10, "item:health_potion"), (5, "category:headwear")],
    "brute": [(10, "nothing"), (40, "gold"), (25, "category:melee"), (15, "treasure"), (10, "item:health_potion")],
    "golem": [(30, "nothing"), (50, "item:gem"), (20, "treasure")],
    "hoard": [(40, "gold"), (25, "treasure"), (20, "category:melee"), (15, "category:magic")],
    "elite": [(35, "gold"), (25, "category:melee"), (15, "category:ranged"), (10, "category:magic"),
              (10, "category:shield"), (5, "category:headwear")],
    "chest": [(40, "gold"), (20, "item:health_potion"), (10, "item:mana_potion"), (15, "treasure"),
              (10, "category:melee"), (5, "category:headwear")],
    "barrel": [(50, "nothing"), (20, "item:bread"), (15, "item:apple"), (10, "item:cheese"), (5, "gold")],
    "crate": [(40, "nothing"), (20, "item:bread"), (15, "item:health_potion"), (15, "gold"), (10, "item:torch")],
}
ROLLS = {"hoard": 5, "elite": 3, "chest": 3}  # drops per kill or opening (default 1)


def loot(table, level=1, seed=0, luck=0.0, setting="fantasy"):
    """What a kill or container drops: {"gold": n, "items": [item dicts]}."""
    r = _rng("loot", table, level, seed)
    gold, items = 0, []
    entries = LOOT_TABLES[table]
    for _ in range(ROLLS.get(table, 1)):
        drop = r.choices([e[1] for e in entries], [e[0] for e in entries])[0]
        s = r.randrange(10 ** 6)
        if drop == "gold":
            gold += r.randint(2, 8) * level
        elif drop == "treasure":
            pick = r.choice([v for v in item_variants("treasure", setting) if v != "key"])
            items.append(item(pick, level, None, s, luck))
        elif drop.startswith("item:"):
            items.append(item(drop[5:], level, None, s, luck))
        elif drop.startswith("category:"):
            items.append(random_item(level, s, drop[9:], setting, luck))
    return {"gold": gold, "items": items}


# ---------------------------------------------------------------- characters

#  hero classes for the characters kit's fantasy variants: health, mana, str, dex, int, starting kit
CLASSES = {
    "knight": (120, 20, 14, 9, 7, ["longsword", "kite", "great_helm"]),
    "guard": (110, 15, 12, 10, 8, ["spear", "round", "nasal_helm"]),
    "archer": (85, 25, 9, 15, 9, ["longbow", "dagger", "hood"]),
    "mage": (70, 100, 6, 9, 16, ["staff", "wizard_hat", "mana_potion"]),
    "rogue": (80, 30, 9, 16, 10, ["dagger", "shortbow", "hood"]),
    "cleric": (100, 70, 11, 8, 13, ["mace", "heater", "health_potion"]),
    "barbarian": (140, 10, 16, 11, 5, ["battleaxe", "horned_helm"]),
}


def xp_to_next(level):
    """Experience needed to go from `level` to the next."""
    return round(100 * level ** 1.5)


def hero(variant="knight", level=1):
    """Starting stats and kit for a fantasy class at a level."""
    hp, mana, st, dx, it, kit = CLASSES[variant]
    k = level - 1
    return {"class": variant, "asset": "characters/fantasy", "variant": variant, "level": level,
            "health": hp + k * hp // 10, "mana": mana + k * mana // 10,
            "strength": st + k * (st // 5), "dexterity": dx + k * (dx // 5), "intellect": it + k * (it // 5),
            "xp_to_next": xp_to_next(level),
            "kit": [item(v, level, "common", 0) for v in kit]}


# ---------------------------------------------------------------- quests

QUEST_TYPES = ["slay", "boss", "fetch", "deliver", "rescue", "explore"]
_FETCHABLE = ["idol", "goblet", "crown", "ring", "key", "tome"]
_DELIVERABLE = ["health_potion", "bread", "ham", "book", "scroll", "cheese"]
_HOOKS = {
    "slay": ["{they_cap} have been coming out of {place} at night.", "Travellers on the road to {place} keep "
             "going missing, and the tracks say {they}.", "We can't take the flock past {place} any more. "
             "Too many {they}."],
    "boss": ["Something leads them now: they call it {boss}. It lairs in {place}.", "{boss} has taken {place} "
             "for its own, and the others follow it."],
    "fetch": ["My family's {item} was buried with my grandfather in {place}. Grave robbers took it deeper.",
              "The {item} was lost when {place} fell. Bring it back and the town will remember you."],
    "deliver": ["{target} in {town2} is waiting on {count} {item}. I can't leave the shop.",
                "Take these {item} to {target} in {town2}, would you? The road isn't safe for me."],
    "rescue": ["My {kin}, {target}, went into {place} three days ago and never came out.",
               "{target} went looking for work in {place}. No word since."],
    "explore": ["Nobody has mapped {place} since the old wars. I'd pay for a look inside.",
                "Lights have been seen in {place}. Go and find out what's there."],
}
_TITLES = {"slay": ["Pest Control", "The Night Raiders", "Clearing the Road", "Thinning the Pack"],
           "boss": ["The {boss_short} Problem", "Head of the Beast", "A Name to Fear"],
           "fetch": ["The Lost {item_t}", "Heirloom", "What Was Taken"],
           "deliver": ["Special Delivery", "Supplies for {town2}", "A Favour"],
           "rescue": ["Missing", "Into the Dark", "No Word Since"],
           "explore": ["Uncharted", "Lights in the Dark", "A Look Inside"]}
_KIN = ["brother", "sister", "son", "daughter", "husband", "wife", "apprentice", "cousin"]


def _plural(name):
    if name.endswith("y") and not name.endswith("ey"):
        return name[:-1] + "ies"
    if name.endswith(("s", "x", "ch", "sh")):
        return name + "es"
    if name.endswith("f"):
        return name[:-1] + "ves"
    return name + "s"


def quest(seed=0, level=1, kind=None, giver=None, town_name=None):
    """A quest: title, text, objectives, rewards and the giver's lines."""
    r = _rng("quest", seed, level, kind)
    kind = kind or r.choice(QUEST_TYPES)
    giver = giver or person(r.randrange(10 ** 6))
    here = town_name or town(r.randrange(10 ** 6))
    place = dungeon(r.randrange(10 ** 6))
    foes = enemy_variants(level=level) or enemy_variants(tier=4)
    foe = r.choice(foes)
    foe_name = DISPLAY.get(foe, _title(foe))
    objectives, extra = [], {}
    if kind == "slay":
        count = r.randint(4, 9) if ENEMIES[foe][7] in ("swarm", "pack") else r.randint(2, 5)
        objectives.append({"type": "kill", "target": foe, "asset": ENEMY_ASSET[foe], "count": count, "place": place})
    elif kind == "boss":
        boss = enemy(foe, level + 1, elite=True, seed=r.randrange(10 ** 6))
        extra = {"boss": boss}
        objectives.append({"type": "kill", "target": foe, "asset": ENEMY_ASSET[foe], "count": 1, "place": place,
                           "elite": boss["name"]})
    elif kind == "fetch":
        thing = r.choice(_FETCHABLE)
        extra = {"item": item(thing, level, "rare" if thing != "key" else "common", r.randrange(10 ** 6))}
        objectives.append({"type": "find", "target": thing, "count": 1, "place": place})
        objectives.append({"type": "return", "target": giver, "count": 1, "place": here})
    elif kind == "deliver":
        thing, count = r.choice(_DELIVERABLE), r.randint(2, 6)
        extra = {"item": item(thing, level, "common", 0), "target": person(r.randrange(10 ** 6)),
                 "town2": town(r.randrange(10 ** 6))}
        objectives.append({"type": "deliver", "target": extra["target"], "item": thing, "count": count,
                           "place": extra["town2"]})
    elif kind == "rescue":
        extra = {"target": person(r.randrange(10 ** 6)), "kin": r.choice(_KIN)}
        objectives.append({"type": "find", "target": extra["target"], "count": 1, "place": place})
        objectives.append({"type": "escort", "target": extra["target"], "count": 1, "place": here})
    else:
        objectives.append({"type": "reach", "target": "deepest room", "count": 1, "place": place})
    words = dict(place=place, they=_plural(foe_name).lower(), they_cap=_plural(foe_name), town2=extra.get("town2", ""),
                 boss=extra.get("boss", {}).get("name", ""), boss_short=extra.get("boss", {}).get("kind", ""),
                 item=_plural(_title(extra["item"]["variant"]).lower()) if kind == "deliver" else
                 (_title(extra["item"]["variant"]).lower() if "item" in extra else ""),
                 item_t=_title(extra["item"]["variant"]) if "item" in extra else "",
                 target=extra.get("target", ""), kin=extra.get("kin", ""),
                 count=objectives[0]["count"])
    hook = r.choice(_HOOKS[kind]).format(**words)
    hook = hook[0].upper() + hook[1:]  # "the Ash Queen has..." starts a sentence
    title = r.choice(_TITLES[kind]).format(**words)
    gold = round((20 + 15 * level) * {"boss": 2.5, "rescue": 1.6, "fetch": 1.4}.get(kind, 1.0) * r.uniform(0.8, 1.2))
    xp = round(xp_to_next(level) * {"boss": 0.6, "rescue": 0.45, "fetch": 0.4}.get(kind, 0.3))
    rewards = {"gold": gold, "xp": xp, "items": []}
    if kind in ("boss", "rescue") or r.random() < 0.3:
        rewards["items"].append(random_item(level, r.randrange(10 ** 6), luck=0.5 if kind == "boss" else 0.0))
    first = objectives[0]
    summary = {"kill": f"Kill {first['count']} {_plural(foe_name).lower() if first['count'] > 1 else foe_name.lower()}"
                       f" in {place}" if kind == "slay" else f"Kill {words['boss']} in {place}",
               "find": f"Find {first['target'] if kind == 'rescue' else 'the ' + words['item']} in {place}",
               "deliver": f"Bring {first['count']} {words['item']} to {first['target']} in {first['place']}",
               "reach": f"Explore {place}"}[first["type"]]
    offer = f"{hook} {_ASKS[kind]} I can pay {gold} gold."
    return {"id": f"q{seed}_{kind}", "type": kind, "title": title, "level": level, "giver": giver, "town": here,
            "place": place, "summary": summary, "objectives": objectives, "rewards": rewards, **extra,
            "lines": {"offer": offer, "accept": r.choice(_ACCEPT), "decline": r.choice(_DECLINE),
                      "progress": r.choice(_PROGRESS).format(**words), "complete": r.choice(_COMPLETE)}}


_ASKS = {"slay": "Will you deal with them?", "boss": "Put an end to it.", "fetch": "Will you look for it?",
         "deliver": "Will you take them?", "rescue": "Please, find them.", "explore": "Will you go?"}
_ACCEPT = ["Thank you. Truly.", "Good. Don't get yourself killed.", "I knew you had the look of someone useful.",
           "Then go, and be careful."]
_DECLINE = ["I understand. Not everyone has the stomach for it.", "Pity. If you change your mind, I'll be here.",
            "Fine. I'll find someone braver."]
_PROGRESS = ["Any news from {place}?", "Still nothing? Please hurry.", "The longer we wait, the worse it gets."]
_COMPLETE = ["You did it! Here, as promised.", "I didn't think anyone would come back. Take this, you've earned it.",
             "The whole town owes you. Here's your reward."]


# ---------------------------------------------------------------- NPCs and dialogue

#  role: characters-kit variant, whether they trade, what they sell
ROLES = {
    "innkeeper": ("merchant", True, ["bread", "cheese", "ham", "apple", "bottle"]),
    "merchant": ("merchant", True, ["health_potion", "mana_potion", "torch", "scroll", "book"]),
    "blacksmith": ("blacksmith", True, ["sword", "axe", "mace", "spear", "round", "nasal_helm", "kite"]),
    "guard": ("guard", False, []),
    "priest": ("cleric", True, ["health_potion", "elixir", "scroll"]),
    "farmer": ("peasant", False, []),
    "mage": ("mage", True, ["wand", "staff", "orb", "tome", "mana_potion", "scroll"]),
    "hunter": ("archer", True, ["shortbow", "longbow", "dagger", "ham"]),
    "noble": ("knight", False, []),
    "beggar": ("peasant", False, []),
}
PERSONALITIES = ["cheerful", "gruff", "nervous", "pompous", "weary", "mysterious"]
_GREET = {
    "cheerful": ["Well met, friend! Welcome to {town}!", "Ah, a new face! Lovely day for it, isn't it?"],
    "gruff": ["What do you want?", "Hmph. Make it quick.", "You're blocking the light."],
    "nervous": ["Oh! You startled me. Can I... help you?", "Keep your voice down, please. Yes?"],
    "pompous": ["You are addressing {name}, I'll have you know.", "Mind the boots, they're new. Well?"],
    "weary": ["Another long day in {town}. What is it?", "Mm? Oh. Hello."],
    "mysterious": ["I wondered when you would come.", "The wind said a stranger would pass today."],
}
_FAREWELL = {
    "cheerful": ["Safe travels!", "Come back soon!"], "gruff": ["Off with you, then.", "Hmph."],
    "nervous": ["Be careful out there.", "Yes, yes, goodbye."], "pompous": ["You may go.", "Good day to you."],
    "weary": ["Take care.", "Mind how you go."], "mysterious": ["We will meet again.", "Walk in the light."],
}
_ROLE_LINES = {
    "innkeeper": ["Rooms are five silver, the stew's free if you don't ask what's in it.",
                  "Welcome to {tavern}. Sit anywhere that isn't sticky."],
    "merchant": ["Finest goods this side of {region}. Mostly.", "Everything's for sale, if the price is right."],
    "blacksmith": ["Mind the sparks. Need something sharpened?", "Good steel, honest prices. Take a look."],
    "guard": ["Keep your weapon sheathed inside the walls.", "Trouble from {dungeon} again. Keep your eyes open."],
    "priest": ["The light keeps watch over all who ask.", "If you're hurt, I can help. If you're cursed, I can try."],
    "farmer": ["Crops are poor this year. Something's eating them.", "Don't walk through the barley, please."],
    "mage": ["Don't touch anything. Especially the blue one.", "Magic is just patience, with sparks."],
    "hunter": ["Tracks near {dungeon} I've never seen before.", "The deer have all gone quiet in {region}."],
    "noble": ["The council will hear of this. Probably.", "Do you know who my father is?"],
    "beggar": ["Spare a coin for an old soldier?", "I see things, you know. Nobody looks at me."],
}
_RUMOURS = ["They say there's gold still buried under {dungeon}.", "Something big has been taking sheep near {region}.",
            "A stranger paid for a week at {tavern} in old coins. Very old coins.",
            "The well in {town} tastes of iron lately. Nobody knows why.",
            "Folk who go into {dungeon} come back... different. The ones who come back.",
            "There's a hermit in {region} who knows the old roads.",
            "The miller swears he saw lights moving in {dungeon}."]
_CULTURE_ODDS = [("common", 70), ("elven", 10), ("dwarven", 15), ("orcish", 5)]


# ---------------------------------------------------------------- alien folk
#  the intelligent races (procibattle.alien): how their townsfolk greet a visitor from the sky, talk shop,
#  gossip and say goodbye; what the visitor asks them; and the race's own food and medicine.
#  {town} is the place, {people} the species (alien.roster's name), {name} the speaker.
ALIEN_FOLK = {
    "furrian": dict(
        greet=["*sniffs* You smell of metal and far places, sky-walker. Welcome to {town}.",
               "A new scent in {town}! Come, come. The pack shares with guests.",
               "Ears up, everyone, a sky-walker. Easy, stranger. What brings you?",
               "Your fur is... missing. Are you ill, or do your kind grow that way?"],
        farewell=["Run well, sky-walker.", "May the wind carry you home.", "Keep your nose to the wind."],
        trade=["Good things from the den-makers. Trade fair, and the pack remembers.",
               "Claws, teeth and sticks that sting. What does a hunter need?"],
        life=["The hunt was good this moon. We eat well.", "The pups are loud today. It means good weather."],
        rumours=["The {people} hunters say something hunts them now, past the far ridge.",
                 "A fire fell from the sky before yours. Its den is still out there, cold.",
                 "The elder smells rain coming. Rain, and trouble."],
        ask=["What is this place?", "What news in {town}?", "Will you trade?", "Farewell."],
        thanks=["Hm.", "I hear you.", "Good."],
        goods=[("Honeyed haunch", "ham"), ("Moss poultice", "health_potion")]),
    "horror": dict(
        greet=["We see you, soft one. All of our eyes see you.",
               "{town} tastes your arrival. It is... pleasant.",
               "Do not stare at the walls. They stare back. You came to trade?",
               "Only one of you, in one body. How lonely that must be."],
        farewell=["Go. We will keep watching.", "Your shape will be remembered.", "Sleep well. If you sleep."],
        trade=["Grown things, bred things. The weapons bite back, sometimes. Do not mind it.",
               "We trade in what the deep gives up. Look, but do not touch the wet ones."],
        life=["The walls are singing tonight. You cannot hear it. Lucky.", "We are tending the brood. It is hungry."],
        rumours=["Something older than the {people} dreams under {town}. It is turning over.",
                 "The last sky-walker traded us their eyes. Good eyes. We still use them.",
                 "The pods to the east are opening early this year."],
        ask=["What is this place?", "What do you hear?", "Show me what you have.", "I should go."],
        thanks=["Yes.", "We understand.", "Mm."],
        goods=[("Pulsing gland", "health_potion"), ("Grub cake", "bread")]),
    "cybernetic": dict(
        greet=["Scan complete: unaugmented. We can fix that, sky-walker.",
               "Welcome to {town}. Your firmware looks very old.",
               "Flesh and wire, both are welcome here. Which are you?",
               "All meat? Brave. Come in."],
        farewell=["Stay patched.", "Sync again soon.", "Don't let your parts wear out."],
        trade=["Grafts, guns, good wiring. Everything here is tested. Mostly on me.",
               "Upgrades for flesh or metal. Pay in coin or trade."],
        life=["My left arm is new. Still learning its jokes.", "The network is slow today. Too many dreams on it."],
        rumours=["The relay on the hill keeps sending one word. Nobody agrees what it means.",
                 "A clan of {people} went all metal and stopped answering.",
                 "There's old hardware under {town}. Very old, and not ours."],
        ask=["What is this place?", "Any news on the network?", "Let me see your upgrades.", "Signing off."],
        thanks=["Logged.", "Copy that.", "Noted."],
        goods=[("Nanite shot", "health_potion"), ("Ration chip", "cheese")]),
    "robotic": dict(
        greet=["Greeting protocol seven. State your transaction.",
               "Organic visitor detected. Welcome to {town}. Please do not leak.",
               "Unit {name} online. Inventory available on request.",
               "Your design is inefficient. Your currency is acceptable."],
        farewell=["Session ended.", "Farewell protocol complete.", "Maintain your chassis, organic."],
        trade=["All goods certified. Warranty void if fired at this unit.",
               "Armaments matched to your frame class. Probability of satisfaction: high."],
        life=["This unit maintains the district. It is satisfying work.",
              "Cycle three of nine. All systems nominal."],
        rumours=["Sensor logs show an unregistered signal beyond {town}. Classification pending.",
                 "Three units walked into the old works. Zero units returned. Anomaly.",
                 "The {people} archive predicts a storm. Confidence: low. Concern: high."],
        ask=["Query: what is this place?", "Query: any reports?", "Query: inventory.", "End session."],
        thanks=["Acknowledged.", "Confirmed.", "Logged."],
        goods=[("Repair gel", "health_potion"), ("Charge cell", "elixir")]),
    "humanoid": dict(
        greet=["The {people} of {town} greet the star-traveller.",
               "Be welcome. Few come down from the sky, and fewer walk so politely.",
               "A visitor! Sit, sit. The tea will taste strange, but it will not harm you.",
               "Your hands, your face... so like ours, and so not."],
        farewell=["Go in light, star-traveller.", "The road remembers you.", "Come back with stories."],
        trade=["Fine work from our makers. A traveller should not walk unarmed.",
               "Honest goods, blessed at the temple. The swords, mostly."],
        life=["The harvest festival is soon. You should stay.", "My daughter wants to see your ship. Is it loud?"],
        rumours=["The old spire beyond {town} hums at night again.",
                 "The elders argue about you, sky-walker. Kindly, mostly.",
                 "A {people} caravan never came back from the plains."],
        ask=["What is this place?", "What news, friend?", "May I see your goods?", "Farewell."],
        thanks=["Just so.", "Truly.", "Indeed."],
        goods=[("Sun tonic", "health_potion"), ("Spiced bread", "bread")]),
}
ALIEN_RACES = list(ALIEN_FOLK)
#  traders who also sell weapons when an era is given (procibattle.gear)
ARMS_DEALERS = {"merchant", "blacksmith", "hunter"}


def alien_name(race, seed=0):
    """A townsperson's name in a race's tongue (robots carry a unit code too)."""
    from .names import Names
    from .settlement import NAME_STYLES
    r = _rng("alien-person", race, seed)
    word = Names(r.randrange(1 << 30), NAME_STYLES.get(race, "hard")).word().title()
    if race == "robotic":
        return f"{word[:2].upper()}-{r.randrange(2, 99)}"
    return word


def _alien_npc(role, seed, race, era, people, town_name, level, personality, model):
    if race not in ALIEN_FOLK:
        raise ValueError(f"unknown race {race!r}: use one of {ALIEN_RACES}")
    from . import gear
    folk = ALIEN_FOLK[race]
    r = _rng("alien-npc", race, role, seed)
    personality = personality or r.choice(PERSONALITIES)
    trades = ROLES.get(role, ("", False, []))[1] or role in ARMS_DEALERS
    name = alien_name(race, seed)
    if not town_name:
        from .names import Names
        from .settlement import NAME_STYLES
        town_name = Names(r.randrange(1 << 30), NAME_STYLES.get(race, "hard")).place()
    words = dict(name=name, town=town_name, people=people or "folk")
    lines = {"greeting": [t.format(**words) for t in folk["greet"]],
             "farewell": list(folk["farewell"]),
             "idle": [t.format(**words) for t in (folk["trade"] if trades else folk["life"])],
             "rumours": [t.format(**words) for t in r.sample(folk["rumours"], 2)]}
    what, news, wares, bye = (t.format(**words) for t in folk["ask"])
    ok = r.choice(folk["thanks"])
    start = {"text": r.choice(lines["greeting"]), "options": []}
    tree = {"start": start,
            "talk": {"text": r.choice(lines["idle"]), "options": [{"text": ok, "next": "start"}]},
            "rumour": {"text": lines["rumours"][0], "options": [{"text": ok, "next": "start"}]},
            "bye": {"text": r.choice(lines["farewell"]), "options": []}}
    start["options"].append({"text": what, "next": "talk"})
    start["options"].append({"text": news, "next": "rumour"})
    shop = []
    if trades:
        start["options"].append({"text": wares, "next": "start", "action": "open_shop"})
        for label, variant in folk["goods"]:
            good = item(variant, level, "common", seed)
            good.update(name=label, race=race)
            shop.append(good)
        if era is not None:
            shop += gear.stock(level, seed, gear.era_of(era), count=3 if role in ARMS_DEALERS else 1, race=race)
        for entry in shop:
            entry["price"] = max(1, round(entry["value"] * (1.4 if personality == "pompous" else 1.2)))
    start["options"].append({"text": bye, "next": "bye"})
    return {"name": name, "role": role, "personality": personality, "culture": race, "race": race,
            "era": era, "town": town_name, "asset": (model or {}).get("asset"), "variant": (model or {}).get(
                "variant"), "model": model, "lines": lines, "tree": tree, "shop": shop, "quest": None}


def npc(role="merchant", seed=0, personality=None, quest=None, town_name=None, level=1, race=None, era=None,
        people=None, model=None):
    """An NPC: name, look (characters-kit variant), lines and a dialogue tree. Pass a
    quest() to have them offer it. Tree nodes: {"text", "options": [{"text", "next",
    "action"}]}; next None ends the talk; actions: open_shop, accept_quest:<id>,
    decline_quest:<id>.

    era (a gear era, rpg setting or civ era) has traders stock procedural weapons
    (procibattle.gear) as well. race (one of ALIEN_RACES) makes them one of an alien
    people: their name in the race's tongue, their greetings, gossip and sales talk,
    the visitor's questions in their idiom and the race's own goods; people names
    the species in their lines, model is passed through as their look."""
    if race:
        return _alien_npc(role, seed, race, era, people, town_name, level, personality, model)
    r = _rng("npc", role, seed)
    variant, trades, stock = ROLES[role]
    personality = personality or r.choice(PERSONALITIES)
    culture = r.choices([c for c, _ in _CULTURE_ODDS], [w for _, w in _CULTURE_ODDS])[0]
    name = quest["giver"] if quest else person(r.randrange(10 ** 6), culture)
    here = town_name or (quest["town"] if quest else town(r.randrange(10 ** 6)))
    words = dict(name=name, town=here, tavern=tavern(seed), dungeon=dungeon(seed), region=region(seed))
    lines = {"greeting": [t.format(**words) for t in _GREET[personality]],
             "farewell": list(_FAREWELL[personality]),
             "idle": [t.format(**words) for t in _ROLE_LINES[role]],
             "rumours": [t.format(**words) for t in r.sample(_RUMOURS, 2)]}
    start = {"text": r.choice(lines["greeting"]), "options": []}
    tree = {"start": start,
            "talk": {"text": r.choice(lines["idle"]), "options": [{"text": "I see.", "next": "start"}]},
            "rumour": {"text": lines["rumours"][0], "options": [{"text": "Interesting.", "next": "start"}]},
            "bye": {"text": r.choice(lines["farewell"]), "options": []}}
    start["options"].append({"text": "What do you do here?", "next": "talk"})
    start["options"].append({"text": "Heard any rumours?", "next": "rumour"})
    shop = []
    if trades:
        start["options"].append({"text": "Show me your wares.", "next": "start", "action": "open_shop"})
        shop = [item(v, level, "common", seed) for v in stock]
        if era is not None and role in ARMS_DEALERS:
            from . import gear
            shop += gear.stock(level, seed, gear.era_of(era), count=3)
        for entry in shop:
            entry["price"] = max(1, round(entry["value"] * (1.4 if personality == "pompous" else 1.2)))
    if quest:
        qid = quest["id"]
        start["options"].insert(0, {"text": "You look troubled.", "next": "quest"})
        tree["quest"] = {"text": quest["lines"]["offer"],
                         "options": [{"text": "I'll do it.", "next": "accepted", "action": f"accept_quest:{qid}"},
                                     {"text": "Not now.", "next": "declined", "action": f"decline_quest:{qid}"}]}
        tree["accepted"] = {"text": quest["lines"]["accept"], "options": []}
        tree["declined"] = {"text": quest["lines"]["decline"], "options": [{"text": "Wait...", "next": "quest"}]}
        tree["progress"] = {"text": quest["lines"]["progress"], "options": []}
        tree["complete"] = {"text": quest["lines"]["complete"], "options": []}
    start["options"].append({"text": "Farewell.", "next": "bye"})
    return {"name": name, "role": role, "personality": personality, "culture": culture, "town": here,
            "asset": "characters/fantasy", "variant": variant, "lines": lines, "tree": tree, "shop": shop,
            "quest": quest["id"] if quest else None}


def village(seed=0, level=1, quests=3):
    """A small town's worth of content: name, tavern, nearby dungeon and region, its
    NPCs (some offering quests) and the quests."""
    r = _rng("village", seed)
    here = town(seed)
    roles = ["innkeeper", "blacksmith", "merchant", "guard", "priest", "farmer", "hunter", "mage", "noble", "beggar"]
    givers = r.sample(roles, min(quests, len(roles)))
    jobs, npcs = [], []
    for k, role in enumerate(roles):
        job = None
        if role in givers:
            job = quest(seed * 100 + k, level, giver=None, town_name=here)
            jobs.append(job)
        npcs.append(npc(role, seed * 100 + k, quest=job, town_name=here, level=level))
    return {"town": here, "tavern": tavern(seed), "dungeon": dungeon(seed), "region": region(seed),
            "level": level, "npcs": npcs, "quests": jobs}
