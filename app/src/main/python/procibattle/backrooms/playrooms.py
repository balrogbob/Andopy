"""The playrooms: they have no number either. Halls drowned in coloured balls, slides that come out of nowhere and go
back into it; somewhere there's one with a light in it."""
import math

import numpy as np

from .levels import Level
from .surfaces import COMMON
from .world import N, OPEN

DECK, EDGE, PIT, BALLS = 0.0, -0.34, -0.68, -0.05
DEEP, SLOPE, RIM = -2.38, 0.34, 4       # off the paths: how deep, a cell's step down, how wide it's shallow round that
HEAD = 2.2                              # how high over a deck the slides keep: nobody walks into one, or jumps into it
ROSE = (0.80, 0.36, 0.36)
FADED = ((0.62, 0.78, 0.66), (0.74, 0.80, 0.68), (0.80, 0.62, 0.56), (0.66, 0.76, 0.78))
BOLD = ((0.10, 0.36, 0.13), (0.78, 0.09, 0.09), (0.90, 0.62, 0.07), (0.36, 0.05, 0.11), (0.10, 0.16, 0.46),
        (0.30, 0.10, 0.42))
SKYLIGHT = (0.72, 1.0, 0.86)


class Playrooms(Level):
    name, number, title = "playrooms", None, "The playrooms"
    about = "Halls full of coloured balls, under slides that nobody comes down. One slide has a light in it."
    first = "A thousand small hollow sounds, and then none. There's a slide here somewhere that's lit from inside."
    looks = COMMON + ["playwall", "slide", "playmat", "concrete"]
    height, ground, tall, deep, slices = 4.6, EDGE, 7.4, PIT, 5
    bands = [(0.0, None, "playwall", 0.0)]
    floor_look, ceiling_look = "playmat", "concrete"
    lamp = (5.0, 4.6, 3.9)
    ambient = (0.055, 0.060, 0.060)
    fog, fog_far = (0.17, 0.235, 0.205), 48.0
    exposure = 1.15
    balls, mire, over = BALLS, 0.75, BALLS - 1.62
    step, hum, hum_volume = "footstep_carpet", "hum_office", 0.20
    lurker = None
    exits = "slide"
    exit_words = "The door gives on somewhere duller."
    lockers = False

    def edge(self, e, rng):
        e.top[:] = 4.2
        a = int(rng.integers(3, 12))
        e.open[a:a + int(rng.integers(9, 18))] = True
        if rng.random() < 0.4:
            e.open[4:28] = True
            e.open[15:17] = False

    # -- how it lies --------------------------------------------------------------------------------------------------
    def lay(self, p, rng):
        great = p.data["great"] = bool(rng.random() < 0.5)
        p.data["paint"] = [tuple(c) for c in rng.permutation(FADED if great else BOLD)[:4]]
        p.data.update(slides=[], posts=[], rims=[], loose=[])
        p.floor[2:30, 2:30] = PIT
        if great:
            p.top[2:30, 2:30] = 6.4
            for _ in range(int(rng.integers(2, 5))):     # low padded walls to climb over, and ledges
                x, z, long = int(rng.integers(3, 20)), int(rng.integers(4, 27)), int(rng.integers(5, 12))
                part = np.s_[x:min(29, x + long), z:z + 2] if rng.random() < 0.5 else np.s_[z:z + 2,
                                                                                            x:min(29, x + long)]
                p.floor[part] = DECK
            for side in rng.permutation(4)[:int(rng.integers(1, 3))]:
                part = (np.s_[2:5, 2:30], np.s_[27:30, 2:30], np.s_[2:30, 2:5], np.s_[2:30, 27:30])[int(side)]
                p.floor[part] = DECK
        else:
            p.top[:] = 4.6
            for x in (8, 22):
                for z in (8, 22):
                    if rng.random() < 0.85:
                        p.fill(x, z, x + 1, z + 1)
                        p.data["posts"].append((x, z, tuple(BOLD[int(rng.integers(len(BOLD)))] if rng.random() < 0.6
                                                            else (0.62, 0.74, 0.76))))
            x, z = (int(q) for q in rng.integers(3, 17, 2))
            wide, deep = (int(q) for q in rng.integers(6, 12, 2))
            p.floor[x:x + wide, z:z + deep] = DECK
            p.data["slab"] = (x, z, wide, deep)
            if rng.random() < 0.6:                       # and a wall across part of it
                at, a = int(rng.integers(12, 20)), int(rng.integers(0, 10))
                if rng.random() < 0.5:
                    p.fill(at, a, at + 1, a + 14)
                else:
                    p.fill(a, at, a + 14, at + 1)
        # a step on the way up out of the balls, wherever there's a deck
        dry = p.floor >= DECK - 1e-6
        near = np.zeros_like(dry)
        near[1:] |= dry[:-1]
        near[:-1] |= dry[1:]
        near[:, 1:] |= dry[:, :-1]
        near[:, :-1] |= dry[:, 1:]
        p.floor[near & ~dry] = EDGE
        # out in the middle of the balls there's less and less of a floor: never by a deck, a wall or another chunk, so
        # that one can always wade round it
        far, deep = np.zeros((N, N), int), (p.floor <= PIT + 1e-6) & (p.what == OPEN)
        while deep.any():
            far += deep
            wide = np.pad(deep, 1)
            deep = np.all([wide[1 + a:N + 1 + a, 1 + b:N + 1 + b] for a in (-1, 0, 1) for b in (-1, 0, 1)], axis=0)
        p.floor[:] = np.where(far > RIM, np.maximum(DEEP, PIT - SLOPE * (far - RIM)), p.floor)

    def fits(self, p, x, z, dx, dz):
        return p.floor[x, z] > EDGE - 0.01 and p.what[x - dx, z - dz] == OPEN if 0 <= x - dx < N and 0 <= z - dz < N \
            else False

    def furnish(self, p, rng):
        c, d = p.world.cell, p.data
        if p.special is None and rng.random() < (0.55 if max(abs(p.cx), abs(p.cz)) < 2 else 0.16):
            walls = [w for w in p.walls(1) if self.fits(p, *w)]          # a way back to where one came from
            if walls:
                self.fixture(p, rng, "door", *(int(q) for q in walls[int(rng.integers(len(walls)))]))
        mid = N * c / 2
        if d["great"]:
            for x in (0.27, 0.73):
                for z in (0.2, 0.5, 0.8):
                    p.lamp(N * c * x, 5.9, N * c * z, tuple(8.5 * q for q in SKYLIGHT), 13.0)
            for k in range(int(rng.integers(2, 4))):
                d["slides"].append(self._way(p, rng, 6.2, k))
        else:
            for _ in range(2):
                x, z = (float(q) for q in rng.uniform(4, 28, 2))
                p.lamp(x * c, 4.1, z * c, self.lamp, 9.5, float(rng.random() < 0.3))
                d.setdefault("lights", []).append((x * c, z * c, p.lamps[-1][-1]))
            for k in range(int(rng.integers(1, 4))):
                d["slides"].append(self._way(p, rng, 4.0, k + 3))
            x, z, wide, deep = d["slab"]
            for _ in range(int(rng.integers(14, 34))):
                d["loose"].append((float(rng.uniform(x + 0.3, x + wide - 0.3) * c),
                                   float(rng.uniform(z + 0.3, z + deep - 0.3) * c), int(rng.integers(5))))
        d["mid"] = mid
        super().furnish(p, rng)
        for s in p.spots:                                # what lies about lies on the balls, not under them
            if s["kind"] in ("battery", "drink", "note", "loose", "anchor"):
                s["y"] = max(s["y"], BALLS - 0.02)

    @staticmethod
    def _way(p, rng, top, k):
        """Where one of the slides runs that go nowhere: points, how wide it is, its colour."""
        c = p.world.cell
        a = float(rng.uniform(0, 2 * math.pi))
        at = rng.uniform(8, 24, 2) * c
        r, turns = float(rng.uniform(1.5, 2.6)), float(rng.uniform(0.6, 1.7))
        low = float(rng.uniform(2.9, 3.7)) if top > 5 else 2.95
        pts = [np.array((at[0] + r * math.cos(a + 0.01) + 0.2, top + 1.6, at[1] + r * math.sin(a)))]
        n = max(5, int(turns * 9))
        for i in range(n + 1):
            b = a + turns * 2 * math.pi * i / n
            pts.append(np.array((at[0] + r * math.cos(b), top - (top - low) * i / n, at[1] + r * math.sin(b))))
        b = a + turns * 2 * math.pi
        way = np.array((-math.sin(b), -0.16, math.cos(b)))
        far = float(rng.uniform(1.5, 4.0))
        for i in range(1, 4):
            pts.append(pts[n + 1] + way * far * i / 3)
        lo, hi = 2.0 * c, (N - 2.0) * c
        pts = [np.array((min(hi, max(lo, q[0])), q[1], min(hi, max(lo, q[2])))) for q in pts]
        faded = p.data["great"]
        wide = 0.52 if faded else 0.42
        for q in pts:                                    # (its collars stand out a little, and it's curved)
            q[1] = max(q[1], HEAD + wide + 0.10)
        tint = [(0.60, 0.74, 0.66), (0.80, 0.46, 0.44), (0.72, 0.74, 0.62)][k % 3] if faded else \
            [(0.10, 0.34, 0.15), (0.34, 0.05, 0.08), (0.62, 0.42, 0.06), (0.16, 0.12, 0.42)][int(rng.integers(4))]
        return pts, wide, tint

    def floors(self, p):
        return np.where(p.floor >= DECK - 1e-6, 1, 2), {
            1: ("playmat", (0.86, 0.42, 0.42)) if p.data["great"] else ("concrete", (0.82, 0.90, 0.84)),
            2: ("playmat", (0.3, 0.3, 0.3))}

    def ceilings(self, p):
        marks = np.ones((N, N), int)
        if p.data["great"]:
            marks[5:27, 2:30] = np.where(p.top[5:27, 2:30] > 5, 0, 1)
        return marks, {1: ("concrete", (0.62, 0.70, 0.64) if p.data["great"] else (0.16, 0.15, 0.17))}

    def surface(self, p):
        return p.floor < BALLS, BALLS, (0.0 if p.data["great"] else 1.0, 0.0, 0.0)

    # -- how it looks -------------------------------------------------------------------------------------------------
    def wall(self, p, s, run):
        side = (0 if run["nx"] > 0 else 1 if run["nx"] < 0 else 2 if run["nz"] > 0 else 3)
        paint = p.data["paint"]
        if run["sort"] == "riser":
            self.band(s, run, 0.0, None, "playmat", 0.0, ROSE if p.data["great"] else (0.5, 0.5, 0.5))
        elif p.data["great"]:
            self.band(s, run, 0.0, 1.5, "playwall", 0.0, ROSE)
            self.band(s, run, 1.5, None, "playwall", 0.0, paint[side])
            self.band(s, run, 1.44, 1.56, "playmat", 0.05, ROSE)
        else:
            self.band(s, run, 0.0, 2.3, "playwall", 0.0, tuple(0.62 * q + 0.05 for q in paint[(side + 1) % 4]))
            self.band(s, run, 2.3, None, "playwall", 0.0, paint[side])
            self.band(s, run, 2.26, 2.36, "playmat", 0.03, (0.62, 0.60, 0.60))

    def dress(self, p, s, soft):
        super().dress(p, s, soft)
        c, d = p.world.cell, p.data
        if d["great"]:
            self._skylight(p, s, soft)
        for x, z, tint in d["posts"]:
            y0, y1 = float(PIT), 4.6
            s.box(((x + 0.5) * c, (y0 + y1) / 2, (z + 0.5) * c), (c + 0.04, y1 - y0, c + 0.04), "playwall", tint,
                  faces="lrbf")
        for x, z, wink in d.get("lights", ()):
            s.sort = float(wink)
            s.box((x, 4.56, z), (0.32, 0.07, 1.1), "lamp", (1.0, 0.94, 0.82), 2.6, faces="lrdbf")
            s.sort = 0.0
            soft.halo((x, 4.35, z), 1.2, (1.0, 0.9, 0.75), 0.16, 3.0 if wink else 2.0)
        for pts, r, tint in d["slides"]:
            sweep(s, pts, r, tint)
            end = pts[-1]
            if d["great"]:                               # what holds it up
                for q in pts[3:-1:4]:
                    top = q[1] - r
                    s.tube((q[0], PIT, q[2]), (q[0], top, q[2]), 0.06, "metal", 7, (0.50, 0.42, 0.36))
            else:
                s.tube((end[0], end[1], end[2]), (end[0], 4.6, end[2]), 0.02, "metal", 5, (0.3, 0.3, 0.3))
        for x, z, k in d["loose"]:
            s.ball((x, 0.075, z), 0.075, "plain", ((0.05, 0.09, 0.55), (0.28, 0.05, 0.42), (0.62, 0.04, 0.05),
                                                   (0.70, 0.50, 0.04), (0.05, 0.36, 0.10))[k], rows=6, sides=9)

    @staticmethod
    def _skylight(p, s, soft):
        """A vault of milky glass over the middle of it."""
        c = p.world.cell
        x0, x1, z0, z1, y = 5 * c, 27 * c, 2 * c, 30 * c, 6.4
        n, bays = 8, 7
        at = [(x0 + (x1 - x0) * k / n, y + 1.0 * math.sin(math.pi * k / n)) for k in range(n + 1)]
        for k in range(n):
            (ax, ay), (bx, by) = at[k], at[k + 1]
            light = 0.95 + 0.25 * math.sin(math.pi * (k + 0.5) / n)
            s.quad((ax, ay, z0), (bx - ax, by - ay, 0), (0, 0, z1 - z0), "slide", SKYLIGHT, light)
            s.tube((ax, ay - 0.03, z0), (ax, ay - 0.03, z1), 0.035, "metal", 5, (0.42, 0.47, 0.43))
        for i in range(bays + 1):
            z = z0 + (z1 - z0) * i / bays
            for (ax, ay), (bx, by) in zip(at, at[1:]):
                s.tube((ax, ay - 0.06, z), (bx, by - 0.06, z), 0.055, "metal", 5, (0.42, 0.47, 0.43))
        for z in (z0, z1):                               # its two ends
            pts = [((x0 + x1) / 2, y, z)] + [(a, b, z) for a, b in at]
            s.add(pts, (0, 0, 1), [(q[0] / 3, q[1] / 3) for q in pts], "playwall",
                  [(0, k + 1, k + 2) for k in range(n)], (0.62, 0.72, 0.65))
        for x in (0.32, 0.68):
            for z in (0.2, 0.5, 0.8):
                soft.halo((x0 + (x1 - x0) * x, 5.6, z0 + (z1 - z0) * z), 4.2, (0.70, 1.0, 0.85), 0.13)


