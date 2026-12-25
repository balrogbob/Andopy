"""Farming kit: machines for working the land, what they pull, what stands
round a farmyard, fields at every stage and scenes of the work (atlas
layout "farm", all invented designs).

  farming/tractor    classic (open, narrow in front), compact (a roll bar),
                     utility, loader (a front bucket), row_crop, articulated
                     (bends in the middle, twin wheels), crawler (rubber
                     tracks) and a steam traction_engine
  farming/harvester  combine (a reel and an unloading auger), maize_combine
                     (snouts), forage (a chopper with a spout), beet, grape
                     (straddles a row)
  farming/handler    telehandler, skid_steer, quad, side_by_side,
                     high_sprayer (booms that fold)
  farming/implement  what hitches on behind: plough, disc_harrow,
                     tine_harrow, cultivator, roller, seed_drill, planter,
                     fertiliser, sprayer, mower, tedder, rake, round_baler,
                     square_baler, bale_wrapper, bale_spike
  farming/trailer    grain (tips), bale, livestock (a ramp), slurry,
                     chaser_bin, muck_spreader, feed_mixer, bowser
  farming/horse      for a team of horses: plough, reaper, hay_rake,
                     seed_cart
  farming/equipment  pivot (irrigation, spans long), hose_reel,
                     grain_auger, grain_dryer, feed_bin, milk_tank, parlour,
                     calf_hutch, crush, hurdle_pen, ring_feeder, beehives,
                     polytunnel, silage_clamp, slurry_store, hen_house
  farming/produce    bales (round, square, big, wrapped, a stack), heaps of
                     grain, maize, roots and silage, crates of vegetables
  farming/field      8 m tiles, rows along z: ploughed, ridged, drilled,
                     young, wheat, maize, sunflower, rape, beet, cabbage,
                     vines, stubble, windrows, ley, yard
  farming/patch      scenes: harvest, ploughing, haymaking, dairy, yard,
                     market_garden

Machines face +z with their tyres on y = 0. Everything that is towed has a
"tongue" socket (kind "hitch") as high as every tractor's "hitch", so any
goes behind any:

    rig = asm.attach(tractor, "hitch", registry.build("farming/implement", "plough"), "tongue")

Joints are in meta["joints"]: wheels spin, front wheels (or the front half
of an articulated tractor) steer, reels, rotors and flywheels turn, and
one working part each moves in meta["work_clip"]. Clips: idle, drive, left,
right and the working part's own (lift, tip, fold, unload, lower, ...).
Drivers sit at "rider". Standard library only.
"""

import math

from .. import assembly as asm
from .. import beast
from .. import scatter
from .. import shapes as S
from ..mesh import Mesh, Model, box, compose, cylinder, extrude, flat_poly, rot_x, rot_y, rot_z, sphere, translate
from ..registry import Param, build as build_asset, register
from . import vehicles as V
from .items import hoop, rng_for

LAYOUT = "farm"
TAU = 2 * math.pi
HITCH_Y = 0.55  # metres: where every tractor and everything towed meet
PAINTS = ["farm_green", "farm_red", "farm_blue", "farm_yellow", "farm_cream", "farm_grey"]
_bar, _path, _pane, _add = V._bar, V._path, V._pane, V._add


def _rng(*key):
    return rng_for("farming", *key)


def _model(name, kind, **meta):
    return Model(name, {"atlas": LAYOUT, "kind": kind, **meta})


def _joint(m, part, axis, lo=0.0, hi=0.0, spin=None, role=None):
    V._joint(m, part, axis, lo, hi, spin, role)


def _bounds(m):
    return m.world_mesh().bounds()


def _done(m, seat=None, top_speed=0.0, wheel_r=0.0):
    """height, footprint, length and a box to bump into."""
    lo, hi = _bounds(m)
    m.meta.update(height=round(hi[1], 2), length=round(hi[2] - lo[2], 2), width=round(hi[0] - lo[0], 2),
                  footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    if top_speed:
        m.meta["top_speed"] = top_speed
    if wheel_r:
        m.meta["wheel_radius"] = wheel_r
    m.meta.setdefault("wheels", [])
    if seat:
        asm.add_socket(m, "rider", seat, (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=0.4, kind="seat")
        m.meta["seat_height"] = round(seat[1], 2)
    if not m.meta.get("colliders"):
        part = "body" if "body" in m.parts else next(iter(m.parts))
        asm.box_collider(m, part, (lo[0] * 0.95, max(0.0, lo[1]), lo[2]), (hi[0] * 0.95, hi[1], hi[2]))
    return m


# --------------------------------------------------------------------------- wheels and shared pieces

def wheel(r, w, rim="farm_yellow", lugs=True, dual=False, steel=False):
    """A farm wheel about the x axis: a deep tyre with slanting lugs that meet staggered in the
    middle (20 a side, so it looks the same after a tenth of a turn), or a spoked steel one."""
    if steel:
        m = S.lathe([(r * 0.93, -w / 2), (r, -w / 2), (r, w / 2), (r * 0.93, w / 2), (r * 0.93, -w / 2)], 20, "iron",
                    caps=False, follow=True)
        m.merge(cylinder(r * 0.16, r * 0.16, w * 1.3, "iron", 10, "y"))
        for k in range(10):
            a = TAU * k / 10
            m.merge(_bar((0.0, w * 0.3 * (-1) ** k, 0.0), (r * 0.95 * math.cos(a), 0.0, r * 0.95 * math.sin(a)),
                         r * 0.025, rim, 5))
        for k in range(20):
            a = TAU * k / 20
            m.merge(box(0.04, w * 1.02, r * 0.05, "rust", center=(r + 0.01, 0.0, 0.0)).transformed(rot_y(-a)))
        return m.transformed(rot_z(-math.pi / 2))
    ri = r * 0.56
    prof = [(ri, -w * 0.4), (r * 0.8, -w * 0.5), (r * 0.94, -w * 0.46), (r * 0.955, 0.0), (r * 0.94, w * 0.46),
            (r * 0.8, w * 0.5), (ri, w * 0.4)]
    m = S.lathe(prof, 20, "rubber", caps=False, follow=True)
    if lugs:
        for k in range(20):
            for s in (-1, 1):
                a = TAU * (k + (0.25 if s > 0 else -0.25)) / 20
                bar = box(r * 0.07, w * 0.5, r * 0.055, "tyre_lug", center=(0.0, s * w * 0.245, 0.0))
                m.merge(bar.transformed(compose(rot_y(-a), translate(r * 0.965, 0.0, 0.0), rot_x(s * 0.55))))
    else:
        m.merge(S.lathe([(r * 0.95, -w * 0.4), (r, -w * 0.3), (r, w * 0.3), (r * 0.95, w * 0.4)], 20, "rubber",
                        caps=False, follow=True))
    disc = [(0.0, -w * 0.25), (ri * 0.9, -w * 0.25), (ri * 1.02, -w * 0.42), (ri * 1.02, w * 0.42),
            (ri * 0.86, w * 0.36),
            (ri * 0.6, w * 0.1), (ri * 0.34, w * 0.14), (0.0, w * 0.14)]
    m.merge(S.lathe(disc, 20, rim, caps=False, follow=True))
    m.merge(cylinder(ri * 0.26, ri * 0.2, w * 0.2, "gunmetal", 10, "y", (0.0, w * 0.2, 0.0)))
    for k in range(10):
        a = TAU * k / 10
        m.merge(cylinder(r * 0.02, r * 0.02, 0.04, "steel", 6, "y", (ri * 0.46 * math.cos(a), w * 0.13,
                                                                     ri * 0.46 * math.sin(a))))
    if dual:
        m.merge(wheel(r, w, rim, lugs).transformed(compose(translate(0.0, w * 1.25, 0.0), rot_z(math.pi / 2))))
    return m.transformed(rot_z(-math.pi / 2))


def _wheels(m, x, z, r, w, rim="farm_yellow", name="wheel", steer=False, parent="body", lugs=True, dual=False,
            steel=False, base=(0.0, 0.0, 0.0)):
    """A pair of wheels on an axle at z, x either side; `base` is where the parent part stands."""
    one = wheel(r, w, rim, lugs, dual, steel)
    for s, side in ((1, "l"), (-1, "r")):
        mesh = one if s > 0 else one.transformed(rot_y(math.pi))
        at = (s * x - base[0], r - base[1], z - base[2])
        if steer:
            m.add(f"steer_{name}_{side}", Mesh(), at, parent=parent)
            _joint(m, f"steer_{name}_{side}", "y", -0.6, 0.6, role="steer")
            V._wheel_part(m, f"{name}_{side}", mesh, (0.0, 0.0, 0.0), f"steer_{name}_{side}")
        else:
            V._wheel_part(m, f"{name}_{side}", mesh, at, parent)


def _track(L, r, w, mat="track_belt"):
    """A crawler track about x: a belt round two wheels L apart, rollers between them (on y = 0)."""
    m = Mesh()
    seg = 10
    pts = []
    for k in range(seg + 1):
        a = -math.pi / 2 + math.pi * k / seg
        pts.append((L / 2 + r * math.cos(a), r + r * math.sin(a)))
    for k in range(seg + 1):
        a = math.pi / 2 + math.pi * k / seg
        pts.append((-L / 2 + r * math.cos(a), r + r * math.sin(a)))
    m.merge(extrude(pts, w, {"default": mat, "left": "rubber", "right": "rubber"}))
    for s in (1, -1):
        for z, rr in ((L / 2, r * 0.8), (-L / 2, r * 0.8), (0.0, r * 0.36), (L / 4, r * 0.36), (-L / 4, r * 0.36)):
            y = r if rr > r * 0.5 else r * 0.5
            m.merge(cylinder(rr, rr, 0.06, "gunmetal", 14, "x", (s * (w / 2 + 0.01), y, z),
                             cap_mats=("farm_grey",) * 2))
    n = int(L / 0.24)
    for k in range(n):  # the bars it grips with
        z = -L / 2 + (k + 0.5) * L / n
        for y in (0.02, 2 * r - 0.02):
            m.merge(box(w * 0.96, 0.05, 0.06, mat, center=(0.0, y + (0.005 if y < r else 0.0), z)))
    return m


def _cab(m, z0, z1, y0, y1, w, paint, roof="farm_cream", rake=0.12):
    """A driver's cab: corner posts, tinted panes, a roof with lamps and a beacon, a seat and a wheel inside."""
    hw = w / 2
    for s in (1, -1):
        m.merge(_bar((s * hw, y0, z1), (s * (hw - 0.06), y1, z1 - rake), 0.035, "paint_black"))
        m.merge(_bar((s * hw, y0, z0), (s * (hw - 0.06), y1, z0 + 0.04), 0.035, "paint_black"))
        m.merge(_bar((s * hw, y0, (z0 + z1) / 2 - 0.1), (s * (hw - 0.06), y1, (z0 + z1) / 2 - 0.1), 0.025,
                     "paint_black"))
        mid = (z0 + z1) / 2 - 0.1
        for a, b in ((z0 + 0.05, mid - 0.04), (mid + 0.04, z1 - 0.05 - rake * 0.5)):
            m.merge(_pane([(s * hw, y0 + 0.04, a), (s * hw, y0 + 0.04, b), (s * (hw - 0.05), y1 - 0.05, b - rake * 0.4),
                           (s * (hw - 0.05), y1 - 0.05, a)], "cab_glass", (s, 0.03, 0.0), -0.02, 0.012))
    m.merge(_pane([(-hw + 0.05, y0 + 0.04, z1), (hw - 0.05, y0 + 0.04, z1), (hw - 0.1, y1 - 0.05, z1 - rake),
                   (-hw + 0.1, y1 - 0.05, z1 - rake)], "cab_glass", (0.0, 0.1, 1.0), -0.01, 0.012))
    m.merge(_pane([(-hw + 0.05, y0 + 0.04, z0), (hw - 0.05, y0 + 0.04, z0), (hw - 0.1, y1 - 0.05, z0 + 0.04),
                   (-hw + 0.1, y1 - 0.05, z0 + 0.04)], "cab_glass", (0.0, 0.0, -1.0), -0.01, 0.012))
    m.merge(S.bevel_box(w + 0.12, 0.16, z1 - z0 + 0.16, 0.05, roof, (0.0, y1 + 0.07, (z0 + z1) / 2 - rake * 0.3)))
    for s in (1, -1):
        m.merge(box(0.18, 0.09, 0.05, "headlamp", center=(s * (hw - 0.15), y1 + 0.06, z1 - rake * 0.3 + 0.1)))
        m.merge(box(0.18, 0.09, 0.05, "lamp_white", center=(s * (hw - 0.15), y1 + 0.06, z0 - rake * 0.3 - 0.1)))
        arm = (s * hw, y1 - 0.25, z1 - 0.06)
        m.merge(_bar(arm, _add(arm, (s * 0.26, 0.05, 0.08)), 0.014, "paint_black"))
        m.merge(box(0.16, 0.3, 0.04, "paint_black", center=_add(arm, (s * 0.32, -0.08, 0.08))))
    m.merge(cylinder(0.05, 0.045, 0.12, "lamp_amber", 8, "y", (-(hw - 0.12), y1 + 0.2, z0 + 0.1)))
    m.merge(box(w - 0.08, 0.05, z1 - z0 - 0.06, "tread_plate", center=(0.0, y0 - 0.01, (z0 + z1) / 2)))
    _seat(m, 0.0, y0, z0 + 0.42)


def _seat(m, x, y, z):
    """A sprung seat with a back, and a steering wheel on its column in front."""
    m.merge(box(0.3, 0.28, 0.3, "paint_black", center=(x, y + 0.14, z)))
    m.merge(S.bevel_box(0.48, 0.12, 0.46, 0.04, "seat_vinyl", (x, y + 0.34, z)))
    m.merge(S.bevel_box(0.46, 0.48, 0.1, 0.04, "seat_vinyl", (x, y + 0.62, z - 0.22)))
    m.merge(_bar((x, y, z + 0.72), (x, y + 0.66, z + 0.48), 0.03, "paint_black"))
    ring_ = hoop(0.19, 0.016, "grip_rubber", 0.0, 14, "y").transformed(rot_x(0.5))
    m.merge(ring_.transformed(translate(x, y + 0.68, z + 0.47)))


def _hitch(m, z, part="body", y=HITCH_Y, base=(0.0, 0.0, 0.0)):
    asm.add_socket(m, "hitch", (0.0, y - base[1], z - base[2]), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), part=part, size=0.4,
                   kind="hitch")


def _linkage(m, z):
    """The arms at the back: two lift arms, a top link and the drawbar between them, reaching z."""
    for s in (1, -1):
        m.merge(_bar((s * 0.22, HITCH_Y + 0.05, z + 0.62), (s * 0.4, HITCH_Y, z), 0.04, "gunmetal"))
        m.merge(_bar((s * 0.3, HITCH_Y + 0.55, z + 0.62), (s * 0.35, HITCH_Y + 0.03, z + 0.2), 0.022, "hydraulic"))
        m.merge(cylinder(0.05, 0.05, 0.08, "steel", 8, "x", (s * 0.4, HITCH_Y, z)))
    m.merge(_bar((0.0, HITCH_Y + 0.5, z + 0.62), (0.0, HITCH_Y + 0.45, z + 0.04), 0.03, "gunmetal"))
    m.merge(box(0.14, 0.06, 0.6, "gunmetal", center=(0.0, HITCH_Y - 0.12, z + 0.3)))


def _tongue(m, z, part="body", kind="hitch"):
    asm.add_socket(m, "tongue", (0.0, HITCH_Y, z), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), part=part, size=0.4, kind=kind)


def _headstock(m, z, paint, w=0.8):
    """The A-frame a mounted tool hangs from (its pins at z)."""
    m.merge(box(w + 0.12, 0.1, 0.1, paint, center=(0.0, HITCH_Y - 0.02, z - 0.1)))
    for s in (1, -1):
        m.merge(box(0.06, 0.24, 0.16, paint, center=(s * w / 2, HITCH_Y, z - 0.06)))
        m.merge(_bar((s * w / 2, HITCH_Y, z - 0.1), (0.0, HITCH_Y + 0.52, z - 0.1), 0.035, paint))
    m.merge(box(0.1, 0.12, 0.12, "gunmetal", center=(0.0, HITCH_Y + 0.5, z - 0.08)))


def _drawbar(m, z, z_back, paint, w=0.8, y_back=None):
    """An A-shaped drawbar from the ring at z back to a chassis at z_back."""
    y1 = HITCH_Y if y_back is None else y_back
    for s in (1, -1):
        m.merge(_bar((0.0, HITCH_Y, z - 0.12), (s * w / 2, y1, z_back), 0.05, paint, 4))
    m.merge(cylinder(0.07, 0.07, 0.06, "gunmetal", 10, "y", (0.0, HITCH_Y, z - 0.07)))
    m.merge(_bar((0.0, HITCH_Y + 0.12, z - 0.02), (0.0, y1 + 0.12, z_back), 0.035, "paint_yellow",
                 6))  # the shaft's guard
    m.merge(_bar((0.16, HITCH_Y, z - 0.55), (0.16, 0.0 + 0.03, z - 0.55), 0.03, "gunmetal"))  # the jockey leg
    m.merge(box(0.18, 0.03, 0.18, "gunmetal", center=(0.16, 0.015, z - 0.55)))


def _fender(m, x, r, z, w, mat, a0=-1.25, a1=1.0, gap=0.1):
    m.merge(V._fender(r, w, (x, r, z), a0, a1, mat, gap, 0.035))


def _paint_of(rng, paint):
    return paint if paint in PAINTS else rng.pick(PAINTS[:4])


def _rim_of(paint):
    return {"farm_green": "farm_grey", "farm_red": "farm_cream", "farm_blue": "farm_cream",
            "farm_yellow": "farm_grey",
            "farm_cream": "farm_red", "farm_grey": "farm_red"}[paint]


def _triangle(m, z, y, x=0.0):
    m.merge(_pane([(x - 0.2, y, z), (x + 0.2, y, z), (x + 0.2, y + 0.36, z), (x - 0.2, y + 0.36, z)], "slow_triangle",
                  (0.0, 0.0, -1.0), 0.004, 0.01))


# --------------------------------------------------------------------------- tractors

TRACTORS = {  # wheelbase, rear (r, w), front (r, w), track, hood (width, height, length), cab, top speed
    "classic": (1.95, (0.66, 0.3), (0.34, 0.14), 0.72, (0.52, 0.62, 1.5), None, 7.0),
    "compact": (1.6, (0.5, 0.3), (0.34, 0.2), 0.52, (0.62, 0.52, 1.05), "bar", 7.0),
    "utility": (2.25, (0.8, 0.42), (0.55, 0.32), 0.8, (0.78, 0.78, 1.55), "cab", 11.0),
    "loader": (2.25, (0.8, 0.42), (0.55, 0.32), 0.8, (0.78, 0.78, 1.55), "cab", 11.0),
    "row_crop": (2.95, (1.0, 0.5), (0.76, 0.42), 0.95, (0.86, 0.95, 2.2), "cab", 13.0),
}


