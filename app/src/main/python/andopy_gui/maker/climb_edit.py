"""The editor's climbing side (mode "climb"): the Game tab's fields (the player's hands), the Climbs tab (each one's
rock, size, what it takes to win, the light) and, on the right, the chosen climb's wall from the front. Choose what to
put on it and tap where: a hold, a ledge to rest on, a bump or a hollow, a crystal. Drag what's there to move it, or
tap it to choose it, for its kind and size. Moving anything lays that sort of thing out by hand, from how the seed had
it. A red line is as far up as there's a way to go: the next hold's out of reach. Play here climbs it, in a headset.
"""

import math

import numpy as np

from andopy_gui import imgui, scene
from andopy_gui.maker import climb, stages_edit
from andopy_gui.maker import project as proj
from andopy_gui.maker.stages_edit import col, combo
from procibattle import crag as C

SORTS = {"holds": "A hold", "ledges": "A ledge", "bumps": "A bump", "crystals": "A crystal"}
SKINS = {"": "Gloves", **{q: q.capitalize() for q in ("pale", "light", "tan", "olive", "brown", "deep")}}
SLEEVES = {"": "Grey", **{f"cloth_{q}": q.capitalize() for q in ("navy", "denim", "olive", "maroon", "brown")},
           "leather": "Leather"}


def picture(crag):
    """The wall from the front, a pixel a cube, as (h, w, 3) of uint8: its top row first."""
    n = crag.solid.shape[2]
    front = n - 1 - crag.solid[:, :, ::-1].argmax(2)            # how far out each place comes
    stuff = np.take_along_axis(crag.stuff, front[:, :, None], 2)[:, :, 0]
    colours = np.array((*C.ROCKS[crag.rock], (0.0, 0.0, 0.0)))[np.where(stuff > 0, stuff - 1, 6)]
    far = np.pad(front.astype(float), 1, mode="edge")
    over = np.clip(far[1:-1, 1:-1] - far[1:-1, 2:], -2, 3)     # lit from over it: lips are bright, what's under is dark
    side = np.clip(far[1:-1, 1:-1] - far[:-2, 1:-1], -2, 2)
    light = 0.86 + 0.10 * over + 0.05 * side + 0.05 * np.sin(np.arange(crag.nx) * 12.9)[:, None] * np.sin(
        np.arange(crag.ny) * 78.2)[None]
    rgb = np.clip(colours * np.clip(light, 0.45, 1.25)[:, :, None], 0, 1)
    return np.ascontiguousarray((rgb.transpose(1, 0, 2)[::-1] * 255).astype(np.uint8))


