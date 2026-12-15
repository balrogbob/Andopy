"""Ready-made games to start from, one for each play mode, after the three example games:

    crypt      Crypt Crawler (first person): three generated levels down through a crypt, a cave and a tomb,
               with foes, loot, keys and locked chests placed by procibattle.encounters, and a healing shrine
               written as a script.
    village    Village Quest (third person): a generated medieval valley with a captain, a merchant and
               villagers, wolves in the hills, and an old crypt the captain's quest opens (scripts).
    skirmish   Skirmish (commander): a generated bunker arena; your base trains soldiers and tanks, the enemy
               base sends waves; destroy it to win.

    p = presets.make("village")          # a Project (not saved)
    presets.scripts("village")           # {file name: Python source} for its scripts folder
"""

from andopy_gui.maker import project as proj

NAMES = {"crypt": "Crypt Crawler", "village": "Village Quest", "skirmish": "Skirmish"}
ABOUT = {
    "crypt": "First person: down through a crypt, a cave and a tomb. Foes, loot and keys are placed for you.",
    "village": "Third person: a valley village, a captain's quest, wolves in the hills and a crypt below.",
    "skirmish": "Commander: train soldiers and tanks, and destroy the enemy base in a generated bunker.",
}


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
    one = proj.new_level("The crypt", "dungeon/dungeon", "crypt", 3, {"size": 22})
    one["encounters"].update(level=1, density=0.5)
    _e(one, "prop", (1.5, 0, 1.5), "start", "crypt.py:Shrine", name="Shrine",
       model={"asset": "dungeon/prop", "variant": "altar", "seed": 0})
    _e(one, "light", (1.5, 1.5, 1.5), "start", name="Shrine light", model=None,
       props={"color": [0.6, 0.7, 1.4], "range": 6.0})
    two = proj.new_level("The flooded cave", "dungeon/dungeon", "cave", 4, {"size": 26})
    two["encounters"].update(level=2, density=0.6)
    three = proj.new_level("The sunken tomb", "tomb/tomb", "sunken", 2)
    three["encounters"].update(level=3, density=0.6)
    three["goal"] = "objectives"
    d["levels"] = [one, two, three]
    d["scripts"] = ["scripts/crypt.py"]
    return d


def village():
    d = proj.default_data("third_person", NAMES["village"])
    d["about"] = ABOUT["village"]
    d["player"]["model"] = {"asset": "characters/fantasy", "variant": "knight", "seed": 1}
    d["player"]["attack"].update(kind="melee", damage=14, rate=0.8, range=1.9)
    d["player"]["viewmodel"] = None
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
            self.talk("That's the pack done. Here's 50 gold. Now, the old crypt: something stirs down there. "
                      "The steps are just off the square.")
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
    game.say("Thornvale. Talk to the captain (USE / F).")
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
}


def make(name):
    """A Project from a preset (not saved: project.new(folder, preset=name) saves one)."""
    if name not in NAMES:
        raise ValueError(f"unknown preset {name!r}: use one of {sorted(NAMES)}")
    return proj.Project({"crypt": crypt, "village": village, "skirmish": skirmish}[name]())


def scripts(name):
    return dict(SCRIPTS.get(name, {}))
