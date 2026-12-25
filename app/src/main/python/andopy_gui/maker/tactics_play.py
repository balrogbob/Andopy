"""Plays a tactics project (mode "tactics"): its battles in turn, on a grid, with a band that grows between them.

    from andopy_gui.maker import tactics_play
    game = tactics_play.Skirmishes(project, view, ui)
    gl.run(view, game.frame)

Touch: tap one of yours, then a blue cell to walk there or a foe to go for them; tap a skill to see where it reaches, a
target to see what it would do, and tap again (or DO IT) to do it. Drag to look about, pinch to come closer. Keys and
mouse: point and click, the right button lets go, 1 to 7 the skills, Space does it, Tab the next of yours, U takes a
walk back, X is enough for this one, R ends the turn, W A S D and Q E look about, T shows where they could strike.

Scripts may have these hooks, called with this Skirmishes: on_start(game), on_battle(game, battle) as each begins,
on_round(game, number) as each of your turns begins, on_kill(game, foe, by), on_fallen(game, hero), on_freed(game,
captive), on_chest(game, gold), on_wave(game, foes), on_battle_won(game, stars), on_lost(game), on_update(game, dt),
on_won(game) once every battle is won, and on_save(game) and on_load(game, data). game.battle is the
procibattle.tactics.Battle (units, field, round, heroes(), foes()), game.band the maker.tactics.Band.
game.bring("wolf", (4, 12)) brings somebody in (side=0: on your side), game.tell("Maud", "Quiet, now.") has somebody
say something in the middle of it, game.say(text) puts up a line, and game.flags is a dict that's saved.
"""
import textwrap

from andopy_gui import hud, imgui, procgen, scene
from andopy_gui.maker import stages, tactics, together
from andopy_gui.maker import tactics_view as V
from procibattle import tactics as T


class Screen(V.Fight):
    """The battle on the screen, telling the game what happens."""

    def __init__(self, game):
        super().__init__(game.keys)
        self.game = game

    @property
    def playing(self):
        g = self.game
        return g.state == "play" and not g.menu_open and not g.scene and not g.ended

    @property
    def teach(self):
        return self.game.index == 0 and not self.game.stars

    # with friends: everybody has some of the band, and orders go round (see maker/together.py)
    sent = 0.0

    @property
    def asked(self):
        """Whether an order of mine has yet to come back (if it was lost on the way, not for ever)."""
        return self.game.together and self.sent > self.t - 5.0

    def commander(self, u):
        """The id of whoever commands one of the band."""
        p = self.game.party
        who = p.order_of[[q.id for q in self.b.units if q.side == 0].index(u.id) % len(p.order_of)]
        return who if who in p.here else p.order_of[0]

    def mine(self, u):
        return not self.game.together or self.commander(u) == self.game.party.me

    def owner(self, u):
        return tuple(int(v * 255) for v in self.game.party.colour(self.commander(u))) if self.game.together else None

    def order(self, *cmd):
        if not self.game.together:
            self.obey(cmd)
            return
        if cmd == ("end",):                                     # (mine are done: the turn ends when everybody's are)
            cmd = ("done",)
        self.sent = self.t
        self.game.party.order(cmd)

    def follow(self):
        """Does the next thing somebody has ordered. Whether there was one."""
        got = self.game.party.take()
        if got is None:
            return False
        who, cmd = got
        if who == self.game.party.me:
            self.sent = 0.0
        try:
            if cmd[0] == "over":
                if who == 0:
                    self.obey(("end",))
            elif cmd[0] == "done":
                for u in [u for u in self.b.heroes() if self.commander(u) == who]:
                    self.obey(("rest", u.id))
            elif cmd[0] in ("act", "walk", "undo", "rest"):
                if any(u.id == cmd[1] and self.commander(u) == who for u in self.b.heroes()):
                    self.obey(cmd)
        except together.NONSENSE:
            pass
        return True

    def after(self):
        g, b = self.game, self.b
        if not g.together:
            super().after()
            return
        if b.over or b.side != 0:
            return
        if self.follow():
            return
        if all(u.done for u in b.heroes()):
            if g.party.hosting and not self.asked:
                self.sent = self.t
                g.party.order(("over",))
        elif not self.asked and (self.me is None or self.me.done or not self.me.here or not self.mine(self.me)):
            self.next_one()

    def company(self):
        return [(h["cls"], h["look"]) for h in self.game.band.heroes]

    def menu(self):
        self.game.menu_open = True

    def saved_turn(self):
        self.game.save()

    def settle(self):
        self.game.done()

    def scored(self, what, n=1):
        self.game.happened("quest", what)

    # what scripts and achievements hear of, as it's shown
    def on_round(self, n, side, after=None):
        if side == 0:
            self.game.scripts.call("on_round", self.game, n)
        yield from super().on_round(n, side, after)

    def on_down(self, u, by, after=None):
        g = self.game
        if u.side == 1:
            names = [u.title, u.kind]
            g.happened("kill", names)
            if u.boss:
                g.happened("boss", names)
            g.scripts.call("on_kill", g, u, by)
        else:
            g.scripts.call("on_fallen", g, u)
        yield from super().on_down(u, by, after)

    def on_freed(self, u, c, after=None):
        self.game.happened("quest", "freed")
        self.game.scripts.call("on_freed", self.game, u)
        yield from super().on_freed(u, c, after)

    def on_chest(self, c, gold, after=None):
        self.game.happened("item", "chest")
        self.game.scripts.call("on_chest", self.game, gold)
        yield from super().on_chest(c, gold, after)

    def on_wave(self, units, after=None):
        if units and units[0].side == 0:                        # (friends)
            for u in units:
                self.fig(u)
            self.say(f"{units[0].title} is with you now.", 2.5)
            self.see(self.board.at(units[0].at), True)
            yield from self.wait(0.7)
            return
        self.game.scripts.call("on_wave", self.game, units)
        yield from super().on_wave(units, after)


