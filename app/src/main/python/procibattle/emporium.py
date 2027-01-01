"""Cyber cities on the map of a procibattle.universe, and the shops in them: weapons, gear and ship parts, the big
things sent on to the nearest harbour. Rules only, and a part of every Universe.

    u.cities()                                   # [Place]: towns with has["city"] (procibattle.cybercity.plan(...))
    u.shelves("parts", place)                    # [(what, name, price, large, about)]: a shop's; SHELVES
    u.purchase(("fit", "engine"), place, craft)     # "" or why not. Small things go in your pack. Large ones are sent
    to
                                                 # the system's nearest harbour, and are there DELIVERY seconds later;
                                                 # bought in a harbour, they're there at once
    u.parcels                                    # [{"what", "name", "at", "due", "ship"}]
    u.waiting(place)                             # those that have come to a harbour
    u.collect(parcel, craft)                     # fitted to a ship of yours docked there, or aboard her: "" or why not

`place` may be a harbour (port, yard or citadel) or a city. Standard library only.
"""
import math
import random

from . import cybercity, mechs

DELIVERY = 1800.0  # seconds: twelve hours by the clock on the wall
HARBOURS = ("port", "yard", "citadel", "factory", "refinery", "outpost", "genome", "anchorage")
SHELVES = {
    "arms": ("Weapons", "Side arms, rifles and what goes in them"),
    "gear": ("Gear", "What you wear and carry"),
    "parts": ("Ship parts", "Refits, drones, missiles and supplies. They're sent to the harbour"),
    "mechs": ("Vehicles", "Mechs, sent to the harbour"),
    "food": ("Provisions", "Meals, medkits and filters"),
}
LARGE = ("fit", "drone", "missiles", "mech", "supplies")
PACKS = {"cell": 120, "medkit": 1, "grenade": 2, "meal": 2, "filter": 1, "metal": 5, "circuit": 1, "glass": 5}  # at a time
CROWD = ("terran", "ocean", "city", "desert", "tundra", "jungle", "arid", "ice")  # worlds people crowd on, best first
WORDS = ("City", "Sprawl", "Heights", "Metropolis", "Reach", "Stacks")


