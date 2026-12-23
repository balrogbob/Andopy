"""Atlas tiles of hospitals, fire, ambulance and police stations and their
vehicles (the "emergency" layout; livery and lamp_blue are in the urban
layout too): speckled hospital vinyl, a privacy curtain, an X-ray light box,
a patient monitor's screen, hospital and station name boards (four each,
one per band: see HOSPITAL_BANDS and STATION_BANDS), four invented service
emblems (one per quarter: see EMBLEM_QUADS), turnout gear on hooks, a
flaked fire hose, a sealed apparatus-bay floor, a sectional bay door, cell
bars (cut-out), a line-up height chart, bed linen, a pharmacy's shelves, a
helipad's marking, a dispatch map, vehicle livery (six bands: see
LIVERY_BANDS) and a blue lamp. Needs numpy.

The emblems are made up (a heart and a pulse line, a flame on a shield, a
star on a shield, a double chevron in a ring): no red cross, red crescent,
Star of Life or any real service's badge. Names are invented.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down), or n x n x 4 for cut-outs.
"""

import numpy as np

from . import atlas
from .lettering import made_up_name
from .malltex import _rgba
from .noise import fbm, rgb, shade, speckle
from .urbantex import _fill, _text, _xy

E = atlas.EMERGENCY_COLOURS
HOSPITAL_BANDS = [(0.0, i / 4, 1.0, (i + 1) / 4) for i in range(4)]
STATION_BANDS = HOSPITAL_BANDS
EMBLEM_QUADS = [(0.0, 0.0, 0.5, 0.5), (0.5, 0.0, 1.0, 0.5), (0.0, 0.5, 0.5, 1.0), (0.5, 0.5, 1.0, 1.0)]
LIVERY_BANDS = [(0.0, i / 6, 1.0, (i + 1) / 6) for i in range(6)]
HOSPITAL_WORDS = ["CLINIC", "HOSPITAL", "INFIRMARY", "EMERGENCY"]
STATION_WORDS = ["FIRE STATION", "AMBULANCE", "POLICE", "FIREHOUSE"]
# medical, fire, police, rescue: (ground, mark)
SERVICE_COLOURS = [((30, 130, 90), (250, 250, 250)), ((170, 26, 30), (250, 200, 50)), ((24, 50, 120), (240, 200, 80)),
                   ((230, 120, 20), (250, 250, 250))]


def _base(n, name):
    return _fill(n, E[name])


def _rect(x, y, x0, y0, x1, y1):
    return (x >= x0) & (x < x1) & (y >= y0) & (y < y1)


def place_name(rng):
    """An invented place name of two syllables (for the signs)."""
    return made_up_name(rng, 2, 7)


def _mark(x, y, kind, cx, cy, r):
    """The mark of service `kind` (0 medical, 1 fire, 2 police, 3 rescue)
    centred at (cx, cy), radius r: a boolean mask."""
    lx, ly = (x - cx) / r, (y - cy) / r
    if kind == 0:     # a heart, a pulse line through it
        heart = (np.hypot(lx + 0.32, ly + 0.2) < 0.38) | (np.hypot(lx - 0.32, ly + 0.2) < 0.38) | \
            ((ly > -0.2) & (np.abs(lx) < 0.7 * (0.85 - ly)))
        pulse = np.abs(ly - np.where(np.abs(lx + 0.05) < 0.12, -0.5 + 4 * np.abs(lx + 0.05), 0.0)) < 0.07
        return heart & ~(pulse & (np.abs(lx) < 0.75)) | (pulse & (np.abs(lx) < 0.95) & ~heart)
    if kind == 1:     # a flame: a pointed tip, a round foot, a hollow in the foot
        t = np.clip((ly + 0.95) / 1.75, 0, 1)
        sway = 0.12 * np.sin(t * np.pi * 1.6)
        top = 0.62 * (t / 0.62) ** 0.9
        foot = 0.62 * np.sqrt(np.clip(1 - ((t - 0.62) / 0.38) ** 2, 0, 1))
        w = np.where(t < 0.62, top, foot)
        body = (np.abs(lx - sway * (1 - t)) < w) & (ly > -0.95) & (ly < 0.8)
        hollow = (np.abs(lx + 0.05) < 0.26 * np.sqrt(np.clip((t - 0.55) / 0.2, 0, 1)) *
                  np.sqrt(np.clip(1 - ((t - 0.75) / 0.17) ** 2, 0, 1))) & (t > 0.55)
        return body & ~hollow
    if kind == 2:     # a seven-pointed star
        ang = np.arctan2(ly, lx)
        return np.hypot(lx, ly) < 0.75 * (0.62 + 0.38 * np.cos(ang * 7 + np.pi / 2))
    # a double chevron
    a = np.abs(ly + 0.25 - np.abs(lx) * 0.7) < 0.14
    b = np.abs(ly - 0.25 - np.abs(lx) * 0.7) < 0.14
    return (a | b) & (np.abs(lx) < 0.75)


