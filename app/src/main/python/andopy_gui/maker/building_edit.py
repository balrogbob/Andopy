"""Buildings of a game's own: the Game Maker's Buildings tab, and the bench they're made on, with the same tools as a
player's own home (andopy_gui.homes). Each is a program in the game's models folder, models/cottage.py, whose build()
returns a procibattle.joinery.Building: change it by hand, or on the bench. In a level it's an entity of the kind
"building": part of the level (maker.world.with_buildings), with its floors, its stairs and its doors.

    b = Buildings(editor)
    b.tab()                                   # in the editor's panel
    b.new(), b.edit(name), b.copy(name), b.rename(name, to), b.delete(name), b.place(name), b.from_home(name)
    b.bench                                   # the Bench, while one's being made: it has the view
"""
import math
import os
import shutil

import numpy as np

from andopy_gui import imgui, procgen, scene
from andopy_gui.homes import brought, builder, ghosts, panel, site
from andopy_gui.homes import shelf as shelves
from andopy_gui.maker import hifi_view, planet_view
from procibattle import joinery

LAND = 24.0                                              # metres from the middle to the edge of what it's built on
SUN = (0.42, 0.72, 0.55)
SKY = (0.36, 0.45, 0.56)


class Buildings:
    """See the module's doc."""

    def __init__(self, editor):
        self.ed, self.bench, self.sel, self.said, self._homes, self._name = editor, None, None, "", None, ""
        self.bringer = brought.Bringer([], self.new)

    # ------------------------------------------------------------------ which there are
    @staticmethod
    def all():
        """{name: its asset} of the game's buildings."""
        from procibattle import registry
        return {a.id.split("/", 1)[1]: a for a in registry._ASSETS.values()
                if getattr(getattr(a, "made", None), "building", None) is not None}

    def path(self, name):
        """Its file: named as it is, unless somebody's written it otherwise."""
        a = self.all().get(name)
        return a.path if a is not None else self.ed.project.path("models", name + ".py")

    @staticmethod
    def _word(name):
        """A name as a file and a model have it."""
        return shelves._file(name).replace("-", "_")[:32].strip("_")

    def _free(self, name):
        n, to = 2, name
        while os.path.exists(self.path(to)) or to in self.all():
            to, n = f"{name[:28]}_{n}", n + 1
        return to

    def keep(self, name, b):
        """Writes one, and has it among the game's models. A program that was written by hand is kept beside it."""
        from procibattle import made
        path = self.path(name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        there = self.all().get(name)
        if there is not None and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                text = f.read()
            if text != there.made.building.text():
                shutil.copyfile(path, path + ".old")
                self.said = f"What was in {name}.py is in {name}.py.old"
        with open(path + ".new", "w", encoding="utf-8") as f:
            f.write(b.text())
        os.replace(path + ".new", path)
        made.register(path)
        self._fresh()
        self.sel = name

    def _fresh(self):
        from andopy_gui.maker import runtime
        self.ed.models = runtime.Models()
        self.ed.edited()

    def new(self, b=None):
        name = self._free(self._word(b.name) if b is not None else "house")
        word = name.replace("_", " ")
        b = b.copy(word) if b is not None else joinery.Building(word, shelves.COLOURS)
        self.keep(name, b)
        return name

    def copy(self, name):
        return self.new(self.all()[name].made.building)

    def from_home(self, name):
        """One of the houses you've built on your own street."""
        try:
            return self.new(shelves.Shelf().open(name))
        except Exception as e:  # noqa: BLE001  (it's a program of the player's own: anything may be the matter)
            self.said = f"{name}: {e}"

    def placed(self, name):
        """[(level, entity)]: wherever it stands."""
        return [(lv, e) for lv in self.ed.project.levels for e in lv["entities"]
                if (e.get("model") or {}).get("asset") == "mine/" + name]

    def rename(self, name, to):
        """Whether it could be. What's of it in the levels goes by the new name."""
        from procibattle import registry
        to = self._word(to)
        if to == name:
            return True
        if os.path.exists(self.path(to)) or to in self.all():
            self.said = f"There's one called {to} already"
            return False
        b, path = self.all()[name].made.building, self.path(name)
        with open(path, encoding="utf-8") as f:
            if f.read() != b.text():                     # (it stays as it's been written)
                self.said = f"{os.path.basename(path)} is written by hand: change its name in there"
                return False
        self.keep(to, b.copy(to.replace("_", " ")))
        os.remove(path)
        registry._ASSETS.pop("mine/" + name, None)
        for _, e in self.placed(name):
            e["model"]["asset"] = "mine/" + to
        self.sel = to
        self._fresh()
        return True

    def delete(self, name):
        """From the levels too. Its file goes to models/.bin."""
        from procibattle import registry
        away = self.ed.project.path("models", ".bin")
        os.makedirs(away, exist_ok=True)
        n = 1
        while os.path.exists(to := os.path.join(away, f"{n}-{name}.py")):
            n += 1
        os.replace(self.path(name), to)
        registry._ASSETS.pop("mine/" + name, None)
        gone = self.placed(name)
        for lv, e in gone:
            lv["entities"].remove(e)
        self.ed.sel = self.sel = None
        self.said = f"{name} is in models/.bin now"
        self._fresh()

    def place(self, name):
        """In the level that's shown, where the view's looking."""
        ed = self.ed
        lv, at = ed.built.get(ed.k), [float(v) for v in ed.target]
        if ed.spec["generator"]["asset"].startswith("voxel/"):
            self.said = "A block world has no room for one: build it of blocks"
            return None
        y = lv.ground(at[0], at[2], at[1]) if lv is not None else None
        e = ed.project.add_entity(ed.spec, "building", [round(at[0], 2), round(at[1] if y is None else y, 2),
                                                        round(at[2], 2)])
        e["name"], e["model"] = name.replace("_", " ").capitalize(), {"asset": "mine/" + name, "variant": None,
                                                                      "seed": 0}
        ed.sel = len(ed.spec["entities"]) - 1
        ed.edited()
        ed.say(f"{e['name']} is in the level: drag it to where it's to stand.")
        return e

    def edit(self, name):
        a = self.all()[name]

        def done(b):
            self.bench = None
            if b is not None:
                self.keep(name, b)
                self.ed.say(f"{b.name.capitalize()} is as you've made it, wherever it stands.")
        b = a.made.building
        self.bench = Bench(self.ed.view, self.ed.ui, self.ed.keys, self.ed.pad,
                           b.copy(), done)
        return self.bench

    # ------------------------------------------------------------------ the tab
    def tab(self):
        ed, s = self.ed, self.ed.pad.scale
        imgui.text_wrapped("Houses, halls and towers of your own, to stand in the game's levels. Each is a program in "
                           "the game's models folder.")
        there = self.all()
        names = sorted(there)
        if imgui.begin_list_box("##buildings", (-1, 6 * imgui.get_text_line_height_with_spacing())):
            for n in names:
                b, much = there[n].made.building, len(self.placed(n))
                if imgui.selectable(f"{n}  ({len(b.steps)} steps{f', in {much} places' if much > 1 else ''})##b{n}",
                                    n == self.sel):
                    self.sel = self._name = n
            imgui.end_list_box()
        if imgui.button("New building"):
            self.edit(self.new())
            return
        ed.mark("new building")
        imgui.same_line()
        if imgui.button("From your home..."):
            self._homes = shelves.Shelf().names
            self.said = "" if self._homes else "You haven't built a house on your street yet"
        for n in self._homes or ():
            if imgui.button(f"{n.capitalize()}##home"):
                self.from_home(n)
                self._homes = None
        if imgui.collapsing_header("From another program"):
            self.bringer.folders = [q for q in (ed.project.folder and ed.project.path("models"), shelves.folder()) if q]
            self.bringer.draw(imgui.get_font_size(), imgui.get_content_region_avail()[0])
        if self.sel in there:
            n = self.sel
            if imgui.button("Edit##b"):
                self.edit(n)
                return
            imgui.same_line()
            if imgui.button("Put it in this level"):
                self.place(n)
            if imgui.button("Copy##b"):
                self.copy(n)
            imgui.same_line()
            if imgui.button("Delete##b"):
                self.delete(n)
                return
            if self._name is None or not imgui.is_any_item_active() and self._word(self._name) != n:
                self._name = n
            imgui.set_next_item_width(170 * s)
            _, self._name = imgui.input_text("Name##b", self._name)
            if imgui.is_item_deactivated_after_edit() and self._name.strip():
                self.rename(n, self._name)
            b = there.get(self.sel) and there[self.sel].made.building
            if b is not None and b.steps:
                lo, hi = b.bounds
                imgui.text_disabled(f"{hi[0] - lo[0]:.1f} by {hi[2] - lo[2]:.1f} m, {hi[1]:.1f} m high")
        if self.said:
            imgui.text_wrapped(self.said)


class Bench:
    """One building being made, with the view to itself. frame(f) is False once it's done; done(building), or done(None)
    if it's to be as it was."""

    def __init__(self, view, ui, keys, pad, building, done):
        self.view, self.ui, self.keys, self.pad, self.b, self.done = view, ui, keys, pad, building, done
        self.builder = builder.Builder(building, self.sound)
        self.panel = panel.Panel(self.builder)
        self.site = site.Site(building, sound=self.sound)
        self.ghosts = ghosts.Ghosts(self.builder, (-LAND, -LAND, LAND, LAND))
        self.cam = scene.Camera(near=0.05, far=400.0, fov=55.0)
        self.yaw, self.pitch, self.dist = 32.0, 26.0, 13.0
        self.target = np.array((0.0, 1.2, 0.0))
        if building.steps:
            lo, hi = (np.array(v, float) for v in building.bounds)
            self.target, self.dist = (lo + hi) / 2, max(6.0, float(np.linalg.norm(hi - lo)) * 1.35)
        self.time, self.running, self.look, self.land, self.frame_ = 0.0, True, None, None, None
        self.fingers, self.pinch, self._mouse = {}, None, None
        self._first = building.steps, dict(building.colours)
        self.region = pad.region(lambda x, y, w, h: self.frame_ is not None and x < self._beside(self.frame_)[0],
                                 name="bench", on_down=self._down, on_move=self._move, on_up=self._up)
        pad.bring_forward(self.region)

    def sound(self, name, volume=0.5, pitch=1.0, at=None):
        try:
            procgen.play(name, volume, pitch)
        except Exception:  # noqa: BLE001  a missing sound is no reason to stop
            pass

    # ------------------------------------------------------------------ where it's seen from
    def middle(self):
        """What the picture's middle is on: a little to the right of the target, for the tools are over that side."""
        f, h = self.frame_, math.radians(self.yaw)
        if f is None:
            return self.target
        aside = (f.width - self._beside(f)[0]) / f.height * math.tan(math.radians(self.cam.fov) / 2) * self.dist
        return self.target + aside * np.array((math.cos(h), 0.0, -math.sin(h)))

    def eye(self):
        h, p = math.radians(self.yaw), math.radians(self.pitch)
        e = self.middle() + self.dist * np.array((math.sin(h) * math.cos(p), math.sin(p), math.cos(h) * math.cos(p)))
        e[1] = max(0.15, e[1])
        return e

    def ray(self, x, y):
        f, eye = self.frame_, self.eye()
        z = self.middle() - eye
        z /= np.linalg.norm(z)
        t = math.tan(math.radians(self.cam.fov) / 2)
        right = np.cross(z, (0.0, 1.0, 0.0))
        right /= np.linalg.norm(right)
        u, v = (2 * x / f.width - 1) * t * f.width / f.height, (1 - 2 * y / f.height) * t
        way = z + right * u + np.cross(right, z) * v
        return eye, way / np.linalg.norm(way)

    def _turn(self, dx, dy):
        self.yaw -= dx / self.pad.scale * 0.35
        self.pitch = max(-20.0, min(89.0, self.pitch + dy / self.pad.scale * 0.3))

    def _pan(self, dx, dy):
        h, k = math.radians(self.yaw), self.dist / max(200.0, self.frame_.height)
        right, ahead = np.array((math.cos(h), 0.0, -math.sin(h))), np.array((-math.sin(h), 0.0, -math.cos(h)))
        self.target = np.clip(self.target - right * dx * k + ahead * dy * k, (-LAND, 0.0, -LAND), (LAND, 40.0, LAND))

    def _zoom(self, by):
        self.dist = max(1.2, min(70.0, self.dist * by))

    # ------------------------------------------------------------------ a finger, or the left button: the tool
    def _down(self, f):
        self.fingers[f.id] = f
        if len(self.fingers) == 1:
            self.builder.aim(*self.ray(f.x, f.y))
            self.builder.press()
        else:
            self.builder.drop()
            a, b = list(self.fingers.values())[:2]
            self.pinch = math.hypot(a.x - b.x, a.y - b.y) or 1.0, (a.x + b.x) / 2, (a.y + b.y) / 2

    def _move(self, f):
        if len(self.fingers) >= 2 and self.pinch:        # two of them look about
            a, b = list(self.fingers.values())[:2]
            far, x, y = math.hypot(a.x - b.x, a.y - b.y) or 1.0, (a.x + b.x) / 2, (a.y + b.y) / 2
            self._zoom(self.pinch[0] / far)
            self._turn(x - self.pinch[1], y - self.pinch[2])
            self.pinch = far, x, y
        elif self.builder.busy:
            self.builder.aim(*self.ray(f.x, f.y))
            self.builder.drag()

    def _up(self, f):
        self.fingers.pop(f.id, None)
        if self.pinch is None:
            self.builder.let_go() if not f.cancelled else self.builder.drop()
        elif not self.fingers:
            self.pinch = None

    def _by_keys(self, f, dt):
        k, b, io = self.keys, self.builder, imgui.get_io()
        over = k.mouse and k.pointer[0] < self._beside(f)[0] and not io.want_capture_mouse
        if k.mouse:
            was, self._mouse = self._mouse, k.pointer if k.down(2, 3) else None
            if was is not None and self._mouse is not None:
                d = self._mouse[0] - was[0], self._mouse[1] - was[1]
                (self._pan if k.down(2) or k.down("shift_l", "shift_r", "shift") else self._turn)(*d)
            if not self.fingers:
                if over:
                    b.aim(*self.ray(*k.pointer))
                else:
                    b.spot = None
            if k.wheel and over:
                self._zoom(0.88 ** k.wheel)
        if io.want_text_input:
            return
        if k.down("control_l", "control_r"):
            if k.tap("y") or k.tap("z") and k.down("shift_l", "shift_r"):
                b.redo()
            elif k.tap("z"):
                b.undo()
            return
        for keys, do in ((("r", ), b.turn), (("z", ), b.undo), (("y", ), b.redo), (("delete", ), b.remove)):
            if k.tap(*keys):
                do()
        go = 600 * dt * self.pad.scale
        dx, dy = k.axis(("d", "right"), ("a", "left")) * go, k.axis(("s", "down"), ("w", "up")) * go
        if dx or dy:
            self._pan(dx, dy)
        up = k.axis(("q", "page_down"), ("e", "page_up"))
        self.target[1] = max(0.0, min(40.0, self.target[1] + up * self.dist * 0.5 * dt))

    # ------------------------------------------------------------------ a frame
    def _beside(self, f):
        em = max(14.0, min(f.height / 38, f.width / 62))
        wide = min(em * 23, f.width * 0.45)
        return f.width - wide - em * 0.6, em * 0.6, wide, min(f.height - 1.2 * em, em * 42), em

    def frame(self, f):
        self.frame_, dt = f, min(f.dt, 0.05)
        self.time += dt
        self._by_keys(f, dt)
        self.site.update()
        self.site.step(dt)
        self._draw(f)
        self.ui.new_frame(f)
        *at, em = self._beside(f)
        out = self.panel.window(at, em, "Done", self.b.name.capitalize())
        imgui.set_next_window_pos((10, 10), imgui.Cond_.always)
        imgui.begin("##bench", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings)
        back = imgui.button("Leave it as it was")
        imgui.text_disabled("Right button: look about.  Wheel: nearer.  W A S D, Q and E: along" if self.keys.mouse else
                            "Two fingers: look about, and nearer")
        imgui.end()
        self.ui.render()
        self.keys.end_frame()
        if out or back:
            self.close()
            self.done(self.b if out and self._first != (self.b.steps, dict(self.b.colours)) else None)
        return self.running

    def _draw(self, f):
        if self.look is None:
            self.look = hifi_view.View()
            q = joinery.Building("land", {"land": ("concrete", (0.40, 0.44, 0.38)),
                                          "line": ("paint", (0.30, 0.34, 0.29))})
            q.box((0, -0.12, 0), (2 * LAND, 0.1, 2 * LAND), "land")
            for i in range(int(-LAND), int(LAND) + 1, 2):
                q.box((i, -0.02, 0), (0.03, 0.012, 2 * LAND), "line")
                q.box((0, -0.02, i), (2 * LAND, 0.012, 0.03), "line")
            self.land = hifi_view.Thing(q.solid().arrays())
        eye, c, v = self.eye(), self.cam, self.look
        c.position, c.target = np.zeros(3, np.float32), (self.middle() - eye).astype(np.float32)
        back = np.eye(4)
        back[:3, 3] = -eye
        look = planet_view.Look(c, f, tuple(eye), sun=SUN, time=self.time)
        scene.clear((*SKY, 1.0))
        v.begin(look, sky=(0.42, 0.47, 0.55), ground=(0.20, 0.20, 0.17))
        lamps = self.site.lamps(eye)
        v.lamps(lamps)
        rows = self.site.rows(back)
        middle = self.target - eye
        v.shadows(rows, tuple(middle), 26.0)
        v.draw([(self.land, back)] + rows, 0.05, 400.0)
        self.ghosts.draw(v, back)

    def close(self):
        self.running = False
        self.pad.remove(self.region)
        self.site.clear()
        self.ghosts.delete()
        if self.land is not None:
            self.land.delete()
            self.land = None


__all__ = ["Bench", "Buildings"]
