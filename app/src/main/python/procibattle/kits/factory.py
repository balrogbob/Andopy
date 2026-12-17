"""Factory: belts and machines for procibattle.factory, in the "folk" atlas (iron, brass, rubber and
stone: a workshop look that sits beside the work kit):

  factory/belt     belt and fast_belt, one 1 m tile carrying toward +Z, `shape` straight, left or right
                   (a corner fed from its left, +X, or its right, -X). The slats (not the band they
                   sit on) are a part, "track", with a joint: slide it along Z (straight) or turn it
                   about the corner (corners) by meta["slat"] * the belt's progress to make it run.
                   meta["top"] is the height items ride at; meta["speed"] the belt's tiles a second.
  factory/machine  drill, furnace, assembler (2 x 2 tiles), crate, hopper, splitter (1 x 1), facing +Z:
                   they put what they make out of their front edge (a yellow chevron marks it). Spinning
                   parts (a drill's bit, an assembler's gears, a splitter's paddle) have joints with
                   "spin" (radians a second at work); a furnace has a fire when `lit`. Clips idle and work.

  factory/rail     a rail tile: `shape` straight (along Z) or corner (a quarter turn joining the -Z edge
                   and the +X edge; turn it by procibattle.factory's rail_shape() dir * 90 degrees).
                   meta["top"] is the rails' top; walkable.
  factory/cart     a mine cart heading +Z, its wheels on rails at meta["top"]: parts wheel_0..3 spin
                   (joints), `load` (0..1) heaps ore in its tub, meta["seat"] is where a rider stands.
                   Clips idle and work (rolling).

Every model's meta has "piece" (its procibattle.factory piece), "tiles" (width, depth), "label" and, on
machines, sockets "out" (the front) and "in" (the sides and back).
"""

import math

from .. import assembly as asm
from .. import beast
from .. import factory as F
from ..mesh import Mesh, box, compose, cylinder, rot_x, rot_y, rot_z, sphere, translate
from ..registry import Param, register
from .items import hoop, rng_for
from .work import _collider, _finish, _fire, _joint, _legs, _model, _wheel

TAU = 2 * math.pi
TOP = 0.22             # the belt's surface
SLAT = 0.25            # metres between slats on a straight belt
SHAPES = ("straight", "left", "right")
MACHINES = list(F.MACHINES)
RAIL_TOP = 0.12        # the rails' top
GAUGE = 0.5            # metres between the rails


def rot_z_q():
    """A quarter turn about Z: lays an X-axis wheel flat... (a gear round the bit's shaft)."""
    from ..mesh import rot_z
    return rot_z(math.pi / 2)


def _placed(mesh, x, z, yaw=0.0):
    """mesh turned by yaw (its +Z to the heading) and moved to (x, z)."""
    return mesh.transformed(compose(translate(x, 0.0, z), rot_y(yaw)))


# =========================================================================== belts

def _straight(m, rail):
    b = m.parts["body"].mesh
    for sx in (-1, 1):
        b.merge(box(0.06, 0.12, 1.0, rail, center=(sx * 0.46, TOP - 0.04, 0.0)))
        for sz in (-1, 1):
            b.merge(box(0.05, TOP - 0.1, 0.05, "iron", center=(sx * 0.44, (TOP - 0.1) / 2, sz * 0.4)))
    b.merge(box(0.86, 0.03, 1.0, "gunmetal", center=(0.0, TOP - 0.04, 0.0)))
    for sz in (-1, 1):
        b.merge(cylinder(0.045, 0.045, 0.86, "iron", 8, "x", center=(0.0, TOP - 0.03, sz * 0.47)))
    b.merge(box(0.84, 0.012, 1.0, "rubber", center=(0.0, TOP - 0.015, 0.0)))   # the band; its slats run
    track = Mesh()
    for k in range(4):
        track.merge(box(0.82, 0.025, 0.05, "rubber", center=(0.0, 0.012, -0.5 + k * SLAT)))
    m.add("track", track, (0.0, TOP - 0.015, 0.0))
    _joint(m, "track", "z", 0.0, SLAT, kind="slide")
    m.meta["slat"] = SLAT


