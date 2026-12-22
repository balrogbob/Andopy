"""A companion that keeps at your heel: a dog, a cat, a parrot (procibattle's pets kit) or a young dinosaur
(its dinosaurs kit), or any model with walk and run clips.

    from andopy_gui import companion
    dog = companion.Companion("pets/pet", "terrier", name="Pip", pos=hero_pos)
    # each frame
    for event, what in dog.step(dt, hero_pos, move=walk, foes=foes, water=water):
        if event == "bite":             # what: the foe (an entry of foes) it bit
            what["hp"] -= dog.damage
        else:                           # event "sound": what is (foley name, pitch)
            procgen.play(what[0], pitch=what[1], at=dog.pos, camera=cam)
    dog.draw(r)

It walks when you're near and runs when you're off, sits down when you stand about and then lies down, and
scratches, sniffs or wags between times. Dogs go for foes near you; cats, birds and the rest stay out of it.
Four-legged ones swim where the water is deep. pat() makes it happy. If it's left far behind, or stuck, it
turns up beside you.

move(pos, step) -> pos moves it through the game's world (its walls and its ground); water(pos) -> the
water's level there, or None where it can stand. foes are dicts with "pos" and "hp".
"""
import math
import random

import numpy as np

from andopy_gui import procgen

FAR = 32.0          # metres: further behind than this, it turns up beside you
GUARD = 9.0         # metres from you: foes a dog goes for
BITE = 1.3          # seconds between bites
FIDGETS = ("scratch", "sniff", "wag", "play")


def heading(v):
    return math.degrees(math.atan2(v[0], v[2]))


