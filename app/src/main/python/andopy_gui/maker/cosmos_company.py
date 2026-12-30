"""Friends in one galaxy, for a space game (maker/cosmos_play.Voyages, over maker/together.py): what procibattle.convoy
and procibattle.caravan leave to a game. game.mates is a Company, or None while you're alone; so is its Voyage's.

    who's there      the lobby's people, in the order they sit: the first is the host, whose program runs the galaxy
    the time         is everybody's: menus and books don't stop it, and nobody can sleep it away
    the goal         together: what all of you have done counts as one, and a story is everybody's, each paid for every
                     step. Or a race: each for themselves, and the first to get there has won (where the goal's one
                     that everybody has a count of their own of, in RACES)
    on your feet     friends are drawn where they are: the ground is procibattle.caravan's to share, and decks and rooms
                     are here
    what's kept      the host's program keeps the galaxy, and each friend's part in it under their name; "go on" in the
                     lobby takes it up again, with whoever's there. It can begin as the host's own galaxy, too, and with
                     what each has in theirs: ships, crews, money, what they've learnt (BRINGS). Everybody's own game
                     stays as it was

All that comes from the others is checked, and what's wrong is passed over.
"""
import base64
import json
import math
import zlib

import numpy as np

from andopy_gui import friends, hud, imgui, presence, saves, vr
from andopy_gui.maker import cosmos, cosmos_tale, together
from andopy_gui.maker.together import number
from procibattle import convoy, cybernetics
from procibattle import deepspace as ds
from procibattle import universe as U
from procibattle.hifi import hulls, people

RACES = ("story", "money", "jobs", "kills", "species", "landmarks", "ships", "races", "pets")
SUMS = tuple(k for k in RACES if k != "story")  # (the other goals are everybody's as they are: stations, systems)
WAYS = {"together": "All of you together", "race": "A race: the first to do it wins"}
WORDS = ("Come to me", "Follow me", "Wait for me", "I need help!", "On my way", "Well done!", "Thank you", "No")
MOST = 230000  # letters a galaxy may be, packed (a message has at most 256 KB)
WHOLE = 12_000_000  # ...and unpacked
POSES, TELLS, MINE, KEEP = 0.1, 0.5, 45.0, 60.0  # seconds between telling where you stand, how it goes, and keeping it


def pack(d):
    return base64.b64encode(zlib.compress(json.dumps(d, separators=(",", ":")).encode(), 6)).decode()


def unpack(text):
    """What pack() made, or ValueError."""
    if type(text) is not str or len(text) > MOST:
        raise ValueError("that isn't a galaxy")
    try:
        z = zlib.decompressobj()
        out = z.decompress(base64.b64decode(text, validate=True), WHOLE)
        if z.unconsumed_tail or not z.eof:
            raise ValueError("too long")
        return json.loads(out)
    except zlib.error as e:
        raise ValueError(str(e)) from None


def words(v, long=400):
    if type(v) is not str:
        raise ValueError(f"{v!r} isn't words")
    return v[:long]


def slot_for(game):
    """Where a host keeps the last voyage with friends, or None (a game that keeps nothing)."""
    return saves.Slot(game.slot.name + "-friends") if game.slot is not None else None


# ------------------------------------------------------------------------------------------------ a galaxy that was kept
def whose(d, seat):
    """A kept galaxy (a Universe's to_dict()) as somebody's own program has it: works that are theirs are "you"'s,
    and the others' are "#0", "#1"... In what's kept they're all by number."""
    for p in d["places"]:
        for w in p["works"]:
            w[2] = "you" if w[2] == f"#{seat}" else w[2]
    return d


def numbered(d, order):
    """A Universe's to_dict() with every work of a friend's under its number: order says which, {seat: number}."""
    for p in d["places"]:
        for w in p["works"]:
            if w[2] == "you":
                w[2] = f"#{order.get(0, 0)}"
            elif w[2][:1] == "#":
                w[2] = f"#{order.get(int(w[2][1:]), int(w[2][1:]))}"
    return d


def dealt(kept, names):
    """(the host) What's sent round of a kept voyage: {"u", "yous": {seat: its part}, "session", "roll"}. names: who's
    there, in the order they sit. roll: everybody who was ever in it, by the number their works go by."""
    roll = list(names) + [n for n in kept["roll"] if n not in names]
    d = json.loads(json.dumps(kept["u"]))
    for p in d["places"]:
        for w in p["works"]:
            if w[2][:1] == "#":
                k = int(w[2][1:])
                w[2] = f"#{roll.index(kept['roll'][k])}" if k < len(kept["roll"]) else ""
    return {"u": pack(d), "session": kept["session"] + 1, "roll": roll,
            "yous": {str(i): kept["yous"][n] for i, n in enumerate(names) if n in kept["yous"]}}


