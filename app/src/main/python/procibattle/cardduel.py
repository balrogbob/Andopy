"""A duel of cards you make up: creatures, spells and relics with a cost, words (guard, swift, ward, drain, venom)
and effects, two decks, and a computer to play against. No window, no numpy.

    from procibattle import cardduel as D
    lib = {c["id"]: D.card(**c) for c in my_cards}      # card(...) fills in what's left out
    g = D.Duel(lib, ["wisp"] * 10 + ["ogre"] * 5, foe_deck, seed=3)
    g.actions()                                # what the player to move may do
    g.do(("play", 0, None))                    # a card of the hand, by its place in it (and whom it's aimed at)
    g.do(("attack", 12, "face"))               # a unit by its number, at another or at the other player ("face")
    g.do(("end",))
    g.do(D.think(g, "steady"))                 # the computer's next action
    g.events                                   # what happened, for whoever shows it

The turn's player gets one more energy than last time (up to energy_max), draws a card, and may play what they can
pay for and attack with every creature that was there already. A creature and what it attacks hurt each other. Who
runs out of health loses; an empty deck hurts, more each turn.

An effect is {"when", "do", "n", "to"} and sometimes "card":
  when   "play" (as it's played), "death", "turn" (as its owner's turn starts), "attack" (as it attacks)
  do     damage, heal, draw (n cards), buff (n attack and "m" health), energy (this turn), summon ("card", n of
         them), destroy, bounce (back to its owner's hand), ward, freeze (it misses its next attack), or "script"
         (event ("script", card id, name, player, target): a game's own doing)
  to     "chosen" (any unit or player), "chosen_foe", "chosen_friend" (units), "self", "me", "foe", "all_foes",
         "all_friends" (units), "everyone" (every unit), "random_foe" (a unit or the player), "random_friend"
"""

import random

KINDS = ("creature", "spell", "relic")
WORDS = {"guard": "Guard: must be attacked first.", "swift": "Swift: attacks at once.",
         "ward": "Ward: the first hurt does nothing.", "drain": "Drain: what it hurts heals you.",
         "venom": "Venom: any creature it hurts dies."}
WHEN = {"play": "", "death": "When it dies: ", "turn": "Each turn: ", "attack": "When it attacks: "}
DO = ("damage", "heal", "draw", "buff", "energy", "summon", "destroy", "bounce", "ward", "freeze", "script")
TO = {"chosen": "a target", "chosen_foe": "an enemy creature", "chosen_friend": "a friendly creature", "self": "itself",
      "me": "you", "foe": "the enemy player", "all_foes": "every enemy creature",
      "all_friends": "your creatures", "everyone": "every creature", "random_foe": "a random enemy",
      "random_friend": "a random friend"}
AIMED = ("chosen", "chosen_foe", "chosen_friend")
RARITIES = ("common", "uncommon", "rare", "epic", "legend")
SKILLS = {"easy": 0.45, "steady": 0.12, "sharp": 0.0}      # how often it does something it needn't

DEFAULT_CARD = {"id": "", "name": "", "kind": "creature", "cost": 1, "attack": 1, "health": 1, "words": [],
                "effects": [], "text": "", "rarity": "common", "art": None, "seed": 0}
DEFAULTS = {"health": 20, "foe_health": 20, "energy_start": 1, "energy_max": 10, "hand": 3, "hand_max": 8, "row": 5,
            "first": True}                      # hand: cards to start with; row: units a side; first: you begin


def card(**kw):
    """A card with everything filled in."""
    out = dict(DEFAULT_CARD, **kw)
    out["words"], out["effects"] = list(out["words"]), [dict(e) for e in out["effects"]]
    if out["kind"] != "creature":
        out["attack"] = out["health"] = 0
    return out


