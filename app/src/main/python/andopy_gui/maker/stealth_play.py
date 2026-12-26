"""Plays a stealth project (mode "stealth"): its jobs in turn, each a night in a building with something to fetch.

    from andopy_gui.maker import stealth_play
    game = stealth_play.Nights(project, view, ui)
    gl.run(view, game.frame)

The left thumb (or W A S D) walks, creeping unless you're UPRIGHT (C) or running (RUN, Shift). USE (F, Space) is held to
do what it says; THROW (G, the right button) takes aim with what's in hand, and NEXT (Tab, or 1 to 6) changes it. Q and
E, or a drag, turn the view. P is the job's menu, and Esc the game's. What's on the screen is maker/night_view.py, and
the rules are maker/stealth.py over procibattle's stealth.

Scripts may have these hooks, called with this Nights (game.night is the stealth.Mission: you, guards, tasks, loot, kit,
site; game.took how many seconds it's been): on_start(game), on_job(game, spec) as each begins, on_task(game, label,
left) as something's done, with how many are left, on_found(game, label) for a little thing, on_huh(game, why) when
somebody comes to look, on_seen(game, who), on_alarm(game), on_asleep(game, who), on_caught(game, why),
on_job_won(game, stars), on_lost(game), on_update(game, dt), on_won(game) once every job is done, and on_save(game) and
on_load(game, data). game.say(text) puts up a line, and game.flags is a dict that's saved.
"""

from andopy_gui import imgui, rumble
from andopy_gui.maker import night_view, stages, stealth

LINES = dict(night_view.ODILE, friend=["There you are. Quietly, now.", "It's all right. Keep close behind me."],
             task=["There you are. You're going home.", "That's what I came for."],
             ready=["That's everything. Time to go.", "Now out, the way I came."])


class _Night(night_view.NightView):
    """The night on the screen, telling its game what goes on."""

    def __init__(self, game):
        self.game = game
        super().__init__(game.view, game.keys, game._own)

    def speak(self, event, who=None):
        if self.game.st["talk"]:
            super().speak(event, who)

    def did(self, what, n=1):
        self.game.happened("quest", what)

    def happened(self, e):
        self.game.heard(e)

    def finish(self):
        self.game.away()

    def leaving(self):
        g = self.game
        if imgui.button("The menu", (-1, 36 * g.pad.scale)):
            if self.state == "pause":
                self.state = "play"
            g.menu_open = True


