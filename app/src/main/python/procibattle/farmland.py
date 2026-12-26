"""Farming: a farm made from a seed, its fields worked a square metre at a time by machines you drive, crops that grow
through the seasons, a market, a herd, and hired hands who can drive too. Nothing is drawn here.

    from procibattle import farmland
    farm = farmland.Farm(seed=3)
    tractor = farm.units[farm.at]                              # what you're driving
    farm.hitch(farm.find("plough"))                            # (it has to be close behind)
    tractor.on = True                                          # lower it, and go
    farm.step(1 / 30, throttle=1.0, steer=0.2)                 # steer: 1 is hard right
    for e in farm.pop_events():                                # ("worked", field, job), ("full", unit), ("day",)...
        ...
    farm.hire(tractor, farm.fields[0])                         # or have somebody do it: a Hand drives it up and down
    farm.sleep()                                               # on to the morning

Metres and tonnes, y up. A heading is in radians, 0 up +z and more turns toward +x (the left, looking that way). The
lane runs up the z axis; the yard and the fields lie either side of it.

A field is a grid of cells, each with its own soil, crop, growth and whatever lies cut on it. Plough stubble and harrow
it (or cultivate it, with a tractor strong enough to pull that), then drill or plant in a crop's own season. Growth
follows the season and the rain. Ripe grain stands a few days and then sheds. Grass is mown, dried and baled, and
grows again. The machines know their work: they only do what a cell is ready for, and never spoil a growing crop.

A farm can be to a plan of your own (PLAN has every part, and what it is if left out; problems(plan) says what's wrong
with one): Farm(3, {"fields": [{"title": "Long Acre", "side": "yard", "at": 80, "across": 30, "along": 40}],
"machines": ["utility", "plough"], "season": "autumn", "crops": ["wheat"]}).
"""

import base64
import math
import random
import zlib

import numpy as np

TAU = 2 * math.pi
HOUR = 30.0                         # seconds of play to an hour of the farm's day
SEASONS = ("spring", "summer", "autumn", "winter")
SEASON = 3                          # days to a season
MORNING = 6.0
STUBBLE, PLOUGHED, SEEDBED, SOWN = range(4)
NOTHING, STRAW, CUT, HAY = range(4)  # what lies on a cell
GROWTH = {"spring": 1.0, "summer": 1.2, "autumn": 0.75, "winter": 0.15}
BALE = 55.0                         # cells of straw or hay to a round bale
WAGE = 12.0                         # an hour, for a hired hand
CREDIT = 500                                            # what you can owe for seed; twice it for a hired machine
EDGE = 176.0                        # how far the land goes each way


class Crop:
    """tool: what sows it. seasons: when. days: how long it takes at spring's pace. crop: tonnes a cell; price: a tonne;
    seed: what a hundred cells of seed cost. cut: the machine that gathers it. straw: whether it leaves any. hold: days
    it stands ripe before it sheds."""

    def __init__(self, title, tool, seasons, days, crop, price, seed, cut, straw, hold, note):
        self.title, self.tool, self.seasons, self.days, self.crop, self.price = title, tool, seasons, days, crop, price
        self.seed, self.cut, self.straw, self.hold, self.note = seed, cut, straw, hold, note


CROPS = {
    "wheat": Crop("Wheat", "drill", ("spring", "autumn"), 3.7, 0.017, 125, 8, "combine", True, 3,
                  "Easy, and it leaves straw to bale."),
    "rape": Crop("Oilseed rape", "drill", ("summer", "autumn"), 4.0, 0.0096, 280, 12, "combine", False, 2,
                 "Dearer than wheat, and sheds sooner. Yellow in the spring."),
    "maize": Crop("Maize", "planter", ("spring",), 4.2, 0.024, 112, 12, "maize_combine", False, 4,
                  "A heavy crop. It wants its own header."),
    "sunflower": Crop("Sunflowers", "planter", ("spring",), 4.4, 0.010, 300, 16, "maize_combine", False, 3,
                      "They like a long summer, and pay for it."),
    "beet": Crop("Sugar beet", "planter", ("spring",), 4.8, 0.055, 54, 12, "beet_harvester", False, 8,
                 "Tonnes and tonnes, and it will wait for you in the ground."),
    "grass": Crop("Grass", "drill", ("spring", "summer", "autumn"), 2.4, 0.0, 0, 5, "mower", False, 99,
                  "Mow it, let it dry, bale it. It grows back.")}
IDS = ["", *CROPS]                  # a crop's number in a field's grid
BALES = {"hay": 34, "straw": 15}    # what one fetches


class Machine:
    """kind: "tractor", "harvester", "tool" or "trailer". asset, variant: its model. price; hire: a day. power: what it
    has, or needs. speed, work: metres a second on the road and at work. width: how wide it works. reach, off: where,
    from its origin (metres ahead, and to its left). job: what it does. wheels: 0 when the tractor carries it, or how
    far behind the hitch its own wheels are. hold: tonnes, or bales. For what drives: axle (where the wheels that don't
    steer are), base (how far from them to those that do), hitch, lock (radians) and size (how wide it is)."""

    def __init__(self, title, kind, asset, variant, price, note, hire=0, power=0, speed=0.0, work=0.0, width=0.0,
                 reach=0.0, off=0.0, job="", wheels=0.0, hold=0.0, axle=0.0, base=2.0, hitch=0.0, lock=0.6, size=2.0,
                 crops=()):
        self.title, self.kind, self.asset, self.variant, self.price = title, kind, asset, variant, price
        self.note, self.hire, self.power, self.speed, self.work = note, hire, power, speed, work
        self.width, self.reach, self.off, self.job, self.wheels = width, reach, off, job, wheels
        self.hold, self.axle, self.base, self.hitch, self.lock = hold, axle, base, hitch, lock
        self.size, self.crops = size, crops


def _machines():
    T, I = "farming/tractor", "farming/implement"  # noqa: E741
    H, L = "farming/harvester", "farming/trailer"
    m = {}

    def add(name, *a, **k):
        m[name] = Machine(*a, **k)
    add("classic", "Old tractor", "tractor", T, "classic", 1800, "Forty horses, most of them awake.", 25, 40, 7.5,
        axle=-0.97, base=1.95, hitch=-1.755, size=1.8)
    add("utility", "Utility tractor", "tractor", T, "utility", 5200, "Ninety horses and a cab: pulls anything but the "
        "cultivator at full pace.", 60, 90, 10.0, axle=-1.12, base=2.25, hitch=-2.045, size=2.2)
    add("row_crop", "Big tractor", "tractor", T, "row_crop", 11500, "A hundred and sixty horses.", 120, 160, 12.0,
        axle=-1.48, base=2.95, hitch=-2.595, lock=0.7, size=2.5)
    add("articulated", "Giant tractor", "tractor", T, "articulated", 24000, "Three hundred horses, and it bends in the "
        "middle.", 220, 300, 11.0, axle=-1.75, base=3.5, hitch=-3.0, lock=0.75, size=3.2)
    add("plough", "Plough", "tool", I, "plough", 900, "Turns stubble and grass under.", 15, 35, work=3.4, width=2.5,
        reach=-2.2, off=-0.28, job="plough")
    add("harrow", "Harrow", "tool", I, "tine_harrow", 450, "Breaks ploughed ground down to a seedbed.", 10, 25,
        work=4.8, width=5.0, reach=-1.0, job="harrow")
    add("cultivator", "Cultivator", "tool", I, "cultivator", 2200, "Stubble to seedbed in one go. Wants ninety horses.",
        40, 90, work=4.2, width=3.4, reach=-1.5, job="cultivate")
    add("drill", "Seed drill", "tool", I, "seed_drill", 1100, "Sows wheat, oilseed rape and grass.", 25, 30, work=3.8,
        width=3.4, reach=-1.7, job="sow")
    add("planter", "Planter", "tool", I, "planter", 2100, "Sows maize, sunflowers and beet, in rows.", 40, 40, work=3.8,
        width=4.5, reach=-1.4, job="sow")
    add("fertiliser", "Fertiliser spreader", "tool", I, "fertiliser", 800, "A third as much again off every field, if "
        "you spread it while the crop is young.", 15, 25, work=4.8, width=10.0, reach=-2.5, job="feed")
    add("mower", "Mower", "tool", I, "mower", 850, "Cuts grass, out to the right of the tractor.", 15, 35, work=4.4,
        width=3.2, reach=-0.7, off=-1.95, job="mow")
    add("tedder", "Tedder", "tool", I, "tedder", 650, "Throws cut grass about, so it dries by the evening.", 12, 25,
        work=4.8, width=5.0, reach=-1.0, job="ted")
    add("baler", "Round baler", "tool", I, "round_baler", 2600, "Rolls up straw, and hay that's dry.", 45, 40, work=3.8,
        width=2.8, reach=-1.05, job="bale", wheels=2.0)
    add("trailer", "Grain trailer", "trailer", L, "grain", 700, "Eight tonnes of anything loose.", 10, 30,
        wheels=4.4, hold=8.0, size=2.4)
    add("chaser", "Chaser bin", "trailer", L, "chaser_bin", 5400, "Twenty-two tonnes. Wants ninety horses.", 70, 90,
        wheels=4.1, hold=22.0, size=3.2)
    add("bale_trailer", "Bale trailer", "trailer", L, "bale", 900, "Picks up bales as you pass them: nine at a time.",
        12, 30, wheels=6.3, hold=9, job="bales", size=2.3)
    add("combine", "Combine", "harvester", H, "combine", 14500, "Cuts wheat and oilseed rape.", 160, 200, 7.5, 2.8, 5.2,
        3.9, job="reap", hold=7.0, axle=1.55, base=3.5, lock=0.8, size=3.2, crops=("wheat", "rape"))
    add("maize_combine", "Maize combine", "harvester", H, "maize_combine", 15500, "Cuts maize and sunflowers.", 170,
        200, 7.5, 2.8, 4.7, 4.0, job="reap", hold=7.0, axle=1.55, base=3.5, lock=0.8, size=3.2,
        crops=("maize", "sunflower"))
    add("beet_harvester", "Beet harvester", "harvester", H, "beet", 16500, "Lifts sugar beet.", 185, 200, 7.0, 2.8, 3.2,
        3.6, job="reap", hold=13.0, axle=-1.2, base=3.4, lock=0.75, size=3.0, crops=("beet",))
    return m


MACHINES = _machines()
JOBS = {"plough": "ploughed", "harrow": "harrowed", "cultivate": "cultivated", "sow": "sown", "feed": "fed",
        "mow": "mown", "ted": "turned", "bale": "baled", "reap": "harvested"}
