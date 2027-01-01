"""Hands on the people and creatures of a Game Maker level, in a headset (andopy_gui.handson), where the level supports
it (environment "touch") and the player has chosen it. game.things.grasp is a Grasp.

A hand on somebody has them turn round; it wakes a foe. A squeeze takes hold: they come along a slow step at a time,
do nothing else meanwhile, and pull free before long. Small creatures are picked up, and thrown when they're let go of:
they land on their feet. A squeeze that's over at once is USE, as it is without this. Children are never held, and what
a friend's device moves (company.Company) is only touched. A project's script hears of it: Behaviour.handled(what, by).
"""
import math

import numpy as np

from andopy_gui import handson

NEAR = 3.0                                               # m: how near somebody has to be to matter
SMALL, GIANT = 0.8, 2.6                                  # m high: up to that they're picked up; over that, not held
PULL, HARD, FALL = 1.1, 9.0, 9.8                         # m/s they come along; m/s one can be thrown; m/s2
LASTS = {"npc": 5.0, "animal": 4.0, "unit": 5.0, "enemy": 2.5}           # s till they're loose
TAP = 0.35                                               # s: a squeeze that's shorter is USE
TOUCHED = ("Yes?", "Oh! You startled me.", "Can I help you?", "Hm? What is it?", "Do I know you?")
HELD = ("Let go, please.", "Hey! Hands off.", "All right, all right. I'm coming.", "Is this really necessary?",
        "I can walk by myself, thank you.")


class Hold:
    """What a hand has of somebody."""

    def __init__(self, how, at):
        self.how, self.start = how, np.array(at, float)          # "carry" or "limb"; or, thrown, "flies"
        self.to, self.t, self.bite, self.vel = self.start.copy(), 0.0, 0.8, np.zeros(3)


def small_child(model):
    """Whether a model's somebody who isn't grown up."""
    kit, _, name = str((model or {}).get("asset", "")).partition("/")
    if kit != "characters":
        return False
    from procibattle import figure
    from procibattle.kits import characters
    kinds = characters.ARCHETYPES.get(name, {})
    who = model.get("variant") or next(iter(kinds), None)
    age = (model.get("params") or {}).get("age", "default")
    if who not in kinds:
        return age in figure.YOUNG
    return characters.age_of(name, who, int(model.get("seed", 0) or 0), age) in figure.YOUNG


