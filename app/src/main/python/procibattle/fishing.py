"""Fishing: waters made from a seed, fish that live in them and make up their own minds, a line that can go slack
or snap, contests, and a journal of what's been caught. Nothing is drawn here.

    from procibattle import fishing
    water = fishing.Water("lake", seed=3)
    trip = fishing.Outing(water, rod="willow", lure="worm", hour=6.5)
    trip.cast(power=0.7, aim=0.1)                              # aim: radians from straight out, more is to the left
    while trip.state != "caught":
        trip.step(1 / 30, reel=0.0, lean=0.0)                  # or trip.step(1 / 30, **angler.play())
        for e in trip.pop_events():                            # ("nibble", fish), ("bite", fish), ("snap", fish)...
            if e[0] == "bite":
                trip.strike()
    trip.catch.weight, trip.catch.length                       # and trip.done() to fish on

Metres and kilograms, y up, the water's surface at y = 0. The bank you stand on is at -z and the water runs out up
+z; a heading is in radians, 0 up +z and more turns toward +x (the left, looking out). Fish have a `y` below 0.

A fish roams between places that suit it (weeds, deep holes, the current, the bottom). Something it likes the look of,
at an hour it feeds, moving the way it likes and at its own depth, brings it over; then it nibbles, and bites. Strike
during a nibble and it's gone; strike once it bites and it's on. A hooked fish runs and rests: reel in while it rests,
let it take line when it pulls, and lean the rod against the way it's going to turn it and tire it.

Career keeps what's been caught, the money and good name it brings, the tackle, the waters opened and what people have
asked for. Angler plays it all by itself.

A water can also be to a plan of your own, with any of PLAN's parts (problems(plan) says what's wrong with one):

    plan = {"title": "Dog Kennel Pond", "stock": {"koi": 1}, "weeds": [[6, 2, 3]],
            "legend": {"name": "Duchess", "species": "koi", "weight": 14, "hours": [5, 9]}}
    water = fishing.Water("pond", seed=3, plan=plan)
"""

import math
import random

import numpy as np

from .golf import Blob

TAU = 2 * math.pi
CELL = 2.0                          # the ground's grid
NET = 2.4                           # how near a tired fish must be to net it
SPENT = 0.45                        # how little is left in one that's tired


# --------------------------------------------------------------------------- the fish

class Species:
    """One kind of fish. asset and variant: its model. weight: (small, big) in kg; length: metres at its biggest.
    band: how deep it keeps (shares of the depth where it is, 0 the top); haunt: what it stays by; hours: how keen it
    is at dawn, by day, at dusk and by night; likes: lure -> how much (0 to 1); fight, wary, leap: 0 to 1."""

    def __init__(self, name, asset, variant, weight, length, band, haunt, hours, likes, fight, wary, leap, price, note):
        self.name, self.asset, self.variant, self.weight, self.length = name, asset, variant, weight, length
        self.band, self.haunt, self.hours, self.likes = band, haunt, hours, likes
        self.fight, self.wary, self.leap, self.price, self.note = fight, wary, leap, price, note

    def size(self, weight):
        """How long one of this weight is, in metres."""
        return self.length * (weight / self.weight[1]) ** (1 / 3)

    def keen(self, hour):
        """How keen it is to feed at an hour of the day (0 to 24): 0 to 1."""
        marks = [(0, 3), (5.5, 0), (7, 0), (10, 1), (16, 1), (18.5, 2), (20, 2), (22.5, 3), (24, 3)]
        hour %= 24
        for (a, i), (b, j) in zip(marks, marks[1:]):
            if hour <= b:
                k = (hour - a) / (b - a)
                return self.hours[i] * (1 - k) + self.hours[j] * k
        return self.hours[3]


def _species():
    f, c = "fishing/fish", "coast/fish"
    rows = [
        ("sunfish", f, "sunfish", (0.05, 0.6), 0.28, (0.1, 0.5), "lily", (0.7, 1.0, 0.8, 0.1),
         dict(bread=1.0, worm=0.9, corn=0.6, fly=0.7, spinner=0.3), 0.25, 0.1, 0.0, 9,
         "Small, round and always hungry. The first fish most people catch."),
        ("perch", f, "perch", (0.1, 1.4), 0.42, (0.3, 0.8), "weed", (0.9, 0.9, 0.9, 0.1),
         dict(worm=1.0, spinner=0.8, minnow=0.7, bread=0.3), 0.35, 0.2, 0.0, 11,
         "Goes about in gangs by the weeds. Where there's one there are more."),
        ("bass", f, "bass", (0.5, 4.5), 0.62, (0.1, 0.6), "weed", (1.0, 0.45, 1.0, 0.5),
         dict(crank=1.0, popper=0.95, worm=0.6, spinner=0.7, minnow=0.7), 0.8, 0.35, 0.8, 12,
         "Lies in wait by cover and hits hard. On still evenings it takes a popper off the top."),
        ("trout", f, "trout", (0.4, 4.0), 0.7, (0.15, 0.6), "current", (1.0, 0.5, 1.0, 0.2),
         dict(fly=1.0, spinner=0.85, worm=0.7, minnow=0.5), 0.7, 0.55, 0.7, 16,
         "Faces up the current and lets its dinner come to it. Sharp eyes: don't splash."),
        ("carp", f, "carp", (2.0, 16.0), 0.95, (0.7, 1.0), "lily", (0.9, 0.5, 0.9, 0.7),
         dict(corn=1.0, bread=0.85, worm=0.6), 0.65, 0.6, 0.05, 6,
         "Noses along the bottom. Nibbles for a long time, and then the reel screams."),
        ("koi", f, "koi", (1.0, 9.0), 0.8, (0.2, 0.7), "lily", (0.8, 0.8, 0.8, 0.1),
         dict(bread=1.0, corn=0.9, worm=0.4), 0.5, 0.75, 0.05, 30,
         "Somebody's grandmother let a pair go. Shy, and lovely."),
        ("catfish", f, "catfish", (1.0, 24.0), 1.25, (0.85, 1.0), "deep", (0.5, 0.2, 0.8, 1.0),
         dict(strip=1.0, worm=0.8, bread=0.2), 0.75, 0.25, 0.0, 7,
         "Comes out at night and finds its food by smell. Fish deep, and hold on."),
        ("pike", f, "pike", (1.5, 14.0), 1.2, (0.2, 0.7), "weed", (1.0, 0.7, 0.9, 0.1),
         dict(spoon=1.0, crank=0.9, minnow=1.0, spinner=0.5, strip=0.4), 0.9, 0.3, 0.4, 9,
         "All teeth. Hangs like a log in the weeds, and then it isn't there."),
        ("salmon", c, "salmon", (2.0, 14.0), 1.1, (0.2, 0.6), "current", (1.0, 0.5, 1.0, 0.3),
         dict(fly=1.0, spoon=0.9, spinner=0.8, strip=0.3), 0.95, 0.6, 1.0, 14,
         "On its way home up the river. Leaps clear of the water: ease off when it does."),
        ("bream", c, "bream", (0.4, 4.0), 0.6, (0.6, 1.0), "structure", (0.9, 0.8, 0.9, 0.3),
         dict(worm=1.0, strip=0.8, corn=0.5, bread=0.4), 0.45, 0.3, 0.0, 12,
         "Grazes round the legs of the pier."),
        ("cod", c, "cod", (1.0, 18.0), 1.2, (0.8, 1.0), "deep", (0.8, 0.5, 0.8, 1.0),
         dict(strip=1.0, minnow=0.8, worm=0.7, spoon=0.5), 0.55, 0.15, 0.0, 9,
         "Deep down and not fussy. A steady pull all the way up."),
        ("flatfish", c, "flatfish", (0.3, 5.0), 0.75, (0.97, 1.0), "sand", (0.8, 0.8, 0.8, 0.6),
         dict(strip=1.0, worm=0.9, minnow=0.4), 0.35, 0.2, 0.0, 13,
         "Lies on the sand with both eyes up. Set your bait right on the bottom."),
        ("tuna", c, "tuna", (12.0, 90.0), 1.9, (0.05, 0.5), "open", (1.0, 0.7, 1.0, 0.1),
         dict(minnow=1.0, spoon=0.9, strip=0.7, crank=0.5), 1.0, 0.35, 0.3, 8,
         "A muscle with fins. It'll take every metre of line you have."),
        ("swordfish", c, "swordfish", (25.0, 160.0), 3.0, (0.1, 0.6), "open", (0.7, 0.4, 0.9, 1.0),
         dict(strip=1.0, minnow=0.9, spoon=0.5), 1.0, 0.5, 0.9, 10,
         "Far out, over the deep. Bring the big rod, and somebody to tell."),
    ]
    return {r[0]: Species(*r) for r in rows}


SPECIES = _species()

# one great fish in each water, far heavier than its kind: name, species, weight, the hours it's about
LEGENDS = {"pond": ("The Miller", "carp", 21.0, (18, 23)), "lake": ("Old Tarn", "pike", 19.5, (5, 8)),
           "river": ("Grey Annie", "salmon", 19.0, (17, 21)), "ice": ("The Lodger", "pike", 17.0, (14, 17)),
           "sea": ("The Bishop", "tuna", 128.0, (5, 9))}


