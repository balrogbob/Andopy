"""Rooms to walk about in, in high detail: inside ships, stations and settlements.

    inn = rooms.Interior("league", seed=4)
    hall = inn.room("hall", -8, -30, 8, -4, high=6)              # x0, z0, x1, z1 (metres), its floor at y 0
    bar = inn.room("bar", 8.4, -20, 18, -8)                      # rooms stand a little apart (0.2 to 1 m)
    inn.door(hall, bar)                                          # a way through between two that are neighbours
    inn.build()                                                  # .solid, .lamps, .sky, .ground, .spots; and for feet:
    inn.floor(x, z)                                              # the height of the floor there, or None
    x, z = inn.move((x, z), (dx, dz), 0.35)                      # sliding along what's in the way

ROOMS (kinds): hall, corridor, bridge, cockpit, engine, quarters, bar, shop, market, office, cargo, medbay, yard,
workshop, guard, garden, bay (a floor only: something else draws it); with a way in on any side: mall, park, lookout,
muster (marines), lift, control; and home, which is empty (procibattle.homes furnishes it).
`spots` say where people stand or sit and
what's to be had there: Spot(kind, at, yaw, what), kinds: stand, sit, counter (someone behind one, serving
`what`), console, bed.
solid.loose says which of it isn't fixed to the ship (cups, chairs, what's on the shelves: kinds in LOOSE), for games
whose players have hands (geo.Solid.lay).
STYLES are hulls.STYLES' names.
"""
import math
from dataclasses import dataclass

import numpy as np

from ..noise import rng_for
from .geo import Solid, place
from .surfaces import INDEX

# walls, trim, dark, floor and light, with the materials of the first four
KITS = {
    "league": dict(wall=("paint", (0.66, 0.68, 0.70)), trim=("paint", (0.80, 0.40, 0.12)),
                   dark=("composite", (0.20, 0.21, 0.24)), floor=("tread", (0.42, 0.43, 0.46)),
                   seat=("cloth", (0.20, 0.28, 0.40)), light=(1.0, 0.95, 0.86)),
    "aumbrel": dict(wall=("paint", (0.86, 0.85, 0.81)), trim=("metal", (0.85, 0.66, 0.34)),
                    dark=("composite", (0.26, 0.27, 0.33)), floor=("concrete", (0.70, 0.69, 0.66)),
                    seat=("cloth", (0.45, 0.24, 0.38)), light=(0.85, 1.0, 0.98)),
    "grown": dict(wall=("shell", (0.30, 0.32, 0.24)), trim=("shell", (0.55, 0.36, 0.16)),
                  dark=("shell", (0.14, 0.11, 0.12)), floor=("shell", (0.26, 0.20, 0.20)),
                  seat=("shell", (0.34, 0.20, 0.28)), light=(0.75, 1.0, 0.60)),
    "cut": dict(wall=("crystal", (0.40, 0.40, 0.60)), trim=("crystal", (0.70, 0.45, 0.88)),
                dark=("crystal", (0.16, 0.16, 0.28)), floor=("crystal", (0.26, 0.27, 0.42)),
                seat=("crystal", (0.48, 0.38, 0.70)), light=(0.88, 0.75, 1.0)),
    "engine": dict(wall=("plating", (0.42, 0.42, 0.44)), trim=("paint", (0.70, 0.14, 0.10)),
                   dark=("grille", (0.26, 0.26, 0.28)), floor=("grille", (0.42, 0.42, 0.44)),
                   seat=("metal", (0.45, 0.45, 0.47)), light=(1.0, 0.72, 0.58)),
    "patched": dict(wall=("paint", (0.50, 0.42, 0.33)), trim=("paint", (0.66, 0.58, 0.18)),
                    dark=("plating", (0.24, 0.20, 0.18)), floor=("tread", (0.36, 0.31, 0.27)),
                    seat=("cloth", (0.38, 0.20, 0.14)), light=(1.0, 0.82, 0.55)),
    "genome": dict(wall=("paint", (0.70, 0.68, 0.65)), trim=("composite", (0.15, 0.15, 0.19)),
                   dark=("composite", (0.09, 0.09, 0.11)), floor=("composite", (0.25, 0.25, 0.29)),
                   seat=("cloth", (0.42, 0.11, 0.19)), light=(1.0, 0.93, 0.91)),
}
# how a pane of glass glows when it's one to see out by: a clear window, or a screen showing what's outside
CLEAR, SCREEN = -1.0, -2.0
ROOMS = ("hall", "corridor", "bridge", "cockpit", "engine", "quarters", "bar", "shop", "market", "office", "cargo",
         "medbay", "yard", "workshop", "guard", "garden", "bay", "mall", "park", "lookout", "muster", "lift", "control",
         "home")
GOODS = [(0.75, 0.30, 0.14), (0.20, 0.45, 0.55), (0.62, 0.58, 0.30), (0.30, 0.48, 0.26), (0.50, 0.26, 0.46),
         (0.70, 0.70, 0.72)]
# what can be picked up: its name, what it weighs (kg, or if below zero, that many for each cubic metre of the box round
# it), and its shape: a "box", a "can", or "fit" for something with legs
LOOSE = {
    "cup": ("cup", 0.3, "can"), "bottle": ("bottle", 0.9, "can"), "tin": ("tin", -160.0, "can"),
    "box": ("box", -130.0, "box"), "crate": ("crate", -110.0, "box"), "pillow": ("pillow", 0.6, "box"),
    "chair": ("chair", 9.0, "fit"), "stool": ("stool", 6.0, "fit"), "pad": ("pad", 0.4, "box"),
    "tool": ("tool", 1.2, "fit"), "pistol": ("pistol", 1.1, "fit"), "rifle": ("rifle", 3.4, "fit"),
}


@dataclass
class Spot:
    kind: str
    at: tuple
    yaw: float
    what: str = ""
    room: str = ""


@dataclass
class Room:
    kind: str
    x0: float
    z0: float
    x1: float
    z1: float
    y: float
    high: float
    look: tuple  # sides with windows: any of "n" (far, -z), "s", "e" (+x), "w"
    name: str = ""

    @property
    def middle(self):
        return (self.x0 + self.x1) / 2, (self.z0 + self.z1) / 2

    @property
    def size(self):
        return self.x1 - self.x0, self.z1 - self.z0


