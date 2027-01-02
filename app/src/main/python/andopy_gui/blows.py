"""Blows that land where the blade does, in a headset (andopy_gui.vr): swords, axes and fists hit what they're swung
through, harder the faster they go; they have weight, so that a heavy one comes after the hand; and held across, they
stop what's coming.

    b = blows.of(view)                         # None without a headset, or if the player would rather press a button
    if b is not None and melee:
        b.hold(hands, weight=1.0, rate=1.6)    # each frame: the procgen.Viewmodel in the hand, how heavy, blows a second
        for foe, place, power in b.hits((foe, foe.pos, radius, height) for foe in foes):
            foe.hp -= damage * power           # from 0.25 or so for a tap to 1.5; place: where, in the game's world
        dug = b.digs(solid)                    # what of the world it ran into: (place, way, power), or None
    ...
    what = b.guard(foe.pos + (0, 1.2, 0))      # as a blow of theirs lands: "parry", "block" or None
    damage *= blows.LEFT[what]                 # what still gets through
    what = b.stops(was, now)                   # a shot of theirs, each frame: where it was, and is

A blade that's held across what's coming blocks it, and a fifth is left. One that goes up just then, or meets it with
a swing, parries: nothing's left, and it's for the game to have the foe reel (REELS seconds). What's struck slows the
blade. It stops a shot too, that it's in the way of; one that's met with a swing is for the game to send back. The
trigger is still a blow, for those who'd rather: the game's own, as without a headset.
"""
import math

import numpy as np

__all__ = ["LEFT", "REELS", "Blows", "of", "option", "wanted"]

LEFT = {None: 1.0, "block": 0.2, "parry": 0.0}
REELS = 1.4                                              # seconds that a parried foe's out of it
LEAST, FULL = 1.8, 5.0                                   # metres a second: what's a blow at all, and a whole one
MOST = 1.5                                               # how hard the fastest is
SLOW = 0.022                                             # seconds that a weapon of weight 1 comes after the hand
WEIGHTS = {"dagger": 0.3, "katana": 0.8, "sword": 1.0, "melee": 1.0, "energy_blade": 0.5, "baton": 0.5, "club": 1.2,
           "mace": 1.4, "axe": 1.4, "longsword": 1.4, "spear": 1.5, "pickaxe": 1.7, "battleaxe": 2.2, "greatsword": 2.2,
           "warhammer": 2.6, "fists": 0.0}


def wanted():
    """Whether the player's blows land where the blade does: so it is, unless they've said otherwise."""
    from andopy_gui import vr
    return vr.settings().get("blows") is not False


def option():
    """The same, to choose, in an ImGui window (vr.likes() has it)."""
    from andopy_gui import imgui, vr
    changed, on = imgui.checkbox("Swing, block and parry by hand", wanted())
    if changed:
        vr.keep(blows=on)


def _toward(was, now, share):
    """A turn, that share of the way from one to the other: 3x3 matrices."""
    m = was + (now - was) * share
    x = m[:, 0] / max(1e-9, float(np.linalg.norm(m[:, 0])))
    y = m[:, 1] - x * float(x @ m[:, 1])
    y /= max(1e-9, float(np.linalg.norm(y)))
    return np.stack([x, y, np.cross(x, y)], 1)


