"""Going over with the marines yourself, for procibattle.skirmish and on foot: what procibattle.boarding does out of
your sight, you can be in the middle of.

    scene.go_along(mover)                    # you're at the controls of a pod, marines in the back; fly it to her
    scene.podded, scene.clamped              # she has guns, and so have her friends: get hold of her hull and hang on
    ("storm", mover id)                      # among scene.events: it's cut through, and the door's open
    fight = scene.go_in(interior, style)     # a Melee: the rooms of a hifi.rooms.Interior, and who's fighting in them
    fight.walk(move, dt, run); fight.yaw, fight.pitch; fight.shoot(dt, held); fight.step(dt)
    fight.over                               # "", "won" or "lost"
    scene.go_home(); scene.take_helm()       # out again, to your own ship, or to the one you've taken

Lose the pod on the way and you're thrown clear in your suit, with the usual chances. Lose your life aboard and that's
all: nobody in there is going to carry you to a harbour. Then there's ("slain", whose) among the events, and a game
should end for good.

And stations can be boarded from inside. There's one ship made for it, the Marauder (u.marauder_at() has the port she's
for sale in): she docks like anybody else, wherever they aren't your enemies, with thirty marines behind the door.

    scene.may_storm()                        # why not, "" when you can, None when there's nothing to storm
    fight = scene.storm_within(interior, at) # no pods, no cutting: a Melee from the hangar on
    fight.chief                              # who commands there: when they fall, the rest give up

Their people are your enemies from that moment (INSIDE off what they think of you, and no better than that after it).

Levels are what they are in boarding: somebody of level 1 goes down with one hit, somebody of level 5 with five. Needs
no more than the standard library; the Interior comes from outside.
"""
import heapq
import math
from dataclasses import dataclass, field

from . import boarding, deepspace as ds
from .names import Names
from . import cybernetics, touching
from .deepspace import add, mul, size, sub, unit
from .outland import GRENADE, GUNS, KNIFE, Deck, Folk, foot, spend
from .robots import chromed, kind_of, strength
from .warding import Warded

ZERO = (0.0, 0.0, 0.0)
FOE = -0.35  # universe's: under this they shoot at you
POD = "boarding pod"
WITH = 9  # marines in the back of yours
GENTLE = 70.0  # metres a second: any faster and it's no way to arrive
PATIENCE = 80.0  # seconds the other pods wait for you
ABREAST = 11  # of yours in the same rooms at once: the rest are at it on the other decks
MEET = 7  # and of theirs; more come
COME = 3.0  # seconds between them, when somebody's fallen
STEP = 0.4  # metres: a pace of whoever looks for a way
FAR = 62.0  # and how far from the door anybody goes,
DEEP = 88.0  # or when there's a commander to be found
LIFE = 40.0  # what of your guns' damage one hit is
SHOTS = 3.0  # seconds between somebody's
SEE, NEAR = 36.0, 13.0  # metres
BLOW = (13.0, 2.0)  # what one of their hits does to you, and more for each level
INSIDE = -0.5  # what a station's people think of being boarded by a guest
CHIEF = 5, 9  # the level of whoever commands a station, and the hits they take
QUICK = {"robot": 0.75, "cyborg": 0.5, "borg": 0.35, "wolf": 0.3}  # how soon they shoot again
CELLS, LEFT = 90, 14  # what the marines see you have, and what's to be picked up from whoever's down


@dataclass
class Fighter(Folk):
    """One of a Melee. Folk's clip, path and so on, and"""
    side: str = "theirs"  # or "yours"
    level: int = 1
    hits: int = 1  # it can still take
    id: int = 0
    entry: object = None  # one of yours: boarding.Raid.men's
    wound: float = 0.0
    cool: float = 1.0  # till the next shot
    think: float = 0.0
    foe: int = -1  # who it's shooting at: an id, 0 for you
    down: float = -1.0  # seconds since it fell, or less than nothing
    holds: bool = False  # stays where it is till somebody comes
    given: bool = False  # it's given up
    left: int = 0  # cells to be had from it
    chief: bool = False  # it commands: when it falls, that's that
    goal: tuple = field(default=())
    meek: bool = False  # it's nobody's soldier: it keeps out of the way


