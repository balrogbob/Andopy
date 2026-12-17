"""Buildings and props of the intelligent races' settlements (atlas "alien"),
in each race's own way of building and as far along as it has come
(procibattle.settlement has the recipes: materials, shapes, ornaments).

  settlement/building  dwelling, hall, workshop, granary, shrine, tower,
             market, temple, landmark, port (a landing pad with its control
             tower; asked for before they fly, the scifi one). Params race, era and
             floors (0: the fewest the kind has).
  settlement/prop  lamp, well, totem, stall, crates, fire_pit, banner,
             fence (params race, era).

Front at +z, the door in the middle of it; y = 0 the ground.

    m = registry.build("settlement/building", "tower", 2, race="robotic", era="space", floors=14)
    m.meta["settlement"]          # race, era, kind, shape, floors, height
    m.meta["spots"]["door"]       # outside the front door, facing it
"""

import math

from .. import assembly as asm
from .. import settlement as ST
from ..mesh import Mesh, box, compose, cylinder, extrude, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H

LAYOUT = "alien"
DOOR_W, DOOR_H = 1.3, 2.3
CLOTHS = ["cloth_red", "cloth_blue", "cloth_green", "cloth_purple", "cloth_teal", "cloth_orange"]
ROUND = {"furrian", "humanoid", "horror"}     # who builds towers round (the rest square)


def _at(x, y, z, yaw=0.0, tilt=0.0, roll=0.0):
    return compose(translate(x, y, z), rot_y(yaw), rot_x(tilt), rot_z(roll))