def universe(got, seat, spec, peoples):
    """The Universe of a kept voyage for whoever sits there, and whether they're new to it. Raises for nonsense."""
    d = whose(unpack(got["u"]), seat)
    mine = got["yous"].get(str(seat))
    if mine is not None:
        d["you"] = unpack(mine)
    else:  # (somebody new begins as everybody does, in a galaxy that has gone on)
        fresh = cosmos.make(spec, peoples).to_dict()["you"]
        fresh["likes"] = dict(d["you"]["likes"])
        fresh["more"] = dict(fresh["more"], **{k: d["you"]["more"][k] for k in convoy.MORE if k in d["you"]["more"]})
        d["you"] = fresh
    if d["seed"] != int(spec["seed"]):
        raise ValueError("another galaxy")
    return U.Universe.from_dict(d), mine is None


BRINGS = ("name", "money", "found", "tally", "pack", "looks", "designs", "lore", "tech")     # of a You
SHIP = ("id", "kind", "style", "name", "hull", "cargo", "fit", "paint", "missiles", "drones", "crew", "wing", "aboard",
        "home", "prize", "worn", "dock", "lent")                # of a Craft: what she is, not where she is


def brings(you):
    """What somebody has of their own (a You, as asdict() has it) that they can take to a friend's galaxy: not where
    they are, what they own there or have agreed to."""
    out = {k: you[k] for k in BRINGS}
    ships = [c for c in you["ships"] if not c["hired"] and c["kind"] != "prometheus"]
    ids = {c["id"] for c in ships}
    if not ids:
        return None
    out["ships"] = [{k: c[k] for k in SHIP} for c in ships]
    for c in out["ships"]:
        c["aboard"], c["home"] = (c[k] if c[k] in ids else 0 for k in ("aboard", "home"))
    out["ship"] = you["ship"] if you["ship"] in ids else ships[0]["id"]
    if "cyber" in you["more"]:
        out["cyber"] = {k: v for k, v in you["more"]["cyber"].items()
                        if k not in cybernetics.SETTINGS and k not in ("sold", "heard")}
    return out


def brought(mine, fresh):
    """A You (as asdict() has it) that begins as fresh does, with what somebody brings. Raises for nonsense."""
    you = json.loads(json.dumps(fresh))
    if type(mine) is not dict or not 0 < len(mine["ships"]) <= 60:
        raise ValueError("no ships")
    for k in BRINGS:
        if type(mine[k]) is not type(you[k]) and k not in ("money", "lore"):
            raise ValueError(f"no such {k}")
        you[k] = mine[k]
    you["name"], you["money"], you["lore"] = (words(you["name"], 40), float(number(you["money"], 0, 1e12)),
                                              float(number(you["lore"], 0, 1e12)))
    begun = you["ships"][0]
    ids = [number(c["id"], 1, convoy.OWN - 1, True) for c in mine["ships"]]
    if len(set(ids)) != len(ids) or mine["ship"] not in ids:
        raise ValueError("ships that are each other")
    ships = []
    for c in mine["ships"]:
        if set(c) != set(SHIP) or type(c["kind"]) is not str or c["kind"] not in U.SHIPS:
            raise ValueError("no such ship")
        ships.append(dict(begun, **c))
    you["ships"], you["ship"] = ships, mine["ship"]
    if type(mine.get("cyber")) is dict:
        you["more"]["cyber"] = dict(you["more"].get("cyber") or {}, **{
            k: v for k, v in mine["cyber"].items() if k not in cybernetics.SETTINGS})
    return you


class Followed(cosmos_tale.Tale):
    """A story the host's program tells: it goes on when that says so."""

    def begin(self, game, start="pilot"):
        self.state(game.u)["start"] = start

    def step(self, game):
        return False


