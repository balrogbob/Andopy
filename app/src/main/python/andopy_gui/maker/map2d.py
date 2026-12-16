"""A 2D view of a factory level: the level seen from above as sprites (procibattle.sprites2d), for
building and running the works like a top-down factory game.

M (or the 2D button) switches between the 3D view and this one in a first or third person level that
has a factory (game.json "factory": "build", or belts and machines placed in it). With "factory":
{"view": "2d"} the levels start in it.

On the map, +x is to the right and +z down (north, a piece's first direction, points down the screen).
The ground is the level's walkable floor (lighter where it's higher), and on it the belts with what
they carry, rails, carts, machines (lit, working or idle), rocks as they're mined, herbs, fields and
their crops, farm animals and crafting stations, all from sprite sheets drawn in the background the
first time and kept on disk; people, foes and things to pick up are marks. You are the white arrow.

The left thumb (WASD) walks, up the screen and across it. Tap the ground to walk there, and a rock,
animal or person to go and USE it. Building (G): tap a tile to put the chosen piece there, facing the
way Turn (T) sets; tap a piece to pick it, then Take up (X) takes it away. Tap a machine to see what it
holds, from anywhere on the map. Drag to look round the map (Centre brings it back), pinch or the mouse
wheel (or + and -) to zoom.

Scripts: game.map2d.on, game.map2d.set(True), game.map2d.zoom, game.map2d.sheets (procgen.Sheets2D).
"""

import math

import numpy as np

from andopy_gui import imgui, procgen
from procibattle import factory as F

PPM = 28                  # sheet pixels a metre (a tile)
ARROWS = ("down", "right", "up", "left")      # where each direction points on the map
MARKS = {"npc": (1.0, 0.82, 0.3), "enemy": (0.95, 0.25, 0.2), "pickup": (0.5, 0.95, 0.5),
         "chest": (0.85, 0.65, 0.3), "exit": (0.4, 0.85, 1.0), "unit": (0.95, 0.4, 0.3)}
CART_ROWS = ["idle", "half", "full"]
NEW_GROUND = 400          # floor lookups a frame, at most


def settings(project):
    from andopy_gui.maker import factory as works_mod
    return works_mod.settings(project)


def _column(sheet, yaw):
    """The sheet column nearest a heading: column azimuth a shows a thing turned by -a."""
    cols = sheet.info["columns"]
    want = (-yaw) % 360.0
    return min(range(len(cols)), key=lambda k: abs((cols[k]["azimuth"] - want + 180.0) % 360.0 - 180.0))


