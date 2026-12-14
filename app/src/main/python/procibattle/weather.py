"""Weather: falling-particle sprites, looping screen overlays, lightning, and
presets that tie them to a sky, fog, light and an ambient sound. Needs numpy.

    frames, info = weather.sprite("snow", size=32, seed=1)   # flake variants
    frames, info = weather.overlay("rain", size=256)        # a looping sheet
    p = weather.preset("storm")                             # plain dict
    sim = weather.Particles("snow", seed=3)                 # a box of flakes round the camera
    sim.step(1 / 30, camera_pos)                            # sim.pos, sim.variant, sim.size

Sprites ("variants" in info) are alternatives to pick from at random, not
an animation; animated ones (leaf, lightning, ripple) say "fps" and "loop".
Overlays tile in both directions and loop: draw one over the screen (or on
a big quad) and step through its frames.
"""

import math

import numpy as np

from . import effects
from .noise import fbm, palette, rng_for, value_noise


def _grid(n):
    c = (np.arange(n) + 0.5) / n * 2 - 1
    x, y = np.meshgrid(c, c)
    return x, y


def _rgba(colour, alpha):
    return np.clip(np.concatenate([np.broadcast_to(colour, alpha.shape + (3,)), alpha[:, :, None] * 255], axis=2),
                   0, 255).astype(np.uint8)


def _segment(x, y, p0, p1, width):
    """Distance field to a line segment, as a soft stroke of `width`."""
    seg = np.array(p1, float) - np.array(p0, float)
    t = np.clip(((x - p0[0]) * seg[0] + (y - p0[1]) * seg[1]) / max(seg @ seg, 1e-9), 0, 1)
    d = np.hypot(x - (p0[0] + t * seg[0]), y - (p0[1] + t * seg[1]))
    return np.clip(1 - d / width, 0, 1)


# --------------------------------------------------------------------------- particle sprites

def _rain(n, rng, count=4):
    x, y = _grid(n)
    out = []
    for _ in range(count):
        w = rng.uniform(0.05, 0.08)
        streak = np.clip(1 - np.abs(x) / w, 0, 1) * np.clip(1 - np.abs(y) / 0.95, 0, 1) ** 0.5
        streak *= np.clip(0.3 + (y + 1) / 2, 0, 1)  # brighter at the leading (bottom) end
        out.append(_rgba(np.array([200.0, 215, 235]), streak * 0.7))
    return out, {"blend": "alpha", "stretch": 6.0}


def _flake(x, y, rng, arms=6):
    """A six-armed star with side branches."""
    a = np.zeros_like(x)
    turn = rng.uniform(0, math.pi)
    length = rng.uniform(0.7, 0.9)
    branch = rng.uniform(0.3, 0.6)
    for k in range(arms):
        ang = turn + 2 * math.pi * k / arms
        tip = (math.cos(ang) * length, math.sin(ang) * length)
        a = np.maximum(a, _segment(x, y, (0, 0), tip, 0.08))
        mid = (tip[0] * branch, tip[1] * branch)
        for s in (-1, 1):
            b_ang = ang + s * 0.7
            end = (mid[0] + math.cos(b_ang) * 0.3, mid[1] + math.sin(b_ang) * 0.3)
            a = np.maximum(a, _segment(x, y, mid, end, 0.06))
    return a


def _snow(n, rng, count=8):
    x, y = _grid(n)
    out = []
    for i in range(count):
        if i < count // 2:  # half of them crisp flakes, half soft clumps
            a = _flake(x, y, rng)
        else:
            a = np.clip(1 - np.hypot(x, y) / rng.uniform(0.45, 0.7), 0, 1) ** 1.5
        out.append(_rgba(np.array([245.0, 248, 255]), np.clip(a * 1.2, 0, 1)))
    return out, {"blend": "alpha", "stretch": 1.0}


def _hail(n, rng, count=4):
    x, y = _grid(n)
    out = []
    for _ in range(count):
        r = rng.uniform(0.5, 0.75)
        d = np.hypot(x * rng.uniform(0.9, 1.1), y)
        a = np.clip((r - d) / 0.1, 0, 1)
        shine = np.clip(1 - np.hypot(x + 0.25, y + 0.25) / 0.3, 0, 1)
        out.append(_rgba(np.array([215.0, 228, 240])[None, None, :] + shine[:, :, None] * 40, a))
    return out, {"blend": "alpha", "stretch": 1.5}