def effect_text(e, names=None):
    """What an effect says on the card."""
    do, n, to = e.get("do"), int(e.get("n", 1) or 0), TO.get(e.get("to", "self"), "a target")
    if do == "damage":
        s = f"{n} damage to {to}"
    elif do == "heal":
        s = f"{n} health to {to}"
    elif do == "draw":
        s = "draw a card" if n == 1 else f"draw {n} cards"
    elif do == "buff":
        s = f"{to} {'get' if e.get('to') == 'all_friends' else 'gets'} {n:+d}/{int(e.get('m', 0) or 0):+d}"
    elif do == "energy":
        s = f"{n} more energy this turn"
    elif do == "summon":
        who = (names or {}).get(e.get("card"), str(e.get("card", "")).replace("_", " "))
        s = f"summon {who}" if n <= 1 else f"summon {n} of {who}"
    elif do == "script":
        s = str(e.get("name", "something strange"))
    else:
        s = {"destroy": f"destroy {to}", "bounce": f"send {to} back to hand", "ward": f"ward {to}",
             "freeze": f"freeze {to}"}.get(do, str(do))
    s = WHEN.get(e.get("when", "play"), "") + s
    return s[0].upper() + s[1:] + "."


def card_text(c, names=None):
    """A card's text: its own, or one written from its words and effects."""
    if c.get("text"):
        return c["text"]
    words = ". ".join(w.capitalize() for w in c["words"])
    return " ".join(([words + "."] if words else []) + [effect_text(e, names) for e in c["effects"]])


def check_card(c, lib=()):
    """What's wrong with a card, or "". lib: the ids it may summon."""
    who = c.get("name") or c.get("id") or "a card"
    if not c.get("id"):
        return f"{who} needs an id"
    if c.get("kind") not in KINDS:
        return f"{who}: kind should be one of {KINDS}"
    if not 0 <= int(c.get("cost", 0)) <= 20:
        return f"{who}: a cost is 0 to 20"
    if c["kind"] == "creature" and (int(c.get("health", 0)) < 1 or int(c.get("attack", 0)) < 0):
        return f"{who}: a creature needs health of 1 or more, and attack of 0 or more"
    if c.get("rarity") not in RARITIES:
        return f"{who}: rarity should be one of {RARITIES}"
    for w in c.get("words", ()):
        if w not in WORDS:
            return f"{who}: words are some of {sorted(WORDS)}, not {w!r}"
    if c["kind"] == "spell" and not c.get("effects"):
        return f"{who} is a spell that does nothing: give it an effect"
    for e in c.get("effects", ()):
        if e.get("do") not in DO or e.get("when", "play") not in WHEN:
            return f"{who}: an effect does one of {DO}, when {sorted(WHEN)}"
        if e.get("do") not in ("draw", "energy", "summon", "script") and e.get("to") not in TO:
            return f"{who}: an effect is to one of {sorted(TO)}"
        if e.get("to") in AIMED and e.get("when", "play") != "play":
            return f"{who}: only what happens as a card is played can be aimed"
        if e.get("do") == "summon" and e.get("card") not in lib:
            return f"{who} summons {e.get('card')!r}, which isn't a creature of the game"
        if c["kind"] == "spell" and e.get("when", "play") != "play":
            return f"{who}: a spell only does things as it's played"
    if len({e["to"] for e in c.get("effects", ()) if e.get("to") in AIMED}) > 1:
        return f"{who}: a card is aimed at one thing, so its aimed effects should all be to the same"
    return ""


class Unit:
    """A card on the table."""

    __slots__ = ("uid", "id", "kind", "attack", "health", "most", "words", "ready", "frozen", "hits")

    def __init__(self, uid, c):
        self.uid, self.id, self.kind = uid, c["id"], c["kind"]
        self.attack, self.health, self.most = int(c["attack"]), int(c["health"]), int(c["health"])
        self.words, self.ready, self.frozen, self.hits = set(c["words"]), "swift" in c["words"], False, 0

    def copy(self):
        u = Unit.__new__(Unit)
        for k in Unit.__slots__:
            setattr(u, k, getattr(self, k))
        u.words = set(self.words)
        return u


class Side:
    """A player's half of the table."""

    def __init__(self, health, deck):
        self.health, self.most, self.energy, self.pool = health, health, 0, 0
        self.deck, self.hand, self.row, self.tired = list(deck), [], [], 0

    def copy(self):
        s = Side.__new__(Side)
        s.__dict__.update(self.__dict__)
        s.deck, s.hand, s.row = list(self.deck), list(self.hand), [u.copy() for u in self.row]
        return s


