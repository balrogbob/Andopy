"""Atlas tiles of the "tabletop" layout: felts, woods, marble, ivory and ebony, the boards (chequers for chess
and draughts, a go grid, a roll-and-move track, a hex grid), dice faces (pips on a 3x3 grid of cells,
numbers 1..20 on a 5x5 grid: see PIP_CELLS and NUMBER_CELLS), plastics for game pieces, a card face and
back (in the middle 5/7 of the tile, where a card's top lands), poker chips, go stones, metals, glass and
sand, hex terrain tops (grass, forest, hills, mountain, field, desert, water, snow), and the instruments'
materials: a spruce top, rosewood, a sunburst finish, piano keys (one octave across the tile: see
OCTAVE_KEYS), piano black, a drum head and a sparkle drum shell, cymbal bronze (turned rings round the
tile's centre), nickel, speaker cloth and accordion bellows (pleats across u). Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an n x n x 3 float image (u right,
v down).
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, palette, rgb, shade, speckle
from .lettering import fine_text
from .urbantex import _cov, _fill, _paint, _xy

COLOURS = atlas.TABLETOP_COLOURS
SLOTS = atlas.TABLETOP_SLOTS
PLASTICS = ["red", "blue", "green", "yellow", "white", "black", "purple", "orange"]
CHIPS = ["red", "blue", "green", "black"]
HEX_TERRAINS = ["grass", "forest", "hills", "mountain", "field", "desert", "water", "snow"]
PIP_CELLS = 3          # pips_*: face k (1..6) in cell (k-1) % 3, (k-1) // 3 of a 3x3 grid
NUMBER_CELLS = 5       # numbers_*: k (1..20) in cell (k-1) % 5, (k-1) // 5 of a 5x5 grid
CARD_SPAN = 5 / 7      # card_face / card_back fill the middle 5/7 of the tile across (a card is 5:7)
BOARD_BORDER = 0.06    # chess_board, draughts_board: the frame round the 8x8 squares, of the tile


def _base(n, name, rng, grain=6.0):
    return _fill(n, COLOURS[name]) + speckle(n, rng, grain)[..., None]


def _wood(n, rng, name, rings=9.0):
    x, y = _xy(n)
    g = fbm(n, rng, 2, 4, stretch=(1, 8))
    band = 0.5 + 0.5 * np.sin((y + g * 0.35) * rings * 2 * np.pi)
    return shade(_base(n, name, rng, 4.0), 0.82 + 0.26 * band)


def _felt(name):
    def paint(n, rng):
        return shade(_base(n, name, rng, 10.0), 0.94 + 0.1 * fbm(n, rng, 16, 3))
    return paint


def _marble(name, vein):
    def paint(n, rng):
        x, y = _xy(n)
        g = fbm(n, rng, 3, 5)
        v = np.abs(np.sin((x * 1.3 + y * 0.7 + g * 1.8) * 5.0))
        out = _base(n, name, rng, 3.0)
        return mix(out, rgb(vein), np.clip(0.35 - v, 0, 0.35) / 0.35 * 0.7)
    return paint


def _plastic(name):
    def paint(n, rng):
        x, y = _xy(n)
        return shade(_base(n, name, rng, 2.0), 1.06 - 0.14 * y)
    return paint


def _metal(name):
    def paint(n, rng):
        return shade(_base(n, name, rng, 3.0), 0.85 + 0.3 * fbm(n, rng, 2, 4, stretch=(1, 10)))
    return paint


def chequer(n, rng, light, dark, frame, border=BOARD_BORDER):
    x, y = _xy(n)
    inner = (x > border) & (x < 1 - border) & (y > border) & (y < 1 - border)
    cx = np.floor((x - border) / (1 - 2 * border) * 8)
    cy = np.floor((y - border) / (1 - 2 * border) * 8)
    out = np.where(((cx + cy) % 2 == 0)[..., None], rgb(light), rgb(dark)) + speckle(n, rng, 4)[..., None]
    g = fbm(n, rng, 2, 3, stretch=(1, 6))
    out = shade(out, 0.92 + 0.12 * g)
    edge = _fill(n, frame) * (0.85 + 0.2 * g)[..., None]
    out = np.where(inner[..., None], out, edge)
    line = np.abs(np.minimum.reduce([np.abs(x - border), np.abs(x - 1 + border), np.abs(y - border),
                                     np.abs(y - 1 + border)]))
    return _paint(out, (220, 190, 110), _cov(line - 0.004, n))


def chess_board(n, rng):
    """8x8 squares of maple and walnut in a walnut frame (BOARD_BORDER wide), a light square bottom right."""
    return chequer(n, rng, (222, 190, 140), (108, 70, 44), (70, 44, 28))


def draughts_board(n, rng):
    return chequer(n, rng, (236, 226, 196), (60, 120, 70), (40, 50, 40))


def go_board(n, rng):
    """A 19x19 grid of lines (the outer lines BOARD_BORDER in from the edge) with the nine star points."""
    x, y = _xy(n)
    out = _wood(n, rng, "go_board", 5.0)
    b = BOARD_BORDER
    step = (1 - 2 * b) / 18
    gx, gy = (x - b) / step, (y - b) / step
    inside = (x > b - 0.003) & (x < 1 - b + 0.003) & (y > b - 0.003) & (y < 1 - b + 0.003)
    lx = np.abs(gx - np.round(gx)) * step
    ly = np.abs(gy - np.round(gy)) * step
    out = _paint(out, (40, 30, 20), _cov(np.minimum(lx, ly) - 0.0018, n) * inside)
    for i in (3, 9, 15):
        for j in (3, 9, 15):
            d = np.hypot(x - (b + i * step), y - (b + j * step)) - 0.008
            out = _paint(out, (40, 30, 20), _cov(d, n))
    return out


TRACK_GROUPS = [(170, 90, 60), (120, 180, 220), (210, 90, 170), (236, 150, 50), (220, 50, 50), (240, 220, 60),
                (60, 160, 90), (50, 70, 170)]


def track_board(n, rng):
    """A roll-and-move board: 40 squares round the edge (11 to a side, corners bigger), coloured bands in
    eight groups, and a compass star in the middle."""
    x, y = _xy(n)
    out = _base(n, "track_board", rng, 3.0)
    c, s = 0.13, (1 - 2 * 0.13) / 9
    band = 0.035
    line = np.full(x.shape, 9.0)
    horiz = (y < c) | (y > 1 - c)
    vert = (x < c) | (x > 1 - c)
    for k in range(10):
        t = c + k * s
        line = np.minimum(line, np.where(horiz, np.abs(x - t), 9.0))
        line = np.minimum(line, np.where(vert, np.abs(y - t), 9.0))
    ring = (x < c) | (x > 1 - c) | (y < c) | (y > 1 - c)
    for side in range(4):
        for k in range(9):
            g = TRACK_GROUPS[(side * 2 + k // 5) % 8]
            if k in (2, 6):
                continue
            t0, t1 = c + k * s, c + (k + 1) * s
            if side == 0:
                m = (y > 1 - c) & (y < 1 - c + band) & (x > t0) & (x < t1)
            elif side == 1:
                m = (x < c) & (x > c - band) & (y > t0) & (y < t1)
            elif side == 2:
                m = (y < c) & (y > c - band) & (x > 1 - t1) & (x < 1 - t0)
            else:
                m = (x > 1 - c) & (x < 1 - c + band) & (y > 1 - t1) & (y < 1 - t0)
            out = np.where(m[..., None], rgb(g), out)
    out = _paint(out, (30, 30, 30), _cov(line - 0.002, n) * ring)
    out = _paint(out, (30, 30, 30), _cov(np.abs(np.maximum(np.abs(x - 0.5), np.abs(y - 0.5)) - (0.5 - c)) - 0.002, n))
    ang = np.arctan2(y - 0.5, x - 0.5)
    r = np.hypot(x - 0.5, y - 0.5)
    star = r - 0.18 * (0.45 + 0.55 * np.abs(np.cos(ang * 2)) ** 6)
    out = _paint(out, (200, 40, 40), _cov(star, n))
    out = _paint(out, (240, 236, 220), _cov(r - 0.03, n))
    return out


def hex_board(n, rng):
    """Parchment with a grid of pointy-topped hexes (4 across the tile)."""
    x, y = _xy(n)
    out = shade(_base(n, "hex_board", rng, 4.0), 0.9 + 0.14 * fbm(n, rng, 3, 4))
    s = 1 / 4 / np.sqrt(3)                     # hex radius so that 4 fit across
    w, hstep = s * np.sqrt(3), s * 1.5
    d1 = np.full(x.shape, 9.0)
    d2 = np.full(x.shape, 9.0)
    for j in range(-1, int(1 / hstep) + 2):
        for i in range(-1, 6):
            cx, cy = (i + 0.5 * (j % 2)) * w, j * hstep
            d = np.hypot(x - cx, y - cy)
            d2 = np.where(d < d1, d1, np.minimum(d2, d))
            d1 = np.minimum(d1, d)
    d = (d2 - d1) / 2                          # distance to the edge between the two nearest hexes
    return _paint(out, (110, 80, 50), _cov(d - 0.003, n))


def _cell_grid(n, cells):
    x, y = _xy(n)
    cx, cy = np.floor(x * cells), np.floor(y * cells)
    return x * cells - cx, y * cells - cy, cx, cy


PIP_SPOTS = {1: [(0.5, 0.5)], 2: [(0.27, 0.27), (0.73, 0.73)], 3: [(0.25, 0.25), (0.5, 0.5), (0.75, 0.75)],
             4: [(0.27, 0.27), (0.73, 0.27), (0.27, 0.73), (0.73, 0.73)],
             5: [(0.27, 0.27), (0.73, 0.27), (0.5, 0.5), (0.27, 0.73), (0.73, 0.73)],
             6: [(0.27, 0.24), (0.73, 0.24), (0.27, 0.5), (0.73, 0.5), (0.27, 0.76), (0.73, 0.76)]}


def _pips(name, pip):
    def paint(n, rng):
        out = shade(_base(n, name, rng, 3.0), 1.0)
        u, v, cx, cy = _cell_grid(n, PIP_CELLS)
        k = cy * PIP_CELLS + cx + 1
        for face, spots in PIP_SPOTS.items():
            r = 0.13 if face == 1 else 0.09
            d = np.full(u.shape, 9.0)
            for sx, sy in spots:
                d = np.minimum(d, np.hypot(u - sx, v - sy) - r)
            out = _paint(out, pip if face != 1 or name != "pips_ivory" else (190, 30, 36),
                         _cov(d / PIP_CELLS, n) * (k == face))
        return out
    return paint


def _numbers(name, ink):
    def paint(n, rng):
        out = _base(n, name, rng, 3.0)
        cell = 1 / NUMBER_CELLS
        for k in range(1, 21):
            cx, cy = (k - 1) % NUMBER_CELLS, (k - 1) // NUMBER_CELLS
            label = str(k) + ("." if k in (6, 9) else "")
            fine_text(out, label, ink, (cx + 0.5) * cell, (cy + 0.5) * cell, cell * 0.46, cell * 0.36, rng)
        return out
    return paint


def _card(n, back):
    from . import cards
    w = max(8, int(n * CARD_SPAN))
    h = min(n, int(round(w * 1.4)))
    img = (cards.card_back(3, w, h) if back else cards.card_face(1, 0, w, h)).astype(float)
    out = _fill(n, (240, 236, 226) if not back else (250, 250, 250))
    x0, y0 = (n - w) // 2, (n - h) // 2
    a = img[..., 3:4] / 255
    out[y0:y0 + h, x0:x0 + w] = out[y0:y0 + h, x0:x0 + w] * (1 - a) + img[..., :3] * a
    return out


def card_edge(n, rng):
    """The side of a stack of cards: fine paper lines."""
    x, y = _xy(n)
    out = _base(n, "card_edge", rng, 3.0)
    return shade(out, 0.9 + 0.1 * (np.sin(y * n * 1.6) > 0))


def _chip(name):
    def paint(n, rng):
        x, y = _xy(n)
        out = _base(n, name, rng, 3.0)
        r = np.hypot(x - 0.5, y - 0.5)
        ang = np.arctan2(y - 0.5, x - 0.5)
        spots = (r > 0.4) & (r < 0.48) & ((ang / (2 * np.pi) * 8) % 1 < 0.3)
        out = np.where(spots[..., None], rgb((240, 240, 236)), out)
        out = _paint(out, (240, 240, 236), _cov(np.abs(r - 0.38) - 0.006, n))
        out = _paint(out, (240, 240, 236), _cov(np.abs(r - 0.28) - 0.006, n))
        return out
    return paint


def _hex(kind):
    def paint(n, rng):
        x, y = _xy(n)
        g = fbm(n, rng, 4, 4)
        out = shade(_base(n, "hex_" + kind, rng, 6.0), 0.85 + 0.3 * g)
        if kind == "forest":
            d = fbm(n, rng, 12, 2)
            out = mix(out, rgb((24, 60, 34)), (d > 0.55).astype(float) * 0.8)
        elif kind == "hills":
            out = shade(out, 0.9 + 0.12 * np.sin(g * 30))
        elif kind == "mountain":
            out = mix(out, rgb((236, 236, 240)), np.clip((g - 0.62) * 6, 0, 1))
        elif kind == "field":
            out = shade(out, 0.88 + 0.16 * (np.sin((x + y) * 50) > 0))
        elif kind == "desert":
            out = shade(out, 0.92 + 0.1 * np.sin((y + g * 0.3) * 40))
        elif kind == "water":
            out = mix(out, rgb((150, 200, 236)), np.clip(np.sin((x * 0.4 + y + g * 0.3) * 60) - 0.8, 0, 1) * 3)
        elif kind == "snow":
            out = mix(out, rgb((200, 214, 230)), np.clip(g - 0.6, 0, 1) * 2)
        return out
    return paint


def _stone(name, light):
    def paint(n, rng):
        x, y = _xy(n)
        out = _base(n, name, rng, 2.0)
        if light:
            out = shade(out, 0.96 + 0.05 * np.sin(y * 40 + fbm(n, rng, 2, 3) * 4))
        return shade(out, 1.1 - 0.25 * np.hypot(x - 0.35, y - 0.35))
    return paint


def leather(n, rng):
    return shade(_base(n, "leather", rng, 8.0), 0.85 + 0.25 * fbm(n, rng, 24, 2))


def paper(n, rng):
    x, y = _xy(n)
    out = _base(n, "paper", rng, 3.0)
    lines = (np.abs((y * 16) % 1 - 0.5) > 0.46) & (y > 0.12)
    out = np.where(lines[..., None], rgb((150, 180, 220)), out)
    return _paint(out, (220, 90, 90), _cov(np.abs(x - 0.12) - 0.003, n))


def cork(n, rng):
    return shade(_base(n, "cork", rng, 30.0), 0.85 + 0.25 * fbm(n, rng, 20, 2))


def sand(n, rng):
    return _base(n, "sand", rng, 24.0)


def glass(n, rng):
    x, y = _xy(n)
    out = _base(n, "glass", rng, 2.0)
    return mix(out, rgb((255, 255, 255)), np.clip(0.06 - np.abs(x - y - 0.2), 0, 0.06) / 0.06 * 0.6)


PAINTERS = {
    "felt_green": _felt("felt_green"), "felt_red": _felt("felt_red"), "felt_blue": _felt("felt_blue"),
    "felt_black": _felt("felt_black"),
    "walnut": lambda n, rng: _wood(n, rng, "walnut"), "maple": lambda n, rng: _wood(n, rng, "maple", 6.0),
    "ebony": lambda n, rng: _wood(n, rng, "ebony", 14.0), "mahogany": lambda n, rng: _wood(n, rng, "mahogany"),
    "ivory": _marble("ivory", (220, 206, 176)),
    "marble_white": _marble("marble_white", (150, 150, 160)), "marble_black": _marble("marble_black", (150, 150, 150)),
    "cork": cork, "chess_board": chess_board, "draughts_board": draughts_board, "go_board": go_board,
    "track_board": track_board, "hex_board": hex_board,
    "pips_ivory": _pips("pips_ivory", (24, 24, 28)), "pips_red": _pips("pips_red", (245, 245, 240)),
    "numbers_ivory": _numbers("numbers_ivory", (24, 24, 28)), "numbers_blue": _numbers("numbers_blue", (245, 245, 240)),
    "card_face": lambda n, rng: _card(n, False), "card_back": lambda n, rng: _card(n, True), "card_edge": card_edge,
    "gold": _metal("gold"), "silver": _metal("silver"), "brass": _metal("brass"), "glass": glass, "sand": sand,
    "stone_white": _stone("stone_white", True), "stone_black": _stone("stone_black", False),
    "leather": leather, "paper": paper,
}
PAINTERS.update({f"plastic_{c}": _plastic(f"plastic_{c}") for c in PLASTICS})
PAINTERS.update({f"chip_{c}": _chip(f"chip_{c}") for c in CHIPS})
PAINTERS.update({f"hex_{k}": _hex(k) for k in HEX_TERRAINS})


# --------------------------------------------------------------------------- instruments

OCTAVE_KEYS = 7        # piano_keys: seven white keys across the tile; the black keys sit in the back (low v) 62%
BLACK_KEYS = [1, 2, 4, 5, 6]   # a black key sits on the left edge of these white keys (C# D# F# G# A#)
BLACK_DEPTH = 0.62


def spruce_top(n, rng):
    x, y = _xy(n)
    g = fbm(n, rng, 2, 3, stretch=(10, 1))
    lines = 0.5 + 0.5 * np.sin((x + g * 0.05) * 70 * np.pi)
    return shade(_base(n, "spruce_top", rng, 3.0), 0.94 + 0.08 * lines)


def rosewood(n, rng):
    out = _wood(n, rng, "rosewood", 16.0)
    streak = fbm(n, rng, 3, 4, stretch=(1, 12))
    return mix(out, rgb((40, 18, 14)), np.clip(streak - 0.6, 0, 0.3) / 0.3 * 0.7)


def sunburst(n, rng):
    """Amber at the middle darkening to near black at the rim (a guitar top seen face on)."""
    x, y = _xy(n)
    r = np.clip(np.hypot(x - 0.5, (y - 0.5) * 0.9) / 0.5, 0, 1)
    grain = 0.95 + 0.06 * np.sin((x + fbm(n, rng, 2, 3, stretch=(10, 1)) * 0.05) * 60 * np.pi)
    col = palette(r, [(0.0, (232, 168, 60)), (0.45, (210, 120, 30)), (0.75, (110, 40, 16)), (1.0, (30, 14, 10))])
    return shade(col, grain)


def piano_keys(n, rng):
    """One octave of keys, the player at the bottom (v = 1): white keys with gaps, black keys at the back."""
    x, y = _xy(n)
    out = _base(n, "piano_keys", rng, 1.5)
    w = 1.0 / OCTAVE_KEYS
    gap = np.abs(((x + w / 2) % w) - w / 2) - 0.004
    out = _paint(out, (120, 118, 112), _cov(gap, n))
    out = shade(out, 1.0 - 0.08 * y)
    for k in BLACK_KEYS:
        d = np.maximum(np.abs(x - k * w) - w * 0.3, y - BLACK_DEPTH)
        out = _paint(out, (22, 22, 26), _cov(d, n))
        out = _paint(out, (60, 60, 66), _cov(np.maximum(np.abs(x - k * w) - w * 0.18, np.abs(y - BLACK_DEPTH + 0.05)
                                                         - 0.03), n) * 0.6)
    return out


def piano_black(n, rng):
    x, y = _xy(n)
    out = _base(n, "piano_black", rng, 1.0)
    return mix(out, rgb((120, 120, 130)), np.clip(0.05 - np.abs(x + y * 0.3 - 0.45), 0, 0.05) / 0.05 * 0.35)


def drum_head(n, rng):
    x, y = _xy(n)
    out = shade(_base(n, "drum_head", rng, 3.0), 0.95 + 0.06 * fbm(n, rng, 10, 3))
    return shade(out, 1.0 - 0.06 * np.clip(0.12 - np.hypot(x - 0.5, y - 0.5), 0, 0.12) / 0.12)


def drum_shell(n, rng):
    flakes = rng.random((n, n)) ** 12
    out = shade(_base(n, "drum_shell", rng, 4.0), 0.85 + 0.2 * fbm(n, rng, 3, 3))
    return mix(out, rgb((255, 220, 220)), np.clip(flakes * 1.5, 0, 0.8))


def cymbal(n, rng):
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    rings = 0.5 + 0.5 * np.sin(r * 180 + fbm(n, rng, 4, 2) * 2)
    out = shade(_base(n, "cymbal", rng, 2.0), 0.85 + 0.2 * rings)
    return mix(out, rgb((150, 110, 50)), np.clip(0.06 - r, 0, 0.06) / 0.06 * 0.5)


def speaker_cloth(n, rng):
    x, y = _xy(n)
    weave = (np.sin(x * n * np.pi) * np.sin(y * n * np.pi)) * 0.5 + 0.5
    return shade(_base(n, "speaker_cloth", rng, 4.0), 0.85 + 0.25 * weave)


def bellows_pleat(n, rng):
    """Accordion bellows: eight folds across u, each lit on one face and shaded on the other, metal corners."""
    x, y = _xy(n)
    f = (x * 8) % 1
    out = shade(_base(n, "bellows_pleat", rng, 3.0), np.where(f < 0.5, 1.12 - 0.2 * f, 0.62 + 0.3 * (f - 0.5)))
    edge = np.minimum(y, 1 - y)
    return _paint(out, (200, 200, 206), _cov(np.maximum(edge - 0.07, np.abs(f - 0.5) - 0.45), n))


PAINTERS.update({
    "spruce_top": spruce_top, "rosewood": rosewood, "sunburst": sunburst, "piano_keys": piano_keys,
    "piano_black": piano_black, "drum_head": drum_head, "drum_shell": drum_shell, "cymbal": cymbal,
    "nickel": _metal("nickel"), "speaker_cloth": speaker_cloth, "bellows_pleat": bellows_pleat,
})
