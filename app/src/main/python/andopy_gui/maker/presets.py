"""Ready-made games to start from, one for each play mode, after the three example games:

    crypt      Crypt Crawler (first person): three generated levels down through a crypt, a cave and a tomb,
               with foes, loot, keys and locked chests placed by procibattle.encounters, and a healing shrine
               written as a script. Fantasy loot weapons: a crossbow by the start, an arbalest in the cave,
               more from foes and chests.
    village    Village Quest (third person): a generated medieval valley with a captain, a merchant and
               villagers, wolves in the hills, and an old crypt the captain's quest opens (scripts). A smith
               sells fantasy loot weapons, and the captain's reward includes a rare blade.
    skirmish   Skirmish (commander): a generated bunker arena; your base trains soldiers and tanks, the enemy
               base sends waves; destroy it to win.
    frontier   Block Frontier (third person): a voxel world (andopy_voxel: 1 m blocks, hills, caves, rivers and
               woods) with monsters roaming the surface and chests to find; clear them all, a trader at hand.
    contact    First Contact (third person): you land by a village of an alien race (procibattle.settlement:
               region/alien), built their way; its elder, traders and folk are their species, beasts of
               their world stalk the fields, and the elder's quest sends you up to a derelict station.
               Change the level's race, era or world and the town and its people follow.
    whiteout   Whiteout (third person): you land on an ice moon in a blizzard. Snow lies deep and slows you,
               glaze makes you slide, and the cold drains your warmth (maker.climate): go from heater to heater
               across the ice to the relay beacon, then down to the thaw line.
    homestead  Hollowfield Farm (third person): a farm in a medieval valley (maker.activities). Sow, water and
               harvest the plots, feed and milk the cow, shear the sheep, collect the eggs, mill and bake, and
               sell it all to the farmer and the herder to make the rent.
    delve      Copperdeep (third person): an old mine. Mine the rocks scattered through it with your pickaxe,
               smelt the ore into bars at the smelter by the shaft, and bring the guild its copper; the
               miner and the smith trade with you, and things still lurk in the dark.
    works      Brasswick Works (third person): a copper works (maker.factory). A drill on the copper vein
               feeds a belt to the furnace and a crate, but the coal drill isn't linked: press G to build,
               lay belt from it to the furnace, then build more drills, belts and furnaces from what you mine
               to make the order of bars. An ore cart shuttles between the far seam's drill and the
               furnace on its own; climb in for a ride.
    bramble    Bramblereach (2D RPG, top-down): a generated land of towns and dungeons (maker.rpg2d). Old Wenna
               in Ashwell lost her flock to the wolves on the moor road: beat the pack waiting there and she
               rewards you; a healer sells potions, a sign and a chest are on the way, and the dungeons' bosses
               wait below. Switch the view to isometric in the Game tab.
    hollowstar Hollowstar Run (space): eight star systems joined by warp gates (maker.space). You fly the Tern,
               a gunship; pirates thicken the further out you go. Shoot asteroids for ore and sell it,
               refit at shipyards with the parts you've unlocked (research stations and pirates' wrecks
               give blueprints), buy a hauler or a frigate, and destroy the raiders' flagship.
    farhaul    Farhaul Traders (space, trade on): three systems, six inhabited worlds and four belt outposts
               with markets and mission boards (maker.space_trade). You fly the Wren, a courier: buy cheap,
               sell dear, carry cargo and parcels, hunt bounties, buy the Brawler (a battleboat) at an
               industrial world, or turn pirate: raid the traders and sell the loot at the Black Lantern.
               Rich traders buy the Hearthbarge, a superfreighter (maker.space_carrier): a mobile base
               your ships dock in, with eight turrets, drones and a deck you can walk.
    claim      Greyvein Claim (third person): a claim in a world of blocks (maker.digging). Dig and mine the
               blocks themselves; copper, tin and coal seams crop out near the start: build drills on them,
               belt the ore and coal to a furnace and fill the assay office's order of bars.

    starling   Starling Gate (tower defence): four maps on the road to the old gate, from the meadows to a
               volcano (maker.tower). Build towers beside the path to keep the creeps from the Starling Stone;
               each map brings new towers, and its script explains what's new as it comes.

    lanternhook  Lanternhook Inn (cards and board games): eight tables (maker.table): draughts, a track laid out
               by hand, patience, a board game of its own with leaping rabbits, king's table, and three duels
               with cards of its own, each won duel adding cards to the deck. Its script is the innkeeper.

    stonewake  Stonewake March (titan): five missions at the controls of a giant walking machine (maker.titan),
               from walking the bounds to a rival titan at the gates; the first starts aboard, on the bridge.

    tamarisk   Tamarisk Mail (planes and boats): six trips among the Tamarisk isles (maker.voyage): a buoy course in
               a rigid inflatable, the post by floatplane, a dinghy race, a rescue by helicopter in rough weather, a
               night's flying from strip to strip, and an air race.

    kettleford  The Kettleford Watch (tactics): six turn-based battles on a grid (maker.tactics): a ford laid out by
               hand, a rescue in the woods, a mill to hold, siege engines in the snow, a crypt to take, and a robber
               king with a map and a guard of his own. Its script brings help and trouble in the middle of a fight.

    lowlight   Lowlight Deep (third person): a research base on the sea floor (walkable/seabase), glass tunnels and
               all, whose lamps have gone out. Reset its three breakers for the commander, then take the
               submarine at the dock to a colony that has stopped answering. The sea outside is maker.seafloor.

    rookery    Rookery Lane (farming): five farms along the same lane (maker.farm): hay to make while the sun shines,
               ripe corn to get in, a herd to build up, promises to keep, and a farm from almost nothing, with its
               land to buy field by field. Its script is the neighbour, and what the rooks get up to.

    cuttlewick Cuttlewick Sound (submarine): five dives (maker.dive): letters to find in three old wrecks, animals to
               photograph before the light goes, odd jobs, a brass band's trumpets with an octopus sitting on them, and
               a fortune to make. Its script is Aunt Dot, who runs the tender and collects teapots.

    pennywort  Pennywort Waters (fishing): seven outings (maker.fishing): a first pond, a great koi before breakfast, a
               river's kinds, a match at the fete, ice, suppers to be caught at the pier, and a rod to save up for. Its
               script is Great-uncle Wick, who has always caught a bigger one.

    marlwick   The Marlwick Line (railway): seven runs (maker.railway): a first stopping train, the milk to fetch, a
               yard to put in order, a wet day without a fireman, a boat train, coal down from the snow, and the last
               train home. Its script is Buffer, the station cat, who goes where the fish is.

    lostproperty  Lost Property (stealth): seven jobs (maker.stealth) for the night clerk of a lost property office: a
               darts cup, a violin, a hymn book, a tortoise with a dog on his door, a gallery where nobody may see you,
               somebody to bring out of a lock-up, and the auction house that sells what it finds. Its script is the
               office's ledger.

    thrumble   Thrumble Bells (climbing, for VR headsets): seven cliffs (maker.climb) over the village of Thrumble, each
               with a bell at the top that has to be rung by hand: a first scramble, a larder in a limestone wall, red
               stairs, a cliff like organ pipes, a way across laid out by hand, a tooth of ice, and the big one. Its
               script is Old Fennick, who has rung them all, and listens for them from his bench.

    underhum   Underhum (backrooms): four wanders (maker.backrooms) through rooms that have no end and shift behind your
               back: a first look at the yellow ones, the long way down through six levels and out, five lost things to
               bring back, and a night to sit out in an empty office. Its script is the voice on the loudspeakers,
               which reads out notices for people who left years ago.

    wintergate Wintergate (strategy): six battles (maker.strategy) for a mining town in the ice when something under it
               wakes: a first base, a crawler to bring up the ice road (a map drawn by hand), a long night, a wager over
               ore, three old machines to be put out, and a last battle to be shared with a friend. The town's hands
               have names and numbers of their own ("kinds"), and its script is the town's radio.

    tallow     Tallow Reach (space simulation): six voyages (maker.cosmos): a lamplighter's round through a galaxy laid
               out by hand, a new home on a world nobody has to leave, odd jobs, a war, and sixteen systems to do as you
               like in. Some of the peoples have other names there, and its script is Aunt Tansy, on the radio.

    p = presets.make("village")          # a Project (not saved)
    presets.scripts("village")           # {file name: Python source} for its scripts folder
"""

import copy

from andopy_gui.maker import project as proj

NAMES = {"crypt": "Crypt Crawler", "village": "Village Quest", "skirmish": "Skirmish", "contact": "First Contact",
         "frontier": "Block Frontier", "whiteout": "Whiteout", "homestead": "Hollowfield Farm", "delve": "Copperdeep",
         "works": "Brasswick Works", "claim": "Greyvein Claim", "bramble": "Bramblereach",
         "hollowstar": "Hollowstar Run", "farhaul": "Farhaul Traders", "starling": "Starling Gate",
         "larkspur": "Larkspur Cup", "thistledown": "Thistledown Trail",
         "lanternhook": "Lanternhook Inn", "stonewake": "Stonewake March", "tamarisk": "Tamarisk Mail",
         "kettleford": "The Kettleford Watch", "lowlight": "Lowlight Deep",
         "rookery": "Rookery Lane", "cuttlewick": "Cuttlewick Sound",
         "pennywort": "Pennywort Waters", "marlwick": "The Marlwick Line",
         "lostproperty": "Lost Property", "wintergate": "Wintergate", "tallow": "Tallow Reach",
         "thrumble": "Thrumble Bells", "underhum": "Underhum"}
ABOUT = {
    "crypt": "First person: down through a crypt, a cave and a tomb. Foes, loot and keys are placed for you.",
    "village": "Third person: a valley village, a captain's quest, wolves in the hills and a crypt below.",
    "skirmish": "Commander: train soldiers and tanks, and destroy the enemy base in a generated bunker.",
    "contact": "Third person: land by an alien village, help its elder against the beasts of their world, "
               "then board the derelict station their sky-stone points to.",
    "frontier": "Third person: a world of blocks with hills, caves and rivers; clear the monsters that roam it.",
    "whiteout": "Third person: a blizzard on an ice moon. Deep snow, black ice and the cold: keep to the heaters.",
    "homestead": "Third person: a farm to run. Grow crops, tend the animals, mill and bake, and sell enough "
                 "to pay the rent.",
    "delve": "Third person: an old copper mine. Mine ore, smelt it into bars and fill the guild's order.",
    "claim": "Third person: a claim in a world of blocks. Dig and mine the blocks, build drills on the ore seams "
             "near the start and belt their ore to a furnace for the assay office's bars.",
    "bramble": "2D RPG: towns, quests and dungeons in a generated land, turn-based fights, and a wolf pack "
               "on the moor road that Old Wenna wants gone.",
    "hollowstar": "Space: fly a gunship through eight star systems. Mine asteroids, trade and refit at the "
                  "stations, and hunt down the raiders' flagship in the furthest system.",
    "farhaul": "Space trading: three systems of markets and mission boards. Haul cargo, run parcels, hunt "
               "pirates or become one, buy a battleboat, and own a superfreighter on the way to a fortune.",
    "starling": "Tower defence: four maps on the road to the old gate. Build and upgrade towers beside the path, "
                "lay spikes on it, dig for gold, and keep the creeps from the Starling Stone.",
    "larkspur": "Racing: a season of four rounds, from a kart track to a grand circuit drawn by hand, against the "
                "same rivals, with an engineer on the radio.",
    "thistledown": "Platformer: five levels of running, jumping and stomping, the first laid out by hand to teach "
                   "the ropes. Every gem and coin counts towards the stars.",
    "lanternhook": "Cards and board games: eight tables at an old inn, from draughts and a race up the coast road to "
                   "a game with rabbits and duels with a deck of cards you win and choose yourself.",
    "stonewake": "Titans: five missions in a walking machine as tall as a hill, from a stroll round the bounds to a "
                 "rival titan at the gates. Guns, missiles, and very large feet.",
    "tamarisk": "Planes and boats: six trips among the Tamarisk isles. Deliver the post by floatplane, race dinghies, "
                "fly a rescue in rough weather and land on strips no longer than they need to be.",
    "kettleford": "Tactics: six turn-based battles for a village watch, from the ford to a robber king's own hall. Use "
                  "the high ground, burn the brush, shove them in the river, and bring everybody home.",
    "lowlight": "Third person: a base on the sea floor with its power out. Reset the breakers, meet the crew, and "
                "take the submarine to a colony that has stopped answering.",
    "rookery": "Farming: five farms along one lane. Make hay while it's dry, get the harvest in, build up a herd, keep "
               "your promises, and turn one poor field into the whole lane.",
    "cuttlewick": "Submarines: five dives in a small round boat. Find the lost post, photograph the locals, do odd "
                  "jobs, rescue a brass band's trumpets from an octopus, and make your fortune.",
    "pennywort": "Fishing: seven outings with your great-uncle, from a pond behind the church to the end of the pier. "
                 "Meet the Duchess, win the match at the fete, fish through the ice, and catch the abbey's supper.",
    "marlwick": "Railway: seven runs on the lines round Marlwick, from the first stopping train of the day to the last "
                "one home. Fetch the milk, sort the yard, shovel your own coal, and mind the station cat.",
    "lostproperty": "Stealth: seven nights with the clerk of a lost property office, who fetches things back for the "
                    "people who lost them. Creep, hide, throw a penny, and put everything in the ledger.",
    "thrumble": "Climbing, by hand, in a VR headset: seven cliffs over a village, each with a bell at the top. Squeeze "
                "the grip where there's an edge, and pull.",
    "underhum": "Backrooms: endless rooms that shift behind your back. Walk softly, mind your torch, find a way down, "
                "and leave somebody else a note. In a headset, everything's done by hand.",
    "wintergate": "Strategy: six battles for a mining town in the ice. Build a base, gather ore, make an army, see a "
                  "crawler up the ice road, last a very long night, and share the final battle with a friend.",
    "tallow": "Space simulation: six voyages round Tallow Reach. Light the lamps of three systems, live on one world "
              "and never leave it, take what work there is, fight the Sextons, or have a galaxy to yourself.",
    "works": "Third person: a copper works half built. Link the coal drill to the furnace with belt, build "
             "more drills and furnaces, and fill the crate with bars.",
}
# First Contact's world: the race, how far along it is, and the planet whose species live there
CONTACT = {"race": "humanoid", "era": "tribal", "world": 3, "seed": 1}


def _e(level, kind, pos, anchor="", script="", **kw):
    props = kw.pop("props", {})
    e = proj.new_entity(kind, pos, entity_id=f"e{len(level['entities']) + 1}", **kw, **props)
    e["anchor"] = anchor
    e["script"] = script
    level["entities"].append(e)
    return e


def crypt():
    d = proj.default_data("first_person", NAMES["crypt"])
    d["about"] = ABOUT["crypt"]
    d["player"].update(health=100, speed=4.2)
    d["player"]["attack"].update(kind="bolt", damage=12, rate=0.45, range=30.0)
    d["player"]["viewmodel"] = {"asset": "fps/magic", "variant": "staff"}
    d["player"]["ward"] = {"capacity": 45, "duration": 8.0, "cooldown": 12.0}   # a shield spell
    d["loot"].update(era="fantasy", drop_chance=0.3, chest_chance=0.7)   # crossbows, bows, blunderbusses, swords
    one = proj.new_level("The crypt", "dungeon/dungeon", "crypt", 3, {"size": 22})
    one["encounters"].update(level=1, density=0.5)
    _e(one, "pickup", (2.6, 0, 0.6), "start", name="Old hand crossbow", model=None,
       props={"gold": 0, "weapon": {"role": "pistol", "rarity": "uncommon", "seed": 4}})
    _e(one, "prop", (1.5, 0, 1.5), "start", "crypt.py:Shrine", name="Shrine",
       model={"asset": "dungeon/prop", "variant": "altar", "seed": 0})
    _e(one, "light", (1.5, 1.5, 1.5), "start", name="Shrine light", model=None,
       props={"color": [0.6, 0.7, 1.4], "range": 6.0})
    two = proj.new_level("The flooded cave", "dungeon/dungeon", "cave", 4, {"size": 26})
    two["encounters"].update(level=2, density=0.6)
    _e(two, "pickup", (1.0, 0, 1.0), "far", name="Drowned arbalest", model=None,
       props={"gold": 0, "weapon": {"role": "sniper", "rarity": "rare", "seed": 11}})
    three = proj.new_level("The sunken tomb", "tomb/tomb", "sunken", 2)
    three["encounters"].update(level=3, density=0.6)
    three["goal"] = "objectives"
    for lv in (one, two, three):
        lv["environment"]["touch"] = True                # (hold a small foe off, in a headset, if you choose it)
    d["levels"] = [one, two, three]
    d["scripts"] = ["scripts/crypt.py"]
    return d


def village():
    d = proj.default_data("third_person", NAMES["village"])
    d["about"] = ABOUT["village"]
    d["player"]["model"] = {"asset": "characters/fantasy", "variant": "knight", "seed": 1}
    d["player"]["attack"].update(kind="melee", damage=14, rate=0.8, range=1.9)
    d["player"]["viewmodel"] = None
    d["player"]["ward"] = {"capacity": 50, "duration": 10.0, "cooldown": 14.0}  # a shield spell
    d["loot"].update(era="fantasy", drop_chance=0.35)
    vale = proj.new_level("Thornvale", "region/medieval", "temperate", 5, {"size": 64})
    vale["encounters"]["on"] = False
    vale["environment"].update(sky="day", weather="none")
    vale["goal"] = "exit"
    _e(vale, "npc", (3.0, 0, 2.0), "start", "village.py:Captain", name="Captain Hale",
       model={"asset": "characters/fantasy", "variant": "guard", "seed": 2},
       props={"role": "guard", "generated": False})
    _e(vale, "npc", (-3.0, 0, 3.0), "start", name="Merchant", yaw=90,
       model={"asset": "characters/fantasy", "variant": "merchant", "seed": 3},
       props={"role": "merchant", "generated": True, "shop": True})
    _e(vale, "npc", (0.0, 0, 6.0), "start", name="Villager", yaw=180,
       model={"asset": "characters/fantasy", "variant": "peasant", "seed": 4},
       props={"role": "villager", "generated": False,
              "lines": ["Mind the hills, stranger. The wolves come down at dusk.",
                        "The captain's by the road. He'll want a word."]})
    _e(vale, "npc", (-4.5, 0, 6.5), "start", name="Village child", yaw=150,
       model={"asset": "characters/children", "variant": "village", "seed": 3},
       props={"role": "child", "generated": False,
              "lines": ["Are you a real knight? Really real?", "I'm not allowed near the crypt. Nobody is."]})
    _e(vale, "npc", (-5.5, 0, 5.0), "start", name="Village elder", yaw=120,
       model={"asset": "characters/elders", "variant": "village_elder", "seed": 2},
       props={"role": "elder", "generated": False,
              "lines": ["Wolves, a crypt and now a knight. It's like when I was young.",
                        "The steps down are past the well. Take a light."]})
    _e(vale, "npc", (5.5, 0, -3.5), "start", name="Smith", yaw=230,
       model={"asset": "characters/fantasy", "variant": "blacksmith", "seed": 5},
       props={"role": "blacksmith", "generated": True, "shop": True})
    _e(vale, "prop", (-2.0, 0, -2.0), "start", name="Well",
       model={"asset": "medieval/prop", "variant": "well", "seed": 0})
    _e(vale, "prop", (4.0, 0, -3.0), "start", name="Stall", yaw=200,
       model={"asset": "medieval/prop", "variant": "market_stall", "seed": 1})
    for k, (x, z) in enumerate([(0, 0), (3, 2), (-3, 3), (2, -3)]):
        _e(vale, "enemy", (x, 0, z), "far", name="Wolf",
           model={"asset": "creatures/beast", "variant": "wolf" if k else "dire_wolf", "seed": 4},
           props={"health": 40 if k else 70, "damage": 7 if k else 11, "speed": 4.2, "aggro": 14.0, "gold": 4,
                  "pack": "wolves"})
    _e(vale, "exit", (-6.0, 0, -6.0), "start", "village.py:CryptSteps", name="Crypt steps",
       model={"asset": "interior/entrance", "variant": "crypt", "seed": 0}, props={"to": "next"})
    crypt_level = proj.new_level("The old crypt", "dungeon/dungeon", "crypt", 8, {"size": 22})
    crypt_level["encounters"].update(level=2, density=0.55)
    crypt_level["goal"] = "objectives"
    d["levels"] = [vale, crypt_level]
    d["scripts"] = ["scripts/village.py"]
    return d