class Melee(Deck, Warded):
    """The fight aboard. It's a Deck: .folk (Fighters), .at, .yaw, .pitch, .walk()."""
    yields = True  # the last of them give up

    def __init__(self, scene, raid, inn, faction="league", people=None, at=None, shut=None, chief=""):
        """at: where you come in (a pod's door, otherwise); shut(at): whether something stands there that isn't the
        Interior's; chief: the name of whoever commands the place, if that's who you're after."""
        super().__init__(inn, "league", raid.id, 0.0)
        self.live = []  # grenades on their way: [place, how fast, how long till they burst]
        self.scene, self.raid, self.u = scene, raid, scene.u
        self.faction = faction
        from .universe import FACTIONS
        self.people = people or FACTIONS.get(faction, FACTIONS["league"])["people"]
        self.folk, self.events, self.next, self.over = [], [], 1, ""
        self.come = 0.0
        self.t, self.calm, self.wait, self.elsewhere, self.looked = 0.0, 9.0, 0.0, 0.0, 0
        self._open = [(x0, z0, x1, z1) for x0, z0, x1, z1, _ in inn._ways()]
        self.shut, self.chief = shut, None
        self.at = self.door = at or self._breach()
        self.y = inn.floor(*self.at) or 0.0
        self._spread(DEEP if chief else FAR)
        r = self.rng
        self.yaw = self._towards(self.at, max((q.middle for q in inn.rooms), key=lambda p: math.dist(p, self.at)))
        self.rest = [e for e in raid.men if e[1] not in raid.mine]
        for e in [e for e in raid.men if e[1] in raid.mine]:
            self._yours(e)
        self.theirs = list(raid.foes)
        r.shuffle(self.theirs)
        if chief:
            self.chief = self._add("theirs", *CHIEF, self._far_room(), name=chief, role="officer", holds=True,
                                   chief=True, left=LEFT)
            for _ in range(min(2, len(self.theirs) - 1)):
                n = self.theirs.pop()
                self._their(n, self._spot_by(self.chief.at, 4.0), role="guard", holds=True, left=LEFT)
        self._fill()
        f = foot(self.u)
        f["health"] = max(f["health"], 60.0)
        pack = self.u.you.pack
        pack["cell"] = max(pack.get("cell", 0), CELLS)

    # ------------------------------------------------------------------ the rooms
    def _breach(self):
        """Where the pod's come through."""
        inn = self.inn
        bay = next((q for q in inn.rooms if q.kind == "bay"), None)
        if bay is not None:
            hall = next((q for q in inn.rooms if q.name == "hall"), None)
            z = bay.z0 + 16.0 if hall is None or hall.z1 <= bay.z0 + 2 else bay.z1 - 16.0
            tries = [(x, z + a) for a in (0, 4, 8, -4) for x in (0.0, 5.0, -5.0, 9.0, -9.0)]
        else:
            tries = [tuple(getattr(inn, "way_out", None) or inn.rooms[-1].middle)]
        tries += [q.middle for q in inn.rooms]
        return next((p for p in tries if inn.floor(*p, 0.4) is not None), self._door())

    @staticmethod
    def _towards(a, b):
        return math.atan2(b[0] - a[0], b[1] - a[1])

    def clear(self, x, z):
        """Whether there's no wall at a place."""
        if self.shut is not None and self.shut((x, z)):
            return False
        return any(x0 <= x <= x1 and z0 <= z <= z1 for x0, z0, x1, z1 in self._open)

    def sees(self, a, b):
        n = int(math.dist(a, b) / 0.45) + 1
        return all(self.clear(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(1, n))

    def _free(self, i, j):
        return (i, j) in self.ways

    def _spread(self, far):
        """All the paces there's a way to from the door."""
        i, j = round(self.door[0] / STEP), round(self.door[1] / STEP)
        shut = self.shut or (lambda at: False)
        ok = lambda p: self.inn.floor(p[0] * STEP, p[1] * STEP, 0.27) is not None and not shut(  # noqa: E731
            (p[0] * STEP, p[1] * STEP))
        line = [p for p in ((i + a, j + b) for a in (0, 1, -1) for b in (0, 1, -1)) if ok(p)][:1]
        seen, self.ways = set(line), set(line)
        for a, b in line:
            for p in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                if p not in seen:
                    seen.add(p)
                    if math.hypot(p[0] - i, p[1] - j) * STEP < far and ok(p):
                        self.ways.add(p)
                        line.append(p)
        self.line = line  # (the nearest first, as people walk)

    def _reach(self, p):
        """The pace a place is on, or None if nobody gets there."""
        c = round(p[0] / STEP), round(p[1] / STEP)
        return c if c in self.ways and self.inn.floor(*p, 0.25) is not None else None

    def _cell(self, p):
        """The nearest free pace to a place."""
        i, j = round(p[0] / STEP), round(p[1] / STEP)
        for r in range(6):
            for a in range(-r, r + 1):
                for b in range(-r, r + 1):
                    if max(abs(a), abs(b)) == r and self._free(i + a, j + b):
                        return i + a, j + b
        return None

    def path(self, a, b, most=9000):
        """[(x, z)] from a to b round the furniture, or [] if there's no way."""
        s, t = self._cell(a), self._cell(b)
        if s is None or t is None:
            return []
        back, cost, line = {s: None}, {s: 0.0}, [(0.0, s)]
        while line and len(back) < most:
            _, p = heapq.heappop(line)
            if p == t:
                out = []
                while p is not None:
                    out.append((p[0] * STEP, p[1] * STEP))
                    p = back[p]
                return self._straight(out[::-1])
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                q = p[0] + di, p[1] + dj
                if not self._free(*q) or di and dj and not (
                        self._free(p[0] + di, p[1]) and self._free(p[0], p[1] + dj)):
                    continue
                c = cost[p] + (1.414 if di and dj else 1.0)
                if c < cost.get(q, 1e9):
                    cost[q], back[q] = c, p
                    heapq.heappush(line, (c + 1.3 * math.hypot(q[0] - t[0], q[1] - t[1]), q))
        return []

    def _straight(self, path):
        """A path without its needless corners."""
        out, i = path[:1], 0
        while i < len(path) - 1:
            k = min(len(path) - 1, i + 14)
            while k > i + 1:
                (x0, z0), (x1, z1) = path[i], path[k]
                n = int(math.dist(path[i], path[k]) / 0.3) + 1
                if all(self.inn.floor(x0 + (x1 - x0) * e / n, z0 + (z1 - z0) * e / n, 0.27) is not None
                       for e in range(1, n)):
                    break
                k -= 1
            out.append(path[k])
            i = k
        return out[1:]

    # ------------------------------------------------------------------ who's there
    def _spot_by(self, p, far):
        r = self.rng
        for i in range(40):
            a, d = r.uniform(0, 6.3), far * math.sqrt(r.random()) * (1 + i / 20)
            q = p[0] + math.sin(a) * d, p[1] + math.cos(a) * d
            if self._reach(q) is not None and self.sees(p, q) and all(
                    math.dist(q, f.at) > 0.7 for f in self.folk if f.down < 0) and math.dist(q, self.at) > 0.7:
                return q
        return p

    def _add(self, side, level, hits, at, **more):
        f = Fighter(more.pop("name", ""), more.pop("role", "guard"), more.pop("people", self.people),
                    more.pop("seed", self.rng.randrange(1, 9)), at, self.yaw, "idle", self.inn.floor(*at) or 0.0,
                    side=side, level=level, hits=hits, id=self.next, cool=self.rng.uniform(0.3, SHOTS), **more)
        self.next += 1
        self.folk.append(f)
        return f

    def _yours(self, e):
        _, h, hits = e
        return self._add("yours", h.level, hits, self._spot_by(self.door, 3.0), name=h.name, people=h.people,
                         seed=h.seed, hand=h.id, entry=e, make=h.make)

    def _their_spot(self):
        """Somewhere they could come from: not under your eyes."""
        r = self.rng
        rooms = [q for q in self.inn.rooms if q.name != "out"]
        best = self.inn.rooms[0].middle
        for i in range(60):
            q = r.choice(rooms)
            at = r.uniform(q.x0 + 0.5, q.x1 - 0.5), r.uniform(q.z0 + 0.5, q.z1 - 0.5)
            if self._reach(at) is None or any(math.dist(at, f.at) < 0.8 for f in self.folk if f.down < 0):
                continue
            far = min(math.dist(at, p) for p in [self.at] + [f.at for f in self.folk if f.side == "yours"])
            if far > 7 and not self.sees(at, self.at) or i > 40 and far > 5:
                return at
            best = at
        return best

    def _far_room(self):
        """The longest walk from the door, in a room if there is one: where they'd command from."""
        rooms = [q for q in self.inn.rooms if q.kind not in ("bay", "corridor") and q.name not in ("hall", "out")]
        a, b = next((p for p in reversed(self.line) if any(
            q.x0 + 1 < p[0] * STEP < q.x1 - 1 and q.z0 + 1 < p[1] * STEP < q.z1 - 1 for q in rooms)), self.line[-1])
        return a * STEP, b * STEP

    def _fill(self):
        """Whoever's fallen is made up for from the other decks."""
        while self.rest and len(self.up("yours")) < ABREAST:
            self._yours(self.rest.pop(0))
        while self.theirs and len(self.up("theirs")) < MEET and (not self.t or self.come <= 0):
            self.come = COME
            n = self.theirs.pop()
            role = self.rng.choice(("guard", "guard", "crew", "engineer", "officer"))
            self._their(n, self._their_spot(), role=role, holds=self.rng.random() < 0.45,
                        left=LEFT if self.rng.random() < 0.7 else 0)

    def _their(self, n, at, **more):
        """One of theirs who can take so many hits: past what people can, there's something in them."""
        return self._add("theirs", min(n, 5), n, at, make=kind_of(n), **more)

    def up(self, side):
        return [f for f in self.folk if f.side == side and f.down < 0 and not f.given]

    @property
    def yours_left(self):
        return len(self.raid.men)

    @property
    def theirs_left(self):
        return len(self.up("theirs")) + len(self.theirs)

    # ------------------------------------------------------------------ you
    def eye(self):
        return self.at[0] + self.lean[0], self.y + 1.62 - self.low, self.at[1] + self.lean[1]

    def spied(self, a):
        """What somebody at a sees of you: 2 if you're there to be seen, 1 for a head round a corner, or 0."""
        if self.sees(a, self.at):
            return 2
        return int(math.hypot(*self.lean) > 0.15 and self.sees(a, (self.eye()[0], self.eye()[2])))

    def aim(self):
        c = math.cos(self.pitch)
        return math.sin(self.yaw) * c, math.sin(self.pitch), math.cos(self.yaw) * c

    def _ray(self, a, way, far):
        """(how far a shot goes, the Fighter it meets or None): yours aren't in the way."""
        best = None
        for f in self.folk:
            if f.side != "theirs" or f.down >= 0 or f.given:
                continue
            v = f.at[0] - a[0], f.y + 0.95 - a[1], f.at[1] - a[2]
            t = v[0] * way[0] + v[1] * way[1] + v[2] * way[2]
            if 0 < t < far:
                q = [v[k] - way[k] * t for k in range(3)]
                if math.hypot(q[0], q[2]) < 0.34 and abs(q[1]) < 0.95 and (best is None or t < best[0]):
                    best = t, f
        stop, t = best[0] if best else far, 0.3
        while t < stop:
            x, y, z = a[0] + way[0] * t, a[1] + way[1] * t, a[2] + way[2] * t
            if not self.clear(x, z) or not self.y - 0.05 < y < self.y + 12.0:
                return t, None
            t += 0.3
        return stop, best[1] if best else None

    def shoot(self, dt, held):
        """Your gun, while the trigger's held."""
        self.wait = max(0.0, self.wait - dt)
        if not held or self.wait > 0 or self.over == "lost":
            return False
        f, r = foot(self.u), self.rng
        hurt, rate, far, spread, cells, pellets, _ = GUNS[f["gun"]]
        b = cybernetics.body(self.u)
        self.wait = 1.0 / (rate * b["rate"])
        if self.u.you.pack.get("cell", 0) < cells:
            self.wait = 0.5
            self.events.append(("empty", ))
            return False
        spend(self.u, {"cell": cells})
        self.heard()
        a, met = self.eye(), 0
        for _ in range(pellets):
            way = self.aim()
            if spread:
                way = unit(add(way, [r.gauss(0, spread * b["spread"]) for _ in range(3)]))
            t, who = self._ray(a, way, far)
            self.events.append(("shot", a, add(a, way, t), "you", who.id if who else 0))
            if who is not None:
                met = who.id
                self._wound(who, hurt * (1 + 0.25 * f["gear"].get("gun", 0)) * b["hurt"])
        if met:
            self.events.append(("hit", met))
        return True

    def throw(self, at=None, vel=None):
        """A grenade out of your pack: from a place, that fast (else as far as an arm throws, the way you look).
        Whether you had one."""
        if self.over == "lost" or not spend(self.u, {"grenade": 1}):
            return False
        way = self.aim()
        if at is None:
            at = add(self.eye(), way, 0.4)
        if vel is None:
            vel = add((0.0, 2.5, 0.0), way, 11.0)
        self.live.append([tuple(at), tuple(vel), GRENADE[2]])
        return True

    def _grenades(self, dt):
        """They bounce about, and burst."""
        for q in self.live:
            (x, y, z), (a, b, c), q[2] = q[0], q[1], q[2] - dt
            b -= 9.8 * dt
            if not self.clear(x + a * dt, z):
                a *= -0.4
            if not self.clear(x + a * dt, z + c * dt):
                c *= -0.4
            if y + b * dt < self.y + 0.05:
                a, b, c = a * 0.6, -b * 0.35 if b < -1.0 else 0.0, c * 0.6
                y = self.y + 0.05 - b * dt
            q[0], q[1] = (x + a * dt, y + b * dt, z + c * dt), (a, b, c)
            if any(f.side == "theirs" and f.down < 0 and not f.given and math.dist(f.at, (x, z)) < 0.45 and
                   0 < y - f.y < 1.9 for f in self.folk):
                q[2] = 0.0
        for at, _, left in self.live:
            if left <= 0:
                self.burst(at)
        self.live = [q for q in self.live if q[2] > 0]

    def burst(self, at, hurt=GRENADE[0], wide=GRENADE[1]):
        """Something goes off: whoever's near and in sight of it is hurt, and so are you."""
        self.events.append(("boom", tuple(at), wide))
        for f in self.up("theirs"):
            f.holds = False
            d = math.dist(f.at, (at[0], at[2]))
            if d < wide and self.sees((at[0], at[2]), f.at):
                self._wound(f, hurt * (1.0 - 0.7 * d / wide))
                self.events.append(("hit", f.id))
        d = math.dist(self.at, (at[0], at[2]))
        if d < wide and self.sees((at[0], at[2]), self.at):
            self.hurt(hurt * 0.6 * (1.0 - d / wide), "your own grenade")

    def stab(self, at, way, hard=1.0):
        """A blow with a knife, from a hand at a place: the Fighter it meets, or None. hard: how hard, 1 as a rule."""
        _, f = self._ray(add(at, way, -0.3), way, KNIFE[1] + 0.3)
        if f is not None and self.over != "lost":
            self._wound(f, KNIFE[0] * hard * (1 + 0.25 * foot(self.u)["gear"].get("gun", 0)) *
                        cybernetics.body(self.u)["hurt"])
            self.events.append(("hit", f.id))
        return f

    def heard(self):
        """A shot of yours: whoever of them is near has heard it."""
        for f in self.up("theirs"):
            if math.dist(f.at, self.at) < 22:
                f.holds = False

    def bolt(self, at, way, far, hurt):
        """As Outland.bolt: something that isn't out of your own guns. How far off it hits, within far, or None."""
        d, f = self._ray(at, way, far)
        if f is not None and self.over != "lost":
            self._wound(f, hurt)
            self.events.append(("hit", f.id))
        if f is not None or d < far:
            return min(d, far)
        x, y, z = add(at, way, far)
        return None if self.clear(x, z) and self.y - 0.05 < y < self.y + 12.0 else far

    doomed = False  # (whether it's being asked if this is the end of you: Universe.ask)

    def _killed(self, by):
        self.over = "lost"
        self.events.append(("slain", by))

    def _reprieved(self):
        foot(self.u)["health"] = 100.0

    def hurt(self, n, by=""):
        """You're hit."""
        f = foot(self.u)
        if self.over or self.doomed or n <= 0:
            return
        self.calm = 0.0
        n = cybernetics.soak(self.u, n, self.rng)
        t = min(n, f["shield"])
        f["shield"] -= t
        f["health"] -= n - t
        self.events.append(("hurt", by, n - t))
        if f["health"] <= 0 and cybernetics.spared(self.u):
            self.events.append(("spared", ))
        elif f["health"] <= 0:
            f["health"] = 0.0
            self.u.end(lambda: self._killed(by), self._reprieved, self)

    # ------------------------------------------------------------------ and everybody else
    def _wound(self, f, n):
        """What you do to one of them."""
        f.wound += n
        while f.wound >= LIFE and f.down < 0:
            f.wound -= LIFE
            self._hit(f, True)

    def _hit(self, f, yours=False):
        f.hits -= 1
        if f.entry is not None:
            f.entry[2] -= 1
        if f.hits > 0:
            return
        f.down, f.clip, f.path, f.speed = 0.0, "down", [], 0.0
        self.events.append(("fell", f.id, f.side, f.name, yours))
        if yours and f.make in ("cyborg", "borg"):
            self.events.append(("part", cybernetics.salvage(self.u, f"{self.raid.id}-{self.raid.name}-{f.id}")))
        if f.entry is not None:
            self._gone(f.entry)
        if f.chief:  # there's nobody left to tell them to go on
            self.theirs = []
            for o in self.up("theirs"):
                o.given, o.clip, o.speed, o.path = True, "idle", 0.0, []
            self.events.append(("chief", f.name))

    def _gone(self, e):
        """One of your marines is dead."""
        r = self.raid
        r.men = [o for o in r.men if o is not e]
        self.scene._killed(e[0], e[1])
        if e[1].name == r.lead and r.men:
            r.lead = r.men[0][1].name

    def _elsewhere(self, dt):
        """What goes on on the other decks: somebody falls there every few seconds too."""
        if not (self.rest and self.theirs):
            return
        self.scene._din(self.raid, dt)
        self.elsewhere += dt
        if self.elsewhere >= boarding.ROUND:
            self.elsewhere = 0.0
            a, b = sum(strength(e[1]) for e in self.rest), sum(self.theirs) + boarding.HOME
            if self.rng.random() < a / (a + b):
                self.theirs[0] -= 1
                if self.theirs[0] <= 0:
                    self.theirs.pop(0)
            else:
                e = self.rest[0]
                e[2] -= 1
                if e[2] <= 0:
                    self.rest.pop(0)
                    self._gone(e)

    def step(self, dt):
        """Everybody's turn, a moment of it. (walk() and shoot() are yours.)"""
        if self.over == "lost":
            return
        self.t += dt
        self.calm += dt
        self._grenades(dt)
        self._come(dt)
        g = foot(self.u)
        most, b = cybernetics.shield(self.u), cybernetics.body(self.u)
        g["shield"] = min(most, g["shield"] + dt * 12.0 * b["regen"] * (self.calm > 5.0))
        if low := cybernetics.run(self.u, dt):
            self.events.append(("power", low))
        self.looked = 0
        for f in self.folk:
            if f.down >= 0:
                f.down += dt
                if f.left and math.dist(f.at, self.at) < 1.3:
                    self.u.you.pack["cell"] = self.u.you.pack.get("cell", 0) + f.left
                    self.events.append(("got", "cell", f.left))
                    f.left = 0
                f.grip = None
            elif (f.grip is not None or f.given or self.over) and self._in_hand(
                    f, dt, touching.LOOSE * QUICK.get(f.make, 1.0) if f.side == "theirs" and not f.given else 5.0):
                pass
            elif not self.over and not f.given:
                self._turn(f, dt)
            elif f.speed:
                f.speed, f.clip, f.path = 0.0, "idle", []
        self.folk = [f for f in self.folk if f.down < 60 or f.left]
        if self.over:
            return
        self._elsewhere(dt)
        self.come = max(0.0, self.come - dt) if len(self.up("theirs")) < MEET else COME
        self._fill()
        left, mine = self.theirs_left, self.yours_left + 1
        self.raid.foes = [f.hits for f in self.up("theirs")] + self.theirs
        few = left <= max(1, self.raid.was[1] // 8) and mine >= left * 3
        if left and self.yields and not self.theirs and few and self.t > 20:
            for f in self.up("theirs"):  # there's no more to be won
                f.given, f.clip, f.speed, f.path = True, "idle", 0.0, []
            self.events.append(("yield", left))
            left = 0
        if not left:
            self.over, self.raid.foes = "won", []
            self.events.append(("won", ))

    def _foes(self, f):
        """[(how far, id, where)] of those it's against that it could see."""
        out = [(math.dist(f.at, o.at), o.id, o.at) for o in self.folk
               if o.side != f.side and o.down < 0 and not o.given]
        if f.side == "theirs":
            out.append((math.dist(f.at, self.at), 0, self.at))
        return sorted(out)

    def _turn(self, f, dt):
        r = self.rng
        f.think -= dt
        f.cool -= dt
        if f.think <= 0:
            f.think = r.uniform(0.25, 0.45)
            foes = self._foes(f)
            f.foe = -1
            for d, i, at in foes[:5]:
                if d < SEE and (self.sees(f.at, at) if i else self.spied(f.at)):
                    f.foe, f.goal, f.holds = i, at, False
                    break
            if f.foe < 0:
                self._whither(f, foes)
        if f.meek:
            self._cowers(f, dt)
        elif f.foe >= 0:
            foe = next((o for o in self.folk if o.id == f.foe and o.down < 0 and not o.given), None) if f.foe else self
            if foe is None:
                f.foe, f.think = -1, 0.0
                return
            d = math.dist(f.at, foe.at)
            f.yaw += math.remainder(self._towards(f.at, foe.at) - f.yaw, 2 * math.pi) * min(1.0, dt * 9)
            if d > NEAR and f.cool > 0.7:  # nearer, between shots
                self._go(f, foe.at, 2.6 * (1.5 if f.make else 1.0), dt, turn=False)
            else:
                f.speed, f.clip = 0.0, "aim"
            if f.cool <= 0:
                f.cool = SHOTS * r.uniform(0.7, 1.3) * QUICK.get(f.make, 1.0)
                self._fires(f, foe, d)
        elif f.path:
            to = f.path[0]
            self._go(f, to, 3.6 * (1.4 if f.make else 1.0), dt)
            if f.path and math.dist(f.at, to) < 0.35:
                f.path.pop(0)
        else:
            f.speed, f.clip = 0.0, "idle"

    def _cowers(self, f, dt):
        """Somebody who isn't a soldier: away from it, or down on the floor."""
        if f.foe >= 0 and not f.path and self.looked < 2:
            self.looked += 1
            f.path = self.path(f.at, self._their_spot())
        if f.path:
            self._go(f, f.path[0], 3.8, dt)
            if f.path and math.dist(f.at, f.path[0]) < 0.35:
                f.path.pop(0)
        else:
            f.speed, f.clip = 0.0, "sit"

    def _whither(self, f, foes):
        """Nobody in sight: where it goes."""
        if f.holds or f.path and self.rng.random() < 0.85:
            return
        if f.side == "yours" and (f.id % 2 or not foes):  # half of them stay by you
            to = self.at if math.dist(f.at, self.at) > 5.0 else None
        else:
            to = foes[0][2] if foes else None
        if to is None or self.looked >= 2:
            return
        self.looked += 1
        f.path = self.path(f.at, to)

    def _go(self, f, to, fast, dt, turn=True):
        dx, dz = to[0] - f.at[0], to[1] - f.at[1]
        n = math.hypot(dx, dz)
        if n < 1e-3:
            return
        if turn:
            f.yaw += math.remainder(math.atan2(dx, dz) - f.yaw, 2 * math.pi) * min(1.0, dt * 8)
        k = min(n, fast * dt) / n
        d = [dx * k, dz * k]
        for o in self.folk:  # not on each other's toes
            if o is not f and o.down < 0:
                m = math.dist(o.at, f.at)
                if 1e-3 < m < 0.7:
                    d[0] += (f.at[0] - o.at[0]) / m * dt * 1.2
                    d[1] += (f.at[1] - o.at[1]) / m * dt * 1.2
        was = f.at
        f.at = self.inn.move(f.at, d, 0.25)
        f.speed = math.dist(was, f.at) / max(dt, 1e-6)
        f.clip = "run" if fast > 3 else "walk"
        f.y = self.inn.floor(*f.at) or f.y
        if f.speed < 0.3 and self.rng.random() < dt * 2:  # (stuck)
            f.path, f.think = [], 0.0

    def _fires(self, f, foe, d):
        r, you = self.rng, foe is self
        k = (boarding.HIT[0] + boarding.HIT[1] * (f.level - 1)) * max(0.25, min(1.0, 1.15 - d / 38.0))
        if you:
            k *= (0.36 if self.speed > 3.5 else 0.52) * (1.0 - 0.45 * min(1.0, self.low / 0.6))
            head = self.spied(f.at) == 1
            k *= 0.5 if head else 1.0
        else:
            k *= 0.30
        hit = r.random() < k
        a = f.at[0] + math.sin(f.yaw) * 0.6, f.y + 1.35, f.at[1] + math.cos(f.yaw) * 0.6
        b = foe.at[0], foe.y + 1.15, foe.at[1]
        if you:
            b = add(self.eye(), (0.0, -0.05, 0.0)) if head else (b[0], b[1] - 0.8 * min(1.0, self.low), b[2])
            stop = self.cover(a, b) if self.cover is not None else None
            if stop is not None and self._looses(a, tuple(stop), False, 0.0, "", f.id, f.side, True):
                return
            if stop is not None:  # (into what you're behind)
                self.events.append(("shot", a, tuple(stop), f.side, 0))
                return
        if not hit:
            b = b[0] + r.choice((-1, 1)) * r.uniform(0.4, 0.9), b[1] + r.uniform(-0.3, 0.6), b[2] + r.uniform(-0.5, 0.5)
        if you and self._looses(a, b, hit, BLOW[0] + BLOW[1] * f.level, self.raid.name, f.id, f.side):
            return
        self.events.append(("shot", a, b, f.side, 0))
        if hit and you:
            self.hurt(BLOW[0] + BLOW[1] * f.level, self.raid.name)
        elif hit:
            self._hit(foe)

    def _middles(self):
        x, y, z = self.eye()
        return (self.at[0] + 0.7 * self.lean[0], self.y + 1.15 - 0.8 * min(1.0, self.low),
                self.at[1] + 0.7 * self.lean[1]), (x, y - 0.05, z)

    def _stands(self, by):
        f = next((f for f in self.folk if f.id == by and f.down < 0 and not f.given), None)
        return (f.at[0], f.y + 1.1, f.at[1]) if f is not None else None

    def _paid(self, by):
        self._wound(next(f for f in self.folk if f.id == by), LIFE)
        self.events.append(("hit", by))

    def take(self):
        out, self.events = self.events, []
        return out

    def near(self, reach=2.7):
        """The way back to the pod or the ship you came in ("pod"), her helm ("helm", once she's yours), or None."""
        if math.dist(self.at, self.door) < 2.2:
            return "pod"
        if self.over == "won":
            s = next((s for s in self.spots if s.what == "helm"), None)
            if s is not None and math.dist(self.at, s.at) < 2.6:
                return "helm"
        return None


class Stormers:
    """For Scene."""

    def _start_storm(self):
        self.storm, self.clamped, self.ours, self.prize = None, None, 0, 0
        self.stormed = ""  # the station you're boarding from its own hangar

    @property
    def podded(self):
        """Whether you're in a boarding pod."""
        return self.ship.kind == POD

    @property
    def within(self):
        """Whether you're out of the pod, and aboard somebody else's ship or station."""
        return self.storm is not None

    def go_along(self, m=None):
        """You go over with the marines: at the controls of a pod. Gives the Raid, or None (see boardable)."""
        m = m or self.movers.get(self.target)
        old, s = self.u.ship, self.ship
        if self.docked or self.podded or s.stride > 2000 or self.boardable(m) != "":
            return None
        r = self.board(m)
        r.you = True
        own = [e for e in r.men if e[0] is old] or r.men
        r.mine = [e[1] for e in own[:WITH]]
        r.pods = r.pods[:math.ceil((len(r.men) - len(r.mine)) / boarding.SEATS)]
        return self._in_a_pod(r, m)

    def may_join(self):
        """Whether you could go after your marines, who are at it without you."""
        r = self.raid
        return r is not None and not r.you and not r.joining and r.state in ("breach", "fight") and not (
            self.docked or self.podded or self.suited or self.ship.stride > 2000) and r.id in self.movers and \
            size(self.movers[r.id].last) < boarding.REACH * 3 + self.movers[r.id].long

    def join_raid(self):
        """You go over to them, in a pod: the fight goes on till you're there. Gives the Raid, or None (may_join)."""
        if not self.may_join():
            return None
        self.raid.joining = True
        return self._in_a_pod(self.raid, self.movers[self.raid.id])

    def _arrives(self, r, m):
        """You're nearly with them: whether you're in."""
        if not self.podded:
            r.joining = False
        elif self.clamped is None:
            if self._holds_on(m):
                self._get_hold(m)
        elif r.state == "fight":
            r.you, r.joining, r.mine = True, False, []
            self.say(r.lead, "Good to see you, Captain. Mind your head.")
            self.events.append(("storm", m.id))
            return True
        return False

    def _in_a_pod(self, r, m):
        """Out of your ship, and off to a mover."""
        u, old, s = self.u, self.u.ship, self.ship
        was = s.at, s.q, s.vel
        new = u._craft(POD, old.style, "Boarding pod", lent=True, paint=old.paint)
        self.ours, self.prize = old.id, 0
        way = ds.qturn(s.q, (0.0, -1.0, 0.0))
        self._change(old, new, self.space.move(s.at, mul(way, s.spec["long"] * 0.2 + 14.0)), add(s.vel, way, 15.0),
                     ds.facing(unit(self.space.look(s.at, m.ship.at)), ds.qturn(s.q, (0.0, 1.0, 0.0))))
        old.order, old.task, old.system = "follow", "hold", u.you.system  # (she's to be there when you come back)
        self._join(old, *was)
        self._form_up()
        self.target = m.id
        return r

    def craft_waits(self):
        """Whether the ship you came in is still about."""
        return any(m.craft == self.ours for m in self.movers.values()) if self.ours else False

    def _holds_on(self, m):
        """Whether your pod's at her hull."""
        if m.fort:
            return self._in_fort(m, ZERO) or size(m.last) < m.long * 0.16
        return self._in_hull(m, ZERO, 9.0)

    def _meets(self, o):
        """Whether your pod's meant to touch this (a Mover or a Place), and slowly enough."""
        r, h = self.raid, self.hugs if self.suited else None
        if h is not None and (o is h or getattr(o, "fort", "") and o.fort == getattr(h, "id", "")):
            return True  # (the game sees to that)
        if h is not None and any(o is q for q in self.beside):
            return True
        m = self.movers.get(r.id) if self.podded and r is not None and (r.you or r.joining) else None
        if m is None or o is not m and m.fort != o.id:
            return False
        return size(sub(self.ship.vel, m.ship.vel)) <= GENTLE

    def _get_hold(self, m):
        """You're there: gently, or not."""
        s = self.ship
        fast = size(sub(s.vel, m.ship.vel))
        if fast > GENTLE:
            return False
        if m.shield > m.spec["shield"] * 0.05:  # (once you've hold of her they can do what they like with them)
            self.recall_marines("Her shields are back up. We can't get hold. Coming home.")
            return False
        self.clamped = m.id, ds.qback(m.ship.q, mul(m.last, -1.0))
        self.auto = None
        self.events.append(("clamped", m.id))
        return True

    def _cling(self):
        """Your pod goes where she goes."""
        s, (i, off) = self.ship, self.clamped
        m = self.movers.get(i)
        if m is not None:
            at, q, vel = m.ship.at, m.ship.q, m.ship.vel
        else:
            p = self.u.places.get(i)
            if p is None:
                self.clamped = None
                return
            at, q, vel = p.at, self.turned(p), ZERO
        s.at, s.vel, s.stride = self.space.move(at, ds.qturn(q, off)), vel, 0.0
        s.sense()

    def go_in(self, inn, faction="league"):
        """The door's open: you're in the rooms of an Interior, with your marines. Gives the Melee."""
        r = self.raid
        if r is None or not r.you or r.state != "fight":
            return None
        self.storm = Melee(self, r, inn, faction)
        return self.storm

    # ------------------------------------------------------------------ from inside
    def may_storm(self):
        """Why you can't board the station you're docked at from inside, "" if you can, or None if it isn't a question:
        that takes the Marauder, and somebody else's station."""
        u = self.u
        p = u.places.get(self.docked)
        if p is None or not p.dock or p.owner == "you" or ds.base(u.ship.kind) != "marauder" or self.within or \
                not u.allows("boarding"):
            return None
        if not any(h.job == "marine" for h in u.ship.crew):
            return "You've no marines aboard"
        return ""

    def storm_within(self, inn, at=None, shut=None):
        """Down the ramp with your marines, into the station you're docked at. Gives the Melee, or None (may_storm)."""
        if self.may_storm() != "":
            return None
        u, r = self.u, self.rng
        c, p = u.ship, u.places[self.docked]
        men = [[c, h, strength(h)] for h in sorted((h for h in c.crew if h.job == "marine"),
                                                   key=lambda h: -strength(h))]
        n = max(6, round(boarding.GARRISON[p.kind] * r.uniform(0.45, 0.8)))
        foes = chromed(u, r.choices((1, 2, 3, 4, 5), boarding.TOUGH.get(p.owner, boarding.USUAL), k=n), r)
        self.raid = boarding.Raid(-1, p.name, men, foes, men[0][1].name, "fight", was=(len(men), n + 1), you=True,
                                  mine=[e[1] for e in men[:WITH]])
        self.stormed, owner = p.id, p.owner
        u.liked(owner, INSIDE)
        if owner in u.you.likes:
            u.you.likes[owner] = min(u.you.likes[owner], FOE - 0.05)
        for m in self.movers.values():
            if m.side == owner:
                m.angry = True
        self.say(self.raid.lead, f"Ramp's down. {len(men)} of us. Find whoever's in charge, and it's over.")
        self.events.append(("raid", "inside", p.id))
        self.storm = Melee(self, self.raid, inn, owner, at=at, shut=shut,
                           chief=Names(r.randrange(1 << 30), "grand").word())
        return self.storm

    def _from_inside(self):
        """While that goes on (step's, docked)."""
        f, r = self.storm, self.raid
        if f is None or r is None or not f.over:
            return
        self.raid = None
        if f.over == "lost":
            self._fallen(r.name)
            return
        p = self.u.places[self.stormed]
        self.u.learn(self.u.ship, "marine", 25.0 + 160.0 * r.was[1] / max(4, r.was[0]))
        self.say(r.lead if r.men else "Radio",
                 f"The station's ours, Captain. {len(r.men)} of {r.was[0]} of us left standing." if r.men else
                 "The station's yours, Captain. There's nobody else left to say so.")
        self.u.seize(p, told=True)
        self.events.append(("seized", p.name, p.id))

    def _fallen(self, by):
        """You've died in there. With friends about it isn't all over: somebody has fetched you out."""
        if self.u.shared is None:
            self.events.append(("slain", by))
            return
        self.storm, self.raid, self.stormed, self.clamped = None, None, "", None
        f = foot(self.u)
        f["health"] = max(f["health"], 40.0)
        self._perish(by)

    def _out_of_there(self):
        """Back up the ramp: still docked if the station's yours, and away at once if it isn't."""
        won, r = self.storm is not None and self.storm.over == "won", self.raid
        self.storm, self.raid, self.stormed = None, None, ""
        if r is not None:
            self.say(r.lead, "Falling back. Everybody aboard. Go, go!")
        if not won:
            self.leave()
        return self.u.ship

    def _storming(self, r, m):
        """boarding.Raids._raids, when it's you in there. (Till somebody calls go_in, everybody waits.)"""
        f = self.storm
        if f is None or not f.over:
            return
        if f.over == "lost":
            self.raid = None
            self._fallen(m.name)
            return
        off = self.clamped[1] if self.clamped else ZERO
        fort, name = m.fort, m.name
        self._taken(r, m)
        if fort:
            self.clamped = fort, off
            return
        c = self.u.you.ships[-1]
        c.task, self.prize = "hold", c.id
        n = next((n for n in self.movers.values() if n.craft == c.id), None)
        self.clamped = (n.id, off) if n is not None else None
        self.events.append(("ours", name))

    def go_home(self):
        """Back to your own ship: the marines too, if they're still at it. Gives the Craft you're in then (your pod, if
        there's no ship to go back to), or None if you aren't out."""
        if self.stormed:
            return self._out_of_there()
        if not self.podded:
            return None
        won = self.storm is not None and self.storm.over == "won"
        if self.raid is not None and (self.raid.you or self.raid.joining and not self.craft_waits()):
            self.recall_marines("Falling back. Everybody out." if self.storm is not None else "Standing down, then.")
        self.storm = None
        return self._into(self.ours) or won and self._into(self.prize) or self._adrift_in_pod()

    def take_helm(self):
        """You stay in the ship you've taken: she's the one you fly. Gives her Craft, or None."""
        if self.storm is None or self.storm.over != "won" or not self.prize:
            return None
        self.storm = None
        return self._into(self.prize)

    def _adrift_in_pod(self):
        self.clamped = None
        return self.u.ship

    def _into(self, i):
        """Out of the pod, into a ship of yours that's about."""
        u, pod = self.u, self.u.ship
        c = u.craft(i) if i else None
        m = next((m for m in self.movers.values() if m.craft == i), None) if c is not None else None
        if m is None:
            return None
        self.in_bays(m.id)
        self.movers.pop(m.id)
        self.clamped = None
        c.order, c.task = "stay", ""
        self._change(pod, c, m.ship.at, m.ship.vel, m.ship.q)
        self.shield = max(0.0, min(1.0, m.shield / m.spec["shield"])) if m.spec["shield"] else 1.0
        u.you.ships = [o for o in u.you.ships if o.kind != POD]
        self._form_up()
        self.events.append(("switched", c.name))
        return c

    def _pod_lost(self):
        """The pod's gone, and those in the back with it."""
        r, self.clamped = self.raid, None
        if r is not None:
            r.joining = False
        if r is None or not r.you:
            return
        for e in [e for e in r.men if e[1] in r.mine]:
            self._killed(e[0], e[1])
        r.men = [e for e in r.men if e[1] not in r.mine]
        r.you, r.mine = False, []
        if not r.men or not r.pods:
            self.recall_marines()
        elif r.lead not in [e[1].name for e in r.men]:
            r.lead = r.men[0][1].name


__all__ = ["ABREAST", "GENTLE", "MEET", "POD", "WITH", "Fighter", "Melee", "Stormers"]
