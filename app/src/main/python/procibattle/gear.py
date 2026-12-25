"""Procedural weapon loot for every era: a role (pistol, smg, rifle, shotgun,
sniper, launcher, melee) in an era (tribal bows and blowguns to sci-fi
blasters), made by one of a few manufacturers with their own habits, from
parts that trade one stat for another, with a rarity that sets how strong
it is, a chance of an element and, for legendaries, an effect of their own.

    from procibattle import gear
    gun = gear.roll("shotgun", era="western", level=8, rarity="epic", seed=3)
    gun["name"], gun["dps"]               # 'Quick Caustic Scattergun', 42.04
    gear.card(gun)                         # the lines a loot card shows
    gear.drop(level=8, seed=11, era="scifi")   # a random weapon, rarity rolled

Every roll is useful: its damage is set so that its damage per second lands
on its rarity's budget for its level (plus or minus 5%), whatever its parts
did to its rate of fire; rarities never overlap. Same arguments, same
weapon. The dict has the rpg.item() shape (name, category "weapon", rarity,
colour, stats, value) and names its model {"asset": "gear/weapon",
"variant": role, "seed", "params": {era, rarity, level}}; "viewmodel" names
the first-person arms that hold it ("fps/gear"). Standard library only.
"""

import random

from . import rpg

ERAS = ["tribal", "fantasy", "western", "modern", "cyber", "scifi"]
ROLES = ["pistol", "smg", "rifle", "shotgun", "sniper", "launcher", "melee"]
RARITIES = list(rpg.RARITIES)

#  what other words for an era mean here: rpg settings, civ eras and kits
ERA_ALIASES = {
    "prehistoric": "tribal", "stone": "tribal", "medieval": "fantasy", "town": "fantasy", "dungeon": "fantasy",
    "castle": "fantasy", "tomb": "fantasy", "arena": "fantasy", "characters": "fantasy", "items": "fantasy",
    "forest": "fantasy", "old_west": "western", "desert": "western", "city": "modern", "suburbs": "modern",
    "roads": "modern", "mall": "modern", "school": "modern", "sports": "modern", "emergency": "modern",
    "construction": "modern", "interiors": "modern", "walkable": "modern", "rts": "modern", "kitbash": "modern",
    "megablock": "cyber", "space": "scifi", "ship": "scifi", "spaceship": "scifi", "orbital": "scifi",
    "fleet": "scifi", "landing": "scifi", "alien": "scifi", "undersea": "scifi", "seabase": "scifi",
    "farming": "modern",
    # the settings of procibattle.regioneras
    "norse": "fantasy", "classical": "fantasy", "eastern": "fantasy", "bazaar": "fantasy", "gothic": "fantasy",
    "jungle": "tribal", "steampunk": "western", "wasteland": "modern",
}


def era_of(word, default="modern"):
    """The gear era for an era, rpg setting, civ era or kit name (or an asset id like "town/house")."""
    w = str(word or "").split("/")[0].lower()
    if w in ERAS:
        return w
    return ERA_ALIASES.get(w, default)


# ---------------------------------------------------------------- roles
#  rate (attacks/s), magazine, reload (s), spread (deg), range (m), projectile speed (m/s),
#  pellets, crit chance, crit multiplier, hands, splash radius (m), share of the DPS budget
ROLE_STATS = {
    "pistol": dict(rate=3.0, magazine=12, reload=1.4, spread=2.0, range=30.0, speed=45.0, pellets=1, crit=0.08,
                   crit_mult=2.0, hands=1, splash=0.0, share=0.85),
    "smg": dict(rate=9.0, magazine=32, reload=1.8, spread=4.5, range=22.0, speed=45.0, pellets=1, crit=0.05,
                crit_mult=1.6, hands=2, splash=0.0, share=1.0),
    "rifle": dict(rate=5.0, magazine=28, reload=2.2, spread=1.5, range=45.0, speed=60.0, pellets=1, crit=0.07,
                  crit_mult=1.8, hands=2, splash=0.0, share=1.0),
    "shotgun": dict(rate=1.2, magazine=6, reload=2.6, spread=9.0, range=14.0, speed=35.0, pellets=8, crit=0.05,
                    crit_mult=1.5, hands=2, splash=0.0, share=1.15),
    "sniper": dict(rate=0.8, magazine=5, reload=2.8, spread=0.3, range=90.0, speed=120.0, pellets=1, crit=0.2,
                   crit_mult=3.0, hands=2, splash=0.0, share=0.9),
    "launcher": dict(rate=0.6, magazine=3, reload=3.2, spread=1.5, range=50.0, speed=20.0, pellets=1, crit=0.02,
                     crit_mult=1.2, hands=2, splash=3.0, share=0.95),
    "melee": dict(rate=1.4, magazine=0, reload=0.0, spread=0.0, range=1.8, speed=0.0, pellets=1, crit=0.1,
                  crit_mult=2.0, hands=1, splash=0.0, share=1.25),
}

