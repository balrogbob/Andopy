"""Hollowstar Run: a space game made with the Game Maker's Space mode. Fly the Tern between eight star
systems joined by jump gates. Shoot asteroids for ore and sell it at mining stations, fight raiders for
credits and blueprints, and dock at a shipyard to refit your ship or buy a better one. The raiders get
bolder the further you jump from home; their flagship waits in the furthest system. Every ship's shield is
an unseen oval round it until a shot lands: then a hex grid of blue light ripples out from the hit.

Keys: W/S throttle, A/D turn, Space fire, F dock or jump, Shift cruise, Tab next target, M the galaxy map.
On a phone: the stick flies, FIRE shoots, USE docks or jumps, CRUISE speeds you up when no raider is near.

The game is a maker project: it is saved to games/hollowstar_run in your workspace the first time, so the
Game Maker (game_maker.py) can open it and change anything: the galaxy, the pirates, the ships, the scripts.
The runtime is andopy_gui.maker.space_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import project, space_play

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "hollowstar_run")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="hollowstar")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = space_play.Flight(game_project, view, ui)
gl.run(view, game.frame)
