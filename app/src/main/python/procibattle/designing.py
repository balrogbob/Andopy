"""Ship designs, and research: what the people of a procibattle.universe.Universe know how to build, and how well.

You begin with the designs of a few small working ships. More are had by trade (u.buy_plans(kind), at a yard that would
sell you such a ship) or by taking a ship you've claimed or taken to pieces at a yard of your own (u.take_apart(c)). At
your yards u.lay_down(p, kind, style) builds whatever you've a design for, out of supplies; ships that build others
aboard (procibattle.founding) go by the same designs.

A hull of your own is a kind like any other, with all there is to say about it in its name:

    kind = designing.code("frigate", {"fore": 14, "wings": 2, "engine": 13, "hold": 7}, "Long Night")
    deepspace.spec_of(kind); universe.SHIPS[kind]; hifi.hulls.make(kind, "aumbrel")       # and so for everything
    u.keep(kind, "aumbrel")                                                       # among your designs, if it's sound

It's drawn by procibattle.hifi.drawn. PARTS says what can be chosen, each 0 to 20: the shape, the paint, and what's
fitted, where 10 is as the class usually has it and the whole of it may come to POINTS (more, with research).

Research: u.begin(tech) takes know-how (from scans, finds, ships taken apart, and slowly from every station of yours),
money and time. Each level of most of TECHS is worth a third of a fitting's step, in every ship you have.
"""
import functools


from . import anchorage, arcology, deepspace as ds, features, genome

# name: (what it's called, the least, the most, what's usual, the group it's in, what the ends of it are)
PARTS = {
    "nose": ("Nose", 0, 20, 5, "shape", ("sharp", "blunt")), "fore": ("Front", 0, 20, 10, "shape", ("narrow", "wide")),
    "mid": ("Middle", 0, 20, 10, "shape", ("narrow", "wide")),
    "aft": ("Stern", 0, 20, 10, "shape", ("narrow", "wide")),
    "high": ("Height", 0, 20, 10, "shape", ("flat", "tall")),
    "square": ("Edges", 0, 20, 10, "shape", ("bevelled", "square")),
    "long": ("Length", 0, 20, 10, "shape", ("short", "long")),
    "deck": ("Upper deck", 0, 20, 10, "shape", ("none", "tall")),
    "seat": ("Bridge", 0, 20, 10, "shape", ("astern", "ahead")),
    "wings": ("Pairs of wings", 0, 3, 1, "wings", ()), "span": ("Span", 0, 20, 10, "wings", ("short", "long")),
    "sweep": ("Sweep", 0, 20, 14, "wings", ("ahead", "back")), "lift": ("Slant", 0, 20, 10, "wings", ("down", "up")),
    "tips": ("Wing tips", 0, 3, 1, "wings", ("Bare", "Guns", "Pods", "Lights")),
    "fins": ("Fins", 0, 3, 2, "wings", ("None", "One", "Two", "Three")),
    "jets": ("Engines", 1, 6, 2, "shape", ()),
    "spread": ("Engines out to the sides", 0, 20, 0, "shape", ("none", "far")),
    "kit": ("Outside", 0, 3, 2, "shape", ("Bare", "Tanks", "Aerials", "Both")),
    "main": ("Paint", 0, 20, 0, "paint", ()), "second": ("Panels", 0, 20, 0, "paint", ()),
    "mark": ("Stripes", 0, 20, 0, "paint", ()), "glow": ("Lights", 0, 20, 0, "paint", ()),
    "engine": ("Engines", 0, 20, 10, "fit", "push and speed"), "turn": ("Thrusters", 0, 20, 10, "fit", "turning"),
    "hull": ("Armour", 0, 20, 10, "fit", "hull"), "shield": ("Shields", 0, 20, 10, "fit", "shields"),
    "guns": ("Guns", 0, 20, 10, "fit", "guns that fire ahead"), "turrets": ("Turrets", 0, 20, 10, "fit", "turrets"),
    "racks": ("Racks", 0, 20, 10, "fit", "missiles"), "hold": ("Hold", 0, 20, 10, "fit", "cargo"),
    "bays": ("Drone bays", 0, 20, 10, "fit", "drones"), "stride": ("Stride drive", 0, 20, 10, "fit", "stride")
}
FIT = [k for k, p in PARTS.items() if p[4] == "fit"]
POINTS = 10 * len(FIT)
MORE = 4  # points, for each level of hull design
# paint: 0 is as its people have it
HUES = [None, (0.90, 0.90, 0.88), (0.62, 0.64, 0.67), (0.34, 0.36, 0.40), (0.12, 0.12, 0.14), (0.60, 0.12, 0.10),
        (0.84, 0.28, 0.10), (0.88, 0.62, 0.14), (0.78, 0.74, 0.30), (0.42, 0.52, 0.20), (0.14, 0.38, 0.20),
        (0.10, 0.44, 0.42), (0.20, 0.60, 0.72), (0.14, 0.32, 0.62), (0.10, 0.14, 0.34), (0.34, 0.20, 0.52),
        (0.62, 0.30, 0.60), (0.82, 0.48, 0.58), (0.52, 0.36, 0.24), (0.72, 0.60, 0.44), (0.86, 0.72, 0.36)]
