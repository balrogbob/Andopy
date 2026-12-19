"""Natural caves: chambers, tunnels, galleries and shafts carved as a signed
distance field (negative in the air, positive in the rock) on a lattice,
and meshed with surface nets, so chambers and tunnels run into each other
without seams. Standard library only.

    f = caves.Field((-10, 0, -10), (10, 8, 10))
    f.carve(caves.chamber((0, 3, 0), (6, 4, 5), floor=0.0, seed=1))
    f.carve(caves.tube([(0, 0, 0), (0, 0, -10)], 1.8, open_ends=(False, True)))
    mesh = caves.surface(f, caves.styler("limestone", seed=1))

Faces turn into the air: seen from inside, the cave is closed; seen from
outside (with back faces culled) it is a cutaway of its floors and far
walls. Every shape keeps its floor flat (only its walls and roof are
roughened), so the floors are walkable. A tube's open ends get no noise
for 2.5 m, so pieces built on the same lattice (CELL) meet edge to edge.
"""

import math

from .mesh import Mesh, uv_density

CELL = 0.5          # lattice spacing in metres
ROCK = 3.0          # field value far from any opening
FLOOR_LIFT = 0.55   # a tube's axis sits this many radii above its floor


# --------------------------------------------------------------------------- noise

def _hash(i, j, k, seed):
    h = (i * 374761393 + j * 668265263 + k * 2147483647 + seed * 144269504) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0


def noise3(x, y, z, seed=0):
    """Smooth value noise in 0..1."""
    i, j, k = math.floor(x), math.floor(y), math.floor(z)
    fx, fy, fz = x - i, y - j, z - k
    sx, sy, sz = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy), fz * fz * (3 - 2 * fz)

    def lerp(a, b, t):
        return a + (b - a) * t
    c = [_hash(i + a, j + b, k + c_, seed) for c_ in (0, 1) for b in (0, 1) for a in (0, 1)]
    x00, x10 = lerp(c[0], c[1], sx), lerp(c[2], c[3], sx)
    x01, x11 = lerp(c[4], c[5], sx), lerp(c[6], c[7], sx)
    return lerp(lerp(x00, x10, sy), lerp(x01, x11, sy), sz)


def rough(p, seed, amp=0.6, size=2.5):
    """Two octaves of noise centred on 0, amp metres at most."""
    x, y, z = p
    a = noise3(x / size, y / size, z / size, seed) - 0.5
    b = noise3(x / (size * 0.4), y / (size * 0.4), z / (size * 0.4), seed + 7) - 0.5
    return amp * (1.4 * a + 0.6 * b)


# --------------------------------------------------------------------------- shapes

class Shape:
    """A signed distance function with the box it can reach into. sdf(p)
    gives (distance, floor height there or None)."""

    def __init__(self, sdf, lo, hi):
        self.sdf, self.lo, self.hi = sdf, lo, hi
        self.path = None      # a floor line a walker follows (tubes)


def chamber(centre, radii, floor=None, seed=0, amp=0.6, size=2.5):
    """An ellipsoid of air, cut flat at floor (default: its lowest third)."""
    cx, cy, cz = centre
    rx, ry, rz = radii
    floor = cy - ry * 0.55 if floor is None else floor
    m = min(radii)

    def sdf(p):
        x, y, z = p
        k = math.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 + ((z - cz) / rz) ** 2)
        d = (k - 1.0) * m
        if d < amp * 1.6:
            d += rough(p, seed, amp, size)
        return max(d, floor - y), floor
    pad = amp * 1.2 + 0.5
    return Shape(sdf, (cx - rx - pad, floor - 0.5, cz - rz - pad), (cx + rx + pad, cy + ry + pad, cz + rz + pad))


def basin(centre, radii, seed=0, amp=0.5):
    """An ellipsoid of air with a rounded bottom (no flat floor): a lake bed
    or a lava pit. Its bottom is at centre y - radii y."""
    cx, cy, cz = centre
    rx, ry, rz = radii
    m = min(radii)

    def sdf(p):
        x, y, z = p
        k = math.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 + ((z - cz) / rz) ** 2)
        d = (k - 1.0) * m
        if d < amp * 1.6 and y > cy - ry * 0.6:
            d += rough(p, seed, amp)
        return d, None
    pad = amp * 1.2 + 0.5
    return Shape(sdf, (cx - rx - pad, cy - ry - 0.5, cz - rz - pad), (cx + rx + pad, cy + ry + pad, cz + rz + pad))


