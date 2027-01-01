"""The game maker's editor: a project's game, levels, entities and scripts in panels beside a 3D view of the
level, with Play to try it there and then.

    from andopy_gui import maker
    maker.edit("games/crawler", preset="crypt")     # PC: andopy maker games/crawler --preset crypt

The panel (left) has five tabs:
    Game      title, play mode, the player (health, speed, attack, model), the army (commander mode),
              Save, Play, Export (a standalone game, or the levels for glTF, Godot, Unity or the web)
    Level     the levels in order; the selected one's generator (any level asset, its variant, seed and
              parameters), encounters (foes and loot placed for you), environment and goal
    Things    the level's entities: add, duplicate, delete; the selected one's name, model, place,
              heading, size, anchor, script and properties
    Ships     the game's ship designs (maker/ships.py): new, copy, delete, rename; Edit opens one in the ship
              designer (andopy_gui.shipyard); which one the player starts in, and what refits allow (the era,
              the best tier, the parts the player starts with)
    Scripts   the project's Python files, edited in place (classes there give entities behaviour)

The view: drag to turn around, two fingers (or shift-drag) to move, pinch (or the mouse wheel) to zoom;
tap a thing to select it, drag a selected thing to move it over the floor. Keys: WASD move, Q/E turn.
A level is rebuilt by itself a moment after its generator or encounters change.

"Make your first game" on the first screen starts an empty game with a guide beside it (maker/guide.py), and "Show me
how" on the Game tab starts one on any game.

A 2D RPG (mode "rpg2d", maker/rpg2d.py) has its own tabs: Game (the party, gold, bag, goal), World (the
generated world's seed, land, towns, dungeons and floors, and its maps) and Places (people, chests, signs
and fights placed on a map by hand), beside the chosen map drawn as the game draws it: tap "+ person" and
then the map to place one, tap one to pick it, drag it to move it; drag the map to pan, pinch to zoom.
Play here starts on the map shown.

A game in stages has the tabs Game, one for its stages, and Scripts, beside the chosen stage: a tower defence map
from above, whose path and ground are drawn with brushes (mode "tower", maker/tower_edit.py); a race track from
above, whose corners can be dragged (mode "racing", maker/racing_edit.py); a platformer's level from the side,
painted tile by tile (mode "platformer", maker/platformer_edit.py); a card or board game's table, its board
painted, its track laid out or its cards made (mode "table", maker/table_edit.py); or a titan's ground, or a plane's or
boat's islands and course, from above to move things about on (modes "titan" and "voyage", maker/titan_edit.py and
maker/voyage_edit.py); a battlefield to paint and put people on (mode "tactics", maker/tactics_edit.py); a farm's
fields along its lane (mode "farm", maker/farm_edit.py);
a sea's wrecks and bases (mode "dive", maker/dive_edit.py); a pond's or a river's weeds, holes and places to fish from
(mode "fishing", maker/fishing_edit.py);
a railway's stations and works (mode "railway", maker/railway_edit.py); or a building at night, its rooms and the rounds
in it (mode "stealth", maker/stealth_edit.py); or a battlefield of cliffs, roads, ore and armies (mode "strategy",
maker/strategy_edit.py); or a galaxy, its systems, worlds and gates (mode "cosmos", maker/cosmos_edit.py); or a cliff,
its holds and ledges (mode "climb", maker/climb_edit.py); or a level of the backrooms from above (mode "backrooms",
maker/backrooms_edit.py).
"""

import copy
import importlib
import json
import math
import os
import random
import re
import time
import traceback

import numpy as np

from andopy_gui import awards, controls, imgui, procgen, scene, wristmenu
from andopy_gui.maker import building_edit, export, guide, history, onarm, presets, runtime, together, world
from andopy_gui.maker import project as proj
from procibattle import icons

STAGED = runtime.STAGED
MARKER_COLOURS = {"enemy": (1.0, 0.25, 0.2), "loot": (1.0, 0.8, 0.2), "key": (1.0, 1.0, 0.3),
                  "lock": (0.6, 0.6, 0.7), "objective": (0.8, 0.4, 1.0), "start": (0.3, 1.0, 0.4),
                  "hazard": (1.0, 0.5, 0.1)}
ENTITY_COLOURS = {"exit": (0.3, 0.8, 1.0), "light": (1.0, 0.9, 0.5), "start": (0.3, 1.0, 0.4)}
TEAMS = ("blue", "red")
DARK = ("auto", "yes", "no")
WORK_KINDS = ("rock", "herb", "plot", "animal", "station", "machine")


def _work_choices(kind, key):
    """The names a work thing's prop can take (rock sources, crops, animals, stations), or None."""
    from procibattle import work
    if key == "source":
        return [n for n, d in work.SOURCES.items() if d["kind"] == kind]
    if key in ("crop", "planted"):
        return [""] + list(work.CROPS)
    if kind == "machine":
        from procibattle import factory
        if key == "recipe":
            return [""] + factory.recipes_for("assembler")
        return list(factory.MACHINES) if key == "machine" else None
    return {"animal": list(work.ANIMALS), "station": list(work.STATIONS)}.get(key)


def _np(v):
    return np.asarray(v, dtype=np.float32)


CLIMATE = ("auto", "on", "off")


def _combo(label, value, options, names=None):
    """(changed, value) for a combo over options (shown as names); a value not in options is shown first."""
    options = list(options)
    shown = list(names) if names is not None else [str(o) for o in options]
    if value not in options:
        options.insert(0, value)
        shown.insert(0, str(value))
    changed, i = imgui.combo(label, options.index(value), shown)
    return changed, options[i]


def _counts(text):
    """{name: count} from "copper_bar: 3, wheat: 5" (names it doesn't know are left out)."""
    from procibattle import work
    out = {}
    for bit in text.split(","):
        name, _, n = bit.partition(":")
        name = name.strip()
        if name in work.RESOURCES or name in work.TOOLS or name in work.SKILLS:
            try:
                out[name] = max(1, int(n.strip() or 1))
            except ValueError:
                out[name] = 1
    return out


