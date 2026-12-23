"""Bitmap fonts for game UI: one set of glyph designs drawn in several styles at any size.

Every glyph of printable ASCII (upper and lower case, digits, punctuation) is drawn once as
strokes on a small grid: x from 0 to 4 (6 for m and w), y down from the cap line (0) to the x-height (2), the
baseline (6) and the bottom of the descenders (8). A style turns the strokes into pixels:

    pixel       the grid itself, one block per point, lines stepped like hand-made pixel art
    pixel_bold  the same two blocks wide
    rounded     smooth strokes with round ends: friendly menus and speech bubbles
    square      straight chamfered strokes with square ends: machines, terminals, sci-fi HUDs
    serif       strokes thick going down and thin across, with small serifs: books, signs, scrolls
    slab        heavy square strokes with block serifs: posters, titles, scoreboards

    from procibattle import fonts
    f = fonts.font("rounded", size=24, outline=(20, 20, 24), outline_px=2)
    f.image                       # the glyph sheet (RGBA)
    f.glyphs["A"]                 # {"x", "y", "w", "h", "xoffset", "yoffset", "xadvance"}
    img = f.render("Score: 1200") # a string drawn with the font (RGBA)
    fonts.save(f, "out", "menu")  # menu.png, menu.fnt (BMFont text) and menu.json

`size` is the height of a capital in pixels. `weight` thickens or thins the strokes, `italic`
leans them (0.2 is a usual slant), `gradient` shades the fill from its top colour to its bottom
one, and `shadow` drops a copy below and to the right. Fonts are white by default so a game can
tint them; give `colour` to bake one in.

The BMFont .fnt is read by libGDX, Godot, Unity (with a loader), Phaser, MonoGame, raylib and
most other engines. These are typefaces for a game's own UI; the textures elsewhere in
procibattle keep to the lettering rules (see `lettering`).
"""

import json
import math
import os

import numpy as np

# --------------------------------------------------------------------------- the glyphs
# Strokes separated by "|"; each is points "x,y" joined by lines; a stroke starting "~" is a curve
# (smoothed in the vector styles); a stroke of one point is a dot.

