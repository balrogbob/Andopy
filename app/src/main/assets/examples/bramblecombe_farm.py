"""Bramblecombe Farm: a farm of your own, from one small field and an old tractor (procibattle's farmland module for
the fields, the machines, the seasons and the market; its farming, town and forest kits for the art). What's
on the screen, and the controls, are andopy_gui.maker.farm_view, which the Game Maker's farming games share.

Plough, harrow and sow in the right season, then cut what you've grown before it sheds, and cart it to the store or
the merchant down the lane. Mow grass, let it dry and bale it. Buy fields and bigger machines, hire a combine for a
day, or put a hand on the job: they work a field up and down, or cart from the harvester, while you do something else.
The line at the top says what's most worth doing next, and a marker shows where.

Touch: the left side steers; GO and BACK drive; WORK lowers and lifts what's behind (and tips a trailer where there's
somewhere to tip it); HITCH, HAND (hire somebody, or take over from them), NEXT (machine), VIEW and FARM. Drag to look
round.
Keys and mouse: W and S or the up and down arrows drive, A and D or left and right steer, Space works, F hitches, H is a
hand, Q changes the seed, Tab is the next machine, V the view, hold T for time to go faster, B the horn, Escape or M
the farm. A gamepad: the left stick steers, RT drives and LT backs, A works, X hitches, Y is a hand, RB the next
machine, LB the view, B the horn, the pad's down changes the seed and its up hurries time along, Start the farm.

With friends, up to four of you work one farm, each on your own phone or PC, on the same Wi-Fi or over the internet
(andopy_gui.net, andopy_gui.maker.farm_together): the host's own farm, or a new one. Friends may come and go while you
farm. There's one purse, everybody drives something of their own, and it's night when all of you want to sleep.
"""
import random

from andopy_gui import awards, controls, friends, gl, imgui, net, procgen, saves, scene
from andopy_gui.maker import farm_together, farm_view as V
from procibattle import farmland as F

BADGES = awards.Awards("bramblecombe_farm", [
    awards.Award("furrow", "First Furrow", "Plough a whole field", icon="down"),
    awards.Award("harvest", "Harvest Home", "Cut a whole field", icon="axe"),
    awards.Award("hay", "Make Hay", "Bale some hay", icon="time"),
    awards.Award("kinds", "Something of Everything", "Sell all five crops", icon="book", goal=5),
    awards.Award("orders", "As Promised", "Bring people what they asked for five times", icon="quest", goal=5),
    awards.Award("fields", "Lord of the Lane", "Own all seven fields", icon="map", goal=len(F.PLOTS)),
    awards.Award("combine", "My Own Combine", "Buy a harvester", icon="gold"),
    awards.Award("herd", "Milk Round", "Keep eight cows", icon="like", goal=8),
    awards.Award("hands", "Many Hands", "Have three people at work at once", icon="party", goal=3),
    awards.Award("tonnes", "Bread for the Valley", "Sell two hundred tonnes", icon="weight", goal=200),
    awards.Award("rich", "In the Black", "Have ten thousand coins", icon="coin", goal=10000),
    awards.Award("years", "Four Seasons", "Farm for a whole year", icon="refresh"),
    awards.Award("together", "Good Neighbours", "See a new day in with friends on the farm", icon="party")])

view = gl.window("Bramblecombe Farm")
ui = imgui.Renderer(view)
ctl = controls.Controls(view)
ctl.pads.bind(V.PADS)


