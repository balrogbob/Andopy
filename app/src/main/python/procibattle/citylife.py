"""Who and what is about in a cyber city (procibattle.cybercity) while you're in it on foot or at the wheel: people on
the pavements, cars on the roads and in the air over them, gangs, and the police. A part of every outland.Outland.

    land.city                                    # a Here: .p its Place, .c its City, .xz(way), .out(x, y, z)
    land.autos                                   # [Auto]: cars on the roads near you: .kind .paint .x .y .z .yaw .law
    land.parked()                                # [(key, kind, paint, x, z, yaw)] standing about near you
    land.air_cars()                              # [(kind, paint, x, y, z, yaw, which)] over the streets, by the clock
    land.heat                                    # how badly the police want you, 0 to 5
    land.near(), land.use(thing)                 # kinds "auto" (somebody's car: you take it), "door", "folk"
    land.call_car(car)                           # one of yours is brought round to you
    for e in land.take(): ...                    # ("heat", level), ("arrested", fine), ("crash", place, how hard),
                                                 # ("honk", place), ("city", place), ("sirens", place)

All of it is about WHERE YOU ARE: nothing further off than a street or two is there, and it's made up as you go; what
has a key (a gang's corner, a parked car) stays as you leave it for a while. What the city thinks of you is saved:
land.city_state() has {"rep": what each gang thinks of you, "heat", "goal", ...}. Standard library only.
"""
import math
import random
from dataclasses import dataclass

from . import citycars, cybercity, deepspace as ds
from .names import Names

add, sub, mul, dot, cross, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.cross, ds.unit, ds.size
LIFT = 0.30  # its streets lie so far over the bare ground
CROWD, TRAFFIC = 34, 18  # how many people and cars there are round you, at the busiest
RING = cybercity.CELL / 2 - cybercity.ROAD - cybercity.WALK / 2  # where one walks, from a block's middle
BACK = 3600.0  # seconds till a corner that's been cleared has somebody on it again
GONE = 5400.0  # and till another car stands where one was taken
PEOPLES = ("human", "human", "human", "patched", "aumbrel", "cut", "grown")


@dataclass
class Auto:
    """A car on the road, with somebody else at the wheel."""
    id: int
    kind: str
    paint: int
    a: tuple  # the crossing it's come from
    b: tuple  # and the one it's going to
    t: float = 0.0  # metres along that
    x: float = 0.0
    z: float = 0.0
    y: float = 0.0
    yaw: float = 0.0  # radians: 0 looking along +z
    speed: float = 0.0
    law: bool = False
    turn: tuple = ()  # rounding a corner: (from, by way of, to, the crossing after)
    halt: float = 0.0  # seconds it stands yet
    crew: int = 0  # how many officers are in it


class Here:
    """The city you're in, and where things are in it: x east, y up from the street, z south, in metres."""

    def __init__(self, p, R):
        self.p, self.c = p, cybercity.plan(p.seed, p.has["city"]["km2"])
        self.d, self.R = tuple(p.way), R
        self.e = unit((self.d[2], 0.0, -self.d[0]), (1.0, 0.0, 0.0))
        self.s = mul(cross(self.d, self.e), -1.0)
        self.high = p.has.get("high", 0.0) + LIFT

    def xz(self, d):
        k = self.R / max(1e-6, dot(d, self.d))
        return dot(d, self.e) * k, dot(d, self.s) * k

    def way(self, x, z):
        return unit(add(add(self.d, self.e, x / self.R), self.s, z / self.R))

    def out(self, x, y, z):
        return mul(self.way(x, z), self.R + self.high + y)

    def inn(self, p):
        n = size(p)
        x, z = self.xz(mul(p, 1.0 / n))
        return x, n - self.R - self.high, z

    def turn(self, yaw):
        """The way a yaw (radians) looks."""
        return add(mul(self.e, math.sin(yaw)), self.s, math.cos(yaw))

    def yaw(self, v):
        return math.atan2(dot(v, self.e), dot(v, self.s))


def reach(p):
    """How far from its middle a town goes, roughly."""
    if cybercity.is_one(p):
        return cybercity.plan(p.seed, p.has["city"]["km2"]).reach
    return 40.0 + 45.0 * p.size


class Layout:
    """A city's, in the place of a hifi.habitat.Town: .places has its doors first (as City.doors), then its pads."""
    done = True

    def __init__(self, c, style):
        from .hifi.habitat import Place
        self.style, self.size, self.radius = style, 4, c.reach
        self.places = [Place(cybercity.SHOPS[d.what][0], d.seed, d.at, d.yaw, 4.0) for d in c.doors] + [
            Place("pad", 0, (x, z), 0.0, r) for x, z, r in c.pads()]


