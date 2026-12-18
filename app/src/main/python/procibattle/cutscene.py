"""Cutscene camera paths and timelines.

A cutscene is a Timeline of Shots. A Shot moves the camera's eye and the point it looks at along two
smooth paths (centripetal Catmull-Rom splines walked at an even speed, with easing), and can zoom, roll,
shake, follow or aim at a named actor. The Timeline puts shots one after another (a cut, a blend or a
dip to black between them) and adds subtitles, fades, letterbox bars and cues (sounds, voices, actor
actions) at set times. sample(t) gives everything a game needs for one frame; Playback steps it with
the frame time and hands back the cues as they fire.

Shot makers: static, orbit, dolly, crane, push_in (with an optional vertigo zoom), flyby, establishing,
over_shoulder, two_shot, follow and track_flyover. Whole cutscenes: intro (a place and a hero),
dialogue (shot and reverse shot with timed subtitles and a voice cue for each line) and track_intro (a
race track's flyover down to the grid).

Everything is plain data: to_dict/from_dict round-trip a timeline (JSON-safe) and bake() gives keyframes
at a fixed rate for engines that want them. preview() draws the paths from above with a strip of the
shots, for checking a cutscene without running it.

Positions are (x, y, z) with y up; fov is the vertical field of view in degrees; roll is in degrees,
positive tilting the picture clockwise.
"""

import math
import random

import numpy as np

EASES = ("linear", "in", "out", "inout", "smooth", "back")
TRANSITIONS = ("cut", "blend", "dip")


def ease(name, x):
    """x in 0..1 shaped by an easing curve (see EASES)."""
    x = min(1.0, max(0.0, float(x)))
    if name == "linear":
        return x
    if name == "in":
        return x * x
    if name == "out":
        return 1.0 - (1.0 - x) ** 2
    if name == "inout":
        return x * x * (3.0 - 2.0 * x)
    if name == "smooth":
        return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)
    if name == "back":                      # settles with a slight overshoot
        c = 1.4
        return 1.0 + (c + 1.0) * (x - 1.0) ** 3 + c * (x - 1.0) ** 2
    raise ValueError(f"unknown ease {name!r}: use one of {EASES}")


def _v(p):
    return np.asarray(p, float).reshape(3)


# --------------------------------------------------------------------------- paths


class Path:
    """A smooth curve through points (centripetal Catmull-Rom: no loops or cusps at uneven spacing),
    walked by arc length, so at(u) moves at an even speed for u from 0 to 1. One point is a fixed spot;
    closed joins the end back to the start."""

    STEPS = 24

    def __init__(self, points, closed=False, alpha=0.5):
        pts = np.atleast_2d(np.asarray(points, float))
        if pts.shape[1] != 3 or len(pts) == 0:
            raise ValueError("a path needs at least one (x, y, z) point")
        self.points, self.closed, self.alpha = pts, bool(closed), float(alpha)
        if len(pts) == 1:
            self.dense = pts.copy()
            self.cum = np.zeros(1)
            self.length = 0.0
            return
        if closed:
            ext = np.vstack([pts[-1:], pts, pts[:2]])
        else:
            ext = np.vstack([2 * pts[0] - pts[1], pts, 2 * pts[-1] - pts[-2]])
        segs = len(ext) - 3
        out = []
        ts = np.linspace(0.0, 1.0, self.STEPS, endpoint=False)
        for k in range(segs):
            out.append(self._segment(ext[k:k + 4], ts))
        out.append(ext[segs + 1][None])
        self.dense = np.vstack(out)
        step = np.linalg.norm(np.diff(self.dense, axis=0), axis=1)
        self.cum = np.concatenate([[0.0], np.cumsum(step)])
        self.length = float(self.cum[-1])

    def _segment(self, p, ts):
        """Barry-Goldman evaluation of one centripetal Catmull-Rom segment (p1 to p2) at ts in 0..1."""
        def knot(a, b, t):
            return t + max(1e-6, float(np.linalg.norm(b - a))) ** self.alpha
        t0 = 0.0
        t1 = knot(p[0], p[1], t0)
        t2 = knot(p[1], p[2], t1)
        t3 = knot(p[2], p[3], t2)
        t = (t1 + (t2 - t1) * ts)[:, None]

        def lerp(a, b, ta, tb):
            return a * ((tb - t) / (tb - ta)) + b * ((t - ta) / (tb - ta))
        a1, a2, a3 = lerp(p[0], p[1], t0, t1), lerp(p[1], p[2], t1, t2), lerp(p[2], p[3], t2, t3)
        b1, b2 = lerp(a1, a2, t0, t2), lerp(a2, a3, t1, t3)
        return lerp(b1, b2, t1, t2)

    def at(self, u):
        """The point a fraction u of the way along (by distance)."""
        if self.length <= 0.0:
            return self.dense[0].copy()
        s = min(1.0, max(0.0, float(u))) * self.length
        i = int(np.searchsorted(self.cum, s, side="right")) - 1
        i = min(max(i, 0), len(self.cum) - 2)
        f = (s - self.cum[i]) / max(1e-9, self.cum[i + 1] - self.cum[i])
        return self.dense[i] * (1 - f) + self.dense[i + 1] * f

    def tangent(self, u):
        """The unit direction of travel at u (zero for a fixed spot)."""
        if self.length <= 0.0:
            return np.zeros(3)
        d = self.at(min(1.0, u + 1e-3)) - self.at(max(0.0, u - 1e-3))
        n = float(np.linalg.norm(d))
        return d / n if n > 0 else np.zeros(3)

    def to_dict(self):
        return {"points": self.points.round(4).tolist(), "closed": self.closed, "alpha": self.alpha}

    @classmethod
    def from_dict(cls, d):
        return cls(d["points"], d.get("closed", False), d.get("alpha", 0.5))