GLYPHS = {
    "A": "0,6 0,1 1,0 3,0 4,1 4,6|0,3 4,3",
    "B": "0,0 0,6 3,6 4,5 4,4 3,3 0,3|0,0 3,0 4,1 4,2 3,3",
    "C": "~4,1 3,0 1,0 0,1 0,5 1,6 3,6 4,5",
    "D": "0,0 0,6 3,6 4,5 4,1 3,0 0,0",
    "E": "4,0 0,0 0,6 4,6|0,3 3,3",
    "F": "4,0 0,0 0,6|0,3 3,3",
    "G": "~4,1 3,0 1,0 0,1 0,5 1,6 3,6 4,5 4,3|4,3 2,3",
    "H": "0,0 0,6|4,0 4,6|0,3 4,3",
    "I": "0,0 2,0|1,0 1,6|0,6 2,6",
    "J": "1,0 4,0|~3,0 3,5 2,6 1,6 0,5",
    "K": "0,0 0,6|4,0 0,4|1,3 4,6",
    "L": "0,0 0,6 4,6",
    "M": "0,6 0,0 3,3 6,0 6,6",
    "N": "0,6 0,0 4,6 4,0",
    "O": "~1,0 3,0 4,1 4,5 3,6 1,6 0,5 0,1 1,0",
    "P": "0,6 0,0 3,0 4,1 4,2 3,3 0,3",
    "Q": "~1,0 3,0 4,1 4,5 3,6 1,6 0,5 0,1 1,0|2,4 4,6",
    "R": "0,6 0,0 3,0 4,1 4,2 3,3 0,3|2,3 4,6",
    "S": "~4,1 3,0 1,0 0,1 0,2 1,3 3,3 4,4 4,5 3,6 1,6 0,5",
    "T": "0,0 4,0|2,0 2,6",
    "U": "~0,0 0,5 1,6 3,6 4,5 4,0",
    "V": "0,0 0,2 2,6 4,2 4,0",
    "W": "0,0 0,6 3,3 6,6 6,0",
    "X": "0,0 0,1 4,5 4,6|4,0 4,1 0,5 0,6",
    "Y": "0,0 0,1 2,3 4,1 4,0|2,3 2,6",
    "Z": "0,0 4,0 4,1 0,5 0,6 4,6",
    "a": "1,2 3,2 4,3 4,6|~4,4 1,4 0,5 1,6 3,6 4,5",
    "b": "0,0 0,6|~0,3 1,2 3,2 4,3 4,5 3,6 1,6 0,5",
    "c": "~4,2 1,2 0,3 0,5 1,6 4,6",
    "d": "4,0 4,6|~4,3 3,2 1,2 0,3 0,5 1,6 3,6 4,5",
    "e": "~0,4 4,4 4,3 3,2 1,2 0,3 0,5 1,6 4,6",
    "f": "~4,0 3,0 2,1 2,6|1,2 3,2",
    "g": "~4,4 3,5 1,5 0,4 0,3 1,2 3,2 4,3|~4,2 4,7 3,8 1,8 0,7",
    "h": "0,0 0,6|~0,3 1,2 3,2 4,3 4,6",
    "i": "0,2 1,2 1,6|1,0",
    "j": "~2,2 2,7 1,8 0,8|2,0",
    "k": "0,0 0,6|3,2 0,5|1,4 3,6",
    "l": "0,0 1,0|~1,0 1,5 2,6",
    "m": "0,6 0,2|~0,3 1,2 2,2 3,3 3,6|~3,3 4,2 5,2 6,3 6,6",
    "n": "0,6 0,2|~0,3 1,2 3,2 4,3 4,6",
    "o": "~1,2 3,2 4,3 4,5 3,6 1,6 0,5 0,3 1,2",
    "p": "0,2 0,8|~0,3 1,2 3,2 4,3 4,5 3,6 1,6 0,5",
    "q": "4,2 4,8|~4,3 3,2 1,2 0,3 0,5 1,6 3,6 4,5",
    "r": "0,2 0,6|~0,3 1,2 3,2",
    "s": "~4,2 1,2 0,3 1,4 3,4 4,5 3,6 0,6",
    "t": "~1,0 1,5 2,6 3,6|0,2 3,2",
    "u": "~0,2 0,5 1,6 3,6 4,5|4,2 4,6",
    "v": "0,2 0,3 2,6 4,3 4,2",
    "w": "~0,2 0,5 1,6 2,6 3,5 4,6 5,6 6,5 6,2|3,3 3,5",
    "x": "0,2 4,6|4,2 0,6",
    "y": "~0,2 0,4 1,5 4,5|~4,2 4,7 3,8 0,8",
    "z": "0,2 4,2 0,6 4,6",
    "0": "~1,0 3,0 4,1 4,5 3,6 1,6 0,5 0,1 1,0|1,4 3,2",
    "1": "0,1 1,0 1,6|0,6 2,6",
    "2": "~0,1 1,0 3,0 4,1 4,2 0,6|0,6 4,6",
    "3": "~0,1 1,0 3,0 4,1 4,2 3,3 4,4 4,5 3,6 1,6 0,5|1,3 3,3",
    "4": "3,6 3,0 0,4 4,4",
    "5": "4,0 0,0 0,2 3,2 4,3 4,5 3,6 0,6",
    "6": "~3,0 1,0 0,1 0,5 1,6 3,6 4,5 4,4 3,3 0,3",
    "7": "0,0 4,0 4,1 2,3 2,6",
    "8": "~1,0 3,0 4,1 4,2 3,3 1,3 0,2 0,1 1,0|~1,3 3,3 4,4 4,5 3,6 1,6 0,5 0,4 1,3",
    "9": "~4,3 1,3 0,2 0,1 1,0 3,0 4,1 4,5 3,6 1,6",
    "!": "0,0 0,4|0,6",
    '"': "0,0 0,1|2,0 2,1",
    "#": "1,1 1,5|3,1 3,5|0,2 4,2|0,4 4,4",
    "$": "~4,1 1,1 0,2 1,3 3,3 4,4 3,5 0,5|2,0 2,6",
    "%": "0,0 1,0 1,1 0,1 0,0|4,0 0,6|3,5 4,5 4,6 3,6 3,5",
    "&": "~4,6 1,2 1,1 2,0 3,1 3,2 0,4 0,5 1,6 2,6 4,4",
    "'": "0,0 0,2",
    "(": "~2,0 1,1 1,5 2,6",
    ")": "~0,0 1,1 1,5 0,6",
    "*": "2,1 2,5|0,2 4,4|4,2 0,4",
    "+": "2,1 2,5|0,3 4,3",
    ",": "1,5 1,6 0,7",
    "-": "0,3 3,3",
    ".": "0,6",
    "/": "4,0 0,6",
    ":": "0,3|0,6",
    ";": "1,3|1,5 1,6 0,7",
    "<": "3,1 0,3 3,5",
    "=": "0,2 4,2|0,4 4,4",
    ">": "0,1 3,3 0,5",
    "?": "~0,1 1,0 3,0 4,1 4,2 3,3 2,3 2,4|2,6",
    "@": "~3,4 3,2 1,2 1,4 3,4 4,3 4,1 3,0 1,0 0,1 0,5 1,6 4,6",
    "[": "2,0 0,0 0,6 2,6",
    "\\": "0,0 4,6",
    "]": "0,0 2,0 2,6 0,6",
    "^": "0,2 2,0 4,2",
    "_": "0,7 4,7",
    "`": "0,0 1,1",
    "{": "~2,0 1,1 1,2 0,3 1,4 1,5 2,6",
    "|": "0,0 0,7",
    "}": "~0,0 1,1 1,2 2,3 1,4 1,5 0,6",
    "~": "~0,3 1,2 2,3 3,4 4,3",
}
ASCII = "".join(chr(c) for c in range(32, 127))
SPACE = 3          # the space's advance, in grid units
CAP, XH, BASE, DESC = 0, 2, 6, 8
STYLES = ["pixel", "pixel_bold", "rounded", "square", "serif", "slab"]
_VECTOR = {  # pen radius (grid units), smooth curves, square ends, serifs, thick/thin contrast
    "rounded": dict(pen=0.48, smooth=True, square=False, serif=0.0, contrast=1.0),
    "square": dict(pen=0.42, smooth=False, square=True, serif=0.0, contrast=1.0),
    "serif": dict(pen=0.36, smooth=True, square=False, serif=0.65, contrast=0.5),
    "slab": dict(pen=0.55, smooth=False, square=True, serif=0.75, contrast=1.0),
}


