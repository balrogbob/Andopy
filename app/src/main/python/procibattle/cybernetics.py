"""Machines in people, for a Universe: parts for eight places in the body, those who fit them, and full conversion.

    p = u.places[...]
    u.surgeon(p)                       # "clinic" (a cyber city's), "alley" (one or two stations in a galaxy), or ""
    u.implants(p)                      # what's to be had there: dicts, rolled as procibattle.gear's guns are:
                                       # slot, name, rarity, level, maker, stats, value
    u.implant(p, part)                   # paid for and put in; what was there goes with the spares
    u.convert(p)                       # full conversion: everything but the brain. There's no way back
    u.refit(p, craft, hand, "borg")    # one of your crew's
    body(u)                            # what it all comes to: dict(hurt=1.2, run=1.1, health=22.0, ...)

Parts are kept in foot(u)["augments"] {slot: part}, spares (from those who've fallen) in ["spare"], and a full
conversion in ["borg"] {"power": 0 to 1}. A borg needs no air and no suit, and can wear power armour besides. What it
costs, besides the money (settings(u)["trade"]): medkits, meals and rest do nothing for you, you're mended with metal or
scrap; you run on energy (from cells, a shelter or your ship), and slow down when it's gone; and some peoples care for
you less. Standard library only.
"""
import math
import random

from . import gear, rpg

SLOTS = {  # name, what it does, what the parts are called
    "eyes": ("Eyes", "Steadier aim, and foes seen through walls", ("Ocular", "Iris", "Lens Array")),
    "arms": ("Arms", "Your guns and your cutter do more", ("Forearms", "Grip Servos", "Shoulder Set")),
    "legs": ("Legs", "Faster, higher, and falling hurts less", ("Tendons", "Striders", "Knee Pistons")),
    "spine": ("Spine", "You fire faster", ("Nerve Line", "Reflex Column", "Relay Spine")),
    "skin": ("Skin", "Every hit takes less off you", ("Weave", "Dermal Plate", "Mesh")),
    "lungs": ("Lungs", "A suit lasts longer", ("Rebreather", "Air Cells", "Bellows")),
    "heart": ("Heart", "More health, and it comes back sooner", ("Twin Pump", "Pacer", "Turbine")),
    "mind": ("Mind", "A stronger shield", ("Coprocessor", "Lattice", "Second Thought"))
}
STATS = {  # what a common part of level 1 does
    "eyes": dict(spread=-0.18, sight=14.0), "arms": dict(hurt=0.12), "legs": dict(run=0.09, jump=0.14, fall=-0.25),
    "spine": dict(rate=0.08), "skin": dict(hard=0.06), "lungs": dict(suit=-0.25), "heart": dict(health=22.0, heal=0.4),
    "mind": dict(shield=18.0)
}
HABITS = {  # each maker's little extra
    "halvard": dict(hurt=0.04), "quessa": dict(spread=-0.06), "brannock": dict(health=10.0),
    "sorrel": dict(shield=10.0), "pellin": dict(run=0.04)
}
LEGENDS = {  # what a legendary one does besides
    "eyes": (dict(sight=30.0), "Sees twice as far through walls."),
    "arms": (dict(hurt=0.15), "It doesn't know its own strength."),
    "legs": (dict(fall=-1.0), "Falling doesn't hurt you."), "spine": (dict(rate=0.12), "It moves before you do."),
    "skin": (dict(regen=1.0), "Your shield comes back twice as fast."),
    "lungs": (dict(suit=-1.0), "You needn't breathe out there."),
    "heart": (dict(wind=1.0), "Once in five minutes, what should have killed you doesn't."),
    "mind": (dict(dodge=0.15), "Now and then you just aren't where they shot.")
}
SAYS = {  # how a stat's written: words, and what it's multiplied by
    "spread": ("spread", 100, "%"), "sight": ("m seen through walls", 1, ""), "hurt": ("damage", 100, "%"),
    "run": ("running", 100, "%"), "jump": ("jumping", 100, "%"), "fall": ("harm from falls", 100, "%"),
    "rate": ("rate of fire", 100, "%"), "hard": ("less off every hit", 100, "%"), "suit": ("suit use", 100, "%"),
    "health": ("health", 1, ""), "heal": ("healing", 100, "%"), "shield": ("shield", 1, "")
}
BARE = dict(spread=1.0, hurt=1.0, run=1.0, jump=1.0, fall=1.0, rate=1.0, suit=1.0, heal=1.0, regen=1.0, health=0.0,
            shield=0.0, sight=0.0, hard=0.0, wind=0.0, dodge=0.0)