def _leaf(n, rng, count=8):
    """One leaf tumbling: frames of it turning over (an animation)."""
    x, y = _grid(n)
    tone = np.array([(190, 90, 30), (200, 150, 40), (160, 50, 25)][int(rng.integers(0, 3))], float)
    out = []
    for f in range(count):
        t = 2 * math.pi * f / count
        squash = max(abs(math.cos(t)), 0.12)
        ang = 0.6 * math.sin(t)
        c, s = math.cos(ang), math.sin(ang)
        u = (x * c + y * s) / squash
        v = -x * s + y * c
        blade = np.clip(1 - np.hypot(u / 0.42, v / 0.8), 0, 1)
        vein = np.clip(1 - np.abs(u) / 0.05, 0, 1) * (np.abs(v) < 0.8)
        stem = _segment(x, y, (s * 0.8, c * 0.8), (s, c), 0.05)
        a = np.clip(np.maximum(blade * 4, stem), 0, 1)
        shade = 0.75 + 0.25 * math.cos(t)
        colour = tone * shade * (1 - vein[:, :, None] * 0.3)
        out.append(_rgba(colour, a))
    return out, {"blend": "alpha", "stretch": 1.0, "fps": 10, "loop": True}


def _ember(n, rng, count=4):
    x, y = _grid(n)
    out = []
    for _ in range(count):
        d = np.hypot(x, y * rng.uniform(0.8, 1.2))
        heat = np.clip(1 - d / rng.uniform(0.4, 0.8), 0, 1) ** 1.5
        out.append(_rgba(palette(heat, effects.FIRE), heat))
    return out, {"blend": "additive", "stretch": 1.0}


def _ash(n, rng, count=6):
    x, y = _grid(n)
    out = []
    for _ in range(count):
        ang = rng.uniform(0, math.pi)
        c, s = math.cos(ang), math.sin(ang)
        u, v = x * c + y * s, -x * s + y * c
        jag = value_noise(n, 4, rng)
        a = np.clip(1 - np.hypot(u / 0.7, v / 0.35) - (jag - 0.5) * 0.6, 0, 1)
        a = np.clip(a * 3, 0, 1)
        grey = rng.uniform(70, 140)
        out.append(_rgba(np.array([grey, grey, grey * 0.95]), a * 0.9))
    return out, {"blend": "alpha", "stretch": 1.0}


def _dust(n, rng, count=4):
    x, y = _grid(n)
    out = []
    for _ in range(count):
        a = np.clip(1 - np.hypot(x, y) / rng.uniform(0.6, 0.95), 0, 1) ** 2
        a *= 0.6 + 0.4 * value_noise(n, 3, rng)
        out.append(_rgba(np.array([196.0, 168, 120]), a * 0.6))
    return out, {"blend": "alpha", "stretch": 1.0}


def _fog(n, rng, count=4):
    x, y = _grid(n)
    out = []
    for _ in range(count):
        cloud = fbm(n, rng, 3, 4)
        a = np.clip(1 - np.hypot(x, y * 1.4), 0, 1) ** 1.2 * np.clip(cloud * 1.6 - 0.2, 0, 1)
        out.append(_rgba(np.array([220.0, 224, 228]), a * 0.7))
    return out, {"blend": "alpha", "stretch": 1.0}


def _bolt(rng, start, end, depth, out):
    """Midpoint displacement: a jagged line from start to end, with forks."""
    if depth == 0:
        out.append((start, end, 1.0))
        return
    mx, my = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
    length = math.hypot(end[0] - start[0], end[1] - start[1])
    mx += rng.normal() * length * 0.18
    mid = (mx, my)
    _bolt(rng, start, mid, depth - 1, out)
    _bolt(rng, mid, end, depth - 1, out)
    if depth >= 3 and rng.random() < 0.45:  # a fork, thinner
        fork = (mx + rng.uniform(-0.5, 0.5) * length, my + length * rng.uniform(0.3, 0.6))
        branch = []
        _bolt(rng, mid, fork, depth - 2, branch)
        out.extend((a, b, w * 0.5) for a, b, w in branch)