def frontier():
    d = proj.default_data("third_person", NAMES["frontier"])
    d["about"] = ABOUT["frontier"]
    d["player"]["model"] = {"asset": "characters/fantasy", "variant": "rogue", "seed": 3}
    d["player"]["attack"].update(kind="melee", damage=14, rate=0.7, range=1.9)
    d["player"]["viewmodel"] = None
    d["loot"].update(era="fantasy", drop_chance=0.3, chest_chance=0.7)
    wilds = proj.new_level("The blocky wilds", "voxel/world", "hills", 7, {"size": "medium"})
    wilds["encounters"].update(level=1, density=0.5)
    wilds["environment"].update(sky="day")
    wilds["goal"] = "all_foes"
    _e(wilds, "npc", (2.0, 0, 2.0), "start", name="Trader", yaw=200,
       model={"asset": "characters/fantasy", "variant": "merchant", "seed": 3},
       props={"role": "merchant", "generated": True, "shop": True})
    peaks = proj.new_level("The high peaks", "voxel/world", "mountains", 12, {"size": "medium"})
    peaks["encounters"].update(level=3, density=0.6)
    peaks["environment"].update(sky="dusk")
    peaks["goal"] = "all_foes"
    d["levels"] = [wilds, peaks]
    return d


def skirmish():
    d = proj.default_data("commander", NAMES["skirmish"])
    d["about"] = ABOUT["skirmish"]
    d["player"]["viewmodel"] = None
    d["army"] = [
        {"name": "Rifleman", "model": {"asset": "rts/soldier", "variant": "rifle", "seed": 0}, "count": 4,
         "health": 40, "damage": 6, "range": 9.0, "speed": 3.2, "cost": 40},
        {"name": "Light tank", "model": {"asset": "rts/tank", "variant": "light", "seed": 0}, "count": 1,
         "health": 160, "damage": 18, "range": 13.0, "speed": 4.5, "cost": 120},
    ]
    arena = proj.new_level("Bunker", "arena/interior", "bunker", 2)
    arena["encounters"]["on"] = False
    arena["goal"] = "all_foes"
    _e(arena, "base", (0, 0, 0), "spot:start:0", name="Your HQ",
       props={"team": "blue", "health": 600, "trains": ["Rifleman", "Light tank"], "every": 0.0})
    _e(arena, "base", (0, 0, 0), "spot:start:1", name="Enemy HQ",
       model={"asset": "rts/building", "variant": "hq", "seed": 1},
       props={"team": "red", "health": 600, "trains": ["Rifleman", "Rifleman", "Light tank"], "every": 30.0})
    for k, (x, z) in enumerate([(-6, 6), (6, -6), (-8, -2), (2, 8)]):
        _e(arena, "unit", (x, 0, z), "centre", name="Enemy rifleman",
           model={"asset": "rts/soldier", "variant": "rifle", "seed": 0},
           props={"team": "red", "health": 40, "damage": 6, "range": 9.0, "speed": 3.2})
    _e(arena, "unit", (-6, 0, -6), "centre", name="Enemy tank",
       model={"asset": "rts/tank", "variant": "medium", "seed": 0},
       props={"team": "red", "health": 220, "damage": 20, "range": 13.0, "speed": 4.0})
    d["levels"] = [arena]
    d["scripts"] = ["scripts/skirmish.py"]
    return d


def whiteout():
    d = proj.default_data("third_person", NAMES["whiteout"])
    d["about"] = ABOUT["whiteout"]
    d["player"]["model"] = {"asset": "characters/cyber", "variant": "medtech", "seed": 5}
    d["player"].update(health=110, speed=4.6)
    d["player"]["attack"].update(kind="bolt", damage=14, rate=0.45, range=24.0)
    d["player"]["viewmodel"] = None
    ice = proj.new_level("The ice moon", "landing/site", "ice", 5, {"size": 64})
    ice["environment"].update(weather="blizzard")
    ice["encounters"].update(level=2, density=0.35)
    ice["goal"] = "exit"
    heat = {"color": [1.0, 0.55, 0.25], "range": 9.0}
    for k, (anchor, pos) in enumerate((("start", (3.0, 0, 3.0)), ("centre", (0.0, 0, 0.0)),
                                       ("far", (-6.0, 0, -6.0)))):
        _e(ice, "light", pos, anchor, name=f"Heater {k + 1}", props=heat)
        _e(ice, "prop", (pos[0] + 1.2, 0, pos[2]), anchor, name=f"Heater {k + 1}",
           model={"asset": "landing/outpost", "variant": "tank", "seed": k}, props={"solid": True})
    _e(ice, "exit", (-9.0, 0, -9.0), "far", "whiteout.py:Beacon", name="Relay beacon", model=None,
       props={"to": "next"})
    thaw = proj.new_level("The thaw line", "landing/site", "tundra", 8, {"size": 64})
    thaw["environment"].update(weather="snow")
    thaw["encounters"].update(level=3, density=0.5)
    thaw["goal"] = "all_foes"
    _e(thaw, "light", (4.0, 0, 4.0), "start", name="Heater", props=heat)
    d["levels"] = [ice, thaw]
    d["scripts"] = ["scripts/whiteout.py"]
    d["loot"].update(era="scifi", start={"role": "pistol", "era": "scifi", "rarity": "common"})
    return d


def contact(race=None, era=None, world=None):
    """First Contact, on a world of race (procibattle.settlement.RACES) in era (tribal, modern, scifi,
    space); world picks its species."""
    from procibattle import alien
    race = race or CONTACT["race"]
    era = era or CONTACT["era"]
    world = CONTACT["world"] if world is None else int(world)
    species = alien.roster(race, world, era=era)
    folk = [sp for sp in species if sp.get("culture")]
    beasts = [sp for sp in species if sp["role"] in ("hunter", "apex")] or [sp for sp in species
                                                                           if not sp.get("culture")]
    people = folk[0]["name"] if folk else "folk"

    def who(caste, k=0):
        sp = folk[k % len(folk)] if folk else species[0]
        return alien.model_ref(sp, world, caste=caste)
    d = proj.default_data("third_person", NAMES["contact"])
    d["about"] = ABOUT["contact"]
    d["player"]["model"] = {"asset": "characters/cyber", "variant": "medtech", "seed": 2}
    d["player"].update(health=120, speed=4.6)
    d["player"]["attack"].update(kind="bolt", damage=16, rate=0.4, range=24.0)
    d["player"]["viewmodel"] = None
    town = proj.new_level("The village", "region/alien", race, CONTACT["seed"],
                          {"era": era, "world": world, "size": 128})
    town["encounters"]["on"] = False
    town["environment"].update(sky="dusk", weather="none")
    town["goal"] = "exit"
    _e(town, "npc", (0.0, 0, 0.0), "spot:temple:0", "contact.py:Elder", name="The elder", yaw=180,
       model=who("elder"), props={"role": "elder", "generated": False})
    _e(town, "npc", (0.0, 0, 0.0), "spot:trader:0", name="Trader", yaw=180, model=who("worker", 1),
       props={"role": "merchant", "generated": True, "shop": True, "race": race, "era": era, "people": people})
    lines = [[f"You fell from the sky. The {people} have stories about that.",
              "The elder waits by the temple. Speak with them."],
             ["The beasts came down from the hills when your ship roared over.", "Keep clear of the fields at dusk."],
             ["Your skin is so strange. Does it hurt?", "The elder will know what to do with you."]]
    for k, text in enumerate(lines):
        _e(town, "npc", (0.0, 0, 0.0), f"spot:resident:{k + 1}", name=f"{people} {('worker', 'hunter', 'elder')[k]}",
           model=who(("worker", "hunter", "worker")[k], k), props={"role": "villager", "generated": False,
                                                                     "lines": text})
    _e(town, "npc", (2.0, 0, 0.0), "spot:guard:0", name="Warden", model=who("warrior"),
       props={"role": "guard", "generated": False, "lines": [f"The {people} keep watch. Mind your manners."]})
    for k, (x, z) in enumerate([(0, 0), (4, 3), (-4, 3), (3, -4)]):
        sp = beasts[min(k, len(beasts) - 1)] if k == 0 else beasts[k % len(beasts)]
        boss = k == 0 and sp["role"] == "apex"
        _e(town, "enemy", (x, 0, z), "far", name=sp["name"], model=alien.model_ref(sp, world),
           props={"health": 90 if boss else 40, "damage": 12 if boss else 7, "speed": 4.0, "aggro": 15.0,
                  "gold": 10 if boss else 4, "pack": "beasts", "boss": boss})
    _e(town, "exit", (-9.0, 0, -9.0), "start", "contact.py:Shuttle", name="Your shuttle", yaw=200,
       model={"asset": "fleet/ship", "variant": "shuttle", "seed": 0}, props={"to": "next"})
    station = proj.new_level("The dead station", "walkable/orbital", "derelict", 2)
    station["encounters"].update(level=2, density=0.55)
    station["goal"] = "objectives"
    d["levels"] = [town, station]
    d["scripts"] = ["scripts/contact.py"]
    d["contact"] = {"race": race, "era": era, "world": world, "people": people}
    d["loot"].update(start={"role": "pistol", "era": "scifi", "rarity": "common"})   # your own sidearm
    return d


def lowlight():
    d = proj.default_data("third_person", NAMES["lowlight"])
    d["about"] = ABOUT["lowlight"]
    d["player"]["model"] = {"asset": "characters/undersea", "variant": "engineer", "seed": 4}
    d["player"].update(health=110, speed=4.2)
    d["player"]["attack"].update(kind="bolt", damage=14, rate=0.45, range=24.0)
    d["player"]["viewmodel"] = None
    d["loot"].update(era="scifi", drop_chance=0.3, start={"role": "pistol", "era": "scifi", "rarity": "common"})
    base = proj.new_level("Lowlight Station", "walkable/seabase", "research", 1, {"hull": "orange"})
    base["encounters"]["on"] = False
    base["goal"] = "exit"

    def crew(name, variant, seed, anchor, pos, yaw, script="", **props):
        _e(base, "npc", pos, anchor, script, name=name, yaw=yaw,
           model={"asset": "characters/undersea", "variant": variant, "seed": seed},
           props={"role": variant, "generated": False, **props})
    crew("Commander Marrow", "commander", 3, "start", (-3.0, 0, 0.0), 90, "lowlight.py:Commander")
    crew("Pell, marine scientist", "marine_scientist", 2, "spot:moon_pool:0", (2.4, 0, 0.5), 200,
         lines=["Mind the edge. The pool's the only door down here that's always open.",
                "Palewater's lamps went out a week ago. Then ours did. I don't believe in that sort of luck."])
    crew("Osk, diver", "research_diver", 5, "spot:moon_pool:0", (-2.6, 0, 1.0), 150,
         lines=["I've been out along the pipeline. Nothing wrong with it. It's the breakers in here that tripped.",
                "One's in the laboratory, one's down by the generators, and one's here by the pool."])
    crew("Dorrit, cook", "cook", 1, "spot:entrance:0", (-14.0, 0, 0.5), 0,
         lines=["No power, no stove. It's cold kelp for everybody until somebody sees to it.",
                "They grow the best tomatoes in the sea at Palewater. Grew."])
    for k, (anchor, pos) in enumerate((("spot:work:0", (0.8, 0, 0.0)), ("spot:work:2", (0.8, 0, 0.0)),
                                       ("spot:moon_pool:0", (0.0, 0, 5.6)))):
        _e(base, "prop", pos, anchor, "lowlight.py:Breaker", name="Breaker",
           model={"asset": "undersea/equipment", "variant": "battery", "seed": k})
        _e(base, "light", (pos[0], 1.6, pos[2]), anchor, name=f"Breaker light {k + 1}", model=None,
           props={"color": [1.2, 0.5, 0.3], "range": 5.0})
    _e(base, "exit", (0.0, 0, 0.0), "spot:hatch:1", "lowlight.py:Submarine", name="Submarine hatch", model=None,
       props={"to": "next"})
    dead = proj.new_level("Palewater Colony", "walkable/seabase", "derelict", 3)
    dead["encounters"].update(level=2, density=0.55)
    dead["goal"] = "objectives"
    d["levels"] = [base, dead]
    d["scripts"] = ["scripts/lowlight.py"]
    return d


SCRIPTS = {
    "crypt": {"crypt.py": '''"""Crypt Crawler's scripts: a healing shrine, and a word at the start of each level.

An entity whose script is "crypt.py:Shrine" is made with the class Shrine below. It is a maker.Prop (scenery)
with its own use(): what happens when the player stands near it and presses USE (F).
"""
from andopy_gui import maker


class Shrine(maker.Prop):
    """Heals you once per level."""

    def start(self):
        self.used = False

    def use(self, by):
        if self.used:
            self.say("The shrine is cold and dark now.")
            return
        self.used = True
        self.game.give(heal=60)
        self.game.play("level_up")
        self.game.effect("sparks", self.pos + (0, 1.2, 0), size=1.5, color=(0.6, 0.8, 1.0, 1.0))
        self.say("Blue light washes over you. (+60 health)")


def on_level(game, level):
    """Called when a level starts (level is the maker's Level, with its name and spec)."""
    game.say(f"{level.name}. Find the way on.")
'''},
    "village": {"village.py": '''"""Village Quest's scripts: the captain's quest, and the crypt steps it opens.

game.flags is a dict kept for the whole game (across levels): a good place for quest state.
"""
from andopy_gui import maker
from andopy_gui.maker import loot


class Captain(maker.Npc):
    """Asks you to thin the wolf pack, pays you, then opens the way to the crypt."""

    def wolves_left(self):
        return [e for e in self.game.entities if e.kind == "enemy" and e.alive and e.props.get("pack") == "wolves"]

    def use(self, by):
        flags = self.game.flags
        if not flags.get("quest"):
            flags["quest"] = True
            self.talk("Wolves have been at the flocks. Thin the pack out in the hills, then come back to me.")
        elif self.wolves_left():
            self.talk(f"{len(self.wolves_left())} of them still out there. Watch for the big one.")
        elif not flags.get("paid"):
            flags["paid"] = True
            self.game.give(gold=50)
            blade = loot.make(self.game, "melee", "rare", seed=7)   # a sword, in this game's era
            loot.take(self.game, blade)
            self.talk(f"That's the pack done. Here's 50 gold, and my old {blade['name']}: you'll want it "
                      "where you're going. The old crypt: something stirs down there. The steps are just off "
                      "the square.")
        else:
            self.talk("The crypt's down the steps. Whatever sleeps there, put it back to sleep.")


class CryptSteps(maker.Exit):
    """Only lets you down once the captain has paid you."""

    def touched(self, by):
        if self.game.flags.get("paid"):
            super().touched(by)
        else:
            self.say("A rusted gate bars the steps. The captain has the key.", every=4.0)


def on_start(game):
    game.say("Thornvale. Talk to the captain (USE / F). The smith by the stall sells weapons.")
'''},
    "skirmish": {"skirmish.py": '''"""Skirmish's script: a briefing, and reinforcements when you're losing.

on_update(game, dt) is called every frame while the game plays.
"""


def on_start(game):
    game.say("Destroy the enemy HQ. Tap or click units to select them, then the ground to move or a foe to attack.")


def on_update(game, dt):
    mine = [u for u in game.entities if u.kind == "unit" and u.alive and u.team == "blue"]
    if not mine and not game.flags.get("reinforced"):
        game.flags["reinforced"] = True
        game.spawn_unit("Rifleman", "blue", count=3)
        game.say("Reinforcements have arrived!")
'''},
    "contact": {"contact.py": '''"""First Contact's scripts: the elder's quest, and the shuttle it lets you take up.

The village, its folk and its beasts come from the level's generator (region/alien: race, era, world);
game.project.data["contact"] says whose world it is.
"""
from andopy_gui import maker


def people(game):
    return game.project.data.get("contact", {}).get("people", "folk")


class Elder(maker.Npc):
    """Asks you to drive off the beasts, then gives you the sky-stone that wakes your shuttle's charts."""

    def beasts_left(self):
        return [e for e in self.game.entities if e.kind == "enemy" and e.alive and e.props.get("pack") == "beasts"]

    def use(self, by):
        flags = self.game.flags
        if not flags.get("asked"):
            flags["asked"] = True
            self.talk(f"A sky-walker. The {people(self.game)} remember your kind's fire. "
                      "The beasts your ship woke are hunting our fields. Drive them off, and we will talk.")
        elif self.beasts_left():
            self.talk(f"{len(self.beasts_left())} of the beasts still hunt out there.")
        elif not flags.get("stone"):
            flags["stone"] = True
            self.game.give(gold=40)
            self.game.play("level_up")
            self.talk("The fields are quiet. Take this sky-stone: it fell burning, long ago, and it still sings "
                      "to the dead star that crosses our night. Your ship will know the way.")
        else:
            self.talk("Go to the dead star. Bring back what sings there.")


class Shuttle(maker.Exit):
    """Takes off only once you have the sky-stone."""

    def touched(self, by):
        if self.game.flags.get("stone"):
            super().touched(by)
        else:
            self.say("The shuttle's charts are blank. Nothing up there answers yet.", every=4.0)


def on_start(game):
    game.say(f"You have landed by a village of the {people(game)}. Find their elder by the temple (USE / F).")


def on_level(game, level):
    if level.name == "The dead station":
        game.say("The station is dark and cold. Something here still sings.")
'''},
    "lowlight": {"lowlight.py": '''"""Lowlight Deep's scripts: the commander's job, the three breakers, and the submarine.

game.level.outside (maker.seafloor) is the sea you can see through the glass: its shoals, its weed and its light.
"""
from andopy_gui import maker

BREAKERS = 3


def done(game):
    return game.flags.get("breakers", 0)


class Commander(maker.Npc):
    """Asks for the breakers to be reset, then opens the submarine's hatch."""

    def use(self, by):
        flags = self.game.flags
        if done(self.game) < BREAKERS:
            flags["asked"] = True
            left = BREAKERS - done(self.game)
            self.talk(f"We're on lamps and good manners down here. {left} breaker{'s' * (left != 1)} to reset: they're "
                      "the ones with the red lights. Then we can charge the submarine.")
        elif not flags.get("sub"):
            flags["sub"] = True
            self.game.give(gold=40)
            self.game.play("level_up")
            self.talk("There she goes. Listen to those pumps! The submarine's charged, at the dock on the far side. "
                      "Go and see why Palewater doesn't answer. Take that pistol with you.")
        else:
            self.talk("The dock's straight through the hub and out the other side. Come back in one piece.")


class Breaker(maker.Prop):
    """Resets with USE, once."""

    def start(self):
        self.set = False

    def use(self, by):
        if self.set:
            self.say("It's humming nicely.")
            return
        self.set = True
        n = self.game.flags["breakers"] = done(self.game) + 1
        self.game.play("ui_confirm")
        self.game.effect("sparks", self.pos + (0, 1.0, 0), size=1.0, color=(0.6, 0.9, 1.0, 1.0))
        self.say(f"The breaker thumps home. {n} of {BREAKERS}." if n < BREAKERS else
                 "The last one! The lamps come up. Tell the commander, by the airlock.")


class Submarine(maker.Exit):
    """Leaves once the commander has said so."""

    def touched(self, by):
        if self.game.flags.get("sub"):
            super().touched(by)
        elif done(self.game) < BREAKERS:
            self.say("The submarine's batteries are flat. The breakers have to be reset first.", every=4.0)
        else:
            self.say("It's charging. The commander has the key.", every=4.0)


def on_level(game, level):
    if level.name == "Palewater Colony":
        game.say("The hull ticks. The tunnels are green with weed, and something is moving in them.")
    else:
        game.say("Lowlight Station, and the lamps are out. Talk to the commander (USE / F).")
'''},
    "whiteout": {"whiteout.py": '''"""Whiteout's scripts: the relay beacon, and what the cold says.

game.climate (maker.climate) is the level's weather on the ground: game.climate.temp is the air (C),
game.climate.at(pos) the snow and ice there, game.player.warmth how warm you are (0..100).
"""
from andopy_gui import maker


class Beacon(maker.Exit):
    """The relay: it only takes you on once you have stood by its heater long enough to warm up."""

    def touched(self, by):
        if self.game.player.warmth < 50:
            self.say("Your hands are too numb to work the relay. Warm up at the heater first.", every=4.0)
            return
        super().touched(by)


def on_level(game, level):
    if level.name == "The ice moon":
        game.say(f"{game.climate.temp:+.0f} C and a blizzard. Go from heater to heater: the beacon is past the "
                 "last one.")
    else:
        game.say("Warmer here, but the snow still falls. Clear the beasts from the thaw line.")
'''},
    "homestead": {"homestead.py": '''"""Hollowfield Farm's script: a word at the start, and a tip when the pack fills.

The farm itself is built-in work (maker.activities): plots, animals, stations, and traders whose "trade" prop
says what they deal in. game.player.pack holds what you grow; game.player.skills what you've learned.
"""


def on_start(game):
    game.say("The rent's due: 120 gold. Sow the fields, tend the beasts, and sell to Maren and Old Tobin. "
             "I opens your pack.", 7.0)


def on_update(game, dt):
    pack = game.player.pack
    if pack.stacks() >= pack.capacity and not game.flags.get("full"):
        game.flags["full"] = True
        game.say("Your pack is full: sell something to Maren or Old Tobin.")
'''},
    "delve": {"delve.py": '''"""Copperdeep's script: the guild's order, and a word when you've the makings of a bar.

Rocks, the smelter and the traders are built-in work (maker.activities).
"""


def on_start(game):
    game.say("Three copper bars for the guild. Mine copper and coal, then smelt them by the shaft.", 6.0)


def on_update(game, dt):
    pack = game.player.pack
    if pack.count("copper_ore") >= 2 and pack.count("coal") >= 1 and not game.flags.get("can_smelt"):
        game.flags["can_smelt"] = True
        game.say("You've enough for a copper bar: take it to the smelter.")
'''},
}