def _ground(lx, ly, kind, k=1.0):
    lx, ly = lx / k, ly / k
    if kind == 0:     # a square with rounded corners
        g = np.maximum(np.abs(lx), np.abs(ly)) < 0.92
        corner = (np.abs(lx) > 0.62) & (np.abs(ly) > 0.62)
        return g & ~(corner & (np.hypot(np.abs(lx) - 0.62, np.abs(ly) - 0.62) > 0.3))
    if kind in (1, 2):     # a shield
        return (np.abs(lx) < 0.85 * np.clip((1.0 - ly) / 0.9, 0, 1) ** 0.5) & (ly > -0.9) & (ly < 1.0)
    return np.hypot(lx, ly) < 0.95     # a ring


def _badge(out, x, y, kind, cx, cy, r):
    """The service's badge: its ground (a round-cornered square, a shield or a
    ring) with a rim and its mark."""
    bg, fg = SERVICE_COLOURS[kind]
    lx, ly = (x - cx) / r, (y - cy) / r
    outer, inner = _ground(lx, ly, kind), _ground(lx, ly, kind, 0.86)
    out[outer] = fg
    out[inner] = bg
    out[_mark(x, y, kind, cx, cy, r * 0.62) & inner] = fg
    return out


def hospital_floor(n, rng):
    """Sheet vinyl: pale, flecked with grey and blue chips, faint welds."""
    x, y = _xy(n)
    out = shade(_base(n, "hospital_floor"), 0.95 + 0.06 * fbm(n, rng, 4, 3))
    chips = rng.random((n, n))
    out[chips > 0.97] = (130, 140, 150)
    out[chips < 0.02] = (120, 160, 190)
    out[(x < 0.006) | (x > 0.994)] *= 0.9
    return np.clip(out + speckle(n, rng, 3)[:, :, None], 0, 255)


def privacy_curtain(n, rng):
    """A cubicle curtain: pleated pale fabric with a pattern of small
    squares, a mesh band along the top."""
    x, y = _xy(n)
    pleat = 0.85 + 0.2 * np.abs(np.sin(x * np.pi * 10))
    out = shade(_base(n, "privacy_curtain"), pleat)
    pat = (((x * 8) % 1 < 0.3) & ((y * 8) % 1 < 0.3)) & (y > 0.18)
    out = np.where(pat[..., None], shade(rgb((100, 160, 170)), pleat[..., None]), out)
    band = y < 0.15
    out[band] = (236, 236, 236)
    out[band & (((x * 40) % 1 < 0.4) | ((y * 40) % 1 < 0.4))] = (180, 184, 186)
    return np.clip(out, 0, 255)


