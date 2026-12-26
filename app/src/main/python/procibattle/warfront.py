"""A 2D real-time strategy game's rules, with nothing drawn: bases, workers, armies, fog and missions, for two to four
sides of three peoples who play differently (procibattle.warkinds) on procibattle.warfield's battlefields. Standard
library only.

    from procibattle import warfield, warfront
    w = warfront.World(warfield.generate(seed=4), [dict(people="compact"), dict(people="skarn", ai="normal")], seed=1)
    base = w.of(0, "command")[0]
    w.make(0, base.id, "rigger")                        # "" if it's under way, else why it can't be
    men = [u.id for u in w.units(0)]
    w.order(0, men, ["attack", 40, 30])                 # orders: see ORDERS; queue=True puts it after what they're at
    w.order(0, men[:1], ["build", "depot", 12, 9])
    for _ in range(600): w.step()                       # a tenth of a second each (DT); draw between with u.px, u.py
    for e in w.pop_events(): ...                        # what happened, in order, to show and to hear
    w.sees(0, thing), w.lit(0, x, y), w.known(0, x, y)  # what a side's team sees now, and has ever seen
    w.over, w.won                                       # whether it's finished, and which team has it

Everything a side does goes through do(side, command), where a command is plain data; the methods above only make one
and hand it on. Two copies of a World given the same commands at the same steps stay the same (mark() says so), so
friends can play in lock-step, and to_dict() and restore() save a battle and take it up again.

What decides a fight: who's seen (nobody shoots at what their team can't see, and the low ground can't see the high),
where from (a shot uphill does three quarters), armour (off every hit, so many small hits mind it more), what a weapon's
for (bonus, by tag), and what each people can do that the others can't.
"""

import math
import random
from heapq import heappop, heappush

from . import warfield
from .warkinds import BUILDINGS, FACTIONS, KINDS, ROLES, SHOTS, STUDIES, TRICKS, UNITS

DT = 0.1
CAP = 200                       # the most supply anybody can have
START = dict(ore=50, gas=0, workers=8)
LOAD = {"ore": 5, "rich": 7, "vent": 4}
DIG = {"ore": 2.0, "vent": 1.5}
LOOK = 4                        # steps between looks round (fog)
ORDERS = ("move", "attack", "kill", "follow", "gather", "return", "build", "mend", "hold", "stop", "patrol", "trick")
QUIET = 8.0                     # seconds without a hit before shields come back


class Thing:
    """A unit or a building. spec is what its kind is; px and py are where it was a step ago."""
    __slots__ = ("id", "kind", "owner", "x", "y", "px", "py", "fx", "fy", "hp", "shield", "energy", "ready", "orders",
                 "state", "until", "way", "stuck", "post", "foe", "hit_t", "status", "mode", "load", "inside", "cools",
                 "bx", "by", "built", "queue", "rally", "out", "linked", "tag", "kills", "shot_t", "slot", "node",
                 "born", "spec")

    def __init__(self, id, kind, owner, x, y):
        self.id, self.kind, self.owner = id, kind, owner
        self.x = self.px = float(x)
        self.y = self.py = float(y)
        self.fx, self.fy = 0.0, 1.0                     # which way it faces
        self.spec = s = KINDS[kind]
        self.hp, self.shield, self.energy = float(s["hp"]), float(s["shield"]), s["energy"] * 0.4
        self.ready, self.orders, self.state, self.until = 0, [], "", 0
        self.way, self.stuck, self.post, self.foe = None, 0, None, 0
        self.hit_t, self.shot_t, self.born = -999, -999, 0
        self.status, self.mode, self.load, self.inside, self.cools = {}, "", None, 0, {}
        self.bx = self.by = -1
        self.built, self.queue, self.rally, self.out, self.linked = 1.0, [], None, 0, True
        self.tag, self.kills, self.slot, self.node = "", 0, None, 0

    @property
    def unit(self):
        return self.spec["unit"]

    @property
    def done(self):
        return self.built >= 1.0

    @property
    def title(self):
        return self.spec["title"]

    @property
    def weapon(self):
        if self.mode == "anchor":
            return TRICKS["anchor"]["weapon"]
        if "digger" in self.spec:
            return self.spec["digger"] if self.mode == "burrow" else None
        return None if self.mode == "burrow" or not self.done else self.spec["weapon"]

    @property
    def hidden(self):
        return self.mode == "burrow" or bool(self.spec.get("hides"))

    def has(self, tag):
        return tag in self.spec["tags"]


class Node:
    """Ore or a vent. user is the worker at it, tap the building on a vent."""
    __slots__ = ("id", "kind", "x", "y", "w", "h", "amount", "rich", "user", "tap", "full")

    def __init__(self, id, d):
        self.id, self.kind, self.x, self.y, self.w, self.h = id, d["kind"], d["x"], d["y"], d["w"], d["h"]
        self.amount, self.rich, self.user, self.tap = d["amount"], bool(d.get("rich")), 0, 0
        self.full = d["amount"]

    @property
    def centre(self):
        return self.x + self.w / 2, self.y + self.h / 2


class Side:
    """One player: their people, what they have and know."""

    def __init__(self, index, d):
        self.index, self.people, self.team = index, d.get("people", "compact"), d.get("team", index)
        self.name = d.get("name") or FACTIONS[self.people]["title"]
        self.ore, self.gas = float(d.get("ore", START["ore"])), float(d.get("gas", START["gas"]))
        self.ai = d.get("ai")
        self.bonus = float(d.get("bonus", {"easy": 0.8, "brutal": 1.33}.get(self.ai, 1.0)))
        self.start = d.get("start", index)
        self.known, self.out = {}, False                # known: study -> level
        self.used = self.cap = 0
        self.tally = dict(ore=0, gas=0, made=0, lost=0, killed=0, razed=0, orders=0)
        self.limit = d.get("limit")                     # the kinds this side may make, if not all (missions)

    @property
    def roles(self):
        return ROLES[self.people]


class Flow:
    """The way to a place from anywhere on foot, worked out only as far as somebody's asked."""

    def __init__(self, world, goals):
        self.w, self.dist, self.heap, self.sure = world, {}, [], set()
        for g in goals:
            self.dist[g] = 0
            heappush(self.heap, (0, g))

    def reach(self, cell):
        """Whether there's a way from a cell; works it out if need be."""
        sure, dist, heap = self.sure, self.dist, self.heap
        if cell in sure:
            return True
        bar, near, n = self.w.bar, self.w.tight, self.w.n
        while heap:
            d, c = heappop(heap)
            if c in sure:
                continue
            sure.add(c)
            x, y = c
            up, down, left, right = not bar[y - 1][x], not bar[y + 1][x], not bar[y][x - 1], not bar[y][x + 1]
            for ok, a, b, k in ((up, x, y - 1, 10), (down, x, y + 1, 10), (left, x - 1, y, 10), (right, x + 1, y, 10),
                                (up and left, x - 1, y - 1, 14), (up and right, x + 1, y - 1, 14),
                                (down and left, x - 1, y + 1, 14), (down and right, x + 1, y + 1, 14)):
                if ok and 0 < a < n - 1 and 0 < b < n - 1 and not bar[b][a]:
                    v = d + k + near[b][a]
                    if v < dist.get((a, b), 1 << 30):
                        dist[(a, b)] = v
                        heappush(heap, (v, (a, b)))
            if c == cell:
                return True
        return False

    def next(self, cell):
        """The cell to go to from one that can be reached."""
        x, y = cell
        bar, best, at = self.w.bar, self.dist[cell], cell
        for a, b in ((x, y - 1), (x, y + 1), (x - 1, y), (x + 1, y), (x - 1, y - 1), (x + 1, y - 1), (x - 1, y + 1),
                     (x + 1, y + 1)):
            if (a, b) in self.sure and self.dist[(a, b)] < best and not bar[y][a] and not bar[b][x]:
                best, at = self.dist[(a, b)], (a, b)
        return at


def _spans(r):
    """Half the width of a disc of radius r on each row, from -int(r) to int(r)."""
    k = int(r)
    return [(j, int(math.sqrt(max(0.0, r * r - j * j)))) for j in range(-k, k + 1)]


