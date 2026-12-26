"""Railways that run: a line made from a seed (its land, stations, passing loops, works sidings, a sorting yard, a
tunnel, a viaduct and a river bridge), points and signals, trains with weight that couple and uncouple, other traffic,
and the duties, pay and engines of a driver's career. Nothing is drawn here.

    from procibattle import railroad
    line = railroad.Line(seed=3, theme="vale")
    shift = railroad.Shift(line, railroad.duty(line, "local", seed=1), engine="tank")
    while not shift.over:
        shift.step(1 / 30, handle=0.6)                       # -1 (full brake) to 1 (full power)
        for e in shift.pop_events():                         # ("called", station, ...), ("coupled", n, ...)...
            print(e)
    shift.result()                                           # stars, pay, and what was said about it

Metres, seconds, tonnes, y up; a heading is in radians, 0 along +z and more turns toward +x (the left). The line is a
closed ring that bends to the left, and trains of yours go round it that way; others come the other way and are passed
at the stations. Heights are of the ground the track lies on: rail tops are RAIL_TOP above it.

A place on the railway is (road, s, k): so far along a Road, facing its far end (k 1) or its near one (-1). A Rake is
vehicles coupled together. Points join three roads: from the stem you go the way they're set, and to the stem you may
come from either (they spring over). Driver plays any duty by itself.

A line can also be to a plan of your own, with any of PLAN's parts (problems(theme, plan) says what's wrong with one),
and a duty can be told what it's to be:

    plan = {"title": "The Hobwick Loop", "sites": [{"kind": "station", "name": "Hobwick"}, {"kind": "station"},
            {"kind": "works", "works": "quarry"}, {"kind": "works", "works": "harbour", "name": "Port Marl"}]}
    line = railroad.Line(3, "vale", plan)
    work = railroad.duty(line, "goods", fetch=0, leave=1, wagons=4, hour=18.5, weather="rain")
"""

import heapq
import math
import random

import numpy as np

TAU = 2 * math.pi
RAIL_TOP = 0.45
CELL = 7.0                          # the ground's grid
STEP = 2.0                          # how far apart a road's points are
GAP = 5.0                           # between one road and the next beside it
KMH = 1 / 3.6
LATERAL = 1.15                      # how hard a bend may push you sideways, for its speed limit
MARK = 50.0                         # the stopping mark, from the middle of the platform
PLATFORM = 112.0
THROAT = 130.0                      # from the middle of a station to its points
STARTER = 82.0                      # and to its starting signal
BUFFER = 1.2                        # where a buffer stop's face is, from the end of the rails

# gravity's steepness limit, hills' height, how fast the line is, and the look of it (the game's business)
THEMES = {
    "vale": dict(title="Tansy Vale", hills=9.0, speed=80, grade=0.011, weather=("clear", "clear", "cloud", "rain"),
                 works=("farm", "sawmill"), price=0, note="Willows, orchards and a mill by the river."),
    "shore": dict(title="Gullwick Shore", hills=7.0, speed=90, grade=0.009, weather=("clear", "cloud", "rain"),
                  works=("harbour", "cannery"), price=60, note="Round the bay, with the sea in every window."),
    "canyon": dict(title="Red Canyon", hills=17.0, speed=85, grade=0.015, weather=("clear", "clear", "clear", "cloud"),
                   works=("mine", "stockyard"), price=150, note="Dust, mesas, and a long drop under the viaduct."),
    "fell": dict(title="Whitefell", hills=19.0, speed=70, grade=0.018, weather=("clear", "snow", "snow", "cloud"),
                 works=("quarry", "pithead"), price=280, note="Steep, cold and slippery. The line others talk about.")}
GOODS = {"farm": ("boxcar", "milk and grain"), "sawmill": ("log_car", "logs"), "harbour": ("flatcar", "containers"),
         "cannery": ("boxcar", "tins of fish"), "mine": ("hopper", "ore"), "stockyard": ("boxcar", "hides"),
         "quarry": ("open_wagon", "stone"), "pithead": ("hopper", "coal")}
WORKS = {"farm": "Dairy", "sawmill": "Sawmill", "harbour": "Harbour", "cannery": "Cannery", "mine": "Mine",
         "stockyard": "Stockyard", "quarry": "Quarry", "pithead": "Pit"}
# what grows by the line (asset, variant, how much of it), what grows low, the houses, one that stands out, the beasts
SCENES = {
    "vale": dict(trees=(("forest/tree", "oak", 5), ("forest/tree", "birch", 3), ("forest/tree", "maple", 3),
                        ("forest/tree", "blossom", 1)),
                 low=(("forest/bush", "round", 3), ("forest/bush", "flowering", 1)), dense=1.0,
                 houses=(("medieval/building", "cottage"), ("suburbs/house", "bungalow"), ("suburbs/house", "cape")),
                 marks=(("medieval/building", "chapel"), ("medieval/building", "windmill")),
                 beast=("work/animal", "woolback_sheep", 1.0)),
    "shore": dict(trees=(("forest/tree", "birch", 2), ("mountain/tree", "pine", 3), ("forest/tree", "oak", 1)),
                  low=(("forest/bush", "round", 2), ("desert/plant", "dry_grass", 3)), dense=0.55,
                  houses=(("suburbs/house", "cape"), ("suburbs/house", "bungalow"), ("medieval/building", "cottage")),
                  marks=(("coast/structure", "lighthouse"), ("medieval/building", "chapel")),
                  beast=("work/animal", "dappled_cow", 1.0)),
    "canyon": dict(trees=(("desert/cactus", "saguaro", 4), ("desert/plant", "joshua", 2), ("desert/rock", "hoodoo", 2),
                          ("desert/rock", "boulder", 2)),
                   low=(("desert/plant", "sagebrush", 4), ("desert/plant", "yucca", 2),
                        ("desert/rock", "red_boulder", 2)), dense=0.75,
                   houses=(("western/building", "cabin"), ("western/building", "adobe"),
                           ("western/building", "general_store")),
                   marks=(("western/building", "church"), ("western/building", "saloon")),
                   beast=("work/animal", "shaggy_goat", 1.0)),
    "fell": dict(trees=(("frost/tree", "snowy_spruce", 4), ("frost/tree", "snowy_pine", 5), ("frost/tree", "dead", 1)),
                 low=(("mountain/rock", "boulder", 2), ("frost/tree", "krummholz", 1)), dense=1.0,
                 houses=(("western/building", "cabin"), ("mountain/structure", "hut"),
                         ("medieval/building", "cottage")),
                 marks=(("medieval/building", "chapel"), ("mountain/rock", "spire")),
                 beast=("work/animal", "shaggy_goat", 1.0))}
# what stands at a works: (asset, variant, how far on from its middle, how far out from its siding, turned by)
YARDS = {
    "farm": (("town/farm", "barn", -22, 13, 0.5), ("town/farm", "silo", -6, 12, 0.0),
             ("town/farm", "silo", 1, 13, 0.0)),
    "sawmill": (("industrial/building", "workshop", -20, 11, 0.5), ("medieval/building", "watermill", 12, 13, 0.5),
                ("forest/debris", "log_pile", -38, 6, 0.0), ("forest/debris", "log_pile", -4, 6, 0.0)),
    "harbour": (("industrial/building", "warehouse", -24, 16, 0.5), ("boats/harbour", "crane", 6, 9, 0.5),
                ("industrial/prop", "container_stack", -46, 8, 0.0), ("industrial/prop", "container", 22, 7, 0.0)),
    "cannery": (("industrial/building", "workshop", -30, 11, 0.5), ("industrial/building", "workshop", -10, 11, 0.5),
                ("industrial/prop", "pallets", 8, 6, 0.0)),
    "mine": (("western/prop", "mine_entrance", 10, 14, 0.5), ("industrial/structure", "conveyor", -28, 24, -0.5),
             ("industrial/prop", "scrap_heap", -44, 9, 0.0)),
    "stockyard": (("western/building", "livery", -24, 12, 0.5), ("western/prop", "water_tower", -2, 9, 0.0),
                  ("town/farm_prop", "hay_stack", 12, 8, 0.0)),
    "quarry": (("industrial/structure", "gantry_crane", -30, 24, -0.5), ("mountain/rock", "crag", 4, 14, 0.2),
               ("mountain/rock", "crag", 16, 17, 0.9), ("mountain/rock", "scree", -6, 11, 0.0)),
    "pithead": (("industrial/building", "workshop", -4, 12, 0.5), ("industrial/structure", "conveyor", -30, 24, -0.5),
                ("industrial/prop", "coal_heap", -48, 8, 0.0), ("industrial/prop", "coal_heap", 14, 8, 0.0))}
FARMED = ("vale", "shore")                    # the lines with fields beside them
FARMING = {  # what's being done in a field: (how it was, how it is after)
    "harvest": ("wheat", "stubble"), "plough": ("stubble", "ploughed"), "hay": ("windrows", "ley"),
    "drill": ("ploughed", "drilled")}
FIRST = ("Withy", "Bram", "Pipkin", "Sallow", "Nettle", "Thrush", "Marl", "Hob", "Quill", "Otter", "Tansy", "Dimble",
         "Larch", "Crabapple", "Fiddle", "Gorse", "Puddle", "Rook", "Tumble", "Wicket")
LAST = ("combe", "stead", "wick", "holt", "mere", "ditch", "ley", "thorpe", "bottom", "end", "green", "cross")
PLAN = {
    # what isn't as it is in THEMES, or as the seed has it, which is what None means. sites: what there is round the
    # ring, in order: [{"kind": "station", "works" or "yard", "name": "" for one that's made up, "works": one of GOODS,
    # for a works}, ...]. features: which of FEATURES the line has to get past. hills: how high they are (metres);
    # speed: the most it's good for (km/h)
    "title": None, "sites": None, "features": None, "hills": None, "speed": None}
FEATURES = ("river", "hill", "gorge")                       # crossed by a bridge, a tunnel and a viaduct
SITES = ("station", "works", "station", "yard", "station", "works", "station")
FEWEST_SITES, MOST_SITES = 3, 10


def problems(theme, plan):
    """What's wrong with a plan for a line: a list of lines, empty if nothing is."""
    if theme not in THEMES:
        return [f"the line should be one of {tuple(THEMES)}"]
    plan, out = dict(PLAN, **plan), []
    if set(plan) - set(PLAN):
        out.append(f"a plan has only {tuple(PLAN)}")
    if plan["sites"] is not None:
        kinds = [q.get("kind") for q in plan["sites"]]
        if set(kinds) - set(SITES):
            out.append(f"a site should be one of {tuple(dict.fromkeys(SITES))}")
        if not FEWEST_SITES <= len(kinds) <= MOST_SITES:
            out.append(f"there should be {FEWEST_SITES} to {MOST_SITES} sites")
        if kinds.count("station") < 2:
            out.append("there should be two stations or more")
        if kinds.count("yard") > 1:
            out.append("there's room for one yard")
        for q in plan["sites"]:
            if q.get("kind") == "works" and q.get("works") not in GOODS:
                out.append(f"a works should be one of {tuple(GOODS)}")
                break
        names = [q["name"] for q in plan["sites"] if q.get("name")]
        if len(set(names)) < len(names):
            out.append("two places have the same name")
    if plan["features"] is not None and set(plan["features"]) - set(FEATURES):
        out.append(f"features should be some of {FEATURES}")
    for name, lo, hi in (("hills", 0, 30), ("speed", 30, 120)):
        if plan[name] is not None and not lo <= plan[name] <= hi:
            out.append(f"{name} should be {lo} to {hi}")
    return out


def _smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _ease(t):
    """0 to 1 with no kink at either end: a road easing out beside another."""
    t = np.clip(t, 0.0, 1.0)
    return t * t * t * (t * (t * 6 - 15) + 10)


def _blur(v, sigma, step):
    """A closed curve's values smoothed along it."""
    f = np.fft.rfftfreq(len(v), step)
    k = np.exp(-2 * (math.pi * f * sigma) ** 2)
    return np.fft.irfft(np.fft.rfft(v, axis=0) * (k[:, None] if v.ndim > 1 else k), len(v), axis=0)


def _settle(w, b, firm, stiff):
    """Heights y round a ring, each near b / w as strongly as w says, with firm holding each to the next and stiff
    against bending: five bands of equations, solved by hand (it's quicker than waiting for a matrix library's
    threads). The ring is cut and lapped over itself, far enough for the cut not to matter."""
    n = len(w)
    lap = n // 3
    i = np.arange(-lap, n + lap) % n
    d0 = (w[i] + firm[i] + firm[i - 1] + 6 * stiff).tolist()
    d1, d2, y = (-firm[i] - 4 * stiff).tolist(), stiff, b[i].tolist()
    m = len(y)
    u1, u2 = [0.0] * (m + 2), [0.0] * (m + 2)                       # each row, once those before are taken from it
    z = [0.0] * (m + 2)
    p1 = p2 = 0.0                                                   # the last row's pivot, and the one before's
    for k in range(m):
        a = d0[k] - (u1[k - 1] ** 2 * p1 if k else 0.0) - (u2[k - 2] ** 2 * p2 if k > 1 else 0.0)
        u1[k] = (d1[k] - (u2[k - 1] * u1[k - 1] * p1 if k else 0.0)) / a
        u2[k] = d2 / a
        z[k] = (y[k] - (u1[k - 1] * p1 * z[k - 1] if k else 0.0) - (u2[k - 2] * p2 * z[k - 2] if k > 1 else 0.0)) / a
        p1, p2 = a, p1
    for k in range(m - 1, -1, -1):
        z[k] -= u1[k] * z[k + 1] + u2[k] * z[k + 2]
    return np.array(z[lap:lap + n])


# --------------------------------------------------------------------------- roads and points