SIGNS = "0123456789abcdefghijk"
MOST = 24  # designs of your own
FIRST = ("scout", "shuttle", "fighter", "courier", "freighter", "miner")  # what you know from the beginning
PLANS = 0.6  # what plans cost, of what the ship does
SLIP = {"S": 60, "M": 180, "L": 480, "XL": 900, "XXL": 1500}  # seconds to build one, or to take it apart
LEARNT = {"S": 6, "M": 14, "L": 30, "XL": 55, "XXL": 90}  # know-how, from one that's taken apart
QUEUE = 6  # how much work a yard takes on at once
EXTRA = 1.25  # what somebody else's yard asks to build a hull of yours, for what the class costs
KNOWING = {"scan": 1, "find": 2, "landmark": 2, "species": 2, "system": 3, "salvage": 0}  # know-how, for what's noted
HOURLY = 6.0  # and from each station of yours
# name: (what it's called, what a level does, the most, know-how and money for the first)
TECHS = {
    "engine": ("Engines", "+4% push and speed", 6, 10, 4000), "shield": ("Shields", "+8% shields", 6, 12, 5000),
    "hull": ("Armour", "+7% hull", 6, 10, 4000), "guns": ("Gunnery", "+6% damage", 6, 14, 6000),
    "hold": ("Stowage", "+8% cargo", 6, 8, 3000), "drive": ("Stride drives", "+10% stride", 6, 10, 4000),
    "scanner": ("Sensors", "Finds things from further off", 6, 6, 2500),
    "drones": ("Drone control", "+1.7 km of reach, and more out at once", 6, 10, 4000),
    "hulls": ("Hull design", f"+{MORE} points for hulls of your own", 5, 16, 8000),
    "building": ("Building", "6% less to build ships with, and everything sooner", 5, 14, 8000),
    "breach": ("Cutting gear", "Boarding pods cut through 15% sooner", 4, 12, 6000)
}


# ------------------------------------------------------------------ hulls of your own
def code(base, parts=None, name=""):
    """The kind that a hull of your own is."""
    if base not in list(ds.CLASSES) or base == "constructor":
        raise ValueError(f"no such class to begin from: {base!r}")
    v = {k: p[3] for k, p in PARTS.items()}
    v.update(parts or {})
    signs = "".join(SIGNS[max(p[1], min(p[2], int(v[k])))] for k, p in PARTS.items())
    return f"{base}~{signs}~{clean(name) or 'Own ' + base}"


def clean(name):
    """A name as a kind can hold it."""
    return " ".join("".join(c for c in str(name) if c.isalnum() or c in " -'").split())[:22]


def is_own(kind):
    return "~" in kind


