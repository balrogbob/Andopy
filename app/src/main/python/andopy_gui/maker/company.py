"""Friends together in a first or third person maker game: runtime.Game's side of maker/together.py. game.company is a
Company; game.company.on says whether friends are playing.

Everybody runs the level on their own device, from their own copy of the game:

    people       each moves their own player, and tells the others where they are (Friend: how the others see them).
    foes         the host's device moves them and says where they are; on the others they only follow (they're puppets:
                 their update() isn't called). A blow is sent to the host; when a foe falls, it falls for everybody,
                 and died() runs on every device. Foes go for whoever's nearest.
    things       what somebody does to one (use(), touched(), and the ends of a talk or a job begun there) is done on
                 their device; then the plain attributes it changed, and game.flags, are changed for everybody, and
                 the thing's shared(changes, who) is called. What give() gives in there everybody gets, and what
                 spawn() makes there everybody has.
    loose things are where whoever moved them last left them (Lying), on a screen too.
    shots        a foe's shot at somebody flies on everybody's device; whether it hits is found out on that one's.
    all the rest update(), died(), on_level(), on_update() and the like run on every device, each for its own player.

So a project's scripts mostly work as they are. Weapons and healing that lie about are each player's own. Whoever
falls is back beside a friend in a few seconds; when nobody's left standing, the level begins again. The host picks
the level, and nothing is saved.

All that comes from the others is checked, and wrong or late messages are passed over.
"""

import contextlib
import json
import math

import numpy as np

from andopy_gui import friends, imgui, net, presence, procgen, vr
from andopy_gui.homes import moving
from andopy_gui.maker import together
from andopy_gui.maker.together import NONSENSE, number

POSES, FOES = 1 / 12, 1 / 10    # seconds between telling where we are, and where the foes are
WORKS = 1.5                     # ...and how the factory stands
DOWN = 8.0                      # seconds until somebody who fell is up again
MOVERS = ("enemy", "unit", "animal")          # the host moves these
KEEP = ("game", "spec", "id", "name", "kind", "key", "pos", "t", "clip", "flash", "mover", "piece", "cart", "target",
        "info", "heard", "to", "gone", "bulk", "scale", "health", "max_health", "cool", "dead_t", "stuck", "goal",
        "wait", "call_t", "loot_status", "loot_speed")           # what a thing's owner doesn't tell of
SHOTS = ("gunshot", "magic_bolt", "bow_shot", "missile_launch")
DRIFTS = 4.0                    # seconds that a thing's followed for, where nothing ever lies still
MANY = 600                      # things in a level that friends' messages may bring it to


def _np(v):
    return np.array(v, dtype=np.float32)


def plain(v):
    """v as plain data (numbers of numpy's too), or ValueError."""
    def other(o):
        if hasattr(o, "tolist"):
            return o.tolist()
        raise ValueError(f"{type(o).__name__} isn't plain data")
    try:
        return json.loads(json.dumps(v, default=other, allow_nan=False))
    except TypeError as e:
        raise ValueError(str(e)) from None


def place(v):
    """[x, y, z] somebody sent, as a position."""
    return _np([number(c, -1e5, 1e5) for c in (v[0], v[1], v[2])])


class Friend:
    """Somebody else in the level, as a foe or a script sees them: name, pos, yaw, alive, health, distance()."""
    kind, team, tank, radius, scale = "friend", "blue", False, 0.4, 1.0

    def __init__(self, company, who):
        self.company, self.who = company, who
        self.name = company.party.names[who]
        self.pos, self.to = _np((0, -1e3, 0)), None
        self.yaw = self.yaw_to = 0.0
        self.clip, self.t = "idle", 0.0
        self.health, self.max_health = 100.0, 100.0
        self.seen = presence.Seen()                 # their head and hands, if they're in a headset
        self.visit, self.standing = -1, False       # the level they're in (Company.visit), and whether they're up

    @property
    def here(self):
        c = self.company
        return self.to is not None and self.visit == c.visit and self.who in c.party.here and not c.away(self.who)

    @property
    def alive(self):
        return self.here and self.standing

    def distance(self, other):
        p = other.pos if hasattr(other, "pos") else other
        return float(math.hypot(p[0] - self.pos[0], p[2] - self.pos[2]))

    def hurt(self, amount, by=None):
        """A blow for them: it lands on their own device."""
        c = self.company
        if self.alive and amount > 0:
            c.party.say(["hurt", c.visit, float(amount), getattr(by, "key", "") or ""], to=self.who)

    def heard(self, m):
        pos = place(m[2])
        self.yaw_to = number(m[3], -1e6, 1e6)
        clip, t = str(m[4])[:24], number(m[5], 0, 1e7)
        if clip != self.clip or t < self.t - 0.3:
            self.clip, self.t = clip, t
        self.health, self.max_health = number(m[6], 0, 1e7), number(m[7], 1, 1e7)
        if self.to is None or self.visit != m[1] or float(np.linalg.norm(pos - self.pos)) > 6.0:
            self.pos, self.yaw = pos.copy(), self.yaw_to
        self.to, self.visit, self.standing = pos, m[1], self.health > 0
        self.seen.heard(m[8] if len(m) > 8 else None)

    def step(self, dt):
        self.t += dt
        self.seen.step(dt)
        if self.to is not None:
            k = min(1.0, dt * 11.0)
            self.pos = self.pos + (self.to - self.pos) * k
            self.yaw += ((self.yaw_to - self.yaw + 180) % 360 - 180) * k


