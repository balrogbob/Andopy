"""The computer's side of procibattle.warfront: a Mind plays one side with the same commands as anybody, and knows only
what its side has seen. Levels: "easy" is slow and attacks late and small, "normal" keeps up, "hard" wastes nothing and
uses every trick, and "brutal" is hard with a third more income (the one thing no player could have).
"""

import math

from .warkinds import BUILDINGS, ROLES, STUDIES, TRICKS, UNITS

LEVELS = {  # every: steps between thoughts; wave: the supply it first attacks with; early: seconds before it may;
            # bases: how many it wants; hands: workers at most; care: whether it uses tricks and falls back
    "easy": dict(every=36, wave=14, early=390, bases=2, hands=18, care=0, guns=1, late=60),
    "normal": dict(every=12, wave=22, early=230, bases=3, hands=44, care=1, guns=1, late=20),
    "hard": dict(every=6, wave=26, early=160, bases=4, hands=60, care=2, guns=2, late=0),
    "brutal": dict(every=6, wave=28, early=150, bases=5, hands=66, care=2, guns=2, late=0),
}
# what each people's army is made of: (share, the most of them)
MIX = {
    "compact": dict(trooper=(6, 40), breacher=(3, 14), lancer=(3, 16), medic=(1, 6), strider=(3, 14), bastion=(2, 8),
                    warden=(0.5, 1), kestrel=(1.5, 10), paragon=(1, 6)),
    "skarn": dict(nipper=(8, 40), spitter=(6, 40), brute=(3, 14), lurch=(1.5, 8), wisp=(0.8, 3), gnat=(2, 14),
                  bloat=(1, 6), leviathan=(1, 5)),
    "lattice": dict(sentinel=(4, 16), arcer=(6, 24), mirror=(1, 4), shade=(0.8, 4), refractor=(1.5, 5), anvil=(2, 7),
                    eye=(0.5, 1), shard=(1.5, 8), monolith=(1, 5)),
}