BORG = dict(spread=-0.3, hurt=0.3, run=0.35, jump=0.5, fall=-0.8, rate=0.1, health=200.0, shield=60.0, hard=0.3)
PRICE = 3500.0  # a common part's, of level 1, put in
FITTING = 600.0  # to put in one you've brought, and a tenth of what it's worth
CONVERSION = 250000.0
CREW = {"cyborg": 30000.0, "borg": 140000.0}  # one of your crew's
ALLEY = 0.78  # what a back-alley doctor asks of that,
BOTCH = 0.125, 0.7  # how often it goes wrong, and what's left of what the part does
LASTS = 2400.0  # seconds a borg's good for, on foot
PLUG = 25.0  # seconds to fill up at a shelter; three times that aboard
CELLS = 60  # that make up half of it
MEND = {"metal": 2, "scrap": 4}  # what 35 health takes, of either
STAYS = 1800.0  # seconds before there's something else to be had
WIND = 300.0
WARY = {"aumbrel": -0.15, "grown": -0.2, "league": -0.05, "engine": 0.2, "cut": 0.1}  # what they think of a borg
CHANCE = 0.01  # how many of an enemy's crew are cyborgs or borgs
SETTINGS = dict(on=True, trade=True, chance=CHANCE, robots=1.0, rogue=0.08, impostor=0.06, loiter=1.0)
TOPS = dict(chance=1.0, robots=10.0, rogue=1.0, impostor=1.0, loiter=20.0)  # the most each may be


def settings(u):
    """What may be changed: on; trade (what being a borg costs you); chance (cyborgs among enemies); robots (how many
    are looking for work); rogue (the share of robots that could turn); impostor (how often, at the edge of the map);
    loiter (how long those wait: 1 is 5 to 10 minutes by the game's clock)."""
    s = u.you.more.setdefault("cyber", {})
    for k, v in SETTINGS.items():
        s.setdefault(k, v)
    return s


def problems(some):
    """What's wrong with changes to the settings, in lines."""
    out = []
    for k, v in some.items():
        if k not in SETTINGS:
            out.append(f"cyber has no setting {k!r}: use {', '.join(SETTINGS)}")
        elif k not in TOPS:
            if not isinstance(v, bool):
                out.append(f"cyber {k} should be true or false")
        elif isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= TOPS[k]:
            out.append(f"cyber {k} should be 0 to {TOPS[k]:g}")
    return out


def _foot(u):
    from .outland import foot
    return foot(u)


# ---------------------------------------------------------------------- parts
def part(slot, level=1, rarity=None, seed=0, luck=0.0):
    """One of them: a dict."""
    r = random.Random(f"part-{slot}-{seed}")
    rarity = rarity or rpg._roll_rarity(random.Random(f"part-rarity-{slot}-{seed}-{level}"), luck)
    maker = r.choice(sorted(gear.MAKERS))
    k = (1.0 + 0.12 * (level - 1)) * gear.RARITY_POWER[rarity] * r.uniform(1 - gear.SPREAD, 1 + gear.SPREAD)
    stats = {s: v * k for s, v in STATS[slot].items()}
    for s, v in HABITS[maker].items():
        stats[s] = stats.get(s, 0.0) + v * k
    kind, says = r.choice(SLOTS[slot][2]), ""
    name = f"{gear.maker_name(maker, 'cyber')} {kind}"
    if rarity == "legendary":
        name = f"{rpg.legend(seed * 7 + list(SLOTS).index(slot))} {kind}"
        more, says = LEGENDS[slot]
        for s, v in more.items():
            stats[s] = stats.get(s, 0.0) + v
    value = PRICE * (1 + 0.35 * (level - 1)) * rpg.RARITIES[rarity]["value"] * gear.MAKERS[maker]["value"]
    return dict(slot=slot, name=name, rarity=rarity, level=level, maker=maker, seed=seed, says=says,
                stats={s: round(v, 3) for s, v in stats.items()}, value=float(round(value / 50) * 50))