def tractor(variant="utility", seed=0, paint="any"):
    rng = _rng("tractor", variant, seed)
    paint = _paint_of(rng, paint)
    m = _model(f"tractor_{variant}_{seed}", "vehicle", vehicle="tractor", variant=variant, paint=paint)
    if variant == "articulated":
        return _articulated(m, paint)
    if variant == "crawler":
        return _crawler(m, paint)
    if variant == "traction_engine":
        return _traction_engine(m, paint)
    wb, (rr, rw), (fr, fw), tx, (hw, hh, hl), cab, top = TRACTORS[variant]
    b = Mesh()
    rim = _rim_of(paint)
    zr, zf = -wb / 2, wb / 2
    base = rr + 0.02  # the transmission's middle
    nose = zf + (0.18 if variant != "classic" else 0.12)
    back = nose - hl
    hy = max(base + 0.12, fr + 0.32)  # the hood's underside
    b.merge(S.bevel_box(0.44, 0.52, back - zr + 0.55, 0.05, "gunmetal", (0.0, base, (back + zr) / 2 + 0.0)))
    b.merge(box(0.4, 0.36, hl + 0.1, "gunmetal", center=(0.0, hy - 0.1, (nose + back) / 2 - 0.05)))  # the engine block
    b.merge(cylinder(0.13, 0.13, tx * 2 - rw, "gunmetal", 10, "x", (0.0, rr, zr)))  # rear axle
    b.merge(cylinder(0.07, 0.07, tx * 2 - fw * 1.4, "gunmetal", 8, "x", (0.0, fr, zf - 0.02)))
    b.merge(_bar((0.0, fr, zf - 0.02), (0.0, hy, zf - 0.02), 0.1, "gunmetal", 8))
    # the hood: rounded shoulders, a grille and lamps in the nose, louvres along the sides
    prof = [(back, hy), (nose, hy), (nose, hy + hh * 0.72), (nose - hh * 0.22, hy + hh * 0.96), (back, hy + hh)]
    b.merge(extrude(prof, hw, paint))
    b.merge(extrude([(back, hy + hh - 0.01), (nose - hh * 0.3, hy + hh * 0.94), (nose - hh * 0.4, hy + hh * 1.02),
                     (back, hy + hh * 1.07)], hw * 0.72, paint))
    b.merge(V._front_pane(nose, -hw * 0.38, hw * 0.38, hy + 0.05, hy + hh * 0.66, "grille", 0.004))
    for s in (1, -1):
        b.merge(_pane([(s * hw / 2, hy + 0.08, back + 0.12), (s * hw / 2, hy + 0.08, nose - 0.16),
                       (s * hw / 2, hy + hh * 0.5, nose - 0.2), (s * hw / 2, hy + hh * 0.5, back + 0.12)], "grate",
                      (s, 0.0, 0.0), 0.004))
        if variant == "classic":
            at = (s * (hw / 2 + 0.12), hy + hh * 0.55, nose - 0.25)
            b.merge(cylinder(0.05, 0.1, 0.14, paint, 12, "z", at, cap_mats=(paint, "headlamp")))
            b.merge(_bar((s * hw / 2, at[1], at[2] - 0.02), (at[0], at[1], at[2] - 0.02), 0.018, "paint_black"))
        else:
            b.merge(V._front_pane(nose, s * hw * 0.44 - 0.05, s * hw * 0.44 + 0.05, hy + hh * 0.42, hy + hh * 0.6,
                                  "headlamp", 0.006))
    if variant in ("utility", "row_crop", "loader"):  # weights on the nose
        for k in range(6):
            b.merge(box(0.075, 0.3, 0.2, "farm_grey" if k % 2 else "paint_black", center=((k - 2.5) * 0.08, hy - 0.08,
                                                                                          nose + 0.12)))
    ex = (hw / 2 - 0.08, back + hl * 0.45)
    b.merge(cylinder(0.035, 0.035, 0.7, "exhaust_pipe", 10, "y", (ex[0], hy + hh + 0.35, ex[1])))
    b.merge(cylinder(0.06, 0.06, 0.34, "exhaust_pipe" if variant == "classic" else "paint_black", 10, "y",
                     (ex[0], hy + hh + 0.24, ex[1])))
    deck = max(rr + 0.24, hy - 0.02)
    b.merge(box(max(0.7, tx * 2 - rw - 0.12), 0.06, back - zr + 0.42, "tread_plate",
                center=(0.0, deck, (back + zr) / 2 - 0.1)))
    for s in (1, -1):
        _fender(b, s * tx, rr, zr, rw + 0.08, paint)
        b.merge(box(0.16, 0.08, 0.05, "tail_lamp", center=(s * tx, rr * 1.95, zr - rr * 0.78)))
        if variant == "row_crop":
            _fender(b, s * tx * 0.98, fr, zf, fw + 0.04, "paint_black", -1.0, 0.5, 0.09)
        for k in range(2 if cab == "cab" else 1):
            b.merge(box(0.26, 0.04, 0.3, "tread_plate", center=(s * (tx - 0.1), deck - 0.28 * (k + 1), back - 0.3)))
    seat_z = zr + 0.28
    if cab == "cab":
        _cab(b, zr - 0.32, back + 0.1, deck + 0.04, deck + 1.52, min(1.5, tx * 2 - rw * 0.4), paint,
             roof="farm_cream" if paint != "farm_cream" else "farm_red")
        seat_z = zr + 0.1
    else:
        _seat(b, 0.0, deck, seat_z)
        b.merge(box(hw * 0.8, 0.24, 0.1, "paint_black", center=(0.0, hy + hh - 0.1, back - 0.05)))
        for k in (-1, 0, 1):
            b.merge(cylinder(0.05, 0.05, 0.02, "steel", 12, "z", (k * 0.13, hy + hh - 0.08, back - 0.108),
                             cap_mats=("gauge_face", "gauge_face")))
        if cab == "bar":
            for s in (1, -1):
                b.merge(_path([(s * 0.42, deck, zr - 0.18), (s * 0.42, deck + 1.25, zr - 0.22),
                               (0.0, deck + 1.3, zr - 0.22)],
                              0.035, "paint_black"))
    _linkage(b, zr - rr - 0.12)
    if cab == "cab":
        _triangle(b, zr - 0.38, deck + 0.08)
    m.add("body", b)
    if variant == "loader":
        _loader_arms(m, paint, (0.62, hy + 0.36, back + 0.35), nose + 0.65)
    _wheels(m, tx, zr, rr, rw, rim, "rear")
    _wheels(m, tx * (0.98 if fr > 0.4 or variant == "compact" else 0.62 if variant == "classic" else 1.0), zf, fr, fw,
            rim, "front", steer=True,
            lugs=variant != "classic")
    _hitch(m, zr - rr - 0.12)
    m.meta["wheelbase"] = wb
    return _done(m, (0.0, deck + 0.4, seat_z), top, rr)


def _bucket(w, mat):
    """A digging bucket, its cutting edge on y = 0, its back plate at z = 0."""
    m = Mesh()
    prof = [(0.0, 0.05), (0.62, 0.0), (0.64, 0.03), (0.1, 0.1), (0.05, 0.5), (-0.05, 0.52)]
    m.merge(extrude(prof, w, {"default": mat, "top": "share_steel"}))
    for s in (1, -1):
        m.merge(extrude([(0.0, 0.05), (0.6, 0.02), (0.18, 0.5), (-0.04, 0.5)], 0.03, mat, x_center=s * w / 2))
    for k in range(6):
        m.merge(box(0.06, 0.03, 0.12, "share_steel", center=((k - 2.5) * w / 6.2, 0.02, 0.68)))
    return m


def _loader_arms(m, paint, pivot, reach):
    """A front loader: two arms from pivots by the hood down to a bucket ahead of the wheels."""
    x, y, z = pivot
    arms = Mesh()
    L = reach - z
    for s in (1, -1):
        arms.merge(_path([(s * x, 0.0, 0.0), (s * x, 0.05, L * 0.55), (s * x, 0.42 - y, L)], 0.06, paint, 4))
        arms.merge(_bar((s * x, -0.5, 0.1), (s * x, -0.02, L * 0.5), 0.03, "hydraulic"))
    arms.merge(_bar((-x, 0.0, L * 0.6), (x, 0.0, L * 0.6), 0.045, paint))
    arms.merge(_bucket(1.9, "farm_grey").transformed(translate(0.0, 0.03 - y, L + 0.05)))
    arms.merge(box(1.4, 0.1, 0.1, paint, center=(0.0, 0.42 - y, L)))
    m.add("arms", arms, (0.0, y, z), parent="body")
    for s in (1, -1):
        m.parts["body"].mesh.merge(box(0.1, 0.8, 0.14, paint, center=(s * (x + 0.02), y - 0.3, z)))
    _joint(m, "arms", "x", -0.75, 0.0, role="work")
    m.meta["work_clip"] = "lift"


def _articulated(m, paint):
    """Two halves on twin wheels, joined in the middle: the front half steers."""
    r, w, rim = 1.0, 0.55, _rim_of(paint)
    b = Mesh()
    zr, zf = -1.75, 1.75
    b.merge(S.bevel_box(0.9, 0.6, 2.6, 0.06, "gunmetal", (0.0, 1.05, zr + 0.35)))
    b.merge(S.bevel_box(1.5, 0.5, 1.9, 0.06, paint, (0.0, 1.62, zr - 0.05)))
    b.merge(box(1.2, 0.34, 0.5, "tank_silver", center=(0.0, 2.02, zr - 0.4)))
    for s in (1, -1):
        _fender(b, s * 1.35, r, zr, 1.5, paint, -0.9, 0.9, 0.12)
        b.merge(box(0.2, 0.1, 0.05, "tail_lamp", center=(s * 0.6, 1.7, zr - 1.02)))
    b.merge(cylinder(0.14, 0.14, 1.6, "gunmetal", 10, "x", (0.0, r, zr)))
    _triangle(b, zr - 1.0, 1.45)
    _linkage(b, zr - r - 0.25)
    b.merge(cylinder(0.2, 0.2, 0.7, "steel", 12, "y", (0.0, 1.0, 0.0)))
    m.add("body", b)
    f = Mesh()  # the front half, about the pin at z = 0
    f.merge(S.bevel_box(0.9, 0.6, 3.0, 0.06, "gunmetal", (0.0, 1.05, 1.5)))
    f.merge(extrude([(1.0, 1.3), (3.0, 1.3), (3.0, 2.05), (2.75, 2.3), (1.0, 2.45)], 1.1, paint))
    f.merge(V._front_pane(3.0, -0.45, 0.45, 1.36, 2.0, "grille", 0.004))
    for s in (1, -1):
        f.merge(V._front_pane(3.0, s * 0.5 - 0.05, s * 0.5 + 0.05, 1.7, 1.95, "headlamp", 0.006))
        f.merge(_pane([(s * 0.55, 1.45, 1.2), (s * 0.55, 1.45, 2.8), (s * 0.55, 1.95, 2.75), (s * 0.55, 1.95, 1.2)],
                      "grate",
                      (s, 0.0, 0.0), 0.004))
        _fender(f, s * 1.35, r, zf, 1.5, paint, -0.9, 0.9, 0.12)
        for k in range(3):
            f.merge(box(0.3, 0.04, 0.34, "tread_plate", center=(s * 0.84, 0.7 + 0.3 * k, 0.62)))
    f.merge(cylinder(0.14, 0.14, 1.6, "gunmetal", 10, "x", (0.0, r, zf)))
    f.merge(cylinder(0.09, 0.09, 0.9, "exhaust_pipe", 10, "y", (0.42, 2.8, 1.35)))
    _cab(f, -0.35, 1.15, 1.6, 3.2, 1.6, paint)
    m.add("front", f, (0.0, 0.0, 0.0), parent="body")
    _joint(m, "front", "y", -0.6, 0.6, role="steer")
    _wheels(m, 1.02, zr, r, w, rim, "rear", dual=True)
    _wheels(m, 1.02, zf, r, w, rim, "front", dual=True, parent="front")
    _hitch(m, zr - r - 0.25)
    m.meta["wheelbase"] = zf - zr
    return _done(m, (0.0, 2.0, 0.07), 11.0, r)


def _crawler(m, paint):
    b = Mesh()
    b.merge(S.bevel_box(0.9, 0.5, 3.6, 0.06, "gunmetal", (0.0, 0.95, 0.1)))
    b.merge(extrude([(0.25, 1.15), (2.35, 1.15), (2.35, 1.9), (2.1, 2.15), (0.25, 2.3)], 1.0, paint))
    b.merge(V._front_pane(2.35, -0.4, 0.4, 1.2, 1.85, "grille", 0.004))
    for s in (1, -1):
        b.merge(_track(2.5, 0.62, 0.62).transformed(translate(s * 1.05, 0.0, 0.1)))
        b.merge(box(0.7, 0.05, 3.7, paint, center=(s * 1.05, 1.42, 0.1)))
        b.merge(box(0.12, 0.35, 0.5, "gunmetal", center=(s * 0.55, 0.9, 0.1)))
        b.merge(V._front_pane(2.35, s * 0.44 - 0.05, s * 0.44 + 0.05, 1.55, 1.8, "headlamp", 0.006))
        b.merge(_pane([(s * 0.5, 1.3, 0.5), (s * 0.5, 1.3, 2.1), (s * 0.5, 1.8, 2.05), (s * 0.5, 1.8, 0.5)], "grate",
                      (s, 0.0, 0.0), 0.004))
        b.merge(box(0.16, 0.08, 0.05, "tail_lamp", center=(s * 1.05, 1.34, -1.77)))
    b.merge(cylinder(0.07, 0.07, 0.85, "exhaust_pipe", 10, "y", (0.38, 2.6, 0.9)))
    _cab(b, -1.35, 0.25, 1.45, 3.0, 1.5, paint)
    _linkage(b, -2.05)
    _triangle(b, -1.4, 1.5)
    m.add("body", b)
    _hitch(m, -2.05)
    return _done(m, (0.0, 1.85, -0.93), 11.0)


def _traction_engine(m, paint):
    """A steam traction engine: a boiler on steel wheels, a flywheel at its side, a canopy over the driver."""
    b = Mesh()
    zr, zf, rr, fr = -1.0, 1.75, 0.95, 0.6
    b.merge(cylinder(0.46, 0.46, 2.3, paint, 18, "z", (0.0, 1.45, 0.75), cap_mats=(paint, "paint_black")))
    for z in (-0.2, 0.55, 1.3, 1.86):
        b.merge(cylinder(0.475, 0.475, 0.05, "brass", 18, "z", (0.0, 1.45, z)))
    b.merge(cylinder(0.4, 0.4, 0.06, "iron", 18, "z", (0.0, 1.45, 1.93), cap_mats=("iron", "iron")))
    b.merge(S.bevel_box(1.0, 1.15, 1.0, 0.05, paint, (0.0, 1.3, -0.65)))  # the firebox
    b.merge(S.lathe([(0.16, 1.8), (0.14, 2.7), (0.15, 3.0), (0.24, 3.08), (0.2, 3.2)], 14, "paint_black",
                    [None, None, "brass", None],
                    center=(0.0, 0.0, 1.62)))
    b.merge(S.bevel_box(0.4, 0.34, 0.8, 0.04, "paint_black", (0.0, 2.04, 0.75)))  # the cylinder block
    b.merge(cylinder(0.05, 0.05, 1.0, "steel", 8, "z", (0.0, 2.06, 0.0)))
    b.merge(cylinder(0.045, 0.045, 1.3, "steel", 8, "x", (-0.15, 2.0, -0.45)))  # the crankshaft
    b.merge(cylinder(0.1, 0.07, 0.3, "brass", 10, "y", (0.0, 2.35, 0.95)))  # the safety valve
    b.merge(box(1.3, 0.08, 1.2, "planks", center=(0.0, 0.92, -1.75)))  # the footplate and coal
    for s in (1, -1):
        b.merge(box(0.06, 0.7, 1.2, paint, center=(s * 0.62, 1.25, -1.75)))
        for z in (-2.2, 0.5):
            b.merge(_bar((s * 0.58, 1.5, z), (s * 0.62, 3.3, z), 0.03, "paint_black"))
    b.merge(box(1.26, 0.8, 0.06, paint, center=(0.0, 1.3, -2.35)))
    b.merge(box(0.9, 0.3, 0.35, "paint_black", center=(0.0, 1.35, -2.12)))
    b.merge(box(1.5, 0.05, 3.1, {"default": "farm_cream", "bottom": "planks"}, center=(0.0, 3.32, -0.85)))
    b.merge(hoop(0.22, 0.018, "brass", 0.0, 14, "y").transformed(compose(translate(-0.3, 1.95, -1.32), rot_x(0.9))))
    b.merge(_bar((-0.3, 1.94, -1.3), (-0.3, 1.4, -0.9), 0.02, "iron"))
    b.merge(cylinder(0.07, 0.07, 1.4, "iron", 8, "x", (0.0, fr, zf)))
    b.merge(_bar((0.0, fr, zf), (0.0, 1.1, zf), 0.12, "iron", 8))
    b.merge(cylinder(0.1, 0.1, 1.7, "iron", 8, "x", (0.0, rr, zr)))
    b.merge(box(0.14, 0.1, 0.5, "iron", center=(0.0, HITCH_Y, -2.55)))
    b.merge(box(0.3, 0.5, 0.1, "iron", center=(0.0, 0.72, -2.35)))
    m.add("body", b)
    fly = S.lathe([(0.52, -0.07), (0.6, -0.07), (0.6, 0.07), (0.52, 0.07), (0.52, -0.07)], 20, "farm_red", caps=False,
                  follow=True)
    for k in range(5):
        a = TAU * k / 5
        fly.merge(_bar((0.0, 0.0, 0.0), (0.56 * math.cos(a), 0.0, 0.56 * math.sin(a)), 0.03, "farm_red", 5))
    m.add("flywheel", fly.transformed(rot_z(-math.pi / 2)), (0.72, 2.0, -0.45), parent="body")
    _joint(m, "flywheel", "x", spin=TAU / 5)
    _wheels(m, 0.92, zr, rr, 0.4, "farm_red", "rear", steel=True)
    _wheels(m, 0.72, zf, fr, 0.24, "farm_red", "front", steer=True, steel=True)
    _hitch(m, -2.8)
    m.meta["wheelbase"] = zf - zr
    asm.add_socket(m, "smoke", (0.0, 3.2, 1.62), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=0.2, kind="effect")
    return _done(m, (0.0, 1.5, -2.05), 3.0, rr)


# --------------------------------------------------------------------------- harvesters

def _reel(w, r, bats=6):
    """A combine's reel about x: bats with tines on spiders."""
    m = Mesh()
    m.merge(cylinder(0.05, 0.05, w, "gunmetal", 8, "x"))
    n = max(2, int(w / 1.6) + 1)
    for k in range(bats):
        a = TAU * k / bats
        c = (0.0, r * math.sin(a), r * math.cos(a))
        m.merge(box(w, 0.05, 0.05, "farm_yellow", center=c))
        for i in range(n):
            x = -w / 2 + 0.06 + i * (w - 0.12) / (n - 1)
            m.merge(_bar((x, 0.0, 0.0), (x, c[1], c[2]), 0.018, "gunmetal", 4))
        for i in range(int(w / 0.3)):
            x = -w / 2 + 0.15 + i * 0.3
            m.merge(box(0.015, 0.2, 0.015, "tine_steel", center=(x, c[1] - 0.1, c[2])))
    return m


def _header(m, w, z, kind, paint):
    """The cutting head across the front, at z (its back): a table, a crossing auger and a reel, or
    snouts that part the rows of maize. It is part "header" and lifts."""
    h = Mesh()
    h.merge(box(w, 0.08, 1.0, "farm_grey", center=(0.0, 0.2, 0.5)))
    h.merge(box(w, 0.75, 0.08, paint, center=(0.0, 0.55, 0.04)))
    h.merge(box(0.9, 0.7, 0.5, paint, center=(0.0, 0.65, -0.2)))
    for s in (1, -1):
        h.merge(extrude([(0.0, 0.12), (1.5, 0.08), (1.25, 0.3), (0.5, 0.85), (0.0, 0.92)], 0.08, paint,
                        x_center=s * w / 2))
    m.add("header", h, (0.0, 0.0, z), parent="body")
    aug = cylinder(0.2, 0.2, w - 0.2, "auger_flight", 12, "x")
    if kind == "reel":
        for k in range(int(w / 0.12)):
            h.merge(box(0.05, 0.03, 0.16, "steel", center=(-w / 2 + 0.1 + k * 0.12, 0.2, 1.06)))
        m.add("cross_auger", aug, (0.0, 0.5, 0.45), parent="header")
        _joint(m, "cross_auger", "x", spin=TAU / 3)
        m.add("reel", _reel(w - 0.3, 0.52), (0.0, 0.95, 1.0), parent="header")
        _joint(m, "reel", "x", spin=TAU / 6)
        for s in (1, -1):
            h.merge(_bar((s * (w / 2 - 0.06), 0.9, 0.05), (s * (w / 2 - 0.06), 0.95, 1.0), 0.04, paint, 4))
    else:
        n = int(round(w / 0.75))
        for k in range(n + 1):
            x = -w / 2 + k * w / n
            h.merge(beast.tube([(x, 0.4, 0.5), (x, 0.42, 1.0), (x, 0.16, 1.95)], [(0.2, 0.22), (0.17, 0.17),
                                                                                  (0.02, 0.02)],
                               "farm_yellow", 8))
        m.add("cross_auger", aug, (0.0, 0.62, 0.32), parent="header")
        _joint(m, "cross_auger", "x", spin=TAU / 3)
    return h


