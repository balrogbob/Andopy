"""Atlas tiles of ships and spaceships (the "ship" layout) that no other
layout has.

At sea: a hull's planking (carvel, tarred seams), painted steel hull plating
in six colours (welded strakes, a little rust weeping down), red antifouling
below the water line, a teak deck with black caulking, a green non-skid
steel deck, sailcloth (panels, a reef band), a porthole (brass rim, glass),
the name boards of four invented ships (one per band: see NAME_BANDS), a
radar screen, an electronic chart and a paper sea chart (lit screens).

In space: hull plating light and dark (panel lines, fasteners, stencils),
black heat tiles, a deck of grip plates, bulkhead panels light and dark, a
wall of pipes, a console (lit keys and readouts), a star chart, a viewport
(stars beyond a frame), cryo glass with frost, a reactor's glow, an
engine's glow, an airlock door (hazard chevrons, a window) and the hull
markings of four invented registries (see DECAL_BANDS).

In the air: riveted aluminium skin (bare and painted white), doped fabric over
ribs, the tail codes of four invented aircraft (one per band, like
NAME_BANDS), a balloon envelope's coloured gores and runway asphalt with its
centre line.

Names, registries and emblems are invented. Each painter takes the tile size
and a numpy Generator and returns an n x n x 3 float image (u right, v down).
Needs numpy.
"""

import numpy as np

from . import atlas
from .lettering import fine_text, made_up_name, unblocked
from .noise import fbm, rgb, shade, speckle
from .urbantex import _fill, _text, _xy

S = atlas.SHIP_COLOURS
NAME_BANDS = [(0.0, i / 4, 1.0, (i + 1) / 4) for i in range(4)]
DECAL_BANDS = NAME_BANDS
HULL_COLOURS = {"hull_black": (34, 36, 40), "hull_navy": (30, 46, 80), "hull_white": (232, 234, 232),
                "hull_grey": (120, 128, 132), "hull_green": (40, 96, 70), "hull_red": (150, 40, 34)}


def _base(n, name):
    return _fill(n, S[name])


def ship_name(rng, limit=9):
    """An invented ship's name: two or three syllables."""
    return made_up_name(rng, None, limit)


# ---------------------------------------------------------------------------- sea

def hull_planks(n, rng):
    """Carvel planking: long planks running fore and aft, black tarred seams,
    butts staggered, trenails in pairs."""
    x, y = _xy(n)
    rows = 6
    row = (y * rows).astype(int)
    shift = (row * 0.37) % 1
    grain = fbm(n, rng, 4, 4, stretch=(1, 10))
    out = shade(_base(n, "hull_planks"), (0.82 + 0.3 * grain)[..., None])
    tone = (np.sin(row * 2.7) * 0.06 + 1)[..., None]
    out = shade(out, tone)
    out[(y * rows) % 1 < 0.06] = (28, 22, 18)
    butt = ((x + shift) % 0.5) < 0.012
    out[butt] = (34, 26, 20)
    pegs = (np.abs(((x + shift) % 0.5) - 0.03) < 0.008) & (np.abs((y * rows) % 1 - 0.35) < 0.05)
    pegs |= (np.abs(((x + shift) % 0.5) - 0.03) < 0.008) & (np.abs((y * rows) % 1 - 0.7) < 0.05)
    out[pegs] = (60, 44, 30)
    return np.clip(out + speckle(n, rng, 5)[:, :, None], 0, 255)


