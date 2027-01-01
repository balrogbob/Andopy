"""Friends in one galaxy: what keeps several programs' procibattle.universe.Universe and procibattle.skirmish.Scene the
same. Rules only, and no network of its own: a game gives it a way to send plain lists, and hands it what comes.

    from procibattle import convoy
    c = convoy.Convoy(u, me=0, seats=[0, 1], names={0: "Ann", 1: "Bo"}, send=send, clock=clock)    # before its Scene
    sc = skirmish.Scene(u)
    c.hear(seat, message)                       # whatever send(message, to=None, key=None) sent there
    sc.step(dt)                                 # (and all the rest as ever: the Scene sees to its share of it)
    c.left(seat)                                # somebody's gone

Seat 0 is the host's: that program has the galaxy live (the peoples, their ships, works and wars), and tells the others
what has changed. clock() is seconds since you all began, the same for everybody. send's messages arrive in order; of
those with the same key only the latest matters.

    yours alone     money, ships and crew, jobs, what you carry, what you've found and learnt
    everybody's     places, whoever owns them, what's in them; peoples, wars, and what they think of you (all of you are
                    "you" to them); your people's realm; the hollow world

What somebody does to what's everybody's is done there and then in their own program, and told to the host as what's
different: 40 t more, not so much in all. Works you've bought pay you, wherever they are ("#1" is seat 1's, in others').

Near you, every ship is flown by one program and only shown in the others (Mover.whose is that one's seat, or -1 if it's
this one). It has the same id in all of them. Shots belong to the program whose ship fired them, which says who's hit;
the ship's own program says what comes of it. Whoever's shot it was has the kill. When somebody goes away, what they
flew near a friend is that friend's to fly. Your friends' own ships are movers too: side "you", and Mover.friend.
"""
import json
import math
import random

from . import deepspace as ds
from . import mechs
from .drones import Hulk

FRIEND, OWN = 9_000_000_000_000, 10_000_000  # friends' ships' ids, and how many ids each program has to itself
EVERY, SLOW, WHO = 0.08, 1.0, 0.7  # seconds between telling of what's near, of all of it, and of yourself
NEAR = 45000.0  # what's nearer than this to a friend is told of often
SIGHT = 100000.0  # and what's further isn't shown
ROUND = 12  # it takes so many turns to look the whole galaxy over for what's changed, one every TURN seconds
TURN = 0.1
MOST = 60  # shots told of at once

AGENT = ("job", "faction", "wing", "name", "system", "here", "to", "t0", "t1", "goal", "cargo", "hold", "hull", "plan",
         "own", "seed")
PLACE = ("name", "kind", "system", "at", "owner", "body", "way", "size", "seed", "to", "has", "works", "stock", "room",
         "wants", "hull", "known", "style", "was", "built")
SYSTEM = ("name", "star", "owner", "danger", "gates", "seen", "held", "by", "taken", "bodies")
MORE = ("realm", "hollow", "prototypes", "fought", "wrecked", "strays", "fallen", "karyon", "genome_plans", "off",
        "clans", "clans_made", "clans_beaten")
SIGNS = ("world_leapt", "burst", "lanced", "leapt")  # (told as they happen: a Scene takes them out of you.more)
SPLIT = ("stock", "room")  # {what: how much}: told of one by one
LOOSE = {"stock": 0.01, "room": 0.001, "hull": 0.01, "held": 0.05, "danger": 0.01, "built": 0.005, "likes": 0.004,
         "feel": 0.004}  # what changes by itself all the time: told when it's off by this share, and as differences
SEEN = {"zap": (1, 2), "arc": (1, 2), "beams": (1, 2), "lance": (1, 2), "boom": (1, ), "pop": (1, )}  # (shown to all)
NONSENSE = (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, StopIteration)


class Told(tuple):
    """An event of a Scene's that happened in somebody else's program."""


class Live(set):
    """The agents that are real ships somewhere: here, and in your friends' programs."""

    def __init__(self, convoy, some=()):
        super().__init__(some)
        self.convoy = convoy

    def __contains__(self, i):
        return set.__contains__(self, i) or i in self.convoy.elsewhere


class Friend:
    """What's known of somebody: where they are and how they're doing."""

    def __init__(self, seat, name):
        self.seat, self.name = seat, name
        self.system, self.place, self.where, self.ship, self.kind = -1, "", "", "", ""
        self.hull, self.shield, self.got, self.at, self.heard = 1.0, 1.0, 0, (), False
        self.pose, self.posed = None, 0.0  # on foot: where they are and what they're doing there, and since when
        self.look = {"people": "human", "role": "pilot"}  # for whoever draws them
        self.agents, self.ids = set(), set()
        self.rocks = None  # the system whose rocks they've been told of: how they're dug, and what's on them


def number(v, lo=-1e13, hi=1e13):
    if type(v) not in (int, float) or not lo <= v <= hi:
        raise ValueError(f"{v!r} isn't from {lo} to {hi}")
    return v


def three(v):
    return number(v[0]), number(v[1]), number(v[2])


def word(v, long=80):
    if type(v) is not str:
        raise ValueError(f"{v!r} isn't words")
    return v[:long]


def _r(v, n=1):
    return [round(x, n) for x in v]


