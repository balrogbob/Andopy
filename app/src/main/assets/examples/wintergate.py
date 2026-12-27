"""Wintergate: six battles for a mining town in the ice, made with the Game Maker's Strategy mode. Something has come up
through the ice; the town has a barracks, a good many navvies and one crawler. Raze a nest, see the crawler up the ice
road, last out a very long night, gather faster than the neighbours, put out three humming machines, and fight for the
town's own gate, alone or with a friend. Up to three stars a battle: for winning, for being quick, and for losing few.
Each opens the next.

The controls are Skarnfall's (skarnfall.py). Touch: tap to choose, tap again to send; drag moves the field, a pinch
zooms, and the box button (or a finger rested, then dragged) chooses many. Mouse: the left button chooses, the right one
orders. P is the battle's menu and Esc the game's. A gamepad works too. Your stars and the battle you're in are saved.

The game is a maker project: it is saved to games/wintergate in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: the ground, drawn by hand or made from a number, who fights and what
with, what's to be done, what happens on the way, what a unit costs and can do, and its script. The rules are
andopy_gui.maker.strategy, over procibattle's warfront, and the runtime is andopy_gui.maker.strategy_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import project, strategy_play

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "wintergate")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="wintergate")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = strategy_play.Battles(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in the middle of a battle
