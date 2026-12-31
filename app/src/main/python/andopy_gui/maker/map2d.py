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


class Painter:
    """Draws a level from above with sprites: its floor, a procibattle Factory and the things in it (the
    game's entities, or stand-ins with the same fields). centre (x, z) is the middle of the screen, size
    the screen's, zoom and scale (the touch layer's) how big a tile is. The game's map and the editor's
    preview both use one."""

    def __init__(self):
        self.sheets = procgen.Sheets2D("topdown", PPM)
        self.ground = {}               # (x, z) -> floor height, or None where there's no floor
        self.zoom, self.scale = 1.0, 1.0
        self.centre, self.size = (0.0, 0.0), (1.0, 1.0)
        self.origin = (0.0, 0.0)       # the top left of the screen area drawn on
        self._icons = None

    def sheet(self, asset, variant, rows=None, directions=None):
        return self.sheets.get(asset, variant, rows, directions)

    def tile_px(self):
        return PPM * self.zoom * self.scale

    def to_screen(self, x, z):
        t, (cx, cz), (ox, oy) = self.tile_px(), self.centre, self.origin
        return ox + self.size[0] / 2 + (x - cx) * t, oy + self.size[1] / 2 + (z - cz) * t

    def to_world(self, sx, sy):
        t, (cx, cz), (ox, oy) = self.tile_px(), self.centre, self.origin
        return cx + (sx - ox - self.size[0] / 2) / t, cz + (sy - oy - self.size[1] / 2) / t

    def floor_at(self, level, x, z, y0, budget):
        """The floor height of tile (x, z) (None: no floor), looked up once near height y0; budget: [lookups
        left this frame] (False once they're spent)."""
        key = (x, z)
        if key not in self.ground:
            if budget[0] <= 0:
                return False
            budget[0] -= 1
            q = level.floor(np.array((x + 0.5, y0 + 0.5, z + 0.5), dtype=np.float32), radius=0.7)
            self.ground[key] = None if q is None else float(q[1])
        return self.ground[key]

    def paint(self, dl, level, y0, fac, things, time, flash=()):
        """The floor round y0, then the factory and things (flash: machines to tint, just hit)."""
        t = self.tile_px()
        k = t / PPM
        ox, oy = self.origin
        x0, z0 = (int(math.floor(v)) for v in self.to_world(ox, oy))
        x1, z1 = (int(math.floor(v)) + 1 for v in self.to_world(ox + self.size[0], oy + self.size[1]))
        outdoor = getattr(level, "outdoor", True)
        budget = [NEW_GROUND]
        for x in range(x0, x1 + 1):                  # the floor
            for z in range(z0, z1 + 1):
                y = self.floor_at(level, x, z, y0, budget)
                if y is False:                       # not looked up yet
                    continue
                if y is None:                        # walls, buildings, the level's edge
                    a, b = self.to_screen(x, z), self.to_screen(x + 1, z + 1)
                    dl.add_rect_filled(a, b, imgui.color_u32(0.11, 0.11, 0.12, 1))
                    continue
                h = max(-0.12, min(0.12, (y - y0) * 0.03))
                v = 0.025 * (((x * 7 + z * 13) % 3) - 1)
                col = (0.22 + h + v, 0.33 + h + v, 0.17 + h, 1) if outdoor else \
                    (0.3 + h + v, 0.29 + h + v, 0.27 + h, 1)
                a, b = self.to_screen(x, z), self.to_screen(x + 1, z + 1)
                dl.add_rect_filled(a, b, imgui.color_u32(*col))

        def seen(x, z, r=2.0):
            return x0 - r <= x <= x1 + r and z0 - r <= z <= z1 + r

        under = {t2 for p in fac.pieces if p.kind == "drill" for t2 in p.tiles()}
        rocks = set()                                 # the ore round a rock entity is drawn as the rock
        for e in things:
            if e.kind == "rock":
                rx, rz = (int(math.floor(float(e.pos[0]))), int(math.floor(float(e.pos[2]))))
                rocks.update((rx + i, rz + j) for i in (-1, 0, 1) for j in (-1, 0, 1))
        for (x, z), src in fac.deposits.items():     # ore with no rock entity (a block world's, or a script's)
            if (x, z) in rocks or (x, z) in under or not seen(x, z):
                continue
            sh = self.sheet("work/rock", src, ["idle"])
            if sh is not None:
                sx, sy = self.to_screen(x + 0.5, z + 0.5)
                sh.draw(dl, "idle", sx, sy, k * 0.7, column=(x * 3 + z) % 4)
        for e in things:                          # fields first, then what stands on the ground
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
            sh.draw(dl, row, sx, sy, k, column=(4 - d) % 4, frame=sh.frame_at(row, time))
        for name, p, s in fac.items():
            cx, cz = p.centre()
            if seen(cx, cz):
                lx, lz = F.path_point(fac.shape(p), s)
                (fx, fz), (lx_, lz_) = F.DIRS[p.dir], F.DIRS[F.turn(p.dir, 1)]
                self._icon(dl, name, cx + lx * lx_ + lz * fx, cz + lx * lz_ + lz * fz, 0.4 * t)
        things = sorted((e for e in things if e.alive and e.visible and seen(e.pos[0], e.pos[2])),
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
            tint = imgui.color_u32(1.0, 0.55, 0.55, 1) if p in flash else 0xFFFFFFFF
            sh.draw(dl, row, sx, sy, k, column=(4 - p.dir) % 4, frame=sh.frame_at(row, time), tint=tint)
        for c in fac.carts:
            x, z, yaw = c.position()
            if not seen(x, z):
                continue
            sh = self.sheet("factory/cart", "cart", CART_ROWS, [("r0", 0.0)])
            load = c.load_count() / max(1, c.capacity)
            row = "idle" if load <= 0 else "half" if load < 0.6 else "full"
            if sh is not None:
                sh.draw_turned(dl, row, *self.to_screen(x, z), k, -yaw)

    def progress_note(self, dl, height):
        done, asked = self.sheets.progress
        if done < asked:
            dl.add_text((self.origin[0] + 10, height - 24), imgui.color_u32(1, 1, 1, 0.7),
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
                st = getattr(e, "station", None)
                lit = W.STATIONS[st][2] if lit is None and st in W.STATIONS else lit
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
        if e.kind == "prop" and asset:                # scenery: its model from above, standing still
            sh = self.sheet(asset, model.get("variant"), ["idle"])
            if sh is not None:
                sh.draw(dl, "idle", sx, sy, k * e.scale, column=_column(sh, e.yaw))
            return
        col = MARKS.get(e.kind)
        if e.kind == "unit" and getattr(e, "team", None) == "blue":
            col = (0.35, 0.6, 1.0)
        if col is None:
            return
        r = 0.28 * k * PPM
        dl.add_circle_filled((sx, sy), r, imgui.color_u32(*col, 0.95))
        dl.add_circle((sx, sy), r, imgui.color_u32(0, 0, 0, 0.6), 12, 1.5)


class Map2D:
    """The 2D view of the game's level (see the module doc)."""

    def __init__(self, game):
        self.game = game
        self.on = False
        self.zoom = 1.0
        self.pan = [0.0, 0.0]          # metres from the player to the middle of the screen
        self.painter = Painter()
        self.goal = None               # (x, z) to walk to, or None
        self.goal_thing = None         # and what to USE there
        self.fingers = {}
        self.owner = None

    @property
    def sheets(self):
        return self.painter.sheets

    @property
    def ground(self):
        return self.painter.ground

    # ------------------------------------------------------------------ on and off
    def available(self):
        g = self.game
        if g.project.mode not in ("first_person", "third_person") or g.works is None:
            return False
        return bool(g.works.can_build() or g.works.factory.pieces or settings(g.project).get("view") == "2d")

    def enter_level(self):
        self.painter.ground = {}
        self.goal, self.goal_thing, self.pan = None, None, [0.0, 0.0]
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
    def centre(self):
        p = self.game.player.pos
        return float(p[0]) + self.pan[0], float(p[2]) + self.pan[1]

    def _sync(self):
        pt = self.painter
        pt.zoom, pt.scale, pt.centre = self.zoom, self.game.pad.scale, self.centre()
        return pt

    def tile_px(self):
        return self._sync().tile_px()

    def to_screen(self, x, z):
        return self._sync().to_screen(x, z)

    def to_world(self, sx, sy):
        return self._sync().to_world(sx, sy)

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
        return self.painter.sheet(asset, variant, rows, directions)

    def draw(self, f):
        """The map, under the HUD's windows (call between ui.new_frame and the windows)."""
        g, works = self.game, self.game.works
        pt = self._sync()
        pt.size = (f.width, f.height)
        dl = imgui.get_background_draw_list()
        flash = {p for p, m in works.machines.items() if m.flash > 0}
        pt.paint(dl, g.level, float(g.player.pos[1]), works.factory, g.entities, works.time, flash)
        t = pt.tile_px()
        k = t / PPM
        self._friends(dl, t)
        self._player(dl, t)
        if works.building:
            self._ghost(dl, k)
        if self.goal is not None:
            gx, gy = self.to_screen(*self.goal)
            dl.add_circle((gx, gy), 0.3 * t, imgui.color_u32(1, 1, 1, 0.6), 16, 2.0)
        pt.progress_note(dl, f.height)

    def _friends(self, dl, t):
        c = self.game.company
        for o in c.friends.values():
            if c.on and o.here:
                at = self.to_screen(float(o.pos[0]), float(o.pos[2]))
                dl.add_circle_filled(at, 0.34 * t, imgui.color_u32(*c.party.colour(o.who), 1.0 if o.standing else 0.4))
                dl.add_circle(at, 0.34 * t, imgui.color_u32(0, 0, 0, 0.8), 16, 1.5)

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


# --------------------------------------------------------------------------- the editor's preview

class Thing:
    """A stand-in for an entity spec (a dict from game.json), with the fields Painter reads."""

    def __init__(self, spec, pos, index):
        self.spec, self.index = spec, index
        self.kind = spec["kind"]
        self.pos = pos
        self.yaw, self.scale = float(spec.get("yaw", 0.0)), float(spec.get("scale", 1.0))
        self.model = spec.get("model") or {}
        self.props = spec.get("props") or {}
        self.alive = self.visible = True
        self.flash, self.t, self.clip = 0.0, 0.0, "idle"
        self.stage, self.shorn, self.busy, self.cells = "whole", False, False, []
        self.station = self.props.get("station") or self.model.get("variant")
        self.team = self.props.get("team")


FACTORY_KINDS = ("machine", "belt", "rail", "cart")
EDITOR_MARKS = {"start": (0.3, 1.0, 0.4), "light": (1.0, 0.9, 0.5), "prop": (0.7, 0.7, 0.7)}


def layout(level, specs):
    """The factory the level's machine, belt, rail and cart entities make (as maker.factory lays them out
    when it's played), for a preview: a procibattle Factory, its pieces idle."""
    fac = F.Factory()

    def grid(e):
        pos = e.get("pos") or [0, 0, 0]
        if e.get("anchor"):
            try:
                a = level.anchor(e["anchor"])
                return round(float(a[0])) + float(pos[0]), round(float(a[2])) + float(pos[2])
            except Exception:  # noqa: BLE001  no such anchor: where it is
                pass
        q = level.place(e)
        return float(q[0]), float(q[2])

    carts = []
    for e in specs:
        kind = e["kind"]
        if kind not in FACTORY_KINDS:
            continue
        gx, gz = grid(e)
        d = F.dir_of(float(e.get("yaw", 0.0)))
        props = e.get("props") or {}
        if kind == "machine":
            m = props.get("machine") or (e.get("model") or {}).get("variant") or "crate"
            m = m if m in F.MACHINES else "crate"
            w, dp = F.PIECES[m][1]
            sx, sz = (w, dp) if d % 2 == 0 else (dp, w)
            fac.place(m, int(round(gx - sx / 2.0)), int(round(gz - sz / 2.0)), d)
        elif kind in ("belt", "rail"):
            x, z = int(math.floor(gx)), int(math.floor(gz))
            piece = "rail" if kind == "rail" else "fast_belt" if props.get("fast") else "belt"
            for n in range(max(1, int(props.get("length", 4) or 1))):
                fac.place(piece, *F.ahead(x, z, d, n), d)
        else:
            carts.append((int(math.floor(gx)), int(math.floor(gz)), d))
    for x, z, d in carts:
        fac.add_cart(x, z, d)
    return fac


class Preview:
    """The editor's 2D view of the level it shows: Painter over the built level and the entities placed in
    it. The editor hands it taps and drags (pick, move, pan) and the wheel and pinches (zoom)."""

    def __init__(self, editor):
        self.ed = editor
        self.painter = Painter()
        self.centre = [0.0, 0.0]
        self.zoom = 0.6
        self.fac, self._key, self._level = None, None, None
        self.things = []

    def fit(self, level):
        """Centres on the level's start, zoomed to show most of it."""
        lo, hi = level.bounds
        s = level.start[0]
        self.centre = [float(s[0]), float(s[2])]
        size = float(max(hi[0] - lo[0], hi[2] - lo[2], 8.0))
        w, h = self.painter.size
        self.zoom = max(0.12, min(2.0, min(w, h) / (PPM * self.ed.pad.scale * min(size, 24.0))))
        self._level = level

    def _sync(self, f=None):
        pt, ed = self.painter, self.ed
        if f is not None:
            pt.origin, pt.size = (ed.panel_w, 0.0), (max(1.0, f.width - ed.panel_w), f.height)
        pt.zoom, pt.scale, pt.centre = self.zoom, ed.pad.scale, tuple(self.centre)
        return pt

    def refresh(self, level):
        """The stand-ins and the factory, again if the entities changed."""
        specs = self.ed.spec["entities"]
        self.things = [Thing(e, self.ed.where(e), i) for i, e in enumerate(specs) if e["kind"] not in FACTORY_KINDS]
        key = (id(level), repr([e for e in specs if e["kind"] in FACTORY_KINDS]))
        if key != self._key:
            self._key = key
            try:
                self.fac = layout(level, specs)
            except Exception:  # noqa: BLE001  a layout that won't go down: show none
                self.fac = F.Factory()
        if level is not self._level:
            self.painter.ground = {}
            self.fit(level)

    def draw(self, f, level):
        """The preview, on the background (call after ui.new_frame)."""
        pt = self._sync(f)
        self.refresh(level)
        dl = imgui.get_background_draw_list()
        y0 = float(level.start[0][1])
        pt.paint(dl, level, y0, self.fac, self.things, self.ed.t)
        k = pt.tile_px() / PPM
        from andopy_gui.maker.editor import MARKER_COLOURS
        if self.ed.spec["encounters"].get("on", True):
            for m in level.markers:            # what encounters will place
                c = MARKER_COLOURS.get(m["kind"])
                if c is not None:
                    sx, sy = pt.to_screen(float(m["pos"][0]), float(m["pos"][2]))
                    r = 0.18 * k * PPM
                    dl.add_rect_filled((sx - r, sy - r), (sx + r, sy + r), imgui.color_u32(*c, 0.85))
        for th in self.things:
            sx, sy = pt.to_screen(float(th.pos[0]), float(th.pos[2]))
            c = EDITOR_MARKS.get(th.kind)
            if c is not None and not (th.kind == "prop" and th.model):
                dl.add_circle_filled((sx, sy), 0.22 * k * PPM, imgui.color_u32(*c, 0.9))
        sel = self.ed.sel
        if sel is not None and sel < len(self.ed.spec["entities"]):
            e = self.ed.spec["entities"][sel]
            p = self.ed.where(e)
            sx, sy = pt.to_screen(float(p[0]), float(p[2]))
            pulse = 0.6 + 0.4 * math.sin(self.ed.t * 5)
            dl.add_circle((sx, sy), 0.6 * k * PPM * float(e.get("scale", 1.0)), imgui.color_u32(0.3, 1.0, 0.4, pulse),
                          24, 3.0)
            dl.add_text((sx + 0.6 * k * PPM, sy - 8), imgui.color_u32(1, 1, 1, 0.9), e.get("name") or e["kind"])
        pt.progress_note(dl, f.height)

    def pick(self, sx, sy):
        """The index of the entity nearest screen point (sx, sy), within a finger's width; or None."""
        pt = self._sync()
        best, bd = None, 30.0 * self.ed.pad.scale
        for i, e in enumerate(self.ed.spec["entities"]):
            p = self.ed.where(e)
            x, y = pt.to_screen(float(p[0]), float(p[2]))
            d = math.hypot(x - sx, y - sy)
            if d < bd:
                best, bd = i, d
        return best

    def move(self, index, sx, sy, level):
        """Moves entity index to the floor under screen point (sx, sy)."""
        e = self.ed.spec["entities"][index]
        here = self.ed.where(e)
        wx, wz = self._sync().to_world(sx, sy)
        if e["kind"] == "building":
            return self.ed.move_building(e, wx, wz)
        if e["kind"] in FACTORY_KINDS:       # on the grid: tile centres (machines: tile corners)
            wx, wz = math.floor(wx) + 0.5, math.floor(wz) + 0.5
        q = level.floor(np.array((wx, float(here[1]) + 0.5, wz), dtype=np.float32), radius=2.0) if level else None
        spot = np.array((wx, float(q[1]) if q is not None else float(here[1]), wz), dtype=np.float32)
        base = level.anchor(e.get("anchor")) if level is not None else np.zeros(3, dtype=np.float32)
        e["pos"] = [round(float(v), 2) for v in spot - base]

    def pan(self, dx, dy):
        t = self._sync().tile_px()
        self.centre[0] -= dx / t
        self.centre[1] -= dy / t

    def zoom_by(self, k):
        self.zoom = max(0.08, min(4.0, self.zoom * k))
