"""The editor's space simulation side (mode "cosmos"): the Game tab's fields (what the peoples are called, who sounds
like what), the Voyages tab (each one's goal, its story step by step, what you begin with) and, on the right, the chosen
voyage's galaxy as a chart. Drag a system to where it should lie, tap one to choose it, and say who has it, what worlds
and moons it has, and the towns and stations round them; *Gates* joins two or parts them. Changing anything lays the
galaxy out by hand, from the one the seed makes. Play here flies it.
"""
import math

from copy import deepcopy

from andopy_gui import imgui
from andopy_gui.maker import cosmos, stages_edit
from andopy_gui.maker import project as proj
from andopy_gui.maker.stages_edit import col, combo
from procibattle import cybernetics, features, hollow
from procibattle import outland as O
from procibattle import universe as U

UNIT = 100.0  # the chart's units in one of a galaxy's
NEAREST = 12.0  # systems no nearer than this (the chart's units)
WORLDS = {
    "terran": (0.35, 0.65, 0.9), "ocean": (0.2, 0.45, 0.95), "jungle": (0.25, 0.7, 0.3), "desert": (0.88, 0.72, 0.4),
    "arid": (0.75, 0.55, 0.4), "ice": (0.8, 0.92, 1.0), "tundra": (0.65, 0.75, 0.75), "lava": (0.95, 0.35, 0.15),
    "toxic": (0.7, 0.8, 0.2), "barren": (0.6, 0.6, 0.6), "crystal": (0.8, 0.55, 0.95), "city": (0.95, 0.85, 0.5),
    "gas_giant": (0.9, 0.7, 0.5), "ice_giant": (0.5, 0.75, 0.9)
}  # a dot's colour for each kind
ANYONE = ["", *U.PEOPLES]
OTHERS = [f for f in U.FACTIONS if f != "you"]


def small(label):
    return imgui.small_button(label)


