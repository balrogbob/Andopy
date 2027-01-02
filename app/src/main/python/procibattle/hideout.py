"""Bases of your own on asteroids and inside them, for the space game: a joinery Building that's fixed to a rock.

    sc.found_base(k, at, q, name)                    # its foot at a place in the rock's own axes, turned so: a Base
    b = sc.base_on(k)                                # a rock's Base, or None; b.building is joined and cut as any other
    sc.base_done(k)                                  # something's been built: the rock makes room for it, and it's kept
    b.air.step(dt, open)                             # who can breathe where: open, {(step, group)} of hatches that are
    sc.indoors = b.air.at(p) > 0.5                   # p in the building's axes: your suit has its air from there, then

What's hollow in it (hullparts.HOLLOW) holds air, as long as no way out of it is open: a hatch to the outside, or a hole
that's been cut. Floors in there have a pull of their own; crawlways and shafts haven't.

A base is kept with what's kept of its rock (rockwork.py), as names and numbers, and the rock's never forgotten or shot
to bits. Friends who are about are told of it."""
import math

from . import deepspace as ds, hangaring, hullparts, joinery, rockwork

COST = 5                                                 # tonnes of construction supplies for the first stone of it
ROOM = 0.25                                              # metres of rock that go round a room as it's dug
WAY = 1.8                                                # and before a hatch
VENT, FILL = 1.6, 0.35                                   # of its air in a second: out into space; from the pumps
GIRDLE = 0.9                                             # metres out from a hatch: what's beyond it
WEIGHTLESS = ("crawlway", "shaft")
STEPS = 300                                              # rows of a base in one message to a friend
COLOURS = {
    "hull": ("plating", (0.50, 0.53, 0.58)), "inside": ("composite", (0.66, 0.69, 0.73)),
    "steel": ("metal", (0.55, 0.57, 0.60)), "black": ("paint", (0.05, 0.05, 0.06)),
    "plaster": ("concrete", (0.86, 0.82, 0.72)), "white": ("paint", (0.86, 0.85, 0.82)),
    "brick": ("brick", (0.62, 0.30, 0.22)), "stone": ("blocks", (0.62, 0.60, 0.55)),
    "oak": ("boards", (0.46, 0.30, 0.16)), "pine": ("boards", (0.72, 0.55, 0.34)),
    "tiles": ("tiles", (0.62, 0.27, 0.17)), "slate": ("shingles", (0.27, 0.30, 0.36)),
    "door": ("paint", (0.10, 0.30, 0.22)), "glass": ("glass", (0.35, 0.50, 0.60)),
    "blue": ("paint", (0.16, 0.30, 0.52)), "red": ("paint", (0.60, 0.13, 0.10)),
    "yellow": ("paint", (0.85, 0.62, 0.16)), "concrete": ("concrete", (0.55, 0.55, 0.53)),
    "cloth": ("cloth", (0.40, 0.18, 0.20)), "leaves": ("plant", (0.20, 0.36, 0.13)),
    "lamp": ("lit", (1.0, 0.80, 0.52), 3.0), "neon": ("lit", (0.35, 0.75, 1.0), 3.0)
}


def plot(name="hideout"):
    """A Building with nothing of it yet."""
    return joinery.Building(name, COLOURS)


def first(name="hideout"):
    """What stands there to begin with: a room and its airlock."""
    b = plot(name)
    b.chamber((0, 0, 0), (6, 3, 5), "hull", "inside")
    b.airlock((4.7, 0, 0), (3.4, 2.8, 2.4), "hull", "inside")
    return b