# name, title, middle x and z, across and along (metres), price, what's on it to begin with
PLOTS = [("home", "Home Field", 36, 64, 24, 30, 0, "stubble"), ("meadow", "Church Meadow", -37, 4, 26, 30, 0, "grass"),
         ("long", "Long Acre", -40, 62, 30, 46, 1500, "stubble"),
         ("miller", "Miller's Piece", 46, -66, 36, 44, 2100, "stubble"),
         ("brook", "Brook Meadow", -46, -62, 40, 50, 2700, "grass"),
         ("top", "Top Field", 50, 124, 52, 56, 4600, "stubble"),
         ("forty", "The Forty", -66, 132, 84, 52, 7500, "stubble")]
WHO = [("the bakery", "bread"), ("the brewery", "a new brew"), ("the stables", "the winter"),
       ("the mill", "a big order"), ("the oil press", "the shop"), ("the school", "the kitchen"),
       ("the market hall", "the autumn fair"), ("the inn", "a wedding"), ("the next valley", "seed")]

STARTS = ("stubble", "grass", "ploughed", "seedbed", *(c for c in CROPS if c != "grass"))
WEATHERS = {"usual": 1.0, "dry": 0.35, "wet": 1.7}          # how much oftener it rains than it might
PLAN = {
    # fields: None, for the usual seven, or a list of FIELD's. machines: what's in the yard (the first that drives is
    # what you're in). crops: what can be sown, or None for them all. pace: seconds of play to an hour
    "fields": None, "coins": 1800, "season": "spring", "machines": ["classic", "plough", "harrow", "drill", "trailer"],
    "herd": 0, "weather": "usual", "crops": None, "pace": HOUR}
FIELD = {
    # side: of the lane, the "yard" side or the "far" one. at: its middle, up the lane (+) or down it (-). across,
    # along: metres, away from the lane and beside it. price: 0 and it's yours. grown: how far a crop that's there is
    # (1 is ripe, and None as far as grass usually is)
    "title": "Field", "side": "yard", "at": 70, "across": 30, "along": 40, "price": 0, "start": "stubble",
    "grown": None}
VERGE = 24.0                        # from the middle of the lane to the edge of a field
APART = 17.0                        # and from one field to the next
ACROSS, ALONG = (14, 100), (16, 110)                        # the sizes a field can be
MOST_FIELDS, MOST_CELLS = 9, 30000
REACH = {"yard": ((-110.0, -42.0), (47.0, 162.0)), "far": ((-110.0, 162.0),)}   # where there's room, up the lane


def _plot(n, f):
    """A FIELD as PLOTS has them."""
    f = dict(FIELD, **f)
    x = (VERGE + f["across"] / 2) * (1 if f["side"] == "yard" else -1)
    return f"f{n}", f["title"], x, f["at"], int(f["across"]), int(f["along"]), f["price"], f["start"]


def problems(plan):
    """What's wrong with a plan: a list of lines, empty if nothing is."""
    plan, out = dict(PLAN, **plan), []
    for key, ok in (("season", SEASONS), ("weather", tuple(WEATHERS))):
        if plan[key] not in ok:
            out.append(f"{key} should be one of {ok}")
    for key, lo, hi in (("coins", 0, 10 ** 6), ("herd", 0, 12), ("pace", 5, 240)):
        if not lo <= plan[key] <= hi:
            out.append(f"{key} should be {lo} to {hi}")
    if not plan["machines"] or set(plan["machines"]) - set(MACHINES) or len(plan["machines"]) > 24:
        out.append(f"machines should be up to 24 of {tuple(MACHINES)}")
    elif not any(MACHINES[m].kind in ("tractor", "harvester") for m in plan["machines"]):
        out.append("there should be a machine to drive")
    if plan["crops"] is not None and (not plan["crops"] or set(plan["crops"]) - set(CROPS)):
        out.append(f"crops should be some of {tuple(CROPS)}")
    elif plan["crops"] is not None:
        idle = [m for m in set(plan["machines"]) & set(MACHINES) if MACHINES[m].job == "sow"
                and not any(CROPS[c].tool == m for c in plan["crops"])]
        out += [f"none of the crops can be sown with the {MACHINES[m].title.lower()}" for m in sorted(idle)]
    fields = plan["fields"]
    if fields is None:
        return out
    fields = [dict(FIELD, **f) for f in fields]
    if not 1 <= len(fields) <= MOST_FIELDS:
        return out + [f"there should be 1 to {MOST_FIELDS} fields"]
    if len({f["title"] for f in fields}) < len(fields):
        out.append("each field needs a name of its own")
    if not any(f["price"] == 0 for f in fields):
        out.append("one field should be yours to begin with (its price 0)")
    good = []
    for f in fields:
        at = f["title"]
        if f["side"] not in REACH or f["start"] not in STARTS or f["price"] < 0:
            out.append(f"{at}: side should be one of {tuple(REACH)}, start one of {STARTS}, and price 0 or more")
        elif not (ACROSS[0] <= f["across"] <= ACROSS[1] and ALONG[0] <= f["along"] <= ALONG[1]):
            out.append(f"{at}: it should be {ACROSS[0]} to {ACROSS[1]} m across and {ALONG[0]} to {ALONG[1]} along")
        else:
            half = f["along"] / 2
            if not any(a <= f["at"] - half and f["at"] + half <= b for a, b in REACH[f["side"]]):
                out.append(f"{at}: it's over the edge of the land, or in the way of the yard")
            for g in good:
                if g["side"] == f["side"] and abs(g["at"] - f["at"]) < half + g["along"] / 2 + APART:
                    out.append(f"{at}: it's within {APART:.0f} m of {g['title']}")
            good.append(f)
    if sum(f["across"] * f["along"] for f in good) > MOST_CELLS:
        out.append(f"that's more than {MOST_CELLS} square metres of fields")
    return out


