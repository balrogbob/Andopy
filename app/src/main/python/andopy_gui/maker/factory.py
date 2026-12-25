"""Factories in a maker game: belts that carry things and machines that make them (procibattle.factory),
built in the game by the player (builder mode) or placed in the editor.

Each level has game.works (Works): a procibattle.factory.Factory on a grid of 1 m tiles (tile (x, z)
spans x..x+1, z..z+1 in the level), the belts drawn with their items riding on them, and a machine
entity (kind "machine", class Machine) for each machine, so USE works on it like on anything else.

In game.json:
    factory      {"build": let the player build, "free": building costs nothing, "pieces": [the pieces
                 they may build] ([] for all), "speed": how fast machines work, "view": "2d" to play
                 on the 2D map (maker.map2d; M switches between it and 3D)}
    machine      an entity (props machine: drill, furnace, assembler, crate, hopper, splitter; recipe:
                 an assembler's recipe): put on the grid where it stands, facing its yaw rounded to
                 north, east, south or west. A drill mines the rock under it (a rock entity there is
                 covered by it), so put drills on rocks.
    belt         an entity (props length, fast): a run of belt from where it stands along its yaw
    rail         an entity (props length): a run of rail from where it stands along its yaw; rails beside
                 each other join up, turning corners
    cart         an entity (props auto): a cart on the rail where it stands, heading along its yaw. It
                 runs to the end of its line and stops; stopped, it loads what belts and drills hand onto
                 its rail and unloads into the machines and belts beside it. An auto cart sets off again
                 by itself (full, emptied, or idle a while with a load): a shuttle. USE gets in (and
                 sets it off) or out; aboard, FIRE (space) sets it off again from the end of the line.

Builder mode (G, or the Build button): the tile in front of you shows a ghost of the piece. FIRE
(space) places it, facing the way you face (T turns it), and holding FIRE while you walk lays a line
of belt. X takes away the piece in front of you (its cost and contents come back to your pack). 1-9
and 0 pick a piece (the last is a cart, put on the rail in front of you). Building takes the piece's
cost from your pack (game.player.pack) unless "free" is set.
USE on a machine shows what it holds and does: take its output, put things in (hoppers, furnaces), or
choose an assembler's recipe. Belts carry you too.

The belts are stepped in native code (andopy_belts) when the library is there (game.works.native), and
in Python otherwise: they work the same either way.

Scripts: game.works.place(kind, x, z, dir), game.works.remove(x, z), game.works.add_cart(x, z, dir),
game.works.factory (the procibattle Factory: made, pieces, carts, at(x, z)...), game.works.tile(pos),
game.works.riding (the cart entity the player is in, or None).
"""

import math


from andopy_gui import imgui, procgen
from andopy_gui.maker import entities as _entities
from andopy_gui.maker.entities import Behaviour, _np
from procibattle import factory as F
from procibattle import work as W

DEFAULTS = {"build": False, "free": False, "pieces": [], "speed": 1.0, "view": "3d"}
KEYS = "1234567890"
CART = "cart"           # the builder's last choice: not a piece, a cart on a rail
ITEM_SIZE = 0.26     # metres an item on a belt measures across


def settings(project):
    s = dict(DEFAULTS)
    s.update(project.data.get("factory") or {})
    return s


def _engine():
    """The native belt engine, or None (the belts are then stepped in Python)."""
    try:
        import andopy_belts
        return andopy_belts.engine()
    except Exception:  # noqa: BLE001  no library, or an old one
        return None


def cost(kind):
    return dict(F.CART_COST) if kind == CART else F.cost(kind)


def label(kind):
    return "Cart" if kind == CART else F.PIECES[kind][0]


def what(kind):
    return "rides the rails; carries a load from end to end" if kind == CART else F.PIECES[kind][3]


def _yaw(d):
    return d * 90.0


def _turned(lx, lz, d):
    """(lx, lz) in a piece's own frame (heading +z) turned to face d."""
    a = math.radians(_yaw(d))
    c, s = math.cos(a), math.sin(a)
    return lx * c + lz * s, -lx * s + lz * c