def _path(p):
    return p if isinstance(p, Path) else Path(p if np.ndim(p) == 2 else [p])


# --------------------------------------------------------------------------- camera frames


def _wobble(t, seed, k):
    """Smooth, seeded noise in about -1..1: three detuned sines."""
    r = random.Random(f"shake-{seed}-{k}")
    return sum(math.sin(t * r.uniform(5.0, 9.0) * m + r.uniform(0, 6.283)) * a
               for m, a in ((1.0, 0.55), (2.3, 0.3), (4.9, 0.15)))


def up_vector(position, target, roll=0.0):
    """The camera's up direction for an eye looking at target, tilted by roll degrees."""
    f = _v(target) - _v(position)
    n = float(np.linalg.norm(f))
    f = f / n if n > 1e-9 else np.array([0.0, 0.0, 1.0])
    world = np.array([0.0, 1.0, 0.0]) if abs(f[1]) < 0.999 else np.array([0.0, 0.0, 1.0])
    right = np.cross(f, world)
    right /= max(1e-9, float(np.linalg.norm(right)))
    up = np.cross(right, f)
    a = math.radians(roll)
    return up * math.cos(a) + right * math.sin(a)


def view_matrix(position, target, up=(0.0, 1.0, 0.0)):
    """A right-handed look-at view matrix (4x4, row-major, column vectors)."""
    eye = _v(position)
    f = _v(target) - eye
    f /= max(1e-9, float(np.linalg.norm(f)))
    s = np.cross(f, _v(up))
    s /= max(1e-9, float(np.linalg.norm(s)))
    u = np.cross(s, f)
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


class Frame:
    """What a cutscene shows at one moment: camera position, target, up, fov and roll; which shot; the
    letterbox bars (a fraction of the screen height, each); the fade (alpha and colour); the subtitle (a
    dict of text, speaker, reveal 0..1 for a typewriter, alpha) or None; t; done."""

    __slots__ = ("t", "position", "target", "up", "fov", "roll", "shot", "letterbox", "fade",
                 "fade_colour", "subtitle", "done")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))

    def matrix(self):
        return view_matrix(self.position, self.target, self.up)

    def to_dict(self):
        out = {k: getattr(self, k) for k in self.__slots__}
        for k in ("position", "target", "up"):
            out[k] = [round(float(x), 4) for x in out[k]]
        return out


# --------------------------------------------------------------------------- shots