def lightbox(n, rng):
    """An X-ray viewer: a frame, two lit panels with films of a chest and a
    hand (lit)."""
    x, y = _xy(n)
    out = _fill(n, (190, 192, 194))
    for k, cx in enumerate((0.27, 0.73)):
        panel = _rect(x, y, cx - 0.21, 0.08, cx + 0.21, 0.92)
        out[panel] = (236, 244, 250)
        film = _rect(x, y, cx - 0.18, 0.12, cx + 0.18, 0.88)
        out[film] = (30, 34, 40)
        lx, ly = (x - cx) / 0.18, (y - 0.5) / 0.38
        if k == 0:          # ribs and a spine
            ribs = (np.abs(np.sin((ly + 0.1 * lx ** 2) * 9)) > 0.75) & (np.abs(lx) < 0.85) & (np.abs(ly) < 0.75)
            out[film & ribs] = (200, 206, 214)
            out[film & (np.abs(lx) < 0.08)] = (220, 224, 230)
        else:               # a hand's bones
            for f in range(4):
                bx = -0.45 + f * 0.3
                out[film & (np.abs(lx - bx - ly * 0.1) < 0.06) & (ly < 0.2) & (ly > -0.8 + abs(f - 1.5) * 0.1)] = \
                    (210, 214, 222)
            out[film & (np.hypot(lx, (ly - 0.45) * 1.3) < 0.45)] = (190, 196, 204)
    return out


def vitals_screen(n, rng):
    """A patient monitor's screen: three traces (heart in green, oxygen in
    blue, breathing in yellow) and their numbers (lit)."""
    x, y = _xy(n)
    out = _fill(n, (8, 12, 14))
    out[((x * 16) % 1 < 0.03) | ((y * 16) % 1 < 0.03)] = (16, 24, 26)
    traces = [((60, 240, 110), 0.18), ((80, 200, 250), 0.45), ((250, 220, 70), 0.72)]
    for k, (col, cy) in enumerate(traces):
        t = (x * 3.0) % 1
        if k == 0:
            wave = np.where(np.abs(t - 0.5) < 0.04, -0.12 * (1 - np.abs(t - 0.5) / 0.04), 0.0) + \
                0.02 * np.sin(t * np.pi * 2)
        elif k == 1:
            wave = -0.06 * np.clip(np.sin(t * np.pi * 2), 0, 1) ** 2
        else:
            wave = 0.05 * np.sin(x * np.pi * 4)
        out[(np.abs(y - cy - wave) < 0.012) & (x < 0.68)] = col
        _text(out, str(int(rng.integers(60, 100)) if k == 0 else (int(rng.integers(94, 100)) if k == 1 else
                                                                      int(rng.integers(12, 20)))),
              col, 0.84, cy, 0.26, 0.14)
    return out


def _boards(n, rng, words, colours, marks, numbered=()):
    x, y = _xy(n)
    out = _fill(n, (24, 24, 28))
    for i, (u0, v0, u1, v1) in enumerate(HOSPITAL_BANDS):
        bg, fg = colours[i]
        region = (y >= v0) & (y < v1)
        out[region] = bg
        out[region & ((y - v0 < 0.012) | (v1 - y < 0.012))] = fg
        cy = (v0 + v1) / 2
        sub = np.zeros_like(out)
        _badge(sub, x, y, marks[i], 0.1, cy, 0.09)
        has = region & (sub.sum(-1) > 0)
        out[has] = sub[has]
        if words[i] == "EMERGENCY":
            _text(out, words[i], fg, 0.58, cy, 0.76, 0.15)
            continue
        name = place_name(rng)
        if i in numbered:
            name = f"NO {int(rng.integers(1, 40))}"
        # two lines in a 16 px band at 64 px: a pixel of clear ground above, between and below
        _text(out, name, fg, 0.58, cy - 0.047, 0.76, 0.095)
        _text(out, words[i], fg, 0.58, cy + 0.055, 0.8, 0.08)
    return out


def hospital_sign(n, rng):
    """Four hospital name boards, one per band (HOSPITAL_BANDS): an invented
    place name over CLINIC, HOSPITAL and INFIRMARY, and a red
    EMERGENCY board; the medical badge at the left."""
    colours = [((250, 250, 248), (30, 110, 80)), ((30, 110, 80), (250, 250, 250)), ((24, 60, 110), (250, 250, 250)),
               ((190, 24, 30), (255, 255, 255))]
    return _boards(n, rng, HOSPITAL_WORDS, colours, [0, 0, 0, 0])


