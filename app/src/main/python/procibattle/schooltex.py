"""Atlas tiles of schools (the "school" layout) that no other layout has:
a chalkboard, a bank of lockers, a sprung maple gym floor, speckled vinyl
floor tiles, children's drawings, a map of an invented world, a chart of
invented elements, an alphabet frieze, the school's sign (four invented
schools, one per band: see SIGN_BANDS, an elementary, a middle, a high
school and a college), a pennant of the school's colours, a rubber play
surface, a gym scoreboard, a stage curtain, a projected slide, cubby bins
and a running track. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down). Names are made up from
syllables; no real schools, crests or logos.
"""

import numpy as np

from . import atlas
from .malltex import SYLLABLES
from .noise import fbm, mix, palette, rgb, shade, speckle
from .urbantex import _fill, _text, _xy

S = atlas.SCHOOL_COLOURS
SIGN_BANDS = [(0.0, i / 4, 1.0, (i + 1) / 4) for i in range(4)]
LEVEL_WORDS = ["ELEMENTARY", "MIDDLE SCHOOL", "HIGH SCHOOL", "COLLEGE"]
_CRAYON = [(220, 40, 40), (250, 170, 20), (250, 220, 40), (60, 170, 60), (40, 110, 220), (140, 70, 180),
           (240, 120, 160), (120, 80, 40)]


def _base(n, name):
    return _fill(n, S[name])


def _rect(x, y, x0, y0, x1, y1):
    return (x >= x0) & (x < x1) & (y >= y0) & (y < y1)


def school_name(rng):
    """An invented place name of two syllables (the school is named for it)."""
    return "".join(SYLLABLES[int(rng.integers(len(SYLLABLES)))] for _ in range(2))[:6]


def chalkboard(n, rng):
    """A green board in a wooden frame, smeared with old chalk, a few lines
    of chalk writing and a sum, a ledge of chalk along the bottom."""
    x, y = _xy(n)
    out = shade(_base(n, "chalkboard"), 0.9 + 0.12 * fbm(n, rng, 3, 4))
    smear = fbm(n, rng, 2, 4, stretch=(1, 3))
    out = mix(out, rgb((150, 170, 160))[0, 0], np.clip((smear - 0.55) * 0.8, 0, 0.25)[..., None])
    for k, line in enumerate(("ABC DEF", "12+7=19", "X Y Z")):
        _text(out, line, (236, 238, 230), 0.4 + 0.1 * (k == 1), 0.2 + 0.18 * k, 0.6, 0.1)
    out[np.abs(y - 0.78) < 0.004] = (220, 222, 214)
    frame = (x < 0.03) | (x > 0.97) | (y < 0.04) | (y > 0.93)
    out[frame] = (150, 110, 70)
    out[y > 0.96] = (120, 86, 52)
    out[_rect(x, y, 0.3, 0.935, 0.36, 0.955) | _rect(x, y, 0.62, 0.935, 0.66, 0.955)] = (240, 240, 236)
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def lockers(n, rng):
    """Four tall locker doors side by side: vents at the top and bottom, a
    handle and a number plate, painted steel with scuffs."""
    x, y = _xy(n)
    out = shade(_base(n, "lockers"), 0.92 + 0.1 * fbm(n, rng, 8, 3, stretch=(4, 1)))
    k = 4
    fx = (x * k) % 1
    out[(fx < 0.03) | (fx > 0.97)] = (40, 44, 50)
    for v0 in (0.06, 0.82):
        slots = (((y - v0) * 60) % 1 < 0.45) & (y > v0) & (y < v0 + 0.1) & (np.abs(fx - 0.5) < 0.3)
        out[slots] = (30, 32, 36)
    out[(np.abs(fx - 0.82) < 0.04) & (np.abs(y - 0.5) < 0.06)] = (170, 172, 176)
    out[(np.abs(fx - 0.5) < 0.12) & (np.abs(y - 0.22) < 0.02)] = (200, 190, 140)
    out[(y < 0.015) | (y > 0.985)] = (40, 44, 50)
    return np.clip(out + speckle(n, rng, 5)[:, :, None], 0, 255)


