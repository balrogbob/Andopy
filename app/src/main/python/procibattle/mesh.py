"""Low-poly mesh building blocks, model hierarchy and exporters (OBJ, GLB).

Standard library only. Conventions:
  * 1 unit = 1 metre, +Y is up, models face +Z, and -X is the model's right.
  * Triangles wind counter-clockwise seen from outside (front faces), as glTF expects.
  * Shading is flat: every triangle has its own normal (the low-poly RTS look).
  * Each triangle stores a material name (a slot of the model's atlas layout,
    model.meta["atlas"], default "rts") and UVs local to that material's tile;
    the exporters map them into the shared atlas.
"""

import json
import math
import struct
import threading
from array import array

from . import atlas

# --------------------------------------------------------------------------- vectors


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def length(a):
    return math.sqrt(dot(a, a))


def normalize(a):
    n = length(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-12 else (0.0, 0.0, 0.0)


def centroid(points):
    n = float(len(points))
    return (sum(p[0] for p in points) / n, sum(p[1] for p in points) / n, sum(p[2] for p in points) / n)


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


# --------------------------------------------------------------------------- matrices
# 4x4 row-major nested lists; points are column vectors: p' = M p.

IDENTITY = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]


def matmul(a, b):
    # unrolled: a hot loop (every part of every pose, every frame); the same products, summed in the same
    # order, as [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
    b0, b1, b2, b3 = b[0], b[1], b[2], b[3]
    out = []
    for i in range(4):
        r = a[i]
        x, y, z, w = r[0], r[1], r[2], r[3]
        out.append([0 + x * b0[0] + y * b1[0] + z * b2[0] + w * b3[0],
                    0 + x * b0[1] + y * b1[1] + z * b2[1] + w * b3[1],
                    0 + x * b0[2] + y * b1[2] + z * b2[2] + w * b3[2],
                    0 + x * b0[3] + y * b1[3] + z * b2[3] + w * b3[3]])
    return out


def compose(*matrices):
    """compose(A, B, C) = A @ B @ C: C is applied first."""
    out = IDENTITY
    for m in matrices:
        out = matmul(out, m)
    return out


def translate(x, y=0.0, z=0.0):
    if isinstance(x, (tuple, list)):
        x, y, z = x
    return [[1.0, 0.0, 0.0, x], [0.0, 1.0, 0.0, y], [0.0, 0.0, 1.0, z], [0.0, 0.0, 0.0, 1.0]]


def scale(x, y=None, z=None):
    y = x if y is None else y
    z = x if z is None else z
    return [[x, 0.0, 0.0, 0.0], [0.0, y, 0.0, 0.0], [0.0, 0.0, z, 0.0], [0.0, 0.0, 0.0, 1.0]]


def rot_x(a):
    """Positive angles turn +Y towards +Z (pitch a +Z-pointing barrel up with a negative angle)."""
    c, s = math.cos(a), math.sin(a)
    return [[1.0, 0.0, 0.0, 0.0], [0.0, c, -s, 0.0], [0.0, s, c, 0.0], [0.0, 0.0, 0.0, 1.0]]


def rot_y(a):
    """Positive angles turn +Z towards +X (a left turn, seen from above)."""
    c, s = math.cos(a), math.sin(a)
    return [[c, 0.0, s, 0.0], [0.0, 1.0, 0.0, 0.0], [-s, 0.0, c, 0.0], [0.0, 0.0, 0.0, 1.0]]


