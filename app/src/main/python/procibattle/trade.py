"""Space trade: goods, the markets of planets and stations, and the missions they post. Standard library only:
a game keeps the state (JSON), draws it and flies the ships.

    from procibattle import trade
    m = trade.Market("agricultural", seed=4)            # a market of an economy
    m.price("food", "buy"), m.price("food", "sell")      # what the player pays, and what they're paid
    m.buy("food", 10)                                    # credits it costs (stock goes down, price up)
    m.sell("machinery", 5)                               # credits it pays (stock up, price down)
    m.tick(60.0)                                         # a minute later: stocks drift back
    state = m.state(); m2 = trade.Market.load(state)     # JSON round trip
    trade.missions(here, places, seed=1)                 # a mission board (see missions)
    trade.cargo_of("courier", trade.rng_for(3))          # what an NPC ship carries

Goods (GOODS) have a base price; an economy (ECONOMIES) makes some (cheap, plenty of them) and needs others
(dear, few). Every market has a buy price above its sell price (SPREAD). Contraband (legal False) is only
traded at havens: markets whose economy is "haven" (pirate outposts), which also pay for anything.
Prices follow the stock: each tonne bought makes the next a little dearer, each sold a little cheaper, and
stocks drift back to their level over minutes.

Missions (MISSION_KINDS): "delivery" (sealed cargo, carried for a fee: it takes room in the hold),
"supply" (bring tonnes of a good the place is short of, bought anywhere), "bounty" (destroy a named pirate
in a system), "raid" (havens: destroy traders in a system) and "courier" (a small parcel, a long way, quick
money). Each is a dict with an id, a kind, from, to (a place key), to_name, system, good, amount, reward,
target and text.
"""

import random

GOODS = {  # id: (name, base price a tonne, legal)
    "food": ("Food", 20, True), "water": ("Water", 12, True), "textiles": ("Textiles", 35, True),
    "ore": ("Ore", 40, True), "metals": ("Metals", 70, True), "fuel": ("Fuel", 45, True),
    "machinery": ("Machinery", 120, True), "electronics": ("Electronics", 160, True),
    "medicine": ("Medicine", 140, True), "luxuries": ("Luxuries", 220, True),
    "weapons": ("Weapons", 260, False), "relics": ("Alien relics", 400, False),
}
GOOD_IDS = list(GOODS)
# economy: (what it makes, what it needs, name)
ECONOMIES = {
    "agricultural": (["food", "water", "textiles"], ["machinery", "electronics", "medicine", "fuel"],
                     "agricultural world"),
    "industrial": (["machinery", "metals", "fuel"], ["ore", "food", "water", "textiles"], "industrial world"),
    "hightech": (["electronics", "medicine", "luxuries"], ["metals", "food", "machinery"], "high-tech world"),
    "mining": (["ore", "metals"], ["food", "water", "machinery", "medicine"], "mining outpost"),
    "trade": ([], [], "trade station"),
    "haven": (["weapons", "relics"], ["food", "medicine", "luxuries", "fuel"], "pirate haven"),
}
SPREAD = 0.08            # buy price over the mid price, and sell price under it
MISSION_KINDS = ("delivery", "supply", "bounty", "raid", "courier")


def rng_for(*parts):
    return random.Random("trade-" + "-".join(str(p) for p in parts))


def good_name(g):
    return GOODS[g][0] if g in GOODS else str(g)


def legal(g):
    return GOODS.get(g, ("", 0, True))[2]


class Market:
    """A market: its economy, a stock and a normal stock for each good it trades, and prices from them."""

    def __init__(self, economy="trade", seed=0):
        if economy not in ECONOMIES:
            raise ValueError(f"unknown economy {economy!r}: use one of {list(ECONOMIES)}")
        self.economy, self.seed = economy, seed
        makes, needs, _ = ECONOMIES[economy]
        r = rng_for("market", economy, seed)
        self.level, self.stock, self.factor = {}, {}, {}
        for g in GOOD_IDS:
            if not legal(g) and economy != "haven":
                continue
            if g in makes:
                level, factor = r.randint(120, 260), r.uniform(0.55, 0.75)
            elif g in needs:
                level, factor = r.randint(10, 40), r.uniform(1.3, 1.6)
            else:
                level, factor = r.randint(40, 90), r.uniform(0.9, 1.12)
            self.level[g], self.stock[g], self.factor[g] = level, level, round(factor, 3)

    def goods(self):
        return list(self.level)

    def trades(self, g):
        return g in self.level

    def mid(self, g):
        """The price a tonne between buying and selling, from how the stock stands to its level."""
        base = GOODS[g][1] * self.factor[g]
        short = self.level[g] / max(1.0, self.stock[g] + self.level[g] * 0.25)
        return base * max(0.5, min(2.0, 0.6 + 0.5 * short))

    def price(self, g, side="buy"):
        """What the player pays a tonne ("buy") or is paid ("sell"); None if this market doesn't trade it."""
        if g not in self.level:
            return None
        m = self.mid(g)
        return max(1, int(round(m * (1 + SPREAD if side == "buy" else 1 - SPREAD))))

    def can_buy(self, g):
        return int(self.stock.get(g, 0))

    def buy(self, g, n):
        """The player buys n tonnes: what it costs (each tonne at the price as it moves), or None."""
        n = int(n)
        if g not in self.level or n <= 0 or n > self.stock[g]:
            return None
        total = 0
        for _ in range(n):
            total += self.price(g, "buy")
            self.stock[g] -= 1
        return total

    def sell(self, g, n):
        """The player sells n tonnes: what they get, or None if it isn't traded here."""
        n = int(n)
        if g not in self.level or n <= 0:
            return None
        total = 0
        for _ in range(n):
            total += self.price(g, "sell")
            self.stock[g] += 1
        return total

    def quote(self, g, n, side="buy"):
        """What n tonnes would cost or pay now, without trading."""
        keep = self.stock.get(g)
        total = (self.buy if side == "buy" else self.sell)(g, n)
        if keep is not None:
            self.stock[g] = keep
        return total

    def tick(self, dt):
        """Stocks drift back toward their levels (about a third of the way a minute)."""
        k = min(1.0, dt / 180.0)
        for g, level in self.level.items():
            self.stock[g] += (level - self.stock[g]) * k

    def state(self):
        return {"economy": self.economy, "seed": self.seed, "stock": {g: round(v, 2) for g, v in self.stock.items()}}

    @classmethod
    def load(cls, state):
        m = cls(state["economy"], state.get("seed", 0))
        for g, v in state.get("stock", {}).items():
            if g in m.stock:
                m.stock[g] = float(v)
        return m