class Convoy:
    """See the module doc. duel: whether friends' shots hurt each other. on_*: what a game may set, to be told."""

    def __init__(self, u, me, seats, names, send, clock, duel=False, session=0):
        self.u, self.me, self.names, self.duel = u, me, dict(names), duel
        self.seats = list(seats)
        self.send, self.clock = send, clock
        self.friends = {i: Friend(i, self.names.get(i, "Somebody")) for i in self.seats if i != me}
        self.scene, self.land = None, None
        self.look = {"people": "human", "role": "pilot"}
        self.began = u.time - max(0.0, clock())
        self.elsewhere, self.told, self.order, self.owed = set(), {}, [], {}
        self.described, self.asked, self.hits = {}, {}, {}
        self.flown = set()  # what we had here when we last looked
        self.waiting = {}  # movers we've been told of, and not yet where they are
        self.tick, self.all, self.who, self.turn, self.pay_t = 0.0, 0.0, 0.0, 0.0, 0.0
        self.on_paid = self.on_word = None  # (credits, from whom), (seat, words)
        self.count = self.keys = 0
        first = (session * 8 + me) * OWN
        self.first = first
        if me or session:
            self._renumber(first)
            u.next = max(u.next, first + 1)
            u.rng = random.Random(f"universe-{u.seed}-{first}-{u.time}")
        u.shared = self
        u.live = Live(self, u.live)
        self._look_over(True)

    @property
    def hosting(self):
        return self.me == 0

    @property
    def share(self):
        """What part of what comes in for all of you is yours."""
        return 1.0 / max(1, len(self.friends) + 1)

    @property
    def tail(self):
        """What the ids of places made here end in, so that no two are the same."""
        return "abcdefgh"[self.me % 8] if self.me else ""

    def _renumber(self, first):
        """Your ships' ids are yours alone."""
        u, new = self.u, {}
        for c in u.you.ships:
            if c.id < OWN and not c.agent:
                new[c.id] = c.id = first + c.id
        for c in u.you.ships:
            c.aboard, c.home = new.get(c.aboard, c.aboard), new.get(c.home, c.home)
        u.you.ship = new.get(u.you.ship, u.you.ship)

    def end(self):
        """You're alone again."""
        u = self.u
        u.shared = None
        u.live = set(u.live)
        for m in list(self.scene.movers.values()) if self.scene is not None else ():
            if m.whose >= 0:
                self.scene.movers.pop(m.id)

    # ------------------------------------------------------------------ for the Universe
    def runs(self, a):
        """Whether this program says what an agent does: your own ships', and for the host whatever isn't anybody's."""
        if a.own:
            return self.u.craft(a.own) is not None
        return self.hosting

    def world(self, dt):
        """How long the galaxy's step should be, for everybody's clocks to agree."""
        off = self.began + self.clock() - (self.u.time + dt)
        if abs(off) > 0.5:
            return max(0.0, dt + off)
        return max(0.0, dt + off * min(1.0, dt * 3))

    def tell(self, text):
        """News that's everybody's."""
        self.send(["news", text])

    def owe(self, n, whom=None):
        """Money for a friend ("#2"), or for every one of them."""
        for i in self.friends if whom is None else [int(whom[1:])]:
            if i in self.friends:
                self.owed[i] = self.owed.get(i, 0.0) + n

    def give(self, seat, credits):
        """Money of yours to a friend: whether you had it."""
        if seat not in self.friends or not 0 < credits <= self.u.you.money:
            return False
        self.u.you.money -= credits
        self.send(["give", round(credits)], to=seat)
        return True

    # ------------------------------------------------------------------ what's everybody's
    def _keys(self):
        u = self.u
        return ["*m", "*l", "*f", "*w"] + [f"s{s.id}" for s in u.systems] + [f"p{i}" for i in u.places] + [
            f"a{i}" for i in u.agents]

    def _thing(self, key):
        u = self.u
        if key[0] == "a":
            return u.agents.get(int(key[1:])), AGENT
        if key[0] == "p":
            return u.places.get(key[1:]), PLACE
        i = int(key[1:])
        return (u.systems[i] if 0 <= i < len(u.systems) else None), SYSTEM

    def _fields(self, key):
        """{field: (what to compare, what to send)} of something, or None if there's no such thing."""
        u = self.u
        if key == "*l":
            return {k: (v, v) for k, v in u.you.likes.items()}
        if key == "*f":
            return {k: (v, v) for k, v in u.feel.items()}
        if key == "*w":
            return {"wars": (json.dumps(u.wars), u.wars), "capital": (json.dumps(u.capital), u.capital)}
        if key == "*m":
            some = {k: u.you.more.get(k) for k in MORE}
            if some["realm"]:
                some["realm"] = {k: v for k, v in some["realm"].items() if k != "income"}
            return {k: (json.dumps(v), v) for k, v in some.items()}
        thing, names = self._thing(key)
        if thing is None:
            return None
        out = {}
        for f in names:
            v = getattr(thing, f)
            if type(v) in (int, str, bool):
                out[f] = v, v
            elif type(v) is float:
                v = round(v, 4)
                out[f] = v, v
            elif f in SPLIT:
                for g, n in v.items():
                    out[f"{f}.{g}"] = n, round(n, 3)
            elif f == "at" and names is PLACE:
                if thing.kind != "town":  # (they go round with their planets)
                    out[f] = (v := tuple(_r(v))), v
            elif f == "works":
                v = [[w[0], round(w[1], 2), self._whose(w[2])] for w in v]
                out[f] = json.dumps([[w[0], w[2]] for w in v]), v  # (how far on they are is the host's to know)
            else:
                out[f] = json.dumps(v), v
        return out

    def _whose(self, w):
        """Whose a work is, in everybody's words."""
        return f"#{self.me}" if w == "you" else w

    @staticmethod
    def _loose(key, field):
        return LOOSE.get("likes" if key == "*l" else "feel" if key == "*f" else field.partition(".")[0])

    def _look_over(self, first=False):
        """Remembers it all as it is."""
        self.told = {k: {f: c for f, (c, _) in self._fields(k).items()} for k in self._keys()}
        self.order = [] if first else self.order

    def _changes(self, some):
        """What has changed about some things since it was last told: [[key, [[field, what, how]...]]...]: how is 1 for
        a difference, and 0 for what it is now."""
        out = []
        for key in some:
            now = self._fields(key)
            if now is None:
                continue
            was = self.told.get(key)
            if was is None:
                self.told[key] = {f: c for f, (c, _) in now.items()}
                row = {f: v for f, (_, v) in now.items()}
                if key[0] == "p":
                    row["at"] = _r(self._thing(key)[0].at)
                out.append([key, row])
                continue
            rows = []
            for f, (c, v) in now.items():
                w = was.get(f)
                if c == w:
                    continue
                loose = self._loose(key, f)
                if loose is not None and type(w) in (int, float) and type(c) in (int, float):
                    if self.hosting and abs(c - w) < loose * abs(w) + (0.5 if "." in f else 0.002):
                        continue
                    if not self.hosting:
                        if abs(c - w) > 1e-6:
                            rows.append([f, round(c - w, 5), 1])
                            was[f] = c
                        continue
                rows.append([f, v, 0])
                was[f] = c
            if rows:
                out.append([key, rows])
        return out

    def flush(self):
        """Everything that's changed is told of now."""
        self._gone()
        self._tell(self._changes(self._keys()))
        self.order = []

    def _tell(self, rows):
        for i in range(0, len(rows), 50):
            self.send(["gx", rows[i:i + 50]])

    def _gone(self):
        have = set(self._keys())
        lost = [k for k in self.told if k not in have]
        for k in lost:
            del self.told[k]
        if lost:
            self.send(["gone", lost])

    def _galaxy(self, dt):
        self.turn -= dt
        if self.turn > 0:
            return
        self.turn = TURN
        if not self.order:
            self._gone()
            self.order = self._keys()
            self.many = -(-len(self.order) // ROUND)
        some, self.order = self.order[:self.many], self.order[self.many:]
        self._tell(self._changes(some))
        self.pay_t += TURN
        if self.pay_t > 5.0 and self.owed:
            self.pay_t = 0.0
            for i, n in self.owed.items():
                self.send(["owed", round(n, 2)], to=i)
            self.owed = {}

    def _hear_gx(self, who, m):
        if who and not self.hosting:
            return
        for key, rows in m[1]:
            try:
                if type(rows) is dict:
                    self._new(word(key), rows)
                else:
                    for f, v, how in rows:
                        self._set(word(key), word(f), v, how)
            except NONSENSE:
                pass

    def _new(self, key, d):
        """Something there wasn't."""
        from .universe import FACTIONS, Agent, Place
        u = self.u
        if self._fields(key) is not None:
            for f, v in d.items():
                self._set(key, f, v, 0)
            return
        d = {k: v for k, v in d.items() if k.partition(".")[0] in (AGENT if key[0] == "a" else PLACE)}
        number(d["system"], 0, len(u.systems) - 1)
        if key[0] == "a":
            a = Agent(int(key[1:]), **d)
            if not a.wing or a.faction not in FACTIONS or a.here not in u.places or a.to and a.to not in u.places:
                raise ValueError(key)
            for k in a.wing:
                ds.spec_of(k)
            u.agents[a.id] = a
        elif key[0] == "p":
            split = {k: {f.partition(".")[2]: number(v) for f, v in d.items() if f.startswith(k + ".")} for k in SPLIT}
            d = {k: v for k, v in d.items() if "." not in k}
            if d["owner"] not in FACTIONS and d["owner"]:
                raise ValueError(key)
            p = Place(key[1:], **dict(d, at=three(d["at"]), way=tuple(d["way"]), works=self._works(d["works"], []),
                                      **split))
            u.places[p.id] = p
            if p.id not in u.systems[p.system].places:
                u.systems[p.system].places.append(p.id)
        else:
            return
        self._settled(key)

    def _settled(self, key):
        """Something here is as we've been told, now. (The host tells everybody, so it's as if it never had.)"""
        if self.hosting:
            self.told.pop(key, None)
        else:
            self.told[key] = {f: c for f, (c, _) in self._fields(key).items()}

    def _works(self, some, old):
        mine = f"#{self.me}"
        out = [[word(w[0]), float(number(w[1])), "you" if w[2] == mine else word(w[2])] for w in some]
        for i, w in enumerate(out):  # (how far on they are goes on by itself)
            if i < len(old) and old[i][0] == w[0]:
                w[1] = old[i][1]
        return out

    def _set(self, key, f, v, how):
        """One thing about something is told."""
        u = self.u
        now = self._fields(key)
        if now is None:
            return
        base, _, g = f.partition(".")
        cur, was = now.get(f, (None, None))[0], self.told.get(key, {}).get(f)
        if how == 1:  # (a guest's: so much more or less)
            v = (cur or 0.0) + number(v)
        elif self._loose(key, f) is not None:
            number(v)
            if not self.hosting and type(cur) in (int, float) and type(was) in (int, float):
                self.told[key][f] = v
                v = v + (cur - was)  # (and what you've done since)
        elif not self.hosting and was is not None and cur != was:
            return  # (you've changed it, and they've yet to hear)
        if key in ("*l", "*f"):
            some = u.you.likes if key == "*l" else u.feel
            if f in some:
                some[f] = max(-1.0, min(1.0, float(v)))
        elif key == "*w":
            if f == "wars":
                u.wars[:] = [word(w) for w in v]
            elif f == "capital":
                u.capital.clear()
                u.capital.update({word(k): int(number(i, 0, len(u.systems) - 1)) for k, i in v.items()})
        elif key == "*m":
            if f not in MORE:
                return
            if f == "realm" and v is not None:
                v = dict(v, income=(u.you.more.get("realm") or {}).get("income", 0.0))
            if v is None:
                u.you.more.pop(f, None)
            else:
                u.you.more[f] = v
        else:
            thing, names = self._thing(key)
            if base not in names or f == "at" and key[0] == "p" and thing.kind == "town":
                return
            if g:
                getattr(thing, base)[g] = max(0.0, float(v))
            else:
                self._field(thing, key, f, v)
        if self.hosting:
            self.told.get(key, {}).pop(f, None)
        elif self._loose(key, f) is None:
            self.told[key][f] = self._fields(key)[f][0]
        elif how == 0 and f not in self.told.get(key, {}):
            self.told[key][f] = v

    def _field(self, thing, key, f, v):
        from .universe import FACTIONS
        u, old = self.u, getattr(thing, f)
        if f == "works":
            v = self._works(v, old)
        elif isinstance(old, tuple):
            v = three(v) if f == "at" else tuple(v)
        elif isinstance(old, bool):
            v = bool(v)
        elif isinstance(old, (int, float)):
            v = number(v)
            v = type(old)(v) if isinstance(old, float) else v
        elif type(v) is not type(old):
            raise ValueError(f"{key} {f}: {v!r}")
        if f in ("owner", "faction") and v and v not in FACTIONS or f in ("here", "to") and key[0] == "a" and v and \
                v not in u.places:
            raise ValueError(f"{key} {f}: {v!r}")
        if f == "system":
            number(v, 0, len(u.systems) - 1)
            if key[0] == "p" and v != old:
                if thing.id in u.systems[old].places:
                    u.systems[old].places.remove(thing.id)
                if thing.id not in u.systems[v].places:
                    u.systems[v].places.append(thing.id)
        if f == "bodies":
            v = [dict(b, at=tuple(b["at"]), axis=tuple(b["axis"])) for b in v]
        setattr(thing, f, v)

    def _hear_gone(self, who, m):
        u = self.u
        if who and not self.hosting:
            return
        for key in m[1]:
            if key[:1] == "a":
                a = u.agents.get(int(key[1:]))
                if a is None:
                    continue
                if a.own and u.craft(a.own) is not None:  # (one of yours, and it's been shot down)
                    if who == 0:
                        u.lost(a)
                else:
                    u.agents.pop(a.id)
                    u.live.discard(a.id)
            elif key[:1] == "p" and key[1:] in u.places:
                p = u.places.pop(key[1:])
                if p.id in u.systems[p.system].places:
                    u.systems[p.system].places.remove(p.id)
            if not self.hosting:
                self.told.pop(key, None)

    def _hear_all(self, who, m):
        """Every agent there is, for somebody who's been out of touch."""
        have = {int(i) for i in m[1]}
        for i in [i for i, a in self.u.agents.items() if i not in have and not self.runs(a)]:
            self.u.agents.pop(i)
            self.told.pop(f"a{i}", None)

    def back(self, seat):
        """Somebody (or you) had lost touch: they're told all there is."""
        if self.hosting:
            if seat != self.me:
                self.send(["all", list(self.u.agents)], to=seat)
            self.told, self.order = {}, []
        self.described = {}

    def _hear_news(self, who, m):
        self.u.news.append((self.u.time, word(m[1], 300)))
        del self.u.news[:-120]

    def _hear_owed(self, who, m):
        self.u.you.money = max(0.0, self.u.you.money + number(m[1], -1e7, 1e7))

    def _hear_give(self, who, m):
        n = number(m[1], 1, 1e10)
        self.u.you.money += n
        if self.on_paid is not None:
            self.on_paid(who, n)

    def _hear_word(self, who, m):
        if self.on_word is not None:
            self.on_word(who, word(m[1], 200))

    def sign(self, more):
        """What a Scene is about to be told, the others are told too. (See SIGNS.)"""
        for k in SIGNS:
            v = more.get(k)
            if v is None or type(v) is Told:
                continue
            self.flush()
            self.send(["sign", k, list(v)])

    def _hear_sign(self, who, m):
        k, v, u = m[1], m[2], self.u
        if k not in SIGNS:
            return
        if k == "leapt":
            i, old, to, _ = v
            mine = u.you.place == i
            for c in u.you.ships:
                if c.place == i:
                    c.system = int(number(to, 0, len(u.systems) - 1))
            if mine:
                u.you.system = to
            v = i, old, to, mine
        elif k == "world_leapt":
            h = u.hollow
            if u.you.system == v[0] and h is not None:
                spot = self.scene.ship.body if self.scene is not None else None
                if spot is not None and u.well() is not None and math.dist(self.scene.ship.at, u.well().at) < 3e7:
                    u.you.system = v[1]
        u.you.more[k] = Told(v)

    # ------------------------------------------------------------------ for the Scene
    def begin(self, scene):
        """A Scene has been made."""
        self.scene = scene
        scene.next = self.first + 1 + (self.count << 20)
        self.count += 1

    def _id(self, i):
        """One of our ids, in everybody's words (0 is your own ship)."""
        return FRIEND + self.me if i == 0 else i

    def _ours(self, i):
        return 0 if i == FRIEND + self.me else i

    def about(self):
        """The friends who are out in a ship, in your system: [(how far, their Mover)]."""
        sc = self.scene
        return sorted(((ds.size(sc.rel(m.ship.at)), m) for m in sc.movers.values() if m.friend), key=lambda e: e[0])

    def leads(self):
        """Whether it falls to this program to bring what comes by itself: not when an earlier friend's near."""
        return not any(d < 60000 and m.friend - 1 < self.me for d, m in self.about())

    def before(self, sc, dt):
        """At the beginning of a Scene's step."""
        for f in self.friends.values():
            if f.pose is not None and self.clock() - f.posed > 6.0:
                f.pose = None
        self._galaxy(dt)
        self.who -= dt
        if self.who <= 0:
            self.who = WHO
            self._myself()
        self.tick -= dt
        self.all -= dt
        if self.tick <= 0:
            self.tick = EVERY
            whole = self.all <= 0
            if whole:
                self.all = SLOW
            self._show(sc, whole)
            self._struck()

    def _myself(self):
        u, sc = self.u, self.scene
        self.send(["me", u.you.system, u.you.place, u.ship.name, u.ship.kind, round(sc.hull, 3), round(sc.shield, 3),
                   _r(sc.ship.at)], key="who")

        if not self.hosting and u.beaten() and not u.you.more.get("prized"):  # (the host's has its own)
            u.you.more["prized"] = True
            u._prize()

    def _hear_me(self, who, m):
        f = self.friends[who]
        f.system, f.place = int(number(m[1], 0, len(self.u.systems) - 1)), word(m[2])
        if self.scene is not None:
            here = self.scene.system if f.system == self.scene.system else None
            if here is not None and f.rocks != here:
                self.scene.tell_rocks()
            f.rocks = here
        f.ship, f.kind = word(m[3]), word(m[4])
        f.hull, f.shield, f.at = number(m[5], -1, 9), number(m[6], -1, 9), three(m[7])
        f.heard = True

    # ------------------------------------------------------------------ on foot (procibattle.caravan has the rest)
    def stand(self, place, p, way, clip, speed, what="", pitch=0.0, hp=1.0, flags=1, ship=(), vel=(0.0, 0.0, 0.0)):
        """Where you are on foot, for your friends: call it about ten times a second. place: the same words for the
        same ground, deck or rooms in every program; p and way: a place there, and where you face."""
        self.send(["g", place, "me", round(self.clock(), 3), _r(p, 3), _r(way, 3), clip, round(speed, 2), what,
                   round(pitch, 2), round(max(-1.0, min(9.0, hp)), 3), flags, _r(ship, 9), _r(vel, 2)], key="pose")

    def looks(self, look):
        """What you look like: words, for whoever draws you."""
        if look != self.look:
            self.look = dict(look)
            self.send(["look", self.look], key="look")

    def _hear_look(self, who, m):
        self.friends[who].look = {word(k): v if type(v) in (int, float, bool) else word(v) for k, v in m[1].items()}

    def _hear_g(self, who, m):
        if m[2] != "me":
            if self.land is not None and self.land.place == m[1]:
                self.land.hear(who, m)
            return
        what, f = m[8], self.friends[who]
        if type(what) is list:
            mechs.spec(what[0], what[1])
            what = [what[0], what[1], dict(what[2]), list(what[3]), int(number(what[4], 0, 99)),
                    number(what[5], -9, 9), number(what[6]), word(what[7])]
        else:
            what = word(what)
        f.pose = dict(place=word(m[1], 200), t=min(number(m[3]), self.clock()), p=three(m[4]), way=three(m[5]),
                      clip=word(m[6]), speed=number(m[7], 0, 1e4), what=what, pitch=number(m[9], -9, 9),
                      hp=number(m[10], -9, 9), flags=int(number(m[11], 0, 255)), ship=three(m[12]) if m[12] else (),
                      vel=three(m[13]))
        f.posed = self.clock()

    def off_ground(self):
        """You've left the ground (an Outland's let go of)."""
        if self.land is not None:
            self.land.leave()
            self.land = None
        self.sit()

    def sit(self):
        """You're not on foot any more."""
        self.send(["sat"], key="pose")

    def _hear_sat(self, who, m):
        self.friends[who].pose = None

    def about_here(self, place):
        """The friends who are on foot in a place."""
        return [f for f in self.friends.values() if f.pose is not None and f.pose["place"] == place]

    # ------------------------------------------------------------------ what's flown here, told to the others
    def _kept(self, m):
        """Whether a mover goes where its captain goes, and nobody else can have it."""
        return bool(m.craft or m.friend or m.host == 0 or m.host >= FRIEND or
                    (o := self.scene.movers.get(m.host)) is not None and o.craft)

    def _describe(self, m):
        """[what changes seldom about a mover]."""
        sc, s = self.scene, m.spec
        c = self.u.craft(m.craft)
        style, seed = (c.style, c.paint) if c is not None else (m.style, m.seed)
        return [m.kind, m.side, m.name, m.agent, m.part, m.lead, style, seed,
                [round(s[k], 1) for k in ("hull", "shield", "fast")], self._id(m.host) if m.host >= 0 else -1,
                m.drone, m.fort, m.into, int(m.angry) | int(m.law) << 1 | int(self._kept(m)) << 2 | int(
                    m.ghost > 0) << 3 | int(m.empty > 0) << 4, round(m.hurts, 3), int(sc.style_of(m) is not None)]

    def _myship(self):
        c, s = self.u.ship, self.scene.ship
        return [s.kind, "you", c.name, 0, 0, 0, c.style, c.paint,
                [round(s.spec["hull"], 1), round(s.spec["shield"], 1), round(s.spec["fast"], 1)], -1, "", "", "", 4,
                round(c.hurts, 3), 1]

    @staticmethod
    def _mark(d):
        return hash(json.dumps(d)) & 0xfffff

    def _show(self, sc, whole):
        """Where everything that's flown here is, for those it's near to."""
        mine = [m for m in sc.movers.values() if m.whose < 0]
        if whole:
            self.send(["ids", sc.system, [] if sc.docked else [m.id for m in mine], int(not sc.docked),
                       [] if sc.docked else [m.agent for m in mine if m.agent]], key="ids")
        here = [m for m in sc.movers.values() if m.friend]
        if sc.docked or not any(f.system == sc.system for f in self.friends.values()):
            return
        gone, self.flown = self.flown - {m.id for m in mine}, {m.id for m in mine}
        if gone:
            self.send(["off", list(gone)])
        rows, new = [], []
        beam = round(sc.beam, 1) if sc.beam else 0
        s = sc.ship
        for m in [None, *mine]:
            if m is not None:
                if not here:
                    break
                far = min(math.dist(o.ship.at, m.ship.at) for o in here)
                if far > SIGHT or far > NEAR and not whole:
                    continue
                s, beam = m.ship, 0
                if m.beam:
                    beam = round(ds.size(ds.sub(m.beam, m.last)), 1)
                i, hull, shield = m.id, m.hull / m.spec["hull"], m.shield / max(1.0, m.spec["shield"])
                mode = int(m.mode == "fight") | int(s.landed) << 1 | int(m.out > 0) << 2
                desc, quarry = self._describe(m), self._id(m.quarry) if m.quarry >= 0 else -1
            else:
                i, hull, shield, desc, quarry = FRIEND + self.me, sc.hull, sc.shield, self._myship(), -1
                mode = int(s.landed) << 1
            v = self._mark(desc)
            if self.described.get(i) != v:
                self.described[i] = v
                new.append([i, v, *desc])
            rows.append([i, v, *_r(s.at), *_r(s.vel, 2), *_r(s.q, 4), round(s.stride, 1), round(hull, 3),
                         round(shield, 3), mode, quarry, beam])
        if new:
            for k in range(0, len(new), 60):
                self.send(["what", new[k:k + 60]])
        t = round(self.clock(), 3)
        for k in range(0, len(rows), 60):
            self.send(["mv", sc.system, t, rows[k:k + 60]], key=f"mv{'w' if whole else ''}{k}")
        self._shots(sc, here, t)

    def _shots(self, sc, here, t):
        rows = []
        close = any(ds.size(sc.rel(o.ship.at)) < 30000 for o in here)
        for b in sc.shots:
            if b.told or b.sham:
                continue
            b.told = True
            if not close or len(rows) >= MOST:
                continue
            special = b.aim >= 0 or b.mine
            if special:
                self.keys += 1
                b.key = self.first + self.keys
            rows.append([self._id(b.by) if b.by >= 0 else b.by, _r(sc.space.move(sc.ship.at, b.at)), _r(b.vel),
                         round(b.left, 2), b.side, b.big, self._id(b.aim) if b.aim >= 0 else b.aim, b.speed, b.paint,
                         int(b.mine), b.key if special else 0])
        if rows:
            self.send(["shots", sc.system, t, rows])

    def after(self, sc):
        """At the end of a Scene's step: what was to be seen of it, for the others."""
        rows = []
        for e in sc.events[sc.shown:]:
            where = SEEN.get(e[0]) if type(e) is not Told else None
            if where is None or any(e[k] is None for k in where) or len(rows) > 24:
                continue
            e = list(e)
            for k in where:
                e[k] = _r(sc.space.move(sc.ship.at, e[k]))
            rows.append([v if type(v) in (int, float, str, list, bool, type(None)) else list(v) if type(v) is tuple
                         else str(v) for v in e])
        sc.shown = len(sc.events)
        if rows and self.about():
            self.send(["seen", sc.system, rows])

    def _hear_seen(self, who, m):
        sc = self.scene
        if sc is None or m[1] != self.scene.system or sc.docked:
            return
        for e in m[2][:40]:
            for k in SEEN[e[0]]:
                e[k] = sc.rel(three(e[k]))
            if ds.size(e[1]) < SIGHT:
                sc.events.append(Told(e))

    def put(self, what, *row):
        """Something's adrift: a pod or a wreck."""
        if any(f.system == self.scene.system for f in self.friends.values()):
            self.send([what, self.scene.system, *row])

    def _hear_pod(self, who, m):
        from .skirmish import GOODS, Pod
        sc = self.scene
        if sc is not None and m[1] == self.scene.system and not sc.docked and m[5] in GOODS:
            sc.pods.append(Pod(int(m[2]), three(m[3]), three(m[4]), m[5], number(m[6], 0, 1e5)))

    def _hear_hulk(self, who, m):
        sc = self.scene
        if sc is not None and m[1] == self.scene.system and not sc.docked:
            ds.spec_of(m[5])
            sc.hulks = (sc.hulks + [Hulk(int(m[2]), three(m[3]), three(m[4]), m[5], word(m[6]), int(m[7]),
                                         number(m[8], 0, 1e5))])[-14:]

    def _hear_dig(self, who, m):
        """Somebody's dug into a rock."""
        if self.scene is not None and m[1] == self.scene.system and len(m[2]) == 5:
            self.scene._told_dig([word(m[2][0])] + [int(v) for v in m[2][1:]], number(m[3], -99, 99),
                                 [number(v, -1e3, 1e3) for v in m[4:]])

    def _hear_dug(self, who, m):
        """What had been dug before you came."""
        if self.scene is not None and m[1] == self.scene.system and len(m[2]) == 5:
            self.scene._told_dig([word(m[2][0])] + [int(v) for v in m[2][1:]], number(m[3], -99, 99),
                                 *[[number(v, -1e3, 1e3) for v in g] for g in m[4][:1000]])

    def _hear_base(self, who, m):
        """Somebody's built on a rock."""
        from .joinery import JoineryError
        if self.scene is not None and m[1] == self.scene.system and len(m[2]) == 5:
            try:
                self.scene.hear_base([word(m[2][0])] + [int(v) for v in m[2][1:]], number(m[3], -99, 99), int(m[4]),
                                     int(m[5]), m[6], m[7], self.friends[who].name)
            except (AttributeError, JoineryError):
                pass

    def _hear_took(self, who, m):
        """Somebody has picked up what was adrift."""
        sc = self.scene
        if sc is not None:
            sc.pods = [p for p in sc.pods if p.id != m[2]]
            sc.hulks = [h for h in sc.hulks if h.id != m[2]]

    # ------------------------------------------------------------------ what's flown elsewhere, shown here
    def _hear_ids(self, who, m):
        f, sc = self.friends[who], self.scene
        f.agents = {int(i) for i in m[4]}
        self.elsewhere = set().union(*(o.agents for o in self.friends.values()))
        f.ids = {int(i) for i in m[2]}
        if sc is None:
            return
        here = m[1] == self.scene.system
        for o in [o for o in sc.movers.values() if o.whose == who]:
            if not here or o.id not in f.ids and not o.friend or o.friend and not m[3]:
                self._lose(o)
        for o in [o for o in sc.movers.values() if o.whose < 0 and o.agent in f.agents]:
            if who < self.me:  # (both of you brought it: the earlier has it)
                self._lose(o)

    def _hear_off(self, who, m):
        for i in m[1]:
            o = self.scene.movers.get(i) if self.scene is not None else None
            if o is not None and o.whose == who:
                self._lose(o)

    def _lose(self, m):
        sc = self.scene
        sc.movers.pop(m.id, None)
        if m.agent:
            set.discard(self.u.live, m.agent)
        if sc.target == m.id:
            sc.target = None

    def _hear_what(self, who, m):
        from .universe import FACTIONS
        sc = self.scene
        if sc is None or sc.docked:
            return
        for row in m[1]:
            i, v, kind, side, name, agent, part, lead, style, seed, spec, host, drone, fort, into, flags, hurts, _ = row
            old = sc.movers.get(i)
            friend = i == FRIEND + who
            if old is not None and old.whose < 0 or side != "you" and side not in FACTIONS or i >= FRIEND and \
                    not friend or fort and fort not in self.u.places:
                continue
            ds.spec_of(word(kind))
            if style:
                word(style)
            if old is None or old.kind != kind:
                at = old.ship.at if old is not None else (0.0, 0.0, 0.0)
                was, sc.next = sc.next, int(number(i, 1))
                # (it isn't anywhere till we're told where: see _hear_mv)
                has = dict(zip(("hull", "shield", "fast"), map(number, spec)))
                n = sc._mover(kind, side, at, None, "", changes=has)
                sc.next = was
                n.whose, n.friend, n.mark = who, who + 1 if friend else 0, 0
                n.ship.at = at if old is not None else None
            else:
                n = old
                n.spec.update(zip(("hull", "shield", "fast"), map(number, spec)))
            n.whose, n.mark, n.side, n.name = who, v, side, word(name)
            n.agent, n.part, n.lead, n.style, n.seed = int(agent), int(part), int(lead), style, int(seed)
            n.host, n.drone, n.fort, n.into = int(host), word(drone), word(fort), word(into)
            n.angry, n.law, n.kept = bool(flags & 1), bool(flags & 2), bool(flags & 4)
            n.ghost, n.empty = float(bool(flags & 8)) * 1e9, float(bool(flags & 16)) * 1e9
            n.hurts = number(hurts, 0, 99)
            if n.ship.at is None:
                self.asked.pop(i, None)
                sc.movers.pop(i)
                self.waiting[i] = n

    def _hear_mv(self, who, m):
        sc = self.scene
        if sc is None or m[1] != self.scene.system or sc.docked:
            return
        now, ask = self.clock(), []
        late = max(0.0, min(0.6, now - number(m[2])))
        self.friends[who].system = m[1]
        for row in m[3]:
            i, v = row[0], row[1]
            o = sc.movers.get(i) or self.waiting.get(i)
            if o is not None and o.whose < 0:
                continue
            if o is None or o.mark != v:
                if self.asked.get(i, -9.0) < now - 0.5:
                    self.asked[i] = now
                    ask.append(i)
                if o is None:
                    continue
            for x in row[2:16]:
                number(x)
            at, vel, q = tuple(row[2:5]), tuple(row[5:8]), ds.qunit(tuple(row[8:12]))
            s = o.ship
            s.vel, s.stride, s.landed = vel, row[12], bool(row[15] & 2)
            o.whose, o.turned = who, q
            if not o.fort:
                at = sc.space.move(at, ds.mul(ds.add(vel, ds.qturn(q, (0.0, 0.0, 1.0)), row[12]), late))
            if i in self.waiting:
                del self.waiting[i]
                far = math.dist(at, sc.ship.at)
                if far > SIGHT * 1.5 and not o.friend:
                    continue
                s.at, s.q = at, q
                sc.movers[i] = o
                o.off = (0.0, 0.0, 0.0)
            else:
                off = sc.space.look(s.at, at)
                if ds.size(off) > 300.0 + 0.4 * (ds.size(vel) + abs(row[12])):
                    s.at, s.q, off = at, q, (0.0, 0.0, 0.0)
                o.off = off
            s.sense()
            o.hull, o.shield = number(row[13], -9, 9) * o.spec["hull"], number(row[14], -9, 9) * o.spec["shield"]
            o.mode = "empty" if o.empty else "fight" if row[15] & 1 else "go"
            o.out = 1.0 if row[15] & 4 else 0.0
            o.quarry, o.reach = self._ours(int(row[16])), number(row[17])
            o.last = sc.rel(s.at)
        if ask:
            self.send(["who", ask], to=who)

    def _hear_who(self, who, m):
        sc = self.scene
        rows = []
        for i in m[1][:100]:
            o = sc.movers.get(i)
            mine = o is not None and o.whose < 0
            d = self._myship() if i == FRIEND + self.me else self._describe(o) if mine else None
            if d is not None:
                rows.append([i, self._mark(d), *d])
        if rows:
            self.send(["what", rows], to=who)

    def fly(self, m, dt):
        """A ship that's flown elsewhere goes on as it was going, and a little to where it's said to be."""
        s, k = m.ship, min(1.0, dt * 9)
        if not m.fort and not s.landed:
            s.at = self.scene.space.move(s.at, ds.add(ds.mul(s.moving, dt), m.off, k))
        elif not m.fort:
            s.at = self.scene.space.move(s.at, ds.mul(m.off, k))
        m.off = ds.mul(m.off, 1 - k)
        a, b = s.q, m.turned
        side = 1.0 if sum(x * y for x, y in zip(a, b)) >= 0 else -1.0
        s.q = ds.qunit(tuple(x + (y * side - x) * min(1.0, dt * 10) for x, y in zip(a, b)))
        s.sense()
        m.last = self.scene.rel(s.at)
        m.beam = ds.add(m.last, s.ahead, m.reach) if m.reach else None
        m.calm += dt

    def _hear_shots(self, who, m):
        from .skirmish import Shot
        sc = self.scene
        if sc is None or sc.docked or m[1] != self.scene.system:
            return
        late, loud = max(0.0, min(0.6, self.clock() - number(m[2]))), set()
        for by, at, vel, left, side, big, aim, speed, paint, mine, key in m[3][:MOST]:
            vel = three(vel)
            p = ds.add(sc.rel(three(at)), vel, late)
            if ds.size(p) > 40000:
                continue
            b = Shot(p, vel, number(left, 0, 1000), 0.0, word(side), int(by), number(big, 0, 20), self._ours(int(aim)),
                     number(speed, 0, 1e5), word(paint), bool(mine), sham=True, key=int(key), told=True)
            b.whose = who
            sc.shots.append(b)
            o = sc.movers.get(by)
            if by not in loud and o is not None and len(loud) < 6:
                loud.add(by)
                sc.events.append(Told(("missile", p, by) if b.aim >= 0 else ("mine", p, by) if mine else
                                      ("fire", o.last, o.spec["size"], by)))
            if b.aim == 0:
                sc.events.append(Told(("locked", by)))

    def burst(self, b):
        """You've shot down a missile that isn't yours."""
        if b.key:
            self.send(["burst", b.key], to=b.whose)

    def _hear_burst(self, who, m):
        sc = self.scene
        for b in [b for b in sc.shots if b.key == m[1] and not b.sham]:
            sc._burst(b)

    # ------------------------------------------------------------------ who's hit
    def hit(self, m, n, side, by):
        """A ship that's flown elsewhere is hit by a shot of ours."""
        e = self.hits.setdefault((m.whose, m.id, side, by), [0.0])
        e[0] += n

    def _struck(self):
        some, self.hits = self.hits, {}
        for (seat, i, side, by), (n, ) in some.items():
            self.send(["hit", i, round(n, 2), side, self._id(by) if by >= 0 else by], to=seat)

    def _hear_hit(self, who, m):
        sc = self.scene
        if sc is None:
            return
        i, n, side, by = self._ours(int(m[1])), number(m[2], 0, 1e7), word(m[3]), int(m[4])
        if i == 0:
            if side == "you" and not self.duel:
                return
            sc.hurt_you(n, by=by)
            return
        o = sc.movers.get(i)
        if o is None or o.whose >= 0:
            return
        sc.credit = who if side == "you" else None
        try:
            sc.hurt(o, n, side, by)
        finally:
            sc.credit = None

    def won(self, seat, faction, kind, mark):
        """The kill's a friend's."""
        self.send(["won", faction, kind, mark], to=seat)

    def _hear_won(self, who, m):
        from .universe import FACTIONS
        faction, kind, mark = word(m[1]), word(m[2]), word(m[3])
        if faction not in FACTIONS:
            return
        for j in self.u.shot(faction, kind):
            self.scene.events.append(("paid", j["title"], j["pay"]))
        self.scene.events.append(("won", kind))
        if mark:
            self.marked(mark)

    def marked(self, name):
        """Somebody who was wanted is dead: whoever has the job is paid."""
        self.u.note("mark", name)
        self.send(["mark", name])

    def _hear_mark(self, who, m):
        self.u.note("mark", word(m[1]))

    # ------------------------------------------------------------------ from one to another
    def hand(self, m):
        """You're letting go of a mover: a friend who's near has it from now on. Whether there was one."""
        sc = self.scene
        if self._kept(m) or m.whose >= 0 or m.ghost or m.fort:
            return False
        near = [(math.dist(o.ship.at, m.ship.at), o.whose) for o in sc.movers.values() if o.friend]
        far, seat = min(near, default=(1e18, -1))
        if far > SIGHT * 0.9:
            return False
        d, s = self._describe(m), m.ship
        self.send(["yours", sc.system, [m.id, self._mark(d), *d],
                   [m.id, self._mark(d), *_r(s.at), *_r(s.vel, 2), *_r(s.q, 4), round(s.stride, 1),
                    round(m.hull / m.spec["hull"], 3), round(m.shield / max(1.0, m.spec["shield"]), 3),
                    int(m.mode == "fight"), self._id(m.quarry) if m.quarry >= 0 else -1, 0], round(self.clock(), 3)],
                  to=seat)
        self.friends[seat].agents.add(m.agent)
        self.elsewhere.add(m.agent)
        return True

    def hand_all(self):
        """You're away (docked, or through a gate): all you flew is somebody else's, or nobody's."""
        sc = self.scene
        for m in [m for m in sc.movers.values() if m.whose < 0]:
            if self.hand(m):
                self._lose(m)
        for m in [m for m in sc.movers.values() if m.whose >= 0]:
            self._lose(m)
        self._struck()

    def _hear_yours(self, who, m):
        sc = self.scene
        if sc is None or sc.docked or m[1] != self.scene.system:
            return
        self._hear_what(who, [0, [m[2]]])
        self._hear_mv(who, [0, m[1], m[4], [m[3]]])
        o = sc.movers.get(m[2][0])
        if o is not None:
            self.adopt(o)

    def take(self, m):
        """You need a mover for yourself (to board her, or take her): whether you have it now."""
        if m.whose < 0:
            return True
        if m.kept:
            return False
        self.send(["mine", m.id], to=m.whose)
        self.adopt(m)
        return True

    def _hear_mine(self, who, m):
        o = self.scene.movers.get(m[1])
        if o is not None and o.whose < 0 and not self._kept(o):
            o.whose, o.mark, o.turned, o.off, o.reach = who, 0, o.ship.q, (0.0, 0.0, 0.0), 0.0
            self.described.pop(o.id, None)
            set.discard(self.u.live, o.agent)
            self.friends[who].agents.add(o.agent)
            self.elsewhere.add(o.agent)

    def adopt(self, m):
        """A mover that was flown elsewhere is flown here from now on."""
        sc, u = self.scene, self.u
        if m.whose in self.friends:
            self.friends[m.whose].agents.discard(m.agent)
        self.elsewhere = set().union(*(o.agents for o in self.friends.values())) if self.friends else set()
        m.whose, m.think = -1, 0.0
        m.ghost = 0.0
        m.empty = min(m.empty, 1200.0)
        a = u.agents.get(m.agent)
        if m.empty:
            m.mode = "empty"
            return
        if m.lead and m.lead not in sc.movers:
            m.lead = 0
        if a is not None:
            u.live.add(a.id)
            if not m.lead and m.mode != "fight":
                sc._errand(m, a)
        if m.mode != "fight":
            m.mode = "follow" if m.lead else m.mode if a is not None else "loop" if m.into[:1] == "+" else "park"
            m.goal = m.goal or m.ship.at

    def left(self, seat):
        """Somebody has gone for good."""
        f, sc = self.friends.pop(seat, None), self.scene
        if f is None:
            return
        self.seats = [i for i in self.seats if i != seat]
        self.elsewhere = set().union(*(o.agents for o in self.friends.values())) if self.friends else set()
        if self.hosting:  # (their own ships that were about by themselves go with them)
            for a in [a for a in self.u.agents.values() if a.own and self.u.craft(a.own) is None and
                      seat == (a.own // OWN) % 8]:
                self.u.agents.pop(a.id)
        if sc is None:
            return
        first = not any(m.friend and m.friend - 1 < self.me and m.whose != seat for m in sc.movers.values())
        for m in [m for m in sc.movers.values() if m.whose == seat]:
            if m.friend or m.kept or not first:
                self._lose(m)
            else:
                self.adopt(m)

    # ------------------------------------------------------------------ hearing
    def hear(self, who, m):
        """Something a friend's Convoy sent. Nonsense is passed over: whether it wasn't."""
        try:
            if who not in self.friends or m[0] not in HEARD:
                return False
            getattr(self, "_hear_" + m[0])(who, m)
        except NONSENSE:
            return False
        return True


HEARD = {n[6:] for n in vars(Convoy) if n.startswith("_hear_")}

__all__ = ["Convoy", "Friend", "Live", "Told", "FRIEND"]
