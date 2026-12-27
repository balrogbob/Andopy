"""A people of your own, in a universe.Universe: named, with a colour and a way of building, once you've a station.
Systems are claimed where nobody else has a harbour left, yours or shot to pieces; the towns in them come with them.
They pay their taxes, and grow fond of you or don't; traders, miners, patrols, builders and (if you pay for them) fleets
go about under your colours. The others have a view of it: whoever you took a system from is at war with you and comes
to take it back, others may start a war of their own, and wars are ended with money or by waiting.

    u.may_declare()                                 # "" or why not
    u.declare("Tern Hollow", (0.4, 0.8, 1.0), "cut")
    u.may_annex(system); u.annex(system)            # "" or why not
    u.realm["tax"] = 2                              # 0 to 3
    u.realm["fleets"] = 2; u.aim(system)            # how many to keep up, and what they're after
    u.start_war("engine"); u.peace_price("engine"); u.make_peace("engine"); u.ally("league")
    u.accounts()                                      # {"taxes": ..., "patrols": ..., "fleets": ...} a minute

Universe has all of it, from Realms. It's kept in you.more["realm"]: name, colour, style, tax, fleets, aim, mood (how
each system feels about you, 0 to 1), since (when each war began), offers (who'd make peace, and until when), allies.
"""
from . import deepspace as ds, features

COLOURS = [(0.55, 0.95, 0.66), (0.25, 0.75, 0.95), (0.98, 0.62, 0.70), (0.95, 0.90, 0.40), (0.72, 0.62, 0.98),
           (0.98, 0.55, 0.20), (0.30, 0.85, 0.70), (0.88, 0.88, 0.92)]
TAXES = [("None", 0.0, 0.05), ("Light", 0.5, 0.02), ("Fair", 1.0, 0.0), ("Heavy", 1.8, -0.035)]  # what they pay, mood
TOWN, HARBOUR = 900.0, 500.0  # credits a minute, at the fair rate, of a town (by its size) and of a station
PATROLS, FLEET, KEEP = 150.0, 1500000.0, 2600.0  # a system's patrols a minute; a fleet, and a fleet a minute
MOST = 4  # fleets
UNREST = 0.12  # under this mood a system goes its own way
WEARY = 1200.0  # seconds of war before anybody has had enough
OFFER = 600.0  # how long an offer stands
FRIENDS = 0.6  # what a people must think of you, to be allies
ENOUGH = 2.0  # how strong a fleet must be to take a system (Agent.strength())


