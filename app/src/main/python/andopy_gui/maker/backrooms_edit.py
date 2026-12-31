"""The editor's side for the mode "backrooms": the Game tab's fields (who you are, the words), the Wanders tab
(each one's levels and their order, what gets you out, how far that is, the light, who's about, what's left lying, how
often it shifts, the anchors, the notes) and, on the right, one of its levels from above, as far as you care to drag it:
there's no end to it. Where you begin, the way on, what has to be worked and all that lies about are marked. Another
shift shows how it'll be when it has changed. Play here begins the wander.
"""

import math

import numpy as np

from andopy_gui import imgui, scene
from andopy_gui.maker import backrooms, stages_edit
from andopy_gui.maker import project as proj
from andopy_gui.maker.stages_edit import col, combo
from procibattle import backrooms as B

PX, ACROSS = 3, 3                               # pixels a cell; chunks drawn to each side of the middle
PEOPLES = {"human": "Human", "patched": "Masked wanderer", "aumbrel": "Aumbrel", "grown": "Grown, with a shell",
           "cut": "Cut crystal", "engine": "Engine folk", "robot": "Robot"}
PARTS = {"": "None", "cyborg": "New limbs", "wolf": "Showing through torn skin"}
ROLES = {"civilian": "Everyday", "crew": "Ship's crew", "engineer": "Engineer", "officer": "Officer", "pilot": "Pilot",
         "guard": "Guard", "trader": "Trader", "suit": "Space suit", "armour": "Power armour"}
MARKS = {  # what's marked: (its name, a colour, how big)
    "start": ("Where you begin", (0.35, 1.0, 0.45), 6), "exit": ("The way on", (1.0, 0.30, 0.25), 7),
    "work": ("What has to be worked", (1.0, 0.5, 0.2), 6), "find": ("Lost things", (1.0, 0.45, 0.8), 6),
    "way": ("A hidden way", (0.7, 0.5, 1.0), 6), "note": ("Notes", (0.95, 0.95, 0.9), 3),
    "battery": ("Batteries, drinks, keys", (0.45, 0.85, 1.0), 3), "anchor": ("Reality anchors", (0.2, 0.6, 1.0), 5),
    "locker": ("Lockers to hide in", (0.6, 0.65, 0.6), 3),
}
SORT = {"drink": "battery", "key": "battery", "battery": "battery", "note": "note", "anchor": "anchor", "find": "find",
        "locker": "locker", **dict.fromkeys(backrooms.EXITS + ("ghost", "ladder", "slide", "hub"), "exit"),
        **dict.fromkeys(backrooms.WORKS, "work"), **dict.fromkeys(backrooms.WAYS, "way")}


def picture(world, middle, across=ACROSS, px=PX):
    """The level from above, round a chunk: (h, w, 3) of uint8, z down; and what's in it: [(sort, x, z)]."""
    n, side = B.N, 2 * across + 1
    out = np.zeros((side * n * px, side * n * px, 3), np.float32)
    marks = []
    paper = np.array(world.level.fog, float)
    paper = 0.30 + 0.70 * paper / max(1e-3, paper.max())
    wide = n * world.cell
    grid = (np.arange(n * px) + 0.5) * world.cell / px
    for i in range(side):
        for j in range(side):
            c = middle[0] + i - across, middle[1] + j - across
            p = world.plan(*c)
            if p is None:
                continue
            up = lambda a: np.repeat(np.repeat(a, px, 0), px, 1).T
            wall, shut = up(p.what) == B.world.WALL, up(p.shut)
            lit = np.full(wall.shape, 0.16, np.float32)
            for x, _, z, r, g, b, reach, _ in p.lamps:
                d = np.hypot(grid[None] - x, grid[:, None] - z)
                lit += 0.10 * max(r, g, b) * np.clip(1 - d / max(1e-3, reach), 0, 1) ** 2
            floor = np.minimum(lit, 0.85)[..., None] * paper
            if world.level.water is not None:
                deep = np.clip((world.level.water - up(p.floor)) / 2.0, 0, 1)[..., None]
                floor = np.where(deep > 0, floor * (1 - deep * 0.7) * (0.5, 0.95, 1.0), floor)
            floor = np.where(shut[..., None] & ~wall[..., None], (0.55, 0.38, 0.2), floor)
            out[j * n * px:(j + 1) * n * px, i * n * px:(i + 1) * n * px] = np.where(wall[..., None], 0.035, floor)
            for s in p.spots:
                sort = SORT.get(s["kind"]) or (s["kind"] == "drawers" and SORT.get(s.get("holds")))
                if sort:
                    marks.append((sort, c[0] * wide + s["x"], c[1] * wide + s["z"]))
    return (np.clip(out, 0, 1) * 255).astype(np.uint8), marks


