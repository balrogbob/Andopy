"""Asteroid stations, for procibattle.universe and procibattle.skirmish: station parts on a base that's on an asteroid
(procibattle.hideout). The first is a dock, on a neck that stands on the rock, with arms that ships come alongside; once
it's finished it's a station as any other, with a market and people, and more can be joined on to it: a factory, a
refinery, a shipyard, whatever there's room for.

    scene.may_anchor(k, "dock", foot)            # "" when the first could stand there, or why not (the rock's own axes)
    p = scene.anchor(k, "dock", foot)            # a Place: a site, till there's been enough brought
    u.free_slots(p, "factory")                   # [(part, slot)] where one would fit
    u.may_join(p, "factory", slot), u.join(p, "factory", slot)       # the next part, or why not
    u.may_part(p, i), u.part_with(p, i)          # and away with one: half of what it was made of is left
    anchorage.parts_of(p)                        # [Part]: .kind, .at, .turn (three axes), .built, .box
    scene.step_off()                             # out of the station in a suit, to the base on the rock

Parts take what they're made of bit by bit, out of the station's stores and the holds of your ships that are there, so
it can be carried in as many loads as it takes.

A station's own axes: the middle of its first dock is at 0, the rock is below, and ships lie along z, off the ends of
the arms (along x). There's no hangar: small ships come alongside too. Anchorages is what a Universe has of it,
Moorings a Scene. Pirates have them too (procibattle.clans). Standard library only, but for what a rock's shape is
asked of."""
import math
from dataclasses import dataclass

from . import deepspace as ds

KIND = "anchorage"
FIRST = ("dock", "capital")
LOW = -40.0                                              # metres: nothing but its neck is further down
CLEAR = 8.0                                              # and that much more over the rock
ROOM = 14.0                                              # metres from a base's rooms to the foot of a neck
RISE = 0.3                                               # of a rock's width: what may stand higher than the foot
LEAST = {"dock": 60.0, "capital": 120.0}                 # metres across: the smallest rocks that'll take them
MOST = 24                                                # parts to a station
NEAR = 40000.0                                           # metres: whose holds can be had
ENERGY, RENT = 7.0, 20.0                                 # tonnes a minute from solar panels; credits from homes
LINES = 2                                                # goods to a factory hall
HELD = {"dock": "SML", "capital": "SMLXLXXL"}            # the sizes of ship they hold
GAP = 8.0                                                # metres between an arm's end and a ship

# its box (half as wide, from, to, long); tonnes of construction, manufacture and energy; seconds; how many; name; about
_ROWS = {
    "dock": (30, -24, 24, 84, 160, 90, 50, 150, 2, "Large dock", "Two arms, for ships up to the size of a hauler, and "
             "the halls behind them: a market, a bar and somebody to talk to"),
    "capital": (40, -32, 32, 120, 520, 280, 130, 300, 2, "Capital dock", "The same, with arms that will hold a "
                "cruiser, a carrier or a dreadnought"),
    "factory": (64, -34, 34, 150, 280, 150, 120, 180, 4, "Factory", "Makes two goods, of your choosing"),
    "refinery": (60, -38, 38, 130, 240, 120, 80, 160, 3, "Refinery", "Ore into metal, gas into fuel"),
    "yard": (82, -38, 118, 330, 700, 400, 150, 320, 1, "Shipyard", "Builds any ship you've a design for"),
    "solar": (70, -6, 6, 120, 60, 70, 0, 60, 6, "Solar panels", "Fills energy modules"),
    "stores": (34, -34, 34, 90, 110, 50, 10, 70, 4, "Stores", "Room for a good deal more"),
    "quarters": (38, -36, 36, 70, 130, 70, 30, 90, 3, "Quarters", "People live here, and pay for it"),
    "turret": (14, -14, 14, 28, 30, 50, 14, 40, 8, "Turret", "Shoots at whoever means harm"),
}
PARTS = {k: dict(zip(("half", "low", "high", "long", "construction", "manufacture", "energy", "time", "most", "name",
                      "about"), r)) for k, r in _ROWS.items()}
