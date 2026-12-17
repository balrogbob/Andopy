"""HUD extras: the pieces of a heads-up display beyond panels and bars (those are in ui).

Pictures (RGBA uint8 arrays, drawn with signed distances, so they stay clean at any size):

- crosshair(style): dot, cross, cross_dot, circle, chevron, brackets, diamond, scope; hit_marker().
- compass_tape(): a 360-degree heading strip that tiles sideways, with its pixels per degree.
- radar(): a round scope with rings and cross hairs; radar_sweep() the fading wedge to turn over it.
- gauge(lo, hi): a dial face with ticks, numbers and a red line; needle() to turn over it.
- damage_arc(): the red arc that shows where a hit came from (turn it to face the attacker).
- waypoint(kind): diamond, pin, flag, skull, star, quest ("!") and turn_in ("?"); edge_arrow() for
  something off screen.
- status_icon(kind): poison, burn, freeze, shield, haste, slow, regen, stun, bleed, strength, weak, hidden.
- keycap(label) and touch_glyph(kind): prompts for keys (E, SPACE, SHIFT...) and touches (tap, hold,
  swipe, drag, pinch).
- cooldown_mask(fraction): the dark clock-wipe over an ability icon.

Logic for any engine (plain numbers in, plain numbers out):

- compass_marks(yaw, things) and heading_name(yaw): what to put where on a compass strip.
- radar_blips(centre, yaw, things, reach): things as points on a radar, turned so ahead is up.
- edge_marker(xy, behind, w, h): a screen point kept inside the screen edge, with the angle to point.
- DamageNumbers: numbers that pop up, rise, fade and merge quick hits on the same target.
- GhostBar: a bar's trailing "damage taken" part that waits, then drains.
- DamageArcs: which way recent hits came from, fading.
- Spread: a crosshair that opens when firing and moving and closes again.
- Feed: a few lines of news (kills, pickups, toasts) that fade in turn.
- Cooldown: an ability's timer and its fraction for cooldown_mask.

Yaw is in degrees, 0 looking along +z and 90 along +x (a compass bearing); positions are (x, z) on the
ground or (x, y, z).
"""

import math

import numpy as np

from . import ui
from .ui import _cov, _done, _grid, _new, _over, _star, sd_box, sd_circle, sd_polygon, sd_segment

WHITE = (240, 240, 235)
SHADOW = (12, 14, 18)

# --------------------------------------------------------------------------- crosshairs

CROSSHAIRS = ("dot", "cross", "cross_dot", "circle", "chevron", "brackets", "diamond", "scope")


def _stroke(img, d, colour, width, outline=True):
    if outline:
        _over(img, SHADOW + (200,), _cov(d - width / 2 - 1.0))
    _over(img, colour, _cov(d - width / 2))
    return img


def crosshair(style="cross", size=48, colour=WHITE, gap=None, width=None):
    """A crosshair, centred, with a dark outline so it shows on light and dark ground. gap: the open
    centre of a cross, in pixels."""
    if style not in CROSSHAIRS:
        raise ValueError(f"unknown crosshair {style!r}: use one of {CROSSHAIRS}")
    img = _new(size, size)
    x, y = _grid(size, size)
    c = size / 2
    w = width or max(1.5, size / 22)
    g = size * 0.12 if gap is None else gap
    arm = size * 0.42
    lines = []
    if style in ("cross", "cross_dot", "scope"):
        lines = [(c, c - g, c, c - arm), (c, c + g, c, c + arm), (c - g, c, c - arm, c), (c + g, c, c + arm, c)]
    if style == "chevron":
        lines = [(c - size * 0.2, c + size * 0.12, c, c - size * 0.04), (c, c - size * 0.04, c + size * 0.2,
                                                                         c + size * 0.12)]
    if style == "brackets":
        k, m = size * 0.3, size * 0.12
        for sx in (-1, 1):
            for sy in (-1, 1):
                lines += [(c + sx * k, c + sy * k, c + sx * (k - m), c + sy * k),
                          (c + sx * k, c + sy * k, c + sx * k, c + sy * (k - m))]
    d = np.full(x.shape, np.inf)
    for ax, ay, bx, by in lines:
        d = np.minimum(d, sd_segment(x, y, ax, ay, bx, by))
    if style in ("circle", "scope"):
        d = np.minimum(d, np.abs(sd_circle(x, y, c, c, size * (0.3 if style == "circle" else 0.44))))
    if style == "diamond":
        r = size * 0.22
        d = np.minimum(d, np.abs(sd_polygon(x, y, [(c, c - r), (c + r, c), (c, c + r), (c - r, c)])))
    if style == "scope":                                    # mil dots along the arms
        for k in (-3, -2, -1, 1, 2, 3):
            for px, py in ((c + k * size * 0.1, c), (c, c + k * size * 0.1)):
                d = np.minimum(d, sd_circle(x, y, px, py, w * 0.9) + w / 2)
    _stroke(img, d, colour, w)
    if style in ("dot", "cross_dot", "circle", "chevron", "diamond"):
        dot = sd_circle(x, y, c, c, max(1.5, w * (1.4 if style == "dot" else 0.9)))
        _over(img, SHADOW + (200,), _cov(dot - 1.0))
        _over(img, colour, _cov(dot))
    return _done(img)


