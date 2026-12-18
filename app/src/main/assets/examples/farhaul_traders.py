"""Farhaul Traders: a space trading game made with the Game Maker's Space mode, with trade on. Three star
systems, six inhabited worlds and four outposts in the asteroid belts, each with a market and a board of
missions. You start in the Wren, a courier: two forward guns, light shields and a good hold.

Buy goods where they're made and sell them where they're wanted (an agricultural world's food at the mines,
an industrial world's machinery at the farms). Take on missions: sealed cargo, rush parcels, supply runs,
bounties on named pirates. Industrial worlds sell the Brawler, a battleboat with heavy shields, two
auto-targeting turrets and four guns. Or turn pirate: destroy traders, scoop up their cargo and sell it at
the Black Lantern, the hideout in Frofrast's belt. The police remember, and the pirates will too.
Shields are unseen ovals round each ship that light up in a blue hex grid where the shots land.
Rich enough, buy the Hearthbarge, a superfreighter: a mobile base with eight turrets, the strongest shields,
a 3000-tonne hold, a bay your ships land in and a drone launcher (eight drones, four out at once). It can't
put in at stations or worlds: dock your small ship with it (F), take its helm, swap ships, move cargo
between the holds, or walk its decks. Make 150000 credits to win.

Keys: W/S throttle, A/D turn, Space fire, F dock, land or jump, Shift cruise, Tab next ship, M the galaxy map;
with the superfreighter, G launches a drone, H calls them home, B (at its helm) opens its bay.
On a phone: the stick flies, FIRE shoots, USE docks or jumps, CRUISE speeds you up when no foe is near,
DRONES launches a drone (or recalls them when none can go).

The game is a maker project: it is saved to games/farhaul_traders in your workspace the first time, so the
Game Maker (game_maker.py) can open it and change anything: the worlds and their economies, the ships, the
scripts. The runtime is andopy_gui.maker.space_play, with andopy_gui.maker.space_trade and
andopy_gui.maker.space_carrier.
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
