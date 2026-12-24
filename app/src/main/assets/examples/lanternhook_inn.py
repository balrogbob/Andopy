"""Lanternhook Inn: eight tables of card and board games, made with the Game Maker's Cards and board games mode.
Draughts with Old Tam, a race up the coast road, patience on a rainy afternoon, a board game with leaping rabbits,
king's table, and three duels with a deck of cards of your own: win one and its prizes go in your collection, to be
chosen from before the next. Up to three stars a table, and each opens the next.

On a phone: tap a piece and then where it goes, or drag it there; drag cards, or tap one to send it where it fits; in
a duel drag a card on to the table (or on to what it's aimed at) and a creature on to what it attacks, and hold a card
to read it. Keys: Space throws the dice, turns a card or ends the turn; U takes a move back, H gives a hint, Esc opens
the menu. A gamepad moves a pointer. Your stars, your deck and the table you're at are saved.

The game is a maker project: it is saved to games/lanternhook_inn in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: paint the boards, invent pieces, lay out the track, make new cards,
write scripts. The rules are andopy_gui.maker.table (over procibattle's tablegames, patience and cardduel), and the
runtime is andopy_gui.maker.table_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import project, table_play

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "lanternhook_inn")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="lanternhook")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = table_play.Tables(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in the middle of a game
