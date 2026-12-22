"""Starling Gate: a tower defence game made with the Game Maker's Tower defence mode. Creeps pour out of the
portal and follow the path to the Starling Stone; build towers on the pads beside it to stop them. Four maps,
from the meadows to a volcano, each with new towers: arrow, cannon, mage, frost, tesla, mortar, laser and
missile, at three levels, with spikes to lay on the path and gold mines to dig. Calling the next wave before
it's due pays gold. Up to three stars for each map, by the lives you have left.

On a phone: tap a pad, then a tower (once to see its reach, again to build), or a tower and then a pad; tap a
tower to upgrade it, sell it or say whom to aim at; drag to look round, pinch to zoom. Keys: 1 to 0 choose a
tower, click builds, U upgrades, X sells, Space calls the next wave, F changes the speed, P pauses, W/A/S/D and
the wheel look round. Your stars, and the battle you're in, are saved.

The game is a maker project: it is saved to games/starling_gate in your workspace the first time, so the Game
Maker (game_maker.py) can open it and change anything: draw the paths, set the waves, write scripts. The rules
are andopy_gui.maker.tower, and the runtime is andopy_gui.maker.tower_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import project, tower_play

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "starling_gate")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="starling")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = tower_play.Defence(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in mid-battle
