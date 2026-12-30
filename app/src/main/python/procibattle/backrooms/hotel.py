"""Level 5: a hotel that's all corridor. Red carpet, red panels, doors with numbers on, and now and then a lobby where
nobody has been waiting for you."""
import math

import numpy as np

from . import things, ways
from .levels import Level
from .shape import FLICKER, HALO, HALO_FLICKER, PLAIN, facing, place
from .surfaces import COMMON
from .world import N, OPEN, WALL

WIDE, BAY = 5, 8
LOBBY = (5, 6, 27, 27)                          # its cells
CREAM, LEAFY = (0.92, 0.88, 0.78), (0.8, 0.8, 0.8)


class Hotel(Level):
    name, number, title = "hotel", 5, "The hotel"
    about = "Red carpet and numbered doors. Ring the bell in a lobby, and the front doors will let you go."
    first = "The carpet is thick, and the doors have numbers. They aren't in any order."
    looks = COMMON + ["hotel_carpet", "cream", "red_silk", "moulding", "dark_wood", "gilt", "marble", "rug", "painted",
                      "leaf", "hotel_door", "painting"]
    height, tall, slices = 3.2, 5.0, 6
    bands = [(0.0, None, "cream", 0.0)]
    floor_look, ceiling_look = "hotel_carpet", "cream"
    lamp = (2.0, 1.52, 0.86)
    ambient = (0.0085, 0.0055, 0.0035)
    fog, fog_far = (0.026, 0.015, 0.010), 40.0
    exposure = 1.2
    shine = 0.5
    step, hum, hum_volume = "footstep_carpet", "hum_hotel", 0.24
    lurker = "porter"
    exits, work, need = "front", "bell", 1
    exit_words = "The front doors open on morning: a street, a wet pavement, a milk float. Real ones."

    def edge(self, e, rng):
        ways.edge(self, e, rng, WIDE, 0.55, 0.08)

    def lay(self, p, rng):
        ways.lay(p, rng, WIDE)
        p.data["lobby"] = p.special in ("exit", "work") or rng.random() < 0.13
        p.data["rooms"] = []
        if p.data["lobby"]:
            x0, z0, x1, z1 = LOBBY
            p.fill(x0, z0, x1, z1, OPEN)
            p.top[x0:x1, z0:z1] = self.tall
            for x in (x0 + 5, x1 - 7):
                for z in (z0 + 5, z1 - 7):
                    p.fill(x, z, x + 2, z + 2)
            return
        ways.rooms(p, rng, (6, 9), (7, 10), 2, 0.95, 3)
        doorways = {(x, z) for r in p.data["rooms"] for x in range(r[4][0] - 1, r[4][2] + 1)
                    for z in range(r[4][1] - 1, r[4][3] + 1)}
        for x0, z0, x1, z1, axis in p.data["ways"]:      # pillars to either side, each opposite another
            lo, hi = (x0, x1) if axis == 0 else (z0, z1)
            for k in range(lo + (-lo) % BAY, hi, BAY):
                cells = [(k, z0), (k, z1 - 1)] if axis == 0 else [(x0, k), (x1 - 1, k)]
                out = [(k, z0 - 1), (k, z1)] if axis == 0 else [(x0 - 1, k), (x1, k)]
                if 1 < k < N - 2 and all(0 <= a < N and 0 <= b < N and p.what[a, b] == WALL for a, b in out) and \
                        not doorways & {(a + i, b + j) for a, b in cells for i in (-1, 0, 1) for j in (-1, 0, 1)}:
                    for a, b in cells:
                        p.what[a, b] = WALL

    def furnish(self, p, rng):
        c = p.world.cell
        p.data["bowls"], p.data["furniture"], p.data["palms"] = [], [], []
        in_lobby = lambda x, z: p.data["lobby"] and LOBBY[0] <= x / c < LOBBY[2] and LOBBY[1] <= z / c < LOBBY[3]
        for x, z, axis in ways.lamps(p, BAY, BAY // 2):
            if in_lobby(x, z):
                continue
            r = rng.random()
            state = "dead" if r < 0.10 else "wink" if r < 0.17 else "on"
            p.data["bowls"].append((x, z, axis, state))
            if state != "dead":
                p.lamp(x, self.height - 0.42, z, self.lamp, 8.0, float(state == "wink"))
        for x0, z0, x1, z1, gap, (dx, dz) in p.data["rooms"]:
            self._bedroom(p, rng, x0, z0, x1, z1, gap, dx, dz)
        if p.data["lobby"]:
            self._lobby(p, rng)
        super().furnish(p, rng)
        ways.doors(p, rng)
        self.arrows(p, rng, 2, 0.35, 1.5)
        doors = p.data["doors"] = []
        kept = p.data.get("kept", set())
        for x, z, dx, dz in p.walls(1):
            g = (p.cx * N + x if dz else p.cz * N + z) % BAY
            way = any(q[0] <= x < q[2] and q[1] <= z < q[3] for q in p.data["ways"])
            if way and g == 4 and (x, z) not in kept and p.top[x, z] < 4:
                doors.append((x, z, dx, dz, rng.random() < 0.55, int(rng.integers(101, 999))))

    def _bedroom(self, p, rng, x0, z0, x1, z1, gap, dx, dz):
        """A bed with its head to the far wall, a lamp beside it, somewhere to hide."""
        c = p.world.cell
        mid = (x0 + x1) // 2 if dz else (z0 + z1) // 2
        cells = []
        for a in (-1, 0, 1):
            for b in range(3):
                i, j = (mid + a, (z1 - 1 - b) if dz > 0 else z0 + b) if dz else ((x1 - 1 - b) if dx > 0 else x0 + b,
                                                                                 mid + a)
                cells.append((i, j))
        for i, j in cells:
            p.low[i, j] = True
        x, z = (sum(q[k] for q in cells) / len(cells) + 0.5 for k in (0, 1))
        yaw = math.atan2(-dx, -dz)
        p.data["furniture"].append(("bed", x * c, z * c, yaw))
        side = np.array((dz, -dx)) * 1.45
        back = np.array((dx, dz)) * 0.62
        lx, lz = x * c + side[0] * 0.85 + back[0], z * c + side[1] * 0.85 + back[1]
        p.data["furniture"].append(("bedside", lx, lz, yaw))
        if rng.random() < 0.7:
            p.lamp(lx, 0.98, lz, (0.9, 0.62, 0.32), 4.5)
            p.data["furniture"].append(("shade", lx, lz, yaw))
        p.data["furniture"].append(("picture", x * c + dx * 1.5 * c, z * c + dz * 1.5 * c, yaw))

    def _lobby(self, p, rng):
        c = p.world.cell
        x0, z0, x1, z1 = LOBBY
        mx, mz = (x0 + x1) / 2 * c, (z0 + z1) / 2 * c
        p.data["furniture"].append(("chandelier", mx, mz, 0.0))
        for k in range(6):
            a = k * math.pi / 3
            p.lamp(mx + 0.8 * math.cos(a), 3.4, mz + 0.8 * math.sin(a), (1.3, 0.97, 0.56), 11.0)
        self.floor_mark(p, "rug", mx, mz, 6.6)
        for i, j in ((x0 + 1, z0 + 1), (x1 - 2, z0 + 1), (x0 + 1, z1 - 2), (x1 - 2, z1 - 2), (x0 + 7, z0 + 4),
                     (x1 - 8, z1 - 5)):
            if p.what[i, j] == OPEN and not any(q[0] - 1 <= i < q[2] + 1 and q[1] - 1 <= j < q[3] + 1
                                                for q in p.data["ways"]):
                p.low[i, j] = True
                p.data["palms"].append((*p.middle(i, j), float(rng.uniform(0, 6)), float(rng.uniform(1.7, 2.3))))
        for i, j, yaw in ((x0 + 8, z0 + 11, math.pi / 2), (x1 - 9, z0 + 11, -math.pi / 2), (x0 + 11, z0 + 8, 0.0)):
            if p.block(i, j):
                p.data["furniture"].append(("chair", *p.middle(i, j), yaw))
        for x, z, dx, dz in p.walls(1, 4.0):             # brackets on its walls, and pictures between them
            g = (x if dz else z) % 6
            if g == 1:
                a, b = p.middle(x, z)
                p.data["furniture"].append(("bracket", a + dx * c / 2, b + dz * c / 2, math.atan2(-dx, -dz)))
                p.lamp(a + dx * 0.05, 2.2, b + dz * 0.05, (0.7, 0.49, 0.26), 5.0)
            elif g == 4:
                a, b = p.middle(x, z)
                p.data["furniture"].append(("painting", a + dx * c / 2, b + dz * c / 2, math.atan2(-dx, -dz)))

    def fixture(self, p, rng, what, x, z, dx, dz):
        # against the lobby's own wall, where there's room before it
        if p.data["lobby"] and what in ("front", "bell"):
            ahead = lambda w: all(p.free(w[0] - w[2] * k, w[1] - w[3] * k) for k in range(6))
            spots = [w for w in p.walls(1, 4.0) if ahead(w)] or p.walls(1, 4.0)
            if spots:
                x, z, dx, dz = spots[int(rng.integers(len(spots)))]
        s = super().fixture(p, rng, what, x, z, dx, dz)
        if what == "bell":
            for k in (-1, 0, 1):
                p.low[x + k * abs(dz), z + k * abs(dx)] = True
        here = np.array(p.middle(x, z))
        near = lambda q: math.hypot(q[1] - here[0], q[2] - here[1]) < 1.6 and q[0] in ("painting", "bracket")
        p.data["furniture"] = [q for q in p.data["furniture"] if not near(q)]
        for q in p.data["palms"]:
            if math.hypot(q[0] - here[0], q[1] - here[1]) < 2.6:
                p.low[int(q[0] / p.world.cell), int(q[1] / p.world.cell)] = False
        p.data["palms"] = [q for q in p.data["palms"] if math.hypot(q[0] - here[0], q[1] - here[1]) >= 2.6]
        return s

    # -- to be seen ---------------------------------------------------------------------------------------------------
    def wall(self, p, s, run):
        if run["sort"] == "drop":
            self.band(s, run, 0, None, "cream", 0.0)
            return
        if run["y1"] > 4.0:                              # a lobby's
            self.band(s, run, 0.0, 1.0, "dark_wood", 0.02, (1.9, 1.7, 1.5))
            self.band(s, run, 1.0, None, "cream", 0.0, (0.9, 0.82, 0.66))
            self.band(s, run, 4.05, 4.45, "painted", 0.03)
            self.band(s, run, 0.98, 1.06, "gilt", 0.035)
            return
        self.band(s, run, 0.0, None, "cream", 0.0)
        self.band(s, run, 0.0, 0.25, "moulding", 0.022)
        self.band(s, run, 2.86, None, "moulding", 0.05)
        c = p.world.cell
        if run["long"] < 2.4 * c or run["sort"] != "wall":
            return
        ux, uz = run["nz"], -run["nx"]
        m0 = facing((run["x"], 0, run["z"]), run["nx"], run["nz"])
        taken = [p.middle(x, z) for x, z, dx, dz, *_ in p.data["doors"]] + \
            [p.middle(*q["cell"]) for q in p.spots if "cell" in q]
        n = max(1, round(run["long"] / (2.0 * c)))
        for k in range(n):                               # panels of red silk, but where there's a door
            t = (k + 0.5) * run["long"] / n
            x, z = run["x"] + ux * t, run["z"] + uz * t
            if any(abs((q[0] - x) * ux + (q[1] - z) * uz) < 1.05
                   and abs((q[0] - x) * run["nx"] + (q[1] - z) * run["nz"]) < c
                   for q in taken):
                continue
            wide = min(0.92, run["long"] / n - 0.22)
            m = m0 @ place((t, 0, 0))
            things.on(s, m, 0, 1.42, 0.010, wide, 1.80, "red_silk", fit=False)
            for a, b, u, v in ((0, 0.51, wide + 0.05, 0.05), (0, 2.33, wide + 0.05, 0.05),
                               (-wide / 2, 1.42, 0.05, 1.86),
                               (wide / 2, 1.42, 0.05, 1.86)):
                s.box((a, b, 0.012), (u, v, 0.024), "cream", CREAM, matrix=m, faces="lrudf")

    def dress(self, p, s, soft):
        super().dress(p, s, soft)
        c, y = p.world.cell, self.height
        for x, z, axis, state in p.data["bowls"]:
            glow = 0.0 if state == "dead" else 2.3
            half = BAY * c / 2
            for k in (-1, 1):                            # the beams to either side of it, and the moulding inside them
                size = (0.36, 0.34, WIDE * c) if axis == 0 else (WIDE * c, 0.34, 0.36)
                at = (x + k * half, y - 0.17, z) if axis == 0 else (x, y - 0.17, z + k * half)
                s.box(at, size, "cream", (0.45, 0.42, 0.36), faces="lrdbf")
                a, b = half - 0.18, WIDE * c / 2
                if axis:
                    a, b = b, a
                s.box((x + k * (a - 0.12), y - 0.09, z), (0.24, 0.18, 2 * b), "moulding", faces="lrd")
                s.box((x, y - 0.09, z + k * (b - 0.12)), (2 * a, 0.18, 0.24), "moulding", faces="dbf")
            s.sort = FLICKER if state == "wink" else PLAIN
            m = place((x, y - 0.34, z))
            s.lathe([(0.0, -0.15), (0.10, -0.14), (0.20, -0.09), (0.25, 0.0)], "lamp", 14, m,
                    (1.0, 0.86, 0.60) if glow else (0.28, 0.25, 0.20), glow)
            s.sort = PLAIN
            s.lathe([(0.25, -0.015), (0.268, -0.015), (0.268, 0.02), (0.25, 0.02)], "gilt", 14, m)
            for k in range(3):
                a = k * 2 * math.pi / 3
                s.tube((x + 0.25 * math.cos(a), y - 0.33, z + 0.25 * math.sin(a)), (x, y, z), 0.008, "gilt", 5)
            if glow:
                soft.halo((x, y - 0.42, z), 1.15, (1.0, 0.75, 0.42), 0.26, HALO_FLICKER if state == "wink" else HALO)
        for x, z, dx, dz, _, number in p.data["doors"]:
            mx, mz = p.middle(x, z)
            m = facing((mx + dx * c / 2, 0.0, mz + dz * c / 2), -dx, -dz)
            things.on(s, m, 0, 1.05, 0.026, 0.96, 2.10, "hotel_door")
            for a, b, u, v in ((-0.53, 1.09, 0.10, 2.18), (0.53, 1.09, 0.10, 2.18), (0, 2.18, 1.16, 0.12)):
                s.box((a, b, 0.03), (u, v, 0.07), "dark_wood", (1.5, 1.4, 1.3), matrix=m, faces="lrudf")
            s.ball((0.38, 1.0, 0.075), 0.034, "gilt", rows=7, sides=12, matrix=m)
            s.box((0, 1.62, 0.03), (0.20, 0.10, 0.012), "gilt", matrix=m, faces="lrudf")
            figures(s, m, number, 1.62, 0.038)
        for kind, x, z, yaw in p.data["furniture"]:
            FURNITURE[kind](s, soft, place((x, 0, z), yaw))
        for x, z, turn, tall in p.data["palms"]:
            _palm(s, soft, x, z, turn, tall)
        if p.data["lobby"]:
            self._beams(p, s)

    def _beams(self, p, s):
        c, y = p.world.cell, self.tall
        x0, z0, x1, z1 = (q * c for q in LOBBY)
        for x in (LOBBY[0] + 6, LOBBY[2] - 6):
            s.box((x * c, y - 0.24, (z0 + z1) / 2), (0.55, 0.48, z1 - z0), "painted", faces="lrd")
        for z in (LOBBY[1] + 6, LOBBY[3] - 6):
            s.box(((x0 + x1) / 2, y - 0.24, z * c), (x1 - x0, 0.48, 0.55), "painted", faces="dbf")
        for x in np.arange(x0 + 0.6, x1, 0.95):
            s.box((x, y - 0.09, (z0 + z1) / 2), (0.16, 0.18, z1 - z0), "dark_wood", (2.6, 2.0, 1.5), faces="lrd")
        # red marble round the pillars, with gilt at their heads and feet
        for x in (LOBBY[0] + 5, LOBBY[2] - 7):
            for z in (LOBBY[1] + 5, LOBBY[3] - 7):
                a, b, w = (x + 1) * c, (z + 1) * c, 2 * c
                s.box((a, 2.25, b), (w + 0.03, 4.5, w + 0.03), "marble", faces="lrfb")
                for h, out, high in ((0.12, 0.16, 0.24), (0.27, 0.10, 0.06), (4.10, 0.10, 0.08), (4.30, 0.20, 0.30)):
                    s.box((a, h, b), (w + out, high, w + out), "gilt" if high < 0.24 or h > 4 else "dark_wood",
                          faces="lrudfb")
                for i in (-1, 1):
                    for j in (-1, 1):
                        s.tube((a + i * w / 2, 0.24, b + j * w / 2), (a + i * w / 2, 4.2, b + j * w / 2), 0.035,
                               "gilt", 7)


SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc",
            "8": "abcdefg", "9": "abcdfg"}