def _hull_paint(name):
    def painter(n, rng):
        x, y = _xy(n)
        out = shade(_fill(n, HULL_COLOURS[name]), 0.93 + 0.1 * fbm(n, rng, 3, 3)[..., None])
        strake = (y * 3) % 1
        out[strake < 0.02] = shade(rgb(HULL_COLOURS[name]), 0.75)[0, 0]       # welds between strakes
        butt = ((x + (y * 3).astype(int) * 0.4) % 1) < 0.01
        out[butt] = shade(rgb(HULL_COLOURS[name]), 0.78)[0, 0]
        # rust weeping down from a few points
        rust = np.zeros((n, n))
        for _ in range(int(rng.integers(2, 5))):
            cx, cy = rng.random(), rng.random() * 0.6
            rust = np.maximum(rust, np.clip(1 - np.abs(x - cx) / 0.012, 0, 1) * (y > cy) *
                              np.clip(1 - (y - cy) / 0.35, 0, 1))
        out = out * (1 - 0.6 * rust[..., None]) + rgb((120, 60, 30)) * 0.6 * rust[..., None]
        return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)
    painter.__name__ = name
    painter.__doc__ = f"Painted steel hull plating ({name[5:]}): welded strakes, a little rust weeping down."
    return painter


HULL_PAINTERS = [_hull_paint(k) for k in HULL_COLOURS]


def antifoul(n, rng):
    """Antifouling below the water line: flat dull red, a little weed."""
    out = shade(_base(n, "antifoul"), 0.9 + 0.15 * fbm(n, rng, 5, 3)[..., None])
    weed = fbm(n, rng, 8, 3) > 0.72
    out[weed] = shade(rgb((70, 80, 50)), 1.0)[0, 0]
    return np.clip(out + speckle(n, rng, 6)[:, :, None], 0, 255)


def deck_teak(n, rng):
    """A laid teak deck: narrow honey planks, black caulked seams."""
    x, y = _xy(n)
    k = 10
    plank = (x * k).astype(int)
    grain = fbm(n, rng, 4, 4, stretch=(10, 1))
    out = shade(_base(n, "deck_teak"), (0.85 + 0.25 * grain + 0.05 * np.sin(plank * 3.1))[..., None])
    out[(x * k) % 1 < 0.08] = (24, 20, 16)
    out[((y + (plank * 0.29) % 1) % 1) < 0.008] = (30, 24, 18)
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def deck_green(n, rng):
    """A steel deck in green non-skid paint: grit, scuffed paths, a weld seam."""
    x, y = _xy(n)
    out = shade(_base(n, "deck_green"), 0.9 + 0.12 * fbm(n, rng, 3, 3)[..., None])
    grit = rng.random((n, n))
    out[grit > 0.9] *= 1.15
    out[grit < 0.08] *= 0.82
    worn = fbm(n, rng, 2, 2) > 0.66
    out[worn] = out[worn] * 0.6 + rgb((120, 120, 110))[0, 0] * 0.4
    out[(y > 0.995) | (y < 0.005)] = (40, 60, 44)
    return np.clip(out, 0, 255)


