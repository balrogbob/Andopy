"""Ships in a base's own hangar, for procibattle.skirmish: a hangar's door (hullparts) that opens outside from a chamber
lets small and medium ships in, if they fit. Asked to, the base opens it, and she's brought before it, in, turned round
where there's room for that, and set down; then it shuts. Flown in by hand through an open one, she's taken from there.

    why, plan = scene.may_house()            # "" and a Plan, or why not (both empty: there's no hangar near)
    scene.house(plan)                        # scene.setting is a Stow till she stands: .stage
    scene.housed                             # (Base, Gate) of the hangar she stands in, or None
    scene.unhouse()                          # out again, as pushing up does: "" or why not
    scene.hall()                             # (the rock, its Base, a Gate) where she's in one now, moving or not

While she's before the door the controls have her back; in it they haven't. Places are a Gate's: x across, y up from
its sill, z outwards. A ship's .girth (half her width, and how far up she goes) is asked of whoever draws her, if it's
there. So are the doors, of scene.doorman: .share(rock's key, step) is how far open one is (None: it's not to be seen,
and opens by itself), .send(key, step, to) has it opened or shut.

Events: ("housing", base's name), ("housed", base's name), ("unhousing", name), ("kept", why), and as she's yours again
("lifted", key) and ("aloft", name)."""
import math
from dataclasses import dataclass, field

from . import deepspace as ds, hullparts
from .berthing import _between, _curve, smooth, steady
from .deepspace import add, dot, mul, size, sub

ZERO = 0.0, 0.0, 0.0
FROM = 700.0                                             # metres from the rock: where it can be asked
ROOM = 0.5                                               # metres round her, in the door and in the hall
LIFT = 1.2                                               # metres over the floor, as she's brought in
SPEED, SIDE, DROP = 7.0, 3.0, 1.2                        # m/s, at most: in; sideways; down
TURN = 0.6                                               # radians a second
LEAVE = 14.0                                             # m/s, as she's let go
CATCH = 25.0                                             # m/s: no faster, to be taken out of your hands
HAUL = 2.4                                               # m/s: a door that nobody sees
OPEN = 0.98
LINGERS = 40.0                                           # seconds a door stays open for a ship that's still outside
OUT = (1.0, 0.0, 0.0, 0.0)                               # her nose to the door; and away from it
IN = (0.0, 0.0, 1.0, 0.0)
UP = (0.0, 1.0, 0.0)


@dataclass
class Gate:
    """A hangar's door, and the chamber behind it, in the door's own axes."""
    step: int
    room: int
    wide: float
    high: float
    at: tuple                                            # where it is in the rock's axes, and how it's turned there
    q: tuple
    low: tuple                                           # the hall's corners
    top: tuple

    def of(self, p):
        """A place of the rock's, in its axes."""
        return ds.qback(self.q, sub(p, self.at))

    def out(self, p):
        return add(self.at, ds.qturn(self.q, p))

    def holds(self, p, slack=0.0):
        """Whether a place (its own axes) is in the hall."""
        return all(a - slack < v < b + slack for a, v, b in zip(self.low, p, self.top))


@dataclass
class Plan:
    """How one ship gets in, and where she'll stand."""
    key: tuple
    gate: Gate
    lane: float                                          # x, in the door
    over: float                                          # y, as she goes
    front: tuple                                         # where she's first brought
    clear: float                                         # z, from where on she may go up to that
    spot: tuple                                          # where she stands
    turns: bool                                          # whether there's room to turn her in there


@dataclass
class Leg:
    name: str
    long: float
    a: tuple
    b: tuple
    qa: tuple
    qb: tuple
    va: tuple = None                                     # how fast it's begun and ended, or eased at both ends
    vb: tuple = ZERO


@dataclass
class Stow:
    """A base having the helm of a ship."""
    key: tuple
    plan: Plan
    leaves: bool
    legs: list = field(default_factory=list)
    i: int = 0
    t: float = 0.0
    last: tuple = None

    @property
    def stage(self):
        """"over", "wait", "in", "turn", "side", "down"; or "wait", "up", "side", "out", "turn"."""
        return self.legs[min(self.i, len(self.legs) - 1)].name

    @property
    def share(self):
        whole = sum(g.long for g in self.legs)
        return min(1.0, (sum(g.long for g in self.legs[:self.i]) + self.t) / max(1e-6, whole))

    @property
    def yours(self):
        """Whether the controls would have her back."""
        return not self.leaves and self.stage in ("over", "wait")


