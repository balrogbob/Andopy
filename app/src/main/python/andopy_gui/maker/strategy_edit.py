"""The editor's strategy side (mode "strategy"): the Game tab's units to change, the Battles tab (each battle's ground,
sides, goal and events) and, on the right, the chosen battlefield from above. Pick a brush and tap or drag: high and low
ground, a road (drag all the way along it: ramps are made where it climbs), pools, rocks, places to start, ore and gas,
troops and buildings. "Both sides" draws the same on the other side of the map, so that a battle stays fair. Drawing on
a field made from a seed lays it out by hand from there. With Look, drag to move the view, tap a unit to pick it, and
drag it to move it. The computer will fight a battle out, playing every side, to see if it can be won.
"""
import copy
import json
import math

import numpy as np

from andopy_gui import imgui, scene
from andopy_gui.maker import project as proj
from andopy_gui.maker import stages_edit, strategy, war_match, war_scene
from andopy_gui.maker.stages_edit import col, combo
from procibattle import warkinds
from procibattle.warfront import FACTIONS, KINDS

GROUND = [("low", "Low"), ("middle", "Middle"), ("high", "High"), ("road", "Road"), ("pool", "Pool"), ("rock", "Rock"),
          ("clear", "Clear")]
PLACES = [("start", "Start"), ("site", "Base"), ("ore", "Ore"), ("rich", "Rich ore"), ("vent", "Gas"),
          ("lift", "Take away")]
ON_IT = [("look", "Look"), ("unit", "Troops"), ("mark", "The mark")]
NAMES = dict(GROUND + PLACES + ON_IT)
WIDE = {"low", "middle", "high", "road", "pool", "rock", "clear"}
MIRRORS = {1: "Here only", 2: "Both sides", 4: "All four sides"}
LABELS = {
    "title": "Name", "about": "About", "ore": "Ore", "gas": "Gas", "supply": "Supply", "time": "Seconds to make",
    "hp": "Health", "shield": "Shield", "armour": "Armour", "speed": "Speed", "sight": "Sight", "dmg": "Damage",
    "cool": "Seconds between shots", "range": "Range"
}
ORDERS = {"": "Wait there", "attack": "Attack towards", "move": "Go to"}


def title(kinds, kind):
    """A kind's name in this game."""
    return (kinds.get(kind) or {}).get("title") or KINDS[kind]["title"]


