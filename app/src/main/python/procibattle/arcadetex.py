"""Atlas tiles of the arcade layout (the tower defence and shoot-em-up kits)
that no other atlas has. For tower defence: a worn creep path, a stone build
pad with corner marks, a spawn portal's swirl, a range ring (cut out), a
glowing core crystal, an upgrade badge of gold chevrons and dark arcane
stone with glowing runes. For the shoot-em-up: the hero's white and blue
livery, the foe's red and charcoal panels, the boss's violet armour,
cockpit glass, yellow and pink shots, a cyan laser, a green plasma orb, a
missile's body, an explosion, five power-up badges (weapon, shield, speed,
bomb and an extra life), a score gem, and the scrolling grounds seen from
above: deep ocean, forest canopy, city rooftops, a space station's deck, a
starfield, a nebula and asteroid rock, plus a boss's glowing eye. Needs
numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (n x n x 4 for cut-outs), u right and v down.
"""

import numpy as np

from . import atlas
from .lettering import rune
from .noise import fbm, mix, rgb, shade, speckle, worley
from .sitetex import _wear
from .urbantex import _cov, _fill, _text, _xy

C = atlas.ARCADE_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _paint(img, cov, colour):
    return mix(img, rgb(colour), np.clip(cov, 0, 1))


def _panels(n, rng, colour, k=2, seam=(30, 30, 34)):
    """Hull panels: k x k plates with dark seams and a rivet at each corner."""
    x, y = _xy(n)
    out = _tone(n, rng, colour, 0.9, 1.05, 3, 3)
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    plate = np.floor(x * k) + np.floor(y * k) * 3
    out = shade(out, 0.94 + 0.08 * ((plate * 0.37) % 1.0))
    edge = np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy))
    out = _paint(out, _cov(edge - 0.02, n), seam)
    for cx in (0.08, 0.92):
        for cy in (0.08, 0.92):
            out = _paint(out, _cov(np.hypot(fx - cx, fy - cy) - 0.03, n) * 0.8, seam)
    return out


def _star(x, y, cx, cy, r, points=5, inner=0.45):
    """Signed distance-ish of a star: negative inside."""
    a = np.arctan2(y - cy, x - cx) + np.pi / 2
    d = np.hypot(x - cx, y - cy)
    seg = np.pi / points
    t = np.abs(((a % (2 * seg)) - seg) / seg)                 # 1 at a point, 0 between points
    return d - r * (inner + (1 - inner) * t)


def _badge(n, rng, colour):
    """A round power-up badge: a coloured disc with a white rim and a highlight."""
    x, y = _xy(n)
    out = _fill(n, (30, 30, 40))
    d = np.hypot(x - 0.5, y - 0.5)
    out = _paint(out, _cov(d - 0.47, n), (240, 240, 245))
    disc = shade(_fill(n, colour), 0.8 + 0.4 * np.clip(1 - np.hypot(x - 0.4, y - 0.35) * 1.6, 0, 1))
    out = mix(out, disc, _cov(d - 0.41, n))
    out = _paint(out, _cov(np.hypot(x - 0.36, y - 0.3) - 0.07, n) * 0.7, (255, 255, 255))
    return out, x, y


# --------------------------------------------------------------------------- tower defence

def td_path(n, rng):
    """A creep path: packed earth with ruts along v, pebbles and scuffs."""
    x, y = _xy(n)
    out = _tone(n, rng, C["td_path"], 0.8, 1.1, 4, 8)
    for cx in (0.32, 0.68):                                     # ruts worn along the path
        out = shade(out, 1 - 0.12 * np.exp(-((x - cx) / 0.05) ** 2))
    f1 = worley(n, 10, rng)[0]
    out = _paint(out, np.clip(0.18 - f1, 0, 1) * 4 * (fbm(n, rng, 6, 2) > 0.55), (120, 110, 96))
    return _wear(out, rng, amount=0.2, bottom=False)


