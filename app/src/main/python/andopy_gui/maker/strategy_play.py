"""Plays a strategy project (mode "strategy"): its battles in turn, for one or with friends.

    from andopy_gui.maker import strategy_play
    game = strategy_play.Battles(project, view, ui)
    gl.run(view, game.frame)

What's on the screen, and every way to choose and command, is maker/war_view.py, which has the rest; the rules are
maker/strategy.py over procibattle's warfront. Esc steps back, then opens the menu; P opens it at once.

Friends play one battle together: whoever's first has your side, the others the sides for "friend", and the computer
whatever nobody took. Only commands go between them (maker/war_match.py).

Scripts may have these hooks, called with this Battles (game.world is the warfront.World, game.me your side's number):
on_start(game), on_battle(game, spec) as each begins, on_second(game, t) every second of a battle, on_built(game, thing)
and on_made(game, thing) for a building finished and a unit made (thing.kind, .owner, .x, .y, .tag), on_dead(game, kind,
owner, by, x, y), on_learnt(game, side, study), on_goal(game, id, done), on_battle_won(game, stars), on_lost(game),
on_update(game, dt), on_won(game) once every battle is won, and on_save(game) and on_load(game, data). game.say(text)
puts up a line, game.tell(who, text) has somebody say it, game.bring(side, kind, n, x, y, order) sends troops,
game.count(side, kind) counts them, and game.flags is a dict that's saved.

With friends, every device runs the script: change the battle only from on_battle, on_second and the hooks that come of
the battle, use game.luck for chance, and never go by game.me, or the devices would come to different ends.
"""

from andopy_gui import imgui, rumble
from andopy_gui.maker import stages, strategy, war_match, war_view
from procibattle import warfront