def strokes(ch):
    """The glyph's strokes: a list of (points [(x, y)], curved). Unknown characters are "?"."""
    if ch == " ":
        return []
    spec = GLYPHS.get(ch, GLYPHS["?"])
    out = []
    for part in spec.split("|"):
        curved = part.startswith("~")
        pts = [tuple(float(v) for v in p.split(",")) for p in part.lstrip("~").split()]
        out.append((pts, curved))
    return out


def _span(ch):
    """The glyph's ink from left to right, in grid units."""
    xs = [x for pts, _ in strokes(ch) for x, _y in pts]
    return (min(xs), max(xs)) if xs else (0.0, SPACE - 1.0)


def _chaikin(pts, rounds=2):
    closed = len(pts) > 2 and pts[0] == pts[-1]
    for _ in range(rounds):
        out = [] if closed else [pts[0]]
        for a, b in zip(pts, pts[1:]):
            out += [(0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]),
                    (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1])]
        if closed:
            out.append(out[0])
        else:
            out.append(pts[-1])
        pts = out
    return pts


# --------------------------------------------------------------------------- drawing one glyph

def _bresenham(a, b):
    (x0, y0), (x1, y1) = (int(round(a[0])), int(round(a[1]))), (int(round(b[0])), int(round(b[1])))
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err, out = dx + dy, []
    while True:
        out.append((x0, y0))
        if (x0, y0) == (x1, y1):
            return out
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def _pixel_mask(ch, bold):
    """The glyph on its grid: a bool array of 9 rows, one column per unit of ink (+1 when bold)."""
    lo, hi = _span(ch)
    w = int(hi - lo) + 1 + (1 if bold else 0)
    mask = np.zeros((DESC + 1, w), bool)
    for pts, _ in strokes(ch):
        cells = [(int(pts[0][0]), int(pts[0][1]))] if len(pts) == 1 else \
            [c for a, b in zip(pts, pts[1:]) for c in _bresenham(a, b)]
        for x, y in cells:
            mask[y, x - int(lo)] = True
    if bold:
        mask[:, 1:] |= mask[:, :-1].copy()
    return mask