class Companion:
    def __init__(self, asset, variant, seed=1, name="", pos=(0.0, 0.0, 0.0), size=1.0, rng=None, rig=None, **params):
        self.rig = rig or procgen.Rig(procgen.build(asset, variant, seed=seed, **params))
        meta = self.rig.model.meta
        pet = meta.get("pet", {})
        self.name, self.variant, self.size = name or variant, variant, size
        self.group = pet.get("group", "beast")
        self.follow = pet.get("follow", 0.6 * max(meta.get("footprint", (1.0, 2.0)))) * size + 0.4
        self.paces = (max(0.05, meta.get("walk_speed", 1.0) * size), max(0.1, meta.get("run_speed", 3.0) * size))
        self.sounds = pet.get("sounds") or meta.get("voice", {})
        self.damage = {"large": 5, "medium": 4}.get(pet.get("size"), 2) if self.group == "dog" else 0
        self.pos = np.array(pos, float)
        self.yaw, self.speed, self.clip, self.t = 0.0, 0.0, "idle", 0.0
        self.rest = self.act_left = self.cool = self.stuck = 0.0
        self.act, self.prey, self.swimming, self.staying = None, None, False, False
        self.rng = rng or random.Random(seed)

    @property
    def clips(self):
        return self.rig.clips

    def call(self, what):
        """The ("sound", (name, pitch)) event of one of its sounds (alert, attack, hurt, happy), as a list."""
        got = self.sounds.get(what) or self.sounds.get("alert")
        return [("sound", tuple(got))] if got else []

    def play(self, clip, seconds):
        """Does a clip for a while (if it has it), unless it's needed at your heel."""
        if clip in self.clips:
            self.act, self.act_left, self.t = clip, seconds, 0.0

    def pat(self):
        """You make a fuss of it: a happy wag (or its nearest thing), and its happy sound."""
        self.rest = 0.0
        self.play(next((c for c in ("wag", "play", "hide", "eat") if c in self.clips), "idle"), 2.0)
        return self.call("happy")

    def place(self, pos, yaw=None):
        """Puts it somewhere at once: beside you through a door, or on a new map."""
        self.pos = np.array(pos, float)
        self.prey, self.stuck, self.act = None, 0.0, None
        if yaw is not None:
            self.yaw = yaw

    def _prey(self, leader, foes):
        if self.group != "dog":
            return None
        near = [(math.hypot(f["pos"][0] - leader[0], f["pos"][2] - leader[2]), k) for k, f in enumerate(foes)
                if f["hp"] > 0]
        d, k = min(near, default=(GUARD, None))
        return foes[k] if k is not None and d < GUARD else None

    def step(self, dt, leader, move=None, foes=(), water=None):
        """Moves it along; returns what happened: [("sound", (name, pitch)), ("bite", foe)]."""
        events = []
        self.cool -= dt
        leader = np.asarray(leader, float)
        prey = None if self.staying else self._prey(leader, foes)
        if prey is not None and prey is not self.prey:
            events += self.call("alert")
        self.prey = prey
        goal = np.asarray(prey["pos"], float) if prey else leader
        v = (goal - self.pos) * (1.0, 0.0, 1.0)
        d = float(math.hypot(v[0], v[2]))
        if not self.staying and math.hypot(*(leader - self.pos)[[0, 2]]) > FAR:
            self._turn_up(leader, move)
            return events
        stop = 1.0 if prey else self.follow
        # it sets off a little later than it stops, so it doesn't shuffle on the spot
        going = not self.staying and d > (stop if self.speed > 0 or prey else stop + 0.8)
        if going:
            want = 7.6 if prey else min(8.5, 1.6 + 2.2 * (d - stop))
            self.speed += max(-30 * dt, min(14 * dt, want - self.speed))
            step = v / d * min(self.speed * dt, d - stop * 0.9)
            was = self.pos.copy()
            self.pos = np.asarray(move(self.pos.copy(), step) if move else self.pos + step, float)
            made = math.hypot(self.pos[0] - was[0], self.pos[2] - was[2])
            self.stuck = self.stuck + dt if made < 0.3 * math.hypot(step[0], step[2]) else 0.0
            self.yaw += max(-540 * dt, min(540 * dt, (heading(v) - self.yaw + 180) % 360 - 180))
            self.rest, self.act = 0.0, None
            if self.stuck > 2.5 and not prey:
                self._turn_up(leader, move)
                return events
        else:
            self.speed, self.stuck = 0.0, 0.0
            self.rest += dt
            if prey:
                self.rest = 0.0
                self.yaw = heading(v) if d > 1e-3 else self.yaw
                if self.cool <= 0:
                    self.cool = BITE
                    self.play("attack", self.rig.clip_length("attack"))
                    events += self.call("attack") + [("bite", prey)]
        level = water(self.pos) if water else None
        self.swimming = level is not None and self.group != "bird"
        if level is not None:
            self.pos[1] = level
        self._animate(dt)
        return events

    def _turn_up(self, leader, move):
        a = self.rng.uniform(0, math.tau)
        side = np.array([math.sin(a), 0.0, math.cos(a)]) * self.follow
        self.place(move(leader.copy(), side) if move else leader + side)

    def _animate(self, dt):
        clips = self.clips
        rate = 1.0
        if self.act is not None:
            self.act_left -= dt
            if self.act_left <= 0:
                self.act = None
        if self.swimming and "swim" in clips:
            clip = "swim"
        elif self.act is not None:
            clip = self.act
        elif self.speed > 0:
            clip = "run" if self.speed > 2.2 and "run" in clips else "walk"
            rate = max(0.8, min(2.4, self.speed / self.paces[clip == "run"]))
        elif self.rest > 14 and "lie" in clips:
            clip = "lie"
        elif self.rest > 3 and "sit" in clips:
            clip = "sit"
        else:
            clip = "idle"
        if clip == "sit" and self.rng.random() < dt * 0.12:
            self.play(self.rng.choice([c for c in FIDGETS if c in clips] or ["idle"]), self.rng.uniform(1.2, 2.4))
        if clip != self.clip:
            self.clip, self.t = clip, 0.0
        self.t += dt * rate

    def matrix(self):
        return procgen.yaw_matrix(*self.pos, self.yaw, self.size)

    def draw(self, r, tint=(1, 1, 1, 1)):
        self.rig.draw(r, self.matrix(), clip=self.clip, time=self.t, tint=tint)
