"""Ships in high detail: the 17 classes of procibattle.deepspace, from interceptors to dreadnoughts, and the DRONES they
carry, in six ways of building, each made afresh from a number.

    ship = hulls.make("corvette", style="league", seed=3)          # detail=1.0 near, 0.5, 0.2 from far off
    ship.body                      # a geo.Solid: the hull and all that's fixed to it, its middle at (0, 0, 0)
    ship.parts                     # Solids: "turret", "barrels", "gear", "ramp": what moves; and "tub",
                                   # what the pilot sits in (for the view from .eye: draw it over the hull)
    ship.engines                   # [(place, radius)] of the nozzles, for their flames
    ship.guns                      # [place] of what fires ahead; ship.turrets: [(place, up, size)]
    ship.docks                     # [(place, the way out)] of its airlocks; ship.bays: hangars (see Bay)
    ship.lights                    # [(place, colour, blinks)]; ship.eye: the pilot's; ship.foot: the ground under it
    ship.holds(points)             # whether they're inside it, for shots and bumps

STYLES: league (people's ships: straight lines, hard edges, hazard paint), aumbrel (smooth and pale, gilded), grown
(shells and ribs, not built at all), cut (facets of crystal), engine (machines' own: blocks, grilles, no windows) and
patched (raiders': whatever would fit). Designs, names and marks are invented; there's no lettering.
"""
import math
from dataclasses import dataclass, field

import numpy as np

from .. import deepspace, genomeships, prometheus, prototypes, workships
from ..noise import rng_for
from .forms import FORMS
from .geo import Loft, Solid, place, pointing, skin

STYLES = {
    "league": dict(n=(3.6, 3.0), straight=True, main=(0.66, 0.69, 0.73), second=(0.42, 0.47, 0.54),
                   mark=(0.86, 0.36, 0.08), dark=(0.17, 0.18, 0.21), metal=(0.62, 0.63, 0.65), glow=(0.35, 0.65, 1.0),
                   stuff="paint", plates=1.0, high=1.0, bits=1.0, windows=True, wings="swept"),
    "aumbrel": dict(n=(2.2, 2.1), straight=False, main=(0.88, 0.87, 0.83), second=(0.70, 0.72, 0.76),
                    mark=(0.80, 0.60, 0.24), dark=(0.13, 0.13, 0.17), metal=(0.85, 0.66, 0.34), glow=(0.35, 0.95, 0.95),
                    stuff="paint", plates=1.8, high=0.45, bits=0.35, windows=True, wings="crescent"),
    "grown": dict(n=(2.0, 1.8), straight=False, main=(0.24, 0.30, 0.24), second=(0.30, 0.17, 0.26),
                  mark=(0.62, 0.40, 0.16), dark=(0.07, 0.06, 0.07), metal=(0.32, 0.27, 0.24), glow=(0.45, 1.0, 0.35),
                  stuff="shell", plates=1.3, high=1.5, bits=0.0, windows=False, wings="fins"),
    "cut": dict(n=(1.15, 1.1), straight=True, main=(0.42, 0.40, 0.62), second=(0.22, 0.24, 0.42),
                mark=(0.75, 0.45, 0.95), dark=(0.08, 0.07, 0.13), metal=(0.60, 0.62, 0.72), glow=(0.75, 0.40, 1.0),
                stuff="crystal", plates=2.2, high=0.5, bits=0.12, windows=False, wings="blades"),
    "engine": dict(n=(7.0, 7.0), straight=True, main=(0.36, 0.36, 0.38), second=(0.20, 0.20, 0.22),
                   mark=(0.72, 0.10, 0.08), dark=(0.05, 0.05, 0.06), metal=(0.45, 0.45, 0.47), glow=(1.0, 0.25, 0.12),
                   stuff="plating", plates=1.0, high=1.3, bits=0.8, windows=False, wings="arms"),
    "patched": dict(n=(3.0, 3.4), straight=True, main=(0.44, 0.36, 0.28), second=(0.34, 0.20, 0.13),
                    mark=(0.70, 0.62, 0.16), dark=(0.09, 0.08, 0.07), metal=(0.42, 0.36, 0.30), glow=(1.0, 0.55, 0.15),
                    stuff="paint", plates=0.95, high=1.6, bits=1.0, windows=True, wings="swept"),
}
KINDS = list(deepspace.CLASSES)
DRONES = list(deepspace.DRONES)


@dataclass
class Bay:
    """A hangar, open to space through its mouth. All in the ship's own axes."""
    mouth: tuple  # the middle of the opening
    way: tuple  # out through it
    size: tuple  # (wide, high, deep)
    floor: float  # the height of its deck
    pads: list = field(default_factory=list)  # [(place, how big a ship stands there)]