class Lying(moving.Moving):
    """Where a level's loose things are: a thing is (0, 0, its name) of the level's own, (0, 1, its key) of the rest."""

    def __init__(self, company):
        super().__init__(company)
        self.visit, self._let_go = str(company.visit), {}

    @property
    def own(self):
        return self.c.party.hosting

    @property
    def me(self):
        return self.c.party.me

    def mark(self, n):
        return self.visit if n == 0 else ""

    def _all(self):
        g = self.c.game
        if g.things.world is None or g.things.level is not g.level:
            return
        for q in g.things.loose:
            yield (0, 0, q.key), self.visit, True, q
        for key, e in self.c.things.items():
            if getattr(e, "body", None) is not None:
                yield (0, 1, key), self.visit, True, e

    def tells(self, key, held):
        if not self.c.game.level.weightless:
            return super().tells(key, held)
        now = self.c.game.time                           # (all of it drifts, on each device by itself)
        if held:
            self._let_go[key] = now
        if key in self._mine and now - self._let_go.get(key, -99.0) < DRIFTS:
            return True
        self._mine.discard(key)
        self._said.discard(key)
        return False

    def _send(self, rows, to=None):
        for i in range(0, len(rows), moving.ROWS):
            self.c.party.say(["lies", self.c.visit, rows[i:i + moving.ROWS]], to=to)


