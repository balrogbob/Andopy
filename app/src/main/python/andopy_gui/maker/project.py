"""Game projects: a folder with game.json (what the game is: its play mode, player, levels and what is in
them) and the Python scripts that give things their own behaviour.

    from andopy_gui.maker import project
    p = project.new("games/crawler", preset="crypt")     # a new project from a preset
    p = project.load("games/crawler")
    p.levels[0]["generator"]["seed"] = 7
    p.save()

game.json (format "andopy.game/1"), all positions in metres (y up):

    title, about          the game's name and a line about it
    mode                  "first_person", "third_person", "commander" (top-down: you command units) or
                          "rpg2d" (a 2D role-playing game, top-down or isometric: see maker/rpg2d.py; its
                          world, party and hand-placed things are in "rpg2d", and levels aren't used),
                          "space" (fly the player's ship through a generated galaxy: see maker/space.py; its
                          galaxy, pirates and goal are in "space", and levels aren't used),
                          "tower" (tower defence: see maker/tower.py; its maps and waves are in "tower"),
                          "racing" (see maker/racing.py; its tracks are in "racing"), "platformer" (a side
                          scroller: see maker/platformer.py; its levels are in "platformer"), "table"
                          (card and board games: see maker/table.py; its tables and cards are in "table"),
                          "titan" (pilot a giant machine: see maker/titan.py; its missions are in "titan"),
                          "voyage" (planes and boats among islands: see maker/voyage.py; its trips are in
                          "voyage"), "tactics" (turn-based battles on a grid: see maker/tactics.py; its
                          battles and heroes are in "tactics"), "farm" (fields, machines and seasons: see
                          maker/farm.py; its farms are in "farm"), "dive" (a submarine, wrecks and bases: see
                          maker/dive.py; its dives are in "dive"), "fishing" (a rod, five sorts of water and what
                          lives in them: see maker/fishing.py; its outings are in "fishing"),
                          "railway" (trains, a timetable and a line: see maker/railway.py; its runs are in
                          "railway"), "stealth" (creeping about at night: see maker/stealth.py; its jobs are in
                          "stealth"), "strategy" (bases, armies and fog in two dimensions: see
                          maker/strategy.py; its battles are in "strategy"), "cosmos" (a galaxy to fly and walk
                          in: see maker/cosmos.py; its voyages are in "cosmos"), "climb" (cliffs climbed by hand, in a
                          headset only: see maker/climb.py; its climbs are in "climb") or "backrooms" (rooms
                          without end that shift behind your back: see maker/backrooms.py; its wanders are in
                          "backrooms"): none of these sixteen use levels
    player                {"model": {asset, variant, seed}, "health", "speed", "attack": {...},
                           "viewmodel": {asset, variant} (first person)}
    army                  commander mode: [{"model", "count", "health", "damage", "range", "speed", "cost"}]
    loot                  procedural weapons (procibattle.gear; maker/loot.py): {"on", "era" ("auto" follows
                          each level), "drop_chance", "chest_chance", "luck", "start": {"role", "era",
                          "rarity"} or None}: foes drop them, chests hold them, traders sell them
    work                  mining, farming, husbandry, crafting (procibattle.work; maker/activities.py):
                          {"capacity": the pack's stacks, "tools": [tool, ...] and "items": {resource: n}
                          to start with, "speed": how fast crops grow, animals get ready, rocks come back}
    factory               belts and machines (procibattle.factory; maker/factory.py): {"build": the player
                          may build them (G), "free": at no cost, "pieces": what they may build ([]: all),
                          "speed": how fast machines work, "view": "3d", or "2d" to start on the 2D map
                          (maker/map2d.py: sprites from above; M switches)}
    look                  how 3D levels are drawn (maker/texel.py): {"style": "standard", or "texel" for
                          texel splatting (andopy_texel: 3D pixel art whose pixels stay put as you move),
                          "pixels": probe texels a side (96, 128, 192, 256 or 384: smaller is chunkier;
                          the last two for PCs), "outlines",
                          "eye": fill what the probe can't see, "blocky": 0, or 2-4 to draw creatures and
                          people at that fraction of the resolution}; first and third person, and
                          space simulations (maker/texel_screen.py: everything in texels, "pixels" up to
                          640, no "eye" or "blocky")
    ships                 ship designs (procibattle.shipyard; maker/ships.py): {"designs": [design, ...],
                          "player": the design the player starts with, "era", "max_tier", "unlocked": None
                          (every part) or the part ids and families the player starts with}; shipyards
                          (entity kind "shipyard") refit the player's ship and sell designs
    awards                the game's achievements (andopy_gui.awards.Rules): [{"id", "title", "about",
                          "icon" (procibattle.icons), "goal": how many it takes, "secret", "when": what
                          brings it (awards.WHEN: "kill", "gold", "level", "won", "script"...), "what":
                          which one ("" for any)}, ...]
    levels                [level, ...] played in order; a level is
        name
        generator         {"asset", "variant", "seed", "params"}: any level asset (LEVEL_ASSETS)
        encounters        {"on", "level", "difficulty", "density"}: foes, loot, keys and locks placed by
                          procibattle.encounters (they become entities when the level is played)
        environment       {"sky", "weather", "music", "ambient", "dark", "temp", "surface", "hazards",
                          "gravity", "afar", "touch"}: "auto"
                          picks for the level; temp is the air in C, surface the snow and ice on the ground,
                          hazards the cold and heat that drain the player's warmth (maker.climate); gravity
                          "none": in first person you drift, and pull yourself along by what's there; afar:
                          in a headset, the player may choose to take things from a distance (andopy_gui.afar); touch:
                          and to touch people and creatures, and take hold of them (maker.grasp)
        goal              "exit" (reach an exit entity, or the level's far end), "objectives" (the
                          placed objectives: slay the boss, find the relic), "all_foes", "work" (its
                          work_goal is met), "none"
        resources         {"rocks", "herbs", "level"}: rocks and herb patches scattered over the level
                          when it starts, of sources up to that skill level (maker.activities)
        work_goal         {"gold", "have": {resource: n}, "skills": {skill: level}, "made": {item: n} (by
                          the level's machines), "text"}: for goal "work"
        entities          [entity, ...] placed by hand (see ENTITY_KINDS)
    (models/)             the project's own models: every .py there with a build() (procibattle.made) is the asset
                          "mine/<its name>". bring_model() makes them of .glb, .gltf, .fbx and .obj files
    scripts               Python files (in the project folder) whose classes give entities behaviour
                          and whose on_start(game), on_level(game, level), on_update(game, dt) are called

An entity: {"id", "name", "kind", "model": {asset, variant, seed} or None, "pos": [x, y, z], "yaw" (degrees),
"scale", "props": {...}, "script": "file.py:ClassName" or "", "anchor": ""}. With an anchor ("start", "far",
"centre" or "spot:<name>:<k>", a spot of the level model) pos is an offset from it, so an entity keeps its
place however the level comes out. Positions are put on the nearest floor when the level is played.
"""

import copy
import json
import os
import re
import shutil
import sys

from andopy_gui import awards

FORMAT = "andopy.game/1"
MODES = ("first_person", "third_person", "commander", "rpg2d", "space", "tower", "racing", "platformer",
         "table", "titan", "voyage", "tactics", "farm", "dive", "fishing", "railway",
         "stealth", "strategy", "cosmos", "climb", "backrooms")
MODE_NAMES = {"first_person": "First person", "third_person": "Third person", "commander": "Commander (RTS)",
              "rpg2d": "2D RPG (top-down or isometric)",
              "space": "Space (fly a ship between star systems)",
              "tower": "Tower defence (build towers along a path)",
              "racing": "Racing (cars on generated or drawn tracks)",
              "platformer": "Platformer (run and jump, seen from the side)",
              "table": "Cards and board games (your own rules and cards)",
              "titan": "Titan (pilot a giant walking machine)",
              "voyage": "Planes and boats (fly and sail among islands)",
              "tactics": "Tactics (turn-based battles on a grid)",
              "farm": "Farming (fields, machines and seasons)",
              "dive": "Submarine (wrecks, sonar and salvage)",
              "fishing": "Fishing (ponds, rivers, ice and the sea)",
              "railway": "Railway (trains, timetables and shunting)",
              "stealth": "Stealth (creeping about at night)",
              "strategy": "Strategy (2D: bases, armies and fog)",
              "cosmos": "Space simulation (whole worlds, on foot and in flight)",
              "climb": "Climbing (cliffs, by hand: VR headsets only)",
              "backrooms": "Backrooms (endless rooms that shift behind you)"}
STAGED = MODES[5:]                      # the ones that are a list of stages: each has a part of its own by its name

# level assets the maker offers, with a label; any other walkable asset id works in game.json too
LEVEL_ASSETS = [
    ("dungeon/dungeon", "Dungeon level"), ("castle/castle", "Castle"), ("castle/keep", "Castle keep"),
    ("tomb/tomb", "Tomb"), ("tomb/pyramid", "Pyramid"), ("walkable/medieval", "Medieval building"),
    ("walkable/tavern", "Tavern"), ("walkable/church", "Church"), ("walkable/modern", "Modern building"),
    ("walkable/lobby", "Office lobby"), ("walkable/lab", "Laboratory"), ("walkable/museum", "Museum"),
    ("walkable/prison", "Prison"), ("walkable/warehouse", "Warehouse"), ("walkable/megablock", "Cyber megablock"),
    ("walkable/mall", "Mall"), ("walkable/school", "School"), ("walkable/hospital", "Hospital"),
    ("walkable/station", "Emergency station"), ("walkable/ship", "Ship"), ("walkable/spaceship", "Spaceship"),
    ("walkable/orbital", "Orbital habitat"), ("walkable/seabase", "Underwater base"), ("walkable/titan", "Titan decks"),
    ("arena/interior", "RTS arena"), ("interior/room", "Room"), ("region/medieval", "Medieval region"),
    ("region/western", "Western region"), ("region/modern", "Modern region"), ("region/cyber", "Cyber region"),
    ("region/norse", "Norse region"), ("region/classical", "Classical region"), ("region/eastern", "Eastern region"),
    ("region/bazaar", "Bazaar region"), ("region/steampunk", "Steampunk region"), ("region/gothic", "Gothic region"),
    ("region/wasteland", "Wasteland region"), ("region/jungle", "Jungle region"),
    ("region/alien", "Alien settlement"), ("landing/site", "Planet landing site"),
    ("voxel/world", "Voxel world (blocks)"),
]
OUTDOOR_KITS = ("region", "landing", "sports", "voxel")
SKIES = ("auto", "day", "dawn", "dusk", "night", "overcast", "storm")
WEATHERS = ("none", "drizzle", "rain", "storm", "snow", "blizzard", "hail", "fog", "sandstorm", "ashfall",
            "embers", "autumn")
