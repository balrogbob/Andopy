"""UI and HUD assets: panels and buttons (9-slice), health and progress bars,
selection circles, minimap markers, cursors, resource and command icons,
rank insignia, a pixel font, and unit portraits / build-menu icons rendered
from the 3D models. Needs numpy. Every image is an RGBA uint8 array.

All of it takes a `theme` (see theme()) so a faction's UI matches its colours:

    th = ui.theme("red")
    img, border = ui.panel(128, 64, th)          # 9-slice: border px on each side
    big = ui.nine_slice(img, border, 400, 120)   # stretch to any size
    ui.health_bar(64, 8, 0.7)
    cursor, hotspot = ui.cursor("attack")
"""

import math

import numpy as np

from .atlas import parse_colour

# --------------------------------------------------------------------------- drawing core


def theme(primary="blue", style="steel"):
    """Colour set for UI pieces, built around a faction's main colour.

    style: steel (dark slate panels), brass (warm, olive) or light (pale panels)."""
    p = np.array(parse_colour(primary), float)
    base = {"steel": (44, 48, 54), "brass": (58, 52, 38), "light": (186, 188, 182)}[style]
    base = np.array(base, float)
    panel = base * 0.82 + p * 0.18
    light = np.minimum(panel * 1.6 + 30, 255) if style != "light" else np.minimum(panel * 1.12, 255)
    dark = panel * 0.45
    text = (236, 236, 228) if style != "light" else (30, 32, 36)
    metal = {"steel": (150, 156, 164), "brass": (196, 162, 92), "light": (120, 124, 130)}[style]
    return {
        "primary": tuple(int(c) for c in p), "panel": tuple(int(c) for c in panel),
        "light": tuple(int(c) for c in light), "dark": tuple(int(c) for c in dark),
        "metal": metal, "text": text, "style": style,
        "good": (70, 200, 80), "warn": (235, 190, 50), "bad": (220, 60, 50), "shield": (80, 170, 240),
    }


def _new(w, h):
    return np.zeros((h, w, 4), float)


def _grid(w, h):
    y, x = np.mgrid[0:h, 0:w]
    return x + 0.5, y + 0.5


def _cov(d, soft=1.0):
    """Coverage from a signed distance in pixels (negative inside)."""
    return np.clip(0.5 - d / soft, 0, 1)


def _over(img, colour, cov):
    """Paint `colour` (rgb or rgba) with coverage `cov` over img (straight alpha, float 0..255 rgb, 0..1 a)."""
    colour = tuple(colour)
    a = cov * (colour[3] / 255.0 if len(colour) > 3 else 1.0)
    if np.isscalar(a):
        a = np.full(img.shape[:2], a)
    out_a = a + img[:, :, 3] * (1 - a)
    rgb = np.asarray(colour[:3], float)
    w_new = a / np.maximum(out_a, 1e-6)
    img[:, :, :3] = img[:, :, :3] * (1 - w_new[:, :, None]) + rgb * w_new[:, :, None]
    img[:, :, 3] = out_a
    return img


def _over_rgb(img, rgb, cov):
    """Like _over, but `rgb` is a per-pixel (h, w, 3) array."""
    out_a = cov + img[:, :, 3] * (1 - cov)
    w_new = cov / np.maximum(out_a, 1e-6)
    img[:, :, :3] = img[:, :, :3] * (1 - w_new[:, :, None]) + rgb * w_new[:, :, None]
    img[:, :, 3] = out_a
    return img


def _done(img):
    out = img.copy()
    out[:, :, 3] *= 255
    return np.clip(out, 0, 255).astype(np.uint8)


def _float(rgba):
    out = rgba.astype(float)
    out[:, :, 3] /= 255
    return out


def sd_circle(x, y, cx, cy, r):
    return np.hypot(x - cx, y - cy) - r