def rot_z(a):
    """Positive angles turn +X towards +Y."""
    c, s = math.cos(a), math.sin(a)
    return [[c, -s, 0.0, 0.0], [s, c, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]


def euler(rx=0.0, ry=0.0, rz=0.0):
    """Rotation about X, then Y, then Z (matrix Rz @ Ry @ Rx)."""
    if isinstance(rx, (tuple, list)):
        rx, ry, rz = rx
    return compose(rot_z(rz), rot_y(ry), rot_x(rx))


def apply(m, p):
    return (m[0][0] * p[0] + m[0][1] * p[1] + m[0][2] * p[2] + m[0][3],
            m[1][0] * p[0] + m[1][1] * p[1] + m[1][2] * p[2] + m[1][3],
            m[2][0] * p[0] + m[2][1] * p[1] + m[2][2] * p[2] + m[2][3])


def _det3(m):
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def euler_to_quat(rx, ry, rz):
    """Quaternion (x, y, z, w) for euler(rx, ry, rz)."""
    def q(axis, a):
        s = math.sin(a / 2.0)
        return (math.cos(a / 2.0), axis[0] * s, axis[1] * s, axis[2] * s)

    def qmul(a, b):
        aw, ax, ay, az = a
        bw, bx, by, bz = b
        return (aw * bw - ax * bx - ay * by - az * bz,
                aw * bx + ax * bw + ay * bz - az * by,
                aw * by - ax * bz + ay * bw + az * bx,
                aw * bz + ax * by - ay * bx + az * bw)

    w, x, y, z = qmul(qmul(q((0, 0, 1), rz), q((0, 1, 0), ry)), q((1, 0, 0), rx))
    return (x, y, z, w)


# --------------------------------------------------------------------------- mesh

def _newell(points):
    nx = ny = nz = 0.0
    for i, a in enumerate(points):
        b = points[(i + 1) % len(points)]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    return (nx, ny, nz)


def planar_uv(points, normal):
    """Project a face into its material tile, keeping its aspect ratio.

    Horizontal faces use world X/Z; other faces keep "down" pointing down the
    tile, so stripes and planks line up between neighbouring faces.
    """
    if abs(normal[1]) > 0.7:
        u_axis, v_axis = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
    else:
        u_axis = normalize(cross((0.0, 1.0, 0.0), normal))
        v_axis = normalize(cross(normal, u_axis))
        if v_axis[1] > 0:
            v_axis = mul(v_axis, -1.0)
    us = [dot(p, u_axis) for p in points]
    vs = [dot(p, v_axis) for p in points]
    u0, v0 = min(us), min(vs)
    w, h = max(us) - u0, max(vs) - v0
    extent = max(w, h, 1e-9)
    du, dv = (1.0 - w / extent) / 2.0, (1.0 - h / extent) / 2.0  # centre in the tile
    return [((u - u0) / extent + du, (v - v0) / extent + dv) for u, v in zip(us, vs)]


class _Cells(threading.local):
    """The stack of texel-density cell sizes (see uv_density), one for each thread: models may be built on several."""

    def __init__(self):
        self.stack = []


_UV = _Cells()


class uv_density:
    """Inside `with uv_density(cell):` faces built without explicit UVs get the
    texture at a fixed scale (one tile per `cell` metres, anchored to world
    coordinates where the face fits in one cell) instead of one tile stretched
    over the whole face. Hard-surface parts use it so a bolt and a hull plate
    show panel lines at the same size."""

    def __init__(self, cell):
        self.cell = cell

    def __enter__(self):
        _UV.stack.append(self.cell)
        return self

    def __exit__(self, *exc):
        _UV.stack.pop()
        return False


def density_uv(points, normal, cell):
    """UVs at one tile per `cell` metres (see uv_density)."""
    if abs(normal[1]) > 0.7:
        u_axis, v_axis = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
    else:
        u_axis = normalize(cross((0.0, 1.0, 0.0), normal))
        v_axis = normalize(cross(normal, u_axis))
        if v_axis[1] > 0:
            v_axis = mul(v_axis, -1.0)
    us = [dot(p, u_axis) / cell for p in points]
    vs = [dot(p, v_axis) / cell for p in points]
    lo_u, lo_v = min(us), min(vs)
    span = max(max(us) - lo_u, max(vs) - lo_v)
    if span > 1.0:  # bigger than a cell: fit it, keeping the aspect
        return [((u - lo_u) / span, (v - lo_v) / span) for u, v in zip(us, vs)]
    fu, fv = math.floor(lo_u + 1e-9), math.floor(lo_v + 1e-9)
    if max(us) - fu > 1.0 + 1e-9:
        fu = lo_u
    if max(vs) - fv > 1.0 + 1e-9:
        fv = lo_v
    return [(min(max(u - fu, 0.0), 1.0), min(max(v - fv, 0.0), 1.0)) for u, v in zip(us, vs)]


class Mesh:
    """A bag of flat-shaded triangles: (p0, p1, p2, uv0, uv1, uv2, material)."""

    def __init__(self):
        self.tris = []

    def __len__(self):
        return len(self.tris)

    def poly(self, points, material, outward=None, uvs=None):
        """Add a convex polygon. If `outward` (a point inside the solid) is
        given, the polygon is flipped if needed so its front faces away from it."""
        points = [tuple(float(c) for c in p) for p in points]
        n = _newell(points)
        if length(n) < 1e-10:
            return self
        if outward is not None and dot(n, sub(centroid(points), outward)) < 0:
            points.reverse()
            if uvs is not None:
                uvs = list(reversed(uvs))
            n = mul(n, -1.0)
        if uvs is None:
            uvs = density_uv(points, normalize(n), _UV.stack[-1]) if _UV.stack else planar_uv(points, normalize(n))
        for i in range(1, len(points) - 1):
            a, b, c = points[0], points[i], points[i + 1]
            if length(cross(sub(b, a), sub(c, a))) > 1e-10:
                self.tris.append((a, b, c, uvs[0], uvs[i], uvs[i + 1], material))
        return self

    def merge(self, other, matrix=None):
        if matrix is None:
            self.tris.extend(other.tris)
            return self
        flip = _det3(matrix) < 0
        for a, b, c, ua, ub, uc, m in other.tris:
            a, b, c = apply(matrix, a), apply(matrix, b), apply(matrix, c)
            if flip:
                self.tris.append((a, c, b, ua, uc, ub, m))
            else:
                self.tris.append((a, b, c, ua, ub, uc, m))
        return self

    def transformed(self, *matrices):
        return Mesh().merge(self, compose(*matrices))

    def mirrored_x(self):
        return self.transformed(scale(-1.0, 1.0, 1.0))

    def bounds(self):
        if not self.tris:
            return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
        pts = [p for t in self.tris for p in t[:3]]
        return (tuple(min(p[i] for p in pts) for i in range(3)),
                tuple(max(p[i] for p in pts) for i in range(3)))


def _face_material(mats, normal, default_key="side"):
    """mats is a material name, or a dict keyed by top/bottom/front/back/left/right/side."""
    if isinstance(mats, str):
        return mats
    nx, ny, nz = normal
    ax = max(abs(nx), abs(ny), abs(nz))
    if ax == abs(ny):
        key = "top" if ny > 0 else "bottom"
    elif ax == abs(nz):
        key = "front" if nz > 0 else "back"
    else:
        key = "left" if nx > 0 else "right"
    return mats.get(key, mats.get(default_key, mats.get("default", "paint")))


def _add_faces(mesh, faces, mats, inside):
    for face in faces:
        n = _newell(face)
        if dot(n, sub(centroid(face), inside)) < 0:
            n = mul(n, -1.0)
        mesh.poly(face, _face_material(mats, normalize(n)), outward=inside)
    return mesh


# --------------------------------------------------------------------------- primitives

def hexa(corners, mats="paint"):
    """Solid from 8 corners: 4 bottom then 4 top, each in order around the face."""
    b, t = corners[:4], corners[4:]
    faces = [list(b), list(t)] + [[b[i], b[(i + 1) % 4], t[(i + 1) % 4], t[i]] for i in range(4)]
    return _add_faces(Mesh(), faces, mats, centroid(corners))


def box(sx, sy, sz, mats="paint", center=(0.0, 0.0, 0.0), top=(1.0, 1.0), shift=(0.0, 0.0)):
    """Box of size sx*sy*sz around `center`. `top` scales the top face (x, z)
    for a tapered box and `shift` slides the top face (x, z) for a sloped one."""
    cx, cy, cz = center
    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    tx, tz = hx * top[0], hz * top[1]
    bottom = [(cx - hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz - hz),
              (cx + hx, cy - hy, cz + hz), (cx - hx, cy - hy, cz + hz)]
    sx_, sz_ = cx + shift[0], cz + shift[1]
    upper = [(sx_ - tx, cy + hy, sz_ - tz), (sx_ + tx, cy + hy, sz_ - tz),
             (sx_ + tx, cy + hy, sz_ + tz), (sx_ - tx, cy + hy, sz_ + tz)]
    return hexa(bottom + upper, mats)


def extrude(profile_zy, width, mats="paint", x_center=0.0):
    """Prism from a convex side profile [(z, y), ...], extruded along X."""
    hw = width / 2.0
    left = [(x_center + hw, y, z) for z, y in profile_zy]
    right = [(x_center - hw, y, z) for z, y in profile_zy]
    n = len(profile_zy)
    faces = [left, right] + [[left[i], left[(i + 1) % n], right[(i + 1) % n], right[i]] for i in range(n)]
    return _add_faces(Mesh(), faces, mats, centroid(left + right))


def loft(rings, mats="paint", caps=(True, True), cap_mats=None, edge_mats=None, seg_mats=None):
    """Skin a list of rings (equal-length lists of 3D points).

    edge_mats[i] sets the material of ring edge i along the whole loft;
    seg_mats[j] sets the material of the whole segment between ring j and j+1;
    cap_mats = (start, end) materials of the end caps.
    """
    m = Mesh()
    n = len(rings[0])
    centres = [centroid(r) for r in rings]
    for j in range(len(rings) - 1):
        a, b = rings[j], rings[j + 1]
        inside = lerp(centres[j], centres[j + 1], 0.5)
        for i in range(n):
            i2 = (i + 1) % n
            mat = mats
            if seg_mats is not None and seg_mats[j] is not None:
                mat = seg_mats[j]
            if edge_mats is not None and edge_mats[i] is not None:
                mat = edge_mats[i]
            m.poly([a[i], a[i2], b[i2], b[i]], mat, outward=inside)
    cap_mats = cap_mats or (mats, mats)
    if caps[0]:
        m.poly(rings[0], cap_mats[0], outward=centres[1])
    if caps[1]:
        m.poly(rings[-1], cap_mats[1], outward=centres[-2])
    return m


def ring(center, rx, ry, sides=8, axis="z", phase=None):
    """Ellipse of `sides` points around `center`, perpendicular to `axis`.
    rx, ry are the radii along the two other axes (x/y for z, x/z for y, z/y for x)."""
    phase = math.pi / sides if phase is None else phase
    cx, cy, cz = center
    pts = []
    for i in range(sides):
        a = phase + 2.0 * math.pi * i / sides
        c, s = math.cos(a) * rx, math.sin(a) * ry
        if axis == "z":
            pts.append((cx + c, cy + s, cz))
        elif axis == "y":
            pts.append((cx + c, cy, cz + s))
        else:
            pts.append((cx, cy + s, cz + c))
    return pts


def cylinder(r0, r1, length_, mats="metal", sides=8, axis="y", center=(0.0, 0.0, 0.0), cap_mats=None):
    """Cylinder or cone of radii r0 (start) and r1 (end) centred on `center`.
    Along "y" it runs bottom to top, along "z" back to front, along "x" right to left."""
    h = length_ / 2.0
    cx, cy, cz = center
    if axis == "y":
        a, b = (cx, cy - h, cz), (cx, cy + h, cz)
    elif axis == "z":
        a, b = (cx, cy, cz - h), (cx, cy, cz + h)
    else:
        a, b = (cx - h, cy, cz), (cx + h, cy, cz)
    r0 = max(r0, 1e-4)
    r1 = max(r1, 1e-4)
    rings = [ring(a, r0, r0, sides, axis), ring(b, r1, r1, sides, axis)]
    return loft(rings, mats, cap_mats=cap_mats or (mats, mats))


def sphere(radius, mats="paint", lat=6, lon=8, center=(0.0, 0.0, 0.0), stretch=(1.0, 1.0, 1.0),
           hemisphere=False):
    """Low-poly UV sphere (or the top half of one, with a flat base)."""
    cx, cy, cz = center
    sx, sy, sz = stretch
    top = math.pi / 2.0
    bottom = 0.0 if hemisphere else -math.pi / 2.0
    rings = []
    for i in range(lat + 1):
        phi = bottom + (top - bottom) * i / lat
        y = math.sin(phi) * radius * sy
        r = math.cos(phi) * radius
        rings.append([(cx + math.cos(t) * r * sx, cy + y, cz + math.sin(t) * r * sz)
                      for t in (2.0 * math.pi * k / lon for k in range(lon))])
    m = Mesh()
    c = (cx, cy, cz)
    for j in range(lat):
        for k in range(lon):
            k2 = (k + 1) % lon
            m.poly([rings[j][k], rings[j][k2], rings[j + 1][k2], rings[j + 1][k]], mats, outward=c)
    if hemisphere:
        m.poly(rings[0], mats, outward=add(c, (0.0, radius, 0.0)))
    return m


def panel(center, u, v, material, thickness=0.0):
    """Flat quad (a decal) spanning center +/- u +/- v, facing cross(u, v).
    Give it a thickness to turn it into a thin slab instead."""
    n = normalize(cross(u, v))
    corners = [add(add(center, mul(u, su)), mul(v, sv)) for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    if thickness <= 0:
        return Mesh().poly(corners, material, outward=sub(center, n))
    back = [sub(p, mul(n, thickness)) for p in corners]
    return hexa(back + corners, material)


def wing(root_chord, tip_chord, span, sweep=0.0, thickness=0.12, mats="paint", tip_mat=None,
         decal=None, decal_at=0.7):
    """Tapered, swept wing along +X from the root at x=0, leading edge at z=0.

    The airfoil is a flat-topped hexagon of constant thickness, so a decal can
    sit on its flat upper surface: decal="insignia" puts one at `decal_at` of
    the span. Rotate/mirror the result for dihedral, fins and the other side.
    """
    def section(x, chord, z_le):
        t = thickness / 2.0
        return [(x, 0.0, z_le), (x, t, z_le - 0.2 * chord), (x, t, z_le - 0.7 * chord),
                (x, 0.0, z_le - chord), (x, -t, z_le - 0.7 * chord), (x, -t, z_le - 0.2 * chord)]

    m = loft([section(0.0, root_chord, 0.0), section(span, tip_chord, -sweep)], mats,
             cap_mats=(mats, tip_mat or mats))
    if decal:
        s = decal_at
        chord = root_chord + (tip_chord - root_chord) * s
        z_le = -sweep * s
        size = min(0.22 * chord, 0.2 * span)
        c = (span * s, thickness / 2.0 + 0.01, z_le - 0.45 * chord)
        m.merge(panel(c, (0.0, 0.0, -size), (size, 0.0, 0.0), decal))  # faces up
    return m


# --------------------------------------------------------------------------- polygons and tiled faces
# Shapes given as 2D outlines on the ground (x, z), which may be concave, and
# faces whose texture repeats every `cell` metres (anchored to world x/z or to
# the start of a wall), so paving slabs, road texture and window bays keep the
# same size on every piece and line up across pieces.

def _area2(pts):
    return sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
               for i in range(len(pts)))


def triangulate(pts):
    """Ear-clipping triangulation of a simple polygon [(x, y), ...] (either
    winding). Returns index triples in the polygon's own winding."""
    n = len(pts)
    if n < 3:
        return []
    idx = list(range(n))
    ccw = _area2(pts) > 0

    def convex(a, b, c):
        cr = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return cr > 1e-12 if ccw else cr < -1e-12

    def inside(p, a, b, c):
        d1 = (p[0] - b[0]) * (a[1] - b[1]) - (a[0] - b[0]) * (p[1] - b[1])
        d2 = (p[0] - c[0]) * (b[1] - c[1]) - (b[0] - c[0]) * (p[1] - c[1])
        d3 = (p[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (p[1] - a[1])
        neg = d1 < -1e-12 or d2 < -1e-12 or d3 < -1e-12
        pos = d1 > 1e-12 or d2 > 1e-12 or d3 > 1e-12
        return not (neg and pos)

    out = []
    guard = 0
    while len(idx) > 3 and guard < 10 * n * n:
        guard += 1
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if not convex(a, b, c):
                continue
            if any(inside(pts[j], a, b, c) for j in idx if j not in (i0, i1, i2)
                   and pts[j] not in (a, b, c)):
                continue
            out.append((i0, i1, i2))
            idx.pop(k)
            break
        else:  # no ear (degenerate input): fall back to a fan of what is left
            break
    for k in range(1, len(idx) - 1):
        out.append((idx[0], idx[k], idx[k + 1]))
    return out


def _clip(poly, axis, value, keep_greater):
    """Clip a convex polygon of 2D points against the line point[axis] = value."""
    out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        ina = (a[axis] >= value) if keep_greater else (a[axis] <= value)
        inb = (b[axis] >= value) if keep_greater else (b[axis] <= value)
        if ina:
            out.append(a)
        if ina != inb:
            t = (value - a[axis]) / (b[axis] - a[axis])
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def _cells(poly2d, cell_u, cell_v, origin=(0.0, 0.0)):
    """Split a convex 2D polygon by a grid; yields (piece, (cu, cv)) where (cu, cv) is
    the grid cell's lower corner."""
    us = [p[0] for p in poly2d]
    vs = [p[1] for p in poly2d]
    i0 = math.floor((min(us) - origin[0]) / cell_u + 1e-9)
    i1 = math.ceil((max(us) - origin[0]) / cell_u - 1e-9)
    j0 = math.floor((min(vs) - origin[1]) / cell_v + 1e-9)
    j1 = math.ceil((max(vs) - origin[1]) / cell_v - 1e-9)
    for i in range(i0, max(i1, i0 + 1)):
        cu = origin[0] + i * cell_u
        col = _clip(_clip(poly2d, 0, cu, True), 0, cu + cell_u, False)
        if len(col) < 3:
            continue
        for j in range(j0, max(j1, j0 + 1)):
            cv = origin[1] + j * cell_v
            piece = _clip(_clip(col, 1, cv, True), 1, cv + cell_v, False)
            if len(piece) >= 3 and abs(_area2(piece)) > 1e-9:
                yield piece, (cu, cv)


def flat_poly(points_xz, y, material, cell=None, up=True, mesh=None):
    """A horizontal polygon (concave is fine) at height y, facing up (or down).

    cell: None maps the whole face into the material tile (like poly); a number
    (metres) repeats the tile every `cell` metres of world x/z."""
    m = mesh if mesh is not None else Mesh()
    pts = [(float(x), float(z)) for x, z in points_xz]
    below = -1.0 if up else 1.0
    for i0, i1, i2 in triangulate(pts):
        tri = [pts[i0], pts[i1], pts[i2]]
        pieces = _cells(tri, cell, cell) if cell else [(tri, None)]
        for piece, corner in pieces:
            p3 = [(x, y, z) for x, z in piece]
            c = centroid(p3)
            uvs = None if corner is None else [((x - corner[0]) / cell, (z - corner[1]) / cell) for x, z in piece]
            m.poly(p3, material, outward=(c[0], c[1] + below, c[2]), uvs=uvs)
    return m


def wall(a_xz, b_xz, y0, y1, material, cell=None, outside=None, fit=False, mesh=None, v_origin=None):
    """A vertical rectangle from a to b (ground points) between heights y0 and y1.

    outside: a point (x, z) on the side the wall should face (default: the
    side to the right of a -> b when x points right and z points up the page).
    cell: (width, height) or a number in metres: the tile repeats from `a` along
    the wall and from v_origin (default y0) upwards. fit=True stretches the
    width so a whole number of cells fits (window bays end at the corners)."""
    m = mesh if mesh is not None else Mesh()
    ax, az = a_xz
    bx, bz = b_xz
    length_ = math.hypot(bx - ax, bz - az)
    if length_ < 1e-9 or y1 - y0 < 1e-9:
        return m
    dx, dz = (bx - ax) / length_, (bz - az) / length_
    if outside is None:
        nx, nz = dz, -dx
    else:
        nx, nz = dz, -dx
        mx, mz = (ax + bx) / 2, (az + bz) / 2
        if (outside[0] - mx) * nx + (outside[1] - mz) * nz < 0:
            nx, nz = -nx, -nz
    inner = ((ax + bx) / 2 - nx, (y0 + y1) / 2, (az + bz) / 2 - nz)
    if cell is None:
        quad = [(ax, y0, az), (bx, y0, bz), (bx, y1, bz), (ax, y1, az)]
        return m.poly(quad, material, outward=inner)
    cw, ch = (cell, cell) if isinstance(cell, (int, float)) else cell
    if fit:
        cw = length_ / max(1, round(length_ / cw))
    vo = y0 if v_origin is None else v_origin
    rect = [(0.0, y0), (length_, y0), (length_, y1), (0.0, y1)]
    for piece, (cu, cv) in _cells(rect, cw, ch, (0.0, vo)):
        p3 = [(ax + dx * s, y, az + dz * s) for s, y in piece]
        uvs = [((s - cu) / cw, 1.0 - (y - cv) / ch) for s, y in piece]
        m.poly(p3, material, outward=inner, uvs=uvs)
    return m


def prism(points_xz, y0, y1, mats="concrete", cell=None, top_cell=None, bottom=False, fit=False, mesh=None):
    """Extrude a ground outline (concave is fine) from y0 to y1.

    mats: a material, or a dict with "top", "side" and "bottom". cell: repeat
    size of the side texture (number or (w, h)); top_cell: of the top face."""
    m = mesh if mesh is not None else Mesh()
    if isinstance(mats, str):
        mats = {"top": mats, "side": mats, "bottom": mats}
    pts = [(float(x), float(z)) for x, z in points_xz]
    flat_poly(pts, y1, mats.get("top", mats.get("side")), top_cell, True, m)
    if bottom:
        flat_poly(pts, y0, mats.get("bottom", mats.get("side")), top_cell, False, m)
    ccw = _area2(pts) > 0
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        dx, dz = b[0] - a[0], b[1] - a[1]
        # the outward side of edge a->b: right of it for a ccw outline (x right, z up the page)
        out = (a[0] + dx / 2 + (dz if ccw else -dz), a[1] + dz / 2 + (-dx if ccw else dx))
        wall(a, b, y0, y1, mats.get("side"), cell, outside=out, fit=fit, mesh=m)
    return m


def arc(cx, cz, r, a0, a1, segments=6):
    """Points along a circular arc in the ground plane (angles in radians, 0 = +x, pi/2 = +z)."""
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / segments), cz + r * math.sin(a0 + (a1 - a0) * i / segments))
            for i in range(segments + 1)]