GOALS = ("exit", "objectives", "all_foes", "work", "none")
DIFFICULTIES = ("easy", "normal", "hard")

# kind -> (what it is, its props and their defaults)
ENTITY_KINDS = {
    "prop": ("Scenery: a model that stands there (it blocks the way if solid)", {"solid": True}),
    "building": ("A building of your own, from the Buildings tab: part of the level, with floors to walk on, stairs "
                 "to climb and doors that open", {}),
    "enemy": ("A foe: wakes when you come near, chases and attacks; drops gold",
              {"health": 30, "damage": 8, "speed": 2.8, "range": 1.6, "aggro": 12.0, "gold": 5, "boss": False,
               "team": "red"}),
    "npc": ("A person to talk to (USE): lines, or a generated character with a dialogue tree and a shop; "
            "trade (a profession: miner, farmer...) makes them buy and sell work goods",
            {"role": "villager", "lines": [], "generated": True, "shop": False, "trade": ""}),
    "pickup": ("Something to pick up by walking over it: gold, health, a key or a ship part's blueprint (part: "
               "a part id or family it unlocks)",
               {"gold": 10, "heal": 0, "key": "", "item": "", "part": ""}),
    "chest": ("A chest to open (USE): gold and items; locked chests need their key",
              {"gold": 25, "key": ""}),
    "exit": ("Where the level ends: walk in to go on (to the next level, or a named one)", {"to": "next"}),
    "light": ("A point light", {"color": [1.0, 0.8, 0.5], "range": 8.0}),
    "base": ("Commander mode: a base that trains units (your team) or sends waves (the enemy)",
             {"team": "blue", "health": 400, "trains": [], "every": 25.0}),
    "unit": ("Commander mode: a unit on a team", {"team": "blue", "health": 40, "damage": 6, "range": 8.0,
                                                  "speed": 3.0}),
    "start": ("Where the player starts (instead of the level's own start)", {}),
    # work (maker.activities): mining, farming, husbandry, crafting
    "rock": ("A rock or ore vein to mine (USE, with a pickaxe): gives ore and stone, comes back later",
             {"source": "copper_vein", "regrow": 0.0}),
    "herb": ("An herb patch to pick (USE): grows back", {"source": "redleaf_patch", "regrow": 0.0}),
    "plot": ("A field to farm (USE): sow seeds with a hoe, water them, harvest them when ripe",
             {"crop": "", "planted": "", "wet": 0.0}),
    "animal": ("A farm animal: roams and grazes; feed it (USE), then milk, shear or collect from it",
               {"animal": "dappled_cow", "wander": 4.0, "young": False, "ready": True}),
    "station": ("A crafting station (USE): smelter, anvil, mill, oven... makes things from your pack",
                {"station": "workbench", "lit": True, "recipes": []}),
    # factory (maker.factory): on a grid of 1 m tiles, facing their yaw rounded to a side
    "machine": ("A factory machine: drill (on a rock), furnace, assembler, crate, hopper or splitter",
                {"machine": "furnace", "recipe": ""}),
    "belt": ("A run of conveyor belt from here along its yaw: carries things (and you) forward",
             {"length": 4, "fast": False}),
    "rail": ("A run of rail from here along its yaw: rails beside each other join up, turning corners",
             {"length": 4}),
    "cart": ("A cart on the rail here: it runs to the end of the line, loads and unloads there; ride it",
             {"auto": True}),
    # ships (maker.ships)
    "shipyard": ("A shipyard (USE): refits the player's ship with the parts they have unlocked and sells the "
                 "game's ship designs (sells: their names, * for all); dock shows the player's ship",
                 {"refit": True, "sells": ["*"], "max_tier": 0, "dock": True}),
    # getting about
    "lift": ("A lift's controls (USE): a menu of stops (levels by name; none: every level), to go there at "
             "once; labels names them", {"stops": [], "labels": {}, "prompt": "Which deck?"}),
    "seat": ("A seat to take (USE): to a level's name or \"win\"; a game's script can set game.on_seat to "
             "take over (a machine's controls)", {"to": "win", "text": ""}),
}
DEFAULT_MODELS = {
    "prop": {"asset": "medieval/prop", "variant": None, "seed": 0},
    "enemy": {"asset": "creatures/humanoid", "variant": "goblin", "seed": 0},
    "npc": {"asset": "characters/fantasy", "variant": "peasant", "seed": 1},
    "pickup": {"asset": "items/consumable", "variant": "health_potion", "seed": 0},
    "chest": {"asset": "items/treasure", "variant": "chest", "seed": 3},
    "exit": None, "light": None, "start": None, "building": None,
    "base": {"asset": "rts/building", "variant": "hq", "seed": 0},
    "unit": {"asset": "rts/soldier", "variant": None, "seed": 0},
    "rock": {"asset": "work/rock", "variant": "copper_vein", "seed": 0},
    "herb": {"asset": "work/herb", "variant": "redleaf_patch", "seed": 0},
    "plot": {"asset": "work/field", "variant": "plot", "seed": 0, "params": {"cells": 3, "rows": 3}},
    "animal": {"asset": "work/animal", "variant": "dappled_cow", "seed": 1},
    "station": {"asset": "work/station", "variant": "workbench", "seed": 0},
    "machine": {"asset": "factory/machine", "variant": "furnace", "seed": 0},
    "belt": {"asset": "factory/belt", "variant": "belt", "seed": 0},
    "rail": {"asset": "factory/rail", "variant": "rail", "seed": 0},
    "cart": {"asset": "factory/cart", "variant": "cart", "seed": 0},
    "shipyard": {"asset": "shipyard/ship", "variant": "fighter", "seed": 0},
    "lift": None, "seat": None,
}
# the prop that says which variant a work kind's model is (the editor keeps them in step)
WORK_VARIANT = {"rock": "source", "herb": "source", "animal": "animal", "station": "station", "machine": "machine"}


# the ships section's defaults (maker/ships.py)
SHIP_ERAS = ("scifi", "space")
LOOK_STYLES = ("standard", "texel")
LOOK_PIXELS = (96, 128, 192, 256, 384)
LOOK_COSMOS = LOOK_PIXELS + (512, 640)                    # space simulations (maker/texel_screen.py)
LOOK_DEFAULTS = {"style": "standard", "pixels": 128, "outlines": True, "eye": True, "blocky": 0}
SHIPS_DEFAULTS = {"designs": [], "player": "", "era": "scifi", "max_tier": 2, "unlocked": None}


# the 2D RPG mode's settings (maker/rpg2d.py plays and edits them)
VIEWS_2D = ("topdown", "iso")
CLASSES_2D = ("knight", "guard", "archer", "mage", "rogue", "cleric", "barbarian")
GOALS_2D = ("bosses", "flag", "none")
PLACE_KINDS = ("person", "chest", "sign", "fight")
DEFAULTS_2D = {
    "view": "topdown",
    "world": {"seed": 1, "style": "temperate", "towns": 2, "dungeons": 2, "floors": 2, "size": 56},
    "party": ["knight", "mage", "cleric"],
    "level": 1, "gold": 60, "items": {"health_potion": 3, "mana_potion": 1},
    "encounters": 1.0, "intro": "", "goal": "bosses", "goal_flag": "", "won_text": "",
    "places": [],
}
PLACE_PROPS = {
    "person": {"variant": "peasant", "role": "villager", "lines": ["Good day to you."], "sells": [], "wander": 0,
               "flag": "", "gives": {"gold": 0, "items": []}},
    "chest": {"gold": 25, "items": ["health_potion"]},
    "sign": {"text": "North: the old road."},
    "fight": {"foes": ["wolf"], "level": 2, "flag": ""},
}


# the space mode's settings (maker/space.py makes the galaxy, maker/space_play.py plays it)
SPACE_GOALS = ("flagship", "credits", "none")
SPACE_SHAPES = ("spiral", "barred", "elliptical", "ring", "irregular", "cluster")
DEFAULTS_SPACE = {
    "galaxy": {"seed": 1, "shape": "cluster", "systems": 8},
    "start": 0, "credits": 400, "pirates": 1.0, "danger": 1, "style": "augmented", "ore_price": 40,
    "goal": "flagship", "goal_credits": 20000, "intro": "", "won_text": "",
    # trade (off: the plain space game): markets on inhabited planets, stations and belt outposts, missions,
    # NPC traders and police. systems: hand-set worlds by system index, each {"planets": [{"name", "economy"}],
    # "outposts": [{"name", "economy", "haven"}]} (else they're picked from the galaxy)
    "trade": {"on": False, "traders": 1.0, "police": 1.0, "systems": []},
}
SPACE_ECONOMIES = ("agricultural", "industrial", "hightech", "mining", "trade", "haven")


def space_settings(data):
    """A game.json dict's "space" part, with anything missing filled in (in place)."""
    st = data.setdefault("space", {})
    for k, v in DEFAULTS_SPACE.items():
        st.setdefault(k, copy.deepcopy(v))
    for k, v in DEFAULTS_SPACE["galaxy"].items():
        st["galaxy"].setdefault(k, v)
    for k, v in DEFAULTS_SPACE["trade"].items():
        st["trade"].setdefault(k, copy.deepcopy(v))
    return st


