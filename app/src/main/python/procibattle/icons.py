"""Icon sets for game UI: items, stats, map markers and menu buttons, in four styles at any size.

Each icon is drawn once from signed-distance shapes on a unit square, in coloured layers with
optional detail lines, so it is crisp at 16 px and at 256:

    flat     the layers in their colours, lit from the top, inside a dark outline
    outline  a single-colour line drawing of the silhouette and its details (tint it)
    glyph    a white silhouette with the details cut out (tint it)
    badge    the glyph on a round badge in its set's colour

    from procibattle import icons
    icons.SETS["items"]                     # ["sword", "shield", "bow", ...]
    img = icons.icon("potion", 64, "flat")  # RGBA uint8
    sheet, index = icons.sheet("menu", 32, "outline")   # index: name -> [x, y, w, h]
    icons.save("out", sizes=(16, 32, 64))   # a sheet and JSON per set, size and style

The pictures are generic shapes, with no letters, logos or real insignia. The status effects,
waypoints, crosshairs and key prompts of a HUD are in `hud`; resource and command icons for an
RTS are in `ui`; work resources, tools and skills are in `workicons`.
"""

import json
import math
import os

import numpy as np

# --------------------------------------------------------------------------- shapes (unit square, y down)


def C(X, Y, cx, cy, r):
    return np.hypot(X - cx, Y - cy) - r


def B(X, Y, cx, cy, hw, hh, r=0.0):
    qx, qy = np.abs(X - cx) - hw + r, np.abs(Y - cy) - hh + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def S(X, Y, ax, ay, bx, by, w):
    """A capsule: the segment a-b, `w` either side."""
    vx, vy = bx - ax, by - ay
    t = np.clip(((X - ax) * vx + (Y - ay) * vy) / max(vx * vx + vy * vy, 1e-12), 0, 1)
    return np.hypot(X - ax - t * vx, Y - ay - t * vy) - w


def P(X, Y, pts):
    """A polygon (either winding)."""
    d = np.full(X.shape, 1e9)
    inside = np.zeros(X.shape, bool)
    n = len(pts)
    for i in range(n):
        (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
        vx, vy = bx - ax, by - ay
        t = np.clip(((X - ax) * vx + (Y - ay) * vy) / max(vx * vx + vy * vy, 1e-12), 0, 1)
        d = np.minimum(d, np.hypot(X - ax - t * vx, Y - ay - t * vy))
        cross = ((ay > Y) != (by > Y)) & (X < (bx - ax) * (Y - ay) / (by - ay + 1e-12) + ax)
        inside ^= cross
    return np.where(inside, -d, d)


def L(X, Y, pts, w):
    """A polyline of capsules."""
    return U(*[S(X, Y, *a, *b, w) for a, b in zip(pts, pts[1:])])


def ring(d, w):
    return np.abs(d) - w


def U(*ds):
    out = ds[0]
    for d in ds[1:]:
        out = np.minimum(out, d)
    return out


def SUB(a, *bs):
    for b in bs:
        a = np.maximum(a, -b)
    return a


def I(*ds):  # noqa: E743 (intersection)
    out = ds[0]
    for d in ds[1:]:
        out = np.maximum(out, d)
    return out


def rot(X, Y, cx, cy, deg):
    """The grid turned by `deg` about (cx, cy), to draw a shape turned the other way."""
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    dx, dy = X - cx, Y - cy
    return cx + c * dx + s * dy, cy - s * dx + c * dy


def arc(X, Y, cx, cy, r, w, a0, a1):
    """Part of a ring from angle a0 to a1 (degrees, 0 = right, clockwise on screen since y is down)."""
    ang = (np.degrees(np.arctan2(Y - cy, X - cx)) - a0) % 360
    span = (a1 - a0) % 360 or 360
    body = ring(C(X, Y, cx, cy, r), w)
    ends = []
    for a in (a0, a1):
        ex, ey = cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))
        ends.append(C(X, Y, ex, ey, w))
    return np.where(ang <= span, body, U(*ends))


def star(X, Y, cx, cy, ro, ri, n=5, turn=-90):
    pts = []
    for k in range(2 * n):
        a = math.radians(turn + 180 * k / n)
        r = ro if k % 2 == 0 else ri
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return P(X, Y, pts)


def heart(X, Y, cx, cy, s):
    return U(C(X, Y, cx - 0.5 * s, cy - 0.15 * s, 0.55 * s), C(X, Y, cx + 0.5 * s, cy - 0.15 * s, 0.55 * s),
             P(X, Y, [(cx - 1.02 * s, cy + 0.05 * s), (cx + 1.02 * s, cy + 0.05 * s), (cx, cy + 1.15 * s)]))


def gear(X, Y, cx, cy, r, teeth=8, hole=0.4):
    a = np.arctan2(Y - cy, X - cx)
    rr = r * (0.82 + 0.18 * (np.cos(a * teeth) > 0.1))
    return SUB(np.hypot(X - cx, Y - cy) - rr, C(X, Y, cx, cy, r * hole))


# --------------------------------------------------------------------------- the icons
# Each: f(X, Y) -> (layers [(sdf, rgb)], detail sdf or None). Layers paint in order.

STEEL, GOLD, WOOD, LEATHER = (196, 202, 214), (236, 190, 60), (158, 108, 60), (140, 90, 52)
RED, GREEN, BLUE, PURPLE = (214, 64, 58), (88, 180, 80), (70, 126, 214), (150, 96, 210)
CREAM, GREY, DARKG, TEAL = (240, 228, 196), (150, 154, 162), (90, 94, 102), (60, 180, 180)


def _sword(X, Y):
    blade = P(X, Y, [(0.33, 0.6), (0.4, 0.67), (0.86, 0.21), (0.88, 0.12), (0.79, 0.14)])
    guard = S(X, Y, 0.2, 0.55, 0.45, 0.8, 0.045)
    grip = S(X, Y, 0.3, 0.7, 0.17, 0.83, 0.04)
    return [(blade, STEEL), (grip, LEATHER), (guard, GOLD), (C(X, Y, 0.14, 0.86, 0.065), GOLD)], \
        S(X, Y, 0.42, 0.58, 0.78, 0.22, 0.008)


