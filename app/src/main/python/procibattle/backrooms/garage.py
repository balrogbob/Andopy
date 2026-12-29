"""Level 1: a wet concrete hall as big as anybody can walk: pillars, puddles, pipes, tubes of light; and now and then
none."""
import numpy as np

from .levels import Level
from .shape import FLICKER, HALO, HALO_FLICKER, PLAIN
from .surfaces import COMMON
from .world import N, OPEN

BAY = 8                                         # cells from pillar to pillar


class Garage(Level):
    name, number, title = "garage", 1, "The wet garage"
    about = "Concrete, pillars and puddles. The lamps go out for a while. A door with a green sign leads on."
    first = "Water drips somewhere. The lamps down here don't always stay on."
    looks = COMMON + ["concrete", "slab", "soffit", "conduit", "bay_line"]
    height = tall = 3.6
    bands = [(0.0, None, "concrete", 0.0), (0.0, 0.16, "concrete", 0.05, (0.55, 0.55, 0.55))]
    floor_look, ceiling_look = "slab", "soffit"
    lamp = (3.0, 3.3, 3.25)
    ambient = (0.007, 0.0085, 0.0095)
    fog, fog_far = (0.030, 0.037, 0.040), 36.0
    exposure = 1.25
    wet, shine = 0.47, 0.0
    step, hum, hum_volume = "footstep_wet", "hum_tubes", 0.26
    lurker = "castor"
    exits = "door"
    exit_words = "The door is heavy. Behind it, stairs go down farther than they should."
    outages = 1.0

    def edge(self, e, rng):
        e.open[:] = np.arange(N) % BAY != 0
        e.open[BAY - 1::BAY] = False
        walls = rng.random(4) < 0.30
        walls[int(rng.integers(4))] = False
        for k in np.flatnonzero(walls):
            e.open[k * BAY:(k + 1) * BAY] = False

    def lay(self, p, rng):
        for x in range(0, N + 1, BAY):
            for z in range(0, N + 1, BAY):
                p.fill(x - 1, z - 1, x + 1, z + 1)
        for _ in range(int(rng.integers(1, 5))):         # a wall from pillar to pillar
            x, z = (int(q) * BAY for q in rng.integers(1, 4, 2))
            long = BAY * int(rng.integers(1, 3))
            gap = int(rng.integers(2, 6))
            if rng.random() < 0.5:
                p.fill(x, z, min(N, x + long), z + 1)
                p.what[x + gap:x + gap + 2, z] = OPEN
            else:
                p.fill(x, z, x + 1, min(N, z + long))
                p.what[x, z + gap:z + gap + 2] = OPEN
        if rng.random() < 0.35:                          # a block of rooms nobody has the key to
            x, z = (int(q) * BAY for q in rng.integers(1, 3, 2))
            p.fill(x, z, x + BAY, z + BAY)

    def furnish(self, p, rng):
        c = p.world.cell
        p.data["tubes"] = []
        dark = rng.random() < 0.16
        for x in range(0, N, BAY):
            for z in range(0, N, BAY):
                gx, gz = p.cx * N + x, p.cz * N + z
                dx, dz = ((1, 0), (0, 1), (-1, 0), (0, -1))[(gx // BAY + 3 * (gz // BAY)) % 4]
                for far in (1, -1):                      # on two of a pillar's sides, in turn
                    i, j = (x if dx * far > 0 else x - 2 if dx else x - 1), (z if dz * far > 0 else z - 2 if dz
                                                                             else z - 1)
                    i, j = i + (dx * far > 0), j + (dz * far > 0)
                    if not (0 <= i < N and 0 <= j < N) or p.what[i, j] != OPEN:
                        continue
                    r = rng.random()
                    if r < (0.8 if dark else 0.34):
                        continue
                    wx, wz = (x + dx * far * 2 * 0.5) * c, (z + dz * far * 2 * 0.5) * c
                    wink = r < (0.86 if dark else 0.42)
                    p.data["tubes"].append((wx, wz, dx * far, dz * far, wink))
                    for y in (1.35, 2.35):
                        p.lamp(wx + dx * far * 0.14, y, wz + dz * far * 0.14, tuple(q * 0.62 for q in self.lamp), 8.6,
                               float(wink))
        super().furnish(p, rng)
        self.arrows(p, rng, 2, 0.2)
        walls = p.walls(1)
        rng.shuffle(walls)
        for x, z, dx, dz in walls[3:7]:
            if rng.random() < 0.5:
                self.mark(p, "drips", x, z, dx, dz, 2.7, 1.5, 1.7, tint=(0.4, 0.45, 0.45))

    def dress(self, p, s, soft):
        super().dress(p, s, soft)
        c, top = p.world.cell, self.height
        for x, z, dx, dz, wink in p.data["tubes"]:
            y0, y1 = 0.95, 2.75
            s.box((x + dx * 0.035, (y0 + y1) / 2, z + dz * 0.035),
                  (0.10 if dz else 0.07, y1 - y0 + 0.12, 0.10 if dx else 0.07),
                  "metal", (0.35, 0.36, 0.36))
            s.sort = FLICKER if wink else PLAIN
            at = (x + dx * 0.095, z + dz * 0.095)
            s.tube((at[0], y0, at[1]), (at[0], y1, at[1]), 0.026, "lamp", 8, (0.90, 1.0, 0.98), glow=4.5)
            s.sort = PLAIN
            for y in (1.2, 1.85, 2.5):
                soft.halo((x + dx * 0.16, y, z + dz * 0.16), 0.85, (0.75, 0.95, 0.95), 0.12,
                          HALO_FLICKER if wink else HALO)
            s.tube((x + dx * 0.03, y1, z + dz * 0.03), (x + dx * 0.03, top, z + dz * 0.03), 0.016, "conduit", 6)
        long = N * c
        # beams, and what runs under the ceiling, on from chunk to chunk
        for k in range(0, N, BAY):
            z = k * c
            row = (p.cz * N + k) // BAY
            s.box((long / 2, top - 0.16, z), (long, 0.32, 0.5), "soffit", faces="dbf")
            if row % 2 == 0:
                for dz, r, y in ((0.75, 0.085, 0.24), (1.02, 0.045, 0.16), (1.20, 0.045, 0.16)):
                    s.tube((0, top - y, z + dz), (long, top - y, z + dz), r, "conduit", 9, (0.8, 0.8, 0.8))
                    for x in np.arange(1.2, long, 2.4):
                        s.box((x, top - y / 2 + 0.02, z + dz), (0.04, y, 0.03), "conduit", faces="lrfb")
        for k in range(0, N, BAY * 2):
            x = k * c + 1.5 * c
            s.tube((x, top - 0.42, 0), (x, top - 0.42, long), 0.06, "conduit", 9, (0.55, 0.22, 0.16))
        for x in range(0, N, BAY):                       # bays, painted when there were still cars
            row = (p.cx * N + x) // BAY * 7 + p.cz
            if row % 3 == 0:
                for z in range(2, N, 4):
                    if (p.what[min(N - 1, x + 1):x + 7, z] == OPEN).all():
                        u, v = np.array((6 * c, 0, 0)), np.array((0, 0, -0.11))
                        soft.quad(((x + 1) * c, 0.004, z * c), u, v, "bay_line", fit=True)


LEVELS = [Garage]
__all__ = ["LEVELS", "Garage"]