def _corner(m, rail, side):
    """A quarter turn round the front corner on the `side` (1: +X, left; -1: -X, right)."""
    b = m.parts["body"].mesh
    cx, cz = side * 0.5, 0.5

    def at(r, a):          # a point on the arc of radius r about the corner, and the heading there
        return cx - side * r * math.sin(a), cz - r * math.cos(a), math.atan2(-side * math.cos(a), math.sin(a))

    n = 6
    for k in range(n):
        a = (k + 0.5) / n * math.pi / 2
        for r, w, h, mat in ((0.04, 0.06, 0.12, rail), (0.96, 0.06, 0.12, rail), (0.5, 0.86, 0.03, "gunmetal")):
            x, z, yaw = at(r, a)
            seg = (math.pi / 2) / n * max(r, 0.5) + 0.03
            b.merge(_placed(box(w, h, seg, mat, center=(0.0, TOP - 0.04, 0.0)), x, z, yaw))
    for r, a in ((0.96, 0.0), (0.96, math.pi / 2), (0.1, math.pi / 4)):
        x, z, _ = at(r, a)
        b.merge(box(0.05, TOP - 0.1, 0.05, "iron", center=(x, (TOP - 0.1) / 2, z)))
    # the band, and its slats in a part pivoting on the corner (a slat's step turns it back to the start)
    step = math.pi / 2 / 4
    for k in range(n):
        a = (k + 0.5) / n * math.pi / 2
        x, z, yaw = at(0.5, a)
        b.merge(_placed(box(0.84, 0.012, (math.pi / 2) / n * 0.5 + 0.06, "rubber", center=(0.0, TOP - 0.015, 0.0)),
                        x, z, yaw))
    track = Mesh()
    for k in range(4):
        x, z, yaw = at(0.5, k * step)
        track.merge(_placed(box(0.82, 0.025, 0.05, "rubber", center=(0.0, 0.012, 0.0)), x - cx, z - cz, yaw))
    m.add("track", track, (cx, TOP - 0.015, cz))
    _joint(m, "track", "y", 0.0, side * step)
    m.meta["slat"] = side * step


def belt(variant="belt", seed=0, shape="straight"):
    """A belt tile carrying toward +Z; shape straight, left (fed from +X) or right (fed from -X)."""
    if shape not in SHAPES:
        raise ValueError(f"unknown belt shape {shape!r}: use one of {SHAPES}")
    rail = "paint_yellow" if variant == "fast_belt" else "rust"
    m = _model(f"{variant}_{shape}", "factory", piece=variant, shape=shape, tiles=[1, 1], label=F.PIECES[variant][0],
               top=TOP, speed=F.BELTS[variant])
    m.add("body", Mesh())
    if shape == "straight":
        _straight(m, rail)
    else:
        _corner(m, rail, 1 if shape == "left" else -1)
    m.meta["walkable"] = True
    m.meta["colliders"] = []
    return _finish(m)


def belt_clips(variant, seed=0, **params):
    return asm.joint_clips(lambda: belt(variant, seed, **params), 8, 8, "work")


# =========================================================================== machines

def _chevron(b, w, d, y=0.35):
    """The front's marks: a black plate, and a yellow arrow on the ground pointing out (+Z)."""
    b.merge(box(w * 0.5, 0.16, 0.03, "paint_black", center=(0.0, y, d / 2 + 0.01)))
    for sx in (-1, 1):
        bar = box(0.06, 0.02, 0.34, "paint_yellow", center=(0.0, 0.01, 0.0))
        b.merge(_placed(bar, sx * 0.11, d / 2 - 0.12, -sx * 0.75))


def _chute(b, d, y):
    """A short metal chute out of the front."""
    b.merge(box(0.36, 0.05, 0.4, "metal", center=(0.0, y, d / 2 + 0.05)))
    for sx in (-1, 1):
        b.merge(box(0.03, 0.12, 0.4, "metal", center=(sx * 0.18, y + 0.06, d / 2 + 0.05)))


