"""A whole strategy match on the screen: loading, play, the pause window, the verdict, and playing with friends. The
example Skarnfall and the Game Maker's strategy games put their own menus round this.

    m = Match(view, ctl, name="Skarnfall", room=("skarnfall/1", "Skarnfall"))
    m.begin(world, title="The Lost Shift")  # or m.begin(skirmish(plan)): plan is plain data, see skirmish()
    m.each(f, ui, dt)                       # each frame, while m.state isn't "": draws everything
    m.ended(world, how)                     # yours: "won", "lost" or "left", once
    m.closed(how)                           # yours: the player has gone back ("again", "next" or "back")

With friends (up to four) everybody's device works the same battle, and only commands go between them: the host puts
all of them in one row (maker/together.py), and a word in the row every fifth of a second says how far to go. A device
that comes to something else, which it never should, is given the host's battle whole.
"""
import base64
import collections
import json
import math
import random
import zlib

from andopy_gui import hud as hudkit
from andopy_gui import imgui, pausing, procgen
from andopy_gui.maker import together, war_view
from procibattle import warfield, warfront
from procibattle.warfront import DT, FACTIONS
from procibattle.warmind import LEVELS, Mind

BACK = (0.03, 0.04, 0.06, 1)
GO = 2  # steps of the battle in each of the host's words to go on
SIZES = {"small": (56, 72), "middling": (72, 96), "large": (96, 120)}  # for two sides, and for more
THEMES = {"rust": "Rust canyon", "glacier": "Glacier", "verdant": "Green marsh", "ash": "Ash plain", "deck": "Old deck"}
TEAMS = {"allies": "Friends against the computer", "each": "Everyone for themselves"}
SPEEDS = {"gentle": 0.75, "normal": 1.0, "quick": 1.35}
HOW_TOUCH = (
    "Tap a unit or a building to choose it; tap where they should go, what they should fight or what they should "
    "gather. Drag moves the field and a pinch zooms. Rest a finger and drag, or use the box button, to choose "
    "many; twice on one chooses all of its kind. Hold a number to make a group. Buttons show what they're for "
    "while they're held.")
HOW_KEYS = (
    "Left click or drag a box chooses, and right click gives the order. The letters are the buttons of the card, "
    "as they lie on the keyboard. Shift gives orders one after another. Control and a number make a group, and the "
    "number chooses it. F1 is idle hands, F2 the army, H home, Space the last alarm. The arrows and the middle "
    "button move the field, and the wheel zooms.")


def skirmish(plan):
    """A world from a plan of plain data: field (a seed), size, theme, seed, and sides ([{people, name, ai, team}]).
    Raises ValueError and the like for nonsense."""
    num = together.number
    sides = []
    for s in plan["sides"]:
        if s["people"] not in FACTIONS or s.get("ai") not in (None, *LEVELS):
            raise ValueError("no such side")
        sides.append(
            dict(people=s["people"], ai=s.get("ai"), team=num(s["team"], 0, 3, True),
                 name=str(s.get("name") or "")[:24] or None, start=len(sides)))
    if not 2 <= len(sides) <= 4 or len({s["team"] for s in sides}) < 2:
        raise ValueError("2 to 4 sides, on 2 teams at least")
    if isinstance(plan.get("text"), str):  # (a map that's been drawn)
        field = warfield.parse(plan["text"])
    else:
        field = warfield.generate(num(plan["field"], 0, 10**9, True), len(sides), num(plan["size"], 56, 144, True),
                                  plan["theme"])
    if len(field.starts) < len(sides):
        raise ValueError("there's no room for so many")
    return warfront.World(field, sides, seed=num(plan["seed"], 0, 10**9, True))