class Company:
    """See the module doc. deal: what was settled in the lobby (way, duel, session...)."""

    def __init__(self, game, deal):
        self.game, self.party, self.helm = game, game.party, game.helm
        self.order = self.party.order_of
        self.me = self.order.index(self.party.me)
        self.hosting = self.me == 0
        self.race, self.duel = deal["way"] == "race", bool(deal["duel"])
        self.session = deal["session"]
        self.roll = list(deal.get("roll") or [self.party.names[i] for i in self.order])
        self.c = None
        self.sunk = set()  # whose ships stand on the bottom of a sea
        self.got, self.down, self.shown, self.yous = {}, {}, {}, dict(deal.get("yous") or {})
        self.first, self.over = None, None  # who was there first, and how it ended ("won", "lost")
        self.seen, self.showed = {}, False  # {seat: the head and hands of whoever's in a headset}; and yours were told
        self.pose_t = self.tell_t = self.mine_t = self.hands_t = 0.0
        self.keep_t, self.said, self.told_t, self.standing, self.began = 0.0, "", 0.0, "", 0.0
        self.sum, self.picked = 1000, None
        self.slot = slot_for(game) if self.hosting else None
        kept = game.kept_together() if self.hosting and "u" in deal else None  # (whoever isn't there this time)
        self.absent = {n: v for n, v in kept["yous"].items() if n not in self.party.names.values()} if kept else {}

    # ------------------------------------------------------------------ who
    def begin(self, u, new=True):
        """Before there's a Scene: this Universe is everybody's."""
        self.u, self.began = u, u.you.more.get("played", 0.0)
        if new:  # (or you'd all have the one face)
            u.you.looks["seed"] = u.you.looks.get("seed", 1) + self.me
        self.c = convoy.Convoy(u, self.me, range(len(self.order)), {k: self.party.names[i] for k, i in enumerate(
            self.order)}, self._send, lambda: max(0.0, self.party.time()), duel=self.duel, session=self.session)
        self.c.on_paid, self.c.on_word = self._paid, self._word
        for seat, i in enumerate(self.order):
            if seat != self.me and i not in self.party.here:
                self.c.left(seat)

    @property
    def friends(self):
        return self.c.friends if self.c is not None else {}

    def name(self, seat):
        return self.party.names[self.order[seat]]

    def colour(self, seat):
        """Somebody's, 0 to 255."""
        return tuple(int(255 * v) for v in self.party.colour(self.order[seat]))

    def _send(self, msg, to=None, key=None):
        self.party.say({"c": msg}, to=None if to is None else self.order[to], key=key)

    def tell(self, *msg, to=None, key=None):
        self.party.say({"x": list(msg)}, to=None if to is None else self.order[to], key=key and "x" + key)

    # ------------------------------------------------------------------ hearing
    def heard(self, who, msg):
        """Something somebody's program said."""
        seat = self.order.index(who)
        if self.c is None or seat not in self.friends:
            return
        if "c" in msg:
            self.c.hear(seat, msg["c"])
            self._decent(self.friends[seat])
        elif "x" in msg and type(msg["x"][0]) is str:
            does = getattr(self, "_hear_" + msg["x"][0], None)
            if does is not None:
                does(seat, *msg["x"][1:])

    @staticmethod
    def _decent(f):
        """Only looks and ships that there are, for whoever draws them."""
        look = f.look
        if look:
            if look.get("people") not in people.PEOPLES + people.MADE:
                look["people"] = "human"
            if look.get("role") not in people.ROLES:
                look["role"] = "pilot"
            for k, other in (("seed", f.seat + 1), ("paint", 0)):
                if type(look.get(k)) is not int or not 0 <= look[k] < 1 << 31:
                    look[k] = other
            if look.get("style") not in hulls.STYLES:
                look["style"] = "league"
            look["make"] = str(look.get("make", ""))
        if f.kind not in ds.CLASSES:
            f.kind = ""

    def left(self, who):
        seat = self.order.index(who)
        if self.c is not None:
            self.c.left(seat)
        self.down.pop(seat, None)
        self.shown.pop(seat, None)
        self.seen.pop(seat, None)

    def back(self, who):
        """Somebody had lost touch (or you had): what they missed."""
        if self.c is not None:
            self.c.back(self.order.index(who))
            self.said, self.told_t = "", 0.0

    def late(self):
        """The others had begun without you: they tell you all there is."""
        self.tell("late")

    def _hear_late(self, seat):
        self.back(self.order[seat])

    def _paid(self, seat, n):
        from andopy_gui.maker.cosmos_game import credits
        self.helm.note(f"{self.name(seat)} gives you {credits(n)} credits")
        self.helm.sound("coin", 0.4)

    def _word(self, seat, text):
        self.helm.said(self.name(seat), text)
        self.helm.sound("chirp", 0.3)

    # ------------------------------------------------------------------ every frame
    def step(self, dt):
        helm, c, u = self.helm, self.c, self.u
        u.you.more["played"] = self.began + max(0.0, self.party.time())
        land = helm.land
        on = helm.mode == "foot" and land is not None and land.shared is not None
        if on:
            c.land = land.shared
        elif c.land is not None:
            c.off_ground()
            self.standing = ""
        self.pose_t -= dt
        if self.pose_t <= 0:
            self.pose_t = POSES
            self._stand(on)
        self._figures(dt)
        self._hands(dt)
        self.tell_t -= dt
        if self.tell_t <= 0:
            self.tell_t = TELLS
            look = dict(helm.looks(), style=u.ship.style, paint=u.ship.paint)
            c.looks({k: v for k, v in look.items() if type(v) in (str, int, float, bool)})
            self._how()
        self.mine_t += dt
        self.keep_t += dt
        if not self.hosting and self.mine_t > MINE:
            self.send_mine()
        elif self.hosting and self.keep_t > KEEP:
            self.keep()

    def room(self):
        """The rooms you're walking in, in the same words everywhere, or ""."""
        helm = self.helm
        if helm.mode != "deck" or helm.deck is None:
            return ""
        if helm.house:
            return f"in {helm.house[0].id} {helm.house[1]} {helm.level if helm.door is not None else 0}"
        return f"deck {self.u.you.place} {helm.arc_level}"

    def _stand(self, on):
        """On a deck or in a room: where, for whoever's there too."""
        where = self.room()
        if where:
            d = self.helm.deck
            clip = "sit" if self.helm.seat is not None else \
                "run" if d.speed > 3.5 else "walk" if d.speed > 0.4 else "idle"
            self.c.stand(where, (d.at[0], d.y, d.at[1]), (math.sin(d.yaw), 0.0, math.cos(d.yaw)), clip, d.speed,
                         pitch=d.pitch)
        elif self.standing and not on:
            self.c.sit()
        self.standing = where

    def _hands(self, dt):
        """Your head and hands, for them, if you're in a headset and on your feet; and theirs."""
        for them in self.seen.values():
            them.step(dt)
        self.hands_t -= dt
        if self.hands_t > 0:
            return
        self.hands_t = POSES
        helm, row = self.helm, None
        stands = getattr(helm.pic, "stands", None)
        if stands is not None and helm.mode in ("foot", "deck") and helm.seat is None and helm.pic.time - stands[1] < 1:
            stage = vr.stage(helm.gl)
            if stage is not None:
                row = presence.tell(stage, (0.0, 0.0, 0.0), np.linalg.inv(stands[0]) @ stage.world.origin)
        if row is not None or self.showed:
            self.tell("hands", row, key="hands")
        self.showed = row is not None

    def _hear_hands(self, seat, row):
        self.seen.setdefault(seat, presence.Seen()).heard(row)

    def _figures(self, dt):
        """Friends in the same rooms, gliding to where they were last seen."""
        here = {f.seat: f for f in self.c.about_here(self.room())} if self.helm.mode == "deck" else {}
        for seat in [s for s in self.shown if s not in here]:
            del self.shown[seat]
        for seat, f in here.items():
            q = f.pose
            yaw, at = math.atan2(q["way"][0], q["way"][2]), self.shown.get(seat)
            if at is None or math.dist(at[:3], q["p"]) > 5.0:
                self.shown[seat] = [*q["p"], yaw]
                continue
            k = min(1.0, dt * 10.0)
            for i in range(3):
                at[i] += (q["p"][i] - at[i]) * k
            at[3] += math.remainder(yaw - at[3], 2 * math.pi) * k

    def _how(self):
        """How far you've got, where your ship stands, and (the host) the story."""
        spec, u, helm = self.game.spec, self.u, self.helm
        self.tell("got", int(cosmos.progress(u, spec)[0]), key="got")
        way = u.you.more.get("ship_way")
        down = helm.parked or helm.mode in ("foot", "deck")
        deep = [1] if helm.sea_over() else []  # (she's on the bottom of the sea)
        self.tell("down", [*way, *deep] if way and down and way[0] == u.you.system else None, key="down")
        if spec["goal"] != "story" or self.race or not self.hosting:
            return
        t, j = helm.tale.state(u), helm.tale.job(u)
        now = [t["at"], bool(t["over"]), None if j is None else [j["goal"], j["text"], j.get("good", ""),
                                                                 j.get("place", ""), j["from"], t.get("where", "")]]
        text = json.dumps(now)
        if text != self.said or self.game.time - self.told_t > 5.0:
            self.said, self.told_t = text, self.game.time
            self.tell("tale", *now, key="tale")

    def _hear_got(self, seat, n):
        self.got[seat] = number(n, 0, 10**13, True)

    def _hear_down(self, seat, way):
        if way is None:
            self.down.pop(seat, None)
            return
        s, body, d = number(way[0], 0, len(self.u.systems) - 1, True), number(way[1], 0, 99, True), way[2:5]
        d = tuple(float(number(v, -1.1, 1.1)) for v in d)
        if len(d) != 3 or not 0.9 < ds.size(d) < 1.1:
            raise ValueError("nowhere")
        self.down[seat] = s, body, ds.unit(d)
        (self.sunk.add if len(way) > 5 and way[5] == 1 else self.sunk.discard)(seat)

    # ------------------------------------------------------------------ the goal
    def progress(self):
        """(how much of the goal has been done, all of it), by all of you or, in a race, by you."""
        spec = self.game.spec
        got, n = cosmos.progress(self.u, spec)
        if not self.race and spec["goal"] in SUMS:
            got += sum(self.got.get(i, 0) for i in self.friends)
        return got, n

    def standings(self):
        """[(seat, how far)] of a race, whoever's ahead first."""
        mine = cosmos.progress(self.u, self.game.spec)[0]
        rows = [(self.me, mine)] + [(i, self.got.get(i, 0)) for i in self.friends]
        return sorted(rows, key=lambda r: (-r[1], r[0]))

    def settled(self):
        """(the host) How it ends, if it does now: "won" or "lost", and it's told to everybody."""
        spec = self.game.spec
        if self.over is not None or not self.hosting or spec["goal"] == "free":
            return self.over
        got, n = self.progress()
        if self.race:
            seat, got = self.standings()[0]
        else:
            seat = -1
        if got >= n:
            self.over, self.first = "won", seat
        elif spec["limit"] and cosmos.minutes(self.u) >= spec["limit"]:
            self.over, self.first = "lost", -1
        if self.over:
            self.tell("over", self.over, self.first)
        return self.over

    def _hear_over(self, seat, how, first):
        if seat == 0 and how in ("won", "lost"):
            self.over, self.first = how, number(first, -1, len(self.order) - 1, True)

    def lost_to(self):
        """The name of whoever was there first, if it wasn't you."""
        return self.name(self.first) if self.race and self.over == "won" and self.first not in (-1, self.me) else ""

    # ------------------------------------------------------------------ a story that's everybody's
    def noted(self, what, which, n):
        """Something's been done here (a Universe's note): if it's what the story asks for, the host is told."""
        if self.hosting or self.race or self.game.spec["goal"] != "story":
            return
        j = self.helm.tale.job(self.u)
        if j is not None and j["goal"]["type"] == what and type(n) in (int, float) and type(which) is str:
            self.tell("did", what, which, n, to=0)

    def _hear_did(self, seat, what, which, n):
        """A friend has done some of what the story asks for."""
        u, y = self.u, self.u.you
        j = self.helm.tale.job(u)
        if not self.hosting or self.race or j is None or j["goal"]["type"] != what:
            return
        words(what), words(which), number(n, 0, 1e6)
        was = y.jobs, y.tally, y.lore, u.heard
        y.jobs, y.tally, u.heard = [j], dict(y.tally), None
        try:
            u.note(what, which, n)
            done = not y.jobs
        finally:
            y.jobs, y.tally, y.lore, u.heard = was
        if done:
            y.jobs.remove(j)
            y.tally["jobs"] = y.tally.get("jobs", 0) + 1

    def _hear_tale(self, seat, at, over, job):
        """Where the host's story has got to."""
        helm, u = self.helm, self.u
        if seat or self.hosting or self.race:
            return
        tale, stages = helm.tale, helm.tale.stages
        t, mine = tale.state(u), tale.job(u)
        number(at, -1, len(stages), True)
        if at != t["at"] or bool(over) != t["over"]:
            j = self._job(stages[at], job) if job is not None and at < len(stages) else None
            if mine is not None:
                u.you.jobs.remove(mine)
                if t["at"] < at:  # (it was done by somebody else: that's as good)
                    u.you.money += mine["pay"]
                    u.you.tally["jobs"] = u.you.tally.get("jobs", 0) + 1
                    helm.note(f"{mine['title']}: done")
                    helm.did("job")
            t["at"], t["job"], t["over"] = at, "", bool(over)
            if over:
                helm.tale_over(tale.data.get("end", {}))
            elif j is not None:
                u.you.jobs.append(j)
                t["job"], s = j["id"], stages[at]
                helm.tale_said(s.get("who", ""), s.get("say", "").replace("{place}", words(job[5]) or "there"), s)
        elif mine is not None and job is not None:
            g = self._goal(stages[at], job[0])
            mine["goal"].update(g)

    @staticmethod
    def _goal(stage, g):
        key = g["key"]
        if g["type"] != stage["goal"][0]:
            raise ValueError("another goal")
        return dict(type=g["type"], key=[words(k) for k in key[:200]] if type(key) is list else words(key),
                    n=number(g["n"], 0, 1e9), got=number(g["got"], 0, 1e9))

    def _job(self, stage, job):
        """The host's job of a stage, as one of yours."""
        goal, text, good, place, giver, _ = job
        j = dict(id=f"tale{self.helm.t:.3f}", kind="tale", title=stage["title"], text=words(text, 2000),
                 owner=self.u.system.owner or "league", goal=self._goal(stage, goal), pay=float(stage.get("pay", 0)),
                 back=False, until=0.0, like=0.03, tale=True)
        if good:
            j["good"] = words(good)
        if place:
            j["place"] = words(place)
        return dict(j, **{"from": words(giver)})

    # ------------------------------------------------------------------ giving
    def near(self, seat):
        """Whether somebody's near enough to hand goods to: at the same harbour or town, or alongside."""
        f, sc, u = self.friends[seat], self.helm.sc, self.u
        if u.you.place:
            return f.place == u.you.place
        m = sc.movers.get(convoy.FRIEND + seat)
        return m is not None and ds.size(sc.rel(m.ship.at)) < 5000.0

    def give_goods(self, seat, good, n):
        """Goods out of your hold into a friend's: how much went over."""
        c = self.u.ship
        n = round(min(float(n), c.cargo.get(good, 0.0)), 2)
        if n <= 0 or seat not in self.friends or not self.near(seat):
            return 0.0
        self._load(c, good, -n)
        self.tell("goods", good, n, 0, to=seat)
        return n

    @staticmethod
    def _load(c, good, n):
        c.cargo[good] = c.cargo.get(good, 0.0) + n
        if c.cargo[good] < 0.01:
            del c.cargo[good]

    def _hear_goods(self, seat, good, n, back):
        name, n = U.GOODS[words(good)][0].lower(), number(n, 0.0, 1e5)
        if back:  # (they'd no room for all of it)
            self._load(self.u.ship, good, n)
            self.helm.note(f"{self.name(seat)} has no room for {n:.0f} t of {name}", False)
            return
        got = self.u.gain(good, n)
        if got:
            self.helm.note(f"{self.name(seat)} gives you {got:.0f} t of {name}")
            self.helm.sound("coin", 0.35)
        if n - got > 0.01:
            self.tell("goods", good, round(n - got, 2), 1, to=seat)

    # ------------------------------------------------------------------ what's kept
    def send_mine(self):
        """(a guest) Your part of it, for the host to keep."""
        self.mine_t = 0.0
        if self.c is not None and self.helm.sc is not None and not self.helm.committed:
            text = pack(self.helm.to_dict()["you"])
            if len(text) < MOST / 6:
                self.tell("you", text, to=0, key="you")

    def _hear_you(self, seat, text):
        if self.hosting and type(text) is str and len(text) < MOST / 6:
            self.yous[str(seat)] = text

    def keep(self):
        """(the host) Keeps the voyage as it stands, for another day."""
        self.keep_t = 0.0
        if self.slot is None or self.c is None or self.helm.sc is None or self.helm.committed:
            return False
        if self.over is not None and not self.game.staying:
            self.slot.clear()
            return False
        d = self.helm.to_dict()
        self.yous["0"] = pack(d["you"])
        yous = dict(self.absent, **{self.name(int(i)): v for i, v in self.yous.items()})
        kept = {"stage": self.game.spec["name"], "key": cosmos.key(self.game.spec), "session": self.session,
                "way": "race" if self.race else "together", "u": numbered(json.loads(json.dumps(d)), {}),
                "roll": self.roll, "yous": yous}
        names = ", ".join(self.name(i) for i in range(1, len(self.order)))
        return self.slot.write(kept, f"{self.game.spec['name']}, with {names}")

    def end(self):
        """It's over, or you're off."""
        if self.c is not None:
            if self.hosting:
                self.keep()
            self.c.end()
            self.c = None

    # ------------------------------------------------------------------ for the picture
    def figures(self):
        """Friends in the rooms you're in: [(their seat, their looks, (x, y, z), yaw, clip, speed, their
        presence.Seen or None)]."""
        out = []
        for seat, at in self.shown.items():
            f = self.friends.get(seat)
            if f is not None and f.pose is not None and f.look:
                out.append((seat, f.look, tuple(at[:3]), at[3], f.pose["clip"], f.pose["speed"], self.seen.get(seat)))
        return out

    def wanted(self):
        """What a loading screen, and whoever makes models, should have ready (cosmos_art's keys)."""
        out = []
        for f in self.friends.values():
            if f.look and f.heard and f.system == self.u.you.system:
                k = f.look
                out.append(("person", people.made(k["people"], k["make"]), k["role"], k["seed"] % 9, 0.2))
                if f.kind:
                    out.append(("ship", f.kind, k["style"], k["paint"] % 4, 0.2))
        return out

    def ships_down(self, land):
        """Friends' ships that stand on this ground: [(which way from its middle, their Friend, is it under water)]."""
        sc = self.helm.sc
        return [(way, f, i in self.sunk) for i, (s, body, way) in self.down.items()
                if (f := self.friends.get(i)) is not None and f.kind and s == land.system and body == land.body and
                (convoy.FRIEND + i not in sc.movers)]

    def berthed(self, p):
        """Friends' ships in the harbour you're in: [(their seat, their Friend)]."""
        return [(i, f) for i, f in self.friends.items() if f.place == p.id and f.kind]

    # ------------------------------------------------------------------ on the screen
    def rename(self, contacts):
        """What the radar calls friends' ships: whose they are."""
        for c in contacts:
            i = c.id - convoy.FRIEND
            if i in self.friends:
                c.name = f"{self.name(i)}, {c.name}"

    def hud(self, dl, f, k):
        """Friends' names over their heads, and how they're all doing."""
        helm, pic = self.helm, self.helm.pic
        if helm.mode == "foot" and pic.on is not None and helm.land is not None:
            T, eye, _ = pic.on
            for i, fr in self.friends.items():
                m = helm.land.mobs.get(convoy.FRIEND + i)
                if m is not None:
                    up = np.asarray(ds.unit(m.p))
                    p = T[:3, :3] @ (np.asarray(m.p, float) + up * (m.size * 1.08 + 0.25) - eye)
                    self._tag(dl, f, k, p, i, edge=True)
        elif helm.mode == "deck" and self.shown:
            got = helm.deck_model(pic.store)
            for i, at in self.shown.items() if got is not None else ():
                self._tag(dl, f, k, (got[1] @ np.array([at[0], at[1] + 2.0, at[2], 1.0]))[:3], i)
        if helm.ctl.touch or helm.mode == "race":
            return
        end, y = helm.over(k)
        y += 14 * k
        for i, fr in self.friends.items():
            text = f"{self.name(i)}   {self.where(i)}"
            wide = imgui.calc_text_size(text)[0] * 12 * k / max(1.0, imgui.get_font_size())
            x = end - wide
            hud.text(dl, (x, y), self.colour(i), text, 12 * k)
            hud.bar(dl, (end - 60 * k, y + 9 * k, end, y + 12 * k), max(0.0, min(1.0, fr.hull)),
                    colour=(120, 230, 190), rounding=1)
            y += 21 * k

    def _tag(self, dl, f, k, p, seat, edge=False):
        from andopy_gui.maker.cosmos_game import far_words
        helm, far = self.helm, float(np.linalg.norm(p))
        x, y, ok = helm.spot(f, p)
        if helm.sights(f).seen(x, y, ok):
            text = self.name(seat) + (f"  {far_words(far)}" if far > 40 else "")
            together.name_tag(dl, (x, y), text, self.party.colour(self.order[seat]), 13 * k)
        elif edge and far > 12:
            helm.pointer(dl, f, tuple(p), f"{self.name(seat)}  {far_words(far)}", self.colour(seat), k, sizes=5)

    def where(self, seat):
        """Where somebody is, in a few words."""
        f, u = self.friends[seat], self.u
        if not f.heard:
            return "somewhere"
        p = u.places.get(f.place)
        name = u.systems[f.system].name
        if p is not None:
            return p.name if f.system == u.you.system else f"{p.name}, {name}"
        if f.system != u.you.system:
            return name
        m = self.helm.sc.movers.get(convoy.FRIEND + seat)
        if m is not None:
            from andopy_gui.maker.cosmos_game import far_words
            return far_words(ds.size(self.helm.sc.rel(m.ship.at)))
        return "out there"

    def marks(self):
        """For the map: [(seat, the system they're in, where in it)]."""
        return [(i, f.system, f.at) for i, f in self.friends.items() if f.heard]

    def page(self, f):
        """The page of friends, among a Voyage's."""
        from andopy_gui.maker.cosmos_game import credits
        helm, u = self.helm, self.u
        if self.race:
            for i, n in self.standings():
                imgui.text_colored((*(v / 255 for v in self.colour(i)), 1.0),
                                   f"{self.name(i)}: {n:,}".replace(",", " "))
            imgui.separator()
        if not self.friends:
            imgui.text_disabled("The others have gone. You can go on by yourself.")
        for i, fr in list(self.friends.items()):
            imgui.push_id(f"friend{i}")
            imgui.text_colored((*(v / 255 for v in self.colour(i)), 1.0), self.name(i))
            imgui.same_line()
            kind = ds.called(fr.kind) if fr.kind in ds.CLASSES else "ship"
            imgui.text(f"{self.where(i)}. The {fr.ship}, {kind}: hull {max(0.0, fr.hull) * 100:.0f}%")
            self._ways(i, fr)
            wide = 110 * max(1.0, imgui.get_font_size() / 13.0)
            imgui.set_next_item_width(wide)
            _, self.sum = imgui.input_int("credits###sum", int(self.sum), 500)
            self.sum = max(1, min(int(self.sum), 10**9))
            imgui.same_line()
            imgui.begin_disabled(self.sum > u.you.money)
            if imgui.button(f"Give {credits(self.sum)}") and self.c.give(i, self.sum):
                helm.note(f"{credits(self.sum)} credits to {self.name(i)}")
                helm.sound("coin", 0.4)
            imgui.end_disabled()
            if u.ship.cargo and self.near(i):
                imgui.text_disabled("Out of your hold into theirs:")
                for g, n in sorted(u.ship.cargo.items()):
                    if g in U.GOODS:
                        if imgui.small_button(f"{U.GOODS[g][0]}, {min(10.0, n):.0f} t###{g}"):
                            n = self.give_goods(i, g, min(10.0, n))
                            helm.note(f"{n:.0f} t of {U.GOODS[g][0].lower()} to {self.name(i)}")
                        imgui.same_line()
                imgui.new_line()
            imgui.separator()
            imgui.pop_id()
        if self.friends:
            imgui.text("Say to everybody:")
            for n, text in enumerate(WORDS):
                if n % 4:
                    imgui.same_line()
                if imgui.button(text):
                    self.c.send(["word", text])
                    helm.note(f"You: {text}")
            imgui.text_disabled("What your people own is everybody's. Money, ships and jobs are each one's own.")

    def _ways(self, i, fr):
        """Buttons to get to somebody."""
        helm, u = self.helm, self.u
        if fr.heard and fr.place in u.places and fr.place != u.you.place:
            if imgui.small_button("Set a course to them"):
                helm.set_course(("place", fr.place))
        elif fr.heard and fr.system != u.you.system:
            p = next((q for q in u.spots(fr.system) if q.kind == "gate" or q.dock), None)
            if p is not None and imgui.small_button(f"Set a course to {u.systems[fr.system].name}"):
                helm.set_course(("place", p.id))
        elif convoy.FRIEND + i in helm.sc.movers and helm.mode == "fly":
            if imgui.small_button("Mark their ship"):
                helm.sc.target = convoy.FRIEND + i
                helm.shut()


