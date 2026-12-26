"""Willowmere Waters: fishing in five waters made from a seed (procibattle's fishing module for the water, the fish and
the fight; its fishing, coast and other kits for the art). What's on the screen, and the controls, are
andopy_gui.maker.bank_view, which the Game Maker's fishing games share.

Hold to draw the rod back, let go to cast. Bait hangs under a float at the depth you set: when it only bobs, wait;
when it goes under, strike. Spinners, spoons and plugs are wound in, each at its own pace; poppers are twitched and
flies left to drift. On the line, wind while the fish rests, let it take line when it runs, and lean the rod against
the way it's going. Sell what you catch or put it back: coins buy tackle, and a good name opens new waters, from the
Millpond to the end of Gannet Pier. There's a journal to fill, people who want fish for supper, matches against the
clock, and one great fish in every water, about only at its own hours.

Touch: drag to look about and to lean the rod; CAST is held to cast and to wind; STRIKE; TACKLE, MOVE and the depth
of the float have buttons of their own.
Keys and mouse: the mouse looks and leans; hold the left button or Space to cast and to wind, the right button or E
strikes, the wheel or W and S set the float's depth, Q is the tackle box, 1 to 3 move, R winds straight in, Escape
opens the bag. A gamepad: the left stick looks and leans, A casts and winds, X strikes, LB and RB set the depth, Y is
the tackle box, B winds straight in, the pad's left and right move.
"""
import random

from andopy_gui import awards, controls, gl, imgui, procgen, saves, scene
from andopy_gui.maker import bank_view as V
from procibattle import fishing as F

BADGES = awards.Awards("willowmere_waters", [
    awards.Award("first", "Wet Line", "Catch a fish", icon="fish"),
    awards.Award("kinds", "Every Page", "Catch all fourteen kinds", icon="book", goal=len(F.SPECIES)),
    awards.Award("stars", "A Good Fish", "Catch one of three stars", icon="favourite"),
    awards.Award("legends", "Tall Stories", "Catch the great fish of every water", icon="trophy", goal=len(F.LEGENDS)),
    awards.Award("back", "Kind Hands", "Put twenty fish back", icon="like", goal=20),
    awards.Award("asked", "As Promised", "Bring people what they asked for ten times", icon="quest", goal=10),
    awards.Award("match", "Off the Scales", "Win a match", icon="gold"),
    awards.Award("top", "Off the Top", "Catch a bass on a popper", icon="up"),
    awards.Award("night", "Whiskers", "Catch a catfish at night", icon="torch"),
    awards.Award("sea", "Deep Water", "Land a swordfish", icon="harbour"),
    awards.Award("waters", "A Good Name", "Open all five waters", icon="map")])

view = gl.window("Willowmere Waters")
ui = imgui.Renderer(view)
ctl = controls.Controls(view)
ctl.pads.bind(V.PADS)


class Game(V.BankView):
    def __init__(self):
        super().__init__(view, ctl)
        self.state = "title"            # title, loading, play, bag, tackle, card, result
        self.slot = saves.Slot("willowmere_waters")
        self.loader = None

    def begin(self, career, kind=None, stand=0):
        self.career = career
        self.visit(kind or career.waters[0], stand)

    # -- what the water says to its game

    def visit(self, kind, stand=0):
        self.loader = procgen.Loader(self.lay_out(self.career, kind, stand), F.WATERS[kind]["title"])
        self.state = "loading"

    def did(self, what, n=None):
        if what in ("asked", "back"):
            BADGES.add(what)
        elif n is None:
            BADGES.unlock(what)
        else:
            BADGES.collect(what, n)

    def save(self):
        c = self.career
        if self.trip is not None:
            c.hour = self.trip.hour
        self.slot.write(dict(career=c.to_dict(), kind=self.kind, stand=self.stand),
                        f"day {c.day}, {len(c.records)} of {len(F.SPECIES)} kinds")

    def leaving(self):
        imgui.text_wrapped("The game is saved after every fish and every purchase.")
        if imgui.button("Quit to the title", (-1, 40)):
            self.save()
            self.match = None
            self.stop_sounds()
            self.state = "title"

    # -- each frame

    def title(self, f):
        self.window(f, "Willowmere Waters")
        imgui.text_wrapped("Five waters, fourteen kinds of fish, and your uncle's old willow rod.")
        pick = saves.menu(self.slot, "Go fishing")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.begin(F.Career.from_dict(d["career"]), d["kind"], d["stand"])
        elif pick == "new":
            self.begin(F.Career(random.randrange(1, 10000)))
        self.options()
        BADGES.menu()
        imgui.end()

    def draw(self, f):
        dt = min(f.dt, 0.05)
        ctl.update(playing=self.state == "play")
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.04, 0.10, 0.12, 1))
                ctl.end_frame()
                return
            self.arrive()
            self.save()
        was = self.state
        if was == "play":
            if "escape" in ctl.tapped:
                self.open()
            else:
                self.play(f, dt)
        out = self.state in ("play", "bag", "tackle", "card", "result")
        if out:
            self.tick(dt)
            self.fx.step(dt)
            self.draw_world(f, dt)
        else:
            scene.clear((0.04, 0.10, 0.12, 1))
        ui.new_frame(f)
        if out and self.state in ("play", "card"):
            self.hud(f)
        if out:
            self.curtain(f)
        if was == self.state:                                       # (a key opens or shuts one menu)
            if was == "title":
                self.title(f)
            elif out:
                self.windows(f)
        ui.render()
        ctl.end_frame()


game = Game()
gl.run(view, game.draw)