class Air:
    """Where there's air in a Building, and how much (0 to 1). rooms: [(step, its void, how much)]."""
    OUT = -1

    def __init__(self, building):
        self.b, self.steps, self.rooms, self.full, self.ways, self.doors = building, None, [], [], [], {}
        self.look()

    def look(self):
        """It may have been built on."""
        if self.steps is self.b.steps:
            return
        was = {id(self.steps[i]): a for (i, _), a in zip(self.rooms, self.full)} if self.steps else {}
        self.steps = steps = self.b.steps
        self.b.things()
        parts = {i: self.b._memo.get(("hull", s)) or self.b._hull(s) for i, s in enumerate(steps)
                 if s.name in hullparts.NAMES}
        self.rooms = [(i, q.void) for i, q in parts.items() if q.void is not None]
        self.full = [was.get(id(steps[i]), 1.0) for i, _ in self.rooms]
        self.shells = [q.shells[0] for q in parts.values() if q.void is not None]
        self.ways, self.doors = [], {}                   # [(room, room)] open for good; {(step, group): the two}
        place = {i: n for n, (i, _) in enumerate(self.rooms)}
        for i, q in parts.items():
            for m in q.mouths:
                if not m.always and m.far:
                    others = {self.room(p) for p in m.far}
                    if len(others) == 1 and self.OUT not in others:
                        self.ways.append((place[i], others.pop()))
            s = steps[i]
            x, y, z = s["size"]
            if s.name == "hatch" or s.name == "hangar" and s["kind"] == "plain":
                self.doors[i, 0] = tuple(self.beyond(s, 0.0, min(y * 0.5, 1.0), e * (z / 2 + 0.2), (0, 0, e))
                                         for e in (-1, 1))
            elif s.name == "airlock":
                for g, e in enumerate((-1, 1)):
                    self.doors[i, g] = place[i], self.beyond(s, e * (x / 2 + 0.1), 1.2, 0.0, (e, 0, 0))
        for s in steps:                                  # what's been cut through its walls, and not shut again
            if s.name == "door":                         # (one of a house's: it lets the air by)
                two = [self.beyond(s, 0.0, 1.0, e * 0.2, (0, 0, e)) for e in (-1, 1)]
                if two[0] != two[1]:
                    self.ways.append(tuple(two))
            if s.fields.get("how") == "cut" and s.name in joinery.PRIMITIVES:
                q = joinery.shape_of(s).moved(s.matrix)
                some = {self.room(p) for p in _spots(q)}
                ins = some - {self.OUT}
                if self.OUT in some and ins and not any(h.holds(p) for p in _spots(q) for h in self.shells):
                    some = ins
                self.ways += [(n, self.OUT) for n in ins if self.OUT in some]

    def beyond(self, s, x, y, z, way):
        """The room on one side of a hatch: looked for a little way out from it."""
        for k in range(8):
            p = (s.matrix @ (x + way[0] * GIRDLE * k / 8, y, z + way[2] * GIRDLE * k / 8, 1.0))[:3]
            n = self.room(p)
            if n != self.OUT:
                return n
        return self.OUT

    def room(self, p):
        """Which of the rooms a place is in, or OUT."""
        return next((n for n, (_, v) in enumerate(self.rooms) if v.holds(p)), self.OUT)

    def kind(self, p):
        """What a place is in: "chamber", "crawlway"..., or ""."""
        n = self.room(p)
        return self.steps[self.rooms[n][0]].name if n != self.OUT else ""

    def at(self, p):
        """How much air there is at a place."""
        n = self.room(p)
        return self.full[n] if n != self.OUT else 0.0

    def together(self, open_=()):
        """Which rooms have the same air: a number for each, and the numbers of those that are open to space."""
        of = list(range(len(self.rooms) + 1))            # (the last is OUT)

        def top(n):
            while of[n] != n:
                n = of[n]
            return n

        for a, b in [*self.ways, *(self.doors[d] for d in open_ if d in self.doors)]:
            of[top(a)] = top(b)
        return [top(n) for n in range(len(self.rooms))], top(self.OUT)

    def step(self, dt, open_=()):
        """A while goes by. True if air's rushing out somewhere."""
        self.look()
        of, out = self.together(open_)
        loses = False
        for group in set(of):
            some = [n for n, g in enumerate(of) if g == group]
            mid = sum(self.full[n] * self._big(n) for n in some) / sum(self._big(n) for n in some)
            if group == out:
                loses |= mid > 0.05
                air = max(0.0, mid - VENT * dt)
            else:
                air = min(1.0, mid + FILL * dt)
            for n in some:
                off = self.full[n] - mid                 # (it takes a moment till it's the same in all of them)
                off = off * max(0.0, 1.0 - dt * 4.0) if abs(off) > 0.02 else 0.0
                self.full[n] = max(0.0, min(1.0, air + off))
        return loses

    def _big(self, n):
        x, y, z = self.steps[self.rooms[n][0]]["size"]
        return max(0.1, x * y * z)


def _spots(q):
    """The corners of a shape, drawn in a hair, and its middle."""
    out = []
    for c in q.pieces:
        pts = {tuple(round(v, 4) for v in p) for f in c.sides for p in f.points}
        mid = tuple(sum(p[k] for p in pts) / len(pts) for k in range(3))
        out += [mid] + [tuple(m + (v - m) * 0.98 for v, m in zip(p, mid)) for p in pts]
    return out


