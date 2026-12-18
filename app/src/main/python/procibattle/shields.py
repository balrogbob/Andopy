"""Shields and force fields: a hex-cell bubble mesh, shield state for ships and spells, and 2D sprites.

Two kinds of shield share one state machine (Shield):

* "ship": an oval bubble round a spacecraft, invisible until struck. It
  soaks damage, recharges after a quiet spell (`delay` seconds), collapses
  at zero and comes back up once it has recharged to `restore` of its
  capacity.
* "spell": a ward the caster raises with cast(). It lasts `duration`
  seconds or until it soaks `capacity` damage, then needs `cooldown`
  seconds before it can be cast again.

Both remember their recent hits as directions on the unit sphere (local to
the shield), with an age, so a renderer can ripple and flash the hex grid
where each blow landed, and both queue events ("up", "hit", "break",
"down") for sounds and effects:

    from procibattle import shields
    s = shields.Shield.ship(capacity=120)
    passed = s.absorb(30, shields.local_dir(hit_point, ship_pos, radii=s.radii))
    s.step(dt)
    for ev in s.pop_events(): ...        # ("hit", dir) -> sfx "shield_hit", effect "shield_flare"

hex_sphere() builds the bubble: the dual of an icosphere, so the cells are
hexagons (and twelve pentagons). Every cell is a triangle fan whose colour
attribute carries r = rim (0 at the cell's centre, 1 on its edges; a
shader draws the grid lines with a smoothstep on it) and g = a random value
per cell (for shimmer). fit_box() sizes an oval round a model's bounds and
bubble_sprite() draws a hex bubble for 2D games. Needs numpy.
"""

import math

import numpy as np

from .noise import rng_for

BLUE = (80, 170, 255)
SOUNDS = {"ship": {"up": "shield_up", "hit": "shield_hit", "break": "shield_down", "down": None},
          "spell": {"up": "ward_cast", "hit": "ward_hit", "break": "ward_break", "down": None}}
EFFECTS = {"hit": "shield_flare", "break": "shield_break"}
MAX_HITS = 8
HIT_LIFE = 0.9


# --------------------------------------------------------------------------- the bubble mesh

