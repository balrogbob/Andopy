"""One farm worked by several people, each on their own device, over andopy_gui.net: for a game made with
maker/farm_view.py (the Bramblecombe Farm example is one).

The host's farm is the farm: it's saved there, and its device does all the work. Everybody drives their own machine on
their own device and says where it's got to, and the host's farm has it there, working as it goes. The rest (what's
hitched, hired, bought and sold, from one purse) is asked of the host. The others have a Mirror of the farm: the
fields' changed cells come a few times a second, the machines ten times a second, and the whole of it when somebody
comes, comes back, or wakes up. Friends may come and go as they please; one with nothing to drive brings a tractor, and
takes it home again. When everybody wants to sleep, it's night.

    yard.shared = Shared(yard, room)        # the host, once yard.arrive() is done; a guest's comes from joining()
    got = joining(yard, events)             # a guest who's waiting: a Mirror to lay_out(), once it's all come
    yard.shared.listen(room.events())       # each frame, whatever's on the screen; False once it's over
    yard.shared.step(dt)                    # each frame, after yard.play() and yard.tick()
    yard.shared.leave()                     # going home

What comes from other people's devices is checked, and nonsense is passed over.
"""
import math
import time
import types
import zlib

from andopy_gui import hud, net, procgen
from andopy_gui.maker.together import COLOURS, NONSENSE, name_tag, number
from procibattle import farmland as F

POSES, UNITS, CELLS, STATE = 1 / 14, 1 / 10, 1 / 5, 0.4     # seconds between telling of each
WRONG = (*NONSENSE, zlib.error)
KEPT = ("coins", "day", "hour", "store", "herd", "flood", "orders", "tally")
#  What's in each of the farm's events: u a machine, f a field, n a number, or the words there may be
WHAT = (*F.CROPS, *F.BALES)
EVENTS = {"worked": ("f", tuple(F.JOBS)), "done": ("u", "f", ("finished", "lost its tool", "lost its trailer")),
          "hitched": ("u", "u"), "dropped": ("u", "u"), "bale": ("u", WHAT), "loaded": ("u", WHAT),
          "tipped": ("u", ("store", "barn", "merchant"), WHAT, "n"), "order": ("o",), "late": ("o",), "day": ("n", "n"),
          "season": ((*F.SEASONS, *F.CROPS),), "full": ("u",), "emptied": ("u",), "unripe": ("u",), "wrong": ("u",),
          "wet": ("u",), "damp": ("f",), "short": ("f",), "not ready": ("f",), "poor": ("u",), "not yours": ("f",)}


def packed(e):
    """An event as plain data, or None for one that's nobody else's business."""
    if e[0] not in EVENTS:
        return None
    return [e[0]] + [v.id if isinstance(v, F.Unit) else v.name if isinstance(v, F.Field) else v for v in e[1:]]


def order_of(o):
    """Somebody's order, as it came."""
    if o["what"] not in WHAT:
        raise ValueError("nobody grows that")
    return dict(what=o["what"], n=number(o["n"], 0, 1e6), got=number(o["got"], 0, 1e6), by=number(o["by"], 0, 1e6),
                who=str(o["who"])[:60], why=str(o["why"])[:80], price=number(o["price"], 0, 1e5),
                thanks=number(o["thanks"], 0, 1e5))


def one_of(v, those, *more):
    """v, if it's one of those (or of more)."""
    if not isinstance(v, str) or v not in those and v not in more:
        raise ValueError("nothing of the kind")
    return v


def bales_of(rows):
    return [[one_of(b[0], F.BALES), *(number(q, -1e4, 1e4) for q in (b[1], b[2], b[3]))] for b in rows]


