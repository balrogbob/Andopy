"""The things in a level that a player in a headset can take hold of, in games made with the Game Maker: nothing in the
project has to say so. Chairs, crates, mugs and props that aren't too big have weight; the grip button takes them, and
letting go drops or throws them (harm to foes by weight and speed: andopy_gui.physics). A gripped hand by a chest, a
person or a lever is USE, and by a lid it lifts it; a hand on gold or a potion takes it.

    game.things.world                         # the physics.World, or None when it isn't seen through a headset
    entity.body                              # an entity's physics.Body, if it can be picked up"""

import math

import numpy as np

from andopy_gui import afoot, physics, procgen, vr

__all__ = ["Things", "loose_parts"]

FOE = 8                                      # their layer: things strike them, hands go through
BIG, HEAVY = 1.7, 120.0                      # metres and kilograms: more than that stays where it is
DENSE = 70.0                                 # kg for a cubic metre: a tenth of that weighs a fifth, as hollow things do
STAYS = ("cobweb", "rug", "carpet", "chain", "banner", "curtain", "basin", "sink", "toilet", "urinal", "shower", "bath",
         "counter", "run", "stair", "ladder", "door", "gate", "window", "fire", "hearth", "chimney", "oven", "stove",
         "light", "lamp", "chandelier", "sconce", "candle", "pipe", "vent", "duct", "panel", "sign", "board", "rail",
         "fence", "post", "pillar", "column", "arch", "wall", "floor", "ceiling", "roof", "tree", "bush", "grass",
         "pool", "water", "track", "switch", "valve", "tap", "throne", "altar", "statue", "grave", "tomb", "hatch",
         "blood", "stain", "decal", "crack", "web", "vine", "moss", "root", "mount", "shelf", "poster", "painting",
         "trapdoor", "lift", "cage", "bed")


def _word(name):
    return name.split("/")[-1].rstrip("0123456789").rstrip("_").lower()


def _stays(name):
    return any(b == s or b == s + "s" for b in _word(name).split("_") for s in STAYS)


def _mesh(mesh):
    """(corners, triangles) of a procibattle mesh."""
    p = np.array([t[0] + t[1] + t[2] for t in mesh.tris], float).reshape(-1, 3)
    return p, np.arange(len(p)).reshape(-1, 3)


def _weigh(shapes):
    """Kilograms, by the boxes round its pieces."""
    total = 0.0
    for s in shapes:
        size = s.size if isinstance(s, physics.Box) else np.ptp(np.asarray(s.points), axis=0)
        total += float(np.prod(size))
    return min(HEAVY * 2, max(0.15, DENSE * total ** (2 / 3)))


def loose_parts(model, but=()):
    """What of a level's model could be picked up: {name: (its place, a mesh, shapes, kilograms)}, by the name of the
    part that it's all under. but: parts that mustn't be (doors and lids, that have joints)."""
    from procibattle.mesh import Mesh
    under = {}
    for n in model.parts:
        up = model.parts[n].parent
        while up is not None and up in model.parts:
            under.setdefault(up, []).append(n)
            up = model.parts[up].parent
    out, taken = {}, set()
    for n in model.parts:
        if n + "/body" not in model.parts or n in taken or _stays(n):
            continue
        parts = [n, *under.get(n, ())]
        if any(p in but for p in parts):
            continue
        at = np.array(model.world_matrix(n), float)
        back, mesh = np.linalg.inv(at), Mesh()
        for p in parts:
            if model.parts[p].mesh is not None and model.parts[p].mesh.tris:
                mesh.merge(model.parts[p].mesh, (back @ np.array(model.world_matrix(p), float)).tolist())
        if not mesh.tris:
            continue
        points, tris = _mesh(mesh)
        if float(np.ptp(points, axis=0).max()) > BIG:
            continue
        shapes = physics.fit(points, tris, most=8)
        mass = _weigh(shapes)
        if mass > HEAVY:
            continue
        out[n] = at, mesh, shapes, mass
        taken.update(parts)
    return out


class _Loose:
    """A level's own thing."""

    def __init__(self, body, gpu, home):
        self.body, self.gpu, self.home, self.name = body, gpu, home, "thing"


