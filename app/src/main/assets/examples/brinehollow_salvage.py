"""Brinehollow Salvage: a small round submarine of your own, eleven wrecks, four bases to dock at and walk about in, and
something singing in the trench (procibattle's fathoms module for the sea, the boats, the salvage, the jobs and the
story; its underwater, coast, cockpit and people kits for the art). What's on the screen, and the controls, are
andopy_gui.maker.sea_view, which the Game Maker's submarine games share.

Go down, ping the sonar and follow the echoes. Hold small things with the arms, send heavy ones up on a lift bag, and
sell what you've found where it's wanted. Buy plating to go deeper and lamps to see there. Tie up at a base and you can
get out: walk round, talk to people, take work, look out of the windows. The line at the top says what's most worth
doing next, and a marker shows where.

Touch: the left side drives and steers; UP and DOWN; hold ARMS to work; PING, PHOTO, LAMPS, VIEW, AUTO (take me there),
DOCK, and the menu. Drag to look round. Inside, the left side walks and USE talks and opens.
Keys and mouse: W and S drive, A and D steer, Space goes up and C or Shift goes down. Hold E or the left button for the
arms, Q or the right button pings, X takes a photograph, L is the lamps, V the view, T takes you to the marker by
itself, B blows the tanks to go straight up, F docks. Inside, W A S D walk and E or F talks. Escape or M is the menu.
A gamepad: the left stick drives and steers (and walks), RT goes up and LT down, A is the arms (and talks), X docks,
Y a photograph, RB pings, LB the view, B the lamps, the pad's up takes you there and its down blows the tanks, Start is
the menu.
"""
import random

from andopy_gui import awards, controls, gl, imgui, procgen, saves, scene
from andopy_gui.maker import sea_view as V
from procibattle import fathoms as F

BADGES = awards.Awards("brinehollow_salvage", [
    awards.Award("first", "Finders Keepers", "Bring something up from a wreck", icon="chest"),
    awards.Award("lifted", "Heavy Lifting", "Send ten things up on lift bags", icon="up", goal=10),
    awards.Award("torch", "Safe Cracker", "Open a strongbox with the torch", icon="torch"),
    awards.Award("clean", "Picked Clean", "Take everything there is from a wreck", icon="trophy"),
    awards.Award("jobs", "Odd Jobs", "Do ten jobs for the bases", icon="quest", goal=10),
    awards.Award("boats", "A Boat for Every Day", "Own all four submarines", icon="harbour", goal=len(F.BOATS)),
    awards.Award("guide", "The Guide to the Deep", "Photograph every animal", icon="fish",
                 goal=sum(S.groups > 0 for S in F.SPECIES.values())),
    awards.Award("deep", "Under Pressure", "Go four hundred metres down", icon="down", goal=400),
    awards.Award("dark", "Lights Out", "Make the big octopus let go", icon="luck"),
    awards.Award("rich", "Sunken Treasure", "Earn ten thousand coins", icon="gold", goal=10000),
    awards.Award("heron", "Seven Canisters", "Find all that the Heron left", icon="scroll", goal=7),
    awards.Award("lady", "She Sang Back", "Meet the Grey Lady", icon="favourite", secret=True)])

view = gl.window("Brinehollow Salvage")
ui = imgui.Renderer(view)
ctl = controls.Controls(view)
ctl.pads.bind(V.PADS)


class Game(V.SeaView):
    def __init__(self):
        super().__init__(view, ctl)
        self.state = "title"            # title, loading, play, menu, read
        self.slot = saves.Slot("brinehollow_salvage")
        self.loader = None

    def begin(self, sea):
        self.loader = procgen.Loader(self.lay_out(sea), "Brinehollow Salvage")
        self.state = "loading"

    # -- what the sea says to its game

    def did(self, what, n=None):
        if n is None:
            BADGES.unlock(what)
        else:
            BADGES.best(what, n)

    def save(self):
        sea, self.saved = self.sea, 0.0
        where = F.BASES[sea.at].title if sea.at else f"{sea.depth:.0f} m down"
        self.slot.write(sea.to_dict(), f"Day {sea.day}, {where}, {V.money(sea.coins)} coins")

    def leaving(self):
        imgui.text_wrapped("The game is saved at every dock, and each minute at sea.")
        if imgui.button("Quit to the title", (-1, 40)):
            self.save()
            self.stop_sounds()
            self.state = "title"

    # -- each frame

    def title(self, f):
        self.window(f, "Brinehollow Salvage")
        imgui.text_wrapped("A very small submarine, a sea with eleven wrecks in it, and something singing "
                           "at the bottom.")
        pick = saves.menu(self.slot, "Start diving")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.begin(F.Sea.from_dict(d))
        elif pick == "new":
            self.begin(F.Sea(random.randrange(1, 10000)))
        self.options()
        BADGES.menu()
        imgui.end()

    def draw(self, f):
        dt = min(f.dt, 0.05)
        ctl.update(playing=self.state == "play")
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.02, 0.09, 0.12, 1))
                ctl.end_frame()
                return
            self.arrive()
            self.save()
        was = self.state
        if was == "play":
            if "escape" in ctl.tapped:
                self.open()
            else:
                self.play(dt)
        out = self.state in ("play", "menu", "read")
        if out:
            self.tick(dt)
            self.fx.step(dt)
            self.draw_world(f, dt)
        else:
            scene.clear((0.02, 0.09, 0.12, 1))
        ui.new_frame(f)
        if out:
            if self.state == "play":
                self.hud(f)
            self.curtain(f)
        if was == self.state:                                   # (a key opens or shuts one menu)
            {"title": self.title, "menu": self.menu, "read": self.read}.get(self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()


game = Game()
gl.run(view, game.draw)