class Grasp:
    def __init__(self, things):
        self.things, self.game, self.hands = things, things.game, handson.Hands()
        self._sizes, self._W, self._said, self.flying = {}, np.eye(4), -9.0, []

    def close(self):
        for e in {id(e): e for e in (*self.hands.held, *self.flying) if e is not None}.values():
            e.grip = None
        self.hands.close()
        self._sizes, self.flying = {}, []

    # ------------------------------------------------------------------ who's there
    def _size(self, e):
        """(how high, how long, how thick, whether they're small, never to be held), of somebody."""
        got = self._sizes.get(e)
        if got is None:
            points = self.things._model(e)[0]
            x, y, z = (float(v) for v in np.ptp(points, axis=0) * e.scale) if len(points) else (0.5, 1.7, 0.4)
            person = str((e.model or {}).get("asset", "")).startswith("characters/")
            thick = 0.2 * e.scale if person else max(0.08, min(0.5, min(x, z) / 2, y / 2))
            got = self._sizes[e] = y, 0.0 if person else z, thick, small_child(e.model)
        return got

    def how(self, e):
        """What a hand could do with them: "carry", "limb" or ""."""
        high, _, _, child = self._size(e)
        if child or e.puppet or not e.alive or e.kind not in LASTS or high > GIANT or getattr(e, "tank", False) or \
                self.game.level.weightless:
            return ""
        return "carry" if e.kind in ("animal", "enemy") and high <= SMALL else "limb"

    def _beings(self):
        g, out = self.game, []
        for e in g.entities:
            if e.kind not in LASTS or not e.alive or not e.visible or not e.model or g.player.distance(e) > NEAR or \
                    e.grip is not None and e.grip.how == "flies":
                continue
            high, long, r, _ = self._size(e)
            p, how = np.array(e.pos, float), self.how(e)
            if long > 1.3 * high or long > 4 * r:        # (on four feet)
                n, a = max(0.0, long / 2 - r), math.radians(e.yaw)
                way, up = np.array((math.sin(a), 0.0, math.cos(a))) * n, np.array((0.0, max(r, high * 0.6), 0.0))
                a, b = p + up - way, p + up + way
            else:
                a, b = p + (0.0, r, 0.0), p + (0.0, max(r + 0.01, high - r), 0.0)
            out.append(handson.Being(e, p, a, b, r, bool(how), how == "carry"))
        return out

    # ------------------------------------------------------------------ each frame
    def step(self, dt, eye):
        """Before the hands take anything else. eye: the player's."""
        g, world = self.game, self.things.world
        for e in list(self.flying):
            self._flies(e, dt)
        ok = handson.allowed(bool(g.level.spec["environment"].get("touch")))
        if not ok or world is None or world.hands is None or dt <= 0 or g.talking is not None or g.shop is not None \
                or not g.player.alive:
            self._empty()
            return
        stage, hands = world.hands.stage, self.hands
        W = self._W = np.eye(4)
        W[:3, :3], W[:3, 3] = np.asarray(stage.world.origin, float)[:3, :3], eye
        for i, e in enumerate(hands.held):               # (whoever has pulled loose, or is no more)
            if e is not None and (e.grip is None or not e.alive or e not in g.entities):
                e.grip = None
                hands.drop(e)
                stage.hands[i].buzz(0.7, 0.05)
        for e in hands.step(stage, W, self._beings(), dt, self._skip(stage)):
            if e.kind == "touch":
                self._touched(e.who)
            elif e.kind == "take":
                self._take(e.who)
            else:
                self._let(e.who, e.speed)
        for i, e in enumerate(hands.held):
            if e is not None and e.grip is not None:
                e.grip.to = np.array(hands.foot(i), float)
        for e in {id(e): e for e in hands.held if e is not None and e.grip is not None}.values():
            self._along(e, dt)

    def _skip(self, stage):
        """Hands that have something else already."""
        climber, out = getattr(self.game.mode, "climber", None), set()
        for i, side in enumerate(self.things.world.hands.sides):
            if side.held is not None or stage.world.armed == i or climber is not None and climber.holds[i] is not None \
                    or self.things.leaves is not None and self.things.leaves.holding(i) is not None:
                out.add(i)
        return out

    def _empty(self):
        for e in {id(e): e for e in self.hands.held if e is not None}.values():
            self._let(e, np.zeros(3), False)
        self.hands.close()

    def has(self, i):
        """Whether that hand has hold of somebody, or would with a squeeze."""
        return self.hands.held[i] is not None or self.hands.near[i] is not None

    def after(self):
        """Hands that hold somebody are drawn on them."""
        world = self.things.world
        if world is None or world.hands is None:
            return
        for i, side in enumerate(world.hands.sides):
            m = self.hands.at(i, world.hands.stage, self._W) if self.hands.held[i] is not None else None
            if m is not None:
                side.hand.at = m

    # ------------------------------------------------------------------ what comes of it
    def _tell(self, e, what):
        with self.game.company.acting(e):
            self.game._safe(e.handled, what, self.game.player)

    def _touched(self, e):
        if e.kind == "npc":
            e.face(self.game.player)
            e.talked_t = 0.0
            self._says(e, TOUCHED)
        elif e.kind == "enemy":
            if e.puppet:                                 # (it's the host's: a blow of nothing wakes it)
                self.game.company.hit(e, 0.001)
            else:
                e.wake()
        elif e.kind == "animal" and not e.puppet:
            e.goal, e.wait, e.clip = None, max(e.wait, 2.0), "idle"
        self._tell(e, "touch")

    def _take(self, e):
        if e in self.flying:
            self.flying.remove(e)
        e.grip = Hold(self.how(e), e.pos)
        if hasattr(e, "blow"):
            e.blow = None
        if e.kind == "enemy":
            e.wake()
        self._tell(e, "take")

    def _let(self, e, speed, used=True):
        h, e.grip = e.grip, None
        if h is None or not e.alive:
            return
        short = h.t < TAP and float(np.linalg.norm(h.to - h.start)) < 0.15
        if h.how == "carry" and not short:
            n = float(np.linalg.norm(speed))
            h.how, h.vel = "flies", np.asarray(speed, float) * (min(1.0, HARD / n) if n > 0 else 0.0)
            e.grip = h
            self.flying.append(e)
        else:
            if h.how == "carry":
                e.pos = np.array(h.start, np.float32)
            self._free(e)
        if short and used and e.usable:
            with self.game.company.acting(e):
                self.game._safe(e.use, self.game.player)
        self._tell(e, "let")

    def _free(self, e):
        """They're their own again, where they are now."""
        e.grip = None
        if e.kind == "enemy":
            e.cool = max(e.cool, 0.8)
        elif e.kind == "animal":
            e.home, e.goal, e.wait = e.pos.copy(), None, 1.5
        elif e.kind == "npc":
            with self.game.company.acting(e):            # (so friends see them there as well)
                e.led = [round(float(v), 3) for v in (*e.pos, e.yaw)]

    def _says(self, e, lines):
        g = self.game
        if g.time - self._said > 3.0:
            self._said = g.time
            g.say(f"{e.name}: {lines[(sum(map(ord, e.name)) + int(g.time)) % len(lines)]}", 2.5)

    def _along(self, e, dt):
        """Somebody in a hand."""
        g, h = self.game, e.grip
        h.t += dt
        if h.how == "carry":
            e.pos, e.clip = np.array(h.to, np.float32), "idle" if e.kind == "animal" else "run"
            h.bite -= dt
            if e.kind == "enemy" and h.bite <= 0:
                h.bite = 1.4
                e.sound("attack")
                g.player.hurt(e.roll_damage() * 0.5, e)
            return
        v = h.to - e.pos
        v[1] = 0.0
        far, e.clip = float(np.linalg.norm(v)), "idle"
        if far > 0.2:
            was = e.pos
            e.pos = g.level.walk(e.pos, (v / far * min(far, PULL * dt)).astype(np.float32))
            if float(np.linalg.norm(e.pos - was)) > PULL * dt * 0.3:
                e.clip = "walk"
        e.face(g.player)
        if e.kind == "npc":
            e.talked_t = 0.0
            if h.t - dt < TAP <= h.t:
                self._says(e, HELD)
        if h.t > LASTS[e.kind]:
            self._free(e)                                # (step sees that, and opens the hand)
            self._tell(e, "loose")

    def _flies(self, e, dt):
        h, lv = e.grip, self.game.level
        if h is None or not e.alive or e not in self.game.entities:
            self.flying.remove(e)
            e.grip = None
            return
        h.t += dt
        h.vel[1] -= FALL * dt
        p, world = np.array(e.pos, float), self.things.world
        by, up = h.vel * dt, np.array((0.0, 0.15, 0.0))
        if world is not None:
            far = float(np.linalg.norm(by[[0, 2]]))
            if far > 1e-6 and world.ray(p + up, by * (1, 0, 1) / far, far + 0.25, 1) is not None:
                h.vel[[0, 2]] = by[[0, 2]] = 0.0         # (off the wall, and down)
        q = p + by
        on = lv.floor(q.astype(np.float32), radius=1.5)
        under = world.ray(p + up, -np.array((0.0, 1.0, 0.0)), max(0.2, 0.2 - by[1]), 1) if world is not None else None
        e.pos, e.clip = q.astype(np.float32), "run"
        if on is not None and q[1] <= on[1] or under is not None and h.vel[1] <= 0 or h.t > 6.0:
            e.pos = on if on is not None else np.array(h.start, np.float32)
            self.flying.remove(e)
            self._free(e)


__all__ = ["Grasp", "Hold", "small_child"]