def _lightning(n, rng, count=8):
    """A bolt from the top that flashes, flickers once and fades (an animation)."""
    x, y = _grid(n)
    segs = []
    _bolt(rng, (rng.uniform(-0.3, 0.3), -1.0), (rng.uniform(-0.4, 0.4), 0.95), 6, segs)
    core = np.zeros_like(x)
    for a, b, w in segs:
        core = np.maximum(core, _segment(x, y, a, b, 0.018 * w + 0.004) * w)
    glow = np.zeros_like(x)
    for a, b, w in segs[::2]:
        glow = np.maximum(glow, _segment(x, y, a, b, 0.12 * w) * 0.5 * w)
    out = []
    levels = [1.0, 0.7, 0.15, 0.9, 0.5, 0.25, 0.1, 0.0][:count]
    for k in levels:
        heat = np.clip(core + glow * 0.6, 0, 1) * k
        colour = palette(np.clip(core, 0, 1), [(0, (120, 140, 255)), (1, (250, 250, 255))])
        out.append(_rgba(colour, heat))
    return out, {"blend": "additive", "fps": 20, "loop": False, "stretch": 1.0}


def _ripple(n, rng, count=8):
    """A raindrop's ring spreading on a puddle (an animation, seen from above)."""
    x, y = _grid(n)
    d = np.hypot(x, y)
    out = []
    for f in range(count):
        t = (f + 1) / count
        ring = np.clip(1 - np.abs(d - t * 0.9) / 0.05, 0, 1) + np.clip(1 - np.abs(d - t * 0.55) / 0.04, 0, 1) * 0.5
        out.append(_rgba(np.array([225.0, 235, 245]), np.clip(ring, 0, 1) * (1 - t) * 0.9))
    return out, {"blend": "alpha", "fps": 16, "loop": False, "stretch": 1.0}


def _splash(n, rng, count=6):
    frames, info = effects.splash(n, count, int(rng.integers(0, 1 << 30)))
    return frames, dict(info, stretch=1.0)


SPRITES = {"rain": _rain, "snow": _snow, "hail": _hail, "leaf": _leaf, "ember": _ember, "ash": _ash, "dust": _dust,
           "fog": _fog, "lightning": _lightning, "ripple": _ripple, "splash": _splash}
ANIMATED = {"leaf", "lightning", "ripple", "splash"}


def sprite(name, size=32, seed=0):
    """(frames, info): RGBA uint8 frames, variants or an animation (see the module doc)."""
    try:
        fn = SPRITES[name]
    except KeyError:
        raise ValueError(f"unknown weather sprite {name!r}: use one of {sorted(SPRITES)}") from None
    frames, info = fn(size, rng_for("weather", name, seed))
    info = dict(info, frames=len(frames), size=size, variants=name not in ANIMATED)
    info.setdefault("fps", 1)
    info.setdefault("loop", False)
    return frames, info


# --------------------------------------------------------------------------- looping overlays

def _streaks(n, rng, count, length, width, slant):
    """A tileable field of slanted streaks (or dots when length is small)."""
    yy, xx = np.mgrid[0:n, 0:n].astype(float)
    out = np.zeros((n, n))
    for _ in range(count):
        cx, cy = rng.uniform(0, n), rng.uniform(0, n)
        w = width * rng.uniform(0.7, 1.3)
        ln = length * rng.uniform(0.6, 1.4)
        bright = rng.uniform(0.4, 1.0)
        dx = (xx - cx + n / 2) % n - n / 2  # wrapped offsets: the field tiles
        dy = (yy - cy + n / 2) % n - n / 2
        u = dx - dy * slant
        out = np.maximum(out, np.clip(1 - np.abs(u) / w, 0, 1) * np.clip(1 - np.abs(dy) / max(ln, 1), 0, 1) * bright)
    return out


