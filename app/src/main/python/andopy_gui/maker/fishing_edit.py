"""The editor's fishing side (mode "fishing"): the Game tab's fields (who's beside you), the Outings tab (each one's
goal, minutes, water, tackle and what lives there) and, on the right, the chosen outing's water from above, the bank you
fish from at the bottom. Drag the places to fish from, the weeds, lilies, snags and holes to where they should be; tap
one to choose it, for its name and size. Moving anything lays that sort of thing out by hand, from how the seed had it.
Play here fishes it.
"""

import math

import numpy as np

from andopy_gui import imgui, scene
from andopy_gui.maker import fishing as fish
from andopy_gui.maker import stages_edit
from andopy_gui.maker import project as proj
from andopy_gui.maker.stages_edit import col, combo
from procibattle import fishing as F

ONE = {"weeds": "Weeds", "lilies": "Lilies", "snags": "A snag", "holes": "A hole", "stands": "A place to fish from"}
COLOURS = {"weeds": (0.35, 0.62, 0.30), "lilies": (0.62, 0.86, 0.45), "snags": (0.72, 0.55, 0.36),
           "holes": (0.10, 0.18, 0.42), "stands": (1.0, 0.85, 0.35)}
SIZE = {"weeds": 3.0, "lilies": 2.5, "snags": 1.3, "holes": 6.0}
KINDS = {"bank": "The bank", "dock": "A dock", "boat": "A boat", "hole": "A hole in the ice"}
LAND = {"pond": (104, 134, 78), "river": (108, 132, 76), "lake": (92, 120, 74), "ice": (226, 232, 238),
        "sea": (206, 190, 150)}
WEATHERS = {"": "Whatever comes", "clear": "Clear", "cloud": "Cloudy", "rain": "Rain"}


