"""Plays a fishing project (mode "fishing"): its outings in turn, each to a water of its own with something to be done
there.

    from andopy_gui.maker import fishing_play
    game = fishing_play.Outings(project, view, ui)
    gl.run(view, game.frame)

Drag to look about. Hold Space (CAST) to draw the rod back and let go to cast; hold it to wind; E (STRIKE) when it
bites, and lean the rod against the way it runs (drag, or A and D). W and S (+ and -) set how deep a bait hangs, Q
(TACKLE) is the tackle box, R winds straight in, 1 to 6 (or MOVE) go to another place, P (BAG) is the bag (the shop, who
wants what, the journal) and Esc the menu. What's on the screen is maker/bank_view.py, which has the rest, and the rules
are maker/fishing.py over procibattle's fishing.

Scripts may have these hooks, called with this Outings (game.career is the fishing.Career: coins, renown, lures, rods,
records; game.trip the fishing.Outing: fish, hour, weather, state): on_start(game), on_outing(game, spec) as each
begins, on_bite(game, kind), on_caught(game, catch) (species, weight, length, stars, name), on_kept(game, catch, coins)
(coins None: it was put back), on_lost_fish(game, how) ("snap" or "slip"), on_match(game, place), on_outing_won(game,
stars), on_lost(game), on_update(game, dt), on_won(game) once every outing is done, and on_save(game) and on_load(game,
data).
game.say(text) puts up a line, and game.flags is a dict that's saved.
"""

from andopy_gui import imgui, rumble
from andopy_gui.maker import bank_view, stages
from andopy_gui.maker import fishing as fish
from procibattle import fishing as F


class _Bank(bank_view.BankView):
    """The water on the screen, telling its game what goes on."""

    def __init__(self, game):
        self.game = game
        super().__init__(game.view, game.keys, game._own)
        self.matches, self.place = False, None          # (the place come in the match, once it's over)

    def water(self, kind):
        return fish.water(self.game.spec)

    def weather(self):
        return self.game.spec["weather"] or self.career.weather

    def talk(self, event):
        if self.game.st["talk"]:
            super().talk(event)

    def save(self):
        self.game.save()

    def opened(self):
        """(No other water opens, however good your name.)"""

    def happened(self, e):
        self.game.heard(e)

    def landed(self, catch):
        self.game.landed(catch)

    def kept(self, catch, coins):
        self.game.kept_fish(catch, coins)

    def match_over(self):
        super().match_over()
        self.place = self.result[0] if self.match.mine else len(self.match.rivals) + 1
        self.game.matched(self.place)

    def leaving(self):
        g = self.game
        if imgui.button("The menu", (-1, 36 * g.pad.scale)):
            self.state = "play"
            g.menu_open = True


