"""Atlas tiles for modern buildings (the "modern" layout): carpets, floor
tiles, terrazzo, laminate, parquet and vinyl; painted walls, ceiling tiles
and light panels; flush, glass and lift doors with their call panels; exit
and floor signs; upholstery, bedding, screens, whiteboards, cork boards and
framed art; appliances, worktops, kitchen and bathroom tiles, mirrors and
sanitary ware; mailboxes; and the outsides: smooth render, cladding panels,
spandrel glass and a lobby wall of invented lettering. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down). Words on signs are made up or plain
("EXIT"); logos are invented letters.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, palette, rgb, shade, speckle, value_noise_aniso, worley
from .sitetex import _rand
from .urbantex import _SYL, _cov, _fill, _grain, _paint, _text, _xy

M = atlas.MODERN_COLOURS


def _base(n, name):
    return _fill(n, M[name])


def _rect(x, y, x0, y0, x1, y1):
    return (x >= x0) & (x < x1) & (y >= y0) & (y < y1)


def _frame(x, y, w):
    return (x < w) | (x > 1 - w) | (y < w) | (y > 1 - w)


# --------------------------------------------------------------------------- floors

def _carpet(n, rng, name, loops=0.12):
    out = shade(_base(n, name), 0.9 + 0.14 * fbm(n, rng, 16, 3))
    tufts = rng.random((n, n))
    out[tufts > 0.9] *= 1 + loops
    out[tufts < 0.1] *= 1 - loops
    return out


def carpet_grey(n, rng):
    return _carpet(n, rng, "carpet_grey")


def carpet_blue(n, rng):
    return _carpet(n, rng, "carpet_blue")


def carpet_tile(n, rng):
    """Office carpet tiles, 4 x 4 a tile, laid with the pile turned each time."""
    x, y = _xy(n)
    k = 4
    ix, iy = np.floor(x * k), np.floor(y * k)
    quarter = (ix + iy) % 2
    pile = value_noise_aniso(n, 32, 4, rng)
    pile2 = value_noise_aniso(n, 4, 32, rng)
    out = shade(_base(n, "carpet_tile"), 0.88 + 0.16 * np.where(quarter > 0, pile, pile2))
    tone = _rand(ix * 7 + iy * 13)
    out = shade(out, 0.95 + 0.08 * tone)
    seam = ((x * k) % 1 < 0.012) | ((y * k) % 1 < 0.012)
    out[seam] *= 0.86
    return out + speckle(n, rng, 8)[:, :, None]


def floor_tile(n, rng):
    """Large pale porcelain tiles, 2 x 2 a tile, with grey grout."""
    x, y = _xy(n)
    k = 2
    out = shade(_base(n, "floor_tile"), 0.95 + 0.06 * fbm(n, rng, 6, 4))
    tone = _rand(np.floor(x * k) * 5 + np.floor(y * k) * 17)
    out = shade(out, 0.97 + 0.05 * tone)
    grout = ((x * k) % 1 < 0.012) | ((x * k) % 1 > 0.988) | ((y * k) % 1 < 0.012) | ((y * k) % 1 > 0.988)
    out[grout] = rgb((150, 150, 146))[0, 0]
    return out + speckle(n, rng, 3)[:, :, None]


def tile_dark(n, rng):
    """Dark slate-like stone tiles for lobbies, 2 x 2 a tile."""
    x, y = _xy(n)
    k = 2
    vein = fbm(n, rng, 5, 5, stretch=(1, 3))
    out = shade(_base(n, "tile_dark"), 0.82 + 0.3 * vein)
    out = shade(out, 0.94 + 0.1 * _rand(np.floor(x * k) * 3 + np.floor(y * k) * 11))
    grout = ((x * k) % 1 < 0.008) | ((y * k) % 1 < 0.008)
    out[grout] *= 0.55
    return out + speckle(n, rng, 4)[:, :, None]


def terrazzo(n, rng):
    """Pale cement scattered with chips of stone in three colours."""
    out = shade(_base(n, "terrazzo"), 0.95 + 0.06 * fbm(n, rng, 4, 3))
    d, _, ids = worley(n, 24, rng)
    chip = (d < 0.018 + 0.02 * _rand(ids.astype(float))) & (_rand(ids * 1.7) > 0.35)
    pick = _rand(ids * 3.1)
    cols = [(120, 120, 118), (196, 150, 120), (80, 92, 100)]
    for k, c in enumerate(cols):
        sel = chip & (pick >= k / 3) & (pick < (k + 1) / 3)
        out[sel] = rgb(c)[0, 0] * (0.9 + 0.2 * rng.random())
    return out + speckle(n, rng, 5)[:, :, None]


def laminate(n, rng):
    """Light oak-effect strips, 6 boards a tile, ends staggered."""
    x, y = _xy(n)
    boards = 6
    row = np.floor(y * boards)
    off = _rand(row * 3.7) * 0.7
    piece = np.floor(x + off)
    grain = value_noise_aniso(n, 2, 48, rng)
    out = shade(_base(n, "laminate"), 0.86 + 0.2 * grain)
    out = shade(out, 0.92 + 0.14 * _rand(row * 11 + piece * 5))
    seam = ((y * boards) % 1 < 0.03) | (np.abs(((x + off) % 1)) < 0.006)
    out[seam] *= 0.78
    return out + speckle(n, rng, 3)[:, :, None]


def parquet(n, rng):
    """Herringbone blocks of warm wood."""
    x, y = _xy(n)
    k = 4
    u, v = x * k, y * k
    a = np.floor(u + v)
    b = np.floor(v - u)
    flip = (a + b) % 2
    grain = np.where(flip > 0, value_noise_aniso(n, 4, 32, rng), value_noise_aniso(n, 32, 4, rng))
    out = shade(_base(n, "parquet"), 0.82 + 0.26 * grain)
    out = shade(out, 0.9 + 0.16 * _rand(a * 13 + b * 7))
    edge = (np.abs((u + v) % 1) < 0.035) | (np.abs((v - u) % 1) < 0.035)
    out[edge] *= 0.7
    return out + speckle(n, rng, 3)[:, :, None]


def lino(n, rng):
    """Sheet vinyl: a soft grey-green with flecks."""
    out = shade(_base(n, "lino"), 0.94 + 0.08 * fbm(n, rng, 6, 3))
    fleck = rng.random((n, n))
    out[fleck > 0.985] = rgb((230, 230, 224))[0, 0]
    out[fleck < 0.012] = rgb((70, 80, 78))[0, 0]
    return out


# --------------------------------------------------------------------------- walls and ceilings

def _paint_wall(n, rng, name):
    out = shade(_base(n, name), 0.96 + 0.05 * fbm(n, rng, 8, 3))
    return _grain(out, rng, 0.03)


def drywall(n, rng):
    return _paint_wall(n, rng, "drywall")


def paint_cream(n, rng):
    return _paint_wall(n, rng, "paint_cream")


def paint_sage(n, rng):
    return _paint_wall(n, rng, "paint_sage")


def paint_slate(n, rng):
    return _paint_wall(n, rng, "paint_slate")


def paint_accent(n, rng):
    return _paint_wall(n, rng, "paint_accent")


def ceiling_tile(n, rng):
    """A suspended ceiling: 2 x 2 fissured mineral tiles in a white grid."""
    x, y = _xy(n)
    k = 2
    out = shade(_base(n, "ceiling_tile"), 0.95 + 0.05 * fbm(n, rng, 8, 3))
    pits = rng.random((n, n))
    out[pits > 0.94] *= 0.86
    grid = ((x * k) % 1 < 0.02) | ((x * k) % 1 > 0.98) | ((y * k) % 1 < 0.02) | ((y * k) % 1 > 0.98)
    out[grid] = rgb((246, 246, 244))[0, 0]
    return out


def light_panel(n, rng):
    """An LED panel: bright diffuser, thin frame (drawn unlit)."""
    x, y = _xy(n)
    out = shade(_base(n, "light_panel"), 1.0 - 0.06 * ((x - 0.5) ** 2 + (y - 0.5) ** 2) * 4)
    out[_frame(x, y, 0.04)] = rgb((200, 200, 198))[0, 0]
    return out


# --------------------------------------------------------------------------- doors and signs

def wood_veneer(n, rng):
    grain = value_noise_aniso(n, 3, 40, rng)
    fig = fbm(n, rng, 3, 4, stretch=(1, 6))
    out = shade(_base(n, "wood_veneer"), 0.84 + 0.18 * grain + 0.08 * fig)
    return out + speckle(n, rng, 3)[:, :, None]


def door_flush(n, rng):
    """A flush door in veneer: lever handle, a kick plate."""
    x, y = _xy(n)
    out = wood_veneer(n, rng)
    out[_frame(x, y, 0.02)] *= 0.8
    out[(y > 0.9) & (y < 0.97) & (x > 0.06) & (x < 0.94)] = rgb((180, 182, 186))[0, 0]
    lever = _rect(x, y, 0.72, 0.49, 0.9, 0.52) | _rect(x, y, 0.84, 0.46, 0.88, 0.55)
    out[lever] = rgb((200, 202, 206))[0, 0]
    return out


def door_glass(n, rng):
    """A frameless glass door: sky in the glass, steel rails top and bottom, a long pull bar."""
    x, y = _xy(n)
    out = palette(np.clip(y * 0.8 + 0.3 * fbm(n, rng, 2, 3), 0, 1),
                  [(0.0, (176, 204, 214)), (0.5, (110, 140, 152)), (1.0, (64, 82, 92))])
    glint = np.abs((x - y * 0.5) - 0.2) < 0.04
    out[glint] = mix(out[glint], rgb((232, 242, 246))[0, 0], 0.4)
    steel = (y < 0.05) | (y > 0.92)
    out[steel] = rgb((168, 172, 178))[0, 0]
    out[_rect(x, y, 0.8, 0.3, 0.83, 0.7)] = rgb((196, 198, 204))[0, 0]
    return out + speckle(n, rng, 2)[:, :, None]


def lift_door(n, rng):
    """Brushed steel lift doors meeting in the middle."""
    x, y = _xy(n)
    brush = value_noise_aniso(n, 64, 2, rng)
    out = shade(_base(n, "lift_door"), 0.86 + 0.2 * brush)
    seam = np.abs(x - 0.5) < 0.008
    out[seam] *= 0.5
    out[_frame(x, y, 0.015)] *= 0.75
    return out


def lift_panel(n, rng):
    """A steel call panel: up and down buttons, a floor display above."""
    x, y = _xy(n)
    out = shade(_base(n, "lift_panel"), 0.9 + 0.12 * value_noise_aniso(n, 64, 2, rng))
    disp = _rect(x, y, 0.3, 0.12, 0.7, 0.3)
    out[disp] = rgb((20, 22, 24))[0, 0]
    _text(out, str(int(rng.integers(1, 9))), (255, 140, 40), 0.5, 0.21, 0.2, 0.12)
    for cy, up in ((0.55, True), (0.75, False)):
        d = np.hypot(x - 0.5, y - cy)
        out[d < 0.09] = rgb((60, 62, 66))[0, 0]
        tri = (np.abs(x - 0.5) < (0.045 - np.abs(y - cy)) * (1.0 if up else 1.0)) & (np.abs(y - cy) < 0.04)
        out[tri & (d < 0.06)] = rgb((240, 240, 236))[0, 0]
    return out


def exit_sign(n, rng):
    """A green box sign: an arrow and the word EXIT (drawn unlit)."""
    x, y = _xy(n)
    out = _base(n, "exit_sign")
    out[_frame(x, y, 0.05)] = rgb((240, 244, 240))[0, 0]
    _text(out, "EXIT", (246, 250, 246), 0.6, 0.5, 0.5, 0.3)
    arrow = (np.abs(y - 0.5) < 0.05) & (x > 0.12) & (x < 0.3)
    head = (x > 0.08) & (x < 0.2) & (np.abs(y - 0.5) < (0.2 - x) * 1.4)
    out[arrow | head] = rgb((246, 250, 246))[0, 0]
    return out


def floor_sign(n, rng):
    """A wayfinding sign: a big floor number and stripes of made-up names."""
    x, y = _xy(n)
    out = shade(_base(n, "floor_sign"), 0.96 + 0.04 * fbm(n, rng, 4, 2))
    _text(out, str(int(rng.integers(1, 10))), (240, 240, 236), 0.22, 0.5, 0.3, 0.6)
    for k in range(3):
        cy = 0.25 + 0.25 * k
        word = "".join(_SYL[int(i)] for i in rng.integers(0, len(_SYL), 2))
        _text(out, word, (220, 224, 228), 0.68, cy, 0.5, 0.12)
    return out


def logo_wall(n, rng):
    """A lobby feature wall: a made-up company name in metal letters on dark panels."""
    x, y = _xy(n)
    out = shade(_base(n, "logo_wall"), 0.9 + 0.12 * value_noise_aniso(n, 3, 40, rng))
    out[((x * 4) % 1) < 0.01] *= 0.7
    word = "".join(_SYL[int(i)] for i in rng.integers(0, len(_SYL), 2))
    _text(out, word, (214, 190, 130), 0.5, 0.45, 0.8, 0.22)
    out[_rect(x, y, 0.2, 0.6, 0.8, 0.615)] = rgb((214, 190, 130))[0, 0]
    return out


# --------------------------------------------------------------------------- soft things

def _fabric(n, rng, name, weave=0.08):
    x, y = _xy(n)
    out = shade(_base(n, name), 0.9 + 0.14 * fbm(n, rng, 6, 3))
    w = ((np.floor(x * n / 2) + np.floor(y * n / 2)) % 2) * weave
    out = shade(out, 1.0 - w + weave / 2)
    return out + speckle(n, rng, 5)[:, :, None]


def fabric_grey(n, rng):
    return _fabric(n, rng, "fabric_grey")


def fabric_blue(n, rng):
    return _fabric(n, rng, "fabric_blue")


def fabric_teal(n, rng):
    return _fabric(n, rng, "fabric_teal")


def fabric_mustard(n, rng):
    return _fabric(n, rng, "fabric_mustard")


def linen(n, rng):
    out = shade(_base(n, "linen"), 0.94 + 0.08 * fbm(n, rng, 3, 4, stretch=(1, 3)))
    return out + speckle(n, rng, 3)[:, :, None]


def duvet(n, rng):
    """A duvet cover with broad stripes."""
    x, y = _xy(n)
    out = shade(_base(n, "duvet"), 0.92 + 0.1 * fbm(n, rng, 3, 4))
    stripe = (np.floor(x * 6) % 2) == 1
    out[stripe] = mix(out[stripe], rgb((236, 232, 222))[0, 0], 0.7)
    return out + speckle(n, rng, 3)[:, :, None]


# --------------------------------------------------------------------------- screens, boards and pictures

def monitor(n, rng):
    """A screen showing a made-up app: a sidebar, a header and rows (drawn unlit)."""
    x, y = _xy(n)
    out = _base(n, "monitor")
    out[x < 0.22] = rgb((40, 52, 70))[0, 0]
    out[_rect(x, y, 0.22, 0.0, 1.0, 0.12)] = rgb((60, 110, 170))[0, 0]
    for k in range(6):
        cy = 0.2 + 0.12 * k
        w = 0.3 + 0.4 * rng.random()
        out[_rect(x, y, 0.28, cy, 0.28 + w, cy + 0.04)] = rgb((150, 160, 176))[0, 0]
    for k in range(4):
        out[_rect(x, y, 0.04, 0.18 + 0.1 * k, 0.18, 0.22 + 0.1 * k)] = rgb((110, 130, 160))[0, 0]
    out[_frame(x, y, 0.03)] = rgb((24, 24, 26))[0, 0]
    return out


def tv_screen(n, rng):
    """A switched-off TV: dark glass with a faint reflection."""
    x, y = _xy(n)
    out = shade(_base(n, "tv_screen"), 1.0 + 0.6 * np.clip(0.3 - np.abs((x - y * 0.6) - 0.3), 0, 1))
    out[_frame(x, y, 0.02)] = rgb((14, 14, 16))[0, 0]
    return out


def whiteboard(n, rng):
    """A whiteboard with marker scribbles, boxes and arrows."""
    x, y = _xy(n)
    out = shade(_base(n, "whiteboard"), 0.97 + 0.03 * fbm(n, rng, 3, 2))
    pens = [(30, 60, 150), (40, 40, 44), (170, 40, 40), (30, 120, 60)]
    for _ in range(9):
        c = pens[int(rng.integers(len(pens)))]
        x0, y0 = rng.uniform(0.08, 0.7), rng.uniform(0.1, 0.85)
        if rng.random() < 0.4:   # a box
            w, h = rng.uniform(0.12, 0.25), rng.uniform(0.08, 0.15)
            d = np.maximum(np.abs(x - x0 - w / 2) - w / 2, np.abs(y - y0 - h / 2) - h / 2)
            _paint(out, c, _cov(np.abs(d) - 0.004, n))
        else:                    # a line of writing
            w = rng.uniform(0.15, 0.35)
            wave = 0.008 * np.sin(x * 140 + rng.uniform(0, 6))
            _paint(out, c, _cov(np.maximum(np.abs(y - y0 - wave) - 0.006, np.maximum(x0 - x, x - x0 - w)), n))
    out[_frame(x, y, 0.025)] = rgb((180, 184, 190))[0, 0]
    return out


def corkboard(n, rng):
    """Cork with pinned notes."""
    x, y = _xy(n)
    out = shade(_base(n, "corkboard"), 0.8 + 0.35 * fbm(n, rng, 24, 3))
    notes = [(250, 240, 140), (240, 240, 236), (170, 220, 240), (250, 190, 200)]
    for _ in range(6):
        c = notes[int(rng.integers(len(notes)))]
        x0, y0 = rng.uniform(0.08, 0.7), rng.uniform(0.08, 0.7)
        w, h = rng.uniform(0.14, 0.24), rng.uniform(0.14, 0.22)
        out[_rect(x, y, x0, y0, x0 + w, y0 + h)] = rgb(c)[0, 0]
        out[np.hypot(x - x0 - w / 2, y - y0 - 0.02) < 0.012] = rgb((200, 40, 40))[0, 0]
    out[_frame(x, y, 0.04)] = rgb((150, 112, 70))[0, 0]
    return out


def artwork(n, rng):
    """An abstract painting: overlapping soft colour fields in a thin frame."""
    x, y = _xy(n)
    pal = [(214, 120, 80), (60, 100, 140), (230, 196, 110), (120, 150, 110), (190, 80, 90), (236, 230, 216)]
    out = _fill(n, pal[int(rng.integers(len(pal)))])
    for _ in range(4):
        c = pal[int(rng.integers(len(pal)))]
        cx, cy, r = rng.uniform(0.2, 0.8), rng.uniform(0.2, 0.8), rng.uniform(0.12, 0.3)
        if rng.random() < 0.5:
            d = np.hypot(x - cx, y - cy) - r
        else:
            d = np.maximum(np.abs(x - cx) - r, np.abs(y - cy) - r * 0.6)
        _paint(out, c, _cov(d, n, 2.0) * 0.85)
    out = shade(out, 0.94 + 0.08 * fbm(n, rng, 8, 3))
    out[_frame(x, y, 0.04)] = rgb((30, 30, 32))[0, 0]
    return out


def artwork_2(n, rng):
    """A landscape print: sky, hills, a sun, in a pale frame with a mount."""
    x, y = _xy(n)
    out = palette(y, [(0.0, (150, 190, 220)), (0.6, (236, 214, 180)), (1.0, (236, 214, 180))])
    sun = np.hypot(x - rng.uniform(0.3, 0.7), y - 0.35) < 0.08
    out[sun] = rgb((250, 220, 150))[0, 0]
    for k, c in enumerate([(110, 140, 120), (80, 110, 96), (60, 84, 76)]):
        h = 0.5 + 0.1 * k + 0.06 * np.sin(x * (5 + 3 * k) + rng.uniform(0, 6))
        out[y > h] = rgb(c)[0, 0]
    mount = _frame(x, y, 0.12)
    out[mount] = rgb((240, 238, 230))[0, 0]
    out[_frame(x, y, 0.04)] = rgb((214, 204, 180))[0, 0]
    return out


# --------------------------------------------------------------------------- kitchens and bathrooms

def appliance(n, rng):
    """White enamel."""
    x, y = _xy(n)
    out = shade(_base(n, "appliance"), 0.96 + 0.05 * (1 - y))
    return out + speckle(n, rng, 2)[:, :, None]


def countertop(n, rng):
    """Speckled stone worktop."""
    out = shade(_base(n, "countertop"), 0.85 + 0.25 * fbm(n, rng, 8, 4))
    fleck = rng.random((n, n))
    out[fleck > 0.95] = rgb((200, 196, 190))[0, 0]
    out[fleck < 0.04] = rgb((30, 30, 32))[0, 0]
    return out


def _tiles(n, rng, name, kx, ky, offset, grout):
    x, y = _xy(n)
    row = np.floor(y * ky)
    u = x * kx + offset * (row % 2)
    out = shade(_base(n, name), 0.96 + 0.06 * fbm(n, rng, 6, 3))
    out = shade(out, 0.97 + 0.05 * _rand(np.floor(u) * 7 + row * 3))
    gap = (u % 1 < 0.04) | ((y * ky) % 1 < 0.06)
    out[gap] = rgb(grout)[0, 0]
    shine = ((y * ky) % 1 > 0.1) & ((y * ky) % 1 < 0.22)
    out[shine & ~gap] *= 1.05
    return out


def kitchen_tile(n, rng):
    """Subway tiles in a running bond."""
    return _tiles(n, rng, "kitchen_tile", 4, 8, 0.5, (190, 190, 186))


def bath_tile(n, rng):
    """Small square tiles."""
    return _tiles(n, rng, "bath_tile", 8, 8, 0.0, (220, 224, 226))


def mirror(n, rng):
    x, y = _xy(n)
    out = palette(np.clip(y * 0.7 + 0.2 * fbm(n, rng, 2, 2), 0, 1),
                  [(0.0, (210, 220, 224)), (1.0, (140, 154, 160))])
    streak = np.abs((x - y * 0.4) - 0.3) < 0.05
    out[streak] = mix(out[streak], rgb((246, 250, 252))[0, 0], 0.5)
    return out


def porcelain(n, rng):
    x, y = _xy(n)
    out = shade(_base(n, "porcelain"), 0.95 + 0.06 * (1 - np.abs(x - 0.5) * 2))
    return out + speckle(n, rng, 2)[:, :, None]


def mailbox(n, rng):
    """A bank of steel mailboxes: 4 x 4 small doors with slots and name strips."""
    x, y = _xy(n)
    k = 4
    out = shade(_base(n, "mailbox"), 0.9 + 0.12 * value_noise_aniso(n, 48, 2, rng))
    fx, fy = (x * k) % 1, (y * k) % 1
    out[(fx < 0.04) | (fy < 0.04)] *= 0.6
    out[(np.abs(fy - 0.3) < 0.04) & (fx > 0.2) & (fx < 0.8)] = rgb((40, 42, 46))[0, 0]
    out[(np.abs(fy - 0.62) < 0.05) & (fx > 0.3) & (fx < 0.7)] = rgb((236, 234, 226))[0, 0]
    out[np.hypot(fx - 0.82, fy - 0.8) < 0.05] = rgb((200, 170, 90))[0, 0]
    return out


# --------------------------------------------------------------------------- outsides

def render(n, rng):
    """Smooth painted render, a little stained toward the bottom."""
    x, y = _xy(n)
    out = shade(_base(n, "render"), 0.94 + 0.08 * fbm(n, rng, 6, 4))
    stain = np.clip(y - 0.7, 0, 1) * 0.3 * fbm(n, rng, 8, 3, stretch=(1, 4))
    out = shade(out, 1.0 - stain)
    return _grain(out, rng, 0.04)


def cladding(n, rng):
    """Fibre-cement panels, 2 x 2 a tile, with open joints and fixings."""
    x, y = _xy(n)
    k = 2
    out = shade(_base(n, "cladding"), 0.92 + 0.1 * fbm(n, rng, 4, 4))
    out = shade(out, 0.94 + 0.1 * _rand(np.floor(x * k) * 5 + np.floor(y * k) * 9))
    fx, fy = (x * k) % 1, (y * k) % 1
    out[(fx < 0.015) | (fy < 0.015)] = rgb((40, 42, 44))[0, 0]
    for px in (0.1, 0.9):
        for py in (0.1, 0.9):
            out[np.hypot(fx - px, fy - py) < 0.018] *= 0.8
    return out + speckle(n, rng, 4)[:, :, None]


def spandrel(n, rng):
    """Opaque dark glass over a floor slab, with the mullions of the curtain wall."""
    x, y = _xy(n)
    out = shade(_base(n, "spandrel"), 0.9 + 0.2 * (1 - y) + 0.06 * fbm(n, rng, 2, 3))
    mull = ((x * 2) % 1 < 0.03) | ((x * 2) % 1 > 0.97)
    out[mull] = rgb((70, 76, 84))[0, 0]
    return out


PAINTERS = {name: fn for name, fn in globals().items() if name in atlas.MODERN_COLOURS and callable(fn)}