# --------------------------------------------------------------------------- tackle

class Lure:
    """Something to put on the hook. kind: "bait" hangs still under a float at the depth you set; "lure" is wound in,
    and "fly" and "popper" stay on top. speed: how fast it likes to be wound (m/s: slow, fast); run: how deep it goes
    when it is; sink: m/s when left alone. price: for `pack` of them (a lure: for one)."""

    def __init__(self, name, kind, speed, run, sink, price, pack, model, note):
        self.name, self.kind, self.speed, self.run, self.sink = name, kind, speed, run, sink
        self.price, self.pack, self.model, self.note = price, pack, model, note


LURES = {k: Lure(k, *v) for k, v in {
    "bread": ("bait", (0.0, 0.1), 0.0, 0.0, 4, 10, None, "Crusts. Pond fish are fond of them."),
    "worm": ("bait", (0.0, 0.1), 0.0, 0.0, 8, 10, None, "Nearly everything eats a worm."),
    "corn": ("bait", (0.0, 0.1), 0.0, 0.0, 8, 10, None, "Sweet and yellow, for carp and koi."),
    "strip": ("bait", (0.0, 0.1), 0.0, 0.0, 14, 10, None, "Cut herring. Smells: that's the idea."),
    "minnow": ("bait", (0.0, 0.25), 0.0, 0.0, 20, 8, None, "A small live fish, for a big one."),
    "spinner": ("lure", (0.8, 1.6), 0.9, 0.5, 45, 1, ("fishing/tackle", "spoon"),
                "Flutters and flashes. Wind it steadily, not too fast."),
    "spoon": ("lure", (1.1, 2.2), 1.6, 0.9, 60, 1, ("fishing/tackle", "spoon"),
              "Heavy and bright: goes far, sinks fast. Wind it briskly."),
    "crank": ("lure", (0.9, 1.9), 2.2, -0.3, 70, 1, ("fishing/tackle", "crank"),
              "Floats until you wind it, then dives and wobbles."),
    "popper": ("popper", (0.25, 0.9), 0.0, -1.0, 65, 1, ("fishing/tackle", "popper"),
               "Spits and pops on top. Small pulls, with a rest between."),
    "fly": ("fly", (0.0, 0.45), 0.05, 0.0, 55, 1, None, "Fur and feather, light as a breath. Let it drift.")}.items()}
LURE_NAMES = {"bread": "Bread", "worm": "Worm", "corn": "Sweetcorn", "strip": "Herring strip", "minnow": "Live minnow",
              "spinner": "Spinner", "spoon": "Heavy spoon", "crank": "Diving plug", "popper": "Popper",
              "fly": "Dry fly"}


class Rod:
    """reach: the longest cast (m); line: what the line holds (kg); wind: how fast the reel winds (m/s)."""

    def __init__(self, name, title, reach, line, wind, price, note):
        self.name, self.title, self.reach, self.line, self.wind = name, title, reach, line, wind
        self.price, self.note = price, note


RODS = {k: Rod(k, *v) for k, v in {
    "willow": ("Willow rod", 17.0, 3.0, 2.0, 0, "Your uncle's. Light line: be gentle."),
    "brook": ("Brook rod", 25.0, 5.5, 2.4, 140, "Quick and light, for trout and bass."),
    "lake": ("Lake rod", 34.0, 11.0, 2.7, 420, "Long casts, and line for pike and carp."),
    "deep": ("Deep-water rod", 42.0, 32.0, 3.4, 1100, "Short, stiff and strong. For what lives in the sea.")}.items()}


# --------------------------------------------------------------------------- the waters

WATERS = {  # half its width and length (m), deepest (m), how many fish, what lives there and how common it is
    "pond": dict(title="Millpond", size=(27, 21), deep=2.8, fish=16, price=0,
                 stock=dict(sunfish=6, perch=4, carp=2.5, koi=0.9)),
    "river": dict(title="Hazel Water", size=(70, 11), deep=2.6, fish=22, price=60, flow=0.42,
                  stock=dict(trout=5, perch=4, catfish=2, salmon=1.6)),
    "lake": dict(title="Long Tarn", size=(58, 44), deep=9.0, fish=34, price=180,
                 stock=dict(perch=6, bass=5, trout=2, pike=2.6, catfish=1.4)),
    "ice": dict(title="Frostmere", size=(50, 40), deep=8.0, fish=26, price=320,
                stock=dict(perch=7, trout=4, pike=3)),
    "sea": dict(title="Gannet Pier", size=(130, 90), deep=26.0, fish=46, price=600,
                stock=dict(bream=6, cod=5, flatfish=4, tuna=2.0, swordfish=1.1))}


SPOTS = {"weeds": (1.0, 6.0), "lilies": (1.0, 6.0), "snags": (0.8, 3.0), "holes": (3.0, 14.0)}      # how big: radius
PLACES = {"pond": ("bank", "dock", "boat"), "river": ("bank", "dock"), "lake": ("bank", "dock", "boat"),
          "ice": ("hole",), "sea": ("bank", "dock", "boat")}
PLAN = {
    # what isn't as it is in WATERS, or as the seed has it, which is what None means. stock: {species: how common};
    # fish: how many; deep: metres at the deepest. weeds, lilies, snags, holes: [[x, z, radius], ...]. stands: places to
    # fish from: [{"name", "kind" (one of PLACES), "at": [x, z]}, ...]: a bank is where the water's edge is at x, a dock
    # goes out from there to z. legend: the great fish: {"name", "species", "weight", "hours": [from, to]}, or False
    "title": None, "stock": None, "fish": None, "deep": None, "weeds": None, "lilies": None, "snags": None,
    "holes": None, "stands": None, "legend": None}
MOST_SPOTS, MOST_FISH, MOST_STANDS = 24, 80, 6


def problems(kind, plan):
    """What's wrong with a plan for a kind of water: a list of lines, empty if nothing is."""
    if kind not in WATERS:
        return [f"the water should be one of {tuple(WATERS)}"]
    look, plan, out = WATERS[kind], dict(PLAN, **plan), []
    if set(plan) - set(PLAN):
        out.append(f"a plan has only {tuple(PLAN)}")
    stock = plan["stock"]
    if stock is not None:
        if not stock or set(stock) - set(SPECIES) or min(stock.values(), default=1) <= 0:
            out.append(f"stock should say how common (more than 0) some of these are: {tuple(SPECIES)}")
    deep = plan["deep"] or look["deep"]
    if plan["fish"] is not None and not 1 <= plan["fish"] <= MOST_FISH:
        out.append(f"fish should be 1 to {MOST_FISH}")
    if not 1.5 <= deep <= 30:
        out.append("deep should be 1.5 to 30")
    great = plan["legend"]
    for name in [*(stock or ()), *([great.get("species")] if great else [])]:
        if name in SPECIES and Outing._least(SPECIES[name]) > deep * 0.7:
            out.append(f"it's too shallow for a {name}")
    if great:
        a, b = great.get("hours", (0, 24))
        if great.get("species") not in SPECIES or not great.get("name") or not 0.1 <= great.get("weight", 0) <= 300:
            out.append("legend should have a name, a species and a weight (0.1 to 300 kg)")
        if not 0 <= a < b <= 24:
            out.append("legend's hours should be two of the day's, the earlier first")
    rx, rz = look["size"]
    for sort, (lo, hi) in SPOTS.items():
        spots = plan[sort] or ()
        if len(spots) > MOST_SPOTS:
            out.append(f"there should be {MOST_SPOTS} {sort} at the most")
        for x, z, r in spots:
            if abs(x) > rx or abs(z) > rz + (8 if kind == "river" else 0) or not lo <= r <= hi:
                out.append(f"{sort} should be in the water, {lo:.1f} to {hi:.0f} m across the half of them")
                break
    if plan["stands"] is not None:
        if not 1 <= len(plan["stands"]) <= MOST_STANDS:
            out.append(f"there should be 1 to {MOST_STANDS} places to fish from")
        for s in plan["stands"]:
            if s.get("kind") not in PLACES[kind]:
                out.append(f"{s.get('name', 'a place')}: here a place should be one of {PLACES[kind]}")
            elif abs(s["at"][0]) > rx * 0.8 or abs(s["at"][1]) > rz + 30:
                out.append(f"{s.get('name', 'a place')} is too far along")
    return out