WORKS_SCRIPT = '''"""Brasswick Works' script: the order, and a word when the line runs.

The belts and machines are built-in (maker.factory): game.works.factory is the procibattle Factory
(made: {item: n} its machines have made; pieces; at(x, z)), and game.works.place(kind, x, z, dir) builds.
"""


def on_start(game):
    game.say("The coal drill isn't linked. Press G to build: lay belt from it to the furnace, so the furnace "
             "gets coal as well as ore.", 8.0)


def on_update(game, dt):
    made = game.works.factory.made.get("copper_bar", 0)
    if made and not game.flags.get("first_bar"):
        game.flags["first_bar"] = True
        game.say("The first bar! Build more drills and furnaces to fill the order faster.")
'''
SCRIPTS["works"] = {"works.py": WORKS_SCRIPT}


def _person(level, pos, name, variant, seed, yaw=0.0, **props):
    return _e(level, "npc", pos, "start", name=name, yaw=yaw,
              model={"asset": "characters/fantasy", "variant": variant, "seed": seed},
              props=dict({"role": "villager", "generated": False}, **props))


def _work(level, kind, pos, what, seed=0, yaw=0.0, **props):
    """A work thing (rock, herb, animal, station) by the start: what is its source, animal or station."""
    from procibattle import work
    asset = work.world_asset(what)[0]
    key = {"rock": "source", "herb": "source", "animal": "animal", "station": "station"}[kind]
    return _e(level, kind, pos, "start", name=work.label(what), yaw=yaw,
              model={"asset": asset, "variant": what, "seed": seed}, props=dict({key: what}, **props))


def homestead():
    d = proj.default_data("third_person", NAMES["homestead"])
    d["about"] = ABOUT["homestead"]
    d["player"]["model"] = {"asset": "characters/fantasy", "variant": "farmer", "seed": 2}
    d["player"]["attack"].update(kind="melee", damage=10, rate=0.7, range=1.8)
    d["player"]["viewmodel"] = None
    d["loot"]["on"] = False
    d["work"].update(capacity=24, tools=["hoe", "watering_can", "milk_pail", "shears"], speed=2.0,
                     items={"wheat_seed": 6, "carrot_seed": 4, "feed": 4})
    farm = proj.new_level("Hollowfield", "region/medieval", "temperate", 11, {"size": 48})
    farm["encounters"]["on"] = False
    farm["environment"].update(sky="day", weather="none")
    farm["goal"] = "work"
    farm["resources"].update(herbs=4, level=1)
    farm["work_goal"].update(gold=120, text="The rent on Hollowfield is due: 120 gold by market day.")
    for k, (x, z) in enumerate([(4.0, 3.0), (4.0, -1.0)]):
        _e(farm, "plot", (x, 0, z), "start", name="Field" if k else "Wheat field",
           model={"asset": "work/field", "variant": "plot", "seed": k, "params": {"cells": 3, "rows": 3}},
           props={"crop": "" if k else "wheat"})
    _e(farm, "plot", (8.0, 0, 1.0), "start", name="Carrot bed",
       model={"asset": "work/field", "variant": "plot", "seed": 2, "params": {"cells": 2, "rows": 3}},
       props={"crop": "carrot", "planted": "carrot", "wet": 60.0})
    _work(farm, "animal", (-5.0, 0, 3.0), "dappled_cow", 1, 90)
    _work(farm, "animal", (-6.0, 0, -1.0), "woolback_sheep", 2, 40)
    for k in range(2):
        _work(farm, "animal", (-3.0 + k, 0, -3.0 - k), "speckled_hen", 1 + k, 120 * k, wander=2.5)
    _work(farm, "station", (1.5, 0, -5.0), "mill", 0, 0)
    _work(farm, "station", (-1.5, 0, -5.0), "oven", 0, 0)
    _work(farm, "station", (-3.5, 0, -6.0), "churn", 0, 20)
    _person(farm, (2.0, 0, 6.0), "Maren the farmer", "farmer", 3, 180, trade="farmer",
            lines=["Sow with the hoe, then water it. Dry soil grows nothing."])
    _person(farm, (-7.0, 0, 5.0), "Old Tobin", "herder", 4, 120, trade="rancher",
            lines=["Feed the beasts first. A fed cow gives milk in good time."])
    _e(farm, "prop", (0.0, 0, 9.0), "start", name="Well",
       model={"asset": "medieval/prop", "variant": "well", "seed": 0})
    d["levels"] = [farm]
    d["scripts"] = ["scripts/homestead.py"]
    return d


def delve():
    d = proj.default_data("third_person", NAMES["delve"])
    d["about"] = ABOUT["delve"]
    d["player"]["model"] = {"asset": "characters/fantasy", "variant": "miner", "seed": 2}
    d["player"]["attack"].update(kind="melee", damage=14, rate=0.7, range=1.9)
    d["player"]["viewmodel"] = None
    d["loot"].update(era="fantasy", drop_chance=0.2)
    d["work"].update(capacity=24, tools=["pickaxe", "smith_hammer"], items={"coal": 4}, speed=1.0)
    mine = proj.new_level("Copperdeep", "dungeon/dungeon", "mine", 6, {"size": 24})
    mine["encounters"].update(level=1, density=0.3)
    mine["goal"] = "work"
    mine["resources"].update(rocks=14, level=1)
    mine["work_goal"].update(have={"copper_bar": 3},
                             text="The guild wants three copper bars from the old seam. Smelt them by the shaft.")
    _work(mine, "rock", (2.5, 0, 2.0), "copper_vein", 1)
    _work(mine, "rock", (-2.5, 0, 2.5), "coal_seam", 2)
    _work(mine, "station", (2.0, 0, -2.0), "smelter", 0, 200)
    _work(mine, "station", (-2.0, 0, -2.0), "anvil", 0, 160)
    _person(mine, (0.0, 0, -3.5), "Brannoc", "miner", 6, 0, trade="miner",
            lines=["Copper's in the green-streaked rock. Coal's the black."])
    _person(mine, (3.5, 0, 0.0), "Ysolde the smith", "blacksmith", 7, 270, trade="blacksmith")
    d["levels"] = [mine]
    d["scripts"] = ["scripts/delve.py"]
    return d


def works():
    d = proj.default_data("third_person", NAMES["works"])
    d["about"] = ABOUT["works"]
    d["player"]["model"] = {"asset": "characters/fantasy", "variant": "miner", "seed": 5}
    d["player"]["attack"].update(kind="melee", damage=12, rate=0.7, range=1.9)
    d["player"]["viewmodel"] = None
    d["loot"]["on"] = False
    d["work"].update(capacity=24, tools=["pickaxe"], items={"stone": 30, "copper_bar": 4}, speed=1.5)
    d["factory"].update(build=True, free=False, pieces=[], speed=1.5)
    yard = proj.new_level("Brasswick", "region/medieval", "temperate", 23, {"size": 48})
    yard["encounters"]["on"] = False
    yard["environment"].update(sky="day", weather="none")
    yard["goal"] = "work"
    yard["resources"].update(rocks=8, herbs=0, level=1)
    yard["work_goal"].update(made={"copper_bar": 6},
                             text="The foundry wants six copper bars out of the works' furnaces.")
    # the line, east from the copper drill in front of the start: drill -> belt -> furnace -> belt -> crate
    # (positions from the start, which the grid rounds to whole tiles)
    _work(yard, "rock", (1.0, 0, -3.0), "copper_vein", 1)
    _e(yard, "machine", (1.0, 0, -3.0), "start", name="Copper drill", yaw=90,
       model={"asset": "factory/machine", "variant": "drill", "seed": 0}, props={"machine": "drill"})
    _e(yard, "belt", (2.5, 0, -3.5), "start", name="Ore line", yaw=90, model=None, props={"length": 4})
    _e(yard, "machine", (7.0, 0, -3.0), "start", name="Furnace", yaw=90,
       model={"asset": "factory/machine", "variant": "furnace", "seed": 0}, props={"machine": "furnace"})
    _e(yard, "belt", (8.5, 0, -3.5), "start", name="Bar line", yaw=90, model=None, props={"length": 2})
    _e(yard, "machine", (10.5, 0, -3.5), "start", name="Bar crate", yaw=90,
       model={"asset": "factory/machine", "variant": "crate", "seed": 0}, props={"machine": "crate"})
    # the coal drill faces the furnace's side, two tiles short of it: the player lays that belt
    _work(yard, "rock", (7.0, 0, 1.0), "coal_seam", 2)
    _e(yard, "machine", (7.0, 0, 1.0), "start", name="Coal drill", yaw=180,
       model={"asset": "factory/machine", "variant": "drill", "seed": 0}, props={"machine": "drill"})
    # the far seam: a drill loads a cart, which takes the ore along the rails to the furnace's south side
    _work(yard, "rock", (12.0, 0, -4.0), "copper_vein", 3)
    _e(yard, "machine", (12.0, 0, -4.0), "start", name="Seam drill", yaw=180,
       model={"asset": "factory/machine", "variant": "drill", "seed": 0}, props={"machine": "drill"})
    _e(yard, "rail", (12.5, 0, -5.5), "start", name="Ore track", yaw=270, model=None, props={"length": 7})
    _e(yard, "rail", (6.5, 0, -4.5), "start", name="Furnace siding", yaw=0, model=None, props={"length": 1})
    _e(yard, "cart", (12.5, 0, -5.5), "start", name="Ore cart", yaw=270,
       model={"asset": "factory/cart", "variant": "cart", "seed": 0}, props={"auto": True})
    _person(yard, (3.0, 0, 0.5), "Hesketh the engineer", "blacksmith", 8, 0, trade="blacksmith",
            lines=["G builds. Lay belt from the coal drill to the furnace: it wants coal as well as ore.",
                   "Drills go on rocks. Stone and copper bars pay for what you build.",
                   "The ore cart runs itself. Climb in (USE) for a ride down the track."])
    d["levels"] = [yard]
    d["scripts"] = ["scripts/works.py"]
    return d


def claim():
    d = proj.default_data("third_person", NAMES["claim"])
    d["about"] = ABOUT["claim"]
    d["player"]["model"] = {"asset": "characters/fantasy", "variant": "miner", "seed": 9}
    d["player"]["attack"].update(kind="melee", damage=14, rate=0.7, range=1.9)
    d["player"]["viewmodel"] = None
    d["loot"].update(era="fantasy", drop_chance=0.2, chest_chance=0.5)
    d["work"].update(capacity=28, tools=["pickaxe", "shovel"], items={"stone": 16, "copper_bar": 4}, speed=1.5)
    d["factory"].update(build=True, free=False, pieces=[], speed=1.5)
    lv = proj.new_level("Greyvein", "voxel/world", "plains", 31, {"size": "medium"})
    lv["encounters"].update(level=1, density=0.15)
    lv["environment"].update(sky="day", weather="none")
    lv["goal"] = "work"
    lv["work_goal"].update(made={"copper_bar": 4},
                           text="The assay office wants four copper bars out of a furnace on your claim.")
    _person(lv, (2.0, 0, 1.0), "Odalric the assayer", "miner", 11, 200, trade="miner",
            lines=["Copper seams show green-brown, coal black, tin grey: there's a few near here.",
                   "G builds. A drill on a seam, belt to a furnace, coal to its side. Mine stone to pay for it.",
                   "Dig with USE: a pickaxe for stone and ore, the shovel for dirt and sand."])
    d["levels"] = [lv]
    return d


BRAMBLE_SCRIPT = '''"""Bramblereach's own rules: Old Wenna's wolves. The places are set in the World and Places tabs;
the hooks below are called by the game (game is andopy_gui.jrpg2d.Game, its flags kept all game).
"""
from procibattle import rpg


def on_start(game):
    game.flags.setdefault("wolves", False)


def on_battle(game, result, beaten):
    if result == "won" and game.flags.get("wolves") and not game.flags.get("wolves_told"):
        game.flags["wolves_told"] = True
        game.say("The pack scatters. Old Wenna will want to hear of this.")


def on_talk(game, person):
    if person["name"] == "Old Wenna" and game.flags.get("wolves") and not game.flags.get("wenna_thanked"):
        game.flags["wenna_thanked"] = True
        game.gold += 50
        game.take(rpg.item("elixir"))
        game.say("Old Wenna presses 50 gold and an elixir into your hands.")
'''
SCRIPTS["bramble"] = {"bramble.py": BRAMBLE_SCRIPT}


def bramble():
    d = proj.default_data("rpg2d", NAMES["bramble"])
    d["about"] = ABOUT["bramble"]
    st = proj.rpg2d_settings(d)
    st["world"].update(seed=4, style="temperate", towns=2, dungeons=2, floors=2, size=56)
    st["party"] = ["knight", "archer", "cleric"]
    st["intro"] = "Bramblereach. Ashwell's gate is just north of here."
    st["won_text"] = "Every dungeon's master is beaten, and Bramblereach sleeps easy."
    sign = proj.new_place(st, "sign", "overworld", (22, 32), "Signpost")
    sign["props"]["text"] = "North: Ashwell. East, over the moor: wolves. Travel in company."
    pack = proj.new_place(st, "fight", "overworld", (27, 34), "Wolf pack")
    pack["props"].update(foes=["wolf", "wolf", "dire_wolf"], level=2, flag="wolves")
    wenna = proj.new_place(st, "person", "town0", (13, 24), "Old Wenna")
    wenna["props"].update(variant="herder", role="shepherd", wander=1, flag="met_wenna",
                          lines=["Wolves took my flock on the moor road, east of the signpost.",
                                 "A whole pack, and a great grey brute leading them.",
                                 "Drive them off and I'll make it worth your while."],
                          gives={"gold": 0, "items": ["health_potion"]})
    aldo = proj.new_place(st, "person", "town0", (18, 21), "Brother Aldo")
    aldo["props"].update(variant="healer", role="healer", lines=["Bless you, traveller. Potions, if you need them."],
                         sells=["health_potion", "mana_potion", "elixir"])
    chest = proj.new_place(st, "chest", "town0", (24, 26), "Forgotten chest")
    chest["props"].update(gold=30, items=["bread", "health_potion"])
    d["scripts"] = ["scripts/bramble.py"]
    return d


HOLLOWSTAR_SCRIPT = '''"""Hollowstar Run's scripts: words on the way, and a reward for the first pirates."""


def on_start(game):
    game.flags["kills"] = 0


def on_system(game, system):
    if system["jumps"] == 0:
        game.say(f"{system['name']}: home space. Shoot asteroids for ore, and sell it at the station.")
    elif system["jumps"] >= 3:
        game.say(f"{system['name']}: raider space. Their flagship can't be far.")


def on_dock(game, station):
    if station.role == "shipyard" and not game.flags.get("yard_tip"):
        game.flags["yard_tip"] = True
        game.say("A shipyard: refit the Tern with what you've unlocked, or trade her in.")


def on_kill(game, ship):
    game.flags["kills"] = game.flags.get("kills", 0) + 1
    if game.flags["kills"] == 3:
        game.player.gold += 300
        game.say("The station guild pays a bounty of 300 credits for your first three raiders.")
'''
SCRIPTS["hollowstar"] = {"hollowstar.py": HOLLOWSTAR_SCRIPT}


def hollowstar():
    from andopy_gui.maker import ships
    d = proj.default_data("space", NAMES["hollowstar"])
    d["about"] = ABOUT["hollowstar"]
    st = proj.space_settings(d)
    st["galaxy"].update(seed=7, shape="cluster", systems=8)
    st.update(start=0, credits=600, pirates=1.0, danger=1, style="augmented", ore_price=40, goal="flagship",
              intro="Hollowstar Run. The lanes outward are thick with raiders: mine, trade, refit, and end them.",
              won_text="The raiders' flagship breaks apart. The Hollowstar lanes are open again.")
    sh = ships.settings(d)
    ships.add_design(sh, "gunship", name="Tern", seed=3)
    ships.add_design(sh, "shuttle", name="Haul Moth", seed=5)
    ships.add_design(sh, "fighter", name="Wisp", seed=2)
    ships.add_design(sh, "frigate", name="Bastion", seed=9)
    sh.update(player="Tern", era="scifi", max_tier=2,
              unlocked=["thruster", "blaster", "fusion", "deflector", "plating", "sensor", "wings", "cargo_pod"])
    d["scripts"] = ["scripts/hollowstar.py"]
    return d


FARHAUL_SCRIPT = '''"""Farhaul Traders' scripts: tips on the way, and a ledger of what you've made."""


def on_start(game):
    game.flags["traded"] = 0
    game.say("Farhaul. Buy where it's made, sell where it's wanted: food from Meadowreach to the mines, "
             "machinery from Ironhollow to the farms. Dock (F) at a world or outpost to trade.", 8.0)


def on_dock(game, place):
    if place.kind == "planet" and game.trade.places.get(game.trade.key(place), {}).get("economy") == "industrial" \\
            and not game.flags.get("yard_tip"):
        game.flags["yard_tip"] = True
        game.say("An industrial world: its yards sell the Brawler, a battleboat, and the Hearthbarge, a "
                 "superfreighter that carries your ships, drones and cargo as a mobile base.")


def on_carrier(game, carrier):
    game.say("Fly up to the Hearthbarge and dock (F): take the helm, swap ships, move cargo, or walk aboard.")


def on_trade(game, good, tonnes, credits):
    game.flags["traded"] = game.flags.get("traded", 0) + abs(tonnes)


def on_mission(game, mission):
    if game.trade.done == 1:
        game.say("Your first contract done. The boards pay more for jobs further away.")
'''
SCRIPTS["farhaul"] = {"farhaul.py": FARHAUL_SCRIPT}