# ---------------------------------------------------------------- eras
#  what each role is in each era, and what it fires
ERA_TYPES = {
    "tribal": {"pistol": "Short Bow", "smg": "Blowgun", "rifle": "Hunting Bow", "shotgun": "Seed Spitter",
               "sniper": "Great Bow", "launcher": "Atlatl", "melee": "Spear"},
    "fantasy": {"pistol": "Hand Crossbow", "smg": "Repeating Crossbow", "rifle": "Recurve Bow",
                "shotgun": "Blunderbuss", "sniper": "Arbalest", "launcher": "Fire Staff", "melee": "Sword"},
    "western": {"pistol": "Revolver", "smg": "Carbine", "rifle": "Lever Rifle", "shotgun": "Scattergun",
                "sniper": "Buffalo Rifle", "launcher": "Powder Mortar", "melee": "Hatchet"},
    "modern": {"pistol": "Pistol", "smg": "SMG", "rifle": "Assault Rifle", "shotgun": "Shotgun",
               "sniper": "Sniper Rifle", "launcher": "Rocket Launcher", "melee": "Machete"},
    "cyber": {"pistol": "Smart Pistol", "smg": "Smart SMG", "rifle": "Pulse Rifle", "shotgun": "Flechette Gun",
              "sniper": "Railgun", "launcher": "Swarm Launcher", "melee": "Mono-blade"},
    "scifi": {"pistol": "Blaster", "smg": "Pulse Carbine", "rifle": "Plasma Rifle", "shotgun": "Scatter Blaster",
              "sniper": "Beam Lance", "launcher": "Plasma Cannon", "melee": "Energy Blade"},
}
#  the model family each (era, role) is built as (kits/gear.py) and held as (fps/gear)
FAMILY = {
    "tribal": {"pistol": "bow", "smg": "blowgun", "rifle": "longbow", "shotgun": "spitter", "sniper": "longbow",
               "launcher": "atlatl", "melee": "spear"},
    "fantasy": {"pistol": "crossbow", "smg": "crossbow", "rifle": "bow", "shotgun": "gun", "sniper": "crossbow",
                "launcher": "staff", "melee": "sword"},
}
PROJECTILE = {"tribal": "arrow", "fantasy": "bolt", "western": "bullet", "modern": "bullet", "cyber": "slug",
              "scifi": "plasma"}
#  era multipliers on the role's stats (older weapons fire slower from smaller magazines)
ERA_MODS = {
    "tribal": dict(rate=0.55, magazine=0.0, reload=1.0, speed=0.55, range=0.8, spread=1.3),
    "fantasy": dict(rate=0.65, magazine=0.25, reload=1.3, speed=0.65, range=0.9, spread=1.15),
    "western": dict(rate=0.8, magazine=0.5, reload=1.25, speed=0.85, range=0.95, spread=1.1),
    "modern": dict(),
    "cyber": dict(rate=1.1, magazine=1.2, reload=0.9, speed=1.1, spread=0.8),
    "scifi": dict(magazine=1.4, reload=0.85, speed=1.3, range=1.1),
}

# ---------------------------------------------------------------- manufacturers
#  invented makers, each with a habit; their name takes an era's form
MAKERS = {
    "halvard": dict(name="Halvard", habit="hits hard and fires slow",
                    mods=dict(rate=0.72, magazine=0.8, crit_mult=1.15), value=1.1,
                    accent=("paint_red", "cloth_red"), body=("plate_dark", "dark_wood")),
    "quessa": dict(name="Quessa", habit="accurate, with a sharp eye for weak spots",
                   mods=dict(spread=0.5, range=1.2, crit=1.6), value=1.15,
                   accent=("paint_white", "cloth_white"), body=("chrome", "wood_light")),
    "brannock": dict(name="Brannock", habit="big magazines and a lot of lead in the air",
                     mods=dict(magazine=1.8, rate=1.15, reload=1.2, spread=1.3), value=0.95,
                     accent=("paint_yellow", "cloth_yellow"), body=("gunmetal", "oak")),
    "sorrel": dict(name="Sorrel", habit="always elemental", mods=dict(), value=1.2, elemental=True,
                   accent=("copper", "cloth_orange"), body=("panel_dark", "dark_wood")),
    "pellin": dict(name="Pellin", habit="quick to reload, quick in the hand",
                   mods=dict(reload=0.6, magazine=0.9, speed=1.2), value=1.0,
                   accent=("neon_pink", "cloth_teal"), body=("carbon", "wood_light")),
}
MAKER_FORMS = {"tribal": "{} Kin", "fantasy": "{} Guild", "western": "{} & Sons", "modern": "{} Arms",
               "cyber": "{} Dynamics", "scifi": "{} Collective"}

