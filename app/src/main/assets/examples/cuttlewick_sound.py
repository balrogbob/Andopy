"""Cuttlewick Sound: five dives in a small round submarine, made with the Game Maker's Submarine mode. The lost post to
find in three old wrecks, animals to photograph, odd jobs, a brass band's trumpets with an octopus sitting on them, and
a fortune to make. Up to three stars a dive, by how many minutes it took, and each opens the next.

The controls are Brinehollow Salvage's (brinehollow_salvage.py): the left side drives and steers; UP and DOWN; hold ARMS
to work; PING, PHOTO, LAMPS, VIEW, AUTO (take me there), DOCK and MENU. Keys: W, S, A and D drive and steer, Space rises
and C sinks, E is the arms, Q pings, X photographs, L is the lamps, V the view, T goes to the marker, B blows the tanks,
F docks, M is the boat's pages and Esc the menu. A gamepad works too. Your stars and the dive you're on are saved.

The game is a maker project: it is saved to games/cuttlewick_sound in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: where the wrecks and bases lie, what's written down there, the boats
and gear, what each dive is for, and its script. The rules are andopy_gui.maker.dive, over procibattle's fathoms, and
the runtime is andopy_gui.maker.dive_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import dive_play, project

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "cuttlewick_sound")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="cuttlewick")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = dive_play.Dives(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in the middle of a dive