class Ship:
    """What make() gives (see the module doc)."""

    dials = ()                                           # the pilot's two screens, as rooms.Interior has them

    def __init__(self, kind, style, seed, detail):
        self.kind, self.style, self.seed, self.detail = kind, style, seed, detail
        self.long = float(deepspace.spec_of(kind)["long"])
        self.look = STYLES[style]
        self.body, self.parts = Solid(), {}
        self.engines, self.guns, self.turrets, self.docks, self.bays, self.lights = [], [], [], [], [], []
        self.lofts, self.eye, self.foot = [], (0.0, 0.0, 0.0), 0.0
        self.rng = rng_for("hifi-ship", kind, style, seed)
        self.macro = max(0.0, self.long / 14.0) if self.long > 100 else 0.0

    # looks
    def of(self, what, stuff=None, glow=None):
        c = self.look[what]
        stuff = stuff or {
            "main": self.look["stuff"], "second": self.look["stuff"], "mark": "paint", "dark": "composite",
            "metal": "metal", "glow": "lit"
        }[what]
        return (stuff, c, glow) if glow else (stuff, c)

    @property
    def shine(self):
        return ("lit", self.look["glow"], 3.0)

    def holds(self, p, slack=0.0):
        """Whether points (..., 3) are inside its hull (not counting its hangars' air), or within slack of it."""
        p = np.asarray(p, float)
        out = np.zeros(p.shape[:-1], bool)
        for f in self.lofts:
            out |= f.holds(p, slack)
        for b in self.bays:
            w = np.asarray(b.way, float)
            across = np.cross((0.0, 1.0, 0.0), w)
            q = p - np.asarray(b.mouth)
            out &= ~((np.abs(q @ across) < b.size[0] / 2 - slack) & (q @ w < 1.0) & (q @ w > -b.size[2] + slack)
                     & (np.abs(q[..., 1]) < b.size[1] / 2 - slack))
        return out

    # ------------------------------------------------------------------ pieces
    def loft(self, rows, matrix=None, mirrored=False, n=None, mouth=False):
        """A hull through rows of (z, half width, top, bottom, middle y, middle x), in shares of the ship's length."""
        a, b = n or self.look["n"]
        L = self.long
        f = Loft([(r[0] * L, max(r[1] * L, 1e-3), max(r[2] * L, 1e-3), max(r[3] * L, 1e-3),
                   (r[4] if len(r) > 4 else 0.0) * L, a, b, (r[5] if len(r) > 5 else 0.0) * L)
                  for r in rows], self.look["straight"], matrix)
        self.lofts.append(f)
        caps = self.caps(f, mouth)
        self.body.merge(caps)
        if mirrored:
            self.body.merge(caps.mirrored())
            m = np.diag([-1.0, 1.0, 1.0, 1.0]) @ (np.eye(4) if matrix is None else matrix)
            self.lofts.append(Loft([tuple(s) for s in f.s], self.look["straight"], m))
        return f

    def caps(self, f, mouth=False):
        """What closes a hull's ends (but for a hangar's mouth, ahead)."""
        caps, v = Solid(), np.linspace(0, 1, 49)
        axis = np.array([0.0, 0.0, 1.0]) if f.matrix is None else np.asarray(f.matrix)[:3, 2]
        for u, way in ((0.0, -1.0), (1.0, 1.0)):
            edge = f.at(np.full(49, u), v)
            c, big = edge.mean(0), float(np.ptp(edge, axis=0).max())
            if big < 0.01 * self.long or (mouth and u == 1.0):
                continue
            z = axis * way
            inner, deep = c + (edge - c) * 0.86, z * float(np.sort(np.ptp(edge, axis=0))[1]) * 0.05
            nor = np.broadcast_to(z, (2, 49, 3))
            caps.grid(np.stack([edge, inner]), self.of("second"), nor=nor)
            caps.grid(np.stack([inner, inner - deep]), self.of("dark", "plating"))
            caps.grid(np.stack([inner - deep, np.repeat((c - deep)[None], 49, 0)]), self.of("dark", "plating"), nor=nor)
        return caps

    def clad(self, f, cell, ranges=None, mirror=True, bits=1.0, main="main", second="second", windows=0.0, stripe=None):
        """Plates over a hull, and what's on them."""
        k, rng = self.look, self.rng
        big = cell * k["plates"]
        mix = k.get("mix", 0.13)
        looks = [(0.93 - mix, self.of(main)), (mix, self.of(second)), (0.03, self.of("dark")), (0.04, self.of("metal"))]
        if self.style == "patched":
            looks = [(0.34, self.of("main")), (0.22, self.of("second")), (0.12, ("paint", (0.36, 0.38, 0.40))),
                     (0.10, ("paint", (0.50, 0.42, 0.20))), (0.12, self.of("metal")), (0.10, self.of("dark",
                                                                                                     "plating"))]
        elif self.style == "engine":
            looks = [(0.62, self.of("main")), (0.2, self.of("second")), (0.1, self.of("dark", "grille")),
                     (0.08, self.of("metal"))]
        elif self.style in ("grown", "cut"):
            looks = [(0.74, self.of(main)), (0.26, self.of(second))]

        def pick(u, v, n, r):
            if stripe and stripe[0] < u < stripe[1]:
                return self.of("mark")
            if windows and k["windows"] and 0.16 < v < 0.40 and abs(n[0]) > 0.45 and r < windows:
                return ("windows", k["second"], 0.4)
            return None

        plates = skin(self.body, f, looks, big, cell * 0.045 * k["high"], cell * 0.018, cell * 0.022, rng,
                      self.of("dark", "shell" if self.style == "grown" else "plating"), ranges, mirror, self.detail,
                      pick)
        if self.detail > 0.45 and k["bits"] * bits > 0:
            self.bits(plates, cell, k["bits"] * bits, mirror)
        return plates

    def bits(self, plates, cell, much, mirror=True):
        """The small things on a hull: boxes, vents, hatches, ribs, pipes."""
        rng, at, size, frames, kinds = self.rng, [], [], [], []
        side = Solid()
        for a, b, c, d, p, n, h, look in plates:
            if rng.random() > 0.42 * much or look[0] == "windows":
                continue
            ahead = np.array([0.0, 0.0, 1.0]) - n * n[2]
            if np.linalg.norm(ahead) < 0.2:
                continue
            ahead /= np.linalg.norm(ahead)
            across = np.cross(n, ahead)
            m = np.stack([across, n, ahead], 1)
            wide = cell * rng.uniform(0.25, 0.42)
            what = rng.integers(6)
            if what <= 2:  # a cluster of boxes
                for _ in range(int(rng.integers(2, 7) * (1.0 if self.detail > 0.8 else 0.5)) + 1):
                    s = cell * rng.uniform(0.05, 0.26, 3) * (1.0, 0.55, 1.4)
                    o = m @ np.array([rng.uniform(-1, 1) * wide, s[1] * 0.4, rng.uniform(-1, 1) * wide * 1.3])
                    at.append(p + o), size.append(s), frames.append(m), kinds.append(int(rng.integers(3)))
            elif what == 3:  # a vent
                s = np.array([wide * 1.3, cell * 0.06, wide * 1.9])
                at.append(p + n * s[1] * 0.3), size.append(s), frames.append(m), kinds.append(3)
            elif what == 4 and self.detail > 0.8:  # a round hatch
                r = cell * rng.uniform(0.12, 0.22)
                side.lathe([(r, 0), (r, cell * 0.03), (r * 0.86, cell * 0.045), (r * 0.8, cell * 0.02),
                            (0, cell * 0.02)], self.of("metal"), 16, pointing(p, n, ahead))
            else:  # pipes along it
                k = int(rng.integers(2, 5))
                for i in range(k):
                    s = np.array([cell * 0.05, cell * 0.07, (b - a) * 0.0 + wide * 2.6])
                    o = m @ np.array([(i - (k - 1) / 2) * cell * 0.1, s[1] * 0.3, 0.0])
                    at.append(p + o), size.append(s), frames.append(m), kinds.append(1)
        if at:
            at, size, frames, kinds = (np.array(v) for v in (at, size, frames, kinds))
            for i, look in enumerate(
                (self.of("second", "paint"), self.of("main", "paint"), self.of("second",
                                                                               "plating"), self.of("dark", "grille"))):
                w = kinds == i
                side.boxes(at[w], size[w], look, cell * 0.012, frames=frames[w], low=0.5)
        self.body.merge(side)
        if mirror:
            self.body.merge(side.mirrored())

    def nozzle(self, at, r, long=None, both=True):
        """An engine: its housing, rings and bell, with the light inside, firing astern."""
        long, k = long or r * 2.2, self.look
        for _ in range(60):  # (what's lit has to be clear of the hull)
            if not any(f.holds((at[0], at[1], at[2] + r * 0.4)) for f in self.lofts):
                break
            at, long = (at[0], at[1], at[2] - r * 0.1), long + r * 0.1
        s, m = Solid(), place(at, pitch=-90)  # its axis: +Y of the lathe is astern
        n = 40 if self.detail > 0.8 else 24 if self.detail > 0.3 else 12
        if self.style == "cut":
            n = 6
        if self.style == "engine":
            n = 8
        flat = 5.0 if n < 10 else 30.0
        s.lathe([(r * 0.62, -long), (r * 0.98, -long * 0.72), (r * 1.06, -long * 0.3), (r * 1.06, 0.0)],
                self.of("second"), n, m, flat)
        s.lathe([(r * 1.06, 0.0), (r * 1.1, r * 0.03), (r * 1.1, r * 0.2), (r * 1.0, r * 0.26), (r * 0.97, r * 0.26),
                 (r * 0.93, 0.0)], self.of("metal"), n, m, flat)
        inner = Solid().lathe([(r * 0.6, -r * 0.42), (r * 0.74, -r * 0.3), (r * 0.92, 0.0), (r * 0.97, r * 0.22)],
                              self.of("metal"), n, m, flat)
        for p in inner.parts:  # (seen from inside)
            s.parts.append((p[0], -p[1], p[2], p[3], p[4], p[5][:, ::-1] + s.n))
            s.n += len(p[0])
        w = (0.0, 0.0, -1.0)
        back = np.asarray(at, float) + (0.0, 0.0, r * 0.36)
        s.disc(r * 0.6, ("lit", tuple(0.4 + 0.6 * c for c in k["glow"]), 6.0), back, w, n)
        s.disc(r * 0.72, self.shine, back + (0, 0, -r * 0.08), w, n, r * 0.5)
        if self.detail > 0.45:
            for i in range(3):
                s.lathe([(r * 1.07, 0), (r * 1.12, long * 0.01), (r * 1.12, long * 0.05), (r * 1.07, long * 0.06)],
                        self.of("metal" if i != 1 else "mark"), n, m @ place((0, -long * (0.18 + 0.2 * i), 0)), flat)
            for i in range(8 if n >= 12 else 0):  # petals
                a = i * 45.0 + 22.5
                s.box((r * 0.5, r * 0.26, r * 0.08), self.of("metal"), r * 0.02, (0, r * 0.3, r * 1.0), (0.8, 1),
                      matrix=m @ place(yaw=a) @ place(pitch=-6))
            for i in range(4 if self.detail > 0.8 else 0):
                a = math.radians(i * 90 + 45)
                x, y = math.cos(a) * r * 1.12, math.sin(a) * r * 1.12
                s.tube([(at[0] + x, at[1] + y, at[2] + long * 0.1),
                        (at[0] + x * 1.04, at[1] + y * 1.04, at[2] + long * 0.4),
                        (at[0] + x * 0.8, at[1] + y * 0.8, at[2] + long * 0.95)], r * 0.05, self.of("metal"), 6)
        self.body.merge(s)
        self.engines.append((tuple(at), r))
        if both and abs(at[0]) > 1e-6:
            self.body.merge(s.mirrored())
            self.engines.append(((-at[0], at[1], at[2]), r))

    def wing(self, root, tip, chord, thick, cell=None, both=True, mark=True, end=None):
        """A wing from root to tip (places of the middles of its chords); chord: (at the root, at the tip); thick: at
        the root: all metres."""
        root, tip = np.asarray(root, float), np.asarray(tip, float)
        way = tip - root
        span = float(np.linalg.norm(way[:2]))
        out = np.array([way[0], way[1], 0.0]) / span
        up = np.array([-out[1], out[0], 0.0]) if out[0] >= 0 else np.array([out[1], -out[0], 0.0])
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = (0.0, 0.0, -1.0), up, out, (root[0], root[1], 0.0)
        # (its own x is the ship's astern; its z, out along the span)
        n = {"league": 1.5, "patched": 1.7, "aumbrel": 1.8, "grown": 1.9, "cut": 1.0, "engine": 5.0}[self.style]
        rows, steps = [], (0.0, 0.35, 0.7, 1.0) if self.look["straight"] else (0.0, 0.2, 0.4, 0.6, 0.8, 0.93, 1.0)
        for t in steps:
            c = chord[0] + (chord[1] - chord[0]) * t
            z = root[2] + way[2] * t
            if self.look["wings"] in ("crescent", "fins"):  # they curl
                z += math.sin(t * math.pi) * way[2] * 0.25
                c *= 1.0 - 0.35 * t**6
            h = thick * (1.0 - 0.72 * t) / 2
            rows.append((t * span, c / 2, h, h, 0.0, n, n, -z))
        f = Loft(rows, self.look["straight"], m)
        self.lofts.append(f)
        cell = cell or max(0.35, chord[0] * 0.16)
        before = self.body
        self.body = Solid()
        self.body.merge(self.caps(f))
        self.clad(f, cell, [(0.0, 1.0, 0.0, 1.0)], False, 0.35, stripe=(0.80, 0.93) if mark else None)
        t = tip - np.array([0.0, 0.0, 0.0])
        if end == "gun":
            self.gun(t + (0, 0, chord[1] * 0.2), chord[1] * 1.3, thick * 0.28)
        elif end == "pod":
            self.pod(t, chord[1] * 1.25, thick * 0.55)
        elif end == "light":
            self.body.ball(thick * 0.16, self.shine, t, 6, 10)
        done, self.body = self.body, before
        self.body.merge(done)
        if both:
            self.body.merge(done.mirrored())
            self.lofts.append(Loft([tuple(s) for s in f.s], self.look["straight"], np.diag([-1.0, 1, 1, 1]) @ m))
            if end == "gun":
                self.guns.append(tuple(np.asarray(self.guns[-1]) * (-1, 1, 1)))
        return f

    def gun(self, at, long, r):
        """A gun that fires ahead."""
        s, m = Solid(), place(at, pitch=90)
        s.lathe([(0, -long * 0.42), (r * 1.7, -long * 0.42), (r * 1.9, -long * 0.3), (r * 1.9, 0.0),
                 (r * 1.2, long * 0.06), (r, long * 0.08), (r * 0.85, long * 0.44), (r * 1.25, long * 0.45),
                 (r * 1.25, long * 0.56), (r * 0.6, long * 0.56), (r * 0.6, long * 0.4)], self.of("metal"), 14, m)
        s.box((r * 3.0, long * 0.22, r * 3.4), self.of("second", "paint"), r * 0.3, (0, -long * 0.14, 0), matrix=m)
        self.body.merge(s)
        self.guns.append((at[0], at[1], at[2] + long * 0.56))

    def pod(self, at, long, r):
        """A long pod: a tank, a launcher or a sensor."""
        s = Solid()
        s.lathe([(0, -long / 2), (r * 0.7, -long * 0.46), (r, -long * 0.3), (r, long * 0.25), (r * 0.8, long * 0.4),
                 (0, long / 2)], self.of("second"), 20, place(at, pitch=90))
        s.lathe([(r * 1.01, 0), (r * 1.06, long * 0.01), (r * 1.06, long * 0.06), (r * 1.01, long * 0.07)],
                self.of("mark"), 20, place(at, pitch=90))
        self.body.merge(s)

    def canopy(self, z, y, wide, high, long, frames=3):
        """A cockpit's glass over the hull, with its frame, seats seen through it, and the pilot's eye."""
        n = 2.3 if not self.look["straight"] else 2.9
        rows = [(z - long * 0.5, wide * 0.30, high * 0.25, 0.05, y, n, 2, 0),
                (z - long * 0.25, wide * 0.48, high * 0.92, 0.05, y, n, 2, 0),
                (z + long * 0.05, wide * 0.5, high, 0.05, y, n, 2, 0),
                (z + long * 0.33, wide * 0.36, high * 0.55, 0.05, y, n, 2, 0),
                (z + long * 0.5, wide * 0.12, high * 0.05, 0.05, y, n, 2, 0)]
        f = Loft(rows)
        s = self.body
        U, V = np.meshgrid(np.linspace(0, 1, 25), np.linspace(0.27, 0.73, 21), indexing="ij")
        clear = {"grown": ("glass", (0.12, 0.35, 0.10), 0.3),
                 "cut": ("glass", (0.4, 0.2, 0.6), 0.3)}.get(self.style, ("glass", (0.10, 0.14, 0.18)))
        if self.style == "engine":  # nobody looks out of these
            clear = ("lit", self.look["glow"], 0.4)
        s.grid(f.at(U, V), clear, nor=f.normal(U, V))
        r = max(0.02, wide * 0.018)
        for u in np.linspace(0.12, 0.82, frames):
            s.tube(f.at(np.full(15, u), np.linspace(0.26, 0.74, 15)), r, self.of("second", "metal"), 6)
        for v in (0.27, 0.73):
            s.tube(f.at(np.linspace(0, 1, 17), np.full(17, v)), r * 1.5, self.of("second", "metal"), 6)
        if self.style != "aumbrel":  # (a spine behind the pilot: nothing in the way ahead)
            s.tube(f.at(np.linspace(0, 0.34, 9), np.full(9, 0.5)), r, self.of("second", "metal"), 6)
        self._controls(z, y, wide, high, long)
        self.eye = (0.0, y + high * 0.72, z - long * 0.05)

    def _controls(self, z, y, wide, high, long):
        """The seat seen through the glass, and parts["tub"]: what the pilot has about them, at its own true size
        whatever the hull's. It's to be drawn over the hull, from the pilot's eye. parts["levers"]: the small ones on
        the shelves at the sides, to be left out where hands take hold of hifi.controls instead."""
        dark, trim = ("rubber", (0.10, 0.10, 0.11)), self.of("dark")
        self.body.box((wide * 0.36, high * 0.62, long * 0.10), dark, 0.04, (0, y + high * 0.22, z - long * 0.19))
        self.body.box((wide * 0.20, high * 0.22, long * 0.06), dark, 0.03, (0, y + high * 0.62, z - long * 0.20))
        s, v, (ex, ey, ez) = Solid(), Solid(), (0.0, y + high * 0.72, z - long * 0.05)
        glow, at = np.array(self.look["glow"], float), place((ex, ey, ez))
        self.sat = float(ex), float(ey), float(ez)
        m = at @ place((0, -0.47, 0.80), pitch=22)  # the panel: facing the pilot, tilted up
        s.box((1.02, 0.36, 0.06), trim, 0.03, matrix=m)
        s.box((1.10, 0.025, 0.24), dark, 0.012, (0, -0.285, 0.84), matrix=at)
        for x, w in ((-0.33, 0.27), (0.0, 0.33), (0.33, 0.27)):
            s.box((w, 0.25, 0.012), dark, 0.004, matrix=m @ place((x, 0.02, -0.032)))
            s.box((w * 0.93, 0.225, 0.004), ("lit", tuple(glow * 0.07 + 0.012), 0.5), 0,
                  matrix=m @ place((x, 0.02, -0.040)))
            if x:  # bars, as they stand
                self.dials = ((m @ place((x, 0.02, -0.048), yaw=180), w * 0.93, 0.225), *self.dials)
                for i in range(6):
                    h = 0.03 + 0.13 * ((i * 7 + (3 if x > 0 else 0)) % 6) / 6
                    s.box((w * 0.09, h, 0.003), ("lit", tuple(glow), 0.6), 0,
                          matrix=m @ place((x + w * (i - 2.5) * 0.145, h / 2 - 0.075, -0.043)))
            else:  # and a scope
                for r in (0.03, 0.065, 0.10):
                    s.tube([(m @ (r * math.cos(q), r * math.sin(q) + 0.02, -0.043, 1.0))[:3]
                            for q in np.linspace(0, 6.283, 25)], 0.0014, ("lit", tuple(glow), 0.5), 4)
                s.boxes([(0.03, 0.05, -0.043), (-0.05, 0.01, -0.043), (0.015, -0.03, -0.043)],
                        [(0.009, 0.009, 0.003)] * 3,
                        ("lit", (1.0, 0.55, 0.15), 1.0), 0, matrix=m)
        s.boxes([(-0.45 + 0.1 * i, -0.145, -0.036) for i in range(10)], [(0.045, 0.022, 0.014)] * 10,
                self.of("second"), 0.004, matrix=m)
        for side in (-1, 1):  # the sides, with a sill, and a shelf of switches
            s.box((0.05, 0.9, 1.9), trim, 0.02, (side * 0.60, -0.76, 0.05), matrix=at)
            s.box((0.09, 0.05, 1.95), self.of("second"), 0.02, (side * 0.60, -0.31, 0.05), matrix=at)
            s.box((0.20, 0.10, 1.05), trim, 0.02, (side * 0.47, -0.55, 0.16), matrix=at)
            s.box((0.15, 0.01, 0.95), dark, 0.004, (side * 0.47, -0.498, 0.16), matrix=at)
            v.boxes([(side * 0.47 + dx, -0.488, -0.10 + 0.09 * i) for i in range(5) for dx in (-0.04, 0.0, 0.04)],
                    [(0.022, 0.016, 0.03)] * 15, dark, 0.004, matrix=at)
            v.boxes([(side * 0.47 + dx, -0.488, -0.055 + 0.18 * i) for i in range(3) for dx in (-0.04, 0.04)],
                    [(0.012, 0.012, 0.012)] * 6, ("lit", tuple(glow), 0.8), 0, matrix=at)
            v.box((0.035, 0.13, 0.045), dark, 0.014, (side * 0.44, -0.43, 0.42), matrix=at)  # stick, and throttle
            v.box((0.05, 0.03, 0.05), self.of("metal"), 0.008, (side * 0.44, -0.50, 0.42), matrix=at)
        s.box((1.2, 0.05, 2.0), dark, 0.01, (0, -1.2, 0.05), matrix=at)
        s.box((1.2, 0.86, 0.05), trim, 0.01, (0, -0.76, 1.0), matrix=at)  # shut before their feet, and behind the seat:
        s.box((1.2, 0.90, 0.05), trim, 0.01, (0, -0.76, -0.88), matrix=at)  # past it is the hull from its inside
        for x in (-0.16, 0.16):  # pedals
            s.box((0.12, 0.20, 0.03), self.of("metal"), 0.01, matrix=at @ place((x, -1.02, 0.90), pitch=-28))
        s.box((0.50, 0.75, 0.12), dark, 0.05, (0, -0.42, -0.42), matrix=at)
        s.box((0.30, 0.20, 0.10), dark, 0.04, (0, 0.04, -0.40), matrix=at)
        self.parts["tub"], self.parts["levers"] = s, v

    def light(self, at, colour, blink=0.0, both=False, r=None):
        r = r or max(0.05, self.long * 0.0025)
        for x in (1, -1) if both else (1, ):
            p = (at[0] * x, at[1], at[2])
            c = colour if x > 0 or colour != (0.1, 1.0, 0.2) else (1.0, 0.08, 0.05)  # (green right, red left)
            self.body.ball(r, ("lit", c, 4.0), p, 5, 8)
            self.lights.append((p, c, blink))

    def masts(self, spots, high):
        """Aerials and dishes."""
        s, rng = self.body, self.rng
        if self.style in ("grown", "cut"):
            for p in spots:  # spines and shards
                m = place(p, pitch=float(rng.uniform(-35, -10)), roll=float(rng.uniform(-12, 12)))
                s.lathe([(high * 0.09, 0), (high * 0.05, high * 0.5), (0.0, high * 1.4)], self.of("second"),
                        5 if self.style == "cut" else 10, m, 5.0 if self.style == "cut" else 30.0)
            return
        for i, p in enumerate(spots):
            if i % 3 == 2:
                m = place(p, yaw=float(rng.uniform(-60, 60)), pitch=float(rng.uniform(20, 60)))
                s.tube([p, np.asarray(p) + (0, high * 0.4, 0)], high * 0.03, self.of("metal"), 6)
                s.lathe([(0, 0.0), (high * 0.2, high * 0.05), (high * 0.32, high * 0.16)], self.of("main"), 18,
                        place((0, high * 0.4, 0)) @ m)
                s.tube([
                    np.asarray(p) + (0, high * 0.4, 0), (place(
                        (0, high * 0.4, 0)) @ m)[:3, :3] @ (0, high * 0.3, 0) + np.asarray(p) + (0, high * 0.4, 0)
                ], high * 0.012, self.of("metal"), 5)
            else:
                k = high * float(rng.uniform(0.6, 1.2))
                s.lathe([(high * 0.05, 0), (high * 0.05, k * 0.2), (high * 0.02, k * 0.25), (high * 0.008, k)],
                        self.of("metal"), 6, place(p))
                s.boxes([(p[0], p[1] + k * t, p[2]) for t in (0.45, 0.6, 0.75)],
                        [(high * w, high * 0.015, high * 0.015) for w in (0.3, 0.22, 0.14)], self.of("metal"))

    # what moves
    def turret(self, big):
        """The turret of a ship: its base turns about Y, its barrels about X. Kept as parts, a metre across."""
        if "turret" in self.parts:
            return
        a, b = Solid(), Solid()
        n = 6 if self.style == "cut" else 28
        a.lathe([(0.62, 0), (0.62, 0.08), (0.52, 0.12), (0.5, 0.2)], self.of("metal"), n)
        if self.style in ("aumbrel", "grown"):
            a.ball(0.46, self.of("main"), (0, 0.18, 0), 10, 24, (1, 0.85, 1.15), 0, 90)
        else:
            a.box((0.74, 0.34, 0.9), self.of("main"), 0.05, (0, 0.36, -0.04), (0.72, 0.7), (0, -0.05))
            a.box((0.5, 0.05, 0.4), self.of("mark"), 0.01, (0, 0.54, -0.12))
            a.boxes([(x, 0.34, -0.1) for x in (-0.4, 0.4)], [(0.1, 0.2, 0.5)] * 2, self.of("dark", "grille"), 0.02)
        for x in (-0.16, 0.16) if self.style != "cut" else (0.0, ):
            b.lathe([(0.075, -0.1), (0.085, 0.2), (0.055, 0.26), (0.05, 0.95), (0.07, 0.97), (0.07, 1.12),
                     (0.035, 1.12), (0.035, 0.9)], self.of("metal"), 14, place((x, 0, 0), pitch=90))
        b.box((0.46, 0.2, 0.3), self.of("second"), 0.04, (0, 0, 0.12))
        self.parts["turret"], self.parts["barrels"] = a, b
        self.barrel = (0.0, 0.36, 0.26)  # where the barrels turn, on the turret
        del big

    def mount(self, at, up, size, both=False):
        self.turret(size)
        for x in (1, -1) if both and abs(at[0]) > 1e-6 else (1, ):
            p, u = (at[0] * x, at[1], at[2]), (up[0] * x, up[1], up[2])
            self.turrets.append((p, u, size))
            self.body.lathe([(size * 0.8, -size * 0.3), (size * 0.8, size * 0.02), (size * 0.66, size * 0.05),
                             (0, size * 0.05)], self.of("dark", "metal"), 28, pointing(p, u))

    def legs(self, spots, foot, r):
        """Landing gear: a part of its own, drawn when it's down."""
        g = Solid()
        for x, y, z in spots:
            for side in (1, -1) if abs(x) > 1e-6 else (1, ):
                p = (x * side, y, z)
                h = y - foot
                g.tube([p, (p[0] * 1.02, y - h * 0.55, z)], r * 1.5, self.of("second", "metal"), 14)
                g.tube([(p[0] * 1.02, y - h * 0.5, z), (p[0] * 1.03, foot + r * 1.6, z)], r,
                       ("metal", (0.8, 0.8, 0.82)), 12)
                g.tube([(p[0], y, z - h * 0.6), (p[0] * 1.02, y - h * 0.6, z)], r * 0.6, self.of("metal"), 8)
                g.box((r * 6.5, r * 1.3, r * 9), self.of("metal"), r * 0.35, (p[0] * 1.03, foot + r * 0.65, z),
                      (0.7, 0.75))
                g.box((r * 6.8, r * 0.5, r * 9.4), ("rubber", (0.08, 0.08, 0.08)), r * 0.1,
                      (p[0] * 1.03, foot + r * 0.25, z))
        self.parts["gear"], self.foot = g, foot

    def airlock(self, at, way, size):
        """A docking ring, and where another ship or a station meets it."""
        m = pointing(at, way)
        self.body.lathe([(size * 1.15, -size * 0.6), (size * 1.15, size * 0.05), (size * 1.0, size * 0.16),
                         (size * 0.82, size * 0.16), (size * 0.78, 0.0), (0, 0.0)], self.of("metal"), 32, m)
        self.body.boxes([(math.sin(a) * size * 1.02, size * 0.17, math.cos(a) * size * 1.02)
                         for a in np.arange(6) * math.pi / 3], [(size * 0.14, size * 0.1, size * 0.14)] * 6,
                        ("hazard", (1, 1, 1)), size * 0.02, matrix=m)
        self.body.box((size * 0.9, size * 0.05, size * 1.3), self.of("second", "plating"), size * 0.02, matrix=m)
        self.docks.append((tuple(np.asarray(at) + np.asarray(way) * size * 0.16), tuple(way)))

    def way_down(self, z, y, foot):
        _ramp(self, z, y, foot)

    def tower(self, z, y, high, cell):
        _tower(self, z, y, high, cell)

    def lash(self):
        """What raiders tie on: tanks, crates and a boom, on one side or the other."""
        rng, L, f = self.rng, self.long, self.lofts[0]
        n = 3 if L < 100 else 7
        for i in range(n):
            u, v = float(rng.uniform(0.2, 0.6)), float(rng.choice([0.18, 0.25, 0.33, 0.72, 0.8]))
            p, w = f.at(u, v), f.normal(u, v)
            r = L * float(rng.uniform(0.014, 0.026)) * (1.0 if L < 100 else 0.7)
            c = p + w * r * 0.7
            if rng.random() < 0.6:
                self.pod(tuple(c), r * float(rng.uniform(5, 8)), r)
            else:
                size = r * np.array([1.7, 1.7, float(rng.uniform(2.5, 5))])
                self.body.box(size, self.of("main", "plating"), r * 0.1, tuple(c), matrix=None)
            for q in (-1.2, 1.2):
                self.body.lathe([(r * 1.02, -r * 0.12), (r * 1.14, -r * 0.12),
                                 (r * 1.14, r * 0.12), (r * 1.02, r * 0.12)], self.of("metal"), 20,
                                place((c[0], c[1], c[2] + q * r), pitch=90))
        side = 1 if rng.random() < 0.5 else -1
        p = f.at(0.7, 0.3 if side > 0 else 0.7)
        self.body.tube([p, p + (side * 0.03 * L, 0.02 * L, 0.08 * L), p + (side * 0.02 * L, 0.02 * L, 0.24 * L)],
                       0.004 * L, self.of("metal"), 8)
        self.body.ball(0.008 * L, self.of("mark"), tuple(p + (side * 0.02 * L, 0.02 * L, 0.24 * L)), 8, 12)

    def hangar(self, mouth, way, size, cell, pads, gate=None):
        """A bay open to space: its walls, deck, lamps, and a collar round its mouth. mouth: its middle; way:
        (+-1, 0, 0) or (0, 0, +-1); size: (wide, high, deep); pads: ships it takes, (across, deep, how big), or a list
        of [(x, z, how big)] from the middle of its mouth; gate: (wide, high) of a way through its back wall."""
        w, h, deep = size
        yaw = math.degrees(math.atan2(way[0], way[2]))
        m = place(mouth, yaw=yaw)
        s = Solid()
        x, y = w / 2, h / 2
        inside = [((-x, -y, -deep), (x, -y, -deep), (x, -y, 0), (-x, -y, 0)),
                  ((-x, y, 0), (x, y, 0), (x, y, -deep), (-x, y, -deep)),
                  ((-x, -y, -deep), (-x, -y, 0), (-x, y, 0), (-x, y, -deep)),
                  ((x, -y, 0), (x, -y, -deep), (x, y, -deep), (x, y, 0)),
                  ((x, -y, -deep), (-x, -y, -deep), (-x, y, -deep), (x, y, -deep))]
        q = np.array(inside)[:, ::-1]
        q[0] = q[0]
        looks = (self.of("metal", "tread"), self.of("dark", "plating"), self.of("second", "plating"),
                 self.of("second", "plating"), self.of("main", "plating" if self.style != "grown" else "shell"))
        for a, look in zip(np.array(inside), looks):
            n = np.cross(a[1] - a[0], a[2] - a[0])
            if n @ (np.array([0, 0, -deep / 2]) - a.mean(0)) < 0:
                a = a[::-1]
            if gate and abs(n[2]) > 0.9 * np.linalg.norm(n):  # (the back wall, round the gate)
                g, t = gate[0] / 2, -y + gate[1]
                for x0, y0, x1, y1 in ((-x, -y, -g, y), (g, -y, x, y), (-g, t, g, y)):
                    s.quads([[(x0, y0, -deep), (x1, y0, -deep), (x1, y1, -deep), (x0, y1, -deep)]], look, 0.7)
                s.boxes([(-g - 0.3, -y + gate[1] / 2, -deep + 0.2), (g + 0.3, -y + gate[1] / 2, -deep + 0.2),
                         (0, t + 0.3, -deep + 0.2)], [(0.6, gate[1], 0.6), (0.6, gate[1], 0.6),
                                                      (gate[0] + 1.2, 0.6, 0.6)], ("hazard", (1, 1, 1)), 0.05)
                continue
            s.quads(a[None], look, 0.7)
        ribs = max(2, int(deep / (h * 0.8)))
        for i in range(ribs):
            z = -deep * (i + 0.5) / ribs
            t = h * 0.05
            s.boxes([(-x + t, 0, z), (x - t, 0, z), (0, y - t, z)], [(2 * t, h, 2 * t), (2 * t, h, 2 * t),
                                                                     (w, 2 * t, 2 * t)], self.of("main", "plating"),
                    t * 0.3)
            s.boxes([(-x * 0.55, y - 2.4 * t, z), (x * 0.55, y - 2.4 * t, z)], [(w * 0.22, t * 0.7, t * 2)] * 2,
                    ("lit", (1.0, 0.95, 0.85), 3.0))
        t = min(w, h) * 0.09  # the collar
        s.boxes([(0, y + t * 0.4, t * 0.1), (0, -y - t * 0.4, t * 0.1), (-x - t * 0.4, 0, t * 0.1),
                 (x + t * 0.4, 0, t * 0.1)], [(w + 2.6 * t, t * 1.6, t * 2.4), (w + 2.6 * t, t * 1.6, t * 2.4),
                                              (t * 1.6, h, t * 2.4), (t * 1.6, h, t * 2.4)], self.of("main"), t * 0.3)
        s.boxes([(0, -y + 0.02 * h, -t * 0.5)], [(w, 0.03 * h, t)], ("hazard", (1, 1, 1)))
        for i in (-1, 1):
            s.boxes([(i * (x + t * 0.4), 0, t * 1.32)], [(t * 0.35, h * 0.9, t * 0.1)], self.shine)
        bay = Bay(tuple(mouth), tuple(way), (w, h, deep), mouth[1] - h / 2)
        if not isinstance(pads, list):
            across, rows, big = pads
            pads = [((i + 0.5) / across * w - x, -(j + 0.5) / rows * deep, big) for i in range(across)
                    for j in range(rows)]
        for px, pz, big in pads:
            p = (px, -y + 0.03, pz)
            s.disc(big * 0.52, self.of("mark"), p, sides=40, hole=big * 0.47)
            s.boxes([(p[0], p[1], p[2] + big * 0.3 * a) for a in (-1, 1)], [(big * 0.5, 0.02, big * 0.04)] * 2,
                    self.of("mark"))
            bay.pads.append((tuple((m @ (p[0], p[1], p[2], 1.0))[:3]), big))
        self.body.merge(s, m)
        self.bays.append(bay)
        self.lights.append((tuple((m @ (0, 0, -deep * 0.3, 1.0))[:3]), (1.0, 0.95, 0.85), 0.0))