def lines(p):
    """What a part does, in words."""
    out = [f"{v * SAYS[s][1]:+.0f}{SAYS[s][2]} {SAYS[s][0]}" if s != "hard" else f"{v * 100:.0f}% {SAYS[s][0]}"
           for s, v in p["stats"].items() if s in SAYS]
    return out + [p["says"]] * bool(p["says"]) + ["Badly put in: it isn't all it was"] * bool(p.get("botched"))


def augments(u):
    return _foot(u).setdefault("augments", {})


def spares(u):
    """Parts you have with you."""
    return _foot(u).setdefault("spare", [])


def salvage(u, seed, luck=0.6):
    """What's left of somebody who had machines in them: a part, now among your spares."""
    r = random.Random(f"salvage-{u.seed}-{seed}")
    p = part(r.choice(sorted(SLOTS)), r.randrange(2, 6), None, r.randrange(1 << 30), luck)
    spares(u).append(p)
    return p


# ---------------------------------------------------------------------- what it comes to
def borg(u):
    """{"power": 0 to 1}, if you're one; else None."""
    return _foot(u).get("borg") if settings(u)["on"] else None


def trades(u):
    """Whether you're a borg, with all that takes."""
    return borg(u) is not None and settings(u)["trade"]


def is_cyborg(u):
    return borg(u) is None and len(augments(u)) >= 3


def body(u):
    """All your parts together, as BARE has them: times, or besides, what's yours anyway."""
    out = dict(BARE)
    if not settings(u)["on"]:
        return out
    some = [p["stats"] for p in augments(u).values()]
    b = borg(u)
    if b is not None:
        some.append(BORG)
    for stats in some:
        for s, v in stats.items():
            out[s] = out.get(s, 0.0) + v
    out["spread"], out["suit"] = max(0.25, out["spread"]), max(0.0, out["suit"])
    out["fall"], out["hard"] = max(0.0, out["fall"]), min(0.6, out["hard"])
    if b is not None:
        out["suit"] = 0.0
        if trades(u):
            out["heal"] = 0.0
            if b["power"] <= 0:
                out["run"], out["jump"], out["rate"], out["shield"] = 0.7, 0.6, 0.6, -1e9
    return out


def most(u):
    """Your health, when you're well."""
    return 100.0 + body(u)["health"]


def shield(u):
    """How strong your own shield gets."""
    return max(0.0, 60.0 + 35.0 * _foot(u)["gear"].get("suit", 0) + body(u)["shield"])


def airless(u):
    """Whether you can do without air."""
    return body(u)["suit"] <= 0.0


def soak(u, n, rng=random):
    """What a hit still does, after the machinery."""
    b = body(u)
    return 0.0 if b["dodge"] and rng.random() < b["dodge"] else n * (1.0 - b["hard"])


def spared(u):
    """You ought to be dead: whether your heart has something to say about it."""
    f = _foot(u)
    if not body(u)["wind"] or u.time < f.get("wind", 0.0):
        return False
    f["wind"], f["health"] = u.time + WIND, max(30.0, most(u) * 0.3)
    return True


