"""Turn-based battles for 2D role-playing games: a party of heroes against a group of foes, with
skills, magic, items, guarding, running away, weaknesses, poison, shields and wards (a bubble that
soaks blows until it breaks), then experience,
gold, loot and levels. Engine-agnostic and deterministic for a seed: a game shows the events it
returns however it likes. Standard library only (with procibattle.rpg for stats and loot).

    from procibattle import battle, jrpg, rpg
    party = battle.party(["knight", "mage", "cleric"], level=2)        # hero dicts, kept between fights
    foes = [rpg.enemy("wolf", 2), rpg.enemy("slime", 2)]               # or Map.encounter(...)
    b = battle.Battle(party, foes, seed=1, items={"health_potion": 3})
    while not b.over:
        who = b.next_actor()                    # whose turn: a Fighter
        if who.side == "foe":
            events = b.act(*b.ai(who))
        else:                                   # a menu: b.options(who), b.targets(who, action)
            events = b.act(who, "attack", b.targets(who, "attack")[0])
        for e in events: print(battle.describe(e))
    b.result                                    # "won", "lost" or "fled"
    spoils = b.finish()                         # xp, gold, loot; heroes level up, keep hp and mp

Actions: "attack", "guard", "run", a skill name (SKILLS), or "item:<variant>" (health_potion,
mana_potion, elixir, bread...). Events are dicts with "type" (damage, heal, mana, miss, ko, status,
guard, item, flee, fail, poison, turn) and "actor", "target" (fighter ids: p0.. and f0..), "amount",
"crit", "weak", "resist", "element", "skill", and "warded" (what a ward soaked of a blow; a ward's
status event off has "broke" when it shattered).
"""

import random

from . import rpg

# skill: (mp, target, power, element, effect, doc)   target: foe, foes, ally, allies, self
SKILLS = {
    "attack": (0, "foe", 1.0, None, None, "a weapon blow"),
    "cleave": (5, "foes", 0.7, None, None, "a sweeping blow at every foe"),
    "bash": (3, "foe", 1.3, "blunt", None, "a heavy shield bash"),
    "aimed_shot": (4, "foe", 1.6, "pierce", None, "a careful, deadly shot"),
    "backstab": (3, "foe", 1.2, None, "crit", "a strike that often finds a weak spot"),
    "venom": (4, "foe", 0.6, "poison", "poison", "a poisoned cut that keeps hurting"),
    "rage": (0, "self", 0.0, None, "rage", "attack up, defence down for three turns"),
    "firebolt": (4, "foe", 1.5, "fire", None, "a bolt of fire"),
    "frost_nova": (8, "foes", 1.0, "cold", None, "freezing cold on every foe"),
    "lightning": (7, "foe", 2.0, "shock", None, "a lightning strike"),
    "heal": (5, "ally", 1.4, None, "heal", "mends one ally's wounds"),
    "mend_all": (10, "allies", 0.8, None, "heal", "mends the whole party"),
    "cure": (3, "ally", 0.0, None, "cure", "draws out poison"),
    "shield": (4, "ally", 0.0, None, "shield", "defence up for three turns"),
    "ward": (6, "ally", 1.2, None, "ward", "a bubble of blue force that soaks blows until it breaks"),
    "smite": (5, "foe", 1.5, "holy", None, "holy light, deadly to the undead"),
    "revive": (12, "fallen", 0.3, None, "revive", "brings a fallen ally back"),
}
# class -> [(level learned, skill)]
LEARNS = {
    "knight": [(1, "bash"), (3, "shield"), (6, "cleave")],
    "guard": [(1, "bash"), (2, "shield"), (5, "cleave")],
    "archer": [(1, "aimed_shot"), (4, "venom"), (7, "frost_nova")],
    "mage": [(1, "firebolt"), (2, "ward"), (3, "frost_nova"), (5, "lightning"), (8, "shield")],
    "rogue": [(1, "backstab"), (2, "venom"), (6, "cleave")],
    "cleric": [(1, "heal"), (2, "cure"), (4, "smite"), (5, "ward"), (6, "mend_all"), (9, "revive")],
    "barbarian": [(1, "rage"), (4, "cleave")],
}
# foe asset -> its special move (as a skill, or its own)
FOE_SKILLS = {"creatures/slime": "acid", "creatures/undead": "drain", "creatures/golem": "quake",
              "creatures/bug": "venom", "creatures/flyer": "swoop", "creatures/humanoid": "smash",
              "creatures/beast": "maul"}