# ---------------------------------------------------------------- parts
#  slot -> [(part, stat multipliers, name word)]; crit is added, not multiplied
PARTS = {
    "barrel": [("standard", {}, None), ("long", dict(range=1.25, spread=0.8, rate=0.92), "Long"),
               ("short", dict(spread=1.25, rate=1.1, range=0.85), "Snub"),
               ("heavy", dict(rate=0.85, crit=0.04, speed=1.15), "Heavy"),
               ("ported", dict(spread=0.8), "Steady"), ("twin", dict(rate=1.2, spread=1.2), "Twin")],
    "grip": [("standard", {}, None), ("light", dict(reload=0.85), "Nimble"),
             ("brace", dict(spread=0.85, reload=1.08), "Braced"), ("hair", dict(rate=1.1, spread=1.1), "Twitchy")],
    "sight": [("iron", {}, None), ("scope", dict(range=1.3, crit=0.05, rate=0.95), "Keen"),
              ("reflex", dict(spread=0.9), "Quick")],
    "magazine": [("standard", {}, None), ("drum", dict(magazine=1.6, reload=1.25), "Hungry"),
                 ("quick", dict(reload=0.7, magazine=0.85), "Swift"), ("extended", dict(magazine=1.3), "Deep")],
    "stock": [("standard", {}, None), ("light", dict(reload=0.9, spread=1.1), "Light"),
              ("padded", dict(spread=0.85, rate=0.95), "Stable")],
}
MELEE_PARTS = {
    "blade": [("standard", {}, None), ("long", dict(range=1.25, rate=0.9), "Long"),
              ("light", dict(rate=1.2, crit=-0.02), "Light"), ("serrated", dict(crit=0.06), "Serrated"),
              ("weighted", dict(rate=0.85, crit_mult=1.2), "Heavy")],
    "grip": [("standard", {}, None), ("wrapped", dict(rate=1.08), "Nimble"), ("long", dict(range=1.1), "Reaching")],
    "pommel": [("standard", {}, None), ("gem", dict(crit=0.03), "Gleaming"), ("spike", dict(crit_mult=1.1), "Cruel")],
}
NO_MAGAZINE = {"bow", "longbow", "blowgun", "atlatl", "spitter", "staff", "crossbow"}  # no magazine part
NO_STOCK = {"pistol"}

# ---------------------------------------------------------------- elements
#  kind: name word per era, colour, what a hit does in a game
ELEMENTS = {
    "fire": dict(colour=(255, 120, 40), words={"tribal": "Ember", "fantasy": "Flaming", "western": "Incendiary",
                                               "modern": "Incendiary", "cyber": "Thermite", "scifi": "Searing"},
                 does="burns: damage over 4 s", seconds=4.0, dot=0.9),
    "shock": dict(colour=(120, 200, 255), words={"tribal": "Storm", "fantasy": "Thundering", "western": "Galvanic",
                                                 "modern": "Tasing", "cyber": "Arcing", "scifi": "Crackling"},
                  does="arcs to a second foe nearby", seconds=0.0, dot=0.0, chain=0.5),
    "acid": dict(colour=(140, 230, 70), words={"tribal": "Venom", "fantasy": "Poisoned", "western": "Caustic",
                                               "modern": "Corrosive", "cyber": "Nanophage", "scifi": "Dissolving"},
                 does="corrodes: damage over 3 s, and the foe takes 20% more", seconds=3.0, dot=0.6, weaken=0.2),
    "cryo": dict(colour=(170, 230, 255), words={"tribal": "Frost", "fantasy": "Frozen", "western": "Wintry",
                                                "modern": "Cryo", "cyber": "Cryo", "scifi": "Glacial"},
                 does="chills: the foe slows by 40% for 3 s", seconds=3.0, dot=0.2, slow=0.4),
    "void": dict(colour=(170, 90, 230), words={"tribal": "Spirit", "fantasy": "Shadow", "western": "Haunted",
                                               "modern": "Null", "cyber": "Glitch", "scifi": "Void"},
                 does="rends: the hit lands again for half", seconds=0.0, dot=0.0, echo=0.5),
}
ELEMENT_CHANCE = {"common": 0.05, "uncommon": 0.2, "rare": 0.4, "epic": 0.6, "legendary": 0.8}
ERA_ELEMENTS = {"tribal": ["fire", "acid", "cryo", "void"], "fantasy": list(ELEMENTS), "western": ["fire", "acid",
                "shock", "void"], "modern": list(ELEMENTS), "cyber": list(ELEMENTS), "scifi": list(ELEMENTS)}