# --------------------------------------------------------------------------- models

class Part:
    def __init__(self, name, mesh=None, offset=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), parent=None):
        self.name = name
        self.mesh = mesh if mesh is not None else Mesh()
        self.offset = tuple(offset)
        self.rot = tuple(rot)
        self.parent = parent

    def local_matrix(self):
        return compose(translate(self.offset), euler(self.rot))


class Model:
    """A hierarchy of named parts. Each part's mesh is in its own space, around
    its pivot; `offset` places the pivot in the parent's space and `rot` turns
    the part about it (so a turret can traverse and a barrel can elevate)."""

    def __init__(self, name, meta=None):
        self.name = name
        self.parts = {}
        self.meta = dict(meta or {})

    def add(self, name, mesh=None, offset=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), parent=None):
        if name in self.parts:
            raise ValueError(f"duplicate part {name!r}")
        if parent is not None and parent not in self.parts:
            raise ValueError(f"unknown parent {parent!r}")
        part = Part(name, mesh, offset, rot, parent)
        self.parts[name] = part
        return part

    def world_matrix(self, name):
        part = self.parts[name]
        m = part.local_matrix()
        while part.parent is not None:
            part = self.parts[part.parent]
            m = matmul(part.local_matrix(), m)
        return m

    def world_mesh(self):
        out = Mesh()
        for name, part in self.parts.items():
            out.merge(part.mesh, self.world_matrix(name))
        return out

    def drop_duplicates(self):
        """Remove triangles that repeat one already in the same part (the same
        corners, facing the same way): two copies of a face flicker against
        each other. Returns how many went."""
        gone = 0
        for part in self.parts.values():
            seen, keep = set(), []
            tris = part.mesh.tris
            try:
                import numpy
                corners = numpy.round(numpy.array([t[:3] for t in tris], dtype=float), 5).tolist() if tris else []
            except ImportError:
                corners = [[[round(c, 5) for c in p] for p in t[:3]] for t in tris]
            for t, q in zip(tris, corners):
                k = [tuple(p) for p in q]
                i = k.index(min(k))
                key = tuple(k[i:] + k[:i])
                if key in seen:
                    gone += 1
                    continue
                seen.add(key)
                keep.append(t)
            if gone:
                part.mesh.tris = keep
        return gone

    def triangle_count(self):
        return sum(len(p.mesh) for p in self.parts.values())

    def to_arrays(self, scheme="woodland", team="blue"):
        """Flat, world-space vertex lists for engines that take raw buffers
        (ursina's Mesh, moderngl, pyglet...). Three vertices per triangle."""
        lay = atlas.layout(self)
        colours = atlas.slot_colours(scheme, team, lay)
        positions, normals, uvs, colors = [], [], [], []
        for a, b, c, ua, ub, uc, mat in self.world_mesh().tris:
            n = normalize(cross(sub(b, a), sub(c, a)))
            col = tuple(x / 255.0 for x in colours[mat]) + (1.0,)
            for p, uv in ((a, ua), (b, ub), (c, uc)):
                positions.append(p)
                normals.append(n)
                uvs.append(lay.to_atlas(mat, *uv))
                colors.append(col)
        return {"positions": positions, "normals": normals, "uvs": uvs, "colors": colors}


