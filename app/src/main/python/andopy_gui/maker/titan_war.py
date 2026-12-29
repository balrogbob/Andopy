"""Plays a titan project (mode "titan"): its missions in turn, at the controls of a giant walking machine.

    from andopy_gui.maker import titan_war
    game = titan_war.TitanWar(project, view, ui)
    gl.run(view, game.frame)

W/S walk and A/D turn (or the left thumb), Space, the mouse button or FIRE for the guns, which find the nearest foe
ahead; M, the right button or MISSILES for a salvo at up to four of them; X or STOMP to stamp on what's near. V changes
between the view from behind and the bridge (Q and E look aside there), P pauses, Esc opens the menu. The guns heat up:
fire without a pause and they stop until they've cooled. A mission with "decks" starts aboard, by the command chair:
walk about, talk to the crew, and take the chair (F) when you're ready; F gets up again while nothing's coming.

Scripts may have these hooks, called with this TitanWar (game.battle is the titan.Battle: hull, heat, foes, wave, mark,
spawn(kind)): on_start(game), on_mission(game, mission) as each begins, on_wave(game, number), on_clear(game, number)
once a wave is beaten, on_kill(game, foe) (foe.kind says what it was), on_hurt(game, damage), on_down(game),
on_mark(game, number), on_mission_won(game, stars), on_lost(game), on_update(game, dt), on_won(game) once every mission
is won, and on_save(game) and on_load(game, data). game.say(text) puts up a line, game.flags is a dict that's saved.
"""

from andopy_gui import imgui, prizes, talk
from andopy_gui.maker import runtime, stages, titan, titan_play, titan_view

BRIDGE = {  # the bridge crew, over the intercom ({n}: how many are coming, or still to go)
    "wave": ["{n} contacts, inbound!", "Long scan has {n} of them.", "Here they come. {n} on the plot."],
    "bomber": ["Bombers! Use the missiles.", "Eyes up, bombers coming in."],
    "siege": ["Siege walkers. They outrange us, close in!", "Heavy walkers on the ridge. Hit them first."],
    "rival": ["That's another titan. Brace, everyone!", "Titan on the scan! It's coming for us."],
    "clear": ["All quiet. Damage crews, get to it.", "That's the last of them. Patching the hull."],
    "hot": ["The guns are cooking! Give them a moment.", "Too hot! Let the guns cool."],
    "hurt": ["Hull's below half!", "We can't take much more of this!"],
    "down": ["We're going down! Hold on to something!", "She's falling! Brace, brace!"],
    "up": ["She's up! Good work below.", "Back on our feet. Hull's mended."],
    "base": ["They're hitting the place we're guarding!", "It's coming down over there. Get in front of them!"],
    "mark": ["Through the ring. {n} to go.", "That's another one. {n} left."],
    "bunker": ["Bunker's gone. {n} left.", "Scratch one bunker. {n} to go."],
    "won": ["That's it, commander. Well walked.", "Mission done. Kettle's on."],
    "lost": ["It's over. Everybody out!", "She won't get up again. I'm sorry, commander."],
}
MOODS = {"wave": "calm", "rival": "scared", "hurt": "scared", "down": "scared", "base": "angry", "won": "happy",
         "lost": "sad", "up": "happy"}
PRIORITY = {"wave": 2, "bomber": 3, "siege": 3, "rival": 4, "clear": 2, "hot": 2, "hurt": 3, "down": 5, "up": 4,
            "base": 3, "mark": 3, "bunker": 3, "won": 6, "lost": 6}