def sailcloth(n, rng):
    """Sail canvas: vertical cloths seamed together, a reef band with points."""
    x, y = _xy(n)
    out = shade(_base(n, "sailcloth"), 0.9 + 0.12 * fbm(n, rng, 4, 3)[..., None])
    out[(x * 6) % 1 < 0.025] *= 0.86
    band = np.abs(y - 0.25) < 0.02
    out[band] *= 0.85
    points = (np.abs(((x * 12) % 1) - 0.5) < 0.04) & (np.abs(y - 0.25) < 0.05)
    out[points] = (150, 130, 100)
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def porthole(n, rng):
    """A porthole on painted steel: a brass rim, bolts round it, dark glass
    with a highlight."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    out = shade(_base(n, "porthole"), 0.95 + 0.06 * fbm(n, rng, 3, 2)[..., None])
    rim = (r < 0.36) & (r > 0.28)
    out[rim] = shade(rgb((190, 150, 70)), 1.0)[0, 0]
    out[rim & (y < 0.5)] *= 1.15
    glass = r <= 0.28
    out[glass] = (30, 50, 66)
    hl = glass & (np.hypot(x - 0.42, y - 0.4) < 0.08)
    out[hl] = (120, 150, 170)
    ang = np.arctan2(y - 0.5, x - 0.5)
    bolts = (np.abs(r - 0.32) < 0.02) & (np.abs(((ang / (2 * np.pi)) * 8) % 1 - 0.5) < 0.12)
    out[bolts] = (110, 90, 50)
    return np.clip(out, 0, 255)


def ship_names(n, rng):
    """Four invented ships' names, one per band (NAME_BANDS): white on dark,
    dark on white, gold on black, white on red; a home port under each."""
    out = _fill(n, (20, 20, 24))
    x, y = _xy(n)
    colours = [((30, 40, 70), (240, 240, 240)), ((236, 236, 232), (30, 40, 60)), ((20, 20, 22), (220, 180, 80)),
               ((150, 40, 34), (245, 240, 230))]
    for i, (u0, v0, u1, v1) in enumerate(NAME_BANDS):
        bg, fg = colours[i]
        region = (y >= v0) & (y < v1)
        out[region] = bg
        cy = (v0 + v1) / 2
        _text(out, ship_name(rng).upper(), fg, 0.5, cy - 0.04, 0.9, 0.13)
        _text(out, ship_name(rng, 7).upper(), fg, 0.5, cy + 0.075, 0.7, 0.085)       # her home port
    return out


def radar_screen(n, rng):
    """A radar display: range rings, a sweep, green echoes, a heading line (lit)."""
    x, y = _xy(n)
    out = _fill(n, (6, 14, 10))
    r = np.hypot(x - 0.5, y - 0.5)
    ang = np.arctan2(y - 0.5, x - 0.5)
    disc = r < 0.46
    out[disc] = (8, 30, 18)
    for rr in (0.15, 0.3, 0.45):
        out[np.abs(r - rr) < 0.004] = (40, 120, 70)
    sweep = disc & (((ang - 0.6) % (2 * np.pi)) < 0.7)
    fade = 0.6 - ((ang[sweep] - 0.6) % (2 * np.pi)) / 0.7 * 0.5
    out[sweep] = out[sweep] * 0.4 + rgb((40, 200, 90))[0, 0] * fade[:, None]
    for _ in range(14):
        cx, cy = rng.random() * 0.7 + 0.15, rng.random() * 0.7 + 0.15
        if np.hypot(cx - 0.5, cy - 0.5) < 0.44:
            out[np.hypot(x - cx, y - cy) < 0.012] = (120, 255, 150)
    out[disc & (np.abs(x - 0.5) < 0.004) & (y < 0.5)] = (200, 255, 210)
    return out


def chart_screen(n, rng):
    """An electronic chart: blue sea with depth contours, yellow land, a
    track line and the ship's own mark (lit)."""
    x, y = _xy(n)
    land = fbm(n, rng, 3, 4) > 0.62
    out = _fill(n, (70, 130, 190))
    depth = fbm(n, rng, 3, 4)
    out = shade(out, (0.75 + 0.4 * depth)[..., None])
    out[(np.abs((depth * 8) % 1 - 0.5) < 0.04) & ~land] = (180, 210, 240)
    out[land] = (220, 200, 120)
    track = np.abs(y - (0.8 - 0.6 * x)) < 0.008
    out[track & ~land] = (250, 80, 40)
    out[np.hypot(x - 0.6, y - 0.44) < 0.02] = (250, 250, 250)
    out[(x < 0.02) | (x > 0.98) | (y < 0.02) | (y > 0.98)] = (20, 24, 30)
    return out