class Water:
    """A piece of water made from a seed, and its banks. H: heights on a grid of CELL metres (H[j, i] at x0 + i *
    CELL, z0 + j * CELL). stands: where you can fish from. weeds, lilies, snags, holes: (x, z, radius) of each.
    plants: what grows on the banks, as kit assets to draw. plan: PLAN's parts, those that aren't as usual."""

    def __init__(self, kind="pond", seed=0, plan=None):
        look, self.plan = WATERS[kind], dict(PLAN, **(plan or {}))
        plan = self.plan
        self.kind, self.seed, self.title = kind, seed, plan["title"] or look["title"]
        self.deep, self.flow_speed = plan["deep"] or look["deep"], look.get("flow", 0.0)
        self.stock, self.fish = dict(plan["stock"] or look["stock"]), plan["fish"] or look["fish"]
        great = plan["legend"]
        self.legend = LEGENDS[kind] if great is None else (
            great["name"], great["species"], great["weight"], tuple(great.get("hours", (0, 24)))) if great else None
        self.frozen = kind == "ice"
        rng = random.Random(f"water {kind} {seed}")
        rx, rz = look["size"]
        self.half = (rx, rz)
        margin = 34 if kind != "sea" else 16
        self.nx, self.nz = int((rx + margin) * 2 / CELL) + 1, int((rz + margin) * 2 / CELL) + 1
        self.x0, self.z0 = -(self.nx - 1) * CELL / 2, -(self.nz - 1) * CELL / 2
        X, Z = np.meshgrid(self.x0 + np.arange(self.nx) * CELL, self.z0 + np.arange(self.nz) * CELL)
        self._bend = [(rng.uniform(4, 7), rng.uniform(55, 80), rng.uniform(0, TAU)),
                      (rng.uniform(1, 2.5), rng.uniform(24, 34), rng.uniform(0, TAU))]
        self.blob = Blob(0.0, 0.0, rx, rz, 0.0, rng, 0.16)
        self.holes = []
        for _ in range({"pond": 1, "river": 5, "lake": 4, "ice": 3, "sea": 3}[kind]):
            x, z = self._somewhere(rng, 0.35)
            self.holes.append((x, z, rng.uniform(4, 7) * (1 if rx < 60 else 1.6)))
        if plan["holes"] is not None:
            self.holes = [tuple(q) for q in plan["holes"]]
        self.H = self._ground(X, Z, rng)
        self._grow(rng)
        self.weeds, self.lilies, self.snags = (
            was if new is None else [tuple(q) for q in new]
            for was, new in zip((self.weeds, self.lilies, self.snags), (plan["weeds"], plan["lilies"], plan["snags"])))
        self.stands = self._stands(rng)
        self.plants = self._plant(rng)

    # -- its shape

    def bend(self, x):
        """How far up +z the middle of the river is, at x."""
        return sum(a * np.sin(x / w * TAU / 2 + p) for a, w, p in self._bend)

    def inside(self, x, z):
        """How far inside the edge of the water a point is, in metres (outside: less than 0)."""
        if self.kind == "river":
            return self.half[1] * (1 + 0.16 * np.sin(np.asarray(x) / 13.0)) - np.abs(z - self.bend(x))
        if self.kind == "sea":
            return np.asarray(z) + self.half[1] - 6 + 3.0 * np.sin(np.asarray(x) / 19.0) + 1.6 * np.sin(
                np.asarray(x) / 7.3 + 1.0)
        return -self.blob.d(x, z)

    def _somewhere(self, rng, least):
        """A point in the water, at least a share `least` of the way in."""
        rx, rz = self.half
        for _ in range(400):
            x, z = rng.uniform(-rx, rx) * 0.92, rng.uniform(-rz, rz) * 0.95
            if self.kind == "river":
                z = self.bend(x) + rng.uniform(-1, 1) * rz * (1 - least)
            if self.inside(x, z) > min(rx, rz) * least * 0.8:
                return x, float(z)
        return 0.0, float(self.bend(0.0)) if self.kind == "river" else 0.0

    def _ground(self, X, Z, rng):
        D = self.inside(X, Z)
        waves = [(rng.uniform(0, TAU), rng.uniform(0, TAU), rng.uniform(9, 30), rng.uniform(0.5, 1.0))
                 for _ in range(7)]
        n = sum(a * np.sin(X / w * math.cos(p) + Z / w * math.sin(p) + q) for p, q, w, a in waves) / 3.0
        slope = {"pond": 9.0, "river": 6.0, "lake": 26.0, "ice": 24.0, "sea": 85.0}[self.kind]
        t = np.clip(D / slope, 0, 1)
        shelf = t * t * (3 - 2 * t) if self.kind != "sea" else 0.13 * np.clip(D / 14, 0, 1) + 0.87 * t ** 1.5
        bed = -0.12 - (self.deep * 0.86 - 0.12) * shelf * (1 + 0.12 * n)
        for x, z, r in self.holes:
            bed -= self.deep * 0.22 * np.exp(-((X - x) ** 2 + (Z - z) ** 2) / (r * r))
        bed = np.maximum(bed, -self.deep)
        out = np.clip(-D, 0, None)
        rise = {"pond": 2.2, "river": 3.4, "lake": 7.0, "ice": 7.0, "sea": 3.0}[self.kind]
        land = 0.10 + 0.30 * np.clip(out / 2.5, 0, 1) + rise * np.clip((out - 5) / 28, 0, 1) ** 1.3 * (1 + 0.55 * n)
        return np.where(D > 0, bed, land).astype(np.float32)

    def height(self, x, z):
        """The ground (or the bed) under a point, on the same triangles whoever draws them."""
        u = min(max((x - self.x0) / CELL, 0.0), self.nx - 1.001)
        v = min(max((z - self.z0) / CELL, 0.0), self.nz - 1.001)
        i, j = int(u), int(v)
        fu, fv = u - i, v - j
        a, b, c, d = (float(q) for q in (self.H[j, i], self.H[j, i + 1], self.H[j + 1, i + 1], self.H[j + 1, i]))
        return a + (b - a) * fu + (c - b) * fv if fu > fv else a + (c - d) * fu + (d - a) * fv

    def depth(self, x, z):
        """How deep the water is at a point (0: dry land, or past the edge of the world)."""
        if not (self.x0 + 3 < x < -self.x0 - 3 and self.z0 < z < -self.z0 - 3):
            return 0.0
        return max(0.0, -self.height(x, z))

    def flow(self, x, z):
        """The current at a point (m/s along x and z): rivers run toward +x, strongest in the middle."""
        if not self.flow_speed:
            return 0.0, 0.0
        k = min(1.0, max(0.0, float(self.inside(x, z)) / (self.half[1] * 0.7)))
        dz = float(self.bend(x + 1.0) - self.bend(x))
        v = self.flow_speed * (0.25 + 0.75 * k) / math.hypot(1.0, dz)
        return v, v * dz

    # -- what's in it

    def _grow(self, rng):
        n = {"pond": (3, 5, 2), "river": (5, 0, 4), "lake": (9, 4, 5), "ice": (4, 0, 3), "sea": (6, 0, 4)}[self.kind]
        self.weeds, self.lilies, self.snags = [], [], []
        for out, count, lo, hi, r in ((self.weeds, n[0], 0.5, 3.5, (1.8, 4.0)),
                                      (self.lilies, n[1], 0.4, 1.8, (1.5, 3.2)),
                                      (self.snags, n[2], 0.6, 5.0, (1.0, 1.6))):
            for _ in range(count * 40):
                if len(out) >= count:
                    break
                x, z = self._somewhere(rng, 0.03)
                if lo < self.depth(x, z) < hi and all(math.dist((x, z), p[:2]) > 5 for p in self.weeds + self.lilies):
                    out.append((x, z, rng.uniform(*r)))

    def cover(self, x, z):
        """What a point is in: "lily", "weed", "snag" or None."""
        for name, spots in (("lily", self.lilies), ("weed", self.weeds), ("snag", self.snags)):
            for a, b, r in spots:
                if (x - a) ** 2 + (z - b) ** 2 < r * r:
                    return name
        return None

    def _edge(self, x, side=-1):
        """Where the bank is at x, on the near side (-1) or the far one."""
        z = float(self.bend(x)) if self.kind == "river" else 0.0
        while self.inside(x, z) > 0 and abs(z) < 400:
            z += side * 0.25
        return z

    def _stands(self, rng):
        def bank(x, name, back=0.7):
            z = self._edge(x) - back
            return dict(name=name, kind="bank", x=x, z=z, y=max(self.height(x, z), 0.1), turn=0.0)

        def dock(x, length, name, asset="dock"):
            z = self._edge(x) - 0.5
            deck = 0.6 if asset == "dock" else 1.6
            return dict(name=name, kind=asset, x=x, z=z + length - (0.5 if asset == "dock" else -2.4), y=deck, turn=0.0,
                        length=length, foot=z)

        def boat(x, z, name, model):
            return dict(name=name, kind="boat", x=x, z=z, y=0.25, turn=0.0, boat=model)

        def hole(x, z, name):
            return dict(name=name, kind="hole", x=x, z=z - 2.0, y=0.0, turn=0.0, hole=(x, z))

        if self.plan["stands"] is not None:
            out, pier = [], self.kind == "sea"
            for s in self.plan["stands"]:
                (x, z), name = s["at"], s["name"]
                if s["kind"] == "dock":
                    off = z - self._edge(x) + 0.5
                    out.append(dock(x, float(min(max(off, 14.0 if pier else 3.0), 40.0 if pier else 16.0)), name,
                                    "fishing_pier" if pier else "dock"))
                elif s["kind"] == "boat":
                    out.append(boat(x, z, name, {"pond": "float_tube", "sea": "bass_boat"}.get(self.kind, "rowboat")))
                else:
                    out.append(hole(x, z, name) if s["kind"] == "hole" else bank(x, name, 0.4 if pier else 0.7))
            return out
        if self.kind == "pond":
            return [dock(-3.0, 6.0, "The little dock"), bank(13.0, "Under the willow"),
                    boat(1.0, 3.0, "The float tube", "float_tube")]
        if self.kind == "river":
            return [bank(-24.0, "The bend"), dock(4.0, 4.0, "The landing stage"), bank(30.0, "Below the pool")]
        if self.kind == "lake":
            x, z, _ = max(self.holes, key=lambda h: self.depth(h[0], h[1]), default=(0.0, 0.0, 0.0))
            return [dock(0.0, 12.0, "The long dock"), bank(-27.0, "Reed point"),
                    boat(x * 0.8, z * 0.8 - 5, "The rowing boat", "rowboat")]
        if self.kind == "sea":
            return [dock(0.0, 26.0, "The end of the pier", "fishing_pier"), bank(-46.0, "The beach", 0.4),
                    boat(24.0, 38.0, "The launch, offshore", "bass_boat")]
        out = []
        for name, least in (("By the hut", 0.25), ("The middle", 0.7), ("The reed bed", 0.08)):
            for _ in range(200):
                x, z = self._somewhere(rng, least)
                if self.depth(x, z) > (1.4 if least < 0.2 else 3.5) and all(math.dist((x, z), (s["x"], s["z"])) > 12
                                                                          for s in out):
                    break
            out.append(hole(x, z, name))
        return out

    def _plant(self, rng):
        """Trees and reeds: {"asset", "variant", "seed", "x", "z", "y", "turn", "scale"}."""
        out = []
        trees, reeds, bushes = {
            "pond": (["willow", "willow", "birch"], 26, 14), "river": (["willow", "birch", "pine"], 30, 26),
            "lake": (["pine", "pine", "birch"], 44, 24), "ice": (["pine"], 0, 0), "sea": ([], 0, 14)}[self.kind]

        def put(variant, x, z, scale=1.0, asset="fishing/plant"):
            out.append(dict(asset=asset, variant=variant, seed=rng.randrange(3), x=x, z=z,
                            y=self.height(x, z) if self.depth(x, z) <= 0 or variant != "water_lily" else 0.0,
                            turn=rng.uniform(0, 360), scale=scale))

        def clear(x, z, room):
            return all(abs(x - s["x"]) > room or z > s["z"] + 2 for s in self.stands)
        ex, ez = -self.x0 - 3, -self.z0 - 3
        want = {"pond": 34, "river": 60, "lake": 70, "ice": 70, "sea": 0}[self.kind]
        for _ in range(want * 12):
            if want <= 0:
                break
            x, z = rng.uniform(-ex, ex), rng.uniform(-ez, ez)
            d = -float(self.inside(x, z))
            if d > 4.5 and clear(x, z, 3.0) and all((x - p["x"]) ** 2 + (z - p["z"]) ** 2 > 12 for p in out):
                put(rng.choice(trees), x, z, rng.uniform(0.8, 1.25))
                want -= 1
        for variant, count, lo, hi in (("cattails", reeds, -0.7, 0.4), ("bush", bushes, 2.0, 9.0)):
            for _ in range(count * 60):
                if count <= 0:
                    break
                x, z = rng.uniform(-ex, ex), rng.uniform(-ez, ez)
                if lo < -float(self.inside(x, z)) < hi and clear(x, z, 3.5 if variant == "cattails" else 2.0):
                    put(variant, x, z, rng.uniform(0.8, 1.2))
                    count -= 1
        for x, z, r in self.lilies:
            for _ in range(int(r * 3)):
                a, d = rng.uniform(0, TAU), r * math.sqrt(rng.random())
                if self.depth(x + math.cos(a) * d, z + math.sin(a) * d) > 0.2:
                    put("water_lily", x + math.cos(a) * d, z + math.sin(a) * d, rng.uniform(0.8, 1.3))
        return out


