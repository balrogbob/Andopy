"""Shardlight: a fighting game of the arcade kind (andopy_gui.arcade) from the year they found out about depth.
Everybody has about three hundred flat facets, the camera goes round the two of them, and there's an edge to the floor.
The rules are in andopy_gui.bout, the people are procibattle's, boiled down by arcade.facets(), and there's no depth
buffer: the far facets are drawn first.

Left and right walk; holding away from them blocks. Up and down step round them, into the picture and out of it, and a
blow that's coming straight at you goes by. A punches, and goes on into a combination; towards them it's a cross; away
from them an uppercut, and they stay in the air for as long as you keep hitting them (a little less each time). B kicks;
away, it sweeps; towards somebody who's right there it's a throw. X is your own special, when the blue bar's full. Off
the edge is out.

Keys: the arrows or W A S D, Z (or Space), X and C. A gamepad's stick, A, B and X, or thumbs. In the hub's game room in
a headset it's one of the cabinets.
"""
import math
import random

import numpy as np

from andopy_gui import arcade, awards, bout

W, H = 320, 240
CUPS = awards.Awards("shardlight", [
    awards.Award("match", "First Facet", "Win a match", icon="quest"),
    awards.Award("edge", "Mind the Edge", "Win a round by putting them off the floor", icon="xp"),
    awards.Award("combo", "Brilliant Cut", "Land six blows running", icon="favourite"),
    awards.Award("all", "Shardlight", "Beat everybody there is", icon="trophy")])
F, M = bout.Fighter, bout.Move
WHO = [
    F("Vantry", ("tracksuit", 3, "everyday"), 1.05, 1.0,
      M("cross", 0.16, 0.36, 0.24, 0.85, 16, push=3.0, lift=3.0, go=5.0, kind="dash"),
      "Came for a run. Stayed.", (0.25, 0.85, 0.80)),
    F("Oskeld", ("brute", 1, "heroes"), 0.85, 1.25,
      M("slam", 0.40, 0.1, 0.42, 3, 18, high="low", push=1.6, lift=3.6, kind="wave", shot="shards"),
      "The floor's a weapon too.", (1.0, 0.65, 0.30)),
    F("Ysolde", ("mystic", 2, "heroes"), 1.0, 0.95,
      M("blast", 0.34, 0.1, 0.34, 3, 14, push=2.6, lift=2.0, kind="shot", shot="star"),
      "Knows what you'll do next.", (1.0, 0.50, 0.25)),
    F("Pell", ("gadgeteer", 3, "heroes"), 1.10, 0.90,
      M("throw", 0.36, 0.1, 0.34, 3, 13, push=2.4, kind="shot", shot="cog"),
      "Built most of it out of spares.", (0.70, 0.45, 1.0)),
    F("Quill", ("speedster", 4, "heroes"), 1.25, 0.80,
      M("high_kick", 0.14, 0.42, 0.24, 1.15, 7, push=0.9, kind="whirl"),
      "Already behind you.", (1.0, 0.90, 0.35)),
    F("Mother Anvil", ("active", 2, "elders"), 0.92, 1.12,
      M("uppercut", 0.16, 0.30, 0.42, 0.85, 19, push=1.0, lift=5.2, go=0.8, kind="rise"),
      "Seventy-one. Undefeated.", (1.0, 0.55, 0.70)),
    F("Sable", ("masked", 5, "heroes"), 1.12, 1.0,
      M("jab", 0.20, 0.30, 0.24, 1.0, 17, push=2.4, lift=2.8, kind="behind"),
      "Says nothing. Owes money.", (0.55, 0.70, 1.0)),
    F("Aurel", ("elemental", 6, "heroes"), 1.08, 1.15,
      M("blast", 0.26, 0.1, 0.30, 3, 17, push=3.0, lift=2.6, kind="shot", shot="star"),
      "It's their light everybody's after.", (1.0, 0.95, 0.70))]
CLIPS = ("guard", "advance", "jab", "cross", "high_kick", "uppercut", "kick", "heave", "hit", "die", "cheer")
LIGHT = np.array((-0.45, 0.72, -0.52), np.float32)
LIGHT /= np.linalg.norm(LIGHT)

board = None                                             # (made at the end)
MADE = {}                                                # name: the facets of each, from arcade.facets()


