"""A colossus that has come down on a planet, made into a base that stays, for procibattle.universe and
procibattle.outland. Standard library only.

    land.may_settle()                            # why where you stand won't do, or "": in one, or by one that fell
    p = land.settle_giant()                      # a Place of your own, kind "town"; p.built says how much there is of it
    u.may_make_there(p, "tank")                  # why it can't be begun, or ""
    u.make_there(p, "tank"); u.make_there(p, "fighter")    # a vehicle, or a small ship: they're done one after another

It takes COST in supplies, from the holds of whichever ships of yours are in the system. After RAISING seconds the giant
kneels in the middle of it for good, with a dock for a ship of medium size, two pads for small ones, two shops and works
that make VEHICLES and small ships out of what's in its stores. What fell stays where it fell (Universe.fallen).
"""
import math

from . import deepspace as ds, features

COST = {"construction": 40, "manufacture": 20}  # tonnes
RAISING = 240.0  # seconds
VEHICLES = {  # what one is made from, and seconds
    "tank": ({"construction": 4, "manufacture": 8}, 90.0), "builder": ({"construction": 8, "manufacture": 6}, 90.0),
    "light": ({"construction": 5, "manufacture": 12}, 120.0)
}
KNOWN = ("scout", "shuttle", "fighter")  # the small ships its own people's works can build without a design of yours
FLAT, BLEND = 200.0, 190.0  # how far round it the ground is levelled, metres
REACH = 160.0  # how near what fell you've to be
KEPT = 6
PAD = 0.18  # how far landing pads stand out of the ground


def is_one(p):
    return p is not None and bool(p.has.get("frame"))


def beside(way, radius, east, south):
    """A direction so many metres off another: Outland.put_flat."""
    e = ds.unit((way[2], 0.0, -way[0]), (1.0, 0.0, 0.0))
    return ds.unit(ds.add(ds.add(way, e, east / radius), ds.cross(way, e), -south / radius))


