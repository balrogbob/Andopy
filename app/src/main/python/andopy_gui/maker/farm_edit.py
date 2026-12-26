"""The editor's farming side (mode "farm"): the Game tab's fields (whose voice is on the radio), the Farms tab (each
farm's goal, days, season, machines and crops) and, on the right, the chosen farm's land from above, with the lane up
the middle. Drag a field up or down the lane, or over it to the other side; tap one to choose it, and drag the squares
on its edges to make it bigger or smaller. That lays the fields out by hand, from the usual seven. Play here farms it.
"""

import math

from andopy_gui import imgui
from andopy_gui.maker import farm, stages_edit
from andopy_gui.maker import project as proj
from andopy_gui.maker.stages_edit import col, combo
from procibattle import farmland as F

GRASS, LANE = (0.36, 0.5, 0.24), (0.62, 0.55, 0.42)
GROUND = {"stubble": (0.76, 0.66, 0.38), "grass": (0.45, 0.66, 0.28), "ploughed": (0.36, 0.25, 0.17),
          "seedbed": (0.5, 0.37, 0.25)}
CROP = (0.84, 0.7, 0.24)
# what stands where, to go by: x, z, half its size each way, and what it is
ABOUT = ((16, 26, 7, 6, "House"), (50, 20, 7, 7, "Barn"), (30, 17, 7, 3, "Store"), (60, -14, 14, 14, "Yard"),
         (4, -160, 6, 6, "Merchant"))
NAMES = {"stubble": "Stubble", "grass": "Grass", "ploughed": "Ploughed", "seedbed": "Ready to sow"}


def start_name(start):
    return NAMES.get(start) or F.CROPS[start].title


