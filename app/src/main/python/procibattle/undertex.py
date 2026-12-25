"""Atlas tiles of the undersea layout (the undersea kit) that no other atlas
has. Pressure hulls (white, orange, yellow and teal panels, bolted and
streaked; one grown over with weed), see-through dome and tunnel glass in
its frame (cut-out: the panes are holes, with a few glints on them), an
acrylic sphere, lit windows seen from the sea, a wheel hatch, a moon pool's
lit water, syntactic foam, ballast concrete, zinc anodes; the deep floor
(silt, manganese nodules, pillow basalt, cut ore), vents (chimney sulphide,
bacterial mats, tubeworm plumes, the smoke of a black smoker) and what
farms under water (oyster trays, kelp lines, fish net). Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 (or 4) float image, u right and v down.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, palette, rgb, shade, speckle, worley
from .urbantex import _fill, _xy

C = atlas.UNDERSEA_COLOURS


def _done(img):
    return np.clip(img, 0, 255)


def _cut(img, keep):
    return np.concatenate([_done(img), np.where(keep, 255.0, 0.0)[..., None]], -1)


def _tone(n, rng, colour, low=0.9, high=1.06, period=4, grain=3):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


# --------------------------------------------------------------------------- hulls

def _hull(name, weed=0.0):
    def paint(n, rng):
        """Bolted hull panels, streaks under the seams, a green bloom where nobody scrubs."""
        x, y = _xy(n)
        out = _tone(n, rng, C[name], 0.92, 1.05, 3)
        streak = fbm(n, rng, 6, 4, stretch=(1, 8))
        out = shade(out, 1.03 - 0.12 * np.clip(streak - 0.5, 0, 1) * 2 * y)
        seam = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))  # one panel to the tile
        out[seam < 0.012] *= 0.74
        out[(seam >= 0.012) & (seam < 0.024)] *= 1.05
        k = 12
        bolt = np.hypot((x * k) % 1 - 0.5, (y * k) % 1 - 0.5) < 0.2
        ends = np.minimum(np.minimum(np.floor(x * k), k - 1 - np.floor(x * k)),
                          np.minimum(np.floor(y * k), k - 1 - np.floor(y * k))) == 0
        out[bolt & ends] *= 0.84
        bloom = np.clip(fbm(n, rng, 4, 5) - 0.74 + weed + 0.06 * y, 0, 1)
        out = mix(out, rgb((84, 112, 84)), np.clip(bloom * 4, 0, 0.85))
        if weed:
            crust = fbm(n, rng, 14, 3) > 0.66
            out[crust] = (176, 170, 156)
        return _done(out)
    paint.__name__ = name
    return paint


base_white = _hull("base_white")
base_orange = _hull("base_orange")
base_yellow = _hull("base_yellow")
base_teal = _hull("base_teal")
base_dark = _hull("base_dark")
base_overgrown = _hull("base_overgrown", 0.34)


def dome_pane(n, rng):
    """Dome glazing (cut-out): a frame round each of four panes, a glint across them, the rest clear."""
    x, y = _xy(n)
    fx, fy = (x * 2) % 1, (y * 2) % 1
    e = np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy))
    frame = e < 0.055
    out = _fill(n, C["dome_pane"])
    out[frame & (e < 0.02)] *= 0.72
    t = fx + fy
    glint = ((np.abs(t - 0.62) < 0.035) | (np.abs(t - 0.75) < 0.014)) & (e > 0.12) & (fy < 0.7)
    out[glint] = (190, 232, 240)
    return _cut(out, frame | glint)


def tunnel_glass(n, rng):
    """A glass corridor's wall (cut-out): a hoop at each end, a rail, glints along it."""
    x, y = _xy(n)
    frame = (np.minimum(x, 1 - x) < 0.06) | (np.minimum(y, 1 - y) < 0.03)
    out = _fill(n, C["tunnel_glass"])
    out[frame & (np.minimum(x, 1 - x) < 0.02)] *= 0.7
    glint = (np.abs(y - 0.3 - 0.02 * np.sin(x * 9)) < 0.012) & (np.abs(x - 0.45) < 0.24)
    out[glint] = (196, 236, 242)
    return _cut(out, frame | glint)


def acrylic(n, rng):
    """A sub's thick acrylic sphere: deep blue-green, a big soft highlight, a dark lower edge."""
    x, y = _xy(n)
    out = palette(y, [(0.0, (150, 206, 214)), (0.35, (70, 138, 156)), (0.75, (28, 72, 92)), (1.0, (16, 44, 60))])
    r = np.hypot((x - 0.34) * 1.2, y - 0.24)
    return _done(mix(out, rgb((232, 248, 250)), np.clip(1 - r / 0.16, 0, 1) * 0.8) + speckle(n, rng, 2)[:, :, None])


