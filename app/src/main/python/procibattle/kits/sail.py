"""The age of sail kit: square riggers, harbours and pirate coves. Sailing
ships from a sloop to a three-decker (a sloop, a schooner, a brig, a
frigate, a ship of the line, a merchantman and a longboat); harbour
buildings (a tavern, a warehouse with its hoist, a customs house, a sea
fort's gun battery, a shipwright's slip with a hull in frame, a pier that
runs on and a treadwheel crane); cannons, shot, anchors, a capstan and a
ship's wheel that turn, kegs, chests (one full of gold), rope, nets,
lanterns and barrels; palms, beach grass and sea grape; parrots, gulls
and ship's rats on beast rigs; ground tiles; and patches: a harbour
front, a pirate cove, a naval fort and a shipwreck beach. Everything but
the animals is on the "pennant" atlas, which the carnival kit shares.

Ships point their bows along +z with the main deck at y = 0 (walkable) and
meta["waterline"] below it. Each mast's square sails are one part
(sail_0, sail_1...) that braces round its mast, a fore-and-aft sail swings
on its boom, and the "sail" clip moves them all. meta["guns"] lists the
gun ports and deck guns as [x, y, z, side]; meta["masts"] the masts as
[x, foot y, z, height]; flag sets the colours flown (ensign, black_flag or
signal_flags).
"""

import math

from .. import assembly as asm
from .. import beast, registry, scatter
from .. import shapes as S
from ..mesh import Mesh, box, cylinder, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from ..shipplan import half_width
from . import houses as H
from . import nature as N
from .boats import _hull, _skin
from .frost import fin, floor, meta_size

LAYOUT = "pennant"
TAU = N.TAU
FLAGS = ["ensign", "black_flag", "signal_flags"]


