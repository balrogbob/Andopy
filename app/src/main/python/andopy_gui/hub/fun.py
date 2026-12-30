"""Being in the fun hall (playhall.py has what's there): walking up its stairs, crawling, climbing, bouncing, sliding,
and a pit of balls that are pushed about, picked up and thrown.

    fun = Fun(sound)
    fun.make(house.fun)                       # once there's a GPU
    fun.enter((x, 0, z), view)                # through its door
    fun.step(dt, ahead, want, jump, hold)     # each frame: fun.p are your feet, fun.duck how low you have to be
    fun.leave()

In a headset your own hands climb (a grip on a rung, a net, an edge) and throw; but all of it can be got through with
the stick, too: walk at a ladder and you go up it, and where it's low you duck by yourself.
"""
import math

import numpy as np

from andopy_gui import afoot, physics, posture, scene
from andopy_gui.gl import gles as g
from andopy_gui.hub import playhall as H
from andopy_gui.maker import hifi_view
from procibattle.hifi.geo import Solid, place

BALLS = 460                                              # that move
ONLY_BALLS, BACK = 8, 40.0                               # a layer; how long a ball may lie about, seconds
TALL = 1.66


class Walker(afoot.Climber):
    """Somebody in there. bounced, slid: whether that's just begun; riding: the Slide they're on; low: how far down."""

    def __init__(self, world, hall):
        super().__init__(world, None, TALL, feel=self._feel)
        self.hall, self.off, self.on = hall, True, True
        self.riding, self.along, self.fast = None, 0.0, 0.0
        self.duck, self.hold, self.bounced, self.slid, self.climbing = 0.0, False, 0.0, False, None
        x0, x1, z0, z1 = H.CASTLE
        self._soft = x0 - 0.05, x1 - 0.1, z0 + 0.1, z1 - 0.1

    def go(self, dt, view, ahead, want, jump, hold):
        """dt more seconds. hold: whether jump's held down (it bounces you higher)."""
        self.hold, self.bounced, self.slid = hold, 0.0, False
        ahead, want = np.asarray(ahead, float), np.asarray(want, float)
        need = 0.85 if self.riding is not None else self._need(want) if not self.held else 0.0
        self.duck += max(-dt * 2.2, min(dt * 5.0, need - self.duck))
        if self.world.hands is not None:
            posture.hold(view, self.duck)
            self.step(dt, self.p, ahead, want, jump)
            self.off = True
        else:
            self.landed, self.holds = 0.0, [None, None]
            self._go(dt, want, jump)
        if self.p[1] < -20.0:                            # (there's nothing down there)
            self.p, self.v = np.array((H.X0 + 1.0, 0.0, H.DOOR[0])), np.zeros(3)
        return self.at

    def _feel(self, p):
        return any((p > lo - 0.09).all() and (p < hi + 0.09).all() for lo, hi in self.hall.nets)

    def _in_castle(self, p):
        x0, x1, z0, z1 = self._soft
        return x0 < p[0] < x1 and z0 < p[2] < z1

    def _ground(self, p, up=None):
        low = super()._ground(p, up)
        if self._in_castle(p) and low < H.FLAT <= p[1] + (self.STEP if up is None else up):
            return H.FLAT
        return low

    def _need(self, want):
        """How far down the head has to be for what's over it, and over where they're going."""
        fast, most = float(np.linalg.norm(want)), 0.0
        for far in (0.0, 0.32, 0.60) if fast > 0.1 else (0.0, ):
            q = self.p + UP * 0.34
            if far:
                to = q + want / fast * far
                if not self._clear(q, to):
                    break
                q = to
            got = self.world.ray(q, UP, self.tall, physics.THINGS)
            if got is not None and got[0].kind != physics.FREE:
                most = max(most, self.tall + 0.20 - 0.34 - got[1])
        return min(most, self.tall - 0.62)

    # ------------------------------------------------------------------ the ways to go
    def _hang(self, dt, reach, eye):
        self.riding = self.climbing = None
        super()._hang(dt, reach, eye)

    def _go(self, dt, want, jump):
        self.low = max(self.low, self.duck) if self.world.hands is not None else self.duck
        if self.riding is not None:
            return self._ride(dt)
        fast = float(np.linalg.norm(want))
        if self.on and fast > 0.1:
            for s in self.hall.slides:
                top, way = s.path[0], s.path[1] - s.path[0]
                d = top - self.p
                if abs(d[1]) < 0.35 and math.hypot(d[0], d[2]) < 0.45 and float(want @ way) > 0.3 * fast * \
                        float(np.linalg.norm(way)):
                    self.riding, self.along, self.fast, self.slid = s, 0.05, 1.2, True
                    self.slack = self.at - s.at(self.along)[0]
                    return self._ride(dt)
        on = next((q for q in self.hall.ladders if q.at(self.p)), None)
        if on is not None and not jump:
            along = float(want[0] * on.way[0] + want[2] * on.way[1])
            if along > 0.25 or along < -0.25 and self.p[1] > on.y0 + 0.12 or \
                    self.climbing is on and self.p[1] > on.y0 + 0.12 and fast < 0.25:
                return self._climb(dt, on, along)
        self.climbing = None
        soft = self._in_castle(self.p)
        super()._go(dt, want, jump)
        if soft and self.v[1] > 0 and jump:
            self.v[1] = 4.4
        if self.landed and self._in_castle(self.p) and abs(self.p[1] - H.FLAT) < 0.1 and \
                (self.landed > 1.6 or self.hold):
            self.bounced = self.landed
            self.v[1], self.on = min(6.2, max(self.landed * 0.80 + (1.5 if self.hold else 0.0),
                                              3.4 if self.hold else 0.0)), False

    def _climb(self, dt, ladder, along):
        """Up or down the rungs, in the middle of them."""
        self.climbing, self.on, self.v = ladder, True, np.zeros(3)
        self.slack *= max(0.0, 1.0 - dt * 5)
        by = 1.35 * dt * (1 if along > 0.25 else -1 if along < -0.25 else 0)
        y = self.p[1] + by
        to = np.array((ladder.x - ladder.way[0] * 0.36, 0.0, ladder.z - ladder.way[1] * 0.36))
        self.p[[0, 2]] += (to - self.p)[[0, 2]] * min(1.0, dt * 6)
        if y >= ladder.y1:                               # off its top, on to the floor there
            self.p = np.array((ladder.x + ladder.way[0] * 0.24, ladder.y1, ladder.z + ladder.way[1] * 0.24))
            self.slack = to + UP * (ladder.y1 - by) - self.p
            self.climbing = None
        else:
            self.p[1] = max(ladder.y0, y)

    def _ride(self, dt):
        s = self.riding
        _, way = s.at(self.along)
        flat = math.hypot(way[0], way[2])
        self.fast = min(5.2, max(0.9, self.fast + dt * (9.8 * -way[1] - 9.8 * 0.14 * flat - 0.10 * self.fast ** 2)))
        self.along += self.fast * dt
        self.p, way = s.at(self.along)
        self.slack *= max(0.0, 1.0 - dt * 5)
        self.v, self.on = way * self.fast, False
        if self.along >= s.long[-1]:
            self.riding = None


