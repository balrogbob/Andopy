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

With a friend, on the same Wi-Fi or over the internet (andopy_gui.net, andopy_gui.maker.tactics_together), there are
battles apart from the road: each other's bands, on ground that's as good from either end, or side by side with half the
band each. Both choose who comes and what they've learned. Two can have it out on one device, too, turn and turn about.
"""
import math
import random

import numpy as np
from andopy_gui import awards, controls, gl, hud, imgui, procgen, saves, scene, touch
from andopy_gui.maker import tactics_together, together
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
    awards.Award("friends", "Two Banners", "See a battle through with a friend", icon="party"),
    awards.Award("crown", "Harrowfen's Banner", "Bring down the Harrow Drake", icon="boss")])

view = gl.window("Harrowfen Banner")
ui = imgui.Renderer(view)
pad = touch.layer(view)
ctl = controls.Controls(view, lock=False)
ctl.pads.bind(V.BUTTONS, pointer=True)
tapped = ctl.tapped


# --------------------------------------------------------------------------- the game

class Game(tactics_together.Orders, V.Fight, V.Camp):
    party_turns = True                                          # (orders are taken one at a time: see together.Party)

    def __init__(self):
        super().__init__(ctl)
        self.state = "title"                    # title, loading, camp, fight, pause, result; lobby, muster, after
        self.party = together.Party(self, None, 2, room=("harrowfen/1", "Harrowfen Banner"))
        self.deal, self.bands, self.picks, self.local = None, {}, [], False
        self.slot = saves.Slot("harrowfen_banner")
        self.band = self.loader = self.result = self.tab = self.who = None
        self.opt.update(level="normal", mortal=False)
        self.fade = 0.0

    @property
    def playing(self):
        return self.state == "fight"

    @property
    def teach(self):
        return not self.friendly and self.band.stage == 0

    @property
    def together(self):
        return self.party.on

    @property
    def friendly(self):
        """Whether it's a battle with somebody else, there or here: nothing of the band's own comes of it."""
        return self.party.on or self.local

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
        if self.friendly:
            return
        d = {"band": w.to_dict(), "opt": dict(self.opt)}
        if fight and self.b is not None and not self.b.over:
            d["fight"] = self.b.to_dict()
        where = f"stage {w.stage + 1} of {T.STAGES}" if w.stage < T.STAGES else f"{w.wins} battles won"
        self.slot.write(d, f"{where}, {len(w.heroes)} in the band" + (", mid-battle" if "fight" in d else ""))

    def company(self):
        if self.friendly:
            return []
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
        if self.friendly and self.b.rivals:
            self.say(self.whose(), 4.0)

    # -- with somebody else: each other's bands, or side by side

    MOST = {"against": 4, "beside": 3}                          # how many each brings
    WAYS = {"against": "Against each other", "beside": "Side by side"}

    def party_options(self, im, choice, hosting):
        """What the host chooses in the lobby (or whoever has the device, for two on one)."""
        for key, first, those in (("way", "against", self.WAYS), ("theme", "any", self.GROUNDS),
                                  ("foes", "normal", dict.fromkeys(T.Battle.LEVELS))):
            if choice.get(key) not in those:
                choice[key] = first
        if type(choice.get("level")) is not int or not 1 <= choice["level"] <= 10:
            choice["level"] = 4
        for key, words in self.WAYS.items():
            if im.radio_button(words, choice["way"] == key):
                choice["way"] = key
            im.same_line()
        im.new_line()
        im.set_next_item_width(-110)
        got, k = im.combo("The ground", list(self.GROUNDS).index(choice["theme"]), list(self.GROUNDS.values()))
        if got:
            choice["theme"] = list(self.GROUNDS)[k]
        im.set_next_item_width(-110)
        _, choice["level"] = im.slider_int("Level", choice["level"], 1, 10)
        if choice["way"] == "beside":
            im.text("The other side:")
            for name in T.Battle.LEVELS:
                im.same_line()
                if im.radio_button(name, choice["foes"] == name):
                    choice["foes"] = name

    GROUNDS = {"any": "Anywhere", **{k: v["title"] for k, v in T.THEMES.items()}}

    def party_why(self, choice, here):
        return None if here == 2 else "It takes two."

    def party_deal(self, choice, ids):
        self.party_options_ready(choice)
        theme = choice["theme"] if choice["theme"] != "any" else random.choice(list(T.THEMES))
        return dict(way=choice["way"], theme=theme, level=choice["level"], foes=choice["foes"],
                    kind=random.choice(list(T.KINDS)), gang=random.choice(T.THEMES[theme]["gangs"]),
                    seed=random.randrange(10 ** 6), first=random.randrange(2))

    @staticmethod
    def party_options_ready(choice):
        """Choices nobody has looked at yet."""
        for key, value in (("way", "against"), ("theme", "any"), ("foes", "normal"), ("level", 4)):
            choice.setdefault(key, value)

    def party_take(self, d):
        """What the host has set out, checked."""
        if d["way"] not in self.WAYS or d["theme"] not in T.THEMES or d["foes"] not in T.Battle.LEVELS or \
                d["kind"] not in T.KINDS or d["gang"] not in T.GANGS:
            raise ValueError("no battle like that")
        together.number(d["level"], 1, 10, True), together.number(d["seed"], 0, 10 ** 6, True)
        together.number(d["first"], 0, 1, True)
        self.deal, self.bands = dict(d), {}

    def party_go(self):
        self.muster()

    def party_left(self, who):
        if self.state in ("muster", "loading") or self.b is None or self.b.over:
            self.party_words = f"{self.party.names.get(who, 'Your friend')} has gone."
        elif self.b.rivals:
            self.b.give_up(0 if self.captain(0) == who else 1)
        else:
            self.say(f"{self.party.names.get(who, 'Your friend')} has gone: they're all yours now.", 4.0)

    def party_back(self, who):
        pass

    def party_out(self, why):
        """It's over, for everybody or for us: back to the lobby (which says why, if the room's gone)."""
        self.away("lobby")

    party_words = ""

    def away(self, state):
        """Leaves a battle with somebody else."""
        self.quiet()
        self.b, self.script, self.local, self.our, self.party_words = None, None, False, 0, ""
        self.state = state

    def captain(self, side):
        return self.party.order_of[side ^ self.deal["first"]]

    def whose(self):
        if not self.friendly or not self.b.rivals:
            return super().whose()
        if self.local:
            return f"The {('blue', 'red')[self.b.side]} banner's turn"
        who = self.captain(self.b.side)
        return "Your turn" if who == self.party.me else f"{self.party.names.get(who, 'Somebody')}'s turn"

    def muster(self):
        """Time to choose who comes."""
        own = self.slot.read() if self.slot.exists() else None
        try:
            w = T.Warband.from_dict(own["band"]) if own else T.Warband(1)
            cls = [h["cls"] for h in w.going()]
        except (KeyError, TypeError, ValueError):
            cls = []
        cls = (cls + ["knight", "archer", "mage", "cleric"])[:self.MOST[self.deal["way"]]]
        self.picks, self.state = [{"cls": c, "skills": []} for c in cls], "muster"

    def bring(self):
        """The band that's been chosen is the one."""
        if not self.local:
            self.party.order(("band", self.picks))
            self.bands.setdefault(self.party.me, None)          # (chosen, and on its way)
            return
        self.bands[len(self.bands)] = self.picks
        if len(self.bands) < 2:
            self.muster()

    def mustering(self):
        """Waits for the bands, and sets out when they're all here."""
        if not self.local:
            got = self.party.take()
            if got is not None:
                who, cmd = got
                try:
                    if cmd[0] == "band" and who in self.party.here and not self.bands.get(who):
                        if len(cmd[1]) != self.MOST[self.deal["way"]]:
                            raise ValueError("not as many as there should be")
                        T.company(cmd[1], self.deal["level"])
                        self.bands[who] = cmd[1]
                except together.NONSENSE:
                    pass
        if sum(bool(p) for p in self.bands.values()) == 2:
            self.load(self.take_field(), self.begin_fight, self.WAYS[self.deal["way"]])

    def take_field(self):
        """Makes the battle that's been agreed on."""
        yield 0.0, "On the road"
        d, sides = self.deal, (0, 1) if self.local else (self.captain(0), self.captain(1))
        self.our = 0
        if d["way"] == "against":
            a, b = (self.bands[who] for who in sides)
            band = T.company(a + b, d["level"], d["seed"])
            self.job = dict(kind="rout", theme=d["theme"], level=d["level"], gang=d["gang"], seed=d["seed"], limit=20,
                            title="Two banners", place=T.THEMES[d["theme"]]["title"],
                            about="One field, and room for one banner. Drive the other band off it.")
            b = T.Battle(self.job, band[:len(a)], field=T.Field.even(d["theme"], d["seed"]), rivals=band[len(a):])
            self.our = 0 if self.local or self.captain(0) == self.party.me else 1
        else:
            who = self.party.order_of                           # (every second one is yours)
            band = T.company([p for two in zip(self.bands[who[0]], self.bands[who[1]]) for p in two], d["level"],
                             d["seed"])
            self.job = dict(kind=d["kind"], theme=d["theme"], level=d["level"], gang=d["gang"], seed=d["seed"],
                            title=T.KINDS[d["kind"]]["title"], about=T.KINDS[d["kind"]]["about"],
                            place=T.THEMES[d["theme"]]["title"])
            b = T.Battle(self.job, band, d["foes"])
        yield from self.lay_out(b)

    def on_round(self, n, side, after=None):
        if self.friendly and self.b.rivals and not self.b.over:
            if self.local:                                      # (hand it over: the field turns to face you)
                self.our, self.quarter = side, 2 * side
                self.let_go()
        yield from super().on_round(n, side, after)
        if self.friendly and self.b.rivals and (n > 1 or side) and not self.b.over:
            self.say(self.whose(), 2.0)

    def saved_turn(self):
        self.save(True)

    def scored(self, what, n=1):
        if what == "caught":
            BADGES.unlock("fire")
        else:
            BADGES.add({"behind": "back", "shoved": "push"}[what], n)

    def settle(self):
        b, w = self.b, self.band
        if self.friendly:
            if self.together:
                BADGES.unlock("friends")
            self.state = "after"
            procgen.play("quest_complete" if self.local or self.won else "ui_error", 0.5)
            return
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
        self.manners((("mortal", "The fallen are gone for good"),))

    def manners(self, more=()):
        """The options that change nothing about the battle."""
        for key, words in (("quick", "Quick about it"), ("auto_end", "End the turn when everybody's done"),
                           *more, ("speak", "People say things")):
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
        if imgui.button("With a friend", (-1, 40)):
            self.state = "lobby"
        if imgui.button("Two on this device", (-1, 40)):
            self.state, self.choice = "here", {"way": "against"}
        self.options()
        BADGES.menu()
        imgui.end()

    def lobby(self, f):
        if self.party.draw(f) == "back":
            self.state = "title"

    def here(self, f):
        """Two on one device: what sort of battle."""
        self.window(f, "Two on this device")
        self.choice["way"] = "against"
        imgui.text_wrapped("A band each, and turn and turn about. The field turns round to face whoever's turn it is.")
        imgui.set_next_item_width(-110)
        got, k = imgui.combo("The ground", list(self.GROUNDS).index(self.choice.get("theme", "any")),
                             list(self.GROUNDS.values()))
        if got:
            self.choice["theme"] = list(self.GROUNDS)[k]
        imgui.set_next_item_width(-110)
        _, self.choice["level"] = imgui.slider_int("Level", self.choice.get("level", 4), 1, 10)
        if imgui.button("Choose the bands", (-1, 42)):
            self.party_take(self.party_deal(self.choice, []))
            self.local = True
            self.muster()
        if imgui.button("Back", (-1, 36)):
            self.state = "title"
        imgui.end()

    def muster_window(self, f):
        """Who comes, and what they've learned."""
        who = f"The {('blue', 'red')[len(self.bands) % 2]} banner" if self.local else "Your band"
        self.window(f, f"{who}: level {self.deal['level']}###muster", 480)
        if self.party_words:
            imgui.text_wrapped(self.party_words)
            if self.party.hosting and imgui.button("Back to the lobby", (-1, 42)):
                self.party.to_lobby()
        elif not self.local and self.party.me in self.bands:
            imgui.text_wrapped("Your band's ready. Waiting for theirs.")
        else:
            most, names = T.due(self.deal["level"]), list(T.CLASSES)
            words = f", with {most} {'skill' if most == 1 else 'skills'} each to choose" if most else ""
            imgui.text_wrapped(f"{self.WAYS[self.deal['way']]}, {T.THEMES[self.deal['theme']]['title']}. "
                               f"Bring {len(self.picks)}{words}.")
            high = min(f.height - 170, len(self.picks) * (130 if most else 70))
            imgui.begin_child("who", (0, max(120, high)))
            for n, p in enumerate(self.picks):
                imgui.push_id(n)
                imgui.set_next_item_width(-1)
                got, k = imgui.combo("##class", names.index(p["cls"]), [T.CLASSES[c]["title"] for c in names])
                if got and names[k] != p["cls"]:
                    p.update(cls=names[k], skills=[])
                self.small(T.CLASSES[p["cls"]]["about"])
                for i, s in enumerate(T.CLASSES[p["cls"]]["learns"] if most else ()):
                    if i % 2:
                        imgui.same_line(imgui.get_window_width() * 0.5)
                    _, on = imgui.checkbox(T.SKILLS[s]["title"], s in p["skills"])
                    if imgui.is_item_hovered():
                        imgui.set_tooltip(T.SKILLS[s]["about"])
                    if on and s not in p["skills"]:
                        p["skills"] = (p["skills"] + [s])[-most:]
                    elif not on and s in p["skills"]:
                        p["skills"].remove(s)
                imgui.pop_id()
            imgui.end_child()
            if most and any(len(p["skills"]) < min(most, len(T.CLASSES[p["cls"]]["learns"])) for p in self.picks):
                self.small("What isn't chosen is chosen for them.")
            if imgui.button("These", (-1, 42)):
                procgen.play("ui_confirm", 0.4)
                self.bring()
        if imgui.button("Leave", (-1, 34)):
            self.leave_friends()
        imgui.end()

    def leave_friends(self):
        self.party.leave()
        self.party._over("")
        self.away("title")

    def friends_pause(self, f):
        """The menu, in a battle with somebody else: it goes on behind it."""
        self.window(f, self.job["title"] + "###pause")
        imgui.text_wrapped(self.job["about"])
        go = imgui.button("Back to it", (-1, 42))
        imgui.set_item_default_focus()
        if go or "escape" in tapped:
            self.state = "fight"
        self.manners()
        if self.b.rivals and not self.b.over and imgui.button("Give up the field", (-1, 36)):
            self.state = "fight"
            if self.local:
                self.b.give_up(self.b.side)
            else:
                self.party.order(("give",))
        if imgui.button("Leave", (-1, 36)):
            self.leave_friends()
        imgui.end()

    def after_window(self, f):
        """How a battle with somebody else came out."""
        b = self.b
        if not b.rivals:
            words, good = b.reason, b.won
        elif self.local:
            words, good = f"The {'blue' if b.won else 'red'} banner has the field.", True
        else:
            words, good = "The field is yours." if self.won else "The field is theirs.", self.won
        self.window(f, self.job["title"] + "###after")
        imgui.text_colored((1, 0.85, 0.4, 1) if good else (1, 0.55, 0.4, 1), words)
        if b.rivals and b.reason != "The field's won.":
            imgui.text_wrapped(b.reason)
        imgui.text(f"Rounds: {min(b.round, b.limit or b.round)}")
        for u in sorted((u for u in b.units if u.hero and u.kills), key=lambda u: -u.kills)[:3]:
            whose = f" ({('blue', 'red')[u.side]})" if self.local else " (theirs)" if u.side != self.our else ""
            imgui.bullet_text(f"{u.title}{whose} felled {u.kills}")
        if self.local or self.party.hosting:
            if imgui.button("Another battle", (-1, 44)):
                if self.local:
                    self.away("here")
                else:
                    self.party.to_lobby()
        else:
            self.small("The host can start another.")
        if imgui.button("Leave", (-1, 36)):
            self.leave_friends()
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
        if self.friendly:
            self.friends_pause(f)
            return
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
        if self.party.room is not None:
            self.party.listen()
            if self.party.on:
                self.party.built()                              # (there's nothing to load before the bands are chosen)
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
        if self.state == "muster":
            self.mustering()
        if self.state == "pause" and self.together:             # (they don't wait for a menu)
            self.play(f, dt)
        if self.state != "pause" or self.together:
            self.step(dt)
        else:
            self.music(dt)
        fighting = self.state in ("fight", "pause", "result", "after") and self.b is not None and self.board is not None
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
             "result": self.result_window, "lobby": self.lobby, "here": self.here, "muster": self.muster_window,
             "after": self.after_window}.get(self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()


game = Game()
pad.on_touch(down=game.finger_down, move=game.finger_move, up=game.finger_up, name="field")
gl.run(view, game.draw)
