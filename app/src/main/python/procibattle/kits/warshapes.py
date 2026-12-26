"""Shapes and clip helpers shared by the warfront kit's units and buildings (kits/warfront.py, warbases.py)."""

import math

from ..mesh import Mesh, Model, Part, box, compose, cylinder, euler, loft, sphere, sub, translate
from ..mesh import add, cross, dot, mul, normalize
from ..shapes import bevel_box

TAU = 2 * math.pi
LAYOUT = "front"


def model(name, kind, **meta):
    return Model(name, {"atlas": LAYOUT, "kind": kind, **meta})


def at(mesh, x=0.0, y=0.0, z=0.0, rx=0.0, ry=0.0, rz=0.0):
    return mesh.transformed(compose(translate(x, y, z), euler(rx, ry, rz)))


def both(mesh):
    """A mesh and its mirror image, left and right."""
    return Mesh().merge(mesh).merge(mesh.mirrored_x())


def join(*meshes):
    out = Mesh()
    for m in meshes:
        out.merge(m)
    return out


def bx(sx, sy, sz, mat, x=0.0, y=0.0, z=0.0, top=(1.0, 1.0), shift=(0.0, 0.0)):
    return box(sx, sy, sz, mat, center=(x, y, z), top=top, shift=shift)


def bev(sx, sy, sz, mat, x=0.0, y=0.0, z=0.0, b=0.04):
    return bevel_box(sx, sy, sz, b, mat, center=(x, y, z))


def cyl(r0, r1, n, mat, x=0.0, y=0.0, z=0.0, axis="y", sides=8, caps=None):
    return cylinder(r0, r1, n, mat, sides, axis, (x, y, z), cap_mats=caps)


def ball(r, mat, x=0.0, y=0.0, z=0.0, stretch=(1.0, 1.0, 1.0), lat=6, lon=8, half=False):
    return sphere(r, mat, lat, lon, (x, y, z), stretch, half)


def tube(path, radii, mat, sides=6, caps=(True, True), seg_mats=None, flat=1.0):
    """A bent, tapering limb through the points of path; flat squashes it across its bend."""
    path = [tuple(map(float, p)) for p in path]
    if not isinstance(radii, (list, tuple)):
        radii = [radii] * len(path)
    rings, side = [], None
    for i, p in enumerate(path):
        a, b = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
        t = normalize(sub(b, a))
        if side is None:
            up = (0.0, 1.0, 0.0) if abs(t[1]) < 0.9 else (0.0, 0.0, 1.0)
            side = normalize(cross(up, t))
        side = normalize(sub(side, mul(t, dot(side, t))))
        other = cross(t, side)
        r = max(radii[i], 1e-3)
        rings.append([
            add(p, add(mul(side,
                           math.cos(TAU * k / sides) * r * flat), mul(other,
                                                                      math.sin(TAU * k / sides) * r)))
            for k in range(sides)
        ])
    return loft(rings, mat, caps, seg_mats=seg_mats)


def hull(stations, mats, sides=8, seg_mats=None, phase=None):
    """A body along z from [(z, half width, half height, centre y), ...]."""
    from ..mesh import ring
    return loft([ring((0.0, y, z), rx, ry, sides, "z", phase) for z, rx, ry, y in stations], mats, seg_mats=seg_mats)


def shard(n, r, mat, sides=4, tail=0.35, twist=0.0, flat=1.0):
    """A long crystal, its point along +y and a shorter one below."""
    m = Mesh()
    pts = [(math.cos(twist + TAU * k / sides) * r, 0.0, math.sin(twist + TAU * k / sides) * r * flat)
           for k in range(sides)]
    c = (0.0, 0.0, 0.0)
    for k in range(sides):
        a, b = pts[k], pts[(k + 1) % sides]
        m.poly([a, b, (0.0, n, 0.0)], mat, outward=c)
        m.poly([a, b, (0.0, -n * tail, 0.0)], mat, outward=c)
    return m


def blade(pts, thick, mat, edge=None):
    """A flat blade in the (y, z) plane from its outline [(z, y), ...], thickest along the middle."""
    m = Mesh()
    cz, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    for k, a in enumerate(pts):
        b = pts[(k + 1) % len(pts)]
        for s in (1, -1):
            m.poly([(0.0, a[1], a[0]), (0.0, b[1], b[0]), (s * thick / 2, cy, cz)], edge or mat, outward=(-s, cy, cz))
    return m


def torus(r, tube_r, mat, sides=16, ring_sides=5, y=0.0):
    m = Mesh()
    pts = [[((r + tube_r * math.cos(TAU * j / ring_sides)) * math.cos(TAU * i / sides),
             y + tube_r * math.sin(TAU * j / ring_sides),
             (r + tube_r * math.cos(TAU * j / ring_sides)) * math.sin(TAU * i / sides)) for j in range(ring_sides)]
           for i in range(sides)]
    for i in range(sides):
        a, b = pts[i], pts[(i + 1) % sides]
        mid = (r * math.cos(TAU * (i + 0.5) / sides), y, r * math.sin(TAU * (i + 0.5) / sides))
        for j in range(ring_sides):
            j2 = (j + 1) % ring_sides
            m.poly([a[j], a[j2], b[j2], b[j]], mat, outward=mid)
    return m


def greeble(rng, w, d, y, mats, n=8, hi=0.14, lo=0.05, size=(0.12, 0.4)):
    """Small boxes over a roof w by d at height y."""
    m, put = Mesh(), []
    for _ in range(n * 3):
        if len(put) >= n:
            break
        sx, sz, sy = rng.uniform(*size), rng.uniform(*size), rng.uniform(lo, hi)
        x, z = rng.uniform(-w + sx, w - sx) / 2, rng.uniform(-d + sz, d - sz) / 2
        if any(abs(x - a) < (sx + c) / 2 + 0.03 and abs(z - b) < (sz + e) / 2 + 0.03 for a, b, c, e in put):
            continue
        put.append((x, z, sx, sz))
        m.merge(bx(sx, sy, sz, mats[len(put) % len(mats)], x, y + sy / 2, z, (0.86, 0.86)))
    return m


# --------------------------------------------------------------------------- moving


def posed(m, moves):
    """A copy of a model that shares its meshes, with parts moved: {part: (rx, ry, rz[, dx, dy, dz])}."""
    out = Model(m.name, m.meta)
    for name, p in m.parts.items():
        q = Part(name, p.mesh, p.offset, p.rot, p.parent)
        v = moves.get(name)
        if v:
            q.rot = tuple(a + b for a, b in zip(p.rot, v))
            if len(v) > 3:
                q.offset = tuple(a + b for a, b in zip(p.offset, v[3:]))
        out.parts[name] = q
    return out


def clips(m, table):
    """{name: clip} from {name: (frames, fps, loop, f)}, f(t) giving the moves at t from 0 to 1 (see posed)."""
    out = {}
    for name, (n, fps, loop, f) in table.items():
        at_ = [i / n if loop else (i / (n - 1) if n > 1 else 0.0) for i in range(n)]
        out[name] = {"models": [posed(m, f(t)) for t in at_], "fps": fps, "loop": loop, "rigid": True}
    return out


def wave(t, phase=0.0):
    return math.sin(TAU * (t + phase))


def ease(t):
    return t * t * (3 - 2 * t)
