"""The editor's tactics side (mode "tactics"): the Game tab's heroes and rules, the Battles tab (each battle's kind,
ground, foes and words) and, on the right, the chosen battlefield from above, the far side at the top, as the battle is
first seen. Pick a brush and tap or drag: ground, higher and lower, things, where the band starts, the goal, foes.
Painting on a battlefield made from a seed lays it out by hand from there. With Look, drag to move the view, tap
somebody to pick them, and drag them to move them. A moment after a change the computer fights the battle out, both
sides, and says how it went. Play here starts on the chosen battle.
"""

import copy
import json

from andopy_gui import imgui
from andopy_gui.maker import project as proj
from andopy_gui.maker import stages_edit, tactics
from andopy_gui.maker.stages_edit import col, combo
from andopy_gui.maker.tactics_view import SOIL
from procibattle import tactics as T

LAND = [("grass", "Grass"), ("dirt", "Earth"), ("stone", "Stone"), ("sand", "Sand"), ("snow", "Snow"), ("mud", "Mud"),
        ("shallow", "Shallows"), ("deep", "Deep"), ("bridge", "Bridge"), ("ice", "Ice")]
THINGS = [("tree", "Tree"), ("rock", "Rock"), ("crag", "Crag"), ("wall", "Wall"), ("brush", "Brush"),
          ("crate", "Crate"), ("barrel", "Oil barrel"), ("chest", "Chest"), ("cage", "Cage"), ("engine", "Engine")]
PLACES = [("start", "Start"), ("goal", "Goal"), ("foe", "Foe"), ("clear", "Clear")]
NAMES = dict([("look", "Look"), ("up", "Higher"), ("down", "Lower")] + LAND + THINGS + PLACES)
COLOURS = {"tree": (0.13, 0.33, 0.12), "rock": (0.55, 0.55, 0.53), "crag": (0.38, 0.37, 0.36),
           "wall": (0.30, 0.29, 0.31), "brush": (0.32, 0.50, 0.18), "crate": (0.66, 0.47, 0.26),
           "barrel": (0.80, 0.33, 0.14), "chest": (0.92, 0.74, 0.25), "cage": (0.72, 0.76, 0.82),
           "engine": (0.52, 0.31, 0.16)}
SHORT = {k: v["title"] for k, v in T.FOES.items()}
GANG_NAMES = {"auto": "By the ground", "goblins": "Goblins and their kin", "outlaws": "Outlaws",
              "dead": "The restless dead", "wild": "Whatever lives there"}