class Mirror(F.Farm):
    """The host's farm, as a guest has it. You drive what you're in; everything else is asked for (ask_for(what, ...)),
    and happens when the host's farm says so."""

    ask_for = staticmethod(lambda *a: None)
    n = -1                      # how often the host has put us somewhere: what we say of our place counts from there
    held = 0.0                  # seconds for which what we've just switched on or off is as we say
    asked = None

    def __init__(self, seed=1, plan=None):
        super().__init__(seed, plan)
        self.seen = {}

    @staticmethod
    def of(d):
        """A Mirror of what Shared.whole() sent. ValueError or the like for nonsense."""
        plan = d["plan"]
        if plan is not None and F.problems(plan):
            raise ValueError("no farm like that")
        farm = Mirror(number(d["seed"], 0, 1e9, True), plan)
        farm.whole(d)
        return farm

    def whole(self, d):
        """All of it again, from Shared.whole()."""
        units = []
        for u in d["units"]:
            F.MACHINES[u["name"]]
            units.append(dict(id=number(u["id"], 0, 1e6, True), name=u["name"], load=number(u["load"], 0, 1e4),
                              crop=one_of(u["crop"], WHAT, ""), on=bool(u["on"]), hired=bool(u["hired"]),
                              guest=bool(u["guest"]), seed=one_of(u["seed"], F.CROPS, ""), towing=u["towing"],
                              by=u["by"], **{k: number(u[k], -1e4, 1e4) for k in ("x", "z", "yaw")}))
        ids = {u["id"]: F.MACHINES[u["name"]] for u in units}
        if d["at"] not in ids or ids[d["at"]].kind not in ("tractor", "harvester") or \
                any(q is not None and q not in ids for u in units for q in (u["towing"], u["by"])):
            raise ValueError("nothing to drive")
        got = Mirror.__new__(Mirror)            # (what can't be believed mustn't be half done)
        got.fields, got.seed, got.first, got.wet = self.fields, self.seed, self.first, self.wet
        got.books(d)
        at = self.at if self.at in ids and ids[self.at].kind in ("tractor", "harvester") else d["at"]
        self.restore(dict(d, units=units, at=at, next_id=number(d["next_id"], 0, 1e6, True), bales=bales_of(d["bales"]),
                          **{k: getattr(got, k) for k in KEPT}))
        self.books(d)
        self.seen, self.n = {}, -1

    # -- what's asked of the host

    def _near_enough(self, tool, u):
        hx, hz = u.point(u.kind.hitch)
        return tool is not None and not tool.by and not u.towing and math.hypot(tool.x - hx, tool.z - hz) <= 5.0

    def hitch(self, tool, unit=None):
        if not self._near_enough(tool, unit or self.units[self.at]):
            return False
        self.ask_for("hitch")
        return True

    def unhitch(self, unit=None):
        tool = self.units.get((unit or self.units[self.at]).towing)
        if tool is not None:
            self.ask_for("unhitch")
        return tool

    def fetch(self, tool, unit=None):
        u = unit or self.units[self.at]
        if u.kind.kind != "tractor" or tool.drives or tool.by in self.driven or not self.can_pay(10, F.CREDIT):
            return False
        self.ask_for("fetch", tool.id)
        return True

    def bring(self, unit, field):
        if not self.can_pay(10, F.CREDIT):
            return False
        self.ask_for("bring", field if isinstance(field, str) else field.name)
        return True

    def hire(self, unit, field):
        got = super().hire(unit, field)
        unit.hand = None
        if got is not None:
            self.ask_for("hire", field.name)
        return got

    def dismiss(self, unit):
        if unit.hand is not None:
            self.ask_for("dismiss", unit.id)

    def give_back(self, unit):
        if unit.guest or unit.id in self.driven or unit.by in self.driven - {self.at}:
            return False
        self.ask_for("sell", unit.id)
        return True

    def buy(self, name, hired=False):
        M = F.MACHINES[name]
        if not self.can_pay(M.hire if hired else M.price, 2 * F.CREDIT if hired else 0):
            return None
        self.ask_for("buy", name, bool(hired))
        return F.Unit(0, name)

    def buy_field(self, field):
        if field.owned or self.coins < field.price:
            return False
        self.ask_for("field", field.name)
        return True

    def buy_cow(self):
        if self.coins < 420 or self.herd >= 12:
            return False
        self.ask_for("cow")
        return True

    def collect(self, what):
        self.ask_for("collect", what)
        return self.store.get(what, 0) * self.price(what) * 0.9

    def board(self, uid):
        if uid in self.others.values():
            return False
        self.ask_for("take", uid)
        return None                             # (when the host says so)

    # -- time

    def _work(self, u, t, far):
        """The host's farm does it."""

    def step(self, dt, throttle=0.0, steer=0.0):
        self.hour = min(23.99, self.hour + dt / self.pace)
        self.held -= dt
        for u in self.units.values():
            u.pouring, u.busy = max(0.0, u.pouring - dt), max(0.0, u.busy - dt)
        for u in self.units.values():
            if not u.drives:
                continue
            if u.id == self.at and u.hand is None:
                self._drive(u, throttle, steer, dt)
                continue
            to = self.seen.get(u.id)
            if to is not None:                  # on the way it was going, and a little nearer to where it was
                to[0], to[1] = to[0] + math.sin(to[2]) * to[3] * dt, to[1] + math.cos(to[2]) * to[3] * dt
                k = min(1.0, dt * 8.0) if math.hypot(to[0] - u.x, to[1] - u.z) < 8 else 1.0
                u.x, u.z, u.yaw = u.x + (to[0] - u.x) * k, u.z + (to[1] - u.z) * k, \
                    F.turned(u.yaw + F.turned(to[2] - u.yaw) * k)
                u.v, u.steer = to[3], to[4]
            self._behind(u, 0.0, dt)
        self.switched()

    def switched(self):
        """Tells the host what's been switched on or off here, or loaded with other seed, since the last time."""
        me = self.units[self.at]
        tool = self.units.get(me.towing)
        now = self.at, me.on, tool.id if tool else None, tool.seed if tool else ""
        if self.asked is None or now[0] != self.asked[0] or now[2] != self.asked[2]:
            self.asked = now
        if now[1] != self.asked[1] and me.hand is None:
            self.ask_for("on", bool(me.on))
            self.held = 0.6
        if now[3] != self.asked[3]:
            self.ask_for("seed", tool.seed)
            self.held = 0.6
        self.asked = now

    # -- what the host says

    def machines(self, rows, at, n):
        """Where every machine is. Whether we've been put somewhere (else)."""
        got, fields = [], {f.name: f for f in self.fields}
        for row in rows:                                        # (all of it is looked at before any of it's believed)
            uid, name, x, z, yaw, v, steer, load, crop, flags, towing, by, seed, field, pouring, busy = row
            F.MACHINES[name]
            got.append((number(uid, 0, 1e6, True), name, [number(q, -1e4, 1e4) for q in (x, z, yaw, v, steer)],
                        number(load, 0, 1e4), one_of(crop, WHAT, ""), number(flags, 0, 7, True),
                        towing, by, one_of(seed, F.CROPS, ""), None if field is None else fields[field],
                        number(pouring, 0, 1), number(busy, 0, 1)))
        ids = {row[0]: F.MACHINES[row[1]] for row in got}
        if at not in ids or ids[at].kind not in ("tractor", "harvester") or \
                any(q is not None and q not in ids for row in got for q in row[6:8]):
            raise ValueError("nothing to drive")
        if self.at in self.units:
            self.switched()                                     # (else a button pressed just now would be forgotten)
        units, put = {}, n != self.n
        self.at, self.n = at, n
        for uid, name, pose, load, crop, flags, towing, by, seed, field, pouring, busy in got:
            mine = uid == at
            u = self.units.get(uid)
            if u is None or u.name != name:
                u = F.Unit(uid, name, *pose[:3])
            u.towing, u.by, u.load, u.crop = towing, by, load, crop
            u.hired, u.guest = bool(flags & 2), bool(flags & 4)
            u.pouring, u.busy = max(u.pouring, pouring), max(u.busy, busy)
            u.hand = None if field is None else types.SimpleNamespace(field=field, done="")
            if self.held <= 0 or not (mine or by == at):
                u.on, u.seed = bool(flags & 1), seed
            if u.drives and not (mine and u.hand is None):
                self.seen[uid] = pose
            elif mine and put or not u.drives and (not by or math.hypot(u.x - pose[0], u.z - pose[1]) > 5):
                u.x, u.z, u.yaw = pose[:3]
                u.v = 0.0
            units[uid] = u
        self.units = units
        self.seen = {k: v for k, v in self.seen.items() if k in units}
        self.asked = None if put else self.asked
        if self.held <= 0 and self.asked is not None:           # (what the host has switched needn't be told)
            me = units[at]
            tool = units.get(me.towing)
            self.asked = at, me.on, tool.id if tool else None, tool.seed if tool else ""
        return put

    def books(self, d):
        """The day, the purse and the store."""
        self.coins, self.day = number(d["coins"], -1e9, 1e9), number(d["day"], 0, 1e6, True)
        self.hour, self.herd = number(d["hour"], 0, 24), number(d["herd"], 0, 1000, True)
        if self.day < self.first:
            raise ValueError("before it began")
        for k in ("store", "flood"):
            setattr(self, k, {w: number(v, 0, 1e7) for w, v in d[k].items() if w in WHAT})
        self.orders = [order_of(o) for o in d["orders"][:12]]
        t = d["tally"]
        self.tally = {k: number(t[k], -1e12, 1e12) for k in ("tonnes", "bales", "orders", "earned", "milk")}
        self.tally["sold"] = {w: number(v, 0, 1e9) for w, v in t["sold"].items() if w in WHAT}
        owned = [one_of(n, {f.name for f in self.fields}) for n in d["owned"]]
        for f in self.fields:
            f.owned = f.name in owned
        self.raining = self.falling() == "rain"

    def heard(self, e):
        """An event of the host's farm, if it's one there is."""
        shape = EVENTS[e[0]]
        if len(e) != len(shape) + 1:
            raise ValueError("not such an event")
        out = [e[0]]
        for v, kind in zip(e[1:], shape):
            if kind == "u":
                v = self.units[number(v, 0, 1e6, True)]
            elif kind == "f":
                v = next(f for f in self.fields if f.name == v)
            elif kind == "n":
                v = number(v, -1e9, 1e9)
            elif kind == "o":
                v = order_of(v)
            else:
                v = one_of(v, kind)
            out.append(v)
        self.events.append(tuple(out))


