"""Plays a railway project (mode "railway"): its runs in turn, each a train to drive on a line of its own.

    from andopy_gui.maker import railway_play
    game = railway_play.Runs(project, view, ui)
    gl.run(view, game.frame)

One lever does it all: up (or W) for power, down (or S) for the brake, the middle (or X) to coast. E (DOORS), Space
(WHISTLE), R (the reverser), T (POINTS), U (LEAVE) uncouples as many as comma and full stop say, F (COAL) if you've no
fireman, C (VIEW), Tab (>>) is held to pass the time, P is the run's menu, where the inspector can be asked to drive,
and Esc the game's. What's on the screen is maker/cab_view.py, and the rules are maker/railway.py over procibattle's
railroad.

Scripts may have these hooks, called with this Runs (game.shift is the railroad.Shift: you, stage, late(), weather;
game.line the railroad.Line, and game.km how far you've driven): on_start(game), on_run(game, spec) as each begins,
on_called(game, station, off, late) (its name, metres from the mark, seconds behind time), on_coupled(game, wagons),
on_uncoupled(game, wagons), on_fault(game, what) (one of railway.FAULTS), on_beasts(game), on_run_won(game, stars),
on_lost(game), on_update(game, dt), on_won(game) once every run is done, and on_save(game) and on_load(game, data).
game.say(text) puts up a line, and game.flags is a dict that's saved.
"""

from andopy_gui import imgui, rumble
from andopy_gui.maker import cab_view, railway, stages


class _Cab(cab_view.CabView):
    """The line on the screen, telling its game what goes on."""

    def __init__(self, game):
        self.game = game
        super().__init__(game.view, game.keys, game._own)
        self.pay = " (one star at the most)"
        self.painted = {}                               # an engine's name -> the livery its cab was made in

    def talk(self, event):
        if self.game.st["talk"]:
            super().talk(event)

    def did(self, what, n=1):
        self.game.happened("quest", what)

    def happened(self, e):
        self.game.heard(e)

    def finish(self):
        self.game.arrived()

    def leaving(self):
        g = self.game
        if imgui.button("The menu", (-1, 36 * g.pad.scale)):
            self.state = "play"
            g.menu_open = True