def station_sign(n, rng):
    """Four station name boards, one per band (STATION_BANDS): a fire
    station's number over FIRE STATION, an invented place over AMBULANCE
    and POLICE, and a fire headquarters; each service's badge at the left."""
    colours = [((170, 26, 30), (250, 240, 220)), ((250, 250, 248), (30, 110, 80)), ((24, 50, 120), (250, 250, 250)),
               ((120, 20, 24), (250, 200, 50))]
    return _boards(n, rng, STATION_WORDS, colours, [1, 0, 2, 1], numbered=(0, 3))


def emblem(n, rng):
    """Four invented service badges, one per quarter (EMBLEM_QUADS): medical
    (a heart and a pulse line), fire (a flame on a shield), police (a star
    on a shield) and rescue (a double chevron in a ring)."""
    x, y = _xy(n)
    out = _fill(n, (245, 245, 242))
    for k, (u0, v0, u1, v1) in enumerate(EMBLEM_QUADS):
        _badge(out, x, y, k, (u0 + u1) / 2, (v0 + v1) / 2, 0.22)
    return out


def turnout_gear(n, rng):
    """Firefighters' gear on a rack: two coats with reflective bands, helmets
    on the shelf above, boots below."""
    x, y = _xy(n)
    out = shade(_fill(n, (70, 72, 76)), 0.9 + 0.1 * fbm(n, rng, 4, 3))
    out[_rect(x, y, 0, 0.22, 1, 0.25)] = (150, 152, 156)
    for cx in (0.25, 0.75):
        coat = (np.abs(x - cx) < 0.17 + 0.05 * (y - 0.3)) & (y > 0.3) & (y < 0.78)
        out = np.where(coat[..., None], shade(rgb((150, 128, 70)), 0.9 + 0.15 * fbm(n, rng, 6, 2)[..., None]), out)
        for b in (0.5, 0.7):
            out[coat & (np.abs(y - b) < 0.02)] = (230, 230, 120)
        out[coat & (np.abs(x - cx) < 0.01)] = (40, 40, 40)
        helmet = (np.hypot((x - cx) / 0.14, (y - 0.15) / 0.08) < 1) & (y < 0.21)
        out[helmet] = (40, 40, 44) if cx < 0.5 else (230, 230, 226)
        out[(np.abs(x - cx) < 0.17) & (np.abs(y - 0.205) < 0.01)] = (40, 40, 44) if cx < 0.5 else (230, 230, 226)
        for bx in (-0.06, 0.06):
            out[_rect(x, y, cx + bx - 0.045, 0.84, cx + bx + 0.045, 0.96)] = (30, 30, 32)
    return np.clip(out, 0, 255)


def hose(n, rng):
    """A fire hose flaked flat: woven jacket, folds across the tile."""
    x, y = _xy(n)
    weave = 0.9 + 0.12 * ((np.sin(x * np.pi * 60) > 0) ^ (np.sin(y * np.pi * 60) > 0))
    out = shade(_base(n, "hose"), weave)
    fold = (y * 4) % 1
    out = shade(out, 0.75 + 0.3 * np.sin(fold * np.pi)[..., None] ** 0.5)
    return np.clip(out + speckle(n, rng, 5)[:, :, None], 0, 255)