class Mind:
    """Plays a side. Everything it remembers is plain data (it's saved with the battle)."""

    def __init__(self, side, level="normal"):
        if level not in LEVELS:
            raise ValueError(f"unknown level {level!r}: use one of {sorted(LEVELS)}")
        self.side, self.level = side, level
        self.wave, self.away, self.goal, self.sent = LEVELS[level]["wave"], [], None, 0
        self.tried, self.looked, self.scout, self.wait, self.hunt = 0, [], 0, {}, False

    def think(self, w):
        s = LEVELS[self.level]
        if (w.t + self.side * 5) % s["every"]:
            return
        side = w.sides[self.side]
        mine = [t for t in w.things.values() if t.owner == self.side]
        kinds = {}
        for t in mine:
            kinds.setdefault(t.kind, []).append(t)
        roles = ROLES[side.people]
        homes = [b for b in kinds.get(roles["home"], ()) if b.done]
        workers = kinds.get(roles["worker"], [])
        army = [u for u in mine if u.spec["unit"] and not u.spec.get("worker")]
        foes = [t for t in w.things.values() if not w.ally(self.side, t.owner) and w.sees(self.side, t)]
        if homes:
            self._work(w, side, roles, kinds, homes, workers)
            self._spend(w, side, roles, kinds, homes, workers, s)
        else:
            self._refound(w, side, roles, workers)
        self._fight(w, side, roles, mine, homes, workers, army, foes, s)

    # -- the economy

    def _work(self, w, side, roles, kinds, homes, workers):
        at = {}
        for u in workers:
            o = u.orders[0] if u.orders else None
            if o and o[0] == "gather":
                at.setdefault(o[1], []).append(u)
        taps = [b for b in kinds.get(roles["tap"], ()) if b.done]
        idle = [u for u in workers if not u.orders]
        near = [k for k in w.nodes.values() if k.kind == "ore" and
                any((k.x - h.x) ** 2 + (k.y - h.y) ** 2 < 144 for h in homes)]
        if len(workers) > 9:                            # three to a tap
            for b in taps:
                k = next((k for k in w.nodes.values() if k.tap == b.id), None)
                if k is not None and len(at.get(k.id, ())) < (3 if side.gas < 600 else 1) and k.amount > 0:
                    pick = idle or [u for us in at.values() for u in us if not u.load and w.nodes.get(u.orders[0][1])
                                    and w.nodes[u.orders[0][1]].kind == "ore"]
                    if pick:
                        u = min(pick, key=lambda u: ((u.x - b.x) ** 2 + (u.y - b.y) ** 2, u.id))
                        w.order(self.side, [u.id], ["gather", k.id])
                        if u in idle:
                            idle.remove(u)
                        break
        if not near:
            return
        load = {k.id: len(at.get(k.id, ())) for k in near}
        for u in idle:
            k = min(near, key=lambda k: (load[k.id] * 60 + (u.x - k.x) ** 2 + (u.y - k.y) ** 2, k.id))
            load[k.id] += 1
            w.order(self.side, [u.id], ["gather", k.id])
        # a new base gets its share of hands
        if len(homes) > 1 and w.t % 5 == 0:
            count = {h.id: [0, 0, []] for h in homes}
            for k in near:
                h = min(homes, key=lambda h: (k.x - h.x) ** 2 + (k.y - h.y) ** 2)
                count[h.id][0] += 2
                count[h.id][1] += load[k.id]
                count[h.id][2].append(k)
            full = max(count.values(), key=lambda c: c[1] - c[0])
            bare = min(count.values(), key=lambda c: c[1] - c[0])
            if full[1] - full[0] > 1 and bare[1] - bare[0] < -2:
                hands = [u for k in full[2] for u in at.get(k.id, ()) if not u.load][:4]
                if hands:
                    w.order(self.side, [u.id for u in hands], ["gather", bare[2][0].id])

    def _spend(self, w, side, roles, kinds, homes, workers, s):
        coming = {}
        for u in workers:
            for o in u.orders:
                if o[0] == "build" and len(o) == 4:
                    coming[o[1]] = coming.get(o[1], 0) + 1

        def have(kind):
            return len(kinds.get(kind, ())) + coming.get(kind, 0)

        def hold(kind):
            """Saves up for a building: True if it's under way or being saved for."""
            return self._put(w, side, kind, homes, workers, roles)

        makers = [b for k in (roles["first"], roles["second"], roles["third"]) for b in kinds.get(k, ()) if b.done
                  and b.spec["makes"]]
        # room first
        slack = side.cap - side.used
        raising = sum(1 for b in kinds.get(roles["supply"], ()) if not b.done) + coming.get(roles["supply"], 0) + \
            2 * sum(1 for b in kinds.get(roles["home"], ()) if not b.done)
        if side.cap < 200 and slack + raising * 8 < 3 + 2 * len(homes) + 3 * len(makers) and raising < 3:
            if hold(roles["supply"]) and slack < 2:
                return
        want = min(s["hands"], 6 + sum(14 for _ in homes) + 3 * have(roles["tap"]))
        many = len(workers)
        for h in homes:
            if many + sum(len(b.queue) for b in homes) < want and len(h.queue) < (1 if side.ore < 300 else 2):
                w.make(self.side, h.id, roles["worker"])
        # then what the army will need, in turn
        n, fronts = many, len(homes)
        late = s["late"]
        steps = [(roles["first"], 1, 12), (roles["tap"], 1, 14), (roles["study"], 1, 17), (roles["first"], 2, 19),
                 (roles["second"], 1, 21), (roles["home"], 2, 22), (roles["tap"], 2, 25), (roles["first"], 3, 32),
                 (roles["tower"], fronts, 28), (roles["third"], 1, 34), (roles["late"], 1, 36),
                 (roles["second"], 2, 40), (roles["home"], 3, 38), (roles["first"], 4, 42), (roles["tap"], 4, 40),
                 (roles["third"], 2, 50), (roles["tower"], fronts * s["guns"], 45), (roles["home"], s["bases"], 48)]
        for kind, much, hands in steps:
            if kind == roles["home"]:
                much = min(much, s["bases"])
            if have(kind) >= much or n < min(hands, s["hands"] - 2) or w.time < late or w.lacks(self.side, kind):
                continue
            if kind == roles["tap"] and not self._vent(w, homes):
                continue
            if self.wait.get(kind, 0) > w.t:
                continue
            if hold(kind):
                self._train(w, side, makers, keep=BUILDINGS[kind])
                return
        rich = side.ore > 900 and side.used < 180 and have(roles["first"]) < 4 + 2 * len(homes)
        if rich and self.wait.get(roles["first"], 0) <= w.t:        # more than those there are can spend
            hold(roles["first"])
        self._learn(w, side, kinds)
        self._train(w, side, makers)

    def _vent(self, w, homes):
        going = [(o[2], o[3]) for u in w.units(self.side) for o in u.orders if o[0] == "build" and len(o) == 4]
        return next((k for k in w.nodes.values() if k.kind == "vent" and not k.tap and k.amount > 0 and
                     k.centre not in going and
                     any((k.x - h.x) ** 2 + (k.y - h.y) ** 2 < 150 for h in homes)), None)

    def _put(self, w, side, kind, homes, workers, roles):
        """Has something built, if there's enough for it. True if it's worth waiting for."""
        spec = BUILDINGS[kind]
        if w.lacks(self.side, kind) or not workers:
            return False
        if side.ore < spec["ore"] or side.gas < spec["gas"]:
            return side.ore > spec["ore"] * 0.45
        at = self._where(w, side, kind, homes, roles)
        if at is None:
            self.wait[kind] = w.t + 200
            return False
        free = [u for u in workers if not u.orders or u.orders[0][0] == "gather" and not u.inside]
        if not free:
            return False
        u = min(free, key=lambda u: ((u.x - at[0]) ** 2 + (u.y - at[1]) ** 2 + (30 if u.load else 0), u.id))
        if w.order(self.side, [u.id], ["build", kind, at[0], at[1]]):
            self.wait[kind] = w.t + 60
            return False
        if kind == roles["home"]:
            self.wait[kind] = w.t + 300
        return True

    def _where(self, w, side, kind, homes, roles):
        spec = BUILDINGS[kind]
        if spec["taps"]:
            k = self._vent(w, homes)
            return k.centre if k else None
        first = homes[0]
        if spec["home"]:
            taken = [t for t in w.things.values() if t.spec.get("home") and
                     (t.owner == self.side or w.sees(self.side, t))]
            bad = [(v[1], v[2]) for v in w.recall[side.team].values()]
            best = None
            for s in w.field.sites:
                x, y = s["x"] + 0.5, s["y"] + 0.5
                if any((t.x - x) ** 2 + (t.y - y) ** 2 < 64 for t in taken) or \
                        any((a - x) ** 2 + (b - y) ** 2 < 200 for a, b in bad):
                    continue
                if sum(k.amount for k in w.nodes.values() if k.kind == "ore" and
                       (k.x - x) ** 2 + (k.y - y) ** 2 < 110) < 3000:
                    continue
                d = min((h.x - x) ** 2 + (h.y - y) ** 2 for h in homes) + (900 if s["start"] else 0)
                if (best is None or d < best[0]) and w.known(self.side, x, y) and \
                        not w.cant_build(self.side, kind, x, y, pay=False):
                    best = (d, x, y)
            if best is None:                            # somebody should go and look
                self._peek(w, homes)
            return best[1:] if best else None
        base = homes[-1] if kind == roles["supply"] and len(homes) > 1 and w.t % 2 else first
        c = w.n / 2
        a = (c - base.x, c - base.y)
        d = math.sqrt(a[0] ** 2 + a[1] ** 2) or 1.0
        a = (a[0] / d, a[1] / d)
        if kind == roles["tower"]:
            base = min(homes, key=lambda h: (sum(1 for t in w.of(self.side, kind) if (t.x - h.x) ** 2 + (
                t.y - h.y) ** 2 < 120), h.id))
        ww, hh = spec["w"], spec["h"]
        best = None
        for i in range(-18, 19):
            for j in range(-18, 19):
                r2 = i * i + j * j
                if not 16 < r2 < 330 or (i + j) % 2:
                    continue
                x, y = base.x + i, base.y + j
                along = i * a[0] + j * a[1]
                v = abs(math.sqrt(r2) - (8.0 if kind != roles["tower"] else 6.5)) - along * (0.6 if kind == roles[
                    "tower"] else 0.12)
                if best is not None and v >= best[0]:
                    continue
                bx, by = w.spot(kind, x, y)
                if not (2 <= bx and bx + ww < w.n - 2 and 2 <= by and by + hh < w.n - 2):
                    continue
                if any(w.bar[b][q] for b in range(by - 1, by + hh + 1) for q in range(bx - 1, bx + ww + 1)):
                    continue                            # (room to walk all round it)
                if any(k.x - 2 < bx + ww and bx < k.x + k.w + 2 and k.y - 2 < by + hh and by < k.y + k.h + 2
                       for k in w.nodes.values()):
                    continue
                if not w.cant_build(self.side, kind, x, y, pay=False):
                    best = (v, x, y)
        return best[1:] if best else None

    def _peek(self, w, homes):
        """Sends one of the army to see what's at the nearest place for a base nobody's looked at."""
        us = [u for u in w.units(self.side) if not u.spec.get("worker") and not u.orders] or \
            [u for u in w.units(self.side) if u.spec.get("worker") and not u.load][:1]
        spots = [s for s in w.field.sites if not w.known(self.side, s["x"], s["y"])]
        if us and spots:
            h = homes[0]
            s = min(spots, key=lambda s: (s["x"] - h.x) ** 2 + (s["y"] - h.y) ** 2)
            w.order(self.side, [us[0].id], ["move", s["x"] + 0.5, s["y"] + 0.5])

    def _learn(self, w, side, kinds):
        for bs in list(kinds.values()):
            b = bs[0]
            if not b.done or not b.spec.get("studies") or b.queue:
                continue
            for what in sorted(b.spec["studies"], key=lambda k: (STUDIES[k]["levels"] > 1, side.known.get(k, 0), k)):
                ore, gas = w.cost(what, self.side)
                spare = 75 if STUDIES[what]["levels"] > 1 else 0
                if side.ore > ore + 100 and side.gas >= gas + spare and not w.study(self.side, b.id, what):
                    break

    def _train(self, w, side, makers, keep=None):
        ore, gas = (keep["ore"], keep["gas"]) if keep else (0, 0)
        mix = MIX[side.people]
        for b in sorted(makers, key=lambda b: (len(b.queue), -b.id)):
            if len(b.queue) > (1 if side.ore > 700 else 0):
                continue
            can = [k for k in b.spec["makes"] if k in mix and not w.lacks(self.side, k)]
            can = [(w.count(self.side, k) / mix[k][0], k) for k in can if w.count(self.side, k) < mix[k][1]]
            for i, (_, k) in enumerate(sorted(can)):
                u = UNITS[k]
                if side.ore - ore >= u["ore"] and side.gas - gas >= u["gas"]:
                    w.make(self.side, b.id, k)
                    break
                if i == 0 and side.ore < 400 and not keep and side.gas >= u["gas"]:
                    break                               # worth waiting for

    def _refound(self, w, side, roles, workers):
        """No base left: another, if there's the ore and a hand."""
        if not workers or side.ore < BUILDINGS[roles["home"]]["ore"] or any(
                o[0] == "build" for u in workers for o in u.orders) or w.of(self.side, roles["home"]):
            return
        u = workers[0]
        for s in sorted(w.field.sites, key=lambda s: (s["x"] - u.x) ** 2 + (s["y"] - u.y) ** 2):
            if not w.order(self.side, [u.id], ["build", roles["home"], s["x"] + 0.5, s["y"] + 0.5]):
                return

    # -- the army

    def _worth(self, us):
        return sum(u.spec.get("supply", 0) * (0.4 + 0.6 * u.hp / u.spec["hp"]) if u.spec["unit"] else
                   3.0 if u.spec["weapon"] and u.done else 0.0 for u in us if not u.spec.get("worker"))

    def _fight(self, w, side, roles, mine, homes, workers, army, foes, s):
        built = [b for b in mine if not b.spec["unit"]]
        c = w.n / 2
        threat, best = None, None
        for f in foes:
            for b in built:
                d = (f.x - b.x) ** 2 + (f.y - b.y) ** 2
                if d < 200 and f.weapon is not None and (best is None or d < best):
                    best, threat = d, f
        ids = {u.id for u in army}
        self.away = [i for i in self.away if i in ids]
        if homes:
            h = min(homes, key=lambda h: (h.x - c) ** 2 + (h.y - c) ** 2)
            dx, dy = c - h.x, c - h.y
            d = math.sqrt(dx * dx + dy * dy) or 1.0
            camp = (h.x + dx / d * 7, h.y + dy / d * 7)
        else:
            camp = (army[0].x, army[0].y) if army else (c, c)
        at_home = [u for u in army if u.id not in self.away]
        if threat is not None:
            crowd = [f for f in foes if (f.x - threat.x) ** 2 + (f.y - threat.y) ** 2 < 150]
            us = at_home + ([w.things[i] for i in self.away] if self._worth(crowd) > self._worth(at_home) else [])
            free = [u.id for u in us if not u.foe and (not u.orders or u.orders[0][0] != "attack" or
                    (u.orders[0][1] - threat.x) ** 2 + (u.orders[0][2] - threat.y) ** 2 > 40)]
            if free:
                w.order(self.side, free, ["attack", threat.x, threat.y])
            if self._worth(crowd) > self._worth(us) and len(crowd) < 7 and sum(
                    1 for u in workers if u.orders and u.orders[0][0] == "attack") < 8 and best < 90:
                hands = sorted((u for u in workers if u.orders and u.orders[0][0] == "gather"),
                               key=lambda u: ((u.x - threat.x) ** 2 + (u.y - threat.y) ** 2, u.id))[:2 * len(crowd)]
                if hands:
                    w.order(self.side, [u.id for u in hands], ["kill", threat.id])
        elif self.hunt and not foes and not w.recall[side.team]:
            self._search(w, army)
            return
        else:
            self.hunt = False
            back = [u.id for u in at_home if not u.orders and not u.foe and not u.mode and
                    (u.x - camp[0]) ** 2 + (u.y - camp[1]) ** 2 > 90]
            if back:
                w.order(self.side, back, ["attack", *camp])
        self._raid(w, side, army, at_home, foes, camp, threat, s)
        if s["care"]:
            self._tricks(w, side, army, foes, s)

    def _raid(self, w, side, army, at_home, foes, camp, threat, s):
        strong = self._worth(at_home)
        full = side.used > 170
        if not self.away:
            if w.time > s["early"] and threat is None and (strong >= self.wave or full):
                self.away = [u.id for u in at_home]
                self.goal, self.sent = self._target(w, side), len(self.away)
                self.wave = min(90, int(self.wave * 1.35) + 2)
            else:
                return
        elif len(at_home) >= 8 and threat is None and strong > self.wave * 0.4:
            self.away += [u.id for u in at_home]        # more, to join them
        us = [w.things[i] for i in self.away]
        if not us:
            self.goal = None
            return
        x, y = sum(u.x for u in us) / len(us), sum(u.y for u in us) / len(us)
        crowd = [f for f in foes if (f.x - x) ** 2 + (f.y - y) ** 2 < 220]
        if s["care"] and self._worth(crowd) > self._worth(us) * 1.7 and len(us) > 2 or self._worth(us) < 3:
            w.order(self.side, [u.id for u in us], ["move", *camp])
            self.away, self.goal = [], None
            return
        g = self.goal
        if g is None or w.lit(self.side, *g) and not any(
                (f.x - g[0]) ** 2 + (f.y - g[1]) ** 2 < 60 for f in foes) or (x - g[0]) ** 2 + (y - g[1]) ** 2 < 9:
            if g is not None:
                self.looked.append([int(g[0]), int(g[1])])
            g = self.goal = self._target(w, side)
        if g is None:
            self.away = []
            return
        # together: those in front wait for the rest
        ahead = []
        far = [(u.x - g[0]) ** 2 + (u.y - g[1]) ** 2 for u in us]
        mean = sum(far) / len(far)
        for u, d in zip(us, far):
            if u.foe or u.mode:
                continue
            if s["care"] and d < mean * 0.5 and d > 200 and len(us) > 5 and not crowd:
                ahead.append(u.id)
        go = [u.id for u in us if not u.foe and not u.mode and u.id not in ahead and
              (not u.orders or u.orders[0][0] != "attack" or
               (u.orders[0][1] - g[0]) ** 2 + (u.orders[0][2] - g[1]) ** 2 > 60)]
        if ahead:
            w.order(self.side, [i for i in ahead if w.things[i].orders], ["hold"])
            for i in ahead:
                w.things[i].orders = []
        if go:
            w.order(self.side, go, ["attack", *g])

    def _target(self, w, side):
        """Where to go: a foe's building it remembers, else where a foe might be."""
        homes = w.of(self.side)
        if not homes:
            return None
        h = homes[0]
        known = [(v[1], v[2]) for v in w.recall[side.team].values()]
        if known:
            return min(known, key=lambda k: ((k[0] - h.x) ** 2 + (k[1] - h.y) ** 2, k))
        spots = [(s["x"] + 0.5, s["y"] + 0.5) for s in w.field.sites if not w.lit(self.side, s["x"], s["y"])
                 and [int(s["x"] + 0.5), int(s["y"] + 0.5)] not in self.looked]
        starts = [(x + 0.5, y + 0.5) for x, y in w.field.starts]
        if not spots:                                   # nowhere it should be: look everywhere
            self.looked, self.hunt = [], True
            return None
        return min(spots, key=lambda k: (k not in starts, (k[0] - h.x) ** 2 + (k[1] - h.y) ** 2, k))

    def _search(self, w, army):
        """Goes over the whole field in small parties, first where nobody's been."""
        idle = [u for u in army if not u.orders and not u.foe and not u.mode]
        if not idle:
            return
        going = {(o[1], o[2]) for u in army for o in u.orders if o[0] == "attack"}
        spots = [(x + 0.5, y + 0.5) for y in range(4, w.n - 3, 6) for x in range(4, w.n - 3, 6)
                 if not w.lit(self.side, x, y) and w.open(x + 0.5, y + 0.5)]
        spots = [p for p in spots if not any((p[0] - a) ** 2 + (p[1] - b) ** 2 < 25 for a, b in going)]
        while idle and spots:
            u = idle[0]
            party = sorted(idle, key=lambda v: ((v.x - u.x) ** 2 + (v.y - u.y) ** 2, v.id))[:4]
            p = min(spots, key=lambda p: (w.known(self.side, *p), (p[0] - u.x) ** 2 + (p[1] - u.y) ** 2, p))
            spots.remove(p)
            for v in party:
                w.order(self.side, [v.id], ["attack", *p])
                idle.remove(v)

    def _tricks(self, w, side, army, foes, s):
        fighters = [f for f in foes if f.spec["unit"] or f.weapon is not None]
        if not fighters:
            for u in army:
                if u.mode == "anchor" and w.t - u.shot_t > 40:
                    w.order(self.side, [u.id], ["trick", "anchor"])
            return
        for u in army:
            for trick in u.spec["tricks"]:
                t = TRICKS[trick]
                if trick in ("tend", "burrow", "step"):
                    continue
                if trick == "surge":
                    if u.foe and u.hp > u.spec["hp"] * 0.6 and "surge" not in u.status and w.t - u.shot_t < 8:
                        w.order(self.side, [u.id], ["trick", "surge"])
                    continue
                if trick == "anchor":
                    near = any(2.5 < w.gap(u, f) < 11 and not f.spec["air"] for f in fighters)
                    if near != (u.mode == "anchor") and (near or w.t - u.shot_t > 40) and u.until <= w.t:
                        w.order(self.side, [u.id], ["trick", "anchor"])
                    continue
                if u.energy < t["energy"] or u.orders and u.orders[0][0] == "trick":
                    continue
                self._cast(w, u, trick, t, army, fighters)

    def _cast(self, w, u, trick, t, army, foes):
        r = t["range"] + 1.5
        if trick in ("mire", "broadside"):
            best = None
            for f in foes:
                if f.spec["air"] or w.gap(u, f) > r:
                    continue
                n = sum(1 for g in foes if not g.spec["air"] and (g.x - f.x) ** 2 + (g.y - f.y) ** 2 < t["splash"] ** 2)
                if n > (3 if trick == "mire" else 2) and (best is None or n > best[0]):
                    best = (n, f)
            if best and not any(z["kind"] == trick and (z["x"] - best[1].x) ** 2 + (z["y"] - best[1].y) ** 2 < 6
                                for z in w.zones):
                w.order(self.side, [u.id], ["trick", trick, best[1].x, best[1].y])
        elif trick == "unmake":
            big = [f for f in foes if f.hp + f.shield > 150 and f.spec["unit"] and w.gap(u, f) < r]
            if big:
                w.order(self.side, [u.id], ["trick", trick, max(big, key=lambda f: (f.hp + f.shield, f.id)).id])
        else:
            for v in army:
                if v is u or w.gap(u, v) > r or w.t - v.hit_t > 20:
                    continue
                if trick == "mend" and v.has("living") and v.hp < v.spec["hp"] * 0.5 and "mend" not in v.status or \
                        trick == "aegis" and v.spec["shield"] and v.shield < v.spec["shield"] * 0.5 and \
                        "aegis" not in v.status:
                    w.order(self.side, [u.id], ["trick", trick, v.id])
                    break


__all__ = ["Mind", "LEVELS", "MIX"]
