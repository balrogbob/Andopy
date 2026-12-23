"""Atlas tiles of the cockpit layout (the cockpits kit) that no other atlas has.

Dial faces (black, cream, racing white, aviation with coloured arcs, brass,
lit) with ticks and red zones and no needle: the needle is a part that moves;
a compass card and the two halves of an artificial horizon; what dashboards
are made of (pebbled soft trim in black, tan and red, burr walnut, crinkle
paint, cockpit green, brushed panels with screws); seats, belts, headlining,
carpet, door cards, suede; rows of switches, breakers, lit buttons, vents and
speaker grilles; screens (a map, engine bars, a targeting frame, a machine's
outline, a sounder, a flight display, a switched-off one); dark lamp lenses and
gloves. There is no lettering on any of them: dials have ticks and screens have
shapes. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image, u right and v down.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, rgb, shade, speckle
from .urbantex import _fill, _xy

C = atlas.COCKPIT_COLOURS


def _tone(n, rng, colour, low=0.92, high=1.06, period=4, grain=4):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _put(out, mask, colour, k=1.0):
    out[mask] = out[mask] * (1 - k) + rgb(colour)[0, 0] * k


def _polar(n):
    """Radius and the clockwise angle from the top."""
    x, y = _xy(n)
    return np.hypot(x - 0.5, y - 0.5), np.arctan2(x - 0.5, 0.5 - y)


# --------------------------------------------------------------------------- dials

SWEEP = 2.36  # a dial's scale runs this far either side of the top (radians)


def _dial(n, rng, face, tick, minor=20, major=5, red=(0.84, 1.0), arcs=(), red_colour=(214, 40, 34), full=False):
    """A dial's face: ticks round its edge and coloured arcs (fractions of the sweep, colour)."""
    r, a = _polar(n)
    out = shade(_fill(n, face), 1.0 - 0.18 * np.clip(r * 2, 0, 1) ** 2) + speckle(n, rng, 2)[:, :, None]
    span = 2 * np.pi if full else 2 * SWEEP
    f = ((a + 2 * np.pi) % (2 * np.pi)) / span if full else (a + SWEEP) / span
    inside = np.ones((n, n), bool) if full else (f > -0.012) & (f < 1.012)
    for (f0, f1), colour in [*arcs, *([(red, red_colour)] if red else [])]:
        _put(out, (f >= f0) & (f <= f1) & (r > 0.4) & (r < 0.455), colour)

    def ticks(count, r0, half):
        near = np.abs(f * count - np.round(f * count)) / count * span * r
        return inside & (near < half) & (r > r0) & (r < 0.45)

    _put(out, ticks(minor, 0.4, 0.55 / n + 0.002), tick, 0.85)
    _put(out, ticks(major, 0.345, 0.8 / n + 0.005), tick)
    return out


def dial_dark(n, rng):
    return np.clip(_dial(n, rng, C["dial_dark"], (236, 236, 230), 24, 8), 0, 255)


def dial_cream(n, rng):
    return np.clip(_dial(n, rng, C["dial_cream"], (40, 34, 28), 20, 10, red=None), 0, 255)


def dial_race(n, rng):
    return np.clip(_dial(n, rng, C["dial_race"], (24, 24, 26), 30, 10, red=(0.8, 1.0)), 0, 255)


def dial_aero(n, rng):
    """An aeroplane's: white, green and yellow arcs for the speeds it is safe at."""
    return np.clip(_dial(n, rng, C["dial_aero"], (240, 240, 236), 30, 10, red=(0.94, 0.965),
                         arcs=[((0.3, 0.72), (50, 190, 80)), ((0.72, 0.94), (236, 196, 40)),
                               ((0.18, 0.3), (232, 232, 232))]), 0, 255)


def dial_alt(n, rng):
    """All the way round, for hands that turn more than once: an altimeter, a clock."""
    return np.clip(_dial(n, rng, C["dial_alt"], (240, 240, 236), 50, 10, red=None, full=True), 0, 255)