def figures(s, m, number, y, z, high=0.066):
    """A number on a door, its strokes cut like a stencil's."""
    w, t = high * 0.5, high * 0.13
    parts = {"a": (0, high / 2, w, t), "g": (0, 0, w, t), "d": (0, -high / 2, w, t),
             "b": (w / 2, high / 4, t, high / 2),
             "c": (w / 2, -high / 4, t, high / 2), "f": (-w / 2, high / 4, t, high / 2),
             "e": (-w / 2, -high / 4, t, high / 2)}
    text = str(number)
    for i, ch in enumerate(text):
        at = (i - (len(text) - 1) / 2) * high * 0.82
        for k in SEGMENTS[ch]:
            a, b, u, v = parts[k]
            things.on(s, m, at + a, y + b, z, u, v, "plain", (0.03, 0.02, 0.02))


def _bed(s, soft, m):
    s.box((0, 0.22, 0.0), (1.50, 0.24, 1.76), "dark_wood", (1.5, 1.4, 1.3), matrix=m)
    s.box((0, 0.42, 0.0), (1.46, 0.20, 1.72), "cloth", (0.62, 0.58, 0.50), matrix=m)
    s.box((0, 0.46, 0.22), (1.54, 0.17, 1.32), "red_silk", matrix=m)
    for x in (-0.36, 0.36):
        s.ball(m[:3, :3] @ (x, 0.57, -0.64) + m[:3, 3], 0.30, "cloth", (0.72, 0.68, 0.60), squash=(1.0, 0.30, 0.62))
    s.box((0, 0.70, -0.86), (1.60, 1.20, 0.07), "dark_wood", (1.5, 1.4, 1.3), matrix=m)


