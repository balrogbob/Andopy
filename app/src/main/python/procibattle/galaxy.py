"""Star systems and galaxies: where the planets, moons, asteroid belts, stations
and warp gates are, and how systems link up. Needs numpy.

    from procibattle import galaxy
    g = galaxy.generate("spiral", seed=4, count=120)
    g.systems[0]["name"], g.lanes[:3]         # every system; lanes are (a, b) index pairs
    g.route(0, 57)                            # the systems a ship jumps through
    s = g.system(0)                           # a StarSystem, its gates leading along the lanes
    s.bodies                                  # planets, moons, belts, stations, gates (dicts)
    s.layout()                                # the same bodies placed for a game scene
    s.sky()                                   # a space.SpaceSky from there (the sun, the band)
    img = g.map_image(768)                    # the galaxy from above, lanes and territories

A system on its own: galaxy.system(seed). Bodies carry the asset to build them
with (asset, variant, seed): "space/planet", "space/station", "space/warp_gate",
"space/asteroid_field". Orbits are in AU and days; layout() compresses them into
scene units so a whole system fits a game level.
"""

import heapq
import math

import numpy as np

from . import space as S
from .names import STYLES as NAME_STYLES, Names
from .noise import rng_for

STATION_KINDS = ["ring", "spindle", "outpost", "shipyard", "trade_hub", "mining", "research", "derelict"]
GATE_KINDS = ["ring", "triad", "arch", "hex", "derelict"]
SHAPES = ["spiral", "barred", "elliptical", "ring", "irregular", "cluster"]
NUMERALS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
FACTION_COLOURS = [(230, 80, 70), (70, 150, 240), (90, 200, 110), (240, 190, 60), (190, 100, 230),
                   (60, 210, 210), (240, 130, 40), (220, 220, 220)]


def _pick(rng, weights):
    keys = list(weights)
    p = np.array([weights[k] for k in keys], dtype=float)
    return keys[int(rng.choice(len(keys), p=p / p.sum()))]


def star_kind(rng, arm=False):
    w = {k: v[3] for k, v in S.STAR_CLASSES.items()}
    if arm:  # young stars crowd the arms
        w["blue_giant"] *= 3
        w["blue_white"] *= 2
    return _pick(rng, w)


def _planet_kind(rng, temp, a, frost):
    if a > frost * 1.1 and rng.random() < 0.75:
        return "gas_giant" if a < frost * 4 or rng.random() < 0.35 else "ice_giant"
    if temp > 800:
        return "lava"
    if temp > 500:
        return _pick(rng, {"barren": 3, "lava": 2, "desert": 1, "toxic": 1})
    if temp > 330:
        return _pick(rng, {"desert": 3, "toxic": 2, "barren": 2, "arid": 1, "jungle": 0.5})
    if temp > 255:
        return _pick(rng, {"terran": 3, "ocean": 2, "jungle": 1.5, "desert": 1, "tundra": 1, "city": 0.4})
    if temp > 200:
        return _pick(rng, {"tundra": 2, "arid": 2, "ice": 1, "barren": 1})
    return _pick(rng, {"ice": 3, "barren": 2, "crystal": 0.6})


def _period(a, mass):
    return 365.25 * math.sqrt(a ** 3 / max(mass, 0.05))