# ---------------------------------------------------------------------- keeping going
def run(u, dt, plugged=False):
    """A borg on foot for so long: its energy goes, or comes back somewhere it can plug in. Gives "low" or "flat" when
    that's just happened."""
    b = borg(u)
    if b is None:
        return ""
    was, b["t"] = b["power"], u.time
    b["power"] = max(0.0, min(1.0, was + (dt / PLUG if plugged else -dt / LASTS * b.get("thirst", 1.0))))
    if not trades(u):
        b["power"] = 1.0
    return "flat" if was > 0 >= b["power"] else "low" if was > 0.15 >= b["power"] else ""


def charge(u):
    """Energy from the cells in your pack: whether there was any to be had."""
    from .outland import spend
    b = borg(u)
    if b is None or b["power"] > 0.97 or not spend(u, {"cell": CELLS}):
        return False
    b["power"] = min(1.0, b["power"] + 0.5)
    return True


def mend(u):
    """A borg's own way of getting well: what it used ("metal" or "scrap"), or ""."""
    from .outland import spend
    f = _foot(u)
    if borg(u) is None or f["health"] >= most(u) * 0.98:
        return ""
    for g, n in MEND.items():
        if spend(u, {g: n}):
            f["health"] = min(most(u), f["health"] + 35.0)
            return g
    return ""