def _rng(*key):
    return N.rng_for("sail", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _place(m, mesh, x, z, turn=0.0, y=0.0):
    m.merge(mesh.transformed(rot_y(turn)), translate(x, y, z))


def _flag(m, at, w, h, mat):
    """A flag flying aft (-z) from a point on its staff."""
    x, y, z = at
    pts = [(x, y, z), (x, y, z - w), (x + 0.05, y - h, z - w * 0.95), (x, y - h, z)]
    m.poly(pts, mat, uvs=[(1.0, 0.0), (0.0, 0.0), (0.0, 1.0), (1.0, 1.0)])
    m.poly(pts[::-1], mat, uvs=[(1.0, 1.0), (0.0, 1.0), (0.0, 0.0), (1.0, 0.0)])


def _line(m, a, b, r=0.02, mat="rope"):
    m.merge(N.limb([a, b], [r, r], mat, 3))


def cannon_mesh(L=2.2, r=0.17, mat="iron", carriage=True):
    """A muzzle-loader along +z on a wheeled carriage (or just the barrel)."""
    c = Mesh()
    if carriage:
        for sx in (-1, 1):
            c.merge(box(0.08, 0.45, L * 0.55, "oak", center=(sx * 0.22, 0.32, -L * 0.1), top=(1.0, 0.7)))
            for z in (L * 0.12, -L * 0.32):
                c.merge(cylinder(0.17, 0.17, 0.08, "oak", 8, "x", (sx * 0.3, 0.17, z)))
        c.merge(box(0.5, 0.08, L * 0.5, "oak", center=(0.0, 0.16, -L * 0.1)))
    barrel = S.lathe([(r * 1.25, 0.0), (r * 1.2, L * 0.2), (r * 1.05, L * 0.22), (r * 0.85, L * 0.9), (r * 1.0, L * 0.94),
                      (r * 1.0, L), (r * 0.5, L)], 10, mat)
    barrel.merge(sphere(r * 0.55, mat, 3, 6, (0.0, -r * 0.4, 0.0)))
    c.merge(barrel.transformed(rot_x(math.pi / 2)), translate(0.0, 0.62 if carriage else 0.0, -L * 0.35))
    return c


# --------------------------------------------------------------------------- ships

SHIPS = ["sloop", "schooner", "brig", "frigate", "ship_of_the_line", "merchantman", "longboat"]
# length, beam, depth, draught, masts (z as a fraction of L, height), gun rows, bulwark
_SPEC = {
    "sloop": (14.0, 4.4, 2.0, 1.6, [(0.1, 15.0)], 0, 0.7),
    "schooner": (20.0, 5.0, 2.4, 1.9, [(0.2, 18.0), (-0.12, 19.0)], 0, 0.8),
    "brig": (24.0, 6.6, 3.2, 2.6, [(0.2, 20.0), (-0.12, 21.0)], 1, 1.0),
    "frigate": (34.0, 9.0, 4.6, 3.8, [(0.27, 26.0), (0.02, 29.0), (-0.24, 23.0)], 1, 1.1),
    "ship_of_the_line": (42.0, 11.5, 7.0, 5.6, [(0.27, 31.0), (0.02, 34.0), (-0.24, 27.0)], 2, 1.2),
    "merchantman": (28.0, 8.0, 4.2, 3.4, [(0.25, 22.0), (0.0, 25.0), (-0.24, 19.0)], 0, 1.0),
}


def _ports(body, h, rows, n, mat="gunport_row"):
    """Strips of gun ports along both sides (one tile shows two ports),
    following the hull; returns the ports as [x, y, z, side]."""
    L = h["L"]
    guns = []
    for row in range(rows):
        y0, y1 = -1.7 - row * 2.1, -0.6 - row * 2.1
        zs = [-L * 0.36 + L * 0.68 * k / n for k in range(n + 1)]
        for side in (-1, 1):
            for za, zb in zip(zs, zs[1:]):
                pts = []
                for z, y in ((za, y0), (zb, y0), (zb, y1), (za, y1)):
                    pts.append((side * (half_width(h, z, y) + 0.03), y, z))
                uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
                if side < 0:
                    uvs = [(1.0, 1.0), (0.0, 1.0), (0.0, 0.0), (1.0, 0.0)]
                body.poly(pts, mat, outward=(0.0, (y0 + y1) / 2, (za + zb) / 2), uvs=uvs)
                for f in (0.25, 0.75):
                    z = za + (zb - za) * f
                    guns.append([round(side * half_width(h, z, (y0 + y1) / 2), 2), round((y0 + y1) / 2, 2), round(z, 2),
                                 side])
    return guns


def _square_sails(L_yard, foot, top, courses, mat, rng):
    """A mast's square sails, one above another between foot and top, with
    their yards, as one part's mesh in the mast's frame."""
    sm = Mesh()
    hgt = (top - foot) / courses
    for k in range(courses):
        y0 = foot + k * hgt
        w0 = L_yard * (1.0 - 0.17 * k)
        w1 = L_yard * (1.0 - 0.17 * (k + 1))
        belly = 0.25 + 0.15 * rng.random()
        pts = [(-w0 / 2, y0 + 0.1, belly * 0.3), (w0 / 2, y0 + 0.1, belly * 0.3), (w1 / 2, y0 + hgt - 0.2, 0.0),
               (-w1 / 2, y0 + hgt - 0.2, 0.0)]
        mid = [(0.0, y0 + hgt * 0.45, belly)]
        for a, b in zip(pts, pts[1:] + pts[:1]):                     # a little belly in the wind
            sm.poly([a, b, mid[0]], mat)
            sm.poly([b, a, mid[0]], mat)
        sm.merge(cylinder(0.07, 0.07, w1 + 0.6, "oak", 5, "x", (0.0, y0 + hgt - 0.12, -0.12)))
    sm.merge(cylinder(0.08, 0.08, L_yard + 0.6, "oak", 5, "x", (0.0, foot + 0.05, -0.12)))
    return sm


def ship(variant="brig", seed=0, flag="auto"):
    """A sailing ship, bow along +z (see the module doc)."""
    rng = _rng("ship", variant, seed)
    flag = flag if flag in FLAGS else ("black_flag" if rng.random() < 0.25 else "ensign")
    m = _model(f"sail_{variant}_{seed}", "boat", variant=variant, flag=flag, waterline=0.0, sails=[], masts=[],
               guns=[], helm=[0.0, 0.0, 0.0], walkable=True)
    body = Mesh()
    m.add("body", body)
    with uv_density(1.0):
        if variant == "longboat":
            L, B = 8.0, 2.2
            h = _hull(L, B, 1.0, 0.55, bow=0.35, bow_p=1.4, stern=0.3, stern_p=1.6, transom=0.35, full=2.0,
                      keel_rise=0.2, sheer=0.3, sheer_aft=0.2)
            body.merge(_skin(h, rng.pick(["hull_white", "hull_red", "hull_planks"]), rail="oak"))
            for z in (-2.4, -0.8, 0.8, 2.4):
                body.merge(box(B * 0.85, 0.06, 0.3, "planks", center=(0.0, -0.25, z)))
            for name, side in (("oars_l", -1), ("oars_r", 1)):
                bank = Mesh()
                for z in (-1.6, 0.0, 1.6):
                    bank.merge(N.limb([(-side * 0.5, 0.3, z), (0.0, 0.0, z), (side * 2.8, -1.1, z - 0.2)],
                                      [0.03, 0.03, 0.025], "oak", 4))
                    bank.merge(box(0.04, 0.6, 0.16, "oak", center=(side * 2.7, -1.05, z - 0.2)).transformed(rot_z(0.0)))
                m.add(name, bank, (side * (B / 2 - 0.05), 0.1, 0.0), parent="body")
                H.joint(m, name, "z", -0.22, 0.22)
            body.merge(box(0.6, 0.4, 0.5, "sacks", center=(0.0, -0.3, -3.0)))
            m.meta.update(waterline=-0.55, helm=[0.0, -0.2, -3.2], oars=["oars_l", "oars_r"])
            meta_size(m)
            return m
        L, B, D, draught, masts, rows, bulw = _SPEC[variant]
        h = _hull(L, B, D, draught, bow=0.32, bow_p=1.5, stern=0.25, stern_p=2.0, transom=0.6, full=2.6,
                  keel_rise=0.2, bulwark=bulw, sheer=0.9 + L * 0.02, sheer_aft=1.4 + L * 0.03)
        hull = {"sloop": "hull_navy", "schooner": "hull_white", "merchantman": "hull_planks"}.get(variant, "hull_black")
        body.merge(_skin(h, hull, bottom="copper_sheathing" if variant != "sloop" else "pitch", boot="pitch",
                         rail="oak"))
        body.merge(box(B * 0.92, 0.06, L * 0.9, "deck", center=(0.0, -0.03, -L * 0.02)))
        if rows:
            m.meta["guns"] += _ports(body, h, rows, {1: 5 if L < 30 else 7, 2: 9}[rows])
        else:                                                           # a painted band where ports would be
            for side in (-1, 1):
                zs = [-L * 0.4 + L * 0.8 * k / 8 for k in range(9)]
                for za, zb in zip(zs, zs[1:]):
                    pts = [(side * (half_width(h, z, y) + 0.02), y, z) for z, y in ((za, -0.9), (zb, -0.9), (zb, -0.6),
                                                                                    (za, -0.6))]
                    body.poly(pts, "paint_yellow" if variant != "merchantman" else "white_paint",
                              outward=(0.0, -0.75, (za + zb) / 2))
        if variant in ("brig", "sloop", "schooner"):                   # deck guns
            for k in range(2 if variant == "sloop" else 3):
                z = -L * 0.2 + k * L * 0.18
                for side in (-1, 1):
                    gun = cannon_mesh(1.4, 0.11).transformed(rot_y(side * math.pi / 2))
                    x = side * (half_width(h, z, 0.0) - 1.0)
                    body.merge(gun, translate(x, 0.0, z))
                    m.meta["guns"].append([round(x, 2), 0.6, round(z, 2), side])
        qd = L * 0.22                                                   # the quarterdeck, its rail and the stern
        qh = 1.2 if L > 25 else 0.6
        zq0 = -L / 2 + 0.5
        H.floor_slab(body, -B * 0.42, zq0, B * 0.42, zq0 + qd, 0.0, qh, "hull_planks", "deck_teak", 1.0)
        tw = half_width(h, -L / 2 + 0.6, 0.0) * 1.6
        body.merge(box(tw, qh + bulw + 1.2, 0.08, "stern_windows", center=(0.0, (qh + bulw + 1.2) / 2 - 0.6, -L / 2 + 0.35)))
        body.merge(box(tw + 0.3, 0.5, 0.12, "gilded_carving", center=(0.0, qh + bulw + 0.85, -L / 2 + 0.33)))
        if L > 25:                                                      # the forecastle
            H.floor_slab(body, -B * 0.35, L * 0.28, B * 0.35, L * 0.4, 0.0, 0.9, "hull_planks", "deck_teak", 1.0)
        wheel = H.wheel(0.55, 0.06, hub="oak", spokes=8, rim="oak").transformed(rot_y(math.pi / 2))
        body.merge(wheel, translate(0.0, qh + 1.0, zq0 + qd * 0.6))
        body.merge(box(0.12, 0.9, 0.12, "oak", center=(0.0, qh + 0.45, zq0 + qd * 0.6 - 0.1)))
        m.meta["helm"] = [0.0, qh, round(zq0 + qd * 0.6 - 0.8, 2)]
        bs = L * 0.25                                                   # the bowsprit
        body.merge(N.limb([(0.0, 0.6, L / 2 - 1.0), (0.0, 0.6 + bs * 0.35, L / 2 + bs * 0.9)], [0.18, 0.08], "oak", 6))
        body.merge(S.lathe([(0.0, 0.0), (0.25, 0.3), (0.2, 0.9), (0.12, 1.2), (0.0, 1.35)], 8, "gilded_carving")
                   .transformed(rot_x(1.0)), translate(0.0, -0.6, L / 2 + 0.1))      # a gilt figurehead
        tops = []
        fore = None
        sail_mat = "sail_patched" if flag == "black_flag" else "sailcloth"
        square = variant not in ("sloop", "schooner")
        for i, (fz, mh) in enumerate(masts):
            z = L * fz
            r = 0.16 + L * 0.005
            body.merge(cylinder(r, r * 0.5, mh, "oak", 6, "y", (0.0, mh / 2, z)))
            body.merge(cylinder(0.7, 0.7, 0.15, "oak", 8, "y", (0.0, mh * 0.62, z)))        # the top
            m.meta["masts"].append([0.0, 0.0, round(z, 2), mh])
            tops.append((0.0, mh, z))
            for side in (-1, 1):                                          # shrouds
                for k in range(3):
                    zz = z - 0.6 + k * 0.6
                    _line(body, (side * (half_width(h, zz, 0.0) + 0.05), bulw, zz), (side * 0.3, mh * 0.6, z))
            name = f"sail_{i}"
            if square:
                part = _square_sails(B * 1.9 * (1.0 - 0.1 * abs(i - 1)), 3.0, mh * 0.92, 3 if mh > 22 else 2, sail_mat,
                                     rng)
                if variant == "merchantman" or rng.random() < 0.2:
                    part.merge(cylinder(0.05, 0.05, 0.1, "oak", 4, "y", (0.0, mh * 0.5, 0.0)))
            else:                                                         # a gaff sail aft of the mast on its boom
                part = Mesh()
                boom = L * 0.42 if i == len(masts) - 1 else L * 0.3
                pts = [(0.0, 1.6, -0.2), (0.0, 1.6, -boom), (0.0, mh * 0.62, -boom * 0.75), (0.0, mh * 0.82, -0.2)]
                part.poly(pts, sail_mat)
                part.poly(pts[::-1], sail_mat)
                part.merge(N.limb([(0.0, 1.5, 0.0), (0.0, 1.5, -boom)], [0.08, 0.06], "oak", 5))
                part.merge(N.limb([(0.0, mh * 0.82, 0.0), (0.0, mh * 0.62, -boom * 0.78)], [0.06, 0.05], "oak", 5))
            m.add(name, part, (0.0, 0.0, z), parent="body")
            H.joint(m, name, "y", -0.6, 0.6)
            m.meta["sails"].append(name)
            if fore is None:
                fore = (z, mh)
        jib = [(0.0, 0.9 + bs * 0.33, L / 2 + bs * 0.85), (0.0, fore[1] * 0.75, fore[0] + 0.2), (0.0, 2.2, fore[0] + 1.0)]
        body.poly(jib, sail_mat)
        body.poly(jib[::-1], sail_mat)
        _line(body, (0.0, 0.6 + bs * 0.35, L / 2 + bs * 0.9), (0.0, fore[1] * 0.95, fore[0]))
        for a, b in zip(tops, tops[1:]):                                  # stays between the mastheads
            _line(body, (0.0, b[1] * 0.95, b[2]), (0.0, a[1] * 0.7, a[2]))
        last = tops[-1]
        body.merge(cylinder(0.04, 0.04, 3.0, "oak", 4, "y", (0.0, qh + 1.5, -L / 2 + 0.8)))       # the ensign staff
        _flag(body, (0.0, qh + 2.9, -L / 2 + 0.75), 2.2 + L * 0.03, 1.4 + L * 0.02, flag)
        _flag(body, (0.0, last[1] + 0.4, last[2] - 0.05), 2.0, 0.5, "signal_flags" if flag != "black_flag" else
              "black_flag")
        body.merge(box(1.2, 0.5, 1.6, {"default": "oak", "top": "planks"}, center=(0.0, 0.25, L * 0.05 - 2.5)))  # hatch
        for k in range(2):
            body.merge(cylinder(0.3, 0.3, 0.7, "barrel", 8, "y", (B * 0.25, 0.35, -L * 0.05 + k * 0.7)))
        body.merge(cylinder(0.3, 0.35, 0.8, "oak", 8, "y", (0.0, 0.4, -L * 0.1)))               # capstan
        if L > 25:
            lantern = Mesh()
            lantern.merge(box(0.35, 0.5, 0.35, "lamp_amber", center=(0.0, 0.0, 0.0), top=(1.2, 1.2)))
            lantern.merge(cylinder(0.24, 0.0, 0.3, "gold", 6, "y", (0.0, 0.4, 0.0)))
            body.merge(lantern, translate(0.0, qh + bulw + 1.8, -L / 2 + 0.2))
            asm.add_socket(m, "light", (0.0, qh + bulw + 1.8, -L / 2 + 0.2), (0.0, 0.0, -1.0), part="body", kind="light")
        m.meta["waterline"] = -draught
        asm.add_socket(m, "helm", tuple(m.meta["helm"]), (0.0, 0.0, 1.0), part="body", kind="seat")
        asm.add_socket(m, "deck", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), part="body", kind="spawn")
        for side in (-1, 1):
            asm.add_socket(m, f"gangway_{'e' if side > 0 else 'w'}", (side * B / 2, 0.0, 0.0), (side, 0.0, 0.0),
                           part="body", kind="door")
    meta_size(m)
    return m