def validate_space(st):
    """Problems with a "space" dict (a list of strings)."""
    out = []
    g = st.get("galaxy") or {}
    n = int(g.get("systems", 0) or 0)
    if not 2 <= n <= 60:
        out.append("space.galaxy.systems should be 2 to 60")
    if g.get("shape") not in SPACE_SHAPES:
        out.append(f"space.galaxy.shape should be one of {SPACE_SHAPES}")
    if not 0 <= int(st.get("start", 0) or 0) < max(n, 1):
        out.append("space.start should be a system's index")
    if st.get("goal") not in SPACE_GOALS:
        out.append(f"space.goal should be one of {SPACE_GOALS}")
    tr = st.get("trade") or {}
    for i, sysd in enumerate(tr.get("systems") or []):
        for what in ("planets", "outposts"):
            for w in (sysd or {}).get(what, []):
                if w.get("economy", "mining" if what == "outposts" else "agricultural") not in SPACE_ECONOMIES:
                    out.append(f"space.trade.systems[{i}].{what}: economy should be one of {SPACE_ECONOMIES}")
    return out


# the tower defence mode's settings (maker/tower.py has the rules, maker/tower_play.py plays them)
TOWER_THEMES = ("meadow", "desert", "frost", "volcano")
DEFAULTS_TOWER = {
    "maps": [], "towers": [], "unlock": True, "intro": "", "won_text": "",      # towers: [] allows every kind
}
DEFAULTS_TOWER_MAP = {
    "name": "Map", "theme": "meadow", "seed": 1, "size": 36, "waves": 10,
    # wave_list: waves by hand ([{"creeps": {"slime": 8}, "interval": 1.0, "hp_scale": 1.0}, ...]) or None (made
    # from the seed); path: the creeps' cells by hand ([[column, row], ...] from the north-west) or None;
    # ground: other cells by hand ({"column,row": "pad", "open", "rocks", "trees" or "water"})
    "wave_list": None, "path": None, "ground": {}, "toughness": 1.0,
    "gold": 0, "lives": 20, "towers": [], "sky": "auto", "weather": "none", "intro": "",   # gold 0: by the map
}


def tower_settings(data):
    """A project's (or game.json dict's) "tower" part, with anything missing filled in (in place)."""
    return _staged(data, "tower", DEFAULTS_TOWER, "maps", DEFAULTS_TOWER_MAP, "Map 1")


def new_tower_map(st, name=None, **kw):
    """A new map at the end of a "tower" dict's maps."""
    return new_stage(st["maps"], DEFAULTS_TOWER_MAP, name, **kw)


def validate_tower(st):
    """Problems with a "tower" dict (a list of strings)."""
    from andopy_gui.maker import tower
    out, kinds, creeps, names = [], tower.buildable(), tower.creeps(), set()
    if not st.get("maps"):
        out.append("tower: a game needs at least one map")
    for where, ours in [("tower", st)] + [(f"tower map {i + 1}", m) for i, m in enumerate(st.get("maps") or [])]:
        for t in ours.get("towers") or []:
            if t not in kinds:
                out.append(f"{where}: towers should be some of {kinds}, not {t!r}")
    for i, m in enumerate(st.get("maps") or []):
        at = f"tower map {i + 1}"
        if m.get("name") in names:
            out.append(f"{at}: two maps are called {m.get('name')!r}")
        names.add(m.get("name"))
        if m.get("theme") not in TOWER_THEMES:
            out.append(f"{at}: theme should be one of {TOWER_THEMES}")
            continue
        if m.get("sky") not in SKIES or m.get("weather") not in WEATHERS:
            out.append(f"{at}: sky should be one of {SKIES} and weather one of {WEATHERS}")
        if not 20 <= float(m.get("size", 0) or 0) <= 96 or not 1 <= int(m.get("waves", 0) or 0) <= 60:
            out.append(f"{at}: size should be 20 to 96 metres, and waves 1 to 60")
            continue
        try:
            tower.plan(m)
        except (ValueError, TypeError, KeyError) as e:
            out.append(f"{at}: {e}")
        for k, w in enumerate(m.get("wave_list") or []):
            if not w.get("creeps") or any(c not in creeps or int(n) < 1 for c, n in w["creeps"].items()):
                out.append(f"{at}: wave {k + 1} needs creeps, some of {creeps} and how many of each")
    return out


# the racing mode's settings (maker/racing.py has the rules, maker/racing_play.py plays them)
DEFAULTS_RACING = {
    "tracks": [], "unlock": True, "qualify": 3,             # the place needed to open the next track
    "season": True, "points": [10, 8, 6, 5, 4, 3, 2, 1],    # points by place, added up over the tracks
    "paint": "race_red", "number": 7, "seed": 1,            # the player's car; seed: who the rivals are
    "assist": True, "engineer": True, "intro": "", "won_text": "",
}
DEFAULTS_RACING_TRACK = {
    "name": "Track", "style": "circuit", "seed": 1, "length": 0,        # length 0: the style's own range
    "corners": None,                                        # by hand: [[x, z, radius], ...] in driving order
    "car": "auto", "laps": 3, "rivals": 5, "pace": "normal", "sky": "auto", "weather": "none", "intro": "",
}
# the platformer mode's (maker/platformer.py, maker/platformer_play.py)
DEFAULTS_PLATFORMER = {
    "levels": [], "hero": "knight", "hearts": 3, "lives": 5, "unlock": True, "intro": "", "won_text": "",
}
DEFAULTS_PLATFORMER_LEVEL = {
    "name": "Level", "theme": "meadow", "seed": 1, "length": 0, "difficulty": 0.3, "movers": True, "enemies": True,
    "grid": None, "things": [], "blocks": {},               # by hand (see maker/platformer.py's module doc)
    "time": 0, "intro": "",                                 # time: seconds to reach the goal in (0: no limit)
}
# the card and board games' (maker/table.py says what's in a table; maker/table_play.py)
DEFAULTS_TABLE = {
    "tables": [], "unlock": True, "suits": "classic", "back": 3, "cards": [], "deck": {}, "spare": {},
    "deck_size": 15, "build": True, "intro": "", "won_text": "",
}
DEFAULTS_TABLE_TABLE = {
    "name": "Table", "kind": "board", "seed": 1, "skill": "steady", "rival": "computer", "foe": "", "first": True,
    "look": "wood", "undo": True, "board": {}, "track": {}, "patience": {}, "duel": {}, "intro": "",
}

# the titan mode's (maker/titan.py, maker/titan_war.py)
DEFAULTS_TITAN = {
    "missions": [], "titan": "warden", "unlock": True, "radio": True, "seed": 1, "intro": "", "won_text": "",
}
DEFAULTS_TITAN_MISSION = {
    "name": "Mission", "titan": "auto", "seed": 1, "land": "hills", "sky": "auto", "weather": "none", "goal": "waves",
    # waves: how many come; wave_list: them by hand ([{"tank": 4, "bomber": 1}, ...]) or None (from the seed);
    # start ([x, z, heading]), base ([x, z]: "defend") and marks ([[x, z], ...]: "reach", "destroy") by hand, or None
    # (from the seed, count of them); lives: how often the crew can get it up again; hull and toughness: 1 is usual
    "waves": 3, "wave_list": None, "start": None, "base": None, "place": "fort", "marks": None, "count": 3,
    "lives": 1, "hull": 1.0, "toughness": 1.0, "decks": False, "intro": "",
}
# the planes and boats mode's (maker/voyage.py, maker/voyage_play.py)
DEFAULTS_VOYAGE = {
    "trips": [], "unlock": True, "steady": True, "autopilot": True, "radio": True, "seed": 1, "intro": "",
    "won_text": "",
}
DEFAULTS_VOYAGE_TRIP = {
    "name": "Trip", "craft": "floatplane", "seed": 1, "goal": "deliver", "count": 3, "sky": "auto",
    # sea: 0 (glassy) to 5 (rough); wind: [the bearing it comes from, metres a second] or None (by the sea and the
    # seed); places: the islands by hand ([[x, z], ...]) or None (islands of them, from the seed); gates: a course's
    # by hand ([[x, z, height], ...]) or None (count of them, from the seed); time: seconds, or 0 (no limit)
    "weather": "none", "sea": 2, "wind": None, "islands": 5, "places": None, "gates": None, "rivals": 0,
    "pace": "normal", "traffic": True, "time": 0, "intro": "",
}

# the farming mode's (maker/farm.py says what they mean; maker/farm_play.py)
DEFAULTS_FARM = {
    # neighbour: whose voice is on the radio; talk: whether they say anything
    "farms": [], "unlock": True, "talk": True, "neighbour": "Wilf Harrowby", "seed": 1, "intro": "", "won_text": "",
}
DEFAULTS_FARM_FARM = {
    # goal, count, what: "coins", "sell" (of what), "fields", "orders" or "herd"; limit, par: days (0: any; by the goal)
    "name": "Farm", "seed": 1, "goal": "coins", "count": 5000, "what": "wheat", "limit": 0, "par": 0,
    # fields: procibattle's farmland.FIELD's by hand, or None for the usual seven; crops: None for every one
    "fields": None, "machines": ["classic", "plough", "harrow", "drill", "trailer"], "crops": None, "coins": 1800,
    "herd": 0, "season": "spring", "weather": "usual", "pace": "usual", "hands": True, "shop": True, "intro": "",
}

