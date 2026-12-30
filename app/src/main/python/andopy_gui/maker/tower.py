"""Tower defence: the rules, without a window (maker.tower_play draws and plays them, maker.tower_edit edits).

    from andopy_gui.maker import tower
    st = tower.settings(project)                 # the project's "tower" part
    b = tower.Battle(st, 0)                      # its first map
    b.build("arrow", b.pads[3])                  # a tower's dict, or None (no gold, or there's one there)
    b.next_wave()
    b.step(1 / 30)                               # until b.over is "won" or "lost"

Creeps walk the path from the portal to the core and take lives when they get there (bats fly straight over).
Towers stand on pads, and are built, upgraded twice and sold for part of what they cost. Two more things can be
built: spikes, on the path, and a gold mine, on a pad, which pays after every wave. Everything in a Battle is
plain data, so state() can be saved and load()ed as it is. What happens is put in b.events as (what, details)
for whoever draws and sounds it: "shot", "hit", "boom", "beam", "kill", "leak", "wave", "cleared", "built",
"upgraded", "sold", "spikes", "won" and "lost".
"""

import bisect
import functools
import math
import random

from andopy_gui.maker import project as proj

settings = proj.tower_settings

BREAK = 20.0              # seconds from a wave's end to the next, unless it's called before
SELL = 0.7                # of what was spent on a tower
AIMS = ("first", "last", "strong", "near")
AIM_NAMES = ["First in line", "Last in line", "Strongest", "Nearest"]
EXTRAS = {
    "spikes": {"range": 1.9, "damage": 14, "rate": 0.7, "cost": 45, "on": "path"},
    "mine": {"pays": 24, "cost": 110, "on": "pad"},
}
NAMES = {"arrow": "Arrow", "cannon": "Cannon", "mage": "Mage", "frost": "Frost", "tesla": "Tesla",
         "mortar": "Mortar", "laser": "Laser", "missile": "Missile", "spikes": "Spikes", "mine": "Gold mine"}
ABOUT = {
    "arrow": "Quick and cheap. Hits walkers and flyers.", "cannon": "Slow and heavy, with a small blast. Walkers only.",
    "mage": "Bolts that ignore armour.", "frost": "Slows what it hits, and all round it.",
    "tesla": "Lightning that leaps between walkers.", "mortar": "Shells from far off, with a wide blast.",
    "laser": "A steady beam, weak against armour.", "missile": "Long range, against flyers only.",
    "spikes": "Laid on the path: stabs whatever walks over.", "mine": "Pays gold after every wave.",
}
SHOTS = {"arrow": ("arrow", 30.0), "cannon": ("cannonball", 22.0), "mage": ("magic_orb", 20.0),
         "frost": ("frost_shard", 24.0), "mortar": ("mortar_shell", 13.0), "missile": ("missile", 20.0)}
CREEP_NAMES = {"slime": "Slimes", "runner": "Runners", "brute": "Brutes", "bat": "Bats", "beetle": "Beetles",
               "swarmer": "Swarmers", "raptor": "Raptors", "boss": "The boss"}
CREEP_SIZE = {"slime": 1.5, "runner": 1.5, "brute": 1.2, "bat": 1.5, "beetle": 1.3, "swarmer": 1.7, "raptor": 1.1,
              "boss": 1.1}      # drawn larger than life, to read from above


def kit():
    from procibattle.kits import towerdefence
    return towerdefence


def buildable():
    """Everything that can be built, in the order it's offered."""
    return list(kit().TOWERS) + list(EXTRAS)


def creeps():
    return list(kit().CREEPS)


def stats(kind, level=1):
    """What a tower (or spikes, or a mine) does at a level, 1 to 3: cost, upgrade (the next level's price, None
    at the last), and range, damage, rate, splash, slow, chain and targets, or pays."""
    return dict(_stats(kind, level))