class Designer(stages_edit.Canvas):
    """The editor's farming side (see the module doc). On its plane the lane runs up the view: x goes left, z up."""

    PART, STAGES, DEFAULTS = "farm", "farms", proj.DEFAULTS_FARM_FARM
    KIND, TAB = "farm", "Farms"
    SCRIPT = '''"""This game's hooks: the game is a maker.farm_play.Farms, game.farm the procibattle farmland.Farm."""


def on_day(game, day):
    if day == 1:
        game.say("Your first morning. The kettle's on.")


def on_worked(game, field, job):
    game.flags[job] = game.flags.get(job, 0) + 1


def on_order(game, order):
    game.farm.coins += 50
    game.tell("They were so pleased they put in another 50 coins")
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.picked, self.grab, self.hold = None, 0.0, "move"       # the field chosen, and what a finger has of it
        self.new_machine = "classic"

    def settings(self):
        return farm.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.picked = None

    def fields(self):
        return farm.fields(self.spec)

    def change(self, k, **new):
        """Changes field k, laying them all out by hand if they weren't."""
        spec = self.spec
        spec["fields"] = self.fields()
        spec["fields"][k].update(new)

    # ---- the view
    @staticmethod
    def box(f):
        """A field's rectangle on the plane: left, top, right, bottom."""
        near, far = F.VERGE, F.VERGE + f["across"]
        a, b = (-far, -near) if f["side"] == "yard" else (near, far)
        return a, -f["at"] - f["along"] / 2, b, -f["at"] + f["along"] / 2

    def grips(self, f):
        """The squares on a field's edges: what each changes, and where it is."""
        a, top, b, low = self.box(f)
        return (("across", (a if f["side"] == "yard" else b, (top + low) / 2)), ("top", ((a + b) / 2, top)),
                ("low", ((a + b) / 2, low)))

    def _words_at(self, dl, p, words, c=(1, 1, 1)):
        w, h = imgui.calc_text_size(words)
        dl.add_text((p[0] - w / 2 + 1, p[1] - h / 2 + 1), col(0, 0, 0, 0.8), words)
        dl.add_text((p[0] - w / 2, p[1] - h / 2), col(*c), words)

    def draw(self, f):
        if self.scale is None:
            self.fit(f, -110, -F.EDGE, 250, F.EDGE, 0.98)      # (room on the right for the overlay)
        dl, k = imgui.get_background_draw_list(), self.ed.pad.scale

        def rect(a, b, c, d, colour, alpha=1.0):
            dl.add_rect_filled(self.px(f, a, b), self.px(f, c, d), col(*colour, alpha))
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(0.2, 0.28, 0.16))
        rect(-F.EDGE, -F.EDGE, F.EDGE, F.EDGE, GRASS)
        rect(-3, -F.EDGE, 3, F.EDGE, LANE)
        for x, z, w, h, name in ABOUT:
            rect(-x - w, -z - h, -x + w, -z + h, (0.55, 0.42, 0.34) if name != "Yard" else LANE)
            if self.scale > 1.2 * k:
                self._words_at(dl, self.px(f, -x, -z), name)
        for i, fld in enumerate(self.fields()):
            a, top, b, low = self.box(fld)
            rect(a, top, b, low, GROUND.get(fld["start"], CROP))
            mine, sel = fld["price"] == 0, self.picked == i
            # the gate to the lane
            x = a if fld["side"] == "far" else b
            dl.add_line(self.px(f, x, -fld["at"]), self.px(f, math.copysign(3, x), -fld["at"]), col(*LANE),
                        max(2.0, 5 * self.scale))
            dl.add_rect(self.px(f, a, top), self.px(f, b, low), col(1, 1, 1) if sel else
                        col(0.95, 0.85, 0.35) if mine else col(0.2, 0.15, 0.1), 0, (3 if sel else 2) * k)
            line = imgui.get_text_line_height()
            x, y = self.px(f, (a + b) / 2, (top + low) / 2)
            self._words_at(dl, (x, y - line / 2), fld["title"])
            self._words_at(dl, (x, y + line / 2), "yours" if mine else f"{fld['price']:,}", (1, 0.95, 0.7))
            if sel:
                for _, p in self.grips(fld):
                    x, y = self.px(f, *p)
                    dl.add_rect_filled((x - 7 * k, y - 7 * k), (x + 7 * k, y + 7 * k), col(1, 1, 1))
                    dl.add_rect((x - 7 * k, y - 7 * k), (x + 7 * k, y + 7 * k), col(0, 0, 0), 0, 1.5 * k)

    def overlay(self, f):
        self._begin_overlay(f)
        spec, every = self.spec, self.fields()
        imgui.text(farm.words(spec))
        imgui.text_disabled(f"Three stars within {farm.par(spec)} days"
                            + (f", {spec['limit']} at the most" if spec["limit"] else ""))
        if self.picked is not None and self.picked < len(every):
            self._field(every[self.picked], len(every))
        else:
            imgui.text_disabled("Tap a field to change it, or drag it along the lane.")
        if len(every) < F.MOST_FIELDS and imgui.button("Another field"):
            new = farm.another(every)
            if new is None:
                self.error = "There's no room left beside the lane"
            else:
                spec["fields"], self.picked, self.error = every + [new], len(every), ""
        if spec["fields"] is not None:
            imgui.same_line()
            if imgui.button("The usual seven"):
                spec["fields"], self.picked = None, None
        wrong = farm.problems(spec)
        if wrong or self.error:
            imgui.text_colored((1, 0.6, 0.4, 1), (wrong or [self.error])[0][:70])
        imgui.end()

    def _field(self, fld, count):
        k, wide = self.picked, 150 * self.ed.pad.scale
        imgui.separator_text(fld["title"])
        imgui.push_item_width(wide)
        changed, title = imgui.input_text("Name##field", fld["title"])
        if changed:
            self.change(k, title=title)
        changed, mine = imgui.checkbox("Yours to begin with", fld["price"] == 0)
        if changed:
            self.change(k, price=0 if mine else max(100, round(fld["across"] * fld["along"] * 0.75, -2)))
        if fld["price"]:
            changed, price = imgui.input_int("Price", int(fld["price"]), 100)
            if changed:
                self.change(k, price=max(1, price))
        changed, start = combo("On it", fld["start"], F.STARTS, [start_name(s) for s in F.STARTS])
        if changed:
            self.change(k, start=start, grown=None)
        if start in F.CROPS:
            grown = 0.8 if fld["grown"] is None else fld["grown"]
            changed, grown = imgui.slider_float("Grown", float(grown), 0.05, 1.0, "%.2f")
            if changed:
                self.change(k, grown=round(grown, 2))
        imgui.text_disabled(f"{fld['across']} by {fld['along']} m")
        imgui.pop_item_width()
        if count > 1 and imgui.button("Take it out"):
            self.spec["fields"] = self.fields()
            self.spec["fields"].pop(k)
            self.picked = None

    # ---- touch
    def press(self, x, y):
        every, near = self.fields(), 16 * self.ed.pad.scale / self.scale
        if self.picked is not None and self.picked < len(every):
            for name, p in self.grips(every[self.picked]):
                if max(abs(p[0] - x), abs(p[1] - y)) < near:
                    self.hold = name
                    return True
        for i, fld in enumerate(every):
            a, top, b, low = self.box(fld)
            if a <= x <= b and top <= y <= low:
                self.picked, self.hold, self.grab = i, "move", -y - fld["at"]
                return True
        self.picked = None
        return False

    def drag(self, x, y):
        every, k = self.fields(), self.picked
        fld = every[k]
        if self.hold == "move":
            for side in ("yard", "far") if x < 0 else ("far", "yard"):          # (over the lane, if there's room)
                at = farm.room(every, k, side, -y - self.grab, fld["along"])
                if at is not None:
                    self.change(k, side=side, at=round(at, 1))
                    break
        elif self.hold == "across":
            self.change(k, across=int(min(F.ACROSS[1], max(F.ACROSS[0], round(abs(x) - F.VERGE)))))
        else:                                                       # one end moves, and the other stays
            sign = 1 if self.hold == "top" else -1
            still = fld["at"] - sign * fld["along"] / 2
            along = int(min(F.ALONG[1], max(F.ALONG[0], round(sign * (-y - still)))))
            while along >= F.ALONG[0]:
                at = still + sign * along / 2
                got = farm.room(every, k, fld["side"], at, along)
                if got is not None and abs(got - at) < 0.01:
                    self.change(k, along=along, at=round(at, 1))
                    break
                along -= 1

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Farming")
        _, st["unlock"] = imgui.checkbox("Each farm opens the next", bool(st["unlock"]))
        _, st["talk"] = imgui.checkbox("The neighbour talks on the radio", bool(st["talk"]))
        if st["talk"]:
            _, st["neighbour"] = imgui.input_text("Their name", st["neighbour"])
        self._words()

    def _set_goal(self, spec, goal):
        spec["goal"], spec["count"] = goal, farm.COUNTS[goal]

    def stage_fields(self, spec):
        goals = list(farm.GOALS)
        changed, goal = combo("Goal", spec["goal"], goals, [farm.GOALS[g] for g in goals])
        if changed and goal != spec["goal"]:
            self._set_goal(spec, goal)
        if spec["goal"] == "sell":
            _, spec["what"] = combo("Of", spec["what"], farm.GOODS, [farm.goods(g) for g in farm.GOODS])
        if spec["goal"] != "fields":
            words = {"coins": "Coins", "sell": "Tonnes" if spec["what"] in F.CROPS else "Bales", "orders": "Times",
                     "herd": "Cows"}[spec["goal"]]
            _, n = imgui.input_int(words, int(spec["count"]), 500 if spec["goal"] == "coins" else 1)
            spec["count"] = min(farm.MOST[spec["goal"]], max(1, n))
        _, n = imgui.input_int("Days (0: any)", int(spec["limit"]))
        spec["limit"] = min(farm.MOST_DAYS, max(0, n))
        _, n = imgui.input_int("3-star days", int(spec["par"]))
        spec["par"] = min(farm.MOST_DAYS, max(0, n))
        imgui.separator_text("To begin with")
        _, n = imgui.input_int("Coins in hand", int(spec["coins"]), 100)
        spec["coins"] = min(10 ** 6, max(0, n))
        _, spec["season"] = combo("Season", spec["season"], F.SEASONS)
        _, spec["herd"] = imgui.slider_int("Cows", int(spec["herd"]), 0, 12)
        self._machines(spec)
        imgui.separator_text("How it goes")
        _, spec["weather"] = combo("Rain", spec["weather"], list(F.WEATHERS))
        _, spec["pace"] = combo("The days go", spec["pace"], list(farm.PACES))
        _, spec["hands"] = imgui.checkbox("There are hands to hire", bool(spec["hands"]))
        _, spec["shop"] = imgui.checkbox("Machines and land can be bought", bool(spec["shop"]))
        self._crops(spec)
        _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])

    def _machines(self, spec):
        imgui.text("In the yard")
        have = spec["machines"]
        for i, name in enumerate(have):
            if imgui.small_button(f"x##m{i}") and len(have) > 1:
                spec["machines"] = have[:i] + have[i + 1:]
                break
            imgui.same_line()
            imgui.text(F.MACHINES[name].title if name in F.MACHINES else str(name))
        names = list(F.MACHINES)
        _, self.new_machine = combo("##new", self.new_machine, names, [F.MACHINES[n].title for n in names])
        imgui.same_line()
        if imgui.button("Add##machine") and len(have) < 24:
            spec["machines"] = have + [self.new_machine]

    def _crops(self, spec):
        """A box for each crop: every one ticked is None."""
        imgui.text("What's grown here")
        grown = list(F.CROPS) if spec["crops"] is None else list(spec["crops"])
        for i, c in enumerate(F.CROPS):
            if i % 3:
                imgui.same_line()
            changed, on = imgui.checkbox(F.CROPS[c].title + f"##crop{c}", c in grown)
            if changed and (on or len(grown) > 1):
                grown = [q for q in F.CROPS if q in grown and q != c or q == c and on]
                spec["crops"] = None if len(grown) == len(F.CROPS) else grown