ARMS = {"dock": 92.0, "capital": 150.0}                  # how far out their airlocks are
UPWARD = ("turret", "solar")                             # what goes on a roof, and has nothing beyond it
AXES = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


@dataclass
class Part:
    kind: str
    on: int                                              # which part it's joined to (-1: the rock)
    slot: str
    built: float                                         # how much of it there is
    at: tuple = (0.0, 0.0, 0.0)                          # where it's joined (a dock: its middle), the station's axes
    turn: tuple = AXES                                   # its own axes, in the station's

    done = property(lambda self: self.built >= 1.0)

    def out(self, v):
        """A place of its own, in the station's axes."""
        return tuple(a + sum(w * t[i] for w, t in zip(v, self.turn)) for i, a in enumerate(self.at))

    @property
    def box(self):
        """(low corner, high corner), in the station's axes."""
        m = PARTS[self.kind]
        a, b = (-m["long"] / 2, m["long"] / 2) if self.kind in FIRST else (0.0, m["long"])
        some = [self.out((x, y, z)) for x in (-m["half"], m["half"]) for y in (m["low"], m["high"]) for z in (a, b)]
        return tuple(tuple(f(c[i] for c in some) for i in range(3)) for f in (min, max))


def _joined(part, slot, kind):
    """(where a part that's joined to a slot of another is, and how it's turned)."""
    x, y, z = part.turn
    m, dock = PARTS[part.kind], part.kind in FIRST
    flip = tuple(-v for v in z)
    if slot in ("top", "roof"):                          # (its back to what's behind)
        at, turn = (0.0, m["high"], 0.0 if dock else m["long"] * 0.5), (x, flip, y)
    elif slot == "aft":
        at, turn = (0.0, 0.0, -m["long"] / 2), (tuple(-v for v in x), y, flip)
    else:
        at, turn = (0.0, 0.0, m["long"] / (2 if dock else 1)), part.turn
    at = part.out(at)
    if kind in FIRST:                                    # (those are told of by their middle)
        at = tuple(a + PARTS[kind]["long"] / 2 * w for a, w in zip(at, turn[2]))
    return at, turn


def would(p, kind, slot):
    """A Part as it'd be, joined to one of a station's slots."""
    i, name = slot
    return Part(kind, i, name, 0.0, *_joined(parts_of(p)[i], name, kind))


def slots_of(part):
    """The names of a part's slots."""
    if part.kind in FIRST:
        return ("fore", "aft", "top") if part.on < 0 else ("fore", "top")
    return () if part.kind in UPWARD else ("end", "roof")


def rows(p):
    return p.has.get("parts", []) if p.has else []


def parts_of(p):
    """What there is of a station, and what's being built."""
    out = []
    for kind, on, slot, built in rows(p):
        part = Part(kind, on, slot, built)
        if on >= 0:
            part.at, part.turn = _joined(out[on], slot, kind)
        out.append(part)
    return out


def is_one(p):
    return p is not None and KIND in (p.kind, p.was)


def count(p, kind):
    """How many of a kind work there."""
    return sum(r[0] == kind and r[3] >= 1.0 for r in rows(p)) if p is not None and p.kind == KIND else 0


def neck(p):
    """How far down the rock is."""
    return p.has.get("neck", 90.0)


def boxes(p):
    """What's solid of it, near enough: [(low corner, high corner)], its own axes."""
    out = [((-9.0, -neck(p), -9.0), (9.0, LOW / 2, 9.0))]
    for q in parts_of(p):
        if q.built > 0.2:
            out.append(q.box)
            if q.kind in FIRST:
                x, y, z = q.at
                out.append(((x - ARMS[q.kind], y - 5.0, z - 5.0), (x + ARMS[q.kind], y + 5.0, z + 5.0)))
    return out


def reach_of(p):
    """How far it reaches from its middle, in metres."""
    far = neck(p)
    for lo, hi in boxes(p):
        far = max(far, math.sqrt(sum(max(abs(a), abs(b))**2 for a, b in zip(lo, hi))))
    return far


def dock_for(p, size):
    """The dock that's for a ship of a size: a Part, or None."""
    some = [q for q in parts_of(p) if q.kind in FIRST and q.done and (size in "SML" or q.kind == "capital")]
    return min(some, key=lambda q: FIRST.index(q.kind), default=None)


