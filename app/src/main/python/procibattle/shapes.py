"""Hard-surface shape helpers: outlines, plates with holes, lathes, sweeps
and bevelled boxes. The kitbash kit is built from these, and they are handy
for any model that needs more than boxes and cylinders.

2D outlines are lists of (x, y) points, counter-clockwise. A plate is an
outline (with holes) extruded along z; a lathe turns a (radius, height)
profile around y; a sweep pulls a 2D profile along a 3D path with mitred
joints, so trims turn corners cleanly.

Standard library only.
"""

import math

from .mesh import Mesh, _area2, add, cross, dot, length, mul, normalize, sub, triangulate

TAU = 2.0 * math.pi


# --------------------------------------------------------------------------- 2D outlines

def circle(r, sides=12, cx=0.0, cy=0.0, phase=0.0):
    return [(cx + r * math.cos(phase + TAU * i / sides), cy + r * math.sin(phase + TAU * i / sides))
            for i in range(sides)]


def ngon(r, sides, cx=0.0, cy=0.0):
    """A regular polygon with a flat bottom edge (hex nuts, octagonal plates)."""
    return circle(r, sides, cx, cy, -math.pi / 2 + math.pi / sides)


def rect(w, h, cx=0.0, cy=0.0):
    return [(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2), (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)]


def rounded_rect(w, h, r, seg=3, cx=0.0, cy=0.0, chamfer=False):
    """A rectangle with rounded (or, with chamfer=True, cut) corners."""
    r = max(0.0, min(r, w / 2 - 1e-4, h / 2 - 1e-4))
    if r <= 1e-6:
        return rect(w, h, cx, cy)
    seg = 1 if chamfer else seg
    out = []
    for qx, qy, a0 in ((1, -1, -math.pi / 2), (1, 1, 0.0), (-1, 1, math.pi / 2), (-1, -1, math.pi)):
        ox, oy = cx + qx * (w / 2 - r), cy + qy * (h / 2 - r)
        for i in range(seg + 1):
            a = a0 + (math.pi / 2) * i / seg
            out.append((ox + r * math.cos(a), oy + r * math.sin(a)))
    return out


def stadium(length_, r, seg=6, cx=0.0, cy=0.0):
    """A slot / link plate: two half circles of radius r, centres length_ apart along x."""
    out = []
    for sx, a0 in ((1, -math.pi / 2), (-1, math.pi / 2)):
        ox = cx + sx * length_ / 2
        for i in range(seg + 1):
            a = a0 + math.pi * i / seg
            out.append((ox + r * math.cos(a), cy + r * math.sin(a)))
    return out


def lobes(centres, r, seg=6):
    """The convex hull of circles of radius r at `centres`: link plates with
    three or four holes, clevis ears, cam plates."""
    pts = [(cx + r * math.cos(TAU * i / (seg * 4)), cy + r * math.sin(TAU * i / (seg * 4)))
           for cx, cy in centres for i in range(seg * 4)]
    return hull2d(pts)


def hull2d(pts):
    """Convex hull (monotone chain), counter-clockwise."""
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def half(points):
        out = []
        for p in points:
            while len(out) >= 2 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                     - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 1e-12:
                out.pop()
            out.append(p)
        return out

    lower, upper = half(pts), half(reversed(pts))
    return lower[:-1] + upper[:-1]


def gear(r_root, r_tip, teeth, tip_frac=0.45):
    """A spur gear / sprocket outline with trapezoid teeth."""
    out = []
    step = TAU / teeth
    for i in range(teeth):
        a = i * step
        tip_half = step * tip_frac / 2
        for ang, r in ((a - step / 2 + 0.02 * step, r_root), (a - tip_half - 0.08 * step, r_root),
                       (a - tip_half, r_tip), (a + tip_half, r_tip), (a + tip_half + 0.08 * step, r_root)):
            out.append((r * math.cos(ang), r * math.sin(ang)))
    return out


def star(r_out, r_in, points, phase=math.pi / 2):
    return [((r_out if i % 2 == 0 else r_in) * math.cos(phase + math.pi * i / points),
             (r_out if i % 2 == 0 else r_in) * math.sin(phase + math.pi * i / points)) for i in range(points * 2)]


def ccw(outline):
    return list(outline) if _area2(outline) > 0 else list(reversed(outline))