def harvester(variant="combine", seed=0, paint="any"):
    rng = _rng("harvester", variant, seed)
    paint = _paint_of(rng, paint)
    rim = _rim_of(paint)
    m = _model(f"harvester_{variant}_{seed}", "vehicle", vehicle="harvester", variant=variant, paint=paint)
    b = Mesh()
    if variant in ("combine", "maize_combine"):
        zf, zr, rf, rr = 1.55, -1.95, 0.95, 0.62
        prof = [(-3.0, 1.2), (1.0, 1.1), (1.5, 1.6), (1.5, 2.55), (-2.3, 2.75), (-3.15, 2.1)]
        b.merge(extrude(prof, 1.9, paint))
        for s in (1, -1):  # side panels: a rounded belly and louvres
            b.merge(extrude([(-2.5, 1.25), (0.9, 1.2), (1.2, 1.7), (0.95, 2.45), (-2.2, 2.55), (-2.7, 2.0)], 0.12,
                            paint,
                            x_center=s * 1.02))
            b.merge(_pane([(s * 1.08, 1.75, -1.9), (s * 1.08, 1.75, -0.7), (s * 1.08, 2.3, -0.7),
                           (s * 1.08, 2.3, -1.9)], "grate",
                          (s, 0.0, 0.0), 0.004))
            b.merge(box(0.16, 0.3, 0.05, "tail_lamp", center=(s * 0.8, 1.75, -3.08)))
            for k in range(5):
                b.merge(box(0.3, 0.04, 0.3, "tread_plate", center=(1.12, 0.55 + k * 0.3,
                                                                   0.55 + (k - 4) * 0.04)) if s > 0 else Mesh())
        b.merge(_path([(1.28, 0.6, 0.62), (1.28, 2.6, 0.5)], 0.02, "farm_yellow"))
        b.merge(extrude([(-1.9, 2.7), (0.35, 2.6), (0.55, 3.15), (-2.1, 3.2)], 2.1,
                        {"default": paint, "top": "grain_heap"}))  # the tank
        b.merge(box(1.9, 0.5, 0.5, "farm_grey", center=(0.0, 1.05, -2.95)))  # the straw chopper
        for k in range(8):
            b.merge(box(0.04, 0.3, 0.3, "tine_steel", center=((k - 3.5) * 0.22, 0.85, -3.2)))
        b.merge(cylinder(0.12, 0.12, 2.0, "gunmetal", 10, "x", (0.0, rf, zf)))
        b.merge(cylinder(0.09, 0.09, 1.7, "gunmetal", 10, "x", (0.0, rr, zr)))
        b.merge(_bar((0.0, rr, zr), (0.0, 1.3, zr), 0.16, "gunmetal", 8))
        b.merge(extrude([(1.1, 1.2), (2.75, 0.45), (2.75, 1.0), (1.45, 1.75)], 1.0, "farm_grey"))  # the feeder house
        _cab(b, 0.55, 2.05, 1.75, 3.3, 1.7, paint, rake=-0.12)
        _with(m, b)
        _hitch(m, -3.3)
        w = 5.4 if variant == "combine" else 4.5
        _header(m, w, 2.8, "reel" if variant == "combine" else "snouts", paint)
        _joint(m, "header", "x", -0.22, 0.0)
        tube = Mesh()  # the unloading auger: swings out from the tank
        tube.merge(cylinder(0.2, 0.2, 3.4, paint, 12, "z", (0.0, 0.0, -1.7)))
        tube.merge(_path([(0.0, 0.0, -3.4), (0.0, -0.06, -3.62), (0.0, -0.36, -3.74)], 0.19, "paint_black", 12))
        b.merge(cylinder(0.24, 0.24, 0.9, paint, 12, "y", (1.18, 2.85, 0.15)))
        m.add("unloader", tube, (1.18, 3.4, 0.15), parent="body")
        _joint(m, "unloader", "y", -1.6, 0.0, role="work")
        m.meta["work_clip"] = "unload"
        _wheels(m, 1.32, zf, rf, 0.6, rim, "front")
        _wheels(m, 1.05, zr, rr, 0.4, rim, "rear", steer=True)
        return _done(m, (0.0, 2.15, 0.97), 9.0, rf)
    if variant == "forage":
        zf, zr, rf, rr = 1.2, -1.6, 0.92, 0.6
        b.merge(extrude([(-2.7, 1.15), (0.6, 1.05), (1.2, 1.5), (1.0, 1.75), (-0.3, 2.35), (-2.6, 2.25),
                         (-2.85, 1.7)], 1.8, paint))
        for s in (1, -1):
            b.merge(_pane([(s * 0.9, 1.4, -2.4), (s * 0.9, 1.4, -1.0), (s * 0.9, 2.1, -1.0), (s * 0.9, 2.1, -2.4)],
                          "grate",
                          (s, 0.0, 0.0), 0.004))
            b.merge(box(0.16, 0.24, 0.05, "tail_lamp", center=(s * 0.75, 1.5, -2.82)))
        b.merge(cylinder(0.12, 0.12, 1.9, "gunmetal", 10, "x", (0.0, rf, zf)))
        b.merge(cylinder(0.09, 0.09, 1.6, "gunmetal", 10, "x", (0.0, rr, zr)))
        b.merge(_bar((0.0, rr, zr), (0.0, 1.25, zr), 0.16, "gunmetal", 8))
        b.merge(extrude([(0.9, 1.0), (2.2, 0.4), (2.2, 0.95), (1.15, 1.6)], 0.9, "farm_grey"))
        _cab(b, 0.05, 1.5, 1.8, 3.25, 1.6, paint, rake=-0.12)
        _with(m, b)
        _header(m, 4.5, 2.2, "snouts", paint)
        _joint(m, "header", "x", -0.22, 0.0)
        sp = Mesh()  # the spout, arching out over a trailer alongside
        sp.merge(_path([(0.0, 0.0, 0.0), (0.0, 1.1, -0.1), (0.0, 1.75, -0.9), (0.0, 1.95, -2.0), (0.0, 1.75, -2.9)],
                       0.16, paint, 8))
        sp.merge(box(0.34, 0.06, 0.6, "paint_black", center=(0.0, 1.68, -3.1)))
        b.merge(cylinder(0.26, 0.26, 0.3, "gunmetal", 12, "y", (0.0, 2.38, -0.75)))
        m.add("spout", sp, (0.0, 2.4, -0.75), parent="body")
        _joint(m, "spout", "y", -1.57, 0.0, role="work")
        m.meta["work_clip"] = "unload"
        _hitch(m, -3.1)
        b.merge(box(0.14, 0.08, 0.5, "gunmetal", center=(0.0, HITCH_Y, -2.85)))
        b.merge(_bar((0.0, HITCH_Y, -2.65), (0.0, 1.3, -2.4), 0.06, "gunmetal"))
        _wheels(m, 1.25, zf, rf, 0.6, rim, "front")
        _wheels(m, 1.0, zr, rr, 0.4, rim, "rear", steer=True)
        return _done(m, (0.0, 2.2, 0.47), 11.0, rf)
    if variant == "beet":
        L = 8.6
        b.merge(box(1.4, 0.35, L - 1.0, "gunmetal", center=(0.0, 1.25, -0.4)))
        b.merge(extrude([(-4.0, 1.6), (0.6, 1.6), (0.9, 3.1), (-4.0, 3.3)], 2.5,
                        {"default": paint, "top": "root_heap"}))  # the bunker
        for s in (1, -1):
            for k in range(4):
                b.merge(box(0.08, 1.45, 0.1, "farm_grey", center=(s * 1.28, 2.35, -3.6 + k * 1.2)))
            b.merge(box(0.16, 0.24, 0.05, "tail_lamp", center=(s * 1.0, 1.9, -4.03)))
        _cab(b, 1.3, 2.9, 1.7, 3.3, 1.9, paint, rake=-0.12)
        for k in range(6):  # the lifters: shares, and a cleaning web behind
            x = (k - 2.5) * 0.5
            b.merge(_bar((x, 1.0, 3.2), (x, 0.12, 3.55), 0.04, paint, 4))
            b.merge(extrude([(3.4, 0.02), (3.85, 0.05), (3.5, 0.24)], 0.07, "share_steel", x_center=x))
        b.merge(box(3.1, 0.24, 0.3, paint, center=(0.0, 1.05, 3.2)))
        b.merge(box(3.1, 0.7, 0.5, paint, center=(0.0, 0.95, 4.05)))
        b.merge(box(1.4, 0.1, 2.4, "sieve_plate", center=(0.0, 0.8, 1.9)))
        for z in (2.2, -1.2, -2.9):
            b.merge(cylinder(0.1, 0.1, 2.0, "gunmetal", 10, "x", (0.0, 0.85, z)))
        _with(m, b)
        el = Mesh()
        el.merge(box(0.7, 0.24, 2.6, "farm_grey", center=(0.0, 0.0, -1.3)))
        el.merge(box(0.6, 0.02, 2.6, "track_belt", center=(0.0, 0.135, -1.3)))
        m.add("elevator", el, (1.2, 3.0, 0.7), (-0.25, 0.0, 0.0), parent="body")
        _joint(m, "elevator", "y", -1.57, 0.0, role="work")
        m.meta["work_clip"] = "unload"
        for k, z in enumerate((2.2, -1.2, -2.9)):
            _wheels(m, 1.12, z, 0.85, 0.6, rim, f"axle{k}", steer=k != 1)
        _hitch(m, -4.4)
        b.merge(box(0.14, 0.08, 0.6, "gunmetal", center=(0.0, HITCH_Y, -4.1)))
        b.merge(_bar((0.0, HITCH_Y, -3.9), (0.0, 1.2, -3.6), 0.06, "gunmetal"))
        return _done(m, (0.0, 2.1, 1.72), 8.0, 0.85)
    if variant == "grape":  # a portal over one row
        for s in (1, -1):
            b.merge(box(0.5, 1.7, 3.0, paint, center=(s * 0.95, 1.75, 0.0)))
            b.merge(_pane([(s * 1.2, 1.3, -1.2), (s * 1.2, 1.3, 0.2), (s * 1.2, 2.3, 0.2), (s * 1.2, 2.3, -1.2)],
                          "grate",
                          (s, 0.0, 0.0), 0.004))
            b.merge(box(0.12, 0.22, 0.05, "tail_lamp", center=(s * 0.95, 2.2, -1.52)))
            for z in (1.35, -1.35):
                b.merge(box(0.3, 0.6, 0.3, "gunmetal", center=(s * 0.95, 0.85, z)))
            for k in range(7):  # the shaking rods inside the arch
                y = 0.8 + k * 0.22
                b.merge(_path([(s * 0.68, y, 0.9), (s * 0.3, y, 0.2), (s * 0.68, y, -0.6)], 0.018, "farm_cream"))
            b.merge(extrude([(-1.2, 2.6), (0.4, 2.6), (0.6, 3.2), (-1.4, 3.2)], 0.7, {"default": "farm_grey",
                                                                                      "top": "vine_leaf"},
                            x_center=s * 0.95))
        b.merge(box(2.4, 0.3, 3.0, paint, center=(0.0, 2.72, 0.0)))
        _cab(b, 0.35, 1.6, 2.9, 4.15, 1.25, paint)
        _with(m, b)
        _wheels(m, 0.95, 1.35, 0.55, 0.34, rim, "front", steer=True)
        _wheels(m, 0.95, -1.35, 0.55, 0.34, rim, "rear")
        return _done(m, (0.0, 3.3, 0.77), 7.0, 0.55)
    raise ValueError(variant)


def _with(m, body):
    """The model, once its body is in (everything else hangs from it)."""
    if "body" not in m.parts:
        m.add("body", body)
    return m


HARVESTERS = ["combine", "maize_combine", "forage", "beet", "grape"]


# --------------------------------------------------------------------------- handlers

HANDLERS = ["telehandler", "skid_steer", "quad", "side_by_side", "high_sprayer"]


def _boom(span):
    """One wing of a sprayer's boom along +x from 0: a braced rail with nozzles."""
    m = Mesh()
    m.merge(box(span, 0.06, 0.06, "farm_grey", center=(span / 2, 0.0, 0.0)))
    m.merge(_bar((0.0, 0.4, 0.0), (span * 0.9, 0.04, 0.0), 0.022, "farm_grey", 4))
    n = max(2, int(span / 0.8))
    for k in range(n):
        x = (k + 0.5) * span / n
        m.merge(_bar((x, 0.0, 0.0), (x, 0.4 - 0.36 * x / (span * 0.9), 0.0), 0.014, "farm_grey", 4))
    for k in range(int(span / 0.5)):
        x = 0.25 + k * 0.5
        m.merge(box(0.03, 0.1, 0.03, "brass", center=(x, -0.08, 0.0)))
    return m


def handler(variant="telehandler", seed=0, paint="any"):
    rng = _rng("handler", variant, seed)
    paint = _paint_of(rng, paint)
    rim = _rim_of(paint)
    m = _model(f"handler_{variant}_{seed}", "vehicle", vehicle="handler", variant=variant, paint=paint)
    b = Mesh()
    if variant == "telehandler":
        zf, zr, r = 1.45, -1.45, 0.6
        b.merge(S.bevel_box(1.0, 0.5, 4.3, 0.06, "gunmetal", (0.0, 0.8, 0.0)))
        b.merge(S.bevel_box(0.62, 0.8, 2.1, 0.08, paint, (-0.72, 1.25, -0.35)))
        b.merge(_pane([(-1.03, 1.05, -1.2), (-1.03, 1.05, 0.5), (-1.03, 1.45, 0.5), (-1.03, 1.45, -1.2)], "grate",
                      (-1.0, 0.0, 0.0), 0.004))
        b.merge(S.bevel_box(1.5, 0.9, 0.5, 0.06, paint, (0.0, 1.25, -2.0)))
        cab = Mesh()
        _cab(cab, -0.75, 0.65, 0.95, 2.35, 0.8, paint)
        b.merge(cab.transformed(translate(0.68, 0.0, 0.0)))
        for s in (1, -1):
            _fender(b, s * 0.95, r, zf, 0.45, paint, -0.8, 0.8, 0.09)
            _fender(b, s * 0.95, r, zr, 0.45, paint, -0.8, 0.8, 0.09)
            b.merge(box(0.14, 0.1, 0.05, "headlamp", center=(s * 0.4, 1.0, 2.17)))
            b.merge(box(0.14, 0.1, 0.05, "tail_lamp", center=(s * 0.6, 1.4, -2.27)))
            for z in (zf, zr):
                b.merge(cylinder(0.09, 0.09, 1.4, "gunmetal", 10, "x", (0.0, r, z)) if s > 0 else Mesh())
        m.add("body", b)
        arm = Mesh()
        arm.merge(box(0.3, 0.34, 3.6, paint, center=(0.0, 0.0, 1.8)))
        arm.merge(box(0.22, 0.26, 1.0, "farm_grey", center=(0.0, 0.0, 4.0)))
        arm.merge(_bar((0.0, 0.0, 4.4), (0.0, -0.75, 4.75), 0.09, "farm_grey", 4))
        arm.merge(box(1.1, 0.6, 0.08, "paint_black", center=(0.0, -0.95, 4.8)))
        for s in (1, -1):
            arm.merge(box(0.12, 0.05, 1.1, "gunmetal", center=(s * 0.32, -1.22, 5.35)))
        m.add("arm", arm, (-0.12, 1.72, -1.9), (0.0, 0.0, 0.0), parent="body")
        _joint(m, "arm", "x", -0.85, 0.0, role="work")
        m.meta["work_clip"] = "lift"
        asm.add_socket(m, "forks", (0.0, -1.19, 5.3), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="arm", size=1.0,
                       kind="cargo")
        _wheels(m, 0.95, zf, r, 0.38, rim, "front", steer=True)
        _wheels(m, 0.95, zr, r, 0.38, rim, "rear")
        _hitch(m, -2.55)
        b.merge(box(0.14, 0.08, 0.5, "gunmetal", center=(0.0, HITCH_Y, -2.3)))
        return _done(m, (0.68, 1.33, -0.33), 11.0, r)
    if variant == "skid_steer":
        r = 0.4
        b.merge(S.bevel_box(1.0, 0.55, 2.2, 0.06, "gunmetal", (0.0, 0.55, -0.1)))
        b.merge(S.bevel_box(1.15, 0.75, 0.9, 0.08, paint, (0.0, 1.15, -0.85)))
        b.merge(V._front_pane(-1.3, -0.45, 0.45, 0.9, 1.4, "grille", 0.004, -1))
        cage = Mesh()
        _cab(cage, -0.42, 0.72, 0.85, 2.0, 0.95, paint, roof=paint, rake=0.0)
        b.merge(cage)
        for s in (1, -1):
            b.merge(box(0.14, 1.0, 0.3, paint, center=(s * 0.66, 1.2, -1.05)))
        m.add("body", b)
        arms = Mesh()
        for s in (1, -1):
            arms.merge(_path([(s * 0.66, 0.0, 0.0), (s * 0.66, -0.05, 1.5), (s * 0.66, -1.2, 2.05)], 0.07, paint, 4))
            arms.merge(_bar((s * 0.66, -0.55, 0.15), (s * 0.66, -0.08, 0.9), 0.03, "hydraulic"))
        arms.merge(_bucket(1.7, "farm_grey").transformed(translate(0.0, -1.62, 2.1)))
        m.add("arms", arms, (0.0, 1.65, -1.05), parent="body")
        _joint(m, "arms", "x", -0.8, 0.0, role="work")
        m.meta["work_clip"] = "lift"
        _wheels(m, 0.66, 0.5, r, 0.28, rim, "front")
        _wheels(m, 0.66, -0.55, r, 0.28, rim, "rear")
        return _done(m, (0.0, 1.23, 0.0), 5.0, r)
    if variant in ("quad", "side_by_side"):
        two = variant == "side_by_side"
        r, wb, tx = (0.3, 1.25, 0.42) if not two else (0.34, 2.0, 0.62)
        zf, zr = wb / 2, -wb / 2
        b.merge(box(0.34 if not two else 0.9, 0.16, wb + 0.3, "gunmetal", center=(0.0, r + 0.08, 0.0)))
        for z in (zf, zr):
            b.merge(cylinder(0.04, 0.04, tx * 2 - 0.2, "gunmetal", 8, "x", (0.0, r, z)))
            for s in (1, -1):
                b.merge(_bar((s * 0.16, r + 0.32, z), (s * (tx - 0.12), r + 0.02, z), 0.022, "hydraulic"))
                _fender(b, s * tx, r, z, 0.28, paint, -0.95, 0.95, 0.1)
        if not two:
            b.merge(S.bevel_box(0.36, 0.3, 1.15, 0.08, paint, (0.0, r + 0.3, 0.05)))
            b.merge(S.bevel_box(0.32, 0.12, 0.66, 0.05, "seat_vinyl", (0.0, r + 0.5, -0.2)))
            b.merge(box(0.4, 0.24, 0.3, paint, center=(0.0, r + 0.42, zf + 0.05), top=(0.7, 0.6)))
            for z in (zf + 0.02, zr - 0.05):  # racks
                for k in range(5):
                    b.merge(_bar((-0.34 + k * 0.17, r + 0.62, z - 0.24), (-0.34 + k * 0.17, r + 0.62, z + 0.24),
                                 0.011, "paint_black", 5))
                for dz in (-0.24, 0.24):
                    b.merge(_bar((-0.36, r + 0.62, z + dz), (0.36, r + 0.62, z + dz), 0.014, "paint_black", 5))
            for s in (1, -1):
                b.merge(box(0.1, 0.08, 0.05, "headlamp", center=(s * 0.14, r + 0.42, zf + 0.21)))
            m.add("body", b)
            bars = Mesh()
            bars.merge(_bar((0.0, -0.3, 0.06), (0.0, 0.0, 0.0), 0.022, "paint_black"))
            for s in (1, -1):
                bars.merge(_path([(0.0, 0.0, 0.0), (s * 0.18, 0.05, 0.0), (s * 0.36, 0.03, -0.1)], 0.015, "steel"))
                bars.merge(_bar((s * 0.28, 0.035, -0.055), (s * 0.4, 0.025, -0.12), 0.022, "grip_rubber"))
                asm.add_socket(m, "grip_l" if s > 0 else "grip_r", (s * 0.34, r + 0.92, zf - 0.38), (0.0, 1.0, 0.0),
                               (0.0, 0.0, 1.0), part="body", size=0.05, kind="grip")
            m.add("handlebar", bars, (0.0, r + 0.88, zf - 0.28), parent="body")
            _joint(m, "handlebar", "y", -0.5, 0.5, role="steer")
            seat = (0.0, r + 0.56, -0.25)
        else:
            b.merge(extrude([(0.35, r + 0.16), (1.35, r + 0.16), (1.3, r + 0.55), (0.45, r + 0.72), (0.35, r + 0.72)],
                            1.1, paint))
            for s in (1, -1):
                b.merge(V._front_pane(1.32, s * 0.4 - 0.08, s * 0.4 + 0.08, r + 0.3, r + 0.44, "headlamp", 0.02))
                b.merge(_path([(s * 0.56, r + 0.5, 0.42), (s * 0.52, r + 1.5, 0.05), (s * 0.52, r + 1.5, -0.6),
                               (s * 0.56, r + 0.3, -0.7)],
                              0.028, "paint_black"))
                b.merge(S.bevel_box(0.44, 0.12, 0.44, 0.04, "seat_vinyl", (s * 0.27, r + 0.42, -0.28)))
                b.merge(S.bevel_box(0.44, 0.5, 0.1, 0.04, "seat_vinyl", (s * 0.27, r + 0.7, -0.5)))
            b.merge(box(1.12, 0.04, 0.72, "paint_black", center=(0.0, r + 1.52, -0.28)))
            b.merge(box(1.1, 0.05, 1.0, "tread_plate", center=(0.0, r + 0.17, -0.1)))
            b.merge(hoop(0.15, 0.014, "grip_rubber", 0.0, 12,
                         "y").transformed(compose(translate(0.27, r + 0.82, 0.14), rot_x(0.6))))
            b.merge(_bar((0.27, r + 0.8, 0.15), (0.27, r + 0.5, 0.4), 0.02, "paint_black"))
            m.add("body", b)
            bed = Mesh()
            bed.merge(box(1.15, 0.05, 0.95, "tread_plate", center=(0.0, 0.02, 0.48)))
            for s in (1, -1):
                bed.merge(box(0.05, 0.3, 0.95, paint, center=(s * 0.57, 0.17, 0.48)))
            for z in (0.02, 0.94):
                bed.merge(box(1.1, 0.3, 0.05, paint, center=(0.0, 0.17, z)))
            m.add("bed", bed, (0.0, r + 0.3, -1.42), parent="body")
            _joint(m, "bed", "x", -0.8, 0.0, role="work")
            m.meta["work_clip"] = "tip"
            asm.add_socket(m, "cargo_deck", (0.0, 0.05, 0.48), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="bed", size=0.8,
                           kind="cargo")
            asm.add_socket(m, "passenger", (-0.27, r + 0.48, -0.28), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body",
                           size=0.4, kind="seat")
            seat = (0.27, r + 0.48, -0.28)
        _hitch(m, zr - r - 0.2)
        m.parts["body"].mesh.merge(box(0.08, 0.06, r + 0.2, "gunmetal",
                                       center=(0.0, HITCH_Y - 0.03, zr - (r + 0.2) / 2)))
        _wheels(m, tx, zf, r, 0.22, "paint_black", "front", steer=True)
        _wheels(m, tx, zr, r, 0.24, "paint_black", "rear")
        return _done(m, seat, 18.0, r)
    # a self-propelled sprayer on stilts
    r, zf, zr = 0.9, 1.7, -1.7
    b.merge(S.bevel_box(1.1, 0.3, 5.2, 0.05, "gunmetal", (0.0, 1.65, 0.0)))
    for z in (zf, zr):
        for s in (1, -1):
            b.merge(_bar((s * 0.5, 1.65, z), (s * 0.98, 1.6, z), 0.09, "gunmetal", 6))
            b.merge(_bar((s * 0.98, 1.65, z), (s * 0.98, r, z), 0.08, "gunmetal", 6))
    b.merge(S.bevel_box(1.7, 1.1, 2.3, 0.3, "farm_cream", (0.0, 2.35, -0.6)))  # the tank
    for z in (-1.3, 0.1):
        b.merge(box(1.74, 1.14, 0.07, "farm_grey", center=(0.0, 2.35, z)))
    b.merge(S.bevel_box(1.2, 0.8, 0.8, 0.08, paint, (0.0, 2.15, -2.2)))
    b.merge(V._front_pane(-2.6, -0.45, 0.45, 1.85, 2.45, "grille", 0.004, -1))
    _cab(b, 0.95, 2.45, 1.85, 3.35, 1.5, paint)
    for k in range(5):
        b.merge(box(0.34, 0.03, 0.05, "farm_yellow", center=(0.98, 0.45 + 0.3 * k, 0.9)))
    for x in (0.8, 1.16):
        b.merge(_bar((x, 0.4, 0.9), (x, 1.9, 0.9), 0.018, "farm_yellow", 5))
    b.merge(box(2.0, 0.9, 0.14, paint, center=(0.0, 1.25, -2.75)))
    m.add("body", b)
    for s, side in ((1, "l"), (-1, "r")):
        wing = _boom(6.5)
        if s < 0:
            wing = wing.transformed(rot_y(math.pi))
        m.add(f"boom_{side}", wing, (s * 0.95, 1.0, -2.85), parent="body")
        _joint(m, f"boom_{side}", "y", *((-1.45, 0.0) if s < 0 else (0.0, 1.45)), role="work")
    m.meta["work_clip"] = "fold"
    _wheels(m, 0.98, zf, r, 0.3, rim, "front", steer=True)
    _wheels(m, 0.98, zr, r, 0.3, rim, "rear")
    return _done(m, (0.0, 2.25, 1.37), 13.0, r)


