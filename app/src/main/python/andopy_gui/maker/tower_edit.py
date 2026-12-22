"""The editor's tower defence side (mode "tower"): the Game tab's fields, the Maps tab (each map's ground, size,
waves, gold, lives and what may be built on it) and, on the right, the chosen map from above. Pick a brush and
tap or drag over the map: Path draws the creeps' way cell by cell from the portal to the core (begin at the
path's end to carry it on, go back over it to shorten it), the others make a cell a pad, open ground or scenery.
Play here starts on the chosen map.
"""

import math

from andopy_gui import imgui
from andopy_gui.maker import project as proj
from andopy_gui.maker import tower

BRUSHES = ["look", "path", "pad", "open", "rocks", "trees", "water"]
BRUSH_NAMES = {"look": "Look", "path": "Path", "pad": "Pad", "open": "Open", "rocks": "Rocks", "trees": "Trees",
               "water": "Water"}
GROUND = {"meadow": (0.33, 0.47, 0.2), "desert": (0.72, 0.58, 0.36), "frost": (0.75, 0.82, 0.88),
          "volcano": (0.26, 0.23, 0.23)}
WAY = {"meadow": (0.6, 0.5, 0.33), "desert": (0.52, 0.38, 0.24), "frost": (0.45, 0.65, 0.8),
       "volcano": (0.5, 0.33, 0.25)}
MARK = {"rocks": (0.5, 0.5, 0.5), "trees": (0.12, 0.36, 0.14), "water": (0.2, 0.42, 0.75), "pad": (0.85, 0.85, 0.75)}


def _combo(label, value, options, names=None):
    names = names or [str(o).replace("_", " ") for o in options]
    changed, j = imgui.combo(label, options.index(value) if value in options else 0, names)
    return changed, options[j]


def _col(r, g, b, a=1.0):
    return imgui.color_u32(r, g, b, a)


