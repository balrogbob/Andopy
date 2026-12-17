"""A ship designer for games and the game maker: procibattle.shipyard's designs, edited in a panel beside a 3D
view of the ship.

    from andopy_gui import gl, imgui, shipyard

    view = gl.window("Shipyard")
    ui = imgui.Renderer(view)
    yard = shipyard.Designer(view, ui, on_done=lambda design, cost: print(design["name"], cost))
    gl.run(view, yard.frame)                      # frame(f) is False once Done or Cancel is tapped

A game opens it on the player's ship with game rules: the parts they have unlocked, their era and their credits.
The refit's price is the new parts less 60% back for the old ones, and Buy stays off until the ship flies
and they can pay:

    rules = shipyard.Rules.game(base=ship, credits=player.credits, unlocked=player.parts, era="scifi")
    yard = shipyard.Designer(view, ui, ship, rules, on_done=refitted)    # refitted(design, cost) or (None, 0)

Rules.editor() (the default) allows every class, style, mode and part, for free.

Standard designs: the hull's slots are listed by type (weapon, turret, engine, reactor, shield, armour,
utility, cargo, wings). Tap a slot, in the list or on the ship, and pick a part for it. A slot takes a part of
its type that is its size or smaller. Upgrade puts in the next tier; Empty takes the part out.

Voxel designs: the hull is voxels, and there are no slots. A voxel cap for each class limits the hull and the
parts together. The tools are:
    Turn    drag to turn the ship (any tool: two fingers turn and pinch zooms; the wheel zooms)
    Place   tap the ship to add voxels of a kind on the face you tap (brush 1 to 3 wide; mirror does both sides)
    Paint   change the kind of the voxels you tap
    Erase   take voxels away, or a stamped part when you tap one
    Part    stamp the chosen part where you tap; its facing follows the face, or pick one
Coat lays a layer of armour over one side. Undo and Redo (ctrl+z, ctrl+y) step through every change,
including the hull, style and mode.

The stats show the change from the ship you started with (green better, red worse): hull, shield, speed, turn,
damage a second, cargo, mass and the power the parts use against what the reactors make. Problems, such as no
engine, too little power, over the voxel cap, no cockpit or a ship in pieces, are listed in red.

Switching mode converts the ship: standard to voxel stamps each part where its slot is; voxel to standard puts
the parts into slots that fit (Designer.say lists any left over).
"""

import copy
import math

import numpy as np

from andopy_gui import imgui, procgen, scene

__all__ = ["Designer", "Rules", "TOOLS", "SLOT_COLOURS"]

TOOLS = ("turn", "place", "paint", "erase", "part")
SLOT_COLOURS = {"weapon": (1.0, 0.35, 0.25), "turret": (1.0, 0.6, 0.2), "engine": (0.3, 0.7, 1.0),
                "reactor": (0.4, 1.0, 0.5), "shield": (0.5, 0.6, 1.0), "armour": (0.75, 0.75, 0.8),
                "utility": (0.95, 0.85, 0.3), "cargo": (0.85, 0.55, 0.3), "wings": (0.8, 0.5, 1.0)}
NORMAL_FACING = {(0, 1, 0): "up", (0, -1, 0): "down", (1, 0, 0): "starboard", (-1, 0, 0): "port",
                 (0, 0, 1): "fore", (0, 0, -1): "aft"}
LABELS = {"dps": "DPS", "mass": "Mass t", "speed": "Speed m/s", "turn": "Turn deg/s"}
GOOD, BAD = (0.45, 1.0, 0.5, 1.0), (1.0, 0.45, 0.4, 1.0)
# stats shown, and whether more is better
SHOWN = (("hull", True), ("shield", True), ("regen", True), ("speed", True), ("turn", True), ("dps", True),
         ("cargo", True), ("mass", False), ("sensor", True), ("cost", False))


def _sy():
    from procibattle import shipyard
    return shipyard


def _combo(label, value, options, names=None):
    options = list(options)
    shown = list(names) if names is not None else [str(o) for o in options]
    if value not in options:
        options.insert(0, value)
        shown.insert(0, str(value))
    changed, i = imgui.combo(label, options.index(value), shown)
    return changed, options[i]


