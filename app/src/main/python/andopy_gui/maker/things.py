"""The things in a level that a player in a headset can take hold of, in games made with the Game Maker: nothing in the
project has to say so. Chairs, crates, mugs and props that aren't too big have weight; the grip button takes them, and
letting go drops or throws them (harm to foes by weight and speed: andopy_gui.physics). Doors, cupboards, drawers and
lids go with the hand that has hold of them or pushes (andopy_gui.leaves). A gripped hand by a chest or a person is
USE; a hand on gold or a potion takes it.

    game.things.world                         # the physics.World, or None when it isn't seen through a headset (in a
                                              # level where nothing weighs anything, and once a friend has moved
                                              # something, it's there on a screen too)
    entity.body                              # an entity's physics.Body, if it can be picked up"""

import math
import random

import numpy as np

from andopy_gui import afoot, physics, procgen, vr
from andopy_gui.leaves import Leaf, Leaves
from andopy_gui.maker.grasp import Grasp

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


def _turn(R):
    """The axis and the angle of a rotation."""
    v = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    n = float(np.linalg.norm(v))
    return (v / n if n > 1e-6 else np.array([0.0, 1.0, 0.0])), math.atan2(n / 2, (np.trace(R) - 1) / 2)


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


def _drawers(model, but=()):
    """The drawers of a level's furniture: {name: (mesh, its place when it's shut, the way it slides, how far)}."""
    out = {}
    for j in model.meta.get("joints", ()):
        n = j["part"]
        if n in but or n not in model.parts or not _word(n).startswith("drawer") or j.get("type") == "rotate":
            continue
        p, far = model.parts[n], float(j["range"][1])
        if p.mesh is None or not p.mesh.tris or not far:
            continue
        at = np.array(model.world_matrix(n), float)
        over = np.array(model.world_matrix(p.parent), float) if p.parent in model.parts else np.eye(4)
        out[n] = p.mesh, at, at[:3, :3].T @ over[:3, "xyz".index(j["axis"])] * np.sign(far), abs(far)
    return out


def house_parts(placed):
    """What the level's buildings say stands loose in them (joinery's props), whatever it's called, as loose_parts()
    has it, in the buildings' own colours: {name: (its place, a mesh, shapes, kilograms, its own model)}."""
    out = {}
    for name, own, at in placed:
        for n in own.meta.get("props", ()):
            mesh = own.parts[n].mesh if n in own.parts else None
            if mesh is None or not mesh.tris:
                continue
            shapes = physics.fit(*_mesh(mesh), most=8)
            place = np.array(at, float) @ np.array(own.world_matrix(n), float)
            out[f"{name}/{n}"] = place, mesh, shapes, min(HEAVY, _weigh(shapes)), own
    return out


class _Loose:
    """A level's own thing."""

    def __init__(self, body, gpu, home, layout):
        self.body, self.gpu, self.home, self.layout, self.name = body, gpu, home, layout, "thing"