def dial_brass(n, rng):
    """A pressure gauge: ivory enamel in a brass surround."""
    out = _dial(n, rng, C["dial_brass"], (44, 34, 24), 20, 10, red=(0.78, 1.0), red_colour=(176, 44, 30))
    r, _ = _polar(n)
    _put(out, (r > 0.462), (176, 136, 62))
    return np.clip(out, 0, 255)


def dial_lit(n, rng):
    """Lit from behind: cyan ticks on black glass."""
    out = _dial(n, rng, (8, 14, 20), C["dial_lit"], 24, 6, red_colour=(255, 90, 60))
    r, _ = _polar(n)
    _put(out, np.abs(r - 0.47) < 0.012, C["dial_lit"], 0.8)
    return np.clip(out, 0, 255)


def compass_card(n, rng):
    """A compass rose: ticks all round, four points, the north one red."""
    r, a = _polar(n)
    out = _dial(n, rng, C["compass_card"], (240, 240, 232), 36, 12, red=None, full=True)
    for k in range(4):
        d = (a - k * np.pi / 2 + np.pi) % (2 * np.pi) - np.pi
        point = (np.abs(d) < (0.36 - r) * 0.8) & (r < 0.36) & (r > 0.05)
        _put(out, point, (220, 50, 40) if k == 0 else (226, 226, 218))
        _put(out, point & (d > 0), (150, 26, 24) if k == 0 else (150, 150, 146))
    return np.clip(out, 0, 255)


def _ladder(out, n, colour):
    """Pitch lines, long and short in turn, for the horizon ball."""
    x, y = _xy(n)
    for k, yy in enumerate((0.2, 0.4, 0.6, 0.8)):
        half = 0.09 if k % 2 else 0.05
        for cx in (0.25, 0.75):
            _put(out, (np.abs(y - yy) < 0.012 + 0.4 / n) & (np.abs(x - cx) < half), colour)


def horizon_sky(n, rng):
    x, y = _xy(n)
    out = shade(_tone(n, rng, C["horizon_sky"], 0.97, 1.03, 3, 1), 0.85 + 0.25 * y)
    _ladder(out, n, (240, 246, 250))
    return np.clip(out, 0, 255)


def horizon_ground(n, rng):
    x, y = _xy(n)
    out = shade(_tone(n, rng, C["horizon_ground"], 0.95, 1.05, 3, 2), 1.1 - 0.25 * y)
    _ladder(out, n, (240, 236, 226))
    return np.clip(out, 0, 255)


# --------------------------------------------------------------------------- trim

