"""What's behind the hub's door of mist: a round floor that nothing's round, and out of the mist, racks of weapons that
come up like a flower's petals. Take what you like, and try it on the plates that stand out there.

    store = Armoury(sound)
    store.enter()                             # the racks come up
    store.step(dt, eye, W, hands)             # each frame, with a headset: W from its axes to these, hands its two
    store.look(dt, eye, ahead, fire, take)    # or on a screen: what's looked at is taken in the right hand
    store.carried()                           # what's in the hands and holsters: it goes out of here with you
    store.draw(place, camera, frame, eye, time)

Its axes are its own: the floor's middle at 0, its door at +z, the plates off towards -z. What's thrown falls, bounces
and knocks over what it hits (andopy_gui.physics); what lies about for a while is back in its rack. What's let go of
at a hip or over a shoulder stays there (places says where those are): andopy_gui.carried takes it on, into the worlds.
"""
import math

import numpy as np

from andopy_gui import afar, belt, carried, physics, scene
from andopy_gui.gl import gles as g
from andopy_gui.hub.house import Arch
from andopy_gui.maker import hifi_view, planet_view
from procibattle.hifi import rooms
from procibattle.hifi.geo import Solid, place

ROUND = 5.2                                              # the floor
DOOR = Arch((0.0, 0.0, 4.3), 180.0, -4)                  # the way back
FLIP = np.diag([-1.0, 1.0, -1.0, 1.0])
GLOW = {"league": (0.35, 0.7, 1.0), "aumbrel": (0.3, 1.0, 0.95), "grown": (0.5, 1.0, 0.35), "cut": (0.8, 0.45, 1.0),
        "engine": (1.0, 0.3, 0.15), "patched": (1.0, 0.6, 0.2)}
RACKS = tuple(zip(GLOW, (-125.0, -88.0, -51.0, 51.0, 88.0, 125.0)))      # and how far round from ahead each stands
AWAY, UP = 3.5, 1.5                                      # how far off they are; seconds each takes to come up
# where each kind lies in its rack, and its shapes and kilograms once it's let go of
SLOTS = {"rifle": place((-0.13, 1.50, 0.12), 90.0), "pistol": place((-0.50, 1.185, 0.13), 90.0),
         "knife": place((0.13, 1.092, 0.13)), "grenade": place((0.48, 1.076, 0.13))}
SHAPES = {"rifle": ([physics.Box((0.05, 0.10, 0.92), (0, 0.03, 0.13)), physics.Box((0.04, 0.12, 0.05), (0, -0.05, 0))],
                    2.8),
          "pistol": ([physics.Box((0.05, 0.07, 0.22), (0, 0.035, 0.06)), physics.Box((0.035, 0.11, 0.05),
                                                                                   (0, -0.05, -0.01))], 0.9),
          "knife": ([physics.Box((0.03, 0.12, 0.05)), physics.Box((0.01, 0.17, 0.03), (0, 0.14, 0))], 0.3),
          "grenade": ([physics.Can(0.033, 0.095)], 0.4)}
GUNS = {"rifle": (0.125, 75.0, 0.60, 0.35), "pistol": (0.0, 55.0, 0.20, 0.5)}
#        seconds between shots (0: one to a pull), metres a second, how long, how hard it buzzes
PLATES = ((-1.6, -6.5, 0.30, 0.0), (1.3, -7.5, 0.30, 0.0), (-3.6, -10.0, 0.30, 0.0), (3.4, -10.5, 0.30, 0.0),
          (0.0, -12.5, 0.26, 2.2), (-2.4, -16.0, 0.34, 0.0), (2.6, -17.0, 0.34, 0.0), (0.4, -22.0, 0.40, 3.4))
#         x, z, how big, and how far each goes from side to side
HIGH = 1.45                                              # their middles
HOLSTERS = {"rifle": carried.LONG, "pistol": carried.SMALL, "knife": carried.SMALL, "grenade": ("pouch_4", )}
FUSE, BLAST = 1.8, 4.5                                   # a grenade's, once it's let go of


