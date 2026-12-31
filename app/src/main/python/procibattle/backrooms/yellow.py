"""Level 0: yellow rooms. Damp carpet, patterned paper, square lamps that hum, and no end to it."""
from ..noise import rng_for
from .levels import Level
from .shape import FLICKER, HALO, HALO_FLICKER, PLAIN, place
from .surfaces import COMMON
from .world import GHOST, N, OPEN, WALL

HALL = 6.6                              # metres: how high the great halls are
AREA, WIDE, LONG = 7, 2, 3              # there's one, or none, in every so many chunks each way; its size in chunks
PILLARS = (11, 21, 31, 47, 57)          # cells from its west side: where they stand, two by two, every 8 along it
ROWS = {36: 0.06, 42: 0.06, 26: 0.45, 52: 0.45}          # and its lamps: how many of each row are dead


def hall(seed, cx, cz):
    """Which chunk of a great hall that one is (0 or 1 across, 0 to 2 along), or None."""
    a, b = cx // AREA, cz // AREA
    rng = rng_for("backrooms-hall", seed, a, b)
    if rng.random() > 0.62:
        return None
    x = cx - a * AREA - int(rng.integers(1, AREA - WIDE))
    z = cz - b * AREA - int(rng.integers(1, AREA - LONG))
    return (x, z) if 0 <= x < WIDE and 0 <= z < LONG and max(abs(cx - x), abs(cz - z)) > 1 else None