# --------------------------------------------------------------------------- the classes


def _small(s):
    """One or two aboard: interceptor, fighter, bomber, scout, shuttle."""
    L, k, rng = s.long, s.kind, s.rng
    cell = L * 0.042
    w = {"interceptor": 0.062, "fighter": 0.082, "bomber": 0.115, "scout": 0.075, "shuttle": 0.14}[k]
    h = {"interceptor": 0.055, "fighter": 0.066, "bomber": 0.085, "scout": 0.07, "shuttle": 0.115}[k]
    nose = {"interceptor": 0.5, "fighter": 0.5, "bomber": 0.44, "scout": 0.48, "shuttle": 0.42}[k]
    a = float(rng.uniform(0.9, 1.1))
    f = s.loft([(-0.46, w * 0.62, h * 0.62, h * 0.55, 0.0), (-0.34, w * 0.95, h * 0.95, h * 0.8, 0.0),
                (-0.12, w * 1.0 * a, h * 1.0, h * 0.85, 0.0), (0.06, w * 0.92, h * 0.86, h * 0.8, 0.0),
                (0.24, w * 0.66, h * 0.62, h * 0.66, -0.004), (0.40, w * 0.36, h * 0.34, h * 0.4, -0.010),
                (nose, w * 0.10, h * 0.08, h * 0.1, -0.014)])
    s.clad(f, cell, stripe=(0.80, 0.86))
    y = f.at((0.13 * L - f.z0) / f.length, 0.5)[1]
    if k == "shuttle":
        s.canopy(0.27 * L,
                 f.at((0.27 * L - f.z0) / f.length, 0.5)[1] - 0.03 * L, w * L * 1.25, h * L * 0.62, 0.17 * L, 4)
    else:
        s.canopy((0.13 if k != "bomber" else 0.2) * L, y - 0.02 * L, w * L * (1.05 if k != "bomber" else 0.8),
                 h * L * 0.8, 0.24 * L)
    # a back, and air intakes beside the cockpit
    if k != "shuttle":
        g = s.loft([(-0.44, w * 0.18, h * 0.25, 0.01, h * 0.55), (-0.2, w * 0.42, h * 0.5, 0.01, h * 0.8),
                    (0.0, w * 0.40, h * 0.42, 0.01, h * 0.8), (0.04, w * 0.25, h * 0.2, 0.01, h * 0.8)])
        s.clad(g, cell * 0.8, [(0, 1, 0.22, 0.5)], bits=0.6, main="second")
        if s.style not in ("cut", "grown"):
            for z in (0.0, -0.02):
                s.body.both(Solid().box((w * L * 0.5, h * L * 0.7, 0.16 * L), s.of("second" if z else "main"),
                                        L * 0.006, (w * L * (1.05 + z), 0.0, (-0.05 + z) * L), (0.8, 1),
                                        (-0.02 * L, 0)))
            s.body.both(Solid().box((w * L * 0.36, h * L * 0.5, 0.01), s.of("dark", "grille"), 0,
                                    (w * L * 1.02, 0.0, 0.031 * L)))
    # engines and wings
    r = {"interceptor": 0.040, "fighter": 0.036, "bomber": 0.042, "scout": 0.046, "shuttle": 0.040}[k] * L
    span = {"interceptor": 0.30, "fighter": 0.33, "bomber": 0.44, "scout": 0.24, "shuttle": 0.26}[k] * L * a
    x = w * L
    if k == "interceptor":
        s.nozzle((0, 0, -0.47 * L), r * 1.15, 0.13 * L)
        s.nozzle((x * 1.0, -0.004 * L, -0.41 * L), r * 0.7, 0.2 * L)
        s.wing((x * 0.7, 0, -0.17 * L), (span, -0.035 * L, -0.33 * L), (0.34 * L, 0.09 * L), 0.030 * L, end="gun")
        s.wing((x * 0.5, 0.03 * L, -0.33 * L), (span * 0.42, 0.13 * L, -0.45 * L), (0.16 * L, 0.06 * L), 0.018 * L)
        s.wing((x * 0.6, 0, 0.2 * L), (x * 2.2, 0.005 * L, 0.15 * L), (0.08 * L, 0.03 * L), 0.012 * L, mark=False)
    elif k == "fighter":
        s.nozzle((x * 0.72, 0.004 * L, -0.45 * L), r * 1.05, 0.2 * L)
        lift = float(rng.uniform(-0.09, 0.09)) * L
        s.wing((x * 0.7, 0, -0.14 * L), (span, lift, -0.20 * L), (0.30 * L, 0.12 * L), 0.034 * L, end="gun")
        s.wing((x * 0.7, 0.02 * L, -0.34 * L), (x + 0.07 * L, 0.15 * L, -0.42 * L), (0.17 * L, 0.07 * L), 0.02 * L)
        s.wing((x * 0.7, -0.02 * L, -0.36 * L), (x + 0.05 * L, -0.09 * L, -0.42 * L), (0.12 * L, 0.05 * L), 0.016 * L,
               mark=False)
    elif k == "bomber":
        s.nozzle((x * 0.55, 0.0, -0.45 * L), r, 0.12 * L)
        s.nozzle((x * 1.7, -0.01 * L, -0.30 * L), r * 1.1, 0.24 * L)
        s.wing((x * 0.7, 0, -0.10 * L), (span, 0.03 * L, -0.18 * L), (0.36 * L, 0.16 * L), 0.045 * L, end="pod")
        s.wing((x * 0.4, 0.05 * L, -0.34 * L), (x * 0.9, 0.17 * L, -0.43 * L), (0.18 * L, 0.09 * L), 0.022 * L)
        for i in range(3):
            s.pod((x * 1.5 + i * 0.045 * L, -0.045 * L, -0.06 * L - i * 0.01 * L), 0.15 * L, 0.014 * L)
            s.pod((-x * 1.5 - i * 0.045 * L, -0.045 * L, -0.06 * L - i * 0.01 * L), 0.15 * L, 0.014 * L)
        s.mount((0, f.at(0.36, 0.5)[1] + h * L * 0.5, -0.16 * L), (0, 1, 0), 0.045 * L)
        s.gun((x * 0.4, -h * L * 0.6, 0.33 * L), 0.12 * L, 0.006 * L)
        s.gun((-x * 0.4, -h * L * 0.6, 0.33 * L), 0.12 * L, 0.006 * L)
    elif k == "scout":
        s.nozzle((0, 0, -0.45 * L), r * 1.3, 0.14 * L)
        s.wing((x * 0.7, 0, -0.22 * L), (span, 0.06 * L, -0.30 * L), (0.2 * L, 0.07 * L), 0.024 * L, end="light")
        s.wing((x * 0.7, 0, -0.26 * L), (span * 0.8, -0.08 * L, -0.33 * L), (0.16 * L, 0.06 * L), 0.02 * L)
        s.gun((x * 0.5, -h * L * 0.75, 0.22 * L), 0.14 * L, 0.006 * L)
        s.body.lathe([(0, 0), (0.075 * L, 0.01 * L), (0.085 * L, 0.02 * L), (0.075 * L, 0.03 * L), (0, 0.035 * L)],
                     s.of("main"), 32, place((0, h * L * 1.45, -0.2 * L)))
        s.masts([(0, h * L * 1.6, -0.3 * L), (0.02 * L, h * L, -0.38 * L)], 0.09 * L)
    else:
        s.nozzle((x * 0.95, 0.03 * L, -0.40 * L), r, 0.2 * L)
        s.nozzle((x * 0.95, -0.05 * L, -0.40 * L), r * 0.8, 0.18 * L)
        s.wing((x * 0.8, 0.02 * L, -0.2 * L), (span, 0.08 * L, -0.26 * L), (0.2 * L, 0.1 * L), 0.03 * L, end="light")
        s.wing((x * 0.5, 0.07 * L, -0.32 * L), (x * 0.8, 0.2 * L, -0.4 * L), (0.16 * L, 0.08 * L), 0.022 * L)
        s.airlock((-x * 1.0, 0.0, -0.02 * L), (-1, 0, 0), 0.05 * L)
        z = np.linspace(-0.05, 0.13, 4) * L
        s.body.both(Solid().boxes([(x * 0.985, 0.028 * L, v) for v in z], [(0.012 * L, 0.028 * L, 0.03 * L)] * 4,
                                  ("glass", (0.9, 0.75, 0.5), 0.7), 0.01))
    if not s.docks:
        s.airlock((0, -h * L * 0.84, -0.05 * L), (0, -1, 0), 0.026 * L)
    foot = -h * L * 0.9 - (0.055 if k != "shuttle" else 0.03) * L
    s.legs([(0, -h * L * 0.5, 0.25 * L), (x * 0.75, -h * L * 0.5, -0.24 * L)], foot, L * 0.007)
    s.light((span * 0.98 if k != "scout" else x, 0.01 * L, -0.12 * L), (0.1, 1.0, 0.2), both=True)
    s.light((0, h * L * 1.5 if k != "shuttle" else 0.2 * L, -0.36 * L), (1.0, 1.0, 1.0), 1.0)