class Road:
    """A length of track. P: its points (x, ground, z); yaw, limit (m/s) at each; length; kind: main, station, loop,
    siding, yard or shunt."""

    def __init__(self, name, kind, P, yaw=None, limit=None):
        self.name, self.kind, self.P = name, kind, np.asarray(P, np.float64)
        d = np.diff(self.P, axis=0)
        self.length = float(np.hypot(d[:, 0], d[:, 2]).sum())
        self.step = self.length / (len(P) - 1)
        if yaw is None:
            g = np.gradient(self.P, axis=0)
            yaw = np.unwrap(np.arctan2(g[:, 0], g[:, 2]))
        self.yaw = np.asarray(yaw, np.float64)
        self.limit = np.full(len(P), 25 * KMH) if limit is None else np.asarray(limit, np.float64)
        self._p, self._l = self.P.tolist(), self.limit.tolist()

    def at(self, s):
        """(x, ground, z) so far along."""
        u = min(max(s / self.step, 0.0), len(self._p) - 1.0)
        i = min(int(u), len(self._p) - 2)
        t = u - i
        a, b = self._p[i], self._p[i + 1]
        return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t

    def heading(self, s):
        return float(np.interp(s / self.step, np.arange(len(self.yaw)), self.yaw))

    def speed(self, s):
        return self._l[min(max(int(s / self.step + 0.5), 0), len(self._l) - 1)]


class Points:
    """Where a road divides: stem, through and branch are (road name, end), end 0 or 1. set: 0 through, 1 branch.
    hand: whether you throw them yourself (the rest are the signalman's)."""

    def __init__(self, name, stem, through, branch, hand=False):
        self.name, self.stem, self.legs, self.hand = name, stem, (through, branch), hand
        self.set = 0
        self.blades = 0.0                       # where the blades have got to, for drawing


class Car:
    """One vehicle. asset, variant, seed, params: its model; mass in tonnes; flip: it faces the rake's tail."""

    def __init__(self, asset, variant, seed=0, length=8.0, mass=20.0, engine=None, tag=None, **params):
        self.asset, self.variant, self.seed, self.length, self.mass = asset, variant, seed, length, mass
        self.engine, self.tag, self.params, self.flip = engine, tag, params, False

    def __repr__(self):
        return f"<Car {self.variant}{'' if self.tag is None else ' ' + str(self.tag)}>"


class Rake:
    """Vehicles coupled together, front first. pos: where the front buffer is, facing the way the rake does; v: m/s
    along that way; whose: "you", a traffic train's name, or None for wagons left standing."""

    def __init__(self, cars, pos, whose=None):
        self.cars, self.pos, self.whose, self.v = cars, pos, whose, 0.0
        self.odo = 0.0                          # how far the wheels have rolled

    @property
    def length(self):
        return sum(c.length for c in self.cars)

    @property
    def mass(self):
        return sum(c.mass for c in self.cars)


# --------------------------------------------------------------------------- the line