def ship_clips(variant, seed=0, **params):
    build = lambda: ship(variant, seed, **params)  # noqa: E731
    return asm.joint_clips(build, 8, 6, "row" if variant == "longboat" else "sail")


# --------------------------------------------------------------------------- the harbour

BUILDINGS = ["tavern", "warehouse", "customs_house", "fort_battery", "shipwright", "pier", "treadwheel_crane"]


def building(variant="tavern", seed=0, length=0.0):
    """Harbour buildings, fronts to +z. pier runs `length` metres along +x
    (0 means 16 m) with end sockets; the crane's wheel and jib turn in
    "run"."""
    rng = _rng("building", variant, seed)
    m = _model(f"sail_{variant}_{seed}", "building")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "tavern":
            W, D, fh = 9.0, 7.0, 3.0
            H.floor_slab(b, -W / 2, -D / 2, W / 2, D / 2, -0.05, 0.3, "stone", "planks", 2.0)
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.3, 0.3 + fh, "stone", 2.0)
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.3 + fh, 0.3 + 2 * fh, "plaster", 2.0)
            H.half_timber(b, -W / 2, -D / 2, W / 2, D / 2, 0.3 + fh, 0.3 + 2 * fh, "dark_wood")
            H.gable_roof(b, -W / 2, -D / 2, W / 2, D / 2, 0.3 + 2 * fh, 2.6, "wood_shingle", "plaster", overhang=0.4,
                         trim="dark_wood", under="dark_wood")
            H.door(b, (-1.5, 0.3, D / 2), (0.0, 1.0), 1.2, 2.2, "dark_wood", "dark_wood", 0.1)
            for x in (1.0, 3.0):
                H.window(b, (x, 1.7, D / 2), (0.0, 1.0), 1.0, 1.0, "lamp_amber", "dark_wood", sill=True)
            for x in (-3.0, 0.0, 3.0):
                H.window(b, (x, 0.3 + fh + 1.5, D / 2), (0.0, 1.0), 0.8, 1.0, "glass", "dark_wood", sill=False)
            b.merge(N.limb([(-3.0, 3.0, D / 2), (-3.0, 3.0, D / 2 + 1.2)], [0.05, 0.05], "iron", 4))   # the sign
            b.merge(box(0.9, 0.7, 0.05, "tavern_sign", center=(-3.0, 2.45, D / 2 + 0.9)).transformed(rot_y(0.0)))
            b.merge(box(0.05, 0.7, 0.9, "tavern_sign", center=(-3.0, 2.45, D / 2 + 0.9)))
            b.merge(box(0.8, 3.5, 0.7, "brick", center=(W / 2 - 1.0, 0.3 + 2 * fh + 1.5, -1.0)))
            for k in range(3):
                b.merge(cylinder(0.3, 0.3, 0.8, "barrel", 8, "y", (2.2 + k * 0.7, 0.4, D / 2 + 0.6)))
            asm.add_socket(m, "door", (-1.5, 0.3, D / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-W / 2, 0.0, -D / 2), (W / 2, 0.3 + 2 * fh, D / 2))
            m.meta.update(floor=0.3, shop="tavern")
        elif variant == "warehouse":
            W, D, h = 12.0, 9.0, 7.5
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.0, h, "brick", 2.0)
            H.gable_roof(b, -W / 2, -D / 2, W / 2, D / 2, h, 3.0, "slate", "brick", ridge="z", overhang=0.3,
                         trim="weathered", under="planks")
            for y in (0.0, 3.6):
                H.door(b, (0.0, y, D / 2), (0.0, 1.0), 2.4, 3.0, "weathered", "dark_wood", 0.12)
            b.merge(N.limb([(0.0, h + 1.6, D / 2), (0.0, h + 1.6, D / 2 + 1.6)], [0.12, 0.1], "oak", 5))  # the hoist
            b.merge(cylinder(0.15, 0.15, 0.1, "iron", 8, "x", (0.0, h + 1.45, D / 2 + 1.4)))
            _line(b, (0.0, h + 1.4, D / 2 + 1.5), (0.0, 1.6, D / 2 + 1.5))
            b.merge(box(0.8, 0.8, 0.8, "crate", center=(0.0, 1.2, D / 2 + 1.5)))
            for x in (-4.0, 4.0):
                H.window(b, (x, 5.0, D / 2), (0.0, 1.0), 1.2, 1.4, "glass", "weathered", sill=False)
            for k in range(rng.randrange(3, 6)):
                b.merge(box(0.9, 0.9, 0.9, rng.pick(["crate", "sacks"]), center=(-5.0 + k * 1.0, 0.45, D / 2 + 1.0)))
            asm.add_socket(m, "door", (0.0, 0.0, D / 2 + 0.3), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.add_socket(m, "hoist", (0.0, 1.0, D / 2 + 1.5), (0.0, 1.0, 0.0), part="body", kind="prop")
            asm.box_collider(m, "body", (-W / 2, 0.0, -D / 2), (W / 2, h, D / 2))
        elif variant == "customs_house":
            W, D, h = 10.0, 8.0, 7.0
            H.floor_slab(b, -W / 2, -D / 2, W / 2, D / 2, -0.05, 0.6, "fort_stone", "flagstone", 2.0)
            H.walls(b, -W / 2, -D / 2, W / 2, D / 2, 0.6, 0.6 + h, "plaster", 2.0)
            b.merge(box(W + 0.2, 0.3, D + 0.2, "white_paint", center=(0.0, 0.6 + h / 2, 0.0)))
            H.hip_roof(b, -W / 2, -D / 2, W / 2, D / 2, 0.6 + h, 2.6, "slate", trim="white_paint", under="planks")
            H.door(b, (0.0, 0.6, D / 2), (0.0, 1.0), 1.6, 2.8, "dark_wood", "white_paint", 0.14)
            for x in (-3.4, -1.7, 1.7, 3.4):
                for y in (2.3, 5.3):
                    H.window(b, (x, y, D / 2), (0.0, 1.0), 0.9, 1.5, "glass", "white_paint", sill=True)
            for k in range(3):                                          # steps
                b.merge(box(3.0 - k * 0.3, 0.2, 0.4, "fort_stone", center=(0.0, 0.1 + k * 0.2, D / 2 + 1.0 - k * 0.4)))
            b.merge(box(0.08, 4.0, 0.08, "white_paint", center=(0.0, 0.6 + h + 4.0, 0.0)))
            _flag(b, (0.04, 0.6 + h + 5.9, 0.0), 2.0, 1.2, "ensign")
            asm.add_socket(m, "door", (0.0, 0.6, D / 2 + 1.4), (0.0, 0.0, 1.0), part="body", kind="door")
            asm.box_collider(m, "body", (-W / 2, 0.0, -D / 2), (W / 2, 0.6 + h, D / 2))
        elif variant == "fort_battery":
            W, D, h = 16.0, 8.0, 2.8
            H.floor_slab(b, -W / 2, -D / 2, W / 2, D / 2, -0.05, 1.0, "fort_stone", "flagstone", 2.0)
            n = 4
            for k in range(n + 1):                                      # merlons between embrasures
                x = -W / 2 + k * W / n
                w = 2.0 if 0 < k < n else 1.0
                xc = x if 0 < k < n else (x + 0.5 if k == 0 else x - 0.5)
                b.merge(box(w, h - 1.0, 1.6, "fort_stone", center=(xc, 1.0 + (h - 1.0) / 2, D / 2 - 0.8)))
            b.merge(box(W, 0.8, 1.6, "fort_stone", center=(0.0, 1.4, D / 2 - 0.8)))
            for sx in (-1, 1):
                b.merge(box(1.0, h - 1.0, D - 1.6, "fort_stone", center=(sx * (W / 2 - 0.5), 1.0 + (h - 1.0) / 2, -0.8)))
            for k in range(n):
                x = -W / 2 + (k + 0.5) * W / n
                b.merge(cannon_mesh(2.6, 0.18), translate(x, 1.0, D / 2 - 2.2))
                m.meta.setdefault("guns", []).append([round(x, 2), 1.6, round(D / 2 - 0.5, 2), 0])
            for x in (-W / 2 + 2, W / 2 - 2):
                for k in range(6):                                      # shot ready by the guns
                    b.merge(sphere(0.12, "iron", 2, 6, (x + (k % 3) * 0.25, 1.12 + (k // 3) * 0.2, -D / 2 + 1.5)))
            b.merge(box(0.1, 7.0, 0.1, "dark_wood", center=(W / 2 - 1.2, 4.5, -D / 2 + 1.0)))
            _flag(b, (W / 2 - 1.16, 7.8, -D / 2 + 1.0), 2.6, 1.6, "ensign")
            for k in range(4):                                          # a ramp up at the back
                b.merge(box(2.0, 0.25 * (k + 1), 0.6, "fort_stone", center=(0.0, 0.125 * (k + 1), -D / 2 - 2.1 + k * 0.6)))
            asm.add_socket(m, "ramp", (0.0, 0.0, -D / 2 - 2.6), (0.0, 0.0, -1.0), part="body", kind="path")
            asm.box_collider(m, "body", (-W / 2, 0.0, D / 2 - 1.6), (W / 2, h, D / 2))
            m.meta.update(floor=1.0, walkable=True)
        elif variant == "shipwright":
            L = 20.0
            for k in range(6):                                          # the slipway down to the water (+z)
                b.merge(box(4.0, 0.2, 3.6, "planks", center=(0.0, 0.1, -L / 2 + 1.8 + k * 3.6)))
            for sx in (-1, 1):
                b.merge(box(0.3, 0.3, L, "oak", center=(sx * 1.3, 0.25, 0.0)))
            h = _hull(14.0, 4.8, 2.6, 2.0, transom=0.5, full=2.4, keel_rise=0.25, sheer=0.6, sheer_aft=1.0)
            for k in range(13):                                         # ribs of a hull in frame
                z = -6.5 + k * (13.0 / 12)
                pts = []
                for j in range(7):
                    y = -2.6 + 2.6 * j / 6
                    pts.append((half_width(h, z, y), y + 3.0, z))
                if pts[-1][0] < 0.1:
                    continue
                for side in (-1, 1):
                    rib = [(side * p[0], p[1], p[2]) for p in pts]
                    b.merge(N.limb(rib, [0.08] * len(rib), "oak", 4))
            b.merge(box(0.3, 0.4, 14.0, "oak", center=(0.0, 0.5, 0.0)))     # the keel on its blocks
            for k in range(5):
                b.merge(box(0.8, 0.4, 0.5, "dark_wood", center=(0.0, 0.2, -6.0 + k * 3.0)))
            for z in (-5.0, 0.0, 5.0):                                   # scaffolding
                for sx in (-1, 1):
                    b.merge(cylinder(0.06, 0.06, 4.0, "weathered", 5, "y", (sx * 3.4, 2.0, z)))
                b.merge(box(0.6, 0.06, 1.0, "planks", center=(-3.2, 2.0, z)))
            for k in range(rng.randrange(4, 7)):
                b.merge(box(4.0, 0.15, 0.3, "oak", center=(4.5, 0.08 + k * 0.15, -4.0)))
            asm.box_collider(m, "body", (-3.5, 0.0, -7.0), (3.5, 3.0, 7.0))
            m.meta["building"] = "hull"
        elif variant == "pier":
            L = length or 16.0
            W = 3.0
            n = max(1, round(L / 3.0))
            b.merge(box(L, 0.2, W, "deck", center=(L / 2, 1.1, 0.0)))
            for i in range(n + 1):
                for sz in (-1, 1):
                    b.merge(cylinder(0.15, 0.15, 3.2, "dark_wood", 7, "y", (L * i / n, -0.4, sz * (W / 2 - 0.1))))
            for i in range(n):
                for sz in (-1, 1):
                    b.merge(box(L / n, 0.18, 0.12, "dark_wood", center=(L * (i + 0.5) / n, 0.9, sz * (W / 2 - 0.06))))
            for k in range(max(1, n // 2)):
                x = L * (k + 0.5) / max(1, n // 2)
                b.merge(S.lathe([(0.16, 0.0), (0.14, 0.4), (0.22, 0.5), (0.2, 0.55), (0.0, 0.56)], 8, "iron"),
                        translate(x, 1.2, W / 2 - 0.3))
            H.run_sockets(m, L)
            m.meta.update(length=L, deck=1.2, walkable=True)
            asm.add_socket(m, "berth", (L / 2, 1.2, W / 2 + 0.5), (0.0, 0.0, 1.0), part="body", kind="dock")
            asm.box_collider(m, "body", (0.0, 1.0, -W / 2), (L, 1.2, W / 2))
        elif variant == "treadwheel_crane":
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(N.limb([(sx * 1.2, 0.0, sz * 1.2), (sx * 0.3, 6.0, sz * 0.3)], [0.14, 0.1], "oak", 5))
            b.merge(box(1.2, 0.3, 1.2, "oak", center=(0.0, 6.1, 0.0)))
            wheel = Mesh()
            wheel.merge(S.lathe([(2.0, -0.7), (2.1, -0.7), (2.1, 0.7), (2.0, 0.7)], 16, "planks", caps=False,
                                follow=True).transformed(rot_z(math.pi / 2)))
            for k in range(8):
                a = TAU * k / 8
                for sx in (-0.7, 0.7):
                    wheel.merge(box(0.08, 2.0, 0.08, "oak", center=(sx, 1.0, 0.0)), rot_x(a))
            wheel.merge(cylinder(0.12, 0.12, 2.2, "iron", 8, "x", (0.0, 0.0, 0.0)))
            m.add("wheel", wheel, (0.0, 2.2, -1.6), parent="body")
            H.joint(m, "wheel", "x", 0.0, TAU, spin=TAU / 8)
            jib = Mesh()
            jib.merge(N.limb([(0.0, 0.0, 0.0), (0.0, 1.8, 5.0)], [0.15, 0.1], "oak", 5))
            _line(jib, (0.0, 1.7, 4.9), (0.0, -4.5, 4.9))
            jib.merge(box(0.6, 0.6, 0.6, "crate", center=(0.0, -4.8, 4.9)))
            m.add("jib", jib, (0.0, 6.2, 0.0), parent="body")
            H.joint(m, "jib", "y", -0.8, 0.8)
            asm.box_collider(m, "body", (-1.2, 0.0, -1.2), (1.2, 6.0, 1.2))
        else:
            raise ValueError(variant)
    if variant != "pier":
        m.parts["body"].mesh = floor(b, -0.05)
    meta_size(m)
    return m


def building_clips(variant, seed=0, **params):
    build = lambda: building(variant, seed, **params)  # noqa: E731
    if variant == "treadwheel_crane":
        return asm.joint_clips(build, 8, 8, "run")
    return H.idle(build)


# --------------------------------------------------------------------------- props

PROPS = ["cannon", "cannonball_pile", "anchor", "capstan", "ships_wheel", "powder_keg", "sea_chest", "treasure_chest",
         "rope_coil", "net_rack", "lantern", "barrel_stack"]


def prop(variant="cannon", seed=0):
    """Things of the deck and the quay. The cannon's barrel elevates
    ("aim"); the capstan and the ship's wheel turn and the chests open
    ("run" and "open")."""
    rng = _rng("prop", variant, seed)
    m = _model(f"sail_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "cannon":
            L = rng.uniform(2.2, 2.8)
            carriage = cannon_mesh(L, 0.17)
            body_only = Mesh()
            body_only.tris = [t for t in carriage.tris if t[6] == "oak"]
            barrel = Mesh()
            barrel.tris = [t for t in carriage.tris if t[6] != "oak"]
            b.merge(body_only)
            m.add("barrel", barrel.transformed(translate(0.0, -0.62, 0.0)), (0.0, 0.62, 0.0), parent="body")
            H.joint(m, "barrel", "x", -0.25, 0.05)
            asm.add_socket(m, "muzzle", (0.0, 0.62, L * 0.65), (0.0, 0.0, 1.0), part="body", kind="weapon")
            m.meta.update(weapon="cannon", reload=40.0)
        elif variant == "cannonball_pile":
            k = 0
            for layer in range(3):
                n = 3 - layer
                for i in range(n):
                    for j in range(n):
                        b.merge(sphere(0.12, "iron", 4, 8, ((i - (n - 1) / 2) * 0.25, 0.12 + layer * 0.2,
                                                           (j - (n - 1) / 2) * 0.25)))
                        k += 1
            b.merge(box(0.9, 0.05, 0.9, "oak", center=(0.0, 0.0, 0.0)))
        elif variant == "anchor":
            a = Mesh()
            a.merge(cylinder(0.07, 0.07, 2.2, "iron", 6, "y", (0.0, 1.1, 0.0)))
            a.merge(cylinder(0.05, 0.05, 1.4, "oak", 6, "x", (0.0, 1.95, 0.0)))
            a.merge(S.lathe([(0.15, -0.03), (0.2, -0.03), (0.2, 0.03), (0.15, 0.03)], 8, "iron", follow=True)
                    .transformed(rot_x(math.pi / 2)), translate(0.0, 2.3, 0.0))
            pts = [(math.sin(t) * 0.75, 0.75 - math.cos(t) * 0.75 + 0.1, 0.0) for t in (-1.2, -0.6, 0.0, 0.6, 1.2)]
            a.merge(N.limb(pts, [0.07] * 5, "iron", 6))
            for s in (-1, 1):
                tip = pts[0] if s < 0 else pts[-1]
                a.merge(box(0.3, 0.2, 0.04, "iron", center=(tip[0], tip[1] + 0.05, 0.0)).transformed(rot_z(0.0)))
            b.merge(a.transformed(rot_x(-1.2)), translate(0.0, 0.1, 0.0))
        elif variant == "capstan":
            b.merge(cylinder(0.5, 0.5, 0.1, "oak", 10, "y", (0.0, 0.05, 0.0)))
            drum = Mesh()
            drum.merge(S.lathe([(0.4, 0.0), (0.28, 0.4), (0.3, 0.7), (0.45, 0.85), (0.45, 1.0), (0.0, 1.0)], 10, "oak"))
            for k in range(6):
                a = TAU * k / 6
                drum.merge(cylinder(0.04, 0.04, 1.6, "oak", 5, "x", (0.8, 0.92, 0.0)), rot_y(a))
            m.add("drum", drum, (0.0, 0.1, 0.0), parent="body")
            H.joint(m, "drum", "y", 0.0, TAU, spin=TAU / 6)
        elif variant == "ships_wheel":
            b.merge(box(0.3, 1.0, 0.3, "oak", center=(0.0, 0.5, 0.0)))
            b.merge(box(0.5, 0.1, 0.5, "oak", center=(0.0, 0.05, 0.0)))
            wheel = H.wheel(0.55, 0.06, hub="brass", spokes=8, rim="oak").transformed(rot_y(math.pi / 2))
            for k in range(8):                                           # the handles past the rim
                a = TAU * k / 8
                wheel.merge(cylinder(0.025, 0.02, 0.18, "oak", 4, "y", (0.0, 0.64, 0.0)), rot_z(a))
            m.add("wheel", wheel, (0.0, 1.05, 0.2), parent="body")
            H.joint(m, "wheel", "z", 0.0, TAU, spin=TAU / 8)
            asm.add_socket(m, "helm", (0.0, 0.0, -0.6), (0.0, 0.0, 1.0), part="body", kind="seat")
        elif variant == "powder_keg":
            for k in range(rng.randrange(1, 4)):
                x, z = (k % 2) * 0.55 - 0.25, (k // 2) * 0.55
                b.merge(S.lathe([(0.2, 0.0), (0.24, 0.25), (0.2, 0.5)], 10, "powder_keg"), translate(x, 0.0, z))
            m.meta["hazard"] = "explosive"
        elif variant in ("sea_chest", "treasure_chest"):
            w, d, hh = (1.0, 0.6, 0.5) if variant == "sea_chest" else (0.9, 0.55, 0.45)
            mat = "leather" if variant == "sea_chest" else "dark_wood"
            b.merge(box(w, hh, d, mat, center=(0.0, hh / 2, 0.0)))
            for x in (-w / 2 + 0.1, w / 2 - 0.1):
                b.merge(box(0.06, hh + 0.01, d + 0.01, "brass" if variant == "treasure_chest" else "iron",
                            center=(x, hh / 2, 0.0)))
            lid = Mesh()
            lid.merge(cylinder(d / 2, d / 2, w, mat, 8, "x", (0.0, 0.0, d / 2)))
            lid.tris = [t for t in lid.tris if (t[0][1] + t[1][1] + t[2][1]) / 3 >= -1e-6]
            lid.merge(box(w, 0.01, d, mat, center=(0.0, 0.005, d / 2)))
            lid.merge(box(0.1, 0.12, 0.04, "brass", center=(0.0, 0.0, d + 0.01)))
            m.add("lid", lid, (0.0, hh, -d / 2), parent="body")
            H.joint(m, "lid", "x", -1.6, 0.0)
            if variant == "treasure_chest":
                b.merge(box(w * 0.9, 0.02, d * 0.9, "gold_pile", center=(0.0, hh - 0.05, 0.0)))
                for _ in range(8):
                    b.merge(cylinder(0.05, 0.05, 0.015, "gold", 8, "y",
                                     (rng.uniform(-0.6, 0.6), 0.01, rng.uniform(0.35, 0.7))))
                m.meta["loot"] = "treasure"
            asm.add_socket(m, "loot", (0.0, hh, 0.0), (0.0, 1.0, 0.0), part="body", kind="loot")
        elif variant == "rope_coil":
            for k in range(5):
                b.merge(S.lathe([(0.25 + k * 0.05, 0.0), (0.3 + k * 0.05, 0.0), (0.3 + k * 0.05, 0.06),
                                 (0.25 + k * 0.05, 0.06)], 12, "rope", follow=True), translate(0.0, k * 0.055, 0.0))
            b.merge(N.limb([(0.5, 0.25, 0.0), (0.8, 0.1, 0.2), (1.1, 0.03, 0.1)], [0.03] * 3, "rope", 4))
        elif variant == "net_rack":
            for x in (-1.2, 1.2):
                b.merge(cylinder(0.06, 0.06, 2.0, "driftwood", 5, "y", (x, 1.0, 0.0)))
            b.merge(cylinder(0.05, 0.05, 2.6, "driftwood", 5, "x", (0.0, 1.95, 0.0)))
            fin(b, [(-1.15, 1.9, 0.02), (1.15, 1.9, 0.02), (1.1, 0.4, 0.1), (-1.1, 0.5, 0.06)], "net")
            for k in range(6):
                b.merge(sphere(0.06, "cloth_yellow", 2, 5, (-1.0 + k * 0.4, 1.9 - (k % 2) * 0.3, 0.06)))   # floats
        elif variant == "lantern":
            b.merge(box(0.3, 0.04, 0.3, "iron", center=(0.0, 0.02, 0.0)))
            b.merge(box(0.26, 0.4, 0.26, "lamp_amber", center=(0.0, 0.24, 0.0)))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    b.merge(box(0.025, 0.42, 0.025, "iron", center=(sx * 0.13, 0.24, sz * 0.13)))
            b.merge(cylinder(0.2, 0.04, 0.16, "iron", 6, "y", (0.0, 0.52, 0.0)))
            b.merge(S.lathe([(0.05, 0.0), (0.06, 0.03), (0.0, 0.06)], 6, "iron"), translate(0.0, 0.6, 0.0))
            asm.add_socket(m, "light", (0.0, 0.24, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
            m.meta.update(glows=True, light="lamp_amber")
        elif variant == "barrel_stack":
            for i in range(3):
                b.merge(cylinder(0.32, 0.32, 0.9, "barrel", 10, "x", (0.0, 0.32, -0.66 + i * 0.66)))
            for i in range(2):
                b.merge(cylinder(0.32, 0.32, 0.9, "barrel", 10, "x", (0.0, 0.88, -0.33 + i * 0.66)))
            b.merge(box(0.8, 0.8, 0.8, "crate", center=(1.0, 0.4, 0.2)))
        else:
            raise ValueError(variant)
    if variant not in ("capstan", "ships_wheel", "cannon"):
        m.parts["body"].mesh = floor(b)
    meta_size(m)
    lo, hi = b.bounds()
    asm.box_collider(m, "body", (lo[0] * 0.8, 0.0, lo[2] * 0.8), (hi[0] * 0.8, max(hi[1], 0.3), hi[2] * 0.8))
    return m


def prop_clips(variant, seed=0):
    build = lambda: prop(variant, seed)  # noqa: E731
    if variant == "cannon":
        return asm.joint_clips(build, 8, 6, "aim")
    if variant in ("capstan", "ships_wheel"):
        return asm.joint_clips(build, 8, 8, "run")
    if variant in ("sea_chest", "treasure_chest"):
        return asm.joint_clips(build, 8, 6, "open")
    return H.idle(build)


# --------------------------------------------------------------------------- plants

PLANTS = ["palm", "leaning_palm", "beach_grass", "sea_grape"]


def plant(variant="palm", seed=0):
    """Plants of a warm shore; their crowns sway in "sway"."""
    rng = _rng("plant", variant, seed)
    m = _model(f"sail_{variant}_{seed}", "plant")
    b = Mesh()
    m.add("body", b)
    crown = Mesh()
    pivot = (0.0, 0.0, 0.0)
    with uv_density(1.0):
        if variant in ("palm", "leaning_palm"):
            h = rng.uniform(5.0, 8.0)
            lean = rng.uniform(0.1, 0.4) if variant == "palm" else rng.uniform(1.5, 3.0)
            a = rng.uniform(0, TAU)
            pts = []
            for k in range(6):
                t = k / 5
                pts.append((math.cos(a) * lean * t ** 1.6, h * t, math.sin(a) * lean * t ** 1.6))
            b.merge(N.limb(pts, [0.24, 0.2, 0.18, 0.16, 0.15, 0.14], "palm_trunk", 7))
            top = pts[-1]
            pivot = top
            for k in range(rng.randrange(7, 10)):                       # fronds arching out and down
                fa = TAU * k / 8 + rng.uniform(-0.2, 0.2)
                L = rng.uniform(2.2, 3.2)
                c, s = math.cos(fa), math.sin(fa)
                spine = [(top[0] + c * L * t, top[1] + 0.6 * math.sin(t * math.pi * 0.8) - 1.2 * t * t, top[2] + s * L * t)
                         for t in (0.0, 0.3, 0.6, 1.0)]
                for i in range(3):
                    p0, p1 = spine[i], spine[i + 1]
                    w0, w1 = 0.5 * (1 - i / 3), 0.5 * (1 - (i + 1) / 3) + 0.02
                    fin(crown, [(p0[0] - s * w0, p0[1], p0[2] + c * w0), (p1[0] - s * w1, p1[1], p1[2] + c * w1),
                                (p1[0] + s * w1, p1[1], p1[2] - c * w1), (p0[0] + s * w0, p0[1], p0[2] - c * w0)], "palm_frond")
            for k in range(rng.randrange(2, 5)):
                ca = rng.uniform(0, TAU)
                crown.merge(sphere(0.13, "coconut", 3, 6, (top[0] + math.cos(ca) * 0.2, top[1] - 0.25,
                                                          top[2] + math.sin(ca) * 0.2)))
            m.meta.update(trunk_radius=0.24, harvest="coconuts")
        elif variant == "beach_grass":
            for _ in range(rng.randrange(3, 6)):
                c = (rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6))
                crown.merge(N.tuft(rng, 9, rng.uniform(0.4, 0.8), 0.12, "dry_grass", 0.025, 0.5, c=c))
        elif variant == "sea_grape":
            for _ in range(rng.randrange(4, 7)):
                c = (rng.uniform(-0.8, 0.8), rng.uniform(0.4, 1.2), rng.uniform(-0.8, 0.8))
                crown.merge(N.blob(c, rng.uniform(0.4, 0.6), "palm_frond", rng, (1.0, 0.8, 1.0), 0.25))
            b.merge(N.tuft(rng, 5, 0.5, 0.3, "driftwood", 0.04, 0.3))
            for _ in range(5):
                c = (rng.uniform(-0.8, 0.8), rng.uniform(0.4, 1.0), rng.uniform(-0.8, 0.8))
                crown.merge(sphere(0.05, "cloth_purple", 2, 4, c, (0.8, 1.4, 0.8)))
        else:
            raise ValueError(variant)
    if crown.tris:
        N.sway(m, crown, pivot, 0.03)
    if b.tris:
        m.parts["body"].mesh = floor(b)
    meta_size(m)
    return m


def plant_clips(variant, seed=0):
    return asm.joint_clips(lambda: plant(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- animals (beast rigs, folk atlas)

ANIMALS = {
    "parrot": ("flyer", dict(body=(0.06, 0.07, 0.12), head=0.05, span=0.6, chord=0.16, hover=1.6, wing="bird",
                             ears=0.0, beak=0.05, tail=0.18, fangs=False, coat="cloth_red", wing_mat="cloth_teal",
                             eyes="eye_yellow", beak_mat="horn", feet="claw"),
               ["cloth_red", "cloth_green", "cloth_teal", "cloth_yellow"], ("screech", "squeak", "screech", "squeak"),
               (0.0, 0.0)),
    "seagull": ("flyer", dict(body=(0.07, 0.07, 0.15), head=0.05, span=1.2, chord=0.2, hover=3.0, wing="bird",
                              ears=0.0, beak=0.06, tail=0.1, fangs=False, coat="fur_white", wing_mat="fur_grey",
                              eyes="eye_yellow", beak_mat="paint_yellow", feet="claw"),
                ["fur_white"], ("screech", "screech", "squeak", "screech"), (0.0, 0.0)),
    "ship_rat": ("quad", dict(length=0.32, shoulder=0.12, chest=(0.05, 0.05), hips=(0.06, 0.06), tuck=0.0, neck=0.04,
                              neck_r=0.035, neck_angle=0.15, head=0.08, head_r=0.03, snout=0.05, snout_r=0.015,
                              leg_r=0.012, paw=0.02, stance="straight", ears="round", ear=0.025, tail="thin",
                              tail_len=0.3, tail_r=0.01, tail_lift=-0.15, tail_mat="skin_pink", coat="fur_grey",
                              belly="fur_dark", eyes="eye_red"),
                 ["fur_grey", "fur_dark"], ("squeak", "squeak", "squeak", "squeak"), (0.8, 3.0)),
}

def animal(variant="parrot", seed=0):
    """Animals of ships and shores on procibattle.beast rigs (in the "folk" atlas)."""
    rng = _rng("animal", variant, seed)
    names = ("alert", "attack", "hurt", "die")
    plan, kw, coats, voice, speeds = ANIMALS[variant]
    cls = beast.Flyer if plan == "flyer" else beast.Quad
    spec = cls(**kw)
    spec.coat = rng.pick(coats)
    spec = spec.scaled(rng.uniform(0.9, 1.1))
    m = (beast.flyer if plan == "flyer" else beast.quadruped)(spec, f"sail_{variant}_{seed}")
    beast._finish(m)
    m.meta.update(kind="animal", animal=variant, voice={k: (v, 1.0) for k, v in zip(names, voice)})
    if speeds[0]:
        m.meta.update(walk_speed=speeds[0], run_speed=speeds[1])
    return m


def animal_clips(variant, seed=0):
    return beast.clips(animal(variant, seed))


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["beach_sand", "wet_sand", "dock", "cobble", "grass", "shallows"]


def ground(variant="beach_sand", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05. shallows is clear water
    over sand (meta water)."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"dock": "deck", "shallows": "water"}.get(variant, variant)
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 4.0 if variant == "shallows" else 2.0)
        if variant == "beach_sand":
            for _ in range(rng.randrange(2, 6)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(sphere(0.06, rng.pick(["shell", "starfish"]), 2, 5, (c[0], 0.05, c[1]), (1.0, 0.3, 1.0)))
        elif variant == "grass":
            for _ in range(rng.randrange(3, 6)):
                c = (rng.uniform(-3.5, 3.5), rng.uniform(-3.5, 3.5))
                m.merge(N.tuft(rng, 6, 0.3, 0.15, "grass", 0.03, 0.4, c=c), translate(0.0, 0.05, 0.0))
    return H.one(f"sail_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0], water=variant == "shallows")


PATCHES = ["harbour", "pirate_cove", "naval_fort", "shipwreck_beach"]


def _kit(aid, variant, seed=0, **params):
    return registry.build(aid, variant, seed=seed, **params)


def _wreck(seed):
    """A brig on its side in the sand, broken and stripped of sails."""
    m = ship("brig", seed, flag="black_flag")
    out = _model(f"sail_wreck_{seed}", "prop")
    hull = Mesh()
    hull.tris = [t for t in m.world_mesh().tris if max(t[0][1], t[1][1], t[2][1]) < 10.0 and
                 t[6] not in ("sail_patched", "sailcloth", "signal_flags", "black_flag", "rope")]
    tilt = hull.transformed(rot_z(1.0)).transformed(translate(0.0, 1.6, 0.0))
    broken = Mesh()
    broken.tris = [t for t in tilt.tris if (t[0][2] + t[1][2] + t[2][2]) / 3 < 8.0]
    out.add("body", floor(broken, 0.0))
    meta_size(out)
    asm.add_socket(out, "loot", (0.0, 0.5, 0.0), (0.0, 1.0, 0.0), part="body", kind="loot")
    return out


def patch(variant="harbour", seed=0, size=32.0, density=1.0):
    """A square of the age of sail, size metres a side (8 m steps), the sea
    to +z. harbour: a quay with a tavern, a warehouse, a crane, a pier and a
    ship alongside; pirate_cove: a palm beach with a longboat drawn up and
    treasure and a camp fire; naval_fort: a gun battery and its customs house over
    the water; shipwreck_beach: a wreck on the sand among flotsam."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE * 2, round(size / scatter.TILE) * scatter.TILE)
    half = size / 2
    dens = min(1.0, density)
    L = scatter.Layer
    extra, keep, paths = [], [], []

    floats = {}

    def put(model, x, z, turn=0.0, r=0.0):
        if model.meta.get("kind") == "boat":                            # afloat: its waterline on the shallows
            floats[f"feature_{len(extra)}"] = 0.05 - model.meta["waterline"]
        extra.append((model, (x, z), turn))
        if r:
            keep.append((x, z, r))

    shore = half - 8.0                                                  # the last row of tiles is sea

    def coast(land, wet="wet_sand"):
        return lambda i, j, x, z: ("sail/ground", "shallows" if z > shore else (wet if z > shore - 8 else land))
    flotsam = L("sail/prop", {"barrel_stack": 1, "rope_coil": 1}, 7.0, 0.3 * dens, 0.2, 0.9, 3)
    if variant == "harbour":
        tiles = lambda i, j, x, z: ("sail/ground", "shallows" if z > shore else ("dock" if z > shore - 8 else  # noqa
                                                                                 "cobble"))
        put(_kit("sail/building", "pier", seed, length=12.0), -6.0, shore + 1.0, -math.pi / 2)
        if half >= 16:
            put(_kit("sail/building", "tavern", seed), -half + 6.0, -half + 5.0, 0.0, 6.0)
            put(_kit("sail/building", "warehouse", seed), half - 7.5, -half + 6.0, 0.0, 8.0)
            put(_kit("sail/ship", "sloop", seed), 6.0, shore + 4.0, math.pi / 2, 0.0)
        put(_kit("sail/building", "treadwheel_crane", seed), 4.0, shore - 3.0, 0.0, 2.0)
        layers = [L("sail/prop", {"barrel_stack": 2, "cannonball_pile": 1, "anchor": 1, "rope_coil": 2, "lantern": 1},
                    5.0, 0.4 * dens, 0.3, 1.0, 4)]
    elif variant == "pirate_cove":
        tiles = coast("beach_sand")
        put(_kit("sail/ship", "longboat", seed), 3.0, shore + 1.5, 0.4, 2.5)
        put(_kit("sail/prop", "treasure_chest", seed), -4.0, -2.0, 0.6, 1.0)
        camp = Mesh()
        N.fire(camp, 0.1, 0.35)
        for k in range(6):
            a = TAU * k / 6
            camp.merge(N.rock(rng, 0.15, "stone", 0.6, c=(math.cos(a) * 0.6, math.sin(a) * 0.6)))
        put(H.one(f"sail_campfire_{seed}", camp, "prop", LAYOUT, glows=True), 0.0, 2.0, 0.0, 1.2)
        layers = [L("sail/plant", {"palm": 2, "leaning_palm": 3, "beach_grass": 2, "sea_grape": 1}, 5.0, 0.5 * dens,
                    0.4, 1.4, 4), flotsam]
    elif variant == "naval_fort":
        tiles = coast("grass", "beach_sand")
        put(_kit("sail/building", "fort_battery", seed), 0.0, shore - 6.0, 0.0, 9.0)
        if half >= 16:
            put(_kit("sail/building", "customs_house", seed), -half + 7.0, -half + 6.0, 0.0, 6.5)
        layers = [L("sail/prop", {"cannonball_pile": 2, "powder_keg": 1, "cannon": 1, "barrel_stack": 1}, 6.0,
                    0.35 * dens, 0.2, 1.0, 3), L("sail/plant", {"beach_grass": 1, "palm": 1}, 8.0, 0.3 * dens, 0.2, 1.0, 2)]
    elif variant == "shipwreck_beach":
        tiles = coast("beach_sand")
        put(_wreck(seed), 0.0, shore - 4.0, rng.uniform(-0.4, 0.4), 6.0)
        put(_kit("sail/prop", "sea_chest", seed), 6.0, shore - 9.0, 0.3, 0.8)
        layers = [flotsam, L("sail/plant", {"leaning_palm": 1, "beach_grass": 3}, 6.0, 0.4 * dens, 0.3, 1.2, 3),
                  L("coast/creature", {"crab": 1}, 6.0, 0.15 * dens, 0.5, 0.4, 2)]
    else:
        raise ValueError(variant)
    out = scatter.scatter(layers, size, seed, keep, paths, tiles, f"sail_patch_{variant}_{seed}", LAYOUT, extra)
    for name, y in floats.items():
        p = out.parts[name]
        p.offset = (p.offset[0], y, p.offset[2])
    return out


register("sail", "ship", ship, SHIPS, ("sail", "vehicle", "boat", "sea"), LAYOUT, clips=ship_clips,
         params={"flag": Param("auto", doc="the colours flown", choices=["auto"] + FLAGS)},
         doc="a sloop, a schooner, a brig, a frigate, a ship of the line, a merchantman and a longboat")
register("sail", "building", building, BUILDINGS, ("sail", "building", "harbour"), LAYOUT, clips=building_clips,
         params={"length": Param(0.0, 0.0, 120.0, "a pier's length in metres (0: 16 m)")},
         doc="a tavern, a warehouse, a customs house, a gun battery, a shipwright's slip, a pier and a treadwheel crane")
register("sail", "prop", prop, PROPS, ("sail", "prop"), LAYOUT, clips=prop_clips,
         doc="a cannon, shot, an anchor, a capstan, a ship's wheel, powder kegs, chests, rope, a net, a lantern and "
             "barrels")
register("sail", "plant", plant, PLANTS, ("sail", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="a palm, a leaning palm, beach grass and sea grape")
register("sail", "animal", animal, list(ANIMALS), ("sail", "animal", "creature"), "folk",
         clips=animal_clips, doc="a ship's parrot, a seagull and a ship's rat")
register("sail", "ground", ground, GROUNDS, ("sail", "tile"), LAYOUT)
register("sail", "patch", patch, PATCHES, ("sail", "scatter"), LAYOUT,
         doc="a harbour front, a pirate cove, a naval fort and a shipwreck beach",
         params={"size": Param(32.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer things than usual")})