def joining(yard, events):
    """A guest who's waiting to begin: goes through a list of a room's events, taking them out, and gives the farm once
    it has all come (what's left in the list is for listen())."""
    parts = yard.__dict__.setdefault("_parts", {})
    while events:
        what, who, msg = events.pop(0)
        if what == "msg" and who == 0:
            try:
                if msg[0] == "field":
                    parts[str(msg[1])] = msg[2]
                elif msg[0] == "whole":
                    d = dict(msg[1], fields=dict(parts))
                    d["owned"] = [k for k, q in parts.items() if q["owned"]]
                    parts.clear()
                    return Mirror.of(d)
            except WRONG:
                parts.clear()
    return None


class Shared:
    """See the module doc."""

    def __init__(self, yard, room):
        self.yard, self.room, self.hosting = yard, room, room.hosting
        self.names, self.told, self.beds = {}, set(), {}
        self.count, self.busy = {}, set()       # how often each guest's been put somewhere; whose machine has a hand
        self.due = dict.fromkeys(("pose", "units", "cells", "state"), 0.0)
        self.baled, self.parts, self.slept = None, {}, False
        self.over = ""
        yard.live = True
        if self.hosting:
            self.farm.marks = []
            for who in list(room.people):
                if who:
                    self.came(who)
        else:
            self.farm.ask_for = lambda *a: room.send(["do", *a], to=0)

    @property
    def farm(self):
        return self.yard.farm

    def name(self, who):
        p = self.room.people.get(who)
        if p is not None:
            self.names[who] = p.name
        return self.names.get(who, "Somebody")

    def colour(self, who):
        return COLOURS[who % len(COLOURS)]

    def tell(self, text, to=None, good=True):
        """A line in everybody's list of what's happened (the host)."""
        self.yard.note(text, good)
        self.room.send(["note", text, good], to=to)

    # -- the host

    def whole(self, who=None):
        """All of the farm, to somebody or everybody."""
        d = self.farm.to_dict(True)
        for name, f in d.pop("fields").items():
            self.room.send(["field", name, f], to=who)
        self.room.send(["whole", d], to=who)
        if who is None:
            self.farm.marks = []
        self.baled = None

    def came(self, who):
        name = self.name(who)
        first = who not in self.told
        self.told.add(who)
        if first:
            u = self.farm.visit(who)
            self.count[who] = 0
        self.farm.led.pop(who, None)
        self.count[who] += 1
        self.whole(who)
        self.due["units"] = 0.0
        if first:
            self.tell(f"{name} has come to help" + (", with a tractor" if u.guest else ""))
            procgen.play("ui_confirm", 0.4)

    def gone(self, who):
        if who in self.told:
            self.told.discard(who)
            self.farm.leave(who)
            self.beds.pop(who, None)
            self.tell(f"{self.name(who)} has gone home", good=False)

    def put(self, who):
        """The host's farm has moved them: what they say of where they are counts from the next time."""
        self.count[who] += 1
        self.farm.led.pop(who, None)
        self.due["units"] = 0.0

    def _pose(self, who, m):
        farm = self.farm
        u = farm.units[farm.others[who]]
        if m[1] != u.id or m[2] != self.count[who] or u.hand is not None:
            return                              # (from before they were put somewhere)
        x, z, yaw, v, steer = (number(q, -w, w) for q, w in zip(m[3:8], (400, 400, 100, 40, 1)))
        if math.hypot(x - u.x, z - u.z) > 30:
            return self.put(who)
        farm.lead(who, x, z, yaw, v, steer)

    def _do(self, who, m):
        """Something a guest asks for."""
        farm, what, a = self.farm, m[1], m[2:]
        u = farm.units[farm.others[who]]
        name, tool = self.name(who), farm.units.get(u.towing)
        field = lambda n: next(f for f in farm.fields if f.name == n)  # noqa: E731
        if what == "on":
            u.on = bool(a[0]) and u.hand is None and (tool is not None or u.kind.job == "reap")
        elif what == "hitch":
            if farm.hitch(farm.near(u), u):
                self.put(who)
        elif what == "unhitch":
            farm.unhitch(u)
        elif what == "fetch":
            if farm.fetch(farm.units[a[0]], u):
                self.put(who)
        elif what == "bring":
            to = a[0] if a[0] in farm.land.spots else field(a[0])
            if (isinstance(to, str) or to.owned) and farm.bring(u, to):
                self.put(who)
        elif what == "hire":
            if self.yard.hiring:
                farm.hire(u, field(a[0]))
        elif what == "dismiss":
            q = farm.units[a[0]]
            if q is u or q.id not in farm.driven:
                farm.dismiss(q)
        elif what == "take":
            if farm.take(who, farm.units[a[0]]):
                self.put(who)
        elif what == "seed":
            if tool is not None and a[0] in farm.sows(tool):
                tool.seed = a[0]
        elif what == "sleep":
            self.bed(who, number(a[0], 0, 3, True))
        else:
            text = self._trade(what, a, field)
            if text:
                self.tell(f"{name} {text}")
                procgen.play("coin", 0.4)
                self.due["state"] = 0.0
                self.yard.save()

    def _trade(self, what, a, field):
        """Buying and selling, from the one purse: what they've done, in words, if they could."""
        farm = self.farm
        if what == "collect" and a[0] in WHAT and farm.store.get(a[0], 0) > 0:
            coins = farm.collect(a[0])
            self.yard.sold(a[0])
            title = F.CROPS[a[0]].title.lower() if a[0] in F.CROPS else a[0]
            return f"sold the {title} for {coins:.0f} coins"
        if what == "sell":
            u = farm.units[a[0]]
            return f"{'sent back' if u.hired else 'sold'} the {u.kind.title.lower()}" if farm.give_back(u) else ""
        if not self.yard.shop and what != "cow":
            return ""
        if what == "buy" and a[0] in farm.offers():
            hired = bool(a[1])
            if len(farm.units) < 60 and farm.buy(a[0], hired) is not None:
                return f"{'hired' if hired else 'bought'} a {F.MACHINES[a[0]].title.lower()}"
        if what == "field":
            f = field(a[0])
            if farm.buy_field(f):
                self.yard.did("fields", sum(q.owned for q in farm.fields))
                return f"bought {f.title}"
        if what == "cow" and farm.buy_cow():
            self.yard.did("herd", farm.herd)
            return "bought a cow"
        return ""

    # -- the nights

    def sleep(self, days):
        """We'd like to sleep (or not after all): it's night when everybody would."""
        if self.hosting:
            self.bed(0, 0 if 0 in self.beds else days)
        else:
            self.room.send(["do", "sleep", 0 if self.room.me in self.beds else days], to=0)

    def awake(self):
        """Who isn't in bed yet."""
        return [p.id for p in list(self.room.people.values()) if not p.away and p.id not in self.beds]

    def bed(self, who, days):
        if self.yard.state == "night":
            return
        if days:
            self.beds[who] = days
        elif self.beds.pop(who, None) is None:
            return
        self.room.send(["beds", [[k, n] for k, n in self.beds.items()]])
        if self.awake():
            self._bed_note(who)

    def _bed_note(self, who):
        me = who == self.room.me
        if who in self.beds:
            self.yard.note("You'd like to sleep: waiting for the others" if me else
                           f"{self.name(who)} would like to sleep: the FARM menu has your bed")
        else:
            self.yard.note("You're up again" if me else f"{self.name(who)} is up again")

    def _night(self):
        days = min(self.beds.values())
        self.beds = {}
        self.farm.led.clear()
        self.room.send(["night"])
        self.slept = True
        self.yard.turn_in(days)

    # -- everybody

    def happened(self, e):
        """One of the farm's events, for the others."""
        if self.hosting:
            e = packed(e)
            if e is not None:
                self.room.send(["event", e])

    def listen(self, events):
        """Each frame: what the others have said and done. False once it's all over (over says why)."""
        for what, who, msg in events:
            try:
                if what == "msg":
                    (self._from_guest if self.hosting else self._from_host)(who, msg)
                elif what in ("came", "back") and self.hosting:
                    self.came(who)
                elif what == "left" and self.hosting:
                    self.gone(who)
                elif what == "away":
                    self.yard.note("The connection dropped: trying again" if who == self.room.me else
                                   f"{self.name(who)} has dropped out for a moment", False)
                elif what == "closed":
                    self.over = self.room.why or "The farm's shut."
            except WRONG:
                pass
        return not self.over

    def _from_guest(self, who, m):
        if who not in self.told or self.yard.state == "night":
            return
        if m[0] == "me":
            self._pose(who, m)
        elif m[0] == "do":
            self._do(who, m)

    def _from_host(self, who, m):
        if who != 0:
            return
        farm, yard, kind = self.farm, self.yard, m[0]
        if kind == "units":
            at = {number(k, 0, 1000, True): u for k, u in m[2]}
            was, me = farm.at, self.room.me
            put = farm.machines(m[1], number(at[me], 0, 1e6, True), number(m[3], 0, 1e9, True))
            farm.others = {k: u for k, u in at.items() if k != me}
            if put and was != farm.at:
                yard.sat_down()
            elif put:
                yard.eye = None
        elif kind == "cells":
            farm.change(m[1])
        elif kind == "state":
            farm.books(m[1])
        elif kind == "bales":
            farm.bales = bales_of(m[1])
        elif kind == "event":
            farm.heard(m[1])
        elif kind == "note":
            yard.note(net.clean(m[1], 120), bool(m[2]))
        elif kind == "beds":
            was, self.beds = set(self.beds), {number(k, 0, 1000, True): number(n, 1, 3, True) for k, n in m[1]}
            for k in was ^ set(self.beds):
                self._bed_note(k)
        elif kind == "night":
            self.beds, self.slept = {}, True
            yard.turn_in(1, self._dark())
        elif kind == "field":
            self.parts[str(m[1])] = m[2]
        elif kind == "whole":
            d, self.parts = dict(m[1], fields=self.parts), {}
            d["owned"] = [k for k, q in d["fields"].items() if q["owned"]]
            kept, self.slept = farm.events, False
            farm.whole(d)                       # (a new day, or we've been away: all of it again)
            farm.events = kept

    def _dark(self):
        """A guest's night: as long as the host's."""
        end = time.monotonic() + 120
        while self.slept and time.monotonic() < end:
            yield False

    def step(self, dt):
        """Each frame: tells the others what's new."""
        room, farm, yard = self.room, self.farm, self.yard
        for k in self.due:
            self.due[k] -= dt
        if room.state != "open":
            return
        if not self.hosting:
            u = farm.units[farm.at]
            if self.due["pose"] <= 0 and farm.n >= 0 and u.hand is None and yard.state != "night":
                self.due["pose"] = POSES
                room.send(["me", u.id, farm.n, *(round(float(q), 3) for q in (u.x, u.z, u.yaw, u.v, u.steer))],
                          to=0, key="me")
            return
        if yard.state == "night":
            if self.due["state"] <= 0:
                self._state()
            return
        if self.slept:                          # morning
            self.slept = False
            for who in self.told:
                self.put(who)
            self.whole()
        if self.beds and not self.awake():
            return self._night()
        busy = {who for who, uid in farm.others.items() if farm.units[uid].hand is not None}
        for who in busy ^ self.busy:            # a hand has got in, or out again somewhere else
            self.put(who)
        self.busy = busy
        if not self.told:
            farm.marks = []
            return
        if self.due["cells"] <= 0:
            self.due["cells"] = CELLS
            got = farm.changes()
            if got[0] or got[1]:
                room.send(["cells", got])
        if self.due["units"] <= 0:
            self.due["units"] = UNITS
            rows = [[u.id, u.name, round(float(u.x), 2), round(float(u.z), 2), round(float(u.yaw), 3),
                     round(float(u.v), 2), round(float(u.steer), 2), round(float(u.load), 3), u.crop,
                     bool(u.on) + 2 * bool(u.hired) + 4 * bool(u.guest), u.towing, u.by, u.seed,
                     u.hand.field.name if u.hand else None, round(u.pouring, 2), round(u.busy, 2)]
                    for u in farm.units.values()]
            at = [[0, farm.at]] + [[who, uid] for who, uid in farm.others.items()]
            for who in self.told:
                room.send(["units", rows, at, self.count[who]], to=who, key="units")
        if self.due["state"] <= 0:
            self._state()
        if len(farm.bales) != self.baled:
            self.baled = len(farm.bales)
            room.send(["bales", [[b[0], *(round(float(q), 2) for q in b[1:4])] for b in farm.bales[-600:]]],
                      key="bales")

    def _state(self):
        self.due["state"] = STATE
        self.room.send(["state", dict({k: getattr(self.farm, k) for k in KEPT},
                                      owned=[f.name for f in self.farm.fields if f.owned])], key="state")

    def leave(self):
        """Going home (the host: it's over for everybody), or it's over anyway."""
        self.yard.live, self.yard.shared = False, None
        if self.hosting:
            for who in list(self.farm.others):
                self.farm.leave(who)
            self.farm.marks = None
        self.room.close(0)

    # -- on the screen

    def tags(self, dl, f, cam, k):
        """People's names, over what they're driving."""
        farm = self.farm
        for who, uid in farm.others.items():
            u = farm.units.get(uid)
            if u is None:
                continue
            at = procgen.project(cam, f, (u.x, self.yard.ground(u.x, u.z) + 3.6, u.z))
            if at is not None and -40 < at[0] < f.width + 40 and 0 < at[1] < f.height:
                name_tag(dl, at[:2], self.name(who), self.colour(who), 14 * k)

    def dots(self):
        """{a machine's id: the colour of who's in it}, for the map."""
        return {uid: hud.col(tuple(round(c * 255) for c in self.colour(who))) for who, uid in
                self.farm.others.items()}

    def page(self, imgui):
        """Who's here."""
        room = self.room
        if room.code:
            imgui.text(f"Room code: {room.code}")
        elif room.hosting and room.addresses:
            imgui.text_wrapped("Friends on this Wi-Fi find the farm in their list, or type " + " or ".join(
                room.addresses[:2]))
        imgui.separator_text(f"Here: {len(room.people)} of {room.seats}")
        for p in list(room.people.values()):
            uid = self.farm.at if p.id == room.me else self.farm.others.get(p.id)
            u = self.farm.units.get(uid)
            imgui.text_colored((*self.colour(p.id), 1.0), p.name + (" (you)" if p.id == room.me else ""))
            imgui.same_line()
            imgui.text_disabled(("connection dropped" if p.away else "in bed" if p.id in self.beds else
                                 u.kind.title.lower() if u else "") + ("" if p.id != 0 else ", the farmer"))
            if room.hosting and p.id:
                imgui.same_line()
                if imgui.small_button(f"Send home##{p.id}"):
                    room.kick(p.id, "The farmer sent you home.")
        imgui.text_wrapped("Everybody pays and earns from the one purse. When all of you want to sleep, it's night.")
