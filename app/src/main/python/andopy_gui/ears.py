"""Where sounds are: they stay where they are in the world while the player turns, walks and looks about.

procgen.play(name, at=..., camera=...) does it for a sound with a place; nothing else is needed. In a headset it's
heard with two ears, from where the head really is: later and duller in the far ear, duller from behind, and higher or
lower. On a screen it's louder on its side, as loudspeakers want it, unless the player says they wear headphones
(headphones(True); option() is a tick box for a menu, and controls.option() has it).

    v = procgen.play("amb_fire", 0.6, loop=True, at=fire, camera=cam, reach=12.0)     # a fire to walk round
    procgen.play("growl", at=foe, camera=cam)       # follows it: anything with a .pos, or a function giving a point

    steps = ears.Steps(cam)                         # everybody's footsteps, behind you too
    for foe in foes: steps.step(id(foe), foe.pos, "footstep_stone")

    hums = ears.Hums(cam, reach=200.0)              # the nearest few engines, their pitch falling as they go past
    hums.update([(id(s), "engine_jet", s.pos, 0.5, 0.8) for s in ships])
"""

import math
import random
import weakref

__all__ = ["Hums", "Place", "Steps", "headphones", "heard", "option"]

SOUND = 343.0                                            # metres a second
STRIDE = 1.15                                            # metres between two footfalls

seat = None                                              # the stereo.World the player is in, while they are
_placed = []                                             # (a Voice, weakly; its Place)
_likes = {}


def headphones(on=None):
    """Whether sounds are made for headphones on a screen too; on: says so, and it's remembered."""
    from andopy_gui import vr
    if on is not None:
        _likes["on"] = bool(on)
        vr.keep(headphones=bool(on))
    elif "on" not in _likes:
        _likes["on"] = bool(vr.settings().get("headphones"))
    return _likes["on"]


def option():
    """The tick box, in an ImGui window (nothing in a headset, where it's always so, nor where there's no sound)."""
    from andopy_gui import imgui, procgen
    if seat is not None or procgen.audio() is None:
        return
    changed, on = imgui.checkbox("I wear headphones: sounds all round me", headphones())
    if changed:
        headphones(on)


def heard(camera):
    """Whose ears: (where they are, right, up, back), four points as floats. A camera may have its own ears()."""
    if seat is not None and seat.on:
        head = seat.stage.head
        m = seat.origin
        s = max(1e-6, math.sqrt(sum(float(m[k][0]) ** 2 for k in range(3))))
        turn = m[:3, :3] @ head.R / s
        at = m[:3, :3] @ head.p + m[:3, 3]
        return (tuple(map(float, at)), *(tuple(map(float, turn[:, k])) for k in range(3)))
    own = getattr(camera, "ears", None)
    if own is not None:
        return own()
    p = tuple(map(float, camera.position))
    back = _unit([a - float(b) for a, b in zip(p, camera.target)], (0.0, 0.0, 1.0))
    right = _unit(_cross(tuple(map(float, camera.up)), back), (1.0, 0.0, 0.0))
    return p, right, _cross(back, right), back


def _cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _unit(v, other):
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / n, v[1] / n, v[2] / n) if n > 1e-9 else other


def _point(at):
    """A point as three floats, or None: from a point, something with a .pos (or .at, or .p; or a dict's "pos"), or a function."""
    if callable(at):
        at = at()
    if isinstance(at, dict):
        at = at["pos"]
    for name in ("pos", "at", "p"):
        q = getattr(at, name, None)
        if q is not None and not callable(q):
            at = q
            break
    try:
        x, y, z = at
        return float(x), float(y), float(z)
    except (TypeError, ValueError):
        return None


class Place:
    """Where a sound is, for one listener. at: a point (it stays there), or something that moves: anything with a
    .pos, or a function giving a point (None: it stays where it was last)."""

    def __init__(self, at, camera, reach=35.0):
        moves = callable(at) or isinstance(at, dict) or any(hasattr(at, n) for n in ("pos", "at", "p"))
        self.at = at if moves else None
        self.point = _point(at) or (0.0, 0.0, 0.0)
        self.camera, self.reach = camera, float(reach)
        self.far = 0.0

    def now(self):
        """(right, up, back: metres; how loud, 0 to 1; whether for two ears), for Voice.place()."""
        if self.at is not None:
            self.point = _point(self.at) or self.point
        p, right, up, back = heard(self.camera)
        d = self.point[0] - p[0], self.point[1] - p[1], self.point[2] - p[2]
        far = self.far = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
        loud = (1.0 - far / self.reach) ** 1.5 if far < self.reach else 0.0
        x, y, z = (d[0] * a[0] + d[1] * a[1] + d[2] * a[2] for a in (right, up, back))
        return x, y, z, loud, seat is not None or headphones()