def shape_of(p, size="L"):
    """As skirmish.SHAPES has it for other stations: "bay" None, since there's no hangar. "at": the dock's middle."""
    q = dock_for(p, size) or parts_of(p)[0]
    return {"mouth": q.at[2] + PARTS[q.kind]["long"] / 2, "bay": None, "pads": [], "arms": ARMS[q.kind],
            "long": 2 * reach_of(p), "core": PARTS[q.kind]["half"], "at": q.at}


def stand(P, size, kind, foot, ahead):
    """Where a dock would stand on a rock: (why not, how high its neck is, how it's turned in the rock's axes).
    P: places of the rock's face; ahead: which way its arms shouldn't point, more or less."""
    import numpy as np
    up = np.asarray(foot, float)
    out = float(np.linalg.norm(up))
    if out < 1.0:
        return "Not in the middle of it", 0.0, None
    up /= out
    ahead = np.asarray(ahead, float)
    ahead = ahead - up * float(ahead @ up)
    if np.linalg.norm(ahead) < 0.1:
        ahead = np.cross(up, (up[1], up[2], up[0]))
    q = ds.facing(tuple(map(float, ahead / np.linalg.norm(ahead))), tuple(map(float, up)))
    R = np.array([ds.qturn(q, e) for e in ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0))])
    rock = P @ R.T - (0.0, out, 0.0)                     # its face, from the foot
    over = float(rock[:, 1].max())
    if over > size * RISE:
        return "There's too much rock round about: find somewhere that stands out", 0.0, None
    high = max(0.0, over) - LOW + CLEAR
    for long in (420.0,) if kind == "dock" else (620.0, 1150.0, 2400.0):  # (and the ships have to have room)
        x = ARMS[kind] + long * 0.25 + GAP
        size_ = np.array((long * 0.2, long * 0.12, long * 0.52)) + 6.0
        while high < 400.0:
            v = (np.abs(rock - (0.0, high, 0.0)) - (x, 0.0, 0.0)) / size_
            if not ((v**2).sum(1) < 1.0).any():
                break
            high += 10.0
    return "", math.ceil(high), q


def _apart(a, b):
    return any(a[1][i] <= b[0][i] + 1.0 or b[1][i] <= a[0][i] + 1.0 for i in range(3))