UP = afoot.UP

_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 position;
uniform mat4 view, projection;
uniform vec4 at[120];                                    // where each is; and which colour
uniform vec3 paints[6];
uniform float size;
out vec3 v_at, v_normal;
flat out vec3 v_colour;
void main() {
    vec4 a = at[gl_InstanceID];
    v_at = a.xyz + position * size;
    v_normal = position;
    v_colour = paints[int(a.w + 0.5)];
    gl_Position = projection * view * vec4(v_at, 1.0);
}
"""
_FS = """#version 300 es
precision highp float;
in vec3 v_at, v_normal;
flat in vec3 v_colour;
uniform vec3 lamp[3], glow[3];
uniform float dark, depth;                               // depth: how high the pit's rim is, from the eye
out vec4 frag;
void main() {
    vec3 n = normalize(v_normal), to = normalize(-v_at), c = mix(vec3(0.10, 0.09, 0.13), vec3(0.34, 0.32, 0.38),
                                                                   n.y * 0.5 + 0.5);
    c *= mix(0.35, 1.0, smoothstep(-0.70, -0.25, v_at.y - depth));       // (it's darker, down between the others)
    vec3 shine = vec3(0.0);
    for (int i = 0; i < 3; i++) {
        vec3 l = lamp[i] - v_at;
        float d = length(l), k = 1.0 / (1.0 + d * d * 0.16);
        l /= d;
        c += glow[i] * k * max(dot(n, l), 0.0);
        shine += glow[i] * k * pow(max(dot(n, normalize(l + to)), 0.0), 48.0);
    }
    vec3 base = v_colour * v_colour;
    frag = vec4(sqrt(clamp(base * c + shine * 0.22, 0.0, 1.0)) * dark, 1.0);
}
"""


def _many(shader, name, rows):
    """A whole array of a shader's, in one go."""
    rows = np.ascontiguousarray(rows, np.float32)
    put = g.glUniform4fv if rows.shape[1] == 4 else g.glUniform3fv
    put(shader.uniforms[name][0], len(rows), rows)


