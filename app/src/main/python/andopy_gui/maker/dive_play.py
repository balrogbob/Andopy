"""Plays a submarine project (mode "dive"): its dives in turn, each a sea of its own with something to be done there.

    from andopy_gui.maker import dive_play
    game = dive_play.Dives(project, view, ui)
    gl.run(view, game.frame)

W and S drive and A and D steer (the left thumb), Space (UP) rises and C (DOWN) sinks, E (ARMS) is the arms, Q (PING)
the sonar, X (PHOTO) a photograph, L the lamps, V the view, T (AUTO) goes to the marker by itself, B blows the tanks, F
(DOCK) ties up, M (MENU) opens the boat's own pages (work, hold, yard, chart, guide, logs), and Esc the menu. Inside a
base you walk about, and E or F talks. What's on the screen is maker/sea_view.py, which has the rest, and the rules are
maker/dive.py over procibattle's fathoms.

Scripts may have these hooks, called with this Dives (game.sea is the fathoms.Sea: coins, hold, sites, boats, gear,
depth, photos): on_start(game), on_dive(game, spec) as each dive begins, on_found(game, kind) when something's brought
up ("goblet", "cannon", ...), on_letter(game, title) when a canister's read, on_wreck(game, title) when a wreck's found
and on_emptied(game, title), on_photo(game, kind, first), on_job(game, job), on_dock(game, base), on_rescued(game, why),
on_sold(game, coins), on_dive_won(game, stars), on_lost(game), on_update(game, dt), on_won(game) once every dive is
made, and on_save(game) and on_load(game, data). game.say(text) puts up a line, game.tell(text) one in the list of
news, and game.flags is a dict that's saved.
"""

from andopy_gui import imgui, prizes, rumble
from andopy_gui.maker import dive, sea_view, stages
from procibattle import fathoms as F

HELLO = ["This is the tender, right above you, with a kettle on. Off you go, then.",
         "Radio check. Good. Mind your paint, and shout if you get cold."]


class _Helm(sea_view.SeaView):
    """The sea on the screen, telling its game what goes on."""

    SAYS = dict(sea_view.SAYS, hello=HELLO)

    def __init__(self, game):
        self.game = game
        super().__init__(game.view, game.keys, game._own)

    def talk(self, event, **words):
        if self.game.st["talk"]:
            super().talk(event, **words)

    def save(self):
        self.saved = 0.0
        self.game.save()

    def advise(self):
        return dive.advice(self.sea, self.game.spec) if not self.game.staying else self.sea.advice()

    def happened(self, e):
        self.game.heard(e)

    def sold(self, coins):
        super().sold(coins)
        if coins:
            self.game.sold(coins)

    def leaving(self):
        g = self.game
        if imgui.button("The menu", (-1, 36 * g.pad.scale)):
            self.state = "play"
            g.menu_open = True


