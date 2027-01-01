"""What a level is. Make one by writing a class like this and giving it to backrooms.add:

    @backrooms.add
    class Attic(backrooms.Level):
        name, number, title = "attic", None, "The attic"
        looks = COMMON + ["dark_wood", "plaster"]
        bands = [(0.0, None, "plaster", 0.0)]
        def edge(self, e, rng): e.open[10:14] = True           # where one gets from chunk to chunk
        def lay(self, p, rng): p.fill(8, 8, 12, 12)            # which cells are solid
        def furnish(self, p, rng): super().furnish(p, rng)     # its lamps, what's in it, what's drawn on it
        def dress(self, p, s, soft): ...                       # shapes that are only there to be seen

Everything in it follows from the rng it's handed, never from chance or a clock.
"""
import math

import numpy as np

from . import things
from .surfaces import COMMON, SIZE


class Level:
    name, number, title = "", None, ""
    about = ""                          # a line for whoever picks levels
    first = ""                          # what the wanderer thinks on getting there
    looks = COMMON
    height, ground, tall = 2.7, 0.0, 2.7    # its ceiling, its floor, and its highest ceiling anywhere
    deep = 0.0                          # its lowest floor
    over = None                         # a floor lower than this is under what's waded in, over one's head
    slices = 4                          # how many layers of light it has from top to bottom
    # its walls: from, to (None: the top), of what, how far it stands out[, tint]
    bands = [(0.0, None, "plain", 0.0)]
    floor_look, ceiling_look = "plain", "plain"
    lane = 2                            # how many cells wide a way is that has to be cut
    lamp = (1.0, 0.95, 0.8)             # its lamps' colour
    ambient = (0.03, 0.03, 0.03)        # what there is without any
    fog, fog_far = (0.05, 0.05, 0.04), 34.0
    exposure = 1.0
    wet = 0.0                           # how much of its floor lies under water a few millimetres deep
    skin = 0.0                          # how much farther its walls keep whoever walks by, for what hangs on them
    shine = 0.0                         # how much its walls and floors shine back at the lamps
    warm = 0.0                          # heat haze
    step, hum, hum_volume = "footstep_stone", "hum_lamps", 0.3
    lurker = None                       # who lives there (lurkers.py)
    exits = "door"                      # how one leaves: ghost, door, stairs, hatch, lift
    exit_words = ""
    work, need = None, 0                # what has to be done before the exit opens (valve, switch), and how often
    mire = 0.0                          # how much what lies on its floor slows one down (0 to 1)
    water = None                        # how high its water stands, if it has any
    absorb, murk = (0.6, 0.1, 0.1), (0.0, 0.3, 0.3)     # what a metre of that swallows, and its own colour
    balls = None                        # how high coloured balls lie, if they do
    outages = 0.0                       # how often its lamps go out for a while

    def __init__(self):
        self.index = {n: i for i, n in enumerate(self.looks)}

    # -- to be written by each ----------------------------------------------------------------------------------------
    def edge(self, e, rng):
        e.open[2:N - 2] = True

    def lay(self, p, rng):
        pass

    def furnish(self, p, rng):
        """What every level has: call it from your own."""
        self.special(p, rng)
        self.scatter(p, rng)
        things.light(p)

    def dress(self, p, s, soft):
        """Shapes that are only there to be seen: call this from your own."""
        for spot in p.spots:
            things.still(spot["kind"], s, soft, spot, p)

    # -- walls, floors, ceilings --------------------------------------------------------------------------------------
    def wall(self, p, s, run):
        """A stretch of wall. run: x, z (its left end as one looks at it), long, y0, y1, nx, nz, sort (wall, riser or
        drop), look and ghost, and on (whether it goes on past the chunk's edge, at its left and at its right)."""
        for lo, hi, look, out, *tint in self.bands:
            self.band(s, run, lo, hi, look, out, *tint)

    @staticmethod
    def band(s, run, lo, hi, look, out=0.0, tint=(1.0, 1.0, 1.0), from_floor=True):
        base = run["y0"] if from_floor else 0.0
        y0 = max(run["y0"], base + lo)
        y1 = run["y1"] if hi is None else min(run["y1"], base + hi)
        if y1 - y0 < 1e-3:
            return
        nx, nz = run["nx"], run["nz"]
        ux, uz = nz, -nx
        x, z = run["x"] + nx * out, run["z"] + nz * out
        start = ((run["gx"] * ux + run["gz"] * uz) % 96.0, y0)
        s.quad((x, y0, z), (ux * run["long"], 0, uz * run["long"]), (0, y1 - y0, 0), look, tint, start=start)
        if out > 0:                                      # its top, and its ends
            if hi is not None:
                s.quad((x, y1, z), (ux * run["long"], 0, uz * run["long"]), (-nx * out, 0, -nz * out), look, tint,
                       start=start)
            s.quad((run["x"], y0, run["z"]), (nx * out, 0, nz * out), (0, y1 - y0, 0), look, tint)
            s.quad((x + ux * run["long"], y0, z + uz * run["long"]), (-nx * out, 0, -nz * out), (0, y1 - y0, 0), look,
                   tint)

    def floors(self, p):
        """(an array of numbers from 1, 0 for none; {number: (look, tint)}) for the floor."""
        return np.ones((N, N), int), {1: (self.floor_look, (1, 1, 1))}

    def ceilings(self, p):
        return np.ones((N, N), int), {1: (self.ceiling_look, (1, 1, 1))}

    def surface(self, p):
        """Where water (or whatever one wades in) lies: (cells, how high[, its tint]), or None."""
        return None

    def fits(self, p, x, z, dx, dz):
        """Whether a door will do in the wall towards (dx, dz) of a cell."""
        return True

    # -- things every level can have ----------------------------------------------------------------------------------
    def special(self, p, rng):
        """The way out, a hidden way or what has to be worked, if this chunk was asked to hold one."""
        kind = p.special
        if kind is None:
            return
        spots = p.walls(1) or p.walls(0)
        if "ways" in p.data:                             # in a corridor sooner than in a room off it
            spots = [w for w in spots if any(q[0] <= w[0] < q[2] and q[1] <= w[1] < q[3]
                                             for q in p.data["ways"])] or spots
        spots = [w for w in spots if self.fits(p, *(int(q) for q in w))] or spots
        if kind == "hub":                                # (nor may anything stand before it)
            spots = [w for w in spots if not any(
                0 <= i < N and 0 <= j < N and p.low[i, j] for f in range(4) for k in (-2, -1, 0, 1, 2)
                for i, j in ((w[0] - w[2] * f + k * abs(w[3]), w[1] - w[3] * f + k * abs(w[2])), ))] or spots
        near = sorted(spots, key=lambda w: (abs(w[0] - N / 2) + abs(w[1] - N / 2) + rng.uniform(0, 6)))
        if not near:                                     # nothing but floor: a stub of wall to put it on
            x = z = N // 2
            p.fill(x - 1, z, x + 2, z + 1)
            near = [(x, z + 1, 0, -1)]
        x, z, dx, dz = near[0]
        what = self.exits if kind == "exit" else self.work if kind == "work" else kind
        if kind == "hub":                                # (an arch needs room: a dry floor before it, and height)
            self.clearing(p, *(int(q) for q in near[0]))
        self.fixture(p, rng, what, x, z, dx, dz)

    dry = 0.0                                            # how high that floor is, at least

    def clearing(self, p, x, z, dx, dz, high=3.35):
        """Room for an arch in the wall towards (dx, dz) of a cell: five cells wide and three deep, dry and level, with
        steps down from it where there's something to come up out of."""
        for far in range(5):
            for k in range(-3, 4):
                i, j = x - dx * far + k * abs(dz), z - dz * far + k * abs(dx)
                if not (1 <= i < N - 1 and 1 <= j < N - 1):
                    continue
                if far < 3 and abs(k) < 3:
                    p.what[i, j], p.floor[i, j], p.top[i, j] = OPEN, self.dry, max(p.top[i, j], self.dry + high)
                elif p.what[i, j] == OPEN and p.floor[i, j] < self.dry - 0.34:      # (a step anybody can climb)
                    p.floor[i, j] = max(p.floor[i, j], self.dry - 0.34 * (far - 1 if far > 2 else 1))

    def fixture(self, p, rng, what, x, z, dx, dz):
        """Something let into the wall towards (dx, dz) of a cell. Its spot faces away from the wall."""
        mx, mz = p.middle(x, z)
        c = p.world.cell
        s = p.spot(what, mx + dx * c / 2, p.floor[x, z], mz + dz * c / 2, math.atan2(-dx, -dz), cell=(x, z),
                   wall=(dx, dz))
        for k in (-1, 0, 1):                             # nothing gets put in front of it
            i, j = x + k * abs(dz), z + k * abs(dx)
            for far in (0, 1):
                a, b = i - dx * far, j - dz * far
                if 0 <= a < N and 0 <= b < N:
                    p.low[a, b] = False
        p.data.setdefault("kept", set()).update((x + k * abs(dz) - dx * f, z + k * abs(dx) - dz * f)
                                                for k in (-1, 0, 1) for f in (0, 1, 2))
        return s

    def scatter(self, p, rng):
        """What lies about: batteries, drink, notes, things to throw, somewhere to hide. Few of them."""
        many = p.world.tune["items"]
        kept = p.data.get("kept", set())
        walls = [w for w in p.walls(0) if (w[0], w[1]) not in kept]
        if not walls:
            return
        rng.shuffle(walls)
        used = set(kept)
        for kind, chance in (("battery", 0.30), ("drink", 0.28), ("note", 0.34), ("loose", 0.75), ("loose", 0.45),
                             ("locker", 0.42), ("anchor", 0.035 * p.world.tune.get("anchors", 1.0))):
            if rng.random() >= chance * (many if kind != "locker" else 1.0):
                continue
            for x, z, dx, dz in walls:
                x, z = int(x), int(z)
                if (x, z) in used or not p.free(x, z):
                    continue
                if kind == "locker":
                    if not self.lockers or p.what[x + dx, z + dz] != WALL or not p.block(x, z):
                        continue
                used.add((x, z))
                mx, mz = p.middle(x, z)
                c = p.world.cell
                yaw = math.atan2(-dx, -dz)
                off = c * 0.5 - (0.24 if kind == "locker" else 0.16)
                p.spot(kind, mx + dx * off, p.floor[x, z], mz + dz * off, yaw if kind in ("locker", "note") else
                       yaw + rng.uniform(-0.6, 0.6), which=int(rng.integers(1000)))
                break

    lockers = True

    def arrows(self, p, rng, many=2, lies=0.3, high=1.45):
        """Arrows on the walls that show the way to what's been asked for; the thin ones don't."""
        if p.toward is None:
            return
        tx, tz = p.toward[0] - p.cx, p.toward[1] - p.cz
        walls = p.walls(1)
        rng.shuffle(walls)
        for x, z, dx, dz in walls[:many]:
            mx, mz = p.middle(int(x), int(z))
            ux, uz = -dz, dx                             # to the right, for whoever looks at that wall
            side = N * p.world.cell
            gx, gz = (tx + 0.5) * side - mx, (tz + 0.5) * side - mz
            right = gx * ux + gz * uz > 0
            if abs(gx * ux + gz * uz) < 0.35 * math.hypot(gx, gz):
                continue                                 # it would only show the wall's other side
            lie = rng.random() < lies
            self.mark(p, "arrow_thin" if lie else "arrow", x, z, dx, dz, high + rng.uniform(-0.1, 0.25), 0.62, 0.62,
                      flip=right == lie, tilt=rng.uniform(-0.12, 0.12))

    def mark(self, p, look, x, z, dx, dz, y, wide, high, flip=False, tint=(1.0, 1.0, 1.0), tilt=0.0, glow=0.0,
             off=0.006):
        """Something laid on the wall towards (dx, dz) of a cell, its middle y up."""
        mx, mz = p.middle(int(x), int(z))
        c = p.world.cell / 2 - off
        ux, uz = -dz, dx
        ct, st = math.cos(tilt), math.sin(tilt)
        u = np.array((ux * ct, st, uz * ct)) * wide
        v = np.array((-ux * st, ct, -uz * st)) * high
        at = np.array((mx + dx * c, y + p.floor[int(x), int(z)], mz + dz * c)) - u / 2 - v / 2
        p.marks.append((look, at, u, v, flip, tint, glow))

    def floor_mark(self, p, look, x, z, wide, turn=0.0, tint=(1.0, 1.0, 1.0), y=0.0):
        """Something laid on the floor, its middle in metres from the chunk's corner."""
        c, s = math.cos(turn) * wide, math.sin(turn) * wide
        u, v = np.array((c, 0.0, s)), np.array((s, 0.0, -c))
        p.marks.append((look, np.array((x, y + 0.006, z)) - u / 2 - v / 2, u, v, False, tint, 0.0))


OPEN, WALL = 0, 1
N = 32
__all__ = ["COMMON", "SIZE", "Level"]