def _shield(X, Y):
    outer = P(X, Y, [(0.18, 0.14), (0.82, 0.14), (0.82, 0.48), (0.5, 0.9), (0.18, 0.48)]) - 0.03
    inner = P(X, Y, [(0.25, 0.21), (0.75, 0.21), (0.75, 0.46), (0.5, 0.8), (0.25, 0.46)])
    return [(outer, GREY), (inner, BLUE), (C(X, Y, 0.5, 0.42, 0.08), GOLD)], ring(C(X, Y, 0.5, 0.42, 0.08), 0.008)


def _bow(X, Y):
    limb = arc(X, Y, 0.12, 0.5, 0.44, 0.045, -62, 62)
    string = S(X, Y, 0.327, 0.11, 0.327, 0.89, 0.012)
    shaft = S(X, Y, 0.18, 0.5, 0.82, 0.5, 0.025)
    tip = P(X, Y, [(0.9, 0.5), (0.78, 0.43), (0.78, 0.57)])
    fletch = P(X, Y, [(0.16, 0.5), (0.26, 0.41), (0.3, 0.41), (0.22, 0.5), (0.3, 0.59), (0.26, 0.59)])
    return [(string, CREAM), (limb, WOOD), (shaft, WOOD), (tip, STEEL), (fletch, RED)], None


def _staff(X, Y):
    shaft = S(X, Y, 0.26, 0.9, 0.62, 0.32, 0.035)
    claws = L(X, Y, [(0.56, 0.34), (0.54, 0.22), (0.6, 0.12)], 0.025)
    orb = C(X, Y, 0.68, 0.22, 0.11)
    return [(shaft, WOOD), (claws, WOOD), (orb, PURPLE)], ring(C(X, Y, 0.65, 0.19, 0.04), 0.01)


def _potion(X, Y):
    flask = U(C(X, Y, 0.5, 0.62, 0.26), B(X, Y, 0.5, 0.3, 0.08, 0.14))
    liquid = I(C(X, Y, 0.5, 0.62, 0.21), Y - 0.55)
    cork = B(X, Y, 0.5, 0.15, 0.1, 0.06, 0.02)
    return [(flask, (200, 224, 236)), (liquid, RED), (cork, WOOD)], S(X, Y, 0.36, 0.56, 0.4, 0.5, 0.015)


def _scroll(X, Y):
    paper = B(X, Y, 0.5, 0.5, 0.26, 0.3, 0.02)
    rolls = U(S(X, Y, 0.2, 0.2, 0.8, 0.2, 0.06), S(X, Y, 0.2, 0.8, 0.8, 0.8, 0.06))
    lines = U(*[S(X, Y, 0.34, y, 0.66 - 0.06 * (i % 2), y, 0.012) for i, y in enumerate((0.38, 0.47, 0.56, 0.65))])
    return [(paper, CREAM), (rolls, (214, 196, 150))], lines


def _key(X, Y):
    bow = SUB(C(X, Y, 0.3, 0.32, 0.17), C(X, Y, 0.3, 0.32, 0.07))
    shank = S(X, Y, 0.42, 0.44, 0.8, 0.82, 0.045)
    bits = U(S(X, Y, 0.66, 0.68, 0.74, 0.6, 0.035), S(X, Y, 0.74, 0.76, 0.82, 0.68, 0.035))
    return [(U(bow, shank, bits), GOLD)], None


def _coin(X, Y):
    return [(C(X, Y, 0.5, 0.5, 0.36), GOLD), (C(X, Y, 0.5, 0.5, 0.26), (250, 214, 96))], \
        U(ring(C(X, Y, 0.5, 0.5, 0.26), 0.012), star(X, Y, 0.5, 0.5, 0.13, 0.06))


def _gem(X, Y):
    pts = [(0.3, 0.2), (0.7, 0.2), (0.86, 0.38), (0.5, 0.86), (0.14, 0.38)]
    return [(P(X, Y, pts), (80, 200, 220))], \
        U(S(X, Y, 0.14, 0.38, 0.86, 0.38, 0.01), L(X, Y, [(0.3, 0.2), (0.4, 0.38), (0.5, 0.86)], 0.01),
          L(X, Y, [(0.7, 0.2), (0.6, 0.38), (0.5, 0.86)], 0.01), S(X, Y, 0.4, 0.38, 0.5, 0.2, 0.01),
          S(X, Y, 0.6, 0.38, 0.5, 0.2, 0.01))


def _ring(X, Y):
    band = ring(C(X, Y, 0.5, 0.6, 0.25), 0.055)
    stone = P(X, Y, [(0.5, 0.14), (0.62, 0.26), (0.5, 0.38), (0.38, 0.26)])
    return [(band, GOLD), (stone, RED)], None


def _amulet(X, Y):
    chain = I(ring(C(X, Y, 0.5, 0.36, 0.25), 0.02), Y - 0.5)
    pend = P(X, Y, [(0.5, 0.48), (0.68, 0.64), (0.5, 0.88), (0.32, 0.64)])
    return [(chain, GOLD), (pend, GOLD), (C(X, Y, 0.5, 0.66, 0.07), TEAL)], None


def _helmet(X, Y):
    dome = U(I(C(X, Y, 0.5, 0.56, 0.34), Y - 0.62), B(X, Y, 0.5, 0.68, 0.34, 0.1, 0.03))
    slit = B(X, Y, 0.5, 0.58, 0.24, 0.025, 0.01)
    return [(dome, STEEL), (S(X, Y, 0.5, 0.18, 0.5, 0.42, 0.03), RED)], U(slit, S(X, Y, 0.5, 0.62, 0.5, 0.76, 0.012))


def _armour(X, Y):
    body = P(X, Y, [(0.22, 0.18), (0.38, 0.14), (0.5, 0.24), (0.62, 0.14), (0.78, 0.18), (0.88, 0.36),
                    (0.74, 0.44), (0.72, 0.86), (0.28, 0.86), (0.26, 0.44), (0.12, 0.36)])
    return [(body, STEEL)], U(S(X, Y, 0.5, 0.3, 0.5, 0.82, 0.012), S(X, Y, 0.3, 0.6, 0.7, 0.6, 0.012))