@functools.lru_cache(None)
def _stats(kind, level):
    if kind not in EXTRAS:
        return kit().stats(kind, level)
    e, k = EXTRAS[kind], level - 1
    out = {"cost": e["cost"], "upgrade": round(e["cost"] * (0.8 + 0.4 * k)) if level < 3 else None}
    if kind == "mine":
        out["pays"] = round(e["pays"] * (1 + 0.6 * k))
    else:
        out.update(range=e["range"], damage=round(e["damage"] * (1 + 0.6 * k), 1),
                   rate=round(e["rate"] * (1 + 0.2 * k), 2), targets="ground")
    return out


def ground_of(spec):
    """A map's hand-set cells as {(column, row): kind} (game.json keeps them as "column,row")."""
    return {tuple(int(v) for v in k.split(",")): kind for k, kind in (spec.get("ground") or {}).items()}


_plans = {}


def plan(spec):
    """A map's layout, kept while its settings stay as they are (see procibattle.kits.towerdefence.plan)."""
    key = map_key(spec)
    if key not in _plans:
        if len(_plans) > 24:
            _plans.clear()
        _plans[key] = kit().plan(spec["theme"], int(spec["seed"]), float(spec["size"]), int(spec["waves"]),
                                 path=spec.get("path"), ground=ground_of(spec))
    return _plans[key]


def map_key(spec):
    """What a map's layout depends on: saves are for a map as it was."""
    return repr((spec["theme"], int(spec["seed"]), float(spec["size"]), int(spec["waves"]), spec.get("path"),
                 sorted((spec.get("ground") or {}).items())))


def waves(spec):
    """A map's waves: set by hand, or its generated ones."""
    return spec.get("wave_list") or plan(spec)["meta"]["waves"]


def allowed(st, spec):
    """What may be built on a map."""
    every = buildable()
    ours = [k for k in every if k in st["towers"]] if st.get("towers") else every
    return [k for k in ours if k in spec["towers"]] if spec.get("towers") else ours


class Track:
    """A way along waypoints: at(d) gives (x, z, heading in radians) d metres from the start, corners rounded."""

    def __init__(self, points):
        self.points = [(float(x), float(z)) for x, z in points]
        self.steps = [0.0]
        for (x0, z0), (x1, z1) in zip(self.points, self.points[1:]):
            self.steps.append(self.steps[-1] + math.hypot(x1 - x0, z1 - z0))
        self.length = self.steps[-1]

    def _on(self, d):
        d = min(max(d, 0.0), self.length)
        k = max(1, bisect.bisect_left(self.steps, d))
        t = (d - self.steps[k - 1]) / max(1e-6, self.steps[k] - self.steps[k - 1])
        (x0, z0), (x1, z1) = self.points[k - 1], self.points[k]
        return x0 + (x1 - x0) * t, z0 + (z1 - z0) * t

    def at(self, d, lane=0.0):
        ax, az = self._on(d - 0.9)
        bx, bz = self._on(d + 0.9)
        yaw = math.atan2(bx - ax, bz - az)
        x, z = (ax + bx) / 2, (az + bz) / 2
        return x + math.cos(yaw) * lane, z - math.sin(yaw) * lane, yaw