class Works:
    """The factory of the level being played (see the module doc)."""

    def __init__(self, game):
        self.game = game
        s = settings(game.project)
        self.factory = F.Factory(float(s.get("speed", 1.0) or 1.0), belts=_engine())
        self.native = self.factory.belts is not None
        self.riding = None        # the Cart entity the player is in
        self.heights = {}
        self.machines = {}        # piece -> Machine entity
        self.covered = {}         # piece -> rock entities under it
        self.building, self.choice, self.turn = False, "belt", 0
        self.last_tile, self.menu = None, None
        self.aim = None           # a tile picked on the 2D map (maker.map2d): building aims there
        self.time = 0.0
        self._sizes = {}
        for e in game.entities:   # ore in the ground: the rocks
            self.deposit(e)
        voxels = getattr(game.level, "voxels", None)
        if voxels is not None:    # and in a block world, ore blocks near the surface (maker.digging)
            from andopy_gui.maker import digging
            for t, src in digging.deposits(voxels).items():
                self.factory.deposits.setdefault(t, src)

    # ------------------------------------------------------------------ the grid
    @staticmethod
    def tile(pos):
        return int(math.floor(float(pos[0]))), int(math.floor(float(pos[2])))

    def grid_pos(self, e):
        """Where an entity stands on the grid, (x, z) metres: one placed from an anchor (such as the start)
        counts from the anchor rounded to whole tiles, so a layout made in the editor keeps to the grid."""
        spec = getattr(e, "spec", None) or {}
        if spec.get("anchor") and spec.get("pos") is not None:
            try:
                a = self.game.level.anchor(spec["anchor"])
                return round(float(a[0])) + float(spec["pos"][0]), round(float(a[2])) + float(spec["pos"][2])
            except Exception:  # noqa: BLE001  a level with no such anchor: where it stands
                pass
        return float(e.pos[0]), float(e.pos[2])

    def deposit(self, rock):
        """Makes the tiles under a rock entity ore for drills."""
        if rock.kind != "rock" or not getattr(rock, "source", None):
            return
        x, z = self.grid_pos(rock)
        for tx in range(int(math.floor(x)) - 1, int(math.floor(x)) + 2):
            for tz in range(int(math.floor(z)) - 1, int(math.floor(z)) + 2):
                if math.hypot(tx + 0.5 - x, tz + 0.5 - z) < 0.8:
                    self.factory.deposits[(tx, tz)] = rock.source

    def ground_changed(self, columns):
        """After blocks were dug out of (x, z) columns in a block world: floor heights and ore again."""
        voxels = getattr(self.game.level, "voxels", None)
        ore = {}
        if voxels is not None:
            from andopy_gui.maker import digging
            ore = digging.deposits(voxels)
        for x, z in columns:
            self.heights.pop((x, z), None)
            if voxels is not None:
                if (x, z) in ore:
                    self.factory.deposits[(x, z)] = ore[(x, z)]
                else:
                    self.factory.deposits.pop((x, z), None)

    def height(self, x, z, near=None):
        """The floor height of tile (x, z) (near: a height to look from)."""
        if (x, z) not in self.heights:
            y0 = float(near if near is not None else self.game.player.pos[1])
            q = self.game.level.floor(_np((x + 0.5, y0 + 0.5, z + 0.5)), radius=0.8)
            self.heights[(x, z)] = float(q[1]) if q is not None else y0
        return self.heights[(x, z)]

    def pieces(self):
        names = settings(self.game.project).get("pieces") or list(F.PIECES) + [CART]
        return [p for p in names if p in F.PIECES or p == CART]

    def origin(self, kind, cx, cz, d):
        """The first tile of a piece centred on (cx, cz) metres."""
        w, dp = F.PIECES[kind][1]
        sx, sz = (w, dp) if d % 2 == 0 else (dp, w)
        return int(round(cx - sx / 2.0)), int(round(cz - sz / 2.0))

    def place(self, kind, x, z, d=F.NORTH, y=None, entity=None, **opts):
        """Puts a piece with its first tile at (x, z): returns it, or None if the way's blocked."""
        if not self.factory.fits(kind, x, z, d):
            return None
        p = self.factory.place(kind, x, z, d, **opts)
        for t in p.tiles():
            self.height(*t, near=y)
        if kind in F.MACHINES:
            cx, cz = p.centre()
            ys = [self.heights[t] for t in p.tiles()]
            if entity is None:
                from andopy_gui.maker import project as proj
                spec = proj.new_entity("machine", [cx, max(ys), cz], name=F.PIECES[kind][0], yaw=_yaw(d),
                                       model={"asset": "factory/machine", "variant": kind, "seed": 0},
                                       entity_id=f"m{len(self.game.entities)}", machine=kind,
                                       recipe=opts.get("recipe") or "")
                entity = Machine(self.game, spec, _np((cx, max(ys), cz)))
                self.game.entities.append(entity)
            entity.attach(p)
            self.machines[p] = entity
            if kind == "drill":    # it stands over its rock
                under = [e for e in self.game.entities if e.kind == "rock" and e.alive and
                         self.tile((self.grid_pos(e)[0], 0, self.grid_pos(e)[1])) in p.tiles()]
                for e in under:
                    e.visible = e.solid = False
                self.covered[p] = under
        return p

    def add_cart(self, x, z, d=F.NORTH, auto=True, entity=None):
        """Puts a cart on the rail at (x, z) heading d: its Cart entity, or None if there's no free rail."""
        c = self.factory.add_cart(x, z, d, auto)
        if c is None:
            return None
        if entity is None:
            from andopy_gui.maker import project as proj
            px, pz, yaw = c.position()
            y = self.height(x, z)
            spec = proj.new_entity("cart", [px, y, pz], name="Cart", yaw=yaw,
                                   model={"asset": "factory/cart", "variant": "cart", "seed": 0},
                                   entity_id=f"c{len(self.game.entities)}", auto=auto)
            entity = Cart(self.game, spec, _np((px, y, pz)))
            self.game.entities.append(entity)
        entity.attach(c)
        return entity

    def remove_cart(self, entity):
        """Takes a cart entity off the rails: returns its load {item: n}."""
        back = self.factory.remove_cart(entity.cart) if entity.cart is not None else {}
        if self.riding is entity:
            self.get_off()
        entity.cart = None
        entity.remove()
        return back

    def _orphans(self):
        """Cart entities whose cart went with its rail."""
        for e in self.game.entities:
            if e.kind == "cart" and e.alive and e.cart is not None and e.cart not in self.factory.carts:
                if self.riding is e:
                    self.get_off()
                e.cart = None
                e.remove()

    def remove(self, x, z):
        """Takes away the piece on (x, z); returns {item: n} of what it held."""
        p = self.factory.at(x, z)
        if p is None:
            return None
        back = self.factory.remove(x, z)
        self._orphans()
        m = self.machines.pop(p, None)
        if m is not None:
            m.remove()
        for e in self.covered.pop(p, []):
            e.visible, e.solid = True, e.stage != "rubble"
        return back

    # ------------------------------------------------------------------ building
    def target(self):
        """Where a piece goes: centred on the point 2 m in front of the player, facing as they face."""
        p = self.game.player
        a = math.radians(p.yaw)
        if self.aim is not None:  # on the 2D map: the tapped tile, facing the way Turn set
            d = self.turn % 4
            return self.aim[0], self.aim[1], d    # its first tile (the top left of a machine)
        d = (F.dir_of(p.yaw) + self.turn) % 4
        if self.choice == CART:
            return self.front_tile() + (d,)
        reach = 1.6 if F.PIECES[self.choice][1] == (1, 1) else 2.4
        cx, cz = float(p.pos[0]) + math.sin(a) * reach, float(p.pos[2]) + math.cos(a) * reach
        x, z = self.origin(self.choice, cx, cz, d)
        return x, z, d

    def front_tile(self):
        p = self.game.player
        a = math.radians(p.yaw)
        return self.tile((p.pos[0] + math.sin(a) * 1.6, 0, p.pos[2] + math.cos(a) * 1.6))

    def affordable(self, kind):
        if settings(self.game.project).get("free"):
            return True
        from andopy_gui.maker import activities
        activities.ready(self.game)
        return self.game.player.pack.has(cost(kind))

    def fits(self, kind, x, z, d):
        if kind == CART:
            q = self.factory.at(x, z)
            return q is not None and q.kind == "rail" and self.factory.cart_at(x, z) is None
        return self.factory.fits(kind, x, z, d)

    def build(self):
        """Places the chosen piece at the target (paying for it); the piece, or None (and says why)."""
        g = self.game
        x, z, d = self.target()
        if not self.affordable(self.choice):
            need = ", ".join(f"{n} {W.label(k).lower()}" for k, n in cost(self.choice).items())
            g.say(f"A {label(self.choice).lower()} needs {need}.", 2.0)
            return None
        if self.choice == CART:
            p = self.add_cart(x, z, d) if self.fits(CART, x, z, d) else None
            if p is None:
                g.say("A cart goes on a rail with no cart on it.", 1.5)
                return None
            g.company.order("works", "place", x, z, CART, d)
            if not settings(g.project).get("free"):
                for k, n in cost(CART).items():
                    g.player.pack.take(k, n)
            g.play("craft_done", 0.5, 1.0)
            return p
        if any(not self._ground(t) for t in self._tiles(self.choice, x, z, d)):
            g.say("Not there: it needs level ground.", 1.5)
            return None
        p = self.place(self.choice, x, z, d)
        if p is None:
            g.say("Something's in the way.", 1.5)
            return None
        g.company.order("works", "place", x, z, self.choice, d)
        if not settings(g.project).get("free"):
            for k, n in F.cost(self.choice).items():
                g.player.pack.take(k, n)
        g.play("craft_done" if self.choice in F.MACHINES else "pickup", 0.5, 1.2)
        return p

    def _tiles(self, kind, x, z, d):
        w, dp = F.PIECES[kind][1] if kind != CART else (1, 1)
        sx, sz = (w, dp) if d % 2 == 0 else (dp, w)
        return [(x + i, z + j) for i in range(sx) for j in range(sz)]

    def _ground(self, t):
        y0 = float(self.game.player.pos[1])
        q = self.game.level.floor(_np((t[0] + 0.5, y0 + 0.5, t[1] + 0.5)), radius=0.8)
        return q is not None and abs(float(q[1]) - y0) < 1.2

    def unbuild(self):
        """Takes away the piece in front of the player: its cost and contents go to the pack."""
        g = self.game
        from andopy_gui.maker import activities
        x, z = self.aim if self.aim is not None else self.front_tile()
        p = self.factory.at(x, z)
        if p is None:
            x, z, _ = self.target()
            p = self.factory.at(x, z)
        cart = self.factory.cart_at(x, z) if p is not None and p.kind == "rail" else None
        if cart is not None:                       # the cart on it first
            g.company.order("works", "uncart", x, z)
            ent = next((e for e in g.entities if e.kind == "cart" and e.cart is cart), None)
            back = self.remove_cart(ent) if ent is not None else self.factory.remove_cart(cart)
            if not settings(g.project).get("free"):
                for k, n in cost(CART).items():
                    back[k] = back.get(k, 0) + n
            for k, n in back.items():
                activities.give(g, k, n)
            g.play("pickup", 0.5, 0.8)
            g.say("Took up the cart.", 1.5)
            return CART
        if p is None:
            g.say("Nothing to take away there.", 1.2)
            return None
        kind = p.kind
        g.company.order("works", "remove", p.x, p.z)
        back = self.remove(p.x, p.z) or {}
        if not settings(g.project).get("free"):
            for k, n in F.cost(kind).items():
                back[k] = back.get(k, 0) + n
        for k, n in back.items():
            activities.give(g, k, n)
        g.play("pickup", 0.5, 0.8)
        g.say(f"Took up the {F.PIECES[kind][0].lower()}.", 1.5)
        return kind

    def controls(self, mode, dt):
        """Builder mode's input (from modes.Walker in place of attacking)."""
        k = self.game.keys
        held = mode.fire.held or k.any("space")
        if held or k.tap("space"):
            x, z, d = self.target()
            if (x, z, d) != self.last_tile or k.tap("space") or mode.fire.pressed:
                self.last_tile = (x, z, d)
                if self.fits(self.choice, x, z, d):
                    self.build()
        else:
            self.last_tile = None
        if k.tap("t"):
            self.turn = (self.turn + 1) % 4
        if k.tap("x"):
            self.unbuild()
        if k.wheel and self.choice in self.pieces():         # the wheel, or a gamepad's LB and RB: the next piece
            all_ = self.pieces()
            self.choice = all_[(all_.index(self.choice) + (-1 if k.wheel > 0 else 1)) % len(all_)]
        for n, key in enumerate(KEYS):
            if k.tap(key) and n < len(self.pieces()):
                self.choice = self.pieces()[n]

    def can_build(self):
        g = self.game
        return settings(g.project).get("build") and g.project.mode != "commander"

    # ------------------------------------------------------------------ each step
    def step(self, dt):
        g = self.game
        self.time += dt
        if g.talking is None and g.keys.tap("g") and self.can_build():
            self.building = not self.building
            self.last_tile = None
        if self.factory.pieces:
            self.factory.step(dt)
            self._carry(dt)
        if self.riding is not None:
            self._ride()
        far = g.player.distance(self.menu) > self.menu.reach + 1.5 if self.menu is not None else False
        if self.menu is not None and (not self.menu.alive or far and not self._on_map()):
            self.menu = None

    def _on_map(self):
        m = getattr(self.game, "map2d", None)
        return m is not None and m.on

    # ------------------------------------------------------------------ riding
    def get_on(self, cart):
        g = self.game
        self.riding = cart
        cart.cart.rider = True
        g.company.order("works", "ride", 0, 0, self.factory.carts.index(cart.cart), True)
        self.building = False
        g.player.vel[:] = 0
        if not cart.cart.moving and not cart.cart.push():
            g.say("The line ends here. Lay more rail to go further.", 2.0)
        g.play("pickup", 0.4, 0.7)

    def get_off(self):
        g, cart = self.game, self.riding
        self.riding = None
        if cart is None or cart.cart is None:
            return
        cart.cart.rider = False
        if cart.cart in self.factory.carts:
            g.company.order("works", "ride", 0, 0, self.factory.carts.index(cart.cart), False)
        x, z, yaw = cart.cart.position()
        a = math.radians(yaw + 90)
        for side in (1, -1):         # beside the track
            q = g.level.floor(_np((x + math.sin(a) * side, float(g.player.pos[1]) + 0.5, z + math.cos(a) * side)), 1.0)
            if q is not None:
                g.player.pos = q
                break
        g.player.vel[:] = 0

    def ride_controls(self, mode, dt):
        """Aboard a cart (from modes.Walker in place of attacking): FIRE sets it off again."""
        k = self.game.keys
        if (mode.fire.pressed or k.tap("space")) and self.riding is not None and self.riding.cart is not None:
            if not self.riding.cart.moving and not self.riding.cart.push():
                self.game.say("The line ends here.", 1.2)
            else:
                self.game.company.order("works", "ride", 0, 0, self.factory.carts.index(self.riding.cart), True)

    def _ride(self):
        g, e = self.game, self.riding
        if e.cart is None or not e.alive:
            self.riding = None
            return
        x, z, yaw = e.cart.position()
        y = self.height(e.cart.x, e.cart.z) + e.seat
        g.player.pos = _np((x, y, z))
        g.player.vel[:] = 0
        if e.cart.moving:
            g.player.yaw = yaw

    def _carry(self, dt):
        """A belt carries the player (and what stands on it) along."""
        g, p = self.game, self.game.player
        if g.project.mode == "commander":
            return
        b = self.factory.at(*self.tile(p.pos))
        if b is None or not b.belt or abs(float(p.pos[1]) - self.heights.get((b.x, b.z), 0.0)) > 0.4:
            return
        dx, dz = F.DIRS[b.dir]
        p.pos = g.level.walk(p.pos, _np((dx, 0, dz)) * (b.speed * F.TILE * dt))

    # ------------------------------------------------------------------ drawing
    def item_model(self, name):
        if name in W.TOOLS:
            return {"asset": "items/tool", "variant": name, "seed": 0}
        return {"asset": "items/resource", "variant": name, "seed": 0}

    def item_scale(self, name):
        if name not in self._sizes:
            try:
                lo, hi = self.game.models.model(self.item_model(name)).world_mesh().bounds()
                self._sizes[name] = ITEM_SIZE / max(0.05, max(b - a for a, b in zip(lo, hi)))
            except Exception:  # noqa: BLE001  something with no model: drawn at its own size
                self._sizes[name] = 1.0
        return self._sizes[name]

    def draw(self, r):
        g = self.game
        eye = g.cam.position
        far = 45.0 if g.project.mode != "commander" else 200.0
        for p in self.factory.pieces:
            if not p.belt:
                continue
            cx, cz = p.x + 0.5, p.z + 0.5
            if abs(cx - eye[0]) > far or abs(cz - eye[2]) > far:
                continue
            y = self.heights.get((p.x, p.z), 0.0)
            shape = self.factory.shape(p)
            spec = {"asset": "factory/belt", "variant": p.kind, "seed": 0, "params": {"shape": shape}}
            rig = g.models.get(spec, "blue", True)
            slat = rig.model.meta.get("slat", 0.25)
            moving = bool(p.items) and p.items[0][1] < 1.0 or not p.items
            run = self.time * p.speed * (1.0 if shape == "straight" else math.pi / 2)
            amount = (run % abs(slat)) * (1 if slat > 0 else -1) if moving else 0.0
            rig.draw(r, procgen.yaw_matrix(cx, y, cz, _yaw(p.dir)), joints={"track": amount})
            top = y + rig.model.meta.get("top", 0.22)
            for name, s in p.items:
                lx, lz = F.path_point(shape, s)
                ox, oz = _turned(lx, lz, p.dir)
                sc = self.item_scale(name)
                thing = g.models.get(self.item_model(name), "blue", False)
                thing.draw(r, procgen.yaw_matrix(cx + ox, top, cz + oz, _yaw(p.dir) + 30, sc))
        for p in self.factory.pieces:
            if p.kind != "rail":
                continue
            cx, cz = p.x + 0.5, p.z + 0.5
            if abs(cx - eye[0]) > far or abs(cz - eye[2]) > far:
                continue
            shape, k = self.factory.rail_shape(p)
            spec = {"asset": "factory/rail", "variant": "rail", "seed": 0, "params": {"shape": shape}}
            g.models.get(spec, "blue", False).draw(r, procgen.yaw_matrix(cx, self.heights.get((p.x, p.z), 0.0), cz,
                                                                        k * 90.0))
        if self.building and not self._on_map():
            self._ghost(r)

    def _ghost(self, r):
        g = self.game
        x, z, d = self.target()
        tiles = self._tiles(self.choice, x, z, d)
        ok = self.fits(self.choice, x, z, d) and self.affordable(self.choice) and all(
            self._ground(t) for t in tiles)
        cx = sum(t[0] + 0.5 for t in tiles) / len(tiles)
        cz = sum(t[1] + 0.5 for t in tiles) / len(tiles)
        y = max(self.height(*t) for t in tiles) if ok else float(g.player.pos[1])
        if self.choice in F.BELTS:
            spec = {"asset": "factory/belt", "variant": self.choice, "seed": 0, "params": {"shape": "straight"}}
        elif self.choice == "rail":
            spec = {"asset": "factory/rail", "variant": "rail", "seed": 0, "params": {"shape": "straight"}}
        elif self.choice == CART:
            spec = {"asset": "factory/cart", "variant": "cart", "seed": 0, "params": {"load": 0.0}}
        else:
            spec = {"asset": "factory/machine", "variant": self.choice, "seed": 0, "params": {"lit": False}}
        pulse = 0.75 + 0.25 * math.sin(self.time * 6)
        tint = (0.55 * pulse, 1.4 * pulse, 0.6 * pulse, 1.0) if ok else (1.5 * pulse, 0.45, 0.4, 1.0)
        g.models.get(spec, "blue", False).draw(r, procgen.yaw_matrix(cx, y + 0.02, cz, _yaw(d)), tint)

    # ------------------------------------------------------------------ the HUD
    def hud_status(self):
        if not self.can_build():
            return
        if imgui.button("Stop building (G)" if self.building else "Build (G)"):
            self.building = not self.building
            self.last_tile = None

    def hud(self, f):
        if self.building:
            self._build_window(f)
        if self.menu is not None:
            self._machine_window(f, self.menu)

    def _build_window(self, f):
        g = self.game
        imgui.set_next_window_pos((f.width / 2, f.height - 10), imgui.Cond_.always, (0.5, 1.0))
        imgui.set_next_window_bg_alpha(0.85)
        imgui.begin("Build##factory", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings)
        avail = f.width * 0.9
        used = 0.0
        for n, kind in enumerate(self.pieces()):
            name = f"{KEYS[n] if n < len(KEYS) else ''} {label(kind)}"
            wide = imgui.calc_text_size(name)[0] + 16
            if n and used + wide < avail:
                imgui.same_line()
            elif n:
                used = 0.0
            used += wide + 8
            sel = kind == self.choice
            if sel:
                imgui.push_style_color(imgui.Col_.button, (0.75, 0.55, 0.15, 1.0))
            if imgui.button(f"{name}##p{n}"):
                self.choice = kind
            if sel:
                imgui.pop_style_color()
            if imgui.is_item_hovered():
                imgui.set_tooltip(what(kind) + ": " + ", ".join(f"{v} {W.label(k).lower()}"
                                                                for k, v in cost(kind).items()))
        price = "free" if settings(g.project).get("free") else ", ".join(
            f"{v} {W.label(k).lower()} ({g.player.pack.count(k)})" for k, v in cost(self.choice).items())
        x, z, d = self.target()
        facing = ("down", "right", "up", "left")[d] if self._on_map() else F.DIR_NAMES[d]
        imgui.text(f"{label(self.choice)}: {what(self.choice)}. Costs {price}. Facing {facing}.")
        if self._on_map():
            imgui.text_disabled("Tap the map to build there; tap a piece, then Take up, to take it away.")
        if imgui.button("Turn (T)"):
            self.turn = (self.turn + 1) % 4
        imgui.same_line()
        if imgui.button("Take up (X)"):
            self.unbuild()
        imgui.same_line()
        if imgui.button("Done (G)"):
            self.building = False
        imgui.end()

    def _machine_window(self, f, m):
        g, p = self.game, m.piece
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(420, f.width * 0.92), 0))
        imgui.begin(f"{m.name}##machine", None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_saved_settings)
        imgui.text_wrapped(F.PIECES[p.kind][3].capitalize() + ".")
        if p.kind == "drill":
            src = next((self.factory.deposits[t] for t in p.tiles() if t in self.factory.deposits), None)
            imgui.text(f"Mining: {W.label(src)}" if src else "No ore under it: build it on a rock.")
        if p.kind in ("drill", "furnace", "assembler"):
            if p.busy:
                need = (F.DRILL_TIME * W.SOURCES[p.source or src]["hits"] if p.kind == "drill" and (p.source or src)
                        else W.recipe(p._ready() or p.recipe)["time"] if p._ready() or p.recipe else 1.0)
                imgui.progress_bar(min(1.0, p.progress / max(0.1, need)), (-1, 0), "working")
            else:
                imgui.text_colored((0.95, 0.7, 0.4, 1), "Idle: " + (p.why or "nothing to do"))
        if p.kind == "assembler":
            imgui.text("Makes:")
            names = F.recipes_for("assembler")
            imgui.begin_child("##recipes", (0, 150 * g.pad.scale), True)
            for k, n in enumerate(names):
                r = W.recipe(n)
                outs = ", ".join(f"{v} {W.label(o).lower()}" for o, v in r["outputs"].items())
                ins = ", ".join(f"{v} {W.label(i).lower()}" for i, v in r["inputs"].items())
                if imgui.selectable(f"{outs}  <-  {ins}##r{k}", n == p.recipe):
                    p.recipe = n
                    g.company.order("works", "recipe", p.x, p.z, n)
            imgui.end_child()
        held = dict(p.inbox)
        for name in p.outbox:
            held[name] = held.get(name, 0) + 1
        for name, n in p.store.items():
            held[name] = held.get(name, 0) + n
        imgui.text("Holds: " + (", ".join(f"{n} {W.label(k).lower()}" for k, n in sorted(held.items())) or "nothing"))
        if (p.outbox or p.store) and imgui.button("Take it all##take", (-1, 0)):
            take_all(g, p)
        puts = putable(g, p)
        if puts and imgui.button("Put in " + ", ".join(W.label(k).lower() for k in puts) + "##put", (-1, 0)):
            put_in(g, p)
        if imgui.button("Close##machine", (-1, 0)):
            self.menu = None
        imgui.end()