def _boots(X, Y):
    boot = U(B(X, Y, 0.38, 0.42, 0.13, 0.28, 0.03), B(X, Y, 0.5, 0.75, 0.25, 0.1, 0.06))
    return [(boot, LEATHER), (B(X, Y, 0.38, 0.2, 0.15, 0.05, 0.02), WOOD)], S(X, Y, 0.26, 0.68, 0.74, 0.68, 0.012)


def _gloves(X, Y):
    palm = B(X, Y, 0.5, 0.56, 0.2, 0.2, 0.06)
    fingers = U(*[S(X, Y, x, 0.42, x, 0.18 + abs(x - 0.47) * 0.6, 0.045) for x in (0.37, 0.47, 0.57)],
                S(X, Y, 0.66, 0.5, 0.82, 0.38, 0.045))
    return [(U(palm, fingers), LEATHER), (B(X, Y, 0.5, 0.82, 0.22, 0.06, 0.02), WOOD)], None


def _bag(X, Y):
    sack = U(C(X, Y, 0.5, 0.62, 0.28), P(X, Y, [(0.38, 0.3), (0.62, 0.3), (0.72, 0.5), (0.28, 0.5)]))
    tie = U(B(X, Y, 0.5, 0.3, 0.14, 0.03, 0.01), P(X, Y, [(0.38, 0.28), (0.5, 0.12), (0.62, 0.28)]))
    return [(sack, (190, 150, 96)), (tie, LEATHER)], None


def _apple(X, Y):
    fruit = U(C(X, Y, 0.38, 0.58, 0.24), C(X, Y, 0.62, 0.58, 0.24))
    return [(fruit, RED), (S(X, Y, 0.5, 0.36, 0.54, 0.2, 0.025), WOOD),
            (P(X, Y, [(0.54, 0.26), (0.72, 0.16), (0.78, 0.24), (0.6, 0.3)]), GREEN)], \
        S(X, Y, 0.32, 0.5, 0.36, 0.44, 0.02)


def _meat(X, Y):
    chunk = U(C(X, Y, 0.38, 0.36, 0.25), C(X, Y, 0.5, 0.5, 0.2), C(X, Y, 0.6, 0.6, 0.1))
    bone = U(S(X, Y, 0.6, 0.6, 0.8, 0.8, 0.05), C(X, Y, 0.83, 0.77, 0.065), C(X, Y, 0.77, 0.83, 0.065))
    return [(bone, CREAM), (chunk, (186, 82, 60))], arc(X, Y, 0.38, 0.38, 0.15, 0.02, 190, 250)


def _fish(X, Y):
    body = I(C(X, Y, 0.46, 0.75, 0.42), C(X, Y, 0.46, 0.25, 0.42))
    tail = P(X, Y, [(0.78, 0.5), (0.92, 0.35), (0.92, 0.65)])
    return [(U(I(body, X - 0.82), tail), (110, 160, 200))], U(C(X, Y, 0.22, 0.46, 0.03), arc(X, Y, 0.16, 0.5, 0.18,
                                                                                                0.012, -40, 40))


def _arrows(X, Y):
    out = []
    for dx in (-0.12, 0.0, 0.12):
        out += [S(X, Y, 0.3 + dx, 0.88, 0.62 + dx, 0.24, 0.016)]
    tips = U(*[P(X, Y, [(0.66 + dx, 0.14), (0.56 + dx, 0.26), (0.68 + dx, 0.3)]) for dx in (-0.12, 0.0, 0.12)])
    return [(U(*out), WOOD), (tips, STEEL)], None


def _bomb(X, Y):
    return [(C(X, Y, 0.45, 0.6, 0.28), (54, 56, 64)), (B(X, Y, 0.62, 0.32, 0.07, 0.05, 0.02), GREY),
            (L(X, Y, [(0.66, 0.28), (0.72, 0.18), (0.82, 0.16)], 0.018), CREAM),
            (star(X, Y, 0.85, 0.14, 0.09, 0.04, 6), (250, 180, 50))], arc(X, Y, 0.45, 0.6, 0.18, 0.02, 200, 250)


def _book(X, Y):
    cover = B(X, Y, 0.5, 0.5, 0.3, 0.36, 0.03)
    pages = B(X, Y, 0.53, 0.53, 0.24, 0.31, 0.01)
    front = B(X, Y, 0.47, 0.47, 0.26, 0.33, 0.03)
    return [(cover, (120, 60, 50)), (I(pages, -(X - 0.3)), CREAM), (front, (140, 70, 58))], \
        U(ring(B(X, Y, 0.47, 0.4, 0.12, 0.07, 0.01), 0.01), S(X, Y, 0.27, 0.16, 0.27, 0.8, 0.012))


def _map(X, Y):
    sheet = P(X, Y, [(0.12, 0.22), (0.36, 0.14), (0.64, 0.22), (0.88, 0.14), (0.88, 0.78), (0.64, 0.86),
                     (0.36, 0.78), (0.12, 0.86)])
    path = L(X, Y, [(0.22, 0.7), (0.36, 0.56), (0.5, 0.62), (0.62, 0.42)], 0.014)
    cross = U(S(X, Y, 0.66, 0.32, 0.76, 0.42, 0.018), S(X, Y, 0.76, 0.32, 0.66, 0.42, 0.018))
    return [(sheet, (226, 204, 150))], U(S(X, Y, 0.36, 0.14, 0.36, 0.78, 0.01), S(X, Y, 0.64, 0.22, 0.64, 0.86, 0.01),
                                         path, cross)


def _torch(X, Y):
    stick = S(X, Y, 0.42, 0.9, 0.5, 0.44, 0.045)
    flame = U(C(X, Y, 0.52, 0.32, 0.14), P(X, Y, [(0.38, 0.32), (0.56, 0.06), (0.66, 0.32)]))
    inner = U(C(X, Y, 0.52, 0.36, 0.07), P(X, Y, [(0.45, 0.36), (0.54, 0.2), (0.59, 0.36)]))
    return [(stick, WOOD), (B(X, Y, 0.5, 0.48, 0.08, 0.04, 0.01), GREY), (flame, (244, 140, 40)),
            (inner, (252, 226, 110))], None