# --------------------------------------------------------------------------- exporters

def extra_gltf_nodes(model, first_index):
    """{node index: (parent part, node)} for the empty socket nodes."""
    from . import assembly
    out = {}
    for k, (part, name, pos, quat) in enumerate(assembly.socket_nodes(model)):
        if part in model.parts:
            out[first_index + k] = (part, {"name": name, "translation": list(pos), "rotation": list(quat)})
    return out


def split_emissive(tris, layout):
    """(lit, emissive, cutout) triangle lists, in the order of gltf_materials():
    emissive are the layout's unlit materials (glow strips, lamps, neon),
    cutout its see-through ones (chain-link, netting)."""
    lit, glow, cut = [], [], []
    for t in tris:
        (glow if t[6] in layout.unlit else cut if t[6] in layout.cutout else lit).append(t)
    return lit, glow, cut


def gltf_materials():
    """Material 0 is the lit atlas; material 1 shows the same atlas at full
    brightness through emissiveTexture, for the unlit tiles; material 2 cuts
    out the atlas's transparent pixels (alphaMode MASK), for the cutout tiles."""
    pbr = {"baseColorTexture": {"index": 0}, "metallicFactor": 0.0, "roughnessFactor": 0.85}
    return [{"name": "atlas", "pbrMetallicRoughness": dict(pbr)},
            {"name": "atlas_emissive", "pbrMetallicRoughness": dict(pbr),
             "emissiveTexture": {"index": 0}, "emissiveFactor": [1.0, 1.0, 1.0]},
            {"name": "atlas_cutout", "pbrMetallicRoughness": dict(pbr), "alphaMode": "MASK", "alphaCutoff": 0.5}]