FOE_MOVES = {"acid": (0, "foe", 0.8, "poison", "poison", "corrosive acid"),
             "drain": (0, "foe", 1.0, None, "drain", "drains life"),
             "quake": (0, "foes", 0.7, "blunt", None, "shakes the ground under the party"),
             "swoop": (0, "foe", 1.3, None, None, "a diving attack"),
             "smash": (0, "foe", 1.5, "blunt", None, "a two-handed smash"),
             "maul": (0, "foe", 1.4, None, None, "a savage mauling")}
ITEM_EFFECTS = {"heal": "hp", "mana": "mp"}
ELEMENT_OF = {"poison": "poison", "cold": "cold", "fire": "fire", "holy": "holy"}


def skills_for(cls, level):
    return [s for lv, s in LEARNS.get(cls, []) if lv <= level]


def party(classes=("knight", "mage", "cleric"), level=1, seed=0):
    """Hero dicts ready for battles (rpg.hero plus "name", "hp", "mp", "xp", "skills")."""
    out = []
    for i, c in enumerate(classes):
        h = rpg.hero(c, level)
        h["name"] = rpg.person(seed * 11 + i, surname=False)
        h["hp"], h["mp"], h["xp"] = h["health"], h["mana"], 0
        h["skills"] = skills_for(c, level)
        out.append(h)
    return out


def _avg(r):
    return (r[0] + r[1]) / 2.0 if isinstance(r, (list, tuple)) else float(r or 0)


class Fighter:
    """One side's member in a battle. For heroes `source` is the hero dict (hp and mp are written back
    at the end); for foes the rpg.enemy dict."""

    def __init__(self, id, side, name, hp, mp, atk, defence, mag, spd, level, skills, source,
                 weak=(), resist=(), element=None):
        self.id, self.side, self.name = id, side, name
        self.hp, self.max_hp, self.mp, self.max_mp = int(hp), int(hp), int(mp), int(mp)
        self.atk, self.defence, self.mag, self.spd, self.level = atk, defence, mag, spd, level
        self.skills, self.source = list(skills), source
        self.weak, self.resist, self.element = set(weak), set(resist), element
        self.status = {}        # name -> turns left: poison, shield, rage, guard, ward
        self.ward = 0           # what a ward has left to soak
        self.crit_bonus = 0.0

    def __repr__(self):
        return f"Fighter({self.id} {self.name} {self.hp}/{self.max_hp})"

    @property
    def alive(self):
        return self.hp > 0

    @classmethod
    def hero(cls, h, i):
        weapon = [k for k in h.get("kit", []) if k["category"] in ("melee", "ranged", "magic")]
        dmg = _avg(weapon[0]["stats"].get("damage", 0)) if weapon else 2.0
        element = weapon[0]["stats"].get("damage_type") if weapon else None
        armour = sum(k["stats"].get("armour", 0) for k in h.get("kit", []))
        power = sum(k["stats"].get("spell_power", 0) for k in h.get("kit", []))
        f = cls(f"p{i}", "party", h.get("name", h["class"].title()), h["health"], h["mana"],
                h["strength"] * 0.6 + dmg, armour + h["level"], h["intellect"] + power * 0.5,
                h["dexterity"], h["level"], h.get("skills", skills_for(h["class"], h["level"])), h, element=element)
        f.hp, f.mp = int(h.get("hp", h["health"])), int(h.get("mp", h["mana"]))
        return f

    @classmethod
    def foe(cls, e, i):
        special = FOE_SKILLS.get(e["asset"])
        # rpg.enemy's numbers are for real-time fights; turn by turn, strong foes would hit too hard and
        # bosses last too long, so health and damage are eased off above level 6, and more for elites
        k = 1.0 / (1.0 + 0.06 * max(0, e["level"] - 6))
        hp = max(1, round(e["health"] * k * (0.5 if e.get("elite") else 1.0)))
        f = cls(f"f{i}", "foe", e["name"], hp, 0, _avg(e["damage"]) * 1.1 * k + e["level"],
                e["armour"] + e["level"] * 0.5, e["level"] * 2 + 4, 6 + e["level"] + e["attack_rate"] * 3,
                e["level"], [special] if special else [], e, e.get("weak", ()), e.get("resist", ()),
                e.get("damage_type"))
        return f


