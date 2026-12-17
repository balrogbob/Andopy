"""Shared builders for the forest and desert kits (atlas layout "wilds"):
tapered trunks and limbs, lumpy foliage blobs, conifer tiers, rocks, grass
tufts, flat water, and the season and sway plumbing the trees share.
Standard library only.
"""

import math

from ..mesh import Mesh, flat_poly, loft, normalize, sphere, translate
from ..props import displace
from . import houses as H

LAYOUT = "wilds"
TAU = 2 * math.pi
SEASONS = ["summer", "autumn", "winter", "spring"]


def rng_for(*key):
    return H.rng_for(*key)


def model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def one(name, mesh_, kind, **meta):
    return H.one(name, mesh_, kind, LAYOUT, **meta)


def _basis(d):
    """Two unit vectors at right angles to direction d (and to each other)."""
    up = (0.0, 1.0, 0.0) if abs(d[1]) < 0.9 else (1.0, 0.0, 0.0)
    u = normalize((d[1] * up[2] - d[2] * up[1], d[2] * up[0] - d[0] * up[2], d[0] * up[1] - d[1] * up[0]))
    v = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])
    return u, v


def limb(points, radii, mat="bark", sides=6, caps=True, cap_mat=None):
    """A tapered tube through points (a trunk, a branch, a cactus arm): the
    ring at each point sits square to the path there, radius radii[i]."""
    rings = []
    n = len(points)
    for i, p in enumerate(points):
        a = points[max(i - 1, 0)]
        b = points[min(i + 1, n - 1)]
        d = normalize((b[0] - a[0], b[1] - a[1], b[2] - a[2]))
        u, v = _basis(d)
        r = max(radii[i], 1e-3)
        rings.append([(p[0] + r * (math.cos(t) * u[0] + math.sin(t) * v[0]),
                       p[1] + r * (math.cos(t) * u[1] + math.sin(t) * v[1]),
                       p[2] + r * (math.cos(t) * u[2] + math.sin(t) * v[2]))
                      for t in (TAU * k / sides for k in range(sides))])
    return loft(rings, mat, caps=(caps, caps), cap_mats=(cap_mat or mat, cap_mat or mat))


def bent(base, top, bend, segs=4):
    """Points from base to top bowed sideways by `bend` (x, z) at the middle."""
    out = []
    for i in range(segs + 1):
        t = i / segs
        s = math.sin(t * math.pi)
        out.append((base[0] + (top[0] - base[0]) * t + bend[0] * s, base[1] + (top[1] - base[1]) * t,
                    base[2] + (top[2] - base[2]) * t + bend[1] * s))
    return out


def trunk(h, r0, r1, rng, mat="bark", lean=0.15, segs=4, sides=7, flare=0.0):
    """A vertical trunk with a slight lean and an optional flared foot;
    returns (mesh, top point)."""
    a = rng.uniform(0, TAU)
    lx, lz = math.cos(a) * lean * h, math.sin(a) * lean * h
    pts, radii = [], []
    if flare:
        pts.append((0.0, -0.05, 0.0))
        radii.append(r0 * (1 + flare))
    for i in range(segs + 1):
        t = i / segs
        pts.append((lx * t * t, h * t, lz * t * t))
        radii.append(r0 + (r1 - r0) * t)
    return limb(pts, radii, mat, sides), pts[-1]


def blob(c, r, mat, rng, stretch=(1.0, 0.85, 1.0), lumps=0.18, lat=4, lon=7):
    """A lumpy ball of foliage (or a rock) centred at c."""
    return displace(sphere(r, mat, lat, lon, c, stretch), rng, r * lumps)


def rock(rng, size, mat="rock", flat=0.7, lumps=0.2, sink=0.03, lat=4, lon=7, c=(0.0, 0.0)):
    """A lumpy rock seated on the ground at (x, z) = c, its foot `sink` metres down."""
    m = sphere(size, mat, lat, lon, (c[0], 0.0, c[1]),
               (rng.uniform(0.8, 1.2), flat * rng.uniform(0.85, 1.15), rng.uniform(0.8, 1.2)))
    m = displace(m, rng, size * lumps)
    lo, _ = m.bounds()
    return m.transformed(translate(0.0, -lo[1] - sink, 0.0))


def cone(r, h, y, mat, sides=8, c=(0.0, 0.0), droop=0.0, rng=None, cap=None):
    """A conifer tier: an open cone, its rim drooping `droop` below y, closed
    underneath with `cap` (default: the same material)."""
    rim = [(c[0] + r * math.cos(t) * (1 + (rng.uniform(-0.12, 0.12) if rng else 0.0)), y - droop,
            c[1] + r * math.sin(t) * (1 + (rng.uniform(-0.12, 0.12) if rng else 0.0)))
           for t in (TAU * k / sides + 0.3 for k in range(sides))]
    tip = (c[0], y + h, c[1])
    m = Mesh()
    for k in range(sides):
        a, b = rim[k], rim[(k + 1) % sides]
        m.poly([a, tip, b], mat, outward=(c[0], y, c[1]))
    m.poly(list(rim), cap or mat, outward=(c[0], y + h, c[1]))
    return m


def blade(base, h, w, lean, a, mat):
    """One tapered three-sided blade (grass, reed, agave leaf) from base,
    leaning `lean` (radians) towards heading a."""
    tip = (base[0] + math.cos(a) * math.sin(lean) * h, base[1] + math.cos(lean) * h,
           base[2] + math.sin(a) * math.sin(lean) * h)
    pts = []
    for k in range(3):
        t = a + TAU * k / 3 + math.pi / 2
        pts.append((base[0] + math.cos(t) * w, base[1], base[2] + math.sin(t) * w))
    m = Mesh()
    for k in range(3):
        m.poly([pts[k], pts[(k + 1) % 3], tip], mat, outward=base)
    return m