def used_materials(doc):
    """Drop the materials after the last one a primitive uses."""
    used = [pr.get("material", 0) for m in doc["meshes"] for pr in m["primitives"]]
    doc["materials"] = doc["materials"][:max(used, default=0) + 1]
    return doc


def export_obj(model, path, texture="atlas.png", scheme="woodland", team="blue"):
    """Write model.obj + model.mtl. Each part is an `o` group placed in world
    space; vertices also carry colours (`v x y z r g b`) for untextured use.
    Pivots for animating parts are written to the .json from export_meta."""
    import os

    base = os.path.splitext(path)[0]
    mtl_name = os.path.basename(base) + ".mtl"
    lay = atlas.layout(model)
    colours = atlas.slot_colours(scheme, team, lay)
    lines = [f"# {model.name} - procibattle", f"mtllib {mtl_name}"]
    vi = 1
    used = set()
    for name, part in model.parts.items():
        if not part.mesh.tris:
            continue
        lines.append(f"o {name}")
        world = Mesh().merge(part.mesh, model.world_matrix(name))
        for mtl, tris in zip(("atlas", "atlas_emissive", "atlas_cutout"), split_emissive(world.tris, lay)):
            if tris:
                used.add(mtl)
                lines.append(f"usemtl {mtl}")
            for a, b, c, ua, ub, uc, mat in tris:
                n = normalize(cross(sub(b, a), sub(c, a)))
                r, g, bl = (x / 255.0 for x in colours[mat])
                for p in (a, b, c):
                    lines.append(f"v {p[0]:.5f} {p[1]:.5f} {p[2]:.5f} {r:.3f} {g:.3f} {bl:.3f}")
                for uv in (ua, ub, uc):
                    u, v = lay.to_atlas(mat, *uv)
                    lines.append(f"vt {u:.5f} {1.0 - v:.5f}")
                lines.append(f"vn {n[0]:.4f} {n[1]:.4f} {n[2]:.4f}")
                vn = (vi + 2) // 3
                lines.append(f"f {vi}/{vi}/{vn} {vi + 1}/{vi + 1}/{vn} {vi + 2}/{vi + 2}/{vn}")
                vi += 3
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(base + ".mtl", "w") as f:
        f.write("newmtl atlas\nKa 1 1 1\nKd 1 1 1\nKs 0 0 0\nd 1\nillum 1\n"
                f"map_Kd {texture}\n")
        if "atlas_emissive" in used:  # lamps, neon and glow strips light themselves
            f.write("\nnewmtl atlas_emissive\nKa 1 1 1\nKd 1 1 1\nKs 0 0 0\nKe 1 1 1\nd 1\nillum 1\n"
                    f"map_Kd {texture}\nmap_Ke {texture}\n")
        if "atlas_cutout" in used:  # chain-link and netting: the atlas's alpha cuts holes
            f.write("\nnewmtl atlas_cutout\nKa 1 1 1\nKd 1 1 1\nKs 0 0 0\nd 1\nillum 1\n"
                    f"map_Kd {texture}\nmap_d -imfchan m {texture}\n")


