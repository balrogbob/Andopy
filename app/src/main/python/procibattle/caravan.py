"""Friends on the same ground: what keeps several programs' procibattle.outland.Outland the same, where they overlap.
An Outland makes its Caravan by itself, when its Universe is shared (procibattle.convoy); solo there's none.

What lives and stands about is in one program's hands, as ships are: Mob.whose is the seat of whoever's it is, -1 if it
is this one's. What a place has (a camp's reavers, a herd, a town's people) is made by whoever comes there first, with
the same ids in all programs. A mob goes for whoever's nearest it, and goes over to a friend who's much nearer it than
you are. Whoever hits it says so to the program that has it; whoever brought it down has what it carried.

    shared          landmarks' and towns' people, beasts, mechs, pets (as something to look at), craters, pits, bases
                    and works (anyone may build in a friend's base, and use its store)
    yours alone     what's in crates and in the ground: each of you finds it; crowds in a city's streets, the police

Friends themselves are mobs too: kind "friend" (or "mech", when they're in one), and Mob.friend, their seat + 1.
"""
import json
import math
import zlib

from . import groundwork, mechs
from .convoy import FRIEND, OWN, Told, number, three, word
from .deepspace import add, mul, sub, unit

EVERY, SLOW = 0.1, 1.0
SHOWN = {"mech": 1100.0}  # how near a friend something is that they're told of
SHOWS = 320.0
KINDS = ("beast", "raider", "warden", "ganger", "wolf", "mech", "folk")
LOOKS = ("people", "role", "style", "mech", "who", "arms", "side", "make", "lost", "paint", "gang", "town", "doors",
         "empty", "spoils", "ends", "round")
SEEN = ("shot", "boom", "blow", "stomp", "beam", "incoming", "fired")  # events your friends see too
MODES = ("idle", "roam", "flee", "fight", "down", "eat", "stay")


def _r(v, n=2):
    return [round(float(x), n) for x in v]


def _way(v):
    return unit(three(v), (1.0, 0.0, 0.0))


class _For:
    """While a mob does what it does about a friend: they're who's there."""

    KEEP = ("p", "up", "ahead", "speed", "on", "dead", "mech", "riding", "mount", "sheltered")

    def __init__(self, land, friend):
        self.land, self.f = land, friend

    def __enter__(self):
        L, q = self.land, self.f.pose
        self.was = {k: getattr(L, k) for k in self.KEEP}
        self.n, L.whom = len(L.events), self.f.seat
        L.p, L.up = q["p"], unit(q["p"])
        L.ahead = L._flat(q["way"])
        L.speed, L.on, L.dead, L.sheltered = q["speed"], bool(q["flags"] & 1), bool(q["flags"] & 2), bool(q["flags"]
                                                                                                          & 4)
        L.mech = L.mount = None
        L.riding = False

    def __exit__(self, *_):
        L = self.land
        for k, v in self.was.items():
            setattr(L, k, v)
        L.whom = None
        for i, e in enumerate(L.events[self.n:], self.n):  # (it's them that's hit)
            if e[0] == "shot" and e[4] == -1:
                L.events[i] = (*e[:4], FRIEND + self.f.seat)


