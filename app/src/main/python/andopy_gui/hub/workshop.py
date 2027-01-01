"""What's behind the other door of mist, in the dressing room: a round floor with a bench in the middle, and over it
whatever you're making. bench.py has the piece and its tools; this is the room, and your hands in it.

    shop = Workshop(shelf, sound, me)         # shelf: a pieces.Shelf; me: the hub's Avatar, whom clothes are cut for
    shop.enter()
    shop.step(dt, W, hands)                   # each frame, with a headset: W from its axes to the room's
    shop.look(dt, keys, camera, ray)          # or at the bench on a screen, with the mouse: ray(x, y) through a pixel
    shop.draw(place, camera, frame, eye, time)

With a headset: a hand's trigger puts the tool to work at the end of its finger, a grip takes hold of the piece, and two
of them make it bigger or smaller. The stick of the hand with the tool makes that bigger; B undoes, and A goes from
adding to cutting to painting. Round the floor stand the pieces that you've kept: a grip there opens one. On a screen
it's the left button that works, the right one that goes round it, and the wheel, nearer (with Shift: the tool's size).
"""
import math
import threading

import numpy as np

from andopy_gui import pieces, scene
from andopy_gui.gl import gles as g
from andopy_gui.hub import bench
from andopy_gui.hub.house import Arch
from andopy_gui.maker import hifi_view, planet_view
from procibattle.hifi.geo import Solid, place

ROUND = 5.2                                              # the floor
DOOR = Arch((0.0, 0.0, 4.3), 180.0, -6)                  # the way back
STANDS = tuple(math.radians(a) for a in (-28, 28, -54, 54, -80, 80, -106, 106))      # round from ahead, nearest first
AWAY, HIGH = 3.6, 0.98                                   # how far off those are, and what's on them
NEAR = 0.95                                              # so near the bench, your hands are for the work
WARM, COOL = (1.0, 0.72, 0.42), (0.45, 0.85, 0.80)
STONE, WOOD = ("concrete", (0.36, 0.33, 0.32)), ("composite", (0.36, 0.23, 0.14))


def _floor():
    s, e = Solid(), ROUND + 0.30
    s.lathe([(ROUND + 0.35, -0.5), (ROUND + 0.35, -0.03), (e, 0.0), (e - 0.12, 0.0)], STONE, 96)
    x = -e * np.cos(np.linspace(0.0, math.pi, 49))
    z = np.sqrt(np.maximum(0.0, (e - 0.03) ** 2 - x ** 2))
    s.quads([[(a, 0, p), (b, 0, q), (b, 0, -q), (a, 0, -p)] for a, b, p, q in zip(x, x[1:], z, z[1:])], STONE)
    for r, w, c in ((ROUND + 0.05, 0.035, COOL), (1.55, 0.015, WARM)):
        s.disc(r, ("lit", c, 1.2), (0, 0.004, 0), sides=96, hole=r - w)
    return s


def _bench():
    """A round block of wood, with a ring of light that the piece floats over."""
    s = Solid()
    s.lathe([(0.0, 0.0), (0.30, 0.0), (0.30, 0.05), (0.17, 0.12), (0.13, 0.40), (0.17, 0.66), (0.34, 0.72),
             (0.36, 0.74), (0.36, 0.79), (0.34, 0.80), (0.0, 0.80)], WOOD, 48)
    s.disc(0.27, ("lit", WARM, 2.0), (0, 0.803, 0), sides=64, hole=0.255)
    s.disc(0.36 + 0.012, ("metal", (0.80, 0.60, 0.30)), (0, 0.765, 0), sides=48, hole=0.30)
    return s


def _stand():
    s = Solid()
    s.lathe([(0.0, 0.0), (0.20, 0.0), (0.20, 0.04), (0.12, 0.09), (0.10, 0.60), (0.20, 0.70), (0.21, 0.72),
             (0.21, 0.76), (0.0, 0.76)], STONE, 36)
    s.disc(0.17, ("lit", COOL, 1.6), (0, 0.763, 0), sides=48, hole=0.155)
    return s