class TitanWar(stages.Stages):
    """A titan game (see the module doc): frame(f) each frame, False once it stops."""

    KIND = "mission"
    PAD = {"rt": ("@fire", "Fire"), "a": ("@fire", ""), "x": ("@salvo", "Missiles"), "lt": ("@stomp", "Stomp"),
           "y": ("@view", "View"), "b": ("@stand", "Stand up"), "select": ("p", "Pause"), "start": ("Escape", "Menu")}
    BACK = (0.04, 0.05, 0.06, 1)

    def settings(self):
        return titan.settings(self.project)

    def list(self):
        return self.st["missions"]

    def setup(self):
        self.menu_btn = self.button((0.50, 0.0, 0.60, 0.12), "menu")
        self.levers = titan_play.Levers(self.stick, self.button)
        self.battle = self.field = None
        self.deck_game, self.deck_project, self.deck_made = None, None, {}   # aboard: a maker Game on its decks
        self.radio, self.crew = talk.Radio(gap=9.0, priority=PRIORITY), None
        self.wind, self.view_k, self.warned = None, 0, False

    @property
    def titan(self):
        """The titan of the mission being played."""
        return titan.mission(self.st, self.index)["titan"]

    # ------------------------------------------------------------------ making a mission
    def build(self):
        spec = titan.mission(self.st, self.index)
        battle = titan.Battle(spec)
        if not self.editor:
            battle.ask = prizes.death
        return titan_view.Field(battle, spec["sky"], spec["weather"], seed=int(spec["seed"])).build()

    def begin(self, made, state):
        from procibattle import voices
        self.stopped()
        self.field, self.battle = made, made.b
        self.field.view_k = self.view_k                 # the view chosen last mission
        self.warned, self.ended = False, False
        if state is not None:
            self.battle.restore(state)
        self.radio.mode = "speak" if self.st.get("radio", True) else "off"
        if self.crew is None:
            s = int(self.st["seed"])
            self.crew = voices.Barks(voices.voice("woman" if s % 2 else "man", s), voices.Language(s, style="bright"),
                                     BRIDGE, True, MOODS, s)
        self.wind = self.loop("amb_wind", 0.8, 0.2)

    @staticmethod
    def loop(name, pitch, volume):
        from andopy_gui import procgen
        try:
            return procgen.play(name, volume, pitch, loop=True)
        except Exception:  # noqa: BLE001  no sound here
            return None

    def begun(self, spec):
        self.opening(spec, f"{spec['name']}: {titan.GOAL_NAMES[spec['goal']].lower()}.")
        self.scripts.call("on_mission", self, spec)
        if spec["decks"]:
            self.board()

    def stopped(self):
        if self.wind is not None:
            self.wind.stop()
        self.wind = None
        self.radio.stop()

    @property
    def over(self):
        return self.battle is not None and self.battle.over is not None and self.ended

    def note(self):
        return f"{len(self.stars)} of {len(self.list())} missions won"

    def snapshot(self):
        return None if self.battle is None or self.battle.over else self.battle.snapshot()

    def fits(self, k, state):
        return state.get("key") == titan.key(titan.mission(self.st, k))

    # ------------------------------------------------------------------ aboard
    @property
    def aboard(self):
        return self.deck_game is not None

    def board(self):
        """Off to walk the decks, from beside the command chair."""
        seed = int(self.st["seed"])
        if self.deck_project is None or self.deck_project[0] != (self.titan, seed):
            self.deck_project, self.deck_made = ((self.titan, seed), titan_play.aboard_project(self.titan, seed)), {}
        for region in self._mine:
            region.enabled = False
        self.deck_game = runtime.Game(self.deck_project[1], self.view, self.ui, level=0, editor=True,
                                      prepared=self.deck_made)
        self.deck_made = self.deck_game.prepared
        self.deck_game.on_seat = lambda seat: self.sit()

    def sit(self):
        """In the command chair: the titan is yours."""
        if self.deck_game is not None:
            self.deck_game.finish()
            self.deck_game = None
        self.keys.lock_wanted = False
        self.say("You have the titan.", 3.0)

    def frame(self, f):
        if self.deck_game is None:
            return super().frame(f)
        if not self.deck_game.frame(f) and self.deck_game is not None:       # Esc on the decks: the menu
            self.sit()
            self.menu_open = True
        return self.running

    def finish(self):
        if self.deck_game is not None:
            self.deck_game.finish()
            self.deck_game = None
        super().finish()

    # ------------------------------------------------------------------ at the levers
    def bridge(self, event, answer=False, rest=None, **words):
        """Somebody on the bridge says something about event."""
        self.radio.say(self.crew, event, "Bridge", answer, rest=rest, **words)

    def controls(self, dt):
        k, btn = self.keys, self.levers.btn
        if k.tap("p"):
            self.paused = not self.paused
        if k.tap("v", "c") or btn["view"].pressed:
            self.field.next_view()
            self.view_k = self.field.view_k
        if self.menu_btn.pressed:
            self.menu_open = True
        if (k.tap("f") or btn["stand"].pressed) and self.can_stand:
            if self.battle.coming or self.battle.down_t > 0:
                self.say("Not while they're coming at us!", 2.5)
            else:
                self.board()

    @property
    def can_stand(self):
        return bool(self.list()[self.index]["decks"]) and self.battle.over is None

    def step(self, dt):
        b = self.battle
        if not self.held and not self.aboard:
            levers = self.levers.read(self.keys, self.field, self.view) if b.over is None else {}
            b.step(dt, **levers)
            for what, d in self.field.step(dt):
                fn = getattr(self, "_on_" + what, None)
                if fn is not None:
                    fn(d)
            self.radio.update(dt)
            self.scripts.call("on_update", self, dt)
            if b.over and not self.ended:
                self.ended = True
                self.field.view_k = 0                   # seen from outside at the end
                self.bridge(b.over, True)
                if b.over == "won":
                    n = b.stars()
                    self.won(n)
                    self.scripts.call("on_mission_won", self, n)
                    self.play("level_up", 0.7)
                else:
                    self.scripts.call("on_lost", self)
                    self.play("fail", 0.7)
                self.save()
        if self.wind is not None:
            self.wind.volume = 0.0 if self.held else 0.2

    def _on_wave(self, d):
        self.say(f"Wave {d['wave']} of {len(self.battle.waves)}: {d['count']} inbound.", 3.0)
        worst = next((k for k in ("rival", "siege", "bomber") if k in d["foes"]), "wave")
        self.bridge(worst, True, n=d["count"])
        self.scripts.call("on_wave", self, d["wave"])

    def _on_clear(self, d):
        if not d["last"]:
            self.bridge("clear")
        self.scripts.call("on_clear", self, d["wave"])

    def _on_kill(self, d):
        e = d["foe"]
        self.happened("kill", e.kind)
        if e.kind == "rival":
            self.happened("boss", e.kind)
        if e.kind == "bunker":
            left = len(self.battle.alive("bunker"))
            if left:
                self.bridge("bunker", n=left)
        self.scripts.call("on_kill", self, e)

    def _on_overheat(self, d):
        self.say("The guns are too hot", 2.0)
        self.bridge("hot")

    def _on_hurt(self, d):
        if self.battle.hull < 0.5 * self.battle.max_hull and not self.warned:
            self.warned = True
            self.bridge("hurt")
        self.scripts.call("on_hurt", self, d["damage"])

    def _on_down(self, d):
        self.say("The titan is down!" + ("" if d["last"] else " The crew are getting it up."), 5.0)
        if not d["last"]:
            self.bridge("down", True)
        self.scripts.call("on_down", self)

    def _on_up(self, d):
        self.warned = False
        self.bridge("up", True)

    def _on_base_hit(self, d):
        self.bridge("base", rest=20.0)

    def _on_mark(self, d):
        self.happened("quest", "mark")
        if d["left"]:
            self.bridge("mark", True, n=d["left"])
        self.scripts.call("on_mark", self, d["mark"])

    # ------------------------------------------------------------------ the picture
    def draw_world(self, f):
        dt = 0.0 if self.held else min(f.dt, 0.05)
        self.field.draw(f, dt, self.keys.axis(("q",), ("e",)))

    def goal_words(self):
        """The mission's goal as it stands."""
        b = self.battle
        if b.goal == "reach":
            return f"Marks reached: {b.mark} of {len(b.marks)}"
        if b.goal == "destroy":
            n = len(b.alive("bunker"))
            return f"Bunkers left: {n}"
        return f"Wave {b.wave} of {len(b.waves)}" + (f"   ({len(b.coming)} left)" if b.coming else "")

    def hud(self, f):
        b, keys = self.battle, self.keys
        imgui.set_next_window_pos((10, 10))
        imgui.set_next_window_bg_alpha(0.45)
        imgui.begin("##titan", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_inputs | imgui.WindowFlags_.no_saved_settings)
        imgui.text(self.list()[self.index]["name"])
        self.field.panel()
        imgui.text(self.goal_words())
        if not keys.touch and b.time < 25.0:
            stand = "  F stand up" if self.can_stand else ""
            imgui.text_disabled("   ".join(f"{k}: {what.lower()}" for k, what in keys.pads.help()) if keys.pads.active
                                else f"W/S walk  A/D turn  Space fire\nM missiles  X stomp  V view{stand}")
        imgui.end()
        if not self.over:
            self.field.radar(f)
        self.radio.draw(f, (f.width * 0.44, f.height * 0.82), min(f.width * 0.34, 440 * self.pad.scale))
        self.words(f, f.height * 0.2)
        if self.paused:
            size = imgui.calc_text_size("Paused")
            stages.big_text(imgui.get_foreground_draw_list(), (f.width / 2 - size[0], f.height * 0.42),
                            imgui.color_u32(1, 1, 1, 0.95), "Paused", 30 * self.pad.scale)
        if keys.touch and not self.over and not self.menu_open:
            self.levers.draw(() if self.can_stand else ("stand",))
            self.thumb(self.menu_btn, "MENU")

    def ending(self, f):
        b, won = self.battle, self.battle.over == "won"
        self.centred(f, ("Mission done" if won else "The titan has fallen" if b.hull <= 0 else "The place has fallen")
                     + "###end", 420)
        if won:
            stages.star_row(b.stars())
        else:
            imgui.text_wrapped("Keep moving, and let the guns cool between shots. The missiles find what the guns "
                               "can't.")
        imgui.text(f"{b.kills} down in {stages.clock(b.time, 0)}, hull at {b.hull / b.max_hull * 100:.0f}%")
        if won and b.stars() < 3:
            imgui.text_disabled("Three stars: never fall, and keep half the hull"
                                + (" and most of the place." if b.base is not None else "."))
        self.end_buttons(won)
        imgui.end()


def play(project, title=None):
    """Plays a titan project in a window of its own."""
    stages.play(TitanWar, project, title)
