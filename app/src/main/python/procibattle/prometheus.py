"""The Prometheus, for procibattle.universe and procibattle.skirmish: the one ship nobody can buy, build or take, that
whoever beats the grey (procibattle.hollow) finds waiting for them in the middle of the hollow world.

    c = u.prometheus()                         # the Craft, once she's yours, or None
    u.pocket(c)                                # (how much of her pocket is full, how much there is: POCKET)
    u.stow(small, c), u.unstow(small)          # in harbour, as with any carrier
    u.on_pads(c), u.to_pad(o), u.to_pocket(o)  # one medium and two small ships stand on her open deck
    u.may_beam(p, o), u.beam(p, o)             # from a Genome station with a gate module, wherever she may be
    u.beam_back(p, o)                          # and to it

    sc.beamable()                              # the movers of yours that are near enough, and fit
    sc.beam_in(m), sc.beam_out(o)              # into the pocket, and out of it, between the prongs of her bows
    sc.take_gun("port"), sc.take_gun("")       # to sit at one of her two big turrets, and leave it: "port" is quick,
                                               # "starboard" fires flak

She's a large ship that flies like a medium one, made to keep fighters off: quick light guns, FLAK that goes off in the
middle of them, heavy shields, and a drone bay that makes a drone every hour out of nothing at all. The pocket is a
place that isn't here: it holds POCKET small ships, and a medium one takes the room of ten. Like Genome Corp's ships
she can't be destroyed for good: what's left of her is brought in, and is whole again in a day.

Flagship is what a Universe has of it, Pocketry a Scene. Standard library only.
"""
import math

from . import deepspace as ds

add, sub, mul, dot, size, unit = ds.add, ds.sub, ds.mul, ds.dot, ds.size, ds.unit
ZERO = (0.0, 0.0, 0.0)
KIND = "prometheus"
NAME = "Prometheus"
STYLE = "aumbrel"  # (what's nearest to how she's made: she's drawn her own way)
POCKET = 200
WEIGHS = {"S": 1, "M": 10}
PADS = ("M", "S", "S")  # on her deck
SPOTS = ((0.0, 0.0, -46.0), (17.0, 0.0, 12.0), (-17.0, 0.0, 12.0))  # where, her own axes: her deck's at 0
STANDS = 100.0  # metres: a longer one goes in the pocket and nowhere else
BAYS, OUT = 16, 8  # drones aboard, and out at once
EVERY = ds.HOUR  # and how long she takes to make one
BEAM = 5000.0  # metres
WAIT = 2.5  # seconds from one to the next
RING = (0.0, 0.0, 92.0)  # where they go in and come out
# damage, shots a second, how fast, how far, how big it's drawn: her fixed guns, and her turrets
GUNS = (26.0, 8.0, 2500.0, 3800.0, 0.7)
TURRET = (13.0, 5.0, 2400.0, 3400.0, 0.5)
FLAK = (3600.0, 0.55, 120.0, 260.0)  # how far, seconds between, damage in the middle of it, how wide
SEATS = {"port": "The port gun", "starboard": "The starboard flak"}


def guns_of(kind, usual):
    """What a class of ship's fixed guns do, where others of its size have these."""
    return GUNS if kind == KIND else usual


def turrets_of(kind, usual):
    return TURRET if kind == KIND else usual


def hold_of(i):
    """Where the i-th of her pads is, and how what stands there is turned."""
    return SPOTS[i], (1.0, 0.0, 0.0, 0.0)


def weighs(c):
    """How much of the pocket a Craft takes, or None if it's too big for it."""
    return WEIGHS.get(ds.spec_of(c.kind)["size"])


