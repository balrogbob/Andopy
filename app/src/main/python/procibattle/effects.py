"""Animated effect sprites: explosions, smoke, fire, flashes, splashes, sparks, dust, shield flares and breaks,
fireworks (six burst styles and the rocket that carries them), water ripples, wakes and foam, and trails
(smoke, vapour, magic and a blade's slash). Trails marked tile="v" repeat along their length; ribbon()
builds the 3D strip to stretch one along a path.

Needs numpy. Each effect returns a list of RGBA frames (uint8, size x size)
and a dict of playback hints: frames per second, whether it loops, and the
blend mode that suits it ("alpha" for smoke and dust, "additive" for flashes,
sparks and fire, which look best added onto the scene).

    frames, info = effects.make("explosion", size=128, seed=3)
    sheet = effects.sheet(frames)          # frames side by side, one image
"""

import math

import numpy as np

from .noise import palette, rng_for, value_noise

FIRE = [(0.0, (60, 20, 10)), (0.25, (170, 40, 10)), (0.5, (240, 110, 20)), (0.75, (255, 200, 70)),
        (1.0, (255, 250, 220))]


def _grid(n):
    c = (np.arange(n) + 0.5) / n * 2 - 1
    x, y = np.meshgrid(c, c)  # y grows downwards (image space)
    return x, y


def _rgba(colour, alpha):
    return np.clip(np.concatenate([colour, alpha[:, :, None] * 255], axis=2), 0, 255).astype(np.uint8)


def _noise_stack(n, rng, periods=(4, 8, 16), weights=(0.55, 0.3, 0.15)):
    return [value_noise(n, p, rng) for p in periods], weights


def _turbulence(layers, weights, shift_x=0, shift_y=0):
    out = 0.0
    for layer, w in zip(layers, weights):
        out = out + np.roll(np.roll(layer, int(shift_y), 0), int(shift_x), 1) * w
    return out


def _blob_field(x, y, blobs, t):
    """Sum of soft spheres that move outwards and grow with time t in [0, 1]."""
    field = np.zeros(x.shape)
    for bx, by, br, speed in blobs:
        cx, cy = bx * (0.2 + speed * t), by * (0.2 + speed * t) - 0.25 * t  # drift up as it burns
        r = br * (0.5 + 0.5 * (1 - (1 - t) ** 2))
        d2 = ((x - cx) ** 2 + (y - cy) ** 2) / max(r * r, 1e-6)
        field = np.maximum(field, np.clip(1 - d2, 0, 1))
    return field


def explosion(size=128, frames=16, seed=0):
    rng = rng_for("fx-explosion", seed)
    x, y = _grid(size)
    x, y = x * 0.8, y * 0.8  # zoom in: the fireball fills more of the frame
    layers, weights = _noise_stack(size, rng)
    blobs = [(rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.5), rng.uniform(0.4, 0.6), rng.uniform(0.15, 0.45))
             for _ in range(8)] + [(0.0, 0.0, 0.75, 0.0)]
    out = []
    for f in range(frames):
        t = f / (frames - 1)
        turb = _turbulence(layers, weights, f * size / 40, -f * size / 25)
        field = _blob_field(x, y, blobs, t) * (0.65 + 0.7 * turb)
        heat = np.clip(field * 1.6 - t * 1.25, 0, 1)
        smoke = np.clip(field * 1.4, 0, 1)
        fire = palette(heat, FIRE)
        grey = 40 + 60 * turb[:, :, None] * np.ones(3)
        colour = np.where((heat > 0.05)[:, :, None], fire, grey)
        alpha = np.clip(smoke * 1.6, 0, 1) * (1 - t ** 2.5)
        alpha = np.maximum(alpha, (heat > 0.05) * 1.0 * (1 - t ** 3))
        out.append(_rgba(colour, alpha))
    return out, {"fps": 20, "loop": False, "blend": "alpha"}