# the submarine mode's (maker/dive.py says what they mean; maker/dive_play.py)
DEFAULTS_DIVE = {
    # tender: whose voice is on the radio; talk: whether they say anything
    "dives": [], "unlock": True, "talk": True, "tender": "Nettie Crake, topside", "seed": 1, "intro": "",
    "won_text": "",
}
DEFAULTS_DIVE_DIVE = {
    # goal, count, what: "coins", "strip" (the wreck what, "" for all of them), "letters", "jobs" or "photos"; limit,
    # par: minutes (0: any; by the goal)
    "name": "Dive", "seed": 1, "goal": "coins", "count": 1500, "what": "", "limit": 0, "par": 0,
    # the rest are procibattle's fathoms.PLAN's. wrecks: fathoms.WRECK's by hand, or None for the usual eleven
    "wrecks": None, "story": False, "bases": {}, "start": "reach", "boats": ["whelk"], "gear": {}, "bags": 2,
    "coins": 250, "hour": 8.0, "work": ["carry", "photo", "sample", "mend", "survey", "probe"], "shop": True,
    "intro": "",
}

# the fishing mode's (maker/fishing.py says what they mean; maker/fishing_play.py)
DEFAULTS_FISHING = {
    # mate: who's beside you; talk: whether they say anything
    "outings": [], "unlock": True, "talk": True, "mate": "Nan Withy", "seed": 1, "intro": "", "won_text": "",
}
DEFAULTS_FISHING_OUTING = {
    # goal, count, what: "catch" (so many of the kind what, "" for any), "weight", "big" (one of count kg), "kinds",
    # "legend", "match" (come count-th or better), "coins" or "ask"; limit, par: minutes (0: any; by the goal)
    "name": "Outing", "seed": 1, "goal": "catch", "count": 5, "what": "", "limit": 0, "par": 0,
    # the water: a kind of procibattle's fishing.WATERS, and its PLAN's parts (None: as the kind has it, or the seed)
    "water": "pond", "title": None, "stock": None, "fish": None, "deep": None, "weeds": None, "lilies": None,
    "snags": None, "holes": None, "stands": None, "legend": None,
    # rods, lures ({name: how many}): the first are in hand; weather: "" for whatever comes; rest: you can wait for
    # another hour; seconds, rivals, skill (0 to 1): a match's
    "rods": ["willow"], "lures": {"worm": 20, "bread": 10}, "coins": 20, "shop": True, "hour": 8.0, "weather": "",
    "rest": True, "seconds": 240, "rivals": 4, "skill": 0.5, "intro": "",
}
# the climbing mode's (maker/climb.py says what they mean; maker/climb_play.py)
DEFAULTS_CLIMB = {
    # skin, sleeve: what the player's hands look like, as a character's do ("": gloves)
    "climbs": [], "unlock": True, "skin": "tan", "sleeve": "", "seed": 1, "intro": "", "won_text": "",
}
DEFAULTS_CLIMB_CLIMB = {
    # need: crystals wanted before the bell counts; limit, par: seconds (0: any; by the wall); falls: how many there may
    # be (0: any); tires: how fast a small edge tires a hand (1: as usual, 0: never)
    "name": "Climb", "seed": 1, "need": 0, "limit": 0, "par": 0, "falls": 0, "tires": 1.0, "hour": "day", "intro": "",
    # the wall: a plan of procibattle's crag (None: as the seed has it)
    "rock": "granite", "grade": 2, "wide": 8.0, "tall": 14.0, "lean": None, "ledges": None, "bumps": None,
    "holds": None, "crystals": None,
}
# the backrooms mode's (maker/backrooms.py says what they mean; maker/backrooms_play.py)
DEFAULTS_BACKROOMS = {
    # who: whoever's in there, as the hub's mirror has them (andopy_gui.hub.avatar); a headset shows their hands
    "wanders": [], "unlock": True, "who": {"people": "human", "parts": "", "role": "civilian", "looks": 7}, "seed": 1,
    "intro": "", "won_text": "",
}
DEFAULTS_BACKROOMS_WANDER = {
    # levels: names from procibattle's backrooms, in turn ([]: all that have a number); goal: "escape" (out of the last
    # of them), "find" (so many lost things: count) or "survive" (so many minutes); par: minutes (0: by the levels)
    "name": "Wander", "seed": 1, "levels": [], "goal": "escape", "count": 5, "minutes": 20, "par": 0, "chances": 4,
    "intro": "",
    # the place: size: how many chunks off what one needs is; cell: metres (its rooms are bigger with bigger ones);
    # light, items: how much of them; outages: whether lamps go out for a while; patience: minutes till what can't be
    # found is put somewhere else
    "size": 3, "cell": 0.6, "light": 1.0, "items": 1.0, "outages": True, "patience": 5.0,
    # creatures: how many at a time, and how sharp their eyes and ears are; fear: how fast nerves go; batteries: how
    # long they last
    "creatures": 1, "sharp": 1.0, "fear": 1.0, "batteries": 1.0, "notes": [],
    # hours: how long it is till a level shifts, by the clock; luck: of a hundred chunks, how many have each of the
    # hidden ways out of the count of levels; funrooms: whether one of those leads to the playrooms; hub: whether the
    # places aside have an arch to Andopy's hub, where there is one, and there's a front door to its street
    "hours": 3.0, "luck": 0.6, "funrooms": True, "hub": True,
    # reality anchors: how often one's found (1: as usual), how many chunks round it stay (0: its own), how many can be
    # down at a time, and whether one has one to begin with
    "anchors": 1.0, "anchor_reach": 1, "anchor_most": 3, "anchor_first": False,
}
# the railway mode's (maker/railway.py says what they mean; maker/railway_play.py)
DEFAULTS_RAILWAY = {
    # guard: who rides at the back; talk: whether they say anything
    "runs": [], "unlock": True, "talk": True, "guard": "Guard Thimble", "seed": 1, "intro": "", "won_text": "",
}
DEFAULTS_RAILWAY_RUN = {
    # goal: "call" (stops, from start: stations' numbers round the line; cars: coaches), "goods" (wagons from the works
    # fetch to the works leave), "sort" (sides: the yard's three roads, each its wagons' numbers from the points inward;
    # want: the first road, as it's to be) or "drive" (count kilometres)
    "name": "Run", "seed": 1, "goal": "call", "start": 0, "stops": [1, 2, 3], "cars": 2, "fetch": 0, "leave": 1,
    "wagons": 4, "sides": [[2, 1], [4, 3], []], "want": [1, 2, 3], "count": 5.0,
    # the line: one of procibattle's railroad.THEMES, and its PLAN's parts (None: as the theme or the seed has it)
    "theme": "vale", "title": None, "sites": None, "features": None, "hills": None, "speed": None,
    # ease: how much longer than a brisk run the timetable allows; limit: minutes (0: any); least: the stars it takes
    # to have won. traffic: other trains; crossing: you may have to wait for one; herds: beasts on the line
    "engine": "tank", "livery": "", "fireman": True, "ease": 1.15, "limit": 0, "least": 1, "hour": 10.0,
    "weather": "clear", "traffic": 1, "crossing": True, "herds": True, "intro": "",
}
# the stealth mode's (maker/stealth.py says what they mean; maker/stealth_play.py)
DEFAULTS_STEALTH = {
    # who: your name; voice: "woman" or "man"; hero: how you're dressed (maker.night_view.FOLK)
    "jobs": [], "unlock": True, "talk": True, "who": "You", "voice": "woman", "hero": "hood", "seed": 1, "intro": "",
    "won_text": "",
}
DEFAULTS_STEALTH_JOB = {
    # place: one of maker.stealth.PLACES, made from the number house; door, lamps ({"room": lit}): None and {} are as
    # it comes. tasks: do is "take", "crack" or "copy"; friend: somebody to bring out ("" for nobody), looking like pal
    "name": "Job", "seed": 1, "place": "pub", "house": 1, "called": "",
    "tasks": [{"do": "take", "label": "the cup", "item": "cup", "room": None}], "friend": "", "pal": "papa",
    # guards: watch, captain, clerk or dog, with a round of [[x, z], ...] or None; cameras: how many, or a list of rooms
    "guards": [{"kind": "watch", "round": None}], "cameras": 0, "beams": 0, "locks": 1, "cards": 0, "vents": 1,
    "lockers": 2, "side_doors": 0.6, "dark": 0.15, "door": None, "lamps": {}, "loot": ["watch"],
    # kit, skills: of procibattle's stealth GADGETS and UPGRADES; level: "" (the player's), easy, normal or hard;
    # limit: minutes (0: any); ghost: being seen loses it; second: caught, you can go back to the last quiet moment
    "kit": {"coin": 3, "smoke": 1}, "skills": [], "level": "", "limit": 0, "ghost": False, "second": True, "intro": "",
}

# the strategy mode's (maker/strategy.py says what a battle has; maker/strategy_play.py)
DEFAULTS_STRATEGY = {
    # kinds: changes to units and buildings, {"trooper": {"title": "Guard", "hp": 60}} (procibattle.warkinds.adjust);
    # talk: troops answer, and people in a story have voices
    "battles": [], "unlock": True, "talk": True, "kinds": {}, "seed": 1, "intro": "", "won_text": "",
}
DEFAULTS_STRATEGY_SIDE = {"people": "skarn", "who": "computer", "team": 1, "name": "", "level": "easy",
                          "starts": "base", "ore": 50, "gas": 0, "allow": None}
DEFAULTS_STRATEGY_BATTLE = {
    # minutes, ore and place are for the goals that need them; par: minutes for the second star (0: any will do), and
    # spare: how many may be lost for the third
    "name": "Battle", "seed": 1, "theme": "rust", "size": 72, "map": None,
    "sides": [dict(DEFAULTS_STRATEGY_SIDE, people="compact", who="you", team=0), DEFAULTS_STRATEGY_SIDE],
    "units": [], "goal": "raze", "minutes": 8, "ore": 1500, "place": None, "events": [], "par": 15, "spare": 25,
    "hint": "", "intro": "",
}