def _medium(s):
    """A crew's ship, with room to walk about: courier, corvette, gunship, freighter, miner; and the
    Marauder."""
    L, k, rng = s.long, s.kind, s.rng
    cell = max(0.9, L * 0.026)
    a = float(rng.uniform(0.94, 1.06))
    work = k in ("freighter", "miner")
    w, h = {
        "courier": (0.095, 0.075), "corvette": (0.095, 0.07), "gunship": (0.115, 0.085), "marauder": (0.118, 0.072),
        "freighter": (0.085, 0.075),
        "miner": (0.10, 0.085)
    }[k]
    w *= a
    if not work:
        f = s.loft([(-0.46, w * 0.72, h * 0.75, h * 0.65), (-0.36, w * 1.0, h, h * 0.85),
                    (-0.08, w * 1.02, h * 1.0, h * 0.95), (0.12, w * 0.86, h * 0.86, h * 0.9),
                    (0.3, w * 0.62, h * 0.56, h * 0.7, -0.004), (0.44, w * 0.34, h * 0.28, h * 0.42, -0.012),
                    (0.5, w * 0.12, h * 0.1, h * 0.16, -0.016)])
        s.clad(f, cell, stripe=(0.72, 0.76), windows=0.22)
        g = s.loft([(-0.40, w * 0.40, h * 0.42, 0.01, h * 0.8), (-0.25, w * 0.62, h * 0.62, 0.01, h * 0.86),
                    (0.06, w * 0.55, h * 0.52, 0.01, h * 0.86), (0.2, w * 0.3, h * 0.2, 0.01, h * 0.66)])
        s.clad(g, cell * 0.85, [(0, 1, 0.22, 0.5)], main="second", windows=0.3)
        s.canopy(0.20 * L, h * L * 0.50, w * L * 0.9, h * L * 0.62, 0.15 * L, 5)
        top = h * L * 1.42
    else:
        # the front with the bridge, a spine, and what's carried on it
        f = s.loft([(0.20, w * 0.9, h * 0.95, h * 0.9), (0.26, w * 1.05, h * 1.05, h),
                    (0.36, w * 1.0, h * 0.95, h * 0.9), (0.45, w * 0.7, h * 0.55, h * 0.7, -0.005),
                    (0.5, w * 0.4, h * 0.25, h * 0.4, -0.01)])
        s.clad(f, cell, stripe=(0.3, 0.38), windows=0.35)
        s.canopy(0.40 * L, h * L * 0.45, w * L * 1.0, h * L * 0.75, 0.13 * L, 5)
        g = s.loft([(-0.36, w * 0.42, h * 0.42, h * 0.42), (0.22, w * 0.42, h * 0.42, h * 0.42)], n=(6, 6))
        s.clad(g, cell * 0.9, bits=1.5, main="dark", second="metal")
        t = s.loft([(-0.48, w * 0.8, h * 0.8, h * 0.8), (-0.44, w * 1.1, h * 1.05, h), (-0.33, w * 1.1, h * 1.05, h),
                    (-0.29, w * 0.8, h * 0.8, h * 0.8)])
        s.clad(t, cell, stripe=(0.65, 0.75))
        top = h * L * 1.05
        n = 4 if k == "freighter" else 2
        step = 0.47 / n
        for i in range(n):
            z = (-0.27 + step * (i + 0.5)) * L
            if k == "freighter":
                for x in (1, -1):
                    for y in (1, -1):
                        size = np.array([w * L * 0.98, h * L * 0.92, step * L * 0.9])
                        c = np.array([x * w * L * 0.96, y * h * L * 0.52, z])
                        hue = [
                            s.of("mark"),
                            s.of("main"),
                            s.of("second"), ("paint", (0.25, 0.42, 0.45)), ("paint", (0.5, 0.18, 0.14))
                        ][int(rng.integers(5))]
                        s.body.box(size, hue, 0.12, c)
                        m = 9
                        zz = np.linspace(-0.44, 0.44, m) * size[2]
                        s.body.boxes([(c[0], c[1], c[2] + q) for q in zz], [(size[0] * 1.02, size[1] * 1.02, 0.14)] * m,
                                     hue, 0.03)
                        s.lofts.append(
                            Loft([(c[2] - size[2] / 2, size[0] / 2, size[1] / 2, size[1] / 2, c[1], 12, 12, c[0]),
                                  (c[2] + size[2] / 2, size[0] / 2, size[1] / 2, size[1] / 2, c[1], 12, 12, c[0])]))
            else:
                for x in (1, -1):
                    c = (x * w * L * 1.05, 0.0, z)
                    r = h * L * 0.95
                    s.body.lathe([(0, -step * L * 0.46), (r * 0.6, -step * L * 0.44), (r, -step * L * 0.34),
                                  (r, step * L * 0.34), (r * 0.6, step * L * 0.44), (0, step * L * 0.46)], s.of("main"),
                                 32, place(c, pitch=90))
                    for q in (-0.3, 0.0, 0.3):
                        s.body.lathe([(r, -0.2), (r * 1.05, -0.12), (r * 1.05, 0.12), (r, 0.2)],
                                     s.of("mark" if q == 0 else "metal"), 32,
                                     place((c[0], c[1], c[2] + q * step * L), pitch=90))
                    s.lofts.append(
                        Loft([(c[2] - step * L * 0.45, r, r, r, 0, 2, 2, c[0]),
                              (c[2] + step * L * 0.45, r, r, r, 0, 2, 2, c[0])]))
        if k == "miner":  # arms ahead, with their drills
            for x in (1, -1):
                p = np.array([x * w * L * 1.0, -h * L * 0.5, 0.33 * L])
                e, q = p + (x * w * L * 0.5, -0.02 * L, 0.08 * L), p + (x * w * L * 0.25, -0.01 * L, 0.18 * L)
                s.body.tube([p, e, q], [0.016 * L, 0.013 * L, 0.012 * L], s.of("mark"), 12)
                s.body.ball(0.02 * L, s.of("metal"), e, 10, 16)
                s.body.lathe([(0, 0), (0.022 * L, 0), (0.026 * L, 0.012 * L), (0.02 * L, 0.03 * L),
                              (0.012 * L, 0.05 * L), (0, 0.075 * L)], s.of("metal"), 9, place(q, pitch=90), 5.0)
    x, r = w * L, h * L
    if k == "courier":
        s.nozzle((x * 0.95, 0.1 * r, -0.40 * L), 0.044 * L, 0.24 * L)
        s.nozzle((0, 0, -0.465 * L), 0.032 * L, 0.08 * L)
        s.wing((x * 1.1, 0, -0.18 * L), (0.29 * L, 0.05 * L, -0.33 * L), (0.24 * L, 0.09 * L), 0.028 * L, end="light")
        s.wing((x * 0.9, r * 0.7, -0.35 * L), (x * 1.5, r * 2.0, -0.45 * L), (0.13 * L, 0.07 * L), 0.016 * L)
        s.mount((0, top, -0.16 * L), (0, 1, 0), 0.026 * L)
    elif k == "corvette":
        s.nozzle((x * 0.55, 0.3 * r, -0.455 * L), 0.032 * L, 0.1 * L)
        s.nozzle((x * 1.5, -0.1 * r, -0.36 * L), 0.036 * L, 0.24 * L)
        s.wing((x * 0.9, -0.1 * r, -0.12 * L), (0.27 * L, -0.06 * L, -0.24 * L), (0.26 * L, 0.12 * L), 0.032 * L,
               end="gun")
        s.wing((x * 0.8, 0.5 * r, -0.33 * L), (x * 1.7, 2.3 * r, -0.44 * L), (0.16 * L, 0.08 * L), 0.02 * L)
        s.mount((0, top, -0.12 * L), (0, 1, 0), 0.030 * L)
        s.mount((x * 0.55, -r * 0.8, 0.1 * L), (0, -1, 0), 0.024 * L, True)
    elif k == "marauder":  # broad and low, with a ram either side of her bows to hold a door open with
        s.nozzle((x * 0.42, 0, -0.465 * L), 0.040 * L, 0.10 * L)
        s.nozzle((x * 1.35, 0.1 * r, -0.33 * L), 0.044 * L, 0.26 * L)
        s.wing((x * 0.95, 0.2 * r, -0.10 * L), (0.25 * L, -0.075 * L, -0.20 * L), (0.30 * L, 0.14 * L), 0.036 * L,
               end="gun")
        s.wing((x * 0.9, 0.5 * r, -0.36 * L), (x * 2.0, 1.7 * r, -0.47 * L), (0.15 * L, 0.07 * L), 0.022 * L)
        s.wing((x * 0.8, -0.2 * r, 0.16 * L), (x * 1.15, -0.35 * r, 0.40 * L), (0.22 * L, 0.10 * L), 0.040 * L)
        for i in range(5):
            s.body.both(Solid().box((x * 0.16, r * 0.30, 0.050 * L), s.of("mark" if i % 2 else "metal"), 0.12,
                                    (x * (1.02 - 0.012 * i), r * 0.05, (0.10 - i * 0.055) * L)))
        s.mount((0, top, -0.16 * L), (0, 1, 0), 0.034 * L)
        s.mount((x * 0.6, -r * 0.85, 0.0), (0, -1, 0), 0.024 * L, True)
    elif k == "gunship":
        s.nozzle((x * 0.5, 0.4 * r, -0.46 * L), 0.034 * L, 0.1 * L)
        s.nozzle((x * 0.5, -0.45 * r, -0.46 * L), 0.034 * L, 0.1 * L)
        for y in (0.62, -0.62):
            s.wing((x * 0.9, y * r * 0.6, -0.1 * L), (0.25 * L, y * 1.9 * r, -0.14 * L), (0.24 * L, 0.12 * L),
                   0.034 * L, end="gun")
        s.mount((0, top, -0.2 * L), (0, 1, 0), 0.034 * L)
        s.mount((0, top * 0.9, 0.0), (0, 1, 0), 0.034 * L)
        s.mount((x * 1.0, 0, 0.06 * L), (1, 0, 0), 0.026 * L, True)
        s.mount((0, -r * 0.96, 0.02 * L), (0, -1, 0), 0.03 * L)
        for i in range(4):
            s.body.both(Solid().box((x * 0.3, r * 0.22, 0.10 * L), s.of("mark"), 0.1,
                                    (x * 1.12, r * (0.5 - i * 0.3), -0.29 * L)))
    else:
        s.nozzle((x * 0.62, r * 0.45, -0.48 * L), 0.032 * L, 0.05 * L)
        s.nozzle((x * 0.62, -r * 0.5, -0.48 * L), 0.032 * L, 0.05 * L)
        s.nozzle((0, 0, -0.485 * L), 0.022 * L, 0.05 * L)
        s.wing((x * 0.9, 0, -0.38 * L), (0.2 * L, 0.0, -0.41 * L), (0.12 * L, 0.08 * L), 0.02 * L, end="light")
        s.mount((0, top, -0.38 * L), (0, 1, 0), 0.024 * L)
        s.mount((0, h * L * 1.03, 0.27 * L), (0, 1, 0), 0.022 * L)
    s.airlock((-x * (1.0 if not work else 1.04), 0.0, (0.02 if not work else 0.29) * L), (-1, 0, 0), 1.7)
    s.docks.append(((0.0, -r * (0.9 if not work else 0.97), (-0.05 if not work else 0.29) * L), (0.0, -1.0, 0.0)))
    foot = -r * 1.0 - max(2.2, 0.032 * L)
    s.legs([(x * (0.4 if not work else 0.55), -r * 0.6, 0.27 * L), (x * 0.75, -r * 0.6, -0.36 * L)], foot, L * 0.0055)
    _ramp(s, (0.05 if not work else 0.24) * L, -r * 0.9, foot)
    s.masts([(x * 0.25, top * 0.98, -0.28 * L), (-x * 0.3, top * 0.98, -0.3 * L), (0, top, -0.33 * L)], 0.06 * L)
    s.light((x * 1.02, 0.02 * L, 0.10 * L if not work else 0.32 * L), (0.1, 1.0, 0.2), both=True)
    s.light((0, top + 0.01 * L, -0.3 * L), (1.0, 1.0, 1.0), 1.0)
    s.light((0, -r, 0.0), (1.0, 0.2, 0.1), 1.6)


