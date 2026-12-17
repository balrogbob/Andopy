"""Roads kit: modular road tiles, road signs, traffic lights, street lights and
roadside barriers. Atlas layout "urban". Standard library only.

Road tiles are 8 m x 8 m, centred on the origin, the road surface at y = 0:
a 5.5 m carriageway (two lanes) between 1.25 m sidewalks raised 0.15 m. Every
junction uses the same 1.25 m kerb radius, so tiles fit in any rotation.
Each tile's meta lists the sides it opens to ("connects"), using map
directions: n = -z, s = +z, e = +x, w = -x. Rotating a tile 90 degrees
clockwise on the map (about -y) maps n->e->s->w->n.

Texture scale is anchored to world x/z (asphalt repeats every 4 m, paving
every 2 m), so tiles placed on an 8 m grid continue each other's texture.

Signs face +z (towards traffic coming from +z), on a post on the ground at the
origin. Traffic lights face +z with each lamp a separate part (lamp_red,
lamp_amber, lamp_green) so a game can switch them.
"""

import math

from .. import signs
from ..mesh import Mesh, Model, arc, box, cylinder, extrude, flat_poly, panel, rot_z, translate, wall
from ..registry import register

TILE = 8.0
HALF = TILE / 2
LANE_HALF = 2.75          # half the carriageway width
WALK = HALF - LANE_HALF   # sidewalk width (1.25 m)
KERB_H = 0.15
KERB_R = WALK             # kerb return radius at junctions
PAINT_Y = 0.012           # road markings float this far above the asphalt
LINE_W = 0.14
CONNECTS = {"straight": "ns", "crosswalk": "ns", "corner": "se", "tee": "esw", "cross": "nesw",
            "end": "s", "plaza": "", "parking": "s"}
ROAD_VARIANTS = list(CONNECTS)


def _model(name, mesh, **meta):
    m = Model(name, {"atlas": "urban", **meta})
    m.add("root", mesh)
    return m


def _on_boundary(a, b):
    """True if the edge a-b lies on the tile's outer border (hidden against the next tile)."""
    for axis in (0, 1):
        for side in (-HALF, HALF):
            if abs(a[axis] - side) < 1e-6 and abs(b[axis] - side) < 1e-6:
                return True
    return False


def sidewalk(mesh, outline):
    """A raised paving block: paved top, kerb faces on the road side only."""
    flat_poly(outline, KERB_H, "paving", cell=2.0, mesh=mesh)
    n = len(outline)
    area = sum(outline[i][0] * outline[(i + 1) % n][1] - outline[(i + 1) % n][0] * outline[i][1] for i in range(n))
    for i in range(n):
        a, b = outline[i], outline[(i + 1) % n]
        if _on_boundary(a, b):
            continue
        dx, dz = b[0] - a[0], b[1] - a[1]
        out = (a[0] + dx / 2 + (dz if area > 0 else -dz), a[1] + dz / 2 + (-dx if area > 0 else dx))
        wall(a, b, 0.0, KERB_H, "kerb", cell=(2.0, KERB_H), outside=out, mesh=mesh)
    return mesh


def _corner_block(cx, cz):
    """The quarter-disc sidewalk in the tile corner (cx, cz) = (+-HALF, +-HALF)."""
    # the arc runs from the point on the tile edge x = cx to the one on z = cz
    start = math.atan2(-math.copysign(1, cz), 0.0)
    end = math.atan2(0.0, -math.copysign(1, cx))
    if abs(end - start) > math.pi:
        end += 2 * math.pi if end < start else -2 * math.pi
    return [(cx, cz)] + arc(cx, cz, KERB_R, start, end, 5)


def _dash(mesh, x0, z0, x1, z1, width=LINE_W, mat="road_white"):
    dx, dz = x1 - x0, z1 - z0
    ln = math.hypot(dx, dz) or 1.0
    nx, nz = -dz / ln * width / 2, dx / ln * width / 2
    flat_poly([(x0 + nx, z0 + nz), (x1 + nx, z1 + nz), (x1 - nx, z1 - nz), (x0 - nx, z0 - nz)], PAINT_Y, mat,
              mesh=mesh)


def _centre_dashes(mesh, axis, lo=-HALF, hi=HALF, mat="road_white"):
    """Dashes 2 m long every 4 m along x (axis 0) or z (axis 1), aligned to the world grid."""
    k = math.floor(lo / 4.0)
    while k * 4.0 < hi:
        a, b = max(k * 4.0 + 1.0, lo), min(k * 4.0 + 3.0, hi)
        if b - a > 0.2:
            if axis == 1:
                _dash(mesh, 0.0, a, 0.0, b, mat=mat)
            else:
                _dash(mesh, a, 0.0, b, 0.0, mat=mat)
        k += 1