class Base:
    """One. at, q: where its foot is in the rock's own axes, and how it's turned."""

    def __init__(self, building, at, q, by=""):
        self.building, self.at, self.q, self.by = building, tuple(map(float, at)), tuple(map(float, q)), by
        self.air, self.dug, self._box = Air(building), {}, None

    name = property(lambda self: self.building.name)

    def of(self, p):
        """A place of the rock's, in the building's axes."""
        return ds.qback(self.q, ds.sub(tuple(map(float, p)), self.at))

    def out(self, p):
        """And the other way."""
        return ds.add(self.at, ds.qturn(self.q, tuple(map(float, p))))

    def door(self, work):
        """Where somebody in a suit would stand outside it, in the rock's axes: by an airlock if there's room there,
        else over its top. work: the rock's Work."""
        some = [(s.matrix @ (e * (s["size"][0] / 2 + 1.6), 1.2, 0.0, 1.0))[:3] for s in self.building.steps
                if s.name == "airlock" for e in (-1, 1)]
        for p in some:
            out = self.out(p)
            if self.air.room(p) == Air.OUT and float(work.face([out])[0]) > 1.0:
                return out
        way = ds.unit(self.at, (0.0, 1.0, 0.0))
        for n in range(200):
            p = ds.add(self.at, way, 2.0 + n)
            if self.far(p) > 2.0 and float(work.face([p])[0]) > 1.5:
                return p
        return p

    def far(self, p):
        """How far outside all of it a place of the rock's is: metres from its box."""
        if not self.building.steps:
            return ds.size(self.of(p))
        if self._box is None or self._box[0] is not self.building.steps:
            self._box = self.building.steps, self.building.bounds
        lo, hi = self._box[1]
        return ds.size(tuple(max(a - v, v - b, 0.0) for a, v, b in zip(lo, self.of(p), hi)))