# the space simulation mode's (maker/cosmos.py says what they mean; maker/cosmos_play.py)
DEFAULTS_COSMOS = {
    # peoples: changes to them, {"league": {"name": "The Tin League", "warlike": 0.1}} (procibattle.universe.adjust);
    # voices: who sounds like what in a story, {"Aunt Fen": ["woman", 3]}; talk: whether people are heard
    "voyages": [], "unlock": True, "talk": True, "peoples": {}, "voices": {}, "seed": 1, "intro": "", "won_text": "",
}
DEFAULTS_COSMOS_STEP = {"title": "Go and see", "who": "", "say": "", "text": "", "goal": ["visit", "@near", 1],
                        "pay": 500, "foes": None, "gift": None}
DEFAULTS_COSMOS_VOYAGE = {
    "name": "Voyage", "seed": 1, "goal": "story", "count": 0, "limit": 0, "par": 0, "begin": "ship",
    "story": [DEFAULTS_COSMOS_STEP], "end": {"title": "", "text": "", "who": "", "say": "", "money": 0},
    # the galaxy: made (size systems, begun among people), or laid out by hand
    "size": 14, "people": "league", "systems": None, "links": [], "danger": 1.0, "politics": True, "wars": [],
    # off: what it does without (procibattle.features.FEATURES); cyber: changes to cybernetics.SETTINGS;
    # hollow: to hollow.SETTINGS (days, but for waves)
    "off": [], "cyber": {}, "hollow": {},
    # what you have, and what's thought of you
    "money": 6000, "ships": ["shuttle"], "ship": "Second Wind", "fit": {}, "cargo": {}, "pack": {}, "likes": {},
    "intro": "",
}

# the tactics mode's (maker/tactics.py says how a battle is laid out by hand; maker/tactics_play.py)
DEFAULTS_TACTICS = {
    # grow: people get experience, and choose what to learn; shop: gold buys arms, charms and people between battles;
    # fallen: what becomes of them ("back", "rest" or "gone"); talk: people say things in battle
    "battles": [], "heroes": [], "unlock": True, "grow": True, "shop": True, "gold": 100, "fallen": "rest",
    "talk": True, "seed": 1, "intro": "", "won_text": "",
}
DEFAULTS_TACTICS_HERO = {"name": "Hero", "cls": "knight", "level": 1, "look": 1, "skills": [], "joins": 1}
DEFAULTS_TACTICS_BATTLE = {
    "name": "Battle", "kind": "rout", "theme": "meadow", "seed": 1, "size": [14, 16], "gang": "auto", "level": 1,
    # many: how many foes there are, 1 being usual; most: how many of the band can go; limit: rounds, or 0 (any; for
    # "hold", 6 or so); par: rounds for the third star (0: by its kind); lines, after: ["Maud: Quiet, now.", ...]
    "many": 1.0, "most": 4, "pay": 100, "limit": 0, "par": 0, "sky": "auto", "weather": "auto", "about": "",
    "ground": None, "heights": None, "things": None, "starts": None, "exits": None, "goal": None, "foes": None,
    "waves": None, "lines": [], "after": [], "intro": "",
}


def _staged(data, part, defaults, stages, stage_defaults, first):
    """A project's (or game.json dict's) part with a list of stages, anything missing filled in (in place)."""
    st = getattr(data, "data", data).setdefault(part, {})
    for k, v in defaults.items():
        st.setdefault(k, copy.deepcopy(v))
    if not st[stages]:
        st[stages].append({"name": first})
    for m in st[stages]:
        for k, v in stage_defaults.items():
            m.setdefault(k, copy.deepcopy(v))
    return st


def new_stage(stages, defaults, name=None, **kw):
    """A new stage (a map, a track, a level) at the end of a list of them, its name and seed not yet used."""
    used = {m["name"] for m in stages}
    k = len(used) + 1
    while name is None or name in used:
        name, k = f"{defaults['name']} {k}", k + 1
    m = dict(copy.deepcopy(defaults), **dict({"name": name, "seed": k}, **kw))
    stages.append(m)
    return m


def racing_settings(data):
    """A project's (or game.json dict's) "racing" part, with anything missing filled in (in place)."""
    return _staged(data, "racing", DEFAULTS_RACING, "tracks", DEFAULTS_RACING_TRACK, "Track 1")


def platformer_settings(data):
    """A project's (or game.json dict's) "platformer" part, with anything missing filled in (in place)."""
    return _staged(data, "platformer", DEFAULTS_PLATFORMER, "levels", DEFAULTS_PLATFORMER_LEVEL, "Level 1")


def table_settings(data):
    """A project's (or game.json dict's) "table" part, with anything missing filled in (in place)."""
    return _staged(data, "table", DEFAULTS_TABLE, "tables", DEFAULTS_TABLE_TABLE, "Table 1")


def titan_settings(data):
    """A project's (or game.json dict's) "titan" part, with anything missing filled in (in place)."""
    return _staged(data, "titan", DEFAULTS_TITAN, "missions", DEFAULTS_TITAN_MISSION, "Mission 1")


def voyage_settings(data):
    """A project's (or game.json dict's) "voyage" part, with anything missing filled in (in place)."""
    return _staged(data, "voyage", DEFAULTS_VOYAGE, "trips", DEFAULTS_VOYAGE_TRIP, "Trip 1")


def farm_settings(data):
    """A project's (or game.json dict's) "farm" part, with anything missing filled in (in place)."""
    return _staged(data, "farm", DEFAULTS_FARM, "farms", DEFAULTS_FARM_FARM, "Farm 1")


def dive_settings(data):
    """A project's (or game.json dict's) "dive" part, with anything missing filled in (in place)."""
    return _staged(data, "dive", DEFAULTS_DIVE, "dives", DEFAULTS_DIVE_DIVE, "Dive 1")


def fishing_settings(data):
    """A project's (or game.json dict's) "fishing" part, with anything missing filled in (in place)."""
    return _staged(data, "fishing", DEFAULTS_FISHING, "outings", DEFAULTS_FISHING_OUTING, "Outing 1")


def climb_settings(data):
    """A project's (or game.json dict's) "climb" part, with anything missing filled in (in place)."""
    return _staged(data, "climb", DEFAULTS_CLIMB, "climbs", DEFAULTS_CLIMB_CLIMB, "Climb 1")


def _names(part, what, stages):
    """Problems with a list of stages' names."""
    out, names = [], set()
    if not stages:
        out.append(f"{part}: a game needs at least one {what}")
    for i, m in enumerate(stages or []):
        if not m.get("name") or m["name"] in names:
            out.append(f"{part} {what} {i + 1}: needs a name of its own, not {m.get('name')!r}")
        names.add(m.get("name"))
    return out


def validate_racing(st):
    """Problems with a "racing" dict (a list of strings)."""
    from andopy_gui.maker import racing
    out = _names("racing", "track", st.get("tracks"))
    if st.get("paint") not in racing.PAINTS:
        out.append(f"racing: paint should be one of {racing.PAINTS}")
    if not 1 <= int(st.get("number", 0) or 0) <= 9 or int(st.get("qualify", 0) or 0) < 1:
        out.append("racing: number should be 1 to 9, and qualify a place (1 or more)")
    for i, m in enumerate(st.get("tracks") or []):
        at = f"racing track {i + 1}"
        for key, ok in (("style", racing.STYLES), ("car", ("auto",) + racing.CLASSES), ("pace", tuple(racing.PACES)),
                        ("sky", SKIES), ("weather", WEATHERS)):
            if m.get(key) not in ok:
                out.append(f"{at}: {key} should be one of {ok}")
        if not 1 <= int(m.get("laps", 0) or 0) <= 50 or not 0 <= int(m.get("rivals", 0) or 0) <= racing.MAX_RIVALS:
            out.append(f"{at}: laps should be 1 to 50, and rivals 0 to {racing.MAX_RIVALS}")
        if m.get("corners") and m.get("style") in racing.STYLES:
            try:
                racing.track(m)
            except (ValueError, TypeError, IndexError) as e:
                out.append(f"{at}: {e}")
    return out


def _spots(at, what, places, n, most):
    """Problems with a list of places by hand (None is fine: they come from the seed), n numbers each."""
    if places is None:
        return []
    if not isinstance(places, list) or not places or not all(
            isinstance(p, (list, tuple)) and len(p) == n and all(
                isinstance(v, (int, float)) for v in p) for p in places):
        return [f"{at}: {what} should be None or a list of places, {n} numbers each"]
    if any(max(abs(p[0]), abs(p[1])) > most for p in places):
        return [f"{at}: {what} should be within {most:.0f} m of the middle"]
    return []


def validate_titan(st):
    """Problems with a "titan" dict (a list of strings)."""
    from andopy_gui.maker import titan
    out = _names("titan", "mission", st.get("missions"))
    if st.get("titan") not in titan.TITANS:
        out.append(f"titan: titan should be one of {tuple(titan.TITANS)}")
    for i, m in enumerate(st.get("missions") or []):
        at = f"titan mission {i + 1}"
        for key, ok in (("titan", ("auto",) + tuple(titan.TITANS)), ("land", tuple(titan.LANDS)), ("goal", titan.GOALS),
                        ("place", titan.BASES), ("sky", SKIES), ("weather", WEATHERS)):
            if m.get(key) not in ok:
                out.append(f"{at}: {key} should be one of {ok}")
        for key, lo, hi in (("waves", 0 if m.get("goal") in ("reach", "destroy") else 1, 20), ("count", 1, 9),
                            ("lives", 0, 9), ("hull", 0.2, 5), ("toughness", 0.2, 5)):
            if not lo <= float(m.get(key, 0) or 0) <= hi:
                out.append(f"{at}: {key} should be {lo} to {hi}")
        out += _spots(at, "start", None if m.get("start") is None else [m["start"]], 3, titan.EDGE)
        out += _spots(at, "base", None if m.get("base") is None else [m["base"]], 2, titan.EDGE)
        out += _spots(at, "marks", m.get("marks"), 2, titan.EDGE)
        for k, w in enumerate(m.get("wave_list") or []):
            if not isinstance(w, dict) or not any(w.values()) or not set(w) <= set(titan.COMERS):
                out.append(f"{at}: wave {k + 1} should say how many of {titan.COMERS} come")
    return out