def _pickaxe(X, Y):
    handle = S(X, Y, 0.3, 0.9, 0.56, 0.3, 0.035)
    head = U(arc(X, Y, 0.56, 0.68, 0.42, 0.045, 222, 318), B(X, Y, 0.56, 0.28, 0.06, 0.05, 0.02))
    return [(handle, WOOD), (head, STEEL)], None


def _axe(X, Y):
    handle = S(X, Y, 0.3, 0.88, 0.6, 0.16, 0.035)
    blade = P(X, Y, [(0.52, 0.2), (0.82, 0.12), (0.88, 0.32), (0.84, 0.52), (0.5, 0.4)])
    return [(handle, WOOD), (blade, STEEL)], arc(X, Y, 0.58, 0.32, 0.26, 0.012, -45, 25)


def _hammer(X, Y):
    handle = S(X, Y, 0.3, 0.86, 0.56, 0.36, 0.035)
    head = B(*rot(X, Y, 0.58, 0.3, 27), 0.58, 0.3, 0.24, 0.1, 0.02)
    return [(handle, WOOD), (head, GREY)], None


def _chest(X, Y):
    box = B(X, Y, 0.5, 0.62, 0.36, 0.2, 0.03)
    lid = U(I(C(X, Y, 0.5, 0.56, 0.38), Y - 0.42), B(X, Y, 0.5, 0.36, 0.36, 0.04))
    lid = I(lid, B(X, Y, 0.5, 0.3, 0.36, 0.2))
    return [(box, WOOD), (lid, (178, 124, 70)), (B(X, Y, 0.5, 0.48, 0.07, 0.08, 0.02), GOLD)], \
        U(S(X, Y, 0.14, 0.44, 0.86, 0.44, 0.012), S(X, Y, 0.26, 0.3, 0.26, 0.8, 0.012),
          S(X, Y, 0.74, 0.3, 0.74, 0.8, 0.012))


ITEM_ICONS = {"sword": _sword, "shield": _shield, "bow": _bow, "staff": _staff, "potion": _potion, "scroll": _scroll,
              "key": _key, "coin": _coin, "gem": _gem, "ring": _ring, "amulet": _amulet, "helmet": _helmet,
              "armour": _armour, "boots": _boots, "gloves": _gloves, "bag": _bag, "apple": _apple, "meat": _meat,
              "fish": _fish, "arrows": _arrows, "bomb": _bomb, "book": _book, "map": _map, "torch": _torch,
              "pickaxe": _pickaxe, "axe": _axe, "hammer": _hammer, "chest": _chest}


# stats

def _health(X, Y):
    return [(heart(X, Y, 0.5, 0.48, 0.34), RED)], arc(X, Y, 0.36, 0.38, 0.1, 0.02, 190, 260)


def _mana(X, Y):
    drop = U(C(X, Y, 0.5, 0.6, 0.26), P(X, Y, [(0.27, 0.5), (0.5, 0.1), (0.73, 0.5)]))
    return [(drop, BLUE)], arc(X, Y, 0.5, 0.6, 0.16, 0.02, 120, 190)


def _stamina(X, Y):
    bolt = P(X, Y, [(0.58, 0.08), (0.24, 0.56), (0.46, 0.56), (0.38, 0.92), (0.76, 0.42), (0.54, 0.42)])
    return [(bolt, (246, 200, 60))], None


def _attack(X, Y):
    a = S(X, Y, 0.2, 0.2, 0.74, 0.74, 0.045)
    b = S(X, Y, 0.8, 0.2, 0.26, 0.74, 0.045)
    guards = U(S(X, Y, 0.62, 0.78, 0.78, 0.62, 0.035), S(X, Y, 0.38, 0.78, 0.22, 0.62, 0.035))
    grips = U(S(X, Y, 0.74, 0.74, 0.86, 0.86, 0.035), S(X, Y, 0.26, 0.74, 0.14, 0.86, 0.035))
    return [(U(a, b), STEEL), (grips, LEATHER), (guards, GOLD)], None


def _defence(X, Y):
    return _shield(X, Y)[0][:2], None


def _speed(X, Y):
    wing = P(X, Y, [(0.2, 0.62), (0.4, 0.3), (0.86, 0.18), (0.72, 0.32), (0.86, 0.36), (0.68, 0.46), (0.8, 0.52),
                    (0.56, 0.62)])
    return [(wing, (236, 238, 244))], U(S(X, Y, 0.42, 0.52, 0.72, 0.32, 0.01), S(X, Y, 0.44, 0.58, 0.66, 0.48, 0.01))


def _luck(X, Y):
    leaves = U(*[C(X, Y, 0.5 + 0.15 * math.cos(math.radians(a)), 0.44 + 0.15 * math.sin(math.radians(a)), 0.13)
                 for a in (45, 135, 225, 315)])
    stem = L(X, Y, [(0.5, 0.48), (0.56, 0.72), (0.66, 0.88)], 0.03)
    return [(U(leaves, stem), GREEN)], U(S(X, Y, 0.5, 0.44, 0.38, 0.32, 0.01), S(X, Y, 0.5, 0.44, 0.62, 0.32, 0.01),
                                         S(X, Y, 0.5, 0.44, 0.38, 0.56, 0.01), S(X, Y, 0.5, 0.44, 0.62, 0.56, 0.01))


def _xp(X, Y):
    return [(star(X, Y, 0.5, 0.52, 0.4, 0.17) - 0.02, (250, 210, 70))], ring(star(X, Y, 0.5, 0.54, 0.2, 0.09), 0.012)


def _level(X, Y):
    arrow = P(X, Y, [(0.5, 0.1), (0.84, 0.46), (0.64, 0.46), (0.64, 0.88), (0.36, 0.88), (0.36, 0.46), (0.16, 0.46)])
    return [(arrow - 0.02, GREEN)], None


def _gold(X, Y):
    coins = U(*[B(X, Y, 0.42, y, 0.26, 0.06, 0.05) for y in (0.82, 0.7, 0.58)])
    return [(coins, GOLD), (C(X, Y, 0.66, 0.36, 0.2), GOLD), (C(X, Y, 0.66, 0.36, 0.13), (250, 214, 96))], \
        U(*[S(X, Y, 0.2, y + 0.06, 0.64, y + 0.06, 0.008) for y in (0.58, 0.7)])


