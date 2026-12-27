"""Drones: small unmanned craft that ships of middle size and up carry, launch and call home. A part of
procibattle.skirmish (its Scene has all of this), as rules: a game draws the movers.

    c = u.ship; u.buy_drone("cargo drone"); u.buy_drone("combat drone")   # docked: c.drones, as many as c.bays
    c.flights = {"cargo drone:collect": 2, "combat drone:guard": 1}       # who does what: see assign()
    sc.drones_out = True                         # they go; False: they come home
    sc.trade("sell", place, "ore", 60)           # freight drones carry it over: nobody has to dock
    for m in sc.movers.values(): m.drone, m.host, m.beam       # its job, whose it is (0: yours), what it's working on
    sc.hulks                                     # dead ships, to be cut up

JOBS says what each kind can do. They keep within reach() of their ship (scouts don't). A combat drone, whatever it's
doing, burns down missiles and mines that come within POINT metres of it.
"""
import math
from dataclasses import dataclass

from . import deepspace as ds
from .universe import DRONES, FACTIONS, GOODS, build_cost

add, sub, mul, dot, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.unit, ds.size
JOBS = {
    "guard": ("Guard", "Fight whoever comes within 15 km of her"),
    "intercept": ("Intercept", "Go after them, as far as the signal carries"),
    "bomb": ("Ram", "Fly into the enemy: four times the hull it has left"),
    "missiles": ("Stop missiles", "Chase down missiles and mines"),
    "collect": ("Fetch cargo", "Bring in whatever's adrift"), "scrap": ("Cut up wrecks", "Scrap and parts, to sell"),
    "repair": ("Mend her", "Quickest with construction supplies in the hold"),
    "scout": ("Scout", "Look round the system, and come back with news"),
    "trade": ("Carry freight", "To and from a market, without docking"), "build": ("Build", "Put up a station")
}
CAN = {
    "cargo drone": ("collect", "scrap", "repair", "guard", "intercept", "missiles", "bomb", "scout"),
    "combat drone": ("guard", "intercept", "missiles", "bomb", "scout"), "freight drone": ("trade", ),
    "construction drone": ("repair", "scrap"), "salvage drone": ("scrap", "collect")
}
GUARD = 15000.0  # how far off a guard goes for somebody
REACH = 30000.0  # how far the signal carries
POINT, ZAP, EVERY = 2000.0, 4.0, 0.35  # the combat drone's turret: how far, what it does to a hull, how often
RAM = 4.0  # times the hull it has left
MENDS = {"cargo drone": 2.0, "construction drone": 8.0}  # points of hull a second, with supplies
CUTS = {"cargo drone": 0.25, "construction drone": 0.6, "salvage drone": 2.4}  # tonnes of a wreck a second
MOST = {"S": 0, "M": 4, "L": 8, "XL": 12, "XXL": 16}  # out at once
THEIRS = {"S": 0, "M": 2, "L": 3, "XL": 6, "XXL": 8}  # what others' warships send out
ALL = 36  # of others' drones, about you
SALVAGE = {"S": 4.0, "M": 14.0, "L": 60.0, "XL": 160.0, "XXL": 320.0}  # tonnes in a wreck
MINE = (320.0, 170.0, 200.0)  # what a mine does, how near sets it off, how long it lasts


@dataclass
class Hulk:
    """What's left of a ship."""
    id: int
    at: tuple  # on the chart
    vel: tuple
    kind: str
    style: str
    seed: int
    left: float  # tonnes
    time: float = 900.0

    @property
    def long(self):
        return ds.spec_of(self.kind)["long"]


def ready(c):
    """A craft's flights made to fit the drones she has."""
    for k in list(c.flights):
        kind, job = k.split(":")
        if job not in CAN.get(kind, ()) or not c.drones.get(kind) or c.flights[k] <= 0:
            del c.flights[k]
    for kind, n in c.drones.items():
        mine = [k for k in c.flights if k.startswith(kind + ":")]
        over = sum(c.flights[k] for k in mine) - n
        for k in mine[::-1]:
            less = max(0, min(over, c.flights[k]))
            c.flights[k] -= less
            over -= less
    c.flights = {k: n for k, n in c.flights.items() if n > 0}