# ---------------------------------------------------------------- legendary effects
EFFECTS = {
    "vampire": ("Every hit heals you for 6% of its damage.", ["It drinks deep.", "Thirsty work."]),
    "split": ("Every shot splits in three.", ["Why have one when you can have three?", "Share and share alike."]),
    "endless": ("One shot in three costs no ammunition.", ["Bottomless, more or less.", "It never seems to empty."]),
    "homing": ("Shots turn towards the nearest foe.", ["It knows where you meant.", "No hiding."]),
    "frenzy": ("Each kill makes it 15% faster for 6 s, up to five times.", ["Faster. FASTER.", "One more."]),
    "nova": ("A kill bursts, hurting foes within 4 m.", ["Pass it on.", "Messy."]),
}
MELEE_EFFECTS = ["vampire", "frenzy", "nova"]

#  the DPS budget for each rarity, over a common weapon's
RARITY_POWER = {"common": 1.0, "uncommon": 1.15, "rare": 1.32, "epic": 1.52, "legendary": 1.75}
SPREAD = 0.05   # the roll around the budget; less than half the gap between rarities, so they never overlap


def budget(level=1, rarity="common"):
    """The DPS a role with a share of 1 aims for at this level and rarity."""
    return 12.0 * (1.0 + 0.15 * (max(1, int(level)) - 1)) * RARITY_POWER[rarity]


def family(role, era):
    """The model family a weapon is built and held as: gun, bow, longbow, crossbow, blowgun, spitter, atlatl,
    staff, spear, sword, blade (other eras' melee)."""
    return FAMILY.get(era, {}).get(role) or ("blade" if role == "melee" else "gun")


BLADE_VIEW = {"western": "axe", "modern": "sword", "cyber": "katana", "scifi": "energy_blade"}


def view_as(w):
    """The first-person kit variant (fps/gun, bow, melee, magic) whose pose and clips hold this weapon."""
    fam, era, role = w["family"], w["era"], w["role"]
    if fam == "gun":
        if role == "pistol":
            return {"western": "revolver", "cyber": "smart_pistol"}.get(era, "pistol")
        return role if role in ("smg", "shotgun") else "rifle"
    return {"bow": "shortbow", "longbow": "longbow", "crossbow": "crossbow", "staff": "staff", "spear": "spear",
            "sword": "sword", "blade": BLADE_VIEW.get(era, "sword")}.get(fam, "rifle")


def maker_name(key, era, race=None):
    """A manufacturer's name in an era (and in a race's tongue: the same maker, renamed)."""
    root = MAKERS[key]["name"]
    if race:
        from .names import Names
        from .settlement import NAME_STYLES
        root = Names(sum(map(ord, key + race)), NAME_STYLES.get(race, "hard")).word().title()
    return MAKER_FORMS[era].format(root)


def _check(role, era, rarity):
    if role not in ROLE_STATS:
        raise ValueError(f"unknown weapon role {role!r}: use one of {ROLES}")
    if era not in ERAS:
        raise ValueError(f"unknown era {era!r}: use one of {ERAS}")
    if rarity is not None and rarity not in RARITY_POWER:
        raise ValueError(f"unknown rarity {rarity!r}: use one of {RARITIES}")