def farhaul():
    from andopy_gui.maker import ships
    d = proj.default_data("space", NAMES["farhaul"])
    d["about"] = ABOUT["farhaul"]
    st = proj.space_settings(d)
    st["galaxy"].update(seed=7, shape="cluster", systems=3)
    st.update(start=0, credits=1500, pirates=0.8, danger=1, style="augmented", ore_price=40, goal="credits",
              goal_credits=150000,
              intro="Farhaul Traders. A courier, a hold, and three systems of markets.",
              won_text="A hundred and fifty thousand credits. You own your lanes now: the Farhaul trade bows to you.")
    st["trade"].update(on=True, traders=1.0, police=1.0, systems=[
        {"planets": [{"name": "Meadowreach", "economy": "agricultural"},
                     {"name": "Ironhollow", "economy": "industrial"}],
         "outposts": [{"name": "Grit Hollow", "economy": "mining"}]},
        {"planets": [{"name": "Lumen Spire", "economy": "hightech"},
                     {"name": "Greenmarch", "economy": "agricultural"}],
         "outposts": [{"name": "Rimstone", "economy": "mining"}]},
        {"planets": [{"name": "Cinderfall", "economy": "industrial"},
                     {"name": "Quillstar", "economy": "hightech"}],
         "outposts": [{"name": "Slagpit", "economy": "mining"},
                      {"name": "Black Lantern", "economy": "haven", "haven": True}]},
    ])
    sh = ships.settings(d)
    ships.add_design(sh, "courier", name="Wren", seed=4)
    ships.add_design(sh, "battleboat", name="Brawler", seed=8)
    ships.add_design(sh, "superfreighter", name="Hearthbarge", seed=6)
    sh.update(player="Wren", era="scifi", max_tier=2,
              unlocked=["thruster", "blaster", "fusion", "deflector", "plating", "sensor", "wings", "cargo_pod",
                        "turret"])
    d["scripts"] = ["scripts/farhaul.py"]
    return d


STARLING_SCRIPT = '''"""Starling Gate's scripts: old Warden Hesper says what's new the first time it matters."""

FIRST = {
    "bat": "Hesper: Bats! They fly straight over, whatever the path does. Cannons can't reach them, arrows can.",
    "beetle": "Hesper: Beetles. Their shells shrug off small hits: use cannons, or a mage, whose bolts go through.",
    "swarmer": "Hesper: Swarmers come by the dozen. Something with a blast, or frost, will hold them.",
    "brute": "Hesper: Brutes are slow and take two lives each. Set a tower to aim at the strongest.",
    "boss": "Hesper: That's the big one. Ten lives if it gets through! Slow it and hit it with all you have.",
}


def on_wave(game, number):
    seen = game.flags.setdefault("seen", [])
    for kind in game.battle.waves[number - 1]["creeps"]:
        if kind in FIRST and kind not in seen:
            seen.append(kind)
            game.say(FIRST[kind], 8.0)
            return


def on_leak(game, creep):
    if not game.flags.get("leaked"):
        game.flags["leaked"] = True
        game.say("Hesper: One got through! The Stone can only take so many.", 5.0)


def on_kill(game, creep):
    if creep["kind"] == "boss":
        game.battle.gold += 40
        game.say("Hesper: It had 40 gold in its belly. I won't ask.")
'''
SCRIPTS["starling"] = {"starling.py": STARLING_SCRIPT}


LARKSPUR_SCRIPT = '''"""Larkspur Cup's script: clean laps are counted, and the season ends with a word."""


def on_track(game, track):
    game.clean = True


def on_hit(game, speed):
    if speed > 5:
        game.clean = False


def on_lap(game, lap, seconds):
    if getattr(game, "clean", False):
        game.flags["clean_laps"] = game.flags.get("clean_laps", 0) + 1
        game.say(f"A clean lap! That's {game.flags['clean_laps']} this season.")
    game.clean = True


def on_won(game):
    game.say("Every round won or placed. Winter can wait.")
'''
THISTLEDOWN_SCRIPT = '''"""Thistledown Trail's script: a heart for every 25 coins, and a word about the first gem."""


def on_coin(game, count):
    run = game.run
    if count % 25 == 0 and run.hearts < run.max_hearts:
        run.hearts += 1
        game.say("Twenty-five coins: a heart back!")


def on_gem(game, count):
    if not game.flags.get("told"):
        game.flags["told"] = True
        game.say("A gem! Find every one in a level for another star.")
'''
SCRIPTS["larkspur"] = {"larkspur.py": LARKSPUR_SCRIPT}
SCRIPTS["thistledown"] = {"thistledown.py": THISTLEDOWN_SCRIPT}


def _cells(*turns):
    """A path's cells from its two ends and the turns between."""
    out = [list(turns[0])]
    for c, r in turns[1:]:
        while out[-1] != [c, r]:
            c0, r0 = out[-1]
            out.append([c0 + (c > c0) - (c < c0), r0 + (r > r0) - (r < r0)])
    return out


def starling():
    d = proj.default_data("tower", NAMES["starling"])
    d["about"] = ABOUT["starling"]
    st = proj.tower_settings(d)
    st.update(maps=[],
              won_text="The gate shuts behind the last of them, and the Starling Stone sings. The road is safe.")
    early = ["arrow", "cannon", "frost", "spikes"]
    later = early + ["mage", "mortar", "mine"]

    def wave(interval, hp, **creeps):
        return {"creeps": creeps, "interval": interval, "hp_scale": hp}
    proj.new_tower_map(st, "The Gate Road", theme="meadow", towers=early, toughness=0.8)
    st["maps"][0].update(
        seed=4, size=36, waves=8, path=_cells((0, 1), (4, 1), (4, 4), (1, 4), (1, 7), (6, 7), (6, 3), (8, 3)),
        ground={"3,2": "pad", "3,3": "pad", "2,5": "pad", "2,6": "pad", "5,6": "pad", "5,2": "pad", "7,4": "pad"},
        wave_list=[wave(1.4, 1.0, slime=6), wave(1.1, 1.0, slime=10), wave(1.0, 1.1, runner=6, slime=5),
                   wave(0.9, 1.2, bat=6, slime=6), wave(1.0, 1.3, beetle=6, runner=5), wave(0.35, 1.4, swarmer=24),
                   wave(0.9, 1.5, brute=3, slime=10), wave(1.0, 1.0, boss=1, runner=8)],
        intro="Hesper: Tap a pad beside the road and build. An arrow tower or two will do for the first of them.")
    proj.new_tower_map(st, "Saltpan Crossing", theme="desert", towers=later)
    st["maps"][1].update(seed=2, size=36, waves=10,
                         intro="Hesper: Mortars reach far, mages pierce armour, and a gold mine pays after every wave.")
    proj.new_tower_map(st, "Rimewater", theme="frost", towers=later + ["missile"], toughness=1.1)
    st["maps"][2].update(seed=2, size=40, waves=12, weather="snow",
                         intro="Hesper: More wings than legs up here. Missiles reach a long way, and only hit flyers.")
    proj.new_tower_map(st, "The Ember Stair", theme="volcano", toughness=1.25)
    st["maps"][3].update(seed=1, size=40, waves=14, weather="embers", sky="dusk",
                         intro="Hesper: The last climb. The old tesla coils and lasers still work: use everything.")
    d["scripts"] = ["scripts/starling.py"]
    return d


def larkspur():
    d = proj.default_data("racing", NAMES["larkspur"])
    d["about"] = ABOUT["larkspur"]
    st = proj.racing_settings(d)
    st.update(tracks=[], paint="race_blue", number=4, seed=8,
              won_text="The Larkspur Cup is yours, dents and all. Same time next year?")

    def track(name, **kw):
        proj.new_stage(st["tracks"], proj.DEFAULTS_RACING_TRACK, name, **kw)
    track("Pocket Kartway", style="kart", seed=5, laps=3, rivals=5, pace="easy",
          intro="Round one. Karts are light: brake late, and let the kerbs do the steering.")
    track("Lanternside", style="street", seed=3, laps=2, rivals=5, sky="dusk",
          intro="Round two, in the streets. The walls don't move, so you'll have to.")
    track("Sallow Wood", style="rally", seed=2, laps=1, rivals=5, weather="rain",
          intro="Round three: dirt, and it's raining. Turn in early and let it slide.")
    track("Larkspur Ring", style="circuit", seed=4, laps=3, rivals=7, pace="hard", corners=[
        [-250, -140, 45], [150, -140, 60], [260, -30, 40], [130, 40, 35], [180, 150, 45], [40, 200, 50],
        [-60, 90, 40], [-180, 170, 45], [-320, 40, 60]],
        intro="The last round, on the grand circuit. Everything you've learned, three times round.")
    d["scripts"] = ["scripts/larkspur.py"]
    return d


def _first_steps():
    """Thistledown Trail's first level, laid out by hand: (rows of tiles, things, what's in the blocks)."""
    width, ground = 84, 16
    grid = [["."] * width for _ in range(ground)] + [["#"] * width for _ in range(4)]
    things, blocks = [], {}

    def fill(c0, c1, r0, r1, tile):
        for r in range(r0, r1):
            for c in range(c0, c1):
                grid[r][c] = tile

    def add(kind, x, y, **kw):
        things.append(dict({"kind": kind, "x": x, "y": float(y)}, **kw))
    add("start", 3.5, ground)
    for x in (8.5, 9.5, 10.5):                              # a run of coins, then a step up and over a gap
        add("coin", x, ground - 0.5)
    fill(13, 18, ground - 2, ground, "#")
    add("coin", 15.5, ground - 2.5)
    fill(20, 22, ground, ground + 4, ".")
    add("coin", 21.0, ground - 2.5)
    for c, what in ((26, "coin"), (28, "heart"), (30, "coin")):      # blocks to bump, bricks to break
        grid[ground - 4][c] = "$"
        blocks[f"{c},{ground - 4}"] = what
    grid[ground - 4][27] = grid[ground - 4][29] = "B"
    add("foe", 34.5, ground, type="walker", range=[31.5, 38.5])
    add("checkpoint", 41.5, ground)
    fill(45, 48, ground - 3, ground - 2, "=")                # ledges up to the first gem
    fill(49, 52, ground - 6, ground - 5, "=")
    add("gem", 50.5, ground - 7.0)
    fill(55, 62, ground + 1, ground + 4, "w")                # a pond with a way over
    fill(55, 62, ground, ground + 1, ".")
    fill(57, 60, ground - 2, ground - 1, "=")
    for x in (57.5, 58.5, 59.5):
        add("coin", x, ground - 2.5)
    add("spring", 66.5, ground)                              # and a spring to the second
    fill(68, 71, ground - 7, ground - 6, "=")
    add("gem", 69.5, ground - 8.0)
    for x in (73.5, 74.5, 75.5):
        add("coin", x, ground - 0.5)
    for x, name in ((6.5, "bush"), (24.5, "flower"), (43.5, "rock"), (64.5, "fern"), (78.5, "flower")):
        add("decor", x, ground, name=name)
    add("goal", 80.5, ground)
    return ["".join(row) for row in grid], things, blocks


def thistledown():
    d = proj.default_data("platformer", NAMES["thistledown"])
    d["about"] = ABOUT["thistledown"]
    st = proj.platformer_settings(d)
    st.update(levels=[], hero="rogue", hearts=3, lives=5,
              won_text="The trail ends where it began, at a kettle and a warm step. Every light on it is lit.")

    def level(name, **kw):
        proj.new_stage(st["levels"], proj.DEFAULTS_PLATFORMER_LEVEL, name, **kw)
    grid, things, blocks = _first_steps()
    level("First Steps", theme="meadow", seed=1, grid=grid, things=things, blocks=blocks,
          intro="Run right, jump the gaps, bump the bonus blocks from below, and land on foes from above.")
    level("Hollow Way", theme="cavern", seed=5, length=110, difficulty=0.25)
    level("Dune Stair", theme="desert", seed=4, length=130, difficulty=0.4)
    level("Rime Ridge", theme="frost", seed=6, length=140, difficulty=0.5, intro="Ice: start stopping early.")
    level("Bramble Keep", theme="castle", seed=2, length=160, difficulty=0.65,
          intro="The last keep on the trail. Its archers don't sleep.")
    d["scripts"] = ["scripts/thistledown.py"]
    return d


LANTERNHOOK_SCRIPT = '''"""Lanternhook Inn's script: the innkeeper's remarks, and what a rowdy card does."""


def on_take(game, player, piece):
    if player == 1:
        n = game.flags["taken"] = game.flags.get("taken", 0) + 1
        if n in (10, 25, 50):
            game.say(f"Maren: That's {n} pieces you've had off my regulars.")


def on_space(game, player, space):
    if space["do"] == "start" and player == 1:
        game.say("Maren: Everyone goes in that ditch once.")


def on_effect(game, name, card, player, target):
    """The Accordionist's own effect: every creature on the table heals by one."""
    if name == "a merry tune":
        for side in game.table.g.sides:
            for unit in side.row:
                if unit.kind == "creature":
                    unit.health = min(unit.most, unit.health + 1)
        game.say("The whole table hums along: everyone feels a little better.")


def on_lost(game):
    game.flags["lost"] = game.flags.get("lost", 0) + 1
    if game.flags["lost"] == 3:
        game.say("Maren: Third time unlucky. The soup's on the house.")
'''
SCRIPTS["lanternhook"] = {"lanternhook.py": LANTERNHOOK_SCRIPT}


def _inn_cards():
    """Lanternhook's cards: the starter set with the inn's own people among them."""
    from andopy_gui.maker import table
    c = table._c
    own = [
        c("cat", "Cellar Cat", 1, 2, 1, "pets/pet:cat_shorthair", words=["swift"]),
        c("hound", "Yard Hound", 2, 2, 3, "pets/pet:shepherd"),
        c("cook", "Maren's Cook", 3, 2, 3, "characters/fantasy:blacksmith",
          effects=[{"do": "buff", "n": 1, "m": 1, "to": "chosen_friend"}]),
        c("player", "Accordionist", 3, 2, 4, "characters/fantasy:bard", rarity="uncommon",
          effects=[{"when": "turn", "do": "script", "name": "a merry tune"}]),
        c("smuggler", "Smuggler", 4, 4, 2, "characters/fantasy:rogue", rarity="uncommon",
          effects=[{"when": "attack", "do": "draw", "n": 1}]),
        c("wreck", "Wreck Ghost", 5, 4, 4, "creatures/undead:ghost", words=["drain"], rarity="rare",
          effects=[{"when": "death", "do": "summon", "n": 2, "card": "rat"}]),
        c("fog", "Sea Fog", 3, kind="spell", art="icon:portal", rarity="rare",
          effects=[{"do": "freeze", "to": "all_foes"}]),
        c("drake", "Harbour Drake", 7, 6, 7, "creatures/beast:drake", words=["ward"], rarity="legend",
          effects=[{"do": "damage", "n": 3, "to": "chosen_foe"}]),
    ]
    return [dict(x) for x in table.STARTER] + own


def lanternhook():
    d = proj.default_data("table", NAMES["lanternhook"])
    d["about"] = ABOUT["lanternhook"]
    st = proj.table_settings(d)
    st.update(tables=[], cards=_inn_cards(), suits="fable", back=8, deck_size=20,
              deck={"rat": 2, "goblin": 2, "wolf": 2, "guard": 2, "healer": 2, "scribe": 1, "bear": 2, "spark": 2,
                    "cat": 2, "hound": 2, "draught": 1},
              spare={"moth": 1, "spider": 1, "scribe": 1},
              won_text="Maren hangs your name by the fire, under the fish. You're a regular now.")

    def table(name, kind, **kw):
        proj.new_stage(st["tables"], proj.DEFAULTS_TABLE_TABLE, name, kind=kind, **kw)
    table("The Snug", "board", board={"game": "draughts"}, skill="easy", foe="Old Tam", seed=1,
          intro="Old Tam's table. Draughts: if you can take, you must.")
    path = ([[c, 5] for c in range(8)] + [[8, 5], [8, 4], [8, 3]] + [[c, 3] for c in range(7, 1, -1)]
            + [[1, 3], [1, 2], [1, 1]] + [[c, 1] for c in range(2, 9)] + [[9, 1], [9, 0], [8, 0], [7, 0], [6, 0]])
    table("The Coast Road", "track", foe="Pim", look="sand", seed=3, track={
        "path": path, "players": 3, "tokens": 1, "exact": False, "spaces": {
            "3": {"do": "on", "n": 3, "text": "A lift on the milk cart"}, "5": {"do": "card"},
            "8": {"do": "miss", "text": "You stop to look at the boats"}, "11": {"do": "card"},
            "13": {"do": "to", "n": 20, "text": "The smugglers' tunnel!"}, "15": {"do": "back", "n": 4,
                                                                               "text": "Wrong turning"},
            "17": {"do": "safe"}, "19": {"do": "again", "text": "Downhill all the way"}, "22": {"do": "card"},
            "24": {"do": "start", "text": "Into the ditch, and back to the start"}, "27": {"do": "swap"},
            "29": {"do": "back", "n": 3, "text": "The gate's shut"}},
        "cards": [{"text": "A tail wind", "do": "on", "n": 2}, {"text": "A loose bootlace", "do": "back", "n": 1},
                  {"text": "Somebody's left soup out", "do": "miss"},
                  {"text": "You know a short cut", "do": "on", "n": 4},
                  {"text": "Gulls take your lunch", "do": "back", "n": 3},
                  {"text": "The sun comes out", "do": "again"}]},
          intro="A race up the coast road to the inn. Tap to throw the dice.")
    table("Rainy Afternoon", "patience", seed=0, look="felt", patience={"layout": "cells", "fair": True},
          intro="Four spaces to park a card in. Build down by turns of light and dark, and send every suit home.")
    table("Warren", "board", foe="Nell", seed=4, look="felt", board={
        "game": "own", "cols": 7, "rows": 8, "goal": "reach", "holes": [[1, 3], [5, 4]],
        "pieces": {
            "R": {"name": "Rabbit", "art": "pets/pet:rabbit@3",
                  "steps": [{"dirs": "forward", "range": 1, "take": "never"},
                            {"dirs": [[1, 2], [-1, 2]], "take": "yes"}]},
            "B": {"name": "Boar", "art": "creatures/beast:boar", "steps": [{"dirs": "straight", "range": 2}]}},
        "setup": ["rrrrrrr", "..b.b..", ".......", ".......", ".......", ".......", "..B.B..", "RRRRRRR"]},
          intro="Nell made this one up. Rabbits hop on, or leap like a knight; boars charge two. First across wins.")
    table("Penny a Card", "duel", foe="Pim", seed=5, skill="easy", duel={
        "foe_health": 16, "foe_deck": {"rat": 4, "goblin": 4, "wolf": 4, "hound": 3, "bear": 2, "spark": 2,
                                       "guard": 2}, "prize": ["player", "cook", "golem"]},
          intro="Drag a card on to the table to play it, and a creature on to what it attacks. Hold a card to read it.")
    table("King's Table", "board", foe="Old Tam", seed=6, look="sand", board={"game": "kings_table"},
          intro="Get your king to a corner. He's taken only when he's hemmed in on every side.")
    table("The Back Room", "duel", foe="The Smugglers", seed=7, look="slate", duel={
        "foe_deck": {"cat": 3, "smuggler": 3, "spider": 2, "moth": 3, "scribe": 2, "orc": 2, "fog": 1, "spark": 3,
                     "goblin": 3}, "prize": ["smuggler", "fog", "orc", "drake"]},
          intro="They play fast. New cards you've won wait in your deck: choose from it before you sit down.")
    table("Last Orders", "duel", foe="Maren", seed=8, skill="sharp", look="wood", duel={
        "foe_health": 25, "foe_deck": {"cook": 2, "player": 2, "guard": 3, "golem": 2, "wreck": 2, "ogre": 2,
                                       "healer": 2, "bear": 2, "draught": 2, "hail": 1, "lantern": 1, "hound": 3},
        "prize": ["wreck", "lantern"]}, intro="Maren turns the sign to Closed and pulls up a chair.")
    d["scripts"] = ["scripts/lanternhook.py"]
    return d


STONEWAKE_SCRIPT = '''"""Stonewake March's script: the crew keep count, and the Hollow King's fall is marked."""


def on_mission(game, mission):
    game.flags["felled"] = 0


def on_wave(game, number):
    if game.battle.goal == "waves" and number == 2:
        game.say("Two waves deep. The guns run hot: let them cool, and use your feet.")


def on_kill(game, foe):
    game.flags["felled"] = game.flags.get("felled", 0) + 1
    if foe.kind == "rival":
        game.say("The Hollow King is down! They'll hear that in the next valley.")
    elif game.flags["felled"] == 20:
        game.say("Twenty down. The crew are chalking them up on the bulkhead.")


def on_mark(game, number):
    if number == 1:
        game.say("First marker reached. Follow the arrow at the top to the next.")
'''
SCRIPTS["stonewake"] = {"stonewake.py": STONEWAKE_SCRIPT}


