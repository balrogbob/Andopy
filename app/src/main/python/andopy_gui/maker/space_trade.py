"""Trade in maker space games (space settings "trade": {"on": true}): markets, missions, NPC traders and police,
and the law. maker/space_play.py's Flight makes one Trade and calls it; the goods, markets and mission
boards are procibattle.trade's.

Every inhabited planet, station and belt outpost has a market (its economy's goods cheap, what it needs
dear; havens, the pirates' hideouts, deal in contraband too) and a mission board:

    delivery   sealed cargo carried to another place (it takes room in the hold; paid on arrival)
    courier    a parcel, a long way, quick money
    supply     bring tonnes of a good the place is short of (buy them anywhere)
    bounty     destroy a named pirate in a system (they turn up when you get there)
    raid       (havens) destroy traders in a system

Traders fly between the places and the gates, police patrol and fight pirates. Shooting a trader or the
police is a crime: you are wanted in that system (one to five stars), the police come for you and lawful
places won't let you dock until it wears off (a level every two minutes out of their sight) or a haven
clears your record for a price. Destroyed traders spill their cargo in canisters: fly through them to scoop
it up. Known pirates (notoriety 3 and up: traders destroyed) are left alone by other pirates.

Hooks for scripts: on_trade(game, good, tonnes, credits) (tonnes < 0 when selling), on_mission(game, mission)
when one is done. game.trade is the Trade: .markets, .missions (active), .wanted(), .notoriety, .canisters.
"""

import random

import numpy as np

from andopy_gui import imgui
from andopy_gui.maker import space as sp

MAX_MISSIONS = 5
WANTED_DECAY = 120.0      # seconds out of police sight for a star to go
SCOOP = 45.0
CLEAR_COST = 900          # credits a star at a haven


def _trade():
    from procibattle import trade
    return trade


def _np(v):
    return np.array(v, dtype=np.float32)


def _dist(a, b):
    return float(np.linalg.norm(np.asarray(a, dtype=np.float32) - np.asarray(b, dtype=np.float32)))


def cargo_name(key):
    """The name of what's in a hold: a good, or a mission's sealed cargo or parcel."""
    if "#" in key:
        return "Sealed cargo" if key.startswith("sealed") else "Parcel"
    return _trade().good_name(key)


