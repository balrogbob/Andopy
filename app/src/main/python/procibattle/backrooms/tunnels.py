"""Level 2: tunnels for whoever looks after the pipes. Lagged ones on the one side, rusty ones on the other, a line of
tubes overhead, and steam where a valve has been left open."""
import numpy as np

from . import ways
from .levels import Level
from .shape import FLICKER, HALO, HALO_FLICKER, PLAIN
from .surfaces import COMMON

WIDE = 4


class Tunnels(Level):
    name, number, title = "tunnels", 2, "The pipe tunnels"
    about = "Narrow, hot and long. Steam bars the way until its valves are turned; a ladder goes up to a hatch."
    first = "Hot. Something in the pipes knocks, and something else knocks back."
    looks = COMMON + ["plaster", "green_band", "cement", "soot", "lagging", "rust"]
    height = tall = 2.9
    bands = [(0.0, None, "plaster", 0.0), (0.0, 1.05, "green_band", 0.006), (1.05, 1.09, "soot", 0.010)]
    floor_look, ceiling_look = "cement", "soot"
    lamp = (3.1, 2.45, 1.45)
    ambient = (0.010, 0.0075, 0.004)
    fog, fog_far = (0.085, 0.060, 0.030), 34.0
    exposure = 1.15
    warm = 1.0
    skin = 0.10
    step, hum, hum_volume = "footstep_grit", "hum_pipes", 0.36
    lurker = "tappet"
    exits, work, need = "hatch", "valve", 3
    exit_words = "The hatch swings up on its own weight. Cold air comes down."

    def edge(self, e, rng):
        ways.edge(self, e, rng, WIDE)

    def lay(self, p, rng):
        ways.lay(p, rng, WIDE)
        ways.rooms(p, rng, (4, 7), (5, 9), 2, 0.75, 2)

    def furnish(self, p, rng):
        lamps = p.data["lamps"] = []
        for x, z, axis in ways.lamps(p, 5, 2):
            r = rng.random()
            state = "dead" if r < 0.12 else "wink" if r < 0.20 else "on"
            lamps.append((x, z, axis, state))
        for x0, z0, x1, z1, _, _ in p.data["rooms"]:
            lamps.append(((x0 + x1) / 2 * p.world.cell, (z0 + z1) / 2 * p.world.cell, 0,
                          "on" if rng.random() < 0.6 else "dead"))
        for x, z, axis, state in lamps:
            if state != "dead":
                p.lamp(x, self.height - 0.12, z, self.lamp, 7.0, float(state == "wink"))
        super().furnish(p, rng)
        ways.doors(p, rng, 0.6)
        self.arrows(p, rng, 2, 0.25, 1.75)
        for x0, z0, x1, z1, axis in p.data["ways"][1:]:  # steam across a side way, if there's another round
            if axis != 1 or z1 - z0 < 6 or rng.random() > 0.75:
                continue
            z = int(rng.integers(z0 + 2, z1 - 2))
            if p.bar(x0, z, x1, z + 1):
                c = p.world.cell
                p.spot("steam", (x0 + x1) / 2 * c, 0.0, (z + 0.5) * c, 0.0, cells=[(x, z) for x in range(x0, x1)])

    def fixture(self, p, rng, what, x, z, dx, dz):
        s = super().fixture(p, rng, what, x, z, dx, dz)
        p.data.setdefault("bare", []).append((x, z, dx, dz))    # (no pipes across it)
        return s

    def wall(self, p, s, run):
        super().wall(p, s, run)
        c = p.world.cell
        if run["sort"] != "wall" or run["long"] < 3 * c:
            return
        nx, nz = run["nx"], run["nz"]
        ux, uz = nz, -nx
        lo, hi = 0.0, run["long"]
        for x, z, dx, dz in p.data.get("bare", ()):      # a run stops short of what's let into the wall
            mx, mz = p.middle(x, z)
            along, off = (mx - run["x"]) * ux + (mz - run["z"]) * uz, (mx - run["x"]) * nx + (mz - run["z"]) * nz
            if (dx, dz) == (-nx, -nz) and abs(off - c / 2) < 0.1 and -0.2 < along < hi + 0.2:
                if along - lo > hi - along:
                    hi = along - 1.0
                else:
                    lo = along + 1.0
        if hi - lo < 1.5:
            return
        on = (run["on"][0] and lo == 0.0, run["on"][1] and hi == run["long"])

        def pipe(y, out, r, look, tint=(1, 1, 1), sides=9):
            at = lambda t, o: np.array((run["x"] + ux * t + nx * o, y, run["z"] + uz * t + nz * o))
            a, b = lo + (0 if on[0] else 0.10 + r), hi - (0 if on[1] else 0.10 + r)
            s.tube(at(a, out), at(b, out), r, look, sides, tint)
            for there, t in ((on[0], a), (on[1], b)):
                if not there:
                    s.ball(at(t, out), r, look, tint, rows=5, sides=sides)
                    s.tube(at(t, out), at(t, -0.02), r, look, sides, tint)
            for t in np.arange(a + 0.9, b - 0.3, 3.6):   # flanges, and what holds it
                s.tube(at(t - 0.02, out), at(t + 0.02, out), r + 0.022, look, sides, tint, caps=r > 0.05)
                s.box((run["x"] + ux * t + nx * out / 2, y - r - 0.02, run["z"] + uz * t + nz * out / 2),
                      (0.05 + abs(nx) * out, 0.03, 0.05 + abs(nz) * out), "rust", faces="lrudfb")

        big = nz > 0 or nx > 0
        if big and run["long"] >= 6 * c:
            pipe(0.42, 0.21, 0.17, "lagging")
            pipe(1.32, 0.19, 0.145, "lagging", (0.9, 0.9, 0.9))
            pipe(1.72, 0.12, 0.055, "rust", sides=7)
            pipe(2.45, 0.17, 0.12, "lagging", (0.75, 0.72, 0.68))
        else:
            pipe(0.95, 0.12, 0.034, "rust", sides=6)
            pipe(1.20, 0.12, 0.034, "rust", sides=6)
            pipe(2.30, 0.12, 0.07, "rust", sides=7)
            pipe(2.52, 0.10, 0.045, "rust", (0.8, 0.8, 0.8), 6)

    def dress(self, p, s, soft):
        super().dress(p, s, soft)
        y = self.height
        for x, z, axis, state in p.data["lamps"]:
            wide, deep = (1.24, 0.13) if axis == 0 else (0.13, 1.24)
            s.box((x, y - 0.035, z), (wide, 0.07, deep), "metal", (0.40, 0.38, 0.33), faces="lrdbf")
            glow = 0.0 if state == "dead" else 5.0
            s.sort = FLICKER if state == "wink" else PLAIN
            a, b = (np.array((x + k * (0.56 if axis == 0 else 0), y - 0.105, z + k * (0.56 if axis else 0)))
                    for k in (-1, 1))
            s.tube(a, b, 0.024, "lamp", 8, (1.0, 0.88, 0.62) if glow else (0.3, 0.28, 0.24), caps=True, glow=glow)
            s.sort = PLAIN
            if glow:
                soft.halo((x, y - 0.2, z), 1.35, (1.0, 0.78, 0.42), 0.24, HALO_FLICKER if state == "wink" else HALO)


LEVELS = [Tunnels]
