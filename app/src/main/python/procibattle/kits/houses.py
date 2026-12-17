"""Shared building pieces for the suburbs, town, western and medieval kits
(a helper module, not a kit): tiled planes, walls, roofs, windows, doors,
porches, chimneys, false fronts and timber framing. Standard library only.

Every surface tiles its material in cells (metres), so a texture keeps one
scale however big the face is; roofs run the tile's v down the slope, walls
run it down the wall. Roofs are closed solids (good for voxels and shadows).
"""

import math
import random

from .. import assembly as asm
from .. import shapes as S
from ..mesh import Mesh, Model, _cells, box, cross, cylinder, matmul, normalize, rot_x, rot_y, rot_z, sub, translate, wall
from .kitbash import strut


def plane(m, origin, u_dir, v_dir, poly2d, mat, cell, inside=None, v_origin=0.0):
    """A flat polygon given in (s, t) metres on the plane origin + s*u_dir + t*v_dir
    (u_dir, v_dir unit vectors, t "up" the face), tiled every `cell`
    ((cw, ch) or one number); faces away from `inside` (a 3D point) if given."""
    cw, ch = (cell, cell) if isinstance(cell, (int, float)) else cell
    if inside is None:
        n = cross(u_dir, v_dir)
        c = [sum(p[k] for p in poly2d) / len(poly2d) for k in range(2)]
        mid = tuple(origin[i] + u_dir[i] * c[0] + v_dir[i] * c[1] for i in range(3))
        inside = tuple(mid[i] - n[i] for i in range(3))
    for piece, (cu, cv) in _cells(list(poly2d), cw, ch, (0.0, v_origin)):
        pts = [tuple(origin[i] + u_dir[i] * s + v_dir[i] * t for i in range(3)) for s, t in piece]
        uvs = [((s - cu) / cw, 1.0 - (t - cv) / ch) for s, t in piece]
        m.poly(pts, mat, outward=inside, uvs=uvs)
    return m


def walls(m, x0, z0, x1, z1, y0, y1, mat, cell=2.0, sides="fblr", v_origin=None):
    """Walls round the rectangle x0..x1, z0..z1 (front is +z, back -z, left -x, right +x)."""
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    seg = {"f": ((x0, z1), (x1, z1)), "r": ((x1, z1), (x1, z0)), "b": ((x1, z0), (x0, z0)), "l": ((x0, z0), (x0, z1))}
    for k in sides:
        a, b = seg[k]
        out = ((a[0] + b[0]) / 2 * 2 - cx, (a[1] + b[1]) / 2 * 2 - cz)
        wall(a, b, y0, y1, mat, cell=cell, outside=out, mesh=m, v_origin=v_origin)
    return m


def floor_slab(m, x0, z0, x1, z1, y0, y1, mat="concrete", top=None, cell=2.0):
    """A plinth or floor: sides in `mat`, top in `top` (default mat)."""
    walls(m, x0, z0, x1, z1, y0, y1, mat, cell)
    plane(m, (x0, y1, z1), (1.0, 0.0, 0.0), (0.0, 0.0, -1.0), [(0, 0), (x1 - x0, 0), (x1 - x0, z1 - z0), (0, z1 - z0)],
          top or mat, cell, inside=((x0 + x1) / 2, y1 - 1.0, (z0 + z1) / 2))
    return m


# --------------------------------------------------------------------------- roofs

