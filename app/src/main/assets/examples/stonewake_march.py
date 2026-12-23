"""Stonewake March: five missions at the controls of a titan, a walking machine as tall as a hill, made with the Game
Maker's Titans mode. Walk the bounds, stand guard over a power station, stamp on bunkers in a canyon, hold a winter
road, and meet the enemy's own titan in the mountains. Up to three stars a mission, and each opens the next.

On a phone: the left thumb walks and turns; FIRE, MISSILES and STOMP are on the right, VIEW looks out from the bridge.
Keys: W/S walk, A/D turn, Space fires, M sends missiles, X stamps, V changes the view, Q and E look aside from the
bridge, P pauses, Esc opens the menu. The first mission starts aboard: walk about, talk to the crew, and take the
command chair (F). A gamepad works too. The guns heat up, so give them a rest. Your stars and the mission you're on
are saved.

The game is a maker project: it is saved to games/stonewake_march in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: the ground, the goal, what comes in each wave, which titan you drive,
and its script. The rules are andopy_gui.maker.titan, and the runtime is andopy_gui.maker.titan_war.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import project, titan_war

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "stonewake_march")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="stonewake")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = titan_war.TitanWar(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in the middle of a fight