def build_pad(n, rng):
    """A square stone pad to build on: flagstones in a border, gold corner marks."""
    x, y = _xy(n)
    out = _tone(n, rng, C["build_pad"], 0.85, 1.05, 4, 6)
    border = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    out = shade(out, np.where(border < 0.1, 0.82, 1.0))
    out = _paint(out, _cov(np.abs(border - 0.1) - 0.008, n), (90, 86, 80))
    inner = (np.abs(x - 0.5) < 0.4) & (np.abs(y - 0.5) < 0.4)
    q = ((np.floor(x * 4) + np.floor(y * 4)) % 2)
    out[inner] = shade(out, 0.95 + 0.06 * q)[inner]
    for cx in (0.18, 0.82):
        for cy in (0.18, 0.82):
            sx, sy = np.sign(0.5 - cx), np.sign(0.5 - cy)
            arm = ((np.abs(y - cy) < 0.018) & ((x - cx) * sx > -0.02) & ((x - cx) * sx < 0.12)) | \
                  ((np.abs(x - cx) < 0.018) & ((y - cy) * sy > -0.02) & ((y - cy) * sy < 0.12))
            out[arm] = rgb((230, 190, 70))[0, 0]
    return _wear(out, rng, amount=0.2, bottom=False)


def spawn_swirl(n, rng):
    """A portal's swirl: violet arms spiralling into a bright middle."""
    x, y = _xy(n)
    dx, dy = x - 0.5, y - 0.5
    r = np.hypot(dx, dy)
    a = np.arctan2(dy, dx)
    arms = 0.5 + 0.5 * np.sin(a * 3 + r * 22 + fbm(n, rng, 3, 3) * 2)
    out = mix(_fill(n, (40, 10, 70)), rgb(C["spawn_swirl"]), arms[..., None] * np.clip(1.2 - r * 1.6, 0, 1)[..., None])
    return mix(out, rgb((250, 220, 255)), np.clip(0.25 - r, 0, 1)[..., None] * 3)


def range_ring(n, rng):
    """A tower's range: a thin bright ring and a faint dashed inner ring (cut out elsewhere)."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    out = np.zeros((n, n, 4))
    ring = _cov(np.abs(r - 0.47) - 0.015, n)
    a = np.arctan2(y - 0.5, x - 0.5)
    dash = _cov(np.abs(r - 0.42) - 0.006, n) * (np.sin(a * 24) > 0)
    cov = np.clip(ring + dash * 0.8, 0, 1)
    out[..., :3] = C["range_ring"]
    out[..., 3] = (cov > 0.4) * 255
    return out


def crystal_core(n, rng):
    """A glowing crystal: blue facets with bright edges and a white heart."""
    x, y = _xy(n)
    f1, f2, _ = worley(n, 4, rng)
    edge = np.clip(1 - (f2 - f1) * 6, 0, 1)
    out = shade(_fill(n, C["crystal_core"]), 0.7 + 0.5 * f1[..., None] / max(f1.max(), 1e-6))
    out = mix(out, rgb((230, 250, 255)), edge[..., None] * 0.8)
    return mix(out, rgb((255, 255, 255)), np.clip(0.35 - np.hypot(x - 0.5, y - 0.5), 0, 1)[..., None] * 2)


def upgrade_star(n, rng):
    """An upgrade badge: three gold chevrons over a gold star on dark blue."""
    x, y = _xy(n)
    out = _tone(n, rng, (30, 40, 80), 0.9, 1.05, 3, 3)
    out = _paint(out, _cov(_star(x, y, 0.5, 0.3, 0.2), n), C["upgrade_star"])
    for k in range(3):
        cy = 0.58 + k * 0.12
        chev = np.abs(y - (cy - 0.12 + np.abs(x - 0.5) * 0.5)) < 0.035
        chev &= np.abs(x - 0.5) < 0.3
        out[chev] = rgb(C["upgrade_star"])[0, 0]
    return out


def arcane_stone(n, rng):
    """Dark blue-grey stone blocks cut with glowing violet runes."""
    x, y = _xy(n)
    out = _tone(n, rng, C["arcane_stone"], 0.8, 1.1, 4, 6)
    fy = (y * 2) % 1.0
    off = (np.floor(y * 2) % 2) * 0.5
    fx = (x * 2 + off) % 1.0
    out = shade(out, np.where(np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy)) < 0.03, 0.55, 1.0))
    glow = np.zeros((n, n))
    for cx, cy in ((0.25, 0.25), (0.75, 0.75)):        # a ring round a rune, a different rune on each stone
        glow += _cov(np.abs(np.hypot(x - cx, y - cy) - 0.13) - 0.01, n)
        glow += _cov(rune(x, y, cx, cy, 0.15, rng) - 0.012, n)
    return _paint(out, np.clip(glow, 0, 1), (190, 120, 255))


# --------------------------------------------------------------------------- shoot-em-up

def hull_hero(n, rng):
    """The hero ship's livery: white panels with a blue stripe and a red pinstripe."""
    x, y = _xy(n)
    out = _panels(n, rng, C["hull_hero"], 2, (150, 156, 170))
    out[np.abs(y - 0.5) < 0.12] = shade(_fill(n, (40, 90, 200)), 0.9 + 0.15 * fbm(n, rng, 3, 2))[np.abs(y - 0.5) < 0.12]
    out[np.abs(y - 0.65) < 0.015] = rgb((210, 40, 40))[0, 0]
    return out