class Rules:
    """What a designer allows. era ("scifi" or "space"), unlocked (part ids, or None for every part),
    max_tier, credits (None: free), base (the design being refitted: prices and the stats' changes are
    from it), classes (the hull classes on offer; None: all), modes ("standard", "voxel"), restyle (the
    race's style can change; trim and glow always can), kinds (voxel kinds that can be placed; None: all)."""

    def __init__(self, era="space", unlocked=None, max_tier=3, credits=None, base=None, classes=None,
                 modes=("standard", "voxel"), restyle=True, kinds=None):
        self.era, self.max_tier, self.credits, self.base = era, int(max_tier), credits, base
        self.unlocked = None if unlocked is None else set(unlocked)
        self.classes = None if classes is None else list(classes)
        self.modes, self.restyle = tuple(modes), restyle
        self.kinds = None if kinds is None else list(kinds)

    @classmethod
    def editor(cls):
        """Everything, for free: the game maker's rules."""
        return cls()

    @classmethod
    def game(cls, base, credits, unlocked=None, era="scifi", max_tier=3, classes=None, kinds=None):
        """A refit in a game: the base ship's class and mode, parts the player has unlocked, paid for."""
        return cls(era=era, unlocked=unlocked, max_tier=max_tier, credits=int(credits), base=base,
                   classes=classes or [base["class"]], modes=(base.get("mode", "standard"),), restyle=False,
                   kinds=kinds)

    def allows(self, pid):
        """Whether a part may be fitted under these rules."""
        sy = _sy()
        p = sy.part(pid)
        return (sy.era_allows(self.era, p["era"]) and p["tier"] <= self.max_tier
                and (self.unlocked is None or pid in self.unlocked))


