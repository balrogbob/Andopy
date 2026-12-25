"""Golf and minigolf: courses made from a seed, a ball that flies, bounces and rolls, the rules, and
players who plan their own shots. Nothing is drawn here.

    from procibattle import golf
    course = golf.course(seed=3, theme="links", holes=9)       # or golf.mini_course(seed=3, holes=9)
    r = golf.Round(course, [golf.Player("You"), golf.Player("Wren", "steady")])
    while r.state != "over":
        if r.state == "aim":                                    # r.player's turn, their ball at r.ball
            r.strike("iron7", power=0.8, aim=r.bearing(), error=0.0)      # or r.strike(**golf.plan(r))
        elif r.state == "card":
            r.next_hole()
        r.step(1 / 60)
        for e in r.pop_events():                                # ("bounce", "fairway", 4.1), ("holed", 3)...
            ...

A hole is in metres with its tee at the origin and the pin up +z, as in the golf kit. Its ground is a
grid of heights, the same triangles whether you draw them or roll a ball over them, and lie(x, z) says
what grows there. An aim is a heading in radians: 0 is up +z, and more turns toward +x (the left, seen from
the tee). error runs from -1 (pulled left) to 1 (pushed right).

Minigolf holes are lanes of 1.5 m cells with rails, blocks, posts, ramps, humps and things that move. The
kit's golf/minigolf models are built from the same MiniHole.
"""

import math
import random

import numpy as np

G = 9.81
TAU = 2 * math.pi
BALL = 0.0214                       # a ball's radius
CUP = 0.054                         # a cup's
KIND_CUP = 1.3                      # how much faster than a real one a ball may drop
CELL = 2.0                          # the ground's grid
FINE = 0.5                          # the grid of lies

# launch speed (m/s), launch angle (degrees), backspin (rpm), how far a mishit turns (degrees)
CLUBS = {"driver": (69.0, 11.5, 2600, 5.0), "wood3": (63.5, 12.5, 3500, 4.4), "hybrid": (58.5, 14.5, 4300, 3.9),
         "iron5": (53.5, 16.5, 5200, 3.5), "iron7": (48.0, 20.5, 6600, 3.1), "iron9": (42.5, 26.0, 8000, 2.7),
         "wedge": (37.5, 32.0, 8800, 2.4), "sand": (31.0, 42.0, 9200, 2.4), "putter": (0.0, 0.0, 0, 1.6)}
CLUB_NAMES = {"driver": "Driver", "wood3": "3 wood", "hybrid": "Hybrid", "iron5": "5 iron", "iron7": "7 iron",
              "iron9": "9 iron", "wedge": "Pitching wedge", "sand": "Sand wedge", "putter": "Putter"}
CLUB_MODEL = {"driver": "driver", "wood3": "driver", "hybrid": "driver", "iron5": "iron", "iron7": "iron",
              "iron9": "iron", "wedge": "wedge", "sand": "wedge", "putter": "putter"}

LIES = ["rough", "fairway", "green", "bunker", "water", "tee", "waste", "out"]
# bounce, how much speed along the ground a bounce keeps, how hard rolling is slowed (m/s2)
GROUND = {"rough": (0.30, 0.62, 4.5), "fairway": (0.42, 0.74, 1.7), "green": (0.34, 0.66, 0.62),
          "bunker": (0.08, 0.30, 16.0), "water": (0.0, 0.0, 30.0), "tee": (0.42, 0.74, 1.7),
          "waste": (0.34, 0.66, 3.4), "out": (0.30, 0.62, 4.5)}
# what a lie does to a full shot: speed kept with (driver and woods, irons and wedges), how much worse a mishit is
STRIKE = {"rough": (0.80, 0.90, 1.5), "fairway": (0.97, 1.0, 1.0), "green": (0.97, 1.0, 1.0), "tee": (1.0, 1.0, 1.0),
          "bunker": (0.45, 0.72, 1.6), "waste": (0.78, 0.90, 1.3), "out": (0.8, 0.9, 1.5), "water": (0.5, 0.5, 2.0)}
REACHES = (2.0, 5.0, 12.0, 25.0, 50.0)      # a putt at full power, in metres over a flat green

THEMES = {  # relief (m), tilt from tee to pin (m), wind (m/s), bunkers (by the green, by the fairway), water, trees
    "parkland": {"relief": 2.0, "tilt": 3.0, "wind": (0.0, 4.0), "bunkers": ((1, 3), (0, 2)), "water": 0.55,
                 "trees": 1.0},
    "links": {"relief": 3.0, "tilt": 2.0, "wind": (3.5, 9.0), "bunkers": ((2, 4), (2, 4)), "water": 0.15,
              "trees": 0.55},
    "desert": {"relief": 2.4, "tilt": 4.0, "wind": (0.0, 5.0), "bunkers": ((1, 3), (1, 2)), "water": 0.3,
               "trees": 0.6},
    "highland": {"relief": 4.5, "tilt": 14.0, "wind": (1.0, 6.0), "bunkers": ((1, 3), (0, 2)), "water": 0.4,
                 "trees": 1.1}}
THEME_NAMES = {"parkland": "Parkland", "links": "Links", "desert": "Desert", "highland": "Highland"}
# what grows beside the holes: asset, variant, height, the crown's radius and foot (as a share of the height), trunk,
# how often
GROWTH = {
    "parkland": [("forest/tree", "oak", 7.9, 4.0, 0.3, 0.35, 4), ("forest/tree", "birch", 12.5, 2.3, 0.3, 0.18, 3),
                 ("forest/tree", "maple", 7.3, 3.0, 0.3, 0.25, 4), ("forest/tree", "spruce", 15.6, 3.2, 0.12, 0.25, 2),
                 ("forest/bush", "round", 1.0, 0.8, 0.0, 0.0, 2)],
    "links": [("forest/bush", "bramble", 1.0, 1.4, 0.0, 0.0, 4), ("forest/bush", "flowering", 1.4, 1.1, 0.0, 0.0, 3),
              ("sail/plant", "beach_grass", 0.7, 0.0, 0.0, 0.0, 6),
              ("mountain/tree", "dwarf_pine", 1.6, 2.3, 0.1, 0.1, 1)],
    "desert": [("desert/cactus", "saguaro", 8.3, 0.0, 0.0, 0.4, 3), ("desert/plant", "joshua", 3.8, 1.3, 0.4, 0.2, 2),
               ("desert/tree", "mesquite", 4.3, 2.8, 0.35, 0.2, 2),
               ("desert/plant", "sagebrush", 0.9, 0.8, 0.0, 0.0, 5),
               ("desert/rock", "red_boulder", 1.7, 0.0, 0.0, 1.5, 1),
               ("desert/tree", "fan_palm", 13.9, 2.6, 0.75, 0.25, 1)],
    "highland": [("mountain/tree", "pine", 15.3, 3.6, 0.3, 0.3, 4), ("mountain/tree", "fir", 11.2, 3.0, 0.1, 0.25, 4),
                 ("mountain/tree", "larch", 11.1, 2.5, 0.2, 0.2, 2),
                 ("mountain/rock", "boulder", 2.6, 0.0, 0.0, 1.8, 1),
                 ("forest/bush", "juniper", 0.8, 0.9, 0.0, 0.0, 2)]}


def heading(ax, az, bx, bz):
    return math.atan2(bx - ax, bz - az)


def _smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


# --------------------------------------------------------------------------- a course's holes

class Blob:
    """A rounded shape: an ellipse whose edge wanders. d(x, z) is about how far outside it is (inside: less
    than 0), for arrays or numbers."""

    def __init__(self, x, z, rx, rz, turn=0.0, rng=None, wobble=0.12):
        self.x, self.z, self.rx, self.rz, self.turn = x, z, rx, rz, turn
        self.waves = [(k, rng.uniform(0.3, 1.0) * wobble / (k - 1), rng.uniform(0, TAU)) for k in (2, 3, 4)] if rng \
            else []

    def d(self, x, z):
        c, s = math.cos(self.turn), math.sin(self.turn)
        dx, dz = np.asarray(x) - self.x, np.asarray(z) - self.z
        u, v = (dx * c + dz * s) / self.rx, (-dx * s + dz * c) / self.rz
        q = np.hypot(u, v)
        a = np.arctan2(v, u)
        edge = 1.0
        for k, amp, ph in self.waves:
            edge = edge + amp * np.cos(k * a + ph)
        return (q - edge) * min(self.rx, self.rz)


def _chaikin(pts, times=2):
    for _ in range(times):
        out = [pts[0]]
        for (ax, az), (bx, bz) in zip(pts, pts[1:]):
            out += [(ax * 0.75 + bx * 0.25, az * 0.75 + bz * 0.25), (ax * 0.25 + bx * 0.75, az * 0.25 + bz * 0.75)]
        pts = out + [pts[-1]]
    return pts