class Designer(stages_edit.Canvas):
    """The editor's backrooms side (see the module doc). On its plane x and y are the level's x and z, in metres."""

    PART, STAGES, DEFAULTS = "backrooms", "wanders", proj.DEFAULTS_BACKROOMS_WANDER
    KIND, TAB = "wander", "Wanders"
    SCRIPT = '''"""This game's hooks: the game is a maker.backrooms_play.Wanders, and game.run its backrooms.Run."""


def on_level(game, name):
    if name == "garage":
        game.run.bag["battery"] += 1
        game.say("Somebody's left you batteries. That was kind.")


def on_caught(game, kind):
    game.say("Next time, throw something the other way.")
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.shown, self.later = 0, 0                    # which of the wander's levels, and how many shifts on
        self.worker, self.world, self.art = stages_edit.Worker(4), None, None
        self.start, self.marks, self.where = (0.0, 0.0), [], (0, 0)
        self.hidden = set()                              # sorts of marks that aren't shown

    def settings(self):
        return backrooms.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.shown = self.later = 0

    # ---- the level as it is
    def level(self):
        names = self.names()
        return names[min(self.shown, len(names) - 1)]

    def names(self):
        """The wander's levels, and the places aside that it may lead to."""
        spec = self.spec
        names = backrooms.levels(spec) or [B.ORDER[0]]
        return names + [n for w, n in backrooms.PLACES.items() if n in B.LEVELS and n not in names and spec["luck"] > 0
                        and (w != "funrooms" or spec["funrooms"])]

    def made(self):
        """Sees to it that there's a picture of the chosen level about the middle of the view: the last one, while
        another's being made."""
        spec = self.spec
        if backrooms.problems(spec):
            return
        name, later = self.level(), self.later
        wide = B.N * float(spec["cell"])
        middle = (0, 0) if self.scale is None else tuple(int(math.floor(q / wide)) for q in self.centre)
        key = repr((name, later, [spec[k] for k in ("seed", "goal", "size", "cell", "light", "items", "luck",
                                                    "funrooms",
                                                    "anchors")]))
        old = self.world if self.world is not None and self.world[0] == key else None

        def make(plan=dict(spec)):
            if old is None:
                run = backrooms.Run(dict(plan, levels=[name] if B.level(name).number is not None else []),
                                    lambda: float(later) * float(plan["hours"]))
                if run.level.name != name:
                    run.enter(name)
                w, start = run.world, (run.x, run.z)
            else:
                w, start = old[1:]
            x, z = (middle[0] + 0.5) * wide, (middle[1] + 0.5) * wide
            w.walk([(x + i * wide * 2, z + j * wide * 2) for i in (-1, 0, 1) for j in (-1, 0, 1)])
            return (key, w, start), middle, *picture(w, middle)
        got = self.worker.ask((key, middle), make)
        if got is not None and (self.art is None or got[2] is not self.art[1]):
            if self.world is None or self.world[0] != got[0][0]:
                self.scale = None
            self.world, self.where, self.marks = got[0], got[1], got[3]
            self.start = got[0][2]
            if self.art is not None:
                self.art[0].delete()
            self.art = scene.Texture(got[2], smooth=False, mipmaps=False), got[2]

    # ---- the view
    def draw(self, f):
        dl, k = imgui.get_background_draw_list(), self.ed.pad.scale
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(0.02, 0.02, 0.02))
        self.made()
        if self.art is None:
            return
        wide = B.N * self.world[1].cell
        if self.scale is None:
            self.fit(f, self.start[0] - wide, self.start[1] - wide, self.start[0] + wide, self.start[1] + wide)
        a = self.px(f, (self.where[0] - ACROSS) * wide, (self.where[1] - ACROSS) * wide)
        b = self.px(f, (self.where[0] + ACROSS + 1) * wide, (self.where[1] + ACROSS + 1) * wide)
        dl.add_image(self.art[0].id, a, b, (0, 1), (1, 0))
        for sort, x, z in [*self.marks, ("start", *self.start)]:
            if sort in self.hidden:
                continue
            p, (_, colour, r) = self.px(f, x, z), MARKS[sort]
            dl.add_circle_filled(p, r * k, col(*colour), 12 if r > 4 else 6)
            dl.add_circle(p, r * k, col(0, 0, 0, 0.7), 12 if r > 4 else 6, 1.2 * k)
        for g in self.world[1].goals:                    # farther off than there's a picture of
            x, z = ((q + 0.5) * wide for q in g["at"])
            if max(abs(g["at"][0] - self.where[0]), abs(g["at"][1] - self.where[1])) > ACROSS:
                p = self.px(f, x, z)
                dl.add_circle(p, 9 * k, col(*MARKS["exit"][1], 0.6), 16, 2 * k)
        if self.start is not None:                       # a metre rule
            x, y = self.ed.panel_w + 16 * k, f.height - 18 * k
            dl.add_line((x, y), (x + 10 * self.scale, y), col(1, 1, 1, 0.8), 2 * k)
            dl.add_text((x, y - 18 * k), col(1, 1, 1, 0.8), "10 m")

    def overlay(self, f):
        self._begin_overlay(f)
        spec, k = self.spec, self.ed.pad.scale
        imgui.text(backrooms.words(spec))
        imgui.text_disabled(f"A star within {round(backrooms.par(spec))} minutes")
        names = self.names()
        self.shown = min(self.shown, len(names) - 1)
        imgui.set_next_item_width(190 * k)
        _, name = combo("##level", names[self.shown], names, [self._title(n) for n in names])
        self.shown = names.index(name)
        if self.art is None or self.world is None:
            imgui.text_disabled("Hanging the paper...")
        imgui.text(f"After {self.later * float(spec['hours']):g} hours")
        imgui.same_line()
        if imgui.button("Shift it"):
            self.later += 1
        if self.later:
            imgui.same_line()
            if imgui.button("Now"):
                self.later = 0
        here = {q[0] for q in self.marks} | {"start"}
        for sort, (says, colour, _) in MARKS.items():
            if sort in here:
                imgui.push_style_color(imgui.Col_.text, (*colour, 1.0))
                _, on = imgui.checkbox(says, sort not in self.hidden)
                imgui.pop_style_color()
                (self.hidden.discard if on else self.hidden.add)(sort)
        wrong = backrooms.problems(spec) or [self.error or self.worker.error]
        if wrong[0]:
            imgui.push_text_wrap_pos(250 * k)
            imgui.text_colored((1, 0.6, 0.4, 1), wrong[0])
            imgui.pop_text_wrap_pos()
        else:
            imgui.text_disabled("Drag it as far as you like.")
        imgui.end()

    @staticmethod
    def _title(name):
        L = B.level(name)
        return f"{L.number}: {L.title}" if L.number is not None else L.title

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("The backrooms")
        _, st["unlock"] = imgui.checkbox("Each wander opens the next", bool(st["unlock"]))
        imgui.separator_text("Who you are")
        who = st["who"]
        _, who["people"] = combo("People", who["people"], PEOPLES, list(PEOPLES.values()))
        _, who["parts"] = combo("Machine parts", who["parts"], PARTS, list(PARTS.values()))
        _, who["role"] = combo("Clothes", who["role"], ROLES, list(ROLES.values()))
        _, n = imgui.input_int("Looks", int(who["looks"]))
        who["looks"] = max(1, n)
        imgui.text_disabled("A headset shows their hands.")
        self._words()

    def stage_fields(self, spec):
        self._levels(spec)
        _, spec["goal"] = combo("What gets you out", spec["goal"], backrooms.GOALS, list(backrooms.GOALS.values()))
        if spec["goal"] == "find":
            self._whole(spec, "How many", "count")
        elif spec["goal"] == "survive":
            self._whole(spec, "Minutes", "minutes")
        self._whole(spec, "A star within (0: by the levels)", "par")
        self._whole(spec, "Chances", "chances")
        imgui.separator_text("The place")
        self._slide(spec, "How far things are", "size", "%.0f")
        self._slide(spec, "Room size", "cell", "%.2f m a square")
        self._slide(spec, "Light", "light")
        _, spec["outages"] = imgui.checkbox("The lamps go out now and then", bool(spec["outages"]))
        self._slide(spec, "What's left lying about", "items")
        self._slide(spec, "How fast batteries go", "batteries", most=4)
        self._slide(spec, "Moved, if not found (minutes)", "patience")
        imgui.separator_text("Who's about")
        self._slide(spec, "How many at a time", "creatures", "%.0f")
        self._slide(spec, "How sharp they are", "sharp")
        self._slide(spec, "How fast nerves go", "fear")
        imgui.separator_text("Shifting")
        _, v = imgui.input_float("Hours till it shifts", float(spec["hours"]), 0.5, 3.0, "%.2f")
        spec["hours"] = round(min(1000.0, max(0.01, v)), 3)
        self._slide(spec, "Each hidden way, in 100 chunks", "luck", "%.1f", most=20)
        _, spec["funrooms"] = imgui.checkbox("One leads to the playrooms", bool(spec["funrooms"]))
        _, spec["hub"] = imgui.checkbox("Ways to the hub and its street", bool(spec["hub"]))
        self._slide(spec, "Reality anchors to find", "anchors")
        self._slide(spec, "An anchor holds (chunks round it)", "anchor_reach", "%.0f")
        self._slide(spec, "Anchors down at a time", "anchor_most", "%.0f")
        _, spec["anchor_first"] = imgui.checkbox("Begins with an anchor", bool(spec["anchor_first"]))
        imgui.separator_text("Words")
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])
        changed, text = imgui.input_text_multiline("##notes", "\n".join(spec["notes"]), (-1, 90 * self.ed.pad.scale))
        if changed:
            spec["notes"] = [q for q in text.split("\n")] if text else []
        imgui.text_disabled("Notes of your own, one to a line (none: the game's)")
        _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
        spec["seed"] = max(0, spec["seed"])

    def _levels(self, spec):
        """Which levels, and in what order."""
        imgui.text("Levels, from the top down")
        names = list(spec["levels"]) or list(B.ORDER)
        changed = False
        for n, name in enumerate(names):
            if imgui.small_button(f"Up##l{n}") and n:
                names[n - 1], names[n], changed = names[n], names[n - 1], True
                break
            imgui.same_line()
            if imgui.small_button(f"Leave out##l{n}") and len(names) > 1:
                names.pop(n)
                changed = True
                break
            imgui.same_line()
            imgui.text(self._title(name) if name in B.LEVELS else f"{name}?")
        more = [n for n in B.ORDER if n not in names]
        if more:
            _, name = combo("##more", "", ["", *more], ["Add another...", *(self._title(n) for n in more)])
            if name:
                names.append(name)
                changed = True
        if changed:
            spec["levels"] = [] if names == list(B.ORDER) else names

    @staticmethod
    def _limits(name):
        return next(q[1:] for q in backrooms.LIMITS if q[0] == name)

    def _slide(self, spec, says, name, form="%.1f", most=None):
        lo, hi = self._limits(name)
        _, v = imgui.slider_float(says, float(spec[name]), float(lo), float(most or hi), form)
        spec[name] = int(round(v)) if form == "%.0f" else round(v, 2)

    def _whole(self, spec, says, name):
        lo, hi = self._limits(name)
        _, n = imgui.input_int(says, int(spec[name]))
        spec[name] = min(hi, max(lo, n))