def smoke(size=96, frames=16, seed=0, colour=(70, 70, 72)):
    rng = rng_for("fx-smoke", seed)
    x, y = _grid(size)
    layers, weights = _noise_stack(size, rng, (3, 6, 12))
    blobs = [(rng.uniform(-0.5, 0.5), rng.uniform(-0.2, 0.6), rng.uniform(0.45, 0.7), rng.uniform(0.1, 0.35))
             for _ in range(6)]
    out = []
    for f in range(frames):
        t = f / (frames - 1)
        turb = _turbulence(layers, weights, f * size / 50, -f * size / 30)
        field = _blob_field(x, y + 0.4 * t, blobs, t) * (0.6 + 0.8 * turb)
        alpha = np.clip(field * 2.2, 0, 1) * (1 - t) ** 1.1 * 0.9
        shade = (0.75 + 0.45 * turb - 0.25 * (y + 1) / 2)[:, :, None]
        out.append(_rgba(np.array(colour, float) * shade, alpha))
    return out, {"fps": 12, "loop": False, "blend": "alpha"}


def dust(size=96, frames=12, seed=0):
    f, info = smoke(size, frames, seed + 1000, colour=(150, 124, 90))
    return f, dict(info, fps=16)


def fire(size=96, frames=16, seed=0):
    """Looping flames: the noise scrolls exactly one period over the loop."""
    rng = rng_for("fx-fire", seed)
    x, y = _grid(size)
    layers, weights = _noise_stack(size, rng, (4, 8, 16))
    # teardrop envelope: wide at the bottom, pointed at the top
    shape = np.clip(1 - (x / (0.55 * np.clip((y + 1.1) / 1.8, 0.05, 1))) ** 2, 0, 1) * np.clip((0.95 - y) * 3, 0, 1) \
        * np.clip((y + 0.9) * 1.2, 0, 1)
    out = []
    for f in range(frames):
        turb = _turbulence(layers, weights, 0, -f * size / frames)
        sway = _turbulence(layers, weights, size // 3, -f * size / frames)  # bends the flame sideways
        xs = np.clip(((x + (sway - 0.5) * 0.5 * (1 - (y + 1) / 2) + 1) / 2 * size).astype(int), 0, size - 1)
        bent = np.take_along_axis(shape, xs, axis=1)
        heat = np.clip(bent * (0.25 + 1.3 * turb) - (1 - (y + 1) / 2) * 0.3, 0, 1)
        colour = palette(heat, FIRE)
        alpha = np.clip(heat * 2.2, 0, 1)
        out.append(_rgba(colour, alpha))
    return out, {"fps": 16, "loop": True, "blend": "additive"}


def muzzle_flash(size=64, frames=4, seed=0):
    rng = rng_for("fx-flash", seed)
    x, y = _grid(size)
    ang = np.arctan2(y, x)
    d = np.sqrt(x * x + y * y)
    out = []
    for f in range(frames):
        t = f / max(frames - 1, 1)
        points = int(rng.integers(5, 8))
        spikes = 0.22 + 0.78 * np.abs(np.cos(ang * points / 2 + rng.uniform(0, math.pi))) ** 6
        r = (1 - t * 0.6) * spikes
        heat = np.clip(1 - d / np.maximum(r, 1e-3), 0, 1) ** 0.8 * (1 - t * 0.7)
        out.append(_rgba(palette(heat, FIRE), np.clip(heat * 1.8, 0, 1)))
    return out, {"fps": 30, "loop": False, "blend": "additive"}


def _splat(canvas, alpha, cx, cy, radius, colour, strength=1.0):
    n = canvas.shape[0]
    r = max(radius, 0.6)
    x0, x1 = int(max(cx - 3 * r, 0)), int(min(cx + 3 * r + 1, n))
    y0, y1 = int(max(cy - 3 * r, 0)), int(min(cy + 3 * r + 1, n))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    g = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r)) * strength
    a = alpha[y0:y1, x0:x1]
    canvas[y0:y1, x0:x1] = canvas[y0:y1, x0:x1] * (1 - g[:, :, None]) + np.array(colour, float) * g[:, :, None]
    alpha[y0:y1, x0:x1] = a + g * (1 - a)


