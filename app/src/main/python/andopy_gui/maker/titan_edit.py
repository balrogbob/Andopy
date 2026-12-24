"""The editor's titan side (mode "titan"): the Game tab's fields (which titan, the bridge's radio), the Missions tab
(each mission's ground, goal, waves and titan) and, on the right, the chosen mission's ground from above. Drag the
arrow to move where the titan starts (and the dot before it to turn it), the square to move the place it guards, and
the rings to move the marks: that places them by hand, from where the seed had them. Play here plays the mission.
"""

import json
import math

from andopy_gui import imgui, scene
from andopy_gui.maker import project as proj
from andopy_gui.maker import stages_edit, titan
from andopy_gui.maker.stages_edit import col, combo


class Designer(stages_edit.Canvas):
    """The editor's titan side (see the module doc)."""

    PART, STAGES, DEFAULTS = "titan", "missions", proj.DEFAULTS_TITAN_MISSION
    KIND, TAB = "mission", "Missions"
    SCRIPT = '''"""This titan game's hooks: the game is a maker.titan_war.TitanWar, game.battle its fight."""


def on_mission(game, mission):
    game.say(f"{mission['name']}. All hands to stations.")


def on_wave(game, number):
    if number == 2:
        game.battle.spawn("bomber")
        game.say("One of them can fly!")


def on_kill(game, foe):
    game.flags["kills"] = game.flags.get("kills", 0) + 1
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.grab, self.picked = (0.0, 0.0), None      # what's held: "start", "turn", "base" or a mark's number
        self.work, self.art = stages_edit.Worker(8), {}

    def settings(self):
        return titan.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.picked = None

    @property
    def kind(self):
        spec = self.spec
        return self.st["titan"] if spec["titan"] == "auto" else spec["titan"]

    def places(self):
        """Where the mission's things are (titan.layout's dict)."""
        return titan.layout(self.spec)

    def by_hand(self):
        return any(self.spec[k] is not None for k in ("start", "base", "marks"))

    # ---- the view
    def ground(self):
        """The ground's picture, once it's made."""
        spec = self.spec
        key = (spec["land"], int(spec["seed"]))
        if key not in self.art:
            image = self.work.ask(key, lambda: stages_edit.from_above(titan.land(*key)))
            if image is None:
                return None
            while len(self.art) > 5:
                self.art.pop(next(iter(self.art))).delete()
            self.art[key] = scene.Texture(image, repeat=False)
        return self.art[key]

    def _nose(self, at):
        """The dot that turns the titan: ahead of it."""
        a, r = math.radians(at[2]), 260.0
        return at[0] + math.sin(a) * r, at[1] + math.cos(a) * r

    def draw(self, f):
        spec, half = self.spec, titan.SIZE / 2
        if self.scale is None:
            self.fit(f, -half, -half, half, half, 0.94)
        dl, k = imgui.get_background_draw_list(), self.ed.pad.scale
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(0.09, 0.1, 0.11))
        a, b = self.px(f, -half, -half), self.px(f, half, half)
        art = self.ground()
        if art is None:
            dl.add_rect_filled(a, b, col(0.2, 0.24, 0.2))
        else:
            dl.add_image(art.id, a, b, (0, 1), (1, 0))
        e = titan.EDGE
        dl.add_rect(self.px(f, -e, -e), self.px(f, e, e), col(1, 1, 1, 0.35), 0, 1.5)
        at = self.places()
        start = self.px(f, *at["start"][:2])
        if spec["goal"] in ("reach", "destroy"):
            ends = [self.px(f, *m) for m in at["marks"]]
            if spec["goal"] == "reach":
                dl.add_polyline([start] + ends, col(1, 0.85, 0.3, 0.6), 2.0 * k)
            for i, p in enumerate(ends):
                c = col(1, 0.85, 0.3) if spec["goal"] == "reach" else col(1, 0.35, 0.25)
                r = max(11 * k, titan.NEAR_MARK * self.scale)
                dl.add_circle_filled(p, r, col(0, 0, 0, 0.35))
                dl.add_circle(p, r, col(1, 1, 1) if self.picked == i else c, 0, 3 * k)
                w, h = imgui.calc_text_size(str(i + 1))
                dl.add_text((p[0] - w / 2, p[1] - h / 2), col(1, 1, 1), str(i + 1))
        if spec["goal"] == "defend":
            p, r = self.px(f, *at["base"]), max(10 * k, 85 * self.scale)
            dl.add_rect_filled((p[0] - r, p[1] - r), (p[0] + r, p[1] + r), col(0.35, 0.65, 0.95, 0.75))
            dl.add_rect((p[0] - r, p[1] - r), (p[0] + r, p[1] + r), col(1, 1, 1), 0, 2 * k)
        dl.add_circle(start, titan.GUN_RANGE * self.scale, col(0.4, 0.9, 1, 0.25), 0, 1.5)      # its guns' reach
        nose = self.px(f, *self._nose(at["start"]))
        d = math.radians(at["start"][2])
        d, r = (math.sin(d), math.cos(d)), 13 * k
        dl.add_line(start, nose, col(0.4, 0.9, 1, 0.8), 2 * k)
        dl.add_circle_filled(nose, 6 * k, col(1, 1, 1) if self.picked == "turn" else col(0.4, 0.9, 1))
        dl.add_triangle_filled((start[0] + d[0] * r, start[1] + d[1] * r),
                               (start[0] - d[0] * r - d[1] * r * 0.8, start[1] - d[1] * r + d[0] * r * 0.8),
                               (start[0] - d[0] * r + d[1] * r * 0.8, start[1] - d[1] * r - d[0] * r * 0.8),
                               col(1, 1, 1) if self.picked == "start" else col(0.4, 0.9, 1))

    def overlay(self, f):
        self._begin_overlay(f)
        spec = self.spec
        t = titan.TITANS[self.kind]
        imgui.text(f"{self.kind.capitalize()}: {t['height']:.0f} m tall, {t['walk'] * titan.PACE * 3.6:.0f} km/h")
        ws = titan.waves(spec)
        for i, w in enumerate(ws[:8]):
            what = ", ".join(f"{n} {titan.FOE_NAMES[kind].lower()}" for kind, n in w.items())
            imgui.text_disabled(f"Wave {i + 1}: {what}")
        if len(ws) > 8:
            imgui.text_disabled(f"and {len(ws) - 8} more")
        if self.by_hand():
            if imgui.button("Forget the places by hand"):
                spec["start"] = spec["base"] = spec["marks"] = None
        else:
            imgui.text_disabled("Drag the titan or a mark to move it.")
        if self.ground() is None and self.work.error:
            imgui.text_colored((1, 0.6, 0.5, 1), self.work.error[:90])
        imgui.end()

    # ---- touch
    def press(self, x, y):
        at, goal = self.places(), self.spec["goal"]
        spots = [("turn", self._nose(at["start"])), ("start", at["start"][:2])]
        if goal == "defend":
            spots.append(("base", at["base"]))
        if goal in ("reach", "destroy"):
            spots += list(enumerate(at["marks"]))
        name, spot = min(spots, key=lambda s: math.dist(s[1], (x, y)))
        if math.dist(spot, (x, y)) * self.scale > 26 * self.ed.pad.scale:
            self.picked = None
            return False
        self.picked, self.grab = name, (spot[0] - x, spot[1] - y)
        return True

    def drag(self, x, y):
        spec, at, e = self.spec, self.places(), titan.EDGE
        x, y = x + self.grab[0], y + self.grab[1]
        spot = [round(min(e, max(-e, x))), round(min(e, max(-e, y)))]
        if self.picked == "turn":
            s = at["start"]
            spec["start"] = [s[0], s[1], round(math.degrees(math.atan2(x - s[0], y - s[1])) % 360.0)]
        elif self.picked == "start":
            # the marks came from where it started: they stay where they were
            if spec["goal"] in ("reach", "destroy") and spec["marks"] is None:
                spec["marks"] = at["marks"]
            spec["start"] = spot + [at["start"][2]]
        elif self.picked == "base":
            spec["start"] = spec["start"] or at["start"]
            spec["base"] = spot
        elif self.picked is not None:
            marks = at["marks"]
            marks[self.picked] = spot
            spec["marks"] = marks

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Titan")
        _, st["titan"] = combo("The titan", st["titan"], list(titan.TITANS), [n.capitalize() for n in titan.TITANS])
        _, st["unlock"] = imgui.checkbox("Each mission opens the next", bool(st["unlock"]))
        _, st["radio"] = imgui.checkbox("The bridge talks over the intercom", bool(st["radio"]))
        _, st["seed"] = imgui.input_int("The crew's seed", int(st["seed"]))
        self._words()

    def _set_count(self, spec, n):
        n = max(1, min(9, int(n)))
        if spec["marks"] is not None and n != len(spec["marks"]):
            marks = [list(m) for m in spec["marks"][:n]]
            while len(marks) < n:
                x, z = marks[-1]
                r = 600.0 if math.hypot(x, z) < 1200 else -600.0        # on, or back towards the middle
                d = math.hypot(x, z) or 1.0
                marks.append([round(x + (x / d or 1.0) * r), round(z + z / d * r)])
            spec["marks"] = marks
        spec["count"] = n

    def stage_fields(self, spec):
        _, spec["goal"] = combo("Goal", spec["goal"], titan.GOALS, [titan.GOAL_NAMES[g] for g in titan.GOALS])
        if spec["goal"] == "defend":
            _, spec["place"] = combo("What it guards", spec["place"], titan.BASES,
                                     [titan.BASE_NAMES[b] for b in titan.BASES])
        if spec["goal"] in ("reach", "destroy"):
            n = len(spec["marks"]) if spec["marks"] is not None else int(spec["count"])
            changed, n = imgui.slider_int("Marks" if spec["goal"] == "reach" else "Bunkers", n, 1, 9)
            if changed:
                self._set_count(spec, n)
        _, spec["titan"] = combo("Titan", spec["titan"], ["auto"] + list(titan.TITANS),
                                 ["the game's own"] + [n.capitalize() for n in titan.TITANS])
        _, spec["land"] = combo("Ground", spec["land"], list(titan.LANDS), [titan.LAND_NAMES[n] for n in titan.LANDS])
        _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
        _, spec["sky"] = combo("Sky", spec["sky"], proj.SKIES)
        _, spec["weather"] = combo("Weather", spec["weather"], proj.WEATHERS)
        self._waves(spec)
        imgui.separator_text("How hard")
        _, spec["lives"] = imgui.slider_int("Times it can get up", int(spec["lives"]), 0, 9)
        _, spec["hull"] = imgui.slider_float("Its hull", float(spec["hull"]), 0.2, 5.0, "%.1f x")
        _, spec["toughness"] = imgui.slider_float("Their armour", float(spec["toughness"]), 0.2, 5.0, "%.1f x")
        _, spec["decks"] = imgui.checkbox("Start on foot, on the bridge", bool(spec["decks"]))
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])

    def _waves(self, spec):
        imgui.separator_text("The waves")
        least = 0 if spec["goal"] in ("reach", "destroy") else 1
        if not spec["wave_list"]:
            _, spec["waves"] = imgui.slider_int("Waves", max(least, int(spec["waves"])), least, 20)
            if imgui.button("Choose them by hand"):
                spec["wave_list"] = json.loads(json.dumps(titan.waves(spec))) or [{"tank": 3}]
            return
        ws, gone = spec["wave_list"], None
        for i, w in enumerate(ws):
            imgui.push_id(f"wave{i}")
            if imgui.collapsing_header(f"Wave {i + 1}: {sum(w.values())} of them###w"):
                for kind in titan.COMERS:
                    n = int(w.get(kind, 0))
                    imgui.set_next_item_width(110 * self.ed.pad.scale)
                    changed, n = imgui.slider_int(titan.FOE_NAMES[kind], n, 0, 12)
                    if changed:
                        w[kind] = n
                        for k in [k for k, v in w.items() if v <= 0 and len(w) > 1]:
                            del w[k]
                        if not any(w.values()):                 # a wave of none would be no wave
                            w[kind] = 1
                if len(ws) > 1 and imgui.button("Take this wave out"):
                    gone = i
            imgui.pop_id()
        if gone is not None:
            ws.pop(gone)
        if imgui.button("Add a wave"):
            ws.append(dict(ws[-1]))
        imgui.same_line()
        if imgui.button("Back to the seed's"):
            spec["wave_list"], spec["waves"] = None, len(ws)