def _machine_mesh(m, variant, rng, lit):
    b = m.parts["body"].mesh
    if variant == "drill":
        w = d = 1.9
        for sx in (-1, 1):
            for sz in (-1, 1):
                b.merge(box(0.12, 2.2, 0.12, "iron", center=(sx * 0.8, 1.1, sz * 0.8)))
        for sz in (-1, 1):            # an open frame: beams round the bit, low and high
            b.merge(box(1.9, 0.12, 0.14, "dark_wood", center=(0.0, 0.2, sz * 0.8)))
            b.merge(box(0.14, 0.12, 1.9, "dark_wood", center=(sz * 0.8, 0.2, 0.0)))
            b.merge(box(1.9, 0.1, 0.14, "iron", center=(0.0, 2.25, sz * 0.8)))
            b.merge(box(0.14, 0.1, 1.9, "iron", center=(sz * 0.8, 2.25, 0.0)))
        b.merge(box(0.6, 0.1, 1.9, "iron", center=(0.0, 2.25, 0.0)))
        b.merge(box(1.9, 0.08, 0.5, "dark_wood", center=(0.0, 0.55, -0.6)))          # the boiler's deck
        b.merge(box(0.5, 0.9, 0.5, "metal", center=(0.0, 2.75, 0.0), top=(0.6, 0.6)))
        b.merge(cylinder(0.32, 0.32, 0.9, "brass", 10, "x", center=(0.0, 1.1, -0.55)))  # the boiler
        b.merge(cylinder(0.08, 0.1, 1.4, "iron", 8, center=(0.5, 1.8, -0.6)))          # its stack
        bit = Mesh()
        bit.merge(cylinder(0.1, 0.1, 1.8, "steel", 8, center=(0.0, 0.0, 0.0)))
        for k in range(10):           # the flight: a spiral of blades
            a = k * TAU / 5
            bit.merge(box(0.42, 0.05, 0.08, "steel", center=(0.0, -0.8 + k * 0.13, 0.0)).transformed(rot_y(a)))
        bit.merge(beast.cone((0.0, -0.9, 0.0), (0.0, -1.2, 0.0), 0.14, "steel", 6))
        bit.merge(_wheel(0.3, 0.05, "brass", 8, "iron", axis="x").transformed(rot_z_q()))
        m.add("bit", bit, (0.0, 1.25, 0.15))
        _joint(m, "bit", "y", 0.0, TAU, spin=TAU * 1.5)
        _chute(b, d, 0.55)
        _chevron(b, w, d, 0.3)
        return w, d, 3.2
    if variant == "furnace":
        w = d = 1.9
        b.merge(box(1.9, 1.3, 1.9, "rock", center=(0.0, 0.65, 0.0)))
        b.merge(box(1.7, 0.6, 1.7, "rock", center=(0.0, 1.6, 0.0), top=(0.6, 0.6)))
        b.merge(cylinder(0.25, 0.22, 1.6, "rock", 8, center=(0.0, 2.4, -0.3)))
        b.merge(box(0.7, 0.55, 0.1, "coal", center=(0.0, 0.45, 0.93)))                 # the mouth
        b.merge(box(0.9, 0.08, 0.2, "iron", center=(0.0, 0.76, 0.95)))
        for sx in (-1, 1):                                                              # the feed chutes
            b.merge(box(0.12, 0.3, 0.5, "metal", center=(sx * 1.0, 1.0, 0.0), top=(1.0, 1.6)))
        _fire(m, (0.0, 0.25, 0.85), 0.2, lit)
        _chute(b, d, 0.3)
        _chevron(b, w, d, 1.0)
        return w, d, 3.2
    if variant == "assembler":
        w = d = 1.9
        for sx in (-1, 1):
            for sz in (-1, 1):
                b.merge(box(0.12, 1.8, 0.12, "dark_wood", center=(sx * 0.85, 0.9, sz * 0.85)))
        b.merge(box(1.9, 0.1, 1.9, "oak", center=(0.0, 0.8, 0.0)))
        b.merge(box(1.9, 0.1, 1.9, "dark_wood", center=(0.0, 1.85, 0.0)))
        b.merge(box(1.7, 0.06, 1.7, "dark_wood", center=(0.0, 0.2, 0.0)))
        for k, (x, r) in enumerate(((-0.45, 0.36), (0.18, 0.26))):
            g = _wheel(r, 0.05, "brass", spokes=8, hub="iron", axis="z")
            m.add(f"gear_{k}", g, (x, 1.3, -0.75))
            _joint(m, f"gear_{k}", "z", 0.0, TAU, spin=(1 if k == 0 else -1) * TAU * 0.36 / r)
        press = Mesh()
        press.merge(cylinder(0.05, 0.05, 0.7, "steel", 8, center=(0.0, 0.35, 0.0)))
        press.merge(box(0.4, 0.12, 0.4, "iron", center=(0.0, 0.0, 0.0)))
        m.add("press", press, (0.2, 1.2, 0.2))
        _joint(m, "press", "y", -0.25, 0.0, kind="slide")
        b.merge(box(0.5, 0.1, 0.5, "iron", center=(0.2, 0.9, 0.2)))                     # the die
        b.merge(cylinder(0.05, 0.05, 1.6, "copper", 6, "x", center=(0.0, 1.7, -0.88)))  # pipes
        b.merge(cylinder(0.05, 0.05, 0.9, "copper", 6, center=(0.88, 1.3, -0.88)))
        _chute(b, d, 0.82)
        _chevron(b, w, d, 0.5)
        return w, d, 1.95
    if variant == "crate":
        w = d = 0.9
        b.merge(box(0.9, 0.7, 0.9, "oak", center=(0.0, 0.35, 0.0)))
        for y in (0.08, 0.62):
            b.merge(box(0.92, 0.06, 0.92, "dark_wood", center=(0.0, y, 0.0)))
        for sx in (-1, 1):
            for sz in (-1, 1):
                b.merge(box(0.08, 0.72, 0.08, "dark_wood", center=(sx * 0.43, 0.36, sz * 0.43)))
        b.merge(box(0.8, 0.04, 0.8, "sacks", center=(0.0, 0.68, 0.0)))
        return w, d, 0.72
    if variant == "hopper":
        w = d = 0.9
        _legs(b, 0.8, 0.8, 0.8, "iron", 0.03)
        b.merge(cylinder(0.12, 0.45, 0.6, "metal", 8, center=(0.0, 1.1, 0.0), cap_mats=("metal", "coal")))
        b.merge(hoop(0.45, 0.035, "iron", y=1.41, sides=8))
        b.merge(cylinder(0.08, 0.08, 0.4, "metal", 6, center=(0.0, 0.7, 0.0)))
        b.merge(box(0.2, 0.04, 0.5, "metal", center=(0.0, 0.48, 0.3)))
        _chevron(b, w, d, 0.3)
        return w, d, 1.45
    if variant == "splitter":
        w = d = 0.96
        b.merge(box(0.96, 0.18, 0.96, "gunmetal", center=(0.0, 0.09, 0.0)))
        b.merge(box(0.9, 0.02, 0.9, "rubber", center=(0.0, 0.19, 0.0)))
        b.merge(cylinder(0.05, 0.05, 0.6, "iron", 6, center=(0.0, 0.45, 0.0)))
        pad = Mesh()
        pad.merge(box(0.7, 0.12, 0.04, "brass", center=(0.0, 0.0, 0.0)))
        pad.merge(box(0.04, 0.12, 0.7, "brass", center=(0.0, 0.0, 0.0)))
        m.add("paddle", pad, (0.0, 0.3, 0.0))
        _joint(m, "paddle", "y", 0.0, TAU, spin=TAU * 0.5)
        b.merge(sphere(0.07, "brass", 4, 6, center=(0.0, 0.78, 0.0)))
        _chevron(b, w, d, 0.12)
        return w, d, 0.85
    raise ValueError(f"unknown machine {variant!r}: use one of {MACHINES}")