def tube(floor_path, radius=1.8, seed=0, amp=0.35, open_ends=(False, False), lift=FLOOR_LIFT):
    """A tunnel along floor_path (points on its floor). radius is a number or
    one per point. Open ends are left smooth so another piece can join."""
    pts = [tuple(float(c) for c in p) for p in floor_path]
    radii = [radius] * len(pts) if isinstance(radius, (int, float)) else list(radius)
    axis = [(x, y + r * lift, z) for (x, y, z), r in zip(pts, radii)]
    ends = [(axis[i], radii[i]) for i, o in ((0, open_ends[0]), (-1, open_ends[1])) if o]

    def sdf(p):
        best, fl = 1e9, 0.0
        for a, b, ra, rb, fa, fb in zip(axis, axis[1:], radii, radii[1:], pts, pts[1:]):
            ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
            ap = (p[0] - a[0], p[1] - a[1], p[2] - a[2])
            L2 = ab[0] ** 2 + ab[1] ** 2 + ab[2] ** 2 or 1e-9
            t = max(0.0, min(1.0, (ap[0] * ab[0] + ap[1] * ab[1] + ap[2] * ab[2]) / L2))
            q = (a[0] + ab[0] * t, a[1] + ab[1] * t, a[2] + ab[2] * t)
            d = math.dist(p, q) - (ra + (rb - ra) * t)
            if d < best:
                best, fl = d, fa[1] + (fb[1] - fa[1]) * t
        if best < amp * 1.6 and amp:
            k = 1.0
            for e, er in ends:                      # smooth for 1.5 m inside an open end, then rougher
                k = min(k, max(0.0, math.dist(p, e) - er - 1.5) / 1.5)
            if k > 0:
                best += rough(p, seed, amp * k)
        return max(best, fl - p[1]), fl
    r = max(radii) + amp + 0.5
    xs, ys, zs = [p[0] for p in axis], [p[1] for p in axis], [p[2] for p in axis]
    out = Shape(sdf, (min(xs) - r, min(p[1] for p in pts) - 0.5, min(zs) - r), (max(xs) + r, max(ys) + r, max(zs) + r))
    out.path = pts                                  # its floor line
    return out


def gallery(a, b, width=2.4, height=2.6, seed=0, amp=0.12):
    """A square-cut mine drive from floor point a to floor point b."""
    ax, ay, az = a
    bx, by, bz = b
    dx, dz = bx - ax, bz - az
    L = math.hypot(dx, dz) or 1e-9
    ux, uz = dx / L, dz / L
    hw = width / 2

    def sdf(p):
        x, y, z = p
        rx, rz = x - ax, z - az
        s = rx * ux + rz * uz                      # along
        t = -rx * uz + rz * ux                     # across
        fl = ay + (by - ay) * max(0.0, min(1.0, s / L))
        qx = abs(s - L / 2) - L / 2
        qy = abs(y - fl - height / 2) - height / 2
        qz = abs(t) - hw
        out = math.sqrt(max(qx, 0) ** 2 + max(qy, 0) ** 2 + max(qz, 0) ** 2) + min(max(qx, qy, qz), 0.0)
        k = min(1.0, max(0.0, min(s, L - s) - 1.5) / 1.5)    # smooth for 1.5 m from each end, so drives join
        if amp and k and out < amp * 2 and y > fl + 0.2:
            out += rough(p, seed, amp * k, 1.2)
        return max(out, fl - y), fl
    r = hw + 0.8
    return Shape(sdf, (min(ax, bx) - r, min(ay, by) - 0.5, min(az, bz) - r),
                 (max(ax, bx) + r, max(ay, by) + height + 0.8, max(az, bz) + r))


def shaft(centre, top, bottom, radius=1.2, square=True):
    """A vertical shaft from bottom (a floor) up to top."""
    cx, cz = centre

    def sdf(p):
        x, y, z = p
        if square:
            q = max(abs(x - cx), abs(z - cz)) - radius
        else:
            q = math.hypot(x - cx, z - cz) - radius
        return max(q, bottom - y, y - top), bottom
    r = radius + 0.6
    return Shape(sdf, (cx - r, bottom - 0.5, cz - r), (cx + r, top + 0.6, cz + r))


# --------------------------------------------------------------------------- the lattice