def roll(role="pistol", era="modern", level=1, rarity=None, seed=0, luck=0.0, race=None):
    """One weapon. rarity None rolls it (luck > 0 favours the rarer); race names its maker in that race's
    tongue. The parts, maker and element come from (role, era, seed), so one seed is one gun at any rarity."""
    era = era_of(era)
    _check(role, era, rarity)
    r = random.Random(f"gear-{role}-{era}-{seed}")
    if rarity is None:
        rarity = rpg._roll_rarity(random.Random(f"gear-rarity-{role}-{era}-{seed}-{level}"), luck)
    fam = family(role, era)
    s = dict(ROLE_STATS[role])
    for k, v in ERA_MODS[era].items():
        s[k] *= v
    maker = r.choice(sorted(MAKERS))
    spec = MAKERS[maker]
    for k, v in spec["mods"].items():
        s[k] = s[k] * v
    slots = MELEE_PARTS if role == "melee" else PARTS
    parts, words = {}, []
    for slot, options in slots.items():
        if (slot == "magazine" and fam in NO_MAGAZINE) or (slot == "stock" and role in NO_STOCK):
            continue
        name, mods, word = r.choice(options)
        parts[slot] = name
        for k, v in mods.items():
            s[k] = s[k] + v if k == "crit" else s[k] * v
        if word:
            words.append(word)
    # elements and effects (rolled every time so a seed keeps its parts at any rarity)
    el_roll, el_pick, fx_pick, flav_pick, name_pick = r.random(), r.random(), r.random(), r.random(), r.random()
    elements = ERA_ELEMENTS[era]
    element = None
    if spec.get("elemental") or el_roll < ELEMENT_CHANCE[rarity]:
        element = elements[int(el_pick * len(elements)) % len(elements)]
    effect = None
    if rarity == "legendary":
        pool = MELEE_EFFECTS if role == "melee" else sorted(EFFECTS)
        effect = pool[int(fx_pick * len(pool)) % len(pool)]
    # tidy the numbers
    s["crit"] = round(min(0.6, max(0.0, s["crit"] + 0.015 * RARITIES.index(rarity))), 3)
    s["rate"] = round(max(0.25, s["rate"]), 2)
    s["magazine"] = 1 if fam in NO_MAGAZINE and role != "melee" else int(round(s["magazine"]))
    if role != "melee":
        s["magazine"] = max(1, s["magazine"])
    s["pellets"] = max(1, int(round(s["pellets"])))
    for k in ("reload", "spread", "range", "speed", "crit_mult", "splash"):
        s[k] = round(s[k], 2)
    # damage: the DPS budget over the attacks and pellets per second
    rd = random.Random(f"gear-damage-{role}-{era}-{seed}-{level}-{rarity}")
    target = budget(level, rarity) * s["share"] * rd.uniform(1 - SPREAD, 1 + SPREAD)
    per_hit = target / (s["rate"] * s["pellets"] * (1 + s["crit"] * (s["crit_mult"] - 1)))
    damage = [round(per_hit * 0.9, 2), round(per_hit * 1.1, 2)]
    dps = round(per_hit * s["rate"] * s["pellets"] * (1 + s["crit"] * (s["crit_mult"] - 1)), 2)
    stats = dict(damage=damage, rate=s["rate"], pellets=s["pellets"], magazine=s["magazine"], reload=s["reload"],
                 spread=s["spread"], range=s["range"], speed=s["speed"], crit=s["crit"], crit_mult=s["crit_mult"],
                 hands=s["hands"], splash=s["splash"], accuracy=max(5, min(100, round(100 - s["spread"] * 7))),
                 projectile="slash" if role == "melee" else PROJECTILE[era], element=None, effect=effect)
    if role == "melee":
        stats["reach"] = stats.pop("range")
        for k in ("magazine", "reload", "spread", "speed", "pellets", "splash", "accuracy"):
            stats.pop(k)
    if element:
        e = ELEMENTS[element]
        stats["element"] = dict(kind=element, chance=round(0.25 + 0.1 * RARITIES.index(rarity), 2),
                                damage=round(per_hit * s["pellets"] * e["dot"], 2) if e["dot"] else 0.0,
                                seconds=e["seconds"], **{k: e[k] for k in ("chain", "weaken", "slow", "echo")
                                                         if k in e})
    kind = ERA_TYPES[era][role]
    if rarity == "legendary":
        name = rpg.legend(seed * 7 + ROLES.index(role) + 31 * ERAS.index(era))
    else:
        adj = [ELEMENTS[element]["words"][era]] if element else []
        if words and (rarity != "common" or not adj):
            adj.insert(0, words[int(name_pick * len(words)) % len(words)])
        name = " ".join(adj[:2] + [kind])
    flavour = None
    if effect:
        lines = EFFECTS[effect][1]
        flavour = lines[int(flav_pick * len(lines)) % len(lines)]
    value = 40.0 * (1.0 + 0.15 * (max(1, int(level)) - 1)) * rpg.RARITIES[rarity]["value"] * spec["value"]
    value *= 1.15 if element else 1.0
    params = {"era": era, "rarity": rarity, "level": int(level)}
    return {"name": name, "kind": kind, "category": "weapon", "role": role, "era": era, "family": fam,
            "maker": maker, "manufacturer": maker_name(maker, era, race), "habit": spec["habit"],
            "level": int(level), "rarity": rarity, "colour": rpg.RARITIES[rarity]["colour"],
            "element_colour": ELEMENTS[element]["colour"] if element else None,
            "parts": parts, "stats": stats, "dps": dps, "effect": effect,
            "effect_text": EFFECTS[effect][0] if effect else None, "flavour": flavour,
            "value": max(1, int(round(value))), "weight": 1.0 + 1.5 * (s["hands"] - 1), "seed": seed,
            "asset": "gear/weapon", "variant": role, "params": params,
            "model": {"asset": "gear/weapon", "variant": role, "seed": seed, "params": dict(params)},
            "viewmodel": {"asset": "fps/gear", "variant": role, "seed": seed, "params": dict(params)}}