def _stop_line(mesh, side):
    """A stop line across the incoming lane of the arm on `side` (right-hand traffic)."""
    d = HALF - 0.35
    if side == "s":    # traffic heads north (-z) in the east lane
        _dash(mesh, 0.1, d, LANE_HALF - 0.1, d, 0.3)
    elif side == "n":  # heads south in the west lane
        _dash(mesh, -LANE_HALF + 0.1, -d, -0.1, -d, 0.3)
    elif side == "e":  # heads west in the north lane
        _dash(mesh, d, -LANE_HALF + 0.1, d, -0.1, 0.3)
    elif side == "w":  # heads east in the south lane
        _dash(mesh, -d, 0.1, -d, LANE_HALF - 0.1, 0.3)


def road(variant="straight", seed=0, markings="white"):
    """One 8 m road tile (see the module notes)."""
    import random
    rng = random.Random(f"road-{variant}-{seed}")
    paint = "road_yellow" if markings == "yellow" else "road_white"
    m = Mesh()
    H, W = HALF, LANE_HALF
    sq = [(-H, -H), (H, -H), (H, H), (-H, H)]
    if variant == "plaza":
        sidewalk(m, sq)
    else:
        flat_poly(sq, 0.0, "asphalt", cell=4.0, mesh=m)
    if variant in ("straight", "crosswalk"):
        sidewalk(m, [(-H, -H), (-W, -H), (-W, H), (-H, H)])
        sidewalk(m, [(W, -H), (H, -H), (H, H), (W, H)])
        if variant == "straight":
            _centre_dashes(m, 1, mat=paint)
        else:
            x = -W + 0.35
            while x < W - 0.3:
                _dash(m, x + 0.25, -1.5, x + 0.25, 1.5, 0.5)
                x += 1.0
            _centre_dashes(m, 1, -H, -2.0, paint)
            _centre_dashes(m, 1, 2.0, H, paint)
    elif variant == "corner":   # from the south side round to the east side
        r_out = HALF + LANE_HALF
        outer = [(-H, -H), (H, -H), (H, H - r_out)] + arc(H, H, r_out, -math.pi / 2, -math.pi, 8)[1:-1] + \
                [(H - r_out, H), (-H, H)]
        sidewalk(m, outer)
        sidewalk(m, _corner_block(H, H))
        pts = arc(H, H, HALF, -math.pi / 2 - 0.06, -math.pi + 0.06, 12)  # kept off the tile edges
        for i in range(0, 12, 3):  # dashes along the centre line
            _dash(m, *pts[i], *pts[i + 2], mat=paint)
    elif variant == "tee":      # through road east-west, stem to the south
        sidewalk(m, [(-H, -H), (H, -H), (H, -W), (-H, -W)])
        sidewalk(m, _corner_block(-H, H))
        sidewalk(m, _corner_block(H, H))
        _centre_dashes(m, 0, -H, -W - 0.5, paint)
        _centre_dashes(m, 0, W + 0.5, H, paint)
        _stop_line(m, "s")
    elif variant == "cross":
        for cx in (-H, H):
            for cz in (-H, H):
                sidewalk(m, _corner_block(cx, cz))
        for side in "nesw":
            _stop_line(m, side)
    elif variant == "end":      # dead end, open to the south, with a rounded end
        outline = [(-H, -H), (H, -H), (H, H), (W, H), (W, 0.0)] + arc(0.0, 0.0, W, 0.0, -math.pi, 10)[1:-1] + \
                  [(-W, 0.0), (-W, H), (-H, H)]
        sidewalk(m, outline)
        _centre_dashes(m, 1, 0.5, H, paint)
    elif variant == "parking":  # bays along the north side, aisle to the south
        sidewalk(m, [(-H, -H), (H, -H), (H, -H + 0.6), (-H, -H + 0.6)])
        for i in range(4):
            x = -3.75 + 2.5 * i
            _dash(m, x, -H + 0.6, x, 0.6, 0.12)
        _dash(m, -3.75, 0.6, 3.75, 0.6, 0.12)
    if variant in ("straight", "parking") and rng.random() < 0.5:  # an occasional manhole
        x = rng.choice([-1.4, 1.4]) if variant == "straight" else rng.uniform(-2, 2)
        z = rng.uniform(-2.5, 2.5)
        flat_poly(arc(x, z, 0.35, 0, 2 * math.pi, 10)[:-1], 0.008, "manhole", mesh=m)
    return _model(f"road_{variant}_{seed}", m, kind="road_tile", tile_size=TILE, connects=list(CONNECTS[variant]),
                  carriageway=LANE_HALF * 2, sidewalk_height=KERB_H, footprint=[TILE, TILE])


