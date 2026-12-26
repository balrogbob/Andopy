"""The editor's railway side (mode "railway"): the Game tab's fields (who rides at the back), the Runs tab (each one's
goal, engine, timetable and line) and, on the right, the chosen run's line from above. Tap a station, a works or the
yard to choose it: to call there, begin there, fetch wagons from it or leave them there, for its name and what it is,
and to move it round the ring, take it out or put another after it. Changing any of them lays the line out by hand,
from how the seed had it. Play here drives it.
"""

import math

import numpy as np

from andopy_gui import imgui, scene
from andopy_gui.maker import cab_view, railway, stages_edit
from andopy_gui.maker import project as proj
from andopy_gui.maker.stages_edit import col, combo
from procibattle import railroad as R

SITES = {"station": "A station", "works": "A works", "yard": "The yard"}
COLOURS = {"station": (1.0, 0.95, 0.80), "works": (0.86, 0.62, 0.40), "yard": (0.62, 0.72, 0.86)}
WEATHERS = {"clear": "Clear", "cloud": "Cloudy", "rain": "Rain", "snow": "Snow"}
FEATURES = {"river": "A river", "hill": "A hill", "gorge": "A gorge"}


class Designer(stages_edit.Canvas):
    """The editor's railway side (see the module doc). On its plane x goes left and z up."""

    PART, STAGES, DEFAULTS = "railway", "runs", proj.DEFAULTS_RAILWAY_RUN
    KIND, TAB = "run", "Runs"
    SCRIPT = '''"""This game's hooks: the game is a maker.railway_play.Runs, and game.shift a railroad.Shift."""


def on_called(game, station, off, late):
    if off < 1:
        game.say(f"{station}, right on the mark!")


def on_beasts(game):
    game.say("Whistle! They never look where they're going.")
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.picked, self.wagon = None, None            # which site, and which wagon in the yard's table
        self.worker, self.art, self.fitted = stages_edit.Worker(8), {}, None
        self.line, self.wrong = None, []                # the line last made, and what's wrong with the run there

    def settings(self):
        return railway.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.picked = self.wagon = self.line = None

    # ---- the line as it is
    def made(self):
        """The chosen run's line: the last one made, while another's being made (None before the first)."""
        spec = self.spec
        if R.problems(spec["theme"], railway.plan(spec)):
            return self.line
        key = railway.key(spec) + repr([spec[k] for k in ("limit", "count")])

        def make(plan=dict(spec)):
            line = railway.line(plan)
            return line, railway.check(plan, line)
        got = self.worker.ask(key, make)
        if got is not None:
            if got[0].x0 != self.fitted:
                self.scale, self.fitted = None, got[0].x0
            self.line, self.wrong = got
        return self.line

    def picture(self, line):
        """The land from above, as a texture."""
        key = line.seed, line.theme, repr(line.plan)
        if key not in self.art:
            if len(self.art) > 12:
                for art in self.art.values():
                    art.delete()
                self.art.clear()
            H = line.H[::-1, ::-1]                      # (+z at the top, and +x on the left)
            look = cab_view.LOOKS[line.theme]
            gz, gx = np.gradient(H, R.CELL)
            lit = np.clip(1.0 + 1.6 * (gx + gz), 0.6, 1.45)[..., None]
            k = np.clip((H - 4) / 40, 0, 1)[..., None]
            land = (np.array(look[1]) * (1 - k) + np.array(look[2]) * k) * 330 * lit
            deep = np.clip(-H / 9, 0, 1)[..., None]
            wet = np.array((104.0, 160, 176)) * (1 - deep) + np.array((38.0, 84, 122)) * deep
            self.art[key] = scene.Texture(np.clip(np.where(H[..., None] > 0, land, wet), 0, 255).astype(np.uint8),
                                          mipmaps=False)
        return self.art[key]

    def sites(self):
        """[(kind, the number of it among its kind, name, x, z)] round the ring."""
        out, line, count = [], self.line, {"station": 0, "works": 0, "yard": 0}
        for kind, s in zip(line.kinds, line.sites):
            n = count[kind]
            count[kind] += 1
            it = line.stations[n] if kind == "station" else line.works[n] if kind == "works" else line.yard
            x, _, z, _ = line.beside(s)
            out.append((kind, n, it["name"], x, z))
        return out

    def by_hand(self):
        """Has the run's sites laid out by hand, just as they are."""
        spec, line = self.spec, self.line
        if spec["sites"] is None and line is not None:
            spec["sites"] = [dict({"kind": kind, "name": name}, **({"works": line.works[n]["kind"]}
                                                                   if kind == "works" else {}))
                             for kind, n, name, _, _ in self.sites()]
        return spec["sites"] is not None

    def rearrange(self, change):
        """change(sites) alters the list of them; stations and works keep their places in the timetable."""
        if not self.by_hand():
            return
        spec = self.spec
        sites = spec["sites"]
        was = {kind: [q for q in sites if q["kind"] == kind] for kind in ("station", "works")}
        change(sites)

        def now(kind, k, otherwise=None):
            after = [n for n, q in enumerate(q for q in sites if q["kind"] == kind)
                     if 0 <= k < len(was[kind]) and q is was[kind][k]]
            return after[0] if after else otherwise
        stops = [now("station", k) for k in spec["stops"]]
        spec["start"], spec["stops"] = now("station", spec["start"], 0), [k for k in stops if k is not None]
        spec["fetch"], spec["leave"] = now("works", spec["fetch"], 0), now("works", spec["leave"], 1)

    # ---- the view
    def _words_at(self, dl, p, words, c=(1, 1, 1)):
        w, h = imgui.calc_text_size(words)
        dl.add_text((p[0] - w / 2 + 1, p[1] - h / 2 + 1), col(0, 0, 0, 0.9), words)
        dl.add_text((p[0] - w / 2, p[1] - h / 2), col(*c), words)

    def draw(self, f):
        dl, k = imgui.get_background_draw_list(), self.ed.pad.scale
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(0.12, 0.13, 0.12))
        line, spec = self.made(), self.spec
        if line is None:
            return
        wide = -line.x0
        if self.scale is None:
            r = float(np.abs(line.xz).max()) + 110
            self.fit(f, -r, -r, r, r, 0.96)
        dl.add_image(self.picture(line).id, self.px(f, -wide, -wide), self.px(f, wide, wide), (0, 1), (1, 0))
        P = line.ring.P[::12]
        pts = [self.px(f, -x, -z) for x, _, z in P]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            dl.add_line(a, b, col(0.10, 0.09, 0.09), 5 * k)
        for a, b in zip(pts, pts[1:] + pts[:1]):
            dl.add_line(a, b, col(0.93, 0.92, 0.88), 2 * k)
        for runs, c in ((line.tunnels, (0.25, 0.22, 0.24)), ([(b["s0"], b["s1"]) for b in line.bridges],
                                                             (0.95, 0.60, 0.30))):
            for a, b in runs:
                q = [self.px(f, -x, -z) for x, _, z, _ in (line.beside(a + line._to(a, b) * n / 6) for n in range(7))]
                for one, two in zip(q, q[1:]):
                    dl.add_line(one, two, col(*c), 5 * k)
        for n in range(4):                              # which way round the trains go
            x, _, z, h = line.beside(line.length * (n + 0.5) / 4)
            p, a = self.px(f, -x, -z), math.atan2(-math.cos(h), -math.sin(h))
            dl.add_triangle_filled(*[(p[0] + 11 * k * math.cos(a + t), p[1] + 11 * k * math.sin(a + t))
                                     for t in (0.0, 2.5, -2.5)], col(1, 0.85, 0.35))
        high = imgui.get_text_line_height()
        for n, (kind, m, name, x, z) in enumerate(self.sites()):
            p, sel = self.px(f, -x, -z), n == self.picked
            dl.add_circle_filled(p, 8 * k, col(*COLOURS[kind]))
            dl.add_circle(p, (11 if sel else 8) * k, col(1, 1, 1) if sel else col(0, 0, 0, 0.8), 24, 2 * k)
            self._words_at(dl, (p[0], p[1] + 8 * k + high * 0.7), name)
            said = self.role(spec, kind, m)
            if said:
                self._words_at(dl, (p[0], p[1] - 8 * k - high * 0.7), said, (1, 0.88, 0.45))

    @staticmethod
    def role(spec, kind, m):
        """What a site is to the run, in a word or two."""
        goal, out = spec["goal"], []
        if kind == "station" and goal in ("call", "drive"):
            out += ["start"] * (m == spec["start"])
            if goal == "call":
                out += [str(i + 1) for i, k in enumerate(spec["stops"]) if k == m]
        elif kind == "works" and goal == "goods":
            out += ["fetch"] * (m == spec["fetch"]) + ["leave"] * (m == spec["leave"])
        return ", ".join(out)

    def overlay(self, f):
        self._begin_overlay(f)
        spec, line = self.spec, self.line
        if line is None:
            imgui.text_disabled("Surveying the line...")
        else:
            wrong = railway.problems(spec)
            if not wrong:
                imgui.push_text_wrap_pos(300 * self.ed.pad.scale)
                imgui.text_wrapped(railway.words(spec, line))
                imgui.pop_text_wrap_pos()
            imgui.text_disabled(f"{line.length / 1000:.1f} km round, up to {line.limit.max() * 3.6:.0f} km/h")
            sites = self.sites()
            if self.picked is None or self.picked >= len(sites):
                imgui.text_disabled("Tap a station, a works or the yard.")
            else:
                self._picked(sites)
            if any(spec[k] is not None for k in ("sites", "features")) and imgui.button("Put it back as it came"):
                spec["sites"] = spec["features"] = self.picked = None
                spec.update({k: self.DEFAULTS[k] for k in ("start", "fetch", "leave")}, stops=list(
                    self.DEFAULTS["stops"]))
        wrong = railway.problems(spec) or self.wrong or [self.error or self.worker.error]
        if wrong[0]:
            imgui.text_colored((1, 0.6, 0.4, 1), wrong[0][:70])
        imgui.end()

    def _picked(self, sites):
        spec, n, k = self.spec, self.picked, self.ed.pad.scale
        kind, m, name, _, _ = sites[n]
        imgui.separator_text(name)
        if kind == "station" and spec["goal"] in ("call", "drive"):
            if spec["start"] != m and imgui.button("Begin here"):
                spec["start"] = m
            if spec["goal"] == "call":
                if spec["start"] != m:
                    imgui.same_line()
                if len(spec["stops"]) < railway.MOST_STOPS and imgui.button("Call here next"):
                    spec["stops"] = [*spec["stops"], m]
                if m in spec["stops"]:
                    imgui.same_line()
                    if imgui.button("Don't call here"):
                        spec["stops"] = [q for q in spec["stops"] if q != m]
        elif kind == "works" and spec["goal"] == "goods":
            for name_, other, words in (("fetch", "leave", "Fetch from here"), ("leave", "fetch", "Leave them here")):
                if name_ == "leave":
                    imgui.same_line()
                if imgui.button(words) and spec[name_] != m:
                    if spec[other] == m:                # (the two change places)
                        spec[other] = spec[name_]
                    spec[name_] = m
        imgui.push_item_width(170 * k)
        own = spec["sites"][n] if spec["sites"] and n < len(spec["sites"]) else None
        changed, new = imgui.input_text("Name##site", own["name"] if own else name)
        if changed and self.by_hand():
            spec["sites"][n]["name"] = new
        kinds = list(SITES)
        changed, to = combo("It's", kind, kinds, list(SITES.values()))
        if changed and to != kind:
            fresh = dict({"kind": to, "name": ""}, **({"works": "farm"} if to == "works" else {}))
            self.rearrange(lambda q: q.__setitem__(n, fresh))
        elif kind == "works":
            now = own["works"] if own and own["kind"] == "works" else self.line.works[m]["kind"]
            changed, to = combo("Of", now, sorted(R.GOODS), [f"{R.WORKS[q]}: {R.GOODS[q][1]}" for q in sorted(R.GOODS)])
            if changed and self.by_hand():
                spec["sites"][n]["works"] = to
        imgui.pop_item_width()
        for words, by in (("Back", -1), ("On", 1)):
            if imgui.button(f"{words}##move"):
                to = (n + by) % len(sites)

                def swap(q, to=to):
                    q[n], q[to] = q[to], q[n]
                self.rearrange(swap)
                self.picked = to
            imgui.same_line()
        if imgui.button("Another after it") and len(sites) < R.MOST_SITES:
            self.rearrange(lambda q: q.insert(n + 1, {"kind": "station", "name": ""}))
            self.picked = n + 1
        imgui.same_line()
        if imgui.button("Take it out") and len(sites) > R.FEWEST_SITES:
            self.rearrange(lambda q: q.pop(n))
            self.picked = None

    # ---- touch
    def press(self, x, y):
        return False

    def release(self, x, y, tap):
        if tap and self.line is not None:
            near = 26 * self.ed.pad.scale / self.scale
            got = sorted((math.hypot(-x - q[3], -y - q[4]), n) for n, q in enumerate(self.sites()))
            self.picked = got[0][1] if got[0][0] < near else None

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Railway")
        _, st["unlock"] = imgui.checkbox("Each run opens the next", bool(st["unlock"]))
        _, st["talk"] = imgui.checkbox("There's a guard, who talks", bool(st["talk"]))
        if st["talk"]:
            _, st["guard"] = imgui.input_text("Who", st["guard"])
        self._words()

    def stage_fields(self, spec):
        goals = list(railway.GOALS)
        _, spec["goal"] = combo("Goal", spec["goal"], goals, [railway.GOALS[g] for g in goals])
        goal = spec["goal"]
        if goal == "drive":
            _, n = imgui.input_float("Kilometres", float(spec["count"]), 0.5, 5.0, "%.1f")
            spec["count"] = round(min(100.0, max(0.2, n)), 1)
        elif goal == "goods":
            _, spec["wagons"] = imgui.slider_int("Wagons", int(spec["wagons"]), 1, 9)
        elif goal == "sort":
            self._table(spec)
        if goal != "sort":
            names = [q for q in R.ENGINES if q != "shunter"] + ["shunter"]
            _, spec["engine"] = combo("Engine", spec["engine"], names, [R.ENGINES[q].title for q in names])
        paints = ["", *R.LIVERIES]
        _, spec["livery"] = combo("Painted", spec["livery"], paints,
                                  ["As it comes"] + [cab_view.LIVERY_NAMES[q] for q in R.LIVERIES])
        if goal in ("call", "drive"):
            most = max(1, railway.coaches(spec))
            _, n = imgui.slider_int("Coaches", min(int(spec["cars"]), most), int(goal == "call"), most)
            spec["cars"] = n
        _, spec["fireman"] = imgui.checkbox("There's a fireman to shovel", bool(spec["fireman"]))
        if goal in ("call", "goods"):
            _, n = imgui.slider_float("Timetable", float(spec["ease"]), 0.8, 3.0, "%.2f")
            spec["ease"] = round(n, 2)
        _, n = imgui.input_int("Minutes (0: any)", int(spec["limit"]))
        spec["limit"] = min(railway.MOST_TIME, max(0, n))
        _, spec["least"] = imgui.slider_int("Stars it takes", int(spec["least"]), 1, 3)
        imgui.separator_text("The day")
        _, spec["hour"] = imgui.slider_float("Hour of the day", float(spec["hour"]), 0.0, 24.0, "%.1f")
        _, spec["weather"] = combo("Weather", spec["weather"], list(WEATHERS), list(WEATHERS.values()))
        if goal != "sort":
            _, spec["traffic"] = imgui.slider_int("Other trains", int(spec["traffic"]), 0, 2)
            if spec["traffic"]:
                _, spec["crossing"] = imgui.checkbox("You may have to wait for one", bool(spec["crossing"]))
            _, spec["herds"] = imgui.checkbox("Beasts on the line", bool(spec["herds"]))
        self._line(spec)
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])

    def _line(self, spec):
        imgui.separator_text("The line")
        themes = list(R.THEMES)
        _, spec["theme"] = combo("Country", spec["theme"], themes, [R.THEMES[t]["title"] for t in themes])
        T = R.THEMES[spec["theme"]]
        _, title = imgui.input_text("Called", spec["title"] or T["title"])
        spec["title"] = title if title and title != T["title"] else None
        _, n = imgui.slider_float("Hills", float(T["hills"] if spec["hills"] is None else spec["hills"]), 0.0, 30.0,
                                  "%.0f m")
        spec["hills"] = None if round(n) == T["hills"] else round(n)
        _, n = imgui.slider_int("Fastest (km/h)", int(spec["speed"] or T["speed"]), 30, 120)
        spec["speed"] = None if n == T["speed"] else n
        have = R.FEATURES if spec["features"] is None else spec["features"]
        for i, (what, words) in enumerate(FEATURES.items()):
            if i:
                imgui.same_line()
            changed, on = imgui.checkbox(f"{words}##feature", what in have)
            if changed:
                got = [q for q in R.FEATURES if (on if q == what else q in have)]
                spec["features"] = None if len(got) == len(R.FEATURES) else got
        _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))

    def _table(self, spec):
        """The yard: tap a wagon to pick it up, and a road to put it there; and the order they're wanted in."""
        tall = 30 * self.ed.pad.scale
        imgui.text_disabled("Tap a wagon, then a road to put it on.")
        holds, move = (5, 3, 3), None
        for n, road in enumerate(spec["sides"]):
            if imgui.button(f"Road {n + 1}##road", (0, tall)) and self.wagon is not None and len(road) < holds[n]:
                move = n
            for t in road:
                imgui.same_line()
                sel = t == self.wagon
                if sel:
                    imgui.push_style_color(imgui.Col_.button, (0.75, 0.50, 0.15, 1))
                if imgui.button(f"{t}##wagon{t}", (tall, tall)):
                    self.wagon = None if sel else t
                if sel:
                    imgui.pop_style_color()
        if move is not None:
            spec["sides"] = [[t for t in road if t != self.wagon] + [self.wagon] * (n == move)
                             for n, road in enumerate(spec["sides"])]
        tags = [t for road in spec["sides"] for t in road]
        if imgui.button("Another wagon") and len(tags) < min(railway.MOST_TAG, sum(holds)):
            n = next(n for n, road in enumerate(spec["sides"]) if len(road) < holds[n])
            spec["sides"][n].append(next(t for t in range(1, 99) if t not in tags))
        if self.wagon in tags:
            imgui.same_line()
            if imgui.button("Take it out##wagon") and len(tags) > 1:
                spec["sides"] = [[t for t in road if t != self.wagon] for road in spec["sides"]]
                spec["want"] = [t for t in spec["want"] if t != self.wagon]
                self.wagon = None
            imgui.same_line()
            wanted = self.wagon in spec["want"]
            if imgui.button("Not wanted" if wanted else "Wanted next") and (wanted or len(spec["want"]) < holds[0]):
                spec["want"] = [t for t in spec["want"] if t != self.wagon] + [self.wagon] * (not wanted)
        imgui.text("Wanted on road 1: " + " ".join(map(str, spec["want"])))