# --------------------------------------------------------------------------- implements

IMPLEMENTS = ["plough", "disc_harrow", "tine_harrow", "cultivator", "roller", "seed_drill", "planter", "fertiliser",
              "sprayer",
              "mower", "tedder", "rake", "round_baler", "square_baler", "bale_wrapper", "bale_spike"]


def _disc(r):
    """A dished harrow disc about x."""
    m = Mesh()
    for s in (1, -1):
        ring_ = [(s * 0.035, r * math.cos(TAU * k / 14), r * math.sin(TAU * k / 14)) for k in range(14)]
        m.poly(ring_, "disc_steel", outward=(-s, 0.0, 0.0))
    m.merge(S.lathe([(r, -0.035), (r, 0.035)], 14, "steel", caps=False).transformed(rot_z(-math.pi / 2)))
    return m


def _tine(x, y, z, h, mat="tine_steel", tip="share_steel"):
    """A C-shaped spring tine from a beam at (x, y, z) down to a point on the soil."""
    m = beast.tube([(x, y, z), (x, y - h * 0.15, z - h * 0.32), (x, y - h * 0.6, z - h * 0.36), (x, y - h, z + 0.02)],
                   [0.022] * 4, mat, 5)
    m.merge(extrude([(z - 0.06, y - h + 0.1), (z + 0.1, y - h), (z - 0.02, y - h + 0.01)], 0.09, tip, x_center=x))
    return m


def implement(variant="plough", seed=0, paint="any"):
    rng = _rng("implement", variant, seed)
    paint = _paint_of(rng, paint)
    m = _model(f"implement_{variant}_{seed}", "implement", variant=variant, paint=paint)
    b = Mesh()
    z = 0.0  # the pins' z; the tool lies behind (-z)
    rim = _rim_of(paint)
    lift = ("frame", "x", -0.25, 0.0, "lift")
    if variant == "plough":
        _headstock(b, z, paint)
        n = 5
        a0, a1 = (0.55, 0.85, -0.35), (-0.95, 0.85, -0.55 - n * 0.75)
        b.merge(_bar(a0, a1, 0.09, paint, 4))
        b.merge(_bar((0.0, HITCH_Y + 0.05, z - 0.1), (0.3, 0.85, -0.55), 0.08, paint, 4))
        b.merge(_bar((0.0, HITCH_Y + 0.5, z - 0.1), (-0.1, 0.86, -1.6), 0.04, paint, 4))
        for k in range(n):
            t = (k + 0.35) / n
            x, zz = a0[0] + (a1[0] - a0[0]) * t, a0[2] + (a1[2] - a0[2]) * t
            b.merge(_bar((x, 0.85, zz), (x + 0.05, 0.3, zz + 0.12), 0.05, paint, 4))
            curve = []  # the mouldboard: a twisting sheet, share to wing
            for i in range(6):
                u = i / 5
                curve.append(((x + 0.16 - 0.42 * u, 0.02 + 0.03 * u, zz + 0.42 - 0.72 * u),
                              (x + 0.14 - 0.42 * u - 0.12 * u * u, 0.42 + 0.06 * u, zz + 0.2 - 0.6 * u)))
            for (p0, q0), (p1, q1) in zip(curve, curve[1:]):
                b.poly([p0, p1, q1, q0], "share_steel")
                b.poly([q0, q1, p1, p0], "tine_steel")
            b.merge(cylinder(0.2, 0.2, 0.02, "disc_steel", 14, "x", (x + 0.2, 0.22, zz + 0.62),
                             cap_mats=("disc_steel",) * 2))
            b.merge(_bar((x + 0.18, 0.85, zz + 0.4), (x + 0.21, 0.22, zz + 0.62), 0.025, paint, 5))
        b.merge(_bar((-0.85, 0.85, a1[2] + 0.6), (-1.1, 0.35, a1[2] + 0.45), 0.04, paint, 4))
        V._wheel_part(_with(m, b), "land_wheel", wheel(0.32, 0.18, rim, False), (-1.18, 0.32, a1[2] + 0.45), "body")
        lift = None
    elif variant in ("disc_harrow", "tine_harrow", "cultivator"):
        w = {"disc_harrow": 3.4, "tine_harrow": 5.0, "cultivator": 3.2}[variant]
        _headstock(b, z, paint)
        rows = {"disc_harrow": (-0.75, -1.75), "tine_harrow": (-0.6, -1.0, -1.4, -1.8),
                "cultivator": (-0.6, -1.15, -1.7)}[variant]
        y = 0.62 if variant != "tine_harrow" else 0.5
        for s in (1, -1):
            b.merge(box(0.1, 0.1, abs(rows[-1]) + 0.05, paint, center=(s * 0.55, y, rows[-1] / 2 - 0.08)))
        for zz in rows:
            b.merge(box(w, 0.1, 0.1, paint, center=(0.0, y, zz)))
        for i, zz in enumerate(rows):
            if variant == "disc_harrow":
                n = 14
                for k in range(n):
                    x = (k - (n - 1) / 2) * w / n
                    d = _disc(0.28).transformed(compose(translate(x, 0.27, zz - 0.2), rot_y(0.32 * (-1) ** i)))
                    b.merge(d)
                    b.merge(_bar((x, y, zz), (x + 0.05, 0.3, zz - 0.2), 0.025, "farm_grey", 5))
            else:
                n = 9 if variant == "cultivator" else 18
                for k in range(n):
                    x = (k - (n - 1) / 2 + (i % 3 - 1) / 3) * w / (n + 0.7)
                    if variant == "cultivator":
                        b.merge(_tine(x, y, zz, y - 0.01))
                    else:
                        b.merge(_path([(x, y, zz), (x, 0.24, zz - 0.02), (x, 0.01, zz + 0.1)], 0.011, "tine_steel", 4))
        if variant != "tine_harrow":  # a cage roller behind
            zr = rows[-1] - 0.75
            cage = Mesh()
            for k in range(10):
                a = TAU * k / 10
                cage.merge(box(w, 0.03, 0.03, "tine_steel", center=(0.0, 0.2 * math.sin(a), 0.2 * math.cos(a))))
            for k in range(5):
                cage.merge(cylinder(0.19, 0.19, 0.02, "tine_steel", 10, "x", (-w / 2 + 0.05 + k * (w - 0.1) / 4, 0.0,
                                                                              0.0)))
            for s in (1, -1):
                b.merge(_bar((s * w * 0.42, y, rows[-1]), (s * w * 0.42, 0.22, zr), 0.03, paint, 4))
            m = _with(m, b)
            m.add("cage", cage, (0.0, 0.22, zr), parent="body")
            _joint(m, "cage", "x", spin=TAU / 10)
    elif variant == "roller":
        _drawbar(b, z, -1.5, paint, 1.2)
        b.merge(box(3.0, 0.12, 0.12, paint, center=(0.0, HITCH_Y, -1.5)))
        for s in (1, -1):
            b.merge(_bar((s * 1.45, HITCH_Y, -1.5), (s * 1.45, 0.32, -1.95), 0.05, paint, 4))
        roll = cylinder(0.05, 0.05, 2.95, "steel", 8, "x")
        for k in range(28):
            roll.merge(S.lathe([(0.05, -0.05), (0.27, -0.045), (0.31, 0.0), (0.27, 0.045), (0.05, 0.05)], 20, "iron",
                               caps=False).transformed(compose(translate((k - 13.5) * 0.103, 0.0, 0.0),
                                                               rot_z(-math.pi / 2))))
        _with(m, b)
        m.add("roll", roll, (0.0, 0.31, -1.95), parent="body")
        _joint(m, "roll", "x", spin=TAU / 10)
        lift = None
    elif variant in ("seed_drill", "planter"):
        w = 3.0 if variant == "seed_drill" else 4.5
        _drawbar(b, z, -1.4, paint, 1.4)
        b.merge(box(w, 0.12, 0.12, paint, center=(0.0, HITCH_Y, -1.4)))
        if variant == "seed_drill":
            b.merge(extrude([(-2.35, 0.95), (-1.75, 0.95), (-1.45, 1.6), (-2.65, 1.6)], w - 0.2, paint))
            b.merge(box(w - 0.15, 0.05, 1.25, "farm_cream", center=(0.0, 1.62, -2.05)))
            n = 20
            for k in range(n):
                x = (k - (n - 1) / 2) * (w - 0.3) / n
                b.merge(_path([(x, 0.95, -2.05), (x, 0.55, -2.2), (x, 0.1, -2.25)], 0.018, "plastic_black", 5))
                b.merge(cylinder(0.14, 0.14, 0.012, "steel", 12, "x", (x + 0.02, 0.14, -2.25),
                                 cap_mats=("disc_steel",) * 2))
            b.merge(box(w, 0.08, 0.08, paint, center=(0.0, 0.5, -2.2)))
            b.merge(box(w - 0.3, 0.04, 0.3, "tread_plate", center=(0.0, 0.62, -2.85)))
            for s in (1, -1):
                b.merge(_bar((s * (w / 2 - 0.1), HITCH_Y, -1.4), (s * (w / 2 - 0.1), 0.95, -2.0), 0.05, paint, 4))
                b.merge(_bar((s * 0.9, 0.95, -2.3), (s * 0.9, 0.62, -2.85), 0.03, paint, 4))
            _with(m, b)
            _wheels(m, w / 2 + 0.12, -2.0, 0.5, 0.2, rim, "wheel", lugs=False)
        else:
            n = 6
            for k in range(n):
                x = (k - (n - 1) / 2) * w / n
                b.merge(_bar((x, HITCH_Y, -1.4), (x, 0.42, -1.9), 0.05, paint, 4))
                b.merge(S.lathe([(0.12, 0.0), (0.24, 0.18), (0.25, 0.5), (0.2, 0.55)], 12, "farm_yellow",
                                center=(x, 0.5, -1.9)))
                b.merge(cylinder(0.18, 0.18, 0.05, "steel", 14, "x", (x, 0.18, -1.8), cap_mats=("disc_steel",) * 2))
                b.merge(cylinder(0.13, 0.13, 0.08, "rubber", 12, "x", (x, 0.13, -2.35)))
                b.merge(_bar((x, 0.4, -1.95), (x, 0.13, -2.35), 0.025, paint, 4))
            for s in (1, -1):
                b.merge(_bar((s * 1.5, HITCH_Y, -1.4), (s * 1.5, 0.45, -0.95), 0.05, paint, 4))
            _with(m, b)
            _wheels(m, 1.5, -0.95, 0.34, 0.2, rim, "wheel", lugs=False)
        lift = None
    elif variant in ("fertiliser", "sprayer"):
        _headstock(b, z, paint)
        b.merge(box(0.9, 0.1, 0.8, "gunmetal", center=(0.0, 0.42, -0.6)))
        if variant == "fertiliser":
            for s in (1, -1):
                b.merge(_hopper(0.95, 1.2, 1.55, 0.62, paint, "farm_cream").transformed(translate(s * 0.5, 0.0, -0.7)))
            _with(m, b)
            for s, side in ((1, "l"), (-1, "r")):
                d = cylinder(0.3, 0.3, 0.03, "steel", 14, "y")
                for k in range(4):
                    a = TAU * k / 4
                    d.merge(box(0.24, 0.07, 0.02, "steel", center=(0.16, 0.05, 0.0)).transformed(rot_y(a)))
                m.add(f"spinner_{side}", d, (s * 0.45, 0.42 + 0.1, -1.15), parent="body")
                _joint(m, f"spinner_{side}", "y", spin=TAU / 4)
            b.merge(box(1.9, 0.5, 0.05, "hazard", center=(0.0, 0.35, -1.55)))
        else:
            b.merge(S.bevel_box(1.5, 1.0, 0.85, 0.25, "farm_cream", (0.0, 1.05, -0.65)))
            b.merge(cylinder(0.2, 0.2, 0.08, "paint_black", 14, "y", (0.3, 1.58, -0.65)))
            b.merge(box(1.54, 0.08, 0.89, "gunmetal", center=(0.0, 0.75, -0.65)))
            for s in (1, -1):
                b.merge(box(0.08, 1.4, 0.08, paint, center=(s * 0.5, 1.0, -1.18)))
            _with(m, b)
            for s, side in ((1, "l"), (-1, "r")):
                wing = _boom(5.0)
                m.add(f"boom_{side}", wing if s > 0 else wing.transformed(rot_y(math.pi)), (s * 0.5, 0.75, -1.3),
                      parent="body")
                _joint(m, f"boom_{side}", "y", *((-1.45, 0.0) if s < 0 else (0.0, 1.45)), role="work")
            m.meta["work_clip"] = "fold"
            lift = None
    elif variant == "mower":  # discs under a skirt, out to one side
        _headstock(b, z, paint)
        b.merge(_bar((0.0, HITCH_Y, -0.1), (-0.9, 0.62, -0.55), 0.09, paint, 4))
        arm = Mesh()
        arm.merge(box(2.6, 0.08, 0.6, "gunmetal", center=(-1.3, -0.45, 0.0)))
        arm.merge(extrude([(-0.5, -0.4), (0.5, -0.4), (0.4, -0.12), (-0.4, -0.12)], 2.7, paint, x_center=-1.35))
        arm.merge(box(2.7, 0.26, 0.02, "canvas", center=(-1.35, -0.44, 0.52)))
        arm.merge(box(2.7, 0.26, 0.02, "canvas", center=(-1.35, -0.44, -0.52)))
        _with(m, b)
        m.add("bar", arm, (-0.9, 0.62, -0.75), parent="body")
        for k in range(5):
            d = cylinder(0.24, 0.24, 0.04, "farm_grey", 12, "y")
            d.merge(box(0.6, 0.015, 0.05, "share_steel", center=(0.0, -0.01, 0.0)))
            m.add(f"rotor_{k}", d, (-0.3 - k * 0.52, -0.52, 0.0), parent="bar")
            _joint(m, f"rotor_{k}", "y", spin=TAU / 2)
        _joint(m, "bar", "z", -1.45, 0.0, role="work")
        m.meta["work_clip"] = "fold"
        lift = None
    elif variant in ("tedder", "rake"):
        n, r = (4, 0.68) if variant == "tedder" else (2, 1.35)
        _headstock(b, z, paint)
        span = n * r * 1.75
        b.merge(_bar((0.0, HITCH_Y, -0.1), (0.0, 0.72, -1.3), 0.08, paint, 4))
        b.merge(box(span - r, 0.1, 0.12, paint, center=(0.0, 0.72, -1.3)))
        _with(m, b)
        for k in range(n):
            x = (k - (n - 1) / 2) * r * 1.75
            arms = 6 if variant == "tedder" else 10
            d = cylinder(0.16, 0.16, 0.16, paint, 12, "y")
            for i in range(arms):
                a = TAU * i / arms
                one = _bar((0.0, 0.0, 0.0), (r - 0.05, -0.12, 0.0), 0.02, "farm_grey", 5)
                for dx in (0.0, 0.06):
                    one.merge(_bar((r - 0.05 - dx, -0.12, 0.0), (r + 0.02 - dx, -0.5, 0.04), 0.009, "tine_steel", 4))
                if variant == "rake":
                    for dx in (0.12, 0.24, 0.36):
                        one.merge(_bar((r - 0.05 - dx, -0.12, 0.0), (r - 0.05 - dx, -0.5, 0.05), 0.009, "tine_steel",
                                       4))
                d.merge(one.transformed(rot_y(a)))
            m.add(f"rotor_{k}", d, (x, 0.56, -1.3), parent="body")
            _joint(m, f"rotor_{k}", "y", spin=TAU / arms * (-1) ** k)
            b.merge(_bar((x, 0.7, -1.3), (x, 0.2, -1.62), 0.03, paint, 4))
            V._wheel_part(m, f"wheel_{k}", wheel(0.2, 0.12, rim, False), (x + 0.1, 0.2, -1.62), "body")
        lift = None
    elif variant == "round_baler":
        _drawbar(b, z, -1.3, paint, 1.2)
        half = [(-1.95, 0.35), (-1.35, 0.35), (-1.1, 0.7), (-1.05, 1.4), (-1.3, 2.05), (-1.95, 2.3)]
        b.merge(extrude(half, 1.5, paint))
        b.merge(box(1.9, 0.12, 0.1, paint, center=(0.0, 0.5, -1.25)))
        for s in (1, -1):
            b.merge(box(0.22, 0.6, 1.5, "farm_grey", center=(s * 0.86, 1.15, -1.95), top=(0.9, 0.8)))
        pick = cylinder(0.1, 0.1, 1.7, "gunmetal", 8, "x")
        for i in range(6):
            a = TAU * i / 6
            for k in range(14):
                x = (k - 6.5) * 0.12
                pick.merge(_bar((x, 0.0, 0.0), (x, 0.24 * math.sin(a), 0.24 * math.cos(a)), 0.008, "tine_steel", 4))
        _with(m, b)
        m.add("pickup", pick, (0.0, 0.26, -1.05), parent="body")
        _joint(m, "pickup", "x", spin=TAU / 6)
        gate = Mesh()  # the back half swings up to drop the bale
        gate.merge(extrude([(0.0, 0.0), (0.0, -1.9), (-0.55, -1.9), (-1.0, -1.4), (-1.05, -0.65), (-0.6, -0.1)], 1.48,
                           paint))
        gate.merge(box(0.6, 0.35, 0.02, "slow_triangle", center=(0.0, -0.9, -1.075)))
        gate.merge(box(1.3, 0.1, 0.05, "tail_lamp", center=(0.0, -1.5, -1.0)))
        m.add("gate", gate, (0.0, 2.28, -1.97), parent="body")
        _joint(m, "gate", "x", 0.0, 1.05, role="work")
        m.meta["work_clip"] = "drop"
        asm.add_socket(m, "bale", (0.0, 0.0, -3.4), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=1.3,
                       kind="cargo")
        _wheels(m, 1.12, -2.0, 0.5, 0.36, rim, "wheel")
        lift = None
    elif variant == "square_baler":
        _drawbar(b, z, -1.2, paint, 0.9)
        b.merge(box(0.62, 0.62, 3.2, paint, center=(0.35, 0.85, -2.6)))
        b.merge(S.bevel_box(0.9, 1.0, 1.1, 0.06, paint, (0.3, 1.15, -1.6)))
        b.merge(cylinder(0.42, 0.42, 0.16, "farm_grey", 20, "x", (0.86, 1.2, -1.5)))
        b.merge(extrude([(-2.35, 0.55), (-1.15, 0.3), (-1.15, 0.7), (-2.35, 1.0)], 1.5, "farm_grey", x_center=-0.75))
        b.merge(box(0.5, 0.04, 1.1, "tread_plate", center=(0.35, 0.5, -4.7)))
        b.merge(S.bevel_box(0.46, 0.36, 0.95, 0.04, {"default": "straw_side", "front": "straw_end",
                                                     "back": "straw_end"},
                            (0.35, 0.85, -4.3)))
        b.merge(_bar((0.35, 0.55, -4.0), (0.35, 0.5, -4.2), 0.03, paint, 4))
        pick = cylinder(0.08, 0.08, 1.45, "gunmetal", 8, "x")
        for i in range(6):
            a = TAU * i / 6
            for k in range(12):
                x = (k - 5.5) * 0.12
                pick.merge(_bar((x, 0.0, 0.0), (x, 0.22 * math.sin(a), 0.22 * math.cos(a)), 0.008, "tine_steel", 4))
        _with(m, b)
        m.add("pickup", pick, (-0.75, 0.24, -1.1), parent="body")
        _joint(m, "pickup", "x", spin=TAU / 6)
        for s, x in (("l", 0.9), ("r", -1.65)):
            V._wheel_part(m, f"wheel_{s}", wheel(0.38, 0.24, rim, False), (x, 0.38, -2.0), "body")
        b.merge(cylinder(0.05, 0.05, 2.5, "gunmetal", 8, "x", (-0.37, 0.38, -2.0)))
        lift = None
    elif variant == "bale_wrapper":
        _drawbar(b, z, -1.2, paint, 1.0)
        b.merge(box(1.3, 0.14, 1.9, "gunmetal", center=(0.0, HITCH_Y, -2.0)))
        for s in (1, -1):
            b.merge(cylinder(0.09, 0.09, 1.3, "rubber", 12, "x", (0.0, 0.95, -2.0 + s * 0.42)))
            b.merge(_bar((s * 0.6, HITCH_Y, -2.0), (s * 0.6, 0.95, -2.0), 0.05, paint, 4))
        b.merge(box(1.3, 0.08, 1.0, paint, center=(0.0, 0.85, -2.0)))
        b.merge(_round_bale(0.58, 1.15, "bale_wrap", "bale_wrap").transformed(translate(0.0, 0.92, -2.0)))
        b.merge(_path([(0.0, HITCH_Y, -1.15), (0.0, 2.3, -1.15), (0.0, 2.45, -2.0)], 0.06, paint, 6))
        _with(m, b)
        arm = Mesh()
        for s in (1, -1):
            arm.merge(_path([(0.0, 0.0, 0.0), (s * 1.05, -0.05, 0.0), (s * 1.05, -0.7, 0.0)], 0.04, "farm_grey", 5))
            arm.merge(cylinder(0.08, 0.08, 0.5, "bale_wrap", 12, "y", (s * 1.05, -0.95, 0.0)))
        m.add("arm", arm, (0.0, 2.42, -2.0), parent="body")
        _joint(m, "arm", "y", spin=TAU / 2)
        _wheels(m, 0.95, -2.3, 0.4, 0.28, rim, "wheel")
        lift = None
    elif variant == "bale_spike":
        _headstock(b, z, paint)
        b.merge(box(1.2, 0.1, 0.1, paint, center=(0.0, HITCH_Y, -0.2)))
        for x in (-0.4, 0.4):
            b.merge(beast.cone((x, HITCH_Y, -0.2), (x, HITCH_Y, -1.35), 0.035, "steel", 8))
        b.merge(_round_bale(0.62, 1.2, "straw_side", "straw_end").transformed(compose(translate(0.0, 0.05, -0.95),
                                                                                      rot_y(math.pi / 2))))
        for s in (1, -1):
            b.merge(_bar((s * 0.5, HITCH_Y, -0.18), (s * 0.5, 0.03, -0.18), 0.03, paint, 4))
    _with(m, b)
    if lift:  # mounted tools lift clear of the ground about the pins
        m.meta["lift"] = 0.5  # metres a tractor raises it by between passes
    _tongue(m, z)
    return _done(m)