def _particles(size, frames, rng, count, speed, gravity, colour_fn, radius_fn, spread=math.pi, up=True,
               streak=False, origin=(0.5, 0.75)):
    """Simple ballistic particles drawn as soft dots (or streaks)."""
    angle = (-math.pi / 2 if up else 0.0) + rng.uniform(-spread / 2, spread / 2, count)
    v = rng.uniform(0.4, 1.0, count) * speed
    vx, vy = np.cos(angle) * v, np.sin(angle) * v
    life = rng.uniform(0.6, 1.0, count)
    out = []
    for f in range(frames):
        t = f / (frames - 1)
        canvas = np.zeros((size, size, 3))
        alpha = np.zeros((size, size))
        for i in range(count):
            if t > life[i]:
                continue
            k = t / life[i]
            px = (origin[0] + vx[i] * t) * size
            py = (origin[1] + vy[i] * t + 0.5 * gravity * t * t) * size
            col, strength = colour_fn(k, i)
            rad = radius_fn(k, i) * size
            if streak:
                for s in range(4):  # trail behind the particle
                    tt = max(t - s * 0.015, 0)
                    qx = (origin[0] + vx[i] * tt) * size
                    qy = (origin[1] + vy[i] * tt + 0.5 * gravity * tt * tt) * size
                    _splat(canvas, alpha, qx, qy, rad * (1 - s * 0.2), col, strength * (1 - s * 0.25))
            else:
                _splat(canvas, alpha, px, py, rad, col, strength)
        out.append(_rgba(canvas, alpha))
    return out


def splash(size=96, frames=14, seed=0):
    rng = rng_for("fx-splash", seed)
    radius = rng.uniform(0.012, 0.03, 80)

    def colour(k, i):
        return (200 + 55 * (1 - k), 225 + 30 * (1 - k), 255), 0.9 * (1 - k ** 2)

    frames_ = _particles(size, frames, rng, 80, 1.1, 2.2, colour, lambda k, i: radius[i] * (1 + k), spread=0.9,
                         origin=(0.5, 0.85))
    return frames_, {"fps": 20, "loop": False, "blend": "alpha"}


def sparks(size=64, frames=10, seed=0):
    rng = rng_for("fx-sparks", seed)

    def colour(k, i):
        return tuple(palette(np.array([1 - k * 0.7]), FIRE)[0]), 1.0 - k

    frames_ = _particles(size, frames, rng, 28, 0.9, 1.0, colour, lambda k, i: 0.012, spread=math.pi * 1.4,
                         streak=True, origin=(0.5, 0.6))
    return frames_, {"fps": 24, "loop": False, "blend": "additive"}


def debris(size=96, frames=14, seed=0):
    rng = rng_for("fx-debris", seed)
    tones = rng.uniform(40, 110, 40)

    def colour(k, i):
        return (tones[i], tones[i] * 0.9, tones[i] * 0.8), 1.0 if k < 0.8 else (1 - k) * 5

    frames_ = _particles(size, frames, rng, 40, 1.0, 2.4, colour, lambda k, i: 0.015, spread=1.6,
                         origin=(0.5, 0.75))
    return frames_, {"fps": 20, "loop": False, "blend": "alpha"}


def impact(size=48, frames=6, seed=0):
    """Bullet impact: a quick puff of dust plus a spark."""
    puff, _ = dust(size, frames, seed)
    flash, _ = muzzle_flash(size, frames, seed)
    out = []
    for p, fl in zip(puff, flash):
        a1, a2 = p[:, :, 3:4] / 255.0, fl[:, :, 3:4] / 255.0 * 0.6
        col = p[:, :, :3] * (1 - a2) + fl[:, :, :3] * a2
        out.append(np.concatenate([col, np.maximum(a1, a2) * 255], axis=2).astype(np.uint8))
    return out, {"fps": 24, "loop": False, "blend": "alpha"}


def scorch(size=128, seed=0):
    """A single-frame scorch-mark decal for the ground."""
    rng = rng_for("fx-scorch", seed)
    x, y = _grid(size)
    d = np.sqrt(x * x + y * y)
    n = value_noise(size, 6, rng) * 0.6 + value_noise(size, 16, rng) * 0.4
    a = np.clip((0.85 - d - (n - 0.5) * 0.6) * 2.5, 0, 1) * 0.85
    colour = np.zeros((size, size, 3)) + np.array([22.0, 18.0, 16.0]) * (0.7 + 0.6 * n[:, :, None])
    return [_rgba(colour, a)], {"fps": 1, "loop": False, "blend": "alpha", "decal": True}


def tracer(size=64, seed=0):
    """A single-frame tracer streak (pointing right; rotate it to the bullet's heading)."""
    x, y = _grid(size)
    core = np.exp(-(y / 0.035) ** 2) * np.clip((x + 1) / 2, 0, 1) ** 1.5
    colour = palette(core, [(0, (255, 120, 30)), (0.6, (255, 210, 90)), (1, (255, 255, 230))])
    return [_rgba(colour, np.clip(core * 1.5, 0, 1))], {"fps": 1, "loop": False, "blend": "additive"}


