"""The editor's submarine side (mode "dive"): the Game tab's fields (who's on the radio), the Dives tab (each dive's
goal, minutes, boats, gear and work) and, on the right, the chosen dive's sea from above, its shallow end at the bottom.
Drag a wreck or a base to where it should lie; tap one to choose it, and say what a wreck is, what's written there and
whether something guards it. Moving anything lays the sea out by hand, from the usual eleven wrecks. Play here dives it.
"""

import math

import numpy as np

from andopy_gui import imgui, scene
from andopy_gui.maker import dive, sea_view, stages_edit
from andopy_gui.maker import project as proj
from andopy_gui.maker.stages_edit import col, combo
from procibattle import fathoms as F

KINDS = {"yacht": "Motor yacht", "trawler": "Trawler", "longship": "Longship", "flying_boat": "Flying boat",
         "jar_ship": "Ship of jars", "merchantman": "Merchantman", "tug": "Tug", "airship": "Airship", "ferry": "Ferry",
         "brig": "Brig", "heron": "Submarine"}
WORK = {"carry": "Carrying", "photo": "Photographs", "sample": "Samples", "mend": "Mending", "survey": "Listening",
        "probe": "Lost probes"}
BASE_C, WRECK_C, DEEP_C = (0.51, 0.84, 1.0), (1.0, 0.75, 0.35), (1.0, 0.45, 0.35)
PICTURE = 192                       # pixels across the picture of the bottom