class Designer:
    """The editor's tower defence side (see the module doc)."""

    def __init__(self, editor):
        self.ed = editor
        self.st = tower.settings(editor.project)
        self.sel, self.wave = 0, 0
        self.brush = "look"
        self.fingers, self.line, self.error = {}, None, ""     # line: the path being drawn

    @property
    def spec(self):
        self.st = tower.settings(self.ed.project)              # undo puts another dict's contents in
        self.sel = min(max(0, self.sel), len(self.st["maps"]) - 1)
        return self.st["maps"][self.sel]

    def plan(self):
        """The chosen map's layout, or None (error says why)."""
        try:
            p = tower.plan(self.spec)
            self.error = ""
            return p
        except (ValueError, TypeError, KeyError) as e:
            self.error = str(e)
            return None

    # ---- the view
    def _box(self, f, n):
        """(left, top, a cell's size) of the map on the screen."""
        x0 = self.ed.panel_w
        size = min(f.width - x0, f.height) - 70 * self.ed.pad.scale
        return x0 + (f.width - x0 - size) / 2, (f.height - size) / 2 + 14 * self.ed.pad.scale, size / n

    def cell_at(self, x, y):
        """The (column, row) under a pixel, or None."""
        f = self.ed.frame_
        n = max(5, int(round(float(self.spec["size"]) / 4)))
        if f is None:
            return None
        x0, y0, k = self._box(f, n)
        c, r = math.floor((x - x0) / k), math.floor((y - y0) / k)
        return (c, r) if 0 <= c < n and 0 <= r < n else None

    def draw(self, f):
        p, spec = self.plan(), self.spec
        if p is None:
            return
        dl, n = imgui.get_background_draw_list(), p["n"]
        x0, y0, k = self._box(f, n)
        ground, way = GROUND[spec["theme"]], WAY[spec["theme"]]
        cells = self.line if self.line is not None else p["cells"]
        on = set(cells)
        for r in range(n):
            for c in range(n):
                kind = p["kinds"][r][c]
                a, b = (x0 + c * k, y0 + r * k), (x0 + (c + 1) * k - 1, y0 + (r + 1) * k - 1)
                dl.add_rect_filled(a, b, _col(*(way if (c, r) in on else ground)))
                mid = (a[0] + k / 2, a[1] + k / 2)
                if (c, r) in on or kind not in MARK:
                    continue
                if kind == "pad":
                    dl.add_rect((a[0] + k * 0.14, a[1] + k * 0.14), (b[0] - k * 0.14, b[1] - k * 0.14),
                                _col(*MARK[kind]), 3.0, thickness=2.0)
                else:
                    dl.add_circle_filled(mid, k * (0.4 if kind == "water" else 0.3), _col(*MARK[kind]))
        pts = [(x0 + (c + 0.5) * k, y0 + (r + 0.5) * k) for c, r in cells]
        for a, b in zip(pts, pts[1:]):
            dl.add_line(a, b, _col(1, 1, 1, 0.75), 2.0)
        dl.add_circle_filled(pts[0], k * 0.3, _col(0.65, 0.3, 0.95))
        dl.add_circle_filled(pts[-1], k * 0.3, _col(0.3, 0.85, 1.0))
        dl.add_text((pts[0][0] - k * 0.3, pts[0][1] + k * 0.3), _col(1, 1, 1), "Portal")
        dl.add_text((pts[-1][0] - k * 0.3, pts[-1][1] + k * 0.3), _col(1, 1, 1), "Core")

    def overlay(self, f):
        imgui.set_next_window_pos((f.width - 10, 10), imgui.Cond_.always, (1.0, 0.0))
        imgui.set_next_window_bg_alpha(0.6)
        imgui.begin("##towermap", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings)
        for i, b in enumerate(BRUSHES):
            if i:
                imgui.same_line()
            if imgui.radio_button(BRUSH_NAMES[b], self.brush == b):
                self.brush = b
        if self.error:
            imgui.text_colored((1, 0.5, 0.4, 1), self.error[:120])
        imgui.end()

    # ---- touch (the view)
    def down(self, f):
        self.fingers[f.id] = f
        cell = self.cell_at(f.x, f.y)
        if cell is None or len(self.fingers) > 1:
            return
        if self.brush == "path":
            p = self.plan()
            old = [tuple(c) for c in p["cells"]] if p else []
            self.line = old if old and cell == old[-1] else [cell]
        elif self.brush != "look":
            self.paint(cell, self.brush)

    def move(self, f):
        cell = self.cell_at(f.x, f.y)
        if cell is None:
            return
        if self.line is not None:
            self.extend(cell)
        elif self.brush not in ("look", "path"):
            self.paint(cell, self.brush)

    def up(self, f):
        self.fingers.pop(f.id, None)
        line, self.line = self.line, None
        if line is None or f.cancelled:
            return
        if len(line) >= 3:
            self.spec["path"] = [list(c) for c in line]
        else:
            self.ed.say("A path needs at least 3 cells: drag from the portal to the core.")

    def extend(self, cell):
        """Carries the path being drawn on to a cell, a step at a time; going back over it shortens it."""
        while self.line[-1] != cell:
            c, r = self.line[-1]
            dc, dr = cell[0] - c, cell[1] - r
            step = (c + (dc > 0) - (dc < 0), r) if abs(dc) >= abs(dr) else (c, r + (dr > 0) - (dr < 0))
            if len(self.line) > 1 and step == self.line[-2]:
                self.line.pop()
            elif step in self.line:
                return
            else:
                self.line.append(step)

    def paint(self, cell, kind):
        """Makes a cell off the path a kind of ground."""
        p = self.plan()
        if p is not None and p["kinds"][cell[1]][cell[0]] not in ("path", kind):
            self.spec["ground"][f"{cell[0]},{cell[1]}"] = kind

    def wheel(self, amount):
        pass

    def start_here(self):
        return self.sel

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Tower defence")
        _, st["unlock"] = imgui.checkbox("Each map opens the next", bool(st.get("unlock", True)))
        self._towers(st, "What may be built")
        _, st["intro"] = imgui.input_text("First words", st.get("intro", ""))
        _, st["won_text"] = imgui.input_text("Won text", st.get("won_text", ""))
        imgui.text_disabled("The maps and their waves are in the Maps tab.")

    def _towers(self, where, label):
        """Ticks for the towers allowed (none listed: all of them)."""
        if not imgui.tree_node(f"{label}###towers"):
            return
        every = tower.buildable()
        have = where.get("towers") or list(every)
        for i, kind in enumerate(every):
            if i % 2:
                imgui.same_line(150 * self.ed.pad.scale)
            changed, on = imgui.checkbox(tower.NAMES[kind], kind in have)
            if changed:
                have = [k for k in every if (k in have if k != kind else on)]
                where["towers"] = [] if len(have) == len(every) or not have else have
        imgui.tree_pop()

    def maps_tab(self):
        spec, st = self.spec, self.st
        maps = st["maps"]
        if imgui.begin_list_box("##maps", (-1, min(6, len(maps) + 1) * imgui.get_text_line_height_with_spacing())):
            for i, m in enumerate(maps):
                if imgui.selectable(f"{i + 1}. {m['name']}##m{i}", i == self.sel):
                    self.sel, self.wave = i, 0
            imgui.end_list_box()
        if imgui.button("Add"):
            proj.new_tower_map(st)
            self.sel = len(maps) - 1
        imgui.same_line()
        if imgui.button("Copy"):
            import copy
            extra = copy.deepcopy(spec)
            names = {m["name"] for m in maps}
            extra["name"] = next(f"{spec['name']} {i}" for i in range(2, 99) if f"{spec['name']} {i}" not in names)
            maps.insert(self.sel + 1, extra)
            self.sel += 1
        imgui.same_line()
        if imgui.button("Up") and self.sel > 0:
            maps[self.sel - 1], maps[self.sel] = maps[self.sel], maps[self.sel - 1]
            self.sel -= 1
        imgui.same_line()
        if imgui.button("Remove") and len(maps) > 1:
            maps.pop(self.sel)
        spec = self.spec
        imgui.separator_text("The map")
        _, spec["name"] = imgui.input_text("Name", spec["name"])
        _, spec["theme"] = _combo("Ground", spec["theme"], list(proj.TOWER_THEMES))
        changed, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
        _, cells = imgui.slider_int("Cells a side", int(round(float(spec["size"]) / 4)), 5, 24)
        spec["size"] = cells * 4
        if spec.get("path") is not None or spec["ground"]:
            if imgui.button("Forget what was drawn"):
                spec["path"], spec["ground"] = None, {}
        else:
            imgui.text_disabled("Made from the seed: draw over it to change it.")
        _, spec["gold"] = imgui.input_int("Gold (0: by the map)", max(0, int(spec["gold"])))
        _, spec["lives"] = imgui.input_int("Lives", max(1, int(spec["lives"])))
        _, spec["toughness"] = imgui.slider_float("Toughness", float(spec["toughness"]), 0.3, 4.0, "x%.2f")
        self._towers(spec, "What may be built here")
        _, spec["sky"] = _combo("Sky", spec["sky"], list(proj.SKIES))
        _, spec["weather"] = _combo("Weather", spec["weather"], list(proj.WEATHERS))
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])
        self._waves(spec)

    def _waves(self, spec):
        imgui.separator_text("Waves")
        hand = spec["wave_list"] is not None
        changed, on = imgui.checkbox("Set the waves by hand", hand)
        if changed:
            import copy
            try:
                spec["wave_list"] = copy.deepcopy(tower.waves(spec)) if on else None
            except (ValueError, KeyError) as e:
                self.ed.say(f"Mend the map first: {e}")
        if spec["wave_list"] is None:
            _, spec["waves"] = imgui.slider_int("How many", int(spec["waves"]), 1, 40)
            if self.plan() is not None:
                for i, w in enumerate(tower.waves(spec)):
                    imgui.text_disabled(f"{i + 1}: " + ", ".join(f"{n} {k}" for k, n in w["creeps"].items()))
            return
        rows = spec["wave_list"]
        for i, w in enumerate(list(rows)):
            what = ", ".join(f"{n} {k}" for k, n in w["creeps"].items())
            if not imgui.tree_node(f"{i + 1}: {what}###wave{i}"):
                continue
            for kind in tower.creeps():
                imgui.set_next_item_width(110 * self.ed.pad.scale)
                _, n = imgui.input_int(tower.CREEP_NAMES[kind], int(w["creeps"].get(kind, 0)))
                if n > 0:
                    w["creeps"][kind] = min(n, 200)
                elif len(w["creeps"]) > 1:
                    w["creeps"].pop(kind, None)
            _, w["interval"] = imgui.slider_float("Seconds apart", float(w.get("interval", 1.0)), 0.2, 4.0, "%.2f")
            _, w["hp_scale"] = imgui.slider_float("Tougher by", float(w.get("hp_scale", 1.0)), 0.2, 8.0, "x%.2f")
            if len(rows) > 1 and imgui.button("Remove this wave"):
                rows.pop(i)
            imgui.tree_pop()
        if imgui.button("Add a wave"):
            last = rows[-1]
            rows.append({"creeps": dict(last["creeps"]), "interval": last.get("interval", 1.0),
                         "hp_scale": round(float(last.get("hp_scale", 1.0)) + 0.15, 2)})