def gates(base):
    """The Gates of a hideout.Base."""
    b = base.building
    if getattr(base, "_gates", None) is None or base._gates[0] is not b.steps:
        base.air.look()
        base._gates = b.steps, [g for i, s in enumerate(b.steps) if s.name == "hangar" and (g := _gate(base, i, s))]
    return base._gates[1]


def _gate(base, i, s):
    import numpy as np
    from .hideout import Air, _quat
    (wide, high, thick), air, m = s["size"], base.air, np.asarray(s.matrix, float)
    rooms = [air.beyond(s, 0.0, min(high * 0.5, 1.0), e * (thick / 2 + 0.2), (0, 0, e)) for e in (-1, 1)]
    if (rooms[0] == Air.OUT) == (rooms[1] == Air.OUT):
        return None
    if rooms[1] != Air.OUT:                              # (its own z goes in: about it turns)
        m = m @ np.diag((-1.0, 1.0, -1.0, 1.0))
    room = air.rooms[max(rooms)][0]
    r = base.building.steps[room]
    if r.name != "chamber":
        return None
    there = np.linalg.inv(m) @ np.asarray(r.matrix, float)
    straight = np.abs(there[:3, :3])
    if (np.minimum(straight, np.abs(1.0 - straight)) > 0.02).any() or there[1, 1] < 0.9:
        return None                                      # (askew: no ship would be put in there)
    x, y, z = r["size"]
    w = hullparts.WALL
    ends = np.array([(e * (x / 2 - w), h, d * (z / 2 - w), 1.0) for e in (-1, 1) for d in (-1, 1)
                     for h in (hullparts.FLOOR, y - w)]) @ there.T
    return Gate(i, room, wide, high, base.out(m[:3, 3]), ds.qunit(ds.qmul(base.q, _quat(m))),
                tuple(map(float, ends[:, :3].min(0))), tuple(map(float, ends[:, :3].max(0))))


def _meets(a, b):
    return all(p < w and v < q for p, q, v, w in zip(*a, *b))