def _profile_roof(m, profile, length, axis, centre, roof_mat, end_mat, trim, roof_cell, end_cell, under="planks"):
    """Extrude a roof cross-section (s across, y up; counter-clockwise) along
    `axis` ("x" or "z") for `length` metres through `centre` (x, z). Edges that
    rise or fall are roof, flat bottoms soffit, vertical edges fascia; the ends
    are capped in `end_mat`."""
    cx, cz = centre
    if axis == "x":
        along, across = (1.0, 0.0, 0.0), (0.0, 0.0, -1.0)
    else:
        along, across = (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)

    def p3(s, y, l):
        return (cx + along[0] * l + across[0] * s, y, cz + along[2] * l + across[2] * s)

    inside = (cx, sum(y for _, y in profile) / len(profile), cz)
    half = length / 2
    n = len(profile)
    for i in range(n):
        (s0, y0), (s1, y1) = profile[i], profile[(i + 1) % n]
        a, b = p3(s0, y0, -half), p3(s1, y1, -half)
        edge = sub(b, a)
        run = math.hypot(edge[0], edge[2])
        if abs(y1 - y0) < 1e-6:
            mat, cell = under, roof_cell
        elif run < 1e-6:
            # short vertical edges are fascia; a tall one (a shed roof's back) is wall
            mat, cell = (trim, 1.0) if abs(y1 - y0) < 0.5 else (end_mat, end_cell)
        else:
            mat, cell = roof_mat, roof_cell
        if mat == roof_mat:
            # u along the ridge, v down the slope: t measured from the lower end
            lo, hi = (a, b) if y0 < y1 else (b, a)
            up = normalize(sub(hi, lo))
            span = math.dist(lo, hi)
            plane(m, lo, along, up, [(0, 0), (length, 0), (length, span), (0, span)], mat, cell, inside=inside)
        else:
            d = normalize(edge)
            span = math.dist(a, b)
            plane(m, a, along, d, [(0, 0), (length, 0), (length, span), (0, span)], mat, cell, inside=inside)
    for sign in (-1, 1):  # the two ends
        o = p3(0.0, 0.0, sign * half)
        poly = [(s, y) for s, y in profile]
        cap_in = tuple(o[i] - along[i] * sign for i in range(3))
        plane(m, o, across, (0.0, 1.0, 0.0), poly, end_mat, end_cell, inside=(cap_in[0], inside[1], cap_in[2]))
    return m


def gable_roof(m, x0, z0, x1, z1, y, rise, roof_mat, end_mat, ridge="x", overhang=0.35, rake=0.2, thick=0.15,
               trim="white_paint", roof_cell=2.0, end_cell=2.0, under="planks"):
    """A pitched roof over the rectangle, eaves at height y, ridge `rise` above them."""
    if ridge == "x":
        half_w, length, centre = (z1 - z0) / 2 + overhang, (x1 - x0) + 2 * rake, ((x0 + x1) / 2, (z0 + z1) / 2)
    else:
        half_w, length, centre = (x1 - x0) / 2 + overhang, (z1 - z0) + 2 * rake, ((x0 + x1) / 2, (z0 + z1) / 2)
    slope = rise / (half_w - overhang)
    drop = overhang * slope
    prof = [(-half_w, y - drop - thick), (-half_w, y - drop), (0.0, y + rise), (half_w, y - drop),
            (half_w, y - drop - thick)]
    if ridge == "x":
        prof = [(-s, yy) for s, yy in prof][::-1]
    return _profile_roof(m, prof, length, ridge, centre, roof_mat, end_mat, trim, roof_cell, end_cell, under)


def shed_roof(m, x0, z0, x1, z1, y, rise, roof_mat, end_mat, overhang=0.3, thick=0.15, trim="white_paint",
              roof_cell=2.0, end_cell=2.0, under="planks"):
    """A single slope rising from the front (+z) to the back, `rise` higher."""
    half_w = (z1 - z0) / 2 + overhang
    slope = rise / (z1 - z0)
    lo, hi = y - overhang * slope, y + rise + overhang * slope
    # solid down to the eave line, so the walls below meet it all round
    prof = [(-half_w, lo - thick), (-half_w, lo), (half_w, hi), (half_w, lo - thick)]
    prof = [(-s, yy) for s, yy in prof][::-1]
    return _profile_roof(m, prof, (x1 - x0) + 2 * overhang, "x", ((x0 + x1) / 2, (z0 + z1) / 2), roof_mat, end_mat,
                         trim, roof_cell, end_cell, under)


def gambrel_roof(m, x0, z0, x1, z1, y, rise, roof_mat, end_mat, overhang=0.3, thick=0.15, trim="white_paint",
                 roof_cell=2.0, end_cell=2.0, under="planks"):
    """A barn roof: steep lower slopes, shallow upper ones, ridge along x."""
    hw = (z1 - z0) / 2
    knee = (hw * 0.55, y + rise * 0.65)
    prof = [(-hw - overhang, y - overhang - thick), (-hw - overhang, y - overhang), (-knee[0], knee[1]),
            (0.0, y + rise), (knee[0], knee[1]), (hw + overhang, y - overhang), (hw + overhang, y - overhang - thick)]
    prof = [(-s, yy) for s, yy in prof][::-1]
    return _profile_roof(m, prof, (x1 - x0) + 0.4, "x", ((x0 + x1) / 2, (z0 + z1) / 2), roof_mat, end_mat, trim,
                         roof_cell, end_cell, under)