def _ramp(s, z, y, foot):
    """The way down to the ground: a part of its own."""
    wide, long = 2.6, (y - foot) * 1.9
    r = Solid()
    m = place((0, y, z), pitch=math.degrees(math.asin(min(0.95, (y - foot) / max(long, 1e-6)))))
    r.box((wide, 0.16, long), s.of("metal", "tread"), 0.03, (0, 0, long / 2), matrix=m)
    r.boxes([(x, 0.1, long / 2) for x in (-wide / 2, wide / 2)], [(0.14, 0.22, long)] * 2, ("hazard", (1, 1, 1)), 0.02,
            matrix=m)
    for x in (-1, 1):
        r.tube([(x * wide / 2, y + 0.2, z), (x * wide / 2, foot + (y - foot) * 0.45, z + long * 0.45)], 0.06,
               s.of("metal"), 8)
    s.parts["ramp"], s.ramp = r, (0.0, foot, z + math.sqrt(max(0.0, long**2 - (y - foot)**2)) + 0.5)


def _large(s):
    """Ships that never land: frigate, destroyer, hauler, cruiser, carrier, supercarrier, dreadnought."""
    L, k, rng = s.long, s.kind, s.rng
    cell = {
        "frigate": 5.0, "destroyer": 7.5, "hauler": 9.0, "cruiser": 12.0, "constructor": 14.0,
        "carrier": 20.0, "supercarrier": 32.0, "dreadnought": 34.0
    }[k]
    a = float(rng.uniform(0.94, 1.06))
    if k == "hauler":
        return _hauler(s, cell)
    if k == "constructor":
        return _constructor(s, cell)
    if k in ("carrier", "supercarrier"):
        return _carrier(s, cell)
    w, h = {
        "frigate": (0.085, 0.06), "destroyer": (0.095, 0.05), "cruiser": (0.095, 0.055), "dreadnought": (0.14, 0.06)
    }[k]
    w *= a
    curved = not s.look["straight"]
    bow = [(0.30, w * 0.62, h * 0.62, h * 0.7), (0.43, w * 0.36, h * 0.4, h * 0.5, -0.002),
           (0.5, w * (0.16 if curved else 0.22), h * 0.16, h * 0.26, -0.004)]
    if k == "dreadnought":
        bow = [(0.28, w * 0.74, h * 0.72, h * 0.8), (0.42, w * 0.55, h * 0.5, h * 0.62),
               (0.5, w * 0.34, h * 0.24, h * 0.36)]
    # hangars in its sides, unless it's a frigate
    bay = k != "frigate"
    f = s.loft([(-0.47, w * 0.62, h * 0.7, h * 0.6), (-0.40, w * 0.95, h * 0.95,
                                                      h * 0.9), (-0.12, w, h, h), (0.10, w * 0.96, h * 0.95, h)] + bow)
    zb, deep = -0.02, 0.0
    if bay:
        bh = {"destroyer": 0.024, "cruiser": 0.022, "dreadnought": 0.02}[k] * L
        bw = {"destroyer": 0.10, "cruiser": 0.10, "dreadnought": 0.09}[k] * L
        deep = w * L * 0.9
        u0, u1 = (((zb * L + q * bw / 2) - f.z0) / f.length for q in (-1, 1))
        ranges = [(0, 1, 0, 0.17), (0, 1, 0.33, 0.5), (0, u0, 0.17, 0.33), (u1, 1, 0.17, 0.33)]
        edge = f.at((u0 + u1) / 2, 0.25)[0]
        n = max(1, int(bw / 36))
        s.hangar((edge * 1.0, 0.0, zb * L), (1, 0, 0), (bw, bh, deep), cell, (n, 1, min(bh * 2.0, bw / n, deep) * 0.8))
        s.hangar((-edge * 1.0, 0.0, zb * L), (-1, 0, 0), (bw, bh, deep), cell,
                 (n, 1, min(bh * 2.0, bw / n, deep) * 0.8))
        s.body.boxes([(sx * edge * 0.985, sy * bh * (0.5 + 0.62), zb * L) for sx in (-1, 1) for sy in (-1, 1)],
                     [(edge * 0.05, bh * 1.35, bw * 1.18)] * 4, s.of("second", "plating"), bh * 0.05)
    else:
        ranges = None
    s.clad(f, cell, ranges, stripe=(0.79, 0.81), windows=0.28)
    # a second deck, a tower, and trenches of machinery along the sides
    g = s.loft([(-0.42, w * 0.44, h * 0.4, 0.004, h * 0.86), (-0.32, w * 0.62, h * 0.62, 0.004, h * 0.9),
                (-0.02, w * 0.52, h * 0.52, 0.004, h * 0.92), (0.16, w * 0.3, h * 0.24, 0.004, h * 0.8)])
    s.clad(g, cell * 0.8, [(0, 1, 0.22, 0.5)], main="second", windows=0.3)
    _tower(s, -0.27 * L, h * L * 1.4,
           {"frigate": 0.075, "destroyer": 0.06, "cruiser": 0.055, "dreadnought": 0.045}[k] * L, cell)
    b = s.loft([(-0.36, w * 0.5, 0.004, h * 0.42, -h * 0.9), (-0.1, w * 0.56, 0.004, h * 0.5, -h * 0.92),
                (0.14, w * 0.3, 0.004, h * 0.26, -h * 0.84)])
    s.clad(b, cell * 0.8, [(0, 1, 0.0, 0.28)], main="second")
    _trench(s, f, 0.245 if not bay else 0.36, (-0.38, 0.22), cell)
    if k == "dreadnought":  # armoured shoulders and a great gun
        for y in (0.35, -0.45):
            q = s.loft([(-0.40, w * 0.18, h * 0.24, h * 0.24, h * y, w * 0.95),
                        (-0.2, w * 0.24, h * 0.32, h * 0.32, h * y, w * 1.02),
                        (0.2, w * 0.2, h * 0.28, h * 0.28, h * y, w * 0.86),
                        (0.3, w * 0.08, h * 0.1, h * 0.1, h * y, w * 0.7)], mirrored=True)
            s.clad(q, cell, [(0, 1, 0, 1)], windows=0.0)
        m = place((0, -h * L * 0.2, 0.47 * L), pitch=90)
        rr = h * L * 0.2
        s.body.lathe([(rr * 1.5, -0.06 * L), (rr * 1.5, 0.02 * L), (rr * 1.2, 0.05 * L), (rr, 0.05 * L),
                      (rr * 0.9, 0.0), (0, -0.02 * L)], s.of("metal"), 40, m)
        s.body.disc(rr * 0.85, s.shine, (0, -h * L * 0.2, 0.471 * L), (0, 0, 1), 40)
        s.guns.append((0.0, -h * L * 0.2, 0.53 * L))
    # engines
    x, y = w * L, h * L
    if k == "frigate":
        s.nozzle((x * 0.42, 0.18 * y, -0.475 * L), 0.028 * L, 0.05 * L)
        s.nozzle((x * 1.05, -0.1 * y, -0.42 * L), 0.024 * L, 0.12 * L)
        s.wing((x * 0.9, 0, -0.30 * L), (0.2 * L, 0.05 * L, -0.38 * L), (0.16 * L, 0.08 * L), 0.022 * L, cell * 0.7,
               end="light")
        s.wing((x * 0.7, -0.5 * y, -0.30 * L), (0.14 * L, -0.12 * L, -0.38 * L), (0.14 * L, 0.06 * L), 0.018 * L,
               cell * 0.7)
    else:
        s.nozzle((x * 0.36, 0.02 * y, -0.478 * L), 0.026 * L, 0.045 * L)
        s.nozzle((x * 0.80, 0.02 * y, -0.455 * L), 0.020 * L, 0.05 * L)
        s.nozzle((x * 0.18, 0.62 * y, -0.468 * L), 0.010 * L, 0.03 * L)
        s.nozzle((x * 0.5, 0.60 * y, -0.462 * L), 0.010 * L, 0.03 * L)
        if s.look["wings"] in ("crescent", "fins", "blades"):
            s.wing((x * 0.9, 0, -0.32 * L), (0.24 * L, 0.03 * L, -0.40 * L), (0.18 * L, 0.05 * L), 0.02 * L, cell)
        else:
            s.wing((x * 0.9, 0, -0.36 * L), (0.16 * L, 0.0, -0.40 * L), (0.12 * L, 0.07 * L), 0.018 * L, cell)
    # turrets down its back, its shoulders and under it
    size = {"frigate": 0.020, "destroyer": 0.017, "cruiser": 0.014, "dreadnought": 0.012}[k] * L
    for z in np.linspace(0.02, 0.28, {"frigate": 2, "destroyer": 3, "cruiser": 4, "dreadnought": 5}[k]):
        u = (z * L - f.z0) / f.length
        p, n = f.at(u, 0.43), f.normal(u, 0.43)
        s.mount(tuple(p), tuple(n), size, True)
        if z > 0.1:
            p, n = f.at(u, 0.07), f.normal(u, 0.07)
            s.mount(tuple(p), tuple(n), size * 0.9, True)
    for z in (-0.33, -0.2):
        u = (z * L - f.z0) / f.length
        p, n = f.at(u, 0.36), f.normal(u, 0.36)
        s.mount(tuple(p), tuple(n), size * 0.8, True)
    u = (0.2 * L - f.z0) / f.length
    p, n = f.at(u, 0.75), f.normal(u, 0.75)
    s.airlock(tuple(p), (-1.0, 0.0, 0.0), 2.4)
    s.masts([(x * q, y * 1.35, z * L)
             for q, z in ((0.2, -0.12), (-0.24, -0.15), (0.1, -0.36), (-0.1, 0.05), (0.15, 0.1))], 0.03 * L)
    for z in (-0.35, 0.0, 0.3):
        q = f.at((z * L - f.z0) / f.length, 0.25)
        s.light((q[0] * 1.01, q[1], q[2]), (0.1, 1.0, 0.2), both=True)
    s.light((0, y * 1.05, 0.33 * L), (1, 1, 1), 1.4)
    s.eye = (0.0, h * L * 1.4 + 0.05 * L, -0.24 * L)