class Bases:
    """What a Scene has of them, over rockwork.Rocks."""
    indoors = False

    def base_on(self, k):
        """A rock's Base, or None."""
        r = self.rock_kept(k) if k is not None else None  # (by its record, whether it's about or not)
        d = (r or {}).get("base")
        if not d:
            return None
        if not hasattr(self, "_bases"):
            self._bases = {}
        b = self._bases.get(k.key)
        if b is None or b[0] is not d:
            try:
                made = joinery.rebuild(d["of"])
            except joinery.JoineryError:
                made = plot(str(d.get("name", "hideout"))[:40])
            b = self._bases[k.key] = d, Base(made, d["at"], d["q"], d.get("by", ""))
        return b[1]

    def may_found(self, k):
        """Why there can't be a base on a rock, or ""."""
        if k.size < 25.0:
            return "It's too small to build on"
        b = self.base_on(k)
        if b is not None:                                # (one that's nothing yet can be begun elsewhere)
            return "There's one on it" if b.building.steps else ""
        m = self.walked
        if self.supplies(m) < COST:
            return f"It takes {COST} t of construction supplies, in your ship"
        return ""

    def supplies(self, m=None):
        """Tonnes of what bases are begun with, in the ship you've left."""
        m = m or self.walked
        c = self.u.craft(m.craft) if m is not None else None
        return c.cargo.get("construction", 0.0) if c is not None else 0.0

    def found_base(self, k, at, q, name="hideout", free=False):
        """A base is begun: its Base, or None. It has nothing yet."""
        if not free and self.may_found(k):
            return None
        if not free:
            c = self.u.craft(self.walked.craft)
            c.cargo["construction"] -= COST
        self._keep_rock(k, self.work_on(k))["base"] = {
            "name": name, "at": list(map(float, at)), "q": list(map(float, q)), "of": joinery.strip(plot(name)),
            "by": "", "spot": list(ds.sub(k.at, self.u.places[k.key[0]].at)), "system": self.system}
        self.u.note("base", name)
        return self.base_on(k)


    def base_done(self, k):
        """Something's been built: what's hollow has the rock out of it, and it's all kept. {good: tonnes}."""
        b = self.base_on(k)
        got = {}
        for s in b.building.steps if not k.sea else ():
            if s.name not in (*hullparts.HOLLOW, *hullparts.SETS) or b.dug.get(id(s)) is s:
                continue
            b.dug[id(s)] = s                             # (held on to: no other has its number then)
            for g, n in (self._make_room(k, b, s) or {}).items():
                got[g] = got.get(g, 0.0) + n
        for gate in hangaring.gates(b) if not k.sea else ():                  # (and ships have to get to a hangar)
            s = b.building.steps[gate.step]
            if b.dug.get((id(s), "lane")) is s:
                continue
            b.dug[id(s), "lane"] = s
            far = min(70.0, 1.5 * gate.wide)
            for g, n in (self.dig_rock(k, gate.out((0.0, gate.high / 2, far / 2)), 0.0, (
                    (gate.wide / 2 + ROOM, gate.high / 2 + ROOM, far / 2), gate.q)) or {}).items():
                got[g] = got.get(g, 0.0) + n
        d = self.rock_kept(k)["base"]
        d["of"], d["name"] = joinery.strip(b.building), b.name
        if k.sea:
            self._shaped(k)
        self.send_base(k.key)
        m = self.walked
        if m is not None:                                # (the ore goes across, as what's cut by hand does)
            for g, n in got.items():
                if g and n > 0:
                    self.u.gain(g, n, self.u.craft(m.craft))
        return got

    def _make_room(self, k, b, s):
        x, y, z = (v + 2 * ROOM for v in s["size"])
        if s.name == "airlock":                          # (its hatches have to open on something)
            x += 2 * WAY
        elif s.name in hullparts.SETS:                   # (and a window on something further off than the glass)
            z = 2 * (WAY if s.name != "hangar" else max(WAY, min(12.0, 0.8 * s["size"][0])))
        mid = b.out((s.matrix @ (0.0, s["size"][1] / 2, 0.0, 1.0))[:3])
        q = ds.qunit(ds.qmul(b.q, _quat(s.matrix)))
        return self.dig_rock(k, mid, 0.0, ((x / 2, y / 2, z / 2), q))

    def send_base(self, key):
        """Friends who are here are told how it stands."""
        r = self._worked().get(rockwork.name_of(tuple(key))) or {}
        d = r.get("base")
        if self.u.shared is None or not d:
            return
        of, rows = d["of"], d["of"]["steps"]
        head = {**{n: v for n, v in d.items() if n != "of"}, "of": {n: v for n, v in of.items() if n != "steps"}}
        n = max(1, math.ceil(len(rows) / STEPS))
        for i in range(n):
            self.u.shared.put("base", list(key), r["turn"], i, n, head if i == 0 else None,
                              rows[i * STEPS:(i + 1) * STEPS])

    def hear_base(self, key, turn, i, n, head, rows, by=""):
        """A friend's, a part at a time. Nothing that's wrong with it gets in: joinery.rebuild checks all of it."""
        key = (str(key[0]), *map(int, key[1:]))
        if not hasattr(self, "_parts"):
            self._parts = {}
        if i == 0:
            self._parts[key] = [head, []]
        p = self._parts.get(key)
        if p is None or not 0 <= i < n <= 64 or len(rows) > STEPS:
            return
        p[1] += rows
        if i < n - 1:
            return
        del self._parts[key]
        d = p[0]
        sea = d.get("sea")
        if (key[0] == "sea") != bool(sea):
            raise ValueError("neither rock nor sea")
        of = dict(d["of"], steps=p[1])
        joinery.rebuild(of)
        at, q, spot = ([float(v) for v in d[w]] for w in ("at", "q", "spot"))
        if [len(at), len(q), len(spot)] != [3, 4, 3] or not all(math.isfinite(v) for v in spot) or \
                not all(math.isfinite(v) and abs(v) < 1e4 for v in at + q) or \
                not sea and key[0] not in self.u.places:
            raise ValueError("nowhere on a rock")
        r = self._worked().setdefault(rockwork.name_of(key), {"key": list(key), "turn": turn,
                                                              "mined": self.mined.get(key, 0.0)})
        r["base"] = {"name": str(d["name"])[:40], "at": at, "q": list(ds.qunit(tuple(q))), "of": of,
                     "by": str(d.get("by") or by)[:40], "spot": spot,
                     "system": self.u.places[key[0]].system if not sea else self.system}
        if sea:
            from . import seaholds
            r["base"]["sea"] = seaholds.heard(sea, len(self.space.bodies) - 1)
            self._same_rocks(self.rocks)

    def bases(self, system=None):
        """[(where on the chart, its name, whose it is: "" for yours)] of the bases in a system (this one)."""
        system = self.system if system is None else system
        out = []
        for r in self._worked().values():
            d, p = r.get("base"), self.u.places.get(r["key"][0])
            sea = d.get("sea") if d and d["system"] == system == self.system else None
            if sea and sea["body"] + 1 < len(self.space.bodies):
                b = self.space.bodies[sea["body"] + 1]
                out.append((b.above(b.outside(tuple(sea["way"])), sea["high"]), d["name"], d["by"]))
            if d and p is not None and d["system"] == system:
                out.append((ds.add(p.at, tuple(d["spot"])), d["name"], d["by"]))
        return out


def _quat(m):
    """The quaternion of a matrix that only turns."""
    return ds.facing(tuple(float(m[k][2]) for k in range(3)), tuple(float(m[k][1]) for k in range(3)))


__all__ = ["Air", "Base", "Bases", "COST", "first", "plot"]