class Trade:
    def __init__(self, flight):
        self.f = flight
        self.st = flight.st["trade"]
        self.markets = {}            # place key -> procibattle.trade.Market
        self.places = {d["key"]: d for d in sp.all_docks(flight.st)}
        self.boards = {}             # place key -> (visit number, missions offered)
        self.visits = {}
        self.missions = []           # accepted, not yet done
        self.done = 0
        self.stars = {}              # system index -> wanted level (0-5)
        self.cool = {}               # system index -> seconds since the police last saw you
        self.notoriety = 0
        self.canisters = []          # {"pos", "good", "amount", "t"}
        self.npcs = []               # traders and police in this system (space_play.Craft)
        self.spawn_t = 0.0
        self.tab = "Market"

    # ---------------------------------------------------------------- saved games
    KEPT = ("boards", "visits", "missions", "done", "stars", "cool", "notoriety")

    def state(self):
        return dict({k: getattr(self, k) for k in self.KEPT}, markets={k: m.state() for k, m in self.markets.items()})

    def load(self, d):
        for k in self.KEPT:
            setattr(self, k, d[k])
        for m in d["markets"]:
            self.markets[m] = _trade().Market.load(d["markets"][m])

    # ---------------------------------------------------------------- the law
    def wanted(self, k=None):
        return int(self.stars.get(self.f.index if k is None else k, 0))

    def crime(self, stars, what=""):
        k = self.f.index
        before = self.wanted(k)
        self.stars[k] = min(5, before + stars)
        self.cool[k] = 0.0
        if self.stars[k] > before:
            self.f.say(f"{what + ': ' if what else ''}you are wanted in {self.f.system['name']} "
                       f"({'*' * self.stars[k]})", 3.5)
            self.f.play("alarm", 0.6)
            self.f.hail(f"{self.f.system['name']} police", "police", "halt", True)
        for n in self.npcs:
            if n.team == "police":
                n.angry = True

    def clear_cost(self):
        return CLEAR_COST * sum(self.stars.values())

    def clear_record(self):
        cost = self.clear_cost()
        if cost <= 0 or self.f.player.gold < cost:
            return False
        self.f.player.gold -= cost
        self.stars.clear()
        for n in self.npcs:
            if n.team == "police":
                n.angry = False
        self.f.play("coin")
        self.f.say("Your record is clean again.")
        return True

    def pirate_friend(self):
        return self.notoriety >= 3

    def can_dock(self, place):
        d = self.places.get(self.key(place))
        if d is None or d.get("haven"):
            return True
        return self.wanted() == 0

    # ---------------------------------------------------------------- places and markets
    def key(self, place):
        return f"{self.f.index}:{place.name}"

    def place_of(self, place):
        return self.places.get(self.key(place))

    def market(self, key):
        if key not in self.markets and key in self.places:
            d = self.places[key]
            self.markets[key] = _trade().Market(d["economy"], seed=sum(map(ord, key)))
        return self.markets.get(key)

    def here(self):
        t = self.f.docked
        return self.market(self.key(t)) if t is not None else None

    def room(self):
        c = self.f.craft
        return c.capacity - c.cargo

    def buy(self, good, n):
        """Buys n tonnes here (as many as the hold, the stock and the credits allow); tonnes bought."""
        m, c, p = self.here(), self.f.craft, self.f.player
        if m is None or not m.trades(good):
            return 0
        n = int(min(n, self.room(), m.can_buy(good)))
        while n > 0 and m.quote(good, n, "buy") > p.gold:
            n -= 1
        if n <= 0:
            self.f.play("ui_error")
            return 0
        cost = m.buy(good, n)
        p.gold -= cost
        c.hold[good] = c.hold.get(good, 0) + n
        self.f.play("coin", 0.6)
        self.f.scripts.call("on_trade", self.f, good, n, -cost)
        return n

    def sell(self, good, n):
        """Sells n tonnes here (as many as you have); credits paid."""
        m, c = self.here(), self.f.craft
        n = int(min(n, c.hold.get(good, 0)))
        if m is None or n <= 0 or not m.trades(good):
            return 0
        got = m.sell(good, n)
        c.hold[good] -= n
        if c.hold[good] <= 0:
            del c.hold[good]
        self.f.player.gold += got
        self.f.play("coin", 0.7)
        self.f.scripts.call("on_trade", self.f, good, -n, got)
        return got

    # ---------------------------------------------------------------- missions
    def board(self, place):
        """The missions offered at a place (the same until you come back another time)."""
        key = self.key(place)
        visit = self.visits.get(key, 0)
        if key not in self.boards or self.boards[key][0] != visit:
            d = self.places.get(key)
            if d is None:
                return []
            here = dict(d)
            places = list(self.places.values())
            hops = sp.jumps(self.f.st, d["system"])
            for q in places:
                q["jumps"] = hops[q["system"]] or 0
            ms = _trade().missions(here, places, seed=visit * 7 + self.done, count=4,
                                   danger=int(self.f.st.get("danger", 1)))
            taken = {m["id"] for m in self.missions}
            self.boards[key] = (visit, [m for m in ms if m["id"] not in taken])
        return self.boards[key][1]

    def accept(self, m):
        c = self.f.craft
        if len(self.missions) >= MAX_MISSIONS:
            self.f.say(f"You can take on {MAX_MISSIONS} missions at once.")
            return False
        if m["kind"] in ("delivery", "courier"):
            if self.room() < m["amount"]:
                self.f.say("Not enough room in the hold.")
                self.f.play("ui_error")
                return False
            c.hold[f"{'sealed' if m['kind'] == 'delivery' else 'parcel'}#{m['id']}"] = m["amount"]
        self.missions.append(m)
        for key, (v, ms) in self.boards.items():
            self.boards[key] = (v, [x for x in ms if x is not m])
        self.f.play("ui_confirm", 0.6)
        if m["kind"] == "bounty" and m["system"] == self.f.index:
            self.spawn_target(m)
        return True

    def abandon(self, m):
        c = self.f.craft
        for k in list(c.hold):
            if k.endswith("#" + m["id"]):
                del c.hold[k]
        self.missions = [x for x in self.missions if x is not m]

    def complete(self, m):
        self.missions = [x for x in self.missions if x is not m]
        self.f.player.gold += m["reward"]
        self.done += 1
        self.f.say(f"Mission done: {m['text']}. +{m['reward']} credits", 4.0)
        self.f.play("ui_confirm")
        self.f.happened("quest", m["kind"])
        self.f.scripts.call("on_mission", self.f, m)

    def docked_at(self, place):
        """Missions that end here; a new visit (a fresh board next time)."""
        key = self.key(place)
        self.visits[key] = self.visits.get(key, 0) + 1
        c = self.f.craft
        for m in list(self.missions):
            if m.get("to") != key:
                continue
            if m["kind"] in ("delivery", "courier"):
                hk = f"{'sealed' if m['kind'] == 'delivery' else 'parcel'}#{m['id']}"
                if c.hold.pop(hk, 0):
                    self.complete(m)
            elif m["kind"] == "supply" and c.hold.get(m["good"], 0) >= m["amount"]:
                c.hold[m["good"]] -= m["amount"]
                if c.hold[m["good"]] <= 0:
                    del c.hold[m["good"]]
                self.complete(m)

    def spawn_target(self, m):
        f = self.f
        if any(p.name == m["target"] and p.alive for p in f.foes):
            return
        level = max(1, min(5, int(f.st.get("danger", 1)) + 1))
        cls = "gunship" if level < 4 else "frigate"
        home = f.stations[-1].pos if f.stations else _np((1500, 0, 0))
        p = f.spawn_pirate(cls, near=home + _np((random.uniform(-900, 900), 0, random.uniform(-900, 900))),
                           name=m["target"], tier=min(3, level))
        p.angry = False
        p.home = p.pos.copy()
        p.bounty = m["id"]

    def entered(self, plan):
        """A new system: its traders and police, and any bounty target."""
        f = self.f
        self.npcs, self.canisters = [], []
        for k, t in enumerate(plan.get("traders", [])):
            self.npcs.append(self.new_trader(t, first=True))
        for k, p in enumerate(plan.get("police", [])):
            self.npcs.append(self.new_police(p, k))
        for m in self.missions:
            if m["kind"] == "bounty" and m["system"] == f.index:
                self.spawn_target(m)
        self.cool.setdefault(f.index, 0.0)

    # ---------------------------------------------------------------- NPC ships
    def pirate_target(self, p, within):
        """Who pirate p goes for: the nearest trader, police ship or (unless you're one of them and haven't
        shot at them) you, within range; None."""
        f, c = self.f, self.f.craft
        out = [n for n in self.npcs if n.alive and _dist(n.pos, p.pos) < within]
        out += [a for a in f.allies() if _dist(a.pos, p.pos) < within]
        if c.alive and f.docked is None and _dist(c.pos, p.pos) < within and \
                (not self.pirate_friend() or getattr(p, "provoked", False)):
            out.append(c)
        return min(out, key=lambda n: _dist(n.pos, p.pos)) if out else None

    def lost(self):
        """The ship was lost: the missions whose cargo went with it fail."""
        gone = [m for m in self.missions if m["kind"] in ("delivery", "courier")]
        self.missions = [m for m in self.missions if m not in gone]
        if gone:
            self.f.say(f"{len(gone)} mission{'s' if len(gone) > 1 else ''} failed: the cargo is lost.", 4.0)

    def _ends(self):
        f = self.f
        return [t for t in f.stations if self.places.get(self.key(t))] + f.worlds + f.gates

    def new_trader(self, spec, first=False):
        from andopy_gui.maker.space_play import Craft, _sy
        f = self.f
        ends = self._ends() or f.gates
        a = random.choice(ends)
        b = random.choice([e for e in ends if e is not a] or ends)
        d = _sy().stock(spec["class"], style=random.choice(["plated", "sleek", "lattice"]),
                        trim="armour_white", seed=spec["seed"], name=f"Trader {spec['class']}")
        out = a.pos / max(1.0, float(np.linalg.norm(a.pos)))
        start = a.pos - out * (a.size + 120.0)
        if first:                                   # already on the way: part way along
            start = start + (b.pos - start) * random.uniform(0.1, 0.8)
        from procibattle.names import Names
        n = Craft(f, d, start, 0.0, "trader", f"{Names(random.randrange(1 << 20), 'flowing').word().capitalize()} "
                  f"({spec['class']})")
        n.goal, n.home = b, start.copy()
        n.hold = dict(_trade().cargo_of(spec["class"], random.Random(spec["seed"])))
        n.fleeing = 0.0
        return n

    def new_police(self, spec, k):
        from andopy_gui.maker.space_play import Craft, _sy
        f = self.f
        ends = [t for t in f.stations if not (self.place_of(t) or {}).get("haven")] + f.worlds or f.gates
        base = ends[k % len(ends)] if ends else None
        at = (base.pos if base is not None else _np((800, 0, 0))) + _np((random.uniform(-400, 400), 0,
                                                                          random.uniform(-400, 400)))
        d = _sy().stock(spec["class"], style="sleek", trim="armour_white", seed=spec["seed"], tier=2,
                        name="Police " + spec["class"])
        n = Craft(f, d, at, random.uniform(0, 360), "police", f"Police {spec['class']}")
        n.home, n.goal = at.copy(), None
        n.angry = self.wanted() > 0
        return n

    def hostile(self, by, other):
        """Whether a bolt fired by ship by hurts ship other."""
        team = by.team
        if other is by or other.team == team:
            return False
        if team == "player":            # your own guns hit anything; your carrier's and drones' only foes
            if by is self.f.craft:
                return True
            return other.team == "pirate" or (other.team == "police" and self.wanted() > 0)
        if team == "pirate":
            return other.team in ("player", "trader", "police")
        if team == "police":
            return other.team == "pirate" or (other.team == "player" and self.wanted() > 0)
        return other.team == "pirate" or (other.team == "player" and getattr(by, "_hit_by_player", False))

    def shot(self, ship, by):
        """A ship was hit; by the player, it may be a crime."""
        if by is self.f.craft and ship.team in ("trader", "police"):
            if getattr(ship, "_hit_by_player", False) is False:
                ship._hit_by_player = True
                self.crime(1 if ship.team == "trader" else 2, "Attacking " + ship.name)
            if ship.team == "trader":
                ship.fleeing = 20.0

    def destroyed(self, ship, by):
        """An NPC ship destroyed: canisters, crimes, notoriety, raid missions."""
        f = self.f
        if ship.team in ("trader", "police") and by is f.craft:
            self.crime(2 if ship.team == "trader" else 3, "Destroying " + ship.name)
            if ship.team == "trader":
                self.notoriety += 1
                if self.notoriety == 3:
                    f.say("Word gets round: the pirates count you as one of their own now.", 4.5)
                for m in list(self.missions):
                    if m["kind"] == "raid" and m["system"] == f.index:
                        m["done"] += 1
                        if m["done"] >= m["count"]:
                            self.complete(m)
        for good, amount in getattr(ship, "hold", {}).items():
            if amount > 0:
                at = ship.pos + _np((random.uniform(-25, 25), 0, random.uniform(-25, 25)))
                self.canisters.append({"pos": at, "good": good, "amount": int(amount), "t": 120.0})
        if ship.team == "pirate":
            for m in list(self.missions):
                if m["kind"] == "bounty" and getattr(ship, "bounty", None) == m["id"]:
                    self.complete(m)

    def step(self, dt):
        f, c = self.f, self.f.craft
        for m in self.markets.values():
            m.tick(dt)
        k = f.index
        police = [n for n in self.npcs if n.team == "police" and n.alive]
        seen = any(_dist(n.pos, c.pos) < 1800 for n in police)
        if self.wanted(k) > 0:
            self.cool[k] = 0.0 if seen else self.cool.get(k, 0.0) + dt
            if self.cool[k] > WANTED_DECAY:
                self.stars[k] -= 1
                self.cool[k] = 0.0
                f.say(f"The police lose interest: {'*' * self.stars[k] or 'no longer wanted'}", 3.0)
                if not self.stars[k]:
                    for n in police:
                        n.angry = False
        for n in list(self.npcs):
            if not n.alive:
                continue
            if n.team == "trader":
                self._trader(n, dt)
            else:
                self._police(n, dt)
            f._keep_clear(n)
            n.recharge(dt)
        self.npcs = [n for n in self.npcs if n.alive and not getattr(n, "gone", False)]
        self.spawn_t -= dt
        want = len((f.system or {}).get("traders", []))
        if self.spawn_t <= 0 and sum(1 for n in self.npcs if n.team == "trader") < want:
            self.spawn_t = 20.0
            self.npcs.append(self.new_trader(random.choice(f.system["traders"])))   # (its seed: the model is kept)
        for can in list(self.canisters):
            can["t"] -= dt
            if can["t"] <= 0:
                self.canisters = [x for x in self.canisters if x is not can]
            elif _dist(can["pos"], c.pos) < SCOOP + c.radius:
                take = min(can["amount"], c.capacity - c.cargo)
                if take > 0:
                    c.hold[can["good"]] = c.hold.get(can["good"], 0) + take
                    can["amount"] -= take
                    f.play("pickup", 0.6)
                    f.say(f"Scooped {take} t of {cargo_name(can['good']).lower()}", 2.5)
                if can["amount"] <= 0:
                    self.canisters = [x for x in self.canisters if x is not can]
                elif take <= 0 and can.get("told", 0) <= 0:
                    can["told"] = 1
                    f.say("The hold is full.", 2.0)

    def _fly_to(self, n, at, dt, throttle=0.8):
        from andopy_gui.maker.space_play import _bearing, _wrap
        err = _wrap(_bearing(n.pos, at) - n.yaw)
        n.steer(-max(-1.0, min(1.0, err / 25.0)), throttle, dt)

    def _trader(self, n, dt):
        f = self.f
        if n.fleeing > 0:                          # run from the player, toward the nearest gate
            n.fleeing -= dt
            gate = min(f.gates, key=lambda g: _dist(g.pos, n.pos)) if f.gates else None
            if gate is not None:
                self._fly_to(n, gate.pos, dt, 1.0)
            if n.weapons and _dist(n.pos, f.craft.pos) < 500:
                n.fire(dt, f.craft, True)
            if gate is not None and _dist(n.pos, gate.pos) < gate.size + 60:
                n.gone = True
            return
        goal = n.goal
        self._fly_to(n, goal.pos, dt, 0.7)
        if _dist(n.pos, goal.pos) < goal.size + 90:     # arrived: docks or jumps out
            n.gone = True

    def _police(self, n, dt):
        f = self.f
        foes = [p for p in f.pirates() if _dist(p.pos, n.pos) < 2200]
        target = min(foes, key=lambda p: _dist(p.pos, n.pos)) if foes else None
        if target is None and self.wanted() > 0 and _dist(f.craft.pos, n.pos) < 3000 and f.docked is None:
            target = f.craft
        if target is not None:
            from andopy_gui.maker.space_play import _bearing, _wrap
            d = _dist(target.pos, n.pos)
            reach = max([float(w.get("range", 900)) * 0.35 for w in n.weapons] or [300.0])  # (space_play.RANGE)
            aim = _bearing(n.pos, target.pos)
            err = _wrap(aim - n.yaw) if d > reach * 0.35 else _wrap(aim + 140.0 - n.yaw)
            n.steer(-max(-1.0, min(1.0, err / 25.0)), 1.0 if d > reach * 0.6 else 0.55, dt)
            n.fire(dt, target, abs(_wrap(aim - n.yaw)) < 12.0 and d < reach or
                   any(w.get("kind") == "turret" for w in n.weapons) and d < reach)
        else:
            from andopy_gui.maker.space_play import _bearing, _wrap
            aim = _bearing(n.pos, n.home) + 70.0
            err = _wrap(aim - n.yaw) if _dist(n.pos, n.home) > 300 else 20.0
            n.steer(-max(-1.0, min(1.0, err / 30.0)), 0.4, dt)

    # ---------------------------------------------------------------- drawing
    def draw(self, r, eye, ball):
        from andopy_gui import scene
        for n in self.npcs:
            if n.alive and _dist(n.pos, eye) < 6000:
                n.draw(r)
        for can in self.canisters:
            r.draw(ball, scene.translate(*can["pos"]) @ scene.scale(4.0), None, (1.0, 0.85, 0.3), glow=1.2)

    def radar_dots(self):
        out = [(n.pos, (1.0, 0.85, 0.3, 1.0) if n.team == "trader" else (0.4, 0.6, 1.0, 1.0), 3.0)
               for n in self.npcs if n.alive]
        out += [(can["pos"], (1.0, 1.0, 1.0, 0.9), 2.0) for can in self.canisters]
        return out

    def hud(self):
        c = self.f.craft
        imgui.text(f"Cargo {c.cargo} / {c.capacity} t")
        if self.wanted():
            imgui.same_line()
            imgui.text_colored((1, 0.35, 0.3, 1), "  WANTED " + "*" * self.wanted())
        if self.notoriety >= 3:
            imgui.same_line()
            imgui.text_colored((1, 0.6, 0.3, 1), "  pirate")
        for m in self.missions[:2]:
            extra = f" ({m['done']}/{m['count']})" if m["kind"] == "raid" else ""
            imgui.text_disabled(("> " + m["text"] + extra)[:70])

    # ---------------------------------------------------------------- docked
    def window(self, t):
        """The docked place's market and mission board (in the station window)."""
        if imgui.begin_tab_bar("##trade"):
            if imgui.begin_tab_item("Market"):
                self.market_tab(t)
                imgui.end_tab_item()
            if imgui.begin_tab_item("Missions"):
                self.missions_tab(t)
                imgui.end_tab_item()
            if (self.place_of(t) or {}).get("haven") and imgui.begin_tab_item("Fixer"):
                self.fixer_tab()
                imgui.end_tab_item()
            imgui.end_tab_bar()

    def market_tab(self, t):
        T, m, c = _trade(), self.here(), self.f.craft
        if m is None:
            imgui.text_disabled("No market here.")
            return
        imgui.text_disabled(f"{T.ECONOMIES[m.economy][2]}.  Hold {c.cargo} / {c.capacity} t")
        flags = imgui.TableFlags_.row_bg | imgui.TableFlags_.sizing_stretch_prop
        if imgui.begin_table("##market", 5, flags):
            for h in ("Good", "Buy", "Sell", "Hold", ""):
                imgui.table_setup_column(h)
            imgui.table_headers_row()
            for g in m.goods():
                imgui.table_next_row()
                imgui.table_next_column()
                col = (1, 0.6, 0.35, 1) if not T.legal(g) else (1, 1, 1, 1)
                imgui.text_colored(col, T.good_name(g))
                imgui.table_next_column()
                imgui.text(f"{m.price(g, 'buy')}" if m.can_buy(g) > 0 else "-")
                imgui.table_next_column()
                imgui.text(f"{m.price(g, 'sell')}")
                imgui.table_next_column()
                imgui.text(str(c.hold.get(g, 0)))
                imgui.table_next_column()
                if imgui.small_button(f"+1##b{g}"):
                    self.buy(g, 1)
                imgui.same_line()
                if imgui.small_button(f"+10##b{g}"):
                    self.buy(g, 10)
                imgui.same_line()
                if imgui.small_button(f"-1##s{g}"):
                    self.sell(g, 1)
                imgui.same_line()
                if imgui.small_button(f"all##s{g}"):
                    self.sell(g, c.hold.get(g, 0))
            imgui.end_table()
        known = {k: v for k, v in self.markets.items()}
        best = T.best_trades(known, self.key(t)) if len(known) > 1 else []
        if best:
            imgui.text_disabled("From what you've seen: " + ", ".join(
                f"{T.good_name(g).lower()} to {self.places[to]['name']} (+{gain}/t)" for gain, g, to in best))
        loose = [k for k in c.hold if "#" in k]
        if loose:
            imgui.text_disabled("Mission cargo: " + ", ".join(f"{cargo_name(k)} {c.hold[k]} t" for k in loose))

    def missions_tab(self, t):
        for m in list(self.board(t)):
            imgui.text_wrapped(m["text"])
            imgui.text_disabled(f"{m['reward']} credits" + (f"   {m['amount']} t" if m["kind"] in
                                                             ("delivery", "supply") else ""))
            imgui.same_line()
            if imgui.small_button(f"Accept##{m['id']}"):
                self.accept(m)
            imgui.separator()
        if not self.board(t):
            imgui.text_disabled("Nothing on the board. Come back later.")
        if self.missions:
            imgui.separator_text(f"Yours ({len(self.missions)}/{MAX_MISSIONS})")
            for m in list(self.missions):
                extra = f" ({m['done']}/{m['count']})" if m["kind"] == "raid" else ""
                imgui.text_wrapped(m["text"] + extra)
                imgui.same_line()
                if imgui.small_button(f"Drop##{m['id']}"):
                    self.abandon(m)

    def fixer_tab(self):
        imgui.text_wrapped("Nobody here asks where the cargo came from. For a price, records go missing.")
        cost = self.clear_cost()
        imgui.begin_disabled(cost <= 0 or self.f.player.gold < cost)
        if imgui.button(f"Clear your record ({cost} credits)" if cost else "Your record is clean", (-1, 0)):
            self.clear_record()
        imgui.end_disabled()
        imgui.text_disabled(f"Notoriety {self.notoriety}" + ("  (the pirates leave you be)"
                                                            if self.pirate_friend() else ""))
