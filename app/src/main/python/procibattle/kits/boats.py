"""Boats, from rafts to hydrofoils (atlas layout "ship"), and the harbour they tie up in. What each one
weighs, how fast it goes and how it rides the waves is in procibattle.craft (BOATS, Boat, Sea).

- boats/boat: tribal (raft, dugout, outrigger, reedboat), fantasy (longship, junk, dhow), modern (kayak,
  canoe, dinghy, catamaran, rib, fishing, tug, ferry, motor_yacht, jetski, hovercraft), sci-fi
  (hydrofoil, skimmer, submarine) and an ocean world's own (bioskiff: a grown hull with a fin for a
  sail). The walkable ships (cog, galleon, trawler, freighter, yacht, patrol) are walkable/ship.
- boats/harbour: jetty, pontoon, mooring_buoy, channel_buoy, lighthouse, boathouse, slipway, crane,
  bollard.

The bow points along +z. y = 0 is the deck (or the gunwale of an open boat) and meta["waterline"] is the
water's height (negative: below the deck), so a boat sits on the sea at y = sea - waterline. Moving
parts are parts of their own, with joints: the rudder (or the outboard "motor", or the hovercraft's
air rudders) turns about y, propellers and fans (prop_0...) spin about z, sails (sail, sail_1...)
swing about y on their masts, a submarine's dive planes tilt about x, and the hydrofoil's foils are a
part ("foils") a game can lower as it lifts. meta["helm"] is where the one steering sits or stands,
meta["masts"] their [x, foot y, z, height], meta["craft"] its craft.BOATS entry. Clips: idle and run
(propellers turning; four frames loop).
"""

import math
import random

from .. import craft
from ..mesh import Mesh, box, cylinder, loft, ring, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from .aircraft import _propeller, _strut, _windows
from .city import decal
from .ship import sea_hull
from ..shipplan import half_width

LAYOUT = "ship"
BOATS = ["raft", "dugout", "outrigger", "reedboat", "longship", "junk", "dhow", "kayak", "canoe", "dinghy",
         "catamaran", "rib", "fishing", "tug", "ferry", "motor_yacht", "jetski", "hovercraft", "hydrofoil",
         "skimmer", "submarine", "bioskiff"]
HARBOUR = ["jetty", "pontoon", "mooring_buoy", "channel_buoy", "lighthouse", "boathouse", "slipway", "crane",
           "bollard"]
HULL_PAINTS = ["hull_white", "hull_navy", "hull_red", "hull_green", "hull_black", "hull_grey", "paint_yellow"]
TAU = 2 * math.pi


def _hull(L, B, D, fb, **kw):
    """A sea_hull spec: length, beam, depth (deck to keel) and the water's depth below the deck."""
    h = dict(L=L, B=B, D=D, draft=fb, bow=0.4, bow_p=1.6, stern=0.25, stern_p=2.0, transom=0.5, full=2.2,
             keel_rise=0.3, bulwark=0.0, sheer=0.25, sheer_aft=0.1, flare=0.0, space=False)
    h.update(kw)
    return h


def _skin(h, hull, bottom=None, boot=None, rail="oak"):
    looks = dict(hull=hull, bottom=bottom or hull, boot=boot or hull, bulwark=hull, rail=rail)
    out, bw = sea_hull(h, looks)
    return out.merge(bw)


def _mast(body, m, x, y, z, height, mat="oak", r=0.12):
    body.merge(cylinder(r, r * 0.6, height, mat, 6, "y", (x, y + height / 2, z)))
    m.meta["masts"].append([x, y, z, height])


def _tri(mesh, pts, mat):
    mesh.poly(pts, mat)
    mesh.poly(pts[::-1], mat)


def _quad(mesh, pts, mat, uvs=None):
    mesh.poly(pts, mat, uvs=uvs)
    mesh.poly(pts[::-1], mat, uvs=uvs[::-1] if uvs else None)


def _paddle(length, blade="oak"):
    p = Mesh()
    p.merge(cylinder(0.025, 0.025, length, "oak", 5, "z", (0.0, 0.0, 0.0)))
    p.merge(box(0.16, 0.02, 0.45, blade, center=(0.0, 0.0, -length / 2)))
    return p


def _rudder(m, at, h, w, mat="dark_wood"):
    r = box(0.08, h, w, mat, center=(0.0, -h / 2, -w / 2))
    m.add("rudder", r, at, parent="body")
    H.joint(m, "rudder", "y", -0.6, 0.6)


def _prop(m, k, r, at, spin, blades=3):
    m.add(f"prop_{k}", _propeller(r, blades, "brass"), at, (0.0, 0.0, spin), parent="body")
    m.meta["props"].append(f"prop_{k}")
    H.joint(m, f"prop_{k}", "z", 0.0, TAU, spin=True)


def _sail(m, name, mesh, at):
    m.add(name, mesh, at, parent="body")
    m.meta["sails"].append(name)
    H.joint(m, name, "y", -1.4, 1.4)