def _time(X, Y):
    glass = P(X, Y, [(0.26, 0.16), (0.74, 0.16), (0.52, 0.5), (0.74, 0.84), (0.26, 0.84), (0.48, 0.5)])
    sand = U(P(X, Y, [(0.38, 0.32), (0.62, 0.32), (0.5, 0.48)]), P(X, Y, [(0.5, 0.62), (0.68, 0.8), (0.32, 0.8)]))
    caps = U(B(X, Y, 0.5, 0.12, 0.3, 0.04, 0.02), B(X, Y, 0.5, 0.88, 0.3, 0.04, 0.02))
    return [(glass, (200, 224, 236)), (sand, (230, 190, 110)), (caps, WOOD)], None


def _weight(X, Y):
    bell = U(C(X, Y, 0.5, 0.62, 0.28), B(X, Y, 0.5, 0.36, 0.2, 0.06, 0.04))
    handle = SUB(B(X, Y, 0.5, 0.28, 0.2, 0.16, 0.08), B(X, Y, 0.5, 0.3, 0.11, 0.08, 0.04))
    return [(U(bell, handle), DARKG)], None


STAT_ICONS = {"health": _health, "mana": _mana, "stamina": _stamina, "attack": _attack, "defence": _defence,
              "speed": _speed, "luck": _luck, "xp": _xp, "level_up": _level, "gold": _gold, "time": _time,
              "weight": _weight}


# map markers

HOLE = "hole"  # third element of a layer: cut out of glyph-style silhouettes


def _marker(colour, picture):
    """A map pin in `colour` with picture(X, Y) (a shape round (0.5, 0.38)) on its pale head."""
    def draw(X, Y):
        pin = U(C(X, Y, 0.5, 0.38, 0.3), P(X, Y, [(0.24, 0.5), (0.76, 0.5), (0.5, 0.94)]))
        # the pale head is a hole in glyph styles, so the picture stands out on it
        return [(pin, colour), (C(X, Y, 0.5, 0.38, 0.22), (246, 242, 232), HOLE), (picture(X, Y), colour)], None
    return draw


def _m_home(X, Y):
    return U(P(X, Y, [(0.5, 0.2), (0.68, 0.36), (0.32, 0.36)]), SUB(B(X, Y, 0.5, 0.44, 0.13, 0.09),
                                                                     B(X, Y, 0.5, 0.49, 0.04, 0.05)))


def _m_shop(X, Y):
    return U(B(X, Y, 0.5, 0.45, 0.13, 0.1, 0.03), arc(X, Y, 0.5, 0.33, 0.07, 0.018, 180, 360))


def _m_inn(X, Y):
    return U(B(X, Y, 0.5, 0.44, 0.16, 0.035), B(X, Y, 0.37, 0.4, 0.03, 0.1), B(X, Y, 0.63, 0.43, 0.03, 0.07),
             C(X, Y, 0.43, 0.36, 0.045), B(X, Y, 0.53, 0.38, 0.09, 0.025, 0.02))


def _m_smith(X, Y):
    return P(X, Y, [(0.31, 0.3), (0.7, 0.3), (0.64, 0.38), (0.58, 0.38), (0.58, 0.44), (0.66, 0.5), (0.34, 0.5),
                    (0.42, 0.44), (0.42, 0.38), (0.36, 0.38)])


def _m_quest(X, Y):
    return U(B(X, Y, 0.5, 0.33, 0.035, 0.1, 0.03), C(X, Y, 0.5, 0.52, 0.04))


def _m_danger(X, Y):
    skull = U(C(X, Y, 0.5, 0.35, 0.12), B(X, Y, 0.5, 0.47, 0.07, 0.05, 0.02))
    return SUB(skull, C(X, Y, 0.45, 0.35, 0.035), C(X, Y, 0.55, 0.35, 0.035))


def _m_portal(X, Y):
    return U(arc(X, Y, 0.5, 0.38, 0.13, 0.022, 200, 520), arc(X, Y, 0.5, 0.38, 0.06, 0.02, 20, 300))


def _m_camp(X, Y):
    return SUB(P(X, Y, [(0.5, 0.22), (0.68, 0.52), (0.32, 0.52)]), P(X, Y, [(0.5, 0.36), (0.56, 0.52), (0.44, 0.52)]))


def _m_dungeon(X, Y):
    return SUB(B(X, Y, 0.5, 0.4, 0.16, 0.14, 0.02), U(C(X, Y, 0.5, 0.4, 0.08), B(X, Y, 0.5, 0.48, 0.08, 0.08)))


def _m_town(X, Y):
    return U(B(X, Y, 0.5, 0.42, 0.06, 0.12), B(X, Y, 0.38, 0.47, 0.06, 0.07), B(X, Y, 0.62, 0.47, 0.06, 0.07),
             P(X, Y, [(0.5, 0.2), (0.58, 0.3), (0.42, 0.3)]))


def _m_harbour(X, Y):
    return U(S(X, Y, 0.5, 0.26, 0.5, 0.52, 0.02), S(X, Y, 0.42, 0.32, 0.58, 0.32, 0.018),
             arc(X, Y, 0.5, 0.42, 0.11, 0.02, 20, 160), ring(C(X, Y, 0.5, 0.22, 0.035), 0.014))


def _m_treasure(X, Y):
    return SUB(B(X, Y, 0.5, 0.4, 0.15, 0.11, 0.02), S(X, Y, 0.34, 0.36, 0.66, 0.36, 0.012), B(X, Y, 0.5, 0.36,
                                                                                               0.025, 0.03))


def _m_boss(X, Y):
    return P(X, Y, [(0.32, 0.5), (0.32, 0.28), (0.41, 0.38), (0.5, 0.22), (0.59, 0.38), (0.68, 0.28), (0.68, 0.5)])


def _m_save(X, Y):
    return P(X, Y, [(0.5, 0.18), (0.62, 0.36), (0.5, 0.56), (0.38, 0.36)])