def follow(voice, place):
    """From now on the voice is heard from there."""
    _placed.append((weakref.ref(voice), place))
    return voice


def frame():
    """Turns every sound with a place as the player has (each view does this at the start of each frame)."""
    if not _placed:
        return
    keep = []
    for ref, place in _placed:
        v = ref()
        if v is None or not v._busy():
            continue
        keep.append((ref, place))
        v.place(*place.now())
    _placed[:] = keep


class Steps:
    """The footsteps of whoever is near the player: call step() for each of them, each frame."""

    def __init__(self, camera, reach=16.0, volume=0.5):
        self.camera, self.reach, self.volume = camera, reach, volume
        self._was, self._go, self._ears = {}, 0, None
        self.heard = 0                                   # how many there have been

    def step(self, who, at, name="footstep_stone", size=1.0, seen=None):
        """who: a key of theirs. at: their feet. size: a giant's steps are longer, deeper and louder. seen: where the
        camera's axes aren't at's own, a function of a point giving a function that says where it is on them."""
        from andopy_gui import procgen
        x, y, z = float(at[0]), float(at[1]), float(at[2])
        p, q = heard(self.camera)[0], (x, y, z) if seen is None else _point(seen((x, y, z)))
        reach = self.reach * max(0.6, min(3.0, size))
        if q is None or math.dist(p, q) > reach:
            self._was.pop(who, None)
            return None
        was = self._was.get(who)
        if was is None:
            self._was[who] = [x, y, z, random.random() * 0.5]
            if len(self._was) > 200:
                self._was.pop(next(iter(self._was)))
            return None
        far = math.sqrt((x - was[0]) ** 2 + (y - was[1]) ** 2 + (z - was[2]) ** 2)
        was[0], was[1], was[2] = x, y, z
        if far > 3.0 * max(1.0, size):                   # (put somewhere else)
            return None
        was[3] += far / (STRIDE * max(0.4, size))
        if was[3] < 1.0:
            return None
        was[3] %= 1.0
        self.heard += 1
        return procgen.play(name, min(1.0, self.volume * max(0.5, size) ** 0.5),
                            random.uniform(0.9, 1.1) / max(0.4, min(3.0, size)) ** 0.5, at=(x, y, z) if seen is None else seen((x, y, z)),
                            camera=self.camera, reach=reach)

    def clear(self):
        self._was.clear()


class Hums:
    """Sounds that go on, of things that move: engines, mostly. The nearest few are heard, and their pitch rises as
    they come and falls as they go."""

    def __init__(self, camera, reach=120.0, most=4, doppler=1.0):
        self.camera, self.reach, self.most, self.doppler = camera, reach, most, doppler
        self.on = {}                                     # {key: [voice, where, name, how far, pitch]}

    def update(self, things, dt=1 / 60):
        """things: (a key, the sound's name, where, volume, pitch), of all there are, each frame."""
        from andopy_gui import procgen
        if procgen.audio() is None:
            return
        p = heard(self.camera)[0]
        near = []
        for t in things:
            q = _point(t[2])
            far = math.dist(p, q) if q is not None else math.inf
            if far < self.reach:
                near.append((far * (0.8 if t[0] in self.on else 1.0), far, q, t))
        near = sorted(near, key=lambda n: n[0])[:self.most]
        want = {n[3][0] for n in near}
        for k in [k for k, h in self.on.items() if k not in want]:
            self.on.pop(k)[0].fade(0.0, 0.25)
        for _, far, q, (k, name, _, volume, pitch) in near:
            h = self.on.get(k)
            if h is not None and h[2] != name:
                h[0].fade(0.0, 0.25)
                h = None
            if h is None:
                h = self.on[k] = [None, q, name, far, 1.0]
                h[0] = procgen.play(name, 0.0, pitch, loop=True, at=lambda h=h: h[1], camera=self.camera,
                                    reach=self.reach)
                if h[0] is None:
                    del self.on[k]
                    continue
            speed = max(-160.0, min(160.0, (h[3] - far) / max(1e-3, dt) * self.doppler))
            h[4] += (SOUND / (SOUND - speed) - h[4]) * min(1.0, dt * 8.0)
            h[1], h[3] = q, far
            h[0].volume = volume
            h[0].pitch = max(0.05, pitch * h[4])

    def stop(self, fade=0.3):
        for h in self.on.values():
            h[0].fade(0.0, fade)
        self.on.clear()
