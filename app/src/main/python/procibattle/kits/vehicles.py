"""Vehicles: bicycles, motorbikes, trucks and trailers in the "garage" atlas
(all invented designs):

  vehicles/bicycle    road, mountain, bmx, city (fenders, rack, basket and
                      lamp) and cargo (a box in front of the rider)
  vehicles/motorbike  sport (full fairing), cruiser (a V-twin, a long fork),
                      dirt, scooter, moped, touring (fairing, panniers, top
                      box) and sidecar
  vehicles/truck      semi tractor (a long nose and a sleeper), cab-over,
                      dump, tow, refuse, flatbed, step van, camper van,
                      ice-cream van and food truck
  vehicles/trailer    box, reefer, tanker, flatbed, logging and car carrier
                      semi-trailers

Moving parts are joints in meta["joints"]: every wheel spins (about x),
handlebars and front wheels steer (about the steering axis), bicycle cranks
turn, and the working parts move: a dump bed tips, a tow boom lifts, a
refuse hopper swings up, serving hatches open and a car carrier's upper deck
lowers. Clips: idle, drive (wheels and cranks), left and right (driving,
steered) and, where there is one, the working part's clip ("tip", "lift",
"serve" or "lower").

Sockets: "rider" (kind "seat": drop a figure in figure's "ride" clip on
it; a scooter's rider sits upright, use "sit"), "passenger" and "sidecar"
where there are more seats, "grip_l"/"grip_r" (kind "grip") on handlebars,
"fifth_wheel" on tractors and "kingpin" under trailers (kind "hitch", face
to face: asm.attach(truck, "fifth_wheel", trailer, "kingpin")) and "cargo_*"
(kind "cargo") on decks. meta: wheels, wheel_radius, wheelbase, seat_height,
top_speed (m/s) and a box collider.
"""

import copy
import math

from .. import assembly as asm
from .. import beast
from .. import shapes as S
from ..mesh import Mesh, Model, box, cylinder, extrude, rot_z, sphere
from ..registry import Param, register
from .items import hoop, rng_for

LAYOUT = "garage"
TAU = 2 * math.pi
SPIN = TAU / 10  # every wheel looks the same after a tenth of a turn (20 sides, 10 tread blocks)
PAINTS = ["car_red", "car_blue", "car_white", "car_black", "car_yellow", "car_silver", "car_green", "car_orange",
          "car_teal", "car_purple", "car_cream", "car_maroon"]


def _model(name, kind, **meta):
    return Model(name, {"atlas": LAYOUT, "kind": kind, **meta})


def _joint(m, part, axis, lo, hi, spin=None, role=None):
    j = {"part": part, "axis": axis, "type": "rotate", "range": [lo, hi]}
    if spin:
        j["spin"] = spin
    if role:
        j["role"] = role
    m.meta.setdefault("joints", []).append(j)


def _norm(v):
    k = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / k for c in v)


def _add(a, b, k=1.0):
    return tuple(x + y * k for x, y in zip(a, b))


def _bar(a, b, r, mat, sides=6):
    return beast.tube([a, b], [r, r], mat, sides)


def _path(points, r, mat, sides=6):
    return beast.tube(points, [r] * len(points), mat, sides)


def _pane(pts, mat, normal, off=0.006, thick=0.008):
    """A thin plate lying on a surface (glass, grilles, lamps, liveries), lifted
    `off` off it along `normal` so it never fights the surface beneath."""
    n = _norm(normal)
    top = [_add(p, n, off + thick) for p in pts]
    low = [_add(p, n, off) for p in pts]
    m = Mesh()
    c = [sum(p[i] for p in low) / len(low) for i in range(3)]
    m.poly(top, mat, outward=_add(c, n, -1.0))
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        m.poly([top[i], low[i], low[j], top[j]], mat, outward=_add(c, n, off + thick * 0.5))
    return m


def _side_pane(x, z0, z1, y0, y1, mat, slant=0.0, off=0.006):
    """A pane on a side face at x (sign gives the side), optionally with its front edge slanted back by `slant`."""
    s = 1 if x > 0 else -1
    pts = [(x, y0, z0), (x, y0, z1), (x, y1, z1 - slant), (x, y1, z0)]
    return _pane(pts, mat, (s, 0.0, 0.0), off)


def _front_pane(z, x0, x1, y0, y1, mat, off=0.006, s=1):
    pts = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    return _pane(pts, mat, (0.0, 0.0, s), off)


# --------------------------------------------------------------------------- wheels

def wheel(r, w, kind="car", tread="tyre_road", rim="chrome", spokes=0, dual=False):
    """A wheel about the x axis: a rounded tyre (tread on the crown, rubber
    walls) on a rim: "car" and "truck" a dished disc with a hub and nuts,
    "moto" five cast spokes and a brake disc, "bike" a thin rim, a hub and
    wire spokes (20)."""
    frac = {"bike": 0.09, "wire": 0.24, "moto": 0.26, "car": 0.34, "truck": 0.36}[kind]
    t = r * frac
    ri = r - t
    prof = [(ri, -w * 0.42), (r - t * 0.25, -w * 0.5), (r - t * 0.03, -w * 0.42), (r, -w * 0.3),
            (r, w * 0.3), (r - t * 0.03, w * 0.42), (r - t * 0.25, w * 0.5), (ri, w * 0.42)]
    m = S.lathe(prof, 20, "rubber", [None, None, None, tread, None, None, None], caps=False, follow=True)
    if kind in ("bike", "wire"):
        heavy = kind == "wire"
        m.merge(hoop(ri, max(0.006, w * 0.18) if not heavy else 0.014, rim, 0.0, 20, "y"))
        hub_r = 0.022 if not heavy else 0.06
        m.merge(cylinder(hub_r, hub_r, w * (1.6 if not heavy else 1.1), rim if not heavy else "brushed_alu", 10, "y"))
        for k in range(20):  # spokes alternate between the two hub flanges
            a = TAU * k / 20
            side = 1 if k % 2 else -1
            hub = (hub_r * math.cos(a + 0.3), side * w * (0.7 if not heavy else 0.45), hub_r * math.sin(a + 0.3))
            out = (ri * math.cos(a), 0.0, ri * math.sin(a))
            m.merge(_bar(hub, out, 0.0025 if not heavy else 0.0035, "steel", 3))
        if heavy:
            m.merge(cylinder(ri * 0.55, ri * 0.55, 0.008, "disc_brake", 20, "y", (0.0, w * 0.4, 0.0),
                             cap_mats=("disc_brake", "disc_brake")))
    elif kind == "moto":
        m.merge(S.lathe([(ri * 0.86, -w * 0.38), (ri, -w * 0.42), (ri, w * 0.42), (ri * 0.86, w * 0.38),
                         (ri * 0.86, -w * 0.38)], 20, rim, caps=False, follow=True))
        for k in range(5):
            a = TAU * k / 5
            out = (ri * 0.95 * math.cos(a), 0.0, ri * 0.95 * math.sin(a))
            m.merge(_bar((0.0, 0.0, 0.0), out, w * 0.09, rim, 5))
        m.merge(cylinder(r * 0.16, r * 0.16, w * 0.75, "brushed_alu", 10, "y"))
        m.merge(cylinder(ri * 0.8, ri * 0.8, 0.01, "disc_brake", 20, "y", (0.0, w * 0.42, 0.0),
                         cap_mats=("disc_brake", "disc_brake")))
    else:
        depth = w * 0.3
        disc = [(0.0, -depth), (ri * 0.95, -depth), (ri, -w * 0.42), (ri, w * 0.42), (ri * 0.92, w * 0.38),
                (ri * 0.55, w * 0.2), (ri * 0.3, w * 0.24), (0.0, w * 0.26)]
        m.merge(S.lathe(disc, 20, rim, caps=False, follow=True))
        for k in range(10):  # the nuts (10, so the wheel still repeats every tenth of a turn)
            a = TAU * k / 10
            m.merge(cylinder(r * 0.03, r * 0.03, 0.03, "chrome", 6, "y",
                             (ri * 0.4 * math.cos(a), w * 0.23, ri * 0.4 * math.sin(a))))
        m.merge(cylinder(ri * 0.22, ri * 0.15, w * 0.12, "chrome", 10, "y", (0.0, w * 0.3, 0.0)))
    if dual:  # twin tyres: a second one inboard
        inner = wheel(r, w, kind, tread, rim)
        from ..mesh import translate
        m.merge(inner.transformed(translate(0.0, -w * 1.08, 0.0)))
    return m.transformed(rot_z(-math.pi / 2))  # the axle along x


def _wheel_part(m, name, mesh, at, parent):
    m.add(name, mesh, at, parent=parent)
    _joint(m, name, "x", 0.0, 0.0, spin=SPIN, role="wheel")
    m.meta.setdefault("wheels", []).append(name)


# --------------------------------------------------------------------------- bicycles

BIKES = {  # rear r, front r, tyre width, wheelbase, tread, size, frame
    "road": (0.34, 0.34, 0.028, 1.0, "tyre_road", 1.0, "diamond"),
    "mountain": (0.37, 0.37, 0.06, 1.12, "tyre_knobby", 1.0, "sloping"),
    "bmx": (0.25, 0.25, 0.05, 0.92, "tyre_knobby", 0.72, "bmx"),
    "city": (0.34, 0.34, 0.04, 1.08, "tyre_road", 1.0, "step"),
    "cargo": (0.34, 0.25, 0.045, 1.95, "tyre_road", 1.0, "cargo"),
}