class Map2D:
    """The 2D view of the game's level (see the module doc)."""

    def __init__(self, game):
        self.game = game
        self.on = False
        self.zoom = 1.0
        self.pan = [0.0, 0.0]          # metres from the player to the middle of the screen
        self.sheets = procgen.Sheets2D("topdown", PPM)
        self.ground = {}               # (x, z) -> floor height, or None where there's no floor
        self.goal = None               # (x, z) to walk to, or None
        self.goal_thing = None         # and what to USE there
        self.fingers = {}
        self.owner = None
        self.size = (1.0, 1.0)

    # ------------------------------------------------------------------ on and off
    def available(self):
        g = self.game
        if g.project.mode not in ("first_person", "third_person") or g.works is None:
            return False
        return bool(g.works.can_build() or g.works.factory.pieces or settings(g.project).get("view") == "2d")

    def enter_level(self):
        self.ground, self.goal, self.goal_thing, self.pan = {}, None, None, [0.0, 0.0]
        want = self.on or settings(self.game.project).get("view") == "2d"
        self.set(want and self.available())

    def set(self, on):
        g = self.game
        on = bool(on) and self.available()
        if on == self.on:
            return
        self.on = on
        look = getattr(g.mode, "look", None)
        if look is not None:
            look.enabled = not on            # the right thumb's drag: the map's own, while it's shown
        if on:
            self.owner = g.pad.on_touch(down=self._down, move=self._move, up=self._up, name="map2d",
                                        claim=lambda f: self.on and g.state == "play")
        else:
            self.leave()
        g.works.aim = None
        self.goal = self.goal_thing = None

    def leave(self):
        if self.owner is not None:
            self.game.pad.remove(self.owner)
            self.owner = None
        self.fingers = {}

    # ------------------------------------------------------------------ the screen and the grid
    def tile_px(self):
        return PPM * self.zoom * self.game.pad.scale

    def centre(self):
        p = self.game.player.pos
        return float(p[0]) + self.pan[0], float(p[2]) + self.pan[1]

    def to_screen(self, x, z):
        t, (cx, cz) = self.tile_px(), self.centre()
        return self.size[0] / 2 + (x - cx) * t, self.size[1] / 2 + (z - cz) * t

    def to_world(self, sx, sy):
        t, (cx, cz) = self.tile_px(), self.centre()
        return cx + (sx - self.size[0] / 2) / t, cz + (sy - self.size[1] / 2) / t

    def floor_at(self, x, z, budget):
        """The floor height of tile (x, z) (None: no floor), looked up once; budget: [lookups left]."""
        key = (x, z)
        if key not in self.ground:
            if budget[0] <= 0:
                return False
            budget[0] -= 1
            q = self.game.level.floor(np.array((x + 0.5, float(self.game.player.pos[1]) + 0.5, z + 0.5),
                                               dtype=np.float32), radius=0.7)
            self.ground[key] = None if q is None else float(q[1])
        return self.ground[key]

    # ------------------------------------------------------------------ touch
    def _down(self, f):
        self.fingers[f.id] = f

    def _move(self, f):
        if len(self.fingers) == 2:
            a, b = self.fingers.values()
            now = math.hypot(a.x - b.x, a.y - b.y)
            o = b if f is a else a
            before = math.hypot(f._px - o.x, f._py - o.y)
            if now > 1 and before > 1:
                self.zoom = min(4.0, max(0.35, self.zoom * now / before))
        elif math.hypot(f.dx, f.dy) > 12 * self.game.pad.scale:
            t = self.tile_px()
            self.pan[0] -= (f.x - f._px) / t
            self.pan[1] -= (f.y - f._py) / t

    def _up(self, f):
        self.fingers.pop(f.id, None)
        if math.hypot(f.dx, f.dy) <= 12 * self.game.pad.scale and not self.fingers:
            self.tap(f.x, f.y)

    def tap(self, sx, sy):
        """A tap on the map at screen point (sx, sy): build, pick, open or walk (see the module doc)."""
        g, works = self.game, self.game.works
        wx, wz = self.to_world(sx, sy)
        x, z = int(math.floor(wx)), int(math.floor(wz))
        p = works.factory.at(x, z)
        if works.building:
            works.aim = (x, z)
            if p is None or works.choice == "cart":
                if works.fits(works.choice, *works.target()):
                    works.build()
                else:
                    g.say("Something's in the way." if p is not None or works.choice != "cart" else
                          "A cart goes on a rail with no cart on it.", 1.5)
            return
        if p is not None and p in works.machines:
            works.menu = works.machines[p]
            return
        thing = self.thing_at(wx, wz)
        if thing is not None and thing.usable:
            self.goal, self.goal_thing = (float(thing.pos[0]), float(thing.pos[2])), thing
            return
        self.goal, self.goal_thing = (wx, wz), None

    def thing_at(self, wx, wz, within=0.8):
        best, bd = None, within
        for e in self.game.entities:
            if not (e.alive and e.visible) or e.kind in ("machine", "belt", "rail", "start", "light"):
                continue
            d = math.hypot(float(e.pos[0]) - wx, float(e.pos[2]) - wz)
            if d < max(bd, getattr(e, "radius", 0.0) or 0.0):
                best, bd = e, d
        return best

    # ------------------------------------------------------------------ each step (in place of the mode's)
    def step(self, dt):
        g, p, mode, k = self.game, self.game.player, self.game.mode, self.game.keys
        if k.wheel:
            self.zoom = min(4.0, max(0.35, self.zoom * (1.15 ** k.wheel)))
        if k.any("plus", "equal", "kp_add"):
            self.zoom = min(4.0, self.zoom * (1 + dt))
        if k.any("minus", "kp_subtract"):
            self.zoom = max(0.35, self.zoom * (1 - dt))
        riding = g.works.riding is not None
        d = None if riding else mode.walk(180.0, dt)      # heading 180: the stick's up is up the screen
        if d is not None:
            self.goal = self.goal_thing = None
            p.yaw = math.degrees(math.atan2(float(d[0]), float(d[2])))
            self.pan = [0.0, 0.0]
        elif self.goal is not None and not riding:
            self._walk_to(dt)
        mode.actions(dt)

    def _walk_to(self, dt):
        g, p = self.game, self.game.player
        e = self.goal_thing
        if e is not None and (not e.alive or p.distance(e) < e.reach * 0.8):
            self.goal = self.goal_thing = None
            if e.alive:
                g._safe(e.use, p)
            return
        dx, dz = self.goal[0] - float(p.pos[0]), self.goal[1] - float(p.pos[2])
        dist = math.hypot(dx, dz)
        if dist < 0.25:
            self.goal = None
            return
        speed = float(g.project.player.get("speed", 4.5))
        step = min(dist, speed * dt)
        before = p.pos.copy()
        p.pos = g.mode.push_out(g.level.walk(p.pos, np.array((dx / dist * step, 0.0, dz / dist * step),
                                                              dtype=np.float32)))
        p.yaw = math.degrees(math.atan2(dx, dz))
        self.pan = [0.0, 0.0]
        if float(np.linalg.norm(p.pos[[0, 2]] - before[[0, 2]])) < step * 0.2:
            self.goal = self.goal_thing = None       # walked into something

    # ------------------------------------------------------------------ drawing
    def clear_colour(self):
        lv = self.game.level
        return (0.05, 0.06, 0.05, 1) if lv.outdoor else (0.04, 0.04, 0.05, 1)

    def sheet(self, asset, variant, rows=None, directions=None):
        return self.sheets.get(asset, variant, rows, directions)

    def draw(self, f):
        """The map, under the HUD's windows (call between ui.new_frame and the windows)."""
        g, works = self.game, self.game.works
        self.size = (f.width, f.height)
        dl = imgui.get_background_draw_list()
        t = self.tile_px()
        k = t / PPM
        x0, z0 = (int(math.floor(v)) for v in self.to_world(0, 0))
        x1, z1 = (int(math.floor(v)) + 1 for v in self.to_world(f.width, f.height))
        py = float(g.player.pos[1])
        outdoor = g.level.outdoor
        budget = [NEW_GROUND]
        for x in range(x0, x1 + 1):                  # the floor
            for z in range(z0, z1 + 1):
                y = self.floor_at(x, z, budget)
                if y is False:                       # not looked up yet
                    continue
                if y is None:                        # walls, buildings, the level's edge
                    a, b = self.to_screen(x, z), self.to_screen(x + 1, z + 1)
                    dl.add_rect_filled(a, b, imgui.color_u32(0.11, 0.11, 0.12, 1))
                    continue
                h = max(-0.12, min(0.12, (y - py) * 0.03))
                v = 0.025 * (((x * 7 + z * 13) % 3) - 1)
                col = (0.22 + h + v, 0.33 + h + v, 0.17 + h, 1) if outdoor else (0.3 + h + v, 0.29 + h + v, 0.27 + h, 1)
                a, b = self.to_screen(x, z), self.to_screen(x + 1, z + 1)
                dl.add_rect_filled(a, b, imgui.color_u32(*col))
        fac = works.factory

        def seen(x, z, r=2.0):
            return x0 - r <= x <= x1 + r and z0 - r <= z <= z1 + r

        under = {t2 for p in fac.pieces if p.kind == "drill" for t2 in p.tiles()}
        rocks = set()                                 # the ore round a rock entity is drawn as the rock
        for e in g.entities:
            if e.kind == "rock":
                rx, rz = works.tile(e.pos)
                rocks.update((rx + i, rz + j) for i in (-1, 0, 1) for j in (-1, 0, 1))
        for (x, z), src in fac.deposits.items():     # ore with no rock entity (a block world's, or a script's)
            if (x, z) in rocks or (x, z) in under or not seen(x, z):
                continue
            sh = self.sheet("work/rock", src, ["idle"])
            if sh is not None:
                sx, sy = self.to_screen(x + 0.5, z + 0.5)
                sh.draw(dl, "idle", sx, sy, k * 0.7, column=(x * 3 + z) % 4)
        for e in g.entities:                          # fields first, then what stands on the ground
            if e.kind == "plot" and e.alive and e.visible and seen(e.pos[0], e.pos[2], 4):
                self._plot(dl, e, k)
        for p in fac.pieces:
            cx, cz = p.centre()
            if not seen(cx, cz):
                continue
            sx, sy = self.to_screen(cx, cz)
            if p.kind == "rail":
                shape, d = fac.rail_shape(p)
                sh = self.sheet("factory/rail", "rail")
                row = "idle" if shape == "straight" else "corner"
            elif p.belt:
                sh = self.sheet("factory/belt", p.kind)
                shape = fac.shape(p)
                row = ("work" if p.items else "idle") if shape == "straight" else \
                    ("work_" if p.items else "") + shape
                d = p.dir
            else:
                continue
            if sh is None:
                self._box(dl, p, (0.2, 0.2, 0.22, 1))
                continue
            sh.draw(dl, row, sx, sy, k, column=(4 - d) % 4, frame=sh.frame_at(row, works.time))
        for name, p, s in fac.items():
            cx, cz = p.centre()
            if seen(cx, cz):
                lx, lz = F.path_point(fac.shape(p), s)
                (fx, fz), (lx_, lz_) = F.DIRS[p.dir], F.DIRS[F.turn(p.dir, 1)]
                self._icon(dl, name, cx + lx * lx_ + lz * fx, cz + lx * lz_ + lz * fz, 0.4 * t)
        things = sorted((e for e in g.entities if e.alive and e.visible and seen(e.pos[0], e.pos[2])),
                        key=lambda e: float(e.pos[2]))
        for e in things:
            self._thing(dl, e, k)
        for p in fac.pieces:
            if p.belt or p.kind == "rail" or not seen(*p.centre()):
                continue
            sh = self.sheet("factory/machine", p.kind)
            if sh is None:
                self._box(dl, p, (0.45, 0.42, 0.38, 1))
                continue
            lit = p.busy or bool(p.inbox)
            row = "work" if p.busy and sh.has("work") else "unlit" if not lit and sh.has("unlit") else "idle"
            sx, sy = self.to_screen(*p.centre())
            m = works.machines.get(p)
            tint = imgui.color_u32(1.0, 0.55, 0.55, 1) if m is not None and m.flash > 0 else 0xFFFFFFFF
            sh.draw(dl, row, sx, sy, k, column=(4 - p.dir) % 4, frame=sh.frame_at(row, works.time), tint=tint)
        for c in fac.carts:
            x, z, yaw = c.position()
            if not seen(x, z):
                continue
            sh = self.sheet("factory/cart", "cart", CART_ROWS, [("r0", 0.0)])
            load = c.load_count() / max(1, c.capacity)
            row = "idle" if load <= 0 else "half" if load < 0.6 else "full"
            if sh is not None:
                sh.draw_turned(dl, row, *self.to_screen(x, z), k, -yaw)
        self._player(dl, t)
        if works.building:
            self._ghost(dl, k)
        if self.goal is not None:
            gx, gy = self.to_screen(*self.goal)
            dl.add_circle((gx, gy), 0.3 * t, imgui.color_u32(1, 1, 1, 0.6), 16, 2.0)
        done, asked = self.sheets.progress
        if done < asked:
            dl.add_text((10, f.height - 24), imgui.color_u32(1, 1, 1, 0.7),
                        f"Drawing sprites {done}/{asked}...")

    def _box(self, dl, p, col):
        a, b = self.to_screen(p.x, p.z), self.to_screen(p.x + p.size[0], p.z + p.size[1])
        dl.add_rect_filled(a, b, imgui.color_u32(*col))

    def _icon(self, dl, name, x, z, size):
        icons = getattr(self, "_icons", None)
        if icons is None:
            from procibattle import work as W
            img, where = W.icon_sheet(24)
            icons = self._icons = (procgen.Sheet2D(img, {"cell": [24, 24], "anchor": [12, 12], "animations": {}}),
                                   where, img.shape[1], img.shape[0])
        sh, where, w, h = icons
        if name not in where:
            return
        ix, iy, iw, ih = where[name]
        sx, sy = self.to_screen(x, z)
        r = size / 2
        dl.add_image(sh.texture.id, (sx - r, sy - r), (sx + r, sy + r), (ix / w, 1 - iy / h),
                     ((ix + iw) / w, 1 - (iy + ih) / h))

    def _plot(self, dl, e, k):
        model = e.model or {}
        sh = self.sheet(model.get("asset", "work/field"), model.get("variant") or "field")
        sx, sy = self.to_screen(float(e.pos[0]), float(e.pos[2]))
        if sh is not None:
            row = "wet" if getattr(e, "wet", False) and sh.has("wet") else "idle"
            sh.draw(dl, row, sx, sy, k * e.scale, column=_column(sh, e.yaw))
        for n, c in enumerate(e.cells):
            st = e.stage(c)
            if st is None:
                continue
            crop = self.sheet("work/crop", c["crop"])
            if crop is not None:
                row = "idle" if st == "ripe" or not crop.has(st) else st
                x, _, z = (float(v) for v in e.cell_pos(n))
                crop.draw(dl, row, *self.to_screen(x, z), k * e.scale, column=n % 4)

    def _thing(self, dl, e, k):
        model = getattr(e, "model", None) or {}
        asset = model.get("asset", "")
        sx, sy = self.to_screen(float(e.pos[0]), float(e.pos[2]))
        if e.kind in ("rock", "herb", "animal", "station") and asset.startswith("work/"):
            sh = self.sheet(asset, model.get("variant"))
            if sh is None:
                dl.add_circle_filled((sx, sy), 0.3 * k * PPM, imgui.color_u32(0.5, 0.5, 0.5, 0.8))
                return
            row, frame = "idle", 0
            if e.kind in ("rock", "herb"):
                stage = getattr(e, "stage", "whole")
                row = {"cracked": "cracked", "rubble": "picked" if e.kind == "herb" else "rubble"}.get(stage, "idle")
            elif e.kind == "animal":
                young = bool(e.props.get("young", False))
                clip = e.clip if e.clip in ("idle", "walk") else "idle"
                pre = "young" if young else "shorn" if getattr(e, "shorn", False) else ""
                row = (pre if clip == "idle" else f"{clip}_{pre}") if pre else e.clip
                frame = None
            elif e.kind == "station":
                from procibattle import work as W
                lit = e.props.get("lit")
                lit = W.STATIONS[e.station][2] if lit is None and e.station in W.STATIONS else lit
                row = "work" if getattr(e, "busy", False) else "idle"
                if not lit and sh.has("unlit"):
                    row = "unlit"
                frame = None
            if not sh.has(row):
                row = "idle"
            if frame is None:
                frame = sh.frame_at(row, e.t)
            tint = imgui.color_u32(1.0, 0.55, 0.55, 1) if e.flash > 0 else 0xFFFFFFFF
            sh.draw(dl, row, sx, sy, k * e.scale, column=_column(sh, e.yaw), frame=frame, tint=tint)
            return
        col = MARKS.get(e.kind)
        if e.kind == "unit" and getattr(e, "team", None) == "blue":
            col = (0.35, 0.6, 1.0)
        if col is None:
            return
        r = 0.28 * k * PPM
        dl.add_circle_filled((sx, sy), r, imgui.color_u32(*col, 0.95))
        dl.add_circle((sx, sy), r, imgui.color_u32(0, 0, 0, 0.6), 12, 1.5)

    def _player(self, dl, t):
        p = self.game.player
        sx, sy = self.to_screen(float(p.pos[0]), float(p.pos[2]))
        a = math.radians(p.yaw)
        fx, fy = math.sin(a), math.cos(a)          # the heading on screen: +x right, +z down
        r = 0.42 * t
        tip = (sx + fx * r, sy + fy * r)
        left = (sx - fx * r * 0.6 + fy * r * 0.55, sy - fy * r * 0.6 - fx * r * 0.55)
        right = (sx - fx * r * 0.6 - fy * r * 0.55, sy - fy * r * 0.6 + fx * r * 0.55)
        hurt = p.hurt_t > 0
        dl.add_triangle_filled(tip, left, right, imgui.color_u32(1, 0.5 if hurt else 1, 0.5 if hurt else 1, 1))
        dl.add_triangle(tip, left, right, imgui.color_u32(0, 0, 0, 0.8), 1.5)

    def _ghost(self, dl, k):
        works = self.game.works
        if works.aim is None:
            return
        x, z, d = works.target()
        ok = works.fits(works.choice, x, z, d) and works.affordable(works.choice)
        tiles = works._tiles(works.choice, x, z, d)
        cx = sum(tx + 0.5 for tx, _ in tiles) / len(tiles)
        cz = sum(tz + 0.5 for _, tz in tiles) / len(tiles)
        tint = imgui.color_u32(0.6, 1.0, 0.6, 0.7) if ok else imgui.color_u32(1.0, 0.45, 0.4, 0.7)
        if works.choice in F.BELTS:
            sh, row = self.sheet("factory/belt", works.choice), "idle"
        elif works.choice == "rail":
            sh, row = self.sheet("factory/rail", "rail"), "idle"
        elif works.choice == "cart":
            sh, row = None, "idle"
        else:
            sh, row = self.sheet("factory/machine", works.choice), "idle"
        if sh is not None:
            sh.draw(dl, row, *self.to_screen(cx, cz), k, column=(4 - d) % 4, tint=tint)
        a = self.to_screen(min(t[0] for t in tiles), min(t[1] for t in tiles))
        b = self.to_screen(max(t[0] for t in tiles) + 1, max(t[1] for t in tiles) + 1)
        dl.add_rect(a, b, tint | 0xFF000000, 0, 2.0)
        picked = works.factory.at(*works.aim)
        if picked is not None:
            a = self.to_screen(picked.x, picked.z)
            b = self.to_screen(picked.x + picked.size[0], picked.z + picked.size[1])
            dl.add_rect(a, b, imgui.color_u32(1, 0.85, 0.2, 1), 0, 3.0)

    # ------------------------------------------------------------------ the HUD
    def hud_status(self):
        """The 2D/3D switch, in the status window."""
        if not self.available():
            return
        if imgui.button("3D view (M)" if self.on else "2D map (M)"):
            self.set(not self.on)
        if self.on:
            imgui.same_line()
            if imgui.button("Centre"):
                self.pan = [0.0, 0.0]

    def preload(self):
        """Asks for the sheets the works will need, so they're drawn before they're seen."""
        works = self.game.works
        for kind in works.pieces():
            if kind in F.BELTS:
                self.sheet("factory/belt", kind)
            elif kind == "rail":
                self.sheet("factory/rail", "rail")
            elif kind == "cart":
                self.sheet("factory/cart", "cart", CART_ROWS, [("r0", 0.0)])
            else:
                self.sheet("factory/machine", kind)
        for p in works.factory.pieces:
            if not p.belt and p.kind != "rail":
                self.sheet("factory/machine", p.kind)