def tactics_settings(data):
    """A project's (or game.json dict's) "tactics" part, with anything missing filled in (in place)."""
    st = _staged(data, "tactics", DEFAULTS_TACTICS, "battles", DEFAULTS_TACTICS_BATTLE, "Battle 1")
    if not st["heroes"]:
        st["heroes"] += [dict(name=name, cls=cls, look=n + 1) for n, (name, cls) in enumerate(
            (("Maud", "knight"), ("Corvin", "archer"), ("Isolde", "mage"), ("Bram", "cleric")))]
    for h in st["heroes"]:
        for k, v in DEFAULTS_TACTICS_HERO.items():
            h.setdefault(k, copy.deepcopy(v))
    for m in st["battles"]:
        for q in m["foes"] or []:
            for k, v in (("level", 0), ("boss", False), ("name", ""), ("awake", False)):
                q.setdefault(k, v)
    return st


def validate_tactics(st):
    """Problems with a "tactics" dict (a list of strings). Whether each map can be fought over takes longer to say:
    see tactics.check."""
    from andopy_gui.maker import tactics
    from procibattle import tactics as T
    out = _names("tactics", "battle", st.get("battles"))
    if st.get("fallen", "rest") not in tactics.FALLEN:
        out.append(f"tactics: fallen should be one of {tuple(tactics.FALLEN)}")
    heroes = st.get("heroes") or []
    if len({h.get("name") for h in heroes}) < len(heroes) or not all(h.get("name") for h in heroes):
        out.append("tactics: every hero needs a name of their own")
    if len(heroes) > T.ROSTER:
        out.append(f"tactics: a band has {T.ROSTER} heroes at most")
    if heroes and not any(int(h.get("joins", 1)) <= 1 for h in heroes):
        out.append("tactics: somebody has to be there from the first battle")
    for h in heroes:
        cls = T.CLASSES.get(h.get("cls"))
        if cls is None:
            out.append(f"tactics: {h.get('name')}'s cls should be one of {tuple(T.CLASSES)}")
        elif not set(h.get("skills") or []) <= set(T.SKILLS):
            out.append(f"tactics: {h.get('name')} has a skill there isn't")
        if not 1 <= int(h.get("level", 1)) <= 15:
            out.append(f"tactics: {h.get('name')}'s level should be 1 to 15")
    for i, m in enumerate(st.get("battles") or []):
        at = f"tactics battle {i + 1}"
        for key, ok in (("kind", tuple(T.KINDS)), ("theme", tuple(T.THEMES)), ("gang", ("auto",) + tuple(T.GANGS)),
                        ("sky", SKIES), ("weather", ("auto",) + WEATHERS)):
            if m.get(key) not in ok:
                out.append(f"{at}: {key} should be one of {ok}")
        for key, lo, hi in (("level", 1, 15), ("many", 0.2, 3), ("most", 1, T.ROSTER), ("limit", 0, 60),
                            ("par", 0, 60), ("pay", 0, 100000)):
            if not lo <= float(m.get(key, 0) or 0) <= hi:
                out.append(f"{at}: {key} should be {lo} to {hi}")
        size = m.get("size") or [0, 0]
        if len(size) != 2 or not all(lo <= n <= hi for n, (lo, hi) in zip(size, tactics.SIZES)):
            out.append(f"{at}: size should be [cells across, cells deep], {tactics.SIZES[0]} and {tactics.SIZES[1]}")
        if m.get("ground") is not None:
            out += [f"{at}: {p}" for p in _rows(m, T.Field)]
        for q in m.get("foes") or []:
            if q.get("kind") not in T.FOES or len(q.get("at") or ()) != 2:
                out.append(f"{at}: a foe needs a kind, one of {tuple(T.FOES)}, and at, its cell")
        for w in m.get("waves") or []:
            if len(w) != 2 or not isinstance(w[1], dict) or not set(w[1]) <= set(T.FOES):
                out.append(f"{at}: waves should be [[round, {{kind: how many}}], ...]")
    return out


def _rows(m, field):
    """What's wrong with the rows of a battle laid out by hand."""
    rows = m["ground"]
    if not rows or [len(rows[0]), len(rows)] != list(m.get("size") or ()):
        yield "its ground should be as many rows and letters as its size says"
        return
    for key, ok in (("ground", field.LETTERS), ("heights", "0123456789"), ("things", "." + "".join(field.MARKS))):
        part = m.get(key)
        if part is None or len(part) != len(rows) or any(len(r) != len(rows[0]) or set(r) - set(ok) for r in part):
            yield f"{key} should be {len(rows)} rows of {len(rows[0])}, of {''.join(ok)}"


def validate_voyage(st):
    """Problems with a "voyage" dict (a list of strings)."""
    from andopy_gui.maker import voyage
    out = _names("voyage", "trip", st.get("trips"))
    crafts = voyage.crafts()
    for i, m in enumerate(st.get("trips") or []):
        at = f"voyage trip {i + 1}"
        kind = m.get("craft")
        if kind not in crafts:
            out.append(f"{at}: craft should be one of {tuple(crafts)}")
        elif m.get("goal") not in voyage.goals_for(kind):
            out.append(f"{at}: a {kind}'s goal should be one of {voyage.goals_for(kind)}")
        for key, ok in (("pace", tuple(voyage.PACES)), ("sky", SKIES), ("weather", WEATHERS)):
            if m.get(key) not in ok:
                out.append(f"{at}: {key} should be one of {ok}")
        least = 2 if m.get("goal") == "deliver" else 1
        for key, lo, hi in (("count", 1, voyage.MOST_COUNT), ("sea", 0, voyage.MOST_SEA),
                            ("islands", least, voyage.MOST_ISLANDS), ("rivals", 0, voyage.MOST_RIVALS),
                            ("time", 0, 36000)):
            if not lo <= float(m.get(key, 0) or 0) <= hi:
                out.append(f"{at}: {key} should be {lo} to {hi}")
        w = m.get("wind")
        if w is not None and not (isinstance(w, (list, tuple)) and len(w) == 2 and 0 <= float(w[1]) <= 25):
            out.append(f"{at}: wind should be None or [the bearing it comes from, metres a second (up to 25)]")
        out += _spots(at, "places", m.get("places"), 2, voyage.EDGE)
        out += _spots(at, "gates", m.get("gates"), 3, voyage.EDGE)
        if m.get("places") is not None and not least <= len(m["places"]) <= voyage.MOST_ISLANDS:
            out.append(f"{at}: it needs {least} to {voyage.MOST_ISLANDS} islands")
    return out


def validate_farm(st):
    """Problems with a "farm" dict (a list of strings)."""
    from andopy_gui.maker import farm
    out = _names("farm", "farm", st.get("farms"))
    for i, m in enumerate(st.get("farms") or []):
        out += [f"farm {i + 1}: {p}" for p in farm.problems(dict(DEFAULTS_FARM_FARM, **m))]
    return out


def validate_dive(st):
    """Problems with a "dive" dict (a list of strings)."""
    from andopy_gui.maker import dive
    out = _names("dive", "dive", st.get("dives"))
    for i, m in enumerate(st.get("dives") or []):
        out += [f"dive {i + 1}: {p}" for p in dive.problems(dict(DEFAULTS_DIVE_DIVE, **m))]
    return out


def validate_fishing(st):
    """Problems with a "fishing" dict (a list of strings)."""
    from andopy_gui.maker import fishing as fish
    out = _names("fishing", "outing", st.get("outings"))
    for i, m in enumerate(st.get("outings") or []):
        out += [f"outing {i + 1}: {p}" for p in fish.problems(dict(DEFAULTS_FISHING_OUTING, **m))]
    return out


def validate_climb(st):
    """Problems with a "climb" dict (a list of strings)."""
    from andopy_gui.maker import climb
    out = _names("climb", "climb", st.get("climbs"))
    for i, m in enumerate(st.get("climbs") or []):
        out += [f"climb {i + 1}: {p}" for p in climb.problems(dict(DEFAULTS_CLIMB_CLIMB, **m))]
    return out


def backrooms_settings(data):
    """A project's (or game.json dict's) "backrooms" part, with anything missing filled in (in place)."""
    return _staged(data, "backrooms", DEFAULTS_BACKROOMS, "wanders", DEFAULTS_BACKROOMS_WANDER, "Wander 1")


def validate_backrooms(st):
    """Problems with a "backrooms" dict (a list of strings)."""
    from andopy_gui.maker import backrooms
    out = _names("backrooms", "wander", st.get("wanders"))
    for i, m in enumerate(st.get("wanders") or []):
        out += [f"wander {i + 1}: {p}" for p in backrooms.problems(dict(DEFAULTS_BACKROOMS_WANDER, **m))]
    return out


def railway_settings(data):
    """A project's (or game.json dict's) "railway" part, with anything missing filled in (in place)."""
    return _staged(data, "railway", DEFAULTS_RAILWAY, "runs", DEFAULTS_RAILWAY_RUN, "Run 1")


def validate_railway(st):
    """Problems with a "railway" dict (a list of strings)."""
    from andopy_gui.maker import railway
    out = _names("railway", "run", st.get("runs"))
    for i, m in enumerate(st.get("runs") or []):
        out += [f"run {i + 1}: {p}" for p in railway.problems(dict(DEFAULTS_RAILWAY_RUN, **m))]
    return out


def stealth_settings(data):
    """A project's (or game.json dict's) "stealth" part, with anything missing filled in (in place)."""
    return _staged(data, "stealth", DEFAULTS_STEALTH, "jobs", DEFAULTS_STEALTH_JOB, "Job 1")


def validate_stealth(st):
    """Problems with a "stealth" dict (a list of strings)."""
    from andopy_gui.maker import stealth
    out = _names("stealth", "job", st.get("jobs"))
    for i, m in enumerate(st.get("jobs") or []):
        out += [f"job {i + 1}: {p}" for p in stealth.problems(dict(DEFAULTS_STEALTH_JOB, **m))]
    return out