class Things:
    """One for a Game; it's there all along, and does nothing till there's a headset."""

    def __init__(self, game):
        self.game, self.world, self.level = game, None, None
        self.loose, self._still, self._foes, self._struck, self._doors = [], None, {}, {}, []
        self.blocks, self.leaves, self.drawers = None, None, []
        self.grasp = Grasp(self)                         # hands on people and creatures

    @property
    def wanted(self):
        g = self.game
        stage = vr.stage(g.view)
        there = stage is not None and stage.world.want or g.level.weightless or g.company.shifted
        return there and g.project.mode == "first_person" and not g.map2d.on

    # ------------------------------------------------------------------ making it
    def open(self):
        """Makes the level's world. Its loose things are drawn by this from now on, not with its walls."""
        g, lv = self.game, self.game.level
        from procibattle.mesh import Mesh
        self.close()
        self.level = lv
        self.entities = g.entities
        self.world = w = physics.World((0.0, 0.0, 0.0), view=g.view) if lv.weightless else physics.World(view=g.view)
        w.afar = 5.0 if lv.spec["environment"].get("afar") else None
        kept = getattr(lv, "_loose", None)
        if kept is None:
            model, movers = lv.model, lv.movers.parts
            if lv.asset.split("/")[0] == "voxel" or not getattr(model, "parts", None):
                kept = {}, None, None
            else:
                from procibattle.views import without_parts
                drawers = _drawers(model, movers)
                own = house_parts(lv.placed)
                loose = {**loose_parts(model, set(movers) | set(drawers) | set(own)), **own}
                rest = without_parts(model, sorted(set(loose) | set(movers) | set(drawers)))
                layout = procgen._layout(model)
                lays = {n: procgen._layout(q[4]) if len(q) > 4 else layout for n, q in loose.items()}
                gpu = {n: procgen._gpu(procgen._arrays(q[1].tris, lays[n])) for n, q in loose.items()}
                kept = {n: (q[0], gpu[n], *q[2:4], lays[n]) for n, q in loose.items()}, \
                    lv.still(set(loose) | set(movers) | set(drawers)), _mesh(rest.world_mesh())
                same = {}                                # (one desk's drawers are like another's)
                for mesh, *_ in drawers.values():
                    if id(mesh) not in same:
                        same[id(mesh)] = procgen._gpu(procgen._arrays(mesh.tris, layout)), physics.fit(*_mesh(mesh), 6)
                lv._drawers = [(n, *same[id(mesh)], at, axis, out)
                                                   for n, (mesh, at, axis, out) in drawers.items()]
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
        for n, (at, gpu, shapes, mass, layout) in loose.items():
            b = w.free(shapes, at, mass)
            b.data = _Loose(b, gpu, at, layout)
            b.data.key = n
            b.data.name = _word(n).replace("_", " ").removeprefix("prop ")
            self._lie(b, mass)
            self.loose.append(b.data)
        self._doors, self.leaves = [], Leaves(w)
        for it in lv.movers.items:                       # they shove what's in their way
            mesh, back = Mesh(), np.linalg.inv(np.array(lv.model.world_matrix(it["part"]), float))
            for n in lv.model.parts:
                up = n
                while up is not None and up != it["part"]:
                    up = lv.model.parts[up].parent if up in lv.model.parts else None
                if up is not None and lv.model.parts[n].mesh is not None:
                    mesh.merge(lv.model.parts[n].mesh, (back @ np.array(lv.model.world_matrix(n), float)).tolist())
            if mesh.tris:
                shut, wide = (np.array(lv.movers.matrix(dict(it, open=k)), float) for k in (0.0, 1.0))
                by, slide = np.linalg.inv(shut) @ wide, it["type"] != "rotate"
                axis, much = (by[:3, 3], None) if slide else _turn(by[:3, :3])
                much = float(np.linalg.norm(axis)) if slide else much
                if much > 1e-3:
                    x = self.leaves.add(physics.fit(*_mesh(mesh), most=6), shut, it["kind"], axis, (0.0, much), slide,
                                        it)
                    x.set(it["open"])
                    self._doors.append(x)
        self.drawers = []
        for n, gpu, shapes, at, axis, out in getattr(lv, "_drawers", ()):
            x = self.leaves.add(shapes, at, "drawer", axis, (0.0, out), True, {"part": n, "pos": at[:3, 3], "gpu": gpu})
            self.drawers.append(x)
        self._seen = set()
        for e in self.entities:
            self._entity(e)

    def _lie(self, body, mass):
        """It stays where it stands; or drifts off, where nothing keeps it there."""
        if self.level.weightless:
            r = random.Random(body.i)
            at = body.matrix[:3, 3] + [r.uniform(-0.05, 0.05) for _ in range(3)]
            body.knock([mass * v for v in (r.uniform(-0.1, 0.1), r.uniform(0.03, 0.14), r.uniform(-0.1, 0.1))], at)
        else:
            body.rest()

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
        self._lie(e.body, mass)
        e._put = e.pos.copy(), e.yaw

    def close(self):
        self.grasp.close()
        if self.world is None:
            return
        for e in self.entities:
            e.body = None
        if self._still is not None:
            self.level.static = self._still
        self.world.close()
        self.world, self.level, self.loose, self._still, self._foes = None, None, [], None, {}
        for x in self._doors:
            x.data["by_hand"] = False
        self.blocks, self.leaves, self._doors, self.drawers = None, None, [], []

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
        eye = g.player.pos + np.array((0.0, 1.6 + g.player.lift, 0.0))
        self.grasp.step(dt, eye)
        self._swing(dt)
        if self.blocks is not None:
            self.blocks.step(g.player.pos)
        g.company.lies(dt)
        w.step(dt, eye)
        self.leaves.after()
        self.grasp.after()
        for e in g.entities:
            body = e.body
            if body is not None and (not body.asleep or np.abs(body.p - e.pos).max() > 1e-3):
                m = body.matrix                          # (a friend may have laid it there)
                e.pos = m[:3, 3].astype(np.float32)
                e.yaw = math.degrees(math.atan2(m[0, 2], m[2, 2]))
                e._put = e.pos.copy(), e.yaw
        self._lost()
        self._hits()
        if w.hands is not None and g.talking is None and g.shop is None:
            self._reach()

    def _swing(self, dt):
        """Doors, cupboards and lids, by hand; or as the game has them."""
        g = self.game
        for x in self._doors:
            x.locked = bool(x.data["locked"])
            if abs(x.share - x.data["open"]) > 1e-4:     # (it has opened by itself)
                x.set(x.data["open"])
        climber = getattr(g.mode, "climber", None)
        if climber is not None and climber.held:
            return
        self.leaves.step(dt)
        for x in self._doors:
            x.data["by_hand"] = x.by_hand
            if x.by_hand:
                x.data["open"] = x.data["target"] = x.share
        for what, x in self.leaves.events:
            at, lid = x.data["pos"], x.kind == "lid"
            if x.kind == "drawer":
                if what in ("take", "end"):
                    g.play("lever", 0.25, 0.8 if what == "take" else 0.6, at=at)
            elif what == "take" and x.share < 0.05:
                g.play("chest_open" if lid else "door_creak", 0.35, 1.1, at=at)
            elif what == "end" and x.share < 0.5:
                g.play("door_slam", 0.3, 1.5 if lid else 1.2, at=at)
            elif what == "locked":
                g.play("gate_rattle", 0.6, at=at)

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
            if "grip" not in hand.pressed or side.held is not None or self.grasp.has(hand.side):
                continue
            climber = getattr(g.mode, "climber", None)
            got = self.use_of(side) if climber is None or not climber.held else None
            if got is None or isinstance(got, Leaf):     # (those see to themselves: _swing)
                continue
            hand.buzz(0.4, 0.03)
            with g.company.acting(got):
                g._safe(got.use, g.player)

    def use_of(self, side):
        """What a squeeze of this hand would use, not carry: an entity, a door or a lid (a Leaf), or None."""
        best, p = None, side.body.p
        if not side.hand.here:
            return None
        for e in self.game.entities:
            if e.alive and e.usable:
                flat = math.hypot(e.pos[0] - p[0], e.pos[2] - p[2])
                far = max(flat - 0.3 * e.scale, abs(p[1] - e.pos[1] - 0.9) - 0.9)
                if far < 0.35 and (best is None or far < best[0]):
                    best = far, e
        return best[1] if best is not None else self.leaves.near(p) if self.leaves is not None else None

    def draw(self, r):
        """The level's loose things (its props draw themselves)."""
        if self.world is None or not (self.loose or self.drawers):
            return
        tex = procgen.texture(procgen._layout(self.level.model), team="blue")
        for x in self.drawers:
            r.draw(x.data["gpu"], x.matrix, tex)
        for t, m in zip(self.loose, self.world.matrices([t.body for t in self.loose])):
            r.draw(t.gpu, m, procgen.texture(t.layout, team="blue"))