class Designer(stages_edit.Canvas):
    """The editor's climbing side (see the module doc). On its plane x goes right, and y down: up the wall is less."""

    PART, STAGES, DEFAULTS = "climb", "climbs", proj.DEFAULTS_CLIMB_CLIMB
    KIND, TAB = "climb", "Climbs"
    SCRIPT = '''"""This game's hooks: the game is a maker.climb_play.Climbs, and game.run its climb.Run."""


def on_ledge(game, n):
    if n == 1:
        game.say("Shake your arms out. There's no hurry up here.")


def on_fall(game, far):
    game.say(f"{far:.0f} metres, and not a scratch. Try the big holds first.")
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.picked, self.grab, self.fitted = None, (0.0, 0.0), None     # picked: (which of SORTS, which of those)
        self.put, self.kind = "", "jug"                 # what a tap puts there ("": nothing), and which hold
        self.worker, self.art = stages_edit.Worker(8), {}
        self.crag, self.wrong, self.high = None, [], 0.0

    def settings(self):
        return climb.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.picked = self.crag = None

    # ---- the wall as it is
    def made(self):
        """The chosen climb's wall: the last one made, while another's being made (None before the first)."""
        spec = self.spec
        if climb.problems(spec) or self.held:           # (not while something's being dragged about)
            return self.crag

        def make(plan=dict(spec)):
            crag = climb.wall(plan)
            return crag, climb.check(plan, crag), crag.climb(), picture(crag)
        key = climb.key(spec) + repr(spec["need"])
        got = self.worker.ask(key, make)
        if got is not None and got[0] is not self.crag:
            size = got[0].p["wide"], got[0].p["tall"]
            if size != self.fitted:
                self.scale, self.fitted = None, size
            self.crag, self.wrong, self.high = got[:3]
            for t in self.art.values():
                t.delete()
            self.art = {id(self.crag): scene.Texture(got[3], smooth=False, mipmaps=False)}
        return self.crag

    def rows(self, sort):
        """The climb's holds (or ledges...) as they are: laid out by hand, or by the seed."""
        rows = self.spec[sort]
        if rows is None and self.crag is not None:
            rows = {"holds": self.crag.holds, "ledges": self.crag.ledges, "bumps": self.crag.bumps,
                    "crystals": self.crag.crystals}[sort]
        return rows or []

    def by_hand(self, sort):
        """Has the climb's holds (or ledges...) laid out by hand, just as they are."""
        if self.spec[sort] is None and self.crag is not None:
            plan = self.crag.plan()
            if sort == "holds" and self.spec["crystals"] is None:       # (the seed hides those among its holds)
                self.spec["crystals"] = plan["crystals"]
            self.spec[sort] = plan[sort]
        return self.spec[sort] is not None

    def add(self, sort, x, y):
        """One more of a sort there: whether there was room."""
        spec = self.spec
        if not self.by_hand(sort) or len(spec[sort]) >= C.MOST[sort]:
            return False
        x, y = self._on(sort, x, y)
        spec[sort].append({"holds": [x, y, self.kind], "ledges": y, "bumps": [x, y, 1.0, 0.3],
                           "crystals": [x, y]}[sort])
        self.picked = sort, len(spec[sort]) - 1
        return True

    def _on(self, sort, x, y):
        """The nearest place on the wall it could be."""
        wide, top = self.spec["wide"] / 2 - 0.1, self.spec["tall"]
        x = round(min(wide, max(-wide, x)), 2)
        return x, round(min(top - 1.0, max(1.5, y)) if sort == "ledges" else min(top - 0.2, max(0.2, y)), 2)

    # ---- the view
    def draw(self, f):
        dl, k = imgui.get_background_draw_list(), self.ed.pad.scale
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(0.13, 0.16, 0.20))
        c = self.made()
        if c is None:
            return
        wide, top = c.p["wide"] / 2, c.top
        if self.scale is None:
            self.fit(f, -wide - 0.8, -top - 0.8, wide + 0.8, 0.8, 0.94)
            room = (f.width - self.ed.panel_w) / self.scale - 2 * wide - 3.2
            self.centre[0] += max(0.0, room) / 2        # (over to the left: what's said about it is on the right)
        dl.add_rect_filled(self.px(f, -99, 0), self.px(f, 99, 9), col(0.20, 0.25, 0.15))
        dl.add_image(self.art[id(c)].id, self.px(f, -wide, -top), self.px(f, wide, 0), (0, 1), (1, 0))
        for n in range(0, int(top) + 1, 2):             # how high it is, up the side
            p = self.px(f, -wide, -n)
            dl.add_line((p[0] - 8 * k, p[1]), p, col(1, 1, 1, 0.6), k)
            w, h = imgui.calc_text_size(f"{n} m")
            dl.add_text((p[0] - w - 11 * k, p[1] - h / 2), col(1, 1, 1, 0.7), f"{n} m")
        if self.high < top and not self.held:
            dl.add_line(self.px(f, -wide, -self.high), self.px(f, wide, -self.high), col(1.0, 0.3, 0.2), 2.5 * k)
        for n, y in enumerate(self.rows("ledges")):
            on = self.picked == ("ledges", n)
            dl.add_line(self.px(f, -wide, -y), self.px(f, wide, -y), col(1, 0.85, 0.3, 1.0 if on else 0.6),
                        (3.5 if on else 2) * k)
        for n, (x, y, big, far) in enumerate(self.rows("bumps")):
            on = self.picked == ("bumps", n)
            dl.add_circle(self.px(f, x, -y), big * self.scale, col(*((1.0, 0.6, 0.3) if far > 0 else (0.4, 0.6, 1.0)),
                                                                  1.0 if on else 0.35), 40, (2.5 if on else 1.2) * k)
        for n, (x, y, kind) in enumerate(self.rows("holds")):
            on, p = self.picked == ("holds", n), self.px(f, x, -y)
            if on or self.held:
                w, h, d = C.HOLDS[kind]
                a = self.px(f, x - w * C.CELL / 2, -y - (h * C.CELL if d < 0 else 0))
                b = self.px(f, x + w * C.CELL / 2, -y + (h * C.CELL if d > 0 else 0))
                dl.add_rect(a, b, col(1, 1, 1, 1.0 if on else 0.4), 0, (2.5 if on else 1.0) * k)
            else:
                dl.add_circle_filled(p, 2.2 * k, col(0.1, 0.1, 0.1, 0.55))
        for n, (x, y) in enumerate(self.rows("crystals")):
            on, p = self.picked == ("crystals", n), self.px(f, x, -y)
            r = (9 if on else 7) * k
            dl.add_circle_filled(p, r, col(0.35, 0.85, 1.0), 6)
            dl.add_circle(p, r, col(1, 1, 1) if on else col(0, 0, 0, 0.6), 6, 1.6 * k)

    def overlay(self, f):
        self._begin_overlay(f)
        spec = self.spec
        t = climb.par(spec)
        imgui.text(climb.words(spec))
        imgui.text_disabled(f"A star within {t // 60}:{t % 60:02d}")
        if self.crag is None:
            imgui.text_disabled("Raising the cliff...")
        imgui.text("A tap puts:")
        names = {"": "nothing", "holds": "a hold", "ledges": "a ledge", "bumps": "a bump", "crystals": "a crystal"}
        for i, (sort, name) in enumerate(names.items()):
            if i % 3:
                imgui.same_line()
            if imgui.radio_button(f"{name}##put", self.put == sort):
                self.put = sort
        if self.put == "holds":
            imgui.set_next_item_width(170 * self.ed.pad.scale)
            _, self.kind = combo("Which", self.kind, list(C.HOLDS), [C.NAMES[q] for q in C.HOLDS])
        if self.picked is not None and spec[self.picked[0]] is not None and \
                self.picked[1] < len(spec[self.picked[0]]):
            self._picked(*self.picked)
        elif not self.put:
            imgui.text_disabled("Drag things about, or tap one.")
        if any(spec[sort] is not None for sort in SORTS) and imgui.button("Put it back as the seed has it"):
            for sort in SORTS:
                spec[sort] = None
            self.picked = None
        wrong = climb.problems(spec) or self.wrong or [self.error or self.worker.error]
        if wrong[0]:
            imgui.push_text_wrap_pos(250 * self.ed.pad.scale)
            imgui.text_colored((1, 0.6, 0.4, 1), wrong[0])
            imgui.pop_text_wrap_pos()
        elif self.crag is not None:
            imgui.text_disabled("There's a way up.")
        imgui.end()

    def _picked(self, sort, n):
        rows, k = self.spec[sort], self.ed.pad.scale
        imgui.separator_text(C.NAMES[rows[n][2]] if sort == "holds" else SORTS[sort])
        imgui.push_item_width(170 * k)
        if sort == "holds":
            _, rows[n][2] = combo("It's", rows[n][2], list(C.HOLDS), [C.NAMES[q] for q in C.HOLDS])
        elif sort == "ledges":
            _, y = imgui.slider_float("How high", float(rows[n]), 1.5, self.spec["tall"] - 1.0, "%.1f m")
            rows[n] = round(y, 2)
        elif sort == "bumps":
            _, r = imgui.slider_float("Across", rows[n][2] * 2, 0.4, 8.0, "%.1f m")
            _, out = imgui.slider_float("Out (or in)", float(rows[n][3]), -1.2, 1.2, "%.2f m")
            rows[n][2:] = [round(r / 2, 2), round(out, 2)]
        imgui.pop_item_width()
        if imgui.button("Take it off"):
            rows.pop(n)
            self.picked = None

    # ---- touch
    def _under(self, x, y):
        """What's nearest to a place on the wall, if anything's near: (which of SORTS, which of those)."""
        near, got = 16 * self.ed.pad.scale / self.scale, []
        for bias, sort in enumerate(("crystals", "holds", "ledges", "bumps")):
            for n, row in enumerate(self.rows(sort)):
                if sort == "ledges":
                    d = abs(y - row) if abs(x) <= self.spec["wide"] / 2 else 99.0
                elif sort == "holds":
                    w, h, deep = C.HOLDS[row[2]]
                    mid = row[1] + (h if deep < 0 else -h) * C.CELL / 2
                    d = math.hypot(max(0, abs(x - row[0]) - w * C.CELL / 2), max(0, abs(y - mid) - h * C.CELL / 2))
                else:
                    d = math.hypot(x - row[0], y - row[1])
                if d < near:
                    got.append((d + bias * near * 0.6, sort, n))
        return min(got)[1:] if got else None

    def press(self, x, y):
        if self.crag is None:
            return False
        y = -y
        got = self._under(x, y)
        if got is None:
            self.picked = None
            return False
        if not self.by_hand(got[0]):
            return False
        row = self.spec[got[0]][got[1]]
        self.picked, self.grab = got, (0.0, y - row) if got[0] == "ledges" else (x - row[0], y - row[1])
        return True

    def drag(self, x, y):
        sort, n = self.picked
        x, y = self._on(sort, x - self.grab[0], -y - self.grab[1])
        if sort == "ledges":
            self.spec[sort][n] = y
        else:
            self.spec[sort][n][:2] = [x, y]

    def release(self, x, y, tap):
        if tap and not self.held and self.put and self.crag is not None and abs(x) <= self.spec["wide"] / 2 and \
                0 <= -y <= self.spec["tall"]:
            self.error = "" if self.add(self.put, x, -y) else "There's no room for another"

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Climbing")
        imgui.text_wrapped("This kind of game is climbed by hand, and needs a VR headset.")
        _, st["unlock"] = imgui.checkbox("Each climb opens the next", bool(st["unlock"]))
        _, st["skin"] = combo("Hands", st["skin"], list(SKINS), list(SKINS.values()))
        if st["skin"]:
            _, st["sleeve"] = combo("Sleeves", st["sleeve"], list(SLEEVES), list(SLEEVES.values()))
        self._words()

    def _cut(self, spec):
        """Nothing that's laid out by hand is off the wall, now it's another size."""
        x, y = spec["wide"] / 2, spec["tall"]
        for sort in SORTS:
            if spec[sort] is not None:
                spec[sort] = [q for q in spec[sort] if (1.5 <= q <= y - 1 if sort == "ledges" else
                                                        abs(q[0]) <= x and q[1] <= y)]
        self.picked = None

    def stage_fields(self, spec):
        _, n = imgui.input_int("Crystals to find first", int(spec["need"]))
        spec["need"] = min(C.MOST["crystals"], max(0, n))
        _, n = imgui.input_int("Seconds (0: any)", int(spec["limit"]), 10)
        spec["limit"] = min(climb.MOST_TIME, max(0, n))
        _, n = imgui.input_int("A star within (0: by the wall)", int(spec["par"]), 5)
        spec["par"] = min(climb.MOST_TIME, max(0, n))
        _, n = imgui.input_int("Falls allowed (0: any)", int(spec["falls"]))
        spec["falls"] = min(99, max(0, n))
        _, v = imgui.slider_float("Small edges tire you", float(spec["tires"]), 0.0, 3.0, "%.1f")
        spec["tires"] = round(v, 1)
        imgui.separator_text("The cliff")
        _, spec["rock"] = combo("Rock", spec["rock"], list(C.ROCKS))
        _, spec["grade"] = combo("How hard", spec["grade"], list(C.GRADES), list(C.GRADES.values()))
        size = spec["wide"], spec["tall"]
        _, v = imgui.slider_float("Tall", float(spec["tall"]), *C.TALL, "%.1f m")
        spec["tall"] = round(v * 2) / 2
        _, v = imgui.slider_float("Wide", float(spec["wide"]), *C.WIDE, "%.1f m")
        spec["wide"] = round(v * 2) / 2
        if size != (spec["wide"], spec["tall"]):
            self._cut(spec)
        changed, usual = imgui.checkbox("Leans as its grade does", spec["lean"] is None)
        if changed:
            spec["lean"] = None if usual else round(self.crag.lean, 2) if self.crag is not None else 0.0
        if spec["lean"] is not None:
            _, v = imgui.slider_float("Leans out (or back)", float(spec["lean"]), *C.LEAN, "%.2f")
            spec["lean"] = round(v, 2)
        _, spec["hour"] = combo("Light", spec["hour"], list(climb.HOURS), list(climb.HOURS.values()))
        _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])