class Designer(stages_edit.Canvas):
    """The editor's tactics side (see the module doc)."""

    PART, STAGES, DEFAULTS = "tactics", "battles", proj.DEFAULTS_TACTICS_BATTLE
    KIND, TAB = "battle", "Battles"
    SCRIPT = '''"""This tactics game's hooks: the game is a maker.tactics_play.Skirmishes, game.battle the fight."""


def on_battle(game, battle):
    game.flags["felled"] = 0


def on_round(game, number):
    if number == 3 and game.index == 0:
        game.tell("Maud", "Something's moving in the trees.")
        game.bring("wolf", (2, 12))


def on_kill(game, foe, by):
    game.flags["felled"] += 1
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.brush, self.foe, self.pick, self.hero = "look", "goblin", None, 0
        self.key, self.field_, self.wrong, self.since = None, None, [], 0.0
        self.painted, self.grab, self.trying = None, None, True
        self.tester, self.high = stages_edit.Worker(), 0.0      # high: how far down the brushes come

    def settings(self):
        return tactics.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.pick = None

    # ---- the field
    def field(self):
        """The chosen battle's field, made again when it changes (None if it can't be)."""
        spec = self.spec
        key = tactics.key(spec)
        if key != self.key:
            size = None if self.field_ is None else (self.field_.w, self.field_.d)
            self.key, self.since = key, self.ed.t
            try:
                self.field_, self.error = tactics.field(spec), ""
                self.wrong = tactics.check(spec, self.field_)
            except (ValueError, KeyError, IndexError, RuntimeError) as e:
                self.field_, self.error, self.wrong = None, str(e), []
            if self.field_ is not None and size != (self.field_.w, self.field_.d):
                self.scale = None
        return self.field_

    def tried(self):
        """How the computer got on (tactics.trial's dict), or None while it isn't known."""
        if self.field() is None or self.wrong:
            return None
        key = json.dumps([self.key, self.sel, self.st["heroes"], self.st["grow"], self.st["shop"]], sort_keys=True)
        if key not in self.tester.done and (self.fingers or self.ed.t - self.since < 0.8):
            return None
        return self.tester.ask(key, lambda st=copy.deepcopy(self.st), k=self.sel: tactics.trial(st, k))

    def foes(self):
        """Who stands where: [a dict of the battle's foes], those a seed would put there too."""
        spec = self.spec
        if spec["foes"] is not None:
            return spec["foes"]
        if self.wrong or self.field() is None:
            return []
        if getattr(self, "guess_key", None) != self.key:
            seen = copy.deepcopy(spec)
            if tactics.by_hand(spec):                           # (only the foes are the seed's)
                f = tactics.field(spec)
                b = T.Battle(tactics.job(spec), [T.Unit(0, "knight", (0, 0)) for _ in range(int(spec["most"]))],
                             field=f)
                self.guess = [tactics.foe(u.kind, u.at, u.level, u.boss, u.title if u.boss else "")
                              for u in b.foes(0)]
            else:
                tactics.bake(seen)
                self.guess = seen["foes"]
            self.guess_key = self.key
        return self.guess

    def cell(self, x, y):
        """The field's cell under a point of the plane, or None."""
        f = self.field()
        c = f.w - 1 - int(x // 1), f.d - 1 - int(y // 1)
        return c if f.inside(c) else None

    def spot(self, c):
        """The middle of a cell, on the plane: the far side is at the top, and x runs to the left, as it's seen."""
        return self.field_.w - c[0] - 0.5, self.field_.d - c[1] - 0.5

    def by_hand(self):
        """Lays the battle out by hand, if it isn't."""
        spec = self.spec
        if tactics.by_hand(spec) and spec["foes"] is None:      # (its ground was, but not its foes)
            spec["foes"] = copy.deepcopy(self.foes())
        tactics.bake(spec)

    # ---- painting
    def paint(self, c):
        spec, brush, f = self.spec, self.brush, self.field()
        if brush in ("up", "down"):
            h = f.h(c) + (1 if brush == "up" else -1)
            if 0 <= h <= 9:
                tactics.put(spec, "heights", c, str(h))
        elif brush in dict(LAND):
            tactics.put(spec, "ground", c, tactics.GROUNDS[brush])
        elif brush in dict(THINGS):
            self.vacate(c)
            tactics.put(spec, "things", c, {v: k for k, v in T.Field.MARKS.items()}[brush])
        elif brush == "start":
            if list(c) in spec["starts"]:
                if self.painted is None or self.painted == "off":
                    self.painted = "off"
                    if len(spec["starts"]) > 1:
                        spec["starts"].remove(list(c))
            elif self.painted != "off" and len(spec["starts"]) < tactics.MOST:
                self.painted = "on"
                self.vacate(c)
                spec["starts"].append(list(c))
            elif self.painted != "off":
                self.ed.say(f"{tactics.MOST} places to start are as many as there can be.")
        elif brush == "goal":
            if spec["kind"] in ("hold", "seize"):
                tactics.put(spec, "things", c, ".")
                spec["goal"] = list(c)
            else:
                self.ed.say("Only a standard to hold or a seat to seize has a goal of its own.")
        elif brush == "clear":
            self.vacate(c)

    def vacate(self, c):
        """Takes off whatever is at a cell."""
        spec = self.spec
        tactics.put(spec, "things", c, ".")
        spec["foes"] = [q for q in spec["foes"] if tuple(q["at"]) != c]
        if len(spec["starts"]) > 1 and list(c) in spec["starts"]:
            spec["starts"].remove(list(c))
        self.pick = None

    def put_foe(self, c):
        spec = self.spec
        i = self.foe_at(c)
        if i is not None:
            self.pick = i
            return
        if len(spec["foes"]) >= tactics.MOST_FOES:
            self.ed.say(f"{tactics.MOST_FOES} foes are as many as there can be.")
            return
        self.vacate(c)
        spec["foes"].append(tactics.foe(self.foe, c))
        self.pick = len(spec["foes"]) - 1

    def foe_at(self, c):
        return next((i for i, q in enumerate(self.foes()) if tuple(q["at"]) == c), None)

    # ---- touch
    def press(self, x, y):
        if self.field() is None:
            return False
        c = self.cell(x, y)
        if self.brush == "look":
            self.grab = None
            if c is not None and self.pick is not None and self.foe_at(c) == self.pick:
                self.grab = "foe"
            elif c is not None and c in self.field_.marks and self.spec["kind"] in ("hold", "seize"):
                self.grab = "goal"
            return self.grab is not None
        if c is None:
            return False
        self.by_hand()
        self.painted, self.stroke, self.brushed = None, {c}, c
        if self.brush == "foe":
            self.put_foe(c)
        else:
            self.paint(c)
        return True

    def drag(self, x, y):
        if self.field() is None:
            return
        c = self.cell(x, y)
        if c is None:
            return
        if self.brush == "look":
            free = c not in self.field_.things and self.foe_at(c) is None
            if self.grab == "foe" and free:
                self.by_hand()
                self.spec["foes"][self.pick]["at"] = list(c)
            elif self.grab == "goal" and free and list(c) != self.spec["goal"]:
                self.by_hand()
                self.spec["goal"] = list(c)
        elif self.brush not in ("foe", "goal"):                 # (each cell once a stroke, and none skipped)
            (x0, y0), n = self.brushed, max(abs(c[0] - self.brushed[0]), abs(c[1] - self.brushed[1]))
            for i in range(1, n + 1):
                q = round(x0 + (c[0] - x0) * i / n), round(y0 + (c[1] - y0) * i / n)
                if q not in self.stroke:
                    self.stroke.add(q)
                    self.paint(q)
            self.brushed = c

    def release(self, x, y, tap):
        if self.brush == "look" and tap and self.field() is not None:
            c = self.cell(x, y)
            self.pick = None if c is None else self.foe_at(c)
        self.grab = None

    def cancel(self):
        self.grab = None

    # ---- the view
    def draw(self, f):
        dl = imgui.get_background_draw_list()
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(0.09, 0.1, 0.11))
        q = self.field()
        if q is None:
            dl.add_text((self.ed.panel_w + 20, f.height / 2), col(1, 0.7, 0.6), self.error[:90])
            return
        if self.scale is None:
            s = 0.94 * min((f.width - self.ed.panel_w) / (q.w + 1), (f.height - self.high) / (q.d + 1))
            self.fit(f, -0.5, -0.5 - self.high / s, q.w + 0.5, q.d + 0.5, 1.0)      # (below the brushes)
            self.scale = s
        s, k = self.scale, self.ed.pad.scale
        plain = T.THEMES[q.theme]["ground"]
        for y in range(q.d):
            for x in range(q.w):
                c = x, y
                px, py = self.px(f, *self.spot(c))
                a, b = (px - s / 2, py - s / 2), (px + s / 2, py + s / 2)
                h = q.h(c)
                shade = 0.95 + 0.16 * h
                dl.add_rect_filled(a, b, col(*(min(1.0, v * shade * 1.25) for v in SOIL[q.ground[y][x] or plain])))
                for dx, dy in T.DIRS:                           # an edge where the ground falls away
                    n = x + dx, y + dy
                    if q.inside(n) and q.h(n) < h:
                        drop = h - q.h(n)
                        w = min(4, drop) * 0.03 * s
                        far = drop > T.DROP or drop > T.JUMP
                        ink = col(0.05, 0.03, 0.02, 0.85 if far else 0.4)
                        if dx:                                  # (+x is to the left)
                            e = a[0] if dx > 0 else b[0] - w
                            dl.add_rect_filled((e, a[1]), (e + w, b[1]), ink)
                        else:
                            e = a[1] if dy > 0 else b[1] - w
                            dl.add_rect_filled((a[0], e), (b[0], e + w), ink)
                if s > 6:
                    dl.add_rect(a, b, col(0, 0, 0, 0.12))
                if h and s > 24:
                    dl.add_text((a[0] + 3, a[1] + 1), col(0, 0, 0, 0.55), str(h))
        for c, t in q.things.items():
            self._thing(dl, self.px(f, *self.spot(c)), s, t["kind"])
        for c in q.starts:
            px, py = self.px(f, *self.spot(c))
            dl.add_rect((px - s * 0.42, py - s * 0.42), (px + s * 0.42, py + s * 0.42), col(0.35, 0.7, 1), s * 0.1,
                        max(1.5, s * 0.07))
            dl.add_triangle_filled((px - s * 0.2, py + s * 0.16), (px + s * 0.2, py + s * 0.16), (px, py - s * 0.2),
                                   col(0.35, 0.7, 1))
        if self.spec["kind"] in ("hold", "seize") and q.marks:
            px, py = self.px(f, *self.spot(q.marks[0]))
            dl.add_circle((px, py), s * 0.42, col(1, 0.85, 0.3), 0, max(2.0, s * 0.08))
            dl.add_line((px - s * 0.12, py + s * 0.26), (px - s * 0.12, py - s * 0.28), col(1, 0.85, 0.3), 2 * k)
            dl.add_triangle_filled((px - s * 0.12, py - s * 0.28), (px + s * 0.24, py - s * 0.14),
                                   (px - s * 0.12, py), col(1, 0.85, 0.3))
        real = self.spec["foes"] is not None
        for i, e in enumerate(self.foes()):
            px, py = self.px(f, *self.spot(e["at"]))
            r = s * (0.44 if e["boss"] else 0.34)
            dl.add_circle_filled((px, py), r, col(0.85, 0.25, 0.18, 1.0 if real else 0.6))
            dl.add_circle((px, py), r, col(1, 1, 1) if i == self.pick else col(1, 0.85, 0.3) if e["boss"] else
                          col(0.3, 0.05, 0.03), 0, max(1.5, s * (0.09 if i == self.pick else 0.05)))
            name = SHORT[e["kind"]]
            if s > 20:
                w, h = imgui.calc_text_size(name[:2])
                dl.add_text((px - w / 2, py - h / 2), col(1, 1, 1), name[:2])
            if i == self.pick:
                words = e["name"] or name
                w, h = imgui.calc_text_size(words)
                dl.add_rect_filled((px - w / 2 - 4, py - r - h - 6), (px + w / 2 + 4, py - r - 2), col(0, 0, 0, 0.7), 3)
                dl.add_text((px - w / 2, py - r - h - 4), col(1, 1, 1), words)

    @staticmethod
    def _thing(dl, at, s, kind):
        x, y = at
        c, dark = col(*COLOURS[kind]), col(0, 0, 0, 0.55)
        r = s * 0.36
        if kind in ("tree", "brush"):
            for dx, dy, q in ((-0.4, 0.2, 0.6), (0.4, 0.2, 0.6), (0.0, -0.35, 0.65)):
                k = 1.0 if kind == "tree" else 0.62
                dl.add_circle_filled((x + dx * r * k, y + dy * r * k), r * q * k, c)
        elif kind in ("rock", "crag"):
            k = 0.7 if kind == "rock" else 1.0
            pts = [(-0.9, 0.7), (-0.5, -0.5), (0.1, -0.95), (0.75, -0.3), (0.95, 0.7)]
            for i in range(1, 4):
                dl.add_triangle_filled(*((x + p * r * k, y + q * r * k) for p, q in (pts[0], pts[i], pts[i + 1])), c)
        elif kind == "wall":
            dl.add_rect_filled((x - s / 2, y - s / 2), (x + s / 2, y + s / 2), c)
            for dy in (-0.17, 0.17):
                dl.add_line((x - s / 2, y + dy * s), (x + s / 2, y + dy * s), col(0, 0, 0, 0.35), max(1.0, s * 0.04))
        elif kind == "barrel":
            dl.add_circle_filled((x, y), r * 0.75, c)
            dl.add_circle((x, y), r * 0.75, dark, 0, max(1.0, s * 0.05))
        elif kind == "cage":
            dl.add_rect((x - r, y - r), (x + r, y + r), c, 0, max(1.5, s * 0.06))
            for k in (-0.5, 0.0, 0.5):
                dl.add_line((x + k * r, y - r), (x + k * r, y + r), c, max(1.0, s * 0.05))
        elif kind == "engine":
            dl.add_rect_filled((x - r, y - r * 0.4), (x + r, y + r * 0.6), c)
            dl.add_line((x - r * 0.6, y + r * 0.3), (x + r * 0.8, y - r), c, max(2.0, s * 0.1))
            for k in (-0.7, 0.7):
                dl.add_circle_filled((x + k * r, y + r * 0.7), r * 0.3, dark)
        else:
            low = 0.75 if kind == "crate" else 0.5
            dl.add_rect_filled((x - r * 0.75, y - r * low), (x + r * 0.75, y + r * low), c, s * 0.04)
            dl.add_rect((x - r * 0.75, y - r * low), (x + r * 0.75, y + r * low), dark, s * 0.04, max(1.0, s * 0.04))

    def overlay(self, f):
        self._begin_overlay(f)
        self.brush = self._choices(["look", "up", "down"] + [n for n, _ in PLACES], NAMES, self.brush, 7)
        self.brush = self._choices([n for n, _ in LAND], NAMES, self.brush, 5)
        self.brush = self._choices([n for n, _ in THINGS], NAMES, self.brush, 5)
        wide = 170 * self.ed.pad.scale
        if not self.high:
            self.high = min(imgui.get_cursor_screen_pos()[1] + 26 * self.ed.pad.scale, f.height * 0.5)
            self.scale = None
        if self.brush == "foe":
            imgui.set_next_item_width(wide)
            _, self.foe = combo("Which foe", self.foe, list(SHORT), list(SHORT.values()))
        foes = self.spec["foes"]
        if foes and self.pick is not None and self.pick < len(foes) and self.brush in ("look", "foe"):
            self._picked(foes[self.pick], wide)
        elif self.pick is not None and self.brush == "look" and foes is None and self.foes():
            imgui.text(SHORT[self.foes()[min(self.pick, len(self.foes()) - 1)]["kind"]])
            imgui.same_line()
            if imgui.button("Set the foes by hand"):
                self.by_hand()
        for words in self.wrong[:3] or ([self.error[:100]] if self.error else []):
            imgui.text_colored((1, 0.65, 0.4, 1), words)
        if self.trying and not self.wrong and not self.error:
            got = self.tried()
            if got is None:
                imgui.text_disabled(self.tester.error[:90] or "The computer is trying it...")
            elif got["won"]:
                fell = f", {got['fallen']} fallen" if got["fallen"] else ", nobody fallen"
                imgui.text_colored((0.5, 1, 0.6, 1), f"The computer wins it in {got['rounds']} rounds{fell}.")
            else:
                imgui.text_colored((1, 0.7, 0.35, 1), f"The computer loses it in round {got['rounds']}.")
        imgui.end()

    def _picked(self, e, wide):
        """The picked foe's settings."""
        imgui.separator_text(e["name"] or SHORT[e["kind"]])
        imgui.push_item_width(wide)
        _, e["kind"] = combo("Kind", e["kind"], list(SHORT), list(SHORT.values()))
        _, e["name"] = imgui.input_text("Name (if any)", e["name"])
        _, e["level"] = imgui.slider_int("Level (0: the battle's)", int(e["level"]), 0, 15)
        imgui.pop_item_width()
        changed, boss = imgui.checkbox("The captain", bool(e["boss"]))
        if changed:
            for q in self.spec["foes"]:                         # (there's one, or none)
                q["boss"] = False
            e["boss"] = boss
        imgui.same_line()
        _, e["awake"] = imgui.checkbox("Comes at once", bool(e["awake"]))
        imgui.same_line()
        if imgui.button("Remove"):
            self.spec["foes"].pop(self.pick)
            self.pick = None

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Tactics")
        _, st["grow"] = imgui.checkbox("People get experience, and learn", bool(st["grow"]))
        _, st["shop"] = imgui.checkbox("Gold buys arms, charms and people", bool(st["shop"]))
        if st["shop"]:
            _, n = imgui.input_int("Gold to begin with", int(st["gold"]))
            st["gold"] = max(0, n)
        _, st["fallen"] = combo("Those who fall", st["fallen"], list(tactics.FALLEN), list(tactics.FALLEN.values()))
        _, st["talk"] = imgui.checkbox("People say things in battle", bool(st["talk"]))
        _, st["unlock"] = imgui.checkbox("Each battle opens the next", bool(st["unlock"]))
        self._words()
        imgui.separator_text("The heroes")
        heroes = st["heroes"]
        self.hero = min(max(0, self.hero), len(heroes) - 1)
        for i, h in enumerate(heroes):
            words = f"{h['name']}, {T.CLASSES[h['cls']]['title'].lower()}" + (
                f", from battle {h['joins']}" if h["joins"] > 1 else "")
            if imgui.selectable(f"{words}##h{i}", i == self.hero):
                self.hero = i
        imgui.begin_disabled(len(heroes) >= T.ROSTER)
        if imgui.button("Add##hero"):
            used = {h["name"] for h in heroes}
            name = next((n for n in T.FIRST if n not in used), f"Hero {len(heroes) + 1}")
            have = [h["cls"] for h in heroes]
            heroes.append(dict(copy.deepcopy(proj.DEFAULTS_TACTICS_HERO), name=name, look=len(heroes) + 1,
                               cls=min(T.CLASSES, key=have.count)))
            self.hero = len(heroes) - 1
        imgui.end_disabled()
        imgui.same_line()
        imgui.begin_disabled(len(heroes) < 2 or all(h["joins"] > 1 for h in heroes if h is not heroes[self.hero]))
        if imgui.button("Remove##hero"):
            heroes.pop(self.hero)
            self.hero = max(0, self.hero - 1)
        imgui.end_disabled()
        self._hero(heroes[self.hero])

    def _hero(self, h):
        st = self.st
        changed, name = imgui.input_text("Name##hero", h["name"])
        if changed and name and name not in {q["name"] for q in st["heroes"] if q is not h}:
            h["name"] = name
        changed, cls = combo("Class", h["cls"], list(T.CLASSES), [c["title"] for c in T.CLASSES.values()])
        if changed:
            h["cls"], h["skills"] = cls, []
        imgui.text_disabled(T.CLASSES[h["cls"]]["about"])
        _, h["level"] = imgui.slider_int("Level", int(h["level"]), 1, 15)
        _, h["look"] = imgui.slider_int("Looks", int(h["look"]), 0, 40)
        n = len(self.list)
        if n > 1:
            changed, joins = imgui.slider_int("Joins for battle", int(h["joins"]), 1, n)
            if changed and (joins == 1 or any(q["joins"] <= 1 for q in st["heroes"] if q is not h)):
                h["joins"] = joins
        spec = T.CLASSES[h["cls"]]
        own = bool(h["skills"])
        changed, own = imgui.checkbox("Choose what they know", own)
        if changed:
            h["skills"] = list(spec["starts"]) if own else []
        if h["skills"]:
            for i, s in enumerate(spec["starts"] + spec["learns"]):
                if i % 3:
                    imgui.same_line()
                changed, on = imgui.checkbox(f"{T.SKILLS[s]['title']}##skill", s in h["skills"])
                if changed and on:
                    h["skills"].append(s)
                elif changed and len(h["skills"]) > 1:
                    h["skills"].remove(s)

    def stage_fields(self, spec):
        kinds = list(T.KINDS)
        changed, spec["kind"] = combo("What to do", spec["kind"], kinds, [T.KINDS[k]["title"] for k in kinds])
        if changed:
            tactics.suit(spec)
        imgui.text_disabled(T.KINDS[spec["kind"]]["about"])
        _, spec["theme"] = combo("Ground", spec["theme"], list(T.THEMES), [
            {"meadow": "Meadow", "wood": "Wood", "fell": "Snowy fell", "marsh": "Marsh", "crypt": "Crypt"}[t]
            for t in T.THEMES])
        if tactics.by_hand(spec):
            imgui.text("Laid out by hand")
            if imgui.button("Back to the seed's battlefield"):
                tactics.forget(spec)
                self.chosen()
        else:
            _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
            if imgui.button("Lay it out by hand") and self.field() is not None:
                self.by_hand()
        imgui.same_line()
        if imgui.button("Start from open ground"):
            tactics.blank(spec)
            self.chosen()
        (w0, w1), (d0, d1) = tactics.SIZES
        c1, w = imgui.slider_int("Cells across", int(spec["size"][0]), w0, w1)
        c2, d = imgui.slider_int("Cells deep", int(spec["size"][1]), d0, d1)
        if c1 or c2:
            tactics.resize(spec, w, d)
            self.pick = None
        imgui.separator_text("Who fights")
        _, spec["level"] = imgui.slider_int("Level##battle", int(spec["level"]), 1, 15)
        _, spec["most"] = imgui.slider_int("How many can go", int(spec["most"]), 1, T.ROSTER)
        if spec["foes"] is None:
            _, spec["gang"] = combo("Against", spec["gang"], list(GANG_NAMES), list(GANG_NAMES.values()))
            _, spec["many"] = imgui.slider_float("How many of them", float(spec["many"]), 0.2, 3.0, "%.1f times")
        else:
            imgui.text(f"{len(spec['foes'])} foes, set by hand")
        self._waves(spec)
        _, n = imgui.input_int("Rounds (0: any)", int(spec["limit"]))
        spec["limit"] = max(0, min(60, n))
        if spec["kind"] != "hold":
            _, n = imgui.input_int("Rounds for a star (0: usual)", int(spec["par"]))
            spec["par"] = max(0, min(60, n))
        if self.st["shop"]:
            _, n = imgui.input_int("Pay", int(spec["pay"]))
            spec["pay"] = max(0, min(100000, n))
        imgui.separator_text("Sky and words")
        _, spec["sky"] = combo("Sky", spec["sky"], proj.SKIES)
        _, spec["weather"] = combo("Weather", spec["weather"], ("auto",) + tuple(proj.WEATHERS))
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])
        _, spec["about"] = imgui.input_text("What it's about", spec["about"])
        for key, label in (("lines", "Said before"), ("after", "Said once it's won")):
            imgui.text(label + " (Name: words, a line each)")
            changed, text = imgui.input_text_multiline(f"##{key}", "\n".join(spec[key]), (-1, 84 * self.ed.pad.scale))
            if changed:
                spec[key] = text.split("\n") if text else []

    def _waves(self, spec):
        """Who comes later, and when."""
        changed, own = imgui.checkbox("Say who comes later", spec["waves"] is not None)
        if changed:
            spec["waves"] = [] if own else None
        if spec["waves"] is None:
            if spec["kind"] in ("hold", "wreck") and spec["foes"] is None:
                imgui.text_disabled("More of them come, three times.")
            return
        for i, (n, who) in enumerate(list(spec["waves"])):
            imgui.push_id(i)
            imgui.set_next_item_width(90 * self.ed.pad.scale)
            _, n = imgui.input_int("Round", int(n))
            spec["waves"][i][0] = max(2, min(60, n))
            imgui.same_line()
            if imgui.button("Forget it"):
                spec["waves"].pop(i)
                imgui.pop_id()
                break
            for kind in list(who):
                imgui.push_item_width(110 * self.ed.pad.scale)
                _, many = imgui.input_int(SHORT[kind], int(who[kind]))
                imgui.pop_item_width()
                who[kind] = max(0, min(8, many))
                if not who[kind]:
                    del who[kind]
            left = [k for k in SHORT if k not in who]
            changed, j = imgui.combo("##more", 0, ["and..."] + [SHORT[k] for k in left])
            if changed and j:
                who[left[j - 1]] = 1
            imgui.pop_id()
        if imgui.button("Another wave"):
            last = spec["waves"][-1][0] if spec["waves"] else 1
            spec["waves"].append([last + 2, {"goblin": 2}])