class Interior:
    """See the module doc."""

    def __init__(self, style="league", seed=0, detail=1.0):
        if style not in KITS:
            raise ValueError(f"unknown style {style!r}: use one of {list(KITS)}")
        self.style, self.kit, self.detail = style, KITS[style], detail
        self.rng = rng_for("hifi-rooms", style, seed)
        self.rooms, self.doors, self.solid = [], [], Solid()
        self.screens = False  # its windows are screens, for rooms with no outside wall
        self.lamps, self.spots, self.blocks = [], [], []
        self.dials = []                                  # the pilot's two screens: see _dials()
        # the light there is everywhere in it: from above, and off the floor
        dim = 0.62 if style in ("grown", "engine", "patched") else 0.80
        self.sky, self.ground = (tuple(dim * q * c for c in self.kit["light"]) for q in (1.0, 0.55))

    # ------------------------------------------------------------------ laying it out
    def room(self, kind, x0, z0, x1, z1, high=3.0, windows=(), name="", y=0.0):
        if kind not in ROOMS:
            raise ValueError(f"unknown room {kind!r}: use one of {ROOMS}")
        r = Room(kind, min(x0, x1), min(z0, z1), max(x0, x1), max(z0, z1), y, high, tuple(windows), name or kind)
        self.rooms.append(r)
        return r

    def door(self, a, b, wide=1.8, high=2.35, at=None, open_=False):
        """A way between two rooms side by side. at: where along the wall (its middle, else half way along what they
        share); open_: an arch, with no door in it."""
        gx = max(a.x0 - b.x1, b.x0 - a.x1)
        gz = max(a.z0 - b.z1, b.z0 - a.z1)
        if gz >= gx:  # one's beyond the other: through along z
            lo, hi = max(a.x0, b.x0), min(a.x1, b.x1)
            near, far = (a, b) if a.z0 > b.z1 - 1e-6 else (b, a)
            d = dict(axis="z", at=(lo + hi) / 2 if at is None else at, lo=far.z1, hi=near.z0)
        else:
            lo, hi = max(a.z0, b.z0), min(a.z1, b.z1)
            near, far = (a, b) if a.x0 > b.x1 - 1e-6 else (b, a)
            d = dict(axis="x", at=(lo + hi) / 2 if at is None else at, lo=far.x1, hi=near.x0)
        if hi - lo < wide + 0.2 or d["hi"] - d["lo"] > 12.0:
            raise ValueError(f"{a.name} and {b.name} aren't side by side for a door {wide} m wide")
        d.update(wide=min(wide, hi - lo - 0.2), high=min(high, a.high - 0.15, b.high - 0.15), open=open_, y=a.y,
                 rooms=(a.name, b.name))
        self.doors.append(d)
        return d

    # ------------------------------------------------------------------ where one can go
    def _ways(self):
        out = [(r.x0, r.z0, r.x1, r.z1, r.y) for r in self.rooms]
        for d in self.doors:
            w, e = d["wide"] / 2, 0.8
            out.append((d["at"] - w, d["lo"] - e, d["at"] + w, d["hi"] + e,
                        d["y"]) if d["axis"] == "z" else (d["lo"] - e, d["at"] - w, d["hi"] + e, d["at"] + w, d["y"]))
        return out

    def floor(self, x, z, r=0.0):
        """The floor's height at a place someone r metres wide can stand in, or None."""
        for x0, z0, x1, z1 in self.blocks:
            if x0 - r < x < x1 + r and z0 - r < z < z1 + r:
                return None
        n = len(self.rooms)
        for i, (x0, z0, x1, z1, y) in enumerate(self._all):
            a, b = (r, r) if i < n else (r * (self.doors[i - n]["axis"] == "z"), r * (self.doors[i - n]["axis"] == "x"))
            if x0 + a <= x <= x1 - a and z0 + b <= z <= z1 - b:
                return y
        return None

    def move(self, p, d, r=0.35):
        """Where a step from p by d ends, sliding along what's in the way."""
        x, z = p
        for dx, dz in ((d[0], d[1]), (d[0], 0.0), (0.0, d[1])):
            if self.floor(x + dx, z + dz, r) is not None:
                return x + dx, z + dz
        return x, z

    def where(self, x, z):
        """The room a place is in, or None."""
        return next((r for r in self.rooms if r.x0 <= x <= r.x1 and r.z0 <= z <= r.z1), None)

    def way(self, a, b, r=0.4):
        """A path of places [(x, z)] from a to b through the doors, or None."""
        ra, rb = self.where(*a), self.where(*b)
        if ra is None or rb is None:
            return None
        back, line = {ra.name: None}, [ra.name]
        for name in line:
            for d in self.doors:
                if name in d["rooms"]:
                    other = d["rooms"][1 - d["rooms"].index(name)]
                    if other not in back:
                        back[other] = name, d
                        line.append(other)
        if rb.name not in back:
            return None
        out, n = [b], rb.name
        while back[n] is not None:
            n, d = back[n]
            m = (d["lo"] + d["hi"]) / 2
            here = self.room_of(n)
            q = [(d["at"], m + s * 1.3) if d["axis"] == "z" else (m + s * 1.3, d["at"]) for s in (1, -1)]
            q.sort(key=lambda p: abs(p[0] - here.middle[0]) / here.size[0] + abs(p[1] - here.middle[1]) / here.size[1])
            out += q[::-1]
        return out[::-1]

    def room_of(self, name):
        return next(r for r in self.rooms if r.name == name)

    # ------------------------------------------------------------------ building
    def build(self):
        self._all = self._ways()
        for r in self.rooms:
            if r.kind != "bay":
                self._shell(r)
        self._dimmed = set()
        for d in self.doors:
            self._door(d)
            self._dimmer(d)
        for r in self.rooms:
            f = getattr(self, "_" + r.kind, None)
            if f:
                f(r)
        return self

    def put(self, solid, at, yaw=0.0, block=None, loose=""):
        """A thing on the floor, and what it keeps clear (half sizes x, z). loose: its kind, if it's only standing
        there."""
        m = place(at, yaw=yaw)
        self.solid.lay(loose, solid, m) if loose else self.solid.merge(solid, m)
        if block:
            c, s = abs(math.cos(math.radians(yaw))), abs(math.sin(math.radians(yaw)))
            w, d = block[0] * c + block[1] * s, block[0] * s + block[1] * c
            self.blocks.append((at[0] - w, at[2] - d, at[0] + w, at[2] + d))

    def spot(self, kind, at, yaw, what="", room=""):
        self.spots.append(Spot(kind, tuple(float(v) for v in at), float(yaw), what, room))

    def _shell(self, r):
        k, s, rng = self.kit, self.solid, self.rng
        w, d = r.size
        cx, cz = r.middle
        fancy = self.detail > 0.4
        # the floor: slabs in a frame, and a strip down the middle of what's long
        s.quads([[(r.x0, r.y - 0.02, r.z1), (r.x1, r.y - 0.02, r.z1), (r.x1, r.y - 0.02, r.z0),
                  (r.x0, r.y - 0.02, r.z0)]], k["dark"], 0.8)
        nx, nz = max(1, round(w / 2.4)), max(1, round(d / 2.4))
        if nx * nz > 900:
            nx, nz = max(1, round(w / 6)), max(1, round(d / 6))
        X, Z = np.meshgrid((np.arange(nx) + 0.5) / nx * w + r.x0, (np.arange(nz) + 0.5) / nz * d + r.z0, indexing="ij")
        at = np.stack([X.ravel(), np.full(X.size, r.y - 0.02), Z.ravel()], -1)
        hue = np.clip(np.array(k["floor"][1])[None] * rng.uniform(0.9, 1.08, (len(at), 1)), 0, 1)
        s.boxes(at, np.repeat([(w / nx - 0.03, 0.04, d / nz - 0.03)], len(at), 0), (k["floor"][0], (1, 1, 1)), 0.008,
                tint=hue)
        # the ceiling, with its lights
        t = r.y + r.high
        s.quads([[(r.x0, t, r.z0), (r.x1, t, r.z0), (r.x1, t, r.z1), (r.x0, t, r.z1)]], k["dark"], 0.6)
        lx, lz = max(1, round(w / 5.0)), max(1, round(d / 5.0))
        while lx * lz > 60:
            lx, lz = max(1, lx // 2), max(1, lz // 2)
        along = d >= w
        for i in range(lx):
            for j in range(lz):
                p = (r.x0 + (i + 0.5) * w / lx, t, r.z0 + (j + 0.5) * d / lz)
                a = (min(0.5, w * 0.2), 0.06, min(2.4, d / lz * 0.62)) if along else (min(2.4, w / lx * 0.62), 0.06,
                                                                                      min(0.5, d * 0.2))
                if self.style in ("aumbrel", "grown", "cut", "genome"):
                    big = min(1.1, w / lx * 0.3, d / lz * 0.3)
                    s.lathe([(big, 0), (big * 1.1, -0.05), (big * 0.96, -0.09), (big * 0.9, -0.04)], k["trim"],
                            6 if self.style == "cut" else 28,
                            place(p, pitch=180) @ place((0, 0.0, 0)), 5.0 if self.style == "cut" else 30.0)
                    s.disc(big * 0.92, ("lit", k["light"], 1.6), (p[0], p[1] - 0.03, p[2]), (0, -1, 0),
                           6 if self.style == "cut" else 28)
                else:
                    s.box((a[0] + 0.12, 0.10, a[2] + 0.12), k["trim"] if self.style == "engine" else k["wall"], 0.02,
                          (p[0], t - 0.03, p[2]))
                    s.box(a, ("lit", k["light"], 1.6), 0.0, (p[0], t - 0.065, p[2]))
                self.lamps.append(((p[0], t - 0.35, p[2]), tuple(c * (1.7 + 0.16 * r.high) for c in k["light"]),
                                   max(5.0, 1.5 * max(w / lx, d / lz, r.high))))
        # beams under it
        n = max(1, round((d if along else w) / 3.4))
        for i in range(n + 1):
            q = (r.z0 if along else r.x0) + (d if along else w) * i / n
            b = 0.16 + 0.02 * r.high
            if along:
                s.box((w, b, b * 1.1), k["wall"], 0.03, (cx, t - b / 2, np.clip(q, r.z0 + b / 2, r.z1 - b / 2)))
            else:
                s.box((b * 1.1, b, d), k["wall"], 0.03, (np.clip(q, r.x0 + b / 2, r.x1 - b / 2), t - b / 2, cz))
        for side in "nsew":
            self._wall(r, side, fancy)

    def _wall(self, r, side, fancy):
        """One wall, from inside: panels between posts, with gaps for its doors and glass where there's a view."""
        k, s, rng = self.kit, Solid(), self.rng
        w, d = r.size
        long = w if side in "ns" else d
        # its own axes: x along it (0 to long), y up, z out into the room
        yaw, at = {
            "n": (0, (r.x0, r.y, r.z0)), "s": (180, (r.x1, r.y, r.z1)), "w": (90, (r.x0, r.y, r.z1)),
            "e": (-90, (r.x1, r.y, r.z0))
        }[side]
        holes = []
        for q in self.doors:
            if q["axis"] == ("z" if side in "ns" else "x"):
                line = {"n": r.z0, "s": r.z1, "w": r.x0, "e": r.x1}[side]
                on = abs(q["hi"] - line) < 0.02 if side in "nw" else abs(q["lo"] - line) < 0.02
                lo, hi = (r.x0, r.x1) if side in "ns" else (r.z0, r.z1)
                if on and lo < q["at"] < hi:
                    u = q["at"] - lo
                    u = u if side in "ne" else long - u
                    holes.append((u - q["wide"] / 2, u + q["wide"] / 2, q["high"]))
        holes.sort()
        h = r.high
        glass = side in r.look
        spans, x = [], 0.0
        for a, b, top in holes:
            spans.append((x, a, 0.0))
            spans.append((a, b, top))
            x = b
        spans.append((x, long, 0.0))
        for a, b, low in spans:
            if b - a < 0.02 or h - low < 0.05:
                continue
            if glass and not low and b - a > 1.2:
                y0, y1 = h * 0.20, h * 0.86
                s.quads([[(a, 0, 0), (b, 0, 0), (b, y0, 0), (a, y0, 0)], [(a, y1, 0), (b, y1, 0), (b, h, 0),
                                                                          (a, h, 0)]], k["wall"], 0.7)
                if self.screens:  # (cameras on the hull, on screens from wall to wall: its glow says so)
                    s.quads([[(a, y0, -0.02), (b, y0, -0.02), (b, y1, -0.02), (a, y1, -0.02)]],
                            ("glass", (0.05, 0.07, 0.09), SCREEN))
                else:
                    s.quads([[(a, y0, -0.02), (b, y0, -0.02), (b, y1, -0.02), (a, y1, -0.02)]],
                            ("glass", (0.05, 0.07, 0.09), CLEAR))
                n = max(1, round((b - a) / 3.4))
                n += n % 2 == 0 and r.kind in ("cockpit", "bridge")  # (no post dead ahead)
                for i in range(n + 1):
                    x = a + (b - a) * i / n
                    s.box((0.12, y1 - y0, 0.18), k["dark"], 0.02, (np.clip(x, a + 0.06, b - 0.06), (y0 + y1) / 2, 0.02))
                s.boxes([((a + b) / 2, y0, 0.08), ((a + b) / 2, y1, 0.05)], [(b - a, 0.10, 0.34), (b - a, 0.12, 0.22)],
                        k["trim"], 0.02)
                continue
            # (a little behind the panels' backs, for whoever looks at it from outside)
            s.quads([[(a, low, -0.015), (b, low, -0.015), (b, h, -0.015), (a, h, -0.015)]], k["dark"], 0.6)
            n = max(1, round((b - a) / 1.7))
            cell = (b - a) / n
            rows = [(0.16, h * 0.36), (h * 0.36 + 0.05, h * 0.78),
                    (h * 0.78 + 0.05, h - 0.08)] if not low else [(low + 0.10, h - 0.06)]
            at_, size, tint = [], [], []
            for i in range(n):
                for j, (y0, y1) in enumerate(rows):
                    if y1 - y0 < 0.08:
                        continue
                    thin = 0.05 + 0.03 * (j == 0)
                    at_.append((a + (i + 0.5) * cell, (y0 + y1) / 2, thin / 2)), size.append(
                        (cell - 0.05, y1 - y0 - 0.02, thin))
                    c = np.array(k["wall"][1]) * float(rng.uniform(0.92, 1.05)) * (0.72 if j == 0 else 1.0)
                    if self.style == "patched" and rng.random() < 0.3:
                        c = np.array(GOODS[int(rng.integers(6))]) * 0.7 + 0.1
                    tint.append(np.clip(c, 0, 1))
            s.boxes(at_, size, (k["wall"][0], (1, 1, 1)), 0.018, tint=np.array(tint))
            if low or not fancy:
                continue
            s.box((b - a, 0.14, 0.10), k["dark"], 0.02, ((a + b) / 2, 0.07, 0.05))
            s.box((b - a, 0.05, 0.10), k["trim"], 0.01, ((a + b) / 2, h * 0.78 + 0.02, 0.05))
            for i in range(n + 1):  # posts
                if i % 2 == 0 or n < 3:
                    x = float(np.clip(a + i * cell, a + 0.08, b - 0.08))
                    if self.style in ("aumbrel", "grown", "genome"):
                        y = np.linspace(0, h - 0.05, 9)
                        s.tube(np.stack([np.full(9, x), y, 0.06 + 0.35 * (y / h)**5], -1), 0.075, k["trim"], 10)
                    elif self.style == "cut":
                        s.lathe([(0.12, 0), (0.17, h * 0.45), (0.10, h)], k["trim"], 5, place((x, 0, 0.02)), 5.0)
                    else:
                        s.box((0.16, h, 0.20), k["wall"], 0.03, (x, h / 2, 0.08))
                        s.box((0.05, h * 0.5, 0.02), ("lit", k["light"], 0.5) if i % 4 == 0 else k["dark"], 0.004,
                              (x, h * 0.5, 0.185))
            for i in range(n):  # and things on it
                x, q = a + (i + 0.5) * cell, rng.random()
                if self.style in ("grown", "cut"):
                    if q < 0.3:
                        s.ball(0.10, ("lit", k["light"], 0.8), (x, h * 0.62, 0.08), 6, 6 if self.style == "cut" else 14,
                               (1, 1.5, 0.5))
                elif q < 0.13:
                    s.box((0.62, 0.38, 0.05), k["dark"], 0.012, (x, h * 0.55, 0.07))
                    s.box((0.56, 0.32, 0.01), ("lit", (0.15, 0.45, 0.60), 0.8), 0, (x, h * 0.55, 0.097))
                    s.boxes([(x - 0.20 + 0.10 * j, h * 0.55 - 0.10 + 0.04 * (j * 7 % 4), 0.104) for j in range(5)],
                            [(0.05, 0.06 + 0.04 * (j * 7 % 4), 0.004) for j in range(5)],
                            ("lit", (0.5, 0.95, 1.0), 1.0))
                elif q < 0.25:
                    s.box((0.7, 0.34, 0.06), ("grille", (0.5, 0.5, 0.52)), 0.015, (x, h * 0.20, 0.09))
                elif q < 0.34:
                    s.boxes([(x + 0.09 * (j - 1), h * 0.55, 0.10) for j in range(3)], [(0.045, h * 0.40, 0.06)] * 3,
                            ("metal", (0.6, 0.6, 0.62)), 0.02)
                elif q < 0.40:
                    s.box((0.34, 0.46, 0.14), k["trim"], 0.02, (x, h * 0.5, 0.10))
                    s.box((0.10, 0.04, 0.02), ("lit", (0.3, 1.0, 0.4), 1.2), 0.004, (x, h * 0.5 + 0.14, 0.175))
        self.solid.merge(s, place(at, yaw=yaw))

    def _door(self, d):
        k, s = self.kit, Solid()
        m, deep, w, h = (d["lo"] + d["hi"]) / 2, d["hi"] - d["lo"], d["wide"], d["high"]
        t = deep / 2 + 0.10
        # its own axes: z through it
        s.quads([[(-w / 2, 0.0, t), (w / 2, 0.0, t), (w / 2, 0.0, -t), (-w / 2, 0.0, -t)]], k["floor"], 0.7)
        s.quads([[(-w / 2, h, -t), (w / 2, h, -t), (w / 2, h, t),
                  (-w / 2, h, t)], [(-w / 2, 0, t), (-w / 2, 0, -t), (-w / 2, h, -t),
                                    (-w / 2, h, t)], [(w / 2, 0, -t), (w / 2, 0, t), (w / 2, h, t), (w / 2, h, -t)]],
                k["dark"], 0.6)
        for z in (-t - 0.02, t + 0.02):
            s.boxes([(-w / 2 - 0.10, h / 2, z), (w / 2 + 0.10, h / 2, z), (0, h + 0.09, z)], [(0.22, h, 0.24),
                                                                                              (0.22, h, 0.24),
                                                                                              (w + 0.42, 0.20, 0.24)],
                    k["trim"], 0.03)
            s.box((w * 0.5, 0.05, 0.26), ("lit", k["light"], 1.2), 0.006, (0, h + 0.09, z))
        if not d["open"]:  # the leaves stand open, let into the walls
            s.boxes([(x * (w / 2 - 0.05), h / 2, 0) for x in (-1, 1)], [(0.10, h * 0.98, 0.09)] * 2, k["wall"], 0.015)
        at = (d["at"], d["y"] + 0.001, m) if d["axis"] == "z" else (m, d["y"] + 0.001, d["at"])
        self.solid.merge(s, place(at, yaw=0 if d["axis"] == "z" else 90))
        self.lamps.append(((at[0], d["y"] + h - 0.2, at[2]), tuple(1.2 * c for c in k["light"]), 3.0))

    # ------------------------------------------------------------------ furniture
    def _chair(self, big=1.0):
        k, s = self.kit, Solid()
        s.lathe([(0.24, 0), (0.24, 0.03), (0.05, 0.06), (0.04, 0.38)], ("metal", (0.55, 0.55, 0.58)), 18)
        s.box((0.50 * big, 0.10, 0.48), k["seat"], 0.03, (0, 0.43, 0.0))
        s.box((0.48 * big, 0.66, 0.10), k["seat"], 0.03, (0, 0.80, -0.24), (0.8, 1), (0, -0.06))
        s.box((0.30, 0.16, 0.09), k["seat"], 0.03, (0, 1.20, -0.32))
        if big > 1.05:
            for x in (-0.31, 0.31):
                s.box((0.09, 0.06, 0.40), k["dark"], 0.015, (x, 0.66, -0.02))
                s.box((0.05, 0.20, 0.05), k["dark"], 0.01, (x, 0.54, -0.10))
        return s

    @staticmethod
    def _faces(w, screens, seats=()):
        """Where a desk's screens are on it: [(the middle of a frame, facing +Z; how wide its picture is)]. With seats
        (their x), there are two before each, to the left and right of what's steered with."""
        if seats:
            wide = min(0.62, (w / len(seats) - 0.16) / 2)
            return [(place((x + e * (wide / 2 + 0.08), 1.12, -0.18), pitch=-12, yaw=-e * 16), wide)
                    for x in seats for e in (-1, 1)]
        xs = [(i + 0.5) / screens * w - w / 2 for i in range(screens)]
        return [(place((x, 1.12, -0.18), pitch=-12, yaw=(-x / max(w, 0.1)) * 40), w / screens * 0.80) for x in xs]

    def _dials(self, w, seats, at):
        """Keeps in .dials where the two before the first seat of a desk that stands there are, for a game to put its
        own pictures on: [(4x4: a picture's middle, facing +Z, just clear of what's painted there; how wide; how
        high)], the left one first."""
        self.dials = [(place(at) @ q @ place((0, 0, 0.041)), wide, 0.36) for q, wide in self._faces(w, 2, seats)[:2]]

    def _console(self, w=1.6, screens=2, seats=()):
        """A desk of controls; one stands or sits on its +Z side. seats: see _faces()."""
        k, s, rng = self.kit, Solid(), self.rng
        s.box((w, 0.72, 0.50), k["wall"], 0.03, (0, 0.36, -0.10), (1, 0.8))
        s.box((w, 0.07, 0.62), k["dark"], 0.02, (0, 0.78, 0.0))
        m = place((0, 0.86, 0.02), pitch=22)
        n = int(w / 0.09)
        for j in range(3):
            c = [((0.25, 0.8, 1.0), (1.0, 0.6, 0.2), (0.4, 1.0, 0.5))[int(v)] for v in rng.integers(0, 3, n)]
            for i in range(0, n, 2):
                s.box((0.045, 0.015, 0.03), ("lit", c[i], 0.9) if rng.random() < 0.5 else
                      ("composite", (0.4, 0.4, 0.42)), 0.003,
                      ((i + 0.5) / n * w * 0.9 - w * 0.45, -0.035, 0.12 - j * 0.07), matrix=m)
        for i, (q, wide) in enumerate(self._faces(w, screens, seats)):
            s.box((wide + 0.05, 0.42, 0.05), k["dark"], 0.012, matrix=q)
            s.box((wide, 0.36, 0.01), ("lit", (0.08, 0.26, 0.38) if i % 2 == 0 else
                                                     (0.30, 0.20, 0.08), 0.9), 0, (0, 0, 0.026), matrix=q)
            ww = wide * 0.87
            pts = np.stack([
                np.linspace(-ww / 2, ww / 2, 14), 0.10 * np.sin(np.arange(14) * 1.1 + i) * np.cos(np.arange(14) * 0.7),
                np.full(14, 0.034)
            ], -1)
            s.tube(pts @ q[:3, :3].T + q[:3, 3], 0.004, ("lit", (0.4, 0.95, 1.0) if i % 2 == 0 else
                                                         (1.0, 0.75, 0.3), 1.6), 4)
        return s

    def _crate(self, size, colour=None):
        s = Solid()
        c = ("paint", colour if colour is not None else GOODS[int(self.rng.integers(6))])
        w, h, d = size
        s.box((w * 0.96, h * 0.94, d * 0.96), c, 0.02, (0, h / 2, 0))
        e = min(size) * 0.10
        s.boxes([(x * (w - e) / 2, h / 2, z * (d - e) / 2) for x in (-1, 1) for z in (-1, 1)], [(e, h, e)] * 4,
                ("metal", (0.4, 0.4, 0.42)), 0.01)
        s.boxes([(0, y, z * (d - e) / 2) for y in (e / 2, h - e / 2) for z in (-1, 1)], [(w, e, e)] * 4,
                ("metal", (0.4, 0.4, 0.42)), 0.01)
        s.box((w * 0.30, h * 0.18, d * 1.0), ("composite", (0.75, 0.75, 0.72)), 0.004, (0, h * 0.62, 0))
        return s

    def _plant(self, big=1.0):
        from . import wild
        k, s = self.kit, Solid()
        s.lathe([(0.30, 0), (0.40, 0.05), (0.42, 0.45), (0.37, 0.47), (0.35, 0.38), (0, 0.38)], k["wall"], 24,
                place(size=big))
        kind = str(self.rng.choice(["fern", "bulb", "palm", "shroom"]))
        hue = (0.20, 0.42,
               0.18) if self.style in ("league", "patched",
                                       "aumbrel") else tuple(np.clip(np.array(self.kit["trim"][1]) * 0.9, 0, 1))
        s.merge(
            wild.plant(kind, int(self.rng.integers(99)), (hue, (0.34, 0.25, 0.18)),
                       {"fern": 0.9, "bulb": 1.2, "palm": 2.0, "shroom": 0.9}[kind] * big, 0.7),
            place((0, 0.38 * big, 0)))
        return s

    def _table(self, r=0.5):
        k, s = self.kit, Solid()
        s.lathe([(0.26, 0), (0.26, 0.03), (0.05, 0.07), (0.05, 0.70), (r, 0.71), (r, 0.75), (0, 0.75)], k["dark"], 28)
        s.lathe([(r * 1.005, 0.715), (r * 1.02, 0.725), (r * 1.02, 0.74), (r * 1.005, 0.748)], k["trim"], 28)
        for i in range(int(self.rng.integers(1, 4))):
            t = i * 2.1
            s.lay("cup", _cup(GOODS[i % 6]), place((math.sin(t) * r * 0.55, 0.75, math.cos(t) * r * 0.55)))
        if r > 0.55:
            s.lay("pad", _pad(), place((r * 0.42, 0.75, -r * 0.30), yaw=35))
        return s

    def _counter(self, w, what):
        """A counter with someone behind it (they face +Z), and its goods."""
        k, s, rng = self.kit, Solid(), self.rng
        s.box((w, 1.0, 0.62), k["wall"], 0.03, (0, 0.5, 0))
        s.box((w + 0.12, 0.07, 0.76), k["dark"], 0.02, (0, 1.03, 0))
        s.box((w * 0.94, 0.05, 0.02), ("lit", k["light"], 1.0), 0.004, (0, 0.90, 0.318))
        n = max(2, int(w / 0.8))
        s.boxes([((i + 0.5) / n * w - w / 2, 0.45, 0.315) for i in range(n)], [(w / n * 0.86, 0.66, 0.02)] * n,
                k["trim"] if what != "bar" else k["dark"], 0.01)
        for i in range(int(w * 1.6)):
            x = float(rng.uniform(-w * 0.46, w * 0.46))
            if abs(x) < 0.35:
                continue
            c = GOODS[int(rng.integers(6))]
            if what == "bar":
                s.lay("bottle", _bottle(c), place((x, 1.065, -0.18)))
            else:
                b = rng.uniform(0.08, 0.22, 3)
                at = place((x, 1.065 + b[1] / 2, float(rng.uniform(-0.2, 0.15))))
                s.lay("box", Solid().box(b, ("composite", c), 0.012), at)
        return s

    def _shelf(self, w, high=2.1):
        k, s, rng = self.kit, Solid(), self.rng
        s.boxes([(x * w / 2, high / 2, 0) for x in (-1, 1)], [(0.06, high, 0.40)] * 2, k["dark"], 0.01)
        for j in range(4):
            y = 0.10 + j * (high - 0.15) / 4
            s.box((w, 0.04, 0.40), k["dark"], 0.008, (0, y, 0))
            x = -w / 2 + 0.12
            while x < w / 2 - 0.16:
                b = rng.uniform((0.10, 0.12, 0.14), (0.30, 0.36, 0.30))
                c = GOODS[int(rng.integers(6))]
                if rng.random() < 0.3:
                    tin = Solid().lathe([(0, 0), (b[0] * 0.4, 0), (b[0] * 0.4, b[1] * 0.8), (b[0] * 0.3, b[1]),
                                         (0, b[1])], ("metal", c), 14)
                    s.lay("tin", tin, place((x + b[0] / 2, y + 0.02, 0)))
                else:
                    s.lay("box", Solid().box(b, ("composite", c), 0.012), place((x + b[0] / 2, y + 0.02 + b[1] / 2, 0)))
                x += b[0] + float(rng.uniform(0.02, 0.15))
        return s

    def _hollow(self, w, h, d, y=0.0, t=0.02):
        """A cupboard with nothing in it and no front, its back at z = -d / 2."""
        s, k = Solid(), self.kit
        s.boxes([(-(w - t) / 2, y + h / 2, 0), ((w - t) / 2, y + h / 2, 0), (0, y + h / 2, -(d - t) / 2)],
                [(t, h, d), (t, h, d), (w - 2 * t, h, t)], k["wall"], 0.004)
        s.boxes([(0, y + t / 2, 0), (0, y + h - t / 2, 0)], [(w - 2 * t, t, d - t)] * 2, k["dark"], 0.004)
        return s

    def _locker(self, w=0.58, h=1.96, d=0.50):
        """A tall one with a door, a shelf and somebody's things in it. It opens toward +Z."""
        k, s, rng = self.kit, self._hollow(w, h, d), self.rng
        s.box((w - 0.04, 0.02, d - 0.05), k["dark"], 0.004, (0, 1.45, 0))
        s.tube([(-w / 2 + 0.02, 1.36, 0), (w / 2 - 0.02, 1.36, 0)], 0.010, ("metal", (0.7, 0.7, 0.7)), 8)
        for i in range(2):  # a coat or two
            s.box((0.15, 0.86, 0.36), ("cloth", GOODS[int(rng.integers(6))]), 0.05, (-0.12 + i * 0.19, 0.92, 0),
                  (0.55, 0.85))
        for x, kind in ((-0.17, "box"), (0.02, "bottle"), (0.16, "cup")):
            if rng.random() < 0.7:
                if kind == "box":
                    s.lay("box", Solid().box((0.17, 0.12, 0.24), ("composite", GOODS[int(rng.integers(6))]), 0.012),
                          place((x, 1.521, 0.0)))
                elif kind == "bottle":
                    s.lay("bottle", _bottle(GOODS[int(rng.integers(6))]), place((x, 1.461, 0.02)))
                else:
                    s.lay("cup", _cup(GOODS[int(rng.integers(6))]), place((x, 1.461, 0.06)))
        leaf, high = Solid(), h - 0.05
        leaf.box((w - 0.03, high, 0.022), k["wall"], 0.006, ((w - 0.03) / 2, high / 2, 0.011))
        leaf.boxes([((w - 0.03) / 2, high - 0.16 - 0.05 * i, 0.024) for i in range(4)], [(w * 0.5, 0.014, 0.006)] * 4,
                   k["dark"], 0.002)
        leaf.box((0.03, 0.22, 0.035), ("metal", (0.7, 0.7, 0.7)), 0.008, (w - 0.09, high * 0.5, 0.036))
        s.hang("door", leaf, place((-(w - 0.03) / 2, 0.025, d / 2)), (0, 1, 0), (0.0, -1.9))
        return s

    def _drawers(self, w, h, d, n=3):
        """A chest of drawers that come out toward +Z."""
        k, s = self.kit, self._hollow(w, h, d)
        high = (h - 0.05) / n
        for i in range(n):
            q = Solid()
            deep, wide, tall = d - 0.06, w - 0.07, high * 0.7
            q.box((w - 0.03, high - 0.012, 0.022), k["wall"], 0.005, (0, high / 2, 0.011))
            q.box((min(0.16, w * 0.4), 0.018, 0.03), ("metal", (0.7, 0.7, 0.7)), 0.006, (0, high * 0.66, 0.036))
            q.boxes([(0, 0.022, -deep / 2), (0, 0.02 + tall / 2, -deep), (-wide / 2, 0.02 + tall / 2, -deep / 2),
                     (wide / 2, 0.02 + tall / 2, -deep / 2)],
                    [(wide, 0.012, deep), (wide, tall, 0.012), (0.012, tall, deep), (0.012, tall, deep)],
                    k["dark"], 0.002)
            y = 0.025 + i * high
            s.hang("drawer", q, place((0, y, d / 2)), (0, 0, 1), (0.0, d * 0.72), True)
            if i == n - 1:  # (what's in the top one)
                s.lay("tin", Solid().lathe([(0, 0), (0.035, 0), (0.035, 0.07), (0, 0.07)],
                                           ("metal", GOODS[int(self.rng.integers(6))]), 14),
                      place((wide * 0.2, y + 0.029, d / 2 - deep * 0.5)))
        return s

    def _dimmer(self, d):
        """By a door, a lever on the wall of each room that it's a door of: it turns that room's lights down."""
        for name in d["rooms"]:
            r = self.room_of(name)
            if name in self._dimmed or r.kind in ("bay", "corridor", "lift", "hall", "cockpit") or name == "out":
                continue
            z = d["axis"] == "z"
            m, deep, mid = (d["lo"] + d["hi"]) / 2, d["hi"] - d["lo"], r.middle[1 if z else 0]
            side = {(True, True): "n", (True, False): "s", (False, True): "w", (False, False): "e"}[z, mid > m]
            if side in r.look:
                continue
            lo, hi = (r.x0, r.x1) if z else (r.z0, r.z1)
            for x in (1, -1):
                far = x * (d["wide"] / 2 + 0.44)
                along = d["at"] + far * (1 if z else -1) * (1 if mid > m else -1)
                if lo + 0.25 < along < hi - 0.25:
                    break
            else:
                continue
            self._dimmed.add(name)
            at = (d["at"], r.y + 1.12, m) if z else (m, r.y + 1.12, d["at"])
            k, s = self.kit, Solid()
            s.box((0.15, 0.30, 0.20), k["dark"], 0.015, (0, 0, 0.0))
            s.box((0.035, 0.22, 0.012), ("composite", (0.05, 0.05, 0.05)), 0.003, (0, 0, 0.101))
            s.box((0.06, 0.012, 0.01), ("lit", k["light"], 1.4), 0.002, (0, 0.128, 0.102))
            arm = Solid().box((0.018, 0.024, 0.15), ("metal", (0.7, 0.7, 0.72)), 0.004, (0, 0, 0.075))
            arm.ball(0.026, k["trim"], (0, 0, 0.165), 8, 14)
            s.hang("lever", arm, place((0, 0, 0.085), pitch=-35), (1, 0, 0), (0.0, 1.22), False, name)
            self.solid.merge(s, place(at, yaw=(0 if z else 90) + (0 if mid > m else 180)) @
                             place((far, 0, deep / 2 + 0.09)))

    # -- each kind of room
    def _against(self, r, side, along, off):
        """A place `off` metres out from the middle of a wall (along: -0.5 to 0.5 of it), and the yaw into the room."""
        cx, cz = r.middle
        w, d = r.size
        return {
            "n": ((cx + along * w, r.y, r.z0 + off), 0.0), "s": ((cx + along * w, r.y, r.z1 - off), 180.0),
            "w": ((r.x0 + off, r.y, cz + along * d), 90.0), "e": ((r.x1 - off, r.y, cz + along * d), -90.0)
        }[side]

    def _free(self, r):
        """The room's sides, those without a door first."""
        used = {s: 0 for s in "nsew"}
        for d in self.doors:
            if r.name in d["rooms"]:
                m = (d["lo"] + d["hi"]) / 2
                if d["axis"] == "z":
                    used["n" if abs(m - r.z0) < abs(m - r.z1) else "s"] += 1
                else:
                    used["w" if abs(m - r.x0) < abs(m - r.x1) else "e"] += 1
        return sorted("nwes", key=lambda s: used[s])

    def _clear(self, x, z, r=0.8):
        """Whether a thing at a place would leave the doors free."""
        for d in self.doors:
            for m in (d["lo"] - 1.0, d["hi"] + 1.0):
                p = (d["at"], m) if d["axis"] == "z" else (m, d["at"])
                if abs(p[0] - x) < d["wide"] / 2 + r and abs(p[1] - z) < d["wide"] / 2 + r:
                    return False
        return True

    def _serve(self, r, what, side=None, w=None, shelves=True):
        side = side or self._free(r)[0]
        room = r.size[0] if side in "ns" else r.size[1]
        w = min(w or 3.2, room - 1.4)
        (x, y, z), yaw = self._against(r, side, 0.0, 1.75)
        self.put(self._counter(w, what), (x, y, z), yaw, (w / 2 + 0.05, 0.38))
        (x, y, z), yaw = self._against(r, side, 0.0, 1.0)
        self.spot("counter", (x, y, z), yaw, what, r.name)
        if shelves:
            (x, y, z), yaw = self._against(r, side, 0.0, 0.30)
            self.put(self._shelf(min(w, room - 0.4), min(2.1, r.high - 0.4)), (x, y, z), yaw,
                     (min(w, room - 0.4) / 2, 0.22))

    def _shop(self, r):
        self._serve(r, "goods", w=4.0)
        for side in self._free(r)[1:3]:
            n = int((r.size[0] if side in "ns" else r.size[1]) / 3.2)
            for i in range(n):
                (x, y, z), yaw = self._against(r, side, (i + 0.5) / n - 0.5, 0.30)
                if self._clear(x, z, 1.2) and all(not (a - 1 < x < c + 1 and b - 1 < z < d + 1)
                                                  for a, b, c, d in self.blocks):
                    self.put(self._shelf(2.2, min(2.1, r.high - 0.4)), (x, y, z), yaw, (1.12, 0.22))
        self.spot("stand", (*(np.array(r.middle)[:1]), r.y, r.middle[1] + 0.4), 180.0, "", r.name)

    def _bar(self, r):
        self._serve(r, "bar", w=min(8.0, max(r.size) - 2))
        side = self._free(r)[0]
        n = 5
        for i in range(n):
            (x, y, z), yaw = self._against(r, side, 0.0, 2.55)
            t = (i - (n - 1) / 2) * 0.85
            x, z = (x + t, z) if side in "ns" else (x, z + t)
            s = Solid().lathe([(0.20, 0), (0.20, 0.03), (0.035, 0.06), (0.035, 0.68), (0.19, 0.70), (0.20, 0.78),
                               (0, 0.79)], self.kit["seat"], 20)
            self.put(s, (x, y, z), yaw, loose="stool")
        w, d = r.size
        for i in range(max(1, int(w // 3.4))):
            for j in range(max(1, int(d // 3.4))):
                x, z = r.x0 + (i + 0.5) * w / max(1, int(w // 3.4)), r.z0 + (j + 0.5) * d / max(1, int(d // 3.4))
                if not self._clear(x, z, 1.1) or any(a - 1.6 < x < c + 1.6 and b - 1.6 < z < e + 1.6
                                                     for a, b, c, e in self.blocks if (c - a) > 1.4 or (e - b) > 1.4):
                    continue
                self.put(self._table(0.55), (x, r.y, z), 0.0, (0.55, 0.55))
                for t in (float(self.rng.uniform(0, 60)), float(self.rng.uniform(150, 210))):
                    a = math.radians(t)
                    p = (x + math.sin(a) * 0.95, r.y, z + math.cos(a) * 0.95)
                    self.put(self._chair(), p, t + 180, loose="chair")
                    self.spot("sit", p, t + 180, "", r.name)

    def _office(self, r):
        self._serve(r, "missions", w=2.6, shelves=False)
        side = self._free(r)[0]
        self._chart(r, side, 3.4, 1.3)
        for i in (-0.3, 0.3):
            (x, y, z), yaw = self._against(r, self._free(r)[-1], i, 0.55)
            if self._clear(x, z):
                self.put(self._chair(), (x, y, z), yaw, (0.3, 0.3), "chair")
                self.spot("sit", (x, y, z), yaw, "", r.name)

    def _chart(self, r, side, w, h):
        """A map of stars on a wall."""
        (x, y, z), yaw = self._against(r, side, 0.0, 0.12)
        w = min(w, (r.size[0] if side in "ns" else r.size[1]) - 1.0)
        m, s = 1.10 + h / 2, Solid()
        s.box((w, h, 0.08), self.kit["dark"], 0.02, (0, m, 0))
        s.box((w * 0.96, h * 0.92, 0.02), ("lit", (0.05, 0.16, 0.26), 0.8), 0, (0, m, 0.045))
        n = int(16 * math.sqrt(w * h / 4))
        for i in range(n):
            s.ball(0.022, ("lit", (0.5, 0.9, 1.0) if i % 3 else (1.0, 0.6, 0.2), 2.0),
                   (w * 0.44 * math.sin(i * 2.4), m + h * 0.38 * math.sin(i * 1.7), 0.065), 5, 8)
        self.put(s, (x, y, z), yaw)

    def _yard(self, r):
        self._serve(r, "ships", w=2.8, shelves=False)
        cx, cz = r.middle  # a table with a ship standing in light over it
        s = Solid()
        s.lathe([(0.9, 0), (0.9, 0.5), (1.05, 0.62), (1.05, 0.72), (0.95, 0.76), (0, 0.76)], self.kit["dark"], 40)
        s.disc(0.92, ("lit", (0.2, 0.7, 1.0), 1.2), (0, 0.765, 0), sides=40)
        from . import hulls
        m = hulls.make(str(self.rng.choice(["fighter", "corvette", "shuttle", "courier"])), self.style, 1, 0.2)
        light, a = Solid(), Solid().merge(m.body, place((0, 1.35, 0), yaw=30, pitch=-8, size=1.5 / m.long))
        for pos, nor, uv, col, mat, idx in a.parts:  # (all of it light)
            col, mat = np.broadcast_to((0.25, 0.75, 1.0, 1.0), col.shape), np.broadcast_to((float(INDEX["lit"]), 0.35),
                                                                                           mat.shape)
            light.parts.append((pos, nor, uv, col, mat, idx))
        light.n = a.n
        s.merge(light)
        if self._clear(cx, cz + 1.5, 1.0):
            self.put(s, (cx, r.y, cz + min(1.6, r.size[1] * 0.18)), 0.0, (1.0, 1.0))

    def _workshop(self, r):
        self._serve(r, "crafting", w=2.6)
        for side in self._free(r)[1:3]:
            (x, y, z), yaw = self._against(r, side, 0.25, 0.55)
            if self._clear(x, z):
                s = self._console(1.6, 1)
                s.lathe([(0, 1.0), (0.05, 1.0), (0.05, 1.25), (0.09, 1.27), (0.09, 1.4), (0, 1.4)],
                        ("metal", (0.7, 0.7, 0.72)), 16, place((0.5, 0, 0.05)))
                # drawers with a tool on them, at the end that's away from the corner
                mid, m = self._against(r, side, 0.0, 0.55)[0], place((x, y, z), yaw=yaw)
                e = min((-1.02, 1.02), key=lambda q: math.dist((m @ (q, 0, 0, 1))[:3], mid))
                s.box((0.40, 0.05, 0.30), self.kit["dark"], 0.012, (e, 0.80, 0.02))
                s.merge(self._drawers(0.38, 0.77, 0.28), place((e, 0.0, 0.02)))
                s.lay("tool", tool("tool", self.style if self.style != "genome" else "league"),
                      place((e - 0.06, 0.852, -0.04), yaw=60, roll=90))
                self.put(s, (x, y, z), yaw, (0.85, 0.42))
                self.put(Solid(), (m @ (e, 0, 0.02, 1))[:3], yaw, (0.2, 0.16))
                self.spot("console", self._against(r, side, 0.25, 1.35)[0], yaw + 180, "crafting", r.name)

    def _medbay(self, r):
        side = self._free(r)[0]
        n = max(1, int((r.size[0] if side in "ns" else r.size[1]) / 2.6))
        for i in range(n):
            (x, y, z), yaw = self._against(r, side, (i + 0.5) / n - 0.5, 1.15)
            s = Solid()
            s.box((0.95, 0.45, 2.0), self.kit["wall"], 0.05, (0, 0.30, 0))
            s.box((0.86, 0.16, 1.9), ("cloth", (0.75, 0.80, 0.82)), 0.05, (0, 0.60, 0))
            s.lay("pillow", Solid().box((0.60, 0.12, 0.36), ("cloth", (0.9, 0.9, 0.9)), 0.05), place((0, 0.73, -0.70)))
            s.box((0.8, 0.5, 0.05), self.kit["dark"], 0.012, (0, 1.6, -1.0))
            s.box((0.74, 0.44, 0.01), ("lit", (0.08, 0.35, 0.22), 0.9), 0, (0, 1.6, -0.97))
            self.put(s, (x, y, z), yaw, (0.5, 1.05))
            self.spot("bed", (x, y + 0.68, z), yaw, "", r.name)
        (x, y, z), yaw = self._against(r, self._free(r)[1], 0.0, 1.0)
        self.spot("counter", (x, y, z), yaw, "healing", r.name)

    def _quarters(self, r):
        side = self._free(r)[0]
        room = r.size[0] if side in "ns" else r.size[1]
        n = max(1, int(room / 2.6))
        for i in range(n):
            (x, y, z), yaw = self._against(r, side, (i + 0.5) / n - 0.5, 0.62)
            s = Solid()
            for lv in range(2 if r.high > 2.6 else 1):
                b = 0.42 + lv * 1.15
                s.box((2.1, 0.16, 1.0), self.kit["wall"], 0.03, (0, b, 0))
                s.box((2.0, 0.14, 0.9), ("cloth", (0.30, 0.38, 0.52) if lv == 0 else (0.50, 0.32, 0.26)), 0.05,
                      (0, b + 0.14, 0))
                s.lay("pillow", Solid().box((0.40, 0.12, 0.62), ("cloth", (0.85, 0.85, 0.82)), 0.05),
                      place((-0.75, b + 0.26, 0)))
                s.box((0.30, 0.03, 0.02), ("lit", self.kit["light"], 1.2), 0.004, (-0.75, b + 0.75, -0.48))
            s.boxes([(x_, r.high * 0.42, z_) for x_ in (-1.08, 1.08) for z_ in (-0.46, 0.46)],
                    [(0.07, r.high * 0.84, 0.07)] * 4, self.kit["dark"], 0.01)
            self.put(s, (x, y, z), yaw, (1.12, 0.52))
            self.spot("bed", (x, y + 0.62, z), yaw + 90, "", r.name)
        side = self._free(r)[1]
        (x, y, z), yaw = self._against(r, side, 0.0, 0.32)
        if self._clear(x, z, 0.9):
            s = Solid()
            for i in range(3):
                s.merge(self._locker() if i < 2 else self._drawers(0.58, 0.92, 0.50), place(((i - 1) * 0.62, 0.0, 0.0)))
            self.put(s, (x, y, z), yaw, (0.95, 0.27))
        cx, cz = r.middle
        if min(r.size) > 4.4 and self._clear(cx, cz):
            self.put(self._table(0.5), (cx, r.y, cz), 0, (0.5, 0.5))

    def _bridge(self, r):
        cx, cz = r.middle
        w, d = r.size
        if "n" not in r.look and w > 5:
            self._chart(r, "n", w * 0.8, r.high - 1.9)
        s = self._chair(1.25)
        self.put(Solid().lathe([(1.3, 0), (1.3, 0.12), (1.2, 0.16), (0, 0.16)], self.kit["dark"], 40),
                 (cx, r.y, cz + d * 0.12), 0)
        self.put(s, (cx, r.y + 0.16, cz + d * 0.12), 180, (0.4, 0.4))
        self.spot("console", (cx, r.y + 0.16, cz + d * 0.12), 180, "helm", r.name)
        at = cx, r.y + 0.02, cz + d * 0.12 - 0.93        # the captain's own desk
        self.put(self._console(1.5, 2, (0.0, )), at, 0, (0.75, 0.36))
        self._dials(1.5, (0.0, ), at)
        n = max(1, min(4, int(w / 2.6)))
        for i in range(n):  # the crew's, facing the window (its far side)
            x = r.x0 + (i + 0.5) / n * w
            z = r.z0 + max(1.3, d * 0.2)
            self.put(self._console(1.9, 2), (x, r.y, z), 0, (1.0, 0.42))
            self.put(self._chair(), (x, r.y, z + 0.95), 180, (0.3, 0.3))
            self.spot("sit", (x, r.y, z + 0.95), 180, "crew", r.name)
        if d > 9:
            s = Solid()  # a table of stars
            s.lathe([(0.9, 0), (0.8, 0.7), (1.2, 0.8), (1.2, 0.9), (0, 0.9)], self.kit["dark"], 8, place(), 5.0)
            s.disc(1.1, ("lit", (0.08, 0.30, 0.45), 1.0), (0, 0.905, 0), sides=8)
            for i in range(24):
                t, q = i * 2.4, 0.95 * math.sqrt(i / 24)
                s.ball(0.02, ("lit", (0.7, 0.95, 1.0), 2.5),
                       (math.sin(t) * q, 1.05 + 0.25 * math.sin(i * 1.3), math.cos(t) * q), 5, 8)
            z = cz + d * 0.34
            if self._clear(cx, z):
                self.put(s, (cx, r.y, z), 0, (1.1, 1.1))
        for side, m in (("w", -1), ("e", 1)):
            (x, y, z), yaw = self._against(r, side, 0.0, 0.42)
            if self._clear(x, z, 1.0) and w > 5:
                self.put(self._console(2.0, 3), (x, y, z), yaw, (1.05, 0.42))

    def _cockpit(self, r):
        cx, _ = r.middle
        w = r.size[0]
        two = w > 2.6
        seats = (-0.75, 0.75) if two else (0.0, )
        for x in seats:
            self.put(self._chair(1.1), (cx + x, r.y, r.z0 + 1.55), 180, (0.3, 0.3))
            self.spot("console" if x <= 0 else "sit", (cx + x, r.y, r.z0 + 1.55), 180, "helm" if x <= 0 else "crew",
                      r.name)
        at = cx, r.y - 0.14, r.z0 + 0.62
        self.put(self._console(w * 0.86, 2, seats), at, 0, (w * 0.45, 0.42))
        self._dials(w * 0.86, seats, at)

    def _engine(self, r):
        cx, cz = r.middle
        w, d = r.size
        glow, s = {
            "league": (0.35, 0.65, 1.0), "aumbrel": (0.35, 0.95, 0.95), "grown": (0.45, 1.0, 0.35),
            "cut": (0.75, 0.4, 1.0), "engine": (1.0, 0.25, 0.12), "patched": (1.0, 0.55, 0.15)
        }[self.style], Solid()
        q, h = min(w, d) * 0.17, r.high
        small = min(w, d) < 8.0
        if small:  # against the far wall, out of the way
            q = min(0.6, min(w, d) * 0.15)
            (cx, _, cz), _ = self._against(r, self._free(r)[0], 0.0, q * 1.55)
        n = 6 if self.style == "cut" else 32
        s.lathe([(q * 1.5, 0), (q * 1.5, h * 0.12), (q * 1.1, h * 0.2), (q * 0.9, h * 0.22)], self.kit["wall"], n)
        s.lathe([(q * 0.8, h * 0.2), (q * 0.8, h * 0.8)], ("lit", glow, 1.8), n)
        s.lathe([(q * 0.9, h * 0.78), (q * 1.1, h * 0.8), (q * 1.4, h * 0.9), (q * 1.4, h)], self.kit["wall"], n)
        for y in (0.32, 0.5, 0.68):
            s.lathe([(q * 0.82, h * (y - 0.02)), (q * 1.0, h * (y - 0.015)), (q * 1.0, h * (y + 0.015)),
                     (q * 0.82, h * (y + 0.02))], ("metal", (0.6, 0.6, 0.62)), n)
        for i in range(4):
            t = i * math.pi / 2 + math.pi / 4
            x, z = math.sin(t), math.cos(t)
            s.tube([(x * q * 1.3, h * 0.1, z * q * 1.3), (x * q * 1.3, h * 0.92, z * q * 1.3)], q * 0.10,
                   ("metal", (0.55, 0.55, 0.58)), 12)
        self.put(s, (cx, r.y, cz), 0, (q * 1.5, q * 1.5))
        self.lamps.append(((cx, r.y + h * 0.5, cz), tuple(4.0 * c for c in glow), min(w, d) * 0.9))
        for side in self._free(r)[1:2] if small else self._free(r)[:3]:
            (x, y, z), yaw = self._against(r, side, 0.0, 0.48)
            if small or self._clear(x, z, 1.0):
                self.put(self._console(1.8, 2), (x, y, z), yaw, (0.95, 0.42))
                self.spot("console", self._against(r, side, 0.0, 1.25)[0], yaw + 180, "engine", r.name)
        for x in (r.x0 + 0.25, r.x1 - 0.25):
            y = r.y + h * 0.86
            self.solid.tube([(x, y, r.z0 + 0.1), (x, y, r.z1 - 0.1)], 0.11, ("metal", (0.6, 0.45, 0.3)), 12)
            self.solid.tube([(x, y - 0.3, r.z0 + 0.1), (x, y - 0.3, r.z1 - 0.1)], 0.07, self.kit["trim"], 10)

    def _cargo(self, r):
        w, d = r.size
        rng = self.rng
        n = int(d / 2.0)
        for side in (-1, 1):
            for i in range(n):
                z = r.z0 + (i + 0.5) / n * d
                x = (r.x0 + 0.85) if side < 0 else (r.x1 - 0.85)
                if rng.random() < 0.2 or not self._clear(x, z, 0.9):
                    continue
                y = 0.0
                for _ in range(int(rng.integers(1, max(2, int((r.high - 0.5) / 1.0) + 1)))):
                    size = (1.3, float(rng.uniform(0.7, 1.0)), min(1.7, d / n * 0.9))
                    self.put(self._crate(size), (x, r.y + y, z), float(rng.uniform(-3, 3)),
                             (0.70, size[2] / 2) if y == 0 else None)
                    y += size[1]
                if y < 1.9 and y + 0.6 < r.high:  # (something small on top, within reach)
                    for j, q in enumerate((-0.45, 0.30)[:1 + i % 2]):
                        one = self._crate((0.46, 0.36, 0.40), GOODS[(i * 2 + j + side) % 6])
                        self.put(one, (x + 0.12 * side * (j - 1), r.y + y, z + q), 14.0 * (i % 5 - 2), loose="crate")
        if w > 7:
            self.spot("stand", (r.middle[0], r.y, r.middle[1]), 0.0, "", r.name)

    def _guard(self, r):
        side = self._free(r)[0]
        (x, y, z), yaw = self._against(r, side, 0.0, 0.25)
        s = Solid()
        s.box((2.6, 1.5, 0.10), self.kit["dark"], 0.02, (0, 1.4, 0))
        for i in range(5):
            kind = "rifle" if i % 2 else "pistol"
            s.lay(kind, tool(kind, self.style), place(((i - 2) * 0.48, 1.2, 0.14), pitch=-90))
        self.put(s, (x, y, z), yaw)
        self._serve(r, "arms", self._free(r)[1], 2.0, False)
        cx, cz = r.middle
        if self._clear(cx, cz):
            self.put(self._table(0.6), (cx, r.y, cz), 0, (0.6, 0.6))

    def _corridor(self, r):
        w, d = r.size
        long = max(w, d)
        for i in range(int(long / 9)):
            t = (i + 0.5) / max(1, int(long / 9)) - 0.5
            side = ("w" if i % 2 else "e") if d > w else ("n" if i % 2 else "s")
            (x, y, z), yaw = self._against(r, side, t, 0.35)
            if min(w, d) > 2.4 and self._clear(x, z, 0.7):
                self.put(self._crate((0.7, 0.6, 0.5)), (x, y, z), yaw, (0.36, 0.28), "crate")

    def _hall(self, r):
        cx, cz = r.middle
        w, d = r.size
        rng = self.rng
        n = max(2, int(d / 7))
        for i in range(n):  # columns down both sides, benches and plants between
            z = r.z0 + (i + 0.5) / n * d
            for m in (-1, 1):
                x = cx + m * w * 0.30
                if w > 11 and self._clear(x, z, 0.9):
                    s = Solid()
                    if self.style == "cut":
                        s.lathe([(0.55, 0), (0.75, r.high * 0.4), (0.4, r.high)], self.kit["trim"], 6, None, 5.0)
                    elif self.style in ("aumbrel", "grown", "genome"):
                        s.lathe([(0.55, 0), (0.30, r.high * 0.25), (0.26, r.high * 0.6), (0.7, r.high * 0.95),
                                 (1.0, r.high)], self.kit["wall"], 28, None, 60)
                    else:
                        s.box((0.7, r.high, 0.7), self.kit["wall"], 0.08, (0, r.high / 2, 0))
                        s.box((0.8, 0.3, 0.8), self.kit["dark"], 0.04, (0, 0.15, 0))
                        s.boxes([(0, r.high * 0.5, q * 0.36) for q in (-1, 1)], [(0.12, r.high * 0.7, 0.02)] * 2,
                                ("lit", self.kit["light"], 1.0))
                    self.put(s, (x, r.y, z), 0, (0.4, 0.4))
                zz = z + d / n / 2
                if i < n - 1 and self._clear(x, zz, 1.4):
                    if rng.random() < 0.5:
                        self.put(self._plant(1.2), (x, r.y, zz), 0, (0.5, 0.5))
                    else:
                        s = Solid()
                        s.box((0.55, 0.12, 2.2), self.kit["seat"], 0.04, (0, 0.44, 0))
                        s.boxes([(0, 0.2, q) for q in (-0.8, 0.8)], [(0.45, 0.4, 0.12)] * 2, self.kit["dark"], 0.02)
                        self.put(s, (x, r.y, zz), 0, (0.3, 1.1))
                        self.spot("sit", (x, r.y, zz + 0.4), -90.0 * m, "", r.name)
        for i in range(max(2, int(d / 5))):
            self.spot("stand", (cx + float(rng.uniform(-0.2, 0.2)) * w, r.y, r.z0 + (i + 0.5) / max(2, int(d / 5)) * d),
                      float(rng.uniform(0, 360)), "", r.name)
        if w > 14 and d > 18:  # something in the middle of it
            s = Solid()
            s.lathe([(2.4, 0), (2.4, 0.35), (2.2, 0.45), (2.0, 0.45), (1.95, 0.3), (0, 0.3)], self.kit["wall"],
                    6 if self.style == "cut" else 48)
            s.disc(1.95, ("glass", (0.15, 0.45, 0.55), 0.1), (0, 0.38, 0), sides=40)
            from . import wild
            s.merge(
                wild.plant(
                    {"cut": "crystal", "grown": "bulb", "engine": "crystal"}.get(self.style, "tree"), 3,
                    ((0.24, 0.45, 0.20) if self.style in ("league", "patched", "aumbrel") else self.kit["trim"][1],
                     (0.35, 0.26, 0.2)), min(4.6, r.high * 0.72)), place((0, 0.3, 0)))
            self.put(s, (cx, r.y, cz), 0, (2.3, 2.3))

    def _market(self, r):
        w, d = r.size
        nx, nz = max(1, int(w / 5.5)), max(1, int(d / 5.0))
        for i in range(nx):
            for j in range(nz):
                x, z = r.x0 + (i + 0.5) / nx * w, r.z0 + (j + 0.5) / nz * d
                if not self._clear(x, z, 1.9):
                    continue
                s = self._counter(2.6, "goods")
                c = GOODS[int(self.rng.integers(6))]
                s.boxes([(q * 1.35, 1.2, p) for q in (-1, 1) for p in (0.3, -1.3)], [(0.06, 2.4, 0.06)] * 4,
                        self.kit["dark"], 0.01)
                y = np.linspace(-1.5, 0.75, 9)
                P = np.stack([
                    np.stack([np.full(9, q * 1.5), 2.42 + 0.16 * np.sin((y + 1.5) / 2.25 * math.pi), y], -1)
                    for q in np.linspace(-1, 1, 7)
                ])
                s.grid(P, ("cloth", c))
                yaw = 0.0 if j % 2 == 0 else 180.0
                self.put(s, (x, r.y, z), yaw, (1.4, 0.4))
                back = -0.85 if yaw == 0 else 0.85
                self.spot("counter", (x, r.y, z + back), yaw, "goods", r.name)
                self.spot("stand", (x + 0.4, r.y, z - back * 1.5), yaw + 180, "", r.name)

    def _garden(self, r):
        from . import wild
        w, d = r.size
        rng = self.rng
        for m in (-1, 1):
            x = r.middle[0] + m * w * 0.28
            s = Solid()
            bw = w * 0.30
            s.box((bw, 0.5, d * 0.84), self.kit["wall"], 0.04, (0, 0.25, 0))
            s.box((bw * 0.9, 0.05, d * 0.82), ("rock", (0.22, 0.16, 0.11)), 0.01, (0, 0.51, 0))
            for i in range(int(d * 1.4)):
                kind = str(rng.choice(["fern", "fern", "bulb", "shroom", "grass"]))
                hue = (0.18, float(rng.uniform(0.34, 0.5)), 0.16) if self.style in ("league", "patched",
                                                                                    "aumbrel") else self.kit["trim"][1]
                s.merge(
                    wild.plant(kind, int(rng.integers(40)), (hue, (0.4, 0.3, 0.2)), float(rng.uniform(0.4, 1.0)), 0.7),
                    place((float(rng.uniform(-0.4, 0.4)) * bw, 0.52, float(rng.uniform(-0.4, 0.4)) * d),
                          yaw=float(rng.uniform(0, 360))))
            self.put(s, (x, r.y, r.middle[1]), 0, (bw / 2, d * 0.42))
        self.spot("stand", (r.middle[0], r.y, r.middle[1]), 90.0, "", r.name)

    # -- those with a way in on any side: the middle of each wall is left free
    def _corners(self, r, off):
        """The four corners, `off` metres in from both walls: (x, z, the way to the middle: sx, sz)."""
        return [((r.x0 if x < 0 else r.x1) - x * off, (r.z0 if z < 0 else r.z1) - z * off, -x, -z)
                for x in (-1, 1) for z in (-1, 1)]

    def _bench(self, long=2.2):
        s = Solid()
        s.box((long, 0.12, 0.55), self.kit["seat"], 0.04, (0, 0.44, 0))
        s.boxes([(q * long * 0.37, 0.2, 0) for q in (-1, 1)], [(0.12, 0.4, 0.45)] * 2, self.kit["dark"], 0.02)
        return s

    def _mall(self, r):
        """A shop in each corner, open to the middle, and somewhere to sit."""
        k, rng = self.kit, self.rng
        big = min(r.size) * 0.5 - 4.2
        for i, (x, z, sx, sz) in enumerate(self._corners(r, big / 2 + 0.1)):
            what = ("goods", "arms", "goods", "crafting")[i]
            yaw = 90.0 * sx
            c = GOODS[(i * 2 + int(rng.integers(2))) % 6]
            s = Solid()  # +z: out towards the middle aisle
            high = min(3.4, r.high - 0.5)
            s.box((big, 0.30, big), k["trim"], 0.06, (0, high, 0))
            s.box((big + 0.1, 0.62, 0.16), ("paint", c), 0.03, (0, high - 0.1, big / 2))
            s.box((big * 0.86, 0.07, 0.03), ("lit", tuple(0.5 + 0.5 * v for v in c), 1.6), 0.01,
                  (0, high - 0.1, big / 2 + 0.09))
            s.boxes([(q * (big / 2 - 0.12), high / 2, big / 2 - 0.12) for q in (-1, 1)], [(0.24, high, 0.24)] * 2,
                    k["dark"], 0.04)
            for q in (-1, 1):  # its sides
                s.box((0.14, high, big - 0.5), k["wall"], 0.03, (q * (big / 2 - 0.07), high / 2, -0.1))
            s.merge(self._counter(big * 0.56, what), place((0, 0, big * 0.12)))
            for q in (-0.27, 0.27):
                s.merge(self._shelf(big * 0.46, 2.2), place((q * big, 0, -big / 2 + 0.4)))
            for q in (-0.36, 0.36):  # and what's on show in front
                s.box((big * 0.18, 0.5, 0.7), k["dark"], 0.04, (q * big, 0.25, big / 2 - 0.6))
                b = rng.uniform(0.25, 0.45, 3)
                s.lay("box", Solid().box(b, ("paint", GOODS[int(rng.integers(6))]), 0.03),
                      place((q * big, 0.5 + b[1] / 2, big / 2 - 0.6)))
            self.put(s, (x, r.y, z), yaw)
            m = place((x, r.y, z), yaw=yaw)
            for (a, b), (w, d) in (((0, big * 0.12), (big * 0.28 + 0.05, 0.36)), ((0, -big / 2 + 0.4), (big / 2, 0.3)),
                                   ((-big / 2 + 0.07, -0.1), (0.1, big / 2)), ((big / 2 - 0.07, -0.1), (0.1, big / 2)),
                                   ((-big * 0.36, big / 2 - 0.6), (big * 0.09, 0.35)),
                                   ((big * 0.36, big / 2 - 0.6), (big * 0.09, 0.35))):
                p = m @ (a, 0, b, 1)
                self.blocks.append((p[0] - d, p[2] - w, p[0] + d, p[2] + w))
            p, q = m @ (0, 0, -big * 0.10, 1), m @ (0.6, 0, big * 0.42, 1)
            self.spot("counter", p[:3], yaw, what, r.name)
            self.spot("stand", q[:3], yaw + 180, "", r.name)
            self.lamps.append((tuple((m @ (0, high - 0.4, 0, 1))[:3]), tuple(1.8 * v for v in k["light"]), big))
        cx, cz = r.middle
        self.put(self._plant(1.7), (cx, r.y, cz), 0, (0.7, 0.7))
        for a in range(4):
            t = math.radians(45 + 90 * a)
            p = (cx + 2.6 * math.sin(t), r.y, cz + 2.6 * math.cos(t))
            self.put(self._bench(), p, 45 + 90 * a, (0.75, 0.75))
            self.spot("sit", p, 45 + 90 * a, "", r.name)

    def _park(self, r):
        """Beds in the corners, trees in them, a pond in the middle and paths between."""
        from . import wild
        rng = self.rng
        big = min(r.size) * 0.5 - 3.4
        green = self.style not in ("cut", "engine")
        for x, z, sx, sz in self._corners(r, big / 2 + 0.3):
            s = Solid()
            s.box((big, 0.42, big), self.kit["wall"], 0.10, (0, 0.21, 0))
            s.box((big - 0.5, 0.06, big - 0.5), ("rock", (0.20, 0.15, 0.10)), 0.01, (0, 0.42, 0))
            for i in range(int(big * big * 0.55)):
                kind = str(rng.choice(["fern", "fern", "bulb", "grass", "grass", "shroom"]))
                hue = (float(rng.uniform(0.12, 0.30)), float(rng.uniform(0.34, 0.5)), 0.15) if green else \
                    self.kit["trim"][1]
                s.merge(wild.plant(kind, int(rng.integers(40)), (hue, (0.4, 0.3, 0.2)), float(rng.uniform(0.4, 1.1)),
                                   0.5), place((*(rng.uniform(-0.44, 0.44, 1) * big), 0.44, float(
                                       rng.uniform(-0.44, 0.44)) * big), yaw=float(rng.uniform(0, 360))))
            for i in range(2):
                p = (sx * big * (0.05 - 0.3 * i), 0.4, sz * big * (0.28 * i - 0.12))
                s.merge(wild.plant("tree", int(rng.integers(40)), ((0.20, 0.42, 0.16), (0.32, 0.24, 0.17)),
                                   min(5.5, r.high * float(rng.uniform(0.55, 0.75)))), place(p))
            self.put(s, (x, r.y, z), 0, (big / 2, big / 2))
        cx, cz = r.middle
        s = Solid()
        s.lathe([(1.9, 0), (1.9, 0.40), (1.75, 0.46), (1.6, 0.42), (1.55, 0.2), (0, 0.2)], self.kit["wall"], 48)
        s.disc(1.58, ("glass", (0.12, 0.40, 0.45), 0.1), (0, 0.32, 0), sides=40)
        self.put(s, (cx, r.y, cz), 0, (1.7, 1.7))
        for i, (dx, dz) in enumerate(((0, 1), (1, 0), (0, -1), (-1, 0))):
            q = r.size[1 if dz else 0] * 0.30
            p = (cx + dx * q + dz * 2.5, r.y, cz + dz * q - dx * 2.5)
            yaw = {(0, 1): -90.0, (1, 0): 0.0, (0, -1): 90.0, (-1, 0): 180.0}[dx, dz]
            self.put(self._bench(1.9), p, yaw, (0.95, 0.3))
            self.spot("sit", p, yaw, "", r.name)
        self.spot("stand", (cx + 2.4, r.y, cz + 1.0), -90.0, "", r.name)

    def _lookout(self, r):
        """Glass, seats that face it, and the stars on a table."""
        cx, cz = r.middle
        s = Solid()
        s.lathe([(0.9, 0), (0.7, 0.3), (0.72, 0.66), (1.05, 0.80), (1.05, 0.88), (0.96, 0.90), (0, 0.90)],
                self.kit["trim"], 44)
        s.disc(0.94, ("lit", (0.10, 0.22, 0.42), 0.9), (0, 0.905, 0), sides=40)
        for i in range(26):
            a, q = i * 2.399, 0.16 * math.sqrt(i + 1)
            s.ball(0.02 + 0.012 * (i % 3), ("lit", ((1.0, 0.85, 0.6), (0.6, 0.8, 1.0), (1.0, 0.5, 0.6))[i % 3], 2.4),
                   (math.sin(a) * q, 1.15 + 0.10 * math.sin(i * 1.7), math.cos(a) * q), 5, 8)
        self.put(s, (cx, r.y, cz), 0, (0.95, 0.95))
        for x, z, sx, sz in self._corners(r, 3.2):
            for yaw, dx, dz in ((-90.0 * sx, -0.7 * sx, 0.6 * sz), (0.0 if sz < 0 else 180.0, 0.9 * sx, -0.7 * sz)):
                p = (x + dx, r.y, z + dz)
                self.put(self._bench(2.4), p, yaw, (1.2, 0.3))
                self.spot("sit", p, yaw, "", r.name)
            self.put(self._plant(1.0), (x - 1.7 * sx, r.y, z - 1.7 * sz), 0, (0.42, 0.42))

    def _muster(self, r):
        """Marines': bunks in two corners, arms in the third, a mat to train on in the last."""
        k = self.kit
        at = self._corners(r, 3.6)
        for n, (x, z, sx, sz) in enumerate(at):
            if n < 2:
                for i in range(3):
                    s = Solid()
                    for b in (0.42, 1.55):
                        s.box((2.1, 0.14, 0.95), k["wall"], 0.03, (0, b, 0))
                        s.box((2.0, 0.13, 0.86), ("cloth", (0.24, 0.28, 0.24)), 0.05, (0, b + 0.13, 0))
                        s.lay("pillow", Solid().box((0.4, 0.12, 0.6), ("cloth", (0.8, 0.8, 0.76)), 0.05),
                              place((-0.75, b + 0.24, 0)))
                    s.boxes([(a, 1.15, b) for a in (-1.08, 1.08) for b in (-0.46, 0.46)], [(0.07, 2.3, 0.07)] * 4,
                            k["dark"], 0.01)
                    s.box((0.5, 0.45, 0.6), k["trim"], 0.03, (1.5, 0.225, 0))
                    p = (x - sx * 2.0, r.y, z + sz * (i * 1.9 - 2.6))
                    self.put(s, p, 0 if sx > 0 else 180, (1.8, 0.52))
                    self.spot("bed", (p[0], p[1] + 0.62, p[2]), 90 if sx > 0 else 270, "", r.name)
            elif n == 2:
                s = Solid()
                s.box((5.0, 1.7, 0.12), k["dark"], 0.03, (0, 1.35, 0))
                for i in range(9):
                    kind = "rifle" if i % 3 else "pistol"
                    s.lay(kind, tool(kind, "aumbrel"), place(((i - 4) * 0.52, 1.0 + 0.55 * (i % 2), 0.16), pitch=-90))
                self.put(s, (x, r.y, r.z0 + 0.3 if z < r.middle[1] else r.z1 - 0.3), 0 if sz > 0 else 180, (2.5, 0.2))
                c = (x, r.y, z)
                self.put(self._counter(3.0, "arms"), c, 0 if sz > 0 else 180, (1.55, 0.36))
                self.spot("counter", (x, r.y, z - sz * 0.9), 0 if sz > 0 else 180, "arms", r.name)
            else:
                s = Solid()
                s.box((5.4, 0.06, 5.4), ("cloth", (0.18, 0.26, 0.34)), 0.02, (0, 0.03, 0))
                s.box((3.2, 0.065, 3.2), ("cloth", (0.45, 0.14, 0.16)), 0.02, (0, 0.034, 0))
                self.put(s, (x, r.y, z), 0)
                for q in (-1, 1):
                    self.spot("stand", (x + q * 0.9, r.y, z), -90.0 * q, "", r.name)
        cx, cz = r.middle
        self.put(self._table(0.7), (cx, r.y, cz), 0, (0.7, 0.7))
        for q in (-1, 1):
            self.put(self._chair(), (cx, r.y, cz + q * 1.15), 90 + 90 * q, loose="chair")
            self.spot("sit", (cx, r.y, cz + q * 1.15), 90 + 90 * q, "", r.name)

    def _lift(self, r):
        """A turbolift: a car behind glass, with a post beside it to say where to."""
        k, s = self.kit, Solid()
        cx, cz = r.middle
        h = r.high - 0.1
        rad = min(1.35, min(r.size) * 0.5 - 1.5)
        s.lathe([(rad + 0.25, 0), (rad + 0.25, 0.05), (0, 0.05)], k["trim"], 40)
        s.lathe([(rad + 0.02, 0.055), (rad + 0.12, 0.055)], ("lit", (1.0, 0.45, 0.60), 1.8), 40)
        s.lathe([(rad + 0.25, h), (rad + 0.25, h - 0.5), (rad, h - 0.55), (0, h - 0.55)][::-1], k["trim"], 40)
        s.disc(rad * 0.8, ("lit", k["light"], 1.8), (0, h - 0.56, 0), (0, -1, 0), 32)
        for i in range(3):  # posts behind, and glass between them
            a = math.radians(100 + 80 * i)
            s.tube([(math.sin(a) * rad, 0, math.cos(a) * rad), (math.sin(a) * rad, h, math.cos(a) * rad)], 0.09,
                   k["dark"], 12)
        a = np.radians(np.linspace(100, 260, 17))
        wall = np.stack([np.stack([np.sin(a) * rad, np.full(17, y), np.cos(a) * rad], -1) for y in (0.1, h - 0.5)])
        s.grid(wall, ("glass", (0.25, 0.12, 0.16), 0.2))
        s.grid(wall, ("glass", (0.25, 0.12, 0.16), 0.2), flip=True)
        self.put(s, (cx, r.y, cz))
        for a in range(110, 251, 20):
            t = math.radians(a)
            x, z = cx + math.sin(t) * rad, cz + math.cos(t) * rad
            self.blocks.append((x - 0.12, z - 0.12, x + 0.12, z + 0.12))
        s = Solid()
        s.lathe([(0.20, 0), (0.13, 0.1), (0.10, 0.9), (0.16, 1.02), (0, 1.02)], k["dark"], 20)
        s.box((0.42, 0.05, 0.32), k["trim"], 0.02, matrix=place((0, 1.08, 0), pitch=25))
        s.box((0.34, 0.01, 0.24), ("lit", (1.0, 0.45, 0.60), 1.2), 0, matrix=place((0, 1.11, 0.0), pitch=25))
        p = (cx + rad + 0.55, r.y, cz + rad * 0.9)
        self.put(s, p, 0, (0.18, 0.18))
        self.spot("console", (p[0], r.y, p[2] + 0.8), 180.0, "lift", r.name)

    def _control(self, r):
        """Where a machine's run from: r.name says what's to be had there."""
        side = self._free(r)[0]
        w = min(3.4, (r.size[0] if side in "ns" else r.size[1]) - 2.0)
        self.put(self._console(w, 3), *self._against(r, side, 0.0, 0.75), (w / 2, 0.45))
        (x, y, z), yaw = self._against(r, side, 0.0, 1.75)
        self.put(self._chair(1.25), (x, y, z), yaw + 180, (0.32, 0.32))
        self.spot("console", self._against(r, side, 0.22, 1.8)[0], yaw + 180, r.name.split(" ")[0], r.name)
        self._chart(r, self._free(r)[1], min(3.0, r.size[1] * 0.5), 1.1)

    def _home(self, r):
        """Nothing: whoever lives there sees to it."""


def _cup(colour):
    return Solid().lathe([(0.032, 0), (0.038, 0.11), (0.034, 0.11), (0.030, 0.02), (0, 0.02)], ("metal", colour), 12)


def _bottle(colour):
    return Solid().lathe([(0, 0), (0.04, 0), (0.045, 0.155), (0.015, 0.235), (0.015, 0.295), (0, 0.295)],
                         ("glass", colour, 0.05), 12)


def _pad():
    """A pad, lying on its back."""
    s = Solid().box((0.19, 0.014, 0.26), ("composite", (0.15, 0.15, 0.17)), 0.004, (0, 0.007, 0))
    return s.box((0.17, 0.002, 0.23), ("lit", (0.10, 0.35, 0.45), 1.0), 0, (0, 0.0145, 0))


def tool(kind="tool", style="league"):
    """What a hand holds (a geo.Solid; +Z ahead, +Y up, its grip at (0, 0, 0)): pistol, rifle, tool, pad, cutter,
    knife (its blade goes up), grenade, medkit."""
    s, k = Solid(), KITS[style]
    dark, steel, glow = ("composite", (0.15, 0.15, 0.17)), ("metal", (0.55, 0.56, 0.60)), ("lit", {
        "league": (0.35, 0.7, 1.0), "aumbrel": (0.3, 1.0, 0.95), "grown": (0.5, 1.0, 0.35), "cut": (0.8, 0.45, 1.0),
        "engine": (1.0, 0.3, 0.15), "patched": (1.0, 0.6, 0.2)
    }[style], 2.0)
    if kind == "pad":
        s.box((0.19, 0.26, 0.014), dark, 0.004, (0, 0.05, 0.03))
        s.box((0.17, 0.23, 0.004), ("lit", (0.10, 0.35, 0.45), 1.0), 0, (0, 0.05, 0.022))
        return s
    if kind == "grenade":
        s.lathe([(0.0, -0.044), (0.022, -0.042), (0.031, -0.028), (0.032, 0.022), (0.024, 0.036), (0.012, 0.040),
                 (0.012, 0.052), (0.0, 0.052)], dark, 24)
        for y in (-0.024, 0.016):
            s.lathe([(0.030, y - 0.004), (0.0345, y - 0.003), (0.0345, y + 0.003), (0.030, y + 0.004)], steel, 24)
        s.lathe([(0.0315, -0.006), (0.0332, -0.005), (0.0332, 0.001), (0.0315, 0.002)], glow, 24)
        s.box((0.012, 0.060, 0.005), steel, 0.0015, (0, 0.026, -0.034), matrix=place(pitch=7))
        return s
    if kind == "medkit":
        s.box((0.11, 0.075, 0.045), ("paint", (0.86, 0.88, 0.88)), 0.008)
        s.box((0.112, 0.010, 0.047), dark, 0.002, (0, 0.012, 0))
        s.box((0.040, 0.008, 0.012), dark, 0.003, (0, 0.042, 0))
        s.disc(0.014, ("lit", (0.25, 0.95, 0.55), 1.6), (0, -0.014, 0.0232), (0, 0, 1), 20)
        return s
    if kind == "knife":
        s.box((0.024, 0.115, 0.034), dark, 0.009, (0, -0.005, 0))
        s.boxes([(0, y, 0) for y in (-0.040, -0.018, 0.004, 0.026)], [(0.0255, 0.006, 0.0355)] * 4, k["trim"], 0.002)
        s.box((0.030, 0.010, 0.058), steel, 0.003, (0, 0.058, 0.002))
        edge, back, tip = 0.018, -0.013, 0.225                       # (a blade is two flat sides that meet at an edge)
        side = [(0.0, 0.062, edge), (0.0, 0.172, edge), (0.0, tip, back + 0.004), (0.0, 0.062, back)]
        for x in (-1.0, 1.0):
            out = [(x * (0.0028 if z < 0 else 0.0004), y, z) for _, y, z in side]
            s.quads([out if x > 0 else out[::-1]], ("metal", (0.72, 0.74, 0.78)))
        s.quads([[(0.0028, 0.062, back), (0.0028, tip, back + 0.004), (-0.0028, tip, back + 0.004),
                  (-0.0028, 0.062, back)]], steel)
        s.box((0.0062, 0.10, 0.003), glow, 0, (0, 0.115, back + 0.006))
        return s
    if kind not in ("pistol", "rifle", "tool", "cutter"):
        raise ValueError(f"unknown tool {kind!r}")
    s.box((0.032, 0.11, 0.045), dark, 0.008, (0, -0.045, -0.01), matrix=place(pitch=-12))
    long = {"pistol": 0.20, "rifle": 0.62, "tool": 0.24, "cutter": 0.34}[kind]
    s.box((0.045, 0.062, long * 0.62), k["wall"], 0.010, (0, 0.035, long * 0.12))
    s.box((0.050, 0.020, long * 0.40), k["trim"], 0.005, (0, 0.045, long * 0.08))
    if kind == "rifle":
        s.box((0.04, 0.10, 0.20), dark, 0.012, (0, 0.0, -0.24), (1, 0.8))
        s.box((0.036, 0.12, 0.05), dark, 0.008, (0, -0.045, 0.13))
        s.lathe([(0.020, 0), (0.024, 0.02), (0.024, 0.12), (0.018, 0.14)], dark, 16, place((0, 0.095, -0.02), pitch=90))
    s.lathe([(0.016, 0), (0.016, long * 0.5), (0.022, long * 0.51), (0.022, long * 0.62), (0.010, long * 0.62),
             (0.010, long * 0.5)], steel, 16, place((0, 0.038, long * 0.38), pitch=90))
    s.disc(0.011, glow, (0, 0.038, long * 0.97), (0, 0, 1), 12)
    s.boxes([(x, 0.036, long * (0.02 + 0.08 * i)) for x in (-0.025, 0.025) for i in range(3)],
            [(0.004, 0.018, long * 0.04)] * 6, glow)
    if kind in ("tool", "cutter"):
        for x in (-0.03, 0.03):
            s.tube([(x, 0.038, long * 0.35), (x * 1.6, 0.038, long * 0.7), (x * 0.5, 0.038, long * 1.0)], 0.006, steel,
                   8)
        s.ball(0.022, glow, (0, 0.038, long * 0.78), 8, 12)
    return s