class Blows:
    """See the module's doc. A vr.Stage has one: stage.blows."""

    def __init__(self, stage):
        self.stage, self.on, self._asked = stage, False, False
        self.weight, self.rate = 1.0, 1.5
        self.ends = None                                 # where the blade begins and ends, in the hand's frame
        self.turn = None                                 # how the weapon's turned, after the hand
        self.raised = 0.0                                # how long it's been held across what's ahead
        self._line, self._was = None, None               # the blade in the player's room, now and a frame ago
        self._struck, self._stuck, self._fast, self._heavy, self._dt = {}, 9.0, 0.0, None, 0.01
        self._within = False                             # whether it's in the ground, or a wall (digs)

    # ------------------------------------------------------------------ for the game
    def hold(self, viewmodel=None, weight=None, rate=1.5, ends=None):
        """What's in the hand. ends: where its blade begins and ends in the hand's frame, -z ahead, for what isn't a
        Viewmodel."""
        if weight is None:
            weight = WEIGHTS.get(viewmodel.model.meta.get("variant"), 1.0) if viewmodel is not None else 1.0
        self.weight, self.rate, self._asked = float(weight), max(0.2, float(rate)), True
        if ends is not None:
            self.ends = tuple(np.asarray(p, float) for p in ends)

    def hits(self, foes):
        """What the blade went through since the last frame, hard enough: [(foe, place, power)]. foes: (foe, where it
        stands, how wide it is from its middle, how tall) each."""
        if self._line is None or self._was is None:
            return []
        t, k = np.linspace(0.0, 1.0, 7)[:, None, None], np.linspace(0.0, 1.0, 5)[None, :, None]
        now, was = (p[0] + (p[1] - p[0]) * t for p in (self._line, self._was))
        speeds = np.repeat(np.linalg.norm(now - was, axis=2) / self._dt, 5, axis=1).reshape(-1)
        room = (was + (now - was) * k).reshape(-1, 3)
        origin, time, out = self.stage.world.origin, self.stage.time, []
        world = room @ origin[:3, :3].T + origin[:3, 3]
        for foe, at, wide, tall in foes:
            d = world - np.asarray(at, float)
            up = d[:, 1] - np.clip(d[:, 1], 0.0, tall)
            far = d[:, 0] ** 2 + up ** 2 + d[:, 2] ** 2
            last, inside = self._struck.get(id(foe), (-9.0, False))
            i = int(far.argmin())
            if far[i] > (wide + 0.03) ** 2:
                if inside:
                    self._struck[id(foe)] = last, False
                continue
            fast = float(speeds[i])                      # (the blade's, not the hand's: it may have stopped)
            if inside or fast < LEAST or time - last < 0.2:
                continue
            fresh = min(1.0, 0.25 + 0.75 * (time - last) * self.rate)        # (tapping away does no more)
            self._struck[id(foe)] = time, True
            self._stuck = 0.0
            power = min(MOST, max(0.25, fast / FULL)) * fresh
            out.append((foe, world[i].astype(np.float32), power))
            self._buzz(0.4 + 0.4 * power, 0.05)
        if len(self._struck) > 64:
            self._struck = {k: v for k, v in self._struck.items() if time - v[0] < 5.0}
        return out

    def digs(self, solid):
        """The ground or a wall that the blade has just been swung into, hard enough: (where, which way it went, power),
        or None. solid(p): whether there's any at a place in the game's world. Once for each time it goes in."""
        if self._line is None or self._was is None:
            self._within = False
            return None
        origin = self.stage.world.origin
        out = np.linspace(1.0, 0.4, 5)[:, None]          # (from its end to its middle: a handle doesn't dig)
        was, now = (p[0] + (p[1] - p[0]) * out for p in (self._was, self._line))
        now_in = [bool(solid(origin[:3, :3] @ p + origin[:3, 3])) for p in now]
        if self._within or not any(now_in):
            self._within = any(now_in)
            return None
        self._within = True
        i = now_in.index(True)
        way = now[i] - was[i]
        far = float(np.linalg.norm(way))
        if far / self._dt < LEAST:
            return None
        for k in (0.25, 0.5, 0.75, 1.0):                 # (where it went in)
            at = origin[:3, :3] @ (was[i] + way * k) + origin[:3, 3]
            if solid(at):
                break
        time = self.stage.time
        last = self._struck.get("ground", (-9.0, False))[0]
        self._struck["ground"] = time, True
        power = min(MOST, far / self._dt / FULL) * min(1.0, 0.25 + 0.75 * (time - last) * self.rate)
        self.lands(0.4 + 0.4 * power)
        return at.astype(np.float32), (origin[:3, :3] @ way / far).astype(np.float32), power

    def guard(self, source):
        """A blow comes from there, in the game's world: whether the weapon's in its way: "parry", "block", None."""
        world = self.stage.world
        if self._line is None:
            return None
        to = (np.linalg.inv(world.origin) @ np.append(np.asarray(source, float), 1.0))[:3]
        if not self._across(to - self._chest()):
            return None
        return self._stopped("parry" if self.raised < 0.4 or self._fast > LEAST else "block")

    def stops(self, was, now, wide=0.18):
        """Something that's been shot went from was to now since the last frame, in the game's world, and wide is how
        near the blade it may pass: whether the blade stopped it: "parry" (with a swing), "block", None."""
        if self._line is None:
            return None
        to = np.linalg.inv(self.stage.world.origin)
        was, now = ((to @ np.append(np.asarray(p, float), 1.0))[:3] for p in (was, now))
        k = np.linspace(0.0, 1.0, 9)[:, None]
        before = self._line if self._was is None else self._was
        a, b = (before[i] + (self._line[i] - before[i]) * k for i in (0, 1))        # (the blade, moment by moment)
        p, along = was + (now - was) * k, b - a
        t = np.clip(((p - a) * along).sum(1) / np.maximum(1e-9, (along ** 2).sum(1)), 0.0, 1.0)[:, None]
        # (between one moment and the next it goes on: an eighth of the way, at the most half of it from either)
        slack = float(np.linalg.norm((now - was) - (self._line[1] - before[1]))) / 16.0
        if np.linalg.norm(p - a - along * t, axis=1).min() > wide + slack:
            return None
        return self._stopped("parry" if self._fast > LEAST else "block")

    def _stopped(self, what):
        self._buzz(1.0 if what == "parry" else 0.7, 0.09)
        self._stuck = 0.0
        from andopy_gui import procgen
        try:
            procgen.play("shield_block", 0.8, 1.45 if what == "parry" else 1.1)
        except Exception:  # noqa: BLE001  no sound here, then
            pass
        return what

    @property
    def fast(self):
        """How fast the blade went, the last moment: metres a second."""
        return self._fast if self._line is not None else 0.0

    def lands(self, strong=0.7):
        """It struck something that hits() wasn't told of: the hand feels it."""
        self._stuck = 0.0
        self._buzz(strong, 0.05)

    @property
    def middle(self):
        """Where the middle of the blade is, in the game's world (for sparks), or None."""
        if self._line is None:
            return None
        o = self.stage.world.origin
        return (o[:3, :3] @ (self._line[0] + self._line[1]) / 2 + o[:3, 3]).astype(np.float32)

    # ------------------------------------------------------------------ for the Viewmodel that's drawn
    def seen(self, viewmodel, weapon, hand):
        """It's in the hand. weapon, hand: its weapon's frame and where the fist is, in the hand's."""
        if self._heavy is not viewmodel:
            self._heavy, self.turn = viewmodel, None
        s = viewmodel.model.meta.get("sockets", {}).get("tip")
        if s is None:                                    # (a fist)
            self.ends = np.zeros(3), np.array([0.0, 0.0, -0.09])
            return
        tip = (weapon @ np.array([*s["pos"], 1.0]))[:3]
        self.ends = hand + (tip - hand) * 0.12, tip

    # ------------------------------------------------------------------ each frame, before the game's
    def step(self, dt):
        """The stage calls it, once the world's been told of the hands."""
        s, w = self.stage, self.stage.world
        self.on, self._asked = self._asked and wanted(), False
        w.heavy, self._was = None, self._line
        if not self.on or w.armed is None or not w.on or s._menus or self.ends is None or not s.hands[w.armed].here:
            self._line = self._was = self.turn = None
            self.raised = 0.0
            return
        now = w.pose(w.armed)
        self._stuck += dt
        slow = SLOW * self.weight * (0.55 if w.both else 1.0) + 0.09 * math.exp(-self._stuck / 0.07)
        self.turn = now[:3, :3] if self.turn is None or slow < 1e-3 else _toward(
            self.turn, now[:3, :3], 1.0 - math.exp(-dt / slow))
        w.heavy = self.turn
        self._line = tuple(self.turn @ p + now[:3, 3] for p in self.ends)
        self._dt = max(1e-3, dt)
        fast = 0.0 if self._was is None else float(np.linalg.norm(sum(self._line) - sum(self._was))) / 2 / self._dt
        self._fast = max(fast, self._fast * math.exp(-dt / 0.12))
        ahead = s.head.R @ np.array([0.0, 0.0, -1.0])
        ahead[1] = 0.0
        self.raised = self.raised + dt if self._across(ahead) else 0.0

    def _chest(self):
        return self.stage.head.p - (0.0, 0.3, 0.0)

    def _across(self, to):
        """Whether the blade's between the player's chest and what's that way."""
        to = np.array(to, float)
        to[1] *= 0.3
        to /= max(1e-6, float(np.linalg.norm(to)))
        a, b = self._line
        long = float(np.linalg.norm(b - a))
        if abs(float((b - a) @ to)) > 0.75 * long:       # (it points that way)
            return False
        d = a + (b - a) * np.linspace(0.0, 1.0, 9)[:, None] - self._chest()
        along = d @ to
        off = d - np.outer(along, to)
        off[:, 1] = np.maximum(0.0, np.abs(off[:, 1]) - 0.25)                # (it's as good at the belly or the face)
        return bool(((along > 0.12) & (along < 1.1) & (np.linalg.norm(off, axis=1) < 0.22)).any())

    def _buzz(self, strong, long):
        w = self.stage.world
        for side in (w.armed, 1 - w.armed) if w.both else (w.armed, ):
            self.stage.hands[side].buzz(min(1.0, strong), long)


def of(view):
    """The Blows of a view's player, if there's a headset on, the world's all round them and they like it so; else
    None."""
    from andopy_gui import vr
    stage = vr.stage(view)
    if stage is None or not stage.world.want or not stage.world.on or stage.world.kind != "inside" or not wanted():
        return None
    return stage.blows