def overlay(name, size=256, frames=16, seed=0):
    """(frames, info): a tileable, looping screen overlay: rain, snow, fog,
    sand (blowing dust) or frost (a single-frame vignette of ice at the edges)."""
    rng = rng_for("weather-overlay", name, seed)
    n = size
    if name == "rain":
        # straight down, two tiles a loop (a sideways drift would not come back round in a loop:
        # the wind is for the 3D particles)
        field = _streaks(n, rng, n // 3, n * 0.12, 1.2, 0.0)
        out = [_rgba(np.array([205.0, 215, 230]), np.roll(field, int(2 * n * f / frames), 0) * 0.55)
               for f in range(frames)]
        return out, {"blend": "alpha", "fps": 24, "loop": True, "frames": frames, "size": n}
    if name == "snow":
        layers = []
        for k, (count, r) in enumerate(((n // 2, 1.2), (n // 5, 2.2), (n // 12, 3.4))):
            layers.append(_streaks(n, rng, count, r, r, 0.0))
        out = []
        for f in range(frames):
            a = np.zeros((n, n))
            for k, layer in enumerate(layers):  # nearer layers fall faster: 1, 2 and 3 tiles a loop
                shift_y = int(n * (k + 1) * f / frames)
                sway = int(3 * (k + 1) * math.sin(2 * math.pi * f / frames))
                a = np.maximum(a, np.roll(np.roll(layer, shift_y, 0), sway, 1))
            out.append(_rgba(np.array([248.0, 250, 255]), np.clip(a, 0, 1) * 0.9))
        return out, {"blend": "alpha", "fps": 15, "loop": True, "frames": frames, "size": n}
    if name in ("fog", "sand"):
        a1, a2 = fbm(n, rng, 3, 4), fbm(n, rng, 5, 3)
        colour = np.array([214.0, 218, 222]) if name == "fog" else np.array([200.0, 160, 110])
        speed = 1 if name == "fog" else 3
        out = []
        for f in range(frames):
            s1, s2 = int(n * f / frames), int(n * speed * f / frames)
            a = np.roll(a1, s1, 1) * 0.6 + np.roll(a2, s2, 1) * 0.4
            out.append(_rgba(colour, np.clip((a - 0.25) * (1.2 if name == "fog" else 1.5), 0, 0.85)))
        return out, {"blend": "alpha", "fps": 12, "loop": True, "frames": frames, "size": n}
    if name == "frost":
        x, y = _grid(n)
        edge = np.maximum(np.abs(x), np.abs(y)) ** 14 + (x * x + y * y) ** 6 * 0.05
        crystals = fbm(n, rng, 12, 3)
        a = np.clip(edge * 1.4 + (crystals - 0.5) * 0.5 * edge, 0, 0.9)
        colour = palette(crystals, [(0, (190, 215, 235)), (1, (250, 253, 255))])
        return [_rgba(colour, a)], {"blend": "alpha", "fps": 1, "loop": False, "frames": 1, "size": n}
    raise ValueError(f"unknown overlay {name!r}: use one of {OVERLAYS}")


OVERLAYS = ["rain", "snow", "fog", "sand", "frost"]


# --------------------------------------------------------------------------- presets

def _p(sprite_=None, density=0.0, fall=0.0, wind=(0.0, 0.0), size=0.0, sway=0.0, fog=0.0, fog_colour=(200, 205, 210),
       light=1.0, sky="day", ambient=None, overlay_=None, lightning=0.0, wet=0.0, snow=0.0, splash=None):
    return {"sprite": sprite_, "density": density, "fall": fall, "wind": list(wind), "size": size, "sway": sway,
            "fog": fog, "fog_colour": list(fog_colour), "light": light, "sky": sky, "ambient": ambient,
            "overlay": overlay_, "lightning": lightning, "wet": wet, "snow": snow, "splash": splash}


# density: particles per cubic metre round the camera; fall: metres a second; wind: (x, z) m/s;
# size: sprite size in metres; sway: side-to-side drift (m/s); fog: exponential fog density per
# metre; light: sunlight scale; lightning: mean strikes a minute; wet / snow: how wet or snowy
# the ground looks (0..1); splash: the sprite to play where a particle lands
PRESETS = {
    "clear": _p(sky="day"),
    "drizzle": _p("rain", 0.25, 6.0, (0.3, 0.0), 0.02, fog=0.008, light=0.75, sky="overcast", ambient="amb_rain",
                  wet=0.5, splash="ripple"),
    "rain": _p("rain", 0.8, 9.0, (1.0, 0.3), 0.025, fog=0.015, fog_colour=(150, 158, 168), light=0.6, sky="overcast",
               ambient="amb_rain", overlay_="rain", wet=0.9, splash="ripple"),
    "storm": _p("rain", 1.6, 12.0, (4.0, 1.0), 0.03, fog=0.025, fog_colour=(100, 106, 118), light=0.4, sky="storm",
                ambient="amb_rain", overlay_="rain", lightning=4.0, wet=1.0, splash="ripple"),
    "snow": _p("snow", 0.5, 1.2, (0.4, 0.2), 0.05, 0.5, fog=0.012, fog_colour=(220, 226, 235), light=0.8,
               sky="overcast", ambient="amb_wind", snow=0.8),
    "blizzard": _p("snow", 2.0, 2.5, (7.0, 1.5), 0.05, 1.5, fog=0.06, fog_colour=(225, 230, 238), light=0.6,
                   sky="overcast", ambient="amb_wind", overlay_="snow", snow=1.0),
    "hail": _p("hail", 0.6, 14.0, (1.0, 0.0), 0.03, fog=0.01, light=0.55, sky="storm", ambient="amb_rain", wet=0.7),
    "fog": _p("fog", 0.004, 0.0, (0.5, 0.0), 6.0, 0.2, fog=0.05, fog_colour=(200, 204, 208), light=0.7,
              sky="overcast", overlay_="fog"),
    "sandstorm": _p("dust", 0.4, 0.3, (9.0, 2.0), 0.3, 1.0, fog=0.05, fog_colour=(196, 160, 112), light=0.6,
                    sky="day", ambient="amb_wind", overlay_="sand"),
    "ashfall": _p("ash", 0.3, 0.8, (0.6, 0.2), 0.04, 0.6, fog=0.02, fog_colour=(110, 100, 96), light=0.5, sky="dusk"),
    "embers": _p("ember", 0.08, -0.8, (0.5, 0.0), 0.05, 0.6, fog=0.01, fog_colour=(80, 50, 40), light=0.6,
                 sky="night", ambient="amb_fire"),
    "autumn": _p("leaf", 0.02, 1.0, (1.5, 0.5), 0.12, 1.0, sky="day", ambient="amb_wind"),
}
NAMES = list(PRESETS)


def preset(name):
    """The preset as a plain (JSON-ready) dict."""
    try:
        return {k: (list(v) if isinstance(v, list) else v) for k, v in PRESETS[name].items()}
    except KeyError:
        raise ValueError(f"unknown weather {name!r}: use one of {NAMES}") from None


def lightning_times(name, seconds, seed=0):
    """When bolts strike over `seconds` (a Poisson process at the preset's rate)."""
    rate = PRESETS[name]["lightning"] / 60.0
    if rate <= 0:
        return []
    rng = rng_for("weather-strikes", name, seed)
    out, t = [], 0.0
    while True:
        t += rng.exponential(1.0 / rate)
        if t >= seconds:
            return out
        out.append(round(t, 3))


class Particles:
    """A box of weather particles that follows the camera: positions wrap
    round it, so the box always looks full. pos is (n, 3) metres in world
    space, vel (n, 3) m/s, variant (n,) which sprite variant to draw, size
    (n,) metres, and landed (n,) is set for the particles that wrapped from
    the bottom on the last step (where to play `splash`)."""

    def __init__(self, name, seed=0, box=(24.0, 14.0, 24.0), centre=(0.0, 0.0, 0.0), limit=6000):
        self.preset = preset(name)
        p = self.preset
        self.box = np.array(box, float)
        volume = float(np.prod(self.box))
        self.count = int(min(p["density"] * volume, limit)) if p["sprite"] else 0
        rng = rng_for("weather-particles", name, seed)
        self.rng = rng
        n = self.count
        self.centre = np.array(centre, float)
        self.pos = self.centre + (rng.random((n, 3)) - 0.5) * self.box
        jitter = rng.uniform(0.8, 1.2, n)
        self.vel = np.zeros((n, 3))
        self.vel[:, 0] = p["wind"][0] * jitter
        self.vel[:, 1] = -p["fall"] * jitter
        self.vel[:, 2] = p["wind"][1] * jitter
        _, info = sprite(p["sprite"], 8, seed) if p["sprite"] else ([], {"frames": 1})
        self.variant = rng.integers(0, max(info["frames"], 1), n)
        self.size = p["size"] * rng.uniform(0.7, 1.3, n)
        self.phase = rng.uniform(0, 2 * math.pi, n)
        self.landed = np.zeros(n, bool)
        self.t = 0.0

    def step(self, dt, centre=None):
        """Move by dt seconds, keeping the box round `centre` (the camera)."""
        if centre is not None:
            self.centre = np.array(centre, float)
        if not self.count:
            return self
        self.t += dt
        sway = self.preset["sway"]
        move = self.vel * dt
        if sway:
            move[:, 0] += np.sin(self.t * 1.3 + self.phase) * sway * dt
            move[:, 2] += np.cos(self.t * 1.1 + self.phase * 1.7) * sway * dt
        self.pos += move
        rel = self.pos - self.centre
        half = self.box / 2
        fell = rel[:, 1] < -half[1]
        rose = rel[:, 1] > half[1]
        self.landed = fell if self.preset["fall"] > 0 else rose
        wrapped = (rel + half) % self.box - half
        self.pos = self.centre + wrapped
        return self

    def to_dict(self):
        return {"pos": self.pos.round(3).tolist(), "variant": self.variant.tolist(),
                "size": self.size.round(3).tolist()}