def chosen(im, game, choice, hosting):
    """What the host chooses in the lobby besides the voyage (stages' party_more)."""
    wide = -90 * game.pad.scale
    spec = game.list()[choice["stage"]]
    kept = game.kept_together()
    fits = kept is not None and kept["key"] == cosmos.key(spec)
    if hosting:
        if fits and "again" not in choice:
            choice["again"] = True
        if not fits:
            choice.pop("again", None)
        if choice.get("way") not in WAYS or spec["goal"] not in RACES:
            choice["way"] = "together"
        choice.setdefault("duel", False)
    if choice.get("way") not in WAYS:
        return
    if fits or "again" in choice:
        _, choice["again"] = im.checkbox("Go on where you left it", bool(choice.get("again")))
        if choice["again"]:
            if fits and hosting:
                choice["way"] = kept["way"]
                im.text_disabled("Then: " + ", ".join(kept["roll"]))
            return
    if spec["goal"] in RACES:
        im.set_next_item_width(wide)
        got, k = im.combo("Play", list(WAYS).index(choice["way"]), list(WAYS.values()))
        if got:
            choice["way"] = list(WAYS)[k]
    if choice["way"] == "together":
        own = game.own_voyage()
        can = own is not None and own["key"] == cosmos.key(spec)
        if hosting:
            choice.setdefault("bring", friends.active())
            if can:
                choice.setdefault("own", friends.active())
            else:
                choice.pop("own", None)
        if can or "own" in choice:
            _, choice["own"] = im.checkbox("Begin with the host's own galaxy, as it is now", bool(choice.get("own")))
        _, choice["bring"] = im.checkbox("The others bring their own ships, crews and money", bool(choice.get("bring")))
    _, choice["duel"] = im.checkbox("Your shots hurt each other", bool(choice.get("duel")))