class Slot:
    """A place in a rack: kind, style, its matrix once it's up; full: how much of it is there, 0 to 1."""

    def __init__(self, rack, kind, style):
        self.rack, self.kind, self.style, self.full = rack, kind, style, 1.0

AFAR = 5.0                                               # metres: how far off a hand can take things (andopy_gui.afar)


class Tool:
    """Something out of its rack: in a hand (0 left, 1 right), in a holster (place), or loose (a body)."""

    def __init__(self, kind, style, m):
        self.kind, self.style, self.matrix = kind, style, np.array(m, float)
        self.hand, self.body, self.wait, self.lain, self.fuse = None, None, 0.0, 0.0, None
        self.place = None
        self.lead = np.zeros(3)                          # what's left of its way to the hand, if it came from afar

    @property
    def muzzle(self):
        return (self.matrix @ (0, 0.038, GUNS[self.kind][2], 1))[:3]


class Plate:
    def __init__(self, x, z, r, swing):
        self.x, self.z, self.r, self.swing, self.down, self.angle, self.body = x, z, r, swing, False, 0.0, None

    def at(self, time):
        return self.x + self.swing * math.sin(time * 0.7 + self.z), self.z

    def matrix(self, time):
        x, z = self.at(time)
        return place((x, 0.0, z), 0.0, -self.angle)


def _rack(style):
    k, s = rooms.KITS[style], Solid()
    glow = ("lit", GLOW[style], 2.2)
    s.box((1.60, 2.15, 0.10), k["dark"], 0.03, (0, 1.075, 0), (0.86, 1.0))
    for x in (-1, 1):                                    # its two edges, that shine
        s.box((0.05, 2.10, 0.15), k["wall"], 0.012, (x * 0.745, 1.05, 0.01), matrix=place(roll=x * 2.95))
        s.box((0.012, 1.75, 0.012), glow, 0, (x * 0.745, 1.05, 0.088), matrix=place(roll=x * 2.95))
    s.box((1.46, 0.07, 0.17), k["trim"], 0.012, (0, 2.13, 0.01))
    s.box((1.36, 0.035, 0.20), k["wall"], 0.010, (0, 1.0145, 0.12))
    s.box((1.30, 0.010, 0.010), glow, 0, (0, 1.000, 0.222))
    s.boxes([(-0.30, 1.475, 0.09), (0.18, 1.475, 0.09)], [(0.03, 0.03, 0.10)] * 2, k["trim"], 0.006)
    s.box((1.75, 0.16, 0.42), k["wall"], 0.03, (0, 0.08, 0.02), (0.94, 0.8))
    return s


def _plate(r):
    s, steel = Solid(), ("metal", (0.60, 0.62, 0.66))
    s.box((0.07, HIGH - r, 0.05), ("composite", (0.15, 0.16, 0.20)), 0.01, (0, (HIGH - r) / 2, 0))
    s.box((0.50, 0.05, 0.34), ("composite", (0.15, 0.16, 0.20)), 0.015, (0, 0.025, 0))
    s.lathe([(0.0, -0.02), (r, -0.02), (r, 0.02), (0.0, 0.02)], steel, 40, place((0, HIGH, 0), pitch=90))
    for a, b, c in ((0.98, 0.80, (1.0, 0.62, 0.25)), (0.52, 0.36, (1.0, 0.62, 0.25)), (0.14, 0.0, (1.0, 0.9, 0.7))):
        s.disc(r * a, ("lit", c, 1.5), (0, HIGH, 0.0225), (0, 0, 1), 40, r * b)
    return s