def stonewake():
    d = proj.default_data("titan", NAMES["stonewake"])
    d["about"] = ABOUT["stonewake"]
    st = proj.titan_settings(d)
    st.update(missions=[], titan="warden", seed=6,
              won_text="Stonewake stands. The valley sends its thanks, and a bill for the footprints.")

    def mission(name, goal, **kw):
        proj.new_stage(st["missions"], proj.DEFAULTS_TITAN_MISSION, name, goal=goal, **kw)
    mission("Walking the Bounds", "reach", land="hills", seed=3, count=3, wave_list=[{"tank": 3}], decks=True, lives=3,
            intro="Take the chair when you're ready. Once round the markers, and mind the farms.")
    mission("The Lights of Stonewake", "defend", land="plains", seed=5, place="power", sky="dusk", lives=2,
            wave_list=[{"tank": 4}, {"striker": 3, "tank": 2}, {"crab": 2, "assault": 2}],
            intro="They want the power station. Stand in front of it.")
    mission("Quiet the Canyon", "destroy", land="canyon", seed=4, count=4, titan="paladin", lives=2,
            wave_list=[{"raptor": 3}, {"bomber": 2}],
            intro="Four bunkers in the canyon. The Paladin is quick on its feet: get close, and stamp.")
    mission("The Winter Road", "waves", land="tundra", seed=8, titan="seraph", weather="snow", lives=2,
            wave_list=[{"spider": 4}, {"striker": 3, "bomber": 2}, {"siege": 1, "tank": 5}],
            intro="Snow on the road, and something's moving in it. The Seraph turns fast: use that.")
    mission("The Hollow King", "waves", land="mountains", seed=2, titan="bastion", sky="storm", lives=2,
            wave_list=[{"assault": 3, "tank": 3}, {"siege": 2, "bomber": 2}, {"rival": 1, "raptor": 3}],
            intro="Their own titan is coming down the pass. So is ours: this time you have the Bastion.")
    d["scripts"] = ["scripts/stonewake.py"]
    return d


TAMARISK_SCRIPT = '''"""Tamarisk Mail's script: Postmistress Odile's remarks on the way."""


def on_trip(game, trip):
    if trip["craft"] == "dinghy" and not game.flags.get("sailed"):
        game.flags["sailed"] = True
        game.say("Odile: No engine in this one. If the sail goes slack, turn away from the wind.")


def on_delivered(game, load, island):
    n = game.flags["delivered"] = game.flags.get("delivered", 0) + 1
    if n == 3:
        game.say("Odile: Three delivered! You'll be wanting a cap and a bicycle next.")


def on_aboard(game, left):
    if left == 1:
        game.say("Odile: Just one more out there. Don't lose sight of the smoke.")


def on_wreck(game, how):
    n = game.flags["wrecks"] = game.flags.get("wrecks", 0) + 1
    if n in (1, 5):
        game.say("Odile: You're all right, and that's what counts. The post can dry out."
                 if n == 1 else "Odile: Five now. We're running short of boats, dear.")
'''
SCRIPTS["tamarisk"] = {"tamarisk.py": TAMARISK_SCRIPT}


def tamarisk():
    d = proj.default_data("voyage", NAMES["tamarisk"])
    d["about"] = ABOUT["tamarisk"]
    st = proj.voyage_settings(d)
    st.update(trips=[], seed=3, won_text="Every letter delivered, every buoy still where it was. The isles thank you.")

    def trip(name, craft, goal, **kw):
        proj.new_stage(st["trips"], proj.DEFAULTS_VOYAGE_TRIP, name, craft=craft, goal=goal, **kw)
    trip("Harbour Test", "rib", "course", seed=4, count=8, sea=1, islands=4,
         intro="Round the buoys, red and green to either side. It's how everyone starts.")
    trip("The Morning Post", "floatplane", "deliver", seed=2, count=3, sea=1, islands=5, sky="dawn",
         intro="Full throttle, then ease the stick back. Come down on the water by each jetty.")
    trip("Regatta Day", "dinghy", "course", seed=7, count=8, sea=2, islands=4, rivals=4, pace="easy",
         intro="A dinghy won't sail straight at the wind. Watch the sail, and steer for where it fills.")
    trip("Mayday", "light_heli", "rescue", seed=5, count=4, sea=4, islands=4, weather="rain", sky="storm",
         intro="Four people in the water and more weather coming. Hover low over the smoke until they're aboard.")
    trip("Strip to Strip", "highwing", "deliver", seed=4, count=3, sea=2, islands=5, sky="dusk",
         intro="Wheels this time. Line up early, come in slowly, and let her settle.")
    trip("The Tamarisk Cup", "fighter", "course", seed=6, count=12, sea=2, islands=5, rivals=4,
         intro="The last race of the summer, through the rings. Bank hard and don't look down.")
    d["scripts"] = ["scripts/tamarisk.py"]
    return d


KETTLEFORD_SCRIPT = '''"""The Kettleford Watch: what happens in the middle of things.
The game is a maker.tactics_play.Skirmishes: game.battle is the fight, game.bring() adds somebody to it, game.tell() has
somebody speak."""


def on_battle(game, battle):
    game.flags["shouted"] = False


def on_round(game, number):
    name = game.list()[game.index]["name"]
    if name == "The Ford" and number == 3:
        if game.bring("wolf", (1, 9)):
            game.tell("Wick", "Wolf! Over by the trees, on the far bank.")
    elif name == "Hold the Mill" and number == 4:
        friend = game.bring("knight", (game.battle.field.w // 2, 0), side=0, name="The miller")
        if friend:
            game.tell("The miller", "Get away from my mill!")


def on_kill(game, foe, by):
    if game.list()[game.index]["kind"] == "hunt" and not foe.boss and not game.flags.get("shouted"):
        game.flags["shouted"] = True
        game.tell("The Toll-King", "That one owed me money!")


def on_fallen(game, hero):
    game.flags["fallen"] = game.flags.get("fallen", 0) + 1
'''
SCRIPTS["kettleford"] = {"kettleford.py": KETTLEFORD_SCRIPT}

FORD = dict(
    ground=["...,........", "...,,.......", "....,.......", "....,,......", ".....,......",
            "~~...,...~~~", "ww~~~=~~~www", "www~w=ww~~~~", ".~~..,....~.", ".....,......", "....,,......",
            "....,.......", "...,,.......", "...,........"],
    heights=["221111111222", "211111111122", "110000000112", "100000000011", "000000000000", "000000000000",
             "000000000000", "000000000000", "000000000000", "100000000001", "110000000011", "110000000011",
             "100000000001", "000000000000"],
    things=["T........T.T", "..........T.", "T.R......b..", ".......bb...", "b.......b.R.", "............",
            "............", "............", "............", "R..c....b...", "...c.....b.T", "T.........TT",
            "TT.......$..", "T.........T."],
    starts=[[7, 1], [6, 1], [8, 1], [6, 0], [7, 0], [8, 0]],
    foes=[dict(kind="goblin", at=[6, 9]), dict(kind="goblin", at=[8, 10]), dict(kind="goblin", at=[3, 9]),
          dict(kind="goblin_archer", at=[9, 12])], waves=[], size=[12, 14])
HALL = dict(
    ground=["____________"] * 3 + ["_____,,_____"] * 2 + [
            "mm___,,___mm", "mmm__,,__mmm", "~~mm_,,_mm~~", "~~~mm,,mm~~~",
            "ww~~m==m~~ww", "www~~==~~www", "ww~~m==m~~ww", "~~mm.,,.mm~~", "mm...,,...mm", ".....,,.....",
            "....,,,,...."],
    heights=["333333333333", "333333333333", "333322223333", "222222222222", "222211112222", "111111111111",
             "000000000000", "000000000000", "000000000000", "000000000000", "000000000000", "000000000000",
             "000000000000", "000000000000", "000000000000", "000000000000"],
    things=["#..........#", "#.$......$.#", "#..........#", "##..c..c..##", "............", "..o......o..",
            "............", "............", "............", "............", "............", "............",
            "............", "b....c......", "T..R....c..T", "T..........T"],
    starts=[[6, 0], [5, 0], [7, 0], [4, 0], [6, 1], [5, 1]],
    foes=[dict(kind="raider", at=[6, 14], boss=True, name="The Toll-King", level=5),
          dict(kind="sergeant", at=[4, 13]), dict(kind="bowman", at=[9, 13]), dict(kind="bowman", at=[2, 12]),
          dict(kind="outlaw", at=[7, 10]), dict(kind="outlaw", at=[4, 10]), dict(kind="hedge_mage", at=[7, 13])],
    waves=[], size=[12, 16])


def kettleford():
    d = proj.default_data("tactics", NAMES["kettleford"])
    d["about"] = ABOUT["kettleford"]
    d["tactics"] = dict(
        seed=5, gold=60, won_text="The road is open, the mill is turning, and the watch can go home.",
        heroes=[dict(name="Marrin", cls="knight", look=2), dict(name="Wick", cls="archer", look=5),
                dict(name="Nessa", cls="cleric", look=3), dict(name="Fenn", cls="mage", look=4),
                dict(name="Garrod", cls="barbarian", look=7, level=3, joins=4),
                dict(name="Lark", cls="rogue", look=6, level=3, joins=5)])
    st = proj.tactics_settings(d)
    st["battles"] = []

    def battle(name, kind, theme, **kw):
        proj.new_stage(st["battles"], proj.DEFAULTS_TACTICS_BATTLE, name, kind=kind, theme=theme, **kw)
    battle("The Ford", "rout", "meadow", sky="day", weather="none", pay=60, **copy.deepcopy(FORD),
           lines=["Wick: Goblins, this side of the forest? They'll have the ford by noon.",
                  "Marrin: Then we'll have it by eleven. Stay close, and mind the river."],
           after=["Nessa: They were running from something, you know. Not at us."])
    battle("The Miller's Boys", "rescue", "wood", seed=12, sky="overcast", weather="none", pay=90, gang="outlaws",
           lines=["Fenn: The miller says they took his boys up the wood road.",
                  "Marrin: Get to the cages, get them back here. Nobody's a hero today."])
    battle("Hold the Mill", "hold", "meadow", seed=7, limit=6, level=2, sky="dusk", weather="rain", pay=120,
           gang="outlaws", waves=[[2, {"outlaw": 2}], [4, {"outlaw": 1, "bowman": 1}]],
           lines=["Wick: There's lanterns on the hill. A lot of lanterns.",
                  "Marrin: Six rounds until the village is up and armed. Keep them off that standard."])
    battle("Engines in the Snow", "wreck", "fell", seed=9, level=3, most=5, pay=160, gang="goblins",
           lines=["Garrod: You're going up the fell? For the engines? I'm coming. I hate engines."])
    battle("Under the Old Stones", "seize", "crypt", seed=4, level=4, most=5, pay=200,
           lines=["Lark: The Toll-King's gold comes through here. I should know. I used to carry it.",
                  "Nessa: And what else comes through here?", "Lark: ...Best be quick."])
    battle("The Toll-King", "hunt", "marsh", level=4, most=6, sky="storm", weather="storm", pay=400,
           **copy.deepcopy(HALL),
           lines=["The Toll-King: Everybody pays to use my road.", "Marrin: We've come about that."],
           after=["Wick: So who mends the road now?", "Marrin: We do. Monday."])
    d["scripts"] = ["scripts/kettleford.py"]
    return d


ROOKERY_SCRIPT = '''"""Rookery Lane's script: Marjorie next door, and the rooks."""


def on_farm(game, farm):
    game.flags["farms"] = game.flags.get("farms", 0) + 1


def on_worked(game, field, job):
    jobs = game.flags.setdefault("jobs", [])
    if job in jobs:
        return
    jobs.append(job)
    words = {"ploughed": "Straight as a die. Well, nearly.",
             "sown": "That's the hard part done. Now it's up to the sky.",
             "mown": "Smell that! Turn it, and let it dry before you bale.", "harvested": "Every last ear. Good work."}
    if job in words:
        game.say("Marjorie: " + words[job])


def on_day(game, day):
    if day == 2:
        game.farm.store["hay"] = game.farm.store.get("hay", 0) + 1
        game.tell("Marjorie left you a bale of hay in the barn")
    elif day == 5:
        lost = min(20, max(0, int(game.farm.coins)))
        game.farm.coins -= lost
        game.tell("The rooks have been at the seed: 20 coins' worth gone", False)


def on_order(game, order):
    game.say(f"Marjorie: They're saying in {order['who']} that you keep your word.")
'''
SCRIPTS["rookery"] = {"rookery.py": ROOKERY_SCRIPT}


def rookery():
    d = proj.default_data("farm", NAMES["rookery"])
    d["about"] = ABOUT["rookery"]
    st = proj.farm_settings(d)
    st.update(farms=[], neighbour="Marjorie Fettle",
              won_text="From the merchant's to the top of the hill, they all know whose lane it is. The kettle's on.")

    def farm(name, goal, count, fields=None, **kw):
        if fields is not None:
            keys = ("title", "side", "at", "across", "along", "price", "start", "grown")
            fields = [dict(zip(keys, f)) for f in fields]
        proj.new_stage(st["farms"], proj.DEFAULTS_FARM_FARM, name, goal=goal, count=count, fields=fields, **kw)
    farm("Hay While It Shines", "sell", 12, [("Rookery Meadow", "far", 6, 34, 40, 0, "grass", 1.0),
                                             ("Church Strip", "yard", 70, 20, 36, 0, "grass", 1.0)],
         what="hay", seed=3, limit=6, par=2, season="summer", weather="dry", shop=False, herd=0, coins=300,
         machines=["utility", "mower", "classic", "tedder", "baler", "bale_trailer"],
         intro="Mow it, turn it, let it dry, then bale it and take it down the lane. A hand can do any of it for you.")
    farm("Harvest Home", "sell", 24, [("Long Acre", "far", 40, 40, 52, 0, "wheat", 1.1),
                                      ("Barn Field", "yard", 76, 26, 40, 0, "wheat", 0.9),
                                      ("Brook Piece", "far", -44, 30, 44, 0, "rape", 1.0)],
         what="wheat", seed=5, limit=5, par=1, season="summer", shop=False, coins=600,
         machines=["combine", "utility", "trailer", "classic", "baler"],
         intro="It's ripe, and it won't wait. Put a hand on the combine, and keep the trailer beside it.")
    farm("The Herd", "herd", 8, [("Home Field", "yard", 66, 24, 34, 0, "stubble"),
                                 ("Church Meadow", "far", 2, 36, 40, 0, "grass", 1.0),
                                 ("Brook Meadow", "far", -62, 40, 40, 1400, "grass", 1.0)],
         seed=8, limit=16, par=8, coins=1200, herd=2,
         machines=["classic", "plough", "harrow", "drill", "trailer", "mower", "tedder"],
         intro="Cows give milk by the hay they get, and milk buys more cows.")
    farm("As Promised", "orders", 4, seed=11, limit=24, par=15, coins=4000, season="autumn",
         machines=["utility", "cultivator", "drill", "trailer", "classic", "mower", "bale_trailer"],
         intro="People along the valley want things, and by a day. See what they're after in the Market.")
    farm("The Whole Lane", "fields", 0, [("Garden Field", "yard", 62, 20, 26, 0, "stubble"),
                                         ("Church Meadow", "far", 0, 28, 32, 0, "grass"),
                                         ("Rookery Bank", "far", 62, 40, 50, 1100, "stubble"),
                                         ("Miller's Corner", "yard", -72, 36, 44, 1500, "stubble"),
                                         ("Hill Top", "yard", 124, 54, 50, 2600, "wheat", 0.4)],
         seed=2, par=24, coins=1200, machines=["classic", "plough", "harrow", "drill", "trailer"],
         intro="Not much to look at, is it? But it's yours, and so could all the rest of it be.")
    d["scripts"] = ["scripts/rookery.py"]
    return d


CUTTLEWICK_SCRIPT = '''"""Cuttlewick Sound's script: Aunt Dot on the tender, who collects teapots."""

ODD = ("a teapot", "another teapot", "one boot", "half a trombone", "a teapot with a crab in it", "a very wet hat")


def on_dive(game, dive):
    game.flags["dives"] = game.flags.get("dives", 0) + 1


def on_found(game, kind):
    n = game.flags["found"] = game.flags.get("found", 0) + 1
    if n % 5 == 0:
        what = ODD[(n // 5 - 1) % len(ODD)]
        game.sea.coins += 25
        game.tell(f"There was {what} with it. Aunt Dot gave you 25 coins")


def on_letter(game, title):
    game.say(f"Aunt Dot: Read me the one from the {title.replace('The ', '')} again?")


def on_job(game, job):
    game.say("Aunt Dot: I told them you were the one to ask.")


def on_rescued(game, why):
    game.tell("Aunt Dot has put a blanket round you", True)
'''
SCRIPTS["cuttlewick"] = {"cuttlewick.py": CUTTLEWICK_SCRIPT}


def cuttlewick():
    d = proj.default_data("dive", NAMES["cuttlewick"])
    d["about"] = ABOUT["cuttlewick"]
    st = proj.dive_settings(d)
    st.update(dives=[], tender="Aunt Dot, topside",
              won_text="Aunt Dot has put the kettle on, there are eleven teapots to choose from, and the whole Sound "
                       "knows your boat by its paint.")

    def dive(name, goal, count, wrecks=None, **kw):
        if wrecks is not None:
            wrecks = [dict(title=t, kind=k, at=at, **more) for t, k, at, more in wrecks]
        proj.new_stage(st["dives"], proj.DEFAULTS_DIVE_DIVE, name, goal=goal, count=count, wrecks=wrecks, **kw)
    dive("Second Post", "letters", 0, [
        ("The Penny Stamp", "trawler", [90, -330], {"known": True, "letter":
         "To whoever finds the post: sorry it's late. The engine stopped, then the pumps, then the kettle. We've all "
         "gone off in the raft with the parcels. The letters are heavy, so we've left them where they'll keep. Some "
         "are aboard the Marigold, out past the weed. Yours damply, the Postmaster."}),
        ("Marigold", "yacht", [-190, -330], {"known": True, "letter":
         "Dear Hal, I said I'd write every week and I have, but the boat that carries them seems to have a hole in it. "
         "The answer is yes, by the way. It was yes in March as well. Come to tea. Dot."}),
        ("Old Grumbler", "longship", [-60, -170], {"letter":
         "Dear Dot, I've had no answer, so I'm coming to ask you in person. If this boat's as slow as it is old, put "
         "the kettle on around Tuesday. Hal. (Underneath, in pencil: it sank, but only up to my hat. I walked.)"})],
         seed=4, par=7, work=[], coins=60,
         intro="Aunt Dot's lost post is down there somewhere. Two of the wrecks are on the chart: T takes you there.")
    dive("Say Cheese", "photos", 6, seed=6, boats=["skipjack"], limit=14, par=6, work=[], shop=False, hour=9,
         gear={"lamps": 1}, intro="Six kinds of animal for the guide book. Get close, and have them in front of you.")
    dive("Odd Jobs", "jobs", 3, seed=9, par=14, coins=150,
         intro="The bases have boards with work on them. Talk to whoever's by it.")
    dive("The Brass Band", "strip", 0, [
        ("The Silver Cornet", "merchantman", [40, 40], {"known": True, "guard": True, "letter":
         "The Cuttlewick Silver Band, on tour. If found, please return the big trumpets, and tell the octopus that he "
         "can't have the tuba back."}),
        ("The Second Violin", "tug", [-260, -120], {})],
         what="The Silver Cornet", seed=12, start="green", boats=["drayhorse"], bags=4,
         gear={"hull": 1, "torch": 1, "lamps": 1}, coins=120, limit=30, par=12, work=[],
         intro="Everything that's down there, please. If he takes hold of you: lamps out, motors off, and wait.")
    dive("A Boat of Your Own", "coins", 2500, seed=3, par=30,
         intro="A small boat, a little money, and a sea with eleven wrecks in it. The rest's up to you.")
    d["scripts"] = ["scripts/cuttlewick.py"]
    return d