def _tower(s, z, y, high, cell):
    """The island: decks one on another, a bridge with a view, dishes."""
    k, rng = s.look, s.rng
    if s.style in ("aumbrel", "grown", "cut"):
        q = Loft([(-high * 0.9, high * 0.16, high * 0.3, high * 0.5, 0, *k["n"], 0),
                  (-high * 0.2, high * 0.42, high * 0.9, high * 0.5, 0, *k["n"], 0),
                  (high * 0.5, high * 0.36, high * 0.62, high * 0.5, 0, *k["n"], 0),
                  (high * 1.1, high * 0.12, high * 0.1, high * 0.4, 0, *k["n"], 0)], k["straight"], place((0, y, z)))
        s.lofts.append(q)
        s.clad(q, cell * 0.6, bits=0.5)
        r = high * 0.09
        s.body.boxes([(0, y + high * 0.62, z + high * 0.42)], [(high * 0.5, r, r * 2)], s.shine, r * 0.3)
        s.masts([(0, y + high * 0.85, z - high * 0.2)], high * 0.7)
        return
    at, size, yy = [], [], y - high * 0.1
    for i, (w, h, d) in enumerate(((0.95, 0.34, 1.7), (0.70, 0.30, 1.25), (0.52, 0.22, 0.9), (1.05, 0.14, 0.42))):
        at.append((0, yy + h * high / 2, z - high * 0.1 * i)), size.append((w * high, h * high, d * high))
        yy += h * high
        s.lofts.append(
            Loft([
                (at[-1][2] - size[-1][2] / 2, size[-1][0] / 2, size[-1][1] / 2, size[-1][1] / 2, at[-1][1], 12, 12, 0),
                (at[-1][2] + size[-1][2] / 2, size[-1][0] / 2, size[-1][1] / 2, size[-1][1] / 2, at[-1][1], 12, 12, 0)
            ]))
    b = high * 0.02
    for i in range(4):
        s.body.box(size[i], s.of("main" if i % 2 == 0 else "second", "plating" if i != 3 else None), b, at[i],
                   (0.94, 0.92))
        if k["windows"] and i < 3:
            w, h, d = size[i]
            s.body.boxes([(x * w * 0.488, at[i][1], at[i][2]) for x in (-1, 1)], [(w * 0.01, h * 0.55, d * 0.8)] * 2,
                         ("windows", k["second"], 0.5))
    w, h, d = size[3]
    s.body.box((w * 0.9, h * 0.42, 0.3),
               ("windows" if k["windows"] else "lit", k["second"] if k["windows"] else k["glow"], 1.0), 0,
               (0, at[3][1] + h * 0.05, at[3][2] + d * 0.485))
    s.masts([(x * high * 0.3, yy, z - high * (0.3 + 0.05 * i)) for i, x in enumerate((-1, -0.4, 0.1, 0.7, 1))],
            high * 0.55)
    s.light((0, yy + high * 0.62, z - high * 0.4), (1.0, 0.15, 0.1), 1.8)
    del rng


def _trench(s, f, v, span, cell):
    """A band of machinery let into the side."""
    if s.detail < 0.45 or s.look["bits"] <= 0:
        return
    rng, L = s.rng, s.long
    n = int((span[1] - span[0]) * L / cell * 4.0 * min(1.3, s.look["bits"]))
    z = np.sort(rng.uniform(span[0], span[1], n)) * L
    v = v + rng.uniform(-0.016, 0.016, n)
    u = (z - f.z0) / f.length
    p, nn = f.at(u, v), f.normal(u, v)
    ahead = np.array([0.0, 0.0, 1.0]) - nn * nn[:, 2:]
    ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
    frames = np.stack([np.cross(nn, ahead), nn, ahead], 2)
    size = cell * rng.uniform(0.08, 0.36, (n, 3)) * (1.0, 0.7, 1.6)
    what = rng.integers(0, 4, n)
    side = Solid()
    for i, look in enumerate((s.of("metal"), s.of("dark", "plating"), s.of("second", "plating"), s.of("dark",
                                                                                                      "grille"))):
        w = what == i
        side.boxes(p[w], size[w], look, cell * 0.01, frames=frames[w], low=0.4)
    s.body.both(side)


def _carrier(s, cell):
    """Two great slabs with the flight deck through the whole length between them."""
    L, k = s.long, s.kind
    w = 0.125 if k == "carrier" else 0.14
    h, gap = (0.030, 0.024) if k == "carrier" else (0.030, 0.026)
    n = s.look["n"] if s.look["n"][0] < 3 else (5.0, 5.0)
    y1, y0 = gap / 2 + h * 0.72, -gap / 2 - h * 0.85
    top = s.loft([(-0.46, w * 0.7, h * 0.7, h * 0.7, y1), (-0.38, w, h, h * 0.72, y1), (0.1, w, h, h * 0.72, y1),
                  (0.32, w * 0.8, h * 0.8, h * 0.72, y1), (0.44, w * 0.6, h * 0.45, h * 0.7, y1)], n=n)
    low = s.loft([(-0.46, w * 0.7, h * 0.85, h * 0.8, y0), (-0.38, w, h * 0.85, h * 1.2, y0),
                  (0.05, w, h * 0.85, h * 1.2, y0), (0.34, w * 0.86, h * 0.85, h * 0.8, y0),
                  (0.5, w * 0.66, h * 0.8, h * 0.3, y0)], n=n)
    s.clad(top, cell, windows=0.3, stripe=(0.9, 0.93))
    s.clad(low, cell, windows=0.3)
    # its sides, engines' block, and the deck between
    q = s.loft([(-0.40, w * 0.16, gap * 1.1, gap * 1.1, 0, w * 0.84),
                (0.06, w * 0.16, gap * 1.1, gap * 1.1, 0, w * 0.84),
                (0.14, w * 0.10, gap * 0.9, gap * 0.9, 0, w * 0.8)], mirrored=True, n=(5, 5))
    s.clad(q, cell * 0.8, [(0, 1, 0, 1)], windows=0.35)
    bw, bh = w * 1.30 * L, gap * L * 0.92
    deep = 0.62 * L
    pads = (3, 9 if k == "carrier" else 13, min(bw / 3, 60.0) * 0.72)
    s.hangar((0, 0, 0.20 * L), (0, 0, 1), (bw, bh, deep), cell, pads)
    z = np.linspace(0.21, 0.43, 12) * L  # the runway ahead of the mouth
    yy = low.at(0.8, 0.5)[1] + 0.3
    s.body.box((bw * 0.62, 0.6, 0.26 * L), s.of("metal", "tread"), 0.1, (0, yy, 0.33 * L))
    s.body.both(Solid().boxes([(bw * 0.29, yy + 0.4, v) for v in z], [(1.6, 0.5, 4.0)] * 12, s.shine, 0.1))
    s.body.boxes([(0, yy + 0.35, v) for v in z], [(1.4, 0.12, 0.012 * L)] * 12, s.of("mark"))
    _tower(s, -0.20 * L, (y1 + h) * L * 0.97, 0.05 * L, cell)
    _trench(s, low, 0.25, (-0.36, 0.3), cell)
    _trench(s, top, 0.27, (-0.36, 0.2), cell)
    for x in (0.18, 0.5, 0.82):
        s.nozzle((x * w * L, y0 * L, -0.465 * L), 0.020 * L, 0.04 * L)
        s.nozzle((x * w * L, y1 * L, -0.462 * L), 0.013 * L, 0.03 * L)
    size = 0.010 * L if k == "carrier" else 0.0075 * L
    for f, vs in ((top, (0.44, 0.33)), (low, (0.06, 0.18))):
        for zz in np.linspace(-0.32, 0.26, 6 if k == "carrier" else 9):
            u = (zz * L - f.z0) / f.length
            for v in vs:
                s.mount(tuple(f.at(u, v)), tuple(f.normal(u, v)), size, True)
    p = low.at(0.6, 0.75)
    s.airlock(tuple(p), (-1.0, 0.0, 0.0), 3.0)
    for zz in (-0.36, -0.1, 0.2, 0.44):
        q = low.at((zz * L - low.z0) / low.length, 0.25)
        s.light((q[0] * 1.01, q[1], q[2]), (0.1, 1.0, 0.2), both=True, r=0.0018 * L)
    s.eye = (0.0, (y1 + h) * L + 0.045 * L, -0.17 * L)