class Field:
    """Field values on lattice points lo + (i, j, k) * cell. Points outside
    the lattice count as rock, so a cave inside it is closed; a shape that
    runs out through a side leaves a hole there."""

    def __init__(self, lo, hi, cell=CELL):
        self.cell = cell
        self.x0, self.y0, self.z0 = (math.floor(c / cell + 1e-6) * cell for c in lo)
        self.nx = int(math.ceil((hi[0] - self.x0) / cell - 1e-6)) + 1
        self.ny = int(math.ceil((hi[1] - self.y0) / cell - 1e-6)) + 1
        self.nz = int(math.ceil((hi[2] - self.z0) / cell - 1e-6)) + 1
        self.d = [ROCK] * (self.nx * self.ny * self.nz)
        self.floor = {}     # lattice index -> the lowest floor of the shapes whose air reaches it

    def point(self, i, j, k):
        c = self.cell
        return (self.x0 + i * c, self.y0 + j * c, self.z0 + k * c)

    def _range(self, lo, hi):
        c = self.cell
        i0 = max(0, int(math.floor((lo[0] - self.x0) / c)))
        j0 = max(0, int(math.floor((lo[1] - self.y0) / c)))
        k0 = max(0, int(math.floor((lo[2] - self.z0) / c)))
        i1 = min(self.nx - 1, int(math.ceil((hi[0] - self.x0) / c)))
        j1 = min(self.ny - 1, int(math.ceil((hi[1] - self.y0) / c)))
        k1 = min(self.nz - 1, int(math.ceil((hi[2] - self.z0) / c)))
        return i0, i1, j0, j1, k0, k1

    def carve(self, shape, blend=0.8):
        """Union of air: the field becomes the smooth minimum of itself and
        shape, but never dips below the floors of the shapes that meet."""
        i0, i1, j0, j1, k0, k1 = self._range(shape.lo, shape.hi)
        d, nx, ny, sdf, c, floors = self.d, self.nx, self.ny, shape.sdf, self.cell, self.floor
        for k in range(k0, k1 + 1):
            z = self.z0 + k * c
            for j in range(j0, j1 + 1):
                y = self.y0 + j * c
                row = nx * (j + ny * k)
                for i in range(i0, i1 + 1):
                    a = d[row + i]
                    b, fl = sdf((self.x0 + i * c, y, z))
                    if blend > 0 and abs(a - b) < blend:
                        h = 0.5 + 0.5 * (a - b) / blend
                        v = b * h + a * (1 - h) - blend * h * (1 - h)
                    else:
                        v = min(a, b)
                    if b < blend:                          # a shape with no floor (a basin) lifts the limit
                        fl = -1e9 if fl is None else fl
                        old = floors.get(row + i)
                        floors[row + i] = fl if old is None else min(old, fl)
                    lowest = floors.get(row + i)
                    if lowest is not None:
                        v = max(v, lowest - y)
                    d[row + i] = v
        return self

    def fill(self, shape):
        """Put rock back where shape is (shape's inside becomes solid)."""
        i0, i1, j0, j1, k0, k1 = self._range(shape.lo, shape.hi)
        d, nx, ny, sdf, c = self.d, self.nx, self.ny, shape.sdf, self.cell
        for k in range(k0, k1 + 1):
            for j in range(j0, j1 + 1):
                row = nx * (j + ny * k)
                for i in range(i0, i1 + 1):
                    d[row + i] = max(d[row + i], -sdf((self.x0 + i * c, self.y0 + j * c, self.z0 + k * c))[0])
        return self

    def value(self, p):
        """The field at p, interpolated (rock outside the lattice)."""
        c = self.cell
        fx, fy, fz = (p[0] - self.x0) / c, (p[1] - self.y0) / c, (p[2] - self.z0) / c
        i, j, k = int(math.floor(fx)), int(math.floor(fy)), int(math.floor(fz))
        if not (0 <= i < self.nx - 1 and 0 <= j < self.ny - 1 and 0 <= k < self.nz - 1):
            return ROCK
        tx, ty, tz = fx - i, fy - j, fz - k
        out = 0.0
        for dk in (0, 1):
            for dj in (0, 1):
                for di in (0, 1):
                    w = (tx if di else 1 - tx) * (ty if dj else 1 - ty) * (tz if dk else 1 - tz)
                    out += w * self.d[(i + di) + self.nx * ((j + dj) + self.ny * (k + dk))]
        return out

    def air(self, p):
        return self.value(p) < 0.0


_CORNERS = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0), (0, 0, 1), (1, 0, 1), (0, 1, 1), (1, 1, 1)]
_EDGES = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]