# --------------------------------------------------------------------------- a fish

class Fish:
    """One fish: where it is, what it's doing ("roam", "look", "nibble", "bite", "hooked", "flee") and its size."""

    def __init__(self, species, weight, x, z, rng, name=None):
        self.kind = SPECIES[species]
        self.species, self.weight, self.name = species, weight, name
        self.length = self.kind.size(weight)
        self.x, self.z, self.y = x, z, -0.5
        self.heading, self.speed = rng.uniform(0, TAU), 0.0
        self.state, self.t = "roam", 0.0
        self.goal, self.home = (x, z), (x, z)
        self.band = rng.uniform(*self.kind.band)
        self.shy = 0.0                      # seconds until it looks at a lure again
        self.nibbles = 0
        self.stamina = 1.0

    @property
    def pull(self):
        """How hard it can pull when fresh, in kilograms on the line."""
        return (0.35 + 0.9 * self.kind.fight) * 1.25 * self.weight ** 0.72

    def __repr__(self):
        return f"<{self.name or self.species} {self.weight:.2f} kg, {self.state}>"


class Catch:
    """A landed fish, as it's weighed and measured."""

    def __init__(self, fish, water, lure, hour):
        self.species, self.weight, self.length = fish.species, round(fish.weight, 2), round(fish.length, 2)
        self.name, self.water, self.lure, self.hour = fish.name, water, lure, hour
        lo, hi = fish.kind.weight
        k = (self.weight - lo) / (hi - lo)
        self.stars = 3 if k > 0.6 or fish.name else 2 if k > 0.28 else 1

    @property
    def value(self):
        """What the fishmonger gives for it."""
        v = SPECIES[self.species].price * self.weight ** 0.8 * (0.7 + 0.3 * self.stars)
        return max(1, round(v * (3 if self.name else 1)))

    @property
    def renown(self):
        """What it does for your good name."""
        kind = SPECIES[self.species]
        base = 2 + 7 * kind.fight + 6 * kind.wary + 2.2 * kind.weight[1] ** 0.5
        return round(base * (0.5 + 0.5 * self.stars) * (4 if self.name else 1))


# --------------------------------------------------------------------------- an outing

WEATHERS = {"clear": (1.0, 1.0), "cloud": (1.15, 0.85), "rain": (1.3, 0.7)}     # how well they feed; how wary they are


def weather_for(seed, day):
    return random.Random(f"weather {seed} {day}").choices(["clear", "cloud", "rain"], (5, 3, 2))[0]