PENNYWORT_SCRIPT = '''"""Pennywort Waters' script: Great-uncle Wick, who has always caught a bigger one."""

TALES = ("Mine was so big it had moss on it.", "I had one that size once. I used it for bait.",
         "I knew its grandfather.", "In my day they jumped into the hat.")


def on_caught(game, catch):
    n = game.flags["caught"] = game.flags.get("caught", 0) + 1
    if catch.name:
        game.say(f"Wick: Well, I'll be. {catch.name}. I've nothing to say. Write down the date.")
    elif n % 3 == 1:
        game.say("Wick: " + TALES[n // 3 % len(TALES)])


def on_lost_fish(game, how):
    lost = game.flags["lost"] = game.flags.get("lost", 0) + 1
    if how == "snap":
        game.say("Wick: Let it run when it wants to run. You'd want to, too.")
    elif lost % 3 == 0:
        game.career.coins += 5
        game.say("Wick: Here, five coins for a bun. We'll say no more about it.")


def on_match(game, place):
    game.say("Wick: I told everyone at the tea tent." if place == 1 else "Wick: It was the sun in your eyes.")
'''
SCRIPTS["pennywort"] = {"pennywort.py": PENNYWORT_SCRIPT}


def pennywort():
    d = proj.default_data("fishing", NAMES["pennywort"])
    d["about"] = ABOUT["pennywort"]
    st = proj.fishing_settings(d)
    st.update(outings=[], mate="Great-uncle Wick",
              won_text="Great-uncle Wick has given you his peg by the door, and hung his hat on the nail. The whole of "
                       "Pennywort says yours was the bigger fish.")

    def outing(name, goal, count, water, **kw):
        proj.new_stage(st["outings"], proj.DEFAULTS_FISHING_OUTING, name, goal=goal, count=count, water=water, **kw)
    outing("Behind the Church", "catch", 4, "pond", title="Church Pond", seed=3, weather="clear", legend=False, par=8,
           stock={"sunfish": 6, "perch": 4}, fish=24,
           intro="Hold CAST, or Space, to draw the rod back, and let go. When the float goes right under: STRIKE.")
    outing("The Duchess", "legend", 1, "pond", title="Dovecote Water", seed=8, hour=5.0, weather="cloud", limit=30,
           par=9, stock={"sunfish": 5, "carp": 1, "koi": 1}, fish=9, rods=["lake"], lures={"bread": 30, "corn": 20},
           weeds=[[-13, 2, 3.5]], lilies=[[6, 0, 3], [10, 4, 2.5], [2, 5, 2]], snags=[], holes=[[7, 2, 6]],
           stands=[{"name": "The dovecote steps", "kind": "dock", "at": [5, -14]},
                   {"name": "The far reeds", "kind": "bank", "at": [-9, 0]}],
           legend={"name": "The Duchess", "species": "koi", "weight": 12.5, "hours": [5, 11]},
           intro="She's under the lilies until eleven, and she likes bread. Don't splash.")
    outing("Four Sorts of Trouble", "kinds", 4, "river", title="The Penny Brook", seed=5, hour=7.0, par=14, coins=60,
           stock={"trout": 4, "perch": 4, "bass": 2, "catfish": 2, "salmon": 1}, rods=["brook"],
           lures={"worm": 30, "fly": 1, "spinner": 1},
           intro="The trout like a fly, and the perch like anything. Q is the tackle box.")
    outing("The Fete", "match", 2, "lake", title="Hollin Mere", seed=2, hour=8.0, weather="cloud", rods=["brook"],
           lures={"worm": 30, "minnow": 12, "spinner": 1, "crank": 1}, seconds=300, rivals=4, skill=0.2,
           intro="Your best three fish go on the scales. Five minutes, and tea after.")
    outing("Under the Ice", "weight", 8, "ice", title="Coldharbour Pool", seed=4, hour=9.0, par=9,
           rods=["lake", "brook"], lures={"worm": 30, "minnow": 16, "spoon": 1}, coins=50,
           intro="Let it down, then little lifts. The sounder shows what's looking at it.")
    outing("Supper for Forty", "ask", 2, "sea", title="Pennywort Pier", seed=6, hour=6.0, par=16, coins=80,
           stock={"bream": 6, "cod": 4, "flatfish": 4}, deep=18, fish=60, rods=["lake"], legend=False,
           lures={"worm": 30, "strip": 30}, intro="Look in the BAG to see who wants what. They all want it today.")
    outing("A Rod of Your Own", "coins", 300, "lake", title="Hollin Mere", seed=2, hour=6.0, par=25, coins=0,
           lures={"worm": 30, "bread": 10}, intro="Wick's old rod, a tin of worms, and a shop with a better rod in it.")
    d["scripts"] = ["scripts/pennywort.py"]
    return d


MARLWICK_SCRIPT = '''"""The Marlwick Line's script: Buffer, the station cat, who rides wherever there might be fish."""

NAPS = ("Buffer has gone to sleep on the coal.", "Buffer is watching the pressure gauge. It might be a mouse.",
        "Buffer has got on, and is being told she's a good girl.", "Buffer has got off. She'll be back for the fish.")


def on_called(game, station, off, late):
    n = game.flags["calls"] = game.flags.get("calls", 0) + 1
    if off < 0.5:
        game.say(f"{station}, right on the mark! Buffer hardly opened an eye.")
    elif off > 5:
        game.say("Buffer slid the length of the footplate, and says so.")
    elif n % 3 == 0:
        game.say(NAPS[n // 3 % len(NAPS)])


def on_beasts(game):
    game.say("Buffer is on the front step, being a tiger at them. You'd better whistle.")


def on_uncoupled(game, wagons):
    if not game.flags.get("wagons"):
        game.flags["wagons"] = True
        game.say("Buffer has inspected the wagon. There's no fish in it.")


def on_run_won(game, stars):
    if stars == 3:
        game.flags["fish"] = game.flags.get("fish", 0) + 1
'''
SCRIPTS["marlwick"] = {"marlwick.py": MARLWICK_SCRIPT}


def marlwick():
    d = proj.default_data("railway", NAMES["marlwick"])
    d["about"] = ABOUT["marlwick"]
    st = proj.railway_settings(d)
    st.update(runs=[], guard="Guard Osk",
              won_text="They've painted your name on the lamp-room door, under Buffer's. The kettle's on, the signals "
                       "are all at danger, and nobody wants a train until morning.")
    home = [{"kind": "station", "name": "Marlwick"}, {"kind": "works", "works": "farm", "name": "Cobb's Dairy"},
            {"kind": "station", "name": "Little Hedge"}, {"kind": "yard", "name": "Marlwick Yard"},
            {"kind": "station", "name": "Tern Halt"}, {"kind": "works", "works": "cannery", "name": "Tern Cannery"}]
    line = dict(theme="vale", title="The Marlwick Line", seed=3, sites=home)

    def run(name, goal, **kw):
        proj.new_stage(st["runs"], proj.DEFAULTS_RAILWAY_RUN, name, goal=goal, **kw)
    run("The First Train", "call", stops=[1, 2], cars=2, traffic=0, herds=False, ease=1.5, hour=6.5, **line,
        intro="Push the lever up to go, and pull it down to stop. Stop with the engine at the mark, then DOORS.")
    run("The Milk", "goods", fetch=0, leave=1, wagons=2, traffic=0, ease=1.5, hour=7.5, **line,
        intro="Go past the points at the dairy, set them, and back in at a walk until you feel the wagons.")
    run("Buffer's Puzzle", "sort", sides=[[3, 1], [2], []], want=[1, 2, 3], hour=9.0, **line,
        intro="Stand them 1, 2, 3 on the first road, from the points in. LEAVE lets go as many as you say.")
    run("No Fireman", "call", start=1, stops=[2, 0], cars=2, fireman=False, weather="rain", hour=12.0, ease=1.3,
        **line,
        intro="He's got a cold. COAL is a shovelful: little and often, and more before the hill.")
    run("The Boat Train", "call", theme="shore", title="Tern Bay", seed=5, engine="express", livery="loco_blue", cars=3,
        stops=[1, 3], hour=17.8, ease=1.1, intro="It'll not wait, and the tide won't either. Tall wheels want a light "
                                                 "hand on wet rails.")
    run("Coal from Cold Tor", "goods", theme="fell", title="The Cold Tor Branch", seed=2, engine="diesel", fetch=1,
        leave=0, wagons=5, weather="snow", hour=14.5, ease=1.3, sites=[
            {"kind": "station", "name": "Cold Tor"}, {"kind": "works", "works": "quarry", "name": "Tor Wharf"},
            {"kind": "station", "name": "Hob's Rest"}, {"kind": "station", "name": "Lambing Bridge"},
            {"kind": "works", "works": "pithead", "name": "Cold Tor Pit"}],
        intro="Snow on the rails, five full wagons, and it's all downhill. Brake before you think you need to.")
    run("The Last Train Home", "call", start=2, stops=[0, 1, 2, 0], cars=2, livery="loco_maroon", hour=22.0,
        weather="cloud", ease=1.25, least=2, **line,
        intro="Everybody's asleep but the owls. Bring them all home, and don't wake them: two stars or better.")
    d["scripts"] = ["scripts/marlwick.py"]
    return d


LOSTPROPERTY_SCRIPT = '''"""Lost Property's script: the office's ledger, where whatever comes home is written down."""

SEEN = ("Somebody saw you. Walk away as if you'd meant to.", "That's going in the ledger under Regrets.",
        "Head down, round a corner, and count to twenty.")


def on_start(game):
    game.flags.setdefault("ledger", 0)


def on_task(game, label, left):
    game.flags["ledger"] += 1
    if left:
        game.say(f"In the ledger: {label}, found. {left} to go.")
    else:
        game.say(f"In the ledger: {label}, found. Now home, by any way out.")


def on_found(game, label):
    game.flags["ledger"] += 1
    game.say(f"In the ledger: {label}. Somebody's been in about that.")


def on_seen(game, who):
    n = game.flags["seen"] = game.flags.get("seen", 0) + 1
    game.say(SEEN[n % len(SEEN)])


def on_won(game):
    game.flags["finished"] = True
'''
SCRIPTS["lostproperty"] = {"lostproperty.py": LOSTPROPERTY_SCRIPT}


def lostproperty():
    d = proj.default_data("stealth", NAMES["lostproperty"])
    d["about"] = ABOUT["lostproperty"]
    st = proj.stealth_settings(d)
    st.update(jobs=[], who="Bettany Moth", hero="coat",
              won_text="Every shelf in the office is empty, and there's a queue at the door with cake. The ledger's "
                       "full. You'd better start another.")

    def thing(label, item="cup", do="take", room=None):
        return {"do": do, "label": label, "item": item, "room": room}

    def job(name, place, house, tasks, guards, **kw):
        proj.new_stage(st["jobs"], proj.DEFAULTS_STEALTH_JOB, name, place=place, house=house, tasks=tasks,
                       guards=[{"kind": q, "round": None} for q in guards], **kw)
    job("The Darts Cup", "pub", 3, [thing("the darts cup")], ["watch"], called="The Drowsy Goose", locks=0,
        intro="It was only lent. Keep out of the yellow light, keep low, and hold USE to take it.")
    job("Slightly Scratched", "storage", 4, [thing("the violin", "violin")], ["watch", "watch"], locks=4, vents=2,
        called="Hoard & Daughters", loot=["watch", "letters"],
        intro="It's behind one of these doors. A lock takes patience; an air vent only takes elbows.")
    job("Hymn Forty-One", "parish", 2, [thing("the old hymn book", "book", "crack")], ["watch", "clerk"],
        called="St Wilfa's", vents=1, loot=["ring", "watch"],
        intro="The late worker won't catch you, but will fetch somebody who does. A penny makes a good noise.")
    job("A Tortoise Named Admiral", "biolab", 3, [thing("Admiral", "tortoise"), thing("their notes on him", do="copy")],
        ["watch", "watch", "dog"], called="Pellworth Laboratories", seed=5, locks=2, vents=2, lockers=3, cameras=1,
        kit={"coin": 3, "smoke": 1, "biscuit": 2}, loot=["watch", "purse"],
        intro="Forty years in the same garden, until Tuesday. There's a dog on his door. You've brought biscuits.")
    job("Not a Soul", "gallery", 5, [thing("the little gold figure", "idol")], ["watch", "watch"], ghost=True, dark=0.6,
        called="The Hartnell Rooms", locks=1, vents=2, lockers=3, cameras=1, level="easy",
        kit={"coin": 4, "mouse": 1, "jammer": 1}, loot=["ring"],
        intro="If anybody sees you tonight, it's all been for nothing. The fuse box is a friend.")
    job("Mr Abernethy", "jail", 2, [], ["watch", "watch", "watch"], called="The Harbour Lock-up", seed=7, locks=2,
        vents=2, friend="Mr Abernethy", pal="professor", lockers=3, cameras=1, kit={"coin": 3, "smoke": 2, "mouse": 1},
        loot=["watch", "purse"], intro="They found him with his own umbrella and wouldn't believe it. He walks where "
                                       "you walk, so walk softly.")
    job("Going, Going", "hotel", 3, [thing("the auction ledger", "book", "crack"),
                                      thing("the list of buyers", do="copy")],
        ["watch", "watch", "captain"], called="Skarrow's Auction Rooms", locks=2, cards=1, vents=3, lockers=4,
        cameras=2, kit={"coin": 4, "smoke": 2, "dart": 1, "jammer": 1}, skills=["shoes"], limit=12,
        loot=["watch", "ring", "purse", "letters"],
        intro="Everything anybody ever lost, with a number on it. The sale's at dawn: twelve minutes. Take the book "
              "that says where it all came from.")
    d["scripts"] = ["scripts/lostproperty.py"]
    return d


WINTERGATE_SCRIPT = '''"""The town's radio: Dot reads out what's happened, as if it were the weather."""

LULL = ["Snow later. Then more snow.", "Whoever has the good kettle, bring it back.", "Tonight's soup is orange.",
        "The mayor says well done. The mayor is under a table."]


def on_battle(game, spec):
    game.flags["fell"] = game.flags["aired"] = 0


def on_dead(game, kind, owner, by, x, y):
    if owner == 1:
        game.flags["fell"] += 1
        if game.flags["fell"] == 50:
            game.tell("Dot", "That's fifty of them. I've run out of chalk.")


def on_second(game, t):
    if t % 200 == 150 and game.flags["aired"] < 3:
        game.flags["aired"] += 1
        game.tell("Dot", game.luck.choice(LULL))


def on_battle_won(game, stars):
    game.flags["won"] = game.flags.get("won", 0) + 1
'''
SCRIPTS["wintergate"] = {"radio.py": WINTERGATE_SCRIPT}


def wintergate():
    from andopy_gui.maker import strategy
    from procibattle import warfield
    d = proj.default_data("strategy", NAMES["wintergate"])
    d["about"] = ABOUT["wintergate"]
    st = proj.strategy_settings(d)
    st.update(battles=[], kinds={"rigger": {"title": "Navvy", "about": "Digs, builds by hand and mends anything."},
                                 "trooper": {"title": "Ranger", "hp": 55, "about": "The town's own, in good boots."}},
              won_text="The ice has gone quiet, and so has Dot, for nearly a minute. Wintergate is still on the map, "
                       "and the kettle's been found.")

    def side(people="skarn", who="computer", team=1, **kw):
        return dict(proj.DEFAULTS_STRATEGY_SIDE, people=people, who=who, team=team, **kw)

    def us(**kw):
        return side("compact", "you", 0, **dict({"name": "Wintergate"}, **kw))

    def put(who, kind, *spots, tag=""):
        return [{"side": who, "kind": kind, "at": [x, y], "tag": tag} for x, y in spots]

    def event(when, *do, again=None):
        return {"when": when, "do": [list(q) for q in do], "again": again}

    def battle(name, **kw):
        return proj.new_stage(st["battles"], proj.DEFAULTS_STRATEGY_BATTLE, name, **kw)

    battle("The Thaw", seed=11, size=64, theme="glacier", par=12, sides=[us(ore=150), side(name="The Thaw")],
           intro="Something's come up through the ice. Put the navvies on the ore, build a depot and a barracks, and "
                 "raise some rangers.",
           hint="Ore first, always. Two barracks make twice as many rangers, and a dozen of them can go visiting.",
           events=[event({"time": 5}, ["say", "Dot", "This is Radio Wintergate. It is cold. Something is eating the "
                                                     "east fence."]),
                   event({"has": {"barracks": 1}}, ["say", "Constable Hale", "Barracks is up. Depots next, or they'll "
                                                                             "be sleeping in the snow."]),
                   event({"has": {"trooper": 8}}, ["say", "Constable Hale", "That's enough to go and be rude to them "
                                                                            "with. They're at the far corner."])])
    f = warfield.blank(88, "glacier", 2)                         # the ice road, drawn by hand
    way = [(12, 76), (30, 74), (38, 58), (18, 46), (26, 28), (46, 34), (54, 56), (74, 62), (76, 40), (58, 18), (76, 10)]
    for (ax, ay), (bx, by) in zip(way, way[1:]):
        for i in range(12):
            strategy.brush(f, "middle", [(ax + (bx - ax) * i / 12, ay + (by - ay) * i / 12)], 3.2)
    for (x, y), r in zip(way, (7, 5, 6, 6, 7, 5, 6, 6, 5, 6, 7)):
        strategy.brush(f, "middle", [(x, y)], r)
    for (x, y), r in (((38, 54), 1.8), ((22, 25), 2.0), ((55, 61), 1.8), ((79, 41), 1.6), ((8, 80), 2.0)):
        strategy.brush(f, "pool", [(x, y)], r)
    for x, y in ((33, 77), (14, 43), (50, 32), (71, 66), (55, 14)):
        strategy.brush(f, "rock", [(x, y)], 1.0)

    def near(x, y, n):
        return [(x + a, y + b) for a, b in ((0, 0), (1, 1), (-1, 1), (1, -1), (-1, -1), (2, 0), (-2, 0), (0, 2))[:n]]
    battle("The Ice Road", theme="glacier", size=88, map=f.to_dict(), goal="reach", place=[76, 10, 4], par=4, spare=5,
           sides=[us(starts="nothing"), side(name="The Thaw", starts="nothing", level="still")],
           units=put(0, "strider", (10, 77), tag="keep") + put(0, "trooper", *near(14, 74, 8))
           + put(0, "medic", (10, 74), (11, 79)) + put(0, "breacher", (17, 73), (17, 75), (17, 77))
           + put(1, "nipper", *near(38, 58, 6), *near(18, 46, 5), *near(28, 31, 4), *near(74, 62, 8))
           + put(1, "spitter", *near(26, 28, 3), *near(54, 56, 2), *near(58, 18, 3))
           + put(1, "brute", (52, 55), (55, 53)) + put(1, "maw", (76, 40), (79, 44))
           + put(1, "brute", (60, 20), (61, 17), (62, 20)),
           intro="The town's only crawler is at the bottom of the ice road, with the winter's medicine in it. See it "
                 "to the top.",
           hint="Rangers in front, the crawler behind, medics by the breachers. Attack towards a place, and stop to "
                "mend.",
           events=[event({"inside": [38, 58, 6], "side": 0}, ["say", "Constable Hale", "Tracks. Little ones. Lots."]),
                   event({"inside": [26, 28, 6], "side": 0}, ["say", "Constable Hale", "Rangers from the hill farm! "
                                                                                      "Fall in at the back."],
                         ["spawn", 0, "trooper", 5, 24, 32, None, ""]),
                   event({"inside": [54, 56, 6], "side": 0}, ["say", "Constable Hale", "Behind us!"],
                         ["spawn", 1, "nipper", 8, 46, 34, ["attack", 54, 56], ""]),
                   event({"inside": [76, 40, 6], "side": 0}, ["spawn", 0, "lancer", 3, 74, 46, None, ""],
                         ["say", "Dot", "I've sent the darts team. They're better than they sound."]),
                   event({"inside": [58, 18, 6], "side": 0}, ["say", "Dot", "I can see your lamps from the window."],
                         ["spawn", 1, "nipper", 7, 76, 40, ["attack", 58, 18], ""])])
    night = [event({"time": 20}, ["say", "Dot", "Sunset, six minutes past three. Sunrise, eventually."])]
    for i, (kind, n) in enumerate((("nipper", 4), ("nipper", 6), ("spitter", 3), ("nipper", 9), ("brute", 2),
                                   ("spitter", 5), ("nipper", 12), ("brute", 4))):
        x, y = ((52, 12), (12, 51))[i % 2]
        night.append(event({"time": 95 + 45 * i}, ["spawn", 1, kind, n, x, y, ["attack", 10, 12], ""]))
    night[3]["do"].append(["say", "Constable Hale", "They come from the east, then the south. They're taking turns!"])
    night[6]["do"].append(["say", "Dot", "Some big ones. I'd describe them, but children may be listening."])
    battle("The Long Night", seed=11, size=64, theme="glacier", goal="survive", minutes=8, spare=20, events=night,
           sides=[us(ore=300), side(name="The Thaw", starts="nothing", level="still")],
           intro="Every one of them is coming tonight. Keep the town standing for eight minutes.",
           hint="Turrets by the command post, navvies behind them to mend, and rangers wherever there's shouting.")
    battle("The Wager", seed=5, size=64, theme="ash", goal="gather", ore=2500, par=6, spare=5,
           sides=[us(name="Wintergate"), side("compact", name="Harl & Daughters", level="easy")],
           intro="Harl & Daughters say they can out-dig us. First to two and a half thousand of ore has the seam, and "
                 "the other buys supper.",
           hint="More navvies, and a second command post by the next ore. Nobody said they'd play fair, either.",
           events=[event({"ore": 2500, "side": 1}, ["say", "Harl", "That's the bell! I'll have the soup."], ["win", 1]),
                   event({"ore": 1200, "side": 0}, ["say", "Harl", "Beginner's luck. Is that a second shift?"])])
    old = "Something older"
    battle("The Quiet Machines", seed=5, size=72, theme="deck", goal="hunt", par=14, spare=20,
           sides=[us(ore=200), side("lattice", name=old, starts="nothing", level="still")],
           units=put(1, "beacon", (62, 60), tag="") + put(1, "vault", (57, 57), (60, 13), (13, 58), tag="target")
           + put(1, "spike", (55, 60), (59, 55), (57, 15), (62, 16), (15, 55))
           + put(1, "sentinel", (56, 53), (58, 52), (57, 17), (59, 17), (16, 59), (16, 57), (55, 52))
           + put(1, "arcer", (60, 54), (61, 14), (14, 60)),
           intro="Under the ice there's a floor, and on the floor there are machines, and three of them are humming. "
                 "Put them out.",
           hint="Breachers go in front of the spikes, bastions behind. One vault at a time: they don't come after you "
                "until you wake them.",
           events=[event({"gone": "target"}, ["say", old, "One term lost. Recounting."],
                         ["spawn", 1, "sentinel", 3, 57, 54, ["attack", 12, 12], ""]),
                   event({"gone": "target", "count": 2}, ["say", old, "Two terms lost. This is becoming subtraction."],
                         ["spawn", 1, "refractor", 1, 57, 54, ["attack", 12, 12], ""])])
    battle("Wintergate", seed=8, size=96, theme="glacier", par=25, spare=60,
           sides=[us(), side("compact", "friend", 0, name="Harl & Daughters", level="normal"),
                  side(name="The Thaw", level="normal"), side("lattice", name=old, level="easy")],
           intro="All of it, all at once, and Harl's lot on our side for a change. If you know somebody, bring them.",
           hint="Take one of them out of it early, together. An ally's base is worth a walk.",
           events=[event({"time": 4}, ["say", "Harl", "Supper's on whoever loses their command post first."])])
    d["scripts"] = ["scripts/radio.py"]
    return d