def _clip3(poly, axis, value, keep_greater):
    out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        ina = a[axis] >= value if keep_greater else a[axis] <= value
        inb = b[axis] >= value if keep_greater else b[axis] <= value
        if ina:
            out.append(a)
        if ina != inb:
            t = (value - a[axis]) / (b[axis] - a[axis])
            out.append(tuple(a[n] + (b[n] - a[n]) * t for n in range(3)))
    return out


def surface(field, material="cave_wall", mesh=None, uv=1.5, clip=()):
    """Mesh the boundary between rock and air with surface nets. material
    is a name or a function (centre, normal into the air) -> name. clip is
    a list of (axis 0/1/2, value, keep_greater): planes the mesh is cut at
    (an opening: give the lattice a cell past it, and cut it there, so the
    pieces either side meet exactly). Returns the mesh; its faces turn into
    the air."""
    f, nx, ny, nz, c = field.d, field.nx, field.ny, field.nz, field.cell
    pick = material if callable(material) else (lambda centre, normal: material)
    verts = {}
    offs = [dx + nx * (dy + ny * dz) for dx, dy, dz in _CORNERS]
    for k in range(nz - 1):
        for j in range(ny - 1):
            base = nx * (j + ny * k)
            for i in range(nx - 1):
                b = base + i
                v = [f[b + o] for o in offs]
                neg = sum(1 for a in v if a < 0)
                if neg == 0 or neg == 8:
                    continue
                sx = sy = sz = 0.0
                cnt = 0
                for e0, e1 in _EDGES:
                    a0, a1 = v[e0], v[e1]
                    if (a0 < 0) != (a1 < 0):
                        t = a0 / (a0 - a1)
                        p0, p1 = _CORNERS[e0], _CORNERS[e1]
                        sx += p0[0] + (p1[0] - p0[0]) * t
                        sy += p0[1] + (p1[1] - p0[1]) * t
                        sz += p0[2] + (p1[2] - p0[2]) * t
                        cnt += 1
                verts[(i, j, k)] = (field.x0 + (i + sx / cnt) * c, field.y0 + (j + sy / cnt) * c,
                                    field.z0 + (k + sz / cnt) * c)
    out = mesh if mesh is not None else Mesh()
    with uv_density(uv):
        for (i, j, k), _ in verts.items():
            a = f[i + nx * (j + ny * k)]
            for axis in range(3):
                if axis == 0:
                    if i + 1 >= nx:
                        continue
                    b = f[(i + 1) + nx * (j + ny * k)]
                    quad = [(i, j - 1, k - 1), (i, j, k - 1), (i, j, k), (i, j - 1, k)]
                    far = (i + 1, j, k)
                elif axis == 1:
                    if j + 1 >= ny:
                        continue
                    b = f[i + nx * ((j + 1) + ny * k)]
                    quad = [(i - 1, j, k - 1), (i, j, k - 1), (i, j, k), (i - 1, j, k)]
                    far = (i, j + 1, k)
                else:
                    if k + 1 >= nz:
                        continue
                    b = f[i + nx * (j + ny * (k + 1))]
                    quad = [(i - 1, j - 1, k), (i, j - 1, k), (i, j, k), (i - 1, j, k)]
                    far = (i, j, k + 1)
                if (a < 0) == (b < 0):
                    continue
                pts = [verts.get(q) for q in quad]
                if None in pts:
                    continue
                rock = field.point(i, j, k) if a >= 0 else field.point(*far)
                air = field.point(*far) if a >= 0 else field.point(i, j, k)
                cen = tuple(sum(p[n] for p in pts) / 4 for n in range(3))
                nrm = tuple(air[n] - rock[n] for n in range(3))
                # a better normal: across the quad's diagonals
                d1 = [pts[2][n] - pts[0][n] for n in range(3)]
                d2 = [pts[3][n] - pts[1][n] for n in range(3)]
                cr = (d1[1] * d2[2] - d1[2] * d2[1], d1[2] * d2[0] - d1[0] * d2[2], d1[0] * d2[1] - d1[1] * d2[0])
                L = math.sqrt(sum(x * x for x in cr)) or 1.0
                cr = tuple(x / L for x in cr)
                if sum(cr[n] * nrm[n] for n in range(3)) < 0:
                    cr = tuple(-x for x in cr)
                for ax, val, keep in clip:
                    pts = _clip3(pts, ax, val, keep)
                    if len(pts) < 3:
                        break
                if len(pts) >= 3:
                    # a point just inside the rock behind the face (the rock lattice
                    # point itself can lie on the face when the field is exactly 0 there)
                    inner = tuple(cen[n] - cr[n] * c for n in range(3))
                    out.poly(pts, pick(cen, cr), outward=inner)
    return out