class Townsfolk:
    """What an Outland has of it."""
    city = None

    def _city_start(self):
        self.city, self.autos, self._stood, self._told = None, [], {}, 0.0
        self.arrest, self._police_t, self._quiet, self._ringing = 0.0, 0.0, 0.0, 0.0
        self.legs, self.t_hit = {}, {}

    def _find_city(self, d=None):
        """The one you're in, or all but."""
        d = d or self.up
        p = next((p for p in self.towns if cybercity.is_one(p) and math.dist(p.way, d) * self.R < reach(p) + 420.0),
                 None)
        if p is None or p.has.get("high") is None:
            if self.city is not None:
                self._city_empty()
                self.city = None
        elif self.city is None or self.city.p is not p:
            self._city_empty()
            self.city = Here(p, self.R)

    def _city_empty(self):
        self.autos, self._stood, self.legs = [], {}, {}
        for m in [m for m in self.mobs.values() if m.look.get("town") and m.look.get("street")]:
            del self.mobs[m.id]

    def city_state(self, p=None):
        """What's kept of you and a city."""
        p = p or self.city.p
        s = self.f.setdefault("cities", {}).setdefault(p.id, {})
        for k, v in dict(rep=[-0.05, -0.05, -0.05], heat=0.0, goal=None, ties={}, perks=[], done=0).items():
            s.setdefault(k, v)
        return s

    @property
    def heat(self):
        return self.city_state()["heat"] if self.city is not None else 0.0

    def perk(self, what):
        return self.city is not None and what in self.city_state()["perks"]

    # ------------------------------------------------------------------ what one stands on, and what's in the way
    def _street(self, d):
        """How far over the bare ground the street is there (0 outside), kerbs, pads and all."""
        w = self.city
        if math.dist(d, w.d) * self.R > w.c.reach + 20.0:
            return 0.0
        x, z = w.xz(d)
        return LIFT + w.c.floor(x, 0.0, z) if w.c.paved(x, z) else 0.0

    def _city_floor(self, p):
        """From the planet's middle, how high what's underfoot is, if it's a roof or a ledge; or None."""
        w = self.city
        x, y, z = w.inn(p)
        if y < 0.4 or not w.c.paved(x, z):
            return None
        h = w.c.floor(x, y, z)
        return self.R + w.high + h if h > 0.7 else None

    def _city_clear(self, p, step, r, tall=1.8):
        """A step, kept out of walls and off the bonnets of cars."""
        w = self.city
        x, y, z = w.inn(p)
        dx, dz = dot(step, w.e), dot(step, w.s)
        if dx or dz:
            n = max(1, int(math.hypot(dx, dz) / 1.5))
            nx, nz = x, z
            for _ in range(n):
                a, b = w.c.slide((nx, y, nz), (dx / n, dz / n), r, tall)
                nx, nz = nx + a, nz + b
            for q in self.autos:
                if y > 2.2 or abs(q.x - nx) > 6 or abs(q.z - nz) > 6:
                    continue
                nx, nz = _round_car(nx, nz, q.x, q.z, q.yaw, r)
            for _, _, _, qx, qz, yaw in self.parked(12.0):
                if y < 1.6 and abs(qx - nx) < 6 and abs(qz - nz) < 6:
                    nx, nz = _round_car(nx, nz, qx, qz, yaw, r)
            step = add(add(step, w.e, nx - x - dx), w.s, nz - z - dz)
        return step

    def _city_hit(self, a, way, far):
        """How far a shot gets before a wall."""
        w = self.city
        p, q = w.inn(a), w.inn(add(a, way, far))
        k = w.c.hit(p, q)
        return far if k is None else k * far

    # ------------------------------------------------------------------ who's about
    def _city_about(self):
        """Twice a second or so: those who've been left behind go, and others come."""
        w = self.city
        if w is None or self.cave is not None:
            return
        c, r, st = w.c, self.rng, self.city_state()
        x, y, z = w.inn(self.p)
        for m in [m for m in self.mobs.values() if m.look.get("street")]:
            far = math.dist(m.p, self.p)
            if far > (170 if m.kind == "ganger" else 135) or m.mode == "down" and m.down > 25:
                del self.mobs[m.id]
        self.autos = [q for q in self.autos if math.hypot(q.x - x, q.z - z) < 300]
        if math.hypot(x, z) > c.reach + 60 or y > 260:
            return
        if self.speed < 60:
            if self._told != w.p.id:
                self._told = w.p.id
                self.events.append(("city", w.p))
        cells = c.near(x, z, 100.0)
        if cells and y < 90:
            self._crowd(w, cells, r)
            for q in cells:
                if q.gang >= 0 and math.dist(q.at, (x, z)) < 125:
                    self._corner(w, q, st)
        self._roads(w, x, z, r)
        self._police(w, x, z, st, r)
        self._stray_cars()

    def _looks(self, w, i):
        """One of the dozen kinds of people there are in a city's streets."""
        r = random.Random(f"look-{w.p.seed}-{i}")
        from .universe import FACTIONS
        own = FACTIONS[w.p.owner]["people"] if w.p.owner in FACTIONS else "human"
        return dict(people=own if i < 6 else r.choice(PEOPLES),
                    role=("civilian", "trader", "civilian", "engineer", "civilian", "pilot")[i % 6],
                    style=w.p.looks), 1 + i % 8

    def _crowd(self, w, cells, r):
        here = [m for m in self.mobs.values() if m.kind == "folk" and m.look.get("street")]
        busy = {"market": 1.5, "plaza": 1.3, "towers": 1.1, "flats": 1.0, "mega": 1.2, "park": 0.8, "works": 0.45,
                "den": 0.3}
        want = CROWD * min(1.0, sum(busy.get(q.kind, 0.7) for q in cells) / len(cells)) * (0.75 if self.sun() < 0
                                                                                           else 1)
        if self.weather()[1] > 0.3:
            want *= 0.5
        if self.heat >= 2:
            want *= 0.6
        fresh = not here
        x, _, z = w.inn(self.p)
        names = Names(r.randrange(1 << 30), "clipped")
        for _ in range(int(want) if fresh else 2):
            if len(here) >= want:
                break
            q, k, t = r.choice(cells), r.randrange(4), r.uniform(-RING, RING)
            a, b = ((t, RING), (RING, t), (t, -RING), (-RING, t))[k]
            a, b = q.at[0] + a, q.at[1] + b
            far = math.hypot(a - x, b - z)
            if far > 110 or far < (7 if fresh else 42):
                continue
            look, seed = self._looks(w, r.randrange(12))
            m = self._mob("folk", w.out(a, cybercity.KERB, b), seed, 80.0, site=w.p.id, name=names.word(),
                          look=dict(look, town=w.p.id, street=True, block=q.key, on=r.choice((1, -1)), k=k))
            here.append(m)
            if r.random() < 0.14 and w.c.block_of(q).nooks:  # (some are only standing about)
                nx, nz = w.c.spot(q, r.choice(w.c.block_of(q).nooks))
                m.p, m.look["stays"] = w.out(nx + r.uniform(-1.5, 1.5), cybercity.KERB, nz + r.uniform(-1.5, 1.5)), True

    def _be_citizen(self, m, dt, d):
        """Round the block, over the road, and on."""
        k, w, r = m.look, self.city, self.rng
        if w is None:
            m.speed, m.clip = 0.0, "idle"
            return
        if m.mode == "flee" or d < 3.0 and self.speed < 2.5 and self.mech is None:
            return self._stroll(m, dt, d)
        if k.get("stays"):
            m.speed, m.clip = 0.0, "talk" if m.id % 2 else "idle"
            return
        if m.t <= 0 and r.random() < 0.02:
            m.t, k["rest"] = r.uniform(12, 30), r.uniform(3, 9)
        if k.get("rest", 0) > 0:
            k["rest"] -= dt
            m.speed, m.clip = 0.0, "idle"
            return
        c = w.c.cells.get(tuple(k["block"]))
        if c is None:
            del self.mobs[m.id]
            return
        i = k.get("corner", 0 if k["on"] > 0 else 3)
        cx, cz = ((RING, RING), (RING, -RING), (-RING, -RING), (-RING, RING))[i]
        if not m.goal:
            m.goal = w.out(c.at[0] + cx, 0.1, c.at[1] + cz)
        m.clip = "walk"
        if self._walk(m, m.goal, 1.3 + 0.05 * (m.id % 7), dt) < 0.9:
            m.goal = ()
            step = r.choice(((1 if cx > 0 else -1, 0), (0, 1 if cz > 0 else -1)))
            other = w.c.cells.get((c.i + step[0], c.j + step[1]))
            if other is not None and r.random() < 0.45:  # over the road
                k["block"] = other.key
                k["corner"] = {(1, 1): 0, (1, -1): 1, (-1, -1): 2, (-1, 1): 3}[
                    (-1 if step[0] and cx > 0 else 1 if step[0] else (1 if cx > 0 else -1)),
                    (-1 if step[1] and cz > 0 else 1 if step[1] else (1 if cz > 0 else -1))]
            else:
                k["corner"] = (i + k["on"]) % 4

    # ------------------------------------------------------------------ the gangs
    def corner_key(self, c):
        return f"{self.city.p.id}/g{c.i}.{c.j}"

    def _corner(self, w, c, st):
        """A gang's, or not, tonight."""
        key, u = self.corner_key(c), self.u
        if key in self._stood:
            return
        r = random.Random(f"{key}-{int(u.time // 2400)}")
        nooks = w.c.block_of(c).nooks
        den = c in w.c.dens
        gone = u.time - self.f["taken"].get(key, -1e9) < BACK
        self._stood[key] = u.time
        if gone or not nooks or not den and r.random() > (0.55 if c.kind == "den" else 0.3):
            return
        with self._of(key, lambda: key in self._stood):
            n = r.randrange(5, 8) if den else r.randrange(2, 5)
            self.gangers(c.gang, w.c.spot(c, r.choice(nooks)), n, key, r)

    def gangers(self, gang, at, n, key, r=None, fight=False):
        """So many of a gang's, about a place. Gives their mobs."""
        w, r, out = self.city, r or self.rng, []
        for _ in range(n):
            for _ in range(8):
                a, far = r.uniform(0, 6.283), r.uniform(1.0, 4.5)
                x, z = at[0] + math.sin(a) * far, at[1] + math.cos(a) * far
                if w.c.free(x, z, 0.6):
                    break
            m = self._mob("ganger", w.out(x, cybercity.KERB, z), r.randrange(1, 7), 75.0, site=key,
                          name=w.c.gangs[gang],
                          look=dict(people=r.choice(("patched", "patched", "human")), role="guard", style="patched",
                                    town=w.p.id, street=True, gang=gang))
            self._chrome(m)
            if fight:
                m.mode = "fight"
            out.append(m)
        return out

    def _be_ganger(self, m, dt, d):
        if m.mode != "fight":
            g, st = m.look["gang"], self.city_state() if self.city else None
            if st is None:
                return
            c = self.city.c.cell_at(*self.city.xz(unit(m.p)))
            home = c is not None and c.kind == "den"
            rep = 1.0 if f"truce {g}" in st["perks"] else st["rep"][g]
            if not self.dead and (rep < -0.3 and d < 34 or home and rep < 0.1 and d < 17 or m.health < m.most):
                for o in self.mobs.values():
                    if o.site == m.site and o.mode not in ("down", "fight"):
                        o.mode, o.t = "fight", 0.0
                self.events.append(("alarm", m.id))
            else:
                m.speed, m.clip = 0.0, "talk" if m.id % 3 == 0 else "idle"
                if d < 7:
                    self._face_you(m, dt)
                return
        self._be_foe(m, dt, d)

    def _city_fell(self, m):
        """For _falls: one of them's down, and it was you."""
        u, w = self.u, self.city
        if m.kind == "police":
            self.crime(1.6, m.p, True)
            return
        if m.kind != "ganger" or w is None:
            return
        g, st = m.look["gang"], self.city_state()
        for i in range(3):
            st["rep"][i] = max(-1.0, min(1.0, st["rep"][i] + (-0.05 if i == g else 0.015)))
        money = self.rng.randrange(3, 14) * 10
        u.you.money += money
        self.events.append(("money", money))
        u.note("ganger", w.p.id)
        if not any(o.site == m.site and o.mode != "down" for o in self.mobs.values()):
            self.f["taken"][m.site] = u.time
            u.note("corner", m.site)
            self.events.append(("corner", w.c.gangs[g]))
            if u.you.likes.get(w.p.owner) is not None:
                u.liked(w.p.owner, 0.01)

    # ------------------------------------------------------------------ the police
    def crime(self, n, at=None, sure=False):
        """You've done something: if there's anyone to see it, the police hear of it."""
        if self.city is None:
            return
        at = at or self.p
        if not sure and not any(m.kind in ("folk", "police") and m.mode != "down" and math.dist(m.p, at) < 55
                                for m in self.mobs.values()):
            return
        st = self.city_state()
        old = st["heat"]
        st["heat"] = min(5.0, old + n)
        self._quiet = 0.0
        if int(old) != int(st["heat"]) or not old:
            self.events.append(("heat", st["heat"]))

    def _police(self, w, x, z, st, r):
        """They walk their beat; and come, if you're wanted."""
        about = [m for m in self.mobs.values() if m.kind == "police" and m.mode != "down"]
        if st["heat"] <= 0:
            if len(about) < 2 and r.random() < 0.03 and self.mech is None:
                cells = [c for c in w.c.near(x, z, 90) if c.gang < 0]
                if cells:
                    c, k = r.choice(cells), r.randrange(4)
                    a = ((RING, RING), (RING, -RING), (-RING, -RING), (-RING, RING))[k]
                    q = c.at[0] + a[0], c.at[1] + a[1]
                    if math.dist(q, (x, z)) > 45:
                        for i in (0, 1):
                            self._officer(w, q[0] + i * 1.1, q[1], block=c.key, corner=k, on=1)
            return
        self._police_t -= 0.5
        want = min(9, 1 + 2 * int(st["heat"]))
        if self._police_t <= 0 and len(about) + 2 * sum(q.crew > 0 for q in self.autos) < want:
            self._police_t = max(5.0, 15.0 - 2.0 * st["heat"])
            q = self._auto_at(w, x, z, r, 110, 260, "patrol")
            if q is not None:
                q.crew = 2
                self.events.append(("sirens", w.out(q.x, 1.0, q.z)))

    def _officer(self, w, x, z, **more):
        from .universe import FACTIONS
        own = FACTIONS[w.p.owner]["people"] if w.p.owner in FACTIONS else "human"
        return self._mob("police", w.out(x, cybercity.KERB, z), 1 + self.next % 3, 110.0, site=w.p.id + "/police",
                         name="Officer", look=dict(people=own, role="guard", style=w.p.looks, town=w.p.id, street=True,
                                                   **more))

    def _be_police(self, m, dt, d):
        r, heat = self.rng, self.heat
        foe = min((o for o in self.mobs.values() if o.kind in ("ganger", "raider") and o.mode == "fight"),
                  key=lambda o: math.dist(o.p, m.p), default=None)
        if foe is not None and heat <= 0 and math.dist(foe.p, m.p) < 60:
            m.speed, m.clip = 0.0, "aim"
            m.way = unit(sub(foe.p, m.p), m.way)
            if m.wait <= 0:
                m.wait = r.uniform(0.5, 1.1)
                a, b = add(m.p, unit(m.p), 1.4), add(foe.p, unit(foe.p), 1.1)
                if not self.hidden(a, b):
                    self.events.append(("shot", a, b, "police", foe.id))
                    self.strike(foe, 14.0, by=m)
            return
        if heat <= 0 or self.dead:
            m.mode = "idle"
            m.look.pop("hold", None)
            if m.look.get("block"):
                self._be_citizen(m, dt, d)
            else:
                m.speed, m.clip = 0.0, "idle"
            return
        if heat < 2.0 and self.mech is None and m.health >= m.most:  # they'd sooner talk
            if d > 2.4:
                m.clip = "run"
                self._walk(m, self.p, 5.4, dt)
                m.look["hold"] = 0.0
            else:
                m.speed, m.clip = 0.0, "aim"
                self._face_you(m, dt)
                m.look["hold"] = m.look.get("hold", 0.0) + dt
                if m.look["hold"] > 1.1:
                    self.arrested()
            return
        if m.mode != "fight":
            m.mode, m.t = "fight", 0.0
        self._be_foe(m, dt, d)

    def fine(self):
        """What it would cost to be left alone."""
        return int(self.heat * 350 * (0.5 if self.perk("lawyer") else 1.0) / 10 + 0.99) * 10

    def pay_fine(self):
        n = self.fine()
        if n > self.u.you.money:
            return False
        self.u.you.money -= n
        self.city_state()["heat"] = 0.0
        self._quit_chase()
        return True

    def _quit_chase(self):
        for m in self.mobs.values():
            if m.kind == "police":
                m.mode, m.goal = "idle", ()
                m.look.pop("hold", None)
        for q in self.autos:
            q.crew = 0
            if q.law:
                q.halt = min(q.halt, 6.0)

    def arrested(self):
        """They have you: a fine, and you're let out by the station's door. A car that wasn't yours is gone."""
        u, st = self.u, self.city_state()
        n = min(int(u.you.money), self.fine() + 200)
        u.you.money -= n
        st["heat"] = 0.0
        self._quit_chase()
        for q in [q for q in u.cars if q["stolen"] and q["at"][:2] == [self.system, self.body]]:
            u.mechs.remove(q)
        self.events.append(("arrested", n))
        u.note("arrested", self.city.p.id)
        self.go_to(self._by_door("police"))

    def _by_door(self, what, d=None):
        """The way of a place outside the nearest door of a kind."""
        w = self.city
        x, z = w.xz(d or self.up)
        q = min((q for q in w.c.doors if q.what == what), key=lambda q: math.dist(q.at, (x, z)))
        a = math.radians(q.yaw)
        return w.way(q.at[0] + math.sin(a) * 3.0, q.at[1] + math.cos(a) * 3.0)

    # ------------------------------------------------------------------ the roads
    def _auto_at(self, w, x, z, r, least, most, kind=""):
        """A car on some road between so far and so far from you, or None."""
        c = w.c
        for _ in range(14):
            a, far = r.uniform(0, 6.283), r.uniform(least, most)
            i, j = c.crossing(x + math.sin(a) * far, z + math.cos(a) * far)
            some = [(i + s, j + t) for s, t in ((1, 0), (-1, 0), (0, 1), (0, -1))
                    if 0 <= i + s <= c.n and 0 <= j + t <= c.n and c.is_street((i, j), (i + s, j + t))]
            if not some:
                continue
            b = r.choice(some)
            q = Auto(self.next, kind or r.choice(citycars.STREET), r.randrange(citycars.PAINTS), (i, j), b,
                     law=kind in citycars.LAW)
            if not kind and r.random() < 0.05:
                q.kind, q.law, q.paint = "patrol", True, 0
            self.next += 1
            p, _, n, _ = self._lane(q.a, b)
            q.t = r.uniform(0.1, 0.8) * n
            self._put_auto(q)
            far = math.hypot(q.x - x, q.z - z)
            if least * 0.8 < far < most * 1.2 and all(math.hypot(q.x - o.x, q.z - o.z) > 11 for o in self.autos):
                q.speed = 9.0
                self.autos.append(q)
                return q
        return None

    def _roads(self, w, x, z, r):
        want = TRAFFIC * (0.6 if self.sun() < -0.1 else 1.0)
        fresh = not self.autos
        for _ in range(int(want) if fresh else 1):
            if len(self.autos) >= want or not w.c.near(x, z, 60):
                break
            self._auto_at(w, x, z, r, 25 if fresh else 120, 240)

    def _lane(self, a, b):
        """(where it begins, the way it goes, how long it is, where it ends) of the right hand lane from a to b."""
        c = self.city.c
        (x0, z0), (x1, z1) = c.cross(*a), c.cross(*b)
        ux, uz = (x1 > x0) - (x1 < x0), (z1 > z0) - (z1 < z0)
        off = (c.xs[a[0]][1] if uz else c.zs[a[1]][1]) + cybercity.ROAD * 0.45
        rx, rz = -uz * off, ux * off
        s0 = (c.zs[a[1]][1] if uz else c.xs[a[0]][1]) + cybercity.ROAD + 5.0
        s1 = (c.zs[b[1]][1] if uz else c.xs[b[0]][1]) + cybercity.ROAD + 5.0
        p = x0 + ux * s0 + rx, z0 + uz * s0 + rz
        q = x1 - ux * s1 + rx, z1 - uz * s1 + rz
        return p, (ux, uz), math.dist(p, q), q

    def _put_auto(self, q):
        if q.turn:
            p0, p1, p2, _, n = q.turn
            k = min(1.0, q.t / n)
            x = (1 - k)**2 * p0[0] + 2 * k * (1 - k) * p1[0] + k * k * p2[0]
            z = (1 - k)**2 * p0[1] + 2 * k * (1 - k) * p1[1] + k * k * p2[1]
            dx = (1 - k) * (p1[0] - p0[0]) + k * (p2[0] - p1[0])
            dz = (1 - k) * (p1[1] - p0[1]) + k * (p2[1] - p1[1])
            q.x, q.z = x, z
            if dx or dz:
                q.yaw = math.atan2(dx, dz)
        else:
            p, (ux, uz), _, _ = self._lane(q.a, q.b)
            q.x, q.z, q.yaw = p[0] + ux * q.t, p[1] + uz * q.t, math.atan2(ux, uz)

    def green(self, j, across):
        """Whether a crossing's lights are green for those who go along x (across), or along z."""
        t = (self.u.time + (j[0] * 5 + j[1] * 11) % 8) % 18.0
        return 0.0 <= t < 7.5 if across else 9.0 <= t < 16.5

    def _drive_autos(self, dt):
        """The others on the road."""
        w = self.city
        x, y, z = w.inn(self.p)
        you = y < 3.0
        late = [m for m in self.mobs.values() if m.kind == "folk" and m.mode != "down" and math.dist(m.p, self.p) < 60]
        late = [w.xz(unit(m.p)) for m in late]
        for q in list(self.autos):
            if q.halt > 0:
                q.halt -= dt
                q.speed = max(0.0, q.speed - 12 * dt)
                if q.speed <= 0:
                    continue
            chase = q.law and q.crew
            top = (23.0 if chase else 12.5) * (0.55 if q.turn else 1.0) * citycars.CARS[q.kind][2][0] / 20.0
            left = 1e9
            if not q.turn:
                n = self._lane(q.a, q.b)[2]
                left = n - q.t
                if left < 22 and not chase and not self.green(q.b, q.a[1] == q.b[1]):
                    top = min(top, max(0.0, (left - 1.0) * 0.8))
            sx, sz = math.sin(q.yaw), math.cos(q.yaw)
            gap = 7.0 + q.speed * 0.9
            for o in self.autos:
                if o is not q:
                    a, b = o.x - q.x, o.z - q.z
                    f = a * sx + b * sz
                    if 0 < f < gap + 2 and abs(a * sz - b * sx) < 2.0 and math.cos(o.yaw - q.yaw) > -0.3:
                        top = min(top, max(0.0, (f - 6.5) * 1.1))
            for a, b in ([(x, z)] if you else []) + (late if not chase else []):
                a, b = a - q.x, b - q.z
                f = a * sx + b * sz
                if 0 < f < gap and abs(a * sz - b * sx) < 1.9:
                    top = min(top, max(0.0, (f - 4.8) * 1.3))
                    if top < 0.5 and q.speed < 1.0 and (a, b) == (x - q.x, z - q.z):
                        self._ringing += dt
                        if self._ringing > 3.0:
                            self._ringing = 0.0
                            self.events.append(("honk", w.out(q.x, 1.0, q.z)))
            q.speed += max(-14.0 * dt, min((9.0 if chase else 4.0) * dt, top - q.speed))
            q.speed = max(0.0, q.speed)
            q.t += q.speed * dt
            if q.turn and q.t >= q.turn[4]:
                q.t -= q.turn[4]
                q.a, q.b, q.turn = q.b, q.turn[3], ()
            elif not q.turn and left <= q.speed * dt + 0.05:
                self._round_corner(q, (x, z) if chase else None)
            self._put_auto(q)
            if chase and math.hypot(q.x - x, q.z - z) < 38 and q in self.autos:
                q.halt, q.speed = 60.0, q.speed * 0.4
                for i in range(q.crew):
                    m = self._officer(w, q.x + sz * (1.9 - 3.8 * i), q.z - sx * (1.9 - 3.8 * i))
                    m.mode = "fight" if self.heat >= 2 else "idle"
                q.crew = 0

    def _round_corner(self, q, to=None):
        c, r = self.city.c, self.rng
        i, j = q.b
        some = [(i + s, j + t) for s, t in ((1, 0), (-1, 0), (0, 1), (0, -1))
                if (i + s, j + t) != q.a and 0 <= i + s <= c.n and 0 <= j + t <= c.n
                and c.is_street((i, j), (i + s, j + t))]
        if not some:  # (there's no way on: it turns round)
            some = [q.a]
        on = (2 * i - q.a[0], 2 * j - q.a[1])
        if to is not None:
            k = min(some, key=lambda k: math.dist(c.cross(*k), to))
        else:
            k = on if on in some and r.random() < 0.6 else r.choice(some)
        p0, p2 = self._lane(q.a, q.b)[3], self._lane(q.b, k)[0]
        if k == on:
            p1 = (p0[0] + p2[0]) / 2, (p0[1] + p2[1]) / 2
        elif k == q.a:
            ux, uz = self._lane(q.a, q.b)[1]
            p1 = (p0[0] + p2[0]) / 2 + ux * 9, (p0[1] + p2[1]) / 2 + uz * 9
        else:
            p1 = (p0[0], p2[1]) if q.a[0] == q.b[0] else (p2[0], p0[1])
        q.turn, q.t = (p0, p1, p2, k, max(1.0, (math.dist(p0, p1) + math.dist(p1, p2) + math.dist(p0, p2)) / 2)), 0.0

    def parked(self, far=170.0):
        """[(key, kind, paint, x, z, yaw in radians)]: cars that stand about near you."""
        w = self.city
        if w is None:
            return []
        x, _, z = w.inn(self.p)
        got = self.__dict__.setdefault("_parked", {})
        if got.get("of") != w.p.id:
            got.clear()
            got["of"] = w.p.id
        out, taken = [], self.f["taken"]
        for c in w.c.near(x, z, far):
            row = got.get(c.key)
            if row is None:
                r, row = random.Random(f"park-{w.p.seed}-{c.i}-{c.j}"), []
                for i, (a, b, yaw) in enumerate(w.c.block_of(c).parked):
                    if r.random() < 0.8:
                        kind = r.choice(("runabout", "saloon", "saloon", "van", "skimmer") if c.kind in (
                            "villas", "towers", "clinic") else ("runabout", "saloon", "van", "runabout"))
                        if c.kind == "police":
                            kind = "patrol"
                        a, b = w.c.spot(c, (a, b))
                        row.append((f"{w.p.id}/p{c.i}.{c.j}.{i}", kind, r.randrange(citycars.PAINTS) if kind != "patrol"
                                    else 0, a, b, math.radians(yaw + 90 * c.turn)))
                got[c.key] = row
            out += [q for q in row if math.hypot(q[3] - x, q[4] - z) < far
                    and self.u.time - taken.get(q[0], -1e9) > GONE]
        return out

    def air_cars(self, far=420.0, most=36, w=None, at=None):
        """[(kind, paint, x, y, z, yaw in radians, which)]: those that go over the streets, the nearest first. They keep
        to their hours, and which is the same for one of them as long as it flies. w, at: a Here, and what (planet's
        axes) to have them round, if it isn't the city you're in and you."""
        w, out = w or self.city, []
        if w is None:
            return out
        x, _, z = w.inn(at or self.p)
        long, t = 2 * w.c.reach + 300.0, self.u.time
        kinds = ("skimmer", "skimmer", "glider", "lifter", "skimmer", "glider")
        for axis, lines in ((0, w.c.xs), (1, w.c.zs)):
            for i, (at, wide) in enumerate(lines):
                q = (x, z)[axis]
                if abs(at - q) > far or (i % 2 and not wide):
                    continue
                for way in (1, -1):
                    high = 26.0 + 18.0 * axis + (way > 0) * 5.0 + (i % 3) * 3.0
                    step = 86.0 if wide else 150.0
                    fast = 21.0 + (i * 7 + way) % 6
                    here = (z, x)[axis]
                    first = (t * fast * way + i * 37.0) % step
                    for n in range(int((here - far - first) // step) + 1, int((here + far - first) // step) + 1):
                        k = first + n * step
                        tag = (round((k - t * fast * way) / step * 8) * 31 + i * 17 + axis) % 97
                        if tag % 5 == 0 or abs(k) > long / 2:
                            continue
                        a = at + (way if axis else -way) * (wide + 3.0)
                        out.append((kinds[tag % 6], tag % citycars.PAINTS,
                                    *((a, high, k) if not axis else (k, high, a)),
                                    (0.0 if way > 0 else math.pi) if not axis else math.pi / 2 * way,
                                    (axis, i, way, round((k - t * fast * way - i * 37.0) / step))))
        out.sort(key=lambda q: (q[2] - x)**2 + (q[4] - z)**2)
        return out[:most]

    # ------------------------------------------------------------------ taking them, and driving
    def _city_near(self):
        """For near(): doors, people and cars in reach."""
        from .outland import Thing
        w, out = self.city, []
        if w is None:
            return out
        x, y, z = w.inn(self.p)
        for c in w.c.near(x, z, 8.0):
            for q in w.c.by_cell[c.key]:
                if math.hypot(q.at[0] - x, q.at[1] - z) < 6.0 and y < 3:
                    out.append(Thing(f"{w.p.id}/door{q.index}", "door", w.out(q.at[0], 0.6, q.at[1]), q.name, None,
                                     q.seed,
                                     3.4, dict(town=w.p.id, index=q.index, building=q.what)))
            if y > 50 and c.kind == "mega":  # (the way down again)
                a, h, b = w.c.roof(c)
                if math.hypot(a - x, b - z) < 7.0 and abs(h - y) < 4:
                    q = next(q for q in w.c.by_cell[c.key] if q.what == "mega")
                    out.append(Thing(f"{w.p.id}/roof{q.index}", "door", w.out(a, h + 0.6, b), "the lift", None, q.seed,
                                     7.0, dict(town=w.p.id, index=q.index, building=q.what, roof=True)))
        for m in self.mobs.values():
            if m.kind == "folk" and m.look.get("street") and m.mode != "flee" and math.dist(m.p, self.p) < 4:
                out.append(Thing(f"{w.p.id}/folk{m.id}", "folk", m.p, m.name, None, m.seed, 2.6,
                                 dict(town=w.p.id, mob=m.id)))
        if not self.riding:
            for q in self.autos:
                if q.speed < 3.5 and math.hypot(q.x - x, q.z - z) < 4.2:
                    out.append(Thing(f"auto{q.id}", "auto", w.out(q.x, 0.4, q.z),
                                     f"take the {citycars.CARS[q.kind][0].lower()}", None, 1, 4.0, dict(auto=q)))
            for q in self.parked(9.0):
                if math.hypot(q[3] - x, q[4] - z) < 4.2:
                    out.append(Thing(q[0], "auto", w.out(q[3], 0.4, q[4]),
                                     f"take the {citycars.CARS[q[1]][0].lower()}", None, 1, 4.0, dict(parked=q)))
        return out + self._leg_things()

    def _use_auto(self, t):
        """You take a car that isn't yours."""
        w, q, u = self.city, t.more.get("auto"), self.u
        if q is not None:
            if q not in self.autos:
                return ""
            self.autos.remove(q)
            kind, paint, x, z, yaw = q.kind, q.paint, q.x, q.z, q.yaw
            look, seed = self._looks(w, q.id % 12)
            a, b = x + math.cos(yaw) * 2.2, z - math.sin(yaw) * 2.2
            m = self._mob("police" if q.law else "folk", w.out(a, 0.1, b), seed, 80.0, site=w.p.id, name="Driver",
                          look=dict(look, town=w.p.id, street=True))
            m.mode, m.t = "flee", 9.0
            self.crime(1.0 if not q.law else 2.5, sure=True)
        else:
            key, kind, paint, x, z, yaw = t.more["parked"]
            self.f["taken"][key] = u.time
            self.crime(0.7 if kind != "patrol" else 2.0)
        m = u.new_mech(kind, "city", {}, stolen=True, health=0.9)
        m["paint"], m["at"], m["way"] = paint, [self.system, self.body, *w.way(x, z)], list(w.turn(yaw))
        u.note("steal", "car")
        self.events.append(("stolen", m, "city"))
        return "mech" if self.climb(m) else ""

    def _stray_cars(self):
        """Taken ones you've left somewhere are somebody else's again, in the end."""
        for q in [q for q in self.u.cars if q["stolen"] and q is not self.mech and not q["ship"]]:
            if q["at"][:2] != [self.system, self.body] or math.dist(q["at"][2:], self.up) * self.R > 900:
                self.u.mechs.remove(q)

    def by_road(self, x, z):
        """(way, the way it faces) of somewhere to leave a car, by the road nearest a place."""
        w = self.city
        a, b, yaw = w.c.near_street(x, z)
        for off in (0.0, 7.0, -7.0, 14.0, -14.0, 21.0):
            s = math.radians(yaw)
            p, q = a + math.sin(s) * off, b + math.cos(s) * off
            if all(math.hypot(o.x - p, o.z - q) > 5.5 for o in self.autos) and not any(
                    m["at"][:2] == [self.system, self.body] and math.dist(m["at"][2:], w.way(p, q)) * self.R < 5.5
                    for m in self.u.mechs if m is not self.mech and m["at"]):
                break
        return w.way(p, q), w.turn(math.radians(yaw))

    def call_car(self, q):
        """One of yours is brought round. Whether it could be."""
        if self.city is None or q is self.mech or q["ship"] or q["health"] <= 0:
            return False
        d, way = self.by_road(*self.city.xz(self.up))
        for m in [m for m in self.mobs.values() if m.look.get("own") == q["id"]]:
            del self.mobs[m.id]
        q["at"], q["way"] = [self.system, self.body, *d], list(way)
        self._mechs_about()
        return True

    def _drive(self, q, s, dt, move, run, jump):
        """For _go_mech: a car. move steers and drives; it also turns to where you look. jump: the brake, or up."""
        fly = s.gift == "glide"
        self.up = unit(self.p)
        self.ahead = self._flat(self.ahead)
        self.hips = self._flat(self.hips or self.ahead)
        x, z = move
        if self.by_legs is not None:                     # (a wheel says, not where you look)
            self.ahead, x = self.hips, max(-1.0, min(1.0, x + self.by_legs))
        rise = dot(self.vel, self.up)
        flat = sub(self.vel, mul(self.up, rise))
        along = dot(flat, self.hips)
        bite = 1.0 if fly else min(1.0, abs(along) / 6.0)
        steer = x * s.turn * 0.75 * bite * dt * (-1.0 if along < -0.5 and not fly else 1.0)
        if steer:
            turn = ds.qabout(self.up, -steer)
            self.ahead, self.hips = ds.qturn(turn, self.ahead), ds.qturn(turn, self.hips)
        side = cross(self.hips, self.up)
        a = math.atan2(-dot(self.ahead, side), dot(self.ahead, self.hips))
        most = s.turn * dt * bite
        turn = 0.0 if along < -0.5 and not fly else max(-most, min(most, a * min(1.0, dt * 6.0)))
        self.hips = unit(ds.qturn(ds.qabout(self.up, turn), self.hips))
        self.twist = a - turn
        self.tilt = getattr(self, "tilt", 0.0) * max(0.0, 1.0 - 5.0 * dt) + (turn - steer) * 0.6
        self.water, self.jetting, self.capacitor = 0.0, fly and bool(jump), 1.0
        brake = jump and not fly
        ground = self.R + self.high(self.up)
        roof = self._floor(self.p)
        if roof is not None and roof > ground:
            ground = roof
        off = size(self.p) - ground
        down = off < 0.5 or fly
        right = cross(self.hips, self.up)
        along, over = dot(flat, self.hips), dot(flat, right)
        want = 0.0 if brake else s.speed[1 if run else 0] * (z if z > 0 else z * 0.35)
        if down:
            push = 24.0 if brake or want * along < 0 else s.grip if abs(want) > abs(along) else 5.0
            along += max(-push * dt, min(push * dt, want - along))
            over *= max(0.0, 1.0 - dt * (2.4 if fly else 1.6 if brake else 7.0))
        flat = add(mul(self.hips, along), right, over)
        before = size(flat)
        step = self._works_clear(self.p, self._clear(self.p, mul(flat, dt), 1.35), 1.35)
        got = size(step) / max(dt, 1e-6)
        if got < before - 0.5:  # up against something
            flat = mul(step, 1.0 / max(dt, 1e-6))
            if before - got > 7.0:
                self.events.append(("crash", self.p, before - got))
                self.hurt((before - got - 7.0) * 9.0, "the wall")
                if self.mech is None:
                    return
        self.p = add(self.p, step)
        self.up = unit(self.p)
        ground = self.R + self.high(self.up)
        roof = self._floor(self.p)
        if roof is not None and roof > ground:
            ground = roof
        h, hang = size(self.p), 0.35 if fly else 0.0
        off = h - ground - hang
        if fly:
            if jump and off < citycars.CEILING:
                rise += (15.0 - rise) * min(1.0, dt * 2.2)
            elif off > 1.5:
                rise += (max(-14.0, -1.2 * off) - rise) * min(1.0, dt * 2.0)
            else:
                rise = -off * 7.0
            if self.sea and h < self.R + 0.4:
                rise = max(rise, 3.0)
        elif off > 0.12:
            rise -= self.gravity * dt
        self.p = add(self.p, self.up, rise * dt)
        if size(self.p) < ground + (0.1 if fly else 0.12 * (off < 0.12)):
            if rise < -12.0:
                self.hurt((-rise - 12.0) * 22.0, "fall")
                if self.mech is None:
                    return
            self.p, rise = mul(self.up, ground + (0.1 if fly else 0.0)), max(0.0, rise)
        if not fly and self.sea and self.high(self.up) < -0.5:
            flat = mul(flat, max(0.0, 1.0 - 3.0 * dt))
        self.flying = fly and off > 2.0
        self.on = not self.flying and off < 0.6
        self.vel = add(flat, self.up, rise if self.flying or jump or not fly and not self.on else 0.0)
        self.speed, self.clip = size(flat), "sit"
        if self.speed > 6.0 and off < 2.0:
            self._run_over(q)
        q["at"] = [self.system, self.body, *map(float, self.up)]
        q["way"], self.f["at"] = list(map(float, self.hips)), list(q["at"])

    def _run_over(self, q):
        for m in list(self.mobs.values()):
            if m.mode == "down" or m.kind == "mech" or m.pet or math.dist(m.p, self.p) > 2.1 or \
                    self.t_hit.get(m.id, -9.0) > self.u.time - 1.0:
                continue
            self.t_hit[m.id] = self.u.time
            self.strike(m, self.speed * (3.0 if m.kind == "folk" else 7.0))
            self.events.append(("stomp", m.p, 1.2))
            m.p = add(m.p, self.right(), 1.2 if dot(sub(m.p, self.p), self.right()) > 0 else -1.2)

    # ------------------------------------------------------------------ time
    def _city_step(self, dt):
        w = self.city
        if w is None:
            return
        st = self.city_state()
        self._drive_autos(dt)
        if st["heat"] > 0:
            seen = any(m.kind == "police" and m.mode != "down" and math.dist(m.p, self.p) < 85 for m in
                       self.mobs.values()) or any(q.crew and math.hypot(q.x - w.inn(self.p)[0], q.z - w.inn(self.p)[2])
                                                  < 90 for q in self.autos)
            self._quiet = 0.0 if seen else self._quiet + dt
            if self._quiet > (8.0 if self.perk("lawyer") else 16.0):
                st["heat"] = max(0.0, st["heat"] - dt / 14.0)
                if st["heat"] <= 0:
                    self.events.append(("heat", 0.0))
                    self._quit_chase()
        self._legs_step(dt)

    def _city_dies(self, by):
        """You come round in the nearest hospital, or outside the police station. Whether it was in a city."""
        w = self.city
        if w is None:
            return None
        st, u = self.city_state(), self.u
        if st["heat"] > 0:
            n = min(int(u.you.money), self.fine() + 300)
            st["heat"], where = 0.0, "police"
        else:
            n, where = 0 if self.perk("doctor") else min(int(u.you.money), 250), "clinic"
        u.you.money -= n
        self._quit_chase()
        self.events.append(("woke", where, n))
        return self._by_door(where)


def _round_car(x, z, cx, cz, yaw, r):
    """A place, kept off a car there: a box 4.8 m by 2 m."""
    s, c = math.sin(yaw), math.cos(yaw)
    a, b = x - cx, z - cz
    along, over = a * s + b * c, a * c - b * s
    if abs(along) < 2.4 + r and abs(over) < 1.0 + r:
        if 2.4 + r - abs(along) < 1.0 + r - abs(over):
            along = math.copysign(2.4 + r, along)
        else:
            over = math.copysign(1.0 + r, over)
        return cx + along * s + over * c, cz + along * c - over * s
    return x, z


__all__ = ["Auto", "Here", "Layout", "Townsfolk", "reach"]