# ---- Tallow Reach (a space simulation)
TALLOW_SCRIPT = '''"""Tallow Reach's radio. The game is a maker.cosmos_play.Voyages, game.u procibattle's universe."""
FIRST = {
    "on_dock": ("Harbourmaster Obb", "Mind the paint. It's older than you are."),
    "on_kill": ("Aunt Tansy", "I heard that from here. Are you eating properly?"),
    "on_landmark": ("Aunt Tansy", "Write down where that is. No, properly. With a pencil."),
    "on_found": ("Harbourmaster Obb", "Finders keepers, as long as I never find out."),
}


def once(game, what):
    if not game.flags.get(what):
        game.flags[what] = True
        game.speak(*FIRST[what])


def on_dock(game, place):
    once(game, "on_dock")


def on_kill(game):
    once(game, "on_kill")


def on_landmark(game):
    once(game, "on_landmark")


def on_found(game):
    once(game, "on_found")


def on_race_won(game, league):
    game.speak("Pim", "You did it! I had money on somebody else, but you did it!")


def on_tamed(game):
    game.tell("Tansy says it can sleep in the scullery")


def on_bought(game, kind):
    game.tell(f"Tansy's knitting something for the {kind}")


def on_system(game, name):
    if name == "The Gutter" and not game.flags.get("gutter"):
        game.flags["gutter"] = True
        game.speak("Aunt Tansy", "That's the Gutter. Nobody goes there on purpose, so be quick about it.")
        game.send(["interceptor"], "Wick-thief", "reavers")


def on_voyage_won(game, stars):
    if stars == 3:
        game.pay(1000, "A bonus for being quick")
'''
SCRIPTS["tallow"] = {"radio.py": TALLOW_SCRIPT}


def tallow():
    d = proj.default_data("cosmos", NAMES["tallow"])
    d["about"] = ABOUT["tallow"]
    d["scripts"] = ["scripts/radio.py"]
    st = proj.cosmos_settings(d)
    st.update(
        voyages=[], voices={"Aunt Tansy": ["elder", 12], "Harbourmaster Obb": ["man", 5], "Sexton": ["robot", 9],
                            "Pim": ["woman", 30]},
        peoples={"league": {"name": "The Chandlers", "about": "Candle-makers, once. Now they light anything, and carry "
                                                              "the rest."},
                 "combine": {"name": "Penny & Daughters", "about": "A shop with nine hundred ships and one till."},
                 "engine": {"name": "The Sextons", "about": "Machines that were left to look after a graveyard, and "
                                                            "have been widening it."}},
        won_text="Every lamp in Tallow Reach is lit, and Aunt Tansy has put the kettle on. It's a big kettle.")

    def system(name, at, owner="league", **kw):
        return dict({"name": name, "at": at, "owner": owner}, **kw)

    def world(name, kind, moons=(), towns=()):
        return {"name": name, "kind": kind, "moons": list(moons), "towns": list(towns)}

    def station(name, kind="outpost", at=0):
        return {"name": name, "kind": kind, "world": at}

    def works(name, world, *makes):
        return dict(station(name, "factory", world), makes=list(makes))

    def step(title, what, which, n, who, say, text, pay=500, **kw):
        return dict(proj.DEFAULTS_COSMOS_STEP, title=title, goal=[what, which, n], who=who, say=say, text=text,
                    pay=pay, **kw)

    def voyage(name, **kw):
        return proj.new_stage(st["voyages"], proj.DEFAULTS_COSMOS_VOYAGE, name, **kw)

    reach = [
        system("Tallow", [0.0, 0.0], star="yellow", danger=0.0, belts=["ore", "copper"],
               worlds=[world("Drip", "arid"), world("Wick", "terran", ["ice"], ["Candleford", "Upper Snuff"]),
                       world("Old Fat", "gas_giant", ["barren"])],
               stations=[station("Lamp Harbour", "port", 1), station("The Tallow Works", "refinery", 2),
                         works("Bright Idea", 0, "energy", "manufacture", "construction", "fuel")]),
        system("Farthing", [0.8, 0.25], "combine", star="orange", danger=0.15, belts=["silica", "ore"],
               worlds=[world("Ha'penny", "desert", [], ["Till"]), world("Groat", "tundra", ["ice"], ["Small Change"])],
               stations=[station("Penny's Counter", "port", 0), station("The Back Room", "yard", 1),
                         works("Odds and Ends", 1, "parts", "circuits", "metal", "luxuries")]),
        system("Low Candle", [0.35, -0.75], star="red_dwarf", danger=0.35, belts=["ice", "nickel"],
               worlds=[world("Gloam", "ice", [], ["Dimsdale"]), world("Ember", "lava")],
               stations=[station("Last Match"), works("The Warm Kitchen", 0, "water", "biomass", "food", "medicine")]),
        system("The Gutter", [1.1, -0.65], "", star="red_dwarf", danger=0.9, belts=["ore", "silica", "rock"],
               worlds=[world("Slops", "toxic"), world("Bung", "barren")], stations=[]),
        system("Sexton's Rest", [1.7, -0.15], "engine", star="white_star", danger=0.3, belts=["silica"],
               worlds=[world("The Long Lawn", "crystal", ["barren", "barren"], ["Bedding"]), world("Spade", "barren")],
               stations=[station("The Gatehouse", "citadel", 0), station("Tool Shed", "yard", 1),
                         works("The Quiet Shift", 1, "plates", "arms", "energy", "metal")])]
    gates = [[0, 1], [0, 2], [1, 3], [2, 3], [3, 4]]

    voyage("The Lamplighter's Round", seed=4, systems=copy.deepcopy(reach), links=copy.deepcopy(gates), danger=0.6,
           par=40, ship="Short Wick", money=2500, story=[
               step("Cast off", "leave", "", 1, "Aunt Tansy", "There you are. Somebody has to do the lamps, and you're "
                    "the only one who answered. Take her out, and don't scrape the wall.",
                    "Take the Short Wick out of Lamp Harbour. Hold forward, and go gently."),
               step("Oil for the round", "visit", "The Tallow Works", 1, "Aunt Tansy", "First, the Works. They'll say "
                    "there's no oil. There's always oil.", "Dock at the Tallow Works, which goes round Old Fat."),
               step("A letter for Candleford", "visit", "Candleford", 1, "Harbourmaster Obb", "While you're about it: "
                    "this wants to go down to Candleford. By hand. It's a love letter, so don't fold it.",
                    "Land at Candleford, on Wick. The autopilot knows the way down.", 900),
               step("Next door", "system", "Farthing", 1, "Aunt Tansy", "Tallow's lit. Farthing next, through the "
                    "gate. Don't buy anything.", "Set a course for Farthing on the map. The gate does the rest.", 900),
               step("Somebody's been at the lamps", "foes", "", 2, "Pim", "Pim here, Penny's youngest. Two of the "
                    "lamps have gone, and I can see who's got them. They've seen you too.",
                    "See off the two wick-thieves. T picks one out, and the left button's the guns.", 2500,
                    foes=[["fighter", "interceptor"], "Wick-thief", "reavers"]),
               step("The last lamp", "visit", "Last Match", 1, "Aunt Tansy", "One more, and it's the one nobody likes. "
                    "Low Candle. Knock first.", "Light the last lamp, at Last Match in Low Candle.", 3000)],
           end={"title": "All lit", "text": "From up here you can see all three of them, if you know where to look. "
                                            "Nobody has said thank you, which is how you can tell it was done "
                                            "properly.",
                "who": "Aunt Tansy", "say": "Well, I can see them from my window. Come in and get warm.",
                "money": 5000})

    voyage("Dry Boots", seed=9, begin="foot", par=30, money=400, ship="Not Today", politics=False, danger=0.0,
           systems=[system("Tallow", [0.0, 0.0], star="yellow", danger=0.0, belts=[], stations=[],
                           worlds=[world("Wick", "terran", ["ice"], ["Upper Snuff", "Candleford"])])], links=[],
           pack={"meal": 2, "filter": 1}, story=[
               step("Something to stand on", "gather", "stone", 20, "Pim", "You've got the plot past the last lamp. "
                    "It's mostly bog. You'll want stone.", "Cut twenty stone out of the rocks. The right button cuts.",
                    300),
               step("A roof, eventually", "gather", "timber", 12, "Pim", "And timber. The trees won't mind. Well, one "
                    "might.", "Cut twelve timber.", 300),
               step("Four corners", "build", "floor", 4, "Pim", "Now put a floor down somewhere dry. B, and then the "
                    "left button.", "Walk out of town, and build four pieces of floor.", 600,
                    gift={"money": 0, "items": {"stone": 40}}),
               step("Who lives here, then", "landmark", "", 2, "Aunt Tansy", "You'll want to know the neighbours. Go "
                    "for a walk. Q shows you what's about.", "Come upon two places out in the country.", 900),
               step("What's written down", "lore", "", 1, "Aunt Tansy", "There's a stone out there my mother used to "
                    "talk to. See if it's still in a mood.", "Find an old stone, or bones, and read it.", 1200)],
           end={"title": "Home, more or less", "text": "It has a floor. It has a view. It has, after dark, something "
                                                       "large that walks past and doesn't stop. You've lived in worse, "
                                                       "and paid for it.",
                "who": "Pim", "say": "It's leaning. No, it's nice. It's leaning nicely.", "money": 1500})

    voyage("Odd Jobs", seed=12, goal="jobs", count=4, par=45, systems=copy.deepcopy(reach), danger=0.6,
           links=copy.deepcopy(gates), ship="Short Wick", money=8000, ships=["courier"],
           intro="Every harbour has a board, and every board has work on it. Do any four jobs. Tab shows them.")

    voyage("The Sextons' Quarrel", seed=21, goal="kills", count=6, par=30, systems=copy.deepcopy(reach),
           links=copy.deepcopy(gates), wars=[["league", "engine"]], politics=False, danger=1.6, likes={"engine": -0.8},
           ships=["corvette", "fighter"], ship="Bell, Book", money=20000, fit={"guns": 1, "shield": 1},
           intro="The Sextons have decided that Tallow Reach is part of the graveyard. See off six ships, theirs or "
                 "anybody's who's helping.")

    voyage("The Wick & Tallow Cup", seed=17, size=9, par=50, money=6000, ship="Third Wheel", danger=0.4, politics=False,
           off=["genome", "prototypes", "marauder", "giants", "building", "outworks", "realm", "mercenaries", "police"],
           cyber={"impostor": 0.0, "rogue": 0.0}, story=[
               step("Where they keep the noise", "visit", "@city", 1, "Pim", "I've put your name down for the Cup. "
                    "Don't look like that. It's in {place}, where they keep the noise.",
                    "Go to {place}. It's a city: land at its harbour, or walk in.", 900),
               step("Once round, for luck", "race", "", 1, "Pim", "Get round once without hitting anything I'd have to "
                    "pay for. Nobody's asking you to win. Yet.",
                    "Run a race, or go round against the clock. The Racing page is where it's done.", 600),
               step("Something with legs", "tame", "", 1, "Aunt Tansy", "You'll want company after all that. Not a "
                    "person. Something with legs, that's glad to see you.", "Find out what a wild creature likes, "
                    "hold still, and feed it till it follows you.", 900,
                    gift={"money": 0, "items": {"meat": 6, "fibre": 6}}),
               step("First, for once", "won_race", "", 1, "Pim", "Right. Now I'm asking you to win.",
                    "Win a race, in any league.", 5000)],
           end={"title": "The Cup", "text": "It's smaller than it looked in the picture, and it's a candlestick. "
                                            "There's a name on it already, and it's nearly yours.",
                "who": "Aunt Tansy", "say": "It'll do for the hall. Wipe its feet, whatever it is.", "money": 4000})

    voyage("On Your Own Account", seed=33, goal="free", size=16, people="combine", ships=["shuttle"], money=9000,
           ship="Second Helping",
           intro="Sixteen systems, a shuttle and nine thousand credits. Nobody's told you what to do. "
                 "Nobody's going to.")
    return d


# achievements: (id, title, about, icon, when, goal, what)
_FIRST = ("first", "First of Many", "Bring down a foe", "attack", "kill", 1, "")
THRUMBLE_SCRIPT = '''"""Thrumble Bells' script: Old Fennick, who has rung every one of them, on his bench in the village
with an ear trumpet and a flask."""

LEDGES = ("Fennick, through a speaking trumpet: SHAKE YOUR ARMS OUT!",
          "Fennick: That's my ledge, that is. I had a pie there.", "Fennick: Good. Now look UP, not down.",
          "Fennick: I can hardly see you! Wave!")
FALLS = ("Fennick: The grass is soft. I've tested most of it.",
         "Fennick: Three hands on the rock, or as near as you can.", "Fennick: Pull DOWN on it, not out.",
         "Fennick: Have a rest. I'll have one with you.")


def on_climb(game, spec):
    if game.index == 0 and not game.flags.get("told"):
        game.flags["told"] = True
        game.say("Fennick: Squeeze where there's an edge, and pull it down past you. The chalky ones are safe.", 8)


def on_grip(game, hand, long):
    if long < 60 and not game.flags.get("edges"):
        game.flags["edges"] = True
        game.say("Fennick: That's only a small one. It'll tire you: find it a better friend.", 5)


def on_ledge(game, n):
    if n <= len(game.crag.ledges):
        k = game.flags["ledges"] = game.flags.get("ledges", 0) + 1
        game.say(LEDGES[(k - 1) % len(LEDGES)])


def on_crystal(game, n):
    game.happened("quest", "crystal")


def on_fall(game, far):
    k = game.flags["falls"] = game.flags.get("falls", 0) + 1
    game.say(FALLS[(k - 1) % len(FALLS)])


def on_climb_won(game, stars):
    if game.run.falls == 0:
        game.happened("quest", "clean")
'''
SCRIPTS["thrumble"] = {"thrumble.py": THRUMBLE_SCRIPT}


def thrumble():
    d = proj.default_data("climb", NAMES["thrumble"])
    d["about"] = ABOUT["thrumble"]
    st = proj.climb_settings(d)
    st.update(climbs=[], skin="tan", sleeve="cloth_maroon",
              won_text="Seven bells, all going at once. Down in Thrumble, Fennick has moved up: there's room on the "
                       "bench for two.")

    def climb(name, rock, grade, tall, **kw):
        proj.new_stage(st["climbs"], proj.DEFAULTS_CLIMB_CLIMB, name, rock=rock, grade=grade, tall=float(tall), **kw)
    climb("The Doorstep", "granite", 1, 8, seed=2, hour="day", ledges=[4.0],
          intro="Squeeze the grips to hold on, and pull. The bell's at the top.")
    climb("The Larder", "limestone", 2, 12, seed=5, hour="day", need=1,
          intro="Somebody keeps crystals in this wall. The bell won't count till you've brought one.")
    climb("Red Stairs", "sandstone", 2, 18, seed=9, hour="dusk", intro="Four flights, and somewhere to sit on each.")
    climb("The Organ Pipes", "basalt", 3, 16, seed=4, hour="overcast",
          intro="It hums, in a wind. The small edges tire your hands: don't hang about on them.")
    way = [[-3.0, 1.35, "jug"], [-3.2, 1.8, "jug"], [-2.9, 2.25, "rail"], [-2.2, 2.45, "jug"], [-1.6, 2.4, "horn"],
           [-1.0, 2.55, "jug"], [-0.4, 2.5, "pocket"], [0.2, 2.65, "jug"], [0.8, 2.6, "rail"], [1.5, 2.75, "jug"],
           [2.1, 2.7, "horn"], [2.7, 2.9, "jug"], [3.1, 3.3, "jug"], [2.9, 3.75, "jug"], [3.1, 4.2, "rail"],
           [2.9, 6.3, "jug"], [3.1, 6.75, "crimp"], [2.6, 7.1, "jug"], [2.0, 7.2, "rail"], [1.3, 7.3, "jug"],
           [0.7, 7.25, "crack"], [0.1, 7.4, "jug"], [-0.5, 7.35, "horn"], [-1.1, 7.5, "jug"], [-1.7, 7.45, "rail"],
           [-2.4, 7.65, "jug"], [-2.8, 8.05, "crimp"], [-2.6, 8.5, "jug"], [-2.9, 8.95, "jug"], [-2.7, 9.4, "jug"]]
    climb("Cat's Way", "granite", 3, 10, seed=12, hour="dawn", wide=9.0, ledges=[5.0], holds=way, lean=0.0,
          crystals=[[0.2, 3.2], [0.7, 7.95]], intro="All the way over, all the way back. Cats do it for fun.")
    climb("The Winter Tooth", "ice", 3, 20, seed=3, hour="dawn", falls=8,
          intro="Blow on your fingers. It's lovely up there, by all accounts.")
    climb("Great Thrumble", "granite", 4, 32, seed=7, hour="day", wide=9.0,
          intro="The big one. You'll see the whole valley from the top, and the whole valley will hear you.")
    d["scripts"] = ["scripts/thrumble.py"]
    return d


