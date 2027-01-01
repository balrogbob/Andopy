"""The hub's bag in the space game (andopy_gui.carried), on your own feet: what you brought along is in your holsters in
a headset, and on F3 without one. Voyage.bag is a Bag. What's fired is worked out in the picture's places, which move
with you: what's in the air is moved along with them."""

import numpy as np

from andopy_gui import carried, scene
from procibattle import outland as O

FOE = 60.0                                               # an ordinary foe's health, in what your own guns do


class _Eyes:
    """What the picture's seen through between two distances, for whoever wants a scene.Camera."""

    def __init__(self, look, near, far):
        self.look, self.near, self.far, self.position = look, near, far, np.zeros(3, np.float32)

    def view_matrix(self):
        return np.asarray(self.look.view, np.float32)

    def projection_matrix(self, aspect):
        return np.asarray(self.look.projection(self.near, self.far), np.float32)


class _Light:
    """As much of a procgen's lights as carried.Arms asks for."""

    def __init__(self, way, colour, much):
        self.sun_dir, self.ambient = -np.asarray(way, float), np.full(3, 0.10 + 0.45 * much)
        self.sun = np.asarray(colour, float) * 0.9 * much


class Bag:
    """One for a Voyage."""

    def __init__(self, game):
        self.game = game
        self.arms = carried.Arms(game.gl, self._shot, foe=FOE, burst=self._burst)
        self.place = None                                # (whose place it is, the matrix from the picture's to its own)

    def who(self):
        """The rules of where you are, if it's somewhere to fight on foot; else None."""
        g = self.game
        if g.mode == "foot":
            L = g.land
            return None if L is None or L.mech is not None or L.riding or L.mount is not None else L
        return g.deck if g.mode == "raid" else None

    @property
    def out(self):
        """The one that's in your hand, or None."""
        return self.arms.out if carried.active() and self.who() is not None else None

    @property
    def busy(self):
        """Whether it's just been used."""
        return self.out is not None and self.arms.kick > 0.0

    def away(self):
        self.arms.away()

    # ------------------------------------------------------------------ each frame
    def step(self, dt, firing):
        """While you're on your feet, after the game's own hands."""
        g, a, who = self.game, self.arms, self.who()
        now = self._place() if carried.active() and who is not None else None
        if now is None:
            return
        a.idle = bool(g.building or g.acts.get("dig") or g.climb.held)
        if g.view == "eyes":
            a.apart = None
        if self.place is None or self.place[0] is not who:
            a.bolts, a.flashes = [], []
        else:
            a.moved(np.linalg.inv(now) @ self.place[1])
        self.place = who, now
        up = np.asarray(who.up if g.mode == "foot" else (0.0, 1.0, 0.0), float)
        a.up = self._seen(up)
        eye = (np.linalg.inv(now) @ (*who.eye(), 1.0))[:3]
        a.step(dt, eye, self._seen(who.aim()), firing)
        it = a.out
        if it is not None and g.kit.belt is not None:    # (the game's own is in its holster, and stays there)
            g.kit.hand = ""
        if it is not None and a.kick >= 1.0 and it["speed"] > 0 and not it["blast"]:
            who.heard()

    def _place(self):
        """The matrix from the picture's places, as it was last drawn, to the rules'; None if it wasn't yet."""
        g, now = self.game, np.eye(4)
        if g.mode == "raid":
            return None if g.stuff.seen is None else np.linalg.inv(g.stuff.seen[1])
        if g.pic.on is None:
            return None
        turn, eye, scale = g.pic.on
        now[:3, :3], now[:3, 3] = np.asarray(turn, float)[:3, :3].T / scale, eye
        return now

    def _seen(self, v):
        """A way in the rules' axes, in the picture's."""
        v = self.place[1][:3, :3].T @ np.asarray(v, float)
        return v / max(1e-9, float(np.linalg.norm(v)))

    def _in(self, at, way=None):
        m = self.place[1]
        p = tuple(map(float, m[:3, :3] @ np.asarray(at, float) + m[:3, 3]))
        if way is None:
            return p
        w = m[:3, :3] @ np.asarray(way, float)
        return p, tuple(map(float, w / np.linalg.norm(w)))

    def _shot(self, at, way, far, harm):
        who = self.who()
        if who is None or self.place is None or who is not self.place[0]:
            return None
        return who.bolt(*self._in(at, way), far, harm)

    def _burst(self, at, reach, harm):
        who, p = self.who(), self._in(at)
        if who is None:
            return
        if self.game.mode == "foot":
            who.events.append(("boom", p, reach, "grenade"))
            who.burst(p, harm * 0.55, reach, "you", 0)
        else:
            who.burst(p, harm, reach)

    # ------------------------------------------------------------------ to see
    def grip(self, view):
        """(where it's drawn, a matrix in the picture; how it's held: "rifle", "pistol" or "knife"; which hand has it),
        or None if there's none in your hand."""
        it = self.out
        got = self.arms.held(view) if it is not None else None
        if got is None:
            return None
        kind = "knife" if it["speed"] <= 0 else "rifle" if carried.is_long(it) else "pistol"
        return got[0], kind, self.arms.side if scene.through is not None else 1

    def shown(self, got, M):
        """Yourself, seen from outside: got from Picture.person, standing at M. It's in your hand there."""
        if got is not None and self.out is not None:
            self.arms.apart = M @ np.asarray(got[0].made.hand(got[1], "r"), float)

    def draw(self, look, near, far, dim=None):
        """Into the picture's nearest part, before what glows. dim: how light it is in a room."""
        if not carried.active() or self.who() is None:
            return
        light = dim
        if light is None:
            up = self.arms.up
            light = _Light(look.sun, look.colour, max(0.05, min(1.0, 0.35 + 3.0 * float(np.dot(up, look.sun)))))
        self.arms.draw(_Eyes(look, near, far), look.frame, light, over=False)

    def name(self):
        """What's in your hand, in words: this, or the game's own."""
        g = self.game
        if self.out is not None:
            return self.out["name"]
        return O.foot(g.u)["gun"].capitalize() if g.kit.armed else g.kit.hand.capitalize()