class _Field(war_match.Match):
    """The battle on the screen, telling its game what goes on."""

    def __init__(self, game):
        self.game = game
        super().__init__(game.view, game.keys, game.project.title, own=game._own)

    def happened(self, e):
        if not self.quiet:
            self.game.heard(e)

    def seat_of(self, who):
        return strategy.seats(self.game.spec)[self.party.seat(who)]

    def one(self):
        super().one()
        w = self.w
        if not self.quiet and w.t % 10 == 0 and not w.over:
            self.game.scripts.call("on_second", self.game, w.t // 10)


class Battles(stages.Stages):
    KIND = "battle"
    PAD = dict(war_view.PADS, start=("p", "Menu"))
    PAD_POINTER = True
    MENU_WIDE = 460
    PAD_STICK = ("Up", "Left", "Down", "Right")
    BACK = (0.05, 0.06, 0.09, 1)
    party_turns = True

    # ------------------------------------------------------------------ what a game says
    def settings(self):
        return strategy.settings(self.project)

    def list(self):
        return self.st["battles"]

    def setup(self):
        self.war = _Field(self)
        if not self.st["talk"]:
            self.war.voice_mode = "text"
        self.menu_btn = self.button((0.93, 0.0, 1.0, 0.1), "menu")
        self.ended, self.got, self.me, self.stepped = None, 0, 0, False

    @property
    def spec(self):
        return self.list()[self.index]

    @property
    def world(self):
        return self.war.w

    def build(self):
        kept = self._resumed["state"] if self._resumed is not None else None
        while strategy.TRYING.locked():  # (the editor's trial is giving up)
            yield 0.0, "One moment"
        strategy.adjust(self.st)
        party = self.party if self.together else None
        self.war.stop()
        self.war.fresh()
        self.war.party = party
        self.me = 0
        if kept is not None:
            w = warfront.restore(kept["world"])
        else:
            spec, names = self.spec, []
            if party is not None:
                names = [party.names[i] for i in party.order_of]
                self.me = strategy.seats(spec)[party.seat(party.me)]
            w = strategy.world(self.st, spec, max(1, len(names)), names)
        yield from self.war.lay_out(w, self.me)
        return w

    def begin(self, made, state):
        war = self.war
        self.ended, self.got = None, 0
        war.arrive(state is not None)
        war.state = "waiting" if self.together else "play"
        place = self.spec["place"] if self.spec["goal"] == "reach" else None
        war.marks = [(*place, (1.0, 0.85, 0.35))] if place else []
        if state:
            war.go(*state["at"])
            war.zoom = state["zoom"]

    def begun(self, spec):
        self.opening(spec, f"{spec['name']}. {strategy.words(spec)}.")
        self.scripts.call("on_battle", self, spec)

    def snapshot(self):
        if self.world is None or self.ended:
            return None
        war = self.war
        x, y = war.scene.ground.under(*war.cam)
        return {
            "key": strategy.key(self.spec), "world": self.world.to_dict(), "at": [round(x, 2), round(y, 2)],
            "zoom": round(war.zoom, 2)
        }

    def fits(self, k, state):
        return state.get("key") == strategy.key(self.list()[k])

    def note(self):
        if self.world is None or self.state != "play" or self.ended:
            return super().note()
        return f"{self.spec['name']}, {war_view.clock(self.world.time)}"

    @property
    def over(self):
        return self.ended is not None and self.war.after > 2.0

    # ------------------------------------------------------------------ playing
    def controls(self, dt):
        if ("p" in self.keys.tapped or self.menu_btn.pressed) and not self.held:
            self.menu_open = True

    def step(self, dt):
        war, live = self.war, not (self.held or self.menu_open or self.ended)
        war.frame = war.frame or self.frame_
        if self.together:
            war.follow(dt)
        war.play(dt, live and not (self.together and self.party.waiting))
        if self.together and not live and not self.party.waiting and not self.ended:
            war.turn(dt)
        if self.ended:
            war.after += dt
            return
        if live:
            self.scripts.call("on_update", self, dt)
        if self.world.over:
            self._settle()

    def _settle(self):
        """It's over: who's won?"""
        war = self.war
        war.after = 0.0
        if war.won:
            self.ended = "won"
            self.got = strategy.stars(self.spec, self.world, self.me)
            self.play("level_up", 0.7)
            rumble.play("success")
            self.scripts.call("on_battle_won", self, self.got)
            self.won(self.got)
        else:
            self.ended = "lost"
            self.play("fail", 0.6)
            self.scripts.call("on_lost", self)
        self.save()

    def let_go(self):
        return self.state == "play" and not self.menu_open and not self.ended and self.war.cancel()

    def heard(self, e):
        """One of the battle's events."""
        what, call, w = e[0], self.scripts.call, self.world
        if what in ("built", "made"):
            t = w.things.get(e[1])
            if t is not None:
                if t.owner == self.me:
                    self.happened("item" if what == "made" else "quest", t.kind)
                call(f"on_{what}", self, t)
        elif what == "dead":
            _, _, kind, x, y, owner, by = e[:7]
            if by == self.me and owner != self.me:
                self.happened("kill", kind)
            call("on_dead", self, kind, owner, by, x, y)
        elif what == "learnt":
            call("on_learnt", self, e[1], e[2])
        elif what == "goal":
            call("on_goal", self, e[1], e[2])

    # ------------------------------------------------------------------ for scripts
    def tell(self, who, text):
        """Somebody says something, over the field."""
        self.war.heard(("say", str(who), str(text)))

    def bring(self, side, kind, n, x, y, order=None, tag=""):
        """Troops (or buildings) come to a place. order: as in an event, ["attack", x, y]."""
        self.world._happen(["spawn", side, kind, n, x, y, order, tag])

    def count(self, side, *kinds):
        return len(self.world.of(side, *kinds, done=True))

    def stopped(self):
        self.war.stop()
        strategy.adjust(None)

    # ------------------------------------------------------------------ with friends
    def party_stages(self):
        return [k for k, m in enumerate(self.list()) if len(strategy.seats(m)) > 1]

    def party_more(self, im, choice, hosting):
        if choice.get("stage") in self.party_stages():
            spec = self.list()[choice["stage"]]
            im.text_wrapped(
                f"{strategy.words(spec)}. Up to {len(strategy.seats(spec))} play: the computer has the rest.")

    def party_why(self, choice, people):
        why = super().party_why(choice, people)
        if why is None and people > len(strategy.seats(self.list()[choice["stage"]])):
            return "Too many for this one"
        return why

    def party_go(self):
        self.war.state = "play"

    def party_heard(self, who, msg):
        self.war.party_heard(who, msg)

    def party_left(self, who):
        self.war.party_left(who)

    # ------------------------------------------------------------------ the picture
    def draw_world(self, f):
        self.war.draw_world(f, 0.0 if self.held else min(f.dt, 0.05))

    def hud(self, f):
        self.war.hud(f)
        if not self.menu_open and not self.ended:
            self.thumb(self.menu_btn, "II")
        if not self.ended:
            self.words(f, f.height * 0.24, 0.6)

    def menu_extras(self):
        spec = self.spec
        imgui.text_wrapped(strategy.words(spec) + ".")
        imgui.text_wrapped("Stars: win, " + strategy.for_stars(spec) + ".")
        if spec["hint"]:
            imgui.text_wrapped(spec["hint"])
        if imgui.collapsing_header("How to play"):
            imgui.text_wrapped(self.war.how())
        self.war.options()

    def ending(self, f):
        won = self.ended == "won"
        self.centred(f, ("Victory" if won else "Defeat") + "###end", 460)
        if won:
            stages.star_row(self.got)
            if self.got < 3:
                imgui.text_disabled("Stars: win, " + strategy.for_stars(self.spec))
        else:
            imgui.text_wrapped(self.spec["hint"] or strategy.words(self.spec) + ".")
        self.war.tally()
        self.end_buttons(won)
        imgui.end()


def play(project, title=None):
    """Plays a strategy project in a window of its own."""
    stages.play(Battles, project, title)