def take_all(game, piece):
    """Moves a machine's output (or a crate's store) into the pack; returns {item: n} moved."""
    from andopy_gui.maker import activities
    got = {}
    while piece.outbox:
        name = piece.outbox[0]
        if not activities.give(game, name, 1):
            break
        piece.outbox.pop(0)
        got[name] = got.get(name, 0) + 1
    for name in list(piece.store):
        n = activities.give(game, name, piece.store[name])
        piece.store[name] -= n
        if not piece.store[name]:
            del piece.store[name]
        if n:
            got[name] = got.get(name, 0) + n
    if got:
        if not piece.outbox and not piece.store:
            game.company.order("works", "take", piece.x, piece.z)
        game.play("pickup", 0.6)
        game.say("You take " + ", ".join(f"{n} {W.label(k).lower()}" for k, n in got.items()) + ".")
    return got


def putable(game, piece):
    """What in the pack the piece takes from you: anything for a hopper, a furnace's or assembler's inputs."""
    from andopy_gui.maker import activities
    activities.ready(game)
    pack = game.player.pack.items
    if piece.kind == "hopper":
        return [k for k in pack if k in W.RESOURCES]
    if piece.kind in ("furnace", "assembler"):
        return [k for k in pack if k in W.RESOURCES and piece.uses(k)]
    return []