class _Balls:
    """The pit's, on the GPU: many at once."""
    AT_ONCE = 120

    def __init__(self, r):
        self.shader, self.r = scene.Shader(_VS, _FS), r
        s = Solid()
        s.ball(1.0, ("paint", (1.0, 1.0, 1.0)), (0, 0, 0), 8, 12)
        a = s.arrays()
        self.mesh = scene.Mesh(a["pos"], None, None, None, a["idx"].ravel())
        self.count = a["idx"].size

    def draw(self, glow, at, eye, lamps, dark=1.0):
        """at: (n, 4) places in the house, and which colour."""
        at = np.array(at, np.float32)
        at[:, :3] -= np.asarray(eye, np.float32)
        at = at[np.argsort((at[:, :3] ** 2).sum(1))]     # (the nearest hide the rest)
        s = self.shader.use()
        s.set("view", glow.view)
        s.set("projection", glow.proj)
        s.set("size", self.r)
        s.set("dark", dark)
        s.set("depth", H.RIM - float(eye[1]))
        _many(s, "paints", np.array([*H.FOAM, H.WHITE], np.float32) ** 0.6)
        near = sorted(lamps, key=lambda q: float(np.linalg.norm(q[0] - (31.0, 2.5, -10.0))))[:3]
        _many(s, "lamp", [q[0] - eye for q in near])
        _many(s, "glow", [q[1] * 0.16 for q in near])
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_CULL_FACE)
        g.glBindVertexArray(self.mesh.vao)
        for i in range(0, len(at), self.AT_ONCE):
            part = at[i:i + self.AT_ONCE]
            _many(s, "at", part)
            g.glDrawElementsInstanced(g.GL_TRIANGLES, self.count, self.mesh.index_type, None, len(part))
        g.glBindVertexArray(0)


