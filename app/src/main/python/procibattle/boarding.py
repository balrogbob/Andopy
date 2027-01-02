"""Taking ships and stations, for procibattle.skirmish: marines in boarding pods.

Big ships are hardly ever left by those aboard, and stations never, so to have one you go in after them. First her
shields have to be down, and a ship's engines out: `scene.low` has your guns (and your wings) aim for the engines and
leave her be once they've stopped. With her engines out she has no shields for a while either, and your marines can
cross: pods that reach her while the shields are still down hold on, whatever the shields do afterwards. They cut
their way in, the quicker the worse her hull is, and then it's fought out aboard, out of your sight: somebody falls
every three seconds, and you hear about it over the radio.

Who hits next is as likely as their side is strong: heads times skill, and five more for those who are at home. At
level 1 three shots in four hit; whoever has level 5 takes five hits. Those who come back have learnt something.

A station that's fought is a Mover like the ships are, a fort: see besiege(). When she's taken she's yours, and what's
in her stores is too; traders pay you dues.

Raids is what a Scene has of it. Standard library only."""
import math
from dataclasses import dataclass, field

from . import deepspace as ds, prototypes
from .deepspace import size, sub, unit
from .robots import LOSS, chromed, strength

ZERO = (0.0, 0.0, 0.0)
REACH = 3000.0  # how far off the pods can be sent from, and
SPEED = 350.0  # how fast they cross
SEATS = 10  # to a pod
DARK = 45.0  # seconds a ship's engines are out, and her shields with them
ENGINES = 0.30  # what they take, of what her hull does
BREACH = (15.0, 45.0)  # seconds to cut through: a wreck's hull, and a whole one
HOME = 5  # what being at home is worth
HIT = (0.75, 0.05)  # how often somebody of level 1 hits, and more for each level
ROUND = 3.0  # seconds: somebody falls
HELD = 0.05  # with your people aboard, your side won't shoot her further down than this
DUES = 0.08  # of what traders bring to a station of yours
# who's at home in a station
GARRISON = {"outpost": 16, "refinery": 36, "factory": 40, "port": 70, "yard": 90, "citadel": 220, "genome": 60,
            "anchorage": 34}
TOUGH = {"reavers": (60, 30, 8, 2, 0), "engine": (25, 35, 25, 10, 5), "combine": (55, 30, 10, 4, 1)}  # by level
USUAL = (45, 32, 15, 6, 2)
LINES = {
    "well": ["Deck by deck. {a} of us, about {b} of them.", "They're falling back. {b} left, we think.",
             "Got the next lock open. {a} standing."],
    "even": ["It's hard going. {a} of us, {b} of them.", "They know every corner in here. {a} left.",
             "Holding this corridor. {b} on the other side of it."],
    "badly": ["We're in trouble. {a} of us left.", "Too many of them, Captain. {b}, and there's {a} of us.",
              "Can't get past them. {a} left."]
}


@dataclass
class Raid:
    """Your marines, on their way to a mover or aboard it."""
    id: int  # the mover
    name: str
    men: list  # [the Craft they're from, Hand, the hits they can still take]
    foes: list  # hits
    lead: str  # who talks to you
    state: str = "away"  # away, breach, fight
    left: float = 0.0  # seconds, of cutting or till somebody falls
    pods: list = field(default_factory=list)  # where they are (the chart)
    was: tuple = (0, 0)  # how many there were
    you: bool = False  # you're with them (procibattle.storming),
    mine: list = field(default_factory=list)  # and these Hands are in the back of your pod
    late: float = 0.0  # seconds the others have waited for you
    t: float = 0.0  # and that you've been on your way
    said: float = 0.0
    joining: bool = False  # you're on your way to them, in a pod of your own
    asked: bool = False  # they've asked for help
    din: float = 0.5  # seconds till there's more to be heard of it


def storming_patience():
    from .storming import PATIENCE
    return PATIENCE


CALLS = 0.25  # how often one who's killed gets a word out first
CRIES = (
    "I'm hit! I'm hit! Somebody, I'm at the", "Medic! I need a medic down here! Please",
    "They're behind us! I can't, I can't get", "Captain? It's cold. Is somebody coming?",
    "I'm down, I'm down! Don't leave me in here!", "Need help, second passage, it's just me now, they're",
    "Tell them I held the door. Tell them", "Can anybody hear me? I can't feel my"
)