def put_in(game, piece):
    """Puts what the piece takes from the pack into it (as much as it takes); returns {item: n}."""
    put = {}
    for name in putable(game, piece):
        while game.player.pack.count(name) and piece.take(name):
            game.player.pack.take(name, 1)
            put[name] = put.get(name, 0) + 1
    if put:
        game.company.order("works", "put", piece.x, piece.z, put)
        game.play("pickup", 0.5, 0.9)
        game.say("You put in " + ", ".join(f"{n} {W.label(k).lower()}" for k, n in put.items()) + ".")
    return put


# ------------------------------------------------------------------ the kinds
class Machine(Behaviour):
    """A factory machine (props machine, recipe): on the grid where it stands, facing its yaw rounded to
    a side. USE shows what it holds and does."""
    kind = "machine"
    solid = True
    animated = True
    reach = 2.4

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.machine = self.props.get("machine") or (self.model or {}).get("variant") or "crate"
        if self.machine not in F.MACHINES:
            self.machine = "crate"
        self.piece = None
        self.spin = 0.0
        size = F.PIECES[self.machine][1][0]
        self.bulk = 0.5 * size + 0.15
        if not self.name or self.name == self.kind.capitalize():
            self.name = F.PIECES[self.machine][0]

    def start(self):
        if self.piece is not None:
            return
        works = self.game.works
        d = F.dir_of(self.yaw)
        x, z = works.origin(self.machine, *works.grid_pos(self), d)
        if works.place(self.machine, x, z, d, y=float(self.pos[1]), entity=self,
                       recipe=self.props.get("recipe") or None) is None:
            self.game.scripts.errors.append(f"{self.name}: no room on the grid at {x}, {z}")
            self.remove()

    def attach(self, piece):
        self.piece = piece
        cx, cz = piece.centre()
        self.pos = _np((cx, max(self.game.works.heights.get(t, float(self.pos[1])) for t in piece.tiles()), cz))
        self.yaw = _yaw(piece.dir)

    def use(self, by):
        if self.piece is None:
            return
        works = self.game.works
        if self.piece.kind == "crate" and self.piece.store:
            take_all(self.game, self.piece)
            return
        works.menu = self

    def update(self, dt):
        p = self.piece
        if p is None:
            return
        working = p.busy or (p.kind == "splitter" and bool(p.outbox))
        if working:
            self.spin += dt

    def draw(self, r):
        if not self.visible or self.piece is None:
            return
        p = self.piece
        lit = p.kind == "furnace" and (p.busy or bool(p.inbox))
        spec = {"asset": "factory/machine", "variant": p.kind, "seed": 0, "params": {"lit": lit}}
        rig = self.game.models.get(spec, self.team, True)
        joints = {}
        for j in rig.model.meta.get("joints", []):
            if j.get("spin"):
                joints[j["part"]] = self.spin * j["spin"]
            elif j["part"] == "press" and p.busy:
                lo, hi = j["range"]
                joints["press"] = lo + (hi - lo) * (0.5 + 0.5 * math.cos(self.spin * 5))
            elif j["part"] == "fire":
                joints["fire"] = 0.3 * math.sin(self.game.time * 9)
        tint = (1.0, 0.45, 0.45, 1.0) if self.flash > 0 else self.tint
        rig.draw(r, self.matrix(), tint=tint, joints=joints)


