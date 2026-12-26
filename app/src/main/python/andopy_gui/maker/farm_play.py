"""Plays a farming project (mode "farm"): its farms in turn, each with something to be done in so many days.

    from andopy_gui.maker import farm_play
    game = farm_play.Farms(project, view, ui)
    gl.run(view, game.frame)

W and S (GO and BACK) drive, A and D (the left thumb) steer, Space (WORK) lowers and lifts what's behind, F (HITCH)
takes hold and lets go, H (HAND) hires somebody, Q (SEED) changes the seed, Tab (NEXT) is the next machine, V the view,
T makes time fly, M (FARM) opens the farm's own pages (fields, machines, shop, market, sleep), and Esc the menu. What's
on the screen is maker/farm_view.py, which has the rest, and the rules are maker/farm.py over procibattle's farmland.

Scripts may have these hooks, called with this Farms (game.farm is the farmland.Farm: coins, fields, units, store, day,
season): on_start(game), on_farm(game, spec) as each farm begins, on_day(game, day) every morning (day 1 is the second),
on_season(game, season), on_worked(game, field, job) when a whole field's been "ploughed", "sown", "harvested" and so
on, on_sold(game, what), on_order(game, order) when somebody's got what they asked for, on_farm_won(game, stars),
on_lost(game), on_update(game, dt), on_won(game) once every farm is made, and on_save(game) and on_load(game, data).
game.say(text) puts up a line, game.tell(text) one in the list of news, and game.flags is a dict that's saved.
"""

from andopy_gui import imgui, rumble
from andopy_gui.maker import farm, farm_view, stages
from procibattle import farmland as F

HELLO = ["Morning! New here, are you? Mind the gate.", "So you're the new farmer. Well, the kettle's always on."]


class _Yard(farm_view.FarmView):
    """The farm on the screen, telling its game what goes on."""

    SAYS = dict(farm_view.SAYS, hello=HELLO)

    def __init__(self, game):
        self.game = game
        super().__init__(game.view, game.keys, game._own)

    def talk(self, event, **words):
        if self.game.st["talk"]:
            super().talk(event, **words)

    def save(self):
        self.game.save()

    def happened(self, e):
        self.game.heard(e)

    def sold(self, what):
        super().sold(what)
        self.game.sold(what)

    def leaving(self):
        g = self.game
        if imgui.button("The menu", (-1, 36 * g.pad.scale)):
            self.back()
            g.menu_open = True