SHIELD = [(0.0, (10, 30, 120)), (0.3, (30, 90, 230)), (0.6, (80, 180, 255)), (0.85, (170, 230, 255)),
          (1.0, (240, 252, 255))]


def shield_flare(size=96, frames=12, seed=0):
    """A blue sphere of flame where something strikes a shield: a bright core that swells into a ball
    whose rim burns in flickering tongues licking outwards, then fades (additive)."""
    rng = rng_for("fx-shield-flare", seed)
    x, y = _grid(size)
    x, y = x * 1.15, y * 1.15
    d = np.sqrt(x * x + y * y)
    ang = np.arctan2(y, x)
    layers, weights = _noise_stack(size, rng, (8, 16, 32), (0.5, 0.32, 0.18))
    out = []
    for f in range(frames):
        t = f / max(frames - 1, 1)
        r = 0.28 + 0.42 * (1 - (1 - t) ** 2)                  # the ball swells fast, then slows
        # flame noise in polar space, scrolled outwards: tongues that lick off the rim
        u = ((ang / math.tau + 0.5) * 2 * size).astype(int) % size
        v = ((d * 0.3 - t * 0.8) * size).astype(int) % size
        turb = sum(layer[v, u] * w for layer, w in zip(layers, weights))
        out_of = np.clip((d - r) / (0.9 * r + 0.08), 0, 1)   # 0 at the rim, 1 a flame's length out
        tongues = np.clip((turb - 0.35) * 3.0 - out_of * 1.6, 0, 1) * (d > r * 0.7)
        ball = np.clip(1 - (d / max(r, 1e-3)) ** 2, 0, 1)
        rim = np.exp(-((d - r * 0.95) / (0.09 * r + 0.02)) ** 2)
        core = np.exp(-(d / (0.25 * (1 - t) + 0.05)) ** 2) * (1 - t)
        heat = np.clip(ball * (0.3 + 0.35 * turb) + rim * 0.7 + tongues + core, 0, 1) * (1 - t ** 1.6)
        out.append(_rgba(palette(heat, SHIELD), np.clip(heat * 1.8, 0, 1)))
    return out, {"fps": 20, "loop": False, "blend": "additive"}


def shield_break(size=128, frames=16, seed=0):
    """A shield giving way: a blue ring bursting outwards and shards of light flying off (additive)."""
    rng = rng_for("fx-shield-break", seed)
    x, y = _grid(size)
    d = np.sqrt(x * x + y * y)

    def colour(k, i):
        return tuple(palette(np.array([1 - k * 0.8]), SHIELD)[0]), 1.0 - k

    shards = _particles(size, frames, rng, 40, 0.55, 0.0, colour, lambda k, i: 0.02 * (1 - k * 0.5),
                        spread=math.tau, streak=True, origin=(0.5, 0.5))
    out = []
    for f, sh in enumerate(shards):
        t = f / max(frames - 1, 1)
        ring = np.exp(-((d - (0.25 + 0.7 * t)) / (0.05 + 0.05 * t)) ** 2) * (1 - t)
        heat = np.clip(ring + np.exp(-(d / 0.3) ** 2) * (1 - t) ** 3, 0, 1)
        a1 = np.clip(heat * 1.6, 0, 1)
        a2 = sh[:, :, 3] / 255.0
        col = palette(heat, SHIELD) * a1[:, :, None] + sh[:, :, :3] * a2[:, :, None]
        a = np.clip(a1 + a2, 0, 1)
        out.append(_rgba(col / np.maximum(a, 1e-3)[:, :, None], a))
    return out, {"fps": 20, "loop": False, "blend": "additive"}



# --------------------------------------------------------------------------- fireworks

FIREWORK_COLOURS = [(255, 70, 60), (80, 200, 255), (120, 255, 120), (255, 220, 80), (230, 120, 255),
                    (255, 255, 255), (255, 150, 40)]
GOLD = (255, 190, 90)


