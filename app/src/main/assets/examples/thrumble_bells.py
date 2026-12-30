"""Thrumble Bells: seven cliffs to climb with your own hands, made with the Game Maker's Climbing mode. It's the one
game here that needs a VR headset: run it with "andopy run --vr thrumble_bells.py" (or ANDOPY_VR=1). Without one
there's only the cliffs to look at.

Squeeze a grip where there's an edge to close your fingers over, and pull: the hand stays, and it's you that moves. The
chalked holds are the way up, but anything that juts out far enough will do. A small edge tires the hand that holds it,
which buzzes before it slips. Pull yourself up over a ledge and let go, and you're stood on it: a fall takes you back
there and no lower. At the top there's a bell: hit it. Up to three stars a climb: for the bell, for the time, and for
every crystal on the way. Each climb opens the next.

The left stick walks, on a ledge; the right one turns; A pushes off with your legs; Menu is the menu. Your stars and the
climb you're on are saved.

The game is a maker project: it is saved to games/thrumble_bells in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: the rock, the holds, the ledges, what it takes, and its script. The
rules are andopy_gui.maker.climb, over procibattle's crag, and the runtime is andopy_gui.maker.climb_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import climb_play, project

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "thrumble_bells")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="thrumble")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = climb_play.Climbs(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in the middle of a climb