class Yellow(Level):
    name, number, title = "yellow", 0, "The yellow rooms"
    about = "Yellow paper, damp carpet and lamps that hum. One of its walls isn't a wall."
    first = "The lamps hum. The carpet squelches. It goes on in every direction."
    looks = COMMON + ["wallpaper", "wallpaper_wrong", "carpet", "ceiling_tile", "lamp_panel", "skirting"]
    height, tall, slices = 2.7, HALL, 7
    bands = [(0.0, None, "wallpaper", 0.0), (0.0, 0.11, "skirting", 0.012), (2.64, None, "skirting", 0.016)]
    floor_look, ceiling_look = "carpet", "ceiling_tile"
    lamp = (3.0, 2.70, 1.72)
    ambient = (0.030, 0.026, 0.012)
    fog, fog_far = (0.16, 0.135, 0.062), 36.0
    step, hum, hum_volume = "footstep_carpet", "hum_lamps", 0.34
    lurker = "hushabout"
    exits = "ghost"
    exit_words = "The paper gives like a curtain, and you go through the wall."

    def edge(self, e, rng):
        here = hall(e.seed, e.cx, e.cz)
        there = hall(e.seed, e.cx - (e.axis == 0), e.cz - (e.axis == 1))
        if here and there:
            e.open[1:], e.top[:] = True, HALL            # (the pillars stand over the lines between its chunks)
            if e.axis == 0:
                e.open[[7, 8, 15, 16, 23, 24, N - 1]] = False
            else:
                for x in PILLARS:
                    for i in (x, x + 1):
                        if i // N == here[0]:
                            e.open[i % N] = False
            return
        if here or there:                                # low, dark ways in at the foot of its walls
            for at in rng.permutation([2, 9, 16, 23])[:int(rng.integers(2, 4))]:
                e.open[at:at + int(rng.integers(3, 7))] = True
            e.top[:] = 2.2
            return
        if rng.random() < 0.45:                          # wide open, but for a pillar now and then
            e.open[1:] = True
            for at in range(8, N, 8):
                if rng.random() < 0.6:
                    e.open[at:at + 2] = False
        else:                                            # a wall with gaps in it
            for _ in range(int(rng.integers(2, 5))):
                at, wide = int(rng.integers(1, N - 6)), int(rng.choice([1, 2, 3, 5, 8]))
                e.open[at:at + wide] = True

    def lay(self, p, rng):
        p.data["hall"] = at = hall(p.world.seed + p.recipe["shift"], p.cx, p.cz)
        if at is not None:
            p.data["style"], p.top[:] = "hall", HALL
            for x in PILLARS:
                for z in range(-1, N, 8):
                    p.fill(x - at[0] * N, z, x - at[0] * N + 2, z + 2)
            return
        style = p.data["style"] = str(rng.choice(["pillars", "rooms", "blocks", "narrow"], p=[0.30, 0.32, 0.26, 0.12]))
        w = p.what
        if style == "pillars":
            step, wide = (8, 2) if rng.random() < 0.6 else (8, 1)
            for x in range(4, N, step):
                for z in range(4, N, step):
                    if rng.random() < 0.88:
                        p.fill(x, z, x + wide, z + wide)
            for _ in range(int(rng.integers(0, 3))):     # and a wall or two standing about
                self._wall(p, rng, int(rng.integers(5, 14)))
        elif style == "rooms":
            todo = [(0, 0, N, N)]
            while todo:
                x0, z0, x1, z1 = todo.pop()
                along = x1 - x0 > z1 - z0 if x1 - x0 != z1 - z0 else rng.random() < 0.5
                long = x1 - x0 if along else z1 - z0
                if long < 13 or long < 20 and rng.random() < 0.3:
                    continue
                cut = int(rng.integers(5, long - 5))
                if along:
                    p.fill(x0 + cut, z0, x0 + cut + 1, z1)
                    todo += [(x0, z0, x0 + cut, z1), (x0 + cut + 1, z0, x1, z1)]
                else:
                    p.fill(x0, z0 + cut, x1, z0 + cut + 1)
                    todo += [(x0, z0, x1, z0 + cut), (x0, z0 + cut + 1, x1, z1)]
                lo, hi = (z0, z1) if along else (x0, x1)
                for _ in range(1 + int(rng.random() < 0.5)):
                    wide = int(rng.choice([1, 2, 2, 4, 6]))
                    at = int(rng.integers(lo + 1, max(lo + 2, hi - wide - 1)))
                    if along:
                        w[x0 + cut, at:at + wide] = OPEN
                    else:
                        w[at:at + wide, z0 + cut] = OPEN
        elif style == "blocks":
            for _ in range(int(rng.integers(9, 15))):
                a, b = int(rng.integers(1, 7)), int(rng.choice([1, 1, 2, 3]))
                a, b = (a, b) if rng.random() < 0.5 else (b, a)
                x, z = int(rng.integers(2, N - 7)), int(rng.integers(2, N - 7))
                p.fill(x, z, x + a, z + b)
        else:                                            # ways hardly wider than you are
            for x in range(3, N, 4):
                p.fill(x, 0, x + 1, N)
                for z in rng.integers(1, N - 3, 3):
                    w[x, z:z + 2] = OPEN
            for z in rng.integers(4, N - 3, 5):
                x = int(rng.integers(0, N // 4)) * 4
                p.fill(x, z, x + 3, z + 1)

    def _hall(self, p, rng):
        """Two rows of lamps down the middle of it, and one along each side; and one folding chair."""
        ax, az = p.data["hall"]
        for x, dead in ROWS.items():
            if x // N != ax:
                continue
            for z in range(3, N, 4 if dead < 0.1 else 8):
                r = rng.random()
                state = "dead" if r < dead else "wink" if r > 0.96 else "on"
                p.data["panels"].append((x % N, z, state))
                if state != "dead":
                    a, b = p.middle(x % N, z)
                    c = p.world.cell / 2
                    p.lamp(a + c, HALL - 0.08, b + c, tuple(1.35 * q for q in self.lamp), 11.5, float(state == "wink"))
        if (ax, az) == (1, 1) and p.block(8, 18):
            p.data["chair"] = (*p.middle(8, 18), float(rng.uniform(-0.5, 0.5)))

    @staticmethod
    def _wall(p, rng, long):
        x, z = int(rng.integers(3, N - 4)), int(rng.integers(3, N - 4))
        if rng.random() < 0.5:
            p.fill(x, z, min(N - 2, x + long), z + 1)
        else:
            p.fill(x, z, x + 1, min(N - 2, z + long))

    def furnish(self, p, rng):
        dark = rng.random() < 0.10                       # now and then a stretch where hardly one's left
        p.data["panels"] = []
        if p.data["hall"] is not None:
            self._hall(p, rng)
        for x in range(2, N, 4) if p.data["hall"] is None else ():
            for z in range(2, N, 8):
                z += 4 * ((x // 4) % 2)
                a, b = p.middle(x, z)
                a, b = a + p.world.cell / 2, b + p.world.cell / 2
                if (p.what[x:x + 2, z:z + 2] == WALL).any():
                    continue
                r = rng.random()
                state = "dead" if r < (0.75 if dark else 0.10) else "wink" if r < (0.90 if dark else 0.145) else "on"
                p.data["panels"].append((x, z, state))
                if state != "dead":
                    p.lamp(a, self.height - 0.08, b, self.lamp, 7.6, float(state == "wink"))
        super().furnish(p, rng)
        self.arrows(p, rng, 3)
        walls = p.walls(1)
        rng.shuffle(walls)
        for k, (x, z, dx, dz) in enumerate(walls[4:10]):
            r = rng.random()
            if r < 0.35:
                self.mark(p, "drips", x, z, dx, dz, 1.9, 1.3, 1.5)
            elif r < 0.45:
                self.mark(p, "scratches", x, z, dx, dz, 1.35, 0.7, 0.7)
        for _ in range(int(rng.integers(1, 5))):
            x, z = (int(q) for q in rng.integers(2, N - 3, 2))
            if (p.what[x - 1:x + 2, z - 1:z + 2] == OPEN).all():
                a, b = p.middle(x, z)
                self.floor_mark(p, "stain", a, b, rng.uniform(1.0, 1.75), rng.uniform(0, 6.3))
                if rng.random() < 0.30 and p.block(x, z):
                    p.spot("wet_sign", a, 0.0, b, rng.uniform(0, 6.3))

    def fixture(self, p, rng, what, x, z, dx, dz):
        s = super().fixture(p, rng, what, x, z, dx, dz)
        if what == "ghost":                              # paper hung upside down, with nothing behind it
            for k in (-1, 0, 1):
                i, j = x + dx + k * abs(dz), z + dz + k * abs(dx)
                if 0 < i < N and 0 < j < N and p.what[i, j] == WALL:
                    p.what[i, j] = GHOST
        return s

    def wall(self, p, s, run):
        for lo, hi, look, out in self.bands:
            if lo > 1.0:                                 # (that's the one under the ceiling, however high it is)
                lo = max(0.0, run["y1"] - run["y0"] - 0.06)
            elif run["sort"] == "drop" and out:
                continue
            self.band(s, run, lo, hi, "wallpaper_wrong" if run["ghost"] and look == "wallpaper" else look, out)

    def dress(self, p, s, soft):
        super().dress(p, s, soft)
        c = p.world.cell
        y = self.height if p.data["hall"] is None else HALL
        if "chair" in p.data:
            self._chair(s, *p.data["chair"])
        for x, z, state in p.data["panels"]:
            a, b, wide = x * c, z * c, 2 * c
            glow = {"on": 3.2, "wink": 3.2, "dead": 0.0}[state]
            s.sort = FLICKER if state == "wink" else PLAIN
            e = 0.05
            s.quad((a + e, y - 0.012, b + e), (wide - 2 * e, 0, 0), (0, 0, wide - 2 * e), "lamp_panel",
                   (1.0, 0.93, 0.68) if glow else (0.42, 0.38, 0.26), glow, fit=True)
            s.sort = PLAIN
            for u, v, wu, wv in ((a, b, wide, e), (a, b + wide - e, wide, e), (a, b, e, wide),
                                 (a + wide - e, b, e, wide)):
                s.box((u + wu / 2, y - 0.015, v + wv / 2), (wu, 0.03, wv), "metal", (0.75, 0.70, 0.52), faces="lrdbf")
            if glow:
                soft.halo((a + wide / 2, y - 0.12, b + wide / 2), 1.5, (1.0, 0.88, 0.56), 0.16,
                          HALO_FLICKER if state == "wink" else HALO)

    @staticmethod
    def _chair(s, x, z, yaw):
        m, green, steel = place((x, 0, z), yaw), (0.05, 0.20, 0.13), (0.34, 0.36, 0.33)
        s.box((0, 0.44, 0.0), (0.40, 0.03, 0.38), "metal", green, matrix=m)
        s.box((0, 0.76, -0.235), (0.40, 0.20, 0.025), "metal", green, matrix=m)
        at = lambda *p: m[:3, :3] @ p + m[:3, 3]
        for k in (-0.21, 0.21):
            s.tube(at(k, 0, 0.24), at(k, 0.88, -0.25), 0.012, "metal", 6, steel)
            s.tube(at(k * 0.9, 0, -0.26), at(k * 0.9, 0.44, 0.16), 0.012, "metal", 6, steel)
        for y, z0 in ((0.12, 0.17), (0.10, -0.165)):
            s.tube(at(-0.2, y, z0), at(0.2, y, z0), 0.009, "metal", 6, steel)


LEVELS = [Yellow]
__all__ = ["LEVELS", "Yellow"]