def tuft(rng, n, h, spread, mat, w=0.03, lean=0.35, c=(0.0, 0.0)):
    """A clump of n blades."""
    m = Mesh()
    for _ in range(n):
        r, a = spread * math.sqrt(rng.random()), rng.uniform(0, TAU)
        m.merge(blade((c[0] + r * math.cos(a), 0.0, c[1] + r * math.sin(a)), h * rng.uniform(0.6, 1.1), w,
                      rng.uniform(0.1, lean), rng.uniform(0, TAU), mat))
    return m


def water(m, outline, y, mat="water"):
    """A flat water surface (outline in x, z)."""
    flat_poly(outline, y, mat, cell=2.0, mesh=m)


def oval(rx, rz, sides=12, rng=None, wobble=0.12, c=(0.0, 0.0)):
    """An outline in x, z: an ellipse, wobbly when given an rng."""
    out = []
    for k in range(sides):
        t = TAU * k / sides
        f = 1 + (rng.uniform(-wobble, wobble) if rng else 0.0)
        out.append((c[0] + rx * f * math.cos(t), c[1] + rz * f * math.sin(t)))
    return out


def snowcap(c, r, y, h=0.2, sides=7):
    """A thin dome of snow."""
    return sphere(r, "snow", 2, sides, (c[0], y, c[1]), (1.0, h / max(r, 1e-3), 1.0), hemisphere=True)


def sway(m, crown, pivot, amount=0.035):
    """Put the crown mesh on its own part pivoting at `pivot` and let the wind
    rock it in the "sway" clip."""
    m.add("crown", crown.transformed(translate(-pivot[0], -pivot[1], -pivot[2])), offset=tuple(pivot), parent="body")
    H.joint(m, "crown", "x", -amount, amount)


def ground_tile(m, mat, top=0.05, cell=2.0):
    """The 8 x 8 m tile base the kits' ground pieces stand on."""
    H.walls(m, -4.0, -4.0, 4.0, 4.0, 0.0, top, "dirt", 1.0)
    flat_poly([(-4, -4), (4, -4), (4, 4), (-4, 4)], top, mat, cell=cell, mesh=m)



def strip(path, widths, mat, side=None, m=None):
    """A double-sided ribbon along path (a frond, a leaf, a palm leaf); its
    width at point i is widths[i], spread along `side` (default: level and
    square to the path)."""
    m = m if m is not None else Mesh()
    edges = []
    n = len(path)
    for i, p in enumerate(path):
        a, b = path[max(i - 1, 0)], path[min(i + 1, n - 1)]
        d = normalize((b[0] - a[0], b[1] - a[1], b[2] - a[2]))
        s = side
        if s is None:
            s = normalize((-d[2], 0.0, d[0])) if abs(d[1]) < 0.99 else (1.0, 0.0, 0.0)
        w = widths[i] / 2
        edges.append(((p[0] - s[0] * w, p[1] - s[1] * w, p[2] - s[2] * w),
                      (p[0] + s[0] * w, p[1] + s[1] * w, p[2] + s[2] * w)))
    for i in range(n - 1):
        (a0, a1), (b0, b1) = edges[i], edges[i + 1]
        quad = [a0, a1, b1, b0] if widths[i + 1] > 1e-4 else [a0, a1, b0]
        m.poly(quad, mat)
        m.poly(list(reversed(quad)), mat)
    return m


def arc(base, heading, length, rise, droop, segs=5):
    """Points of an arching frond: out along heading, up by rise, then down by droop at the tip."""
    out = []
    for i in range(segs + 1):
        t = i / segs
        out.append((base[0] + math.cos(heading) * length * t,
                    base[1] + rise * math.sin(t * math.pi * 0.6) - droop * t * t,
                    base[2] + math.sin(heading) * length * t))
    return out


def seat(m, sink=0.03):
    """Lift or drop a mesh so its lowest point is `sink` below the ground."""
    lo, _ = m.bounds()
    return m.transformed(translate(0.0, -lo[1] - sink, 0.0))


def heightfield(w, d, nx, nz, height, mat, m=None):
    """A grid surface w x d centred on the origin, y = height(x, z): make
    height fall to 0 at the edges and it sits on the ground with no sides.
    Its texture is laid on once from above across the whole field, so
    patterns such as wind ripples run on unbroken over the triangles."""
    m = m if m is not None else Mesh()
    pts = [[(-w / 2 + w * i / nx, 0.0, -d / 2 + d * j / nz) for j in range(nz + 1)] for i in range(nx + 1)]
    pts = [[(x, height(x, z), z) for x, _, z in row] for row in pts]
    for i in range(nx):
        for j in range(nz):
            a, b, c, e = pts[i][j], pts[i + 1][j], pts[i + 1][j + 1], pts[i][j + 1]
            for tri in ((a, e, c), (a, c, b)):
                if max(p[1] for p in tri) > 1e-4:
                    uvs = [(p[0] / w + 0.5, p[2] / d + 0.5) for p in tri]
                    m.poly(list(tri), mat, outward=(tri[0][0], -10.0, tri[0][2]), uvs=uvs)
    return m


def fire(m, y, size):
    """Three licking flame blobs."""
    for k in range(3):
        a = TAU * k / 3
        off = size * 0.4 if k else 0.0
        m.merge(sphere(size * (0.6 if k else 1.0), "fire", 3, 6, (math.cos(a) * off, y, math.sin(a) * off),
                       (0.7, 1.8, 0.7), hemisphere=True))