def bones(who):
    """What somebody who's being made is built round: a figure of sticks."""
    from procibattle.hifi.people import AT
    s, soft, J = Solid(), ("lit", (0.55, 0.65, 0.85), 0.35), who.joints
    ways = [("hips", "spine", "chest", "neck", "head")] + [
        q for a in "lr" for q in (("chest", "arm." + a, "fore." + a, "hand." + a),
                                  ("hips", "thigh." + a, "shin." + a, "foot." + a))]
    for way in ways:
        s.tube([tuple(J[AT[n]]) for n in way], 0.012, soft, 8)
    s.disc(0.10, soft, tuple(J[AT["head"]] + (0, 0.09, 0.02)), (0, 0, 1), sides=32, hole=0.09)
    return s


class Workshop:
    """See the module's doc."""

    def __init__(self, shelf, sound=lambda name, volume=0.5, pitch=1.0: None, me=None):
        self.shelf, self.sound, self.me = shelf, sound, me
        self.bench = bench.Bench(shelf, sound)
        self.models, self.shown, self._lost = {}, {}, None       # shown: {name: a Thing of it, as big as its stand}
        self.here, self.working = False, False           # working: at the bench, on a screen
        self.lead, self.grabs = 1, {}                    # which hand has the tool; {hand: its matrix as it took hold}
        self.turn, self.tilt, self.far, self.over = 0.0, 18.0, 0.9, np.array(bench.AT)
        self.sight, self._drag, self._plane, self._way = None, None, None, None

    # ------------------------------------------------------------------ coming and going
    def enter(self):
        self.here = True
        self.shelf.look()
        self.sound("warp_in", 0.25)

    def leave(self):
        """What's on the bench is kept, and stays there."""
        self.bench.let_go()
        self.bench.save()
        self.bench.tip = None
        self.here = self.working = False
        self.grabs = {}

    def walk(self, at, by):
        x, z = at[0] + by[0], at[1] + by[1]
        far = math.hypot(x, z)
        if far > ROUND - 0.35:
            x, z = x * (ROUND - 0.35) / far, z * (ROUND - 0.35) / far
        if far < 0.45:                                   # (round the bench)
            k = 0.45 / max(far, 1e-6)
            x, z = x * k, z * k
        for p in self._stands():
            d = math.hypot(x - p[0], z - p[2])
            if d < 0.42:
                x, z = p[0] + (x - p[0]) * 0.42 / max(d, 1e-6), p[2] + (z - p[2]) * 0.42 / max(d, 1e-6)
        return float(x), float(z)

    def _stands(self):
        return [np.array((AWAY * math.sin(a), 0.0, -AWAY * math.cos(a))) for a in STANDS]

    def by_bench(self, at):
        return math.hypot(*at) < 1.5

    # ------------------------------------------------------------------ with hands
    def step(self, dt, W, hands):
        b, at = self.bench, []
        for h in hands:
            m = np.eye(4)
            m[:3, :3], m[:3, 3] = h.aim.R, h.grip.p
            at.append(W @ m)
        near = [h.here and h.on is None and math.hypot(*m[[0, 2], 3]) < NEAR + 0.3 and m[1, 3] > 0.5
                for h, m in zip(hands, at)]
        b.tip = None
        for i, h in enumerate(hands):
            if near[i] and "trigger" in h.pressed and i != self.lead and b._stroke is None:
                self.lead = i
        for i, h in enumerate(hands):                    # what's kept: a grip at one opens it
            if h.here and "grip" in h.pressed and not near[i]:
                name = self.at_stand(at[i][:3, 3])
                if name is not None and b.open(name):
                    h.buzz(0.4, 0.03)
        for i, h in enumerate(hands):
            if not near[i]:
                if i == self.lead:
                    b.let_go()
                continue
            h.keeps = True
            if i != self.lead or i in self.grabs:
                h.shape = "hold" if i in self.grabs else "open"
                continue
            h.shape, h.steers = "point", True            # (its stick and buttons are the tool's)
            tip = at[i].copy()
            tip[:3, 3] = (at[i] @ (0.0, 0.012, -0.125 - min(0.05, b.size), 1.0))[:3]
            b.tip = tip
            if "trigger" in h.pressed:
                b.press(tip)
                h.buzz(0.3, 0.02)
            elif b._stroke is not None:
                b.drag(tip)
                if "trigger" not in h.held:
                    b.let_go()
            if abs(h.stick[1]) > 0.25:
                b.resize(math.exp(h.stick[1] * dt * 1.6))
            if "second" in h.pressed:
                b.undo()
            if "first" in h.pressed:
                hows = [k for k, _ in bench.HOWS[:3]]
                b.how = hows[(hows.index(b.how) + 1) % 3 if b.how in hows else 0]
                b.say(dict(bench.HOWS)[b.how])
        self._hold(hands, at, near)

    def _hold(self, hands, at, near):
        """Grips have the piece: one takes it along, two turn it and make it bigger."""
        was, now = self.grabs, {}
        for i, h in enumerate(hands):
            if h.here and "grip" in h.held and (i in was or near[i] and "grip" in h.pressed):
                now[i] = at[i]
        if self.bench._stroke is not None and self.lead in now:
            self.bench.let_go()
        both = [i for i in now if i in was]
        hold = self.bench.hold
        if len(both) == 1:
            hold = now[both[0]] @ np.linalg.inv(was[both[0]]) @ hold
        elif len(both) == 2:
            a, b = ([q[i][:3, 3] for i in both] for q in (was, now))
            u, v = a[1] - a[0], b[1] - b[0]
            k = float(np.linalg.norm(v)) / max(1e-6, float(np.linalg.norm(u)))
            k = min(max(k, 0.02 / self.bench.scale), 8.0 / self.bench.scale)
            m = np.eye(4)
            m[:3, :3] = _turn(u, v) * k
            hold = place((b[0] + b[1]) / 2) @ m @ place(-(a[0] + a[1]) / 2) @ hold
        self.bench.hold, self.grabs = hold, now

    def at_stand(self, p):
        """The name of what's kept on the stand that a place is by."""
        for q, name in zip(self._stands(), self.kept()):
            if math.dist(q + (0, HIGH, 0), p) < 0.34:
                return name
        return None

    def kept(self):
        """What's on the stands: the newest."""
        return [n for n in self.shelf.names if n != self.bench.piece.name][:len(STANDS)]

    # ------------------------------------------------------------------ on a screen
    def sit(self, at):
        """To the bench, from where you stand."""
        self.working, self.over = True, np.array(bench.AT)
        self.bench.say("Hold the left button, and draw")
        self.turn, self.tilt, self.far = math.degrees(math.atan2(at[0], at[1])), 18.0, 0.9

    @property
    def eye(self):
        a, b = math.radians(self.turn), math.radians(self.tilt)
        return self.over + self.far * np.array((math.sin(a) * math.cos(b), math.sin(b), math.cos(a) * math.cos(b)))

    def look(self, dt, keys, ray, free=True):
        """At the bench, with a mouse. free: whether it's over none of the windows."""
        b, p = self.bench, keys.pointer
        if self._drag is not None:
            dx, dy = p[0] - self._drag[0], p[1] - self._drag[1]
            if keys.down("shift_l", "shift"):            # (aside)
                a = math.radians(self.turn)
                self.over += (np.array((math.cos(a), 0, -math.sin(a))) * -dx + np.array((0, 1.0, 0)) * dy) * \
                    self.far * 0.0014
            else:
                self.turn, self.tilt = self.turn - dx * 0.35, max(-85.0, min(85.0, self.tilt + dy * 0.35))
        self._drag = p if keys.down(2, 3) and (free or self._drag is not None) else None
        if free and keys.wheel:
            if keys.down("shift_l", "shift"):
                b.resize(1.12 ** keys.wheel)
            else:
                self.far = max(0.15, min(3.0, self.far * 0.9 ** keys.wheel))
        going = b._stroke is not None
        b.tip = None
        if going or free:
            at, way = ray(*p)
            m = self._under(at, way, going)
            b.tip = m
            if free and keys.tap(1):
                self._plane = m[:3, 3].copy(), self._way
                b.press(m)
            elif going:
                b.drag(m)
        if going and not keys.down(1):
            b.let_go()
        for k, do in (("z", b.undo), ("y", b.redo)):
            if keys.tap(k):
                do()
        for k, how in zip("123", ("add", "cut", "paint")):
            if keys.tap(k):
                b.how = how

    def _under(self, at, way, going):
        """Where a line through a pixel comes to the piece, as a matrix; or to a plane there that faces you."""
        b, m = self.bench, np.eye(4)
        flat = b.tool in ("ball", "box", "can", "pull")
        if not going or not flat:
            q = b._places()[id(b.part)]
            back = np.linalg.inv(q)
            u = back[:3, :3] @ way
            k = float(np.linalg.norm(u))
            hit = self._before(lambda: b.part.ray((back @ (*at, 1.0))[:3], u / k, 50.0 * k))
            if hit is not None:
                p, n = hit
                out = 0.0
                if b.tool == "cubes":                    # (on what's there, or in it)
                    out = b.piece.block * (0.5 if b.how == "add" else -0.5)
                m[:3, 3] = (q @ (*(p + n * out), 1.0))[:3]
                return m
        on = self._plane[0] if going and self._plane is not None else self.over
        self._way = self.over - self.eye
        n = self._way / np.linalg.norm(self._way)
        m[:3, 3] = at + way * ((on - at) @ n / max(1e-6, way @ n))
        return m

    def _before(self, do):
        """do(), with the piece as it was before the stroke that's going on: that isn't to climb up itself."""
        b = self.bench
        was = {} if b._stroke is None else b._stroke["was"]
        now = {}
        for (grid, k), c in was.items():
            chunks = getattr(b.part, grid).chunks
            now[grid, k] = chunks.pop(k, None)
            if c is not None:
                chunks[k] = c
        try:
            return do()
        finally:
            for (grid, k), c in now.items():
                chunks = getattr(b.part, grid).chunks
                chunks.pop(k, None)
                if c is not None:
                    chunks[k] = c

    # ------------------------------------------------------------------ how it's seen
    def words(self, headset):
        if headset:
            name = None if self.bench.tip is not None else self.sight
            return (name.capitalize(), "Grip it, to work on it again") if name else None
        return None

    def _shelf(self):
        """Has what's on the stands made, one at a time, in a thread of its own."""
        kept = self.kept()
        stamp = {n: self.shelf._seen.get(pieces._file(n)) for n in kept}
        for n in [n for n, (t, thing) in self.shown.items() if stamp.get(n) != t]:
            thing = self.shown.pop(n)[1]
            if thing is not None:
                thing.delete()
        if self._lost is not None:
            if self._lost[0].is_alive():
                return
            _, n, t, got = self._lost
            self._lost = None
            if stamp.get(n) == t:
                a = got[0] if got else None
                self.shown[n] = t, None if a is None or not len(a["idx"]) else hifi_view.Thing(a)
        n = next((n for n in kept if n not in self.shown), None)
        if n is not None:
            got = []

            def make(where=self.shelf.where, n=n, got=got):
                a = pieces.Shelf(where).model(n)
                if a is not None and len(a["idx"]):      # as big as its stand has room for
                    lo, hi = a["pos"].min(0), a["pos"].max(0)
                    k = 0.36 / max(1e-3, float((hi - lo).max()))
                    a = dict(a, pos=(a["pos"] - (lo + hi) / 2) * k)
                got.append(a)
            t = threading.Thread(target=make, daemon=True)
            self._lost = t, n, stamp[n], got
            t.start()

    def _dressed(self):
        """Whom clothes are cut for: whoever's in the mirror."""
        who, use = getattr(self.me, "who", None), self.bench.piece.use
        if who is None or use not in ("outfit", "avatar"):
            self.bench.who = None
            return
        if use == "avatar":
            if self.models.get("who") is not who:
                if "bones" in self.models:
                    self.models.pop("bones").delete()
                self.models["bones"], self.models["who"] = hifi_view.Thing(bones(who).arrays()), who
            self.bench.who = who, [self.models["bones"]], None
        else:
            t = self.me.things
            self.bench.who = who, [t[k] for k in ("body", ("l", "open"), ("r", "open")) if k in t], True

    def make(self):
        """Puts the room on the GPU."""
        for k, s in (("floor", _floor()), ("bench", _bench()), ("stand", _stand())):
            self.models[k] = hifi_view.Thing(s.arrays())
        self.ground = scene.Mesh([(-60, 0, -60), (60, 0, -60), (60, 0, 60), (-60, 0, 60)], None,
                                 [(0, 0), (1, 0), (1, 1), (0, 1)], None, [0, 2, 1, 0, 3, 2])

    def draw(self, house, camera, frame, eye, time, near=0.0, beat=1.0, more=(), glows=None):
        """house: the hub's Place, whose View and Glow it's drawn with."""
        if "floor" not in self.models:
            self.make()
        self._shelf()
        self._dressed()
        self.bench.update()
        M, eye = self.models, np.asarray(eye, float)
        look = planet_view.Look(camera, frame, tuple(eye), sun=(0.35, 0.75, 0.6), colour=(1.5, 1.4, 1.25))
        v, back, glow = house.view, place(-eye), house.glow
        g.glClearColor(0.3, 0.32, 0.45, 1.0)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        glow.begin(look)
        g.glDepthMask(False)
        glow.draw("haze", house.sky, np.eye(4), time=time, shade=beat)
        g.glDepthMask(True)
        v.begin(look, sky=np.array((0.72, 0.70, 0.78)) * beat, ground=np.array((0.40, 0.36, 0.36)) * beat, outside=0.8)
        rows = [(M["floor"], np.eye(4)), (M["bench"], np.eye(4))]
        kept = self.kept()
        for i, p in enumerate(self._stands()):
            rows.append((M["stand"], place(p)))
            thing = self.shown.get(kept[i], (None, None))[1] if i < len(kept) else None
            if thing is not None:
                rows.append((thing, place(p + (0, HIGH, 0), time * 14.0 + i * 40.0)))
        rows += self.bench.rows() + self.bench.ghosts() + list(more)
        lamps = [((0.9, 2.3, 1.1), (3.6, 3.2, 2.7), 5.0), ((-1.2, 2.0, 0.6), (1.6, 1.9, 2.3), 4.5),
                 ((0.0, 0.95, 0.0), np.array(WARM) * 0.5, 1.2)]
        v.lights = [(tuple(np.array(p) - eye), tuple(np.array(c) * beat), r) for p, c, r in lamps]
        v.draw([(q[0], back @ q[1], *q[2:]) for q in rows], 0.02 if self.working else 0.04, 120.0)
        v.lights = []
        glow.draw("shroud", self.ground, back @ place((0, 0.02, 0)), clear=True, time=time, shade=beat)
        glow.draw("mist", house.mist, back @ DOOR.matrix, clear=True, time=time, colour=(1.0, 0.86, 0.66), near=near)
        if glows is not None:
            glows(glow, back)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)

    def close(self):
        if self.here:
            self.leave()
        self.bench.save()


def _turn(u, v):
    """The least turn that takes the way u to the way v."""
    u, v = u / max(1e-9, np.linalg.norm(u)), v / max(1e-9, np.linalg.norm(v))
    w, c = np.cross(u, v), float(u @ v)
    if c < -0.9999:
        return np.eye(3)
    x = np.array(((0, -w[2], w[1]), (w[2], 0, -w[0]), (-w[1], w[0], 0)))
    return np.eye(3) + x + x @ x / (1.0 + c)