def _hopper(w, d, y1, y0, paint, lip):
    """A tapering hopper centred on x = z = 0, from y0 up to y1, open and half full."""
    t = 0.3
    top = [(-w / 2, y1, -d / 2), (w / 2, y1, -d / 2), (w / 2, y1, d / 2), (-w / 2, y1, d / 2)]
    low = [(x * t, y0, z * t) for x, _, z in top]
    m = Mesh()
    c = (0.0, (y0 + y1) / 2, 0.0)
    for i in range(4):
        j = (i + 1) % 4
        m.poly([low[i], low[j], top[j], top[i]], paint, outward=c)
        m.poly([top[i], top[j], low[j], low[i]], paint,
               outward=tuple(2 * (low[i][k] + top[j][k]) / 2 - c[k] for k in range(3)))
    m.poly(low, paint, outward=c)
    f = 0.82
    m.poly([(x * f, y0 + (y1 - y0) * 0.78, z * f) for x, _, z in top], lip, outward=(0.0, y0, 0.0))
    for s in (1, -1):
        m.merge(box(w + 0.06, 0.05, 0.05, paint, center=(0.0, y1, s * d / 2)))
        m.merge(box(0.05, 0.05, d + 0.06, paint, center=(s * w / 2, y1, 0.0)))
    return m


# --------------------------------------------------------------------------- trailers

TRAILERS = ["grain", "bale", "livestock", "slurry", "chaser_bin", "muck_spreader", "feed_mixer", "bowser"]


def trailer(variant="grain", seed=0, paint="any", loaded=True):
    rng = _rng("trailer", variant, seed)
    paint = _paint_of(rng, paint)
    rim = _rim_of(paint)
    m = _model(f"trailer_{variant}_{seed}", "trailer", variant=variant, paint=paint)
    b = Mesh()
    L = {"grain": 4.6, "bale": 7.0, "livestock": 4.8, "slurry": 4.8, "chaser_bin": 4.6, "muck_spreader": 4.4,
         "feed_mixer": 3.8,
         "bowser": 2.4}[variant]
    z1 = -1.5 if variant != "bowser" else -1.0
    z0, zc = z1 - L, z1 - L / 2
    y = 0.95 if variant not in ("bowser", "livestock") else 0.6
    axles = {"grain": (-0.1, -1.05), "bale": (-0.8, -1.8), "livestock": (0.0, -0.95), "slurry": (-0.1, -1.1),
             "chaser_bin": (-0.3,),
             "muck_spreader": (-0.3,), "feed_mixer": (-0.3,), "bowser": (0.0,)}[variant]
    r, tw = {"bowser": (0.36, 0.22), "livestock": (0.36, 0.24), "chaser_bin": (0.88, 0.7), "muck_spreader": (0.78, 0.5),
             "feed_mixer": (0.45, 0.3)}.get(variant, (0.5, 0.4))
    w = {"bowser": 1.2, "livestock": 1.8, "chaser_bin": 2.4, "slurry": 1.8, "feed_mixer": 2.0,
         "muck_spreader": 1.7}.get(variant, 2.3)
    _drawbar(b, 0.0, z1 - 0.1, paint, 0.9, y - 0.18)
    for s in (1, -1):
        b.merge(box(0.12, 0.2, L, "gunmetal", center=(s * 0.42, y - 0.14, zc)))
        b.merge(box(0.2, 0.1, 0.05, "tail_lamp", center=(s * (w / 2 - 0.2), y - 0.14, z0 - 0.02)))
    for az in axles:
        b.merge(cylinder(0.07, 0.07, w - 0.1, "gunmetal", 8, "x", (0.0, r, zc + az)))
        for s in (1, -1):
            b.merge(_bar((s * 0.42, y - 0.15, zc + az), (s * 0.42, r, zc + az), 0.06, "gunmetal", 4))
    _with(m, b)
    if variant == "grain":
        bed = Mesh()
        bed.merge(box(w, 0.1, L, "gunmetal", center=(0.0, 0.05, L / 2)))
        for s in (1, -1):
            bed.merge(box(0.08, 1.2, L, paint, center=(s * (w / 2 - 0.04), 0.7, L / 2)))
            for k in range(6):
                bed.merge(box(0.08, 1.2, 0.1, paint, center=(s * (w / 2 + 0.03), 0.7, 0.1 + k * (L - 0.2) / 5)))
        bed.merge(box(w - 0.1, 1.2, 0.08, paint, center=(0.0, 0.7, L - 0.04)))
        bed.merge(box(w - 0.1, 1.15, 0.08, paint, center=(0.0, 0.68, 0.04)))
        bed.merge(box(0.5, 0.35, 0.03, "farm_grey", center=(0.0, 0.35, -0.012)))
        if loaded:
            bed.merge(_heap(w - 0.2, L - 0.2, 0.35, rng.pick(["grain_heap", "maize_heap"]), rng,
                            1.1).transformed(translate(0.0, 0.0, L / 2)))
        m.add("bed", bed, (0.0, y + 0.02, z0), parent="body")
        _joint(m, "bed", "x", -0.8, 0.0, role="work")
        m.meta["work_clip"] = "tip"
    elif variant == "bale":
        b.merge(box(w, 0.12, L, {"default": "gunmetal", "top": "planks"}, center=(0.0, y + 0.02, zc)))
        for z in (z0 + 0.06, z1 - 0.06):
            for x in (-0.9, 0.0, 0.9):
                b.merge(_bar((x, y, z), (x, y + 1.7, z), 0.04, paint, 4))
            for yy in (0.8, 1.65):
                b.merge(box(w - 0.2, 0.08, 0.08, paint, center=(0.0, y + yy, z)))
        if loaded:
            for layer, n_ in ((0, 2), (1, 1)):
                for k in range(5):
                    for i in range(n_):
                        x = (i - (n_ - 1) / 2) * 1.14
                        b.merge(_round_bale(0.56, 1.14, "straw_side", "straw_end").transformed(
                            compose(translate(x, y + 0.08 + layer * 0.98, z1 - 0.85 - k * 1.3), rot_y(math.pi / 2))))
        for k in range(3):
            asm.add_socket(m, f"cargo_{k}", (0.0, y + 0.08, z1 - 1.4 - k * 2.1), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0),
                           part="body", size=1.8,
                           kind="cargo")
    elif variant == "livestock":
        h = 1.55
        b.merge(box(w, 0.1, L, {"default": "gunmetal", "top": "straw_bed"}, center=(0.0, y, zc)))
        for s in (1, -1):
            b.merge(box(0.05, 0.85, L, "brushed_alu", center=(s * (w / 2), y + 0.47, zc)))
            b.merge(box(0.05, 0.16, L, "brushed_alu", center=(s * (w / 2), y + h - 0.08, zc)))
            for k in range(8):
                b.merge(box(0.06, h, 0.06, "brushed_alu", center=(s * (w / 2), y + h / 2,
                                                                  z0 + 0.03 + k * (L - 0.06) / 7)))
            b.merge(box(0.05, 0.05, L, "brushed_alu", center=(s * (w / 2), y + 1.12, zc)))
            _fender(b, s * (w / 2 + 0.16), r, zc + axles[0], 0.3, paint, -0.9, 0.9, 0.08)
            _fender(b, s * (w / 2 + 0.16), r, zc + axles[1], 0.3, paint, -0.9, 0.9, 0.08)
        b.merge(box(w, h, 0.05, "brushed_alu", center=(0.0, y + h / 2, z1)))
        b.merge(S.bevel_box(w + 0.1, 0.1, L + 0.1, 0.04, "farm_cream", (0.0, y + h + 0.05, zc)))
        ramp = Mesh()
        ramp.merge(box(w - 0.1, h - 0.1, 0.06, {"default": "brushed_alu", "front": "planks"},
                       center=(0.0, (h - 0.1) / 2, 0.0)))
        for k in range(6):
            ramp.merge(box(w - 0.3, 0.05, 0.04, "oak", center=(0.0, 0.2 + k * 0.22, 0.05)))
        m.add("ramp", ramp, (0.0, y + 0.04, z0 - 0.02), parent="body")
        _joint(m, "ramp", "x", -1.98, 0.0, role="work")
        m.meta["work_clip"] = "lower"
        w += 0.16
    elif variant in ("slurry", "bowser"):
        rad = 0.92 if variant == "slurry" else 0.5
        shell = S.lathe([(0.0, -L / 2), (rad * 0.7, -L / 2 + 0.06), (rad, -L / 2 + 0.36), (rad, L / 2 - 0.36),
                         (rad * 0.7, L / 2 - 0.06),
                         (0.0, L / 2)], 20, "galvanised" if variant == "slurry" else "farm_green",
                         caps=False).transformed(rot_x(math.pi / 2))
        cy = y + rad * 0.9
        b.merge(shell.transformed(translate(0.0, cy, zc)))
        for k in range(3):
            zz = z0 + L * (0.2 + 0.3 * k)
            b.merge(cylinder(rad + 0.015, rad + 0.015, 0.06, "gunmetal", 20, "z", (0.0, cy, zz)))
            b.merge(box(1.0, 0.24, 0.14, "gunmetal", center=(0.0, y + 0.02, zz)))
        b.merge(cylinder(0.24, 0.24, 0.12, "gunmetal", 14, "y", (0.0, cy + rad + 0.03, zc + L * 0.18)))
        b.merge(cylinder(0.1, 0.1, 0.24, "farm_red", 12, "z", (0.0, cy - rad * 0.55, z0 - 0.02)))
        if variant == "slurry":
            b.merge(extrude([(z0 - 0.5, y + 0.3), (z0 - 0.1, y + 0.45), (z0 - 0.1, y + 0.5), (z0 - 0.55, y + 0.62)],
                            0.6, "farm_red"))
            b.merge(_path([(0.96, cy, z1 - 0.6), (1.06, cy - 0.5, zc), (0.96, cy - 0.2, z0 + 0.5)], 0.07,
                          "plastic_black", 8))
        else:
            b.merge(_path([(0.0, cy - 0.3, z0 - 0.14), (0.0, 0.5, z0 - 0.2)], 0.025, "brass"))
    elif variant == "chaser_bin":
        b.merge(_hopper(w + 0.3, L - 0.2, 2.75, y, paint, "grain_heap").transformed(translate(0.0, 0.0, zc)))
        for s in (1, -1):
            for zz in (z0 + 0.5, z1 - 0.5):
                b.merge(_bar((s * 0.42, y - 0.1, zz), (s * (w / 2 + 0.05), 2.5, zz), 0.05, "gunmetal", 4))
        tube = Mesh()
        tube.merge(cylinder(0.2, 0.2, 2.2, paint, 12, "y", (0.0, 1.1, 0.0)))
        tube.merge(_path([(0.0, 2.2, 0.0), (0.12, 2.42, 0.0), (0.45, 2.45, 0.0)], 0.19, "paint_black", 10))
        b.merge(_bar((0.2, y + 0.1, z1 - 0.2), (1.35, 1.95, z1 + 0.15), 0.2, paint, 12))
        m.add("auger", tube, (1.35, 1.95, z1 + 0.15), (0.0, 0.0, -0.55), parent="body")
        _joint(m, "auger", "x", -1.7, 0.0, role="work")
        m.meta["work_clip"] = "fold"
    elif variant == "muck_spreader":
        prof = [(-0.55, y), (0.55, y), (w / 2, y + 0.55), (w / 2 + 0.05, y + 1.1), (-w / 2 - 0.05, y + 1.1),
                (-w / 2, y + 0.55)]
        tub = S.plate(prof, L, paint).transformed(translate(0.0, 0.0, zc))
        b.merge(tub)
        b.merge(_heap(w - 0.1, L - 0.2, 0.3, "slurry", rng, y + 1.08).transformed(translate(0.0, 0.0, zc)))
        for s in (1, -1):
            b.merge(box(0.08, 1.5, 0.5, paint, center=(s * (w / 2 + 0.02), y + 0.75, z0 - 0.2)))
        for k, (x, d) in enumerate(((-0.4, 1), (0.4, -1))):
            rot = cylinder(0.08, 0.08, 1.6, "gunmetal", 8, "y")
            for i in range(9):
                a = TAU * i / 3
                rot.merge(box(0.34, 0.03, 0.09, "tine_steel", center=(0.18, 0.0, 0.0)).transformed(
                    compose(translate(0.0, -0.7 + i * 0.17, 0.0), rot_y(a))))
            m.add(f"beater_{k}", rot, (x, y + 0.85, z0 - 0.3), parent="body")
            _joint(m, f"beater_{k}", "y", spin=d * TAU / 3)
        w += 0.1
    elif variant == "feed_mixer":
        b.merge(S.lathe([(0.85, 0.0), (1.2, 1.5), (1.22, 1.55), (1.14, 1.55), (1.08, 1.2)], 18, paint,
                        [None, None, "rubber", "farm_grey"],
                        center=(0.0, y - 0.02, zc), caps=False, follow=True))
        b.merge(cylinder(0.85, 0.85, 0.06, "gunmetal", 18, "y", (0.0, y, zc)))
        b.merge(cylinder(1.08, 1.08, 0.04, "silage", 18, "y", (0.0, y + 1.18, zc), cap_mats=("silage", "silage")))
        b.merge(box(0.5, 0.06, 1.0, "track_belt", center=(1.25, y + 0.05, zc)))
        b.merge(box(0.55, 0.4, 0.4, "farm_grey", center=(0.0, y + 0.3, z1 - 0.05)))
        b.merge(box(0.4, 0.2, 0.04, "screen", center=(0.0, y + 1.3, z1 - 0.3)))
        b.merge(_bar((0.0, y + 0.5, z1 - 0.05), (0.0, y + 1.25, z1 - 0.28), 0.03, "gunmetal"))
        screw = S.lathe([(0.5, 0.0), (0.3, 0.6), (0.12, 1.25)], 12, "auger_flight")
        for k in range(3):
            screw.merge(box(0.3, 0.02, 0.1, "share_steel", center=(0.45 - 0.09 * k, 0.4 + 0.3 * k, 0.0)))
        m.add("screw", screw, (0.0, y + 0.1, zc), parent="body")
        _joint(m, "screw", "y", spin=TAU)
        w += 0.3
    tx = w / 2 + tw / 2 - (0.1 if variant == "slurry" else 0.0)
    if variant in ("grain", "bale"):  # under the bed, not beside it
        tx = w / 2 - tw / 2 - 0.02
    for k, az in enumerate(axles):
        _wheels(m, tx, zc + az, r, tw, rim, f"axle{k}")
    b.merge(box(0.12, 0.08, 0.3, "gunmetal",
                center=(0.0, HITCH_Y, z0 - 0.1)) if variant in ("grain", "bale") else Mesh())
    _tongue(m, 0.0)
    return _done(m, wheel_r=r)


