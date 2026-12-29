"""What the editor's sides for games in stages share (maker/tower_edit.py, maker/racing_edit.py,
maker/platformer_edit.py, maker/table_edit.py, maker/titan_edit.py, maker/voyage_edit.py, maker/tactics_edit.py,
maker/farm_edit.py, maker/dive_edit.py, maker/fishing_edit.py, maker/railway_edit.py, maker/stealth_edit.py,
maker/strategy_edit.py, maker/cosmos_edit.py, maker/climb_edit.py and maker/backrooms_edit.py): the list of stages,
slow work done off to the side, and a view of the chosen one to pan, zoom and draw on.

A designer says what it's of (PART, STAGES, DEFAULTS, KIND, TAB, SCRIPT), and has draw(f) and overlay(f) for the
view, game_fields() for the Game tab and stage_fields(spec) for its own.
"""

import copy
import math
import threading

from andopy_gui import imgui
from andopy_gui.maker import project as proj


def combo(label, value, options, names=None):
    """(changed, value) of a choice among options."""
    options = list(options)
    names = names or [str(o).replace("_", " ") for o in options]
    changed, j = imgui.combo(label, options.index(value) if value in options else 0, list(names))
    return changed, options[j]


def col(r, g, b, a=1.0):
    return imgui.color_u32(r, g, b, a)


class Worker:
    """Slow work done off the window's thread, one piece at a time: ask(key, fn) returns the result once it's
    there, else None (error: why it failed)."""

    def __init__(self, most=30):
        self.most = most                                # how many results are kept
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
                while len(self.done) > self.most:
                    self.done.pop(next(iter(self.done)))
                self.done[key] = out
            self.thread = threading.Thread(target=run, daemon=True)
            self.thread.start()
        return None


def from_above(land, px=4):
    """A picture (h, w, 3 of uint8, for scene.Texture) of a procibattle Landscape from above, its water too."""
    import numpy as np
    out = land.texture(px=px, tile=32).astype(float)
    if land.water is not None:
        g = (np.arange(out.shape[0]) + 0.5) / px * land.cell - land.half
        deep = land.water - land.height_at(g[None, :], g[:, None])
        k = np.where(deep > 0, np.clip(0.35 + deep / (0.3 * float(np.ptp(land.heights)) + 1e-6), 0.0, 0.9), 0.0)
        k = k[..., None]
        out = out * (1 - k) + np.array([40.0, 92.0, 138.0]) * k
    return out.astype(np.uint8)


class Designer:
    """An editor's side for a game in stages (see the module doc)."""

    PART, STAGES, DEFAULTS = "", "stages", {}          # the project's part, its list, and what a new one has
    KIND, TAB, SCRIPT = "stage", "Stages", ""          # what a stage is called, its tab, a new script's text

    def __init__(self, editor):
        self.ed = editor
        self.st = self.settings()
        self.sel, self.fingers, self.error = 0, {}, ""

    def settings(self):
        raise NotImplementedError

    @property
    def list(self):
        self.st = self.settings()                      # undo puts another dict's contents in
        return self.st[self.STAGES]

    @property
    def spec(self):
        """The chosen stage's dict."""
        stages = self.list
        self.sel = min(max(0, self.sel), len(stages) - 1)
        return stages[self.sel]

    def start_here(self):
        return self.sel

    def chosen(self):
        """Another stage was chosen from the list."""

    def wheel(self, amount):
        pass

    # ---- the panel
    def stages_tab(self):
        spec, stages = self.spec, self.st[self.STAGES]
        if imgui.begin_list_box("##stages", (-1, min(6, len(stages) + 1) * imgui.get_text_line_height_with_spacing())):
            for i, m in enumerate(stages):
                if imgui.selectable(f"{i + 1}. {m['name']}##m{i}", i == self.sel):
                    self.sel = i
                    self.chosen()
            imgui.end_list_box()
        if imgui.button("Add"):
            proj.new_stage(stages, self.DEFAULTS)
            self.sel = len(stages) - 1
            self.chosen()
        imgui.same_line()
        if imgui.button("Copy"):
            extra = copy.deepcopy(spec)
            names = {m["name"] for m in stages}
            extra["name"] = next(f"{spec['name']} {i}" for i in range(2, 999) if f"{spec['name']} {i}" not in names)
            stages.insert(self.sel + 1, extra)
            self.sel += 1
            self.chosen()
        imgui.same_line()
        if imgui.button("Up") and self.sel > 0:
            stages[self.sel - 1], stages[self.sel] = stages[self.sel], stages[self.sel - 1]
            self.sel -= 1
        imgui.same_line()
        if imgui.button("Remove") and len(stages) > 1:
            stages.pop(self.sel)
            self.chosen()
        spec = self.spec
        imgui.separator_text(f"The {self.KIND}")
        _, spec["name"] = imgui.input_text("Name", spec["name"])
        self.stage_fields(spec)

    def stage_fields(self, spec):
        raise NotImplementedError

    def game_fields(self):
        raise NotImplementedError

    def _words(self):
        """The words every game in stages has."""
        st = self.st
        _, st["intro"] = imgui.input_text("First words", st.get("intro", ""))
        _, st["won_text"] = imgui.input_text("Won text", st.get("won_text", ""))
        imgui.text_disabled(f"The {self.KIND}s are in the {self.TAB} tab.")

    # ---- a window over the view, top right
    def _begin_overlay(self, f):
        imgui.set_next_window_pos((f.width - 10, 10), imgui.Cond_.always, (1.0, 0.0))
        imgui.set_next_window_bg_alpha(0.7)
        imgui.begin("##stageview", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings)

    def _choices(self, options, names, value, across):
        """Radio buttons, some across; the value chosen."""
        for i, b in enumerate(options):
            if i % across:
                imgui.same_line()
            if imgui.radio_button(names[b], value == b):
                value = b
        return value