class Designer(stages_edit.Canvas):
    """The editor's strategy side (see the module doc)."""

    PART, STAGES, DEFAULTS = "strategy", "battles", proj.DEFAULTS_STRATEGY_BATTLE
    KIND, TAB = "battle", "Battles"
    SCRIPT = '''"""This strategy game's hooks: the game is a maker.strategy_play.Battles, game.world the battle."""


def on_battle(game, spec):
    game.flags["fell"] = 0


def on_second(game, t):
    if t == 120:
        x, y = game.world.field.starts[1]
        game.tell("Captain", "Something's leaving their base.")
        game.bring(1, "nipper", 6, x, y, ["attack", *game.world.field.starts[0]])


def on_dead(game, kind, owner, by, x, y):
    if owner == 1:
        game.flags["fell"] += 1
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.brush, self.size, self.mirror = "look", 3.0, 1
        self.side, self.kind, self.pick, self.event, self.changing = 1, "nipper", None, 0, "trooper"
        self.key, self.field_, self.wrong, self.art, self.art_of = None, None, [], None, None
        self.line, self.last_at, self.grab, self.placing = [], None, False, None
        self.tester, self.asked = stages_edit.Worker(8), None
        self.high = 0.0

    def settings(self):
        return strategy.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.pick, self.placing, self.event = None, None, 0

    # ---- the field
    def field(self):
        """The chosen battle's field, made again when it changes (None if it can't be)."""
        spec = self.spec
        if self.held and self.field_ is not None and self.brush not in ("look", "unit", "mark"):
            return self.field_  # (being drawn on)
        key = strategy.key(spec) + spec["theme"]
        if key != self.key:
            size = None if self.field_ is None else self.field_.n
            self.key, self.art_of = key, None
            try:
                self.field_, self.error = strategy.field(spec), ""
            except (ValueError, KeyError, IndexError, TypeError, RuntimeError) as e:
                self.field_, self.error = None, str(e)
            if self.field_ is not None and size != self.field_.n:
                self.scale = None
        return self.field_

    def checked(self):
        """What's wrong with the battle, looked at again when anything has changed."""
        if self.field() is None:
            return [self.error]
        said = json.dumps([self.key, {k: v for k, v in self.spec.items() if k != "map"}], sort_keys=True)
        if getattr(self, "said", None) != said:
            self.said, self.wrong = said, strategy.check(self.spec, self.field_)
        return self.wrong

    def picture(self):
        """The field from above, as a texture."""
        if self.art_of is None:
            if self.art is not None:
                self.art.delete()
            im = np.clip(war_scene.picture(self.field_), 0, 255).astype(np.uint8)
            self.art, self.art_of = scene.Texture(im, smooth=False, repeat=False, mipmaps=False), self.key
        return self.art

    def drawn(self):
        """What's been drawn is kept."""
        self.spec["map"] = self.field_.to_dict()
        self.key, self.art_of = strategy.key(self.spec) + self.spec["theme"], None

    # ---- drawing
    def _paint(self, points):
        why = strategy.brush(self.field_, self.brush, points, self.size, self.mirror)
        self.art_of = None
        if why:
            self.ed.say(why)

    def unit_at(self, x, y):
        near = [(math.hypot(u["at"][0] - x, u["at"][1] - y) - KINDS[u["kind"]]["size"], i)
                for i, u in enumerate(self.spec["units"])]
        return min(near)[1] if near and min(near)[0] < 0.7 else None

    def press(self, x, y):
        f = self.field()
        if f is None:
            return False
        inside = 1 <= x < f.n - 1 and 1 <= y < f.n - 1
        if self.placing is not None:
            return inside
        if self.brush == "look":
            i = self.unit_at(x, y)
            self.grab = i is not None and i == self.pick
            return self.grab
        if not inside:
            return False
        if self.brush in ("unit", "mark"):
            return True
        strategy.bake(self.spec)
        self.line, self.last_at = [(x, y)], (x, y)
        if self.brush in WIDE and self.brush != "road":
            self._paint([(x, y)])
        return True

    def drag(self, x, y):
        f = self.field()
        if f is None or self.placing is not None:
            return
        x, y = min(f.n - 1.5, max(1.0, x)), min(f.n - 1.5, max(1.0, y))
        if self.brush == "look" and self.grab:
            self.spec["units"][self.pick]["at"] = [round(x, 1), round(y, 1)]
        elif self.brush == "mark":
            self._mark(x, y)
        elif self.brush == "road":
            if math.hypot(x - self.line[-1][0], y - self.line[-1][1]) > 5:
                self.line.append((x, y))
            self.last_at = (x, y)
        elif self.brush in WIDE:
            (a, b), step = self.last_at, max(0.7, self.size * 0.5)
            n = int(math.hypot(x - a, y - b) / step)
            for i in range(1, n + 1):
                self._paint([(a + (x - a) * i / n, b + (y - b) * i / n)])
            if n:
                self.last_at = (x, y)

    def release(self, x, y, tap):
        f = self.field()
        if f is None:
            return
        if self.placing is not None:
            if tap and 1 <= x < f.n - 1 and 1 <= y < f.n - 1:
                row, k = self.placing
                row[k:k + 2] = [round(x, 1), round(y, 1)]
                self.placing = None
        elif self.brush == "look":
            if tap:
                self.pick = self.unit_at(x, y)
        elif self.held and self.brush == "unit":
            self.put_unit(x, y)
        elif self.held and self.brush == "mark":
            self._mark(x, y)
        elif self.held:
            if self.brush == "road" and self.last_at != self.line[-1]:
                self.line.append(self.last_at)
            if self.brush == "road" or self.brush not in WIDE:
                self._paint(self.line if self.brush == "road" else [(x, y)])
            self.drawn()
        self.grab, self.line = False, []

    def cancel(self):
        if self.line:
            self.drawn()
        self.grab, self.line = False, []

    def _mark(self, x, y):
        r = (self.spec["place"] or [0, 0, 4])[2]
        self.spec["place"] = [round(x, 1), round(y, 1), r]
        if self.spec["goal"] != "reach":
            self.ed.say("The mark is for the goal \"Reach a place\".")

    def put_unit(self, x, y):
        spec = self.spec
        if len(spec["units"]) >= strategy.MOST:
            self.ed.say(f"{strategy.MOST} things are as many as there can be.")
            return
        self.side = min(self.side, len(spec["sides"]) - 1)
        if KINDS[self.kind]["people"] != spec["sides"][self.side]["people"]:
            self.kind = self.kinds_of(self.side)[0]
        spec["units"].append({"side": self.side, "kind": self.kind, "at": [round(x, 1), round(y, 1)], "tag": ""})
        self.pick = len(spec["units"]) - 1

    def kinds_of(self, side):
        people = self.spec["sides"][min(side, len(self.spec["sides"]) - 1)]["people"]
        return [k for k, v in KINDS.items() if v["people"] == people]

    # ---- the view
    def draw(self, f):
        dl = imgui.get_background_draw_list()
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(0.05, 0.06, 0.08))
        q = self.field()
        if q is None:
            dl.add_text((self.ed.panel_w + 20, f.height / 2), col(1, 0.7, 0.6), self.error[:90])
            return
        if self.scale is None:
            s = 0.96 * min((f.width - self.ed.panel_w) / q.n, (f.height - self.high) / q.n)
            self.fit(f, 0, -self.high / s, q.n, q.n, 1.0)
            self.scale = s
        s, spec = self.scale, self.spec
        dl.add_image(self.picture().id, self.px(f, 0, 0), self.px(f, q.n, q.n), (0, 1), (1, 0))
        for k in q.nodes:
            a, b = self.px(f, k["x"], k["y"]), self.px(f, k["x"] + k["w"], k["y"] + k["h"])
            ink = (0.45, 1, 0.5) if k["kind"] == "vent" else (1, 0.85, 0.4) if k["rich"] else (0.45, 0.85, 1)
            dl.add_rect_filled(a, b, col(*ink), s * 0.2)
            dl.add_rect(a, b, col(0, 0, 0, 0.6), s * 0.2)
        for p in q.sites:
            a, b = self.px(f, p["x"] - 2, p["y"] - 2), self.px(f, p["x"] + 3, p["y"] + 3)
            dl.add_rect(a, b, col(1, 1, 1, 0.55), s * 0.3, max(1.0, s * 0.12))
        for i, (x, y) in enumerate(q.starts):
            on = i < len(spec["sides"]) and spec["sides"][i]["starts"] == "base"
            c = self.colour(i) if i < len(spec["sides"]) else (0.6, 0.6, 0.6)
            a, b = self.px(f, x - 2, y - 2), self.px(f, x + 3, y + 3)
            if on:
                dl.add_rect_filled(a, b, col(*c, 0.85), s * 0.3)
            dl.add_rect(a, b, col(*c), s * 0.3, max(1.5, s * 0.25))
            dl.add_text((a[0] + 3, a[1] + 1), col(1, 1, 1), str(i + 1))
        if spec["place"] and spec["goal"] == "reach":
            x, y, r = spec["place"]
            dl.add_circle(self.px(f, x, y), r * s, col(1, 0.85, 0.35), 0, max(2.0, s * 0.3))
        for i, u in enumerate(spec["units"]):
            self._unit(dl, f, u, s, i == self.pick)
        self._event_marks(dl, f, s)
        if self.line and self.brush == "road":
            pts = [self.px(f, *p) for p in self.line + [self.last_at]]
            for a, b in zip(pts, pts[1:]):
                dl.add_line(a, b, col(1, 0.9, 0.5, 0.6), max(2.0, self.size * 2 * s))

    def colour(self, side):
        return tuple(war_scene.COLOURS[side % len(war_scene.COLOURS)][:3])

    def _unit(self, dl, f, u, s, picked):
        spec, c = KINDS[u["kind"]], self.colour(u["side"])
        x, y = self.px(f, *u["at"])
        if spec["unit"]:
            r = max(3.0, spec["size"] * s * 1.2)
            dl.add_circle_filled((x, y), r, col(*c))
            dl.add_circle((x, y), r, col(1, 1, 1) if picked else col(0, 0, 0, 0.8), 0, 2.0 if picked else 1.2)
        else:
            r = max(spec["w"], spec["h"]) * s / 2
            a, b = (x - spec["w"] * s / 2, y - spec["h"] * s / 2), (x + spec["w"] * s / 2, y + spec["h"] * s / 2)
            dl.add_rect_filled(a, b, col(*c, 0.9), s * 0.2)
            dl.add_rect(a, b, col(1, 1, 1) if picked else col(0, 0, 0, 0.8), s * 0.2, 2.0 if picked else 1.2)
        if picked or u.get("tag") and s > 9:
            words = title(self.st["kinds"], u["kind"]) if picked else ""
            words += (": " if words and u.get("tag") else "") + (u.get("tag") or "")
            w, h = imgui.calc_text_size(words)
            dl.add_rect_filled((x - w / 2 - 4, y - r - h - 6), (x + w / 2 + 4, y - r - 2), col(0, 0, 0, 0.7), 3)
            dl.add_text((x - w / 2, y - r - h - 4), col(1, 1, 1), words)

    def _event_marks(self, dl, f, s):
        """Where the chosen event happens."""
        events = self.spec["events"]
        if self.ed.tab != self.TAB or self.event >= len(events):
            return
        e = events[self.event]
        at = e["when"].get("inside")
        if at:
            dl.add_circle(self.px(f, *at[:2]), at[2] * s, col(0.6, 0.9, 1), 0, 2.0)
        for d in e["do"]:
            if d[0] == "spawn":
                a = self.px(f, d[4], d[5])
                dl.add_circle(a, 1.6 * s, col(*self.colour(d[1])), 0, 2.5)
                if len(d) > 6 and d[6] and len(d[6]) == 3:
                    dl.add_line(a, self.px(f, *d[6][1:]), col(*self.colour(d[1]), 0.7), 2.0)
            elif d[0] == "light":
                dl.add_circle(self.px(f, d[2], d[3]), d[4] * s, col(1, 1, 0.7), 0, 1.5)

    # ---- over the view
    def overlay(self, f):
        self._begin_overlay(f)
        k = self.ed.pad.scale
        if self.placing is not None:
            imgui.text("Tap the map where it's to be.")
            if imgui.button("Never mind"):
                self.placing = None
            imgui.end()
            return
        was = self.brush
        self.brush = self._choices([n for n, _ in ON_IT], NAMES, self.brush, 7)
        self.brush = self._choices([n for n, _ in GROUND], NAMES, self.brush, 7)
        self.brush = self._choices([n for n, _ in PLACES], NAMES, self.brush, 7)
        if was != self.brush:
            self.pick = None
        if not self.high:
            self.high = min(imgui.get_cursor_screen_pos()[1] + 26 * k, f.height * 0.4)
            self.scale = None
        imgui.push_item_width(150 * k)
        if self.brush in WIDE:
            _, self.size = imgui.slider_float("Wide", self.size, 1.0, 10.0, "%.1f")
        if self.brush in WIDE or self.brush in dict(PLACES):
            _, self.mirror = combo("Draws", self.mirror, list(MIRRORS), list(MIRRORS.values()))
        if self.brush == "unit":
            self.side, self.kind = self._whose(self.side, self.kind, "new")
        elif self.brush == "mark" and self.spec["place"]:
            _, self.spec["place"][2] = imgui.slider_float("How near", float(self.spec["place"][2]), 1.0, 12.0, "%.0f")
        units = self.spec["units"]
        if self.pick is not None and self.pick < len(units) and self.brush in ("look", "unit"):
            u = units[self.pick]
            imgui.separator_text(title(self.st["kinds"], u["kind"]))
            u["side"], u["kind"] = self._whose(u["side"], u["kind"], "picked")
            _, u["tag"] = imgui.input_text("Tag", u["tag"])
            for tag, words in (("target", "To be hunted"), ("keep", "Not to be lost")):
                hit, on = imgui.checkbox(words, u["tag"] == tag)
                if hit:
                    u["tag"] = tag if on else ""
                imgui.same_line()
            if imgui.button("Remove##unit"):
                units.pop(self.pick)
                self.pick = None
        imgui.pop_item_width()
        self._tried()
        imgui.end()

    def _whose(self, side, kind, key):
        """Choices of a side, and of a kind it has."""
        sides = self.spec["sides"]
        _, side = combo(f"Side##{key}", min(side,
                                            len(sides) - 1), range(len(sides)),
                        [f"{i + 1}. {strategy.side_name(s, i)}" for i, s in enumerate(sides)])
        ours = self.kinds_of(side)
        if kind not in ours:
            kind = ours[0]
        _, kind = combo(f"What##{key}", kind, ours, [title(self.st["kinds"], q) for q in ours])
        return side, kind

    def _tried(self):
        """What's wrong with it, or how the computer gets on."""
        wrong = self.checked()
        for words in wrong[:3]:
            imgui.text_colored((1, 0.65, 0.4, 1), words)
        if wrong:
            return
        key = json.dumps([self.said, self.sel, self.st["kinds"]], sort_keys=True)
        if self.asked != key:
            if imgui.button("Can the computer win it?"):
                self.asked = key
            return
        got = self.tester.ask(
            key, lambda st=copy.deepcopy(self.st), k=self.sel: strategy.trial(
                st, k, stop=lambda: self.asked != key or self.ed.game is not None))
        if got is None:
            imgui.text_disabled(self.tester.error[:90] or "The computer is fighting it out...")
        elif got["won"]:
            imgui.text_colored((0.5, 1, 0.6, 1), f"Yes, in {war_match.war_view.clock(got['minutes'] * 60)}, losing "
                               f"{got['lost']}: {got['stars']} star{'s' * (got['stars'] != 1)}.")
        else:
            imgui.text_colored((1, 0.7, 0.35, 1),
                               "No: it loses." if got["over"] else f"Not in {got['minutes']:.0f} minutes.")

    # ---- the panel
    def game_fields(self):
        st = self.st
        imgui.separator_text("Strategy")
        _, st["unlock"] = imgui.checkbox("Each battle opens the next", bool(st["unlock"]))
        _, st["talk"] = imgui.checkbox("Voices for what's said", bool(st["talk"]))
        self._words()
        imgui.separator_text("Units and buildings")
        kinds = st["kinds"]
        _, self.changing = combo("Which", self.changing, list(KINDS), [
            f"{title(kinds, k)}{' *' if kinds.get(k) else ''} ({FACTIONS[v['people']]['title']})"
            for k, v in KINDS.items()
        ])
        kind = self.changing
        was = dict(KINDS[kind],
                   **{k: v for k, v in (KINDS[kind]["weapon"] or {}).items() if k in ("dmg", "cool", "range")})
        now = kinds.get(kind, {})
        for k, limits in warkinds.CAN_CHANGE.items():
            if k in ("dmg", "cool", "range") and not KINDS[kind]["weapon"] or k == "speed" and not KINDS[kind]["unit"]:
                continue
            v = now.get(k, was[k])
            if limits is None:
                hit, v = imgui.input_text(f"{LABELS[k]}##kind", v)
            elif isinstance(was[k], int) and k != "time":
                hit, v = imgui.input_int(f"{LABELS[k]}##kind", int(v))
            else:
                hit, v = imgui.input_float(f"{LABELS[k]}##kind", float(v), 0.0, 0.0, "%.2f")
                v = round(v, 2)
            if hit:
                v = v if limits is None else type(v)(min(limits[1], max(limits[0], v)))
                if v == was[k] or limits is None and not v.strip():
                    now.pop(k, None)
                else:
                    now[k] = v
        if now:
            kinds[kind] = now
            if imgui.button("As it was"):
                kinds.pop(kind)
        else:
            kinds.pop(kind, None)

    def stage_fields(self, spec):
        goals = strategy.GOALS
        _, spec["goal"] = combo("Goal", spec["goal"], list(goals), [v[0] for v in goals.values()])
        imgui.text_disabled(goals[spec["goal"]][1])
        if spec["goal"] == "survive":
            _, spec["minutes"] = imgui.slider_float("Minutes", float(spec["minutes"]), 0.5, 30.0, "%.1f")
        elif spec["goal"] == "gather":
            _, n = imgui.input_int("Ore to gather", int(spec["ore"]), 100)
            spec["ore"] = min(50000, max(50, n))
        elif spec["goal"] == "reach" and not spec["place"]:
            imgui.text_wrapped("Put the mark on the map with the brush of that name.")
        if spec["goal"] != "survive":
            _, spec["par"] = imgui.slider_int("Minutes for a star (0: any)", int(spec["par"]), 0, 60)
        _, spec["spare"] = imgui.slider_int("Losses for a star", int(spec["spare"]), 0, 100)
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])
        _, spec["hint"] = imgui.input_text("A hint", spec["hint"])
        self._land(spec)
        self._sides(spec)
        self._events(spec)

    def _land(self, spec):
        imgui.separator_text("The ground")
        _, spec["theme"] = combo("Looks", spec["theme"], list(strategy.THEMES), list(strategy.THEMES.values()))
        if strategy.by_hand(spec):
            imgui.text(f"Laid out by hand, {spec['map']['n']} cells across")
            if imgui.button("Back to the seed's ground"):
                strategy.forget(spec)
                self.chosen()
            return
        _, n = imgui.slider_int("Cells across", int(spec["size"]) // 2, strategy.SIZES[0] // 2, strategy.SIZES[1] // 2)
        spec["size"] = n * 2
        imgui.same_line()
        imgui.text_disabled(f"x 2 = {spec['size']}")
        _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
        if imgui.button("Another"):
            spec["seed"] = int(spec["seed"]) + 1
        imgui.same_line()
        if imgui.button("Draw it all by hand"):
            strategy.blank(spec)
            self.chosen()

    def _sides(self, spec):
        imgui.separator_text("Who fights")
        sides = spec["sides"]
        for i, s in enumerate(sides):
            imgui.push_id(f"side{i}")
            if imgui.collapsing_header(f"{i + 1}. {strategy.side_name(s, i)}###head"):
                _, s["name"] = imgui.input_text("Name", s["name"])
                hit, s["people"] = combo("People", s["people"], list(FACTIONS), [v["title"] for v in FACTIONS.values()])
                if hit:  # (what stood there can't be theirs)
                    spec["units"] = [u for u in spec["units"] if u["side"] != i]
                    self.pick = None
                    s["allow"] = None
                if i:
                    _, s["who"] = combo("Played by", s["who"], ["computer", "friend"],
                                        [strategy.WHO["computer"], strategy.WHO["friend"]])
                    _, s["level"] = combo("As the computer", s["level"], list(strategy.SKILLS),
                                          list(strategy.SKILLS.values()))
                _, s["team"] = imgui.slider_int("Team", int(s["team"]), 0, 3)
                _, s["starts"] = combo("Starts with", s["starts"], list(strategy.STARTS),
                                       list(strategy.STARTS.values()))
                for k, label in (("ore", "Ore"), ("gas", "Gas")):
                    _, n = imgui.input_int(label, int(s[k]), 50)
                    s[k] = min(50000, max(0, n))
                self._allow(s)
                if i and len(sides) > 2 and imgui.button("Take this side out"):
                    sides.pop(i)
                    spec["units"] = [dict(u, side=u["side"] - (u["side"] > i)) for u in spec["units"] if u["side"] != i]
                    self.pick = None
                    imgui.pop_id()
                    break
            imgui.pop_id()
        if len(sides) < 4 and imgui.button("Another side"):
            sides.append(
                dict(copy.deepcopy(proj.DEFAULTS_STRATEGY_SIDE), people=list(FACTIONS)[len(sides) % len(FACTIONS)],
                     team=1))

    def _allow(self, s):
        """What a side may make, if not everything."""
        hit, some = imgui.checkbox("Only some things may be made", s["allow"] is not None)
        ours = [k for k, v in KINDS.items() if v["people"] == s["people"]]
        if hit:
            s["allow"] = list(ours) if some else None
        if s["allow"] is None:
            return
        for j, k in enumerate(ours):
            if j % 2:
                imgui.same_line(150 * self.ed.pad.scale)
            hit, on = imgui.checkbox(f"{title(self.st['kinds'], k)}###may{k}", k in s["allow"])
            if hit and on:
                s["allow"].append(k)
            elif hit:
                s["allow"].remove(k)

    # ---- what happens on the way
    def _events(self, spec):
        imgui.separator_text("What happens on the way")
        events = spec["events"]
        for i, e in enumerate(events):
            if imgui.selectable(f"{i + 1}. {self._said(e)}###event{i}", i == self.event):
                self.event = i
        if imgui.button("Add##event"):
            events.append({"when": {"time": 60}, "do": [copy.deepcopy(strategy.DOES["say"][1])], "again": None})
            self.event = len(events) - 1
        self.event = min(max(0, self.event), max(0, len(events) - 1))
        if not events:
            return
        imgui.same_line()
        if imgui.button("Remove##event"):
            events.pop(self.event)
            for e in events:  # (those that waited for it, or for one after it)
                for k in ("told", "after"):
                    v = e["when"].get(k)
                    n = v if k == "told" else v[0] if v else None
                    if n is not None and n >= self.event:
                        n = max(0, n - 1)
                        e["when"][k] = n if k == "told" else [n, v[1]]
            return
        self._event(events[self.event], self.event)

    def _said(self, e):
        """An event in a few words."""
        when = next(iter(e["when"]), None)
        v = e["when"].get(when)
        words = strategy.WHENS.get(when, (str(when), 0))[0].lower()
        if when == "time":
            words = f"at {war_match.war_view.clock(v)}"
        do = e["do"][0] if e["do"] else ["nothing"]
        more = do[2] if do[0] == "say" else f"{do[3]} {title(self.st['kinds'], do[2])}" if do[0] == "spawn" and \
            do[2] in KINDS else do[0]
        return f"{words}: {str(more)[:34]}"

    def _event(self, e, i):
        imgui.push_id(f"event{i}")
        when, sides = e["when"], self.spec["sides"]
        for k in list(when):
            if k in ("side", "tag", "count"):
                continue
            left = [q for q in strategy.WHENS if q == k or q not in when and (q != "told" or i)]
            hit, new = combo(f"Waits for##{k}", k, left if k in left else [k] + left,
                             [strategy.WHENS.get(q, (q, 0))[0] for q in (left if k in left else [k] + left)])
            if hit and new != k:
                when.pop(k)
                when[new] = copy.deepcopy(strategy.WHENS[new][1])
                break
            self._waits(when, k, i)
        if len(when) < 5 and imgui.button("And wait for..."):
            new = next((q for q in strategy.WHENS if q not in when and (q != "told" or i)), None)
            if new:
                when[new] = copy.deepcopy(strategy.WHENS[new][1])
        if len([k for k in when if k not in ("side", "tag", "count")]) > 1:
            imgui.same_line()
            if imgui.button("One thing less"):
                when.pop([k for k in when if k not in ("side", "tag", "count")][-1])
        if {"has", "ore", "inside"} & set(when):
            _, when["side"] = combo("Whose", when.get("side", 0), range(len(sides)),
                                    [strategy.side_name(s, j) for j, s in enumerate(sides)])
        else:
            when.pop("side", None)
        hit, on = imgui.checkbox("Again and again", e.get("again") is not None)
        if hit:
            e["again"] = 60 if on else None
        if e.get("again") is not None:
            _, n = imgui.input_int("Seconds between", int(e["again"]), 5)
            e["again"] = min(3600, max(1, n))
        for j, d in enumerate(list(e["do"])):
            imgui.push_id(j)
            imgui.separator()
            hit, new = combo("Then", d[0], list(strategy.DOES) if d[0] in strategy.DOES else [d[0], *strategy.DOES])
            if hit and new != d[0]:
                e["do"][j] = copy.deepcopy(strategy.DOES[new][1])
            elif self._does(d) or imgui.button("Not this") and len(e["do"]) > 1:
                e["do"].pop(j)
                imgui.pop_id()
                break
            imgui.pop_id()
        if imgui.button("And then..."):
            e["do"].append(copy.deepcopy(strategy.DOES["say"][1]))
        imgui.pop_id()

    def _waits(self, when, k, i):
        """The settings of one thing an event waits for."""
        v = when[k]
        if k == "time":
            _, n = imgui.input_int("Seconds", int(v), 5)
            when[k] = max(0, n)
        elif k == "ore":
            _, n = imgui.input_int("Ore", int(v), 100)
            when[k] = max(0, n)
        elif k == "has":
            kind, n = next(iter(v.items()))
            _, kind = combo("Has", kind, list(KINDS), [title(self.st["kinds"], q) for q in KINDS])
            _, n = imgui.slider_int("How many", int(n), 1, 40)
            when[k] = {kind: n}
        elif k == "inside":
            self._where(v, 0, "Where")
            _, v[2] = imgui.slider_float("How near", float(v[2]), 1.0, 15.0, "%.0f")
            _, tag = imgui.input_text("Tagged (or anybody)", when.get("tag", ""))
            when.pop("tag", None)
            if tag:
                when["tag"] = tag
        elif k in ("gone", "flag"):
            _, when[k] = imgui.input_text("Tag" if k == "gone" else "Flag", str(v))
            if k == "gone":
                _, when["count"] = imgui.slider_int("How many of them", int(when.get("count", 1)), 1, 40)
        elif k == "razed" and not isinstance(v, list):
            _, when[k] = combo("Side", v, range(len(self.spec["sides"])),
                               [strategy.side_name(s, j) for j, s in enumerate(self.spec["sides"])])
        elif k == "told":
            _, when[k] = combo("Event", min(v, i - 1), range(i), [f"{j + 1}" for j in range(i)])

    def _where(self, row, k, label):
        """A place: where it is now, and a button to choose it on the map."""
        if imgui.button(f"{label}: {row[k]:g}, {row[k + 1]:g}###{label}{k}"):
            self.placing = (row, k)

    def _does(self, d):
        """The settings of one thing an event does. True: it's to be taken out."""
        sides, kinds = self.spec["sides"], self.st["kinds"]
        names = [strategy.side_name(s, j) for j, s in enumerate(sides)]
        what = d[0]
        if what == "say":
            _, d[1] = imgui.input_text("Who", d[1])
            _, d[2] = imgui.input_text("Says", d[2])
        elif what == "spawn":
            d += [None, ""][len(d) - 8:] if len(d) < 8 else []
            _, d[1] = combo("Side", min(d[1], len(sides) - 1), range(len(sides)), names)
            _, d[2] = combo("What", d[2], list(KINDS), [title(kinds, q) for q in KINDS])
            _, d[3] = imgui.slider_int("How many", int(d[3]), 1, 40)
            self._where(d, 4, "Come at")
            hit, order = combo("And", d[6][0] if d[6] else "", list(ORDERS), list(ORDERS.values()))
            if hit:
                d[6] = [order, d[4], d[5]] if order else None
            if d[6] and len(d[6]) == 3:
                self._where(d[6], 1, "Towards")
            _, d[7] = imgui.input_text("Tag", d[7] or "")
        elif what == "give":
            _, d[1] = combo("Side", d[1], range(len(sides)), names)
            _, d[2] = imgui.input_int("Ore", int(d[2]), 50)
            _, d[3] = imgui.input_int("Gas", int(d[3]), 50)
            d[2:4] = [max(0, d[2]), max(0, d[3])]
        elif what == "light":
            self._where(d, 2, "Where")
            _, d[4] = imgui.slider_float("Wide", float(d[4]), 1.0, 20.0, "%.0f")
            _, n = imgui.input_int("Seconds", int(d[5]), 5)
            d[5] = min(3600, max(1, n))
        elif what == "order":
            _, d[1] = imgui.input_text("Tag", d[1])
            hit, order = combo("Do", d[2][0], ["attack", "move"], [ORDERS["attack"], ORDERS["move"]])
            if hit:
                d[2][0] = order
            if len(d[2]) == 3:
                self._where(d[2], 1, "Towards")
        elif what == "flag":
            _, d[1] = imgui.input_text("Flag", d[1])
        elif what == "win":
            _, d[1] = imgui.slider_int("Team", int(d[1]), 0, 3)
        return False