def machine(variant="furnace", seed=0, lit=True):
    """A factory machine facing +Z (it puts things out of its front edge)."""
    rng = rng_for("factory-machine", variant, seed)
    lit = lit and variant == "furnace"
    label, tiles, cost, what = F.PIECES[variant]
    m = _model(f"{variant}_{seed}", "factory", piece=variant, tiles=list(tiles), label=label, lit=lit,
               cost=dict(cost), what=what)
    m.add("body", Mesh())
    w, d, h = _machine_mesh(m, variant, rng, lit)
    y = min(0.5, h / 2)
    asm.add_socket(m, "out", (0.0, y, d / 2), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), size=0.3, kind="item_out")
    for name, (x, z, nx, nz) in {"in_left": (w / 2, 0.0, 1.0, 0.0), "in_right": (-w / 2, 0.0, -1.0, 0.0),
                                 "in_back": (0.0, -d / 2, 0.0, -1.0)}.items():
        asm.add_socket(m, name, (x, y, z), (nx, 0.0, nz), (0.0, 1.0, 0.0), size=0.3, kind="item_in")
    if variant == "furnace":
        m.meta["recipes"] = sorted(F.recipes_for("furnace"))
    elif variant == "assembler":
        m.meta["recipes"] = sorted(F.recipes_for("assembler"))
    _collider(m, (-w / 2, 0.0, -d / 2), (w / 2, h, d / 2))
    return _finish(m)