class Fun:
    """See the module's doc."""

    def __init__(self, sound):
        self.sound, self.on, self.p = sound, False, np.zeros(3)
        self.hall = self.world = self.walker = self.view = None
        self.time, self._tick, self._stepped, self._away = 0.0, 0.0, 0.0, {}

    duck = property(lambda self: self.walker.duck if self.on and self.world.hands is None else 0.0,
                    doc="How far down your eyes are, on a screen (a headset's are where they are).")

    # ------------------------------------------------------------------ what's there
    def make(self, hall):
        """Its solid parts, and what moves in it."""
        self.close()
        self.hall, self.world = hall, physics.World(substeps=3)
        self.world.afar = 5.0
        for i in range(0, len(hall.hard), 8):
            self.world.fixed(hall.hard[i:i + 8], friction=0.6)
        x0, x1, z0, z1 = H.PIT
        mid = (x0 + x1) / 2, (z0 + z1) / 2
        self.world.fixed([physics.Box((x1 - x0, H.BED, z1 - z0), (mid[0], H.BED / 2, mid[1]))], layer=ONLY_BALLS)
        self.games = hall.midway
        self.games.make(self.world, self.sound)
        rng = np.random.default_rng(5)
        self.balls, r = [], H.BALL
        for i in range(BALLS):
            self.balls.append(self.world.free(physics.Ball(r), self._drop(rng, i), 0.03, friction=0.35, bounce=0.25,
                                              slow=0.4, turn_slow=0.8))
        self.colour = rng.integers(0, 6, BALLS).astype(np.float32)
        # those under them don't move, and nobody can tell
        bed, step = [], r * 1.95
        for k in range(2):
            for i, x in enumerate(np.arange(x0 + r + (k % 2) * r, x1 - r + 0.01, step)):
                for z in np.arange(z0 + r + (i % 2) * r, z1 - r + 0.01, step):
                    bed.append((x + rng.uniform(-.02, .02), r * (0.9 + 1.05 * k), z + rng.uniform(-.02, .02),
                                rng.integers(6)))
        self.bed = np.array(bed, np.float32)
        for _ in range(150):                             # (they've settled, by the time you're there)
            self.world.step(1 / 60)
        self.body = self.world.moved(physics.Rod((0, 0.30, 0), (0, 1.35, 0), 0.24), (0, -60, 0), layer=physics.PLAYER,
                                     hits=physics.THINGS)
        # the castle's floor: bolsters side by side, that give
        x0, x1, z0, z1 = H.CASTLE
        n = 11
        self.wide = (x1 - x0 - 0.3) / n
        self.rolls = np.array([x0 + 0.12 + (i + 0.5) * self.wide for i in range(n)])
        self.sunk, self.sinks = np.zeros(n), np.zeros(n)
        self._roll = Solid()
        r = self.wide * 0.56
        self._roll.tube([(0, FLOOR - r, z0 + 0.1), (0, FLOOR - r, z1 - 0.1)], r, ("rubber", (1, 1, 1)), 18)
        self.gpu = None

    @staticmethod
    def _drop(rng, i=0):
        x0, x1, z0, z1 = H.PIT
        r = H.BALL
        return rng.uniform(x0 + r, x1 - r), H.BED + r + 0.0022 * i, rng.uniform(z0 + r, z1 - r)

    def paint(self):
        """Puts it on the GPU."""
        self.games.paint()
        self.gpu = _Balls(H.BALL)
        self.pictures = [scene.Texture(_words(text, w, h, c), repeat=False) for text, _, w, h, c in self.hall.signs]
        self.boards = [_board(w, h) for _, _, w, h, _ in self.hall.signs]
        self.poster, self.sheet = scene.Texture(_poster(), repeat=False), _board(*H.SCREEN)
        a = self._roll.arrays()
        self.things = []
        for i in range(len(self.rolls)):
            col = np.array(a["col"])
            col[:, :3] = H.FOAM[(1, 2, 0)[i % 3]]
            self.things.append(hifi_view.Thing(dict(a, col=col)) if i < 3 else self.things[i % 3])

    def close(self):
        if self.world is not None:
            self.world.close()
            self.world = self.walker = None
        self.on = False

    film = None                                          # what a friend shows on the big screen (shown.Reel)

    # ------------------------------------------------------------------ in it
    def enter(self, at, view):
        """In through the door; or put down somewhere in it: (x, y, z)."""
        if self.world is None:
            return
        self.on, self.view, self.world.view = True, view, view
        self.walker = Walker(self.world, self.hall)
        self.walker.p = self.p = np.array(at, float)

    def leave(self):
        self.on = False
        if self.world is not None:
            if self.world.hands is not None:
                self.world.hands.close()
                self.world.hands = None
            self.body.put((0, -60, 0))

    def step(self, dt, ahead, want, jump=False, hold=False, look=None):
        """dt seconds more in there. Your feet. look: where the eyes are and which way they look, for the games, if
        it's known better than by standing up straight."""
        w, self.time = self.walker, self.time + dt
        ahead, want = np.asarray(ahead, float), np.asarray(want, float)
        eye, see = look or (w.at + UP * (TALL - w.duck), ahead)
        at = self.games.near is not None                 # (by a game, what jumps elsewhere plays it)
        side = np.cross(ahead, UP)
        self.games.step(dt, eye, see, at and jump, at and hold, (float(want @ side), -float(want @ ahead)) if at else
                        (0.0, 0.0))
        if at:
            jump = hold = False
            if self.games.busy:
                want = want * 0.0
        was = w.p.copy()
        self.p = w.go(dt, self.view, ahead, want, jump, hold)
        self.body.go_to(place(w.p + UP * (0.05 - min(0.5, w.low * 0.5))))
        self.world.step(dt, self.p + UP * TALL)
        self._feel_it(dt, w, was)
        self._lost(dt)
        return self.p

    def _feel_it(self, dt, w, was):
        """What's heard of it, and the castle's floor under your feet."""
        inside = w._in_castle(w.p)
        for k in range(4):                               # (small steps: it's springy)
            weigh = np.exp(-((self.rolls - w.p[0]) / 0.42) ** 2) if inside else 0.0
            to = 0.11 * weigh if inside and w.p[1] < H.FLAT + 0.06 else 0.0
            self.sinks += (260.0 * (to - self.sunk) - 7.0 * self.sinks) * dt / 4
            self.sunk += self.sinks * dt / 4
        if w.bounced:
            self.sinks += np.exp(-((self.rolls - w.p[0]) / 0.6) ** 2) * min(1.6, w.bounced * 0.35)
            self.sound("stomp", min(0.30, 0.05 + w.bounced * 0.05), 0.75)
        elif w.landed > 2.0:
            self.sound("footstep_wood", min(0.5, w.landed * 0.07))
        if w.slid:
            self.sound("whistle", 0.10, 1.4)
        if w.on or w.climbing is not None:
            self._stepped += float(np.linalg.norm(w.p - was))
            if self._stepped > (0.40 if w.climbing is not None else 0.75):
                self._stepped = 0.0
                self.sound("rattle" if self.wading else "footstep_grass" if not inside else "bump",
                           0.10 if self.wading or inside else 0.16)
        self._tick -= dt
        if self._tick <= 0:                              # the hardest knock of a ball
            hits = [h for h in self.world.hits if h.speed > 1.2 and h.a is not None and h.b is not None and
                    (h.a.kind == physics.FREE or h.b.kind == physics.FREE)]
            if hits:
                h = max(hits, key=lambda q: q.speed)
                far = float(np.linalg.norm(np.array(h.p) - self.p))
                self._tick = 0.07
                self.sound("piece_tap", min(0.25, h.speed * 0.05) / (1.0 + far * 0.4), 0.8 + 0.4 * (h.speed % 1.0))

    bouncing = property(lambda self: self.walker is not None and self.walker._in_castle(self.walker.p))

    @property
    def wading(self):
        """Whether you're among the balls."""
        x0, x1, z0, z1 = H.PIT
        p = self.walker.p
        return x0 < p[0] < x1 and z0 < p[2] < z1 and p[1] < 0.4

    def _lost(self, dt):
        """A ball that's been out of the pit a long time goes back in."""
        x0, x1, z0, z1 = H.PIT
        self.where = m = self.world.matrices(self.balls)[:, :3, 3]
        out = (m[:, 0] < x0) | (m[:, 0] > x1) | (m[:, 2] < z0) | (m[:, 2] > z1) | (m[:, 1] < -0.5)
        held = [s.held for s in self.world.hands.sides] if self.world.hands is not None else []
        for i in np.flatnonzero(out):
            self._away[i] = self._away.get(i, 0.0) + dt if self.balls[i] not in held else 0.0
            if self._away[i] > BACK or m[i, 1] < -3.0:
                x, _, z = self._drop(np.random.default_rng(i))
                self.balls[i].put((x, 1.3, z))
                self._away[i] = 0.0
        for i in [i for i in self._away if not out[i]]:
            del self._away[i]

    # ------------------------------------------------------------------ seen
    def rows(self):
        return [(t, place((x, -s, 0))) for t, x, s in zip(self.things, self.rolls, self.sunk)] + \
            self.games.rows(self.p if self.on else np.array((H.X0 - 1.0, 0.0, H.DOOR[0])))

    def glows(self, glow, back, eye, lamps, dark=1.0):
        where = getattr(self, "where", None)
        if where is None:
            where = self.where = self.world.matrices(self.balls)[:, :3, 3]
        eye = np.asarray(eye, float)
        self.gpu.draw(glow, np.concatenate([np.column_stack([where, self.colour]), self.bed]), eye, lamps, dark)
        shown = self.film.texture() if self.film is not None else None
        if shown is None:
            glow.draw("picture", self.sheet, back @ self.hall.screen, self.poster, shade=dark)
        else:
            w, h = self.film.size
            k = w / h * H.SCREEN[1] / H.SCREEN[0]
            glow.draw("tv", self.sheet, back @ self.hall.screen, shown, tint=(min(1.0, k), min(1.0, 1.0 / k), 0.0),
                      colour=(-9.0, -9.0, w / h), time=0.0)
        for (_, m, _, _, _), t, b in zip(self.hall.signs, self.pictures, self.boards):
            glow.draw("sign", b, back @ m, t, clear=True, colour=(dark, dark, dark))
        self.games.glows(glow, back, eye, dark)