class Match(war_view.WarView):

    def __init__(self, view, ctl, name="Battle", room=None, awards=None, ppc=None, colours=None, own=None):
        """own: for a game that has menus and a party of its own (maker/strategy_play.py): see WarView."""
        super().__init__(view, ctl, ppc, colours, *([own] if own else []))
        self.name, self.awards = name, awards
        self.state = ""  # "", loading, waiting (for friends), play, over
        self.loader = None
        self.title, self.more_buttons = name, ()
        self.after = 0.0
        self.told_end = self.resumed = False
        self.pause = None if own else pausing.Pause(ctl, area=(0.93, 0.0, 1.0, 0.1), how=self.how,
                                                    leave="Leave the battle", lost=self.lost, awards=awards,
                                                    more=self.options)
        self.party = None if room is None else together.Party(self, None, 4, room)
        self.fresh()
        self.frame_t, self.watch = 0.0, None

    def how(self):
        return HOW_KEYS if self.ctl.mouse else HOW_TOUCH

    def lost(self):
        return "Your side is the computer's from then on." if self.friends else ""

    @property
    def friends(self):
        """Whether it's played with others."""
        return self.party is not None and self.party.on

    # ------------------------------------------------------------------------------------------- beginning

    def begin(self, world, me=0, title="", resumed=False, more=()):
        """Loads a battle, and plays it. more: buttons for the verdict: [(id, text, when won only), ...]."""
        self.stop()
        self.pause.close()
        self.title, self.resumed, self.more_buttons = title or self.name, resumed, more
        self.fresh()
        self.told_end, self.after = False, 0.0
        self.loader = procgen.Loader(self.lay_out(world, me), self.title)
        self.state = "loading"

    def fresh(self):
        """Forgets what friends have said: another battle's coming."""
        self.row, self.sums, self.mend = collections.deque(), {}, None
        self.spoken, self.wants, self.said_marks, self.at = 0, set(), [], 0

    def _loaded(self):
        self.arrive(self.resumed)
        self.state = "play"
        if self.friends:
            self.state = "waiting"
            self.party.built()

    # ------------------------------------------------------------------------------------------- each frame

    def each(self, f, ui, dt):
        """All of a frame but the controls' own update and end_frame."""
        if self.party is not None:
            self.party.listen()
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, BACK)
                return
            self._loaded()
        if not self.state:
            return
        self.step_frame(dt)
        self.draw_world(f, dt)
        ui.new_frame(f)
        self.windows(f)
        ui.render()

    def step_frame(self, dt):
        w = self.w
        playing = self.state == "play" and not w.over
        stopped = playing and self.pause.step("p" in self.ctl.tapped or not (self.arm or self.building or self.chosen))
        if playing and not stopped and "escape" in self.ctl.tapped:
            self.cancel()
        if self.friends:
            self.follow(dt)
        self.play(dt, playing and not stopped)
        if stopped and self.friends:
            self.turn(dt)
        if w.over:
            self.after += dt
            if not self.told_end:
                self.told_end = True
                self.pause.close()
                self.ended(w, "won" if self.won else "lost")

    @property
    def won(self):
        return self.w.over and self.w.won == self.side.team

    def windows(self, f):
        if self.state == "waiting":
            self._note(f, "Waiting for everybody...")
        self.hud(f)
        if self.w.over:
            if self.after > 2.5:
                self.verdict(f)
        elif self.state == "play" and self.pause.window(f) == "leave":
            self.quit("left")
        elif self.state == "play" and self.side.out:
            self._note(f, "Your base is gone. The battle goes on.")

    def _note(self, f, text):
        hudkit.text(imgui.get_background_draw_list(), (f.width / 2, f.height * 0.3), (250, 240, 210), text,
                    22 * self.ctl.pad.scale, True)

    def options(self):
        """What the pause window has for the battle."""
        names = {"speak": "Voices and words", "text": "Words only", "off": "Neither"}
        imgui.text("Voices")
        for k, text in names.items():
            imgui.same_line()
            if imgui.radio_button(f"{text}###voice{k}", self.voice_mode == k):
                self.voice_mode = k
                if self.sound is not None:
                    self.sound.radio.mode = k
                self.chose()
        hit, on = imgui.checkbox("Music", self.music_on)
        if hit:
            self.music_on = on
            if self.sound is not None:
                self.sound.music_to(on)
            self.chose()
        imgui.same_line()
        hit, v = imgui.slider_float("Sounds", self.volume, 0.0, 1.0)
        if hit:
            self.volume = v
            if self.sound is not None:
                self.sound.volume = v
            self.chose()
        if not self.friends:
            imgui.text("Speed")
            for k, v in SPEEDS.items():
                imgui.same_line()
                if imgui.radio_button(f"{k.capitalize()}###speed{k}", self.speed == v):
                    self.speed = v

    def chose(self):
        """An option's been changed: for a game that keeps them."""

    def verdict(self, f):
        """How it went, and what next."""
        w, s = self.w, self.ctl.pad.scale
        em = imgui.get_font_size()
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(em * 36, f.width * 0.95), 0))
        imgui.set_next_window_size_constraints((0, 0), (f.width, f.height * 0.96))
        imgui.begin(f"{self.title}###verdict", None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)
        imgui.push_font(None, em * 1.6)
        imgui.text_colored((0.55, 1.0, 0.6, 1.0) if self.won else (1.0, 0.55, 0.45, 1.0),
                           "Victory" if self.won else "Defeat")
        imgui.pop_font()
        imgui.text_disabled(f"after {war_view.clock(w.time)}")
        for g in w.goals:
            imgui.text_wrapped(("Done: " if g.get("done") else "Not done: ") + g["text"])
        self.tally()
        out = None
        if self.friends:
            if imgui.button("Back to the lobby" if self.party.hosting else "Leave", (-1, 44 * s)):
                self.party.to_lobby()
        else:
            for id, text, only in self.more_buttons:
                if (self.won or not only) and imgui.button(f"{text}###{id}", (-1, 44 * s)):
                    out = id
            if imgui.button("Back", (-1, 44 * s)):
                out = "back"
        imgui.end()
        if out:
            self.quit(out)

    def tally(self):
        """A table of what everybody has done, in the window that's open."""
        w = self.w
        cols = [("Ore", "ore"), ("Gas", "gas"), ("Made", "made"), ("Lost", "lost"), ("Beaten", "killed"),
                ("Razed", "razed")]
        if imgui.begin_table("tally", len(cols) + 1, imgui.TableFlags_.row_bg | imgui.TableFlags_.sizing_stretch_prop):
            imgui.table_setup_column("Side")
            for text, _ in cols:
                imgui.table_setup_column(text)
            imgui.table_headers_row()
            for side in w.sides:
                imgui.table_next_row()
                imgui.table_next_column()
                imgui.text_colored((*self.scene.colour(side.index)[:3], 1.0), side.name)
                for _, k in cols:
                    imgui.table_next_column()
                    imgui.text(str(int(side.tally[k])))
            imgui.end_table()

    def quit(self, how):
        """Out of the battle. how: "left" while it was going on, or a button of the verdict."""
        if self.friends:
            self.party.leave()
            self.party._over("")
            return
        if how == "left":
            self.ended(self.w, how)
        self.stop()
        self.pause.close()
        self.state = ""
        self.closed("back" if how == "left" else how)

    def ended(self, world, how):
        """For the game: it's over (or left)."""

    def closed(self, how):
        """For the game: the player's gone back to it."""

    # ------------------------------------------------------------------------------------------- friends: the lobby

    def party_options(self, im, choice, hosting):
        for k, v in dict(theme="rust", size="middling", rivals=1, level="normal", teams="allies").items():
            choice.setdefault(k, v)
        for label, k, rows in (("Field", "theme", THEMES), ("Size", "size", {k: k.capitalize() for k in SIZES}),
                               ("Teams", "teams", TEAMS), ("Level", "level", {k: k.capitalize() for k in LEVELS})):
            keys = list(rows)
            at = keys.index(choice[k]) if choice[k] in keys else 0
            hit, at = im.combo(label, at, list(rows.values()))
            if hit:
                choice[k] = keys[at]
        hit, n = im.slider_int("The computer's sides", choice["rivals"] if type(choice["rivals"]) is int else 1, 0, 3)
        if hit:
            choice["rivals"] = n

    def party_mine(self, im):
        choice, me = self.party.choice, self.party.me
        im.text("You are")
        for k, v in FACTIONS.items():
            im.same_line()
            if im.radio_button(f"{v['title']}###people{k}", choice.get(f"p{me}", "compact") == k):
                self.party.wish(k)
        for p in self.party.room.people.values():
            if p.id != me:
                im.text_disabled(f"{p.name}: {FACTIONS.get(choice.get(f'p{p.id}'), FACTIONS['compact'])['title']}")

    def party_wish(self, who, what):
        if what in FACTIONS:
            self.party.choice[f"p{who}"] = what

    def party_why(self, choice, people):
        rivals = choice.get("rivals", 1)
        if people + rivals > 4:
            return "Four sides at most: fewer of the computer's"
        if people + rivals < 2 or choice.get("teams") == "allies" and rivals < 1:
            return "There's nobody to fight"
        return None

    def party_deal(self, choice, who):
        sides = [
            dict(people=choice.get(f"p{i}", "compact"), team=0 if choice["teams"] == "allies" else k,
                 name=self.party.room.people[i].name) for k, i in enumerate(who)
        ]
        for k in range(choice["rivals"]):
            people = random.choice(list(FACTIONS))
            team = 1 if choice["teams"] == "allies" else len(sides)
            sides.append(dict(people=people, ai=choice["level"], team=team,
                              name=f"{FACTIONS[people]['title']} {k + 1}"))
        return dict(field=random.randrange(1, 10**6), seed=random.randrange(1, 10**6), theme=choice["theme"],
                    size=SIZES[choice["size"]][len(sides) > 2], sides=sides, who=list(who))

    def party_take(self, deal):
        world = skirmish(deal)
        self.begin(world, deal["who"].index(self.party.me), "With friends")

    def party_go(self):
        self.state = "play"

    def party_heard(self, who, msg):
        num = together.number
        if "mark" in msg and self.party.hosting:  # what somebody's come to, by some step
            t, m = num(msg["mark"][0], 0, 1 << 30, True), msg["mark"][1]
            self.said_marks.append((who, t, m))
        elif "world" in msg and who == 0:
            try:
                d = zlib.decompressobj().decompress(base64.b64decode(msg["world"]), 1 << 25)
            except zlib.error:
                return
            self.mend = num(msg["at"], 0, 1 << 30, True), warfront.restore(json.loads(d))

    def party_left(self, who):
        self.row.append((self._read(), "left", self.seat_of(who)))

    party_turns = True

    def party_back(self, who):
        pass

    def party_out(self, why):
        self.stop()
        self.pause.close()
        self.state = ""
        self.closed(why or "lobby")

    # ------------------------------------------------------------------------------------------- friends: play

    def send(self, cmd):
        if self.quiet:
            return
        if self.friends:
            self.party.order(cmd)
        else:
            super().send(cmd)

    def seat_of(self, who):
        """The side somebody has."""
        return self.party.seat(who)

    def _read(self):
        """How many of the party's orders have been read."""
        return len(self.party.log) - len(self.party.orders)

    def follow(self, dt):
        """What's been told of the battle, put in the row; and the host says how far to go."""
        party = self.party
        if party.hosting and self.state == "play" and not self.w.over:
            due = int(party.time() / (DT * GO)) if party.time() > 0 else 0
            for _ in range(min(5, due - self.spoken)):
                party.order({"go": GO})
                self.spoken += 1
            self.spoken = max(self.spoken, due - 10)  # (after a long sleep it isn't all made up)
        while (got := party.take()) is not None:
            who, cmd = got
            at = self._read()
            if isinstance(cmd, dict) and "go" in cmd:
                if who == 0:
                    self.row.extend([(at, "step", None)] * GO)
            elif who in party.names:
                self.row.append((at, "do", (self.seat_of(who), cmd)))
        if self.mend is not None and self._read() >= self.mend[0]:
            at, world = self.mend
            self.mend = None
            while self.row and self.row[0][0] <= at:
                self.row.popleft()
            self.w = world
            self.scene.start(world, self.me)
            if self.sound is not None:
                self.sound.w = world

    def turn(self, dt):
        if not self.friends:
            super().turn(dt)
            return
        waiting = sum(r[1] == "step" for r in self.row)
        self.acc += dt * (1.0 + max(0, waiting - 4) * 0.12 if waiting < 60 else 20.0)  # (behind: catch up)
        most = 40 if waiting >= 60 else 6
        while self.acc >= DT and most and self.row:
            if self._next():
                self.acc -= DT
                most -= 1
            if self.party.hosting and (self.said_marks or self.wants):
                self._mend()
        self.acc = min(self.acc, DT)

    def _mend(self):
        """The host gives its battle to whoever's has gone wrong, between one of the row's orders and the next."""
        here = self.w.t
        for who, t, m in [s for s in self.said_marks if s[1] <= here]:
            if self.sums.get(t, m) != m and who in self.party.here:
                self.wants.add(who)
        self.said_marks = [s for s in self.said_marks if s[1] > here][-200:]
        if self.wants and not (self.row and self.row[0][0] == self.at):
            d = base64.b64encode(zlib.compress(json.dumps(self.w.to_dict()).encode(), 6)).decode()
            for who in self.wants:
                self.party.say({"world": d, "at": self.at}, to=who)
            self.wants = set()

    def _next(self):
        """Does the next thing in the row: whether it was a step."""
        self.at, what, v = self.row.popleft()
        w = self.w
        if what == "step":
            if not w.over:
                self.one()
                if w.t % 100 == 0:
                    m = w.mark()
                    if self.party.hosting:
                        self.sums[w.t] = m
                        self.sums.pop(w.t - 3000, None)
                    else:
                        self.party.say({"mark": [w.t, m]}, to=0)
            return True
        if what == "left":
            s = w.sides[v]
            if not s.ai and not w.over:
                s.ai = "normal"
                w.minds.append(Mind(v, "normal"))
                self.say(f"{s.name} has left: the computer goes on for them", 5.0)
            return False
        side, cmd = v
        try:
            why = w.do(side, cmd)
        except together.NONSENSE:
            why = "What?"
        self.did(side, cmd, why)
        return False

    # ------------------------------------------------------------------------------------------- behind a title

    def behind(self, f, dt):
        """The battle goes on by itself, and the camera wanders over it: for behind a title."""
        self.frame_t += dt
        w = self.w
        self.acc += dt
        n = 0
        while self.acc >= DT and n < 3:
            self.acc -= DT
            n += 1
            if not w.over:
                w.step()
            self.scene.look()
            for e in w.pop_events():
                self.scene.heard(e)
        self.acc = min(self.acc, DT)
        self.scene.step(dt)
        fights = [t for t in w.things.values() if t.foe and t.spec["unit"]]
        spot = self.watch
        if spot is None or self.frame_t > spot[2]:
            them = fights or [t for t in w.things.values() if not t.spec["unit"]] or list(w.things.values())
            if them:
                t = them[int(self.frame_t * 7) % len(them)]
                if spot is None:
                    self.go(t.x, t.y)
                self.watch = spot = (t.x, t.y, self.frame_t + 14)
        if spot:
            x, y = self.scene.ground.flat(spot[0], spot[1])
            k = 1 - math.exp(-dt * 0.5)
            self.cam[0] += (x - self.cam[0]) * k
            self.cam[1] += (y - self.cam[1]) * k
        self.frame = f
        self._bound()
        self.scene.draw(f, self.eye, min(1.0, self.acc / DT), set(), None, None, dt, (), ())