# --------------------------------------------------------------------------- signs

def _plate(kind, centre_y, facing=1.0, x=0.0, z=0.0, rot=0.0):
    """A sign plate: designed front, plain back and a thin edge."""
    shape = signs.SHAPES[kind]
    w, h = signs.SIZES[kind]
    us, vs = [p[0] for p in shape], [p[1] for p in shape]
    sx, sy = w / (max(us) - min(us)), h / (max(vs) - min(vs))
    cu, cv = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
    t = 0.02
    c, s = math.cos(rot), math.sin(rot)

    def place(lx, ly, lz):
        return (x + lx * c + lz * s, ly, z - lx * s + lz * c)

    front = [place((u - cu) * sx, centre_y - (v - cv) * sy, t / 2) for u, v in shape]
    back = [place((u - cu) * sx, centre_y - (v - cv) * sy, -t / 2) for u, v in shape]
    m = Mesh()
    inside = place(0.0, centre_y, 0.0)
    m.poly(front, signs.material(kind), outward=inside, uvs=list(shape))
    m.poly(back, "sign_back", outward=inside)
    for i in range(len(shape)):
        j = (i + 1) % len(shape)
        m.poly([front[i], front[j], back[j], back[i]], "sign_back", outward=inside)
    return m


def sign(variant="stop", seed=0, post=True):
    """A road sign on a post (or post=False for the plate alone, centred at y = 0)."""
    m = Mesh()
    w, h = signs.SIZES[variant]
    top = 2.0 + h / 2
    if variant == "street":   # two name plates crossed on top of the post
        m.merge(_plate("street", 2.7))
        m.merge(_plate("street", 2.95, rot=math.pi / 2))
        if post:
            m.merge(cylinder(0.035, 0.035, 3.08, "metal", 8, "y", (0.0, 1.54, -0.03)))
    elif variant == "direction":  # a big board on two posts
        m.merge(_plate("direction", 2.4))
        if post:
            for x in (-0.55, 0.55):
                m.merge(cylinder(0.04, 0.04, 2.8, "metal", 8, "y", (x, 1.4, -0.05)))
    else:
        cy = top if post else 0.0
        m.merge(_plate(variant, cy))
        if post:
            m.merge(cylinder(0.035, 0.035, cy + 0.1, "metal", 8, "y", (0.0, (cy + 0.1) / 2, -0.03)))
            m.merge(cylinder(0.08, 0.06, 0.08, "concrete", 8, "y", (0.0, 0.04, -0.03)))
    return _model(f"sign_{variant}_{seed}", m, kind="sign", sign=variant, footprint_radius=0.3,
                  blocks_movement=False)


# --------------------------------------------------------------------------- lights

def _lamp_disc(mat, centre, r=0.1):
    pts = [(centre[0] + r * math.cos(a), centre[1] + r * math.sin(a), centre[2])
           for a in (2 * math.pi * i / 8 for i in range(8))]
    uvs = [(0.5 + 0.5 * math.cos(2 * math.pi * i / 8), 0.5 - 0.5 * math.sin(2 * math.pi * i / 8)) for i in range(8)]
    return Mesh().poly(pts, mat, outward=(centre[0], centre[1], centre[2] - 1), uvs=uvs)