def _heap(w, d, h, mat, rng, y=0.0, n=6):
    """A heap inside a w x d rectangle: highest in the middle, uneven."""
    m = Mesh()
    H = [[0.0] * (n + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(n + 1):
            u, v = i / n * 2 - 1, j / n * 2 - 1
            H[i][j] = y + h * max(0.0, (1 - u * u) * (1 - v * v)) ** 0.7 * rng.uniform(0.85, 1.12)
    P = [[(-w / 2 + w * i / n, H[i][j], -d / 2 + d * j / n) for j in range(n + 1)] for i in range(n + 1)]
    for i in range(n):
        for j in range(n):
            a, b_, c, e = P[i][j], P[i][j + 1], P[i + 1][j + 1], P[i + 1][j]
            m.poly([a, b_, c], mat)
            m.poly([a, c, e], mat)
    return m


def _round_bale(r, w, side, end):
    """A round bale lying on y = 0, its axle along x."""
    m = cylinder(r, r, w, side, 18, "x", (0.0, r * 0.985, 0.0), cap_mats=(end, end))
    return m


# --------------------------------------------------------------------------- drawn by horses

HORSE = ["plough", "reaper", "hay_rake", "seed_cart"]


def horse(variant="plough", seed=0):
    rng = _rng("horse", variant, seed)
    m = _model(f"horse_{variant}_{seed}", "implement", variant=variant)
    b = Mesh()
    wood = rng.pick(["oak", "farm_red", "farm_blue"])
    if variant == "plough":  # a walking plough: two stilts, a beam, one share
        b.merge(_path([(0.0, HITCH_Y, 0.0), (0.0, 0.62, -0.7), (0.0, 0.42, -1.4)], 0.05, wood, 6))
        for s in (1, -1):
            b.merge(_path([(0.0, 0.3, -1.3), (s * 0.18, 0.62, -1.9), (s * 0.3, 0.92, -2.5)], 0.028, "oak", 6))
            asm.add_socket(m, "grip_l" if s > 0 else "grip_r", (s * 0.3, 0.92, -2.48), (0.0, 1.0, 0.0),
                           (0.0, 0.0, 1.0), part="body",
                           size=0.05, kind="grip")
        for u0, u1 in ((0.0, 0.33), (0.33, 0.66), (0.66, 1.0)):
            p0, p1 = (0.1 - 0.34 * u0, 0.02, -0.85 - 0.75 * u0), (0.1 - 0.34 * u1, 0.02, -0.85 - 0.75 * u1)
            q0, q1 = (0.04 - 0.42 * u0, 0.4, -1.05 - 0.7 * u0), (0.04 - 0.42 * u1, 0.42, -1.05 - 0.7 * u1)
            b.poly([p0, p1, q1, q0], "share_steel")
            b.poly([q0, q1, p1, p0], "tine_steel")
        b.merge(_bar((0.0, 0.5, -1.15), (0.02, 0.05, -1.15), 0.045, "iron", 5))
        b.merge(_bar((0.0, 0.6, -0.55), (0.0, 0.02, -0.72), 0.02, "iron", 5))
        m.add("body", b)
        V._wheel_part(m, "land_wheel", wheel(0.2, 0.07, "iron", steel=True), (0.16, 0.2, -0.45), "body")
        b.merge(_bar((0.0, 0.6, -0.45), (0.16, 0.2, -0.45), 0.018, "iron", 5))
    elif variant == "reaper":
        b.merge(_path([(0.0, HITCH_Y, 0.0), (0.0, 0.6, -1.5), (0.0, 0.62, -2.4)], 0.06, wood, 6))
        b.merge(box(0.7, 0.2, 0.8, "iron", center=(0.0, 0.68, -2.2)))
        b.merge(extrude([(-2.75, 0.18), (-1.75, 0.12), (-1.75, 0.18), (-2.75, 0.24)], 1.9, "planks", x_center=-1.35))
        for k in range(15):
            b.merge(extrude([(-1.76, 0.1), (-1.56, 0.11), (-1.76, 0.15)], 0.05, "share_steel",
                            x_center=-0.5 - k * 0.12))
        b.merge(_path([(0.0, 0.75, -2.5), (0.0, 1.0, -2.75)], 0.03, "iron"))
        b.merge(S.lathe([(0.05, 0.0), (0.2, 0.03), (0.23, 0.08)], 12, "iron", center=(0.0, 1.0, -2.8)))
        m.add("body", b)
        reel = cylinder(0.04, 0.04, 1.9, wood, 6, "x")
        for k in range(5):
            a = TAU * k / 5
            c = (0.0, 0.55 * math.sin(a), 0.55 * math.cos(a))
            reel.merge(box(1.9, 0.12, 0.03, wood,
                           center=(0.0, 0.0, 0.0)).transformed(compose(translate(*c), rot_x(-a))))
            for x in (-0.8, 0.8):
                reel.merge(_bar((x, 0.0, 0.0), (x, c[1], c[2]), 0.018, "oak", 4))
        m.add("reel", reel, (-1.35, 0.85, -1.9), parent="body")
        _joint(m, "reel", "x", spin=TAU / 5)
        b.merge(_bar((0.0, 0.7, -2.0), (-0.38, 0.85, -1.9), 0.03, "iron", 5))
        V._wheel_part(m, "wheel_l", wheel(0.5, 0.2, "farm_red", steel=True), (0.5, 0.5, -2.2), "body")
        V._wheel_part(m, "wheel_r", wheel(0.3, 0.1, "farm_red", steel=True), (-2.42, 0.3, -2.3), "body")
    elif variant == "hay_rake":
        for s in (1, -1):
            b.merge(_path([(s * 0.35, HITCH_Y, 0.0), (s * 0.4, 0.6, -1.6), (s * 0.3, 0.7, -2.1)], 0.04, wood, 6))
        b.merge(box(2.5, 0.08, 0.1, wood, center=(0.0, 0.7, -2.1)))
        b.merge(_path([(0.0, 0.72, -2.0), (0.0, 1.0, -1.85)], 0.03, "iron"))
        b.merge(S.lathe([(0.05, 0.0), (0.2, 0.03), (0.23, 0.08)], 12, "iron", center=(0.0, 1.0, -1.85)))
        m.add("body", b)
        t = Mesh()
        for k in range(22):
            x = (k - 10.5) * 0.11
            pts = [(x, 0.0, 0.0)] + [(x, 0.36 * math.sin(a) - 0.32,
                                      -0.36 * math.cos(a) - 0.05) for a in (0.9, 0.3, -0.3, -0.9, -1.4)]
            t.merge(_path(pts, 0.008, "tine_steel", 4))
        m.add("tines", t, (0.0, 0.7, -2.15), parent="body")
        _joint(m, "tines", "x", 0.0, 0.9, role="work")
        m.meta["work_clip"] = "lift"
        for s, side in ((1, "l"), (-1, "r")):
            V._wheel_part(m, f"wheel_{side}", wheel(0.62, 0.06, "farm_red", steel=True), (s * 1.32, 0.62, -2.1), "body")
    else:
        for s in (1, -1):
            b.merge(_path([(s * 0.35, HITCH_Y, 0.0), (s * 0.45, 0.62, -1.5), (s * 0.45, 0.62, -2.2)], 0.045, wood, 6))
        b.merge(extrude([(-2.15, 0.7), (-1.75, 0.7), (-1.6, 1.15), (-2.3, 1.15)], 1.7, wood))
        b.merge(box(1.74, 0.05, 0.76, "oak", center=(0.0, 1.17, -1.95)))
        for k in range(8):
            x = (k - 3.5) * 0.2
            b.merge(_path([(x, 0.72, -1.95), (x, 0.35, -2.1), (x, 0.03, -2.05)], 0.02, "iron", 5))
        m.add("body", b)
        for s, side in ((1, "l"), (-1, "r")):
            V._wheel_part(m, f"wheel_{side}", wheel(0.55, 0.08, "farm_red", steel=True), (s * 0.98, 0.55, -1.95),
                          "body")
        b.merge(cylinder(0.035, 0.035, 1.9, "iron", 8, "x", (0.0, 0.55, -1.95)))
    _tongue(m, 0.0)
    return _done(m)


# --------------------------------------------------------------------------- equipment

EQUIPMENT = ["pivot", "hose_reel", "grain_auger", "grain_dryer", "feed_bin", "milk_tank", "parlour", "calf_hutch",
             "crush",
             "hurdle_pen", "ring_feeder", "beehives", "polytunnel", "silage_clamp", "slurry_store", "hen_house"]


def _hurdle(x0, z0, x1, z1, h=1.1, mat="galvanised"):
    """A gate-like metal hurdle between two points."""
    m = Mesh()
    for y in [0.15 + k * (h - 0.2) / 5 for k in range(6)]:
        m.merge(_bar((x0, y, z0), (x1, y, z1), 0.018, mat, 5))
    for t in (0.0, 0.5, 1.0):
        x, z = x0 + (x1 - x0) * t, z0 + (z1 - z0) * t
        m.merge(_bar((x, 0.0, z), (x, h, z), 0.024, mat, 5))
    return m


def equipment(variant="pivot", seed=0, spans=2, length=12.0):
    rng = _rng("equipment", variant, seed)
    m = _model(f"equipment_{variant}_{seed}", "prop", variant=variant)
    b = Mesh()
    if variant == "pivot":  # an irrigation pivot: spans of trussed pipe on wheeled towers
        m.meta["spans"] = spans
        span, H = 14.0, 3.6
        for s1 in (1, -1):
            for s2 in (1, -1):
                b.merge(_bar((s1 * 1.0, 0.0, s2 * 1.0), (0.0, H + 0.3, 0.0), 0.05, "galvanised", 5))
        b.merge(box(2.3, 0.12, 2.3, "concrete", center=(0.0, 0.06, 0.0)))
        b.merge(cylinder(0.1, 0.1, H, "galvanised", 12, "y", (0.0, H / 2, 0.0)))
        b.merge(box(0.5, 0.8, 0.3, "farm_grey", center=(0.6, 1.2, 0.6)))
        m.add("body", b)
        arm = Mesh()
        for k in range(spans):
            x0, x1 = k * span, (k + 1) * span
            n = 8
            pts = [(x0 + (x1 - x0) * i / n, H + 0.9 * math.sin(math.pi * i / n), 0.0) for i in range(n + 1)]
            arm.merge(_path(pts, 0.08, "galvanised", 8))
            for i in range(1, n):  # the truss beneath, and the drops
                x, y, _z = pts[i]
                for s in (1, -1):
                    arm.merge(_bar((x, y, 0.0), (x, y - 0.75, s * 0.55), 0.02, "galvanised", 4))
                arm.merge(_bar((x, y - 0.75, -0.55), (x, y - 0.75, 0.55), 0.018, "galvanised", 4))
                arm.merge(_bar((x + 0.4, y - 0.02, 0.0), (x + 0.4, 1.7, 0.0), 0.012, "plastic_black", 4))
                arm.merge(cylinder(0.07, 0.03, 0.05, "plastic_blue", 8, "y", (x + 0.4, 1.68, 0.0)))
            for s in (1, -1):
                low = [(pts[0][0], pts[0][1],
                        0.0)] + [(p[0], p[1] - 0.75, s * 0.55) for p in pts[1:-1]] + [(pts[-1][0], pts[-1][1], 0.0)]
                arm.merge(_path(low, 0.018, "galvanised", 4))
                arm.merge(_bar((x1, H, 0.0), (x1, 0.6, s * 1.5), 0.05, "galvanised", 5))
            arm.merge(box(0.14, 0.12, 3.4, "galvanised", center=(x1, 0.62, 0.0)))
            asm.add_socket(m, f"drops_{k}", ((x0 + x1) / 2, 1.65, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0),
                           part="body", size=span, kind="effect")
        m.add("arm", arm, (0.0, 0.0, 0.0), parent="body")
        turn = wheel(0.55, 0.3, "galvanised")
        for k in range(spans):
            for s, side in ((1, "f"), (-1, "b")):
                # the towers' wheels roll round the pivot: their axles point along the arm
                V._wheel_part(m, f"wheel_{k}{side}", turn, ((k + 1) * span, 0.55, s * 1.55), "arm")
        _joint(m, "arm", "y", -math.pi, math.pi, role="turn")
        return _done_wide(m, (1.2, H, 1.2))
    if variant == "hose_reel":
        b.merge(box(1.4, 0.14, 2.6, "gunmetal", center=(0.0, 0.55, -1.8)))
        _drawbar(b, 0.0, -0.6, "farm_red", 0.9)
        m.add("body", b)
        reel = Mesh()
        for s in (1, -1):
            reel.merge(S.lathe([(1.05, -0.03), (1.12, 0.0), (1.05, 0.03), (0.98, 0.0), (1.05, -0.03)], 20, "farm_red",
                               caps=False,
                               follow=True).transformed(compose(translate(s * 0.6, 0.0, 0.0), rot_z(math.pi / 2))))
            for k in range(5):
                a = TAU * k / 5
                reel.merge(_bar((s * 0.6, 0.0, 0.0), (s * 0.6, 1.05 * math.sin(a), 1.05 * math.cos(a)), 0.03,
                                "farm_red", 4))
        for k in range(9):
            reel.merge(S.lathe([(0.8, -0.055), (0.86, 0.0), (0.8, 0.055)], 20, "plastic_black", caps=False).transformed(
                compose(translate(-0.5 + k * 0.125, 0.0, 0.0), rot_z(math.pi / 2))))
        reel.merge(cylinder(0.8, 0.8, 1.1, "plastic_black", 20, "x"))
        m.add("reel", reel, (0.0, 1.75, -1.9), parent="body")
        _joint(m, "reel", "x", spin=TAU / 5)
        for s in (1, -1):
            b.merge(_bar((s * 0.7, 0.6, -2.6), (s * 0.7, 1.75, -1.9), 0.05, "farm_red", 4))
            b.merge(_bar((s * 0.7, 0.6, -1.2), (s * 0.7, 1.75, -1.9), 0.05, "farm_red", 4))
        b.merge(_path([(0.0, 0.62, -3.0), (0.0, 1.3, -3.25), (0.0, 1.75, -3.8)], 0.05, "galvanised"))
        b.merge(_bar((0.0, 0.6, -3.1), (0.0, 0.6, -2.9), 0.05, "gunmetal"))
        _wheels(m, 0.92, -1.9, 0.42, 0.26, "farm_cream", "wheel")
        _tongue(m, 0.0)
        return _done(m)
    if variant == "grain_auger":
        a0, a1 = (0.0, 0.35, 2.2), (0.0, 4.6, -4.6)
        b.merge(_bar(a0, a1, 0.13, "galvanised", 12))
        b.merge(_path([a1, (0.0, 4.55, -4.85), (0.0, 4.1, -4.95)], 0.14, "galvanised", 10))
        b.merge(_hopper(1.3, 1.3, 0.75, 0.25, "farm_red", "grain_heap").transformed(translate(0.0, 0.0, 2.2)))
        for s in (1, -1):
            b.merge(_bar((s * 1.0, 0.35, -0.2), (0.0, 3.1, -2.2), 0.04, "farm_red", 5))
            b.merge(_bar((s * 1.0, 0.35, -0.2), (0.0, 1.15, 0.9), 0.04, "farm_red", 5))
        b.merge(cylinder(0.04, 0.04, 2.0, "farm_red", 8, "x", (0.0, 0.35, -0.2)))
        b.merge(box(0.4, 0.35, 0.5, "farm_grey", center=(0.0, 0.95, 1.7)))
        m.add("body", b)
        _wheels(m, 1.0, -0.2, 0.35, 0.18, "farm_cream", "wheel", lugs=False)
        return _done(m)
    if variant in ("grain_dryer", "feed_bin"):
        r, y0, y1 = (0.0, 0.0, 0.0) if variant == "grain_dryer" else (1.3, 2.3, 5.2)
        if variant == "feed_bin":
            b.merge(S.lathe([(0.18, 0.75), (r, y0), (r, y1), (0.32, y1 + 0.75), (0.32, y1 + 0.88)], 18, "bin_ribbed",
                            [None, None, "galvanised", "gunmetal"], caps=True))
            for k in range(6):
                a = TAU * k / 6 + 0.2
                b.merge(_bar((r * math.cos(a), 0.0, r * math.sin(a)), (r * math.cos(a), y0 + 0.5, r * math.sin(a)),
                             0.05, "galvanised", 5))
                b.merge(box(0.3, 0.08, 0.3, "concrete", center=(r * math.cos(a), 0.04, r * math.sin(a))))
            for k in range(20):
                b.merge(box(0.36, 0.025, 0.025, "galvanised", center=(0.0, 0.5 + k * 0.27, r + 0.1)))
            for x in (-0.18, 0.18):
                b.merge(_bar((x, 0.3, r + 0.1), (x, y1 + 0.4, r + 0.1), 0.018, "galvanised", 5))
            b.merge(_bar((0.0, 0.72, 0.0), (3.2, 1.5, 0.0), 0.07, "galvanised", 8))
            b.merge(cylinder(0.2, 0.2, 0.2, "gunmetal", 12, "y", (0.0, 0.7, 0.0)))
            b.merge(_bar((3.2, 1.45, 0.0), (3.2, 0.0, 0.0), 0.04, "galvanised", 5))
        else:
            b.merge(box(2.4, 0.2, 4.6, "concrete", center=(0.0, 0.1, 0.0)))
            b.merge(extrude([(-1.9, 0.5), (1.9, 0.5), (1.9, 4.6), (1.2, 5.2), (-1.2, 5.2), (-1.9, 4.6)], 1.7,
                            "galvanised"))
            for s in (1, -1):
                for k in range(5):
                    b.merge(_pane([(s * 0.85, 0.9 + k * 0.72, -1.7), (s * 0.85, 0.9 + k * 0.72, 1.7),
                                   (s * 0.85, 1.45 + k * 0.72, 1.7),
                                   (s * 0.85, 1.45 + k * 0.72, -1.7)], "sieve_plate", (s, 0.0, 0.0), 0.006))
                for z in (-1.6, 0.0, 1.6):
                    b.merge(box(0.1, 0.4, 0.1, "gunmetal", center=(s * 0.75, 0.35, z)))
            b.merge(cylinder(0.7, 0.7, 0.8, "farm_red", 16, "z", (0.0, 1.5, 2.3), cap_mats=("grille", "grille")))
            b.merge(_path([(0.7, 0.3, -2.1), (0.7, 5.6, -2.1), (0.0, 5.7, -1.0)], 0.14, "galvanised", 8))
            b.merge(box(0.6, 0.9, 0.3, "farm_grey", center=(-0.85, 1.1, 2.1)))
            b.merge(box(0.4, 0.25, 0.02, "screen", center=(-0.85, 1.3, 2.262)))
        m.add("body", b)
        return _done(m)
    if variant == "milk_tank":
        L, r = 3.0, 0.75
        b.merge(S.lathe([(0.0, -L / 2), (r * 0.8, -L / 2 + 0.05), (r, -L / 2 + 0.25), (r, L / 2 - 0.25),
                         (r * 0.8, L / 2 - 0.05), (0.0, L / 2)], 20,
                        "milk_steel", caps=False).transformed(compose(translate(0.0, 1.15, 0.0), rot_z(math.pi / 2))))
        for x in (-1.0, 1.0):
            for z in (-0.45, 0.45):
                b.merge(_bar((x, 0.0, z), (x, 0.7, z), 0.035, "milk_steel", 8))
        for x in (-0.6, 0.6):
            b.merge(cylinder(0.24, 0.24, 0.1, "milk_steel", 16, "y", (x, 1.92, 0.0)))
        b.merge(box(0.3, 0.3, 0.3, "gunmetal", center=(0.0, 2.03, 0.0)))
        b.merge(box(0.4, 0.6, 0.2, "white_paint", center=(1.75, 1.3, 0.0)))
        b.merge(box(0.24, 0.16, 0.02, "screen", center=(1.75, 1.45, 0.112)))
        b.merge(_bar((1.75, 0.0, 0.0), (1.75, 1.0, 0.0), 0.05, "gunmetal", 6))
        b.merge(_path([(0.0, 0.42, 0.0), (0.0, 0.25, 0.5), (0.0, 0.3, 0.9)], 0.05, "milk_steel", 8))
        m.add("body", b)
        return _done(m)
    if variant == "parlour":  # a herringbone parlour: a pit between two rows of stalls
        n = 5
        L = n * 1.2 + 1.0
        for s in (1, -1):
            b.merge(box(2.0, 0.8, L, {"default": "concrete", "top": "cow_mat"}, center=(s * 1.9, 0.4, 0.0)))
            b.merge(_bar((s * 0.95, 1.75, -L / 2), (s * 0.95, 1.75, L / 2), 0.03, "galvanised", 6))
            b.merge(_bar((s * 2.85, 1.7, -L / 2), (s * 2.85, 1.7, L / 2), 0.03, "galvanised", 6))
            for k in range(n + 1):
                z = -L / 2 + 0.5 + k * 1.2
                b.merge(_path([(s * 0.95, 0.8, z), (s * 0.95, 1.7, z), (s * 2.85, 1.65, z + 0.55),
                               (s * 2.85, 0.8, z + 0.55)], 0.03, "galvanised", 6))
            for k in range(n):
                z = -L / 2 + 1.1 + k * 1.2
                b.merge(cylinder(0.08, 0.07, 0.16, "milk_steel", 10, "y", (s * 0.72, 1.1, z)))
                for dx, dz in ((-0.05, -0.05), (0.05, -0.05), (-0.05, 0.05), (0.05, 0.05)):
                    b.merge(_bar((s * 0.72 + dx, 1.04, z + dz), (s * 0.72 + dx * 1.6, 0.86, z + dz * 1.6), 0.018,
                                 "rubber", 5))
                b.merge(_path([(s * 0.72, 1.18, z), (s * 0.8, 1.5, z), (s * 0.92, 1.9, z)], 0.018, "plastic_black", 5))
            b.merge(_bar((s * 0.92, 1.95, -L / 2), (s * 0.92, 1.95, L / 2), 0.045, "milk_steel", 8))
        b.merge(box(1.8, 0.04, L, "slat_floor", center=(0.0, 0.02, 0.0)))
        m.add("body", b)
        for s in (1, -1):
            for k in range(n):
                asm.add_socket(m, f"stall_{'l' if s > 0 else 'r'}{k}", (s * 1.9, 0.8, -L / 2 + 1.35 + k * 1.2),
                               (0.0, 1.0, 0.0), (s * 0.94, 0.0, 0.34),
                               part="body", size=1.0, kind="stand")
        for s in (1, -1):
            asm.box_collider(m, "body", (s * 1.9 - 1.0, 0.0, -L / 2), (s * 1.9 + 1.0, 1.75, L / 2))
        return _done(m)
    if variant == "calf_hutch":
        for k in range(3):
            x = (k - 1) * 1.7
            b.merge(extrude([(-0.9, 0.0), (0.7, 0.0), (0.55, 1.15), (0.2, 1.35), (-0.7, 1.25), (-0.9, 0.9)], 1.25,
                            "white_paint", x_center=x))
            b.merge(V._front_pane(0.7, x - 0.36, x + 0.36, 0.05, 0.95, "paint_black", 0.012))
            b.merge(_hurdle(x - 0.62, 0.75, x - 0.62, 2.1, 0.95))
            b.merge(_hurdle(x + 0.62, 0.75, x + 0.62, 2.1, 0.95))
            b.merge(_hurdle(x - 0.62, 2.1, x + 0.62, 2.1, 0.95))
            b.merge(box(1.15, 0.05, 1.3, "straw_bed", center=(x, 0.03, 1.4)))
            b.merge(S.lathe([(0.11, 0.0), (0.15, 0.24), (0.13, 0.24), (0.1, 0.05)], 12,
                            rng.pick(["plastic_blue", "farm_red"]), caps=True,
                            center=(x + 0.3, 0.5, 2.24)))
        m.add("body", b)
        return _done(m)
    if variant == "crush":  # a cattle crush: a cage with a yoke that shuts
        for s in (1, -1):
            b.merge(_hurdle(s * 0.42, -1.2, s * 0.42, 1.1, 1.7))
            b.merge(box(0.04, 0.6, 2.2, "farm_red", center=(s * 0.45, 0.35, -0.05)))
        b.merge(box(0.9, 0.06, 2.6, "tread_plate", center=(0.0, 0.03, 0.0)))
        for z in (-1.2, 1.1):
            b.merge(_path([(-0.42, 0.0, z), (-0.42, 1.95, z), (0.42, 1.95, z), (0.42, 0.0, z)], 0.045, "farm_red", 6))
        m.add("body", b)
        for s, side in ((1, "l"), (-1, "r")):
            g = Mesh()
            g.merge(_path([(0.0, 0.0, 0.0), (0.0, 1.7, 0.0), (-s * 0.28, 1.7, 0.0), (-s * 0.3, 0.9, 0.0),
                           (-s * 0.28, 0.0, 0.0), (0.0, 0.0, 0.0)], 0.03,
                          "galvanised", 6))
            m.add(f"yoke_{side}", g, (s * 0.4, 0.1, 1.18), parent="body")
            _joint(m, f"yoke_{side}", "y", *((0.0, 1.3) if s > 0 else (-1.3, 0.0)), role="work")
        m.meta["work_clip"] = "open"
        return _done(m)
    if variant == "hurdle_pen":
        n, w = 2, 2.6
        for i in range(n):
            x0 = (i - n / 2) * w
            b.merge(_hurdle(x0, -w / 2, x0 + w, -w / 2))
            if i:
                b.merge(_hurdle(x0, w / 2, x0 + w, w / 2))
        for i in range(n + 1):
            x = (i - n / 2) * w
            b.merge(_hurdle(x, -w / 2, x, w / 2))
        b.merge(box(n * w - 0.1, 0.04, w - 0.1, "straw_bed", center=(0.0, 0.02, 0.0)))
        m.add("body", b)
        m.add("gate", _hurdle(0.0, 0.0, w - 0.06, 0.0), (-n / 2 * w, 0.0, w / 2), parent="body")
        _joint(m, "gate", "y", -1.5, 0.0, role="work")
        m.meta["work_clip"] = "open"
        t = 0.05
        for lo, hi in (((-w, 0.0, -w / 2 - t), (w, 1.1, -w / 2 + t)), ((0.0, 0.0, w / 2 - t), (w, 1.1, w / 2 + t)),
                       ((-w - t, 0.0, -w / 2), (-w + t, 1.1, w / 2)), ((-t, 0.0, -w / 2), (t, 1.1, w / 2)),
                       ((w - t, 0.0, -w / 2), (w + t, 1.1, w / 2))):
            asm.box_collider(m, "body", lo, hi)
        return _done(m)
    if variant == "ring_feeder":
        r = 1.05
        for y in (0.05, 0.5, 1.1):
            b.merge(hoop(r, 0.025, "galvanised", y, 20, "y"))
        for k in range(10):
            a = TAU * k / 10
            c, s = math.cos(a), math.sin(a)
            b.merge(_bar((c * r, 0.05, s * r), (c * r, 1.1, s * r), 0.02, "galvanised", 5))
        b.merge(S.lathe([(r, 0.05), (r, 0.5)], 20, "galvanised", caps=False))
        b.merge(S.lathe([(r - 0.02, 0.5), (r - 0.02, 0.05)], 20, "galvanised", caps=False, follow=True))
        b.merge(cylinder(0.72, 0.62, 0.95, "straw_side", 16, "y", (0.0, 0.48, 0.0),
                         cap_mats=("straw_end", "straw_end")))
        m.add("body", b)
        return _done(m)
    if variant == "beehives":
        for k in range(4):
            x = (k - 1.5) * 1.05
            mat = rng.pick(["farm_cream", "farm_blue", "farm_yellow", "white_paint", "farm_green"])
            b.merge(box(0.5, 0.05, 0.5, "oak", center=(x, 0.32, 0.0)))
            for s1 in (1, -1):
                for s2 in (1, -1):
                    b.merge(box(0.05, 0.3, 0.05, "oak", center=(x + s1 * 0.2, 0.15, s2 * 0.2)))
            n = rng.randint(2, 4)
            for i in range(n):
                b.merge(box(0.46, 0.215, 0.46, mat, center=(x, 0.455 + i * 0.22, 0.0)))
                b.merge(box(0.14, 0.03, 0.02, "oak", center=(x, 0.48 + i * 0.22, 0.235)))
            b.merge(box(0.52, 0.06, 0.52, "galvanised", center=(x, 0.375 + n * 0.22, 0.0)))
            b.merge(box(0.3, 0.02, 0.02, "paint_black", center=(x, 0.365, 0.232)))
            b.merge(box(0.4, 0.02, 0.14, "oak", center=(x, 0.33, 0.3)))
        m.add("body", b)
        for k in range(4):
            asm.add_socket(m, f"bees_{k}", ((k - 1.5) * 1.05, 0.6, 0.45), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0),
                           part="body", size=0.4, kind="effect")
        return _done(m)
    if variant == "polytunnel":  # you can walk in at either end
        m.meta["length_m"] = length
        w, h, n, sides = 5.0, 2.7, max(2, int(round(length / 2.0))), 12
        arc_ = [(w / 2 * math.cos(math.pi * k / sides),
                 h * math.sin(math.pi * k / sides) ** 0.8) for k in range(sides + 1)]
        L = n * 2.0
        for i in range(n):
            za, zb = -L / 2 + i * 2.0, -L / 2 + (i + 1) * 2.0
            for (x0, y0), (x1, y1) in zip(arc_, arc_[1:]):
                q = [(x0, y0, za), (x1, y1, za), (x1, y1, zb), (x0, y0, zb)]
                b.poly(q, "poly_film", outward=(0.0, 0.5, (za + zb) / 2))
                inner = [(x * 0.99, y * 0.99, z) for x, y, z in q]
                b.poly(inner, "poly_film", outward=(2 * (x0 + x1), 2 * (y0 + y1) + 0.1, (za + zb) / 2))
        for i in range(n + 1):
            z = -L / 2 + i * 2.0
            b.merge(_path([(x, y, z) for x, y in arc_], 0.025, "galvanised", 5))
        for z in (-L / 2, L / 2):  # the ends: film above a doorway
            for s in (1, -1):
                b.merge(_bar((s * 0.8, 0.0, z), (s * 0.8, 2.1, z), 0.04, "oak", 4))
                side = [(x, y, z) for x, y in (arc_ if s > 0 else reversed(arc_)) if s * x > 0.75]
                poly = side + [(s * 0.8, side[-1][1], z), (s * 0.8, 0.0, z)]
                for o in (1.0, -1.0):
                    b.poly(poly, "poly_film", outward=(0.0, 1.0, z + o))
            b.merge(box(1.7, 0.08, 0.08, "oak", center=(0.0, 2.1, z)))
        for x in (-1.6, 1.6):
            b.merge(box(1.1, 0.3, L - 1.0, {"default": "oak", "top": "dirt"}, center=(x, 0.15, 0.0)))
            for k in range(int(L / 0.6)):
                z = -L / 2 + 0.8 + k * 0.6
                if z > L / 2 - 0.7:
                    break
                for dx in (-0.28, 0.28):
                    b.merge(sphere(0.2, "cabbage_crop" if x < 0 else "vine_leaf", 4, 7,
                                   (x + dx, 0.42 if x < 0 else 0.55, z),
                                   (1.0, 0.8 if x < 0 else 1.7, 1.0)))
        b.merge(box(1.6, 0.02, L, "dirt", center=(0.0, 0.01, 0.0)))
        m.add("body", b)
        for s in (1, -1):
            asm.box_collider(m, "body", (s * 1.75 - 0.75, 0.0, -L / 2), (s * 1.75 + 0.75, 1.6, L / 2))
        return _done(m)
    if variant == "silage_clamp":
        L = 10.0
        for s in (1, -1):
            for k in range(5):
                b.merge(extrude([(k * 2.0 - L / 2, 0.0), (k * 2.0 - L / 2 + 1.96, 0.0), (k * 2.0 - L / 2 + 1.96, 2.2),
                                 (k * 2.0 - L / 2, 2.2)], 0.25,
                                "concrete", x_center=s * 3.4))
                b.merge(box(0.5, 1.6, 0.25, "concrete", center=(s * 3.75, 0.8, k * 2.0 - L / 2 + 1.0), top=(0.3, 1.0),
                            shift=(-s * 0.15, 0.0)))
            asm_box = ((s * 3.4 - 0.13, 0.0, -L / 2), (s * 3.4 + 0.13, 2.2, L / 2))
            m.meta.setdefault("_c", []).append(asm_box)
        b.merge(box(6.6, 2.2, 0.25, "concrete", center=(0.0, 1.1, -L / 2 + 0.12)))
        b.merge(box(7.0, 0.05, L, "concrete", center=(0.0, 0.025, 0.0)))
        prof = [(-L / 2 + 0.3, 0.05), (1.6, 0.05), (1.4, 2.3), (0.4, 2.7), (-L / 2 + 0.3, 2.4)]
        b.merge(extrude(prof, 6.5, {"default": "silage"}))
        b.merge(extrude([(-L / 2 + 0.3, 2.43), (0.3, 2.74), (0.3, 2.78), (-L / 2 + 0.3, 2.47)], 6.5, "paint_black"))
        for k in range(18):
            b.merge(S.lathe([(0.16, 0.0), (0.33, 0.0), (0.33, 0.16), (0.16, 0.16), (0.16, 0.0)], 12, "rubber",
                            caps=False, follow=True,
                            center=(rng.uniform(-2.8, 2.8), 2.72, -4.0 + (k % 6) * 0.72)))
        b.merge(_heap(3.0, 2.0, 0.6, "silage", rng, 0.05).transformed(translate(0.6, 0.0, 2.6)))
        m.add("body", b)
        for lo, hi in m.meta.pop("_c"):
            asm.box_collider(m, "body", lo, hi)
        asm.box_collider(m, "body", (-3.3, 0.0, -L / 2), (3.3, 2.7, 1.5))
        return _done(m)
    if variant == "slurry_store":
        r, h = 4.2, 3.2
        b.merge(S.lathe([(r, 0.0), (r, h), (r - 0.08, h), (r - 0.08, h - 0.7)], 24, "bin_ribbed", caps=False,
                        follow=True))
        b.merge(cylinder(r - 0.08, r - 0.08, 0.04, "slurry", 24, "y", (0.0, h - 0.7, 0.0),
                         cap_mats=("slurry", "slurry")))
        for y in (1.0, 2.1, h):
            b.merge(hoop(r + 0.02, 0.035, "galvanised", y, 24, "y"))
        for k in range(12):
            b.merge(box(0.4, 0.03, 0.03, "galvanised", center=(0.0, 0.3 + k * 0.28, r + 0.25)))
        for x in (-0.2, 0.2):
            b.merge(_bar((x, 0.0, r + 0.25), (x, h + 1.0, r + 0.25), 0.022, "galvanised", 5))
        b.merge(box(1.2, 0.05, 0.6, "tread_plate", center=(0.0, h + 0.02, r + 0.35)))
        b.merge(_path([(1.6, 0.2, r + 0.6), (1.6, h + 0.4, r + 0.15), (1.5, h + 0.45, r - 0.6)], 0.09, "farm_green", 8))
        m.add("body", b)
        return _done(m)
    # a hen house on skids
    b.merge(box(2.2, 0.08, 1.6, "planks", center=(0.0, 0.62, 0.0)))
    for s in (1, -1):
        b.merge(box(2.5, 0.14, 0.1, "oak", center=(0.0, 0.07, s * 0.6)))
        for x in (-0.95, 0.95):
            b.merge(box(0.1, 0.5, 0.1, "oak", center=(x, 0.36, s * 0.6)))
    paint = rng.pick(["farm_red", "farm_green", "farm_cream", "farm_blue"])
    b.merge(extrude([(-0.8, 0.66), (0.8, 0.66), (0.8, 1.5), (0.0, 2.05), (-0.8, 1.5)], 2.2, paint))
    for s in (1, -1):
        b.merge(_pane([(-1.25, 1.44, s * 0.93), (1.25, 1.44, s * 0.93), (1.25, 2.1, 0.0), (-1.25, 2.1, 0.0)],
                      "corrugated_alu", (0.0, 0.8, s * 0.56), 0.02, 0.03))
    b.merge(V._front_pane(0.8, -0.8, -0.4, 0.7, 1.15, "paint_black", 0.006))
    b.merge(V._front_pane(0.8, 0.1, 0.8, 1.05, 1.42, "chainlink", 0.01))
    b.merge(box(0.4, 0.4, 1.4, paint, center=(1.28, 0.95, 0.0)))
    b.merge(box(0.36, 0.03, 1.1, "planks", center=(-0.6, 0.33, 1.25)))
    for k in range(5):
        b.merge(box(0.36, 0.02, 0.03, "oak", center=(-0.6, 0.36, 0.85 + k * 0.2)))
    m.add("body", b)
    return _done(m)


def _done_wide(m, box_):
    """For something with long arms overhead: only its foot is solid."""
    x, y, z = box_
    asm.box_collider(m, "body", (-x, 0.0, -z), (x, y, z))
    return _done(m)


# --------------------------------------------------------------------------- produce

PRODUCE = ["round_bale", "square_bale", "big_bale", "wrapped_bale", "bale_stack", "grain_heap", "maize_heap",
           "root_heap", "silage_heap",
           "veg_crates"]


def _square_bale(m, x, y, z, turn=0.0, sx=0.46, sy=0.36, sz=0.95):
    m.merge(S.bevel_box(sx, sy, sz, 0.025, {"default": "straw_side", "front": "straw_end", "back": "straw_end"},
                        (0.0, sy / 2, 0.0)).transformed(
        compose(translate(x, y, z), rot_y(turn))))


def produce(variant="round_bale", seed=0):
    rng = _rng("produce", variant, seed)
    b = Mesh()
    if variant == "round_bale":
        b.merge(_round_bale(0.65, 1.22, "straw_side", "straw_end"))
    elif variant == "square_bale":
        _square_bale(b, 0.0, 0.0, 0.0)
    elif variant == "big_bale":
        _square_bale(b, 0.0, 0.0, 0.0, 0.0, 1.2, 0.9, 2.4)
    elif variant == "wrapped_bale":
        b.merge(S.lathe([(0.5, 0.0), (0.64, 0.12), (0.66, 0.6), (0.62, 1.08), (0.48, 1.18)], 18, "bale_wrap"))
    elif variant == "bale_stack":
        for k in range(4):
            for i in range(4 - k // 2):
                for j in range(3):
                    if k % 2 == 0:
                        _square_bale(b, (i - (3 - k // 2) / 2) * 0.48, k * 0.36, (j - 1) * 0.97,
                                     rng.uniform(-0.03, 0.03))
        # the odd courses lie across the even ones
        for k in (1, 3):
            for i in range(2 if k == 1 else 1):
                for j in range(6):
                    _square_bale(b, (i - (0.5 if k == 1 else 0.0)) * 0.97, k * 0.36, (j - 2.5) * 0.48,
                                 math.pi / 2 + rng.uniform(-0.03, 0.03))
    elif variant.endswith("_heap"):
        mat = {"grain_heap": "grain_heap", "maize_heap": "maize_heap", "root_heap": "root_heap",
               "silage_heap": "silage"}[variant]
        b.merge(_heap(5.0, 5.0, 1.5, mat, rng, 0.0, 10))
    else:
        for k in range(6):
            x, z = (k % 3 - 1) * 0.62, (k // 3 - 0.5) * 0.46
            for y0 in (0.0, 0.32) if rng.random() < 0.6 else (0.0,):
                b.merge(box(0.58, 0.28, 0.42, "crate", center=(x, y0 + 0.14, z)))
                mat = rng.pick(["cabbage_crop", "root_heap", "corn_kernels_row", "beet_leaf", "farm_red"])
                for i in range(6):
                    b.merge(sphere(0.095, mat, 4, 7, (x + (i % 3 - 1) * 0.17, y0 + 0.3, z + (i // 3 - 0.5) * 0.18)))
    m = _model(f"produce_{variant}_{seed}", "prop", variant=variant)
    m.add("body", b)
    return _done(m)


# --------------------------------------------------------------------------- fields

T = scatter.TILE
FIELDS = ["ploughed", "ridged", "drilled", "young", "wheat", "maize", "sunflower", "rape", "beet", "cabbage", "vines",
          "stubble", "windrows",
          "ley", "yard"]
_GROUND = {"ploughed": "soil_ploughed", "ridged": "soil_ridged", "drilled": "soil_drilled", "young": "soil_drilled",
           "wheat": "soil_drilled",
           "maize": "soil_drilled", "sunflower": "soil_drilled", "rape": "soil_drilled", "beet": "soil_drilled",
           "cabbage": "soil_drilled",
           "vines": "ley_grass", "stubble": "stubble", "windrows": "stubble", "ley": "ley_grass", "yard": "yard_mud"}


def _ground(mat, top=0.05):
    """An 8 m tile, its pattern's lines along z."""
    m = Mesh()
    h = T / 2
    n = 4
    s = T / n
    for i in range(n):
        for j in range(n):
            x, z = -h + i * s, -h + j * s
            pts = [(x, top, z), (x, top, z + s), (x + s, top, z + s), (x + s, top, z)]
            # u along z, v across: the lines of ploughs and drills run up the field
            m.tris.append((pts[0], pts[1], pts[2], (0.0, 0.0), (1.0, 0.0), (1.0, 1.0), mat))
            m.tris.append((pts[0], pts[2], pts[3], (0.0, 0.0), (1.0, 1.0), (0.0, 1.0), mat))
    for a, b in (((-h, -h), (h, -h)), ((h, -h), (h, h)), ((h, h), (-h, h)), ((-h, h), (-h, -h))):
        m.poly([(a[0], 0.0, a[1]), (b[0], 0.0, b[1]), (b[0], top, b[1]), (a[0], top, a[1])], "dirt",
               outward=(0.0, 0.0, 0.0))
    return m


def _strip(m, x, w, h, side, top, y=0.05, lean=0.0):
    """A row of crop along z: a long box with its own top."""
    n = 4
    for k in range(n):
        z = -T / 2 + (k + 0.5) * T / n
        m.merge(box(w, h, T / n, {"default": side, "top": top}, center=(x, y + h / 2, z), top=(0.92, 1.0),
                    shift=(lean, 0.0)))


def _maize_plant(m, x, z, h, rng):
    a0 = rng.uniform(0, TAU)
    m.merge(_bar((x, 0.05, z), (x, h, z), 0.018, "green_corn", 4))
    for k in range(5):
        a, y = a0 + k * math.pi + rng.uniform(-0.6, 0.6), 0.45 + k * (h - 0.6) / 5
        d = (math.cos(a), math.sin(a))
        s = (-d[1] * 0.07, d[0] * 0.07)
        L = 0.62 - 0.05 * k
        p = [(x, y, z), (x + d[0] * L * 0.55, y + 0.3, z + d[1] * L * 0.55), (x + d[0] * L, y + 0.05, z + d[1] * L)]
        for u, v, wa, wb in ((0, 1, 0.7, 1.0), (1, 2, 1.0, 0.1)):
            q = [(p[u][0] - s[0] * wa, p[u][1], p[u][2] - s[1] * wa), (p[u][0] + s[0] * wa, p[u][1],
                                                                       p[u][2] + s[1] * wa),
                 (p[v][0] + s[0] * wb, p[v][1], p[v][2] + s[1] * wb), (p[v][0] - s[0] * wb, p[v][1],
                                                                       p[v][2] - s[1] * wb)]
            m.merge(beast.sheet(q, "corn_blade"))
    if rng.random() < 0.7:
        a = a0 + 0.6
        m.merge(cylinder(0.035, 0.02, 0.2, "corn_kernels_row", 6, "y", (x + math.cos(a) * 0.07, h * 0.52,
                                                                        z + math.sin(a) * 0.07)))
    for k in range(3):
        a = a0 + k * TAU / 3
        m.merge(_bar((x, h, z), (x + 0.07 * math.cos(a), h + 0.2, z + 0.07 * math.sin(a)), 0.008, "straw_side", 3))


def field(variant="wheat", seed=0):
    rng = _rng("field", variant, seed)
    m = _model(f"field_{variant}_{seed}", "tile", variant=variant)
    b = _ground(_GROUND[variant])
    if variant == "ploughed":
        for k in range(12):
            x = (k - 5.5) * T / 12
            b.merge(_ridge(x, 0.44, 0.13, "soil_ploughed"))
    elif variant == "ridged":
        for k in range(10):
            b.merge(_ridge((k - 4.5) * 0.8, 0.62, 0.22, "soil_ridged"))
            for i in range(9):
                if rng.random() < 0.85:
                    b.merge(sphere(0.15, "vine_leaf", 4, 6, ((k - 4.5) * 0.8, 0.32,
                                                             -T / 2 + 0.45 + i * 0.88 + rng.uniform(-0.1, 0.1)),
                                                             (1.0, 0.7, 1.2)))
    elif variant == "young":
        for k in range(20):
            _strip(b, (k - 9.5) * 0.4, 0.14, rng.uniform(0.16, 0.22), "green_corn", "green_corn")
    elif variant == "wheat":
        for k in range(16):
            _strip(b, (k - 7.5) * 0.5, 0.5, rng.uniform(0.82, 0.92), "wheat_side", "wheat_top")
        for k in range(150):  # ears that stand proud of the nap
            x, z = rng.uniform(-3.9, 3.9), rng.uniform(-3.9, 3.9)
            b.merge(_bar((x, 0.85, z), (x + 0.06, 1.04, z + rng.uniform(-0.04, 0.04)), 0.014, "wheat_top", 4))
    elif variant == "maize":
        for k in range(10):
            x = (k - 4.5) * 0.78
            _strip(b, x, 0.3, rng.uniform(0.75, 0.9), "green_corn", "green_corn")
            for i in range(13):
                _maize_plant(b, x + rng.uniform(-0.04, 0.04), -T / 2 + 0.31 + i * 0.615, rng.uniform(1.8, 2.15), rng)
    elif variant == "sunflower":
        for k in range(8):
            for i in range(11):
                x, z = (k - 3.5) * 0.98 + rng.uniform(-0.06, 0.06), -T / 2 + 0.36 + i * 0.73
                h = rng.uniform(1.35, 1.65)
                b.merge(_bar((x, 0.05, z), (x, h, z), 0.022, "green_corn", 5))
                for j in range(4):
                    a = j * 2.1 + rng.uniform(0, 0.5)
                    c, s = math.cos(a), math.sin(a)
                    y = 0.45 + j * 0.24
                    b.merge(beast.sheet([(x, y, z), (x + c * 0.2 - s * 0.12, y + 0.1, z + s * 0.2 + c * 0.12),
                                         (x + c * 0.42, y, z + s * 0.42),
                                         (x + c * 0.2 + s * 0.12, y + 0.1, z + s * 0.2 - c * 0.12)], "vine_leaf"))
                face = Mesh()  # every head looks the same way: at the sun
                r = rng.uniform(0.17, 0.23)
                for s_, mat in ((1, "sunflower"), (-1, "vine_leaf")):
                    ring_ = [(r * math.cos(TAU * q / 12), r * math.sin(TAU * q / 12), 0.02 * s_) for q in range(12)]
                    face.poly(ring_, mat, outward=(0.0, 0.0, -s_))
                b.merge(face.transformed(compose(translate(x, h + 0.04, z + 0.05),
                                                 rot_x(-0.55 + rng.uniform(-0.12, 0.12)),
                                                 rot_y(rng.uniform(-0.2, 0.2)))))
    elif variant == "rape":
        for k in range(12):
            _strip(b, (k - 5.5) * 0.667, 0.66, rng.uniform(1.0, 1.18), "green_corn", "rape_bloom")
        for k in range(120):
            x, z = rng.uniform(-3.8, 3.8), rng.uniform(-3.8, 3.8)
            b.merge(sphere(rng.uniform(0.09, 0.15), "rape_bloom", 3, 6, (x, 1.12, z), (1.0, 1.2, 1.0)))
    elif variant in ("beet", "cabbage"):
        n, step = (13, 0.42) if variant == "beet" else (10, 0.62)
        for k in range(n):
            for i in range(int(T / step)):
                x, z = (k - (n - 1) / 2) * T / n, -T / 2 + step / 2 + i * step
                if variant == "beet":
                    a0 = rng.uniform(0, TAU)
                    for j in range(5):
                        a = a0 + j * TAU / 5
                        c, s = math.cos(a), math.sin(a)
                        b.merge(beast.sheet([(x, 0.06, z), (x + c * 0.15 - s * 0.08, 0.3, z + s * 0.15 + c * 0.08),
                                             (x + c * 0.24, 0.26, z + s * 0.24),
                                             (x + c * 0.15 + s * 0.08, 0.3, z + s * 0.15 - c * 0.08)], "beet_leaf"))
                else:
                    r = rng.uniform(0.15, 0.2)
                    b.merge(sphere(r, "cabbage_crop", 4, 8, (x, 0.05 + r * 0.8, z), (1.0, 0.85, 1.0)))
                    b.merge(S.lathe([(0.06, 0.06), (r * 1.7, 0.16)], 8, "cabbage_crop", center=(x, 0.0, z), caps=False))
                    b.merge(S.lathe([(r * 1.7, 0.161), (0.06, 0.061)], 8, "cabbage_crop", center=(x, 0.0, z),
                                    caps=False, follow=True))
    elif variant == "vines":
        for k in range(3):
            x = (k - 1) * 2.667
            for i in range(3):
                z = -T / 2 + 0.7 + i * 3.3
                b.merge(box(0.08, 1.8, 0.08, "oak", center=(x, 0.95, z)))
            for y in (0.8, 1.3, 1.75):
                b.merge(_bar((x, y, -T / 2), (x, y, T / 2), 0.008, "galvanised", 4))
            for i in range(12):
                z = -T / 2 + 0.33 + i * 0.667
                b.merge(_path([(x, 0.05, z), (x + rng.uniform(-0.05, 0.05), 0.5, z), (x, 0.85, z + 0.1)], 0.028,
                              "oak", 5))
                b.merge(sphere(0.4, "vine_leaf", 5, 7, (x, 1.32, z), (rng.uniform(0.55, 0.75), rng.uniform(1.0, 1.25),
                                                                      1.0)))
                if rng.random() < 0.7:
                    s = rng.pick([1, -1])
                    b.merge(sphere(0.08, "farm_blue" if seed % 2 else "bale_wrap", 4, 6,
                                   (x + s * 0.26, 0.85, z + 0.1), (0.8, 1.5, 0.8)))
    elif variant == "windrows":
        for k in range(3):
            x = (k - 1) * 2.667
            b.merge(_ridge(x, rng.uniform(1.0, 1.2), 0.3, "straw_bed"))
            for i in range(14):  # loose lumps along it
                z = -T / 2 + (i + 0.5) * T / 14
                b.merge(sphere(rng.uniform(0.2, 0.3), "straw_bed", 4, 7, (x + rng.uniform(-0.3, 0.3), 0.2, z),
                               (1.2, 0.6, 1.3)))
    elif variant == "yard":
        for k in range(4):
            if rng.random() < 0.6:
                b.merge(flat_poly([(px, pz) for px, pz in _blob(rng, rng.uniform(-2.6, 2.6), rng.uniform(-2.6, 2.6),
                                                                rng.uniform(0.5, 1.0))], 0.058, "puddle"))
    m.add("ground", b)
    m.meta.update(size=T, height=round(b.bounds()[1][1], 2), footprint=T / 2, rows="z")
    if variant in ("maize", "vines"):
        m.meta["cover"] = True  # tall enough to hide in
    return m


def _blob(rng, x, z, r):
    return [(x + r * rng.uniform(0.75, 1.1) * math.cos(-TAU * k / 9),
             z + r * rng.uniform(0.75, 1.1) * math.sin(-TAU * k / 9)) for k in range(9)]


def _ridge(x, w, h, mat):
    """A rounded ridge of soil along z."""
    m = Mesh()
    n, half = 4, T / 2
    prof = [(-w / 2, 0.05), (-w * 0.22, 0.05 + h * 0.85), (w * 0.05, 0.05 + h), (w * 0.3, 0.05 + h * 0.7),
            (w / 2, 0.05)]
    for k in range(n):
        z0, z1 = -half + k * T / n, -half + (k + 1) * T / n
        for i, ((a, ya), (c, yc)) in enumerate(zip(prof, prof[1:])):
            q = [(x + a, ya, z0), (x + a, ya, z1), (x + c, yc, z1), (x + c, yc, z0)]
            v0, v1 = i / 4, (i + 1) / 4
            m.tris.append((q[0], q[1], q[2], (0.0, v0), (1.0, v0), (1.0, v1), mat))
            m.tris.append((q[0], q[2], q[3], (0.0, v0), (1.0, v1), (0.0, v1), mat))
    for z, s in ((-half, 1), (half, -1)):
        m.poly([(x + a, y, z) for a, y in prof], mat, outward=(x, 0.0, z + s))
    return m


# --------------------------------------------------------------------------- scenes

PATCHES = ["harvest", "ploughing", "haymaking", "dairy", "yard", "market_garden"]


def rig(tractor_="utility", towed="farming/implement:plough", seed=0, paint="any"):
    """A tractor with something hitched on behind, as one model (its wheels keep their joints)."""
    t = build_asset("farming/tractor", tractor_, seed, paint=paint)
    aid, v = towed.split(":")
    asm.attach(t, "hitch", build_asset(aid, v, seed + 1), "tongue", prefix="towed_")
    return t


def patch(variant="harvest", seed=0, size=32.0):
    """A square of farmland at work, size metres a side (8 m steps). harvest: a combine half way
    through the wheat, a chaser bin alongside; ploughing: a tractor turning stubble under;
    haymaking: windrows, a baler and its bales; dairy: a parlour, tanks, calves and a clamp;
    yard: machines parked round a muddy yard; market_garden: a polytunnel, beds and beehives."""
    rng = _rng("patch", variant, seed)
    size = max(T * 2, round(size / T) * T)
    half = size / 2
    n = int(size // T)
    extra, keep = [], []

    def put(aid, v, x, z, turn=0.0, s=0, r=0.0, **kw):
        extra.append((build_asset(aid, v, seed + s, **kw), (x, z), turn))
        if r:
            keep.append((x, z, r))

    if variant == "harvest":
        cut = n // 2  # columns already cut, from the left
        edge = -half + cut * T
        def tiles(i, j, x, z):
            standing = x > edge or (x > edge - T and z > 1.0)
            return "farming/field", "wheat" if standing else "stubble" if j % 2 else "windrows"
        put("farming/harvester", "combine", edge - T / 2, -3.2, 0.0, 0)
        if size >= 32:
            extra.append((rig("row_crop", "farming/trailer:chaser_bin", seed), (edge - T * 1.4, -1.0), 0.0))
    elif variant == "ploughing":
        edge = 0.0

        def tiles(i, j, x, z):
            turned = x < edge - T / 2 or (x < edge + T / 2 and z < 0)
            return "farming/field", "ploughed" if turned else "stubble"
        extra.append((rig(rng.pick(["row_crop", "articulated"]), "farming/implement:plough", seed),
                      (edge - (T / 2 if n % 2 == 0 else 0.0), 3.5), 0.0))
    elif variant == "haymaking":
        def tiles(i, j, x, z):
            return "farming/field", "windrows" if x < 0 else "ley"
        extra.append((rig("utility", "farming/implement:round_baler", seed), (-T / 2 - (2.667 if n > 2 else 0.0),
                                                                              2.0), 0.0))
        for k in range(5):
            put("farming/produce", "round_bale", rng.uniform(1.0, half - 2.0), -half + 3 + k * (size - 6) / 4,
                rng.uniform(0, TAU), k)
    elif variant == "dairy":
        tiles = ("farming/field", "yard")
        put("farming/equipment", "parlour", 0.0, 0.0, 0.0, 0)
        put("farming/equipment", "milk_tank", half - 3.0, 2.0, math.pi / 2, 1)
        put("farming/equipment", "calf_hutch", -half + 4.0, half - 3.2, 0.0, 2)
        put("farming/equipment", "feed_bin", half - 3.5, -half + 3.0, math.pi / 2, 3)
        if size >= 32:
            put("farming/equipment", "silage_clamp", -half + 5.5, -half + 6.0, 0.0, 4)
            put("farming/equipment", "ring_feeder", half - 6.0, half - 5.0, 0.0, 5)
            put("farming/equipment", "crush", 3.0, half - 4.0, math.pi / 2, 6)
    elif variant == "yard":
        def tiles(i, j, x, z):
            return ("farming/field", "yard" if max(abs(x), abs(z)) < half - T / 2 or n < 4 else "ley")
        park = [("farming/tractor", "utility"), ("farming/trailer", "grain"), ("farming/implement", "disc_harrow"),
                ("farming/handler", "telehandler"),
                ("farming/implement", "seed_drill"), ("farming/tractor", "classic")]
        for k, (aid, v) in enumerate(park[:6 if size >= 32 else 3]):
            x = -half + 5 + (k % 3) * (size - 10) / 2
            put(aid, v, x, (-half + 7.0) if k < 3 else (half - 7.0), 0.0 if k < 3 else math.pi, k)
        put("farming/produce", "bale_stack", 0.0, 0.0, 0.0, 9)
        put("farming/produce", "veg_crates", 3.6, 1.0, 0.3, 10)
    else:
        rows = ["cabbage", "beet", "ridged", "young", "sunflower", "vines"]
        def tiles(i, j, x, z):
            return ("farming/field", "ley" if i == 0 else rows[(i + j * 2 + seed) % len(rows)])
        put("farming/equipment", "polytunnel", -half + T / 2, 0.0, 0.0, 0, length=min(12.0, size - 4))
        put("farming/equipment", "beehives", -half + T / 2, half - 1.6, 0.0, 1) if size >= 24 else None
        put("farming/equipment", "hen_house", -half + T / 2, -half + 2.0, 0.0, 2) if size >= 24 else None
    m = scatter.scatter([], size, seed, keep, (), tiles, f"farming_patch_{variant}_{seed}", LAYOUT, extra)
    m.meta["variant"] = variant
    return m


# --------------------------------------------------------------------------- registration

_PAINT = {"paint": Param("any", choices=["any"] + PAINTS, doc="body colour")}


def _reg(name, fn, variants, tags, doc, params=None):
    register("farming", name, fn, variants, tags, LAYOUT, clips=V.vehicle_clips(fn), doc=doc, params=params)


_reg("tractor", tractor, ["classic", "compact", "utility", "loader", "row_crop", "articulated", "crawler",
                          "traction_engine"],
     ("farm", "vehicle", "drivable"), "tractors, old and new; anything towed goes on their hitch", _PAINT)
_reg("harvester", harvester, HARVESTERS, ("farm", "vehicle", "drivable"),
     "combines, a forage harvester, beet and grape harvesters", _PAINT)
_reg("handler", handler, HANDLERS, ("farm", "vehicle", "drivable"),
     "a telehandler, a skid steer, a quad, a side by side and a high sprayer", _PAINT)
_reg("implement", implement, IMPLEMENTS, ("farm", "implement"),
     "what hitches on behind a tractor, from the plough to the baler", _PAINT)
_reg("trailer", trailer, TRAILERS, ("farm", "trailer"), "farm trailers, tankers and spreaders",
     dict(_PAINT, loaded=Param(True, doc="grain or bales aboard (grain and bale trailers)")))
_reg("horse", horse, HORSE, ("farm", "implement"), "field tools for a team of horses")
_reg("equipment", equipment, EQUIPMENT, ("farm", "prop"),
     "irrigation, grain, dairy, livestock and glasshouse equipment",
     {"spans": Param(2, 1, 6, "spans of the irrigation pivot"),
      "length": Param(12.0, 4.0, 40.0, "the polytunnel's length in metres")})
register("farming", "produce", produce, PRODUCE, ("farm", "prop"), LAYOUT, doc="bales, heaps and crates")
register("farming", "field", field, FIELDS, ("farm", "tile", "ground"), LAYOUT,
         doc="8 m field tiles, their rows along z")
register("farming", "patch", patch, PATCHES, ("farm", "scatter"), LAYOUT, doc="farmland at work on 8 m tiles",
         params={"size": Param(32.0, 16.0, 96.0, "side of the square in metres (8 m steps)")})