def assign(c, kind, job, n):
    """So many of a kind of drone to a job, taken from those of the kind that do something else."""
    k = f"{kind}:{job}"
    have = c.drones.get(kind, 0)
    n = c.flights[k] = max(0, min(have, n))
    for o in [o for o in c.flights if o.startswith(kind + ":") and o != k]:
        c.flights[o] = min(c.flights[o], have - n)
        n += c.flights[o]
    ready(c)


class Drones:
    """The part of a skirmish.Scene that has to do with them."""

    def _start_drones(self):
        self.drones_out, self.hulks, self.orders, self.scouts = False, [], [], []

    # ------------------------------------------------------------------ whose
    def reach(self, c=None):
        return REACH + 5000.0 * (c.step("drones") if c is not None else 0)

    def _host(self, m):
        """(ship, craft) a drone belongs to: a craft only if it's yours; (None, None) when it's gone."""
        if m.host == 0:
            return self.ship, self.u.ship
        o = self.movers.get(m.host)
        return (o.ship, self.u.craft(o.craft) if o.craft else None) if o is not None else (None, None)

    def out_drones(self, host=0, kind=None):
        """The drones a ship has out."""
        return [m for m in self.movers.values() if m.host == host and (kind is None or m.kind == kind)]

    def in_bays(self, host=None):
        """They're aboard at once (she docks, jumps or strides), with whatever they carry."""
        for m in [m for m in self.movers.values() if m.host >= 0 and host in (None, m.host) and m.whose < 0]:
            self._home(m)

    def _home(self, m):
        """A drone is back aboard."""
        _, c = self._host(m)
        self.movers.pop(m.id, None)
        if self.target == m.id:
            self.target = None
        if c is None:
            return
        for g, n in m.hold.items():
            got = self.u.gain(g, n, c)
            if m.host == 0:
                self.events.append(("got", g, got) if got >= 0.5 else ("full", g, n))
            if got and m.drone == "collect":
                self.u.note("salvage", g, got)
        m.hold = {}
        if m.drone == "trade" and m.task:  # (it never got there)
            self.orders.insert(0, m.task)

    def _launch(self, host, kind, job, side, name, angry=False):
        o = self.movers.get(host)
        s = o.ship if o is not None else self.ship
        r, long = self.rng, s.spec["long"]
        way = r.choice((-1, 1))
        at = self.space.move(s.at, ds.qturn(s.q, (way * long * 0.2, -long * 0.12 - 4.0, r.uniform(-0.2, 0.1) * long)))
        m = self._mover(kind, side, at, s.ahead, name, host=host, drone=job, mode="near", angry=angry)
        m.missiles = 0
        m.ship.vel = add(s.vel, ds.qturn(s.q, (way * 25.0, -10.0, 12.0)))
        m.slot = self._place_near(m, long)
        return m

    def _place_near(self, m, long):
        a, far = self.rng.uniform(0, 2 * math.pi), long * 0.55 + self.rng.uniform(40, 110)
        return math.sin(a) * far, math.cos(a) * far * 0.6, self.rng.uniform(-0.4, 0.4) * long

    # ------------------------------------------------------------------ now and then
    def _hangars(self):
        """Twice a second: who sends drones out, and who calls them home."""
        u = self.u
        yours = [(0, u.ship)] + [(m.id, c) for m in self.movers.values() if m.craft
                                 and (c := u.craft(m.craft)) is not None]
        if self.ship.stride > 2000 or self.ship.landed:
            for i, _ in yours:
                self.in_bays(i)
        else:
            for i, c in yours:
                if c.drones:
                    self._send(i, c)
        self._scouts_back()
        many = sum(m.host > 0 and m.side != "you" for m in self.movers.values())
        for m in list(self.movers.values()):
            if m.side == "you" or m.host >= 0 or m.whose >= 0 or not THEIRS[m.spec["size"]] or not m.armed:
                continue
            mine = self.out_drones(m.id)
            most = THEIRS[m.spec["size"]] * (2 if ds.base(m.kind) in ("carrier", "supercarrier") else 1)
            if m.mode == "fight" and m.drones < 0:
                m.drones = most
            if m.mode == "fight" and len(mine) < m.drones and many < ALL and size(m.last) < 25000:
                d = self._launch(m.id, "combat drone", "guard", m.side, f"{m.name}'s drone", m.angry)
                d.quarry = m.quarry
                many += 1
            elif m.mode != "fight" and m.calm > 12:
                for d in mine:
                    d.recalled = True
        for h in list(self.hulks):
            h.time -= 0.5
            if h.time <= 0 or h.left < 0.05 or size(self.rel(h.at)) > 90000:
                self.hulks.remove(h)

    def _send(self, i, c):
        ready(c)
        mine = self.out_drones(i)
        most = MOST[ds.spec_of(c.kind)["size"]] + int(2 * c.step("drones"))
        away = [s for s in self.scouts if s["craft"] == c.id]
        want = dict(c.flights) if self.drones_out else {}
        for k in [k for k in want if k.endswith(":trade")]:
            want[k] = min(want[k], len(self.orders)) if i == 0 else 0
        if i == 0 and self.orders:  # freight goes whether the others are called for or not
            want["freight drone:trade"] = min(c.drones.get("freight drone", 0), len(self.orders))
        doing = {}
        for m in mine:
            k = f"{m.kind}:{m.drone}"
            doing[k] = doing.get(k, 0) + 1
            m.recalled = doing[k] > want.get(k, 0) and not (m.drone == "trade" and (m.task or m.hold))
        for s in away:
            k = f"{s['kind']}:scout"
            doing[k] = doing.get(k, 0) + 1
        for k, n in want.items():
            kind, job = k.split(":")
            used = sum(m.kind == kind for m in mine) + sum(s["kind"] == kind for s in away)
            if doing.get(k, 0) < n and used < c.drones.get(kind, 0) and len(mine) < most:
                m = self._launch(i, kind, job, "you", kind.capitalize())
                if job == "trade":
                    self._load(m, c, self.orders.pop(0))
                self.events.append(("drone", "out", kind, job))
                return  # (one at a time)

    def _scouts_back(self):
        u, r = self.u, self.rng
        for s in list(self.scouts):
            c = u.craft(s["craft"])
            if c is None or u.time < s["t"]:
                continue
            self.scouts.remove(s)
            here = u.systems[s["system"]]
            word = "Nothing we didn't know about."
            if r.random() < here.danger * 0.3:
                near = u.places[r.choice(here.places)].name
                if r.random() < 0.5:
                    c.drones[s["kind"]] -= 1
                    self.say("Scout drone", f"Under fire near {near}. Several ships. It's")
                    self.events.append(("drone", "lost", s["kind"], "scout"))
                    continue
                word = f"Fired on near {near}, and broke off. Reavers. Keep clear, or don't."
            else:
                new = [p for p in u.spots(s["system"]) if not p.known]
                there = [f for f in self.finds if not f.done and f.key not in u.you.more.get("signals", [])]
                if there and s["system"] == u.you.system:
                    f = r.choice(there)
                    u.you.more.setdefault("signals", []).append(f.key)
                    word = f"Something out there: {f.name.lower()}. It's on your map."
                elif new:
                    p = r.choice(new)
                    p.known = True
                    word = f"Found {p.name}. It's on your map."
                elif self.drones_out:
                    c.flights.pop(f"{s['kind']}:scout", None)
            self.say("Scout drone", word)
            self.events.append(("drone", "news", s["kind"], "scout"))

    # ------------------------------------------------------------------ freight
    def trade(self, what, place, good, n):
        """Has freight drones "buy" or "sell" so many tonnes at a place within reach, without docking. Gives how much
        was ordered (0: no drones, too far, or they don't deal in it)."""
        u, c = self.u, self.u.ship
        p = u.places[place]
        if not c.drones.get("freight drone") or good not in p.room or u.hostile("you", p.owner) or \
                size(self.rel(p.at)) > self.reach(c):
            return 0
        going = sum(o["n"] for o in self.orders if o["good"] == good and o["what"] == what)
        room = c.cargo.get(good, 0.0) if what == "sell" else min(c.room - c.load - u.held(), p.stock[good])
        n = done = int(min(n, room - going))
        each = DRONES["freight drone"][0]
        while n > 0:
            self.orders.append(dict(what=what, place=place, good=good, n=min(n, each)))
            n -= each
        return max(0, done)

    def _load(self, m, c, order):
        m.task = order
        if order["what"] == "sell":
            n = min(order["n"], c.cargo.get(order["good"], 0.0))
            c.cargo[order["good"]] = left = c.cargo.get(order["good"], 0.0) - n
            if left < 0.01:
                del c.cargo[order["good"]]
            m.hold = {order["good"]: n} if n else {}

    def _deal(self, m):
        """At the market."""
        o, m.task = m.task, None
        p, u = self.u.places[o["place"]], self.u
        if o["what"] == "sell":
            n = m.hold.get(o["good"], 0.0)
            sold, got = u.hand_over(p, o["good"], n)
            m.hold = {o["good"]: n - sold} if n - sold > 0.01 else {}
            self.events.append(("traded", "sell", o["good"], sold, got))
        else:
            n, cost = u.take_on(p, o["good"], o["n"])
            m.hold = {o["good"]: n} if n else {}
            self.events.append(("traded", "buy", o["good"], n, cost))

    # ------------------------------------------------------------------ what each does next
    def _drone_mind(self, m, far):
        host, c = self._host(m)
        m.beam = None
        if host is None:
            m.mode = "drift"
            return
        away = size(self.space.look(host.at, m.ship.at))
        reach = self.reach(c)
        full = DRONES[m.kind][0]
        if m.recalled or m.mode == "back" and away > reach * 0.5 or away > reach:
            m.mode, m.quarry = "home" if m.recalled else "back", -1
            return
        if m.mode == "back":
            m.mode = "near"
        job = m.drone
        if job in ("guard", "intercept"):
            best, most = None, GUARD if job == "guard" else reach
            for o in self._enemies(m):
                d = size(self.space.look(host.at, o.ship.at))
                if d < most:
                    busy = sum(q.quarry == (o.id if o is not self else 0) for q in self.movers.values() if q.host >= 0)
                    d += size(self.space.look(m.ship.at, o.ship.at)) + 1500 * busy
                    if best is None or d < best[0]:
                        best = d, 0 if o is self else o.id
            m.mode, m.quarry = ("fight", best[1]) if best else ("near", -1)
        elif job == "bomb":
            t = self.movers.get(self.target) if m.host == 0 else None
            foes = [o for o in self._enemies(m) if size(self.space.look(host.at, o.ship.at)) < reach]
            if t not in foes:
                t = max(foes, key=lambda o: (o.spec if o is not self else self.ship.spec)["hull"], default=None)
            m.mode, m.quarry = ("ram", 0 if t is self else t.id) if t is not None else ("near", -1)
        elif job == "missiles":
            m.task = self._incoming(m, 9000.0)
            m.mode = "chase" if m.task is not None else "near"
        elif job == "collect":
            if m.hold and (sum(m.hold.values()) >= full or m.task is None):
                m.mode = "home"
                return
            others = {id(o.task) for o in self.movers.values() if o is not m and o.drone == "collect"}
            pods = [p for p in self.pods if id(p) not in others and size(self.space.look(host.at, p.at)) < reach]
            m.task = min(pods, key=lambda p: size(self.space.look(m.ship.at, p.at)), default=None)
            m.mode = "fetch" if m.task else "home" if m.hold else "near"
        elif job == "scrap":
            if sum(m.hold.values()) >= full or m.hold and not self.hulks:
                m.mode = "home"
                return
            near = [h for h in self.hulks if size(self.space.look(host.at, h.at)) < reach]
            m.task = min(near, key=lambda h: size(self.space.look(m.ship.at, h.at)), default=None)
            m.mode = "cut" if m.task else "home" if m.hold else "near"
        elif job == "repair":
            m.mode = "mend" if c is not None and self._hull_of(m.host) < (
                0.999 if c.cargo.get("construction") else 0.6) else "near"
        elif job == "scout":
            m.mode = "away"
        elif job == "trade":
            m.mode = "market" if m.task else "home"

    def _enemies(self, m):
        """Who a drone would fight: movers, and self for you."""
        out = [o for o in self.movers.values() if o.mode != "drift" and self._foes(m, o)]
        if m.side != "you" and self._foe(m) and not self.docked:
            out.append(self)
        return out

    def _hull_of(self, host):
        o = self.movers.get(host)
        return self.hull if o is None else o.hull / o.spec["hull"]

    def _incoming(self, m, far):
        """The nearest missile or mine meant for its side."""
        best = None
        for b in self.shots:
            if b.side == m.side or not (b.mine or b.aim >= 0):
                continue
            if b.aim >= 0:
                o = self.movers.get(b.aim)
                if (o.side if o is not None else "you" if b.aim == 0 else "") != m.side:
                    continue
            elif m.side != "you" and not (b.side == "you" and self._foe(m) or self.u.hostile(b.side, m.side)):
                continue
            d = size(sub(b.at, m.last))
            if d < far and (best is None or d < best[0]):
                best = d, b
        return best[1] if best else None

    # ------------------------------------------------------------------ and how it flies
    def _drone_fly(self, m, dt):
        s, pl, r = m.ship, m.pilot, self.rng
        host, c = self._host(m)
        if host is None:
            m.hull -= dt * m.spec["hull"] / 25.0  # nobody to tell it anything
            if m.hull <= 0:
                self.movers.pop(m.id, None)
            return pl.hold()
        look = lambda at: self.space.look(s.at, at)  # noqa: E731
        long = host.spec["long"]
        if m.mode in ("home", "back"):
            to = look(host.at)
            d = size(to)
            if d < long * 0.5 + 70 and m.mode == "home":
                self._home(m)
                return pl.hold()
            return self._chase(m, to, host.vel, long * 0.3)
        if m.mode == "ram":
            o = self if m.quarry == 0 else self.movers.get(m.quarry)
            if o is None:
                m.think = 0.0
                return pl.hold()
            to, wide = look(o.ship.at), o.ship.spec["long"]
            if size(to) < wide * 0.45 + 25 + size(sub(s.vel, o.ship.vel)) * dt:
                blow = max(0.0, m.hull) * RAM
                self.events.append(("hit", m.last, 4.0, False))
                m.hull = 0.0
                self._dies(m, "")
                if o is self:
                    self.hurt_you(blow, by=m.host)
                else:
                    self.hurt(o, blow, m.side, m.host)
                return pl.hold()
            return dict(self._chase(m, to, o.ship.vel, -200.0), boost=True)
        if m.mode == "chase":
            b = m.task
            if b is None or b not in self.shots:
                m.think = 0.0
                return pl.hold()
            to = sub(b.at, m.last)
            m.wait -= dt
            if size(to) < 1300 and m.wait <= 0:
                m.wait = 0.3
                self.events.append(("zap", m.last, b.at, m.side))
                if r.random() < 0.4:
                    self._burst(b)
            return self._chase(m, to, b.vel, 200.0)
        if m.mode == "fetch" and m.task in self.pods:
            p = m.task
            to = look(p.at)
            if size(to) < 45:
                self.pods.remove(p)
                n = min(p.n, max(1.0, DRONES[m.kind][0] - sum(m.hold.values())))
                if p.good in GOODS or not m.hold:
                    m.hold[p.good] = m.hold.get(p.good, 0.0) + n
                if p.n - n >= 1:
                    self.drop(p.at, p.vel, p.good, p.n - n)
                m.task, m.think = None, 0.0
            return self._chase(m, to, p.vel, 0.0)
        if m.mode == "cut" and m.task in self.hulks:
            h = m.task
            to = look(h.at)
            if size(to) < h.long * 0.5 + 90:
                m.beam = self.rel(h.at)
                n = min(h.left, CUTS[m.kind] * dt, DRONES[m.kind][0] - sum(m.hold.values()))
                h.left -= n
                good = "parts" if (h.id + int(h.left)) % 6 == 0 else "scrap"
                m.hold[good] = m.hold.get(good, 0.0) + n
            return self._chase(m, to, h.vel, h.long * 0.4 + 45)
        if m.mode == "mend":
            to = add(look(host.at), ds.qturn(host.q, mul(m.slot, 0.75)))
            if size(to) < 60:
                m.beam = mul(ds.sub(self.rel(host.at), m.last), 0.6)
                m.beam = add(m.last, m.beam)
                self._mend(m, c, dt)
            return self._chase(m, to, host.vel, 0.0)
        if m.mode == "away":
            to = look(host.at)
            if size(to) > 5000:
                self.scouts.append(dict(craft=c.id if c else 0, kind=m.kind, t=self.u.time + r.uniform(60, 150),
                                        system=self.u.you.system))
                self.movers.pop(m.id, None)
                return pl.hold()
            return dict(thrust=(0.0, 0.0, 1.0), turn=pl.aim(mul(unit(add(to, m.slot, 0.2)), -1.0)), boost=True)
        if m.mode == "market" and m.task:
            p = self.u.places[m.task["place"]]
            to = look(self.out(p, 250.0)) if p.dock else look(p.at)
            if size(to) < 120:
                self._deal(m)
                m.mode = "home"
            return self._chase(m, to, (0.0, 0.0, 0.0), 0.0)
        to = add(look(host.at), ds.qturn(host.q, m.slot))
        if size(to) < 30 and r.random() < dt * 0.15:
            m.slot = self._place_near(m, long)
        return self._chase(m, to, host.vel, 0.0, host.ahead)

    def _chase(self, m, to, vel, near, ahead=None):
        """Controls that take it to something that moves, and keep it there."""
        d = size(to)
        k = max(0.0, d - near) if near >= 0 else d + 400.0
        fast = m.spec["fast"]
        v = add(vel, unit(to), min(fast, math.sqrt(2 * 22.0 * k), k * 1.2))
        out = m.pilot.go(v, m.pilot.aim(ahead if ahead and d < 250 else to))
        return dict(out, boost=d > 3000)

    def _mend(self, m, c, dt):
        got = MENDS[m.kind] * dt
        o = self.movers.get(m.host)
        whole = (o or self).ship.spec["hull"]
        now = self._hull_of(m.host)
        if c.cargo.get("construction"):
            part = min(got / whole, 1.0 - now)
            each = max(1.0, build_cost(c.kind)["construction"] * 0.5)
            left = c.cargo["construction"] - part * each
            c.cargo["construction"] = left
            if left < 0.01:
                del c.cargo["construction"]
        else:
            part = min(got * 0.25 / whole, max(0.0, 0.6 - now))
        if o is None:
            self.hull = min(1.0, self.hull + part)
        else:
            o.hull += part * whole
            c.hull = min(1.0, o.hull / whole)

    # ------------------------------------------------------------------ the little turrets, missiles and mines
    def _points(self, dt):
        for m in list(self.movers.values()):
            if m.host < 0 or m.kind != "combat drone" or m.id not in self.movers or m.whose >= 0:
                continue
            m.turrets -= dt
            if m.turrets > 0 or size(m.last) > 25000:
                continue
            m.turrets = EVERY
            b = self._incoming(m, POINT)
            if b is not None:
                self.events.append(("zap", m.last, b.at, m.side))
                self._burst(b)
                continue
            o = self if m.quarry == 0 else self.movers.get(m.quarry)
            if o is None or m.mode != "fight" or o is self and self.docked:
                continue
            at = self.rel(o.ship.at)
            if size(sub(at, m.last)) < POINT:
                self.events.append(("zap", m.last, at, m.side))
                if o is self:
                    self.hurt_you(ZAP, by=m.id)
                else:
                    self.hurt(o, ZAP, m.side, m.id)

    def _burst(self, b):
        """A missile or a mine goes off where it is, too soon."""
        if b in self.shots:
            self.shots.remove(b)
            if b.sham:
                self.u.shared.burst(b)
            self.events.append(("hit", b.at, 2.5, False))

    def _near_mine(self, b):
        """Who sets a mine off: a mover, self for you, or None."""
        yours = b.side != "you" and (b.side == "reavers" or self.u.hostile("you", b.side) or b.by in self.movers
                                     and self._foe(self.movers[b.by]))
        if yours and not self.docked and size(b.at) < MINE[1] + self.ship.spec["long"] * 0.4:
            return self
        for m in self.movers.values():
            foe = self._foe(m) if b.side == "you" else yours if m.side == "you" else self.u.hostile(b.side, m.side)
            if foe and math.dist(m.last, b.at) < MINE[1] + m.long * 0.4:
                return m
        return None

    def _wreck(self, m, style=None):
        """What's left of a mover."""
        h = Hulk(self.next, m.ship.at, mul(m.ship.vel, 0.15), m.kind,
                 style or FACTIONS.get(m.side, FACTIONS["league"])["style"], m.seed, SALVAGE[m.spec["size"]])
        self.next += 1
        self.hulks = (self.hulks + [h])[-14:]
        if self.u.shared is not None:
            self.u.shared.put("hulk", h.id, h.at, h.vel, h.kind, h.style, h.seed, h.left)
        return h