class Realms:
    """The part of a Universe that has to do with it."""

    @property
    def realm(self):
        """What's kept of yours, or None before there's any."""
        return self.you.more.get("realm") if hasattr(self, "you") else None

    def _wear(self):
        """Your people's name and colours are theirs, everywhere. (The table's shared: the last universe has them.)"""
        from .universe import FACTIONS, YOURS
        r = self.realm
        FACTIONS["you"].update(YOURS)
        if r:
            FACTIONS["you"].update(name=r["name"], colour=tuple(map(float, r["colour"])), style=r["style"])

    # ------------------------------------------------------------------ beginning
    def held_places(self):
        return [p for p in self.places.values() if p.owner == "you" and p.dock]

    def may_declare(self):
        if self.realm:
            return "You've a people already"
        if not self.allows("realm"):
            return features.SAYS["realm"]
        return "" if self.held_places() else "You need a station of your own first"

    def declare(self, name, colour=None, style="league"):
        """You're a people. Whether you are."""
        from .hifi.hulls import STYLES
        name = " ".join(str(name).split())[:28]
        if self.may_declare() or not name:
            return False
        if style not in STYLES:
            raise ValueError(f"unknown style {style!r}: use one of {', '.join(STYLES)}")
        self.you.more["realm"] = dict(name=name, colour=list(colour or COLOURS[0]), style=style, tax=1, fleets=0,
                                      aim=-1, mood={}, since={}, offers={}, allies=[], income=0.0)
        for p in self.places.values():  # (what's standing stays as it was built)
            if p.owner == "you" and not p.style:
                p.style = p.looks
        self._wear()
        self.say(f"{name}: there's a new people among the stars, and you speak for it.")
        self.note("realm")
        return True

    def rename(self, name=None, colour=None, style=None):
        r = self.realm
        r["name"] = " ".join(str(name).split())[:28] or r["name"] if name else r["name"]
        r["colour"] = list(colour) if colour else r["colour"]
        r["style"] = style or r["style"]
        self._wear()

    # ------------------------------------------------------------------ systems
    def domain(self, f="you"):
        """The systems a people holds."""
        return [s for s in self.systems if s.owner == f]

    def may_annex(self, i):
        """Whether a system could be yours now: "" or why not."""
        s = self.systems[i]
        if not self.realm:
            return "Only a people can hold a system: found yours first"
        if s.owner == "you":
            return "It's yours"
        docks = [p for p in self.spots(i) if p.dock]
        if not any(p.owner == "you" for p in docks):
            return "You've no station there"
        theirs = [p for p in docks if p.owner == s.owner] if s.owner else []
        if theirs:
            return f"{self._called(s.owner)} still has {theirs[0].name}" + \
                (f" and {len(theirs) - 1} more" if len(theirs) > 1 else "")
        if s.owner and any(a.system == i and a.job == "fleet" and a.faction == s.owner for a in self.agents.values()):
            return f"A fleet of {self._called(s.owner)} is there"
        return ""

    @staticmethod
    def _called(f):
        from .universe import FACTIONS
        return FACTIONS[f]["name"] if f in FACTIONS else "nobody"

    def annex(self, i):
        """A system's yours. Whether it is."""
        if self.may_annex(i):
            return False
        s = self.systems[i]
        old = s.owner
        self._falls(s, "you")
        if old:
            self.liked(old, -0.4)
            self.start_war(old, quiet=True)
        for f in {self.systems[g].owner for g in s.gates} - {"", "you", old}:
            self.liked(f, -0.12 if f == "grown" else -0.05)  # (nobody cares to be crowded)
        self.say(f"{s.name} is yours." + (f" {self._called(old)} won't forget it." if old else ""))
        self.note("annex", str(i))
        return True

    def _falls(self, s, f):
        """A system changes hands: its towns, and whatever its old people had there."""
        old, s.owner, s.held, s.by, s.taken = s.owner, f, 0.0, "", True
        for p in self.spots(s.id):
            if p.owner == old and old or p.kind in ("town", "gate") and (p.owner == old or f == "you" and not p.owner):
                p.style, p.owner = p.looks, f
                self.boards.pop(p.id, None)
        for a in self.agents.values():  # (their ships look for another home)
            if old and a.faction == old and a.plan.get("home") == s.id and a.job in ("trade", "mine", "patrol"):
                a.plan["home"] = next((q.id for q in self.systems if q.owner == old), s.id)
        if self.capital.get(old) == s.id:
            self._moves_court(old)
        if f == "you":
            self.realm["mood"][str(s.id)] = 0.5 if not old else 0.35
            self.capital.setdefault("you", s.id)
        elif old == "you":
            self.realm["mood"].pop(str(s.id), None)

    def _moves_court(self, f):
        """A people has lost its capital: the next best of what it has left, if it has anything."""
        left = self.domain(f)
        if not left:
            self.capital.pop(f, None)
            if f != "you":
                self.say(f"{self._called(f)} has no system left. What's left of them lives aboard their ships.")
                for k in [k for k in self.wars if f in k.split("|")]:
                    self._ends(k)
            return
        best = max(left, key=lambda s: sum(1 + (p.kind in ("yard", "citadel")) for p in self.spots(s.id) if p.dock))
        self.capital[f] = best.id
        if f != "you":
            self.say(f"{self._called(f)} rules from {best.name} now.")

    def set_capital(self, i):
        """Where your people are ruled from: fleets are built there, and no fleet will take it behind your back."""
        if self.systems[i].owner != "you":
            return False
        self.capital["you"] = i
        return True

    # ------------------------------------------------------------------ money
    def accounts(self):
        """What comes in and goes out in a minute."""
        r = self.realm
        if not r:
            return {}
        taxes = 0.0
        for s in self.domain():
            spots = [p for p in self.spots(s.id) if p.owner == "you"]
            worth = sum(TOWN * p.size if p.kind == "town" else HARBOUR if p.dock else 0.0 for p in spots)
            taxes += worth * TAXES[r["tax"]][1] * (0.5 + 0.5 * r["mood"].get(str(s.id), 0.5))
        fleets = sum(a.job == "fleet" and a.faction == "you" for a in self.agents.values())
        return {"taxes": taxes, "patrols": -PATROLS * len(self.domain()), "fleets": 0.0 - KEEP * fleets}

    # ------------------------------------------------------------------ the others
    def foes(self):
        """Who's at war with you."""
        return [f for f in self.you.likes if f not in ("reavers", "grey") and self.at_war("you", f)]

    def start_war(self, f, quiet=False, by="you"):
        """War with a people. Whether there wasn't one already."""
        from .universe import FOE, PEOPLES
        if not self.realm or f not in PEOPLES or f not in self.capital or self.at_war("you", f):
            return False
        r = self.realm
        self.wars.append("|".join(sorted(("you", f))))
        self.you.likes[f] = min(self.you.likes[f], FOE - 0.25)
        r["since"][f] = self.time
        r["offers"].pop(f, None)
        if f in r["allies"]:
            r["allies"].remove(f)
        if not quiet:
            self.say(f"War: {r['name']} and {self._called(f)}." + (" It's their doing." if by != "you" else ""))
        for g in list(r["allies"]):
            if self.feeling(f, g) < 0.3 and not self.at_war(f, g):  # (your friends stand by you, if they can)
                self.wars.append("|".join(sorted((f, g))))
                self.feel["|".join(sorted((f, g)))] = -0.7
                self.say(f"{self._called(g)} stands with you against {self._called(f)}.")
        return True

    def peace_price(self, f):
        """What they'd want to end it, or None while they won't hear of it."""
        r = self.realm
        if not r or not self.at_war("you", f):
            return None
        if r["offers"].get(f, 0.0) > self.time:
            return 0
        if self.time - r["since"].get(f, 0.0) < WEARY / 4:
            return None
        theirs, yours = len(self.domain(f)), len(self.domain())
        return round(60000 * (1 + theirs) * (0.6 if yours > theirs else 1.0) *
                     (1.6 if self.time - r["since"].get(f, 0.0) < WEARY else 0.8), -3)

    def make_peace(self, f):
        """The war's over, for what they ask."""
        n = self.peace_price(f)
        if n is None or n > self.you.money:
            return False
        self.you.money -= n
        self._ends("|".join(sorted(("you", f))))
        return True

    def _ends(self, k):
        if k in self.wars:
            self.wars.remove(k)
        a = k.split("|")
        if "you" in a:
            f = a[0] if a[1] == "you" else a[1]
            self.you.likes[f] = max(self.you.likes[f], -0.15)
            if self.realm:
                self.realm["since"].pop(f, None)
                self.realm["offers"].pop(f, None)
                self.realm["since"]["peace " + f] = self.time
            self.say(f"Peace with {self._called(f)}.")

    def may_ally(self, f):
        r = self.realm
        if not r or f in r["allies"]:
            return "They're your allies" if r else "Found your own people first"
        if self.you.likes.get(f, 0.0) < FRIENDS:
            return "They don't know you well enough"
        return "They're friends of your enemies" if any(self.feeling(f, g) > 0.5 for g in self.foes()) else ""

    def ally(self, f):
        """They're your allies: they come into your wars, and their fleets to your systems. Whether they are."""
        if self.may_ally(f):
            return False
        self.realm["allies"].append(f)
        self.say(f"{self._called(f)} and {self.realm['name']} are allies.")
        self.note("ally", f)
        return True

    def aim(self, i):
        """What your fleets are after: a system, -1 for whatever's nearest of an enemy's, or -2: only what's yours."""
        self.realm["aim"] = i

    # ------------------------------------------------------------------ as time goes by
    def _rule(self, dt):
        """Called now and then: taxes, moods, and what the others make of you."""
        r, rng = self.realm, self.rng
        if not r:
            return
        n = sum(self.accounts().values()) * dt / 60.0
        self.you.money = max(0.0, self.you.money + n)
        r["income"] = r.get("income", 0.0) + n
        if self.you.money <= 0 and n < 0:  # (nobody fights for nothing)
            a = next((a for a in self.agents.values() if a.job == "fleet" and a.faction == "you" and
                      a.id not in self.live), None)
            if a is not None:
                del self.agents[a.id]
                r["fleets"] = max(0, r["fleets"] - 1)
                self.say("A fleet of yours hasn't been paid, and has gone home.")
        for s in self.domain():
            k = str(s.id)
            fed = [p for p in self.spots(s.id, "town") if p.owner == "you"]
            want = sum(min(1.0, p.stock.get("food", 0.0) / max(1.0, 0.15 * p.room.get("food", 1.0)))
                       for p in fed) / len(fed) if fed else 1.0
            to = 0.62 + (want - 1.0) * 0.3 - (0.25 if s.by and s.by != "you" else 0.0) - 0.2 * s.danger
            m = r["mood"].get(k, 0.5)
            m += ((to - m) * 0.06 + TAXES[r["tax"]][2]) * dt / 60.0
            r["mood"][k] = max(0.0, min(1.0, m))
            s.danger = max(0.04, s.danger * (1.0 - 0.012 * dt / 60.0))  # (somebody keeps the peace)
            if r["mood"][k] < UNREST and s.id not in (self.capital.get("you"), self.you.system) and \
                    rng.random() < dt / 600.0:
                self._leaves_you(s)
        for f in [f for f in list(r["offers"]) if r["offers"][f] <= self.time]:
            del r["offers"][f]
        for f in self.foes():
            long = self.time - r["since"].setdefault(f, self.time)
            if long > WEARY and f not in r["offers"] and rng.random() < dt / 900.0:
                r["offers"][f] = self.time + OFFER
                self.say(f"{self._called(f)} would make peace, as things are.")
        if self.politics:
            self._envy(dt)
        r["allies"] = [f for f in r["allies"] if self.you.likes.get(f, 0.0) > 0.3 and f in self.capital]

    def _envy(self, dt):
        """Somebody at your borders who can't stand you may do something about it."""
        from .universe import FACTIONS, FOE
        r = self.realm
        near = {self.systems[g].owner for s in self.domain() for g in s.gates} - {"", "you", "reavers", "grey"}
        for f in sorted(near):
            if self.you.likes.get(f, 0.0) < FOE and not self.at_war("you", f) and len(self.foes()) < 2 and \
                    self.time - r["since"].get("peace " + f, -1e9) > WEARY and \
                    self.rng.random() < FACTIONS[f]["warlike"] * dt / 900.0:
                self.start_war(f, by=f)

    def _leaves_you(self, s):
        """A system has had enough of you: it joins whoever's nearest. Your stations there stay
        yours. Whether it goes."""
        from .universe import PEOPLES
        near = [q for q in self.systems if q.owner in PEOPLES]
        if not near:
            return False
        f = min(near, key=lambda q: len(self.route(s.id, q.id) or range(99))).owner
        docks = [p for p in self.spots(s.id) if p.dock and p.owner == "you"]
        self._falls(s, f)
        for p in docks:
            p.owner = "you"
        self.say(f"{s.name} has thrown your people out, and joined {self._called(f)}.")
        self.note("fell", str(s.id))
        return True

    def _yours_there(self, s):
        """Whether there's anybody of yours in a system who could stop a fleet: allies, patrols, or you."""
        for a in self.agents.values():
            if a.system == s.id and (a.own or a.faction == "you") and a.job in ("patrol", "fleet") and \
                    a.strength() > ENOUGH:
                return True
            if a.system == s.id and a.job == "fleet" and self.realm and a.faction in self.realm["allies"]:
                return True
        return s.id == self.you.system and not self.you.place and self._mine_fight(s)

    def _mine_fight(self, s):
        c = self.ship
        return any(c.guns) and ds.CLASSES[c.kind]["size"] not in "SM"

    def _taken_back(self, p, f):
        """A station you'd taken is theirs again, unless there are marines to say no."""
        if self._repelled(p, f):
            return None
        guard = [h for h in self.you.more.get("posted", {}).get(p.id, ()) if h["job"] == "marine"]
        if guard:
            fell = sorted(guard, key=lambda h: h["level"])[:max(1, len(guard) // 3)]
            self.you.more["posted"][p.id] = [h for h in self.you.more["posted"][p.id] if h not in fell]
            p.hull = 0.35
            return self.say(f"{self._called(f)} tried to storm {p.name}. Your marines threw them out, and lost "
                            f"{len(fell)}.")
        if left := self.you.more.get("posted", {}).pop(p.id, None):
            self._strand(left, p.system)
        p.owner, p.hull = f, 0.35
        self.boards.pop(p.id, None)
        for c in self.you.ships:  # (your ships get out in time)
            if c.place == p.id:
                c.place, c.at = "", p.at
        self.say(f"{self._called(f)} has taken {p.name} back.")
        self.note("lost_place", p.kind)

    def _fleet_goal(self, a):
        """The place a fleet makes for on account of you (yours, theirs or an ally's), or None."""
        def dock(s, *owners):
            some = [p for p in self.spots(s.id) if p.dock]
            return next((p for p in some if p.owner in owners), None) or next(iter(some), None)
        far = lambda s: len(self.route(a.system, s.id) or range(99))  # noqa: E731
        if a.faction == "you":
            r = self.realm
            if not r:
                return None
            for s in sorted(self.domain(), key=far):  # (home first)
                if s.by and s.by != "you":
                    return dock(s, "you")
            i = r["aim"]
            if 0 <= i < len(self.systems) and self.systems[i].owner != "you" and self.at_war(
                    "you", self.systems[i].owner):
                return dock(self.systems[i], self.systems[i].owner)
            goals = [s for s in self.systems if self.at_war("you", s.owner) and s.id not in self.capital.values()]
            s = min(goals, key=far, default=None)
            return dock(s, s.owner) if s is not None and i == -1 else None
        if self.realm and a.faction in self.realm["allies"]:
            s = min((s for s in self.domain() if s.by and s.by != "you"), key=far, default=None)
            return dock(s, "you") if s is not None else None
        if self.hostile("you", a.faction):  # stations of theirs that you took
            some = [p for p in self.places.values() if p.owner == "you" and p.dock and
                    self.systems[p.system].owner == a.faction]
            return min(some, key=lambda p: far(self.systems[p.system]), default=None)
        return None


__all__ = ["COLOURS", "FLEET", "KEEP", "MOST", "PATROLS", "Realms", "TAXES"]