class StarSystem:
    """A star and what orbits it; see system()."""

    def __init__(self, seed=0, star=None, name=None, gates=None, owner=None, name_style=None):
        rng = rng_for("system", seed)
        self.seed = seed
        kind = star or star_kind(rng)
        style = name_style or list(NAME_STYLES)[int(rng.integers(len(NAME_STYLES)))]
        self.names = Names(int(rng.integers(1 << 30)), style)
        self.name = name or self.names.word().capitalize()
        self.star = S.star(kind, seed, self.name)
        self.owner = owner
        L = self.star.luminosity
        mass = L ** 0.25 if kind not in ("white_dwarf", "neutron", "red_giant") else {"white_dwarf": 0.6,
                                                                                       "neutron": 1.4,
                                                                                       "red_giant": 1.2}[kind]
        self.mass = mass
        frost = self.star.frost_line()
        hz = self.star.habitable_zone()
        n = {"red_dwarf": (1, 5), "white_dwarf": (0, 3), "neutron": (0, 3), "red_giant": (1, 4),
             "blue_giant": (2, 6)}.get(kind, (3, 9))
        count = int(rng.integers(n[0], n[1] + 1))
        a = max(0.03, rng.uniform(0.25, 0.5) * math.sqrt(L))
        if kind == "red_giant":
            a = max(a, self.star.radius * 0.0047 * 3)
        self.bodies = []
        self.hz, self.frost = hz, frost
        planets = []
        for i in range(count):
            temp = 278.0 * L ** 0.25 / math.sqrt(a)
            pk = _planet_kind(rng, temp, a, frost)
            if kind in ("white_dwarf", "neutron") and pk in ("terran", "ocean", "jungle", "city", "tundra"):
                pk = "barren"
            planets.append((a, pk, temp))
            a *= rng.uniform(1.45, 1.95)
        # a belt between the rocky worlds and the giants, and one of ice beyond
        belts = []
        firstgiant = next((k for k, (_, pk, _) in enumerate(planets) if pk.endswith("giant")), None)
        if firstgiant and rng.random() < 0.7:
            belts.append((math.sqrt(planets[firstgiant - 1][0] * planets[firstgiant][0]), "belt"))
        elif planets and firstgiant is None and rng.random() < 0.4:
            belts.append((planets[-1][0] * 1.5, "belt"))
        if planets and rng.random() < 0.4:
            belts.append((planets[-1][0] * 1.7, "ice_field"))
        orbits = sorted([(p[0], "planet", p) for p in planets] + [(b[0], "belt", b) for b in belts],
                        key=lambda t: t[0])
        k_planet = 0
        for a, what, item in orbits:
            phase = float(rng.uniform(0, 360))
            incl = float(rng.normal(0, 1.5))
            if what == "belt":
                self._add(kind="belt", name=f"{self.name} {'Belt' if item[1] == 'belt' else 'Drift'}",
                          asset="space/asteroid_field", variant=item[1], seed=int(rng.integers(1 << 30)), orbit=a,
                          width=a * 0.18, period=_period(a, mass), phase=phase, incl=incl)
                if rng.random() < 0.6:
                    self._station(rng, "mining", parent=len(self.bodies) - 1, orbit=a, phase=phase + 20)
                continue
            _, pk, temp = item
            numeral = NUMERALS[k_planet] if k_planet < len(NUMERALS) else str(k_planet + 1)
            k_planet += 1
            p = S.planet(pk, int(rng.integers(1 << 30)))
            habitable = hz[0] <= a <= hz[1]
            pname = (self.names.word().capitalize() if p.inhabited else f"{self.name} {numeral}")
            pid = self._add(kind="planet", name=pname, asset="space/planet", variant=pk, seed=p.seed, orbit=a,
                            period=_period(a, mass), phase=phase, incl=incl, radius_km=round(p.radius_km),
                            temp_k=round(temp), habitable=habitable, inhabited=p.inhabited,
                            rings=p.rings is not None, tilt=round(p.tilt, 1), theme=p.theme,
                            era=p.era)
            nm = {"gas_giant": (1, 6), "ice_giant": (1, 4)}.get(pk, (0, 2) if p.radius_km > 3000 else (0, 1))
            for j in range(int(rng.integers(nm[0], nm[1] + 1))):
                mk = _pick(rng, {"barren": 4, "ice": 2 if temp < 260 else 0.3, "lava": 0.6, "toxic": 0.4,
                                 "crystal": 0.3, "arid": 0.5})
                m = S.planet(mk, int(rng.integers(1 << 30)),
                             radius_km=float(rng.uniform(300, min(3000, p.radius_km * 0.4))),
                             rings=False, inhabited=False)
                self._add(kind="moon", name=f"{pname} {'abcdefghij'[j]}", asset="space/planet", variant=mk,
                          seed=m.seed, parent=pid, orbit_r=float(rng.uniform(3, 8) * (1.6 ** j)),
                          period=float(rng.uniform(1, 30) * (1.5 ** j)), phase=float(rng.uniform(0, 360)),
                          incl=float(rng.normal(0, 3)), radius_km=round(m.radius_km), rings=False)
            if p.inhabited:
                self._station(rng, _pick(rng, {"ring": 3, "trade_hub": 2, "shipyard": 1.5, "spindle": 2}), parent=pid)
                if rng.random() < 0.35:
                    self._station(rng, _pick(rng, {"spindle": 1, "research": 1, "outpost": 1}), parent=pid)
            elif rng.random() < 0.12:
                self._station(rng, _pick(rng, {"outpost": 2, "research": 1}), parent=pid)
        if rng.random() < 0.15:
            far = max((b.get("orbit", 0) for b in self.bodies), default=1.0)
            self._station(rng, "derelict", orbit=far * rng.uniform(0.5, 1.1), phase=float(rng.uniform(0, 360)))
        # warp gates at the edge, each facing the way to where it leads
        edge = max((b.get("orbit", 0) for b in self.bodies), default=1.0) * 1.35 + 0.5
        if gates is None:
            gates = [{"to": None, "name": None, "bearing": float(rng.uniform(0, 360))}
                     for _ in range(int(rng.integers(1, 3)))]
        self.gate_ids = []
        for g in gates:
            gk = "derelict" if g.get("derelict") else _pick(rng, {"ring": 3, "triad": 2, "arch": 2, "hex": 2})
            self.gate_ids.append(self._add(
                kind="gate", name=f"{g.get('name') or 'Deep'} Gate", asset="space/warp_gate", variant=gk,
                seed=int(rng.integers(1 << 30)), orbit=edge, phase=float(g["bearing"]), incl=0.0,
                period=None, to=g.get("to"), to_name=g.get("name")))

    def _add(self, **body):
        body["id"] = len(self.bodies)
        body.setdefault("parent", None)
        self.bodies.append(body)
        return body["id"]

    def _station(self, rng, kind, parent=None, orbit=None, phase=None):
        p = self.bodies[parent] if parent is not None else None
        name = f"{self.names.word().capitalize()} {_pick(rng, {'Station': 3, 'Port': 2, 'Dock': 1, 'Hold': 1})}"
        if kind == "derelict":
            name = f"Wreck of {self.names.word().capitalize()}"
        if p is not None and p["kind"] == "planet":
            return self._add(kind="station", name=name, asset="space/station", variant=kind,
                             seed=int(rng.integers(1 << 30)), parent=parent, orbit_r=float(rng.uniform(2.0, 3.5)),
                             period=float(rng.uniform(0.2, 1.5)), phase=float(rng.uniform(0, 360)), incl=0.0)
        return self._add(kind="station", name=name, asset="space/station", variant=kind,
                         seed=int(rng.integers(1 << 30)), orbit=float(orbit if orbit else p["orbit"]),
                         period=_period(orbit if orbit else p["orbit"], self.mass),
                         phase=float(phase if phase is not None else rng.uniform(0, 360)), incl=0.0,
                         near=parent)

    # ---- queries

    @property
    def planets(self):
        return [b for b in self.bodies if b["kind"] == "planet"]

    def planet(self, body):
        """The space.Planet of a planet or moon (a body dict or id)."""
        b = self.bodies[body] if isinstance(body, int) else body
        return S.planet(b["variant"], b["seed"], radius_km=b.get("radius_km"), rings=b.get("rings"),
                        inhabited=b.get("inhabited", False), name=b["name"], theme=b.get("theme"),
                        era=b.get("era"))

    def positions(self, days=0.0):
        """{id: (x, y, z)} in AU at a time (days); moons and stations near planets sit
        out by `orbit_r` of their planet's... radius, which is tiny at this scale."""
        out = {}
        for b in self.bodies:
            out[b["id"]] = self._pos(b, days, out, au=True)
        return out

    def _pos(self, b, days, done, au, scale=None):
        ang = math.radians(b["phase"] + (360.0 * days / b["period"] if b.get("period") else 0.0))
        inc = math.radians(b.get("incl", 0.0))
        if b.get("orbit_r") is not None and b["parent"] is not None:
            if au:
                r = b["orbit_r"] * self.bodies[b["parent"]]["radius_km"] / 1.496e8
            else:  # squeezed: the outer moons come in closer
                r = scale[b["parent"]] * (1.5 + 1.2 * math.sqrt(b["orbit_r"]))
            px, py, pz = done[b["parent"]]
        else:
            r = b["orbit"] if au else scale["orbit"](b["orbit"])
            px = py = pz = 0.0
        return (px + r * math.cos(ang), py + r * math.sin(ang) * math.sin(inc), pz + r * math.sin(ang) * math.cos(inc))

    def layout(self, scale=1.0, days=0.0):
        """Every body placed for a game scene: a list of dicts (id, kind, name, asset,
        variant, seed, pos, size, parent): sizes and distances are squeezed (orbits by
        the square root, worlds by the log of their size) so the system fits a level of
        about 1000 x scale units; the star is entry 0 (asset "space/star")."""
        orbits = [b["orbit"] for b in self.bodies if b.get("orbit")]
        top = max(orbits) if orbits else 1.0
        sun = scale * (26.0 + 10.0 * math.log10(1.0 + self.star.radius))

        def orbit(a):
            return sun * 2.2 + scale * 460.0 * math.sqrt(a / top)
        sizes = {}
        for b in self.bodies:
            if b["kind"] in ("planet", "moon"):
                sizes[b["id"]] = scale * (3.0 + 9.0 * math.log10(1.0 + b["radius_km"] / 1000.0))
        out = [{"id": "star", "kind": "star", "name": self.name, "asset": "space/star", "variant": self.star.kind,
                "seed": self.seed, "pos": (0.0, 0.0, 0.0), "size": sun, "parent": None}]
        done = {}
        for b in self.bodies:
            sc = {"orbit": orbit, **{k: v * 1.0 for k, v in sizes.items()}}
            p = self._pos(b, days, done, au=False, scale=sc)
            done[b["id"]] = p
            base = {"station": 4.0, "gate": 6.0, "belt": b.get("width", 0.2)}.get(b["kind"], 1.0)
            size = sizes.get(b["id"], base * scale)
            if b["kind"] == "belt":
                size = orbit(b["orbit"] + b["width"] / 2) - orbit(b["orbit"] - b["width"] / 2)
                p = (0.0, 0.0, 0.0)
                size = {"radius": orbit(b["orbit"]), "width": max(size, scale * 12.0)}
            out.append({"id": b["id"], "kind": b["kind"], "name": b["name"], "asset": b["asset"],
                        "variant": b["variant"], "seed": b["seed"], "pos": tuple(round(v, 3) for v in p),
                        "size": size, "parent": b.get("parent"), "to": b.get("to")})
        # the gates stand clear outside everything else
        reach = max([math.hypot(o["pos"][0], o["pos"][2]) + (o["size"] if isinstance(o["size"], float) else 0)
                     for o in out if o["kind"] not in ("gate", "belt")] +
                    [o["size"]["radius"] + o["size"]["width"] / 2 for o in out if o["kind"] == "belt"])
        for o in out:
            r = math.hypot(o["pos"][0], o["pos"][2])
            if o["kind"] == "gate" and r < reach + 30 * scale:
                k = (reach + 30 * scale) / max(r, 1e-6)
                o["pos"] = (round(o["pos"][0] * k, 3), o["pos"][1], round(o["pos"][2] * k, 3))
        return out

    def sky(self, preset=None, at=None, days=0.0, plane=None, core=None, bright=()):
        """The space.SpaceSky seen from body `at` (an id; None: from the edge of the
        system): the sun where the star is, its size by the distance."""
        rng = rng_for("system-sky", self.seed)
        preset = preset or _pick(rng, {"deep": 3, "nebula": 2, "dust": 1})
        if at is None:
            where = np.array([0.0, 0.3, 1.0]) * max((b.get("orbit", 1) for b in self.bodies), default=1.0)
        else:
            where = np.array(self.positions(days)[at])
        dist = max(float(np.linalg.norm(where)), 0.05)
        size = math.degrees(math.atan(self.star.radius * 0.00465 / dist)) * 1.0
        return S.sky(preset, self.seed, plane=plane, core=core,
                     sun=(-where / dist, self.star.kelvin, max(size, 0.08)), bright=bright)

    def to_dict(self):
        return {"name": self.name, "seed": self.seed, "owner": self.owner,
                "star": {"kind": self.star.kind, "kelvin": self.star.kelvin, "radius": self.star.radius,
                         "luminosity": self.star.luminosity, "colour": list(self.star.colour)},
                "habitable_zone": [round(v, 3) for v in self.hz], "frost_line": round(self.frost, 3),
                "bodies": [dict(b) for b in self.bodies]}

    def map_image(self, size=512, days=0.0):
        """The system from above: orbits, the star, worlds, belts, stations (squares)
        and gates (diamonds), RGB uint8."""
        img = np.zeros((size, size, 3))
        lay = self.layout(1.0, days)
        reach = max([np.hypot(b["pos"][0], b["pos"][2]) for b in lay] +
                    [b["size"]["radius"] + b["size"]["width"] for b in lay if b["kind"] == "belt"]) * 1.08
        k = size / 2 / reach
        yy, xx = np.mgrid[0:size, 0:size]
        X, Z = (xx + 0.5 - size / 2) / k, (yy + 0.5 - size / 2) / k
        R = np.hypot(X, Z)
        for b in lay:
            if b["kind"] in ("planet", "station", "gate") and b["parent"] is None:
                r = math.hypot(b["pos"][0], b["pos"][2])
                img += np.array([40.0, 48.0, 64.0]) * np.exp(-((R - r) * k / 0.7) ** 2)[..., None]
        for b in lay:
            if b["kind"] == "belt":
                rb, w = b["size"]["radius"], b["size"]["width"]
                rng = rng_for("belt-map", b["seed"])
                ang, rad = rng.uniform(0, 2 * math.pi, 900), rb + rng.normal(0, w / 3, 900)
                _dots(img, rad * np.cos(ang) * k + size / 2, rad * np.sin(ang) * k + size / 2, (150, 130, 110), 0.7)
        c = np.array(self.star.colour, dtype=float)
        img += c * np.exp(-(R * k / (lay[0]["size"] * k * 0.6 + 3)) ** 2)[..., None] * 1.2
        for b in lay:
            x, z = b["pos"][0] * k + size / 2, b["pos"][2] * k + size / 2
            d2 = (xx + 0.5 - x) ** 2 + (yy + 0.5 - z) ** 2
            if b["kind"] in ("planet", "moon"):
                col = np.array(_world_colour(b["variant"]), dtype=float)
                rr = max(2.0 if b["kind"] == "moon" else 3.5, b["size"] * k * 2.0)
                img = np.where((d2 < rr * rr)[..., None], col, img)
            elif b["kind"] == "station":
                m = (np.abs(xx + 0.5 - x) < 2.5) & (np.abs(yy + 0.5 - z) < 2.5)
                img = np.where(m[..., None], np.array([230.0, 230.0, 240.0]), img)
            elif b["kind"] == "gate":
                m = (np.abs(xx + 0.5 - x) + np.abs(yy + 0.5 - z)) < 5.0
                img = np.where(m[..., None], np.array([60.0, 230.0, 255.0]), img)
        return np.clip(img, 0, 255).astype(np.uint8)