def level(field, y, material="cave_lake", mesh=None, uv=2.0, where=None):
    """A flat sheet at height y over every lattice column whose air reaches
    it: the surface of a lake, a lava pool or a flooded passage. where(x, z)
    limits it (to one basin)."""
    out = mesh if mesh is not None else Mesh()
    c = field.cell
    j = int(math.floor((y - field.y0) / c))
    if not 0 <= j < field.ny - 1:
        return out
    t = (y - field.y0) / c - j
    nx, ny = field.nx, field.ny

    def at(i, k):
        a = field.d[i + nx * (j + ny * k)]
        b = field.d[i + nx * (j + 1 + ny * k)]
        return a + (b - a) * t
    with uv_density(uv):
        for k in range(field.nz - 1):
            for i in range(nx - 1):
                if at(i, k) + at(i + 1, k) + at(i, k + 1) + at(i + 1, k + 1) < 0:
                    x0, z0 = field.x0 + i * c, field.z0 + k * c
                    if where is not None and not where(x0 + c / 2, z0 + c / 2):
                        continue
                    out.poly([(x0, y, z0), (x0, y, z0 + c), (x0 + c, y, z0 + c), (x0 + c, y, z0)], material,
                             outward=(x0 + c / 2, y - 1.0, z0 + c / 2))
    return out


# --------------------------------------------------------------------------- materials

STYLES = {
    # wall, wall patches, floor, floor patches, roof, wet low walls
    "limestone": ("limestone", "flowstone", "cave_floor", "cave_mud", "dripstone", "wet_stone"),
    "wet": ("cave_wall", "wet_stone", "cave_mud", "cave_sand", "dripstone", "wet_stone"),
    "crystal": ("shale", "amethyst", "cave_floor", "calcite", "shale", "quartz"),
    "fungal": ("cave_wall", "glow_moss", "cave_mud", "glow_moss", "cave_wall", "moss"),
    "lava": ("basalt", "obsidian", "lava_crust", "ash", "basalt", "char"),
    "ice": ("blue_ice", "permafrost", "permafrost", "ice", "blue_ice", "blue_ice"),
    "mine": ("mine_wall", "vein_iron", "gravel", "cave_floor", "mine_wall", "wet_stone"),
    "sandstone": ("cave_wall", "cave_paint", "cave_sand", "guano", "cave_wall", "cave_wall"),
}


def styler(style="limestone", seed=0, wet_below=None, patches=0.62, swap=None):
    """A material function for surface(): floors, walls and roofs from one
    of STYLES, with noise patches of each one's second material. Walls
    below wet_below are wet. swap maps a name to another (the mine's ore)."""
    wall, wall2, floor, floor2, roof, wet = STYLES[style]
    swap = swap or {}

    def pick(centre, normal):
        x, y, z = centre
        n = noise3(x / 3.0, y / 3.0, z / 3.0, seed + 31)
        if normal[1] > 0.55:
            m = floor2 if n > patches else floor
        elif normal[1] < -0.55:
            m = roof
        elif wet_below is not None and y < wet_below:
            m = wet
        else:
            m = wall2 if n > patches else wall
        return swap.get(m, m)
    return pick


def anchors(mesh, kind="floor", spacing=2.0, rng=None, limit=None, materials=None):
    """Spread-out points on a cave mesh: kind "floor" (faces turned up),
    "roof" (turned down) or "wall", as (point, normal) pairs."""
    out, taken = [], set()
    tris = list(mesh.tris)
    if rng is not None:
        rng.shuffle(tris)
    for a, b, c, *_, m in tris:
        if materials is not None and m not in materials:
            continue
        e1 = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        e2 = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        n = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
        L = math.sqrt(sum(x * x for x in n)) or 1.0
        n = tuple(x / L for x in n)
        if kind == "floor" and n[1] < 0.8 or kind == "roof" and n[1] > -0.8 or kind == "wall" and abs(n[1]) > 0.35:
            continue
        p = tuple((a[i] + b[i] + c[i]) / 3 for i in range(3))
        key = (round(p[0] / spacing), round(p[1] / spacing), round(p[2] / spacing))
        if key in taken:
            continue
        taken.add(key)
        out.append((p, n))
        if limit and len(out) >= limit:
            break
    return out