def prepare(b):
    for i, w in enumerate(WHO):
        which, seed, kit = w.look
        MADE[w.name] = arcade.facets(which, seed, tuple(dict.fromkeys((*CLIPS, w.special.clip))), "characters/" + kit)
        yield (i + 1) / len(WHO)


# ----------------------------------------------------------------- something to look through
class Eye:
    """A camera. at: where it is; to: what it looks at; wide: pixels to a metre, a metre off."""

    def __init__(self, at, to, wide=250.0, mid=(W / 2, 112)):
        self.at, self.mid, self.wide = np.asarray(at, np.float32), mid, wide
        f = np.asarray(to, np.float32) - self.at
        f /= np.linalg.norm(f)
        r = np.cross((0.0, 1.0, 0.0), f)
        r /= np.linalg.norm(r)
        self.turn = np.stack((r, np.cross(f, r), f), 1).astype(np.float32)

    def sees(self, corners):
        """(n, 4, 3) in the world: where that is on the screen, how far off each is, and which are all before it."""
        q = (corners - self.at) @ self.turn
        z = np.maximum(q[..., 2], 0.05)
        p = np.stack((self.mid[0] + q[..., 0] / z * self.wide, self.mid[1] - q[..., 1] / z * self.wide), -1)
        return p, q[..., 2].mean(1), (q[..., 2] > 0.25).all(1)

    def spot(self, x, y, z):
        q = (np.array((x, y, z), np.float32) - self.at) @ self.turn
        d = max(0.05, float(q[2]))
        return self.mid[0] + float(q[0]) / d * self.wide, self.mid[1] - float(q[1]) / d * self.wide, self.wide / d


def normals(corners):
    n = np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1])
    return n / (np.linalg.norm(n, axis=1)[:, None] + 1e-9)


def drawn(b, eye, corners, hues, fog=None, far=(9.0, 24.0), both=False, lit=True):
    """Facets, the farthest first; what's turned away isn't. fog: the colour of far off."""
    n = normals(corners)
    p, z, ahead = eye.sees(corners)
    towards = ((corners.mean(1) - eye.at) * n).sum(1)
    keep = ahead & ((towards < 0) | both)
    if lit:
        k = 0.42 + 0.80 * np.maximum(0.0, (n * np.where(towards < 0, 1, -1)[:, None]) @ LIGHT)
        hues = hues * k[:, None]
    if fog is not None:
        f = np.clip((z - far[0]) / (far[1] - far[0]), 0.0, 1.0)[:, None]
        hues = hues * (1 - f) + np.asarray(fog, np.float32) * f
    which = np.nonzero(keep)[0]
    which = which[np.argsort(-z[which])]
    b.facets(p[which], np.minimum(hues[which], 1.0))


def posed(name, clip, frame):
    """Somebody's facets that far into a clip, as smooth as you like."""
    poses, _ = MADE[name][1][clip]
    n = len(poses)
    i = int(math.floor(frame))
    u = frame - i
    return poses[i % n] * (1 - u) + poses[(i + 1) % n] * u if u and i % n + 1 < n else poses[i % n]


def turned(q, ax, az, at=(0.0, 0.0, 0.0)):
    """Facets that look along +z, to look along (ax, az), there."""
    r = np.array(((az, 0.0, -ax), (0.0, 1.0, 0.0), (ax, 0.0, az)), np.float32)
    return q @ r + np.asarray(at, np.float32)


