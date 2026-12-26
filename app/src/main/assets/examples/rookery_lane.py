"""Rookery Lane: five farms along the same lane, made with the Game Maker's Farming mode. Hay to make while the sun
shines, ripe corn to get in before it sheds, a herd to build up, promises to keep, and a farm from almost nothing, with
the rest of the lane to buy field by field. Up to three stars a farm, by how many days it took, and each opens the next.

The controls are Bramblecombe Farm's (bramblecombe_farm.py): the left side steers; GO and BACK drive; WORK lowers and
lifts what's behind; HITCH, HAND (hire somebody), SEED, NEXT (machine), VIEW and FARM. Keys: W and S drive, A and D
steer, Space works, F hitches, H is a hand, Q changes the seed, Tab is the next machine, V the view, T hurries the day
along, M the farm's pages and Esc the menu. A gamepad works too. Your stars and the farm you're on are saved.

The game is a maker project: it is saved to games/rookery_lane in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: the fields along the lane, the machines in the yard, the crops, the
seasons, what each farm is for, and its script. The rules are andopy_gui.maker.farm, over procibattle's farmland, and
the runtime is andopy_gui.maker.farm_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import farm_play, project

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "rookery_lane")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="rookery")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = farm_play.Farms(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in the middle of a day