class Skirmishes(stages.Stages, V.Camp):
    """A tactics game (see the module doc): frame(f) each frame, False once it stops."""

    KIND = "battle"
    PAD, PAD_POINTER = V.BUTTONS, True
    BACK = (0.09, 0.08, 0.07, 1)
    LEVELS = {"easy": "Easy", "normal": "Normal", "hard": "Hard"}

    def settings(self):
        return tactics.settings(self.project)

    def list(self):
        return self.st["battles"]

    def setup(self):
        self.scene, self.ended, self.result, self.got, self.first_words = [], False, None, 0, ""
        self.tab, self.who, self.new, self.at_camp = None, None, [], False
        self.fight = Screen(self)
        self.fight.opt.update(level="normal", speak=bool(self.st["talk"]))
        self.on_touch(self._down, self._move, self._up, name="battle")
        self.new_game()

    def new_game(self):
        self.band = tactics.Band.start(self.st)
        self.scene, self.ended, self.fight.b = [], False, None

    @property
    def battle(self):
        """The procibattle.tactics.Battle being fought, or None."""
        return self.fight.b

    @property
    def shop(self):
        return bool(self.st["shop"])

    # ------------------------------------------------------------------ making a battle
    def build(self):
        spec, kept = self.list()[self.index], self._resumed and self._resumed["state"]
        yield 0.0, "On the road"
        if self.editor or self.together:                        # (somebody trying battle five has fought four)
            self.band = tactics.party(self.st, self.index)
        joined = self.band.join(self.st, self.index)
        b = T.Battle.from_dict(kept["battle"]) if kept else tactics.battle(
            self.st, self.index, self.band, self.fight.opt["level"])
        yield from self.fight.lay_out(b, spec["sky"], spec["weather"])
        return joined

    def begin(self, made, state):
        spec, fight = self.list()[self.index], self.fight
        self.ended, self.result, self.scene = False, None, []
        self.first_words = ""
        fight.quiet()
        fight.job = tactics.job(spec)
        fight.barks.clear()
        fight.frame = self.frame_
        fight.begin_fight()
        self.joined = made
        if state is not None and fight.b.over:                  # (closed between the last blow and the end)
            self.done()

    def begun(self, spec):
        words = spec.get("intro") or (self.st.get("intro") if self.index == 0 else "")
        self.first_words = words or f"{spec['name']}. {self.fight.job['about']}"
        self.say(self.first_words, 7.0)
        self.scene = tactics.spoken(spec["lines"])
        if self.joined and self.index:
            self.scene.append(("", " and ".join(self.joined) + (" has" if len(self.joined) == 1 else " have")
                               + " joined the band."))
        self.scripts.call("on_battle", self, spec)

    def stopped(self):
        self.fight.quiet()

    def finish(self):
        super().finish()
        if self.fight.ready:
            self.fight.clear_up()

    @property
    def over(self):
        return self.ended and not self.scene

    def done(self):
        """The battle is over, and everybody has seen it."""
        if self.ended:
            return
        b, spec = self.fight.b, self.list()[self.index]
        self.ended = True
        won = set(self.stars) | ({spec["name"]} if b.won else set())
        self.result = self.band.finish(b, self.st, len(won))
        self.got = tactics.stars(b, spec) if b.won else 0
        self.happened("battle") if b.won else None
        self.cups.watch(gold=self.band.gold)
        if b.won:
            self.scene = tactics.spoken(spec["after"])
            self.won(self.got)
            self.scripts.call("on_battle_won", self, self.got)
            self.play("quest_complete", 0.5)
        else:
            self.scripts.call("on_lost", self)
        self.save()

    # ------------------------------------------------------------------ saved games
    def note(self):
        return f"{len(self.stars)} of {len(self.list())} battles won, {len(self.band.heroes)} in the band"

    def snapshot(self):
        b = self.fight.b
        if b is None or self.ended:
            return None
        return {"key": tactics.key(self.list()[self.index]), "battle": b.to_dict()}

    def fits(self, k, state):
        return state.get("key") == tactics.key(self.list()[k])

    def save(self):
        if self.started or self.slot is None:
            return super().save()
        d = self.slot.read()                                    # (looking after the band, before the first battle)
        return isinstance(d, dict) and self.slot.write(dict(d, **self.keep()), self.note())

    def keep(self):
        return {"band": self.band.to_dict(), "opt": dict(self.fight.opt)}

    def kept(self, d):
        if d.get("band"):
            self.band = tactics.Band.from_dict(d["band"])
        self.fight.opt.update(d.get("opt") or {})

    # ------------------------------------------------------------------ with friends
    party_turns = True

    def party_more(self, im, choice, hosting):
        names = list(self.LEVELS)
        if choice.get("level") not in names:
            choice["level"] = "normal"
        im.set_next_item_width(-90 * self.pad.scale)
        got, k = im.combo("The foes", names.index(choice["level"]), list(self.LEVELS.values()))
        if got:
            choice["level"] = names[k]

    def party_set(self, choice, who):
        return {"level": choice["level"]}

    def party_check(self, deal):
        if deal["level"] not in self.LEVELS:
            raise ValueError("no such level")
        self.kept_level = getattr(self, "kept_level", None) or self.fight.opt["level"]
        self.fight.opt["level"] = deal["level"]

    def party_out(self, why):
        super().party_out(why)
        self.fight.opt["level"], self.kept_level = getattr(self, "kept_level", None) or "normal", None
        self.new_game()

    # ------------------------------------------------------------------ for scripts
    def say(self, text, seconds=4.0):
        super().say(text, seconds)
        self.fight.say(str(text), seconds)

    def tell(self, who, words):
        """Somebody says something: play waits for it to be read. who: "" for nobody in particular."""
        self.scene.append((str(who), str(words)))

    def bring(self, kind, at, side=1, name=None, level=0, boss=False):
        """Brings a foe (or with side=0, a friend: any foe's kind or a hero's class) in at a cell, or near it. The Unit,
        or None if there's no room."""
        b = self.fight.b
        if b is None or b.over:
            return None
        return b.join(dict(kind=kind, level=level, title=name, boss=boss), tuple(at), side)

    # ------------------------------------------------------------------ playing
    def _down(self, f):
        if not self.scene:
            self.fight.finger_down(f)

    def _move(self, f):
        self.fight.finger_move(f)

    def _up(self, f):
        if f.id in self.fight.fingers:
            self.fight.finger_up(f)
        elif self.scene:
            self.go_on()

    def go_on(self):
        """The next line of what's being said."""
        if self.scene:
            self.scene.pop(0)
            procgen.play("ui_click", 0.25)
            if not self.scene and self.first_words:             # what it's about, once they've done talking
                self.say(self.first_words, 6.0)
                self.first_words = ""

    def look(self, f):
        self.fight.frame = f

    def controls(self, dt):
        if self.scene:
            if self.keys.tap("space", "return", "x"):
                self.go_on()
            return
        if not self.ended:
            self.fight.play(self.frame_, dt)

    def step(self, dt):
        if self.held:
            self.fight.music(dt)
            return
        if self.ended and self.scene and self.keys.tap("space", "return", "x"):
            self.go_on()
        self.fight.step(dt)
        if self.together and self.menu_open and not self.scene and not self.ended:
            self.fight.play(self.frame_, dt)                    # (the others don't wait for a menu)
        self.scripts.call("on_update", self, dt)

    def draw_world(self, f):
        self.fight.draw_fight(f, 0.0 if self.held else min(f.dt, 0.05))

    def hud(self, f):
        if self.ended and not self.scene:
            return
        if self.scene:
            self.speech(f)
        else:
            self.fight.hud(f)

    def speech(self, f):
        """What somebody is saying, along the bottom."""
        who, words = self.scene[0]
        dl, w, h = imgui.get_background_draw_list(), f.width, f.height
        k = max(0.78, min(2.6, min(w, h) / 400))
        size, wide = 16 * k, min(w - 20, 620 * k)
        lines = textwrap.wrap(words, max(16, int((wide - 32 * k) / (size * 0.52))))
        high = (len(lines) * 1.35 + (1.5 if who else 0.2)) * size + 40 * k
        x0, y1 = (w - wide) / 2, h - 14 * k
        y = y1 - high
        dl.add_rect_filled((x0, y), (x0 + wide, y1), hud.col((14, 16, 20), 0.88), 10 * k)
        dl.add_rect((x0, y), (x0 + wide, y1), hud.col((250, 225, 150), 0.5), 10 * k)
        y += 11 * k
        if who:
            hud.text(dl, (x0 + 16 * k, y), (255, 226, 140), who, size)
            y += 1.5 * size
        for line in lines:
            hud.text(dl, (x0 + 16 * k, y), V.WHITE, line, size)
            y += 1.35 * size
        go = "Tap to go on" if self.keys.touch else f"[{self.keys.prompt('space', 'Space')}] to go on"
        hud.text(dl, (x0 + wide - 60 * k, y1 - 20 * k), (180, 185, 185), go, 11.5 * k, centre=True)

    # ------------------------------------------------------------------ the menus
    def _level(self):
        opt = self.fight.opt
        imgui.text("The other side:")
        for name, words in self.LEVELS.items():
            imgui.same_line()
            if imgui.radio_button(words, opt["level"] == name):
                opt["level"] = name
                if self.fight.b is not None and not self.fight.b.over:
                    self.fight.b.level = name
                    self.fight.kept.clear()

    def options(self):
        opt, fight = self.fight.opt, self.fight
        if not self.together:
            self._level()
        for name, words in (("quick", "Quick about it"), ("auto_end", "End the turn when everybody's done"),
                            ("speak", "People say things")):
            _, opt[name] = imgui.checkbox(words, opt[name])
        was = opt["music"]
        _, opt["music"] = imgui.checkbox("Music", was)
        if was and not opt["music"] and fight.tune is not None:
            fight.tune.stop()
            fight.tune = None

    def screens(self, f):
        if not self.menu_open:
            super().screens(f)
            return
        tall = (-1, 36 * self.pad.scale)
        self.centred(f, f"{self.list()[self.index]['name']}###menu", 380)
        imgui.text_wrapped(self.fight.job["about"])
        if not self.ended:
            imgui.text_disabled("Stars: win, with nobody fallen, " + tactics.third_star(self.list()[self.index]))
        if imgui.button("Back to it", tall):
            self.menu_open = False
        if not self.ended and not self.together and imgui.button("Let them fight it out", tall):
            self.fight.auto, self.menu_open = True, False
            self.fight.skill = self.fight.aim = self.fight.go = None
        self.options()
        if self.together:
            self.party_buttons(tall)
        else:
            if imgui.button("Start this battle again", tall):
                self.go(self.index)
            if imgui.button("Back to the editor" if self.editor else "Choose a battle", tall):
                self.leave()
        imgui.end()

    def ending(self, f):
        q, spec = self.result, self.list()[self.index]
        self.centred(f, (f"{spec['name']}: won" if q["won"] else "Not this time") + "###end", 420)
        imgui.text_wrapped(q["reason"])
        if q["won"]:
            stages.star_row(self.got)
            if self.got < 3:
                imgui.text_disabled(f"Three stars: nobody falls, {tactics.third_star(spec)}")
        if self.shop and q["pay"] + q["chests"]:
            imgui.text(f"{q['pay'] + q['chests']} gold" + (f", {q['chests']} of it found" if q["chests"] else ""))
        if q["xp"]:
            imgui.text(f"Experience: {q['xp']} each")
        for name in dict.fromkeys(q["levels"]):
            h = next((h for h in self.band.heroes if h["name"] == name), None)
            if h is not None:
                imgui.text_colored((0.6, 0.9, 0.6, 1), f"{name} is level {h['level']} now"
                                   + (", and can learn something" if self.band.may_learn(h) else ""))
        for name in q["hurt"]:
            imgui.bullet_text(f"{name} has to rest a while")
        for name in q["fallen"]:
            imgui.bullet_text(f"{name} isn't coming back")
        if not self.editor and not self.together and self.camp_open and \
                imgui.button("See to the band", (-1, 40 * self.pad.scale)):
            self.leave()
            self.to_camp()
        self.end_buttons(q["won"])
        imgui.end()

    # ------------------------------------------------------------------ the band, between battles
    @property
    def camp_open(self):
        """Whether there's anything to see to between battles."""
        return self.st["grow"] or self.shop or len(self.band.heroes) > min(int(m["most"]) for m in self.list())

    def due(self):
        return sum(bool(self.band.may_learn(h)) for h in self.band.heroes) if self.st["grow"] else 0

    def to_camp(self):
        self.at_camp, self.tab = True, "Band"
        self.new = self.band.strangers() if self.shop else []

    def leave(self):
        super().leave()
        self.at_camp = False

    def extras(self, f):
        self._level()
        n = self.due()
        if self.camp_open:
            words = "The band" + (f": {self.band.gold} gold" if self.shop else "")
            if imgui.button(words + (f", {n} can learn something" if n else "") + "###band",
                            (-1, 42 * self.pad.scale)):
                self.to_camp()

    def title_screen(self, f):
        if self.state != "stages" or not self.at_camp:
            super().title_screen(f)
            return
        w = self.band
        if not any(h["name"] == self.who for h in w.heroes):
            self.who = w.heroes[0]["name"]
        k = min((i for i in range(len(self.list())) if self.list()[i]["name"] not in self.stars),
                default=len(self.list()) - 1)
        w.places = int(self.list()[k]["most"])                  # (as many as the next battle takes)
        scene.clear(self.BACK)
        self.ui.new_frame(f)
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(520 * self.pad.scale, f.width - 8), f.height - 8))
        imgui.begin(("The band" + (f"    {w.gold} gold" if self.shop else "")) + "###camp", None,
                    imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move | imgui.WindowFlags_.no_resize
                    | imgui.WindowFlags_.no_saved_settings)
        if imgui.button("Done", (-1, 40 * self.pad.scale)) or self.keys.tap("escape"):
            self.at_camp = False
            self.save()
        pages = [("Band", self.page_band)]
        if self.shop:
            pages += [("Fire", self.page_fire), ("Pedlar", self.page_pedlar)]
        if imgui.begin_tab_bar("camp"):
            for name, page in pages:
                flags = imgui.TabItemFlags_.set_selected if self.tab == name else 0
                if imgui.begin_tab_item(name, None, flags):
                    imgui.begin_child("page", (0, 0))
                    page(f)
                    imgui.end_child()
                    imgui.end_tab_item()
            self.tab = None
            imgui.end_tab_bar()
        imgui.end()
        self.ui.render()


def play(project, title=None):
    """Plays a tactics project in a window of its own."""
    stages.play(Skirmishes, project, title)