def hit_marker(size=40, colour=WHITE, kill=False):
    """Four short diagonal ticks round the centre (red with kill=True)."""
    img = _new(size, size)
    x, y = _grid(size, size)
    c = size / 2
    d = np.full(x.shape, np.inf)
    for sx in (-1, 1):
        for sy in (-1, 1):
            d = np.minimum(d, sd_segment(x, y, c + sx * size * 0.16, c + sy * size * 0.16,
                                         c + sx * size * 0.4, c + sy * size * 0.4))
    _stroke(img, d, (235, 60, 50) if kill else colour, max(2.0, size / 14))
    return _done(img)


# --------------------------------------------------------------------------- compass and radar

POINTS = {0: "N", 45: "NE", 90: "E", 135: "SE", 180: "S", 225: "SW", 270: "W", 315: "NW"}


def heading_name(yaw):
    """The nearest of the eight compass points for a yaw (bearing) in degrees."""
    return POINTS[int(round((yaw % 360) / 45.0)) % 8 * 45]


def compass_tape(px_per_degree=4, height=28, colour=WHITE, north=(235, 90, 70)):
    """A 360-degree heading strip (width 360 * px_per_degree) that tiles sideways: ticks every 5 degrees,
    longer every 15, the eight points lettered. Returns (image, px_per_degree); degree d sits at
    x = d * px_per_degree."""
    w = int(360 * px_per_degree)
    img = _new(w, height)
    x, y = _grid(w, height)
    d = np.full(x.shape, np.inf)
    for deg in range(0, 360, 5):
        if deg in POINTS:
            continue
        tall = height * (0.32 if deg % 15 == 0 else 0.18)
        px = deg * px_per_degree
        for off in (0, w):                                 # the wrap, so tick 0 shows at both ends
            d = np.minimum(d, sd_segment(x, y, px + off, height - 2, px + off, height - 2 - tall))
    _stroke(img, d, colour, max(1.2, px_per_degree * 0.3))
    scale = max(1, int(height / 14))
    for deg, name in POINTS.items():
        g = ui.text(name, scale, north if deg == 0 else colour, SHADOW)
        gh, gw = g.shape[:2]
        x0 = int(deg * px_per_degree - gw / 2)
        y0 = max(0, int(height - 2 - gh - height * 0.08))
        for off in (0, w, -w):
            xa, xb = max(0, x0 + off), min(w, x0 + off + gw)
            if xa < xb:
                a = g[:, xa - x0 - off:xb - x0 - off, 3:4] / 255.0
                img[y0:y0 + gh, xa:xb, :3] = img[y0:y0 + gh, xa:xb, :3] * (1 - a) + g[:, xa - x0 - off:xb - x0 - off,
                                                                                          :3] * a
                img[y0:y0 + gh, xa:xb, 3] = np.maximum(img[y0:y0 + gh, xa:xb, 3], a[..., 0])
    return _done(img), px_per_degree


def _bearing(dx, dz):
    return math.degrees(math.atan2(dx, dz)) % 360


def compass_marks(yaw, things, span=120.0, origin=(0.0, 0.0)):
    """Where things go on a compass strip showing span degrees round yaw: things are dicts with "pos"
    ((x, z) or (x, y, z)) and anything else (passed through). Returns [(fraction across 0..1, distance,
    thing)] for the ones in view."""
    out = []
    ox, oz = origin
    for t in things:
        p = t["pos"]
        px, pz = (p[0], p[2]) if len(p) == 3 else (p[0], p[1])
        dx, dz = px - ox, pz - oz
        rel = (_bearing(dx, dz) - yaw + 180) % 360 - 180
        if abs(rel) <= span / 2:
            out.append((0.5 + rel / span, math.hypot(dx, dz), t))
    return out


def radar_blips(centre, yaw, things, reach=50.0, clamp=True):
    """Things (dicts with "pos") as points on a radar of radius 1, turned so the way you face is up:
    [(u, v, distance, thing)], u right, v up. Beyond reach they are dropped (or with clamp, pinned to the
    rim, distance kept, so a game can draw them hollow)."""
    out = []
    cx, cz = (centre[0], centre[2]) if len(centre) == 3 else centre
    a = math.radians(yaw)
    ca, sa = math.cos(a), math.sin(a)
    for t in things:
        p = t["pos"]
        px, pz = (p[0], p[2]) if len(p) == 3 else (p[0], p[1])
        dx, dz = px - cx, pz - cz
        dist = math.hypot(dx, dz)
        right = dx * ca - dz * sa                        # the facing direction is (sin a, cos a)
        ahead = dx * sa + dz * ca
        u, v = right / reach, ahead / reach
        r = math.hypot(u, v)
        if r > 1:
            if not clamp:
                continue
            u, v = u / r, v / r
        out.append((u, v, dist, t))
    return out