class Anchorages:
    """What a Universe has of it."""

    def anchorages(self, owner="you"):
        return [p for p in self.places.values() if p.kind == KIND and p.owner == owner]

    def found_on(self, system, at, q, kind, high, key, owner="you", name="", built=0.0):
        """The first of a station on a rock: its Place, a site (or open at once, if it's `built`)."""
        s = self.systems[system]
        p = self._site(s, KIND, owner, tuple(at), name)
        p.has = {"rock": list(key), "q": [float(v) for v in q], "neck": float(high), "parts": [[kind, -1, "", built]]}
        p.built = built
        if built >= 1.0:
            self._opens(p)
        return p

    # ------------------------------------------------------------------ more of it
    def fits_slot(self, p, kind, slot):
        """Why a part can't be joined somewhere (slot: (which part, its slot's name)), whatever it costs, or ""."""
        some, m = parts_of(p), PARTS[kind]
        i, name = slot
        if not 0 <= i < len(some) or name not in slots_of(some[i]):
            return "There's nothing there to join it to"
        if len(some) >= MOST:
            return "There's no more to be joined onto it"
        if sum(o.kind == kind for o in some) >= m["most"]:
            return "One's all it can take" if m["most"] == 1 else f"It has {m['most']}, and can't take more"
        if any((o.on, o.slot) == (i, name) for o in some):
            return "There's something there"
        if name == "roof" and kind not in UPWARD:
            return "That's only room for a turret, or panels"
        new = Part(kind, i, name, 0.0, *_joined(some[i], name, kind))
        box = new.box
        if box[0][1] < LOW - 0.5:
            return "The rock's in the way"
        if any(n != i and not _apart(box, o.box) for n, o in enumerate(some)):
            return "There's no room for it there"
        for o in some:                                   # (the ships at the arms need theirs)
            if o.kind in FIRST and max(abs(box[0][0]), abs(box[1][0])) > ARMS[o.kind] - 2.0 and kind not in FIRST:
                return "Ships couldn't come alongside"
        return ""

    def free_slots(self, p, kind):
        """[(which part, its slot's name)] where one of a kind would fit."""
        return [(i, n) for i, o in enumerate(parts_of(p)) for n in slots_of(o) if not self.fits_slot(p, kind, (i, n))]

    def cost_of_part(self, kind, share=1.0):
        less = (1.0 - 0.06 * self.you.tech.get("building", 0)) * share
        return {g: PARTS[kind][g] * less for g in ("construction", "manufacture", "energy") if PARTS[kind][g]}

    def may_join(self, p, kind, slot):
        """Why a part can't be begun there, or ""."""
        if p is None or p.kind != KIND or p.owner != "you":
            return "That takes an asteroid station of your own"
        return self.fits_slot(p, kind, slot)

    def join(self, p, kind, slot):
        """Begins a part. Whether it did; it's built out of what there is, and what's brought."""
        if self.may_join(p, kind, slot):
            return False
        p.has["parts"] = [*rows(p), [kind, int(slot[0]), slot[1], 0.0]]
        return True

    def may_part(self, p, i):
        """Why a part can't be taken away, or ""."""
        some = rows(p)
        if not 0 < i < len(some):
            return "The station hangs on it"
        if any(r[1] == i for r in some):
            return "There's something beyond it"
        if some[i][0] == "yard" and p.slips:
            return "It's busy"
        return ""

    def part_with(self, p, i):
        """Takes one away. Half of what it was made of is left."""
        if p.owner != "you" or self.may_part(p, i):
            return False
        kind, _, _, built = rows(p)[i]
        p.has["parts"] = [[k, on - (on > i), s, b] for n, (k, on, s, b) in enumerate(rows(p)) if n != i]
        for g, n in self.cost_of_part(kind, 0.5 * built).items():
            p.stock[g] = min(p.room.get(g, 0.0), p.stock.get(g, 0.0) + n)
        self._anchor_works(p)
        self._stores(p)
        return True

    def raise_part(self, p, holds, dt, quick=1.0):
        """Some seconds' work on what's being built there, out of some holds ({good: tonnes} each). Whether there was
        anything to do it with."""
        some = rows(p)
        i = next((i for i, r in enumerate(some) if r[3] < 1.0), None)
        if i is None:
            return False
        kind, on, slot, built = some[i]
        need = self.cost_of_part(kind)
        k = min(dt / PARTS[kind]["time"] * quick * self.peace(p), 1.0 - built)
        k = min(k, *(sum(h.get(g, 0.0) for h in holds) / n for g, n in need.items()))
        if k < 1e-7:
            return False
        for g, n in need.items():
            left = n * k
            for h in holds:
                took = min(left, h.get(g, 0.0))
                if took > 0:
                    h[g] -= took
                    left -= took
                    if h[g] < 0.01 and h is not p.stock:
                        del h[g]
        built = built + k if built + k < 0.9995 else 1.0
        p.has["parts"] = [[kind, on, slot, built] if n == i else r for n, r in enumerate(some)]
        if i == 0 and p.kind == "site":
            p.built = built
        if built >= 1.0:
            if p.kind == "site":
                self._opens(p)
            else:
                self._anchor_works(p)
                self._stores(p)
                if p.owner == "you":
                    self.say(f"{p.name}: {PARTS[kind]['name'].lower()} finished.")
            self.note("part", kind)
        return True

    def part_lacks(self, p):
        """What's still to come before what's being built there is done: {good: tonnes}, beyond what's at hand."""
        r = next((r for r in rows(p) if r[3] < 1.0), None)
        if r is None:
            return {}
        holds = self.holds_at(p)
        lack = {g: n - sum(h.get(g, 0.0) for h in holds) for g, n in self.cost_of_part(r[0], 1.0 - r[3]).items()}
        return {g: n for g, n in lack.items() if n > 0.05}

    def holds_at(self, p):
        """What a station's built out of: its stores, and the holds of your ships that are there."""
        out = [p.stock] if p.kind == KIND else []
        if p.owner == "you":
            out += [c.cargo for c in self._helpers(p)]
        return out

    def _helpers(self, p):
        here = self.you.system == p.system and math.dist(self.you.at, p.at) < NEAR
        return [c for c in self.you.ships if c.system == p.system and not c.agent and not c.hired and
                (c.place == p.id or here and not c.place and not c.aboard)]

    def _anchor_works(self, p):
        """What it makes: two goods to a factory, and what a refinery does."""
        n = count(p, "factory") * LINES
        lines = [w for w in p.works if w[0].startswith("line_")][:n]
        have = {w[0] for w in lines}
        for k in ("line_construction", "line_manufacture", "line_parts", "line_food", "line_plates", "line_circuits",
                  "line_energy"):
            if len(lines) < n and k not in have:
                lines.append([k, 0.0, ""])
        old = {w[0]: w for w in p.works}
        more = [old.get(k, [k, 0.0, ""]) for k in ("refinery", "smelter", "purifier")[:count(p, "refinery") * 2]]
        p.works = lines + more

    def _anchorages_step(self, dt):
        for p in [q for q in self.places.values() if KIND in (q.kind, q.was) and q.kind != "ruin"]:
            if any(r[3] < 1.0 for r in rows(p)):
                who = [self.hurry(c) for c in self._helpers(p) if c.kind == "constructor"] if p.owner == "you" else []
                self.raise_part(p, self.holds_at(p), dt, 1.0 + max(who, default=0.0))
            if p.kind != KIND:
                continue
            n = count(p, "solar")
            if n and "energy" in p.room:
                p.stock["energy"] = min(p.room["energy"], p.stock.get("energy", 0.0) + ENERGY * n * dt / 60.0)
            if p.owner == "you" and (n := count(p, "quarters")):
                self._comes_in(RENT * n * dt / 60.0 * max(0.2, p.hull))

    def _anchor_falls(self, p, left):
        """It's been shot to pieces: there's only the first of it, and not much of that."""
        p.has["parts"] = [[rows(p)[0][0], -1, "", left]]