class Game(V.FarmView):
    def __init__(self):
        super().__init__(view, ctl)
        self.state = "title"            # title, lobby, loading, play, menu, night
        self.slot = saves.Slot("bramblecombe_farm")
        self.loader = None
        self.lobby = net.Lobby("bramblecombe/1", "Bramblecombe Farm", 4, self.which_farm, least=1)
        self.said, self.anew, self.sorry = [], False, ""

    @property
    def visiting(self):
        """Whether it's somebody else's farm."""
        return self.lobby.room is not None and not self.lobby.room.hosting

    def begin(self, farm, kinds=()):
        self.kinds = set(kinds)
        self.loader = procgen.Loader(self.lay_out(farm), "Bramblecombe Farm")
        self.state = "loading"

    # -- what the farm says to its game

    def did(self, what, n=None):
        if n is None:
            BADGES.unlock(what)
        else:
            BADGES.best(what, n)

    def happened(self, e):
        if e[0] == "day" and self.shared is not None and len(self.shared.room.people) > 1:
            BADGES.unlock("together")

    def save(self):
        if self.visiting:               # (the farm's kept where it is)
            return
        f = self.farm
        self.slot.write(dict(farm=f.to_dict(), kinds=sorted(self.kinds)), f"{f.date()}, {V.money(f.coins)} coins")

    def leaving(self):
        imgui.text_wrapped("The farm is the host's, and kept on their device." if self.visiting else
                           "The farm is saved every morning, and whenever you buy or sell.")
        if imgui.button("Go home" if self.visiting else "Quit to the title", (-1, 40)):
            self.go_home()

    def go_home(self, sorry=""):
        """Back to the title. sorry: why."""
        self.save()
        if self.shared is not None:
            self.shared.leave()
        self.lobby.leave()
        self.stop_sounds()
        self.state, self.sorry, self.said = "title", sorry, []

    # -- with friends

    def which_farm(self, room):
        """What the lobby's host chooses."""
        if not room.hosting:
            return
        if self.slot.exists():
            for text, new in (("My farm", False), ("A new one", True)):
                if imgui.radio_button(text, self.anew == new):
                    self.anew = new
                imgui.same_line()
            imgui.new_line()
            if self.anew:
                imgui.text_wrapped("(it takes the place of the one you have)")
        imgui.text_disabled("Friends may join later, too.")

    def waiting(self, f):
        """The lobby: a host starts, and a guest waits for the farm to come."""
        got, room = self.lobby.draw(f), self.lobby.room
        if got == "back":
            self.state = "title"
        elif got == "start":
            d = self.slot.read() if self.slot.exists() and not self.anew else None
            if d:
                self.begin(F.Farm.from_dict(d["farm"]), d["kinds"])
            else:
                self.begin(F.Farm(random.randrange(1, 10000)))
        elif room is not None and not room.hosting:
            self.said += room.events()
            farm = farm_together.joining(self, self.said)
            if farm is not None:
                self.begin(farm)

    # -- each frame

    def title(self, f):
        self.window(f, "Bramblecombe Farm")
        imgui.text_wrapped("One small field, a meadow, and your grandad's old tractor. The rest is up to you.")
        pick = saves.menu(self.slot, "Start farming")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.begin(F.Farm.from_dict(d["farm"]), d["kinds"])
        elif pick == "new":
            self.begin(F.Farm(random.randrange(1, 10000)))
        if imgui.button("With friends", (-1, 40)):
            self.state, self.sorry = "lobby", ""
        if self.sorry:
            imgui.text_wrapped(self.sorry)
        self.options()
        BADGES.menu()
        imgui.end()

    def draw(self, f):
        dt = min(f.dt, 0.05)
        ctl.update(playing=self.state == "play")
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.12, 0.14, 0.07, 1))
                ctl.end_frame()
                return
            self.arrive()
            self.save()
            if self.lobby.room is not None:
                self.shared = farm_together.Shared(self, self.lobby.room)
        if self.lobby.room is None and self.state in ("title", "play", "menu") and friends.wanted(
                self.lobby, self.state != "title"):
            if self.state != "title":
                self.go_home()                                      # (which saves the farm)
            self.state, self.sorry = "lobby", ""
        if self.shared is not None:
            said, self.said = self.said + self.shared.room.events(), []
            if not self.shared.listen(said):
                self.go_home(self.shared.over)
        was = self.state
        if was == "play":
            if "escape" in ctl.tapped:
                self.open()
            else:
                self.play(dt)
        self.tick(dt)
        if self.shared is not None:
            self.shared.step(dt)
        out = self.state in ("play", "menu", "night")
        if out:
            self.fx.step(dt)
            self.draw_world(f, dt)
        else:
            scene.clear((0.12, 0.14, 0.07, 1))
        ui.new_frame(f)
        if out:
            if self.state == "play":
                self.hud(f)
            self.curtain(f)
        if was == self.state:                                       # (a key opens or shuts one menu)
            {"title": self.title, "menu": self.menu, "lobby": self.waiting}.get(self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()


game = Game()
gl.run(view, game.draw)