def _glow(canvas, alpha, px, py, rad, colour, strength):
    """Additive soft dot (fireworks are light, so overlapping stars brighten)."""
    n = canvas.shape[0]
    r = max(rad, 0.6)
    x0, x1 = int(max(px - 3 * r, 0)), int(min(px + 3 * r + 1, n))
    y0, y1 = int(max(py - 3 * r, 0)), int(min(py + 3 * r + 1, n))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    g = np.exp(-((xx - px) ** 2 + (yy - py) ** 2) / (2 * r * r)) * strength
    canvas[y0:y1, x0:x1] += np.array(colour, float) * g[:, :, None]
    alpha[y0:y1, x0:x1] = np.maximum(alpha[y0:y1, x0:x1], g)


def _burst_dirs(rng, style, count):
    """2D launch velocities of the stars: a sphere seen from the side (peony), a tilted ring, or a palm's
    few heavy arms."""
    if style == "ring":
        a = np.linspace(0, math.tau, count, endpoint=False) + rng.uniform(0, math.tau)
        tilt = rng.uniform(0.3, 1.0)
        spin = rng.uniform(0, math.pi)
        x, y = np.cos(a), np.sin(a) * tilt
        return x * math.cos(spin) - y * math.sin(spin), x * math.sin(spin) + y * math.cos(spin)
    if style == "palm":
        a = np.linspace(-math.pi, 0, count) + rng.uniform(-0.1, 0.1, count)
        return np.cos(a) * 0.9, np.sin(a) * 0.9
    z = rng.uniform(-1, 1, count)                                   # points on a sphere, projected
    a = rng.uniform(0, math.tau, count)
    r = np.sqrt(1 - z * z)
    return r * np.cos(a), r * np.sin(a)


def firework(size=128, frames=24, seed=0, style="peony"):
    """A shell bursting: stars fly out against drag, fall and fade. Styles: peony (coloured stars),
    willow (long drooping gold trails), ring (a tilted hoop), crossette (stars that split in four),
    chrysanthemum (stars that leave streaks) and palm (a few heavy arms). Additive, on black."""
    rng = rng_for("fx-firework", style, seed)
    count = {"peony": 70, "willow": 60, "ring": 36, "crossette": 18, "chrysanthemum": 70, "palm": 7}[style]
    dx, dy = _burst_dirs(rng, style, count)
    speed = rng.uniform(0.85, 1.0, count) * (0.78 if style != "palm" else 0.7)
    drag = 2.6 if style != "willow" else 3.6
    grav = 0.18 if style != "willow" else 0.32
    main = rng.pick(FIREWORK_COLOURS) if hasattr(rng, "pick") else FIREWORK_COLOURS[int(rng.integers(7))]
    second = FIREWORK_COLOURS[int(rng.integers(len(FIREWORK_COLOURS)))]
    tails = {"willow": 9, "chrysanthemum": 6, "palm": 10}.get(style, 2)
    tail_colour = GOLD if style in ("willow", "palm") else None

    def pos(t, i, ox=0.5, oy=0.45, vx=None, vy=None):
        vx = dx[i] * speed[i] if vx is None else vx
        vy = dy[i] * speed[i] if vy is None else vy
        k = (1 - math.exp(-drag * t)) / drag * 2.2
        return (ox + vx * k) * size, (oy + vy * k + grav * t * t) * size

    out = []
    for f in range(frames):
        t = (f + 1) / frames
        canvas = np.zeros((size, size, 3))
        alpha = np.zeros((size, size))
        flash = max(0.0, 1 - t * 6)                                 # the bang at the start
        if flash:
            _glow(canvas, alpha, size * 0.5, size * 0.45, size * 0.08 * (1 + t * 4), (255, 245, 220), flash)
        fade = (1 - t) ** 0.6 if style not in ("willow", "palm") else (1 - t) ** 0.35
        for i in range(count):
            col = main if (i % 3 or style in ("willow", "palm")) else second
            if style in ("willow", "palm"):
                col = GOLD if i % 2 else main
            flick = 0.7 + 0.3 * math.sin(f * 2.3 + i * 1.7)       # stars twinkle
            if style == "crossette" and t > 0.45:                     # the split
                ox, oy = pos(0.45, i)
                for j in range(4):
                    a = j * math.pi / 2 + i
                    tt = t - 0.45
                    px, py = pos(tt, i, ox / size, oy / size, math.cos(a) * 0.35, math.sin(a) * 0.35)
                    for s in range(3):
                        qx, qy = pos(max(tt - s * 0.02, 0), i, ox / size, oy / size, math.cos(a) * 0.22,
                                     math.sin(a) * 0.22)
                        _glow(canvas, alpha, qx, qy, size * 0.008, col, fade * flick * (1 - s * 0.3))
                continue
            for s in range(tails):
                ts = max(t - s * (0.025 if tails > 2 else 0.015), 0.0)
                px, py = pos(ts, i)
                c = tail_colour if (tail_colour and s > 0) else col
                strength = fade * flick * (1 - s / (tails + 1)) * (1.6 if style == "palm" else 1)
                rad = size * (0.009 if style != "palm" else 0.013) * (1 - s * 0.05)
                _glow(canvas, alpha, px, py, rad, c, strength)
        out.append(_rgba(np.clip(canvas, 0, 255), np.clip(alpha * 1.4, 0, 1)))
    return out, {"fps": 20, "loop": False, "blend": "additive"}