def gym_floor(n, rng):
    """Sprung maple boards, long and narrow, varnished to a shine."""
    x, y = _xy(n)
    rows = 10
    row = np.floor(y * rows)
    off = (row * 0.37) % 1
    plank = np.floor((x + off) * 2)
    tone = 0.9 + 0.12 * ((plank * 7 + row * 3) % 5) / 5
    grain = fbm(n, rng, 2, 4, stretch=(1, 10))
    out = shade(_base(n, "gym_floor"), tone * (0.92 + 0.12 * grain))
    out[(y * rows) % 1 < 0.04] *= 0.86
    out[((x + off) * 2) % 1 < 0.008] *= 0.86
    sheen = np.exp(-((x - 0.6) ** 2 + (y - 0.4) ** 2) * 5)
    return np.clip(out + 26 * sheen[..., None] + speckle(n, rng, 3)[:, :, None], 0, 255)


def school_tile(n, rng):
    """Vinyl floor tiles, four by four, speckled cream with a darker tile in
    a pattern, polished."""
    x, y = _xy(n)
    k = 4
    i, j = np.floor(x * k), np.floor(y * k)
    out = _base(n, "school_tile")
    accent = ((i + 2 * j) % 5 == 0)
    out[accent] = (150, 168, 176)
    flecks = rng.random((n, n))
    out = np.where((flecks > 0.93)[..., None], out * 0.8, out)
    out = np.where((flecks < 0.05)[..., None], out * 1.08, out)
    out = shade(out, 0.94 + 0.08 * fbm(n, rng, 4, 3))
    out[((x * k) % 1 < 0.015) | ((y * k) % 1 < 0.015)] *= 0.85
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def kid_art(n, rng):
    """Four children's drawings pinned up: a house under a sun, a stick
    family, a tree, a rainbow; crayon on white paper."""
    x, y = _xy(n)
    out = _fill(n, (200, 170, 120))
    for q in range(4):
        u0, v0 = 0.04 + 0.5 * (q % 2), 0.04 + 0.5 * (q // 2)
        sheet = _rect(x, y, u0, v0, u0 + 0.42, v0 + 0.42)
        out[sheet] = (250, 250, 246)
        lx, ly = (x - u0) / 0.42, (y - v0) / 0.42
        pick = (q + int(rng.integers(4))) % 4
        if pick == 0:     # a house and a sun
            out[sheet & _rect(lx, ly, 0.25, 0.5, 0.75, 0.9)] = _CRAYON[0]
            out[sheet & (ly > 0.2) & (ly < 0.5) & (np.abs(lx - 0.5) < (ly - 0.2) * 0.9)] = _CRAYON[7]
            out[sheet & (np.hypot(lx - 0.82, ly - 0.15) < 0.1)] = _CRAYON[2]
            out[sheet & _rect(lx, ly, 0.45, 0.7, 0.55, 0.9)] = _CRAYON[4]
        elif pick == 1:   # a stick family
            for k, cx in enumerate((0.25, 0.5, 0.72)):
                c = _CRAYON[(k * 3 + 1) % 8]
                out[sheet & (np.abs(np.hypot(lx - cx, ly - 0.3) - 0.08) < 0.02)] = c
                out[sheet & (np.abs(lx - cx) < 0.015) & (ly > 0.38) & (ly < 0.7)] = c
                out[sheet & (np.abs(np.abs(lx - cx) - (ly - 0.7)) < 0.02) & (ly > 0.7) & (ly < 0.88)] = c
                out[sheet & (np.abs(ly - 0.48) < 0.015) & (np.abs(lx - cx) < 0.1)] = c
        elif pick == 2:   # a tree
            out[sheet & _rect(lx, ly, 0.44, 0.5, 0.56, 0.9)] = _CRAYON[7]
            out[sheet & (np.hypot(lx - 0.5, ly - 0.35) < 0.25)] = _CRAYON[3]
            out[sheet & (ly > 0.88)] = _CRAYON[3]
        else:             # a rainbow
            r = np.hypot(lx - 0.5, ly - 0.85)
            for k in range(5):
                out[sheet & (np.abs(r - (0.42 - 0.06 * k)) < 0.03) & (ly < 0.85)] = _CRAYON[k]
        out[sheet & (np.hypot(lx - 0.5, ly - 0.03) < 0.025)] = (200, 40, 40)       # the pin
    scribble = rng.random((n, n)) < 0.01
    out[scribble] *= 0.9
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def school_map(n, rng):
    """A map of an invented world: blobs of land in greens and tans on a
    blue sea, a grid of lines over it, a wooden roller top and bottom."""
    x, y = _xy(n)
    land = fbm(n, rng, 3, 5)
    sea = palette(land, [(0.0, (40, 90, 160)), (0.5, (90, 150, 210)), (1.0, (120, 180, 230))])
    ground = palette(np.clip((land - 0.55) * 3, 0, 1), [(0.0, (120, 180, 90)), (0.5, (200, 190, 120)),
                                                         (1.0, (150, 110, 80))])
    out = np.where((land > 0.55)[..., None], ground, sea)
    coast = np.abs(land - 0.55) < 0.008
    out[coast] = (40, 40, 40)
    out[((x * 8) % 1 < 0.006) | ((y * 6) % 1 < 0.006)] = mix(out[((x * 8) % 1 < 0.006) | ((y * 6) % 1 < 0.006)],
                                                              rgb((240, 240, 240))[0, 0], 0.5)
    out[(y < 0.04) | (y > 0.96)] = (130, 90, 50)
    return out


def periodic_chart(n, rng):
    """A wall chart of invented elements: rows of coloured boxes, each with
    a letter or two, a title bar."""
    x, y = _xy(n)
    out = _fill(n, (244, 242, 236))
    out[y < 0.1] = (40, 60, 110)
    _text(out, "ELEMENTS", (250, 250, 250), 0.5, 0.05, 0.6, 0.06)
    cols, rows = 9, 6
    groups = [(240, 160, 160), (240, 210, 140), (180, 220, 160), (160, 200, 240), (210, 180, 240), (230, 230, 230)]
    letters = "ABCDEFGHIKLMNOPRSTUVXZ"
    for r in range(rows):
        for c in range(cols):
            if r == 0 and 0 < c < cols - 1 or r in (1, 2) and 1 < c < cols - 2:
                continue
            u0, v0 = 0.04 + c * 0.102, 0.14 + r * 0.14
            cell = _rect(x, y, u0, v0, u0 + 0.095, v0 + 0.13)
            out[cell] = groups[(c + r * 2) % len(groups)]
            out[cell & (((x - u0) < 0.004) | ((y - v0) < 0.004))] = (90, 90, 96)
            sym = letters[int(rng.integers(len(letters)))] + ("" if rng.random() < 0.5 else
                                                              letters[int(rng.integers(len(letters)))].lower())
            _text(out, sym.upper(), (30, 30, 36), u0 + 0.048, v0 + 0.065, 0.07, 0.06)
    return out


def alphabet_strip(n, rng):
    """A frieze of letters for an infants' room: two rows of big coloured
    letters on cards, A to Z."""
    x, y = _xy(n)
    out = _fill(n, (250, 248, 236))
    abc = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    per = 7
    for k, ch in enumerate(abc[:per * 4]):
        r, c = divmod(k, per)
        u0, v0 = 0.01 + c * (0.98 / per), 0.02 + r * 0.245
        card = _rect(x, y, u0 + 0.005, v0, u0 + 0.98 / per - 0.005, v0 + 0.225)
        out[card] = (255, 255, 255)
        out[card & ((y - v0) < 0.02)] = _CRAYON[k % 8]
        _text(out, ch, _CRAYON[(k + 3) % 8], u0 + 0.49 / per, v0 + 0.12, 0.09, 0.16)
    return out


def school_sign(n, rng):
    """Four school signs, one per band (SIGN_BANDS): an invented name over
    ELEMENTARY, MIDDLE SCHOOL, HIGH SCHOOL and COLLEGE, each in its own
    colours, with a crest (a shield and a star) at the left."""
    x, y = _xy(n)
    out = _fill(n, (30, 30, 30))
    colours = [((30, 70, 140), (250, 220, 80)), ((120, 30, 40), (250, 245, 235)), ((20, 90, 60), (250, 250, 250)),
               ((50, 40, 90), (230, 200, 120))]
    for i, (u0, v0, u1, v1) in enumerate(SIGN_BANDS):
        bg, fg = colours[i]
        region = (y >= v0) & (y < v1)
        out[region] = bg
        out[region & ((y - v0 < 0.012) | (v1 - y < 0.012))] = fg
        cy = (v0 + v1) / 2
        shield = region & (np.abs(x - 0.1) < 0.06 * np.clip((v1 - 0.02 - y) / (v1 - v0) * 1.6, 0, 1)) & \
            (y > v0 + 0.03)
        out[shield] = fg
        ang = np.arctan2(y - cy, x - 0.1)
        star = np.hypot(x - 0.1, y - cy) < 0.025 * (0.6 + 0.4 * np.cos(ang * 5))
        out[star & region] = bg
        _text(out, school_name(rng), fg, 0.58, cy - 0.045, 0.74, 0.11)
        _text(out, LEVEL_WORDS[i], fg, 0.58, cy + 0.07, 0.74, 0.08)
    return out


def pennant(n, rng):
    """A school pennant: a long triangle in the school's colours with a
    star and stripes, on a white ground (u along it)."""
    x, y = _xy(n)
    out = _fill(n, (245, 244, 240))
    body = np.abs(y - 0.5) < 0.45 * (1 - x)
    out[body] = (30, 70, 140)
    out[body & (np.abs(y - 0.5) > 0.45 * (1 - x) - 0.04)] = (250, 210, 60)
    out[body & (x < 0.08)] = (250, 210, 60)
    ang = np.arctan2(y - 0.5, x - 0.3)
    star = np.hypot(x - 0.3, y - 0.5) < 0.12 * (0.55 + 0.45 * np.cos(ang * 5))
    out[star] = (250, 250, 250)
    return out


def playground_mat(n, rng):
    """Poured rubber safety surface: fine coloured crumbs in a soft red."""
    out = _base(n, "playground_mat")
    crumbs = rng.random((n, n))
    out = np.where((crumbs > 0.9)[..., None], rgb((70, 60, 60)), out)
    out = np.where((crumbs < 0.06)[..., None], rgb((60, 120, 180)), out)
    out = np.where(((crumbs > 0.5) & (crumbs < 0.53))[..., None], rgb((240, 200, 60)), out)
    return shade(out, 0.92 + 0.1 * fbm(n, rng, 6, 3))


def scoreboard(n, rng):
    """A gym scoreboard: a black face, HOME and GUEST over red digits, a
    clock in amber between, a period light."""
    x, y = _xy(n)
    out = _fill(n, (18, 18, 20))
    out[(x < 0.02) | (x > 0.98) | (y < 0.03) | (y > 0.97)] = (180, 180, 186)
    _text(out, "HOME", (250, 250, 250), 0.2, 0.15, 0.3, 0.1)
    _text(out, "GUEST", (250, 250, 250), 0.8, 0.15, 0.3, 0.1)
    h, g = int(rng.integers(10, 80)), int(rng.integers(10, 80))
    _text(out, f"{h:02d}", (250, 50, 40), 0.2, 0.5, 0.3, 0.35)
    _text(out, f"{g:02d}", (250, 50, 40), 0.8, 0.5, 0.3, 0.35)
    _text(out, f"{int(rng.integers(1, 15)):02d}:{int(rng.integers(0, 60)):02d}", (250, 180, 40), 0.5, 0.32,
          0.3, 0.14)
    _text(out, "PERIOD", (250, 250, 250), 0.5, 0.75, 0.24, 0.06)
    out[np.hypot(x - 0.5, y - 0.86) < 0.04] = (250, 50, 40)
    return out


def stage_curtain(n, rng):
    """Heavy red velvet in deep folds, a gold fringe at the bottom."""
    x, y = _xy(n)
    folds = 0.65 + 0.35 * np.cos(x * np.pi * 2 * 6 + 0.6 * np.sin(y * 3)) ** 2
    out = shade(_base(n, "stage_curtain"), folds * (0.92 + 0.1 * fbm(n, rng, 4, 3, stretch=(6, 1))))
    out[y > 0.94] = (200, 160, 60)
    out[(y > 0.94) & ((x * 80) % 1 < 0.4)] = (160, 120, 40)
    return np.clip(out, 0, 255)


def projector_screen(n, rng):
    """A lit slide: a title bar, three lines of bullets and a bar chart."""
    x, y = _xy(n)
    out = _fill(n, (246, 246, 244))
    out[y < 0.14] = (40, 90, 160)
    for k in range(3):
        out[np.hypot(x - 0.08, y - (0.26 + 0.12 * k)) < 0.015] = (40, 90, 160)
        out[_rect(x, y, 0.12, 0.25 + 0.12 * k, 0.12 + 0.25 + 0.15 * rng.random(), 0.27 + 0.12 * k)] = (80, 80, 90)
    for k in range(5):
        h = 0.1 + 0.3 * rng.random()
        out[_rect(x, y, 0.58 + k * 0.075, 0.85 - h, 0.63 + k * 0.075, 0.85)] = _CRAYON[(k + 4) % 8]
    out[_rect(x, y, 0.56, 0.85, 0.96, 0.856)] = (60, 60, 66)
    out[(x < 0.012) | (x > 0.988) | (y < 0.012) | (y > 0.988)] = (30, 30, 34)
    return out


def cubby_bins(n, rng):
    """A cubby unit from the front: a grid of square holes, each with a
    coloured tray or a bag, a name label under each."""
    x, y = _xy(n)
    out = _fill(n, (214, 180, 130))
    k = 4
    fx, fy = (x * k) % 1, (y * k) % 1
    hole = (fx > 0.07) & (fx < 0.93) & (fy > 0.07) & (fy < 0.8)
    out[hole] = (70, 56, 40)
    cell = (np.floor(x * k) + np.floor(y * k) * k).astype(int)
    for c in range(k * k):
        colour = _CRAYON[int(rng.integers(len(_CRAYON)))]
        tray = hole & (cell == c) & (fy > 0.45)
        out[tray] = colour
        if rng.random() < 0.4:
            bag = hole & (cell == c) & (np.hypot(fx - 0.5, fy - 0.42) < 0.25)
            out[bag] = _CRAYON[int(rng.integers(len(_CRAYON)))]
    out[(fy > 0.83) & (fy < 0.9) & (fx > 0.25) & (fx < 0.75)] = (250, 250, 250)
    return out + speckle(n, rng, 4)[:, :, None]


def track_red(n, rng):
    """A running track's red rubber, fine-grained."""
    out = _base(n, "track_red")
    return shade(out, 0.9 + 0.1 * fbm(n, rng, 16, 2)) + speckle(n, rng, 10)[:, :, None]


PAINTERS = {f.__name__: f for f in (
    chalkboard, lockers, gym_floor, school_tile, kid_art, school_map, periodic_chart, alphabet_strip, school_sign,
    pennant, playground_mat, scoreboard, stage_curtain, projector_screen, cubby_bins, track_red)}