class Shot:
    """One camera move. eye and look: Paths (or a single point, or a list of points); fov and roll:
    (start, end) pairs; ease: how u runs over the shot; shake: metres of hand-held wobble (0 for a steady
    camera); vertigo: keep a slice this wide (metres) at the target the same size, changing fov as the
    eye moves (the dolly zoom); follow: an actor's name whose position moves eye and look along with it;
    aim: an actor's name the look path is measured from (look points become offsets from the actor)."""

    def __init__(self, eye, look, duration=4.0, fov=(50.0, 50.0), roll=(0.0, 0.0), ease="inout",
                 shake=0.0, seed=0, vertigo=None, follow=None, aim=None, name="shot"):
        self.eye, self.look = _path(eye), _path(look)
        self.duration = max(0.05, float(duration))
        self.fov = (float(fov), float(fov)) if np.ndim(fov) == 0 else tuple(float(x) for x in fov)
        self.roll = (float(roll), float(roll)) if np.ndim(roll) == 0 else tuple(float(x) for x in roll)
        if ease not in EASES:
            raise ValueError(f"unknown ease {ease!r}: use one of {EASES}")
        self.ease, self.shake, self.seed = ease, float(shake), int(seed)
        self.vertigo = None if vertigo is None else float(vertigo)
        self.follow, self.aim, self.name = follow, aim, str(name)

    def sample(self, t, actors=None):
        """(position, target, fov, roll) at t seconds into the shot."""
        x = t / self.duration
        u = ease(self.ease, x)
        eye, look = self.eye.at(u), self.look.at(u)
        actors = actors or {}
        if self.follow is not None and self.follow in actors:
            a = _v(actors[self.follow])
            eye, look = eye + a, look + a
        if self.aim is not None and self.aim in actors:
            look = look + _v(actors[self.aim]) - (_v(actors[self.follow]) if self.follow in actors else 0)
        fov = self.fov[0] + (self.fov[1] - self.fov[0]) * u
        roll = self.roll[0] + (self.roll[1] - self.roll[0]) * u
        if self.vertigo:
            d = max(0.1, float(np.linalg.norm(look - eye)))
            fov = math.degrees(2 * math.atan(self.vertigo / (2 * d)))
        if self.shake > 0:
            tt = min(1.0, max(0.0, x)) * self.duration
            w = np.array([_wobble(tt, self.seed, k) for k in range(4)])
            eye = eye + w[:3] * self.shake
            look = look + w[[1, 2, 0]] * self.shake * 0.5
            roll += w[3] * self.shake * 2.0
        return eye, look, fov, roll

    def to_dict(self):
        return {"name": self.name, "duration": self.duration, "eye": self.eye.to_dict(),
                "look": self.look.to_dict(), "fov": list(self.fov), "roll": list(self.roll),
                "ease": self.ease, "shake": self.shake, "seed": self.seed, "vertigo": self.vertigo,
                "follow": self.follow, "aim": self.aim}

    @classmethod
    def from_dict(cls, d):
        return cls(Path.from_dict(d["eye"]), Path.from_dict(d["look"]), d["duration"], d["fov"], d["roll"],
                   d["ease"], d["shake"], d["seed"], d["vertigo"], d["follow"], d["aim"], d["name"])


def static(eye, target, duration=3.0, fov=50.0, **kw):
    """A locked-off camera."""
    return Shot(eye, target, duration, fov, name=kw.pop("name", "static"), **kw)


def _ring(centre, radius, height, start, sweep, steps=None):
    c = _v(centre)
    steps = steps or max(2, int(abs(sweep) / 15) + 1)
    out = []
    for k in range(steps):
        a = math.radians(start + sweep * k / (steps - 1))
        out.append(c + (radius * math.sin(a), height, radius * math.cos(a)))
    return out


def orbit(centre, radius=10.0, height=3.0, start=0.0, sweep=90.0, duration=6.0, fov=50.0, look_height=1.0,
          **kw):
    """Circle round a point: start and sweep in degrees (0 looks from +z towards the centre)."""
    look = _v(centre) + (0, look_height, 0)
    kw.setdefault("ease", "linear" if abs(sweep) >= 360 else "inout")
    return Shot(_ring(centre, radius, height, start, sweep), look, duration, fov,
                name=kw.pop("name", "orbit"), **kw)


def dolly(start, end, target, duration=4.0, fov=50.0, target_end=None, **kw):
    """Slide the eye in a straight line from start to end, looking at target (or panning to target_end)."""
    look = [target] if target_end is None else [target, target_end]
    return Shot([start, end], look, duration, fov, name=kw.pop("name", "dolly"), **kw)


def crane(base, target, low=1.5, high=12.0, back=8.0, duration=5.0, fov=50.0, down=False, **kw):
    """Rise (or with down, sink) above base, pulling back a little as the camera climbs, on target."""
    b, t = _v(base), _v(target)
    away = b - t
    away[1] = 0.0
    n = float(np.linalg.norm(away))
    away = away / n if n > 1e-6 else np.array([0.0, 0.0, 1.0])
    pts = [b + (0, low, 0), b + away * back * 0.4 + (0, (low + high) / 2, 0), b + away * back + (0, high, 0)]
    if down:
        pts = pts[::-1]
    return Shot(pts, t, duration, fov, name=kw.pop("name", "crane"), **kw)


