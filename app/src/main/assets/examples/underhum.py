"""Underhum: rooms that have no end, seen from the eyes, made in the Game Maker's Backrooms mode. Six levels, one under
another: yellow rooms that hum, a wet garage whose lamps go out, hot tunnels full of pipes, brick corridors with bars
across them, an office nobody's worked in for years, and a hotel that's all corridor. Find the way on from each, and
out of the last. There are other places too, that have no number, if you're lucky.

Nothing in there stays as it was. Walk far enough, wait long enough, and what's behind you is another place: it shifts
every few hours by the clock, whether you're playing or not. A reality anchor, if you find one, holds the rooms round it
still, and that's a base to come back to.

W A S D walk, the mouse looks, Shift runs and C crouches (thumbs on a touch screen, or a gamepad). E uses what's before
you: hold it to turn a wheel. F is the torch, R new batteries, H a drink, Q throws what's in your hand, G sets an anchor
down. Something lives on every level, and it hears you sooner than it sees you: walk softly, hide in a locker, throw
something the other way. Your nerves go in the dark and mend in the light.

In a VR headset ("andopy run --vr underhum.py", or ANDOPY_VR=1) it's all done by hand: open doors by their handles, turn
the wheels, pull the levers, climb the ladder, throw with your arm, take the torch from your left hip, and swim. A jumps.

Run it with ANDOPY_START=funrooms, or call main(start="funrooms"), to come in by the playrooms ("poolrooms": by those).

The game is a maker project: it is saved to games/underhum in your workspace the first time, so the Game Maker
(game_maker.py) can open it and change anything: which levels and in what order, how far, how dark, who's about and how
well they hear, what the notes say, how often it shifts, and its script. The rules are andopy_gui.maker.backrooms, over
procibattle's backrooms, and the runtime is andopy_gui.maker.backrooms_play.
"""
import os

from andopy_gui import gl, imgui
from andopy_gui.maker import backrooms_play, project

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "games", "underhum")
game = None


def main(start=None):
    """Plays it. start="funrooms" (ANDOPY_START says it too): you step in by the playrooms, and on with a saved game, if
    there's one."""
    global game
    if os.path.exists(os.path.join(FOLDER, "game.json")):
        game_project = project.load(FOLDER)
    else:
        game_project = project.new(FOLDER, preset="underhum")
    view = gl.window(game_project.title)
    ui = imgui.Renderer(view)
    game = backrooms_play.Wanders(game_project, view, ui).arrive(start)
    try:
        gl.run(view, game.frame)
    finally:
        game.save()                            # the window closed in the middle of a wander: it's all there next time


if __name__ == "__main__":
    main()
