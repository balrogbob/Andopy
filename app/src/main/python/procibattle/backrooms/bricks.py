"""Level 3: corridors of glazed brick, that go on under one lamp after another. Steel doors, bars across the way, and
stretches where the power's off."""
import numpy as np

from . import ways
from .levels import Level
from .shape import FLICKER, HALO, HALO_FLICKER, PLAIN, facing
from .surfaces import COMMON
from .world import N

WIDE = 4
MACHINES = (0.20, 0.21, 0.22)


class Bricks(Level):
    name, number, title = "bricks", 3, "The brick corridors"
    about = "Glazed brick, steel doors and bars. Switches bring the power back, a stretch at a time; the lift needs it."
    first = "Brick, and then more brick. Something in the walls is running."
    looks = COMMON + ["brick", "band", "floor_tile", "black_skirting", "enamel", "cabinet"]
    height = tall = 3.0
    bands = [(0.0, 2.0, "brick", 0.0), (2.0, None, "band", 0.0), (0.0, 0.17, "black_skirting", 0.012),
             (1.98, 2.03, "black_skirting", 0.012)]
    floor_look, ceiling_look = "floor_tile", "band"
    lamp = (2.7, 2.20, 1.55)
    ambient = (0.0055, 0.0045, 0.0035)
    fog, fog_far = (0.028, 0.020, 0.012), 36.0
    exposure = 1.2
    shine = 0.55
    step, hum, hum_volume = "footstep_tile", "hum_machines", 0.34
    lurker = "turnkey"
    exits, work, need = "lift", "switch", 3
    exit_words = "The lift takes you up. It takes a long time."

    def edge(self, e, rng):
        ways.edge(self, e, rng, WIDE, 0.66, 0.10)

    def lay(self, p, rng):
        ways.lay(p, rng, WIDE)
        ways.rooms(p, rng, (4, 8), (5, 10), 2, 0.8, 2)
        p.data["dark"] = p.special != "exit" and rng.random() < 0.38

    def furnish(self, p, rng):
        dark, lamps, c = p.data["dark"], [], p.world.cell
        p.data["lamps"], p.data["bulk"] = lamps, []
        for x, z, axis in ways.lamps(p, 6, 2):
            r = rng.random()
            state = "dead" if dark or r < 0.06 else "wink" if r < 0.11 else "on"
            lamps.append((x, z, axis, state))
            if state != "dead":
                p.lamp(x, self.height - 0.16, z, self.lamp, 7.6, float(state == "wink"))
        if dark:                                         # one lamp in a cage, or two
            walls = p.walls(1)
            rng.shuffle(walls)
            for x, z, dx, dz in walls[:4]:
                mx, mz = p.middle(int(x), int(z))
                q = (mx + dx * c / 2, 2.32, mz + dz * c / 2, -int(dx), -int(dz))
                p.data["bulk"].append(q)
                p.lamp(q[0] + q[3] * 0.2, 2.30, q[2] + q[4] * 0.2, (1.5, 1.05, 0.55), 5.5)
        for x0, z0, x1, z1, _, _ in p.data["rooms"]:
            if rng.random() < 0.55:
                x, z = (x0 + x1) / 2 * c, (z0 + z1) / 2 * c
                lamps.append((x, z, 0, "on"))
                p.lamp(x, self.height - 0.16, z, self.lamp, 6.0)
        super().furnish(p, rng)
        ways.doors(p, rng, 0.6)
        self.arrows(p, rng, 2, 0.25, 1.4)
        for x0, z0, x1, z1, axis in p.data["ways"][1:]:  # bars across a side way, if there's another round
            if axis != 1 or z1 - z0 < 6 or rng.random() > 0.8:
                continue
            z = int(rng.integers(z0 + 2, z1 - 2))
            if p.bar(x0, z, x1, z + 1):
                p.spot("gate", (x0 + x1) / 2 * c, 0.0, (z + 0.5) * c, 0.0, cells=[(x, z) for x in range(x0, x1)])
        doors = p.data["doors"] = []                     # doors that have never been opened
        kept = p.data.get("kept", set())
        for x, z, dx, dz in p.walls(1):
            g = (p.cx * N + x if dz else p.cz * N + z)
            if g % 9 == 4 and (x, z) not in kept and rng.random() < 0.62 and not any(
                    abs(x - q[0]) + abs(z - q[1]) < 5 for q in doors):
                doors.append((x, z, dx, dz))

    def dress(self, p, s, soft):
        super().dress(p, s, soft)
        y, c = self.height, p.world.cell
        for x, z, axis, state in p.data["lamps"]:
            wide, deep = (0.62, 0.34) if axis == 0 else (0.34, 0.62)
            glow = 0.0 if state == "dead" else 3.2
            s.sort = FLICKER if state == "wink" else PLAIN
            s.box((x, y - 0.085, z), (wide, 0.13, deep), "lamp", (1.0, 0.90, 0.70) if glow else (0.16, 0.15, 0.13),
                  glow,
                  faces="lrdbf")
            s.sort = PLAIN
            s.box((x, y - 0.012, z), (wide + 0.06, 0.024, deep + 0.06), "enamel", faces="lrdbf")
            if glow:
                soft.halo((x, y - 0.25, z), 1.25, (1.0, 0.80, 0.50), 0.22, HALO_FLICKER if state == "wink" else HALO)
        for x, h, z, nx, nz in p.data["bulk"]:
            m = facing((x, h, z), nx, nz)
            s.ball((0, 0, 0.05), 0.10, "lamp", (1.0, 0.72, 0.36), 2.6, (1.25, 0.85, 0.6), 8, 14, m)
            for k in (-0.07, 0.0, 0.07):
                s.box((k, 0, 0.115), (0.010, 0.19, 0.012), "enamel", matrix=m)
            s.box((0, 0, 0.115), (0.27, 0.010, 0.012), "enamel", matrix=m)
            s.lathe([(0.15, 0.0), (0.15, 0.03), (0.0, 0.03)], "enamel", 16, m @ facing((0, 0, 0), 0, 1) @
                    np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float))
            soft.halo((x + nx * 0.2, h, z + nz * 0.2), 0.9, (1.0, 0.68, 0.32), 0.30)
        for x, z, dx, dz in p.data["doors"]:
            mx, mz = p.middle(x, z)
            m = facing((mx + dx * c / 2, 0.0, mz + dz * c / 2), -dx, -dz)
            s.box((0, 1.04, 0.015), (0.98, 2.08, 0.05), "steel_door", (0.62, 0.62, 0.62), matrix=m, faces="lruf",
                  fit=True)
            for k in (-0.53, 0.53):
                s.box((k, 1.06, 0.03), (0.08, 2.14, 0.08), "enamel", matrix=m, faces="lruf")
            s.box((0, 2.12, 0.03), (1.14, 0.08, 0.08), "enamel", matrix=m, faces="lrudf")
            s.ball((0.40, 1.0, 0.085), 0.034, "metal", (0.80, 0.58, 0.26), rows=7, sides=12, matrix=m)
        if not p.data["dark"]:
            return
        for x0, z0, x1, z1, axis in p.data["ways"]:      # what the dark stretches are for
            for off, r, h, look, tint in ((0.45, 0.07, 0.20, "metal", (0.35, 0.33, 0.30)),
                                          (0.70, 0.045, 0.16, "metal", (0.40, 0.22, 0.14)),
                                          (-0.50, 0.012, 0.13, "plain", (0.03, 0.03, 0.03)),
                                          (-0.55, 0.012, 0.15, "plain", (0.03, 0.03, 0.03)),
                                          (-0.60, 0.012, 0.13, "plain", (0.06, 0.02, 0.02))):
                if axis == 0:
                    z = (z0 + z1) / 2 * c + off
                    s.tube((x0 * c, y - h, z), (x1 * c, y - h, z), r, look, 8, tint)
                else:
                    x = (x0 + x1) / 2 * c + off
                    s.tube((x, y - h - 0.12, z0 * c), (x, y - h - 0.12, z1 * c), r, look, 8, tint)
        for x0, z0, x1, z1, _, _ in p.data["rooms"]:
            x, z = (x0 + 1.5) * c, (z0 + 1.0) * c
            s.box((x, 0.55, z), (1.5, 1.1, 0.9), "enamel", (1.4, 1.4, 1.4))
            s.tube((x - 0.4, 1.1, z), (x - 0.4, y, z), 0.12, "metal", 12, MACHINES)
            s.tube((x + 0.75, 0.6, z), (x + 1.1, 0.6, z), 0.25, "metal", 14, MACHINES, caps=True)


LEVELS = [Bricks]