def hull_window(n, rng):
    """Round windows in a white hull with lamplight behind them, two rows of two."""
    x, y = _xy(n)
    out = _tone(n, rng, C["base_white"], 0.94, 1.03, 3)
    fx, fy = (x * 2) % 1 - 0.5, (y * 2) % 1 - 0.5
    r = np.hypot(fx, fy)
    out[(r < 0.36)] = (92, 104, 112)
    out[(r < 0.36) & (r > 0.33)] = (150, 160, 166)
    lit = r < 0.29
    warm = palette(fy + 0.5, [(0.2, (255, 240, 190)), (0.8, (240, 180, 96))])
    out[lit] = warm[lit]
    out[lit & (np.abs(fx - 0.06) < 0.05) & (fy > -0.05)] = (120, 84, 50)
    return _done(out)


def lit_window(n, rng):
    """A long window lit from within: a lamp, shelves of jars, a desk (unlit)."""
    x, y = _xy(n)
    out = palette(y, [(0.0, (255, 246, 206)), (0.6, (252, 214, 146)), (1.0, (226, 170, 108))])
    for sy in (0.38, 0.66):  # shelves of jars and boxes
        out[np.abs(y - sy) < 0.014] = (132, 92, 62)
        for k in range(9):
            cx, h = 0.06 + k * 0.11 + rng.uniform(-0.02, 0.02), rng.uniform(0.05, 0.13)
            tone = ((116, 150, 150), (178, 96, 70), (150, 130, 96))[k % 3]
            out[(np.abs(x - cx) < rng.uniform(0.018, 0.034)) & (y > sy - 0.014 - h) & (y < sy - 0.014)] = tone
    out[(y > 0.8)] = (150, 106, 72)  # a desk along the glass
    glow_ = np.clip(1 - np.hypot(x - 0.5, (y - 0.16) * 1.4) / 0.3, 0, 1)
    out = mix(out, rgb((255, 255, 240)), glow_ * 0.8)
    frame = (np.minimum(y, 1 - y) < 0.07) | (np.minimum((x * 2) % 1, 1 - (x * 2) % 1) < 0.05)
    out[frame] = (58, 66, 72)
    return _done(out)


def wheel_hatch(n, rng):
    """A round pressure hatch with a wheel and six dogs."""
    x, y = _xy(n)
    dx, dy = x - 0.5, y - 0.5
    r, a = np.hypot(dx, dy), np.arctan2(dy, dx)
    out = _tone(n, rng, (112, 122, 128), 0.94, 1.04, 3)
    door = r < 0.44
    out[door] = np.array(C["wheel_hatch"], float) * (1.05 - 0.25 * y[door])[:, None]
    out[(r < 0.44) & (r > 0.4)] = (52, 58, 62)
    dog = (r > 0.3) & (r < 0.4) & (np.abs((a / (2 * np.pi) * 6) % 1 - 0.5) < 0.09)
    out[dog] = (70, 76, 80)
    wheel = (np.abs(r - 0.19) < 0.022) | ((r < 0.19) & (np.abs((a / (2 * np.pi) * 5) % 1 - 0.5) < 0.05 / (r * 6 + 0.1)))
    out[wheel] = (196, 60, 44)
    out[r < 0.045] = (150, 44, 34)
    return _done(out)


def moon_pool(n, rng):
    """The water in a moon pool, lit from below: bright cells of light (unlit)."""
    f1, f2, _ = worley(n, 7, rng)
    k = np.clip(1 - (f2 - f1) * 5, 0, 1) ** 2
    lit = _fill(n, C["moon_pool"]) * (0.85 + 0.3 * fbm(n, rng, 3, 3))[..., None]
    return _done(mix(lit, rgb((206, 252, 246)), k * 0.7))


def buoyancy_foam(n, rng):
    """Syntactic foam: a coarse yellow block, scuffed."""
    out = _tone(n, rng, C["buoyancy_foam"], 0.86, 1.08, 5, 10)
    pit = fbm(n, rng, 20, 2) > 0.72
    out[pit] *= 0.72
    return _done(out)


def ballast_block(n, rng):
    """A cast ballast block: concrete greened by the sea, shells on it."""
    out = _tone(n, rng, C["ballast_block"], 0.8, 1.08, 5, 9)
    out = mix(out, rgb((82, 104, 80)), np.clip(fbm(n, rng, 4, 4) - 0.5, 0, 1) * 2)
    f1, _, ids = worley(n, 12, rng)
    shell = (f1 < 0.16) & (ids % 3 == 0)
    out[shell] = (206, 200, 186)
    return _done(out)