def radar(size=160, colour=(90, 230, 140), rings=3, back=(10, 24, 16, 190)):
    """A round radar face: a dark disc, rings, cross hairs and a rim."""
    img = _new(size, size)
    x, y = _grid(size, size)
    c, r = size / 2, size / 2 - 2
    disc = sd_circle(x, y, c, c, r)
    _over(img, back, _cov(disc))
    lines = np.full(x.shape, np.inf)
    for k in range(1, rings + 1):
        lines = np.minimum(lines, np.abs(sd_circle(x, y, c, c, r * k / rings)))
    lines = np.minimum(lines, np.minimum(sd_segment(x, y, c, c - r, c, c + r), sd_segment(x, y, c - r, c, c + r, c)))
    _over(img, colour + (110,), _cov(lines - 0.5) * (disc < 0))
    _over(img, colour + (230,), _cov(np.abs(disc) - 1.2))
    me = sd_polygon(x, y, [(c, c - size * 0.05), (c + size * 0.035, c + size * 0.035), (c - size * 0.035,
                                                                                         c + size * 0.035)])
    _over(img, colour + (255,), _cov(me))
    return _done(img)


def radar_sweep(size=160, colour=(90, 230, 140), width=60.0):
    """The sweep: a wedge pointing up that fades out over width degrees behind its leading edge."""
    img = _new(size, size)
    x, y = _grid(size, size)
    c, r = size / 2, size / 2 - 2
    ang = (np.degrees(np.arctan2(x - c, c - y))) % 360          # 0 up, clockwise
    behind = (360 - ang) % 360                                  # degrees behind the leading edge at 0
    fade = np.clip(1 - behind / width, 0, 1) ** 1.6
    inside = _cov(sd_circle(x, y, c, c, r))
    _over(img, colour + (150,), fade * inside)
    return _done(img)


# --------------------------------------------------------------------------- gauges