def rocket(size=96, frames=16, seed=0):
    """A shell climbing on a crackling spark trail, bottom to top (play it, then a burst at the top)."""
    rng = rng_for("fx-rocket", seed)
    wob = rng.uniform(-0.04, 0.04)
    sparks_ = [(rng.uniform(-1, 1), rng.uniform(0, 1)) for _ in range(40)]
    out = []
    for f in range(frames):
        t = (f + 1) / frames
        canvas = np.zeros((size, size, 3))
        alpha = np.zeros((size, size))
        head = 0.95 - t * 0.85
        hx = 0.5 + wob * t
        for s in range(12):                                          # the bright tail
            yy = head + s * 0.03
            if yy < 1.0:
                _glow(canvas, alpha, hx * size - wob * s * 0.3 * size / 10, yy * size, size * 0.012 * (1 - s / 14),
                      FIRE[-1][1] if s < 3 else GOLD, 1 - s / 13)
        for sx, sy in sparks_:                                       # sparks falling off it
            yy = head + sy * (0.95 - head)
            age = sy
            px = hx + sx * 0.04 * age
            if yy < 1.0:
                _glow(canvas, alpha, px * size, (yy + age * age * 0.05) * size, size * 0.006, GOLD,
                      (1 - age) * (0.5 + 0.5 * math.sin(f * 3.1 + sx * 9)))
        out.append(_rgba(np.clip(canvas, 0, 255), np.clip(alpha * 1.4, 0, 1)))
    return out, {"fps": 24, "loop": False, "blend": "additive"}


# --------------------------------------------------------------------------- water

WATER_FOAM = (236, 246, 252)


def ripple(size=96, frames=16, seed=0):
    """Rings spreading on still water, seen from above; three rings stagger so it loops."""
    rng = rng_for("fx-ripple", seed)
    x, y = _grid(size)
    wob = value_noise(size, 6, rng)
    d = np.sqrt(x * x + y * y) + (wob - 0.5) * 0.03
    out = []
    for f in range(frames):
        a = np.zeros((size, size))
        for k in range(3):
            r = ((f / frames) + k / 3) % 1.0
            w = 0.025 + 0.03 * r
            a = np.maximum(a, np.exp(-((d - r * 0.92) / w) ** 2) * (1 - r) ** 1.2)
        colour = np.zeros((size, size, 3)) + np.array(WATER_FOAM, float)
        out.append(_rgba(colour, np.clip(a * 0.9, 0, 1)))
    return out, {"fps": 12, "loop": True, "blend": "alpha"}


def wake(size=128, frames=16, seed=0):
    """A boat's V-shaped wake, seen from above, the bow at the top centre: two foam arms and churned water
    down the middle, scrolling so it loops."""
    rng = rng_for("fx-wake", seed)
    x, y = _grid(size)
    layers, weights = _noise_stack(size, rng, (4, 8, 16))
    v = (y + 1) / 2                                                   # 0 at the bow, 1 astern
    out = []
    for f in range(frames):
        turb = _turbulence(layers, weights, 0, f * size / frames)
        arm = np.exp(-((np.abs(x) - v * 0.62) / (0.035 + v * 0.06)) ** 2)
        churn = np.exp(-(x / (0.06 + v * 0.18)) ** 2) * np.clip(v * 3, 0, 1)
        a = np.clip((arm * 0.9 + churn * 0.8) * (0.45 + 0.9 * turb) * (1 - v * 0.7), 0, 1)
        colour = np.zeros((size, size, 3)) + np.array(WATER_FOAM, float) * (0.92 + 0.08 * turb[:, :, None])
        out.append(_rgba(colour, a))
    return out, {"fps": 16, "loop": True, "blend": "alpha"}