class Moorings:
    """What a Scene has of it."""

    def alongside(self, p, size=None):
        """Whether your ship (or one of a size) lies at an arm there, and not in a hangar."""
        return p.kind == KIND or (size or self.ship.spec["size"]) not in "SM"

    def station_on(self, k):
        """The station on a rock (a ruin or a site too), or None."""
        key = list(k.key)
        return next((p for p in self.near if is_one(p) and p.has.get("rock") == key), None) or \
            next((p for p in self.u.spots(self.system) if is_one(p) and p.has.get("rock") == key), None)

    def rock_of(self, p):
        """The rock a station's on, if it's about."""
        key = p.has.get("rock") if p.has else None
        return next((k for k in self.rocks if list(k.key) == key), None)

    def _stand(self, k, kind, foot):
        """(why not, how high the neck is, how it's turned in the rock's axes) for a dock there."""
        ahead = ds.qturn(self.base_on(k).q, (0.0, 0.0, 1.0))
        return stand(self.work_on(k).P.reshape(-1, 3), k.size, kind, foot, ahead)

    def may_anchor(self, k, kind="dock", foot=None):
        """Why a dock can't be put up on a rock (its foot at a place in the rock's axes), or ""."""
        if kind not in FIRST:
            return "It begins with a dock"
        if k.sea:
            return "Stations stand on asteroids"
        b = self.base_on(k)
        if b is None or not b.building.steps:
            return "That takes a base on the rock"
        if b.by:
            return f"It's {b.by}'s base"
        if self.station_on(k) is not None:
            return "There's a station on it"
        if k.size < LEAST[kind]:
            return f"The rock's too small: {LEAST[kind]:.0f} m across at least"
        if why := self.u.no_room(self.system):
            return why
        if foot is None:
            return ""
        if float(b.far(foot)) < ROOM:
            return f"Too near your rooms: {ROOM:.0f} m at least"
        why, high, _ = self._stand(k, kind, foot)
        if why:
            return why
        mid = tuple(v * (1 + high / size) for v in foot) if (size := ds.size(foot)) else foot
        return "What you've built is in the way" if float(b.far(mid)) < PARTS[kind]["half"] + 10.0 else ""

    def anchor(self, k, kind, foot, name=""):
        """A dock's begun on a rock that has a base of yours: its Place, or None."""
        if self.may_anchor(k, kind, foot):
            return None
        _, high, q = self._stand(k, kind, foot)
        self._keep_rock(k, self.work_on(k))              # (it stands still from now on)
        t = self.rock_turned(k)
        out = ds.add(foot, ds.qturn(q, (0.0, 1.0, 0.0)), high)
        at = self.space.move(k.at, ds.qturn(t, out))
        b = self.base_on(k)
        p = self.u.found_on(self.system, at, ds.qunit(ds.qmul(t, q)), kind, high, k.key,
                            name=name or f"{b.name.strip().title()} Station")
        p.known = True
        if p not in self.near:
            self.near = [p, *self.near]
        self.u.say(f"Work has begun on {p.name}.")
        return p

    def may_come_in(self, p, q):
        """Whether the dock can take a ship from where she is (in the station's axes): not from under the rock."""
        return p.kind != KIND or q[1] > LOW / 2 or self.suited

    def way_in(self, p, q):
        """Where to fly to next, to come in to one: out from beside the rock, then up, then in (its own axes)."""
        long, (x, y, z) = self.ship.spec["long"], self.berth_at(p)[0]
        far = reach_of(p) + long * 0.6 + 200.0
        k = self.rock_of(p)
        wide = (k.size if k is not None else 600.0) * 0.75 + long + 250.0
        flat = math.hypot(q[0], q[2])
        if q[1] > LOW / 2:
            return math.copysign(far, x), max(y, 0.0) + 40.0, z
        way = (q[0] / flat, q[2] / flat) if flat > 1.0 else (1.0, 0.0)
        return way[0] * wide, q[1] if flat < wide * 0.8 else 150.0, way[1] * wide

    def left_at(self):
        """In a suit: the station at whose arm you left your ship, or None."""
        m = self.walked if self.suited else None
        if m is None or self.movers.get(m.id) is not m:
            return None
        return next((p for p in self.near if p.kind == KIND and ds.size(ds.sub(
            self.inside(p, m.ship.at), self.quay(p, None, m.long))) < 25.0), None)

    def back_up(self, p):
        """From the rock to its station, in a suit: you're in the ship that you left at its arm."""
        m = self.walked
        if m is None or ds.size(self.space.look(p.at, m.ship.at)) > reach_of(p) + m.long + 400.0 or \
                not self.over(self.u.craft(m.craft), True):
            return False
        self._arrive(p)
        return True

    def may_step_off(self):
        """Why there's no going from where you're docked to a base on the rock, or ""."""
        p = self.u.places.get(self.docked) if self.docked else None
        if p is None or p.kind != KIND:
            return "There's no rock here"
        return "" if self.base_at(p) is not None else "There's nothing down there"

    def base_at(self, p):
        """(its rock, the Base) under a station, or None."""
        k = self.rock_of(p)
        if k is None:
            self._belts()
            k = self.rock_of(p)
        b = self.base_on(k) if k is not None else None
        return (k, b) if b is not None and b.building.steps else None

    def step_off(self):
        """Out of the station you're docked at in your suit, by the base on its rock. Your ship stays at the arm."""
        if self.may_step_off():
            return False
        p = self.u.places[self.docked]
        k, b = self.base_at(p)
        s = self.ship
        _, down = self.berth_at(p)
        s.at, s.q, s.vel = self.spot(p, down), self.turned(p), (0.0, 0.0, 0.0)
        self.u.undocked()
        self.docked, self.asked, self.auto = "", None, None
        s.sense()
        self._follow()
        if not self.walk_out():
            return False
        self.ship.at = self.space.move(k.at, ds.qturn(self.rock_turned(k), b.door(self.work_on(k))))
        self.ship.sense()
        return True


__all__ = ["ARMS", "Anchorages", "FIRST", "KIND", "MOST", "Moorings", "PARTS", "Part", "boxes", "count", "dock_for",
           "is_one", "neck", "parts_of", "reach_of", "shape_of", "slots_of",
           "would"]
