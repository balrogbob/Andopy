"""What a ship's radar makes of all that's round it, for procibattle.skirmish. Standard library only.

    for c in sc.contacts():                 # nearest first
        c.stand, c.name, c.at, c.far        # "foe", "ally", "neutral", "yours", "friend" (somebody who plays with
                                            # you) or "object"; metres from you
    sc.radar_reach()                        # how far it sees by itself, metres
    sc.ping()                               # a scan's done: for a minute it sees everything in the system within PING

A foe is whoever would shoot at you; an ally one of a people you've an alliance with. Neutral is somebody else's armed
ship. What won't hurt anybody is an object: traders, miners and tenders, wrecks, cargo, empty ships, stations and gates
that aren't an enemy's, an ally's or yours. Mixed into skirmish.Scene as Radar."""
from dataclasses import dataclass

from . import deepspace as ds

RANGE = 20000.0  # by itself, with the scanner a ship comes with
SUIT = 3000.0  # what a helmet makes out
PING = 250000.0  # what a scan reaches
MINUTE = 60.0  # how long what it found is shown
PEACEFUL = ("trade", "mine", "salvage")
STANDS = ("foe", "ally", "neutral", "yours", "friend", "object")


@dataclass
class Contact:
    id: int  # the mover's, or 0
    what: str  # "ship", "drone", "missile", "wreck", "cargo", "person", "station" or "gate"
    kind: str
    name: str
    side: str
    stand: str
    at: tuple  # from you, along the chart's axes
    far: float
    long: float = 0.0


class Radar:
    """For Scene."""
    pinged = 0.0  # seconds still that a scan's finds are shown

    def radar_reach(self):
        return SUIT if self.suited else RANGE * (1 + 0.6 * self.u.ship.step("scanner"))

    def ping(self):
        self.pinged = MINUTE

    def _radar_step(self, dt):
        self.pinged = max(0.0, self.pinged - dt)

    def stands(self, side, armed=True):
        """What a people's ship or station is to you."""
        u = self.u
        if side == "you":
            return "yours"
        if side and u.hostile("you", side):
            return "foe"
        if side and u.realm and side in u.realm["allies"]:
            return "ally"
        return "neutral" if armed and side else "object"

    def stand_of(self, m):
        """What a mover is to you."""
        if m.side == "you":
            return "friend" if m.friend else "yours"
        if m.empty:
            return "object"
        if self._foe(m):
            return "foe"
        a = self.u.agents.get(m.agent)
        return self.stands(m.side, m.armed and m.name != "Tender" and not (a and a.job in PEACEFUL))

    def contacts(self):
        """Everything it shows: [Contact], nearest first."""
        u, out = self.u, []
        near = self.radar_reach()
        far = max(near, PING if self.pinged > 0 and not self.suited else 0.0)

        def add(i, what, kind, name, side, stand, at, long=0.0, reach=far):
            d = ds.size(at)
            if d <= reach:
                out.append(Contact(i, what, kind, name, side, stand, at, d, long))

        here, forts = set(), set()
        for m in self.movers.values():
            here.add(m.agent)
            if m.fort:
                forts.add(m.fort)
            at = self.rel(m.ship.at)
            if m.side != "you" and self.unseen(m.id, ds.size(at)):
                continue
            what = "station" if m.fort else "drone" if m.host >= 0 else "ship"
            always = m.side == "you" and m.host < 0 or m.id == self.target
            add(m.id, what, m.kind, m.name, m.side, self.stand_of(m), at, m.long, 1.0e9 if always else far)
        for s in self.shots:
            if s.aim == 0:
                add(0, "missile", "missile", "Missile", s.side, "foe", s.at, 6.0, near)
        for h in self.hulks:
            add(0, "wreck", h.kind, f"Wreck, {ds.called(h.kind)}", "", "object", self.rel(h.at), h.long)
        for p in self.pods:
            add(0, "cargo", p.good, "Cargo", "", "object", self.rel(p.at), 3.0, near)
        for p in self.floats:
            what = "person" if p.kind == "suit" else "cargo"
            add(0, what, p.kind, "Somebody adrift" if p.kind == "suit" else "Escape pod", "", "object",
                self.rel(p.at), 2.0, near)
        for p in u.spots():
            if p.id not in forts and (p.dock or p.kind == "gate"):
                add(0, "station" if p.dock else "gate", p.kind, p.name, p.owner, self.stands(p.owner, False),
                    self.rel(p.at), 500.0)
        if far > near:  # (those too far off for you to see, on their way somewhere)
            for d, a in u.about(self.ship.at, far):
                if a.id not in here and a.id not in u.live and (a.to or not u.places[a.here].dock):
                    add(0, "ship", a.kind, a.name, a.faction, self.stands(a.faction, a.job not in PEACEFUL),
                        self.rel(u.where(a)), ds.spec_of(a.kind)["long"])
        return sorted(out, key=lambda c: c.far)


__all__ = ["Contact", "MINUTE", "PING", "RANGE", "Radar", "STANDS"]