def _pebble(n, rng, colour):
    """Soft-touch trim: a fine pebble grain."""
    out = _tone(n, rng, colour, 0.94, 1.05, 4, 2)
    k = max(8, n // 3)
    grain = np.kron(rng.random((k, k)), np.ones((n // k + 1, n // k + 1)))[:n, :n]
    return np.clip(shade(out, 0.93 + 0.13 * grain), 0, 255)


def dash_black(n, rng):
    return _pebble(n, rng, C["dash_black"])


def dash_tan(n, rng):
    return _pebble(n, rng, C["dash_tan"])


def dash_grey(n, rng):
    return _pebble(n, rng, C["dash_grey"])


def dash_red(n, rng):
    return _pebble(n, rng, C["dash_red"])


def burr_walnut(n, rng):
    """Polished burr walnut: swirling dark figure under varnish."""
    x, y = _xy(n)
    f = fbm(n, rng, 3, 5)
    g = fbm(n, rng, 5, 4)
    ring = 0.5 + 0.5 * np.sin((f * 5 + g * 1.5) * 2 * np.pi)
    out = mix(_fill(n, C["burr_walnut"]), rgb((60, 30, 16)), (0.65 * ring ** 2)[..., None])
    out = shade(out, 0.95 + 0.2 * np.exp(-((y - 0.25) / 0.12) ** 2))
    return np.clip(out + speckle(n, rng, 3)[:, :, None], 0, 255)


def _crinkle(n, rng, colour):
    """Crinkle paint with a countersunk screw in each corner."""
    out = _tone(n, rng, colour, 0.9, 1.06, 5, 5)
    x, y = _xy(n)
    for cx in (0.07, 0.93):
        for cy in (0.07, 0.93):
            d = np.hypot(x - cx, y - cy)
            _put(out, d < 0.034, (150, 150, 146))
            _put(out, (d < 0.026) & (np.abs((x - cx) - (y - cy) * 0.6) < 0.009), (40, 40, 40))
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) < 0.012
    out[edge] *= 0.6
    return np.clip(out, 0, 255)


def panel_black(n, rng):
    return _crinkle(n, rng, C["panel_black"])


def panel_grey(n, rng):
    return _crinkle(n, rng, C["panel_grey"])


def cockpit_green(n, rng):
    """The yellow-green primer the insides of old aircraft are painted with, worn at the edges."""
    out = _crinkle(n, rng, C["cockpit_green"])
    chip = fbm(n, rng, 8, 4) > 0.74
    _put(out, chip, (150, 154, 150), 0.5)
    return np.clip(out, 0, 255)


def headlining(n, rng):
    """A roof's lining: pale felt."""
    return np.clip(_tone(n, rng, C["headlining"], 0.95, 1.04, 6, 7), 0, 255)


def cab_carpet(n, rng):
    return np.clip(_tone(n, rng, C["cab_carpet"], 0.8, 1.12, 8, 14), 0, 255)


def door_card(n, rng):
    """A door's inside: a padded panel with a stitched line round it."""
    x, y = _xy(n)
    out = _pebble(n, rng, C["door_card"])
    e = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    out = shade(out, 0.82 + 0.22 * np.clip(e / 0.1, 0, 1))
    stitch = (np.abs(e - 0.085) < 0.008 + 0.2 / n) & (((x + y) * 22) % 1 < 0.6)
    _put(out, stitch, (178, 176, 170), 0.8)
    return np.clip(out, 0, 255)


def suede_black(n, rng):
    return np.clip(_tone(n, rng, C["suede_black"], 0.82, 1.2, 7, 6), 0, 255)


def _seat(n, rng, colour, thread=None):
    """A seat's middle: pleats running up it, a seam between each."""
    x, y = _xy(n)
    k = (x * 5) % 1
    out = _tone(n, rng, colour, 0.94, 1.05, 5, 4)
    out = shade(out, 0.72 + 0.36 * np.sin(np.pi * k) ** 0.6)
    if thread is not None:
        _put(out, (np.minimum(k, 1 - k) < 0.05) & ((y * 24) % 1 < 0.6), thread, 0.8)
    return np.clip(out, 0, 255)


def seat_black(n, rng):
    return _seat(n, rng, C["seat_black"], (190, 40, 36))


def seat_tan(n, rng):
    return _seat(n, rng, C["seat_tan"], (230, 210, 170))


def seat_grey(n, rng):
    return _seat(n, rng, C["seat_grey"])


def seat_blue(n, rng):
    return _seat(n, rng, C["seat_blue"])


def _webbing(n, rng, colour):
    """Belt webbing: a herringbone weave along v, stitched edges."""
    x, y = _xy(n)
    w = ((x * 10 + np.abs(((y * 10) % 2) - 1) * 1.0) % 1) < 0.5
    out = shade(_tone(n, rng, colour, 0.95, 1.05, 4, 3), 0.88 + 0.16 * w)
    out[np.minimum(x, 1 - x) < 0.06] *= 0.75
    return np.clip(out, 0, 255)


def belt_red(n, rng):
    return _webbing(n, rng, C["belt_red"])


def belt_grey(n, rng):
    return _webbing(n, rng, C["belt_grey"])


def rubber_mat(n, rng):
    """A ribbed floor mat."""
    x, y = _xy(n)
    out = _tone(n, rng, C["rubber_mat"], 0.9, 1.08, 6, 5)
    return np.clip(shade(out, 0.7 + 0.45 * (((y * 12) % 1) > 0.35)), 0, 255)


def quilted_steel(n, rng):
    """Pressed stainless sheet: diamonds, each catching the light."""
    x, y = _xy(n)
    u, v = (x + y) * 4, (x - y) * 4
    d = np.minimum(np.minimum(u % 1, 1 - u % 1), np.minimum(v % 1, 1 - v % 1))
    out = shade(_tone(n, rng, C["quilted_steel"], 0.95, 1.05, 3, 3), 0.7 + 0.8 * np.clip(d, 0, 0.45))
    return np.clip(shade(out, 1.08 - 0.2 * y), 0, 255)


def glove_black(n, rng):
    return np.clip(_tone(n, rng, C["glove_black"], 0.85, 1.15, 6, 5), 0, 255)


def glove_tan(n, rng):
    return np.clip(_tone(n, rng, C["glove_tan"], 0.85, 1.1, 6, 5), 0, 255)


def glove_white(n, rng):
    return np.clip(_tone(n, rng, C["glove_white"], 0.92, 1.03, 6, 3), 0, 255)


# --------------------------------------------------------------------------- switches and vents

def switch_row(n, rng):
    """Three rows of toggle switches in their guards."""
    x, y = _xy(n)
    out = _tone(n, rng, C["switch_row"], 0.92, 1.05, 4, 4)
    for j in range(3):
        for i in range(6):
            cx, cy = (i + 0.5) / 6, (j + 0.5) / 3
            _put(out, np.hypot(x - cx, y - cy) < 0.055, (120, 122, 124))
            up = -1 if rng.random() < 0.6 else 1
            lever = (np.abs(x - cx) < 0.02) & ((y - cy) * up > -0.01) & ((y - cy) * up < 0.1)
            _put(out, lever, (222, 222, 218))
    return np.clip(out, 0, 255)


def breaker_panel(n, rng):
    """Circuit breakers: rows of round black buttons, a few standing out white-collared."""
    x, y = _xy(n)
    out = _tone(n, rng, C["breaker_panel"], 0.93, 1.05, 4, 4)
    for j in range(7):
        _put(out, np.abs(y - (j + 0.94) / 7) < 0.004 + 0.2 / n, (150, 152, 150), 0.5)
        for i in range(7):
            d = np.hypot(x - (i + 0.5) / 7, y - (j + 0.45) / 7)
            _put(out, d < 0.046, (226, 226, 220) if rng.random() < 0.1 else (96, 98, 100))
            _put(out, d < 0.032, (20, 20, 22))
    return np.clip(out, 0, 255)


def button_pad(n, rng):
    """Square buttons lit from inside: most dim, some green, amber or red (lit)."""
    x, y = _xy(n)
    out = _fill(n, C["button_pad"])
    u, v = (x * 6) % 1, (y * 6) % 1
    key = (np.abs(u - 0.5) < 0.36) & (np.abs(v - 0.5) < 0.36)
    i, j = np.minimum((x * 6).astype(int), 5), np.minimum((y * 6).astype(int), 5)
    lit = np.array([(70, 78, 86), (70, 78, 86), (60, 70, 80), (70, 210, 120), (250, 180, 60), (90, 190, 240),
                    (230, 70, 56)], float)[rng.integers(0, 7, (6, 6))]
    out[key] = lit[j, i][key]
    return np.clip(shade(out, 0.88 + 0.2 * (np.abs(v - 0.4) < 0.25)), 0, 255)


def dash_vent(n, rng):
    """An air vent: slats across, one upright, a frame."""
    x, y = _xy(n)
    out = shade(_fill(n, C["dash_vent"]), 0.35 + 0.9 * np.clip(1 - ((y * 6) % 1) * 1.4, 0, 1))
    _put(out, np.abs(x - 0.5) < 0.02, (70, 70, 74))
    e = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    _put(out, e < 0.05, (90, 90, 94))
    return np.clip(out + speckle(n, rng, 3)[:, :, None], 0, 255)


def speaker_grille(n, rng):
    """A punched grille."""
    x, y = _xy(n)
    out = _tone(n, rng, C["speaker_grille"], 0.95, 1.05, 4, 3)
    d = np.hypot((x * 14) % 1 - 0.5, (y * 14) % 1 - 0.5)
    return np.clip(shade(out, np.where(d < 0.3, 0.3, 1.0)), 0, 255)


def _lens(n, rng, colour):
    """A lamp that is off: a dark ribbed lens."""
    r, _ = _polar(n)
    out = shade(_fill(n, colour), 0.85 + 0.3 * np.cos(r * 60) * (r < 0.45))
    _put(out, np.hypot(_xy(n)[0] - 0.36, _xy(n)[1] - 0.34) < 0.07, (180, 180, 180), 0.5)
    return np.clip(out, 0, 255)


def lens_red(n, rng):
    return _lens(n, rng, C["lens_red"])


def lens_green(n, rng):
    return _lens(n, rng, C["lens_green"])


def lens_amber(n, rng):
    return _lens(n, rng, C["lens_amber"])


def lens_blue(n, rng):
    return _lens(n, rng, C["lens_blue"])


# --------------------------------------------------------------------------- screens (lit)

def _glass(n, colour=(10, 14, 20)):
    x, y = _xy(n)
    return shade(_fill(n, colour), 1.15 - 0.3 * y)


def screen_off(n, rng):
    """A display that is off, or for a game to draw its own on."""
    x, y = _xy(n)
    out = _glass(n, C["screen_off"])
    return np.clip(mix(out, rgb((90, 100, 112)), (0.25 * (np.abs(x + y * 0.6 - 0.7) < 0.12))[..., None]), 0, 255)


def screen_map(n, rng):
    """A route map seen from above: land, water, roads, the way ahead and your arrow."""
    x, y = _xy(n)
    f = fbm(n, rng, 3, 3)
    out = np.where((f > 0.6)[..., None], rgb((40, 84, 120)), rgb((44, 58, 52)))
    for _ in range(5):
        a, c = rng.uniform(-1.2, 1.2), rng.uniform(0.1, 0.9)
        _put(out, np.abs((y - c) - a * (x - 0.5)) < 0.012, (120, 128, 132))
    way = 0.5 + 0.18 * np.sin(y * 5) * (0.72 - y)
    _put(out, (np.abs(x - way) < 0.022) & (y < 0.72), C["screen_map"])
    _put(out, (np.abs(x - 0.5) < (y - 0.66) * 0.55) & (y < 0.8) & (y > 0.66), (250, 250, 250))
    return np.clip(out, 0, 255)


def screen_engine(n, rng):
    """Engine readings as shapes: a row of bars with a red line, two arcs above."""
    x, y = _xy(n)
    out = _glass(n)
    for i in range(6):
        h = rng.uniform(0.12, 0.36)
        bar = np.abs(x - (i + 0.5) / 6) < 0.05
        _put(out, bar & (y > 0.54) & (y < 0.94), (30, 44, 50))
        _put(out, bar & (y > 0.94 - h) & (y < 0.94), C["screen_engine"] if h < 0.32 else (250, 170, 50))
    _put(out, np.abs(y - 0.6) < 0.006 + 0.2 / n, (230, 60, 50))
    for cx in (0.27, 0.73):
        r, a = np.hypot(x - cx, y - 0.28), np.arctan2(x - cx, 0.28 - y)
        ring = (np.abs(r - 0.17) < 0.028) & (np.abs(a) < 2.3)
        _put(out, ring, (40, 60, 66))
        _put(out, ring & (a < rng.uniform(-0.2, 1.4)), C["screen_engine"])
    return np.clip(out, 0, 255)


def screen_target(n, rng):
    """A targeting picture: a range grid, corner brackets round one blip, two more off to the side."""
    x, y = _xy(n)
    out = _glass(n, (8, 18, 14))
    c = C["screen_target"]
    grid = np.minimum(np.abs((x * 6) % 1 - 0.5), np.abs((y * 6) % 1 - 0.5)) < 0.03
    _put(out, grid, c, 0.18)
    dx, dy = np.abs(x - 0.55), np.abs(y - 0.45)
    box = (np.abs(np.maximum(dx, dy) - 0.2) < 0.012 + 0.3 / n) & (np.minimum(dx, dy) > 0.1)
    _put(out, box, c)
    _put(out, dx + dy < 0.07, (250, 110, 70))
    for cx, cy in ((0.2, 0.75), (0.82, 0.8)):
        _put(out, np.abs(x - cx) + np.abs(y - cy) < 0.04, c, 0.7)
    return np.clip(out, 0, 255)


def screen_status(n, rng):
    """A machine's outline from the front, its parts green, one amber."""
    x, y = _xy(n)
    out = _glass(n)
    good = C["screen_status"]
    parts = [(0.5, 0.16, 0.07, 0.07, good), (0.5, 0.4, 0.15, 0.14, good), (0.24, 0.38, 0.07, 0.17, good),
             (0.76, 0.38, 0.07, 0.17, (250, 176, 60)), (0.4, 0.74, 0.07, 0.17, good), (0.6, 0.74, 0.07, 0.17, good)]
    for cx, cy, w, h, col in parts:
        inside = (np.abs(x - cx) < w) & (np.abs(y - cy) < h)
        rim = inside & ((np.abs(x - cx) > w - 0.02) | (np.abs(y - cy) > h - 0.02))
        _put(out, inside, col, 0.3)
        _put(out, rim, col)
    return np.clip(out, 0, 255)


def screen_sounder(n, rng):
    """An echo sounder: the sea bed under the keel, a shoal of fish above it."""
    x, y = _xy(n)
    out = shade(_fill(n, C["screen_sounder"]), 1.1 - 0.6 * y)
    bed = 0.72 + 0.1 * np.sin(x * 5 + 1) + 0.05 * (fbm(n, rng, 6, 3)[0][None, :] - 0.5)
    _put(out, y > bed, (150, 90, 40))
    _put(out, np.abs(y - bed) < 0.02, (250, 200, 80))
    for _ in range(9):
        cx, cy = rng.uniform(0.3, 0.8), rng.uniform(0.3, 0.52)
        _put(out, (np.abs(x - cx) < 0.05) & (np.abs(y - cy - (x - cx) ** 2 * 10) < 0.01 + 0.2 / n), (250, 230, 120))
    return np.clip(out, 0, 255)


def screen_flight(n, rng):
    """A glass cockpit's flight display: sky over ground, a pitch ladder, tapes at the sides, a yellow mark."""
    x, y = _xy(n)
    level = 0.52 + 0.06 * (x - 0.5)
    out = np.where((y < level)[..., None], rgb(C["screen_flight"]), rgb((120, 84, 50)))
    _put(out, np.abs(y - level) < 0.006 + 0.2 / n, (250, 250, 250))
    for k in (-2, -1, 1, 2):
        _put(out, (np.abs(y - level - k * 0.12) < 0.004 + 0.2 / n) & (np.abs(x - 0.5) < (0.05 if k % 2 else 0.1)),
             (250, 250, 250))
    for side in (x < 0.15, x > 0.85):
        _put(out, side, (20, 24, 30), 0.75)
        _put(out, side & ((y * 12) % 1 < 0.14) & (np.abs(np.abs(x - 0.5) - 0.37) < 0.02), (240, 240, 240))
    _put(out, (np.abs(y - 0.52) < 0.012) & (np.abs(np.abs(x - 0.5) - 0.16) < 0.07), (250, 214, 40))
    return np.clip(out, 0, 255)


def hud_glow(n, rng):
    """The green of a head-up display's lines (lit)."""
    return np.clip(_fill(n, C["hud_glow"]) + speckle(n, rng, 6)[:, :, None], 0, 255)


def hud_amber(n, rng):
    return np.clip(_fill(n, C["hud_amber"]) + speckle(n, rng, 6)[:, :, None], 0, 255)


PAINTERS = {k: v for k, v in globals().items() if k in C}