class Outing:
    """You at a water with a rod: step it, and it tells you what happens (pop_events). state is "ready" (nothing in
    the water), "cast" (in the air), "water", "fight" or "caught" (self.catch: done() puts it by).

    Events: ("splash", x, z, size), ("dry",) a cast onto land, ("look", fish), ("nibble", fish), ("bite", fish),
    ("hooked", fish), ("early", fish), ("late", fish), ("stolen",) the bait's gone, ("run", fish), ("jump", fish),
    ("weeds", fish), ("snap", fish), ("slip", fish), ("beaten", fish) it's done fighting, ("caught", catch),
    ("in",) the line's wound in."""

    def __init__(self, water, rod="willow", lure="worm", hour=6.0, weather="clear", seed=0, stand=0, pace=1 / 45,
                 legend=True):
        self.water, self.hour, self.weather, self.pace = water, hour, weather, pace
        self.rng = random.Random(f"outing {water.kind} {water.seed} {seed}")
        self.rod, self.lure = RODS[rod], LURES[lure]
        self.fish, self.events = [], []
        self.t, self.state, self.catch = 0.0, "ready", None
        self.float_depth = 1.0              # how deep a bait hangs
        self.x = self.z = self.y = 0.0      # the lure
        self.v = [0.0, 0.0, 0.0]
        self.moved = 0.0                    # how fast it's being wound, over the last second or so
        self.on = None                      # the fish that has it, or is thinking about it
        self.tension, self.line, self.slack, self.over = 0.0, 0.0, 0.0, 0.0
        self.hold = 1.0                     # how well it's hooked
        self.run, self.run_t, self.side, self.leap = 0.0, 0.0, 1, 0.0
        self.fouled, self.tired, self.fight_t = False, False, 0.0
        self.pops = 0.0
        self.go(stand)
        for _ in range(water.fish):
            self.fish.append(self._spawn(water.stock))
        self.legend = None
        if legend and water.legend is not None:
            name, species, weight, self.legend_hours = water.legend
            f = self._spawn({species: 1})
            f.weight, f.name = weight, name
            f.length = f.kind.size(weight)
            self.legend = f

    # -- setting up

    def _spawn(self, stock):
        rng = self.rng
        species = rng.choices(list(stock), list(stock.values()))[0]
        kind = SPECIES[species]
        lo, hi = kind.weight
        weight = lo + (hi - lo) * rng.random() ** 2.3 * 0.98
        x, z = self._haunt(kind)
        return Fish(species, weight, x, z, rng)

    def _haunt(self, kind):
        """Somewhere a kind of fish would be."""
        w, rng = self.water, self.rng
        spots = {"lily": w.lilies + w.weeds, "weed": w.weeds + w.lilies, "deep": w.holes,
                 "structure": [(s["x"], s["z"], 5.0) for s in w.stands if s["kind"] != "bank"] + w.snags,
                 }.get(kind.haunt)
        for _ in range(30):
            if spots and rng.random() < 0.72:
                x, z, r = rng.choice(spots)
                a, d = rng.uniform(0, TAU), r * rng.uniform(0.3, 1.8)
                x, z = x + math.cos(a) * d, z + math.sin(a) * d
            else:
                x, z = w._somewhere(rng, 0.45 if kind.haunt in ("open", "deep") else 0.08)
            if w.depth(x, z) > self._least(kind):
                return x, z
        return w._somewhere(rng, 0.5)

    @staticmethod
    def _least(kind):
        """The shallowest water a kind of fish goes into."""
        return 6.0 if kind.haunt == "open" else 0.35 + kind.length * 0.4

    def go(self, stand):
        """Moves to another of the water's stands (with the line in)."""
        if self.state != "ready":
            return False
        self.stand = stand % len(self.water.stands)
        s = self.water.stands[self.stand]
        self.at = (s["x"], s["y"], s["z"])
        self.aim = 0.0
        return True

    @property
    def icy(self):
        return self.water.frozen

    @property
    def tip(self):
        """The end of the rod."""
        x, y, z = self.at
        a = self.aim
        return x + math.sin(a) * 1.7, y + (2.5 if not self.icy else 0.9), z + math.cos(a) * 1.7

    @property
    def reach(self):
        """The longest cast with this rod and what's on it."""
        return self.rod.reach * {"bait": 0.85, "fly": 0.8, "popper": 0.95, "lure": 1.0}[self.lure.kind] * (
            1.12 if self.lure.name == "spoon" else 1.0)

    @property
    def deepest(self):
        """The deepest a bait can be set."""
        return min(self.water.deep, 25.0 if self.water.kind == "sea" else 6.0)

    def rig(self, rod=None, lure=None, depth=None):
        """Changes the rod, the lure or how deep the bait hangs, while the line's in (the depth: any time)."""
        if depth is not None:
            self.float_depth = min(max(float(depth), 0.3), self.deepest)
        if self.state != "ready":
            return False
        self.rod = RODS[rod] if rod else self.rod
        self.lure = LURES[lure] if lure else self.lure
        return True

    def pop_events(self):
        out, self.events = self.events, []
        return out

    # -- what you do

    def landing(self, power, aim):
        """Where a cast would come down."""
        d = 3.0 + (self.reach - 3.0) * min(max(power, 0.0), 1.0)
        return self.at[0] + math.sin(aim) * d, self.at[2] + math.cos(aim) * d

    def cast(self, power=0.7, aim=0.0):
        """Casts: power 0 to 1, aim in radians (0 straight out). Through the ice it's simply let down."""
        if self.state != "ready":
            return False
        self.aim = aim
        self.moved = 0.0
        if self.icy:
            hx, hz = self.water.stands[self.stand]["hole"]
            self.x, self.y, self.z = hx, -0.1, hz
            self.aim = math.atan2(hx - self.at[0], hz - self.at[2])
            self.state = "water"
            self.events.append(("splash", hx, hz, 0.3))
            return True
        x, z = self.landing(power, aim)
        self.x, self.y, self.z = self.tip
        T = 0.55 + math.dist((x, z), (self.x, self.z)) * 0.035
        self.v = [(x - self.x) / T, (0.0 - self.y) / T + 0.5 * 9.81 * T, (z - self.z) / T]
        self.state = "cast"
        return True

    def strike(self):
        """Lifts the rod sharply: hooks a fish that has bitten, frightens one that's only nibbling, and gives a lure a
        twitch if there's neither."""
        if self.state != "water":
            return False
        f = self.on
        if f is not None and f.state == "bite":
            self._hook(f, 1.0 - 0.35 * min(1.0, f.t / f.window))
            return True
        if f is not None and f.state == "nibble":
            self.events.append(("early", f))
            self._scare(f, 12.0)
            return False
        if self.lure.kind != "bait":                        # a twitch
            self.moved += 0.35
            self._drag(0.5)
            if self.lure.kind == "popper":
                self.pops = 1.0
                self.events.append(("splash", self.x, self.z, 0.15))
        return False

    def bring_in(self):
        """Winds the line straight in (not with a fish on)."""
        if self.state in ("water", "cast"):
            if self.on is not None:
                self._scare(self.on, 6.0)
            self._home()

    def done(self):
        """After a catch: ready to fish on. Returns the catch."""
        c, self.catch = self.catch, None
        self.state = "ready"
        return c

    def _home(self):
        self.state, self.on, self.tension = "ready", None, 0.0
        self.events.append(("in",))

    # -- time

    def step(self, dt, reel=0.0, lean=0.0):
        """Moves everything on. reel: 0 to 1, how hard you wind; lean: the rod over to one side, -1 (right) to 1
        (left, toward +x)."""
        self.t += dt
        self.hour = (self.hour + dt * self.pace) % 24
        reel, lean = min(max(reel, 0.0), 1.0), min(max(lean, -1.0), 1.0)
        if self.state == "cast":
            self._fly(dt)
        elif self.state == "water":
            self._swim_lure(dt, reel)
        elif self.state == "fight":
            self._fight(dt, reel, lean)
        for f in self.fish:
            if f.state != "hooked":
                self._live(f, dt)
        if self.legend is not None:                                 # it comes out at its own hour
            a, b = self.legend_hours
            if a <= self.hour < b and self.legend not in self.fish:
                self.legend.x, self.legend.z = self._haunt(self.legend.kind)
                self.fish.append(self.legend)
            elif not a <= self.hour < b and self.legend in self.fish and self.legend.state == "roam":
                self.fish.remove(self.legend)

    def _fly(self, dt):
        self.v[1] -= 9.81 * dt
        self.x, self.y, self.z = self.x + self.v[0] * dt, self.y + self.v[1] * dt, self.z + self.v[2] * dt
        ground = self.water.height(self.x, self.z)
        if self.v[1] < 0 and self.y <= max(0.0, ground):
            if self.water.depth(self.x, self.z) < 0.08:
                self.events.append(("dry",))
                self._home()
                return
            self.y, self.state = -0.02, "water"
            size = {"bait": 0.45, "fly": 0.1, "popper": 0.6, "lure": 0.7}[self.lure.kind] * (
                1.3 if self.lure.name == "spoon" else 1.0)
            self.events.append(("splash", self.x, self.z, size))
            for f in self.fish:                                     # a splash on its head frightens a fish
                if f.state == "roam" and math.dist((f.x, f.z), (self.x, self.z)) < 0.8 + size * (1 + f.kind.wary):
                    self._scare(f, 5.0 + 8 * f.kind.wary)

    def _drag(self, d):
        """The lure comes d metres nearer to the rod."""
        tx, _, tz = self.tip
        if self.icy:
            self.y = min(-0.05, self.y + d)
            return
        far = math.dist((self.x, self.z), (tx, tz))
        if far > 0.01:
            k = min(1.0, d / far)
            self.x, self.z = self.x + (tx - self.x) * k, self.z + (tz - self.z) * k

    def _swim_lure(self, dt, reel):
        L, w = self.lure, self.water
        v = reel * self.rod.wind * (0.8 if L.kind != "bait" else 0.7)
        self.moved += (v - self.moved) * min(1.0, dt * 1.3)
        self.pops = max(0.0, self.pops - dt * 0.7)
        fx, fz = w.flow(self.x, self.z)
        nx, nz = self.x + fx * dt, self.z + fz * dt
        if w.depth(nx, nz) > 0.1:
            self.x, self.z = nx, nz
        tx, _, tz = self.tip
        if not self.icy and math.dist((self.x, self.z), (tx, tz)) > self.reach + 4:        # the line holds it back
            self._drag(math.dist((self.x, self.z), (tx, tz)) - self.reach - 4)
        self._drag(v * dt)
        bed = -w.depth(self.x, self.z) + 0.06
        if self.icy:
            if reel <= 0:
                self.y -= dt * max(0.35, L.sink)
                if L.kind == "bait":
                    self.y = max(self.y, -self.float_depth)
            if self.y > -0.12 and reel > 0:
                self._home()
                return
        elif L.kind == "bait":
            self.y += (max(-self.float_depth, bed) - self.y) * min(1.0, dt * 1.5)
        elif L.kind in ("fly", "popper"):
            self.y = -0.02
        else:
            if self.moved > 0.25:                                   # wound: it finds its running depth
                self.y += min(max(-L.run - self.y, -dt * 1.1), dt * (0.25 + 0.35 * self.moved))
            else:
                self.y -= L.sink * dt
            self.y = min(self.y, -0.03)
        self.y = max(self.y, bed)
        if not self.icy and (math.dist((self.x, self.z), (tx, tz)) < 1.6 or w.depth(self.x, self.z) < 0.06):
            if self.on is not None:
                self._scare(self.on, 4.0)
            self._home()

    # -- the fish

    def appeal(self, f):
        """How much a fish likes what it sees: 0 to about 1.3."""
        L, k = self.lure, f.kind
        like = k.likes.get(L.name, 0.03)
        lo, hi = L.speed
        v = self.moved
        if self.icy and L.kind != "bait":                           # a lure is jigged: any lively movement will do
            action = min(1.0, 0.25 + v * 1.2)
        elif L.kind == "popper":
            action = min(1.0, 0.2 + self.pops * 0.8 + (0.3 if lo < v < hi else 0.0))
        else:
            off = lo - v if v < lo else max(0.0, v - hi)
            action = max(0.05, 1.0 - off * (1.1 if L.kind != "bait" else 1.9))
        depth = max(0.2, self.water.depth(f.x, f.z))
        deep = abs(self.y - f.y)
        level = math.exp(-(deep / (0.7 + 0.16 * depth)) ** 2)
        feeds, _ = WEATHERS[self.weather]
        return like * action * level * k.keen(self.hour) * feeds

    def _scare(self, f, seconds):
        f.state, f.t, f.shy = "flee", 0.0, seconds
        a = math.atan2(f.x - self.at[0], f.z - self.at[2]) + self.rng.uniform(-1, 1)
        f.goal = (f.x + math.sin(a) * 8, f.z + math.cos(a) * 8)
        if self.on is f:
            self.on = None

    def _toward(self, f, x, y, z, speed, dt, turn=3.0):
        dx, dz = x - f.x, z - f.z
        far = math.hypot(dx, dz)
        if far > 0.02:
            want = math.atan2(dx, dz)
            off = (want - f.heading + math.pi) % TAU - math.pi
            f.heading += min(max(off, -turn * dt), turn * dt)
        f.speed += (speed - f.speed) * min(1.0, dt * 3)
        nx, nz = f.x + math.sin(f.heading) * f.speed * dt, f.z + math.cos(f.heading) * f.speed * dt
        deep = self.water.depth(nx, nz)
        if deep > 0.12 + f.length * 0.2:
            f.x, f.z = nx, nz
        else:                                                       # the bank: turn for deeper water
            f.goal = f.home
            f.heading += dt * 3
        deep = max(0.15, self.water.depth(f.x, f.z))
        floor = -deep + f.length * 0.12
        f.y += min(max(min(max(y, floor), -0.05) - f.y, -0.8 * dt), 0.8 * dt)
        return far

    def _live(self, f, dt):
        rng, k = self.rng, f.kind
        f.t += dt
        f.shy = max(0.0, f.shy - dt)
        wet = self.state == "water"
        deep = self.water.depth(f.x, f.z)
        if f.state in ("look", "nibble", "bite") and (not wet or self.on is not f):
            f.state, f.t, f.shy = "roam", 0.0, 3.0
            if self.on is f:
                self.on = None
        if f.state == "roam":
            if self._toward(f, *self._between(f), f.goal[1], 0.22 + 0.28 * f.length, dt, 1.6) < 0.8 or f.t > 14:
                f.t = 0.0
                a, d = rng.uniform(0, TAU), rng.uniform(1.5, 7.0)
                f.goal = (f.home[0] + math.sin(a) * d, f.home[1] + math.cos(a) * d)
                if self.water.depth(*f.goal) < self._least(k):
                    f.goal = f.home
                if rng.random() < 0.05:
                    f.home = f.goal = self._haunt(k)
            if wet and self.on is None and f.shy <= 0:
                sees = (2.6 + 2.2 * f.length ** 0.5) * (1.25 if self.lure.kind == "lure" else 1.0)
                if self.lure.name in ("strip", "corn", "bread"):    # these it smells
                    sees *= 1.35
                far = math.dist((f.x, f.z), (self.x, self.z))
                if far < sees and rng.random() < dt * 0.9 * self.appeal(f) * (1.3 - 0.5 * far / sees):
                    f.state, f.t, self.on = "look", 0.0, f
                    f.patience = rng.uniform(3.5, 7.0)
                    self.events.append(("look", f))
        elif f.state == "look":
            far = self._toward(f, self.x, self.y, self.z, 0.5 + 0.9 * f.length + 1.25 * self.moved, dt, 4.0)
            near = far < 0.35 + f.length * 0.5 and abs(f.y - self.y) < 0.45 + f.length * 0.3
            a = self.appeal(f)
            _, wary = WEATHERS[self.weather]
            if a < 0.06 + 0.10 * k.wary * wary:
                f.patience -= dt * 2.5
            f.patience -= dt * 0.5
            if near and rng.random() < dt * (0.35 + 2.2 * a) * (1.1 - 0.5 * k.wary * wary):
                if self.lure.kind == "bait":
                    f.state, f.t = "nibble", 0.0
                    f.nibbles = rng.randint(1, 2) + (1 if k.wary > 0.5 else 0) + (1 if f.name else 0)
                    f.gap = rng.uniform(0.3, 0.9)
                else:
                    self._bite(f)
            elif f.patience <= 0:
                self._scare(f, rng.uniform(4, 9))
        elif f.state == "nibble":
            self._toward(f, self.x, self.y, self.z, 0.15, dt)
            if self.moved > 0.5:                                    # it's pulled out of its mouth
                self._scare(f, 6.0)
            elif f.t > f.gap:
                if f.nibbles <= 0:
                    self._bite(f)
                else:
                    f.nibbles -= 1
                    f.t, f.gap = 0.0, rng.uniform(0.45, 1.5)
                    self.events.append(("nibble", f))
        elif f.state == "bite":
            a = f.heading
            f.x, f.z = f.x + math.sin(a) * 0.25 * dt, f.z + math.cos(a) * 0.25 * dt
            self.y = max(self.y - 0.5 * dt, -max(0.2, deep) + 0.05)
            f.y = self.y
            if self.lure.kind != "bait" and self.moved > 0.35 and f.t > 0.25:
                self._hook(f, 0.45)                                 # winding on sets the hook, though not as well
            elif f.t > f.window:
                self.events.append(("late", f))
                self._scare(f, 10.0)
                if self.lure.kind == "bait" and rng.random() < 0.6:
                    self.events.append(("stolen",))
                    self._home()
        elif f.state == "flee":
            self._toward(f, f.goal[0], -deep * 0.8, f.goal[1], 1.6 + f.length, dt, 5.0)
            if f.t > 2.5:
                f.state, f.t = "roam", 0.0

    def _between(self, f):
        """Where a roaming fish is heading, and at what depth: x and y."""
        deep = self.water.depth(f.x, f.z)
        return f.goal[0], -deep * f.band

    def _bite(self, f):
        f.state, f.t = "bite", 0.0
        f.window = 1.5 - 0.7 * f.kind.wary * (1.0 if self.lure.kind == "bait" else 0.7)
        self.events.append(("bite", f))

    # -- the fight

    def _hook(self, f, well):
        self.state, f.state, self.on = "fight", "hooked", f
        f.stamina, f.t = 1.0, 0.0
        self.hold = well
        self.tension, self.slack, self.over, self.fight_t = 0.45, 0.0, 0.0, 0.0
        self.run, self.run_t = 1.0, self.rng.uniform(1.2, 2.2)
        self.side = self.rng.choice((-1, 1))
        self.leap, self.fouled, self.tired = 0.0, False, False
        self.line = self._away(f)
        self.events.append(("hooked", f))

    def _away(self, f):
        """How much line there is to the fish."""
        tx, _, tz = self.tip
        if self.icy:
            return max(0.2, -f.y + math.dist((f.x, f.z), self.water.stands[self.stand]["hole"]))
        return math.dist((f.x, f.z), (self.at[0], self.at[2]))

    @property
    def strength(self):
        """How hard the hooked fish is pulling, as a share of what the line holds."""
        f = self.on
        return f.pull / self.rod.line * (0.32 + 0.68 * f.stamina)

    def _fight(self, dt, reel, lean):
        f, rng, w = self.on, self.rng, self.water
        k = f.kind
        self.fight_t += dt
        self.run_t -= dt
        if self.run_t <= 0:                                         # runs and rests, by turns
            if self.run < 0.5 and rng.random() < 0.35 + 0.6 * f.stamina:
                self.run = rng.uniform(0.75, 1.0)
                self.run_t = rng.uniform(1.2, 2.8) * (0.55 + 0.45 * f.stamina)
                self.side = -self.side if rng.random() < 0.6 else self.side
                self.events.append(("run", f))
                if rng.random() < k.leap * 0.55 * (0.4 + f.stamina) and not self.icy and f.weight > 0.3:
                    self.leap = 0.85
                    self.events.append(("jump", f))
            else:
                self.run = rng.uniform(0.12, 0.4)
                self.run_t = rng.uniform(1.4, 3.2) * (1.35 - 0.5 * f.stamina)
        self.leap = max(0.0, self.leap - dt)
        against = max(0.0, -lean * self.side) * min(1.0, self.run * 1.6)     # leaning against its run turns it
        along = max(0.0, lean * self.side)
        p = self.strength
        effort = self.run * (0.45 + 0.55 * f.stamina)
        cover = w.cover(f.x, f.z) if not self.icy else None
        if cover and not self.fouled and self.run > 0.5:
            self.events.append(("weeds", f))
        self.fouled = bool(cover)
        longest = self.rod.reach * 2.1 + 6
        # the line: what the fish puts on it, what winding adds, what leaning takes off
        pull = p * effort * (1.0 - 0.34 * against + 0.12 * along) + (0.12 if cover else 0.0)
        held = reel > 0 or self.line >= longest                     # otherwise the reel gives line
        want = reel * (0.30 + 0.38 * min(1.4, pull)) + (pull if held else min(0.8, pull * 0.62))
        self.tension += (want - self.tension) * min(1.0, dt * (4.5 if want > self.tension else 3.2))
        # where that takes the fish
        speed = (0.7 + 1.1 * f.length ** 0.5) * (0.5 + 0.7 * k.fight)
        give = 1.0 if reel <= 0 else max(0.0, pull * 1.25 - 0.45)            # it takes line, or you do
        out = speed * effort * give * (1 - 0.45 * against)
        gain = reel * self.rod.wind * (0.2 if self.icy else 0.42) * (0.6 if cover else 1.0)
        gain *= max(0.0, 1.0 - 0.85 * min(1.0, pull) ** 1.2)
        far = max(0.3, self.line + (out - gain) * dt)
        if far > longest:                                           # no more line on the reel
            far = longest
            self.tension += dt * 1.6 * pull
        if self.icy:
            hx, hz = w.stands[self.stand]["hole"]
            deep = w.depth(f.x, f.z)
            f.y = -min(far, deep - 0.1)
            spread = min(2.6, max(0.0, far - 0.8) * 0.5)
            f.heading += self.side * effort * dt * 2.0
            f.x, f.z = hx + math.sin(f.heading) * spread, hz + math.cos(f.heading) * spread
            far = min(far, deep + 2.6)
        else:
            tx, tz = self.at[0], self.at[2]
            a = math.atan2(f.x - tx, f.z - tz)
            a += self.side * speed * effort * 0.75 * (1 - 0.8 * against) / max(far, 3.0) * dt
            a += lean * 0.10 * dt
            if abs(a) > 1.15:                                       # it won't go round behind you
                a, self.side = math.copysign(1.15, a), -int(math.copysign(1, a))
            nx, nz = tx + math.sin(a) * far, tz + math.cos(a) * far
            deep = w.depth(nx, nz)
            if deep < 0.18 and far > NET:                           # not up the bank: along it
                self.side = -self.side
                far = max(NET, far - 1.5 * dt)
                nx, nz = tx + math.sin(a) * far, tz + math.cos(a) * far
            turn = math.atan2(nx - f.x, nz - f.z) if self.run > 0.5 else math.atan2(tx - f.x, tz - f.z)
            off = (turn - f.heading + math.pi) % TAU - math.pi
            f.heading += min(max(off, -4 * dt), 4 * dt)
            f.x, f.z = nx, nz
            level = -max(0.15, deep) * (0.25 + 0.5 * f.band * f.stamina)
            f.y += (max(level, -4.0) - f.y) * min(1.0, dt)
            if self.leap > 0:
                f.y = 0.9 * f.length ** 0.5 * math.sin(math.pi * (1 - self.leap / 0.85))
        f.speed = speed * effort
        self.line = far
        self.x, self.y, self.z = f.x, f.y, f.z
        # it tires: the harder it has to pull, and the more it's turned, the sooner
        tough = 5.0 + 6.5 * f.weight ** 0.36 * (0.6 + 0.8 * k.fight)
        f.stamina = max(0.0, f.stamina - dt / tough * (0.25 + 1.05 * min(1.0, self.tension) + 0.75 * against))
        if f.stamina < SPENT and not self.tired:
            self.tired = True
            self.events.append(("beaten", f))
        # and how it ends
        self.over = self.over + dt * (1 + 2.5 * (self.tension - 1)) if self.tension > 1.0 else max(0.0, self.over - dt)
        self.slack = self.slack + dt if self.tension < 0.07 else max(0.0, self.slack - 2 * dt)
        if self.over > 0.55:
            return self._lose("snap", f)
        if self.slack > 1.1 + 1.6 * self.hold:
            return self._lose("slip", f)
        if self.leap > 0 and self.tension > 0.72 and rng.random() < dt * (1.6 - self.hold):
            return self._lose("slip", f)                            # it shook the hook out in the air
        if self.fouled and rng.random() < dt * 0.05 * (1.4 - self.hold):
            return self._lose("slip", f)
        if self.line < NET and (f.stamina < SPENT or f.pull < self.rod.line * 0.35):
            self.fish.remove(f)
            if f is self.legend:
                self.legend = None
            self.catch = Catch(f, w.kind, self.lure.name, self.hour)
            self.state, self.on, self.tension = "caught", None, 0.0
            self.events.append(("caught", self.catch))
            self.fish.append(self._spawn(w.stock))  # another moves in
        elif self.line < NET:                                       # too lively to net: off it goes again
            self.run, self.run_t = 1.0, 1.0
            self.line += 0.4
        return None

    def _lose(self, how, f):
        self.events.append((how, f))
        self._scare(f, 40.0)
        self.lost = how
        self._home()


