"""Tallow Reach: six voyages in a space simulation made with the Game Maker's Space simulation mode. Somebody has to
light the lamps of three systems; somebody has a plot of bog on a world they never need to leave; there are odd jobs to
be had, a quarrel with some machines who look after a graveyard, a cup to be won, and sixteen systems to do as you like
in. Worlds are as big as worlds, and grow as you come down to them. Up to three stars a voyage, for the minutes it
took. Each opens the next.

The controls are Upon the Endless Sea's (upon_the_endless_sea.py): in flight the mouse steers, W A S D and R C push, N
is the autopilot and F docks; on foot W A S D walks, Space jumps, E uses, the right button cuts and B builds. Tab has
the pages (market, jobs, ships, map, pack), and Esc is the menu. Touch and a gamepad work too. The game is saved as you
go.

The game is a maker project: it is saved to games/tallow_reach in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: the galaxy, laid out by hand or made from a number, the stories step by
step, what the peoples are called, what you begin with, and its script. The rules are andopy_gui.maker.cosmos, over
procibattle's universe, and the runtime is andopy_gui.maker.cosmos_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import cosmos_play, project

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "tallow_reach")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="tallow")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = cosmos_play.Voyages(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in the middle of a voyage