UNDERHUM_SCRIPT = '''"""Underhum's script: a voice on the loudspeakers, reading notices to people who left years ago."""

LEVELS = {
    "yellow": "Loudspeaker: Good morning. The humming is normal. The humming is normal.",
    "garage": "Loudspeaker: Would the driver of a small green car please remember where they left it.",
    "tunnels": "Loudspeaker: The heating is being seen to. Please don't answer the pipes.",
    "bricks": "Loudspeaker: The caretaker has every key. If you meet the caretaker, stand quite still.",
    "offices": "Loudspeaker: The four o'clock meeting has been moved to four o'clock.",
    "hotel": "Loudspeaker: Your room's ready. It has always been ready.",
    "pools": "Loudspeaker: No running, please. No diving. No looking down at the deep end.",
    "playrooms": "Loudspeaker: Somebody's birthday is about to begin.",
}
CAUGHT = ("Loudspeaker: A visitor has been found and put back.",
          "Loudspeaker: Lost property has been returned to its owner.",
          "Loudspeaker: Please don't sleep in the corridors.")
WAYS = {"valve": "Loudspeaker: Thank you to whoever that was.", "switch": "Loudspeaker: Mind your eyes.",
        "bell": "Loudspeaker: Somebody will be with you shortly."}


def on_level(game, name):
    seen = game.flags.setdefault("levels", [])
    if name not in seen:
        seen.append(name)
        if name in LEVELS and len(seen) > 1:
            game.flags["notice"] = [LEVELS[name], 9.0]


def on_worked(game, kind, n):
    if not game.flags.get(kind):
        game.flags[kind] = True
        game.flags["notice"] = [WAYS[kind], 6.0]


def on_caught(game, kind):
    k = game.flags["caught"] = game.flags.get("caught", 0) + 1
    game.flags["notice"] = [CAUGHT[(k - 1) % len(CAUGHT)], 8.0]


def on_update(game, dt):
    # a notice waits till the wanderer's own thoughts have been read
    notice = game.flags.get("notice")
    if notice:
        notice[1] -= dt
        if notice[1] <= 0:
            game.flags["notice"] = None
            game.play("ui_confirm", 0.3, 0.6)
            game.say(notice[0], 5.0)
'''
SCRIPTS["underhum"] = {"underhum.py": UNDERHUM_SCRIPT}


def underhum():
    d = proj.default_data("backrooms", NAMES["underhum"])
    d["about"] = ABOUT["underhum"]
    st = proj.backrooms_settings(d)
    st.update(wanders=[], unlock=False,
              won_text="Out, and in again, and out. The street's still there. If you stand quite still on it, late, "
                       "you can hear a lamp somewhere that needs seeing to.")

    def wander(name, **kw):
        proj.new_stage(st["wanders"], proj.DEFAULTS_BACKROOMS_WANDER, name, **kw)
    wander("The Long Way Down", seed=11, chances=5, luck=0.8,
           intro="You leaned on a wall, and it wasn't there. Listen for a hum that's out of tune. There's a way down.")
    wander("Only the Yellow Rooms", seed=4, levels=["yellow"], size=2, chances=5, sharp=0.7,
           intro="One level, for a start. Somewhere the wallpaper's hung upside down: walk into it.")
    wander("Five Lost Things", seed=23, goal="find", count=5, size=3, creatures=1,
           intro="Somebody's lost five little music boxes down here, and wants them back. The way out comes after.")
    wander("Working Late", seed=31, goal="survive", minutes=15, levels=["offices"], creatures=2, items=1.4, sharp=1.2,
           fear=1.2, anchor_first=True,
           intro="Fifteen minutes, and then the building lets you go. You've an anchor: set it down where you like.")
    d["scripts"] = ["scripts/underhum.py"]
    return d


AWARDS = {
    "crypt": [("in", "Down the Steps", "Clear a level", "down", "level", 1, ""), _FIRST,
              ("kills", "Rest, All of You", "Lay 30 of the dead to rest", "sword", "kill", 30, ""),
              ("gold", "Grave Goods", "Hold 200 gold", "gold", "gold", 200, ""),
              ("won", "Fresh Air", "Get out again", "trophy", "won", 1, "")],
    "village": [_FIRST, ("quest", "Asked and Answered", "Meet an objective", "quest", "quest", 1, ""),
                ("gold", "Full Purse", "Hold 100 gold", "gold", "gold", 100, ""),
                ("won", "Village Hero", "See it through", "trophy", "won", 1, "")],
    "skirmish": [_FIRST, ("kills", "Hold the Line", "Destroy 50 of the enemy", "shield", "kill", 50, ""),
                 ("won", "Field Commander", "Win the battle", "trophy", "won", 1, "")],
    "contact": [_FIRST, ("kills", "Hostile Fauna", "Bring down 20 creatures", "danger", "kill", 20, ""),
                ("gold", "Local Currency", "Hold 100 gold", "gold", "gold", 100, ""),
                ("won", "First Contact", "See it through", "trophy", "won", 1, "")],
    "lowlight": [("lamps", "Let There Be Lamps", "Reset the breakers", "torch", "flag", 1, "sub"),
                 ("kills", "Something in the Tunnels", "Bring down 15 foes", "danger", "kill", 15, ""),
                 ("won", "Up for Air", "See it through", "trophy", "won", 1, "")],
    "frontier": [_FIRST, ("kills", "Long Way from Home", "Bring down 20 foes", "danger", "kill", 20, ""),
                 ("won", "Flight Clearance", "See it through", "trophy", "won", 1, "")],
    "whiteout": [_FIRST, ("kills", "Teeth in the Snow", "Bring down 10 foes", "danger", "kill", 10, ""),
                 ("won", "Out of the Cold", "Come through the storm", "trophy", "won", 1, "")],
    "homestead": [("gold", "Market Day", "Hold 50 gold", "gold", "gold", 50, ""),
                  ("rich", "Good Harvest", "Hold 300 gold", "shop", "gold", 300, ""),
                  ("won", "Put Down Roots", "Meet the homestead's goal", "home", "won", 1, "")],
    "delve": [_FIRST, ("gold", "Pay Dirt", "Hold 100 gold", "gold", "gold", 100, ""),
              ("won", "Deep Pockets", "Finish the delve", "pickaxe", "won", 1, "")],
    "works": [("gold", "Running Costs", "Hold 100 gold", "gold", "gold", 100, ""),
              ("won", "Clockwork", "Meet the works' order", "hammer", "won", 1, "")],
    "claim": [("gold", "Stake", "Hold 100 gold", "gold", "gold", 100, ""),
              ("won", "Claim Proved", "Meet the claim's goal", "pickaxe", "won", 1, "")],
    "bramble": [("battle", "Baptism of Fire", "Win a battle", "attack", "battle", 1, ""),
                ("battles", "Seasoned", "Win 25 battles", "sword", "battle", 25, ""),
                ("quest", "A Favour Done", "Finish a quest", "quest", "quest", 1, ""),
                ("boss", "Head of the Table", "Beat a boss", "boss", "boss", 1, ""),
                ("won", "All's Well", "See the story through", "trophy", "won", 1, "")],
    "hollowstar": [("kill", "Clear Lanes", "Destroy a pirate", "attack", "kill", 1, ""),
                   ("kills", "Pirate Hunter", "Destroy 25 pirates", "bomb", "kill", 25, ""),
                   ("ore", "Rock Breaker", "Mine 100 tonnes of ore", "pickaxe", "item", 100, "ore"),
                   ("gold", "In Credit", "Hold 5,000 credits", "gold", "gold", 5000, ""),
                   ("won", "The Lanes Are Safe", "Destroy the pirate flagship", "trophy", "won", 1, "")],
    "farhaul": [("mission", "Signed For", "Finish a mission", "quest", "quest", 1, ""),
                ("missions", "Regular Run", "Finish 20 missions", "cart", "quest", 20, ""),
                ("kill", "Escort of One", "Destroy a pirate", "attack", "kill", 1, ""),
                ("gold", "In the Black", "Hold 10,000 credits", "gold", "gold", 10000, ""),
                ("rich", "Captain of Industry", "Hold 100,000 credits", "treasure", "gold", 100000, ""),
                ("ore", "Rock Breaker", "Mine 100 tonnes of ore", "pickaxe", "item", 100, "ore")],
    "starling": [("map", "Gatekeeper", "Hold a map", "shield", "level", 1, ""),
                 ("kills", "Thinning the Flock", "Fell 500 of them", "bow", "kill", 500, ""),
                 ("boss", "Bigger They Come", "Fell a boss", "boss", "boss", 1, ""),
                 ("stars", "Not One Got By", "Win every star", "favourite", "stars", "all", ""),
                 ("won", "The Gate Stands", "Hold every map", "trophy", "won", 1, "")],
    "larkspur": [("win", "Chequered", "Win a race", "speed", "quest", 1, "first place"),
                 ("wins", "Making a Habit of It", "Win 10 races", "favourite", "quest", 10, "first place"),
                 ("stars", "Full Marks", "Win every star", "favourite", "stars", "all", ""),
                 ("won", "Season's End", "Qualify on every track", "trophy", "won", 1, "")],
    "thistledown": [("stomp", "Mind Your Head", "Land on a foe", "down", "kill", 1, ""),
                    ("coins", "Loose Change", "Pick up 200 coins", "coin", "item", 200, "coin"),
                    ("gems", "Magpie", "Find 10 gems", "gem", "item", 10, "gem"),
                    ("stars", "Not a Thing Missed", "Win every star", "favourite", "stars", "all", ""),
                    ("won", "Home Again", "Finish every level", "trophy", "won", 1, "")],
    "lanternhook": [("table", "Pull Up a Chair", "Win at a table", "inn", "level", 1, ""),
                    ("taken", "Light Fingers", "Take 50 pieces or creatures", "attack", "kill", 50, ""),
                    ("cards", "Card Sharp", "Play 100 cards in duels", "book", "item", 100, "card"),
                    ("stars", "House Rules", "Win every star", "favourite", "stars", "all", ""),
                    ("won", "One of the Regulars", "Win at every table", "trophy", "won", 1, "")],
    "stonewake": [("mission", "Big Shoes", "Win a mission", "shield", "level", 1, ""),
                  ("kills", "Giant Strides", "Destroy 50 of the enemy", "attack", "kill", 50, ""),
                  ("king", "King of the Hill", "Bring down the Hollow King", "danger", "boss", 1, "rival"),
                  ("stars", "Not a Scratch on It", "Win every star", "favourite", "stars", "all", ""),
                  ("won", "Stonewake Stands", "Win every mission", "trophy", "won", 1, "")],
    "tamarisk": [("post", "Signed For", "Deliver a load", "quest", "quest", 1, "delivered"),
                 ("saved", "Warm Blankets", "Pick up four people", "health", "quest", 4, "rescued"),
                 ("gates", "Slalom", "Go through 50 gates", "speed", "quest", 50, "gate"),
                 ("stars", "First Class", "Win every star", "favourite", "stars", "all", ""),
                 ("won", "Last Collection", "Make every trip", "trophy", "won", 1, "")],
    "kettleford": [_FIRST, ("wet", "Mind the Edge", "Shove somebody off something, or into it", "down", "quest", 1,
                            "shoved"),
                   ("freed", "Nobody Left Behind", "Free three people", "health", "quest", 3, "freed"),
                   ("chest", "Finders Keepers", "Open a chest", "gold", "item", 1, "chest"),
                   ("king", "Toll Paid", "Bring down the Toll-King", "shield", "boss", 1, "The Toll-King"),
                   ("stars", "By the Book", "Win every star", "favourite", "stars", "all", ""),
                   ("won", "All's Well", "Win every battle", "trophy", "won", 1, "")],
    "rookery": [("field", "Straight as a Die", "Plough a whole field", "down", "quest", 1, "ploughed"),
                ("hay", "Dry as a Bone", "Bale 25 bales of hay", "time", "item", 25, "hay"),
                ("orders", "Good as Your Word", "Bring people what they asked for five times", "quest", "quest", 5,
                 "order"),
                ("gold", "Under the Mattress", "Have 10,000 coins", "gold", "gold", 10000, ""),
                ("stars", "Best in Show", "Win every star", "favourite", "stars", "all", ""),
                ("won", "The Lane Is Yours", "Make every farm pay", "trophy", "won", 1, "")],
    "cuttlewick": [("post", "Better Late Than Never", "Read three letters", "scroll", "quest", 3, "letter"),
                   ("snaps", "Smile, Please", "Photograph ten kinds of animal", "fish", "quest", 10, "photo"),
                   ("brass", "Heavy Metal", "Send up two cannons", "up", "item", 2, "cannon"),
                   ("gold", "Safe Harbour, Full Purse", "Have 2,500 coins", "gold", "gold", 2500, ""),
                   ("stars", "The Whole Sound", "Win every star", "favourite", "stars", "all", ""),
                   ("won", "Home for Tea", "Finish every dive", "trophy", "won", 1, "")],
    "pennywort": [("first", "Wet Boots", "Land a fish", "fish", "quest", 1, "fish"),
                  ("back", "Another Day", "Put five fish back", "health", "quest", 5, "back"),
                  ("duchess", "Your Grace", "Meet the Duchess", "gem", "quest", 1, "legend"),
                  ("match", "Best in Fete", "Win the match", "weight", "quest", 1, "match"),
                  ("stars", "The Whole Creel", "Win every star", "favourite", "stars", "all", ""),
                  ("won", "One That Got Away With It", "Finish every outing", "trophy", "won", 1, "")],
    "marlwick": [("first", "Right Away", "Bring a train in", "cart", "quest", 1, "called"),
                 ("mark", "Not a Whisker Out", "Stop within half a metre of the mark", "confirm", "quest", 1, "mark"),
                 ("yard", "Buffer's Puzzle", "Put the yard in order", "quest", "quest", 1, "yard"),
                 ("tiger", "Mind the Sheep", "Whistle beasts off the line five times", "like", "quest", 5, "sheep"),
                 ("stars", "By the Book", "Win every star", "favourite", "stars", "all", ""),
                 ("won", "Name on the Door", "Finish every run", "trophy", "won", 1, "")],
    "lostproperty": [("first", "Finders, Keepers", "Bring something home", "home", "quest", 1, "done"),
                     ("ghost", "Nobody Here", "Finish a job without anybody ever knowing", "shield", "quest", 1,
                      "ghost"),
                     ("coin", "Penny Wise", "Send people to look at ten pennies", "coin", "quest", 10, "coin"),
                     ("dog", "Who's a Good Boy", "Make friends with a guard dog", "favourite", "quest", 1, "dog"),
                     ("found", "Every Little Thing", "Find ten little things", "bag", "quest", 10, "found"),
                     ("stars", "A Tidy Office", "Win every star", "trophy", "stars", "all", ""),
                     ("won", "Closing Time", "Finish every job", "book", "won", 1, "")],
    "thrumble": [("first", "Heard From the Bench", "Ring a bell", "home", "level", 1, ""),
                 ("tooth", "Cold Hands", "Ring the bell on the Winter Tooth", "trophy", "level", 1, "The Winter Tooth"),
                 ("magpie", "Magpie", "Find ten crystals", "gem", "quest", 10, "crystal"),
                 ("clean", "Never Looked Down", "Ring a bell without a fall", "favourite", "quest", 1, "clean"),
                 ("stars", "A Full Peal", "Win every star", "favourite", "stars", "all", ""),
                 ("won", "Fennick's Bench", "Ring all seven bells", "trophy", "won", 1, "")],
    "underhum": [("down", "Mind the Wallpaper", "Get down to the garage", "down", "quest", 1, "level garage"),
                 ("bell", "Is Anybody There?", "Get as far as the hotel", "quest", "quest", 1, "level hotel"),
                 ("notes", "Somebody Was Here", "Read ten notes", "scroll", "quest", 10, "note"),
                 ("slip", "Not at Home", "Lose something that was hunting you", "boots", "quest", 1, "slipped"),
                 ("anchor", "Hold Still", "Set a reality anchor down", "home", "quest", 1, "anchor"),
                 ("slide", "Whose Party Is It?", "Go down the slide", "favourite", "quest", 1, "funrooms"),
                 ("stars", "Every Lamp Humming", "Win every star", "favourite", "stars", "all", ""),
                 ("won", "Fresh Air, and a Milk Float", "Come back from every wander", "trophy", "won", 1, "")],
    "wintergate": [("first", "Mind the Step", "Win a battle", "boots", "level", 1, ""),
                   ("kills", "Out of Chalk", "Beat 250 of them", "attack", "kill", 250, ""),
                   ("army", "Good Boots", "Raise 100 rangers", "party", "item", 100, "trooper"),
                   ("walker", "Heavy Machinery", "Build a bastion", "defence", "item", 1, "bastion"),
                   ("stars", "Radio Star", "Win every star", "favourite", "stars", "all", ""),
                   ("won", "The Kettle's Been Found", "Win every battle", "trophy", "won", 1, "")],
    "tallow": [("land", "Mind the Bog", "Land on a world", "down", "quest", 1, "land"),
               ("lamps", "Lamplighter", "Finish the round", "torch", "level", 1, "The Lamplighter's Round"),
               ("home", "It's Leaning Nicely", "Make a home on Wick", "home", "level", 1, "Dry Boots"),
               ("walk", "Properly, With a Pencil", "Come upon ten landmarks", "scroll", "quest", 10, "site"),
               ("jobs", "Reliable", "Do ten jobs", "quest", "quest", 10, "job"),
               ("stars", "Every Lamp Lit", "Win every star", "favourite", "stars", "all", ""),
               ("won", "A Big Kettle", "Finish every voyage", "trophy", "won", 1, "")],
}


def awards_of(name, data):
    """A preset's achievements, as game.json has them."""
    part, lists = data.get(data["mode"], {}), ("maps", "tracks", "levels", "tables", "missions", "trips", "battles",
                                               "farms", "dives", "outings", "runs", "jobs", "voyages",
                                               "climbs", "wanders")
    stages = next((part[k] for k in lists if isinstance(part, dict) and part.get(k)), ())
    stages = 3 * sum(m.get("goal") != "free" for m in stages)
    return [{"id": i, "title": title, "about": about, "icon": icon, "when": when, "what": what, "secret": False,
             "goal": stages if goal == "all" else goal}
            for i, title, about, icon, when, goal, what in AWARDS.get(name, ())]


def make(name):
    """A Project from a preset (not saved: project.new(folder, preset=name) saves one)."""
    if name not in NAMES:
        raise ValueError(f"unknown preset {name!r}: use one of {sorted(NAMES)}")
    data = {"crypt": crypt, "village": village, "skirmish": skirmish, "contact": contact,
                         "frontier": frontier, "whiteout": whiteout, "homestead": homestead,
                         "delve": delve, "works": works, "claim": claim, "bramble": bramble,
                         "hollowstar": hollowstar, "farhaul": farhaul, "starling": starling,
                         "larkspur": larkspur, "thistledown": thistledown,
                         "lanternhook": lanternhook, "stonewake": stonewake, "tamarisk": tamarisk,
                         "kettleford": kettleford, "lowlight": lowlight,
                         "rookery": rookery, "cuttlewick": cuttlewick, "pennywort": pennywort,
                         "marlwick": marlwick, "lostproperty": lostproperty,
                         "wintergate": wintergate, "tallow": tallow, "thrumble": thrumble,
                         "underhum": underhum}[name]()
    data["awards"] = awards_of(name, data)
    return proj.Project(data)


def scripts(name):
    return dict(SCRIPTS.get(name, {}))