def _bedside(s, soft, m):
    s.box((0, 0.30, 0), (0.44, 0.60, 0.40), "dark_wood", (1.5, 1.4, 1.3), matrix=m)
    s.tube(m[:3, 3] + (0, 0.60, 0), m[:3, 3] + (0, 0.86, 0), 0.03, "gilt", 8)


def _shade(s, soft, m):
    at = m[:3, 3]
    s.lathe([(0.17, 0.0), (0.10, 0.22)], "lamp", 14, place(at + (0, 0.80, 0)), (1.0, 0.66, 0.34), 1.2)
    soft.halo(at + (0, 0.92, 0), 0.7, (1.0, 0.65, 0.3), 0.25)


def _hung(s, soft, m, high=1.75, wide=0.95):
    things.on(s, m, 0, high, 0.034, wide, wide * 0.78, "painting")
    s.box((0, high, 0.015), (wide, wide * 0.78, 0.034), "gilt", matrix=m, faces="lrud")


def _bracket(s, soft, m):
    s.tube(m[:3, :3] @ (0, 2.0, 0.0) + m[:3, 3], m[:3, :3] @ (0, 2.0, 0.13) + m[:3, 3], 0.014, "gilt", 7)
    s.tube(m[:3, :3] @ (0, 1.96, 0.13) + m[:3, 3], m[:3, :3] @ (0, 2.09, 0.13) + m[:3, 3], 0.022, "gilt", 8)
    s.lathe([(0.10, 0.0), (0.065, 0.17)], "lamp", 12, m @ place((0, 2.10, 0.13)), (1.0, 0.70, 0.38), 1.6)
    soft.halo(m[:3, :3] @ (0, 2.18, 0.2) + m[:3, 3], 0.8, (1.0, 0.7, 0.35), 0.26)