def push_in(eye, target, duration=3.0, amount=0.5, fov=50.0, vertigo=False, **kw):
    """Move towards target, covering amount of the distance; vertigo keeps the subject the same size
    while the background swells or shrinks (the dolly zoom)."""
    e, t = _v(eye), _v(target)
    end = e + (t - e) * amount
    width = 2 * float(np.linalg.norm(t - e)) * math.tan(math.radians(fov) / 2) if vertigo else None
    return Shot([e, end], t, duration, fov, vertigo=width, name=kw.pop("name", "push_in"), **kw)


def flyby(points, duration=6.0, fov=55.0, lead=0.08, look_down=0.0, **kw):
    """Fly along points, looking a fraction lead further down the path (and look_down metres lower)."""
    path = _path(points)
    look = [path.at(min(1.0, k / 15 + lead)) - (0, look_down, 0) for k in range(16)]
    tail = path.at(1.0) + path.tangent(1.0) * path.length * lead - (0, look_down, 0)
    look[-1] = tail
    kw.setdefault("ease", "linear")
    return Shot(path, look, duration, fov, name=kw.pop("name", "flyby"), **kw)


def establishing(centre, size=60.0, duration=6.0, seed=0, fov=45.0, **kw):
    """A slow, high, wide arc that sinks a little: the opening view of a place size metres across."""
    r = random.Random(f"establish-{seed}")
    start, sweep = r.uniform(0, 360), r.choice((-1, 1)) * r.uniform(25, 45)
    c = _v(centre)
    pts = []
    for k in range(5):
        a = math.radians(start + sweep * k / 4)
        h = size * (0.65 - 0.2 * k / 4)
        pts.append(c + (size * 1.2 * math.sin(a), h, size * 1.2 * math.cos(a)))
    return Shot(pts, c, duration, fov, name=kw.pop("name", "establishing"), **kw)


def over_shoulder(listener, speaker, duration=3.0, side=1, height=1.6, fov=40.0, **kw):
    """Behind the listener's shoulder (side 1 right, -1 left), on the speaker's face."""
    a, b = _v(listener), _v(speaker)
    d = b - a
    d[1] = 0.0
    dist = max(0.5, float(np.linalg.norm(d)))
    f = d / dist
    right = np.array([-f[2], 0.0, f[0]])
    eye = a - f * 0.9 + right * 0.45 * side + (0, height + 0.1, 0)
    look = b + (0, height - 0.05, 0) + right * 0.15 * side
    return Shot([eye, eye + f * 0.15], look, duration, fov, name=kw.pop("name", "over_shoulder"), **kw)


def two_shot(a, b, duration=3.0, side=1, height=1.6, fov=45.0, **kw):
    """Both actors side by side in the frame, the camera off to one side of the line between them."""
    pa, pb = _v(a), _v(b)
    mid = (pa + pb) / 2
    d = pb - pa
    d[1] = 0.0
    dist = max(0.5, float(np.linalg.norm(d)))
    side_dir = np.array([-d[2], 0.0, d[0]]) / dist * side
    back = dist * 0.6 / math.tan(math.radians(fov) / 2) + 1.0
    eye = mid + side_dir * back + (0, height + 0.2, 0)
    look = mid + (0, height - 0.15, 0)
    return Shot([eye, eye - side_dir * 0.4], look, duration, fov, name=kw.pop("name", "two_shot"), **kw)


def follow(actor, offset=(0.0, 2.5, -6.0), look=(0.0, 1.2, 0.0), duration=4.0, fov=55.0, offset_end=None,
           **kw):
    """Ride along with an actor: the eye at offset from the actor's position (to offset_end by the
    end), looking at look from it. The actor's position comes from the actors given to sample()."""
    eye = [offset] if offset_end is None else [offset, offset_end]
    return Shot(eye, [look], duration, fov, follow=actor, name=kw.pop("name", "follow"), **kw)


def track_flyover(track, start=0.0, distance=500.0, height=8.0, duration=6.0, fov=55.0, lateral=0.0, **kw):
    """Fly along a racetrack.Track from start metres for distance metres, height above the road."""
    n = max(4, int(distance / 25) + 1)
    pts = []
    for k in range(n):
        x, y, z = track.point(start + distance * k / (n - 1), lateral)
        pts.append((x, y + height, z))
    look = []
    for k in range(n):
        x, y, z = track.point(start + distance * k / (n - 1) + max(40.0, distance * 0.12), 0.0)
        look.append((x, y + 1.0, z))
    kw.setdefault("ease", "linear")
    return Shot(pts, look, duration, fov, name=kw.pop("name", "flyover"), **kw)