# --------------------------------------------------------------------------- a contest

RIVALS = ["Bryony", "Old Hob", "Tamsin", "Corm", "Edda", "Fitch", "Maudlin", "Sorrel", "Pell", "Wilf"]


class Contest:
    """A match: the heaviest `best` fish in `seconds`, against rivals whose catches come in as the clock runs.
    board() is the table as it stands: [(name, weight, fish)], the heaviest first. stock: what lives there, if it
    isn't what usually does. to_dict and from_dict keep one that's under way."""

    def __init__(self, kind, seed=0, seconds=240.0, rivals=4, best=3, skill=0.5, stock=None):
        self.made = dict(kind=kind, seed=seed, seconds=seconds, rivals=rivals, best=best, skill=skill, stock=stock)
        rng = random.Random(f"contest {kind} {seed}")
        self.kind, self.seed, self.seconds, self.best, self.t = kind, seed, seconds, best, 0.0
        self.mine = []
        stock = stock or WATERS[kind]["stock"]
        self.rivals = {}
        for name in rng.sample(RIVALS, rivals):
            s = min(1.0, max(0.1, rng.gauss(skill, 0.18)))
            t, got = rng.uniform(15, 60), []
            while t < seconds:
                kind_ = SPECIES[rng.choices(list(stock), list(stock.values()))[0]]
                lo, hi = kind_.weight
                got.append((t, kind_.name, round(lo + (hi - lo) * rng.random() ** 2.3 * (0.45 + 0.5 * s), 2)))
                t += rng.uniform(32, 85) * (1.5 - 0.8 * s)
            self.rivals[name] = got

    def to_dict(self):
        return dict(self.made, t=self.t, mine=self.mine)

    @classmethod
    def from_dict(cls, d):
        c = cls(**{k: v for k, v in d.items() if k not in ("t", "mine")})
        c.t, c.mine = d["t"], list(d["mine"])
        return c

    @property
    def over(self):
        return self.t >= self.seconds

    @property
    def left(self):
        return max(0.0, self.seconds - self.t)

    def step(self, dt):
        """Moves the clock on; returns what rivals landed meanwhile: [(name, species, weight)]."""
        was, self.t = self.t, self.t + dt
        return [(n, s, w) for n, got in self.rivals.items() for t, s, w in got if was < t <= self.t]

    def add(self, catch):
        self.mine.append(catch.weight)

    def board(self, name="You"):
        rows = [(n, [w for t, _, w in got if t <= self.t]) for n, got in self.rivals.items()] + [(name, self.mine)]
        rows = [(n, round(sum(sorted(w, reverse=True)[:self.best]), 2), len(w)) for n, w in rows]
        return sorted(rows, key=lambda r: -r[1])

    def place(self, name="You"):
        """1 for the winner."""
        return next(i for i, r in enumerate(self.board(name)) if r[0] == name) + 1

    def prize(self):
        """Coins and renown for where you came (nothing for a blank)."""
        if not self.mine:
            return 0, 0
        k = {"pond": 1.0, "river": 1.5, "lake": 2.0, "ice": 2.4, "sea": 3.2}[self.kind]
        return {1: (round(80 * k), round(45 * k)), 2: (round(40 * k), round(22 * k)),
                3: (round(20 * k), round(10 * k))}.get(self.place(), (0, 0))