def sweep(s, points, r, tint, sides=14, glow=0.0, collars=3):
    """A slide: a wide tube along points, with a collar where its lengths are bolted together."""
    p = [np.asarray(q, float) for q in points]
    ps = []
    for i in range(len(p) - 1):                          # smooth between the points
        a, b, c, d = p[max(0, i - 1)], p[i], p[i + 1], p[min(len(p) - 1, i + 2)]
        for t in (0.0, 0.5):
            ps.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                             + (3 * b - 3 * c + d - a) * t ** 3))
    ps = np.array([*ps, p[-1]])
    way = np.gradient(ps, axis=0)
    way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)
    u = np.cross(way[0], (0.0, 1.0, 0.0) if abs(way[0][1]) < 0.9 else (1.0, 0.0, 0.0))
    a = np.linspace(0, 2 * math.pi, sides + 1)
    pos, nor, uv, far = [], [], [], 0.0
    frames = []
    for i, (q, w) in enumerate(zip(ps, way)):
        u = u - w * (u @ w)
        u /= max(1e-9, np.linalg.norm(u))
        v = np.cross(w, u)
        ring = np.cos(a)[:, None] * u + np.sin(a)[:, None] * v
        far += float(np.linalg.norm(q - ps[i - 1])) if i else 0.0
        pos.append(q + ring * r)
        nor.append(ring)
        uv.append(np.stack([np.full(sides + 1, far / 2.4), a / (2 * math.pi) * 2], 1))
        frames.append((q, w, ring))
    n = len(ps)
    i = (np.arange(n - 1)[:, None] * (sides + 1) + np.arange(sides)).ravel()
    idx = np.concatenate([np.stack([i, i + 1, i + sides + 2], 1), np.stack([i, i + sides + 2, i + sides + 1], 1)])
    s.add(np.concatenate(pos), np.concatenate(nor), np.concatenate(uv), "slide", idx, tint, glow)
    dark = tuple(0.62 * q for q in tint)
    for k in [*range(0, n - 1, collars * 2), n - 1]:
        q, w, ring = frames[k]
        rows = np.concatenate([q + ring * r - w * 0.05, q + ring * (r + 0.05) - w * 0.05,
                               q + ring * (r + 0.05) + w * 0.05, q + ring * r + w * 0.05])
        m = sides + 1
        for j, nn in ((0, -w), (1, None), (2, w)):
            normal = ring if nn is None else np.broadcast_to(nn, ring.shape)
            s.add(rows[j * m:(j + 2) * m], np.concatenate([normal, normal]),
                  np.tile(np.stack([a / 3, a * 0], 1), (2, 1)), "slide",
                  np.concatenate([[(b, b + 1, b + m + 1), (b, b + m + 1, b + m)] for b in range(sides)]), dark, glow)
    return s


LEVELS = [Playrooms]
__all__ = ["LEVELS", "Playrooms", "sweep"]
