"""What a player wears, in a headset (andopy_gui.vr): holsters at the hips and over the shoulders, and pouches along a
belt, so that what's needed in a hurry is where a hand finds it without looking. A pack is for everything else.

    b = belt.of(view)                                  # None without a headset, or on its big screen
    if b is not None:                                  # each frame the player's on their feet
        b.wear(hip_right=Item("pistol", "Pistol", "gun"), pouch_1=Item("medkit", "3 medkits", "use"),
               pouch_2=Item("grenade", "2 grenades", "throw"))
        for e in b.events: ...
        b.draw(r, model)                               # model(item): what draws it (a procgen.Static, say), or None

A squeeze of the grip within reach of a place takes what's there. What comes of it is an item's kind:
    "gun"       changes places with what's in the hand: ("draw", side, place, item). A squeeze with a weapon in the hand
                at an empty holster puts that away: ("holster", side, place, None)
    "use"       is in the hand till it's let go of, and used with the trigger, or by bringing it to the chest:
                ("use", side, place, item). Let go of before that, it goes back
    "throw"     leaves an opening hand that's moving: ("throw", side, place, item, from where, how fast), both in the
                game's world
    "load"      is used by bringing it to the weapon in the other hand: ("load", side, place, item)

Holsters says what goes where, for a game with more than one weapon. PLACES are in metres from the middle of the
player's waist: x to the right, y up, z behind.
"""
import math

import numpy as np

__all__ = ["Belt", "Holsters", "Item", "PLACES", "of"]

PLACES = {  # {name: (where, how near a hand must be)}
    "hip_right": ((0.21, -0.07, 0.02), 0.15), "hip_left": ((-0.21, -0.07, 0.02), 0.15),
    "shoulder_right": ((0.20, 0.50, 0.14), 0.20), "shoulder_left": ((-0.20, 0.50, 0.14), 0.20),
    "pouch_1": ((-0.135, 0.0, -0.075), 0.085), "pouch_2": ((-0.045, 0.0, -0.12), 0.085),
    "pouch_3": ((0.045, 0.0, -0.12), 0.085), "pouch_4": ((0.135, 0.0, -0.075), 0.085)
}


def _lies(x=0.0, y=0.0, z=0.0, tip=0.0, yaw=0.0):
    a, b = math.radians(tip), math.radians(yaw)
    m = np.eye(4)
    m[:3, :3] = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]]) @ \
        np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    m[:3, 3] = x, y, z
    return m


MODEL = np.diag([-1.0, 1.0, -1.0, 1.0])                  # from a hand's axes (-z ahead) to a model's (+z ahead, +y up)
LIES = {  # how a weapon lies in its holster: muzzle down at the hip, up behind the shoulder
    "hip_right": _lies(tip=80.0), "hip_left": _lies(tip=80.0),
    "shoulder_right": _lies(y=-0.05, tip=-80.0, yaw=8.0), "shoulder_left": _lies(y=-0.05, tip=-80.0, yaw=-8.0)
}
CHEST = np.array([0.0, 0.32, -0.12])
THROWN = 1.1                                             # metres a second: under it, a hand that opens puts it back


class Item:
    """Something worn. key: the game's own name for it; says: words for the player; kind: see the module's doc."""

    def __init__(self, key, says="", kind="use"):
        if kind not in ("gun", "use", "throw", "load"):
            raise ValueError(f"no kind {kind!r} of thing to wear")
        self.key, self.says, self.kind = key, says or str(key), kind

    def __repr__(self):
        return f"Item({self.key!r}, {self.says!r}, {self.kind!r})"


class Holsters:
    """What's in which holster, by its key: a thing stays where it is till it's drawn, and what was in the hand goes
    where that came from.

        self.holsters = belt.Holsters()
        worn = self.holsters.lay({"rifle": False, "pistol": True})      # {place: key}; True: small enough for a hip
        self.holsters.swap(place, "pistol")                             # at a "draw": what was in the hand goes there
    """

    ORDER = ("hip_right", "hip_left", "shoulder_right", "shoulder_left")

    def __init__(self):
        self.where = {}

    def lay(self, things):
        """things: {key: whether it's small}, all but what's in the hand. {place: key}, for as many as there's room."""
        self.where = {k: p for k, p in self.where.items() if k in things}
        for k, small in things.items():
            if k not in self.where:
                likes = self.ORDER if small else self.ORDER[2:] + self.ORDER[:2]
                free = [p for p in likes if p not in self.where.values()]
                if free:
                    self.where[k] = free[0]
        return {p: k for k, p in self.where.items()}

    def swap(self, place, key):
        """key's in that holster from now on."""
        self.where = {k: p for k, p in self.where.items() if p != place}
        if key is not None:
            self.where[key] = place