def export_meta(model, path):
    """JSON sidecar: part hierarchy, pivots (world space) and model metadata."""
    parts = []
    for name, part in model.parts.items():
        m = model.world_matrix(name)
        lo, hi = part.mesh.bounds()
        parts.append({
            "name": name, "parent": part.parent,
            "offset": [round(x, 4) for x in part.offset],
            "rotation_euler_xyz": [round(x, 4) for x in part.rot],
            "pivot_world": [round(m[i][3], 4) for i in range(3)],
            "local_bounds": [[round(x, 4) for x in lo], [round(x, 4) for x in hi]],
            "triangles": len(part.mesh),
        })
    from . import assembly

    lo, hi = model.world_mesh().bounds()
    data = {"name": model.name, "meta": model.meta, "units": "metres, +Y up, facing +Z",
            "bounds": [[round(x, 4) for x in lo], [round(x, 4) for x in hi]],
            "triangles": model.triangle_count(), "parts": parts, "colliders": assembly.colliders(model)}
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def export_glb(model, path, texture_png=None, texture_uri="atlas.png"):
    """Write a binary glTF with one node per part (keeping the hierarchy, so
    turrets, propellers and limbs can be animated). `texture_png` (bytes) embeds
    the atlas; without it the file points at `texture_uri` next to it."""
    blob = bytearray()
    views, accessors, meshes, nodes = [], [], [], []

    def push(data, target=None):
        while len(blob) % 4:
            blob.append(0)
        view = {"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)}
        if target:
            view["target"] = target
        blob.extend(data)
        views.append(view)
        return len(views) - 1

    lay = atlas.layout(model)
    index = {name: i for i, name in enumerate(model.parts)}
    extra_nodes = extra_gltf_nodes(model, len(index))
    shared = {}
    for name, part in model.parts.items():
        node = {"name": name}
        if any(part.offset):
            node["translation"] = list(part.offset)
        if any(part.rot):
            node["rotation"] = list(euler_to_quat(*part.rot))
        children = [index[n] for n, p in model.parts.items() if p.parent == name]
        children += [i for i, (parent, _) in extra_nodes.items() if parent == name]
        if children:
            node["children"] = children
        if id(part.mesh) in shared:  # placed again: reuse the mesh written before
            node["mesh"] = shared[id(part.mesh)]
            nodes.append(node)
            continue
        prims = []
        for k, tris in enumerate(split_emissive(part.mesh.tris, lay)):
            if not tris:
                continue
            pos, nor, tex = array("f"), array("f"), array("f")
            for a, b, c, ua, ub, uc, mat in tris:
                n = normalize(cross(sub(b, a), sub(c, a)))
                for p, uv in ((a, ua), (b, ub), (c, uc)):
                    pos.extend(p)
                    nor.extend(n)
                    tex.extend(lay.to_atlas(mat, *uv))
            count = len(pos) // 3
            lo = [min(pos[i::3]) for i in range(3)]
            hi = [max(pos[i::3]) for i in range(3)]
            attrs = {}
            for key, arr_, kind, extra in (("POSITION", pos, "VEC3", {"min": lo, "max": hi}),
                                           ("NORMAL", nor, "VEC3", {}), ("TEXCOORD_0", tex, "VEC2", {})):
                v = push(arr_.tobytes(), 34962)
                acc = {"bufferView": v, "componentType": 5126, "count": count, "type": kind}
                acc.update(extra)
                accessors.append(acc)
                attrs[key] = len(accessors) - 1
            prims.append({"attributes": attrs, "material": k, "mode": 4})
        if prims:
            meshes.append({"name": name, "primitives": prims})
            node["mesh"] = len(meshes) - 1
            shared[id(part.mesh)] = node["mesh"]
        nodes.append(node)
    nodes.extend(node for _, (_, node) in sorted(extra_nodes.items()))

    if texture_png is not None:
        image = {"bufferView": push(bytes(texture_png)), "mimeType": "image/png"}
    else:
        image = {"uri": texture_uri}
    while len(blob) % 4:
        blob.append(0)

    gltf = {
        "asset": {"version": "2.0", "generator": "procibattle"},
        "scene": 0,
        "scenes": [{"name": model.name, "nodes": [index[n] for n, p in model.parts.items() if p.parent is None],
                    "extras": model.meta}],
        "nodes": nodes, "meshes": meshes,
        "materials": gltf_materials(),
        "textures": [{"sampler": 0, "source": 0}],
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
        "images": [image],
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": views, "accessors": accessors,
    }
    used_materials(gltf)
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(blob)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<I4s", len(js), b"JSON") + js)
        f.write(struct.pack("<I4s", len(blob), b"BIN\x00") + bytes(blob))
