"""Tamarisk Mail: six trips by boat and by air among the Tamarisk isles, made with the Game Maker's Planes and boats
mode. A buoy course in a rigid inflatable, the morning post by floatplane, a dinghy race, a rescue by helicopter in
rough weather, deliveries from strip to strip at dusk, and an air race through the rings. Up to three stars a trip, and
each opens the next.

On a phone: the left thumb is the stick or the wheel (up lifts a plane's nose, or tips a helicopter forward), UP and
DOWN the throttle or a helicopter's lift, and the small arrows the pedals. AUTO steers for the next place, VIEW changes
the view, the last of them from the craft's own seat. Keys: the arrows are the stick, W and S the throttle, A and D the
pedals, T the autopilot, V the view, P pauses, Esc opens the menu. A gamepad works too. Your stars and the trip you're
on are saved.

The game is a maker project: it is saved to games/tamarisk_mail in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: the craft, the islands, the gates, the sea and the wind, and its
script. The rules are andopy_gui.maker.voyage, and the runtime is andopy_gui.maker.voyage_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import project, voyage_play

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "tamarisk_mail")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="tamarisk")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = voyage_play.Voyages(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in the middle of a trip