class World:
    """A battle (see the module doc). sides: dicts of people, team, ai (None, "easy", "normal", "hard" or "brutal"),
    name, ore, gas, start (which of the field's), bonus (their income) and limit. story: see _tell()."""

    def __init__(self, field, sides, seed=0, story=(), goals=(), bases=True, last=True):
        self.field, self.n, self.seed = field, field.n, seed
        self.rng = random.Random(f"warfront {seed}")
        self.sides = [Side(i, d) for i, d in enumerate(sides)]
        self.t, self.ids = 0, 0
        self.things, self.nodes = {}, {}
        self.events, self.shots, self.zones = [], [], []
        self.over, self.won, self.last = False, None, last      # last: the last team with a building has won
        self.story, self.told, self.flags = [dict(s) for s in story], {}, {}
        self.goals = [dict(g) for g in goals]
        self.version = 0
        self._flows, self._spans = {}, {}
        n = self.n
        self.lv = [[field.level(x, y) for x in range(n)] for y in range(n)]
        self._upto = [[sum(1 << x for x in range(n) if self.lv[y][x] <= k) for y in range(n)] for k in range(3)]
        teams = sorted({s.team for s in self.sides})
        self.teams = teams
        self.seen = {t: [0] * n for t in teams}                 # rows of bits: what each team sees, has seen, and
        self.ever = {t: [0] * n for t in teams}                 # would see the hidden in
        self.keen = {t: [0] * n for t in teams}
        self.recall = {t: {} for t in teams}     # foes' buildings as last seen: id: (kind, x, y, owner)
        self.mat = [0] * n                                      # the Skarn's mat, by rows
        for d in field.nodes:
            self.ids += 1
            self.nodes[self.ids] = Node(self.ids, d)
        self._ground()
        self.minds = []
        if bases:
            for s in self.sides:
                self._settle(s)
        from .warmind import Mind
        self.minds = [Mind(s.index, s.ai) for s in self.sides if s.ai]
        self._joined()
        self._look()

    def _settle(self, side):
        x, y = self.field.starts[side.start]
        home = self.add(side.index, side.roles["home"], x, y)
        near = sorted((k for k in self.nodes.values() if k.kind == "ore"),
                      key=lambda k: (k.centre[0] - x) ** 2 + (k.centre[1] - y) ** 2)[:8]
        for i in range(START["workers"]):
            k = near[i % len(near)] if near else None
            a = (k.centre[0] - x, k.centre[1] - y) if k else (0.0, 1.0)
            d = math.sqrt(a[0] ** 2 + a[1] ** 2) or 1.0
            u = self.add(side.index, side.roles["worker"], x + a[0] / d * 3.6, y + a[1] / d * 3.6)
            if k:
                u.orders = [["gather", k.id]]
        return home

    # ------------------------------------------------------------------------------------------------- asking

    @property
    def time(self):
        return self.t * DT

    def units(self, side=None):
        return [t for t in self.things.values() if t.spec["unit"] and (side is None or t.owner == side)]

    def of(self, side, *kinds, done=False):
        """A side's things of some kinds (all of them, with none named)."""
        return [t for t in self.things.values() if t.owner == side and (not kinds or t.kind in kinds)
                and (not done or t.built >= 1.0)]

    def count(self, side, kind, coming=True):
        """How many of a kind a side has, with what's being made."""
        k = sum(1 for t in self.things.values() if t.owner == side and t.kind == kind and (coming or t.built >= 1.0))
        if coming and kind in UNITS:
            at = UNITS[kind]["at"]
            k += sum(UNITS[kind]["count"] for t in self.things.values() if t.owner == side and t.kind == at
                     for q in t.queue if q[0] == kind)
        return k

    def ally(self, a, b):
        return self.sides[a].team == self.sides[b].team

    def lit(self, side, x, y):
        x, y = int(x), int(y)
        return 0 <= x < self.n and 0 <= y < self.n and bool(self.seen[self.sides[side].team][y] >> x & 1)

    def known(self, side, x, y):
        x, y = int(x), int(y)
        return 0 <= x < self.n and 0 <= y < self.n and bool(self.ever[self.sides[side].team][y] >> x & 1)

    def sees(self, side, t):
        """Whether a side's team sees a thing now."""
        team = self.sides[side].team
        if self.sides[t.owner].team == team:
            return True
        if t.inside:
            return False
        rows, x, y = self.seen[team], int(t.x), int(t.y)
        if not t.spec["unit"]:
            m = ((1 << t.spec["w"]) - 1) << t.bx
            if not any(rows[b] & m for b in range(t.by, t.by + t.spec["h"])):
                return False
        elif not rows[y] >> x & 1:
            return False
        return not t.hidden or bool(self.keen[team][y] >> x & 1)

    def gap(self, a, b):
        """How far it is from one thing's edge to another's."""
        if a.spec["unit"] and b.spec["unit"]:
            return math.sqrt((a.x - b.x) ** 2 + (a.y - b.y) ** 2) - a.spec["size"] - b.spec["size"]
        if not a.spec["unit"]:
            a, b = b, a
        if not a.spec["unit"]:
            return math.sqrt((a.x - b.x) ** 2 + (a.y - b.y) ** 2) - a.spec["size"] - b.spec["size"]
        return self._off(a.x, a.y, b.bx, b.by, b.spec["w"], b.spec["h"]) - a.spec["size"]

    @staticmethod
    def _off(x, y, bx, by, w, h):
        dx = bx - x if x < bx else x - bx - w if x > bx + w else 0.0
        dy = by - y if y < by else y - by - h if y > by + h else 0.0
        return math.sqrt(dx * dx + dy * dy)

    def level_of(self, side, study):
        return self.sides[side].known.get(study, 0)

    def cost(self, what, side=None):
        """(ore, gas) of a kind, or of a side's next level of a study."""
        if what in KINDS:
            return KINDS[what]["ore"], KINDS[what]["gas"]
        s, k = STUDIES[what], self.level_of(side, what) if side is not None else 0
        return s["ore"] + s.get("more", 0) * k, s["gas"] + s.get("more", 0) * k

    def pace(self, u):
        """How fast a unit goes, in cells a second."""
        v = u.spec["speed"]
        for study, k in self.sides[u.owner].known.items():
            v *= STUDIES[study].get("speeds", {}).get(u.kind, 1.0)
        if "surge" in u.status:
            v *= 1.45
        if "mire" in u.status and not u.spec["air"]:
            v *= 0.5
        if u.spec["people"] == "skarn" and not u.spec["air"] and self.mat[int(u.y)] >> int(u.x) & 1:
            v *= 1.25
        return v

    def reach_of(self, u, weapon=None):
        w = weapon or u.weapon
        r = w["range"]
        for study in self.sides[u.owner].known:
            r += STUDIES[study].get("reaches", {}).get(u.kind, 0.0)
        return r

    def armour(self, t):
        return t.spec["armour"] + (self.level_of(t.owner, "plating") if t.spec["unit"] else 0)

    def damage(self, u, weapon, to):
        """What one hit of a weapon does to a thing, before shields."""
        k = self.level_of(u.owner, "weapons") if u.spec["unit"] else 0
        d = weapon["dmg"] + sum(v for tag, v in weapon["bonus"].items() if tag in to.spec["tags"])
        d += k * max(1.0, float(int(d * 0.1 + 0.5)))
        if weapon["range"] > 1 and not u.spec["air"] and not to.spec["air"] and \
                self.lv[int(to.y)][int(to.x)] > self.lv[int(u.y)][int(u.x)]:
            d *= 0.75
        return max(1.0, d - self.armour(to))

    # -- what can be done, and why not

    def cant_make(self, side, b, what):
        """Why a building can't start on a unit ("" if it can)."""
        s, spec = self.sides[side], UNITS.get(what)
        if b is None or b.owner != side or spec is None or what not in b.spec.get("makes", ()):
            return "It can't make that"
        if not b.done:
            return "It isn't finished"
        why = self.lacks(side, what)
        if why:
            return why
        if len(b.queue) >= 5:
            return "It has enough to do"
        if s.ore < spec["ore"]:
            return "Not enough ore"
        if s.gas < spec["gas"]:
            return "Not enough gas"
        if s.used + spec["supply"] * spec["count"] > s.cap:
            return "Not enough supply" if s.cap < CAP else "That's as many as can be led"
        return ""

    def lacks(self, side, what):
        """What a side has yet to build for a kind ("" if nothing)."""
        s = self.sides[side]
        if s.limit is not None and what not in s.limit:
            return "Not on this battlefield"
        for need in KINDS[what]["needs"]:
            if not self.of(side, need, done=True):
                what = BUILDINGS[need]["title"].lower()
                return f"Needs {'an' if what[0] in 'aeiou' else 'a'} {what}"
        return ""

    def cant_study(self, side, b, what):
        s = self.sides[side]
        if b is None or b.owner != side or what not in b.spec.get("studies", ()):
            return "It can't study that"
        if not b.done:
            return "It isn't finished"
        k = self.level_of(side, what)
        if k >= STUDIES[what]["levels"]:
            return "There's no more to learn"
        if any(q[0] == what for t in self.of(side, b.kind) for q in t.queue):
            return "It's being studied"
        if s.limit is not None and what not in s.limit:
            return "Not on this battlefield"
        if len(b.queue) >= 5:
            return "It has enough to do"
        ore, gas = self.cost(what, side)
        return "Not enough ore" if s.ore < ore else "Not enough gas" if s.gas < gas else ""

    def spot(self, kind, x, y):
        """The top left cell of a building put with its middle about x, y (on the vent there, if it taps one)."""
        s = BUILDINGS[kind]
        if s["taps"]:
            for k in self.nodes.values():
                if k.kind == "vent" and k.x - 1 <= x <= k.x + k.w + 1 and k.y - 1 <= y <= k.y + k.h + 1:
                    return k.x, k.y
        return int(x - (s["w"] - 1) / 2), int(y - (s["h"] - 1) / 2)

    def cant_build(self, side, kind, x, y, pay=True, builder=0):
        """Why a building can't go with its middle about x, y ("" if it can)."""
        s, spec = self.sides[side], BUILDINGS.get(kind)
        if spec is None or spec["people"] != s.people:
            return "That can't be built"
        why = self.lacks(side, kind)
        if why:
            return why
        if pay and s.ore < spec["ore"]:
            return "Not enough ore"
        if pay and s.gas < spec["gas"]:
            return "Not enough gas"
        bx, by = self.spot(kind, x, y)
        w, h = spec["w"], spec["h"]
        if spec["taps"]:
            k = next((k for k in self.nodes.values() if k.kind == "vent" and (k.x, k.y) == (bx, by)), None)
            return "It has to stand on a vent" if k is None else "There's one there" if k.tap else ""
        if not (1 <= bx and bx + w < self.n and 1 <= by and by + h < self.n):
            return "There's no room"
        lv = self.lv[by][bx]
        for b in range(by, by + h):
            for a in range(bx, bx + w):
                if self.bar[b][a]:
                    return "Something's in the way"
                v = self.field.h[b][a]
                if v != int(v) or self.lv[b][a] != lv:
                    return "The ground isn't level"
        if not self.known(side, x, y):
            return "Nobody's seen it"
        if spec["home"]:
            for k in self.nodes.values():
                if k.x - 2 < bx + w and bx < k.x + k.w + 2 and k.y - 2 < by + h and by < k.y + k.h + 2:
                    return "Too close to the ore"
        for u in self.things.values():
            if u.spec["unit"] and not u.spec["air"] and u.id != builder and (u.owner != side or u.mode) and \
                    bx - 0.4 < u.x < bx + w + 0.4 and by - 0.4 < u.y < by + h + 0.4:
                return "Somebody's in the way"
        return ""

    # ------------------------------------------------------------------------------------------------- commands

    def order(self, side, ids, order, queue=False):
        return self.do(side, dict(do="order", ids=list(ids), order=list(order), queue=bool(queue)))

    def make(self, side, at, what):
        return self.do(side, dict(do="make", id=at, what=what))

    def study(self, side, at, what):
        return self.do(side, dict(do="study", id=at, what=what))

    def do(self, side, c):
        """Carries out a side's command: "" if it's under way, else why it isn't."""
        if self.over or not 0 <= side < len(self.sides) or self.sides[side].out or not isinstance(c, dict):
            return "It's over"
        s = self.sides[side]
        s.tally["orders"] += 1
        what = c.get("do")
        if what == "order":
            return self._ordered(side, c)
        if what == "leave":
            self._leave(s)
            return ""
        b = self.things.get(c.get("id"))
        if b is None or b.owner != side or b.spec["unit"]:
            return "It's gone"
        if what == "make":
            why = self.cant_make(side, b, c.get("what"))
            if not why:
                spec = UNITS[c["what"]]
                s.ore, s.gas = s.ore - spec["ore"], s.gas - spec["gas"]
                b.queue.append([c["what"], 0.0])
                s.used += spec["supply"] * spec["count"]
            return why
        if what == "study":
            why = self.cant_study(side, b, c.get("what"))
            if not why:
                ore, gas = self.cost(c["what"], side)
                s.ore, s.gas = s.ore - ore, s.gas - gas
                b.queue.append([c["what"], 0.0])
            return why
        if what == "undo":                              # takes back the last of its queue, or the k-th
            k = c.get("k", len(b.queue) - 1)
            if not isinstance(k, int) or not 0 <= k < len(b.queue):
                return "There's nothing to take back"
            q = b.queue.pop(k)
            ore, gas = self.cost(q[0], side)
            s.ore, s.gas = s.ore + ore, s.gas + gas
            return ""
        if what == "rally":
            at = c.get("on") or 0
            if at in self.nodes or at in self.things:
                b.rally = ["on", at]
            elif isinstance(c.get("x"), (int, float)) and isinstance(c.get("y"), (int, float)):
                b.rally = ["at", float(c["x"]), float(c["y"])]
            else:
                b.rally = None
            return ""
        if what == "out":                               # the Lattice: which beacon new units come out at
            to = self.things.get(c.get("at"))
            if s.people != "lattice" or to is not None and (to.owner != side or to.kind not in ("beacon", "core")):
                return "They can't come out there"
            b.out = to.id if to is not None and to.id != b.id else 0
            return ""
        if what == "salvage":
            if not b.done:                              # not finished: all but a quarter of it comes back
                share = 0.75
            else:
                share = FACTIONS[s.people]["salvage"] * b.hp / b.spec["hp"]
            for q in list(b.queue):
                self.do(side, dict(do="undo", id=b.id, k=0))
            s.ore, s.gas = s.ore + int(b.spec["ore"] * share), s.gas + int(b.spec["gas"] * share)
            self._gone(b, None)
            return ""
        return "That can't be done"

    def _ordered(self, side, c):
        o, ids = c.get("order"), c.get("ids")
        if not isinstance(o, list) or not o or o[0] not in ORDERS or not isinstance(ids, list):
            return "That can't be done"
        us = [self.things[i] for i in ids if i in self.things]
        us = [u for u in us if u.owner == side and u.spec["unit"]]
        if not us:
            return "It's gone"
        o, what, n = list(o), o[0], self.n
        if what in ("move", "attack", "patrol"):
            if len(o) != 3 or not all(isinstance(v, (int, float)) for v in o[1:]):
                return "That can't be done"
            o[1:] = [min(n - 1.5, max(1.5, float(v))) for v in o[1:]]
        elif what in ("kill", "follow", "mend"):
            t = self.things.get(o[1] if len(o) > 1 else 0)
            if t is None or what == "kill" and (self.ally(side, t.owner) or not self.sees(side, t)):
                return "There's nothing there"
        elif what == "gather":
            if len(o) < 2 or o[1] not in self.nodes:
                return "There's nothing there"
        elif what == "build":
            if len(o) != 4 or o[1] not in BUILDINGS:
                return "That can't be built"
            us = [u for u in us if u.spec.get("worker")][:1]
            if not us:
                return "Only workers build"
            why = self.cant_build(side, o[1], o[2], o[3], builder=us[0].id)
            if why:
                return why
        elif what == "trick":
            return self._tricked(side, us, o, c.get("queue"))
        put, why = 0, ""
        slots = self._places(us, o[1], o[2]) if what in ("move", "attack") and len(us) > 1 else {}
        for u in us:
            worker = u.spec.get("worker")
            if what in ("gather", "return") and not worker or what == "mend" and not u.spec.get("mends"):
                if what == "gather":                    # (the soldiers in a crowd walk there)
                    k = self.nodes[o[1]]
                    self._give(u, ["move", *k.centre], c.get("queue"))
                continue
            if what in ("stop", "hold"):
                self._stop(u)
                if what == "hold":
                    u.orders = [["hold"]]
                put += 1
                continue
            if u.mode and what in ("move", "attack", "follow", "patrol"):       # out of the ground, and off
                self._mode(u, "")
            mine = list(o)
            if what in slots or u.id in slots:
                mine = [what, *slots[u.id]]
            if what == "patrol":
                mine = ["patrol", o[1], o[2], u.x, u.y]
            self._give(u, mine, c.get("queue"))
            put += 1
        return "" if put else why or "They can't do that"

    def _give(self, u, order, queue=False):
        if queue and u.orders and u.orders[0][0] not in ("hold", "gather", "return"):
            if len(u.orders) < 12:
                u.orders.append(order)
            return
        self._stop(u)
        u.orders = [order]

    def _stop(self, u):
        if u.inside:                                    # (out of the works)
            u.inside = 0
        if u.node and u.node in self.nodes and self.nodes[u.node].user == u.id:
            self.nodes[u.node].user = 0
        if u.state == "dig":
            u.until = 0
        u.orders, u.state, u.way, u.stuck, u.foe, u.post, u.node = [], "", None, 0, 0, None, 0

    def _places(self, us, x, y):
        """Where each of a crowd goes: as they stand to one another, drawn in close round the place."""
        ground = [u for u in us if not u.spec["air"]] or us
        cx, cy = sum(u.x for u in ground) / len(ground), sum(u.y for u in ground) / len(ground)
        area = sum(u.spec["size"] ** 2 for u in us)
        wide = 1.5 * math.sqrt(area) + 0.3
        far = max(0.1, max(math.sqrt((u.x - cx) ** 2 + (u.y - cy) ** 2) for u in us))
        k, out = min(1.0, wide / far), {}
        for u in us:
            a, b = x + (u.x - cx) * k, y + (u.y - cy) * k
            if not u.spec["air"] and (not self.open(a, b) or not self._clear(x, y, a, b)):
                a, b = x, y
            out[u.id] = (min(self.n - 1.5, max(1.5, a)), min(self.n - 1.5, max(1.5, b)))
        return out

    # -- tricks

    def cant_trick(self, u, trick, x=None, y=None, on=None):
        """Why a unit can't do a trick ("" if it can). Out of reach isn't why: it goes there first."""
        s = TRICKS.get(trick)
        if s is None or trick not in u.spec["tricks"]:
            return "They can't do that"
        if s.get("study") and u.kind not in s.get("free", ()) and not self.level_of(u.owner, s["study"]):
            return "That has to be studied first"
        if u.energy < s.get("energy", 0):
            return "Not enough energy"
        if u.cools.get(trick, 0) > self.t:
            return "Not yet"
        if s["on"] == "self" and s.get("hurts", 0) >= u.hp:
            return "It would kill them"
        if s["on"] in ("foe", "friend"):
            t = self.things.get(on)
            if t is None or not t.done or t is u or (s["on"] == "foe") == self.ally(u.owner, t.owner):
                return "Not on that"
            if s["on"] == "foe" and not self.sees(u.owner, t):
                return "It can't be seen"
            if trick in ("mend", "tend") and (not t.has("living") or t.hp >= t.spec["hp"]):
                return "It needs no mending"
            if trick == "aegis" and not t.spec["shield"]:
                return "It has no shield"
        elif s["on"] == "ground":
            if x is None or not (1 <= x < self.n - 1 and 1 <= y < self.n - 1):
                return "Not there"
            if trick == "step" and (not self.open(x, y) or not self.lit(u.owner, x, y)):
                return "Not there"
        return ""

    def _tricked(self, side, us, o, queue):
        """["trick", name], with x, y or an id: by everybody for "self" and "mode", else by whoever's best placed."""
        if len(o) < 2 or o[1] not in TRICKS or not all(isinstance(v, (int, float)) for v in o[2:]):
            return "That can't be done"
        trick, s = o[1], TRICKS[o[1]]
        us = [u for u in us if trick in u.spec["tricks"]]
        args = dict(x=o[2], y=o[3]) if s["on"] == "ground" and len(o) == 4 else dict(on=o[2]) if \
            s["on"] in ("foe", "friend") and len(o) == 3 else {}
        if s["on"] not in ("self", "mode") and not args:
            return "Where?"
        why, able = "They can't do that", []
        for u in us:
            no = self.cant_trick(u, trick, **args)
            if no:
                why = no
            else:
                able.append(u)
        if not able:
            return why
        if s["on"] == "mode":                           # all in, or all out
            to = "" if all(u.mode == trick for u in able) else trick
            for u in able:
                if u.mode != to:
                    self._stop(u)
                    self._mode(u, to)
            return ""
        if s["on"] == "self":
            for u in able:
                self._trick(u, trick)
            return ""
        if trick != "step":                             # one's enough: the nearest, and the one with most to give
            t = self.things.get(o[2]) if "on" in args else None
            x, y = (t.x, t.y) if t is not None else (o[2], o[3])
            able = [min(able, key=lambda u: ((u.x - x) ** 2 + (u.y - y) ** 2 - u.energy * 0.1, u.id))]
        spots = self._places(able, o[2], o[3]) if trick == "step" and len(able) > 1 else {}
        for u in able:
            order = ["trick", trick, *spots.get(u.id, o[2:])]
            self._give(u, order, queue)
        return ""

    def _mode(self, u, to):
        u.mode = to
        u.until = self.t + int(TRICKS["anchor" if u.kind == "bastion" else "burrow"]["takes"] / DT)
        self.events.append(("mode", u.id, to))

    def _trick(self, u, trick, x=0.0, y=0.0, on=None):
        s = TRICKS[trick]
        u.energy -= s.get("energy", 0)
        if s.get("cool"):
            u.cools[trick] = self.t + int(s["cool"] / DT)
        self.events.append(("trick", u.id, trick, x if on is None else on.x, y if on is None else on.y))
        if trick == "surge":
            u.hp -= s["hurts"]
            u.status["surge"] = self.t + int(s["lasts"] / DT)
        elif trick == "broadside":
            self.zones.append(dict(kind="broadside", x=x, y=y, r=s["splash"], owner=u.owner, by=u.id, dmg=s["dmg"],
                                   until=self.t + int(s["wait"] / DT)))
        elif trick == "mire":
            self.zones.append(dict(kind="mire", x=x, y=y, r=s["splash"], owner=u.owner, by=u.id, dmg=0,
                                   until=self.t + int(s["lasts"] / DT)))
        elif trick == "mend":
            on.status["mend"] = self.t + int(s["lasts"] / DT)
        elif trick == "aegis":
            on.status["aegis"] = self.t + int(s["lasts"] / DT)
            on.shield += s["gives"]
        elif trick == "unmake":
            self._hurt(on, float(s["dmg"]), u)
        elif trick == "step":
            u.x, u.y, u.way = x, y, None
            u.px, u.py = x, y                           # (it isn't seen to cross)

    # ------------------------------------------------------------------------------------------------- the ground

    def _ground(self):
        """What bars the way on foot, where it's tight, and which parts can be walked between."""
        n, wall = self.n, self.field.wall
        self.bar = [bytearray(1 if wall[y][x] else 0 for x in range(n)) for y in range(n)]
        for k in self.nodes.values():
            for y in range(k.y, k.y + k.h):
                for x in range(k.x, k.x + k.w):
                    self.bar[y][x] = 1
        for b in self.things.values():
            if not b.spec["unit"]:
                for y in range(b.by, b.by + b.spec["h"]):
                    for x in range(b.bx, b.bx + b.spec["w"]):
                        self.bar[y][x] = 1
        self._parts()

    def _parts(self):
        n, bar = self.n, self.bar
        self.version += 1
        self._flows.clear()
        self.tight = [bytearray(n) for _ in range(n)]
        for y in range(1, n - 1):
            a, b, c, row = bar[y - 1], bar[y], bar[y + 1], self.tight[y]
            for x in range(1, n - 1):
                if a[x] or c[x] or b[x - 1] or b[x + 1] or a[x - 1] or a[x + 1] or c[x - 1] or c[x + 1]:
                    row[x] = 5
        self.part = part = [[0] * n for _ in range(n)]
        k = 0
        for y0 in range(1, n - 1):
            for x0 in range(1, n - 1):
                if bar[y0][x0] or part[y0][x0]:
                    continue
                k += 1
                part[y0][x0], todo = k, [(x0, y0)]
                while todo:
                    x, y = todo.pop()
                    for a, b in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if not bar[b][a] and not part[b][a] and 0 < a < n - 1 and 0 < b < n - 1:
                            part[b][a] = k
                            todo.append((a, b))

    def open(self, x, y):
        x, y = int(x), int(y)
        return 0 < x < self.n - 1 and 0 < y < self.n - 1 and not self.bar[y][x]

    def _clear(self, ax, ay, bx, by):
        """Whether a straight walk between two places meets nothing."""
        dx, dy, bar = bx - ax, by - ay, self.bar
        k = int(max(abs(dx), abs(dy)) * 3) + 1
        dx, dy = dx / k, dy / k
        for i in range(1, k + 1):
            if bar[int(ay + dy * i)][int(ax + dx * i)]:
                return False
        return True

    def _free(self, x, y, part=0, far=40, by=None):
        """The cell nearest to a place that can be stood on (and walked to from a part of the ground), on the side
        that by is on."""
        cx, cy, n = min(self.n - 2, max(1, int(x))), min(self.n - 2, max(1, int(y))), self.n
        best = None
        for r in range(far):
            if best is not None and r * r > best[0]:
                break
            for a in range(cx - r, cx + r + 1):
                for b in ((cy - r, cy + r) if a not in (cx - r, cx + r) else range(cy - r, cy + r + 1)):
                    if 0 < a < n - 1 and 0 < b < n - 1 and not self.bar[b][a] and (not part or self.part[b][a] == part):
                        d = (a + 0.5 - x) ** 2 + (b + 0.5 - y) ** 2
                        if by is not None:
                            d += ((a + 0.5 - by[0]) ** 2 + (b + 0.5 - by[1]) ** 2) * 0.002
                        if best is None or d < best[0]:
                            best = (d, a, b)
        return (best[1], best[2]) if best else None

    def _flow(self, key, goals):
        f = self._flows.get(key)
        if f is None:
            if len(self._flows) > 60:
                self._flows.pop(next(iter(self._flows)))
            f = self._flows[key] = Flow(self, goals())
        return f

    def _rim(self, bx, by, w, h):
        return [(x, y) for y in range(by - 1, by + h + 1) for x in range(bx - 1, bx + w + 1)
                if not (by <= y < by + h and bx <= x < bx + w) and self.open(x, y)]

    # ------------------------------------------------------------------------------------------------- going places

    def _go(self, u, x, y, rect=None):
        """A step towards a place, or up to a rectangle of cells (bx, by, w, h). True if it's there, or can't get any
        nearer."""
        step = self.pace(u) * DT
        if u.spec["air"]:
            dx, dy = x - u.x, y - u.y
            d = math.sqrt(dx * dx + dy * dy)
            if d <= step:
                u.x, u.y = x, y
                return True
            u.fx, u.fy = dx / d, dy / d
            u.x, u.y = u.x + u.fx * step, u.y + u.fy * step
            return False
        cx, cy = int(u.x), int(u.y)
        if self.bar[cy][cx]:                            # shut in by something built: out, by the nearest way
            to = self._free(u.x, u.y)
            if to:
                u.x, u.y, u.way = to[0] + 0.5, to[1] + 0.5, None
            return False
        if u.way is None or u.way[2] <= self.t or u.way[3] != self.version:
            at = self._way(u, cx, cy, x, y, rect)
            if at is None:
                return True
            u.way = [at[0], at[1], self.t + 4, self.version]
        dx, dy = u.way[0] - u.x, u.way[1] - u.y
        d = math.sqrt(dx * dx + dy * dy)
        if d < 1e-6:
            u.way = None
            return rect is None                         # (as near as can be got)
        u.fx, u.fy = dx / d, dy / d
        if d <= step:
            u.x, u.y, last = u.way[0], u.way[1], u.way[:2] == [x, y]
            u.way, u.stuck = None, 0
            return last and rect is None
        ax, ay = u.x + u.fx * step, u.y + u.fy * step
        bar = self.bar
        if bar[int(ay)][int(ax)]:
            if not bar[cy][int(ax)]:
                ay = u.y
            elif not bar[int(ay)][cx]:
                ax = u.x
            else:
                ax, ay = u.x, u.y
            u.way = None
        u.x, u.y = ax, ay
        return False

    def _way(self, u, cx, cy, x, y, rect):
        """Where to head for next: as far along the way as can be walked to straight."""
        if rect is None:
            if (x - u.x) ** 2 + (y - u.y) ** 2 < 100 and self._clear(u.x, u.y, x, y):
                return [x, y]
            gx, gy = int(x), int(y)
            here = self.part[cy][cx]
            if self.bar[gy][gx] or self.part[gy][gx] != here:
                at = self._free(x, y, here, by=(u.x, u.y))
                if at is None or at == (cx, cy):
                    return None
                gx, gy = at
            flow = self._flow((gx, gy), lambda: [(gx, gy)])
        else:
            flow = self._flow(("rim",) + tuple(rect), lambda: self._rim(*rect))
        c = (cx, cy)
        if not flow.reach(c):
            if rect is None:
                return None
            at = self._free(x, y, self.part[cy][cx], by=(u.x, u.y))  # (as near as may be)
            return None if at is None or at == c else [at[0] + 0.5, at[1] + 0.5]
        if flow.dist[c] == 0:
            if rect is None:
                return [cx + 0.5, cy + 0.5]
            bx, by, w, h = rect                         # beside it: right up to it
            px = min(cx + 0.92, max(cx + 0.08, min(bx + w, max(bx, u.x))))
            py = min(cy + 0.92, max(cy + 0.08, min(by + h, max(by, u.y))))
            return None if (px - u.x) ** 2 + (py - u.y) ** 2 < 4e-4 else [px, py]
        best = None
        for _ in range(7):
            c = flow.next(c)
            if best is not None and not self._clear(u.x, u.y, c[0] + 0.5, c[1] + 0.5):
                break
            best = c
            if flow.dist[c] == 0:
                break
        return [best[0] + 0.5, best[1] + 0.5]

    def _apart(self):
        """Keeps units from standing in each other."""
        boxes = {}
        for u in self.things.values():
            s = u.spec
            if not s["unit"] or u.inside or u.mode == "burrow":
                continue
            if u.state in ("go", "dig", "back") and u.orders and u.orders[0][0] == "gather":
                continue                                # (workers at their round squeeze past each other)
            boxes.setdefault((int(u.x) >> 1, int(u.y) >> 1, s["air"]), []).append(u)
        for (bx, by, air), here in boxes.items():
            near = list(here)
            for a, b in ((1, 0), (0, 1), (1, 1), (1, -1)):
                near += boxes.get((bx + a, by + b, air), ())
            for i, u in enumerate(here):
                for v in near[i + 1:]:
                    dx, dy = v.x - u.x, v.y - u.y
                    want = u.spec["size"] + v.spec["size"]
                    if not u.orders and not v.orders:   # they stand easy when there's nothing to do
                        want *= 1.3
                    d2 = dx * dx + dy * dy
                    if d2 >= want * want:
                        continue
                    d = math.sqrt(d2)
                    if d < 1e-3:
                        dx, dy, d = (0.6, 0.8, 1.0) if u.id < v.id else (-0.6, -0.8, 1.0)
                        over = want
                    else:
                        over = want - d
                    fu, fv = self._fixed(u), self._fixed(v)
                    if fu and fv:
                        continue
                    k = min(over, 0.24) / d
                    a, b = (0.0, 1.0) if fu else (1.0, 0.0) if fv else (0.5, 0.5)
                    self._shove(u, -dx * k * a, -dy * k * a)
                    self._shove(v, dx * k * b, dy * k * b)

    def _fixed(self, u):
        return bool(u.mode) or u.orders and (u.orders[0][0] in ("hold",) or u.state == "build") or \
            self.t - u.shot_t < 3 and u.spec["weapon"] is not None and u.spec["weapon"]["range"] < 1

    def _shove(self, u, dx, dy):
        x, y = u.x + dx, u.y + dy
        if u.spec["air"]:
            u.x, u.y = min(self.n - 1.1, max(1.1, x)), min(self.n - 1.1, max(1.1, y))
        elif not self.bar[int(y)][int(x)]:
            u.x, u.y = x, y

    # ------------------------------------------------------------------------------------------------- each step

    def step(self):
        """A tenth of a second."""
        if self.over:
            return
        self.t += 1
        for m in self.minds:
            if not self.sides[m.side].out:
                m.think(self)
        self._sort()
        for t in list(self.things.values()):
            if t.id not in self.things:
                continue
            t.px, t.py = t.x, t.y
            if t.spec["unit"]:
                self._unit(t)
            else:
                self._building(t)
        self._fly()
        self._zoned()
        self._apart()
        if self.t % LOOK == 0:
            self._look()
        if self.t % 5 == 0:
            self._sum()
            self._tell()
            self._finished()

    def pop_events(self):
        e, self.events = self.events, []
        return e

    def _sort(self):
        """Who's where, in boxes of four cells, for looking round."""
        self.boxes = boxes = {}
        for t in self.things.values():
            if t.inside:
                continue
            boxes.setdefault((int(t.x) >> 2, int(t.y) >> 2), []).append(t)

    def near(self, x, y, r):
        """Everything whose middle is within about r of a place."""
        x0, x1, y0, y1 = int(x - r) >> 2, int(x + r) >> 2, int(y - r) >> 2, int(y + r) >> 2
        return [t for b in range(y0, y1 + 1) for a in range(x0, x1 + 1) for t in self.boxes.get((a, b), ())]

    def _sum(self):
        for s in self.sides:
            s.used = s.cap = 0
        for t in self.things.values():
            s = self.sides[t.owner]
            if t.spec["unit"]:
                s.used += t.spec["supply"]
            else:
                if t.built >= 1.0:
                    s.cap += t.spec["supply"]
                for q in t.queue:
                    if q[0] in UNITS:
                        s.used += UNITS[q[0]]["supply"] * UNITS[q[0]]["count"]
        for s in self.sides:
            s.cap = min(CAP, s.cap)

    def _body(self, t):
        """What goes on in anything: shields, healing, energy and what's worn off."""
        spec, now = t.spec, self.t
        if t.status:
            for k in [k for k, v in t.status.items() if v <= now]:
                del t.status[k]
                if k == "aegis":
                    t.shield = min(t.shield, float(spec["shield"]))
            if "mend" in t.status:
                t.hp = min(spec["hp"], t.hp + TRICKS["mend"]["gives"] / TRICKS["mend"]["lasts"] * DT)
        if spec["shield"] and t.shield < spec["shield"] and now - t.hit_t > QUIET / DT:
            back = 6.0 if self.sides[t.owner].known.get("flux") else 3.0
            t.shield = min(float(spec["shield"]), t.shield + back * DT)
        if spec["people"] == "skarn" and t.hp < spec["hp"] and t.built >= 1.0:
            on = self.mat[int(t.y)] >> int(t.x) & 1
            t.hp = min(spec["hp"], t.hp + (1.2 if on else 0.5) * (2.0 if t.mode == "burrow" else 1.0) * DT)
        if spec["energy"] and t.energy < spec["energy"]:
            t.energy = min(float(spec["energy"]), t.energy + 0.8 * DT)

    # -- units

    def _unit(self, u):
        self._body(u)
        if u.until > self.t and u.state not in ("dig",):
            return                                      # changing shape, or taking aim
        o = u.orders[0] if u.orders else None
        what = o[0] if o else None
        if what is None or what == "hold":
            self._idle(u, what == "hold")
        elif what == "move":
            self._moving(u, o[1], o[2])
        elif what == "attack":
            if not self._fighting(u, True):
                if u.mode:                              # dug in to fight, and it's over: up, and on
                    self._mode(u, "")
                else:
                    self._moving(u, o[1], o[2])
        elif what == "patrol":
            if not self._fighting(u, True) and self._go(u, o[1], o[2]):
                o[1], o[2], o[3], o[4] = o[3], o[4], o[1], o[2]
        elif what == "kill":
            t = self.things.get(o[1])
            if t is None or not self.sees(u.owner, t) or not self._can_hit(u, t):
                self._next(u)
            else:
                self._engage(u, t, True)
        elif what == "follow":
            t = self.things.get(o[1])
            if t is None or t is u:
                self._next(u)
            elif self.gap(u, t) > 1.5:
                self._go(u, t.x, t.y, None if t.spec["unit"] else (t.bx, t.by, t.spec["w"], t.spec["h"]))
        elif what in ("gather", "return"):
            self._gather(u, o)
        elif what == "build":
            self._build(u, o)
        elif what == "mend":
            self._mend(u, o)
        elif what == "trick":
            self._casting(u, o)
        else:
            self._next(u)

    def _next(self, u):
        if u.orders:
            u.orders.pop(0)
        u.state, u.way, u.stuck, u.foe, u.post = "", None, 0, 0, None

    def _moving(self, u, x, y):
        ox, oy = u.x, u.y
        if self._go(u, x, y):
            self._next(u)
            return
        near = (x - u.x) ** 2 + (y - u.y) ** 2
        moved = (u.x - u.px) ** 2 + (u.y - u.py) ** 2
        u.stuck = u.stuck + 1 if moved < (self.pace(u) * DT * 0.3) ** 2 or (u.x, u.y) == (ox, oy) else 0
        if near < 9 and not u.spec["air"]:              # others are there already: close enough
            for v in self.near(u.x, u.y, 1.0):
                if v is not u and v.owner == u.owner and v.spec["unit"] and not v.orders and not v.spec["air"] and \
                        (v.x - u.x) ** 2 + (v.y - u.y) ** 2 < (u.spec["size"] + v.spec["size"] + 0.12) ** 2:
                    u.stuck += 1
                    if u.stuck > 6 or near < 0.6:
                        self._next(u)
                    return
        if u.stuck > 40:
            self._next(u)

    def _can_hit(self, u, t):
        w = u.weapon
        if w is None:                                   # a lurch above ground can still be sent at somebody
            w = u.spec.get("digger")
        return w is not None and w["hits"] in ("both", "air" if t.spec["air"] else "ground")

    def _find(self, u, r):
        """The foe a unit would pick within r of its edge: whoever can fight, then the nearest."""
        w = u.weapon or u.spec.get("digger")
        if w is None:
            return None
        best, pick, hits, least = -1e9, None, w["hits"], w["least"]
        me = self.sides[u.owner].team
        for t in self.near(u.x, u.y, r + u.spec["size"] + 2.5):
            s = t.spec
            if self.sides[t.owner].team == me or hits != "both" and (hits == "air") != s["air"]:
                continue
            d = self.gap(u, t)
            if d > r or d < least or not self.sees(u.owner, t):
                continue
            v = -d + (12 if t.weapon is not None or "digger" in s or s["tricks"] else 6 if s["unit"] else 0)
            if t.id == u.foe:
                v += 1.5
            if s.get("worker"):
                v -= 5
            if v > best:
                best, pick = v, t
        return pick

    def _fighting(self, u, chase):
        """Sees to any foe about. True if there's one being dealt with."""
        if "tend" in u.spec["tricks"]:
            return self._tend(u, chase)
        w = u.weapon or u.spec.get("digger") if chase else u.weapon
        if w is None:
            return False
        t = self.things.get(u.foe) if u.foe else None
        if t is None or (self.t + u.id) % 5 == 0 or not self.sees(u.owner, t):
            r = self.reach_of(u, w)
            t = self._find(u, max(r + 1.5, 6.5) if chase else r)
            u.foe = t.id if t is not None else 0
        if t is None:
            return False
        return self._engage(u, t, chase)

    def _engage(self, u, t, chase):
        """Shoots at a foe, or gets to where it can. False if it can do neither."""
        w = u.weapon
        if w is None:                                   # a lurch: up to it, and in
            s = u.spec.get("digger")
            if s and self.gap(u, t) < s["range"] - 1.0:
                self._mode(u, "burrow")
            elif chase:
                self._go(u, t.x, t.y)
            return True
        d, r = self.gap(u, t), self.reach_of(u, w)
        if w["least"] <= d <= r + 0.05:
            self._shoot(u, t, w)
            return True
        if not chase or u.mode or not u.spec["unit"]:
            return False
        self._go(u, t.x, t.y, None if t.spec["unit"] else (t.bx, t.by, t.spec["w"], t.spec["h"]))
        return True

    def _idle(self, u, hold):
        if u.spec.get("worker"):
            return
        if u.post is None:
            u.post = [u.x, u.y]
        far = (u.x - u.post[0]) ** 2 + (u.y - u.post[1]) ** 2
        if u.state != "home" and self._fighting(u, not hold and far < 81):
            return
        if hold:
            return
        if u.state == "home" or far > 9:                # back to where it stood
            u.state = "home"
            if self._go(u, u.post[0], u.post[1]) or far < 1.0 or u.stuck > 30:
                u.state, u.stuck, u.way = "", 0, None
                u.post = [u.x, u.y]
            elif (u.x - u.px) ** 2 + (u.y - u.py) ** 2 < 1e-4:
                u.stuck += 1
        elif far > 0:
            u.post = [u.x, u.y]

    def _tend(self, u, chase):
        s = TRICKS["tend"]
        t = self.things.get(u.foe) if u.foe else None
        if t is None or t.hp >= t.spec["hp"] or (self.t + u.id) % 7 == 0:
            hurt = [v for v in self.near(u.x, u.y, 7.0) if v is not u and v.spec["unit"] and v.has("living")
                    and v.hp < v.spec["hp"] and self.ally(u.owner, v.owner) and not v.inside]
            t = min(hurt, key=lambda v: (self.gap(u, v) + v.hp / v.spec["hp"] * 3, v.id)) if hurt else None
            u.foe = t.id if t is not None else 0
        if t is None:
            return False
        if self.gap(u, t) <= s["range"]:
            t.hp = min(t.spec["hp"], t.hp + s["heals"] * DT)
            dx, dy = t.x - u.x, t.y - u.y
            d = math.sqrt(dx * dx + dy * dy) or 1.0
            u.fx, u.fy, u.shot_t = dx / d, dy / d, self.t
            if self.t % 5 == 0:
                self.events.append(("tend", u.id, t.id))
        elif chase:
            self._go(u, t.x, t.y)
        else:
            return False
        return True

    def _casting(self, u, o):
        trick, s = o[1], TRICKS[o[1]]
        on = self.things.get(o[2]) if s["on"] in ("foe", "friend") else None
        x, y = (on.x, on.y) if on is not None else (o[2], o[3]) if len(o) == 4 else (u.x, u.y)
        why = self.cant_trick(u, trick, x, y, o[2] if s["on"] in ("foe", "friend") else None)
        if why:
            self._next(u)
            return
        d = self.gap(u, on) if on is not None else math.sqrt((x - u.x) ** 2 + (y - u.y) ** 2)
        if d > s["range"]:
            if trick == "step":                         # as far as it goes, towards it
                k = (s["range"] - 0.2) / d
                for f in (1.0, 0.9, 0.8, 0.7, 0.6):
                    a, b = u.x + (x - u.x) * k * f, u.y + (y - u.y) * k * f
                    if self.open(a, b) and self.lit(u.owner, a, b):
                        x, y = a, b
                        break
                else:
                    self._next(u)
                    return
            elif self._go(u, x, y):
                self._next(u)
                return
            else:
                return
        self._next(u)
        self._trick(u, trick, x, y, on)

    # -- work

    def _home(self, u):
        best = None
        for b in self.things.values():
            if b.owner == u.owner and b.spec.get("home") and b.built >= 1.0:
                d = (b.x - u.x) ** 2 + (b.y - u.y) ** 2
                if best is None or d < best[0]:
                    best = (d, b)
        return best[1] if best else None

    def _other(self, u, k):
        """Another lump of the same kind close by that nobody's at."""
        best = None
        for m in self.nodes.values():
            if m.kind != k.kind or m.id == k.id or m.kind == "vent" and not self._tapped(m, u.owner):
                continue
            d = (m.x - k.x) ** 2 + (m.y - k.y) ** 2
            if d < 150 and (not m.user or m.user not in self.things) and (best is None or d < best[0]):
                best = (d, m)
        return best[1] if best else None

    def _tapped(self, k, side):
        b = self.things.get(k.tap)
        return b is not None and b.owner == side and b.built >= 1.0

    def _gather(self, u, o):
        if o[0] == "return" or u.load and u.state in ("", "back"):
            u.state = "back"
            b = self._home(u)
            if not u.load or b is None:
                if o[0] == "return":
                    self._next(u)
                else:
                    u.state = "go" if not u.load else ""
                return
            if self.gap(u, b) < 0.35:
                kind, much = u.load
                s = self.sides[u.owner]
                much *= s.bonus
                if kind == "ore":
                    s.ore += much
                else:
                    s.gas += much
                s.tally[kind] += much
                u.load, u.way = None, None
                if o[0] == "return":
                    self._next(u)
                    if u.node in self.nodes:
                        u.orders = [["gather", u.node]]
                else:
                    u.state = "go"
            else:
                self._go(u, b.x, b.y, (b.bx, b.by, b.spec["w"], b.spec["h"]))
            return
        k = self.nodes.get(o[1])
        if k is None or k.kind == "vent" and not self._tapped(k, u.owner):
            if u.inside:
                u.inside = 0
            old = u.node
            self._next(u)
            if k is None and old:                       # worked out: something else near where it was
                near = self._nearest_ore(u)
                if near is not None:
                    u.orders.insert(0, ["gather", near.id])
            return
        if u.state in ("", "go"):
            u.state = "go"
            user = self.things.get(k.user) if k.user else None
            if user is not None and user.node != k.id:
                user = None
            d = self._off(u.x, u.y, k.x, k.y, k.w, k.h) - u.spec["size"]
            if user is not None and user is not u and d < 2.5:
                if k.kind == "ore" and self.t % 5 == 0:
                    m = self._other(u, k)
                    if m is not None:
                        o[1] = m.id
                        u.way = None
                if d < 0.6:
                    return                              # waits its turn
            if d < 0.35:
                if user is None or user is u:
                    k.user, u.node, u.state = u.id, k.id, "dig"
                    u.until = self.t + int(DIG[k.kind] / DT)
                    if k.kind == "vent":
                        u.inside = k.tap
                return
            self._go(u, *k.centre, (k.x, k.y, k.w, k.h))
        elif u.state == "dig":
            cx, cy = k.centre
            d = math.sqrt((cx - u.x) ** 2 + (cy - u.y) ** 2) or 1.0
            u.fx, u.fy = (cx - u.x) / d, (cy - u.y) / d
            if self.t < u.until:
                return
            much = LOAD["vent" if k.kind == "vent" else "rich" if k.rich else "ore"]
            if k.kind == "vent" and k.amount <= 0:      # nearly dry: a little still comes
                much = 1
            else:
                much = min(much, k.amount)
                k.amount -= much
            u.load, u.state, u.inside, u.way = [("gas" if k.kind == "vent" else "ore"), much], "back", 0, None
            k.user = 0
            if k.amount <= 0 and k.kind == "ore":
                del self.nodes[k.id]
                for y in range(k.y, k.y + k.h):
                    for x in range(k.x, k.x + k.w):
                        self.bar[y][x] = 0
                self._parts()
                self.events.append(("dry", k.id, *k.centre))

    def _nearest_ore(self, u):
        best = None
        for k in self.nodes.values():
            if k.kind == "ore":
                d = (k.x - u.x) ** 2 + (k.y - u.y) ** 2
                if d < 200 and (best is None or d < best[0]):
                    best = (d, k)
        return best[1] if best else None

    def _build(self, u, o):
        """["build", kind, x, y], and once it's begun by hand, ["build", kind, x, y, id]."""
        spec, s = BUILDINGS[o[1]], self.sides[u.owner]
        if len(o) == 5:
            b = self.things.get(o[4])
            if b is None or b.built >= 1.0:
                self._built(u)
                return
            if self.gap(u, b) > 0.5:
                self._go(u, b.x, b.y, (b.bx, b.by, b.spec["w"], b.spec["h"]))
                return
            u.state, u.fx, u.fy = "build", *self._toward(u, b)
            u.shot_t = self.t
            self._raise(b)
            return
        bx, by = self.spot(o[1], o[2], o[3])
        w, h = spec["w"], spec["h"]
        if self._off(u.x, u.y, bx, by, w, h) > 1.0:
            there = self._go(u, o[2], o[3])
            u.stuck = u.stuck + 1 if (u.x, u.y) == (u.px, u.py) else 0
            if (there or u.stuck > 30) and self._off(u.x, u.y, bx, by, w, h) > 2.5:
                self.events.append(("no", u.owner, "It can't be reached"))
                self._next(u)
            if not there:
                return
        why = self.cant_build(u.owner, o[1], o[2], o[3], builder=u.id)
        if why:
            self.events.append(("no", u.owner, why))
            self._built(u)
            return
        s.ore, s.gas = s.ore - spec["ore"], s.gas - spec["gas"]
        b = self.add(u.owner, o[1], bx + w / 2, by + h / 2, built=0.02)
        self.events.append(("laid", b.id))
        if FACTIONS[s.people]["builds"] == "hand":
            o.append(b.id)
        else:
            self._built(u)

    def _toward(self, a, b):
        dx, dy = b.x - a.x, b.y - a.y
        d = math.sqrt(dx * dx + dy * dy) or 1.0
        return dx / d, dy / d

    def _built(self, u):
        """A builder's done: whatever's next, or back to work."""
        self._next(u)
        if not u.orders and u.spec.get("worker"):
            near = self._nearest_ore(u)
            if near is not None:
                u.orders = [["gather", near.id]]

    def _raise(self, b, k=1.0):
        spec = b.spec
        was = b.built
        b.built = min(1.0, b.built + DT * k / spec["time"])
        b.hp = min(spec["hp"], b.hp + (b.built - was) * spec["hp"] * 0.92)
        b.shield = min(float(spec["shield"]), b.shield + (b.built - was) * spec["shield"])
        if b.built >= 1.0:
            self.events.append(("built", b.id))
            self._sum()
            self._joined()

    def _mend(self, u, o):
        t = self.things.get(o[1])
        s = self.sides[u.owner]
        if t is not None and t.built < 1.0 and t.spec["people"] == "compact" and t.owner == u.owner:
            u.orders[0] = ["build", t.kind, t.x, t.y, t.id]
            return
        if t is None or t is u or t.hp >= t.spec["hp"] or not (t.has("machine") or not t.spec["unit"]) or \
                not self.ally(u.owner, t.owner) or s.ore < 1:
            self._built(u) if len(u.orders) < 2 else self._next(u)
            return
        if self.gap(u, t) > 0.5:
            self._go(u, t.x, t.y, None if t.spec["unit"] else (t.bx, t.by, t.spec["w"], t.spec["h"]))
            return
        u.fx, u.fy = self._toward(u, t)
        u.shot_t = self.t
        gives = t.spec["hp"] / t.spec["time"] * DT * 0.8
        t.hp = min(t.spec["hp"], t.hp + gives)
        s.ore = max(0.0, s.ore - t.spec["ore"] * 0.25 * gives / t.spec["hp"])

    # -- buildings

    def _building(self, b):
        self._body(b)
        if b.built < 1.0:
            if FACTIONS[b.spec["people"]]["builds"] == "plant":
                self._raise(b, 1.0)
            return
        w = b.spec["weapon"]
        if w is not None and b.linked:
            self._fighting(b, False)
        if not b.queue:
            return
        q = b.queue[0]
        spec = UNITS.get(q[0])
        q[1] += DT * (1.0 if b.linked else 0.5) / (spec["time"] if spec else STUDIES[q[0]]["time"])
        if q[1] < 1.0:
            return
        b.queue.pop(0)
        if spec is None:
            s = self.sides[b.owner]
            s.known[q[0]] = s.known.get(q[0], 0) + 1
            self.events.append(("learnt", b.owner, q[0], s.known[q[0]]))
            return
        out = self.things.get(b.out) if b.out else None
        at = out if out is not None and out.linked and b.linked and out.built >= 1.0 else b
        for i in range(spec["count"]):
            x, y = self._door(at, i, spec["air"])
            u = self.add(b.owner, q[0], x, y)
            u.fx, u.fy = self._toward(at, u)
            self.sides[b.owner].tally["made"] += 1
            self.events.append(("made", u.id, at.id))
            r = b.rally
            if r and r[0] == "at":
                u.orders = [["attack" if u.spec["weapon"] or "digger" in u.spec else "move", r[1], r[2]]]
            elif r and r[1] in self.nodes and u.spec.get("worker"):
                u.orders = [["gather", r[1]]]
            elif r and r[1] in self.things:
                u.orders = [["follow", r[1]]]
            elif u.spec.get("worker"):
                near = self._nearest_ore(u)
                if near is not None:
                    u.orders = [["gather", near.id]]

    def _door(self, b, i, air):
        """Where a new unit stands: on the side its building's rally is."""
        x, y = b.x, b.y + b.spec["h"] / 2 + 0.7
        r = b.rally
        to = (r[1], r[2]) if r and r[0] == "at" else None
        if r and r[0] == "on":
            t = self.nodes.get(r[1]) or self.things.get(r[1])
            to = t.centre if isinstance(t, Node) else (t.x, t.y) if t else None
        if to is not None:
            dx, dy = to[0] - b.x, to[1] - b.y
            k = max(abs(dx) / (b.spec["w"] / 2 + 0.6), abs(dy) / (b.spec["h"] / 2 + 0.6), 1e-6)
            x, y = b.x + dx / k, b.y + dy / k
        x += (i % 3) * 0.5 - (0.25 if i else 0.0)
        if air or self.open(x, y):
            return min(self.n - 1.5, max(1.5, x)), min(self.n - 1.5, max(1.5, y))
        at = self._free(x, y)
        return at[0] + 0.5, at[1] + 0.5

    def _joined(self):
        """Which of the Lattice's buildings a chain of links joins to a core, and where the Skarn's mat lies."""
        for s in self.sides:
            if s.people != "lattice":
                continue
            mine = [b for b in self.things.values() if b.owner == s.index and not b.spec["unit"]]
            todo = [b for b in mine if b.kind == "core" and b.built >= 1.0]
            for b in mine:
                b.linked = False
            for b in todo:
                b.linked = True
            while todo:
                a = todo.pop()
                for b in mine:
                    if not b.linked and b.built >= 1.0 and \
                            (a.x - b.x) ** 2 + (a.y - b.y) ** 2 <= max(a.spec["link"], b.spec["link"]) ** 2:
                        b.linked = True
                        todo.append(b)
        self.mat = [0] * self.n
        for b in self.things.values():
            if b.spec.get("mat") and b.built >= 1.0:
                self._stamp(self.mat, b.x, b.y, b.spec["mat"], None)

    # ------------------------------------------------------------------------------------------------- fighting

    def _shoot(self, u, t, w):
        if t is not u:
            u.fx, u.fy = self._toward(u, t)
        if self.t < u.ready:
            return
        cool = w["cool"] / (1.45 if "surge" in u.status else 1.0)
        u.ready = self.t + max(1, int(cool / DT + 0.5))
        u.shot_t = self.t
        self.events.append(("shot", u.id, t.id, w["shot"]))
        v = SHOTS[w["shot"]]
        if w["shot"] == "spine":                        # up through everybody in a line
            r = self.reach_of(u, w)
            for f in self.near(u.x, u.y, r + 1):
                if self.ally(u.owner, f.owner) or f.spec["air"]:
                    continue
                dx, dy = f.x - u.x, f.y - u.y
                along, off = dx * u.fx + dy * u.fy, abs(dx * u.fy - dy * u.fx)
                if 0 < along < r + 0.5 and off < 0.45 + f.spec["size"]:
                    self._hurt(f, self.damage(u, w, f), u)
        elif not v:
            self._land(u, w, t, t.x, t.y)
        else:
            self.shots.append(dict(by=u.id, owner=u.owner, x=u.x, y=u.y, px=u.x, py=u.y, on=t.id, tx=t.x, ty=t.y,
                                   v=v, kind=u.kind, shot=w["shot"], mode=u.mode, air=u.spec["air"]))

    def _fly(self):
        keep = []
        for s in self.shots:
            t = self.things.get(s["on"])
            if t is not None and s["shot"] != "shell":
                s["tx"], s["ty"] = t.x, t.y
            dx, dy = s["tx"] - s["x"], s["ty"] - s["y"]
            d, k = math.sqrt(dx * dx + dy * dy), s["v"] * DT
            s["px"], s["py"] = s["x"], s["y"]
            if d > k:
                s["x"], s["y"] = s["x"] + dx / d * k, s["y"] + dy / d * k
                keep.append(s)
                continue
            u = self.things.get(s["by"]) or self._ghost(s)
            spec = KINDS[s["kind"]]
            w = TRICKS["anchor"]["weapon"] if s["mode"] == "anchor" else spec.get("digger") or spec["weapon"]
            if s["shot"] == "shell" and not w["splash"] and t is not None and (
                    (t.x - s["tx"]) ** 2 + (t.y - s["ty"]) ** 2) > (t.spec["size"] + 0.7) ** 2:
                t = None                                # out from under it
            self._land(u, w, t, s["tx"], s["ty"])
        self.shots = keep

    def _ghost(self, s):
        """Whoever fired a shot and didn't live to see it land."""
        g = Thing(0, s["kind"], s["owner"], s["x"], s["y"])
        g.mode = s["mode"]
        return g

    def _land(self, u, w, t, x, y):
        """A hit comes home: on t, and round it if the weapon splashes."""
        if t is not None:
            self._hurt(t, self.damage(u, w, t), u)
        if w["splash"]:
            self.events.append(("burst", x, y, w["splash"], w["shot"]))
            for f in self.near(x, y, w["splash"] + 2):
                if f is t or self.ally(u.owner, f.owner) or \
                        w["hits"] != "both" and (w["hits"] == "air") != f.spec["air"]:
                    continue
                d = (math.sqrt((f.x - x) ** 2 + (f.y - y) ** 2) if f.spec["unit"] else
                     self._off(x, y, f.bx, f.by, f.spec["w"], f.spec["h"]) + f.spec["size"]) - f.spec["size"]
                if d < w["splash"]:
                    self._hurt(f, self.damage(u, w, f) * (1.0 if d < w["splash"] * 0.5 else 0.5), u)

    def _hurt(self, t, dmg, by):
        if t.hp <= 0 or t.id not in self.things:
            return
        if t.shield > 0:
            if t.spec.get("guard"):
                dmg = min(dmg, float(t.spec["guard"]))
            took = min(t.shield, dmg)
            t.shield -= took
            dmg -= took
            self.events.append(("shield", t.id))
        t.hp -= dmg
        quiet = self.t - t.hit_t
        t.hit_t = self.t
        if quiet > 100:
            self.events.append(("struck", t.owner, t.id, t.x, t.y))
        if t.hp <= 0:
            self._gone(t, by)
        elif by is not None and by.id and t.spec["unit"] and not self.ally(t.owner, by.owner):
            if not t.orders and t.foe == 0 and self.sees(t.owner, by):
                if self._can_hit(t, by) and not t.spec.get("worker"):
                    t.foe, t.state = by.id, ""
                    if not t.mode and t.weapon is not None and self.gap(t, by) > self.reach_of(t):  # goes for them
                        t.orders = [["attack", by.x, by.y]]

    def _gone(self, t, by):
        """Something's end."""
        self.things.pop(t.id, None)
        s = self.sides[t.owner]
        self.events.append(("dead", t.id, t.kind, t.x, t.y, t.owner, by.owner if by is not None else None, t.fx, t.fy))
        if by is not None:
            s.tally["lost"] += 1
            self.sides[by.owner].tally["killed" if t.spec["unit"] else "razed"] += 1
            by.kills += 1
        if t.tag:
            self.flags["gone:" + t.tag] = self.flags.get("gone:" + t.tag, 0) + 1
        if t.spec["unit"]:
            if t.node in self.nodes and self.nodes[t.node].user == t.id:
                self.nodes[t.node].user = 0
            return
        for k in self.nodes.values():
            if k.tap == t.id:
                k.tap = 0
        for u in self.things.values():
            if u.inside == t.id:
                u.inside = 0
                self._next(u)
        if not t.spec["taps"]:
            for y in range(t.by, t.by + t.spec["h"]):
                for x in range(t.bx, t.bx + t.spec["w"]):
                    self.bar[y][x] = 0
            self._parts()
        self._sum()
        self._joined()

    def _zoned(self):
        keep = []
        for z in self.zones:
            if z["kind"] == "mire" and self.t % 3 == 0:
                for t in self.near(z["x"], z["y"], z["r"] + 1):
                    if t.spec["unit"] and not t.spec["air"] and not self.ally(t.owner, z["owner"]) and \
                            (t.x - z["x"]) ** 2 + (t.y - z["y"]) ** 2 < z["r"] ** 2:
                        t.status["mire"] = self.t + 5
            if self.t < z["until"]:
                keep.append(z)
            elif z["kind"] == "broadside":
                self.events.append(("burst", z["x"], z["y"], z["r"], "broadside"))
                by = self.things.get(z["by"])
                for t in self.near(z["x"], z["y"], z["r"] + 2):
                    if not self.ally(t.owner, z["owner"]) and not t.spec["air"]:
                        d = math.sqrt((t.x - z["x"]) ** 2 + (t.y - z["y"]) ** 2) - t.spec["size"]
                        if d < z["r"]:
                            self._hurt(t, z["dmg"] * (1.0 if d < z["r"] * 0.5 else 0.5), by)
        self.zones = keep

    # ------------------------------------------------------------------------------------------------- sight

    def _stamp(self, rows, x, y, r, upto):
        spans = self._spans.get(r)
        if spans is None:
            spans = self._spans[r] = _spans(r)
        cx, cy, n = int(x), int(y), self.n
        for j, half in spans:
            b = cy + j
            if 0 <= b < n:
                lo = cx - half
                m = ((1 << (2 * half + 1)) - 1)
                m = m << lo if lo >= 0 else m >> -lo
                rows[b] |= m & upto[b] if upto is not None else m

    def _look(self):
        """What every team sees: far for what's high or flies, and never up a cliff."""
        n, full = self.n, (1 << self.n) - 1
        every = [full] * n
        for team in self.teams:
            self.seen[team], self.keen[team] = [0] * n, [0] * n
        for t in self.things.values():
            if t.inside:
                continue
            s, team = t.spec, self.sides[t.owner].team
            r = s["sight"] if t.built >= 1.0 else 4
            upto = every if s["air"] else self._upto[self.lv[int(t.y)][int(t.x)]]
            self._stamp(self.seen[team], t.x, t.y, r, upto)
            if s["detects"] and t.built >= 1.0:
                self._stamp(self.keen[team], t.x, t.y, s["detects"], every)
        for x, y, r, team, until in [f for f in self.flags.get("lights", ()) if f[4] > self.t]:
            self._stamp(self.seen[team], x, y, r, every)
        for team in self.teams:
            now, ever = self.seen[team], self.ever[team]
            for y in range(n):
                now[y] &= full
                ever[y] |= now[y]
            mem = self.recall[team]
            for i in list(mem):
                if i not in self.things and now[int(mem[i][2])] >> int(mem[i][1]) & 1:
                    del mem[i]
        for t in self.things.values():
            if not t.spec["unit"]:
                for team in self.teams:
                    if team != self.sides[t.owner].team and self.seen[team][int(t.y)] >> int(t.x) & 1:
                        self.recall[team][t.id] = (t.kind, t.x, t.y, t.owner)

    # ------------------------------------------------------------------------------------------------- putting in, and
    # the end

    def add(self, side, kind, x, y, tag="", orders=None, built=1.0):
        """Puts a thing on the field: a building with its middle at x, y, a unit as near as there's room."""
        self.ids += 1
        spec = KINDS[kind]
        if spec["unit"]:
            if not spec["air"] and not self.open(x, y):
                at = self._free(x, y)
                x, y = at[0] + 0.5, at[1] + 0.5
            t = Thing(self.ids, kind, side, x, y)
        else:
            bx, by = self.spot(kind, x, y)
            t = Thing(self.ids, kind, side, bx + spec["w"] / 2, by + spec["h"] / 2)
            t.bx, t.by, t.built = bx, by, built
            if built < 1.0:
                t.hp, t.shield = spec["hp"] * 0.1, 0.0
            if spec["taps"]:
                for k in self.nodes.values():
                    if k.kind == "vent" and (k.x, k.y) == (bx, by):
                        k.tap = t.id
            else:
                for b in range(by, by + spec["h"]):
                    for a in range(bx, bx + spec["w"]):
                        self.bar[b][a] = 1
                self._parts()
        t.tag, t.born = tag, self.t
        t.orders = [list(o) for o in orders or ()]
        self.things[t.id] = t
        if not spec["unit"]:
            for u in self.things.values():              # nobody's left standing in it
                if u.spec["unit"] and not u.spec["air"] and self.bar[int(u.y)][int(u.x)]:
                    at = self._free(u.x, u.y)
                    u.x, u.y, u.way = at[0] + 0.5, at[1] + 0.5, None
            self._joined()
        self._sum()
        return t

    def _leave(self, s):
        s.out = True
        self.events.append(("out", s.index))
        for t in [t for t in self.things.values() if t.owner == s.index]:
            self._gone(t, None)
        self._finished()

    def _finished(self):
        if self.over or not self.last or len(self.teams) < 2:
            return
        holds = {t.owner for t in self.things.values() if not t.spec["unit"]}
        for s in self.sides:
            if not s.out and s.index not in holds:
                s.out = True
                self.events.append(("out", s.index))
        left = {s.team for s in self.sides if not s.out}
        if len(left) <= 1:
            self._end(next(iter(left), None))

    def _end(self, team):
        if not self.over:
            self.over, self.won = True, team
            self.events.append(("over", team))

    # -- a mission's story

    def _tell(self):
        """story: a list of dict(when=..., do=[...], again=seconds or None). when, all of which must hold:
        time (seconds), flag, gone (a tag: how many, by count, default 1), inside ([x, y, r], with side, default 0),
        has ({kind: how many}, with side), ore (gathered, with side), told (the k-th of the story happened), after
        ([k, seconds]: so long after the k-th), lost (a side, or every one of a list, has nothing left), razed (no
        buildings), goal ([id, done]). Things put on the field with a tag keep it, for inside as well: tag, with inside.
        do: ["say", who, text], ["spawn", side, kind, n, x, y, order?, tag?], ["give", side, ore, gas],
        ["light", team, x, y, r, seconds], ["flag", name], ["goal", id, done], ["add", goal], ["limit", side, kinds],
        ["order", tag, order], ["win", team]."""
        for i, s in enumerate(self.story):
            at = self.told.get(i)
            if at is not None and (not s.get("again") or self.t < at + int(s["again"] / DT)):
                continue
            if self._holds(s.get("when") or {}, at):
                self.told[i] = self.t
                for d in s.get("do") or ():
                    self._happen(d)

    def _holds(self, w, before):
        side = w.get("side", 0)
        if "time" in w and before is None and self.time < w["time"]:
            return False
        if "flag" in w and not self.flags.get(w["flag"]):
            return False
        if "gone" in w and self.flags.get("gone:" + w["gone"], 0) < w.get("count", 1):
            return False
        if "told" in w and w["told"] not in self.told:
            return False
        if "after" in w and self.t < self.told.get(w["after"][0], 1 << 40) + int(w["after"][1] / DT):
            return False
        if "lost" in w:
            who = w["lost"] if isinstance(w["lost"], list) else [w["lost"]]
            if any(t.owner in who for t in self.things.values()):
                return False
        if "razed" in w:
            who = w["razed"] if isinstance(w["razed"], list) else [w["razed"]]
            if any(t.owner in who and not t.spec["unit"] for t in self.things.values()):
                return False
        if "goal" in w and not any(g["id"] == w["goal"][0] and g.get("done") == w["goal"][1] for g in self.goals):
            return False
        if "ore" in w and self.sides[side].tally["ore"] < w["ore"]:
            return False
        if "has" in w and any(len(self.of(side, k, done=True)) < v for k, v in w["has"].items()):
            return False
        if "inside" in w:
            x, y, r = w["inside"]
            us = [u for u in self.units(side) if w.get("tag", u.tag) == u.tag]
            if not any((u.x - x) ** 2 + (u.y - y) ** 2 < r * r for u in us):
                return False
        return True

    def _happen(self, d):
        what = d[0]
        if what == "say":
            self.events.append(("say", d[1], d[2]))
        elif what == "spawn":
            _, side, kind, n, x, y = d[:6]
            for i in range(int(n)):
                a, b = x + (i % 4) * 0.9 - 1.3, y + (i // 4) * 0.9
                self.add(side, kind, a, b, d[7] if len(d) > 7 else "", [d[6]] if len(d) > 6 and d[6] else None)
        elif what == "give":
            s = self.sides[d[1]]
            s.ore, s.gas = s.ore + d[2], s.gas + d[3]
        elif what == "light":
            self.flags.setdefault("lights", []).append([d[2], d[3], d[4], d[1], self.t + int(d[5] / DT)])
        elif what == "flag":
            self.flags[d[1]] = self.flags.get(d[1], 0) + 1
        elif what == "goal":
            for g in self.goals:
                if g["id"] == d[1]:
                    g["done"] = d[2]
                    self.events.append(("goal", d[1], d[2]))
        elif what == "add":
            self.goals.append(dict(d[1]))
            self.events.append(("goal", d[1]["id"], None))
        elif what == "limit":
            self.sides[d[1]].limit = d[2]
        elif what == "order":
            for u in self.things.values():
                if u.tag == d[1] and u.spec["unit"]:
                    self._give(u, list(d[2]))
        elif what == "win":
            self._end(d[1])

    # ------------------------------------------------------------------------------------------------- keeping it

    def mark(self):
        """A number that two copies of a battle share for as long as they're the same."""
        v = self.t
        for t in self.things.values():
            v = (v * 1000003 + t.id * 31 + int(t.x * 4096) * 7 + int(t.y * 4096) * 13 + int(t.hp * 64)) & 0xffffffffffff
        for s in self.sides:
            v = (v * 1000003 + int(s.ore * 16) + int(s.gas * 16) * 3) & 0xffffffffffff
        return v

    def to_dict(self):
        """The whole battle as plain data, for JSON."""
        skip = ("spec",)
        r = self.rng.getstate()
        return dict(
            field=self.field.to_dict(), seed=self.seed, t=self.t, ids=self.ids, rng=[r[0], list(r[1]), r[2]],
            sides=[dict(s.__dict__) for s in self.sides],
            things=[{k: getattr(t, k) for k in Thing.__slots__ if k not in skip} for t in self.things.values()],
            nodes=[{k: getattr(m, k) for k in Node.__slots__} for m in self.nodes.values()],
            shots=self.shots, zones=self.zones, over=self.over, won=self.won, last=self.last, story=self.story,
            told=[[k, v] for k, v in self.told.items()], flags=self.flags, goals=self.goals,
            ever=[[t, [format(v, "x") for v in rows]] for t, rows in self.ever.items()],
            recall=[[t, [[i, *v] for i, v in m.items()]] for t, m in self.recall.items()],
            seen=[[t, [format(v, "x") for v in rows]] for t, rows in self.seen.items()],
            keen=[[t, [format(v, "x") for v in rows]] for t, rows in self.keen.items()],
            version=self.version, minds=[m.__dict__ for m in self.minds])


def restore(d):
    """A World from to_dict()'s dict (or that dict after a trip through JSON)."""
    import copy

    from .warmind import Mind
    d = copy.deepcopy(d)
    sides = [dict(people=s["people"], team=s["team"], name=s["name"]) for s in d["sides"]]
    w = World(warfield.parse(d["field"]), sides,
              seed=d["seed"], story=d["story"], goals=d["goals"], bases=False, last=d["last"])
    for s, v in zip(w.sides, d["sides"]):
        s.__dict__.update(v)
    w.t, w.ids = d["t"], d["ids"]
    w.rng.setstate((d["rng"][0], tuple(d["rng"][1]), d["rng"][2]))
    w.nodes = {}
    for v in d["nodes"]:
        m = w.nodes[v["id"]] = Node(v["id"], v)
        for k, x in v.items():
            setattr(m, k, x)
    for v in d["things"]:
        t = w.things[v["id"]] = Thing(v["id"], v["kind"], v["owner"], v["x"], v["y"])
        for k, x in v.items():
            setattr(t, k, x)
    w.shots, w.zones, w.over, w.won, w.flags = d["shots"], d["zones"], d["over"], d["won"], d["flags"]
    w.told = {k: v for k, v in d["told"]}
    for t, m in d["recall"]:
        w.recall[t] = {v[0]: tuple(v[1:]) for v in m}
    for v in d["minds"]:
        m = Mind(v["side"], v["level"])
        m.__dict__.update(v)
        w.minds.append(m)
    w._ground()
    linked = {t.id: t.linked for t in w.things.values()}
    w._joined()
    for t in w.things.values():
        t.linked = linked[t.id]
        if t.way is not None:
            t.way[3] = w.version if t.way[3] == d["version"] else -1
    w._sum()
    for name in ("ever", "seen", "keen"):
        getattr(w, name).update({t: [int(v, 16) for v in rows] for t, rows in d[name]})
    return w


__all__ = ["World", "Side", "Thing", "Node", "restore", "KINDS", "UNITS", "BUILDINGS", "FACTIONS", "ROLES", "TRICKS",
           "STUDIES", "ORDERS", "DT", "CAP"]