def traffic_light(variant="pole", seed=0):
    """variants: pole (3.4 m post), overhead (mast arm over the road, head at x = -3),
    pedestrian (two-lamp head). Lamp parts: lamp_red, lamp_amber, lamp_green."""
    model = Model(f"traffic_light_{variant}_{seed}", {"atlas": "urban", "kind": "traffic_light",
                                                       "footprint_radius": 0.3, "blocks_movement": True})
    post = Mesh()
    lamps = ("lamp_red", "lamp_amber", "lamp_green") if variant != "pedestrian" else ("lamp_red", "lamp_green")
    head_h = 0.32 * len(lamps) + 0.12
    if variant == "overhead":
        post.merge(cylinder(0.1, 0.08, 5.8, "metal", 8, "y", (0.0, 2.9, 0.0)))
        post.merge(cylinder(0.06, 0.05, 4.0, "metal", 6, "x", (-2.0, 5.6, 0.0)))
        head = (-3.0, 5.45 - head_h / 2, 0.0)
        post.merge(cylinder(0.03, 0.03, 0.2, "gunmetal", 6, "y", (-3.0, 5.5, 0.0)))
        post.merge(box(0.3, 1.6, 0.3, "concrete", center=(0.0, -0.8, 0.0)))  # buried foundation
    else:
        tall = 3.4 if variant == "pole" else 2.8
        post.merge(cylinder(0.06, 0.06, tall, "metal", 8, "y", (0.0, tall / 2, 0.0)))
        head = (0.0, tall - head_h / 2 + 0.05, 0.08)
    post.merge(cylinder(0.12, 0.1, 0.1, "concrete", 8, "y", (0.0, 0.05, 0.0)))
    model.add("post", post)
    hm = box(0.34, head_h, 0.26, "gunmetal")
    hm.merge(box(0.5, head_h + 0.1, 0.02, "gunmetal", center=(0.0, 0.0, -0.14)))  # back plate
    model.add("head", hm, head, parent="post")
    for i, mat in enumerate(lamps):
        y = head_h / 2 - 0.22 - 0.32 * i
        visor = box(0.26, 0.03, 0.16, "gunmetal", center=(0.0, y + 0.13, 0.2))
        lamp = _lamp_disc(mat, (0.0, 0.0, 0.0), 0.1)
        model.parts["head"].mesh.merge(visor)
        model.add(mat, lamp, (0.0, y, 0.135), parent="head")
    model.meta["lamp_parts"] = list(lamps)
    return model


def street_light(variant="modern", seed=0):
    """variants: modern (8 m pole, one arm), double (two arms), classic (4 m lantern post)."""
    m = Mesh()
    if variant == "classic":
        m.merge(cylinder(0.12, 0.09, 0.5, "gunmetal", 8, "y", (0.0, 0.25, 0.0)))
        m.merge(cylinder(0.06, 0.05, 3.3, "gunmetal", 8, "y", (0.0, 2.1, 0.0)))
        m.merge(cylinder(0.12, 0.2, 0.12, "gunmetal", 8, "y", (0.0, 3.8, 0.0)))
        m.merge(cylinder(0.18, 0.14, 0.45, "lamp_white", 6, "y", (0.0, 4.08, 0.0),
                         cap_mats=("gunmetal", "gunmetal")))
        m.merge(cylinder(0.24, 0.04, 0.22, "gunmetal", 6, "y", (0.0, 4.42, 0.0)))
        height = 4.5
    else:
        m.merge(cylinder(0.13, 0.07, 8.0, "metal", 8, "y", (0.0, 4.0, 0.0)))
        m.merge(cylinder(0.16, 0.14, 0.4, "concrete", 8, "y", (0.0, 0.2, 0.0)))
        arms = (1.0,) if variant == "modern" else (1.0, -1.0)
        for s in arms:
            m.merge(cylinder(0.04, 0.04, 1.6, "metal", 6, "z", (0.0, 7.8, 0.8 * s)))
            m.merge(box(0.36, 0.12, 0.7, {"default": "metal", "bottom": "lamp_white"}, center=(0.0, 7.78, 1.75 * s)))
        height = 8.0
    return _model(f"street_light_{variant}_{seed}", m, kind="street_light", footprint_radius=0.3,
                  blocks_movement=True, light_height=height)


# --------------------------------------------------------------------------- barriers

def guardrail(variant="straight", seed=0):
    """variants: straight (4 m section), end (a 2 m section bent down to the ground)."""
    m = Mesh()
    length = 4.0 if variant == "straight" else 2.0
    for x in ([-1.0, 1.0] if variant == "straight" else [0.0]):
        m.merge(box(0.1, 0.8, 0.1, "metal", center=(x, 0.4, 0.0)))
    if variant == "straight":
        m.merge(box(length, 0.3, 0.06, "metal", center=(0.0, 0.62, 0.08)))
    else:
        m.merge(box(1.0, 0.3, 0.06, "metal", center=(-0.5, 0.62, 0.08)))
        drop = math.atan2(0.5, 1.0)  # the rail ramps down into the ground
        m.merge(box(1.12, 0.3, 0.06, "metal").transformed(translate(0.5, 0.37, 0.08), rot_z(-drop)))
    return _model(f"guardrail_{variant}_{seed}", m, kind="barrier", length=length, blocks_movement=True)