def _chair(s, soft, m):
    """An armchair in buttoned cloth."""
    cloth = (0.62, 0.50, 0.30)
    s.box((0, 0.32, 0.02), (0.62, 0.22, 0.60), "cloth", cloth, matrix=m)
    s.ball((0, 0.44, 0.04), 0.33, "cloth", cloth, squash=(0.95, 0.30, 0.95), matrix=m)
    s.box((0, 0.74, -0.27), (0.66, 0.78, 0.13), "red_silk", matrix=m)
    s.lathe([(0.0, -0.09), (0.33, -0.09), (0.33, 0.05), (0.0, 0.05)], "red_silk", 16,
            m @ place((0, 1.10, -0.29), 0, math.pi / 2))
    for x in (-0.36, 0.36):
        s.box((x, 0.46, 0.0), (0.12, 0.36, 0.60), "cloth", cloth, matrix=m)
        s.tube(m[:3, :3] @ (x, 0.65, -0.28) + m[:3, 3], m[:3, :3] @ (x, 0.65, 0.33) + m[:3, 3], 0.075, "cloth", 9,
               cloth, caps=True)
        for z in (-0.26, 0.26):
            s.tube(m[:3, :3] @ (x * 0.85, 0.0, z) + m[:3, 3], m[:3, :3] @ (x * 0.85, 0.22, z) + m[:3, 3], 0.018,
                   "dark_wood", 6,
                   (1.6, 1.5, 1.4), r2=0.03)