def season(day):
    return SEASONS[(day // SEASON) % 4]


def turned(a):
    """An angle brought between half a turn each way."""
    return (a + math.pi) % TAU - math.pi


# --------------------------------------------------------------------------- the fields

class Field:
    """A field: `w` metres across its rows and `l` along them, a cell to a metre. soil, crop, grown (1 is ripe, and past
    that it's standing), rich (what it will bear, 1 as usual), fed, lying, heap (how much lies there), dry (0 to 1)
    and tossed are grids of l rows by w."""

    GRIDS = (("soil", np.uint8), ("crop", np.uint8), ("grown", np.float32), ("rich", np.float32), ("fed", np.uint8),
             ("lying", np.uint8), ("heap", np.float32), ("dry", np.float32), ("tossed", np.uint8))

    def __init__(self, name, title, x, z, w, l, price, start, turn=0.0):  # noqa: E741
        self.name, self.title, self.x, self.z, self.w, self.l = name, title, x, z, w, l
        self.price, self.turn, self.owned = price, turn, price == 0
        self.version = 0                                    # goes up whenever a cell changes
        for g, kind in Field.GRIDS:
            setattr(self, g, np.zeros((l, w), kind))
        self.rich[:] = 1.0
        if start == "grass":
            self.plant("grass", 0.62)

    def plant(self, start, grown=None):
        """What's on it to begin with: one of STARTS, a crop grown so far."""
        if start in CROPS:
            self.soil[:], self.crop[:], self.grown[:] = SOWN, IDS.index(start), 0.5 if grown is None else grown
        else:
            self.soil[:] = {"ploughed": PLOUGHED, "seedbed": SEEDBED}.get(start, STUBBLE)

    @property
    def size(self):
        return self.w * self.l

    def local(self, x, z):
        """(across, along) from the middle, of a point or of arrays of them."""
        c, s = math.cos(self.turn), math.sin(self.turn)
        dx, dz = x - self.x, z - self.z
        return dx * c - dz * s, dx * s + dz * c

    def world(self, u, v):
        c, s = math.cos(self.turn), math.sin(self.turn)
        return self.x + u * c + v * s, self.z - u * s + v * c

    def inside(self, x, z, more=0.0):
        u, v = self.local(x, z)
        return abs(u) <= self.w / 2 + more and abs(v) <= self.l / 2 + more

    def cells(self, x, z):
        """The (rows, columns) of the cells under points, each once."""
        u, v = self.local(x, z)
        i, j = np.floor(u + self.w / 2).astype(int), np.floor(v + self.l / 2).astype(int)
        on = (i >= 0) & (i < self.w) & (j >= 0) & (j < self.l)
        k = np.unique(j[on] * self.w + i[on])
        return k // self.w, k % self.w

    def growing(self):
        """The crop most of it is under, or ""."""
        n = np.bincount(self.crop.ravel(), minlength=len(IDS))
        k = int(n[1:].argmax()) + 1
        return IDS[k] if n[k] * 3 > self.size else ""

    def can(self, job, unit=None):
        """A grid of which cells are ready for a job, by a unit (for what it can cut, or the seed that's in it)."""
        soil, grass = self.soil, self.crop == IDS.index("grass")
        if job == "plough":
            return (soil == STUBBLE) | (soil == SOWN) & grass
        if job == "harrow":
            return soil == PLOUGHED
        if job == "cultivate":
            return (soil == STUBBLE) | (soil == PLOUGHED)
        if job == "sow":
            return (soil == SEEDBED) | (soil == PLOUGHED)
        if job == "feed":
            return (soil == SOWN) & (self.fed == 0) & (self.grown < 0.75)
        if job == "mow":
            return grass & (self.grown >= 0.55)
        if job == "ted":
            return (self.lying == CUT) & (self.tossed == 0)
        if job == "bale":
            return (self.lying == STRAW) | (self.lying == HAY)
        if job == "reap":
            crops = MACHINES[unit.name].crops if unit else [c for c in CROPS if c != "grass"]
            if unit and unit.load > 0:
                crops = [unit.crop]
            return np.isin(self.crop, [IDS.index(c) for c in crops]) & (self.grown >= 1.0)
        return np.zeros_like(grass)

    def bears(self):
        """Tonnes in every cell if it were cut now."""
        out = np.zeros_like(self.grown)
        for k, name in enumerate(IDS):
            if k and CROPS[name].crop:
                c = CROPS[name]
                late = np.clip((self.grown - 1) * c.days - c.hold, 0, None)
                out += (self.crop == k) * c.crop * self.rich * np.clip(1 - 0.18 * late, 0.3, 1)
        return out

    def grow(self, hours, when, rain):
        """Time goes by, at a season's pace."""
        rate = GROWTH[when] * (1.2 if rain else 1.0) * hours / 24
        for k, name in enumerate(IDS):
            if k:
                here = self.crop == k
                if here.any():
                    self.grown[here] += rate / CROPS[name].days
        grass = self.crop == IDS.index("grass")
        self.grown[grass] = np.minimum(self.grown[grass], 1.0)
        cut = self.lying == CUT
        if cut.any():
            if rain:
                self.dry[cut] = np.maximum(0, self.dry[cut] - 0.05 * hours)
            elif when != "winter":
                self.dry[cut] += np.where(self.tossed[cut] > 0, 0.16, 0.055) * hours
            self.lying[cut & (self.dry >= 1)] = HAY
        elif rain:
            self.heap[self.lying > 0] *= 1 - 0.01 * hours   # straw and hay left out go to waste, slowly
        self.version += 1

    def clear(self):
        """Give up on what's standing: turn it all back to stubble."""
        self.soil[:], self.crop[:], self.grown[:], self.lying[:], self.fed[:] = STUBBLE, 0, 0, NOTHING, 0
        self.version += 1

    def state(self):
        """What's to be said of it in a few words."""
        n, name = self.size, self.growing()
        if name:
            here = self.crop == IDS.index(name)
            g, title = float(np.median(self.grown[here])), CROPS[name].title
            if name == "grass":
                lying = int((self.lying > 0).sum())
                if lying * 4 > n:
                    dry = (self.lying == HAY).sum() * 2 > lying
                    return "Hay, dry and ready to bale" if dry else "Cut grass, drying"
                return "Grass, fit to mow" if g >= 0.55 else f"Grass, {g:.0%} grown"
            if g >= 1:
                late = (g - 1) * CROPS[name].days - CROPS[name].hold
                return f"{title}, ripe" if late < 0 else f"{title}, shedding"
            return f"{title}, {g:.0%} grown"
        k = int(np.bincount(self.soil.ravel(), minlength=4).argmax())
        text = ("Stubble", "Ploughed", "A seedbed, ready to sow", "Half cut")[k]
        return text + (", with straw to bale" if (self.lying == STRAW).sum() * 5 > n else "")

    def to_dict(self):
        d = {g: base64.b64encode(zlib.compress(getattr(self, g).tobytes(), 6)).decode() for g, _ in Field.GRIDS}
        return dict(d, owned=self.owned)

    def restore(self, d):
        """As to_dict() had it. ValueError or the like, and nothing's changed, if it isn't a field of this size."""
        got = {}
        for g, kind in Field.GRIDS:
            most = self.size * np.dtype(kind).itemsize
            raw = zlib.decompressobj().decompress(base64.b64decode(d[g]), most + 1)
            got[g] = known(g, np.frombuffer(raw, kind)).reshape(self.l, self.w).copy()
        for g, grid in got.items():
            setattr(self, g, grid)
        self.owned = bool(d["owned"])
        self.version += 1


def known(grid, values):
    """A grid's values, if they're all ones there are."""
    most = {"soil": 4, "crop": len(IDS), "lying": 4}.get(grid)
    if most and len(values) and values.max() >= most:
        raise ValueError(f"there's no such {grid}")
    return values


# --------------------------------------------------------------------------- the land

class Land:
    """Where everything is: the fields, the lane, the yard and its buildings, hedges and trees. props: (asset, variant,
    x, z, degrees, size) to draw. solids: what machines can't go through: (x, z, radius) for a round one, or
    (x, z, half across, half along, radians). hedges: ((x, z), (x, z)) of each run. spots: places to unload."""

    def __init__(self, seed=1, fields=None):
        """fields: a list of FIELD's, or None for the usual ones."""
        self.seed, rng = seed, random.Random(seed * 7919 + 5)
        self.waves = [(rng.uniform(0.010, 0.034), rng.uniform(0.010, 0.034), rng.uniform(0, TAU),
                       rng.uniform(0.35, 0.9)) for _ in range(5)]
        self.fields = [Field(*p, turn=rng.uniform(-0.035, 0.035)) for p in
                       (PLOTS if fields is None else [_plot(n, f) for n, f in enumerate(fields)])]
        for f, spec in zip(self.fields, fields or ()):
            if spec.get("start", "stubble") != "stubble" and (spec["start"] != "grass"
                                                              or spec.get("grown") is not None):
                f.plant(spec["start"], spec.get("grown"))
        self.props, self.solids, self.hedges = [], [], []
        self.spots = {"store": (28.0, 9.0, 7.0), "barn": (50.0, 6.0, 8.0), "merchant": (13.0, -142.0, 9.0)}
        self.paddock = (94.0, 4.0, 36.0, 52.0)              # middle, across, along
        self._yard()
        self._hedge()
        self._trees(rng)

    def height(self, x, z):
        """The ground's height: rolling, and level along the lane and in the yard."""
        x, z = np.asarray(x, float), np.asarray(z, float)
        h = sum(a * np.sin(x * p + z * q + r) for p, q, r, a in self.waves)
        lane = np.clip((np.abs(x) - 5) / 26, 0, 1)
        yard = np.clip((np.maximum(np.abs(x - 40) - 40, np.abs(z - 2) - 30)) / 24, 0, 1)
        shop = np.clip((np.hypot(x - 12, z + 146) - 24) / 24, 0, 1)
        k = np.minimum(np.minimum(lane, yard), shop)
        far = np.clip((np.maximum(np.abs(x), np.abs(z)) - 170) / 160, 0, 1.6)
        return h * k * k * (3 - 2 * k) + 16 * far * far

    def _put(self, asset, variant, x, z, turn=0.0, size=1.0, solid=None):
        self.props.append((asset, variant, x, z, turn, size))
        if solid is not None:
            self.solids.append((x, z, solid) if not isinstance(solid, tuple) else (x, z, *solid, math.radians(turn)))

    def _yard(self):
        def put(asset, variant, x, z, turn=0.0, size=1.0, solid=None):
            if not any(f.inside(x, z, 12.0 if solid else 0.0) for f in self.fields):   # (one may be laid where it was)
                self._put(asset, variant, x, z, turn, size, solid)
        put("suburbs/house", "farmhouse", 16.0, 26.0, 180, 1.0, (7.0, 6.0))
        put("town/farm", "barn", 50.0, 20.0, 180, 1.0, (7.0, 7.5))
        put("town/farm", "silo", 34.0, 17.0, 0, 1.0, 3.2)
        put("town/farm", "grain_bin", 25.0, 17.5, 0, 1.0, 3.4)
        put("farming/equipment", "milk_tank", 70.0, 20.0, 90, 1.0, 2.0)
        put("farming/equipment", "hen_house", 12.0, 13.0, 200, 1.0, 1.6)
        put("farming/equipment", "beehives", 66.0, 30.0, 180)
        put("town/farm_prop", "fuel_tank", 79.0, -25.0, 0, 1.0, 1.6)
        put("town/farm_prop", "mailbox", 5.2, 18.0, -90)
        put("town/farm_prop", "scarecrow", 53.5, 82.0, 200)
        put("farming/equipment", "ring_feeder", 92.0, 8.0)
        put("town/farm_prop", "trough", 80.0, -6.0, 90)
        put("medieval/building", "windmill", 21.0, -154.0, 330, 1.0, 5.0)
        put("town/farm", "grain_elevator", 4.0, -160.0, 0, 1.0, (6.0, 6.0))
        put("medieval/prop", "signpost", 5.5, -128.0, 90)
        put("medieval/building", "cottage", -18.0, -148.0, 90, 1.0, 5.0)
        put("medieval/building", "chapel", -84.0, 8.0, 90, 1.0, (6.0, 9.0))

    def _hedge(self):
        """A hedge round every field, with a wide gap to the lane, and one between two that are neighbours."""
        F = self.fields
        for n, f in enumerate(F):
            for side in ("e", "w", "n", "s"):
                along, sign = side in "ns", 1 if side in "en" else -1
                reach, mine = 10.0, True
                for m, g in enumerate(F):
                    if g is f:
                        continue
                    u, v = f.local(g.x, g.z)
                    gap = sign * (v if along else u) - ((f.l + g.l) / 2 if along else (f.w + g.w) / 2)
                    over = abs(u if along else v) < ((f.w + g.w) / 2 if along else (f.l + g.l) / 2)
                    if over and 0 < gap < 20.5:
                        reach, mine = gap / 2, (f.w if along else f.l, n) > (g.w if along else g.l, m)
                if not mine:
                    continue
                U, V = f.w / 2 + 10, f.l / 2 + 10
                a, b = ((-U, sign * (f.l / 2 + reach)), (U, sign * (f.l / 2 + reach))) if along else \
                    ((sign * (f.w / 2 + reach), -V), (sign * (f.w / 2 + reach), V))
                lane = not along and sign == (1 if f.x < 0 else -1)
                a, b = np.array(a), np.array(b)
                for p, q in ((a, a + (b - a) * 0.5 - (0, 8)), (b - (b - a) * 0.5 + (0, 8), b)) if lane else ((a, b),):
                    self.hedges.append((f.world(*p), f.world(*q)))
        self.hedges = [h for h in self.hedges if min(abs(h[0][0]), abs(h[1][0])) > 4.5]
        for (x0, z0), (x1, z1) in self.hedges:
            self.solids.append(((x0 + x1) / 2, (z0 + z1) / 2, 0.45, math.dist((x0, z0), (x1, z1)) / 2,
                                math.atan2(x1 - x0, z1 - z0)))

    def clear(self, x, z, room=3.0):
        """Whether there's nothing here: no field, lane, yard or building."""
        if abs(x) < 5 + room or (2 - room < x < 118 + room and -30 - room < z < 36 + room):
            return False
        if math.hypot(x - 12, z + 146) < 24 + room:
            return False
        if any(math.dist((x, z), self.gate(f, 13)) < 12 for f in self.fields):
            return False
        return not any(f.inside(x, z, 11 + room) for f in self.fields) and all(
            math.hypot(x - s[0], z - s[1]) > room + (s[2] if len(s) == 3 else math.hypot(s[2], min(s[3], 9)))
            for s in self.solids)

    def _trees(self, rng):
        n = 0
        for _ in range(1500):
            x, z = rng.uniform(-EDGE - 40, EDGE + 40), rng.uniform(-EDGE - 40, EDGE + 40)
            if self.clear(x, z, 2.5):
                kind = rng.choice(("oak", "oak", "maple", "birch", "birch", "sapling"))
                self._put("forest/tree", kind, x, z, rng.uniform(0, 360), rng.uniform(0.75, 1.15), 0.7)
                n += 1
                if n >= 170:
                    break
        gates = [self.gate(f) for f in self.fields]
        for (x0, z0), (x1, z1) in list(self.hedges):        # and here and there one stands in a hedge
            for _ in range(2):
                k = rng.uniform(0.1, 0.9)
                x, z = x0 + (x1 - x0) * k, z0 + (z1 - z0) * k
                if rng.random() < 0.55 and all(math.dist((x, z), g) > 13 for g in gates):
                    self._put("forest/tree", rng.choice(("oak", "maple", "birch")), x, z, rng.uniform(0, 360),
                              rng.uniform(0.7, 1.0), 0.6)

    def push(self, x, z, r):
        """How far a circle at a point has to move to be out of whatever it's in: (dx, dz)."""
        ox, oz = 0.0, 0.0
        for s in self.solids:
            dx, dz = x + ox - s[0], z + oz - s[1]
            if len(s) == 3:
                d = math.hypot(dx, dz)
                if d < s[2] + r:
                    k = (s[2] + r - d) / max(d, 1e-6)
                    ox, oz = ox + dx * k, oz + dz * k
                continue
            if abs(dx) > s[2] + s[3] + r or abs(dz) > s[2] + s[3] + r:
                continue
            c, n = math.cos(s[4]), math.sin(s[4])
            u, v = dx * c - dz * n, dx * n + dz * c
            pu, pv = max(-s[2], min(s[2], u)), max(-s[3], min(s[3], v))
            du, dv = u - pu, v - pv
            d = math.hypot(du, dv)
            if d >= r:
                continue
            if d > 1e-6:
                du, dv = du / d * (r - d), dv / d * (r - d)
            elif s[2] - abs(u) < s[3] - abs(v):
                du, dv = math.copysign(s[2] - abs(u) + r, u), 0.0
            else:
                du, dv = 0.0, math.copysign(s[3] - abs(v) + r, v)
            ox, oz = ox + du * c + dv * n, oz - du * n + dv * c
        lim = EDGE - 2
        return max(-lim, min(lim, x + ox)) - x, max(-lim, min(lim, z + oz)) - z

    def gate(self, field, out=10.0):
        """The middle of the way into a field from the lane, or somewhere so far out from its edge."""
        return field.world((1 if field.x < 0 else -1) * (field.w / 2 + out), 0)

    def berth(self, n):
        """Where the nth machine stands in the yard: (x, z, yaw)."""
        return 14.0 + 7.0 * (n % 9), -20.0 + 12.5 * (n // 9), 0.0


# --------------------------------------------------------------------------- the machines

class Unit:
    """A machine of yours: a tractor or a harvester, or something to go behind one. x, z: where its origin is (for
    what's towed, its hitch). load: tonnes (or bales, or how full the baler is) of crop. on: at work. towing: the id of
    what's hitched on. seed: what a drill is set to sow. hired: by the day, rather than yours. guest: a visitor's own,
    that goes home with them."""

    def __init__(self, uid, name, x=0.0, z=0.0, yaw=0.0):
        self.id, self.name, self.x, self.z, self.yaw = uid, name, x, z, yaw
        self.v = self.steer = self.load = 0.0
        self.crop, self.on, self.towing, self.by, self.hired, self.guest = "", False, None, None, False, False
        self.seed = {"drill": "wheat", "planter": "maize"}.get(name, "")
        self.hand = None                                    # who's been hired to drive it
        self.pouring = 0.0                                  # emptying: above 0 for as long as it goes on
        self.busy = 0.0                                     # doing its work: likewise

    @property
    def kind(self):
        return MACHINES[self.name]

    @property
    def drives(self):
        return self.kind.kind in ("tractor", "harvester")

    def point(self, ahead, left=0.0):
        """A place on it, in the world."""
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        return self.x + s * ahead + c * left, self.z + c * ahead - s * left

    def to_dict(self):
        return {k: getattr(self, k) for k in ("id", "name", "x", "z", "yaw", "load", "crop", "on", "towing", "by",
                                              "hired", "guest", "seed")}

    @classmethod
    def from_dict(cls, d):
        u = cls(d["id"], d["name"])
        for k, v in d.items():
            setattr(u, k, v)
        return u


def dubins(a, b, r, step=0.6):
    """The shortest way from (x, z, yaw) to another turning no tighter than r: points (x, z, yaw), about step apart."""
    dx, dy = (b[1] - a[1]) / r, (b[0] - a[0]) / r           # (worked out with z across and x up)
    D, th = math.hypot(dx, dy), math.atan2(dy, dx)
    al, be = (a[2] - th) % TAU, (b[2] - th) % TAU
    sa, ca, sb, cb = math.sin(al), math.cos(al), math.sin(be), math.cos(be)
    cab, ways = math.cos(al - be), []
    p2 = 2 + D * D - 2 * cab + 2 * D * (sa - sb)
    if p2 >= 0:
        t = math.atan2(cb - ca, D + sa - sb)
        ways.append(((t - al) % TAU, math.sqrt(p2), (be - t) % TAU, "LSL"))
    p2 = 2 + D * D - 2 * cab + 2 * D * (sb - sa)
    if p2 >= 0:
        t = math.atan2(ca - cb, D - sa + sb)
        ways.append(((al - t) % TAU, math.sqrt(p2), (t - be) % TAU, "RSR"))
    p2 = -2 + D * D + 2 * cab + 2 * D * (sa + sb)
    if p2 >= 0:
        p = math.sqrt(p2)
        t = math.atan2(-ca - cb, D + sa + sb) - math.atan2(-2.0, p)
        ways.append(((t - al) % TAU, p, (t - be) % TAU, "LSR"))
    p2 = -2 + D * D + 2 * cab - 2 * D * (sa + sb)
    if p2 >= 0:
        p = math.sqrt(p2)
        t = math.atan2(ca + cb, D - sa - sb) - math.atan2(2.0, p)
        ways.append(((al - t) % TAU, p, (be - t) % TAU, "RSL"))
    q = (6 - D * D + 2 * cab + 2 * D * (sa - sb)) / 8
    if abs(q) <= 1:
        p = (TAU - math.acos(q)) % TAU
        t = (al - math.atan2(ca - cb, D - sa + sb) + p / 2) % TAU
        ways.append((t, p, (al - be - t + p) % TAU, "RLR"))
    q = (6 - D * D + 2 * cab + 2 * D * (sb - sa)) / 8
    if abs(q) <= 1:
        p = (TAU - math.acos(q)) % TAU
        t = (-al - math.atan2(ca - cb, D + sa - sb) + p / 2) % TAU
        ways.append((t, p, (be - al - t + p) % TAU, "LRL"))
    t, p, q, word = min(ways, key=lambda w: sum(w[:3]))
    x, z, yaw = a
    out = [(x, z, yaw)]
    for much, kind in zip((t, p, q), word):
        n = max(1, math.ceil(much * r / step))
        if much < 1e-6:
            continue
        for _ in range(n):
            d = much * r / n
            bend = {"L": d / r, "R": -d / r, "S": 0.0}[kind]
            x, z = x + math.sin(yaw + bend / 2) * d, z + math.cos(yaw + bend / 2) * d
            yaw += bend
            out.append((x, z, yaw))
    return out


class Driver:
    """Somebody at the wheel of a unit, going along a path: points (x, z, yaw, at work) about 0.6 m apart."""

    def __init__(self, farm, unit):
        self.farm, self.unit, self.path, self.at, self.done = farm, unit, [], 0, ""

    def follow(self, fast):
        """(throttle, steer) along the path, or None at the end of it. fast: metres a second when not at work."""
        u, P = self.unit, self.path
        M = u.kind
        x, z = u.point(M.axle)
        if P:
            self.at = min(range(self.at, min(len(P), self.at + 14)),
                          key=lambda i: math.dist((x, z), P[i][:2]) - i * 1e-6)
        if self.at >= len(P) - 1:
            return None
        k = min(len(P) - 1, self.at + max(1, round((1.9 + 0.55 * abs(u.v)) / 0.6)))
        tx, tz = P[k][:2]
        if k == len(P) - 1:
            tx, tz = tx + math.sin(P[k][2]) * 2, tz + math.cos(P[k][2]) * 2
        d = max(0.5, math.dist((x, z), (tx, tz)))
        a = turned(math.atan2(tx - x, tz - z) - u.yaw)
        steer = -math.atan(2 * M.base * math.sin(a) / d) / M.lock
        u.on = P[self.at][3]
        near = P[min(len(P) - 1, self.at + 6)]
        fast = min(fast, 1.0 + math.sqrt(4.0 * 0.6 * (len(P) - 1 - self.at)))
        return 1.0 if u.on and near[3] else min(1.0, fast / M.speed), max(-1.0, min(1.0, steer))

    def go(self, *poses):
        """Lays a path from here through places: (x, z, yaw) of the unit."""
        u = self.unit
        M, here = u.kind, (*u.point(u.kind.axle), u.yaw)
        self.path, self.at = [], 0
        for x, z, yaw in poses:
            there = x + math.sin(yaw) * M.axle, z + math.cos(yaw) * M.axle, yaw
            self.path += [(*p, False) for p in dubins(here, there, max(4.5, 1.3 * M.base / math.tan(M.lock)))]
            here = there


class Carter(Driver):
    """Somebody who carts from a field: takes what a harvester cuts to the store, or gathers bales into the barn."""

    def __init__(self, farm, unit, field):
        super().__init__(farm, unit)
        self.field, self.doing, self.goal, self.wait = field, "", None, 0.0
        trailer = farm.units.get(unit.towing)
        ready = trailer is not None and trailer.kind.kind == "trailer"
        if not (ready and (trailer.load or (self._bales() if trailer.kind.job else self._harvester()))):
            self.done = "nothing"

    @property
    def trailer(self):
        return self.farm.units.get(self.unit.towing)

    def _harvester(self):
        return next((u for u in self.farm.units.values() if u.kind.kind == "harvester" and (u.hand or u.load > 0)
                     and self.field.inside(u.x, u.z, 14)), None)

    def _bales(self):
        t = self.trailer
        return [b for b in self.farm.bales if self.field.inside(b[1], b[2], 8) and (not t.load or b[0] == t.crop)]

    def gate(self, out):
        """The way through the field's gate, and the lane beyond it."""
        f, way = self.field, 1 if self.field.x < 0 else -1
        x, z = f.world(way * (f.w / 2 + 7), 0)
        a = f.turn + (way if out else -way) * math.pi / 2
        south = z > 4
        up = math.pi if south == out else 0.0
        side = -2.0 if abs(up) < 1 else 2.0
        lane = side, z + (16 if out == (not south) else -16), up
        return [(x, z, a), lane] if out else [lane, (x, z, a)]

    def drive(self, dt):
        farm, u, t = self.farm, self.unit, self.trailer
        if t is None:
            self.done = "lost its trailer"
            return 0.0, 0.0
        bales = t.kind.job == "bales"
        if self.doing in ("", "back"):
            self.wait -= dt
            h = None if bales else self._harvester()
            more = self._bales() if bales else h
            if t.load and (t.load >= t.kind.hold * 0.9 or not more):
                yard = (6.0, 4.0, 1.4) if self.field.z > 4 else (6.0, 0.0, 1.5)
                spot = (56.0, -1.0, 1.7) if bales else (33.0, 7.0, 1.5)
                here = self.field.inside(u.x, u.z, 12)
                self.go(*(self.gate(True) if here else []), yard, spot)
                self.doing = "home"
            elif not more:
                self.done = "finished"
                return 0.0, 0.0
            elif not self.field.inside(u.x, u.z, 12):
                if self.doing != "back":
                    self.go((62.0, -10.0, -1.7), (9.0, -4.0, -1.6), *self.gate(False))
                    self.doing = "back"
            elif bales:
                b = min(more, key=lambda b: math.dist((u.x, u.z), b[1:3]))
                a = math.atan2(b[1] - u.x, b[2] - u.z)
                self.go((b[1] + math.sin(a) * 3 + math.cos(a) * 2.2, b[2] + math.cos(a) * 3 - math.sin(a) * 2.2, a))
                self.goal, self.doing = b, "bale"
            elif self.wait <= 0 and (h.load > h.kind.hold * 0.7 or not h.hand):
                a = h.yaw
                k = max(3.0, min(9.0, 5.6 + 1.5 * h.v))
                x, z = h.point(k, 5.1)
                self.go((x, z, a))
                self.doing, self.wait = "beside", 2.5
        if self.doing == "beside":
            h = self._harvester()
            if h is None or h.pouring > 0 or t.load >= t.kind.hold * 0.98:
                if h is None or h.load <= 0 or t.load >= t.kind.hold * 0.98:
                    self.doing = ""
                    return 0.0, 0.0
                return self.follow(2.5) or (0.0, 0.0)               # the last few metres, till it's right under
        if self.doing == "tip":
            u.on = True
            if t.load <= 0:
                self.doing, u.on = "", False
            return 0.0, 0.0
        way = self.follow(9.0 if self.doing in ("home", "back") else 4.5)
        if self.doing in ("bale", "home", "back"):
            u.on = self.doing == "bale"
            t.on = u.on
        if way is None or self.doing == "bale" and self.goal not in farm.bales:
            self.doing = "tip" if self.doing == "home" else ""
            return 0.0, 0.0
        return way


class Hand(Driver):
    """Somebody who drives a unit up and down a field until its work there is done: plan() lays out the rows still to
    do, and drive() says how to steer. done says why it stopped: "" while it's going."""

    def __init__(self, farm, unit, field):
        super().__init__(farm, unit)
        self.field, self.goes = field, 0
        self.plan()

    @property
    def tool(self):
        u = self.unit
        return u if u.kind.job == "reap" else self.farm.units.get(u.towing)

    def plan(self):
        """The rows that need doing, in an order that leaves room to turn, and the way along them."""
        u, f, tool = self.unit, self.field, self.tool
        M, T = u.kind, tool.kind if tool else None
        todo = f.can(T.job, tool) if tool else None
        self.path, self.at, self.goes = [], 0, self.goes + 1
        if todo is None or todo.sum() < (1 if self.goes < 2 else max(4, 0.004 * f.size)) or self.goes > 6:
            self.done = "finished"
            return
        r = max(3.4, 1.15 * M.base / math.tan(M.lock))
        reach = T.reach - M.axle + (M.hitch if tool is not u else 0.0)      # how far its work is ahead of the axle
        n = max(1, math.ceil((f.w - T.width) / (T.width * 0.9)) + 1)
        across = np.linspace(-f.w / 2 + T.width / 2, f.w / 2 - T.width / 2, n) if n > 1 else np.zeros(1)
        rows = []
        for c in across:
            i0, i1 = max(0, int(c - T.width / 2 + f.w / 2)), min(f.w, math.ceil(c + T.width / 2 + f.w / 2))
            if todo[:, i0:i1].any():
                js = np.nonzero(todo[:, i0:i1].any(1))[0]
                rows.append((float(c), js[0] - f.l / 2, js[-1] + 1 - f.l / 2))
        gap = across[1] - across[0] if n > 1 else 1.0
        skip = math.ceil(2 * r / gap) + 1
        order, blocks = [], max(1, len(rows) // (2 * skip))
        for b in range(blocks):                             # out by so many, back by one fewer: never a tight turn
            block = rows[len(rows) * b // blocks:len(rows) * (b + 1) // blocks]
            far = bool(order) and order[-1] is rows[len(rows) * b // blocks - 1]
            k = len(block) // 2 if far else (len(block) + 1) // 2
            one, two = (block[k:], block[:k]) if far else (block[:k], block[k:])
            for m, row in enumerate(one):
                order += [row, *two[m:m + 1]]
        ax, az = u.point(M.axle)
        best = None
        for seq in (order, [(-c, a, b) for c, a, b in order] if len(rows) == n else order[::-1]):
            for way in (1, -1):
                c, lo, hi = seq[0]
                start = self._end(c, lo if way > 0 else hi, way, -abs(reach) - 1.5, T.off)
                d = math.dist((ax, az), start[:2])
                if best is None or d < best[0]:
                    best = (d, seq, way)
        _, seq, way = best
        here = (ax, az, u.yaw)
        for c, lo, hi in seq:
            a = self._end(c, lo if way > 0 else hi, way, min(-0.5, -reach) - 0.8 if reach > 0 else -0.5, T.off)
            b = self._end(c, hi if way > 0 else lo, way, max(0.5, -reach) + 0.6, T.off)
            self.path += [(*p, False) for p in dubins(here, a, r)]
            k = max(2, int(math.dist(a[:2], b[:2]) / 0.6))
            self.path += [(a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k, a[2], True)
                          for i in range(k + 1)]
            here, way = b, -way

    def _end(self, c, v, way, more, off):
        """A place to start or finish a row: (x, z, yaw) of the axle that doesn't steer."""
        x, z = self.field.world(c - off * way, v + more * way)
        return x, z, self.field.turn + (0 if way > 0 else math.pi)

    def drive(self, dt):
        """(throttle, steer) for now; sets its tool to work and lifts it at the ends."""
        u, farm = self.unit, self.farm
        tool = self.tool
        if tool is None or self.done:
            self.done = self.done or "lost its tool"
            return 0.0, 0.0
        if tool.kind.job == "reap":
            if tool.load >= tool.kind.hold - 0.01 or tool.pouring > 0 or farm.raining:
                return 0.0, 0.0                             # wait for a trailer, or for it to be emptied, or the rain
        way = self.follow(4.0)
        if way is None:
            u.on = False
            self.plan()
            way = None if self.done else self.follow(4.0)
        return way or (0.0, 0.0)


# --------------------------------------------------------------------------- the farm

class Farm:
    """The whole of it: the land, what's yours, the day, the weather and the money. step() runs it, with throttle and
    steer for whatever you're in (`at`).

    Several people can work it at once. visit(who) finds each something to drive (others: {who: its id}) and leave(who)
    sends them home; lead(who, x, z, yaw, v, steer) says where theirs has got to, and it's brought there, working as it
    goes. For showing the same farm somewhere else, set marks to a list: what grows and what's worked is written there
    (see changes and change)."""

    def __init__(self, seed=1, plan=None):
        """plan: PLAN's parts, those that aren't as usual."""
        self.plan, full = plan, dict(PLAN, **(plan or {}))
        self.seed, self.land = seed, Land(seed, full["fields"])
        self.fields = self.land.fields
        self.first = SEASONS.index(full["season"]) * SEASON     # the day it all began
        self.coins, self.day, self.hour = full["coins"], self.first, 7.5
        self.wet, self.pace = WEATHERS[full["weather"]], full["pace"]
        self.crops = [c for c in CROPS if full["crops"] is None or c in full["crops"]]
        self.units, self.next_id = {}, 1
        self.bales = []                                     # [kind, x, z, yaw]
        self.store = {}                                     # tonnes of crops, and bales, in the store and the barn
        self.herd, self.flood, self.orders = full["herd"], {}, []
        self.tally = {"tonnes": 0.0, "bales": 0, "orders": 0, "earned": 0, "milk": 0, "sold": {}}
        self.events, self.raining, self._told, self._due, self.takings = [], False, {}, 0.0, 0.0
        self.others, self.led, self.marks = {}, {}, None
        for name in full["machines"]:
            self.deliver(name)
        t = next(u for u in self.units.values() if u.drives)
        t.x, t.z, t.yaw = 14.0, 1.0, math.pi
        p = next((u for u in self.units.values() if not u.drives and u.kind.power <= t.kind.power), None)
        if p is not None and t.kind.kind == "tractor":
            p.x, p.z = t.point(t.kind.hitch)
            p.yaw, p.by, t.towing = t.yaw, t.id, p.id
        self.at = t.id
        self.ask()

    # -- the people

    @property
    def driven(self):
        """The ids of what people are in."""
        return {self.at, *self.others.values()}

    def visit(self, who, name="classic"):
        """Somebody comes to help: they're in a machine nobody's using, or a tractor of their own. The unit."""
        if who in self.others and self.others[who] in self.units:
            return self.units[self.others[who]]
        free = [u for u in self.units.values() if u.drives and u.id not in self.driven and u.hand is None]
        u = min(free, key=lambda u: u.kind.kind != "tractor", default=None)
        if u is None:
            u = self.deliver(name)
            u.guest = True
        self.others[who] = u.id
        return u

    def take(self, who, unit):
        """Into another machine with them: not one that somebody's in."""
        if not unit.drives or unit.id in self.driven:
            return self.others.get(who) == unit.id
        old = self.units.get(self.others.get(who))
        if old is not None and old.hand is None:
            old.on, old.v = False, 0.0
        self.others[who] = unit.id
        self.led.pop(who, None)
        return True

    def board(self, uid):
        """Into another machine yourself, if nobody's in it."""
        if uid in self.others.values():
            return False
        self.at = uid
        return True

    def leave(self, who):
        """They go home, and their own tractor with them."""
        u = self.units.get(self.others.pop(who, None))
        self.led.pop(who, None)
        if u is None:
            return
        if u.hand is None:
            u.on, u.v = False, 0.0
        if u.guest and u.id not in self.driven:
            self.dismiss(u)
            if u.towing:
                self.unhitch(u)
            del self.units[u.id]

    def lead(self, who, x, z, yaw, v, steer):
        """Where what they're in has got to."""
        self.led[who] = x, z, yaw, v, steer

    def _led(self, u, who, dt):
        to = self.led.get(who)
        if to is None:
            u.v = 0.0
            self._behind(u, 0.0, dt)
            return
        x, z, yaw, u.v, u.steer = to
        k = min(1.0, dt * 10.0) if math.hypot(x - u.x, z - u.z) < 8 else 1.0
        dx, dz, u.yaw = (x - u.x) * k, (z - u.z) * k, turned(u.yaw + turned(yaw - u.yaw) * k)
        u.x, u.z = u.x + dx, u.z + dz
        self._behind(u, max(0.0, dx * math.sin(u.yaw) + dz * math.cos(u.yaw)) if k < 1 else 0.0, dt)

    # -- the same farm somewhere else

    def changes(self):
        """What's grown and what's been worked since the last time, for change() on a copy of this farm: plain data."""
        marks, self.marks = self.marks or [], []
        grew = [m[1:] for m in marks if m[0] is None]
        cells = {}
        for m in marks:
            if m[0] is not None:
                cells.setdefault(m[0].name, [m[0], []])[1].append(m[1])
        out = {}
        for name, (f, ks) in cells.items():
            k = np.unique(np.concatenate(ks)).astype(np.uint16)
            raw = k.tobytes() + b"".join(getattr(f, g).ravel()[k].tobytes() for g, _ in Field.GRIDS)
            out[name] = base64.b64encode(zlib.compress(raw, 6)).decode()
        return [grew, out]

    def change(self, changes):
        """What changes() says has happened to the original. ValueError or KeyError for nonsense."""
        grew, cells = changes
        for hours, when, rain in grew:
            for f in self.fields:
                f.grow(float(hours), when, bool(rain))
        for name, packed in cells.items():
            f = next((f for f in self.fields if f.name == name), None)
            if f is None:
                raise ValueError("no such field")
            each = 2 + sum(np.dtype(kind).itemsize for _, kind in Field.GRIDS)
            raw = zlib.decompressobj().decompress(base64.b64decode(packed), f.size * each + 1)
            n = len(raw) // each
            k = np.frombuffer(raw, np.uint16, n)
            if len(raw) != n * each or n and k.max() >= f.size:
                raise ValueError("cells that aren't there")
            at, new = 2 * n, {}
            for g, kind in Field.GRIDS:
                new[g] = known(g, np.frombuffer(raw, kind, n, at))
                at += n * np.dtype(kind).itemsize
            for g, values in new.items():
                getattr(f, g).ravel()[k] = values
            f.version += 1

    # -- the days

    @property
    def season(self):
        return season(self.day)

    @property
    def year(self):
        return self.day // (4 * SEASON) + 1

    def date(self):
        return f"{self.season} {self.day % SEASON + 1}, year {self.year}"

    @property
    def days(self):
        """How many days have gone by."""
        return self.day - self.first

    def sows(self, unit):
        """The crops a drill or a planter can sow here."""
        return [c for c in self.crops if CROPS[c].tool == unit.name]

    def offers(self):
        """The machines there's a use for here, to buy or to hire."""
        cuts = {CROPS[c].cut for c in self.crops}
        hay = "grass" in self.crops or any(f.growing() == "grass" for f in self.fields)
        need = {"drill": any(CROPS[c].tool == "drill" for c in self.crops), "mower": hay, "tedder": hay,
                "planter": any(CROPS[c].tool == "planter" for c in self.crops), "baler": hay or "wheat" in self.crops,
                "bale_trailer": hay or "wheat" in self.crops}
        return [m for m, M in MACHINES.items() if (m in cuts if M.kind == "harvester" else need.get(m, True))]

    def weather(self, day=None):
        """A day's weather: (kind, from, to): "clear", "cloud", "rain" or "snow", and the hours it falls."""
        day = self.day if day is None else day
        rng = random.Random(self.seed * 977 + day * 31)
        if day < self.first + 2:
            return "clear", 0, 0
        k, when = rng.random(), season(day)
        wet = {"spring": 0.36, "summer": 0.20, "autumn": 0.36, "winter": 0.45}[when] * self.wet
        if k < wet:
            start = rng.uniform(4, 15)
            return "snow" if when == "winter" else "rain", start, start + rng.uniform(4, 8)
        return ("cloud" if k < wet + 0.25 else "clear"), 0, 0

    def falling(self):
        """What's coming down now: "", "rain" or "snow"."""
        kind, a, b = self.weather()
        return kind if a <= self.hour < b else ""

    def _pass(self, hours):
        """Time goes by for what grows."""
        raining = self.falling() == "rain"
        self._due += hours
        if self._due >= 0.1 or raining != self.raining:     # (a little at a time, not every frame)
            for f in self.fields:
                f.grow(self._due, self.season, self.raining)
            if self.marks is not None:
                self.marks.append((None, self._due, self.season, self.raining))
            self._due = 0.0
        self.raining = raining
        self.hour += hours
        if self.hour >= 24:
            self.hour -= 24
            self.day += 1
        self._morning = getattr(self, "_morning", self.day)
        if self.day > self._morning and self.hour >= MORNING:
            self._morning = self.day
            self.new_day()

    def new_day(self):
        self.flood = {k: v * 0.75 for k, v in self.flood.items() if v > 0.2}
        hire = sum(u.kind.hire for u in self.units.values() if u.hired)
        self.coins -= hire
        milk = 0
        if self.herd:                                       # half a bale each, and they milk by it
            eaten = min(self.store.get("hay", 0), self.herd * 0.5)
            self.store["hay"] = self.store.get("hay", 0) - eaten
            fed = eaten / 0.5
            milk = round(fed * 52 + (self.herd - fed) * 12)
            self.coins += milk
            self.tally["milk"] += milk
        for o in [o for o in self.orders if o["by"] < self.day]:
            self.orders.remove(o)
            self.events.append(("late", o))
        self.ask()
        self.events.append(("day", hire, milk))
        if self.day % SEASON == 0:
            self.events.append(("season", self.season))

    def sleep(self, days=1):
        """On to a morning: tomorrow's, or some days off. Hands work on through the evening first."""
        for _ in self.night(days):
            pass

    def night(self, days=1):
        """sleep(), a little at a time: a generator, for a game that has to go on drawing."""
        for u in self.units.values():
            u.v, u.on = 0.0, u.on and u.hand is not None
        for _ in range(4000):                               # what's left of the light, for whoever's at work
            if not any(u.hand for u in self.units.values()) or self.hour >= 21 or self.hour < MORNING:
                break
            self.step(0.1)
            yield
        for u in self.units.values():
            self.dismiss(u)
        goal = (self.day + days if self.hour >= MORNING or days > 1 else self.day)
        while self.day < goal or self.hour < MORNING:
            self._pass(1.0 if self.day < goal else max(0.05, min(1.0, MORNING - self.hour)))
            yield
        self.hour = max(self.hour, MORNING)

    # -- what's to sell

    def price(self, what):
        """What the merchant gives today, a tonne or a bale."""
        base = CROPS[what].price if what in CROPS else BALES[what]
        rng = random.Random(f"{self.seed} {what}")
        a, b = rng.uniform(0, TAU), rng.uniform(0.5, 0.95)
        wave = 1 + 0.16 * math.sin(self.day * b + a) + 0.07 * math.sin(self.day * 2.3 + 2 * a)
        glut = self.flood.get(what, 0.0) * (0.012 if what in CROPS else 0.008)
        return base * wave * (1 - min(0.35, glut))

    def sell(self, what, much, share=1.0):
        """Sells tonnes or bales, to whoever has asked first: the coins it brought."""
        if much <= 0:
            return 0
        coins, left = 0.0, much
        for o in self.orders[:]:
            if o["what"] == what and share == 1.0:
                n = min(left, o["n"] - o["got"])
                o["got"] += n
                left -= n
                coins += n * o["price"]
                if o["n"] - o["got"] < 0.05:
                    self.orders.remove(o)
                    self.tally["orders"] += 1
                    coins += o["thanks"]
                    self.events.append(("order", o))
        coins += left * self.price(what) * share
        self.flood[what] = self.flood.get(what, 0.0) + left
        self.tally["tonnes" if what in CROPS else "bales"] += much
        self.tally["sold"][what] = self.tally["sold"].get(what, 0) + much
        self.coins += coins
        self.tally["earned"] += coins
        return coins

    def collect(self, what):
        """The merchant fetches everything of one kind from the store, for a tenth of its price."""
        return self.sell(what, self.store.pop(what, 0), 0.9)

    def ask(self):
        """Somebody wants something."""
        rng = random.Random(self.seed * 53 + self.day)
        while len(self.orders) < 2 + (self.day > 11):
            have = {o["what"] for o in self.orders}
            tools = {u.name for u in self.units.values()}
            what = [c for c in self.crops if c != "grass" and (CROPS[c].tool in tools or rng.random() < 0.15)]
            bales = ["hay", "straw"] if "baler" in tools else ["hay"]
            what = [w for w in what + (bales if "grass" in self.crops else []) if w not in have]
            if not what:
                break
            w = rng.choice(what)
            mine = sum(f.size for f in self.fields if f.owned and f.growing() != "grass")
            n = max(2, round(mine * CROPS[w].crop * rng.uniform(0.3, 0.6))) if w in CROPS else rng.randrange(6, 13)
            base = CROPS[w].price if w in CROPS else BALES[w]
            who, why = rng.choice(WHO)
            self.orders.append(dict(what=w, n=n, got=0.0, by=self.day + rng.randrange(8, 14), who=who, why=why,
                                    price=round(base * rng.uniform(1.2, 1.45), 1), thanks=rng.randrange(8, 25) * 10))

    # -- buying

    def deliver(self, name, hired=False):
        """A machine arrives in the yard."""
        taken = [(u.x, u.z) for u in self.units.values()]
        for n in range(40):
            x, z, yaw = self.land.berth(n)
            if all(math.hypot(x - a, z - b) > 4.5 for a, b in taken):
                break
        u = Unit(self.next_id, name, x, z, yaw)
        u.hired = hired
        if u.seed and u.seed not in self.crops:
            u.seed = (self.sows(u) or [u.seed])[0]
        self.units[u.id] = u
        self.next_id += 1
        return u

    def can_pay(self, cost, credit=0):
        """Whether you can afford something, owing no more than credit after it."""
        return self.coins + credit >= cost

    def buy(self, name, hired=False):
        """Buys a machine, or hires it by the day. The unit, or None if you can't afford it."""
        cost = MACHINES[name].hire if hired else MACHINES[name].price
        if not self.can_pay(cost, 2 * CREDIT if hired else 0):
            return None
        self.coins -= cost
        return self.deliver(name, hired)

    def worth(self, unit):
        return 0 if unit.hired else round(unit.kind.price * 0.6)

    def give_back(self, unit):
        """Sells a machine for what it's worth, or sends a hired one back. Not the last tractor, nor what
        anybody's in."""
        if unit.kind.kind == "tractor" and sum(u.kind.kind == "tractor" and not u.guest for u in self.units.values()) \
                < 2 or unit.guest or unit.id in self.driven or unit.by in self.driven - {self.at}:
            return False
        self.dismiss(unit)
        if unit.towing:
            self.unhitch(unit)
        if unit.by:
            self.unhitch(self.units[unit.by])
        self.coins += self.worth(unit)
        del self.units[unit.id]
        return True

    def buy_field(self, field):
        if field.owned or self.coins < field.price:
            return False
        self.coins -= field.price
        field.owned = True
        return True

    def buy_cow(self):
        if self.coins < 420 or self.herd >= 12:
            return False
        self.coins, self.herd = self.coins - 420, self.herd + 1
        return True

    # -- machines

    def find(self, name):
        """The first of a kind of machine you have, or None."""
        return next((u for u in self.units.values() if u.name == name), None)

    def near(self, unit=None):
        """What a tractor could hitch on: the nearest thing whose hitch is close behind it, or None."""
        u = unit or self.units[self.at]
        if u.kind.kind != "tractor" or u.towing:
            return None
        hx, hz = u.point(u.kind.hitch)
        best = min((t for t in self.units.values() if not t.drives and not t.by),
                   key=lambda t: math.hypot(t.x - hx, t.z - hz), default=None)
        return best if best is not None and math.hypot(best.x - hx, best.z - hz) < 5.0 else None

    def hitch(self, tool, unit=None):
        """Hitches a tool or trailer on, if it's near enough (the tractor backs up the last of the way)."""
        u = unit or self.units[self.at]
        hx, hz = u.point(u.kind.hitch)
        if tool is None or tool.by or u.towing or math.hypot(tool.x - hx, tool.z - hz) > 5.0:
            return False
        u.yaw = tool.yaw
        s, c = math.sin(u.yaw), math.cos(u.yaw)
        u.x, u.z, u.v = tool.x - s * u.kind.hitch, tool.z - c * u.kind.hitch, 0.0
        u.towing, tool.by, tool.on = tool.id, u.id, False
        self.events.append(("hitched", u, tool))
        return True

    def unhitch(self, unit=None):
        u = unit or self.units[self.at]
        tool = self.units.get(u.towing)
        if tool is None:
            return None
        u.towing, tool.by, u.on, tool.on = None, None, False, False
        self.events.append(("dropped", u, tool))
        return tool

    def fetch(self, tool, unit=None):
        """Has a tool brought to the tractor you're in and hitched on, for ten coins (what was on goes to the yard)."""
        u = unit or self.units[self.at]
        if u.kind.kind != "tractor" or tool.drives or tool.by == u.id or tool.by in self.driven \
                or not self.can_pay(10, CREDIT):
            return False
        self.coins -= 10
        if u.towing:
            self.park(self.unhitch(u))
        if tool.by:
            self.dismiss(self.units[tool.by])
            self.unhitch(self.units[tool.by])
        tool.x, tool.z = u.point(u.kind.hitch)
        tool.yaw = u.yaw
        return self.hitch(tool, u)

    def park(self, unit):
        """Back to the yard with it."""
        others = [(o.x, o.z) for o in self.units.values() if o is not unit and not o.by]
        for n in range(40):
            x, z, yaw = self.land.berth(n)
            if all(math.hypot(x - a, z - b) > 4.5 for a, b in others):
                break
        unit.x, unit.z, unit.yaw, unit.v = x, z, yaw, 0.0
        self._follow(unit)

    def bring(self, unit, field):
        """Has a tractor or a harvester driven to a field's gate, or a place in land.spots, with what's behind it, for
        ten coins."""
        if not self.can_pay(10, CREDIT):
            return False
        self.coins -= 10
        self.dismiss(unit)
        spot = self.land.spots.get(field)
        side = 0 if spot else 1 if field.x < 0 else -1
        for n in range(6):
            x, z = (spot[0], spot[1] + 3 - 0.5 * n) if spot else field.world(side * (field.w / 2 + 5), -10 + 7 * n)
            if all(o is unit or o.by == unit.id or math.hypot(o.x - x, o.z - z) > 15 for o in self.units.values()):
                break
        unit.x, unit.z, unit.yaw, unit.v, unit.on = x, z, 0.0 if spot else field.turn, 0.0, False
        self._follow(unit)
        return True

    def _follow(self, unit):
        t = self.units.get(unit.towing)
        if t is not None:
            t.x, t.z = unit.point(unit.kind.hitch)
            t.yaw = unit.yaw

    def hire(self, unit, field):
        """Somebody to work a field with a unit: a Hand to drive up and down it, or a Carter if there's a trailer on.
        None if there's nothing for them to do there."""
        if not unit.drives or not field.owned:
            return None
        tool = self.units.get(unit.towing)
        hand = (Carter if tool is not None and tool.kind.kind == "trailer" else Hand)(self, unit, field)
        if hand.done:
            return None
        unit.hand, unit.v = hand, 0.0
        return hand

    def dismiss(self, unit):
        if unit.hand is not None:
            unit.hand, unit.on, unit.v, unit.steer = None, False, 0.0, 0.0

    def field_at(self, x, z, more=0.0):
        return next((f for f in self.fields if f.inside(x, z, more)), None)

    def spot(self, x, z):
        """The name of the place to unload you're at, or ""."""
        return next((k for k, (a, b, r) in self.land.spots.items() if math.hypot(x - a, z - b) < r), "")

    # -- time

    def keep_straight(self, unit=None):
        """How to steer to stay along the rows of the field you're in, or straight across them: 0 when you're nowhere
        near either, or not in a field."""
        u = unit or self.units[self.at]
        f = self.field_at(u.x, u.z, 3)
        if f is None or u.v <= 0:
            return 0.0
        off = u.yaw - f.turn
        off -= round(off / (math.pi / 2)) * math.pi / 2
        return max(-1.0, min(1.0, 2.2 * off)) if abs(off) < 0.3 else 0.0

    def step(self, dt, throttle=0.0, steer=0.0):
        """A moment of it all: at most a tenth of a second at a time."""
        self._pass(dt / self.pace)
        for u in list(self.units.values()):
            u.pouring, u.busy = max(0.0, u.pouring - dt), max(0.0, u.busy - dt)
        theirs = {uid: who for who, uid in self.others.items()}
        for u in list(self.units.values()):
            if not u.drives:
                continue
            if u.id in theirs and u.hand is None:
                self._led(u, theirs[u.id], dt)
                continue
            go, turn = (throttle, steer) if u.id == self.at else (0.0, 0.0)
            if u.hand is not None:
                go, turn = u.hand.drive(dt)
                self.coins -= WAGE * dt / self.pace
                if u.hand.done:
                    self.events.append(("done", u, u.hand.field, u.hand.done))
                    self.dismiss(u)
            self._drive(u, go, turn, dt)
        self._unload(dt)

    def _drive(self, u, go, turn, dt):
        M, tool = u.kind, self.units.get(u.towing)
        top = M.speed
        working = u if M.job == "reap" else tool
        if u.on and working is not None and working.kind.work:
            T = working.kind
            pull = 1.0 if working is u else min(1.0, M.power / T.power)
            more = 1.0 if working is u else min(1.25, max(1.0, M.power / T.power / 2))
            top = T.work * (0.35 + 0.65 * pull) * more
        elif tool is not None:
            top *= 0.55 + 0.45 * min(1.0, M.power / max(1, tool.kind.power + tool.load * 6))
        if self.raining and self.field_at(u.x, u.z):
            top *= 0.85
        want = go * top if go >= 0 else go * min(top, 3.0)
        rate = 2.4 if abs(want) > abs(u.v) and want * u.v >= 0 else 5.0
        u.v += max(-rate * dt, min(rate * dt, want - u.v))
        u.steer += max(-2.6 * dt, min(2.6 * dt, turn - u.steer))
        if abs(u.v) < 1e-3 and not u.on:
            u.v = 0.0
            return
        lock = M.lock * min(1.0, 5.0 / max(5.0, abs(u.v)))
        ax, az = u.point(M.axle)
        spin = -u.v * math.tan(u.steer * lock) / M.base * dt
        way = u.yaw + spin / 2
        ax, az = ax + math.sin(way) * u.v * dt, az + math.cos(way) * u.v * dt
        u.yaw = turned(u.yaw + spin)
        u.x, u.z = ax - math.sin(u.yaw) * M.axle, az - math.cos(u.yaw) * M.axle
        if u.hand is None:
            hit = 0.0
            for end in (0.8, -0.8) if M.kind == "tractor" else (2.4, -1.6):
                dx, dz = self.land.push(*u.point(end), M.size / 2)
                for o in self.units.values():
                    if o is not u and o.drives:
                        px, pz = u.point(end)
                        d, room = math.hypot(px - o.x, pz - o.z), (M.size + o.kind.size) / 2 + 0.3
                        if d < room:
                            k = (room - d) / max(d, 0.01)
                            dx, dz = dx + (px - o.x) * k, dz + (pz - o.z) * k
                u.x, u.z, hit = u.x + dx, u.z + dz, hit + math.hypot(dx, dz)
            if hit > 1e-4:
                if abs(u.v) > 2.5:
                    self.events.append(("bump", u, abs(u.v)))
                u.v *= max(0.0, 1 - 9 * dt)
        self._behind(u, max(0.0, u.v) * dt, dt)

    def _behind(self, u, far, dt):
        """It has moved, far ahead: what's behind follows, and does its work."""
        M, tool = u.kind, self.units.get(u.towing)
        working = u if M.job == "reap" else tool
        if tool is not None:
            hx, hz = u.point(M.hitch)
            if tool.kind.wheels:                            # its own wheels follow where the hitch goes
                bx, bz = tool.point(-tool.kind.wheels)
                yaw = math.atan2(hx - bx, hz - bz)
                tool.yaw = turned(u.yaw + max(-1.25, min(1.25, turned(yaw - u.yaw))))
            else:
                tool.yaw = u.yaw
            tool.x, tool.z = hx, hz
            tool.on = u.on
        if u.on and working is not None:
            self._work(u, working, far)

    # -- work

    def tell(self, *event, every=6.0):
        """Something to say, but not over and over."""
        key, now = event[:2], self.day * 24 + self.hour
        if (now - self._told.get(key, -99)) * self.pace > every or now < self._told.get(key, -99):
            self._told[key] = now
            self.events.append(event)

    def _work(self, u, t, far):
        """What a tool does to the cells it has just gone over."""
        T, job = t.kind, t.kind.job
        if job == "bales":
            self._gather(t)
            return
        if far <= 0 or not job:
            return
        x, z = t.point(T.reach, T.off)
        f = self.field_at(x, z, T.width / 2 + 1)
        if f is None:
            return
        if not f.owned:
            self.tell("not yours", f)
            return
        across = np.linspace(-T.width / 2 + 0.12, T.width / 2 - 0.12, max(3, math.ceil(T.width / 0.45)))
        back = np.linspace(-0.25, 0.25 + far, max(2, math.ceil(far / 0.5) + 2))
        A, B = np.meshgrid(across, back)
        c, s = math.cos(t.yaw), math.sin(t.yaw)
        j, i = f.cells((x + c * A - s * B).ravel(), (z - s * A - c * B).ravel())
        if not len(j):
            return
        ok = f.can(job, t)[j, i]
        if job == "sow":
            crop = CROPS[t.seed]
            if self.season not in crop.seasons:
                self.tell("season", t.seed)
                return
            if not ok.any() and (f.soil[j, i] == STUBBLE).any():
                self.tell("not ready", f)
        elif job == "reap":
            if self.raining and ok.any():
                self.tell("wet", u)
                return
            if t.load >= T.hold - 1e-6:
                self.tell("full", u)
                return
            if not ok.any() and (f.crop[j, i] > 0).any():
                self.tell("unripe" if IDS[int(f.crop[j, i].max())] in T.crops else "wrong", u)
        elif job == "bale" and not ok.any() and (f.lying[j, i] == CUT).any():
            self.tell("damp", f)
        elif job == "mow" and not ok.any() and (f.crop[j, i] == IDS.index("grass")).any() and not f.lying[j, i].any():
            self.tell("short", f)
        j, i = j[ok], i[ok]
        n = len(j)
        if not n:
            return
        if job in ("sow", "feed"):
            cost = n * (CROPS[t.seed].seed if job == "sow" else 8) / 100
            if self.can_pay(cost, CREDIT):
                self.coins -= cost
            elif t.seed != "wheat" or job != "sow":             # (there's always somebody with a bag of wheat to spare)
                self.tell("poor", u)
                return
        t.busy = u.busy = 0.35
        f.version += 1
        if self.marks is not None:
            self.marks.append((f, j * f.w + i))
        if job in ("plough", "harrow", "cultivate"):
            f.soil[j, i] = PLOUGHED if job == "plough" else SEEDBED
            f.crop[j, i], f.grown[j, i], f.lying[j, i] = 0, 0, NOTHING
            f.rich[j, i], f.fed[j, i] = 1.0, 0
        elif job == "sow":
            f.rich[j, i] = np.where(f.soil[j, i] == SEEDBED, 1.0, 0.7)
            f.soil[j, i], f.crop[j, i], f.grown[j, i], f.fed[j, i] = SOWN, IDS.index(t.seed), 0.0, 0
        elif job == "feed":
            f.fed[j, i] = 1
            f.rich[j, i] *= 1.33
        elif job == "mow":
            f.heap[j, i], f.lying[j, i], f.dry[j, i] = f.grown[j, i] * f.rich[j, i], CUT, 0.0
            f.grown[j, i], f.tossed[j, i], f.fed[j, i], f.rich[j, i] = 0.1, 0, 0, 1.0
        elif job == "ted":
            f.tossed[j, i] = 1
        elif job == "bale":
            kind = "hay" if (f.lying[j, i] == HAY).sum() * 2 >= n else "straw"
            if t.crop != kind:
                t.crop, t.load = kind, 0.0
            t.load += float(f.heap[j, i].sum())
            f.lying[j, i], f.heap[j, i] = NOTHING, 0
            if t.load >= BALE:
                t.load -= BALE
                x, z = t.point(-3.6)
                self.bales.append([kind, x, z, t.yaw])
                self.events.append(("bale", t, kind))
        elif job == "reap":
            t.crop = t.crop if t.load > 0 else IDS[int(f.crop[j[0], i[0]])]
            same = f.crop[j, i] == IDS.index(t.crop)
            j, i = j[same], i[same]
            t.load = min(T.hold, t.load + float(f.bears()[j, i].sum()))
            f.lying[j, i] = STRAW if CROPS[t.crop].straw else NOTHING
            f.heap[j, i] = 1.0
            f.soil[j, i], f.crop[j, i], f.grown[j, i], f.fed[j, i], f.rich[j, i] = STUBBLE, 0, 0, 0, 1.0
        left = int(f.can(job, t).sum())
        if left < max(3, 0.01 * f.size):
            self.tell("worked", f, job, every=30)

    def _gather(self, t):
        """A bale trailer picks up what it passes."""
        if t.load >= t.kind.hold:
            return
        for b in self.bales:
            if (not t.load or b[0] == t.crop) and min(math.dist((b[1], b[2]), t.point(-k)) for k in (1, 4, 7)) < 3.4:
                self.bales.remove(b)
                t.crop, t.load = b[0], t.load + 1
                t.busy = 0.6
                self.events.append(("loaded", t, b[0]))
                if t.load >= t.kind.hold:
                    self.tell("full", t)
                return

    def _unload(self, dt):
        """Harvesters into trailers beside them; and at the store, the barn and the merchant's, whatever's on."""
        for u in list(self.units.values()):
            if u.load <= 0 or u.kind.job == "bale":
                continue
            who = u if u.drives else self.units.get(u.by)
            if u.kind.kind == "harvester":
                x, z = u.point(0.4, 4.4)                        # where the spout ends
                t = next((t for t in self.units.values() if t.kind.kind == "trailer" and t.kind.job != "bales"
                          and math.dist((x, z), t.point(-3.6)) < 4.2 and t.load < t.kind.hold
                          and (t.load <= 0 or t.crop == u.crop)), None)
                if t is not None:
                    n = min(u.load, 1.3 * dt, t.kind.hold - t.load)
                    t.crop, t.load, u.load = u.crop, t.load + n, u.load - n
                    u.pouring = 0.4
                    if u.load <= 1e-6:
                        u.load = 0.0
                        self.tell("emptied", u)
                    if t.load >= t.kind.hold - 1e-6:
                        self.tell("full", t)
                    continue
            if who is None or not who.on or abs(who.v) > 1.2 or not (who.hand or who.id in self.driven):
                continue
            x, z = u.point(0.0 if u.drives else -3.0)
            at = self.spot(x, z)
            loose = u.crop in CROPS
            if not at or at == "store" and not loose or at == "barn" and loose:
                if at:
                    self.tell("elsewhere", u)
                continue
            n = min(u.load, 2.2 * dt) if loose else 1
            if not loose:
                if u.pouring > 0:
                    continue
                n = 1
            u.load = max(0.0, u.load - n)
            u.pouring = 0.45
            if at == "merchant":
                self.takings = self.takings + self.sell(u.crop, n)
            else:
                self.store[u.crop] = self.store.get(u.crop, 0) + n
            if u.load <= 1e-6:
                u.load = 0.0
                self.events.append(("tipped", u, at, u.crop, self.takings))
                self.takings = 0.0
                who.on = False
                u.on = False

    def pop_events(self):
        e, self.events = self.events, []
        return e

    # -- what to do next

    def advice(self):
        """The most useful thing to do now: (a few words, the field it's about or None)."""
        have = {u.name for u in self.units.values()}
        busy = {u.hand.field.name for u in self.units.values() if u.hand}       # somebody's seeing to those
        mine = [f for f in self.fields if f.owned and f.name not in busy]
        for u in self.units.values():
            if u.hand or u.by and self.units[u.by].hand:
                continue
            if u.load > 0 and u.kind.kind == "trailer":
                what = CROPS[u.crop].title.lower() if u.crop in CROPS else u.crop
                place = "the store in the yard" if u.crop in CROPS else "the barn"
                if u.load >= u.kind.hold * 0.95:
                    return f"Take the {what} to the merchant down the lane, or to {place}", None
            if u.kind.kind == "harvester" and u.load >= u.kind.hold * 0.95:
                return f"Bring a trailer beside the {u.kind.title.lower()} to empty it", None
        for f in mine:
            name = f.growing()
            if name and name != "grass" and (f.can("reap").sum() * 4 > f.size):
                m, what = MACHINES[CROPS[name].cut].title.lower(), CROPS[name].title.lower()
                return (f"The {what} is ripe: cut it with the {m}" if CROPS[name].cut in have
                        else f"The {what} is ripe: hire a {m} for the day"), f
        if self.season != "winter":
            for f in mine:
                n = f.size
                if (f.soil == SEEDBED).sum() * 3 > n:
                    now = [c for c in self.crops if self.season in CROPS[c].seasons and CROPS[c].tool in have
                           and c != "grass"]
                    if now:
                        return f"Sow it: {' or '.join(CROPS[c].title.lower() for c in now)}", f
                    continue
                if (f.soil == PLOUGHED).sum() * 3 > n:
                    return "Harrow it, for a seedbed", f
                if (f.soil == STUBBLE).sum() * 3 > n:
                    if (f.lying == STRAW).sum() * 3 > n and "baler" in have:
                        return "Bale the straw before you plough", f
                    return "Cultivate it" if "cultivator" in have else "Plough it", f
        for f in mine:
            if (f.lying == HAY).sum() * 4 > f.size:
                return "The hay's dry: bale it" if "baler" in have else "The hay's dry: hire a baler for the day", f
            if (f.lying == CUT).sum() * 4 > f.size:
                return ("Turn the cut grass with the tedder" if "tedder" in have and f.can("ted").sum() * 4 > f.size
                        else "Let the grass dry"), f
            if f.growing() == "grass" and f.can("mow").sum() * 2 > f.size and "mower" in have:
                return "The grass is fit to mow", f
            if f.growing() not in ("", "grass") and "fertiliser" in have and f.can("feed").sum() * 2 > f.size:
                return "Spread fertiliser while the crop is young", f
        if self.bales and "bale_trailer" in have:
            return "Fetch in the bales", None
        if any(v > 0.5 for k, v in self.store.items() if k in CROPS):
            return "There's grain in the store, for when the price is good", None
        for f in mine:
            if f.growing() == "grass" and f.can("mow").sum() * 2 > f.size:
                return "The grass is fit to mow: a mower and a baler would make hay of it", f
        return "Everything's growing: sleep, or see what's for sale", None

    # -- kept

    def to_dict(self, visitors=False):
        """All of it, as plain data. visitors: with their own tractors, for a copy of it elsewhere; without, to keep."""
        units = [u.to_dict() for u in self.units.values() if visitors or not u.guest]
        have = {u["id"] for u in units}
        for u in units:
            if u["by"] not in have:
                u["by"] = None
        at = self.at if self.at in have else next(u["id"] for u in units if MACHINES[u["name"]].kind == "tractor")
        return dict(seed=self.seed, plan=self.plan, coins=self.coins, day=self.day, hour=self.hour, at=at,
                    next_id=self.next_id, units=units, bales=self.bales, store=self.store,
                    herd=self.herd, flood=self.flood, orders=self.orders, tally=self.tally,
                    fields={f.name: f.to_dict() for f in self.fields})

    @classmethod
    def from_dict(cls, d):
        farm = cls(d["seed"], d.get("plan"))
        farm.restore(d)
        return farm

    def restore(self, d):
        """Everything as to_dict() had it, on the same land."""
        for k in ("coins", "day", "hour", "at", "next_id", "store", "herd", "flood", "orders", "tally"):
            setattr(self, k, d[k])
        self.tally.setdefault("sold", {})
        self.bales = [list(b) for b in d["bales"]]
        self.units = {u["id"]: Unit.from_dict(u) for u in d["units"]}
        self.events, self._morning = [], self.day if self.hour >= MORNING else self.day - 1
        self.raining = self.falling() == "rain"
        for f in self.fields:
            f.restore(d["fields"][f.name])
