"""The editor's platformer side (mode "platformer"): the Game tab's fields (the hero, hearts, lives), the Levels
tab (each level's look, seed and difficulty) and, on the right, the chosen level drawn with its own tiles. Pick a
brush and tap or drag to paint tiles or put things down; painting on a level made from a seed lays it out by hand
from there. With Look, drag to move the view, tap a thing to pick it, and drag a picked one to move it. A moment
after a change the level is tried: a line shows a way to the goal, or the words say it can't be reached.
Play here starts on the chosen level.
"""

import copy
import math
import threading

from andopy_gui import imgui
from andopy_gui.maker import platformer, stages_edit
from andopy_gui.maker import project as proj
from andopy_gui.maker.stages_edit import col, combo
from procibattle import platformer as P

TILES = [("#", "Ground"), ("X", "Block"), ("B", "Brick"), ("$", "Bonus"), ("=", "Ledge"), ("H", "Ladder"),
         ("I", "Ice"), ("^", "Spikes"), ("w", "Liquid"), (".", "Clear")]
THINGS = [("start", "Start"), ("goal", "Goal"), ("checkpoint", "Checkpoint"), ("coin", "Coin"), ("gem", "Gem"),
          ("spring", "Spring"), ("foe", "Foe"), ("platform", "Platform"), ("decor", "Decor")]
NAMES = dict([("look", "Look")] + TILES + THINGS)
IN_THE_AIR = ("coin", "gem")                    # placed by the middle; the rest by the feet
FOE_COLOURS = {"walker": (0.8, 0.45, 0.2), "hopper": (0.4, 0.75, 0.3), "flyer": (0.6, 0.5, 0.95),
               "shooter": (0.9, 0.3, 0.3), "spiker": (0.55, 0.55, 0.6)}


class Worker:
    """Slow work done off the window's thread, one piece at a time: ask(key, fn) returns the result once it's
    there, else None (error: why it failed)."""

    def __init__(self):
        self.done, self.thread, self.error = {}, None, ""

    def ask(self, key, fn):
        if key in self.done:
            out, self.error = self.done[key]
            return out
        if self.thread is None or not self.thread.is_alive():
            def run():
                try:
                    out = fn(), ""
                except Exception as e:  # noqa: BLE001  shown in the editor
                    out = None, str(e)
                while len(self.done) > 30:
                    self.done.pop(next(iter(self.done)))
                self.done[key] = out
            self.thread = threading.Thread(target=run, daemon=True)
            self.thread.start()
        return None