class Things:
    """One for a Game; it's there all along, and does nothing till there's a headset."""

    def __init__(self, game):
        self.game, self.world, self.level = game, None, None
        self.loose, self._still, self._foes, self._struck, self._doors = [], None, {}, {}, []
        self.blocks = None

    @property
    def wanted(self):
        g = self.game
        stage = vr.stage(g.view)
        return stage is not None and stage.world.want and g.project.mode == "first_person" and not g.map2d.on

    # ------------------------------------------------------------------ making it
    def open(self):
        """Makes the level's world. Its loose things are drawn by this from now on, not with its walls."""
        g, lv = self.game, self.game.level
        from procibattle.mesh import Mesh
        self.close()
        self.level = lv
        self.entities = g.entities
        self.world = w = physics.World(view=g.view)
        kept = getattr(lv, "_loose", None)
        if kept is None:
            model, movers = lv.model, lv.movers.parts
            if lv.asset.split("/")[0] == "voxel" or not getattr(model, "parts", None):
                kept = {}, None, None
            else:
                from procibattle.views import without_parts
                loose = loose_parts(model, movers)
                rest = without_parts(model, sorted(set(loose) | set(movers)))
                layout = procgen._layout(model)
                gpu = {n: procgen._gpu(procgen._arrays(m.tris, layout)) for n, (_, m, _, _) in loose.items()}
                kept = {n: (at, gpu[n], shapes, mass) for n, (at, _, shapes, mass) in loose.items()}, \
                    procgen.Static(rest, team="blue"), _mesh(rest.world_mesh())
            lv._loose = kept
        loose, static, ground = kept
        if ground is not None:
            w.fixed(physics.Mesh(*ground))
        elif getattr(lv, "voxels", None) is not None:    # a block world: the blocks round you, and its bottom
            w.fixed(physics.Floor(0.0))
            self.blocks = afoot.Blocks(w, lv.voxels)
            self.blocks.step(g.player.pos)
        if static is not None:
            self._still, lv.static = lv.static, static
        self.loose = []
        for n, (at, gpu, shapes, mass) in loose.items():
            b = w.free(shapes, at, mass)
            b.data = _Loose(b, gpu, at)
            b.data.name = _word(n).replace("_", " ")
            b.rest()
            self.loose.append(b.data)
        self._doors = []
        for it in lv.movers.items:                       # they shove what's in their way
            mesh, back = Mesh(), np.linalg.inv(np.array(lv.model.world_matrix(it["part"]), float))
            for n in lv.model.parts:
                up = n
                while up is not None and up != it["part"]:
                    up = lv.model.parts[up].parent if up in lv.model.parts else None
                if up is not None and lv.model.parts[n].mesh is not None:
                    mesh.merge(lv.model.parts[n].mesh, (back @ np.array(lv.model.world_matrix(n), float)).tolist())
            if mesh.tris:
                b = w.moved(physics.fit(*_mesh(mesh), most=6), lv.movers.matrix(it))
                self._doors.append((it, b, it["open"]))
        self._seen = set()
        for e in self.entities:
            self._entity(e)

    def _entity(self, e):
        """A prop that a hand can lift, if it's one."""
        self._seen.add(e)
        if e.kind != "prop" or not e.model or not e.alive or e.animated or _stays(str(e.model.get("asset", ""))) \
                or e.props.get("fixed"):
            return
        points, tris = self._model(e)
        points = points * e.scale
        if not len(points) or float(np.ptp(points, axis=0).max()) > BIG:
            return
        shapes = physics.fit(points, tris, most=8)
        mass = float(e.props.get("mass", 0) or 0) or _weigh(shapes)
        if mass > HEAVY:
            return
        e.body = self.world.free(shapes, procgen.yaw_matrix(*e.pos, e.yaw), mass)
        e.body.data = e
        e.body.rest()
        e._put = e.pos.copy(), e.yaw

    def close(self):
        if self.world is None:
            return
        for e in self.entities:
            e.body = None
        if self._still is not None:
            self.level.static = self._still
        self.world.close()
        self.world, self.level, self.loose, self._still, self._foes = None, None, [], None, {}
        self.blocks = None

    # ------------------------------------------------------------------ playing
    def step(self, dt):
        g = self.game
        if not self.wanted:
            self.close()
            return
        if self.world is None or self.level is not g.level or self.entities is not g.entities:
            self.open()
        w = self.world
        for e in g.entities:
            body = e.body
            if e.kind in ("enemy", "unit", "npc", "animal"):
                self._foe(e)
            elif e not in self._seen:                    # (come since)
                self._entity(e)
            elif body is not None:
                if not e.alive:
                    body.remove()
                    e.body = None
                elif np.abs(e.pos - e._put[0]).max() > 1e-4 or e.yaw != e._put[1]:       # a script has moved it
                    body.put(procgen.yaw_matrix(*e.pos, e.yaw))
        for e in [e for e in self._foes if not e.alive or e not in g.entities]:
            self._foes.pop(e).remove()
        for k, (it, b, was) in enumerate(self._doors):
            if it["open"] != was:
                b.go_to(self.level.movers.matrix(it))
                self._doors[k] = it, b, it["open"]
        if self.blocks is not None:
            self.blocks.step(g.player.pos)
        eye = g.player.pos + np.array((0.0, 1.6 + g.player.lift, 0.0))
        w.step(dt, eye)
        for e in g.entities:
            body = e.body
            if body is not None and not body.asleep:
                m = body.matrix
                e.pos = m[:3, 3].astype(np.float32)
                e.yaw = math.degrees(math.atan2(m[0, 2], m[2, 2]))
                e._put = e.pos.copy(), e.yaw
        self._lost()
        self._hits()
        if w.hands is not None and g.talking is None and g.shop is None:
            self._reach()

    def _model(self, e):
        """(corners, triangles): none if its model can't be made (drawing it says why)."""
        try:
            return _mesh(self.game.models.model(e.model).world_mesh())
        except Exception:  # noqa: BLE001
            return np.zeros((0, 3)), np.zeros((0, 3), int)

    def _foe(self, e):
        b = self._foes.get(e)
        if not e.alive or not e.visible:
            return
        high, wide = 1.7 * e.scale, 0.3 * e.scale
        if b is None:
            if e.model:
                corners = self._model(e)[0]
                size = np.ptp(corners, axis=0) * e.scale if len(corners) else np.full(3, high)
                high, wide = float(size[1]), max(0.15, min(float(size[1]) / 2, float(max(size[0], size[2])) * 0.35))
            b = self._foes[e] = self.world.moved(physics.Rod((0, wide, 0), (0, max(wide + 0.01, high - wide), 0), wide),
                                                 physics.matrix(e.pos), layer=FOE, hits=physics.THINGS)
            b.data = e
        b.go_to(physics.matrix(e.pos))

    def _lost(self):
        """What has gone through the floor comes back to where it stood."""
        low = float(self.level.bounds[0][1]) - 6.0
        for t in self.loose:
            if not t.body.asleep and t.body.p[1] < low:
                t.body.put(t.home)

    def _hits(self):
        g, now = self.game, self.game.time
        for h in self.world.hits:
            if h.speed < 0.8:
                continue
            for foe, thing in ((h.a, h.b), (h.b, h.a)):
                if foe is None or thing is None or foe not in self._foes.values() or thing.kind != physics.FREE:
                    continue
                mine = thing.held or thing.thrown is not None
                harm = h.harm(foe) if mine and foe.data.kind in ("enemy", "unit") else 0.0
                if harm > 0 and now - self._struck.get((foe.i, thing.i), -9.0) > 0.4:
                    self._struck[foe.i, thing.i] = now
                    g.harm(foe.data, harm, g.player)
                    g.play("blunt_hit", 0.7, at=h.p)
            if now - self._struck.get("sound", -9.0) > 0.06 and h.push > 0.05:
                self._struck["sound"] = now
                heavy = min(1.0, h.push / 20.0)
                g.play("footstep_wood", min(0.8, 0.1 + 0.12 * h.speed), 1.5 - 0.8 * heavy, at=h.p)

    def _reach(self):
        """Hands on what isn't to be carried: gold, chests, people, levers, lids."""
        g = self.game
        for side in self.world.hands.sides:
            hand = side.hand
            if not hand.here:
                continue
            p = side.body.p
            for e in list(g.entities):
                if e.kind == "pickup" and e.alive and np.linalg.norm(e.pos + (0, 0.35, 0) - p) < 0.4:
                    with g.company.acting(e):
                        g._safe(e.touched, g.player)
            if "grip" not in hand.pressed or side.held is not None:
                continue
            climber = getattr(g.mode, "climber", None)
            got = self.use_of(side) if climber is None or not climber.held else None
            if got is None:
                continue
            hand.buzz(0.4, 0.03)
            if isinstance(got, dict):                    # a lid
                got["target"] = 0.0 if got["target"] else 1.0
                g.play("chest_open", 0.6, at=got["pos"])
            else:
                with g.company.acting(got):
                    g._safe(got.use, g.player)

    def use_of(self, side):
        """What a squeeze of this hand would use, not take: an entity, a lid of the level's, or None."""
        best, p = None, side.body.p
        if not side.hand.here:
            return None
        for e in self.game.entities:
            if e.alive and e.usable:
                flat = math.hypot(e.pos[0] - p[0], e.pos[2] - p[2])
                far = max(flat - 0.3 * e.scale, abs(p[1] - e.pos[1] - 0.9) - 0.9)
                if far < 0.35 and (best is None or far < best[0]):
                    best = far, e
        return best[1] if best is not None else next(iter(self.level.movers.near(p, 0.6, "lid")), None)

    def draw(self, r):
        """The level's loose things (its props draw themselves)."""
        if self.world is None or not self.loose:
            return
        tex = procgen.texture(procgen._layout(self.level.model), team="blue")
        for t, m in zip(self.loose, self.world.matrices([t.body for t in self.loose])):
            r.draw(t.gpu, m, tex)