def machine_clips(variant, seed=0, **params):
    return asm.joint_clips(lambda: machine(variant, seed, **params), 12, 12, "work")


# =========================================================================== rails and carts

def rail(variant="rail", seed=0, shape="straight"):
    """A rail tile: straight along Z, or a corner joining the -Z edge and the +X edge."""
    if shape not in ("straight", "corner"):
        raise ValueError(f"unknown rail shape {shape!r}: use straight or corner")
    m = _model(f"rail_{shape}", "factory", piece="rail", shape=shape, tiles=[1, 1], label=F.PIECES["rail"][0],
               top=RAIL_TOP)
    m.add("body", Mesh())
    b = m.parts["body"].mesh
    if shape == "straight":
        for k in range(4):
            b.merge(box(0.8, 0.05, 0.12, "dark_wood", center=(0.0, 0.025, -0.375 + k * 0.25)))
        for sx in (-1, 1):
            b.merge(box(0.05, 0.07, 1.0, "iron", center=(sx * GAUGE / 2, 0.085, 0.0)))
            b.merge(box(0.08, 0.02, 1.0, "steel", center=(sx * GAUGE / 2, RAIL_TOP - 0.01, 0.0)))
    else:
        cx, cz = 0.5, -0.5            # the turn's centre: the corner between its two edges
        n = 6

        def at(r, a):                 # a point at radius r, a from the -Z edge, and the heading there
            return cx - r * math.cos(a), cz + r * math.sin(a), math.atan2(math.sin(a), math.cos(a))

        for k in range(4):
            a = (k + 0.5) / 4 * math.pi / 2
            x, z, yaw = at(0.5, a)
            b.merge(_placed(box(0.8, 0.05, 0.12, "dark_wood", center=(0.0, 0.025, 0.0)), x, z, yaw))
        for r in (0.5 - GAUGE / 2, 0.5 + GAUGE / 2):
            for k in range(n):
                a = (k + 0.5) / n * math.pi / 2
                x, z, yaw = at(r, a)
                seg = (math.pi / 2) / n * r + 0.02
                b.merge(_placed(box(0.05, 0.07, seg, "iron", center=(0.0, 0.085, 0.0)), x, z, yaw))
                b.merge(_placed(box(0.08, 0.02, seg, "steel", center=(0.0, RAIL_TOP - 0.01, 0.0)), x, z, yaw))
    m.meta["walkable"] = True
    m.meta["colliders"] = []
    return _finish(m)