# --------------------------------------------------------------------------- timelines


class Timeline:
    """Shots one after another, with subtitles, cues, fades and letterbox bars. ground: an optional
    function (x, z) -> height keeping the camera clearance metres above the land."""

    def __init__(self, letterbox=0.11, letterbox_ramp=0.6, ground=None, clearance=1.0, name="cutscene"):
        self.entries = []          # [start, shot, transition, blend]
        self.subtitles, self.cues, self.fades = [], [], []
        self.letterbox, self.letterbox_ramp = float(letterbox), float(letterbox_ramp)
        self.ground, self.clearance, self.name = ground, float(clearance), name

    @property
    def duration(self):
        return max([s + sh.duration for s, sh, _, _ in self.entries] or [0.0])

    @property
    def shots(self):
        return [e[1] for e in self.entries]

    def add(self, shot, transition="cut", blend=1.0, at=None):
        """Append a shot after the last one (or at a set time). transition: cut; blend (the cameras
        mix over blend seconds, the new shot starting that much before the old one ends); dip (a fade
        through black over blend seconds, half each side of the cut). Returns the start time."""
        if transition not in TRANSITIONS:
            raise ValueError(f"unknown transition {transition!r}: use one of {TRANSITIONS}")
        end = self.duration
        if at is None:
            at = end
            if transition == "blend" and self.entries:
                at = max(self.entries[-1][0], end - min(blend, self.entries[-1][1].duration * 0.9))
        at = float(at)
        self.entries.append([at, shot, transition, float(blend)])
        if transition == "dip" and len(self.entries) > 1:
            h = blend / 2
            self.fade(at - h, h, 0.0, 1.0)
            self.fade(at, h, 1.0, 0.0)
        return at

    def subtitle(self, t, text, duration=None, speaker=None):
        """Show text from t (for duration seconds: by default long enough to read it)."""
        if duration is None:
            duration = reading_time(text)
        self.subtitles.append({"t": float(t), "duration": float(duration), "text": str(text),
                               "speaker": speaker})
        self.subtitles.sort(key=lambda s: s["t"])

    def cue(self, t, name, **data):
        """Something for the game to do at t: a sound, a voice line, an actor's action..."""
        self.cues.append({"t": float(t), "name": str(name), **data})
        self.cues.sort(key=lambda c: c["t"])

    def fade(self, t, duration, start=1.0, end=0.0, colour=(0.0, 0.0, 0.0)):
        """A fade from alpha start to end over duration seconds (1 is solid colour)."""
        self.fades.append({"t": float(t), "duration": max(1e-3, float(duration)), "start": float(start),
                           "end": float(end), "colour": tuple(float(c) for c in colour)})
        self.fades.sort(key=lambda f: f["t"])

    def fade_in(self, t=0.0, duration=1.0, colour=(0.0, 0.0, 0.0)):
        self.fade(t, duration, 1.0, 0.0, colour)

    def fade_out(self, t=None, duration=1.0, colour=(0.0, 0.0, 0.0)):
        self.fade(self.duration - duration if t is None else t, duration, 0.0, 1.0, colour)

    # ---- sampling
    def _camera(self, t, actors):
        live = [e for e in self.entries if e[0] <= t < e[0] + e[1].duration]
        if not live:
            if not self.entries:
                raise ValueError("the timeline has no shots")
            past = [e for e in self.entries if e[0] <= t]
            e = max(past, key=lambda e: e[0]) if past else min(self.entries, key=lambda e: e[0])
            return e[1].sample(min(max(t - e[0], 0.0), e[1].duration), actors) + (e[1].name,)
        cur = max(live, key=lambda e: e[0])
        p, q, fov, roll = cur[1].sample(t - cur[0], actors)
        if cur[2] == "blend" and len(live) > 1:
            prev = max((e for e in live if e is not cur), key=lambda e: e[0])
            span = prev[0] + prev[1].duration - cur[0]
            w = ease("inout", (t - cur[0]) / max(1e-3, span))
            p0, q0, f0, r0 = prev[1].sample(t - prev[0], actors)
            p, q = p0 + (p - p0) * w, q0 + (q - q0) * w
            fov, roll = f0 + (fov - f0) * w, r0 + (roll - r0) * w
        return p, q, fov, roll, cur[1].name

    def sample(self, t, actors=None):
        """The Frame at t seconds. actors: {name: (x, y, z)} for shots that follow or aim at someone."""
        t = float(t)
        dur = self.duration
        p, q, fov, roll, name = self._camera(min(t, dur - 1e-6) if dur > 0 else 0.0, actors)
        if self.ground is not None:
            floor = float(self.ground(p[0], p[2])) + self.clearance
            if p[1] < floor:
                p = p.copy()
                p[1] = floor
        bars = self.letterbox * min(1.0, max(0.0, t) / self.letterbox_ramp,
                                    max(0.0, dur - t) / self.letterbox_ramp) if self.letterbox_ramp > 0 \
            else self.letterbox
        alpha, colour = 0.0, (0.0, 0.0, 0.0)
        for f in self.fades:
            if t >= f["t"]:
                k = min(1.0, (t - f["t"]) / f["duration"])
                alpha, colour = f["start"] + (f["end"] - f["start"]) * k, f["colour"]
        sub = None
        for s in self.subtitles:
            if s["t"] <= t < s["t"] + s["duration"]:
                age, left = t - s["t"], s["t"] + s["duration"] - t
                sub = {"text": s["text"], "speaker": s["speaker"],
                       "reveal": min(1.0, age * 40.0 / max(1, len(s["text"]))),
                       "alpha": min(1.0, age / 0.2, left / 0.2)}
        return Frame(t=t, position=p, target=q, up=up_vector(p, q, roll), fov=fov, roll=roll, shot=name,
                     letterbox=bars, fade=alpha, fade_colour=colour, subtitle=sub, done=t >= dur)

    def fired(self, t0, t1):
        """The cues with t0 < t <= t1 (t0 None: from the very start, t = 0 included)."""
        return [c for c in self.cues if (t0 is None or c["t"] > t0) and c["t"] <= t1]

    def bake(self, fps=30, actors=None):
        """Keyframes at fps: an (n, 9) array of t, position xyz, target xyz, fov, roll."""
        n = max(2, int(math.ceil(self.duration * fps)) + 1)
        out = np.zeros((n, 9))
        for k in range(n):
            t = min(self.duration, k / fps)
            f = self.sample(t, actors)
            out[k] = [t, *f.position, *f.target, f.fov, f.roll]
        return out

    # ---- data
    def to_dict(self):
        return {"name": self.name, "letterbox": self.letterbox, "letterbox_ramp": self.letterbox_ramp,
                "clearance": self.clearance,
                "shots": [{"start": s, "transition": tr, "blend": b, "shot": sh.to_dict()}
                          for s, sh, tr, b in self.entries],
                "subtitles": list(self.subtitles), "cues": list(self.cues),
                "fades": [dict(f, colour=list(f["colour"])) for f in self.fades]}

    @classmethod
    def from_dict(cls, d, ground=None):
        tl = cls(d["letterbox"], d["letterbox_ramp"], ground, d.get("clearance", 1.0), d.get("name", "cutscene"))
        for e in d["shots"]:
            tl.entries.append([e["start"], Shot.from_dict(e["shot"]), e["transition"], e["blend"]])
        tl.subtitles = [dict(s) for s in d["subtitles"]]
        tl.cues = [dict(c) for c in d["cues"]]
        tl.fades = [dict(f, colour=tuple(f["colour"])) for f in d["fades"]]
        return tl

    # ---- looking at it
    def preview(self, size=320, backdrop=None, actors=None):
        """A picture from above: each shot's eye path in its own colour (a dot at its start, a faint line
        to where it looks halfway), and a strip of the shots, subtitles and cues along the bottom.
        backdrop: (n, 2) x, z points drawn grey underneath (a track's centreline, say)."""
        from . import ui
        cols = [(240, 190, 70), (90, 190, 240), (230, 100, 120), (130, 220, 120), (200, 140, 240),
                (240, 140, 60), (80, 220, 200), (220, 220, 220)]
        paths = []
        for k, (s, sh, _, _) in enumerate(self.entries):
            eyes, looks = [], []
            for j in range(48):
                p, q, _, _ = sh.sample(sh.duration * j / 47, actors)
                eyes.append(p[[0, 2]])
                looks.append(q[[0, 2]])
            paths.append((np.array(eyes), np.array(looks), cols[k % len(cols)]))
        pts = np.vstack([e for e, _, _ in paths] + [l for _, l, _ in paths]
                        + ([np.asarray(backdrop, float)] if backdrop is not None else []))
        lo, hi = pts.min(0), pts.max(0)
        span = max(1e-3, float((hi - lo).max()))
        strip = max(18, size // 10)
        img = np.zeros((size + strip, size, 3), np.float32)
        img[:] = (22, 24, 30)
        pad = size * 0.06

        def px(xz):
            q = (np.asarray(xz) - (lo + hi) / 2) / span * (size - 2 * pad) + size / 2
            return q[..., 0], size - q[..., 1]

        def line(a, b, colour, r=1.2, alpha=1.0):
            n = int(max(2, np.hypot(*(np.array(px(b)) - np.array(px(a)))) * 1.5))
            t = np.linspace(0, 1, n)[:, None]
            for x, y in zip(*px(a + (b - a) * t)):
                dot(x, y, colour, r, alpha)

        def dot(x, y, colour, r, alpha=1.0):
            x0, x1 = int(max(0, x - r - 1)), int(min(size, x + r + 2))
            y0, y1 = int(max(0, y - r - 1)), int(min(size, y + r + 2))
            if x0 >= x1 or y0 >= y1:
                return
            yy, xx = np.mgrid[y0:y1, x0:x1] + 0.5
            cov = np.clip(r + 0.5 - np.hypot(xx - x, yy - y), 0, 1)[..., None] * alpha
            img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1 - cov) + np.array(colour) * cov

        if backdrop is not None:
            b = np.asarray(backdrop, float)
            for j in range(len(b) - 1):
                line(b[j], b[j + 1], (70, 74, 84), 1.6)
        for eyes, looks, c in paths:
            line(eyes[24], looks[24], c, 0.6, 0.45)
            for j in range(len(eyes) - 1):
                line(eyes[j], eyes[j + 1], c, 1.3)
            dot(*px(eyes[0]), c, 3.2)
            dot(*px(looks[24]), (250, 250, 250), 1.6)
        dur = max(1e-3, self.duration)
        top = size + 3
        for k, (s, sh, _, _) in enumerate(self.entries):
            x0, x1 = int(s / dur * (size - 1)), int(min(dur, s + sh.duration) / dur * (size - 1))
            img[top:top + strip // 2, x0:x1 + 1] = np.array(cols[k % len(cols)]) * 0.75
            img[top:top + strip // 2, x0] = (250, 250, 250)
        for sub in self.subtitles:
            x0, x1 = int(sub["t"] / dur * (size - 1)), int(min(dur, sub["t"] + sub["duration"]) / dur * (size - 1))
            img[top + strip // 2 + 2:top + strip // 2 + 5, x0:x1 + 1] = (235, 235, 235)
        for c in self.cues:
            x = int(min(c["t"], dur) / dur * (size - 1))
            img[top + strip // 2 + 7:size + strip - 1, x] = (240, 120, 60)
        label = ui.text(f"{len(self.entries)} shots  {dur:.1f}s", 1 if size < 400 else 2)
        h, w = label.shape[:2]
        if w < size - 8:
            a = label[..., 3:4] / 255.0
            img[4:4 + h, 4:4 + w] = img[4:4 + h, 4:4 + w] * (1 - a) + label[..., :3] * a
        return np.clip(img, 0, 255).astype(np.uint8)


class Playback:
    """Plays a timeline with the frame time: step(dt) returns (frame, cues fired this step); skip()
    jumps to the end and returns the cues that had not fired yet (so a game can still apply the ones
    that matter, such as an actor's last position)."""

    def __init__(self, timeline, actors=None):
        self.timeline, self.actors = timeline, actors
        self.t, self._last = 0.0, None
        self.done = False

    def step(self, dt, actors=None):
        if actors is not None:
            self.actors = actors
        self.t += max(0.0, float(dt))
        cues = self.timeline.fired(self._last, self.t)
        self._last = self.t
        frame = self.timeline.sample(self.t, self.actors)
        self.done = frame.done
        return frame, cues

    def skip(self):
        end = self.timeline.duration
        left = self.timeline.fired(self._last, end)
        self.t = self._last = max(self.t, end)
        self.done = True
        return left


# --------------------------------------------------------------------------- whole cutscenes


def reading_time(text):
    """Seconds to leave a line of text on screen: a word a third of a second, 1.6 s at least."""
    return max(1.6, 0.9 + 0.32 * len(str(text).split()))


def intro(centre, size=60.0, seed=0, title=None, hero=None, music="music", ground=None):
    """The opening of a level: an establishing arc over a place size metres across, a lower orbit, and
    (given a hero position) a crane down to the hero. Fades in and out; the title as a subtitle."""
    r = random.Random(f"intro-{seed}")
    c = _v(centre)
    tl = Timeline(ground=ground, name="intro")
    tl.add(establishing(c, size, 5.5, seed))
    start = r.uniform(0, 360)
    tl.add(orbit(c, size * 0.55, size * 0.18, start, r.choice((-1, 1)) * r.uniform(50, 80), 5.0, 50.0,
                 look_height=size * 0.03, shake=0.04, seed=seed), "blend", 1.6)
    if hero is not None:
        h = _v(hero)
        a = r.uniform(0, 2 * math.pi)
        base = h + (4.5 * math.sin(a), 0, 4.5 * math.cos(a))
        tl.add(crane(base, h + (0, 1.4, 0), low=1.7, high=size * 0.12, back=7.0, duration=4.0, fov=45.0,
                     down=True), "dip", 0.8)
        tl.cue(tl.duration - 1.2, "hero", action="turn")
    tl.fade_in(0.0, 1.2)
    tl.fade_out(None, 0.9)
    tl.cue(0.0, "sound", sound=music)
    if title:
        tl.subtitle(1.2, title, 3.2)
    return tl


def dialogue(a, b, lines, names=("A", "B"), seed=0, height=1.6, ground=None):
    """A conversation between actors standing at a and b: a two-shot, then shot and reverse shot over
    the listener's shoulder for each line (a push-in for a speaker's second line running), a timed
    subtitle and a 'voice' cue (speaker, text, index) per line. lines: [(0 or 1, text)]."""
    r = random.Random(f"dialogue-{seed}")
    pos = [_v(a), _v(b)]
    side = r.choice((-1, 1))
    tl = Timeline(letterbox=0.09, ground=ground, name="dialogue")
    tl.add(two_shot(pos[0], pos[1], 2.2, side, height))
    last = None
    for i, (who, text) in enumerate(lines):
        who = int(who)
        dur = reading_time(text) + 0.35
        if who == last:
            eye = tl.entries[-1][1].eye.at(1.0)
            head = pos[who] + (0, height - 0.05, 0)
            shot = push_in(eye, head, dur, 0.25, 40.0, name="push_in")
        else:
            shot = over_shoulder(pos[1 - who], pos[who], dur, side if who == 0 else -side, height,
                                 shake=0.01, seed=seed + i)
        t = tl.add(shot)
        tl.subtitle(t + 0.15, text, dur - 0.3, names[who])
        tl.cue(t + 0.15, "voice", speaker=names[who], text=text, index=i)
        last = who
    tl.fade_out(None, 0.5)
    return tl


def track_intro(track, seed=0, title=None):
    """A race track's opening: a high arc over the whole track, a low flyover along the last stretch
    before the line, and a crane down onto the grid. The land under the track keeps the camera up."""
    r = random.Random(f"track-intro-{seed}")
    xz = np.asarray(track.xz, float)
    lo, hi = xz.min(0), xz.max(0)
    mid = (lo + hi) / 2
    span = float((hi - lo).max())
    gy = float(np.mean(track.y))

    def ground(x, z):
        return float(track.ground([(x, z)])[0])
    tl = Timeline(ground=ground, clearance=2.0, name="track_intro")
    tl.add(establishing((mid[0], gy, mid[1]), span * 0.55, 5.0, seed, fov=50.0))
    dist = min(track.length * 0.35, 650.0)
    s0 = track.length - 90.0 - dist
    tl.add(track_flyover(track, s0, dist, r.uniform(6.0, 10.0), 6.0, 58.0, lateral=r.uniform(-2, 2)), "dip", 0.8)
    line = track.point(0.0, 0.0)
    behind = track.point(-45.0 % track.length, 0.0)
    tl.add(crane(behind, (line[0], line[1] + 1.0, line[2]), low=3.0, high=16.0, back=12.0, duration=4.5,
                 fov=50.0, down=True, name="grid"), "blend", 1.2)
    tl.fade_in(0.0, 1.0)
    tl.cue(tl.entries[1][0], "sound", sound="engine_race")
    tl.cue(tl.duration - 0.6, "grid")
    if title:
        tl.subtitle(1.0, title, 3.5)
    return tl