def settle(game, choice, names, brought_=()):
    """The host's part of a deal. brought_: what those people have from their own games, or None, as pack() has it."""
    spec = game.list()[choice["stage"]]
    out = {"way": choice.get("way", "together") if spec["goal"] in RACES else "together",
           "duel": bool(choice.get("duel")), "session": 0}
    kept = game.kept_together()
    if choice.get("again") and kept is not None and kept["key"] == cosmos.key(spec):
        got = dealt(kept, names)
        if len(got["u"]) + sum(map(len, got["yous"].values())) < MOST:
            out.update(got, way=kept["way"])
        return out
    if out["way"] != "together":
        return out
    kept = game.own_voyage() if choice.get("own") else None
    some = {i: v for i, v in enumerate(brought_) if v and i} if choice.get("bring") else {}
    if kept is not None and kept["key"] != cosmos.key(spec):
        kept = None
    if kept is None and not some:
        return out
    peoples = game.st["peoples"]
    fresh = cosmos.make(spec, peoples).to_dict()
    if kept is None:
        kept = {"u": numbered(json.loads(json.dumps(fresh)), {}), "roll": names[:1], "session": 0, "yous": {}}
    kept = dict(kept, roll=names[:1], yous={names[0]: v for v in kept["yous"].values()})
    got = dealt(kept, names)
    got["yous"] = {k: v for k, v in got["yous"].items() if k == "0"}
    if len(got["u"]) + sum(map(len, got["yous"].values())) >= MOST:
        return out
    first = unpack(got["u"])["you"]
    for i, v in some.items():
        try:
            you = brought(unpack(v), fresh["you"])
            you["likes"] = dict(first["likes"])
            you["more"].update({k: first["more"][k] for k in convoy.MORE if k in first["more"]})
            mine = dict(got["yous"], **{str(i): pack(you)})
            if len(got["u"]) + sum(map(len, mine.values())) >= MOST:
                break
            universe(dict(got, yous=mine), i, spec, peoples)
            got["yous"] = mine
        except together.NONSENSE:                        # (they begin as anybody does)
            pass
    out.update(got)
    return out


def checked(deal, spec, peoples):
    """Raises if a deal's nonsense. (A galaxy that was kept is made here once, to see that it can be.)"""
    if deal["way"] not in WAYS or deal["way"] == "race" and spec["goal"] not in RACES or type(deal["duel"]) is not bool:
        raise ValueError("no such way to play")
    number(deal["session"], 0, 100000, True)
    if "u" in deal:
        if not all(type(n) is str for n in deal["roll"]) or len(deal["roll"]) > 60:
            raise ValueError("no such people")
        if not all(k in ("0", "1", "2", "3") for k in deal["yous"]):
            raise ValueError("nobody sits there")
        for seat in {0, *map(int, deal["yous"])}:
            universe(deal, seat, spec, peoples)


__all__ = ["Company", "Followed", "RACES", "SUMS", "WAYS", "WORDS"]