def _strut(a, b, r, mat, sides=6):
    """A rod from point a to point b."""
    dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    ln = math.sqrt(dx * dx + dy * dy + dz * dz)
    if ln < 1e-6:
        return Mesh()
    yaw = math.atan2(dx, dz)
    tilt = math.atan2(math.hypot(dx, dz), dy)
    c = cylinder(r, r, ln, mat, sides, "y")
    return c.transformed(compose(translate((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2),
                                 rot_y(yaw), rot_x(tilt)))


# --------------------------------------------------------------------------- shapes
# each adds the body to m and returns its dims: hw, hd (half sizes), top, front (z of
# the door's face), round, and the y of each storey's floor

def _windows_box(m, rec, hw, hd, y0, floors, skip_door=True):
    win = rec.get("window")
    if not win:
        return
    for f in range(floors):
        y = y0 + f * ST.STOREY + 1.0
        for side in range(4):
            span = 2 * (hw if side % 2 == 0 else hd)
            n = max(1, int(span // 3.2))
            for k in range(n):
                t = (k + 0.5) / n * span - span / 2
                if skip_door and f == 0 and side == 0 and abs(t) < DOOR_W:
                    continue
                if side == 0:
                    c, sz = (t, y + 0.7, hd + 0.03), (1.0, 1.3, 0.06)
                elif side == 2:
                    c, sz = (t, y + 0.7, -hd - 0.03), (1.0, 1.3, 0.06)
                elif side == 1:
                    c, sz = (hw + 0.03, y + 0.7, t), (0.06, 1.3, 1.0)
                else:
                    c, sz = (-hw - 0.03, y + 0.7, t), (0.06, 1.3, 1.0)
                m.merge(box(*sz, win, center=c))


def _windows_round(m, rec, r, y0, floors):
    win = rec.get("window")
    if not win:
        return
    for f in range(floors):
        y = y0 + f * ST.STOREY + 1.7
        n = max(4, int(2 * math.pi * r // 3.0))
        for k in range(n):
            a = (k + 0.5) / n * 2 * math.pi
            if f == 0 and abs(math.sin(a)) < 0.3 and math.cos(a) > 0:
                continue      # the door's side
            m.merge(box(0.9, 1.2, 0.08, win).transformed(_at(math.sin(a) * (r + 0.02), y, math.cos(a) * (r + 0.02), a)))


def _plinth(m, rec, hw, hd, round_=False):
    if round_:
        m.merge(cylinder(hw + 0.3, hw + 0.4, 0.3, rec["base"], 14, "y", (0.0, 0.15, 0.0)))
    else:
        m.merge(box(2 * hw + 0.6, 0.3, 2 * hd + 0.6, rec["base"], center=(0.0, 0.15, 0.0)))


def s_tent(m, rec, w, d, floors, rng):
    r, h = w / 2, 3.4
    m.merge(cylinder(r, 0.12, h, rec.get("tent", rec["wall"]), 10, "y", (0.0, h / 2, 0.0)))
    for k in range(4):     # poles out of the top
        a = k * math.pi / 2 + 0.4
        m.merge(_strut((math.sin(a) * 0.4, h - 0.6, math.cos(a) * 0.4), (math.sin(a) * 0.1 * 6, h + 0.7,
                                                                        math.cos(a) * 0.1 * 6), 0.05, rec["trim"]))
    return dict(hw=r, hd=r, top=h + 0.7, front=r * 0.62, round=True, y0=0.0, slope=True)


def s_hut(m, rec, w, d, floors, rng):
    r = w / 2
    wall_h = 2.6 * floors
    _plinth(m, rec, r, r, True)
    m.merge(cylinder(r, r, wall_h, rec["wall"], 12, "y", (0.0, 0.3 + wall_h / 2, 0.0)))
    rise = r * 0.95
    m.merge(cylinder(r + 0.5, 0.08, rise, rec["roof"], 12, "y", (0.0, 0.3 + wall_h + rise / 2, 0.0)))
    _windows_round(m, rec, r, 0.3, floors)
    return dict(hw=r + 0.5, hd=r + 0.5, top=0.3 + wall_h + rise, front=r, round=True, y0=0.3)


def s_house(m, rec, w, d, floors, rng):
    hw, hd = w / 2, d / 2
    H_ = floors * ST.STOREY
    _plinth(m, rec, hw, hd)
    m.merge(box(w, H_, d, rec["wall"], center=(0.0, 0.3 + H_ / 2, 0.0)))
    rise = min(w, d) * 0.4
    top = 0.3 + H_
    if w >= d:   # the ridge along x
        m.merge(extrude([(-hd - 0.5, top - 0.1), (hd + 0.5, top - 0.1), (0.0, top + rise)], w + 0.8, rec["roof"]))
    else:
        prof = extrude([(-hw - 0.5, top - 0.1), (hw + 0.5, top - 0.1), (0.0, top + rise)], d + 0.8, rec["roof"])
        m.merge(prof.transformed(rot_y(math.pi / 2)))
    for x in (-hw, hw):
        for z in (-hd, hd):
            m.merge(box(0.3, H_, 0.3, rec["trim"], center=(x, 0.3 + H_ / 2, z)))
    _windows_box(m, rec, hw, hd, 0.3, floors)
    return dict(hw=hw + 0.4, hd=hd + 0.5, top=top + rise, front=hd, round=False, y0=0.3)


def s_flat(m, rec, w, d, floors, rng):
    hw, hd = w / 2, d / 2
    H_ = floors * ST.STOREY
    _plinth(m, rec, hw, hd)
    m.merge(box(w, H_, d, rec["wall"], center=(0.0, 0.3 + H_ / 2, 0.0)))
    top = 0.3 + H_
    m.merge(box(w + 0.3, 0.5, d + 0.3, rec["trim"], center=(0.0, top + 0.25, 0.0)))
    m.merge(box(w - 0.6, 0.1, d - 0.6, rec["roof"], center=(0.0, top + 0.3, 0.0)))
    for f in range(1, floors):     # a band at each floor
        m.merge(box(w + 0.1, 0.15, d + 0.1, rec["trim"], center=(0.0, 0.3 + f * ST.STOREY, 0.0)))
    _windows_box(m, rec, hw, hd, 0.3, floors)
    return dict(hw=hw + 0.15, hd=hd + 0.15, top=top + 0.5, front=hd, round=False, y0=0.3)


def s_dome(m, rec, w, d, floors, rng):
    r = w / 2
    drum = max(1.2, (floors - 1) * ST.STOREY + 1.6)
    _plinth(m, rec, r, r, True)
    m.merge(cylinder(r, r, drum, rec["wall"], 14, "y", (0.0, 0.3 + drum / 2, 0.0)))
    m.merge(sphere(r, rec["roof"], 6, 14, (0.0, 0.3 + drum, 0.0), (1.0, 0.8, 1.0), hemisphere=True))
    m.merge(cylinder(r + 0.15, r + 0.15, 0.25, rec["trim"], 14, "y", (0.0, 0.3 + drum, 0.0)))
    _windows_round(m, rec, r, 0.3, max(1, int(drum // ST.STOREY)))
    return dict(hw=r + 0.15, hd=r + 0.15, top=0.3 + drum + r * 0.8, front=r, round=True, y0=0.3, drum=0.3 + drum)


def s_tower(m, rec, w, d, floors, rng):
    round_ = rec["race"] in ROUND
    _plinth(m, rec, w / 2, d / 2, round_)
    y = 0.3
    left = floors
    s = 1.0
    hw = w / 2
    while left > 0:
        n = min(left, max(2, floors // 3 + 1))
        hgt = n * ST.STOREY
        a, b = w / 2 * s, d / 2 * s
        if round_:
            m.merge(cylinder(a, a, hgt, rec["wall"], 12, "y", (0.0, y + hgt / 2, 0.0)))
            m.merge(cylinder(a + 0.2, a + 0.2, 0.3, rec["trim"], 12, "y", (0.0, y + hgt, 0.0)))
            _windows_round(m, rec, a, y, n)
        else:
            m.merge(box(2 * a, hgt, 2 * b, rec["wall"], center=(0.0, y + hgt / 2, 0.0)))
            m.merge(box(2 * a + 0.3, 0.3, 2 * b + 0.3, rec["trim"], center=(0.0, y + hgt, 0.0)))
            _windows_box(m, rec, a, b, y, n, skip_door=(y < 1.0))
        y += hgt
        left -= n
        s *= 0.82
    a = w / 2 * s / 0.82
    if round_:
        m.merge(cylinder(a + 0.2, 0.1, a * 1.2, rec["roof"], 12, "y", (0.0, y + a * 0.6, 0.0)))
        y += a * 1.2
    else:
        m.merge(box(2 * a, 0.4, 2 * a, rec["roof"], center=(0.0, y + 0.2, 0.0)))
        y += 0.4
    return dict(hw=hw + 0.15, hd=d / 2 + 0.15, top=y, front=(hw if round_ else d / 2), round=round_, y0=0.3)


def s_pod(m, rec, w, d, floors, rng):
    h = max(4.2, floors * ST.STOREY + 1.4)
    m.merge(sphere(1.0, rec["wall"], 7, 12, (0.0, h / 2, 0.0), (w / 2, h / 2, d / 2)))
    m.merge(sphere(1.0, rec["roof"], 3, 12, (0.0, h * 0.82, 0.0), (w * 0.28, h * 0.22, d * 0.28)))
    yd = 1.15
    u = (yd - h / 2) / (h / 2)
    front = d / 2 * math.sqrt(max(0.0, 1 - u * u))
    if rec.get("window"):
        for f in range(1, floors):
            y = f * ST.STOREY + 1.4
            u = (y - h / 2) / (h / 2)
            rr = math.sqrt(max(0.0, 1 - u * u))
            for k in range(6):
                a = (k + 0.5) / 6 * 2 * math.pi
                m.merge(box(0.8, 0.9, 0.1, rec["window"]).transformed(
                    _at(math.sin(a) * w / 2 * rr, y, math.cos(a) * d / 2 * rr, a)))
    return dict(hw=w / 2, hd=d / 2, top=h, front=front, round=True, y0=0.0, height=h)


def s_spire(m, rec, w, d, floors, rng):
    h = floors * ST.STOREY + 2.0
    base_h = 3.4
    m.merge(sphere(1.0, rec["wall"], 5, 10, (0.0, base_h / 2 + 0.4, 0.0), (w / 2, base_h / 2 + 0.4, d / 2)))
    m.merge(cylinder(w * 0.36, 0.25, h, rec["roof"], 8, "y", (0.0, base_h * 0.6 + h / 2, 0.0)))
    yd = 1.15
    u = (yd - base_h / 2 - 0.4) / (base_h / 2 + 0.4)
    front = d / 2 * math.sqrt(max(0.0, 1 - u * u))
    return dict(hw=w / 2, hd=d / 2, top=base_h * 0.6 + h, front=front, round=True, y0=0.0, spire=(base_h * 0.6, h),
                eye_top=base_h * 0.8)


def s_stack(m, rec, w, d, floors, rng):
    y = 0.0
    a, b = w / 2, d / 2
    x0 = z0 = 0.0
    for k in range(floors):
        mat = rec["wall"] if k % 2 == 0 else rec["trim"] if k % 3 == 1 else rec["wall"]
        m.merge(box(2 * a, ST.STOREY, 2 * b, mat, center=(x0, y + ST.STOREY / 2, z0)))
        if rec.get("window") and k > 0:
            m.merge(box(2 * a * 0.7, 0.8, 0.06, rec["window"], center=(x0, y + 1.8, z0 + b + 0.03)))
        y += ST.STOREY
        if k < floors - 1:
            na, nb = a * rng.uniform(0.68, 0.9), b * rng.uniform(0.68, 0.9)
            x0 = max(-(w / 2 - na), min(w / 2 - na, x0 + rng.uniform(-1.0, 1.0)))
            z0 = max(-(d / 2 - nb), min(d / 2 - nb, z0 + rng.uniform(-1.0, 0.4)))
            a, b = na, nb
    m.merge(box(2 * a + 0.2, 0.3, 2 * b + 0.2, rec["roof"], center=(x0, y + 0.15, z0)))
    return dict(hw=w / 2, hd=d / 2, top=y + 0.3, front=d / 2, round=False, y0=0.0, crown=(x0, z0, a, b))


def s_pavilion(m, rec, w, d, floors, rng):
    hw, hd, h = w / 2, d / 2, 3.2
    m.merge(box(w + 0.4, 0.2, d + 0.4, rec["base"], center=(0.0, 0.1, 0.0)))
    for x in (-hw, 0.0, hw):
        for z in (-hd, hd):
            m.merge(box(0.25, h, 0.25, rec["trim"], center=(x, 0.2 + h / 2, z)))
    cover = rec.get("tent") or rec["roof"]
    m.merge(extrude([(-hd - 0.6, 0.2 + h), (hd + 0.6, 0.2 + h), (0.0, 0.2 + h + 1.4)], w + 0.6, cover))
    for k in range(int(w // 3)):     # stalls under it
        x = -hw + 1.6 + k * 3.0
        m.merge(box(2.2, 0.95, 1.0, {"default": rec["trim"], "top": "cloth_woven"}, center=(x, 0.67, 0.0)))
        m.merge(box(0.5, 0.4, 0.5, rng.choice(["fur_sand", "amber", "cloth_red", "glow_pod"]),
                    center=(x - 0.5, 1.35, 0.0)))
    return dict(hw=hw + 0.3, hd=hd + 0.6, top=0.2 + h + 1.4, front=hd, round=False, y0=0.2, open=True)


def s_monument(m, rec, w, d, floors, rng):
    race, era = rec["race"], rec["era"]
    m.merge(box(w, 0.6, d, rec["base"], center=(0.0, 0.3, 0.0)))
    m.merge(box(w * 0.7, 0.5, d * 0.7, rec["base"], center=(0.0, 0.85, 0.0)))
    if era == "tribal":       # a carved post: stacked faces
        y = 1.1
        mat = "stone_carved" if race in ("humanoid", "robotic") else "biomech_bone" if race == "horror" else \
            "iron" if race == "cybernetic" else "dark_wood"
        for k in range(4):
            s = 1.0 - k * 0.12
            m.merge(box(1.4 * s, 1.5, 1.4 * s, mat, center=(0.0, y + 0.75, 0.0)))
            m.merge(box(0.9 * s, 0.2, 0.2, rec["trim"], center=(0.0, y + 1.0, 0.7 * s + 0.05)))
            y += 1.5
        if race == "horror":
            m.merge(sphere(0.5, "eye_cluster", 4, 8, (0.0, y + 0.4, 0.0)))
        elif race == "furrian":
            for s in (-1, 1):
                m.merge(box(1.6, 0.25, 0.3, rec["trim"], center=(s * 0.9, y - 0.5, 0.0)))
        top = y + 0.8
    else:                     # an obelisk on its plinth, a light on top
        h = 7.0 if era == "modern" else 10.0
        m.merge(box(1.8, h, 1.8, rec["wall"], center=(0.0, 1.1 + h / 2, 0.0), top=(0.4, 0.4)))
        m.merge(box(0.8, 0.8, 0.8, rec["glow"] or rec["trim"], center=(0.0, 1.1 + h + 0.4, 0.0), top=(0.0, 0.0)))
        top = 1.1 + h + 0.8
    return dict(hw=w / 2, hd=d / 2, top=top, front=d / 2, round=False, y0=0.0, solid_door=False)


def s_pad(m, rec, w, d, floors, rng):
    hw, hd = w / 2, d / 2
    m.merge(box(w, 0.4, d, {"default": rec["base"], "top": "concrete"}, center=(0.0, 0.2, 0.0)))
    r = min(hw, hd) * 0.6
    for k in range(16):       # a ring of marks and a cross
        a = k * math.pi / 8
        m.merge(box(1.6, 0.03, 0.35, "paint_white").transformed(
            _at(math.cos(a) * r, 0.42, math.sin(a) * r, -a + math.pi / 2)))
    m.merge(box(r * 0.9, 0.03, 0.5, "paint_white", center=(0.0, 0.42, 0.0)))
    m.merge(box(0.5, 0.03, r * 0.9, "paint_white", center=(0.0, 0.42, 0.0)))
    glow = rec["glow"] or "glow_pod"
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.merge(box(0.5, 0.25, 0.5, glow, center=(sx * (hw - 0.6), 0.52, sz * (hd - 0.6))))
    # the control tower at the back left corner
    sub = Mesh()
    sh = dict(rec, window=rec.get("window"))
    dims = s_tower(sub, sh, 5.0, 5.0, 3, rng)
    m.merge(sub.transformed(translate(-hw + 3.5, 0.4, -hd + 3.5)))
    return dict(hw=hw, hd=hd, top=max(0.4, dims["top"] + 0.4), front=hd, round=False, y0=0.4, open=True,
                pad=(0.0, 0.4, 0.0, r))


SHAPES = {"tent": s_tent, "hut": s_hut, "house": s_house, "flat": s_flat, "dome": s_dome, "tower": s_tower,
          "pod": s_pod, "spire": s_spire, "stack": s_stack, "pavilion": s_pavilion, "monument": s_monument,
          "pad": s_pad}


# --------------------------------------------------------------------------- ornaments

def o_banners(m, rec, g, rng):
    for s in (-1, 1):
        x, z = s * (DOOR_W / 2 + 0.6), g["front"] + 0.5
        m.merge(cylinder(0.06, 0.06, 3.4, rec["trim"], 6, "y", (x, 1.7, z)))
        m.merge(box(0.7, 1.4, 0.04, rng.choice(CLOTHS), center=(x + s * 0.4, 2.5, z)))


def o_hide_flaps(m, rec, g, rng):
    m.merge(box(1.4, 2.0, 0.05, "hide_ochre", center=(0.0, 1.0, g["front"] + 0.1)).transformed(rot_x(0.0)))


def o_chimney(m, rec, g, rng):
    if rec["shape"] not in ("house", "flat"):
        return
    m.merge(box(0.7, 1.8, 0.7, rec["base"], center=(g["hw"] * 0.5, g["top"] - 0.4, -g["hd"] * 0.3)))


def o_shutters(m, rec, g, rng):
    pass   # (the windows have their frames already)


def o_rings(m, rec, g, rng):
    if not rec.get("glow"):
        return
    r = g["hw"] + 0.05
    top = g["top"]
    n = max(1, int(top // 7))
    for k in range(n):
        y = 2.6 + k * (top - 3.0) / max(n, 1)
        if g["round"]:
            m.merge(cylinder(r * 0.98, r * 0.98, 0.18, rec["glow"], 14, "y", (0.0, y, 0.0)))
        else:
            m.merge(box(2 * g["hw"] + 0.1, 0.18, 2 * g["hd"] + 0.1, rec["glow"], center=(0.0, y, 0.0)))


def o_antenna(m, rec, g, rng):
    x, z = (g["crown"][0], g["crown"][1]) if "crown" in g else (0.0, 0.0)
    m.merge(cylinder(0.08, 0.04, 3.0, rec["trim"], 6, "y", (x, g["top"] + 1.5, z)))
    m.merge(box(0.25, 0.25, 0.25, rec["glow"] or "eye_glow", center=(x, g["top"] + 3.1, z)))


def o_ribs(m, rec, g, rng):
    """Bone ribs arching over the body, from one side to the other."""
    n = max(3, int(2 * g["hd"] // 2.2))
    h = g.get("height", g.get("spire", (0, 0))[0] + 2.0 if "spire" in g else g["top"])
    h = min(h, g["top"])
    for k in range(n):
        z = -g["hd"] * 0.8 + k * 1.6 * g["hd"] / max(n - 1, 1)
        u = z / max(g["hd"], 0.1)
        rw = g["hw"] * math.sqrt(max(0.05, 1 - u * u)) + 0.15
        pts = []
        for t in range(9):
            a = math.pi * t / 8
            pts.append((math.cos(a) * rw, 0.1 + math.sin(a) * h * math.sqrt(max(0.05, 1 - u * u)) * 1.02, z))
        for a, b in zip(pts, pts[1:]):
            m.merge(_strut(a, b, 0.16, rec["trim"]))
    if "spire" in g:
        y0, hh = g["spire"]
        for k in range(5):
            y = y0 + hh * (0.15 + 0.17 * k)
            rr = (g["hw"] * 0.72) * (1 - (y - y0) / hh) + 0.25
            m.merge(cylinder(rr + 0.12, rr + 0.12, 0.25, rec["trim"], 8, "y", (0.0, y, 0.0)))


def o_eyes(m, rec, g, rng):
    for k in range(rng.randint(2, 4)):
        a = rng.uniform(-0.9, 0.9)
        top = g.get("eye_top", min(g["top"] * 0.6, 6.0))
        y = rng.uniform(min(1.6, top * 0.5), max(1.8, top))
        r = rng.uniform(0.25, 0.45)
        u = (y - top * 0.55) / max(top * 0.6, 0.5) if "eye_top" in g or g.get("height") else 0.0
        k_ = math.sqrt(max(0.1, 1 - u * u)) * 0.9
        m.merge(sphere(r, rng.choice(["eye_cluster", "eye_glow", "eye_milky"]), 4, 8,
                       (math.sin(a) * g["hw"] * k_, y, math.cos(a) * g["hd"] * k_)))


def o_veins(m, rec, g, rng):
    if not rec.get("glow"):
        return
    for k in range(4):
        a = k * math.pi / 2 + 0.4
        x, z = math.sin(a) * g["hw"] * 0.8, math.cos(a) * g["hd"] * 0.8
        m.merge(_strut((x, 0.5, z), (x * 0.6, min(g["top"] * 0.7, 9.0), z * 0.6), 0.08, rec["glow"]))


def o_cables(m, rec, g, rng):
    for k in range(rng.randint(2, 4)):
        s = rng.choice([-1, 1])
        y = rng.uniform(1.8, max(2.0, min(g["top"] - 0.5, 8.0)))
        z = rng.uniform(-g["hd"] * 0.7, g["hd"] * 0.7)
        a = (s * (g["hw"] + 0.05), y, z)
        b = (s * (g["hw"] + 0.6), 0.05, z + rng.uniform(-1.0, 1.0))
        mid = ((a[0] + b[0]) / 2 + s * 0.2, y * 0.35, (a[2] + b[2]) / 2)
        m.merge(_strut(a, mid, 0.06, "cable"))
        m.merge(_strut(mid, b, 0.06, "cable"))


def o_pods(m, rec, g, rng):
    for k in range(rng.randint(1, 3)):
        s = rng.choice([-1, 1])
        y = rng.uniform(1.5, max(1.6, min(g["top"] - 1.0, 9.0)))
        z = rng.uniform(-g["hd"] * 0.6, g["hd"] * 0.6)
        m.merge(sphere(0.7, rng.choice(["flesh_red", "veined", "flesh_bruise"]), 4, 8,
                       (s * (g["hw"] + 0.35), y, z), (0.8, 1.0, 0.9)))
        m.merge(box(0.6, 0.15, 0.15, "cyber_plate", center=(s * (g["hw"] + 0.05), y, z)))


def o_optics(m, rec, g, rng):
    for k in range(2):
        s = -1 if k == 0 else 1
        y = min(g["top"] - 1.0, 4.0 + k * 2.0)
        m.merge(sphere(0.3, "optic", 4, 8, (s * g["hw"] * 0.5, y, g["hd"] + 0.15)))


def o_pipes(m, rec, g, rng):
    if g.get("open"):
        return
    for s in (-1, 1):
        x = s * (g["hw"] + 0.15)
        m.merge(cylinder(0.14, 0.14, min(g["top"], 12.0), "gunmetal", 6, "y", (x, min(g["top"], 12.0) / 2,
                                                                             -g["hd"] * 0.4)))
    m.merge(cylinder(0.12, 0.12, 2 * g["hw"], "gunmetal", 6, "x", (0.0, 2.8, -g["hd"] - 0.15)))


def o_notches(m, rec, g, rng):
    for k in range(int(g["top"] // ST.STOREY)):
        m.merge(box(0.4, 0.4, 0.06, rec["glow"] or rec["trim"], center=(0.0, k * ST.STOREY + 2.6, g["hd"] + 0.04)))


def o_lattice(m, rec, g, rng):
    if g.get("open"):
        return
    top = g["top"]
    for sx in (-1, 1):
        for sz in (-1, 1):
            x, z = sx * (g["hw"] + 0.2), sz * (g["hd"] + 0.2)
            m.merge(box(0.18, top, 0.18, rec["trim"], center=(x, top / 2, z)))
    for k in range(int(top // 6)):
        y0, y1 = k * 6 + 0.3, k * 6 + 5.7
        for sz in (-1, 1):
            z = sz * (g["hd"] + 0.2)
            m.merge(_strut((-g["hw"] - 0.2, y0, z), (g["hw"] + 0.2, y1, z), 0.06, rec["trim"]))


def o_solar(m, rec, g, rng):
    if g.get("open") or g.get("slope"):
        return
    x, z, a, b = g.get("crown", (0.0, 0.0, g["hw"] * 0.8, g["hd"] * 0.8))
    for k in (-1, 1):
        m.merge(box(a * 0.9, 0.06, b * 0.8, "solar_panel").transformed(
            _at(x + k * a * 0.5, g["top"] + 0.5, z, 0.0, 0.3)))
        m.merge(box(0.1, 0.5, 0.1, rec["trim"], center=(x + k * a * 0.5, g["top"] + 0.25, z)))


def o_arches(m, rec, g, rng):
    z = g["front"] + 0.1
    for k in range(7):
        a0, a1 = math.pi * k / 7, math.pi * (k + 1) / 7
        p0 = (math.cos(a0) * (DOOR_W / 2 + 0.2), DOOR_H + math.sin(a0) * 0.7, z)
        p1 = (math.cos(a1) * (DOOR_W / 2 + 0.2), DOOR_H + math.sin(a1) * 0.7, z)
        m.merge(_strut(p0, p1, 0.1, rec["trim"]))


def o_crescent(m, rec, g, rng):
    """A gold crescent on top."""
    x, z = (g["crown"][0], g["crown"][1]) if "crown" in g else (0.0, 0.0)
    y = g["top"] + 0.2
    m.merge(cylinder(0.08, 0.08, 1.0, rec["trim"], 6, "y", (x, y + 0.5, z)))
    pts = [(x + math.cos(a) * 0.8, y + 1.6 + math.sin(a) * 0.8, z) for a in
           [math.pi * (0.15 + 0.7 * t / 8) + math.pi for t in range(9)]]
    pts = [(p[0], 2 * (y + 1.6) - p[1], p[2]) for p in pts]   # horns up
    for a, b in zip(pts, pts[1:]):
        m.merge(_strut(a, b, 0.1, rec["trim"]))


ORNAMENTS = {"banners": o_banners, "hide_flaps": o_hide_flaps, "chimney": o_chimney, "shutters": o_shutters,
             "rings": o_rings, "antenna": o_antenna, "ribs": o_ribs, "eyes": o_eyes, "veins": o_veins,
             "cables": o_cables, "pods": o_pods, "optics": o_optics, "pipes": o_pipes, "notches": o_notches,
             "lattice": o_lattice, "solar": o_solar, "arches": o_arches, "crescent": o_crescent}
SKIP = {  # ornaments a shape does without
    "tent": {"rings", "lattice", "solar", "pipes", "ribs"}, "pavilion": {"rings", "ribs", "eyes", "lattice", "pipes"},
    "monument": {"banners", "rings", "lattice", "solar", "pipes", "ribs", "eyes", "cables", "pods", "arches"},
    "pad": {"banners", "rings", "ribs", "eyes", "veins", "cables", "pods", "optics", "pipes", "lattice", "solar",
            "arches", "crescent", "notches", "chimney"},
}


# --------------------------------------------------------------------------- the assets

def building(variant="dwelling", seed=0, race="humanoid", era="tribal", floors=0):
    """A building of a race's settlement (see the module docstring)."""
    era = ST.era_for(race, era, variant)    # a port before they fly: the first era that has one
    rec = dict(ST.recipe(race, era, variant), race=race, era=era)
    rng = H.rng_for("settlement", variant, race, era, seed)
    n = ST.floors_for(rec, floors)
    j = rng.uniform(0.92, 1.0)
    w, d = rec["w"] * j, rec["d"] * rng.uniform(0.92, 1.0)
    if rec["shape"] in ("tent", "hut", "dome"):
        d = w
    body = Mesh()
    with uv_density(1.0):
        g = SHAPES[rec["shape"]](body, rec, w, d, n, rng)
        if not g.get("open") and g.get("solid_door", True):
            dz = g["front"] + 0.04
            body.merge(box(DOOR_W, DOOR_H, 0.12, rec["door"], center=(0.0, g["y0"] + DOOR_H / 2, dz)))
            body.merge(box(DOOR_W + 0.3, 0.2, 0.2, rec["trim"], center=(0.0, g["y0"] + DOOR_H + 0.1, dz)))
        orn = Mesh()
        for o in rec["ornaments"]:
            if o not in SKIP.get(rec["shape"], ()):
                ORNAMENTS[o](orn, rec, g, rng)
    m = H.model(f"settlement_{race}_{era}_{variant}_{seed}", "building", LAYOUT, variant=variant)
    m.add("body", body)
    if orn.tris:
        m.add("trim", orn)
    if g.get("open"):
        asm.box_collider(m, "body", (-g["hw"], 0.0, -g["hd"]), (g["hw"], 0.4, g["hd"]))
    else:
        asm.box_collider(m, "body", (-g["hw"] * (0.85 if g["round"] else 1.0), 0.0,
                                     -g["hd"] * (0.85 if g["round"] else 1.0)),
                         (g["hw"] * (0.85 if g["round"] else 1.0), g["top"], g["hd"] * (0.85 if g["round"] else 1.0)))
    m.meta["settlement"] = {"race": race, "era": era, "kind": variant, "shape": rec["shape"], "floors": n,
                            "height": round(g["top"], 2)}
    m.meta.setdefault("spots", {})["door"] = [[0.0, 0.0, round(g["front"] + 1.5, 3), round(math.pi, 4)]]
    if "pad" in g:
        x, y, z, r = g["pad"]
        m.meta["spots"]["pad"] = [[x, y, z, round(math.pi, 4)]]
        m.meta["settlement"]["pad_radius"] = round(r, 2)
    return m


def prop(variant="lamp", seed=0, race="humanoid", era="tribal"):
    """A prop of a race's settlement: lamp, well, totem, stall, crates, fire_pit, banner, fence."""
    ST.check(race, era)
    rec = dict(ST.ARCH[race][era], race=race, era=era)
    rng = H.rng_for("settlement-prop", variant, race, era, seed)
    tribal = era == "tribal"
    glow = rec["glow"] or "glow_pod"
    b = Mesh()
    if variant == "lamp":
        h = 2.6 if tribal else 4.0
        b.merge(cylinder(0.08 if tribal else 0.1, 0.06, h, rec["trim"], 6, "y", (0.0, h / 2, 0.0)))
        if tribal:
            b.merge(box(0.45, 0.35, 0.45, rec["base"], center=(0.0, h + 0.1, 0.0), top=(1.3, 1.3)))
            b.merge(sphere(0.2, "glow_pod", 3, 6, (0.0, h + 0.38, 0.0)))
        else:
            b.merge(box(0.9, 0.12, 0.3, rec["trim"], center=(0.35, h, 0.0)))
            b.merge(box(0.4, 0.15, 0.3, glow, center=(0.7, h - 0.12, 0.0)))
    elif variant == "well":
        if tribal:
            b.merge(cylinder(1.0, 1.0, 0.8, rec["base"], 10, "y", (0.0, 0.4, 0.0)))
            b.merge(cylinder(0.75, 0.75, 0.05, "mud", 10, "y", (0.0, 0.78, 0.0)))
            for x in (-0.9, 0.9):
                b.merge(box(0.12, 1.8, 0.12, rec["trim"], center=(x, 1.6, 0.0)))
            b.merge(box(2.0, 0.12, 0.12, rec["trim"], center=(0.0, 2.5, 0.0)))
        else:
            b.merge(cylinder(1.8, 1.9, 0.6, rec["base"], 14, "y", (0.0, 0.3, 0.0)))
            b.merge(cylinder(1.55, 1.55, 0.05, glow if era != "modern" else "glass", 14, "y", (0.0, 0.58, 0.0)))
            b.merge(cylinder(0.3, 0.2, 2.2, rec["wall"], 8, "y", (0.0, 1.4, 0.0)))
            b.merge(sphere(0.4, rec["trim"], 4, 8, (0.0, 2.6, 0.0)))
    elif variant == "totem":
        if tribal:
            mat = "biomech_bone" if race == "horror" else "dark_wood" if race == "furrian" else "stone_carved"
            for k in range(3):
                b.merge(box(0.6, 0.9, 0.6, mat, center=(0.0, 0.45 + k * 0.9, 0.0)))
                b.merge(box(0.4, 0.12, 0.1, rec["trim"], center=(0.0, 0.6 + k * 0.9, 0.32)))
            if race == "horror":
                b.merge(sphere(0.3, "eye_cluster", 3, 6, (0.0, 2.95, 0.0)))
        else:  # a sign pillar with a screen
            b.merge(box(0.6, 2.6, 0.4, rec["wall"], center=(0.0, 1.3, 0.0)))
            b.merge(box(0.5, 0.9, 0.05, "screen" if era == "modern" else glow, center=(0.0, 1.8, 0.21)))
    elif variant == "stall":
        b.merge(box(2.0, 0.95, 0.9, {"default": rec["trim"], "top": "cloth_woven"}, center=(0.0, 0.475, 0.0)))
        for x in (-0.9, 0.9):
            b.merge(box(0.08, 2.4, 0.08, rec["trim"], center=(x, 1.2, -0.4)))
        b.merge(box(2.3, 0.06, 1.3, rng.choice(CLOTHS) if tribal else rec["roof"], center=(0.0, 2.4, 0.0)))
        b.merge(box(0.5, 0.3, 0.4, rng.choice(["amber", "fur_sand", "glow_pod", "ore_copper"]),
                    center=(-0.4, 1.1, 0.0)))
    elif variant == "crates":
        mat = "wood_light" if tribal else rec["trim"]
        for k, (x, y, z) in enumerate(((0, 0.4, 0), (0.85, 0.4, 0.1), (0.4, 1.2, 0.05))):
            b.merge(box(0.8, 0.8, 0.8, mat, center=(x - 0.4, y, z)).transformed(rot_y(rng.uniform(-0.2, 0.2))))
    elif variant == "fire_pit":
        for k in range(8):
            a = k * math.pi / 4
            b.merge(box(0.4, 0.3, 0.3, rec["base"]).transformed(_at(math.cos(a) * 0.8, 0.15, math.sin(a) * 0.8, -a)))
        b.merge(sphere(0.45, glow if not tribal else "glow_pod", 3, 8, (0.0, 0.1, 0.0), (1.0, 0.6, 1.0)))
    elif variant == "banner":
        b.merge(cylinder(0.07, 0.07, 4.0, rec["trim"], 6, "y", (0.0, 2.0, 0.0)))
        b.merge(box(1.0, 1.8, 0.04, rng.choice(CLOTHS), center=(0.55, 3.0, 0.0)))
    elif variant == "fence":
        if tribal:
            mat = "biomech_bone" if race == "horror" else "logs" if race == "furrian" else rec["base"]
            for k in range(7):
                b.merge(box(0.3, 1.8 + 0.2 * (k % 2), 0.3, mat, center=(-1.8 + k * 0.6, 0.95, 0.0)))
        else:
            for x in (-1.9, 0.0, 1.9):
                b.merge(box(0.15, 1.2, 0.15, rec["trim"], center=(x, 0.6, 0.0)))
            b.merge(box(4.0, 0.1, 0.08, glow if era != "modern" else rec["trim"], center=(0.0, 1.05, 0.0)))
            b.merge(box(4.0, 0.1, 0.08, rec["trim"], center=(0.0, 0.5, 0.0)))
    else:
        raise ValueError(f"unknown settlement prop {variant!r}: use one of {ST.PROPS}")
    m = H.one(f"settlement_{race}_{era}_{variant}_{seed}", b, "prop", LAYOUT, variant=variant)
    lo, hi = b.bounds()
    asm.box_collider(m, "body", (lo[0], 0.0, lo[2]), (hi[0], hi[1], hi[2]))
    m.meta["settlement"] = {"race": race, "era": era, "kind": variant}
    return m


PARAMS = {"race": Param("humanoid", doc="whose settlement (procibattle.space.RACES)", choices=ST.RACES),
          "era": Param("tribal", doc="how far they have come (procibattle.civ.ERAS)", choices=ST.ERAS)}
register("settlement", "building", building, ST.KINDS, ("building", "settlement", "alien"), LAYOUT,
         params=dict(PARAMS, floors=Param(0, 0, 40, "storeys (0: the fewest the kind has; clamped to its range)")))
register("settlement", "prop", prop, ST.PROPS, ("prop", "settlement", "alien"), LAYOUT, params=dict(PARAMS))