FLOOR = H.FLAT


def _board(w, h):
    from andopy_gui.hub.place import quad
    return quad(w, h, -h / 2)


def _poster():
    """What the big screen shows while nobody's sending anything to it."""
    from andopy_gui.hub.place import lettered
    w, h = 960, 540
    y, x = np.mgrid[0:h, 0:w] / h
    out = np.zeros((h, w, 3))
    out[:] = (18, 10, 46)
    turn = np.arctan2(y - 0.52, x - w / h / 2)
    out[np.sin(turn * 14) > 0] = (32, 16, 74)            # rays from the middle
    rng = np.random.default_rng(3)
    for i in range(70):
        cx, cy, r = rng.uniform(0, w / h), rng.uniform(0, 1), rng.uniform(0.008, 0.03)
        if abs(cy - 0.5) > 0.2:
            out[(x - cx) ** 2 + (y - cy) ** 2 < r * r] = np.array(H.NEON[i % 5]) * 235
    for text, at, high, c in (("THE FUN HALL", 0.40, 130, H.NEON[0]), ("CLIMB  BOUNCE  SLIDE", 0.62, 62, H.NEON[1])):
        q = lettered(text, w, high, tuple(int(255 * min(1.0, 0.3 + 0.8 * k)) for k in c), "rounded")
        top, a = int(at * h) - high // 2, q[..., 3:] / 255.0
        out[top:top + high] = out[top:top + high] * (1 - a) + q[..., :3] * a
    return out.astype(np.uint8)


def _words(text, w, h, colour):
    from andopy_gui.hub.place import lettered
    high = 96
    colour = tuple(int(255 * min(1.0, 0.25 + 0.85 * c)) for c in colour)
    return lettered(text, int(high * w / h), high, colour, "rounded")
