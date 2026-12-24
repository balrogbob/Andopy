"""The Kettleford Watch: six turn-based battles for a village watch, made with the Game Maker's Tactics mode. A ford
laid out by hand, a rescue in the woods, a mill to hold until help comes, siege engines in the snow, a crypt to take,
and the Toll-King in his own hall. Up to three stars a battle, and each opens the next. Between battles the band learns,
rests, buys and hires.

Tap one of yours, then a blue cell to walk there, or a foe to go for them. Tap a skill to see where it reaches, a
target to see what it would do, and tap again to do it. High ground helps, brush burns, and anybody can be shoved in the
river. Drag to look about, pinch to come closer. With a mouse: point and click, the right button lets go. Keys: 1 to 7
are the skills, Space does it, Tab is the next of yours, U takes a walk back, R ends the turn, Esc opens the menu. A
gamepad works too. The band, your stars and the battle you're in are saved.

The game is a maker project: it is saved to games/kettleford_watch in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: the battlefields, the foes, the heroes, what's said, and its script.
The rules are andopy_gui.maker.tactics, and the runtime is andopy_gui.maker.tactics_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import project, tactics_play

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "kettleford_watch")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="kettleford")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = tactics_play.Skirmishes(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in the middle of a battle