class Editor:
    """The editor on project in view (see the module doc). frame(f) draws one frame."""

    def __init__(self, project, view, ui):
        from andopy_gui import touch
        self.project, self.view, self.ui = project, view, ui
        self.pad = touch.layer(view)
        self.keys = runtime.keys_for(view)
        self.models = runtime.Models()
        self.cam = scene.Camera(fov=55, near=0.2, far=900)
        self.k = 0                       # the level shown
        self.sel = None                  # the selected entity's index in it
        self.built = {}                  # level index -> world.Level
        self.failed = {}                 # level index -> (key, error) of a build that went wrong
        self.loader, self.loading = None, None
        self.edited_t = 0.0
        self.game = None                 # the game being played, while it is
        self.tab = "Level"
        self.msg, self.msg_t = "", 0.0
        self.yaw, self.pitch, self.dist = 35.0, 50.0, 40.0
        self.target = np.zeros(3, dtype=np.float32)
        self.fingers, self.pinch, self.drag = {}, None, None
        self.frame_ = None
        self.panel_w = 360.0
        self.t = 0.0
        self.script_file, self.script_text, self.script_dirty = None, "", False
        self.new_script = "things.py"
        self.add_kind = "prop"
        self.export_engine = "gltf"
        self.export_dir = ""
        self.exporting = None
        self.asset_filter = ""
        self.errors = []
        self.bring = {"path": "", "height": 0.0, "z": False, "pictures": True, "report": ""}
        self._cube = None
        self._jump, self._shown_tab = True, None
        self.wristed, self.wrist_dirty = None, False     # a wristmenu.Editor, once the game has such a menu
        self.view2d = False              # the view: the level in 3D, or from above as sprites (maker.map2d)
        self.preview = None              # map2d.Preview, made the first time the 2D view is shown
        self._designer = None            # rpg2d.Designer, for a 2D RPG
        self._space = None               # space_edit.Designer, for a space game
        self._stagers = {}               # the designers of games in stages, by mode
        self.ship_designer = None        # andopy_gui.shipyard.Designer on one of the game's ships, while open
        self.buildings = building_edit.Buildings(self)   # its .bench has the view while a building's being made
        self.ship_sel, self.new_class, self.new_mode = None, "fighter", "standard"
        self._ship_prices = {}
        self.guide = None                # a guide.Guide, while there's one
        if project.data["editor"].get("guide"):
            self.guide = guide.Guide(self, new=True)
        self.history, self._settle_t = history.History(project.data), 0.0     # undo and redo
        self.region = self.pad.region(lambda x, y, w, h: x > self.panel_w, name="maker-view",
                                      on_down=self._down, on_move=self._move, on_up=self._up)
        if project.data.get("scripts"):
            self.open_script(project.data["scripts"][0])
        if project.model_errors:
            self.say(f"models/{project.model_errors[0][0]}: {project.model_errors[0][1]}", 10.0)

    # ------------------------------------------------------------------ helpers
    def mark(self, name):
        """After a widget: the guide outlines it, if it's what the step is about."""
        if self.guide is not None:
            self.guide.mark(name)

    def guided(self, on):
        """Remembers whether the game is being made with the guide (which isn't something to undo)."""
        self.history.settle(self.project.data)
        if on:
            self.project.data["editor"]["guide"] = True
        else:
            self.project.data["editor"].pop("guide", None)
        self.history.now = json.dumps(self.project.data)

    @property
    def rpg(self):
        """The 2D RPG designer (maker.rpg2d.Designer) when the game is a 2D RPG, else None."""
        if self.project.mode != "rpg2d":
            return None
        if self._designer is None:
            from andopy_gui.maker import rpg2d
            self._designer = rpg2d.Designer(self)
        return self._designer

    @property
    def space(self):
        """The space designer (maker.space_edit.Designer) when the game is a space game, else None."""
        if self.project.mode != "space":
            return None
        if self._space is None:
            from andopy_gui.maker import space_edit
            self._space = space_edit.Designer(self)
        return self._space

    @property
    def stager(self):
        """The designer of a game in stages (maker.stages_edit.Designer: tower defence, racing or a platformer),
        else None."""
        mode = self.project.mode
        if mode not in STAGED:
            return None
        if mode not in self._stagers:
            self._stagers[mode] = importlib.import_module(f"andopy_gui.maker.{mode}_edit").Designer(self)
        return self._stagers[mode]

    @property
    def map_side(self):
        """What has the view instead of a 3D level: the 2D RPG's, the space game's or the designer of a game in
        stages, or None."""
        return self.rpg or self.space or self.stager

    @property
    def spec(self):
        return self.project.levels[self.k]

    @property
    def level(self):
        lv = self.built.get(self.k)
        return lv if lv is not None and lv.key == world.level_key(self.spec) else None

    def say(self, text, seconds=4.0):
        self.msg, self.msg_t = str(text), seconds

    def edited(self):
        """Called when the level's generator or encounters change: it's rebuilt once the editing stops."""
        self.edited_t = time.perf_counter()

    def where(self, e):
        """Where entity spec e stands in the built level (or its pos, unbuilt)."""
        lv = self.built.get(self.k)
        return lv.place(e) if lv is not None else _np(e["pos"])

    def script_classes(self):
        """'file.py:Class' for every class in the project's scripts."""
        out = []
        for rel in self.project.data.get("scripts", []):
            text = self.script_text if rel == self.script_file else self._read(rel)
            out += [f"{os.path.basename(rel)}:{m}" for m in re.findall(r"^class (\w+)\(", text, re.M)]
        return out

    def _read(self, rel):
        try:
            with open(self.project.path(rel), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def open_script(self, rel):
        self.save_script()
        self.script_file, self.script_text, self.script_dirty = rel, self._read(rel), False

    def save_script(self):
        if self.wristed is not None and self.wrist_dirty and self.project.folder:
            with open(self.project.path(onarm.FILE), "w", encoding="utf-8") as f:
                f.write(self.wristed.text)
            self.wrist_dirty = False
        if self.script_file and self.script_dirty:
            path = self.project.path(self.script_file)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.script_text)
            self.script_dirty = False

    def save(self):
        try:
            self.save_script()
            self.project.save()
            self.say("Saved " + self.project.path("game.json"))
            return True
        except (OSError, ValueError) as e:
            self.say(f"Couldn't save: {e}", 8.0)
            return False

    # ------------------------------------------------------------------ building levels
    def _build_step(self, f):
        """Starts or carries on building the shown level; True while a build screen is up."""
        if self.loader is None:
            key = world.level_key(self.spec)
            if self.level is not None or self.failed.get(self.k, (None,))[0] == key:
                return False
            if self.k in self.built and (imgui.is_any_item_active() or time.perf_counter() - self.edited_t < 0.8):
                return False   # an old build is on show; wait until the editing stops
            self.loader, self.loading = procgen.Loader(world.build(self.spec, runtime.TEAM), "Building"), self.k
        try:
            done = self.loader.run()
        except Exception as e:  # noqa: BLE001  a level that won't build: say why, keep editing
            self.failed[self.loading] = (world.level_key(self.project.levels[self.loading]), str(e))
            self.say(f"That level didn't build: {e}", 10.0)
            self.errors.append(traceback.format_exc(limit=4))
            self.loader = self.loading = None
            return False
        if done:
            fresh = self.loading not in self.built
            self.built[self.loading] = self.loader.result
            self.loader = self.loading = None
            if fresh:
                self.frame_level()
            return False
        self.loader.screen(f, self.ui, (0.06, 0.06, 0.07, 1), self.spec["name"])
        return True

    def frame_level(self):
        """Points the camera at the whole level."""
        lv = self.built.get(self.k)
        if lv is None:
            return
        lo, hi = lv.bounds
        self.target = lv.start[0].copy() if lv.outdoor else (lo + hi) / 2
        self.target[1] = float(lv.start[0][1])
        size = float(max(hi[0] - lo[0], hi[2] - lo[2]))
        self.dist = min(140.0, max(14.0, size * (0.35 if lv.outdoor else 0.75)))

    def select_level(self, k):
        self.save_script()
        self.k, self.sel, self.drag = k, None, None
        if self.k in self.built:
            self.frame_level()

    # ------------------------------------------------------------------ undo and redo
    def _shortcuts(self):
        """Ctrl+S saves; Ctrl+Z, and Ctrl+Y or Ctrl+Shift+Z, undo and redo (a text field being typed in has
        its own)."""
        k = self.keys
        if not k.held & {"control_l", "control_r"}:
            return
        if k.tap("s"):
            self.save()
        elif not imgui.get_io().want_text_input:
            if k.tap("y") or k.tap("z") and k.held & {"shift_l", "shift_r"}:
                self.redo()
            elif k.tap("z"):
                self.undo()

    def _settle(self):
        """Keeps what's been changed as a step to undo, once a drag has been let go and a field left."""
        busy = self.fingers or self.drag is not None or imgui.is_any_item_active() or getattr(
            self.map_side, "fingers", None)
        if not busy and self.t >= self._settle_t:
            self._settle_t = self.t + 0.25
            self.history.settle(self.project.data)

    def undo(self):
        self._restored(self.history.undo(self.project.data), "Undone.", "Nothing to undo.")

    def redo(self):
        self._restored(self.history.redo(self.project.data), "Redone.", "Nothing to redo.")

    def _restored(self, done, yes, no):
        self.say(yes if done else no)
        if not done:
            return
        levels, old = self.project.levels, self.built
        self.k = min(self.k, len(levels) - 1)
        self.sel = self.drag = None
        self.built = {}
        for i, spec in enumerate(levels):        # a level that moved keeps what was built for it
            key = world.level_key(spec)
            j = next((j for j in [i, *old] if j in old and old[j].key == key), i)
            if j in old:
                self.built[i] = old.pop(j)

    # ------------------------------------------------------------------ the view: touches
    def _ground(self, x, y, height):
        if self.frame_ is None:
            return None
        o, d = procgen.screen_ray(self.cam, self.frame_, x, y)
        return procgen.ray_plane(o, d, height)

    def _pick(self, x, y):
        """The index of the entity under the pixel (x, y), or None."""
        if self.frame_ is None:
            return None
        best, bd = None, 34.0 * self.pad.scale
        for i, e in enumerate(self.spec["entities"]):
            p = procgen.project(self.cam, self.frame_, self.where(e) + _np((0, 0.8, 0)))
            if p is None:
                continue
            d = math.hypot(p[0] - x, p[1] - y)
            if d < bd:
                best, bd = i, d
        return best

    def _pick_at(self, x, y):
        if self.view2d and self.preview is not None:
            return self.preview.pick(x, y)
        return self._pick(x, y)

    def _down(self, f):
        if self.map_side is not None:
            self.map_side.down(f)
            return
        self.fingers[f.id] = f
        if len(self.fingers) == 2:
            a, b = list(self.fingers.values())
            self.pinch = (math.hypot(a.x - b.x, a.y - b.y) or 1.0, (a.x + b.x) / 2, (a.y + b.y) / 2)
            self.drag = None
        elif len(self.fingers) == 1 and self.sel is not None and self._pick_at(f.x, f.y) == self.sel:
            self.drag = f.id

    def _move(self, f):
        if self.map_side is not None:
            self.map_side.move(f)
            return
        s = self.pad.scale
        if self.view2d and self.preview is not None:
            self._move2d(f)
            return
        if len(self.fingers) >= 2 and self.pinch:
            a, b = list(self.fingers.values())[:2]
            dist = math.hypot(a.x - b.x, a.y - b.y) or 1.0
            mx, my = (a.x + b.x) / 2, (a.y + b.y) / 2
            self.dist = max(3.0, min(400.0, self.dist * self.pinch[0] / dist))
            self._pan(mx - self.pinch[1], my - self.pinch[2])
            self.pinch = (dist, mx, my)
        elif self.drag == f.id and self.sel is not None and self.sel < len(self.spec["entities"]):
            e = self.spec["entities"][self.sel]
            here = self.where(e)
            hit = self._ground(f.x, f.y, float(here[1]))
            if hit is not None and e["kind"] == "building":
                self.move_building(e, float(hit[0]), float(hit[2]))
            elif hit is not None:
                lv = self.built.get(self.k)
                q = lv.floor(_np(hit), radius=2.0) if lv is not None else None
                opt = self.project.data["editor"]
                if lv is not None and opt["keep_height"] and (
                        q is None or abs(float(q[1] - here[1])) > float(opt["max_jump"])):
                    return      # a jump up or down: it stays where it last stood
                spot = q if q is not None else _np(hit)
                base = lv.anchor(e.get("anchor")) if lv is not None else np.zeros(3, dtype=np.float32)
                e["pos"] = [round(float(v), 2) for v in spot - base]
        elif len(self.fingers) == 1:
            dx, dy = f.x - f._px, f.y - f._py
            if self.keys.any("shift_l", "shift_r"):
                self._pan(dx, dy)
            else:
                self.yaw -= dx / s * 0.35
                self.pitch = max(8.0, min(88.0, self.pitch + dy / s * 0.3))

    def move_building(self, e, x, z):
        """It stands on the level's own ground there, unless it's to keep its height."""
        lv, y = self.built.get(self.k), float(e["pos"][1])
        if lv is not None and not self.project.data["editor"]["keep_height"]:
            to = lv.ground(x, z, y)
            y = y if to is None else to
        e["pos"] = [round(x, 2), round(y, 2), round(z, 2)]
        self.edited()

    def _move2d(self, f):
        pv = self.preview
        if len(self.fingers) >= 2 and self.pinch:
            a, b = list(self.fingers.values())[:2]
            dist = math.hypot(a.x - b.x, a.y - b.y) or 1.0
            mx, my = (a.x + b.x) / 2, (a.y + b.y) / 2
            pv.zoom_by(dist / self.pinch[0])
            pv.pan(mx - self.pinch[1], my - self.pinch[2])
            self.pinch = (dist, mx, my)
        elif self.drag == f.id and self.sel is not None and self.sel < len(self.spec["entities"]):
            pv.move(self.sel, f.x, f.y, self.built.get(self.k))
        elif len(self.fingers) == 1:
            pv.pan(f.x - f._px, f.y - f._py)

    def _up(self, f):
        if self.map_side is not None:
            self.map_side.up(f)
            return
        self.fingers.pop(f.id, None)
        if len(self.fingers) < 2:
            self.pinch = None
        if self.drag == f.id:
            self.drag = None
            return
        if not f.cancelled and math.hypot(f.dx, f.dy) < 12 * self.pad.scale and f.duration < 0.6:
            self.sel = self._pick_at(f.x, f.y)
            if self.sel is not None:
                self.tab = "Things"

    def _pan(self, dx, dy):
        h = math.radians(self.yaw)
        right, fwd = _np((math.cos(h), 0, -math.sin(h))), _np((-math.sin(h), 0, -math.cos(h)))
        k = self.dist / max(200.0, (self.frame_.height if self.frame_ else 600))
        self.target = self.target - right * dx * k * 1.4 + fwd * dy * k * 1.4

    def _keys(self, dt):
        k = self.keys
        if imgui.get_io().want_capture_keyboard:
            return
        if self.view2d and self.preview is not None:
            pv = self.preview
            step = 600 * dt * self.pad.scale
            pv.pan((k.any("a", "left") - k.any("d", "right")) * step, (k.any("w", "up") - k.any("s", "down")) * step)
            if k.wheel and not imgui.get_io().want_capture_mouse:
                pv.zoom_by(1.15 ** k.wheel)
            if k.tap("delete") and self.sel is not None:
                self.delete_entity()
            return
        h = math.radians(self.yaw)
        fwd, right = _np((-math.sin(h), 0, -math.cos(h))), _np((math.cos(h), 0, -math.sin(h)))
        move = fwd * (k.any("w", "up") - k.any("s", "down")) + right * (k.any("d", "right") - k.any("a", "left"))
        self.target = self.target + move * self.dist * 0.7 * dt
        self.yaw += (k.any("q") - k.any("e")) * 90 * dt
        if k.wheel and not imgui.get_io().want_capture_mouse:
            self.dist = max(3.0, min(400.0, self.dist * (0.88 ** k.wheel)))
        if k.tap("delete") and self.sel is not None:
            self.delete_entity()

    # ------------------------------------------------------------------ the view: drawing
    def draw_view(self, f):
        r = procgen.renderer()
        cam = self.cam
        h, p = math.radians(self.yaw), math.radians(self.pitch)
        cam.target = self.target
        back = _np((math.sin(h) * math.cos(p), math.sin(p), math.cos(h) * math.cos(p)))
        cam.position = self.target + back * self.dist
        L = r.lights
        L.sun_dir, L.sun, L.ambient = (-0.35, -1.0, -0.25), (0.7, 0.68, 0.64), (0.48, 0.48, 0.52)
        L.fog, L.fog_near, L.fog_far = (0.12, 0.13, 0.15), 0.0, 0.0
        lv = self.built.get(self.k)
        L.nearest(lv.lights if lv is not None else [], cam.target, 8)
        scene.clear((0.12, 0.13, 0.15, 1))
        r.begin(cam, f)
        if self._cube is None:
            self._cube = scene.Mesh.cube(1.0)
        if lv is not None:
            lv.draw(r, runtime.TEAM)
            if self.spec["encounters"].get("on", True):
                for m in lv.markers:
                    c = MARKER_COLOURS.get(m["kind"])
                    if c is not None:
                        x, y, z = m["pos"]
                        r.draw(self._cube, scene.translate(x, y + 0.6, z) @ scene.scale(0.45, 1.2, 0.45), None, c,
                               glow=0.8)
        for i, e in enumerate(self.spec["entities"]):
            self._draw_entity(r, e, i == self.sel)
        r.end()

    def _draw_entity(self, r, e, selected):
        pos = self.where(e)
        model = e.get("model")
        there = e["kind"] == "building" and self.level is not None and e["id"] in getattr(self.level, "standing", ())
        team = e["props"].get("team", runtime.TEAM) if e["kind"] in ("unit", "base", "enemy") else runtime.TEAM
        if model and not there:                          # (a building is drawn with the level that it's part of)
            try:
                animated = e["kind"] in ("enemy", "npc", "unit")
                thing = self.models.get(model, team, animated)
                m = procgen.yaw_matrix(*[float(v) for v in pos], float(e.get("yaw", 0.0)), float(e.get("scale", 1.0)))
                if isinstance(thing, procgen.Rig):
                    thing.draw(r, m, clip="idle", time=self.t)
                else:
                    thing.draw(r, m)
            except Exception as err:  # noqa: BLE001  a model that won't build is drawn as a marker
                e["_error"] = str(err)
                model = None
        if not model:
            c = ENTITY_COLOURS.get(e["kind"], (0.8, 0.8, 0.8))
            r.draw(self._cube, scene.translate(pos[0], pos[1] + 1.0, pos[2]) @ scene.scale(0.35, 2.0, 0.35), None,
                   c, glow=1.0)
        if selected:
            s = 1.6 * float(e.get("scale", 1.0))
            pulse = 0.6 + 0.4 * math.sin(self.t * 5)
            r.draw(self._cube, scene.translate(pos[0], pos[1] + 0.04, pos[2]) @ scene.scale(s, 0.06, s), None,
                   (0.3, 1.0 * pulse, 0.4), glow=1.0)

    # ------------------------------------------------------------------ the panel
    def panel(self, f):
        s = self.pad.scale
        self.panel_w = min(f.width * 0.6, max(f.width * 0.32, 330.0 * s))
        imgui.set_next_window_pos((0, 0), imgui.Cond_.always)
        imgui.set_next_window_size((self.panel_w, f.height), imgui.Cond_.always)
        imgui.begin("Game maker", None, imgui.WindowFlags_.no_move | imgui.WindowFlags_.no_resize
                    | imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_saved_settings)
        if imgui.button("Save"):
            self.save()
        for name, ready, fn in (("Undo", self.history.back, self.undo), ("Redo", self.history.ahead, self.redo)):
            imgui.same_line()
            imgui.begin_disabled(not ready)          # (the history itself: undoing its last step empties it)
            if imgui.button(name):
                fn()
            imgui.end_disabled()
        imgui.same_line()
        if imgui.button("Play here" if self.map_side is not None else "Play level"):
            self.play(self.k, here=True)
        self.mark("play level")
        imgui.same_line()
        if imgui.button("Play game"):
            self.play(0)
        self.mark("play game")
        controls.option(self.keys, "Play with")      # touch, or keyboard and mouse (saved for every game)
        if self.msg_t > 0:
            imgui.text_wrapped(self.msg)
        imgui.push_item_width(-max(96.0 * s, self.panel_w * 0.34))
        if imgui.begin_tab_bar("tabs"):
            tabs = (("Game", self.game_tab), ("Level", self.level_tab), ("Things", self.things_tab),
                    ("Buildings", self.buildings.tab), ("Ships", self.ships_tab), ("Scripts", self.scripts_tab))
            if self.rpg is not None:
                tabs = (("Game", self.game_tab), ("World", self.rpg.world_tab), ("Places", self.rpg.places_tab),
                        ("Scripts", self.scripts_tab))
            elif self.space is not None:
                tabs = (("Game", self.game_tab), ("Galaxy", self.space.galaxy_tab), ("Ships", self.ships_tab),
                        ("Scripts", self.scripts_tab))
            elif self.stager is not None:
                tabs = (("Game", self.game_tab), (self.stager.TAB, self.stager.stages_tab),
                        ("Scripts", self.scripts_tab))
            for name, fn in tabs:
                flags = imgui.TabItemFlags_.set_selected if self.tab == name and self._jump else 0
                shown = imgui.begin_tab_item(name, None, flags)
                self.mark("tab:" + name)
                if shown:
                    if not self._jump:
                        self.tab = name
                    fn()
                    imgui.end_tab_item()
            imgui.end_tab_bar()
        imgui.pop_item_width()
        imgui.end()

    def game_tab(self):
        d, p = self.project.data, self.project.player
        if self.guide is None and imgui.button("Show me how"):
            self.guide = guide.Guide(self)
        _, d["title"] = imgui.input_text("Title", d["title"])
        self.mark("title")
        _, d["about"] = imgui.input_text_multiline("About", d.get("about", ""), (-1, 60 * self.pad.scale))
        changed, mode = _combo("Play mode", d["mode"], proj.MODES, [proj.MODE_NAMES[m] for m in proj.MODES])
        if changed:
            d["mode"] = mode
            if mode == "first_person" and not p.get("viewmodel"):
                p["viewmodel"] = {"asset": "fps/magic", "variant": "staff"}
            if mode == "rpg2d":
                proj.rpg2d_settings(d)
                self.tab = "Game"
            if mode == "space":
                proj.space_settings(d)
                self.tab = "Game"
            if mode in STAGED:
                getattr(proj, f"{mode}_settings")(d)
                self.tab = "Game"
        _, d["saves"] = imgui.checkbox("Players' games are saved", bool(d.get("saves", True)))
        if d["mode"] in together.MODES:
            _, d["friends"] = imgui.checkbox("Friends can play it together", bool(d.get("friends", True)))
        if self.map_side is not None:
            self.map_side.game_fields()
            if d["mode"] == "cosmos":
                self.wrist_fields()
            self.award_fields()
            self.export_fields(("andopy",), ["Andopy game (runs on its own)"])
            return
        imgui.separator_text("Player")
        _, p["health"] = imgui.input_int("Health", int(p.get("health", 100)))
        _, p["speed"] = imgui.drag_float("Speed", float(p.get("speed", 4.5)), 0.05, 1.0, 12.0, "%.1f m/s")
        a = p["attack"]
        _, a["kind"] = _combo("Attack", a.get("kind", "melee"), ("melee", "bolt"))
        _, a["damage"] = imgui.drag_float("Damage", float(a.get("damage", 10)), 0.2, 1.0, 200.0, "%.0f")
        _, a["rate"] = imgui.drag_float("Seconds between", float(a.get("rate", 0.5)), 0.01, 0.1, 3.0, "%.2f")
        if a["kind"] == "melee":
            _, a["range"] = imgui.drag_float("Reach", float(a.get("range", 1.8)), 0.05, 0.5, 6.0, "%.1f m")
        if d["mode"] in ("first_person", "third_person"):
            changed, want = imgui.checkbox("Ward (a shield spell)", p.get("ward") is not None)
            if changed:
                p["ward"] = {"capacity": 40, "duration": 8.0, "cooldown": 12.0} if want else None
            w = p.get("ward")
            if w:
                _, w["capacity"] = imgui.drag_float("Ward strength", float(w.get("capacity", 40)), 0.5, 5.0, 500.0,
                                                    "%.0f")
                _, w["duration"] = imgui.drag_float("Ward lasts", float(w.get("duration", 8)), 0.1, 1.0, 60.0,
                                                    "%.1f s")
                _, w["cooldown"] = imgui.drag_float("Ward returns after", float(w.get("cooldown", 12)), 0.1, 0.0,
                                                    120.0, "%.1f s")
        if d["mode"] == "third_person":
            self.model_fields("player", p, "model")
        if d["mode"] == "first_person":
            self.model_fields("hands", p, "viewmodel")
        if d["mode"] == "commander":
            imgui.separator_text("Army (trained at your base)")
            army = d.setdefault("army", [])
            for i, u in enumerate(list(army)):
                imgui.push_id(f"army{i}")
                if imgui.tree_node(f"{u.get('name', 'Unit')}###u"):
                    _, u["name"] = imgui.input_text("Name", u.get("name", "Unit"))
                    self.model_fields("unit", u, "model")
                    for key, lo, hi in (("health", 1, 2000), ("damage", 0, 300), ("range", 1, 40), ("speed", 0.5, 15)):
                        _, u[key] = imgui.drag_float(key.capitalize(), float(u.get(key, 10)), 0.1, lo, hi, "%.1f")
                    _, u["cost"] = imgui.input_int("Cost", int(u.get("cost", 50)))
                    _, u["count"] = imgui.input_int("At the start", int(u.get("count", 0)))
                    if imgui.button("Remove"):
                        army.remove(u)
                    imgui.tree_pop()
                imgui.pop_id()
            if imgui.button("Add a unit type"):
                army.append({"name": f"Unit {len(army) + 1}", "model": {"asset": "rts/soldier", "variant": None,
                                                                         "seed": 0},
                             "count": 0, "health": 40, "damage": 6, "range": 8.0, "speed": 3.0, "cost": 50})
        if d["mode"] != "commander":
            imgui.separator_text("Factory")
            fac = d.setdefault("factory", {"build": False, "free": False, "pieces": [], "speed": 1.0})
            _, fac["build"] = imgui.checkbox("Players can build belts and machines (G)", bool(fac.get("build")))
            _, fac["free"] = imgui.checkbox("Building costs nothing", bool(fac.get("free")))
            _, fac["speed"] = imgui.drag_float("Machine speed", float(fac.get("speed", 1.0) or 1.0), 0.05, 0.1, 10.0,
                                               "x%.2f")
            _, fac["view"] = _combo("View", fac.get("view") or "3d", ("3d", "2d"),
                                    ["3D (M shows the 2D map)", "2D map of sprites (M shows 3D)"])
        if d["mode"] in ("first_person", "third_person"):
            self.look_fields(d)
            self.wrist_fields()
        self.award_fields()
        self.export_fields(("andopy",) + export.ENGINES,
                           ["Andopy game (runs on its own)", "glTF + JSON", "Godot", "Unity", "Web page"])

    def look_fields(self, d):
        """The game's look: standard, or texel splatting (maker.texel) and its settings."""
        imgui.separator_text("Look")
        look = d.setdefault("look", dict(proj.LOOK_DEFAULTS))
        _, look["style"] = _combo("Style", look.get("style", "standard"), proj.LOOK_STYLES,
                                  ["Standard", "Texel splatting (3D pixel art)"])
        if look["style"] == "texel" and d["mode"] == "cosmos":
            _, look["pixels"] = _combo("Pixel size", int(look.get("pixels", 256)), proj.LOOK_COSMOS,
                                       ["Chunky (96)", "Medium (128)", "Fine (192)", "Finer (256)", "384", "512",
                                        "Finest (640)"])
            _, look["outlines"] = imgui.checkbox("Outlines", bool(look.get("outlines", True)))
            imgui.text_disabled("Players can change it in the options.")
        elif look["style"] == "texel":
            _, look["pixels"] = _combo("Pixel size", int(look.get("pixels", 128)), proj.LOOK_PIXELS,
                                       ["Chunky (96)", "Medium (128)", "Fine (192)",
                                        "Finer (256, PC)", "Finest (384, PC)"])
            _, look["outlines"] = imgui.checkbox("Outlines", bool(look.get("outlines", True)))
            _, look["eye"] = imgui.checkbox("Fill gaps behind things (eye probe)", bool(look.get("eye", True)))
            _, look["blocky"] = _combo("Creatures and people", int(look.get("blocky", 0) or 0), (0, 2, 3, 4),
                                       ["Smooth", "Blocky (half size)", "Blocky (a third)", "Blocky (a quarter)"])
            imgui.text_disabled("Shown when the game is played (the editor's view stays standard).")

    def export_fields(self, engines, names):
        imgui.separator_text("Export")
        _, self.export_engine = _combo("Engine", self.export_engine, engines, names)
        self.mark("export")
        if not self.export_dir:
            self.export_dir = os.path.join(os.path.dirname(self.project.folder or "."),
                                           proj.slug(self.project.title) + "_export")
        _, self.export_dir = imgui.input_text("Folder", self.export_dir)
        if self.exporting is not None:
            imgui.progress_bar(self.exporting.fraction, (-1, 0), self.exporting.label)
        elif imgui.button("Export"):
            self.export()

    def wrist_fields(self):
        """The menu on the player's arm in a headset, and on a key: the project's wrist.menu."""
        if self.wristed is None:
            text = onarm.read(self.project)
            if text is not None:
                self._wrist_editor(text)
        if not imgui.collapsing_header("Menu on the wrist" + (" *" if self.wrist_dirty else "") + "###wrist"):
            return
        if self.wristed is None:
            key = onarm.SPACE_KEY if self.project.mode == "cosmos" else onarm.KEY
            imgui.text_wrapped("In a headset, a menu that comes up over the arm; on a screen, on "
                               f"{key.capitalize()}. Without one, there's "
                               "the pause menu, as ever.")
            if imgui.button("Make one"):
                self._wrist_editor(FIRST_MENU if self.project.mode != "cosmos" else FIRST_SPACE_MENU)
                self.wrist_dirty = True
            return
        if self.wristed.draw(300 * self.pad.scale):
            self.wrist_dirty = True
        imgui.text_disabled(f"Saved with the game, as {onarm.FILE}")
        if imgui.button("Do without it"):
            if os.path.exists(self.project.path(onarm.FILE)):
                os.remove(self.project.path(onarm.FILE))
            self.wristed, self.wrist_dirty = None, False

    def _wrist_editor(self, text):
        names, space = [], self.project.mode == "cosmos"
        for rel in self.project.data.get("scripts", []):
            names += re.findall(r"^def (\w+)\(game", self._read(rel), re.M)
        names = [n for n in names if not n.startswith("on_")]
        does, fills, values = (onarm.SPACE_DOES, onarm.SPACE_FILLS, onarm.SPACE_VALUES) if space else \
            (onarm.DOES, onarm.FILLS, onarm.VALUES)
        self.wristed = wristmenu.Editor(text, [*does, *names], values, [*fills, *names])

    def award_fields(self):
        """The game's achievements."""
        rows = self.project.data.setdefault("awards", [])
        if not imgui.collapsing_header(f"Achievements ({len(rows)})###awards"):
            return
        whens = list(awards.WHEN)
        for i, a in enumerate(list(rows)):
            imgui.push_id(f"award{i}")
            if imgui.tree_node(f"{a.get('title') or a.get('id')}###a"):
                _, a["title"] = imgui.input_text("Name", a.get("title", ""))
                _, a["about"] = imgui.input_text("What it's for", a.get("about", ""))
                _, a["icon"] = _combo("Picture", a.get("icon", "trophy"), sorted(icons.ICONS))
                _, a["when"] = _combo("Comes when", a.get("when", "script"), whens, [awards.WHEN[w] for w in whens])
                if a["when"] in ("kill", "item", "level", "quest", "flag", "boss"):
                    _, a["what"] = imgui.input_text("Which (empty: any)" if a["when"] != "flag" else "Flag",
                                                    a.get("what", ""))
                if a["when"] == "script":
                    _, a["id"] = imgui.input_text("Id", a["id"])
                    imgui.text_disabled(f'game.award("{a["id"]}")')
                if a["when"] not in ("won", "flag"):
                    _, goal = imgui.input_int("How many", int(a.get("goal", 1)))
                    a["goal"] = max(1, goal)
                _, a["secret"] = imgui.checkbox("Secret until it's done", bool(a.get("secret")))
                if imgui.button("Remove"):
                    rows.remove(a)
                imgui.tree_pop()
            imgui.pop_id()
        if imgui.button("Add an achievement"):
            k = next(n for n in range(1, len(rows) + 2) if all(a.get("id") != f"award_{n}" for a in rows))
            rows.append({"id": f"award_{k}", "title": f"Achievement {k}", "about": "", "icon": "trophy", "goal": 1,
                         "secret": False, "when": "won", "what": ""})
        for problem in awards.problems(rows):
            imgui.text_colored((1, 0.6, 0.4, 1), problem)

    def model_fields(self, label, holder, key):
        """Editors for holder[key], a model spec {asset, variant, seed} (or None: no model)."""
        m = holder.get(key)
        imgui.push_id(label + key)
        on = m is not None
        changed, on = imgui.checkbox(f"{label.capitalize()} model", on)
        if changed:
            holder[key] = m = ({"asset": "medieval/prop", "variant": None, "seed": 0} if on else None)
        if m is not None:
            from procibattle import registry
            imgui.set_next_item_width(imgui.calc_item_width() - 40 * self.pad.scale)
            _, m["asset"] = imgui.input_text("##asset", m.get("asset") or "")
            imgui.same_line()
            if imgui.button("...##browse"):
                self.asset_filter = ""
                imgui.open_popup("assets")
            imgui.same_line()
            imgui.text("Asset")
            if imgui.begin_popup("assets"):
                self.bring_fields(m)
                _, self.asset_filter = imgui.input_text("Search", self.asset_filter)
                needle = self.asset_filter.lower()
                if imgui.begin_child("list", (420 * self.pad.scale, 300 * self.pad.scale)):
                    for a in registry.assets():
                        aid = f"{a.kit}/{a.name}"
                        if needle in aid and imgui.selectable(aid, aid == m["asset"]):
                            m["asset"], m["variant"] = aid, None
                            imgui.close_current_popup()
                imgui.end_child()
                imgui.end_popup()
            try:
                variants = list(registry.get(m["asset"]).variants)
            except (KeyError, ValueError):
                variants = []
                imgui.text_colored((1.0, 0.5, 0.4, 1.0), "No such asset (type to search)")
            if variants:
                _, m["variant"] = _combo("Variant", m.get("variant"), [None] + variants, ["(default)"] + variants)
            _, m["seed"] = imgui.input_int("Seed", int(m.get("seed", 0) or 0))
        imgui.pop_id()

    def bring_fields(self, m):
        """Another program's model, made into one of the project's own (models/*.py), for the model spec m."""
        if not imgui.tree_node("Bring in a model (.glb, .gltf, .fbx, .obj)"):
            return
        s = self.bring
        imgui.push_text_wrap_pos(400 * self.pad.scale)
        imgui.text("It's made into Python in the game's models folder, which you can change. Put the file in that "
                   "folder, or give its whole path.")
        for name in self.bring_files():
            if imgui.selectable(name, name == s["path"]):
                s["path"] = name
        _, s["path"] = imgui.input_text("File", s["path"])
        _, s["height"] = imgui.input_float("Height (m)", s["height"], 0.1, 1.0, "%.2f")
        imgui.text_disabled("0: the size it has in the file")
        _, s["z"] = imgui.checkbox("It lies on its back", s["z"])
        _, s["pictures"] = imgui.checkbox("Keep its pictures (else plain colours)", s["pictures"])
        if imgui.button("Bring it in") and s["path"].strip():
            self.bring_in(m)
        imgui.same_line()
        if imgui.button("Read the models folder again"):
            self.reload_models()
        for name in s.get("pieces") or ():
            if imgui.button(f"{name}##piece"):
                self.bring_piece(name, m)
        if s.get("pieces") is None and imgui.button("From the hub's workshop..."):
            s["pieces"] = proj.pieces()
            s["report"] = "" if s["pieces"] else "Nothing's been made there yet"
        if s["report"]:
            imgui.text(s["report"])
        for name, what in self.project.model_errors:
            imgui.text_colored((1.0, 0.55, 0.45, 1.0), f"{name}: {what}")
        imgui.pop_text_wrap_pos()
        imgui.tree_pop()

    def bring_files(self):
        """The files in the project's models folder that can be brought in."""
        from andopy_gui import bringin
        where = self.project.path("models")
        if not self.project.folder or not os.path.isdir(where):
            return []
        return sorted(n for n in os.listdir(where) if n.lower().endswith(bringin.SOURCES))

    def bring_in(self, m):
        s = self.bring
        path = os.path.expanduser(s["path"].strip().strip('"'))
        if not os.path.isabs(path):
            path = self.project.path("models", path)
        try:
            asset, report = proj.bring_model(self.project.folder, path, height=max(s["height"], 0.0) or None,
                                             up="z" if s["z"] else "y", pictures=s["pictures"])
        except (OSError, ValueError) as e:
            s["report"] = str(e)
            return
        s["report"] = str(report)
        m["asset"], m["variant"], m["seed"] = asset, None, 0
        self.models = runtime.Models()                   # (it may be a new one of an old name)
        self.say(f"{asset} is in models/{os.path.basename(report.path)}")

    def bring_piece(self, name, m):
        """Something of the player's own making, from the hub (andopy_gui.pieces)."""
        s = self.bring
        try:
            asset = proj.bring_piece(self.project.folder, name)
        except Exception as e:  # noqa: BLE001  (it's a program: anything may be the matter)
            s["report"] = f"{name}: {e}"
            return
        m["asset"], m["variant"], m["seed"] = asset, None, 0
        self.models = runtime.Models()
        s["report"] = f"{name} is one of the game's models"
        self.say(f"{asset} is in models")

    def reload_models(self):
        self.project.model_errors = proj.load_models(self.project.folder)
        self.models = runtime.Models()

    def level_tab(self):
        levels = self.project.levels
        if imgui.begin_list_box("##levels", (-1, min(6, len(levels) + 1) * imgui.get_text_line_height_with_spacing())):
            for i, lv in enumerate(levels):
                if imgui.selectable(f"{i + 1}. {lv['name']}##lv{i}", i == self.k):
                    self.select_level(i)
            imgui.end_list_box()
        if imgui.button("New level"):
            names = {lv["name"] for lv in levels}
            n = len(levels) + 1
            while f"Level {n}" in names:
                n += 1
            levels.append(proj.new_level(f"Level {n}", seed=random.randint(0, 9999)))
            self.select_level(len(levels) - 1)
        self.mark("new level")
        imgui.same_line()
        if imgui.button("Up") and self.k > 0:
            self._swap(self.k, self.k - 1)
        imgui.same_line()
        if imgui.button("Down") and self.k < len(levels) - 1:
            self._swap(self.k, self.k + 1)
        imgui.same_line()
        if imgui.button("Delete") and len(levels) > 1:
            levels.pop(self.k)
            self.built = {}
            self.select_level(max(0, self.k - 1))
            return
        spec = self.spec
        _, spec["name"] = imgui.input_text("Name", spec["name"])
        imgui.separator_text("Generator")
        gen = spec["generator"]
        ids = [a for a, _ in proj.LEVEL_ASSETS]
        changed, asset = _combo("Kind", gen["asset"], ids, [lbl for _, lbl in proj.LEVEL_ASSETS])
        self.mark("kind")
        if changed:
            gen["asset"], gen["variant"], gen["params"] = asset, None, {}
            self.edited()
        from procibattle import registry
        try:
            reg = registry.get(gen["asset"])
        except (KeyError, ValueError):
            reg = None
        if gen["asset"] == "voxel/world":
            from andopy_gui.maker import voxel_level
            kinds, sizes = list(voxel_level.VARIANTS), list(voxel_level.SIZES)
            changed, gen["variant"] = _combo("Variant", gen.get("variant") or "hills", kinds)
            params = gen.setdefault("params", {})
            changed2, params["size"] = _combo("Size", params.get("size", "medium"), sizes)
            if changed or changed2:
                self.edited()
        if reg is not None and reg.variants:
            changed, gen["variant"] = _combo("Variant", gen.get("variant"), [None] + list(reg.variants),
                                             ["(default)"] + list(reg.variants))
            if changed:
                self.edited()
        changed, gen["seed"] = imgui.input_int("Seed", int(gen.get("seed", 0)))
        if changed:
            self.edited()
        imgui.same_line()
        if imgui.button("Reroll"):
            gen["seed"] = random.randint(0, 99999)
            self.edited()
        for name, prm in (reg.params.items() if reg is not None else ()):
            if self._param(gen.setdefault("params", {}), name, prm):
                self.edited()
        imgui.separator_text("Encounters")
        enc = spec["encounters"]
        changed, on = imgui.checkbox("Place foes, loot and keys", bool(enc.get("on", True)))
        if changed:
            enc["on"] = on
            self.edited()
        if enc.get("on", True):
            changed, enc["level"] = imgui.slider_int("Their level", int(enc.get("level", 1)), 1, 20)
            self.mark("foes")
            changed2, enc["difficulty"] = _combo("Difficulty", enc.get("difficulty", "normal"), proj.DIFFICULTIES)
            changed3, enc["density"] = imgui.slider_float("How many", float(enc.get("density", 0.6)), 0.1, 1.0, "%.2f")
            if changed or changed2 or changed3:
                self.edited()
        imgui.separator_text("Environment")
        env = spec["environment"]
        _, env["sky"] = _combo("Sky", env.get("sky", "auto"), proj.SKIES)
        _, env["weather"] = _combo("Weather", env.get("weather", "none"), proj.WEATHERS)
        _, env["dark"] = _combo("Dark", env.get("dark", "auto"), DARK)
        auto_t = env.get("temp", "auto") in (None, "auto")
        changed, fixed = imgui.checkbox("Set the temperature", not auto_t)
        if changed:
            env["temp"] = 0.0 if fixed else "auto"
        if fixed:
            _, env["temp"] = imgui.slider_float("Air (C)", float(env["temp"]), -60.0, 70.0, "%.0f")
        _, env["surface"] = _combo("Snow and ice", env.get("surface", "auto"), CLIMATE,
                                   ["Auto (when cold or wet)", "Always", "Never"])
        _, env["hazards"] = _combo("Cold and heat", env.get("hazards", "auto"), CLIMATE,
                                   ["Auto (below 4 C, above 42 C)", "Always", "Never"])
        if self.project.mode == "first_person":
            _, env["afar"] = imgui.checkbox("Things may be taken from afar", bool(env.get("afar")))
            if imgui.is_item_hovered():
                imgui.set_tooltip("In a headset: point at something, squeeze the grip, and it comes to the hand. "
                                  "It's for the player to choose,\nin the headset's options; whoever hosts has it, "
                                  "and says whether guests do.")
            _, env["touch"] = imgui.checkbox("People and creatures may be touched and held", bool(env.get("touch")))
            if imgui.is_item_hovered():
                imgui.set_tooltip("In a headset: a hand on somebody has them turn round, a squeeze takes them along, "
                                  "and small\ncreatures are picked up. It's for the player to choose, as taking "
                                  "things from afar is.")
            changed, none = imgui.checkbox("Nothing weighs anything", env.get("gravity") == "none")
            if changed:
                env["gravity"] = "none" if none else "normal"
            if imgui.is_item_hovered():
                imgui.set_tooltip("You drift, and so does what's loose. In a headset your hands pull you along by "
                                  "whatever they hold;\non a screen you go the way you look, and JUMP kicks off "
                                  "from what's near.")
        imgui.separator_text("Work")
        res = spec.setdefault("resources", {"rocks": 0, "herbs": 0, "level": 1})
        _, res["rocks"] = imgui.slider_int("Rocks to mine", int(res.get("rocks", 0)), 0, 40)
        _, res["herbs"] = imgui.slider_int("Herbs to pick", int(res.get("herbs", 0)), 0, 40)
        _, res["level"] = imgui.slider_int("Up to skill level", int(res.get("level", 1)), 1, 30)
        imgui.separator_text("Goal")
        _, spec["goal"] = _combo("To finish it", spec["goal"], proj.GOALS,
                                 ["Reach an exit", "Do the objectives", "Defeat every foe", "Meet the work goal",
                                  "None (scripts decide)"])
        if spec["goal"] == "work":
            self._work_goal(spec.setdefault("work_goal", {}))
        lv = self.built.get(self.k)
        if lv is not None:
            foes = sum(1 for m in lv.markers if m["kind"] == "enemy")
            loot = sum(1 for m in lv.markers if m["kind"] == "loot")
            imgui.text_disabled(f"Built: {foes} foes, {loot} loot, {len(lv.movers.items)} doors and lids")
        bad = self.failed.get(self.k)
        if bad is not None and bad[0] == world.level_key(spec):
            imgui.text_colored((1.0, 0.5, 0.4, 1.0), "Didn't build: " + bad[1][:200])

    def _work_goal(self, g):
        _, g["gold"] = imgui.input_int("Gold to earn", int(g.get("gold", 0) or 0))
        for key, label in (("have", "To have (name: count, ...)"), ("skills", "Skill levels (skill: level, ...)"),
                           ("made", "Machines make (name: count, ...)")):
            text = ", ".join(f"{k}: {v}" for k, v in (g.get(key) or {}).items())
            changed, text = imgui.input_text(label, text)
            if changed:
                g[key] = _counts(text)
        _, g["text"] = imgui.input_text("What the HUD says", g.get("text", "") or "")

    def _param(self, params, name, prm):
        value = params.get(name, prm.default)
        label = name.replace("_", " ").capitalize()
        if prm.choices:
            changed, value = _combo(label, value, list(prm.choices))
        elif isinstance(prm.default, bool):
            changed, value = imgui.checkbox(label, bool(value))
        elif isinstance(prm.default, int):
            changed, value = imgui.input_int(label, int(value))
            if prm.lo is not None:
                value = max(int(prm.lo), value)
            if prm.hi is not None:
                value = min(int(prm.hi), value)
        elif isinstance(prm.default, float):
            lo = float(prm.lo) if prm.lo is not None else 0.0
            hi = float(prm.hi) if prm.hi is not None else 0.0
            changed, value = imgui.drag_float(label, float(value), 0.01 * max(1.0, hi - lo), lo, hi, "%.2f")
        else:
            changed, value = imgui.input_text(label, str(value))
        if prm.doc and imgui.is_item_hovered():
            imgui.set_tooltip(prm.doc)
        if changed:
            params[name] = value
        return changed

    def _swap(self, a, b):
        levels = self.project.levels
        levels[a], levels[b] = levels[b], levels[a]
        self.built = {(b if k == a else a if k == b else k): v for k, v in self.built.items()}
        self.failed = {}
        self.k = b

    def things_tab(self):
        ents = self.spec["entities"]
        if imgui.begin_list_box("##things", (-1, 7 * imgui.get_text_line_height_with_spacing())):
            for i, e in enumerate(ents):
                if imgui.selectable(f"{e['name']}  ({e['kind']})##e{i}", i == self.sel):
                    self.sel = i
                    self.target = self.where(e).copy()
            imgui.end_list_box()
        imgui.set_next_item_width(140 * self.pad.scale)
        _, self.add_kind = _combo("##kind", self.add_kind, list(proj.ENTITY_KINDS))
        imgui.same_line()
        if imgui.button("Add"):
            self.add_entity(self.add_kind)
        self.mark("add")
        if self.sel is not None and self.sel < len(ents):
            imgui.same_line()
            if imgui.button("Copy"):
                self.duplicate()
            imgui.same_line()
            if imgui.button("Delete"):
                self.delete_entity()
                return
        else:
            self.sel = None
            imgui.text_wrapped(proj.ENTITY_KINDS[self.add_kind][0])
            imgui.text_disabled("Tap a thing in the view to select it.")
            return
        e = ents[self.sel]
        imgui.text_disabled(proj.ENTITY_KINDS[e["kind"]][0])
        _, e["name"] = imgui.input_text("Name", e["name"])
        _, e["pos"] = imgui.drag_float3("Place", [float(v) for v in e["pos"]], 0.05, 0, 0, "%.2f")
        _, e["yaw"] = imgui.slider_float("Heading", float(e.get("yaw", 0.0)) % 360.0, 0.0, 360.0, "%.0f deg")
        _, e["scale"] = imgui.drag_float("Size", float(e.get("scale", 1.0)), 0.01, 0.1, 20.0, "%.2f")
        opt = self.project.data["editor"]
        _, opt["keep_height"] = imgui.checkbox("Keep height when dragging", bool(opt["keep_height"]))
        if imgui.is_item_hovered():
            imgui.set_tooltip("Dragging won't lift it onto a table top or drop it off a ledge")
        if opt["keep_height"]:
            imgui.same_line()
            imgui.set_next_item_width(110 * self.pad.scale)
            _, opt["max_jump"] = imgui.slider_float("##jump", float(opt["max_jump"]), 0.2, 5.0, "%.1f m")
        lv = self.built.get(self.k)
        anchors = ["", "start", "far", "centre"]
        if lv is not None:
            for name, spots in (lv.model.meta.get("spots") or {}).items():
                anchors += [f"spot:{name}:{k}" for k in range(min(len(spots), 6))]
        if e["kind"] == "building":
            name = (e.get("model") or {}).get("asset", "").split("/")[-1]
            if name in self.buildings.all() and imgui.button("Change it on the bench"):
                self.buildings.edit(name)
            return
        changed, anchor = _combo("Anchor", e.get("anchor", ""), anchors, ["(none: the level's origin)"] + anchors[1:])
        if changed:  # keep it where it is: its pos becomes an offset from the new anchor
            here = self.where(e)
            base = lv.anchor(anchor) if lv is not None else np.zeros(3, dtype=np.float32)
            e["anchor"], e["pos"] = anchor, [round(float(v), 2) for v in here - base]
        if imgui.is_item_hovered():
            imgui.set_tooltip("An anchored thing keeps its place relative to a part of the level, however the "
                              "level comes out (start, the far end, a spot).")
        classes = [""] + self.script_classes()
        _, e["script"] = _combo("Script", e.get("script", ""), classes, ["(built-in behaviour)"] + classes[1:])
        self.model_fields("its", e, "model")
        if e.get("_error"):
            imgui.text_colored((1.0, 0.5, 0.4, 1.0), e["_error"][:200])
        imgui.separator_text("Properties")
        for key in list(e["props"]):
            self._prop(e, key)

    def _prop(self, e, key):
        props = e["props"]
        v = props[key]
        label = key.replace("_", " ").capitalize()
        if key == "team":
            _, props[key] = _combo(label, v, TEAMS)
        elif key == "role":
            from procibattle import rpg
            _, props[key] = _combo(label, v, list(rpg.ROLES) + ["villager"])
        elif key == "to":
            names = ["next", "win"] + [lv["name"] for lv in self.project.levels]
            _, props[key] = _combo(label, v, names, ["the next level", "winning the game"] + names[2:])
        elif key == "trains":
            names = [u.get("name") for u in self.project.data.get("army", [])]
            imgui.text(label + ":")
            for n in names:
                on = n in v
                changed, on = imgui.checkbox(f"{n}##train", on)
                if changed:
                    props[key] = [x for x in v if x != n] + ([n] if on else [])
        elif key == "weapon" and isinstance(v, dict):
            from procibattle import gear
            imgui.text("Weapon (rolled when the level starts):")
            _, v["role"] = _combo("Role##weapon", v.get("role", "pistol"), list(gear.ROLES))
            _, v["rarity"] = _combo("Rarity##weapon", v.get("rarity", "common"), list(gear.RARITIES))
            _, v["era"] = _combo("Era##weapon", v.get("era", "auto"), ["auto"] + list(gear.ERAS))
            _, v["seed"] = imgui.input_int("Seed##weapon", int(v.get("seed", 0)))
        elif e["kind"] in WORK_KINDS and _work_choices(e["kind"], key):
            from procibattle import work
            names = _work_choices(e["kind"], key)
            changed, props[key] = _combo(label, v, names, [work.label(n) if n else "(any)" for n in names])
            if changed and proj.WORK_VARIANT.get(e["kind"]) == key and e.get("model"):
                e["model"]["variant"] = props[key]       # the model follows (an iron vein looks like one)
                if e["kind"] == "machine":
                    from procibattle import factory
                    e["model"]["asset"] = "factory/machine"
                    e["name"] = factory.PIECES[props[key]][0]
                else:
                    e["model"]["asset"] = work.world_asset(props[key])[0]
                    e["name"] = work.label(props[key])
        elif key == "sells":
            names = ["*"] + [d.get("name") for d in self.project.data.get("ships", {}).get("designs", [])]
            imgui.text("Sells:")
            for n in names:
                changed, on = imgui.checkbox(("every ship" if n == "*" else n) + "##sells", n in v)
                if changed:
                    props[key] = [x for x in v if x != n] + ([n] if on else [])
        elif key == "part":
            from procibattle import shipyard as sy
            names = [""] + list(sy.FAMILIES) + list(sy.PARTS)
            labels = ["(none)"] + [f"all {sy.FAMILIES[n]['name'].lower()} parts" for n in sy.FAMILIES] + \
                [sy.PARTS[n]["name"] for n in sy.PARTS]
            _, props[key] = _combo("Blueprint", v or "", names, labels)
        elif key == "trade":
            from procibattle import work
            _, props[key] = _combo("Trades as", v or "", [""] + list(work.SHOPS), ["(no trade)"] + list(work.SHOPS))
        elif key == "color" and isinstance(v, list) and len(v) == 3:
            _, props[key] = imgui.color_edit3(label, [float(c) for c in v])
        elif isinstance(v, bool):
            _, props[key] = imgui.checkbox(label, v)
        elif isinstance(v, int):
            _, props[key] = imgui.input_int(label, v)
        elif isinstance(v, float):
            _, props[key] = imgui.drag_float(label, v, 0.05, 0.0, 0.0, "%.2f")
        elif isinstance(v, list) and all(isinstance(x, (int, float)) for x in v) and v:
            changed, text = imgui.input_text(label, ", ".join(f"{x:g}" for x in v))
            if changed:
                try:
                    props[key] = [float(x) for x in text.split(",") if x.strip()]
                except ValueError:
                    pass
        elif isinstance(v, list):
            imgui.text(label + " (one a line):")
            changed, text = imgui.input_text_multiline(f"##{key}", "\n".join(str(x) for x in v),
                                                      (-1, 70 * self.pad.scale))
            self.mark(key)
            if changed:
                props[key] = [line for line in text.split("\n") if line.strip()]
        elif isinstance(v, str) or v is None:
            _, props[key] = imgui.input_text(label, v or "")
        else:
            imgui.text(f"{label}: {v!r}")

    # ------------------------------------------------------------------ ships (maker.ships)
    def ships_tab(self):
        from andopy_gui.maker import ships
        from procibattle import shipyard as sy
        st = ships.settings(self.project.data)
        designs = st["designs"]
        imgui.text_wrapped("The game's ships. The player starts in one; a shipyard (a thing: Things > shipyard) "
                           "refits it and sells the others.")
        rows = 6 * imgui.get_text_line_height_with_spacing()
        if imgui.begin_list_box("##ships", (-1, rows)):
            for i, d in enumerate(designs):
                star = "> " if d.get("name") == st["player"] else ""
                mode = d.get("mode", "standard")
                label = f"{star}{d.get('name')}  ({d['class']}, {mode})  {self._ship_price(d)} gold"
                if imgui.selectable(f"{label}##ship{i}", i == self.ship_sel):
                    self.ship_sel = i
            imgui.end_list_box()
        imgui.set_next_item_width(120 * self.pad.scale)
        _, self.new_class = _combo("##class", self.new_class, list(sy.CLASSES))
        imgui.same_line()
        imgui.set_next_item_width(100 * self.pad.scale)
        _, self.new_mode = _combo("##mode", self.new_mode, ["standard", "voxel"])
        imgui.same_line()
        if imgui.button("New ship"):
            self.add_ship(self.new_class, self.new_mode)
        if self.ship_sel is not None and self.ship_sel < len(designs):
            d = designs[self.ship_sel]
            changed, name = imgui.input_text("Name##ship", d.get("name", ""))
            if changed and name.strip():
                self.rename_ship(d, name)
            if imgui.button("Edit"):
                self.edit_ship(self.ship_sel)
            imgui.same_line()
            if imgui.button("Copy##ship"):
                c = copy.deepcopy(d)
                c["name"] = ships.unique_name(st, d.get("name", "Ship"))
                designs.append(c)
                self.ship_sel = len(designs) - 1
                self._ship_prices.clear()
            imgui.same_line()
            if imgui.button("Delete##ship"):
                self.delete_ship(self.ship_sel)
                return
            changed, on = imgui.checkbox("The player starts in this ship", st["player"] == d.get("name"))
            if changed:
                st["player"] = d.get("name") if on else ""
            s = sy.stats(d) if d.get("mode", "standard") == "standard" else None
            if s is not None:
                imgui.text_disabled(f"hull {s['hull']:.0f}  shield {s['shield']:.0f}  speed {s['speed']:.0f}  "
                                    f"damage/s {s['dps']:.0f}  cargo {s['cargo']:.0f}")
        else:
            self.ship_sel = None
        imgui.separator_text("Refits in the game")
        _, st["era"] = _combo("Era##ships", st.get("era", "scifi"), ["scifi", "space"],
                              ["Sci-fi (Mk I-II parts)", "Spacefaring (every part)"])
        _, tier = imgui.slider_int("Best tier", int(st.get("max_tier", 2) or 2), 1, 3, "Mk %d")
        st["max_tier"] = tier
        changed, every = imgui.checkbox("Every part can be fitted", st.get("unlocked") is None)
        if changed:
            st["unlocked"] = None if every else ["thruster", "blaster", "fusion", "deflector", "plating"]
        if st.get("unlocked") is not None:
            imgui.text_wrapped("Parts the player starts with (blueprints, pickups with a part, unlock more):")
            have = set(st["unlocked"])
            for k, fam in enumerate(sy.FAMILIES):
                if k % 2:
                    imgui.same_line(self.panel_w * 0.5)
                changed, on = imgui.checkbox(f"{sy.FAMILIES[fam]['name']}##fam", fam in have)
                if changed:
                    st["unlocked"] = [u for u in st["unlocked"] if u != fam] + ([fam] if on else [])

    def _ship_price(self, d):
        key = (id(d), d.get("name"))
        if key not in self._ship_prices:
            from procibattle import shipyard as sy
            self._ship_prices[key] = sy.price(d)
        return self._ship_prices[key]

    def _yards(self):
        for lv in self.project.levels:
            for e in lv["entities"]:
                if e.get("kind") == "shipyard":
                    yield e

    def add_ship(self, cls="fighter", mode="standard"):
        """A new stock ship of a class added to the game's designs (and selected)."""
        from andopy_gui.maker import ships
        st = ships.settings(self.project.data)
        d = ships.add_design(st, cls, mode)
        if not st["player"]:
            st["player"] = d["name"]
        self.ship_sel = len(st["designs"]) - 1
        self._ship_prices.clear()
        self.say(f"Added the {d['name']}: Edit opens it in the ship designer.")
        return d

    def rename_ship(self, d, name):
        """Renames a design (unique among the game's), and the player's ship and shipyards' lists with it."""
        from andopy_gui.maker import ships
        st = ships.settings(self.project.data)
        old = d.get("name")
        if any(o is not d and o.get("name") == name for o in st["designs"]):
            return False
        d["name"] = name
        if st["player"] == old:
            st["player"] = name
        for e in self._yards():
            sells = e["props"].get("sells") or []
            e["props"]["sells"] = [name if n == old else n for n in sells]
        self._ship_prices.clear()
        return True

    def delete_ship(self, i):
        from andopy_gui.maker import ships
        st = ships.settings(self.project.data)
        d = st["designs"].pop(i)
        if st["player"] == d.get("name"):
            st["player"] = ""
        for e in self._yards():
            e["props"]["sells"] = [n for n in e["props"].get("sells") or [] if n != d.get("name")]
        self.ship_sel = None
        self._ship_prices.clear()

    def edit_ship(self, i):
        """Opens the ship designer (every part, for free) on design i; Done puts it back."""
        from andopy_gui import shipyard
        from andopy_gui.maker import ships
        st = ships.settings(self.project.data)
        d = st["designs"][i]

        def done(design, cost):
            self.ship_designer = None
            if design is None:
                return
            name = design.get("name") or d.get("name")
            design["name"] = d.get("name")
            st["designs"][i] = design
            if name != design["name"] and not self.rename_ship(design, name):
                self.say(f"There is a ship called {name!r} already: kept the name {design['name']!r}.")
            self._ship_prices.clear()
            self.say(f"The {design['name']} is changed (Save keeps it).")

        self.ship_designer = shipyard.Designer(self.view, self.ui, d, shipyard.Rules.editor(), done,
                                               title=f"Ship: {d.get('name')}")
        return self.ship_designer

    def add_entity(self, kind):
        if kind == "building":
            there = self.buildings.all()
            if there:
                self.buildings.place(self.buildings.sel if self.buildings.sel in there else sorted(there)[0])
            else:
                self.tab = "Buildings"
                self.say("There's no building yet: make one here first.")
            return
        lv = self.built.get(self.k)
        at = self.target
        if self.view2d and self.preview is not None:      # the middle of the 2D view, at the start's height
            y = float(lv.start[0][1]) if lv is not None else float(self.target[1])
            at = _np((self.preview.centre[0], y, self.preview.centre[1]))
        spot = lv.floor(at, radius=8.0) if lv is not None else None
        spot = spot if spot is not None else at
        e = self.project.add_entity(self.spec, kind, [round(float(v), 2) for v in spot])
        if kind == "enemy":
            e["props"]["team"] = "red"
        self.sel = len(self.spec["entities"]) - 1
        self.say(f"Added {e['name']}: drag it in the view to move it.")

    def duplicate(self):
        e = copy.deepcopy(self.spec["entities"][self.sel])
        e["id"] = self.project.next_id(self.spec)
        e["pos"] = [e["pos"][0] + 1.5, e["pos"][1], e["pos"][2]]
        self.spec["entities"].append(e)
        self.sel = len(self.spec["entities"]) - 1

    def delete_entity(self):
        if self.sel is not None and self.sel < len(self.spec["entities"]):
            self.spec["entities"].pop(self.sel)
        self.sel = None

    def scripts_tab(self):
        files = self.project.data.setdefault("scripts", [])
        for rel in files:
            if imgui.selectable(rel + (" *" if rel == self.script_file and self.script_dirty else ""),
                                rel == self.script_file):
                self.open_script(rel)
        imgui.set_next_item_width(160 * self.pad.scale)
        _, self.new_script = imgui.input_text("##new", self.new_script)
        imgui.same_line()
        if imgui.button("New script"):
            name = proj.slug(self.new_script.removesuffix(".py")) + ".py"
            rel = "scripts/" + name
            if rel not in files:
                files.append(rel)
                if not os.path.exists(self.project.path(rel)):
                    self.open_script(rel)
                    if self.rpg is not None:
                        from andopy_gui.maker import rpg2d
                        self.script_text, self.script_dirty = rpg2d.NEW_SCRIPT, True
                    elif self.space is not None:
                        self.script_text, self.script_dirty = SPACE_SCRIPT, True
                    elif self.stager is not None:
                        self.script_text, self.script_dirty = self.stager.SCRIPT, True
                    else:
                        self.script_text, self.script_dirty = NEW_SCRIPT, True
                    self.save_script()
            self.open_script(rel)
        if self.script_file:
            imgui.separator_text(self.script_file)
            changed, self.script_text = imgui.input_text_multiline(
                "##code", self.script_text, (-1, -90 * self.pad.scale), imgui.InputTextFlags_.allow_tab_input)
            self.script_dirty |= changed
            if imgui.button("Save script"):
                self.save_script()
                self.say(f"Saved {self.script_file}")
            imgui.same_line()
            imgui.text_disabled("Ctrl+S saves")
        if self.errors:
            imgui.separator_text("Errors from the last play")
            for err in self.errors[-4:]:
                imgui.text_colored((1.0, 0.55, 0.45, 1.0), err[-600:])
            if imgui.button("Clear errors"):
                self.errors.clear()

    # ------------------------------------------------------------------ play and export
    def play(self, k, here=False):
        if not self.save():
            return
        self.region.enabled = False
        self.fingers.clear()
        self.drag = self.pinch = None
        if self.rpg is not None:
            from andopy_gui.maker import rpg2d
            start = self.rpg.start_here(self.frame_) if here and self.frame_ is not None else None
            self.rpg.fingers.clear()
            self.game = rpg2d.Play(self.project, self.view, self.ui, editor=True, start=start)
            return
        if self.space is not None:
            from andopy_gui.maker import space_play
            self.space.fingers.clear()
            self.game = space_play.Flight(self.project, self.view, self.ui, editor=True,
                                          start=self.space.start_here() if here else None)
            return
        if self.stager is not None:
            self.stager.fingers.clear()
            module, name = STAGED[self.project.mode]
            game = getattr(importlib.import_module(f"andopy_gui.maker.{module}"), name)
            self.game = game(self.project, self.view, self.ui, editor=True, start=self.stager.start_here())
            return
        prepared = {i: lv for i, lv in self.built.items() if lv.key == world.level_key(self.project.levels[i])}
        self.game = runtime.Game(self.project, self.view, self.ui, level=k, editor=True, prepared=prepared)

    def _stop_play(self):
        g = self.game
        self.errors += [e for e in g.scripts.errors if e not in self.errors]
        for i, lv in g.prepared.items():
            self.built[i] = lv
        self.game = None
        if self.guide is not None:
            self.guide.played()
        self.region.enabled = True
        self.models = runtime.Models() if len(self.models._gpu) > 200 else self.models
        if self.errors:
            self.say(f"{len(g.scripts.errors)} script error(s): see Scripts.", 8.0)

    def export(self):
        if not self.save():
            return
        out = self.export_dir
        try:
            if self.export_engine == "andopy":
                export.standalone(self.project, out)
                self.say(f"Wrote the game to {out}: run main.py there.", 8.0)
            else:
                self.exporting = procgen.Loader(export.levels(self.project, out, self.export_engine), "Exporting")
        except (OSError, ValueError) as e:
            self.say(f"Couldn't export: {e}", 8.0)

    def _export_step(self):
        if self.exporting is None:
            return
        try:
            if self.exporting.run():
                self.say(f"Wrote {len(self.exporting.result)} level(s) to {self.export_dir}", 8.0)
                self.exporting = None
        except Exception as e:  # noqa: BLE001
            self.errors.append(traceback.format_exc(limit=4))
            self.say(f"Export failed: {e}", 8.0)
            self.exporting = None

    # ------------------------------------------------------------------ each frame
    def set_view2d(self, on):
        """Shows the level from above as sprites (True) or in 3D."""
        from andopy_gui.maker import map2d
        self.view2d = bool(on)
        if on and self.preview is None:
            self.preview = map2d.Preview(self)
        self.pinch = self.drag = None

    def _view_switch(self, f, lv):
        imgui.set_next_window_pos((f.width - 10, 10), imgui.Cond_.always, (1.0, 0.0))
        imgui.set_next_window_bg_alpha(0.6)
        imgui.begin("##view", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings)
        if imgui.button("3D view" if self.view2d else "2D map"):
            self.set_view2d(not self.view2d)
        if self.view2d and lv is not None:
            imgui.same_line()
            if imgui.button("Fit"):
                self.preview.fit(lv)
        imgui.end()

    def frame(self, f):
        self.frame_ = f
        dt = min(f.dt, 0.05)
        self.t += dt
        self.msg_t -= dt
        if self.game is not None:
            if not self.game.frame(f):
                self._stop_play()
            return True
        if self.ship_designer is not None:    # editing a ship: the designer has the view until Done or Cancel
            if not self.ship_designer.frame(f):
                self.ship_designer = None
            return True
        if self.buildings.bench is not None:  # and so has a building's bench
            self.buildings.bench.frame(f)
            return True
        if self.map_side is not None:
            return self._rpg_frame(f)
        if self._build_step(f):
            self.keys.end_frame()
            return True
        self._export_step()
        if not self.keys.held & {"control_l", "control_r"}:       # Ctrl+S isn't a step back
            self._keys(dt)
        self._shortcuts()
        lv = self.built.get(self.k)
        if self.view2d:
            scene.clear((0.08, 0.09, 0.08, 1))
        else:
            self.draw_view(f)
        self.ui.new_frame(f)
        if self.view2d and lv is not None:
            self.preview.draw(f, lv)
        self._jump = self.tab != getattr(self, "_shown_tab", self.tab)
        self.panel(f)
        self._shown_tab = self.tab
        self._view_switch(f, lv)
        if self.guide is not None:
            self.guide.draw(f)
        if lv is not None and self.level is None and self.loader is None:
            imgui.set_next_window_pos((self.panel_w + 10, 10), imgui.Cond_.always)
            imgui.begin("##stale", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                        | imgui.WindowFlags_.no_saved_settings)
            imgui.text("Rebuilding when you stop editing...")
            imgui.end()
        self._settle()
        self.ui.render()
        self.keys.end_frame()
        return True


    def _rpg_frame(self, f):
        """A frame of the editor on a 2D RPG, a space game or one in stages: its map on the right, the panel
        on the left."""
        side = self.map_side
        self._export_step()
        self._shortcuts()
        if self.keys.wheel and not imgui.get_io().want_capture_mouse:
            side.wheel(self.keys.wheel)
        scene.clear((0.01, 0.01, 0.03, 1) if self.space is not None else (0.06, 0.07, 0.07, 1))
        self.ui.new_frame(f)
        side.draw(f)
        self._jump = self.tab != getattr(self, "_shown_tab", self.tab)
        self.panel(f)
        self._shown_tab = self.tab
        side.overlay(f)
        if self.guide is not None:
            self.guide.draw(f)
        self._settle()
        self.ui.render()
        self.keys.end_frame()
        return True


