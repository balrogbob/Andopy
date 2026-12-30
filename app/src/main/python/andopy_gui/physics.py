"""Things that fall, stack, swing and can be picked up: rigid bodies in native code (andopy_phys.c), for any 3D game.

    from andopy_gui import physics as P
    world = P.World()                                   # gravity is 9.8 m/s2 down; y is up, in metres
    world.fixed(P.Floor())                              # what never moves: a floor, a room's triangles (P.Mesh)
    crate = world.free(P.Box((0.5, 0.5, 0.5)), at=(0, 1, 0), mass=12)
    mug = world.free(P.fit(mesh.pos, mesh.idx), at=(0, 1.3, 0), mass=0.3)     # the solids a model's made of
    lid = world.free(P.Box((0.5, 0.04, 0.5)), at=(0, 2, 0), mass=2)
    world.hinge(None, lid, at=(0, 2, -0.25), axis=(1, 0, 0), ends=(-1.6, 0), friction=0.5)

    world.step(dt)                                      # once a frame, whatever dt is
    crate.matrix                                        # 4x4, rows first; world.matrices(bodies) gives many at once
    for hit in world.hits: hit.a, hit.b, hit.speed      # what struck what in that step; hit.harm for damage

Joints: world.hinge, slide, pin and weld (None: to the world itself). ends keep it between two values, friction keeps
it where it's left, spring draws it back, and snap=True makes it a switch: it goes to whichever end is nearer.
joint.value is how far it is, in radians or metres.

A hand is a Grip: it takes hold of what's near and carries it, no harder than an arm can, and lets go with the speed
it had: that's a throw. In a headset the player has both of theirs in the world, with nothing more to do, if the world
knows the game's view: P.World(view=view). world.hands is a Hands then (see its doc), else None.

    grip = P.Grip(world)
    grip.at(matrix, dt)                                 # where the hand is, each frame before world.step()
    grip.take()                                         # the Body it took, or None; grip.held
    grip.drop()

Thrown things do harm by what they weigh and how fast they go, in steps, so that a game's easy to balance: LIGHT,
MEDIUM and HEAVY, and let fall, tossed or thrown hard. Slower than that it does none.
"""

import ctypes
import math

import numpy as np

from andopy_gui import _platform, afar

__all__ = ["World", "Body", "Joint", "Grip", "Hands", "Hit", "Ball", "Box", "Rod", "Can", "Solid", "Floor", "Mesh",
           "fit", "harm", "quaternion", "matrix"]

FIXED, MOVED, FREE = 1, 2, 3
_PIN, _WELD, _HINGE, _SLIDE, _PULL = 1, 2, 3, 4, 5
ALL = 0xffffffff
THINGS, HAND, PLAYER = 1, 2, 4                           # layers: what a body's of
WEIGHTS = ((1.0, "light", 2.0), (6.0, "medium", 6.0), (math.inf, "heavy", 15.0))        # up to kg: its name, harm
SPEEDS = ((1.5, "set down", 0.0), (4.0, "dropped", 0.5), (9.0, "tossed", 1.0), (math.inf, "thrown hard", 2.0))


def harm(mass, speed):
    """What a thing of so much mass does to whoever it strikes at so many m/s (times what a game likes)."""
    return next(h for most, _, h in WEIGHTS if mass <= most) * next(k for most, _, k in SPEEDS if speed < most)


class PhysicsError(RuntimeError):
    pass


class _HitC(ctypes.Structure):
    _fields_ = [("a", ctypes.c_int), ("b", ctypes.c_int), ("p", ctypes.c_float * 3), ("n", ctypes.c_float * 3),
                ("speed", ctypes.c_float), ("push", ctypes.c_float)]


_lib = None


def _load():
    global _lib
    if _lib is not None:
        return _lib
    lib = _platform.load_library("andopy_voxel", "ANDOPY_VOXEL_LIB", PhysicsError)
    if not hasattr(lib, "ap_new"):
        raise PhysicsError("this andopy_voxel library has no physics: build it again")
    W, I, D, U, A = ctypes.c_void_p, ctypes.c_int, ctypes.c_double, ctypes.c_uint, ctypes.c_void_p
    for name, res, args in (
            ("ap_new", W, [D] * 3), ("ap_free", None, [W]), ("ap_gravity", None, [W, D, D, D]),
            ("ap_body", I, [W, I, A, A]), ("ap_ball", I, [W, I, D, D, D, D]), ("ap_rod", I, [W, I, A, A, D]),
            ("ap_floor", I, [W, I, D, D, D, D]), ("ap_solid", I, [W, I, A, I]),
            ("ap_box", I, [W, I, A, A, D, D, D]), ("ap_mesh", I, [W, I, A, I, A, I]), ("ap_ready", I, [W, I, D]),
            ("ap_unjoin", None, [W, I]), ("ap_remove", None, [W, I]),
            ("ap_like", None, [W, I, D, D, D, D, D, U, U, I]), ("ap_put", None, [W, I, A, A]),
            ("ap_move", None, [W, I, A, A]), ("ap_speed", None, [W, I, A, A]), ("ap_knock", None, [W, I, A, A]),
            ("ap_push", None, [W, I, A, A, A]), ("ap_get", I, [W, I, A]), ("ap_matrices", None, [W, A, I, A]),
            ("ap_awake", I, [W]),
            ("ap_rest", None, [W, I]), ("ap_join", I, [W, I, I, I, A, A, I]), ("ap_ends", None, [W, I, D, D, D]),
            ("ap_spring", None, [W, I, D, D, D, D, I]), ("ap_pull", None, [W, I, A, A, D, D]),
            ("ap_value", D, [W, I]), ("ap_strain", D, [W, I]), ("ap_step", I, [W, D, I]),
            ("ap_hits", I, [W, A, I]), ("ap_touching", I, [W, I, A, A, I]),
            ("ap_ray", I, [W, A, A, D, U, I, A]), ("ap_near", I, [W, A, D, U, A, A, I]),
            ("ap_hold", I, [W, A, D, D, D, U, A])):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = res, args
    _lib = lib
    return lib