def bollard(variant="steel", seed=0):
    """variants: steel (with a reflective band), concrete, post (wooden)."""
    if variant == "steel":
        m = cylinder(0.08, 0.08, 0.9, "gunmetal", 8, "y", (0.0, 0.45, 0.0))
        m.merge(cylinder(0.083, 0.083, 0.08, "white_paint", 8, "y", (0.0, 0.75, 0.0)))
    elif variant == "concrete":
        m = cylinder(0.22, 0.18, 0.7, "concrete", 8, "y", (0.0, 0.35, 0.0))
    else:
        m = box(0.14, 1.0, 0.14, "planks", center=(0.0, 0.5, 0.0))
        m.merge(box(0.15, 0.1, 0.15, "white_paint", center=(0.0, 0.85, 0.0)))
    return _model(f"bollard_{variant}_{seed}", m, kind="bollard", footprint_radius=0.25, blocks_movement=True)


def speed_bump(variant="bump", seed=0):
    """variants: bump (a 5.5 m hump across one carriageway, along x), table (a flat-topped crossing)."""
    m = Mesh()
    w = LANE_HALF * 2
    if variant == "bump":
        prof = [(-0.5, 0.0), (-0.25, 0.06), (0.0, 0.08), (0.25, 0.06), (0.5, 0.0)]
    else:
        prof = [(-1.6, 0.0), (-1.0, 0.1), (1.0, 0.1), (1.6, 0.0)]
    m.merge(extrude([(z, y) for z, y in prof], w, "asphalt"))
    for i in range(6):  # painted blocks on top
        x = -w / 2 + 0.5 + i * (w - 1.0) / 5
        flat_poly([(x - 0.15, -0.12), (x + 0.15, -0.12), (x + 0.15, 0.12), (x - 0.15, 0.12)],
                  max(y for _, y in prof) + 0.004, "road_white", mesh=m)
    return _model(f"speed_bump_{variant}_{seed}", m, kind="speed_bump", blocks_movement=False)


def cone(variant="cone", seed=0):
    """variants: cone (traffic cone), barrel (drum with reflective bands), sign (A-frame 'works' sign)."""
    m = Mesh()
    if variant == "cone":
        m.merge(box(0.38, 0.04, 0.38, "orange", center=(0.0, 0.02, 0.0)))
        m.merge(cylinder(0.15, 0.03, 0.68, "orange", 8, "y", (0.0, 0.38, 0.0)))
        m.merge(cylinder(0.105, 0.075, 0.12, "white_paint", 8, "y", (0.0, 0.45, 0.0)))
    elif variant == "barrel":
        m.merge(cylinder(0.3, 0.27, 0.95, "orange", 10, "y", (0.0, 0.475, 0.0)))
        for y in (0.35, 0.65):
            m.merge(cylinder(0.305, 0.3, 0.1, "white_paint", 10, "y", (0.0, y, 0.0)))
    else:
        for s in (-1.0, 1.0):
            m.merge(panel((0.0, 0.5, 0.18 * s), (0.4, 0.0, 0.0), (0.0, 0.5, -0.14 * s), "hazard", 0.02))
    return _model(f"cone_{variant}_{seed}", m, kind="traffic_cone", footprint_radius=0.25, blocks_movement=False)


register("roads", "road", road, ROAD_VARIANTS, ("road", "tile", "modular"), "urban",
         doc="8 m modular road tiles: straight, crosswalk, corner, tee, cross, end, plaza, parking",
         footprint=(TILE, TILE))
register("roads", "sign", sign, signs.KINDS, ("sign", "street", "prop"), "urban",
         doc="road signs on posts: stop, yield, speed limit, no entry, warning, info, parking, "
             "street name, crossing, no parking, direction board")
register("roads", "traffic_light", traffic_light, ["pole", "overhead", "pedestrian"], ("light", "street", "prop"),
         "urban", doc="traffic lights with switchable lamp parts")
register("roads", "street_light", street_light, ["modern", "double", "classic"], ("light", "street", "prop"),
         "urban", doc="street lamps")
register("roads", "guardrail", guardrail, ["straight", "end"], ("barrier", "street", "prop"), "urban")
register("roads", "bollard", bollard, ["steel", "concrete", "post"], ("barrier", "street", "prop"), "urban")
register("roads", "speed_bump", speed_bump, ["bump", "table"], ("road", "prop"), "urban")
register("roads", "cone", cone, ["cone", "barrel", "sign"], ("barrier", "construction", "prop"), "urban")