def boat(variant="canoe", seed=0, paint="auto", spin=0.0):
    """A boat (see the module doc). paint: a hull colour (HULL_PAINTS, or auto); spin: the propellers' turn."""
    rng = random.Random(f"boats-{variant}-{seed}")
    spec = craft.BOATS[variant]
    paint = paint if paint in HULL_PAINTS else rng.choice(HULL_PAINTS)
    trim = rng.choice([p for p in ("paint_red", "white_paint", "hull_navy", "paint_yellow", "paint_orange") if p != paint])
    m = H.model(f"boats_{variant}_{seed}", "boat", LAYOUT, variant=variant, paint=paint, craft=dict(spec),
                waterline=0.0, props=[], sails=[], masts=[], helm=[0.0, 0.0, 0.0])
    body = Mesh()
    m.add("body", body)
    L, B = spec["length"], spec["beam"]

    if variant == "raft":
        for k in range(7):
            x = -B / 2 + B * (k + 0.5) / 7
            body.merge(cylinder(0.17, 0.17, L * rng.uniform(0.92, 1.0), "dark_wood", 7, "z", (x, -0.17, 0.0)))
        for z in (-L * 0.35, L * 0.35):
            body.merge(box(B + 0.2, 0.1, 0.2, "rope", center=(0.0, 0.02, z)))
        _mast(body, m, 0.0, 0.0, L * 0.15, 3.0, "oak", 0.07)
        sail = Mesh()
        _quad(sail, [(-1.0, 0.8, 0.0), (1.0, 0.8, 0.0), (1.0, 2.9, 0.0), (-1.0, 2.9, 0.0)], "linen")
        _sail(m, "sail", sail, (0.0, 0.0, L * 0.15))
        m.add("rudder", _paddle(2.0).transformed(rot_x(0.3)), (0.0, 0.1, -L / 2 - 0.6), parent="body")
        H.joint(m, "rudder", "y", -0.6, 0.6)
        m.meta["waterline"] = -0.15
        m.meta["helm"] = [0.0, 0.05, -L * 0.35]
    elif variant in ("dugout", "canoe", "kayak", "outrigger", "reedboat"):
        depth = {"dugout": 0.5, "canoe": 0.45, "kayak": 0.32, "outrigger": 0.55, "reedboat": 0.7}[variant]
        hb = B if variant != "outrigger" else 0.8
        h = _hull(L, hb, depth, 0.25, bow=0.45, bow_p=1.5, stern=0.45, stern_p=1.5, transom=0.0, full=1.8,
                  keel_rise=0.25, sheer={"reedboat": 1.4, "canoe": 0.3}.get(variant, 0.15),
                  sheer_aft={"reedboat": 1.4, "canoe": 0.3}.get(variant, 0.1))
        mat = {"dugout": "dark_wood", "canoe": paint, "kayak": paint, "outrigger": "oak", "reedboat": "sacks"}[variant]
        body.merge(_skin(h, mat, rail="oak" if variant != "kayak" else paint))
        if variant == "kayak":  # a closed deck with a cockpit
            deck = Mesh()
            n = 12
            for k in range(n):
                z0, z1 = -L / 2 + L * k / n, -L / 2 + L * (k + 1) / n
                w0, w1 = half_width(h, z0, 0.0), half_width(h, z1, 0.0)
                mat_d = "rubber" if abs((z0 + z1) / 2) < 0.45 else trim
                deck.poly([(-w0, 0.0, z0), (-w1, 0.0, z1), (w1, 0.0, z1), (w0, 0.0, z0)], mat_d, outward=(0.0, -5.0, 0.0))
            body.merge(deck)
            body.merge(box(0.6, 0.08, 0.9, "gunmetal", center=(0.0, 0.04, 0.0)))
            paddle = Mesh().merge(cylinder(0.025, 0.025, 2.2, "carbon", 5, "x", (0.0, 0.0, 0.0)))
            for sx in (-1, 1):
                paddle.merge(box(0.45, 0.02, 0.17, trim, center=(sx * 1.1, 0.0, 0.0)))
            body.merge(paddle.transformed(translate(0.0, 0.45, 0.2), rot_z(0.25)))
        if variant in ("canoe", "dugout"):
            for z in (-L * 0.3, L * 0.3) if variant == "canoe" else ():
                body.merge(box(half_width(h, z, -0.1) * 2, 0.04, 0.25, "oak", center=(0.0, -0.1, z)))
            body.merge(_paddle(1.4).transformed(translate(0.25, 0.05, 0.0), rot_y(0.15)))
        if variant == "outrigger":
            body.merge(cylinder(0.14, 0.14, L * 0.55, "dark_wood", 7, "z", (2.4, -0.3, 0.0)))
            for z in (-1.0, 1.0):
                body.merge(cylinder(0.05, 0.05, 2.6, "oak", 5, "x", (1.25, 0.15, z)))
                body.merge(_strut((2.4, -0.2, z), (2.4, 0.15, z), 0.04, "oak"))
            _mast(body, m, 0.0, -0.2, L * 0.12, 5.0, "oak", 0.07)
            claw = Mesh()
            _tri(claw, [(0.0, 0.2, 0.0), (0.0, 5.0, 1.8), (0.0, 3.6, -2.6)], "canvas")
            claw.merge(_strut((0.0, 0.2, 0.0), (0.0, 5.0, 1.8), 0.04, "oak"))
            claw.merge(_strut((0.0, 0.2, 0.0), (0.0, 3.6, -2.6), 0.04, "oak"))
            _sail(m, "sail", claw, (0.0, 0.0, L * 0.12))
        if variant == "reedboat":
            for k in range(9):  # binding cords round the bundles
                z = -L * 0.4 + L * 0.8 * k / 8
                w = half_width(h, z, 0.0) + 0.02
                body.merge(box(w * 2, 0.05, 0.06, "rope", center=(0.0, 0.0, z)))
            _mast(body, m, 0.0, -0.4, L * 0.1, 4.0, "oak", 0.06)
            sq = Mesh()
            _quad(sq, [(-1.2, 1.2, 0.0), (1.2, 1.2, 0.0), (1.2, 3.8, 0.0), (-1.2, 3.8, 0.0)], "linen")
            _sail(m, "sail", sq, (0.0, -0.4, L * 0.1))
        if variant in ("canoe", "kayak", "dugout"):
            m.add("rudder", Mesh(), (0.0, 0.0, -L / 2), parent="body")  # steered with the paddle
            H.joint(m, "rudder", "y", -0.6, 0.6)
        else:
            _rudder(m, (0.0, 0.0, -L / 2 + 0.1), 0.6, 0.4)
        m.meta["waterline"] = -h["draft"] + (0.1 if variant == "kayak" else 0.0)
        m.meta["helm"] = [0.0, -0.25, -L * 0.3 if variant != "kayak" else 0.0]
    elif variant in ("longship", "junk", "dhow"):
        if variant == "longship":
            h = _hull(L, B, 1.5, 0.75, bow=0.4, bow_p=1.4, stern=0.4, stern_p=1.4, transom=0.0, full=2.0,
                      keel_rise=0.3, sheer=1.4, sheer_aft=1.4)
            body.merge(_skin(h, "hull_planks", rail="oak"))
            for end in (-1, 1):  # tall curled stem and stern posts
                for k in range(4):
                    a = k / 3
                    body.merge(box(0.18, 0.5, 0.18, "dark_wood",
                                   center=(0.0, 1.5 + a * 1.3, end * (L / 2 + 0.2 + a * 0.5 - (a ** 2) * 0.4))))
            for sx in (-1, 1):  # shields and oars
                for k in range(13):
                    z = -L * 0.32 + L * 0.64 * k / 12
                    col = ["paint_red", "paint_yellow", "white_paint", "hull_navy"][(k + (sx > 0)) % 4]
                    body.merge(cylinder(0.42, 0.42, 0.05, col, 10, "x", (sx * (B / 2 + 0.03), 0.35, z)))
                    body.merge(box(4.2, 0.06, 0.08, "oak", center=(sx * (B / 2 + 1.6), -0.1, z)))
            _mast(body, m, 0.0, 0.0, 0.5, 10.0, "oak", 0.18)
            sail = Mesh()
            for k in range(6):  # red and white stripes
                x0, x1 = -4.5 + k * 1.5, -3.0 + k * 1.5
                _quad(sail, [(x0, 2.5, 0.0), (x1, 2.5, 0.0), (x1, 9.0, 0.0), (x0, 9.0, 0.0)],
                      "cloth_red" if k % 2 else "linen")
            sail.merge(cylinder(0.08, 0.08, 9.6, "oak", 5, "x", (0.0, 9.0, 0.0)))
            _sail(m, "sail", sail, (0.0, 0.0, 0.5))
            _rudder(m, (B * 0.4, 0.0, -L * 0.42), 1.6, 0.5)
            m.meta["helm"] = [B * 0.3, 0.0, -L * 0.4]
        elif variant == "junk":
            h = _hull(L, B, 3.0, 1.8, bow=0.3, bow_p=1.2, stern=0.25, stern_p=2.0, transom=0.7, full=2.6,
                      keel_rise=0.2, bulwark=0.9, sheer=0.8, sheer_aft=2.0)
            body.merge(_skin(h, "dark_wood", bottom="antifoul", rail="cloth_red"))
            body.merge(box(B * 0.7, 2.2, 5.0, {"default": "oak", "top": "dark_wood"}, center=(0.0, 1.1 + 1.0, -L * 0.36)))
            for i, (z, hgt) in enumerate(((L * 0.3, 14.0), (0.0, 18.0), (-L * 0.25, 12.0))):
                _mast(body, m, 0.0, 0.0, z, hgt, "oak", 0.2)
                sail = Mesh()
                w = hgt * 0.42
                _quad(sail, [(0.0, 2.5, w * 0.25), (0.0, 2.5, -w * 0.75), (0.0, hgt - 0.5, -w * 0.6),
                             (0.0, hgt - 0.5, w * 0.15)], "canvas" if i != 1 else "cloth_red")
                for k in range(6):  # battens
                    y = 2.5 + (hgt - 3.0) * k / 5
                    sail.merge(box(0.06, 0.06, w * 0.95, "dark_wood", center=(0.0, y, -w * 0.25)))
                _sail(m, "sail" if i == 0 else f"sail_{i}", sail, (0.0, 0.0, z))
            _rudder(m, (0.0, 1.0, -L / 2), 3.5, 1.6)
            m.meta["helm"] = [0.0, 3.3, -L * 0.36]
        else:  # dhow
            h = _hull(L, B, 2.2, 1.3, bow=0.45, bow_p=1.2, stern=0.2, stern_p=2.0, transom=0.5, full=2.4,
                      keel_rise=0.35, bulwark=0.4, sheer=1.0, sheer_aft=0.8)
            body.merge(_skin(h, "oak", bottom="antifoul", rail="dark_wood"))
            _mast(body, m, 0.0, 0.0, L * 0.1, 11.0, "oak", 0.16)
            sail = Mesh()
            _tri(sail, [(0.0, 1.5, L * 0.4), (0.0, 13.5, -L * 0.32), (0.0, 1.5, -L * 0.2)], "linen")
            sail.merge(_strut((0.0, 1.6, L * 0.4), (0.0, 13.5, -L * 0.32), 0.09, "oak"))
            _sail(m, "sail", sail, (0.0, 0.0, 0.0))
            body.merge(box(B * 0.6, 0.15, 3.5, "canvas", center=(0.0, 1.8, -L * 0.32)))
            _rudder(m, (0.0, 0.5, -L / 2), 2.2, 0.8)
            m.meta["helm"] = [0.0, 0.0, -L * 0.35]
        m.meta["waterline"] = -h["draft"]
    elif variant in ("dinghy", "catamaran"):
        if variant == "dinghy":
            h = _hull(L, B, 0.7, 0.45, bow=0.45, bow_p=1.3, stern=0.1, stern_p=3.0, transom=0.75, full=1.8,
                      keel_rise=0.3, sheer=0.15)
            body.merge(_skin(h, paint, bottom=paint, boot=trim, rail="oak"))
            mx, mz, mh = 0.0, L * 0.18, 6.0
            _mast(body, m, mx, -0.5, mz, mh, "steel", 0.05)
            body.merge(box(0.05, 0.9, 0.6, "gunmetal", center=(0.0, -0.9, 0.2)))   # the centreboard
            _rudder(m, (0.0, 0.0, -L / 2), 0.9, 0.35, "white_paint")
            m.meta["waterline"] = -h["draft"]
            m.meta["helm"] = [0.4, -0.3, -L * 0.25]
            boom = 2.8
        else:
            for sx in (-1, 1):
                h = _hull(L, 1.4, 1.6, 1.0, bow=0.4, bow_p=1.3, stern=0.1, stern_p=3.0, transom=0.7, full=2.0,
                          keel_rise=0.2, sheer=0.3)
                body.merge(_skin(h, "hull_white", bottom="antifoul", boot=trim, rail="chrome").transformed(
                    translate(sx * (B / 2 - 0.7), 0.0, 0.0)))
            body.merge(box(B - 1.0, 0.3, L * 0.45, "deck_teak", center=(0.0, 0.25, -L * 0.05)))
            body.merge(box(B * 0.55, 1.3, L * 0.3, {"default": "hull_white", "front": "glass", "top": "white_paint"},
                           center=(0.0, 1.05, -L * 0.02), top=(0.9, 0.85)))
            body.merge(box(B - 1.2, 0.06, L * 0.18, "rope", center=(0.0, 0.3, L * 0.3)))  # the trampoline
            mx, mz, mh = 0.0, L * 0.1, 15.0
            _mast(body, m, mx, 0.4, mz, mh, "chrome", 0.12)
            m.meta["waterline"] = -1.0
            m.meta["helm"] = [B * 0.3, 0.4, -L * 0.4]
            boom = 4.5
            for sx in (-1, 1):
                _rudder_side = box(0.08, 1.0, 0.45, "white_paint", center=(sx * (B / 2 - 0.7), -1.3, -L / 2 + 0.2))
                body.merge(_rudder_side)
            m.add("rudder", Mesh(), (0.0, 0.0, -L / 2), parent="body")
            H.joint(m, "rudder", "y", -0.6, 0.6)
        main = Mesh()
        y0 = 0.4 if variant == "catamaran" else -0.3
        _tri(main, [(0.0, y0 + 0.6, -0.05), (0.0, y0 + 0.6, -boom), (0.0, y0 + mh * 0.95, -0.05)], "sailcloth")
        main.merge(cylinder(0.05, 0.05, boom, "chrome", 5, "z", (0.0, y0 + 0.55, -boom / 2)))
        _sail(m, "sail", main, (mx, 0.0, mz))
        jib = Mesh()
        _tri(jib, [(0.0, 0.2, L * 0.45 - mz), (0.0, 0.3, 0.0), (0.0, y0 + mh * 0.8, 0.0)], "sailcloth")
        _sail(m, "sail_1", jib, (mx, 0.0, mz))
    elif variant in ("rib", "fishing", "tug", "ferry", "motor_yacht"):
        dims = {"rib": (0.9, 0.45, 0.45, 0.2, 0.8, 2.5), "fishing": (2.2, 1.2, 0.4, 0.15, 0.45, 2.6),
                "tug": (4.2, 2.6, 0.3, 0.2, 0.75, 2.6), "ferry": (6.0, 3.0, 0.3, 0.12, 0.9, 3.0),
                "motor_yacht": (2.2, 1.1, 0.45, 0.08, 0.8, 2.0)}[variant]
        D, fb, bow, stern, transom, full = dims
        h = _hull(L, B, D, fb, bow=bow, bow_p=1.3, stern=stern, stern_p=3.0, transom=transom, full=full,
                  keel_rise=0.25, bulwark=0.8 if variant in ("fishing", "tug") else 0.0,
                  sheer=0.6 if variant != "rib" else 0.2, flare=0.1)
        hull_col = {"rib": "hull_grey", "fishing": paint, "tug": rng.choice(["hull_black", "hull_red", "hull_navy"]),
                    "ferry": "hull_white", "motor_yacht": "hull_white"}[variant]
        body.merge(_skin(h, hull_col, bottom="antifoul", boot=trim if variant != "ferry" else "hull_navy",
                         rail="chrome" if variant == "motor_yacht" else "white_paint"))
        m.meta["waterline"] = -fb
        if variant == "rib":
            rings = []
            for k in range(14):  # the tube round the sides and bow, as one loft
                z = -L / 2 + 0.1 + (L - 0.2) * k / 13
                w = half_width(h, z, 0.0) + 0.1
                rings.append((w, z))
            for sx in (-1, 1):
                tube = loft([ring((sx * w, 0.1, z), 0.25, 0.25, 8, "z") for w, z in rings], "rubber",
                            cap_mats=("rubber", "rubber"))
                body.merge(tube)
            body.merge(box(0.8, 1.0, 0.7, {"default": "white_paint", "front": "glass"}, center=(0.0, 0.0, 0.3)))
            body.merge(box(0.6, 0.5, 0.8, "leather_dark", center=(0.0, -0.2, -0.8)))
            motor = Mesh().merge(box(0.5, 0.75, 0.5, trim, center=(0.0, 0.2, -0.15)))
            motor.merge(box(0.12, 0.9, 0.2, "gunmetal", center=(0.0, -0.55, -0.2)))
            m.add("motor", motor, (0.0, 0.0, -L / 2 - 0.1), parent="body")
            H.joint(m, "motor", "y", -0.6, 0.6)
            m.add("prop_0", _propeller(0.18, 3, "gunmetal"), (0.0, -0.95, -0.1), (0.0, 0.0, spin), parent="motor")
            m.meta["props"].append("prop_0")
            H.joint(m, "prop_0", "z", 0.0, TAU, spin=True)
            m.meta["helm"] = [0.0, -0.2, -0.3]
        elif variant == "fishing":
            body.merge(box(2.6, 2.3, 3.0, {"default": paint if paint != "hull_white" else "white_paint", "front": "glass"},
                           center=(0.0, 1.15, L * 0.18)))
            body.merge(box(2.8, 0.15, 3.3, "gunmetal", center=(0.0, 2.35, L * 0.18)))
            _windows(body, L * 0.18 - 1.2, L * 0.18 + 1.2, 1.7, 1.31, 2, 0.6)
            _mast(body, m, 0.0, 2.4, L * 0.2, 4.0, "steel", 0.08)
            for sx in (-1, 1):  # the gantry aft
                body.merge(box(0.2, 3.5, 0.2, "paint_orange", center=(sx * 1.4, 1.75, -L * 0.4)))
            body.merge(box(3.0, 0.25, 0.25, "paint_orange", center=(0.0, 3.5, -L * 0.4)))
            body.merge(cylinder(0.5, 0.5, 1.6, "container_green", 10, "x", (0.0, 0.6, -L * 0.15)))  # net drum
            body.merge(box(1.8, 0.4, 1.4, "rope", center=(0.0, 0.2, -L * 0.3)))
            _prop(m, 0, 0.6, (0.0, -1.7, -L / 2 + 0.4), spin)
            _rudder(m, (0.0, -1.2, -L / 2 + 0.1), 1.0, 0.7, "antifoul")
            m.meta["helm"] = [0.0, 0.0, L * 0.18]
        elif variant == "tug":
            body.merge(box(6.0, 3.0, 9.0, {"default": "white_paint", "top": "gunmetal"}, center=(0.0, 1.5, L * 0.12)))
            body.merge(box(5.0, 2.6, 4.0, {"default": "white_paint", "front": "glass"}, center=(0.0, 4.3, L * 0.18)))
            _windows(body, L * 0.18 - 1.6, L * 0.18 + 1.6, 4.5, 2.52, 3, 1.0)
            body.merge(box(1.4, 3.0, 1.8, trim, center=(0.0, 4.5, L * 0.02)))  # the funnel
            body.merge(box(1.5, 0.4, 1.9, "hull_black", center=(0.0, 6.1, L * 0.02)))
            body.merge(cylinder(0.6, 0.6, 2.6, "paint_red", 10, "x", (0.0, 0.9, -L * 0.25)))  # tow winch
            body.merge(box(0.4, 1.2, 0.4, "gunmetal", center=(0.0, 0.6, -L * 0.38)))  # tow hook post
            for k in range(9):  # tyre fenders
                z = -L * 0.4 + L * 0.8 * k / 8
                for sx in (-1, 1):
                    body.merge(cylinder(0.45, 0.45, 0.35, "rubber", 10, "x",
                                        (sx * (half_width(h, z, 0.0) + 0.15), 0.3, z)))
            body.merge(cylinder(1.0, 1.0, 1.5, "rubber", 10, "z", (0.0, 0.3, L / 2 + 0.2)))
            _prop(m, 0, 1.4, (0.0, -3.2, -L / 2 + 1.5), spin, 4)
            _rudder(m, (0.0, -2.0, -L / 2 + 0.8), 2.2, 1.2, "antifoul")
            m.meta["helm"] = [0.0, 3.0, L * 0.18]
        elif variant == "ferry":
            body.merge(box(B * 0.92, 3.0, L * 0.82, {"default": "white_paint", "top": "deck_green"},
                           center=(0.0, 1.5, -L * 0.02)))
            body.merge(box(B * 0.84, 3.0, L * 0.6, {"default": "white_paint", "top": "deck_green"},
                           center=(0.0, 4.5, L * 0.02)))
            body.merge(box(B * 0.6, 2.6, 6.0, {"default": "white_paint", "front": "glass"}, center=(0.0, 7.3, L * 0.2)))
            _windows(body, -L * 0.25, L * 0.3, 4.6, B * 0.42 + 0.01, 18, 1.2)
            body.merge(box(B * 0.93, 0.7, L * 0.83, "hull_navy", center=(0.0, 0.6, -L * 0.02)))  # a band
            body.merge(box(2.4, 4.5, 3.4, trim, center=(0.0, 8.0, -L * 0.15)))
            body.merge(box(2.5, 0.6, 3.5, "hull_black", center=(0.0, 10.4, -L * 0.15)))
            ramp = box(B * 0.5, 0.25, 4.0, "tread_plate", center=(0.0, 0.0, -2.0))
            m.add("ramp", ramp, (0.0, 0.2, -L / 2), parent="body")
            H.joint(m, "ramp", "x", 0.0, 1.2)
            for k, sx in enumerate((-1, 1)):
                _prop(m, k, 1.6, (sx * 3.5, -2.6, -L / 2 + 3.0), spin + k, 4)
            _rudder(m, (0.0, -1.6, -L / 2 + 2.0), 2.2, 1.6, "antifoul")
            decal(body, (0.0, 3.4, -L * 0.43 - 0.01), (-1.0, 0.0, 0.0), 6.0, 1.2, "ship_names",
                  (0.0, 0.25 * (seed % 4), 1.0, 0.25 * (seed % 4 + 1)))
            m.meta["helm"] = [0.0, 6.2, L * 0.22]
        else:  # motor_yacht
            body.merge(box(B * 0.78, 1.7, L * 0.5, {"default": "white_paint", "front": "tv_screen"},
                           center=(0.0, 0.85, L * 0.0), top=(0.95, 0.8)))
            body.merge(box(B * 0.8, 0.25, L * 0.25, "glass", center=(0.0, 1.0, L * 0.0)))
            _windows(body, -L * 0.2, L * 0.2, 0.9, B * 0.39 + 0.01, 4, 0.5, "tv_screen")
            body.merge(box(B * 0.6, 0.9, L * 0.25, {"default": "white_paint", "front": "tv_screen"},
                           center=(0.0, 2.15, -L * 0.05), top=(0.9, 0.7)))
            body.merge(box(B * 0.6, 0.06, L * 0.3, "white_paint", center=(0.0, 3.0, -L * 0.08)))  # flybridge top
            body.merge(box(B * 0.85, 0.1, L * 0.3, "deck_teak", center=(0.0, 0.06, -L * 0.33)))
            for k, sx in enumerate((-1, 1)):
                _prop(m, k, 0.5, (sx * 1.0, -1.1, -L / 2 + 1.0), spin + k)
            _rudder(m, (0.0, -0.8, -L / 2 + 0.6), 0.6, 0.5, "chrome")
            m.meta["helm"] = [0.6, 2.6, -L * 0.03]
    elif variant == "jetski":
        body.merge(loft([ring((0.0, 0.0, L / 2), 0.05, 0.05, 10, "z"), ring((0.0, 0.0, L * 0.3), 0.42, 0.22, 10, "z"),
                         ring((0.0, 0.0, -L * 0.1), 0.55, 0.26, 10, "z"), ring((0.0, 0.0, -L / 2), 0.52, 0.22, 10, "z")],
                        paint, cap_mats=(paint, "gunmetal"), seg_mats=["white_paint", None, None]))
        body.merge(box(0.36, 0.18, 1.1, "leather_dark", center=(0.0, 0.3, -0.4)))
        body.merge(box(0.5, 0.3, 0.4, trim, center=(0.0, 0.32, 0.5), top=(0.8, 0.6)))
        m.add("rudder", Mesh().merge(box(0.9, 0.06, 0.06, "rubber", center=(0.0, 0.0, 0.0))),
              (0.0, 0.55, 0.45), parent="body")  # the handlebars steer it
        H.joint(m, "rudder", "y", -0.6, 0.6)
        m.meta["waterline"] = -0.15
        m.meta["helm"] = [0.0, 0.5, -0.3]
    elif variant == "hovercraft":
        rings = []
        for y, inset in ((-0.6, 0.35), (0.0, 0.0), (0.5, 0.15)):
            pts = []
            for k in range(16):
                a = TAU * k / 16
                x = (B / 2 - inset) * max(-1, min(1, math.cos(a) * 1.4))
                z = (L / 2 - inset) * max(-1, min(1, math.sin(a) * 1.4))
                pts.append((x, y, z))
            rings.append(pts)
        body.merge(loft(rings, "rubber", caps=(True, False)))
        body.merge(box(B - 0.6, 0.3, L - 0.6, "deck_green", center=(0.0, 0.6, 0.0)))
        body.merge(box(B * 0.6, 1.8, L * 0.45, {"default": paint if paint != "hull_white" else "white_paint",
                                                 "front": "glass"}, center=(0.0, 1.65, L * 0.15), top=(0.9, 0.85)))
        _windows(body, -L * 0.05, L * 0.35, 1.9, B * 0.3 + 0.01, 4, 0.6)
        for k, sx in enumerate((-1, 1)):
            x = sx * B * 0.25
            for j in range(16):  # the duct: a ring of two-sided panels
                a0, a1 = TAU * j / 16, TAU * (j + 1) / 16
                p0 = (x + 1.6 * math.cos(a0), 2.6 + 1.6 * math.sin(a0))
                p1 = (x + 1.6 * math.cos(a1), 2.6 + 1.6 * math.sin(a1))
                zf, zb = -L * 0.38 + 0.4, -L * 0.38 - 0.4
                _quad(body, [(p0[0], p0[1], zf), (p1[0], p1[1], zf), (p1[0], p1[1], zb), (p0[0], p0[1], zb)], trim)
            body.merge(box(0.12, 2.6, 0.12, "gunmetal", center=(x, 1.3, -L * 0.38)))
            m.add(f"prop_{k}", _propeller(1.45, 4).transformed(rot_y(math.pi)), (x, 2.6, -L * 0.38),
                  (0.0, 0.0, spin + k), parent="body")
            m.meta["props"].append(f"prop_{k}")
            H.joint(m, f"prop_{k}", "z", 0.0, TAU, spin=True)
        rud = Mesh()
        for sx in (-1, 1):
            rud.merge(box(0.08, 2.6, 0.7, trim, center=(sx * B * 0.25, 0.0, -0.35)))
        m.add("rudder", rud, (0.0, 2.6, -L * 0.38 - 0.6), parent="body")
        H.joint(m, "rudder", "y", -0.6, 0.6)
        m.meta["waterline"] = -0.6
        m.meta["helm"] = [0.0, 1.5, L * 0.3]
    elif variant == "hydrofoil":
        h = _hull(L, B, 2.4, 1.6, bow=0.4, bow_p=1.3, stern=0.08, stern_p=3.0, transom=0.85, full=2.0, keel_rise=0.3,
                  sheer=0.6, flare=0.1)
        body.merge(_skin(h, "hull_white", bottom="hull_navy", boot=trim, rail="chrome"))
        body.merge(box(B * 0.8, 2.2, L * 0.55, {"default": "white_paint", "front": "glass", "top": "gunmetal"},
                       center=(0.0, 1.1, 0.0), top=(0.9, 0.8)))
        _windows(body, -L * 0.25, L * 0.25, 1.3, B * 0.4 + 0.01, 10, 0.7)
        foils = Mesh()
        for z, span in ((L * 0.3, B * 1.1), (-L * 0.35, B * 1.3)):
            foils.merge(box(span, 0.15, 1.2, "gunmetal", center=(0.0, -4.6, z)))
            for sx in (-1, 1):
                foils.merge(box(0.18, 3.2, 0.8, "gunmetal", center=(sx * span * 0.4, -3.1, z)))
        m.add("foils", foils, (0.0, 0.0, 0.0), parent="body")
        H.joint(m, "foils", "y", 0.0, 3.0, kind="slide")  # raised when berthed
        _prop(m, 0, 0.6, (0.0, -4.6, -L * 0.35 - 0.8), spin)
        _rudder(m, (0.0, -1.6, -L / 2), 1.2, 0.7, "gunmetal")
        m.meta["waterline"] = -1.6
        m.meta["foiling_waterline"] = -1.6 - 3.0
        m.meta["helm"] = [0.0, 1.4, L * 0.22]
    elif variant == "skimmer":
        body.merge(loft([ring((0.0, 0.0, L / 2), 0.1, 0.05, 6, "z"), ring((0.0, 0.1, L * 0.25), B * 0.35, 0.45, 6, "z"),
                         ring((0.0, 0.2, -L * 0.2), B * 0.45, 0.55, 6, "z"), ring((0.0, 0.25, -L / 2), B * 0.4, 0.5, 6, "z")],
                        "hull_plate", cap_mats=("hull_plate", "engine_glow")))
        body.merge(sphere(0.7, "cryo_glass", 3, 8, (0.0, 0.6, L * 0.05), (0.9, 0.7, 2.2), hemisphere=True))
        for sx in (-1, 1):
            body.merge(box(1.4, 0.12, 2.6, "hull_plate_dark", center=(sx * (B * 0.45 + 0.5), 0.0, -L * 0.15),
                           top=(0.6, 0.8)))
            body.merge(cylinder(0.35, 0.3, 1.6, "hull_plate_dark", 8, "z", (sx * B * 0.32, 0.2, -L / 2 + 0.6),
                                cap_mats=("engine_glow", "gunmetal")))
            body.merge(box(0.08, 1.0, 1.0, trim, center=(sx * 0.6, 0.9, -L / 2 + 0.6), top=(1.0, 0.5)))
        m.add("rudder", Mesh(), (0.0, 0.0, -L / 2), parent="body")
        H.joint(m, "rudder", "y", -0.6, 0.6)
        m.meta["waterline"] = -1.4  # it flies a metre clear
        m.meta["helm"] = [0.0, 0.7, L * 0.05]
    elif variant == "submarine":
        R = B / 2
        body.merge(loft([ring((0.0, -R, L / 2), 0.2, 0.2, 12, "z"), ring((0.0, -R, L * 0.4), R * 0.8, R * 0.8, 12, "z"),
                         ring((0.0, -R, L * 0.25), R, R, 12, "z"), ring((0.0, -R, -L * 0.25), R, R, 12, "z"),
                         ring((0.0, -R, -L / 2), 0.25, 0.25, 12, "z")], "paint_yellow",
                        seg_mats=["cryo_glass", None, None, None]))
        body.merge(box(1.0, 1.6, 2.6, {"default": "paint_yellow", "top": "gunmetal"}, center=(0.0, 0.8, L * 0.1),
                       top=(0.8, 0.85)))  # the sail
        body.merge(cylinder(0.08, 0.08, 1.6, "gunmetal", 6, "y", (0.0, 2.2, L * 0.1)))  # periscope
        planes = Mesh()
        for sx in (-1, 1):
            planes.merge(box(1.4, 0.08, 0.7, "gunmetal", center=(sx * 1.2, 0.0, 0.0)))
        m.add("planes", planes, (0.0, 0.9, L * 0.12), parent="body")
        H.joint(m, "planes", "x", -0.4, 0.4)
        body.merge(box(0.08, 2.4, 1.2, "gunmetal", center=(0.0, -R, -L / 2 + 0.6)))
        body.merge(box(2.4, 0.08, 1.2, "gunmetal", center=(0.0, -R, -L / 2 + 0.6)))
        for k in range(3):
            body.merge(box(0.3, 0.3, 0.3, "lamp_white", center=((k - 1) * 0.6, -R - 0.8, L / 2 - 1.0)))
        _prop(m, 0, 0.8, (0.0, -R, -L / 2 - 0.3), spin, 5)
        _rudder(m, (0.0, -R + 1.2, -L / 2 + 0.2), 2.4, 0.5, "gunmetal")
        m.meta["waterline"] = -0.4
        m.meta["helm"] = [0.0, -R, L * 0.38]
    elif variant == "bioskiff":
        rings = []
        for k in range(9):  # a grown hull: a pod, uneven, with ridges
            t = k / 8
            z = L / 2 - t * L
            w = B / 2 * math.sin(math.pi * min(1.0, 0.08 + t * 0.95)) ** 0.7 * (1 + 0.06 * math.sin(k * 2.3 + seed))
            d = 1.0 * math.sin(math.pi * min(1.0, 0.1 + t * 0.9)) ** 0.6
            pts = []
            for j in range(12):
                a = math.pi * j / 11  # a half ring, open at the top
                pts.append((w * math.cos(a), -d * math.sin(a) + 0.2 * (1 - math.sin(a)), z))
            rings.append(pts)
        body.merge(loft(rings, "leather", caps=(False, False)))
        mirror = [[(-x, y, z) for x, y, z in r] for r in rings]
        body.merge(loft(mirror, "leather", caps=(False, False)))
        body.merge(box(B * 0.6, 0.06, L * 0.7, "leather_dark", center=(0.0, -0.55, 0.0)))  # the floor
        for k in range(1, 8):  # ribs showing over the rim
            z = L / 2 - L * k / 8
            body.merge(box(B * 0.9 * math.sin(math.pi * k / 8), 0.12, 0.15, "dark_wood", center=(0.0, 0.05, z)))
        fin = Mesh()  # a membrane fin on bony spines
        spines = [(0.0, 0.2, 1.6), (0.0, 5.2, 0.6), (0.0, 6.4, -0.8), (0.0, 4.8, -2.4), (0.0, 0.3, -2.8)]
        for a, b in zip(spines, spines[1:]):
            _tri(fin, [(0.0, 0.3, 0.0), a, b], "parchment")
        for p in spines[1:-1]:
            fin.merge(_strut((0.0, 0.3, 0.0), p, 0.06, "dark_wood"))
        _sail(m, "sail", fin, (0.0, 0.0, L * 0.12))
        m.meta["masts"].append([0.0, 0.3, L * 0.12, 6.4])
        tail = box(0.1, 1.0, 1.0, "leather", center=(0.0, -0.3, -0.5))
        m.add("rudder", tail, (0.0, 0.0, -L / 2), parent="body")
        H.joint(m, "rudder", "y", -0.6, 0.6)
        m.meta["waterline"] = -0.5
        m.meta["helm"] = [0.0, -0.4, -L * 0.35]
    else:
        raise ValueError(variant)
    return m