def _world_colour(kind):
    k = S.PLANET_KINDS[kind]
    if k.get("gas"):
        return S.BIOME_COLOURS[k["palette"][1]]
    return {"terran": (70, 120, 170), "ocean": (40, 90, 170), "jungle": (50, 130, 70), "desert": (210, 170, 110),
            "arid": (180, 96, 60), "ice": (225, 232, 240), "tundra": (160, 170, 170), "lava": (220, 90, 30),
            "toxic": (190, 200, 70), "barren": (150, 146, 140), "crystal": (160, 120, 220),
            "city": (150, 150, 160)}[kind]


def _dots(img, x, y, colour, strength=1.0):
    h, w = img.shape[:2]
    xi, yi = np.round(x).astype(int), np.round(y).astype(int)
    ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
    np.add.at(img, (yi[ok], xi[ok]), np.array(colour, dtype=float) * strength)


def system(seed=0, star=None, name=None, gates=None):
    """A StarSystem. star: a space.STAR_CLASSES class (default: by chance); gates: a
    list of {"to", "name", "bearing" (degrees round the system)} (default: one or
    two leading nowhere in particular)."""
    return StarSystem(seed, star, name, gates)


# --------------------------------------------------------------------------- galaxies


class Galaxy:
    """Star systems scattered in a galaxy's shape, linked by warp lanes, some of them
    held by factions; see generate()."""

    def __init__(self, shape="spiral", seed=0, count=120, radius=100.0, factions=None):
        if shape not in SHAPES:
            raise ValueError(f"unknown galaxy shape {shape!r}: use one of {SHAPES}")
        rng = rng_for("galaxy", shape, seed)
        self.shape, self.seed, self.radius = shape, seed, float(radius)
        self.arms = int(rng.integers(2, 5)) if shape == "spiral" else 2
        self.wind = float(rng.uniform(2.5, 4.5))
        self.names = Names(int(rng.integers(1 << 30)), list(NAME_STYLES)[int(rng.integers(len(NAME_STYLES)))])
        spacing = radius * 1.1 / math.sqrt(count)
        pts, arm_of = [], []
        tries = 0
        while len(pts) < count and tries < count * 400:
            tries += 1
            p, arm = self._sample(rng)
            if pts and np.min(np.sum((np.array(pts) - p) ** 2, axis=1)) < spacing ** 2:
                continue
            pts.append(p)
            arm_of.append(arm)
        self.pos = np.array(pts)
        used = set()
        self.systems = []
        for i, p in enumerate(self.pos):
            name = self.names.word().capitalize()
            while name in used:
                name = self.names.word().capitalize()
            used.add(name)
            kind = star_kind(rng, arm_of[i])
            self.systems.append({"id": i, "name": name, "pos": tuple(round(float(v), 3) for v in p), "star": kind,
                                 "seed": int(rng.integers(1 << 30)), "owner": None})
        self.lanes = self._lanes(spacing)
        self.adj = {i: [] for i in range(len(self.systems))}
        for a, b in self.lanes:
            d = float(np.linalg.norm(self.pos[a] - self.pos[b]))
            self.adj[a].append((b, d))
            self.adj[b].append((a, d))
        self.factions = []
        self._territories(rng, factions)
        self._cache = {}

    def _sample(self, rng):
        R, shape = self.radius, self.shape
        thick = R * 0.03
        if shape == "spiral" or shape == "barred":
            if rng.random() < 0.18:  # the bulge
                v = rng.normal(0, R * 0.12, 3)
                v[1] *= 0.6
                return v, False
            if shape == "barred" and rng.random() < 0.25:
                return np.array([rng.uniform(-0.38, 0.38) * R, rng.normal(0, thick), rng.normal(0, R * 0.05)]), False
            arm = int(rng.integers(self.arms))
            t = rng.random() ** 0.8
            start = 0.38 if shape == "barred" else 0.08
            r = (start + (1 - start) * t) * R
            ang = arm * 2 * math.pi / self.arms + t * self.wind + rng.normal(0, 0.22)
            return np.array([r * math.cos(ang), rng.normal(0, thick), r * math.sin(ang)]), True
        if shape == "elliptical":
            return rng.normal(0, 1, 3) * np.array([R * 0.45, R * 0.12, R * 0.3]), False
        if shape == "ring":
            if rng.random() < 0.12:
                return rng.normal(0, R * 0.1, 3) * np.array([1, 0.4, 1]), False
            r, ang = rng.normal(R * 0.75, R * 0.07), rng.uniform(0, 2 * math.pi)
            return np.array([r * math.cos(ang), rng.normal(0, thick), r * math.sin(ang)]), True
        if shape == "irregular":
            if not hasattr(self, "_clumps"):
                n = int(rng.integers(4, 7))
                self._clumps = [(rng.normal(0, R * 0.4, 3) * np.array([1, 0.15, 1]), rng.uniform(0.12, 0.25) * R)
                                for _ in range(n)]
            c, s = self._clumps[int(rng.integers(len(self._clumps)))]
            return c + rng.normal(0, s, 3) * np.array([1, 0.3, 1]), True
        return rng.normal(0, R * 0.35, 3), False  # cluster

    def _lanes(self, spacing):
        P, n = self.pos, len(self.pos)
        D = np.sqrt(((P[:, None, :] - P[None, :, :]) ** 2).sum(-1))
        np.fill_diagonal(D, np.inf)
        cand = set()
        for i in range(n):
            for j in np.argsort(D[i])[:5]:
                cand.add((min(i, int(j)), max(i, int(j))))
        lanes = []
        for a, b in sorted(cand):
            dab = D[a, b] ** 2
            # a relative neighbourhood graph: no other system nearer to both ends than they are to each other
            mid_ok = not np.any((np.maximum(D[a], D[b]) ** 2 < dab * 0.98) & (np.arange(n) != a) & (np.arange(n) != b))
            if mid_ok and D[a, b] < spacing * 3.2:
                lanes.append((a, b))
        # join any pieces with their shortest links
        parent = list(range(n))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for a, b in lanes:
            parent[find(a)] = find(b)
        order = np.dstack(np.unravel_index(np.argsort(D, axis=None), D.shape))[0]
        for a, b in order:
            if not np.isfinite(D[a, b]):
                break
            if find(a) != find(b):
                parent[find(a)] = find(b)
                lanes.append((int(min(a, b)), int(max(a, b))))
        return sorted(set(lanes))

    def _territories(self, rng, count):
        n = len(self.systems)
        count = max(0, min(8, n // 30 + 2 if count is None else count))
        if not count:
            return
        caps = [int(rng.integers(n))]
        while len(caps) < count:
            d = np.min(np.stack([np.linalg.norm(self.pos - self.pos[c], axis=1) for c in caps]), axis=0)
            caps.append(int(np.argmax(d * rng.uniform(0.8, 1.0, n))))
        reach = self.radius * rng.uniform(0.35, 0.55)
        best = {c: (0.0, k) for k, c in enumerate(caps)}
        heap = [(0.0, c, k) for k, c in enumerate(caps)]
        while heap:
            d, i, k = heapq.heappop(heap)
            if best.get(i, (np.inf,))[0] < d:
                continue
            for j, w in self.adj[i]:
                nd = d + w
                if nd < reach and nd < best.get(j, (np.inf,))[0]:
                    best[j] = (nd, k)
                    heapq.heappush(heap, (nd, j, k))
        from .fleet import GALAXY_RACES
        races = rng_for("galaxy-race", self.seed)  # its own stream: names and borders stay as they were
        themes = [t for t, w in GALAXY_RACES.items() for _ in range(w)]
        for k, c in enumerate(caps):
            race = {"theme": themes[int(races.integers(len(themes)))], "world": int(races.integers(100)),
                    "era": "space" if races.random() < 0.7 else "scifi"}
            self.factions.append({"id": k, "name": self.names.faction(), "capital": c,
                                  "colour": FACTION_COLOURS[k % len(FACTION_COLOURS)], "race": race})
        for i, (_, k) in best.items():
            self.systems[i]["owner"] = k

    # ---- queries

    def neighbours(self, i):
        return [j for j, _ in self.adj[i]]

    def route(self, a, b):
        """The shortest chain of systems (ids) from a to b along the lanes."""
        dist, prev = {a: 0.0}, {}
        heap = [(0.0, a)]
        while heap:
            d, i = heapq.heappop(heap)
            if i == b:
                break
            if d > dist.get(i, np.inf):
                continue
            for j, w in self.adj[i]:
                if d + w < dist.get(j, np.inf):
                    dist[j], prev[j] = d + w, i
                    heapq.heappush(heap, (d + w, j))
        if b not in dist:
            return []
        out = [b]
        while out[-1] != a:
            out.append(prev[out[-1]])
        return out[::-1]

    def system(self, i):
        """The StarSystem of system i: its gates lead along its lanes, each placed round
        the system on the bearing of the system it leads to."""
        if i not in self._cache:
            s = self.systems[i]
            gates = []
            for j in self.neighbours(i):
                d = self.pos[j] - self.pos[i]
                gates.append({"to": j, "name": self.systems[j]["name"],
                              "bearing": math.degrees(math.atan2(d[0], d[2])) % 360})
            owner = self.factions[s["owner"]]["name"] if s["owner"] is not None else None
            self._cache[i] = StarSystem(s["seed"], s["star"], s["name"], gates, owner)
            if len(self._cache) > 32:
                self._cache.pop(next(iter(self._cache)))
        return self._cache[i]

    def sky(self, i, preset=None, at=None):
        """The sky from system i: the band of this galaxy across it (its disc is the
        x-z plane), bulging towards the core, its nearest neighbours as bright stars."""
        p = self.pos[i]
        r = float(np.linalg.norm(p[[0, 2]]))
        if preset is None:
            preset = ("cluster" if self.shape == "cluster" else "core" if r < self.radius * 0.2 else
                      "void" if r > self.radius * 1.05 else ("nebula" if self.systems[i]["seed"] % 3 == 0 else "deep"))
        core = -p if np.linalg.norm(p) > 1e-6 else np.array([1.0, 0.0, 0.0])
        bright = []
        d = np.linalg.norm(self.pos - p, axis=1)
        for j in np.argsort(d)[1:13]:
            kind = self.systems[int(j)]["star"]
            col = tuple(float(c) for c in S.blackbody(S.STAR_CLASSES[kind][0]))
            bright.append((self.pos[int(j)] - p, col, float(min(1.0, (self.radius * 0.08 / d[j]) ** 2))))
        return self.system(i).sky(preset, at=at, plane=(0.0, 1.0, 0.0), core=core, bright=bright)

    def to_dict(self):
        return {"shape": self.shape, "seed": self.seed, "radius": self.radius, "systems": self.systems,
                "lanes": [list(x) for x in self.lanes],
                "factions": [dict(f, colour=list(f["colour"])) for f in self.factions]}

    def map_image(self, size=768, lanes=True, territories=True):
        """The galaxy from above (looking down -y): its glow, dust, lanes (faint lines),
        territories (tinted) and stars, RGB uint8."""
        from .noise import blur
        rng = rng_for("galaxy-map", self.seed)
        k = size / (self.radius * 2.4)
        img = np.zeros((size, size, 3))
        dust = np.array([self._sample(rng)[0] for _ in range(14000)])
        _dots(img, dust[:, 0] * k + size / 2, dust[:, 2] * k + size / 2, (60, 56, 72), 0.5)
        img = blur(img, 3)
        img = blur(img, 2) + img * 0.5
        core = np.exp(-((np.mgrid[0:size, 0:size] - size / 2) ** 2).sum(0) / (self.radius * k * 0.18) ** 2)
        img += np.array([120.0, 100.0, 80.0]) * core[..., None] * (0.3 if self.shape in ("ring", "irregular") else 1.0)
        if territories and self.factions:
            tint = np.zeros_like(img)
            for s in self.systems:
                if s["owner"] is not None:
                    col = self.factions[s["owner"]]["colour"]
                    _dots(tint, [s["pos"][0] * k + size / 2], [s["pos"][2] * k + size / 2], col, 1.0)
            for _ in range(3):
                tint = blur(tint, int(max(2, self.radius * k * 0.03)))
            img += tint * 30.0
        if lanes:
            for a, b in self.lanes:
                pa, pb = self.pos[a], self.pos[b]
                t = np.linspace(0, 1, int(np.linalg.norm(pa - pb) * k * 2) + 2)
                _dots(img, (pa[0] + (pb[0] - pa[0]) * t) * k + size / 2, (pa[2] + (pb[2] - pa[2]) * t) * k + size / 2,
                      (70, 140, 170), 0.6)
        for s in self.systems:
            col = S.blackbody(S.STAR_CLASSES[s["star"]][0])
            x, z = s["pos"][0] * k + size / 2, s["pos"][2] * k + size / 2
            for dx, dz, w in ((0, 0, 1.0), (1, 0, 0.35), (-1, 0, 0.35), (0, 1, 0.35), (0, -1, 0.35)):
                _dots(img, [x + dx], [z + dz], col, w)
        for f in self.factions:
            s = self.systems[f["capital"]]
            x, z = int(s["pos"][0] * k + size / 2), int(s["pos"][2] * k + size / 2)
            for a in np.linspace(0, 2 * math.pi, 40):
                _dots(img, [x + 5 * math.cos(a)], [z + 5 * math.sin(a)], f["colour"], 1.0)
        return np.clip(img, 0, 255).astype(np.uint8)


def generate(shape="spiral", seed=0, count=120, radius=100.0, factions=None):
    """A Galaxy of `count` systems in a SHAPES shape (spiral, barred, elliptical, ring,
    irregular, cluster), `radius` light years across its disc, linked by warp lanes
    (every system can reach every other); factions: how many hold territory (default
    by size, 0 for none)."""
    return Galaxy(shape, seed, count, radius, factions)