class Battle:
    """A fight (see the module docstring). party: hero dicts; foes: rpg.enemy dicts; items: the
    party's shared {variant: count} (used up as they're used); can_run: False for bosses."""

    def __init__(self, party, foes, seed=0, items=None, can_run=True):
        self.rng = random.Random(f"battle-{seed}")
        self.party = [Fighter.hero(h, i) for i, h in enumerate(party)]
        self.foes = [Fighter.foe(e, i) for i, e in enumerate(foes)]
        self.items = items if items is not None else {}
        self.can_run = can_run
        self.result = None
        self.round = 0
        self.queue = []
        self.current = None
        self.log = []
        self._names()

    def _names(self):
        seen = {}
        for f in self.foes:
            seen[f.name] = seen.get(f.name, 0) + 1
        count = {}
        for f in self.foes:
            if seen[f.name] > 1:
                count[f.name] = count.get(f.name, 0) + 1
                f.name = f"{f.name} {'ABCDEFGH'[count[f.name] - 1]}"

    # ---- state
    @property
    def fighters(self):
        return self.party + self.foes

    def get(self, fid):
        return next(f for f in self.fighters if f.id == fid)

    @property
    def over(self):
        return self.result is not None

    def _check(self):
        if self.result is None:
            if not any(f.alive for f in self.foes):
                self.result = "won"
            elif not any(f.alive for f in self.party):
                self.result = "lost"
        return self.result

    def next_actor(self):
        """The fighter whose turn it is (a new round sorts everyone by speed, with a little luck).
        Poison and running-out effects happen here; their events are in self.pending."""
        self.pending = []
        while True:
            while self.queue and not self.queue[0].alive:
                self.queue.pop(0)
            if not self.queue:
                self.round += 1
                self.queue = sorted((f for f in self.fighters if f.alive),
                                    key=lambda f: -(f.spd * self.rng.uniform(0.85, 1.15)))
                continue
            f = self.queue.pop(0)
            self.current = f
            self.pending += self._tick(f)
            if self._check() or not f.alive:
                if self.over:
                    return f
                continue
            return f

    def _tick(self, f):
        ev = []
        f.status.pop("guard", None)
        if "poison" in f.status:
            dmg = max(1, int(f.max_hp * 0.07))
            f.hp = max(0, f.hp - dmg)
            ev.append({"type": "poison", "target": f.id, "amount": dmg})
            if not f.alive:
                ev.append({"type": "ko", "target": f.id})
        for s in list(f.status):
            if s == "guard":
                continue
            f.status[s] -= 1
            if f.status[s] <= 0:
                del f.status[s]
                if s == "ward":
                    f.ward = 0
                ev.append({"type": "status", "target": f.id, "status": s, "on": False})
        self.log += ev
        return ev

    # ---- choices
    def options(self, f):
        """What a hero can do now: [(action, label, usable)]."""
        out = [("attack", "Attack", True)]
        for s in f.skills:
            mp = SKILLS[s][0] if s in SKILLS else 0
            out.append((s, f"{s.replace('_', ' ').title()} ({mp} MP)", f.mp >= mp))
        for v, n in sorted(self.items.items()):
            if n > 0 and v in rpg.CONSUMABLES:
                out.append((f"item:{v}", f"{v.replace('_', ' ').title()} x{n}", True))
        out.append(("guard", "Guard", True))
        if self.can_run:
            out.append(("run", "Run", True))
        return out

    def _move(self, action):
        if action in SKILLS:
            return SKILLS[action]
        if action in FOE_MOVES:
            return FOE_MOVES[action]
        return None

    def targets(self, f, action):
        """Who an action can be aimed at: a list of fighters ([] for actions that need no aim)."""
        mine = self.party if f.side == "party" else self.foes
        theirs = self.foes if f.side == "party" else self.party
        if action.startswith("item:"):
            v = action[5:]
            eff = rpg.CONSUMABLES.get(v, ("heal",))[0]
            return [x for x in mine if x.alive] if eff != "revive" else [x for x in mine if not x.alive]
        mv = self._move(action)
        if not mv:
            return []
        kind = mv[1]
        if kind == "foe":
            return [x for x in theirs if x.alive]
        if kind == "ally":
            return [x for x in mine if x.alive]
        if kind == "fallen":
            return [x for x in mine if not x.alive]
        return []

    # ---- actions
    def act(self, f, action, target=None):
        """Carry out an action; returns its events (pending ones from next_actor() first)."""
        ev = list(getattr(self, "pending", []))
        self.pending = []
        if self.over:
            return ev
        ev.append({"type": "turn", "actor": f.id, "action": action})
        if action == "guard":
            f.status["guard"] = 1
            ev.append({"type": "guard", "actor": f.id})
        elif action == "run":
            ev += self._run(f)
        elif action.startswith("item:"):
            ev += self._item(f, action[5:], target)
        else:
            ev += self._skill(f, action, target)
        self._check()
        self.log += ev[1:] if ev and ev[0].get("type") == "turn" else ev
        return ev

    def _run(self, f):
        if not self.can_run:
            return [{"type": "fail", "actor": f.id, "why": "no escape"}]
        mine = sum(x.spd for x in self.party if x.alive) / max(1, sum(1 for x in self.party if x.alive))
        theirs = sum(x.spd for x in self.foes if x.alive) / max(1, sum(1 for x in self.foes if x.alive))
        if self.rng.random() < min(0.9, 0.5 + (mine - theirs) * 0.04):
            self.result = "fled"
            return [{"type": "flee", "actor": f.id}]
        return [{"type": "fail", "actor": f.id, "why": "couldn't get away"}]

    def _item(self, f, v, target):
        if self.items.get(v, 0) <= 0 or v not in rpg.CONSUMABLES:
            return [{"type": "fail", "actor": f.id, "why": f"no {v}"}]
        target = target or f
        self.items[v] -= 1
        effect, amount = rpg.CONSUMABLES[v][0], rpg.CONSUMABLES[v][1]
        ev = [{"type": "item", "actor": f.id, "target": target.id, "item": v}]
        if effect == "heal":
            ev.append(self._heal(target, amount))
        elif effect == "mana":
            gain = min(amount, target.max_mp - target.mp)
            target.mp += gain
            ev.append({"type": "mana", "target": target.id, "amount": gain})
        elif effect == "all_stats":
            ev.append(self._heal(target, target.max_hp))
            target.mp = target.max_mp
        elif effect == "coat_poison":
            f.status["venom_blade"] = amount
            ev.append({"type": "status", "target": f.id, "status": "venom_blade", "on": True})
        return ev

    def _heal(self, t, amount):
        amount = int(min(amount, t.max_hp - t.hp))
        t.hp += amount
        return {"type": "heal", "target": t.id, "amount": amount}

    def _skill(self, f, action, target):
        mv = self._move(action)
        if mv is None:
            return [{"type": "fail", "actor": f.id, "why": f"unknown action {action}"}]
        mp, kind, power, element, effect, _ = mv
        if f.mp < mp:
            return [{"type": "fail", "actor": f.id, "why": "not enough MP"}]
        f.mp -= mp
        ev = []
        if kind == "self":
            ts = [f]
        elif kind in ("foes", "allies"):
            ts = self.targets(f, "attack") if kind == "foes" else [x for x in (self.party if f.side == "party"
                                                                                 else self.foes) if x.alive]
        else:
            pool = self.targets(f, action)
            if not pool:
                return [{"type": "fail", "actor": f.id, "why": "no target"}]
            ts = [target if target in pool else pool[0]]
        for t in ts:
            if effect == "heal":
                ev.append(dict(self._heal(t, power * (f.mag * 1.6 + 8) * self.rng.uniform(0.9, 1.1)),
                               actor=f.id, skill=action))
            elif effect == "cure":
                if t.status.pop("poison", None):
                    ev.append({"type": "status", "target": t.id, "status": "poison", "on": False, "skill": action})
            elif effect == "shield":
                t.status["shield"] = 3
                ev.append({"type": "status", "target": t.id, "status": "shield", "on": True, "skill": action})
            elif effect == "ward":
                t.ward = int(power * (f.mag * 1.5 + 10))
                t.status["ward"] = 4
                ev.append({"type": "status", "target": t.id, "status": "ward", "on": True, "skill": action,
                           "amount": t.ward})
            elif effect == "rage":
                t.status["rage"] = 3
                ev.append({"type": "status", "target": t.id, "status": "rage", "on": True, "skill": action})
            elif effect == "revive":
                t.hp = max(1, int(t.max_hp * power))
                t.status.clear()
                ev.append({"type": "heal", "target": t.id, "amount": t.hp, "revived": True, "skill": action})
            else:
                ev += self._hit(f, t, action, power, element, effect)
        return ev

    def _hit(self, f, t, action, power, element, effect):
        magic = element in ("fire", "cold", "shock", "holy") and action in SKILLS
        if not magic and self.rng.random() < 0.05 + max(0, (t.spd - f.spd)) * 0.004:
            return [{"type": "miss", "actor": f.id, "target": t.id, "skill": action}]
        stat = f.mag if magic else f.atk
        if "rage" in f.status:
            stat *= 1.5
        defence = t.defence * (1.6 if "shield" in t.status else 1.0) * (0.5 if "rage" in t.status else 1.0)
        dmg = stat * power * self.rng.uniform(0.85, 1.15) - defence * (0.3 if magic else 0.5)
        elem = element or (f.element if action == "attack" else None)
        e = {"type": "damage", "actor": f.id, "target": t.id, "skill": action, "element": elem}
        if elem in t.weak:
            dmg *= 1.5
            e["weak"] = True
        elif elem in t.resist:
            dmg *= 0.5
            e["resist"] = True
        crit = 0.05 + f.spd * 0.002 + (0.3 if effect == "crit" else 0.0)
        if not magic and self.rng.random() < crit:
            dmg *= 1.6
            e["crit"] = True
        if "guard" in t.status:
            dmg *= 0.5
        dmg = max(1, int(round(dmg)))
        out = [e]
        if "ward" in t.status and t.ward > 0:   # the ward soaks what it can, and breaks when spent
            soak = min(t.ward, dmg)
            t.ward -= soak
            dmg -= soak
            e["warded"] = soak
            if t.ward <= 0:
                del t.status["ward"]
                out.append({"type": "status", "target": t.id, "status": "ward", "on": False, "broke": True})
        t.hp = max(0, t.hp - dmg)
        e["amount"] = dmg
        if effect == "drain":
            out.append(dict(self._heal(f, dmg // 2), actor=f.id))
        if (effect == "poison" or "venom_blade" in f.status and action == "attack") and t.alive \
                and "poison" not in t.status and "poison" not in t.resist:
            t.status["poison"] = 3
            out.append({"type": "status", "target": t.id, "status": "poison", "on": True})
        if not t.alive:
            t.status.clear()
            out.append({"type": "ko", "target": t.id})
        return out

    # ---- foes
    def ai(self, f):
        """A foe's choice: (fighter, action, target). Foes hit hard targets less and finish off the weak."""
        heroes = [x for x in self.party if x.alive]
        if not heroes:
            return f, "guard", None
        action = "attack"
        if f.skills and self.rng.random() < 0.3:
            action = f.skills[0]
        weights = [1.0 + (1.0 - x.hp / max(1, x.max_hp)) * 2 for x in heroes]
        target = self.rng.choices(heroes, weights)[0]
        return f, action, target

    # ---- the end
    def finish(self, seed=0):
        """After a win: share out xp, gold and loot, and level heroes up. Always writes hp and mp back
        to the hero dicts. Returns {"result", "xp", "gold", "items", "level_ups": [(name, level, new skills)]}."""
        out = {"result": self.result, "xp": 0, "gold": 0, "items": [], "level_ups": []}
        for f in self.party:
            h = f.source
            h["hp"], h["mp"] = max(0, f.hp), f.mp
        if self.result != "won":
            return out
        for i, f in enumerate(self.foes):
            e = f.source
            out["xp"] += int(e.get("xp", 10))
            drop = rpg.loot(e.get("loot", "beast"), e.get("level", 1), seed=seed * 101 + i + self.round)
            out["gold"] += drop["gold"] + e.get("level", 1) * 2
            out["items"] += drop["items"]
        alive = [f for f in self.party if f.alive]
        share = out["xp"] // max(1, len(alive))
        for f in alive:
            h = f.source
            h["xp"] = h.get("xp", 0) + share
            while h["xp"] >= rpg.xp_to_next(h["level"]):
                h["xp"] -= rpg.xp_to_next(h["level"])
                before = set(h.get("skills", []))
                up = rpg.hero(h["class"], h["level"] + 1)
                gain_hp, gain_mp = up["health"] - h["health"], up["mana"] - h["mana"]
                for k in ("level", "health", "mana", "strength", "dexterity", "intellect"):
                    h[k] = up[k]
                h["hp"], h["mp"] = h["hp"] + gain_hp, h["mp"] + gain_mp
                h["skills"] = skills_for(h["class"], h["level"])
                out["level_ups"].append((h.get("name"), h["level"], sorted(set(h["skills"]) - before)))
        return out


def rest(party):
    """An inn's night: everyone back to full, even the fallen."""
    for h in party:
        h["hp"], h["mp"] = h["health"], h["mana"]


def describe(e, battle=None):
    """One line of text for an event."""
    def n(fid):
        return battle.get(fid).name if battle and fid else fid
    t = e["type"]
    if t == "turn":
        return f"{n(e['actor'])}: {e['action'].replace('item:', '').replace('_', ' ')}"
    if t == "damage":
        extra = " Critical!" if e.get("crit") else (" It's weak to that!" if e.get("weak") else
                                                     (" It resists." if e.get("resist") else ""))
        if e.get("warded"):
            extra = f" The ward takes {e['warded']}." + extra
        return f"{n(e['target'])} takes {e['amount']} damage.{extra}"
    if t == "heal":
        return f"{n(e['target'])} {'is revived with' if e.get('revived') else 'recovers'} {e['amount']} HP."
    if t == "mana":
        return f"{n(e['target'])} recovers {e['amount']} MP."
    if t == "miss":
        return f"{n(e['actor'])} misses {n(e['target'])}."
    if t == "ko":
        return f"{n(e['target'])} falls!"
    if t == "poison":
        return f"{n(e['target'])} suffers {e['amount']} from poison."
    if t == "status" and e["status"] == "ward":
        return (f"A ward of blue force wraps {n(e['target'])}." if e["on"] else
                f"{n(e['target'])}'s ward {'shatters' if e.get('broke') else 'fades'}.")
    if t == "status":
        return f"{n(e['target'])} {'is' if e['on'] else 'is no longer'} {e['status'].replace('_', ' ')}."
    if t == "guard":
        return f"{n(e['actor'])} guards."
    if t == "item":
        return f"{n(e['actor'])} uses {e['item'].replace('_', ' ')}."
    if t == "flee":
        return "The party gets away!"
    if t == "fail":
        return f"{n(e['actor'])} can't: {e['why']}."
    return str(e)


def auto(b, limit=200):
    """Play a battle out with simple choices for both sides (for tests and simulations): heroes heal
    the badly hurt, use their strongest affordable attack, else attack. Returns the result."""
    for _ in range(limit):
        if b.over:
            break
        f = b.next_actor()
        if b.over:
            break
        if f.side == "foe":
            b.act(*b.ai(f))
            continue
        hurt = [x for x in b.party if x.alive and x.hp < x.max_hp * 0.4]
        if hurt and "heal" in f.skills and f.mp >= SKILLS["heal"][0]:
            b.act(f, "heal", hurt[0])
            continue
        if hurt and b.items.get("health_potion", 0) > 0 and hurt[0] is f:
            b.act(f, "item:health_potion", f)
            continue
        attacks = [s for s in f.skills if SKILLS[s][1] in ("foe", "foes") and f.mp >= SKILLS[s][0]]
        if attacks and b.rng.random() < 0.5:
            s = max(attacks, key=lambda s: SKILLS[s][2])
            b.act(f, s, b.targets(f, s)[0] if SKILLS[s][1] == "foe" else None)
        else:
            b.act(f, "attack", min(b.targets(f, "attack"), key=lambda x: x.hp))
    return b.result
