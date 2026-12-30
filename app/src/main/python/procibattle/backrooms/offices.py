"""Level 4: floors of an office nobody has worked in for a long time. Blue-grey carpet, dead lamps, and windows with
nothing outside but white."""
import math


from ..noise import rng_for
from . import things
from .levels import Level
from .shape import FLICKER, HALO, HALO_FLICKER, PLAIN, facing
from .surfaces import COMMON
from .world import N, OPEN

BAY = 8


class Offices(Level):
    name, number, title = "offices", 4, "The empty offices"
    about = "Open floors, white windows, filing cabinets with something in them. A fire door leads out."
    first = "Somebody has left. Everybody has. The windows are white, and nothing's behind them."
    looks = COMMON + ["office_white", "office_blue", "office_carpet", "grey_tile", "vent", "drawers", "blind",
                      "radiator",
                      "wood_door", "lamp_panel", "black_skirting"]
    height = tall = 2.75
    bands = [(0.0, None, "office_white", 0.0), (0.0, 0.19, "black_skirting", 0.016)]
    floor_look, ceiling_look = "office_carpet", "grey_tile"
    lamp = (2.9, 3.0, 3.1)
    ambient = (0.030, 0.034, 0.040)
    fog, fog_far = (0.13, 0.145, 0.165), 40.0
    exposure = 1.1
    step, hum, hum_volume = "footstep_carpet", "hum_office", 0.22
    lurker = "clerk"
    exits = "door"
    exit_words = "The bar gives. Behind the fire door there's a corridor with a red carpet, which can't be right."

    def edge(self, e, rng):
        if rng.random() < 0.5:
            e.open[1:] = True
            e.open[BAY::BAY] = False
        else:
            for _ in range(int(rng.integers(1, 4))):
                at, wide = int(rng.integers(1, N - 9)), int(rng.choice([2, 4, 8]))
                e.open[at:at + wide] = True

    def lay(self, p, rng):
        for x in range(0, N, BAY):
            for z in range(0, N, BAY):
                p.fill(x, z, x + 1, z + 1)
        blue = rng_for("backrooms-paint", p.world.seed + p.recipe["shift"], p.cx // 2, p.cz // 2).random() < 0.42
        p.look[:] = p.data["blue"] = int(blue)
        for _ in range(int(rng.integers(2, 6))):         # partitions, some of them thick
            x, z = int(rng.integers(1, 4)) * BAY, int(rng.integers(1, 4)) * BAY
            long, wide = int(rng.integers(6, 20)), 1 if rng.random() < 0.6 else 3
            if rng.random() < 0.5:
                p.fill(x, z, min(N - 2, x + long), z + wide)
            else:
                p.fill(x, z, x + wide, min(N - 2, z + long))
        if rng.random() < 0.5:                           # somebody's own room
            x, z = int(rng.integers(3, N - 14)), int(rng.integers(3, N - 14))
            w, d = (int(q) for q in rng.integers(7, 11, 2))
            p.fill(x, z, x + w, z + d)
            p.fill(x + 1, z + 1, x + w - 1, z + d - 1, OPEN)
            k = int(rng.integers(2, w - 3))
            p.fill(x + k, z, x + k + 2, z + 1, OPEN)
            p.top[x + k:x + k + 2, z] = 2.12
            p.data["room"] = (x, z, w, d, k)

    def furnish(self, p, rng):
        c = p.world.cell
        p.data["panels"], p.data["vents"], p.data["windows"] = [], [], []
        for x in range(1, N, 4):
            for z in range(3, N - 1, 8):
                z += 4 * (x // 4 % 2) if x % 8 == 1 else 0
                if z + 1 >= N or (p.what[x:x + 2, z:z + 2] != OPEN).any():
                    continue
                r = rng.random()
                state = "vent" if r < 0.16 else "dead" if r < 0.68 else "wink" if r < 0.74 else "on"
                p.data["panels" if state != "vent" else "vents"].append((x, z, state))
                if state in ("on", "wink"):
                    p.lamp((x + 1) * c, self.height - 0.1, (z + 1) * c, self.lamp, 7.6, float(state == "wink"))
        many = 0.85 if rng.random() < 0.6 else 0.25
        for x, z, dx, dz in p.walls(1):
            if (z if dx else x) % 4 != 1 or rng.random() > many:
                continue
            blind = rng.random()
            p.data["windows"].append((x, z, dx, dz,
                                      1.0 if blind < 0.12 else rng.uniform(0.1, 0.45) if blind < 0.7 else 0.0))
            p.data.setdefault("kept", set()).add((x, z))
            mx, mz = p.middle(x, z)
            k = 0.10 if blind < 0.12 else 1.0
            p.lamp(mx + dx * 0.05, 1.55, mz + dz * 0.05, (2.0 * k, 2.15 * k, 2.35 * k), 7.5)
        for x, z, dx, dz in p.walls(0):                  # cabinets stand about by the walls
            if rng.random() < 0.035 and (x, z) not in p.data["kept" if "kept" in p.data else "windows"] and p.block(x,
                                                                                                                    z):
                mx, mz = p.middle(x, z)
                p.spot("drawers", mx + dx * (c / 2 - 0.02), 0.0, mz + dz * (c / 2 - 0.02), math.atan2(-dx, -dz),
                       holds=str(rng.choice(["", "", "battery", "note", "drink", "loose", "note"])),
                       which=int(rng.integers(1000)))
        super().furnish(p, rng)
        self.arrows(p, rng, 2, 0.3)
        if "room" in p.data:
            x, z, w, d, k = p.data["room"]
            if (p.what[x + k:x + k + 2, z] == OPEN).all():
                p.shut[x + k:x + k + 2, z] = p.blind[x + k:x + k + 2, z] = True
                p.spot("room_door", (x + k + 1) * c, 0.0, (z + 0.5) * c, math.pi, cells=[(x + k, z), (x + k + 1, z)])
        p.data["trolleys"] = []
        for _ in range(3):
            x, z = (int(q) for q in rng.integers(3, N - 3, 2))
            if rng.random() < 0.4 and p.block(x, z):
                p.data["trolleys"].append((*p.middle(x, z), rng.uniform(0, 6.3)))

    def wall(self, p, s, run):
        for lo, hi, look, out in self.bands:
            self.band(s, run, lo, hi, "office_blue" if run["look"] and look == "office_white" else look, out)

    def dress(self, p, s, soft):
        super().dress(p, s, soft)
        y, c = self.height, p.world.cell
        for x, z, state in p.data["panels"]:
            glow = 2.7 if state in ("on", "wink") else 0.0
            s.sort = FLICKER if state == "wink" else PLAIN
            for k in (0, 1):
                s.quad((x * c + 0.03, y - 0.012, (z + k) * c + 0.03), (2 * c - 0.06, 0, 0), (0, 0, c - 0.06),
                       "lamp_panel",
                       (0.90, 0.96, 1.0) if glow else (0.20, 0.21, 0.22), glow, fit=True)
            s.sort = PLAIN
            s.box(((x + 1) * c, y - 0.012, (z + 1) * c), (2 * c, 0.024, 0.06), "metal", (0.5, 0.5, 0.5), faces="dbf")
            if glow:
                soft.halo(((x + 1) * c, y - 0.12, (z + 1) * c), 1.5, (0.8, 0.9, 1.0), 0.15,
                          HALO_FLICKER if state == "wink" else HALO)
        for x, z, _ in p.data["vents"]:
            s.quad(((x + 0.5) * c, y - 0.014, (z + 0.5) * c), (c, 0, 0), (0, 0, c), "vent", fit=True)
        for x, z, dx, dz, blind in p.data["windows"]:
            mx, mz = p.middle(x, z)
            m = facing((mx + dx * c / 2, 0.0, mz + dz * c / 2), -dx, -dz)
            wide, lo, hi = 1.10, 0.98, 2.28
            things.on(s, m, 0, (lo + hi) / 2, 0.012, wide, hi - lo, "lamp", (0.88, 0.95, 1.0), 3.4)
            for a, b, u, v in ((0, lo - 0.02, wide + 0.16, 0.06), (0, hi + 0.02, wide + 0.10, 0.05),
                               (-wide / 2, (lo + hi) / 2, 0.05, hi - lo),
                               (wide / 2, (lo + hi) / 2, 0.05, hi - lo), (0, (lo + hi) / 2, 0.035, hi - lo)):
                s.box((a, b, 0.035 if v > 0.055 and u > 1.2 else 0.022),
                      (u, v, 0.10 if u > 1.2 and v > 0.055 else 0.05), "plain",
                      (0.66, 0.67, 0.66), matrix=m)
            if blind > 0:
                w = wide * blind
                things.on(s, m, -wide / 2 + w / 2, (lo + hi) / 2 + 0.02, 0.055, w, hi - lo + 0.12, "blind", fit=False)
            else:
                soft.halo(m[:3, :3] @ (0, 1.63, 0.3) + m[:3, 3], 1.5, (0.8, 0.9, 1.0), 0.14)
            s.box((0, 0.50, 0.075), (0.95, 0.56, 0.08), "radiator", matrix=m, faces="lrudf")
        for x, z, yaw in p.data["trolleys"]:             # three bare shelves on wheels
            m = things.place((x, 0, z), yaw)
            for h in (0.16, 0.50, 0.86):
                s.box((0, h, 0), (0.80, 0.03, 0.42), "metal", (0.10, 0.10, 0.11), matrix=m)
            for a in (-0.38, 0.38):
                for b in (-0.19, 0.19):
                    s.box((a, 0.48, b), (0.03, 0.82, 0.03), "metal", (0.10, 0.10, 0.11), matrix=m, faces="lrfb")
                    s.ball(m[:3, :3] @ (a, 0.045, b) + m[:3, 3], 0.045, "plain", (0.05, 0.05, 0.05), rows=5, sides=8)


LEVELS = [Offices]
__all__ = ["LEVELS", "Offices"]
