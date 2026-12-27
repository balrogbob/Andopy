"""A bare space game on andopy_gui.maker.cosmos_game, for its tests: a title page, a save, a short story and nothing
else. (test_games.py runs it as it does the examples.)
"""
import random

from andopy_gui import controls, gl, imgui, procgen, saves, scene
from andopy_gui.maker import cosmos_game
from procibattle import universe

STORY = {
    "starts": {
        "pilot": {"title": "Pilot", "text": "A ship, and a berth."},
        "settler": {"title": "Settler", "text": "A town, and a ship on its pad."}
    }, "voices": {"The Desk": ("woman", 21)}, "stages": [{
        "title": "Rocks", "only": "settler", "who": "The Desk", "goal": ("gather", "ore", 12), "pay": 300,
        "text": "Cut twelve ore near town.", "say": "Begin with the rocks."
    }, {
        "title": "Out of the berth", "only": "pilot", "who": "The Desk", "goal": ("leave", "", 1), "pay": 400,
        "text": "Take the ship out.", "say": "Gently, now."
    }, {
        "title": "Next door", "who": "The Desk", "goal": ("visit", "@near", 1), "pay": 1500,
        "text": "Call at {place}.", "say": "They're expecting you at {place}."
    }, {
        "title": "Company", "who": "The Desk", "goal": ("foes", "", 2), "pay": 4200, "text": "See them off.",
        "say": "Shields up.", "foes": (["fighter", "interceptor"], "Listener", "reavers")
    }], "end": {"title": "That's all", "text": "It goes on without a story.", "who": "The Desk", "money": 1000}
}

view = gl.window("Voyage")
ui = imgui.Renderer(view)
ctl = controls.Controls(view)


class Game(cosmos_game.Voyage):

    def __init__(self):
        super().__init__(view, ctl, STORY)
        self.slot = saves.Slot("space_voyage")
        self.loader, self.start, self.light, self.counts = None, "pilot", False, {}

    def did(self, what, n=None):
        self.counts[what] = self.counts.get(what, 0) + 1

    def save(self):
        if not self.committed:
            self.slot.write(self.to_dict(), f"{self.where()}, {self.u.system.name}")

    def finished(self, by):
        self.slot.clear()

    def farewell(self, f):
        if imgui.button("To the title", (-1, 42)):
            self.stop_sounds()
            self.state = "title"

    def leaving(self):
        if imgui.button("Quit to the title", (-1, 40)):
            self.save()
            self.stop_sounds()
            self.state = "title"

    def begin(self, u, start=None):
        self.pic.detail = self.pic.store.detail = self.pic.view.detail = 0.5 if self.light else 1.0
        self.loader = procgen.Loader(self.lay_out(u, start), "Voyage", budget=0.03)
        self.state = "loading"

    def title(self, f):
        self.window(f, "Voyage", 480)
        for name, s in STORY["starts"].items():
            if imgui.radio_button(s["title"], self.start == name):
                self.start = name
        pick = saves.menu(self.slot, "Set out")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.begin(universe.Universe.from_dict(d))
        elif pick == "new":
            self.begin(universe.Universe(random.randrange(1, 10000)), self.start)
        cosmos_game.options(self)
        imgui.end()

    def draw(self, f):
        dt = min(f.dt, 0.05)
        ctl.update(playing=self.state == "play")
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.02, 0.03, 0.06, 1))
                ctl.end_frame()
                return
            self.arrive()
            self.save()
        was = self.state
        out = was in ("play", "menu", "read", "slain")
        if out:
            self.frame_begin(dt)
            self.draw_world(f)
        else:
            scene.clear((0.02, 0.03, 0.06, 1))
        ui.new_frame(f)
        if out:
            self.hud(f)
        if was == self.state:  # (a key opens or shuts one page)
            {"title": self.title, "menu": self.menu, "read": self.read, "slain": self.end_page}.get(
                self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()


game = Game()
gl.run(view, game.draw)