def _floor():
    s, stone = Solid(), ("concrete", (0.30, 0.31, 0.40))
    e = ROUND + 0.30
    s.lathe([(ROUND + 0.35, -0.5), (ROUND + 0.35, -0.03), (e, 0.0), (e - 0.12, 0.0)], stone, 96)
    x = -e * np.cos(np.linspace(0.0, math.pi, 49))       # (in strips: its grain doesn't run to the middle)
    z = np.sqrt(np.maximum(0.0, (e - 0.03) ** 2 - x ** 2))
    s.quads([[(a, 0, p), (b, 0, q), (b, 0, -q), (a, 0, -p)] for a, b, p, q in zip(x, x[1:], z, z[1:])], stone)
    for r, w in ((ROUND + 0.05, 0.035), (2.1, 0.02)):
        s.disc(r, ("lit", (0.55, 0.62, 1.0), 1.3), (0, 0.004, 0), sides=96, hole=r - w)
    for style, a in RACKS:
        x, z = math.sin(math.radians(a)), -math.cos(math.radians(a))
        s.boxes([(x * q, 0.004, z * q) for q in np.arange(2.25, 3.0, 0.16)], [(0.05, 0.004, 0.05)] * 5,
                ("lit", GLOW[style], 1.6))
    return s


class Armoury:
    """See the module's doc."""

    def __init__(self, sound=lambda name, volume=0.5, pitch=1.0: None):
        self.sound, self.time, self.since = sound, 0.0, 0.0
        self.slots = [Slot(i, kind, style) for i, (style, _) in enumerate(RACKS) for kind in SLOTS]
        self.stands = [place((AWAY * math.sin(math.radians(a)), 0, -AWAY * math.cos(math.radians(a))), -a)
                       for _, a in RACKS]                # (each faces the middle)
        self.tools, self.bolts, self.flashes = [], [], []        # Tools, [place, way, speed, style, left] and
        #                                                          [place, colour, age, how big]
        self.plates = [Plate(*p) for p in PLATES]
        self.world, self.models = None, {}
        self.began = self.best = self.took = None        # when the first plate went down, and how long all of them took
        self.places = {}                                 # with a headset, where the holsters are: {name: 4x4 matrix}
        self.sight = None                                # the slot that's looked at, on a screen
        self._was = [[], []]

    # ------------------------------------------------------------------ coming and going
    def enter(self, things=(), hand=None):
        """things: what you have on you already, [(kind, style)]; hand: which of them's in the right hand."""
        self.leave()
        self.since = self.time
        w = self.world = physics.World()
        w.fixed([physics.Floor()])
        for m in self.stands:
            w.fixed([physics.Box((1.6, 2.1, 0.12), (0, 1.05, 0)),
                     physics.Box((1.36, 0.035, 0.20), (0, 1.0145, 0.12))], m)
        for p in self.plates:
            p.down, p.angle = False, 0.0
            p.body = w.moved([physics.Can(p.r, 0.05, place((0, HIGH, 0), pitch=90)),
                              physics.Box((0.07, HIGH - p.r, 0.05), (0, (HIGH - p.r) / 2, 0))], p.matrix(self.time))
            p.body.data = p
        for s in self.slots:
            s.full = 1.0
        for n, (kind, style) in enumerate(things):
            tool = Tool(kind, style, np.eye(4))
            tool.place = self.free(kind)
            if n == hand:
                tool.hand, tool.place = 1, None
            if tool.hand is not None or tool.place is not None:
                self.tools.append(tool)
        self.sound("warp_in", 0.25)

    def carried(self):
        """([(kind, style)] of what's in the hands and holsters, which of them's in a hand or None)."""
        some = [t for t in self.tools if t.hand is not None or t.place is not None]
        return [(t.kind, t.style) for t in some], next((i for i, t in enumerate(some) if t.hand is not None), None)

    def free(self, kind):
        """A holster for one of that kind, with nothing in it; or None."""
        full = {t.place for t in self.tools}
        return next((p for p in HOLSTERS[kind] if p not in full), None)

    def leave(self):
        """What lies about stays here (carried() is what goes with you: ask before)."""
        self.tools, self.bolts, self.flashes, self.sight = [], [], [], None
        self.began = self.took = None
        if self.world is not None:
            self.world.close()
            self.world = None

    def up(self, rack):
        """How far a rack has come up, 0 to 1: those by the door first."""
        i = min(rack, len(RACKS) - 1 - rack)
        t = max(0.0, min(1.0, (self.time - self.since - 0.5 - i * 0.35) / UP))
        return t * t * (3 - 2 * t)

    def stand(self, rack):
        return place((0, -2.4 * (1.0 - self.up(rack)), 0)) @ self.stands[rack]

    def lies(self, slot):
        return self.stand(slot.rack) @ SLOTS[slot.kind]

    def walk(self, at, by):
        """Where feet get to: the floor's edge and the racks are in the way."""
        x, z = at[0] + by[0], at[1] + by[1]
        far = math.hypot(x, z)
        if far > ROUND - 0.35:
            x, z = x * (ROUND - 0.35) / far, z * (ROUND - 0.35) / far
        for m in self.stands:
            q = np.linalg.inv(m) @ (x, 0, z, 1)
            if abs(q[0]) < 1.05 and -0.5 < q[2] < 0.42:
                q[2] = 0.42 if q[2] > -0.1 else -0.5
                x, _, z, _ = m @ q
        return float(x), float(z)

    # ------------------------------------------------------------------ in the hands
    def held(self, hand):
        return next((t for t in self.tools if t.hand == hand), None)

    def _at(self, p, place):
        """Whether a hand at p is at that holster."""
        return place in self.places and math.dist(self.places[place][:3, 3], p) < belt.PLACES[place][1]

    def _lying(self):
        """[(a Slot or a Tool, where it is)] of what could be taken."""
        return [(s, self.lies(s)) for s in self.slots if s.full >= 1.0 and self.up(s.rack) >= 1.0] + \
            [(t, t.matrix) for t in self.tools if t.hand is None and t.place is None]

    def near(self, p, reach=0.17):
        """What a hand at p could take: a Slot, a Tool that lies about, or None."""
        best = reach, None
        for t in self.tools:
            if self._at(p, t.place):
                return t
        for what, m in self._lying():
            q = np.linalg.inv(m) @ (*p, 1.0)
            if what.kind == "rifle":
                q[2] -= max(-0.30, min(0.50, q[2]))
            elif what.kind == "knife":
                q[1] -= max(-0.05, min(0.20, q[1]))
            d = float(np.linalg.norm(q[:3]))
            if d < best[0]:
                best = d, what
        return best[1]

    def take(self, what, hand, m):
        if isinstance(what, Slot):
            what.full = 0.0
            what = Tool(what.kind, what.style, m)
            self.tools.append(what)
        elif what.body is not None:
            what.body.remove()
            what.body = None
        what.place = None
        what.hand, what.wait, what.fuse, what.matrix = hand, 0.12, None, np.array(m, float)
        self.sound("ui_click", 0.4)
        return what

    def stow(self, tool, place):
        """It's in that holster."""
        tool.hand, tool.place = None, place
        self.sound("ui_click", 0.4, 0.8)

    def swap(self):
        """On a screen: the next thing you have on you is in the hand, and that one's in its place."""
        was = self.held(1)
        others = [t for t in self.tools if t.place is not None]
        if not others:
            return
        others[0].place, others[0].hand, others[0].wait = None, 1, 0.12
        self.tools.append(self.tools.pop(next(i for i, t in enumerate(self.tools) if t is others[0])))
        if was is not None:
            place = self.free(was.kind)
            self.tools.append(self.tools.pop(next(i for i, t in enumerate(self.tools) if t is was)))
            if place is not None:
                return self.stow(was, place)
            self.let(was)
        self.sound("ui_click", 0.4, 0.8)

    def let(self, tool, speed=(0, 0, 0), turning=(0, 0, 0)):
        shapes, kilos = SHAPES[tool.kind]
        tool.hand, tool.lain = None, 0.0
        tool.body = self.world.free(shapes, tool.matrix, kilos, friction=0.6, bounce=0.2,
                                    turn_slow=5.0 if tool.kind == "grenade" else 0.3)
        tool.body.data = tool
        tool.body.go(speed, turning)
        if tool.kind == "grenade" and float(np.linalg.norm(speed)) > 2.0:
            tool.fuse = FUSE

    def shoot(self, tool, pressed, held):
        """The trigger, each frame. Whether it fired."""
        if tool.kind not in GUNS or tool.wait > 0:
            return False
        every, speed, _, _ = GUNS[tool.kind]
        if not (pressed or every and held):
            return False
        tool.wait = every or 0.12
        way = tool.matrix[:3, 2] / np.linalg.norm(tool.matrix[:3, 2])
        self.bolts.append([tool.muzzle, way, speed, tool.style, 45.0])
        self.flashes.append([tool.muzzle, GLOW[tool.style], 0.0, 0.4])
        self.sound("laser", 0.35, 1.0 if tool.kind == "rifle" else 1.25)
        return True

    def step(self, dt, W, hands):
        """With a headset: a grip takes and lets go, a trigger shoots. The other hand steadies a rifle by its barrel."""
        at = []
        for h in hands:
            m = np.eye(4)
            m[:3, :3], m[:3, 3] = h.aim.R, h.grip.p
            at.append(W @ m)
        far = [self._afar(h, W, at[h.side][:3, 3]) for h in hands]
        for i, h in enumerate(hands):
            tool, was = self.held(i), self._was[i]
            if not h.here:
                was.clear()
                if tool is not None:
                    self.let(tool)
                continue
            was.append((at[i], max(dt, 1e-4)))
            del was[:-6]
            if tool is None and "grip" in h.pressed and not h.busy:
                p = at[i][:3, 3]
                what, lead = self.near(p), np.zeros(3)
                if what is None and far[i] is not None:
                    what, lead = far[i][0], far[i][1] - p
                if what is not None:
                    tool = self.take(what, i, at[i] @ FLIP)
                    tool.lead = lead
                    h.buzz(0.4, 0.03)
            elif tool is not None and "grip" not in h.held:
                speed, turning = self._thrown(was, tool)
                full = {t.place for t in self.tools}
                place = next((p for p in HOLSTERS[tool.kind] if p not in full and self._at(at[i][:3, 3], p)), None)
                if place is not None and np.linalg.norm(speed) < belt.THROWN:
                    self.stow(tool, place)
                    h.buzz(0.4, 0.03)
                else:
                    self.let(tool, speed, turning)
                tool = None
            if tool is None:
                continue
            h.shape, h.keeps = "hold", True
            m = at[i] @ FLIP
            o = hands[1 - i]
            if tool.kind == "rifle" and o.here and self.held(1 - i) is None and "grip" in o.held:
                q = np.linalg.inv(m) @ (*at[1 - i][:3, 3], 1.0)
                if 0.12 < q[2] < 0.70 and math.hypot(q[0], q[1]) < 0.30:
                    z = at[1 - i][:3, 3] - m[:3, 3]
                    z /= np.linalg.norm(z)
                    x = np.cross(m[:3, 1], z)
                    x /= np.linalg.norm(x)
                    m[:3, :3] = np.stack([x, np.cross(z, x), z], 1)
                    o.shape, o.keeps = "hold", True
            h.at = np.linalg.inv(W) @ m @ FLIP
            if tool.lead.any():
                tool.lead = afar.comes(tool.lead, dt)
                m[:3, 3] += tool.lead
                tool.matrix = m
                continue
            tool.matrix = m
            if self.shoot(tool, "trigger" in h.pressed, "trigger" in h.held):
                h.buzz(GUNS[tool.kind][3], 0.03)
        self._go(dt)

    def _afar(self, h, W, p):
        """What a hand points at that's out of reach: (a Slot or a Tool, where), or None."""
        far = h.stage.afar.reach(AFAR)
        if not far or self.held(h.side) is not None or self.near(p) is not None:
            return None
        return h.stage.afar.seek(h, W, far, [(what, m[:3, 3], 0.12) for what, m in self._lying()])

    def _thrown(self, was, tool):
        """How fast a hand goes and turns that lets go."""
        if len(was) < 2:
            return (0, 0, 0), (0, 0, 0)
        t = sum(d for _, d in was[1:])
        r = was[-1][0][:3, :3] @ was[0][0][:3, :3].T
        turn = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]]) / 2 / t
        return (was[-1][0][:3, 3] - was[0][0][:3, 3]) / t, turn

    def look(self, dt, eye, ahead, pressed, held, take, drop):
        """On a screen: ahead's the way that's looked. What's in the right hand is by your side, and points there."""
        eye, z = np.asarray(eye, float), np.asarray(ahead, float) / np.linalg.norm(ahead)
        x = np.cross((0.0, 1.0, 0.0), z)
        x /= np.linalg.norm(x)
        m = np.eye(4)
        m[:3, :3] = np.stack([x, np.cross(z, x), z], 1)
        m[:3, 3] = eye + m[:3, :3] @ (-0.17, -0.19, 0.40)
        aim = eye + z * 14.0 - m[:3, 3]                  # (so that it hits what's in the middle)
        self.sight, best = None, 0.975
        for s in self.slots:
            if s.full >= 1.0 and self.up(s.rack) >= 1.0:
                to = self.lies(s)[:3, 3] - eye
                far = float(np.linalg.norm(to))
                if far < 2.6 and to @ z / far > best:
                    best, self.sight = to @ z / far, s
        tool = self.held(1)
        if tool is not None:
            tool.matrix = m
            if tool.kind in GUNS:
                f = aim / np.linalg.norm(aim)
                x = np.cross((0.0, 1.0, 0.0), f)
                x /= np.linalg.norm(x)
                tool.matrix[:3, :3] = np.stack([x, np.cross(f, x), f], 1)
                self.shoot(tool, pressed, held)
            elif pressed:
                drop = True
        place = self.free(tool.kind) if tool is not None else None
        if tool is not None and (drop or take and self.sight is not None and place is None):
            fast = 13.0 if pressed and drop else 1.5
            self.let(tool, z * fast + (0, fast * 0.16, 0), m[:3, 0] * (9.0 if pressed else 1.0))
            tool = None
        if take and self.sight is not None:
            if tool is not None:
                self.stow(tool, place)
            self.take(self.sight, 1, m)
        self._go(dt)

    # ------------------------------------------------------------------ what goes on
    def _go(self, dt):
        self.time += dt
        for s in self.slots:                             # what's gone is there again before long
            if s.full < 1.0:
                s.full = min(1.0, s.full + dt / 2.5)
        for t in list(self.tools):
            t.wait = max(0.0, t.wait - dt)
            if t.place in self.places:
                t.matrix = self.places[t.place]
            if t.body is not None:
                t.matrix = t.body.matrix
                t.lain += dt
                if t.fuse is not None:
                    t.fuse -= dt
                    if t.fuse <= 0:
                        self._burst(t)
                        continue
                if t.lain > 9.0 or math.hypot(*t.matrix[[0, 2], 3]) > 40.0:
                    self._gone(t)
        for p in self.plates:
            want = 88.0 if p.down else 0.0
            p.angle += max(-dt * 70.0, min(dt * 420.0, want - p.angle))
            p.body.go_to(p.matrix(self.time))
        self.world.step(dt)
        for h in self.world.hits:
            for a, b in ((h.a, h.b), (h.b, h.a)):
                if a is not None and b is not None and isinstance(a.data, Plate) and isinstance(b.data, Tool) and \
                        h.speed > 2.0:
                    self._fell(a.data)
            if h.speed > 1.5:
                self.sound("blunt_hit", min(0.4, h.speed * 0.05))
        self._fly(dt)
        for q in self.flashes:
            q[2] += dt
        self.flashes = [q for q in self.flashes if q[2] < 0.16 * q[3]]
        if self.took is not None and self.time - self.took[0] > 3.0 and all(p.down for p in self.plates):
            for p in self.plates:                        # and they're all up again
                p.down = False
            self.began = None

    def _gone(self, t):
        t.body.remove()
        self.tools.remove(t)

    def _fly(self, dt):
        going = []                                       # (never bolts.remove(): that would compare their places)
        for q in self.bolts:
            at, way, speed, style, left = q
            far = speed * dt
            hit = self.world.ray(at, way, far)
            if hit is not None:
                body, _, on, _ = hit
                self.flashes.append([on, GLOW[style], 0.0, 1.0])
                if isinstance(body.data, Plate):
                    self._fell(body.data)
                elif isinstance(body.data, Tool):
                    body.knock(way * 1.6, on)
                continue
            q[0], q[4] = at + way * far, left - far
            if q[4] > 0:
                going.append(q)
        self.bolts = going

    def _burst(self, t):
        p = t.matrix[:3, 3].copy()
        self.sound("small_explosion", 0.7)
        self.flashes.append([p, (1.0, 0.7, 0.35), 0.0, 3.0])
        self._gone(t)
        for q in self.plates:
            x, z = q.at(self.time)
            if math.hypot(x - p[0], z - p[2]) < BLAST:
                self._fell(q)
        for o in self.tools:
            if o.body is not None:
                to = o.matrix[:3, 3] - p
                d = float(np.linalg.norm(to))
                if d < BLAST:
                    o.body.knock((to / max(d, 0.1) + (0, 0.7, 0)) * SHAPES[o.kind][1] * 6.0 * (1.0 - d / BLAST))

    def _fell(self, p):
        if p.down:
            return
        p.down = True
        self.sound("sword_hit", 0.45, 0.8)
        if self.began is None:
            self.began, self.took = self.time, None
        if all(q.down for q in self.plates) and self.took is None:
            took = self.time - self.began
            self.best = min(took, self.best or took)
            self.took = self.time, took
            self.sound("discovery", 0.5)

    def words(self):
        """(a line, a smaller one) to say, or None."""
        if self.took is not None and self.time - self.took[0] < 6.0:
            return f"All down in {self.took[1]:.1f} seconds", f"Your best is {self.best:.1f}"
        if self.sight is not None:
            return self.sight.kind.capitalize(), ""
        return None

    # ------------------------------------------------------------------ how it's seen
    def thing(self, kind, style):
        """The model of one."""
        if (kind, style) not in self.models:
            self.models[kind, style] = hifi_view.Thing(rooms.tool(kind, style).arrays())
        return self.models[kind, style]

    def make(self):
        """Puts it on the GPU."""
        T = hifi_view.Thing
        self.models["floor"] = T(_floor().arrays())
        for i, (style, _) in enumerate(RACKS):
            self.models["rack", i] = T(_rack(style).arrays())
            for kind in SLOTS:
                self.thing(kind, style)
            s = Solid()
            s.ball(0.014, ("lit", GLOW[style], 5.0), squash=(1.0, 1.0, 16.0))
            self.models["bolt", style] = T(s.arrays())
        for r in {p.r for p in self.plates}:
            self.models["plate", r] = T(_plate(r).arrays())
        s = Solid()
        s.ball(1.0, ("lit", (1.0, 0.95, 0.85), 4.0))
        self.models["flash"] = T(s.arrays())
        self.ground = scene.Mesh([(-60, 0, -60), (60, 0, -60), (60, 0, 60), (-60, 0, 60)], None,
                                 [(0, 0), (1, 0), (1, 1), (0, 1)], None, [0, 2, 1, 0, 3, 2])

    def draw(self, house, camera, frame, eye, time, near=0.0, beat=1.0, more=(), glows=None):
        """house: the hub's Place, whose View and Glow it's drawn with."""
        if "floor" not in self.models:
            self.make()
        M, eye = self.models, np.asarray(eye, float)
        look = planet_view.Look(camera, frame, tuple(eye), sun=(0.25, 0.8, 0.55), colour=(1.0, 1.0, 1.2))
        v, back, glow = house.view, place(-eye), house.glow
        g.glClearColor(0.3, 0.32, 0.45, 1.0)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        glow.begin(look)
        g.glDepthMask(False)
        glow.draw("haze", house.sky, np.eye(4), time=time, shade=beat)
        g.glDepthMask(True)
        v.begin(look, sky=np.array((0.62, 0.66, 0.88)) * beat, ground=np.array((0.34, 0.34, 0.52)) * beat, outside=0.55)
        lamps = [(q[0], np.array(q[1]) * 5.0 * (1.0 - q[2] / 0.16 / q[3]), 3.0 * q[3]) for q in self.flashes]
        rows = [(M["floor"], np.eye(4))]
        for i, (style, _) in enumerate(RACKS):
            up = self.up(i)
            if up > 0.0:
                m = self.stand(i)
                rows.append((M["rack", i], m))
                lamps.append(((m @ (0, 1.6, 1.1, 1))[:3], np.array((6.0, 6.0, 6.6)) * up, 3.0))
                lamps.append(((m @ (0, 0.35, 0.45, 1))[:3], np.array(GLOW[style]) * 1.6 * up, 1.8))
        for s in self.slots:
            if self.up(s.rack) > 0.0 and s.full > 0.0:
                rows.append((M[s.kind, s.style], self.lies(s) @ np.diag([s.full] * 3 + [1.0])))
        for t in self.tools:
            if t.place is not None and t.place not in self.places:
                continue
            k = min(1.0, max(0.02, (9.0 - t.lain) * 2.0)) if t.body is not None else 1.0
            rows.append((M[t.kind, t.style], t.matrix @ np.diag([k, k, k, 1.0])))
        rows += [(M["plate", p.r], p.matrix(self.time)) for p in self.plates]
        for at, way, _, style, _ in self.bolts:
            m = np.eye(4)
            x = np.cross((0.0, 1.0, 0.0), way)
            x = x / np.linalg.norm(x) if np.linalg.norm(x) > 1e-3 else np.array((1.0, 0.0, 0.0))
            m[:3, :3], m[:3, 3] = np.stack([x, np.cross(way, x), way], 1), at
            rows.append((M["bolt", style], m))
        for at, _, age, big in self.flashes:
            k = 0.05 * big * (1.0 + age * 20.0 / big) * (1.0 - age / 0.16 / big) + 0.002
            rows.append((M["flash"], place(at, size=k)))
        lamps.sort(key=lambda q: float(np.linalg.norm(q[0] - eye)) - q[2])
        v.lights = [(tuple(p - eye), tuple(c), r) for p, c, r in lamps[:hifi_view.LAMPS]]
        v.draw([(q[0], back @ q[1], *q[2:]) for q in (*rows, *more)], 0.05, 120.0)
        v.lights = []
        glow.draw("shroud", self.ground, back @ place((0, 0.02, 0)), clear=True, time=time, shade=beat)
        glow.draw("mist", house.mist, back @ DOOR.matrix, clear=True, time=time, colour=(1.0, 0.86, 0.66), near=near)
        if glows is not None:
            glows(glow, back)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
