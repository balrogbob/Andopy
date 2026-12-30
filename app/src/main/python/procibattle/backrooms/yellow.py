"""Level 0: yellow rooms. Damp carpet, patterned paper, square lamps that hum, and no end to it."""
from .levels import Level
from .shape import FLICKER, HALO, HALO_FLICKER, PLAIN
from .surfaces import COMMON
from .world import GHOST, N, OPEN, WALL


class Yellow(Level):
    name, number, title = "yellow", 0, "The yellow rooms"
    about = "Yellow paper, damp carpet and lamps that hum. One of its walls isn't a wall."
    first = "The lamps hum. The carpet squelches. It goes on in every direction."
    looks = COMMON + ["wallpaper", "wallpaper_wrong", "carpet", "ceiling_tile", "lamp_panel", "skirting"]
    height = tall = 2.7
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
        for x in range(2, N, 4):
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
            self.band(s, run, lo, hi, "wallpaper_wrong" if run["ghost"] and look == "wallpaper" else look, out)

    def dress(self, p, s, soft):
        super().dress(p, s, soft)
        c = p.world.cell
        y = self.height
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


LEVELS = [Yellow]
__all__ = ["LEVELS", "Yellow"]