def hip_roof(m, x0, z0, x1, z1, y, rise, roof_mat, overhang=0.35, thick=0.15, trim="white_paint", roof_cell=2.0,
             under="planks"):
    """Four slopes up to a ridge along the longer side (a pyramid on a square)."""
    ex0, ez0, ex1, ez1 = x0 - overhang, z0 - overhang, x1 + overhang, z1 + overhang
    w, d = ex1 - ex0, ez1 - ez0
    slope = rise / (min(x1 - x0, z1 - z0) / 2)
    yb = y - overhang * slope
    r = min(w, d) / 2
    top = yb + r * slope
    cx, cz = (ex0 + ex1) / 2, (ez0 + ez1) / 2
    if w >= d:
        ra, rb = (ex0 + r, top, cz), (ex1 - r, top, cz)
    else:
        ra, rb = (cx, top, ez0 + r), (cx, top, ez1 - r)
    corners = [(ex0, yb, ez1), (ex1, yb, ez1), (ex1, yb, ez0), (ex0, yb, ez0)]   # front-left, ccw seen from above
    inside = (cx, yb, cz)
    # each slope: an eave edge and the ridge point(s) above it
    if w >= d:
        faces = [(corners[0], corners[1], [rb, ra]), (corners[1], corners[2], [rb]),
                 (corners[2], corners[3], [ra, rb]), (corners[3], corners[0], [ra])]
    else:
        faces = [(corners[0], corners[1], [rb]), (corners[1], corners[2], [rb, ra]),
                 (corners[2], corners[3], [ra]), (corners[3], corners[0], [ra, rb])]
    for a, b, tops in faces:
        u = normalize(sub(b, a))
        mid_top = tops[0] if len(tops) == 1 else tuple((tops[0][i] + tops[1][i]) / 2 for i in range(3))
        # v: from the eave straight up the slope, perpendicular to it
        foot = tuple(a[i] + u[i] * sum((mid_top[k] - a[k]) * u[k] for k in range(3)) for i in range(3))
        v = normalize(sub(mid_top, foot))
        pts = [a, b] + ([tops[0]] if len(tops) == 1 else tops)
        poly = [(sum((p[k] - a[k]) * u[k] for k in range(3)), sum((p[k] - a[k]) * v[k] for k in range(3)))
                for p in pts]
        plane(m, a, u, v, poly, roof_mat, roof_cell, inside=inside)
    # fascia and soffit
    fy = yb - thick
    for i in range(4):
        a, b = corners[i], corners[(i + 1) % 4]
        wall((a[0], a[2]), (b[0], b[2]), fy, yb, trim, cell=1.0, outside=(2 * (a[0] + b[0]) / 2 - cx,
                                                                         2 * (a[2] + b[2]) / 2 - cz), mesh=m)
    plane(m, (ex0, fy, ez0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), [(0, 0), (w, 0), (w, d), (0, d)], under, roof_cell,
          inside=(cx, fy + 1.0, cz))
    return m


def flat_roof(m, x0, z0, x1, z1, y, mat="roof_tar", parapet=0.4, wall_mat="brick", cap="concrete", cell=2.0):
    """A flat roof behind a low parapet."""
    t = 0.2
    plane(m, (x0, y, z1), (1.0, 0.0, 0.0), (0.0, 0.0, -1.0), [(0, 0), (x1 - x0, 0), (x1 - x0, z1 - z0), (0, z1 - z0)],
          mat, cell, inside=((x0 + x1) / 2, y - 1.0, (z0 + z1) / 2))
    if parapet > 0:
        walls(m, x0, z0, x1, z1, y, y + parapet, wall_mat, cell)
        for xa, za, xb, zb in ((x0, z0, x1, z0 + t), (x0, z1 - t, x1, z1), (x0, z0 + t, x0 + t, z1 - t),
                               (x1 - t, z0 + t, x1, z1 - t)):
            m.merge(box(xb - xa, 0.06, zb - za, cap, center=((xa + xb) / 2, y + parapet + 0.03, (za + zb) / 2)))
    return m


# --------------------------------------------------------------------------- openings and trim