# --------------------------------------------------------------------------- a career

ASKERS = [("Mother Quill", "pie"), ("the innkeeper", "supper"), ("Doctor Hale", "a patient"),
          ("the schoolroom", "a lesson"), ("Captain Roe", "a wager"), ("the baker", "a birthday"),
          ("Miss Larch", "her cats"), ("the abbey", "a feast day")]


class Career:
    """What an angler has: coins, renown, rods, lures (name -> how many), the waters opened, the records of each kind
    (count, heaviest, longest), what people have asked for, and the day. to_dict and from_dict keep it. stock: what
    they may ask for, if it isn't just what lives in the waters that are open. tally: how many fish and kilograms have
    been caught, what's been sold for how many coins, how many put back and how many people served."""

    def __init__(self, seed=1, stock=None):
        self.stock, self.tally = stock, {"fish": 0, "kg": 0.0, "coins": 0, "back": 0, "served": 0}
        self.seed, self.day, self.hour = seed, 1, 6.0
        self.coins, self.renown = 20, 0
        self.rods, self.rod = ["willow"], "willow"
        self.lures, self.lure = {"worm": 20, "bread": 10}, "worm"
        self.waters = ["pond"]
        self.records, self.legends, self.cups = {}, [], {}
        self.asked, self.served = [], 0
        self.ask()

    def water(self, kind):
        """The water of a kind in this angler's country (the same every day)."""
        return Water(kind, self.seed)

    @property
    def weather(self):
        return weather_for(self.seed, self.day)

    # -- what people ask for

    def ask(self):
        """Fills the board: three things wanted, from the waters that are open."""
        while len(self.asked) < 3:
            rng = random.Random(f"ask {self.seed} {self.served} {len(self.asked)} {self.day}")
            self.served += 1
            here = set(self.stock) if self.stock else {s for w in self.waters for s in WATERS[w]["stock"]}
            kinds = sorted(here - {a["species"] for a in self.asked})
            if not kinds:
                break
            kind = SPECIES[rng.choice(kinds)]
            who, why = rng.choice(ASKERS)
            lo, hi = kind.weight
            rare = kind.wary + kind.fight > 1.0
            n = 1 if rare or rng.random() < 0.4 else rng.randint(2, 3)
            least = round(lo + (hi - lo) * rng.uniform(0.12, 0.3), 1) if n == 1 and rng.random() < 0.6 else 0.0
            pay = 12 + round((kind.price * max(least, lo + (hi - lo) * 0.12) ** 0.8 * 1.8 + 8 * kind.wary) * n)
            self.asked.append(dict(who=who, why=why, species=kind.name, n=n, got=0, least=least, pay=pay,
                                   renown=6 + 5 * n + round(20 * (kind.wary + kind.fight) / 2)))

    # -- a catch

    def note(self, c):
        """Writes a catch in the journal: ["new"], ["record"] or [] for what was special about it."""
        r = self.records.get(c.species)
        out = []
        if r is None:
            r = self.records[c.species] = dict(count=0, weight=0.0, length=0.0)
            out.append("new")
        elif c.weight > r["weight"]:
            out.append("record")
        r["count"] += 1
        self.tally["fish"] += 1
        self.tally["kg"] = round(self.tally["kg"] + c.weight, 2)
        r["weight"], r["length"] = max(r["weight"], c.weight), max(r["length"], c.length)
        if c.name and c.name not in self.legends:
            self.legends.append(c.name)
            out.append("legend")
        return out

    def wanted(self, c):
        """The request a catch would serve, or None."""
        return next((a for a in self.asked if a["species"] == c.species and c.weight >= a["least"]), None)

    def keep(self, c):
        """Keeps a catch: for whoever asked for one, else to sell. Returns (coins, the request it went to or None,
        whether that's done)."""
        a = self.wanted(c)
        if a is None:
            self.coins += c.value
            self.tally["coins"] += c.value
            return c.value, None, False
        a["got"] += 1
        if a["got"] < a["n"]:
            return 0, a, False
        self.asked.remove(a)
        self.coins += a["pay"]
        self.tally["coins"] += a["pay"]
        self.tally["served"] += 1
        self.renown += a["renown"]
        self.ask()
        return a["pay"], a, True

    def release(self, c):
        """Puts it back: no coins, but people think well of you."""
        self.renown += c.renown
        self.tally["back"] += 1
        return c.renown

    # -- the shop

    def shop(self):
        """What's for sale: [(what, name, price)] ("rod", "lure" or "water")."""
        out = [("rod", r.name, r.price) for r in RODS.values() if r.name not in self.rods]
        out += [("lure", n.name, n.price) for n in LURES.values() if n.pack > 1 or n.name not in self.lures]
        return out

    def buy(self, what, name):
        """Buys a rod or lures: True if there was the money (and it isn't owned already)."""
        price = next((p for w, n, p in self.shop() if (w, n) == (what, name)), None)
        if price is None or price > self.coins:
            return False
        self.coins -= price
        if what == "rod":
            self.rods.append(name)
            self.rod = name
        else:
            self.lures[name] = self.lures.get(name, 0) + LURES[name].pack
            self.lure = name
        return True

    def opens(self):
        """The waters not open yet, with the renown each wants: a good name is what gets you let in."""
        return [(k, w["price"]) for k, w in WATERS.items() if k not in self.waters]

    def let_in(self):
        """Opens any water your name is now good enough for; returns the new ones."""
        new = [k for k, need in self.opens() if self.renown >= need]
        self.waters += new
        return new

    def used(self, name):
        """One bait gone (lures last until a line snaps on them). A last worm is always to be found."""
        n = self.lures.get(name, 0) - 1
        if n > 0:
            self.lures[name] = n
        else:
            self.lures.pop(name, None)
            if not any(LURES[k].kind == "bait" for k in self.lures):
                self.lures["worm"] = 5                              # dug out of the bank
            if self.lure == name:
                self.lure = next(iter(self.lures))

    def next_day(self):
        self.day, self.hour = self.day + 1, 5.5

    # -- keeping it

    KEEPS = ("seed", "day", "hour", "coins", "renown", "rods", "rod", "lures", "lure", "waters", "records", "legends",
             "cups", "asked", "served", "stock", "tally")

    def to_dict(self):
        return {k: getattr(self, k) for k in self.KEEPS}

    @classmethod
    def from_dict(cls, d):
        c = cls(d["seed"])
        for k in cls.KEEPS:
            if k in d:
                setattr(c, k, d[k])
        return c


