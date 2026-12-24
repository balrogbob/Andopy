"""The editor's racing side (mode "racing"): the Game tab's fields (the player's car, the season), the Tracks tab
(each track's style, laps, rivals and weather) and, on the right, the chosen track from above. Drag a corner to
move it: that lays the track out by hand, from the corners the seed gave it. With a corner chosen, its radius can
be set, one can be added after it, and it can be taken out. A layout that can't be raced on isn't kept: the line
goes red and says why. Play here races on the chosen track.
"""

import math

from andopy_gui import imgui
from andopy_gui.maker import project as proj
from andopy_gui.maker import racing, stages_edit
from andopy_gui.maker.stages_edit import col, combo

ROAD = {"rally": (0.45, 0.33, 0.22)}
LAND = {"street": (0.3, 0.31, 0.33), "rally": (0.23, 0.33, 0.17)}


class Designer(stages_edit.Canvas):
    """The editor's racing side (see the module doc)."""

    PART, STAGES, DEFAULTS = "racing", "tracks", proj.DEFAULTS_RACING_TRACK
    KIND, TAB = "track", "Tracks"
    SCRIPT = '''"""This racing game's hooks: the game is a maker.racing_play.Racing, game.meet its race."""


def on_track(game, track):
    game.say(f"{track['name']}: {track['laps']} laps.")


def on_place(game, place, was):
    if place == 1:
        game.say("Out in front!")


def on_finish(game, place):
    game.flags["races"] = game.flags.get("races", 0) + 1
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.corner, self.trial = None, None            # the corner chosen; the corners while one's being changed
        self.shown, self.grab = None, (0.0, 0.0)        # the last track that could be made

    def settings(self):
        return racing.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.corner = self.trial = self.shown = None

    # ---- the track
    def track(self):
        """The chosen track (while it's being changed, as it would be), or the last good one, error saying why."""
        spec = self.spec if self.trial is None else dict(self.spec, corners=self.trial)
        try:
            self.shown = racing.track(spec)
            self.error = ""
        except (ValueError, TypeError, IndexError) as e:
            self.error = str(e)
        return self.shown

    def corners(self):
        """The corners as they stand: [[x, z, radius], ...]."""
        if self.trial is not None:
            return self.trial
        t = self.track()
        return self.spec["corners"] or (t.corners if t is not None else [])

    def change(self, corners):
        """Keeps a layout if it can be raced on; else says why not. True if it was kept."""
        self.trial = None
        corners = [[round(float(v), 2) for v in c] for c in corners]
        try:
            racing.track(dict(self.spec, corners=corners))
        except (ValueError, TypeError, IndexError) as e:
            self.ed.say(f"Not kept: {e}.", 5.0)
            return False
        self.spec["corners"] = corners
        return True

    def add_corner(self):
        """A corner in the middle of the stretch after the chosen one (or of the longest stretch)."""
        cs = [list(c) for c in self.corners()]
        n = len(cs)
        k = self.corner
        if k is None or k >= n:
            k = max(range(n), key=lambda i: math.dist(cs[i][:2], cs[(i + 1) % n][:2]))
        a, b = cs[k], cs[(k + 1) % n]
        gap = math.dist(a[:2], b[:2])
        out = gap * 0.12                                # a little to the side, so there's something to see
        dx, dz = (b[1] - a[1]) / gap * out, -(b[0] - a[0]) / gap * out
        for side in (1, -1, 0.3, -0.3):
            new = [(a[0] + b[0]) / 2 + dx * side, (a[1] + b[1]) / 2 + dz * side, round(min(a[2], b[2], gap / 4), 1)]
            try:
                racing.track(dict(self.spec, corners=cs[:k + 1] + [new] + cs[k + 1:]))
                break
            except ValueError:
                continue
        if self.change(cs[:k + 1] + [new] + cs[k + 1:]):
            self.corner = k + 1

    def remove_corner(self):
        cs = self.corners()
        if self.corner is not None and self.corner < len(cs) and self.change(cs[:self.corner] + cs[self.corner + 1:]):
            self.corner = None

    # ---- the view
    def draw(self, f):
        spec, t = self.spec, self.track()
        if t is None:
            return
        if self.scale is None:
            x0, z0 = t.xz.min(axis=0)
            x1, z1 = t.xz.max(axis=0)
            self.fit(f, x0, z0, x1, z1, 0.74)
            self.centre[1] -= f.height * 0.07 / self.scale      # clear of the window at the top
        dl = imgui.get_background_draw_list()
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(*LAND.get(spec["style"], (0.2, 0.36, 0.17))))
        step = max(1, t.n // 400)
        pts = [self.px(f, float(x), float(z)) for x, z in t.xz[::step]]
        pts.append(pts[0])
        wide = max(3.0, t.width * self.scale)
        bad = bool(self.error)
        dl.add_polyline(pts, col(0.9, 0.9, 0.9, 0.35 if bad else 0.9), wide + 3)
        dl.add_polyline(pts, col(*ROAD.get(spec["style"], (0.24, 0.24, 0.26)), 0.4 if bad else 1.0), wide)
        x, _, z = t.point(0.0)
        yaw = t.yaw(0.0)
        a, d = self.px(f, x, z), (math.sin(yaw), math.cos(yaw))         # the start line, and which way they go
        r = max(8.0, wide * 0.7)
        dl.add_line((a[0] - d[1] * r, a[1] + d[0] * r), (a[0] + d[1] * r, a[1] - d[0] * r), col(1, 1, 1), 3.0)
        tip = (a[0] + d[0] * r * 2.2, a[1] + d[1] * r * 2.2)
        dl.add_triangle_filled(tip, (a[0] + d[0] * r - d[1] * r * 0.6, a[1] + d[1] * r + d[0] * r * 0.6),
                               (a[0] + d[0] * r + d[1] * r * 0.6, a[1] + d[1] * r - d[0] * r * 0.6), col(1, 0.85, 0.3))
        cs, k = self.corners(), self.ed.pad.scale
        ends = [self.px(f, c[0], c[1]) for c in cs]
        if bad or self.trial is not None:
            dl.add_polyline(ends + ends[:1], col(1, 0.3, 0.25) if bad else col(1, 1, 1, 0.4), 2.0)
        for i, (x, y) in enumerate(ends):
            on = i == self.corner
            dl.add_circle_filled((x, y), (11 if on else 9) * k, col(1, 0.8, 0.2) if on else col(0.15, 0.45, 0.75))
            dl.add_circle((x, y), (11 if on else 9) * k, col(1, 1, 1), 0, 2.0)
            text = str(i + 1)
            w, h = imgui.calc_text_size(text)
            dl.add_text((x - w / 2, y - h / 2), col(0, 0, 0) if on else col(1, 1, 1), text)

    def overlay(self, f):
        self._begin_overlay(f)
        t, cs = self.track(), self.corners()
        if t is not None:
            by = "by hand" if self.spec["corners"] else "from the seed"
            imgui.text(f"{t.length / 1000:.2f} km, {len(cs)} corners, laid out {by}")
        if imgui.button("Add a corner"):
            self.add_corner()
        if self.corner is not None and self.corner < len(cs):
            imgui.same_line()
            if imgui.button("Take it out"):
                self.remove_corner()
        if self.corner is not None and self.corner < len(cs):
            imgui.set_next_item_width(170 * self.ed.pad.scale)
            changed, r = imgui.slider_float(f"Corner {self.corner + 1}'s radius", float(cs[self.corner][2]), 6.0, 160.0,
                                            "%.0f m")
            if changed:
                self.trial = [list(c) for c in cs]
                self.trial[self.corner][2] = r
            elif self.trial is not None and not self.held and not imgui.is_any_item_active():
                self.change(self.trial)
        else:
            imgui.text_disabled("Drag a corner to move it.")
        if self.error:
            imgui.text_colored((1, 0.6, 0.5, 1), self.error[:90])
        imgui.end()

    # ---- touch
    def press(self, x, y):
        cs = self.corners()
        near = min(range(len(cs)), key=lambda i: math.dist(cs[i][:2], (x, y)), default=None)
        if near is None or math.dist(cs[near][:2], (x, y)) * self.scale > 26 * self.ed.pad.scale:
            return False
        self.corner = near
        self.grab = (cs[near][0] - x, cs[near][1] - y)
        self.trial = None
        return True

    def drag(self, x, y):
        cs = [list(c) for c in self.corners()]
        if self.corner is None or self.corner >= len(cs):
            return
        cs[self.corner][:2] = [x + self.grab[0], y + self.grab[1]]
        self.trial = cs

    def release(self, x, y, tap):
        if self.held and self.trial is not None and not tap:
            self.change(self.trial)
        elif tap and not self.held:
            self.corner = None
        self.trial = None

    def cancel(self):
        self.trial = None

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Racing")
        _, st["unlock"] = imgui.checkbox("Each track opens the next", bool(st["unlock"]))
        _, st["qualify"] = imgui.slider_int("Place needed", int(st["qualify"]), 1, racing.MAX_RIVALS + 1)
        _, st["season"] = imgui.checkbox("A season: points over the tracks", bool(st["season"]))
        _, st["paint"] = combo("Your car", st["paint"], racing.PAINTS)
        _, st["number"] = imgui.slider_int("Your number", int(st["number"]), 1, 9)
        _, st["assist"] = imgui.checkbox("Help with the brakes", bool(st["assist"]))
        _, st["engineer"] = imgui.checkbox("An engineer on the radio", bool(st["engineer"]))
        _, st["seed"] = imgui.input_int("Rivals' seed", int(st["seed"]))
        imgui.text_disabled(", ".join(d["name"] for d in racing.rivals(st, dict(self.spec, rivals=5), 0)))
        self._words()

    def _shape(self, spec, key, value):
        """Changes what a track is made from, unless a layout by hand can't be raced on that way."""
        try:
            racing.track(dict(spec, **{key: value}))
        except ValueError as e:
            self.ed.say(f"The layout doesn't suit it: {e}.", 5.0)
            return
        spec[key] = value
        if not spec["corners"]:
            self.chosen()

    def stage_fields(self, spec):
        changed, v = combo("Style", spec["style"], racing.STYLES, [racing.STYLE_NAMES[s] for s in racing.STYLES])
        if changed:
            self._shape(spec, "style", v)
        changed, v = imgui.input_int("Seed", int(spec["seed"]))
        if changed:
            self._shape(spec, "seed", v)
        if spec["corners"]:
            if imgui.button("Forget the layout by hand"):
                spec["corners"] = None
                self.chosen()
        else:
            changed, v = imgui.slider_int("Length (0: any)", int(spec["length"]), 0, 6000, "%d m")
            if changed and (v == 0 or v >= 300):
                self._shape(spec, "length", v)
        _, spec["laps"] = imgui.slider_int("Laps", int(spec["laps"]), 1, 20)
        _, spec["rivals"] = imgui.slider_int("Rivals", int(spec["rivals"]), 0, racing.MAX_RIVALS)
        _, spec["pace"] = combo("Their pace", spec["pace"], list(racing.PACES))
        own = racing.CLASS_NAMES[racing.car_class(dict(spec, car="auto"))]
        _, spec["car"] = combo("Cars", spec["car"], ("auto",) + racing.CLASSES,
                               [f"the style's own ({own})"] + [racing.CLASS_NAMES[c] for c in racing.CLASSES])
        _, spec["sky"] = combo("Sky", spec["sky"], proj.SKIES)
        _, spec["weather"] = combo("Weather", spec["weather"], proj.WEATHERS)
        if spec["weather"] in racing.GRIP:
            imgui.text_disabled(f"Grip: {racing.GRIP[spec['weather']] * 100:.0f}% of the dry")
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])