class Emporia:
    """What a Universe has of it."""

    # ------------------------------------------------------------------ where they are
    def cities(self, system=None):
        return [p for p in self.places.values() if cybercity.is_one(p) and system in (None, p.system)]

    def _raise_cities(self, one_in=6):
        """One not far from where you start, and another for every so many systems."""
        self.you.more["cities"] = 1
        if self.cities():
            return
        keep, r = self.rng, random.Random(f"cities-{self.seed}")
        self.rng = r
        try:
            some = []
            for s in self.systems:
                if s.owner in ("", "reavers"):
                    continue
                here = [(CROWD.index(b["kind"]) + 3 * (b["moon"] >= 0), i) for i, b in enumerate(s.bodies)
                        if b["kind"] in CROWD]
                if here:
                    jumps = len(self.route(0, s.id) or range(99)) - 1
                    some.append((jumps, *min(here), s))
            near = [e for e in some if 1 <= e[0] <= 3] or some
            if not near:
                return
            picked = [min(near, key=lambda e: (e[1], r.random()))]
            left = [e for e in some if e not in picked]
            r.shuffle(left)
            while left and len(picked) < 1 + len(self.systems) // one_in:
                picked.append(left.pop())
            for _, _, body, s in picked:
                self.raise_city(s, body)
        finally:
            self.rng = keep

    def raise_city(self, s, body, km2=0.0, name=""):
        """A city on a planet of a System. km2: how large, 3 to 10; 0 is any."""
        r = self.rng
        fresh = self._namer()
        from .universe import FACTIONS
        word = fresh(FACTIONS[s.owner]["names"] if s.owner else "clipped")
        self._town(s, body, 4, fresh, name or f"{word} {r.choice(WORDS)}")
        p = self.places[s.places[-1]]
        km2 = km2 or round(3.0 + 7.0 * r.random()**1.6, 1)
        p.has["city"] = {"km2": min(cybercity.MOST, max(cybercity.LEAST, float(km2)))}
        self._fit_out(p)
        p.known = s.id == 0
        return p

    # ------------------------------------------------------------------ what's on the shelves
    def sells(self, p):
        """The SHELVES of a place that has any: a city's all of them, one or two to a shop; a harbour's together."""
        if p is None or self.regard(p.owner) < -0.4 or p.owner == "reavers":
            return []
        if cybercity.is_one(p):
            return list(SHELVES)
        return list(SHELVES) if p.kind in ("port", "yard", "citadel") else []

    def shelves(self, group, p, c=None):
        """[(what, name, price, whether it's large, a line about it)]. c: the ship parts are for, or yours."""
        from . import outland as o
        from .universe import DRONES, FITTINGS, GOODS, SHIPS, TOP
        c, f, out = c or self.ship, o.foot(self), []
        k = 1.0 - (0.10 if p is not None and self.regard(p.owner) > 0.4 else 0.0)
        if group == "arms":
            for g, v in o.GUNS.items():
                if v[6] and g not in f["guns"]:
                    out.append((("gun", g), o.GUN_NAMES[g], v[6] * k, False,
                                f"{v[0] * v[5]} a shot, {v[1]:g} a second, {v[2]} m"))
        if group == "gear":
            if not f.get("armour") and self.allows("armour"):
                out.append((("armour",), "Power armour", mechs.ARMOUR["price"] * k, False,
                            "Plate over the suit. You run faster, jump higher and hit harder"))
            for t, (name, about) in o.GEAR.items():
                n = f["gear"].get(t, 0)
                if n < len(o.GEAR_COST):  # (made up already, so all it takes is money)
                    out.append((("gear", t), f"{name}, step {n + 1}", o.GEAR_COST[n][0] * 2.2 * k, False, about))
        if group in ("arms", "gear", "food"):
            for g in {"arms": ("cell", "medkit", "grenade"), "gear": ("metal", "circuit", "glass", "filter"),
                      "food": ("meal", "medkit", "filter")}[group]:
                n = PACKS[g]
                out.append((("item", g, n), o.ITEMS[g][0] + (f", {n}" if n > 1 else ""), o.price(g) * n * k, False, ""))
        if group == "parts":
            if c is not None and c.yours and c.kind in SHIPS:
                for w, (name, share, about) in FITTINGS.items():
                    if w == "drones" and not c.bays:
                        continue
                    n = c.fit.get(w, 0) + sum(q["what"] == ["fit", w] and q["ship"] == c.id for q in self.parcels)
                    if n < TOP:
                        out.append((("fit", w), f"{name}, step {n + 1}", SHIPS[c.kind][1] * share * (n + 1) * k, True,
                                    f"{about}, for {c.name}"))
                n = self.missiles(c) - c.missiles
                if n > 0:
                    out.append((("missiles",), f"Missiles, {n}", n * 90 * k, True, f"Fills {c.name}'s racks"))
            for d, v in DRONES.items() if self.allows("drones") else ():
                out.append((("drone", d), f"Drone: {d}", v[1] * k, True, "Goes in any ship with a bay free"))
            for g in ("construction", "manufacture", "energy", "plates"):
                out.append((("supplies", g, 10), f"{GOODS[g][0] if isinstance(GOODS[g][0], str) else g}, 10 t",
                            GOODS[g][1] * 10 * 1.3 * k, True, "For the hold"))
        if group == "mechs" and p is not None:
            for kind, who, price in self.mechs_for_sale(p):
                s = mechs.spec(kind, who)
                out.append((("mech", kind, who), s.name, price * 1.04, True, s.about))
        return out

    # ------------------------------------------------------------------ buying
    @property
    def parcels(self):
        return self.you.more.setdefault("parcels", [])

    def nearest_harbour(self, p):
        """Where large things bought at a place are sent: a harbour that'll have you, in this system if there is one."""
        if p.kind in HARBOURS:
            return p
        far = None
        for hops in (0, 1, 2, 4):
            some = [q for q in self.places.values() if q.kind in HARBOURS and q.dock and q.built >= 1.0
                    and not self.hostile("you", q.owner) and len(self.route(p.system, q.system) or range(99)) -
                    1 <= hops]
            some.sort(key=lambda q: (len(self.route(p.system, q.system)), HARBOURS.index(q.kind) > 1,
                                     math.dist(q.at, p.at)))
            if some:
                far = some[0]
                break
        return far

    def purchase(self, what, p, c=None, group="", price=None, quick=1.0):
        """Buys something that's on the shelves of a place. "" or why it can't be."""
        what, c = tuple(what), c or self.ship
        row = next((q for g in ([group] if group else SHELVES) for q in self.shelves(g, p, c) if q[0] == what), None)
        if row is None:
            return "They haven't got one"
        cost = row[2] if price is None else price
        if cost > self.you.money:
            return "You haven't the money"
        if not row[3]:
            why = self._to_hand(what)
            if not why:
                self.you.money -= cost
                self.note("bought", what[0])
            return why
        to = self.nearest_harbour(p)
        if to is None:
            return "There's no harbour they could send it to"
        self.you.money -= cost
        here = to is p
        q = dict(what=list(what), name=row[1], at=to.id, due=self.time + (0.0 if here else DELIVERY * quick),
                 ship=c.id if what[0] in ("fit", "missiles") else 0, told=here)
        self.parcels.append(q)
        self.note("bought", what[0])
        if here:
            self.collect(q, c)
        return ""

    def _to_hand(self, what):
        from . import outland as o
        f = o.foot(self)
        if what[0] == "gun":
            f["guns"].append(what[1])
            f["gun"] = what[1]
        elif what[0] == "armour":
            f["armour"] = dict(on=True, plate=1.0)
        elif what[0] == "gear":
            f["gear"][what[1]] = f["gear"].get(what[1], 0) + 1
            self.note("gear", what[1])
        elif what[0] == "item":
            got = o.give(self, what[1], what[2])
            if got < what[2]:
                if got:
                    o.spend(self, {what[1]: got})
                return "There's no room in your pack"
        return ""

    def waiting(self, p):
        """What has come for you to a harbour, and hasn't been fetched."""
        return [q for q in self.parcels if p is not None and q["at"] == p.id and q["due"] <= self.time]

    def collect(self, q, c=None):
        """Has a parcel fitted, or put aboard: c, or the ship it's for, docked where it is. "" or why not."""
        what, at = q["what"], q["at"]
        if q["due"] > self.time:
            return "It isn't here yet"
        c = next((s for s in self.you.ships if s.id == q["ship"]), None) if q["ship"] else c or self.ship
        if c is None:
            self.parcels.remove(q)  # (she's gone, and what was made for her fits nothing else)
            return "The ship it was for is gone"
        if c.place != at:
            return f"{c.name} isn't docked here"
        if what[0] == "fit":
            c.fit[what[1]] = c.fit.get(what[1], 0) + 1
        elif what[0] == "missiles":
            c.missiles = self.missiles(c)
        elif what[0] == "drone":
            from . import workships
            if sum(c.drones.values()) >= c.bays or what[1] == workships.DRONE and not workships.salvages(c.kind):
                return f"{c.name} has no bay for it"
            self._new_drone(c, what[1])
        elif what[0] == "supplies":
            if c.room - c.load - (self.held() if c is self.ship else 0) < what[2]:
                return f"{c.name} hasn't the room"
            c.cargo[what[1]] = c.cargo.get(what[1], 0.0) + what[2]
        elif what[0] == "mech":
            if not c.yours or self.mech_room(c) < mechs.spec(what[1], what[2]).bulk:
                return f"{c.name} hasn't the room for it"
            self.new_mech(what[1], what[2])["ship"] = c.id
        self.parcels.remove(q)
        self.note("collected", what[0])
        return ""

    def _parcels_step(self):
        for q in self.parcels:
            if not q["told"] and q["due"] <= self.time:
                q["told"] = True
                p = self.places.get(q["at"])
                if p is None or not p.dock:  # (it's been shot to pieces: they send it to the next)
                    to = next((o for o in self.places.values() if o.kind in HARBOURS and o.dock
                               and not self.hostile("you", o.owner)), None)
                    if to is None:
                        continue
                    q.update(at=to.id, due=self.time + DELIVERY, told=False)
                    continue
                self.say(f"{q['name']} is waiting for you at {p.name}.")


__all__ = ["DELIVERY", "Emporia", "HARBOURS", "LARGE", "SHELVES"]