class Caravan:
    """One Outland's part in it. c: the Convoy."""

    def __init__(self, land, c):
        self.land, self.c = land, c
        self.tick, self.all, self.t = 0.0, 0.0, 0.0
        self.sources, self.counts, self.src = {}, {}, ""
        self.marks, self.goals, self.asked, self.heard = {}, {}, {}, {}
        self.with_us, self.flown, self.told, self.levelled, self.open = set(), set(), None, set(), {}
        self.bases, self.works = {}, {}
        self.by = None  # whose blow it is that's being dealt with

    # ------------------------------------------------------------------ who's here
    @property
    def place(self):
        L = self.land
        return L.key + ("/" + L.under.key if L.cave is not None else "")

    def friends(self):
        """Those on the same ground."""
        here = self.place
        return [f for f in self.c.friends.values() if f.pose is not None and f.pose["place"] == here]

    def nearest(self, m, d):
        """(the friend nearer to it than you are, or None; how far off whoever's nearest is)."""
        best = None
        for f in self.friends():
            far = math.dist(f.pose["p"], m.p)
            if far < d or self.land.dead and not f.pose["flags"] & 2:
                best, d = f, far
        return best, d

    def about(self, friend):
        """with about(friend): what a mob does, it does about them, and not about you."""
        return _For(self.land, friend)

    def send(self, what, *more, to=None, key=None):
        self.c.send(["g", self.place, what, *more], to=to, key=None if key is None else "g" + key)

    # ------------------------------------------------------------------ what's made, and by whom
    def begins(self, src, still):
        """What's made from now on (till ends()) is a place's: still() is whether that's still there."""
        self.src = src
        self.sources[src], self.counts[src] = still, 0

    def ends(self):
        self.src = ""

    def new_id(self):
        if not self.src:
            self.c.count += 1
            return self.c.first + 5_000_000 + self.c.count
        n = self.counts[self.src] = self.counts[self.src] + 1
        return 10**12 + zlib.crc32(self.src.encode()) * 128 + n

    def has(self):
        """Whether what's being made is somebody else's to have."""
        return bool(self.src) and any(self.src in self.open.get(f.seat, ()) for f in self.friends())

    @staticmethod
    def common(m):
        """Whether friends see it."""
        return not m.friend and m.kind in KINDS and not (m.kind == "folk" and m.look.get("street"))

    @staticmethod
    def kept(m):
        """Whether it's somebody's own, and stays so."""
        return bool(m.pet or m.look.get("own") or m.look.get("theirs"))

    # ------------------------------------------------------------------ every step
    def step(self, dt):
        L = self.land
        self.t += dt
        self._figures(dt)
        now = self.c.clock()
        for m in [m for m in L.mobs.values() if m.whose >= 0 and not m.friend]:
            if m.whose not in self.c.friends:
                self._adopt(m)
            elif now - self.heard.get(m.id, now) > 3.5:
                self._lose(m)
        self.tick -= dt
        self.all -= dt
        if self.tick > 0:
            return
        self.tick = EVERY
        whole = self.all <= 0
        if whole:
            self.all = SLOW
            self.sources = {k: v for k, v in self.sources.items() if v()}
            for k in [k for k in self.marks if k not in L.mobs]:
                del self.marks[k]
        self._pose()
        some = self.friends()
        seats = {f.seat for f in some}
        for i in seats - self.with_us:
            self._meet(i)
        if self.with_us - seats:
            self.told = None
        self.with_us = seats
        if not some:
            return
        if whole:
            self.send("open", list(self.sources), key="open")
            self._land()
            self.part(some)
        self._show(some, whole)

    def _pose(self):
        L, q = self.land, self.land.mech
        what, way, p = "", L.ahead, L.p
        if q is not None:
            way = L.hips or L.ahead
            what = [q["kind"], q["who"], q["arms"], q.get("lost", []), q.get("paint", 0), round(L.twist, 2),
                    round(L.stepped, 2), q["name"]]
        elif L.riding:
            what = "pet" if L.mount is not None else "skiff"
        hp = q["health"] if q is not None else L.f["health"] / 100.0
        ship = L.u.you.more.get("ship_way")
        ship = ship[2:] if ship and ship[0] == L.system and ship[1] == L.body and L.cave is None else []
        flags = int(L.on) | int(L.dead) << 1 | int(bool(L.sheltered)) << 2 | int(bool(L.jetting)) << 3
        self.c.stand(self.place, p, way, L.clip, L.speed, what, L.pitch, hp, flags, ship, L.vel)

    def _figures(self, dt):
        """Your friends, as mobs."""
        L, there = self.land, set()
        for f in self.friends():
            q, i = f.pose, FRIEND + f.seat
            what = q["what"]
            mech = type(what) is list
            kind, m = "mech" if mech else "friend", L.mobs.get(i)
            sort = what[:2] if mech else []
            if m is None or m.kind != kind or m.look.get("sort") != sort:
                s = mechs.spec(*sort) if mech else None
                look = L.mech_look(*sort, what[2], "you", lost=what[3], paint=what[4]) if mech else dict(side="you")
                m = self._mob(i, kind, q["p"], q["way"], 1, 100.0 if s is None else s.health, dict(f.look, **look),
                              1.8 if s is None else s.tall, f.name)
                m.whose, m.friend = f.seat, f.seat + 1
                m.look["sort"] = sort
            if mech:
                m.look["twist"], m.look["pitch"], m.look["step"] = what[5], q["pitch"], what[6]
                m.look["lost"], m.look["paint"] = what[3], what[4]
            m.health, m.clip, m.speed = max(1.0, q["hp"] * m.most), q["clip"], q["speed"]
            m.mode = "down" if q["flags"] & 2 else "idle"
            m.look["what"] = what if type(what) is str else "mech"
            self._goes(m, q["p"], q["way"], q["vel"], self.c.clock() - q["t"], dt)
            there.add(i)
        for i in [i for i, m in L.mobs.items() if m.friend and i not in there]:
            del L.mobs[i]

    def _mob(self, i, kind, p, way, seed, most, look, size, name, **more):
        from .outland import Mob
        m = Mob(i, kind, p, way, seed, most, most, look=look, size=size, name=name, home=p,
                phase=float(i % 90) / 10, **more)
        self.land.mobs[i] = m
        return m

    @staticmethod
    def _goes(m, p, way, vel, late, dt):
        """Towards where it must be by now."""
        to = add(p, vel, min(0.5, max(0.0, late)))
        far = math.dist(to, m.p)
        m.p = to if far > 25.0 else add(m.p, sub(to, m.p), min(1.0, dt * 12.0))
        m.way = unit(add(m.way, sub(way, m.way), min(1.0, dt * 10.0)), way)

    def goes(self, m, dt):
        """One of somebody else's, at every step."""
        if m.mode == "down":
            m.down += dt
        if m.friend or m.id not in self.goals:
            return
        t, p, way, twist, pitch, lift = self.goals[m.id]
        late = self.c.clock() - t
        self._goes(m, p, way, mul(way, m.speed) if m.mode != "down" else (0.0, 0.0, 0.0), late, dt)
        m.lift += (lift - m.lift) * min(1.0, dt * 8.0)
        if m.kind == "mech":
            k = m.look
            k["twist"] += (twist - k["twist"]) * min(1.0, dt * 8.0)
            k["pitch"] = pitch
            k["step"] += m.speed * dt / (m.size * 0.55)

    # ------------------------------------------------------------------ telling of what's yours
    def _what(self, m):
        look = {k: m.look[k] for k in LOOKS if k in m.look}
        if self.kept(m):
            look["theirs"] = 1
        s = m.species
        kind = None if s is None else dict(vars(s)) if m.pet or not any(s is o for o in self.land.species) else s.key
        return [m.kind, m.name, m.seed, round(m.most, 1), round(m.size, 2), kind, look, m.site, m.herd,
                _r(m.home), int(bool(m.pet))]

    def _mark(self, m):
        old = self.marks.get(m.id)
        if old is None or self.t - old[0] > 0.9:
            old = self.marks[m.id] = self.t, zlib.crc32(json.dumps(self._what(m), sort_keys=True).encode()) & 0xffffff
        return old[1]

    def _row(self, m):
        k = m.look if m.kind == "mech" else {}
        return [m.id, self._mark(m), _r(m.p), _r(m.way), m.clip, round(m.speed, 2), round(m.health, 1),
                MODES.index(m.mode) if m.mode in MODES else 0, round(m.lift, 2), round(k.get("twist", 0.0), 2),
                round(k.get("pitch", 0.0), 2)]

    def _show(self, some, whole):
        L, rows, mine = self.land, [], set()
        for m in L.mobs.values():
            if m.whose >= 0 or not self.common(m):
                continue
            mine.add(m.id)
            far = min(math.dist(f.pose["p"], m.p) for f in some)
            if far > SHOWN.get(m.kind, SHOWS) or not whole and (far > 140 and m.kind != "mech" or m.mode == "down"):
                continue
            rows.append(self._row(m))
        gone, self.flown = self.flown - mine, mine
        if gone:
            self.send("off", list(gone))
        if rows or whole:
            self.send("mv", round(self.c.clock(), 3), rows, key=f"mv{int(whole)}")

    def tell(self):
        """What's happened that your friends see too, before the game takes it."""
        some = self.friends()
        if not some:
            return
        rows = []
        for e in self.land.events:
            if e[0] == "loosed":  # (it's on its way to your blade: to them it's a shot like any other)
                e = ("shot", *e[1:], 0)
            if e[0] in SEEN and type(e) is not Told and len(rows) < 40:
                if e[0] == "shot" and e[4] == -1:
                    e = (*e[:4], 0)
                rows.append([_r(v) if type(v) is tuple else v for v in e])
        if rows:
            self.send("seen", rows)

    def fired(self, s):
        """A shell's on its way."""
        if not s.sham and self.friends():
            self.send("shell", _r(s.p), _r(s.vel), s.what, round(s.left, 2), round(s.heavy, 1), round(s.burst, 1))

    # ------------------------------------------------------------------ handing over
    def part(self, some=None, all_of_it=False):
        """What a friend's much nearer to than you are is theirs (all_of_it: you're off)."""
        L, out = self.land, {}
        for m in list(L.mobs.values()):
            if m.whose >= 0 or not self.common(m) or self.kept(m):
                continue
            f, d = min(((f, math.dist(f.pose["p"], m.p)) for f in some or self.friends()), key=lambda e: e[1],
                       default=(None, 1e9))
            far = 1e9 if all_of_it else math.dist(L.p, m.p)
            if f is not None and d < SHOWN.get(m.kind, SHOWS) * 1.2 and far > 80 and d < far * 0.6:
                out.setdefault(f.seat, []).append([self._row(m), self._what(m), m.trust])
                m.whose = f.seat
                self.heard[m.id] = self.c.clock()
                self.goals.pop(m.id, None)
        for seat, rows in out.items():
            for i in range(0, len(rows), 20):
                self.send("yours", rows[i:i + 20], list(self.sources), to=seat)

    def leave(self):
        """You've gone from here."""
        self.part(all_of_it=True)
        self.send("off", [m.id for m in self.land.mobs.values() if m.whose < 0 and self.common(m)])
        self.flown, self.with_us, self.told = set(), set(), None
        self.sources = {}

    def take(self, m):
        """You've to do with it from now on: whether you may."""
        if m.whose < 0:
            return True
        if m.friend or self.kept(m):
            return False
        m.whose = -1
        self.flown.add(m.id)
        self.goals.pop(m.id, None)
        self.send("mine", [m.id])
        return True

    def _adopt(self, m):
        """Whoever had it is gone."""
        if m.friend or self.kept(m) or any(f.seat < self.c.me for f in self.friends()):
            self._lose(m)
        else:
            m.whose = -1

    def _lose(self, m):
        self.land.mobs.pop(m.id, None)
        self.goals.pop(m.id, None)

    # ------------------------------------------------------------------ blows
    def strike(self, m, n, by, whose):
        """For Outland.strike, of what isn't yours. (A friend's a friend, but for what your foes do to them.)"""
        others = by is not None or whose != "you"
        if m.friend:
            if others or self.c.duel:
                name = by.name if by is not None else "a shell" if others else self.c.names.get(self.c.me, "")
                soft = m.kind != "mech" and by is not None and by.kind == "mech"
                self.hurt(m.friend - 1, n * (0.25 if soft else 1.0), name)
            return
        self.send("hit", m.id, round(float(n), 2), int(not others), by.id if by is not None else 0, whose, to=m.whose)

    def hurt(self, seat, n, by=""):
        if n > 0:
            self.send("hurt", round(float(n), 2), by, to=seat)

    def fell(self, m, yours):
        """For Outland._falls, of what's yours: tells whose doing it was. Whether it was you."""
        who = self.by if self.by is not None else self.c.me
        if self.common(m):
            self.send("fell", m.id, who if yours else -1)
        return yours and who == self.c.me

    # ------------------------------------------------------------------ the ground itself
    def _meet(self, seat):
        """Somebody's come: what's been done to this ground."""
        L = self.land
        self.told = None
        if L.cave is not None:
            for i in range(0, len(L.cave.dug), 60):
                self.send("cut", L.cave.dug[i:i + 60], to=seat)
            return
        for what, some in (("crater", L._craters()), ("pit", L._pits()), ("bite", L.dug())):
            for i in range(0, len(some), 60):
                self.send(what, some[i:i + 60], to=seat)
        caves = {k: v for k, v in L._caves().items() if v.get("own") and v.get("on") == L.key}
        for k, v in caves.items():
            self.send("cave", k, dict(v, dug=[]), to=seat)

    def _land(self):
        """What you've put up here, if it's changed."""
        L = self.land
        if L.cave is not None:
            return
        d = [[{k: v for k, v in b.items() if k != "t"} for b in L.f["bases"] if b["on"] == L.key],
             [w for w in L.works if w["on"] == L.key]]
        mark = json.dumps(d)
        if mark != self.told and len(mark) < 120000:
            self.told = mark
            self.send("land", *d, key="land")

    def dug(self, what, row):
        """A crater, a pit or a bite out of a cave of yours."""
        if self.with_us and self.by is None:
            self.send(what, [row])

    def dug_through(self, key):
        if self.with_us:
            self.send("cave", key, dict(self.land._caves()[key], dug=[]))

    def _hear_land(self, who, m):
        L, bases, works = self.land, [], []
        for b in m[3][:20]:
            bases.append(dict(on=L.key, way=_r(_way(b["way"]), 12), yaw=number(b["yaw"]), high=number(b["high"]),
                              under=bool(b.get("under")),
                              name=word(b["name"]), pieces=[self._piece(q) for q in b["pieces"][:2000]],
                              store={word(g): number(n, 0, 1e9) for g, n in b["store"].items()}, t=L.u.time, by=who))
        for w in m[4][:60]:
            if w["kind"] in mechs.WORKS:
                works.append(dict(kind=w["kind"], on=L.key, way=_r(_way(w["way"]), 12), face=_r(_way(w["face"]), 6),
                                  done=number(w["done"], 0, 1), t=L.u.time, by=who,
                                  store={word(g): number(n, 0, 1e9) for g, n in w["store"].items()}))
        self.bases[who], self.works[who] = bases, works
        L.things = {k: t for k, t in L.things.items() if t.more.get("base", {}).get("by") != who}
        for b in bases:
            if tuple(b["way"]) not in self.levelled:
                self.levelled.add(tuple(b["way"]))
                L._level(b)
            L._show(b)

    @staticmethod
    def _piece(q):
        from .outland import PIECES
        if q["kind"] not in PIECES:
            raise ValueError(q["kind"])
        return {k: v if k == "kind" else number(v) for k, v in q.items() if k == "kind" or type(v) in (int, float)}

    def other(self, b):
        """Whether a base or a work is a friend's."""
        return "by" in b

    def builds(self, b, q, up):
        self.send("build", b["way"], q, int(up), to=b["by"])

    def stores(self, b, item, n):
        self.send("store", b["way"], item, n, to=b["by"])

    def _base(self, way):
        way = three(way)
        return next(b for b in self.land.f["bases"] if b["on"] == self.land.key and math.dist(b["way"], way) < 1e-6)

    def _hear_build(self, who, m):
        b, q = self._base(m[3]), self._piece(m[4])
        if m[5]:
            b["pieces"].append(q)
        else:
            b["pieces"].remove(q)
            L = self.land
            L.things = {k: t for k, t in L.things.items() if t.more.get("base") is not b}
        self.land._show(b)

    def _hear_store(self, who, m):
        from .outland import ITEMS
        s, g = self._base(m[3])["store"], m[4]
        if g in ITEMS:
            s[g] = max(0, s.get(g, 0) + number(m[5], -1e5, 1e5))
            if s[g] < 1:
                s.pop(g)

    def _hear_crater(self, who, m):
        L = self.land
        self.by = who
        try:
            for x, y, z, deep, wide in m[3]:
                d = _way((x, y, z))
                if not any(math.dist(q[:3], d) * L.R < 0.5 and abs(q[4] - wide) < 0.05 for q in L._craters()):
                    L.crater(d, number(wide, 0, 400), number(deep, 0, 120))
        finally:
            self.by = None

    def _hear_pit(self, who, m):
        L = self.land
        for x, y, z, deep in m[3]:
            d, deep = _way((x, y, z)), number(deep, 0, 40)
            i, old = L.pit_at(d)
            if i is None:
                L._pits().append([*d, deep])
            elif old < deep:
                L._pits()[i][3], d = deep, tuple(L._pits()[i][:3])
            else:
                continue
            L.ground.dig(d, deep)
            L._forget(d, 12)

    def _hear_bite(self, who, m):
        L = self.land
        have = {tuple(g) for g in L.dug()} if len(m[3]) > 1 else None
        for g in m[3]:
            if len(g) not in (4, 10) or len(L.dug()) >= groundwork.MOST:
                raise ValueError("bite")
            g = [number(c, -1e9, 1e9) for c in g[:3]] + [number(c, 0.1, 30) for c in g[3:6]] + [
                number(c, -1, 1) for c in g[6:]]
            if (tuple(g) not in have) if have is not None else g not in L.dug()[-400:]:
                L._dig_row(g)

    def _hear_cave(self, who, m):
        L, k, v = self.land, word(m[3]), m[4]
        if k not in L._caves() and k.startswith(L.key + "/c-own"):
            L._caves()[k] = dict(way=list(_way(v["way"])), own=True, name=f"{self.c.names.get(who, '')}'s diggings",
                                 dug=[], seed=int(number(v["seed"], 0, 1 << 30)), on=L.key)

    def _hear_cut(self, who, m):
        L = self.land
        have = {tuple(q) for q in L.cave.dug}
        for q in m[3]:
            if tuple(q) not in have:
                L.cave.dig(three(q[:3]), number(q[3], 0, 4))
        L._caves().setdefault(L.under.key, dict(dug=[], own=False))["dug"] = L.cave.dug

    # ------------------------------------------------------------------ hearing
    def hear(self, who, m):
        """m: ["g", place, what, ...], from somebody on the same ground."""
        if m[2] in HEARD:
            getattr(self, "_hear_" + m[2])(who, m)

    def _hear_open(self, who, m):
        self.open[who] = {word(s, 200) for s in m[3]}

    def _hear_mv(self, who, m):
        L, t, ask = self.land, number(m[3]), []
        for r in m[4][:400]:
            i, mark = r[0], r[1]
            o = L.mobs.get(i)
            if o is not None and o.friend:
                continue
            if o is not None and o.whose < 0:  # (you've both got it)
                if who > self.c.me:
                    continue
                o.whose = who
            if o is None or self.asked.get(i, (0, None))[1] != mark:
                n = self.c.clock()
                if self.asked.get(i, (-9.0, 0))[0] < n - 0.6:
                    self.asked[i] = n, self.asked.get(i, (0, None))[1] if o is not None else None
                    ask.append(i)
                if o is None:
                    continue
            o.whose = who
            self._put(o, r, t)
        if ask:
            self.send("ask", ask, to=who)

    def _put(self, o, r, t):
        p, way = three(r[2]), _way(r[3])
        was = o.mode
        o.clip, o.speed, o.health = word(r[4]), number(r[5], 0, 400), number(r[6], -1e6, 1e7)
        o.mode = MODES[int(number(r[7], 0, len(MODES) - 1))]
        if o.mode == "down" and was != "down":
            o.down = 0.0
        self.heard[o.id] = self.c.clock()
        self.goals[o.id] = (min(t, self.c.clock()), p, way, number(r[9], -9, 9), number(r[10], -9, 9),
                            number(r[8], 0, 200))

    def _hear_ask(self, who, m):
        some = [o for i in m[3] if (o := self.land.mobs.get(i)) is not None and o.whose < 0 and self.common(o)]
        for i in range(0, len(some), 15):
            self.send("what", round(self.c.clock(), 3), [[self._row(o), self._what(o)] for o in some[i:i + 15]], to=who)

    def _made(self, who, row, d):
        """Somebody's, told of in full."""
        from .outland import Species
        L = self.land
        kind, name, seed, most, size, sp, look, site, herd, home, pet = d
        i = int(number(row[0], 0, 1e16))
        old = L.mobs.get(i)
        if kind not in KINDS or i >= FRIEND and i < FRIEND + OWN or old is not None and (old.whose < 0 or old.friend):
            return None
        look = {k: v for k, v in look.items() if k in LOOKS or k == "theirs"}
        if kind == "mech":
            mechs.spec(look["mech"], look["who"])
            look = L.mech_look(look.pop("mech"), look.pop("who"), look.pop("arms"), look.pop("side"), **look)
        elif kind != "beast":
            look["people"], look["role"] = word(look["people"]), word(look["role"])
        if type(sp) is dict:
            sp = Species(**sp)
        elif sp is not None:
            sp = next(s for s in L.species if s.key == sp)
        if kind == "beast" and sp is None:
            raise ValueError("a beast of no kind")
        p = three(row[2])
        m = self._mob(i, kind, p if old is None else old.p, _way(row[3]), int(number(seed, 0, 1e12)),
                      number(most, 1, 1e8), look, number(size, 0.05, 400), word(name), species=sp, site=word(site, 200),
                      herd=word(herd))
        m.home, m.pet, m.whose = three(home), -1 if pet else 0, who
        self.asked[i] = self.c.clock(), row[1]
        return m

    def _hear_what(self, who, m):
        for row, d in m[4]:
            o = self._made(who, row, d)
            if o is not None:
                self._put(o, row, number(m[3]))
                o.lift = number(row[8], 0, 200)

    def _hear_off(self, who, m):
        for i in m[3]:
            o = self.land.mobs.get(i)
            if o is not None and o.whose == who and not o.friend:
                self._lose(o)

    def _hear_mine(self, who, m):
        for i in m[3]:
            o = self.land.mobs.get(i)
            if o is not None and not o.friend and not self.kept(o):
                o.whose = who
                self.heard[i] = self.c.clock()

    def _hear_yours(self, who, m):
        got = []
        for row, d, trust in m[3]:
            o = self.land.mobs.get(row[0])
            if o is None or o.whose >= 0 and not o.friend:
                o = self._made(who, row, d) or o
                if o is None or o.friend:
                    continue
                self._put(o, row, self.c.clock())
                self.goals.pop(o.id, None)
                o.lift = number(row[8], 0, 200)
                o.whose, o.trust = -1, int(number(trust, 0, 99))
                got.append(o.id)
        if got:
            self.send("mine", got)

    def _hear_hit(self, who, m):
        L = self.land
        o = L.mobs.get(m[3])
        if o is None or o.friend or o.whose >= 0 or o.mode == "down":
            return
        self.by = who if m[5] else None
        try:
            L.strike(o, number(m[4], 0, 1e7), pet=True, by=L.mobs.get(m[6]), whose=word(m[7]))
            if o.mode == "down" and m[5]:
                L._cleared(o, False)
        finally:
            self.by = None

    def _hear_hurt(self, who, m):
        self.land.hurt(number(m[3], 0, 1e6), word(m[4]))

    def _hear_fell(self, who, m):
        L = self.land
        o = L.mobs.get(m[3])
        if o is None or o.whose != who or o.friend:
            return
        o.health = min(o.health, 0.0)
        yours = m[4] == self.c.me
        L._falls(o, yours)
        if not yours:
            L._cleared(o, False)

    def _hear_seen(self, who, m):
        for e in m[3][:60]:
            if e[0] in SEEN and len(self.land.events) < 400:
                if e[0] == "shot" and e[4] == FRIEND + self.c.me:
                    e[4] = -1
                self.land.events.append(Told(three(v) if type(v) is list else v for v in e))

    def _hear_shell(self, who, m):
        L = self.land
        if len(L.shells) < 300 and m[5] in mechs.WEAPONS or m[5] in ("cannon", "orbital", "grenade"):
            L.shells.append(mechs.Shell(three(m[3]), three(m[4]), m[5], 0.0, number(m[8], 0, 500), "", -1,
                                        number(m[6], 0, 30), heavy=number(m[7], 0, 100), sham=True))


HEARD = {n[6:] for n in vars(Caravan) if n.startswith("_hear_")}

__all__ = ["Caravan", "SEEN"]