def bicycle(variant="road", seed=0, paint="any"):
    rng = rng_for("vehicles-bicycle", variant, seed)
    rr, rf, w, wb, tread, k, frame = BIKES[variant]
    paint = paint if paint in PAINTS else rng.pick(PAINTS)
    m = _model(f"bicycle_{variant}_{seed}", "vehicle", vehicle="bicycle", variant=variant, paint=paint)
    body = Mesh()
    tube_r = 0.018 if variant != "mountain" else 0.022
    ra = (0.0, rr, -wb / 2)
    fa = (0.0, rf, wb / 2)
    bb = (0.0, rr - (0.06 if frame != "bmx" else -0.02), ra[2] + 0.42 * k)
    st = _add(bb, (0.0, 0.52 * k if frame != "bmx" else 0.24, -0.16 * k))
    rake = 0.3
    d = (0.0, math.cos(rake), -math.sin(rake))
    fork_len = rf + 0.08 if variant != "mountain" else rf + 0.16
    if frame == "cargo":  # the head sits far forward over the small wheel
        fork_len = rf + 0.2
    hb = _add(fa, d, fork_len)
    ht = _add(hb, d, 0.15 * k)
    # the frame
    if frame in ("diamond", "sloping", "bmx"):
        top_from = _add(st, (0.0, -0.06 if frame == "diamond" else -0.16 * k, 0.02))
        body.merge(_bar(top_from, _add(ht, d, -0.02), tube_r, paint))
        body.merge(_bar(bb, hb, tube_r * 1.25, paint))
    elif frame == "step":  # a low swooping down tube and a second tube below it
        mid = _add(bb, (0.0, 0.08, 0.3))
        body.merge(_path([bb, mid, _add(hb, d, 0.02)], tube_r * 1.3, paint))
        body.merge(_path([_add(st, (0.0, -0.3, 0.06)), _add(mid, (0.0, 0.18, 0.05)), _add(hb, d, 0.1)], tube_r, paint))
    else:  # cargo: a long low beam to the head, the box on it
        low = _add(bb, (0.0, -0.05, 0.25))
        front = (0.0, rf + 0.08, fa[2] - 0.35)
        body.merge(_path([bb, low, front, hb], tube_r * 1.4, paint))
        body.merge(_bar(_add(st, (0.0, -0.1, 0.0)), _add(low, (0.0, 0.05, 0.0)), tube_r, paint))
        z0, z1 = low[2] + 0.12, front[2] - 0.02
        bx = box(0.62, 0.45, z1 - z0, {"default": "wood_light", "top": "wood_light"},
                 center=(0.0, low[1] + 0.3, (z0 + z1) / 2))
        body.merge(bx)
        body.merge(box(0.56, 0.02, z1 - z0 - 0.06, "planks", center=(0.0, low[1] + 0.535, (z0 + z1) / 2)))
        asm.add_socket(m, "cargo_box", (0.0, low[1] + 0.12, (z0 + z1) / 2), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0),
                       part="frame", size=0.5, kind="cargo")
    body.merge(_bar(bb, st, tube_r * 1.1, paint))
    body.merge(_bar(hb, ht, tube_r * 1.5, paint))  # the head tube
    for s in (1, -1):  # chain and seat stays to the rear axle
        body.merge(_bar(_add(bb, (s * 0.03, 0.0, -0.02)), (s * 0.06, ra[1], ra[2]), tube_r * 0.7, paint))
        body.merge(_bar(_add(st, (s * 0.02, -0.05, 0.0)), (s * 0.06, ra[1], ra[2]), tube_r * 0.6, paint))
    body.merge(cylinder(0.03, 0.03, 0.08, "brushed_alu", 8, "x", bb))  # the bottom bracket shell
    # seat post and saddle
    post_top = _add(st, (0.0, 0.14 * k, -0.045 * k))
    body.merge(_bar(st, post_top, 0.012, "brushed_alu"))
    saddle_mat = "leather" if variant == "city" else "seat_vinyl"
    sw = 0.16 if variant in ("city", "cargo") else 0.12
    body.merge(box(sw, 0.05, 0.26, saddle_mat, center=_add(post_top, (0.0, 0.03, 0.02)), top=(0.85, 0.95)))
    body.merge(box(sw * 0.4, 0.04, 0.1, saddle_mat, center=_add(post_top, (0.0, 0.035, 0.17)), top=(0.7, 0.9)))
    seat = _add(post_top, (0.0, 0.055, 0.02))
    # the rear cog and chain
    cog = (-0.07, ra[1], ra[2])
    body.merge(cylinder(0.045, 0.045, 0.012, "steel", 10, "x", cog))
    for dy in (0.075, -0.075):
        a, b = (-0.07, bb[1] + dy * 1.25, bb[2]), (-0.07, ra[1] + dy * 0.6, ra[2])
        body.merge(_bar(a, b, 0.006, "bike_chain", 4))
    if variant == "city":  # fenders, a rear rack, a chain guard
        body.merge(_fender(rr, w * 2.2, ra, -2.3, 0.4, "car_silver"))
        rack_y = rr * 2 + 0.06
        body.merge(box(0.16, 0.015, 0.36, "steel", center=(0.0, rack_y, ra[2] + 0.02)))
        for s in (1, -1):
            body.merge(_bar((s * 0.07, rack_y, ra[2] + 0.18), (s * 0.06, ra[1], ra[2]), 0.006, "steel", 4))
            body.merge(_bar((s * 0.07, rack_y, ra[2] - 0.15), (s * 0.06, ra[1], ra[2]), 0.006, "steel", 4))
        body.merge(box(0.012, 0.12, 0.5, paint, center=(-0.085, bb[1] + 0.02, (bb[2] + ra[2]) / 2 + 0.05)))
        asm.add_socket(m, "cargo_rack", (0.0, rack_y + 0.01, ra[2]), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="frame",
                       size=0.3, kind="cargo")
    if variant == "bmx":  # axle pegs
        for s in (1, -1):
            body.merge(cylinder(0.018, 0.018, 0.1, "chrome", 8, "x", (s * 0.11, ra[1], ra[2])))
    m.add("frame", body)
    _wheel_part(m, "wheel_r", wheel(rr, w, "bike", tread, "brushed_alu"), ra, "frame")
    # cranks: the chainring, arms and pedals turn at the bottom bracket
    cr = Mesh()
    cr.merge(cylinder(0.1 * k, 0.1 * k, 0.008, "steel", 20, "x", (-0.06, 0.0, 0.0)))
    cr.merge(hoop(0.1 * k, 0.006, "bike_chain", 0.0, 20, "x", (-0.06, 0.0, 0.0)))
    arm = 0.17 * k
    for s, sign in ((-1, 1), (1, -1)):
        cr.merge(box(0.015, arm, 0.03, "brushed_alu", center=(s * 0.085, sign * arm / 2, 0.0)))
        cr.merge(box(0.1, 0.02, 0.07, "plastic_black", center=(s * 0.14, sign * arm, 0.0)))
    m.add("cranks", cr, bb, parent="frame")
    _joint(m, "cranks", "x", 0.0, 0.0, spin=math.pi, role="crank")
    # steering: a head part along the steering axis, the fork turning in it
    m.add("head", Mesh(), hb, (-rake, 0.0, 0.0), parent="frame")
    fk = Mesh()
    off = 0.045
    axle = (0.0, -fork_len, off)
    fork_w = w * 0.9 + 0.03
    for s in (1, -1):
        leg_top = (s * fork_w, -0.04, 0.0)
        if variant == "mountain":  # suspension stanchions and lowers
            fk.merge(_bar(leg_top, (s * fork_w, -fork_len * 0.45, off * 0.5), 0.016, "chrome"))
            fk.merge(_bar((s * fork_w, -fork_len * 0.45, off * 0.5), (s * fork_w, -fork_len, off), 0.022, "paint_black"))
        else:
            fk.merge(_bar(leg_top, (s * fork_w, -fork_len, off), 0.012, paint, 5))
    fk.merge(box(fork_w * 2 + 0.04, 0.04, 0.05, paint, center=(0.0, -0.04, 0.0)))
    stem_top = (0.0, 0.15 * k + 0.06, 0.07)
    fk.merge(_bar((0.0, 0.15 * k - 0.02, 0.0), stem_top, 0.014, "brushed_alu"))
    half = {"road": 0.21, "mountain": 0.36, "bmx": 0.3, "city": 0.3, "cargo": 0.32}[variant]
    if variant == "road":  # drops: forward, down and back
        for s in (1, -1):
            fk.merge(_path([(0.0, stem_top[1], stem_top[2]), (s * half, stem_top[1], stem_top[2]),
                            (s * half, stem_top[1] + 0.02, stem_top[2] + 0.09), (s * half, stem_top[1] - 0.1, stem_top[2] + 0.1),
                            (s * half, stem_top[1] - 0.13, stem_top[2] + 0.02)], 0.012, "grip_rubber", 5))
        grips = [(s * half, stem_top[1], stem_top[2] + 0.06) for s in (1, -1)]
    else:
        lift = 0.14 if variant == "bmx" else 0.05 if variant == "city" else 0.0
        back = -0.12 if variant == "city" else 0.0
        bar_pts = [(half, stem_top[1] + lift, stem_top[2] + back), (half * 0.4, stem_top[1] + lift * 0.8, stem_top[2]),
                   (0.0, stem_top[1], stem_top[2]), (-half * 0.4, stem_top[1] + lift * 0.8, stem_top[2]),
                   (-half, stem_top[1] + lift, stem_top[2] + back)]
        fk.merge(_path(bar_pts, 0.011, "steel" if variant != "bmx" else "chrome", 6))
        if variant == "bmx":
            fk.merge(_bar((-half * 0.45, stem_top[1] + lift * 0.55, stem_top[2]),
                          (half * 0.45, stem_top[1] + lift * 0.55, stem_top[2]), 0.009, "chrome"))
        for s in (1, -1):
            p = bar_pts[0 if s > 0 else -1]
            fk.merge(cylinder(0.017, 0.017, 0.12, "grip_rubber", 8, "x", (p[0] - s * 0.06, p[1], p[2])))
        grips = [(s * (half - 0.06), bar_pts[0][1], bar_pts[0][2]) for s in (1, -1)]
    if variant == "city":  # a basket on the bars, a lamp and a front fender
        fk.merge(_basket((0.0, stem_top[1] - 0.12, stem_top[2] + 0.2), 0.36, 0.24, 0.26))
        fk.merge(cylinder(0.035, 0.03, 0.06, "chrome", 10, "z", (0.0, -0.12, 0.08), cap_mats=("chrome", "headlamp")))
        fk.merge(_fender(rf, w * 2.2, axle, -0.6, 1.6, "car_silver"))
        asm.add_socket(m, "cargo_basket", (0.0, stem_top[1] - 0.22, stem_top[2] + 0.2), (0.0, 1.0, 0.0),
                       (0.0, 0.0, 1.0), part="fork", size=0.3, kind="cargo")
    m.add("fork", fk, (0.0, 0.0, 0.0), parent="head")
    _joint(m, "fork", "y", -0.7, 0.7, role="steer")
    _wheel_part(m, "wheel_f", wheel(rf, w, "bike", tread, "brushed_alu"), axle, "fork")
    for s, g in zip(("l", "r"), grips):
        asm.add_socket(m, f"grip_{s}", g, (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="fork", size=0.05, kind="grip")
    asm.add_socket(m, "rider", seat, (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="frame", size=0.25, kind="seat")
    return _finish(m, wb, rr, seat[1], {"road": 12, "mountain": 9, "bmx": 8, "city": 6, "cargo": 5}[variant],
                   0.6, ra[2] - rr, fa[2] + rf)


def _fender(r, w, axle, a0, a1, mat, gap=0.035, thick=0.015):
    """A mudguard arc over a wheel about x, from angle a0 to a1 (0 is straight up, positive forward)."""
    m = Mesh()
    n = 10
    ri = r + gap
    ro = ri + thick
    x0 = axle[0]
    pts = []
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        pts.append((math.sin(a), math.cos(a)))
    for (s0, c0), (s1, c1) in zip(pts, pts[1:]):
        quad_o = [(x0 - w / 2, axle[1] + c0 * ro, axle[2] + s0 * ro), (x0 + w / 2, axle[1] + c0 * ro, axle[2] + s0 * ro),
                  (x0 + w / 2, axle[1] + c1 * ro, axle[2] + s1 * ro), (x0 - w / 2, axle[1] + c1 * ro, axle[2] + s1 * ro)]
        quad_i = [(x, axle[1] + (y - axle[1]) * ri / ro, axle[2] + (z - axle[2]) * ri / ro) for x, y, z in quad_o]
        m.poly(quad_o, mat, outward=(x0, axle[1], axle[2]))
        m.poly(list(reversed(quad_i)), mat, outward=(x0, axle[1] + c0 * 9, axle[2] + s0 * 9))
        for e in ((0, 3), (1, 2)):
            m.poly([quad_o[e[0]], quad_o[e[1]], quad_i[e[1]], quad_i[e[0]]], mat,
                   outward=(x0 - (quad_o[e[0]][0] - x0) * 5, axle[1] + c0 * r, axle[2] + s0 * r))
    for (s0, c0), quad_end in ((pts[0], True), (pts[-1], False)):  # close the two ends
        o0 = (x0 - w / 2, axle[1] + c0 * ro, axle[2] + s0 * ro)
        o1 = (x0 + w / 2, axle[1] + c0 * ro, axle[2] + s0 * ro)
        i1 = (x0 + w / 2, axle[1] + c0 * ri, axle[2] + s0 * ri)
        i0 = (x0 - w / 2, axle[1] + c0 * ri, axle[2] + s0 * ri)
        mid = pts[len(pts) // 2]
        m.poly([o0, o1, i1, i0], mat, outward=(x0, axle[1] + mid[1] * r, axle[2] + mid[0] * r))
    return m


def _basket(c, w, d, h):
    m = Mesh()
    cx, cy, cz = c
    m.merge(box(w, 0.01, d, "wood_light", center=(cx, cy - h / 2, cz)))
    for k in range(7):  # wicker uprights and three rings
        t = k / 6
        for s in (1, -1):
            m.merge(box(0.008, h, 0.008, "wood_light", center=(cx - w / 2 + w * t, cy, cz + s * d / 2)))
        m.merge(box(0.008, h, 0.008, "wood_light", center=(cx + w / 2 * (1 if k % 2 else -1), cy, cz - d / 2 + d * t)))
    for y in (-0.3, 0.1, 0.5):  # woven rings round it
        for s in (1, -1):
            m.merge(box(w + 0.012, 0.018, 0.012, "wood_light", center=(cx, cy + h * y, cz + s * d / 2)))
            m.merge(box(0.012, 0.018, d + 0.012, "wood_light", center=(cx + s * w / 2, cy + h * y, cz)))
    return m


def _finish(m, wb, r, seat_y, top_speed, width, z0, z1):
    (x0, y0, zz0), (x1, y1, zz1) = m.world_mesh().bounds()
    m.meta.update(wheelbase=round(wb, 3), wheel_radius=round(r, 3), seat_height=round(seat_y, 3),
                  top_speed=top_speed, height=round(y1, 3), footprint=[round(x1 - x0, 3), round(zz1 - zz0, 3)])
    m.meta["colliders"] = [{"type": "box", "part": next(iter(m.parts)), "center": [0.0, round(y1 / 2, 3),
                                                                                   round((zz0 + zz1) / 2, 3)],
                            "size": [round(x1 - x0, 3), round(y1, 3), round(zz1 - zz0, 3)]}]
    return m


# --------------------------------------------------------------------------- motorbikes

MOTOS = {  # rear r, front r, rear w, front w, wheelbase, rake, tread, rim, top speed
    "sport": (0.31, 0.3, 0.19, 0.12, 1.42, 0.42, "tyre_road", "moto", 75),
    "cruiser": (0.33, 0.34, 0.17, 0.12, 1.65, 0.55, "tyre_road", "car", 50),
    "dirt": (0.36, 0.38, 0.12, 0.09, 1.48, 0.47, "tyre_knobby", "wire", 40),
    "scooter": (0.2, 0.2, 0.11, 0.1, 1.3, 0.45, "tyre_road", "car", 25),
    "moped": (0.27, 0.27, 0.07, 0.07, 1.2, 0.42, "tyre_road", "wire", 13),
    "touring": (0.33, 0.33, 0.18, 0.13, 1.68, 0.5, "tyre_road", "moto", 55),
    "sidecar": (0.33, 0.34, 0.17, 0.12, 1.6, 0.52, "tyre_road", "car", 35),
}


def motorbike(variant="sport", seed=0, paint="any"):
    rng = rng_for("vehicles-motorbike", variant, seed)
    rr, rf, wr, wf, wb, rake, tread, rimk, top = MOTOS[variant]
    paint = paint if paint in PAINTS else rng.pick(PAINTS)
    m = _model(f"motorbike_{variant}_{seed}", "vehicle", vehicle="motorbike", variant=variant, paint=paint)
    body = Mesh()
    ra = (0.0, rr, -wb / 2)
    fa = (0.0, rf, wb / 2)
    d = (0.0, math.cos(rake), -math.sin(rake))
    fork_len = rf + {"dirt": 0.62, "cruiser": 0.62, "sidecar": 0.6, "scooter": 0.32}.get(variant, 0.42)
    hb = _add(fa, d, fork_len)
    ht = _add(hb, d, 0.16)
    pivot = (0.0, rr + 0.12, ra[2] + 0.55)
    rim_mat = "chrome" if variant in ("cruiser", "sidecar", "touring") else "brushed_alu" if rimk != "wire" else "steel"
    scoot = variant == "scooter"
    if not scoot:
        # the frame spine from the head to above the swingarm pivot, and the cradle under the engine
        spine_end = (0.0, pivot[1] + 0.32, pivot[2] - 0.05)
        body.merge(_path([ht, _add(ht, (0.0, -0.05, -0.25)), spine_end], 0.03, "gunmetal" if variant != "dirt" else paint))
        body.merge(_path([hb, (0.0, rr * 0.55, hb[2] - 0.2), (0.0, rr * 0.5, pivot[2] + 0.05), pivot], 0.024, "gunmetal"))
        body.merge(_bar(spine_end, pivot, 0.025, "gunmetal"))
        # swingarm and shock
        for s in (1, -1):
            body.merge(_bar((s * 0.08, pivot[1], pivot[2]), (s * 0.09, ra[1], ra[2]), 0.022, "brushed_alu"))
            body.merge(_bar((s * 0.09, ra[1] + 0.04, ra[2] + 0.1), (s * 0.08, spine_end[1] - 0.02, spine_end[2] - 0.18),
                            0.022, "chrome", 6))
        # the engine
        ez = pivot[2] + 0.3
        if variant in ("cruiser", "sidecar", "touring"):  # a V-twin with finned barrels
            body.merge(box(0.26, 0.24, 0.42, "gunmetal", center=(0.0, rr * 0.6 + 0.08, ez)))
            body.merge(cylinder(0.1, 0.1, 0.3, "chrome", 12, "x", (0.0, rr * 0.6 + 0.06, ez - 0.08)))
            for a in (0.45, -0.45):
                base = (0.0, rr * 0.6 + 0.2, ez + a * 0.1)
                top_ = _add(base, (0.0, 0.26 * math.cos(a), 0.26 * math.sin(a)))
                body.merge(beast.tube([base, top_], [0.075, 0.07], "engine_fins", 10))
                body.merge(cylinder(0.08, 0.08, 0.05, "chrome", 10, "y", _add(top_, (0.0, 0.025, 0.0))))
        elif variant == "sport":
            body.merge(box(0.3, 0.3, 0.46, "gunmetal", center=(0.0, rr * 0.6 + 0.12, ez), top=(0.8, 0.8)))
        else:  # a single upright cylinder
            body.merge(box(0.2, 0.2, 0.3, "gunmetal", center=(0.0, rr * 0.6 + 0.04, ez)))
            body.merge(cylinder(0.08, 0.08, 0.24, "brushed_alu", 12, "x", (0.0, rr * 0.6 + 0.02, ez - 0.04)))
            body.merge(beast.tube([(0.0, rr * 0.6 + 0.14, ez + 0.04), (0.0, rr * 0.6 + 0.36, ez + 0.1)], [0.07, 0.065],
                                  "engine_fins", 10))
        # exhaust
        ex_side = -1
        start = (ex_side * 0.06, rr * 0.6 + 0.18, ez + 0.15)
        if variant == "dirt":  # high and tucked under the seat
            pts = [start, (ex_side * 0.13, rr * 0.6 + 0.3, ez + 0.05), (ex_side * 0.14, pivot[1] + 0.3, pivot[2] - 0.2),
                   (ex_side * 0.14, pivot[1] + 0.38, ra[2] + 0.15)]
        else:
            pts = [start, (ex_side * 0.1, rr * 0.45, ez + 0.05), (ex_side * 0.14, rr * 0.5, pivot[2] - 0.1),
                   (ex_side * 0.15, rr * 0.75, ra[2] + 0.05)]
        body.merge(_path(pts, 0.03, "exhaust_pipe", 8))
        tail_dir = _norm((0.0, pts[-1][1] - pts[-2][1], pts[-1][2] - pts[-2][2]))
        body.merge(beast.tube([pts[-1], _add(pts[-1], tail_dir, 0.38)], [0.055, 0.05], "chrome", 10))
        if variant in ("cruiser", "sidecar", "touring"):
            pts2 = [(ex_side * 0.08, p[1] - 0.06, p[2]) for p in pts[1:]]
            body.merge(_path(pts2, 0.03, "exhaust_pipe", 8))
        # tank
        tank_c = _add(ht, (0.0, -0.06, -0.38))
        tw = {"sport": 0.34, "cruiser": 0.3, "sidecar": 0.3, "touring": 0.34, "dirt": 0.24, "moped": 0.18}[variant]
        body.merge(sphere(1.0, paint, 6, 12, center=tank_c, stretch=(tw / 2, 0.14, 0.3)))
        if variant in ("cruiser", "sidecar"):
            body.merge(cylinder(0.04, 0.04, 0.012, "chrome", 10, "y", _add(tank_c, (0.0, 0.14, 0.05))))  # the filler cap
        # seat and tail
        seat_z0, seat_z1 = tank_c[2] - 0.28, ra[2] + (0.15 if variant in ("cruiser", "sidecar") else 0.05)
        seat_y = tank_c[1] - (0.02 if variant not in ("cruiser", "sidecar") else 0.1)
        if variant == "dirt":
            seat_y = tank_c[1] + 0.02
            seat_z1 = ra[2] + 0.1
        seat_mat = "leather_quilt" if variant in ("cruiser", "sidecar", "touring") else "seat_vinyl"
        body.merge(box(0.26, 0.08, seat_z0 - seat_z1, seat_mat, center=(0.0, seat_y, (seat_z0 + seat_z1) / 2),
                       top=(0.85, 0.97)))
        body.merge(box(0.22, 0.12, seat_z0 - seat_z1 + 0.05, paint, center=(0.0, seat_y - 0.09, (seat_z0 + seat_z1) / 2 - 0.02),
                       top=(1.0, 0.95)))  # the side panels under the seat
        rider = (0.0, seat_y + 0.04, seat_z0 - 0.18)
        if variant == "sport":  # a tail hump and a full fairing with a screen
            body.merge(box(0.22, 0.14, 0.35, paint, center=(0.0, seat_y + 0.04, seat_z1 + 0.05), top=(0.5, 0.6)))
            nose = (0.0, ht[1] - 0.2, ht[2] + 0.42)
            body.merge(beast.tube([(0.0, ht[1] - 0.12, ht[2] - 0.12), (0.0, ht[1] - 0.15, ht[2] + 0.15), nose],
                                  [(0.2, 0.17), (0.19, 0.15), (0.07, 0.06)], paint, 10))  # the nose cowl
            body.merge(beast.tube([(0.0, rr * 0.75, pivot[2] + 0.25), (0.0, rr * 0.95, ez + 0.2),
                                   (0.0, ht[1] - 0.3, ht[2] + 0.05)], [(0.2, 0.12), (0.21, 0.18), (0.18, 0.12)],
                                  paint, 10))  # the lowers round the engine
            for sx in (1, -1):  # twin lamps in the nose
                body.merge(_pane([(sx * 0.03, ht[1] - 0.24, ht[2] + 0.36), (sx * 0.14, ht[1] - 0.2, ht[2] + 0.22),
                                  (sx * 0.13, ht[1] - 0.12, ht[2] + 0.24), (sx * 0.03, ht[1] - 0.14, ht[2] + 0.37)],
                                 "headlamp", (sx * 0.5, 0.1, 1.0), 0.004))
            body.merge(_pane([(-0.13, ht[1] + 0.0, ht[2] + 0.14), (0.13, ht[1] + 0.0, ht[2] + 0.14),
                              (0.08, ht[1] + 0.16, ht[2] - 0.08), (-0.08, ht[1] + 0.16, ht[2] - 0.08)], "glass",
                             (0.0, 0.8, 0.6), 0.0, 0.006))
            rider = (0.0, seat_y + 0.04, seat_z0 - 0.15)
        else:  # a rear fender
            body.merge(_fender(rr, wr + 0.05, ra, -1.7 if variant != "dirt" else -1.2, 0.5 if variant != "dirt" else 0.3,
                               paint if variant != "dirt" else "plastic_black"))
        if variant == "touring":  # panniers, a top box and a passenger backrest
            for s in (1, -1):
                body.merge(box(0.2, 0.38, 0.55, paint, center=(s * 0.27, rr + 0.18, ra[2] + 0.12), top=(0.9, 0.95)))
                body.merge(_side_pane(s * 0.37, ra[2] - 0.1, ra[2] + 0.34, rr + 0.25, rr + 0.29, "chrome"))
            body.merge(box(0.4, 0.32, 0.42, paint, center=(0.0, seat_y + 0.2, ra[2] - 0.1), top=(0.9, 0.9)))
            asm.add_socket(m, "passenger", (0.0, seat_y + 0.04, seat_z1 + 0.25), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0),
                           part="body", size=0.25, kind="seat")
        # tail lamp and plate
        body.merge(_front_pane(ra[2] - 0.02 if variant != "sport" else seat_z1 - 0.12, -0.06, 0.06, seat_y - 0.08,
                               seat_y - 0.02, "tail_lamp", 0.002, -1))
        # footpegs
        for s in (1, -1):
            body.merge(cylinder(0.014, 0.014, 0.12, "plastic_black", 6, "x", (s * 0.18, rr * 0.55, pivot[2] + 0.15)))
    else:  # scooter: a step-through floor, a rounded rear body over the engine, a leg shield
        floor_y = rr + 0.12
        body.merge(box(0.34, 0.06, 0.55, "plastic_black", center=(0.0, floor_y, 0.05)))
        rear_c = (0.0, rr + 0.32, ra[2] + 0.18)
        body.merge(sphere(1.0, paint, 7, 12, center=rear_c, stretch=(0.21, 0.24, 0.45)))
        body.merge(box(0.26, 0.08, 0.6, "seat_vinyl", center=(0.0, rear_c[1] + 0.25, rear_c[2] + 0.05), top=(0.85, 0.95)))
        body.merge(box(0.12, 0.2, 0.36, "gunmetal", center=(-0.09, rr, ra[2] + 0.12)))  # the engine unit
        body.merge(_path([(-0.12, rr + 0.02, ra[2] - 0.05), (-0.15, rr + 0.08, ra[2] - 0.25)], 0.04, "exhaust_pipe"))
        shield = [(0.0, floor_y, 0.32), (0.0, ht[1] - 0.05, hb[2] - 0.05), (0.0, ht[1], hb[2] - 0.08)]
        body.merge(beast.tube(shield, [(0.2, 0.05), (0.21, 0.05), (0.17, 0.05)], paint, 8))
        body.merge(_front_pane(ra[2] - 0.27, -0.05, 0.05, rear_c[1], rear_c[1] + 0.06, "tail_lamp", 0.003, -1))
        rider = (0.0, rear_c[1] + 0.29, rear_c[2] + 0.2)
        seat_y = rider[1]
    if variant == "sidecar":  # a tub on the right with its own wheel, a screen and a seat
        sx = -0.95
        tub_c = (sx, rr + 0.35, 0.05)
        body.merge(sphere(1.0, paint, 7, 14, center=tub_c, stretch=(0.32, 0.3, 0.85)))
        body.merge(box(0.42, 0.04, 0.6, "leather_quilt", center=(sx, tub_c[1] + 0.25, tub_c[2] - 0.15)))
        body.merge(_pane([(sx - 0.25, tub_c[1] + 0.24, 0.35), (sx + 0.25, tub_c[1] + 0.24, 0.35),
                          (sx + 0.2, tub_c[1] + 0.52, 0.25), (sx - 0.2, tub_c[1] + 0.52, 0.25)], "glass", (0.0, 0.3, 1.0), 0.0))
        for z in (-0.35, 0.45):
            body.merge(_bar((-0.1, rr * 0.7, z), (sx + 0.15, tub_c[1] - 0.15, z), 0.022, "chrome"))
        asm.add_socket(m, "sidecar", (sx, tub_c[1] + 0.27, tub_c[2] - 0.2), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body",
                       size=0.3, kind="seat")
    m.add("body", body)
    _wheel_part(m, "wheel_r", wheel(rr, wr, rimk, tread, rim_mat), ra, "body")
    if variant == "sidecar":
        _wheel_part(m, "wheel_s", wheel(0.28, 0.1, "car", tread, "chrome"), (-1.05, 0.28, 0.0), "body")
    # the steering head and fork
    m.add("head", Mesh(), hb, (-rake, 0.0, 0.0), parent="body")
    fk = Mesh()
    fw = wf / 2 + 0.05
    for s in (1, -1):
        if scoot:
            fk.merge(_bar((s * fw, 0.0, 0.0), (s * fw, -fork_len, 0.02), 0.022, "gunmetal"))
        else:
            fk.merge(_bar((s * fw, 0.2, 0.0), (s * fw, -fork_len * 0.45, 0.0), 0.022, "chrome"))
            fk.merge(_bar((s * fw, -fork_len * 0.45, 0.0), (s * fw, -fork_len, 0.02), 0.03,
                          "gunmetal" if variant != "dirt" else "paint_black"))
    fk.merge(box(fw * 2 + 0.08, 0.05, 0.08, "brushed_alu", center=(0.0, 0.18, 0.0)))  # the top yoke
    fk.merge(box(fw * 2 + 0.08, 0.05, 0.08, "brushed_alu", center=(0.0, 0.0, 0.0)))
    bar_y, bar_z = 0.28, -0.04
    half = {"sport": 0.3, "cruiser": 0.42, "sidecar": 0.42, "dirt": 0.4, "scooter": 0.32, "moped": 0.3,
            "touring": 0.38}[variant]
    if variant in ("cruiser", "sidecar"):  # tall pull-back bars
        pts = [(half, 0.55, -0.28), (half * 0.6, 0.48, -0.05), (0.0, 0.3, 0.0), (-half * 0.6, 0.48, -0.05),
               (-half, 0.55, -0.28)]
    elif variant == "sport":  # clip-ons, low on the fork tubes
        pts = [(half, 0.16, -0.12), (fw, 0.17, -0.02), (-fw, 0.17, -0.02), (-half, 0.16, -0.12)]
    else:
        pts = [(half, bar_y + 0.04, bar_z - 0.05), (0.0, bar_y, bar_z), (-half, bar_y + 0.04, bar_z - 0.05)]
    fk.merge(_path(pts, 0.014, "chrome" if variant in ("cruiser", "sidecar", "touring") else "plastic_black", 6))
    for s, p in ((1, pts[0]), (-1, pts[-1])):
        fk.merge(cylinder(0.02, 0.02, 0.13, "grip_rubber", 8, "x", (p[0] - s * 0.065, p[1], p[2])))
        if variant not in ("dirt",):  # mirrors
            stalk = _add(p, (-s * 0.08, 0.0, 0.02))
            fk.merge(_bar(stalk, _add(stalk, (s * 0.06, 0.2, 0.02)), 0.006, "chrome", 4))
            fk.merge(box(0.1, 0.06, 0.02, "plastic_black", center=_add(stalk, (s * 0.09, 0.22, 0.02))))
    grips = [(s * (abs(p[0]) - 0.065), p[1], p[2]) for s, p in ((1, pts[0]), (-1, pts[-1]))]
    if variant != "sport":  # a round headlamp and the speedo
        lamp_c = (0.0, 0.05 if not scoot else 0.3, 0.18)
        fk.merge(cylinder(0.09, 0.08, 0.12, "chrome" if variant in ("cruiser", "sidecar") else paint, 12, "z", lamp_c,
                          cap_mats=(paint, "headlamp")))
        fk.merge(cylinder(0.05, 0.05, 0.04, "plastic_black", 10, "y", (0.0, bar_y + 0.04, -0.02),
                          cap_mats=("plastic_black", "gauge_face")))
    if variant == "touring":  # a batwing fairing with a tall screen
        fk.merge(beast.tube([(0.0, 0.0, 0.28), (0.0, 0.25, 0.22)], [(0.4, 0.06), (0.36, 0.06)], paint, 8))
        fk.merge(_pane([(-0.28, 0.32, 0.21), (0.28, 0.32, 0.21), (0.22, 0.62, 0.08), (-0.22, 0.62, 0.08)], "glass",
                       (0.0, 0.4, 1.0), 0.0))
    if variant == "dirt":  # a high front fender and a plate
        fk.merge(box(0.12, 0.02, 0.6, "plastic_black", center=(0.0, -0.06, 0.12), top=(0.8, 0.9)))
        fk.merge(_front_pane(0.2, -0.12, 0.12, 0.08, 0.3, "number_plate", 0.0))
    elif variant != "sport":
        fk.merge(_fender(rf, wf + 0.04, (0.0, -fork_len, 0.02), -0.5, 1.1, paint if not scoot else paint))
    m.add("fork", fk, (0.0, 0.0, 0.0), parent="head")
    _joint(m, "fork", "y", -0.6, 0.6, role="steer")
    _wheel_part(m, "wheel_f", wheel(rf, wf, rimk, tread, rim_mat), (0.0, -fork_len, 0.02),
                "fork")
    for s, g in zip(("l", "r"), grips):
        asm.add_socket(m, f"grip_{s}", g, (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="fork", size=0.05, kind="grip")
    asm.add_socket(m, "rider", rider, (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=0.3, kind="seat")
    return _finish(m, wb, rr, rider[1], top, 0.8, ra[2] - rr, fa[2] + rf)


# --------------------------------------------------------------------------- trucks

TRUCKS = {  # cab, length, width, wheel r, axles (z from the front of the body, dual), body, paint pool
    "semi_tractor": ("conventional", 7.0, 2.5, 0.52, [(1.45, False), (5.15, True), (6.45, True)], "fifth", None),
    "cab_over": ("cab_over", 6.2, 2.5, 0.52, [(1.2, False), (4.3, True), (5.6, True)], "fifth", None),
    "dump": ("conventional", 8.2, 2.5, 0.52, [(1.45, False), (6.1, True), (7.4, True)], "dump", "dump_yellow"),
    "tow": ("conventional", 7.6, 2.5, 0.5, [(1.45, False), (5.6, True), (6.9, True)], "tow", None),
    "refuse": ("cab_over", 8.6, 2.5, 0.52, [(1.2, False), (6.1, True), (7.3, True)], "refuse", "refuse_green"),
    "flatbed": ("conventional", 8.4, 2.5, 0.5, [(1.45, False), (6.4, True), (7.6, True)], "flatbed", None),
    "step_van": ("van", 6.6, 2.4, 0.42, [(1.0, False), (5.1, True)], "step", "white_paint"),
    "camper_van": ("van", 5.6, 2.1, 0.38, [(0.95, False), (4.3, False)], "camper", "camper_white"),
    "ice_cream_van": ("van", 6.0, 2.3, 0.4, [(1.0, False), (4.6, True)], "ice", "livery_icecream"),
    "food_truck": ("van", 6.8, 2.4, 0.42, [(1.0, False), (5.3, True)], "food", "livery_food"),
}


def truck(variant="semi_tractor", seed=0, paint="any"):
    rng = rng_for("vehicles-truck", variant, seed)
    cab, L, W, r, axles, kind, fixed = TRUCKS[variant]
    paint = paint if paint in PAINTS else rng.pick(PAINTS)
    m = _model(f"truck_{variant}_{seed}", "vehicle", vehicle="truck", variant=variant, paint=paint)
    body = Mesh()
    zf = L / 2
    hw = W / 2
    rail_y = r + 0.32 if cab != "van" else r + 0.2
    # chassis rails under everything
    body.merge(box(0.14, 0.28, L - 0.3, "gunmetal", center=(0.45, rail_y - 0.14, -0.05)))
    body.merge(box(0.14, 0.28, L - 0.3, "gunmetal", center=(-0.45, rail_y - 0.14, -0.05)))
    for k in range(5):
        body.merge(box(0.9, 0.12, 0.1, "gunmetal", center=(0.0, rail_y - 0.18, zf - 0.6 - k * (L - 1.2) / 4)))
    if cab == "conventional":
        nose = 2.0
        cz1 = zf - nose
        cz0 = cz1 - 1.8
        top = 3.05
        hood = [(zf - nose - 0.05, rail_y), (zf, rail_y), (zf, rail_y + 0.75), (zf - 0.18, rail_y + 0.98),
                (zf - nose - 0.05, rail_y + 1.02)]
        body.merge(extrude(hood, 1.3, paint))
        body.merge(_front_pane(zf, -0.55, 0.55, rail_y + 0.08, rail_y + 0.72, "truck_grille"))
        for s in (1, -1):  # arched fenders over the front wheels, round headlamps at the hood's corners
            z = zf - axles[0][0]
            body.merge(_fender(r, 0.52, (s * (hw - 0.27), r, z), -1.45, 1.45, paint, r * 0.12, 0.05))
            lamp = (s * 0.78, rail_y + 0.42, zf - 0.2)
            body.merge(cylinder(0.14, 0.13, 0.2, "chrome", 12, "z", lamp, cap_mats=("chrome", "headlamp")))
            body.merge(_bar((s * 0.62, rail_y + 0.4, zf - 0.25), lamp, 0.03, "chrome"))
        cab_prof = [(cz0, rail_y), (cz1, rail_y), (cz1, rail_y + 1.05), (cz1 - 0.42, top), (cz0, top + 0.05)]
        body.merge(extrude(cab_prof, W - 0.2, paint))
        body.merge(_pane(_slope_quad(cz1, rail_y + 1.05, cz1 - 0.42, top, hw - 0.18, 0.1, 0.12), "glass",
                         (0.0, 0.42, 0.95)))
        for s in (1, -1):
            x = s * (hw - 0.1)
            body.merge(_side_pane(x, cz0 + 0.75, cz1 - 0.12, rail_y + 1.1, top - 0.12, "glass", 0.35))
            body.merge(box(0.03, 0.04, 0.2, "chrome", center=(s * (hw - 0.08), rail_y + 0.95, cz0 + 0.7)))  # handle
            for k in range(2):  # steps
                body.merge(box(0.3, 0.04, 0.45, "tread_plate", center=(s * (hw - 0.25), r * 0.6 + k * 0.38, cz0 + 0.95)))
            arm = (s * (hw - 0.05), top - 0.3, cz1 - 0.1)
            body.merge(_bar(arm, _add(arm, (s * 0.25, -0.1, 0.05)), 0.02, "chrome"))
            body.merge(box(0.08, 0.42, 0.2, "paint_black", center=_add(arm, (s * 0.3, -0.25, 0.05))))
            body.merge(cylinder(0.32, 0.32, 1.3, "brushed_alu", 14, "z", (s * (hw - 0.4), r + 0.12, cz0 + 0.4),
                                cap_mats=("brushed_alu", "brushed_alu")))
        if kind == "fifth":  # a sleeper and a roof fairing
            body.merge(box(W - 0.2, top + 0.1 - rail_y, 1.5, paint, center=(0.0, (top + 0.1 + rail_y) / 2, cz0 - 0.75)))
            body.merge(extrude([(cz0 - 1.5, top + 0.1), (cz1 - 0.6, top + 0.05), (cz0 - 1.5, top + 0.85)],
                               W - 0.3, paint))
            top_back = cz0 - 1.5
        else:
            top_back = cz0
        stack_z = top_back - 0.1
        for s in (1, -1):  # exhaust stacks behind the cab
            body.merge(cylinder(0.08, 0.08, 2.9, "chrome", 12, "y", (s * (hw - 0.25), rail_y + 1.45, stack_z)))
            body.merge(cylinder(0.11, 0.11, 0.9, "grate", 12, "y", (s * (hw - 0.25), rail_y + 0.9, stack_z)))
        body.merge(box(W + 0.1, 0.3, 0.25, "chrome", center=(0.0, rail_y - 0.15, zf + 0.1)))  # the bumper
        body.merge(_front_pane(zf + 0.225, -0.25, 0.25, rail_y - 0.24, rail_y - 0.06, "number_plate", 0.002))
        roof_y = top + 0.05
        cab_back = top_back
    elif cab == "cab_over":
        cz0 = zf - 2.1
        top = 3.25
        prof = [(cz0, rail_y), (zf, rail_y), (zf, rail_y + 1.35), (zf - 0.12, top), (cz0, top)]
        body.merge(extrude(prof, W, paint))
        body.merge(_front_pane(zf, -0.85, 0.85, rail_y + 0.15, rail_y + 0.95, "truck_grille"))
        body.merge(_pane(_slope_quad(zf, rail_y + 1.35, zf - 0.12, top, hw - 0.12, 0.06, 0.12), "glass", (0.0, 0.1, 1.0)))
        for s in (1, -1):
            body.merge(_front_pane(zf, s * (hw - 0.3) - 0.18, s * (hw - 0.3) + 0.18, rail_y + 0.18, rail_y + 0.38,
                                   "headlamp", 0.008))
            body.merge(_side_pane(s * hw, cz0 + 0.9, zf - 0.15, rail_y + 1.4, top - 0.15, "glass", 0.05))
            for k in range(3):
                body.merge(box(0.3, 0.04, 0.45, "tread_plate", center=(s * (hw - 0.2), r * 0.35 + k * 0.38, zf - 0.75)))
            arm = (s * hw, top - 0.4, zf - 0.05)
            body.merge(_bar(arm, _add(arm, (s * 0.25, -0.1, 0.12)), 0.02, "chrome"))
            body.merge(box(0.08, 0.45, 0.22, "paint_black", center=_add(arm, (s * 0.3, -0.28, 0.12))))
            body.merge(cylinder(0.3, 0.3, 1.1, "brushed_alu", 14, "z", (s * (hw - 0.4), r + 0.12, cz0 - 0.65),
                                cap_mats=("brushed_alu", "brushed_alu")))
        body.merge(box(W + 0.05, 0.32, 0.2, "paint_black", center=(0.0, rail_y - 0.1, zf + 0.08)))
        body.merge(_front_pane(zf + 0.18, -0.25, 0.25, rail_y - 0.22, rail_y - 0.04, "number_plate", 0.002))
        body.merge(cylinder(0.08, 0.08, 1.4, "chrome", 12, "y", (-(hw - 0.25), top - 0.2, cz0 - 0.15)))
        roof_y = top
        cab_back = cz0
    else:  # van: one box with a short nose and a raked screen
        h = {"step": 2.85, "camper": 2.45, "ice": 2.75, "food": 2.95}[kind]
        zb = -zf
        nose = 0.75
        prof = [(zb, rail_y), (zf - nose, rail_y), (zf - nose, rail_y + 0.95), (zf - nose - 0.4, h - 0.1),
                (zf - nose - 0.6, h), (zb, h)]
        side_mat = fixed if kind in ("step", "camper") else "white_paint"
        mats = {"default": side_mat, "top": "white_paint", "bottom": "gunmetal"}
        body.merge(extrude(prof, W, mats))
        body.merge(extrude([(zf - nose - 0.05, rail_y), (zf, rail_y), (zf, rail_y + 0.62), (zf - 0.25, rail_y + 0.85),
                            (zf - nose - 0.05, rail_y + 0.95)], W - 0.04, mats))
        body.merge(_front_pane(zf, -0.55, 0.55, rail_y + 0.1, rail_y + 0.5, "grille", 0.003))
        body.merge(_pane(_slope_quad(zf - nose, rail_y + 0.95, zf - nose - 0.4, h - 0.1, hw - 0.1, 0.05, 0.1), "glass",
                         (0.0, 0.25, 0.95)))
        for s in (1, -1):
            body.merge(_front_pane(zf, s * (hw - 0.3) - 0.15, s * (hw - 0.3) + 0.15, rail_y + 0.3, rail_y + 0.5,
                                   "headlamp", 0.003))
            body.merge(_side_pane(s * hw, zf - nose - 1.2, zf - nose - 0.25, rail_y + 1.0, h - 0.25, "glass", 0.3))
            body.merge(_front_pane(zb, s * (hw - 0.15) - 0.06, s * (hw - 0.15) + 0.06, rail_y + 0.2, rail_y + 0.6,
                                   "tail_lamp", 0.003, -1))
            arm = (s * hw, rail_y + 1.0, zf - nose - 0.25)
            body.merge(box(0.06, 0.3, 0.16, "paint_black", center=_add(arm, (s * 0.14, 0.1, 0.0))))
        body.merge(box(W + 0.04, 0.25, 0.18, "plastic_black" if kind != "camper" else "chrome",
                       center=(0.0, rail_y + 0.08, zf + 0.06)))
        body.merge(box(W + 0.04, 0.25, 0.18, "plastic_black", center=(0.0, rail_y + 0.08, zb - 0.06)))
        body.merge(_front_pane(zf + 0.15, -0.25, 0.25, rail_y - 0.02, rail_y + 0.16, "number_plate", 0.002))
        box_z0, box_z1 = zb + 0.1, zf - nose - 1.3
        if kind in ("ice", "food"):  # liveries on both sides, a serving hatch on the kerb side
            liv = fixed
            for s in (1, -1):
                body.merge(_side_pane(s * hw, box_z0, box_z1, rail_y + 0.15, h - 0.15, liv, 0.0, 0.004))
            hz0, hz1 = box_z0 + 1.2, box_z1 - 0.3
            hy0, hy1 = rail_y + 0.95, h - 0.35
            body.merge(_side_pane(-hw, hz0, hz1, hy0, hy1, "glass" if kind == "ice" else "menu_board", 0.0, 0.016))
            body.merge(box(0.3, 0.05, hz1 - hz0, "brushed_alu", center=(-hw - 0.15, hy0 - 0.03, (hz0 + hz1) / 2)))
            hatch = box(0.04, hy1 - hy0 + 0.1, hz1 - hz0 + 0.1, {"default": "white_paint", "right": fixed},
                        center=(-0.02, -(hy1 - hy0 + 0.1) / 2, 0.0))
            if kind == "food":
                hatch = box(0.04, hy1 - hy0 + 0.1, hz1 - hz0 + 0.1, {"default": "awning_red"},
                            center=(-0.02, -(hy1 - hy0 + 0.1) / 2, 0.0))
            m.add("hatch", hatch, (-hw - 0.03, hy1 + 0.05, (hz0 + hz1) / 2))
            if kind == "ice":  # a big cone on the roof
                cone_c = (0.0, h, (box_z0 + box_z1) / 2)
                body.merge(S.lathe([(0.0, 0.0), (0.12, 0.05), (0.32, 0.7)], 12, "wood_light",
                                   center=(cone_c[0], cone_c[1] + 0.05, cone_c[2]), caps=True))
                body.merge(sphere(0.36, "livery_icecream", 6, 12, center=(0.0, h + 0.85, cone_c[2])))
                body.merge(sphere(0.28, "car_cream", 5, 10, center=(0.0, h + 1.15, cone_c[2])))
            else:  # roof vents and a chimney
                body.merge(box(0.6, 0.25, 0.6, "brushed_alu", center=(0.4, h + 0.12, (box_z0 + box_z1) / 2)))
                body.merge(cylinder(0.09, 0.09, 0.6, "brushed_alu", 10, "y", (-0.6, h + 0.3, box_z0 + 0.6)))
        elif kind == "camper":  # side windows, a roof rack and an awning roll
            for s in (1, -1):
                for z0 in (box_z0 + 0.4, box_z0 + 1.7):
                    body.merge(_side_pane(s * hw, z0, z0 + 0.9, rail_y + 1.0, h - 0.45, "glass", 0.0))
            body.merge(cylinder(0.08, 0.08, 3.0, "plastic_grey", 10, "z", (-hw - 0.08, h - 0.12, (box_z0 + box_z1) / 2)))
            body.merge(box(W - 0.4, 0.05, 2.4, "steel", center=(0.0, h + 0.15, (box_z0 + box_z1) / 2)))
            for x in (-(hw - 0.25), hw - 0.25):
                for z in (box_z0 + 0.4, box_z1 - 0.4):
                    body.merge(box(0.05, 0.15, 0.05, "steel", center=(x, h + 0.07, z)))
        else:  # step van: a roll-up rear door and a sliding side door line
            body.merge(_front_pane(zb, -(hw - 0.2), hw - 0.2, rail_y + 0.15, h - 0.15, "corrugated_alu", 0.004, -1))
            body.merge(_side_pane(-hw, zf - nose - 1.25, zf - nose - 0.4, rail_y + 0.1, rail_y + 0.95, paint, 0.0))
        roof_y = h
        cab_back = zb
    # load bodies
    if kind == "fifth":
        z5 = zf - (axles[1][0] + axles[2][0]) / 2 + 0.3
        body.merge(cylinder(0.75, 0.75, 0.12, "gunmetal", 14, "y", (0.0, rail_y + 0.1, z5)))
        body.merge(box(0.3, 0.05, 0.75, "grate", center=(0.0, rail_y + 0.165, z5 - 0.4)))
        asm.add_socket(m, "fifth_wheel", (0.0, rail_y + 0.16, z5), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body",
                       size=0.75, kind="hitch")
        for s in (1, -1):  # rear fenders over the tandem
            z = zf - (axles[1][0] + axles[2][0]) / 2
            body.merge(box(0.7, 0.05, 2.4, "brushed_alu", center=(s * (hw - 0.35), r * 2 + 0.12, z)))
    elif kind == "dump":
        bz0, bz1 = -zf + 0.1, cab_back - 0.25
        bed = Mesh()
        blen = bz1 - bz0
        bh = 1.25
        bed.merge(box(W, 0.12, blen, "dump_yellow", center=(0.0, 0.06, blen / 2)))
        for s in (1, -1):
            bed.merge(extrude([(0.0, 0.0), (blen, 0.0), (blen, bh + 0.35), (0.0, bh)], 0.08, "dump_yellow",
                              x_center=s * (hw - 0.04)))
            for k in range(5):  # side ribs
                z = 0.3 + k * (blen - 0.6) / 4
                bed.merge(box(0.06, bh * 0.9, 0.1, "dump_yellow", center=(s * (hw + 0.03), bh * 0.5, z)))
        bed.merge(box(W, bh + 0.5, 0.1, "dump_yellow", center=(0.0, (bh + 0.5) / 2, blen - 0.05)))
        bed.merge(box(W, 0.1, 0.8, "dump_yellow", center=(0.0, bh + 0.45, blen + 0.35)))  # the cab shield
        bed.merge(box(W - 0.1, bh * 0.85, 0.08, "dump_yellow", center=(0.0, bh * 0.45, -0.02)))  # the tailgate
        m.add("bed", bed, (0.0, rail_y + 0.02, bz0), parent=None)
        _joint(m, "bed", "x", -0.85, 0.0, role="work")
        body.merge(cylinder(0.09, 0.09, 1.0, "chrome", 10, "y", (0.0, rail_y + 0.45, bz1 - 0.2)))  # the ram
        m.meta["work_clip"] = "tip"
    elif kind == "tow":
        dz0, dz1 = -zf + 0.1, cab_back - 0.2
        body.merge(box(W, 0.12, dz1 - dz0, "tread_plate", center=(0.0, rail_y + 0.06, (dz0 + dz1) / 2)))
        for s in (1, -1):
            body.merge(box(0.4, 1.1, dz1 - dz0 - 0.5, paint, center=(s * (hw - 0.2), rail_y + 0.6, (dz0 + dz1) / 2 + 0.25)))
        body.merge(box(0.6, 1.8, 0.5, "gunmetal", center=(0.0, rail_y + 0.9, dz0 + 0.6)))  # the boom tower
        body.merge(box(1.4, 0.12, 0.25, "lamp_amber", center=(0.0, roof_y + 0.08, cab_back + 0.4)))  # beacons
        boom = Mesh()
        boom.merge(box(0.3, 0.3, 2.2, paint, center=(0.0, 0.0, -1.0)))
        boom.merge(box(0.22, 0.22, 1.2, "chrome", center=(0.0, 0.0, -2.4)))
        boom.merge(_bar((0.0, -0.1, -2.95), (0.0, -1.0, -2.95), 0.012, "steel", 4))
        boom.merge(hoop(0.08, 0.02, "steel", 0.0, 8, "x", (0.0, -1.08, -2.95)))
        m.add("boom", boom, (0.0, rail_y + 1.75, dz0 + 0.75), (0.25, 0.0, 0.0))
        _joint(m, "boom", "x", 0.0, 0.5, role="work")
        m.meta["work_clip"] = "lift"
    elif kind == "refuse":
        rz0, rz1 = -zf + 0.9, cab_back - 0.15
        rh = 3.2
        body.merge(box(W, rh - rail_y, rz1 - rz0, {"default": fixed, "top": fixed},
                       center=(0.0, (rh + rail_y) / 2, (rz0 + rz1) / 2), top=(0.96, 1.0)))
        for s in (1, -1):
            body.merge(_side_pane(s * hw * 0.99, rz0 + 0.3, rz1 - 0.3, rail_y + 0.15, rail_y + 0.3, "conspicuity_tape",
                                  0.0, 0.01))
        hop = Mesh()
        hop.merge(box(W, rh - rail_y - 0.1, 1.0, fixed, center=(0.0, -(rh - rail_y) / 2, -0.5), top=(1.0, 0.8)))
        hop.merge(box(W - 0.3, 0.6, 0.4, "gunmetal", center=(0.0, -(rh - rail_y) + 0.35, -0.95)))
        hop.merge(_front_pane(-1.0, -(hw - 0.3), hw - 0.3, -(rh - rail_y) + 0.8, -0.3, "hazard", 0.003, -1))
        m.add("hopper", hop, (0.0, rh, rz0))
        _joint(m, "hopper", "x", 0.0, 1.0, role="work")
        m.meta["work_clip"] = "lift"
    elif kind == "flatbed":
        dz0, dz1 = -zf + 0.1, cab_back - 0.3
        body.merge(box(W, 0.15, dz1 - dz0, {"default": "gunmetal", "top": "trailer_deck"},
                       center=(0.0, rail_y + 0.075, (dz0 + dz1) / 2)))
        body.merge(box(W, 1.3, 0.1, "grate", center=(0.0, rail_y + 0.8, dz1 - 0.05)))  # the headboard
        for k in range(3):  # a load of crates
            body.merge(box(1.1, 0.9, 1.1, "crate", center=(0.55 * (-1) ** k, rail_y + 0.6, dz0 + 1.0 + k * 1.3)))
        asm.add_socket(m, "cargo_deck", (0.0, rail_y + 0.15, (dz0 + dz1) / 2), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0),
                       part="body", size=2.0, kind="cargo")
    if kind in ("dump", "refuse", "flatbed", "tow", "fifth"):  # mud flaps and tail lamps at the back
        for s in (1, -1):
            body.merge(_front_pane(-zf + 0.15, s * (hw - 0.35) - 0.3, s * (hw - 0.35) + 0.3, 0.15, 0.75, "mud_flap", 0.0, -1))
            body.merge(box(0.3, 0.12, 0.08, "tail_lamp", center=(s * (hw - 0.3), rail_y - 0.05, -zf + 0.12)))
    m.add("body", body)
    if "bed" in m.parts:  # parts made before the body hang from it
        _reparent(m, "bed", "body")
    if "boom" in m.parts:
        _reparent(m, "boom", "body")
    if "hopper" in m.parts:
        _reparent(m, "hopper", "body")
    if "hatch" in m.parts:
        _reparent(m, "hatch", "body")
        _joint(m, "hatch", "z", -1.5, 0.0, role="work")
        m.meta["work_clip"] = "serve"
    _axles(m, axles, zf, r, W, "truck", "tyre_road" if kind != "dump" else "tyre_knobby",
           "chrome" if cab == "conventional" else "steel")
    seat = (hw - 0.6, (rail_y + 0.55) if cab != "van" else rail_y + 0.45,
            (zf - 2.0 - 0.9) if cab == "conventional" else (zf - 1.1 if cab == "cab_over" else zf - 1.6))
    asm.add_socket(m, "rider", seat, (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=0.4, kind="seat")
    asm.add_socket(m, "passenger", (-seat[0], seat[1], seat[2]), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body",
                   size=0.4, kind="seat")
    wb = axles[-1][0] - axles[0][0]
    return _finish(m, wb, r, seat[1], 28 if cab != "van" else 33, W, -zf, zf)


def _reparent(m, name, parent):
    """Hang a part made earlier under `parent` (a part added later), keeping its place."""
    part = m.parts.pop(name)
    part.parent = parent
    m.parts[name] = part


def _slope_quad(z_low, y_low, z_high, y_high, half, inset_x, inset_t):
    """A quad inside the raked face from (z_low, y_low) to (z_high, y_high), inset at the edges."""
    t0, t1 = inset_t, 1 - inset_t * 0.6
    p0 = (z_low + (z_high - z_low) * t0, y_low + (y_high - y_low) * t0)
    p1 = (z_low + (z_high - z_low) * t1, y_low + (y_high - y_low) * t1)
    hx = half - inset_x
    return [(-hx, p0[1], p0[0]), (hx, p0[1], p0[0]), (hx * 0.98, p1[1], p1[0]), (-hx * 0.98, p1[1], p1[0])]


def _axles(m, axles, zf, r, W, kind, tread, rim, parent="body", steer=True, y=None):
    hw = W / 2
    for i, (az, dual) in enumerate(axles):
        z = zf - az
        w = 0.3 if kind == "truck" else 0.22
        for s, side in ((1, "l"), (-1, "r")):
            x = s * (hw - w * (1.1 if dual else 0.6))
            mesh = wheel(r, w, "truck" if r > 0.45 else "car", tread, rim, dual=dual)
            if s < 0:
                from ..mesh import rot_y
                mesh = mesh.transformed(rot_y(math.pi))  # the outer face outwards on both sides
            name = f"wheel_{i}{side}"
            if i == 0 and steer:
                m.add(f"steer_{side}", Mesh(), (x, r if y is None else y, z), parent=parent)
                _joint(m, f"steer_{side}", "y", -0.6, 0.6, role="steer")
                _wheel_part(m, name, mesh, (0.0, 0.0, 0.0), f"steer_{side}")
            else:
                _wheel_part(m, name, mesh, (x, r if y is None else y, z), parent)


# --------------------------------------------------------------------------- trailers

TRAILERS = {  # length, deck height, axles from the back (z), kind
    "box": (13.6, 1.25, [1.2, 2.5], "box"),
    "reefer": (13.6, 1.25, [1.2, 2.5], "reefer"),
    "tanker": (12.5, 1.1, [1.2, 2.5], "tanker"),
    "flatbed": (13.6, 1.4, [1.2, 2.5], "flatbed"),
    "logging": (12.0, 1.3, [1.2, 2.5], "logging"),
    "car_carrier": (14.0, 0.9, [1.4, 2.7], "carrier"),
}


def trailer(variant="box", seed=0, paint="any"):
    rng = rng_for("vehicles-trailer", variant, seed)
    L, deck, back_axles, kind = TRAILERS[variant]
    paint = paint if paint in PAINTS else rng.pick(PAINTS)
    m = _model(f"trailer_{variant}_{seed}", "vehicle", vehicle="trailer", variant=variant, paint=paint)
    body = Mesh()
    W, r = 2.55, 0.5
    hw = W / 2
    zf, zb = L / 2, -L / 2
    king_z = zf - 1.0
    # the main beams and the landing gear
    for s in (1, -1):
        body.merge(box(0.14, 0.4, L - 0.4, "gunmetal", center=(s * 0.5, deck - 0.25, 0.0)))
        leg = (s * 0.9, deck - 0.6, zf - 3.2)
        body.merge(box(0.12, deck - 0.1, 0.12, "gunmetal", center=(leg[0], (deck - 0.05) / 2 + 0.05, leg[2])))
        body.merge(box(0.3, 0.05, 0.3, "gunmetal", center=(leg[0], 0.025, leg[2])))
    body.merge(box(1.9, 0.08, 0.12, "gunmetal", center=(0.0, deck - 0.75, zf - 3.2)))
    body.merge(cylinder(0.04, 0.04, 0.12, "steel", 8, "y", (0.0, deck - 0.31, king_z)))  # the kingpin
    asm.add_socket(m, "kingpin", (0.0, deck - 0.3, king_z), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=0.75,
                   kind="hitch")
    if kind in ("box", "reefer"):
        h = 4.0
        mat = "corrugated_alu" if kind == "box" else "reefer_panel"
        body.merge(box(W, h - deck, L, {"default": mat, "top": "roof_metal", "bottom": "gunmetal"},
                       center=(0.0, (h + deck) / 2, 0.0)))
        for s in (1, -1):
            body.merge(_side_pane(s * hw, zb + 1.0, zf - 1.5, deck + 0.4, h - 0.3,
                                  "livery_freight" if kind == "box" else mat, 0.0, 0.004))
            body.merge(_side_pane(s * hw, zb + 0.2, zf - 0.2, deck + 0.05, deck + 0.15, "conspicuity_tape", 0.0, 0.004))
            body.merge(box(0.04, 0.55, 7.0, "plastic_grey", center=(s * (hw - 0.05), deck - 0.35, -0.5)))  # skirts
        for s in (1, -1):  # rear doors with lock rods
            body.merge(_front_pane(zb, s * 0.03, s * (hw - 0.06), deck + 0.05, h - 0.08, mat, 0.003, -1))
            for x in (0.35, 0.95):
                body.merge(cylinder(0.02, 0.02, h - deck - 0.2, "chrome", 6, "y", (s * x, (h + deck) / 2, zb - 0.03)))
        if kind == "reefer":  # the refrigeration unit on the front
            body.merge(box(2.1, 1.9, 0.55, "white_paint", center=(0.0, h - 1.15, zf + 0.27)))
            body.merge(_front_pane(zf + 0.545, -0.8, 0.8, h - 1.9, h - 0.6, "grille", 0.002))
        top_y = h
    elif kind == "tanker":
        cy, rad = deck + 1.0, 1.0
        prof = [(0.0, -L / 2 + 0.2), (rad * 0.7, -L / 2 + 0.25), (rad, -L / 2 + 0.6), (rad, L / 2 - 0.9),
                (rad * 0.7, L / 2 - 0.55), (0.0, L / 2 - 0.5)]
        from ..mesh import rot_x
        shell = S.lathe(prof, 20, "tanker_steel", caps=False).transformed(rot_x(math.pi / 2))
        from ..mesh import translate
        body.merge(shell.transformed(translate(0.0, cy, 0.0)))
        body.merge(box(0.6, 0.05, L - 2.0, "grate", center=(0.0, cy + rad + 0.03, -0.3)))  # the walkway
        for k in range(3):
            body.merge(cylinder(0.25, 0.25, 0.15, "steel", 12, "y", (0.0, cy + rad + 0.06, -3.5 + k * 3.0)))
        for k in range(4):  # the cradle under the barrel
            z = -4.5 + k * 3.0
            body.merge(box(1.6, 0.25, 0.2, "gunmetal", center=(0.0, deck - 0.05, z)))
        body.merge(_path([(0.6, 0.6, zb + 0.6), (0.6, cy + rad, zb + 0.6)], 0.025, "steel"))  # the ladder
        top_y = cy + rad + 0.1
    else:  # deck trailers
        body.merge(box(W, 0.18, L, {"default": "gunmetal", "top": "trailer_deck"}, center=(0.0, deck - 0.09, 0.0)))
        for s in (1, -1):
            body.merge(_side_pane(s * hw, zb + 0.2, zf - 0.2, deck - 0.16, deck - 0.04, "conspicuity_tape", 0.0, 0.004))
        top_y = deck
        if kind == "flatbed":
            for k in range(4):  # a load of girders and crates
                body.merge(box(2.2, 0.9, 1.2, "crate", center=(0.0, deck + 0.45, zf - 1.5 - k * 1.5)))
            for k in range(3):
                body.merge(box(0.35, 0.35, 6.0, "rust", center=(-0.7 + k * 0.7, deck + 0.18, zb + 3.5)))
            top_y = deck + 0.9
            for k in range(4):
                asm.add_socket(m, f"cargo_{k}", (0.0, deck, zf - 1.5 - k * 3.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0),
                               part="body", size=1.2, kind="cargo")
        elif kind == "logging":  # bolsters with stakes and a load of logs
            for z in (zf - 1.2, 0.0, zb + 1.5):
                body.merge(box(W, 0.2, 0.3, "gunmetal", center=(0.0, deck + 0.1, z)))
                for s in (1, -1):
                    body.merge(box(0.12, 1.9, 0.12, "gunmetal", center=(s * (hw - 0.08), deck + 1.05, z)))
            for row, n_ in ((0, 5), (1, 4), (2, 3)):
                for k in range(n_):
                    rr_ = rng.uniform(0.2, 0.25)
                    x = (k - (n_ - 1) / 2) * 0.47
                    y = deck + 0.45 + row * 0.42
                    ln = L - 0.8 - rng.uniform(0, 0.6)
                    body.merge(cylinder(rr_, rr_, ln, "bark", 10, "z", (x, y, rng.uniform(-0.2, 0.2)),
                                        cap_mats=("log_end", "log_end")))
            top_y = deck + 1.5
        else:  # car carrier: a lower deck and an upper deck that lowers at the back
            for s in (1, -1):
                for k in range(6):
                    z = zb + 0.6 + k * (L - 1.2) / 5
                    body.merge(box(0.1, 2.1, 0.1, "gunmetal", center=(s * (hw - 0.05), deck + 1.05, z)))
            up = Mesh()
            up.merge(box(W - 0.1, 0.12, L - 3.0, {"default": "gunmetal", "top": "grate"}, center=(0.0, 0.0, -(L - 3.0) / 2)))
            for s in (1, -1):
                up.merge(box(0.08, 0.3, L - 3.0, paint, center=(s * (hw - 0.1), 0.15, -(L - 3.0) / 2)))
            m.add("upper_deck", up, (0.0, deck + 2.0, zb + 0.3 + L - 3.0))
            _joint(m, "upper_deck", "x", -0.18, 0.0, role="work")
            m.meta["work_clip"] = "lower"
            top_y = deck + 2.4
            for k in range(3):
                for lvl, y in ((0, deck), (1, deck + 2.06)):
                    asm.add_socket(m, f"cargo_{lvl}_{k}", (0.0, y, zb + 2.2 + k * 4.2), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0),
                                   part="body", size=2.0, kind="cargo")
    # the rear: underride bar, lamps, mud flaps
    body.merge(box(2.3, 0.12, 0.12, "gunmetal", center=(0.0, 0.55, zb + 0.05)))
    for s in (1, -1):
        body.merge(_bar((s * 0.9, 0.55, zb + 0.05), (s * 0.7, deck - 0.4, zb + 0.4), 0.04, "gunmetal"))
        body.merge(box(0.35, 0.14, 0.06, "tail_lamp", center=(s * (hw - 0.3), deck - 0.2, zb - 0.02)))
        body.merge(_front_pane(zb + back_axles[0] - 0.75, s * (hw - 0.35) - 0.3, s * (hw - 0.35) + 0.3, 0.15, 0.75,
                               "mud_flap", 0.0, -1))
    body.merge(_front_pane(zb - 0.04, -0.25, 0.25, deck - 0.52, deck - 0.36, "number_plate", 0.001, -1))
    m.add("body", body)
    if "upper_deck" in m.parts:
        _reparent(m, "upper_deck", "body")
    _axles(m, [(zf - zb - z, True) for z in back_axles], zf, r, W, "truck", "tyre_road", "steel", steer=False)
    m.meta["kingpin_height"] = round(deck - 0.3, 3)
    m.meta["kingpin_z"] = round(king_z, 3)
    _ = top_y
    return _finish(m, zf - 1.0 - (zb + back_axles[0]), r, deck, 0, W, zb, zf)


# --------------------------------------------------------------------------- clips

def _copy(m):
    f = Model(m.name, m.meta)
    for n, p in m.parts.items():
        f.parts[n] = copy.copy(p)
    return f


def _pose(base, values):
    f = _copy(base)
    for j in base.meta.get("joints", []):
        if j["part"] in values:
            p = f.parts[j["part"]]
            rest = j.setdefault("rest", [list(p.offset), list(p.rot)])
            rot = list(rest[1])
            rot[{"x": 0, "y": 1, "z": 2}[j["axis"]]] += values[j["part"]]
            p.rot = tuple(rot)
    return f


def vehicle_clips(build):
    def clips(variant, seed=0, **params):
        base = build(variant, seed, **params)
        joints = base.meta.get("joints", [])

        def drive(steer):
            out = []
            for k in range(8):
                t = k / 8
                v = {j["part"]: j["spin"] * t for j in joints if j.get("spin")}
                v.update({j["part"]: steer for j in joints if j.get("role") == "steer"})
                out.append(_pose(base, v))
            return out
        out = {"idle": {"models": [base], "fps": 1, "loop": True, "rigid": True},
               "drive": {"models": drive(0.0), "fps": 16, "loop": True, "rigid": True},
               "left": {"models": drive(0.3), "fps": 16, "loop": True, "rigid": True},
               "right": {"models": drive(-0.3), "fps": 16, "loop": True, "rigid": True}}
        work = [j for j in joints if j.get("role") == "work"]
        if work:
            frames = []
            for k in range(12):
                e = math.sin(math.pi * k / 11)
                frames.append(_pose(base, {j["part"]: j["range"][0] + (j["range"][1] - j["range"][0]) * e
                                           if j["range"][0] == 0.0 else j["range"][1] + (j["range"][0] - j["range"][1]) * e
                                           for j in work}))
            out[base.meta["work_clip"]] = {"models": frames, "fps": 8, "loop": False, "rigid": True}
        return out
    return clips


_PAINT = Param("any", choices=["any"] + PAINTS, doc="body colour")
register("vehicles", "bicycle", bicycle, list(BIKES), ("vehicle", "bicycle", "rideable"), LAYOUT,
         clips=vehicle_clips(bicycle), doc="bicycles with a steering fork, turning cranks and a seat socket",
         params={"paint": _PAINT})
register("vehicles", "motorbike", motorbike, list(MOTOS), ("vehicle", "motorbike", "rideable"), LAYOUT,
         clips=vehicle_clips(motorbike), doc="motorbikes and scooters with a steering fork and rider sockets",
         params={"paint": _PAINT})
register("vehicles", "truck", truck, list(TRUCKS), ("vehicle", "truck", "drivable"), LAYOUT,
         clips=vehicle_clips(truck), doc="trucks and vans: tractors with a fifth wheel, dump, tow, refuse and more",
         params={"paint": _PAINT})
register("vehicles", "trailer", trailer, list(TRAILERS), ("vehicle", "trailer"), LAYOUT,
         clips=vehicle_clips(trailer), doc="semi-trailers with a kingpin socket", params={"paint": _PAINT})