def _hauler(s, cell):
    """A tug's nose, a long spine, and hundreds of containers."""
    L, rng = s.long, s.rng
    w, h = 0.05, 0.045
    f = s.loft([(0.38, w * 0.7, h * 0.8, h * 0.8), (0.41, w, h, h), (0.46, w * 0.9, h * 0.8, h * 0.9),
                (0.5, w * 0.4, h * 0.3, h * 0.5)])
    s.clad(f, cell * 0.7, windows=0.3, stripe=(0.4, 0.5))
    t = s.loft([(-0.49, w * 0.8, h * 0.8, h * 0.8), (-0.46, w * 1.2, h * 1.2, h * 1.2),
                (-0.37, w * 1.2, h * 1.2, h * 1.2), (-0.34, w * 0.6, h * 0.6, h * 0.6)])
    s.clad(t, cell * 0.8, stripe=(0.6, 0.7))
    g = s.loft([(-0.36, w * 0.24, h * 0.24, h * 0.24), (0.4, w * 0.24, h * 0.24, h * 0.24)], n=(6, 6))
    s.clad(g, cell * 0.6, main="dark", second="metal")
    size = np.array([0.028, 0.026, 0.066]) * L
    at, hue = [], []
    colours = [
        s.look["mark"], s.look["main"], s.look["second"], (0.22, 0.40, 0.44), (0.52, 0.18, 0.13), (0.55, 0.50, 0.42),
        (0.20, 0.27, 0.42)
    ]
    for z in np.linspace(-0.295, 0.335, 10):
        for x in (-1.5, -0.5, 0.5, 1.5):
            for y in (-1, 0, 1):
                if (abs(x) > 1 or y) and rng.random() < 0.9:
                    at.append((x * size[0] * 1.06, y * size[1] * 1.1, z * L)), hue.append(colours[int(rng.integers(7))])
    at, hue = np.array(at), np.array(hue)
    s.body.boxes(at, np.repeat(size[None], len(at), 0), ("plating", (1, 1, 1)), 0.4, tint=hue)
    if s.detail > 0.45:
        for q in (-0.38, -0.13, 0.13, 0.38):
            s.body.boxes(at + (0, 0, q * size[2]), np.repeat([size * (1.02, 1.02, 0.03)], len(at), 0),
                         ("paint", (1, 1, 1)), 0.05, tint=hue * 0.8)
    for z in np.linspace(-0.33, 0.37, 11):  # the frames that hold them
        s.body.boxes([(0, y * size[1] * 1.7, z * L) for y in (-1, 1)], [(size[0] * 4.5, 1.4, 1.8)] * 2, s.of("metal"),
                     0.2)
        s.body.boxes([(x * size[0] * 2.2, 0, z * L) for x in (-1, 1)], [(1.4, size[1] * 3.4, 1.8)] * 2, s.of("metal"),
                     0.2)
    k = size[0] * 2.12, size[1] * 1.65
    s.lofts.append(Loft([(-0.33 * L, k[0], k[1], k[1], 0, 12, 12, 0), (0.37 * L, k[0], k[1], k[1], 0, 12, 12, 0)]))
    _tower(s, 0.41 * L, h * L * 0.95, 0.045 * L, cell)
    for x, y in ((0.55, 0.55), (0.55, -0.55)):
        s.nozzle((x * w * L, y * h * L, -0.49 * L), 0.020 * L, 0.04 * L)
    s.mount((0, h * L * 1.2, -0.42 * L), (0, 1, 0), 0.012 * L)
    s.mount((0, -h * L * 1.2, -0.42 * L), (0, -1, 0), 0.012 * L)
    s.airlock((-w * L * 0.98, 0, 0.42 * L), (-1.0, 0.0, 0.0), 2.4)
    for zz in (-0.4, 0.43):
        s.light((w * L * 1.22, 0, zz * L), (0.1, 1.0, 0.2), both=True)
    s.light((0, h * L * 1.3, -0.38 * L), (1, 1, 1), 1.4)
    s.eye = (0.0, h * L * 0.95 + 0.04 * L, 0.42 * L)


def _constructor(s, cell):
    """A block of engines, a spine hung with drums and crates, and a yard's crew quarters behind the gantry."""
    L, rng = s.long, s.rng
    w, h = 0.085, 0.055
    t = s.loft([(-0.48, w * 0.8, h * 0.8, h * 0.8), (-0.44, w, h, h), (-0.30, w, h, h),
                (-0.24, w * 0.5, h * 0.6, h * 0.6)])
    s.clad(t, cell, stripe=(0.55, 0.62), windows=0.25)
    g = s.loft([(-0.28, w * 0.26, h * 0.4, h * 0.4), (0.06, w * 0.26, h * 0.4, h * 0.4)], n=(6, 6))
    s.clad(g, cell * 0.7, main="dark", second="metal")
    q = s.loft([(0.02, w * 0.7, h * 0.8, h * 0.8), (0.05, w * 1.05, h * 1.15, h), (0.12, w * 1.05, h * 1.15, h),
                (0.16, w * 0.6, h * 0.7, h * 0.7)])
    s.clad(q, cell * 0.8, windows=0.4, stripe=(0.42, 0.5))
    r = 0.030 * L
    for i, z in enumerate(np.linspace(-0.205, -0.02, 5)):  # what it builds with
        for x, y in ((0.052, 0.030), (0.052, -0.030)):
            m = place((x * L, y * L, (z - 0.016) * L), pitch=90)
            drum = Solid().lathe([(0, 0), (r * 0.7, 0), (r, r * 0.25), (r, 0.032 * L - r * 0.25), (r * 0.7, 0.032 * L),
                                  (0, 0.032 * L)], s.of("mark" if (i + (y > 0)) % 3 == 0 else "second", "plating"), 28,
                                 m)
            s.body.both(drum)
        s.body.boxes([(0, y * 0.052 * L, z * L) for y in (-1, 1)],
                     [(0.03 * L * rng.uniform(0.8, 1.3), 0.026 * L, 0.03 * L)] * 2, s.of("main", "plating"), 0.8)
        s.body.boxes([(0, 0, (z + 0.02) * L)], [(0.15 * L, 1.6, 1.6)], s.of("metal"), 0.2)
    s.lofts.append(Loft([(-0.23 * L, 0.082 * L, 0.06 * L, 0.06 * L, 0, 8, 8, 0),
                         (0.0, 0.082 * L, 0.06 * L, 0.06 * L, 0, 8, 8, 0)]))
    _tower(s, 0.085 * L, h * L * 1.1, 0.05 * L, cell)
    for x, y in ((0.35, 0.0), (0.78, 0.35), (0.78, -0.35)):
        s.nozzle((x * w * L, y * h * L, -0.475 * L), 0.017 * L, 0.035 * L)
    for z in (-0.40, -0.34):
        for v in (0.44, 0.06):
            u = (z * L - t.z0) / t.length
            s.mount(tuple(t.at(u, v)), tuple(t.normal(u, v)), 0.011 * L, True)
    s.airlock((-w * L * 1.05, 0, 0.085 * L), (-1.0, 0.0, 0.0), 2.6)
    for z in (-0.42, 0.09):
        s.light((w * L * 1.08, 0, z * L), (0.1, 1.0, 0.2), both=True)
    s.eye = (0.0, h * L * 1.1 + 0.045 * L, 0.10 * L)


def _gantry(s):
    """What a construction ship builds in: four long trusses ahead of her, with cranes that run on them."""
    L, rng = s.long, s.rng
    z0, z1, r = 0.06 * L, 0.56 * L, 0.115 * L
    a, metal, mark = 0.0075 * L, s.of("metal"), s.of("mark")
    n = 15
    zz = np.linspace(z0, z1, n)
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * r, sy * r * 0.8
            for dx, dy in ((-a, -a), (a, -a), (-a, a), (a, a)):  # chords, and what's between them
                s.body.box((1.7, 1.7, z1 - z0), metal, 0.2, (x + dx, y + dy, (z0 + z1) / 2))
            s.body.boxes([(x, y + e * a, z) for z in zz for e in (-1, 1)], [(a * 2, 1.1, 1.1)] * (2 * n), metal, 0.1)
            s.body.boxes([(x + e * a, y, z) for z in zz for e in (-1, 1)], [(1.1, a * 2, 1.1)] * (2 * n), metal, 0.1)
            for i in range(n - 1):
                e = 1 if i % 2 else -1
                for f in (-1, 1):
                    s.body.tube([(x + f * a, y - e * a, zz[i]), (x + f * a, y + e * a, zz[i + 1])], 0.55, metal, 6)
            q = float(rng.uniform(0.35, 0.85)) * (z1 - z0) + z0  # a crane, and its arm reaching in
            s.body.box((a * 3.2, a * 3.2, a * 3.6), mark, 0.6, (x, y, q))
            s.body.box((a * 2.0, a * 1.6, a * 2.0), s.of("main", "plating"), 0.5, (x, y + sy * a * 2.3, q))
            elbow = (x * 0.62, y * 1.12, q + a * 2)
            hand = (x * 0.30, y * 0.42, q + a * 5)
            s.body.tube([(x, y, q), elbow], a * 0.42, mark, 10)
            s.body.ball(a * 0.6, metal, elbow, 8, 12)
            s.body.tube([elbow, hand], a * 0.30, mark, 10)
            s.body.box((a * 0.9, a * 0.9, a * 1.3), metal, 0.3, hand)
            s.light(hand, (1.0, 0.72, 0.3), 0.0, r=a * 0.3)
            s.light((x, y + sy * a * 1.4, z1), (1.0, 0.6, 0.1), 1.2, r=a * 0.35)
            s.body.box((r * 2 * 0.5 - a, a * 1.4, a * 1.4), metal, 0.4, (x * 0.5, y, z0 + a))  # to the ship
            s.body.box((a * 1.4, r * 0.8 - a, a * 1.4), metal, 0.4, (x, y * 0.5, z0 + a))
    for z in (z0 + a, z0 + (z1 - z0) * 0.5, z1 - a):  # frames that hold them apart
        s.body.boxes([(0, e * r * 0.8, z) for e in (-1, 1)], [(2 * r - 2 * a, a * 1.1, a * 1.1)] * 2, metal, 0.4)
        s.body.boxes([(e * r, 0, z) for e in (-1, 1)], [(a * 1.1, 1.6 * r - 2 * a, a * 1.1)] * 2, metal, 0.4)


_made = {}


def _drone(s):
    """The small things ships send out: nobody sits in them."""
    L, k, b, t = s.long, s.kind.split()[0], s.body, s.of
    cell = L * 0.11
    s.macro = 0.0
    fat = {"cargo": 0.13, "combat": 0.10, "freight": 0.10, "construction": 0.13, "salvage": 0.15}[k]
    ends = {"cargo": (-0.34, 0.22), "combat": (-0.40, 0.42), "freight": (-0.46, 0.46), "construction": (-0.40, 0.24),
            "salvage": (-0.40, 0.18)}[k]
    a, z = ends
    f = s.loft([(a, fat * 0.75, fat * 0.7, fat * 0.7), (a + 0.05, fat, fat * 0.95, fat * 0.9),
                (z - 0.12, fat, fat * 0.95, fat * 0.9), (z, fat * 0.55, fat * 0.55, fat * 0.5)])
    s.clad(f, cell, stripe=(0.55, 0.64))
    y = -fat * L
    # its one eye, and a lamp by it
    r = fat * L * 0.42
    eye = (0.0, 0.0, z * L)
    b.lathe([(r * 1.25, -r * 0.5), (r * 1.3, r * 0.1), (r, r * 0.22)], t("dark", "metal"), 28, place(eye, pitch=90))
    b.ball(r, ("lit", s.look["glow"], 1.4), (0.0, 0.0, z * L - r * 0.45), 14, 24)
    s.light((0.0, fat * L * 1.1, (a + 0.10) * L), s.look["glow"], 1.1, r=0.10)
    s.light((fat * L * 0.9, 0.0, z * L * 0.8), (1.0, 0.75, 0.3), 0.0, both=True, r=0.08)
    s.masts([(fat * L * 0.4, fat * L * 0.9, a * L * 0.5)], L * 0.12)

    def arm(p, q, w, thick):
        b.tube([p, q], thick, t("metal"), 12)
        b.tube([q, w], thick * 0.8, t("second", "paint"), 12)
        for c, e in ((p, 1.7), (q, 1.6), (w, 1.4)):
            b.ball(thick * e, t("mark"), c, 10, 16)

    if k == "cargo":
        s.nozzle((fat * L * 1.25, 0.0, a * L * 0.75), L * 0.055)
        for x in (-1, 1):  # what holds the engines on
            b.box((fat * L * 0.7, L * 0.05, L * 0.16), t("second"), L * 0.01, (x * fat * L * 1.05, 0.0, a * L * 0.55))
            # the gripper: three fingers a side
            for h in (-0.05, 0.05):
                arm((x * fat * L * 0.7, y * 0.6 + h * L, z * L * 0.8),
                    (x * L * 0.20, y * 0.5 + h * L, z * L + L * 0.10),
                    (x * L * 0.07, y * 0.5 + h * L, z * L + L * 0.25), L * 0.012)
        b.box((fat * L * 1.5, L * 0.03, L * 0.34), t("dark", "grille"), L * 0.006, (0.0, y * 1.08, -L * 0.06))
        s.gun((fat * L * 0.55, fat * L * 0.95, z * L * 0.5), L * 0.26, L * 0.014)
    elif k == "combat":
        s.nozzle((fat * L * 0.0, 0.0, a * L), L * 0.075, both=False)
        s.wing((fat * L * 0.8, 0.0, -L * 0.12), (L * 0.33, L * 0.05, -L * 0.26), (L * 0.30, L * 0.12), L * 0.022)
        s.wing((fat * L * 0.5, fat * L * 0.6, -L * 0.24), (L * 0.13, L * 0.24, -L * 0.36), (L * 0.16, L * 0.07),
               L * 0.016)
        for x in (-1, 1):
            s.gun((x * fat * L * 1.25, -L * 0.02, L * 0.14), L * 0.46, L * 0.018)
        p = (0.0, y * 1.05, L * 0.06)  # the little turret, under it
        b.lathe([(L * 0.062, -L * 0.012), (L * 0.066, 0.0), (L * 0.05, L * 0.012)], t("dark", "metal"), 28, place(p))
        b.ball(L * 0.045, t("metal"), (0.0, y * 1.05 - L * 0.02, L * 0.06), 16, 24)
        q = np.array([0.0, y * 1.05 - L * 0.03, L * 0.06])
        b.tube([q, q + (0.0, -L * 0.03, L * 0.09)], L * 0.012, t("dark", "metal"), 12)
        b.ball(L * 0.011, ("lit", (1.0, 0.35, 0.25), 2.0), tuple(q + (0.0, -L * 0.031, L * 0.094)), 8, 12)
    elif k == "freight":
        w, h = L * 0.17, L * 0.15
        for i in range(3):  # what it carries, in three boxes under it
            c = (0.0, y - h * 0.62, (i - 1) * L * 0.245)
            b.box((w * 2, h, L * 0.225), t("main" if i % 2 else "second", "paint"), L * 0.008, c)
            b.boxes([(x * w * 0.98, c[1], c[2] + e * L * 0.075) for x in (-1, 1) for e in (-1, 0, 1)],
                    [(L * 0.012, h * 0.92, L * 0.02)] * 6, t("mark"), L * 0.002)
        for x in (-1, 1):
            b.tube([(x * w * 0.8, y * 0.6, -L * 0.40), (x * w * 0.8, y * 0.6, L * 0.40)], L * 0.012, t("metal"), 12)
            for e in (-0.37, -0.12, 0.12, 0.37):
                b.tube([(x * w * 0.8, y * 0.6, e * L), (x * w * 0.8, y - h * 0.2, e * L)], L * 0.009, t("metal"), 8)
        s.nozzle((fat * L * 1.35, fat * L * 0.35, a * L * 0.92), L * 0.045)
        for x in (-1, 1):
            b.box((fat * L * 0.8, L * 0.035, L * 0.12), t("second"), L * 0.008,
                  (x * fat * L * 1.1, fat * L * 0.35, a * L * 0.72))
    elif k == "salvage":  # a saw out ahead, a claw either side of it, and a bin behind
        s.nozzle((fat * L * 1.15, fat * L * 0.2, a * L * 0.74), L * 0.056)
        b.box((fat * L * 2.7, L * 0.05, L * 0.15), t("second"), L * 0.01, (0.0, fat * L * 0.2, a * L * 0.52))
        b.tube([(0.0, y * 0.5, z * L * 0.6), (0.0, y * 0.9, L * 0.40)], L * 0.022, t("mark"), 12)
        m = place((0.0, y * 0.9, L * 0.40), roll=90)
        b.lathe([(0, -L * 0.010), (L * 0.088, -L * 0.006), (L * 0.096, 0.0), (L * 0.088, L * 0.006), (0, L * 0.010)],
                t("metal"), 32, m)
        b.boxes([(L * 0.098 * math.cos(q), 0.0, L * 0.098 * math.sin(q)) for q in np.linspace(0, 6.02, 24)],
                [(L * 0.012, L * 0.008, L * 0.012)] * 24, t("dark", "metal"), 0.0, matrix=m)
        for x in (-1, 1):
            arm((x * fat * L * 0.95, y * 0.3, L * 0.08), (x * L * 0.29, y * 0.3, L * 0.27),
                (x * L * 0.15, y * 0.5, L * 0.42), L * 0.019)
            tip = np.array([x * L * 0.15, y * 0.5, L * 0.42])
            for e in (-1, 1):
                b.tube([tip, tip + (e * L * 0.035, 0.0, L * 0.04), tip + (e * L * 0.010, 0.0, L * 0.085)], L * 0.010,
                       t("metal"), 8)
        b.box((fat * L * 1.7, fat * L * 0.9, L * 0.30), t("main", "plating"), L * 0.008,
              (0.0, y - fat * L * 0.4, -L * 0.17))
        b.box((fat * L * 1.74, fat * L * 0.16, L * 0.31), t("mark"), L * 0.004, (0.0, y - fat * L * 0.5, -L * 0.17))
    else:
        s.nozzle((fat * L * 1.2, fat * L * 0.3, a * L * 0.72), L * 0.05)
        for x in (-1, 1):
            b.box((fat * L * 0.7, L * 0.05, L * 0.16), t("second"), L * 0.01,
                  (x * fat * L * 1.05, fat * L * 0.3, a * L * 0.5))
            arm((x * fat * L * 0.9, y * 0.4, L * 0.10), (x * L * 0.26, y * 0.2 + L * 0.06, L * 0.30),
                (x * L * 0.10, y * 0.9, L * 0.44), L * 0.016)
            tip = np.array([x * L * 0.10, y * 0.9, L * 0.44])
            if x > 0:  # a torch in one hand, a claw in the other
                b.tube([tip, tip + (0.0, 0.0, L * 0.07)], L * 0.010, t("dark", "metal"), 10)
                b.ball(L * 0.010, ("lit", (1.0, 0.8, 0.45), 3.0), tuple(tip + (0.0, 0.0, L * 0.074)), 8, 12)
            else:
                for e in (-1, 1):
                    b.tube([tip, tip + (e * L * 0.025, 0.0, L * 0.03), tip + (e * L * 0.008, 0.0, L * 0.065)],
                           L * 0.007, t("metal"), 8)
        # a reel of plate and a tank, on its back
        b.lathe([(0, -L * 0.07), (L * 0.075, -L * 0.07), (L * 0.075, -L * 0.055), (L * 0.05, -L * 0.055),
                 (L * 0.05, L * 0.055), (L * 0.075, L * 0.055), (L * 0.075, L * 0.07), (0, L * 0.07)], t("mark"), 28,
                place((0.0, fat * L * 1.15, -L * 0.02), roll=90))
        s.pod((0.0, fat * L * 1.05, -L * 0.24), L * 0.2, L * 0.045)
    s.foot = float(min(p[0][:, 1].min() for p in b.parts))