class Designer(stages_edit.Canvas):
    """The editor's space simulation side (see the module doc). Its plane is the galaxy, a hundred times as big."""

    PART, STAGES, DEFAULTS = "cosmos", "voyages", proj.DEFAULTS_COSMOS_VOYAGE
    KIND, TAB = "voyage", "Voyages"
    SCRIPT = '''"""This game's hooks: the game is a maker.cosmos_play.Voyages, game.u procibattle's Universe."""


def on_dock(game, place):
    if not game.flags.get("docked"):
        game.flags["docked"] = True
        game.speak("Harbour", f"Welcome to {place}. First berth's free.")


def on_system(game, name):
    game.tell(f"{name}: nobody here knows you yet")
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.picked, self.joining, self.grab = None, False, (0.0, 0.0)  # (a system's number; joining: gates)
        self.at_step = 0  # the step of the story being changed
        self.worker = stages_edit.Worker(8)
        self.u, self.wrong = None, []  # the universe last made, and what's wrong with the voyage in it

    def settings(self):
        return cosmos.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.picked, self.joining, self.at_step, self.u = None, False, 0, None

    # ---- the galaxy as it is
    def made(self):
        """The chosen voyage's universe: the last one made, while another's being made (None before the first)."""
        spec, peoples = self.spec, self.st["peoples"]
        if cosmos.problems(spec) or self.held:  # (not while something's being dragged about)
            return self.u
        key = repr([spec[k] for k in cosmos.PLAN] + [spec[k] for k in ("seed", "size", "people", "goal", "count",
                                                                       "begin", "story")] + [peoples])

        def make(plan=deepcopy(spec), names=deepcopy(peoples)):
            u = cosmos.make(plan, names)
            return u, cosmos.check(plan, u)

        got = self.worker.ask(key, make)
        if got is not None:
            self.u, self.wrong = got
        return self.u

    def systems(self):
        """[(name, x, y, owner, [worlds' kinds])] on the chart."""
        spec = self.spec
        if spec["systems"] is not None:
            out = []
            for i, s in enumerate(spec["systems"]):
                s = {**U.SYSTEM, **s}
                kinds = [w.get("kind", "terran") for w in s["worlds"] or ()]
                out.append((s["name"] or f"System {i + 1}", s["at"][0] * UNIT, s["at"][1] * UNIT, s["owner"], kinds))
            return out
        return [(s.name, s.xy[0] * UNIT, s.xy[1] * UNIT, s.owner, [b["kind"] for b in s.bodies if b["moon"] < 0])
                for s in (self.u.systems if self.u is not None else ())]

    def links(self):
        if self.spec["systems"] is not None:
            return self.spec["links"]
        return [(s.id, g) for s in (self.u.systems if self.u is not None else ()) for g in s.gates if s.id < g]

    def by_hand(self):
        """Has the voyage's galaxy laid out by hand, just as it lies: whether it could be."""
        if self.spec["systems"] is None and self.u is not None:
            cosmos.by_hand(self.spec, self.u)
        return self.spec["systems"] is not None

    def another(self):
        """One more system, in the first clear place there is, with a gate to the nearest: whether there was room."""
        if not self.by_hand() or len(self.spec["systems"]) >= U.MOST_SYSTEMS:
            return False
        spots = [q[1:3] for q in self.systems()]
        x0, y0 = spots[self.picked or 0]
        for n in range(1, 400):  # round and round, outward from the one that's chosen
            far, a = 9 * math.sqrt(n) + 18, n * 2.4
            at = x0 + far * math.sin(a), y0 + far * math.cos(a)
            if all(math.dist(at, q) > 30 for q in spots):
                break
        near = min(range(len(spots)), key=lambda i: math.dist(at, spots[i]))
        taken = {s.get("name") for s in self.spec["systems"]}
        name = next(t for t in ("New Star", *(f"New Star {n}" for n in range(2, 99))) if t not in taken)
        self.spec["systems"].append(dict(U.SYSTEM, name=name, at=[round(v / UNIT, 3) for v in at], owner="",
                                         worlds=[dict(U.WORLD)], stations=[dict(U.STATION, kind="outpost")],
                                         belts=["ore"]))
        self.picked = len(self.spec["systems"]) - 1
        self.spec["links"].append([near, self.picked])
        return True

    # ---- the view
    def _words_at(self, dl, p, words, c=(1, 1, 1)):
        w, h = imgui.calc_text_size(words)
        dl.add_text((p[0] - w / 2 + 1, p[1] - h / 2 + 1), col(0, 0, 0, 0.9), words)
        dl.add_text((p[0] - w / 2, p[1] - h / 2), col(*c), words)

    def draw(self, f):
        self.made()
        systems, k = self.systems(), self.ed.pad.scale
        dl = imgui.get_background_draw_list()
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(0.025, 0.035, 0.065))
        if not systems:
            return
        if self.scale is None:
            xs, ys = [s[1] for s in systems], [s[2] for s in systems]
            wide = max(60.0, max(xs) - min(xs))
            self.fit(f, min(xs) - 25, min(ys) - 25, max(xs) + 25 + wide * 0.5, max(ys) + 35, 0.95)  # (the overlay)
        for a, b in self.links():
            if max(a, b) < len(systems):
                dl.add_line(self.px(f, *systems[a][1:3]), self.px(f, *systems[b][1:3]), col(0.4, 0.55, 0.75, 0.8),
                            1.6 * k)
        line = imgui.get_text_line_height()
        for i, (name, x, y, owner, kinds) in enumerate(systems):
            p, r = self.px(f, x, y), 7 * k
            c = U.FACTIONS[owner]["colour"] if owner in U.FACTIONS else (0.6, 0.63, 0.68)
            if i == self.picked:
                dl.add_circle(p, 2.1 * r, col(1, 1, 1, 0.95 if not self.joining else 0.5), 32, 2 * k)
            dl.add_circle_filled(p, r, col(*c))
            if i == 0:
                dl.add_circle(p, 1.55 * r, col(1.0, 0.85, 0.4), 28, 2 * k)
            for n, kind in enumerate(kinds):
                dl.add_circle_filled((p[0] + (n - (len(kinds) - 1) / 2) * 9 * k, p[1] - 2.0 * r), 3 * k,
                                     col(*WORLDS.get(kind, (1, 1, 1))))
            self._words_at(dl, (p[0], p[1] + r + line * 0.7), name)

    def overlay(self, f):
        self._begin_overlay(f)
        spec, k = self.spec, self.ed.pad.scale
        imgui.text(cosmos.words(spec))
        if spec["goal"] != "free":
            imgui.text_disabled(f"Three stars within {cosmos.par(spec)} minutes" +
                                (f", {spec['limit']} at the most" if spec["limit"] else ""))
        if self.u is None and spec["systems"] is None:
            imgui.text_disabled("Lighting the stars...")
        elif self.joining:
            imgui.text_disabled("Tap another system to join them, or part them.")
        elif self.picked is None:
            imgui.text_disabled("Drag a system, or tap it. You begin at the one with a ring.")
        if self.picked is not None and self.picked < len(self.systems()):
            imgui.push_item_width(150 * k)
            self._system(self.picked)
            imgui.pop_item_width()
        if self.u is not None and imgui.button("Another system"):
            self.error = "" if self.another() else "There's no room for another"
        if spec["systems"] is not None:
            imgui.same_line()
            if imgui.button("As the seed has it"):
                spec["systems"], spec["links"], self.picked, self.u, self.scale = None, [], None, None, None
        wrong = cosmos.problems(spec) or self.wrong or [self.error or self.worker.error]
        for w in wrong[:3]:
            if w:
                imgui.text_colored((1, 0.6, 0.4, 1), w[:80])
        imgui.end()

    def _system(self, i):
        """The chosen system's fields. (They're looked at only, until something's changed.)"""
        if self.spec["systems"] is None:
            name, _, _, owner, kinds = self.systems()[i]
            imgui.separator_text(name)
            imgui.text_disabled(f"{U.FACTIONS[owner]['name'] if owner else 'Nobody'}'s, with {len(kinds)} worlds")
            if imgui.button("Change it"):
                self.by_hand()
            return
        s = self.spec["systems"][i] = {**deepcopy(U.SYSTEM), **self.spec["systems"][i]}
        imgui.separator_text(s["name"] or f"System {i + 1}")
        _, s["name"] = imgui.input_text("Name##system", s["name"])
        _, s["owner"] = combo("Whose", s["owner"], ANYONE, ["Nobody's"] + [U.FACTIONS[p]["name"] for p in U.PEOPLES])
        _, s["star"] = combo("Star", s["star"], ["", *U.STARS], ["Any"] + [q.replace("_", " ") for q in U.STARS])
        got, v = imgui.slider_float("Danger", 0.4 if s["danger"] is None else float(s["danger"]), 0.0, 1.0, "%.2f")
        if got:
            s["danger"] = round(v, 2)
        if i and s["owner"]:
            _, s["capital"] = imgui.checkbox("Their capital", bool(s["capital"]))
        imgui.begin_child("##inside", (330 * self.ed.pad.scale, 190 * self.ed.pad.scale))
        self._worlds(s)
        self._stations(s)
        imgui.end_child()
        if imgui.button("Gates..."):
            self.joining = not self.joining
        if i:
            imgui.same_line()
            if imgui.button("Begin here"):
                cosmos.first(self.spec, i)
                self.picked = 0
            imgui.same_line()
            if imgui.button("Take it out"):
                cosmos.take_out(self.spec, i)
                self.picked, self.joining = None, False

    def _worlds(self, s):
        if s["worlds"] is None:
            imgui.text_disabled("Its worlds are made up")
            if small("Say what they are"):
                s["worlds"] = [dict(U.WORLD)]
            return
        for n, w in enumerate(s["worlds"]):
            w = s["worlds"][n] = {**deepcopy(U.WORLD), **w}
            imgui.push_id(f"world{n}")
            _, w["name"] = imgui.input_text("World", w["name"])
            _, w["kind"] = combo("It's", w["kind"], U.KINDS)
            got, moons = imgui.slider_int("Moons", len(w["moons"]), 0, U.MOST_MOONS)
            if got:
                w["moons"] = (w["moons"] + ["barren", "ice", "arid"])[:moons]
            if "giant" in w["kind"]:
                w["towns"] = []
            for q, town in enumerate(w["towns"]):
                imgui.push_id(q)
                _, w["towns"][q] = imgui.input_text("Town", town)
                imgui.pop_id()
            if "giant" not in w["kind"] and len(w["towns"]) < U.MOST_TOWNS and small("Another town"):
                w["towns"].append("")
            if w["towns"]:
                imgui.same_line()
                if small("One town less"):
                    w["towns"].pop()
            if "giant" in w["kind"]:
                w["city"] = None
            elif "cities" not in self.spec["off"] or w["city"] is not None:
                got, on = imgui.checkbox("A cyber city", w["city"] is not None)
                if got:
                    w["city"] = "" if on else None
                if w["city"] is not None:
                    _, w["city"] = imgui.input_text("City", w["city"])
            if "giant" in w["kind"] or w["moons"]:
                w["hollow"] = False
            elif "hollow" not in self.spec["off"] or w["hollow"]:
                got, w["hollow"] = imgui.checkbox("The hollow world", w["hollow"])
                if got and w["hollow"]:  # (there's one)
                    for o in self.spec["systems"]:
                        for i, v in enumerate(o["worlds"]):
                            if v is not w and v.get("hollow"):
                                o["worlds"][i] = {**v, "hollow": False}
            if len(s["worlds"]) > 1:
                if small("No such world"):
                    self._no_world(s, n)
                    imgui.pop_id()
                    break
            imgui.separator()
            imgui.pop_id()
        if len(s["worlds"]) < U.MOST_WORLDS and small("Another world"):
            s["worlds"].append(dict(deepcopy(U.WORLD), kind="barren"))

    @staticmethod
    def _no_world(s, n):
        s["worlds"].pop(n)
        for q in s["stations"] or ():
            q["world"] = max(0, q.get("world", 0) - (q.get("world", 0) >= n))

    def _stations(self, s):
        if s["stations"] is None:
            imgui.text_disabled("Its stations are made up")
            if small("Say what they are##stations"):
                s["stations"] = []
        worlds = [w.get("name") or f"World {n + 1}" for n, w in enumerate(s["worlds"] or ())]
        for n, q in enumerate(s["stations"] or ()):
            q = s["stations"][n] = {**U.STATION, **q}
            imgui.push_id(f"station{n}")
            _, q["name"] = imgui.input_text("Station", q["name"])
            _, q["kind"] = combo("It's a", q["kind"], U.STATIONS)
            if worlds:
                got, at = imgui.combo("Round", min(q["world"], len(worlds) - 1), worlds)
                q["world"] = at if got else q["world"]
            if q["kind"] == "factory":
                names = ["Nothing more" if q["makes"] else "Whatever's needed"]
                names += [U.GOODS[k[5:]][0] for k in U.LINES]
                makes = [combo(f"Makes##{m}", g, ["", *(k[5:] for k in U.LINES)], names)[1]
                         for m, g in enumerate((q["makes"] + [""])[:U.MOST_LINES])]
                q["makes"] = list(dict.fromkeys(g for g in makes if g))
            if small("No such station"):
                s["stations"].pop(n)
                imgui.pop_id()
                break
            imgui.separator()
            imgui.pop_id()
        if s["stations"] is not None and len(s["stations"]) < U.MOST_STATIONS and small("Another station"):
            s["stations"].append(dict(U.STATION, kind="outpost"))
        belts = s["belts"] if s["belts"] is not None else None
        if belts is None:
            imgui.text_disabled("Its asteroids are made up")
            if small("Say what they are##belts"):
                s["belts"] = []
            return
        for b in U.BELTS:
            got, n = imgui.slider_int(f"Belts of {U.GOODS[b][0].lower()}", belts.count(b), 0, 3)
            if got:
                s["belts"] = [q for q in belts if q != b] + [b] * n
                break

    # ---- touch
    def press(self, x, y):
        near = max(20 * self.ed.pad.scale / self.scale, 4.0)
        got = min(((math.hypot(s[1] - x, s[2] - y), i) for i, s in enumerate(self.systems())), default=None)
        if got is None or got[0] > near:
            if not self.joining:
                self.picked = None
            return False
        i = got[1]
        if self.joining and self.picked not in (None, i):
            if self.by_hand():
                cosmos.gate(self.spec, self.picked, i)
            return False
        self.picked = i
        _, a, b, _, _ = self.systems()[i]
        self.grab = x - a, y - b
        return not self.joining

    def drag(self, x, y):
        if not self.by_hand():
            return
        at = x - self.grab[0], y - self.grab[1]
        if max(map(abs, at)) < 1000 and all(math.dist(at, s[1:3]) > NEAREST for i, s in enumerate(self.systems())
                                            if i != self.picked):
            self.spec["systems"][self.picked]["at"] = [round(v / UNIT, 3) for v in at]

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Space simulation")
        _, st["unlock"] = imgui.checkbox("Each voyage opens the next", bool(st["unlock"]))
        _, st["talk"] = imgui.checkbox("People are heard to talk", bool(st["talk"]))
        self.ed.look_fields(self.ed.project.data)
        self._words()
        if imgui.collapsing_header("The peoples"):
            for p in U.PEOPLES:
                self._people(p)
        if imgui.collapsing_header("Voices in the stories"):
            self._voices()

    def _people(self, p):
        """What a people's called here. Only what's changed is kept."""
        was, mine = U.WERE[p], dict(self.st["peoples"].get(p) or {})
        imgui.push_id(p)
        for k, label in (("name", "Name"), ("about", "About them")):
            got, v = imgui.input_text(label, mine.get(k, was[k]))
            if got:
                mine[k] = v
        got, v = imgui.slider_float("Quarrelsome", float(mine.get("warlike", was["warlike"])), 0.0, 1.0, "%.2f")
        if got:
            mine["warlike"] = round(v, 2)
        imgui.separator()
        imgui.pop_id()
        mine = {k: v for k, v in mine.items() if v not in ("", was[k])}
        if mine != (self.st["peoples"].get(p) or {}):
            self.st["peoples"] = {q: v for q, v in {**self.st["peoples"], p: mine}.items() if v}

    def _voices(self):
        who = sorted({s["who"] for m in self.st["voyages"] for s in (*m["story"], m["end"]) if s["who"]})
        if not who:
            imgui.text_disabled("Nobody speaks yet.")
        for name in who:
            v = self.st["voices"].get(name)
            got, kind = combo(name, v[0] if v else "", ["", *cosmos.VOICES], ["By the name", *cosmos.VOICES])
            if got and kind:
                self.st["voices"][name] = [kind, sum(map(ord, name)) % 40]
            elif got:
                self.st["voices"].pop(name, None)

    def _set_goal(self, spec, goal):
        spec["goal"], spec["count"] = goal, cosmos.COUNTS[goal]
        if goal == "story" and not spec["story"]:
            spec["story"] = [cosmos.step()]

    def stage_fields(self, spec):
        goals = [g for g in cosmos.GOALS if g == spec["goal"] or cosmos.NEEDS.get(g) not in spec["off"]]
        changed, goal = combo("Goal", spec["goal"], goals, [cosmos.GOALS[g] for g in goals])
        if changed and goal != spec["goal"]:
            self._set_goal(spec, goal)
        if cosmos.MOST[spec["goal"]]:
            _, n = imgui.input_int("How many", int(spec["count"]), 1000 if spec["goal"] == "money" else 1)
            spec["count"] = min(cosmos.MOST[spec["goal"]], max(1, n))
        if spec["goal"] != "free":
            for k, label in (("limit", "Minutes (0: any)"), ("par", "3-star minutes")):
                _, n = imgui.input_int(label, int(spec[k]))
                spec[k] = min(cosmos.MOST_TIME, max(0, n))
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])
        if spec["goal"] == "story":
            self._story(spec)
        if imgui.collapsing_header("To begin with"):
            self._beginning(spec)
        if imgui.collapsing_header("The galaxy"):
            self._galaxy(spec)
        if imgui.collapsing_header("What there is in it"):
            self._features(spec)

    def _galaxy(self, spec):
        _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
        if spec["systems"] is None:
            _, spec["size"] = imgui.slider_int("Systems", int(spec["size"]), 4, U.MOST_SYSTEMS)
            _, spec["people"] = combo("Begin among", spec["people"], U.PEOPLES,
                                      [U.FACTIONS[p]["name"] for p in U.PEOPLES])
        else:
            imgui.text_disabled(f"{len(spec['systems'])} systems, laid out by hand")
        got, v = imgui.slider_float("Danger", float(spec["danger"]), 0.0, 3.0, "%.1f times")
        spec["danger"] = round(v, 1) if got else spec["danger"]
        _, spec["politics"] = imgui.checkbox("Peoples fall out and make up", bool(spec["politics"]))
        for n, w in enumerate(spec["wars"]):
            imgui.push_id(n)
            imgui.text(" and ".join(U.FACTIONS[p]["name"] for p in w) + " are at war")
            imgui.same_line()
            if small("Peace"):
                spec["wars"].pop(n)
                imgui.pop_id()
                break
            imgui.pop_id()
        imgui.set_next_item_width(-1)
        pairs = [[a, b] for i, a in enumerate(U.PEOPLES) for b in U.PEOPLES[i + 1:] if [a, b] not in spec["wars"]]
        got, w = combo("##war", None, [None, *pairs],
                       ["A war between..."] + [" and ".join(U.FACTIONS[p]["name"] for p in q) for q in pairs])
        if got and w:
            spec["wars"].append(w)

    def _features(self, spec):
        """A tick for each thing a voyage could do without."""
        imgui.text_wrapped("Take a tick away, and it isn't sold, met or offered anywhere in this voyage.")
        if small("All of it"):
            spec["off"] = []
        imgui.same_line()
        if small("None of it"):
            spec["off"] = list(features.FEATURES)
        for k, (name, about) in features.FEATURES.items():
            got, on = imgui.checkbox(f"{name}##off{k}", k not in spec["off"])
            if imgui.is_item_hovered():
                imgui.set_tooltip(about)
            if got:
                spec["off"] = [q for q in features.FEATURES if (q in spec["off"] if q != k else not on)]
        if "cyber" not in spec["off"]:
            self._chrome(spec)
        if "hollow" not in spec["off"]:
            self._hollow(spec)

    def _hollow(self, spec):
        imgui.separator_text("The hollow world")
        now, got = {**hollow.SETTINGS, **spec["hollow"]}, False
        for k, label, top in (("building", "Days to build its lance", 10.0), ("wait", "Days between its shots", 5.0)):
            moved, v = imgui.slider_float(label, float(now[k]), 0.0, top, "%.2f")
            if moved:
                got, now[k] = True, round(v, 2)
        if "grey" not in spec["off"]:
            for k, label, top in (("grace", "Days before the grey come", 30.0), ("gap", "Days between them", 10.0),
                                  ("spread", "Days between more, if they win", 10.0)):
                moved, v = imgui.slider_float(label, float(now[k]), 0.0, top, "%.2f")
                if moved:
                    got, now[k] = True, round(v, 2)
            moved, v = imgui.slider_int("How many times they come", int(now["waves"]), 1, 10)
            if moved:
                got, now["waves"] = True, v
        imgui.text_disabled("A day is an hour of playing.")
        if got:
            spec["hollow"] = {k: v for k, v in now.items() if v != hollow.SETTINGS[k]}

    @staticmethod
    def _chrome(spec):
        imgui.separator_text("Cybernetics and robots")
        now = {**cybernetics.SETTINGS, **spec["cyber"]}
        got, now["trade"] = imgui.checkbox("Being a borg has its price", bool(now["trade"]))
        for k, label, top, shown in (("chance", "Cyborg foes", 1.0, "%.2f"),
                                     ("robots", "Robot recruits", 10.0, "%.1f times"),
                                     ("rogue", "Those who may turn", 1.0, "%.2f"),
                                     ("impostor", "Disguised minds", 1.0, "%.2f"),
                                     ("loiter", "How long they stay", 20.0, "%.1f times")):
            moved, v = imgui.slider_float(label, float(now[k]), 0.0, top, shown)
            if moved:
                got, now[k] = True, round(v, 2)
        if got:
            spec["cyber"] = {k: v for k, v in now.items() if v != cybernetics.SETTINGS[k]}

    def _beginning(self, spec):
        ways = list(cosmos.BEGIN)
        _, spec["begin"] = combo("You are", spec["begin"], ways, [cosmos.BEGIN[w] for w in ways])
        _, spec["ship"] = imgui.input_text("Your ship's name", spec["ship"])
        for n, kind in enumerate(spec["ships"]):
            imgui.push_id(n)
            _, spec["ships"][n] = combo("You fly" if n == 0 else "And have", kind, [*U.SHIPS, *U.SHIPS.only])
            if n:
                imgui.same_line()
                if small("Not that"):
                    spec["ships"].pop(n)
                    imgui.pop_id()
                    break
            imgui.pop_id()
        if len(spec["ships"]) < 12 and small("Another ship"):
            spec["ships"].append("shuttle")
        _, n = imgui.input_int("Credits", int(spec["money"]), 500)
        spec["money"] = min(10**10, max(0, n))
        for k, (title, _, _) in U.FITTINGS.items():
            got, n = imgui.slider_int(title, int(spec["fit"].get(k, 0)), 0, U.TOP)
            if got:
                spec["fit"] = {q: v for q, v in {**spec["fit"], k: n}.items() if v}
        self._amounts(spec, "cargo", "In the hold", {g: v[0] for g, v in U.GOODS.items()}, 5)
        self._amounts(spec, "pack", "In your pack", {i: v[0] for i, v in O.ITEMS.items()}, 5)
        imgui.text("What they think of you")
        for p in U.PEOPLES:
            got, v = imgui.slider_float(U.FACTIONS[p]["name"], float(spec["likes"].get(p, 0.0)), -1.0, 1.0, "%.2f")
            if got:
                spec["likes"] = {q: x for q, x in {**spec["likes"], p: round(v, 2)}.items() if x}

    def _amounts(self, spec, part, title, names, start):
        """Some of this and some of that: {what: how many}."""
        for k in list(spec[part]):
            got, n = imgui.input_int(f"{names.get(k, k)}##{part}", int(spec[part][k]))
            if got:
                spec[part] = {q: v for q, v in {**spec[part], k: min(5000, n)}.items() if v > 0}
        left = [k for k in names if k not in spec[part]]
        got, k = combo(f"{title}##{part}more", None, [None, *left], ["More..."] + [names[q] for q in left])
        if got and k:
            spec[part] = {**spec[part], k: start}

    # ---- a story
    def _story(self, spec):
        steps = spec["story"]
        imgui.separator_text("Its story")
        if not steps:
            steps.append(cosmos.step())
        self.at_step = min(max(0, self.at_step), len(steps) - 1)
        rows = min(7, len(steps) + 1)
        if imgui.begin_list_box("##steps", (-1, rows * imgui.get_text_line_height_with_spacing())):
            for i, s in enumerate(steps):
                if imgui.selectable(f"{i + 1}. {s['title']}##s{i}", i == self.at_step):
                    self.at_step = i
            imgui.end_list_box()
        i = self.at_step
        if imgui.button("Add##step") and len(steps) < cosmos.MOST_STEPS:
            steps.insert(i + 1, cosmos.step())
            self.at_step = i + 1
        imgui.same_line()
        if imgui.button("Up##step") and i:
            steps[i - 1], steps[i] = steps[i], steps[i - 1]
            self.at_step = i - 1
        imgui.same_line()
        if imgui.button("Remove##step") and len(steps) > 1:
            steps.pop(i)
            self.at_step = min(i, len(steps) - 1)
        imgui.push_id("step")
        self._step(steps[self.at_step])
        imgui.pop_id()
        if imgui.collapsing_header("How it ends"):
            end = spec["end"]
            _, end["title"] = imgui.input_text("Title##end", end["title"])
            _, end["who"] = imgui.input_text("Who speaks##end", end["who"])
            _, end["say"] = imgui.input_text("They say##end", end["say"])
            imgui.text("What's written there")
            _, end["text"] = imgui.input_text_multiline("##endtext", end["text"], (-1, 80 * self.ed.pad.scale))
            _, n = imgui.input_int("Credits##end", int(end["money"]), 500)
            end["money"] = max(0, n)

    def _step(self, s):
        what, which, n = s["goal"]
        _, s["title"] = imgui.input_text("Title", s["title"])
        off = self.spec["off"]
        sorts = [q for q in cosmos.STEPS if q == what or cosmos.NEEDS.get(q) not in off]  # (what can be done there)
        got, now = combo("To do", what, sorts, [cosmos.STEPS[q] for q in sorts])
        if got and now != what:
            new = cosmos.step(now)
            s["goal"], s["foes"] = new["goal"], new["foes"]
            what, which, n = s["goal"]
        ways = cosmos.choices(what, self.u)
        if len(ways) > 1:
            if which not in [k for k, _ in ways]:
                ways = [*ways, (which, which)]
            _, which = combo("Which", which, [k for k, _ in ways], [v for _, v in ways])
        if what not in cosmos.ONCE:
            _, n = imgui.input_int("How many", int(n))
        s["goal"] = [what, which, min(1000, max(1, n))]
        if what == "foes":
            self._foes(s)
        _, s["who"] = imgui.input_text("Who speaks", s["who"])
        _, s["say"] = imgui.input_text("They say", s["say"])
        _, s["text"] = imgui.input_text("What to do, in words", s["text"])
        if what in ("visit", "scan", "system"):
            imgui.text_disabled("{place} in the words is wherever it turns out to be.")
        _, pay = imgui.input_int("Pays", int(s["pay"]), 100)
        s["pay"] = max(0, pay)
        gift = dict({"money": 0, "items": {}}, **(s["gift"] or {}))
        _, money = imgui.input_int("Given at once", int(gift["money"]), 100)
        gift["money"] = max(0, money)
        self._amounts(gift, "items", "And", {i: v[0] for i, v in O.ITEMS.items()}, 5)
        s["gift"] = gift if gift["money"] or gift["items"] else None

    def _foes(self, s):
        wing, name, side = s["foes"] or cosmos.step("foes")["foes"]
        now = next((k for k, v in cosmos.WINGS.items() if v == wing), "As it is")
        names = list(cosmos.WINGS) + (["As it is"] if now == "As it is" else [])
        got, k = combo("It sends", now, names)
        if got and k in cosmos.WINGS:
            wing = list(cosmos.WINGS[k])
            s["goal"][2] = len(wing)
        _, name = imgui.input_text("They're called", name)
        _, side = combo("They're of", side, OTHERS, [U.FACTIONS[f]["name"] for f in OTHERS])
        s["foes"] = [wing, name or "Stranger", side]