SPACE_SCRIPT = '''"""This space game's hooks: the game is the maker.space_play.Flight."""


def on_start(game):
    game.say("Engines warm. Mind the pirates past the first gate.")


def on_system(game, system):
    if system["jumps"] >= 3:
        game.say(f"{system['name']}: deep in pirate space.")


def on_kill(game, ship):
    if ship.boss:
        game.say("Their flagship is gone!")
'''


NEW_SCRIPT = '''"""Behaviour for this game's things. Set a thing's script to "<file>.py:<Class>" to use a class here."""
from andopy_gui import maker


class Greeter(maker.Npc):
    """Says something different once you've been given gold."""

    def use(self, by):
        if self.game.player.gold >= 50:
            self.talk("You're doing well for yourself!")
        else:
            self.talk("Times are hard. Find some gold and come back.")


def on_start(game):
    game.say("Welcome!")
'''


FIRST_MENU = """# What's on the player's wrist: words, -> and what they do
Gold: {gold}
Weapons:
    <- weapons
To do:
    <- goals
Save the game -> save
"""
FIRST_SPACE_MENU = """# What's on the player's wrist: words, -> and what they do
{money} credits, {place}
Pack:
    <- pack
To do:
    <- goals
The map -> open Map
Use a medkit -> heal
Save the game -> save
"""