class Dives(stages.Stages):
    KIND = "dive"
    PAD = dict(sea_view.PADS, start=("Escape", "Menu"), select=("m", "The boat"))
    BACK = (0.02, 0.09, 0.12, 1)

    # ------------------------------------------------------------------ what a game says
    def settings(self):
        return dive.settings(self.project)

    def list(self):
        return self.st["dives"]

    def setup(self):
        self.keys.lock_wanted = True
        self.sea, self.ended, self.staying, self.was = None, None, False, "play"
        self.helm = _Helm(self)
        self.helm.WHO = (self.st["tender"] or "The tender", "woman", 12)

    @property
    def spec(self):
        return self.list()[self.index]

    def build(self):
        kept = self._resumed["state"] if self._resumed is not None else None
        sea = F.Sea.from_dict(kept["sea"]) if kept is not None else dive.make(self.spec)
        yield from self.helm.lay_out(sea)
        return sea

    def begin(self, made, state):
        self.sea, self.ended, self.staying = made, None, bool(state and state["staying"])
        self.helm.state = "play"
        self.helm.arrive()

    def begun(self, spec):
        self.opening(spec, f"{spec['name']}. {dive.words(spec)}"
                     + (f" within {spec['limit']} minutes." if spec["limit"] else "."))
        self.scripts.call("on_dive", self, spec)

    def snapshot(self):
        if self.sea is None or self.ended:
            return None
        return {"key": dive.key(self.spec), "sea": self.sea.to_dict(), "staying": self.staying}

    def fits(self, k, state):
        return state.get("key") == dive.key(self.list()[k])

    def note(self):
        sea = self.sea
        if sea is None or self.state != "play" or self.ended:
            return super().note()
        where = F.BASES[sea.at].title if sea.at else f"{sea.depth:.0f} m down"
        return f"{self.spec['name']}: {where}, {sea_view.money(sea.coins)} coins"

    @property
    def over(self):
        return self.ended is not None

    @property
    def windowed(self):
        return self.helm.state != "play"

    # ------------------------------------------------------------------ playing
    def look(self, f):
        self.was = self.helm.state

    def controls(self, dt):
        if self.helm.state == "play":
            self.helm.play(dt)

    def step(self, dt):
        if self.held:
            return
        helm = self.helm
        helm.fx.step(dt)
        helm.tick(dt)
        if self.over:
            return
        helm.goal = "" if self.staying else dive.short(self.sea, self.spec)
        self.scripts.call("on_update", self, dt)
        if not self.staying and helm.state == "play":
            self._settle()

    def _settle(self):
        """The goal reached, or out of time?"""
        spec = self.spec
        got, n = dive.progress(self.sea, spec)
        if got >= n:
            stars = dive.stars(spec, dive.minutes(self.sea))
            self.ended = "won"
            self.play("level_up", 0.7)
            rumble.play("success")
            self.scripts.call("on_dive_won", self, stars)
            self.won(stars)
        elif spec["limit"] and dive.minutes(self.sea) >= spec["limit"]:
            prizes.death(self._late, self._longer, self.editor)
        if self.over:
            self.helm.auto = None
            self.save()

    def _late(self):
        self.ended, self.helm.auto = "lost", None
        self.play("fail", 0.6)
        self.scripts.call("on_lost", self)
        self.save()

    def _longer(self):
        """Bought with a nickel (andopy_gui.prizes): a quarter of the time over again, and two minutes at least."""
        self.sea.began += 60 * max(2.0, self.spec["limit"] / 4)

    def heard(self, e):
        """One of the sea's events."""
        kind, call = e[0], self.scripts.call
        if kind in ("took", "lifted"):
            self.happened("item", e[1].kind)
            call("on_found", self, e[1].kind)
        elif kind == "log":
            self.happened("quest", "letter")
            call("on_letter", self, self.sea.letters[e[1]][0])
        elif kind in ("wreck", "cleared"):
            self.happened("quest", "found" if kind == "wreck" else "emptied")
            call("on_wreck" if kind == "wreck" else "on_emptied", self, e[1].name)
        elif kind == "photo":
            if e[2]:
                self.happened("quest", "photo")
            call("on_photo", self, e[1], bool(e[2]))
        elif kind == "job":
            self.happened("quest", "job")
            call("on_job", self, e[1])
        elif kind == "docked":
            call("on_dock", self, e[1])
        elif kind == "rescued":
            call("on_rescued", self, e[1])
        if kind in ("lifted", "photo", "job"):
            self._purse()

    def _purse(self):
        self.cups.watch(gold=max(0, int(self.sea.coins)))

    def sold(self, coins):
        self.happened("quest", "sold")
        self._purse()
        self.scripts.call("on_sold", self, coins)

    def tell(self, text, good=True):
        """A line in the list of news at the side."""
        self.helm.note(str(text), good)

    def let_go(self):
        return self.was != "play"

    def stopped(self):
        self.helm.stop_sounds()

    # ------------------------------------------------------------------ the picture
    def draw_world(self, f):
        self.helm.draw_world(f, 0.0 if self.held else min(f.dt, 0.05))

    def hud(self, f):
        helm = self.helm
        if helm.state == "play" and not self.menu_open and not self.over:
            helm.hud(f)
        helm.curtain(f)
        if helm.state == "menu" and self.was == "menu" and not self.menu_open and not self.over:
            helm.menu(f)
        elif helm.state == "read" and not self.menu_open and not self.over:
            helm.read(f)
        if helm.state == "play" and not self.over:
            tall = f.height > f.width                       # (clear of the radio, the sonar and the boat's own words)
            self.words(f, f.height * (0.36 if tall else 0.17), 0.9 if tall else 0.5)

    def ending(self, f):
        spec, won = self.spec, self.ended == "won"
        took = dive.minutes(self.sea)
        said = f"{max(1, round(took))} minute{'s' * (round(took) > 1)}"
        self.centred(f, ("Up she comes!" if won else "Out of time") + "###end", 420)
        if won:
            stages.star_row(dive.stars(spec, took))
        imgui.text_wrapped(f"{dive.words(spec)}: " + (f"done in {said}." if won else
                                                      f"{dive.short(self.sea, dict(spec, limit=0))} when the "
                                                      f"{spec['limit']} minutes were up."))
        if won and dive.stars(spec, took) < 3:
            imgui.text_disabled(f"Three stars: within {dive.par(spec)} minutes.")
        if won and imgui.button("Stay down, and look about", (-1, 40 * self.pad.scale)):
            self.ended, self.staying = None, True
            self.save()
        self.end_buttons(won)
        imgui.end()


def play(project, title=None):
    """Plays a submarine project in a window of its own."""
    stages.play(Dives, project, title)