def _seg_dist(px, py, a, b):
    ax, ay = a
    bx, by = b
    vx, vy = bx - ax, by - ay
    ll = vx * vx + vy * vy
    t = np.clip(((px - ax) * vx + (py - ay) * vy) / ll, 0.0, 1.0) if ll > 1e-12 else np.zeros_like(px)
    return np.hypot(px - ax - t * vx, py - ay - t * vy)


def _box_dist(px, py, a, b, r):
    """Distance outside a square-ended bar of half width r from a to b (its ends reach r past them)."""
    ax, ay = a
    bx, by = b
    vx, vy = bx - ax, by - ay
    ln = math.hypot(vx, vy)
    ux, uy = (vx / ln, vy / ln) if ln > 1e-9 else (1.0, 0.0)
    cx, cy = (ax + bx) / 2, (ay + by) / 2
    lx = np.abs((px - cx) * ux + (py - cy) * uy) - (ln / 2 + r)
    ly = np.abs(-(px - cx) * uy + (py - cy) * ux) - r
    return np.hypot(np.maximum(lx, 0), np.maximum(ly, 0)) + np.minimum(np.maximum(lx, ly), 0)


def _segments(ch, st):
    """The pen's path for a vector style: (a, b, pen scale) in grid units, with serifs added."""
    segs = []
    for pts, curved in strokes(ch):
        if curved and st["smooth"]:
            pts = _chaikin(pts)
        if len(pts) == 1:
            segs.append((pts[0], pts[0], 1.15))
            continue
        for a, b in zip(pts, pts[1:]):
            ln = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
            down = abs(b[1] - a[1]) / ln  # thick going down, thin going across
            segs.append((a, b, st["contrast"] + (1 - st["contrast"]) * down))
        if st["serif"] and not curved:
            for end, nxt in ((pts[0], pts[1]), (pts[-1], pts[-2])):
                upright = abs(nxt[0] - end[0]) < 1e-6 and abs(nxt[1] - end[1]) > 1e-6
                if upright and end[1] in (CAP, XH, BASE, DESC):
                    s = st["serif"]
                    segs.append(((end[0] - s, end[1]), (end[0] + s, end[1]), st["contrast"]))
    return segs


def _vector_dist(ch, st, xs, ys, pen):
    d = np.full(xs.shape, 1e9)
    for a, b, k in _segments(ch, st):
        r = pen * k
        dd = _box_dist(xs, ys, a, b, r) if st["square"] else _seg_dist(xs, ys, a, b) - r
        d = np.minimum(d, dd)
    return d


# --------------------------------------------------------------------------- a font