class Designer(stages_edit.Canvas):
    """The editor's platformer side (see the module doc)."""

    PART, STAGES, DEFAULTS = "platformer", "levels", proj.DEFAULTS_PLATFORMER_LEVEL
    KIND, TAB = "level", "Levels"
    SCRIPT = '''"""This platformer's hooks: the game is a maker.platformer_play.Platformer, game.run the run."""


def on_level(game, level):
    game.say(f"{level['name']}. Mind the gaps.")


def on_coin(game, count):
    if count == 50:
        game.run.lives += 1
        game.say("Fifty coins: another life!")


def on_stomp(game, foe):
    game.run.score += 50
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.brush, self.foe, self.decor, self.up_down = "look", "walker", None, False
        self.pick = None                             # the place in "things" of the one picked
        self.worker, self.tester = Worker(), Worker()
        self.level_, self.names, self.key = None, [], None
        self.atlas, self.atlas_key = None, None
        self.since, self.grab = 0.0, None            # when the level last changed; where a thing was grabbed

    def settings(self):
        return platformer.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.pick = None

    # ---- the level
    def level(self):
        """The chosen level as last made (a generated one is made off to the side: None until it's there)."""
        spec = self.spec
        key = platformer.level_key(spec)
        if key == self.key:
            return self.level_
        made = None
        if spec["grid"]:
            try:
                made, self.error = platformer.level(spec), ""
            except (ValueError, TypeError, KeyError) as e:
                self.error = str(e)
                return self.level_
        else:
            made = self.worker.ask(key, lambda s=dict(spec): platformer.level(s))
            self.error = self.worker.error if key in self.worker.done else ""
        if made is not None:
            if self.level_ is not None and made.width != self.level_.width and not spec["grid"]:
                self.scale = None
            self.key, self.level_, self.since = key, made, self.ed.t
            self.names = [(c, r, n) for r in range(made.height) for c in range(made.width)
                          if (n := P.tile_name(made, c, r))]
        return self.level_

    @property
    def ready(self):
        """Whether the level shown is the one chosen, as it is now."""
        return self.level() is not None and self.key == platformer.level_key(self.spec)

    def way(self):
        """The way to the goal, [(column, row)], [] if there's none, or None while it isn't known."""
        if not self.ready or self.fingers or self.ed.t - self.since < 0.6 and self.key not in self.tester.done:
            return self.tester.done[self.key][0] if self.key in self.tester.done else None
        return self.tester.ask(self.key, lambda s=copy.deepcopy(self.spec): platformer.route(s) or [])

    def by_hand(self):
        """Makes sure the level is laid out by hand (from what the seed gave it). False while it's being made."""
        if self.spec["grid"]:
            return True
        if not self.ready:
            self.ed.say("The level is still being made.")
            return False
        platformer.bake(self.spec)
        return True

    # ---- painting
    def paint(self, x, y):
        """Uses the brush at a point."""
        c, r = math.floor(x), math.floor(y)
        if not self.by_hand():
            return
        spec = self.spec
        grid = spec["grid"]
        if not (0 <= r < len(grid) and 0 <= c < len(grid[0])):
            return
        if self.brush in dict(TILES):
            if self.brush == ".":
                gone = self.thing_at(x, y)
                if gone is not None and spec["things"][gone]["kind"] not in ("start", "goal"):
                    spec["things"].pop(gone)
                    self.pick = None
                    return
            grid[r] = grid[r][:c] + self.brush + grid[r][c + 1:]
            spec["blocks"].pop(f"{c},{r}", None)
            if self.brush == "$":
                spec["blocks"][f"{c},{r}"] = "coin"
        else:
            self.put(self.brush, c, r)

    def put(self, kind, c, r):
        """Puts a thing in a cell (there is one start and one goal: they move)."""
        spec = self.spec
        e = {"kind": kind, "x": c + 0.5, "y": r + (0.5 if kind in IN_THE_AIR else 1.0)}
        if kind in ("start", "goal"):
            for i, old in enumerate(spec["things"]):
                if old["kind"] == kind:
                    old.update(e)
                    self.pick = i
            return
        if kind == "foe":
            e["type"] = self.foe
        elif kind == "decor":
            names = P.THEMES[spec["theme"]]["decor"]
            e["name"] = self.decor if self.decor in names else names[0]
        elif kind == "platform":
            wide, axis = len(spec["grid"][0]), "y" if self.up_down else "x"
            e.update(y=float(r), axis=axis, w=3, speed=2.0, a=float(max(0, r - 5)) if self.up_down else c + 0.5,
                     b=float(r) if self.up_down else min(wide - 3.5, c + 6.5))
            if e["b"] - e["a"] < 1:
                return
        same = [i for i, t in enumerate(spec["things"]) if t["kind"] == kind and (t["x"], t["y"]) == (e["x"], e["y"])]
        if same:
            self.pick = same[0]
            return
        spec["things"].append(e)
        self.pick = len(spec["things"]) - 1

    def thing_at(self, x, y):
        """The thing nearest a point, within reach, or None (of two in one place, the one picked)."""
        best = None
        for i, e in enumerate(self.spec["things"]):
            ey = e["y"] if e["kind"] in IN_THE_AIR + ("platform",) else e["y"] - 0.5
            d = math.dist((e["x"], ey), (x, y)), i != self.pick
            if d[0] < max(0.75, 16 * self.ed.pad.scale / self.scale) and (best is None or d < best[0]):
                best = d, i
        return None if best is None else best[1]

    # ---- touch
    def press(self, x, y):
        if self.brush != "look":
            self.paint(x, y)
            return True
        k = self.pick
        if self.spec["grid"] and k is not None and k < len(self.spec["things"]) and self.thing_at(x, y) == k:
            self.grab = (x, y)
            return True
        return False

    def drag(self, x, y):
        if self.brush != "look":
            if self.brush in dict(TILES) or self.brush in ("coin", "start", "goal"):
                self.paint(x, y)
            return
        spec = self.spec
        if self.grab is None or self.pick is None or self.pick >= len(spec["things"]):
            return
        e = spec["things"][self.pick]
        c = min(len(spec["grid"][0]) - 1, max(0, math.floor(x)))
        r = min(len(spec["grid"]) - 1, max(0, math.floor(y)))
        old = (e["x"], e["y"])
        e["x"], e["y"] = c + 0.5, r + (0.5 if e["kind"] in IN_THE_AIR else 0.0 if e["kind"] == "platform" else 1.0)
        if e["kind"] == "platform":
            k = 0 if e["axis"] == "x" else 1
            e["a"] += (e["x"], e["y"])[k] - old[k]
            e["b"] += (e["x"], e["y"])[k] - old[k]
        elif e["kind"] == "foe" and old != (e["x"], e["y"]):
            e.pop("range", None)                      # it patrols where it stands now

    def release(self, x, y, tap):
        self.grab = None
        if self.brush == "look" and tap:
            if self.spec["grid"] or self.ready:
                if not self.spec["grid"]:             # things can only be picked once they're laid out by hand
                    return
                self.pick = self.thing_at(x, y)

    # ---- the view
    def draw(self, f):
        from andopy_gui.maker import platformer_play
        spec, lv = self.spec, self.level()
        dl = imgui.get_background_draw_list()
        if lv is None:
            dl.add_text(self._middle(f), col(1, 1, 1), self.error or "Making the level...")
            return
        if self.scale is None:
            wide = min(lv.width, 46)
            self.fit(f, 0, -3, wide, lv.height + 1, 1.0)
        if self.atlas_key != (lv.theme, lv.seed % 5):
            self.atlas, self.atlas_key = platformer_play.Atlas(lv.theme, lv.seed), (lv.theme, lv.seed % 5)
        a, s = self.atlas, self.scale
        x0, y0 = self.px(f, 0, 0)
        x1, y1 = self.px(f, lv.width, lv.height)
        sky, low = P.THEMES[lv.theme]["sky"]
        top, bottom = (col(*(v / 255 for v in sky)), col(*(v / 255 for v in low)))
        dl.add_rect_filled_multi_color((x0, y0), (x1, y1), top, top, bottom, bottom)
        left, right = self.ed.panel_w - s, f.width

        def sprite(name, x, y, tint=0xFFFFFFFF):
            px, py = x0 + x * s, y0 + y * s
            if left < px < right and -s < py < f.height:
                a.draw(dl, name, px, py, s, tint=tint)
        for c, r, name in self.names:
            sprite(name, c, r)
        if s > 14:
            for c in range(lv.width + 1):
                if left < x0 + c * s < right:
                    dl.add_line((x0 + c * s, y0), (x0 + c * s, y1), col(0, 0, 0, 0.08))
            for r in range(lv.height + 1):
                dl.add_line((x0, y0 + r * s), (x1, y0 + r * s), col(0, 0, 0, 0.08))
        for (c, r), what in lv.blocks.items():           # what's in the bonus blocks
            if what != "coin":
                sprite(what, c, r, col(1, 1, 1, 0.85))
        for e in lv.entities:
            self._thing(dl, f, e, sprite, s)
        way = self.way()
        if way:
            pts = [self.px(f, c + 0.5, r + 0.5) for c, r in way]
            dl.add_polyline(pts, col(1, 1, 1, 0.6), 2.0)
        things = spec["things"]
        if self.pick is not None and spec["grid"] and self.pick < len(things):
            e = things[self.pick]
            y = e["y"] - (0.5 if e["kind"] in IN_THE_AIR else 0.0 if e["kind"] == "platform" else 1.0)
            w = e["w"] if e["kind"] == "platform" else 1
            p, q = self.px(f, e["x"] - 0.5, y), self.px(f, e["x"] - 0.5 + w, y + 1)
            dl.add_rect(p, q, col(1, 0.85, 0.2), 3.0, thickness=2.5)

    def _thing(self, dl, f, e, sprite, s):
        kind, x, y = e["kind"], e["x"], e["y"]
        if kind in IN_THE_AIR:
            sprite(f"{kind}_0", x - 0.5, y - 0.5)
        elif kind in ("checkpoint", "goal", "spring"):
            sprite(f"{kind}_0", x - 0.5, y - 1)
        elif kind == "decor":
            sprite(f"decor_{e['name']}", x - 0.5, y - 1)
        elif kind == "platform":
            for q in range(int(e["w"])):
                sprite("platform_l" if q == 0 else "platform_r" if q == e["w"] - 1 else "platform_m", x - 0.5 + q, y)
            a, b = ((e["a"], y + 0.2), (e["b"], y + 0.2)) if e["axis"] == "x" else ((x, e["a"]), (x, e["b"]))
            dl.add_line(self.px(f, *a), self.px(f, *b), col(1, 1, 1, 0.7), 2.0)
        elif kind == "start":
            px, py = self.px(f, x, y)
            dl.add_circle_filled((px, py - s * 0.95), s * 0.25, col(0.3, 0.9, 0.4))
            dl.add_rect_filled((px - s * 0.22, py - s * 0.7), (px + s * 0.22, py), col(0.3, 0.9, 0.4), s * 0.15)
        elif kind == "enemy":
            px, py = self.px(f, x, y)
            c = FOE_COLOURS[e["type"]]
            a, b = (self.px(f, v, y - 0.08) for v in e["range"])
            dl.add_line(a, b, col(*c, 0.8), 2.0)
            dl.add_circle_filled((px, py - s * 0.45), s * 0.42, col(*c))
            for side in (-1, 1):
                dl.add_circle_filled((px + side * s * 0.15, py - s * 0.52), s * 0.09, col(1, 1, 1))
            if e["type"] == "spiker":
                for k in (-0.25, 0.0, 0.25):
                    dl.add_triangle_filled((px + (k - 0.1) * s, py - s * 0.8), (px + (k + 0.1) * s, py - s * 0.8),
                                           (px + k * s, py - s * 1.1), col(*c))
            if s > 34:
                w, _ = imgui.calc_text_size(e["type"])
                dl.add_text((px - w / 2, py - s * 1.35), col(1, 1, 1), e["type"])

    def overlay(self, f):
        self._begin_overlay(f)
        self.brush = self._choices(["look"] + [t for t, _ in TILES], NAMES, self.brush, 6)
        self.brush = self._choices([t for t, _ in THINGS], NAMES, self.brush, 5)
        spec = self.spec
        wide = 150 * self.ed.pad.scale
        if self.brush == "foe":
            imgui.set_next_item_width(wide)
            _, self.foe = combo("Which foe", self.foe, platformer.FOES)
        elif self.brush == "decor":
            imgui.set_next_item_width(wide)
            _, self.decor = combo("Which", self.decor, P.THEMES[spec["theme"]]["decor"])
        elif self.brush == "platform":
            _, self.up_down = imgui.checkbox("Up and down", self.up_down)
        elif self.brush == "look":
            self._picked(spec, wide)
        way = self.way()
        if self.error:
            imgui.text_colored((1, 0.55, 0.45, 1), self.error[:100])
        elif not self.ready:
            imgui.text_disabled("Making the level...")
        elif way is None:
            imgui.text_disabled("Trying the level...")
        elif way:
            imgui.text_colored((0.5, 1, 0.6, 1), "The goal can be reached.")
        else:
            imgui.text_colored((1, 0.7, 0.35, 1), "The goal can't be reached from the start.")
        imgui.end()

    def _picked(self, spec, wide):
        """The picked thing's settings."""
        things = spec["things"]
        if not spec["grid"] or self.pick is None or self.pick >= len(things):
            return
        e = things[self.pick]
        imgui.separator_text(NAMES[e["kind"]])
        imgui.push_item_width(wide)
        if e["kind"] == "foe":
            changed, e["type"] = combo("Which foe", e["type"], platformer.FOES)
            if changed:
                e.pop("range", None)
        elif e["kind"] == "decor":
            _, e["name"] = combo("Which", e["name"], P.THEMES[spec["theme"]]["decor"])
        elif e["kind"] == "platform":
            _, e["w"] = imgui.slider_int("Tiles wide", int(e["w"]), 1, 6)
            _, e["speed"] = imgui.slider_float("Speed", float(e["speed"]), 0.5, 6.0, "%.1f")
            _, far = imgui.slider_int("Tiles it goes", int(round(e["b"] - e["a"])), 1, 14)
            limit = len(spec["grid"][0]) - 0.5 if e["axis"] == "x" else float(len(spec["grid"]))
            e["b"] = min(limit, e["a"] + far)
        imgui.pop_item_width()
        if e["kind"] not in ("start", "goal") and imgui.button("Remove it"):
            things.pop(self.pick)
            self.pick = None

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Platformer")
        _, st["hero"] = combo("Hero", st["hero"], platformer.heroes())
        _, st["hearts"] = imgui.slider_int("Hearts", int(st["hearts"]), 1, 9)
        _, st["lives"] = imgui.slider_int("Lives", int(st["lives"]), 1, 30)
        _, st["unlock"] = imgui.checkbox("Each level opens the next", bool(st["unlock"]))
        self._words()

    def stage_fields(self, spec):
        changed, theme = combo("Look", spec["theme"], platformer.THEMES)
        if changed:
            spec["theme"] = theme
            names = P.THEMES[theme]["decor"]
            for e in spec["things"]:                  # the new place's own plants and props
                if e["kind"] == "decor" and e["name"] not in names:
                    e["name"] = names[int(e["x"]) % len(names)]
        if spec["grid"]:
            wide = len(spec["grid"][0])
            imgui.text(f"Laid out by hand, {wide} tiles long")
            if imgui.button("10 longer") and wide < 390:
                platformer.resize(spec, wide + 10)
            imgui.same_line()
            if imgui.button("10 shorter") and wide >= 30:
                platformer.resize(spec, wide - 10)
            if imgui.button("Back to the seed's level"):
                spec["grid"], spec["things"], spec["blocks"] = None, [], {}
                self.chosen()
        else:
            _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
            changed, n = imgui.slider_int("Tiles (0: any)", int(spec["length"]), 0, 400)
            spec["length"] = 0 if n < 30 else max(60, n)
            _, spec["difficulty"] = imgui.slider_float("Difficulty", float(spec["difficulty"]), 0.0, 1.0, "%.2f")
            _, spec["movers"] = imgui.checkbox("Moving platforms", bool(spec["movers"]))
            imgui.same_line()
            _, spec["enemies"] = imgui.checkbox("Foes", bool(spec["enemies"]))
            if imgui.button("Lay it out by hand"):
                self.by_hand()
            imgui.same_line()
        if imgui.button("Start from flat ground"):
            platformer.blank(spec)
            self.chosen()
        _, spec["time"] = imgui.input_int("Time (0: any)", max(0, int(spec["time"])))
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])