class Outings(stages.Stages):
    KIND = "outing"
    PAD = dict(bank_view.PADS, start=("Escape", "Menu"), select=("p", "Bag"))
    BACK = (0.04, 0.10, 0.12, 1)

    # ------------------------------------------------------------------ what a game says
    def settings(self):
        return fish.settings(self.project)

    def list(self):
        return self.st["outings"]

    def setup(self):
        self.keys.lock_wanted = True
        self.career, self.ended, self.staying, self.was, self.took = None, None, False, "play", 0.0
        self.bank = _Bank(self)
        self.bank.WHO = (self.st["mate"] or "A friend", "elder", 5)

    @property
    def spec(self):
        return self.list()[self.index]

    @property
    def trip(self):
        return self.bank.trip

    def build(self):
        kept, spec = self._resumed["state"] if self._resumed is not None else None, self.spec
        career = F.Career.from_dict(kept["career"]) if kept is not None else fish.make(spec)
        yield from self.bank.lay_out(career, spec["water"], kept["stand"] if kept is not None else 0)
        return career

    def begin(self, made, state):
        self.career, self.ended, self.staying = made, None, bool(state and state["staying"])
        self.took = state["took"] if state else 0.0
        bank, spec = self.bank, self.spec
        bank.place, bank.shop, bank.resting = None, spec["shop"], spec["rest"] and spec["goal"] != "match"
        bank.state = "play"
        bank.arrive()
        bank.msg_t = 0.0                                # (the opening words are enough)
        if spec["goal"] == "match" and not self.staying:
            if state and state["match"]:
                bank.match, bank.news = F.Contest.from_dict(state["match"]), []
            else:
                bank.start_match(fish.match(spec))

    def begun(self, spec):
        self.opening(spec, f"{spec['name']}. {fish.words(spec)}"
                     + (f" within {spec['limit']} minutes." if spec["limit"] else "."))
        self.scripts.call("on_outing", self, spec)

    def snapshot(self):
        if self.career is None or self.trip is None or self.ended:
            return None
        self.career.hour = self.trip.hour
        match = self.bank.match
        return {"key": fish.key(self.spec), "career": self.career.to_dict(), "stand": self.bank.stand,
                "took": self.took, "staying": self.staying, "match": match.to_dict() if match is not None else None}

    def fits(self, k, state):
        return state.get("key") == fish.key(self.list()[k])

    def note(self):
        c = self.career
        if c is None or self.state != "play" or self.ended:
            return super().note()
        return f"{self.spec['name']}: {c.tally['fish']} fish, {c.coins} coins"

    @property
    def over(self):
        return self.ended is not None

    @property
    def windowed(self):
        return self.bank.state != "play"

    # ------------------------------------------------------------------ playing
    def look(self, f):
        self.was = self.bank.state

    def controls(self, dt):
        if self.bank.state == "play":
            self.bank.play(self.frame_, dt)

    def step(self, dt):
        if self.held:
            return
        bank = self.bank
        bank.fx.step(dt)
        bank.tick(dt)
        if self.over:
            return
        bank.goal = "" if self.staying else fish.short(self.career, self.spec, self.took / 60)
        self.scripts.call("on_update", self, dt)
        if not self.staying and bank.state == "play":
            self.took += dt
            self._settle()

    def _settle(self):
        """The goal reached, or out of time?"""
        spec, bank = self.spec, self.bank
        if spec["goal"] == "match":
            won, lost = bank.place is not None and bank.place <= int(spec["count"]), bank.place is not None
        else:
            got, n = fish.progress(self.career, spec)
            won, lost = got >= n, spec["limit"] and self.took >= 60 * spec["limit"] and self.trip.state != "fight"
        if won:
            stars = fish.stars(spec, self.took / 60, bank.place)
            self.ended = "won"
            self.play("level_up", 0.7)
            rumble.play("success")
            self.scripts.call("on_outing_won", self, stars)
            self.won(stars)
        elif lost:
            self.ended = "lost"
            self.play("fail", 0.6)
            self.scripts.call("on_lost", self)
        if self.over:
            bank.charge = None
            self.save()

    def heard(self, e):
        """One of the outing's events."""
        if e[0] == "bite":
            self.scripts.call("on_bite", self, e[1].species)
        elif e[0] in ("snap", "slip"):
            self.scripts.call("on_lost_fish", self, e[0])

    def landed(self, catch):
        self.happened("item", catch.species)
        self.happened("quest", "fish")
        if catch.name:
            self.happened("quest", "legend")
        self.scripts.call("on_caught", self, catch)

    def kept_fish(self, catch, coins):
        self.cups.watch(gold=max(0, int(self.career.coins)))
        if coins is None and self.bank.match is None:
            self.happened("quest", "back")
        self.scripts.call("on_kept", self, catch, coins)

    def matched(self, place):
        if place == 1:
            self.happened("quest", "match")
        self.scripts.call("on_match", self, place)

    def let_go(self):
        return self.was != "play"

    def stopped(self):
        rumble.stop()
        self.bank.stop_sounds()

    # ------------------------------------------------------------------ the picture
    def draw_world(self, f):
        self.bank.draw_world(f, 0.0 if self.held else min(f.dt, 0.05))

    def hud(self, f):
        bank, free = self.bank, not self.menu_open and not self.over
        if free and bank.state in ("play", "card"):
            bank.hud(f)
        bank.curtain(f)
        if free and bank.state != "play" and bank.state == self.was:        # (a key opens or shuts one window)
            bank.windows(f)
        if free and bank.state == "play":
            tall = f.height > f.width                       # (clear of the talk, the match and the sounder)
            self.words(f, f.height * (0.36 if tall else 0.30), 0.9 if tall else 0.5)

    def ending(self, f):
        spec, won, bank = self.spec, self.ended == "won", self.bank
        took = self.took / 60
        self.centred(f, ("A good day's fishing!" if won else "Out of time" if bank.place is None else
                         "Not this time") + "###end", 420)
        if won:
            stages.star_row(fish.stars(spec, took, bank.place))
        if bank.place is not None:
            imgui.text_wrapped(f"You came {fish.PLACES[bank.place - 1]}." if bank.place <= len(fish.PLACES) else
                               f"You came number {bank.place}.")
            imgui.text_disabled(fish.words(spec))
        elif won:
            imgui.text_wrapped(f"{fish.words(spec)}: done in {max(1, round(took))} "
                               f"minute{'s' * (round(took) > 1)}.")
            if fish.stars(spec, took) < 3:
                imgui.text_disabled(f"Three stars: within {fish.par(spec)} minutes.")
        else:
            imgui.text_wrapped(f"{fish.words(spec)}. So far when the {spec['limit']} minutes were up: "
                               f"{fish.short(self.career, dict(spec, limit=0))}.")
        if won and imgui.button("Stay, and fish on", (-1, 40 * self.pad.scale)):
            self.ended, self.staying, bank.place = None, True, None
            bank.resting = spec["rest"]
            self.save()
        self.end_buttons(won)
        imgui.end()


def play(project, title=None):
    """Plays a fishing project in a window of its own."""
    stages.play(Outings, project, title)