def sd_box(x, y, cx, cy, hw, hh, r=0.0):
    qx = np.abs(x - cx) - hw + r
    qy = np.abs(y - cy) - hh + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def sd_segment(x, y, ax, ay, bx, by):
    px, py, dx, dy = x - ax, y - ay, bx - ax, by - ay
    t = np.clip((px * dx + py * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
    return np.hypot(px - dx * t, py - dy * t)


def sd_polygon(x, y, pts):
    """Exact signed distance to a closed polygon (negative inside)."""
    d = np.full(x.shape, np.inf)
    inside = np.zeros(x.shape, dtype=bool)
    n = len(pts)
    for i in range(n):
        (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
        d = np.minimum(d, sd_segment(x, y, ax, ay, bx, by))
        if ay != by:
            cond = (ay > y) != (by > y)
            xi = (bx - ax) * (y - ay) / (by - ay) + ax
            inside ^= cond & (x < xi)
    return np.where(inside, -d, d)


def _star(cx, cy, r_out, r_in, points=5, rot=-math.pi / 2):
    pts = []
    for i in range(points * 2):
        r = r_out if i % 2 == 0 else r_in
        a = rot + i * math.pi / points
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return pts


def _noise(h, w, seed, amount=6.0):
    rng = np.random.default_rng(seed)
    return rng.normal(0, amount, (h, w))


# --------------------------------------------------------------------------- panels and buttons

PANEL_KINDS = ["panel", "inset", "button", "button_hover", "button_pressed", "button_disabled", "tooltip", "header"]


def panel(w, h, th=None, kind="panel", radius=None, rivets=None, seed=0):
    """A bevelled panel or button state. Returns (image, border): keep `border`
    pixels on each side fixed and stretch the middle (see nine_slice)."""
    th = th or theme()
    if kind not in PANEL_KINDS:
        raise ValueError(f"unknown panel kind {kind!r}: use one of {PANEL_KINDS}")
    r = radius if radius is not None else max(3, min(w, h) // 10)
    img = _new(w, h)
    x, y = _grid(w, h)
    d = sd_box(x, y, w / 2, h / 2, w / 2 - 0.5, h / 2 - 0.5, r)
    base = np.array(th["panel"], float)
    pressed = kind in ("button_pressed", "inset")
    if kind == "button":
        base = base * 0.7 + np.array(th["primary"]) * 0.3
    elif kind == "button_hover":
        base = np.minimum((base * 0.6 + np.array(th["primary"]) * 0.4) * 1.18, 255)
    elif kind == "button_pressed":
        base = (base * 0.7 + np.array(th["primary"]) * 0.3) * 0.75
    elif kind == "button_disabled":
        g = base.mean()
        base = np.array([g, g, g]) * 0.8
    elif kind == "inset":
        base = base * 0.6
    elif kind == "tooltip":
        base = np.array(th["dark"]) * 1.2
    elif kind == "header":
        base = base * 0.5 + np.array(th["primary"]) * 0.5
    # vertical gradient, faint grain
    t = (y / h)[:, :, None]
    grad = (1.12 - 0.24 * t) if not pressed else (0.9 + 0.16 * t)
    fill = base[None, None, :] * grad + _noise(h, w, seed, 3.0)[:, :, None]
    _over_rgb(img, fill, _cov(d))
    # bevel: light along the top-left inner edge, dark along the bottom-right
    edge = _cov(-d - 2.5) - _cov(-d - 0.5)  # 0 outside a 2px inner band
    band = _cov(d) - _cov(d + 2.0)
    top = np.clip((h / 2 - y) / (h / 2) + (w / 2 - x) / (w * 4), 0, 1)
    hi, lo = (th["dark"], th["light"]) if pressed else (th["light"], th["dark"])
    _over(img, hi, band * top * 0.9)
    _over(img, lo, band * (1 - top) * 0.9)
    del edge
    # outer dark outline
    _over(img, (12, 12, 14), _cov(np.abs(d + 0.5) - 0.5) * 0.9)
    if kind == "header":
        _over(img, th["primary"], _cov(np.abs(y - (h - 3)) - 1) * (d < -2))
    if rivets is None:
        rivets = kind == "panel" and min(w, h) >= 40
    if rivets:
        m = r + 3
        for cx, cy in ((m, m), (w - m, m), (m, h - m), (w - m, h - m)):
            _over(img, (10, 10, 12), _cov(sd_circle(x, y, cx + 0.6, cy + 0.6, 1.8)) * 0.7)
            _over(img, th["metal"], _cov(sd_circle(x, y, cx, cy, 1.7)))
            _over(img, (255, 255, 255), _cov(sd_circle(x, y, cx - 0.6, cy - 0.6, 0.7)) * 0.6)
    if kind == "button_disabled":
        img[:, :, 3] *= 0.75
    border = r + (6 if rivets else 4)
    return _done(img), int(min(border, w // 2 - 1, h // 2 - 1))


def nine_slice(image, border, w, h):
    """Stretch a 9-slice image to w x h, keeping `border` pixels at each edge unscaled."""
    b = border
    ih, iw = image.shape[:2]
    if w < 2 * b or h < 2 * b:
        raise ValueError("target smaller than the two borders")

    def stretch(arr, axis, size):
        n = arr.shape[axis]
        idx = np.clip(((np.arange(size) + 0.5) * n / size).astype(int), 0, n - 1)
        return np.take(arr, idx, axis=axis)

    rows = [image[:b], image[b:ih - b], image[ih - b:]]
    rows[1] = stretch(rows[1], 0, h - 2 * b)
    out_rows = []
    for row in rows:
        cols = [row[:, :b], stretch(row[:, b:iw - b], 1, w - 2 * b), row[:, iw - b:]]
        out_rows.append(np.concatenate(cols, 1))
    return np.concatenate(out_rows, 0)


def button_set(w, h, th=None, seed=0):
    """Every button state at one size: dict state -> image, plus the shared border."""
    out = {}
    border = 0
    for k in ("button", "button_hover", "button_pressed", "button_disabled"):
        out[k.replace("button_", "") if k != "button" else "normal"], border = panel(w, h, th, k, seed=seed)
    return out, border


# --------------------------------------------------------------------------- bars

def health_bar(w, h, fraction, kind="health", segments=0, th=None):
    """A filled bar. kind: health (green -> yellow -> red as it drops), shield,
    progress (theme colour), ammo, power. segments > 0 draws tick dividers."""
    th = th or theme()
    fraction = float(np.clip(fraction, 0, 1))
    img = _new(w, h)
    x, y = _grid(w, h)
    r = min(h / 2, 3)
    outer = sd_box(x, y, w / 2, h / 2, w / 2 - 0.5, h / 2 - 0.5, r)
    _over(img, (8, 8, 10, 220), _cov(outer))
    inner = sd_box(x, y, w / 2, h / 2, w / 2 - 1.5, h / 2 - 1.5, max(r - 1, 0))
    _over(img, (40, 40, 44), _cov(inner))
    if kind == "health":
        if fraction > 0.5:
            t = (fraction - 0.5) * 2
            c = np.array(th["warn"]) * (1 - t) + np.array(th["good"]) * t
        else:
            t = fraction * 2
            c = np.array(th["bad"]) * (1 - t) + np.array(th["warn"]) * t
    else:
        c = np.array({"shield": th["shield"], "progress": th["primary"], "ammo": (220, 170, 60),
                      "power": (250, 220, 70)}.get(kind, th["primary"]), float)
        if kind == "progress":
            c = np.maximum(c, 60) * 1.15
    fill_w = 1.5 + (w - 3) * fraction
    fill = _cov(np.maximum(inner, x - fill_w))
    shade = (1.25 - 0.5 * (y / h))[:, :, None]
    _over_rgb(img, np.clip(c[None, None, :] * shade, 0, 255), fill)
    _over(img, (255, 255, 255), fill * _cov(np.abs(y - 2.2) - 0.6) * 0.35)  # gloss line
    if segments:
        for i in range(1, segments):
            sx = 1.5 + (w - 3) * i / segments
            _over(img, (8, 8, 10), _cov(np.abs(x - sx) - 0.5) * _cov(inner) * 0.8)
    return _done(img)


def bar_parts(w, h, kind="health", segments=0, th=None):
    """Frame (empty) and fill (full) images, so an engine can crop the fill to any value."""
    empty = health_bar(w, h, 0.0, kind, segments, th)
    full = health_bar(w, h, 1.0, kind, segments, th)
    return empty, full


# --------------------------------------------------------------------------- selection and markers

def selection_circle(size, colour=(80, 230, 90), style="ring", squash=1.0, width=None):
    """Ground ring drawn under a selected unit. style: ring, brackets, dashed or
    target. squash < 1 flattens it into an ellipse for angled cameras."""
    img = _new(size, size)
    x, y = _grid(size, size)
    c = size / 2
    yy = c + (y - c) / max(squash, 0.05)
    width = width or max(1.5, size / 40)
    r = size / 2 - width - 1
    d = np.hypot(x - c, yy - c)
    ring = _cov(np.abs(d - r) - width / 2)
    ang = np.arctan2(yy - c, x - c)
    if style == "dashed":
        ring *= (np.cos(ang * 12) > -0.2)
    elif style == "brackets":
        ring *= (np.abs(np.cos(ang * 2)) > 0.8)
        ring = np.maximum(ring, 0)
    elif style == "target":
        ring = np.maximum(ring, _cov(np.abs(d - r * 0.55) - width / 3) * (np.cos(ang * 4) > 0))
        for k in range(4):
            a = k * math.pi / 2
            ax, ay = c + math.cos(a) * r * 0.75, c + math.sin(a) * r * 0.75
            bx, by = c + math.cos(a) * (r + width), c + math.sin(a) * (r + width)
            seg = sd_segment(x, yy, ax, ay, bx, by)
            ring = np.maximum(ring, _cov(seg - width / 2))
    if style == "ring":
        _over(img, colour, np.clip(1 - np.abs(d - r) / (width * 3), 0, 1) * 0.35)
    _over(img, (0, 0, 0), _cov(np.abs(d - r) - width / 2 - 1) * (ring > 0.01) * 0.5)
    _over(img, colour, ring)
    return _done(img)


MARKERS = ["unit", "building", "hero", "start", "resource", "waypoint", "rally", "alert", "camera"]


def marker(kind, colour=(220, 50, 40), size=16):
    """Minimap / world marker icons."""
    if kind not in MARKERS:
        raise ValueError(f"unknown marker {kind!r}: use one of {MARKERS}")
    img = _new(size, size)
    x, y = _grid(size, size)
    c, s = size / 2, size / 2
    dark = (10, 10, 12)
    if kind == "unit":
        d = sd_circle(x, y, c, c, s * 0.42)
    elif kind == "building":
        d = sd_box(x, y, c, c, s * 0.6, s * 0.6, 1)
    elif kind == "hero":
        d = sd_polygon(x, y, _star(c, c + s * 0.05, s * 0.85, s * 0.38))
    elif kind == "start":
        d = sd_polygon(x, y, _star(c, c + s * 0.05, s * 0.9, s * 0.42))
        _over(img, (255, 255, 255), _cov(d - 1.5))
    elif kind == "resource":
        d = sd_polygon(x, y, [(c, c - s * 0.8), (c + s * 0.6, c), (c, c + s * 0.8), (c - s * 0.6, c)])
    elif kind == "waypoint":
        d = sd_polygon(x, y, [(c, c + s * 0.85), (c - s * 0.55, c - s * 0.1), (c + s * 0.55, c - s * 0.1)])
        d = np.minimum(d, sd_circle(x, y, c, c - s * 0.25, s * 0.55))
        d = np.maximum(d, -sd_circle(x, y, c, c - s * 0.25, s * 0.22))
    elif kind == "rally":
        pole = sd_box(x, y, c - s * 0.45, c, s * 0.08, s * 0.85)
        flagp = sd_polygon(x, y, [(c - s * 0.4, c - s * 0.85), (c + s * 0.8, c - s * 0.5), (c - s * 0.4, c - s * 0.1)])
        d = np.minimum(pole, flagp)
    elif kind == "alert":
        d = sd_polygon(x, y, [(c, c - s * 0.9), (c + s * 0.9, c + s * 0.75), (c - s * 0.9, c + s * 0.75)])
        colour = (240, 200, 40)
    elif kind == "camera":  # minimap view rectangle corner brackets
        box = np.abs(sd_box(x, y, c, c, s * 0.85, s * 0.6)) - 0.6
        corners = (np.abs(x - c) > s * 0.45) | (np.abs(y - c) > s * 0.3)
        d = np.where(corners, box, 99)
        colour = (255, 255, 255)
    if kind != "start":
        _over(img, dark, _cov(d - 1.2))
    _over(img, colour, _cov(d))
    if kind == "alert":
        _over(img, dark, _cov(sd_box(x, y, c, c - s * 0.05, s * 0.09, s * 0.32)))
        _over(img, dark, _cov(sd_circle(x, y, c, c + s * 0.48, s * 0.1)))
    if kind in ("unit", "building", "hero"):
        _over(img, (255, 255, 255), _cov(sd_circle(x, y, c - s * 0.2, c - s * 0.2, s * 0.15)) * 0.45)
    return _done(img)


def ping(size=48, frames=8, colour=(240, 200, 40)):
    """Expanding ring animation for minimap pings and attack alerts."""
    out = []
    x, y = _grid(size, size)
    c = size / 2
    for f in range(frames):
        t = (f + 0.5) / frames
        img = _new(size, size)
        for k, lag in enumerate((0.0, 0.35)):
            tt = t - lag
            if 0 < tt < 1:
                r = (size / 2 - 2) * tt
                _over(img, colour, _cov(np.abs(np.hypot(x - c, y - c) - r) - 1.2) * (1 - tt))
        _over(img, colour, _cov(sd_circle(x, y, c, c, size / 12)))
        out.append(_done(img))
    return out


# --------------------------------------------------------------------------- cursors

CURSORS = ["arrow", "select", "move", "attack", "guard", "forbidden", "build", "repair", "sell", "wait",
           "scroll_n", "scroll_ne", "scroll_e", "scroll_se", "scroll_s", "scroll_sw", "scroll_w", "scroll_nw"]


def cursor(kind, size=32, colour=None):
    """A mouse cursor image and its hotspot (x, y) in pixels."""
    if kind not in CURSORS:
        raise ValueError(f"unknown cursor {kind!r}: use one of {CURSORS}")
    img = _new(size, size)
    x, y = _grid(size, size)
    u = size / 32.0
    c = size / 2
    white, black = (250, 250, 245), (10, 10, 12)
    hot = (int(c), int(c))

    def draw(d, fill, line=1.6):
        _over(img, (0, 0, 0, 90), _cov(d - line - 1.2, 2.0))  # soft drop shadow
        _over(img, black, _cov(d - line * u))
        _over(img, fill, _cov(d))

    if kind == "arrow" or kind == "select":
        pts = [(2, 2), (2, 24), (8, 18.5), (12.5, 28), (16.5, 26.2), (12, 17), (20, 17)]
        draw(sd_polygon(x, y, [(px * u + 1, py * u + 1) for px, py in pts]), colour or white)
        hot = (int(3 * u), int(3 * u))
        if kind == "select":
            d = np.abs(sd_box(x, y, 23 * u, 23 * u, 7 * u, 7 * u)) - 1 * u
            d = np.where((np.abs(x - 23 * u) > 3 * u) | (np.abs(y - 23 * u) > 3 * u), d, 99)
            draw(d, (90, 230, 100), 1.2)
    elif kind == "move":
        d = np.inf
        for a in range(4):
            ang = a * math.pi / 2
            ca, sa = math.cos(ang), math.sin(ang)
            pts = [(0, -13), (6, -6), (2.2, -6), (2.2, -1), (-2.2, -1), (-2.2, -6), (-6, -6)]
            pts = [(c + (px * ca - py * sa) * u, c + (px * sa + py * ca) * u) for px, py in pts]
            d = np.minimum(d, sd_polygon(x, y, pts))
        draw(d, colour or (90, 230, 100))
    elif kind == "attack":
        r = np.hypot(x - c, y - c)
        ring = np.abs(r - 9 * u) - 1.4 * u
        ticks = np.inf
        for a in range(4):
            ang = a * math.pi / 2
            ticks = np.minimum(ticks, sd_segment(x, y, c + math.cos(ang) * 5 * u, c + math.sin(ang) * 5 * u,
                                                 c + math.cos(ang) * 14 * u, c + math.sin(ang) * 14 * u) - 1.3 * u)
        draw(np.minimum(ring, ticks), colour or (235, 60, 50))
        draw(sd_circle(x, y, c, c, 1.6 * u), colour or (235, 60, 50), 1.0)
    elif kind == "guard":
        pts = [(c - 9 * u, c - 10 * u), (c + 9 * u, c - 10 * u), (c + 9 * u, c), (c, c + 12 * u), (c - 9 * u, c)]
        draw(sd_polygon(x, y, pts), colour or (90, 160, 240))
    elif kind == "forbidden":
        r = np.hypot(x - c, y - c)
        d = np.minimum(np.abs(r - 10 * u) - 2.2 * u,
                       np.maximum(sd_segment(x, y, c - 7 * u, c - 7 * u, c + 7 * u, c + 7 * u) - 2.2 * u, r - 10 * u))
        draw(d, colour or (230, 50, 40))
    elif kind in ("build", "repair"):
        head = sd_box(x, y, c + 4 * u, c - 7 * u, 8 * u, 3.5 * u, 1 * u) if kind == "build" else \
            np.maximum(sd_circle(x, y, c + 6 * u, c - 6 * u, 7 * u), -sd_circle(x, y, c + 9 * u, c - 9 * u, 4 * u))
        handle = sd_segment(x, y, c + 4 * u, c - 6 * u, c - 9 * u, c + 10 * u) - 2.2 * u
        draw(np.minimum(head, handle), colour or ((240, 200, 60) if kind == "build" else (200, 205, 210)))
        hot = (int(c + 4 * u), int(c - 8 * u))
    elif kind == "sell":
        r = np.hypot(x - c, y - c)
        draw(r - 11 * u, colour or (240, 200, 60))
        _over(img, black, _glyph_cov("$", x, y, c - 5 * u, c - 7 * u, 2 * u))
    elif kind == "wait":
        top = sd_polygon(x, y, [(c - 8 * u, c - 12 * u), (c + 8 * u, c - 12 * u), (c, c)])
        bottom = sd_polygon(x, y, [(c, c), (c + 8 * u, c + 12 * u), (c - 8 * u, c + 12 * u)])
        draw(np.minimum(top, bottom), colour or (240, 220, 160))
    else:  # scroll arrows
        dirs = {"n": -90, "ne": -45, "e": 0, "se": 45, "s": 90, "sw": 135, "w": 180, "nw": -135}
        ang = math.radians(dirs[kind.split("_")[1]])
        ca, sa = math.cos(ang), math.sin(ang)
        pts = [(13, 0), (0, -10), (0, -4), (-11, -4), (-11, 4), (0, 4), (0, 10)]
        pts = [(c + (px * ca - py * sa) * u, c + (px * sa + py * ca) * u) for px, py in pts]
        draw(sd_polygon(x, y, pts), colour or (250, 220, 90))
        hot = (int(np.clip(c + ca * 13 * u, 0, size - 1)), int(np.clip(c + sa * 13 * u, 0, size - 1)))
    return _done(img), hot


# --------------------------------------------------------------------------- icons

RESOURCE_ICONS = ["ore", "crystal", "oil", "power", "credits", "population", "time"]
COMMAND_ICONS = ["move", "attack", "stop", "guard", "patrol", "hold", "repair", "sell", "build", "rally", "upgrade",
                 "cancel", "deploy", "unload"]


def resource_icon(kind, size=32):
    """Small icons for the resource counter."""
    if kind not in RESOURCE_ICONS:
        raise ValueError(f"unknown resource icon {kind!r}: use one of {RESOURCE_ICONS}")
    img = _new(size, size)
    x, y = _grid(size, size)
    u, c = size / 32, size / 2
    dark = (16, 14, 12)

    def gem(d, colour, light=1.0):
        _over(img, dark, _cov(d - 1.5 * u))
        shade = (1.25 - 0.55 * (y / size) + 0.25 * (x < c))[:, :, None]
        _over_rgb(img, np.clip(np.array(colour, float) * shade * light, 0, 255), _cov(d))

    if kind == "ore":
        for cx, cy, r in ((c - 5 * u, c + 3 * u, 8 * u), (c + 6 * u, c + 5 * u, 6.5 * u), (c + 1 * u, c - 5 * u, 7 * u)):
            pts = [(cx + math.cos(a) * r * (0.8 + 0.2 * math.sin(a * 3 + cx)), cy + math.sin(a) * r * 0.85)
                   for a in np.linspace(0, 2 * math.pi, 7)[:-1]]
            gem(sd_polygon(x, y, pts), (230, 180, 60))
    elif kind == "crystal":
        for dx, h, w in ((-6, 10, 4), (6, 9, 4), (0, 14, 5)):
            pts = [(c + dx * u, c - h * u), (c + (dx + w) * u, c - (h - 5) * u), (c + (dx + w) * u, c + 12 * u),
                   (c + (dx - w) * u, c + 12 * u), (c + (dx - w) * u, c - (h - 5) * u)]
            gem(sd_polygon(x, y, pts), (90, 200, 255))
    elif kind == "oil":
        d = np.minimum(sd_circle(x, y, c, c + 4 * u, 9 * u),
                       sd_polygon(x, y, [(c, c - 14 * u), (c + 8 * u, c + 1 * u), (c - 8 * u, c + 1 * u)]))
        gem(d, (40, 40, 48))
        _over(img, (255, 255, 255), _cov(sd_circle(x, y, c - 3.5 * u, c + 3 * u, 2.2 * u)) * 0.6)
    elif kind == "power":
        pts = [(c + 3 * u, c - 14 * u), (c - 8 * u, c + 2 * u), (c - 1 * u, c + 2 * u), (c - 4 * u, c + 14 * u),
               (c + 8 * u, c - 3 * u), (c + 1 * u, c - 3 * u)]
        gem(sd_polygon(x, y, pts), (250, 220, 60))
    elif kind == "credits":
        gem(sd_circle(x, y, c, c, 12 * u), (230, 190, 70))
        _over(img, (150, 110, 30), _cov(np.abs(np.hypot(x - c, y - c) - 9 * u) - 0.7 * u))
        _over(img, (120, 85, 20), _glyph_cov("$", x, y, c - 5 * u, c - 7 * u, 2 * u))
    elif kind == "population":
        d = np.minimum(sd_circle(x, y, c, c - 7 * u, 5.5 * u),
                       sd_box(x, y, c, c + 8 * u, 10 * u, 6 * u, 5 * u))
        gem(d, (200, 205, 215))
    elif kind == "time":
        r = np.hypot(x - c, y - c)
        gem(r - 12 * u, (220, 222, 226))
        hands = np.minimum(sd_segment(x, y, c, c, c, c - 8 * u), sd_segment(x, y, c, c, c + 6 * u, c + 2 * u))
        _over(img, dark, _cov(hands - 1.2 * u))
    return _done(img)


def _command_glyph(kind, x, y, c, u):
    """Signed distance of a command symbol drawn around (c, c)."""
    if kind == "move":
        return sd_polygon(x, y, [(c - 10 * u, c - 3 * u), (c + 2 * u, c - 3 * u), (c + 2 * u, c - 9 * u),
                                 (c + 12 * u, c), (c + 2 * u, c + 9 * u), (c + 2 * u, c + 3 * u), (c - 10 * u, c + 3 * u)])
    if kind == "attack":
        r = np.hypot(x - c, y - c)
        d = np.abs(r - 8 * u) - 1.6 * u
        for a in range(4):
            ang = a * math.pi / 2
            d = np.minimum(d, sd_segment(x, y, c + math.cos(ang) * 4 * u, c + math.sin(ang) * 4 * u,
                                         c + math.cos(ang) * 12 * u, c + math.sin(ang) * 12 * u) - 1.6 * u)
        return d
    if kind == "stop":
        return sd_box(x, y, c, c, 8 * u, 8 * u, 1.5 * u)
    if kind == "guard":
        return sd_polygon(x, y, [(c - 9 * u, c - 10 * u), (c + 9 * u, c - 10 * u), (c + 9 * u, c),
                                 (c, c + 11 * u), (c - 9 * u, c)])
    if kind == "patrol":
        r = np.hypot(x - c, y - c)
        ang = np.arctan2(y - c, x - c)
        arc = np.where((np.abs(ang) > 0.5) & (np.abs(ang) < 2.6), np.abs(r - 9 * u) - 1.8 * u, 99)
        heads = np.minimum(
            sd_polygon(x, y, [(c + 4 * u, c - 14 * u), (c + 12 * u, c - 8 * u), (c + 3 * u, c - 4 * u)]),
            sd_polygon(x, y, [(c - 4 * u, c + 14 * u), (c - 12 * u, c + 8 * u), (c - 3 * u, c + 4 * u)]))
        return np.minimum(arc, heads)
    if kind == "hold":
        return np.minimum(sd_box(x, y, c - 5 * u, c, 2.5 * u, 9 * u), sd_box(x, y, c + 5 * u, c, 2.5 * u, 9 * u))
    if kind == "repair":
        head = np.maximum(sd_circle(x, y, c + 5 * u, c - 5 * u, 6.5 * u), -sd_circle(x, y, c + 8 * u, c - 8 * u, 3.8 * u))
        return np.minimum(head, sd_segment(x, y, c + 4 * u, c - 4 * u, c - 9 * u, c + 9 * u) - 2.4 * u)
    if kind == "build":
        head = sd_box(x, y, c + 3 * u, c - 7 * u, 8 * u, 3.5 * u, 1 * u)
        return np.minimum(head, sd_segment(x, y, c + 3 * u, c - 5 * u, c - 8 * u, c + 10 * u) - 2.2 * u)
    if kind == "rally":
        return np.minimum(sd_box(x, y, c - 7 * u, c + 1 * u, 1.5 * u, 11 * u),
                          sd_polygon(x, y, [(c - 6 * u, c - 10 * u), (c + 10 * u, c - 5 * u), (c - 6 * u, c)]))
    if kind == "upgrade":
        d = np.inf
        for k in (0, 1):
            oy = (k * 8 - 4) * u
            d = np.minimum(d, sd_segment(x, y, c - 8 * u, c + 6 * u + oy, c, c - 2 * u + oy) - 2 * u)
            d = np.minimum(d, sd_segment(x, y, c + 8 * u, c + 6 * u + oy, c, c - 2 * u + oy) - 2 * u)
        return d
    if kind == "cancel":
        return np.minimum(sd_segment(x, y, c - 8 * u, c - 8 * u, c + 8 * u, c + 8 * u),
                          sd_segment(x, y, c + 8 * u, c - 8 * u, c - 8 * u, c + 8 * u)) - 2.4 * u
    if kind == "deploy":
        d = sd_segment(x, y, c, c - 11 * u, c, c + 2 * u) - 2 * u
        d = np.minimum(d, sd_polygon(x, y, [(c - 7 * u, c), (c + 7 * u, c), (c, c + 8 * u)]))
        return np.minimum(d, sd_box(x, y, c, c + 11 * u, 10 * u, 1.5 * u))
    if kind == "unload":
        d = sd_box(x, y, c, c + 5 * u, 10 * u, 6 * u, 1 * u)
        d = np.maximum(d, -sd_box(x, y, c, c + 4 * u, 7 * u, 4 * u))
        return np.minimum(d, sd_polygon(x, y, [(c - 6 * u, c - 4 * u), (c + 6 * u, c - 4 * u), (c, c - 12 * u)]))
    if kind == "sell":
        return np.hypot(x - c, y - c) - 11 * u
    raise ValueError(f"unknown command icon {kind!r}: use one of {COMMAND_ICONS}")


def command_icon(kind, size=48, th=None, state="normal"):
    """A command-card button: framed button with a symbol. state: normal, hover, pressed, disabled."""
    th = th or theme()
    kind_map = {"normal": "button", "hover": "button_hover", "pressed": "button_pressed", "disabled": "button_disabled"}
    base, _ = panel(size, size, th, kind_map[state])
    img = _float(base)
    x, y = _grid(size, size)
    u, c = size / 40, size / 2 + (1 if state == "pressed" else 0)
    d = _command_glyph(kind, x, y, c, u)
    colour = {"attack": (240, 90, 70), "stop": (230, 70, 60), "cancel": (230, 70, 60), "guard": (120, 180, 250),
              "repair": (220, 225, 230), "build": (240, 200, 70), "sell": (240, 200, 70)}.get(kind, (235, 235, 225))
    if state == "disabled":
        colour = (130, 130, 130)
    _over(img, (0, 0, 0), _cov(d - 2.2 * u) * 0.9)
    _over(img, colour, _cov(d))
    if kind == "sell":
        _over(img, (120, 85, 20), _glyph_cov("$", x, y, c - 5 * u, c - 7 * u, 2 * u))
    return _done(img)


def rank_insignia(rank, size=32, colour=(230, 190, 70)):
    """Veterancy badge: ranks 1-3 are chevrons, 4-5 are stars."""
    img = _new(size, size)
    x, y = _grid(size, size)
    u, c = size / 32, size / 2
    d = np.inf
    if rank <= 3:
        for k in range(rank):
            oy = (k - (rank - 1) / 2) * 7 * u
            d = np.minimum(d, sd_segment(x, y, c - 11 * u, c + oy, c, c - 6 * u + oy) - 2.2 * u)
            d = np.minimum(d, sd_segment(x, y, c + 11 * u, c + oy, c, c - 6 * u + oy) - 2.2 * u)
    else:
        n = rank - 3
        for k in range(n):
            ox = (k - (n - 1) / 2) * 15 * u
            d = np.minimum(d, sd_polygon(x, y, _star(c + ox, c + 1 * u, 9.5 * u - n * u, 4 * u)))
    _over(img, (10, 10, 12), _cov(d - 1.4 * u))
    _over_rgb(img, np.clip(np.array(colour, float) * (1.25 - 0.5 * (y / size))[:, :, None], 0, 255), _cov(d))
    return _done(img)


# --------------------------------------------------------------------------- pixel font

FONT_W, FONT_H = 5, 7
_FONT = {
    "0": (14, 17, 19, 21, 25, 17, 14), "1": (4, 12, 4, 4, 4, 4, 14), "2": (14, 17, 1, 2, 4, 8, 31),
    "3": (31, 2, 4, 2, 1, 17, 14), "4": (2, 6, 10, 18, 31, 2, 2), "5": (31, 16, 30, 1, 1, 17, 14),
    "6": (6, 8, 16, 30, 17, 17, 14), "7": (31, 1, 2, 4, 8, 8, 8), "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 2, 12), "A": (14, 17, 17, 31, 17, 17, 17), "B": (30, 17, 17, 30, 17, 17, 30),
    "C": (14, 17, 16, 16, 16, 17, 14), "D": (28, 18, 17, 17, 17, 18, 28), "E": (31, 16, 16, 30, 16, 16, 31),
    "F": (31, 16, 16, 30, 16, 16, 16), "G": (14, 17, 16, 23, 17, 17, 15), "H": (17, 17, 17, 31, 17, 17, 17),
    "I": (14, 4, 4, 4, 4, 4, 14), "J": (7, 2, 2, 2, 2, 18, 12), "K": (17, 18, 20, 24, 20, 18, 17),
    "L": (16, 16, 16, 16, 16, 16, 31), "M": (17, 27, 21, 21, 17, 17, 17), "N": (17, 17, 25, 21, 19, 17, 17),
    "O": (14, 17, 17, 17, 17, 17, 14), "P": (30, 17, 17, 30, 16, 16, 16), "Q": (14, 17, 17, 17, 21, 18, 13),
    "R": (30, 17, 17, 30, 20, 18, 17), "S": (15, 16, 16, 14, 1, 1, 30), "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14), "V": (17, 17, 17, 17, 17, 10, 4), "W": (17, 17, 17, 21, 21, 21, 10),
    "X": (17, 17, 10, 4, 10, 17, 17), "Y": (17, 17, 17, 10, 4, 4, 4), "Z": (31, 1, 2, 4, 8, 16, 31),
    " ": (0,) * 7, ".": (0, 0, 0, 0, 0, 12, 12), ",": (0, 0, 0, 0, 12, 4, 8), ":": (0, 12, 12, 0, 12, 12, 0),
    "-": (0, 0, 0, 31, 0, 0, 0), "+": (0, 4, 4, 31, 4, 4, 0), "/": (0, 1, 2, 4, 8, 16, 0),
    "%": (24, 25, 2, 4, 8, 19, 3), "!": (4, 4, 4, 4, 4, 0, 4), "?": (14, 17, 1, 2, 4, 0, 4),
    "$": (4, 15, 20, 14, 5, 30, 4), "#": (10, 10, 31, 10, 31, 10, 10), "(": (2, 4, 8, 8, 8, 4, 2),
    ")": (8, 4, 2, 2, 2, 4, 8), "'": (4, 4, 8, 0, 0, 0, 0), "=": (0, 0, 31, 0, 31, 0, 0),
    '"': (10, 10, 20, 0, 0, 0, 0), "&": (12, 18, 20, 8, 21, 18, 13), "<": (2, 4, 8, 16, 8, 4, 2), ">": (8, 4, 2, 1, 2, 4, 8), "_": (0, 0, 0, 0, 0, 0, 31),
}
FONT_CHARS = "".join(sorted(_FONT))

# A 3 x 5 pixel font (M, N and W wider; spaces and points narrower) for lettering 5 or 6 px tall,
# where squeezing the 5 x 7 font would drop strokes. Rows top to bottom, "#" is ink.
_SMALL_FONT = {
    "0": "### #.# #.# #.# ###", "1": ".#. ##. .#. .#. ###", "2": "##. ..# .#. #.. ###",
    "3": "##. ..# .#. ..# ##.", "4": "#.# #.# ### ..# ..#", "5": "### #.. ##. ..# ##.",
    "6": ".## #.. ### #.# ###", "7": "### ..# .#. .#. .#.", "8": "### #.# ### #.# ###",
    "9": "### #.# ### ..# ##.", "A": ".#. #.# ### #.# #.#", "B": "##. #.# ##. #.# ##.",
    "C": ".## #.. #.. #.. .##", "D": "##. #.# #.# #.# ##.", "E": "### #.. ##. #.. ###",
    "F": "### #.. ##. #.. #..", "G": ".## #.. #.# #.# .##", "H": "#.# #.# ### #.# #.#",
    "I": "### .#. .#. .#. ###", "J": "..# ..# ..# #.# .#.", "K": "#.# #.# ##. #.# #.#",
    "L": "#.. #.. #.. #.. ###", "M": "#...# ##.## #.#.# #...# #...#", "N": "#..# ##.# #.## #..# #..#",
    "O": ".#. #.# #.# #.# .#.", "P": "##. #.# ##. #.. #..", "Q": ".#. #.# #.# ##. .##",
    "R": "##. #.# ##. #.# #.#", "S": ".## #.. .#. ..# ##.", "T": "### .#. .#. .#. .#.",
    "U": "#.# #.# #.# #.# ###", "V": "#.# #.# #.# #.# .#.", "W": "#...# #...# #.#.# ##.## #...#",
    "X": "#.# #.# .#. #.# #.#", "Y": "#.# #.# .#. .#. .#.", "Z": "### ..# .#. #.. ###",
    " ": ".. .. .. .. ..", ".": ". . . . #", ",": ".. .. .. .# #.", ":": ". # . # .",
    "-": "... ... ### ... ...", "+": "... .#. ### .#. ...", "/": "..# ..# .#. #.. #..",
    "%": "#.# ..# .#. #.. #.#", "!": "# # # . #", "?": "##. ..# .#. ... .#.",
    "$": ".## ##. .#. .## ##.", "#": "#.# ### #.# ### #.#", "(": ".# #. #. #. .#",
    ")": "#. .# .# .# #.", "'": "# # . . .", "=": "... ### ... ### ...", '"': "#.# #.# ... ... ...",
    "&": ".#. #.# .#. #.# .##", "<": "..# .#. #.. .#. ..#", ">": "#.. .#. ..# .#. #..",
    "_": "... ... ... ... ###",
}
SMALL_FONT_H = 5


def _small_glyph_bits(ch):
    rows = _SMALL_FONT.get(ch.upper(), _SMALL_FONT["?"]).split()
    return np.array([[c == "#" for c in r] for r in rows], bool)


def _glyph_bits(ch):
    rows = _FONT.get(ch.upper(), _FONT["?"])
    return np.array([[(r >> (FONT_W - 1 - i)) & 1 for i in range(FONT_W)] for r in rows], bool)


def _glyph_cov(ch, x, y, ox, oy, scale):
    """Coverage of a glyph whose top-left is (ox, oy), each font pixel `scale` px square."""
    bits = _glyph_bits(ch)
    gx = np.floor((x - ox) / scale).astype(int)
    gy = np.floor((y - oy) / scale).astype(int)
    ok = (gx >= 0) & (gx < FONT_W) & (gy >= 0) & (gy < FONT_H)
    out = np.zeros(x.shape)
    out[ok] = bits[gy[ok], gx[ok]]
    return out


def text(s, scale=2, colour=(240, 240, 230), outline=(10, 10, 12), spacing=1):
    """Render a string with the built-in 5x7 pixel font (crisp, integer scale).
    Lowercase is drawn as uppercase. outline=None for no outline."""
    s = str(s)
    pad = 1 if outline else 0
    w = (len(s) * (FONT_W + spacing) - spacing + 2 * pad) * scale
    h = (FONT_H + 2 * pad) * scale
    mask = np.zeros((FONT_H + 2 * pad, len(s) * (FONT_W + spacing) - spacing + 2 * pad), bool)
    for i, ch in enumerate(s):
        x0 = pad + i * (FONT_W + spacing)
        mask[pad:pad + FONT_H, x0:x0 + FONT_W] |= _glyph_bits(ch)
    img = np.zeros(mask.shape + (4,), np.uint8)
    if outline:
        grown = mask.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                grown |= np.roll(np.roll(mask, dy, 0), dx, 1)
        img[grown] = tuple(outline) + (255,)
    img[mask] = tuple(colour) + (255,)
    img = np.repeat(np.repeat(img, scale, 0), scale, 1)
    assert img.shape[:2] == (h, w)
    return img


def font_sheet(scale=1, columns=16):
    """Every glyph on a grid (cell = 6x8 font pixels), plus a dict char -> (x, y, w, h)."""
    cw, ch = (FONT_W + 1) * scale, (FONT_H + 1) * scale
    rows = (len(FONT_CHARS) + columns - 1) // columns
    sheet = np.zeros((rows * ch, columns * cw, 4), np.uint8)
    index = {}
    for i, c in enumerate(FONT_CHARS):
        r, col = divmod(i, columns)
        g = text(c, scale, outline=None)
        sheet[r * ch:r * ch + g.shape[0], col * cw:col * cw + g.shape[1]] = g
        index[c] = (col * cw, r * ch, FONT_W * scale, FONT_H * scale)
    return sheet, index


# --------------------------------------------------------------------------- portraits and build icons

def _frame(img, th, x, y, size):
    d = sd_box(x, y, size / 2, size / 2, size / 2 - 0.5, size / 2 - 0.5, size / 14)
    inner = sd_box(x, y, size / 2, size / 2, size / 2 - 3.5, size / 2 - 3.5, size / 18)
    ring = _cov(d) * (1 - _cov(inner))
    shade = (1.3 - 0.6 * (y / size))[:, :, None]
    _over_rgb(img, np.clip(np.array(th["metal"], float) * shade, 0, 255), ring)
    _over(img, (10, 10, 12), _cov(np.abs(d + 0.5) - 0.5))
    _over(img, (10, 10, 12), _cov(np.abs(inner) - 0.6) * 0.8)
    return d, inner


def _focus(model, portrait):
    """Centre and radius to frame a model; portraits of soldiers zoom on head and chest."""
    from .render import bounding_sphere, model_arrays

    pos, _, _ = model_arrays(model)
    centre, radius = bounding_sphere(pos)
    kind = model.meta.get("kind") if hasattr(model, "meta") else None
    if portrait and kind == "soldier":
        pts = pos.reshape(-1, 3)
        top = pts[:, 1].max()
        height = top - pts[:, 1].min()
        centre = np.array([0.0, top - height * 0.22, 0.0])
        radius = height * 0.3
    elif portrait:
        radius *= 0.75  # vehicles: crop in a little, the frame can cut the ends
    return centre, radius


def portrait(model, atlas_image, size=96, th=None, azimuth=28.0, elevation=12.0, seed=0):
    """Unit portrait: the model rendered close up over a gradient backdrop, framed."""
    from .render import render

    th = th or theme()
    centre, radius = _focus(model, True)
    shot = render(model, atlas_image, size, azimuth=azimuth, elevation=elevation, centre=centre,
                  radius=radius * 0.95, outline=True)
    img = _new(size, size)
    x, y = _grid(size, size)
    back = np.array(th["primary"], float) * 0.35 + np.array(th["dark"], float) * 0.65
    vign = 1.3 - 0.9 * np.hypot((x - size / 2) / size, (y - size * 0.35) / size)[:, :, None]
    scan = 1 + 0.05 * (np.floor(y / 2) % 2 == 0)[:, :, None]  # faint display scanlines
    d = sd_box(x, y, size / 2, size / 2, size / 2 - 0.5, size / 2 - 0.5, size / 14)
    _over_rgb(img, np.clip(back * vign * scan + _noise(size, size, seed, 4)[:, :, None], 0, 255), _cov(d))
    shot_f = _float(shot)
    _over_rgb(img, shot_f[:, :, :3], shot_f[:, :, 3] * _cov(d + 3))
    _frame(img, th, x, y, size)
    return _done(img)


def build_icon(model, atlas_image, size=64, th=None, hotkey=None, emblem_img=None, state="normal",
               azimuth=35.0, elevation=28.0):
    """Build-menu / production icon: the model in 3/4 view on a button, with an
    optional hotkey letter (bottom right) and faction emblem (top left)."""
    from .render import render

    th = th or theme()
    kind_map = {"normal": "button", "hover": "button_hover", "pressed": "button_pressed", "disabled": "button_disabled"}
    base, _ = panel(size, size, th, kind_map[state], rivets=False)
    img = _float(base)
    centre, radius = _focus(model, False)
    shot = render(model, atlas_image, size, azimuth=azimuth, elevation=elevation, centre=centre,
                  radius=radius * 1.08, outline=True)
    sf = _float(shot)
    if state == "disabled":
        sf[:, :, :3] = sf[:, :, :3].mean(2, keepdims=True) * 0.7
    _over_rgb(img, sf[:, :, :3], sf[:, :, 3])
    if emblem_img is not None:
        e = max(10, size // 4)
        idx = (np.arange(e) * emblem_img.shape[0] / e).astype(int)
        small = _float(emblem_img[idx][:, idx])
        sub = img[2:2 + e, 2:2 + e]
        _over_rgb(sub, small[:, :, :3], small[:, :, 3])
    if hotkey:
        scale = max(1, size // 40)
        t = _float(text(str(hotkey)[:1], scale, colour=th["text"]))
        h, w = t.shape[:2]
        sub = img[size - h - 3:size - 3, size - w - 3:size - 3]
        _over_rgb(sub, t[:, :, :3], t[:, :, 3])
    return _done(img)


# --------------------------------------------------------------------------- convenience

def hud_kit(th=None, seed=0):
    """A dict name -> image of the common HUD pieces in one theme (no models needed)."""
    th = th or theme()
    kit = {}
    for kind in PANEL_KINDS:
        kit[f"panel_{kind}"], _ = panel(96, 48 if kind.startswith("button") else 96, th, kind, seed=seed)
    for kind in ("health", "shield", "progress", "ammo", "power"):
        kit[f"bar_{kind}_empty"], kit[f"bar_{kind}_full"] = bar_parts(64, 8, kind, 0, th)
    for style in ("ring", "brackets", "dashed", "target"):
        kit[f"select_{style}"] = selection_circle(64, (80, 230, 90), style)
        kit[f"select_{style}_iso"] = selection_circle(64, (80, 230, 90), style, squash=0.55)
    kit["select_enemy"] = selection_circle(64, th["bad"], "ring")
    for m in MARKERS:
        kit[f"marker_{m}"] = marker(m, th["primary"], 16)
    for c in CURSORS:
        kit[f"cursor_{c}"], _ = cursor(c)
    for r in RESOURCE_ICONS:
        kit[f"resource_{r}"] = resource_icon(r)
    for cmd in COMMAND_ICONS:
        kit[f"command_{cmd}"] = command_icon(cmd, 48, th)
    for r in range(1, 6):
        kit[f"rank_{r}"] = rank_insignia(r)
    return kit


def kit_preview(kit, cell=None, columns=10, background=(40, 44, 50)):
    """Everything in a kit on one image (each piece centred in a cell)."""
    cell = cell or max(max(v.shape[:2]) for v in kit.values()) + 8
    items = list(kit.values())
    rows = (len(items) + columns - 1) // columns
    out = np.zeros((rows * cell, columns * cell, 4), float)
    out[:, :, :3] = background
    out[:, :, 3] = 1
    for i, im in enumerate(items):
        r, c = divmod(i, columns)
        h, w = im.shape[:2]
        y0, x0 = r * cell + (cell - h) // 2, c * cell + (cell - w) // 2
        f = _float(im)
        _over_rgb(out[y0:y0 + h, x0:x0 + w], f[:, :, :3], f[:, :, 3])
    return _done(out)[:, :, :3].copy()


def save_kit(folder, th=None, seed=0, font_scale=2):
    """Write the HUD kit, ping frames, font sheet and a preview into `folder`.
    Returns the metadata (theme, 9-slice borders, cursor hotspots, font glyphs),
    which is also written as ui.json."""
    import json
    import os

    from . import pngio

    th = th or theme()
    os.makedirs(folder, exist_ok=True)
    kit = hud_kit(th, seed)
    for name, img in kit.items():
        pngio.write_png(os.path.join(folder, f"{name}.png"), img)
    meta = {"theme": th, "nine_slice": {}, "cursors": {}}
    for kind in PANEL_KINDS:
        _, border = panel(96, 48 if kind.startswith("button") else 96, th, kind, seed=seed)
        meta["nine_slice"][f"panel_{kind}"] = border
    for c in CURSORS:
        meta["cursors"][f"cursor_{c}"] = cursor(c)[1]
    for i, f in enumerate(ping()):
        pngio.write_png(os.path.join(folder, f"ping_{i}.png"), f)
    sheet, index = font_sheet(font_scale)
    pngio.write_png(os.path.join(folder, "font.png"), sheet)
    meta["font"] = {"glyphs": index, "advance": (FONT_W + 1) * font_scale, "line_height": (FONT_H + 1) * font_scale}
    pngio.write_png(os.path.join(folder, "preview.png"), kit_preview(kit, columns=12))
    with open(os.path.join(folder, "ui.json"), "w") as f:
        json.dump(meta, f, indent=1)
    meta["count"] = len(kit)
    return meta