# ----------------------------------------------------------------- the floors, and what's round them
class Place:
    """A floor eight-sided, tiled, and a lot of blocks a long way off."""

    def __init__(self, seed, sky, floor, edge, blocks, kind):
        rng = random.Random(seed)
        self.sky, r = sky, 4.8
        quads, hues = [], []
        for i in range(-8, 8):
            for j in range(-8, 8):
                c = [(x * 0.62, z * 0.62) for x, z in ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j))]
                if max(math.hypot(*q) for q in c) > r:
                    c = [(x * min(1, r / max(0.01, math.hypot(x, z))), z * min(1, r / max(0.01, math.hypot(x, z))))
                         for x, z in c]
                    (x0, z0), (x1, z1), (x2, z2), (x3, z3) = c
                    if abs((x2 - x0) * (z3 - z1) - (z2 - z0) * (x3 - x1)) < 0.05:
                        continue
                quads.append([(x, 0.0, z) for x, z in c])
                k = 0.92 + 0.16 * rng.random()
                hues.append([v * k for v in floor[(i + j) % 2]])
        self.floor = np.array(quads, np.float32), np.array(hues, np.float32)
        quads, hues = [], []
        for i in range(32):                              # (its side)
            a, c = i / 32 * math.tau, (i + 1) / 32 * math.tau
            p, q = (math.cos(a) * r, math.sin(a) * r), (math.cos(c) * r, math.sin(c) * r)
            for y0, y1, k in ((0.0, -0.22, 1.25), (-0.22, -1.6, 0.5)):
                quads.append([(p[0], y0, p[1]), (q[0], y0, q[1]), (q[0], y1, q[1]), (p[0], y1, p[1])])
                hues.append([v * k * (0.85 + 0.3 * (i % 2)) for v in edge])
        self.edge = np.array(quads, np.float32), np.array(hues, np.float32)
        quads, hues = [], []
        for i in range(34):
            a, d = i / 34 * math.tau + rng.uniform(-0.06, 0.06), rng.uniform(11, 21)
            x, z = math.cos(a) * d, math.sin(a) * d
            hue, turn = blocks[i % len(blocks)], a + rng.random()
            if kind == "shards":
                self.spike(quads, hues, x, -4, z, rng.uniform(0.7, 1.7), rng.uniform(6, 14), hue, rng, 5)
            elif kind == "towers":
                self.block(quads, hues, x, -9, z, rng.uniform(1.2, 2.4), rng.uniform(9, 19), hue, a, 1.0, rng)
            elif kind == "mesas":
                self.block(quads, hues, x, -7, z, rng.uniform(2.0, 4.0), rng.uniform(6, 12), hue, turn, 0.68, rng)
            else:
                self.block(quads, hues, x * 0.62, -2, z * 0.62, 0.6, 12, hue, a, 0.86, rng)
        self.far = np.array(quads, np.float32), np.array(hues, np.float32)

    @staticmethod
    def spike(quads, hues, x, y, z, r, high, hue, rng, n):
        lean = rng.uniform(-1.4, 1.4), rng.uniform(-1.4, 1.4)
        ring = [(x + math.cos(i / n * math.tau) * r, z + math.sin(i / n * math.tau) * r) for i in range(n)]
        for i in range(n):
            (ax, az), (bx, bz) = ring[i], ring[(i + 1) % n]
            wide = y + high * 0.62
            up = [(x + (px - x) * 0.8 + lean[0] * 0.6, z + (pz - z) * 0.8 + lean[1] * 0.6)
                  for px, pz in ((ax, az), (bx, bz))]
            top = (x + lean[0], y + high, z + lean[1])
            quads.append([(bx, y, bz), (ax, y, az), (up[0][0], wide, up[0][1]), (up[1][0], wide, up[1][1])])
            quads.append([(up[1][0], wide, up[1][1]), (up[0][0], wide, up[0][1]), top, top])
            hues += [list(hue), [min(1, v * 1.35) for v in hue]]

    @staticmethod
    def block(quads, hues, x, y, z, r, high, hue, a, shrink, rng):
        c, s = math.cos(a), math.sin(a)
        low = [(x + (px * c - pz * s) * r, z + (px * s + pz * c) * r)
               for px, pz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        up = [(x + (px - x) * shrink, z + (pz - z) * shrink) for px, pz in low]
        floors = 3 if shrink == 1.0 else 1
        for i in range(4):
            j = (i + 1) % 4
            for f in range(floors):
                y0, y1 = y + high * f / floors, y + high * (f + 1) / floors
                quads.append([(low[j][0], y0, low[j][1]), (low[i][0], y0, low[i][1]),
                              (up[i][0], y1, up[i][1]), (up[j][0], y1, up[j][1])])
                hues.append([v * (0.8 + 0.4 * rng.random()) for v in hue])
        quads.append([(up[i][0], y + high, up[i][1]) for i in (3, 2, 1, 0)])
        hues.append([min(1, v * 1.3) for v in hue])


PLACES = [
    Place(1, ((0.05, 0.03, 0.15), (0.34, 0.20, 0.50)), ((0.36, 0.34, 0.56), (0.24, 0.23, 0.42)), (0.45, 0.70, 0.95),
          ((0.45, 0.35, 0.85), (0.30, 0.60, 0.90), (0.70, 0.40, 0.80)), "shards"),
    Place(2, ((0.10, 0.14, 0.34), (0.86, 0.46, 0.36)), ((0.46, 0.44, 0.44), (0.34, 0.36, 0.38)), (0.85, 0.55, 0.30),
          ((0.24, 0.26, 0.42), (0.38, 0.28, 0.40), (0.20, 0.30, 0.44)), "towers"),
    Place(3, ((0.22, 0.44, 0.66), (0.78, 0.66, 0.50)), ((0.72, 0.52, 0.34), (0.60, 0.40, 0.26)), (0.70, 0.36, 0.22),
          ((0.76, 0.42, 0.26), (0.66, 0.34, 0.24), (0.82, 0.54, 0.34)), "mesas"),
    Place(4, ((0.02, 0.07, 0.08), (0.10, 0.30, 0.28)), ((0.24, 0.42, 0.38), (0.16, 0.30, 0.29)), (0.70, 0.80, 0.50),
          ((0.34, 0.50, 0.44), (0.28, 0.44, 0.42)), "pillars")]


class Shard(bout.Bout):
    """One go."""
    WHO = WHO
    DEEP, RING = True, 4.8
    END = "THE LIGHT GOES OUT"
    turn, near, eye = 0.0, 3.5, None

    def happened(self, what, f):
        if self.board.state != "play" or f is not self.me:
            return
        if what == "match":
            CUPS.unlock("match")
        elif what == "champion":
            CUPS.unlock("all")
        elif what == "ko" and self.said.startswith("OUT OF"):
            CUPS.unlock("edge")
        elif what == "hit" and self.combo[0] >= 6:
            CUPS.unlock("combo")

    def scene(self):
        b, a, c = self.board, self.me, self.foe
        to = math.atan2(c.z - a.z, c.x - a.x)
        if self.mode == "ready" and self.t < 1.2 and self.round == 1:
            swing = (1.2 - self.t) * 1.5                 # (it comes round to them)
        else:
            swing = 0.0
        self.turn += ((to - self.turn + math.pi) % math.tau - math.pi) * 0.10
        if self.mode == "over":
            swing = 0.35 * min(1.0, self.t)
        d = math.hypot(c.x - a.x, c.z - a.z)
        self.near += (max(3.1, min(5.6 if min(a.y, c.y) >= 0 else 3.8, 2.2 + d * 0.95)) - self.near) * 0.08
        t = self.turn + swing
        mx, mz = (a.x + c.x) / 2, (a.z + c.z) / 2
        for f in (a, c):
            if f.y < 0 and d > 1.6:                      # (whoever's still up there is who it's about)
                o, k = c if f is a else a, 0.8 / d
                mx, mz = o.x + (f.x - o.x) * k, o.z + (f.z - o.z) * k
        shake = self.rng.uniform(-0.03, 0.03) if self.shake else 0.0
        high = 0.95 + 0.30 * max(a.y, c.y)
        at = mx + math.sin(t) * self.near, 1.45 + shake, mz - math.cos(t) * self.near
        self.eye = Eye(at, (mx, high + shake, mz))
        gone = [f for f in (a, c) if self.behind(f)]
        ground(b, PLACES[self.stage % len(PLACES)], self.eye, lambda: self.people(gone))

    def behind(self, f):
        """Whether they've gone over the far edge, so that the floor's in front of them."""
        return f.y < 0 and f.x * self.eye.at[0] + f.z * self.eye.at[2] < 0

    def bodies(self):
        self.people([f for f in (self.me, self.foe) if not self.behind(f)], self.shots)
        b, eye = self.board, self.eye
        for s in self.shots:
            x, y, k = eye.spot(s["x"], s["y"] + 0.1, s["z"])
            b.glow(x, y, 0.42 * k, s["by"].who.hue, 0.55)
        for x, y, z, t, hue in self.stars:
            u, v, k = eye.spot(x, y, z)
            t /= 0.28
            b.glow(u, v, (0.45 * (1 - t) + 0.05) * k, hue, 0.9)
            for i in range(7):                           # (shards of it)
                a = i / 7 * math.tau + 0.4
                r0, r1 = 0.40 * t * k, (0.16 + 0.42 * t) * k
                c, s = math.cos(a), math.sin(a)
                b._quad(((u + c * r0, v + s * r0), (u + c * (r0 + r1) / 2 - s * 2.4, v + s * (r0 + r1) / 2 + c * 2.4),
                         (u + c * r1, v + s * r1), (u + c * (r0 + r1) / 2 + s * 2.4, v + s * (r0 + r1) / 2 - c * 2.4)),
                        b._white * 2, (*hue, 1 - t))

    def people(self, who, shots=()):
        b, eye = self.board, self.eye
        place = PLACES[self.stage % len(PLACES)]
        quads, hues = [], []
        for f in who:
            for r, k in ((0.40, 0.25), (0.28, 0.30)) if f.y >= 0 else ():        # (their shadow)
                r *= 1 - 0.3 * min(1, f.y)
                q = np.array([[(f.x + math.cos(i * math.pi / 4) * r, 0.0, f.z + math.sin(i * math.pi / 4) * r)
                               for i in (j, j + 1, j + 2, j + 3)] for j in (0, 3, 6)], np.float32)
                p, _, ahead = eye.sees(np.array([[q[0][0], q[0][1], q[0][2], q[0][3]],
                                                 [q[0][3], q[1][1], q[1][2], q[0][0]],
                                                 [q[1][2], q[1][3], q[2][1], q[0][0]]], np.float32))
                b.facets(p[ahead], np.tile(np.array((0.0, 0.0, 0.04, k), np.float32), (int(ahead.sum()), 1)))
            if f.safe and f.doing == "stand" and int(b.clock * 16) % 2:
                continue
            frame, clip = f.frame, f.clip
            n = len(MADE[f.who.name][1][clip][0])
            if f.doing in ("move", "air", "down", "rise", "hurt"):
                frame = min(n - 1, frame)
            hue = MADE[f.who.name][0]
            if self.me.who is self.foe.who and f is self.foe:
                hue = hue[:, ::-1]
            if f.flash:
                hue = hue * 0.3 + 0.7
            elif f.doing == "block":
                hue = hue * 0.7 + np.array((0.0, 0.10, 0.28), np.float32)
            ax, az = f.ax, f.az
            if f.doing in ("hurt", "air", "down", "rise", "block"):
                o = self.foe if f is self.me else self.me
                d = max(0.01, math.hypot(o.x - f.x, o.z - f.z))
                ax, az = (o.x - f.x) / d, (o.z - f.z) / d
            if f.doing == "move" and f.move.kind == "whirl" and f.move.start < f.t < f.move.start + f.move.live:
                a = (f.t - f.move.start) / f.move.live * math.tau * 3
                ax, az = ax * math.cos(a) - az * math.sin(a), ax * math.sin(a) + az * math.cos(a)
                frame = 4
            q = turned(posed(f.who.name, clip, frame), ax, az, (f.x, f.y, f.z))
            if f.doing == "move" and f.move.kind and f.t > f.move.start - 0.1:         # (their own light)
                hue = hue * 0.75 + np.asarray(f.who.hue, np.float32) * (0.25 + 0.15 * math.sin(b.clock * 40))
            quads.append(q)
            hues.append(hue)
        for s in shots:
            q, hue = flying(s)
            quads.append(q)
            hues.append(hue)
        if quads:
            drawn(b, eye, np.concatenate(quads), np.concatenate(hues), place.sky[1])

    def portrait(self, who, x, y, chosen):
        eye = Eye((0.0, 1.0, -4.2), (0.0, 0.93, 0.0), 235.0, (x, y - 52))
        a = self.board.clock * 1.6 if chosen else 0.5
        clip = "cheer" if chosen and self.t > 25 else "guard"
        q = turned(posed(who.name, clip, self.board.clock * 8), math.sin(a), -math.cos(a))
        drawn(self.board, eye, q, MADE[who.name][0] * (1.15 if chosen else 0.55))


def flying(s):
    """What somebody's sent: a star, a cog, or shards that come up out of the floor."""
    t, hue = s["t"], s["by"].who.hue
    if s["move"].shot == "shards":
        quads, hues = [], []
        rng = random.Random(3)
        v = math.hypot(s["vx"], s["vz"])
        for i in range(4):
            k = max(0.05, math.sin(max(0.0, min(math.pi, t * 11 - i * 0.8 + 0.6))))
            Place.spike(quads, hues, s["x"] - s["vx"] / v * i * 0.24, -0.1, s["z"] - s["vz"] / v * i * 0.24, 0.11,
                        0.9 * k, hue, rng, 4)
        return np.array(quads, np.float32), np.array(hues, np.float32)
    n = 6 if s["move"].shot == "star" else 8
    quads = []
    for i in range(n):
        a, c, m = (i / n * math.tau + t * 9, (i + 1) / n * math.tau + t * 9, (i + 0.5) / n * math.tau + t * 9)
        r, inner = 0.27, 0.12 if s["move"].shot == "star" else 0.21
        p = (math.cos(a) * inner, math.sin(a) * inner), (math.cos(m) * r, math.sin(m) * r), \
            (math.cos(c) * inner, math.sin(c) * inner)
        for z in (-0.09, 0.09):
            q = [(0.0, 0.0, z)] + [(u, v, 0.0) for u, v in p]
            quads.append(q if z > 0 else [q[0], q[3], q[2], q[1]])
    v = math.hypot(s["vx"], s["vz"])
    q = turned(np.array(quads, np.float32), s["vz"] / v, -s["vx"] / v, (s["x"], s["y"], s["z"]))
    k = 0.8 + 0.3 * (np.arange(len(q)) % 4 < 2)
    return q, np.asarray(hue, np.float32)[None] * k[:, None]


def ground(b, place, eye, fallen=None):
    """The sky, what's far off, and the floor."""
    top, low = place.sky
    line = eye.mid[1] + (eye.at[1] - 1.0) / 3.5 * 20 - 18
    for i in range(14):
        k = i / 13
        b.rect(0, i * 12, W, 13, tuple(p + (q - p) * min(1.0, k * 158 / max(60, line)) for p, q in zip(top, low)))
    b.rect(0, 156, W, H, low)
    drawn(b, eye, *place.far, low, (8.0, 25.0))
    if fallen:
        fallen()
    drawn(b, eye, *place.edge, low)
    drawn(b, eye, *place.floor, low, both=True, lit=False)


def title(b):
    if not MADE:
        return
    t = b.clock
    place = PLACES[int(t / 6) % len(PLACES)]
    eye = Eye((math.sin(t * 0.4) * 3.6, 1.2, -math.cos(t * 0.4) * 3.6), (0.0, 0.95, 0.0))
    ground(b, place, eye)
    a, c = WHO[int(t / 3) % len(WHO)], WHO[(int(t / 3) + 3) % len(WHO)]
    u = t % 1.5
    blow, back = u > 0.8, u > 1.02
    q = [turned(posed(a.name, "high_kick" if blow else "guard", min(8, (u - 0.8) * 18) if blow else t * 8), 1.0, 0.0,
                (-0.5, 0.0, 0.0)),
         turned(posed(c.name, "hit" if back else "guard", min(5, (u - 1.02) * 14) if back else t * 8), -1.0, 0.0,
                (0.5, 0.0, 0.0))]
    drawn(b, eye, np.concatenate(q), np.concatenate((MADE[a.name][0], MADE[c.name][0])), place.sky[1])


board = arcade.Board("Shardlight", Shard, buttons={"a": "Punch", "b": "Kick", "x": "Special"}, art=title,
                     name="shardlight", prepare=prepare,
                     best=[(60000, "AUR"), (42000, "SAB"), (26000, "QUI"), (14000, "OSK"), (6000, "PEL")],
                     about="Three hundred facets each. Count them.")
board.sounds({
    **bout.sounds(),
    "music0": arcade.tune(
        ("e2 e2 e3 e2 e2 d3 e2 e2 c2 c2 c3 c2 d2 d2 d3 d2 e2 e2 e3 e2 e2 g3 e2 e2 a2 a2 a3 a2 b2 b2 b3 b2",
         "saw", 0.22),
        ("b4 _ _ g4 _ e4 _ _ c5 _ _ g4 a4 _ _ _ b4 _ _ e5 _ d5 _ b4 c5 _ e5 _ d#5 _ _ _", "square", 0.09),
        ("x - x - x x x - x - x - x x x - x - x - x x x - x - x x x x x x", "square", 0.08), pace=0.105),
    "music1": arcade.tune(
        ("c2 c3 c2 c2 d#3 c2 c2 f3 g#2 g#2 g#3 g#2 a#2 a#2 a#3 a#2 "
         "c2 c3 c2 c2 g3 c2 c2 d#3 f2 f2 f3 f2 g2 g2 g3 g2",
         "saw", 0.22),
        ("g4 _ d#4 g4 c5 _ _ _ c5 _ a#4 g#4 a#4 _ f4 _ g4 _ d#4 g4 d#5 _ d5 c5 c5 _ g#4 _ b4 _ _ _", "square", 0.09),
        ("x - - x x - - x x - - x x x - x x - - x x - - x x x - x x x x x", "square", 0.08), pace=0.10)})
board.play_forever()
