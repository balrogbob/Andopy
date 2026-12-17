"""Farhaul Traders: a space trading game made with the Game Maker's Space mode, with trade on. Three star
systems, six inhabited worlds and four outposts in the asteroid belts, each with a market and a board of
missions. You start in the Wren, a courier: two forward guns, light shields and a good hold.

Buy goods where they're made and sell them where they're wanted (an agricultural world's food at the mines,
an industrial world's machinery at the farms). Take on missions: sealed cargo, rush parcels, supply runs,
bounties on named pirates. Industrial worlds sell the Brawler, a battleboat with heavy shields, two
auto-targeting turrets and four guns. Or turn pirate: destroy traders, scoop up their cargo and sell it at
the Black Lantern, the hideout in Frofrast's belt. The police remember, and the pirates will too.
Make 60000 credits to win.

Keys: W/S throttle, A/D turn, Space fire, F dock, land or jump, Shift cruise, Tab next ship, M the galaxy map.
On a phone: the stick flies, FIRE shoots, USE docks or jumps, CRUISE speeds you up when no foe is near.

The game is a maker project: it is saved to games/farhaul_traders in your workspace the first time, so the
Game Maker (game_maker.py) can open it and change anything: the worlds and their economies, the ships, the
scripts. The runtime is andopy_gui.maker.space_play, with andopy_gui.maker.space_trade.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import project, space_play

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "farhaul_traders")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="farhaul")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = space_play.Flight(game_project, view, ui)
gl.run(view, game.frame)
