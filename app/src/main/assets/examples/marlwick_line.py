"""The Marlwick Line: seven runs with a train to drive, made with the Game Maker's Railway mode. The first stopping
train of the day, the milk to fetch from the dairy, a yard to put in order, a wet day with no fireman, the boat train,
coal down from the snow, and the last train home. Up to three stars a run for how well it's driven, and each opens the
next. There's a cat.

The controls are Tansy Vale Railway's (tansy_vale_railway.py): the lever is up for power, down for the brake and in the
middle to coast; DOORS, WHISTLE, the reverser, POINTS, LEAVE, COAL and VIEW, and >> held to pass the time. Keys: W and S
move the lever, X puts it in the middle, E is the doors, Space the whistle, R the reverser, T the points, U uncouples
(comma and full stop choose how many), F shovels coal, C changes the view, P is the run's own menu, where the inspector
can be asked to drive, and Esc the game's. A gamepad works too. Your stars and the run you're on are saved.

The game is a maker project: it is saved to games/marlwick_line in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: the lines and their stations and works, the engines, the timetables,
the weather, and its script. The rules are andopy_gui.maker.railway, over procibattle's railroad, and the runtime is
andopy_gui.maker.railway_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import project, railway_play

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "marlwick_line")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="marlwick")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = railway_play.Runs(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in the middle of a run