class Line:
    """A ring of railway and the land it runs through.

    roads {name: Road}, points {name: Points}; stations [{name, s, main, loop, mark, starter, next}], works [{name,
    kind, siding, points, at}], yard {roads, points}; H, x0, z0, nx, nz: the ground's heights every CELL metres
    (height(x, z) between them), water at y 0; bridges [{s0, s1, kind, floor}] and tunnels [(s0, s1)] in metres
    round the ring; boards [(s, km/h)] speed boards, crossings [s], and ring: the whole ring as one Road. plan: PLAN's
    parts, those that aren't as usual; a line may then have no works, or no yard (yard is {})."""

    def __init__(self, seed=0, theme="vale", plan=None):
        rng = self.rng = random.Random(f"railroad {seed} {theme}")
        self.seed, self.theme = seed, theme
        self.plan = plan = dict(PLAN, **(plan or {}))
        self.look = dict(THEMES[theme], **{k: plan[k] for k in ("title", "hills", "speed") if plan[k] is not None})
        self.title = self.look["title"]
        self.kinds = [q["kind"] for q in plan["sites"]] if plan["sites"] is not None else list(SITES)
        self.roads, self.points, self.ends = {}, {}, {}
        self.stations, self.works, self.yard = [], [], {}
        self._ring(rng)
        self._land(rng)
        self._level()
        self._limits()
        self._build(rng)
        self._carve()
        self._boards()

    # -- where it goes

    def _ring(self, rng):
        """The ring: a straight for every site, joined by bends."""
        n = len(self.kinds)
        turn = rng.uniform(0, TAU)
        half = 232.0
        pts = []
        self.R = 790.0 * max(n, 5) / 7
        for k in range(n):
            a = turn + TAU * k / n + rng.uniform(-0.05, 0.05)
            r = self.R * rng.uniform(0.93, 1.07)
            way = a + math.pi / 2 + rng.uniform(-0.15, 0.15)
            x, z = r * math.sin(a), r * math.cos(a)
            for s in (-half, half):
                pts.append((x + s * math.sin(way), z + s * math.cos(way)))
        pts = np.array(pts)
        closed = np.vstack([pts, pts[:1]])
        d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(closed, axis=0).T))])
        m = int(d[-1] / STEP)
        at = np.arange(m) * d[-1] / m
        c = np.stack([np.interp(at, d, closed[:, i]) for i in (0, 1)], 1)
        c = _blur(c, 62.0, d[-1] / m)
        nxt = np.roll(c, -1, axis=0) - c                            # even steps again, after the bends were cut
        d = np.concatenate([[0], np.cumsum(np.hypot(*nxt.T))])
        self.length = float(d[-1])
        m = self.m = int(self.length / STEP)
        self.step = self.length / m
        closed = np.vstack([c, c[:1]])
        at = np.arange(m) * self.step
        self.xz = np.stack([np.interp(at, d, closed[:, i]) for i in (0, 1)], 1)
        g = np.roll(self.xz, -1, axis=0) - np.roll(self.xz, 1, axis=0)
        self.yaw = np.unwrap(np.arctan2(g[:, 0], g[:, 1]))
        self.bend = _blur((np.roll(self.yaw, -1) - self.yaw + math.pi) % TAU - math.pi, 6.0, self.step) / self.step
        mids = [(pts[2 * k] + pts[2 * k + 1]) / 2 for k in range(n)]
        self.sites = [float(np.argmin(np.hypot(*(self.xz - q).T)) * self.step) for q in mids]

    def _land(self, rng):
        """The lie of the land, before the railway came."""
        n = self.nx = self.nz = int(2 * (self.R + 330) / CELL)
        self.x0 = self.z0 = -n * CELL / 2
        g = np.random.default_rng(rng.randrange(1 << 30))
        f = np.hypot(np.fft.fftfreq(n)[:, None], np.fft.fftfreq(n)[None, :]) / CELL
        spec = np.fft.fft2(g.standard_normal((n, n))) / np.maximum(f, 1 / 700) ** 1.9 * np.exp(-(f * 34) ** 2)
        spec[0, 0] = 0
        h = np.fft.ifft2(spec).real
        h = h / h.std()
        X, Z = np.meshgrid(self.x0 + np.arange(n) * CELL, self.z0 + np.arange(n) * CELL)
        r = np.hypot(X, Z)
        hills = self.look["hills"]
        out = _smooth((r - self.R * 1.15) / 330)
        H = 7.5 + h * hills * (0.42 + 0.9 * out) + out * hills * 1.3
        H = np.where(H < 4.0, 4.0 - 2.4 * (1 - np.exp((H - 4.0) / 2.4)), H)              # few pools of its own
        H -= 16.0 * _smooth((self.R * 0.52 - r) / 150)                                   # the lake in the middle
        if self.theme == "shore":                                                        # the ring goes round a bay
            a = self.coast = rng.uniform(0, TAU)
            sea = X * math.sin(a) + Z * math.cos(a) + 60 * np.sin(X / 210) + 50 * np.sin(Z / 170 + 1)
            H -= 22.0 * _smooth((sea - self.R * 1.16) / 150)
        gaps = [((self.sites[k] + self._to(self.sites[k], self.sites[(k + 1) % len(self.sites)]) / 2) % self.length)
                for k in range(len(self.sites))]
        n_gaps, first = len(gaps), rng.randrange(len(gaps))
        order = rng.choice([(0, 2, 4), (0, 2, 5), (0, 3, 5)]) if n_gaps > 5 else (0, n_gaps // 3, 2 * n_gaps // 3)
        order = [(first + k) % n_gaps for k in order]
        rng.shuffle(order)
        self.features = {}
        flat = np.zeros(self.m, bool)
        for what, gap in zip(FEATURES, order):
            if self.plan["features"] is not None and what not in self.plan["features"]:
                continue
            s = gaps[gap]
            self.features[what] = s
            i = int(s / self.step) % self.m
            cx, cz = self.xz[i]
            t = (math.sin(self.yaw[i]), math.cos(self.yaw[i]))
            u = (X - cx) * t[0] + (Z - cz) * t[1]                                        # along the line
            o = -((X - cx) * t[1] - (Z - cz) * t[0])                                     # across it: inward is less
            bend = 16 * np.sin(o / 75.0) * _smooth(np.abs(o) / 80)
            if what == "river":
                d = np.abs(u + bend)
                deep = -2.6 + 1.2 * _smooth(d / 14)
                k = _smooth((d - 11) / 46)
                H = np.where(k < 1, deep * (1 - k) + H * k, H)
            elif what == "hill":
                k = np.exp(-(u + bend * 0.5) ** 2 / (2 * 52.0 ** 2)) * _smooth((330 - np.abs(o)) / 200)
                H = H + k * (24.0 + 0.5 * hills)
            else:
                k = np.exp(-((u + bend) / 50.0) ** 4) * _smooth((420 - np.abs(o)) / 160)
                H = H - k * (H - (0.8 if self.theme != "shore" else -1.6)) * 0.94
            j = np.arange(self.m)
            flat |= np.abs((j - i + self.m // 2) % self.m - self.m // 2) * self.step < 150
        self.H, self._free = H, flat

    def _level(self):
        """How high the line runs: as the land lies, but gently, level at the sites, and paying no heed to a hill or a
        gorge that it goes through or over."""
        want = self._grid(self.H, self.xz[:, 0], self.xz[:, 1])
        k = 8
        n = self.m // k
        at = (np.arange(n) * self.m / n).astype(int)
        ds = self.length / n
        w = np.where(self._free[at], 0.0, 1.0)
        level = np.zeros(n, bool)
        for s in self.sites:
            level |= np.abs((at * self.step - s + self.length / 2) % self.length - self.length / 2) < THROAT + 45
        firm = (4e5 * (level & np.roll(level, -1)) + 40) / ds ** 2
        stiff = 2e5
        for _ in range(16):
            y = _settle(w, w * np.maximum(want[at], 4.6), firm, stiff / ds ** 4)
            steep = np.abs(np.roll(y, -1) - y).max() / ds
            if steep <= self.look["grade"]:
                break
            stiff *= 2.2
            w = w * 0.8
        y = np.interp(np.arange(self.m), np.append(at, self.m), np.append(y, y[0]))
        self.y = _blur(y, 9.0, self.step) + max(0.0, 4.2 - y.min())
        self.grade = (np.roll(self.y, -1) - self.y) / self.step
        natural = want - self.y
        self.tunnels = self._runs((natural > 8.5) & self._free, 44)
        self.bridges = []
        for a, b in self._runs((natural < -4.2) & self._free, 12):
            i = np.arange(int(a / self.step), int(b / self.step) + 1 + (self.m if b < a else 0)) % self.m
            floor = float(want[i].min())
            wet = floor < -0.2 and self._way(a, b) < 105
            self.bridges.append(dict(s0=a, s1=b, floor=floor, kind="girder" if wet else "viaduct"))

    def _runs(self, on, least):
        """Stretches (s0, s1) of the ring where on holds, no shorter than least."""
        if on.all() or not on.any():
            return []
        start = int(np.argmin(on))
        o = np.roll(on, -start).astype(int)
        e = np.diff(np.concatenate([[0], o, [0]]))
        out = []
        for a, b in zip(np.nonzero(e == 1)[0], np.nonzero(e == -1)[0]):
            if (b - a) * self.step >= least:
                out.append((float((a + start) % self.m * self.step), float((b - 1 + start) % self.m * self.step)))
        return out

    def _limits(self):
        """How fast it may be taken, by its bends, in fives of km/h; no board for less than 90 m."""
        v = np.minimum(np.sqrt(LATERAL / np.maximum(np.abs(self.bend), 1e-5)) / KMH, self.look["speed"])
        k = int(50 / self.step)
        tight = v.copy()
        for j in range(1, k + 1):
            tight = np.minimum(tight, np.minimum(np.roll(v, j), np.roll(v, -j)))
        tight = np.floor(tight / 10 + 1e-6) * 10
        for _ in range(4):                                          # a short fast stretch isn't worth a board
            for a, b in self._runs_of(tight):
                if self._way(a, b) * self.step < 150:
                    near = min(tight[(a - 1) % self.m], tight[(b + 1) % self.m])
                    i = np.arange(a, a + self._way(a, b) + 1) % self.m
                    if near < tight[a]:
                        tight[i] = near
        self.limit = tight * KMH

    def _runs_of(self, v):
        cut = np.nonzero(v != np.roll(v, 1))[0]
        return [(int(a), int((b - 1) % self.m)) for a, b in zip(cut, np.roll(cut, -1))] if len(cut) > 1 else []

    def _way(self, a, b):
        """How far on from a to b round the ring, in whatever a and b are (metres, or points if whole numbers)."""
        return (b - a) % (self.m if isinstance(a, (int, np.integer)) else self.length)

    def _to(self, a, b):
        return (b - a) % self.length

    def _about(self):
        """How far the heading turns, once round."""
        return TAU * round((self.yaw[-1] - self.yaw[0]) / TAU)

    # -- the roads

    def _slice(self, a, b, off=None):
        """Points of the ring from a on to b, moved off to the left by off(share of the way)."""
        n = max(3, int(self._to(a, b) / STEP) + 1)
        t = np.linspace(0, 1, n)
        u = ((a + t * self._to(a, b)) / self.step)
        i = np.arange(self.m + 1)
        wrap = lambda v: np.interp(u % self.m, i, np.append(v, v[0]))  # noqa: E731
        x, z, y = wrap(self.xz[:, 0]), wrap(self.xz[:, 1]), wrap(self.y)
        yaw = np.interp(u % self.m, i, np.append(self.yaw, self.yaw[0] + self._about()))
        lim = self.limit[(u + 0.5).astype(int) % self.m]
        if off is not None:
            o = off(t * self._to(a, b))
            x, z = x + np.cos(yaw) * o, z - np.sin(yaw) * o
        return np.stack([x, y, z], 1), yaw, lim

    def _road(self, name, kind, a, b, off=None, limit=None):
        P, yaw, lim = self._slice(a, b, off)
        r = self.roads[name] = Road(name, kind, P, None if off is not None else yaw,
                                    np.full(len(P), limit * KMH) if limit else lim)
        r.s0 = a % self.length
        return r

    def _join(self, name, stem, through, branch, hand=False):
        p = self.points[name] = Points(name, stem, through, branch, hand)
        for leg in (stem, through, branch):
            self.ends[leg] = p
        return p

    def _build(self, rng):
        first, last = list(FIRST), list(LAST)
        rng.shuffle(first)
        rng.shuffle(last)

        def called():
            a = first.pop()
            b = next(q for q in last if q[0] != a[-1])
            last.remove(b)
            return a + b
        sites = self.plan["sites"] or [{}] * len(self.kinds)
        L = self.length
        cuts = []                                                   # (s, what) all round the ring where roads end
        kinds = [q["works"] for q in sites if q.get("kind") == "works"] or list(self.look["works"])
        for k, (kind, s) in enumerate(zip(self.kinds, self.sites)):
            own = sites[k].get("name")
            if kind == "station":
                n = len(self.stations)
                self.stations.append(dict(name=own or called(), s=s, main=f"st{n}", loop=f"loop{n}",
                                          number=n, mark=THROAT + MARK, starter=THROAT + STARTER))
                cuts += [((s - THROAT) % L, ("in", n)), ((s + THROAT) % L, ("out", n))]
            elif kind == "works":
                n = len(self.works)
                goods, what = GOODS[kinds[n]]
                self.works.append(dict(name=own or f"{first.pop()} {WORKS[kinds[n]]}", kind=kinds[n], s=s,
                                       siding=f"siding{n}", points=f"works{n}", car=goods, goods=what, number=n))
                cuts += [((s + 80) % L, ("works", n))]
            else:
                self.yard = dict(name=own or f"{first.pop()} Yard", s=s)
        cuts.sort()
        names = []
        for k, (s, what) in enumerate(cuts):                        # the road from this cut on to the next
            nxt = cuts[(k + 1) % len(cuts)]
            name = f"st{what[1]}" if what[0] == "in" else f"run{k}"
            self._road(name, "station" if what[0] == "in" else "main", s, nxt[0])
            names.append(name)
        for k, (s, (what, n)) in enumerate(cuts):
            here, back = names[k], names[k - 1]
            if what == "in":
                w = self._to(s, s + 2 * THROAT)
                off = lambda d, w=w: GAP * _ease(np.minimum(d, w - d) / 46.0)  # noqa: E731
                self._road(f"loop{n}", "loop", s, s + 2 * THROAT, off, 40)
                self._join(f"in{n}", (back, 1), (here, 0), (f"loop{n}", 0))
            elif what == "out":
                self._join(f"out{n}", (here, 0), (back, 1), (f"loop{n}", 1))
                self.stations[n]["leaves"] = here
            else:
                w = 172.0
                self._road(f"siding{n}", "siding", s - w, s, lambda d, w=w: -(GAP + 0.6) * _ease((w - d) / 58.0), 25)
                self._join(f"works{n}", (here, 0), (back, 1), (f"siding{n}", 1), hand=True)
        for st in self.stations:                                    # the next station on, and the roads to it
            name, via = st["leaves"], []
            while self.roads[name].kind == "main":
                via.append(name)
                name = self._next(name, 1)[0]
            st["via"], st["next"] = via, next(q["number"] for q in self.stations if q["main"] == name)
        if self.yard:
            self._yard()
        self.ring = Road("ring", "main", np.vstack([np.stack([self.xz[:, 0], self.y, self.xz[:, 1]], 1),
                                                    [[self.xz[0, 0], self.y[0], self.xz[0, 1]]]]),
                         np.append(self.yaw, self.yaw[0] + self._about()),
                         np.append(self.limit, self.limit[0]))
        self.crossings = [(self.stations[k]["s"] - THROAT - 32) % L for k in (1, 3)
                          if k < len(self.stations)]

    SHORT = 7.95                                                    # an open wagon

    def _yard(self):
        """Three roads that end at buffers and a headshunt, beside the line: somewhere to put wagons in order."""
        s, W = self.yard["s"], self.SHORT
        top = s + 96.0                                              # the first points, with the headshunt beyond
        lead, near = 34.0, 9.0
        head = 9.95 + 3 * W + 4.5
        self._road("head", "shunt", top, top + head, lambda d: np.full_like(d, -near), 25)
        a = lead + 5 * W + 4.0
        self._road("roadA", "yard", top - a, top, lambda d: np.full_like(d, -near), 25)
        second = top - 24.0
        self._road("neck", "shunt", second, top, lambda d: -near - 3.2 * _ease((24.0 - d) / 24.0), 25)
        b = lead + 3 * W + 4.0
        self._road("roadB", "yard", second - b, second, lambda d: -near - 3.2 - 1.6 * _ease((b - d) / lead), 25)
        self._road("roadC", "yard", second - b, second, lambda d: -near - 3.2 - 6.4 * _ease((b - d) / lead), 25)
        self._join("yard1", ("head", 0), ("roadA", 1), ("neck", 1), hand=True)
        self._join("yard2", ("neck", 0), ("roadB", 1), ("roadC", 1), hand=True)
        self.yard.update(roads=("roadA", "roadB", "roadC"), points=("yard1", "yard2"), holds=(5, 3, 3), head=3)

    # -- the ground

    def _grid(self, H, x, z):
        u, v = (np.asarray(x) - self.x0) / CELL, (np.asarray(z) - self.z0) / CELL
        u, v = np.clip(u, 0, self.nx - 1.001), np.clip(v, 0, self.nz - 1.001)
        i, j = u.astype(int), v.astype(int)
        s, t = u - i, v - j
        return (H[j, i] * (1 - s) + H[j, i + 1] * s) * (1 - t) + (H[j + 1, i] * (1 - s) + H[j + 1, i + 1] * s) * t

    def height(self, x, z):
        """The ground's height."""
        return self._grid(self.H, x, z) if np.ndim(x) else float(self._grid(self.H, x, z))

    def _carve(self):
        """Cuttings and banks: the land made to meet the line, but not where it's on a bridge or in a tunnel."""
        n = self.nx
        near, level = np.full((n, n), 1e9), np.zeros((n, n))
        what = np.zeros((n, n), np.int8)                            # 1 under a bridge, 2 over a tunnel
        kind = np.zeros(self.m, np.int8)
        for k, runs in ((1, [(b["s0"], b["s1"]) for b in self.bridges]), (2, self.tunnels)):
            for a, b in runs:
                i = np.arange(int(a / self.step), int(a / self.step) + int(self._to(a, b) / self.step) + 1) % self.m
                kind[i] = k
        P = [(self.xz[i, 0], self.y[i], self.xz[i, 1], kind[i]) for i in range(0, self.m, 2)]
        for r in self.roads.values():
            if r.kind not in ("main", "station"):
                P += [(x, y, z, 0) for x, y, z in r.P[::2]]
        w = 9
        for x, y, z, k in P:
            i, j = int((x - self.x0) / CELL), int((z - self.z0) / CELL)
            a, b, c, d = max(0, i - w), min(n, i + w + 1), max(0, j - w), min(n, j + w + 1)
            gx, gz = self.x0 + np.arange(a, b) * CELL - x, self.z0 + np.arange(c, d) * CELL - z
            q = np.hypot(gx[None, :], gz[:, None])
            better = q < near[c:d, a:b]
            near[c:d, a:b][better] = q[better]
            level[c:d, a:b][better], what[c:d, a:b][better] = y, k
        H = self.H
        bed = level - 0.12
        k = _smooth((near - 12.5) / 40.0)
        cut = np.where(near < 60, bed * (1 - k) + H * k, H)
        over = np.maximum(H, level + 8.0 * (near < 24))
        under = np.minimum(H, level - 3.4)
        self.H = np.where(what == 1, np.where(near < 30, under, H), np.where(what == 2, over, cut))
        self.near = near                                            # how far each is from a track (to 60 m or so)

    def _boards(self):
        """Speed boards where the limit changes, and whistle boards before level crossings."""
        v = np.round(self.limit / KMH).astype(int)
        self.boards = [(float(i * self.step), int(v[i])) for i in np.nonzero(v != np.roll(v, 1))[0]]

    # -- getting about

    def _next(self, road, end):
        """The (road, end) that this end of a road leads on to, or None at a buffer stop."""
        p = self.ends.get((road, end))
        if p is None:
            return None
        return p.legs[p.set] if (road, end) == p.stem else p.stem

    def walk(self, pos, d, push=False):
        """(place, what was left over at a buffer stop): d metres on from a place, or back if less than 0. push: what
        goes there springs points it meets from behind."""
        if d < 0:
            (r, s, k), left = self.walk((pos[0], pos[1], -pos[2]), -d, push)
            return (r, s, -k), left
        r, s, k = pos
        while True:
            L = self.roads[r].length
            room = L - s if k > 0 else s
            if d <= room:
                return (r, s + k * d, k), 0.0
            d -= room
            end = 1 if k > 0 else 0
            nxt = self._next(r, end)
            if nxt is None:
                return (r, L if k > 0 else 0.0, k), d
            if push:
                p = self.ends[(r, end)]
                if (r, end) != p.stem:
                    p.set = p.legs.index((r, end))
            r, e = nxt
            s, k = (0.0, 1) if e == 0 else (self.roads[r].length, -1)

    def spans(self, pos, length):
        """The stretches [(road, from, to)] that a rake with its front at pos stands on."""
        r, s, k = pos[0], pos[1], -pos[2]
        out = []
        while True:
            L = self.roads[r].length
            room = L - s if k > 0 else s
            go = min(room, length)
            out.append((r, min(s, s + k * go), max(s, s + k * go)))
            length -= go
            if length <= 1e-9:
                return out
            nxt = self._next(r, 1 if k > 0 else 0)
            if nxt is None:
                return out
            r, e = nxt
            s, k = (0.0, 1) if e == 0 else (self.roads[r].length, -1)

    def roads_ahead(self, pos, far):
        """(road, k, where it starts from you, s you meet it at) for each road ahead, as the points are set."""
        r, s, k = pos
        gone = 0.0
        while gone < far:
            yield r, k, gone, s
            gone += self.roads[r].length - s if k > 0 else s
            nxt = self._next(r, 1 if k > 0 else 0)
            if nxt is None:
                return
            r, e = nxt
            s, k = (0.0, 1) if e == 0 else (self.roads[r].length, -1)

    def reach(self, pos, road, s, far=7000.0):
        """How far on it is to a place on a road, as the points are set; None if you'd not come to it."""
        for r, k, gone, at in self.roads_ahead(pos, far):
            if r == road and (s - at) * k >= -1e-6:
                return gone + (s - at) * k
        return None

    def end_ahead(self, pos, far=2000.0):
        """How far on the rails end at a buffer stop, or None."""
        for r, k, gone, at in self.roads_ahead(pos, far):
            L = self.roads[r].length
            if self._next(r, 1 if k > 0 else 0) is None:
                return gone + (L - at if k > 0 else at)
        return None

    def points_ahead(self, pos, far=400.0):
        """The next hand-worked points ahead that you'd come to from the stem: (Points, how far) or None."""
        for r, k, gone, at in self.roads_ahead(pos, far):
            end = 1 if k > 0 else 0
            p = self.ends.get((r, end))
            d = gone + (self.roads[r].length - at if k > 0 else at)
            if p is not None and p.hand and p.stem == (r, end) and d < far:
                return p, d
        return None

    def where(self, pos):
        """(x, ground, z, heading) of a place, the heading the way it faces."""
        r = self.roads[pos[0]]
        return (*r.at(pos[1]), r.heading(pos[1]) + (0.0 if pos[2] > 0 else math.pi))

    def round(self, pos):
        """How far round the ring a place is, in metres."""
        return (self.roads[pos[0]].s0 + pos[1]) % self.length

    def place(self, rake):
        """Where each of a rake's cars is: [(car, x, ground, z, heading, pitch)], the way the car itself faces."""
        out, back = [], 0.0
        for c in rake.cars:
            a = self.walk(rake.pos, -(back + c.length * 0.18))[0]
            b = self.walk(rake.pos, -(back + c.length * 0.82))[0]
            back += c.length
            p, q = self.roads[a[0]].at(a[1]), self.roads[b[0]].at(b[1])
            dx, dy, dz = p[0] - q[0], p[1] - q[1], p[2] - q[2]
            yaw, pitch = math.atan2(dx, dz), math.atan2(dy, math.hypot(dx, dz))
            if c.flip:
                yaw, pitch = yaw + math.pi, -pitch
            out.append((c, (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (p[2] + q[2]) / 2, yaw, pitch))
        return out

    # -- what stands beside it

    def beside(self, s, off=0.0):
        """(x, ground under the track, z, heading) of a place so far round the ring and so far to its left."""
        s %= self.length
        x, y, z = self.ring.at(s)
        h = self.ring.heading(s)
        return x + math.cos(h) * off, y, z - math.sin(h) * off, h

    def scenery(self, trees=1500):
        """What's to be seen from the train. places [(asset, variant, seed, x, y, z, turn, parameters)]: stations,
        works, villages and the yard; plants {(asset, variant, seed): [(x, y, z, turn, scale)]}; poles, beasts and
        folk [(x, y, z, turn)] (folk are on the platforms, with their station's number after); fields (see _fields)."""
        rng = random.Random(f"scenery {self.seed} {self.theme}")
        look, places, taken = SCENES[self.theme], [], []

        def put(asset, variant, s, off, turn=0.0, y=0.0, lie=False, seed=1, **kw):
            x, ground, z, h = self.beside(s, off)
            if lie:
                a, b = math.cos(h + turn), math.sin(h + turn)
                ground = min(self.height(x + i * a + j * b, z - i * b + j * a) for i in (-4, 0, 4) for j in (-4, 0, 4))
                taken.append((x, z, 10.0))
            places.append((asset, variant, seed, x, ground + y, z, h + turn, kw))
        folk, up = [], 1.2
        for st in self.stations:
            s, n = st["s"], st["number"]
            put("railway/station", "platform", s + PLATFORM / 2, 0.0, math.pi, length=PLATFORM)
            put("railway/station", "platform", s - PLATFORM / 2, GAP, length=PLATFORM)
            put("railway/station", "canopy", s + 30, 0.0, math.pi, length=44.0)
            put("railway/station", "canopy", s - 12, GAP, length=24.0)
            put("railway/station", "footbridge", s - 34, GAP / 2, length=12.0)
            put("railway/station", "station_house", s + 8, -10.4, math.pi / 2, seed=n + 1)
            put("railway/station", "signal_box", s + THROAT - 26, -8.0, math.pi / 2)
            put("railway/station", "water_tower", s + 70, -6.5, 0.0)
            for u, what in ((-46, "bench"), (-20, "bench"), (2, "platform_clock"), (20, "bench"), (26, "luggage_cart")):
                put("railway/prop", what, s + u, -4.3, math.pi / 2, up, seed=n)
                put("railway/prop", "bench" if what == "luggage_cart" else what, s - u, GAP + 4.3, -math.pi / 2, up)
            for u in range(-50, 51, 20):
                put("railway/prop", "lamp_post", s + u, -5.0, 0.0, up)
                put("railway/prop", "lamp_post", s + u, GAP + 5.0, 0.0, up)
            for _ in range(7):
                x, y, z, h = self.beside(s + rng.uniform(-16, 40), -rng.uniform(2.7, 4.2))
                folk.append((x, y + up, z, h + math.pi / 2 + rng.uniform(-0.7, 0.7), n))
            for k in range(10):                                     # the village, on the outside
                u, off = -108 + 24 * k + rng.uniform(-4, 4), -rng.uniform(27, 34) - 24 * (k % 2)
                if abs(u - 8) > 14 or off < -40:
                    a, v = look["marks"][n % 2] if k == 5 else rng.choice(look["houses"])
                    put(a, v, s + u, off - (8 if k == 5 else 0), math.pi / 2 + rng.choice((0, 0, 0.12, -0.15)),
                        lie=True, seed=rng.randrange(4))
        for W in self.works:
            for a, v, u, off, turn in YARDS[W["kind"]]:
                put(a, v, W["s"] + u, -GAP - 0.6 - off, turn * math.pi, lie=off > 10)
            put("railway/prop", "lamp_post", W["s"] - 40, -9.0)
            put("railway/prop", "sleeper_stack", W["s"] + 40, -9.0)
        if self.yard:
            s = self.yard["s"]
            put("railway/station", "engine_shed", s + 60, -30.0, 0.0, lie=True, length=24.0)
            put("railway/station", "signal_box", s + 104, -20.0, math.pi / 2)
            put("railway/station", "water_tower", s + 100, 6.0)
            for u, what in ((-20, "coal_pile"), (-6, "coal_pile"), (12, "sleeper_stack"), (30, "rail_stack")):
                put("railway/prop", what, s + u, -25.0, seed=int(u) % 5)
            for u in (-50, 0, 50, 110):
                put("railway/prop", "lamp_post", s + u, -5.0)
        busy = [(q - 145, q + 145) for q in self.sites] + \
            [(a - 12, b + 12) for a, b in self.tunnels + [(q["s0"], q["s1"]) for q in self.bridges]]
        free = lambda q: all(self._to(a, q) > self._to(a, b) for a, b in busy)  # noqa: E731
        poles = [self.beside(q, -4.4) for q in np.arange(0, self.length, 48.0) if free(q)]
        beasts = []
        while len(beasts) < 44:
            q, off = rng.uniform(0, self.length), rng.choice((-1, 1)) * rng.uniform(17, 46)
            if free(q):
                for _ in range(rng.randrange(3, 7)):
                    x, _, z, h = self.beside(q + rng.uniform(-9, 9), off + rng.uniform(-7, 7))
                    if self.height(x, z) > 0.8 and self.clearance(x, z) > 9:
                        beasts.append((x, self.height(x, z), z, rng.uniform(0, TAU)))
        plants = {}
        for what, count in (("trees", int(trees * look["dense"])), ("low", int(trees * 0.45 * look["dense"]))):
            names = [q[:2] for q in look[what]]
            weights = [q[2] for q in look[what]]
            made = tries = 0
            while made < count and tries < count * 12:              # in clumps, thinning out from the line
                tries += 1
                q = rng.uniform(0, self.length)
                off = (11 + rng.expovariate(1 / (55 if what == "trees" else 22))) * rng.choice((-1, 1))
                cx, _, cz, _ = self.beside(q, off)
                kind = rng.choices(names, weights)[0]
                for _ in range(rng.randrange(2, 8) if what == "trees" else rng.randrange(1, 4)):
                    x, z = cx + rng.gauss(0, 9), cz + rng.gauss(0, 9)
                    y = self.height(x, z)
                    if y < 0.7 or self.clearance(x, z) < (10.0 if what == "trees" else 6.5) or \
                            any((x - a) ** 2 + (z - b) ** 2 < c * c for a, b, c in taken) or self._in_town(x, z):
                        continue
                    key = (*kind, rng.randrange(2))
                    plants.setdefault(key, []).append((x, y - 0.15, z, rng.uniform(0, TAU), rng.uniform(0.8, 1.35)))
                    made += 1
        fields = self._fields(taken, busy)
        clear = lambda x, z: not any(self._on_field(f, x, z, 5.0) for f in fields)  # noqa: E731
        plants = {k: q for k, q in ((k, [p for p in v if clear(p[0], p[2])]) for k, v in plants.items()) if q}
        beasts = [p for p in beasts if clear(p[0], p[2])]
        return dict(places=places, plants=plants, poles=poles, beasts=beasts, folk=folk, fields=fields)

    @staticmethod
    def _on_field(f, x, z, edge=0.0):
        """Whether a place is in a field, or within edge metres of it."""
        c, s = math.cos(f["turn"]), math.sin(f["turn"])
        dx, dz = x - f["x"], z - f["z"]
        return abs(dx * c - dz * s) < f["w"] / 2 + edge and abs(dx * s + dz * c) < f["l"] / 2 + edge

    def _fields(self, taken, busy, most=9):
        """The farmland beside the line, where the ground is gentle: [{"x", "z", "turn", "w" (across the rows), "l"
        (along them), "work" (one of FARMING), "worked" (the share of its width that's done), "seed", "gear" [(what,
        x, y, z, turn)]}]. what is an asset's (id, variant), or a tractor and what it pulls. With its own dice."""
        rng = random.Random(f"fields {self.seed} {self.theme}")
        out, tries = [], 0
        while len(out) < most and tries < 1600 and self.theme in FARMED:
            tries += 1
            w, l = rng.uniform(44, 64), rng.uniform(60, 92)  # noqa: E741
            q, side = rng.uniform(0, self.length), rng.choice((-1, 1))
            x, _, z, h = self.beside(q, side * (w / 2 + rng.uniform(15, 40)))
            if any(self._to(a, q) < self._to(a, b) for a, b in busy):
                continue
            f = {"x": x, "z": z, "turn": h, "w": w, "l": l, "seed": rng.randrange(1000)}
            c, sn = math.cos(h), math.sin(h)
            spots = [(x + u * w * c + v * l * sn, z - u * w * sn + v * l * c)
                     for u in (-0.5, -0.25, 0, 0.25, 0.5) for v in (-0.5, -0.25, 0, 0.25, 0.5)]
            tall = [self.height(*p) for p in spots]
            if min(tall) < 1.2 or max(tall) - min(tall) > 0.11 * max(w, l) or \
                    any(self.clearance(*p) < 11 or self._in_town(*p) for p in spots) or \
                    any(self._on_field(f, a, b, r) for a, b, r in taken) or \
                    any(math.dist((x, z), (g["x"], g["z"])) < (l + g["l"]) * 0.62 for g in out):
                continue
            f["work"] = tuple(FARMING)[(len(out) + self.seed) % len(FARMING)]
            f["worked"] = rng.uniform(0.3, 0.7)
            f["gear"] = []

            def put(what, u, v, turn=0.0):
                a, b = x + u * c + v * sn, z - u * sn + v * c
                f["gear"].append((what, a, self.height(a, b), b, h + turn))
            edge, v = (f["worked"] - 0.5) * w, rng.uniform(-0.25, 0.2) * l
            if f["work"] == "harvest":                              # the combine's just inside what's standing
                put(("farming/harvester", "combine"), edge - 1.6, v)
                put((rng.choice(("utility", "row_crop")), "farming/trailer:chaser_bin"), edge - 8.5, v + 1.0)
            elif f["work"] == "plough":
                put((rng.choice(("articulated", "crawler")), "farming/implement:plough"), edge - 1.2, v)
            elif f["work"] == "hay":
                put((rng.choice(("utility", "loader")), "farming/implement:round_baler"), edge - 2.0, v)
                for k in range(11):
                    put(("farming/produce", "round_bale"), -w / 2 + 5 + (k % 3) * max(6.0, edge + w / 2 - 14) / 2,
                        -l / 2 + 7 + (k // 3) * l / 4.4 + rng.uniform(-2, 2), rng.uniform(-0.3, 0.3))
            else:
                put(("classic", "farming/implement:seed_drill"), edge - 1.8, v)
            out.append(f)
        return out

    def clearance(self, x, z):
        """About how far a place is from the nearest track (60 m or more: a long way)."""
        i, j = int((x - self.x0) / CELL + 0.5), int((z - self.z0) / CELL + 0.5)
        return float(self.near[j, i]) if 0 <= i < self.nx and 0 <= j < self.nz else 1e9

    def _in_town(self, x, z):
        """Whether it's in a station's yard or a works'."""
        for s, out in [(st["s"], 24.0) for st in self.stations] + [(W["s"], 32.0) for W in self.works] + \
                ([(self.yard["s"], 36.0)] if self.yard else []):
            cx, _, cz, h = self.beside(s)
            u = (x - cx) * math.sin(h) + (z - cz) * math.cos(h)
            o = (x - cx) * math.cos(h) - (z - cz) * math.sin(h)
            if abs(u) < 125 and -out < o < 16:
                return True
        return False


# --------------------------------------------------------------------------- engines and stock

class Engine:
    """An engine for sale. asset, variant, tender: its models; power kW, pull kN at a stand; steam: whether it has a
    fire; top m/s."""

    def __init__(self, name, title, variant, length, mass, power, pull, top, price, note, steam=False, tender=False):
        self.name, self.title, self.variant, self.length, self.mass = name, title, variant, length, mass
        self.power, self.pull, self.top, self.price, self.note = power, pull, top, price, note
        self.steam, self.tender = steam, tender

    def cars(self, livery=None, seed=1):
        kw = {"livery": livery} if livery else {}
        out = [Car("railway/loco", self.variant, seed, self.length, self.mass, self, **kw)]
        if self.tender:
            out.append(Car("railway/loco", "tender", seed, 8.35, 40.0, **kw))
        return out


ENGINES = {e.name: e for e in (
    Engine("tank", "Tank engine", "steam_tank", 9.55, 48.0, 620, 92, 20.0, 0,
           "Small, willing, and as happy backwards as forwards.", steam=True),
    Engine("shunter", "Diesel shunter", "diesel_shunter", 9.95, 46.0, 480, 130, 13.0, 260,
           "Slow, but it will pull a house down.", ),
    Engine("express", "Express engine", "steam_express", 11.65, 86.0, 1750, 145, 38.0, 700,
           "Tall wheels and a long stride. It wants a clear road.", steam=True, tender=True),
    Engine("diesel", "Main line diesel", "diesel_mainline", 19.15, 105.0, 2100, 230, 36.0, 1400,
           "Turn a key and go, whatever you hang behind it."))}
LIVERIES = ("loco_green", "loco_black", "loco_red", "loco_blue", "loco_maroon")
STOCK = {"coach": (16.15, 32.0, 32.0), "carriage": (21.05, 36.0, 36.0), "boxcar": (13.15, 18.0, 44.0),
         "open_wagon": (7.95, 9.0, 24.0), "flatcar": (14.05, 16.0, 46.0), "log_car": (14.05, 16.0, 44.0),
         "tanker": (11.95, 17.0, 50.0), "hopper": (10.95, 15.0, 48.0), "brake_van": (8.55, 18.0, 18.0)}


def stock(variant, load=1.0, seed=0, tag=None, **params):
    """A carriage or a wagon, so full."""
    length, empty, full = STOCK[variant]
    if variant not in ("coach", "carriage", "brake_van"):
        params["load"] = load
    return Car("railway/car", variant, seed, length, empty + (full - empty) * load, tag=tag, **params)


# --------------------------------------------------------------------------- duties

DUTIES = {
    "local": dict(title="Stopping train", note="Call at every station, on time and gently."),
    "express": dict(title="Express", note="Two stops and no dawdling."),
    "goods": dict(title="Goods train", note="Fetch wagons from one siding and leave them in another."),
    "sort": dict(title="Yard work", note="Put the wagons in order. It's harder than it looks."),
    "free": dict(title="Out for a run", note="No timetable. The line's yours.")}


class Duty:
    """A piece of work: kind, start (a station's number), stops [station numbers], cars (what's behind the engine),
    due [seconds from the start for each stop], fetch and leave (works), wagons, want (the order for a sort), pay."""

    def __init__(self, kind, **kw):
        self.kind = kind
        self.start, self.stops, self.due, self.cars, self.pay = 0, [], [], [], 0
        self.fetch = self.leave = None
        self.wagons, self.want, self._plan = [], [], None
        self.hour, self.weather, self.crossing = 10.0, "clear", True
        self.title, self.text = DUTIES[kind]["title"], ""
        self.__dict__.update(kw)

    def plan(self):
        """A sort's shortest way, as sort_plan gives it: worked out when it's first asked for (a second or so), and
        None for the longest ones."""
        if self._plan is None and self.kind == "sort" and len(self.wagons) < 7:
            self._plan = sort_plan(self.sides, self.holds, self.head, self.want)
        return self._plan

    @property
    def par(self):
        """The fewest couplings and uncouplings a sort can be done in, or None."""
        return (self.plan() or (None,))[0]


def run_time(line, mass, engine, frm, to):
    """About how long a good run takes from a stand at one place round the ring to a stand at another."""
    n = max(4, int(line._to(frm, to) / 10))
    i = ((frm + np.arange(n) * 10.0) / line.step).astype(int) % line.m
    v = np.minimum(line.limit[i], engine.top) * 0.95
    v[0] = v[-1] = 1.0
    for k in range(1, n):
        pull = min(engine.pull * 0.8, engine.power / max(1.0, v[k - 1])) / mass - 0.03 - 9.8 * line.grade[i[k]]
        v[k] = min(v[k], math.sqrt(v[k - 1] ** 2 + 20 * max(0.02, pull)))
    for k in range(n - 2, -1, -1):
        v[k] = min(v[k], math.sqrt(v[k + 1] ** 2 + 20 * 0.42))
    return float((10.0 / v).sum())


def most_wagons(line, fetch, leave):
    """How many of a works' wagons there's room for at both ends of a goods train's work."""
    room = min(line.roads[line.works[k]["siding"]].length for k in (fetch, leave)) - 98.0
    return max(1, int(room / STOCK[line.works[fetch]["car"]][0]))


def duty(line, kind, seed=0, engine="tank", **own):
    """A duty made up for a line. own: what it's told to be instead, any of start (a station's number), hour, weather,
    crossing (whether there's to be a train to wait for), cars (how many coaches), stops (stations' numbers) for a
    train that calls, fetch and leave (works' numbers) and wagons (how many) for goods, and for a sort sides (the three
    roads, each a list of wagons' numbers from the points inward) and want (the first road, as it's to be)."""
    rng = random.Random(f"duty {line.seed} {line.theme} {kind} {seed}")
    E = ENGINES[engine]
    hours = (6.5, 8.0, 10.0, 12.0, 14.5, 17.0, 18.5, 21.5)
    d = Duty(kind, weather=rng.choice(line.look["weather"]), hour=rng.choice(hours),
             start=rng.randrange(len(line.stations)), crossing=rng.random() < 0.7)
    d.__dict__.update({k: own[k] for k in ("weather", "hour", "start", "crossing") if own.get(k) is not None})
    n = len(line.stations)
    name = lambda k: line.stations[k]["name"]  # noqa: E731
    mass = sum(c.mass for c in E.cars())
    if kind in ("local", "express"):
        look = "carriage" if engine == "diesel" else "coach"
        room = PLATFORM - 14 - sum(c.length for c in E.cars())
        most = int(room / STOCK[look][0])
        cars = min(most, rng.choice((2, 3)) if kind == "local" else rng.choice((3, 4)))
        cars = min(most, own.get("cars") or cars)
        paint = rng.randrange(50)
        d.cars = [stock(look, seed=paint) for _ in range(cars)]
        order = [(d.start + k) % n for k in range(1, n + 1)]
        d.stops = list(own.get("stops") or (order[:3] if kind == "local" else [order[1 % n], order[3 % n]]))
        t, at = 0.0, (line.stations[d.start]["s"] + MARK) % line.length
        mass += sum(c.mass for c in d.cars)
        for k in d.stops:
            to = (line.stations[k]["s"] + MARK) % line.length
            t += run_time(line, mass, E, at, to) * (1.04 if kind == "local" else 1.0) + 6
            d.due.append(round(t))
            t, at = t + 14, to
        d.pay = (46 if kind == "local" else 74) + 6 * cars
        calls = ", ".join(name(k) for k in d.stops[:-1]) + " and " * (len(d.stops) > 1) + name(d.stops[-1])
        many = f"{cars} {look}{'' if cars == 1 else 'es' if look == 'coach' else 's'}"
        d.text = f"From {name(d.start)}, calling at {calls}. {many}."
    elif kind == "goods":
        a, b = rng.sample(range(len(line.works)), 2)
        a = a if own.get("fetch") is None else own["fetch"]
        b = own["leave"] if own.get("leave") is not None else b if b != a else (a + 1) % len(line.works)
        d.fetch, d.leave = a, b
        W = line.works[a]
        k = max(2, int(rng.choice((36, 46, 54)) / STOCK[W["car"]][0]))
        k = min(own.get("wagons") or k, most_wagons(line, a, b))
        d.wagons = [stock(W["car"], 0.95, seed=rng.randrange(99)) for _ in range(k)]
        behind = lambda s: line._to(line.stations[s]["s"], W["s"])  # noqa: E731
        d.start = min(range(n), key=behind) if own.get("start") is None else d.start
        s = lambda w: (line.works[w]["s"] + 80) % line.length  # noqa: E731
        start = line.stations[d.start]["s"] + MARK
        d.due = [round(1.25 * run_time(line, mass, E, start, s(a)) + 75
                       + 1.3 * run_time(line, mass + sum(c.mass for c in d.wagons), E, s(a), s(b)) + 85)]
        d.pay = 60 + 9 * k
        d.text = f"Fetch {k} wagon{'s' * (k > 1)} of {W['goods']} from {W['name']} and leave " \
                 f"{'them' if k > 1 else 'it'} at {line.works[b]['name']}."
    elif kind == "sort":
        if not line.yard:
            raise ValueError("this line has no yard")
        level = min(2, seed % 3)
        sizes, count, take = ((3, 2, 2), 5, 3), ((4, 2, 2), 6, 4), ((5, 3, 3), 8, 5)
        holds, m, w = (sizes, count, take)[level]
        order = list(range(1, m + 1))
        while True:
            rng.shuffle(order)
            d.want = rng.sample(range(1, m + 1), w)
            if order[:w] != d.want:
                break
        d.holds, d.sides = holds, (tuple(order[:holds[0]]), tuple(order[holds[0]:]), ())
        if own.get("sides"):
            d.holds, d.sides = line.yard["holds"], tuple(tuple(q) for q in own["sides"])
            d.want, m = list(own["want"]), max(sum(d.sides, ()))
        d.wagons = [stock("open_wagon", (0.0, 0.5, 0.95)[t % 3], seed=t, tag=t) for t in range(1, m + 1)
                    if not own.get("sides") or t in sum(d.sides, ())]
        d.head = line.yard["head"]
        d.pay = (40, 64, 110)[level] if not own.get("sides") else 10 * len(d.wagons)
        d.text = f"Stand wagons {', '.join(map(str, d.want))} on the first road, in that order from the points."
    else:
        d.cars = [stock("coach", seed=seed) for _ in range(2 if own.get("cars") is None else own["cars"])]
        d.text = "Go where you like, for as long as you like."
    return d


def sort_plan(roads, holds, head, want, held=(), quick=False):
    """The least shunting that leaves the wanted wagons on the first road, in order from the points: (couplings and
    uncouplings, [("pull" or "push", road, how many)]), or None. roads: each one's wagons, from the points inward;
    holds: how many each has room for; head: how many go in the headshunt with the engine; held: wagons already on
    the engine, nearest first. quick finds a way soon, though not always the shortest."""
    start = (*(tuple(r) for r in roads), tuple(held))
    want = tuple(want)

    def left_to_do(state):
        if not quick:
            return 0
        road, m = state[0], 0                                       # how many are right already, from the buffers out
        while m < min(len(road), len(want)) and road[-1 - m] == want[-1 - m]:
            m += 1
        return 4 * (len(want) - m) + 3 * (len(road) - m)
    best, came, todo, n = {start: 0}, {start: None}, [(0, 0, start, 0)], 0
    while todo:
        _, _, state, cost = heapq.heappop(todo)
        if cost > best[state]:
            continue
        if state[0] == want:
            out = []
            while came[state] is not None:
                state, move = came[state]
                out.append(move)
            return cost, out[::-1]
        H = state[3]
        for a in range(3):
            road = state[a]
            moves = [("pull", k, road[k:], H + road[:k], 1 + (k < len(road)))
                     for k in range(1, min(head - len(H), len(road)) + 1)]
            moves += [("push", k, H[len(H) - k:] + road, H[:len(H) - k], 1 + bool(road))
                      for k in range(1, min(holds[a] - len(road), len(H)) + 1)]
            for what, k, left, H2, more in moves:
                new = (*state[:a], left, *state[a + 1:3], H2)
                if cost + more < best.get(new, 1 << 30):
                    best[new], came[new] = cost + more, (state, (what, a, k))
                    n += 1
                    heapq.heappush(todo, (cost + more + left_to_do(new), n, new, cost + more))
    return None


# --------------------------------------------------------------------------- a turn of duty

class Shift:
    """A duty being worked. you: your Rake; rakes: all of them; hour, weather, t (seconds gone).

    step(dt, handle) runs it; reverse() changes direction at a stand, doors() opens or shuts them, throw() the points
    ahead, uncouple(n) leaves the last n wagons (or all of them), whistle(), stoke() feeds the fire. pop_events()
    tells what happened. herds: whether there may be beasts on the line. to_dict() keeps one that's under way, for
    restore() on one made the same way."""

    herds = True

    def __init__(self, line, duty, engine="tank", livery=None, seed=0, traffic=1, fireman=True):
        self.line, self.duty = line, duty
        self.engine = ENGINES["shunter" if duty.kind == "sort" else engine]     # (the yard has its own)
        self.rng = random.Random(f"shift {line.seed} {duty.kind} {duty.start} {seed}")
        self.hour, self.weather, self.fireman = duty.hour, duty.weather, fireman
        self.t = self.held = 0.0
        self.handle, self.way = 0.0, 1                              # way: the reverser, 1 ahead and -1 back
        self.power, self.brake, self.slipping, self.emergency = 0.0, 0.0, 0.0, False
        self.fire, self.steam, self.blowing = 0.75, 0.95, False
        self.open, self.boarding, self.accel, self.push = False, 0.0, 0.0, 0.0
        self.events, self.stage, self.over, self.failed = [], 0, False, None
        self.calls, self.marks = [], {}                             # each stop as it went; what went wrong, how often
        self.over_t, self.rough_t, self.quiet, self.moves = 0.0, 0.0, 0.0, 0
        self.blown, self.beasts, self.shown = {}, None, None
        for p in line.points.values():
            p.set, p.blades = 0, 0.0
        cars = self.engine.cars(livery)
        self.rakes = []
        yard = duty.kind == "sort"
        if yard:
            pos = ("head", min(line.roads["head"].length - 3.0, 12.0 + sum(c.length for c in cars)), 1)
        else:
            st = line.stations[duty.start]
            pos = (st["main"], st["mark"], 1)
        self.you = Rake(cars + list(duty.cars), pos, "you")
        self.rakes.append(self.you)
        self.owner = [None] * len(line.stations)                    # who has each stretch (from a station to the next)
        self.asked = {}
        if yard:
            self._stand_yard()
        elif duty.kind == "goods":
            W = line.works[duty.fetch]
            far = BUFFER + 9 + sum(c.length for c in duty.wagons)
            self.rakes.append(Rake(list(duty.wagons), (W["siding"], far, 1)))
        elif duty.kind == "free":
            for W in line.works:
                w = [stock(W["car"], 0.95, seed=k) for k in range(3)]
                self.rakes.append(Rake(w, (W["siding"], BUFFER + 9 + sum(c.length for c in w), 1)))
        self.others = []
        if not yard:
            for k in range(traffic):
                self._other(k)

    def _stand_yard(self):
        by = {c.tag: c for c in self.duty.wagons}
        for road, tags in zip(self.line.yard["roads"], self.duty.sides):
            if tags:
                cars = [by[t] for t in tags]
                self.rakes.append(Rake(cars, (road, BUFFER + 1.0 + sum(c.length for c in cars), 1)))

    def _other(self, k):
        """A train that goes round the other way, standing in a loop to begin with."""
        n = len(self.line.stations)
        at = (self.duty.start + 2 + k) % n
        rng = self.rng
        E = ENGINES[rng.choice(("tank", "diesel", "express"))]
        cars = E.cars(None, seed=rng.randrange(20))
        if rng.random() < 0.5:
            v = "carriage" if E.name == "diesel" else "coach"
            seed = rng.randrange(20)
            cars += [stock(v, seed=seed) for _ in range(int((104 - sum(c.length for c in cars)) / STOCK[v][0]))][:4]
        else:
            room = 104 - sum(c.length for c in cars) - 8.55
            while room > 14.1:
                v = rng.choice(("boxcar", "open_wagon", "flatcar", "log_car", "tanker", "hopper"))
                cars.append(stock(v, rng.choice((0.0, 0.9)), seed=rng.randrange(99)))
                room -= cars[-1].length
            cars.append(stock("brake_van"))
        L = self.line.roads[f"loop{at}"].length
        r = Rake(cars, (f"loop{at}", L - THROAT - MARK, -1), f"other{k}")
        r.engine, r.station, r.wait, r.bound, r.think, r.pull = E, at, rng.uniform(4, 16), None, 0.0, 0.0
        self.rakes.append(r)
        self.others.append(r)

    KEPT = ("hour", "weather", "t", "held", "handle", "way", "power", "brake", "slipping", "emergency", "fire", "steam",
            "open", "boarding", "stage", "calls", "marks", "over_t", "rough_t", "moves", "beasts", "owner")

    def to_dict(self):
        """All that's changed since the start, as plain lists and dicts."""
        own = {id(c): k for k, c in enumerate(self.duty.wagons)}

        def car(c):
            if id(c) in own:
                return {"own": own[id(c)], "flip": c.flip}
            return dict(asset=c.asset, variant=c.variant, seed=c.seed, length=c.length, mass=c.mass, flip=c.flip,
                        engine=c.engine and c.engine.name, tag=c.tag, params=dict(c.params))

        def rake(r):
            d = dict(cars=[car(c) for c in r.cars], pos=list(r.pos), whose=r.whose, v=r.v, odo=r.odo)
            if r in self.others:
                d.update(engine=r.engine.name, station=r.station, wait=r.wait, bound=r.bound,
                         want=getattr(r, "want", 0))
            return d
        return dict({k: getattr(self, k) for k in self.KEPT}, rakes=[rake(r) for r in self.rakes],
                    points={p.name: p.set for p in self.line.points.values()}, asked=[list(k) for k in self.asked],
                    blown=[[k, t] for k, t in self.blown.items()])

    def restore(self, d):
        """Puts a shift just made for the same duty back to where to_dict() had it."""
        for k in self.KEPT:
            setattr(self, k, d[k])

        def car(c):
            if "own" in c:
                made = self.duty.wagons[c["own"]]
            else:
                made = Car(c["asset"], c["variant"], c["seed"], c["length"], c["mass"], ENGINES.get(c["engine"]),
                           c["tag"], **c["params"])
            made.flip = c["flip"]
            return made
        self.rakes, self.others = [], []
        for q in d["rakes"]:
            r = Rake([car(c) for c in q["cars"]], tuple(q["pos"]), q["whose"])
            r.v, r.odo = q["v"], q["odo"]
            self.rakes.append(r)
            if r.whose == "you":
                self.you = r
            elif r.whose:
                r.engine, r.station, r.wait, r.bound = ENGINES[q["engine"]], q["station"], q["wait"], q["bound"]
                r.think, r.pull, r.want = 0.0, 0.0, q["want"]
                self.others.append(r)
        for name, way in d["points"].items():
            p = self.line.points[name]
            p.set, p.blades = way, float(way)
        self.asked = {tuple(k): True for k in d["asked"]}
        self.blown = {k: t for k, t in d["blown"]}
        return self

    # -- what you do

    def pop_events(self):
        out, self.events = self.events, []
        return out

    def _say(self, *event):
        self.events.append(event)

    def _mark(self, what, n=1):
        self.marks[what] = self.marks.get(what, 0) + n

    def reverse(self):
        """Ahead or back; only at a stand."""
        if abs(self.you.v) < 0.1:
            self.way = -self.way
            self.power = 0.0
            self._say("reverser", self.way)
            return True
        return False

    def whistle(self):
        """Blows it: for a crossing ahead, or beasts on the line."""
        self._say("whistle")
        d = self._crossing()
        if d is not None and d[1] < 420:
            self.blown[d[0]] = self.t
        if self.beasts is not None and not self.beasts["gone"]:
            far = self.line.reach(self.you.pos, self.beasts["road"], self.beasts["s"], 600)
            if far is not None and far < 450:
                self.beasts["gone"] = 0.01
                self._say("scatter")

    def stoke(self):
        """A shovelful of coal on the fire: for a driver without a fireman."""
        if not self.engine.steam or self.fire > 0.97:
            return False
        self.fire = min(1.0, self.fire + 0.12)
        self._say("coal")
        return True

    def doors(self):
        """Opens them, if you've stopped right; shuts them again when everyone's aboard."""
        if self.open:
            if self.boarding > 0:
                return False
            self.open = False
            self._say("doors", False)
            return True
        k = self.at_platform()
        if k is None or abs(self.you.v) > 0.05 or not any(c.variant in ("coach", "carriage") for c in self.you.cars):
            return False
        self.open = True
        self.boarding = 7.0 + 1.6 * sum(c.variant in ("coach", "carriage") for c in self.you.cars)
        self._say("doors", True)
        if self.next_stop == k:
            self._called(k)
        return True

    def throw(self, points=None):
        """Changes hand-worked points: the ones ahead, or those named."""
        p = self.line.points[points] if points else (self.points_ahead() or (None,))[0]
        if p is None or not p.hand:
            return False
        if self._on(p):
            self._say("locked", p.name)
            return False
        p.set ^= 1
        self._say("points", p.name, p.set)
        return True

    def uncouple(self, n=None):
        """Leaves the last n vehicles behind (or everything but the engine) at a stand."""
        cars = self.you.cars
        own = sum(1 for c in cars if c.engine or c.variant == "tender")
        first = next(i for i, c in enumerate(cars) if c.engine)
        if abs(self.you.v) > 0.1 or len(cars) == own:
            return False
        behind, ahead = len(cars) - own - first, first
        if behind:
            n = min(behind, n or behind)
            keep, left = cars[:-n], cars[-n:]
            pos = self.line.walk(self.you.pos, -sum(c.length for c in keep) - 0.02)[0]
        else:
            n = min(ahead, n or ahead)
            left, keep = cars[:n], cars[n:]
            pos = self.you.pos
            self.you.pos = self.line.walk(pos, -sum(c.length for c in left) - 0.02)[0]
        self.you.cars = keep
        self.rakes.append(Rake(left, pos))
        self.moves += 1
        self._say("uncoupled", n)
        return True

    # -- what's what

    @property
    def next_stop(self):
        """The number of the station you're next due to stop at, or None."""
        return self.duty.stops[self.stage] if self.duty.kind in ("local", "express") \
            and self.stage < len(self.duty.stops) else None

    def leading(self):
        """The end of your train that goes first, facing the way it goes."""
        if self.way > 0:
            return self.you.pos
        r, s, k = self.line.walk(self.you.pos, -self.you.length)[0]
        return r, s, -k

    def points_ahead(self):
        return self.line.points_ahead(self.leading())

    def at_platform(self):
        """The number of the station you're standing right at, or None."""
        r, s, k = self.you.pos
        if k > 0 and self.line.roads[r].kind == "station":
            st = next(q for q in self.line.stations if q["main"] == r)
            if -9.0 <= s - st["mark"] <= 7.0:
                return st["number"]
        return None

    def _here(self):
        """The station whose main road your front is on, or None."""
        r, _, k = self.you.pos
        return next((q for q in self.line.stations if q["main"] == r), None) if k > 0 else None

    def to_stop(self):
        """How far on the mark is that you're to stop at next, or None."""
        k = self.next_stop
        if k is None:
            return None
        st = self.line.stations[k]
        r, s, _ = self.you.pos
        if r == st["main"] and s > st["mark"] and s < st["mark"] + 60:
            return st["mark"] - s
        return self.line.reach(self.you.pos, st["main"], st["mark"])

    def late(self):
        """How many seconds behind time you are (less than 0: early), at the next stop's due time."""
        d = self.duty
        k = min(self.stage, len(d.due) - 1)
        return self.t - self.held - d.due[k] if d.due else 0.0

    def signal(self):
        """(aspect, how far) of the next starting signal ahead: "clear" or "danger"; None if none is near."""
        r, s, k = self.you.pos
        if k < 0 or self.duty.kind == "sort":
            return None
        for name, kk, gone, at in self.line.roads_ahead(self.you.pos, 900):
            if kk > 0 and self.line.roads[name].kind == "station":
                st = next(q for q in self.line.stations if q["main"] == name)
                if at <= st["starter"]:
                    n = st["number"]
                    return ("clear" if self.owner[n] == "you" else "danger"), gone + st["starter"] - at, n
        return None

    def _crossing(self):
        """(which, how far) of the next level crossing ahead."""
        if self.you.pos[0] in ("head", "neck", "roadA", "roadB", "roadC") or self.line.roads[self.you.pos[0]].kind == \
                "siding":
            return None
        at = self.line.round(self.you.pos)
        return min(((k, self.line._to(at, s)) for k, s in enumerate(self.line.crossings)),
                   key=lambda q: q[1], default=None)

    def closed(self, k):
        """Whether a level crossing's booms should be down: something's near."""
        s = self.line.crossings[k]
        for r in self.rakes:
            if r.whose and self.line.roads[r.pos[0]].kind in ("main", "station", "loop"):
                a = self.line.round(r.pos)
                far = self.line._to(a, s) if r.pos[2] > 0 else self.line._to(s, a)
                past = self.line.length - far
                if far < 60 + 14 * abs(r.v) or past < r.length + 8:
                    return True
        return False

    def aspect(self, k, down=False):
        """What a station's starting signal shows: "clear" or "danger". down: the loop's, for the other way."""
        if down:
            sec = (k - 1) % len(self.owner)
            sec = next(q["number"] for q in self.line.stations if q["next"] == k)
            who = self.owner[sec]
            return "clear" if who and who != "you" and any(o.whose == who and o.station == k for o in self.others) \
                else "danger"
        return "clear" if self.owner[k] == "you" else "danger"

    def _on(self, p):
        """Whether something's standing on points."""
        for r in self.rakes:
            for road, a, b in self.line.spans(r.pos, r.length):
                L = self.line.roads[road].length
                for leg in (p.stem, *p.legs):
                    if leg[0] == road and (a < 0.6 if leg[1] == 0 else b > L - 0.6):
                        return True
        return False

    # -- as time goes by

    def step(self, dt, handle=None):
        """dt seconds on. handle: -1 full brake, 0 coasting, 1 full power (None: as it was)."""
        if handle is not None:
            self.handle = max(-1.0, min(1.0, handle))
        self.t += dt
        self.hour = (self.hour + dt / 240.0) % 24
        if self.over:
            self.handle = -1.0
        self._drive(dt)
        for o in self.others:
            self._traffic(o, dt)
        self._sections()
        for p in self.line.points.values():
            p.blades += max(-dt * 2.5, min(dt * 2.5, p.set - p.blades))
        self._watch(dt)
        self._progress(dt)

    def _drive(self, dt):
        """The engine, the brakes, the hills, and what's in the way."""
        y, E, line = self.you, self.engine, self.line
        want = max(0.0, self.handle) if not (self.open or self.emergency) else 0.0
        stop = 1.0 if self.emergency else max(0.0, -self.handle)
        self.power += max(-1.6 * dt, min(0.8 * dt, want - self.power))
        self.brake += max(-1.1 * dt, min(1.5 * dt, stop - self.brake))
        v, M = y.v, y.mass
        if E.steam:
            use = self.power * (0.25 + 0.75 * min(1.0, abs(v) / E.top))
            if self.fireman and self.fire < 0.72:
                self.fire = min(1.0, self.fire + 0.22)
                self._say("coal")
            self.fire = max(0.05, self.fire - dt * (0.005 + 0.013 * use))
            hot = 0.030 * min(1.0, self.fire / 0.6)
            self.steam = max(0.12, min(1.02, self.steam + dt * (hot - 0.031 * use - 0.004)))
            self.blowing = self.steam > 0.995 and self.power < 0.2
            self.steam = min(self.steam, 1.0)
        force = min(E.pull, E.power / max(1.5, abs(v))) * self.power
        if E.steam:
            force *= min(1.0, self.steam / 0.55)
        if abs(v) > E.top:
            force *= max(0.0, 1 - (abs(v) - E.top) / 1.5)
        grip = E.mass * 9.8 * {"rain": 0.21, "snow": 0.18}.get(self.weather, 0.29)
        if self.slipping > 0:
            force = min(force, grip * 0.45)
            self.slipping = max(0.0, self.slipping - dt) if self.power < 0.55 else self.slipping
        elif force > grip:
            self.slipping = 0.5
            self._say("slip")
            self._mark("slips")
        mid = line.walk(y.pos, -y.length / 2)[0]
        rr = line.roads[mid[0]]
        i = min(len(rr._p) - 2, max(0, int(mid[1] / rr.step)))
        slope = (rr._p[i + 1][1] - rr._p[i][1]) / rr.step * mid[2]
        a = (force * self.way) / M - 9.8 * slope
        hold = 0.95 if self.weather in ("clear", "cloud") else 0.76
        drag = 0.012 + 0.0006 * abs(v) + 0.006 * v * v / M + self.brake * hold
        if self.emergency:
            drag += 0.35
        new = v + a * dt
        new = 0.0 if abs(new) <= drag * dt else new - math.copysign(drag * dt, new)
        if v * new < 0:
            new = 0.0
        acc = (new - v) / dt if dt > 0 else 0.0
        self.push += (acc - self.push) * min(1.0, dt * 3.0)
        self.accel, y.v = acc, new
        if new:
            self._move(y, new * dt)
        if self.emergency and y.v == 0:
            self.emergency = False

    def _move(self, y, d):
        """Runs your train on, up to whatever it meets."""
        line = self.line
        front = y.pos if d > 0 else (lambda q: (q[0], q[1], -q[2]))(line.walk(y.pos, -y.length)[0])
        far = abs(d)
        hit, gap = self._ahead(y, front, far + 0.05)
        speed = abs(y.v)
        if hit is not None:
            far = max(0.0, min(far, gap))
        if d > 0:
            y.pos = line.walk(y.pos, far, push=True)[0]
        else:
            tail = line.walk(front, far, push=True)[0]
            y.pos = line.walk((tail[0], tail[1], -tail[2]), y.length)[0]
        y.odo += far if d > 0 else -far
        if hit is None:
            return
        if hit == "buffers":
            y.v = 0.0
            if speed > 3.2:
                self._fail("You hit the buffers.")
            elif speed > 0.25:
                self._say("bump", speed)
                self._mark("bumps", speed > 1.2)
            return
        if hit.whose or speed > 3.4:
            y.v = 0.0
            self._fail("You ran into " + ("another train." if hit.whose else "the wagons."))
            return
        self._couple(hit, d > 0, speed)

    def _ahead(self, y, front, far):
        """What's within far metres of the front: (a Rake or "buffers", how far), or (None, None)."""
        line, best = self.line, (None, None)
        end = line.end_ahead(front, far + BUFFER)
        if end is not None and end - BUFFER <= far:
            best = ("buffers", max(0.0, end - BUFFER))
        mine = list(line.roads_ahead(front, far + 0.5))
        for r in self.rakes:
            if r is y:
                continue
            for road, a, b in line.spans(r.pos, r.length):
                for name, k, gone, s in mine:
                    if name == road:
                        d = gone + ((a - s) if k > 0 else (s - b))
                        if -3.0 < d <= far and (best[1] is None or d < best[1]):
                            best = (r, max(0.0, d))
        return best

    def _couple(self, other, ahead, speed):
        """Your train and what it's come up against are one."""
        line, y = self.line, self.you
        near = y.pos if ahead else line.walk(y.pos, -y.length)[0]
        px, _, pz = line.roads[near[0]].at(near[1])
        tail = line.walk(other.pos, -other.length)[0]
        d_front = math.dist((px, pz), line.roads[other.pos[0]].at(other.pos[1])[::2])
        d_tail = math.dist((px, pz), line.roads[tail[0]].at(tail[1])[::2])
        if (d_tail < d_front) != ahead:                             # it faces the other way: turn it about
            other.cars.reverse()
            for c in other.cars:
                c.flip = not c.flip
            other.pos, tail = (tail[0], tail[1], -tail[2]), other.pos
        y.cars = other.cars + y.cars if ahead else y.cars + other.cars
        if ahead:
            y.pos = line.walk(y.pos, other.length)[0]
        y.v *= y.mass and (y.mass - other.mass) / y.mass
        self.rakes.remove(other)
        self.moves += 1
        if speed > 1.7:
            self._mark("bumps")
        self._say("coupled", len(other.cars), speed)

    def _fail(self, why):
        if not self.failed:
            self.failed, self.over = why, True
            self._say("crash", why)

    # -- the signalman, and other trains

    def _sections(self):
        """Who has each stretch of single line: one train at a time."""
        line, you = self.line, self.you
        if self.duty.kind == "sort":
            return
        on = {road for road, _, _ in line.spans(you.pos, you.length)}
        for st in line.stations:
            n = st["number"]
            if self.owner[n] == "you":                              # given up when all of you is in the next station
                nxt = line.stations[st["next"]]
                gone = you.pos[0] == nxt["main"] and not on & {*st["via"], st["main"], st["loop"]}
                if gone and not self._on(line.points[f"in{st['next']}"]):
                    self.owner[n] = None
        here = self._here()
        if here is not None:
            n = here["number"]
            busy = self.open or (self.next_stop == n)
            if self.owner[n] is None and not busy and here["starter"] - you.pos[1] < 170:
                self.owner[n] = "you"
                self._say("cleared", n)
            if self.owner[n] != "you" and you.pos[1] > here["starter"] + 0.5 and you.pos[1] < here["starter"] + 30:
                if not self.emergency and you.v > 0:
                    self.emergency = True
                    self._mark("spad")
                    self._say("spad", n)
                elif you.v == 0:                                    # set back behind it
                    you.pos = (here["main"], here["starter"] - 3.0, 1)
                    self._say("setback")
        elif self.line.roads[you.pos[0]].kind == "main":            # out on the line: it's yours, whoever had it
            n = next(q["number"] for q in line.stations if you.pos[0] in q["via"])
            if self.owner[n] is None:
                self.owner[n] = "you"

    def _traffic(self, o, dt):
        """Another train, on its way round from loop to loop."""
        line = self.line
        n = len(line.stations)
        back = next(q["number"] for q in line.stations if q["next"] == o.station)
        if o.bound is None:                                         # in a loop, waiting for the road
            o.wait -= dt
            if o.wait <= 0 and self.owner[back] is None and self._may_go(back, o):
                if any(q is not o and (q.station == back or q.bound == back) for q in self.others):
                    return
                self.owner[back], o.bound = o.whose, back
                line.points[f"in{o.station}"].set = 1
                line.points[f"out{back}"].set = 1
                for p in line.points.values():                      # any you left set for a siding
                    if p.hand and p.stem[0] in line.stations[back]["via"] and not self._on(p):
                        p.set = 0
            else:
                return
        loop = line.roads[f"loop{o.bound}"]
        to = line.reach(o.pos, loop.name, loop.length - THROAT - MARK)
        o.think -= dt
        if o.think <= 0 and to is not None:
            o.think = 0.25
            o.want = self._pace(o, to)
        a = max(-0.6, min(0.45, (o.want - o.v) * 1.2)) if to is not None else -0.6
        o.v = max(0.0, o.v + a * dt)
        if to is not None and to < 0.15:
            o.v = 0.0
        d = o.v * dt
        o.odo += d
        if self._ahead(o, o.pos, d + 14.0)[0] is not None:          # something's in the way: stand
            o.v = 0.0
        else:
            o.pos = line.walk(o.pos, d)[0]
        for name in (f"in{o.station}", f"out{o.bound}"):
            p = line.points[name]
            if p.set and not self._on(p) and self._past(o, name):
                p.set = 0
        if to is not None and to < 0.3 and o.v < 0.05:
            self.owner[back] = None
            o.station, o.bound = o.bound, None
            o.wait = self.rng.uniform(14, 34) if n > 1 else 1e9
            self._say("arrived", o.whose, o.station)

    def _past(self, o, name):
        """Whether a train the other way is wholly past points."""
        on = {road for road, _, _ in self.line.spans(o.pos, o.length)}
        if name.startswith("in"):                                   # leaving its loop: its tail's on the line
            return o.station is not None and f"loop{o.station}" not in on
        return on == {f"loop{o.bound}"}

    def _may_go(self, sec, o):
        """Whether to let another train onto a stretch: not in your way, unless there's to be a crossing."""
        you, line = self.you, self.line
        far = line.reach(you.pos, line.stations[sec]["main"], line.stations[sec]["starter"], 2600)
        if self.points_foul(o):
            return False
        if far is None or far > 1500:
            return True
        if not self.duty.crossing or (sec, self.stage) in self.asked:
            return False
        self.asked[(sec, self.stage)] = True
        return self.open or far > 500

    def points_foul(self, o):
        """Whether anything's on the points it needs."""
        back = next(q["number"] for q in self.line.stations if q["next"] == o.station)
        for name in (f"in{o.station}", f"out{back}"):
            p = self.line.points[name]
            for road, a, b in self.line.spans(self.you.pos, self.you.length):
                L = self.line.roads[road].length
                if any(leg[0] == road and (a < 50 if leg[1] == 0 else b > L - 44) for leg in (p.stem, *p.legs)):
                    return True
        return False

    def _pace(self, o, to):
        """How fast to go: the limits, and stopping in time."""
        line, best = self.line, math.sqrt(max(0.0, 2 * 0.38 * max(0.0, to - 0.05))) + 0.03
        best = min(best, o.engine.top, self._limit_ahead(o.pos, o.v, o.length, 0.38))
        return best * (0.9 if line.theme != "fell" else 0.85)

    def _limit_ahead(self, pos, v, length, brake):
        line = self.line
        far, best = 40 + v * v / (2 * brake), 99.0
        for name, k, gone, s in line.roads_ahead(pos, far):
            r = line.roads[name]
            d = 0.0
            room = r.length - s if k > 0 else s
            while d < room and gone + d < far:
                best = min(best, math.sqrt(r.speed(s + k * d) ** 2 + 2 * brake * max(0.0, gone + d - 6)))
                d += 12.0
        for name, a, b in line.spans(pos, length):
            r = line.roads[name]
            for s in (a, (a + b) / 2, b):
                best = min(best, r.speed(s))
        return best

    def limit(self):
        """The speed limit where you are, by the slowest place any of your train is on (m/s)."""
        best = 99.0
        for name, a, b in self.line.spans(self.you.pos, self.you.length):
            r = self.line.roads[name]
            n = max(1, int((b - a) / 10))
            best = min(best, min(r.speed(a + (b - a) * k / n) for k in range(n + 1)))
        return best

    # -- how it's going

    def _watch(self, dt):
        """Speeding, rough handling, crossings and beasts."""
        y = self.you
        v = abs(y.v)
        lim = self.limit()
        if v > lim + 5 * KMH:
            self.over_t += dt
            if self.over_t > 1.2:
                self.over_t = -4.0
                self._mark("fast")
                self._say("fast", v, lim)
        else:
            self.over_t = min(0.0, self.over_t + dt) if self.over_t < 0 else 0.0
        if v > lim * 1.75 + 6 and self.line.roads[y.pos[0]].kind != "station":
            self._fail("You came off at the bend.")
        riders = self.duty.kind in ("local", "express")
        if riders and abs(self.push) > 1.02 and not self.emergency:
            self.rough_t += dt
            if self.rough_t > 0.35:
                self.rough_t = -5.0
                self._mark("rough")
                self._say("rough")
        else:
            self.rough_t = min(0.0, self.rough_t + dt) if self.rough_t < 0 else 0.0
        c = self._crossing()
        if c is not None and y.v > 1 and y.pos[2] > 0:
            k, far = c
            if far < y.v * dt + 0.5 and self.t - self.blown.get(k, -99) > 40:
                self._mark("silent")
                self._say("silent", k)
                self.blown[k] = self.t
            if far < 400 and self.shown != (k, self.stage) and self.t - self.blown.get(k, -99) > 40:
                self.shown = (k, self.stage)
                self._say("board", k)
        self._beasts(dt)

    def _beasts(self, dt):
        """Now and then something's asleep on the line."""
        b, y = self.beasts, self.you
        if b is None:
            r, s, k = y.pos
            if self.herds and self.duty.kind != "sort" and y.v > 9 and k > 0 and self.line.roads[r].kind == "main" \
                    and self.rng.random() < dt * 0.006:
                pos = self.line.walk(y.pos, 330.0)[0]
                at = self.line.round(pos)
                clear = all(min(self.line._to(a, at), self.line._to(at, e)) > 0 and
                            self.line._to(a, at) > self.line._to(a, e) + 25
                            for a, e in self.line.tunnels + [(q["s0"], q["s1"]) for q in self.line.bridges])
                if self.line.roads[pos[0]].kind == "main" and clear:
                    self.beasts = dict(road=pos[0], s=pos[1], gone=0.0, n=self.rng.randrange(3, 6))
                    self._say("beasts", 330.0)
            return
        far = self.line.reach(y.pos, b["road"], b["s"], 600)
        if b["gone"]:
            b["gone"] += dt
            if b["gone"] > 14:
                self.beasts = None
        elif far is None or far < 7 + abs(y.v) * 0.8:
            b["gone"] = 0.01
            self._mark("beasts")
            self._say("scatter")
            self._say("near", far)

    def _called(self, k):
        """You've stopped where you should: how well?"""
        off = abs(self.you.pos[1] - self.line.stations[k]["mark"])
        late = self.late()
        self.calls.append(dict(station=k, off=off, late=late))
        self._say("called", k, off, late)

    def _progress(self, dt):
        """Boarding, and whether the duty's done."""
        d, line, y = self.duty, self.line, self.you
        still = abs(y.v) < 0.05
        if self.open and self.boarding > 0:
            self.boarding -= dt
            if self.boarding <= 0:
                self._say("aboard")
                if self.next_stop is not None and self.calls and self.calls[-1]["station"] == self.next_stop:
                    self.stage += 1
                    if self.stage >= len(d.stops):
                        self.over = True
                        self._say("done")
        s = self.signal()
        if still and not self.open and s is not None and s[0] == "danger" and s[1] < 60 and self.next_stop != s[2]:
            self.held += dt                                         # not your fault
        if d.kind == "local" or d.kind == "express":
            k = self.next_stop
            if k is not None:
                st = line.stations[k]
                r, at, _ = y.pos
                if r == st["main"] and at > st["mark"] + 7 and at - y.v * dt <= st["mark"] + 7:
                    self._say("overrun", k)
                    self._mark("overrun")
                if r == st["leaves"] and at - y.length > 20:        # gone right by
                    self._mark("missed")
                    self._say("missed", k)
                    self.calls.append(dict(station=k, off=99.0, late=0.0))
                    self.stage += 1
                    if self.stage >= len(d.stops):
                        self.over = True
                        self._say("done")
        elif d.kind == "goods":
            self._goods(still)
        elif d.kind == "sort" and still and self.sorted():
            self.over = True
            self._say("done")

    def clear_of(self, points):
        """Whether all your train is out beyond points, on their stem."""
        p = self.line.points[points]
        return not self._on(p) and self.line.spans(self.you.pos, self.you.length)[-1][0] == p.stem[0]

    def _goods(self, still):
        d, line, y = self.duty, self.line, self.you
        wagons = {id(c) for c in d.wagons}
        mine = sum(id(c) in wagons for c in y.cars)
        A, B = line.works[d.fetch], line.works[d.leave]
        was = self.stage
        if self.stage == 0 and self.clear_of(A["points"]):
            self.stage = 1
        elif self.stage == 1 and mine == len(wagons):
            self.stage = 2
        elif self.stage == 2 and self.clear_of(A["points"]):
            self.stage = 3
        elif self.stage == 3 and self.clear_of(B["points"]):
            self.stage = 4
        elif self.stage == 4 and mine == 0:
            left = [r for r in self.rakes if any(id(c) in wagons for c in r.cars)]
            if all(self._stands_in(r, B["siding"]) for r in left):
                self.stage = 5
                self.over = True
                self.calls.append(dict(station=None, off=0.0, late=self.late()))
                self._say("done")
        if self.stage != was:
            self._say("stage", self.stage)
        del still

    def _stands_in(self, rake, road, clear=46.0):
        sp = self.line.spans(rake.pos, rake.length)
        return all(r == road for r, _, _ in sp) and max(b for _, _, b in sp) < self.line.roads[road].length - clear + 6

    def order(self, road):
        """The tags of the wagons standing on a road, from its points inward."""
        out = []
        for r in self.rakes:
            sp = self.line.spans(r.pos, r.length)
            if all(q == road for q, _, _ in sp):
                tags = [c.tag for c in r.cars]
                out.append((max(b for _, _, b in sp), tags if r.pos[2] > 0 else tags[::-1], r))
        out.sort(key=lambda q: -q[0])
        return [t for _, tags, r in out for t in tags if r is not self.you]

    def sorted(self):
        """Whether the wanted wagons stand on the first road, in order, let go."""
        road = self.line.yard["roads"][0]
        mine = any(r == road for r, _, _ in self.line.spans(self.you.pos, self.you.length))
        return not mine and self.order(road) == list(self.duty.want)

    def task(self):
        """What to do now, in words."""
        d, line = self.duty, self.line
        if self.failed:
            return self.failed
        if d.kind in ("local", "express"):
            if self.open:
                return "Wait for them to board" if self.boarding > 0 else "Shut the doors"
            k = self.next_stop
            if k is None:
                return "Done"
            if abs(self.you.v) < 0.05 and self.at_platform() == k:
                return "Open the doors"
            here = self._here()
            if here is not None and here["number"] != k and self.owner[here["number"]] != "you" and \
                    here["starter"] - self.you.pos[1] < 170:
                return "Wait for the signal"
            return f"Stop at {line.stations[k]['name']}"
        if d.kind == "goods":
            A, B = line.works[d.fetch], line.works[d.leave]
            W, at = (A, "pick up") if self.stage < 2 else (B, "leave the wagons")
            p = line.points[W["points"]]
            if self.stage in (0, 3):
                here = self._here()
                if here is not None and self.owner[here["number"]] != "you":
                    return "Wait for the signal"
                return f"Go past the points at {W['name']}"
            if self.stage in (1, 4):
                if not p.set:
                    return "Set the points for the siding"
                if self.way > 0 and self.stage == 1:
                    return "Reverse, and back into the siding"
                return "Back gently onto the wagons" if self.stage == 1 else \
                    "Back right in, stop, and uncouple"
            if self.stage == 2:
                return "Pull out past the points" if self.way > 0 else "Go forward, out past the points"
            return at
        if d.kind == "sort":
            return "First road, from the points: " + " ".join(map(str, d.want))
        return "The line's yours"

    def result(self):
        """How it went: dict(stars 0-3, pay, renown, notes, failed)."""
        d, m, notes, score = self.duty, self.marks, [], 3.0
        if self.failed:
            return dict(stars=0, pay=0, renown=0, notes=[self.failed], failed=True)
        worst = max((c["late"] for c in self.calls), default=0.0)
        if d.due:
            slack = 20 if d.kind != "goods" else 45
            if worst > slack:
                score -= 0.5 + min(1.5, (worst - slack) / (90 if d.kind != "goods" else 180))
                notes.append(f"{worst:.0f} seconds late at worst")
            else:
                notes.append("On time")
        offs = [c["off"] for c in self.calls if c["station"] is not None and c["off"] < 90]
        if offs:
            off = sum(offs) / len(offs)
            notes.append(f"Stopped {off:.1f} m from the mark" + (": perfect" if off < 1 else ""))
            score += 0.3 if off < 1 else 0.0 if off < 3.5 else -0.4
        for key, cost, words in (("spad", 1.5, "Passed a signal at danger"), ("fast", 0.4, "Over the speed limit"),
                                 ("rough", 0.4, "The passengers were thrown about"),
                                 ("silent", 0.3, "No whistle at a crossing"),
                                 ("bumps", 0.4, "Rough shunting"), ("beasts", 0.4, "Frightened the animals"),
                                 ("missed", 1.5, "Missed a station"), ("overrun", 0.3, "Overran the platform")):
            if m.get(key):
                score -= cost * m[key]
                notes.append(words + (f", {m[key]} times" if m[key] > 1 else ""))
        if d.kind == "sort":
            n = self.moves
            notes.append(f"{n} couplings and uncouplings" + (f" (it can be done in {d.par})" if d.par else ""))
            best = d.par or 26
            score -= max(0.0, (n - best * 1.5) / best)
        if not self.fireman and self.engine.steam:
            notes.append("Fired it yourself")
            score += 0.3
        stars = max(1, min(3, int(score + 0.55)))
        pay = round(d.pay * (0.5, 0.7, 1.0, 1.35)[stars] * (1.1 if not self.fireman and self.engine.steam else 1))
        return dict(stars=stars, pay=pay if d.kind != "free" else 0, renown=stars * 5 if d.kind != "free" else 0,
                    notes=notes, failed=False)


# --------------------------------------------------------------------------- somebody to drive it

class Driver:
    """Works a duty by itself. play() gives the handle, and does the rest (doors, points, the reverser) as it goes.
    skill: 0 to 1, how near the limits it runs and how neatly it stops."""

    def __init__(self, shift, skill=0.9):
        self.shift, self.skill, self.aim = shift, skill, 0.0
        self.plan = None
        self.stuck = False                                          # when it can't see how to sort the yard

    def _to(self, far, top=99.0, brake=None):
        """The handle for stopping so far on."""
        s = self.shift
        b = brake or 0.30 + 0.22 * self.skill
        v = abs(s.you.v)
        b *= 1.0 if s.weather in ("clear", "cloud") else 0.8
        want = min(top, math.sqrt(max(0.0, 2 * b * (far - 0.1 - 0.9 * v))) + 0.12)
        return self._speed(want, far < 0.1 + 0.25 * v)

    def _speed(self, want, stop=False):
        s = self.shift
        v = abs(s.you.v)
        if stop:
            return -0.6
        hold = 0.012 + 0.006 * v * v / s.you.mass
        gap = want - v
        if gap < -0.15:
            return max(-0.75, gap * 0.55 - 0.05)
        top = 0.6 if s.slipping else 1.0
        top = min(top, {"rain": 0.62, "snow": 0.5}.get(s.weather, 1.0))
        return min(top, max(0.0, gap * 0.9 + hold * 2)) if s.slipping == 0 else 0.0

    def play(self, dt=1 / 30):
        """{"handle": ...} for Shift.step."""
        s = self.shift
        kind = s.duty.kind
        if s.over:
            return dict(handle=-1.0)
        if kind == "sort":
            return dict(handle=self._sort(dt))
        c = s._crossing()
        if c is not None and c[1] < 260 and s.t - s.blown.get(c[0], -99) > 40 and s.you.v > 1:
            s.whistle()
        if s.beasts is not None and not s.beasts["gone"]:
            s.whistle()
        if kind in ("local", "express"):
            return dict(handle=self._stops())
        if kind == "goods":
            return dict(handle=self._goods(dt))
        return dict(handle=self._run(1e9))

    def _run(self, far):
        """Along the line to a stand, minding the limits and the signal."""
        s = self.shift
        if s.open:                                                  # (it may have been handed over like this)
            if s.boarding <= 0:
                s.doors()
            return -0.6
        if s.way < 0:
            if s.you.v:
                return -0.8
            s.reverse()
        sig = s.signal()
        if sig is not None and sig[0] == "danger":
            far = min(far, sig[1] - 4)
        top = s._limit_ahead(s.you.pos, s.you.v, s.you.length, 0.4) * (0.86 + 0.1 * self.skill)
        return self._to(far, top)

    def _stops(self):
        s = self.shift
        k = s.next_stop
        if s.open:
            if s.boarding <= 0:
                s.doors()
            return -0.6
        if k is None:
            return -1.0
        if s.at_platform() == k and s.you.v == 0:
            s.doors()
            return -0.6
        far = s.to_stop()
        return self._run(far if far is not None else 1e9)

    def _back(self, dt, far, top):
        """Backwards so far (or on, if less than 0), gently."""
        del dt
        s = self.shift
        if s.way != (1 if far < 0 else -1):
            if s.you.v:
                return -0.8
            s.reverse()
        return self._to(abs(far), top, 0.25)

    def _goods(self, dt):
        s, line = self.shift, self.shift.line
        d = s.duty
        W = line.works[d.fetch if s.stage < 3 else d.leave]
        p = line.points[W["points"]]
        if s.stage in (0, 3):
            if p.set and not s._on(p):
                s.throw(p.name)
            far = line.reach(s.you.pos, p.stem[0], s.you.length + 8.0)
            return self._run(far if far is not None else 1e9)
        if s.stage in (1, 4):
            if s.way > 0:
                if s.you.v:
                    return -0.7
                s.reverse()
            if not p.set:
                s.throw(p.name)
            tail = s.leading()
            if s.stage == 1:
                r = next(q for q in s.rakes if not q.whose)
                far = line.reach(tail, W["siding"], r.pos[1])
                return self._to((far or 0) + 0.6, 4.2 if (far or 0) > 14 else 1.0, 0.3)
            far = line.reach(tail, W["siding"], BUFFER + 6.0)
            if tail[0] == W["siding"]:
                far = max(0.0, tail[1] - BUFFER - 6.0)
            inside = far is not None and far < 2.0
            if inside and s.you.v == 0:
                s.uncouple()
                return -0.5
            return self._to(far if far is not None else 0.0, 4.2, 0.3)
        if s.stage == 2:
            if s.way < 0:
                if s.you.v:
                    return -0.7
                s.reverse()
            return self._run(1e9) if s.you.v < 5 else self._speed(5.0)
        return -0.5

    def _sort(self, dt):
        """The yard, the shortest way: each visit to a road, and back to the headshunt."""
        del dt
        s, line, y = self.shift, self.shift.line, self.shift.you
        tail = line.walk(y.pos, -y.length)[0]
        if not self.plan:
            if tail[0] != "head" or tail[1] <= 0.8:                 # taking over half way: out of there first
                self.plan, self.step = [None], "shed"
            elif y.v:
                return -0.8
            elif self._stray() is not None:                         # wagons left short of the roads: fetch them
                if s.way > 0:
                    s.reverse()
                self.plan, self.step, self.had = [None], "fetch", len(y.cars)
            else:
                if s.way < 0:                                       # (each visit begins by reversing)
                    s.reverse()
                self.plan, self.step = self._sums(), "in"
                self.stuck = not self.plan
                if self.stuck:
                    return -0.5
        if self.step == "shed":                                     # more than the headshunt holds: leave some here
            more = sum(c.tag is not None for c in y.cars) - s.duty.head
            if more <= 0:
                self.step = "out"
            elif s.way > 0:
                if not y.v:
                    s.reverse()
                return -0.8
            else:
                room = line.roads[tail[0]].length - 8 - sum(c.length for c in y.cars[-more:])
                if tail[0] in line.yard["roads"] and tail[1] < max(BUFFER + 2, room):
                    if y.v:
                        return -0.8
                    if not s.power:                                 # (still pushing, it'd only couple up again)
                        s.uncouple(more)
                        s.reverse()
                        self.step = "out"
                    return -0.8
                return self._speed(0.9)
        if self.step == "fetch":
            q = self._stray()
            if len(y.cars) > self.had or q is None:
                self.step = "shed"
                return -0.8
            far = line.reach(s.leading(), q.pos[0], q.pos[1])
            return self._to((far or 0.0) + 0.5, 3.0 if (far or 0) > 10 else 0.9, 0.25)
        if self.step == "out":                                      # all of us into the headshunt
            if tail[0] == "head" and tail[1] > 0.8:
                if y.v:
                    return -0.8
                self.plan.pop(0)
                self.step = "in"
                return -0.6
            if s.way < 0:
                if not y.v:
                    s.reverse()
                return -0.7
            if y.pos[0] in line.yard["roads"]:
                self._lie(line.yard["roads"].index(y.pos[0]))
            far = line.reach(y.pos, "head", min(line.roads["head"].length - BUFFER - 0.3, y.length + 1.5))
            return self._to(far if far is not None else 0.0, 3.0, 0.25)
        what, a, n = self.plan[0]
        road = line.yard["roads"][a]
        if s.way > 0:
            if not y.v:
                s.reverse()
                self._lie(a)
                self.moves, self.had = s.moves, len(y.cars)
            return -0.7
        there = [q for q in s.rakes if q is not y and line.spans(q.pos, q.length)[0][0] == road]
        if there:                                                   # up to what stands there
            far = min(line.reach(s.leading(), road, max(q.pos[1], line.walk(q.pos, -q.length)[0][1])) for q in there)
            return self._to(far + 0.5, 3.0 if far > 10 else 0.9, 0.25)
        met = len(y.cars) - self.had
        if not met:                                                 # an empty road: right in
            far = line.reach(s.leading(), road, BUFFER + 1.0) if tail[0] != road else tail[1] - BUFFER - 1.0
            if far is not None and far > 0.6:
                return self._to(far, 3.0, 0.25)
        if y.v:
            return -0.8
        leave = n + met if what == "push" else met - n
        if leave:
            s.uncouple(leave)
        self.step = "out"
        return -0.6

    def _stray(self):
        """The wagons nearest the engine that don't stand wholly on one of the roads, or None."""
        s, L = self.shift, self.shift.line
        out = [q for q in s.rakes if q is not s.you and not any(
            all(r == road for r, _, _ in L.spans(q.pos, q.length)) for road in L.yard["roads"])]
        for q in out:                                               # (set for whichever they stand across)
            for r, _, _ in L.spans(q.pos, q.length):
                if r in L.yard["roads"]:
                    self._lie(L.yard["roads"].index(r))
        near = [(L.reach(s.leading(), q.pos[0], q.pos[1]) or 0.0, n) for n, q in enumerate(out)]
        return out[min(near)[1]] if out else None

    def _lie(self, a):
        """The yard's points, for one of its roads."""
        for name, way in (("yard1", int(a > 0)), ("yard2", int(a == 2))):
            p = self.shift.line.points[name]
            if p.set != way and not self.shift._on(p):
                p.set = way

    def _sums(self):
        """The visits that sort it from how it stands now."""
        s = self.shift
        d = s.duty
        roads = [tuple(s.order(r)) for r in s.line.yard["roads"]]
        held = tuple(c.tag for c in s.you.cars if c.tag is not None)
        if not held and roads == [tuple(q) for q in d.sides] and d.plan():
            return list(d.plan()[1])
        return list((sort_plan(roads, d.holds, d.head, d.want, held, quick=True) or (0, []))[1])


# --------------------------------------------------------------------------- a career

class Career:
    """A driver's working life: coins, renown, day, the engines owned and the one in use, its livery, the lines open
    and what's been done. offers() are today's duties."""

    def __init__(self, seed=0):
        self.seed, self.day, self.coins, self.renown = seed, 1, 40, 0
        self.engines, self.engine, self.liveries = ["tank"], "tank", {}
        self.lines, self.stars, self.done, self.best = ["vale"], 0, {}, {}

    def line_seed(self, theme):
        return self.seed * 7 + list(THEMES).index(theme)

    def offers(self, line):
        """[(kind, Duty)] on the board today."""
        k = self.done.get("sort", 0)
        level = 0 if k < 2 else 1 if k < 4 else 2
        seeds = {"sort": (self.day * 3 + level)}
        return [(kind, duty(line, kind, seeds.get(kind, self.day * 5 + n), self.engine))
                for n, kind in enumerate(DUTIES)]

    def book(self, kind, theme, result):
        """A duty's done: the pay, the good name, and the lines that opens: returns their names."""
        self.coins += result["pay"]
        self.renown += result["renown"]
        self.stars += result["stars"] if kind != "free" else 0
        self.day += 1
        if not result["failed"] and kind != "free":
            self.done[kind] = self.done.get(kind, 0) + 1
            key = f"{theme} {kind}"
            self.best[key] = max(self.best.get(key, 0), result["stars"])
        new = [k for k, T in THEMES.items() if k not in self.lines and T["price"] <= self.renown]
        self.lines += new
        return new

    def buy(self, name):
        E = ENGINES[name]
        if name in self.engines or E.price > self.coins:
            return False
        self.coins -= E.price
        self.engines.append(name)
        self.engine = name
        return True

    def to_dict(self):
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, d):
        c = cls()
        c.__dict__.update({k: v for k, v in d.items() if k in c.__dict__})
        return c