def offset(outline, d):
    """Move every edge of a counter-clockwise outline outward by d (inward
    when negative), with mitred corners. Good for bevels and frames."""
    pts = ccw(outline)
    n = len(pts)
    out = []
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        e0 = normalize((p1[0] - p0[0], p1[1] - p0[1], 0.0))
        e1 = normalize((p2[0] - p1[0], p2[1] - p1[1], 0.0))
        n0 = (e0[1], -e0[0])
        n1 = (e1[1], -e1[0])
        bx, by = n0[0] + n1[0], n0[1] + n1[1]
        bl = math.hypot(bx, by)
        if bl < 1e-9:
            out.append((p1[0] + n0[0] * d, p1[1] + n0[1] * d))
            continue
        bx, by = bx / bl, by / bl
        k = d / max(0.25, bx * n0[0] + by * n0[1])
        out.append((p1[0] + bx * k, p1[1] + by * k))
    return out


def transform2d(outline, dx=0.0, dy=0.0, angle=0.0, sx=1.0, sy=None):
    sy = sx if sy is None else sy
    c, s = math.cos(angle), math.sin(angle)
    return [(dx + c * x * sx - s * y * sy, dy + s * x * sx + c * y * sy) for x, y in outline]


# --------------------------------------------------------------------------- triangulating with holes

def _segments_cross(a, b, c, d):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return (o1 * o2 < -1e-12) and (o3 * o4 < -1e-12)


def bridge_holes(outer, holes):
    """One simple polygon from an outline and its holes, joined by zero-width
    bridges, ready for ear clipping."""
    poly = ccw(outer)
    holes = [list(reversed(ccw(h))) for h in holes]  # holes run clockwise
    holes.sort(key=lambda h: -max(p[0] for p in h))
    for hole in holes:
        mi = max(range(len(hole)), key=lambda i: (hole[i][0], -hole[i][1]))
        m = hole[mi]
        edges = [(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))]
        edges += [(h[i], h[(i + 1) % len(h)]) for h in holes for i in range(len(h))]
        best, best_d = None, None
        for i, p in enumerate(poly):
            d = (p[0] - m[0]) ** 2 + (p[1] - m[1]) ** 2
            if best_d is not None and d >= best_d:
                continue
            if any(_segments_cross(m, p, a, b) for a, b in edges if m not in (a, b) and p not in (a, b)):
                continue
            best, best_d = i, d
        if best is None:
            best = min(range(len(poly)), key=lambda i: (poly[i][0] - m[0]) ** 2 + (poly[i][1] - m[1]) ** 2)
        loop = hole[mi:] + hole[:mi + 1]
        poly = poly[:best + 1] + loop + [poly[best]] + poly[best + 1:]
    return poly


def fill(outer, holes=()):
    """Triangles [(p, q, r), ...] (counter-clockwise) covering outer minus holes."""
    poly = bridge_holes(outer, holes) if holes else ccw(outer)
    return [(poly[i], poly[j], poly[k]) for i, j, k in triangulate(poly)]


# --------------------------------------------------------------------------- solids

def _quad(m, a, b, c, d, mat):
    """A quad a-b-c-d whose front is given by its winding (counter-clockwise)."""
    m.poly([a, b, c, d], mat)


def plate(outline, thickness, mats="metal", holes=(), bevel=0.0, center_z=0.0, mesh=None):
    """Extrude a 2D outline (with holes) along z, centred on center_z.

    mats: a material or a dict with "face" (front and back), "side" and "hole".
    bevel cuts the outer edge of both faces at 45 degrees."""
    m = mesh if mesh is not None else Mesh()
    if isinstance(mats, str):
        mats = {"face": mats, "side": mats}
    face, side = mats.get("face", mats.get("side")), mats.get("side", mats.get("face"))
    hole_mat = mats.get("hole", side)
    outer = ccw(outline)
    h = thickness / 2.0
    bevel = min(bevel, h * 0.9)
    inner = offset(outer, -bevel) if bevel > 0 else outer
    z0, z1 = center_z - h, center_z + h
    for p, q, r in fill(inner, holes):
        m.poly([(p[0], p[1], z1), (q[0], q[1], z1), (r[0], r[1], z1)], face)
        m.poly([(r[0], r[1], z0), (q[0], q[1], z0), (p[0], p[1], z0)], face)
    rings = [(inner, z0), (outer, z0 + bevel), (outer, z1 - bevel), (inner, z1)] if bevel > 0 else [(outer, z0), (outer, z1)]
    n = len(outer)
    for (ra, za), (rb, zb) in zip(rings, rings[1:]):
        if zb - za < 1e-9:
            continue
        mat = side if (ra is outer and rb is outer) else face
        for i in range(n):
            a, b = ra[i], ra[(i + 1) % n]
            c, d = rb[(i + 1) % n], rb[i]
            _quad(m, (a[0], a[1], za), (b[0], b[1], za), (c[0], c[1], zb), (d[0], d[1], zb), mat)
    for hole in holes:
        hl = ccw(hole)
        k = len(hl)
        for i in range(k):  # hole walls face inwards, towards the hole's centre
            a, b = hl[i], hl[(i + 1) % k]
            _quad(m, (b[0], b[1], z0), (a[0], a[1], z0), (a[0], a[1], z1), (b[0], b[1], z1), hole_mat)
    return m