def sea_chart(n, rng):
    """A paper sea chart: a coast, soundings, a compass rose, rhumb lines."""
    x, y = _xy(n)
    out = shade(_base(n, "sea_chart"), 0.9 + 0.12 * fbm(n, rng, 3, 3)[..., None])
    land = fbm(n, rng, 3, 4) > 0.6
    out[land] = shade(rgb((200, 170, 110)), 1.0)[0, 0]
    edge = land ^ np.roll(land, 1, 0) | land ^ np.roll(land, 1, 1)
    out[edge] = (90, 70, 40)
    cx, cy = 0.68, 0.66
    r = np.hypot(x - cx, y - cy)
    ang = np.arctan2(y - cy, x - cx)
    out[np.abs(r - 0.14) < 0.004] = (120, 40, 30)
    star = (r < 0.14 * (0.3 + 0.7 * np.abs(np.cos(ang * 2)) ** 8))
    out[star] = (120, 40, 30)
    for a in np.linspace(0, np.pi, 8, endpoint=False):
        line = np.abs((x - cx) * np.sin(a) - (y - cy) * np.cos(a)) < 0.002
        out[line & ~land] = out[line & ~land] * 0.7
    for _ in range(30):
        px, py = rng.random(), rng.random()
        if not land[int(py * n) % n, int(px * n) % n]:
            fine_text(out, str(int(rng.integers(2, 40))), (60, 60, 70), px, py, 0.06, 0.03, rng)
    return np.clip(out, 0, 255)


# ---------------------------------------------------------------------------- space

def _panels(n, rng, base, line, k=4):
    x, y = _xy(n)
    out = shade(rgb(base) * np.ones((n, n, 1)), 0.94 + 0.08 * fbm(n, rng, 3, 3)[..., None])
    cell = (np.floor(x * k) + np.floor(y * k) * 7)
    tone = 0.94 + 0.1 * ((np.sin(cell * 12.9898) * 43758.5453) % 1)
    out = shade(out, tone[..., None])
    seam = ((x * k) % 1 < 0.02) | ((y * k) % 1 < 0.02)
    out[seam] = line
    fx, fy = (x * k) % 1, (y * k) % 1
    bolt = ((np.abs(fx - 0.08) < 0.02) | (np.abs(fx - 0.92) < 0.02)) & ((np.abs(fy - 0.08) < 0.02) |
                                                                        (np.abs(fy - 0.92) < 0.02))
    out[bolt] = line
    return out, x, y


def hull_plate(n, rng):
    """Light hull plating: panels in slightly different greys, panel lines,
    fasteners at their corners, a stencilled number and a warning band."""
    out, x, y = _panels(n, rng, S["hull_plate"], (120, 124, 130))
    _text(out, f"{int(rng.integers(10, 99))}-{int(rng.integers(100, 999))}", (70, 74, 84), 0.37, 0.12, 0.42, 0.085)
    band = (y > 0.76) & (y < 0.8) & (x > 0.5)
    out[band & (((x - y) * 20) % 1 < 0.5)] = (220, 170, 40)
    out[band & (((x - y) * 20) % 1 >= 0.5)] = (40, 40, 44)
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def hull_plate_dark(n, rng):
    """Dark hull plating: gunmetal panels, scorch toward the bottom."""
    out, x, y = _panels(n, rng, S["hull_plate_dark"], (34, 36, 42), k=3)
    out = shade(out, (1.0 - 0.25 * np.clip(fbm(n, rng, 4, 3) - 0.5, 0, 1) * y * 2)[..., None])
    return np.clip(out + speckle(n, rng, 5)[:, :, None], 0, 255)


def heat_tiles(n, rng):
    """Black heat-shield tiles in a staggered grid, each a little different."""
    x, y = _xy(n)
    k = 6
    row = (y * k).astype(int)
    fx = (x * k + (row % 2) * 0.5)
    cell = np.floor(fx) + row * 17
    tone = 0.8 + 0.4 * ((np.sin(cell * 78.233) * 43758.5453) % 1)
    out = shade(_base(n, "heat_tiles"), tone[..., None])
    out[((fx % 1) < 0.04) | (((y * k) % 1) < 0.04)] = (70, 70, 74)
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def space_floor(n, rng):
    """A deck of grip plates: raised diamonds, plate seams, a yellow edge line."""
    x, y = _xy(n)
    out = shade(_base(n, "space_floor"), 0.92 + 0.1 * fbm(n, rng, 3, 3)[..., None])
    d = (np.abs(((x * 16) % 1) - 0.5) + np.abs(((y * 16) % 1) - 0.5)) < 0.22
    out[d] *= 1.18
    out[((x * 2) % 1 < 0.012) | ((y * 2) % 1 < 0.012)] = (40, 42, 48)
    out[(y > 0.96)] = (200, 160, 40)
    return np.clip(out, 0, 255)