# --------------------------------------------------------------------------- the harbour

def harbour(variant="jetty", seed=0, length=20.0):
    """A harbour piece (see the module doc). y = 0 is the sea's calm level; length: a jetty's or pontoon's."""
    m = H.model(f"boats_{variant}_{seed}", "harbour", LAYOUT, variant=variant)
    b = Mesh()
    m.add("body", b)
    if variant == "jetty":
        with uv_density(1.0):
            b.merge(box(3.0, 0.2, length, "planks", center=(0.0, 1.5, length / 2)))
        for k in range(int(length / 3) + 1):
            for sx in (-1, 1):
                b.merge(cylinder(0.15, 0.15, 4.5, "dark_wood", 6, "y", (sx * 1.4, -0.75, k * 3.0)))
        for k in range(int(length / 6)):
            b.merge(cylinder(0.12, 0.15, 0.4, "iron", 6, "y", (1.3, 1.8, 3.0 + k * 6.0)))
        m.meta["spots"] = {"moor": [[3.5, 0.0, length * f, 0.0] for f in (0.3, 0.7)], "end": [[0.0, 1.6, length, 0.0]]}
    elif variant == "pontoon":
        b.merge(box(2.5, 0.5, length, {"default": "white_paint", "top": "deck_green"}, center=(0.0, 0.15, length / 2)))
        for k in range(int(length / 8) + 1):
            b.merge(cylinder(0.25, 0.25, 6.0, "galvanised", 8, "y", (1.6, 0.5, k * 8.0)))
        m.meta["spots"] = {"moor": [[-2.8, 0.0, length * f, 0.0] for f in (0.25, 0.6, 0.9)]}
    elif variant in ("mooring_buoy", "channel_buoy"):
        if variant == "mooring_buoy":
            b.merge(sphere(0.7, "paint_orange", 4, 10, (0.0, 0.2, 0.0)))
            b.merge(cylinder(0.08, 0.08, 0.4, "iron", 6, "y", (0.0, 0.95, 0.0)))
        else:
            col = ["paint_red", "hull_green"][seed % 2]
            b.merge(cylinder(0.9, 0.9, 1.2, col, 10, "y", (0.0, 0.1, 0.0)))
            b.merge(cylinder(0.35, 0.2, 2.4, col, 8, "y", (0.0, 1.9, 0.0)))
            b.merge(box(0.4, 0.4, 0.4, "lamp_red" if col == "paint_red" else "lamp_green", center=(0.0, 3.3, 0.0)))
        m.meta["bob"] = True
    elif variant == "lighthouse":
        rings = []
        for k in range(6):
            y = k * 4.0
            r = 4.0 - k * 0.35
            rings.append(ring((0.0, y, 0.0), r, r, 14, "y"))
        b.merge(loft(rings, "white_paint", seg_mats=["paint_red", None, "paint_red", None, "paint_red"]))
        b.merge(cylinder(2.4, 2.4, 3.0, "glass", 12, "y", (0.0, 21.5, 0.0)))
        b.merge(cylinder(3.0, 3.0, 0.3, "gunmetal", 12, "y", (0.0, 20.0, 0.0)))
        b.merge(cylinder(2.6, 0.2, 2.0, "paint_red", 12, "y", (0.0, 24.0, 0.0)))
        lamp = Mesh().merge(box(0.8, 0.8, 1.4, "lamp_white", center=(0.0, 0.0, 0.5)))
        m.add("lamp", lamp, (0.0, 21.5, 0.0), parent="body")
        H.joint(m, "lamp", "y", 0.0, TAU, spin=True)
        b.merge(box(10.0, 1.0, 10.0, "fieldstone", center=(0.0, -0.3, 0.0)))
        m.meta["light"] = [0.0, 21.5, 0.0]
    elif variant == "boathouse":
        b.merge(box(8.0, 4.0, 12.0, {"default": "planks", "front": "dark_wood"}, center=(0.0, 3.0, 0.0)))
        b.merge(box(5.0, 3.2, 0.3, "dark_wood", center=(0.0, 2.6, 6.05)))  # the water door
        b.merge(box(8.6, 0.2, 12.6, "hull_red", center=(0.0, 5.1, 0.0)))
        b.merge(box(6.0, 1.2, 12.6, "hull_red", center=(0.0, 5.8, 0.0), top=(0.1, 1.0)))
        for z in (-5.5, 5.5):
            for sx in (-1, 1):
                b.merge(cylinder(0.2, 0.2, 3.0, "dark_wood", 6, "y", (sx * 3.8, -0.5, z)))
        m.meta["spots"] = {"berth": [[0.0, 0.0, 0.0, 0.0]]}
    elif variant == "slipway":
        b.merge(box(6.0, 0.4, 20.0, "concrete", center=(0.0, -0.8, 0.0)).transformed(rot_x(-0.12)))
        for sx in (-1, 1):
            b.merge(box(0.2, 0.2, 20.0, "iron", center=(sx * 1.5, -0.5, 0.0)).transformed(rot_x(-0.12)))
        m.meta["spots"] = {"top": [[0.0, 0.6, -9.0, 0.0]], "water": [[0.0, 0.0, 10.0, 0.0]]}
    elif variant == "crane":
        b.merge(box(2.0, 12.0, 2.0, "paint_yellow", center=(0.0, 6.0, 0.0)))
        jib = Mesh().merge(box(1.2, 1.2, 16.0, "paint_yellow", center=(0.0, 0.0, 6.0)))
        jib.merge(box(2.0, 2.0, 3.0, "gunmetal", center=(0.0, 0.0, -3.0)))
        jib.merge(cylinder(0.04, 0.04, 8.0, "steel", 4, "y", (0.0, -4.0, 13.0)))
        jib.merge(box(0.6, 0.4, 0.6, "hazard", center=(0.0, -8.0, 13.0)))
        m.add("jib", jib, (0.0, 12.6, 0.0), parent="body")
        H.joint(m, "jib", "y", -math.pi, math.pi)
        b.merge(box(4.0, 0.5, 4.0, "concrete", center=(0.0, 0.25, 0.0)))
    elif variant == "bollard":
        b.merge(cylinder(0.25, 0.3, 0.6, "iron", 8, "y", (0.0, 0.3, 0.0)))
        b.merge(cylinder(0.33, 0.33, 0.08, "iron", 8, "y", (0.0, 0.62, 0.0)))
    else:
        raise ValueError(variant)
    return m


def boat_clips(variant, seed, **params):
    """idle, and run: the propellers turning (four frames loop)."""
    params.pop("spin", None)
    return {"idle": {"models": [boat(variant, seed, **params)], "fps": 1, "loop": True, "rigid": True},
            "run": {"models": [boat(variant, seed, spin=k * (TAU / 12) / 4, **params) for k in range(4)], "fps": 24,
                    "loop": True, "rigid": True}}


register("boats", "boat", boat, BOATS, ("vehicle", "boat", "sea"), LAYOUT, clips=boat_clips,
         params={"paint": Param("auto", doc="hull colour", choices=["auto"] + HULL_PAINTS)})
register("boats", "harbour", harbour, HARBOUR, ("harbour", "prop", "sea"), LAYOUT,
         params={"length": Param(20.0, 4.0, 200.0, doc="jetty or pontoon length (m)")})