class Surgeons:
    """What a Universe has of it."""

    @property
    def alleys(self):
        """The stations with a doctor nobody mentions: one or two of them in a galaxy."""
        r = random.Random(f"alley-{self.seed}")
        some = sorted(p.id for p in self.places.values() if p.kind in ("port", "refinery") and p.id.count("!") == 0)
        r.shuffle(some)
        return some[:r.choice((1, 1, 2))]

    def surgeon(self, p):
        """Who there is at a place to put machines in people."""
        if p is None or not settings(self)["on"]:
            return ""
        if p.has.get("city"):
            return "clinic"
        if "_alleys" not in self.__dict__:
            self._alleys = self.alleys
        return "alley" if p.id in self._alleys else ""

    def alley_clue(self, rng=random):
        """What somebody in a bar knows of one, or None."""
        some = [self.places[i] for i in self.alleys if i in self.places]
        if not some or not settings(self)["on"]:
            return None
        p = rng.choice(some)
        self.you.more["cyber"].setdefault("heard", [])
        if p.id not in self.you.more["cyber"]["heard"]:
            self.you.more["cyber"]["heard"].append(p.id)
        return f"There's a doctor at {p.name}, in {self.systems[p.system].name}. No sign on the door. Bring money"

    def implants(self, p):
        """The parts to be had at a surgeon's: other ones every half hour."""
        how = self.surgeon(p)
        if not how:
            return []
        when = int(self.time // STAYS)
        r = random.Random(f"implants-{self.seed}-{p.id}-{when}")
        gone, out = self.you.more["cyber"].get("sold", {}).get(p.id, [when]), []
        for i in range(12 if how == "clinic" else 7):
            q = part(list(SLOTS)[i] if i < 8 and how == "clinic" else r.choice(list(SLOTS)),
                     r.choices((1, 2, 3, 4, 5), (30, 28, 22, 13, 7))[0], None, r.randrange(1 << 30),
                     0.15 if how == "clinic" else 0.7)
            if gone[0] != when or q["seed"] not in gone[1:]:
                out.append(q)
        return out

    def _asks(self, p, n):
        return float(round(n * (ALLEY if self.surgeon(p) == "alley" else 1.0) / 50) * 50)

    def implant_cost(self, p, q):
        """What putting a part in comes to: one of theirs, or one of your own."""
        return self._asks(p, FITTING + q["value"] * 0.1 if any(q is o for o in spares(self)) else q["value"])

    def implant(self, p, q):
        """It's put in: what came of it ("well" or "badly"), or "" if nothing did."""
        cost, mine = self.implant_cost(p, q), any(q is o for o in spares(self))
        if not self.surgeon(p) or cost > self.you.money or not mine and q not in self.implants(p):
            return ""
        self.you.money -= cost
        if mine:
            spares(self)[:] = [o for o in spares(self) if o is not q]
        else:
            when, sold = int(self.time // STAYS), self.you.more["cyber"].setdefault("sold", {})
            if sold.get(p.id, [None])[0] != when:
                sold[p.id] = [when]
            sold[p.id].append(q["seed"])
        q = dict(q, stats=dict(q["stats"]))
        bad = self._botched(p) and not q.get("botched")
        if bad:
            q["botched"], q["stats"] = True, {s: round(v * BOTCH[1], 3) for s, v in q["stats"].items()}
        old = augments(self).get(q["slot"])
        if old:
            spares(self).append(old)
        augments(self)[q["slot"]] = q
        f = _foot(self)
        f["health"] = min(most(self), max(f["health"], 60.0))
        self.note("augment", q["slot"])
        return "badly" if bad else "well"

    def _botched(self, p):
        return self.surgeon(p) == "alley" and self.rng.random() < BOTCH[0]

    def take_out(self, p, slot):
        """A part out again, to your spares."""
        cost = self._asks(p, FITTING)
        if not self.surgeon(p) or slot not in augments(self) or cost > self.you.money:
            return False
        self.you.money -= cost
        spares(self).append(augments(self).pop(slot))
        f = _foot(self)
        f["health"] = min(f["health"], most(self))
        return True

    def sell_part(self, p, q):
        """A spare, for a third of what it's worth."""
        if not self.surgeon(p) or not any(q is o for o in spares(self)):
            return 0.0
        spares(self)[:] = [o for o in spares(self) if o is not q]
        self.you.money += (got := round(q["value"] * (0.2 if q.get("botched") else 0.33)))
        return got

    def convert_cost(self, p):
        return self._asks(p, CONVERSION)

    def convert(self, p):
        """Everything but the brain. There's no way back. Gives "well", "badly" or ""."""
        cost = self.convert_cost(p)
        if not self.surgeon(p) or borg(self) is not None or cost > self.you.money:
            return ""
        self.you.money -= cost
        bad, f = self._botched(p), _foot(self)
        f["borg"] = {"power": 1.0, "t": self.time, "thirst": 1.6 if bad else 1.0}
        f["health"], f["shield"], f["suit"] = most(self), shield(self), 1.0
        if settings(self)["trade"]:
            for who, d in WARY.items():
                if who in self.you.likes:
                    self.you.likes[who] = max(-1.0, min(1.0, self.you.likes[who] + d))
        self.note("convert", "you")
        return "badly" if bad else "well"

    def refit_cost(self, p, h, make):
        return self._asks(p, CREW[make] - (CREW["cyborg"] if h.make == "cyborg" else 0.0))

    def refit(self, p, c, h, make):
        """One of your crew becomes a cyborg or a borg, at their own wish and your expense: whether it was done."""
        cost = self.refit_cost(p, h, make)
        if not self.surgeon(p) or c.place != p.id or h not in c.crew or h.make in ("robot", "borg", make) or \
                cost > self.you.money:
            return False
        self.you.money -= cost
        h.make, h.mood = make, min(1.0, h.mood + 0.2)
        self.note("convert", make)
        return True

    def _plugged(self, dt):
        """Aboard your ship, a borg fills up again."""
        b = borg(self)
        if b is not None and b["power"] < 1 and self.time - b.get("t", 0.0) > 5.0 and self.ship.kind not in (
                "suit", "boarding pod"):
            b["power"] = min(1.0, b["power"] + dt / (PLUG * 3))


def reach(u, a, b):
    """Whether your eyes make out somebody at b from a, whatever's between."""
    return math.dist(a, b) < body(u)["sight"]


__all__ = ["BORG", "LEGENDS", "SLOTS", "Surgeons", "airless", "augments", "body", "borg", "charge", "is_cyborg",
           "lines", "mend", "most", "part", "reach", "run", "salvage", "settings", "shield", "soak", "spared", "spares",
           "trades"]
