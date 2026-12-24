"""The editor's planes and boats side (mode "voyage"): the Game tab's fields (easy steering, the autopilot, the
harbour office's radio), the Trips tab (each trip's craft, goal, sea and wind) and, on the right, the chosen trip's
islands from above. Drag an island to move it, or a course's gate; drag the arrow at the start to move the course as
one: that places them by hand, from where the seed had them. A tap on a gate chooses it, to change its height, take it
out or put another after it. Play here makes the trip.
"""

import copy
import math

from andopy_gui import imgui, scene
from andopy_gui.maker import project as proj
from andopy_gui.maker import stages_edit, voyage
from andopy_gui.maker.stages_edit import col, combo

SEAS = ("Glassy", "Calm", "Slight", "Moderate", "Rough", "Very rough")
MAX_WIND = 25.0
LOW, HIGH = 20, 1500                                    # a ring's height
SEA, HOME, GATE = (0.13, 0.33, 0.5), (0.4, 0.9, 1.0), (1.0, 0.85, 0.3)


class Designer(stages_edit.Canvas):
    """The editor's planes and boats side (see the module doc)."""

    PART, STAGES, DEFAULTS = "voyage", "trips", proj.DEFAULTS_VOYAGE_TRIP
    KIND, TAB = "trip", "Trips"
    SCRIPT = '''"""This game's hooks: the game is a maker.voyage_play.Voyages, game.trip the trip under way."""


def on_trip(game, trip):
    game.say(f"{trip['name']}. Mind the wind.")


def on_delivered(game, load, island):
    game.flags["delivered"] = game.flags.get("delivered", 0) + 1


def on_wreck(game, how):
    game.say("We'll say no more about it.")
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.grab, self.picked = (0.0, 0.0), None       # what's held or chosen: ("isle", k), ("gate", k) or ("start",)
        self.dragging = False
        self.work, self.art = stages_edit.Worker(12), {}
        self._at = (None, None)                         # where everything is, and for which trip

    def settings(self):
        return voyage.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.picked = None

    def places(self):
        """Where the trip's things are (voyage.layout's dict)."""
        spec = self.spec
        key = voyage.key(spec)
        if self._at[0] != key:
            self._at = (key, voyage.layout(spec))
        return self._at[1]

    def by_hand(self):
        return any(self.spec[k] is not None for k in ("places", "gates"))

    def trip(self):
        """The trip itself (a voyage.Trip: its jetties, strips, people adrift and names), once it's made; None while
        something's being dragged."""
        spec = self.spec
        if self.dragging:
            return None
        st = {"trips": [copy.deepcopy(spec)], "steady": True}
        return self.work.ask(("trip", voyage.key(spec)), lambda: voyage.Trip(st, 0))

    def ground(self, k):
        """Island k's picture, once it's made (clear where it's under water)."""
        key = (int(self.spec["seed"]), k)
        if key not in self.art:
            image = self.work.ask(("isle",) + key, lambda: self._picture(*key))
            if image is None:
                return None
            while len(self.art) > 24:
                self.art.pop(next(iter(self.art))).delete()
            self.art[key] = scene.Texture(image, repeat=False)
        return self.art[key]

    @staticmethod
    def _picture(seed, k):
        import numpy as np
        land = voyage.isle(seed, k)
        out = land.texture(px=4, tile=32)[..., :3]
        g = (np.arange(out.shape[0]) + 0.5) / 4 * land.cell - land.half
        dry = land.height_at(g[None, :], g[:, None]) - land.water
        alpha = np.clip(1.0 + dry / 0.9, 0.0, 1.0) * 255
        return np.dstack([out, alpha]).astype(np.uint8)

    # ---- the view
    def _all(self, f):
        """Fits everything in."""
        at = self.places()
        spots = at["places"] + at["gates"] + ([at["start"]] if at["start"] else [])
        m = voyage.REACH + 60.0
        self.fit(f, min(p[0] for p in spots) - m, min(p[1] for p in spots) - m,
                 max(p[0] for p in spots) + m, max(p[1] for p in spots) + m, 0.94)

    def _words_at(self, dl, p, words, c=(1, 1, 1)):
        w, h = imgui.calc_text_size(words)
        dl.add_text((p[0] - w / 2 + 1, p[1] - h / 2 + 1), col(0, 0, 0, 0.8), words)
        dl.add_text((p[0] - w / 2, p[1] - h / 2), col(*c), words)

    def draw(self, f):
        if self.scale is None:
            self._all(f)
        dl, k = imgui.get_background_draw_list(), self.ed.pad.scale
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(*SEA))
        at, trip, spec = self.places(), self.trip(), self.spec
        half = voyage.CELLS * voyage.CELL / 2
        for i, (x, z) in enumerate(at["places"]):
            art = self.ground(i)
            if art is None:
                dl.add_circle_filled(self.px(f, x, z), 0.7 * half * self.scale, col(0.35, 0.5, 0.3))
            else:
                dl.add_image(art.id, self.px(f, x - half, z - half), self.px(f, x + half, z + half), (0, 1), (1, 0))
            if self.picked == ("isle", i):
                dl.add_circle(self.px(f, x, z), half * self.scale, col(1, 1, 1), 0, 2 * k)
        if trip is not None:
            self._things(f, dl, trip)
        if at["gates"]:
            self._gates(f, dl, at, voyage.gate_size(spec["craft"]))
        names = [isl.name for isl in trip.islands] if trip is not None else []
        for i, (x, z) in enumerate(at["places"]):
            home = i == 0 and spec["goal"] != "course"
            name = names[i] if i < len(names) else str(i + 1)
            p = self.px(f, x, z)
            self._words_at(dl, p, name + (" (home)" if home else ""), HOME if home else (1, 1, 1))

    def _things(self, f, dl, trip):
        """The jetties, strips and pads, and the people adrift."""
        k = self.ed.pad.scale
        for isl in trip.islands:
            if isl.strip is not None:
                x, z, yaw = isl.strip
                (sx, sz), r = voyage._ahead(yaw), isl.strip_length / 2
                dl.add_line(self.px(f, x - sx * r, z - sz * r), self.px(f, x + sx * r, z + sz * r), col(0.2, 0.2, 0.22),
                            max(3.0, voyage.STRIP_WIDTH * self.scale))
            elif trip.base == "pad":
                p, r = self.px(f, isl.pad[0], isl.pad[2]), max(4 * k, 9 * self.scale)
                dl.add_rect_filled((p[0] - r, p[1] - r), (p[0] + r, p[1] + r), col(0.3, 0.3, 0.33))
            x, z, yaw = isl.jetty
            sx, sz = voyage._ahead(yaw)
            dl.add_line(self.px(f, x, z), self.px(f, x + sx * voyage.JETTY, z + sz * voyage.JETTY),
                        col(0.7, 0.5, 0.3), max(2.0 * k, 4 * self.scale))
        for p in trip.people:
            c = self.px(f, p["x"], p["z"])
            dl.add_circle_filled(c, 6 * k, col(1, 0.5, 0.15))
            dl.add_circle(c, 6 * k, col(1, 1, 1), 0, 1.5 * k)

    def _gates(self, f, dl, at, size):
        k = self.ed.pad.scale
        start, ends = self.px(f, *at["start"]), [self.px(f, g[0], g[1]) for g in at["gates"]]
        dl.add_polyline([start] + ends, col(*GATE, 0.6), 2.0 * k)
        for i, p in enumerate(ends):
            r = max(10 * k, size / 2 * self.scale)
            dl.add_circle_filled(p, r, col(0, 0, 0, 0.35))
            dl.add_circle(p, r, col(1, 1, 1) if self.picked == ("gate", i) else col(*GATE), 0, 2.5 * k)
            self._words_at(dl, p, str(i + 1))
        dx, dy = ends[0][0] - start[0], ends[0][1] - start[1]
        d, r = math.hypot(dx, dy) or 1.0, 13 * k
        dx, dy = dx / d, dy / d
        dl.add_triangle_filled((start[0] + dx * r, start[1] + dy * r),
                               (start[0] - dx * r - dy * r * 0.8, start[1] - dy * r + dx * r * 0.8),
                               (start[0] - dx * r + dy * r * 0.8, start[1] - dy * r - dx * r * 0.8),
                               col(1, 1, 1) if self.picked == ("start",) else col(*HOME))

    def overlay(self, f):
        self._begin_overlay(f)
        spec, at = self.spec, self.places()
        kind, k = spec["craft"], self.ed.pad.scale
        about = voyage.spec_of(kind)
        size = about["span"] if voyage.is_air(kind) else about["length"]
        imgui.text(f"{voyage.craft_name(kind)}: {size:.0f} m {'across' if voyage.is_air(kind) else 'long'}, "
                   f"{about['top'] * 3.6:.0f} km/h")
        if at["gates"]:
            way = [at["start"]] + [g[:2] for g in at["gates"]]
            imgui.text_disabled(f"{sum(math.dist(a, b) for a, b in zip(way, way[1:])) / 1000:.1f} km round")
        came, speed = voyage.wind(spec)
        x, y = imgui.get_cursor_screen_pos()
        r = 9 * k
        sx, sz = voyage._ahead(came + 180.0)            # the way it blows
        dl, c = imgui.get_window_draw_list(), (x + r + 2, y + r)
        dl.add_line((c[0] - sx * r, c[1] - sz * r), (c[0] + sx * r, c[1] + sz * r), col(0.8, 0.9, 1), 2 * k)
        dl.add_circle_filled((c[0] + sx * r, c[1] + sz * r), 3.5 * k, col(0.8, 0.9, 1))
        imgui.dummy((2 * r + 6, 2 * r))
        imgui.same_line()
        imgui.text(f"Wind {speed:.0f} m/s")
        gate = self.picked[1] if self.picked and self.picked[0] == "gate" else None
        if gate is not None and gate < len(at["gates"]):
            self._gate_fields(spec, at, gate)
        if self.by_hand():
            if imgui.button("Forget the places by hand"):
                spec["islands"], spec["places"] = len(at["places"]), None
                spec["count"], spec["gates"] = len(at["gates"]) or spec["count"], None
                self.picked = None
        else:
            imgui.text_disabled("Drag an island or a gate to move it." if at["gates"] else "Drag an island to move it.")
        if self.trip() is None:
            imgui.text_disabled("Looking at the lie of the land..." if not self.work.error or self.dragging
                                else self.work.error[:90])
        imgui.end()

    def _gate_fields(self, spec, at, i):
        imgui.separator_text(f"Gate {i + 1}")
        gates = [list(g) for g in at["gates"]]
        if voyage.is_air(spec["craft"]):
            imgui.set_next_item_width(150 * self.ed.pad.scale)
            changed, high = imgui.slider_int("Height (m)", int(gates[i][2]), LOW, 400)
            if changed:
                gates[i][2] = min(HIGH, max(LOW, high))
                spec["gates"] = gates
        if len(gates) < voyage.MOST_COUNT and imgui.button("Another after it"):
            a = gates[i]
            b = gates[i + 1] if i + 1 < len(gates) else None
            if b is not None:
                new = [round((p + q) / 2) for p, q in zip(a, b)]
            else:
                x, z = gates[i - 1][:2] if i else at["start"]
                d, g = math.hypot(a[0] - x, a[1] - z) or 1.0, voyage.spacing(spec["craft"])
                new = [round(self._kept(a[0] + (a[0] - x) / d * g)), round(self._kept(a[1] + (a[1] - z) / d * g)), a[2]]
            gates.insert(i + 1, new)
            spec["gates"], spec["count"], self.picked = gates, len(gates), ("gate", i + 1)
        if len(gates) > 1:
            imgui.same_line()
            if imgui.button("Take it out"):
                gates.pop(i)
                spec["gates"], spec["count"], self.picked = gates, len(gates), None

    # ---- touch
    @staticmethod
    def _kept(v):
        return min(voyage.EDGE, max(-voyage.EDGE, v))

    def press(self, x, y):
        at, near = self.places(), 24 * self.ed.pad.scale / self.scale
        spots = [(("gate", i), g[:2]) for i, g in enumerate(at["gates"])]
        if at["start"]:
            spots.append((("start",), at["start"]))
        hit = min(spots, key=lambda s: math.dist(s[1], (x, y)), default=None)
        if hit is None or math.dist(hit[1], (x, y)) > near:
            isles = [(("isle", i), p) for i, p in enumerate(at["places"])]
            hit = min(isles, key=lambda s: math.dist(s[1], (x, y)))
            if math.dist(hit[1], (x, y)) > max(near, 0.8 * voyage.REACH):
                self.picked = None
                return False
        self.picked, self.grab = hit[0], (hit[1][0] - x, hit[1][1] - y)
        return True

    def drag(self, x, y):
        spec, at = self.spec, self.places()
        self.dragging = True
        spot = [round(self._kept(x + self.grab[0])), round(self._kept(y + self.grab[1]))]
        # the gates came from where the islands were (and the other way about): neither moves with the other
        if at["gates"] and spec["gates"] is None:
            spec["gates"], spec["count"] = [list(g) for g in at["gates"]], len(at["gates"])
        what = self.picked[0]
        if what == "isle":
            places = [list(p) for p in at["places"]]
            places[self.picked[1]] = spot
            spec["places"], spec["islands"] = places, len(places)
        elif what == "gate":
            gates = [list(g) for g in spec["gates"]]
            gates[self.picked[1]][:2] = spot
            spec["gates"] = gates
        else:
            dx, dz = spot[0] - at["start"][0], spot[1] - at["start"][1]
            spec["gates"] = [[round(self._kept(g[0] + dx)), round(self._kept(g[1] + dz)), g[2]] for g in spec["gates"]]

    def release(self, x, y, tap):
        self.dragging = False

    def cancel(self):
        self.dragging = False

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Planes and boats")
        _, st["steady"] = imgui.checkbox("Easy flying (planes level themselves)", bool(st["steady"]))
        _, st["autopilot"] = imgui.checkbox("An autopilot to take her there", bool(st["autopilot"]))
        _, st["unlock"] = imgui.checkbox("Each trip opens the next", bool(st["unlock"]))
        _, st["radio"] = imgui.checkbox("The harbour office talks on the radio", bool(st["radio"]))
        _, st["seed"] = imgui.input_int("The harbour's seed", int(st["seed"]))
        self._words()

    def _set_craft(self, spec, kind):
        """Another craft: a goal it can have, and heights a course by hand can use."""
        spec["craft"] = kind
        self.picked = None
        if spec["goal"] not in voyage.goals_for(kind):
            self._set_goal(spec, voyage.goals_for(kind)[0])
        if spec["gates"]:
            air = voyage.is_air(kind)
            spec["gates"] = [[g[0], g[1], (g[2] or 90) if air else 0] for g in spec["gates"]]

    def _set_goal(self, spec, goal):
        spec["goal"], spec["count"], spec["gates"], self.picked = goal, voyage.COUNTS[goal], None, None
        if goal == "deliver":
            spec["islands"] = max(2, int(spec["islands"]))
            if spec["places"] is not None and len(spec["places"]) < 2:
                spec["places"] = None
        self.scale = None

    def _set_islands(self, spec, n):
        """n islands; by hand, the ones there stay, and new ones go outside them."""
        if spec["places"] is not None:
            places = [list(p) for p in spec["places"][:n]]
            while len(places) < n:
                a = math.tau * len(places) / voyage.MOST_ISLANDS
                r = max(math.hypot(*p) for p in places) + 320.0
                places.append([round(self._kept(math.sin(a) * r)), round(self._kept(math.cos(a) * r))])
            spec["places"] = places
        spec["islands"], self.picked, self.scale = n, None, None

    def stage_fields(self, spec):
        crafts = voyage.crafts()
        changed, kind = combo("Craft", spec["craft"], crafts, [voyage.craft_name(c) for c in crafts])
        if changed:
            self._set_craft(spec, kind)
        goals = voyage.goals_for(spec["craft"])
        changed, goal = combo("Goal", spec["goal"], goals, [voyage.GOAL_NAMES[g] for g in goals])
        if changed and goal != spec["goal"]:
            self._set_goal(spec, goal)
        self._how_many(spec)
        least = 2 if spec["goal"] == "deliver" else 1
        changed, n = imgui.slider_int("Islands", int(spec["islands"]), least, voyage.MOST_ISLANDS)
        if changed:
            self._set_islands(spec, n)
        _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
        _, spec["traffic"] = imgui.checkbox("Other boats about", bool(spec["traffic"]))
        imgui.separator_text("Sea and sky")
        _, spec["sea"] = imgui.slider_int("Sea", int(spec["sea"]), 0, voyage.MOST_SEA, SEAS[int(spec["sea"])])
        self._wind(spec)
        _, spec["sky"] = combo("Sky", spec["sky"], proj.SKIES)
        _, spec["weather"] = combo("Weather", spec["weather"], proj.WEATHERS)
        imgui.separator_text("How hard")
        if spec["goal"] == "course":
            _, spec["rivals"] = imgui.slider_int("Rivals", int(spec["rivals"]), 0, voyage.MOST_RIVALS)
            if spec["rivals"]:
                _, spec["pace"] = combo("Their pace", spec["pace"], list(voyage.PACES))
        _, spec["time"] = imgui.input_int("Seconds allowed (0: any)", int(spec["time"]), 30)
        spec["time"] = min(36000, max(0, spec["time"]))
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])

    def _how_many(self, spec):
        if spec["gates"] is not None:
            imgui.text_disabled(f"{len(spec['gates'])} gates, by hand: tap one to add or take out")
            return
        words, most = {"deliver": ("Loads", 12), "course": ("Gates", voyage.MOST_COUNT),
                       "rescue": ("People", 12)}[spec["goal"]]
        _, spec["count"] = imgui.slider_int(words, int(spec["count"]), 1, most)

    def _wind(self, spec):
        changed, own = imgui.checkbox("Choose the wind", spec["wind"] is not None)
        if changed:
            spec["wind"] = [round(v) for v in voyage.wind(spec)] if own else None
        if spec["wind"] is not None:
            came, speed = spec["wind"]
            _, came = imgui.slider_int("It comes from", int(came), 0, 359, "%d degrees")
            _, speed = imgui.slider_float("Metres a second", float(speed), 0.0, MAX_WIND, "%.0f")
            spec["wind"] = [came, round(speed)]