def _frame(n):
    """(right, normal) unit vectors for a wall facing n = (nx, nz)."""
    nx, nz = n
    return (nz, 0.0, -nx), (nx, 0.0, nz)


def decal(m, centre, n, w, h, mat, uv=(0.0, 0.0, 1.0, 1.0), proud=0.02):
    """A w x h picture on a wall facing n = (nx, nz), centred at `centre`."""
    r, nn = _frame(n)
    c = tuple(centre[i] + nn[i] * proud for i in range(3))
    hw, hh = w / 2, h / 2
    pts = [tuple(c[i] - r[i] * hw for i in range(3)), tuple(c[i] + r[i] * hw for i in range(3))]
    quad = [(pts[0][0], c[1] - hh, pts[0][2]), (pts[1][0], c[1] - hh, pts[1][2]), (pts[1][0], c[1] + hh, pts[1][2]),
            (pts[0][0], c[1] + hh, pts[0][2])]
    u0, v0, u1, v1 = uv
    behind = tuple(c[i] - nn[i] for i in range(3))
    m.poly(quad, mat, outward=behind, uvs=[(u0, v1), (u1, v1), (u1, v0), (u0, v0)])
    return m


def _strip(m, a, b, n, depth, width, mat):
    """A trim board from a to b (3D, on the wall face) standing `depth` proud, `width` wide."""
    r, nn = _frame(n)
    mid = tuple((a[i] + b[i]) / 2 + nn[i] * depth / 2 for i in range(3))
    length = math.dist(a, b)
    vertical = abs(a[1] - b[1]) > abs(a[0] - b[0]) + abs(a[2] - b[2])
    sx = width if vertical else length
    sy = length if vertical else width
    piece = box(sx, sy, depth, mat, center=(0.0, 0.0, 0.0))
    m.merge(piece, matmul(translate(*mid), rot_y(math.atan2(n[0], n[1]))))
    return m


def window(m, centre, n, w, h, mat="house_window", trim="white_paint", shutters=None, sill=True, frame=0.08,
           uv=(0.0, 0.0, 1.0, 1.0)):
    """A window picture with a trim frame, an optional sill and shutters either side."""
    decal(m, centre, n, w, h, mat, uv)
    r, nn = _frame(n)
    x, y, z = centre
    hw, hh = w / 2 + frame / 2, h / 2 + frame / 2
    if trim:
        for (ax, ay), (bx, by) in (((-hw, -hh), (hw, -hh)), ((-hw, hh), (hw, hh)), ((-hw, -hh), (-hw, hh)),
                                   ((hw, -hh), (hw, hh))):
            a = (x + r[0] * ax, y + ay, z + r[2] * ax)
            b = (x + r[0] * bx, y + by, z + r[2] * bx)
            _strip(m, a, b, n, 0.05, frame, trim)
    if sill:
        sc = (x + nn[0] * 0.06, y - hh - 0.03, z + nn[2] * 0.06)
        m.merge(box(w + 2 * frame + 0.1, 0.06, 0.14, trim or "stone"), matmul(translate(*sc), rot_y(math.atan2(n[0], n[1]))))
    if shutters:
        for side in (-1, 1):
            off = side * (w / 2 + frame + w * 0.27)
            decal(m, (x + r[0] * off, y, z + r[2] * off), n, w * 0.5, h + frame, shutters, proud=0.03)
    return m


def door(m, centre_floor, n, w, h, mat="front_door", trim="white_paint", frame=0.1, uv=(0.0, 0.0, 1.0, 1.0)):
    """A door standing on centre_floor (its bottom middle) with a trim frame."""
    x, y, z = centre_floor
    decal(m, (x, y + h / 2, z), n, w, h, mat, uv)
    if trim:
        r, _ = _frame(n)
        hw = w / 2 + frame / 2
        for ax, bx, ay, by in ((-hw, -hw, 0.0, h + frame), (hw, hw, 0.0, h + frame), (-hw, hw, h + frame / 2,
                                                                                       h + frame / 2)):
            _strip(m, (x + r[0] * ax, y + ay, z + r[2] * ax), (x + r[0] * bx, y + by, z + r[2] * bx), n, 0.05, frame,
                   trim)
    return m


