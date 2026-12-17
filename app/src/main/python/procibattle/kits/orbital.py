"""Orbitals you can walk through and land in, from the plans of
procibattle.orbitalplan (atlas "ship"): octagonal decks with a hangar open
to space at the front, landing pads on its floor, docking airlocks on the
flanks.

  walkable/orbital  outpost: two decks round a small bay (one pad for a
             fighter); station: three decks round a bay three decks tall
             (one large pad, a shuttle fits) with cargo, engineering, the
             reactor and the armory; the concourse with docking airlocks,
             a market, the mess, the medbay, labs; cabins, the combat
             information centre and the command deck; depot: a wide bay
             of four pads, cargo bays and fuel stores; habitat: three
             decks of cabins, hydroponics, a park, a market; derelict: the
             station abandoned (dead lights, rust, debris).
  orbital/furniture  this kit's pieces on their own (grow_rack,
             planter_tree, market_stall, fuel_cart, docking_clamp).

The hull takes the look of a fleet style (procibattle.fleet.STYLES:
plated, sleek, grown, augmented, lattice, crescent), so a race's orbital
matches its ships. y = 0 is the hangar floor; the mouth faces +z:

    m = registry.build("walkable/orbital", "station", 1, look="sleek")
    m.meta["orbital"]["pads"]         # where ships set down: pos, size, class
    m.meta["spots"]["approach"]       # out in front of the mouth, facing in
    m.meta["spots"]["dock_0"]         # the end of a docking collar
    walkable.cutaway(m, 1)            # the concourse deck, those above off

The bay's mouth has no wall and no collider: field emitters along its
sill and lintel (part "bay_field") mark where a game may draw a force
field. Names and marks on the hull are invented.
"""

import functools
import math

from .. import assembly as asm
from .. import orbitalplan as OP
from .. import plan as P
from ..mesh import Mesh, box, compose, cylinder, rot_y, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import interiors as I
from . import ship as S
from . import spaceship as SS
from . import walkable as W

LAYOUT = "ship"
C = P.C
T = I.THICK

# a fleet style's hull: outer plating, trim, the lights' colour
LOOKS = {
    "plated": dict(hull="hull_plate", trim="hull_plate_dark", lamp="lamp_white"),
    "sleek": dict(hull="hull_white", trim="chrome", lamp="holo"),
    "grown": dict(hull="hull_green", trim="dark_wood", lamp="glow"),
    "augmented": dict(hull="hull_grey", trim="gunmetal", lamp="lamp_red"),
    "lattice": dict(hull="hull_black", trim="gunmetal", lamp="engine_glow"),
    "crescent": dict(hull="hull_white", trim="gold", lamp="holo"),
}


# --------------------------------------------------------------------------- furniture

def grow_rack():
    """Hydroponic trays three high under lamp strips (a wall piece)."""
    m = Mesh()
    for x in (-0.95, 0.95):
        m.merge(box(0.06, 2.2, 0.06, "gunmetal", center=(x, 1.1, 0.06)))
        m.merge(box(0.06, 2.2, 0.06, "gunmetal", center=(x, 1.1, 0.74)))
    for y in (0.35, 1.05, 1.75):
        m.merge(box(1.9, 0.14, 0.7, {"top": "dirt", "default": "plastic_grey"}, center=(0.0, y, 0.4)))
        for k in range(5):
            m.merge(box(0.28, 0.26, 0.28, "leaves", center=(-0.76 + k * 0.38, y + 0.2, 0.4)))
        m.merge(box(1.8, 0.04, 0.12, "light_panel", center=(0.0, y + 0.6, 0.4)))
    return m


def planter_tree():
    """A tree in a raised planter (the park)."""
    m = Mesh()
    m.merge(box(1.6, 0.5, 1.6, {"top": "dirt", "default": "hull_plate_dark"}, center=(0.0, 0.25, 0.0)))
    m.merge(cylinder(0.12, 0.16, 1.8, "dark_wood", 7, "y", (0.0, 1.4, 0.0)))
    for (x, y, z, s) in ((0.0, 2.4, 0.0, 1.3), (0.35, 2.1, 0.2, 0.8), (-0.3, 2.2, -0.25, 0.9)):
        m.merge(box(s, s * 0.8, s, "leaves", center=(x, y, z)))
    return m