def gauge(lo=0, hi=240, size=180, step=None, red=None, label="", colour=WHITE, sweep=270.0):
    """A dial face: ticks from lo to hi over sweep degrees (clockwise, symmetric about the bottom),
    numbered every step, red past red. needle_angle() gives the angle for a value."""
    img = _new(size, size)
    x, y = _grid(size, size)
    c, r = size / 2, size / 2 - 3
    _over(img, (14, 16, 20, 215), _cov(sd_circle(x, y, c, c, r)))
    _over(img, (90, 96, 108, 255), _cov(np.abs(sd_circle(x, y, c, c, r)) - 1.5))
    span = hi - lo
    step = step or _nice_step(span)
    minor = step / 5
    n = int(round(span / minor))
    d_major, d_minor, d_red = (np.full(x.shape, np.inf) for _ in range(3))
    for k in range(n + 1):
        v = lo + k * minor
        a = math.radians(needle_angle(v, lo, hi, sweep))
        major = k % 5 == 0
        r0 = r * (0.78 if major else 0.86)
        seg = sd_segment(x, y, c + math.sin(a) * r0, c - math.cos(a) * r0,
                         c + math.sin(a) * r * 0.94, c - math.cos(a) * r * 0.94)
        if red is not None and v >= red:
            d_red = np.minimum(d_red, seg)
        elif major:
            d_major = np.minimum(d_major, seg)
        else:
            d_minor = np.minimum(d_minor, seg)
    _over(img, colour, _cov(d_major - max(1.2, size / 90)))
    _over(img, colour + (170,), _cov(d_minor - max(0.6, size / 220)))
    _over(img, (230, 60, 50), _cov(d_red - max(1.2, size / 90)))
    scale = max(1, size // 120)
    for k in range(0, n + 1, 5):
        v = lo + k * minor
        a = math.radians(needle_angle(v, lo, hi, sweep))
        label_v = f"{v:g}"
        g = ui.text(label_v, scale, (230, 60, 50) if red is not None and v >= red else colour, None)
        _paste(img, g, c + math.sin(a) * r * 0.62, c - math.cos(a) * r * 0.62)
    if label:
        _paste(img, ui.text(label, scale, colour, None), c, c + r * 0.45)
    _over(img, (40, 44, 52, 255), _cov(sd_circle(x, y, c, c, size * 0.06)))
    return _done(img)


def _nice_step(span):
    raw = span / 8
    mag = 10 ** math.floor(math.log10(max(raw, 1e-9)))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def _paste(img, g, cx, cy):
    gh, gw = g.shape[:2]
    x0, y0 = int(round(cx - gw / 2)), int(round(cy - gh / 2))
    h, w = img.shape[:2]
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(w, x0 + gw), min(h, y0 + gh)
    if xa >= xb or ya >= yb:
        return
    sub = g[ya - y0:yb - y0, xa - x0:xb - x0].astype(float)
    a = sub[..., 3] / 255.0
    region = img[ya:yb, xa:xb]
    out_a = a + region[..., 3] * (1 - a)
    wn = a / np.maximum(out_a, 1e-6)
    region[..., :3] = region[..., :3] * (1 - wn[..., None]) + sub[..., :3] * wn[..., None]
    region[..., 3] = out_a


def needle_angle(value, lo=0, hi=240, sweep=270.0):
    """The angle (degrees clockwise from straight up) of a gauge's needle at value."""
    f = min(1.0, max(0.0, (value - lo) / max(1e-9, hi - lo)))
    return -sweep / 2 + f * sweep


def needle(size=180, colour=(240, 80, 50)):
    """A needle pointing straight up from the centre of a size-pixel square (turn it by needle_angle)."""
    img = _new(size, size)
    x, y = _grid(size, size)
    c = size / 2
    body = sd_polygon(x, y, [(c - size * 0.018, c + size * 0.08), (c, c - size * 0.42),
                             (c + size * 0.018, c + size * 0.08)])
    _over(img, SHADOW + (150,), _cov(body - 1.2))
    _over(img, colour, _cov(body))
    _over(img, (200, 204, 212), _cov(sd_circle(x, y, c, c, size * 0.04)))
    return _done(img)


# --------------------------------------------------------------------------- markers

WAYPOINTS = ("diamond", "pin", "flag", "skull", "star", "quest", "turn_in")


def damage_arc(size=256, spread=50.0, colour=(225, 40, 35), thickness=None):
    """A red arc at the top of a ring (spread degrees wide), thickest in its middle: turn it so it faces
    where a hit came from."""
    img = _new(size, size)
    x, y = _grid(size, size)
    c = size / 2
    r = size * 0.42
    t = thickness or size * 0.05
    ang = np.degrees(np.arctan2(x - c, c - y))
    along = np.clip(1 - np.abs(ang) / (spread / 2), 0, 1)
    ring = np.abs(sd_circle(x, y, c, c, r)) - t * (0.3 + 0.7 * along) / 2
    _over(img, colour, _cov(ring) * np.clip(along * 2.5, 0, 1))
    return _done(img)


def waypoint(kind="diamond", size=40, colour=(250, 205, 60)):
    """An objective marker: diamond, pin, flag, skull, star, quest ("!") or turn_in ("?")."""
    if kind not in WAYPOINTS:
        raise ValueError(f"unknown waypoint {kind!r}: use one of {WAYPOINTS}")
    img = _new(size, size)
    x, y = _grid(size, size)
    c, s = size / 2, size
    if kind == "diamond":
        d = sd_polygon(x, y, [(c, s * 0.08), (s * 0.82, c), (c, s * 0.92), (s * 0.18, c)])
    elif kind == "pin":
        d = np.minimum(sd_circle(x, y, c, s * 0.38, s * 0.28),
                       sd_polygon(x, y, [(c - s * 0.2, s * 0.5), (c + s * 0.2, s * 0.5), (c, s * 0.95)]))
    elif kind == "flag":
        d = np.minimum(sd_box(x, y, s * 0.26, c, s * 0.04, s * 0.42),
                       sd_polygon(x, y, [(s * 0.3, s * 0.1), (s * 0.88, s * 0.24), (s * 0.3, s * 0.48)]))
    elif kind == "skull":
        d = np.minimum(sd_circle(x, y, c, s * 0.42, s * 0.32), sd_box(x, y, c, s * 0.75, s * 0.17, s * 0.13, 2))
    elif kind == "star":
        d = sd_polygon(x, y, _star(c, c + s * 0.03, s * 0.46, s * 0.2))
    else:
        d = sd_circle(x, y, c, c, s * 0.44)
    _over(img, SHADOW + (210,), _cov(d - 1.5))
    _over(img, colour, _cov(d))
    ink = (25, 25, 30)
    if kind == "pin":
        _over(img, ink, _cov(sd_circle(x, y, c, s * 0.38, s * 0.1)))
    elif kind == "skull":
        for ex in (-1, 1):
            _over(img, ink, _cov(sd_circle(x, y, c + ex * s * 0.12, s * 0.44, s * 0.08)))
        for k in (-1, 0, 1):
            _over(img, ink, _cov(sd_box(x, y, c + k * s * 0.08, s * 0.79, s * 0.012, s * 0.06)))
    elif kind in ("quest", "turn_in"):
        g = ui.text("!" if kind == "quest" else "?", max(1, int(size / 11)), ink, None)
        _paste(img, g, c, c)
    return _done(img)


def edge_arrow(size=32, colour=(250, 205, 60)):
    """A plain arrow pointing up, for something off screen (turn it by edge_marker's angle)."""
    img = _new(size, size)
    x, y = _grid(size, size)
    c, s = size / 2, size
    d = sd_polygon(x, y, [(c, s * 0.1), (s * 0.86, s * 0.78), (c, s * 0.6), (s * 0.14, s * 0.78)])
    _over(img, SHADOW + (210,), _cov(d - 1.5))
    _over(img, colour, _cov(d))
    return _done(img)


def edge_marker(xy, behind, width, height, margin=40.0):
    """Keeps a marker on screen: xy the projected pixel (None or behind=True when it's behind the camera).
    Returns (x, y, onscreen, angle): angle is degrees clockwise from up, pointing from the screen's
    centre toward the thing (for edge_arrow)."""
    cx, cy = width / 2, height / 2
    if xy is None:
        x, y = cx, height * 2                          # straight behind: point down
    else:
        x, y = xy
        if behind:                                     # mirrored through the centre when behind
            x, y = 2 * cx - x, 2 * cy - y
            y = max(y, cy + 1)
    inside = (not behind and xy is not None and margin <= x <= width - margin and margin <= y <= height - margin)
    angle = math.degrees(math.atan2(x - cx, cy - y))
    if inside:
        return x, y, True, angle
    dx, dy = x - cx, y - cy
    hw, hh = cx - margin, cy - margin
    k = min(hw / abs(dx) if dx else math.inf, hh / abs(dy) if dy else math.inf)
    return cx + dx * k, cy + dy * k, False, angle


# --------------------------------------------------------------------------- status icons and prompts

STATUS = {"poison": (110, 200, 70), "burn": (240, 120, 40), "freeze": (120, 200, 240), "shield": (90, 140, 235),
          "haste": (240, 210, 70), "slow": (160, 120, 220), "regen": (90, 210, 120), "stun": (245, 225, 90),
          "bleed": (210, 45, 50), "strength": (235, 110, 70), "weak": (150, 150, 160), "hidden": (190, 200, 215)}


def status_icon(kind, size=32, debuff=None):
    """A buff or debuff icon on a rounded square (red-rimmed for harmful ones)."""
    if kind not in STATUS:
        raise ValueError(f"unknown status {kind!r}: use one of {sorted(STATUS)}")
    harm = kind in ("poison", "burn", "freeze", "slow", "stun", "bleed", "weak") if debuff is None else debuff
    col = STATUS[kind]
    img = _new(size, size)
    x, y = _grid(size, size)
    s, c = size, size / 2
    box = sd_box(x, y, c, c, s * 0.46, s * 0.46, s * 0.14)
    _over(img, (22, 24, 30, 235), _cov(box))
    _over(img, (200, 60, 55) if harm else (120, 130, 145), _cov(np.abs(box) - max(0.8, s / 30)))
    d = None
    if kind in ("poison", "bleed"):
        drop = np.minimum(sd_circle(x, y, c, s * 0.6, s * 0.18),
                          sd_polygon(x, y, [(c - s * 0.15, s * 0.52), (c, s * 0.2), (c + s * 0.15, s * 0.52)]))
        d = drop if kind == "bleed" else np.minimum(drop, sd_circle(x, y, s * 0.72, s * 0.3, s * 0.07))
    elif kind == "burn":
        d = np.minimum(sd_circle(x, y, c, s * 0.62, s * 0.2),
                       sd_polygon(x, y, [(c - s * 0.2, s * 0.6), (c - s * 0.05, s * 0.18), (c + s * 0.05, s * 0.36),
                                         (c + s * 0.14, s * 0.24), (c + s * 0.2, s * 0.6)]))
    elif kind == "freeze":
        d = np.full(x.shape, np.inf)
        for k in range(3):
            a = math.pi * k / 3
            d = np.minimum(d, sd_segment(x, y, c - math.sin(a) * s * 0.32, c - math.cos(a) * s * 0.32,
                                         c + math.sin(a) * s * 0.32, c + math.cos(a) * s * 0.32))
        d = d - s * 0.04
    elif kind == "shield":
        d = sd_polygon(x, y, [(s * 0.22, s * 0.22), (c, s * 0.14), (s * 0.78, s * 0.22), (s * 0.74, s * 0.55),
                              (c, s * 0.86), (s * 0.26, s * 0.55)])
    elif kind == "haste":
        d = np.full(x.shape, np.inf)
        for ox in (-0.14, 0.1):
            d = np.minimum(d, sd_polygon(x, y, [(s * (0.3 + ox), s * 0.25), (s * (0.55 + ox), c),
                                                (s * (0.3 + ox), s * 0.75), (s * (0.4 + ox), c)]))
    elif kind == "slow":
        d = sd_polygon(x, y, [(s * 0.28, s * 0.2), (s * 0.72, s * 0.2), (c + s * 0.04, c), (s * 0.72, s * 0.8),
                              (s * 0.28, s * 0.8), (c - s * 0.04, c)])
    elif kind == "regen":
        d = np.minimum(sd_box(x, y, c, c, s * 0.08, s * 0.3, 1), sd_box(x, y, c, c, s * 0.3, s * 0.08, 1))
    elif kind == "stun":
        d = np.full(x.shape, np.inf)
        for k in range(3):
            a = 2 * math.pi * k / 3 - math.pi / 2
            d = np.minimum(d, sd_polygon(x, y, _star(c + math.cos(a) * s * 0.2, c + math.sin(a) * s * 0.2,
                                                     s * 0.14, s * 0.06)))
    elif kind in ("strength", "weak"):
        up = kind == "strength"
        pts = [(c, s * 0.16), (s * 0.78, s * 0.48), (s * 0.6, s * 0.48), (s * 0.6, s * 0.84), (s * 0.4, s * 0.84),
               (s * 0.4, s * 0.48), (s * 0.22, s * 0.48)]
        d = sd_polygon(x, y, pts if up else [(px, s - py) for px, py in pts])
    elif kind == "hidden":
        eye = np.maximum(sd_circle(x, y, c, c + s * 0.32, s * 0.42), sd_circle(x, y, c, c - s * 0.32, s * 0.42))
        d = np.maximum(eye, -sd_circle(x, y, c, c, s * 0.1))
        d = np.minimum(d, sd_segment(x, y, s * 0.22, s * 0.78, s * 0.78, s * 0.22) - s * 0.035)
    _over(img, SHADOW + (200,), _cov(d - 1.0))
    _over(img, col, _cov(d))
    return _done(img)


TOUCH = ("tap", "hold", "swipe", "drag", "pinch")


def keycap(label, size=36, colour=(225, 228, 232)):
    """A keyboard key with its label (wider for longer labels: SPACE, SHIFT...)."""
    label = str(label).upper()
    scale = max(1, size // 18)
    g = ui.text(label, scale, (30, 32, 38), None)
    w = max(size, g.shape[1] + size // 2)
    img = _new(w, size)
    x, y = _grid(w, size)
    body = sd_box(x, y, w / 2, size / 2, w / 2 - 1.5, size / 2 - 1.5, size * 0.18)
    _over(img, (90, 94, 104), _cov(body))
    top = sd_box(x, y, w / 2, size / 2 - size * 0.06, w / 2 - size * 0.12, size / 2 - size * 0.16, size * 0.14)
    _over(img, colour, _cov(top))
    _paste(img, g, w / 2, size / 2 - size * 0.06)
    return _done(img)


def touch_glyph(kind="tap", size=48, colour=WHITE):
    """A touch prompt: tap (a fingertip and a ripple), hold (a filled ring), swipe (a trail and an arrow),
    drag (a dot and a dashed path), pinch (two dots and arrows meeting)."""
    if kind not in TOUCH:
        raise ValueError(f"unknown touch glyph {kind!r}: use one of {TOUCH}")
    img = _new(size, size)
    x, y = _grid(size, size)
    s, c = size, size / 2
    w = max(1.5, s / 20)
    d = np.full(x.shape, np.inf)
    fill = sd_circle(x, y, c, c, s * 0.12)
    if kind == "tap":
        d = np.abs(sd_circle(x, y, c, c, s * 0.3))
    elif kind == "hold":
        ang = np.degrees(np.arctan2(x - c, c - y)) % 360           # a ring filling round, three-quarters done
        d = np.minimum(np.abs(sd_circle(x, y, c, c, s * 0.24)),
                       np.where(ang < 270, np.abs(sd_circle(x, y, c, c, s * 0.38)) - w * 0.6, np.inf))
    elif kind == "swipe":
        fill = sd_circle(x, y, s * 0.25, c, s * 0.1)
        d = np.minimum(sd_segment(x, y, s * 0.25, c, s * 0.8, c),
                       np.minimum(sd_segment(x, y, s * 0.8, c, s * 0.66, c - s * 0.13),
                                  sd_segment(x, y, s * 0.8, c, s * 0.66, c + s * 0.13)))
    elif kind == "drag":
        fill = sd_circle(x, y, s * 0.72, s * 0.3, s * 0.1)
        for k in range(5):
            t0, t1 = k / 5, k / 5 + 0.1
            d = np.minimum(d, sd_segment(x, y, s * (0.2 + 0.5 * t0), s * (0.8 - 0.5 * t0),
                                         s * (0.2 + 0.5 * t1), s * (0.8 - 0.5 * t1)))
    else:
        fill = np.minimum(sd_circle(x, y, s * 0.2, s * 0.2, s * 0.09), sd_circle(x, y, s * 0.8, s * 0.8, s * 0.09))
        for sx in (-1, 1):
            tip = (c + sx * s * 0.06, c + sx * s * 0.06)
            base = (c + sx * s * 0.24, c + sx * s * 0.24)
            d = np.minimum(d, sd_segment(x, y, *base, *tip))
            d = np.minimum(d, sd_segment(x, y, *tip, tip[0] + sx * s * 0.1, tip[1]))
            d = np.minimum(d, sd_segment(x, y, *tip, tip[0], tip[1] + sx * s * 0.1))
    _stroke(img, d, colour, w)
    _over(img, SHADOW + (200,), _cov(fill - 1.0))
    _over(img, colour, _cov(fill))
    return _done(img)


def cooldown_mask(fraction, size=48, alpha=0.65, radius=None):
    """The dark clock-wipe over an ability icon: fraction is the part still cooling down (1 just used,
    0 ready), swept clockwise from the top."""
    img = _new(size, size)
    x, y = _grid(size, size)
    c = size / 2
    ang = (np.degrees(np.arctan2(x - c, c - y))) % 360
    covered = ang >= 360 * (1 - min(1.0, max(0.0, fraction)))
    box = sd_box(x, y, c, c, c, c, radius if radius is not None else size * 0.14)
    _over(img, (0, 0, 0, int(255 * alpha)), _cov(box) * covered)
    return _done(img)


# --------------------------------------------------------------------------- logic


class DamageNumbers:
    """Numbers that pop out of a hit, rise, drift and fade. add(pos, amount) with a target key merges hits
    on the same target within merge seconds into one growing number. items gives what to draw."""

    KINDS = {"damage": (245, 245, 240), "crit": (255, 200, 60), "heal": (110, 230, 120), "shield": (120, 180, 255),
             "poison": (150, 220, 80), "burn": (255, 140, 60), "miss": (180, 180, 190), "xp": (200, 160, 255)}

    def __init__(self, life=1.1, rise=1.6, merge=0.35, limit=40, seed=0):
        import random
        self.life, self.rise, self.merge, self.limit = life, rise, merge, limit
        self.items = []
        self._r = random.Random(seed)

    def add(self, pos, amount=0, kind="damage", target=None, text=None):
        """A number at a world (or screen) position; kind: damage, crit, heal, shield, poison, burn, miss,
        xp. Returns the item."""
        if kind not in self.KINDS:
            raise ValueError(f"unknown number kind {kind!r}: use one of {sorted(self.KINDS)}")
        if target is not None:
            for it in self.items:
                if it["target"] == target and it["kind"] == kind and it["age"] < self.merge and text is None:
                    it["amount"] += amount
                    it["text"] = self._text(it["amount"], kind)
                    it["age"], it["pop"] = 0.0, 1.0
                    return it
        it = {"pos": tuple(float(v) for v in pos), "amount": amount, "kind": kind, "target": target,
              "text": text if text is not None else self._text(amount, kind), "age": 0.0, "pop": 1.0,
              "drift": self._r.uniform(-0.4, 0.4), "colour": self.KINDS[kind]}
        self.items.append(it)
        if len(self.items) > self.limit:
            self.items = self.items[-self.limit:]
        return it

    @staticmethod
    def _text(amount, kind):
        if kind == "miss":
            return "MISS"
        n = int(round(abs(amount)))
        return {"heal": f"+{n}", "xp": f"+{n} XP", "crit": f"{n}!"}.get(kind, str(n))

    def step(self, dt):
        for it in self.items:
            it["age"] += dt
            it["pop"] = max(0.0, it["pop"] - dt * 6)
        self.items = [it for it in self.items if it["age"] < self.life]

    def view(self):
        """[(pos, lift, side, text, colour, alpha, scale)]: lift the height risen (world units at rise per
        second, easing out), side a small sideways drift, scale with a pop when it lands (bigger for crits)."""
        out = []
        for it in self.items:
            f = it["age"] / self.life
            lift = self.rise * (1 - (1 - min(1.0, f * 1.4)) ** 2) * self.life * 0.6
            alpha = 1.0 if f < 0.6 else max(0.0, 1 - (f - 0.6) / 0.4)
            scale = (1.5 if it["kind"] == "crit" else 1.0) * (1 + 0.5 * it["pop"])
            out.append((it["pos"], lift, it["drift"] * f, it["text"], it["colour"], alpha, scale))
        return out


class GhostBar:
    """A bar's value and its trailing ghost: when the value drops, the ghost waits delay seconds, then
    drains to it at rate per second (a fraction of max). heal: the ghost jumps up with it."""

    def __init__(self, value=1.0, maximum=1.0, delay=0.5, rate=0.6):
        self.max, self.delay, self.rate = float(maximum), float(delay), float(rate)
        self.value = self.ghost = float(value)
        self._wait = 0.0

    def set(self, value):
        value = min(self.max, max(0.0, float(value)))
        if value < self.value:
            self._wait = self.delay
        else:
            self.ghost = max(self.ghost, value)
        self.value = value

    def step(self, dt):
        if self._wait > 0:
            self._wait -= dt
        elif self.ghost > self.value:
            self.ghost = max(self.value, self.ghost - self.rate * self.max * dt)

    @property
    def fraction(self):
        return self.value / self.max if self.max else 0.0

    @property
    def ghost_fraction(self):
        return self.ghost / self.max if self.max else 0.0


class DamageArcs:
    """Where recent hits came from: add(from_pos, my_pos, amount) remembers the bearing; arcs(my_yaw)
    gives [(angle clockwise from screen-up, alpha, strength)] for damage_arc, newest strongest."""

    def __init__(self, life=1.4, limit=8):
        self.life, self.limit = life, limit
        self.hits = []

    def add(self, source, me, amount=1.0):
        sx, sz = (source[0], source[2]) if len(source) == 3 else source
        mx, mz = (me[0], me[2]) if len(me) == 3 else me
        self.hits.append({"bearing": _bearing(sx - mx, sz - mz), "age": 0.0, "amount": float(amount)})
        self.hits = self.hits[-self.limit:]

    def step(self, dt):
        for h in self.hits:
            h["age"] += dt
        self.hits = [h for h in self.hits if h["age"] < self.life]

    def arcs(self, yaw):
        out = []
        for h in self.hits:
            a = (h["bearing"] - yaw + 180) % 360 - 180
            alpha = (1 - h["age"] / self.life) ** 0.7
            out.append((a, alpha, min(1.0, 0.4 + h["amount"] / 40)))
        return out


class Spread:
    """A crosshair's opening: kick() on each shot, moving() while running; it settles back to rest."""

    def __init__(self, rest=8.0, most=40.0, kick=7.0, settle=60.0):
        self.rest, self.most, self.kick_px, self.settle = rest, most, kick, settle
        self.value = rest
        self._moving = 0.0

    def kick(self, amount=None):
        self.value = min(self.most, self.value + (self.kick_px if amount is None else amount))

    def moving(self, speed_fraction):
        self._moving = min(1.0, max(0.0, speed_fraction))

    def step(self, dt):
        floor = self.rest + (self.most - self.rest) * 0.35 * self._moving
        if self.value > floor:
            self.value = max(floor, self.value - self.settle * dt)
        else:
            self.value = min(floor, self.value + self.settle * 0.5 * dt)


class Feed:
    """A short list of messages (kills, pickups, toasts): each stays life seconds and fades over its last
    fade; at most limit at once, the oldest dropping first."""

    def __init__(self, life=4.0, fade=0.8, limit=5):
        self.life, self.fade, self.limit = life, fade, limit
        self.lines = []

    def add(self, text, colour=WHITE, icon=None):
        self.lines.append({"text": str(text), "colour": colour, "icon": icon, "age": 0.0})
        self.lines = self.lines[-self.limit:]

    def step(self, dt):
        for ln in self.lines:
            ln["age"] += dt
        self.lines = [ln for ln in self.lines if ln["age"] < self.life]

    def view(self):
        """[(text, colour, icon, alpha, slide)]: slide runs 0..1 over the first 0.2 s, for sliding in."""
        return [(ln["text"], ln["colour"], ln["icon"], min(1.0, (self.life - ln["age"]) / self.fade),
                 min(1.0, ln["age"] / 0.2)) for ln in self.lines]


class Cooldown:
    """An ability's cooldown: use() starts it when ready (returns False if not); fraction for
    cooldown_mask; ready; left seconds."""

    def __init__(self, seconds):
        self.seconds = float(seconds)
        self.left = 0.0

    @property
    def ready(self):
        return self.left <= 0

    @property
    def fraction(self):
        return max(0.0, self.left / self.seconds) if self.seconds > 0 else 0.0

    def use(self):
        if not self.ready:
            return False
        self.left = self.seconds
        return True

    def step(self, dt):
        self.left = max(0.0, self.left - dt)


# --------------------------------------------------------------------------- a sheet of everything


def sheet(size=48, colour=WHITE):
    """Every picture here at one size on one image (for a preview or a texture), with an index
    {name: [x, y, w, h]}."""
    items = [(f"crosshair_{s}", crosshair(s, size, colour)) for s in CROSSHAIRS]
    items += [("hit_marker", hit_marker(size)), ("hit_marker_kill", hit_marker(size, kill=True)),
              ("edge_arrow", edge_arrow(size))]
    items += [(f"waypoint_{k}", waypoint(k, size)) for k in WAYPOINTS]
    items += [(f"status_{k}", status_icon(k, size)) for k in STATUS]
    items += [(f"touch_{k}", touch_glyph(k, size)) for k in TOUCH]
    items += [(f"key_{k}", keycap(k, size)) for k in ("E", "F", "Q", "R", "SPACE", "SHIFT", "ESC", "TAB")]
    items += [(f"cooldown_{k}", cooldown_mask(k / 4, size)) for k in (1, 2, 3)]
    pad = 4
    width = size * 12
    x = y = pad
    row_h = 0
    places = {}
    for name, img in items:
        h, w = img.shape[:2]
        if x + w + pad > width:
            x, y = pad, y + row_h + pad
            row_h = 0
        places[name] = [x, y, w, h]
        x += w + pad
        row_h = max(row_h, h)
    out = np.zeros((y + row_h + pad, width, 4), np.uint8)
    for name, img in items:
        px, py, w, h = places[name]
        out[py:py + h, px:px + w] = img
    return out, places


def save(folder, size=48, colour=WHITE):
    """Writes every picture to folder: sheet.png with sheet.json (its index), each piece on its own, and
    the bigger ones (compass tape, radar and sweep, gauge and needle, damage arc). Returns the count."""
    import json
    import os

    from . import pngio

    os.makedirs(folder, exist_ok=True)
    img, places = sheet(size, colour)
    pngio.write_png(os.path.join(folder, "sheet.png"), img)
    with open(os.path.join(folder, "sheet.json"), "w") as fh:
        json.dump(places, fh, indent=1)
    for name, (x, y, w, h) in places.items():
        pngio.write_png(os.path.join(folder, f"{name}.png"), img[y:y + h, x:x + w])
    tape, ppd = compass_tape()
    big = {"compass_tape": tape, "radar": radar(size * 4), "radar_sweep": radar_sweep(size * 4),
           "gauge": gauge(0, 240, size * 4, red=200, label="KM/H"), "needle": needle(size * 4),
           "damage_arc": damage_arc(size * 5)}
    for name, pic in big.items():
        pngio.write_png(os.path.join(folder, f"{name}.png"), pic)
    with open(os.path.join(folder, "compass_tape.json"), "w") as fh:
        json.dump({"px_per_degree": ppd, "north_at": 0}, fh)
    return len(places) + len(big) + 1