def _bulkhead(n, rng, name, line):
    x, y = _xy(n)
    out = shade(_base(n, name), 0.94 + 0.08 * fbm(n, rng, 3, 3)[..., None])
    out[(np.abs(x - 0.03) < 0.03) | (np.abs(x - 0.97) < 0.03)] = shade(rgb(S[name]), 0.7)[0, 0]  # ribs
    out[(y < 0.1) | (y > 0.92)] = shade(rgb(S[name]), 0.82)[0, 0]
    panel = (x > 0.12) & (x < 0.88) & (y > 0.2) & (y < 0.8)
    edge = panel & ~((x > 0.13) & (x < 0.87) & (y > 0.21) & (y < 0.79))
    out[edge] = line
    vent = (x > 0.35) & (x < 0.65) & (y > 0.83) & (y < 0.9) & ((x * 40) % 1 < 0.5)
    out[vent] = (30, 30, 34)
    light = (y > 0.12) & (y < 0.15) & (x > 0.2) & (x < 0.8)
    out[light] = (200, 230, 255)
    return np.clip(out + speckle(n, rng, 3)[:, :, None], 0, 255)


def bulkhead(n, rng):
    """A light bulkhead: ribbed panels, an inset panel, a vent, a light strip."""
    return _bulkhead(n, rng, "bulkhead", (150, 156, 166))


def bulkhead_dark(n, rng):
    """A dark bulkhead (engineering, holds)."""
    return _bulkhead(n, rng, "bulkhead_dark", (40, 42, 50))


def pipe_run(n, rng):
    """A wall of pipes and conduits, colour-banded, with brackets."""
    x, y = _xy(n)
    out = _fill(n, (40, 42, 46))
    pipes = [(0.12, 0.07, (150, 150, 156)), (0.3, 0.1, (180, 60, 40)), (0.5, 0.05, (60, 120, 180)),
             (0.66, 0.08, (150, 150, 156)), (0.85, 0.09, (200, 170, 40))]
    for cy, r, col in pipes:
        d = np.abs(y - cy) / r
        m = d < 1
        out[m] = (rgb(col)[0, 0] * (1.15 - 0.6 * d[m, None] ** 2))
    out[(np.abs(x % 0.33 - 0.16) < 0.02)] = (70, 72, 78)
    return np.clip(out, 0, 255)


def space_console(n, rng):
    """A console's face: rows of lit keys, two readouts, a trackpad (lit)."""
    x, y = _xy(n)
    out = _fill(n, (30, 32, 38))
    for k, (u0, u1) in enumerate(((0.05, 0.45), (0.55, 0.95))):
        scr = (x > u0) & (x < u1) & (y > 0.06) & (y < 0.44)
        out[scr] = (10, 30, 40)
        for j in range(6):
            yy = 0.1 + j * 0.055
            ln = scr & (np.abs(y - yy) < 0.008) & (x < u0 + (u1 - u0) * rng.uniform(0.3, 0.95))
            out[ln] = (90, 220, 240) if k == 0 else (250, 180, 60)
    keys = (y > 0.52) & (y < 0.94) & ((x * 12) % 1 > 0.15) & (((y - 0.52) * 9) % 1 > 0.2)
    lit = rng.random((12, 4))
    ki = np.clip((x * 12).astype(int), 0, 11)
    kj = np.clip(((y - 0.52) * 9.5).astype(int), 0, 3)
    on = lit[ki, kj] > 0.5
    out[keys] = (70, 74, 84)
    out[keys & on & (x < 0.5)] = (60, 200, 120)
    out[keys & on & (x >= 0.5)] = (220, 80, 60)
    return out