class Flagship:
    """What a Universe has of it."""

    def prometheus(self):
        return next((c for c in self.you.ships if c.kind == KIND), None)

    def _prize(self):
        """The grey are beaten: she's where you are, if that's the hollow world, in or out, or waits in there for you.
        The Craft, or None. A Scene has her come alongside as soon as you're out in a ship (see _comes_to)."""
        if not self.allows("prometheus") or self.prometheus() is not None:
            return None
        h = self.hollow
        inside = h["inside"] if h and h["inside"] >= 0 else self.you.system
        there = self.you.system if not h or self.you.system in (inside, h["system"]) else inside
        i, self.next = self.next, self.next + 1
        from .universe import Craft
        c = Craft(i, KIND, STYLE, NAME, there, drones={"combat drone": OUT}, flights={"combat drone:guard": OUT})
        well = next((p for p in self.places.values() if h and p.system == there and p.was == "well"), None)
        c.at = add(well.at, (9000.0, -30000.0 if there == inside else 30000.0, 0.0)) if well is not None else \
            add(self.places[self.systems[there].places[0]].at, (0.0, 9.0e4, 2.0e5))
        c.missiles = self.missiles(c)
        self.you.ships.append(c)
        self.you.more["prometheus"] = {"since": self.time, "made": self.time, "waits": True}
        self.say("Something opens by the hollow world, where there was nothing to open. A ship comes out of it by "
                 "herself, puts her lights on, and looks for you. She's called the Prometheus, and she's yours.")
        self.note("prometheus")
        return c

    # ------------------------------------------------------------------ the pocket, and the deck
    def pocket(self, c):
        """(how much of it is full, how much there is)."""
        return sum(weighs(o) or 0 for o in self.aboard(c) if not o.pad), POCKET

    def on_pads(self, c):
        """[whoever stands on each of her pads, or None]."""
        out = [None] * len(PADS)
        for o in self.aboard(c):
            if o.pad:
                out[o.pad - 1] = o
        return out

    def free_pad(self, c, o):
        """The number (from 1) of a pad of hers a ship could stand on, or 0."""
        z = ds.spec_of(o.kind)
        if z["long"] > STANDS:
            return 0
        some = self.on_pads(c)
        return next((i + 1 for i, s in enumerate(PADS) if s == z["size"] and some[i] is None), 0)

    def fits_pocket(self, o, c):
        n = weighs(o)
        return n is not None and o is not c and not self.aboard(o) and self.pocket(c)[0] + n <= POCKET

    def _held_by_her(self, o, c):
        """For fits(): whether there's room for a ship at all."""
        return o is not c and not self.aboard(o) and bool(self.free_pad(c, o) or self.fits_pocket(o, c))

    def to_pad(self, o):
        """Out of the pocket, and onto the deck. Why not, or ""."""
        c = self.craft(o.aboard)
        if c is None or c.kind != KIND:
            return "She isn't aboard the Prometheus"
        if o.pad:
            return "She's on the deck already"
        n = self.free_pad(c, o)
        if not n:
            return "She's too long for the deck" if ds.spec_of(o.kind)["long"] > STANDS else \
                "The pads for ships of her size are taken"
        o.pad = n
        return ""

    def to_pocket(self, o):
        """Off the deck, and into the pocket. Why not, or ""."""
        c = self.craft(o.aboard)
        if c is None or c.kind != KIND:
            return "She isn't aboard the Prometheus"
        if not o.pad:
            return "She's in there already"
        if not self.fits_pocket(o, c):
            return "The pocket's full"
        o.pad = 0
        return ""

    # ------------------------------------------------------------------ from a station with a gate
    def _gate_at(self, p):
        """Why a station's gate is no use, or ""."""
        c = self.prometheus()
        if c is None:
            return "There's only one ship at the other end of it, and she isn't yours"
        if p is None or p.owner != "you" or p.kind != "genome" or not self.has_module(p, "gate"):
            return "That takes a Genome station of yours with a gate"
        from . import genome
        return "She's laid up, and her pocket with her" if genome.laid(c) else ""

    def may_beam(self, p, o):
        """Why a ship that's docked at a station can't be sent into her pocket, or ""."""
        if why := self._gate_at(p):
            return why
        if o.place != p.id or o.aboard:
            return "She isn't docked there"
        if o.id == self.you.ship:
            return "You came in her"
        if o.agent or o.hired or o.lent:
            return "She isn't yours to send"
        if weighs(o) is None:
            return "She's too big for the pocket"
        if self.aboard(o):
            return "There are ships aboard her"
        return "" if self.fits_pocket(o, self.prometheus()) else "The pocket's full"

    def beam(self, p, o):
        """Whether she's gone: into the pocket, wherever the Prometheus may be."""
        if self.may_beam(p, o):
            return False
        c = self.prometheus()
        o.aboard = o.home = c.id
        o.pad, o.order, o.task, o.at = 0, "aboard", "", ()
        self._with_her(c)
        self.note("beam", o.kind)
        return True

    def may_beam_back(self, p, o):
        """Why a ship in the pocket can't be sent to a station with a gate, or ""."""
        if why := self._gate_at(p):
            return why
        c = self.prometheus()
        if o.aboard != c.id:
            return "She isn't aboard the Prometheus"
        most, n = self.ship_room(p)
        return "" if n < most else "There's no room for her there"

    def beam_back(self, p, o):
        if self.may_beam_back(p, o):
            return False
        o.aboard = o.home = o.pad = 0
        o.order, o.task, o.place, o.system, o.at = "stay", "", p.id, p.system, ()
        self.note("beam", o.kind)
        return True

    # ------------------------------------------------------------------ as time goes by
    def _forge(self):
        """A drone an hour, out of nothing at all."""
        c = self.prometheus()
        if c is None:
            return
        q = self.you.more.setdefault("prometheus", {"since": self.time, "made": self.time})
        if sum(c.drones.values()) >= c.bays:
            q["made"] = self.time
        while self.time - q["made"] >= EVERY and sum(c.drones.values()) < c.bays:
            q["made"] += EVERY
            c.drones["combat drone"] = c.drones.get("combat drone", 0) + 1

    def next_drone(self):
        """Seconds till she's made another, or None when there's no room for one."""
        c, q = self.prometheus(), self.you.more.get("prometheus")
        if c is None or not q or sum(c.drones.values()) >= c.bays:
            return None
        return max(0.0, q["made"] + EVERY - self.time)


