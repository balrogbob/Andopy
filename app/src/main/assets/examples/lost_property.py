"""Lost Property: seven jobs for the night clerk of a lost property office, made with the Game Maker's Stealth mode. A
darts cup that was only lent, a violin behind one of forty doors, a hymn book in a safe, a tortoise with a dog on his
door, a gallery where nobody may see you, a gentleman to be let out of a lock-up, and the auction rooms that sell what
they find. Up to three stars a job: for getting out, for nobody ever knowing, and for every little thing you find on the
way. Each opens the next.

The controls are Quietfoot & Daughter's (quietfoot_and_daughter.py). Touch: the left thumb walks, USE is held to do what
it says, RUN is held, UPRIGHT goes from creeping to walking, THROW takes aim with what's in hand and NEXT changes it.
Keys: W A S D, Shift runs, C is upright or creeping, F or Space is held to use, G or the right button takes aim, 1 to 6
or Tab choose, Q and E turn the view, P is the job's menu and Esc the game's. A gamepad works too. Your stars and the
night you're on are saved.

The game is a maker project: it is saved to games/lost_property in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: the buildings, who's about and the rounds they go, what's to be
fetched, the satchel, and its script. The rules are andopy_gui.maker.stealth, over procibattle's stealth, and the
runtime is andopy_gui.maker.stealth_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import project, stealth_play

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "lost_property")

if os.path.exists(os.path.join(FOLDER, "game.json")):
    game_project = project.load(FOLDER)
else:
    game_project = project.new(FOLDER, preset="lostproperty")

view = gl.window(game_project.title)
ui = imgui.Renderer(view)
game = stealth_play.Nights(game_project, view, ui)
try:
    gl.run(view, game.frame)
finally:
    game.save()                                # the window closed in the middle of a job