def chimney(m, x, z, y0, y1, w=0.7, d=0.6, mat="brick", cap="concrete"):
    m.merge(box(w, y1 - y0, d, mat, center=(x, (y0 + y1) / 2, z)))
    m.merge(box(w + 0.12, 0.12, d + 0.12, cap, center=(x, y1 + 0.06, z)))
    m.merge(box(w * 0.5, 0.06, d * 0.5, "gunmetal", center=(x, y1 + 0.14, z)))
    return m


def posts(m, xs, z, y0, y1, r=0.07, mat="white_paint", square=True):
    for x in xs:
        if square:
            m.merge(box(2 * r, y1 - y0, 2 * r, mat, center=(x, (y0 + y1) / 2, z)))
        else:
            m.merge(cylinder(r, r, y1 - y0, mat, 8, "y", (x, (y0 + y1) / 2, z)))
    return m


def railing(m, x0, x1, z, y, h=0.9, mat="white_paint", spacing=0.12, along="x"):
    """A rail with balusters from x0 to x1 (or z0 to z1 when along="z", with z the fixed x)."""
    length = x1 - x0
    count = max(1, int(length / spacing))
    for k in range(count + 1):
        s = x0 + length * k / count
        c = (s, y + h / 2, z) if along == "x" else (z, y + h / 2, s)
        m.merge(box(0.04, h, 0.04, mat, center=c))
    rc = ((x0 + x1) / 2, y + h, z) if along == "x" else (z, y + h, (x0 + x1) / 2)
    m.merge(box(length if along == "x" else 0.08, 0.06, 0.08 if along == "x" else length, mat, center=rc))
    return m


def porch(m, x0, x1, z_wall, depth, y_floor, height, roof_mat, floor_mat="planks", post_mat="white_paint",
          rail=True, steps=True, roof="shed", trim="white_paint"):
    """A front porch on the +z wall: deck, posts, an optional rail and a roof."""
    z1 = z_wall + depth
    floor_slab(m, x0, z_wall, x1, z1, 0.0, y_floor, "concrete" if floor_mat != "planks" else "planks", floor_mat)
    xs = [x0 + 0.12, x1 - 0.12]
    span = x1 - x0
    extra = max(0, int(span / 2.5) - 1)
    xs += [x0 + span * (k + 1) / (extra + 1) for k in range(extra)]
    posts(m, sorted(xs), z1 - 0.12, y_floor, y_floor + height, mat=post_mat)
    if rail:
        mid = (x0 + x1) / 2
        railing(m, x0 + 0.12, mid - 0.7, z1 - 0.12, y_floor, 0.8, post_mat)
        railing(m, mid + 0.7, x1 - 0.12, z1 - 0.12, y_floor, 0.8, post_mat)
    if steps and y_floor > 0.12:
        count = max(1, round(y_floor / 0.18))
        for k in range(count):
            hgt = y_floor * (count - k) / count
            m.merge(box(1.4, hgt, 0.3, floor_mat if floor_mat != "planks" else "planks",
                        center=((x0 + x1) / 2, hgt / 2, z1 + 0.15 + 0.3 * k)))
    yr = y_floor + height
    if roof == "shed":
        shed_roof(m, x0, z_wall, x1, z1, yr, 0.35, roof_mat, trim, overhang=0.2, trim=trim)  # up to the wall
    return m


def false_front(m, x0, x1, z, y0, y1, mat, cell=2.0, cap="dark_wood", stepped=True):
    """The tall square face an old west store puts on its street side."""
    wall((x0, z), (x1, z), y0, y1, mat, cell=cell, outside=((x0 + x1) / 2, z + 1.0), mesh=m)
    wall((x1, z - 0.15), (x0, z - 0.15), y0, y1, mat, cell=cell, outside=((x0 + x1) / 2, z - 1.0), mesh=m)
    for x in (x0, x1):
        wall((x, z - 0.15), (x, z), y0, y1, mat, cell=cell, outside=(x + (1 if x == x1 else -1), z), mesh=m)
    m.merge(box(x1 - x0 + 0.2, 0.12, 0.35, cap, center=((x0 + x1) / 2, y1 + 0.06, z - 0.05)))
    if stepped:
        w = (x1 - x0) * 0.4
        m.merge(box(w, 0.5, 0.15, mat, center=((x0 + x1) / 2, y1 + 0.37, z - 0.075)))
        m.merge(box(w + 0.15, 0.08, 0.3, cap, center=((x0 + x1) / 2, y1 + 0.66, z - 0.05)))
    return m