class Raids:
    """For Scene."""

    def _start_raids(self):
        self.raid, self.low, self.building = None, False, ""

    # ------------------------------------------------------------------ stations to fight
    def besiege(self, p):
        """A station as something to aim at: its Mover. (It's no quarrel yet: shoot at it, and it is.)"""
        if p is None or not p.dock or p.owner == "you" or self.docked:
            return None
        m = next((m for m in self.movers.values() if m.fort == p.id), None)
        if m is None:
            m = self._mover(p.kind, p.owner, p.at, (0.0, 0.0, 1.0), p.name, mode="park", fort=p.id)
            m.hull = m.spec["hull"] * max(0.05, p.hull)
        self.target = m.id
        return m

    def station_ahead(self, far=40000.0):
        """The station you're pointing at, or None."""
        best = None
        for p in self.near:
            if p.dock and p.owner != "you":
                v = self.rel(p.at)
                d = size(v)
                off = math.acos(max(-1.0, min(1.0, ds.dot(unit(v), self.ship.ahead))))
                if d < far and off < 0.10 + 400.0 / max(d, 400.0) and (best is None or off < best[0]):
                    best = off, p
        return best[1] if best else None

    def _in_fort(self, m, q):
        p = self.u.places[m.fort]
        if self.solid is not None:
            return bool(self.solid(p, self.inside(p, self.space.move(self.ship.at, q))))
        return size(sub(self.rel(p.at), q)) < m.long * 0.3

    def _fort(self, m, dt, far):
        """A station's turn: it keeps still, and shoots back."""
        p = self.u.places.get(m.fort)
        if p is None or p.owner == "you" or far > 9e4 or m.calm > 90 and not m.angry and self.target != m.id:
            self.movers.pop(m.id, None)
            self.target = None if self.target == m.id else self.target
            return
        m.ship.at, m.ship.vel, m.ship.q = p.at, ZERO, self.turned(p)
        m.last = self.rel(p.at)
        p.hull = m.hull / m.spec["hull"]
        if not m.angry or self._raided(m) and self.raid.state == "fight":
            m.quarry = -1
            return
        if m.calm > 180:  # (they've had enough, too)
            m.angry = False
        m.think -= dt
        if m.think <= 0:
            m.think = 0.8
            foes = [(size(o.last), o.id) for o in self.movers.values() if o.side == "you" and not o.empty]
            if not self.suited:
                foes.append((far * 0.8, 0))
            d, m.quarry = min(foes, default=(1e9, -1))
            m.quarry = m.quarry if d < 12000 else -1
        if m.quarry >= 0:
            self._shoot(m, dt, m.last)

    # ------------------------------------------------------------------ engines
    def _engines(self, m, n):
        """What a hit does besides: gives what's left of it for the hull."""
        if m.fort or m.empty or m.craft or m.host >= 0 or m.spec["size"] == "S":
            return n
        aimed = self.low and m.id == self.target
        if not m.out:
            m.engine -= n / (m.spec["hull"] * ENGINES) * (1.0 if aimed else 0.35)
            if m.engine <= 0:
                m.engine, m.out, m.ship.assist = 0.0, DARK, False
                m.ship.stride = 0.0
                self.events.append(("engines", m.id, m.name))
        return n * 0.5 if aimed else n

    def _dark(self, m, dt):
        """Her engines are being seen to."""
        if m.out and not self._raided(m):
            m.out = max(0.0, m.out - dt)
            if not m.out:
                m.engine, m.ship.assist = 0.5, True

    def _spared(self, m):
        """Whether your side holds its fire: she's to be taken whole, or your people are aboard."""
        return bool(self.low and m.out) or self._raided(m)

    def _raided(self, m):
        return self.raid is not None and self.raid.id == m.id and self.raid.state != "away"

    # ------------------------------------------------------------------ going over
    def marines(self):
        """[(Craft, Hand)] who could go: yours, and those aboard your ships that are near."""
        near = [self.u.ship] + [c for m in self.movers.values() if m.craft and size(m.last) < 9000
                                and (c := self.u.craft(m.craft)) is not None and not c.hired]
        return [(c, h) for c in near for h in c.crew if h.job == "marine"]

    def boardable(self, m):
        """Why your marines can't go over to a mover yet, "" if they can, or None if there's nothing to be had there."""
        if m is None or m.craft or m.empty or m.host >= 0 or m.kept or m.side == "you" or m.spec["size"] == "S" or \
                self.suited or not self.u.allows("boarding") or m.side == "grey":  # (there's no way into theirs)
            return None
        if self.raid is not None:
            return "They're at it already" if self.raid.id == m.id else "The marines are busy elsewhere"
        if not self.marines():
            return "You've no marines"
        if m.shield > m.spec["shield"] * 0.03:
            return "Her shields are up"
        if not m.fort and not m.out and not any(prototypes.gift(c.kind) == "boarders" for c, _ in self.marines()):
            return "Her engines are running"
        if size(m.last) > REACH + m.long * 0.5:
            return f"Get within {(REACH + m.long * 0.5) / 1000:.0f} km"
        return ""

    def board(self, m=None):
        """Pods away, to the target (or a mover): the Raid, or None."""
        m = m or self.movers.get(self.target)
        if self.boardable(m) != "" or self.u.shared is not None and not self.u.shared.take(m):
            return None
        men = [[c, h, strength(h) + 2 * (prototypes.gift(c.kind) == "boarders")]
               for c, h in sorted(self.marines(), key=lambda e: -strength(e[1]))]
        r = self.rng
        if m.fort:
            n = GARRISON[m.kind]
        else:
            n = prototypes.berths(m.kind)[1]
        n = max(2, round(n * r.uniform(0.45, 0.8)))
        foes = chromed(self.u, r.choices((1, 2, 3, 4, 5), TOUGH.get(m.side, USUAL), k=n), r)
        pods = math.ceil(len(men) / SEATS)
        at = [self.space.move(self.ship.at, ds.qturn(self.ship.q, ((i % 5 - 2) * 14.0, -20.0 - 9.0 * (i // 5), 0.0)))
              for i in range(min(20, pods))]
        self.raid = Raid(m.id, m.name, men, foes, men[0][1].name, pods=at, was=(len(men), n))
        self.say(self.raid.lead, f"Pods away. {len(men)} of us, going over to the {ds.called(m.kind)}.")
        self.events.append(("raid", "away", m.id))
        return self.raid

    def recall_marines(self, why=""):
        """They come back, those there are."""
        r, self.raid, self.clamped = self.raid, None, None
        if r is not None:
            if why:
                self.say(r.lead, why)
            self.events.append(("raid", "back", r.id))
        return r

    # ------------------------------------------------------------------ and aboard
    def _raids(self, dt):
        r = self.raid
        if r is None:
            return
        m = self.movers.get(r.id)
        r.men = [e for e in r.men if any(e[1] is h for h in e[0].crew)]
        if m is None or not r.men and r.state != "fight" or size(m.last) > 60000:
            self.recall_marines("We've lost her. Coming home." if r.men else "")
            return
        if r.state == "away":
            near = m.long * 0.18
            for i, at in enumerate(r.pods):
                to = self.space.look(at, m.ship.at)
                d = size(to)
                r.pods[i] = self.space.move(at, ds.add(ds.mul(unit(to), min(max(0.0, d - near), (SPEED + size(
                    sub(m.ship.vel, self.ship.vel)) * 0.2) * dt)), m.ship.vel, dt))
            there = all(size(self.space.look(at, m.ship.at)) < near + 25.0 for at in r.pods)
            if r.you and not self.podded:
                r.you = False
                if not r.pods:
                    return self.recall_marines("Standing down, then.")
            if r.you and self.clamped is None:
                r.t += dt
                if r.t < DARK:  # (a station's take their time to come back, as a ship's do)
                    m.calm = min(m.calm, 1.0)
                if self._holds_on(m) and not self._get_hold(m) and self.raid is None:
                    return
                r.late += dt * there * bool(r.pods)
                if r.late > storming_patience():
                    r.you = False
                    self.say(r.lead, "We can't hang about here, Captain. Going in without you.")
                    r.men, r.mine = [e for e in r.men if e[1] not in r.mine], []
                there = False
            if there:
                if m.shield > m.spec["shield"] * 0.05 and not r.you:
                    return self.recall_marines("Her shields are back up. We can't get hold. Coming home.")
                r.state, k = "breach", max(0.0, min(1.0, m.hull / m.spec["hull"]))
                r.left = (BREACH[0] + (BREACH[1] - BREACH[0]) * k) * self.u.cutting()
                self.say(r.lead, f"We've got hold. Cutting in: {r.left:.0f} seconds.")
                self.events.append(("raid", "breach", m.id))
            return
        if r.you and r.state == "fight":
            m.shield = 0.0
            return self._storming(r, m)
        r.pods = [m.ship.at] * len(r.pods)
        m.shield = 0.0
        if r.joining and self._arrives(r, m):
            return
        r.left -= dt
        r.said += dt
        if r.state == "breach":
            if r.left <= 0:
                r.state, r.left, r.said = "fight", ROUND, 0.0
                self.say(r.lead, "We're through. Going in.")
                self.events.append(("raid", "fight", m.id))
                if r.you:
                    self.events.append(("storm", m.id))
            return
        self._din(r, dt)
        while r.left <= 0 and r.men and r.foes:
            r.left += ROUND
            self._falls(r)
        if not r.foes:
            return self._taken(r, m)
        if not r.men:
            if r.left > 0:  # (whoever's last may still be on the radio)
                return
            self.raid = None
            self.say("Radio", f"Nothing more from the {ds.called(m.kind)}. The marines are gone.")
            self.events.append(("raid", "lost", m.id))
            return
        if r.said > 14:
            r.said = 0.0
            k = self.odds(r)
            lines = LINES["well" if k > 0.62 else "even" if k > 0.42 else "badly"]
            self.say(r.lead, self.rng.choice(lines).format(a=len(r.men), b=len(r.foes)))
            if k <= 0.42 and not r.asked and not r.joining:
                r.asked = True
                self.say(r.lead, "If you've a gun and a pod to spare, Captain, now's the time.")
                self.events.append(("help", r.id))

    def _din(self, r, dt):
        """What's to be heard, and seen, of it through her hull: ("din", id, "shots" or "blast") among the events."""
        r.din -= dt
        if r.din <= 0:
            loud = self.rng.random() < 0.22
            r.din = self.rng.uniform(0.7, 2.4)
            self.events.append(("din", r.id, "blast" if loud else "shots"))

    def odds(self, r=None):
        """How likely the next to fall is one of theirs."""
        r = r or self.raid
        a = sum(strength(h) for _, h, _ in r.men)
        return a / max(1, a + sum(r.foes) + HOME)

    def _killed(self, c, h):
        """A marine of yours dies, for good: some get a call for help out first."""
        if self.rng.random() < CALLS:
            self.say(h.name, self.rng.choice(CRIES))
            self.events.append(("cry", h.name))
        c.crew[:] = [o for o in c.crew if o is not h]
        for o in c.crew:
            o.mood = max(0.0, o.mood + LOSS)
        self.events.append(("killed", h.name, c.id))

    def _falls(self, r):
        """They shoot till somebody's down."""
        rng = self.rng
        while True:
            yours = rng.random() < self.odds(r)
            level = rng.choice(r.men)[1].level if yours else rng.choice(r.foes)
            if rng.random() > HIT[0] + HIT[1] * (level - 1):
                continue
            if yours:
                r.foes[0] -= 1
                if r.foes[0] <= 0:
                    r.foes.pop(0)
                    return
            else:
                r.men[0][2] -= 1
                if r.men[0][2] <= 0:
                    c, h, _ = r.men.pop(0)
                    self._killed(c, h)
                    if h.name == r.lead and r.men:
                        r.lead = r.men[0][1].name
                    return

    def _taken(self, r, m):
        """She's yours."""
        u, self.raid = self.u, None
        for c in {id(e[0]): e[0] for e in r.men}.values():
            u.learn(c, "marine", 25.0 + 160.0 * r.was[1] / max(4, r.was[0]))
        self.say(r.lead if r.men else "Radio",
                 f"She's ours, Captain. {len(r.men)} of {r.was[0]} of us left standing." if r.men else
                 "She's yours, Captain. There's nobody else left to say so.")
        if m.fort:
            p = u.places[m.fort]
            self.movers.pop(m.id)
            self.target = None if self.target == m.id else self.target
            u.seize(p)
            self.events.append(("seized", p.name, p.id))
            return
        m.ship.assist, m.out = True, 0.0
        self.abandon(m, quiet=True)
        self.claim(m, anywhere=True)


__all__ = ["DARK", "DUES", "GARRISON", "REACH", "ROUND", "Raid", "Raids"]