class Designer:
    """The designer (see the module doc) on a design (a standard or voxel procibattle.shipyard design;
    default a stock fighter), under rules (Rules; default Rules.editor()). on_done(design, cost) is called
    when Done/Buy is tapped, on_done(None, 0) on Cancel; frame(f) then returns False.

    design() is the design as it stands; stats() and problems() its numbers and what stops it flying;
    cost() what the change costs. extra(f), if set, draws more ImGui windows each frame. For scripts and
    tests: pick_slot(sid), fit(pid), set_tool(tool), tap(x, y)."""

    def __init__(self, view, ui=None, design=None, rules=None, on_done=None, title="Shipyard"):
        from andopy_gui import touch
        from andopy_gui.maker.runtime import keys_for
        sy = _sy()
        self.view, self.ui = view, ui if ui is not None else imgui.Renderer(view)
        self.rules = rules or Rules.editor()
        self.on_done, self.title = on_done, title
        self.pad = touch.layer(view)
        self.keys = keys_for(view)
        if design is None:
            design = sy.stock((self.rules.classes or ["fighter"])[0])
        self.base = copy.deepcopy(self.rules.base if self.rules.base is not None else design)
        self.d, self.v = None, None
        self._load(design)
        self.history, self.future = [], []
        self.slot = None                       # the selected slot (standard)
        self.tool, self.kind, self.brush, self.mirror = "turn", "armour", 1, True
        self.family, self.size, self.tier, self.facing = "thruster", "S", 1, "auto"
        self.cam = scene.Camera(fov=45, near=0.1, far=5000)
        self.yaw, self.pitch, self.dist = 35.0, 25.0, 10.0
        self.target = np.zeros(3, dtype=np.float32)
        self.fingers, self.pinch, self.ghost = {}, None, None
        self.frame_, self.panel_w, self.t = None, 360.0, 0.0
        self.msg, self.msg_t = "", 0.0
        self.active, self.result = True, None
        self.extra = None                      # extra(f): more ImGui windows, drawn after the panel
        self.static, self._cube, self._rev, self._cache = None, None, 0, {}
        self.region = self.pad.region(lambda x, y, w, h: x > self.panel_w, name="shipyard-view",
                                      on_down=self._down, on_move=self._move, on_up=self._up)
        regions = self.pad._regions            # asked before the regions under it (an editor's, a game's)
        regions.insert(0, regions.pop(regions.index(self.region)))
        self.frame_view()

    # ------------------------------------------------------------------ the design
    def _load(self, design):
        sy = _sy()
        if design.get("mode") == "voxel":
            self.mode, self.v, self.d = "voxel", sy.VoxelShip.load(design), None
        else:
            self.mode, self.d, self.v = "standard", copy.deepcopy(design), None
        self._changed()

    def design(self):
        """The design as it stands (a copy: JSON)."""
        return self.v.design() if self.mode == "voxel" else copy.deepcopy(self.d)

    @property
    def cls(self):
        return self.v.cls if self.mode == "voxel" else self.d["class"]

    @property
    def style(self):
        return self.v.style if self.mode == "voxel" else self.d["style"]

    def _changed(self):
        self._rev = getattr(self, "_rev", 0) + 1
        self._cache = {}

    def _cached(self, key, make):
        if key not in self._cache:
            self._cache[key] = make()
        return self._cache[key]

    def stats(self):
        return self._cached("stats", lambda: _sy().stats(self.design()))

    def base_stats(self):
        return self._cached("base", lambda: _sy().stats(self.base))

    def cost(self):
        """What turning the base into the design costs (negative: the player is paid)."""
        return self._cached("cost", lambda: _sy().refit_cost(self.base, self.design()))

    def problems(self):
        r = self.rules

        def make():
            sy = _sy()
            out = sy.validate(self.design())
            owned = {}                       # parts already on the ship being refitted stay allowed
            for _, p in sy.installed(self.base):
                owned[p["id"]] = owned.get(p["id"], 0) + 1
            for where, p in sy.installed(self.design()):
                if owned.get(p["id"], 0) > 0:
                    owned[p["id"]] -= 1
                    continue
                if not sy.era_allows(r.era, p["era"]):
                    out.append({"where": where, "problem": f"{p['name']} needs the {p['era']} era"})
                elif p["tier"] > r.max_tier:
                    out.append({"where": where, "problem": f"{p['name']} is above Mk {r.max_tier}"})
                elif r.unlocked is not None and p["id"] not in r.unlocked:
                    out.append({"where": where, "problem": f"{p['name']} isn't unlocked"})
            if r.credits is not None and self.cost() > r.credits:
                out.append({"where": "credits", "problem": f"the refit costs {self.cost():,}; you have {r.credits:,}"})
            return out
        return self._cached("problems", make)

    def remember(self):
        """Keeps the design as it is for Undo (call before a change)."""
        self.history.append(self.design())
        if len(self.history) > 100:
            self.history.pop(0)
        self.future.clear()

    def undo(self):
        if not self.history:
            return False
        self.future.append(self.design())
        self._load(self.history.pop())
        return True

    def redo(self):
        if not self.future:
            return False
        self.history.append(self.design())
        self._load(self.future.pop())
        return True

    def say(self, text, seconds=4.0):
        self.msg, self.msg_t = text, seconds

    # ------------------------------------------------------------------ changes
    def set_class(self, cls):
        """A new hull: the class's stock loadout (standard) or voxel hull, in the same look."""
        sy = _sy()
        if cls == self.cls:
            return
        self.remember()
        look = dict(style=self.style, trim=self.design().get("trim"), glow=self.design().get("glow"))
        name = self.design().get("name")
        if self.mode == "voxel":
            self._load(sy.VoxelShip.stock(cls, name=name, **look).design())
        else:
            self._load(sy.stock(cls, name=name, **look))
        self.slot = None
        self.frame_view()

    def set_look(self, style=None, trim=None, glow=None):
        """Changes the race's style, the trim colour or the glow. A voxel hull is rebuilt in a new style,
        its parts stamped where its slots are (voxels placed by hand are not kept)."""
        sy = _sy()
        d = self.design()
        style = style or d["style"]
        if style == d["style"] and trim == d.get("trim") and glow == d.get("glow"):
            return
        self.remember()
        if self.mode == "voxel" and style != d["style"]:
            std, _ = sy.standard_from(d)
            std.update(style=style, trim=trim, glow=glow)
            self.v = sy.VoxelShip.from_design(std)
            self.say("The voxel hull was rebuilt in the new style, its parts where its slots are.")
        elif self.mode == "voxel":
            self.v.trim, self.v.glow = trim, glow
        else:
            self.d.update(style=style, trim=trim, glow=glow)
        self._changed()

    def set_mode(self, mode):
        """Converts the ship: standard to voxel stamps each part at its slot; voxel to standard puts the parts
        into slots that fit."""
        sy = _sy()
        if mode == self.mode or mode not in self.rules.modes:
            return
        self.remember()
        if mode == "voxel":
            self._load(sy.VoxelShip.from_design(self.d).design())
        else:
            d, left = sy.standard_from(self.v.design())
            self._load(d)
            if left:
                self.say(f"No slot for: {', '.join(sy.part(p)['name'] for p in left)}.")
        self.slot = None

    def reset(self, to="base"):
        """Back to the ship you started with ("base"), or the class's stock loadout ("stock")."""
        sy = _sy()
        self.remember()
        if to == "stock":
            d = self.design()
            look = dict(style=d["style"], trim=d.get("trim"), glow=d.get("glow"), name=d.get("name"))
            if self.mode == "voxel":
                self._load(sy.VoxelShip.stock(self.cls, **look).design())
            else:
                self._load(sy.stock(self.cls, **look))
        else:
            self._load(copy.deepcopy(self.base))

    def pick_slot(self, sid):
        self.slot = sid

    def choices(self, sid=None):
        """The parts that may go in a slot (the selected one by default) under the rules."""
        r = self.rules
        sid = sid or self.slot
        if self.mode != "standard" or sid is None:
            return []
        return _sy().choices(self.d, sid, era=r.era, unlocked=r.unlocked, max_tier=r.max_tier)

    def fit(self, pid, sid=None):
        """Puts part pid (None: nothing) in a slot (the selected one by default)."""
        sy = _sy()
        sid = sid or self.slot
        if sid is None or self.mode != "standard" or self.d["parts"].get(sid) == pid:
            return False
        if pid is not None and not self.rules.allows(pid) and not self._owned(pid):
            self.say(f"{sy.part(pid)['name']} isn't available.")
            return False
        self.remember()
        self.d = sy.fit(self.d, sid, pid)
        self._changed()
        return True

    def _owned(self, pid):
        """Whether the ship being refitted has this part (so it may go back in)."""
        return any(p["id"] == pid for _, p in _sy().installed(self.base))

    def upgrade(self, sid=None):
        sid = sid or self.slot
        pid = self.d["parts"].get(sid) if self.mode == "standard" and sid else None
        nxt = _sy().upgrade(pid) if pid else None
        if nxt and self.rules.allows(nxt):
            return self.fit(nxt, sid)
        return False

    def allowed_part(self):
        """The part the Part tool stamps (family, size, tier), or None if the rules don't allow it."""
        sy = _sy()
        sizes = sy.FAMILIES[self.family].get("sizes", sy.SIZES)
        size = self.size if self.size in sizes else sizes[0]
        pid = sy.part_id(self.family, size, min(self.tier, self.rules.max_tier))
        return pid if pid in sy.PARTS and self.rules.allows(pid) else None

    def set_tool(self, tool):
        self.tool = tool

    def coat(self, side, kind="armour"):
        """Lays a layer of a voxel kind over one side ("top", "bottom", "port", "starboard", "fore", "aft")."""
        if self.mode != "voxel":
            return 0
        self.remember()
        n = self.v.place(self.v.skin(side), kind)
        self._changed()
        if self.v.left() <= 0:
            self.say("That's the voxel cap.")
        return n

    # ------------------------------------------------------------------ the voxel tools
    def _brush(self, centre, normal):
        """Cells around centre in the plane facing normal, brush wide."""
        r = self.brush - 1
        axes = [i for i in range(3) if not normal[i]]
        out = []
        for a in range(-r, r + 1):
            for b in range(-r, r + 1):
                c = list(centre)
                c[axes[0]] += a
                c[axes[1]] += b
                out.append(tuple(c))
        return out

    def target_at(self, x, y):
        """(hit cell, face normal) under pixel (x, y) in voxel mode, or None."""
        if self.frame_ is None or self.mode != "voxel":
            return None
        o, d = procgen.screen_ray(self.cam, self.frame_, x, y)
        return self.v.ray(o, d)

    def tap(self, x, y):
        """Uses the current tool at pixel (x, y): picks a slot (standard), or places, paints, erases or stamps
        (voxel). True if something changed."""
        if self.mode == "standard":
            sid = self.slot_at(x, y)
            if sid is not None:
                self.slot = sid
            return False
        if self.tool == "turn":
            return False
        hit = self.target_at(x, y)
        if hit is None:
            return False
        cell, normal = hit
        v = self.v
        out = tuple(c + n for c, n in zip(cell, normal))
        if self.tool == "place":
            if self.rules.kinds is not None and self.kind not in self.rules.kinds:
                self.say(f"{self.kind} voxels aren't available.")
                return False
            self.remember()
            n = v.place(self._brush(out, normal), self.kind, mirror=self.mirror)
            if not n and v.left() <= 0:
                self.say("That's the voxel cap: erase something first.")
        elif self.tool == "paint":
            self.remember()
            n = v.paint(self._brush(cell, normal), self.kind, mirror=self.mirror)
        elif self.tool == "erase":
            self.remember()
            k = v.part_at(cell)
            if k is not None:
                v.parts.pop(k)
                n = 1
            else:
                n = v.erase(self._brush(cell, normal), mirror=self.mirror)
        else:
            pid = self.allowed_part()
            if pid is None:
                self.say("That part isn't available.")
                return False
            facing = self.facing
            if facing == "auto":
                slot = _sy().part(pid)["slot"]
                facing = {"engine": "aft", "weapon": "fore", "wings": "fore"}.get(slot) or NORMAL_FACING[normal]
            self.remember()
            try:
                v.add_part(pid, out, facing)
                n = 1
                if self.mirror and abs(out[0] - v.mirror_cell(out)[0]) > 1:
                    mf = {"port": "starboard", "starboard": "port"}.get(facing, facing)
                    try:
                        v.add_part(pid, v.mirror_cell(out), mf)
                        n = 2
                    except ValueError:
                        pass
            except ValueError as e:
                self.history.pop()
                self.say(str(e))
                return False
        if not n:
            self.history.pop()
            return False
        self._changed()
        return True

    # ------------------------------------------------------------------ the view
    def frame_view(self):
        """Points the camera at the whole ship."""
        sy = _sy()
        g = sy.geometry(self.cls, self.style)
        self.target = np.zeros(3, dtype=np.float32)
        self.dist = max(6.0, g["L"] * 1.6 + g["R"] * 4)
        if "habring" in sy.fleet.SHIPS[self.cls]["extras"]:
            self.dist *= 1.5

    def slot_at(self, x, y):
        """The slot whose marker is nearest pixel (x, y) (within reach), or None."""
        if self.frame_ is None or self.mode != "standard":
            return None
        best, bd = None, 30.0 * self.pad.scale
        for sid, at in self._slot_points().items():
            p = procgen.project(self.cam, self.frame_, at)
            if p is not None and math.hypot(p[0] - x, p[1] - y) < bd:
                best, bd = sid, math.hypot(p[0] - x, p[1] - y)
        return best

    def _slot_points(self):
        def make():
            frames = _sy().slot_frames(self.cls, self.style, self.d.get("seed", 0))
            return {sid: np.asarray(at, dtype=np.float32) for sid, (at, _) in frames.items()}
        return self._cached("slots", make)

    def _model(self):
        sy = _sy()
        if self.static is not None and self.static[0] == self._rev:
            return self.static[1]
        if self.static is not None:
            for _, mesh in self.static[1].meshes:
                mesh.delete()
        m = sy.build(self.design())
        st = procgen.Static(m)
        self.static = (self._rev, st)
        return st

    def draw_view(self, f):
        r = procgen.renderer()
        cam = self.cam
        h, p = math.radians(self.yaw), math.radians(self.pitch)
        back = np.array((math.sin(h) * math.cos(p), math.sin(p), math.cos(h) * math.cos(p)), dtype=np.float32)
        # the ship sits in the middle of the view right of the panel: look a little to its left
        right = np.array((math.cos(h), 0.0, -math.sin(h)), dtype=np.float32)
        half = math.tan(math.radians(cam.fov) / 2) * self.dist
        shift = right * (self.panel_w / 2 / max(1.0, f.height)) * 2 * half
        cam.target = self.target - shift
        cam.position = cam.target + back * self.dist
        cam.far = max(500.0, self.dist * 6)
        L = r.lights
        L.sun_dir, L.sun, L.ambient = (-0.4, -0.8, -0.45), (0.85, 0.84, 0.8), (0.42, 0.44, 0.5)
        L.fog, L.fog_near, L.fog_far = (0.05, 0.06, 0.09), 0.0, 0.0
        L.points = []
        scene.clear((0.05, 0.06, 0.09, 1))
        r.begin(cam, f)
        if self._cube is None:
            self._cube = scene.Mesh.cube(1.0)
        self._model().draw(r)
        if self.mode == "standard":                # slot markers, seen through the hull
            from andopy_gui.gl import gles
            gles.glDisable(gles.GL_DEPTH_TEST)
            g = _sy().geometry(self.cls, self.style)
            k = max(0.2, g["R"] * 0.12)
            for sid, at in self._slot_points().items():
                typ = sid.rstrip("0123456789")
                c = SLOT_COLOURS.get(typ, (1, 1, 1))
                sel = sid == self.slot
                empty = not self.d["parts"].get(sid)
                s = k * (1.6 + 0.3 * math.sin(self.t * 6) if sel else (0.7 if empty else 1.0))
                tint = c if not empty else tuple(v * 0.5 for v in c)
                r.draw(self._cube, scene.translate(*at) @ scene.scale(s), None, tint, glow=1.0 if sel else 0.6)
            gles.glEnable(gles.GL_DEPTH_TEST)
        elif self.ghost is not None:
            vs = self.v.vs
            for cell in self.ghost[0]:
                at = self.v.centre(cell)
                r.draw(self._cube, scene.translate(*at) @ scene.scale(vs * 1.02), None, self.ghost[1], glow=0.9)
        r.end()

    def _ghost(self, x, y):
        """What the tool would change under (x, y): ([cells], colour), for the view while a finger is down."""
        hit = self.target_at(x, y) if self.tool != "turn" else None
        if hit is None:
            return None
        cell, normal = hit
        out = tuple(c + n for c, n in zip(cell, normal))
        if self.tool == "place":
            return self._brush(out, normal), (0.4, 1.0, 0.5)
        if self.tool == "part":
            return [out], (0.4, 0.8, 1.0)
        return self._brush(cell, normal), (1.0, 0.35, 0.3) if self.tool == "erase" else (1.0, 0.85, 0.3)

    # ------------------------------------------------------------------ fingers and keys
    def _down(self, f):
        self.fingers[f.id] = f
        if len(self.fingers) == 2:
            a, b = list(self.fingers.values())
            self.pinch = (math.hypot(a.x - b.x, a.y - b.y) or 1.0, (a.x + b.x) / 2, (a.y + b.y) / 2)
            self.ghost = None
        elif len(self.fingers) == 1 and self.mode == "voxel":
            self.ghost = self._ghost(f.x, f.y)

    def _move(self, f):
        s = self.pad.scale
        if len(self.fingers) >= 2 and self.pinch:
            a, b = list(self.fingers.values())[:2]
            dist = math.hypot(a.x - b.x, a.y - b.y) or 1.0
            mx, my = (a.x + b.x) / 2, (a.y + b.y) / 2
            self.dist = max(2.0, min(3000.0, self.dist * self.pinch[0] / dist))
            self.yaw -= (mx - self.pinch[1]) / s * 0.35
            self.pitch = max(-85.0, min(85.0, self.pitch + (my - self.pinch[2]) / s * 0.3))
            self.pinch = (dist, mx, my)
        elif len(self.fingers) == 1:
            if self.tool == "turn" or self.mode == "standard" or math.hypot(f.dx, f.dy) > 12 * s:
                self.ghost = None
                self.yaw -= (f.x - f._px) / s * 0.35
                self.pitch = max(-85.0, min(85.0, self.pitch + (f.y - f._py) / s * 0.3))

    def _up(self, f):
        self.fingers.pop(f.id, None)
        if len(self.fingers) < 2:
            self.pinch = None
        self.ghost = None
        if not f.cancelled and math.hypot(f.dx, f.dy) < 12 * self.pad.scale and f.duration < 0.8:
            self.tap(f.x, f.y)

    def _keys(self, dt):
        k = self.keys
        if imgui.get_io().want_capture_keyboard:
            return
        self.yaw += (k.any("q", "left") - k.any("e", "right")) * 90 * dt
        self.pitch = max(-85.0, min(85.0, self.pitch + (k.any("w", "up") - k.any("s", "down")) * 60 * dt))
        if k.wheel and not imgui.get_io().want_capture_mouse:
            self.dist = max(2.0, min(3000.0, self.dist * (0.88 ** k.wheel)))
        ctrl = k.any("control_l", "control_r")
        if ctrl and k.tap("z"):
            self.undo()
        if ctrl and k.tap("y"):
            self.redo()
        if self.mode == "voxel" and not ctrl:
            for n, tool in enumerate(TOOLS, 1):
                if k.tap(str(n)):
                    self.tool = tool

    # ------------------------------------------------------------------ the panel
    def panel(self, f):
        s = self.pad.scale
        self.panel_w = min(f.width * 0.6, max(f.width * 0.34, 340.0 * s))
        imgui.set_next_window_pos((0, 0), imgui.Cond_.always)
        imgui.set_next_window_size((self.panel_w, f.height), imgui.Cond_.always)
        imgui.begin(self.title, None, imgui.WindowFlags_.no_move | imgui.WindowFlags_.no_resize
                    | imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_saved_settings)
        imgui.push_item_width(-max(90.0 * s, self.panel_w * 0.32))
        self.buttons()
        if self.msg_t > 0:
            imgui.text_wrapped(self.msg)
        self.hull_fields()
        self.stat_fields()
        if self.mode == "standard":
            self.slot_fields()
        else:
            self.voxel_fields()
        imgui.pop_item_width()
        imgui.end()

    def buttons(self):
        r = self.rules
        bad = bool(self.problems())
        if r.credits is not None:
            cost = self.cost()
            imgui.text(f"Credits {r.credits:,}   " + (f"refit {cost:,}" if cost >= 0 else f"you get {-cost:,}"))
        imgui.begin_disabled(bad)
        if imgui.button("Buy" if r.credits is not None else "Done"):
            self.finish(True)
        imgui.end_disabled()
        imgui.same_line()
        if imgui.button("Cancel"):
            self.finish(False)
        imgui.same_line()
        imgui.begin_disabled(not self.history)
        if imgui.button("Undo"):
            self.undo()
        imgui.end_disabled()
        imgui.same_line()
        imgui.begin_disabled(not self.future)
        if imgui.button("Redo"):
            self.redo()
        imgui.end_disabled()
        imgui.same_line()
        if imgui.button("Reset"):
            self.reset("base")
        if imgui.is_item_hovered():
            imgui.set_tooltip("Back to the ship you started with")

    def hull_fields(self):
        sy = _sy()
        r = self.rules
        imgui.separator_text("Hull")
        d = self.design()
        changed, name = imgui.input_text("Name", d.get("name") or "")
        if changed:
            if self.mode == "voxel":
                self.v.name = name
            else:
                self.d["name"] = name
            self._changed()
        classes = r.classes or sy.CLASSES
        if len(classes) > 1:
            changed, cls = _combo("Class", self.cls, classes, [f"{c} ({sy.CLASS_SIZE[c]})" for c in classes])
            if changed:
                self.set_class(cls)
        else:
            imgui.text(f"Class: {self.cls} ({sy.CLASS_SIZE[self.cls]})")
        style, trim, glow = d["style"], d.get("trim"), d.get("glow")
        if r.restyle:
            changed, style = _combo("Style", style, sy.fleet.STYLE_NAMES)
            if changed:
                self.set_look(style, trim, glow)
        changed, t = _combo("Trim", trim or "none", ["none"] + sy.fleet.TRIMS)
        if changed:
            self.set_look(style, None if t == "none" else t, glow)
        changed, gl = _combo("Glow", glow or "auto", ["auto"] + sy.fleet.GLOWS)
        if changed:
            self.set_look(style, trim, None if gl == "auto" else gl)
        if len(r.modes) > 1:
            for k, mode in enumerate(r.modes):
                if k:
                    imgui.same_line()
                if imgui.radio_button(mode.title(), self.mode == mode):
                    self.set_mode(mode)

    def stat_fields(self):
        s, b = self.stats(), self.base_stats()
        imgui.separator_text("Stats")
        for k, (key, more) in enumerate(SHOWN):
            if k % 2:
                imgui.same_line(self.panel_w * 0.5)
            val, was = s[key], b[key]
            label = LABELS.get(key, key.title())
            imgui.text(f"{label} {val:,}" if isinstance(val, int) else f"{label} {val:,.1f}")
            if val != was:
                imgui.same_line()
                up = val > was
                imgui.text_colored(GOOD if up == more else BAD, f"{'+' if up else ''}{val - was:,.4g}")
        p = s["power"]
        frac = p["use"] / p["supply"] if p["supply"] else 1.0
        imgui.push_style_color(imgui.Col_.plot_histogram, (0.9, 0.3, 0.25, 1.0) if frac > 1 else (0.35, 0.75, 0.4, 1))
        imgui.progress_bar(min(1.0, frac), (-1, 0), f"power {p['use']:g} / {p['supply']:g}")
        imgui.pop_style_color()
        if "voxels" in s:
            frac = s["voxels"] / s["cap"]
            imgui.push_style_color(imgui.Col_.plot_histogram, (0.9, 0.3, 0.25, 1.0) if frac > 1 else (0.4, 0.6, 0.9, 1))
            imgui.progress_bar(min(1.0, frac), (-1, 0), f"voxels {s['voxels']:,} / {s['cap']:,}")
            imgui.pop_style_color()
        if s["weapons"]:
            kinds = sorted({w["damage_type"] for w in s["weapons"]})
            imgui.text_disabled(f"{len(s['weapons'])} weapons: {', '.join(kinds)}")
        for p in self.problems():
            imgui.text_colored(BAD, f"! {p['problem']}")

    def _part_line(self, p):
        st = p["stats"]
        bits = [f"{k} {v:g}" for k, v in st.items() if k not in ("rate", "range", "point_defence")]
        if p["power"]:
            bits.append(f"uses {p['power']:g}")
        return f"{', '.join(bits)}; {p['mass']:g} t; {p['cost']:,} cr"

    def slot_fields(self):
        sy = _sy()
        imgui.separator_text("Slots (tap one, here or on the ship)")
        for s in sy.slots(self.d):
            pid = s["part"]
            label = f"{s['id']:<9} {sy.part(pid)['name'] if pid else '(empty)'}##{s['id']}"
            c = SLOT_COLOURS.get(s["type"], (1, 1, 1))
            imgui.push_style_color(imgui.Col_.text, (*c, 1.0) if pid else (c[0] * 0.6, c[1] * 0.6, c[2] * 0.6, 1.0))
            if imgui.selectable(label, s["id"] == self.slot):
                self.slot = s["id"]
            imgui.pop_style_color()
        if self.slot is None:
            return
        slot = next(s for s in sy.slots(self.d) if s["id"] == self.slot)
        imgui.separator_text(f"{self.slot}: {slot['size']} {slot['type']}")
        if imgui.button("Upgrade"):
            if not self.upgrade():
                self.say("No better part is available for that slot.")
        imgui.same_line()
        if imgui.button("Empty"):
            self.fit(None)
        here = self.d["parts"].get(self.slot)
        for p in self.choices():
            if imgui.selectable(f"{p['name']}##{p['id']}", p["id"] == here):
                self.fit(p["id"])
            if imgui.is_item_hovered():
                tip = [p["doc"], self._part_line(p)]
                diff = sy.compare(self.d, sy.fit(self.d, self.slot, p["id"]))
                tip += [f"{k}: {a:,.4g} -> {b:,.4g}" for k, (a, b, _) in diff.items()]
                imgui.set_tooltip("\n".join(tip))
            imgui.text_disabled("   " + self._part_line(p))

    def voxel_fields(self):
        sy = _sy()
        imgui.separator_text("Tools")
        for k, tool in enumerate(TOOLS):
            if k:
                imgui.same_line()
            if imgui.radio_button(tool.title(), self.tool == tool):
                self.tool = tool
        _, self.mirror = imgui.checkbox("Mirror", self.mirror)
        imgui.same_line()
        imgui.set_next_item_width(self.panel_w * 0.35)
        _, self.brush = imgui.slider_int("Brush", self.brush, 1, 3)
        kinds = self.rules.kinds or sy.PAINT
        _, self.kind = _combo("Voxel", self.kind, kinds)
        imgui.text("Coat in armour:")
        for side in ("top", "bottom", "port", "starboard"):
            imgui.same_line()
            if imgui.small_button(side):
                self.coat(side)
        imgui.separator_text("Part to stamp")
        families = [f for f in sy.FAMILY_NAMES]
        changed, self.family = _combo("Part", self.family, families, [sy.FAMILIES[f]["name"] for f in families])
        if changed:
            self.tool = "part"
        _, self.size = _combo("Size", self.size, sy.SIZES)
        tiers = list(range(1, self.rules.max_tier + 1))
        _, self.tier = _combo("Tier", min(self.tier, self.rules.max_tier), tiers, [sy.TIER_NAMES[t] for t in tiers])
        _, self.facing = _combo("Facing", self.facing, ["auto"] + list(sy.FACINGS))
        pid = self.allowed_part()
        if pid:
            imgui.text_disabled(self._part_line(sy.part(pid)))
        else:
            imgui.text_colored(BAD, "Not available")
        parts = self.v.parts
        if parts:
            imgui.separator_text(f"Stamped parts ({len(parts)})")
            for k, p in enumerate(list(parts)):
                imgui.text(f"{sy.part(p['part'])['name']}, {p['facing']}")
                imgui.same_line()
                if imgui.small_button(f"x##p{k}"):
                    self.remember()
                    self.v.parts.pop(k)
                    self._changed()
                    break

    def overlay(self, f):
        """A hint at the bottom of the view."""
        s = self.pad.scale
        imgui.set_next_window_pos((self.panel_w + 10 * s, f.height - 10 * s), imgui.Cond_.always, (0.0, 1.0))
        imgui.set_next_window_bg_alpha(0.45)
        imgui.begin("##shiphint", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings | imgui.WindowFlags_.no_inputs)
        if self.mode == "standard":
            imgui.text("Drag to turn, pinch or wheel to zoom; tap a coloured marker to pick its slot")
        else:
            imgui.text(f"{self.tool.title()}: " + {"turn": "drag to turn the ship",
                                                    "place": f"tap to add {self.kind}",
                                                    "paint": f"tap to paint {self.kind}",
                                                    "erase": "tap to erase voxels or a part",
                                                    "part": "tap to stamp the part"}[self.tool]
                       + "   (two fingers turn and zoom)")
        imgui.end()

    # ------------------------------------------------------------------ frames
    def finish(self, ok):
        """Done/Buy (ok) or Cancel: calls on_done and stops."""
        if ok and self.problems():
            return False
        self.result = (self.design(), self.cost()) if ok else (None, 0)
        self.active = False
        self.region.enabled = False
        self.pad.remove(self.region)
        if self.static is not None:
            for _, mesh in self.static[1].meshes:
                mesh.delete()
            self.static = None
        if self.on_done is not None:
            self.on_done(*self.result)
        return True

    def frame(self, f):
        """Draws one frame (the view, the panel); False once the designer is done."""
        if not self.active:
            return False
        self.frame_ = f
        dt = min(f.dt, 0.05)
        self.t += dt
        self.msg_t -= dt
        self._keys(dt)
        self.draw_view(f)
        self.ui.new_frame(f)
        self.panel(f)
        self.overlay(f)
        if self.extra is not None:
            self.extra(f)
        self.ui.render()
        self.keys.end_frame()
        return self.active