class Hangars:
    """The part of a Scene that has to do with it."""
    doorman, _asked_of, _ajar = None, None, None

    # ------------------------------------------------------------------ the ship, and the doors
    def girth(self, s=None):
        """(half her width, how far she goes up, how far down to her feet, half her length)."""
        from .perching import _tall
        s = s or self.ship
        long, small = s.spec["long"], s.spec["size"] == "S"
        wide, up = getattr(s, "girth", None) or (long * (0.43 if small else 0.29), long * (0.20 if small else 0.18))
        return wide, up, _tall(s), long / 2

    def _door(self, key, step):
        got = self.doorman.share(key, step) if self.doorman is not None else None
        return got if got is not None else (self._ajar or {}).get((key, step), [0.0])[0]

    def _door_to(self, key, step, to, lingers=0.0):
        """Has it opened or shut. lingers: seconds till it shuts itself."""
        if self._ajar is None:
            self._ajar = {}
        d = self._ajar.setdefault((key, step), [0.0, None, 0.0])
        if d[1] != to:
            d[1] = to
            if self.doorman is not None:
                self.doorman.send(key, step, to)
        d[2] = lingers

    def _let_by(self):
        """A friend's ship that comes or goes has the door open here too."""
        some = [m for m in self.movers.values() if m.whose >= 0 and not m.fort and m.kind != "suit" and
                0.3 < size(m.ship.vel) < 60.0]
        for _, k, b in self._bases_near() if some else ():
            for g in gates(b):
                for m in some:
                    x, y, z = g.of(ds.qback(self.rock_turned(k), self.space.look(k.at, m.ship.at)))
                    if abs(x) < g.wide and -2.0 < y < g.high * 1.5 and g.low[2] < z < m.long + 30.0:
                        self._door_to(k.key, g.step, 1.0, 5.0)

    def _doors_step(self, dt):
        self._let_by()
        for (key, step), d in list((self._ajar or {}).items()):
            share, to, left = d
            b = self.base_on(self._stones[key]) if key in self._stones else None
            g = next((g for g in gates(b) if g.step == step), None) if b is not None else None
            if g is None:                                # (somebody's built there)
                del self._ajar[key, step]
                continue
            most = HAUL * dt / g.high
            d[0] = share + max(-most, min(most, to - share))
            if left > 0:
                d[2] = left - dt
                if d[2] <= 0:
                    self._door_to(key, step, 0.0)
            elif to == 0.0 and d[0] == 0.0:
                del self._ajar[key, step]

    # ------------------------------------------------------------------ whether she fits, and where
    def _bases_near(self, far=FROM):
        """[(how far, the rock, its Base)] of those with a hangar."""
        out = []
        for i, k in enumerate((*self.rocks, *self.moorings)):
            away = size(self.rel(k.at)) - k.size / 2
            if away < far and (self.rock_kept(k) or {}).get("base"):
                b = self.base_on(k)
                if gates(b):
                    out.append((away, i, k, b))
        return [(a, k, b) for a, _, k, b in sorted(out)]

    def may_house(self):
        """("", a Plan), or (why not, None); ("", None) if there's no hangar to be asked."""
        s = self.ship
        if self.docked or self.suited or self.podded or self.tow is not None or self.setting is not None or \
                self.clamped is not None or self.perched is not None or s.stride:
            return "", None
        was = self._asked_of
        if was is not None and was[0] is s and abs(was[1] - self.u.time) < 0.5 and was[2] == getattr(s, "girth", None):
            return was[3]
        got = "", None
        for _, k, b in self._bases_near():
            for g in gates(b):
                why, plan = self.plan_in(k, b, g)
                if plan is not None and (got[1] is None or plan.turns > got[1].turns):
                    got = "", plan
                elif got == ("", None):
                    got = why, None
            if got[1] is not None:
                break
        self._asked_of = s, self.u.time, getattr(s, "girth", None), got
        return got

    def plan_in(self, k, b, g, at=None):
        """How your ship gets in through a Gate: ("", a Plan) or (why not, None). at: she's in the door already."""
        s = self.ship
        if not s.spec["lands"] or s.spec["size"] not in "SM":
            return "She's too big for a hangar", None
        wide, up, tall, half = self.girth()
        (x0, low, deep), (x1, top, _) = g.low, g.top
        if 2 * (wide + ROOM) > g.wide:
            return f"The hangar's door is too narrow for her: {g.wide:.0f} m, and she's {2 * wide:.0f} m wide", None
        spare = min(g.high, top) - max(0.0, low) - tall - up
        if spare < 0.35:
            return f"The hangar's door is too low for her: she's {tall + up:.0f} m high", None
        lift = min(LIFT, spare * 0.5)
        over = max(0.0, low) + lift + tall
        near, far = -(half + 1.0), deep + half + ROOM
        if far > near or x1 - x0 < 2 * (wide + ROOM):
            return f"The hangar's too short for her: {-deep:.0f} m, and she's {2 * half:.0f} m long", None
        solid = self._in_hall(k, b, g)
        side = min(g.wide / 2 - wide - ROOM, x1 - wide - ROOM, -x0 - wide - ROOM)
        if side < 0:
            return "There's a wall in her way, in there", None
        y0, y1 = over - tall - lift * 0.6, over + up + 0.1
        free = lambda *c: not any(_meets(((min(c[0], c[2]), y0, min(c[1], c[3])), (max(c[0], c[2]), y1, max(
            c[1], c[3]))), q) for q in solid)            # noqa: E731
        best = None
        nx, nz = max(1, int((x1 - x0 - 2 * wide - 1.0) / 3.0)), max(1, int((near - far) / 3.0))
        for i in range(nx + 1):
            x = x0 + wide + ROOM + (x1 - x0 - 2 * wide - 2 * ROOM) * i / nx
            lane = max(-side, min(side, x)) if at is None else max(-side, min(side, at[0]))
            for j in range(nz + 1):
                z = near + (far - near) * j / nz
                if not free(lane - wide, z - half, lane + wide, 0.0) or \
                        not free(min(lane, x) - wide, z - half, max(lane, x) + wide, z + half):
                    continue
                r = half + 0.6                           # (round she goes, before she's put aside)
                turns = x0 < lane - r and lane + r < x1 and deep < z - r and z + r < -0.5 and \
                    free(lane - r, z - r, lane + r, z + r)
                score = -1e3 * turns + abs(x - (x0 + x1) / 2) + 0.5 * abs(z - (near + far) / 2) + abs(x - lane)
                if best is None or score < best[0]:
                    best = score, lane, x, z, turns
        if best is None:
            return "There's no room for her in the hangar: something's in the way", None
        _, lane, x, z, turns = best
        way = self._way_out(k, b, g, lane, over)
        if way is None:
            return f"There's {'ground' if k.sea else 'rock'} before the hangar's door", None
        return "", Plan(k.key, g, lane, over, *way, (x, low + tall, z), turns)

    def _in_hall(self, k, b, g):
        """What stands in it: [(low corner, high corner)]."""
        import numpy as np
        out = []
        m = np.eye(4)
        m[:3, :3] = np.array([ds.qback(g.q, ds.qturn(b.q, e)) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]).T
        m[:3, 3] = g.of(b.at)
        for t in b.building.things():
            if t.step in (g.step, g.room) or t.hinge is not None and b.building.steps[t.step].name in hullparts.SETS:
                continue
            lo, hi = t.box
            c = np.array([(x, y, z, 1.0) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) @ m.T
            lo, hi = c[:, :3].min(0), c[:, :3].max(0)
            if hi[1] > g.low[1] + 0.15 and _meets((lo + 0.05, hi - 0.05), (g.low, (*g.top[:2], 0.0))):
                out.append((tuple(lo), tuple(hi)))
        t = self.rock_turned(k)
        for o in self.movers.values():
            if o.fort or o.kind == "suit":
                continue
            p = g.of(ds.qback(t, self.space.look(k.at, o.ship.at)))
            if g.holds(p, 2.0):
                r = o.long / 2 + 0.3
                out.append((sub(p, (r, r, r)), add(p, (r, r, r))))
        return out

    def _way_out(self, k, b, g, lane, over):
        """(where she's clear of the rock before a door, from which z on she may climb to it), or None."""
        import numpy as np
        w = self.work_on(k)
        wide, up, tall, half = self.girth()
        across = [(x, y) for x in (-wide, 0.0, wide) for y in (up, 0.0, 0.5 - tall)]
        clear, need = half + 1.5, max(wide, up, tall) + 2.0

        def rock(c):
            """How far out of it those places are."""
            return w.at(np.asarray(g.at) + np.array([ds.qturn(g.q, p) for p in c]))

        if (rock([(lane + x, over + y, z) for z in np.arange(1.0, clear + half, 2.0) for x, y in across]) < 0.1).any():
            return None
        for climb in (0.0, 0.2, 0.45, 0.8):
            far = max(half * 1.4 + 10.0, clear + 8.0)
            while far < 420.0:
                mid = lane, over + climb * (far - clear), far
                if float(w.whole([g.out(mid)])[0]) > need:
                    line = [(lane + x, over + climb * max(0.0, z - clear) + y, z)
                            for z in np.arange(clear, far + half, 2.5) for x, y in across]
                    if (rock(line) > 0.1).all():
                        return mid, clear
                    break
                far += 5.0
        return None

    # ------------------------------------------------------------------ in
    def house(self, plan=None):
        """She's brought in: whether that's begun."""
        if plan is None:
            _, plan = self.may_house()
        if plan is None or plan.key not in self._stones:
            return False
        k, g = self._stones[plan.key], plan.gate
        t = self._stilled(k)
        at, vel, q = self._seen_from(k, g)
        far = size(sub(plan.front, at))
        long = min(40.0, max(3.0, far / 24.0))
        vel = mul(vel, min(1.0, 2.0 * far / long / max(1e-6, size(vel))))
        w = Stow(k.key, plan, False, [Leg("over", long, at, plan.front, q, IN, vel), Leg("wait", 0.0, plan.front,
                                                                                         plan.front, IN, IN)])
        w.legs += self._legs_in(plan, plan.front, ZERO)
        self._have(w, t)
        self.events.append(("housing", self.base_on(k).name))
        return True

    def _have(self, w, t):
        """The base has her."""
        self.setting, self.auto, self.ship.stride, self.target = w, None, 0.0, None
        self._door_to(w.key, w.plan.gate.step, 1.0)

    def _seen_from(self, k, g):
        """Your ship in a Gate's axes: where, how fast, how she's turned."""
        s, t = self.ship, self.rock_turned(k)
        back = lambda q: ds.qunit(ds.qmul((q[0], -q[1], -q[2], -q[3]), s.q))     # noqa: E731
        return g.of(ds.qback(t, self.space.look(k.at, s.at))), ds.qback(g.q, ds.qback(t, s.vel)), \
            back(ds.qmul(t, g.q))

    def _legs_in(self, p, at, vel, q=IN):
        x, y, z = p.spot
        stop, legs = (p.lane, p.over, z), []
        first = at
        if at[2] > p.clear + 1.0:                        # (level by the time her nose is in it)
            first = p.lane, p.over, p.clear
            far = size(sub(first, at))
            legs.append(Leg("in", max(1.5, far / SPEED), at, first, q, IN, vel, (0.0, 0.0, -SPEED * 0.6)))
            vel, q = legs[-1].vb, IN
        far = size(sub(stop, first))
        vel = mul(vel, min(1.0, SPEED * 1.6 / max(1e-6, size(vel))))
        legs.append(Leg("in", max(2.0, far * 1.5 / SPEED), first, stop, q, IN, vel))
        now = IN
        if p.turns:
            legs.append(Leg("turn", math.pi / TURN + 0.5, stop, stop, IN, OUT))
            now = OUT
        over = x, p.over, z
        if abs(x - p.lane) > 0.05:
            legs.append(Leg("side", max(1.0, abs(x - p.lane) * 1.5 / SIDE), stop, over, now, now))
        legs.append(Leg("down", max(1.2, size(sub(over, p.spot)) * 1.5 / DROP), over, p.spot, now, now))
        return legs

    def _by_hand(self, dt):
        """She's flown at a base, or stands in its hangar without anybody having said so: whether the base has her, or
        she's between its doorposts (where there's no rock to be run into)."""
        s, r = self.ship, self.ship.spec["long"]
        if self.suited or self.podded or s.stride or self.setting is not None or self.perched is not None:
            return None
        for _, k, b in self._bases_near(r + 60.0):
            for g in gates(b):
                at, vel, q = self._seen_from(k, g)
                if g.holds(at) and at[2] < -1.0 and size(vel) < 3.0:
                    self._stand_on(k)
                    self.events.pop()
                    self.u.you.more["perch"]["hall"] = True
                    return k
                wide, up, tall, half = self.girth()
                if not (abs(at[0]) < g.wide / 2 and -1.0 < at[1] < g.high + 1.0 and -2.0 < at[2] < half * 2 + 8.0):
                    continue
                if at[2] > half + 3.0:
                    return k
                fast = size(vel)
                if vel[2] < -0.2 or at[2] < half:
                    why, plan = self.plan_in(k, b, g, at) if self._door(k.key, g.step) > OPEN and fast < CATCH else \
                        ("", None)
                    if plan is not None:
                        w = Stow(k.key, plan, False, self._legs_in(plan, at, vel, q))
                        self._stilled(k)
                        self._have(w, None)
                        self.events.append(("housing", b.name))
                        return k
                    n = ds.qturn(self.rock_turned(k), ds.qturn(g.q, (0.0, 0.0, -1.0)))
                    if why:
                        self.events.append(("kept", why))
                    self._knock(self.space.move(s.at, mul(n, 10.0)), max(1.0, -vel[2]), n)
                return k
            self._walls(k, b)
        return None

    def _walls(self, k, b):
        """What stands of a base is as hard as the rock."""
        s = self.ship
        half, fast = s.spec["long"] * 0.45, size(s.vel)
        p = self.in_rock(k, ZERO)
        if fast < 0.5 or b.far(p) > half:
            return
        import numpy as np
        t = self.rock_turned(k)
        way = ds.unit(s.vel)
        hit = b.building.ray(np.asarray(b.of(p)), np.asarray(ds.qback(b.q, ds.qback(t, way))), half)
        if hit is not None:
            self._knock(self.space.move(s.at, mul(way, 10.0)), fast, way)

    # ------------------------------------------------------------------ a while of it
    def _stow_step(self, dt, held):
        w, s, k = self.setting, self.ship, self._stones.get(self.setting.key)
        g = w.plan.gate
        if k is None or self.suited or self.podded or held and w.yours and w.i + w.t > 1.5:
            self.setting = None
            if k is not None:
                self._door_to(w.key, g.step, 1.0, LINGERS)
            self.events.append(("lifted", w.key))
            return
        leg = w.legs[w.i]
        if leg.name != "wait" or self._door(w.key, g.step) > OPEN:
            w.t += dt
            if w.t >= leg.long:
                if w.i == len(w.legs) - 1:
                    w.t = leg.long
                else:
                    w.i, w.t = w.i + 1, 0.0
                    leg = w.legs[w.i]
        c = min(1.0, w.t / leg.long) if leg.long > 0 else 0.0
        if leg.name == "turn":
            p = leg.a
            q = ds.qabout(UP, math.pi * (1.0 - steady(w.t, leg.long)))
        else:
            p = _curve(leg.a, leg.va, leg.b, leg.vb, c, leg.long) if leg.va is not None else \
                add(leg.a, sub(leg.b, leg.a), smooth(c))
            q = _between(leg.qa, leg.qb, smooth(c * 1.25)) if leg.qa != leg.qb else leg.qb
        t, at = self.rock_turned(k), g.out(p)
        if leg.name == "over":
            at = self._over_it(k, at, c, s.spec["long"] * 0.6, g.out(leg.b))
        last, w.last = w.last, at
        s.at, s.q = self.space.move(k.at, ds.qturn(t, at)), ds.qunit(ds.qmul(t, ds.qmul(g.q, q)))
        s.vel = ds.qturn(t, mul(sub(at, last), 1.0 / dt)) if dt > 0 and last is not None else ZERO
        s.spin, s.stride, s.push = ZERO, 0.0, ZERO
        s.sense()
        if w.i == len(w.legs) - 1 and w.t >= leg.long:
            self._stowed(k, w)

    def _over_it(self, k, p, c, r, end):
        """Out of the rock, and round the base, on the way to its door."""
        from .perching import up_at
        w, b = self.work_on(k), self.base_on(k)
        ends = smooth((c - 0.55) / 0.45)                 # (the door's nearer to them than she'd go elsewhere)
        deep = r + (min(r, float(w.whole([end])[0]) - 0.5) - r) * ends - float(w.whole([p])[0])
        if b is not None:
            deep = max(deep, (r - b.far(p)) * 1.5 * (1.0 - ends))
        return add(p, up_at(k, w, p), deep) if deep > 0 else p

    def _stowed(self, k, w):
        g, s, name = w.plan.gate, self.ship, self.base_on(k).name
        self._door_to(w.key, g.step, 0.0)
        if not w.leaves:
            self._stand_on(k)
            self.events.pop()                            # (that she's down on a rock)
            self.u.you.more["perch"]["hall"] = True
            self.events.append(("housed", name))
            return
        self.setting = None
        s.vel = ds.qturn(self.rock_turned(k), ds.qturn(g.q, (0.0, 0.0, LEAVE)))
        self.events += [("lifted", w.key), ("aloft", name)]

    # ------------------------------------------------------------------ and out
    @property
    def housed(self):
        """(the Base, the Gate) of the hangar your ship stands in, or None."""
        d = self._perch()
        k = self.perched if d and d.get("hall") else None
        b = self.base_on(k) if k is not None else None
        g = next((g for g in gates(b) if g.holds(g.of(tuple(d["at"])), 0.5)), None) if b is not None else None
        return (b, g) if g is not None else None

    def hall(self):
        """(the rock, its Base, the Gate) where your ship's in a hangar, or in the door of one; else None."""
        w = self.setting
        if isinstance(w, Stow):
            k = self._stones.get(w.key)
            b = self.base_on(k) if k is not None else None
            if b is not None and self._seen_from(k, w.plan.gate)[0][2] < self.girth()[3]:
                return k, b, w.plan.gate
        elif (got := self.housed) is not None:
            return self.perched, *got
        return None

    def unhouse(self):
        """Out she goes: "", or why not."""
        got, k = self.housed, self.perched
        if got is None:
            return "There's no door for her to go out by"
        b, g = got
        at, _, q = self._seen_from(k, g)
        wide, up, tall, half = self.girth()
        side = max(0.0, g.wide / 2 - wide - ROOM)
        lane = max(-side, min(side, at[0]))
        over = max(at[1], max(0.0, g.low[1]) + tall) + \
            min(LIFT, max(0.1, (min(g.high, g.top[1]) - max(0.0, g.low[1]) - tall - up) * 0.5))
        solid = self._in_hall(k, b, g)
        y0, y1 = at[1] - tall + 0.2, over + up
        for a, c in (((min(at[0], lane) - wide, y0, at[2] - half), (max(at[0], lane) + wide, y1, at[2] + half)),
                     ((lane - wide, y0, at[2] - half), (lane + wide, y1, 0.0))):
            if any(_meets((a, c), o) for o in solid):
                return "Something's in her way, in there"
        way = self._way_out(k, b, g, lane, over)
        if way is None or g.wide < 2 * wide:
            return "She won't go through that door" if way is not None else \
                f"There's {'ground' if k.sea else 'rock'} before the hangar's door"
        front, clear = way
        ahead = dot(ds.qturn(q, (0.0, 0.0, 1.0)), (0.0, 0.0, 1.0)) > 0
        now, past = (OUT if ahead else IN), (lane, over, clear)
        high, mid = (at[0], over, at[2]), (lane, over, at[2])
        legs = [Leg("wait", 0.0, at, at, q, q), Leg("up", max(1.2, (over - at[1]) * 1.5 / DROP), at, high, q, now)]
        if abs(lane - at[0]) > 0.05:
            legs.append(Leg("side", max(1.0, abs(lane - at[0]) * 1.5 / SIDE), high, mid, now, now))
        v = 0.0, 0.0, SPEED
        legs.append(Leg("out", max(2.0, (clear - at[2]) * 1.5 / SPEED), mid, past, now, now, ZERO, v))
        end = (0.0, 0.0, LEAVE) if ahead else ZERO
        legs.append(Leg("out", max(1.5, size(sub(front, past)) * 1.2 / SPEED / (1.5 if ahead else 1.0)), past, front,
                        now, now, v, end))
        if not ahead:
            legs.append(Leg("turn", math.pi / TURN + 0.5, front, front, IN, OUT))
        plan = Plan(k.key, g, lane, over, front, clear, at, ahead)
        del self.u.you.more["perch"]
        self._have(Stow(k.key, plan, True, legs), None)
        self.events.append(("unhousing", b.name))
        return ""

    def _beside_her(self):
        """Where you get out of her in a hangar: on its floor, as near as there's room. Or None: she isn't in one."""
        got, k = self.housed, self.perched
        if got is None:
            return None
        b, g = got
        at = self._seen_from(k, g)[0]
        wide, _, _, half = self.girth()
        solid = self._in_hall(k, b, g)
        y = g.low[1]
        for z in (at[2] + half * 0.4, at[2], at[2] - half * 0.6, at[2] + half + 1.2, at[2] - half - 1.2):
            beyond = abs(z - at[2]) > half
            for x in (0.0, ) if beyond else (wide + 1.0, -wide - 1.0):
                p = at[0] + x, y + 1.0, z
                if g.holds(p, -0.6) and not any(_meets((sub(p, (0.4, 0.9, 0.4)), add(p, (0.4, 0.9, 0.4))), o)
                                                for o in solid):
                    return self.space.move(k.at, ds.qturn(self.rock_turned(k), g.out(p)))
        return None


__all__ = ["Gate", "Hangars", "Plan", "Stow", "gates"]