# --------------------------------------------------------------------------- a player of its own

class Angler:
    """Fishes by itself: angler.play() each step gives step()'s reel and lean, casting and striking as it goes. It
    knows where the fish are. skill, 0 to 1: how quick it strikes and how well it minds the line. lures: what it may
    use."""

    def __init__(self, outing, skill=0.8, lures=None, seed=0):
        self.o, self.skill, self.lures = outing, skill, list(lures or LURES)
        self.rng = random.Random(f"angler {seed}")
        self.wait, self.since, self.bit = 0.5, 0.0, None
        self.last = outing.t

    def choose(self):
        """The best (fish, lure, power, aim) now, or None."""
        o, best = self.o, None
        for f in o.fish:
            if f.shy > 0 or f.state != "roam" or f.pull > o.rod.line * (1.15 + self.skill):
                continue
            a, d = math.atan2(f.x - o.at[0], f.z - o.at[2]), math.dist((f.x, f.z), (o.at[0], o.at[2]))
            if o.icy:
                if d > 8:
                    continue
            elif abs(a) > 1.0 or d < 3.5:
                continue
            for name in self.lures:
                L = LURES[name]
                reach = o.rod.reach * (0.85 if L.kind == "bait" else 0.8 if L.kind == "fly" else 0.95)
                if not o.icy and d > reach + 2:
                    continue
                deep = o.water.depth(f.x, f.z) * f.band
                at = deep if L.kind == "bait" else L.run
                if L.kind == "bait" and deep > o.deepest or o.icy and L.kind in ("fly", "popper"):
                    continue
                fit = f.kind.likes.get(name, 0.02) * math.exp(-((at - deep) / 1.6) ** 2 if not o.icy else 0.0)
                score = fit * f.kind.keen(o.hour) * (0.6 + f.weight ** 0.3)
                if best is None or score > best[0]:
                    best = (score, f, name, min(1.0, max(0.05, (d - 1.2 - 3.0) / (reach - 3.0))), a, deep)
        return best

    def play(self):
        o = self.o
        dt, self.last = o.t - self.last, o.t
        self.wait -= dt
        if o.state == "caught":
            o.done()
            self.wait = 0.8
        elif o.state == "ready":
            if self.wait <= 0:
                pick = self.choose()
                self.wait = 0.8
                if pick is None:
                    o.go(o.stand + 1)
                else:
                    _, _, name, power, aim, deep = pick
                    o.rig(lure=name, depth=deep)
                    slip = (1 - self.skill) * 0.12
                    o.cast(power + self.rng.gauss(0, slip), aim + self.rng.gauss(0, slip * 0.5))
                    self.since = 0.0
        elif o.state == "water":
            self.since += dt
            f = o.on
            if f is not None and f.state == "bite":
                if self.bit is not f:
                    self.bit, self.wait = f, 0.18 + 0.5 * (1 - self.skill) * self.rng.random()
                elif self.wait <= 0:
                    o.strike()
                return dict(reel=0.0, lean=0.0)
            self.bit = None
            L = o.lure
            if L.kind == "bait":
                if self.since > 22 and f is None:
                    o.bring_in()
                return dict(reel=0.0, lean=0.0)
            if o.icy:
                deep = -o.y
                goal = min(o.water.depth(o.x, o.z) * 0.55, 5.0)
                if self.since > 40 and f is None:
                    o.bring_in()
                return dict(reel=0.45 if deep > goal and self.since % 2.0 < 0.9 else 0.0, lean=0.0)
            if L.kind == "popper":
                if self.since % 1.6 < dt:
                    o.strike()
                return dict(reel=0.25 if self.since % 1.6 < 0.5 else 0.0, lean=0.0)
            if L.kind == "fly":
                if self.since > 14 and f is None:
                    o.bring_in()
                return dict(reel=0.0, lean=0.0)
            sink = max(0.0, L.run - 0.3) / max(L.sink, 0.1) if L.sink > 0 else 0.0
            v = sum(L.speed) / 2 / (o.rod.wind * 0.8)
            return dict(reel=v if self.since > min(sink, 2.5) else 0.0, lean=0.0)
        elif o.state == "fight":
            lean = -o.side * (0.5 + 0.5 * self.skill) if o.run > 0.5 else 0.0
            if o.leap > 0 and self.rng.random() < self.skill:
                return dict(reel=0.0, lean=0.0)
            high = 0.62 + 0.18 * self.skill if o.run > 0.5 else 0.85
            return dict(reel=1.0 if o.tension < high else 0.0, lean=lean)
        return dict(reel=0.0, lean=0.0)