def cart(variant="cart", seed=0, load=0.0):
    """A mine cart heading +Z on rails; load (0..1) heaps ore in its tub."""
    rng = rng_for("factory-cart", variant, seed)
    m = _model(f"cart_{seed}", "factory", piece="cart", label="Cart", top=RAIL_TOP, cost=dict(F.CART_COST),
               capacity=F.CART_SIZE)
    m.add("body", Mesh())
    b = m.parts["body"].mesh
    r = 0.14
    y0 = RAIL_TOP + r                 # the axles
    b.merge(box(0.66, 0.06, 0.95, "iron", center=(0.0, y0 + 0.13, 0.0)))                   # the frame
    # the tub: open, its sides leaning out
    w, d, h, y1, t = 0.62, 0.86, 0.38, y0 + 0.16, 0.04
    b.merge(box(w - 0.04, t, d - 0.04, "rust", center=(0.0, y1 + t / 2, 0.0)))
    for sx in (-1, 1):
        side = box(t, h, d, "rust", center=(0.0, h / 2, 0.0), top=(1.0, 1.12))
        b.merge(side.transformed(compose(translate(sx * w / 2, y1, 0.0), rot_z(-sx * 0.12))))
    for sz in (-1, 1):
        end = box(w + 0.08, h, t, "rust", center=(0.0, h / 2, 0.0), top=(1.2, 1.0))
        b.merge(end.transformed(compose(translate(0.0, y1, sz * d / 2), rot_x(sz * 0.1))))
    for y, k in ((y1 + 0.1, 1.04), (y1 + h - 0.04, 1.2)):    # iron bands round the top and bottom
        for sx in (-1, 1):
            b.merge(box(0.03, 0.05, d * k, "iron", center=(sx * (w / 2 * k + 0.02), y, 0.0)))
        for sz in (-1, 1):
            b.merge(box(w * k + 0.06, 0.05, 0.03, "iron", center=(0.0, y, sz * (d / 2 * k + 0.01))))
    b.merge(box(0.05, 0.05, 0.25, "iron", center=(0.0, y0, 0.58)))                          # couplings
    b.merge(box(0.05, 0.05, 0.25, "iron", center=(0.0, y0, -0.58)))
    for k, (sx, sz) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
        m.add(f"wheel_{k}", _wheel(r, 0.04, "iron", 6, "iron", axis="x"), (sx * GAUGE / 2, y0, sz * 0.3))
        _joint(m, f"wheel_{k}", "x", 0.0, TAU, spin=F.CART_SPEED / r)
    if load > 0:
        heap = Mesh()
        mat = "coal" if rng.random() < 0.3 else "rock"
        for k in range(5):
            x, z = rng.uniform(-0.18, 0.18), rng.uniform(-0.28, 0.28)
            heap.merge(sphere(0.12 + 0.1 * load, mat, 4, 6, center=(x, 0.0, z)))
        m.add("load", heap, (0.0, y1 + 0.05 + 0.32 * min(1.0, load), 0.0))
    m.meta["seat"] = [0.0, round(y0 + 0.1, 3), 0.0]
    _collider(m, (-0.4, 0.0, -0.55), (0.4, y0 + 0.5, 0.55))
    return _finish(m)


def cart_clips(variant, seed=0, **params):
    return asm.joint_clips(lambda: cart(variant, seed, **params), 8, 8, "work")


register("factory", "rail", rail, ["rail"], ("factory", "rail", "track"), "folk",
         doc="rail tiles for carts: straight and corners", params={
             "shape": Param("straight", choices=["straight", "corner"], doc="straight, or a quarter turn")})
register("factory", "cart", cart, ["cart"], ("factory", "cart", "vehicle"), "folk", clips=cart_clips,
         doc="a mine cart on rails with spinning wheels and a load of ore", params={
             "load": Param(0.0, doc="how full it is, 0..1")})
register("factory", "belt", belt, list(F.BELTS), ("factory", "belt", "conveyor"), "folk", clips=belt_clips,
         doc="conveyor belt tiles (straight and corners) with running slats", params={
             "shape": Param("straight", choices=list(SHAPES), doc="straight, or a corner fed from the left/right")})
register("factory", "machine", machine, MACHINES, ("factory", "machine", "prop"), "folk", clips=machine_clips,
         doc="factory machines: drill, furnace, assembler, crate, hopper, splitter", params={
             "lit": Param(True, doc="the furnace's fire")})