def _chandelier(s, soft, m):
    at = m[:3, 3] + (0, 3.15, 0)
    s.tube(at + (0, 0.5, 0), at + (0, 1.85, 0), 0.012, "gilt", 6)
    s.lathe([(0, -0.25), (0.05, -0.2), (0.11, -0.05), (0.04, 0.1), (0.07, 0.3), (0.03, 0.55)], "gilt", 12, place(at))
    for r, h, n in ((0.85, 0.0, 10), (0.48, 0.34, 6)):
        s.pipe([at + (r * math.sin(k * math.pi / 12), h, r * math.cos(k * math.pi / 12)) for k in range(25)], 0.018,
               "gilt", 6)
        for k in range(n):
            a = k * 2 * math.pi / n
            q = at + (r * math.sin(a), h, r * math.cos(a))
            s.tube(at + (0, h - 0.10, 0), q, 0.010, "gilt", 5)
            s.tube(q, q + (0, 0.11, 0), 0.014, "plain", 6, (0.85, 0.80, 0.66))
            s.ball(q + (0, 0.14, 0), 0.020, "lamp", (1.0, 0.78, 0.45), 6.0, (1, 1.7, 1), 5, 7)
            soft.halo(q + (0, 0.14, 0), 0.36, (1.0, 0.72, 0.36), 0.42)
    soft.halo(at, 2.4, (1.0, 0.72, 0.36), 0.16)