def games_dir():
    """Where projects live by default: games/ in Andopy's workspace on Android, ~/andopy_games on a PC."""
    ws = os.environ.get("ANDOPY_WORKSPACE")
    return os.path.join(ws, "games") if ws else os.path.join(os.path.expanduser("~"), "andopy_games")


def open_project(folder, preset=None):
    """The project in folder, made (from preset, or empty) if it has no game.json yet."""
    if os.path.exists(os.path.join(folder, "game.json")):
        return proj.load(folder)
    return proj.new(folder, preset=preset, title=None if preset else os.path.basename(folder.rstrip("/\\")))


class Chooser:
    """The first screen when no project is named: the projects in games_dir(), and new ones from the presets
    or empty. Then the editor, in the same view."""

    def __init__(self, view, ui, folder=None):
        self.view, self.ui = view, ui
        self.folder = folder or games_dir()
        self.editor = None
        self.name = "my_game"
        self.error = ""

    def projects(self):
        try:
            names = sorted(os.listdir(self.folder))
        except OSError:
            return []
        return [n for n in names if os.path.exists(os.path.join(self.folder, n, "game.json"))]

    def open(self, name, preset=None):
        try:
            p = open_project(os.path.join(self.folder, name), preset)
        except (OSError, ValueError) as e:
            self.error = str(e)
            return
        self.editor = Editor(p, self.view, self.ui)

    def first(self):
        """An empty game with the guide beside it."""
        name, k = "first_game", 2
        while os.path.exists(os.path.join(self.folder, name)):
            name, k = f"first_game_{k}", k + 1
        self.open(name)
        if self.editor is not None:
            self.editor.guide = guide.Guide(self.editor, new=True)
            self.editor.guided(True)

    def frame(self, f):
        if self.editor is not None:
            return self.editor.frame(f)
        scene.clear((0.08, 0.08, 0.1, 1))
        self.ui.new_frame(f)
        w = min(f.width * 0.92, 560.0 * max(1.0, f.height / 900.0))
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((w, 0), imgui.Cond_.always)
        imgui.begin("Andopy game maker", None, imgui.WindowFlags_.no_move | imgui.WindowFlags_.no_resize
                    | imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_saved_settings)
        imgui.text_wrapped("Make 3D games from generated levels, placed things and Python scripts.")
        imgui.text_disabled(self.folder)
        mine = self.projects()
        if not mine:
            imgui.separator_text("New here?")
            if imgui.button("Make your first game", (-1, 44 * max(1.0, f.height / 900.0))):
                self.first()
            imgui.text_wrapped("Step by step, from an empty game to one you can play: it takes a few minutes, and "
                               "shows you where everything is.")
        else:
            imgui.separator_text("Your games")
            for n in mine:
                if imgui.button(f"{n}##open", (-1, 0)):
                    self.open(n)
            if imgui.button("A new one, step by step"):
                self.first()
        imgui.separator_text("Start a game from a preset")
        for key, title in presets.NAMES.items():
            if imgui.button(f"{title}##{key}", (-1, 0)):
                name, k = key, 2
                while os.path.exists(os.path.join(self.folder, name)):
                    name, k = f"{key}_{k}", k + 1
                self.open(name, key)
            imgui.text_wrapped(presets.ABOUT.get(key, ""))
        imgui.separator_text("Or an empty one")
        _, self.name = imgui.input_text("Folder name", self.name)
        if imgui.button("New empty game", (-1, 0)):
            name = proj.slug(self.name)
            if os.path.exists(os.path.join(self.folder, name, "game.json")):
                self.error = f"There's a game called {name} already."
            else:
                self.open(name)
        if self.error:
            imgui.text_colored((1.0, 0.5, 0.4, 1.0), self.error)
        imgui.end()
        self.ui.render()
        return True


def run(folder=None, preset=None):
    """Opens the editor on folder (a new project from preset, or empty, if it has no game.json yet); with no
    folder, a chooser of the projects in games_dir() and the presets comes first."""
    from andopy_gui import gl
    view = gl.window("Game maker")
    ui = imgui.Renderer(view)
    if folder is None and preset is None:
        app = Chooser(view, ui)
    else:
        folder = folder or os.path.join(games_dir(), preset)
        app = Editor(open_project(folder, preset), view, ui)
    gl.run(view, app.frame)
    return app


__all__ = ["Editor", "Chooser", "run", "open_project", "games_dir"]