@functools.lru_cache(512)
def values(kind):
    """What was chosen for a hull of your own: {part: 0 to 20}. KeyError if it isn't one."""
    base, signs = (kind.split("~") + [""])[:2]
    if base not in list(ds.CLASSES) or base == "constructor" or any(c not in SIGNS for c in signs) or "~" not in kind:
        raise KeyError(kind)
    out = {k: p[3] for k, p in PARTS.items()}
    for (k, p), c in zip(PARTS.items(), signs):  # (an older one has fewer)
        out[k] = max(p[1], min(p[2], SIGNS.index(c)))
    return out


def points(kind):
    """How much is fitted in it."""
    v = values(kind)
    return sum(v[k] for k in FIT)


def _much(v, each=0.06):
    return 1.0 + each * (v - 10)


@functools.lru_cache(512)
def spec(kind):
    """Its line in deepspace.CLASSES."""
    v, s = values(kind), ds.CLASSES[ds.base(kind)]
    e, long = _much(v["engine"]), _much(v["long"], 0.025)
    return dict(s, long=round(s["long"] * long, 1), mass=s["mass"] * long, push=tuple(p * e for p in s["push"]),
                fast=round(s["fast"] * _much(v["engine"], 0.045)), agile=s["agile"] * _much(v["turn"]) / long,
                turn=s["turn"] * _much(v["turn"], 0.04), stride=s["stride"] * _much(v["stride"]),
                hull=round(s["hull"] * _much(v["hull"])), shield=round(s["shield"] * _much(v["shield"])))


@functools.lru_cache(512)
def row(kind):
    """Its line in universe.SHIPS: what it holds, costs, its guns and turrets."""
    from .universe import SHIPS
    v, (hold, price, guns, turrets) = values(kind), SHIPS[ds.base(kind)]
    size = "S M L XL XXL".split().index(spec(kind)["size"])
    more = [int(max(0, v[k] - 13) / 3.5) * (size + 1) for k in ("guns", "turrets")]
    guns, turrets = (int(n * min(1.0, _much(v[k])) + 0.5) + m
                     for n, k, m in ((guns, "guns", more[0]), (turrets, "turrets", more[1])))
    price = price * (0.5 + 0.5 * points(kind) / POINTS)
    return round(hold * _much(v["hold"]) + max(0, v["hold"] - 10) * 0.4 * 4**min(size, 2)), round(price, -2), \
        guns, turrets


def bays(kind, usual):
    return round(usual * _much(values(kind)["bays"], 0.1)) if is_own(kind) else usual


def racks(kind, usual):
    return round(usual * _much(values(kind)["racks"], 0.1)) if is_own(kind) else usual


