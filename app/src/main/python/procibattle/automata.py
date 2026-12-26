"""A machine loose aboard, among people who aren't soldiers, for a Scene: a robot of yours that's had enough, or one
that isn't what it looked like (see procibattle.robots).

    if scene.may_face():               # there's one aboard the ship you're in
        scene.face(inn, deck)          # you go after it: a Rampage, which is a storming.Melee, starting from your Deck
    if scene.watch(deck, dt):          # on a station: somebody there stops pretending
        scene.unmask(inn, deck)
    scene.quiet_again()                # once it's .over: what it was, whether you won, and what it left you

Standard library only.
"""
from . import boarding
from .robots import WOLF, strength
from .storming import ABREAST, STEP, Melee


class Rampage(Melee):
    """One machine, loose among people who aren't soldiers: .wolf is the Fighter."""
    yields = False

    def __init__(self, scene, raid, inn, deck, wolf, faction="league", hunted=False):
        """deck: the outland.Deck you were on; wolf: dict(name, people, seed, role, at, hits, make)."""
        super().__init__(scene, raid, inn, faction, at=deck.at)
        self.yaw, self.pitch, self.y = deck.yaw, deck.pitch, deck.y
        guards = {e[1].id: e for e in raid.men}
        self.folk, self.rest = [], []
        for f in deck.folk:
            if f is wolf.get("folk"):
                continue
            e = guards.get(f.hand) if f.hand else None
            brave = e is not None or f.role == "guard"
            at = f.at
            if self._reach(at) is None:  # (behind a counter, or in a chair)
                i = self._cell(at)
                if i is None:
                    continue
                at = i[0] * STEP, i[1] * STEP
            m = self._add("yours", e[1].level if e else 1, e[2] if e else 2 if brave else 1, at, name=f.name,
                          people=f.people, seed=f.seed, hand=f.hand, entry=e, role=f.role, make=f.make)
            m.yaw, m.meek = f.yaw, not brave
        for e in raid.men[:ABREAST]:  # (those who weren't about)
            if not any(f.entry is e for f in self.folk):
                self._yours(e)
        at = wolf.get("at")
        if at is None or self._reach(at) is None:
            at = self._their_spot()
        self.wolf = self._add("theirs", 5, wolf["hits"], at, name=wolf["name"], people=wolf["people"],
                              seed=wolf["seed"], role=wolf["role"], make=wolf["make"])
        self.wolf.holds = hunted
        self.lost = 0

    def _hit(self, f, yours=False):
        super()._hit(f, yours)
        self.lost += f.down == 0.0 and f.side == "yours" and f.entry is None


class Rampages:
    """What a Scene has of it."""

    def _start_rampage(self):
        self.rampage = ""  # "mutiny" or "impostor", while you're in one

    def _hacked(self):
        """What a robot's doing to the ship you're in."""
        q = self.u.mutiny
        if q is None or q["ship"] != self.u.ship.id:
            return
        if "shields" in q["hacked"]:
            self.shield = 0.0
        if "engines" in q["hacked"] and self.ship.stride:
            self.ship.stride = 0.0
            self.auto = None

    def may_face(self):
        """Whether there's a robot to go after, aboard the ship you're in."""
        q = self.u.mutiny
        return q is not None and q["ship"] == self.u.ship.id and self.storm is None and not self.suited

    def face(self, inn, deck):
        """You go after it: a Rampage, or None."""
        if not self.may_face():
            return None
        u, q = self.u, self.u.mutiny
        c, h = u.ship, q["hand"]
        q["faced"] = True
        men = [[c, o, strength(o)] for o in c.crew if o.job == "marine"]
        raid = boarding.Raid(-2, h["name"], men, [], men[0][1].name if men else u.you.name if hasattr(
            u.you, "name") else "Crew", "fight", was=(len(men), 1), you=True)
        self.storm = Rampage(self, raid, inn, deck, dict(name=h["name"], people=h["people"], seed=h["seed"],
                                                         role="crew", hits=max(1, round(q["left"])), make="robot"),
                             hunted=True)
        self.rampage = "mutiny"
        return self.storm

    def watch(self, deck, dt):
        """A moment on a station's deck: True when somebody there stops pretending to be what they aren't."""
        p = self.u.places.get(self.docked)
        if self.storm is not None or p is None:
            return False
        wolf = getattr(deck, "wolf", None)
        if wolf is None:
            some = [f for f in deck.folk if not f.what and not f.hand] if self.u.impostor(p) else []
            if not some:
                deck.wolf = ()
                return False
            deck.wolf = [deck.rng.choice(some), self.u.wolf_waits(deck.rng)]
            return False
        if not wolf:
            return False
        wolf[1] -= dt
        return wolf[1] <= 0

    def unmask(self, inn, deck):
        """It starts: the Rampage."""
        f, u = deck.wolf[0], self.u
        p = u.places[self.docked]
        u.met_impostor(p)
        raid = boarding.Raid(-3, f.name, [], [], "Radio", "fight", was=(0, 1), you=True)
        self.storm = Rampage(self, raid, inn, deck, dict(folk=f, name=f.name, people=f.people, seed=f.seed,
                                                         role=f.role, at=f.at, hits=WOLF, make="wolf"), p.owner)
        self.rampage = "impostor"
        deck.wolf = ()
        self.events.append(("unmasked", f.name))
        return self.storm

    def quiet_again(self):
        """When a Rampage is over: ("mutiny" or "impostor", whether you won, the part it left you or None), and that's
        the end of it; or None while it isn't."""
        f = self.storm
        if not self.rampage or f is None or not f.over:
            return None
        how, self.rampage, self.storm, got = self.rampage, "", None, None
        if how == "mutiny":
            q = self.u.quelled(f"{f.wolf.name} has been stopped.")
            if q is not None and f.over == "won":
                self.u.learn(self.u.ship, "marine", 40.0)
        elif f.over == "won":
            got = self.u.wolf_stopped(self.u.places.get(self.docked))
        return how, f.over == "won", got


__all__ = ["Rampage", "Rampages"]