class Founded:
    """What a Universe has of them."""

    @property
    def fallen(self):
        """Colossi of yours that broke: [{"id", "at": [system, body, *way], "way", "who", "name"}]."""
        return self.you.more.setdefault("fallen", [])

    def fell(self, q, at):
        """A colossus of yours is a wreck there."""
        self.fallen.append({"id": q["id"], "at": list(at), "way": [float(x) for x in q["way"] or ()], "who": q["who"],
                            "name": q["name"]})
        del self.fallen[:-KEPT]

    def strongholds(self):
        return [p for p in self.places.values() if is_one(p) and p.owner == "you"]

    def supplies_in(self, system):
        """[(a ship of yours there, whose hold can be had)]"""
        return [c for c in self.you.ships if c.system == system and not c.hired and not c.agent]

    def lacks_to_settle(self, system):
        """{goods: tonnes} still wanted for one."""
        ships = self.supplies_in(system)
        lack = {g: n - sum(c.cargo.get(g, 0.0) for c in ships) for g, n in COST.items()}
        return {g: math.ceil(n) for g, n in lack.items() if n > 1e-6}

    def make_stronghold(self, system, body, way, who, name, high=0.0):
        """It's begun (what it takes comes out of the holds). Gives the Place, or None."""
        from .universe import FACTIONS
        if self.lacks_to_settle(system):
            return None
        for g, n in COST.items():
            for c in self.supplies_in(system):
                got = min(n, c.cargo.get(g, 0.0))
                if got > 0:
                    c.cargo[g] -= got
                    n -= got
        s = self.systems[system]
        b = s.bodies[body]
        way = tuple(map(float, way))
        p = self._place(s, "town", name, ds.add(b["at"], way, b["true"] / ds.SHRINK + high), "you", body, way=way,
                        size=1, has={"frame": who, "settled": 1, "high": high})
        p.style, p.known, p.built = FACTIONS[who]["style"], True, 0.0
        p.works = [["farm", 0.0, ""]]
        self._stores(p)
        for g in COST:
            p.room[g] = 160
            p.stock[g] = p.stock.get(g, 0.0)
        self.note("stronghold", p.id)
        return p

    def can_make_there(self, p):
        """[(what, whose or how it's built)]: the vehicles, and the small ships."""
        if not is_one(p) or p.owner != "you":
            return []
        out = [(k, p.has["frame"]) for k in VEHICLES] + [(k, p.looks) for k in KNOWN]
        for d in self.you.designs:
            e = d["kind"], d["style"]
            if ds.spec_of(d["kind"])["size"] == "S" and "!" not in d["kind"] and e not in out:
                out.append(e)
        return out

    def takes_there(self, what):
        return dict(VEHICLES[what][0]) if what in VEHICLES else self.to_build(what)

    def may_make_there(self, p, what, style=None):
        from .designing import QUEUE
        from .universe import GOODS
        some = [e for e in self.can_make_there(p) if e[0] == what and style in (None, e[1])]
        if not some:
            return "It makes small ships and vehicles, and only what you've a design for"
        if p.built < 1.0:
            return "The works aren't up yet"
        if len(p.slips) >= QUEUE:
            return "The works have all they can do"
        lack = self.short(p, self.takes_there(what))
        return "Short of " + " and ".join(f"{n} t {GOODS[g][0].lower()}" for g, n in lack.items()) if lack else ""

    def make_there(self, p, what, style=None):
        """Begins one. Whether it's begun."""
        from .designing import SLIP
        if self.may_make_there(p, what, style):
            return False
        style = next(e[1] for e in self.can_make_there(p) if e[0] == what and style in (None, e[1]))
        self._use(p, self.takes_there(what))
        long = VEHICLES[what][1] if what in VEHICLES else SLIP["S"]
        long /= 1.0 + 0.1 * self.you.tech.get("building", 0)
        p.slips.append(["vehicle" if what in VEHICLES else "build", what, style, long, long, 0])
        return True

    def _rolls_out(self, p, kind, who):
        """A vehicle's done: it stands outside the works."""
        b = self.systems[p.system].bodies[p.body]
        n = sum(m["at"][:2] == [p.system, p.body] for m in self.mechs)
        way = beside(p.way, b["true"], -32.0 + 16.0 * (n % 5), 158.0 + 16.0 * (n // 5 % 3))
        m = self.new_mech(kind, who)
        m["at"] = [p.system, p.body, *way]
        self.say(f"A {'light mech' if kind == 'light' else kind} is ready at {p.name}.")
        self.note("vehicle", kind)
        return m

    def _strongholds_step(self, dt):
        for p in self.places.values():
            if p.built < 1.0 and is_one(p):
                p.built = min(1.0, p.built + dt / RAISING * (1.0 + 0.02 * min(25, self.staff(p, "engineer"))))
                if p.built >= 1.0:
                    self.say(f"{p.name} is a base now: her docks are open and her works are running.")
                    self.note("settled", p.id)


class Footholds:
    """What an Outland has of them."""

    def fallen_near(self, far=REACH):
        """The one of yours that fell nearest to you here, as Universe.fallen has it, or None."""
        some = [(math.dist(f["at"][2:], self.up) * self.R, k) for k, f in enumerate(self.u.fallen)
                if f["at"][:2] == [self.system, self.body]]
        k = min(some, default=(far, None))
        return self.u.fallen[k[1]] if k[0] < far and k[1] is not None else None

    def _fallen_thing(self):
        """For near(): what fell, if a base can be made of it (Outland.use gives "fallen": the asking is a game's)."""
        from .outland import Thing
        f = self.fallen_near(REACH * 0.6)
        if f is None or self.riding:
            return []
        p = ds.add(self.p, ds.unit(self.ahead), -1.0)  # (it's the size of a hill: wherever you stand, it's in reach)
        return [Thing(f"fallen-{f['id']}", "fallen", p, f["name"], reach=2.2)]

    def may_settle(self):
        """Why no base can be made here, or ""."""
        from .universe import GOODS
        q = self.mech
        if not self.u.allows("giants"):
            return features.SAYS["giants"]
        if q is not None and (q["kind"] != "colossus" or self.dropping):
            return "That takes a colossus that's down"
        f = None if q is not None else self.fallen_near()
        if q is None and f is None:
            return "That takes a colossus: one you're in, or one that fell"
        way = self.up if q is not None else tuple(f["at"][2:])
        if any(math.dist(p.way, way) * self.R < 700 for p in self.towns):
            return "Too near the town"
        if any(math.dist(s.p, ds.mul(way, self.R)) < 190 for s in self.sites.values()):
            return "Somebody else's place"
        if self.sea and self.high(way) < 1.0:
            return "Too wet"
        lack = self.u.lacks_to_settle(self.system)
        return "Short of " + " and ".join(f"{n} t {GOODS[g][0].lower()}" for g, n in lack.items()) if lack else ""

    def settle_giant(self, name=""):
        """The colossus you're in, or the one that fell by you, is a base from now on. Gives the Place, or None."""
        if self.may_settle():
            return None
        u, q = self.u, self.mech
        if q is not None:
            way, who, called = self.up, q["who"], q["name"]
            self._leave_mech()
            if q in u.mechs:
                u.mechs.remove(q)
        else:
            f = self.fallen_near()
            way, who, called = tuple(f["at"][2:]), f["who"], f["name"]
            u.fallen.remove(f)
        gone = f["id"] if q is None else q["id"]
        for m in [m for m in self.mobs.values() if gone in (m.look.get("own"), m.look.get("fallen"))]:
            del self.mobs[m.id]
        if who not in ("league", "combine", "aumbrel", "grown", "cut", "engine"):
            who = "league"
        self._forget(way, FLAT + BLEND)
        high = self.ground.flat(_array(way), radius=FLAT, blend=BLEND)
        p = u.make_stronghold(self.system, self.body, way, who, name or f"{called}'s Rest", float(high))
        self.towns.append(p)
        near = ds.mul(way, self.R + high)
        for k in [k for k, n in self.nodes.items() if math.dist(n.p, near) < FLAT]:
            del self.nodes[k]
        if q is not None:  # (let down at its feet)
            self.go_to(self.put_flat(way, 0.0, 150.0))
        self.events.append(("stronghold", p))
        return p

    def berths(self, p):
        """[(a hifi.habitat.Place, whichever ship of yours is on it)]: one of medium size, and two small ones."""
        pads = [b for b in self.layout(p).places if b.kind.startswith("pad")]
        out = []
        for c in self.u.you.ships:
            if c.place == p.id and not c.aboard and c.id != self.u.you.ship:
                b = next((b for b in pads if b.kind == {"S": "pad", "M": "pad dock"}.get(ds.spec_of(c.kind)["size"])), None)
                if b is not None:
                    pads.remove(b)
                    out.append((b, c))
        return out

    def free_berth(self, p, size):
        """A pad for a ship of that size with nothing on it, or None."""
        taken = [b for b, _ in self.berths(p)]
        some = [b for b in self.layout(p).places if b.kind.startswith("pad") and b not in taken]
        return next((b for b in sorted(some, key=lambda b: b.r) if size == "S" or b.kind == "pad dock"), None) \
            if size in "SM" else None

    def _fell_here(self, q, m=None):
        """A colossus of yours gives way: its wreck's remembered. m: the mob it is."""
        if q["kind"] != "colossus":
            return
        way = ds.unit(m.p) if m is not None else tuple(q["at"][2:])
        self.u.fell(q, [self.system, self.body, *map(float, way)])
        if m is not None:
            m.look["fallen"] = q["id"]

    def _fallen_about(self):
        """For _around: what fell lies there still."""
        there = {m.look["fallen"]: m for m in self.mobs.values() if m.look.get("fallen")}
        for f in self.u.fallen:
            if self.cave is not None or f["at"][:2] != [self.system, self.body]:
                continue
            m = there.get(f["id"])
            if m is not None:
                m.down = min(m.down, 6.0)
            elif math.dist(f["at"][2:], self.up) * self.R < 900:
                from .mechs import spec
                s, d = spec("colossus", f["who"]), tuple(f["at"][2:])
                m = self._mob("mech", ds.mul(d, self.R + self.high(d)), 1, s.health, size=s.tall, name=f["name"],
                              look=self.mech_look("colossus", f["who"], {}, "you", fallen=f["id"]))
                m.health, m.mode, m.clip, m.down = 0.0, "down", "down", 6.0
                if f["way"]:
                    m.way = tuple(f["way"])


def _array(v):
    import numpy as np
    return np.array(v, float)


__all__ = ["COST", "Footholds", "Founded", "KNOWN", "RAISING", "VEHICLES", "beside", "is_one"]