def market_stall():
    """A trader's stall: a counter, a canopy on posts, crates of wares."""
    m = Mesh()
    m.merge(box(1.8, 0.95, 0.7, {"top": "countertop", "default": "hull_plate_dark"}, center=(0.0, 0.475, 0.0)))
    for x in (-0.85, 0.85):
        m.merge(box(0.06, 2.3, 0.06, "gunmetal", center=(x, 1.15, -0.3)))
    m.merge(box(2.0, 0.06, 1.2, "tarp_blue", center=(0.0, 2.3, 0.0)))
    for k, mat in enumerate(("crate", "sacks", "container_red")):
        m.merge(box(0.4, 0.3, 0.4, mat, center=(-0.55 + k * 0.55, 1.1, 0.0)))
    m.merge(box(0.5, 0.35, 0.05, "screen", center=(0.0, 1.9, -0.32)))
    return m


def fuel_cart():
    """A fuel bowser for the hangar: a tank on a wheeled frame, a hose."""
    m = Mesh()
    m.merge(box(1.2, 0.3, 2.2, "hazard", center=(0.0, 0.4, 0.0)))
    m.merge(cylinder(0.5, 0.5, 1.8, "hull_plate", 10, "z", (0.0, 1.05, 0.0)))
    for x in (-0.55, 0.55):
        for z in (-0.8, 0.8):
            m.merge(cylinder(0.25, 0.25, 0.16, "rubber", 8, "x", (x, 0.25, z)))
    m.merge(cylinder(0.05, 0.05, 1.2, "rubber", 6, "y", (0.5, 1.0, 1.0)))
    return m


def docking_clamp():
    """A docking clamp: an arm folded against the collar, a lamp."""
    m = Mesh()
    m.merge(box(0.4, 0.4, 0.4, "gunmetal", center=(0.0, 0.2, 0.0)))
    m.merge(box(0.2, 0.2, 1.0, "hull_plate_dark", center=(0.0, 0.3, 0.6)))
    m.merge(box(0.3, 0.3, 0.2, "hazard", center=(0.0, 0.3, 1.1)))
    m.merge(box(0.1, 0.1, 0.1, "lamp_amber", center=(0.0, 0.48, 0.0)))
    return m


FURNITURE = {f.__name__: f for f in (grow_rack, planter_tree, market_stall, fuel_cart, docking_clamp)}
PIECES = sorted(FURNITURE)


@functools.lru_cache(maxsize=None)
def _piece(name):
    if name in FURNITURE:
        return S._one(f"orbital_{name}", FURNITURE[name]())
    return SS._piece(name)


def _use(p, *names):
    for n in names:
        if n not in S.OLD and (n, 0) not in p.cache:
            p.register(n, _piece(n))


# --------------------------------------------------------------------------- rooms

def _f_hangar(p, w, d, rng):
    """Racks and suit lockers along the side walls, a fuel cart: the middle
    stays clear for the pads."""
    _use(p, "cargo_rack", "suit_rack", "fuel_cart", "space_crate")
    for k, side in enumerate(("w", "e")):
        p.wall("cargo_rack", side, -d / 2 + 2.0, k=k)
        p.wall("suit_rack", side, -d / 2 + 4.6, k=k)
    p.free("fuel_cart", (-w / 2 + 1.0, -d / 2 + 2.0), 0.0)
    p.free("space_crate", (w / 2 - 1.0, -d / 2 + 1.0), 0.3)