def hull_foe(n, rng):
    """An enemy's hull: red panels with one charcoal chevron."""
    x, y = _xy(n)
    out = _panels(n, rng, C["hull_foe"], 2, (40, 20, 24))
    chev = np.abs((y + np.abs(x - 0.5)) - 0.75) < 0.07
    out[chev] = shade(_fill(n, (44, 40, 44)), 0.9 + 0.2 * fbm(n, rng, 3, 2))[chev]
    return out


def hull_boss(n, rng):
    """A boss's armour: violet plates with heavy rivets and gold trim lines."""
    x, y = _xy(n)
    out = _panels(n, rng, C["hull_boss"], 3, (30, 16, 40))
    out = _paint(out, _cov(np.abs(y - 0.5) - 0.01, n), (200, 160, 60))
    return _wear(out, rng, dirt=(30, 20, 40), amount=0.15)


def cockpit(n, rng):
    """Tinted canopy glass with a bright highlight streak."""
    x, y = _xy(n)
    out = shade(_fill(n, C["cockpit"]), 0.7 + 0.5 * (1 - y)[..., None] + 0.1 * fbm(n, rng, 2, 2)[..., None])
    streak = np.exp(-((x - y * 0.6 - 0.15) / 0.05) ** 2)
    return mix(out, rgb((220, 240, 255)), streak[..., None] * 0.7)


def _glow_core(n, rng, colour, hot=(255, 255, 240), along=False):
    x, y = _xy(n)
    d = np.abs(y - 0.5) * 2 if along else np.hypot(x - 0.5, y - 0.5) * 2
    out = shade(_fill(n, colour), 0.7 + 0.3 * fbm(n, rng, 4, 2))
    return mix(out, rgb(hot), np.clip(1 - d * 1.4, 0, 1)[..., None])


def shot_yellow(n, rng):
    """A hero's shot: a yellow glow with a white-hot middle."""
    return _glow_core(n, rng, C["shot_yellow"])


def shot_pink(n, rng):
    """An enemy shot: a hot pink glow with a pale middle."""
    return _glow_core(n, rng, C["shot_pink"], (255, 230, 245))


def laser_cyan(n, rng):
    """A laser beam along u: a white core in a cyan glow."""
    return _glow_core(n, rng, C["laser_cyan"], (250, 255, 255), along=True)


def plasma_green(n, rng):
    """A plasma orb: swirling green with a pale heart."""
    x, y = _xy(n)
    out = _glow_core(n, rng, C["plasma_green"], (230, 255, 230))
    return shade(out, 0.85 + 0.25 * fbm(n, rng, 3, 3))


def missile_body(n, rng):
    """A missile's white body with a red band and black stencil marks."""
    x, y = _xy(n)
    out = _tone(n, rng, C["missile_body"], 0.9, 1.02, 3, 3)
    band = np.abs(x - 0.25) < 0.06
    out[band] = rgb((200, 30, 30))[0, 0]
    for k in range(3):
        mark = (np.abs(x - (0.55 + k * 0.12)) < 0.03) & (np.abs(y - 0.5) < 0.18)
        out[mark] = rgb((30, 30, 30))[0, 0]
    return out