def zinc(n, rng):
    """A zinc anode, eaten into by the sea."""
    out = _tone(n, rng, C["zinc"], 0.86, 1.1, 6, 6)
    f1, _, _ = worley(n, 14, rng)
    return _done(shade(out, 0.75 + 0.5 * np.clip(f1 * 2, 0, 0.6)))


def neoprene(n, rng):
    """Ribbed black rubber: hoses, skirts, a docking collar's seal."""
    x, y = _xy(n)
    return _done(shade(_tone(n, rng, C["neoprene"], 0.9, 1.08, 5), 0.8 + 0.4 * np.sin(np.pi * ((y * 10) % 1))))


def blade_white(n, rng):
    """A turbine blade: gelcoat with a leading edge the current has worn."""
    x, y = _xy(n)
    out = _tone(n, rng, C["blade_white"], 0.94, 1.03, 4)
    worn = np.clip(1 - x * 5 + 0.6 * (fbm(n, rng, 8, 3) - 0.5), 0, 1)
    return _done(mix(out, rgb((110, 128, 120)), worn * 0.7))


def growth_lamp(n, rng):
    """A magenta growing lamp's face: rows of small lights (unlit)."""
    x, y = _xy(n)
    d = np.hypot((x * 8) % 1 - 0.5, (y * 8) % 1 - 0.5)
    red = (np.floor(x * 8) + np.floor(y * 8)) % 3 > 0
    out = _fill(n, (120, 40, 110))
    out[(d < 0.34) & red] = (255, 120, 190)
    out[(d < 0.34) & ~red] = (150, 120, 255)
    return _done(out)


def flood_lamp(n, rng):
    """A floodlight's face: rows of bright cells (unlit)."""
    x, y = _xy(n)
    d = np.maximum(np.abs((x * 4) % 1 - 0.5), np.abs((y * 4) % 1 - 0.5))
    out = _fill(n, (255, 252, 232))
    out[d > 0.43] = (150, 160, 160)
    return _done(out)


def sonar_face(n, rng):
    """A sonar's face: a hexagonal field of round transducers."""
    x, y = _xy(n)
    row = np.floor(y * 8)
    d = np.hypot((x * 8 + 0.5 * (row % 2)) % 1 - 0.5, (y * 8) % 1 - 0.5)
    out = _tone(n, rng, C["sonar_face"], 0.92, 1.05, 4)
    out[d < 0.36] = (150, 130, 84)
    out[d < 0.24] = (190, 168, 110)
    return _done(out)


# --------------------------------------------------------------------------- the deep floor

def abyss_silt(n, rng):
    """Deep silt: grey-brown, soft, dotted with burrows and tracks."""
    out = _tone(n, rng, C["abyss_silt"], 0.86, 1.08, 4, 6)
    ripple = np.abs(fbm(n, rng, 3, 4, stretch=(1, 2)) - 0.5) < 0.018
    out[ripple] *= 0.9
    f1, _, ids = worley(n, 9, rng)
    hole = (f1 < 0.09) & (ids % 3 == 0)
    out[hole] *= 0.5
    out[(f1 >= 0.09) & (f1 < 0.15) & (ids % 3 == 0)] *= 1.12
    return _done(out)


def nodule_bed(n, rng):
    """Manganese nodules lying close on silt, like black potatoes."""
    out = abyss_silt(n, rng)
    f1, _, ids = worley(n, 11, rng)
    r = 0.2 + 0.16 * ((ids * 13) % 7) / 7
    n_ = f1 < r
    lit = 0.7 + 0.8 * np.clip(1 - f1 / np.maximum(r, 1e-3), 0, 1)
    out[n_] = (np.array((58, 50, 48), float) * lit[..., None])[n_]
    out[(f1 >= r) & (f1 < r + 0.06)] *= 0.72
    return _done(out)


def pillow_basalt(n, rng):
    """Pillow lava: rounded black lobes with glassy skins and silt between them."""
    f1, f2, ids = worley(n, 5, rng)
    gap = np.clip((f2 - f1) * 3.2, 0, 1)
    out = _fill(n, C["pillow_basalt"]) * (0.55 + 0.7 * gap * (0.8 + 0.3 * ((ids * 17) % 5) / 5))[..., None]
    crack = (np.abs(fbm(n, rng, 9, 3) - 0.5) < 0.02) & (gap > 0.4)
    out[crack] *= 0.6
    out = mix(out, rgb((120, 116, 104)), np.clip(0.18 - (f2 - f1), 0, 1) * 4)
    return _done(out + speckle(n, rng, 5)[:, :, None])


