"""Harrowfen Banner: turn-based tactics with a small warband (procibattle's tactics module for the ground, the fights
and the road; its characters, creatures, forest, frost, swamp, dungeon and medieval kits for the art). The battle's
screen, its people, buttons and controls, is andopy_gui.maker.tactics_view, which the Game Maker's tactics games share;
here are the road, the camp, the menus and the achievements.

Each turn everybody of yours can walk and then do one thing. Nothing is left to luck: what the panel says a blow will
do, it does. Get behind people, get above them, and look at what they're standing in: grass burns, oil barrels go up,
water freezes under frost and carries lightning, and a good shove over a ledge beats any sword. Between fights your
band sits round the fire: choose the next job, what people learn, what they carry, and who comes along.

Touch: tap one of yours, then a blue cell to walk there (UNDO takes it back) or a foe to go for them; tap a skill to
see where it reaches, tap a target to see what it would do, and tap it again, or DO IT. Drag to look about, pinch to
come closer, and the round arrows turn the field.
Keys and mouse: point at things to see what would happen and click to do it; the right button lets go. 1 to 7 are the
skills, Space does what's shown, Tab is the next of yours, U takes a walk back, X is enough for this one, R ends the
turn, W A S D look about, Q and E turn the field, the wheel comes closer, T shows where they could strike, Escape is the
menu.
A gamepad: the left stick points and A is a tap, B lets go, X does what's shown, Y is the next of yours, LB and RB turn
the field, the right stick looks about and the triggers come closer, Select ends the turn.
"""
import math
import random

import numpy as np
from andopy_gui import awards, controls, gl, hud, imgui, procgen, saves, scene, touch
from andopy_gui.maker import tactics_view as V
from procibattle import tactics as T

BADGES = awards.Awards("harrowfen_banner", [
    awards.Award("first", "Under the Banner", "Win a battle", icon="quest"),
    awards.Award("push", "Mind the Step", "Shove ten foes over a ledge or into deep water", icon="down", goal=10),
    awards.Award("back", "Behind You", "Land 25 blows from behind", icon="sword", goal=25),
    awards.Award("fire", "Playing with Fire", "Catch three foes in one burning barrel or fire", icon="torch"),
    awards.Award("whole", "Not a Scratch", "Win a battle with nobody hurt at all", icon="shield"),
    awards.Award("wire", "By a Thread", "Win with one of yours left standing", icon="health"),
    awards.Award("kinds", "All in a Day's Work", "Win every kind of battle", icon="map", goal=len(T.KINDS)),
    awards.Award("folk", "Everybody Home", "Bring ten captives out", icon="key", goal=10),
    awards.Award("master", "Old Hand", "Have somebody reach level eight", icon="level_up"),
    awards.Award("hard", "The Hard Way", "Win a captain's hunt on hard", icon="favourite"),
    awards.Award("crown", "Harrowfen's Banner", "Bring down the Harrow Drake", icon="boss")])

view = gl.window("Harrowfen Banner")
ui = imgui.Renderer(view)
pad = touch.layer(view)
ctl = controls.Controls(view, lock=False)
ctl.pads.bind(V.BUTTONS, pointer=True)
tapped = ctl.tapped


# --------------------------------------------------------------------------- the game