MARKER_ICONS = {"home": _marker((70, 126, 214), _m_home), "shop": _marker((230, 150, 50), _m_shop),
                "inn": _marker((150, 96, 210), _m_inn), "smith": _marker((120, 124, 134), _m_smith),
                "quest": _marker((236, 186, 40), _m_quest), "danger": _marker((210, 56, 50), _m_danger),
                "portal": _marker((120, 80, 220), _m_portal), "camp": _marker((90, 160, 70), _m_camp),
                "dungeon": _marker((96, 84, 76), _m_dungeon), "town": _marker((60, 150, 170), _m_town),
                "harbour": _marker((40, 110, 190), _m_harbour), "treasure": _marker((200, 150, 40), _m_treasure),
                "boss": _marker((180, 30, 40), _m_boss), "save_point": _marker((60, 190, 200), _m_save)}


# menu buttons (one colour each: they are mostly used as outline or glyph icons)

def _menu(colour, shape, detail=None):
    def draw(X, Y):
        return [(shape(X, Y), colour)], (detail(X, Y) if detail else None)
    return draw


WHITE = (236, 238, 242)
MENU_ICONS = {
    "play": _menu(GREEN, lambda X, Y: P(X, Y, [(0.3, 0.18), (0.82, 0.5), (0.3, 0.82)]) - 0.03),
    "pause": _menu(WHITE, lambda X, Y: U(B(X, Y, 0.36, 0.5, 0.08, 0.3, 0.03), B(X, Y, 0.64, 0.5, 0.08, 0.3, 0.03))),
    "stop": _menu(RED, lambda X, Y: B(X, Y, 0.5, 0.5, 0.3, 0.3, 0.05)),
    "settings": _menu(GREY, lambda X, Y: gear(X, Y, 0.5, 0.5, 0.38, 8, 0.38)),
    "close": _menu(RED, lambda X, Y: U(S(X, Y, 0.24, 0.24, 0.76, 0.76, 0.07), S(X, Y, 0.76, 0.24, 0.24, 0.76, 0.07))),
    "confirm": _menu(GREEN, lambda X, Y: L(X, Y, [(0.2, 0.52), (0.42, 0.74), (0.82, 0.28)], 0.07)),
    "back": _menu(WHITE, lambda X, Y: U(P(X, Y, [(0.14, 0.5), (0.46, 0.2), (0.46, 0.8)]),
                                        B(X, Y, 0.62, 0.5, 0.22, 0.1, 0.03))),
    "forward": _menu(WHITE, lambda X, Y: U(P(X, Y, [(0.86, 0.5), (0.54, 0.2), (0.54, 0.8)]),
                                           B(X, Y, 0.38, 0.5, 0.22, 0.1, 0.03))),
    "up": _menu(WHITE, lambda X, Y: L(X, Y, [(0.22, 0.64), (0.5, 0.34), (0.78, 0.64)], 0.07)),
    "down": _menu(WHITE, lambda X, Y: L(X, Y, [(0.22, 0.36), (0.5, 0.66), (0.78, 0.36)], 0.07)),
    "add": _menu(GREEN, lambda X, Y: U(S(X, Y, 0.5, 0.2, 0.5, 0.8, 0.07), S(X, Y, 0.2, 0.5, 0.8, 0.5, 0.07))),
    "remove": _menu(RED, lambda X, Y: S(X, Y, 0.2, 0.5, 0.8, 0.5, 0.07)),
    "home": _menu(WHITE, lambda X, Y: U(P(X, Y, [(0.5, 0.14), (0.88, 0.5), (0.12, 0.5)]),
                                        SUB(B(X, Y, 0.5, 0.66, 0.26, 0.2), B(X, Y, 0.5, 0.76, 0.07, 0.12)))),
    "menu": _menu(WHITE, lambda X, Y: U(*[B(X, Y, 0.5, y, 0.32, 0.055, 0.04) for y in (0.28, 0.5, 0.72)])),
    "search": _menu(WHITE, lambda X, Y: U(ring(C(X, Y, 0.42, 0.42, 0.22), 0.06), S(X, Y, 0.6, 0.6, 0.82, 0.82, 0.07))),
    "info": _menu(BLUE, lambda X, Y: SUB(C(X, Y, 0.5, 0.5, 0.4), C(X, Y, 0.5, 0.3, 0.06),
                                         B(X, Y, 0.5, 0.6, 0.05, 0.16, 0.02))),
    "help": _menu(BLUE, lambda X, Y: SUB(C(X, Y, 0.5, 0.5, 0.4), arc(X, Y, 0.5, 0.38, 0.1, 0.045, 180, 405),
                                         S(X, Y, 0.5, 0.5, 0.5, 0.56, 0.045), C(X, Y, 0.5, 0.7, 0.05))),
    "delete": _menu(GREY, lambda X, Y: U(P(X, Y, [(0.24, 0.3), (0.76, 0.3), (0.7, 0.88), (0.3, 0.88)]),
                                         B(X, Y, 0.5, 0.22, 0.3, 0.04, 0.02), B(X, Y, 0.5, 0.15, 0.08, 0.04, 0.02)),
                    lambda X, Y: U(*[S(X, Y, x, 0.42, x, 0.76, 0.015) for x in (0.4, 0.5, 0.6)])),
    "save": _menu(BLUE, lambda X, Y: U(SUB(B(X, Y, 0.5, 0.5, 0.34, 0.34, 0.05), B(X, Y, 0.5, 0.3, 0.18, 0.1)),
                                       P(X, Y, [(0.5, 0.82), (0.34, 0.6), (0.66, 0.6)]))),
    "lock": _menu(GOLD, lambda X, Y: U(B(X, Y, 0.5, 0.64, 0.28, 0.22, 0.05), arc(X, Y, 0.5, 0.4, 0.17, 0.05, 180, 360)),
                  lambda X, Y: U(C(X, Y, 0.5, 0.6, 0.05), S(X, Y, 0.5, 0.6, 0.5, 0.74, 0.025))),
    "unlock": _menu(GOLD, lambda X, Y: U(B(X, Y, 0.5, 0.64, 0.28, 0.22, 0.05),
                                         arc(X, Y, 0.62, 0.34, 0.17, 0.05, 170, 330)),
                    lambda X, Y: U(C(X, Y, 0.5, 0.6, 0.05), S(X, Y, 0.5, 0.6, 0.5, 0.74, 0.025))),
    "sound": _menu(WHITE, lambda X, Y: U(P(X, Y, [(0.14, 0.38), (0.3, 0.38), (0.5, 0.2), (0.5, 0.8), (0.3, 0.62),
                                                  (0.14, 0.62)]), arc(X, Y, 0.5, 0.5, 0.18, 0.04, -50, 50),
                                         arc(X, Y, 0.5, 0.5, 0.32, 0.04, -50, 50))),
    "mute": _menu(WHITE, lambda X, Y: U(P(X, Y, [(0.14, 0.38), (0.3, 0.38), (0.5, 0.2), (0.5, 0.8), (0.3, 0.62),
                                                 (0.14, 0.62)]), S(X, Y, 0.62, 0.38, 0.86, 0.62, 0.045),
                                        S(X, Y, 0.86, 0.38, 0.62, 0.62, 0.045))),
    "music": _menu(WHITE, lambda X, Y: U(C(X, Y, 0.34, 0.74, 0.11), C(X, Y, 0.72, 0.66, 0.11),
                                         S(X, Y, 0.43, 0.74, 0.43, 0.24, 0.035), S(X, Y, 0.81, 0.66, 0.81, 0.16, 0.035),
                                         P(X, Y, [(0.4, 0.2), (0.84, 0.1), (0.84, 0.24), (0.4, 0.34)]))),
    "camera": _menu(WHITE, lambda X, Y: SUB(U(B(X, Y, 0.5, 0.56, 0.38, 0.26, 0.06), B(X, Y, 0.42, 0.28, 0.12, 0.06,
                                                                                       0.02)),
                                            ring(C(X, Y, 0.5, 0.56, 0.14), 0.035))),
    "refresh": _menu(WHITE, lambda X, Y: U(arc(X, Y, 0.5, 0.5, 0.28, 0.06, 40, 320),
                                           P(X, Y, [(0.86, 0.22), (0.86, 0.46), (0.62, 0.42)]))),
    "download": _menu(WHITE, lambda X, Y: U(S(X, Y, 0.5, 0.14, 0.5, 0.56, 0.06),
                                            P(X, Y, [(0.5, 0.7), (0.28, 0.46), (0.72, 0.46)]),
                                            L(X, Y, [(0.16, 0.66), (0.16, 0.84), (0.84, 0.84), (0.84, 0.66)], 0.05))),
    "upload": _menu(WHITE, lambda X, Y: U(S(X, Y, 0.5, 0.3, 0.5, 0.72, 0.06),
                                          P(X, Y, [(0.5, 0.14), (0.28, 0.38), (0.72, 0.38)]),
                                          L(X, Y, [(0.16, 0.66), (0.16, 0.84), (0.84, 0.84), (0.84, 0.66)], 0.05))),
    "favourite": _menu((250, 210, 70), lambda X, Y: star(X, Y, 0.5, 0.54, 0.4, 0.17) - 0.02),
    "like": _menu(RED, lambda X, Y: heart(X, Y, 0.5, 0.46, 0.34)),
    "player": _menu(WHITE, lambda X, Y: U(C(X, Y, 0.5, 0.32, 0.16), I(C(X, Y, 0.5, 0.92, 0.36), Y - 0.84))),
    "party": _menu(WHITE, lambda X, Y: U(C(X, Y, 0.34, 0.36, 0.12), I(C(X, Y, 0.34, 0.86, 0.26), Y - 0.82),
                                         C(X, Y, 0.68, 0.3, 0.12), I(C(X, Y, 0.68, 0.8, 0.26), Y - 0.76))),
    "chat": _menu(WHITE, lambda X, Y: U(B(X, Y, 0.5, 0.44, 0.36, 0.26, 0.1),
                                        P(X, Y, [(0.3, 0.62), (0.46, 0.62), (0.24, 0.86)]))),
    "notify": _menu((250, 210, 70), lambda X, Y: U(I(U(C(X, Y, 0.5, 0.42, 0.24), B(X, Y, 0.5, 0.56, 0.24, 0.14)),
                                                     Y - 0.72), B(X, Y, 0.5, 0.72, 0.32, 0.04, 0.03),
                                                   C(X, Y, 0.5, 0.82, 0.07), C(X, Y, 0.5, 0.16, 0.05))),
    "trophy": _menu(GOLD, lambda X, Y: U(I(C(X, Y, 0.5, 0.22, 0.28), -(Y - 0.16)),
                                         ring(C(X, Y, 0.2, 0.32, 0.1), 0.03), ring(C(X, Y, 0.8, 0.32, 0.1), 0.03),
                                         B(X, Y, 0.5, 0.58, 0.05, 0.1), B(X, Y, 0.5, 0.78, 0.2, 0.08, 0.02))),
    "cart": _menu(WHITE, lambda X, Y: U(P(X, Y, [(0.24, 0.3), (0.86, 0.3), (0.78, 0.6), (0.32, 0.6)]),
                                        L(X, Y, [(0.08, 0.18), (0.2, 0.18), (0.34, 0.68), (0.78, 0.68)], 0.035),
                                        C(X, Y, 0.38, 0.82, 0.07), C(X, Y, 0.72, 0.82, 0.07))),
    "gamepad": _menu(WHITE, lambda X, Y: SUB(U(B(X, Y, 0.5, 0.48, 0.38, 0.18, 0.16),
                                               C(X, Y, 0.24, 0.62, 0.15), C(X, Y, 0.76, 0.62, 0.15)),
                                             U(B(X, Y, 0.28, 0.5, 0.09, 0.025), B(X, Y, 0.28, 0.5, 0.025, 0.09),
                                               C(X, Y, 0.7, 0.44, 0.035), C(X, Y, 0.78, 0.54, 0.035)))),
    "fullscreen": _menu(WHITE, lambda X, Y: U(*[L(X, Y, [(x, y + 0.2 * sy), (x, y), (x + 0.2 * sx, y)], 0.05)
                                                for x, y, sx, sy in ((0.18, 0.18, 1, 1), (0.82, 0.18, -1, 1),
                                                                     (0.18, 0.82, 1, -1), (0.82, 0.82, -1, -1))])),
    "exit": _menu(WHITE, lambda X, Y: U(L(X, Y, [(0.5, 0.22), (0.5, 0.14), (0.18, 0.14), (0.18, 0.86), (0.5, 0.86),
                                                 (0.5, 0.78)], 0.045), S(X, Y, 0.38, 0.5, 0.72, 0.5, 0.05),
                                        P(X, Y, [(0.88, 0.5), (0.68, 0.32), (0.68, 0.68)]))),
}

