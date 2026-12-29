"""Andopy's game maker: games made of generated levels, things placed in them, and Python scripts, played
in first person, third person or as a commander, as 2D role-playing games (top-down or isometric), as
space games (a ship flown between star systems), or as tower defence, racing, platform, table, titan and
planes-and-boats games, on a phone or a PC.

    from andopy_gui import maker
    maker.edit("games/crawler", preset="crypt")     # the editor (makes the project from a preset if it's new)
    maker.play("games/crawler")                     # plays a project

A project is a folder: game.json (see maker.project) and scripts/. Scripts give things behaviour by
subclassing the built-in kinds:

    from andopy_gui import maker

    class Shrine(maker.Prop):
        def use(self, by):
            self.game.give(heal=50)
            self.say("You feel better.")

and set an entity's script to "shrine.py:Shrine". Modules: project (the format, load/save), presets (the ready-made
games), world (levels from procibattle's generators), entities (the behaviours), activities (mining, farming, husbandry
and crafting), factory (belts, machines and building), ships (ship designs, shipyards and blueprints), modes (controls
and cameras), runtime (the game), rpg2d (2D role-playing games), space, space_play and space_edit (space games: the
format, the game and the editor's designer), stages and stages_edit (what games in stages share), tower, racing,
platformer, table, voyage, tactics, farm, dive, fishing, railway, stealth, strategy, cosmos, climb and backrooms (the
rules of the tower defence, racing, platform, card and board, planes-and-boats, tactics, farming, submarine, fishing,
railway, stealth and strategy games, space simulations, climbs and backrooms, each with its game in _play and its
designer in _edit; tactics_view draws a battle, farm_view a farm, sea_view the bottom of the sea, bank_view a water and
the rod in your hands, cab_view a railway, night_view a building at night, war_view and war_match a strategy battle,
cosmos_game a galaxy to live in, crag_view a cliff, backrooms_view rooms without end), titan (a titan's fight, with
titan_view, titan_war, titan_edit, and titan_play for its decks), editor (the editor), export (a standalone game, and
levels for engines).
"""

from andopy_gui.maker.project import Project, load, new

_KINDS = ("Animal", "Base", "Behaviour", "BeltRun", "Cart", "Chest", "Enemy", "Exit", "Herb", "Light", "Machine",
          "Npc", "Pickup", "Plot", "Prop", "RailRun", "Rock", "Shipyard", "Start", "Station", "Unit")


def __getattr__(name):
    # the behaviours load GL: only when they're asked for (the project format and presets don't need it)
    if name in _KINDS:
        from andopy_gui.maker import entities
        return getattr(entities, name)
    raise AttributeError(f"module 'andopy_gui.maker' has no attribute {name!r}")

__all__ = list(_KINDS) + ["Project", "load", "new", "play", "edit"]


def play(folder_or_project, title=None):
    """Plays a project in a window of its own until it closes."""
    from andopy_gui.maker import runtime
    runtime.play(folder_or_project, title)


def edit(folder=None, preset=None):
    """Opens the editor on a project folder (made from preset, or empty, if it has no game.json yet); with
    neither, a screen to pick one of your games or start one comes first."""
    from andopy_gui.maker import editor
    editor.run(folder, preset)
