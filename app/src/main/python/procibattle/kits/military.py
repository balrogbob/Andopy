"""Military base kit: barracks, a round-roofed hut, a command post, a guard
tower, a checkpoint with a lifting boom, a pillbox, an earth-covered ammo
bunker, a radar station with a turning dish and a vehicle shed; perimeter
fences topped with razor wire, filled-basket barrier walls, sandbag walls,
wire entanglements and rows of concrete teeth (each any length); a jeep, a
covered truck, an eight-wheeled carrier, a tank and a towed gun with
turning turrets and lifting barrels; ammo crates, fuel drums, a camouflage
net, tents, bunks, lockers, a pop-up target, tank traps, a searchlight, a
generator, a radio mast and an obstacle wall; parade, dirt, grass, gravel,
asphalt, mud, sand and pad ground tiles and base, checkpoint, motor pool,
range and outpost patches (atlas layout "works"). Original designs: no
real vehicle is copied, there are no insignia or flags, and nothing
carries writing.

Models stand on y = 0 centred on the origin, fronts facing +z; meta has
height and footprint (radius). Buildings have "door" sockets at
meta["floor"]. Vehicles have meta["wheels"] (drive clip), a "driver"
socket and meta["seats"]; guns have a "turret" (about y) and a "gun"
(about x, negative lifts the barrel) joint and an "aim" clip, with a
"muzzle" socket. Runs go along +x from x = 0 with "end_a" / "end_b"
sockets. Ground tiles are 8 x 8 m, top surface at y = 0.05. Standard
library only.
"""

import math

from .. import assembly as asm
from .. import registry, scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, rot_x, rot_y, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import floor, meta_size
from .kitbash import on_x

LAYOUT = "works"
TAU = N.TAU
PAINTS = {"olive": "matte_olive", "woodland": "camo_woodland", "desert": "camo_desert"}


