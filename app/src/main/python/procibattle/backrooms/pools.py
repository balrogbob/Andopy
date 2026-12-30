"""The poolrooms: they have no number. Halls of small pale tiles, warm still water from the ankles to over your head,
doorways within doorways, and nobody there but, now and then, something that floats."""
import math

import numpy as np

from . import things
from .levels import Level
from .shape import SKY, place
from .surfaces import COMMON, SIZE
from .world import N, OPEN, WALL

WATER, DECK = -0.15, 0.0
SHALLOW, WADE, DEEP = -0.30, -0.95, -3.0        # its floors: over the ankles, to the waist, and over your head
SUN = (1.0, 0.94, 0.80)
TEAL = (0.10, 0.80, 0.70)
KINDS = {"hall": 0.27, "columns": 0.22, "doors": 0.23, "well": 0.13, "court": 0.15}


class Pools(Level):
    name, number, title = "pools", None, "The poolrooms"
    about = "Tiles, still water and doorways within doorways. Calm, for the most part. A door leads back."
    first = "Warm air. Water laps at tiles, somewhere, everywhere. Nobody's here. Nobody's swum here for a long time."
    looks = COMMON + ["pool_floor", "pool_edge", "beach_ball"]
    height, tall, deep, slices = 3.2, 5.8, DEEP, 7
    ground = SHALLOW
    bands = [(0.0, None, "pool_tile", 0.0)]
    floor_look, ceiling_look = "pool_floor", "pool_tile"
    lamp = (3.4, 3.1, 2.35)
    ambient = (0.115, 0.150, 0.135)
    fog, fog_far = (0.40, 0.56, 0.50), 60.0
    exposure = 1.15
    shine = 0.22
    water = WATER
    absorb, murk = (0.40, 0.035, 0.050), (0.03, 0.62, 0.58)     # what a metre of it swallows, and its own colour
    step, hum, hum_volume = "footstep_tile", "hum_pools", 0.34
    lurker = "bather"
    exits = "door"
    exit_words = "Behind the door there's a dry corridor, and the smell of it goes slowly."
    lockers = False

    def edge(self, e, rng):
        if rng.random() < 0.32:                          # a row of pillars in the water
            e.open[1:] = True
            e.top[:] = 3.0
            for at in (4, 12, 20, 28):
                e.open[at:at + 2] = False
        else:                                            # square openings
            e.top[:] = float(rng.choice([2.1, 2.4, 2.4, 2.8]))
            for at in rng.choice([3, 10, 17, 24], int(rng.integers(1, 4)), replace=False):
                wide = int(rng.integers(2, 5))
                e.open[at + 1:at + 1 + wide] = True

    # -- how it lies --------------------------------------------------------------------------------------------------
    def lay(self, p, rng):
        kind = p.data["kind"] = str(rng.choice(list(KINDS), p=list(KINDS.values())))
        p.data.update(round=[], steps=[], rails=[], sun=[], panels=[], teal=[], toys=[], dim=[], rows=False)
        getattr(self, "_" + kind)(p, rng)

    @staticmethod
    def _around(p, rng, gaps, top):
        """A wall round what's in the middle of a chunk, with a way through water outside it, and openings in it."""
        p.top[:] = 2.6
        p.top[3:29, 3:29] = top
        p.fill(2, 2, 30, 3)
        p.fill(2, 29, 30, 30)
        p.fill(2, 2, 3, 30)
        p.fill(29, 2, 30, 30)
        for side in range(4):
            for at in rng.choice([5, 11, 17, 23], int(rng.integers(1, gaps + 1)), replace=False):
                wide, line = int(rng.integers(2, 5)), (2, 29)[side % 2]
                part = np.s_[line, at:at + wide] if side < 2 else np.s_[at:at + wide, line]
                p.what[part], p.top[part] = OPEN, 2.4

    @staticmethod
    def _stairs(p, side, a, b, near, floor, to):
        """Broad steps down into the water, from a row of cells on, all along one side of a pool."""
        k, y = near, DECK
        while y > to + 0.05:
            y = max(to, y - 0.24)
            cells = {0: np.s_[k, a:b], 1: np.s_[N - 1 - k, a:b], 2: np.s_[a:b, k], 3: np.s_[a:b, N - 1 - k]}[side]
            p.floor[cells] = y
            k += 1
        return k

    def _hall(self, p, rng):
        """One great pool, a deck about it, lamps over it."""
        self._around(p, rng, 2, 4.4)
        p.floor[3:29, 3:29] = DECK
        x0, z0, x1, z1 = 7, 7, 25, 25
        p.floor[x0:x1, z0:z1] = DEEP if rng.random() < 0.7 else WADE - 0.35
        side = int(rng.integers(4))
        self._stairs(p, side, 7, 25, 7, DECK, -1.45)
        p.data["pool"] = (x0, z0, x1, z1)
        if rng.random() < 0.6:                           # a little house of tiles, standing in it
            x, z = (int(q) for q in rng.integers(11, 17, 2))
            p.fill(x, z, x + 5, z + 5)
            p.fill(x + 1, z + 1, x + 4, z + 4, OPEN)
            p.floor[x:x + 5, z:z + 5], p.top[x:x + 5, z:z + 5] = SHALLOW, 2.3
            for i, j in ((x, z + 2), (x + 4, z + 2), (x + 2, z), (x + 2, z + 4))[:int(rng.integers(2, 5))]:
                p.what[i, j] = OPEN
        for x in range(10, 22, 3):
            for z in range(9, 23, 4):
                if (p.what[x - 1:x + 3, z - 1:z + 4] == OPEN).all():
                    p.data["panels"].append((x, z, 2, 3))
        for k, (x, z, dx, dz) in enumerate(((7, 12, -1, 0), (24, 20, 1, 0), (20, 7, 0, -1), (12, 24, 0, 1))):
            if k // 2 != side // 2 and rng.random() < 0.7:
                p.data.setdefault("ladders", []).append((x, z, dx, dz))
        for kind in rng.permutation(["ball", "radio", "bags", "ring"])[:int(rng.integers(1, 4))]:
            x, z = [(4, 4), (4, 26), (26, 4), (26, 26)][int(rng.integers(4))]
            if not any(t[1:3] == (x, z) for t in p.data["toys"]):
                p.data["toys"].append((str(kind), x, z, float(rng.uniform(0, 6.3))))

    def _columns(self, p, rng):
        """Fat round pillars, a sunken way between them, and dark places to either side of it."""
        p.top[:] = 3.0
        p.floor[2:30, 2:30] = WADE
        for _ in range(int(rng.integers(2, 5))):
            x, z = (int(q) for q in rng.integers(4, 20, 2))
            p.floor[x:x + int(rng.integers(5, 10)), z:z + int(rng.integers(5, 10))] = -1.9
        at = int(rng.integers(12, 17))
        p.floor[at:at + 4, 1:31] = SHALLOW
        at = int(rng.integers(12, 17))
        p.floor[1:31, at:at + 3] = SHALLOW
        for x in (6, 14, 22):
            for z in (6, 14, 22):
                if rng.random() < 0.8 and p.floor[x, z] != SHALLOW and p.floor[x + 2, z + 2] != SHALLOW:
                    p.data["round"].append((x, z, 3, 0.86))
        for x, z in ((9, 9), (19, 9), (9, 19), (19, 19)):
            if rng.random() < 0.55:
                p.data["panels"].append((x, z, 2, 2))
        p.data["teal"] = [(int(a), int(b)) for a, b in rng.integers(4, 27, (3, 2))]

    def _doors(self, p, rng):
        """Rooms behind rooms, their openings all in a line."""
        lines = [1, 9, 17, 25]
        for a, x in enumerate(lines):
            for b, z in enumerate(lines):
                x1, z1 = (lines + [32])[a + 1], (lines + [32])[b + 1]
                p.floor[x:x1, z:z1] = float(rng.choice([SHALLOW, WADE, WADE + 0.32, DECK, -1.7],
                                                       p=[0.34, 0.26, 0.2, 0.12, 0.08]))
                p.top[x:x1, z:z1] = float(rng.choice([2.7, 3.3, 4.6], p=[0.5, 0.3, 0.2]))
                if 0 < a < 3 and 0 < b < 3 and rng.random() < 0.6:
                    p.data["panels"].append((x + 3, z + 3, 2, 2))
                elif rng.random() < 0.7:                 # (daylight, from nowhere in particular)
                    p.data["dim"].append((min(30, x + 4), min(30, z + 4)))
        for x in lines[1:]:
            p.fill(x, 0, x + 1, N)
            p.fill(0, x, N, x + 1)
        for x in lines[1:]:
            for z in lines:
                wide = int(rng.choice([2, 3, 4]))
                at = z + 4 - wide // 2
                for flip in (False, True):
                    if rng.random() < 0.80:
                        part = np.s_[at:at + wide, x] if flip else np.s_[x, at:at + wide]
                        p.what[part], p.floor[part] = OPEN, SHALLOW
                        p.top[part] = 2.2

    def _well(self, p, rng):
        """High and long: a canal down the middle, rows of black openings, and stairs that go up to nothing."""
        self._around(p, rng, 2, 5.8)
        p.floor[3:29, 3:29] = DECK
        p.floor[12:20, 3:29] = DEEP
        self._stairs(p, 2, 12, 20, 3, DECK, -1.45)
        p.what[12:20, 29] = WALL                         # (where the canal goes on without you)
        p.data["rows"] = True
        p.data["rails"] = [(12, 9, 29, -1), (20, 9, 29, 1)]
        p.low[11, 9:29] = p.low[20, 9:29] = True         # (one doesn't walk through a rail)
        x, z = int(rng.choice([5, 22])), int(rng.integers(12, 20))
        p.data["round"].append((x, z, 5, 0.52))
        p.data["steps"].append((x + 2, z + 2))
        for at in range(6, 26, 7):
            p.data["panels"] += [(9, at, 2, 3), (21, at, 2, 3)]

    def _court(self, p, rng):
        """Open to a sky that isn't there: a blue one."""
        self._around(p, rng, 2, 5.8)
        p.floor[3:29, 3:29] = WADE - 0.15
        side = int(rng.integers(4))
        self._stairs(p, side, 3, 29, 6, DECK, WADE - 0.15)
        cells = {0: np.s_[3:6, 3:29], 1: np.s_[26:29, 3:29], 2: np.s_[3:29, 3:6], 3: np.s_[3:29, 26:29]}[side]
        p.floor[cells] = DECK
        p.data["round"].append((14, 14, 3, 0.86))
        p.data["sky"] = True
        p.top[8:24, 8:24] = 3.9

    def fits(self, p, x, z, dx, dz):
        return p.floor[x, z] > SHALLOW - 0.01 and p.top[x, z] - p.floor[x, z] > 2.6

    # -- what's in it -------------------------------------------------------------------------------------------------
    def furnish(self, p, rng):
        c, d = p.world.cell, p.data
        kept = d.setdefault("kept", set())
        for x, z, wide, _ in d["round"]:
            p.low[x:x + wide, z:z + wide] = p.what[x:x + wide, z:z + wide] == OPEN
        for x, z, dx, dz in d.get("ladders", ()):
            mx, mz = p.middle(x, z)
            p.spot("ladder", mx + dx * c / 2, DECK, mz + dz * c / 2, math.atan2(-dx, -dz), cell=(x, z))
            kept.update((x + dx * k, z + dz * k) for k in range(3))
        for kind, x, z, _ in d["toys"]:
            wide = 2 if kind == "ball" else 1
            p.low[x - wide + 1:x + wide, z - wide + 1:z + wide] = True
        for x, z, wide, deep in d["panels"]:
            y = float(p.top[x, z]) - 0.15
            many = 1 if wide * deep < 5 else 2
            for k in range(many):
                p.lamp((x + wide / 2) * c, y, (z + deep * (k + 0.5) / many) * c,
                       tuple(q * (1.0 if y < 4 else 1.7) / many ** 0.5 for q in self.lamp), 9.0 if y < 4 else 11.0)
            d.setdefault("shines", []).append((x * c, z * c, wide * c, deep * c, 3.0, 2.6, 1.8))
        for x, z in d["teal"]:                           # lamps under the water
            if p.what[x, z] == OPEN and not p.low[x, z]:
                a, b = p.middle(x, z)
                p.lamp(a, float(p.floor[x, z]) + 0.3, b, (0.25, 1.5, 1.25), 6.0)
        for x, z in d["dim"]:
            a, b = p.middle(x, z)
            p.lamp(a, 2.0, b, (0.95, 1.20, 1.02), 7.0)
        if d.get("sky"):
            for x, z in ((6, 6), (6, 25), (25, 6), (25, 25), (6, 16), (25, 16), (16, 6), (16, 25)):
                a, b = p.middle(x, z)
                p.lamp(a, 5.6, b, (3.8, 3.9, 4.0), 12.0)
            for x, z, w, h in ((3, 3, 26, 5), (3, 24, 26, 5), (3, 8, 5, 16), (24, 8, 5, 16)):
                d.setdefault("shines", []).append((x * c, z * c, w * c, h * c, 2.2, 3.6, 5.0))
        elif d["kind"] == "columns" or not d["panels"]:
            for x, z in ((1, 1), (1, 16), (16, 1), (30, 30)):
                if p.what[x, z] == OPEN and rng.random() < 0.6:
                    a, b = p.middle(x, z)
                    p.lamp(a, 2.0, b, (0.95, 1.35, 1.15), 9.0)
        walls = p.walls(2)
        rng.shuffle(walls)
        many = {"court": 7, "columns": 2, "doors": 5, "hall": 2, "well": 2}[d["kind"]]
        for x, z, dx, dz in walls[:many]:                # where the sun comes in, though there's no window for it
            d["sun"].append((int(x), int(z), int(dx), int(dz), float(rng.uniform(1.1, 2.4)),
                             float(rng.uniform(1.3, 2.3)),
                             float(rng.uniform(-0.6, 0.6))))
            mx, mz = p.middle(int(x), int(z))
            p.lamp(mx - dx * 0.2, 1.3, mz - dz * 0.2, (1.7, 1.55, 1.20), 7.0)
        p.data["windows"] = []
        if d["kind"] in ("hall", "court"):
            for x, z, dx, dz in walls[many:]:
                if p.floor[x, z] > SHALLOW - 1.3 and p.top[x, z] > 3.5 and all(
                        abs(x - q[0]) + abs(z - q[1]) > 2 for q in p.data["windows"]) and \
                        (not p.data["windows"] or (dx, dz) == p.data["windows"][0][2:4]):
                    p.data["windows"].append((int(x), int(z), int(dx), int(dz)))
                    if d["kind"] == "hall":
                        mx, mz = p.middle(int(x), int(z))
                        p.lamp(mx - dx * 0.2, 1.7, mz - dz * 0.2, (0.12, 1.15, 1.0), 6.5)
                if len(p.data["windows"]) > 5:
                    break
        super().furnish(p, rng)
        for s in p.spots:                                # what was left here floats
            if s["kind"] in ("battery", "drink", "note", "loose", "anchor"):
                s["y"] = max(s["y"], WATER - 0.01)

    def floors(self, p):
        return np.where(p.floor < WATER, 1, 2), {1: ("pool_floor", (0.92, 1.0, 0.98)), 2: ("pool_floor", (1, 1, 1))}

    def ceilings(self, p):
        marks = np.ones((N, N), int)
        for x, z, wide, deep in p.data["panels"]:
            marks[x:x + wide, z:z + deep] = 0
        if p.data.get("sky"):
            marks[3:29, 3:29][p.top[3:29, 3:29] > 5.0] = 0
        return marks, {1: ("pool_tile", (0.93, 0.95, 0.92))}

    def surface(self, p):
        """Where its water lies: (cells, how high)."""
        return (p.floor < WATER - 0.01) & (p.what != WALL), WATER

    # -- how it looks -------------------------------------------------------------------------------------------------
    def wall(self, p, s, run):
        super().wall(p, s, run)
        if run["sort"] == "riser" and run["y1"] > WATER:  # a darker row along the brink
            self.band(s, run, run["y1"] - 0.15, run["y1"], "pool_edge", 0.004, from_floor=False)

    def dress(self, p, s, soft):
        super().dress(p, s, soft)
        c, d = p.world.cell, p.data
        for x, z, wide, r in d["round"]:
            self._column(p, s, (x + wide / 2) * c, (z + wide / 2) * c, r, float(p.floor[x, z]),
                         float(p.top[x + wide // 2, z + wide // 2]))
        for x, z in d["steps"]:
            self._spiral(s, (x + 0.5) * c, (z + 0.5) * c, 5.8)
        for x, z, wide, deep in d["panels"]:
            y = float(p.top[x, z])
            for i in range(wide):
                for j in range(deep):
                    s.quad(((x + i) * c + 0.05, y + 0.06, (z + j) * c + 0.05), (c - 0.10, 0, 0), (0, 0, c - 0.10),
                           "lamp", (1.0, 0.86, 0.58), 3.0)
            for i in range(wide + 1):
                s.box(((x + i) * c, y + 0.03, (z + deep / 2) * c), (0.10, 0.10, deep * c + 0.10), "plain",
                      (0.16, 0.13, 0.09), faces="lrd")
            for j in range(deep + 1):
                s.box(((x + wide / 2) * c, y + 0.03, (z + j) * c), (wide * c, 0.09, 0.10), "plain",
                      (0.16, 0.13, 0.09), faces="fbd")
            soft.halo(((x + wide / 2) * c, y - 0.3, (z + deep / 2) * c), 1.9, (1.0, 0.85, 0.55), 0.10)
        if d.get("sky"):
            s.sort = SKY
            for x, z, w, h in ((3, 3, 26, 5), (3, 24, 26, 5), (3, 8, 5, 16), (24, 8, 5, 16)):
                s.quad((x * c, 5.8, z * c), (w * c, 0, 0), (0, 0, h * c), "plain")
            s.sort = 0.0
        for sun in d["sun"]:
            self._patch(p, s, *sun)
        for x, z, dx, dz in d["windows"]:
            self._window(p, s, soft, x, z, dx, dz, bool(d.get("sky")))
        for x, z, dx, dz in d.get("ladders", ()):
            self._ladder(p, s, x, z, dx, dz)
        for x, z0, z1, out in d["rails"]:
            self._rail(p, s, x, z0, z1, out)
        if d["rows"]:
            self._rows(p, s)
        for kind, x, z, turn in d["toys"]:
            getattr(self, "_a_" + kind)(s, place((*self._up(p, x, z), ), turn))
        for x, z in d["teal"]:
            if p.what[x, z] == OPEN and not p.low[x, z]:
                a, b = p.middle(x, z)
                y = float(p.floor[x, z])
                s.lathe([(0.0, 0.02), (0.16, 0.02), (0.20, 0.0)][::-1], "lamp", 16, place((a, y, b)),
                        (0.35, 1.0, 0.88), 2.0)

    @staticmethod
    def _up(p, x, z):
        a, b = p.middle(x, z)
        return a, float(p.floor[x, z]), b

    @staticmethod
    def _column(p, s, x, z, r, y0, y1):
        at = place((x, 0, z))
        s.lathe([(r, y0), (r, y1)], "pool_tile", 28, at)
        s.lathe([(r + 0.10, y1 - 0.34), (r + 0.10, y1 - 0.10), (r, y1 - 0.02)], "pool_tile", 28, at)
        s.lathe([(r, y1 - 0.40), (r + 0.10, y1 - 0.34)], "pool_tile", 28, at)
        s.lathe([(r + 0.012, WATER - 0.12), (r + 0.012, WATER + 0.10)], "pool_edge", 28, at)

    @staticmethod
    def _spiral(s, x, z, top):
        """Steps that wind up round a column, as far as the ceiling."""
        n = int(top / 0.2)
        for k in range(n):
            a = k * 2 * math.pi / 17
            m = place((x, 0.2 * k, z), a)
            wide = 0.62
            u, v = m[:3, :3] @ (0.50, 0, -0.10), m[:3, :3] @ (0.50, 0, 0.10)
            p, q = m[:3, :3] @ (1.42, 0, wide / 2), m[:3, :3] @ (1.42, 0, -wide / 2)
            at = np.array((x, 0.2 * k + 0.2, z))
            uv = np.array(((0.5, 0), (0.5, 0.2), (1.42, 0.5), (1.42, 0))) / 1.2
            s.add([at + v, at + p, at + q, at + u], (0, 1, 0), uv, "plain", [(0, 1, 2), (0, 2, 3)], (0.95, 0.94, 0.90))
            low = np.array((0, -0.12, 0))
            s.add([at + u + low, at + q + low, at + p + low, at + v + low], (0, -1, 0), uv, "plain",
                  [(0, 1, 2), (0, 2, 3)], (0.8, 0.8, 0.76))
            for a_, b_ in ((v, p), (p, q), (q, u)):
                s.quad(at + a_ + low, b_ - a_, -low, "plain", (0.9, 0.89, 0.85))

    @staticmethod
    def _patch(p, s, x, z, dx, dz, wide, high, lean):
        """Sun on the tiles: a leaning piece of the same wall, lit."""
        c = p.world.cell
        mx, mz = p.middle(x, z)
        nx, nz = -dx, -dz
        ux, uz = nz, -nx
        bx, bz = mx + dx * c / 2 + nx * 0.005, mz + dz * c / 2 + nz * 0.005
        gx, gz = p.corner
        y0 = max(float(p.floor[x, z]), WATER - 0.6)
        out, uv = [], []
        for a, y in ((-wide / 2, 0.0), (wide / 2, 0.0), (wide / 2 + lean, high), (-wide / 2 + lean, high)):
            a = max(-1.45, min(1.45, a))
            q = (bx + ux * a, y0 + y, bz + uz * a)
            out.append(q)
            uv.append((((q[0] + gx % 96) * ux + (q[2] + gz % 96) * uz) / SIZE["pool_tile"][0], q[1] / 1.2))
        s.add(out, (nx, 0, nz), uv, "pool_tile", [(0, 1, 2), (0, 2, 3)], SUN, 1.25)
        far = 1.6                                        # and on the floor before it
        y = float(p.floor[x, z]) + 0.006
        i, j = x - dx * 2, z - dz * 2
        if 0 <= i < N and 0 <= j < N and p.what[i, j] == OPEN and p.floor[i, j] == p.floor[x, z]:
            quad = [out[0], out[1], (out[1][0] + nx * far + ux * 0.5, 0, out[1][2] + nz * far + uz * 0.5),
                    (out[0][0] + nx * far + ux * 0.5, 0, out[0][2] + nz * far + uz * 0.5)]
            quad = [(q[0], y, q[2]) for q in quad]
            uv = [((q[0] + gx % 96) / 1.2, (96 - gz % 96 - q[2]) / 1.2) for q in quad]
            s.add(quad, (0, 1, 0), uv, "pool_floor", [(0, 1, 2), (0, 2, 3)], SUN, 0.95)

    @staticmethod
    def _window(p, s, soft, x, z, dx, dz, sky):
        """A round one: with sky in it, or something green behind milky glass."""
        c = p.world.cell
        mx, mz = p.middle(x, z)
        m = place((mx + dx * c / 2, 1.75, mz + dz * c / 2), math.atan2(-dx, -dz)) @ place((0, 0, 0), 0, math.pi / 2)
        r = 0.42
        s.lathe([(r + 0.07, 0.0), (r + 0.07, 0.05), (r, 0.05), (r, 0.012)], "pool_edge" if not sky else "plain", 28, m,
                (1.0, 1.0, 0.96))
        was, s.sort = s.sort, SKY if sky else 0.0
        s.lathe([(r, 0.012), (0.0, 0.012)], "lamp", 28, m, (0.30, 1.0, 0.92), 0.0 if sky else 1.9)
        s.sort = was
        if not sky:
            soft.halo((mx + dx * (c / 2 - 0.2), 1.75, mz + dz * (c / 2 - 0.2)), 1.2, (0.25, 1.0, 0.9), 0.20)

    @staticmethod
    def _ladder(p, s, x, z, dx, dz):
        """Steel, over the brink of a pool."""
        c = p.world.cell
        mx, mz = p.middle(x, z)
        m = place((mx + dx * c / 2, 0, mz + dz * c / 2), math.atan2(-dx, -dz))
        steel = (0.80, 0.84, 0.84)
        for side in (-0.24, 0.24):
            line = [(side, -1.35, 0.09), (side, 0.55, 0.09)]
            line += [(side, 0.55 + 0.22 * math.sin(a), 0.09 - 0.22 + 0.22 * math.cos(a))
                     for a in np.linspace(0.4, math.pi, 6)] + [(side, 0.0, -0.35)]
            s.pipe([m[:3, :3] @ q + m[:3, 3] for q in line], 0.021, "metal", 8, steel)
        for k in range(5):
            y = -0.12 - 0.28 * k
            s.tube(m[:3, :3] @ (-0.24, y, 0.09) + m[:3, 3], m[:3, :3] @ (0.24, y, 0.09) + m[:3, 3], 0.022, "metal", 8,
                   steel)

    @staticmethod
    def _rail(p, s, x, z0, z1, out):
        c, steel = p.world.cell, (0.55, 0.50, 0.46)
        a = x * c + out * 0.12
        for y in (0.55, 1.0):
            s.tube((a, y, z0 * c), (a, y, z1 * c), 0.022, "metal", 7, steel)
        for z in np.arange(z0 * c, z1 * c + 0.01, 1.2):
            s.tube((a, 0, z), (a, 1.0, z), 0.018, "metal", 6, steel)

    @staticmethod
    def _rows(p, s):
        """Square holes in the long walls, row over row, with nothing in them."""
        c = p.world.cell
        turn = np.linspace(0, math.pi, 19)
        pts = [(16 * c, WATER - 0.5, 29 * c - 0.012)] + [
            (16 * c + 1.55 * math.cos(a), WATER - 0.5 + 1.45 * math.sin(a), 29 * c - 0.012) for a in turn]
        s.add(pts, (0, 0, -1), [(0, 0)] * 20, "plain", [(0, k + 1, k + 2) for k in range(18)], (0.003, 0.005, 0.005))
        for x, way in ((3 * c, 1), (29 * c, -1)):
            m0 = place((x, 0, 16 * c), math.atan2(way, 0))
            for k in range(-6, 7):
                for y in (3.0, 4.0, 5.0):
                    m = m0 @ place((k * 1.2, y, 0))
                    things.on(s, m, 0, 0, 0.004, 0.52, 0.52, "plain", (0.004, 0.006, 0.006), fit=False)
                    s.box((0, -0.28, 0.02), (0.60, 0.045, 0.05), "pool_edge", matrix=m, faces="udf")

    # -- toys ---------------------------------------------------------------------------------------------------------
    @staticmethod
    def _a_ball(s, m):
        s.ball((0, 0.86, 0), 0.86, "beach_ball", rows=16, sides=26, matrix=m @ place((0, 0, 0), 0, 0, 0.0), fit=True)

    @staticmethod
    def _a_ring(s, m):
        n = 18
        r = [(0.42 * math.sin(k * 2 * math.pi / n), 0.15, 0.42 * math.cos(k * 2 * math.pi / n)) for k in range(n + 1)]
        for k in range(n):
            s.tube(m[:3, :3] @ r[k] + m[:3, 3], m[:3, :3] @ r[k + 1] + m[:3, 3], 0.15, "plain", 10,
                   ((0.90, 0.42, 0.34), (0.94, 0.92, 0.86))[k // 3 % 2])

    @staticmethod
    def _a_bags(s, m):
        for x, z, tint in ((0.0, 0.0, (0.16, 0.42, 0.34)), (0.72, 0.22, (0.72, 0.28, 0.16))):
            s.ball((x, 0.24, z), 0.42, "cloth", tint, squash=(1.0, 0.62, 1.0), rows=9, sides=14, matrix=m)
            s.ball((x - 0.12, 0.48, z), 0.25, "cloth", tint, squash=(1.0, 0.8, 1.1), rows=7, sides=12, matrix=m)

    @staticmethod
    def _a_radio(s, m):
        s.box((0, 0.13, 0), (0.62, 0.25, 0.14), "plain", (0.55, 0.09, 0.07), matrix=m)
        for x in (-0.20, 0.20):
            on = m @ place((x, 0.12, 0.071), 0, math.pi / 2)
            s.lathe([(0.088, 0.0), (0.088, 0.012), (0.07, 0.016), (0.0, 0.004)], "plain", 16, on, (0.03, 0.03, 0.03))
        s.box((0, 0.19, 0.072), (0.14, 0.05, 0.01), "lamp", (1.0, 0.62, 0.25), 0.9, matrix=m, faces="f")
        for x in (-0.24, 0.24):
            s.tube(m[:3, :3] @ (x, 0.25, 0) + m[:3, 3], m[:3, :3] @ (x, 0.33, 0) + m[:3, 3], 0.012, "metal", 6)
        s.tube(m[:3, :3] @ (-0.24, 0.33, 0) + m[:3, 3], m[:3, :3] @ (0.24, 0.33, 0) + m[:3, 3], 0.014, "metal", 6)


LEVELS = [Pools]
__all__ = ["LEVELS", "Pools"]