class Pocketry:
    """What a Scene has of it."""

    def _pocket_start(self):
        self.seat, self._beaming, self._flaks = "", 0.0, {}

    # ------------------------------------------------------------------ in and out
    def _beams(self):
        """Why nothing can be beamed just now, or ""."""
        s = self.ship
        if self.u.ship.kind != KIND or self.suited or self.podded:
            return "That takes the Prometheus"
        if self.docked or s.landed:
            return "Not in harbour"
        if s.stride > 2000 or getattr(self, "held", False):
            return "Not while she's striding" if s.stride > 2000 else "Something's holding her"
        return "One moment" if self._beaming > 0 else ""

    def beamable(self):
        """The movers of yours that are near enough to be beamed in, and fit; nearest first."""
        u, out = self.u, []
        if u.ship.kind != KIND:
            return out
        for m in self.movers.values():
            o = u.craft(m.craft) if m.craft else None
            if o is not None and not o.hired and size(m.last) < BEAM and u.fits_pocket(o, u.ship):
                out.append(m)
        return sorted(out, key=lambda m: size(m.last))

    def beam_in(self, m):
        """One of your ships goes into the pocket, with whoever's aboard her. Why not, or ""."""
        if why := self._beams():
            return why
        if m not in self.beamable():
            return "She's too far off, or there's no room"
        o, c = self.u.craft(m.craft), self.u.ship
        o.hull = max(0.02, m.hull / m.spec["hull"])
        self.in_bays(m.id)
        self.movers.pop(m.id, None)
        if self.target == m.id:
            self.target = None
        o.aboard = o.home = c.id
        o.pad, o.order, o.task, o.place, o.system, o.at = 0, "aboard", "", "", c.system, ()
        self._beaming = WAIT
        self.events.append(("beam", self.rel(m.ship.at), m.long, "in"))
        self.u.note("beam", o.kind)
        return ""

    def beam_out(self, o):
        """One out of the pocket (or off the deck), in front of her bows: she comes along. Why not, or ""."""
        if why := self._beams():
            return why
        c, s = self.u.ship, self.ship
        if o.aboard != c.id:
            return "She isn't aboard"
        o.aboard = o.pad = 0  # (she's hers still)
        o.order, o.task, o.place, o.system = "follow", "", "", c.system
        long = ds.spec_of(o.kind)["long"]
        off = add(RING, (0.0, 0.0, 60.0 + long))
        m = self._join(o, self.space.move(s.at, ds.qturn(s.q, off)), s.q, add(s.vel, s.ahead, 45.0))
        m.last = self.rel(m.ship.at)
        self._form_up()
        self._beaming = WAIT
        self.events.append(("beam", m.last, long, "out"))
        self.u.note("beam", o.kind)
        return ""

    # ------------------------------------------------------------------ her guns
    def take_gun(self, which="port"):
        """You sit down at one of her two big turrets ("port", "starboard"), or get up again (""). Why not, or ""."""
        if which and which not in SEATS:
            raise ValueError(f"unknown seat {which!r}: use one of {list(SEATS)}")
        if not which:
            self.seat, self.manned = "", False
            return ""
        if self.u.ship.kind != KIND or self.docked or self.landed or self.suited:
            return "There's nothing to shoot at in here"
        self.seat, self.manned, self.gun = which, True, self.ship.ahead
        self.auto = ("fight", 0) if self.u.piloted(self.u.ship) else self.auto
        return ""

    def _comes_to(self):
        """She's looked for you, and here you are."""
        u = self.u
        c, q = u.prometheus(), u.you.more.get("prometheus") or {}
        if c is None or c is u.ship or c.system != u.you.system or c.order != "stay" or c.place or c.aboard:
            q["waits"] = False
            return
        s = self.ship
        if self.docked or self.landed or s.landed or s.stride > 2000 or self.suited or self.podded:
            return
        q["waits"] = False
        c.order, c.at = "follow", ()
        m = self._join(c)
        m.last = self.rel(m.ship.at)
        self._form_up()
        self.events.append(("prize", m.last, m.long))

    def _pocket_step(self, dt):
        if (self.u.you.more.get("prometheus") or {}).get("waits") and self.u.prometheus() is not None and \
                self.u.prometheus().system == self.u.you.system:
            self._comes_to()
        self._beaming = max(0.0, self._beaming - dt)
        if self.seat and (self.u.ship.kind != KIND or self.docked or self.suited):
            self.take_gun("")
        hosts = [(0, self.ship, ZERO, self.u.ship)] if self.u.ship.kind == KIND and not self.suited else []
        hosts += [(m.id, m.ship, self.rel(m.ship.at), self.u.craft(m.craft)) for m in self.movers.values()
                  if m.kind == KIND and m.craft and not m.empty]
        for i, s, at, c in hosts:
            if c is None or s.stride > 2000:
                continue
            self._flaks[i] = self._flaks.get(i, 0.0) - dt
            if self._flaks[i] > 0 or i == 0 and self.seat == "starboard":  # (you're on it)
                continue
            q = self._thickest(at)
            self._flaks[i] = 0.2
            if q is not None:
                self._flaks[i] = FLAK[1] / (1 + 0.4 * c.skill("gunner"))
                self._flak_goes(at, q, c.hurts, i)

    def _flies(self):
        """What flak's for: [(where, a mover or a missile)]: whatever's small and means harm."""
        out = [(self.rel(m.ship.at), m) for m in self.movers.values()
               if m.spec["size"] == "S" and self._foe(m) and not self._spared(m) and not m.empty and not m.ghost
               and (m.angry or m.quarry == 0 or m.mode == "fight" or m.side in ("reavers", "grey"))]
        for b in self.shots:
            if b.side != "you" and b.aim >= 0 and (b.aim == 0 or b.aim in self.movers and
                                                   self.movers[b.aim].side == "you"):
                out.append((b.at, b))
        return out

    def _thickest(self, at):
        """The place within reach where a burst would do the most, or None."""
        some = [q for q, _ in self._flies()]
        best = None
        for q in some:
            if size(sub(q, at)) < FLAK[0]:
                n = sum(math.dist(q, o) < FLAK[3] for o in some)
                if best is None or n > best[0]:
                    best = n, q
        return best and best[1]

    def _flak_goes(self, at, q, k=1.0, by=0):
        """A shell bursts at q (from you), fired from at: how many it caught."""
        n = 0
        self.events.append(("flak", at, q, FLAK[3]))
        for p, o in self._flies():
            d = math.dist(p, q)
            if d > FLAK[3]:
                continue
            n += 1
            if hasattr(o, "ship"):
                if o.id in self.movers:
                    self.hurt(o, FLAK[2] * k * (1.0 - 0.7 * d / FLAK[3]), "you", by)
            else:
                self._burst(o)
        return n

    def _your_flak(self):
        """The gun you're at is fired: it goes off as near as it can to whatever you're pointing at."""
        way = unit(self.gun)
        far = 1500.0
        best = math.cos(math.radians(7.0))
        for q, _ in self._flies():
            d = size(q)
            if 60.0 < d < FLAK[0] and dot(unit(q), way) > best:
                best, far = dot(unit(q), way), d
        return self._flak_goes(mul(self.ship.top, 9.0), mul(way, far), self.u.ship.hurts * 1.5)


__all__ = ["BEAM", "BAYS", "EVERY", "FLAK", "KIND", "NAME", "OUT", "PADS", "POCKET", "SEATS", "SPOTS", "STANDS",
           "STYLE",
           "WEIGHS", "Flagship", "Pocketry", "guns_of", "hold_of", "turrets_of", "weighs"]