def _icosphere(level):
    t = (1 + 5 ** 0.5) / 2
    verts = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
             (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
             (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11),
             (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    verts = [np.array(v, float) / np.linalg.norm(v) for v in verts]
    for _ in range(level):
        mids, out = {}, []

        def mid(a, b):
            key = (min(a, b), max(a, b))
            if key not in mids:
                m = verts[a] + verts[b]
                verts.append(m / np.linalg.norm(m))
                mids[key] = len(verts) - 1
            return mids[key]
        for a, b, c in faces:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            out += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = out
    return np.array(verts), np.array(faces)


_HEX_CACHE = {}


def hex_sphere(level=3, seed=0):
    """The hex-cell unit sphere -> dict of numpy arrays: positions and normals (n, 3) float32,
    uvs (n, 2), colors (n, 4) (r rim, g per-cell random, b 0, a 1), indices (m,) uint32 (triangles,
    wound outwards) and the number of cells. Level 3 has 642 cells, level 2 162, level 1 42."""
    key = (level, seed)
    if key in _HEX_CACHE:
        return _HEX_CACHE[key]
    verts, faces = _icosphere(level)
    cent = verts[faces].sum(axis=1)
    cent /= np.linalg.norm(cent, axis=1)[:, None]
    around = [[] for _ in verts]
    for f, tri in enumerate(faces):
        for v in tri:
            around[v].append(f)
    rng = rng_for("shields", "hex", level, seed)
    pos, col, idx = [], [], []
    for v, fs in enumerate(around):
        c = verts[v]
        # order the corners round the centre so the fan winds outwards
        u = np.cross(c, (0, 0, 1) if abs(c[2]) < 0.9 else (1, 0, 0))
        u /= np.linalg.norm(u)
        w = np.cross(c, u)
        fs = sorted(fs, key=lambda f: math.atan2(cent[f] @ w, cent[f] @ u))
        base = len(pos)
        shade = rng.random()
        pos.append(c)
        col.append((0.0, shade, 0.0, 1.0))
        for f in fs:
            pos.append(cent[f])
            col.append((1.0, shade, 0.0, 1.0))
        k = len(fs)
        for i in range(k):
            idx += [base, base + 1 + i, base + 1 + (i + 1) % k]
    pos = np.array(pos, np.float32)
    uvs = np.stack([np.arctan2(pos[:, 0], pos[:, 2]) / (2 * math.pi) + 0.5,
                    np.arcsin(np.clip(pos[:, 1], -1, 1)) / math.pi + 0.5], axis=1).astype(np.float32)
    out = {"positions": pos, "normals": pos.copy(), "uvs": uvs, "colors": np.array(col, np.float32),
           "indices": np.array(idx, np.uint32), "cells": len(verts)}
    # the fans must face outwards: flip if the first triangle's normal points in
    a, b, c = pos[out["indices"][:3]]
    if np.cross(b - a, c - a) @ a < 0:
        out["indices"] = out["indices"].reshape(-1, 3)[:, ::-1].reshape(-1).copy()
    _HEX_CACHE[key] = out
    return out


def fit_box(lo, hi, margin=1.1, flat=0.35):
    """(centre, radii) of an oval that wraps a model whose bounds are lo..hi. A box's corners poke out
    of an oval with its half-extents, so each radius is the half-extent times 1.4; no radius is less
    than `flat` of the largest, so flat ships still get a rounded bubble."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    centre = (lo + hi) / 2
    half = np.maximum((hi - lo) / 2, 1e-3) * 1.4 * margin
    half = np.maximum(half, half.max() * flat)
    return tuple(float(v) for v in centre), tuple(float(v) for v in half)


def fit_points(points, margin=1.1, flat=0.35):
    """fit_box over a set of points (a mesh's vertices)."""
    p = np.asarray(points, float).reshape(-1, 3)
    return fit_box(p.min(axis=0), p.max(axis=0), margin, flat)


def local_dir(point, centre, basis=None, radii=(1.0, 1.0, 1.0)):
    """Where a world point lies on a shield, as a unit direction in the shield's own frame: `basis` is
    the 3x3 rotation that takes local axes to world (columns are the local x, y, z), radii the oval's."""
    d = np.asarray(point, float) - np.asarray(centre, float)
    if basis is not None:
        d = np.asarray(basis, float).T @ d
    d = d / np.asarray(radii, float)
    n = np.linalg.norm(d)
    return tuple(float(v) for v in (d / n if n > 1e-9 else np.array((0.0, 0.0, 1.0))))


def surface_point(direction, centre=(0, 0, 0), basis=None, radii=(1.0, 1.0, 1.0)):
    """The world point on the oval for a local unit direction (inverse of local_dir)."""
    p = np.asarray(direction, float) * np.asarray(radii, float)
    if basis is not None:
        p = np.asarray(basis, float) @ p
    return tuple(float(v) for v in p + np.asarray(centre, float))


# --------------------------------------------------------------------------- shield state

class Shield:
    """Shield state; see the module docstring. `value` is the charge left, `hits` the recent blows as
    [direction, age, strength] (strength 0..1 from the damage against capacity)."""

    def __init__(self, kind="ship", capacity=100.0, regen=10.0, delay=3.0, restore=0.25, duration=8.0,
                 cooldown=10.0, radii=(1.0, 1.0, 1.0), centre=(0.0, 0.0, 0.0), colour=BLUE, idle=None,
                 absorb=1.0):
        if kind not in ("ship", "spell"):
            raise ValueError(f"unknown shield kind {kind!r}: use 'ship' or 'spell'")
        self.kind = kind
        self.capacity = float(capacity)
        self.regen, self.delay, self.restore = float(regen), float(delay), float(restore)
        self.duration, self.cooldown = float(duration), float(cooldown)
        self.radii, self.centre, self.colour = tuple(radii), tuple(centre), tuple(colour)
        self.idle = (0.0 if kind == "ship" else 0.35) if idle is None else idle
        self.absorb_share = float(absorb)     # the share of each blow the shield takes (1 = all of it)
        self.up = kind == "ship"
        self.value = self.capacity if self.up else 0.0
        self.quiet = 99.0                     # seconds since the last hit
        self.left = 0.0                       # a ward's remaining time
        self.cool = 0.0                       # a ward's cooldown
        self.rise = 1.0 if self.up else 0.0   # 0..1 as it comes up (for a fade-in)
        self.hits = []
        self.events = []

    @classmethod
    def ship(cls, capacity=100.0, regen=None, delay=3.0, **kw):
        """A ship's shield: recharges at a tenth of its capacity a second after `delay` quiet seconds."""
        return cls("ship", capacity, capacity / 10 if regen is None else regen, delay, **kw)

    @classmethod
    def spell(cls, capacity=40.0, duration=8.0, cooldown=12.0, **kw):
        """A shield spell (ward): cast() raises it for `duration` seconds or `capacity` damage."""
        return cls("spell", capacity, 0.0, 0.0, duration=duration, cooldown=cooldown, **kw)

    # ---- queries
    @property
    def fraction(self):
        return self.value / self.capacity if self.capacity else 0.0

    @property
    def ready(self):
        """A ward that can be cast now."""
        return self.kind == "spell" and not self.up and self.cool <= 0

    @property
    def cooldown_left(self):
        return max(0.0, self.cool)

    def glow(self):
        """How visible the bubble is overall, 0..1: the idle level while up (a ward fades as it runs
        out), plus a flash from fresh hits."""
        base = self.idle * self.rise if self.up else 0.0
        if self.up and self.kind == "spell" and self.duration:
            base *= 0.5 + 0.5 * min(1.0, self.left / min(2.0, self.duration))
        flash = max((h[2] * (1 - h[1] / HIT_LIFE) for h in self.hits), default=0.0)
        return min(1.0, base + 0.3 * flash)

    # ---- actions
    def cast(self):
        """Raise a ward; False if it is up already or cooling down."""
        if not self.ready:
            return False
        self.up, self.value, self.left, self.rise = True, self.capacity, self.duration, 0.0
        self.events.append(("up", None))
        return True

    def drop(self):
        """Let the shield down at once (a ward dispelled, a ship's shield switched off)."""
        if self.up:
            self.up = False
            self.cool = self.cooldown if self.kind == "spell" else 0.0
            self.events.append(("down", None))

    def hit(self, direction=(0.0, 0.0, 1.0), strength=0.5):
        """Show a blow at a local direction without draining the shield."""
        self.hits.append([tuple(direction), 0.0, max(0.1, min(1.0, strength))])
        del self.hits[:-MAX_HITS]

    def absorb(self, damage, direction=(0.0, 0.0, 1.0)):
        """Soak `damage` landing from local unit `direction`; returns the damage that gets through."""
        if not self.up or damage <= 0:
            return damage
        share = damage * self.absorb_share
        take = min(self.value, share)
        self.value -= take
        self.quiet = 0.0
        self.hit(direction, 0.35 + 1.3 * take / max(self.capacity, 1e-6))
        self.events.append(("hit", tuple(direction)))
        if self.value <= 1e-6:
            self.value = 0.0
            self.up = False
            self.cool = self.cooldown if self.kind == "spell" else 0.0
            self.events.append(("break", tuple(direction)))
        return damage - take

    def step(self, dt):
        self.quiet += dt
        self.rise = min(1.0, self.rise + dt * 4)
        for h in self.hits:
            h[1] += dt
        self.hits = [h for h in self.hits if h[1] < HIT_LIFE]
        if self.kind == "ship":
            if self.quiet >= self.delay and self.value < self.capacity:
                self.value = min(self.capacity, self.value + self.regen * dt)
            if not self.up and self.value >= self.capacity * self.restore:
                self.up, self.rise = True, 0.0
                self.events.append(("up", None))
        else:
            if self.up:
                self.left -= dt
                if self.left <= 0:
                    self.drop()
            elif self.cool > 0:
                self.cool -= dt

    def pop_events(self):
        """The events since the last call, as (name, direction or None): "up", "hit", "break", "down"."""
        ev, self.events = self.events, []
        return ev

    def sound(self, event):
        """The sfx name for an event of this kind of shield (None for none)."""
        return SOUNDS[self.kind].get(event)


# --------------------------------------------------------------------------- 2D

def _hex_edge(px, py, scale):
    """Distance (in cell units) from each point to the nearest edge of a flat hex grid."""
    sx, sy = 1.0, math.sqrt(3)
    x, y = px * scale, py * scale
    ax, ay = np.mod(x, sx) - sx / 2, np.mod(y, sy) - sy / 2
    bx, by = np.mod(x - sx / 2, sx) - sx / 2, np.mod(y - sy / 2, sy) - sy / 2
    use_a = ax * ax + ay * ay < bx * bx + by * by
    gx, gy = np.abs(np.where(use_a, ax, bx)), np.abs(np.where(use_a, ay, by))
    hexd = np.maximum(gx * sx / math.hypot(sx, sy) + gy * sy / math.hypot(sx, sy), gx)
    return 0.5 - hexd


def bubble_sprite(size=128, colour=BLUE, cells=7.0, strength=1.0, hit=None, seed=0):
    """An RGBA (size, size, 4) uint8 hex bubble for 2D games: a clear middle, a bright rim and a faint
    hex grid bent round the sphere. `hit` = (x, y) in -1..1 lights the grid up round that spot."""
    n = size
    g = (np.arange(n) + 0.5) / n * 2 - 1
    x, y = np.meshgrid(g, g)
    r2 = x * x + y * y
    inside = r2 < 1
    z = np.sqrt(np.clip(1 - r2, 0, 1))
    # bend the grid round the sphere: cells shrink towards the rim
    k = 1.0 / (z + 0.6)
    edge = _hex_edge(x * k, y * k, cells / 2)
    lines = np.clip(1 - edge / 0.08, 0, 1) ** 2
    fres = (1 - z) ** 2.2
    a = 0.08 + 0.55 * fres + 0.25 * lines * (0.35 + fres)
    if hit is not None:
        d = np.hypot(x - hit[0], y - hit[1])
        spot = np.exp(-(d / 0.45) ** 2)
        a = a + spot * (0.25 + 0.75 * lines)
    hl = np.exp(-(((x + 0.35) / 0.25) ** 2 + ((y + 0.45) / 0.15) ** 2)) * 0.45   # a soft highlight
    a = np.clip((a + hl) * strength, 0, 1) * inside
    rim = np.clip((np.sqrt(r2) - 0.94) / 0.06, 0, 1)
    a *= 1 - rim
    c = np.asarray(colour, float)
    white = np.clip(lines * 0.4 + fres * 0.3 + hl * 2, 0, 1)[..., None]
    rgb = c * (1 - white) + 255 * white
    img = np.zeros((n, n, 4), np.uint8)
    img[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    img[..., 3] = (a * 255).astype(np.uint8)
    return img