class Designer(stages_edit.Canvas):
    """The editor's submarine side (see the module doc). On its plane x goes left and z up, as the boat's chart has
    them."""

    PART, STAGES, DEFAULTS = "dive", "dives", proj.DEFAULTS_DIVE_DIVE
    KIND, TAB = "dive", "Dives"
    SCRIPT = '''"""This game's hooks: the game is a maker.dive_play.Dives, game.sea the procibattle fathoms.Sea."""


def on_found(game, kind):
    game.flags["found"] = game.flags.get("found", 0) + 1
    if game.flags["found"] == 1:
        game.say("Your first find! There's more where that came from.")


def on_emptied(game, title):
    game.sea.coins += 100
    game.tell(f"{title}: nothing left. A 100 coin bonus")
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.picked = None                              # ("wreck", which) or ("base", name)
        self.grab = (0.0, 0.0)
        self.worker, self.grounds, self.art = stages_edit.Worker(8), {}, {}
        self.sea, self.wrong = None, []                 # the sea last made, and what's wrong with the dive in it

    def settings(self):
        return dive.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.picked = self.sea = None

    # ---- the sea as it is
    def made(self):
        """The chosen dive's sea: the last one made, while another's being made (None before the first)."""
        spec = self.spec
        if dive.problems(spec) or self.held:            # (not while something's being dragged about)
            return self.sea
        key = dive.key(spec) + repr([spec[k] for k in ("start", "boats", "gear", "goal", "what", "shop")])

        def make(plan=dict(spec)):
            sea = dive.make(plan)
            return sea, dive.check(plan, sea)
        got = self.worker.ask(key, make)
        if got is not None:
            self.sea, self.wrong = got
        return self.sea

    def ground(self):
        """The bottom, with nothing on it."""
        seed = int(self.spec["seed"])
        if seed not in self.grounds:
            if len(self.grounds) > 6:
                self.grounds.clear()
                for art in self.art.values():
                    art.delete()
                self.art.clear()
            self.grounds[seed] = F.Ground(seed)
        return self.grounds[seed]

    def picture(self):
        """The bottom from above, by its depth, as a texture."""
        ground, seed = self.ground(), int(self.spec["seed"])
        if seed not in self.art:
            k = F.HALF - (np.arange(PICTURE) + 0.5) / PICTURE * 2 * F.HALF
            X, Z = np.meshgrid(k, k)                    # (deep water at the top, and +x on the left)
            c = sea_view.by_depth(-ground.at(X, Z))
            self.art[seed] = scene.Texture(np.clip(c, 0, 255).astype(np.uint8), mipmaps=False)
        return self.art[seed]

    def things(self):
        """What can be dragged: (("wreck", which) or ("base", name), title, x, z, the room it takes)."""
        spec, sea, out = self.spec, self.sea, []
        if spec["wrecks"] is not None:
            for n, w in enumerate(spec["wrecks"]):
                w = dict(F.WRECK, **w)
                out.append((("wreck", n), w["title"], *w["at"], F.HULKS))
        elif sea is not None:
            out += [(("wreck", n), s.name, s.x, s.z, F.HULKS) for n, s in enumerate(sea.sites)]
        if sea is not None:
            for name, (x, _, z) in sea.bases.items():
                x, z = spec["bases"].get(name) or (x, z)
                out.append((("base", name), F.BASES[name].title, x, z, F.BERTHS))
        return out

    def by_hand(self):
        """Has the dive's wrecks and bases laid out by hand, just as they lie."""
        spec = self.spec
        if spec["wrecks"] is None and self.sea is not None:
            spec["wrecks"], spec["bases"] = dive.layout(self.sea)
        elif self.sea is not None:
            spec["bases"] = {**dive.layout(self.sea)[1], **spec["bases"]}
        return spec["wrecks"] is not None

    def another(self):
        """One more wreck, at the first clear place there is: whether there was one."""
        if not self.by_hand() or len(self.spec["wrecks"]) >= F.MOST_WRECKS:
            return False
        wrecks, spots = self.spec["wrecks"], [t[2:] for t in self.things()]
        taken = {w["title"] for w in wrecks}
        title = next(t for t in ("Wreck", *(f"Wreck {n}" for n in range(2, 99))) if t not in taken)
        for n in range(400):                            # round and round, outward from the shallows
            far, a = 20 * math.sqrt(n), n * 2.4
            at = [round(far * math.sin(a)), round(-250 + far * math.cos(a))]
            if dive.clear(spots, at, F.HULKS):
                wrecks.append(dict(F.WRECK, title=title, at=at))
                self.picked = "wreck", len(wrecks) - 1
                return True
        return False

    # ---- the view
    def _words_at(self, dl, p, words, c=(1, 1, 1)):
        w, h = imgui.calc_text_size(words)
        dl.add_text((p[0] - w / 2 + 1, p[1] - h / 2 + 1), col(0, 0, 0, 0.9), words)
        dl.add_text((p[0] - w / 2, p[1] - h / 2), col(*c), words)

    def draw(self, f):
        if self.scale is None:
            self.fit(f, -F.HALF, -F.HALF, F.HALF * 1.5, F.HALF, 0.98)       # (room on the right for the overlay)
        dl, k = imgui.get_background_draw_list(), self.ed.pad.scale
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(0.03, 0.08, 0.11))
        dl.add_image(self.picture().id, self.px(f, -F.HALF, -F.HALF), self.px(f, F.HALF, F.HALF), (0, 1), (1, 0))
        sea, spec, ground = self.made(), self.spec, self.ground()
        limit = sea.limit if sea is not None else 1e9
        line = imgui.get_text_line_height()
        self._words_at(dl, self.px(f, 0, F.HALF - 26), "The shallow end", (0.2, 0.3, 0.3))
        for what, title, x, z, room in self.things():
            p, sel, r = self.px(f, -x, -z), what == self.picked, 6 * k
            deep = -ground.at(x, z)
            c = DEEP_C if deep > limit else BASE_C if what[0] == "base" else WRECK_C
            if sel:
                dl.add_circle(p, room * self.scale, col(1, 1, 1, 0.8), 32, 1.5 * k)
            if what[0] == "base":
                dl.add_rect_filled((p[0] - r, p[1] - r), (p[0] + r, p[1] + r), col(*c))
                if what[1] == spec["start"]:
                    dl.add_circle(p, 2.0 * r, col(1, 1, 1), 24, 2 * k)
            else:
                w = dict(F.WRECK, **spec["wrecks"][what[1]]) if spec["wrecks"] is not None else None
                if w is not None and w["guard"] or w is None and sea.sites[what[1]].guard:
                    dl.add_circle(p, 1.8 * r, col(0.9, 0.4, 0.9), 24, 2 * k)
                dl.add_circle_filled(p, r, col(*c))
            if sel or self.scale > 0.3 * k:
                self._words_at(dl, (p[0], p[1] + r + line * 0.7), title.replace("The ", ""))
                self._words_at(dl, (p[0], p[1] + r + line * 1.7), f"{deep:.0f} m", (1, 0.95, 0.7))

    def overlay(self, f):
        self._begin_overlay(f)
        spec = self.spec
        imgui.text(dive.words(spec))
        imgui.text_disabled(f"Three stars within {dive.par(spec)} minutes"
                            + (f", {spec['limit']} at the most" if spec["limit"] else ""))
        if self.sea is None:
            imgui.text_disabled("Filling the sea...")
        elif self.picked is None:
            imgui.text_disabled("Drag a wreck or a base, or tap it. Red is too deep to begin with.")
        elif self.picked[0] == "base":
            self._base(self.picked[1])
        elif spec["wrecks"] is not None and self.picked[1] < len(spec["wrecks"]):
            self._wreck(self.picked[1])
        if self.sea is not None and imgui.button("Another wreck"):
            self.error = "" if self.another() else "There's no room for another"
        if spec["wrecks"] is not None:
            imgui.same_line()
            if imgui.button("The usual eleven"):
                spec["wrecks"], spec["bases"], self.picked, self.sea = None, {}, None, None
        wrong = dive.problems(spec) or self.wrong or [self.error or self.worker.error]
        if wrong[0]:
            imgui.text_colored((1, 0.6, 0.4, 1), wrong[0][:70])
        imgui.end()

    def _base(self, name):
        imgui.separator_text(F.BASES[name].title)
        if name in F.LIVE and name != self.spec["start"] and imgui.button("Begin here"):
            self.spec["start"] = name

    def _wreck(self, n):
        w = self.spec["wrecks"][n] = dict(F.WRECK, **self.spec["wrecks"][n])
        imgui.separator_text(w["title"])
        imgui.push_item_width(170 * self.ed.pad.scale)
        changed, title = imgui.input_text("Name##wreck", w["title"])
        if changed:
            if self.spec["what"] == w["title"]:
                self.spec["what"] = title
            w["title"] = title
        _, w["kind"] = combo("It's a", w["kind"], F.WRECKS, [KINDS.get(q, q) for q in F.WRECKS])
        imgui.pop_item_width()
        have = [F.THINGS[q].title for q in F.WRECKS[w["kind"]].finds]
        imgui.text_disabled(f"{len(have)} things to find" + (", some of it shut" if "Strongbox" in have else ""))
        _, w["guard"] = imgui.checkbox("A big octopus lives there", bool(w["guard"]))
        _, w["known"] = imgui.checkbox("On the chart already", bool(w["known"]))
        imgui.text("A letter there (nothing: no letter)")
        _, w["letter"] = imgui.input_text_multiline("##letter", w["letter"], (250 * self.ed.pad.scale,
                                                                              70 * self.ed.pad.scale))
        if imgui.button("Take it out"):
            self.spec["wrecks"].pop(n)
            self.picked = None

    # ---- touch
    def press(self, x, y):
        x, z = -x, -y
        near = max(22 * self.ed.pad.scale / self.scale, 12.0)
        got = min(((math.hypot(t[2] - x, t[3] - z), t) for t in self.things()), key=lambda q: q[0], default=None)
        if got is None or got[0] > near or not self.by_hand():
            self.picked = None
            return False
        _, (self.picked, _, a, b, _) = got
        self.grab = x - a, z - b
        return True

    def drag(self, x, y):
        spec, (sort, which) = self.spec, self.picked
        at = [round(-x - self.grab[0]), round(-y - self.grab[1])]
        room = F.BERTHS if sort == "base" else F.HULKS
        if dive.clear([t[2:] for t in self.things() if t[0] != self.picked], at, room):
            if sort == "base":
                spec["bases"][which] = at
            else:
                spec["wrecks"][which]["at"] = at

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Submarines")
        _, st["unlock"] = imgui.checkbox("Each dive opens the next", bool(st["unlock"]))
        _, st["talk"] = imgui.checkbox("The tender talks on the radio", bool(st["talk"]))
        if st["talk"]:
            _, st["tender"] = imgui.input_text("Who's on it", st["tender"])
        self._words()

    def _set_goal(self, spec, goal):
        spec["goal"], spec["count"] = goal, dive.COUNTS[goal]

    def stage_fields(self, spec):
        goals = list(dive.GOALS)
        changed, goal = combo("Goal", spec["goal"], goals, [dive.GOALS[g] for g in goals])
        if changed and goal != spec["goal"]:
            self._set_goal(spec, goal)
        if spec["goal"] == "strip":
            names = [""] + ([w["title"] for w in spec["wrecks"]] if spec["wrecks"] is not None else
                            [s[0] for s in F.SITES])
            _, spec["what"] = combo("Which", spec["what"], names, ["Every one"] + names[1:])
        if spec["goal"] in ("coins", "jobs", "photos"):
            words = {"coins": "Coins", "jobs": "Jobs", "photos": "Kinds"}[spec["goal"]]
            _, n = imgui.input_int(words, int(spec["count"]), 250 if spec["goal"] == "coins" else 1)
            spec["count"] = min(dive.MOST[spec["goal"]], max(1, n))
        _, n = imgui.input_int("Minutes (0: any)", int(spec["limit"]))
        spec["limit"] = min(dive.MOST_TIME, max(0, n))
        _, n = imgui.input_int("3-star minutes", int(spec["par"]))
        spec["par"] = min(dive.MOST_TIME, max(0, n))
        imgui.separator_text("To begin with")
        _, spec["start"] = combo("From", spec["start"], F.LIVE, [F.BASES[b].title for b in F.LIVE])
        self._boats(spec)
        for name, (title, prices, _) in F.GEAR.items():
            was = int(spec["gear"].get(name, 0))
            if len(prices) == 1:
                _, now = imgui.checkbox(title, was > 0)
            else:
                _, now = imgui.slider_int(title, was, 0, len(prices))
            if int(now) != was:
                spec["gear"] = {**spec["gear"], name: int(now)}
        _, spec["bags"] = imgui.slider_int("Lift bags", int(spec["bags"]), 0, 8)
        _, n = imgui.input_int("Coins in hand", int(spec["coins"]), 50)
        spec["coins"] = min(10 ** 6, max(0, n))
        _, spec["hour"] = imgui.slider_float("Hour of the day", float(spec["hour"]), 0.0, 24.0, "%.0f")
        imgui.separator_text("The sea")
        _, spec["shop"] = imgui.checkbox("Boats and gear can be bought", bool(spec["shop"]))
        if spec["wrecks"] is None:
            _, spec["story"] = imgui.checkbox("The Patient Heron's canisters", bool(spec["story"]))
        imgui.text("Work on the boards")
        for i, w in enumerate(F.WORK):
            if i % 2:
                imgui.same_line(150 * self.ed.pad.scale)
            changed, on = imgui.checkbox(f"{WORK[w]}##work", w in spec["work"])
            if changed:
                spec["work"] = [q for q in F.WORK if q in spec["work"] and q != w or q == w and on]
        _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])

    def _boats(self, spec):
        """Which boats are yours, and the one you're in."""
        have, names = list(spec["boats"]), list(F.BOATS)
        changed, first = combo("In the", have[0] if have else "", names, [F.BOATS[b].title for b in names])
        if changed:
            spec["boats"] = have = [first] + [b for b in have if b != first]
        imgui.text("Yours too")
        for i, b in enumerate(q for q in names if q != have[0]):
            if i:
                imgui.same_line()
            changed, on = imgui.checkbox(f"{F.BOATS[b].title}##boat", b in have)
            if changed:
                spec["boats"] = [q for q in have if q != b] + [b] * on