def star_chart(n, rng):
    """A navigation screen: stars, a few named systems ringed, a plotted
    route (lit)."""
    x, y = _xy(n)
    out = _fill(n, (4, 8, 20))
    out[((x * 8) % 1 < 0.006) | ((y * 8) % 1 < 0.006)] = (14, 24, 50)
    stars = rng.random((n, n)) > 0.994
    out[stars] = (200, 210, 255)
    pts = [(rng.uniform(0.15, 0.85), rng.uniform(0.15, 0.85)) for _ in range(5)]
    for k, (px, py) in enumerate(pts):
        r = np.hypot(x - px, y - py)
        out[r < 0.012] = (255, 230, 150)
        out[np.abs(r - 0.04) < 0.004] = (90, 200, 255)
        if k:
            qx, qy = pts[k - 1]
            t = np.clip(((x - qx) * (px - qx) + (y - qy) * (py - qy)) / ((px - qx) ** 2 + (py - qy) ** 2 + 1e-9),
                        0, 1)
            line = np.hypot(x - (qx + t * (px - qx)), y - (qy + t * (py - qy))) < 0.004
            out[line] = (250, 160, 60)
    return out


def viewport(n, rng):
    """A viewport from inside: a heavy frame round space, stars, a planet's
    limb in a corner (lit)."""
    x, y = _xy(n)
    out = _fill(n, (60, 64, 72))
    win = (x > 0.12) & (x < 0.88) & (y > 0.12) & (y < 0.88)
    out[win] = (2, 4, 12)
    stars = win & (rng.random((n, n)) > 0.992)
    out[stars] = (220, 225, 255)
    r = np.hypot(x - 1.0, y - 1.05)
    planet = win & (r < 0.5)
    out[planet] = shade(rgb((60, 110, 170)), (0.5 + 0.6 * fbm(n, rng, 4, 3))[..., None])[planet]
    out[win & (np.abs(r - 0.5) < 0.015)] = (140, 190, 255)
    out[(~win) & ((x < 0.06) | (x > 0.94) | (y < 0.06) | (y > 0.94))] = (40, 42, 48)
    return np.clip(out, 0, 255)


def cryo_glass(n, rng):
    """A cryo pod's lid: blue-lit glass, frost creeping in from the edges (lit)."""
    x, y = _xy(n)
    out = shade(_base(n, "cryo_glass"), 0.85 + 0.25 * fbm(n, rng, 4, 3)[..., None])
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    frost = (fbm(n, rng, 8, 4) * 0.25 + edge) < 0.2
    out[frost] = out[frost] * 0.4 + rgb((235, 245, 255))[0, 0] * 0.6
    return np.clip(out, 0, 255)


def reactor_glow(n, rng):
    """A reactor core's light: bands of hot cyan through a grille (lit)."""
    x, y = _xy(n)
    out = shade(_base(n, "reactor_glow"), (0.75 + 0.35 * np.sin(y * np.pi * 8) ** 2)[..., None])
    out[(x * 6) % 1 < 0.08] *= 0.45
    return np.clip(out + 20 * fbm(n, rng, 6, 2)[..., None], 0, 255)


def engine_glow(n, rng):
    """An engine nozzle's light: white-hot middle to blue (lit)."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5) / 0.5
    out = rgb((255, 255, 255)) * (1 - r[..., None]) ** 2 + rgb(S["engine_glow"]) * (1 - (1 - r[..., None]) ** 2)
    return np.clip(out * np.ones((n, n, 1)), 0, 255)


def airlock_door(n, rng):
    """An airlock door: hazard chevrons round the edge, a small square window,
    a release wheel's light."""
    x, y = _xy(n)
    out = shade(_base(n, "airlock_door"), 0.94 + 0.08 * fbm(n, rng, 3, 3)[..., None])
    edge = (x < 0.1) | (x > 0.9) | (y < 0.06) | (y > 0.94)
    stripe = (((x + y) * 10) % 1) < 0.5
    out[edge & stripe] = (230, 180, 40)
    out[edge & ~stripe] = (30, 30, 32)
    win = (np.abs(x - 0.5) < 0.12) & (np.abs(y - 0.3) < 0.08)
    out[win] = (20, 40, 60)
    out[(np.abs(x - 0.5) < 0.14) & (np.abs(y - 0.3) < 0.1) & ~win] = (70, 74, 80)
    out[np.hypot(x - 0.75, y - 0.55) < 0.03] = (60, 220, 90)
    out[np.abs(y - 0.5) < 0.006] = (50, 52, 58)
    return np.clip(out, 0, 255)