class Runs(stages.Stages):
    KIND = "run"
    PAD = dict(cab_view.PADS, start=("Escape", "Menu"), select=("p", "The run"))
    BACK = (0.10, 0.09, 0.07, 1)

    # ------------------------------------------------------------------ what a game says
    def settings(self):
        return railway.settings(self.project)

    def list(self):
        return self.st["runs"]

    def setup(self):
        self.keys.lock_wanted = True
        self.shift, self.ended, self.staying, self.was = None, None, False, "play"
        self.cab = _Cab(self)
        self.cab.WHO = (self.st["guard"] or "The guard", "elder", 9)

    @property
    def spec(self):
        return self.list()[self.index]

    @property
    def line(self):
        return self.cab.line

    @property
    def km(self):
        return self.cab.driven / 1000.0

    def build(self):
        kept, spec, cab = self._resumed["state"] if self._resumed is not None else None, self.spec, self.cab
        for part, words in cab.lay_out(spec["theme"], int(spec["seed"]), railway.plan(spec)):
            yield 0.8 * part, words
        shift = railway.shift(spec, cab.line)
        if kept is not None:
            shift.restore(kept["shift"])
        name, livery = shift.engine.name, spec["livery"] or None
        if self.cab.painted.get(name, livery) != livery:
            cab.cabs.pop(name, None)
        cab.painted[name] = livery
        for part, words in cab.couple_up(shift, livery):
            yield 0.8 + 0.2 * part, words
        return shift

    def begin(self, made, state):
        cab, self.shift = self.cab, made
        self.ended, self.staying = None, bool(state and state["staying"])
        cab.state, cab.fireman = "play", bool(self.spec["fireman"])
        cab.off()
        cab.msg_t = 0.0                                 # (the opening words are enough)
        if state:
            cab.driven, cab.helped = float(state["driven"]), bool(state["helped"])

    def begun(self, spec):
        self.opening(spec, f"{spec['name']}. {self.shift.duty.text}"
                     + (f" You've {spec['limit']} minutes." if spec["limit"] else ""))
        self.scripts.call("on_run", self, spec)

    def snapshot(self):
        if self.shift is None or self.ended or self.shift.over:
            return None
        return {"key": railway.key(self.spec), "shift": self.shift.to_dict(), "driven": self.cab.driven,
                "helped": self.cab.helped, "staying": self.staying}

    def fits(self, k, state):
        return state.get("key") == railway.key(self.list()[k])

    def note(self):
        if self.shift is None or self.state != "play" or self.ended:
            return super().note()
        return f"{self.spec['name']}: {self.shift.task()}"

    @property
    def over(self):
        return self.ended is not None

    @property
    def windowed(self):
        return self.cab.state != "play"

    # ------------------------------------------------------------------ playing
    def look(self, f):
        self.was = self.cab.state

    def controls(self, dt):
        if self.cab.state == "play":
            self.cab.play(self.frame_, dt)

    def step(self, dt):
        if self.held:
            return
        cab, spec, shift = self.cab, self.spec, self.shift
        cab.tick(dt)
        if self.over:
            return
        cab.corner = "" if self.staying else railway.short(spec, shift, self.km)
        self.scripts.call("on_update", self, dt)
        if self.staying or cab.state != "play" or shift.over:
            return
        if spec["goal"] == "drive" and self.km >= spec["count"]:
            self.arrived()
        elif spec["limit"] and shift.t >= 60 * spec["limit"]:
            self._lost("Out of time")

    def arrived(self):
        """The work's done, or the train is off the rails."""
        if self.over:
            return
        shift, spec = self.shift, self.spec
        stars = railway.stars(spec, shift, self.cab.helped)
        if shift.failed or self.staying:
            self._lost(shift.failed or "That's all")
        elif stars < spec["least"]:
            self._lost("It'll have to be done better than that")
        else:
            self.ended, self.result, self.got = "won", shift.result(), stars
            self.play("level_up", 0.7)
            rumble.play("success")
            self.happened("quest", {"sort": "yard"}.get(spec["goal"], spec["goal"]))
            self.scripts.call("on_run_won", self, stars)
            self.won(stars)
            self.save()

    def _lost(self, why):
        self.ended, self.result, self.why = "lost", self.shift.result(), why
        rumble.stop()
        self.play("fail", 0.6)
        self.scripts.call("on_lost", self)
        self.save()

    def heard(self, e):
        """One of the shift's events."""
        kind, call = e[0], self.scripts.call
        if kind == "called":
            self.happened("quest", "called")
            call("on_called", self, self.line.stations[e[1]]["name"], e[2], e[3])
        elif kind in ("coupled", "uncoupled"):
            self.happened("quest", kind)
            call("on_" + kind, self, e[1])
        elif kind == "beasts":
            call("on_beasts", self)
        elif kind in railway.FAULTS:
            call("on_fault", self, kind)

    def let_go(self):
        return self.was != "play"

    def stopped(self):
        rumble.stop()
        self.cab.stop_sounds()

    # ------------------------------------------------------------------ the picture
    def draw_world(self, f):
        self.cab.draw_world(f, 0.0 if self.held else min(f.dt, 0.05))

    def hud(self, f):
        cab, free = self.cab, not self.menu_open and not self.over
        if free and cab.state == "play":
            cab.hud(f)
        cab.curtain(f)
        if free and cab.state == "pause" and self.was == "pause":           # (a key opens or shuts it)
            cab.pause(f)
        if free and cab.state == "play":
            tall = f.height > f.width
            self.words(f, f.height * (0.42 if tall else 0.33), 0.9 if tall else 0.5)

    def ending(self, f):
        spec, won = self.spec, self.ended == "won"
        self.centred(f, ("Well driven!" if won else self.why) + "###end", 420)
        if won:
            stages.star_row(self.got)
        imgui.text_wrapped(railway.words(spec, self.line) + ".")
        for note in (q for q in self.result["notes"] if won or q != self.why):
            imgui.bullet_text(note)
        if won and self.cab.helped:
            imgui.bullet_text("The inspector drove some of the way")
        if not won and spec["least"] > 1:
            imgui.text_disabled(f"It wants {spec['least']} stars.")
        if won and spec["goal"] == "drive" and imgui.button("Go on driving", (-1, 40 * self.pad.scale)):
            self.ended, self.staying = None, True
            self.save()
        self.end_buttons(won)
        imgui.end()


def play(project, title=None):
    """Plays a railway project in a window of its own."""
    stages.play(Runs, project, title)