def half_timber(m, x0, z0, x1, z1, y0, y1, mat="dark_wood", bay=1.2, braces=True, beam=0.16, sides="fblr"):
    """Timber framing on a wall's face: sill and head beams, studs every `bay`, corner braces."""
    seg = {"f": ((x0, z1), (x1, z1), (0.0, 1.0)), "b": ((x1, z0), (x0, z0), (0.0, -1.0)),
           "l": ((x0, z0), (x0, z1), (-1.0, 0.0)), "r": ((x1, z1), (x1, z0), (1.0, 0.0))}
    for k in sides:
        (ax, az), (bx, bz), n = seg[k]
        length = math.hypot(bx - ax, bz - az)
        count = max(1, round(length / bay))

        def at(s, y):
            return (ax + (bx - ax) * s / length, y, az + (bz - az) * s / length)

        for y in (y0 + beam / 2, y1 - beam / 2, (y0 + y1) / 2):
            _strip(m, at(0, y), at(length, y), n, 0.06, beam, mat)
        for i in range(count + 1):
            s = length * i / count
            _strip(m, at(s, y0), at(s, y1), n, 0.06, beam, mat)
        if braces and count >= 2:
            for s0, s1 in ((0.0, length / count), (length, length - length / count)):
                a, b = at(s0, y0 + beam), at(s1, (y0 + y1) / 2)
                _brace(m, a, b, n, beam, mat)
    return m


def _brace(m, a, b, n, beam, mat):
    """A diagonal timber from a to b on a wall facing n."""
    r, nn = _frame(n)
    mid = tuple((a[i] + b[i]) / 2 + nn[i] * 0.03 for i in range(3))
    run = (b[0] - a[0]) * r[0] + (b[2] - a[2]) * r[2]
    rise = b[1] - a[1]
    length = math.hypot(run, rise)
    piece = box(length, beam, 0.06, mat)
    tilt = math.atan2(rise, run)
    ang = math.atan2(n[0], n[1])
    m.merge(piece, matmul(matmul(translate(*mid), rot_y(ang)), rot_z(tilt)))
    return m

def awning(m, x0, x1, z, y, depth, drop, mat, valance=0.25):
    """A cloth awning on a +z wall: from (x, y, z) out to depth and down drop,
    seen from above and below, with a hanging valance along its front."""
    slope = math.hypot(depth, drop)
    up = (0.0, drop / slope, -depth / slope)
    lo = (x0, y - drop, z + depth)
    quad = [(0, 0), (x1 - x0, 0), (x1 - x0, slope), (0, slope)]
    plane(m, lo, (1.0, 0.0, 0.0), up, quad, mat, (1.0, slope), inside=((x0 + x1) / 2, y - drop - 1.0, z))
    plane(m, lo, (1.0, 0.0, 0.0), up, quad, mat, (1.0, slope), inside=((x0 + x1) / 2, y + 1.0, z + depth))
    if valance:
        sheet((x0, z + depth), (x1, z + depth), y - drop - valance, y - drop, mat, (1.0, valance), m)
    return m


def cover(length, r, y, flare=0.25, sides=8, mat="canvas"):
    """A wagon's cloth cover: a half-round tunnel along z, its ends flaring out."""
    m = Mesh()
    hl = length / 2
    for i in range(sides):
        a0, a1 = math.pi * i / sides, math.pi * (i + 1) / sides
        p = []
        for a, zl in ((a0, -1), (a1, -1), (a1, 1), (a0, 1)):
            lift = math.sin(a)
            p.append((r * math.cos(a), y + r * lift, zl * (hl + flare * lift)))
        m.poly(p, mat, outward=(0.0, y, 0.0))
        m.poly(p, mat, outward=(p[0][0] * 3, y + r * 3, 0.0))   # the inside, seen through the ends
    return m


def lattice_tower(h, w0, w1, mat, bays=4, leg=0.12, lace=0.05):
    """A square tapering tower of four legs from w0 wide at y = 0 to w1 at y = h,
    with a ring of bars and a cross brace on every face of every bay."""
    m = Mesh()

    def corner(i, y):
        w = (w0 + (w1 - w0) * y / h) / 2
        sx, sz = ((-1, -1), (1, -1), (1, 1), (-1, 1))[i]
        return (sx * w, y, sz * w)

    for i in range(4):
        m.merge(strut(corner(i, 0.0), corner(i, h), leg, mat))
    for k in range(bays + 1):
        y = h * k / bays
        for i in range(4):
            j = (i + 1) % 4
            m.merge(strut(corner(i, y), corner(j, y), lace, mat))
            if k < bays:
                y1 = h * (k + 1) / bays
                m.merge(strut(corner(i, y), corner(j, y1), lace * 0.7, mat))
                m.merge(strut(corner(j, y), corner(i, y1), lace * 0.7, mat))
    return m