def _d(v):
    """Doubles for C: kept by whoever calls till it returns."""
    return np.ascontiguousarray(v, np.float64)


# --------------------------------------------------------------------------- places

def quaternion(R):
    """A 3x3 matrix's quaternion (x, y, z, w)."""
    R = np.asarray(R, float)
    t = R[0, 0] + R[1, 1] + R[2, 2]
    if t > 0:
        s = math.sqrt(t + 1) * 2
        q = (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s, s / 4
    else:
        i = max(range(3), key=lambda k: R[k, k])
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(max(1e-12, 1 + R[i, i] - R[j, j] - R[k, k])) * 2
        q = [0.0] * 4
        q[i], q[j], q[k], q[3] = s / 4, (R[j, i] + R[i, j]) / s, (R[k, i] + R[i, k]) / s, (R[k, j] - R[j, k]) / s
    return np.array(q)


def matrix(p=(0.0, 0.0, 0.0), q=(0.0, 0.0, 0.0, 1.0)):
    """A 4x4 matrix from a place and a quaternion."""
    x, y, z, w = q
    m = np.eye(4)
    m[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                 [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                 [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    m[:3, 3] = p
    return m


def _where(at):
    """(place, quaternion) of a place, a (place, quaternion) or a 4x4 matrix."""
    if at is None:
        return _d((0, 0, 0)), _d((0, 0, 0, 1))
    if isinstance(at, np.ndarray) and at.shape == (4, 4):
        return _d(at[:3, 3]), quaternion(at[:3, :3])
    if len(at) == 2:
        return _d(at[0]), _d(at[1])
    return _d(at), _d((0, 0, 0, 1))


def _back(m):
    o = np.eye(4)
    o[:3, :3] = m[:3, :3].T
    o[:3, 3] = -m[:3, :3].T @ m[:3, 3]
    return o


def _facing(axis):
    """A quaternion whose z is this way."""
    z = np.asarray(axis, float) / np.linalg.norm(axis)
    x = np.cross((0, 1, 0) if abs(z[1]) < 0.9 else (1, 0, 0), z)
    x /= np.linalg.norm(x)
    return quaternion(np.stack([x, np.cross(z, x), z], 1))


# --------------------------------------------------------------------------- shapes, in a body's own space

class Ball:
    def __init__(self, r, at=(0.0, 0.0, 0.0)):
        self.r, self.at = r, at

    def _add(self, lib, w, i):
        return lib.ap_ball(w, i, *map(float, self.at), self.r)


class Box:
    """size: how wide, high and deep. at: its middle, or a 4x4 matrix."""

    def __init__(self, size, at=None):
        self.size, self.at = size, at

    def _add(self, lib, w, i):
        p, q = _where(self.at)
        return lib.ap_box(w, i, p.ctypes.data, q.ctypes.data, *(float(s) / 2 for s in self.size))


class Rod:
    """A capsule, from a to b, r thick each way."""

    def __init__(self, a, b, r):
        self.a, self.b, self.r = a, b, r

    def _add(self, lib, w, i):
        a, b = _d(self.a), _d(self.b)
        return lib.ap_rod(w, i, a.ctypes.data, b.ctypes.data, self.r)


class Solid:
    """The convex solid round some points (of many, about two dozen of the outermost)."""

    def __init__(self, points):
        self.points = np.asarray(points, float).reshape(-1, 3)

    def _add(self, lib, w, i):
        p = _d(self.points)
        return lib.ap_solid(w, i, p.ctypes.data, len(p))


class Can(Solid):
    """A cylinder, upright: r round, high from bottom to top. at: its middle, or a 4x4 matrix."""

    def __init__(self, r, high, at=None, sides=12):
        a = np.arange(sides) * 2 * math.pi / sides
        ring = np.stack([np.cos(a) * r, np.zeros(sides), np.sin(a) * r], 1)
        m = matrix(*_where(at))
        points = np.concatenate([ring - (0, high / 2, 0), ring + (0, high / 2, 0)])
        super().__init__(points @ m[:3, :3].T + m[:3, 3])


class Floor:
    """Everything under a height, for ever (or behind any plane: normal, and how far along it)."""

    def __init__(self, height=0.0, normal=(0.0, 1.0, 0.0)):
        self.height, self.normal = height, normal

    def _add(self, lib, w, i):
        return lib.ap_floor(w, i, *map(float, self.normal), self.height)


class Mesh:
    """Triangles as they are, for what never moves: a room, a stretch of ground."""

    def __init__(self, points, triangles):
        self.points, self.triangles = np.asarray(points, float).reshape(-1, 3), np.asarray(triangles).reshape(-1, 3)

    def _add(self, lib, w, i):
        p, t = _d(self.points), np.ascontiguousarray(self.triangles, np.int32)
        return lib.ap_mesh(w, i, p.ctypes.data, len(p), t.ctypes.data, len(t))


def fit(points, triangles=None, most=12):
    """Shapes for a model: a solid round each of the pieces that it's put together from (a chair's seat, its back and
    each leg), no more than `most` of them. With no triangles, one round all of it."""
    p = np.asarray(points, float).reshape(-1, 3)
    if triangles is None or not len(p):
        return [_round(p)]
    t = np.asarray(triangles).reshape(-1, 3)
    size = float(np.linalg.norm(p.max(0) - p.min(0))) or 1.0
    _, same = np.unique(np.round(p / (size * 1e-4)).astype(np.int64), axis=0, return_inverse=True)
    t = same.reshape(-1)[t]
    piece = np.arange(same.max() + 1)
    while True:                                          # what shares a corner is one piece
        low = piece[t].min(1)
        new = piece.copy()
        for k in range(3):
            np.minimum.at(new, t[:, k], low)
        new = new[new]
        if (new == piece).all():
            break
        piece = new
    of = piece[same.reshape(-1)]
    pieces = [p[of == k] for k in np.unique(piece[t])]
    boxes = [(q.min(0), q.max(0)) for q in pieces]
    big = [float(np.prod(np.maximum(b - a, size * 0.005))) for a, b in boxes]
    order, kept = sorted(range(len(pieces)), key=lambda k: -big[k]), []
    for k in order:
        a, b = boxes[k]
        slack = size * 0.02
        if any((a >= boxes[o][0] - slack).all() and (b <= boxes[o][1] + slack).all() for o in kept) and \
                big[k] < 0.05 * big[order[0]]:
            continue                                     # (a small thing on or in a bigger one)
        kept.append(k)
    if len(kept) > most:                                 # the small ones go with whichever's nearest
        heads, groups = kept[:most], {k: [pieces[k]] for k in kept[:most]}
        for k in kept[most:]:
            mid = pieces[k].mean(0)
            groups[min(heads, key=lambda h: np.linalg.norm(np.clip(mid, *boxes[h]) - mid))].append(pieces[k])
        return [_round(np.concatenate(g)) for g in groups.values()]
    return [_round(pieces[k]) for k in kept]


def _round(p):
    lo, hi = p.min(0), p.max(0)
    size = hi - lo
    least = max(0.004, float(size.max()) * 0.01)
    if (size < least).any():                             # flat: it's given some thickness
        mid, half = (lo + hi) / 2, np.maximum(size, least) / 2
        return Box(2 * half, mid)
    ends = np.minimum(np.abs(p - lo), np.abs(p - hi)).max(1)
    if (ends < size.max() * 0.002).all():                # nothing but the corners of a box
        return Box(size, (lo + hi) / 2)
    return Solid(p)


# --------------------------------------------------------------------------- the world

class Hit:
    """Two bodies that struck: a and b (b None: gone since), where (p), the way from a to b (n), speed in m/s, and how
    hard (push, N s)."""

    __slots__ = ("a", "b", "p", "n", "speed", "push")

    def __init__(self, a, b, p, n, speed, push):
        self.a, self.b, self.p, self.n, self.speed, self.push = a, b, p, n, speed, push

    def other(self, body):
        return self.b if self.a is body else self.a

    def harm(self, body):
        """The harm to body: what the other one weighs, and how fast they met (see the module's doc)."""
        o = self.other(body)
        return harm(o.mass, self.speed) if o is not None and o.kind == FREE else 0.0

    def __repr__(self):
        return f"<Hit {self.a} {self.b} {self.speed:.1f} m/s>"


class World:
    """Everything that touches. rate: how small its steps are, at the most (seconds). view: the game's, for the
    player's hands in a headset."""

    def __init__(self, gravity=(0.0, -9.81, 0.0), rate=1 / 60, substeps=4, view=None):
        self.view, self.hands = view, None
        self._lib = _load()
        self.rate, self.substeps = rate, substeps
        self._w = self._lib.ap_new(*map(float, gravity))
        self.bodies = {}                                 # by number
        self.joints = {}
        self.hits = []
        self.leaves = None                               # its doors and drawers, if it has any (andopy_gui.leaves)
        self.afar = None                                 # how far off a hand can take things (andopy_gui.afar)
        self._gravity = tuple(gravity)

    @property
    def gravity(self):
        return self._gravity

    @gravity.setter
    def gravity(self, g):
        self._gravity = tuple(map(float, g))
        self._lib.ap_gravity(self._w, *self._gravity)

    def close(self):
        if self._w:
            self._lib.ap_free(self._w)
            self._w = None
            self.bodies, self.joints = {}, {}

    def __del__(self):
        try:
            self.close()
        except Exception:  # noqa: BLE001  (Python itself is ending)
            pass

    # -- bodies

    def _body(self, kind, shapes, at, mass, density, **like):
        p, q = _where(at)
        i = self._lib.ap_body(self._w, kind, p.ctypes.data, q.ctypes.data)
        shapes = shapes if isinstance(shapes, (list, tuple)) else [shapes]
        made = sum(s._add(self._lib, self._w, i) == 0 for s in shapes)
        b = Body(self, i, kind)
        b.shapes = shapes
        if not made or self._lib.ap_ready(self._w, i, float(mass or 1.0)):
            self._lib.ap_remove(self._w, i)
            raise ValueError("nothing solid to make a body of")
        b.mass = float(mass or 1.0) if kind == FREE else math.inf
        self.bodies[i] = b
        b.like(**like)
        return b

    def free(self, shapes, at=None, mass=1.0, **like):
        """A thing that falls and is pushed about: shapes (one or a list), where, and what it weighs in kg. like: see
        Body.like()."""
        return self._body(FREE, shapes, at, mass, None, **like)

    def fixed(self, shapes, at=None, **like):
        """What never moves."""
        return self._body(FIXED, shapes, at, None, None, **like)

    def moved(self, shapes, at=None, **like):
        """What goes where the game takes it (body.go_to()), pushing what's in its way: a lift, a player."""
        return self._body(MOVED, shapes, at, None, None, **like)

    def matrices(self, bodies):
        """(n, 4, 4) float32: where they all are."""
        which = np.array([b.i for b in bodies], np.int32)
        out = np.empty((len(which), 4, 4), np.float32)
        self._lib.ap_matrices(self._w, which.ctypes.data, len(which), out.ctypes.data)
        return out

    # -- joints

    def _join(self, kind, a, b, at, axis=(0.0, 0.0, 1.0), collide=False):
        p, q = _d(b.p if at is None else at), _facing(axis)
        j = self._lib.ap_join(self._w, kind, a.i if a is not None else 0, b.i, p.ctypes.data, q.ctypes.data,
                              int(collide))
        if not j:
            raise ValueError("those can't be joined")
        self.joints[j] = out = Joint(self, j, kind, a, b)
        return out

    def pin(self, a, b, at=None, collide=False):
        """Holds b to a at a place, free to turn there: a chain's link, a rope's end."""
        return self._join(_PIN, a, b, at, collide=collide)

    def weld(self, a, b, at=None):
        return self._join(_WELD, a, b, at)

    def hinge(self, a, b, at, axis, ends=None, friction=0.0, spring=0.0, rest=0.0, damp=1.0, most=math.inf, snap=False,
              collide=False):
        """b turns on a about axis: a door, a lever, a switch (snap). ends: (least, most) radians from how it is now."""
        j = self._join(_HINGE, a, b, at, axis, collide)
        return j.set(ends, friction, spring, rest, damp, most, snap)

    def slide(self, a, b, axis, at=None, ends=None, friction=0.0, spring=0.0, rest=0.0, damp=1.0, most=math.inf,
              snap=False, collide=False):
        """b goes along axis on a: a drawer, a button, a throttle. ends: metres from how it is now."""
        j = self._join(_SLIDE, a, b, at, axis, collide)
        return j.set(ends, friction, spring, rest, damp, most, snap)

    # -- a frame

    def step(self, dt, eye=None, frame=None):
        """Goes on by dt seconds. How many bodies are awake. For the player's hands, eye: where the player's eyes are,
        if they've moved since the last picture; frame: where this world is in the game's, if it isn't the same one (a
        4x4 matrix, a moving ship's)."""
        self.hits = []
        dt = min(float(dt), 0.1)
        if dt <= 0 or not self._w:
            return 0
        n, buf, awake = max(1, math.ceil(dt / self.rate - 0.25)), (_HitC * 256)(), 0
        stage = getattr(self.view, "_vr", None)
        inside = stage is not None and stage.world.on and stage.world.kind != "outside" and \
            abs(stage.world.scale - 1.0) < 0.01
        if inside != (self.hands is not None) or (inside and self.hands.stage is not stage):
            if self.hands is not None:
                self.hands.close()
            self.hands = Hands(self, stage) if inside else None
        if inside:
            origin = stage.world.origin.copy() if frame is None else _back(np.asarray(frame, float)) @ \
                stage.world.origin
            if eye is not None:
                origin[:3, 3] = eye
            self.hands.step(dt, origin)
        for _ in range(n):
            awake = self._lib.ap_step(self._w, dt / n, self.substeps)
            for h in buf[:self._lib.ap_hits(self._w, buf, 256)]:
                self.hits.append(Hit(self.bodies.get(h.a), self.bodies.get(h.b), tuple(h.p), tuple(h.n), h.speed,
                                     h.push))
        if inside:
            self.hands.after()
        return awake

    # -- questions

    def ray(self, p, way, far=100.0, layers=ALL, but=None):
        """The first thing along a line: (Body, how far, where, its normal), or None. but: a Body it goes through."""
        p, way, out = _d(p), _d(way), np.empty(7)
        i = self._lib.ap_ray(self._w, p.ctypes.data, way.ctypes.data, float(far), layers, but.i if but else 0,
                             out.ctypes.data)
        return (self.bodies[i], out[0], out[1:4].copy(), out[4:].copy()) if i in self.bodies else None

    def near(self, p, far, layers=ALL, most=16):
        """What's within so far of a place, the nearest first: [(Body, how far, its nearest place)]. Below 0: in it."""
        p, who, out = _d(p), np.zeros(most, np.int32), np.empty((most, 4))
        n = self._lib.ap_near(self._w, p.ctypes.data, float(far), layers, who.ctypes.data, out.ctypes.data, most)
        return [(self.bodies[i], o[0], o[1:].copy()) for i, o in zip(who[:n].tolist(), out) if i in self.bodies]

    def hold(self, p, far=0.12, span=0.07, sharp=40.0, layers=THINGS):
        """Something fixed that fingers could close over, near a place: an edge, a ledge, a rung, whatever juts out.
        (Body, how far, where, the way out of it, how sharp: degrees), sharp 0 if what's there is too flat to hold; or
        None if nothing's there. span: how much of a thing a hand feels; sharp: how far it must bend in that."""
        p, out = _d(p), np.empty(8)
        i = abs(self._lib.ap_hold(self._w, p.ctypes.data, float(far), float(span), math.radians(sharp), layers,
                                  out.ctypes.data))
        return (self.bodies[i], out[0], out[1:4].copy(), out[4:7].copy(), math.degrees(out[7])) \
            if i in self.bodies else None


class Body:
    """A thing in a World. data: whatever a game likes to know it by."""

    def __init__(self, world, i, kind):
        self.world, self.i, self.kind, self.mass, self.data = world, i, kind, math.inf, None
        self.grips = []                                  # [(place, way)]: bars to take hold of it by, in its own space
        self.carry = True                                # whether hands may take it
        self.held = []                                   # the Grips that have it
        self.thrown = None                               # the last Grip that let go of it, till it lies still
        self.size = None
        self._like = {}

    def like(self, friction=0.6, bounce=0.1, weight=1.0, slow=0.05, turn_slow=0.2, layer=THINGS, hits=ALL, group=0):
        """What it's like: friction, bounce (0 to 1), its share of gravity, how air slows it and its turning, what it's
        of and what it runs into (bits), and a group whose bodies go through each other."""
        self._like = dict(friction=friction, bounce=bounce, weight=weight, slow=slow, turn_slow=turn_slow, layer=layer,
                          hits=hits, group=group)
        self.world._lib.ap_like(self.world._w, self.i, friction, bounce, weight, slow, turn_slow, layer, hits, group)
        return self

    def _get(self):
        out = np.empty(15)
        if self.world._w is None or self.world._lib.ap_get(self.world._w, self.i, out.ctypes.data):
            raise PhysicsError("that body's gone")
        return out

    p = property(lambda self: self._get()[:3])
    q = property(lambda self: self._get()[3:7])
    speed = property(lambda self: self._get()[7:10])
    turning = property(lambda self: self._get()[10:13])
    asleep = property(lambda self: bool(self._get()[14]))

    @property
    def matrix(self):
        g = self._get()
        return matrix(g[:3], g[3:7])

    def put(self, at, speed=(0, 0, 0), turning=(0, 0, 0)):
        """Puts it somewhere at once."""
        p, q = _where(at)
        self.world._lib.ap_put(self.world._w, self.i, p.ctypes.data, q.ctypes.data)
        return self.go(speed, turning)

    def go(self, speed=None, turning=None):
        """Sets how fast it goes and turns."""
        v, w = (_d(x) if x is not None else None for x in (speed, turning))
        self.world._lib.ap_speed(self.world._w, self.i, v.ctypes.data if v is not None else None,
                                 w.ctypes.data if w is not None else None)
        return self

    def go_to(self, at):
        """Where one made with moved() is by the end of the next step."""
        p, q = _where(at)
        self.world._lib.ap_move(self.world._w, self.i, p.ctypes.data, q.ctypes.data)

    def rest(self):
        """Lies still where it is till something touches it, whatever it hangs or stands on."""
        self.world._lib.ap_rest(self.world._w, self.i)

    def knock(self, push, at=None):
        """Strikes it: kg m/s, at a place."""
        j, p = _d(push), _d(at) if at is not None else None
        self.world._lib.ap_knock(self.world._w, self.i, j.ctypes.data, p.ctypes.data if p is not None else None)

    def push(self, force, twist=None, at=None):
        """Pushes it, for the next step only: N, and N m."""
        f, t, p = _d(force), _d(twist) if twist is not None else None, _d(at) if at is not None else None
        self.world._lib.ap_push(self.world._w, self.i, f.ctypes.data, t.ctypes.data if t is not None else None,
                                p.ctypes.data if p is not None else None)

    def touching(self):
        """[(Body, how hard: N s in the last step)] of what touches it."""
        who, push = np.zeros(32, np.int32), np.empty(32)
        n = self.world._lib.ap_touching(self.world._w, self.i, who.ctypes.data, push.ctypes.data, 32)
        all_ = self.world.bodies
        return [(all_[i], j) for i, j in zip(who[:n].tolist(), push[:n].tolist()) if i in all_]

    def remove(self):
        """Takes it out of the world, with its joints."""
        w = self.world
        if w.bodies.pop(self.i, None) is None:
            return
        for g in list(self.held):
            g.drop()
        for j in [j for j in w.joints.values() if j.a is self or j.b is self]:
            j.remove()
        w._lib.ap_remove(w._w, self.i)

    def __repr__(self):
        return f"<Body {self.i} {self.data or ''}>"


class Joint:
    """What holds two bodies together (see World.hinge and the rest)."""

    def __init__(self, world, j, kind, a, b):
        self.world, self.j, self.kind, self.a, self.b, self.ends = world, j, kind, a, b, None

    def set(self, ends=None, friction=0.0, spring=0.0, rest=0.0, damp=1.0, most=math.inf, snap=False):
        """What keeps it: its ends, friction, and a spring to rest (so many swings a second, no harder than most)."""
        lib, w = self.world._lib, self.world._w
        self.ends = ends
        lib.ap_ends(w, self.j, *(ends or (1.0, -1.0)), friction)
        lib.ap_spring(w, self.j, rest, spring or (4.0 if snap else 0.0), damp, min(most, 1e18), int(snap))
        return self

    @property
    def value(self):
        """How far it is: radians or metres from where it was joined."""
        return self.world._lib.ap_value(self.world._w, self.j)

    @property
    def share(self):
        """The same as 0 to 1, from one end to the other."""
        lo, hi = self.ends or (0.0, 1.0)
        return min(1.0, max(0.0, (self.value - lo) / (hi - lo)))

    @property
    def strain(self):
        """How hard it's held (N s in a substep): to break it when it's too much."""
        return self.world._lib.ap_strain(self.world._w, self.j)

    def remove(self):
        if self.world.joints.pop(self.j, None) is not None:
            self.world._lib.ap_unjoin(self.world._w, self.j)


# --------------------------------------------------------------------------- hands

def _size(body):
    """How far it goes from its middle, or so."""
    if body.size is None:
        far = [0.05]
        for s in body.shapes:
            if isinstance(s, Solid):
                far.append(float(np.abs(np.asarray(s.points, float)).max()))
            elif isinstance(s, Box):
                far.append(float(max(s.size)) / 2)
            elif isinstance(s, Ball):
                far.append(float(s.r))
        body.size = max(far)
    return body.size


def _drawn(world, body, m):
    """A pull on a body, by where m is on it."""
    p, q = _d(m[:3, 3]), quaternion(m[:3, :3])
    j = world._lib.ap_join(world._w, _PULL, 0, body.i, p.ctypes.data, q.ctypes.data, 1)
    world.joints[j] = out = Joint(world, j, _PULL, None, body)
    return out


class Grip:
    """A hand that can take hold of things: near where it is, or what it's told to. strength: N; twist: N m; reach:
    how near a thing must be (m)."""

    def __init__(self, world, strength=350.0, twist=30.0, reach=0.09, name=""):
        self.world, self.strength, self.twist, self.reach, self.name = world, strength, twist, reach, name
        self.matrix = np.eye(4)                          # the middle of the fist: +y up the thumb, -z ahead
        self.held = self.joint = None
        self._offset = None                              # the hand, in the held thing's space
        self._was = []                                   # the last few places, for a throw

    def at(self, m, dt):
        """Where the hand is now, each frame."""
        self.matrix = np.asarray(m, float)
        self._was = (self._was + [(self.matrix, max(1e-4, dt))])[-6:]
        if self.held is not None:
            if self.held.i not in self.world.bodies:
                self.held = self.joint = None
                return
            self._pull()

    def _pull(self):
        """Draws what's held to the hand. What turns on a hinge or slides isn't twisted: only taken along."""
        b, both = self.held, len(self.held.held) > 1
        p, q = _d(self.matrix[:3, 3]), quaternion(self.matrix[:3, :3])
        twist = 0.0 if self._fixed else self.twist * (0.25 if both else 1.0)
        strength = self.strength * (0.3 if self._fixed else 1.0)
        b.world._lib.ap_pull(b.world._w, self.joint.j, p.ctypes.data, q.ctypes.data, strength, twist)

    def nearest(self):
        """What it would take: (Body, the place), or None."""
        for b, far, on in self.world.near(self.matrix[:3, 3], self.reach, THINGS):
            if b.kind == FREE and b.carry:
                return b, on
        return None

    def take(self, body=None, lie=None):
        """Takes hold of body, or of what's nearest: by a grip of its own, if it has one near. lie: how the hand lies on
        it, if that isn't where the hand is (it would be inside). The Body, or None."""
        if self.held is not None:
            return self.held
        if body is None:
            got = self.nearest()
            if got is None:
                return None
            body = got[0]
        w = self.world
        self._fixed = any(j.b is body or j.a is body for j in w.joints.values() if j.kind != _PULL)
        at, best = body.matrix, None
        for place, way in body.grips:                    # the bar goes through the fist, whichever way up is nearer
            p = at[:3, :3] @ np.asarray(place, float) + at[:3, 3]
            d = float(np.linalg.norm(p - self.matrix[:3, 3]))
            if d < 0.16 and (best is None or d < best[0]):
                best = d, p, at[:3, :3] @ np.asarray(way, float)
        hand = np.array(self.matrix if lie is None else lie, float)
        if best is not None:
            hand[:3, 3] = best[1]
            y = best[2] / np.linalg.norm(best[2])
            y = y if y @ hand[:3, 1] >= 0 else -y
            z = hand[:3, 2] - y * (hand[:3, 2] @ y)
            if np.linalg.norm(z) < 0.2:
                z = np.cross(hand[:3, 0], y)
            z /= np.linalg.norm(z)
            hand[:3, :3] = np.stack([np.cross(y, z), y, z], 1)
        self._offset = _back(at) @ hand
        self.held = body
        self.joint = _drawn(w, body, hand)
        body.held.append(self)
        body.thrown = None
        self._pull()
        return body

    @property
    def shown(self):
        """Where to draw the hand: on what it holds."""
        return self.held.matrix @ self._offset if self.held is not None else self.matrix

    def speeds(self):
        """How fast the hand goes and turns, over the last few frames."""
        if len(self._was) < 2:
            return np.zeros(3), np.zeros(3)
        a, b, t = self._was[0][0], self._was[-1][0], sum(d for _, d in self._was[1:])
        q = quaternion(b[:3, :3] @ a[:3, :3].T)
        q = q if q[3] >= 0 else -q
        n = float(np.linalg.norm(q[:3]))
        turn = q[:3] / n * 2 * math.atan2(n, q[3]) / t if n > 1e-9 else np.zeros(3)
        return (b[:3, 3] - a[:3, 3]) / t, turn

    def drop(self):
        """Lets go, with the hand's speed if it's light enough to go with it. The Body, or None."""
        body, self.held = self.held, None
        if body is None:
            return None
        self.joint.remove()
        self.joint = None
        body.held.remove(self)
        if body.i in self.world.bodies and not body.held and not self._fixed:
            v, w = self.speeds()
            if body.mass < 8.0:
                arm = body.matrix[:3, 3] - self.matrix[:3, 3]
                body.go(v + np.cross(w, arm), w)
            body.thrown = self
        return body


class Hands:
    """Both of a player's hands in a headset, for any World: a grip takes hold of what's near, opening it lets go (or
    throws), and hands and fingers push what they touch: buttons, switches, doors.

        hands = physics.Hands(world, stage)              # stage: vr.start(view)
        hands.step(dt, origin)                           # each frame before world.step(); origin: a 4x4 matrix, where
                                                         # the seat is in the world
        hands[1].held, hands[1].took, hands[1].let       # the Body held, and what was taken or let go of this frame
    """

    def __init__(self, world, stage, strength=350.0):
        self.world, self.stage, self.moved_by = world, stage, None
        self.sides = [_Side(world, h, strength) for h in stage.hands]

    def __getitem__(self, side):
        return self.sides[side]

    def step(self, dt, origin=None):
        origin = np.eye(4) if origin is None else np.array(origin, float)
        if self.moved_by is not None:                    # a turn or a stride takes along what's in the hands
            for s in self.sides:
                s.carry(origin @ _back(self.moved_by), dt)
        self.moved_by = origin
        for s in self.sides:
            s.step(dt, origin)

    def after(self):
        """After world.step(): where the hands are drawn, and what they feel."""
        for s in self.sides:
            s.after()

    def close(self):
        for s in self.sides:
            s.grip.drop()
            s.body.remove()
            s.hand.at = None


class _Side:
    """One hand: the controller's (vr.Hand), what it's like in the world (a body it draws along), and its Grip."""

    def __init__(self, world, hand, strength):
        self.world, self.hand, self.grip = world, hand, Grip(world, strength, name="lr"[hand.side])
        self.body = world.free([Ball(0.042), Rod((0, 0.012, -0.03), (0, 0.012, -0.095), 0.011)], (0, -50, 0), 1.0,
                               weight=0.0, friction=0.5, layer=HAND, hits=THINGS)
        self.body.carry = False
        self.joint = _drawn(world, self.body, self.body.matrix)
        self.took = self.let = None
        self._origin, self._on, self._free = np.eye(4), True, 1.0
        self.lead = np.zeros(3)                          # from the hand to what's still on its way to it,
        self.rig, self.late = None, 0.0                  # or (hand, place): what it works from afar
        self.far = None                                  # what it points at that's out of reach: (what, place)

    held = property(lambda self: self.grip.held)

    def carry(self, by, dt):
        """The seat has moved: so have the hand and what it holds, all at once."""
        if np.linalg.norm(by[:3, 3]) < 1e-9 and abs(by[0, 0] - 1) < 1e-9:
            return
        for b in {self.body, self.grip.held if self.grip.held is not None and not self.grip._fixed else self.body}:
            b.put(by @ b.matrix, by[:3, :3] @ b.speed, by[:3, :3] @ b.turning)
        self.grip._was = [(by @ m, d) for m, d in self.grip._was]
        self.lead = by[:3, :3] @ self.lead
        if self.rig is not None:                         # (the hand has moved, and what it works hasn't)
            self.rig = by[:3, :3] @ self.rig[0] + by[:3, 3], self.rig[1]

    def reaches(self, p):
        """Where a hand at p is to what it holds: elsewhere, if that's from afar."""
        return p + self.lead if self.rig is None else self.rig[1] + (p - self.rig[0]) * afar.GAIN

    def _seek(self, origin, p):
        """What the hand could take from where it is."""
        w, h = self.world, self.hand
        far = h.stage.afar.reach(w.afar)
        if not far or not h.stage.afar.free(h) or self.grip.nearest() is not None or \
                w.leaves is not None and w.leaves.near(p) is not None:
            return None
        way = origin[:3, :3] @ h.aim.ahead
        spots = [(b, b.p, min(0.25, _size(b))) for b, _, _ in
                 w.near(p + way * far / 2, far / 2 + 0.2, THINGS, 64) if b.kind == FREE and b.carry and not b.held]
        if w.leaves is not None:
            spots += w.leaves.spots(p, way, far)
        return h.stage.afar.seek(h, origin, far, spots, self._clear)

    def _clear(self, p, at, what):
        d = at - p
        n = float(np.linalg.norm(d))
        got = self.world.ray(p, d / n, n, but=self.body)
        return got is None or got[0] is getattr(what, "body", what) or got[1] > n - 0.05

    def step(self, dt, origin):
        h, self._origin = self.hand, origin
        self.took = self.let = None
        if not h.here:
            self._solid(False)
            if self.grip.held is not None:
                self.let = self.grip.drop()
            return
        m = h.grip.matrix
        m[:3, :3] = h.aim.R
        m = origin @ m
        at = m.copy()
        if self.grip.held is not None:
            if self.rig is None and self.lead.any():
                self.lead = afar.comes(self.lead, dt)
                if not self.lead.any():
                    self.grip._was, self.late = [], 1.0  # (it's thrown as the hand goes, not as it came)
            at[:3, 3] = self.reaches(m[:3, 3])
        self.grip.at(at, dt)
        if self.late > 0.0 and self.grip.held is not None:
            self.late -= dt
            if self.late <= 0.0 and np.linalg.norm(self.grip.shown[:3, 3] - at[:3, 3]) > 0.5:
                self.let = self.grip.drop()              # (something was in its way)
        self.far = self._seek(origin, m[:3, 3]) if self.grip.held is None and self.rig is None else None
        if self.grip.held is None and "grip" in h.pressed and not h.busy:
            self.took = self.grip.take(lie=self.body.matrix)
            if self.took is None and self.far is not None and isinstance(self.far[0], Body) and \
                    self.world.hold(m[:3, 3]) is None:   # (they may be climbing)
                self._draw(self.far[0], m)
            if self.took is not None:
                h.buzz(0.4, 0.03)
        elif self.grip.held is not None and "grip" not in h.held:
            self.let = self.grip.drop()
        if self.grip.held is None and (self.took is not None or self.let is not None):
            self.lead, self.rig, self.late = np.zeros(3), None, 0.0
        if self.grip.held is not None:
            h.shape, h.keeps = "hold", True
        self._free = 0.0 if self.grip.held is not None else self._free + dt
        self._solid(self._free > 0.25)                   # (not in the way of what it's just thrown)
        if np.linalg.norm(self.body.p - m[:3, 3]) > 0.45:        # left behind by a wall or a stride: it catches up
            self.body.put(m)
        p, q = _d(m[:3, 3]), quaternion(m[:3, :3])
        self.world._lib.ap_pull(self.world._w, self.joint.j, p.ctypes.data, q.ctypes.data, 220.0, 12.0)

    def _draw(self, body, m):
        """Takes hold of what's far off."""
        p, place = m[:3, 3], body.p
        if body.grips:
            at = body.matrix
            place = at[:3, :3] @ np.asarray(body.grips[0][0], float) + at[:3, 3]
        else:                                            # by its near side
            got = self.world.ray(p, (place - p) / np.linalg.norm(place - p), but=self.body)
            place = got[2] if got is not None and got[0] is body else place
        self.lead = np.array(place, float) - p
        m = m.copy()
        m[:3, 3] = place
        self.grip.matrix = m
        self.took = self.grip.take(body, lie=m)
        self.lead = self.grip.shown[:3, 3] - p
        if self.grip._fixed:
            self.rig, self.lead = (p.copy(), p + self.lead), np.zeros(3)

    def _solid(self, on):
        """A hand that holds something goes through things: what it holds doesn't."""
        if on != self._on:
            self._on = on
            self.body.like(weight=0.0, friction=0.5, layer=HAND, hits=THINGS if on else 0)

    def after(self):
        h = self.hand
        if not h.here:
            h.at = None
            return
        near = self.rig is None and not self.lead.any()
        m = self.grip.shown if self.grip.held is not None and near else self.body.matrix
        h.at = _back(self._origin) @ m
        for hit in self.world.hits:
            if (hit.a is self.body or hit.b is self.body) and hit.speed > 0.35:
                h.buzz(min(0.6, 0.15 + hit.speed * 0.15), 0.02)
            elif self.grip.held is not None and (hit.a is self.grip.held or hit.b is self.grip.held):
                h.buzz(min(0.8, 0.1 + hit.speed * 0.12), 0.025)