def strategy_settings(data):
    """A project's (or game.json dict's) "strategy" part, with anything missing filled in (in place)."""
    st = _staged(data, "strategy", DEFAULTS_STRATEGY, "battles", DEFAULTS_STRATEGY_BATTLE, "Battle 1")
    for m in st["battles"]:
        for s in m["sides"]:
            for k, v in DEFAULTS_STRATEGY_SIDE.items():
                s.setdefault(k, copy.deepcopy(v))
    return st


def cosmos_settings(data):
    """A project's (or game.json dict's) "cosmos" part, with anything missing filled in (in place)."""
    st = _staged(data, "cosmos", DEFAULTS_COSMOS, "voyages", DEFAULTS_COSMOS_VOYAGE, "Voyage 1")
    for m in st["voyages"]:
        for s in m["story"]:
            for k, v in DEFAULTS_COSMOS_STEP.items():
                s.setdefault(k, copy.deepcopy(v))
        for k, v in DEFAULTS_COSMOS_VOYAGE["end"].items():
            m["end"].setdefault(k, v)
    return st


def validate_cosmos(st):
    """Problems with a "cosmos" dict (a list of strings)."""
    from andopy_gui.maker import cosmos
    from procibattle import universe
    out = _names("cosmos", "voyage", st.get("voyages"))
    out += [f"cosmos peoples: there are none called {f!r}" for f in st.get("peoples") or {}
            if f not in universe.FACTIONS]
    out += [f"cosmos voices: {who} should have [one of {cosmos.VOICES}, a number]"
            for who, v in (st.get("voices") or {}).items() if len(v) != 2 or v[0] not in cosmos.VOICES]
    for i, m in enumerate(st.get("voyages") or []):
        out += [f"voyage {i + 1}: {p}" for p in cosmos.problems(dict(DEFAULTS_COSMOS_VOYAGE, **m))]
    return out


def validate_strategy(st):
    """Problems with a "strategy" dict (a list of strings)."""
    from andopy_gui.maker import strategy
    from procibattle import warkinds
    out = _names("strategy", "battle", st.get("battles"))
    out += [f"strategy kinds: {why}" for why in warkinds.wrong(st.get("kinds") or {})]
    for i, m in enumerate(st.get("battles") or []):
        m = dict(DEFAULTS_STRATEGY_BATTLE, **m)
        m["sides"] = [dict(DEFAULTS_STRATEGY_SIDE, **s) for s in m["sides"]]
        out += [f"battle {i + 1}: {p}" for p in strategy.problems(m)]
    return out


def validate_platformer(st):
    """Problems with a "platformer" dict (a list of strings). Whether each goal can be reached takes longer to
    say: see platformer.check."""
    from andopy_gui.maker import platformer
    out = _names("platformer", "level", st.get("levels"))
    if st.get("hero") not in platformer.heroes():
        out.append(f"platformer: hero should be one of {platformer.heroes()}")
    if not 1 <= int(st.get("hearts", 0) or 0) <= 9 or not 1 <= int(st.get("lives", 0) or 0) <= 99:
        out.append("platformer: hearts should be 1 to 9, and lives 1 to 99")
    for i, m in enumerate(st.get("levels") or []):
        at = f"platformer level {i + 1}"
        if m.get("theme") not in platformer.THEMES:
            out.append(f"{at}: theme should be one of {platformer.THEMES}")
        elif m.get("grid"):
            try:
                platformer.level(m)
            except (ValueError, TypeError, KeyError) as e:
                out.append(f"{at}: {e}")
        elif int(m.get("length", 0) or 0) and not 60 <= int(m["length"]) <= 400:
            out.append(f"{at}: length should be 60 to 400 tiles, or 0")
    return out


def validate_table(st):
    """Problems with a "table" dict (a list of strings)."""
    from andopy_gui.maker import table
    out = _names("table", "table", st.get("tables"))
    if st.get("suits") not in ("classic", "fable"):
        out.append("table: suits should be classic or fable")
    out += [f"table cards: {why}" for why in table.check_cards(st)]
    for i, m in enumerate(st.get("tables") or []):
        at = f"table {i + 1}"
        for key, ok in (("kind", table.KINDS), ("skill", table.SKILLS), ("rival", table.RIVALS),
                        ("look", table.LOOKS)):
            if m.get(key) not in ok:
                out.append(f"{at}: {key} should be one of {ok}")
        why = table.check(st, m) if m.get("kind") in table.KINDS else ""
        if why:
            out.append(f"{at}: {why}")
    return out


def rpg2d_settings(data):
    """A game.json dict's "rpg2d" part, with anything missing filled in (in place)."""
    st = data.setdefault("rpg2d", {})
    for k, v in DEFAULTS_2D.items():
        st.setdefault(k, copy.deepcopy(v))
    for k, v in DEFAULTS_2D["world"].items():
        st["world"].setdefault(k, v)
    for p in st["places"]:
        for k, v in PLACE_PROPS.get(p.get("kind"), {}).items():
            p.setdefault("props", {}).setdefault(k, copy.deepcopy(v))
    return st


def validate_rpg2d(st):
    """Problems with a "rpg2d" dict (a list of strings)."""
    out = []
    if st.get("view") not in VIEWS_2D:
        out.append(f"rpg2d.view should be one of {VIEWS_2D}")
    if not st.get("party") or len(st["party"]) > 4 or any(c not in CLASSES_2D for c in st["party"]):
        out.append(f"rpg2d.party should be 1-4 of {CLASSES_2D}")
    if st.get("goal") not in GOALS_2D:
        out.append(f"rpg2d.goal should be one of {GOALS_2D}")
    ids = set()
    for p in st.get("places", []):
        if p.get("kind") not in PLACE_KINDS:
            out.append(f"rpg2d place {p.get('id')!r}: kind should be one of {PLACE_KINDS}")
        if p.get("id") in ids:
            out.append(f"rpg2d: two places have the id {p.get('id')!r}")
        ids.add(p.get("id"))
        if len(p.get("cell", [])) != 2 or not p.get("map"):
            out.append(f"rpg2d place {p.get('id')!r} needs a map and cell [x, y]")
    return out


def new_place(st, kind, map_id, cell, name=None):
    """A new place on a map of a "rpg2d" dict (added to its places)."""
    used = {p["id"] for p in st["places"]}
    k = len(used) + 1
    while f"p{k}" in used:
        k += 1
    p = {"id": f"p{k}", "kind": kind, "map": map_id, "cell": [int(cell[0]), int(cell[1])],
         "name": name or {"person": "Villager", "chest": "Chest", "sign": "Sign", "fight": "Ambush"}[kind],
         "props": copy.deepcopy(PLACE_PROPS[kind])}
    st["places"].append(p)
    return p


def level_label(asset_id):
    return dict(LEVEL_ASSETS).get(asset_id, asset_id)


def is_outdoor(asset_id):
    return asset_id.split("/")[0] in OUTDOOR_KITS


def new_level(name="Level", asset="dungeon/dungeon", variant=None, seed=0, params=None):
    return {"name": name, "generator": {"asset": asset, "variant": variant, "seed": seed, "params": dict(params or {})},
            "encounters": {"on": True, "level": 1, "difficulty": "normal", "density": 0.6},
            "environment": {"sky": "auto", "weather": "none", "music": "auto", "ambient": "auto", "dark": "auto",
                            "temp": "auto", "surface": "auto", "hazards": "auto", "gravity": "normal",
                            "afar": False, "touch": False},
            "goal": "exit", "entities": [], "resources": {"rocks": 0, "herbs": 0, "level": 1},
            "work_goal": {"gold": 0, "have": {}, "skills": {}, "made": {}, "text": ""}}


def new_entity(kind, pos=(0.0, 0.0, 0.0), name=None, model="default", yaw=0.0, entity_id=None, **props):
    if kind not in ENTITY_KINDS:
        raise ValueError(f"unknown entity kind {kind!r}: use one of {sorted(ENTITY_KINDS)}")
    p = dict(copy.deepcopy(ENTITY_KINDS[kind][1]))
    p.update(props)
    return {"id": entity_id or "", "name": name or kind.capitalize(), "kind": kind,
            "model": copy.deepcopy(DEFAULT_MODELS.get(kind)) if model == "default" else model,
            "pos": [float(v) for v in pos], "yaw": float(yaw), "scale": 1.0, "props": p, "script": "", "anchor": ""}


def default_data(mode="first_person", title="My game"):
    return {
        "format": FORMAT, "title": title, "about": "", "mode": mode,
        "player": {"model": {"asset": "characters/fantasy", "variant": "knight", "seed": 1}, "health": 100,
                   "speed": 4.5, "attack": {"kind": "bolt" if mode == "first_person" else "melee", "damage": 10,
                                            "rate": 0.5, "range": 1.8},
                   "viewmodel": {"asset": "fps/magic", "variant": "staff"} if mode == "first_person" else None},
        "army": [],
        "loot": {"on": True, "era": "auto", "drop_chance": 0.25, "chest_chance": 0.6, "luck": 0.0, "start": None},
        "work": {"capacity": 24, "tools": [], "items": {}, "speed": 1.0},
        "factory": {"build": False, "free": False, "pieces": [], "speed": 1.0, "view": "3d"},
        "ships": copy.deepcopy(SHIPS_DEFAULTS),
        "look": dict(LOOK_DEFAULTS),
        "awards": [],         # achievements (andopy_gui.awards.Rules)
        "levels": [new_level("Level 1")],
        "scripts": [],
        "saves": True,        # the game saves itself, and its title screen offers Continue (maker.saving)
        "friends": True,      # they can play it together, where its type can be (maker.together)
        # the editor's own settings (no effect on the game): keep_height stops a dragged thing
        # jumping more than max_jump metres up or down (onto a table top, off a ledge)
        "editor": {"keep_height": False, "max_jump": 1.5},
    }