class Company:
    """See the module doc."""

    def __init__(self, game, alone=False):
        self.game = game
        self.party = None if alone or not together.wanted(game.project) else together.Party(self, game.project)
        self.friends = {}                 # {id: Friend}
        self.visit = 0                    # counts the levels begun: what's said belongs to one of them
        self.things, self.counts = {}, {}
        self.inside, self.where = 0, ["game"]     # whether one player's doing something, and whose hook is running
        self.hits, self.asked = {}, set()
        self.pose_t = self.foes_t = self.works_t = 0.0
        self.turn, self.down_t, self.moved = 0, 0.0, {}
        self.applying = False
        self.leaving = -9.0
        self.lying = None                 # where the level's loose things are (Lying)

    # ------------------------------------------------------------------ who
    @property
    def on(self):
        return self.party is not None and self.party.on

    @property
    def guest(self):
        """Whether somebody else's device moves the foes."""
        return self.on and not self.party.hosting

    @property
    def waiting(self):
        return self.on and self.party.waiting

    def away(self, who):
        p = self.party.room.people.get(who) if self.party.room is not None else None
        return p is None or p.away

    def people(self):
        """The players who are up, in this level."""
        me = [self.game.player] if self.game.player.alive else []
        return me + [f for f in self.friends.values() if f.alive] if self.on else me

    def nearest(self, thing):
        return min(self.people(), key=thing.distance, default=None)

    def look(self, who=None):
        """The model of one of the players: the project's, a little different for each."""
        model = self.game.project.player.get("model") or {"asset": "characters/fantasy", "variant": "knight", "seed": 1}
        if not self.on:
            return model
        seat = self.party.seat(self.party.me if who is None else who)
        return dict(model, seed=int(model.get("seed", 0) or 0) + 7 * seat) if seat else model

    # ------------------------------------------------------------------ the party's hooks (maker/together.py)
    party_turns = True

    def say(self, text, seconds=4.0):
        self.game.say(text, seconds)

    def called(self):
        """Each frame: to the lobby, if friends from the hub are waiting there."""
        g = self.game
        if self.party is not None and not self.on and g.state in ("title", "play") and \
                friends.wanted(self.party.lobby, g.state == "play"):
            self.to_lobby()

    def to_lobby(self):
        """Out of your own game, which is saved."""
        self.game.saved.save()
        self.party_out("")

    def pausing(self):
        """More for the window while it's paused."""
        if self.party is not None and not self.on and friends.here() and imgui.button("Play with friends", (
                -1, 38 * self.game.pad.scale)):
            self.game.pause.close()
            self.to_lobby()

    def _own(self):
        """What was saved of your own game, or None."""
        d = self.game.saved.slot.read() if self.game.saved.slot is not None else None
        return d if isinstance(d, dict) and type(d.get("index")) is int and "player" in d and \
            0 <= d["index"] < len(self.game.project.levels) else None

    def party_options(self, im, choice, hosting):
        levels = self.game.project.levels
        if hosting and "bring" not in choice:
            own = self._own() if friends.active() else None
            choice["bring"] = friends.active()
            choice.setdefault("level", own["index"] if own is not None else 0)
        _, choice["bring"] = im.checkbox("Everybody brings what they have in their own game", bool(choice.get("bring")))
        k = choice.get("level", 0)
        k = choice["level"] = k if type(k) is int and 0 <= k < len(levels) else 0
        if len(levels) > 1:
            im.text("Begin at")
            for i, lv in enumerate(levels):
                if im.radio_button(f"{lv['name']}##level{i}", i == k):
                    choice["level"] = i
        else:
            im.text(levels[0]["name"])

    def party_why(self, choice, people):
        return None

    def party_deal(self, choice, who):
        deal = {"level": choice.get("level", 0)}
        if choice.get("bring"):
            own = self._own()
            flags = own["flags"] if own is not None and len(json.dumps(own["flags"])) < 60000 else {}
            deal["bring"] = flags                  # (what has happened so far is as it is in the host's)
        return deal

    def party_take(self, deal):
        k = number(deal["level"], 0, len(self.game.project.levels) - 1, True)
        flags = deal.get("bring")
        if flags is not None and type(flags) is not dict:
            raise ValueError("nothing that has happened")
        own = self._own() if flags is not None else None
        self.friends = {}
        self.game.again()
        self.game.saved.slot = None                # (a game with friends isn't saved)
        if own is not None:                        # (you, and what you have on you: the level's a fresh one)
            own["player"]["health"] = own["player"].get("max_health", 100.0)
            self.game.saved.pending = dict({k: v for k, v in own.items() if k not in ("level", "key", "scripts")},
                                           flags=flags)
        elif flags:
            self.game.flags.update(flags)
        self.begin(k)

    def begin(self, k):
        """Everybody goes to level k."""
        self.visit += 1
        self.things, self.counts, self.hits, self.asked, self.moved = {}, {}, {}, set(), {}
        self.down_t, self.leaving = 0.0, -9.0
        self.lying = Lying(self)
        p = self.game.player
        if not p.alive:
            p.alive, p.health = True, p.max_health
        self.game.talking = self.game.shop = None
        self.game.start_level(k)

    def party_go(self):
        self._meet()

    def _meet(self):
        for who in self.party.names:
            if who != self.party.me and who not in self.friends:
                self.friends[who] = Friend(self, who)

    def party_left(self, who):
        self.friends.pop(who, None)
        if self.lying is not None:
            self.lying.gone(who)
        self.say(f"{self.party.names[who]} has left")

    def party_back(self, who):
        self.pose_t = 0.0
        if self.lying is not None and self.party.hosting and who != self.party.me:
            self.lying.greet(who)

    def party_out(self, why):
        self.friends, self.lying = {}, None
        self.game.again()
        self.game.state = "lobby"

    def party_heard(self, who, msg):
        self._meet()
        if msg[0] in HEARD:
            getattr(self, "_heard_" + msg[0])(who, msg)

    # ------------------------------------------------------------------ each frame
    def listen(self):
        """Before anything else in a frame: what the others have done."""
        if self.party is None:
            return
        self.party.listen()
        while self.on and self.game.state != "loading":
            got = self.party.take()
            if got is None:
                break
            who, m = got
            try:
                if who not in self.party.names:
                    continue
                if m[0] in ORDERS and (m[1] == self.visit or m[0] in ("give", "flags")):
                    self.applying = True
                    getattr(self, "_do_" + m[0])(who, m)
            except NONSENSE:
                pass
            finally:
                self.applying = False

    def order(self, what, *args):
        """Asks for something for everybody (it comes to _do_<what>)."""
        if not self.on or self.applying:
            return
        try:
            self.party.order(plain([what, self.visit, *args]))
        except ValueError:                         # (something that can't be sent: it stays here)
            pass

    def once(self, what, *args):
        """An order that's asked for once a level, however often the game says it."""
        if (what, self.visit) not in self.asked:
            self.asked.add((what, self.visit))
            self.order(what, *args)

    def step(self, dt):
        """Once a frame of play."""
        if not self.on:
            return
        self._meet()
        for f in self.friends.values():
            f.step(dt)
        g, p = self.game, self.game.player
        if self.hits:
            for key, amount in list(self.hits.items())[:40]:
                self.party.say(["hit", self.visit, key, amount], to=0)
            self.hits = {}
        self.pose_t -= dt
        if self.pose_t <= 0:
            self.pose_t = POSES
            clip, t = g.mode.pose() if p.alive else ("die", DOWN - self.down_t)
            row = ["me", self.visit, [round(float(v), 3) for v in p.pos], round(float(p.yaw), 1), clip,
                   round(max(0.0, float(t)), 2), round(float(max(0.0, p.health)), 1), float(p.max_health)]
            real = presence.tell(vr.stage(g.view), p.pos) if p.alive else None
            self.party.say(row + [real] if real is not None else row, key="me")
        if not p.alive:
            self._get_up(dt)
        if self.party.hosting:
            self._lead(dt)

    def _lead(self, dt):
        """The host: where the foes are, how the factory stands, and whether anybody's still up."""
        g = self.game
        self.foes_t -= dt
        if self.foes_t <= 0:
            self.foes_t = FOES
            rows, still = [], []
            for key, e in self.things.items():
                if e.kind not in MOVERS and not (e.kind == "npc" and key in self.moved):
                    if e.kind == "npc" and e.alive:
                        self._stirred(key, e)
                    continue
                (rows if self._stirred(key, e) else still).append(self._row(key, e))
            if still:
                n = 12
                self.turn = self.turn % len(still)
                rows += (still + still)[self.turn:self.turn + min(n, len(still))]
                self.turn += n
            for k in range(0, len(rows), 60):
                self.party.say(["foes", self.visit, rows[k:k + 60]], key=f"foes{k}")
        self.works_t -= dt
        if self.works_t <= 0 and g.works is not None and g.works.factory.pieces:
            self.works_t = WORKS
            d = g.works.factory.to_dict()
            self.party.say(["works", self.visit, [[p["x"], p["z"], p["recipe"], p["inbox"], p["outbox"], p["store"]]
                                                  for p in d["pieces"] if p["inbox"] or p["outbox"] or p["store"]
                                                  or p["recipe"]][:300], d["carts"][:60], d["made"]], key="works")
        if not g.player.alive and not self.people():
            self.once("lose", "Nobody's left standing.")

    def _stirred(self, key, e):
        """Whether a thing has moved, or been hurt, in the last second or so."""
        now = (round(float(e.pos[0]), 2), round(float(e.pos[2]), 2), round(e.yaw), e.clip, round(e.health, 1))
        was = self.moved.get(key)
        if was is None and e.kind == "npc":            # somebody who only stands there is everybody's own
            still = e.__dict__.setdefault("_stood", now[:2])
            if still == now[:2]:
                return False
        if was is None or was[0] != now:
            self.moved[key] = (now, self.game.time)
            return True
        return self.game.time - was[1] < 1.2 or e.clip == "attack"

    @staticmethod
    def _row(key, e):
        return [key, [round(float(v), 2) for v in e.pos], round(float(e.yaw), 1), e.clip, round(float(e.t), 2),
                round(float(e.health), 1), bool(e.alive)]

    def _get_up(self, dt):
        g, p = self.game, self.game.player
        up = next(iter(self.people()), None)
        self.down_t = max(0.0, self.down_t - dt)
        if up is not None and self.down_t <= 0 and g.state == "play":
            p.pos, p.vel = up.pos.copy(), np.zeros(3, dtype=np.float32)
            p.alive, p.health = True, p.max_health * 0.5
            g.say(f"You're up again, beside {up.name}.")
            g.effect("sparks", p.pos + _np((0, 1.2, 0)), 1.5, color=(0.6, 0.8, 1.0, 1.0))
            g.play("level_up", 0.6)

    def fell(self, why):
        """Our own player's health ran out."""
        self.down_t = DOWN
        g = self.game
        g.talking = g.shop = g.player.job = None
        if g.works is not None and g.works.riding is not None:
            g.works.get_off()
        g.say(why, DOWN)
        g.play("death_cry", 0.9, 0.8)
        g.rumble("fail")

    # ------------------------------------------------------------------ things, and what's done to them
    def enter(self):
        """The level's things are made, and about to start: each gets its key."""
        self.things, self.counts, self.moved = {}, {}, {}
        for e in self.game.entities:
            self.name_it(e, e.id or e.kind)

    def ready(self):
        """The level's ready here."""
        if self.on:
            self.party.built()
            self.pose_t = 0.0
            g, p = self.game, self.game.player      # (side by side, not all on one spot)
            side, a = self.party.seat(self.party.me), math.radians(p.yaw)
            if side:
                off = (1.1, -1.1, 2.2, -2.2, 3.3)[(side - 1) % 5]
                p.pos = g.level.walk(p.pos, _np((-math.cos(a) * off, 0, math.sin(a) * off)))

    def name_it(self, e, base):
        key, n = str(base)[:80], 2
        while key in self.things:
            key, n = f"{str(base)[:80]}~{n}", n + 1
        e.key = key
        e.heard = self.game.time
        self.things[key] = e
        return key

    @contextlib.contextmanager
    def within(self, whose):
        """While whose hook runs (a thing, or a hook's name): what it spawns is named after it."""
        self.where.append(getattr(whose, "key", None) or str(whose)[:40])
        try:
            yield
        finally:
            self.where.pop()

    @contextlib.contextmanager
    def everybody(self, whose):
        """While something runs that runs on every device."""
        was, self.inside = self.inside, 0
        try:
            with self.within(whose):
                yield
        finally:
            self.inside = was

    @contextlib.contextmanager
    def acting(self, e=None):
        """While our player does something, to thing e: what changes is changed for everybody."""
        if not self.on or self.inside or self.applying:
            yield
            return
        g = self.game
        e = e if getattr(e, "key", None) in self.things else None
        was = self._plain(e) if e is not None else {}
        rest = {k: (o.alive, o.visible, o.solid) for k, o in self.things.items() if o is not e}
        flags = {k: json.dumps(v, default=str) for k, v in g.flags.items()}
        self.inside = 1
        try:
            with self.within(e if e is not None else "game"):
                yield
        finally:
            self.inside = 0
            if e is not None and not getattr(e, "own", False):
                now = self._plain(e)
                new = {k: json.loads(v) for k, v in now.items() if was.get(k) != v}
                if new:
                    self.order("set", e.key, new)
            for k, o in list(self.things.items()):
                if k in rest and rest[k] != (o.alive, o.visible, o.solid) and not (
                        o.kind in MOVERS or getattr(o, "own", False)):
                    self.order("set", k, {"alive": o.alive, "visible": o.visible, "solid": bool(o.solid)})
            now = {k: json.dumps(v, default=str) for k, v in g.flags.items()}
            new = {str(k): g.flags[k] for k, v in now.items() if flags.get(k) != v}
            gone = [str(k) for k in flags if k not in now]
            if new or gone:
                self.order("flags", new, gone)

    @staticmethod
    def _plain(e):
        """A thing's plain attributes, each as text."""
        out = {}
        for k, v in vars(e).items():
            if k[0] == "_" or k in KEEP or type(v) not in (bool, int, float, str, list, dict, type(None)):
                continue
            try:
                out[k] = json.dumps(v, allow_nan=False)
            except (TypeError, ValueError):
                pass
        return out

    def spawned(self, e, spec):
        """Something was made in play (runtime.Game.spawn): everybody's to have it, if they won't make it too."""
        base = self.where[-1]
        self.counts[base] = n = self.counts.get(base, 0) + 1
        if not self.on:
            return
        self.name_it(e, f"{base}/{f'{self.party.me}-' if self.inside else ''}{n}")
        if not self.applying and (self.inside or self.party.hosting and e.kind in MOVERS) and not getattr(
                e, "own", False):
            spec = dict(spec, pos=[float(v) for v in e.pos], props=dict(spec.get("props") or {}))
            w = spec["props"].get("gear")
            if w:
                spec["props"]["gear"], spec["model"] = self.recipe(w), None
            self.order("spawn", e.key, spec)

    @staticmethod
    def recipe(w):
        """A loot weapon as what it's rolled from."""
        return {k: w[k] for k in ("role", "era", "level", "rarity", "seed", "name")}

    @staticmethod
    def weapon(r):
        from procibattle import gear
        w = gear.roll(str(r["role"]), gear.era_of(str(r["era"])), number(r["level"], 1, 999, True), str(r["rarity"]),
                      seed=number(r["seed"], 0, 1 << 40, True))
        w["name"] = net.clean(r["name"], 60)
        return w

    def gave(self, **what):
        """Our player was given something while acting (runtime.Game.give): so is everybody."""
        if self.on and self.inside:
            what = {k: v for k, v in what.items() if v}
            if isinstance(what.get("item"), dict) and len(json.dumps(what["item"], default=str)) > 2500:
                what["item"] = str(what["item"].get("name", "something"))
            if what:
                self.order("give", what)

    def hit(self, e, amount):
        """A blow on a foe that the host's device looks after."""
        if amount > 0 and e.alive:
            self.hits[e.key] = self.hits.get(e.key, 0.0) + float(amount)
            e.flash = 0.2

    def burn(self, e, kind, seconds, dps, slow):
        if self.on and e.alive:
            self.party.say(["burn", self.visit, e.key, kind, float(seconds), float(dps), float(slow)], to=0)

    def down(self, e, by=None):
        """A thing's health ran out here (entities.Behaviour.hurt): it falls for everybody."""
        if self.on and not self.applying and getattr(e, "key", None) in self.things:
            self.order("fell", e.key, getattr(by, "who", self.party.me))
        with self.everybody(f"{getattr(e, 'key', e.id)}/fell"):
            e.died()

    def shot(self, bolts):
        """Our player's shots, for the others to see."""
        if self.on and bolts:
            w = bolts[0].get("weapon")
            from andopy_gui.maker import loot
            name = loot._sound(w) if w is not None else "magic_bolt"
            self.party.say(["shot", self.visit, name if name in SHOTS else "gunshot", [
                [[round(float(v), 2) for v in b["pos"]], [round(float(v), 1) for v in b["vel"]],
                 round(float(b["life"]), 2), float(b.get("size", 0.07)),
                 [round(float(c), 2) for c in b.get("colour", (0.35, 0.6, 1.0))[:3]]] for b in bolts[:10]]])

    @property
    def shifted(self):
        """Whether any of the level's loose things isn't where it was."""
        return self.on and self.lying is not None and bool(self.lying.off)

    def lies(self, dt):
        """The loose things, each frame before their own step."""
        if self.on and self.lying is not None:
            self.lying.step(dt)

    def flung(self, d, to=None):
        """A foe's shot, for the others to see: at one of us (to: the host says so), or back at the foe."""
        if self.on and getattr(d["by"], "key", None) in self.things:
            self.party.say(["dart", self.visit, d["by"].key, to, [round(float(v), 2) for v in d["pos"]],
                            [round(float(v), 2) for v in d["vel"]], round(float(d["life"]), 2),
                            round(float(d["harm"]), 2)])

    def follow(self, e, dt):
        """A puppet, each frame: on towards where the host last had it."""
        to = getattr(e, "to", None)
        if to is not None:
            k = min(1.0, dt * 10.0)
            e.pos = e.pos + (to[0] - e.pos) * k
            e.yaw += ((to[1] - e.yaw + 180) % 360 - 180) * k
        if e.kind in MOVERS and self.game.time - getattr(e, "heard", 0.0) > 20.0 and not self.waiting \
                and not self.away(0) and e.alive:
            e.remove()                                  # the host has no such thing

    # ------------------------------------------------------------------ what the others say
    def _heard_me(self, who, m):
        number(m[1], 0, 1 << 30, True)
        self.friends[who].heard(m)

    def _heard_foes(self, who, m):
        if who != 0 or m[1] != self.visit or self.game.state == "loading":
            return
        for key, pos, yaw, clip, t, health, alive in m[2][:60]:
            e = self.things.get(key)
            if e is None or not e.alive:
                continue
            e.heard = self.game.time
            pos, yaw = place(pos), number(yaw, -1e6, 1e6)
            if getattr(e, "to", None) is None or float(np.linalg.norm(pos - e.pos)) > 8.0:
                e.pos, e.yaw = pos.copy(), yaw
            e.to = (pos, yaw)
            t = number(t, 0, 1e7)
            if clip != e.clip or clip == "attack" and t < e.t - 0.3:
                e.clip, e.t = str(clip)[:24], t
                if clip == "attack" and callable(getattr(e, "sound", None)):
                    e.sound("attack")
            was, e.health = e.health, number(health, 0, 1e9)
            if e.health < was - 1:
                e.flash = 0.2
                if e.health > 0 and callable(getattr(e, "sound", None)):
                    e.sound("hurt")
            if not alive and e.health > 0:
                e.remove()
            elif not alive:                              # (its fall comes as an order; this is in case we missed it)
                e.gone = getattr(e, "gone", None) or self.game.time
                if self.game.time - e.gone > 1.5:
                    self._fall(e, None)

    def _heard_hit(self, who, m):
        e = self.things.get(m[2])
        if self.party.hosting and m[1] == self.visit and self.game.state == "play" and e is not None and e.alive:
            self.game._safe(e.hurt, number(m[3], 0, 1e7), self.friends[who])

    def _heard_burn(self, who, m):
        """A friend's weapon set a foe alight, or froze it."""
        e = self.things.get(m[2])
        if self.party.hosting and m[1] == self.visit and e is not None and e.alive and m[3] in ("fire", "acid", "cryo"):
            e.__dict__.setdefault("loot_status", {})[m[3]] = {
                "t": number(m[4], 0, 60), "dps": number(m[5], 0, 1e6), "slow": number(m[6], 0, 0.95), "weaken": 0.0,
                "weapon": {"effect": None}, "by": self.friends[who]}

    def _heard_hurt(self, who, m):
        if who == 0 and m[1] == self.visit and self.game.state == "play":
            by = self.things.get(m[3])
            self.game.player.hurt(number(m[2], 0, 1e6), by)

    def _heard_shot(self, who, m):
        if m[1] != self.visit or self.game.state != "play" or len(self.game.bolts) > 200:
            return
        got = [{"pos": place(p), "vel": place(v), "life": number(life, 0, 20), "size": number(size, 0.01, 0.5),
                "colour": tuple(number(c, 0, 4) for c in colour[:3]), "damage": 0.0, "ghost": True}
               for p, v, life, size, colour in m[3][:10]]
        self.game.bolts += got
        self.game.play(m[2] if m[2] in SHOTS else "gunshot", 0.5, at=self.friends[who].pos)

    def _heard_lies(self, who, m):
        if m[1] == self.visit and self.lying is not None:
            self.lying.heard(who, m[2])

    def _heard_dart(self, who, m):
        by, to, g = self.things.get(m[2]), m[3], self.game
        if m[1] != self.visit or g.state != "play" or by is None or len(g.darts) > 100 or \
                to is not None and (who != 0 or to not in self.party.names):
            return
        g.darts.append({"pos": place(m[4]), "vel": place(m[5]), "life": number(m[6], 0, 20), "by": by,
                        "harm": number(m[7], 0, 1e6), "back": to is None,
                        "at": None if to == self.party.me else self.friends[who if to is None else to]})
        g.play("magic_bolt", 0.5, at=g.darts[-1]["pos"])

    def _heard_works(self, who, m):
        w = self.game.works
        if who != 0 or m[1] != self.visit or w is None or self.game.state != "play":
            return
        full = {(r[0], r[1]): r for r in m[2]}
        for p in w.factory.pieces:
            if p.belt or p.kind == "rail":
                continue
            r = full.get((p.x, p.z), (0, 0, None, {}, [], {}))
            box, out, store = _goods(r[3]), [str(n)[:40] for n in r[4][:200]], _goods(r[5])
            p.recipe = _recipe(r[2])
            p.inbox.clear(), p.inbox.update(box)
            p.outbox[:] = out
            p.store.clear(), p.store.update(store)
        for c, e in zip(w.factory.carts, m[3]):
            if type(e["s"]) in (int, float) and w.factory.at(e["x"], e["z"]) is not None and \
                    w.factory.at(e["x"], e["z"]).kind == "rail" and (abs(c.x - e["x"]) + abs(c.z - e["z"]) > 2
                                                                    or c.moving != bool(e["moving"])):
                c.x, c.z = e["x"], e["z"]
                c.from_dict({"d_in": number(e["d_in"], 0, 3, True), "s": number(e["s"], 0, 1),
                             "moving": bool(e["moving"]), "cargo": _goods(e["cargo"])})
        w.factory.made.clear()
        w.factory.made.update(_goods(m[4]))

    # ------------------------------------------------------------------ orders
    def _do_set(self, who, m):
        e = self.things.get(m[2])
        if who == self.party.me or e is None:
            return
        done = {}
        for k, v in m[3].items():
            if k[0] == "_" or k in KEEP or k not in vars(e):
                continue
            old = vars(e)[k]
            if old is None or v is None or type(old) is type(v) or {type(old), type(v)} == {int, float}:
                done[k] = v
        vars(e).update(done)
        with self.everybody(e):
            self.game._safe(e.shared, done, who)

    def _do_flags(self, who, m):
        if who != self.party.me:
            self.game.flags.update({str(k)[:80]: v for k, v in m[2].items()})
            for k in m[3]:
                self.game.flags.pop(k, None)

    def _do_give(self, who, m):
        if who == self.party.me:
            return
        g, w = self.game, dict(m[2])
        name, bits = self.party.names[who], []
        gold, heal = number(w.get("gold", 0), 0, 1e7), number(w.get("heal", 0), 0, 1e7)
        if gold:
            bits.append(f"{int(gold)} gold")
        for k in ("key", "part"):
            if w.get(k) is not None:
                w[k] = str(w[k])[:60]
        item = w.get("item")
        if item is not None and type(item) not in (str, dict):
            raise ValueError("no such item")
        if w.get("gear"):
            from andopy_gui.maker import loot
            weapon = self.weapon(w["gear"])
            if not loot.take(g, weapon, alone=True):
                loot.spawn(g, g.player.pos.copy(), weapon)
            bits.append(weapon["name"])
        g._give(gold=gold, heal=heal, key=w.get("key"), item=item, part=w.get("part"))
        if w.get("key"):
            bits.append(g.key_name(w["key"]))
        if item:
            bits.append(str(item.get("name", "something") if isinstance(item, dict) else item).replace("_", " "))
        if bits:
            g.say(f"{name} finds " + ", ".join(bits) + ", for everybody.")
            g.play("coin" if gold else "pickup", 0.5)

    def _do_spawn(self, who, m):
        from andopy_gui.maker import entities as ent
        from andopy_gui.maker import project as proj
        key, spec = str(m[2])[:100], m[3]
        g = self.game
        if key in self.things or len(self.things) >= MANY or spec["kind"] not in ent.KINDS:
            return
        props = dict(spec.get("props") or {})
        model = spec.get("model")
        if props.get("gear"):
            props["gear"] = self.weapon(props["gear"])
            model = dict(props["gear"]["model"])
        if model is not None and (not isinstance(model, dict) or not isinstance(model.get("asset"), str)):
            raise ValueError("no such model")
        new = proj.new_entity(spec["kind"], place(spec["pos"]), entity_id=str(spec.get("id", ""))[:60],
                              name=net.clean(spec.get("name") or "Thing", 60), model=model,
                              yaw=number(spec.get("yaw", 0.0), -1e6, 1e6))
        new["props"].update(props)
        new["scale"] = number(spec.get("scale", 1.0) or 1.0, 0.05, 20)
        new["script"] = str(spec.get("script") or "")
        if new["script"] and not g.scripts.known(new["script"]):
            raise ValueError("no such script")
        e = g._make(new)
        self.name_it(e, key)
        g.entities.append(e)
        with self.everybody(e):
            g._safe(e.start)

    def _do_fell(self, who, m):
        e = self.things.get(m[2])
        if e is None or not e.alive or who == self.party.me or (who != 0 and e.kind in MOVERS):
            return
        self._fall(e, m[3])

    def _fall(self, e, killer):
        e.health, e.alive, e.flash = 0.0, False, 0.2
        with self.everybody(f"{e.key}/fell"):
            self.game._safe(e.died)
        last = e.__dict__.pop("_struck", None)
        if last is not None and killer == self.party.me:              # (our weapon's own ways with a kill)
            from andopy_gui.maker import loot
            self.game._safe(loot.killed, self.game, e, *last)

    def _do_door(self, who, m):
        it = self.game.level.movers.items[number(m[2], 0, 1 << 20, True)]
        if it["kind"] == "door":
            it["locked"] = False

    def _do_exit(self, who, m):
        if self.game.state == "play":
            self.game._exit(str(m[2])[:80])

    def _do_travel(self, who, m):
        k = number(m[2], 0, len(self.game.project.levels) - 1, True)
        if self.game.state == "play":
            self.game.play("ui_confirm")
            self.begin(k)

    def _do_win(self, who, m):
        if self.game.state == "play":
            self.game._win(str(m[2])[:200])

    def _do_lose(self, who, m):
        if self.game.state == "play":
            self.game._lose(str(m[2])[:200])

    def _do_begin(self, who, m):
        k = number(m[2], 0, len(self.game.project.levels) - 1, True)
        if who == 0:
            self.begin(k)

    def _do_dug(self, who, m):
        g = self.game
        at = [number(v, 0, 1 << 16, True) for v in m[2][:3]]
        if who != self.party.me and g.digging is not None:
            g._safe(g.digging.dig, *at, False)

    def _do_ice(self, who, m):
        g = self.game
        air = g.climate if g.climate is not None else g.block_ice
        if who != self.party.me and air is not None:
            x, y, z = place(m[2])
            r = number(m[3], 0, 12)
            if g.climate is not None:
                air.break_ice((x, y, z), r)
            else:
                air.break_ice(float(x), float(z), int(r))

    def _do_works(self, who, m):
        """Building, and what's put in the machines and taken out of them."""
        w = self.game.works
        if who == self.party.me or w is None:
            return
        what, x, z = m[2], number(m[3], -1 << 20, 1 << 20, True), number(m[4], -1 << 20, 1 << 20, True)
        p = w.factory.at(x, z)
        if what == "place":
            d = number(m[6], 0, 3, True)
            if m[5] == "cart":
                w.add_cart(x, z, d)
            else:
                w.place(str(m[5]), x, z, d)
        elif what == "remove":
            w.remove(x, z)
        elif what == "uncart":
            c = w.factory.cart_at(x, z)
            e = next((e for e in self.game.entities if e.kind == "cart" and e.cart is c), None) if c else None
            if e is not None:
                w.remove_cart(e)
        elif what == "ride":
            c = w.factory.carts[number(m[5], 0, 1 << 16, True)]
            c.rider = bool(m[6])
            if c.rider and not c.moving:
                c.push()
        elif p is None:
            return
        elif what == "recipe":
            p.recipe = _recipe(m[5])
        elif what == "take":
            p.outbox.clear()
            p.store.clear()
        elif what == "put":
            for name, n in _goods(m[5]).items():
                for _ in range(min(n, 200)):
                    if not p.take(name):
                        break

    # ------------------------------------------------------------------ on screen
    def draw(self, r, eye, far):
        """The friends themselves."""
        if not self.on:
            return
        from andopy_gui.maker import activities
        g = self.game
        for f in self.friends.values():
            if not f.here or float(np.linalg.norm(f.pos - eye)) > far:
                continue
            model = self.look(f.who)
            rig = g.models.get(model, "blue", True)
            if f.clip not in rig.clips:
                rig = activities.worker_rig(g, model)
            clip, placed, yaw = f.clip if f.clip in rig.clips else "idle", None, f.yaw
            if f.seen.here and f.standing:               # (their own arms strike, and work)
                clip = clip if clip in ("walk", "run") else "idle"
                placed, yaw = presence.pose(rig, clip, f.t, f.seen), f.seen.facing
            rig.draw(r, procgen.yaw_matrix(*f.pos, yaw), clip=clip, time=f.t, placed=placed)

    def tags(self, f):
        """Their names over their heads."""
        if not self.on or self.game.map2d.on:
            return
        g = self.game
        for o in self.friends.values():
            if not o.here:
                continue
            top = [float(o.pos[0]), float(o.pos[1]) + (2.05 if o.standing else 0.8), float(o.pos[2])]
            at, far = procgen.project(g.cam, f, top), math.dist(top, g.cam.position)
            if at and far < 120:
                text = o.name if o.standing else f"{o.name} (down)"
                together.name_tag(imgui.get_background_draw_list(), at, text, self.party.colour(o.who),
                                  max(9.0, min(16.0, 170 / max(1.0, far))) * g.pad.scale)

    def status(self):
        """Lines of the HUD's status window. True when Leave was pressed."""
        if not self.on:
            return False
        for o in self.friends.values():
            note = ("dropped out" if self.away(o.who) else "on the way" if o.visit != self.visit else
                    "down" if not o.standing else f"{int(o.health)} / {int(o.max_health)}")
            imgui.text_colored((*self.party.colour(o.who), 1.0), f"{o.name}: {note}")
        if not self.game.player.alive:
            imgui.text(f"You're down. Up again in {math.ceil(self.down_t)} s" if self.people() else "You're down.")
        if self.party.waiting:
            imgui.text("Waiting for everybody...")
        if self.game.time - self.leaving < 3.0:              # (it's pressed twice: there's no pause to press it in)
            return imgui.button("Really leave?###leave")
        if imgui.button(("Back to the lobby" if self.party.hosting else "Leave the game") + "###leave"):
            self.leaving = self.game.time
        return False

    def after(self, state, tall=48):
        """The buttons under "Level complete", "You win!" and "Game over"."""
        g, p = self.game, self.party
        if p.hosting:
            if state == "cleared" and imgui.button("Go on", (-1, tall)):
                self.order("begin", g._next)
            if state == "dead" and imgui.button("Try again", (-1, tall)):
                self.order("begin", g.index)
        else:
            imgui.text_disabled("The host goes on when everybody's ready.")
        if imgui.button("Back to the lobby" if p.hosting else "Leave the game", (-1, 40)):
            p.to_lobby()


ORDERS = {k[4:] for k in vars(Company) if k.startswith("_do_")}
HEARD = {k[7:] for k in vars(Company) if k.startswith("_heard_")}


def _goods(d):
    """{thing: how many} somebody sent."""
    return {str(k)[:40]: number(n, 0, 1 << 20, True) for k, n in list(d.items())[:60]}


def _recipe(name):
    from procibattle import work as W
    if name is None:
        return None
    W.recipe(str(name))                       # (raises if there's none)
    return str(name)
