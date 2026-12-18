"""The editor's space side (mode "space"): the Game tab's space fields (credits, pirates, goal...), the Galaxy
tab (the galaxy's seed, shape and size, the start, and what the chosen system holds; with trade on, its
markets, and the worlds and belt outposts to hand-set), and the view on the right: the galaxy's map (tap
a system to choose it) or the chosen system from above (the star, worlds, stations, gates, asteroids and
pirates). Play here starts in the chosen system.
"""

import math

from andopy_gui import imgui
from andopy_gui.maker import space as sp

GOAL_NAMES = ["Destroy the pirate flagship", "Earn credits", "None (free play)"]
SHAPE_NAMES = ["Spiral", "Barred spiral", "Elliptical", "Ring", "Irregular", "Cluster"]


def _combo(label, value, options, names=None):
    names = names or [str(o) for o in options]
    i = options.index(value) if value in options else 0
    changed, j = imgui.combo(label, i, names)
    return changed, options[j]


def _col(r, g, b, a=1.0):
    return imgui.color_u32(r, g, b, a)


class Designer:
    """The editor's space side (see the module doc)."""

    def __init__(self, editor):
        self.ed = editor
        self.st = sp.settings(editor.project)
        self.sel = int(self.st.get("start", 0))
        self.view = "galaxy"                 # or "system"
        self.fingers = {}
        self.error = ""

    # ---- what's shown
    def galaxy(self):
        return sp.galaxy(self.st)

    def plan(self):
        n = int(self.st["galaxy"]["systems"])
        self.sel = min(max(0, self.sel), n - 1)
        return sp.system(self.st, self.sel)

    def area(self, f):
        x0 = self.ed.panel_w
        return x0, 0.0, f.width - x0, f.height

    def _galaxy_points(self, f):
        g = self.galaxy()
        x0, y0, w, h = self.area(f)
        pts = [(s["pos"][0], s["pos"][2]) for s in g.systems]
        lo = (min(p[0] for p in pts), min(p[1] for p in pts))
        hi = (max(p[0] for p in pts), max(p[1] for p in pts))
        span = max(1e-3, hi[0] - lo[0], hi[1] - lo[1])
        size = min(w, h) - 80
        ox, oy = x0 + (w - size) / 2, y0 + (h - size) / 2
        return [(ox + (p[0] - lo[0]) / span * size, oy + (p[1] - lo[1]) / span * size) for p in pts]

    def draw(self, f):
        try:
            if self.view == "galaxy":
                self._draw_galaxy(f)
            else:
                self._draw_system(f)
            self.error = ""
        except Exception as e:  # noqa: BLE001  settings half typed: say so, don't stop the editor
            self.error = str(e)

    def _draw_galaxy(self, f):
        g = self.galaxy()
        dl = imgui.get_background_draw_list()
        pts = self._galaxy_points(f)
        jumps = sp.jumps(self.st)
        boss = sp.flagship_system(self.st) if self.st.get("goal") == "flagship" else None
        for a, b in g.lanes:
            dl.add_line(pts[a], pts[b], _col(0.35, 0.45, 0.65, 0.7), 1.5)
        start = int(self.st.get("start", 0))
        for k, s in enumerate(g.systems):
            x, y = pts[k]
            danger = min(1.0, (jumps[k] or 0) / 5.0)
            dl.add_circle_filled((x, y), 5, _col(0.6 + 0.4 * danger, 0.85 - 0.5 * danger, 0.6 - 0.4 * danger))
            if k == start:
                dl.add_circle((x, y), 10, _col(0.3, 1.0, 0.4), 0, 2)
            if k == boss:
                dl.add_circle((x, y), 14, _col(1.0, 0.3, 0.3), 0, 2)
            if k == self.sel:
                dl.add_circle((x, y), 18, _col(1, 1, 1), 0, 2)
            dl.add_text((x + 8, y - 8), _col(0.9, 0.9, 0.95), s["name"])

    def _draw_system(self, f):
        plan = self.plan()
        dl = imgui.get_background_draw_list()
        x0, y0, w, h = self.area(f)
        cx, cy = x0 + w / 2, y0 + h / 2
        reach = max([math.hypot(g["pos"][0], g["pos"][2]) for g in plan["gates"]] + [2000.0]) * 1.1
        k = (min(w, h) / 2 - 30) / reach

        def at(p):
            return cx + p[0] * k, cy + p[2] * k
        for belt in plan["belts"]:
            dl.add_circle((cx, cy), belt["radius"] * k, _col(0.55, 0.5, 0.45, 0.5), 0, max(1.0, belt["width"] * k))
        c = [v / 255 for v in plan["star"]["colour"]]
        dl.add_circle_filled((cx, cy), max(5.0, plan["star"]["size"] * k), _col(*c))
        for b in plan["bodies"]:
            x, y = at(b["pos"])
            dl.add_circle_filled((x, y), max(2.0, b["size"] * k * 2), _col(0.5, 0.6, 0.7, 0.9))
            if b.get("dock"):
                dl.add_circle((x, y), max(2.0, b["size"] * k * 2) + 3, _col(1.0, 0.85, 0.3), 0, 2)
                dl.add_text((x + 7, y - 6), _col(1.0, 0.9, 0.5), f"{b['name']} ({b['economy']})")
            elif b["kind"] == "planet":
                dl.add_text((x + 5, y - 6), _col(0.6, 0.65, 0.7), b["name"])
        for r in plan["rocks"]:
            dl.add_circle_filled(at(r["pos"]), 1.5, _col(0.65, 0.6, 0.5))
        for s in plan["stations"]:
            x, y = at(s["pos"])
            dl.add_rect_filled((x - 5, y - 5), (x + 5, y + 5), _col(0.3, 0.9, 1.0))
            dl.add_text((x + 8, y - 7), _col(0.5, 0.95, 1.0), f"{s['name']} ({s.get('economy') or s['role']})")
        for g in plan["gates"]:
            x, y = at(g["pos"])
            dl.add_circle((x, y), 7, _col(0.4, 1.0, 0.5), 0, 2)
            dl.add_text((x + 9, y - 7), _col(0.5, 1.0, 0.6), f"to {g['to_name']}")
        for p in plan["pirates"]:
            x, y = at(p["pos"])
            dl.add_triangle_filled((x, y - 5), (x - 4, y + 4), (x + 4, y + 4),
                                   _col(1.0, 0.25, 0.2) if not p["boss"] else _col(1.0, 0.6, 0.1))
            if p["boss"]:
                dl.add_text((x + 7, y - 7), _col(1.0, 0.6, 0.3), p["name"])

    def overlay(self, f):
        imgui.set_next_window_pos((f.width - 10, 10), imgui.Cond_.always, (1.0, 0.0))
        imgui.set_next_window_bg_alpha(0.6)
        imgui.begin("##spacemap", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings)
        if imgui.radio_button("Galaxy", self.view == "galaxy"):
            self.view = "galaxy"
        imgui.same_line()
        if imgui.radio_button("System", self.view == "system"):
            self.view = "system"
        if self.view == "galaxy":
            imgui.text_disabled("Tap a system to choose it")
        else:
            imgui.text(self.galaxy().systems[self.sel]["name"])
        if self.error:
            imgui.text_colored((1, 0.5, 0.4, 1), self.error[:120])
        imgui.end()

    # ---- touch (the view)
    def down(self, f):
        self.fingers[f.id] = f

    def move(self, f):
        pass

    def up(self, f):
        self.fingers.pop(f.id, None)
        if f.cancelled or math.hypot(f.dx, f.dy) > 12 * self.ed.pad.scale or self.view != "galaxy":
            return
        self.tap(f.x, f.y)

    def tap(self, x, y):
        """Chooses the system nearest a tap on the galaxy map."""
        f = self.ed.frame_
        if f is None:
            return None
        pts = self._galaxy_points(f)
        k = min(range(len(pts)), key=lambda i: math.hypot(pts[i][0] - x, pts[i][1] - y))
        if math.hypot(pts[k][0] - x, pts[k][1] - y) < 40 * self.ed.pad.scale:
            self.sel = k
            return k
        return None

    def wheel(self, amount):
        pass

    def start_here(self):
        return self.sel

    # ---- the panel
    def game_fields(self):
        from procibattle import fleet
        st = self.st
        imgui.separator_text("Space")
        _, st["credits"] = imgui.input_int("Credits", int(st.get("credits", 400)))
        _, st["pirates"] = imgui.slider_float("Pirates", float(st.get("pirates", 1.0)), 0.0, 3.0, "x%.1f")
        _, st["danger"] = imgui.slider_int("Danger", int(st.get("danger", 1)), 1, 5)
        if imgui.is_item_hovered():
            imgui.set_tooltip("How tough pirates are near the start; a step tougher every two jumps out")
        _, st["style"] = _combo("Pirate ships", st.get("style", "augmented"), list(fleet.STYLES))
        _, st["ore_price"] = imgui.input_int("Ore price", int(st.get("ore_price", 40)))
        _, st["goal"] = _combo("Goal", st.get("goal", "flagship"), list(sp.GOALS), GOAL_NAMES)
        if st["goal"] == "credits":
            _, st["goal_credits"] = imgui.input_int("Credits to win", int(st.get("goal_credits", 20000)))
        tr = st["trade"]
        _, tr["on"] = imgui.checkbox("Trade", bool(tr.get("on")))
        if imgui.is_item_hovered():
            imgui.set_tooltip("Markets and mission boards on inhabited worlds, stations and belt outposts; "
                              "NPC traders and police; crime and piracy (maker.space_trade)")
        if tr["on"]:
            _, tr["traders"] = imgui.slider_float("Traders", float(tr.get("traders", 1.0)), 0.0, 3.0, "x%.1f")
            _, tr["police"] = imgui.slider_float("Police", float(tr.get("police", 1.0)), 0.0, 3.0, "x%.1f")
            imgui.text_disabled("Each system's worlds and outposts: the Galaxy tab.")
        _, st["intro"] = imgui.input_text("First words", st.get("intro", ""))
        _, st["won_text"] = imgui.input_text("Won text", st.get("won_text", ""))
        imgui.text_disabled("The player's ship and what refits allow are in the Ships tab.")

    def galaxy_tab(self):
        st, g = self.st, self.st["galaxy"]
        _, g["seed"] = imgui.input_int("Seed", int(g.get("seed", 1)))
        _, g["shape"] = _combo("Shape", g.get("shape", "cluster"), list(sp.SHAPES), SHAPE_NAMES)
        _, g["systems"] = imgui.slider_int("Systems", int(g.get("systems", 8)), 2, 40)
        n = int(g["systems"])
        st["start"] = min(int(st.get("start", 0)), n - 1)
        try:
            gal = self.galaxy()
        except Exception as e:  # noqa: BLE001
            imgui.text_colored((1, 0.5, 0.4, 1), str(e)[:200])
            return
        names = [s["name"] for s in gal.systems]
        changed, start = _combo("Start in", names[st["start"]], names)
        if changed:
            st["start"] = names.index(start)
        imgui.separator_text("Systems")
        jumps = sp.jumps(st)
        rows = 6 * imgui.get_text_line_height_with_spacing()
        if imgui.begin_list_box("##systems", (-1, rows)):
            for k, name in enumerate(names):
                tag = " (start)" if k == st["start"] else ""
                hops = f"{jumps[k]} jump" + ("" if jumps[k] == 1 else "s")
                if imgui.selectable(f"{name}{tag}  {hops}##sys{k}", k == self.sel):
                    self.sel = k
            imgui.end_list_box()
        plan = self.plan()
        imgui.text(f"{plan['name']}: a {plan['star']['variant'].replace('_', ' ')} star, "
                   f"{sum(1 for b in plan['bodies'] if b['kind'] == 'planet')} planets, "
                   f"{len(plan['belts'])} belts")
        for s in plan["stations"]:
            imgui.bullet_text(f"{s['name']}: {sp.ROLE_NAMES.get(s['role'], s['role'])}")
        imgui.bullet_text("Gates to " + ", ".join(gt["to_name"] for gt in plan["gates"]))
        foes = plan["pirates"]
        if foes:
            kinds = {}
            for p in foes:
                kinds[p["class"]] = kinds.get(p["class"], 0) + 1
            imgui.bullet_text("Pirates: " + ", ".join(f"{n_} {c}" for c, n_ in kinds.items()) +
                              ("; the flagship" if any(p["boss"] for p in foes) else ""))
        if st["trade"].get("on"):
            self.trade_fields(plan)
        if imgui.button("Start here"):
            st["start"] = self.sel
        imgui.same_line()
        if imgui.button("Show it"):
            self.view = "system"

    def trade_fields(self, plan):
        """The chosen system's markets; its worlds and outposts generated, or set by hand."""
        tr = self.st["trade"]
        imgui.separator_text("Markets")
        for d in sp.docks(plan):
            imgui.bullet_text(f"{d['name']}: {d['economy']}" + (" (haven)" if d["haven"] else ""))
        hand = tr.setdefault("systems", [])
        while len(hand) <= self.sel:
            hand.append(None)
        mine = hand[self.sel]
        changed, on = imgui.checkbox("Set this system's worlds by hand", mine is not None)
        if changed:
            if on:       # start from what's generated
                hand[self.sel] = mine = {
                    "planets": [{"name": b["name"], "economy": b["economy"]} for b in plan["bodies"] if b.get("dock")],
                    "outposts": [{"name": o["name"], "economy": o["economy"], "haven": bool(o.get("haven"))}
                                 for o in plan["stations"] if o.get("role") == "outpost"]}
            else:
                hand[self.sel] = mine = None
            while hand and hand[-1] is None:
                hand.pop()
        if mine is None:
            return
        econ = list(sp.ECONOMIES)
        for what, label in (("planets", "Inhabited worlds"), ("outposts", "Belt outposts")):
            imgui.text(label)
            rows = mine.setdefault(what, [])
            for i, w in enumerate(list(rows)):
                imgui.push_id(f"{what}{i}")
                imgui.set_next_item_width(140 * self.ed.pad.scale)
                _, w["name"] = imgui.input_text("##name", w.get("name", ""))
                imgui.same_line()
                imgui.set_next_item_width(130 * self.ed.pad.scale)
                choices = econ if what == "outposts" else [e for e in econ if e != "haven"]
                _, w["economy"] = _combo("##econ", w.get("economy", choices[0]), choices)
                if what == "outposts":
                    w["haven"] = w["economy"] == "haven"
                imgui.same_line()
                if imgui.small_button("x"):
                    rows.pop(i)
                imgui.pop_id()
            if imgui.small_button(f"Add##{what}"):
                rows.append({"name": "", "economy": "mining" if what == "outposts" else "agricultural"})
            imgui.text_disabled("Planets are given out from the star outward." if what == "planets" else
                                "Outposts sit in the belts (one is made if there's none); havens are pirate "
                                "hideouts.")