class Font:
    """A rendered font: `image` (the glyph sheet, RGBA), `glyphs` (char -> placement and metrics),
    `line_height` and `base` (pixels from a line's top to its baseline), and how it was made."""

    def __init__(self, image, glyphs, line_height, base, params):
        self.image, self.glyphs, self.line_height, self.base, self.params = image, glyphs, line_height, base, params
        self._cells = {}

    def cell(self, ch):
        g = self.glyphs.get(ch) or self.glyphs["?"]
        return self.image[g["y"]:g["y"] + g["h"], g["x"]:g["x"] + g["w"]], g

    def measure(self, s):
        """(width, height) in pixels of `s` drawn with this font (lines split at newlines)."""
        lines = str(s).split("\n")
        w = 0
        for line in lines:
            x, right = 0, 0
            for ch in line:
                _, g = self.cell(ch)
                right = max(right, x + g["xoffset"] + g["w"])
                x += g["xadvance"]
            w = max(w, x, right)
        return w, self.line_height * len(lines)

    def render(self, s, colour=None):
        """`s` drawn with the font as an RGBA image; `colour` tints a white font."""
        w, h = self.measure(s)
        out = np.zeros((h, max(w, 1), 4), np.float32)
        for row, line in enumerate(str(s).split("\n")):
            x = 0
            for ch in line:
                img, g = self.cell(ch)
                x0, y0 = x + g["xoffset"], row * self.line_height + g["yoffset"]
                src = img.astype(np.float32) / 255.0
                x1, y1 = min(x0 + g["w"], out.shape[1]), min(y0 + g["h"], out.shape[0])
                sx0, sy0 = max(0, -x0), max(0, -y0)
                if x1 > max(x0, 0) and y1 > max(y0, 0):
                    s_ = src[sy0:sy0 + y1 - max(y0, 0), sx0:sx0 + x1 - max(x0, 0)]
                    d_ = out[max(y0, 0):y1, max(x0, 0):x1]
                    a = s_[..., 3:4]
                    d_[..., :3] = s_[..., :3] * a + d_[..., :3] * (1 - a)
                    d_[..., 3:4] = a + d_[..., 3:4] * (1 - a)
                x += g["xadvance"]
        if colour is not None:
            out[..., :3] *= np.array(colour, np.float32) / 255.0
        return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)

    def to_bmfont(self, name="font", file=None):
        """The font as BMFont text (.fnt), naming the sheet `file` (default name + ".png")."""
        p = self.params
        lines = [f'info face="{name}" size={p["size"]} bold={int(p["style"] in ("pixel_bold", "slab"))} '
                 f'italic={int(bool(p["italic"]))} charset="" unicode=1 stretchH=100 '
                 f'smooth={int(not p["style"].startswith("pixel"))} aa=1 padding=0,0,0,0 spacing=1,1',
                 f"common lineHeight={self.line_height} base={self.base} scaleW={self.image.shape[1]} "
                 f"scaleH={self.image.shape[0]} pages=1 packed=0",
                 f'page id=0 file="{file or name + ".png"}"', f"chars count={len(self.glyphs)}"]
        for ch, g in self.glyphs.items():
            lines.append(f"char id={ord(ch)} x={g['x']} y={g['y']} width={g['w']} height={g['h']} "
                         f"xoffset={g['xoffset']} yoffset={g['yoffset']} xadvance={g['xadvance']} page=0 chnl=15")
        return "\n".join(lines) + "\n"

    def to_json(self, name="font"):
        return {"name": name, "params": self.params, "line_height": self.line_height, "base": self.base,
                "width": int(self.image.shape[1]), "height": int(self.image.shape[0]),
                "glyphs": {ch: dict(g) for ch, g in self.glyphs.items()}}


def _shade(cov, colour, gradient, top, bottom):
    """RGB for a fill: one colour, or `gradient` (top colour, bottom colour) down the cap height."""
    h, w = cov.shape
    if gradient:
        t = np.clip((np.arange(h, dtype=np.float32) - top) / max(bottom - top, 1.0), 0, 1)[:, None, None]
        c0, c1 = np.array(gradient[0], np.float32), np.array(gradient[1], np.float32)
        return np.broadcast_to(c0 * (1 - t) + c1 * t, (h, w, 3))
    return np.broadcast_to(np.array(colour, np.float32), (h, w, 3))


def _compose(fill, edge, shadow_cov, colour, gradient, outline, shadow, top, bottom):
    """Layer the shadow, the outline and the fill into RGBA uint8."""
    h, w = fill.shape
    rgb = np.zeros((h, w, 3), np.float32)
    a = np.zeros((h, w), np.float32)
    for cov, col in ((shadow_cov, shadow), (edge, outline)):
        if cov is not None and col is not None:
            rgb = np.array(col, np.float32) * cov[..., None] + rgb * (1 - cov[..., None])
            a = cov + a * (1 - cov)
    fc = _shade(fill, colour, gradient, top, bottom)
    rgb = fc * fill[..., None] + rgb * (1 - fill[..., None])
    a = fill + a * (1 - fill)
    rgb = np.where(a[..., None] > 1e-6, rgb, 0)
    return np.dstack([np.clip(rgb, 0, 255), np.clip(a * 255, 0, 255)]).astype(np.uint8)


def _shift(cov, dx, dy):
    out = np.zeros_like(cov)
    h, w = cov.shape
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = cov[max(-dy, 0):h - max(dy, 0),
                                                                     max(-dx, 0):w - max(dx, 0)]
    return out