SETS = {"items": list(ITEM_ICONS), "stats": list(STAT_ICONS), "markers": list(MARKER_ICONS),
        "menu": list(MENU_ICONS)}
ICONS = {**ITEM_ICONS, **STAT_ICONS, **MARKER_ICONS, **MENU_ICONS}
SET_OF = {name: s for s, names in SETS.items() for name in names}
SET_COLOUR = {"items": (120, 84, 56), "stats": (64, 92, 150), "markers": (70, 120, 80), "menu": (60, 64, 76)}
STYLES = ["flat", "outline", "glyph", "badge"]
DARK = (22, 22, 28)


# --------------------------------------------------------------------------- drawing

def _cov(d, px):
    """Coverage of the inside of a distance field in unit coordinates, at `px` pixels per unit."""
    return np.clip(0.5 - d * px, 0, 1).astype(np.float32)


def icon(name, size=32, style="flat", colour=None, ss=1):
    """One icon as RGBA uint8, `size` pixels square. colour: the outline/glyph colour (default white)."""
    if name not in ICONS:
        raise ValueError(f"unknown icon {name!r}")
    if style not in STYLES:
        raise ValueError(f"unknown icon style {style!r}: one of {STYLES}")
    n = size * ss
    ys, xs = np.mgrid[0:n, 0:n].astype(np.float32)
    X, Y = (xs + 0.5) / n, (ys + 0.5) / n
    pad = 0.04 if style != "badge" else 0.2
    X, Y = (X - pad) / (1 - 2 * pad), (Y - pad) / (1 - 2 * pad)
    px = n * (1 - 2 * pad)
    layers, detail = ICONS[name](X, Y)
    shape = U(*[layer[0] for layer in layers])
    line = max(1.2 / px, 0.035 if size >= 48 else 0.05)  # outline width in units, at least ~1 px
    rgb = np.zeros((n, n, 3), np.float32)
    alpha = np.zeros((n, n), np.float32)

    def paint(cov, col):  # over, premultiplied
        nonlocal rgb, alpha
        rgb = np.array(col, np.float32) * cov[..., None] + rgb * (1 - cov[..., None])
        alpha = cov + alpha * (1 - cov)

    if style == "flat":
        paint(_cov(shape - line, px), DARK)
        light = np.clip(1.18 - 0.36 * Y, 0.75, 1.2)[..., None]
        for d, col, *_ in layers:
            c = _cov(d, px)
            tone = np.clip(np.array(col, np.float32) * light, 0, 255)
            rgb = tone * c[..., None] + rgb * (1 - c[..., None])
            alpha = c + alpha * (1 - c)
            edge = _cov(np.abs(d) - line * 0.35, px) * c  # a fine dark line between layers
            rgb = np.array(DARK, np.float32) * (edge[..., None] * 0.8) + rgb * (1 - edge[..., None] * 0.8)
        if detail is not None:
            dc = _cov(detail, px) * _cov(shape, px)
            rgb = np.array(DARK, np.float32) * dc[..., None] + rgb * (1 - dc[..., None])
    elif style == "outline":
        ink = colour or WHITE
        lines = ring(shape, line * 0.5)
        if detail is not None:
            lines = U(lines, I(detail, shape))
        for d, *_ in layers[1:]:  # the inner layers' edges, where they fall inside the silhouette
            lines = U(lines, I(ring(d, line * 0.35), shape))
        paint(_cov(lines, px), ink)
    else:  # glyph and badge: the silhouette with the details and layer seams cut out
        ink = colour or WHITE
        if style == "badge":
            bp = n * 1.0
            BX, BY = (xs + 0.5) / n, (ys + 0.5) / n
            back = C(BX, BY, 0.5, 0.5, 0.47)
            paint(_cov(back, bp), DARK)
            paint(_cov(back + 0.035, bp), SET_COLOUR[SET_OF[name]])
        cut = shape
        if detail is not None:
            cut = SUB(cut, detail)
        window = None
        for d, _, *hole in layers[1:]:
            if hole:  # a window in the silhouette: later layers are drawn back into it
                cut = SUB(cut, d)
                window = d if window is None else U(window, d)
                continue
            thick = (d < -line).mean() > 0.02  # not a part too thin to cut round (a string, a shaft)
            if thick:
                cut = SUB(cut, ring(d, line * 0.3))
            if window is not None:
                cut = U(cut, I(d + line * 0.3 if thick else d, window))
        paint(_cov(cut, px), ink)
    # the layers were painted premultiplied by their coverage: divide it back out for straight alpha
    out = np.dstack([np.where(alpha[..., None] > 1e-4, rgb / np.maximum(alpha, 1e-4)[..., None], 0), alpha * 255])
    if ss > 1:
        out = out.reshape(size, ss, size, ss, 4).mean(axis=(1, 3))
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def sheet(set_name="items", size=32, style="flat", columns=None, colour=None):
    """Every icon of a set on one sheet: (RGBA image, {name: [x, y, w, h]})."""
    names = SETS[set_name] if set_name != "all" else list(ICONS)
    columns = columns or min(len(names), 8)
    rows = (len(names) + columns - 1) // columns
    img = np.zeros((rows * size, columns * size, 4), np.uint8)
    index = {}
    for i, name in enumerate(names):
        r, c = divmod(i, columns)
        img[r * size:(r + 1) * size, c * size:(c + 1) * size] = icon(name, size, style, colour)
        index[name] = [c * size, r * size, size, size]
    return img, index


def save(out, sets=None, sizes=(16, 32, 64), styles=None):
    """A sheet (.png) and its index (.json) per set, size and style; the number of sheets."""
    from . import pngio
    os.makedirs(out, exist_ok=True)
    count = 0
    for set_name in sets or list(SETS):
        for size in sizes:
            for style in styles or STYLES:
                img, index = sheet(set_name, size, style)
                stem = os.path.join(out, f"{set_name}_{size}_{style}")
                pngio.write_png(stem + ".png", img)
                with open(stem + ".json", "w") as fh:
                    json.dump({"set": set_name, "size": size, "style": style, "icons": index}, fh, indent=1)
                count += 1
    return count