class Hole:
    """One hole of a course. par, length, line [(x, z)] (tee to pin), pin, green, bunkers, waters
    [(Blob, level)], trees [{x, z, asset, variant, height, crown, foot, trunk, size, yaw}], wind (x, z) and
    bounds (x0, z0, x1, z1), past which a ball is out."""

    mini = False

    def __init__(self, seed=0, par=4, theme="parkland", number=1):
        rng = self.rng = random.Random(f"golf {seed} {par} {theme} {number}")
        look = THEMES[theme]
        self.seed, self.par, self.theme, self.number = seed, par, theme, number
        self.length = {3: rng.uniform(115, 185), 4: rng.uniform(290, 390), 5: rng.uniform(440, 510)}[par]
        self.line = self._line(rng)
        self.pin_line = self.line[-1]
        seg = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(self.line, self.line[1:])]
        self.along = [sum(seg[:k]) for k in range(len(seg) + 1)]
        self.length = self.along[-1]
        gx, gz = self.line[-1]
        gr = rng.uniform(9.5, 13.5)
        self.green = Blob(gx, gz, gr * rng.uniform(1.0, 1.25), gr, rng.uniform(0, math.pi), rng)
        self.green_radius = gr
        a, k = rng.uniform(0, TAU), rng.uniform(0.0, 0.5) * gr
        self.pin = (gx + math.cos(a) * k, gz + math.sin(a) * k)
        self.fair = {3: (self.length - 42.0, self.length - 4), 4: (0.33 * self.length, self.length - 4),
                     5: (0.24 * self.length, self.length - 4)}[par]
        self.wide = rng.uniform(13, 17) * (1.15 if theme == "links" else 1.0), rng.uniform(0, TAU)
        self.waters, self.bunkers = [], []
        self._hazards(rng, look)
        xs, zs = [p[0] for p in self.line], [p[1] for p in self.line]
        self.bounds = (min(xs) - 48.0, min(zs) - 22.0, max(xs) + 48.0, max(zs) + 34.0)
        self.margin = 36.0                                  # ground drawn past the bounds
        speed, a = rng.uniform(*look["wind"]), rng.uniform(0, TAU)
        self.wind = (math.sin(a) * speed, math.cos(a) * speed)
        self._ground(rng, look)
        self._lies()
        self._plant(rng, look)

    # -- laying it out

    def _line(self, rng):
        L = self.length
        if self.par == 3:
            a = rng.uniform(-0.12, 0.12)
            return [(0.0, 0.0), (math.sin(a) * L * 0.5, math.cos(a) * L * 0.5), (math.sin(a) * L, math.cos(a) * L)]
        turns = [rng.choice((-1, 1)) * math.radians(rng.uniform(18, 48)) if rng.random() < 0.6
                 else math.radians(rng.uniform(-10, 10))]
        parts = [0.6, 0.4]
        if self.par == 5:
            turns.append(-turns[0] * rng.uniform(0.3, 0.9) if rng.random() < 0.6
                         else math.radians(rng.uniform(-15, 15)))
            parts = [0.42, 0.34, 0.24]
        a = -turns[0] * 0.35
        pts = [(0.0, 0.0)]
        for k, p in enumerate(parts):
            x, z = pts[-1]
            pts.append((x + math.sin(a) * L * p, z + math.cos(a) * L * p))
            if k < len(turns):
                a += turns[k]
        return _chaikin(pts, 3)

    def at(self, s):
        """The centre line's point `s` metres from the tee, and its heading."""
        s = min(max(s, 0.0), self.length)
        for k in range(len(self.line) - 1):
            if s <= self.along[k + 1] or k == len(self.line) - 2:
                (ax, az), (bx, bz) = self.line[k], self.line[k + 1]
                t = (s - self.along[k]) / max(1e-6, self.along[k + 1] - self.along[k])
                return ax + (bx - ax) * t, az + (bz - az) * t, heading(ax, az, bx, bz)

    def off_line(self, x, z):
        """(how far along the centre line, how far to its side) for points."""
        x, z = np.asarray(x, dtype=float), np.asarray(z, dtype=float)
        best, where = np.full(np.broadcast(x, z).shape, 1e9), np.zeros(np.broadcast(x, z).shape)
        for k in range(len(self.line) - 1):
            (ax, az), (bx, bz) = self.line[k], self.line[k + 1]
            ln = self.along[k + 1] - self.along[k]
            t = np.clip(((x - ax) * (bx - ax) + (z - az) * (bz - az)) / (ln * ln), 0, 1)
            d = np.hypot(x - ax - (bx - ax) * t, z - az - (bz - az) * t)
            near = d < best
            best, where = np.where(near, d, best), np.where(near, self.along[k] + t * ln, where)
        return where, best

    def _side(self, s, side, off):
        x, z, a = self.at(s)
        return x - math.cos(a) * side * off, z + math.sin(a) * side * off

    def _hazards(self, rng, look):
        gx, gz = self.line[-1]
        gr = max(self.green.rx, self.green.rz)
        L, par = self.length, self.par
        if rng.random() < look["water"]:
            kind = rng.choice(("front", "side", "side") if par == 3 else ("beside", "beside", "across", "side"))
            if kind == "front":
                x, z = self._side(L - gr - 24, 0, 0)
                b = Blob(x, z, rng.uniform(26, 34), rng.uniform(10, 13), -self.at(L)[2], rng, 0.08)
            elif kind == "across":
                s = rng.uniform(0.55, 0.62) * L if par == 4 else rng.uniform(0.66, 0.72) * L
                x, z = self._side(s, 0, 0)
                b = Blob(x, z, rng.uniform(34, 42), rng.uniform(6, 8), -self.at(s)[2], rng, 0.08)
            elif kind == "beside":
                s = rng.uniform(0.45, 0.7) * L
                x, z = self._side(s, rng.choice((-1, 1)), rng.uniform(27, 32))
                b = Blob(x, z, rng.uniform(11, 15), rng.uniform(24, 38), -self.at(s)[2], rng, 0.1)
            else:
                x, z = self._side(L - rng.uniform(0, 8), rng.choice((-1, 1)), gr + 19)
                b = Blob(x, z, rng.uniform(11, 14), rng.uniform(16, 24), -self.at(L)[2], rng, 0.1)
            self.waters.append([b, 0.0])
        near, far = look["bunkers"]
        spots = []
        for _ in range(rng.randint(*near)):
            a = rng.uniform(0, TAU)
            spots.append((gx + math.cos(a) * (gr + 5.5), gz + math.sin(a) * (gr + 5.5), rng.uniform(3.2, 5.0),
                          rng.uniform(2.6, 3.4), a + math.pi / 2))
        if par > 3:
            for _ in range(rng.randint(*far)):
                s = rng.choice([rng.uniform(185, 235), rng.uniform(0.6, 0.85) * L])
                x, z = self._side(min(s, L - 35), rng.choice((-1, 1)), rng.uniform(11, 17))
                spots.append((x, z, rng.uniform(4, 6), rng.uniform(5, 8), rng.uniform(0, math.pi)))
        for x, z, rx, rz, turn in spots:
            if all(b.d(x, z) > max(rx, rz) + 2 for b, _ in self.waters) and self.green.d(x, z) > min(rx, rz) + 0.5 \
                    and all(math.hypot(x - o.x, z - o.z) > max(rx, rz) + max(o.rx, o.rz) for o in self.bunkers):
                self.bunkers.append(Blob(x, z, rx, rz, turn, rng, 0.14))

    def fairway(self, x, z):
        """About how far outside the fairway (inside: less than 0)."""
        s, d = self.off_line(x, z)
        w, ph = self.wide
        half = w + 2.5 * np.sin(s * 0.035 + ph)
        lo, hi = self.fair
        over = np.maximum(np.maximum(lo - 6 + half - s, s - hi - 6 + half), 0.0)       # its ends are round
        return np.hypot(d, over) - half

    def _ground(self, rng, look):
        x0, z0, x1, z1 = self.bounds
        m = self.margin
        self.x0, self.z0 = x0 - m, z0 - m
        self.nx, self.nz = int((x1 - x0 + 2 * m) / CELL) + 2, int((z1 - z0 + 2 * m) / CELL) + 2
        X, Z = np.meshgrid(self.x0 + np.arange(self.nx) * CELL, self.z0 + np.arange(self.nz) * CELL)
        waves = []
        for k in range(7):
            lam, a = 170.0 * 0.76 ** k, rng.uniform(0, TAU)
            waves.append((math.cos(a) * TAU / lam, math.sin(a) * TAU / lam, rng.uniform(0, TAU), 0.8 ** k))
        total = math.sqrt(sum(w[3] ** 2 for w in waves) / 2) * 1.6
        tilt = rng.uniform(-1, 1) * look["tilt"]

        def base(x, z):
            h = sum(amp * np.sin(kx * x + kz * z + ph) for kx, kz, ph, amp in waves) / total * look["relief"]
            return h + tilt * np.asarray(z) / self.length
        H = base(X, Z)
        edge = self.fairway(X, Z)
        smooth = _smooth(edge / 22.0) * 0.55 + 0.45             # gentler where you play
        H = tilt * Z / self.length + (H - tilt * Z / self.length) * smooth
        for w in self.waters:
            d = w[0].d(X, Z)
            w[1] = float(H[(d > 0) & (d < 7)].min()) - 0.25
            H = np.where(d < 0, w[1] - 1.4 * _smooth(-d / 5.0) - 0.05,
                         w[1] + 0.12 + (H - w[1] - 0.12) * _smooth(d / 9.0))
        gx, gz = self.green.x, self.green.z
        gh = max([float(base(gx, gz)) * 0.6 + tilt * 0.4 + 0.7] + [w[1] + 0.9 for w in self.waters])
        a, slope = rng.uniform(0, TAU), rng.uniform(0.008, 0.022)
        swell, sa, sp = rng.uniform(0.05, 0.16), rng.uniform(0, TAU), rng.uniform(0, TAU)
        dx, dz = X - gx, Z - gz
        green = gh + slope * (dx * math.cos(a) + dz * math.sin(a)) + swell * np.sin(
            (dx * math.cos(sa) + dz * math.sin(sa)) * TAU / 19.0 + sp)
        H = green + (H - green) * _smooth((self.green.d(X, Z) - 2.5) / 13.0)
        th = float(base(0.0, 0.0)) * 0.45 + 0.9
        H = th + (H - th) * _smooth((np.hypot(X, Z) - 5.0) / 9.0)
        for b in self.bunkers:
            H = H - 0.75 * _smooth((0.6 - b.d(X, Z)) / 2.2)
        self.H = H
        self.heights = H.tolist()
        self.sx = (np.gradient(H, CELL, axis=1)).tolist()
        self.sz = (np.gradient(H, CELL, axis=0)).tolist()

    def _lies(self):
        x0, z0, x1, z1 = self.bounds
        self.fw, self.fh = int((x1 - x0) / FINE) + 1, int((z1 - z0) / FINE) + 1
        X, Z = np.meshgrid(x0 + np.arange(self.fw) * FINE, z0 + np.arange(self.fh) * FINE)
        out = np.zeros(X.shape, np.uint8)
        fair = self.fairway(X, Z)
        if self.theme == "desert":
            out[fair > 9.0] = LIES.index("waste")
        out[fair < 0] = LIES.index("fairway")
        out[np.maximum(np.abs(X) - 5.0, np.abs(Z + 1.0) - 5.0) < 0] = LIES.index("tee")
        for w, _ in self.waters:
            out[w.d(X, Z) < 0] = LIES.index("water")
        out[self.green.d(X, Z) < 0] = LIES.index("green")
        for b in self.bunkers:
            out[b.d(X, Z) < 0] = LIES.index("bunker")
        self.lies = [row.tobytes() for row in out]

    def _plant(self, rng, look):
        self.trees, self.near = [], {}
        kinds = GROWTH[self.theme]
        x0, z0, x1, z1 = self.bounds
        m = self.margin - 4
        area = (x1 - x0 + 2 * m) * (z1 - z0 + 2 * m)
        tries = int(area / 150 * look["trees"])
        pts = [(rng.uniform(x0 - m, x1 + m), rng.uniform(z0 - m, z1 + m)) for _ in range(tries)]
        P = np.array(pts)
        fair = self.fairway(P[:, 0], P[:, 1])
        s, off = self.off_line(P[:, 0], P[:, 1])
        green = self.green.d(P[:, 0], P[:, 1])
        wet = np.min([w.d(P[:, 0], P[:, 1]) for w, _ in self.waters], axis=0) if self.waters else np.full(len(P), 99.0)
        for k, (x, z) in enumerate(pts):
            asset, variant, height, crown, foot, trunk, _ = rng.choices(kinds, [q[6] for q in kinds])[0]
            size = rng.uniform(0.8, 1.25)
            yaw, u = rng.uniform(0, 360), rng.random()
            low = height < 1.7
            room = crown * size + (3.0 if low else 7.0)
            if fair[k] < room or green[k] < room + 5 or wet[k] < 3 or (off[k] < 12 + crown and s[k] < self.fair[0]) \
                    or math.hypot(x, z) < 16 or any(b.d(x, z) < room for b in self.bunkers):
                continue
            inside = x0 < x < x1 and z0 < z < z1
            if u > (0.35 + 0.65 * min(1.0, max(0.0, fair[k] - 8) / 30) if inside else 1.0):
                continue
            if any(math.hypot(x - t["x"], z - t["z"]) < 0.8 * (crown + t["crown"]) + 0.6 for t in self._around(x, z)):
                continue
            t = {"x": x, "z": z, "asset": asset, "variant": variant, "height": height * size, "crown": crown * size,
                 "foot": foot * height * size, "trunk": trunk * size, "size": size, "yaw": yaw,
                 "y": self.height(x, z), "id": len(self.trees)}
            self.trees.append(t)
            for i in range(int((x - 6) // 12), int((x + 6) // 12) + 1):
                for j in range(int((z - 6) // 12), int((z + 6) // 12) + 1):
                    self.near.setdefault((i, j), []).append(t)

    def _around(self, x, z):
        return self.near.get((int(x // 12), int(z // 12)), ())

    # -- asking about it

    def height(self, x, z):
        """The ground's height: on the very triangles a mesh of `heights` has (each square cut from its
        (0, 0) corner to its (1, 1) one)."""
        u, v = (x - self.x0) / CELL, (z - self.z0) / CELL
        i, j = min(max(int(u), 0), self.nx - 2), min(max(int(v), 0), self.nz - 2)
        u, v = min(max(u - i, 0.0), 1.0), min(max(v - j, 0.0), 1.0)
        a, b = self.heights[j], self.heights[j + 1]
        if u > v:
            return a[i] + (a[i + 1] - a[i]) * u + (b[i + 1] - a[i + 1]) * v
        return a[i] + (b[i + 1] - b[i]) * u + (b[i] - a[i]) * v

    def slope(self, x, z):
        """(dh/dx, dh/dz), smooth across the triangles."""
        u, v = (x - self.x0) / CELL, (z - self.z0) / CELL
        i, j = min(max(int(u), 0), self.nx - 2), min(max(int(v), 0), self.nz - 2)
        u, v = min(max(u - i, 0.0), 1.0), min(max(v - j, 0.0), 1.0)
        out = []
        for g in (self.sx, self.sz):
            a, b = g[j], g[j + 1]
            out.append((a[i] * (1 - u) + a[i + 1] * u) * (1 - v) + (b[i] * (1 - u) + b[i + 1] * u) * v)
        return out

    def lie(self, x, z):
        x0, z0, _, _ = self.bounds
        i, j = int((x - x0) / FINE + 0.5), int((z - z0) / FINE + 0.5)
        if x < x0 or z < z0 or i >= self.fw or j >= self.fh:
            return "out"
        return LIES[self.lies[j][i]]

    def to_pin(self, x, z):
        return math.hypot(self.pin[0] - x, self.pin[1] - z)

    def layers(self, step=FINE):
        """For drawing: how far each point of a grid over the drawn ground is outside the "green", "fairway",
        "bunker", "water", "tee" and (in the desert) "waste": {name: array}, a row a step along z, starting at
        (x0, z0)."""
        X, Z = np.meshgrid(np.arange(self.x0, self.x0 + (self.nx - 1) * CELL + 1e-6, step),
                           np.arange(self.z0, self.z0 + (self.nz - 1) * CELL + 1e-6, step))
        far = np.full(X.shape, 99.0)
        fair = self.fairway(X, Z)
        return {"green": self.green.d(X, Z), "fairway": fair,
                "bunker": np.min([b.d(X, Z) for b in self.bunkers], axis=0) if self.bunkers else far,
                "water": np.min([w.d(X, Z) for w, _ in self.waters], axis=0) if self.waters else far,
                "tee": np.maximum(np.abs(X) - 5.0, np.abs(Z + 1.0) - 5.0),
                "waste": 9.0 - fair if self.theme == "desert" else far}


class Course:
    """A round's holes, made when they're asked for: hole(k)."""

    def __init__(self, seed, theme, pars, mini=False):
        self.seed, self.theme, self.pars, self.mini = seed, theme, pars, mini
        self._made = {}

    def __len__(self):
        return len(self.pars)

    def hole(self, k):
        if k not in self._made:
            self._made[k] = mini_hole(self.theme[k], self.seed + k) if self.mini \
                else Hole(self.seed, self.pars[k], self.theme, k + 1)
        return self._made[k]


def course(seed=0, theme="parkland", holes=9):
    """A course of 3, 9 or 18 holes: par 36 for each nine."""
    if theme not in THEMES:
        raise ValueError(f"theme: one of {', '.join(THEMES)}")
    rng = random.Random(f"course {seed} {theme}")
    pars = []
    while len(pars) < holes:
        nine = [4, 4, 4, 4, 4, 3, 3, 5, 5]
        while True:
            rng.shuffle(nine)
            if nine[0] == 4 and all(a == 4 or a != b for a, b in zip(nine, nine[1:])):
                break
        pars += nine
    return Course(seed, theme, [4, 3, 5] if holes == 3 else pars[:holes])


# --------------------------------------------------------------------------- the ball on a course

class Ball:
    """A ball on a Hole: hit it, then step(dt) until not moving. state: rest, air, roll, holed, water, out.
    events collects ("bounce", lie, speed), ("tree", height), ("leaves",), ("splash",), ("lip",), ("holed",),
    ("out",)."""

    DT = 1 / 120

    def __init__(self, hole, x=0.0, z=0.0):
        self.hole = hole
        self.place(x, z)
        self.events, self.t = [], 0.0
        self.air = 0.0                                      # how long it has flown
        self._late = 0.0

    def place(self, x, z):
        self.x, self.z, self.y = x, z, self.hole.height(x, z)
        self.vx = self.vy = self.vz = 0.0
        self.state = "rest"
        self.lie = self.hole.lie(x, z)
        self.dry = (x, z)
        self.first = None                                   # where it first came down

    @property
    def moving(self):
        return self.state in ("air", "roll")

    def hit(self, speed, loft, aim, spin=0.0, tilt=0.0, seed=0):
        """Off at speed (m/s) and loft (radians) toward aim; spin: the back of the ball's surface speed in m/s;
        tilt: how far the spin leans to the right (radians), which curves it that way."""
        flat = speed * math.cos(loft)
        self.vx, self.vz, self.vy = flat * math.sin(aim), flat * math.cos(aim), speed * math.sin(loft)
        self.spin, self.tilt = spin, tilt
        self.state = "air" if loft > 0.03 else "roll"
        if self.state == "air":
            self.y += 0.02
        self.inside, self.over, self.air, self.first = None, False, 0.0, None
        self.from_x, self.from_z = self.x, self.z
        self.rng = random.Random(f"{self.hole.seed} {self.hole.number} {seed}")

    def step(self, dt):
        self._late += dt
        while self._late >= self.DT and self.moving:
            self._late -= self.DT
            self.t += self.DT
            (self._fly if self.state == "air" else self._roll)(self.DT)
        if not self.moving:
            self._late = 0.0

    def run(self, limit=40.0):
        """Plays on till it stops."""
        end = self.t + limit
        while self.moving and self.t < end:
            self.step(0.5)
        return self

    def _fly(self, dt):
        hole = self.hole
        self.air += dt
        up = self.y - hole.height(self.x, self.z)
        k = min(1.0, 0.45 + max(0.0, up) * 0.03)            # less wind down by the ground
        wx, wz = self.vx - hole.wind[0] * k, self.vz - hole.wind[1] * k
        s = math.sqrt(wx * wx + self.vy * self.vy + wz * wz) + 1e-9
        ratio = self.spin / s
        drag = 0.0187 * (0.205 + 0.2 * min(ratio, 0.6)) * s
        lift = 0.0187 * ratio / (0.38 + 2.3 * ratio) * s if ratio > 0 else 0.0
        flat = math.hypot(wx, wz) + 1e-9
        ct, st = math.cos(self.tilt), math.sin(self.tilt)
        ax, ay, az = -wz / flat * ct, -st, wx / flat * ct                       # the axis it spins about
        lx, ly, lz = ay * wz - az * self.vy, az * wx - ax * wz, ax * self.vy - ay * wx
        self.vx += (-drag * wx + lift * lx) * dt
        self.vy += (-drag * self.vy + lift * ly - G) * dt
        self.vz += (-drag * wz + lift * lz) * dt
        self.spin *= 1 - 0.04 * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.z += self.vz * dt
        self._trees(up)
        ground = hole.height(self.x, self.z)
        if self.y <= ground:
            self.y = ground
            self._land()

    def _trees(self, up):
        for t in self.hole._around(self.x, self.z):
            dx, dz = self.x - t["x"], self.z - t["z"]
            d = math.hypot(dx, dz)
            h = self.y - t["y"]
            if h > t["height"]:
                continue
            if t["trunk"] and d < t["trunk"] and h < (t["height"] if not t["crown"] else max(t["foot"], 1.0)):
                n = d or 1.0                                # off the trunk
                dx, dz = dx / n, dz / n
                vn = self.vx * dx + self.vz * dz
                if vn < 0:
                    self.vx -= 1.45 * vn * dx
                    self.vz -= 1.45 * vn * dz
                    self.x, self.z = t["x"] + dx * t["trunk"], t["z"] + dz * t["trunk"]
                    self.spin *= 0.2
                    self.events.append(("tree", h))
                return
            if t["crown"] and h > t["foot"]:
                mid = (t["height"] + t["foot"]) / 2
                e = (h - mid) / (t["height"] - mid)
                if d * d < t["crown"] ** 2 * (1 - e * e) and self.inside != t["id"]:
                    self.inside = t["id"]                   # into the leaves: once for each tree
                    if self.rng.random() < (0.8 if t["height"] > 2 else 0.6):
                        k, a = self.rng.uniform(0.2, 0.65), self.rng.gauss(0, 0.5)
                        c, s = math.cos(a), math.sin(a)
                        self.vx, self.vz = (self.vx * c - self.vz * s) * k, (self.vx * s + self.vz * c) * k
                        self.vy *= 0.5
                        self.spin *= 0.3
                    self.events.append(("leaves",))
                    return

    def _wet(self):
        """Into the water: it's gone. The drop is where it was last dry."""
        self.state, self.lie = "water", "water"
        for w, level in self.hole.waters:
            if w.d(self.x, self.z) < 0:
                self.y = level
        self.events.append(("splash",))

    def _land(self):
        hole = self.hole
        lie = self.lie = hole.lie(self.x, self.z)
        if self.first is None:
            self.first = (self.x, self.z)
        if lie == "water":
            # where it came in over the edge, going back the way it came
            v = math.hypot(self.vx, self.vz) + 1e-9
            x, z = self.x, self.z
            for _ in range(200):
                x, z = x - self.vx / v * 0.5, z - self.vz / v * 0.5
                if hole.lie(x, z) not in ("water", "out"):
                    break
            self.dry = (x, z)
            return self._wet()
        if lie == "out":
            self.state = "out"
            self.events.append(("out",))
            return
        self.dry = (self.x, self.z)
        bounce, keep, _ = GROUND[lie]
        gx, gz = hole.slope(self.x, self.z)
        n = math.sqrt(1 + gx * gx + gz * gz)
        nx, ny, nz = -gx / n, 1 / n, -gz / n
        vn = self.vx * nx + self.vy * ny + self.vz * nz
        tx, ty, tz = self.vx - vn * nx, self.vy - vn * ny, self.vz - vn * nz
        hard = -vn
        e = bounce * max(0.35, 1.0 - 0.022 * hard)
        v = math.sqrt(tx * tx + ty * ty + tz * tz) + 1e-9
        grip = min(1.0, hard / 9.0) * (0.95 if lie == "green" else 0.8)            # harder: it bites more
        keep *= 1.0 - 0.65 * (hard / math.hypot(hard, v)) ** 2                      # steep: it digs in
        after = max(-3.0, v * (keep + (min(keep, 0.7) - keep) * grip) - 0.2857 * self.spin * grip)
        self.spin *= 0.3
        k = after / v
        up = hard * e
        self.vx, self.vy, self.vz = tx * k + up * nx, ty * k + up * ny, tz * k + up * nz
        self.events.append(("bounce", lie, hard))
        if up < 0.7 or lie == "bunker":
            self.state = "roll"

    def _roll(self, dt):
        hole = self.hole
        gx, gz = hole.slope(self.x, self.z)
        slow = GROUND[self.lie][2]
        v = math.hypot(self.vx, self.vz)
        down = 5 / 7 * G * math.hypot(gx, gz)
        if v < 0.06 and (down < slow or v < 0.012):
            self.vx = self.vz = self.vy = 0.0
            self.state = "rest"
            return
        self.vx -= (5 / 7 * G * gx + slow * self.vx / (v + 1e-9)) * dt
        self.vz -= (5 / 7 * G * gz + slow * self.vz / (v + 1e-9)) * dt
        if v < slow * dt * 1.5 and down < slow:
            self.vx = self.vz = 0.0
        self.x += self.vx * dt
        self.z += self.vz * dt
        self.y = hole.height(self.x, self.z)
        self.vy = 0.0
        lie = self.lie = hole.lie(self.x, self.z)
        if lie == "water":
            return self._wet()
        if lie == "out":
            self.state = "out"
            self.events.append(("out",))
            return
        self.dry = (self.x, self.z)
        for t in hole._around(self.x, self.z):
            r = t["trunk"]
            dx, dz = self.x - t["x"], self.z - t["z"]
            d = math.hypot(dx, dz)
            if r and d < r:
                dx, dz = dx / (d or 1), dz / (d or 1)
                vn = self.vx * dx + self.vz * dz
                if vn < 0:
                    self.vx, self.vz = self.vx - 1.4 * vn * dx, self.vz - 1.4 * vn * dz
                    self.x, self.z = t["x"] + dx * r, t["z"] + dz * r
                    self.events.append(("tree", 0.0))
        _cup(self, hole.pin, CUP)


def _cup(ball, at, radius):
    """Does it drop? A ball falls as it crosses the hole, and must be a radius down by the far edge."""
    dx, dz = at[0] - ball.x, at[1] - ball.z
    d2 = dx * dx + dz * dz
    if d2 > radius * radius:
        ball.over = False
        return
    v = math.hypot(ball.vx, ball.vz)
    if v < 0.05:
        fast = 9.0
    else:
        off = abs(dx * ball.vz - dz * ball.vx) / v          # how far from the middle its path goes
        chord = 2 * math.sqrt(max(0.0, radius * radius - off * off))
        fast = max(0.0, chord - BALL * 0.6) * math.sqrt(G / (2 * BALL)) * KIND_CUP
    if v <= fast:
        ball.x, ball.z = at
        ball.y -= 0.06
        ball.vx = ball.vy = ball.vz = 0.0
        ball.state = "holed"
        ball.events.append(("holed",))
    elif not ball.over:
        ball.over = True                                    # over the top, or round the lip
        side = 1 if dx * ball.vz - dz * ball.vx > 0 else -1
        a = side * 0.3 * min(1.0, 2.0 / v)
        c, s = math.cos(a), math.sin(a)
        ball.vx, ball.vz = (ball.vx * c + ball.vz * s) * 0.86, (-ball.vx * s + ball.vz * c) * 0.86
        ball.events.append(("lip",))


class _Flat:
    """An endless flat fairway without wind, to measure the clubs on."""
    seed, number, wind, waters, pin = 0, 0, (0.0, 0.0), (), (0.0, 1e6)

    def height(self, x, z):
        return 0.0

    def slope(self, x, z):
        return 0.0, 0.0

    def lie(self, x, z):
        return "fairway"

    def _around(self, x, z):
        return ()


_CARRY = {}
_POWERS = [0.05 * k for k in range(1, 21)]


def _launch(club, share):
    """speed, loft and spin with a share of the club's full speed."""
    speed, loft, spin, _ = CLUBS[club]
    return speed * share, math.radians(loft), spin * TAU / 60 * BALL * (0.35 + 0.65 * share)


def _table(club):
    """[(carry, share of the full speed)], short to full."""
    if club not in _CARRY:
        rows = [(0.0, 0.0)]
        for k in range(2, 13):
            b = Ball(_Flat())
            speed, loft, spin = _launch(club, k / 12)
            b.hit(speed, loft, 0.0, spin)
            while b.first is None:
                b.step(0.1)
            rows.append((b.first[1], k / 12))
        _CARRY[club] = rows
    return _CARRY[club]


def carry(club, power=1.0):
    """How far a club carries through still air, in metres: in proportion to the power."""
    return 0.0 if club == "putter" else _table(club)[-1][0] * power


def _share(club, power):
    """The share of a club's full speed that carries `power` of its full distance."""
    rows = _table(club)
    want = rows[-1][0] * power
    for (a, sa), (b, sb) in zip(rows, rows[1:]):
        if want <= b:
            return sa + (sb - sa) * (want - a) / max(1e-6, b - a)
    return 1.0 + (power - 1.0) * 0.6


def putt_speed(distance, slow=GROUND["green"][2]):
    """The speed that rolls a ball that far over the flat."""
    return math.sqrt(2 * slow * max(0.0, distance))


# --------------------------------------------------------------------------- minigolf

MINI = ["straight", "l_bend", "zigzag", "windmill", "ramp", "castle", "posts", "hump", "chicane", "u_turn", "island",
        "bank", "slider"]
MINI_NAMES = {"straight": "The Straight", "l_bend": "The Elbow", "zigzag": "The Zigzag", "windmill": "The Windmill",
              "ramp": "The Upper Deck", "castle": "The Castle Gate", "posts": "The Pinball", "hump": "The Hump",
              "chicane": "The Chicane", "u_turn": "The Hairpin", "island": "The Roundabout", "bank": "The Bank Shot",
              "slider": "The Shuttle"}
MINI_PAR = {"straight": 2, "l_bend": 3, "zigzag": 3, "windmill": 3, "ramp": 3, "castle": 3, "posts": 2, "hump": 2,
            "chicane": 3, "u_turn": 3, "island": 3, "bank": 2, "slider": 2}
LANE = 1.5                                                  # a cell
RAIL = 0.12                                                 # a rail's width
FELT = 0.08                                                 # the felt's height
MINI_CUP = 0.06
MINI_SLOW = 0.85                                            # how hard the felt slows a ball (m/s2)
MINI_FAST = 6.5                                             # the hardest putt (m/s)


class MiniHole:
    """A minigolf hole. cells {(i, j): (h0, h1)}: the felt's height at the cell's near (low z) and far edge;
    blocks [(x0, z0, x1, z1)]; posts [(x, z, r)]; boards [(ax, az, bx, bz)] (across a corner); humps
    [(x, z, rx, rz, height)]; movers: [{"kind": "sails", "z", "reach", "half", "spin"}] or [{"kind": "slider",
    "z", "half", "deep", "swing", "period"}]; walls: every edge a ball can meet; tee, pin and par."""

    mini = True

    def __init__(self, kind, seed=0):
        if kind not in MINI:
            raise ValueError(f"kind: one of {', '.join(MINI)}")
        rng = random.Random(f"mini {kind} {seed}")
        self.kind, self.seed, self.number, self.par = kind, seed, 1, MINI_PAR[kind]
        more = rng.randint(0, 1) if seed else 0
        flip = -1 if seed and rng.random() < 0.5 else 1
        self.blocks, self.posts, self.boards, self.humps, self.movers = [], [], [], [], []
        lane = lambda n: [(0, j) for j in range(n)]  # noqa: E731
        up = set()
        ramp = None
        if kind in ("l_bend", "bank"):
            n = 5 + more
            cells = lane(n) + [(i, n - 1) for i in range(1, 4)]
            if kind == "bank":                              # a board that sends a straight putt round the corner
                x, z = -LANE / 2 + RAIL, (n - 0.5) * LANE - RAIL
                self.boards.append((x, z - 1.15, x + 1.15, z))
        elif kind == "zigzag":
            cells = [(0, 0), (0, 1), (0, 2), (1, 2), (2, 2), (2, 3), (2, 4), (1, 4), (0, 4), (0, 5), (0, 6)]
        elif kind == "castle":
            cells = lane(6) + [(1, 5), (2, 5)]
            self.blocks += [(-1.2, 2.4, -0.3, 3.6), (0.3, 2.4, 1.2, 3.6)]
        elif kind == "u_turn":
            n = 4 + more
            cells = lane(n) + [(1, n - 1)] + [(2, j) for j in range(n - 1, -1, -1)]
        elif kind == "island":
            cells = [(0, 0), (0, 1)] + [(i, 2) for i in (-1, 0, 1)] + [(-1, 3), (1, 3)] + [(i, 4) for i in (-1, 0, 1)]
            cells += [(0, 5)] + ([(0, 6)] if more else [])
        elif kind == "ramp":
            cells = lane(8)
            ramp, up = (0, 3), {(0, j) for j in range(4, 8)}
        else:
            cells = lane(7 + (more if kind in ("straight", "hump") else 0))
        if kind == "windmill":
            self.blocks += [(-0.8, 3.9, -0.25, 5.1), (0.25, 3.9, 0.8, 5.1)]
            self.movers.append({"kind": "sails", "z": 3.84, "reach": 1.3, "half": 0.15, "spin": TAU / 4})
        elif kind == "posts":
            for j, xs in enumerate(((0.0,), (-0.32, 0.32), (0.0,), (-0.32, 0.32))):
                self.posts += [(x + rng.uniform(-0.05, 0.05) * bool(seed), 2.6 + j * 1.2, 0.07) for x in xs]
        elif kind == "hump":
            self.humps.append((0.0, 3.6, 9.0, 0.75, 0.2))
            self.humps.append((0.0, 6.4, 9.0, 0.75, 0.14))
        elif kind == "chicane":
            self.blocks += [(-0.65, 2.6, 0.12, 2.8), (-0.12, 4.6, 0.65, 4.8), (-0.65, 6.6, 0.12, 6.8)]
        elif kind == "slider":
            self.movers.append({"kind": "slider", "z": 4.8, "half": 0.28, "deep": 0.1, "swing": 0.32, "period": 3.0})
        self.path = [(i * flip, j) for i, j in cells]
        self.cells = {(i * flip, j): (0.4, 0.4) if (i, j) in up else (0.0, 0.4) if (i, j) == ramp else (0.0, 0.0)
                      for i, j in cells}
        if flip < 0:
            self.blocks = [(-x1, z0, -x0, z1) for x0, z0, x1, z1 in self.blocks]
            self.boards = [(-a, b, -c, d) for a, b, c, d in self.boards]
            self.posts = [(-x, z, r) for x, z, r in self.posts]
        self.tee = (0.0, -0.3)
        (i, j), (pi, pj) = self.path[-1], self.path[-2]     # toward the far end of the last cell
        self.pin = (i * LANE + (i - pi) * 0.2, j * LANE + (j - pj) * 0.2)
        self.length = LANE * (len(self.path) - 1)
        xs, zs = [c[0] * LANE for c in self.cells], [c[1] * LANE for c in self.cells]
        self.bounds = (min(xs) - 0.75, min(zs) - 0.75, max(xs) + 0.75, max(zs) + 0.75)
        self._walls()
        self._way()

    def rails(self):
        """[(x0, z0, x1, z1, cell, side)]: a rail on each side with no neighbour (side "e", "w", "n" for near
        or "f" for far)."""
        out, h = [], LANE / 2
        for i, j in self.cells:
            x, z = i * LANE, j * LANE
            for di, dj, side in ((1, 0, "e"), (-1, 0, "w"), (0, -1, "n"), (0, 1, "f")):
                if (i + di, j + dj) in self.cells:
                    continue
                if di:
                    a, b = sorted((x + di * h, x + di * (h - RAIL)))
                    out.append((a, z - h, b, z + h, (i, j), side))
                else:
                    a, b = sorted((z + dj * h, z + dj * (h - RAIL)))
                    out.append((x - h, a, x + h, b, (i, j), side))
        return out

    def _walls(self):
        self.walls = []
        for x0, z0, x1, z1 in [r[:4] for r in self.rails()] + self.blocks:
            self.walls += [(x0, z0, x1, z0), (x1, z0, x1, z1), (x1, z1, x0, z1), (x0, z1, x0, z0)]
        self.walls += self.boards
        self.by_cell = {}
        for w in self.walls:
            for i, j in self.cells:
                x, z, h = i * LANE, j * LANE, LANE / 2 + 0.05
                if min(w[0], w[2]) <= x + h and max(w[0], w[2]) >= x - h and min(w[1], w[3]) <= z + h \
                        and max(w[1], w[3]) >= z - h:
                    self.by_cell.setdefault((i, j), []).append(w)

    def solid(self, x, z, room=BALL):
        """Is there something here (or no felt at all)?"""
        c = (round(x / LANE), round(z / LANE))
        if c not in self.cells:
            return True
        for x0, z0, x1, z1 in [r[:4] for r in self.rails()] + self.blocks:
            if x0 - room < x < x1 + room and z0 - room < z < z1 + room:
                return True
        for ax, az, bx, bz in self.boards:
            mx, mz = c[0] * LANE, c[1] * LANE               # past the board, seen from the cell's middle
            side = lambda px, pz: (bx - ax) * (pz - az) - (bz - az) * (px - ax)  # noqa: B023, E731
            if side(x, z) * side(mx, mz) < 0 and min(ax, bx) - 0.05 <= x <= max(ax, bx) + 0.05:
                return True
        return any(math.hypot(x - px, z - pz) < r + room for px, pz, r in self.posts)

    def _way(self):
        """How far it is to the cup by the lane, on a grid (for planning)."""
        import heapq
        g = 0.15
        x0, z0, x1, z1 = self.bounds
        nx, nz = int((x1 - x0) / g) + 2, int((z1 - z0) / g) + 2
        free = {(a, b) for a in range(nx) for b in range(nz) if not self.solid(x0 + a * g, z0 + b * g)}
        far = {}
        todo = [(self.to_pin(x0 + a * g, z0 + b * g), (a, b)) for a, b in free
                if self.to_pin(x0 + a * g, z0 + b * g) < 0.25]
        heapq.heapify(todo)
        while todo:
            d, at = heapq.heappop(todo)
            if at in far:
                continue
            far[at] = d
            for da in (-1, 0, 1):
                for db in (-1, 0, 1):
                    n = (at[0] + da, at[1] + db)
                    if n in free and n not in far:
                        heapq.heappush(todo, (d + g * math.hypot(da, db), n))
        self._far, self._g = far, g

    def way(self, x, z):
        """Metres to the cup, going round the corners."""
        a, b = (x - self.bounds[0]) / self._g, (z - self.bounds[1]) / self._g
        d = [self._far[n] for n in ((int(a) + i, int(b) + j) for i in (0, 1) for j in (0, 1)) if n in self._far]
        return min(d) if d else 30.0

    def height(self, x, z):
        c = self.cells.get((round(x / LANE), round(z / LANE)), (0.0, 0.0))
        h = FELT + c[0] + (c[1] - c[0]) * (z / LANE - round(z / LANE) + 0.5)
        for hx, hz, rx, rz, top in self.humps:
            d = math.hypot((x - hx) / rx, (z - hz) / rz) if rx < 5 else abs(z - hz) / rz
            if d < 1:
                h += top * (0.5 + 0.5 * math.cos(math.pi * d))
        return h

    def slope(self, x, z):
        e = 0.01
        c = self.cells.get((round(x / LANE), round(z / LANE)), (0.0, 0.0))
        gz = (c[1] - c[0]) / LANE
        if self.humps:
            base = self.height(x, z)
            return (self.height(x + e, z) - base) / e, (self.height(x, z + e) - base) / e
        return 0.0, gz

    def lie(self, x, z):
        return "green"

    def to_pin(self, x, z):
        return math.hypot(self.pin[0] - x, self.pin[1] - z)


def mini_hole(kind="straight", seed=0):
    """A minigolf hole of a kind (MINI); a seed other than 0 may mirror or lengthen it."""
    return MiniHole(kind, seed)


def mini_course(seed=0, holes=9):
    """Minigolf holes, no kind twice in nine."""
    rng = random.Random(f"mini course {seed}")
    kinds = []
    while len(kinds) < holes:
        nine = rng.sample(MINI[1:], 8)
        kinds += ["straight"] + nine if not kinds else nine + ["straight"]
    kinds = kinds[:holes]
    return Course(seed * 100 + 1, kinds, [MINI_PAR[k] for k in kinds], mini=True)


class MiniBall:
    """A ball on a MiniHole: like Ball, but it only rolls. Events: ("wall", speed), ("lip",), ("holed",)."""

    DT = 1 / 240

    def __init__(self, hole, x=None, z=None, t=0.0):
        self.hole = hole
        self.events, self.t, self._late = [], t, 0.0
        self.place(*(hole.tee if x is None else (x, z)))

    def place(self, x, z):
        self.x, self.z, self.y = x, z, self.hole.height(x, z)
        self.vx = self.vy = self.vz = 0.0
        self.state, self.lie, self.over = "rest", "green", False
        self.dry = (x, z)

    @property
    def moving(self):
        return self.state == "roll"

    def hit(self, speed, loft, aim, spin=0.0, tilt=0.0, seed=0):
        speed = min(speed, MINI_FAST)
        self.vx, self.vz, self.state, self.over = speed * math.sin(aim), speed * math.cos(aim), "roll", False

    def step(self, dt):
        """Time goes on for what moves on the hole even while the ball is still."""
        if not self.moving:
            self.t += dt
            return
        self._late += dt
        while self._late >= self.DT and self.moving:
            self._late -= self.DT
            n = 1 + int(math.hypot(self.vx, self.vz) * self.DT / (BALL * 0.7))      # never past a wall in one go
            for _ in range(n):
                self.t += self.DT / n
                if self.moving:
                    self._roll(self.DT / n)

    def run(self, limit=25.0):
        end = self.t + limit
        while self.moving and self.t < end:
            self.step(0.25)
        return self

    def _bounce(self, nx, nz, keep=0.76):
        vn = self.vx * nx + self.vz * nz
        if vn < 0:
            self.vx -= (1 + keep) * vn * nx
            self.vz -= (1 + keep) * vn * nz
            if vn < -0.12:
                self.events.append(("wall", -vn))

    def _roll(self, dt):
        hole = self.hole
        gx, gz = hole.slope(self.x, self.z)
        v = math.hypot(self.vx, self.vz)
        down = 5 / 7 * G * math.hypot(gx, gz)
        if v < 0.03 and down < MINI_SLOW:
            self.vx = self.vz = 0.0
            self.state = "rest"
            return
        self.vx -= (5 / 7 * G * gx + MINI_SLOW * self.vx / (v + 1e-9)) * dt
        self.vz -= (5 / 7 * G * gz + MINI_SLOW * self.vz / (v + 1e-9)) * dt
        z_was = self.z
        self.x += self.vx * dt
        self.z += self.vz * dt
        x, z = self.x, self.z
        for ax, az, bx, bz in hole.by_cell.get((round(x / LANE), round(z / LANE)), hole.walls):
            ex, ez = bx - ax, bz - az
            k = ((x - ax) * ex + (z - az) * ez) / (ex * ex + ez * ez)
            k = 0.0 if k < 0 else 1.0 if k > 1 else k
            dx, dz = x - ax - ex * k, z - az - ez * k
            d2 = dx * dx + dz * dz
            if d2 < BALL * BALL:
                d = math.sqrt(d2) or 1e-9
                dx, dz = dx / d, dz / d
                if self.vx * dx + self.vz * dz < 0 or d2 > 1e-12:
                    self._bounce(dx, dz)
                    x, z = x + dx * (BALL - d), z + dz * (BALL - d)
        for px, pz, r in hole.posts:
            dx, dz = x - px, z - pz
            d = math.hypot(dx, dz)
            if d < r + BALL:
                dx, dz = dx / (d or 1), dz / (d or 1)
                self._bounce(dx, dz, 0.88)
                x, z = px + dx * (r + BALL), pz + dz * (r + BALL)
        for m in hole.movers:
            if m["kind"] == "sails":
                if (z_was - m["z"]) * (z - m["z"]) <= 0 and z != z_was and abs(x - self.sail(m)) < m["half"] + BALL:
                    side = 1 if z_was > m["z"] else -1
                    self._bounce(0.0, side, 0.6)
                    z = m["z"] + side * 0.002
            else:
                at = self.slider(m)
                dx, dz = x - at, z - m["z"]
                px, pz = m["half"] + BALL - abs(dx), m["deep"] + BALL - abs(dz)
                if px > 0 and pz > 0:
                    if pz < px:
                        side = 1 if dz > 0 else -1
                        self._bounce(0.0, side)
                        z += side * pz
                    else:
                        side = 1 if dx > 0 else -1
                        push = m["swing"] * TAU / m["period"] * math.cos(TAU * self.t / m["period"])
                        self.vx -= push
                        self._bounce(side, 0.0)
                        self.vx += push
                        x += side * px
        self.x, self.z = x, z
        if (round(x / LANE), round(z / LANE)) not in hole.cells:            # never off the felt
            self.x, self.z = self.dry
            self.vx, self.vz = -self.vx * 0.5, -self.vz * 0.5
        self.dry = (self.x, self.z)
        self.y = hole.height(self.x, self.z)
        _cup(self, hole.pin, MINI_CUP)

    def sail(self, m):
        """Where along x the lowest sail is, by the ground."""
        a = (m["spin"] * self.t + TAU / 8) % (TAU / 4) - TAU / 8
        return m["reach"] * math.sin(a)

    def slider(self, m):
        return m["swing"] * math.sin(TAU * self.t / m["period"])


# --------------------------------------------------------------------------- the round

SKILLS = {  # how far off the power and the line of a planned shot go, and a putt's (share, radians)
    "casual": {"power": 0.12, "error": 0.7, "putt": 0.22, "line": 0.04, "mini": 0.05},
    "steady": {"power": 0.06, "error": 0.35, "putt": 0.11, "line": 0.018, "mini": 0.022},
    "sharp": {"power": 0.025, "error": 0.15, "putt": 0.045, "line": 0.007, "mini": 0.007}}


class Player:
    """Someone in the round. skill None: a person; else one of SKILLS."""

    def __init__(self, name, skill=None, look=0):
        self.name, self.skill, self.look = name, skill, look
        self.scores = []                                    # strokes for each hole played


def score_name(strokes, par):
    if strokes == 1:
        return "Hole in one"
    return {-3: "Albatross", -2: "Eagle", -1: "Birdie", 0: "Par", 1: "Bogey", 2: "Double bogey",
            3: "Triple bogey"}.get(strokes - par, f"{strokes - par:+d}")


class Round:
    """A round for one to four players.

    state: "aim" (player's shot is next), "moving", "card" (everyone has finished the hole) or "over".
    On a course the player furthest from the pin goes next; at minigolf each plays the hole out. Out of
    bounds and water cost a stroke and a drop. A hole is given up at twice its par and two (7 at minigolf).

    Events: the ball's, and ("strike", club, power), ("drop", why), ("turn", player number), ("holed", strokes),
    ("gave_up", strokes), ("hole", number), ("over",).

    For a round over a network: fell is how the last shot ended, (how, x, z); with hold set before a strike, the
    ball's coming to rest only makes the state "held", until settle(how, x, z) says how it really ended (as the
    program of whoever played it saw it)."""

    def __init__(self, course, players, hole=0):
        self.course, self.players, self.mini = course, players, course.mini
        self.hold, self.fell = False, None
        self.events, self.t = [], 0.0
        self.k = hole
        self._tee_off()

    def _tee_off(self):
        self.hole = self.course.hole(self.k)
        self.par = self.hole.par
        make = (lambda: MiniBall(self.hole, t=self.t)) if self.mini else (lambda: Ball(self.hole))
        self.balls = [make() for _ in self.players]
        self.strokes = [0] * len(self.players)
        self.done = [False] * len(self.players)
        # the best at the last hole goes first
        self.order = sorted(range(len(self.players)),
                            key=lambda i: self.players[i].scores[-1] if self.players[i].scores else 0)
        self.turn = self.order[0]
        self.shots = 0
        self.state = "aim"
        self.events += [("hole", self.k), ("turn", self.turn)]

    @property
    def player(self):
        return self.players[self.turn]

    @property
    def ball(self):
        return self.balls[self.turn]

    @property
    def limit(self):
        return 7 if self.mini else self.par * 2 + 2

    def distance(self):
        return self.hole.to_pin(self.ball.x, self.ball.z)

    def bearing(self):
        """The aim that points at the pin."""
        return heading(self.ball.x, self.ball.z, *self.hole.pin)

    def lie(self):
        return self.ball.lie

    def reach(self, club="putter"):
        """How far full power goes: the least of REACHES that will do for a putt, the club's carry otherwise."""
        if club != "putter":
            low = CLUBS[club][1] < 15
            return carry(club) * STRIKE[self.lie()][0 if low else 1]
        d = self.distance() * 1.25
        return next((r for r in REACHES if r >= d), REACHES[-1])

    def clubs(self):
        """What can be used from here: no driver but from the tee, no woods from sand."""
        if self.mini:
            return ["putter"]
        lie = self.lie()
        out = [c for c in CLUBS if (c != "driver" or lie == "tee") and (lie != "bunker" or CLUBS[c][1] > 15)]
        return [c for c in out if c != "putter" or lie in ("green", "fairway", "tee") or self.distance() < 25]

    def suggest(self):
        """The club for this shot: the shortest that gets there."""
        if self.mini or self.lie() == "green":
            return "putter"
        d = self.distance()
        if d < 14 and self.lie() == "fairway":
            return "putter"
        for c in reversed([c for c in self.clubs() if c != "putter"]):
            if self.reach(c) >= d * 0.99:
                return c
        return next(c for c in self.clubs() if c != "putter")

    def launch(self, club, power, aim, error=0.0):
        """What hit() takes for a shot from here: a dict."""
        power, error = min(max(power, 0.0), 1.1), min(max(error, -1.0), 1.0)
        if self.mini:
            return {"speed": MINI_FAST * power, "loft": 0.0, "aim": aim - error * 0.05}
        speed, loft, spin, wild = CLUBS[club]
        if club == "putter":
            slow = GROUND["green"][2] if self.lie() == "green" else GROUND["green"][2] * 1.6
            return {"speed": putt_speed(self.reach() * power, slow), "loft": 0.0,
                    "aim": aim - math.radians(wild) * error}
        low, high, worse = STRIKE[self.lie()]
        speed, loft, spin = _launch(club, _share(club, power))
        speed *= (low if CLUBS[club][1] < 15 else high) ** 0.6 * (1 - 0.06 * abs(error))
        if self.lie() in ("rough", "waste"):
            spin *= 0.6
        off = math.radians(wild) * error * worse
        return {"speed": speed, "loft": loft, "aim": aim - off * 0.55, "spin": spin, "tilt": off * 2.6}

    def strike(self, club, power, aim, error=0.0):
        """The shot. power 0 to 1; error -1 (left) to 1 (right)."""
        if self.state != "aim":
            raise RuntimeError(f"no shot to play: {self.state}")
        self.shots += 1
        self.strokes[self.turn] += 1
        b = self.ball
        b.t = self.t
        b.hit(seed=self.shots, **self.launch(club, power, aim, error))
        self.state = "moving"
        self.events.append(("strike", club, power))

    def preview(self, club, power, aim, wind=False, t=None):
        """[(x, y, z)] of the shot hit true, to where it first comes down (or a putt's first metres)."""
        b = MiniBall(self.hole, self.ball.x, self.ball.z, self.t if t is None else t) if self.mini \
            else Ball(self.hole, self.ball.x, self.ball.z)
        hole = self.hole
        if not wind and not self.mini:
            b.hole = _Still(hole)
        b.hit(**self.launch(club, power, aim))
        out = [(b.x, b.y, b.z)]
        for _ in range(400):
            b.step(1 / 30)
            out.append((b.x, b.y, b.z))
            if not b.moving or (b.state == "roll" and club != "putter") or (club != "putter" and b.first):
                break
        return out

    def step(self, dt):
        self.t += dt
        for i, b in enumerate(self.balls):
            if i == self.turn and self.state == "moving":
                b.step(dt)
                self.events += b.events
                b.events = []
                if not b.moving:
                    self._stopped(b)
            else:
                b.t = self.t

    def _stopped(self, b):
        if b.state == "holed":
            self.events.pop()                               # the ball's own word for it
        if self.hold:
            self.state = "held"
        else:
            self.settle(*self.outcome())

    def outcome(self):
        """How the shot just played has ended: ("rest", "holed", "water" or "out", x, z), with x and z where the
        next is played from."""
        b, how = self.ball, self.ball.state
        if how in ("water", "out"):
            self._drop(b)
        return how, b.x, b.z

    def settle(self, how, x, z):
        """The shot is over: its strokes, and whose turn it is now."""
        i, b = self.turn, self.ball
        self.fell = (how, x, z)
        b.place(x, z)
        if how == "holed":
            b.state = "holed"
            self.done[i] = True
            self.events.append(("holed", self.strokes[i]))
        else:
            if how in ("water", "out"):
                self.strokes[i] += 1
                self.events.append(("drop", how))
            if self.strokes[i] >= self.limit:
                self.strokes[i] = self.limit
                self.done[i] = True
                self.events.append(("gave_up", self.limit))
        left = [k for k in self.order if not self.done[k]]
        if not left:
            for p, s in zip(self.players, self.strokes):
                p.scores.append(s)
            self.state = "card"
            return
        if self.mini:
            now = i if not self.done[i] else left[0]
        else:
            fresh = [k for k in left if not self.strokes[k]]
            now = fresh[0] if fresh else max(left, key=lambda k: self.hole.to_pin(self.balls[k].x, self.balls[k].z))
        if now != self.turn:
            self.turn = now
            self.events.append(("turn", now))
        self.state = "aim"

    def _drop(self, b):
        """Back in play: near where it went out or in, on open ground no nearer the hole."""
        hole = self.hole
        x, z = b.dry
        s, _ = hole.off_line(x, z)
        cx, cz, _ = hole.at(max(0.0, float(s) - 4.0))
        far = hole.to_pin(x, z)
        for k in range(1, 40):
            t = min(1.0, k * 0.03)
            px, pz = x + (cx - x) * t, z + (cz - z) * t
            if hole.lie(px, pz) in ("rough", "fairway", "waste", "tee") and hole.to_pin(px, pz) > far * 0.9 and all(
                    math.hypot(px - q["x"], pz - q["z"]) > max(q["trunk"], q["crown"]) + 0.7
                    for q in hole._around(px, pz)):
                return b.place(px, pz)
        b.place(b.from_x, b.from_z)

    def next_hole(self):
        """On to the next tee, or the end of the round."""
        if self.k + 1 >= len(self.course):
            self.state = "over"
            self.events.append(("over",))
        else:
            self.k += 1
            self._tee_off()

    def pop_events(self):
        out, self.events = self.events, []
        return out

    # -- scores

    def total(self, i):
        return sum(self.players[i].scores)

    def to_par(self, i):
        return self.total(i) - sum(self.course.pars[:len(self.players[i].scores)])

    def leaders(self):
        """Player numbers, best first."""
        return sorted(range(len(self.players)), key=lambda i: (self.to_par(i), i))

    # -- saving

    def save(self):
        """The round as plain data, between shots."""
        c = self.course
        return {"mini": self.mini, "seed": (c.seed - 1) // 100 if self.mini else c.seed,
                "theme": "" if self.mini else c.theme, "holes": len(c), "k": self.k,
                "turn": self.turn, "order": self.order, "shots": self.shots,
                "strokes": list(self.strokes), "done": list(self.done), "card": self.state == "card",
                "balls": [[b.x, b.z] for b in self.balls],
                "players": [[p.name, p.skill, p.look, list(p.scores)] for p in self.players]}

    @classmethod
    def load(cls, d):
        c = mini_course(d["seed"], d["holes"]) if d["mini"] else course(d["seed"], d["theme"], d["holes"])
        players = []
        for name, skill, look, scores in d["players"]:
            p = Player(name, skill, look)
            p.scores = list(scores)
            players.append(p)
        r = cls(c, players, d["k"])
        r.turn, r.order, r.shots = d["turn"], list(d["order"]), d["shots"]
        r.strokes, r.done = list(d["strokes"]), list(d["done"])
        for b, (x, z), done in zip(r.balls, d["balls"], r.done):
            b.place(x, z)
            if done:
                b.state = "holed"
        if d["card"]:
            r.state = "card"
        r.events = []
        return r


class _Still:
    """A hole with no wind and no trees, for previews."""

    def __init__(self, hole):
        self._hole, self.wind = hole, (0.0, 0.0)

    def __getattr__(self, name):
        return getattr(self._hole, name)

    def _around(self, x, z):
        return ()


# --------------------------------------------------------------------------- players who think

def cost(hole, x, z):
    """About how many more strokes it takes from here."""
    lie = hole.lie(x, z)
    d = hole.to_pin(x, z)
    if lie == "green":
        return 1.0 + min(1.2, d * 0.075)
    s, off = hole.off_line(x, z)
    if d > 170:                                             # round the corner, not over it
        d = max(d, hole.length - float(s))
    n = 2.0 + min(d, 60) / 100 + d / 190
    n += {"rough": 0.25, "fairway": 0.0, "tee": 0.0, "bunker": 0.6, "waste": 0.3, "water": 1.7, "out": 2.0}[lie]
    if lie in ("rough", "waste") and any(math.hypot(x - t["x"], z - t["z"]) < t["crown"] + 2.5
                                         for t in hole._around(x, z)):
        n += 0.35
    return n


def _try(r, shot, seed):
    b = Ball(r.hole, r.ball.x, r.ball.z)
    b.hit(seed=seed, **r.launch(**shot))
    return b


def _plan_putt(r):
    """Reads the green: hits it in mind, sees how far it misses, and corrects."""
    hole, b0 = r.hole, r.ball
    d = r.distance()
    want = d + min(0.4, 0.15 + d * 0.03)
    aim, reach = r.bearing(), r.reach()
    power = min(1.1, want / reach)
    blind = _Still(hole)
    blind.pin = (1e6, 1e6)                                  # no cup to fall into while it's reading
    best = None
    for _ in range(9):
        shot = {"club": "putter", "power": power, "aim": aim}
        b = _try(r, shot, 0)
        b.hole = blind
        close, at = 1e9, None
        while b.moving:
            b.step(1 / 30)
            gap = hole.to_pin(b.x, b.z)
            if gap < close:
                close, at = gap, (b.x, b.z)
        yield
        run = math.hypot(b.x - b0.x, b.z - b0.z)
        miss = close + abs(run - want) * 0.15
        if best is None or miss < best[0]:
            best = (miss, dict(shot))
        if b.state != "rest":
            power *= 0.8
            continue
        aim += max(-0.4, min(0.4, _turn(r.bearing() - heading(b0.x, b0.z, *at)))) * 0.9
        power = min(1.1, max(0.02, power * (1 + 0.8 * (want - run) / max(want, run, 0.5))))
    return best[1]


def _turn(a):
    return (a + math.pi) % TAU - math.pi


def _plan_shot(r):
    """Tries clubs and places to land, and keeps the shot with the fewest strokes to come."""
    hole, b0 = r.hole, r.ball
    d = r.distance()
    clubs = [c for c in r.clubs() if c != "putter"]
    here = float(hole.off_line(b0.x, b0.z)[0])
    targets = []                                            # (club, x, z)
    able = [c for c in clubs if r.reach(c) >= d * 0.97]
    if able:
        for c in able[-2:]:
            targets.append((c, *hole.pin))
        targets.append((able[-1], hole.green.x, hole.green.z))
    if d > r.reach(clubs[0]) * 0.8:                         # up the line, as far as each long club goes
        for c in clubs[:3]:
            for k in (1.0, 0.85):
                x, z, _ = hole.at(here + r.reach(c) * k + 6)
                targets.append((c, x, z))
    best = None
    for n, (club, tx, tz) in enumerate(targets):
        far = math.hypot(tx - b0.x, tz - b0.z)
        aim, power = heading(b0.x, b0.z, tx, tz), min(1.0, 0.95 * far / r.reach(club))
        for turn in range(5):
            shot = {"club": club, "power": power, "aim": aim}
            b = _try(r, shot, r.shots + 1).run()
            yield
            c = cost(hole, b.x, b.z) if b.state != "holed" else 0.0
            if b.first:                                     # wary of landing by trouble
                c += 0.25 * sum(hole.lie(b.first[0] + dx, b.first[1] + dz) in ("water", "out")
                                for dx, dz in ((9, 0), (-9, 0), (0, 9), (0, -9)))
            if best is None or c < best[0] - 1e-6:
                best = (c, dict(shot))
            run = math.hypot(b.x - b0.x, b.z - b0.z)
            if b.state in ("water", "out") and b.first:
                run = math.hypot(b.first[0] - b0.x, b.first[1] - b0.z)
            off = _turn(heading(b0.x, b0.z, tx, tz) - heading(b0.x, b0.z, b.x, b.z))
            if abs(run - far) < 1.5 and abs(off) * far < 1.5:
                break
            aim += max(-0.25, min(0.25, off))
            power = min(1.0, max(0.04, power + 0.9 * (far - run) / r.reach(club)))
    if best[0] > 4 and d < 60:                              # stuck: straight out, high
        best = (0, {"club": "sand", "power": min(1.0, d / r.reach("sand")), "aim": r.bearing()})
    return best[1]


def _plan_mini(r):
    """Tries lines and speeds all round, then more near the best."""
    hole, b0 = r.hole, r.ball
    wait = 0.35                                             # it's hit this long after it's planned, on this beat
    beat = max((TAU / 4 / m["spin"] if m["kind"] == "sails" else m["period"] for m in hole.movers), default=0.0)
    at = r.t + wait

    def worth(aim, power):
        b = MiniBall(hole, b0.x, b0.z, at)
        b.hit(MINI_FAST * power, 0.0, aim)
        b.run()
        return 0.0 if b.state == "holed" else 1.0 + hole.way(b.x, b.z) + 0.02 * power
    tries = []
    base = r.bearing()
    for k in range(48):
        for power in (0.3, 0.5, 0.75) if hole.way(b0.x, b0.z) > 1.6 else (0.12, 0.2, 0.3):
            aim = base + (k + 1) // 2 * (1 if k % 2 else -1) * TAU / 48
            tries.append((worth(aim, power), aim, power))
            yield
            if tries[-1][0] == 0.0:
                break
        if tries[-1][0] == 0.0:
            break
    tries.sort()
    for spread, count in ((0.05, 24), (0.015, 16)):
        if tries[0][0] == 0.0:
            break
        rng = random.Random(f"{hole.seed} {r.shots} {spread}")
        for _, aim, power in tries[:3]:
            for _ in range(count // 3):
                a, p = aim + rng.gauss(0, spread), min(1.0, max(0.05, power * (1 + rng.gauss(0, spread * 4))))
                tries.append((worth(a, p), a, p))
                yield
        tries.sort()
    _, aim, power = tries[0]
    return {"club": "putter", "power": power, "aim": aim, "at": at, "beat": beat}


def think(r, skill=None):
    """Plans r's next shot a little at a time: a generator, each step a few milliseconds, that returns the shot
    as strike()'s arguments. skill (the player's by default): how well it will be hit. At minigolf the shot
    also has "at" and "beat": strike when r.t is at, or any number of beats later."""
    skill = SKILLS.get(skill or r.player.skill or "sharp")
    rng = random.Random(f"{r.course.seed} {r.k} {r.turn} {r.shots} {r.strokes}")
    if r.mini:
        shot = yield from _plan_mini(r)
        shot["aim"] += rng.gauss(0, skill["mini"])
        shot["power"] *= 1 + rng.gauss(0, skill["mini"] * 2)
        return shot
    if r.suggest() == "putter":
        shot = yield from _plan_putt(r)
        shot["power"] *= 1 + rng.gauss(0, skill["putt"])
        shot["aim"] += rng.gauss(0, skill["line"])
        shot["error"] = 0.0
        return shot
    shot = yield from _plan_shot(r)
    shot["power"] = min(1.05, shot["power"] * (1 + rng.gauss(0, skill["power"])))
    shot["error"] = max(-1.0, min(1.0, rng.gauss(0, skill["error"])))
    return shot


def plan(r, skill=None):
    """The next shot, thought through at once: r.strike(**plan(r)) (see think)."""
    g = think(r, skill)
    while True:
        try:
            next(g)
        except StopIteration as e:
            shot = e.value
            if r.mini:                                      # wait for the moment it was planned for
                at, _ = shot.pop("at"), shot.pop("beat")
                while r.t < at:
                    r.step(min(1 / 240, at - r.t))
            return shot