def lathe(profile, sides=12, mats="metal", seg_mats=None, center=(0.0, 0.0, 0.0), phase=None, caps=True,
          follow=False):
    """Turn a profile [(radius, y), ...] (bottom to top) around the y axis.

    seg_mats[i] is the material of the band between profile points i and i+1.
    Points with radius 0 close the shape at that end. Flat caps close the
    bottom and top when their radius is above 0.

    Bands normally face away from the axis whichever way the profile runs.
    With follow=True the outside is on the right of the profile's direction
    in the (radius, y) plane instead, so a profile that goes up the outside
    and back down the inside makes a hollow shell (a bowl, a tube's bore)."""
    m = Mesh()
    cx, cy, cz = center
    phase = math.pi / sides if phase is None else phase
    rings = []
    for r, y in profile:
        rings.append([(cx + r * math.cos(phase + TAU * i / sides), cy + y, cz + r * math.sin(phase + TAU * i / sides))
                      for i in range(sides)])
    for j in range(len(profile) - 1):
        mat = seg_mats[j] if seg_mats and seg_mats[j] else mats
        a, b = rings[j], rings[j + 1]
        if profile[j][0] < 1e-9 and profile[j + 1][0] < 1e-9:
            continue
        for i in range(sides):
            i2 = (i + 1) % sides
            # counter-clockwise seen from outside: a[i] -> a[i2] go round the
            # axis the "wrong" way for an outward normal, so wind b first
            if follow or profile[j + 1][1] >= profile[j][1]:
                pts = [a[i], b[i], b[i2], a[i2]]
            else:
                pts = [a[i], a[i2], b[i2], b[i]]
            if profile[j][0] < 1e-9:
                pts = [a[i], b[i], b[i2]] if follow or profile[j + 1][1] >= profile[j][1] else [a[i], b[i2], b[i]]
            elif profile[j + 1][0] < 1e-9:
                pts = [a[i], b[i], a[i2]] if follow or profile[j + 1][1] >= profile[j][1] else [a[i], a[i2], b[i]]
            m.poly(pts, mat)
    if caps:
        cap = seg_mats[0] if seg_mats and seg_mats[0] else mats
        top = seg_mats[-1] if seg_mats and seg_mats[-1] else mats
        if profile[0][0] > 1e-9:
            m.poly(list(rings[0]), cap)  # this winding faces down
        if profile[-1][0] > 1e-9:
            m.poly(list(reversed(rings[-1])), top)
    return m


def _frames(path):
    """Parallel-transported (tangent, normal, binormal) per segment."""
    dirs = [normalize(sub(b, a)) for a, b in zip(path, path[1:])]
    t = dirs[0]
    ref = (0.0, 1.0, 0.0) if abs(t[1]) < 0.95 else (0.0, 0.0, 1.0)
    n = normalize(sub(ref, mul(t, dot(ref, t))))
    frames = [(t, n, cross(t, n))]
    for d in dirs[1:]:
        pt, pn, _ = frames[-1]
        axis = cross(pt, d)
        s = length(axis)
        c = dot(pt, d)
        if s > 1e-9:  # rotate the normal by the same rotation that turns pt into d
            k = mul(axis, 1.0 / s)
            ang = math.atan2(s, c)
            pn = add(add(mul(pn, math.cos(ang)), mul(cross(k, pn), math.sin(ang))),
                     mul(k, dot(k, pn) * (1 - math.cos(ang))))
        pn = normalize(sub(pn, mul(d, dot(pn, d))))
        frames.append((d, pn, cross(d, pn)))
    return frames