def card(w):
    """The lines a loot card shows: name, kind and maker, the numbers, element, effect and flavour."""
    s = w["stats"]
    lo, hi = s["damage"]
    dmg = f"{(lo + hi) / 2:.1f}" if hi < 10 else f"{round((lo + hi) / 2)}"
    out = [w["name"], f"{w['rarity'].title()} {w['kind']} - {w['manufacturer']} (level {w['level']})"]
    if w["role"] == "melee":
        out.append(f"Damage {dmg}   Swings {s['rate']:.2f}/s   Reach {s['reach']:.1f} m")
    else:
        pellets = f" x{s['pellets']}" if s["pellets"] > 1 else ""
        out.append(f"Damage {dmg}{pellets}   Rate {s['rate']:.2f}/s   Accuracy {s['accuracy']}%")
        out.append(f"Magazine {s['magazine']}   Reload {s['reload']:.1f} s   Range {s['range']:.0f} m"
                   + (f"   Blast {s['splash']:.1f} m" if s["splash"] else ""))
    out.append(f"Crit {round(s['crit'] * 100)}% x{s['crit_mult']:.1f}   DPS {w['dps']:.0f}")
    if s["element"]:
        e = s["element"]
        out.append(f"{e['kind'].title()} ({round(e['chance'] * 100)}%): {ELEMENTS[e['kind']]['does']}")
    if w["effect_text"]:
        out.append(w["effect_text"])
    if w["flavour"]:
        out.append(f'"{w["flavour"]}"')
    return out


def better(a, b):
    """How much stronger a is than b, as a fraction of b's DPS (0.2: a fifth more)."""
    return round(a["dps"] / max(0.01, b["dps"]) - 1.0, 3)


ROLE_ODDS = {"pistol": 22, "smg": 16, "rifle": 18, "shotgun": 14, "sniper": 9, "launcher": 6, "melee": 15}


def drop(level=1, seed=0, luck=0.0, era="modern", roles=None, race=None, rarity=None):
    """A random weapon for a loot drop: its role from roles (or the usual odds) and its rarity rolled."""
    r = random.Random(f"gear-drop-{seed}-{level}")
    pool = [x for x in (roles or ROLES) if x in ROLE_STATS]
    role = r.choices(pool, [ROLE_ODDS[x] for x in pool])[0]
    return roll(role, era, level, rarity, seed=r.randrange(1 << 20), luck=luck, race=race)


def stock(level=1, seed=0, era="modern", count=3, race=None, roles=None):
    """A shop's rack: count weapons, one rarity step up every other slot (common, common, uncommon...)."""
    r = random.Random(f"gear-stock-{seed}-{era}-{race}")
    pool = list(roles or ROLES)
    picks = r.sample(pool, min(count, len(pool))) + [r.choice(pool) for _ in range(count - len(pool))]
    out = []
    for k, role in enumerate(picks):
        rarity = RARITIES[min(3, k // 2 + (1 if k == count - 1 and count > 2 else 0))]
        out.append(roll(role, era, level, rarity, seed=r.randrange(1 << 20), race=race))
    return out