def apparatus_floor(n, rng):
    """A sealed concrete bay floor: red-brown epoxy, tyre marks, a strip
    drain across, oil spots."""
    x, y = _xy(n)
    out = shade(_base(n, "apparatus_floor"), 0.9 + 0.12 * fbm(n, rng, 5, 3))
    tyre = ((np.abs(x - 0.25) < 0.06) | (np.abs(x - 0.75) < 0.06)) & (fbm(n, rng, 3, 2, stretch=(1, 4)) > 0.45)
    out[tyre] *= 0.82
    out[np.abs(y - 0.5) < 0.03] = (60, 62, 64)
    out[(np.abs(y - 0.5) < 0.03) & ((x * 30) % 1 < 0.4)] = (30, 30, 32)
    for _ in range(3):
        px, py = rng.random(2)
        out[np.hypot(x - px, y - py) < rng.uniform(0.02, 0.05)] *= 0.7
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def bay_door(n, rng):
    """A sectional bay door: four panels, a row of windows in the second."""
    x, y = _xy(n)
    out = shade(_base(n, "bay_door"), 0.94 + 0.06 * fbm(n, rng, 3, 3))
    py = (y * 4) % 1
    out[(py < 0.04) | (py > 0.96)] *= 0.7
    out[(np.abs(py - 0.5) < 0.18) & (np.abs((x * 3) % 1 - 0.5) < 0.4)] *= 1.06
    win = (y > 0.3) & (y < 0.45) & (np.abs((x * 5) % 1 - 0.5) < 0.38)
    out[win] = (70, 100, 120)
    out[win & (np.abs(((x * 5) % 1) - 0.3) < 0.04)] = (170, 200, 214)
    return np.clip(out, 0, 255)


def cell_bars(n, rng):
    """A cell's bars, cut out: six round bars down, two flat ones across."""
    x, y = _xy(n)
    fx = (x * 6) % 1
    bar = np.abs(fx - 0.5) < 0.12
    flat = (np.abs(y - 0.12) < 0.04) | (np.abs(y - 0.88) < 0.04)
    out = _fill(n, E["cell_bars"])
    out = shade(out, 0.7 + 0.6 * (1 - np.abs(fx - 0.5) / 0.12).clip(0, 1)[..., None])
    out[flat] = (90, 94, 98)
    return _rgba(np.clip(out, 0, 255), bar | flat)


def height_chart(n, rng):
    """A line-up wall: pale, a line every 10 cm (short ticks at the right) with the bold ones numbered
    in a gap at their left end."""
    x, y = _xy(n)
    out = shade(_base(n, "height_chart"), 0.97 + 0.04 * fbm(n, rng, 3, 3))
    for k in range(1, 20):
        v = k / 20
        bold = k % 2 == 0
        out[(np.abs(y - v) < (0.004 if not bold else 0.007)) & ((x > 0.85) if not bold else (x > 0.3))] = (40, 40, 44)
        if bold:      # the figure sits on its line, in the gap left at the line's start
            _text(out, str(200 - k * 5), (40, 40, 44), 0.145, v, 0.24, 0.08)
    return out


def linen(n, rng):
    """A hospital bed's sheets: white with a pale blue stripe, creases."""
    x, y = _xy(n)
    out = shade(_base(n, "linen"), 0.94 + 0.07 * fbm(n, rng, 4, 4))
    out[np.abs(y - 0.12) < 0.02] = (150, 190, 220)
    return np.clip(out, 0, 255)


def med_shelf(n, rng):
    """A pharmacy's shelves: three rows of boxes and bottles in mixed pale
    colours, labels on them."""
    x, y = _xy(n)
    out = _fill(n, (230, 230, 226))
    for r in range(3):
        y0 = r / 3
        out[_rect(x, y, 0, y0 + 0.3, 1, y0 + 0.333)] = (180, 182, 184)
        at = 0.02
        while at < 0.97:
            w = rng.uniform(0.05, 0.12)
            h = rng.uniform(0.12, 0.26)
            col = tuple(int(c) for c in rng.integers(150, 250, 3))
            box_ = _rect(x, y, at, y0 + 0.3 - h, min(at + w, 0.98), y0 + 0.3)
            out[box_] = col
            out[box_ & (np.abs(y - (y0 + 0.3 - h * 0.5)) < 0.02)] = (250, 250, 250)
            at += w + 0.01
    return out