class Battle:
    """One play of a map (see the module doc). Things to read: gold, lives, wave (how many have come), waves,
    towers, creeps, shots, over (None, "won" or "lost"), left (seconds to the next wave, None while it waits
    to be called), pads and path_cells (where to build, as (x, z))."""

    KEEP = ("gold", "lives", "wave", "towers", "creeps", "shots", "queue", "left", "over", "time", "kills",
            "earned", "_ids", "open_waves")

    def __init__(self, st, index=0, seed=0):
        self.st, self.spec, self.index = st, st["maps"][index], index
        self.plan = plan(self.spec)
        meta = self.plan["meta"]
        self.key = map_key(self.spec)
        self.track = Track(meta["path"])
        self.air = Track([meta["path"][0], meta["path"][-1]])
        self.pads = [tuple(p) for p in meta["pads"]]
        n, cell = self.plan["n"], meta["cell"]
        self.half, self.cell = n * cell / 2, cell
        self.path_cells = [(-self.half + (c + 0.5) * cell, -self.half + (r + 0.5) * cell)
                           for c, r in self.plan["cells"][1:-1]]
        self.waves = waves(self.spec)
        self.allowed = allowed(st, self.spec)
        self.gold = int(self.spec.get("gold") or meta["gold"])
        self.max_lives = self.lives = max(1, int(self.spec.get("lives") or meta["lives"]))
        self.wave, self.left, self.over, self.time = 0, None, None, 0.0
        self.towers, self.creeps, self.shots, self.queue = [], [], [], []
        self.open_waves = []                       # waves with something of theirs still to come or alive
        self.kills = self.earned = 0
        self.events = []
        self.rng = random.Random(f"tower-{seed}-{index}")
        self._ids = 0
        self.muzzle = None                         # tower -> where its shots start (the player sets this)

    # ---- saved games
    def state(self):
        return {"key": self.key, **{k: getattr(self, k) for k in self.KEEP}}

    def load(self, d):
        """Puts back what state() gave. False if the map isn't the same one any more."""
        if not isinstance(d, dict) or d.get("key") != self.key or any(k not in d for k in self.KEEP):
            return False
        for k in self.KEEP:
            setattr(self, k, d[k])
        return True

    def _id(self):
        self._ids += 1
        return self._ids

    # ---- building
    def tower_at(self, spot, reach=0.5):
        """The tower (or spikes) standing at (x, z), or None."""
        return next((t for t in self.towers if math.hypot(t["pos"][0] - spot[0], t["pos"][1] - spot[1]) < reach), None)

    def spots(self, kind):
        """Where a kind goes: the pads, or the path's cells for spikes."""
        return self.path_cells if EXTRAS.get(kind, {}).get("on") == "path" else self.pads

    def spot_near(self, x, z):
        """(the pad or path cell under (x, z), "pad" or "path"), or (None, "")."""
        for where, spots in (("pad", self.pads), ("path", self.path_cells)):
            for p in spots:
                if abs(p[0] - x) <= self.cell / 2 and abs(p[1] - z) <= self.cell / 2:
                    return p, where
        return None, ""

    def can_build(self, kind, spot):
        """"" if it can be built there now, or why not."""
        if self.over:
            return "The battle is over"
        if kind not in self.allowed:
            return f"{NAMES.get(kind, kind)} can't be built here"
        if spot is None or tuple(spot) not in self.spots(kind):
            return "Spikes go on the path" if kind == "spikes" else "Build on a pad"
        if self.tower_at(spot):
            return "Something stands there already"
        if self.gold < stats(kind)["cost"]:
            return "Not enough gold"
        return ""

    def build(self, kind, spot):
        """A new tower at a spot (one of spots(kind)), paid for: its dict, or None if it can't be."""
        if self.can_build(kind, spot):
            return None
        cost = stats(kind)["cost"]
        self.gold -= cost
        t = {"id": self._id(), "kind": kind, "level": 1, "pos": tuple(spot), "cool": 0.0, "aim": 0.0, "spent": cost,
             "mode": "first", "kills": 0, "target": None, "spin": 0.0}
        self.towers.append(t)
        self.events.append(("built", {"tower": t}))
        return t

    def upgrade(self, t):
        """Raises a tower a level. True if there was the gold and a level to go to."""
        price = stats(t["kind"], t["level"])["upgrade"]
        if price is None or self.gold < price or self.over:
            return False
        self.gold -= price
        t["level"] += 1
        t["spent"] += price
        self.events.append(("upgraded", {"tower": t}))
        return True

    @staticmethod
    def worth(t):
        """What selling a tower gives back."""
        return int(t["spent"] * SELL)

    def sell(self, t):
        if t in self.towers and not self.over:
            self.gold += self.worth(t)
            self.towers = [x for x in self.towers if x is not t]
            self.events.append(("sold", {"tower": t}))

    # ---- waves
    def early_bonus(self):
        """Gold for calling the next wave now."""
        if self.wave == 0:
            return 0
        return int(round(self.left if self.left is not None else BREAK))

    def can_call(self):
        return not self.over and self.wave < len(self.waves) and not self.queue

    def next_wave(self):
        """Sends the next wave in (with a bonus for not waiting). True if there was one to send."""
        if not self.can_call():
            return False
        bonus = self.early_bonus()
        self.gold += bonus
        self.earned += bonus
        w = self.waves[self.wave]
        self.wave += 1
        self.left = None
        rows = []
        for kind, count in w["creeps"].items():           # each kind spread over the whole wave
            rows += [((i + 0.5) / count, kind) for i in range(int(count))]
        gap = float(w.get("interval", 1.0))
        hard = float(w.get("hp_scale", 1.0)) * float(self.spec.get("toughness", 1.0))
        self.queue = [{"t": i * gap, "kind": kind, "hp": hard, "wave": self.wave}
                      for i, (_, kind) in enumerate(sorted(rows))]
        self.open_waves.append(self.wave)
        self.events.append(("wave", {"wave": self.wave, "creeps": dict(w["creeps"]), "bonus": bonus}))
        return True

    def spawn(self, kind, hp_scale=1.0, d=0.0, wave=0):
        """A creep at the portal (or d metres along). Its dict."""
        hp, speed, armour, bounty, flying, lives = kit().CREEP_STATS[kind]
        hp = hp * hp_scale
        c = {"id": self._id(), "kind": kind, "hp": hp, "max": hp, "d": float(d), "speed": speed, "armour": armour,
             "bounty": bounty, "fly": flying, "lives": lives, "wave": wave, "slow": 0.0, "slow_t": 0.0, "hurt": 0.0,
             "lane": 0.0 if kind == "boss" else self.rng.uniform(-0.8, 0.8), "t": self.rng.random() * 3.0,
             "seed": self.rng.randrange(3), "x": 0.0, "z": 0.0, "yaw": 0.0}
        self._place(c)
        self.creeps.append(c)
        return c

    def _place(self, c):
        c["x"], c["z"], c["yaw"] = (self.air if c["fly"] else self.track).at(c["d"], c["lane"])

    # ---- fighting
    def targets(self, t, s):
        """The creeps a tower can reach now, the one it wants most first (the rest in no order)."""
        x, z = t["pos"]
        wants, reach = s["targets"], s["range"]
        near = []
        for c in self.creeps:
            if c["hp"] <= 0 or wants == "ground" and c["fly"] or wants == "air" and not c["fly"]:
                continue
            away = math.hypot(c["x"] - x, c["z"] - z)
            if away <= reach:
                near.append((away, c))
        if len(near) > 1:
            mode = t["mode"]

            def wanted(p):
                c = p[1]
                left = (self.air if c["fly"] else self.track).length - c["d"]
                return (left if mode == "first" else -left if mode == "last" else p[0] if mode == "near"
                        else (-c["hp"], left))
            k = min(range(len(near)), key=lambda i: wanted(near[i]))
            near[0], near[k] = near[k], near[0]
        return [c for _, c in near]

    def hurt(self, c, damage, t=None, pierce=False):
        """Hits a creep: its armour takes some of each hit, never more than three quarters."""
        if c["hp"] <= 0:
            return
        c["hp"] -= damage if pierce else max(damage * 0.25, damage - c["armour"])
        c["hurt"] = 0.15
        if c["hp"] <= 0:
            self.gold += c["bounty"]
            self.earned += c["bounty"]
            self.kills += 1
            if t is not None:
                t["kills"] += 1
            self.events.append(("kill", {"creep": c}))

    def _land(self, shot, at):
        """A shot arriving: whoever it was for, and all round it if it bursts."""
        t = next((x for x in self.towers if x["id"] == shot["tower"]), None)
        pierce = shot["of"] == "mage"
        hit = [c for c in self.creeps if c["id"] == shot["target"] and c["hp"] > 0]
        if shot["splash"]:
            hit = [c for c in self.creeps if c["hp"] > 0
                   and math.hypot(c["x"] - at[0], c["z"] - at[2]) <= shot["splash"]
                   and (shot["targets"] == "both" or c["fly"] == (shot["targets"] == "air"))]
        for c in hit:
            if shot["slow"] and shot["slow"] >= c["slow"]:
                c["slow"], c["slow_t"] = shot["slow"], 2.0
            self.hurt(c, shot["damage"], t, pierce)
        self.events.append(("boom" if shot["splash"] and shot["of"] != "frost" else "hit",
                            {"of": shot["of"], "at": at, "size": shot["splash"] or 0.6}))

    @staticmethod
    def height(c):
        """How high to aim at a creep."""
        return 2.6 if c["fly"] else 1.6 if c["kind"] == "boss" else 0.6

    def _fire(self, t, s, near):
        kind, c = t["kind"], near[0]
        start = tuple(float(v) for v in self.muzzle(t)) if self.muzzle else (t["pos"][0], 3.2, t["pos"][1])
        to = (c["x"], self.height(c), c["z"])
        if kind == "laser":
            self.hurt(c, s["damage"], t)
            self.events.append(("beam", {"of": kind, "points": [start, to]}))
        elif kind == "tesla":
            chain, points = [c], [start, to]
            for _ in range(s["chain"] - 1):
                last = chain[-1]
                rest = [o for o in self.creeps if o["hp"] > 0 and not o["fly"] and all(o is not x for x in chain)
                        and math.hypot(o["x"] - last["x"], o["z"] - last["z"]) < 4.5]
                if not rest:
                    break
                o = min(rest, key=lambda o: math.hypot(o["x"] - last["x"], o["z"] - last["z"]))
                chain.append(o)
                points.append((o["x"], self.height(o), o["z"]))
            for o in chain:
                self.hurt(o, s["damage"], t, pierce=True)
            self.events.append(("beam", {"of": kind, "points": points}))
        else:
            what, speed = SHOTS[kind]
            far = math.dist(start, to)
            wait = max(0.05, far / speed)
            if kind == "mortar":                       # lobbed at where the creep will be
                wait = max(0.7, wait)
                x, z, _ = (self.air if c["fly"] else self.track).at(c["d"] + self.pace(c) * wait, c["lane"])
                to = (x, 0.3, z)
            self.shots.append({"what": what, "of": kind, "tower": t["id"], "target": c["id"], "start": start,
                               "to": to, "pos": start, "t": 0.0, "wait": wait, "damage": s["damage"],
                               "splash": s["splash"], "slow": s["slow"], "targets": s["targets"],
                               "arc": {"mortar": 5.0, "cannon": 0.6}.get(kind, 0.0)})
        self.events.append(("shot", {"tower": t, "at": start}))

    @staticmethod
    def pace(c):
        return c["speed"] * (1.0 - c["slow"]) if c["slow_t"] > 0 else c["speed"]

    def _tower_step(self, t, dt):
        t["cool"] -= dt
        if t["kind"] == "mine" or t["kind"] == "spikes" and t["cool"] > 0:
            return
        if t["cool"] > 0 and t["target"] is None:           # nobody near: look again a few times a second
            t["scan"] = t.get("scan", 0.0) - dt
            if t["scan"] > 0:
                return
        t["scan"] = 0.15
        s = _stats(t["kind"], t["level"])
        near = self.targets(t, s) if self.creeps else []
        t["target"] = near[0]["id"] if near else None
        if not near:
            t["cool"] = max(t["cool"], 0.0)
            return
        if t["kind"] == "spikes":
            for c in near:
                self.hurt(c, s["damage"], t)
            t["cool"], t["spin"] = 1.0 / s["rate"], 0.6           # spin: how much longer they're up
            self.events.append(("spikes", {"tower": t}))
            return
        want = math.atan2(near[0]["x"] - t["pos"][0], near[0]["z"] - t["pos"][1])
        turn = (want - t["aim"] + math.pi) % math.tau - math.pi
        t["aim"] += max(-9.0 * dt, min(9.0 * dt, turn))
        if t["cool"] <= 0 and (abs(turn) < 0.35 or t["kind"] in ("mage", "frost", "tesla")):
            self._fire(t, s, near)
            t["cool"] = 1.0 / s["rate"]

    def step(self, dt):
        """Moves everything on by dt seconds (long ones are cut up)."""
        dt = float(dt)
        while dt > 1e-9 and not self.over:
            self._step(min(dt, 1 / 30))
            dt -= 1 / 30

    def _step(self, dt):
        self.time += dt
        if self.left is not None:
            self.left -= dt
            if self.left <= 0:
                self.left = 0.0
                self.next_wave()
        for q in self.queue:
            q["t"] -= dt
        while self.queue and self.queue[0]["t"] <= 0:
            q = self.queue.pop(0)
            self.spawn(q["kind"], q["hp"], wave=q["wave"])
        for c in self.creeps:
            c["t"] += dt * self.pace(c) / c["speed"]
            c["hurt"] = max(0.0, c["hurt"] - dt)
            c["d"] += self.pace(c) * dt
            c["slow_t"] = max(0.0, c["slow_t"] - dt)
            if c["slow_t"] <= 0:
                c["slow"] = 0.0
            self._place(c)
            if c["d"] >= (self.air if c["fly"] else self.track).length:
                self.lives = max(0, self.lives - c["lives"])
                c["hp"], c["gone"] = 0.0, True
                self.events.append(("leak", {"creep": c}))
        for t in self.towers:
            t["spin"] = max(0.0, t["spin"] - dt)
            self._tower_step(t, dt)
        for s in self.shots:
            s["t"] += dt
            c = next((c for c in self.creeps if c["id"] == s["target"] and c["hp"] > 0), None)
            if c is not None and s["of"] != "mortar":             # it follows whoever it was fired at
                s["to"] = (c["x"], self.height(c), c["z"])
            k = min(1.0, s["t"] / s["wait"])
            lift = s["arc"] * 4 * k * (1 - k)
            s["pos"] = tuple(a + (b - a) * k + (lift if i == 1 else 0.0)
                             for i, (a, b) in enumerate(zip(s["start"], s["to"])))
            if k >= 1.0:
                self._land(s, s["to"])
        self.shots = [s for s in self.shots if s["t"] < s["wait"]]
        self.creeps = [c for c in self.creeps if c["hp"] > 0]
        if self.lives <= 0:
            self.ask(self._fallen, self._spared)
            return
        for w in list(self.open_waves):
            if any(q["wave"] == w for q in self.queue) or any(c["wave"] == w for c in self.creeps):
                continue
            self.open_waves.remove(w)
            pay = 20 + 4 * w + sum(stats("mine", t["level"])["pays"] for t in self.towers if t["kind"] == "mine")
            self.gold += pay
            self.earned += pay
            self.events.append(("cleared", {"wave": w, "pay": pay}))
        if self.wave >= len(self.waves) and not self.queue and not self.creeps:
            self.over = "won"
            self.events.append(("won", {"stars": self.stars()}))
        elif not self.queue and not self.creeps and self.wave and self.left is None:
            self.left = BREAK

    ask = staticmethod(lambda die, live: die())          # the last of it: andopy_gui.prizes.death may be put here

    def _fallen(self):
        self.over = "lost"
        self.events.append(("lost", {}))

    def _spared(self):
        self.lives = max(1, self.max_lives // 2)

    def stars(self):
        """1 to 3, by the lives left (0: it's lost)."""
        if self.lives <= 0:
            return 0
        return 3 if self.lives >= self.max_lives * 0.9 else 2 if self.lives >= self.max_lives * 0.5 else 1
