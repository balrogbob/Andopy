"""Pennywort Waters: seven outings with a rod and a great-uncle, made with the Game Maker's Fishing mode. A first pond,
a very old koi called the Duchess, a brook with everything in it, the match at the fete, a hole in the ice, supper for
the abbey, and a rod to save up for. Up to three stars an outing, by how many minutes it took (or your place in the match),
and each opens the next.

The controls are Willowmere Waters' (willowmere_waters.py): drag to look about; hold CAST to draw the rod back and let
go to cast, and hold it to wind; STRIKE when it bites; + and - for how deep the bait hangs; TACKLE, MOVE and BAG. Keys:
Space casts and winds, E strikes, W and S are the depth, Q the tackle box, R winds straight in, 1 to 3 move, P is the
bag and Esc the menu. A gamepad works too. Your stars and the outing you're on are saved.

The game is a maker project: it is saved to games/pennywort_waters in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: the waters and what lives in them, the tackle, what each outing is for,
and its script. The rules are andopy_gui.maker.fishing, over procibattle's fishing, and the runtime is
andopy_gui.maker.fishing_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import fishing_play, project

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "pennywort_waters")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="pennywort")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = fishing_play.Outings(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in the middle of an outing
