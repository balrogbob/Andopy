"""Tansy Vale Railway: drive trains round four lines made from a seed (procibattle's railroad module for the track, the
signals, the weight of the trains and the timetable; its railway, cockpits and other kits for the art). What's on the
screen, and the controls, are andopy_gui.maker.cab_view, which the Game Maker's railways share.

One lever does it all: up for power, down for the brake, the middle to coast. A train is slow to stop, so shut off
early and brake gently. Stop with the engine at the mark, open the doors, wait for everybody, shut them, and go when
the signal is clear. Whistle for crossings and for sheep. Goods trains pick up wagons from one siding and leave them
in another: past the points, set them, reverse, and back on at a walk. Yard work is a puzzle: put the wagons in order
with as few couplings as you can. Coins buy engines, and a good name opens new lines, from Tansy Vale to Whitefell.

Touch: the lever is down the right-hand side; drag anywhere else to look about; whistle, doors, reverser, points,
uncoupling and the view have buttons of their own, and >> is held to pass the time.
Keys and mouse: W and S move the lever, X lets it go to the middle, E is the doors, Space or H the whistle, R the
reverser, T the points ahead, U uncouples (comma and full stop choose how many), F shovels coal, C changes the view,
Tab is held to pass the time, the mouse looks and its wheel goes nearer or farther, Escape opens the menu.
A gamepad: RT and LT move the lever, A whistles, X doors, B reverser, Y points, RB uncouples, LB the view, up shovels
coal, left and right choose how many, down is held to pass the time, the right stick looks.
"""
import random

from andopy_gui import awards, controls, gl, imgui, procgen, rumble, saves, scene
from andopy_gui.maker import cab_view as V
from procibattle import railroad as R

BADGES = awards.Awards("tansy_vale_railway", [
    awards.Award("first", "Right Away", "Finish a duty", icon="cart"),
    awards.Award("mark", "On the Button", "Stop within half a metre of the mark", icon="confirm"),
    awards.Award("stars", "By the Book", "Finish a duty with three stars", icon="favourite"),
    awards.Award("kinds", "All in a Day's Work", "Do each kind of duty", icon="quest", goal=4),
    awards.Award("sort", "Fly Shunter", "Sort the yard in the fewest moves there are", icon="trophy"),
    awards.Award("sheep", "Shepherd", "Whistle beasts off the line ten times", icon="like", goal=10),
    awards.Award("coal", "Own Fireman", "Finish a steam duty doing your own firing", icon="torch"),
    awards.Award("engines", "Full Shed", "Own every engine", icon="gold", goal=len(R.ENGINES)),
    awards.Award("lines", "The Whole Map", "Open all four lines", icon="map"),
    awards.Award("far", "Hundred Miles", "Drive 160 kilometres", icon="up", goal=160)])

view = gl.window("Tansy Vale Railway")
ui = imgui.Renderer(view)
ctl = controls.Controls(view)
ctl.pads.bind(V.PADS)