FURNITURE = {"bed": _bed, "bedside": _bedside, "shade": _shade, "picture": _hung, "painting": lambda s, soft, m: _hung(
    s, soft, m, 2.35, 1.5), "bracket": _bracket, "chair": _chair, "chandelier": _chandelier}


def _palm(s, soft, x, z, turn, tall):
    s.lathe([(0.17, 0.0), (0.24, 0.42), (0.25, 0.46), (0.21, 0.46), (0.20, 0.40), (0.0, 0.40)], "dark_wood", 10,
            place((x, 0, z)),
            (2.0, 1.8, 1.6))
    for k in range(4):
        a = turn + k * 1.7
        top = np.array((x + 0.12 * math.sin(a), tall * (0.62 + 0.13 * k), z + 0.12 * math.cos(a)))
        s.tube((x, 0.4, z), top, 0.016, "dark_wood", 5, (3.0, 3.2, 1.6))
        for i in range(5):                               # five leaves from each stem, hanging over
            b = a + i * 2 * math.pi / 5 + 0.3 * k
            m = place(top, b, 0.55 + 0.18 * (i % 3))
            v = m[:3, :3] @ (0, 0.0, 0.95)
            u = m[:3, :3] @ (0.52, 0, 0)
            s.quad(top - u / 2, u, v, "leaf", LEAFY, fit=True)


LEVELS = [Hotel]