def spire(m, x, z, y0, y1, w, mat, sides=4):
    """A pointed roof: a pyramid (sides=4) or cone w across from y0 up to a point at y1."""
    r = w / 2 / math.cos(math.pi / sides)
    m.merge(S.lathe([(r, 0.0), (0.0, y1 - y0)], sides, mat, center=(x, y0, z)))
    return m


# --------------------------------------------------------------------------- kit plumbing

class Rng(random.Random):
    def pick(self, seq):
        return seq[self.randrange(len(seq))]


def rng_for(*key):
    return Rng("-".join(str(k) for k in key))


def model(name, kind, layout, **meta):
    return Model(name, {"atlas": layout, "kind": kind, **meta})


def one(name, mesh_, kind, layout, **meta):
    m = model(name, kind, layout, **meta)
    m.add("body", mesh_)
    return m


def joint(m, part, axis, lo, hi, kind="rotate", spin=None):
    """A movable part for asm.pose / asm.joint_clips (axis "x", "y" or "z")."""
    j = {"part": part, "axis": axis, "type": kind, "range": [lo, hi]}
    if spin:
        j["spin"] = spin
    m.meta.setdefault("joints", []).append(j)


def idle(build):
    return {"idle": {"models": [build()], "fps": 1, "loop": True, "rigid": True}}


def drive_clips(build, step=math.pi / 6):
    """idle, and drive: every part in meta["wheels"] turns about its axle (x).
    step is the wheel's symmetry angle (30 degrees for 12 sides), so 4 frames loop."""
    clips = idle(build)
    frames = []
    for k in range(4):
        v = build()
        for w in v.meta["wheels"]:
            v.parts[w].rot = (k * step / 4, 0.0, 0.0)
        frames.append(v)
    clips["drive"] = {"models": frames, "fps": 12, "loop": True, "rigid": True}
    return clips


def sheet(a, b, y0, y1, mat, cell=1.0, m=None):
    """A thin vertical sheet from ground point a to b ((x, z)) seen from both sides."""
    m = m if m is not None else Mesh()
    dx, dz = b[0] - a[0], b[1] - a[1]
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    for sgn in (1, -1):
        wall(a, b, y0, y1, mat, cell=cell, outside=(mid[0] + sgn * dz, mid[1] - sgn * dx), mesh=m)
    return m


def run_sockets(m, length, part="body"):
    """end_a / end_b sockets so runs of fence or wall chain along +x."""
    asm.add_socket(m, "end_a", (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), part, 0.3)
    asm.add_socket(m, "end_b", (length, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), part, 0.3)


def wheel(r, w, tyre="tyre", hub="metal", spokes=0, rim=None):
    """A wheel with its axle along x through the origin. spokes > 0 makes a
    spoked wooden wheel (cart, wagon) instead of a tyre on a hub."""
    if not spokes:
        m = cylinder(r, r, w, tyre, 12, "x", (0.0, 0.0, 0.0), cap_mats=("rubber", "rubber"))
        for sx in (-1, 1):
            m.merge(cylinder(r * 0.55, r * 0.5, 0.03, hub, 8, "x", (sx * (w / 2 + 0.01), 0.0, 0.0)))
        return m
    m = S.lathe([(r * 0.86, -w / 2), (r, -w / 2), (r, w / 2), (r * 0.86, w / 2)], 16, rim or "iron", caps=False,
                follow=True).transformed(rot_z(math.pi / 2))
    m.merge(cylinder(r * 0.16, r * 0.16, w * 1.6, hub, 8, "x", (0.0, 0.0, 0.0)))
    for k in range(spokes):
        a = 2 * math.pi * k / spokes
        length = r * 0.78
        m.merge(box(w * 0.4, length, w * 0.4, hub, center=(0.0, length / 2 + r * 0.1, 0.0)),
                rot_x(a))
    return m