class Game(V.CabView):
    def __init__(self):
        super().__init__(view, ctl)
        self.state = "title"            # title, loading, board, play, pause, result
        self.slot = saves.Slot("tansy_vale_railway")
        self.career = self.loader = self.result = self.tab = self.last_kind = None
        self.pay = " (half pay)"

    # -- coming on duty

    def begin(self, career, theme=None):
        self.career = career
        self.go(theme or career.lines[0])

    def go(self, theme):
        """To a line: it's made if it isn't the one we're on."""
        self.day = self.career.day
        self.loader = procgen.Loader(self.lay_out(theme, self.career.line_seed(theme)), R.THEMES[theme]["title"])
        self.then, self.state = self.arrive, "loading"

    def arrive(self):
        """At the duty board."""
        self.state, self.fade, self.shift = "board", 1.0, None
        self.hour, self.weather = 10.0, "clear"
        self.heavens.cut("day")
        self.offers = self.career.offers(self.line)
        if self.opt["music"] and self.tune is None:
            self.tune = procgen.Music("village", 4, volume=0.10)
        self.save()

    def start(self, kind, duty):
        """On duty: the train's made up, then off."""
        self.last_kind = kind
        c = self.career
        self.day, self.corner = c.day, f"day {c.day}"
        livery = c.liveries.get(c.engine)
        shift = R.Shift(self.line, duty, c.engine, livery, seed=c.day, fireman=self.opt["fireman"])
        self.loader = procgen.Loader(self.couple_up(shift, livery), R.DUTIES[kind]["title"])
        self.then, self.state = self.off, "loading"

    def save(self):
        c = self.career
        if c is not None and self.line is not None:
            self.slot.write(dict(career=c.to_dict(), theme=self.line.theme, opt=self.opt),
                            f"day {c.day}, {c.coins} coins, {c.renown} renown")

    # -- what the line says to its game

    def did(self, what, n=1):
        if what == "sheep":
            BADGES.add(what)
        else:
            BADGES.unlock(what)

    def leaving(self):
        free = self.shift.duty.kind == "free"
        if imgui.button("Finish the run" if free else "Give up this duty", (-1, 38)):
            if free:
                BADGES.add("far", self.driven / 1000.0)
            self.stop_sounds()
            self.arrive()

    def finish(self):
        """The duty's over: what it came to."""
        s, c = self.shift, self.career
        res = s.result()
        if self.helped:
            res = dict(res, pay=res["pay"] // 2, renown=res["renown"] // 2, notes=res["notes"]
                       + ["The inspector drove some of the way: half pay"])
        new = c.book(s.duty.kind, self.line.theme, res)
        BADGES.add("far", self.driven / 1000.0)
        if not res["failed"] and s.duty.kind != "free":
            BADGES.unlock("first")
            BADGES.collect("kinds", s.duty.kind)
            if not self.helped:
                if res["stars"] == 3:
                    BADGES.unlock("stars")
                if s.duty.kind == "sort" and s.duty.par and s.moves <= s.duty.par:
                    BADGES.unlock("sort")
                if s.engine.steam and not s.fireman:
                    BADGES.unlock("coal")
        if new:
            self.talk("opened")
            procgen.play("level_up", 0.5)
        if len(c.lines) == len(R.THEMES):
            BADGES.unlock("lines")
        self.result = dict(res, new=new, title=R.DUTIES[s.duty.kind]["title"])
        rumble.stop()
        self.state = "result"
        self.save()

    def title(self, f):
        self.window(f, "Tansy Vale Railway")
        imgui.text_wrapped("Four lines, four engines, and a timetable. Mind the sheep.")
        pick = saves.menu(self.slot, "Sign on")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.opt.update(d.get("opt", {}))
                self.begin(R.Career.from_dict(d["career"]), d["theme"])
        elif pick == "new":
            self.begin(R.Career(random.randrange(1, 10000)))
        self.options()
        BADGES.menu()
        imgui.end()

    def board(self, f):
        """The duty board: what's to be done, engines, lines and options."""
        c = self.career
        self.window(f, f"{self.line.title}, day {c.day}:  {c.coins} coins, {c.renown} renown", 600)
        if imgui.begin_tab_bar("board"):
            for name, page in (("Duties", self.page_duties), ("Engines", self.page_engines),
                               ("Lines", self.page_lines), ("Options", self.page_options)):
                flags = imgui.TabItemFlags_.set_selected if self.tab == name else 0
                if imgui.begin_tab_item(name, None, flags):
                    imgui.begin_child("page", (0, max(120, min(380, f.height - 130))))
                    page(f)
                    imgui.end_child()
                    imgui.end_tab_item()
            self.tab = None
            imgui.end_tab_bar()
        imgui.end()

    def page_duties(self, f):
        c = self.career
        E = R.ENGINES[c.engine]
        for n, (kind, d) in enumerate(self.offers):
            best = c.best.get(f"{self.line.theme} {kind}", 0)
            pay = f"{d.pay} coins" if kind != "free" else ""
            if imgui.button(f"{R.DUTIES[kind]['title']}##{kind}", (150, 38)):
                procgen.play("ui_click", 0.3)
                self.start(kind, d)
            if n == 0:
                imgui.set_item_default_focus()
            imgui.same_line()
            with_ = "the yard's shunter" if kind == "sort" else "the " + E.title[0].lower() + E.title[1:]
            imgui.text_wrapped(f"{d.text} {pay}  {'*' * best}")
            when = "" if kind == "sort" else f" {V.clock(d.hour)}, {V.WEATHER_NAMES[d.weather]}."
            imgui.push_style_color(imgui.Col_.text, (0.62, 0.66, 0.68, 1))
            imgui.text_wrapped(f"{R.DUTIES[kind]['note']}{when} With {with_}.")
            imgui.pop_style_color()

    def page_engines(self, f):
        c = self.career
        for name, E in R.ENGINES.items():
            if name in c.engines:
                if imgui.radio_button(f"{E.title}##{name}", c.engine == name) and c.engine != name:
                    c.engine = name
                    self.offers = c.offers(self.line)
            else:
                imgui.begin_disabled(E.price > c.coins)
                if imgui.button(f"{E.title}: {E.price} coins##{name}", (280, 34)) and c.buy(name):
                    procgen.play("coin", 0.5)
                    BADGES.collect("engines", name)
                    self.offers = c.offers(self.line)
                    self.save()
                imgui.end_disabled()
            imgui.text_disabled(f"      {E.note} {E.power} kW, {E.top * 3.6:.0f} km/h.")
            if name in c.engines and E.steam:
                for i, livery in enumerate(R.LIVERIES):
                    if i:
                        imgui.same_line()
                    if imgui.radio_button(f"{V.LIVERY_NAMES[livery]}##{name}{livery}", c.liveries.get(name) == livery):
                        c.liveries[name] = livery
                        self.cabs.pop(name, None)
        for name in c.engines:
            BADGES.collect("engines", name)

    def page_lines(self, f):
        c = self.career
        for theme, T in R.THEMES.items():
            if theme not in c.lines:
                imgui.text_disabled(f"{T['title']}: opens at {T['price']} renown")
            elif theme == self.line.theme:
                imgui.text(f"{T['title']}: you're here")
            elif imgui.button(f"{T['title']}##{theme}", (220, 36)):
                self.go(theme)
            imgui.text_disabled("      " + T["note"])

    def page_options(self, f):
        self.options()
        imgui.text_wrapped("The game is saved after every duty and every purchase.")
        if imgui.button("Sign off", (-1, 40)):
            self.save()
            self.stop_sounds()
            self.state = "title"

    def result_window(self, f):
        q = self.result
        self.window(f, q["title"])
        if q["failed"]:
            imgui.text_colored((1, 0.5, 0.4, 1), "That's the end of that duty.")
        else:
            imgui.text_colored((1, 0.85, 0.4, 1), "*" * q["stars"] + f"   {q['pay']} coins and {q['renown']} renown")
        for note in q["notes"]:
            imgui.bullet_text(note)
        for theme in q["new"]:
            imgui.text_colored((0.6, 0.9, 0.6, 1), f"{R.THEMES[theme]['title']} would like you to drive there.")
        on = imgui.button("The duty board", (-1, 44))
        imgui.set_item_default_focus()
        if on:
            self.stop_sounds()
            self.arrive()
        imgui.end()

    def draw(self, f):
        dt = min(f.dt, 0.05)
        ctl.update(playing=self.state == "play")
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.10, 0.09, 0.07, 1))
                ctl.end_frame()
                return
            self.then()
        was = self.state
        if was == "play":
            if "escape" in ctl.tapped:
                self.state = "pause"
                rumble.stop()
            else:
                self.play(f, dt)
        self.tick(dt)
        out = self.state in ("board", "play", "pause", "result")
        if out:
            self.draw_world(f, dt)
        else:
            scene.clear((0.10, 0.09, 0.07, 1))
        ui.new_frame(f)
        if out and self.state == "play":
            self.hud(f)
        if out:
            self.curtain(f)
        if was == self.state:                                       # (a key opens or shuts one menu)
            {"title": self.title, "board": self.board, "pause": self.pause,
             "result": self.result_window}.get(self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()


game = Game()
gl.run(view, game.draw)