def foam_trail(size=64, frames=16, seed=0):
    """A churned foam strip (a propeller's wash, a swimmer's trail) that tiles along v and loops."""
    rng = rng_for("fx-foam-trail", seed)
    x, y = _grid(size)
    layers, weights = _noise_stack(size, rng, (6, 12, 24), (0.5, 0.33, 0.17))
    out = []
    for f in range(frames):
        turb = _turbulence(layers, weights, 0, f * size / frames)
        band = np.exp(-(x / 0.45) ** 4)
        a = np.clip(band * (turb * 1.6 - 0.25), 0, 1)
        colour = np.zeros((size, size, 3)) + np.array(WATER_FOAM, float)
        out.append(_rgba(colour, a))
    return out, {"fps": 16, "loop": True, "blend": "alpha", "tile": "v"}


# --------------------------------------------------------------------------- trails

def smoke_trail(size=64, frames=16, seed=0):
    """A billowing smoke ribbon (behind a rocket, a wounded plane, a cart) that tiles along v and loops."""
    rng = rng_for("fx-smoke-trail", seed)
    x, y = _grid(size)
    layers, weights = _noise_stack(size, rng, (3, 6, 12))
    out = []
    for f in range(frames):
        turb = _turbulence(layers, weights, 0, f * size / frames)
        edge = np.abs(x) + (turb - 0.5) * 0.5
        a = np.clip((0.75 - edge) * 2.2, 0, 1) * (0.5 + 0.6 * turb)
        shade = (0.65 + 0.5 * turb)[:, :, None]
        out.append(_rgba(np.array([88.0, 86, 84]) * shade + np.zeros((size, size, 3)), np.clip(a, 0, 1) * 0.85))
    return out, {"fps": 12, "loop": True, "blend": "alpha", "tile": "v"}


def contrail(size=64, seed=0):
    """A thin vapour trail, a soft white line that tiles along v (stretch it behind an aircraft)."""
    rng = rng_for("fx-contrail", seed)
    x, _ = _grid(size)
    n = value_noise(size, 4, rng)
    a = np.exp(-(x / (0.12 + 0.05 * n)) ** 2) * (0.6 + 0.4 * n)
    colour = np.zeros((size, size, 3)) + np.array([246.0, 248, 252])
    return [_rgba(colour, np.clip(a, 0, 1))], {"fps": 1, "loop": False, "blend": "alpha", "tile": "v"}


def magic_trail(size=64, frames=12, seed=0):
    """A glowing ribbon with sparkles drifting along it (a wand, a spirit, a thrown spell); tiles along v,
    loops, additive."""
    rng = rng_for("fx-magic-trail", seed)
    x, y = _grid(size)
    hue = [(80, 160, 255), (200, 110, 255), (110, 255, 170), (255, 200, 90)][int(rng.integers(4))]
    motes = [(rng.uniform(-0.5, 0.5), rng.uniform(0, 1), rng.uniform(0.5, 1)) for _ in range(14)]
    out = []
    for f in range(frames):
        t = f / frames
        core = np.exp(-(x / (0.16 + 0.05 * np.sin((y + t * 2) * math.pi * 2))) ** 2)
        canvas = np.array(hue, float) * core[:, :, None] * 0.8 + np.array([255.0, 255, 255]) * \
            (np.exp(-(x / 0.05) ** 2) * 0.7)[:, :, None]
        alpha = np.clip(core, 0, 1)
        for mx, my, b in motes:
            py = ((my + t) % 1.0) * size
            for dy in (-size, 0):
                _glow(canvas, alpha, (0.5 + mx * 0.5) * size, py + dy, size * 0.02, (255, 255, 255),
                      b * (0.5 + 0.5 * math.sin(f * 1.9 + mx * 13)))
        out.append(_rgba(np.clip(canvas, 0, 255), np.clip(alpha, 0, 1)))
    return out, {"fps": 16, "loop": True, "blend": "additive", "tile": "v"}