def _dilate(mask, n):
    out = mask.copy()
    for _ in range(n):
        g = out.copy()
        g[1:] |= out[:-1]
        g[:-1] |= out[1:]
        g[:, 1:] |= out[:, :-1]
        g[:, :-1] |= out[:, 1:]
        out = g
    return out


def glyph(ch, style="rounded", size=24, weight=1.0, italic=0.0, colour=(255, 255, 255), outline=None,
          outline_px=1, shadow=None, shadow_px=(1, 1), gradient=None):
    """One character drawn alone: (RGBA image, metrics without the sheet position)."""
    if style not in STYLES:
        raise ValueError(f"unknown font style {style!r}: one of {STYLES}")
    o = outline_px if outline is not None else 0
    sx, sy = (shadow_px if shadow is not None else (0, 0))
    lo, hi = _span(ch)
    if style.startswith("pixel"):
        k = max(1, int(round(size / 7.0)))
        mask = _pixel_mask(ch, style == "pixel_bold") if ch != " " else np.zeros((DESC + 1, SPACE), bool)
        lean = [int(round(italic * (BASE - r))) for r in range(DESC + 1)]
        shift = max(0, max(lean)) + max(0, -min(lean))
        grid = np.zeros((DESC + 1, mask.shape[1] + shift), bool)
        for r in range(DESC + 1):
            c0 = lean[r] + max(0, -min(lean))
            grid[r, c0:c0 + mask.shape[1]] = mask[r]
        big = np.repeat(np.repeat(grid, k, 0), k, 1)
        pad_l, pad_t = o, o
        pad_r, pad_b = o + max(sx, 0), o + max(sy, 0)
        canvas = np.zeros((big.shape[0] + pad_t + pad_b, big.shape[1] + pad_l + pad_r), bool)
        canvas[pad_t:pad_t + big.shape[0], pad_l:pad_l + big.shape[1]] = big
        fill = canvas.astype(np.float32)
        edge = _dilate(canvas, o).astype(np.float32) if o else None
        silhouette = edge if edge is not None else fill
        shad = _shift(silhouette, sx, sy) if shadow is not None else None
        img = _compose(fill, edge, shad, colour, gradient, outline, shadow, pad_t, pad_t + (BASE + 1) * k)
        advance = (mask.shape[1] + 1) * k if ch != " " else SPACE * k
        return img, {"xoffset": -pad_l, "yoffset": 0, "xadvance": advance,
                     "base": pad_t + (BASE + 1) * k, "line_height": pad_t + (DESC + 1) * k + pad_b + k}
    st = dict(_VECTOR[style])
    unit = size / (BASE + 2 * st["pen"] * weight)  # a capital, pen included, is `size` px tall
    pen = st["pen"] * weight
    reach = pen + (st["serif"] if st["serif"] else 0.0)
    lean = italic * (BASE + pen)  # how far the top leans right, in units
    m = 1.0  # a pixel of room for the antialiasing
    left = (lo - reach) * unit - m - o - max(-sx, 0)
    right = (hi + reach + max(lean, 0)) * unit + m + o + max(sx, 0)
    top = (CAP - pen) * unit - m - o
    bottom = (DESC + pen) * unit + m + o + max(sy, 0)
    x0, y0 = math.floor(left), math.floor(top)
    w, h = int(math.ceil(right) - x0), int(math.ceil(bottom) - y0)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    gx = (xs + 0.5 + x0) / unit
    gy = (ys + 0.5 + y0) / unit
    gx = gx - italic * (BASE - gy)  # undo the lean to look the point up on the upright glyph
    if ch == " ":
        d = np.full(gx.shape, 1e9, np.float32)
    else:
        d = _vector_dist(ch, st, gx, gy, pen) * unit
    fill = np.clip(0.5 - d, 0, 1).astype(np.float32)
    edge = np.clip(0.5 - (d - o), 0, 1).astype(np.float32) if o else None
    silhouette = edge if edge is not None else fill
    shad = _shift(silhouette, sx, sy) if shadow is not None else None
    img = _compose(fill, edge, shad, colour, gradient, outline, shadow, -y0 + (CAP - pen) * unit,
                   -y0 + (BASE + pen) * unit)
    gap = max(1, int(round(unit * 0.9)))
    advance = int(round((hi - lo) * unit + 2 * pen * unit)) + gap if ch != " " else int(round(SPACE * unit))
    return img, {"xoffset": int(x0 - (lo - pen) * unit), "yoffset": 0, "xadvance": advance,
                 "base": int(round(-y0 + BASE * unit + pen * unit)), "line_height": h + gap}