class BeltRun(Behaviour):
    """A run of belt (props length, fast) from where it stands along its yaw; it becomes belts on the
    grid when the level starts."""
    kind = "belt"

    def start(self):
        works = self.game.works
        d = F.dir_of(self.yaw)
        gx, gz = works.grid_pos(self)
        x, z = works.tile((gx, 0, gz))
        kind = "fast_belt" if self.props.get("fast") else "belt"
        for k in range(max(1, int(self.props.get("length", 4) or 1))):
            bx, bz = F.ahead(x, z, d, k)
            works.place(kind, bx, bz, d, y=float(self.pos[1]))
        self.remove()

    def draw(self, r):
        pass


class RailRun(BeltRun):
    """A run of rail (props length) from where it stands along its yaw; it becomes rails on the grid when
    the level starts (rails beside each other join up)."""
    kind = "rail"

    def start(self):
        works = self.game.works
        d = F.dir_of(self.yaw)
        gx, gz = works.grid_pos(self)
        x, z = works.tile((gx, 0, gz))
        for k in range(max(1, int(self.props.get("length", 4) or 1))):
            bx, bz = F.ahead(x, z, d, k)
            works.place("rail", bx, bz, d, y=float(self.pos[1]))
        self.remove()


class Cart(Behaviour):
    """A cart on the rails (props auto): on the rail where it stands, heading along its yaw. USE gets in
    (and sets it off) or out."""
    kind = "cart"
    animated = True
    reach = 1.8

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.cart = None
        self.roll = 0.0
        self.seat = 0.36
        self.solid = False
        if not self.name or self.name == self.kind.capitalize():
            self.name = "Cart"

    def start(self):
        self._place()

    def _place(self):
        if self.cart is not None:
            return True
        works = self.game.works
        gx, gz = works.grid_pos(self)
        x, z = works.tile((gx, 0, gz))
        q = works.factory.at(x, z)
        if q is None or q.kind != "rail":
            return False
        return works.add_cart(x, z, F.dir_of(self.yaw), bool(self.props.get("auto", True)), entity=self) is not None

    def attach(self, cart):
        self.cart = cart
        self._follow()

    def _follow(self):
        c, works = self.cart, self.game.works
        x, z, yaw = c.position()
        self.pos = _np((x, works.height(c.x, c.z, near=float(self.pos[1])), z))
        self.yaw = yaw

    def use(self, by):
        works = self.game.works
        if self.cart is None:
            return
        if works.riding is self:
            works.get_off()
        else:
            works.get_on(self)

    def update(self, dt):
        if self.cart is None:
            if not self._place():         # no rail yet: rails laid by entities after it come first
                return
        if self.cart.moving:
            self.roll += dt
        self._follow()

    def draw(self, r):
        if not self.visible or self.cart is None:
            return
        load = self.cart.load_count() / max(1, self.cart.capacity)
        load = 0.0 if load <= 0 else (0.5 if load < 0.6 else 1.0)
        spec = {"asset": "factory/cart", "variant": "cart", "seed": 0, "params": {"load": load}}
        rig = self.game.models.get(spec, self.team, True)
        joints = {j["part"]: self.roll * j["spin"] for j in rig.model.meta.get("joints", []) if j.get("spin")}
        tint = (1.0, 0.45, 0.45, 1.0) if self.flash > 0 else self.tint
        rig.draw(r, self.matrix(), tint=tint, joints=joints)


KINDS = {"machine": Machine, "belt": BeltRun, "rail": RailRun, "cart": Cart}
_entities.KINDS.update(KINDS)