def slash(size=96, frames=8, seed=0):
    """A blade's swoosh: a crescent sweeping round, bright at its leading edge, fading behind (additive)."""
    rng = rng_for("fx-slash", seed)
    x, y = _grid(size)
    d = np.sqrt(x * x + y * y)
    ang = np.arctan2(y, x)
    tint = [(255, 255, 255), (180, 220, 255), (255, 210, 150)][int(rng.integers(3))]
    out = []
    for f in range(frames):
        t = (f + 1) / frames
        lead = -math.pi * 0.85 + t * math.pi * 1.4
        behind = (lead - ang + math.pi) % math.tau - math.pi          # radians behind the leading edge
        sweep = np.clip(1 - behind / 1.6, 0, 1) * (behind >= 0)
        band = np.exp(-((d - 0.7) / (0.04 + 0.1 * sweep)) ** 2)
        heat = band * sweep ** 1.5 * max(0.0, 1 - max(0.0, t - 0.6) * 2.2)
        colour = np.array(tint, float) * np.ones((size, size, 3))
        out.append(_rgba(colour, np.clip(heat * 1.5, 0, 1)))
    return out, {"fps": 24, "loop": False, "blend": "additive"}


def ribbon(points, widths, up=(0.0, 1.0, 0.0), tile=1.0):
    """A 3D trail mesh through `points` (oldest first) for a tiling trail sprite: returns
    (positions [n*2][3], uvs [n*2][2], triangles [(i, j, k)]). Each point gets a pair of vertices
    widths[i] apart, across the path and square to `up` (pass the camera's forward to face it);
    v runs along the trail, one texture repeat every `tile` metres, u across it."""
    pts = np.asarray(points, float)
    n = len(pts)
    if n < 2:
        raise ValueError("a ribbon needs at least two points")
    widths = np.broadcast_to(np.asarray(widths, float), (n,))
    fwd = np.gradient(pts, axis=0)
    side = np.cross(fwd, np.asarray(up, float))
    side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-9)
    run = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]) / tile
    pos, uvs, tris = [], [], []
    for i in range(n):
        h = side[i] * widths[i] / 2
        pos += [tuple(pts[i] - h), tuple(pts[i] + h)]
        uvs += [(0.0, float(run[i])), (1.0, float(run[i]))]
        if i:
            a, b, c, d = 2 * i - 2, 2 * i - 1, 2 * i, 2 * i + 1
            tris += [(a, c, b), (b, c, d)]
    return pos, uvs, tris

EFFECTS = {
    "explosion": explosion, "smoke": smoke, "dust": dust, "fire": fire, "muzzle_flash": muzzle_flash,
    "splash": splash, "sparks": sparks, "debris": debris, "impact": impact, "scorch": scorch, "tracer": tracer,
    "shield_flare": shield_flare, "shield_break": shield_break,
    "firework_peony": lambda **k: firework(style="peony", **k),
    "firework_willow": lambda **k: firework(style="willow", **k),
    "firework_ring": lambda **k: firework(style="ring", **k),
    "firework_crossette": lambda **k: firework(style="crossette", **k),
    "firework_chrysanthemum": lambda **k: firework(style="chrysanthemum", **k),
    "firework_palm": lambda **k: firework(style="palm", **k),
    "rocket": rocket, "ripple": ripple, "wake": wake, "foam_trail": foam_trail, "smoke_trail": smoke_trail,
    "contrail": contrail, "magic_trail": magic_trail, "slash": slash,
}
SINGLE_FRAME = {"scorch", "tracer", "contrail"}


def make(name, size=None, seed=0, frames=None):
    """(frames, info) for effect `name`; size and frame count default per effect."""
    try:
        fn = EFFECTS[name]
    except KeyError:
        raise ValueError(f"unknown effect {name!r}: use one of {sorted(EFFECTS)}") from None
    kwargs = {"seed": seed}
    if size:
        kwargs["size"] = size
    if frames and name not in SINGLE_FRAME:
        kwargs["frames"] = frames
    frames_, info = fn(**kwargs)
    info = dict(info, frames=len(frames_), size=frames_[0].shape[0])
    return frames_, info


def sheet(frames, columns=None):
    """Lay frames out left to right (wrapping after `columns`) on a transparent image."""
    n = len(frames)
    columns = columns or n
    rows = (n + columns - 1) // columns
    h, w = frames[0].shape[:2]
    out = np.zeros((rows * h, columns * w, 4), dtype=np.uint8)
    for i, f in enumerate(frames):
        r, c = divmod(i, columns)
        out[r * h:(r + 1) * h, c * w:(c + 1) * w] = f
    return out