def _registry_mark(out, x, y, k, cx, cy, r, col):
    lx, ly = (x - cx) / r, (y - cy) / r
    if k == 0:      # a ring and a bar
        m = (np.abs(np.hypot(lx, ly) - 0.7) < 0.15) | ((np.abs(ly) < 0.12) & (np.abs(lx) < 1.0))
    elif k == 1:    # a chevron in a triangle
        m = (ly > -0.8) & (np.abs(lx) < (ly + 0.8) * 0.6) & ~((ly > -0.4) & (np.abs(lx) < (ly + 0.4) * 0.6))
        m |= (np.abs(ly + np.abs(lx) * 0.8 - 0.4) < 0.12) & (np.abs(lx) < 0.6)
    elif k == 2:    # three dots in a row over a bar
        m = (np.hypot(lx, ly + 0.25) < 0.22) | (np.hypot(lx - 0.6, ly + 0.25) < 0.22) | \
            (np.hypot(lx + 0.6, ly + 0.25) < 0.22) | ((np.abs(ly - 0.4) < 0.1) & (np.abs(lx) < 0.9))
    else:           # a split diamond
        m = (np.abs(lx) + np.abs(ly) < 0.9) & ~(np.abs(lx) < 0.08)
    out[m] = col


def space_decal(n, rng):
    """Four invented registries' hull markings, one per band (DECAL_BANDS):
    a mark and a hull code."""
    x, y = _xy(n)
    out = _fill(n, (210, 212, 216))
    colours = [((210, 212, 216), (30, 50, 90)), ((40, 44, 52), (230, 180, 40)), ((150, 30, 30), (240, 240, 240)),
               ((230, 230, 232), (20, 110, 90))]
    for k, (u0, v0, u1, v1) in enumerate(DECAL_BANDS):
        bg, fg = colours[k]
        region = (y >= v0) & (y < v1)
        out[region] = bg
        cy = (v0 + v1) / 2
        sub = out.copy()
        _registry_mark(sub, x, y, k, 0.12, cy, 0.09, fg)
        out[region] = sub[region]
        code = unblocked(lambda r: "".join(chr(65 + int(r.integers(26))) for _ in range(2))
                         + f"-{int(r.integers(100, 9999))}", rng)
        _text(out, code, fg, 0.6, cy, 0.7, 0.13)
    return out


# ---------------------------------------------------------------------------- air

def _riveted(n, rng, name, line):
    x, y = _xy(n)
    out = shade(_base(n, name), 0.95 + 0.08 * fbm(n, rng, 3, 3)[..., None])
    seams = ((x * 2) % 1 < 0.008) | ((y * 4) % 1 < 0.008)
    out[seams] = line
    rivets = (((x * 2) % 1 < 0.03) | ((y * 4) % 1 < 0.03)) & ((((x + y) * 40) % 1) < 0.25)
    rivets &= ~seams
    out[rivets] = shade(rgb(line), 1.25)[0, 0]
    return np.clip(out + speckle(n, rng, 3)[:, :, None], 0, 255)


def air_skin(n, rng):
    """Bare aluminium skin: panels, seams, rows of rivets."""
    return _riveted(n, rng, "air_skin", (128, 134, 142))


def air_white(n, rng):
    """An aircraft's white-painted skin: panels, faint seams, rivets."""
    return _riveted(n, rng, "air_white", (200, 204, 210))