class Belt:
    """See the module's doc."""

    def __init__(self, stage):
        self.stage, self.own, self.events = stage, {}, []
        self.lent, self.given, self._lending = {}, [], False     # what's worn that isn't the game's, and its events
        self.main = None                                 # the hand weapons go in, if it's always the same: 0 or 1
        self.held = [None, None]                         # what each hand has from it: (place, item)
        self.over = [None, None]                         # the place each hand could take from
        self.yaw, self.worn = None, False                # which way the waist faces; whether wear() was called
        self._spent = [False, False]                     # a squeeze that's done its work, till the hand opens
        self._out, self._ways = [0.0, 0.0], [[], []]     # how long it's been out; how fast the hands went

    def wear(self, **items):
        """What's in each place now: {name in PLACES: Item, or None for an empty holster}. Each frame it's worn."""
        for name in items:
            if name not in PLACES:
                raise ValueError(f"no place {name!r} on a belt: use some of {', '.join(PLACES)}")
        self.own, self.worn = items, True

    def lend(self, **items):
        """The same, for what's worn in any game (andopy_gui.carried): where the game's own has nothing. Its events are
        in given, not in events, and shown() has it only when asked."""
        self.lent, self._lending = items, True

    items = property(lambda self: {**self.lent, **self.own}, doc="All that's worn: {place: Item or None}.")

    def _lent(self, name):
        return name in self.lent and name not in self.own

    # ------------------------------------------------------------------ where it is
    def waist(self):
        """Where the player's waist is, in their room: a 4x4 matrix, -z ahead."""
        head = self.stage.head
        tall = head.p[1] - self.stage.floor
        drop = 0.385 * tall if 0.9 < tall < 2.1 else 0.62
        a = self.yaw or 0.0
        m = np.eye(4)
        m[:3, 0], m[:3, 2] = (math.cos(a), 0.0, -math.sin(a)), (math.sin(a), 0.0, math.cos(a))
        nose = head.R @ np.array([0.0, 0.0, 0.09])       # (eyes are ahead of the neck they turn on)
        m[:3, 3] = head.p + nose + (0.0, -drop - nose[1], 0.0)
        return m

    def place(self, name):
        """Where a place is, in the player's room: a 4x4 matrix."""
        m = self.waist()
        m[:3, 3] = m[:3, :3] @ np.array(PLACES[name][0]) + m[:3, 3]
        return m

    def shown(self, lent=False):
        """[(item, a 4x4 matrix in the game's world, the hand it's in or None)]: what there is of it to draw, for
        models with +z ahead and +y up. lent: what lend() was given, and not the game's."""
        out, world, taken = [], self.stage.world.origin, {h[0]: i for i, h in enumerate(self.held) if h}
        for name, item in self.items.items():
            if item is not None and name not in taken and self._lent(name) == lent:
                out.append((item, world @ self.place(name) @ MODEL @ LIES.get(name, np.eye(4)), None))
        for i, h in enumerate(self.held):
            if h is not None and self._lent(h[0]) == lent:
                out.append((h[1], world @ self._hand(i) @ MODEL, i))
        return out

    def draw(self, r, model=lambda item: None):
        """All of it, with a scene.Renderer. model(item): something with draw(r, matrix), or None (a clip has a look
        of its own)."""
        from andopy_gui import scene
        for item, m, _ in self.shown():
            it = model(item)
            if it is not None:
                it.draw(r, m.astype(np.float32))
            elif item.kind == "load":
                if Belt._cube is None:
                    Belt._cube = scene.Mesh.cube(1.0)
                for y, size, colour in ((0.0, (0.024, 0.10, 0.045), (0.13, 0.13, 0.15, 1)),
                                        (0.053, (0.012, 0.012, 0.036), (0.80, 0.60, 0.25, 1))):
                    r.draw(Belt._cube, (m @ _lies(y=y) @ np.diag([*size, 1.0])).astype(np.float32), None, colour)

    _cube = None

    def _hand(self, i):
        h = self.stage.hands[i]
        m = h.grip.matrix
        m[:3, :3] = h.aim.R
        return m

    def takes(self, hand):
        """Whether that hand (a vr.Hand) has something of it, or is where it could take some."""
        return self.held[hand.side] is not None or self.over[hand.side] is not None

    # ------------------------------------------------------------------ each frame, before the game's
    def step(self, dt):
        """The stage calls it."""
        self._step(dt)
        self.given = [e for e in self.events if self._lent(e[2])]
        self.events = [e for e in self.events if not self._lent(e[2])]

    def _step(self, dt):
        self.events = []
        s, on = self.stage, self.worn or self._lending
        if not self.worn:
            self.own = {}
        if not self._lending:
            self.lent = {}
        self.worn = self._lending = False
        if not on or s._menus:
            self.held, self.over = [None, None], [None, None]
            return
        self._face(dt)
        spots = {n: self.place(n)[:3, 3] for n in self.items}
        for h in s.hands:
            i = h.side
            if self.held[i] is not None:
                self._keep(h, dt)
                continue
            was, self.over[i] = self.over[i], None
            self._spent[i] = self._spent[i] and "grip" in h.held
            if self._spent[i]:                           # (nor is it a gamepad's bumper)
                h.over = self
                continue
            if not h.here or h.busy or h.keeps:
                continue
            armed = s.world.armed == i
            can = [(float(np.linalg.norm(spots[n] - h.grip.p)), n) for n, it in self.items.items()
                   if (armed and not n.startswith("pouch") if it is None else
                       it.kind != "gun" or i == (s.world.armed if self.main is None else self.main) or
                       self._lent(n) and s.world.armed is None)]
            far, name = min(can, default=(9.0, None))
            if name is None or far > PLACES[name][1]:
                continue
            self.over[i] = name
            h.over = h.over or self
            if was != name:
                h.buzz(0.12, 0.012)
            if "grip" in h.pressed:
                self._take(h, name)

    def _take(self, h, name):
        item, i = self.items[name], h.side
        h.buzz(0.5, 0.03)
        if item is None:
            self.events.append(("holster", i, name, None))
        elif item.kind == "gun":
            self.events.append(("draw", i, name, item))
        else:
            self.held[i], self._out[i], self._ways[i] = (name, item), 0.0, []
            h.keeps, h.busy, h.shape = True, True, "hold"
        h.pressed.discard("grip")
        self.over[i], self._spent[i] = None, True

    def _keep(self, h, dt):
        """A hand that has something of the belt's."""
        i, s = h.side, self.stage
        name, item = self.held[i]
        self._out[i] += dt
        self._ways[i] = (self._ways[i] + [h.speed.copy()])[-5:]
        turn, done = s.world.origin, None
        if not h.here:
            self.held[i] = None
            return
        if "grip" not in h.held:
            self.held[i] = None
            fast = max(self._ways[i], key=np.linalg.norm)
            if item.kind == "throw" and np.linalg.norm(fast) > THROWN:
                done = "throw", i, name, item, (turn @ np.append(h.grip.p, 1.0))[:3], turn[:3, :3] @ fast
            h.buzz(0.2, 0.02)
        elif self._out[i] > 0.25:
            if item.kind == "use":
                m = self.waist()
                chest = m[:3, :3] @ CHEST + m[:3, 3]
                if "trigger" in h.pressed or np.linalg.norm(chest - h.grip.p) < 0.13:
                    done = "use", i, name, item
            elif item.kind == "load" and s.world.armed == 1 - i:
                gun = s.world.pose(1 - i)
                if np.linalg.norm(gun[:3, 3] + gun[:3, :3] @ (0.0, -0.03, -0.06) - h.grip.p) < 0.14:
                    done = "load", i, name, item
        if done is not None:
            self.events.append(done)
            if done[0] != "throw":
                self.held[i] = None
                h.buzz(0.6, 0.05)
        h.busy = True
        if self.held[i] is not None:
            h.keeps, h.shape = True, "hold"
        for what in ("grip", "trigger"):
            h.pressed.discard(what)

    def _face(self, dt):
        """A waist follows a head, but not each glance to the side: only what goes on, or goes far."""
        way = -self.stage.head.R[:, 2]
        if abs(way[1]) > 0.95:                           # (straight down: there's no telling)
            return
        looks = math.atan2(-way[0], -way[2])
        if self.yaw is None:
            self.yaw = looks
        off = math.remainder(looks - self.yaw, math.tau)
        most = math.radians(50.0)
        if abs(off) > most:
            self.yaw += off - math.copysign(most, off)
            off = math.copysign(most, off)
        if way[1] > -0.5:                                # (looking down at it, it keeps still)
            self.yaw += off * (1.0 - math.exp(-1.6 * dt))


def of(view):
    """The Belt of a view's player, if there's a headset on and the world's all round them; else None."""
    from andopy_gui import vr
    stage = vr.stage(view)
    if stage is None or not stage.world.want or not stage.world.on or stage.world.kind != "inside":
        return None
    if stage.belt is None:
        stage.belt = Belt(stage)
    return stage.belt