class Duel:
    """See the module doc. sides[0] is player 1's, sides[1] player 2's; turn is 1 or 2. events: ("draw", player,
    card id), ("burn", player, card id), ("tired", player, n), ("play", player, card id, uid or None, target),
    ("attack", uid, target), ("hurt", target, n), ("heal", target, n), ("ward", uid), ("buff", uid), ("freeze", uid),
    ("die", uid, card id, player), ("summon", uid, card id, player), ("bounce", uid, card id, player), ("turn",
    player), ("script", card id, name, player, target). A target is a unit's number, or 0 or -1 for the players."""

    FACE = {1: 0, 2: -1}                        # the players as targets

    def __init__(self, lib, deck, foe_deck, rules=None, seed=0, _start=True):
        self.lib, self.rules = lib, dict(DEFAULTS, **(rules or {}))
        self.rng, self.events, self.uid = random.Random(seed * 9176 + 5), [], 0
        self.sides = [Side(int(self.rules["health"]), deck), Side(int(self.rules["foe_health"]), foe_deck)]
        self.turn, self.number, self.played = 1 if self.rules["first"] else 2, 0, 0
        if not _start:
            return
        for s in self.sides:
            self.rng.shuffle(s.deck)
        for p in (1, 2):
            for _ in range(int(self.rules["hand"]) + (p != self.turn)):    # who goes second has a card more
                self._draw(p)
        self._begin()

    # ---- looking
    @property
    def me(self):
        return self.sides[self.turn - 1]

    @property
    def him(self):
        return self.sides[2 - self.turn]

    def unit(self, uid):
        return next((u for s in self.sides for u in s.row if u.uid == uid), None)

    def owner(self, uid):
        return next((p for p in (1, 2) if any(u.uid == uid for u in self.sides[p - 1].row)), None)

    def winner(self):
        a, b = self.sides[0].health <= 0, self.sides[1].health <= 0
        return 0 if a and b else 2 if a else 1 if b else None

    def aim(self, c):
        """How a card is aimed: "chosen", "chosen_foe" or "chosen_friend", or None."""
        return next((e["to"] for e in c["effects"] if e.get("to") in AIMED and e.get("when", "play") == "play"), None)

    def targets(self, c):
        """What a card may be aimed at by the player to move; [None] if it isn't aimed, or there's nothing there (a
        creature is played all the same; a spell needs a target)."""
        aim = self.aim(c)
        if aim is None:
            return [None]
        foes = [u.uid for u in self.him.row if u.kind == "creature"]
        mine = [u.uid for u in self.me.row if u.kind == "creature"]
        out = foes if aim == "chosen_foe" else mine if aim == "chosen_friend" else (
            foes + mine + [self.FACE[1], self.FACE[2]])
        return out or ([] if c["kind"] == "spell" else [None])

    def may_play(self, i):
        c = self.lib[self.me.hand[i]]
        if c["cost"] > self.me.energy:
            return False
        if c["kind"] != "spell" and len(self.me.row) >= int(self.rules["row"]):
            return False
        return bool(self.targets(c))

    def prey(self, u):
        """What a unit may attack: whoever guards, or else any creature and the other player."""
        if u.kind != "creature" or not u.ready or u.frozen or u.attack <= 0:
            return []
        foes = [x for x in self.him.row if x.kind == "creature"]
        guards = [x.uid for x in foes if "guard" in x.words]
        return guards or [x.uid for x in foes] + [self.FACE[3 - self.turn]]

    def actions(self):
        if self.winner() is not None:
            return []
        out, seen = [], set()
        for i, k in enumerate(self.me.hand):
            if k not in seen and self.may_play(i):
                seen.add(k)
                out += [("play", i, t) for t in self.targets(self.lib[k])]
        for u in self.me.row:
            out += [("attack", u.uid, t) for t in self.prey(u)]
        return out + [("end",)]

    # ---- playing
    def do(self, action):
        """Does one of actions(). ("attack", uid, "face") is the other player."""
        a = tuple(action)
        if self.winner() is not None:
            raise ValueError("the duel is over")
        if a[0] == "end":
            self._end()
            return
        if a[0] == "play":
            i, t = a[1], a[2] if len(a) > 2 else None
            if not 0 <= i < len(self.me.hand) or not self.may_play(i):
                raise ValueError("that card can't be played now")
            c = self.lib[self.me.hand[i]]
            if t not in self.targets(c):
                raise ValueError("it can't be aimed there")
            self._play(i, c, t)
        elif a[0] == "attack":
            u, t = self.unit(a[1]), self.FACE[3 - self.turn] if a[2] == "face" else a[2]
            if u is None or u not in self.me.row or t not in self.prey(u):
                raise ValueError("it can't attack that now")
            self._attack(u, t)
        else:
            raise ValueError(f"no such action: {a[0]!r}")
        self._bury()

    def _play(self, i, c, t):
        me = self.turn
        self.me.hand.pop(i)
        self.me.energy -= c["cost"]
        self.played += 1
        u = None
        if c["kind"] != "spell":
            u = self._stand(c, me)
        self.events.append(("play", me, c["id"], u.uid if u else None, t))
        for e in c["effects"]:
            if e.get("when", "play") == "play":
                self._effect(e, c, me, u, t)

    def _stand(self, c, player):
        self.uid += 1
        u = Unit(self.uid, c)
        self.sides[player - 1].row.append(u)
        return u

    def _attack(self, u, t):
        u.ready = False
        u.hits += 1
        self.events.append(("attack", u.uid, t))
        for e in self.lib[u.id]["effects"]:
            if e.get("when") == "attack":
                self._effect(e, self.lib[u.id], self.turn, u, None)
        prey = self.unit(t) if t > 0 else None
        if u.health <= 0 or t > 0 and (prey is None or prey.health <= 0):
            return                              # its own effect got there first
        self._hurt(t, u.attack, u, self.turn)
        if prey is not None:
            self._hurt(u.uid, prey.attack, prey, 3 - self.turn)

    def _hurt(self, t, n, by=None, player=None):
        """Damage to a target: a unit's number, or a player (0 or -1)."""
        if n <= 0:
            return
        if t > 0:
            u = self.unit(t)
            if u is None or u.kind != "creature":
                return
            if "ward" in u.words:
                u.words.discard("ward")
                self.events.append(("ward", t))
                return
            u.health -= n
            if by is not None and "venom" in by.words:
                u.health = min(u.health, 0)
        else:
            self.sides[-t].health -= n
        self.events.append(("hurt", t, n))
        if by is not None and "drain" in by.words:
            self._heal(self.FACE[player], n)

    def _heal(self, t, n):
        who = self.unit(t) if t > 0 else self.sides[-t]
        if who is None or n <= 0:
            return
        got = min(n, who.most - who.health)
        if got > 0:
            who.health += got
            self.events.append(("heal", t, got))

    def _whom(self, to, player, u, t):
        mine = [x.uid for x in self.sides[player - 1].row if x.kind == "creature" and x.health > 0]
        foes = [x.uid for x in self.sides[2 - player].row if x.kind == "creature" and x.health > 0]
        if to in AIMED:
            return [t] if t is not None else []
        if to == "random_foe":
            return [self.rng.choice(foes + [self.FACE[3 - player]])]
        if to == "random_friend":
            return [self.rng.choice(mine)] if mine else []
        return {"self": [u.uid] if u is not None else [], "me": [self.FACE[player]], "foe": [self.FACE[3 - player]],
                "all_foes": foes, "all_friends": mine, "everyone": foes + mine}.get(to, [])

    def _effect(self, e, c, player, u, t):
        do, n, side = e["do"], int(e.get("n", 1) or 0), self.sides[player - 1]
        if do == "draw":
            for _ in range(n):
                self._draw(player)
            return
        if do == "energy":
            side.energy += n
            return
        if do == "summon":
            for _ in range(max(1, n)):
                if len(side.row) < int(self.rules["row"]):
                    s = self._stand(self.lib[e["card"]], player)
                    self.events.append(("summon", s.uid, s.id, player))
            return
        if do == "script":
            self.events.append(("script", c["id"], e.get("name", ""), player, t))
            return
        for w in self._whom(e.get("to", "self"), player, u, t):
            if do == "damage":
                self._hurt(w, n, u, player)
            elif do == "heal":
                self._heal(w, n)
            elif w > 0:
                x = self.unit(w)
                if x is None:
                    continue
                if do == "buff":
                    m = int(e.get("m", 0) or 0)
                    x.attack, x.health, x.most = max(0, x.attack + n), x.health + m, max(1, x.most + m)
                    self.events.append(("buff", w))
                elif do == "destroy":
                    x.health = 0
                elif do == "ward":
                    x.words.add("ward")
                    self.events.append(("buff", w))
                elif do == "freeze":
                    x.frozen = True
                    self.events.append(("freeze", w))
                elif do == "bounce":
                    p = self.owner(w)
                    s = self.sides[p - 1]
                    s.row.remove(x)
                    if len(s.hand) < int(self.rules["hand_max"]):
                        s.hand.append(x.id)
                    self.events.append(("bounce", w, x.id, p))

    def _bury(self):
        """The dead leave the table, and what their deaths do may kill more."""
        for _ in range(20):
            dead = [(p, u) for p in (self.turn, 3 - self.turn) for u in self.sides[p - 1].row
                    if u.kind == "creature" and u.health <= 0]
            if not dead:
                return
            for p, u in dead:
                self.sides[p - 1].row.remove(u)
                self.events.append(("die", u.uid, u.id, p))
            for p, u in dead:
                for e in self.lib[u.id]["effects"]:
                    if e.get("when") == "death":
                        self._effect(e, self.lib[u.id], p, None, None)

    def _draw(self, player):
        s = self.sides[player - 1]
        if not s.deck:
            s.tired += 1
            s.health -= s.tired
            self.events.append(("tired", player, s.tired))
        elif len(s.hand) >= int(self.rules["hand_max"]):
            self.events.append(("burn", player, s.deck.pop()))
        else:
            s.hand.append(s.deck.pop())
            self.events.append(("draw", player, s.hand[-1]))

    def _begin(self):
        s, r = self.me, self.rules
        self.number += 1
        s.pool = min(int(r["energy_max"]), max(s.pool + 1, int(r["energy_start"])))
        s.energy = s.pool
        self.events.append(("turn", self.turn))
        for u in s.row:
            u.ready = True
        for u in list(s.row):
            for e in self.lib[u.id]["effects"]:
                if e.get("when") == "turn" and u in s.row:
                    self._effect(e, self.lib[u.id], self.turn, u, None)
        self._bury()
        if self.winner() is None:
            self._draw(self.turn)

    def _end(self):
        for u in self.me.row:
            u.ready, u.frozen = False, False    # a frozen one has missed its turn
        self.turn = 3 - self.turn
        self._begin()

    # ---- for the computer
    def copy(self, seed=0):
        """A copy to try things on. Its luck isn't the real game's: looking ahead tells nothing about the cards."""
        g = Duel.__new__(Duel)
        g.__dict__.update(self.__dict__)
        g.sides, g.events, g.rng = [s.copy() for s in self.sides], [], random.Random(seed)
        return g

    def value(self, player):
        """How well a player stands."""
        if self.winner() is not None:
            w = self.winner()
            return 0.0 if w == 0 else 9999.0 if w == player else -9999.0
        me, him = self.sides[player - 1], self.sides[2 - player]
        v = 1.3 * (len(me.hand) - len(him.hand))
        for s, k in ((me, 1.0), (him, -1.0)):
            v += k * (1.0 * s.health - 12.0 / max(1, s.health))
            for u in s.row:
                v += k * self._worth(u)
        hit = sum(u.attack for u in him.row if u.kind == "creature")       # what's coming back
        guard = sum(u.health for u in me.row if "guard" in u.words)
        if hit - guard >= me.health:
            v -= 14.0
        return v

    def _worth(self, u):
        c = self.lib[u.id]
        extra = sum({"death": 1.0, "turn": 2.2, "attack": 1.2}.get(e.get("when"), 0.0) for e in c["effects"])
        if u.kind != "creature":
            return 1.0 + extra
        w = {"guard": 0.7 + 0.15 * u.health, "ward": 1.0 + 0.4 * u.attack, "drain": 0.5 * u.attack,
             "venom": 2.0, "swift": 0.0}
        return 0.8 + 1.1 * u.attack + 0.9 * u.health + extra + sum(w[k] for k in u.words) - (0.8 if u.frozen else 0)

    # ---- as data
    def to_dict(self):
        a, b, c = self.rng.getstate()

        def unit(u):
            return {"uid": u.uid, "id": u.id, "attack": u.attack, "health": u.health, "most": u.most,
                    "words": sorted(u.words), "ready": u.ready, "frozen": u.frozen, "hits": u.hits}
        return {"turn": self.turn, "number": self.number, "uid": self.uid, "played": self.played,
                "rng": [a, list(b), c],
                "sides": [dict(s.__dict__, row=[unit(u) for u in s.row]) for s in self.sides]}

    @classmethod
    def from_dict(cls, lib, rules, d):
        """Carries on a saved duel; ValueError if it has cards the library hasn't any more."""
        g = cls(lib, [], [], rules, _start=False)
        g.turn, g.number, g.uid, g.played = d["turn"], d["number"], d["uid"], d["played"]
        a, b, c = d["rng"]
        g.rng.setstate((a, tuple(b), c))
        for s, was in zip(g.sides, d["sides"]):
            gone = [k for k in was["deck"] + was["hand"] + [u["id"] for u in was["row"]] if k not in lib]
            if gone:
                raise ValueError(f"there is no card {gone[0]!r} any more")
            s.__dict__.update(was)
            s.deck, s.hand, s.row = list(was["deck"]), list(was["hand"]), []
            for u in was["row"]:
                x = Unit(u["uid"], lib[u["id"]])
                x.attack, x.health, x.most = u["attack"], u["health"], u["most"]
                x.words, x.ready, x.frozen, x.hits = set(u["words"]), u["ready"], u["frozen"], u["hits"]
                s.row.append(x)
        return g