def _f_market(p, w, d, rng):
    _use(p, "market_stall", "vending", "space_crate")
    n = max(1, int((w - 1.0) // 2.4))
    for k in range(n):
        x = -w / 2 + 1.6 + k * 2.4
        if x < w / 2 - 1.0:
            p.wall("market_stall", "n", x, k=k % 3)
    p.wall("vending", "e" if w > 3 else "s", 0.0)
    p.free("space_crate", (w / 4, d / 4), rng.uniform(-0.3, 0.3))


def _f_concourse(p, w, d, rng):
    _use(p, "vending", "plant", "passenger_seat")
    for k in range(max(1, int(w // 6))):
        x = -w / 2 + 3.0 + k * 6.0
        p.wall("vending" if k % 2 == 0 else "plant", "n", x, k=k % 3)


def _f_hydroponics(p, w, d, rng):
    _use(p, "grow_rack", "life_support_unit")
    for k, side in enumerate(("w", "e")):
        for t in range(max(1, int((d - 1.0) // 2.2))):
            p.wall("grow_rack", side, -d / 2 + 1.5 + t * 2.2, k=(t + k) % 3)
    p.wall("life_support_unit", "n", 0.0)


def _f_park(p, w, d, rng):
    _use(p, "planter_tree", "mess_bench", "plant")
    for t in range(max(1, int((d - 1.0) // 3.5))):
        z = -d / 2 + 2.0 + t * 3.5
        p.free("planter_tree", (0.0, z), rng.uniform(0, math.pi), k=t % 3)
        if z + 1.8 < d / 2:
            p.free("mess_bench", (0.0, z + 1.8), 0.0, k=t % 3)


def _f_fuel_store(p, w, d, rng):
    _use(p, "fuel_tank")
    for k in range(max(1, int((w - 0.6) // 1.8))):
        for t in range(max(1, int((d - 0.6) // 2.0))):
            p.free("fuel_tank", (-w / 2 + 1.2 + k * 1.8, -d / 2 + 1.2 + t * 2.0), k=(k + t) % 3)


def _f_maintenance(p, w, d, rng):
    _use(p, "life_support_unit", "cargo_rack")
    if w * d >= 4:
        p.wall("life_support_unit" if rng.random() < 0.5 else "cargo_rack", "n" if w >= d else "w", 0.0)


FILLS = dict(SS.FILLS, hangar=_f_hangar, hangar_gallery=None, market=_f_market, concourse=_f_concourse,
             hydroponics=_f_hydroponics, park=_f_park, fuel_store=_f_fuel_store, maintenance=_f_maintenance)
FILLS = {k: v for k, v in FILLS.items() if v is not None}


def style_for(kind="station", seed=0, decay=None, look="plated"):
    """The walkable builder's style for an orbital: the spaceships', its
    outside walls plated in the look's hull."""
    st = SS.style_for("derelict" if kind == "derelict" else kind, seed, decay)
    dead = st["decay"] >= 0.5
    fills = dict(FILLS)
    if dead:
        fills = {k: SS._ruined(v, st["decay"]) for k, v in fills.items()}
    elif st["decay"] > 0:
        fills = {k: (SS._ruined(v, st["decay"]) if H.rng_for("orbital-decay", k, seed).random() < st["decay"] else v)
                 for k, v in fills.items()}
    st["fills"] = fills
    st["floor"] = dict(st["floor"], hangar="tread_plate", hangar_gallery="grate_floor", concourse="floor_tile",
                       market="floor_tile", hydroponics="grate_floor", park="grass", fuel_store="tread_plate",
                       maintenance="grate_floor")
    if dead:
        st["floor"]["park"] = "dirt"
    st["inner_by"] = dict(st["inner_by"], hangar="bulkhead_dark" if not dead else "rust",
                          hangar_gallery="bulkhead_dark" if not dead else "rust",
                          maintenance="pipe_run" if not dead else "grime", fuel_store="bulkhead_dark")
    st["ceiling_by"] = dict(st["ceiling_by"], hangar="pipe_run", maintenance="pipe_run")
    st["light_by"] = dict(st["light_by"], maintenance=None)
    st["outer"] = [["rust" if dead else LOOKS[look]["hull"]] for _ in range(6)]
    return st


# --------------------------------------------------------------------------- outside

def _octagon(prog, out):
    return OP.outline(prog, out)


def _pads(rect, height):
    """Landing pads on the hangar floor: one large one (a shuttle) in a bay
    big enough, else small ones (fighters, pods) in a grid. [(x, z, w, d, cls)]"""
    i0, j0, i1, j1 = rect
    wm, dm = (i1 - i0) * C, (j1 - j0) * C
    out = []
    if wm >= 16 and dm >= 22 and height >= 9.0:
        return [(0.0, 0.0, min(wm - 2.0, 16.0), min(dm - 2.0, 22.0), "large")]
    nx, nz = max(1, int(wm // 10)), max(1, int(dm // 10.5))
    pw, pd = wm / nx, dm / nz
    for a in range(nx):
        for b in range(nz):
            out.append(((a + 0.5) * pw - wm / 2, (b + 0.5) * pd - dm / 2, pw - 0.6, pd - 0.6, "small"))
    return out


def _pad_marks(cx, cz, w, d, y, lamp):
    m = Mesh()
    s = 0.25
    for z in (cz - d / 2 + s / 2, cz + d / 2 - s / 2):
        m.merge(box(w, 0.02, s, "hazard", center=(cx, y + 0.01, z)))
    for x in (cx - w / 2 + s / 2, cx + w / 2 - s / 2):
        m.merge(box(s, 0.02, d - 2 * s, "hazard", center=(x, y + 0.01, cz)))
    r = min(w, d) * 0.3
    for k in range(12):         # a ring of yellow dashes round the middle
        a = k * math.pi / 6
        m.merge(box(0.9, 0.02, 0.18, "paint_yellow").transformed(
            compose(translate(cx + math.cos(a) * r, y + 0.012, cz + math.sin(a) * r), rot_y(-a + math.pi / 2))))
    m.merge(box(0.2, 0.02, min(w, d) * 0.35, "paint_yellow", center=(cx, y + 0.012, cz)))
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.merge(box(0.3, 0.08, 0.3, lamp, center=(cx + sx * (w / 2 - 0.3), y + 0.04, cz + sz * (d / 2 - 0.3))))
    return m


def _collar(x, y, z, sgn, trim, lamp):
    """A docking collar round a hatch on the east (sgn 1) or west face: a
    square tunnel out from the wall, clamps, lights. (mesh, its boxes)."""
    m = Mesh()
    ln, wi, hi = 1.6, I.DOOR_W + 0.5, I.DOOR_H + 0.4
    xc = x + sgn * ln / 2
    boxes = []
    for (cy, sy, cz, sz) in ((y - 0.15, 0.3, z, wi + 0.6), (y + hi + 0.15, 0.3, z, wi + 0.6),
                             (y + hi / 2, hi, z - wi / 2 - 0.15, 0.3), (y + hi / 2, hi, z + wi / 2 + 0.15, 0.3)):
        m.merge(box(ln, sy, sz, {"default": "hull_plate_dark", "top": "tread_plate"}, center=(xc, cy, cz)))
        boxes.append(((xc - ln / 2, cy - sy / 2, cz - sz / 2), (xc + ln / 2, cy + sy / 2, cz + sz / 2)))
    xe = x + sgn * ln
    for (cy, sy, cz, sz) in ((y - 0.3, 0.12, z, wi + 1.0), (y + hi + 0.3, 0.12, z, wi + 1.0),
                             (y + hi / 2, hi + 0.7, z - wi / 2 - 0.4, 0.12),
                             (y + hi / 2, hi + 0.7, z + wi / 2 + 0.4, 0.12)):
        m.merge(box(0.2, sy, sz, "hazard", center=(xe, cy, cz)))
    for cz in (z - wi / 2 - 0.4, z + wi / 2 + 0.4):
        m.merge(box(0.2, 0.2, 0.2, lamp, center=(xe + sgn * 0.12, y + hi + 0.3, cz)))
    clamp = docking_clamp()
    for cy in (y - 0.4, y + hi + 0.4):
        m.merge(clamp.transformed(compose(translate(xe - sgn * 0.3, cy - 0.3, z), rot_y(sgn * math.pi / 2))))
    m.merge(box(ln, 0.04, wi, "tread_plate", center=(xc, y + 0.02, z)))
    return m, boxes


def _solar(prog, y, look, rng, dead):
    """Two solar wings on a boom out from the back face."""
    m = Mesh()
    Z = prog["rows"] * C / 2 + T
    boom = 6.0
    m.merge(box(0.5, 0.5, boom, look["trim"], center=(0.0, y, -Z - boom / 2)))
    m.merge(cylinder(0.6, 0.6, 0.8, "gunmetal", 10, "z", (0.0, y, -Z - boom)))
    span = prog["cols"] * C * 0.55
    for s in (-1, 1):
        m.merge(box(span, 0.12, 0.2, "gunmetal", center=(s * (0.6 + span / 2), y, -Z - boom)))
        for k in range(3):
            if dead and rng.random() < 0.45:
                continue                  # torn off
            xc = s * (1.2 + (k + 0.5) * (span - 0.6) / 3)
            m.merge(box((span - 0.6) / 3 - 0.2, 0.06, 3.2, {"top": "solar", "bottom": "gunmetal",
                                                             "default": "gunmetal"},
                        center=(xc, y, -Z - boom)))
    return m


def _roof_kit(prog, y, look, rng, dead):
    m = Mesh()
    X, Z = prog["cols"] * C / 2, prog["rows"] * C / 2
    # a mast and its beacon, a dish, a comms block, vents
    mx, mz = rng.uniform(-X * 0.3, X * 0.3), -Z * 0.55
    m.merge(cylinder(0.18, 0.12, 6.0, look["trim"], 8, "y", (mx, y + 3.0, mz)))
    for k in range(3):
        m.merge(box(1.6 - k * 0.4, 0.08, 0.08, "gunmetal", center=(mx, y + 2.0 + k * 1.3, mz)))
    m.merge(box(0.3, 0.3, 0.3, "gunmetal" if dead else "lamp_red", center=(mx, y + 6.15, mz)))
    m.merge(SS._dish(-mx * 0.5 + X * 0.35, y, Z * 0.1, 1.8))
    m.merge(box(3.0, 1.2, 2.0, {"default": look["trim"], "top": "vent"}, center=(-X * 0.4, y + 0.6, -Z * 0.2)))
    for k in range(4):
        m.merge(box(1.0, 0.5, 1.0, "vent", center=(X * 0.4 - k * 1.6, y + 0.25, Z * 0.55)))
    return m


def _beacons(prog, y, dead):
    """Running lights round the octagon's corners: red to port (-x), green to starboard."""
    m = Mesh()
    for x, z in _octagon(prog, T + 0.35):
        m.merge(box(0.3, 0.3, 0.3, "gunmetal" if dead else ("lamp_red" if x < 0 else "lamp_green"), center=(x, y, z)))
    return m


# --------------------------------------------------------------------------- the orbital

def orbital_plan(variant="station", seed=0):
    return OP.generate(variant, seed)


def orbital(variant="station", seed=0, furnished=True, decay=-1.0, look="plated"):
    """A walkable, landable orbital (see the module docstring)."""
    p = orbital_plan(variant, seed)
    prog = OP.PROGRAMS[variant]
    lk = LOOKS[look]
    st = style_for(variant, seed, decay, look)
    dead = st["decay"] >= 0.5
    rng = H.rng_for("orbital", variant, seed)
    m = W.build(p, st, seed, furnished=furnished, roof=False, name=f"walkable_orbital_{variant}_{seed}")
    S._sink_caps(m, p)
    top_f = len(p.floors) - 1
    y_top = p.floors[top_f]["y"] + p.floors[top_f]["height"]
    hull_mat = "rust" if dead else lk["hull"]
    # the belly and the roof: octagonal plates over the walls' tops and under the lowest deck
    belly, roof = Mesh(), Mesh()
    pts = _octagon(prog, T + 0.15)
    with uv_density(1.0):
        W._prism(belly, pts, -1.0, -W.SLAB - 0.005, "heat_tiles")
        W._prism(belly, _octagon(prog, T + 0.35), -0.45, -0.2, lk["trim"])
        W._prism(roof, pts, y_top - 0.005, y_top + 0.6, hull_mat)
        W._prism(roof, _octagon(prog, T + 0.35), y_top + 0.1, y_top + 0.35, lk["trim"])
    X, Z = prog["cols"] * C / 2 + T + 0.15, prog["rows"] * C / 2 + T + 0.15
    asm.box_collider(m, "hull", (-X, -1.0, -Z), (X, -W.SLAB, Z))
    asm.box_collider(m, "roof_hull", (-X, y_top, -Z), (X, y_top + 0.6, Z))
    m.add("hull", belly)
    m.add("roof_hull", roof)
    m.add("roof_fittings", _roof_kit(prog, y_top + 0.6, lk, rng, dead))
    m.add("solar_arrays", _solar(prog, y_top * 0.5, lk, rng, dead))
    m.add("beacons", _beacons(prog, -0.6, dead))
    m.add("roof_beacons", _beacons(prog, y_top + 0.35, dead))
    # the bay's mouth: a hazard-striped frame, field emitters on sill and lintel
    hg = p.meta["hangar"]
    i0, j0, i1, j1 = hg["rect"]
    bay_top = p.floors[hg["decks"][-1]]["y"] + p.floors[hg["decks"][-1]]["height"]
    mx0, mx1 = p.x(i0) - C / 2, p.x(i1 - 1) + C / 2
    zf = p.z(p.rows - 1) + C / 2
    frame, field = Mesh(), Mesh()
    for x in (mx0 - 0.25, mx1 + 0.25):
        frame.merge(box(0.5, bay_top, 0.8, {"default": lk["trim"], "front": "hazard"},
                        center=(x, bay_top / 2, zf + 0.2)))
        asm.box_collider(m, "bay_frame", (x - 0.25, 0.0, zf - 0.2), (x + 0.25, bay_top, zf + 0.6))
    frame.merge(box(mx1 - mx0 + 1.0, 0.5, 0.8, {"default": lk["trim"], "front": "hazard"},
                    center=((mx0 + mx1) / 2, bay_top - 0.25, zf + 0.2)))
    frame.merge(box(mx1 - mx0, 0.12, 0.6, "hazard", center=((mx0 + mx1) / 2, 0.06 - W.SLAB, zf + 0.3)))
    em = "dead_panel" if dead else "holo"
    field.merge(box(mx1 - mx0, 0.12, 0.12, em, center=((mx0 + mx1) / 2, 0.06, zf + 0.55)))
    field.merge(box(mx1 - mx0, 0.12, 0.12, em, center=((mx0 + mx1) / 2, bay_top - 0.56, zf + 0.55)))
    m.add("bay_frame", frame)
    m.add("bay_field", field)
    # landing pads
    hx = (mx0 + mx1) / 2
    hz = (p.z(j0) - C / 2 + zf) / 2
    pads = _pads(hg["rect"], bay_top)
    marks = Mesh()
    pad_meta = []
    for k, (px, pz, pw, pd, cls) in enumerate(pads):
        marks.merge(_pad_marks(hx + px, hz + pz, pw, pd, 0.0, "dead_panel" if dead else "lamp_amber"))
        pad_meta.append({"pos": [round(hx + px, 3), 0.0, round(hz + pz, 3)], "size": [round(pw, 3), round(pd, 3)],
                         "class": cls, "clear": round(bay_top - 0.6, 3)})
        m.meta["spots"][f"pad_{k}"] = [[round(hx + px, 3), 0.0, round(hz + pz, 3), round(math.pi, 4)]]
    m.add("f0_pads", marks)
    # docking collars round the airlocks' outer hatches
    collars = Mesh()
    docks = []
    for k, dk in enumerate(p.meta["docks"]):
        f, c, side = dk["floor"], tuple(dk["cell"]), dk["side"]
        ex, ey, ez = p.edge(f, c, side)
        sgn = 1 if side == "e" else -1
        mesh, boxes = _collar(ex + sgn * T, ey, ez, sgn, lk["trim"], "dead_panel" if dead else lk["lamp"])
        collars.merge(mesh)
        for lo, hi in boxes:
            asm.box_collider(m, "collars", lo, hi)
        end = [round(ex + sgn * (T + 1.6 + 0.6), 3), round(ey, 3), round(ez, 3), round(-sgn * math.pi / 2, 4)]
        inside = [round(ex - sgn * 0.6, 3), round(ey, 3), round(ez, 3), round(sgn * math.pi / 2, 4)]
        m.meta["spots"][f"dock_{k}"] = [end]
        m.meta["spots"].setdefault("hatch", []).append(inside)
        docks.append({"floor": f, "side": side, "outside": end, "inside": inside})
    m.add("collars", collars)
    # where to come in: the mouth, from space and on foot
    m.meta["spots"]["entrance"] = [[round(hx, 3), 0.0, round(zf - 1.5, 3), round(math.pi, 4)]]
    m.meta["spots"]["approach"] = [[round(hx, 3), round(bay_top / 2, 3), round(zf + 30.0, 3), round(math.pi, 4)]]
    W._to_layout(m, LAYOUT)
    m.meta["variant"] = variant
    m.meta["orbital"] = {
        "kind": variant, "look": look, "decks": len(p.floors), "decay": st["decay"],
        "size": [round(2 * X, 3), round(y_top + 1.6, 3), round(2 * Z, 3)],
        "hangar": {"rect": [round(mx0, 3), round(p.z(j0) - C / 2, 3), round(mx1, 3), round(zf, 3)],
                   "decks": list(hg["decks"]), "height": round(bay_top, 3),
                   "mouth": {"x0": round(mx0, 3), "x1": round(mx1, 3), "y0": 0.0, "y1": round(bay_top - 0.5, 3),
                             "z": round(zf, 3)}, "field": True},
        "pads": pad_meta, "docks": docks}
    return m


def furniture(variant="grow_rack", seed=0):
    return S._one(f"orbital_{variant}_{seed}", FURNITURE[variant]())


register("walkable", "orbital", orbital, OP.ORBITAL_KINDS,
         ("walkable", "orbital", "station", "interior", "space", "scifi"), LAYOUT, clips=S._clips(orbital),
         params={"furnished": Param(True, doc="put the furniture in"),
                 "decay": Param(-1.0, -1.0, 1.0, "how run down (0 to 1; -1: the variant's own)"),
                 "look": Param("plated", doc="the hull of a fleet style (procibattle.fleet)", choices=list(LOOKS))})
register("orbital", "furniture", furniture, PIECES, ("furniture", "orbital", "interior", "scifi"), LAYOUT)