def best_trades(markets, here, top=3):
    """Goods worth carrying from market here (a key of markets) to another: [(profit a tonne, good, to)]."""
    out = []
    a = markets[here]
    for key, m in markets.items():
        if key == here:
            continue
        for g in a.goods():
            if m.trades(g) and a.can_buy(g) > 0:
                gain = m.price(g, "sell") - a.price(g, "buy")
                if gain > 0:
                    out.append((gain, g, key))
    return sorted(out, reverse=True)[:top]


def missions(here, places, seed=0, count=4, danger=1):
    """A mission board for place here: a dict {"key", "name", "system", "economy"}; places are every place
    (the same dicts, with "jumps" from here, "haven" and "system_name"). Returns up to count missions."""
    r = rng_for("missions", here["key"], seed)
    others = [p for p in places if p["key"] != here["key"] and not p.get("haven")]
    out = []
    makes, needs, _ = ECONOMIES[here.get("economy", "trade")]
    systems = sorted({(p["system"], p.get("system_name", "")) for p in places})
    haven = here.get("economy") == "haven"
    for k in range(count * 3):
        if len(out) >= count:
            break
        kind = r.choice(["raid", "raid", "courier", "delivery"] if haven
                        else ["delivery", "delivery", "supply", "bounty", "courier"])
        m = {"id": f"{here['key']}#{seed}#{k}", "kind": kind, "from": here["key"], "from_name": here["name"],
             "to": None, "to_name": "", "system": here["system"], "system_name": here.get("system_name", ""),
             "good": None, "amount": 0, "reward": 0, "target": None, "count": 0, "done": 0}
        if kind in ("delivery", "courier", "supply"):
            if not others:
                continue
            to = r.choice(others)
            hops = int(to.get("jumps", 0))
            m.update(to=to["key"], to_name=to["name"], system=to["system"], system_name=to.get("system_name", ""))
            if kind == "delivery":
                m["good"] = "sealed"
                m["amount"] = r.choice([10, 20, 30, 40, 60])
                m["reward"] = int(m["amount"] * (14 + 10 * hops) + 150)
                m["text"] = f"Carry {m['amount']} t of sealed cargo to {to['name']}"
            elif kind == "courier":
                m["good"] = "parcel"
                m["amount"] = 1
                m["reward"] = int(400 + 450 * hops + r.randint(0, 200))
                m["text"] = f"Rush a parcel to {to['name']}"
            else:
                tmakes, tneeds, _ = ECONOMIES[to.get("economy", "trade")]
                wants = [g for g in tneeds if legal(g)] or ["food"]
                m["good"] = r.choice(wants)
                m["amount"] = r.choice([5, 10, 15, 20, 30])
                m["reward"] = int(m["amount"] * GOODS[m["good"]][1] * (1.6 + 0.2 * hops))
                m["text"] = f"Bring {m['amount']} t of {good_name(m['good']).lower()} to {to['name']}"
        elif kind == "bounty":
            sys_k, sys_name = r.choice(systems)
            from .names import Names
            name = Names(r.randrange(1 << 30), "hard").word().capitalize()
            m.update(system=sys_k, system_name=sys_name, target=f"{name} the Wolf" if r.random() < 0.3 else
                     f"{name}'s gang", count=1)
            m["reward"] = int(1200 + 600 * danger + r.randint(0, 600))
            m["text"] = f"Destroy {m['target']}, last seen in {sys_name}"
        else:  # raid
            sys_k, sys_name = r.choice(systems)
            n = r.randint(2, 4)
            m.update(system=sys_k, system_name=sys_name, count=n)
            m["reward"] = int(900 * n + r.randint(0, 800))
            m["text"] = f"Hit the trade lanes of {sys_name}: destroy {n} traders"
        out.append(m)
    return out


TRADER_CARGO = {"courier": 30, "shuttle": 15, "freighter": 300, "miner": 150, "battleboat": 40}


def cargo_of(cls, r):
    """What an NPC trader of a hull class carries: {good: tonnes} (dropped as canisters if it's destroyed)."""
    room = TRADER_CARGO.get(cls, 20)
    goods = r.sample([g for g in GOOD_IDS if legal(g)], 2)
    a = r.randint(room // 3, room // 2 + 1)
    return {goods[0]: a, goods[1]: max(1, room // 2 - a // 2)}