class Project:
    """A game project: data (the game.json dict) and folder (where it lives; None for one not saved)."""

    def __init__(self, data=None, folder=None):
        self.data = data if data is not None else default_data()
        self.folder = folder
        self.model_errors = []                # [(a file in models/, what's wrong with it), ...]
        fill_defaults(self.data)

    # shortcuts
    @property
    def title(self):
        return self.data["title"]

    @property
    def mode(self):
        return self.data["mode"]

    @property
    def levels(self):
        return self.data["levels"]

    @property
    def player(self):
        return self.data["player"]

    def path(self, *parts):
        return os.path.join(self.folder or ".", *parts)

    def save(self, folder=None):
        """Writes game.json (and makes the folder and its scripts folder)."""
        if folder:
            self.folder = folder
        if not self.folder:
            raise ValueError("the project has no folder: save(folder)")
        os.makedirs(self.path("scripts"), exist_ok=True)
        problems = validate(self.data)
        if problems:
            raise ValueError("game.json isn't valid: " + "; ".join(problems))
        tmp = self.path("game.json.part")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=1)
        os.replace(tmp, self.path("game.json"))
        return self.path("game.json")

    def copy(self):
        return Project(copy.deepcopy(self.data), self.folder)

    def next_id(self, level):
        """A new entity id, unique in the level."""
        used = {e["id"] for e in level["entities"]}
        k = len(used) + 1
        while f"e{k}" in used:
            k += 1
        return f"e{k}"

    def add_entity(self, level, kind, pos, **kw):
        e = new_entity(kind, pos, entity_id=self.next_id(level), **kw)
        level["entities"].append(e)
        return e

    def script_paths(self):
        return [self.path(s) for s in self.data.get("scripts", [])]


def load_models(folder):
    """Puts a project's own models (models/*.py: other programs', brought in, or written by hand with procibattle.made)
    among the assets, as "mine/<name>", in place of the last project's. Returns [(file, what's wrong with it), ...]."""
    where = os.path.join(folder, "models")
    files = sorted(n for n in os.listdir(where) if n.endswith(".py")) if os.path.isdir(where) else []
    if not files and "procibattle.made" not in sys.modules:
        return []
    from procibattle import made
    made.forget()
    wrong = []
    for n in files:
        try:
            made.register(os.path.join(where, n))
        except Exception as e:  # noqa: BLE001  (it's a program: anything may be the matter)
            wrong.append((n, f"{type(e).__name__}: {e}"))
    return wrong


def bring_model(folder, path, **options):
    """Makes models/<name>.py in a project of another program's .glb, .gltf, .fbx or .obj, for the asset "mine/<name>".
    options: procibattle.convert.convert's (height, up, pictures...). Returns (the asset's id, a report)."""
    from procibattle import convert, made
    report = convert.convert(path, os.path.join(folder, "models", convert.file_name(path)), **options)
    return made.register(report.path).id, report


def pieces():
    """The names of what's been made by hand in the hub's workshop (andopy_gui.pieces), the newest first."""
    from andopy_gui import pieces as made_there
    return made_there.Shelf().names


def bring_piece(folder, name):
    """Puts one of those in a project, as models/<name>.py. Returns the asset's id, "mine/<name>"."""
    from andopy_gui import pieces as made_there
    from procibattle import made
    shelf = made_there.Shelf()
    shelf.open(name)                                     # (which writes its program, if it's come from a friend)
    where = os.path.join(folder, "models", os.path.basename(shelf.path(name)))
    os.makedirs(os.path.dirname(where), exist_ok=True)
    shutil.copyfile(shelf.path(name), where)
    return made.register(where).id


def fill_defaults(data):
    """Fills in what an older or hand-written game.json leaves out (in place)."""
    base = default_data(data.get("mode", "first_person"), data.get("title", "My game"))
    for k, v in base.items():
        data.setdefault(k, copy.deepcopy(v))
    for k, v in base["editor"].items():
        data["editor"].setdefault(k, v)
    for part in ("loot", "work", "factory", "ships", "look"):
        for k, v in base[part].items():
            data[part].setdefault(k, copy.deepcopy(v))
    for k, v in base["player"].items():
        data["player"].setdefault(k, copy.deepcopy(v))
    for k, v in base["player"]["attack"].items():
        data["player"]["attack"].setdefault(k, v)
    if data.get("mode") == "rpg2d":
        rpg2d_settings(data)
    if data.get("mode") == "space":
        space_settings(data)
    if data.get("mode") in STAGED:
        globals()[f"{data['mode']}_settings"](data)
    for i, lv in enumerate(data["levels"]):
        ref = new_level(f"Level {i + 1}")
        for k, v in ref.items():
            lv.setdefault(k, copy.deepcopy(v))
        for part in ("generator", "encounters", "environment", "resources", "work_goal"):
            for k, v in ref[part].items():
                lv[part].setdefault(k, v)
        for e in lv["entities"]:
            ref_e = new_entity(e.get("kind", "prop"))
            for k, v in ref_e.items():
                e.setdefault(k, copy.deepcopy(v))
            for k, v in ENTITY_KINDS.get(e["kind"], ("", {}))[1].items():
                e["props"].setdefault(k, copy.deepcopy(v))
    return data


def validate_ships(st):
    """Problems with a "ships" dict (a list of strings)."""
    out, names = [], set()
    designs = st.get("designs") or []
    if designs or st.get("unlocked"):
        from procibattle import shipyard as sy
        for i, d in enumerate(designs):
            name = d.get("name")
            if not name:
                out.append(f"ships: design {i + 1} has no name")
            elif name in names:
                out.append(f"ships: two designs are called {name!r}")
            names.add(name)
            if d.get("class") not in sy.SLOTS or d.get("mode", "standard") not in ("standard", "voxel"):
                out.append(f"ships: design {name!r} needs a ship class and a mode")
        for u in st.get("unlocked") or []:
            if u not in sy.FAMILIES and u not in sy.PARTS:
                out.append(f"ships.unlocked: {u!r} is not a part or a family")
    if st.get("player") and st["player"] not in names:
        out.append(f"ships.player: there is no design called {st['player']!r}")
    if st.get("era") not in SHIP_ERAS:
        out.append(f"ships.era should be one of {SHIP_ERAS}")
    if int(st.get("max_tier", 0) or 0) not in (1, 2, 3):
        out.append("ships.max_tier should be 1, 2 or 3")
    return out


def validate(data):
    """Problems with a game.json dict, as a list of strings (empty: it's fine)."""
    out = []
    if data.get("format") != FORMAT:
        out.append(f"format should be {FORMAT!r}")
    if data.get("mode") not in MODES:
        out.append(f"mode should be one of {MODES}")
    if not data.get("levels"):
        out.append("a game needs at least one level")
    if data.get("mode") == "rpg2d":
        out += validate_rpg2d(data.get("rpg2d") or {})
    if data.get("mode") == "space":
        out += validate_space(data.get("space") or {})
    if data.get("mode") in STAGED:
        out += globals()[f"validate_{data['mode']}"](data.get(data["mode"]) or {})
    out += awards.problems(data.get("awards") or [])
    if data.get("ships"):
        out += validate_ships(data["ships"])
    look = data.get("look") or {}
    if look.get("style", "standard") not in LOOK_STYLES:
        out.append(f"look.style should be one of {LOOK_STYLES}")
    pixels = LOOK_COSMOS if data.get("mode") == "cosmos" else LOOK_PIXELS
    if look.get("pixels", 128) not in pixels:
        out.append(f"look.pixels should be one of {pixels}")
    if look.get("blocky", 0) not in (0, 1, 2, 3, 4):
        out.append("look.blocky should be 0 to 4")
    names = set()
    for i, lv in enumerate(data.get("levels", [])):
        gen = lv.get("generator", {})
        if not gen.get("asset") or "/" not in gen["asset"]:
            out.append(f"level {i + 1}: generator.asset should be a kit/asset id")
        if lv.get("goal") not in GOALS:
            out.append(f"level {i + 1}: goal should be one of {GOALS}")
        if lv.get("name") in names:
            out.append(f"level {i + 1}: two levels are called {lv.get('name')!r}")
        names.add(lv.get("name"))
        ids = set()
        for e in lv.get("entities", []):
            if e.get("kind") not in ENTITY_KINDS:
                out.append(f"level {i + 1}: entity {e.get('id')!r} has an unknown kind {e.get('kind')!r}")
            if e.get("id") in ids:
                out.append(f"level {i + 1}: two entities have the id {e.get('id')!r}")
            ids.add(e.get("id"))
            if len(e.get("pos", [])) != 3:
                out.append(f"level {i + 1}: entity {e.get('id')!r} needs pos [x, y, z]")
            if e.get("script") and ":" not in e["script"]:
                out.append(f"level {i + 1}: entity {e.get('id')!r}: script should be 'file.py:ClassName'")
    return out


def load(folder):
    """The project in folder (its game.json)."""
    path = folder if folder.endswith(".json") else os.path.join(folder, "game.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    problems = validate(fill_defaults(data))
    if problems:
        raise ValueError(f"{path}: " + "; ".join(problems))
    p = Project(data, os.path.dirname(os.path.abspath(path)))
    p.model_errors = load_models(p.folder)
    return p


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "game"


def new(folder, preset=None, title=None):
    """A new project in folder (made, with game.json and scripts/), empty or from a preset (see presets)."""
    from andopy_gui.maker import presets
    if preset:
        p = presets.make(preset)
    else:
        p = Project(default_data(title=title or "My game"))
    if title:
        p.data["title"] = title
    p.folder = os.path.abspath(folder)
    os.makedirs(p.path("scripts"), exist_ok=True)
    for name, text in (presets.scripts(preset) if preset else {}).items():
        with open(p.path("scripts", name), "w", encoding="utf-8") as f:
            f.write(text)
    p.save()
    return p