def _rng(*key):
    return N.rng_for("military", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _solid(m, part="body", shrink=0.95, top=None):
    lo, hi = m.parts[part].mesh.bounds()
    asm.box_collider(m, part, (lo[0] * shrink, 0.0, lo[2] * shrink),
                     (hi[0] * shrink, top if top is not None else hi[1], hi[2] * shrink))


def _panel(b, x, y, z, w, h, mat, facing=1.0, proud=0.03):
    """A flat picture (a door, a window) on a wall facing +z (facing 1) or -z (-1)."""
    zz = z + proud * facing
    b.poly([(x - w / 2, y, zz), (x + w / 2, y, zz), (x + w / 2, y + h, zz), (x - w / 2, y + h, zz)], mat,
           outward=(x, y + h / 2, zz - facing))


def _side_panel(b, x, y, z, w, h, mat, facing=1.0, proud=0.03):
    """The same on a wall facing +x or -x."""
    xx = x + proud * facing
    b.poly([(xx, y, z - w / 2), (xx, y, z + w / 2), (xx, y + h, z + w / 2), (xx, y + h, z - w / 2)], mat,
           outward=(xx - facing, y + h / 2, z))


def _paint(rng, paint):
    return PAINTS[paint] if paint in PAINTS else PAINTS[rng.pick(sorted(PAINTS))]


def sandbag(b, x, y, z, turn=0.0):
    """One filled sack, 0.6 x 0.16 x 0.35, long side along x before turning."""
    bag = sphere(0.3, "sandbag", 4, 8, (0.0, 0.0, 0.0), (1.0, 0.27, 0.58))
    b.merge(bag.transformed(translate(x, y + 0.08, z), rot_y(turn)))


def sandbag_row(b, x0, x1, z, rows=3, turn=0.0, at=(0.0, 0.0), y=0.0):
    """A wall of bags from x0 to x1 at z, stretcher bond, then turned and moved to `at`."""
    wall = Mesh()
    n = max(1, int(round((x1 - x0) / 0.58)))
    step = (x1 - x0) / n
    for r in range(rows):
        off = step / 2 if r % 2 else 0.0
        for k in range(n if not off else n - 1):
            sandbag(wall, x0 + step / 2 + k * step + off, r * 0.15, z)
    b.merge(wall.transformed(translate(at[0], y, at[1]), rot_y(turn)))


def _gable(b, hw, hd, y, rise, roof, end, eave=0.3):
    """A pitched roof with its ridge along x."""
    for sz in (-1, 1):
        b.poly([(-hw - eave, y - 0.15, sz * (hd + eave)), (hw + eave, y - 0.15, sz * (hd + eave)),
                (hw + eave, y + rise, 0.0), (-hw - eave, y + rise, 0.0)], roof, outward=(0.0, y - 1.0, 0.0))
    for sx in (-1, 1):
        b.poly([(sx * hw, y, -hd), (sx * hw, y, hd), (sx * hw, y + rise, 0.0)], end,
               outward=(0.0, y + rise / 3, 0.0))


def _half_barrel(b, L, r, mat, end, sides=12):
    """A half cylinder along x on the ground (a round-roofed hut), with flat ends."""
    pts = [(r * math.cos(math.pi * k / sides), r * math.sin(math.pi * k / sides)) for k in range(sides + 1)]
    for (z0, y0), (z1, y1) in zip(pts, pts[1:]):
        b.poly([(-L / 2, y0, z0), (L / 2, y0, z0), (L / 2, y1, z1), (-L / 2, y1, z1)], mat,
               outward=(0.0, 0.1, 0.0))
    for sx in (-1, 1):
        b.poly([(sx * L / 2, y, z) for z, y in pts], end, outward=(0.0, r / 3, 0.0))


def coil(L, r, y, z, mat="steel", pitch=0.3):
    """A coil of wire along +x from 0 to L: a cut-out tube for the barbs and a thin helix you can see from afar."""
    m = cylinder(r, r, L, "razor_wire", 8, "x", (L / 2, y, z))
    n = max(6, int(L / pitch * 6))
    pts = [(L * k / n, y + r * math.cos(TAU * k / 6), z + r * math.sin(TAU * k / 6)) for k in range(n + 1)]
    m.merge(N.limb(pts, [0.012] * len(pts), mat, 3, caps=False))
    return m


def _ladder(b, x, z, y0, y1, facing=1.0, mat="steel"):
    for s in (-1, 1):
        b.merge(box(0.05, y1 - y0, 0.05, mat, center=(x + s * 0.22, (y0 + y1) / 2, z + 0.12 * facing)))
    for k in range(int((y1 - y0) / 0.3)):
        b.merge(box(0.44, 0.03, 0.03, mat, center=(x, y0 + 0.2 + 0.3 * k, z + 0.12 * facing)))


def _rail(b, x0, z0, x1, z1, y, h=1.0, mat="steel"):
    """A guard rail from (x0, z0) to (x1, z1) on a floor at y."""
    L = math.hypot(x1 - x0, z1 - z0)
    a = -math.atan2(z1 - z0, x1 - x0)
    rail = Mesh()
    n = max(1, int(L / 1.5))
    for k in range(n + 1):
        rail.merge(box(0.05, h, 0.05, mat, center=(L * k / n, h / 2, 0.0)))
    for yy in (h, h / 2):
        rail.merge(box(L, 0.05, 0.05, mat, center=(L / 2, yy, 0.0)))
    b.merge(rail.transformed(translate(x0, y, z0), rot_y(a)))


def _lamp_head():
    """A searchlight drum facing +z on a yoke, its pivot at the origin."""
    head = Mesh()
    head.merge(cylinder(0.32, 0.36, 0.6, "gunmetal", 12, "z", (0.0, 0.0, 0.0), cap_mats=("glow", "gunmetal")))
    head.merge(cylinder(0.37, 0.37, 0.06, "steel", 12, "z", (0.0, 0.0, 0.3)))
    for s in (-1, 1):
        head.merge(box(0.05, 0.5, 0.1, "steel", center=(s * 0.42, -0.15, 0.0)))
    head.merge(box(0.9, 0.06, 0.12, "steel", center=(0.0, -0.4, 0.0)))
    return head


# --------------------------------------------------------------------------- buildings

BUILDINGS = ["barracks", "quonset", "command_post", "guard_tower", "checkpoint", "bunker", "ammo_bunker",
             "radar_station", "vehicle_shed"]


def building(variant="barracks", seed=0):
    """The base's buildings, fronts facing +z. checkpoint: a booth beside a
    boom that lifts in "raise" (joint on "boom"); guard_tower: a cabin on
    legs with a "lookout" socket and a searchlight that sweeps; bunker: a
    six-sided pillbox with "slit" sockets; radar_station: the "dish" turns
    in "spin"; vehicle_shed: open bays with "bay_k" sockets."""
    rng = _rng("building", variant, seed)
    m = _model(f"military_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    m.meta["floor"] = 0.0
    with uv_density(1.0):
        if variant == "barracks":
            w, d, h = rng.uniform(18.0, 24.0), 8.0, 3.2
            b.merge(box(w + 0.4, 0.4, d + 0.4, "concrete", center=(0.0, 0.2, 0.0)))
            b.merge(box(w, h, d, rng.pick(["concrete", "corrugated_alu"]), center=(0.0, 0.4 + h / 2, 0.0)))
            _gable(b, w / 2, d / 2, h + 0.4, 1.6, "corrugated_rust", "concrete")
            for sz in (-1, 1):
                for k in range(int(w / 3)):
                    x = -w / 2 + 1.5 + k * 3.0
                    if sz > 0 and abs(x) < 1.5:
                        continue
                    _panel(b, x, 1.6, sz * d / 2, 1.2, 1.1, "window_old", sz)
            _panel(b, 0.0, 0.4, d / 2, 1.2, 2.2, "locker_green")
            b.merge(box(2.0, 0.2, 1.0, "concrete", center=(0.0, 0.1, d / 2 + 0.7)))   # the step
            for s in (-1, 1):
                _side_panel(b, s * w / 2, 0.4, 0.0, 1.2, 2.2, "locker_green", s)
            asm.add_socket(m, "door", (0.0, 0.4, d / 2 + 0.2), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(floor=0.4, beds=int(w / 1.5))
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, h + 2.0, d / 2))
        elif variant == "quonset":
            L, r = rng.uniform(12.0, 16.0), 3.6
            b.merge(box(2 * r + 0.4, 0.15, L + 0.4, "concrete", center=(0.0, 0.075, 0.0)))
            body = Mesh()
            _half_barrel(body, L, r, "corrugated_alu", "corrugated_alu")
            for sx in (-1, 1):                                            # doors in both ends
                _side_panel(body, sx * L / 2, 0.0, 0.0, 2.6, 2.6, "shutter_door", sx)
                for sz in (-1, 1):
                    _side_panel(body, sx * L / 2, 1.2, sz * 2.0, 0.9, 0.8, "window_old", sx)
            b.merge(body.transformed(rot_y(math.pi / 2)))                 # turn so the doors face +z / -z
            asm.add_socket(m, "door", (0.0, 0.0, L / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "door_back", (0.0, 0.0, -L / 2 - 0.1), (0.0, 0.0, -1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-r * 0.9, 0.0, -L / 2), (r * 0.9, r, L / 2))
        elif variant == "command_post":
            w, d = 10.0, 8.0
            for k in range(2):                                            # two storeys
                b.merge(box(w, 3.0, d, "concrete_bunker", center=(0.0, 1.5 + 3.0 * k, 0.0)))
                for x in (-3.0, 3.0):
                    _panel(b, x, 1.2 + 3.0 * k, d / 2, 1.6, 1.0, "office_glass")
            H.flat_roof(b, -w / 2, -d / 2, w / 2, d / 2, 6.0, "roof_tar", 0.6, "concrete_bunker", "concrete")
            _panel(b, 0.0, 0.0, d / 2, 1.4, 2.3, "plate_bolted")
            for s in (-1, 1):                                             # sandbags round the door
                sandbag_row(b, -1.2, 1.2, 0.0, 4, math.pi / 2, (s * 1.3, d / 2 + 1.2))
            mast = (w / 2 - 1.2, d / 2 - 1.2)
            b.merge(cylinder(0.08, 0.04, 8.0, "steel", 6, "y", (mast[0], 10.0, -mast[1])))
            for k in range(3):
                b.merge(box(1.4 - 0.3 * k, 0.04, 0.04, "steel", center=(mast[0], 8.0 + 2.0 * k, -mast[1])))
            b.merge(cylinder(0.6, 0.6, 0.4, "gunmetal", 10, "y", (-2.5, 6.2, -1.5)))   # a roof dish base
            b.merge(S.lathe([(0.0, 0.0), (0.7, 0.25), (0.68, 0.28), (0.0, 0.05)], 12, "metal", follow=True)
                    .transformed(translate(-2.5, 6.45, -1.5)))
            asm.add_socket(m, "door", (0.0, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "radio", (mast[0], 14.0, -mast[1]), (0.0, 1.0, 0.0), part="body", kind="antenna")
            m.meta.update(floors=2, roof=6.0)
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2), (w / 2, 6.6, d / 2))
        elif variant == "guard_tower":
            h, s = rng.uniform(6.0, 8.0), 1.6
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * (s + 0.4), 0.0, sz * (s + 0.4)), (sx * s, h, sz * s)], [0.12, 0.1],
                                   "steel", 6))
                    b.merge(box(0.6, 0.3, 0.6, "concrete", center=(sx * (s + 0.4), 0.15, sz * (s + 0.4))))
            for k in range(1, 3):                                         # cross bracing
                y = h * k / 3
                for sz in (-1, 1):
                    b.merge(box(2 * s + 0.6, 0.08, 0.08, "steel", center=(0.0, y, sz * (s + 0.4 - 0.4 * k / 3))))
            b.merge(box(2 * s + 0.8, 0.2, 2 * s + 0.8, "tread_plate", center=(0.0, h + 0.1, 0.0)))
            cab = s + 0.3
            for sz in (-1, 1):                                            # low walls, open windows, posts
                b.merge(box(2 * cab, 1.0, 0.1, "matte_olive", center=(0.0, h + 0.7, sz * cab)))
                b.merge(box(0.1, 1.0, 2 * cab, "matte_olive", center=(sz * cab, h + 0.7, 0.0)))
                for sx in (-1, 1):
                    b.merge(box(0.1, 1.4, 0.1, "steel", center=(sx * cab, h + 1.9, sz * cab)))
            b.merge(N.cone(cab * 1.45, 1.1, h + 2.6, "corrugated_rust", 4).transformed(rot_y(math.pi / 4)))
            for sz in (-1, 1):
                sandbag_row(b, -cab + 0.5, cab - 0.5, sz * (cab - 0.3), 2, 0.0, (0.0, 0.0), h + 0.2)
            _ladder(b, 0.0, s + 0.42, 0.0, h + 0.2)
            head = _lamp_head()
            head.merge(cylinder(0.08, 0.08, 0.3, "steel", 6, "y", (0.0, -0.55, 0.0)))
            m.add("searchlight", head, (cab - 0.4, h + 2.3, cab - 0.4), parent="body")
            H.joint(m, "searchlight", "y", -1.2, 1.2)
            asm.add_socket(m, "lookout", (0.0, h + 0.2, 0.0), (0.0, 0.0, 1.0), part="body", kind="spot")
            asm.add_socket(m, "light", (cab - 0.4, h + 2.3, cab), (0.0, 0.0, 1.0), part="searchlight", kind="light")
            asm.add_socket(m, "door", (0.0, 0.0, s + 0.8), (0.0, 0.0, 1.0), part="body", kind="ladder")
            m.meta.update(lookout=round(h + 0.2, 2), climb=round(h + 0.2, 2))
            asm.box_collider(m, "body", (-s - 0.6, h, -s - 0.6), (s + 0.6, h + 1.2, s + 0.6))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    c = (sx * (s + 0.2), sz * (s + 0.2))
                    asm.box_collider(m, "body", (c[0] - 0.2, 0.0, c[1] - 0.2), (c[0] + 0.2, h, c[1] + 0.2))
        elif variant == "checkpoint":
            b.merge(box(2.4, 0.2, 2.4, "concrete", center=(-4.0, 0.1, 0.0)))
            for sx in (-1, 1):
                b.merge(box(0.12, 2.6, 2.2, "matte_olive", center=(-4.0 + sx * 1.04, 1.5, 0.0)))
                b.merge(box(2.2, 1.0, 0.12, "matte_olive", center=(-4.0, 0.7, sx * 1.04)))
                b.merge(box(2.2, 0.4, 0.12, "matte_olive", center=(-4.0, 2.6, sx * 1.04)))
                b.merge(box(2.0, 1.2, 0.04, "glass", center=(-4.0, 1.8, sx * 1.04)))
            b.merge(box(2.8, 0.25, 2.8, "concrete", center=(-4.0, 2.92, 0.0)))
            b.merge(cylinder(0.08, 0.08, 1.0, "steel", 6, "y", (-4.6, 3.5, -0.8)))
            b.merge(box(0.5, 1.0, 0.5, "hazard", center=(-2.4, 0.5, 0.0)))            # the boom post
            b.merge(box(0.4, 0.9, 0.4, "hazard", center=(4.6, 0.45, 0.0)))             # the rest on the far side
            for sx in (-1, 1):                                            # concrete blocks lining the lane
                for k in range(3):
                    z = -4.0 - 2.2 * k if k else -4.0
                    b.merge(box(0.6, 0.8, 2.0, "cast_concrete", center=(sx * 3.6, 0.4, z - 1.0)))
            boom = Mesh()
            boom.merge(box(6.8, 0.16, 0.16, "hazard", center=(3.4, 0.0, 0.0)))
            boom.merge(box(0.9, 0.5, 0.35, "gunmetal", center=(-0.45, 0.0, 0.0)))       # the counterweight
            m.add("boom", boom, (-2.4, 1.05, 0.0), parent="body")
            H.joint(m, "boom", "z", 0.0, 1.45)
            asm.add_socket(m, "gate", (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), part="body", kind="gate")
            asm.add_socket(m, "door", (-4.0, 0.2, 1.3), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(lane=[-3.0, 3.0], booth=[-4.0, 0.0])
            asm.box_collider(m, "body", (-5.2, 0.0, -1.2), (-2.8, 3.0, 1.2))
        elif variant == "bunker":
            r, h = 3.2, 2.2
            b.merge(cylinder(r + 0.6, r + 0.3, 0.5, "dirt", 6, "y", (0.0, 0.25, 0.0)))
            b.merge(cylinder(r, r * 0.95, h, "concrete_bunker", 6, "y", (0.0, h / 2, 0.0)))
            b.merge(cylinder(r * 0.98, r * 0.7, 0.6, "concrete_bunker", 6, "y", (0.0, h + 0.3, 0.0)))
            b.merge(N.tuft(rng, 9, 0.6, 0.25, "dry_grass", 0.05, 0.4, c=(0.0, 0.0)), translate(0.0, h + 0.55, 0.0))
            for k in range(3):                                            # firing slits on the front faces
                a = -math.pi / 3 + k * math.pi / 3
                x, z = math.sin(a) * r * 0.9, math.cos(a) * r * 0.9
                slit = box(1.3, 0.22, 0.2, "char", center=(0.0, 0.0, 0.0)).transformed(translate(x, 1.5, z), rot_y(a))
                b.merge(slit)
                asm.add_socket(m, f"slit_{k}", (x * 0.95, 1.4, z * 0.95), (math.sin(a), 0.0, math.cos(a)),
                               part="body", kind="spot")
            _panel(b, 0.0, 0.0, -r * 0.87, 1.0, 1.9, "plate_bolted", -1.0)
            sandbag_row(b, -1.5, 1.5, -r - 1.6, 3)
            asm.add_socket(m, "door", (0.0, 0.0, -r - 0.4), (0.0, 0.0, -1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-r * 0.85, 0.0, -r * 0.85), (r * 0.85, h + 0.6, r * 0.85))
        elif variant == "ammo_bunker":
            w, d, h = 8.0, 10.0, 3.2
            mound = sphere(1.0, "grass", 6, 12, (0.0, 0.0, 0.0), (w * 0.75, h * 1.25, d * 0.6), hemisphere=True)
            b.merge(mound.transformed(translate(0.0, 0.0, -1.0)))
            b.merge(box(w * 0.7, h, 0.8, "concrete_bunker", center=(0.0, h / 2, d / 2 - 0.6)))   # the face
            for s in (-1, 1):                                             # wing walls holding the earth back
                b.merge(box(0.6, h * 0.8, 3.0, "concrete_bunker", center=(0.0, h * 0.4, -1.5))
                        .transformed(translate(s * w * 0.35, 0.0, d / 2 - 0.2), rot_y(-s * 0.5)))
            _panel(b, 0.0, 0.0, d / 2 - 0.2, 3.0, 2.6, "plate_bolted")
            b.merge(box(3.2, 0.25, 0.06, "hazard", center=(0.0, 2.75, d / 2 - 0.15)))
            b.merge(box(0.4, 0.4, 0.06, "warning_stencil", center=(2.0, 2.0, d / 2 - 0.15)))
            b.merge(cylinder(0.03, 0.03, 3.0, "steel", 4, "y", (0.0, h * 1.25 + 1.0, -1.0)))   # lightning rod
            b.merge(N.tuft(rng, 14, 1.8, 0.35, "dry_grass", 0.05, 0.5, c=(0.0, -1.0)), translate(0.0, h * 1.2, 0.0))
            asm.add_socket(m, "door", (0.0, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta["hazard"] = "explosive"
            asm.box_collider(m, "body", (-w * 0.6, 0.0, -d * 0.6 - 1.0), (w * 0.6, h * 1.1, d / 2))
        elif variant == "radar_station":
            b.merge(box(6.0, 3.0, 4.0, "matte_olive", center=(-3.0, 1.5, 0.0)))
            H.flat_roof(b, -6.0, -2.0, 0.0, 2.0, 3.0, "roof_tar", 0.3, "matte_olive", "steel")
            _panel(b, -1.5, 0.0, 2.0, 1.0, 2.1, "plate_bolted")
            _panel(b, -4.2, 1.1, 2.0, 2.2, 1.2, "radar_screen")
            for k in range(2):
                b.merge(box(0.8, 0.6, 0.8, "vent", center=(-4.5 + 2.5 * k, 3.6, 0.0)))
            h = 9.0
            for sx in (-1, 1):                                            # a lattice tower
                for sz in (-1, 1):
                    b.merge(N.limb([(3.0 + sx * 1.4, 0.0, sz * 1.4), (3.0 + sx * 0.5, h, sz * 0.5)], [0.09, 0.07],
                                   "steel", 5))
            for k in range(1, 4):
                y = h * k / 4
                hw = 1.4 - 0.9 * k / 4
                for sz in (-1, 1):
                    b.merge(box(2 * hw, 0.06, 0.06, "steel", center=(3.0, y, sz * hw)))
                    b.merge(box(0.06, 0.06, 2 * hw, "steel", center=(3.0 + sz * hw, y, 0.0)))
            b.merge(box(1.4, 0.2, 1.4, "tread_plate", center=(3.0, h + 0.1, 0.0)))
            dish = Mesh()
            dish.merge(cylinder(0.25, 0.3, 0.6, "gunmetal", 8, "y", (0.0, 0.3, 0.0)))
            refl = S.lathe([(0.0, -0.05), (1.0, 0.25), (1.8, 0.7), (1.76, 0.74), (0.96, 0.3), (0.0, 0.0)], 14,
                           "metal", follow=True)
            dish.merge(refl.transformed(translate(0.0, 0.0, 0.25), rot_x(-1.3)), translate(0.0, 1.6, 0.0))
            dish.merge(N.limb([(0.0, 0.7, 0.0), (0.0, 1.6, 0.3)], [0.06, 0.05], "steel", 5))
            m.add("dish", dish, (3.0, h + 0.2, 0.0), parent="body")
            H.joint(m, "dish", "y", 0.0, TAU, spin=TAU)
            asm.add_socket(m, "door", (-1.5, 0.0, 2.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(mast=h)
            asm.box_collider(m, "body", (-6.0, 0.0, -2.0), (0.0, 3.3, 2.0))
            asm.box_collider(m, "body", (1.6, 0.0, -1.4), (4.4, h, 1.4))
        elif variant == "vehicle_shed":
            bays = rng.randrange(2, 4)
            w, d, h = 6.0 * bays, 10.0, 5.0
            b.merge(box(w + 0.4, 0.12, d + 1.0, "concrete", center=(0.0, 0.06, 0.5)))
            b.merge(box(w, h, 0.25, "corrugated_alu", center=(0.0, h / 2, -d / 2)))
            for sx in (-1, 1):
                b.merge(box(0.25, h, d, "corrugated_alu", center=(sx * w / 2, h / 2, 0.0)))
            for k in range(bays + 1):
                b.merge(box(0.3, h, 0.3, "steel", center=(-w / 2 + 6.0 * k, h / 2, d / 2)))
            b.merge(box(w + 0.3, 0.5, 0.3, "steel", center=(0.0, h - 0.25, d / 2)))
            b.poly([(-w / 2 - 0.3, h, d / 2 + 0.6), (w / 2 + 0.3, h, d / 2 + 0.6), (w / 2 + 0.3, h + 1.2, -d / 2 - 0.3),
                    (-w / 2 - 0.3, h + 1.2, -d / 2 - 0.3)], "corrugated_rust", outward=(0.0, h - 1.0, 0.0))
            b.poly([(-w / 2 - 0.3, h - 0.02, d / 2 + 0.6), (-w / 2 - 0.3, h + 1.18, -d / 2 - 0.3),
                    (w / 2 + 0.3, h + 1.18, -d / 2 - 0.3), (w / 2 + 0.3, h - 0.02, d / 2 + 0.6)], "steel",
                   outward=(0.0, h + 3.0, 0.0))
            for k in range(bays):
                x = -w / 2 + 3.0 + 6.0 * k
                b.merge(box(0.15, 0.02, 6.0, "paint_yellow", center=(x - 2.6, 0.13, 1.0)))
                b.merge(box(1.6, 1.2, 0.6, "locker_green", center=(x, 0.6, -d / 2 + 0.5)))
                asm.add_socket(m, f"bay_{k}", (x, 0.12, 0.0), (0.0, 0.0, 1.0), part="body", kind="bay")
            m.meta.update(bays=bays, floor=0.12)
            asm.add_socket(m, "door", (0.0, 0.12, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-w / 2, 0.0, -d / 2 - 0.2), (w / 2, h, -d / 2 + 0.2))
            for sx in (-1, 1):
                asm.box_collider(m, "body", (sx * w / 2 - 0.2, 0.0, -d / 2), (sx * w / 2 + 0.2, h, d / 2))
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


def building_clips(variant, seed):
    if variant == "checkpoint":
        return asm.joint_clips(lambda: building(variant, seed), 12, 4, "raise")
    if variant == "guard_tower":
        return asm.joint_clips(lambda: building(variant, seed), 16, 4, "sweep")
    if variant == "radar_station":
        return asm.joint_clips(lambda: building(variant, seed), 12, 6, "spin")
    return H.idle(lambda: building(variant, seed))


# --------------------------------------------------------------------------- runs

STRUCTURES = ["perimeter_fence", "hesco_wall", "sandbag_wall", "wire_obstacle", "dragon_teeth"]


def structure(variant="perimeter_fence", seed=0, length=0.0):
    """Runs along +x, `length` metres (0: 16 m): a chain-link fence on
    concrete posts with razor-wire coils on top, a wall of filled mesh
    baskets, a chest-high sandbag wall, a low wire entanglement on pickets,
    and a row of concrete teeth that stop vehicles."""
    rng = _rng("structure", variant, seed)
    m = _model(f"military_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    L = length or 16.0
    with uv_density(1.0):
        if variant == "perimeter_fence":
            h = 2.6
            n = max(1, int(round(L / 3.0)))
            for i in range(n + 1):
                x = L * i / n
                b.merge(box(0.2, h + 0.4, 0.2, "concrete", center=(x, (h + 0.4) / 2, 0.0)))
                b.merge(N.limb([(x, h + 0.3, 0.0), (x, h + 0.7, -0.25), (x, h + 0.7, 0.25)], [0.03] * 3, "steel", 4))
            b.merge(box(L, h, 0.02, "chainlink", center=(L / 2, h / 2, 0.0)))
            b.merge(coil(L, 0.3, h + 0.85, 0.0))
            asm.box_collider(m, "body", (0.0, 0.0, -0.1), (L, h + 1.1, 0.1))
        elif variant == "hesco_wall":
            n = max(1, int(round(L / 1.1)))
            step = L / n
            for k in range(n):
                hh = 2.2
                b.merge(box(step - 0.04, hh, 1.1, "hesco", center=(step * (k + 0.5), hh / 2, 0.0)))
                b.merge(box(step - 0.1, 0.02, 1.0, "dirt", center=(step * (k + 0.5), hh + 0.01, 0.0)))
            asm.box_collider(m, "body", (0.0, 0.0, -0.55), (L, 2.2, 0.55))
        elif variant == "sandbag_wall":
            sandbag_row(b, 0.0, L, -0.18, 7)
            sandbag_row(b, 0.0, L, 0.18, 6)
            asm.box_collider(m, "body", (0.0, 0.0, -0.4), (L, 1.1, 0.4))
        elif variant == "wire_obstacle":
            n = max(1, int(round(L / 2.5)))
            for i in range(n + 1):
                x = L * i / n
                for s in (-1, 1):
                    b.merge(N.limb([(x, 0.0, s * 0.7), (x + 0.05, 1.1, s * 0.6)], [0.03, 0.025], "iron", 4))
            for z, y, r in ((-0.6, 0.45, 0.45), (0.6, 0.45, 0.45), (0.0, 1.15, 0.42)):
                b.merge(coil(L, r, y, z, "iron"))
            m.meta["hazard"] = "cut"
            asm.box_collider(m, "body", (0.0, 0.0, -1.05), (L, 1.6, 1.05))
        elif variant == "dragon_teeth":
            n = max(1, int(round(L / 1.6)))
            for k in range(n):
                x = L * (k + 0.5) / n
                for r in (-1, 1) if k % 2 else (0,):
                    tooth = N.cone(0.65, 1.1, 0.0, rng.pick(["cast_concrete", "concrete"]), 4, c=(x, r * 0.8))
                    b.merge(tooth)
                    b.merge(box(1.0, 0.2, 1.0, "cast_concrete", center=(x, 0.1, r * 0.8)))
            for k in range(n):
                asm.box_collider(m, "body", (L * k / n + 0.2, 0.0, -1.3), (L * (k + 1) / n - 0.2, 1.1, 1.3))
        else:
            raise ValueError(variant)
    H.run_sockets(m, L)
    m.meta["length"] = L
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


def structure_clips(variant, seed):
    return H.idle(lambda: structure(variant, seed))


# --------------------------------------------------------------------------- vehicles

VEHICLES = ["jeep", "truck", "apc", "tank", "artillery"]


def _wheels(m, axles, r, w, track, parent="body"):
    names = []
    for i, z in enumerate(axles):
        for sx, side in ((1, "l"), (-1, "r")):
            name = f"wheel_{i}{side}"
            m.add(name, H.wheel(r, w, hub="gunmetal"), (sx * track / 2, r, z), parent=parent)
            names.append(name)
    m.meta["wheels"] = m.meta.get("wheels", []) + names
    return names


def _tracks(m, b, length, gauge, width, height, skirt):
    """Crawler tracks either side, with road wheels as wheel_* parts and a skirt above."""
    belt = S.plate(S.stadium(length - height, height / 2, 4), width, {"face": "gunmetal", "side": "track_link"})
    names = []
    for sx, side in ((1, "l"), (-1, "r")):
        b.merge(on_x(belt).transformed(translate(sx * gauge / 2, height / 2, 0.0)))
        n = max(3, int(length / 1.0))
        for k in range(n):
            z = -length / 2 + height / 2 + (length - height) * k / (n - 1)
            rr = height * 0.38 if 0 < k < n - 1 else height * 0.42
            disc = cylinder(rr, rr, 0.08, "gunmetal", 10, "x", (0.0, 0.0, 0.0), cap_mats=("metal", "metal"))
            for q in range(3):
                a = TAU * q / 3
                disc.merge(box(0.04, rr * 0.2, rr * 0.2, "steel",
                               center=(sx * 0.05, math.sin(a) * rr * 0.55, math.cos(a) * rr * 0.55)))
            name = f"wheel_{side}{k}"
            m.add(name, disc, (sx * (gauge / 2 + width / 2 + 0.05), height / 2, z), parent="body")
            names.append(name)
        b.merge(box(width + 0.2, 0.08, length + 0.4, skirt, center=(sx * gauge / 2, height + 0.06, 0.0)))
    m.meta["wheels"] = m.meta.get("wheels", []) + names
    return names


def _barrel(length, r, mat="gunmetal", brake=True):
    """A gun barrel along +z from the origin, with a muzzle brake."""
    g = Mesh()
    g.merge(cylinder(r * 1.4, r * 1.2, 0.6, mat, 10, "z", (0.0, 0.0, 0.3)))
    g.merge(cylinder(r, r * 0.9, length, mat, 10, "z", (0.0, 0.0, 0.6 + length / 2), cap_mats=(mat, "char")))
    if brake:
        g.merge(box(r * 3.0, r * 2.0, r * 3.0, mat, center=(0.0, 0.0, length + 0.4)))
        g.merge(box(r * 1.4, r * 1.4, 0.02, "char", center=(0.0, 0.0, length + 0.4 + r * 1.5 + 0.01)))
    return g


def vehicle(variant="jeep", seed=0, paint="auto"):
    """Land vehicles, fronts facing +z, wheels as wheel_* parts (drive
    clip). paint: olive, woodland, desert or auto. The apc and tank have a
    "turret" (about y) carrying a "gun" (about x; negative lifts it) and an
    "aim" clip; the artillery piece lifts its "gun" the same way."""
    rng = _rng("vehicle", variant, seed)
    hull = _paint(rng, paint)
    m = _model(f"military_{variant}_{seed}", "vehicle")
    b = Mesh()
    m.add("body", b)
    seats = []
    with uv_density(1.0):
        if variant == "jeep":
            r = 0.38
            b.merge(S.bevel_box(1.7, 0.6, 3.6, 0.08, hull, (0.0, r + 0.35, 0.0)))
            b.merge(S.bevel_box(1.6, 0.35, 1.2, 0.08, hull, (0.0, r + 0.82, 1.15)))       # the bonnet
            b.merge(box(1.6, 0.25, 0.1, "grate", center=(0.0, r + 0.6, 1.82)))
            for sx in (-1, 1):                                            # wings over the wheels
                b.merge(box(0.3, 0.08, 1.0, hull, center=(sx * 0.95, r + 0.42, 1.15)))
                b.merge(box(0.3, 0.08, 1.0, hull, center=(sx * 0.95, r + 0.42, -1.15)))
                b.merge(cylinder(0.08, 0.08, 0.04, "light_panel", 8, "z", (sx * 0.55, r + 0.75, 1.83)))
            b.merge(box(1.6, 0.5, 0.05, "steel", center=(0.0, r + 1.25, 0.5)))          # windscreen frame
            b.merge(box(1.5, 0.42, 0.02, "glass", center=(0.0, r + 1.25, 0.5)))
            for sx in (-1, 1):
                b.merge(box(0.55, 0.12, 0.5, "cloth_olive", center=(sx * 0.4, r + 0.72, -0.1)))
                b.merge(box(0.55, 0.5, 0.1, "cloth_olive", center=(sx * 0.4, r + 0.97, -0.35)))
                seats.append([round(sx * 0.4, 2), round(r + 0.78, 2), -0.1])
            b.merge(box(1.4, 0.12, 0.8, "cloth_olive", center=(0.0, r + 0.72, -1.1)))
            b.merge(N.limb([(-0.8, r + 0.65, -0.6), (-0.8, r + 1.35, -0.7), (0.8, r + 1.35, -0.7),
                            (0.8, r + 0.65, -0.6)], [0.03] * 4, "steel", 5))               # the roll bar
            b.merge(H.wheel(0.36, 0.22, hub="gunmetal").transformed(translate(0.0, r + 0.5, -1.95), rot_y(math.pi / 2)))
            b.merge(cylinder(0.015, 0.01, 2.0, "steel", 4, "y", (-0.75, r + 1.6, -1.6)))  # whip aerial
            _wheels(m, (1.15, -1.15), r, 0.26, 1.7)
            driver = (0.4, r + 0.78, -0.1)
            m.meta.update(speed=22.0)
        elif variant == "truck":
            r = 0.55
            b.merge(box(2.2, 0.3, 7.0, "gunmetal", center=(0.0, r + 0.35, -0.3)))         # the chassis
            b.merge(S.bevel_box(2.3, 1.5, 1.9, 0.1, hull, (0.0, r + 1.3, 2.3)))           # the cab
            b.merge(S.bevel_box(2.2, 0.8, 1.2, 0.1, hull, (0.0, r + 0.9, 3.7)))           # the bonnet
            b.merge(box(2.0, 0.6, 0.06, "grate", center=(0.0, r + 0.9, 4.31)))
            for sx in (-1, 1):
                b.merge(cylinder(0.1, 0.1, 0.04, "light_panel", 8, "z", (sx * 0.8, r + 1.1, 4.32)))
            b.merge(box(2.1, 0.6, 0.04, "glass", center=(0.0, r + 1.65, 3.26)))
            for sx in (-1, 1):
                b.merge(box(0.04, 0.5, 1.0, "glass", center=(sx * 1.16, r + 1.65, 2.4)))
            b.merge(box(2.4, 0.5, 4.6, hull, center=(0.0, r + 0.75, -1.5)))              # the bed
            tilt = Mesh()                                                 # canvas over hoops
            _half_barrel(tilt, 4.6, 1.2, "cloth_olive", "cloth_olive", 10)
            b.merge(tilt.transformed(translate(0.0, r + 1.0, -1.5), rot_y(math.pi / 2)))
            for sx in (-1, 1):
                b.merge(box(0.05, 1.0, 4.6, "cloth_olive", center=(sx * 1.2, r + 1.5, -1.5)))
            b.merge(box(2.2, 0.06, 0.06, "steel", center=(0.0, r + 0.5, -3.85)))
            _wheels(m, (3.3, -0.9, -2.4), r, 0.4, 2.0)
            driver = (0.5, r + 1.2, 2.3)
            seats.append([-0.5, round(r + 1.2, 2), 2.3])
            for k in range(4):
                for sx in (-1, 1):
                    seats.append([round(sx * 0.8, 2), round(r + 1.1, 2), round(-0.2 - 0.9 * k, 2)])
            m.meta.update(speed=16.0, cargo=[0.0, round(r + 1.0, 2), -1.5])
        elif variant in ("apc", "tank"):
            tank = variant == "tank"
            if tank:
                Lh, wd, hh = 6.8, 3.2, 0.9
                _tracks(m, b, Lh, 2.6, 0.6, 1.0, hull)
                base = 1.05
            else:
                Lh, wd, hh = 6.6, 2.7, 1.4
                _wheels(m, (2.2, 0.75, -0.75, -2.2), 0.55, 0.42, 2.6)
                base = 0.75
            y0 = base
            b.merge(box(wd if not tank else 2.4, hh, Lh - 1.4, "armour_plate" if tank else hull,
                        center=(0.0, y0 + hh / 2, -0.2)))
            top = y0 + hh
            hw = (wd if not tank else 3.2) / 2
            # a sloped front plate and a low top deck
            b.poly([(-hw, y0, Lh / 2), (hw, y0, Lh / 2), (hw, top, Lh / 2 - 1.6), (-hw, top, Lh / 2 - 1.6)], hull,
                   outward=(0.0, y0 + 0.1, 0.0))
            b.poly([(-hw, top, Lh / 2 - 1.6), (hw, top, Lh / 2 - 1.6), (hw, top, -Lh / 2), (-hw, top, -Lh / 2)],
                   hull, outward=(0.0, y0 + 0.1, 0.0))
            b.poly([(-hw, y0, -Lh / 2), (-hw, top, -Lh / 2), (hw, top, -Lh / 2), (hw, y0, -Lh / 2)], hull,
                   outward=(0.0, y0 + 0.1, 0.0))
            for sx in (-1, 1):
                b.poly([(sx * hw, y0, Lh / 2), (sx * hw, y0, -Lh / 2), (sx * hw, top, -Lh / 2),
                        (sx * hw, top, Lh / 2 - 1.6)], hull, outward=(0.0, y0 + 0.1, 0.0))
                b.merge(cylinder(0.09, 0.09, 0.04, "light_panel", 8, "z", (sx * (hw - 0.3), top - 0.25,
                                                                           Lh / 2 - 1.3)))
            b.poly([(-hw, y0, Lh / 2), (-hw, y0, -Lh / 2), (hw, y0, -Lh / 2), (hw, y0, Lh / 2)], "gunmetal",
                   outward=(0.0, y0 + 0.1, 0.0))
            b.merge(box(1.2, 0.08, 0.8, "grate", center=(0.0, top + 0.04, -Lh / 2 + 0.8)))     # engine deck
            b.merge(box(0.9, 0.5, 0.5, "barrel_steel", center=(hw - 0.5, top + 0.25, -Lh / 2 + 0.4)))
            if not tank:
                _panel(b, 0.0, y0 + 0.1, -Lh / 2, 1.4, 1.1, "plate_bolted", -1.0)           # rear doors
                for sx in (-1, 1):
                    for k in range(3):
                        _side_panel(b, sx * hw, top - 0.5, 0.8 - k * 1.2, 0.3, 0.25, "char", sx)
            turret = Mesh()
            tr = 1.4 if tank else 0.8
            turret.merge(cylinder(tr, tr * 0.85, 0.75 if tank else 0.6, hull, 8, "y", (0.0, 0.37, -0.2)))
            turret.merge(S.bevel_box(tr * 1.4, 0.55, tr * 1.2, 0.1, hull, (0.0, 0.4, -tr * 0.9)))   # bustle
            turret.merge(cylinder(0.32, 0.32, 0.25, "gunmetal", 8, "y", (tr * 0.4, 0.85, -0.5)))    # hatch
            turret.merge(box(0.3, 0.3, 0.4, "glass", center=(-tr * 0.5, 0.8, 0.3)))               # sight
            turret.merge(cylinder(0.015, 0.01, 2.2, "steel", 4, "y", (-tr * 0.6, 1.8, -tr * 1.3)))
            for sx in (-1, 1):
                for k in range(3):
                    turret.merge(cylinder(0.06, 0.06, 0.25, "gunmetal", 6, "z",
                                          (sx * tr * 0.9, 0.55, -0.2 + k * 0.15)))   # smoke launchers
            m.add("turret", turret, (0.0, top, -0.2 if tank else -0.6), parent="body")
            gun = _barrel(4.6 if tank else 1.6, 0.11 if tank else 0.06, "gunmetal", brake=tank)
            gun.merge(box(0.6, 0.45, 0.5, hull, center=(0.0, 0.0, 0.1)))                      # the mantlet
            m.add("gun", gun, (0.0, 0.4, tr * 0.6), parent="turret")
            H.joint(m, "turret", "y", -math.pi, math.pi)
            H.joint(m, "gun", "x", -0.3, 0.08)
            asm.add_socket(m, "muzzle", (0.0, 0.0, (4.6 if tank else 1.6) + 0.7), (0.0, 0.0, 1.0), part="gun",
                           kind="muzzle")
            asm.add_socket(m, "hatch", (tr * 0.4, 0.98, -0.5), (0.0, 1.0, 0.0), part="turret", kind="seat")
            driver = (-hw + 0.6, top - 0.6, Lh / 2 - 1.8)
            if not tank:
                for k in range(4):
                    for sx in (-1, 1):
                        seats.append([round(sx * 0.7, 2), round(y0 + 0.4, 2), round(-0.4 - 0.65 * k, 2)])
            m.meta.update(speed=12.0 if tank else 18.0, tracked=tank, armour=3 if tank else 2)
        elif variant == "artillery":
            r = 0.6
            b.merge(box(1.2, 0.3, 1.2, "gunmetal", center=(0.0, r, 0.0)))                  # the carriage
            b.merge(cylinder(0.08, 0.08, 2.0, "steel", 8, "x", (0.0, r, 0.0)))             # the axle
            for sx in (-1, 1):                                            # split trails
                b.merge(N.limb([(sx * 0.4, r - 0.05, -0.3), (sx * 1.3, 0.15, -3.6)], [0.14, 0.1], hull, 4))
                b.merge(box(0.4, 0.06, 0.5, "steel", center=(sx * 1.32, 0.05, -3.7)))
            shield = Mesh()
            shield.merge(box(1.4, 1.2, 0.08, hull, center=(0.0, 0.6, 0.0)))
            for sx in (-1, 1):
                shield.merge(box(0.5, 1.0, 0.08, hull, center=(sx * 0.25, 0.5, 0.0)).transformed(
                    translate(sx * 0.68, 0.0, 0.0), rot_y(sx * 0.4)))
            b.merge(shield.transformed(translate(0.0, r + 0.1, 0.65)))
            m.add("wheel_l", H.wheel(r, 0.3, hub="gunmetal"), (1.0, r, 0.0), parent="body")
            m.add("wheel_r", H.wheel(r, 0.3, hub="gunmetal"), (-1.0, r, 0.0), parent="body")
            m.meta["wheels"] = ["wheel_l", "wheel_r"]
            gun = _barrel(3.6, 0.09, "gunmetal")
            gun.merge(box(0.45, 0.4, 1.6, hull, center=(0.0, -0.05, -0.2)))                 # the cradle
            gun.merge(cylinder(0.08, 0.08, 1.2, "steel", 6, "z", (0.0, 0.25, 0.1)))          # recoil cylinder
            m.add("gun", gun, (0.0, r + 0.45, 0.2), parent="body")
            H.joint(m, "gun", "x", -0.7, 0.0)
            asm.add_socket(m, "muzzle", (0.0, 0.0, 4.9), (0.0, 0.0, 1.0), part="gun", kind="muzzle")
            asm.add_socket(m, "tow", (0.0, 0.2, -4.0), (0.0, 0.0, -1.0), part="body", kind="hitch")
            driver = (0.6, 0.0, -1.2)
            m.meta.update(towed=True, crew=4)
        else:
            raise ValueError(variant)
    asm.add_socket(m, "driver", driver, (0.0, 0.0, 1.0), part="body", kind="seat")
    m.meta["seats"] = seats
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    lo, hi = m.parts["body"].mesh.bounds()
    asm.box_collider(m, "body", (lo[0], 0.0, lo[2]), (hi[0], min(hi[1], 2.6), hi[2]))
    return m


def vehicle_clips(variant, seed, paint="auto"):
    build = lambda: vehicle(variant, seed, paint)  # noqa: E731
    clips = H.drive_clips(build)
    if variant in ("apc", "tank", "artillery"):
        clips["aim"] = asm.joint_clips(build, 16, 6, "aim")["aim"]
    return clips


# --------------------------------------------------------------------------- props

PROPS = ["ammo_crates", "fuel_drums", "camo_net", "tent", "bunk_bed", "lockers", "target", "tank_trap",
         "searchlight", "generator", "radio_mast", "obstacle_wall", "sandbags"]


def prop(variant="ammo_crates", seed=0):
    """Base things. target: a pop-up figure board that drops back in
    "drop"; searchlight: the lamp sweeps in "sweep" ("light" socket); camo
    net: a sagging net on poles (meta["cover"]); tent and bunk bed have
    "bed" sockets; generator hums ("hazard" shock); obstacle_wall has a
    "climb" height."""
    rng = _rng("prop", variant, seed)
    m = _model(f"military_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    solid = True
    with uv_density(1.0):
        if variant == "ammo_crates":
            n = rng.randrange(4, 8)
            for k in range(n):
                layer, slot = divmod(k, 3)
                x = -0.65 + slot * 0.65 + rng.uniform(-0.04, 0.04)
                b.merge(box(0.6, 0.32, 0.4, "ammo_box", center=(0.0, 0.0, 0.0)).transformed(
                    translate(x, 0.16 + layer * 0.33, rng.uniform(-0.05, 0.05)), rot_y(rng.uniform(-0.08, 0.08))))
            b.merge(box(1.9, 0.12, 1.0, "planks", center=(0.0, 0.0, 0.0)))
            m.meta["hazard"] = "explosive"
        elif variant == "fuel_drums":
            for k in range(rng.randrange(3, 7)):
                a = TAU * k / 6 + rng.uniform(-0.2, 0.2)
                c = (math.cos(a) * 0.62, math.sin(a) * 0.62) if k else (0.0, 0.0)
                b.merge(cylinder(0.29, 0.29, 0.88, rng.pick(["barrel_steel", "matte_olive"]), 10, "y",
                                 (c[0], 0.44, c[1])))
            for k in range(3):                                            # jerrycans
                b.merge(box(0.18, 0.45, 0.34, "matte_olive", center=(1.1, 0.225, -0.4 + 0.4 * k)))
            m.meta["hazard"] = "fire"
        elif variant == "camo_net":
            w, d, h = rng.uniform(7.0, 9.0), rng.uniform(5.0, 7.0), 2.8
            for sx in (-1, 0, 1):
                for sz in (-1, 1):
                    b.merge(cylinder(0.05, 0.05, h, "dark_wood", 5, "y", (sx * w / 2, h / 2, sz * d / 2)))
            n = 6
            pts = {}
            for i in range(n + 1):
                for j in range(n + 1):
                    x, z = -w / 2 + w * i / n, -d / 2 + d * j / n
                    sag = 0.6 * math.sin(math.pi * j / n) * abs(math.sin(TAU * i / n)) + rng.uniform(-0.05, 0.05)
                    pts[i, j] = (x, h - sag, z)
            for i in range(n):
                for j in range(n):
                    q = [pts[i, j], pts[i + 1, j], pts[i + 1, j + 1], pts[i, j + 1]]
                    cy = sum(p[1] for p in q) / 4
                    b.poly(q, "camo_net", outward=(sum(p[0] for p in q) / 4, cy - 1.0, sum(p[2] for p in q) / 4))
                    b.poly([(x, y - 0.02, z) for x, y, z in q], "camo_net",
                           outward=(sum(p[0] for p in q) / 4, cy + 1.0, sum(p[2] for p in q) / 4))
            for sz in (-1, 1):                                            # drapes down the long sides
                b.poly([(-w / 2, h - 0.1, sz * d / 2), (w / 2, h - 0.1, sz * d / 2), (w / 2, 0.6, sz * (d / 2 + 0.6)),
                        (-w / 2, 0.6, sz * (d / 2 + 0.6))], "camo_net", outward=(0.0, h, 0.0))
                b.poly([(-w / 2, h - 0.1, sz * d / 2), (-w / 2, 0.6, sz * (d / 2 + 0.6)), (w / 2, 0.6, sz * (d / 2 + 0.6)),
                        (w / 2, h - 0.1, sz * d / 2)], "camo_net", outward=(0.0, 0.0, sz * (d / 2 + 4.0)))
            m.meta.update(cover=[round(w, 2), round(d, 2)], walkable=True)
            solid = False
            for sx in (-1, 0, 1):
                for sz in (-1, 1):
                    asm.box_collider(m, "body", (sx * w / 2 - 0.1, 0.0, sz * d / 2 - 0.1),
                                     (sx * w / 2 + 0.1, h, sz * d / 2 + 0.1))
        elif variant == "tent":
            w, d, wall, rise = rng.uniform(4.5, 6.0), 4.0, 1.2, 1.4
            for sz in (-1, 1):
                b.merge(box(w, wall, 0.06, "tent_khaki", center=(0.0, wall / 2, sz * d / 2)))
            for sx in (-1, 1):
                b.merge(box(0.06, wall, d, "tent_khaki", center=(sx * w / 2, wall / 2, 0.0)))
            for sz in (-1, 1):
                b.poly([(-w / 2 - 0.1, wall, sz * (d / 2 + 0.1)), (w / 2 + 0.1, wall, sz * (d / 2 + 0.1)),
                        (w / 2 + 0.1, wall + rise, 0.0), (-w / 2 - 0.1, wall + rise, 0.0)], "tent_khaki",
                       outward=(0.0, wall, 0.0))
            for sx in (-1, 1):
                b.poly([(sx * w / 2, wall, -d / 2), (sx * w / 2, wall, d / 2), (sx * w / 2, wall + rise, 0.0)],
                       "tent_khaki", outward=(0.0, wall + rise / 3, 0.0))
            _side_panel(b, w / 2, 0.0, 0.0, 1.2, 1.9, "char", 1.0, 0.04)
            for sx in (-1, 1):
                for sz in (-1, 1):                                        # guy ropes and pegs
                    a, c = (sx * (w / 2 + 0.1), wall, sz * (d / 2 + 0.1)), (sx * (w / 2 + 0.6), 0.0, sz * (d / 2 + 1.2))
                    b.merge(N.limb([a, c], [0.012, 0.012], "rope", 3))
                    b.merge(box(0.05, 0.2, 0.05, "dark_wood", center=(c[0], 0.1, c[2])))
            for k in range(int(w / 1.5)):
                x = -w / 2 + 0.8 + k * 1.5
                asm.add_socket(m, f"bed_{k}", (x, 0.3, -d / 2 + 1.1), (0.0, 1.0, 0.0), part="body", kind="bed")
            asm.add_socket(m, "door", (w / 2 + 0.1, 0.0, 0.0), (1.0, 0.0, 0.0), part="body", kind="door")
        elif variant == "bunk_bed":
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(box(0.06, 1.7, 0.06, "locker_green", center=(sx * 0.98, 0.85, sz * 0.42)))
            for y in (0.4, 1.3):
                b.merge(box(2.0, 0.06, 0.9, "locker_green", center=(0.0, y, 0.0)))
                b.merge(box(1.9, 0.14, 0.82, "army_blanket", center=(0.0, y + 0.1, 0.0)))
                b.merge(box(0.4, 0.1, 0.6, "canvas", center=(0.72, y + 0.22, 0.0)))
                asm.add_socket(m, f"bed_{int(y > 1)}", (0.0, y + 0.18, 0.0), (0.0, 1.0, 0.0), part="body",
                               kind="bed")
            b.merge(box(0.6, 0.4, 0.4, "locker_green", center=(-0.4, 0.2, 0.0)))   # a foot locker below
        elif variant == "lockers":
            n = rng.randrange(3, 6)
            for k in range(n):
                x = (k - (n - 1) / 2) * 0.5
                b.merge(box(0.48, 1.9, 0.5, "locker_green", center=(x, 0.95, 0.0)))
                b.merge(box(0.06, 0.12, 0.02, "steel", center=(x + 0.16, 1.1, 0.26)))
                for v in range(3):
                    b.merge(box(0.3, 0.02, 0.01, "char", center=(x, 1.6 + 0.05 * v, 0.255)))
        elif variant == "target":
            b.merge(box(1.4, 0.3, 0.8, "sandbag", center=(0.0, 0.15, -0.2)))
            board = Mesh()
            board.merge(box(0.8, 1.2, 0.05, "planks", center=(0.0, 0.6, 0.0)))
            board.merge(cylinder(0.24, 0.24, 0.04, "planks", 10, "z", (0.0, 1.4, 0.0)))
            board.merge(box(0.6, 0.6, 0.02, "target_rings", center=(0.0, 0.75, 0.035)))
            m.add("board", board, (0.0, 0.3, 0.1), parent="body")
            H.joint(m, "board", "x", -1.45, 0.0)
            asm.add_socket(m, "hit", (0.0, 1.05, 0.15), (0.0, 0.0, 1.0), part="board", kind="target")
            solid = False
            asm.box_collider(m, "body", (-0.5, 0.0, 0.0), (0.5, 1.7, 0.2))
        elif variant == "tank_trap":
            tilt = math.atan(math.sqrt(0.5))                              # three girders at right angles
            mat = rng.pick(["rust", "steel"])
            for k in range(3):
                a = TAU * k / 3
                v = (math.cos(tilt) * math.cos(a), math.sin(tilt), math.cos(tilt) * math.sin(a))
                c = (0.0, 0.85 * v[1] + 0.1, 0.0)
                b.merge(N.limb([tuple(c[i] - 0.85 * v[i] for i in range(3)), tuple(c[i] + 0.85 * v[i] for i in range(3))],
                               [0.09, 0.09], mat, 4))
        elif variant == "searchlight":
            b.merge(cylinder(0.4, 0.5, 0.3, "gunmetal", 8, "y", (0.0, 0.15, 0.0)))
            b.merge(cylinder(0.1, 0.1, 1.1, "steel", 6, "y", (0.0, 0.85, 0.0)))
            m.add("head", _lamp_head(), (0.0, 1.85, 0.0), parent="body")
            H.joint(m, "head", "y", -1.0, 1.0)
            asm.add_socket(m, "light", (0.0, 0.0, 0.34), (0.0, 0.0, 1.0), part="head", kind="light")
        elif variant == "generator":
            b.merge(box(2.0, 0.15, 1.0, "steel", center=(0.0, 0.075, 0.0)))
            b.merge(S.bevel_box(1.8, 1.0, 0.9, 0.06, "matte_olive", (0.0, 0.65, 0.0)))
            for sx in (-1, 1):
                _side_panel(b, sx * 0.9, 0.4, 0.0, 0.6, 0.5, "vent", sx)
            b.merge(box(0.4, 0.3, 0.02, "gauge_panel", center=(0.4, 0.85, 0.46)))
            b.merge(cylinder(0.06, 0.06, 0.6, "rust", 6, "y", (-0.6, 1.45, -0.2)))
            b.merge(N.limb([(0.9, 0.4, 0.3), (1.4, 0.05, 0.8), (2.2, 0.03, 0.9)], [0.03] * 3, "cable_bundle", 4))
            m.meta["hazard"] = "shock"
            asm.add_socket(m, "power", (2.2, 0.03, 0.9), (1.0, 0.0, 0.0), part="body", kind="cable")
        elif variant == "radio_mast":
            h = rng.uniform(10.0, 14.0)
            b.merge(box(1.0, 0.3, 1.0, "concrete", center=(0.0, 0.15, 0.0)))
            for s in range(3):                                            # a three-sided lattice
                a = TAU * s / 3
                c = (math.cos(a) * 0.3, math.sin(a) * 0.3)
                b.merge(cylinder(0.03, 0.03, h, "steel", 4, "y", (c[0], h / 2, c[1])))
            for k in range(int(h / 0.8)):
                b.merge(cylinder(0.36, 0.36, 0.03, "steel", 3, "y", (0.0, 0.5 + k * 0.8, 0.0)))
            b.merge(cylinder(0.02, 0.01, 2.0, "steel", 4, "y", (0.0, h + 1.0, 0.0)))
            b.merge(sphere(0.08, "glow", 4, 6, (0.0, h + 2.05, 0.0)))
            for s in range(3):                                            # guy wires
                a = TAU * s / 3 + 0.5
                b.merge(N.limb([(0.0, h * 0.8, 0.0), (math.cos(a) * h * 0.55, 0.0, math.sin(a) * h * 0.55)],
                               [0.01, 0.01], "iron", 3))
            asm.add_socket(m, "antenna", (0.0, h + 2.0, 0.0), (0.0, 1.0, 0.0), part="body", kind="antenna")
            solid = False
            asm.box_collider(m, "body", (-0.5, 0.0, -0.5), (0.5, h, 0.5))
        elif variant == "obstacle_wall":
            h = rng.uniform(2.0, 2.6)
            b.merge(box(3.6, h, 0.2, "planks", center=(0.0, h / 2, 0.0)))
            for sx in (-1, 0, 1):
                b.merge(box(0.2, h + 0.1, 0.4, "dark_wood", center=(sx * 1.7, (h + 0.1) / 2, 0.0)))
            for k in range(3):
                b.merge(box(3.4, 0.06, 0.06, "dark_wood", center=(0.0, 0.4 + k * 0.6, 0.13)))
            b.merge(N.limb([(1.0, h, 0.12), (1.0, 0.6, 0.4)], [0.025, 0.025], "rope", 4))
            m.meta["climb"] = round(h, 2)
            asm.add_socket(m, "climb", (0.0, h, 0.0), (0.0, 1.0, 0.0), part="body", kind="climb")
        elif variant == "sandbags":
            sandbag_row(b, -1.2, 1.2, 0.0, 4)
            sandbag_row(b, -1.2, 1.2, 0.0, 4, -math.pi / 2, (1.45, -0.9))
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if solid and variant not in ("tent",):
        _solid(m)
    if variant == "tent":
        asm.box_collider(m, "body", (-2.2, 0.0, -1.9), (2.2, 2.6, 1.9))
    return m


def prop_clips(variant, seed):
    if variant == "target":
        return asm.joint_clips(lambda: prop(variant, seed), 12, 6, "drop")
    if variant == "searchlight":
        return asm.joint_clips(lambda: prop(variant, seed), 16, 4, "sweep")
    return H.idle(lambda: prop(variant, seed))


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["parade", "dirt", "grass", "gravel", "asphalt", "mud", "sand", "pad"]


def ground(variant="parade", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05. The pad has a painted
    border and a ring for landing on."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"parade": "parade_ground", "dirt": "dirt", "grass": "grass", "gravel": "gravel", "asphalt": "asphalt",
           "mud": "mud", "sand": "sand", "pad": "concrete"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 2.0)
        if variant == "pad":
            for a, b_ in (((0.0, -3.7), (8.0, 0.25)), ((0.0, 3.7), (8.0, 0.25)), ((-3.7, 0.0), (0.25, 7.2)),
                          ((3.7, 0.0), (0.25, 7.2))):
                m.merge(box(b_[0], 0.01, b_[1], "paint_yellow", center=(a[0], 0.055, a[1])))
            for k in range(16):
                t = TAU * k / 16
                m.merge(box(0.9, 0.01, 0.2, "paint_white", center=(0.0, 0.0, 0.0)).transformed(
                    translate(math.cos(t) * 2.5, 0.055, math.sin(t) * 2.5), rot_y(-t + math.pi / 2)))
        if variant in ("dirt", "grass", "sand"):
            for _ in range(rng.randrange(1, 4)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.tuft(rng, 5, 0.35, 0.15, "dry_grass", 0.03, 0.45, c=c), translate(0.0, 0.05, 0.0))
        if variant == "mud":
            for s in (-1, 1):                                             # wheel ruts holding water
                m.merge(box(8.0, 0.01, 0.35, "water", center=(0.0, 0.052, s * 0.9 + rng.uniform(-0.2, 0.2))))
    return H.one(f"military_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0], pad=variant == "pad")


PATCHES = ["base", "checkpoint", "motor_pool", "range", "outpost"]


def _kit(aid, variant, seed=0, **params):
    return registry.build(aid, variant, seed=seed, **params)


def patch(variant="base", seed=0, size=64.0, density=1.0):
    """A square of the base, size metres a side (8 m steps), on 8 m ground
    tiles. base: barracks, a command post and a radar station round a
    parade ground inside a perimeter fence; checkpoint: a road through a
    boom and barrier walls; motor_pool: a vehicle shed, parked vehicles
    and fuel; range: firing points facing a line of targets with an
    obstacle wall; outpost: a guard tower, tents and a camouflaged gun
    inside a ring of barrier baskets. Patches under 48 m leave out the
    biggest pieces."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE * 2, round(size / scatter.TILE) * scatter.TILE)
    half = size / 2
    dens = min(1.0, density)
    L = scatter.Layer
    extra, keep, paths = [], [], []
    big = size >= 48

    def put(model, x, z, turn=0.0, r=0.0):
        extra.append((model, (x, z), turn))
        if r:
            keep.append((x, z, r))

    clutter = L("military/prop", {"ammo_crates": 2, "fuel_drums": 1, "sandbags": 2}, 8.0, 0.3 * dens, 0.4, 1.8, 4,
                inset=3.0)
    fence = []
    if variant == "base":
        if big:
            put(_kit("military/building", "barracks", seed), -half / 3, -half + 9, 0.0, 12.0)
            put(_kit("military/building", "radar_station", seed), half - 9, -half + 8, 0.0, 6.0)
        put(_kit("military/building", "command_post", seed), half / 3, half / 4, math.pi, 7.0)
        put(_kit("military/vehicle", "jeep", seed), -half / 3, half / 3, rng.uniform(0, TAU), 2.5)
        put(_kit("military/prop", "radio_mast", seed), -half + 5, half - 5, 0.0, 1.0)
        fence = "perimeter_fence"
        layers = [clutter]

        def tiles(i, j, x, z):
            return ("military/ground", "parade" if abs(x) < half / 2 and abs(z) < 8 else "grass")
    elif variant == "checkpoint":
        put(_kit("military/building", "checkpoint", seed), 0.0, 0.0, 0.0, 0.0)
        keep.append((-4.0, 0.0, 2.0))
        for sx in (-1, 1):
            put(_kit("military/structure", "hesco_wall", seed, length=half - 6), sx * 6 if sx > 0 else -half, 3.0,
                0.0)
        put(_kit("military/building", "guard_tower", seed), half - 6, -6.0, math.pi, 3.0)
        put(_kit("military/structure", "dragon_teeth", seed, length=8.0), -4.0, 9.0, 0.0)
        put(_kit("military/vehicle", "apc", seed), 7.0, -10.0, math.pi / 2, 4.0)
        paths.append(([(0.0, -half), (0.0, half)], 6.0))
        layers = [L("military/prop", {"sandbags": 2, "tank_trap": 1}, 8.0, 0.25 * dens, 0.6, 2.0, 4, inset=3.0)]

        def tiles(i, j, x, z):
            return ("military/ground", "asphalt" if abs(x) < 5 else "dirt")
    elif variant == "motor_pool":
        if big:
            put(_kit("military/building", "vehicle_shed", seed), 0.0, -half + 7, 0.0, 10.0)
        kinds = ["truck", "jeep", "apc", "tank", "truck"]
        for k in range(int(size / 12)):
            x = -half + 6 + k * 8.0
            put(_kit("military/vehicle", kinds[k % len(kinds)], seed + k), x, half / 4, 0.0, 4.0)
        put(_kit("military/prop", "fuel_drums", seed), half - 5, half - 5, 0.0, 1.5)
        put(_kit("military/prop", "generator", seed), half - 5, half - 9, 0.0, 1.5)
        fence = "perimeter_fence"
        layers = [clutter]

        def tiles(i, j, x, z):
            return ("military/ground", "asphalt" if z < half / 2 else "gravel")
    elif variant == "range":
        n = max(2, int(size / 8))
        for k in range(n):
            x = -half + 4 + (size - 8) * (k + 0.5) / n
            put(_kit("military/prop", "target", seed + k), x, -half + 4, 0.0, 1.0)
            put(_kit("military/prop", "sandbags", seed + k), x, half - 8, math.pi, 1.5)
        put(_kit("military/structure", "sandbag_wall", seed, length=size - 4), -half + 2, -half + 2.0, 0.0)
        if big:
            put(_kit("military/prop", "obstacle_wall", seed), -half / 2, 0.0, 0.0, 2.5)
            put(_kit("military/structure", "wire_obstacle", seed, length=8.0), half / 4, 0.0, 0.0)
            keep.append((half / 4 + 4, 0.0, 4.0))
        put(_kit("military/building", "guard_tower", seed), half - 4, half - 4, math.pi, 3.0)
        layers = []

        def tiles(i, j, x, z):
            return ("military/ground", "sand" if z < -half + 10 else "dirt")
    elif variant == "outpost":
        r = half - 4
        n = int(TAU * r / 8)
        for k in range(n):
            a = TAU * k / n
            if abs(a - math.pi / 2) < 0.3:                                # leave a way in
                continue
            x, z = math.cos(a) * r, math.sin(a) * r
            put(_kit("military/structure", "hesco_wall", seed, length=4.4), x + math.sin(a) * 2.2,
                z - math.cos(a) * 2.2, -a - math.pi / 2)
        put(_kit("military/building", "guard_tower", seed), -r / 2, -r / 2, 0.0, 3.0)
        put(_kit("military/building", "bunker", seed), r / 2, -r / 2, -math.pi / 4, 4.0)
        for k in range(2):
            put(_kit("military/prop", "tent", seed + k), -r / 3 + k * 7.0, r / 3, 0.0, 3.5)
        put(_kit("military/prop", "camo_net", seed), 0.0, -2.0, 0.0, 0.0)
        put(_kit("military/vehicle", "artillery", seed), 0.0, -2.0, math.pi, 3.0)
        layers = [clutter]

        def tiles(i, j, x, z):
            return ("military/ground", "gravel" if math.hypot(x, z) < r - 2 else "dirt")
    else:
        raise ValueError(variant)
    if fence:
        for x, z, turn in ((-half + 1, -half + 1, 0.0), (half - 1, -half + 1, -math.pi / 2),
                           (half - 1, half - 1, math.pi), (-half + 1, half - 1, math.pi / 2)):
            put(_kit("military/structure", fence, seed, length=size - 2), x, z, turn)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"military_patch_{variant}_{seed}", LAYOUT,
                           extra)


register("military", "building", building, BUILDINGS, ("military", "building"), LAYOUT, clips=building_clips,
         doc="barracks, a round-roofed hut, a command post, a guard tower, a checkpoint, a pillbox, an ammo bunker, "
             "a radar station and a vehicle shed")
register("military", "structure", structure, STRUCTURES, ("military", "prop"), LAYOUT, clips=structure_clips,
         doc="a perimeter fence with razor wire, a basket barrier wall, a sandbag wall, a wire obstacle and "
             "concrete teeth",
         params={"length": Param(0.0, 0.0, 80.0, "length along +x (0: 16 m)")})
register("military", "vehicle", vehicle, VEHICLES, ("military", "vehicle"), LAYOUT, clips=vehicle_clips,
         doc="a jeep, a covered truck, an eight-wheeled carrier, a tank and a towed gun",
         params={"paint": Param("auto", choices=["auto"] + sorted(PAINTS), doc="olive, woodland or desert")})
register("military", "prop", prop, PROPS, ("military", "prop"), LAYOUT, clips=prop_clips,
         doc="ammo crates, fuel drums, a camouflage net, a tent, bunks, lockers, a pop-up target, a tank trap, a "
             "searchlight, a generator, a radio mast, an obstacle wall and sandbags")
register("military", "ground", ground, GROUNDS, ("military", "tile"), LAYOUT)
register("military", "patch", patch, PATCHES, ("military", "scatter"), LAYOUT,
         doc="a base, a checkpoint, a motor pool, a firing range and an outpost on 8 m ground tiles",
         params={"size": Param(64.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer things than usual")})