class Designers:
    """The part of a Universe that has to do with all that."""

    # ------------------------------------------------------------------ what's known
    def first_designs(self, style, kinds=()):
        return [dict(kind=k, style=style) for k in dict.fromkeys((*FIRST, *kinds))]

    def design(self, kind, style=None):
        """The design you have of a kind (in that style, if it's said): {"kind", "style"}, or None."""
        return next((d for d in self.you.designs if d["kind"] == kind and style in (None, d["style"])), None)

    def styles(self):
        """The peoples' ways of building you know, by their hifi.hulls.STYLES."""
        return list(dict.fromkeys(d["style"] for d in self.you.designs))

    def bases(self):
        """The classes you know enough of to draw a hull of your own."""
        have = {d["kind"] for d in self.you.designs}
        return [k for k in ds.CLASSES if k in have and k != "constructor"]

    def budget(self):
        return POINTS + MORE * self.you.tech.get("hulls", 0)

    def unsound(self, kind, style):
        """Why a hull of your own can't be kept, or ""."""
        try:
            n = points(kind)
        except KeyError:
            return "That's no hull"
        if not self.allows("research"):
            return features.SAYS["research"]
        if ds.base(kind) not in self.bases():
            return f"You've no design of a {ds.base(kind)} to begin from"
        if style not in self.styles():
            return "You don't know how they build"
        if n > self.budget():
            return f"Too much in her: {n} of {self.budget()} points"
        if sum(is_own(d["kind"]) for d in self.you.designs) >= MOST and self.design(kind) is None:
            return f"{MOST} of them is as many as you can keep"
        return ""

    def keep(self, kind, style):
        """Puts a hull of your own among your designs."""
        if self.unsound(kind, style):
            return False
        if self.design(kind, style) is None:
            self.you.designs.append(dict(kind=kind, style=style))
            self.note("design", ds.base(kind))
        return True

    def forget(self, d):
        """Throws a hull of your own away (its ships fly on)."""
        if is_own(d["kind"]) and d in self.you.designs:
            self.you.designs.remove(d)

    def _learn(self, kind, style):
        if self.design(kind, style) is None:
            self.you.designs.append(dict(kind=kind, style=style))
            self.note("plans", kind)

    # ------------------------------------------------------------------ had by trade
    def plans_for_sale(self, p):
        """[(kind, price)] of the designs a yard would sell you."""
        if p is None or p.kind not in ("yard", "citadel") or p.owner == "you" or not self.allows("research"):
            return []
        return [(k, round(price * PLANS, -2)) for k, price in self.for_sale(p)
                if not is_own(k) and self.design(k, p.looks) is None]

    def buy_plans(self, kind):
        p = self.places.get(self.you.place)
        price = dict(self.plans_for_sale(p)).get(kind)
        if price is None or price > self.you.money:
            return False
        self.you.money -= price
        self._learn(kind, p.looks)
        return True

    # ------------------------------------------------------------------ yards of your own
    def is_yard(self, p, what="build"):
        """Whether ships are built there; what: "study", taken apart."""
        return p.kind == "yard" or self.has_module(p, "yard") > 0 or anchorage.count(p, "yard") > 0 or \
            what == "study" and self.has_module(p, "skunkworks") > 0

    def _yard(self, p, what="build"):
        if p is None or not self.is_yard(p, what) or p.owner != "you":
            return "That takes a yard of your own" + (", or skunkworks" if what == "study" else "")
        return "The yard has all it can do" if len(p.slips) >= QUEUE else ""

    def to_build(self, kind):
        """What building something takes, with what you've learnt: tonnes of supplies."""
        from .universe import build_cost
        less = 1.0 - 0.06 * self.you.tech.get("building", 0)
        return {g: round(n * less, 1) for g, n in build_cost(kind).items()}

    def may_lay_down(self, p, kind, style=None):
        """Why a yard of yours can't begin a ship, or ""."""
        from .universe import GOODS
        if why := self._yard(p):
            return why
        if self.design(kind, style) is None:
            return "You've no design for her"
        lack = self.short(p, self.to_build(kind))
        return "Short of " + " and ".join(f"{n} t {GOODS[g][0].lower()}" for g, n in lack.items()) if lack else ""

    def lay_down(self, p, kind, style=None):
        """Begins a ship at a yard of yours."""
        if self.may_lay_down(p, kind, style):
            return False
        self._use(p, self.to_build(kind))
        long = SLIP[ds.spec_of(kind)["size"]] / (1.0 + 0.1 * self.you.tech.get("building", 0))
        p.slips.append(["build", kind, self.design(kind, style)["style"], long, long, 0])
        return True

    def may_take_apart(self, c):
        """Why a ship can't be taken apart to see how she's made, or ""."""
        if not c.yours or c.agent or c.kind in ("suit", "boarding pod"):
            return "She isn't yours to take apart"
        if not self.allows("research"):
            return features.SAYS["research"]
        if why := self._yard(self.places.get(c.place), "study"):
            return why
        if c.id == self.you.ship:
            return "You came in her"
        if genome.is_ship(c.kind):
            return "Nothing in the yard will cut her"
        if self.design(c.kind, c.style) is not None:
            return "You know how she's made"
        return ""

    def take_apart(self, c):
        """Has a yard of yours take a ship to pieces: she's gone, and in the end you've the design of her."""
        if self.may_take_apart(c):
            return False
        p = self.places[c.place]
        for o in self.aboard(c):
            self.unstow(o)
        for g, n in c.cargo.items():
            if g in p.room:
                p.stock[g] = min(p.room[g], p.stock.get(g, 0.0) + n)
        self.you.ships.remove(c)
        for h in list(c.crew):
            if self.berths(self.ship, h.job):
                self.ship.crew.append(h)
        long = 1.5 * SLIP[ds.spec_of(c.kind)["size"]]
        p.slips.append(["study", c.kind, c.style, long, long, 0])
        return True

    def _slips(self, p, dt):
        """A yard's work goes on: one thing after another."""
        from .names import Names
        from .universe import Craft
        dt *= 1.0 + 0.02 * min(25, self.staff(p, "engineer"))  # (whoever's posted there lends a hand)
        while p.slips and dt > 0:
            job = p.slips[0]
            went = min(dt, job[3])
            job[3] -= went
            dt -= went
            if job[3] > 1e-6:
                return
            p.slips.pop(0)
            what, kind, style = job[:3]
            if kind == arcology.KIND:
                self._unravelled(p)
                continue
            if what == "spy":  # (procibattle.arcology)
                self._learn(kind, style)
                self.you.lore += LEARNT[ds.spec_of(kind)["size"]] * 0.5
                self.say(f"The drones are back at {p.name}. You know how to build a {ds.called(kind)} now.")
                continue
            if what == "vehicle":  # (procibattle.strongholds)
                self._rolls_out(p, kind, style)
            elif what == "study":
                self._learn(ds.base(kind) if "!" in kind else kind, style)  # (there's no building another)
                self.you.lore += LEARNT[ds.spec_of(kind)["size"]] * (3 if "!" in kind else 1)
                from .universe import build_cost
                for g, n in build_cost(kind).items():
                    if g in p.room:
                        p.stock[g] = min(p.room[g], p.stock.get(g, 0.0) + n * 0.4)
                name = ds.base(kind) if "!" in kind else ds.called(kind)
                self.say(f"The yard at {p.name} knows how to build a {name} now.")
            else:
                i, self.next = self.next, self.next + 1
                word = Names(self.rng.randrange(1 << 30), "grand").word()
                c = Craft(i, kind, style, word, p.system, p.id, base=p.id)
                self.you.ships.append(c)
                self.note("ship", kind)
                self.say(f"The {word}, {ds.called(kind)}, is ready at {p.name}.")
                self.settle(c)

    # ------------------------------------------------------------------ research
    def cost_of(self, tech):
        """(know-how, money, seconds) for the next level of something, or None when there's none."""
        _, _, top, lore, money = TECHS[tech]
        n = self.you.tech.get(tech, 0) + 1
        if n > top:
            return None
        own = sum(p.owner == "you" and p.dock for p in self.places.values())
        return round(lore * n**1.4), round(money * n**2, -2), 240.0 * n / (1 + 0.25 * min(8, own))

    def begin(self, tech):
        """Begins to look into something, if nothing's being looked into already."""
        cost, y = self.cost_of(tech), self.you
        if cost is None or y.study or not self.allows("research") or cost[0] > y.lore or cost[1] > y.money:
            return False
        y.lore -= cost[0]
        y.money -= cost[1]
        y.study = [tech, cost[2], cost[2]]
        return True

    def _research(self, dt):
        y = self.you
        own = sum(p.owner == "you" and p.dock for p in self.places.values())
        y.lore += own * HOURLY * dt / 3600.0
        if y.study:
            y.study[1] -= dt
            if y.study[1] <= 0:
                t, y.study = y.study[0], []
                y.tech[t] = y.tech.get(t, 0) + 1
                self.say(f"{TECHS[t][0]}: {TECHS[t][1]}.")
                self.note("research", t)

    def cutting(self):
        """How much of the time your boarding pods take to cut through."""
        return 0.85**self.you.tech.get("breach", 0)


__all__ = ["FIT", "FIRST", "HUES", "PARTS", "POINTS", "TECHS", "Designers", "bays", "clean", "code", "is_own",
           "points", "racks", "row", "spec", "values"]