class Designer(stages_edit.Canvas):
    """The editor's fishing side (see the module doc). On its plane x goes left and z up, as you'd see the water."""

    PART, STAGES, DEFAULTS = "fishing", "outings", proj.DEFAULTS_FISHING_OUTING
    KIND, TAB = "outing", "Outings"
    SCRIPT = '''"""This game's hooks: the game is a maker.fishing_play.Outings, and game.career a fishing.Career."""


def on_caught(game, catch):
    game.flags["fish"] = game.flags.get("fish", 0) + 1
    if game.flags["fish"] == 1:
        game.say("Your first! It's always the first one you remember.")


def on_lost_fish(game, how):
    game.say("It was THIS big." if how == "snap" else "There'll be another along.")
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.picked = None                              # (which of ONE, which of those)
        self.grab, self.fitted = (0.0, 0.0), None
        self.worker, self.art, self.edges = stages_edit.Worker(8), {}, {}
        self.water, self.wrong = None, []               # the water last made, and what's wrong with the outing there

    def settings(self):
        return fish.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.picked = self.water = None

    def edge(self, x):
        """Where the water's edge is at x, on the near side."""
        key = id(self.water), round(x, 1)
        if key not in self.edges:
            if len(self.edges) > 500:
                self.edges.clear()
            self.edges[key] = self.water._edge(x)
        return self.edges[key]

    # ---- the water as it is
    def made(self):
        """The chosen outing's water: the last one made, while another's being made (None before the first)."""
        spec = self.spec
        if fish.problems(spec) or self.held:            # (not while something's being dragged about)
            return self.water
        key = fish.key(spec) + repr([spec[k] for k in ("count", "what", "rods", "lures", "shop", "limit", "hour",
                                                       "rest")])

        def make(plan=dict(spec)):
            water = fish.water(plan)
            return water, fish.check(plan, water)
        got = self.worker.ask(key, make)
        if got is not None:
            if got[0].kind != self.fitted:
                self.scale, self.fitted = None, got[0].kind
            self.water, self.wrong = got
        return self.water

    def picture(self, water):
        """The land and the bottom from above, by the depth, as a texture."""
        key = repr([water.kind, water.seed, water.deep, water.holes])
        if key not in self.art:
            if len(self.art) > 12:
                for art in self.art.values():
                    art.delete()
                self.art.clear()
            H = water.H[::-1, ::-1, None]               # (far water at the top, and +x on the left)
            k = np.clip(-H / water.deep, 0, 1) ** 0.6
            land = np.array(LAND[water.kind], float) * (0.86 + 0.05 * np.clip(H, 0, 6))
            wet = np.array((134.0, 186, 190)) * (1 - k) + np.array((20.0, 52, 92)) * k
            self.art[key] = scene.Texture(np.clip(np.where(H > 0, land, wet), 0, 255).astype(np.uint8), mipmaps=False)
        return self.art[key]

    def things(self):
        """What can be dragged: ((which of ONE, which of those), x, z, radius or None, name)."""
        spec, water, out = self.spec, self.water, []
        if water is None:
            return out
        for sort in ("holes", "weeds", "lilies", "snags"):
            spots = getattr(water, sort) if spec[sort] is None else spec[sort]
            out += [((sort, n), x, z, r, "") for n, (x, z, r) in enumerate(spots)]
        stands = fish.layout(water, "stands") if spec["stands"] is None else spec["stands"]
        for n, s in enumerate(stands):
            x, z = s["at"]
            if s["kind"] == "bank":                     # (wherever it's put, it's at the water's edge)
                z = self.edge(x) - 0.7
            out.append((("stands", n), x, z, None, s["name"]))
        return out

    def by_hand(self, sort):
        """Has the outing's weeds (or lilies...) laid out by hand, just as they are."""
        if self.spec[sort] is None and self.water is not None:
            self.spec[sort] = fish.layout(self.water, sort)
        return self.spec[sort] is not None

    def another(self, sort):
        """One more of a sort, at the first clear place there is: whether there was one."""
        most = F.MOST_STANDS if sort == "stands" else F.MOST_SPOTS
        if not self.by_hand(sort) or len(self.spec[sort]) >= most:
            return False
        water, r = self.water, SIZE.get(sort, 1.0)
        taken = [(x, z, q or 1.0) for _, x, z, q, _ in self.things()]
        for n in range(400):                            # round and round, outward from the middle
            far, a = 1.2 * math.sqrt(n), n * 2.4
            x, z = far * math.sin(a), far * math.cos(a)
            if water.depth(x, z) > 0.4 and all(math.hypot(x - a, z - b) > r + q for a, b, q in taken):
                at = [round(x, 1), round(z, 1)]
                if sort == "stands":
                    names = {s["name"] for s in self.spec[sort]}
                    name = next(q for q in (f"Place {i}" for i in range(1, 99)) if q not in names)
                    self.spec[sort].append({"name": name, "kind": F.PLACES[water.kind][-1], "at": at})
                else:
                    self.spec[sort].append([*at, r])
                self.picked = sort, len(self.spec[sort]) - 1
                return True
        return False

    # ---- the view
    def _words_at(self, dl, p, words, c=(1, 1, 1)):
        w, h = imgui.calc_text_size(words)
        dl.add_text((p[0] - w / 2 + 1, p[1] - h / 2 + 1), col(0, 0, 0, 0.9), words)
        dl.add_text((p[0] - w / 2, p[1] - h / 2), col(*c), words)

    def draw(self, f):
        dl, k = imgui.get_background_draw_list(), self.ed.pad.scale
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(0.10, 0.13, 0.12))
        water = self.made()
        if water is None:
            return
        wide, tall = -water.x0 + F.CELL / 2, -water.z0 + F.CELL / 2
        if self.scale is None:
            rx, rz = water.half                         # (the water, and the nearest of its banks)
            self.fit(f, -rx - 6, -rz - 6, rx + 6, rz + 6, 0.96)
        dl.add_image(self.picture(water).id, self.px(f, -wide, -tall), self.px(f, wide, tall), (0, 1), (1, 0))
        line = imgui.get_text_line_height()
        for what, x, z, r, name in self.things():
            p, sel, c = self.px(f, -x, -z), what == self.picked, COLOURS[what[0]]
            if r is not None:
                dl.add_circle_filled(p, max(3 * k, r * self.scale), col(*c, 0.35 if what[0] == "holes" else 0.6))
                if sel:
                    dl.add_circle(p, max(5 * k, r * self.scale), col(1, 1, 1), 32, 2 * k)
                continue
            foot = self.px(f, -x, -self.edge(x))
            if z > self.edge(x) + 2 and self._kind(what[1]) == "dock":
                dl.add_line(foot, p, col(0.62, 0.48, 0.32), max(2 * k, 1.6 * self.scale))
            dl.add_circle_filled(p, 6 * k, col(*c))
            dl.add_circle(p, (9 if sel else 6) * k, col(1, 1, 1) if sel else col(0, 0, 0, 0.7), 24, 2 * k)
            self._words_at(dl, (p[0], p[1] + 6 * k + line * 0.7), name)

    def _kind(self, n):
        """What sort of place to fish from the n-th is."""
        if self.spec["stands"] is not None:
            return self.spec["stands"][n]["kind"]
        kind = self.water.stands[n]["kind"]
        return "dock" if kind == "fishing_pier" else kind

    def overlay(self, f):
        self._begin_overlay(f)
        spec = self.spec
        imgui.text(fish.words(spec))
        if spec["goal"] != "match":
            imgui.text_disabled(f"Three stars within {fish.par(spec)} minutes"
                                + (f", {spec['limit']} at the most" if spec["limit"] else ""))
        if self.water is None:
            imgui.text_disabled("Filling the water...")
        elif self.picked is None:
            imgui.text_disabled("Drag things about, or tap one.")
        elif spec[self.picked[0]] is not None and self.picked[1] < len(spec[self.picked[0]]):
            self._picked(*self.picked)
        if self.water is not None:
            imgui.text("Another:")
            for sort, words in (("stands", "place"), ("weeds", "weeds"), ("lilies", "lilies"), ("snags", "snag"),
                                ("holes", "hole")):
                imgui.same_line()
                if imgui.button(f"{words}##another"):
                    self.error = "" if self.another(sort) else "There's no room for another"
        if any(spec[sort] is not None for sort in ONE) and imgui.button("Put it back as it came"):
            for sort in ONE:
                spec[sort] = None
            self.picked = None
        wrong = fish.problems(spec) or self.wrong or [self.error or self.worker.error]
        if wrong[0]:
            imgui.text_colored((1, 0.6, 0.4, 1), wrong[0][:70])
        imgui.end()

    def _picked(self, sort, n):
        it, k = self.spec[sort][n], self.ed.pad.scale
        imgui.separator_text(it["name"] if sort == "stands" else ONE[sort])
        imgui.push_item_width(170 * k)
        if sort == "stands":
            _, it["name"] = imgui.input_text("Name##place", it["name"])
            kinds = F.PLACES[self.spec["water"]]
            _, it["kind"] = combo("It's", it["kind"], kinds, [KINDS[q] for q in kinds])
        else:
            _, r = imgui.slider_float("Across", float(it[2]) * 2, *(2 * q for q in F.SPOTS[sort]), "%.1f m")
            it[2] = round(r / 2, 2)
        imgui.pop_item_width()
        if (sort != "stands" or len(self.spec[sort]) > 1) and imgui.button("Take it out"):
            self.spec[sort].pop(n)
            self.picked = None

    # ---- touch
    def press(self, x, y):
        x, z, near = -x, -y, 22 * self.ed.pad.scale / self.scale
        got = [(math.hypot(t[1] - x, t[2] - z) - (t[3] or 0) - 50 * (t[3] is None), t) for t in self.things()
               if math.hypot(t[1] - x, t[2] - z) < max(near, t[3] or 0)]            # (places before what's under them)
        if not got:
            self.picked = None
            return False
        what, a, b, *_ = min(got, key=lambda q: q[0])[1]
        if not self.by_hand(what[0]):
            return False
        self.picked, self.grab = what, (x - a, z - b)
        return True

    def drag(self, x, y):
        (sort, n), water, spec = self.picked, self.water, self.spec
        x, z = -x - self.grab[0], -y - self.grab[1]
        rx, rz = water.half
        if sort == "stands":
            if abs(x) <= rx * 0.8 and (spec[sort][n]["kind"] in ("bank", "dock") or water.depth(x, z) > 0.5) \
                    and abs(z) <= rz + 28:
                spec[sort][n]["at"] = [round(x, 1), round(z, 1)]
        elif water.depth(x, z) > 0.2 and abs(x) <= rx and abs(z) <= rz:
            spec[sort][n][:2] = [round(x, 1), round(z, 1)]

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Fishing")
        _, st["unlock"] = imgui.checkbox("Each outing opens the next", bool(st["unlock"]))
        _, st["talk"] = imgui.checkbox("Somebody's beside you, and talks", bool(st["talk"]))
        if st["talk"]:
            _, st["mate"] = imgui.input_text("Who", st["mate"])
        self._words()

    def _set_goal(self, spec, goal):
        spec["goal"], spec["count"] = goal, fish.COUNTS[goal]

    def _set_water(self, spec, kind):
        """Another kind of water, with nothing of the last one's left."""
        spec["water"] = kind
        for name in ("stock", "fish", "deep", "legend", *ONE):
            spec[name] = None
        spec["what"], self.picked, self.water = "", None, None

    def stage_fields(self, spec):
        goals = list(fish.GOALS)
        changed, goal = combo("Goal", spec["goal"], goals, [fish.GOALS[g] for g in goals])
        if changed and goal != spec["goal"]:
            self._set_goal(spec, goal)
        if spec["goal"] in ("catch", "big"):
            names = [""] + sorted(fish.stock(spec))
            _, spec["what"] = combo("Of", spec["what"], names, ["Any kind"] + names[1:])
        words = {"catch": "Fish", "weight": "Kilograms", "big": "Kilograms or more", "kinds": "Kinds",
                 "match": "Place or better", "coins": "Coins", "ask": "People"}.get(spec["goal"])
        if words:
            _, n = imgui.input_int(words, int(spec["count"]), 50 if spec["goal"] == "coins" else 1)
            spec["count"] = min(fish.MOST[spec["goal"]], max(1, n))
        if spec["goal"] == "match":
            _, n = imgui.slider_int("Its length (seconds)", int(spec["seconds"]), 60, 900)
            spec["seconds"] = n
            _, spec["rivals"] = imgui.slider_int("Rivals", int(spec["rivals"]), 1, len(F.RIVALS))
            _, spec["skill"] = imgui.slider_float("How good they are", float(spec["skill"]), 0.1, 1.0, "%.2f")
        else:
            _, n = imgui.input_int("Minutes (0: any)", int(spec["limit"]))
            spec["limit"] = min(fish.MOST_TIME, max(0, n))
            _, n = imgui.input_int("3-star minutes", int(spec["par"]))
            spec["par"] = min(fish.MOST_TIME, max(0, n))
        imgui.separator_text("To begin with")
        self._tackle(spec)
        _, n = imgui.input_int("Coins in hand", int(spec["coins"]), 10)
        spec["coins"] = min(10 ** 6, max(0, n))
        _, spec["shop"] = imgui.checkbox("There's a shop", bool(spec["shop"]))
        _, spec["hour"] = imgui.slider_float("Hour of the day", float(spec["hour"]), 0.0, 24.0, "%.0f")
        _, spec["rest"] = imgui.checkbox("You can rest until another hour", bool(spec["rest"]))
        _, spec["weather"] = combo("Weather", spec["weather"], list(WEATHERS), list(WEATHERS.values()))
        imgui.separator_text("The water")
        kinds = list(F.WATERS)
        changed, kind = combo("A", spec["water"], kinds)
        if changed and kind != spec["water"]:
            self._set_water(spec, kind)
        usual = F.WATERS[spec["water"]]
        _, title = imgui.input_text("Called", spec["title"] or usual["title"])
        spec["title"] = title if title and title != usual["title"] else None
        _, n = imgui.slider_float("Deepest", float(spec["deep"] or usual["deep"]), 1.5, 30.0, "%.1f m")
        spec["deep"] = None if abs(n - usual["deep"]) < 0.05 else round(n, 1)
        _, n = imgui.slider_int("How many fish", int(spec["fish"] or usual["fish"]), 1, F.MOST_FISH)
        spec["fish"] = None if n == usual["fish"] else n
        self._stock(spec)
        self._great(spec)
        _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])

    def _tackle(self, spec):
        rods = list(F.RODS)
        have = [r for r in spec["rods"] if r in rods] or rods[:1]
        changed, first = combo("In hand", have[0], rods, [F.RODS[r].title for r in rods])
        if changed:
            spec["rods"] = have = [first] + [r for r in have if r != first]
        imgui.text("In the bag too")
        for r in rods:
            if r != have[0]:
                imgui.same_line()
                changed, on = imgui.checkbox(f"{F.RODS[r].title.split()[0]}##rod", r in have)
                if changed:
                    spec["rods"] = [q for q in have if q != r] + [r] * on
        if not imgui.collapsing_header("The tackle box"):
            return
        for name, L in F.LURES.items():
            was = int(spec["lures"].get(name, 0))
            if L.kind == "bait":
                _, now = imgui.slider_int(F.LURE_NAMES[name], was, 0, 50)
            else:
                _, now = imgui.checkbox(F.LURE_NAMES[name], was > 0)
            if int(now) != was:
                spec["lures"] = {k: n for k, n in {**spec["lures"], name: int(now)}.items() if n > 0}

    def _stock(self, spec):
        if not imgui.collapsing_header("What lives there"):
            return
        changed, usual = imgui.checkbox("The usual fish", spec["stock"] is None)
        if changed:
            spec["stock"] = None if usual else fish.stock(spec)
        if spec["stock"] is None:
            imgui.text_disabled(", ".join(fish.stock(spec)))
            return
        for name in F.SPECIES:                          # how common each is, by those the water's deep enough for
            if name not in spec["stock"] and F.problems(spec["water"], dict(fish.plan(spec), stock={name: 1})):
                continue
            changed, n = imgui.slider_float(name.capitalize(), float(spec["stock"].get(name, 0)), 0.0, 10.0, "%.1f")
            if changed:
                spec["stock"] = {k: v for k, v in {**spec["stock"], name: round(n, 1)}.items() if v > 0}

    def _great(self, spec):
        g = spec["legend"]
        now = "usual" if g is None else "own" if g else "none"
        usual = F.LEGENDS[spec["water"]]
        changed, to = combo("Great fish", now, ["usual", "own", "none"], [usual[0], "One of your own", "None"])
        if changed and to != now:
            own = dict(zip(("name", "species", "weight", "hours"), (*usual[:3], list(usual[3]))))
            g = spec["legend"] = {"usual": None, "none": False, "own": own}[to]
        if g:
            _, g["name"] = imgui.input_text("Its name", g["name"])
            _, g["species"] = combo("It's a", g["species"], list(F.SPECIES))
            _, w = imgui.input_float("Its weight (kg)", float(g["weight"]), 1.0, 5.0, "%.1f")
            g["weight"] = round(min(300.0, max(0.1, w)), 1)
            a, b = g.get("hours", (0, 24))
            _, a = imgui.slider_int("About from", int(a), 0, 23)
            _, b = imgui.slider_int("until", int(b), 1, 24)
            g["hours"] = [a, max(a + 1, b)]