def helipad(n, rng):
    """A rooftop helipad's middle: a big white H in a circle on dark green."""
    x, y = _xy(n)
    out = shade(_base(n, "helipad"), 0.94 + 0.08 * fbm(n, rng, 4, 3))
    out[np.abs(np.hypot(x - 0.5, y - 0.5) - 0.42) < 0.035] = (240, 240, 236)
    hh = (_rect(x, y, 0.3, 0.25, 0.38, 0.75) | _rect(x, y, 0.62, 0.25, 0.7, 0.75) | _rect(x, y, 0.3, 0.46, 0.7, 0.54))
    out[hh] = (240, 240, 236)
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def dispatch_map(n, rng):
    """A dispatch screen: a street map in dark blue with the units as dots
    and a call ringed in red (lit)."""
    x, y = _xy(n)
    out = _fill(n, (14, 22, 40))
    for _ in range(10):
        if rng.random() < 0.5:
            v = rng.random()
            out[np.abs(y - v) < 0.006] = (60, 90, 130)
        else:
            u = rng.random()
            out[np.abs(x - u) < 0.006] = (60, 90, 130)
    out[np.abs(y - x * 0.6 - 0.2) < 0.01] = (90, 130, 170)
    for k in range(6):
        px, py = rng.uniform(0.08, 0.92, 2)
        out[np.hypot(x - px, y - py) < 0.02] = (80, 240, 120) if k % 2 else (250, 200, 60)
    px, py = rng.uniform(0.2, 0.8, 2)
    out[np.abs(np.hypot(x - px, y - py) - 0.06) < 0.01] = (250, 50, 40)
    return out


def livery(n, rng):
    """Vehicle livery, six bands (LIVERY_BANDS): green and yellow checks
    (ambulance), blue and white checks (police), a fire engine's white and
    gold stripes on red; then AMBULANCE, POLICE and FIRE RESCUE, each with
    the service's badge."""
    x, y = _xy(n)
    out = _fill(n, (240, 240, 240))
    checks = [((40, 150, 70), (250, 220, 30)), ((30, 60, 150), (245, 245, 245))]
    for i, (u0, v0, u1, v1) in enumerate(LIVERY_BANDS):
        region = (y >= v0) & (y < v1)
        ly = (y - v0) / (v1 - v0)
        cy = (v0 + v1) / 2
        if i < 2:
            a, b = checks[i]
            sq = (((x * 8).astype(int) + (ly * 2).astype(int)) % 2) == 0
            out[region] = b
            out[region & sq] = a
        elif i == 2:
            out[region] = (176, 28, 30)
            out[region & (np.abs(ly - 0.5) < 0.16)] = (250, 250, 250)
            out[region & (np.abs(ly - 0.25) < 0.04)] = (230, 190, 60)
        else:
            k = i - 3
            bg, fg = [((250, 250, 248), (30, 120, 60)), ((30, 60, 150), (250, 250, 250)),
                      ((176, 28, 30), (250, 220, 120))][k]
            out[region] = bg
            sub = np.zeros_like(out)
            _badge(sub, x, y, [0, 2, 1][k], 0.09, cy, 0.075)
            has = region & (sub.sum(-1) > 0)
            out[has] = sub[has]
            _text(out, ["AMBULANCE", "POLICE", "FIRE RESCUE"][k], fg, 0.57, cy, 0.76, 0.1)
    return out


def lamp_blue(n, rng):
    """A blue lens, brightest in the middle (lit)."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    out = _fill(n, E["lamp_blue"])
    return np.clip(shade(out, 1.25 - 0.6 * r[..., None]) + 30 * (r < 0.2)[..., None], 0, 255)


PAINTERS = {f.__name__: f for f in (
    hospital_floor, privacy_curtain, lightbox, vitals_screen, hospital_sign, station_sign, emblem, turnout_gear,
    hose, apparatus_floor, bay_door, cell_bars, height_chart, linen, med_shelf, helipad, dispatch_map, livery,
    lamp_blue)}