class Farms(stages.Stages):
    KIND = "farm"
    PAD = dict(farm_view.PADS, start=("Escape", "Menu"), select=("m", "The farm"))
    BACK = (0.12, 0.14, 0.07, 1)

    # ------------------------------------------------------------------ what a game says
    def settings(self):
        return farm.settings(self.project)

    def list(self):
        return self.st["farms"]

    def setup(self):
        self.keys.lock_wanted = True
        self.yard = _Yard(self)
        self.yard.WHO = (self.st["neighbour"] or "Wilf Harrowby", "elder", 9)
        self.farm, self.ended, self.staying, self.was = None, None, False, "play"

    @property
    def spec(self):
        return self.list()[self.index]

    def build(self):
        kept = self._resumed["state"] if self._resumed is not None else None
        spec = self.spec
        land = F.Farm.from_dict(kept["farm"]) if kept is not None else farm.make(spec)
        yield from self.yard.lay_out(land)
        return land

    def begin(self, made, state):
        yard, spec = self.yard, self.spec
        self.farm, self.ended, self.staying = made, None, bool(state and state["staying"])
        yard.kinds = set(state["kinds"]) if state else set()
        yard.hiring, yard.shop = bool(spec["hands"]), bool(spec["shop"])
        yard.stop_sounds()
        yard.arrive()

    def begun(self, spec):
        self.opening(spec, f"{spec['name']}. {farm.words(spec)}"
                     + (f" within {spec['limit']} days." if spec["limit"] else "."))
        self.scripts.call("on_farm", self, spec)

    def snapshot(self):
        if self.farm is None or self.ended:
            return None
        return {"key": farm.key(self.spec), "farm": self.farm.to_dict(), "kinds": sorted(self.yard.kinds),
                "staying": self.staying}

    def fits(self, k, state):
        return state.get("key") == farm.key(self.list()[k])

    def note(self):
        if self.farm is None or self.state != "play" or self.ended:
            return super().note()
        return f"{self.spec['name']}: {self.farm.date()}, {farm_view.money(self.farm.coins)} coins"

    @property
    def over(self):
        return self.ended is not None

    @property
    def windowed(self):
        return self.yard.state != "play"

    # ------------------------------------------------------------------ playing
    def look(self, f):
        self.was = self.yard.state

    def controls(self, dt):
        if self.yard.state == "play":
            self.yard.play(dt)

    def step(self, dt):
        if self.held:
            return
        yard = self.yard
        yard.fx.step(dt)
        yard.tick(dt)
        if self.over:
            return
        yard.goal = "" if self.staying else farm.short(self.farm, self.spec)
        self.scripts.call("on_update", self, dt)
        if not self.staying and yard.state == "play":
            self._settle()

    def _settle(self):
        """The goal reached, or the days gone by?"""
        spec = self.spec
        got, n = farm.progress(self.farm, spec)
        if got >= n:
            stars = farm.stars(spec, self.farm.days)
            self.ended = "won"
            self.play("level_up", 0.7)
            rumble.play("success")
            self.scripts.call("on_farm_won", self, stars)
            self.won(stars)
        elif spec["limit"] and self.farm.days >= spec["limit"]:
            self.ended = "lost"
            self.play("fail", 0.6)
            self.scripts.call("on_lost", self)
        if self.over:
            self.yard.throttle = self.yard.steer = 0.0
            self.save()

    def heard(self, e):
        """One of the farm's events."""
        kind, call = e[0], self.scripts.call
        if kind == "worked":
            self.happened("quest", F.JOBS[e[2]])
            call("on_worked", self, e[1], F.JOBS[e[2]])
        elif kind == "order":
            self.happened("quest", "order")
            call("on_order", self, e[1])
        elif kind == "day":
            call("on_day", self, self.farm.days)
        elif kind == "season" and e[1] in F.SEASONS:
            call("on_season", self, e[1])
        elif kind == "bale":
            self.happened("item", e[2])

    def sold(self, what):
        self.happened("quest", "sold")
        self.cups.watch(gold=max(0, int(self.farm.coins)))
        self.scripts.call("on_sold", self, what)

    def tell(self, text, good=True):
        """A line in the list of news at the side."""
        self.yard.note(str(text), good)

    def let_go(self):
        return self.was != "play"

    def stopped(self):
        self.yard.stop_sounds()

    # ------------------------------------------------------------------ the picture
    def draw_world(self, f):
        self.yard.draw_world(f, 0.0 if self.held else min(f.dt, 0.05))

    def hud(self, f):
        yard = self.yard
        if yard.state == "play" and not self.menu_open and not self.over:
            yard.hud(f)
        yard.curtain(f)
        if yard.state == "menu" and self.was == "menu" and not self.menu_open and not self.over:
            yard.menu(f)
        if yard.state == "play" and not self.over:
            self.words(f, f.height * 0.3)

    def ending(self, f):
        spec, won = self.spec, self.ended == "won"
        days = self.farm.days
        self.centred(f, ("Well farmed!" if won else "Out of days") + "###end", 420)
        if won:
            stages.star_row(farm.stars(spec, days))
        imgui.text_wrapped(f"{farm.words(spec)}: " + (f"done in {days} day{'s' * (days != 1)}." if won else
                                                      f"{farm.short(self.farm, dict(spec, limit=0))} when the "
                                                      f"{spec['limit']} days were up."))
        if won and farm.stars(spec, days) < 3:
            imgui.text_disabled(f"Three stars: within {farm.par(spec)} days.")
        if won and imgui.button("Stay on, and farm for its own sake", (-1, 40 * self.pad.scale)):
            self.ended, self.staying = None, True
            self.save()
        self.end_buttons(won)
        imgui.end()


def play(project, title=None):
    """Plays a farming project in a window of its own."""
    stages.play(Farms, project, title)