class Game(V.Fight, V.Camp):
    def __init__(self):
        super().__init__(ctl)
        self.state = "title"                                    # title, loading, camp, fight, pause, result
        self.slot = saves.Slot("harrowfen_banner")
        self.band = self.loader = self.result = self.tab = self.who = None
        self.opt.update(level="normal", mortal=False)
        self.fade = 0.0

    @property
    def playing(self):
        return self.state == "fight"

    @property
    def teach(self):
        return self.band.stage == 0

    # -- coming and going

    def begin(self, band, fight=None):
        self.band = band
        self.barks.clear()
        if fight is not None:
            self.resume(fight)
        else:
            self.to_camp()

    def load(self, steps, then, title):
        self.quiet()
        self.loader, self.then, self.state = procgen.Loader(steps, title), then, "loading"

    def to_camp(self):
        self.load(self.pitch(), self.home, "Pitching camp")

    CAMP = ["bbT.T..TbT", "T.b....b.T", "b........b", "T........T", "...,,,,...", "...,,,,...", "b..,,,,..b",
            "..........", "T........b", "b.b....b.T"]

    def pitch(self):
        yield 0.0, "Finding a dry spot"
        self.clear_up()
        self.basics()
        f = T.Field.parse(self.CAMP, None, "meadow")
        self.board = V.Board(f)
        self.board.grid = 0.0
        for part in self.board.make():
            yield 0.1 + 0.4 * part, "Finding a dry spot"
        self.fire_ = procgen.Static(procgen.build("forest/camp", "campfire", 1))
        self.tent = procgen.Static(procgen.build("forest/camp", "tent", 1))
        for n, h in enumerate(self.band.heroes):
            yield 0.5 + 0.45 * n / len(self.band.heroes), "Putting the kettle on"
            V.rig(V.looks_like(h["cls"], h["look"]))
        if "camp" not in self.skies:
            self.skies["camp"] = procgen.Sky("dusk", 3)
        yield 1.0, "Ready"

    def home(self):
        self.state, self.fade, self.b, self.job = "camp", 1.0, None, None
        self.jobs, self.new = self.band.offers(), self.band.strangers()
        self.who = self.who if any(h["name"] == self.who for h in self.band.heroes) else self.band.heroes[0]["name"]
        self.look, self.want = np.array([0.0, 0.6, 0.0]), np.array([0.0, 0.6, 0.0])
        self.fx.live.clear()
        self.fx.spawn("fire", (0.0, 0.25, 0.0), 1.3, hold=1e9, anchor=0.05)
        self.fx.spawn("smoke", (0.0, 1.6, 0.0), 1.2, hold=1e9, color=(0.8, 0.8, 0.8, 0.25))
        if self.opt["music"]:
            self.tune = procgen.Music("tavern", 9, volume=0.12)
        self.air = procgen.play("amb_fire", 0.35, loop=True)
        self.save()

    def save(self, fight=False):
        w = self.band
        d = {"band": w.to_dict(), "opt": dict(self.opt)}
        if fight and self.b is not None and not self.b.over:
            d["fight"] = self.b.to_dict()
        where = f"stage {w.stage + 1} of {T.STAGES}" if w.stage < T.STAGES else f"{w.wins} battles won"
        self.slot.write(d, f"{where}, {len(w.heroes)} in the band" + (", mid-battle" if "fight" in d else ""))

    def company(self):
        return [(h["cls"], h["look"]) for h in self.band.heroes]

    def set_out(self, job):
        self.job = job
        self.load(self.march(job), self.begin_fight, f"{job['title']}, {job['place']}")

    def resume(self, d):
        self.job = d["mission"]
        self.load(self.march(self.job, d), self.begin_fight, f"{self.job['title']}, {self.job['place']}")

    def march(self, job, saved=None):
        yield 0.0, "On the road"
        b = T.Battle.from_dict(saved) if saved else self.band.battle(job, self.opt["level"])
        yield from self.lay_out(b)

    def begin_fight(self):
        self.state, self.fade = "fight", 1.0
        super().begin_fight()

    def saved_turn(self):
        self.save(True)

    def scored(self, what, n=1):
        if what == "caught":
            BADGES.unlock("fire")
        else:
            BADGES.add({"behind": "back", "shoved": "push"}[what], n)

    def settle(self):
        b, w = self.b, self.band
        if b.won:
            BADGES.unlock("first")
            BADGES.collect("kinds", b.kind)
            if b.saved:
                BADGES.add("folk", b.saved)
            ours = [u for u in b.units if u.hero]
            if all(u.hp == u.full for u in ours):
                BADGES.unlock("whole")
            if len(ours) > 2 and sum(not u.down for u in ours) == 1:
                BADGES.unlock("wire")
            if b.kind == "hunt" and b.level == "hard":
                BADGES.unlock("hard")
        w.mortal = self.opt["mortal"]
        self.result = w.settle(b)
        if self.result["crowned"]:
            BADGES.unlock("crown")
        if any(h["level"] >= 8 for h in w.heroes):
            BADGES.unlock("master")
        self.state = "result"
        if b.won:
            procgen.play("quest_complete", 0.5)
        self.save()

    def menu(self):
        self.state = "pause"

    # -- drawing

    def draw_camp(self, f, dt):
        r = procgen.renderer()
        tall = f.width < f.height
        self.yaw = self.t * 2.0
        a = math.radians(self.yaw)
        side = np.array([math.cos(a), 0, -math.sin(a)])
        aim = self.look + (np.array([0, -1.9, 0]) if tall else side * -2.4 + np.array([0, 0.5, 0]))
        self.stand(aim, a, 17.0, 12.5 if tall else 10.0)
        sky = self.skies["camp"]
        L = self.lights(sky, self.board)
        L.fog_near, L.fog_far = 16.0, 34.0
        L.ambient = tuple(c * 0.9 for c in L.ambient)
        L.sun = tuple(c * 0.45 for c in L.sun)
        glow = 1.0 + 0.12 * math.sin(self.t * 9) + 0.08 * math.sin(self.t * 23)
        L.points = [((0.0, 1.3, 0.0), (2.6 * glow, 1.35 * glow, 0.5 * glow), 8.5)]
        scene.clear((*L.fog, 1))
        r.lights = L
        r.begin(self.cam, f)
        sky.draw(r)
        self.board.draw(r, self.t, self.ahead)
        self.fire_.draw(r, procgen.yaw_matrix(0, 0, 0, 20, 0.9))
        for n, (x, z, turn) in enumerate(((-5.0, 3.6, 125), (4.9, 3.9, 230))):
            self.tent.draw(r, procgen.yaw_matrix(x, 0, z, turn))
        people = [(V.looks_like(h["cls"], h["look"]), h) for h in self.band.heroes]
        spots, colours = [], []
        for n, (k, h) in enumerate(people):
            a = 2 * math.pi * (n + 0.5) / len(people)
            x, z = 2.5 * math.sin(a), 2.5 * math.cos(a)
            chosen = h["name"] == self.who and self.tab_now == "Band"
            V.rig(k).draw(r, procgen.yaw_matrix(x, 0, z, math.degrees(a) + 180), clip="idle", time=self.t + n * 0.7,
                        tint=(1.25, 1.2, 1.05, 1) if chosen else (1, 1, 1, 1))
            spots += [self.tile((x, 0.03, z), 0.8)]
            colours += [(0, 0, 0, 0.45)]
            if chosen:
                spots += [self.tile((x, 0.05, z), 1.0)]
                colours += [(1.0, 0.85, 0.4, 0.9)]
        frames = [V.RING if c[3] > 0.5 else V.SOFT for c in colours]
        r.quads(self.marks, spots, frames, colours)
        self.fx.draw(r)
        r.end()

    # -- the menus

    def window(self, f, title, width=460, x=0.5, y=0.5, height=0):
        imgui.set_next_window_pos((f.width * x, f.height * y), imgui.Cond_.always, (x, y))
        imgui.set_next_window_size((min(width, f.width - 12), height))
        imgui.set_next_window_size_constraints((100, 0), (f.width, f.height - 8))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)

    def options(self):
        imgui.text("The other side:")
        for name in T.Battle.LEVELS:
            imgui.same_line()
            if imgui.radio_button(name, self.opt["level"] == name):
                self.opt["level"] = name
                if self.b is not None and not self.b.over:
                    self.b.level = name
                    self.kept.clear()
        for key, words in (("quick", "Quick about it"), ("auto_end", "End the turn when everybody's done"),
                           ("mortal", "The fallen are gone for good"), ("speak", "People say things")):
            _, self.opt[key] = imgui.checkbox(words, self.opt[key])
        was = self.opt["music"]
        _, self.opt["music"] = imgui.checkbox("Music", was)
        if was and not self.opt["music"] and self.tune is not None:
            self.tune.stop()
            self.tune = None
        controls.option(ctl)

    def title(self, f):
        self.window(f, "Harrowfen Banner")
        imgui.text_wrapped("Four people, one patched banner, and a drake on the old kings' seat. It's a long road to "
                           "Harrowfen, and everybody on it wants something.")
        pick = saves.menu(self.slot, "Raise the banner")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.opt.update(d.get("opt", {}))
                self.begin(T.Warband.from_dict(d["band"]), d.get("fight"))
        elif pick == "new":
            self.begin(T.Warband(random.randrange(1, 100000)))
        self.options()
        BADGES.menu()
        imgui.end()

    tab_now = "Road"

    def camp(self, f):
        w, tall = self.band, f.width < f.height
        act = T.ACTS[w.act()] if w.stage < T.STAGES else "Beyond Harrowfen"
        title = f"{act}    {w.gold} gold###camp"
        if tall:
            self.window(f, title, f.width - 12, 0.5, 1.0, f.height * 0.60)
        else:
            self.window(f, title, max(390, f.width * 0.50), 1.0, 0.5, f.height - 12)
        if imgui.begin_tab_bar("camp"):
            for name, page in (("Road", self.page_road), ("Band", self.page_band), ("Fire", self.page_fire),
                               ("Pedlar", self.page_pedlar), ("Options", self.page_options)):
                flags = imgui.TabItemFlags_.set_selected if self.tab == name else 0
                due = name == "Band" and any(w.may_learn(h) for h in w.heroes)
                if imgui.begin_tab_item(f"{name}{' !' if due else ''}###{name}", None, flags):
                    self.tab_now = name
                    imgui.begin_child("page", (0, 0))
                    page(f)
                    imgui.end_child()
                    imgui.end_tab_item()
            self.tab = None
            imgui.end_tab_bar()
        imgui.end()

    def page_road(self, f):
        w = self.band
        if w.stage < T.STAGES:
            imgui.progress_bar(w.stage / T.STAGES, (-1, 0), f"{w.stage} of {T.STAGES} on the way to Harrowfen")
        elif w.crowned:
            imgui.text_wrapped("The banner flies over Harrowfen. There's always another road.")
        going = w.going()
        self.small("Going: " + ", ".join(h["name"] for h in going) + f"  ({len(going)} of up to {w.most})")
        for n, job in enumerate(self.jobs):
            imgui.push_id(n)
            if imgui.button(f"{job['title']}: {job['pay']} gold", (-1, 44)):
                procgen.play("ui_confirm", 0.4)
                self.set_out(job)
            if n == 0:
                imgui.set_item_default_focus()
            imgui.text_wrapped(job["about"])
            who = {"goblins": "goblins and their kin", "outlaws": "outlaws", "dead": "the restless dead",
                   "wild": "whatever lives there"}[job["gang"]]
            self.small(f"{job['place']}, against {who}. Level {job['level']}.")
            imgui.pop_id()

    def page_options(self, f):
        self.options()
        w = self.band
        imgui.text_wrapped(f"Battles won {w.wins}, lost {w.losses}, and foes felled {w.felled}.")
        self.small("The band is saved in camp, and a battle at the start of each of your turns.")
        if imgui.button("Turn in for the night", (-1, 40)):
            self.save()
            self.quiet()
            self.state = "title"

    def pause(self, f):
        self.window(f, self.job["title"] + "###pause")
        imgui.text_wrapped(self.job["about"])
        go = imgui.button("Back to it", (-1, 42))
        imgui.set_item_default_focus()
        if go or "escape" in tapped:
            self.state = "fight"
        if imgui.button("Let them fight it out", (-1, 36)):
            self.auto, self.state = True, "fight"
            self.skill = self.aim = self.go = None
        self.options()
        if imgui.button("Save, and leave it for now", (-1, 36)):
            if self.b.side == 0 and not self.busy:              # (else it's as it was when your turn began)
                self.save(True)
            self.quiet()
            self.state = "title"
        if imgui.button("Call them back: it's lost", (-1, 36)):
            self.b.give_up()
            self.script = None
            self.b.pop_events()
            self.settle()
        imgui.end()

    def result_window(self, f):
        q = self.result
        self.window(f, self.job["title"] + "###result")
        imgui.text_colored((1, 0.85, 0.4, 1) if q["won"] else (1, 0.55, 0.4, 1), q["reason"])
        if q["pay"]:
            imgui.text(f"Pay: {q['pay']} gold")
        if q["chests"]:
            imgui.text(f"Found: {q['chests']} gold")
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
        if q["crowned"]:
            imgui.text_wrapped("The drake is dead, and the banner goes up over Harrowfen. Nobody quite knows what to "
                               "do next, so somebody puts the kettle on.")
        on = imgui.button("Back to camp", (-1, 44))
        imgui.set_item_default_focus()
        if on:
            self.to_camp()
        imgui.end()

    # -- each frame

    def draw(self, f):
        dt = min(f.dt, 0.05)
        self.frame = f
        ctl.update(playing=self.state == "fight")
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.09, 0.08, 0.07, 1))
                ctl.end_frame()
                return
            self.then()
        was = self.state
        self.fade = max(0.0, self.fade - dt * 1.6)
        if self.state == "fight":
            if tapped & {"escape", "p"}:
                self.menu()
            else:
                self.play(f, dt)
        if self.state != "pause":
            self.step(dt)
        else:
            self.music(dt)
        fighting = self.state in ("fight", "pause", "result") and self.b is not None and self.board is not None
        if fighting:
            self.draw_fight(f, dt if self.state != "pause" else 0.0)
        elif self.state == "camp":
            self.draw_camp(f, dt)
        else:
            scene.clear((0.09, 0.08, 0.07, 1))
        ui.new_frame(f)
        if self.state == "fight":
            self.hud(f)
        if (fighting or self.state == "camp") and self.fade > 0:
            imgui.get_background_draw_list().add_rect_filled((0, 0), (f.width, f.height),
                                                             hud.col((12, 11, 10), self.fade))
        if was == self.state:                                   # (a key opens or shuts one menu)
            {"title": self.title, "camp": self.camp, "pause": self.pause,
             "result": self.result_window}.get(self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()


game = Game()
pad.on_touch(down=game.finger_down, move=game.finger_move, up=game.finger_up, name="field")
gl.run(view, game.draw)