def doped_fabric(n, rng):
    """Doped linen over a frame: ribs showing through as pale lines, stitching along them."""
    x, y = _xy(n)
    out = shade(_base(n, "doped_fabric"), 0.92 + 0.1 * fbm(n, rng, 4, 3)[..., None])
    rib = np.abs((x * 5) % 1 - 0.5) < 0.03
    out[rib] = shade(rgb(S["doped_fabric"]), 1.1)[0, 0]
    stitch = (np.abs((x * 5) % 1 - 0.5) < 0.05) & ((y * 40) % 1 < 0.4) & ~rib
    out[stitch] = shade(rgb(S["doped_fabric"]), 0.8)[0, 0]
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def tail_code(rng):
    """An invented registration: two letters, a dash, three letters or digits."""
    letters = "ABCDEFGHJKLMNPRSTUVWXYZ"

    def make(rng):
        head = "".join(letters[int(rng.integers(len(letters)))] for _ in range(2))
        tail = "".join((letters + "0123456789")[int(rng.integers(33))] for _ in range(3))
        return f"{head}-{tail}"
    return unblocked(make, rng)


def tail_codes(n, rng):
    """Four invented registrations, one per band (NAME_BANDS): dark on white, white on blue, black on
    yellow, white on red."""
    out = _fill(n, (236, 238, 240))
    x, y = _xy(n)
    colours = [((236, 238, 240), (30, 34, 44)), ((34, 60, 120), (240, 240, 240)), ((236, 196, 60), (20, 20, 22)),
               ((170, 40, 36), (245, 240, 230))]
    for i, (u0, v0, u1, v1) in enumerate(NAME_BANDS):
        bg, fg = colours[i]
        out[(y >= v0) & (y < v1)] = bg
        _text(out, tail_code(rng), fg, 0.5, (v0 + v1) / 2, 0.9, 0.16)
    return out


def envelope(n, rng):
    """A balloon's envelope: gores of bright colours side by side (u goes round it), seams between."""
    x, y = _xy(n)
    palette = [(200, 50, 44), (240, 190, 50), (40, 110, 180), (240, 240, 236), (40, 140, 80), (230, 120, 40)]
    order = rng.permutation(len(palette))
    gore = (x * 8).astype(int)
    out = np.zeros((n, n, 3))
    for k in range(8):
        out[gore == k] = palette[order[k % len(palette)]]
    band = (y > 0.45) & (y < 0.55)
    out[band] = shade(out[band], 0.75)
    out[(x * 8) % 1 < 0.02] = (60, 50, 40)
    return np.clip(shade(out, 0.95 + 0.08 * fbm(n, rng, 3, 3)[..., None]), 0, 255)


def runway(n, rng):
    """Runway asphalt: dark grain, tyre marks, a dashed white centre line down the middle (along v)."""
    x, y = _xy(n)
    out = shade(_base(n, "runway"), 0.85 + 0.25 * fbm(n, rng, 6, 4)[..., None])
    marks = fbm(n, rng, 2, 3, stretch=(1, 8)) > 0.7
    out[marks & (np.abs(x - 0.5) < 0.25)] = (36, 36, 38)
    centre = (np.abs(x - 0.5) < 0.02) & ((y * 2) % 1 < 0.6)
    out[centre] = (226, 226, 220)
    return np.clip(out + speckle(n, rng, 6)[:, :, None], 0, 255)


PAINTERS = {f.__name__: f for f in (
    [hull_planks] + HULL_PAINTERS + [antifoul, deck_teak, deck_green, sailcloth, porthole, ship_names, radar_screen,
                                     chart_screen, sea_chart, hull_plate, hull_plate_dark, heat_tiles, space_floor,
                                     bulkhead, bulkhead_dark, pipe_run, space_console, star_chart, viewport,
                                     cryo_glass, reactor_glow, engine_glow, airlock_door, space_decal, air_skin,
                                     air_white, doped_fabric, tail_codes, envelope, runway])}