class Nights(stages.Stages):
    KIND = "job"
    PAD = dict(night_view.PADS, start=("Escape", "Menu"), select=("p", "The job"))
    BACK = (0.05, 0.055, 0.08, 1)

    # ------------------------------------------------------------------ what a game says
    def settings(self):
        return stealth.settings(self.project)

    def list(self):
        return self.st["jobs"]

    def setup(self):
        self.keys.lock_wanted = False
        self.night, self.ended, self.took, self.was = None, None, 0.0, "play"
        self.dark = _Night(self)
        self.dark.WHO = (self.st["who"] or "You", self.st["voice"], 4)
        self.dark.HERS = LINES
        self.dark.hero = self.st["hero"] if self.st["hero"] in night_view.FOLK else "hood"

    @property
    def spec(self):
        return self.list()[self.index]

    def build(self):
        kept, spec, dark = self._resumed["state"] if self._resumed is not None else None, self.spec, self.dark
        dark.levels = not spec["level"]
        if kept is not None and not spec["level"]:
            dark.opt["level"] = kept["level"]
        dark.pal = spec["pal"] if spec["pal"] in night_view.FOLK else "papa"

        def make():
            m = stealth.mission(spec, dark.opt["level"])
            return m.restore(kept["night"]) if kept is not None else m
        yield from dark.break_in(stealth.job(spec), make)
        return dark.m

    def begin(self, made, state):
        dark, self.night, self.ended = self.dark, made, None
        self.took = float(state["took"]) if state else 0.0
        dark.state, dark.second, dark.msg_t = "play", bool(self.spec["second"]), 0.0
        dark.inside()
        dark.msg_t = 0.0                                # (the opening words are enough)
        dark.slipped = bool(state and state["slipped"])

    def begun(self, spec):
        self.opening(spec, f"{spec['name']}. {stealth.words(spec)}."
                     + (f" You've {spec['limit']} minutes." if spec["limit"] else ""))
        self.scripts.call("on_job", self, spec)

    def snapshot(self):
        if self.night is None or self.ended or self.night.over:
            return None
        return {"key": stealth.key(self.spec), "night": self.night.to_dict(), "took": self.took,
                "slipped": self.dark.slipped, "level": self.night.level_name}

    def fits(self, k, state):
        return state.get("key") == stealth.key(self.list()[k])

    def note(self):
        if self.night is None or self.state != "play" or self.ended:
            return super().note()
        m = self.night
        return f"{self.spec['name']}: " + ("getting out" if m.ready else
                                           f"{sum(t.done for t in m.tasks)} of {len(m.tasks)} done")

    @property
    def over(self):
        return self.ended is not None

    @property
    def windowed(self):
        return self.dark.state != "play"

    # ------------------------------------------------------------------ playing
    def look(self, f):
        self.was = self.dark.state

    def controls(self, dt):
        if self.dark.state == "play":
            self.dark.play(self.frame_, dt)

    def step(self, dt):
        if self.held:
            return
        dark, spec = self.dark, self.spec
        dark.tick(dt)
        if self.over:
            return
        if dark.state == "caught" and not spec["second"]:
            self._lost(self.night.reason)
        if dark.state != "play" or self.night.over:
            return
        self.took += dt
        if spec["limit"]:
            left = 60 * spec["limit"] - self.took
            dark.corner = f"{int(max(0, left)) // 60}:{int(max(0, left)) % 60:02d} left"
            if left <= 0:
                self._lost("Out of time")
        else:
            dark.corner = ""
        self.scripts.call("on_update", self, dt)

    def away(self):
        """Out, with what you came for."""
        if self.over:
            return
        self.ended, self.got = "won", stealth.stars(self.night)
        self.happened("quest", "done")
        if stealth.unseen(self.night):
            self.happened("quest", "ghost")
        if self.dark.slipped:
            self.happened("quest", "whisker")
        self.scripts.call("on_job_won", self, self.got)
        self.won(self.got)
        self.save()

    def _lost(self, why):
        if self.over:
            return
        self.ended, self.why = "lost", why
        self.dark.state = "play"
        rumble.stop()
        self.play("fail", 0.6)
        self.scripts.call("on_lost", self)
        self.save()

    def heard(self, e):
        """One of the mission's events."""
        kind, call = e["type"], self.scripts.call
        if kind == "task":
            self.happened("quest", "task")
            call("on_task", self, e["thing"].label, e["left"])
        elif kind == "loot":
            self.happened("quest", "found")
            call("on_found", self, e["thing"].label)
        elif kind == "huh":
            call("on_huh", self, e.get("why"))
        elif kind == "asleep":
            call("on_asleep", self, e["guard"].spec["title"] if e.get("guard") else "Somebody")
        elif kind == "spotted":
            call("on_seen", self, e["guard"].spec["title"] if e.get("guard") else "Somebody")
        elif kind == "alarm":
            call("on_alarm", self)
        elif kind == "lost":
            call("on_caught", self, e["reason"])
        if self.spec["ghost"] and kind in ("spotted", "alarm"):
            self._lost("You were seen")

    def let_go(self):
        return self.was != "play"

    def stopped(self):
        rumble.stop()
        self.dark.quiet()

    # ------------------------------------------------------------------ the picture
    def draw_world(self, f):
        dark = self.dark
        if self.held or self.over:
            dark.draw_house(f, 0.0)
        else:
            dark.draw_world(f, min(f.dt, 0.05))

    def hud(self, f):
        dark, free = self.dark, not self.menu_open and not self.over
        if free and dark.state == "play":
            dark.hud(f)
        dark.curtain(f)
        if free and dark.state == self.was == "pause":                      # (a key opens or shuts it)
            dark.pause(f)
        elif free and dark.state == self.was == "caught":
            dark.caught(f)
        if free and dark.state == "play":
            tall = f.height > f.width
            self.words(f, f.height * 0.42, 0.9 if tall else 0.5)

    def ending(self, f):
        spec, won, m = self.spec, self.ended == "won", self.night
        self.centred(f, ("Home and dry" if won else self.why) + "###end", 420)
        if won:
            stages.star_row(self.got)
        imgui.text_wrapped(stealth.words(spec) + ".")
        if won:
            imgui.bullet_text("Nobody will ever know" if stealth.unseen(m) else "They'll be talking about it")
            if m.loot:
                imgui.bullet_text(f"{m.found} of {len(m.loot)} little things found")
            imgui.bullet_text(f"It took {int(self.took) // 60}:{int(self.took) % 60:02d}")
        self.end_buttons(won)
        imgui.end()


def play(project, title=None):
    """Plays a stealth project in a window of its own."""
    stages.play(Nights, project, title)