def explosion(n, rng):
    """A fireball: white-yellow heart, orange billows, dark smoky edges."""
    x, y = _xy(n)
    t = np.clip(np.hypot(x - 0.5, y - 0.5) * 2 + (fbm(n, rng, 4, 4) - 0.5) * 0.6, 0, 1)
    out = np.where(t[..., None] < 0.3, mix(rgb((255, 250, 200)), rgb((255, 210, 80)), (t / 0.3)[..., None]),
                   mix(rgb((255, 200, 60)), rgb((200, 60, 20)), ((t - 0.3) / 0.7)[..., None]))
    return mix(out, rgb((70, 40, 30)), np.clip((t - 0.8) * 4, 0, 1)[..., None])


def power_weapon(n, rng):
    """A red power-up badge marked with a white P."""
    out, x, y = _badge(n, rng, C["power_weapon"])
    _text(out, "P", (255, 255, 255), 0.5, 0.52, 0.4, 0.45)
    return out


def power_shield(n, rng):
    """A blue power-up badge with a white shield."""
    out, x, y = _badge(n, rng, C["power_shield"])
    u, v = np.abs(x - 0.5), y - 0.3
    shield = (u < 0.16 * (1 - np.clip(v - 0.22, 0, 1) * 2.4)) & (v > 0) & (v < 0.42)
    out[shield] = rgb((250, 250, 255))[0, 0]
    return out


def power_speed(n, rng):
    """A green power-up badge with two white arrows."""
    out, x, y = _badge(n, rng, C["power_speed"])
    for cx in (0.38, 0.58):
        arrow = (np.abs(y - 0.5) < 0.18 - (x - cx) * 1.2) & (x > cx - 0.03) & (x < cx + 0.12)
        out[arrow & (np.abs(y - 0.5) > 0.18 - (x - cx + 0.07) * 1.2)] = rgb((250, 255, 250))[0, 0]
    return out


def power_bomb(n, rng):
    """A gold power-up badge with a black bomb and a lit fuse."""
    out, x, y = _badge(n, rng, C["power_bomb"])
    out = _paint(out, _cov(np.hypot(x - 0.48, y - 0.56) - 0.17, n), (30, 30, 34))
    fuse = (np.abs(x - 0.6 - (0.38 - y) * 0.5) < 0.02) & (y > 0.28) & (y < 0.42)
    out[fuse] = rgb((240, 230, 200))[0, 0]
    return _paint(out, _cov(np.hypot(x - 0.66, y - 0.26) - 0.04, n), (255, 120, 40))


def power_life(n, rng):
    """A pink power-up badge with a white heart."""
    out, x, y = _badge(n, rng, C["power_life"])
    u, v = (x - 0.5) / 0.22, (0.56 - y) / 0.22
    heart = (u * u + (v - np.sqrt(np.abs(u))) ** 2) < 1.0
    out[heart] = rgb((255, 250, 252))[0, 0]
    return out


def score_gem(n, rng):
    """A faceted gem: mint green triangles, bright on top."""
    x, y = _xy(n)
    k = np.floor(x * 4) + np.floor(y * 4)
    upper = ((x * 4) % 1.0) + ((y * 4) % 1.0) < 1.0
    tone = 0.75 + 0.35 * (((k * 0.41) + upper * 0.3) % 1.0)
    out = shade(_fill(n, C["score_gem"]), tone)
    return mix(out, rgb((255, 255, 255)), np.clip(0.3 - y, 0, 1)[..., None])


def ocean_deep(n, rng):
    """Deep sea from high above: dark blue with long swell lines and foam flecks."""
    x, y = _xy(n)
    out = shade(_fill(n, C["ocean_deep"]), 0.8 + 0.3 * fbm(n, rng, 3, 4))
    swell = np.sin((y + fbm(n, rng, 2, 3) * 0.3) * np.pi * 10)
    out = shade(out, 1 + 0.08 * swell)
    foam = (fbm(n, rng, 8, 3) > 0.72) & (swell > 0.6)
    out[foam] = mix(out, rgb((200, 230, 240)), 0.6)[foam]
    return out