class Canvas(Designer):
    """A designer whose view is a plane to pan and zoom: drag to move it (or what's under the finger), pinch or
    the wheel to zoom. press(x, y) says whether a touch takes hold of something; drag(x, y) and release(x, y, tap)
    follow it; cancel() lets go of it unfinished (a second finger came down). x and y are in the plane's units."""

    def __init__(self, editor):
        super().__init__(editor)
        self.centre, self.scale = [0.0, 0.0], None      # scale: pixels a unit (None: fitted when next drawn)
        self.last, self.held, self.pinch = {}, False, None

    def press(self, x, y):
        return False

    def drag(self, x, y):
        pass

    def release(self, x, y, tap):
        pass

    def cancel(self):
        pass

    def chosen(self):
        self.scale = None

    # ---- the plane
    def _middle(self, f):
        x0 = self.ed.panel_w
        return x0 + (f.width - x0) / 2, f.height / 2

    def fit(self, f, x0, y0, x1, y1, margin=0.88):
        """Fits a rectangle of the plane to the view."""
        w, h = max(1.0, f.width - self.ed.panel_w), f.height
        self.scale = margin * min(w / max(1e-3, x1 - x0), h / max(1e-3, y1 - y0))
        self.centre = [(x0 + x1) / 2, (y0 + y1) / 2]

    def px(self, f, x, y):
        """The pixel of a point of the plane."""
        mx, my = self._middle(f)
        return mx + (x - self.centre[0]) * self.scale, my + (y - self.centre[1]) * self.scale

    def at(self, px, py):
        """The point of the plane under a pixel."""
        mx, my = self._middle(self.ed.frame_)
        return self.centre[0] + (px - mx) / self.scale, self.centre[1] + (py - my) / self.scale

    def zoom(self, k, px, py):
        """Zooms in k times about a pixel, which stays on the same point."""
        if self.scale is None:
            return
        x, y = self.at(px, py)
        self.scale = min(400.0, max(0.05, self.scale * k))
        x1, y1 = self.at(px, py)
        self.centre[0] += x - x1
        self.centre[1] += y - y1

    def wheel(self, amount):
        x, y = self.ed.keys.pointer or self._middle(self.ed.frame_)
        self.zoom(1.15 ** amount, x, y)

    # ---- touch
    def down(self, f):
        self.fingers[f.id], self.last[f.id] = f, (f.x, f.y)
        if self.scale is None:
            return
        if len(self.fingers) == 2:
            if self.held:
                self.held = False
                self.cancel()
            self.pinch = self._pinched()
        elif len(self.fingers) == 1:
            self.held = bool(self.press(*self.at(f.x, f.y)))

    def _pinched(self):
        a, b = list(self.fingers.values())[:2]
        return math.hypot(a.x - b.x, a.y - b.y) or 1.0, (a.x + b.x) / 2, (a.y + b.y) / 2

    def move(self, f):
        if f.id not in self.fingers or self.scale is None:
            return
        x, y = self.last[f.id]
        self.last[f.id] = (f.x, f.y)
        if len(self.fingers) == 2 and self.pinch is not None:
            d0, x0, y0 = self.pinch
            d, x1, y1 = self.pinch = self._pinched()
            self.centre[0] -= (x1 - x0) / self.scale
            self.centre[1] -= (y1 - y0) / self.scale
            self.zoom(d / d0, x1, y1)
        elif self.held:
            self.drag(*self.at(f.x, f.y))
        elif len(self.fingers) == 1:
            self.centre[0] -= (f.x - x) / self.scale
            self.centre[1] -= (f.y - y) / self.scale

    def up(self, f):
        if self.fingers.pop(f.id, None) is None or self.scale is None:
            return
        self.last.pop(f.id, None)
        if self.pinch is not None:
            if not self.fingers:
                self.pinch = None
            return
        tap = math.hypot(f.dx, f.dy) < 10 * self.ed.pad.scale and f.duration < 0.6
        if f.cancelled:
            if self.held:
                self.cancel()
        else:
            self.release(*self.at(f.x, f.y), tap)
        self.held = False