def think(g, skill="steady", seed=0):
    """The computer's next action: it tries out a few ways of using its whole turn, and starts on the best."""
    slip = SKILLS[skill] if isinstance(skill, str) else float(skill)
    acts = g.actions()
    if not acts:
        return None
    if len(acts) == 1:
        return acts[0]
    me = g.turn
    rng = random.Random(seed * 31 + g.number * 1009 + g.uid * 17 + len(acts))
    if rng.random() < slip:
        some = [a for a in acts if a[0] != "end" and _sane(g, a)]
        if some:
            return rng.choice(some)
        return ("end",)
    beam = [(g.value(me), 0, g, None)]
    best, tie = (beam[0][0], ("end",)), 1
    for deep in range(9):
        out = []
        for _, _, s, first in beam:
            for a in s.actions():
                if a[0] == "end":
                    continue
                n = s.copy(tie)
                n.do(a)
                v = n.value(me)
                out.append((v, tie, n, first or a))
                tie += 1
                if v > best[0] + 1e-9:
                    best = (v, first or a)
        if not out:
            break
        out.sort(key=lambda x: (-x[0], x[1]))
        beam, seen = [], set()
        for x in out:                           # the best few that differ
            if round(x[0], 3) not in seen:
                seen.add(round(x[0], 3))
                beam.append(x)
                if len(beam) >= (7 if deep < 3 else 4):
                    break
        if best[0] > 9000:
            break
    return best[1]


def _sane(g, a):
    """Not an action that only hurts its own side."""
    n = g.copy(1)
    n.do(a)
    return n.value(g.turn) > g.value(g.turn) - 4.0


def check_decks(lib, deck, what="the deck"):
    """What's wrong with a deck ({card id: how many}), or ""."""
    gone = [k for k in deck if k not in lib]
    if gone:
        return f"{what} has {gone[0]!r}, which isn't a card"
    if sum(int(n) for n in deck.values()) < 5:
        return f"{what} needs at least 5 cards"
    return ""


def deck_list(deck):
    """{card id: how many} as a list of ids."""
    return [k for k, n in deck.items() for _ in range(int(n))]