def font(style="rounded", size=24, weight=1.0, italic=0.0, colour=(255, 255, 255), outline=None, outline_px=1,
         shadow=None, shadow_px=(1, 1), gradient=None, chars=ASCII):
    """Every character of `chars` drawn in `style` and packed on one sheet (see the module docstring)."""
    params = dict(style=style, size=size, weight=weight, italic=italic, colour=list(colour),
                  outline=list(outline) if outline is not None else None, outline_px=outline_px,
                  shadow=list(shadow) if shadow is not None else None, shadow_px=list(shadow_px),
                  gradient=[list(c) for c in gradient] if gradient else None)
    chars = "".join(dict.fromkeys(chars + "?"))  # "?" stands in for anything missing
    cells = {ch: glyph(ch, style, size, weight, italic, colour, outline, outline_px, shadow, shadow_px, gradient)
             for ch in chars}
    line_height = max(g["line_height"] for _, g in cells.values())
    base = max(g["base"] for _, g in cells.values())
    width = 64
    area = sum((img.shape[0] + 1) * (img.shape[1] + 1) for img, _ in cells.values())
    while width * width < area * 1.3:
        width *= 2
    while True:  # shelves, left to right and down; widen until the sheet is no taller than wide
        x = y = shelf = 0
        places = {}
        for ch, (img, g) in cells.items():
            h, w = img.shape[:2]
            if x + w > width:
                x, y, shelf = 0, y + shelf + 1, 0
            places[ch] = (x, y)
            x += w + 1
            shelf = max(shelf, h)
        height = y + shelf
        if height <= width:
            break
        width *= 2
    sheet = np.zeros((height, width, 4), np.uint8)
    glyphs = {}
    for ch, (img, g) in cells.items():
        px, py = places[ch]
        h, w = img.shape[:2]
        sheet[py:py + h, px:px + w] = img
        glyphs[ch] = {"x": px, "y": py, "w": w, "h": h, "xoffset": g["xoffset"],
                      "yoffset": g["yoffset"] + base - g["base"], "xadvance": g["xadvance"]}
    return Font(sheet, glyphs, line_height, base, params)


def save(f, out, name):
    """Write `name`.png (the sheet), `name`.fnt (BMFont text) and `name`.json into `out`; the paths."""
    from . import pngio
    os.makedirs(out, exist_ok=True)
    paths = [os.path.join(out, name + ext) for ext in (".png", ".fnt", ".json")]
    pngio.write_png(paths[0], f.image)
    with open(paths[1], "w") as fh:
        fh.write(f.to_bmfont(name))
    with open(paths[2], "w") as fh:
        json.dump(f.to_json(name), fh, indent=1)
    return paths


PRESETS = {  # ready-made looks: style and options
    "menu": dict(style="rounded", size=24, outline=(24, 22, 30), outline_px=2),
    "hud": dict(style="square", size=16, outline=(10, 12, 14), outline_px=1),
    "retro": dict(style="pixel", size=14, shadow=(20, 20, 28), shadow_px=(2, 2)),
    "retro_bold": dict(style="pixel_bold", size=21, outline=(16, 16, 20), outline_px=3),
    "storybook": dict(style="serif", size=22, colour=(60, 40, 26)),
    "title": dict(style="slab", size=48, gradient=((255, 226, 120), (214, 110, 30)), outline=(40, 18, 8),
                  outline_px=3, shadow=(0, 0, 0), shadow_px=(3, 4)),
    "score": dict(style="slab", size=32, italic=0.18, outline=(12, 12, 16), outline_px=2),
    "terminal": dict(style="square", size=14, colour=(120, 255, 150)),
}


def preset(name, **overrides):
    """A ready-made font (PRESETS), with any option changed."""
    return font(**dict(PRESETS[name], **overrides))