def canopy_top(n, rng):
    """A forest from above: round tree crowns, lit on one side, dark gaps between."""
    x, y = _xy(n)
    f1, f2, cell = worley(n, 6, rng)
    out = shade(_fill(n, C["canopy_top"]), 0.55 + 0.6 * np.clip(1 - f1 * 1.6, 0, 1))
    hue = ((cell * 0.618) % 1.0)[..., None]
    out = mix(out, shade(out, 1.25) * np.array([1.0, 1.05, 0.7]), hue * 0.35)
    return out + speckle(n, rng, 8)[:, :, None]


def rooftops(n, rng):
    """A city block from above: flat roofs of different greys with vents and AC units."""
    x, y = _xy(n)
    k = 3
    cx, cy = np.floor(x * k), np.floor(y * k)
    tone = 0.75 + 0.4 * (((cx * 0.37 + cy * 0.71 + rng.uniform()) % 1.0))
    out = shade(_fill(n, C["rooftops"]), tone * (0.95 + 0.08 * fbm(n, rng, 6, 2)))
    fx, fy = (x * k) % 1.0, (y * k) % 1.0
    edge = np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy))
    out = shade(out, np.where(edge < 0.05, 0.55, 1.0))
    unit = (np.abs(fx - 0.7) < 0.1) & (np.abs(fy - 0.3) < 0.08)
    out[unit] = rgb((200, 204, 208))[0, 0]
    vent = np.hypot(fx - 0.3, fy - 0.65) < 0.06
    out[vent] = rgb((50, 52, 56))[0, 0]
    return out


def station_deck(n, rng):
    """A space station's deck: grey plates, yellow-black edge bands and blue light strips."""
    x, y = _xy(n)
    out = _panels(n, rng, C["station_deck"], 2, (50, 54, 60))
    strip = np.abs(x - 0.5) < 0.02
    out[strip] = rgb((120, 200, 255))[0, 0]
    band = y < 0.08
    hz = ((x + y) * 8 % 1.0) < 0.5
    out[band & hz] = rgb((230, 190, 40))[0, 0]
    out[band & ~hz] = rgb((30, 30, 30))[0, 0]
    return out


def starfield(n, rng):
    """Black space with stars of different brightness."""
    out = _fill(n, C["starfield"])
    m = max(4, n * n // 90)
    ys, xs = rng.integers(0, n, m), rng.integers(0, n, m)
    b = rng.uniform(80, 255, m)
    out[ys, xs] = np.stack([b, b, np.minimum(255, b * 1.1)], axis=1)
    big = rng.integers(0, m, max(1, m // 12))
    for i in big:
        for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            out[(ys[i] + dy) % n, (xs[i] + dx) % n] = (b[i] * 0.6,) * 3
    return out


def nebula(n, rng):
    """A nebula: violet and teal clouds with a few stars."""
    a, b = fbm(n, rng, 3, 5), fbm(n, rng, 2, 4)
    out = mix(_fill(n, (10, 8, 24)), rgb(C["nebula"]), np.clip(a * 1.6 - 0.4, 0, 1)[..., None])
    out = mix(out, rgb((40, 120, 130)), np.clip(b * 1.8 - 0.9, 0, 1)[..., None])
    stars = rng.random((n, n)) > 0.993
    out[stars] = (230, 230, 255)
    return out


def asteroid(n, rng):
    """Asteroid rock: grey-brown with craters."""
    x, y = _xy(n)
    out = _tone(n, rng, C["asteroid"], 0.7, 1.15, 4, 10)
    f1 = worley(n, 5, rng)[0]
    crater = np.clip(0.3 - f1, 0, 1) / 0.3
    return shade(out, 1 - 0.35 * crater + 0.2 * np.clip(crater - 0.85, 0, 1) * 6)


def boss_eye(n, rng):
    """A boss's eye: a red glowing iris with a black slit."""
    x, y = _xy(n)
    d = np.hypot(x - 0.5, y - 0.5)
    out = mix(rgb((255, 230, 120)), rgb(C["boss_eye"]), np.clip(d * 2.4, 0, 1)[..., None])
    out = shade(out, 0.9 + 0.2 * fbm(n, rng, 6, 2))
    slit = (np.abs(x - 0.5) < 0.04 * (1 - np.abs(y - 0.5) * 2)) & (np.abs(y - 0.5) < 0.38)
    out[slit] = rgb((20, 0, 0))[0, 0]
    return out


PAINTERS = {k: v for k, v in globals().items() if k in C}
