"""Hands on the people and creatures of a space game, in a headset (andopy_gui.handson, procibattle.touching):
Voyage.reach is a Reach. A hand on somebody has them turn round, or run, or worse; a squeeze takes hold: small
creatures are picked up and thrown, and anybody else is held by whatever part is nearest."""
import math

import numpy as np

from andopy_gui import handson
from procibattle.deepspace import add, unit

TOUCHED = ("Yes?", "Oh! You startled me.", "Can I help you?", "Hm? What is it?", "You've cold hands.", "Do I know you?")
HELD = ("Let go, please.", "Hey! Hands off.", "All right, all right. I'm coming.", "Is this really necessary?",
        "I can walk by myself, thank you.")
SLAPPED = ("Ow! What was that for?", "Do that again and I'll call the watch.", "Do you mind?")
CREW = ("Captain?", "Yes, Captain?", "Something wrong, Captain?")
SLAP = 2.6                                               # m/s: more than that isn't a tap


class Reach:
    def __init__(self, game):
        self.game, self.hands, self.where, self.W, self.said = game, handson.Hands(), None, np.eye(4), -9.0

    def _place(self):
        """(the headset's stage, the Outland or Deck you're in), or (None, None)."""
        g = self.game
        s = g.climb._stage
        if not handson.allowed(g.takes_hold) or s is None or g.state != "play":
            return None, None
        if g.mode == "foot":
            L = g.land
            return (s, L) if L is not None and L.mech is None and not L.riding and g.pic.on is not None else (None, None)
        there = g.mode in ("deck", "aboard", "raid") and g.seat is None and g.stuff.seen is not None
        return (s, g.deck) if there and g.deck is not None and hasattr(g.deck, "drag") else (None, None)

    def _beings(self, L):
        if self.game.mode != "foot":
            out = []
            for f in L.folk:
                if math.dist(f.at, L.at) < 3.0 and getattr(f, "down", -1) < 0:
                    x, z = f.at
                    out.append(handson.Being(f, np.array((x, f.y, z), float), (x, f.y + 0.2, z),
                                             (x, f.y + (1.05 if f.clip == "sit" else 1.55), z), 0.2))
            return out
        out = []
        for m in L.mobs.values():
            if m.kind == "mech" or m.friend or m.mode == "down" or m is L.mount or \
                    math.dist(m.p, L.p) > 3.0 + m.size + m.lift:
                continue
            up = unit(m.p)
            p = add(m.p, up, m.lift)
            if m.kind == "beast":                        # (long, and off the ground)
                q, n = add(p, up, m.size * 0.55), m.size * 0.4
                a, b, r = add(q, m.way, -n), add(q, m.way, n), m.size * 0.26
            else:
                a, b, r = add(p, up, 0.2), add(p, up, 1.55), 0.2
            how = L.can_hold(m)
            out.append(handson.Being(m, np.asarray(m.p, float), a, b, r, bool(how), how == "carry"))
        return out

    def _skip(self, s):
        """Hands that have something else to do, or something nearer."""
        g, out = self.game, set()
        c, w = g.climb.climber, g.stuff.world if g.mode != "foot" else None
        for i, h in enumerate(s.hands):
            if s.world.armed == i or g.kit.holds(i) or c is not None and c.holds[i] is not None or \
                    w is not None and g.stuff.takes(h):
                out.add(i)
        return out

    def step(self, dt):
        """Each frame, once everybody has moved, before what else hands take."""
        s, L = self._place()
        if L is None or L is not self.where:
            self.close()
            self.where = L
        if L is None or dt <= 0:
            return
        kit, origin = self.game.kit, np.asarray(s.world.origin, float)
        W = np.eye(4)
        W[:3, 3] = kit._there(origin[:3, 3])
        W[:3, :3] = np.stack([kit._there(origin[:3, 3] + origin[:3, k]) - W[:3, 3] for k in range(3)], 1)
        self.W, hands = W, self.hands
        for i in (0, 1):                                 # (whoever has pulled loose)
            who = hands.held[i]
            if who is not None and who.grip is None:
                hands.drop(who)
                s.hands[i].buzz(0.7, 0.05)
        for e in hands.step(s, W, self._beings(L), dt, self._skip(s)):
            if e.kind == "touch":
                self._touched(L, e)
            elif e.kind == "take":
                if L.hold(e.who):
                    self._says(e.who, CREW if getattr(e.who, "hand", 0) else HELD)
                else:
                    hands.drop(e.who)
            else:
                L.let(e.who, tuple(map(float, e.speed)))
        for i in (0, 1):
            if hands.held[i] is not None:
                L.drag(hands.held[i], tuple(map(float, hands.foot(i))))

    def _touched(self, L, e):
        g, who = self.game, e.who
        got = L.touch(who)
        hard = float(np.linalg.norm(g.climb._stage.hands[e.side].speed)) > SLAP      # (the hand's own: not a walk's)
        if got == "likes":
            g.sound("growl", 0.18, 1.7, at=g.ashore(who))
        elif got == "turns":
            if hard:
                g.sound("blunt_hit", 0.3, 1.3)
            self._says(who, SLAPPED if hard else CREW if getattr(who, "hand", 0) else TOUCHED)

    def _says(self, who, lines):
        g = self.game
        if g.t - self.said < 3.0 or not who.name or g.mode == "raid" or getattr(who, "kind", "folk") == "beast" or \
                getattr(who, "species", None) is not None:
            return
        self.said = g.t
        if g.mode == "foot":
            g.facing = who.id                            # (so it comes from them)
        g.said(who.name.split(",")[0], lines[(who.seed + int(g.t)) % len(lines)])

    def takes(self, hand):
        """Whether a squeeze of that hand is on somebody."""
        return self.where is not None and (self.hands.held[hand.side] or self.hands.near[hand.side]) is not None

    def hand(self, side):
        """Where a hand that holds somebody is to be seen, as Stuff.hand()."""
        s = self.game.climb._stage
        m = self.hands.at(side, s, self.W) if s is not None and self.where is not None else None
        return (m, True) if m is not None else None

    def close(self):
        if self.where is not None:
            for who in self.hands.held:
                if who is not None:
                    self.where.let(who)
        self.hands.close()
        self.where = None


__all__ = ["Reach"]