def sweep(path, profile, mats="metal", closed=False, caps=True, edge_mats=None, cap_mats=None):
    """Pull a 2D profile [(x, y), ...] along a 3D path with mitred joints.

    x runs to the path's right (the binormal) and y along its normal, which
    starts as close to world up as possible. closed=True joins the end to the
    start (a trim round a building). edge_mats[i] gives profile edge i its own
    material."""
    path = [tuple(map(float, p)) for p in path]
    if closed and path[0] != path[-1]:
        path = path + [path[0]]
    frames = _frames(path)
    prof = ccw(profile)
    nrings = len(path)
    rings = []
    for i in range(nrings):
        if i == 0 and not closed:
            t, n, b = frames[0]
            plane = t
            pt_t = t
        elif i == nrings - 1 and not closed:
            t, n, b = frames[-1]
            plane = t
            pt_t = t
        else:
            t_in = frames[i - 1][0] if i > 0 else frames[-1][0]
            t_out = frames[i][0] if i < len(frames) else frames[0][0]
            t, n, b = frames[i - 1] if i > 0 else frames[-1]
            plane = normalize(add(t_in, t_out))
            pt_t = t
        p = path[i]
        ring = []
        for x, y in prof:
            q = add(p, add(mul(b, x), mul(n, y)))
            denom = dot(pt_t, plane)
            if abs(denom) > 1e-6:
                q = sub(q, mul(pt_t, dot(sub(q, p), plane) / denom))
            ring.append(q)
        rings.append(ring)
    m = Mesh()
    k = len(prof)
    for j in range(nrings - 1):
        a, c = rings[j], rings[j + 1]
        for i in range(k):
            i2 = (i + 1) % k
            mat = edge_mats[i] if edge_mats and edge_mats[i] else mats
            m.poly([a[i], c[i], c[i2], a[i2]], mat)
    if caps and not closed:
        cm = cap_mats or (mats, mats)
        for (tri) in fill(prof):
            m.poly([_on(rings[0], prof, q) for q in tri], cm[0])
            m.poly([_on(rings[-1], prof, q) for q in reversed(tri)], cm[1])
    return m


def _on(ring, prof, q):
    return ring[prof.index(q)]


def bevel_box(sx, sy, sz, bevel=0.05, mats="metal", center=(0.0, 0.0, 0.0)):
    """A box with every edge cut at 45 degrees. mats: a material or a dict
    with top, bottom, side and bevel."""
    if isinstance(mats, str):
        mats = {"default": mats}
    get = lambda k: mats.get(k, mats.get("side", mats.get("default", "metal")))  # noqa: E731
    b = max(0.0, min(bevel, sx / 2 - 1e-4, sy / 2 - 1e-4, sz / 2 - 1e-4))
    cx, cy, cz = center
    hx, hy, hz = sx / 2, sy / 2, sz / 2

    def ring(y, inset):
        out = rounded_rect(2 * hx - 2 * inset, 2 * hz - 2 * inset, b - inset, 1, chamfer=True) if b - inset > 1e-6 \
            else rect(2 * hx - 2 * inset, 2 * hz - 2 * inset)
        if len(out) == 4:  # keep 8 points so rings can be joined
            out = [out[0], out[1], out[1], out[2], out[2], out[3], out[3], out[0]]
            out = out[1:] + out[:1]
        return [(cx + x, cy + y, cz + z) for x, z in out]

    if b <= 1e-6:
        from .mesh import box
        return box(sx, sy, sz, {"top": get("top"), "bottom": get("bottom"), "default": get("side")}, center)
    rings = [ring(-hy, b), ring(-hy + b, 0.0), ring(hy - b, 0.0), ring(hy, b)]
    m = Mesh()
    mats_band = [get("bevel"), get("side"), get("bevel")]
    for j in range(3):
        a, c = rings[j], rings[j + 1]
        for i in range(8):
            i2 = (i + 1) % 8
            pts = [a[i], c[i], c[i2], a[i2]]
            # rounded_rect runs counter-clockwise in (x, z): seen from above that is
            # clockwise, so this winding faces outwards
            m.poly(pts, mats_band[j])
    m.poly(rings[0], get("bottom"))
    m.poly(list(reversed(rings[3])), get("top"))
    return m


def place(mesh, matrix):
    """A copy of mesh transformed by matrix."""
    return Mesh().merge(mesh, matrix)