def cut_ore(n, rng):
    """Sulphide ore where a drill has cut it: brassy grains in dark rock."""
    f1, f2, ids = worley(n, 16, rng)
    out = _tone(n, rng, C["cut_ore"], 0.7, 1.15, 5, 8)
    bright = ids % 4 == 0
    out[bright] = np.array((196, 164, 86), float) * (0.7 + 0.5 * f2[bright])[:, None]
    out[ids % 11 == 3] = (110, 150, 140)
    return _done(shade(out, 0.75 + 0.6 * np.clip(f2 - f1, 0, 0.5)))


def vent_chimney(n, rng):
    """A black smoker's wall: knobbly sulphide with rusty and pale crusts."""
    out = _tone(n, rng, C["vent_chimney"], 0.55, 1.3, 7, 8)
    rust = fbm(n, rng, 5, 4)
    out = mix(out, rgb((150, 92, 48)), np.clip(rust - 0.56, 0, 1) * 3)
    pale = fbm(n, rng, 6, 4) > 0.66
    out[pale] = mix(out[pale], rgb((206, 200, 176))[0, 0], 0.6)
    return _done(out)


def vent_mat(n, rng):
    """Bacterial mats round a vent: white fluff going to orange."""
    k = fbm(n, rng, 4, 4)
    out = palette(np.clip((k - 0.3) * 2.2, 0, 1), [(0.0, (112, 100, 86)), (0.4, (214, 142, 62)),
                                                   (0.65, (236, 206, 140)),
                                                    (1.0, (244, 242, 228))])
    return _done(out + speckle(n, rng, 10)[:, :, None])


def worm_plume(n, rng):
    """A tubeworm's red plume: feathery bars either side of a rib."""
    x, y = _xy(n)
    out = _fill(n, C["worm_plume"]) * (0.7 + 0.4 * (((y * 14 + np.abs(x - 0.5) * 6) % 1) < 0.6))[..., None]
    out[np.abs(x - 0.5) < 0.05] = (244, 150, 140)
    return _done(out + speckle(n, rng, 6)[:, :, None])


def worm_tube(n, rng):
    """A tubeworm's white tube, ringed."""
    x, y = _xy(n)
    return _done(shade(_tone(n, rng, C["worm_tube"], 0.9, 1.05, 4), 0.86 + 0.18 * np.sin(np.pi * ((y * 9) % 1))))


def black_smoke(n, rng):
    """The plume of a black smoker: curls of dark mineral smoke."""
    k = fbm(n, rng, 3, 5)
    return _done(palette(k, [(0.25, (24, 24, 28)), (0.5, (58, 58, 62)), (0.75, (112, 112, 112))]))


# --------------------------------------------------------------------------- farms

def fish_net(n, rng):
    """A fish pen's net (cut-out): fine diamonds with a green slime on the knots."""
    x, y = _xy(n)
    k = 10
    a, b = ((x + y) * k / 2) % 1, ((x - y) * k / 2) % 1
    d = np.minimum(np.minimum(a, 1 - a), np.minimum(b, 1 - b))
    out = _tone(n, rng, C["fish_net"], 0.8, 1.15, 5)
    return _cut(out, d < max(0.07, 0.6 * k / n))


def oyster_tray(n, rng):
    """Oysters lying in a mesh tray."""
    f1, f2, ids = worley(n, 7, rng)
    out = _fill(n, C["oyster_tray"]) * (0.7 + 0.45 * ((ids * 19) % 9) / 9)[..., None]
    out = shade(out, 0.55 + 0.7 * np.clip((f2 - f1) * 2.4, 0, 1))
    ring_ = (np.abs((f1 * 14) % 1 - 0.5) < 0.12)
    out[ring_] *= 0.86
    return _done(out + speckle(n, rng, 6)[:, :, None])


def kelp_line(n, rng):
    """Young kelp on a rope: ribbons hanging close together."""
    x, y = _xy(n)
    k = fbm(n, rng, 5, 4, stretch=(1, 7))
    out = palette(k, [(0.25, (48, 56, 20)), (0.5, (104, 112, 38)), (0.75, (160, 158, 66))])
    out[y < 0.05] = (214, 190, 120)
    return _done(out + speckle(n, rng, 5)[:, :, None])


PAINTERS = {k: v for k, v in globals().items() if k in C}