def _suit(s):
    """Somebody out in the dark in a suit, as they float there: knees drawn up a little, arms out, a pack with jets."""
    b, t = s.body, s.of
    cloth, hard, dark = t("main", "paint"), t("second", "paint"), t("dark", "metal")
    s.macro = 0.0
    b.ball(1.0, cloth, (0.0, 0.12, 0.0), 20, 28, (0.25, 0.33, 0.19))  # the body of it
    b.ball(1.0, cloth, (0.0, -0.16, 0.0), 16, 24, (0.21, 0.17, 0.17))
    b.lathe([(0.17, -0.03), (0.19, 0.0), (0.17, 0.03)], dark, 28, place((0.0, 0.42, 0.0)))
    b.ball(0.185, cloth, (0.0, 0.60, 0.0), 20, 28)
    b.ball(1.0, ("glass", (0.10, 0.12, 0.16), 0.02), (0.0, 0.61, 0.045), 18, 28, (0.145, 0.125, 0.155))
    b.lathe([(0.225, -0.025), (0.235, 0.0), (0.225, 0.025)], t("mark"), 28, place((0.0, -0.10, 0.0)))
    b.box((0.20, 0.13, 0.05), hard, 0.015, (0.0, 0.18, 0.185))  # what's on the chest
    for i, c in enumerate(((0.3, 1.0, 0.5), (1.0, 0.75, 0.3), (0.4, 0.8, 1.0))):
        b.box((0.03, 0.03, 0.012), ("lit", c, 1.2), 0.004, (-0.06 + 0.06 * i, 0.20, 0.213))
    b.box((0.42, 0.62, 0.20), hard, 0.05, (0.0, 0.18, -0.25))  # and on the back
    b.box((0.30, 0.10, 0.06), dark, 0.015, (0.0, 0.36, -0.36))
    for x in (-1, 1):
        b.tube([(x * 0.13, -0.08, -0.37), (x * 0.13, 0.30, -0.37)], 0.055, t("metal"), 16)
        for y, z in ((-0.14, -0.30), (0.46, -0.30)):
            b.lathe([(0.018, 0.0), (0.035, 0.045)], dark, 14, place((x * 0.23, y, z), yaw=90 * x, pitch=20))
        limbs = (([(0.24, 0.30, 0.0), (0.44, 0.12, 0.07), (0.50, 0.02, 0.29)], 0.085, 0.07),
                 ([(0.11, -0.22, 0.02), (0.17, -0.60, 0.17), (0.16, -0.98, -0.02)], 0.105, 0.09))
        for (p, q, w), r0, r1 in limbs:
            p, q, w = ((x * a, c, d) for a, c, d in (p, q, w))
            b.tube([p, q], r0, cloth, 18)
            b.tube([q, w], r1, cloth, 18)
            for c, r in ((p, r0 * 1.12), (q, r0 * 1.02), (w, r1)):
                b.ball(r, cloth, c, 12, 18)
            m = tuple((q[i] + w[i]) / 2 for i in range(3))
            b.ball(r1 * 1.12, t("mark"), m, 10, 18)
        b.ball(1.0, dark, (x * 0.50, 0.0, 0.36), 12, 16, (0.06, 0.05, 0.08))  # hands and feet
        b.ball(1.0, dark, (x * 0.16, -1.04, 0.05), 12, 18, (0.075, 0.07, 0.15))
        s.light((x * 0.17, 0.70, 0.09), (1.0, 0.95, 0.8), 0.0, r=0.02)
        s.engines.append(((x * 0.13, -0.14, -0.37), 0.05))
    s.light((0.0, 0.56, -0.36), (1.0, 0.3, 0.2), 1.0, r=0.03)
    s.eye, s.foot = (0.0, 0.62, 0.1), 1.05


def _pod(s):
    """A boarding pod: a cutting collar with claws round it in front, a barrel for the marines, a blister on top for
    whoever flies it, and four engines."""
    L, b, t = s.long, s.body, s.of
    s.macro = 0.0
    f = s.loft([(-0.40, 0.13, 0.13, 0.12), (-0.33, 0.175, 0.17, 0.16), (0.24, 0.175, 0.17, 0.16),
                (0.33, 0.14, 0.14, 0.14)])
    s.clad(f, L * 0.10, stripe=(0.58, 0.68))
    z, r = 0.33 * L, 0.135 * L
    b.lathe([(r * 0.70, -0.02 * L), (r * 1.10, -0.02 * L), (r * 1.16, 0.02 * L), (r * 1.10, 0.085 * L),
             (r * 0.90, 0.10 * L), (r * 0.78, 0.085 * L), (r * 0.74, 0.0)], t("dark", "metal"), 40,
            place((0.0, 0.0, z), pitch=90))
    b.lathe([(r * 0.80, -0.006 * L), (r * 0.86, 0.004 * L), (r * 0.80, 0.012 * L)], ("lit", (1.0, 0.45, 0.12), 1.6), 40,
            place((0.0, 0.0, z + 0.088 * L), pitch=90))  # what it cuts with
    b.lathe([(0.0, 0.0), (r * 0.76, 0.0), (r * 0.76, 0.01 * L), (0.0, 0.01 * L)], t("second", "paint"), 32,
            place((0.0, 0.0, z + 0.02 * L), pitch=90))  # and the door
    for i in range(6):  # claws
        a = math.radians(60 * i + 30)
        c, d = math.cos(a), math.sin(a)
        pts = [(c * r * q, d * r * q, z + e * L) for q, e in ((1.15, -0.03), (1.62, 0.05), (1.30, 0.16))]
        b.tube(pts[:2], 0.017 * L, t("metal"), 12)
        b.tube(pts[1:], 0.012 * L, t("mark"), 12)
        for p, q in zip(pts, (0.026, 0.022, 0.014)):
            b.ball(q * L, t("dark", "metal"), p, 10, 14)
    for x in (-1, 1):  # engines, out on short arms
        for y in (-1, 1):
            b.box((0.10 * L, 0.030 * L, 0.12 * L), t("second"), 0.008 * L, (x * 0.175 * L, y * 0.095 * L, -0.27 * L))
    for y in (-1, 1):
        s.nozzle((0.235 * L, y * 0.10 * L, -0.33 * L), 0.045 * L)
    b.boxes([(x * 0.172 * L, 0.02 * L, (0.14 - 0.11 * i) * L) for x in (-1, 1) for i in range(3)],
            [(0.016 * L, 0.05 * L, 0.05 * L)] * 6, ("lit", (1.0, 0.85, 0.6), 0.5), 0.004 * L)
    s.canopy(0.02 * L, 0.145 * L, 0.20 * L, 0.105 * L, 0.30 * L, 3)
    s.light((0.18 * L, -0.03 * L, 0.27 * L), (0.1, 1.0, 0.2), 0.0, both=True, r=0.05)
    s.light((0.0, 0.18 * L, -0.30 * L), (1.0, 0.35, 0.2), 1.0, r=0.06)
    s.foot = -0.17 * L


GIANT = ("colossus", "chimera", "bearer")
ODD = {"suit": _suit, "boarding pod": _pod}


def make(kind, style="league", seed=0, detail=1.0):
    """A Ship (see the module doc); the same one each time for the same words."""
    if kind not in deepspace.CLASSES and kind not in DRONES and kind not in ODD:
        raise ValueError(f"unknown class {kind!r}: use one of {KINDS + DRONES}")
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}: use one of {list(STYLES)}")
    key = kind, style, seed, round(detail, 2)
    if key not in _made:
        s = Ship(kind, style, seed, detail)
        size = deepspace.spec_of(kind)["size"]
        if kind in DRONES or kind in ODD:
            ODD.get(kind, _drone)(s)
            _made[key] = s
            return s
        if kind == genomeships.CAR:
            from . import genomes
            genomes.paint(s)
            genomes.car(s)
            _made[key] = s
            return s
        if kind.startswith("grey"):
            from . import hollows
            hollows.grey(s)
            _made[key] = s
            return s
        if kind == prometheus.KIND:
            from . import flagship
            flagship.build(s)
            _made[key] = s
            return s
        if kind in GIANT:
            from . import giants
            (giants.bearer if kind == "bearer" else giants.walker)(s)
            _made[key] = s
            return s
        if kind in workships.ALL:
            from . import working
            working.build(s)
            if style == "patched" and size != "S" and kind != workships.POCKET:
                s.lash()
            _made[key] = s
            return s
        if "~" in kind:  # (somebody's own)
            from .drawn import draw
            draw(s, _tower, _trench, _ramp)
            if style == "patched":
                s.lash()
            _made[key] = s
            return s
        ours = genomeships.is_one(kind)
        if ours:
            from . import genomes
            genomes.paint(s)
            if genomeships.suit(kind):
                genomes.suit(s)
                _made[key] = s
                return s
            s.kind = deepspace.base(kind)
        elif "!" in kind:  # (there's only one)
            from . import strange
            strange.paint(s)
            if kind == prototypes.COLONY:
                strange.colony(s, _tower)
                _made[key] = s
                return s
            s.kind = deepspace.base(kind)  # (its class, as far as it goes)
        FORMS.get(style, _small if size == "S" else _medium if size == "M" else _large)(s)
        if s.kind == "constructor":
            _gantry(s)
        if style == "patched":
            s.lash()
        if "!" in kind:
            s.kind = kind
            (genomes if ours else strange).dress(s)
        _made[key] = s
    return _made[key]
