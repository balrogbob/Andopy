"""Solids that are cut out of each other, put together, and kept where they meet: exactly, with flat faces.

    from procibattle import csg

    wall = csg.box((4, 2.6, 0.2), 0)                     # every shape stands on the floor, over the middle: +Y up
    hole = csg.can(0.5, 0.5, 1.0, 24, None).moved(turn=(0, 90, 0), at=(0, 1.3, -0.5))
    wall = csg.cut(wall, hole)                           # and csg.join(a, b), csg.common(a, b)
    wall.faces                                           # what's to be seen: [Face]
    wall.pieces                                          # what's solid: convex pieces that don't overlap, for physics

A Shape is both of those at once. Its look (any value; here 0) goes with each face; None is "that of whatever it's cut
out of". Only the standard library is needed.

How: a convex piece less another is what's left in front of each of its planes in turn. What shows is kept apart from
that, so the seams between pieces never do.
"""
import math

EPS = 1e-5                                               # metres: nearer than that's the same place


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _unit(v):
    n = math.sqrt(_dot(v, v)) or 1.0
    return v[0] / n, v[1] / n, v[2] / n


def _newell(p):
    """The way a flat outline faces, as long as twice its area."""
    x = y = z = 0.0
    for k, b in enumerate(p):
        a = p[k - 1]
        x += (a[1] - b[1]) * (a[2] + b[2])
        y += (a[2] - b[2]) * (a[0] + b[0])
        z += (a[0] - b[0]) * (a[1] + b[1])
    return x, y, z


class Face:
    """A flat convex outline, anticlockwise from outside: points, way (its normal), far (along that), look; and
    normals, one for each point, if it's part of something round (else None)."""
    __slots__ = ("points", "way", "far", "look", "normals")

    def __init__(self, points, look=None, normals=None, way=None, far=None):
        self.points, self.look, self.normals = points, look, normals
        self.way = _unit(_newell(points)) if way is None else way
        self.far = sum(_dot(self.way, p) for p in points) / len(points) if far is None else far

    def turned(self, look=None):
        """The same from behind."""
        w = self.way
        return Face(self.points[::-1], self.look if self.look is not None else look,
                    None if self.normals is None else [(-a, -b, -c) for a, b, c in self.normals[::-1]],
                    (-w[0], -w[1], -w[2]), -self.far)

    @property
    def area(self):
        n = _newell(self.points)
        return math.sqrt(_dot(n, n)) / 2


def _split(f, way, far):
    """(what of a face is in front of a plane, what's behind it), either None; or how it lies in it: 1 the same way
    round, -1 the other."""
    off = [_dot(way, p) - far for p in f.points]
    hi, lo = max(off), min(off)
    if hi <= EPS and lo >= -EPS:
        return 1 if _dot(way, f.way) > 0 else -1
    if lo >= -EPS:
        return f, None
    if hi <= EPS:
        return None, f
    out = ([], [])
    nors = None if f.normals is None else ([], [])
    n = len(off)
    for k in range(n):
        p, a = f.points[k], off[k]
        for side, on in ((0, a >= -EPS), (1, a <= EPS)):
            if on:
                out[side].append(p)
                if nors:
                    nors[side].append(f.normals[k])
        j = (k + 1) % n
        b = off[j]
        if a > EPS and b < -EPS or a < -EPS and b > EPS:
            t, q = a / (a - b), f.points[j]
            new = tuple(u + (v - u) * t for u, v in zip(p, q))
            for side in (0, 1):
                out[side].append(new)
                if nors:
                    nors[side].append(_unit(tuple(u + (v - u) * t for u, v in zip(f.normals[k], f.normals[j]))))
    got = []
    for side in (0, 1):
        some = len(out[side]) > 2
        got.append(Face(out[side], f.look, nors[side] if nors else None, f.way, f.far) if some else None)
    return tuple(got)


def _box_of(points):
    return tuple(map(min, zip(*points))), tuple(map(max, zip(*points)))


def _apart(a, b):
    return any(a[0][k] > b[1][k] + EPS or b[0][k] > a[1][k] + EPS for k in (0, 1, 2))


class Convex:
    """A convex piece: its sides, [Face], and the box round it."""
    __slots__ = ("sides", "box")

    def __init__(self, sides):
        self.sides = sides
        self.box = _box_of([p for f in sides for p in f.points])

    @property
    def points(self):
        """Its corners, each once."""
        seen = {}
        for f in self.sides:
            for p in f.points:
                seen.setdefault(tuple(round(v, 4) for v in p), p)
        return list(seen.values())

    @property
    def volume(self):
        return sum(f.far * f.area for f in self.sides) / 3

    def halves(self, way, far):
        """(what's in front of a plane, what's behind): Convex or None."""
        off = [_dot(way, p) - far for f in self.sides for p in f.points]
        if min(off) >= -EPS:
            return self, None
        if max(off) <= EPS:
            return None, self
        front, back, rim = [], [], []
        for f in self.sides:
            got = _split(f, way, far)
            if got in (1, -1):
                (back if got == 1 else front).append(f)
                continue
            if got[0]:
                front.append(got[0])
            if got[1]:
                back.append(got[1])
            for p in (got[0] or got[1]).points:
                if abs(_dot(way, p) - far) <= 2 * EPS:
                    rim.append(p)
        cap = _round(rim, way)
        if len(cap) < 3:                                 # (a sliver: it's all on the side where most of it is)
            return (self, None) if max(off) > -min(off) else (None, self)
        lid = Face(cap, None, None, way, far)
        return Convex(front + [lid.turned()]), Convex(back + [lid])


def _round(points, way):
    """Points in a plane, each once, in order round their middle."""
    seen = {}
    for p in points:
        seen.setdefault(tuple(round(v / (4 * EPS)) for v in p), p)
    p = list(seen.values())
    if len(p) < 3:
        return []
    mid = tuple(sum(v) / len(p) for v in zip(*p))
    u = _unit(_cross(way, (1, 0, 0) if abs(way[0]) < 0.6 else (0, 1, 0)))
    v = _cross(way, u)
    turn = {}
    for q in p:
        d = tuple(a - b for a, b in zip(q, mid))
        turn[q] = math.atan2(_dot(d, v), _dot(d, u))
    return sorted(p, key=turn.get)


class Shape:
    """faces: what's seen of it; pieces: [Convex], what it's made of."""
    __slots__ = ("faces", "pieces", "_box")

    def __init__(self, faces=(), pieces=()):
        self.faces, self.pieces, self._box = list(faces), list(pieces), None

    @property
    def box(self):
        """(least corner, most corner), or None if there's nothing left of it."""
        if self._box is None and self.pieces:
            self._box = _box_of([c for p in self.pieces for c in p.box])
        return self._box

    @property
    def volume(self):
        return sum(p.volume for p in self.pieces)

    def holds(self, p):
        """Whether a place is in it."""
        return any(all(_dot(f.way, p) <= f.far + EPS for f in c.sides) for c in self.pieces)

    def moved(self, matrix):
        """By a 4x4 matrix (rows first): moved, turned, and made bigger, by as much each way as it says."""
        m = [[float(v) for v in row] for row in matrix]
        a, b, c = (tuple(m[k][:3]) for k in range(3))
        n = _cross(b, c), _cross(c, a), _cross(a, b)     # (normals go by the cofactors)
        flip = _dot(a, n[0]) < 0

        def one(f):
            pts = [tuple(_dot(r, p) + m[k][3] for k, r in enumerate((a, b, c))) for p in f.points]
            nor = None
            if f.normals is not None:
                nor = [_unit(tuple((-1 if flip else 1) * _dot(r, q) for r in n)) for q in f.normals]
            if flip:
                pts, nor = pts[::-1], nor and nor[::-1]
            return Face(pts, f.look, nor)
        return Shape([one(f) for f in self.faces], [Convex([one(f) for f in p.sides]) for p in self.pieces])

    def looking(self, look):
        """The same, all of one look."""
        return Shape([Face(f.points, look, f.normals, f.way, f.far) for f in self.faces], self.pieces)


# --------------------------------------------------------------------------- cutting and joining

def _outside(faces, piece, same, other):
    """What of some faces isn't in a piece. same, other: whether what lies in one of its sides counts as outside, if it
    faces the same way, or the other."""
    out = []
    for f in faces:
        if _apart(_box_of(f.points), piece.box):
            out.append(f)
            continue
        rest, got, lies = f, [], 0
        for s in piece.sides:
            q = _split(rest, s.way, s.far)
            if q in (1, -1):
                lies = q
                continue
            if q[0]:
                got.append(q[0])
            rest = q[1]
            if rest is None:
                break
        if rest is None:
            out.append(f)                                # (all of it's outside: in one)
        else:
            out += got
            if lies == 1 and same or lies == -1 and other:
                out.append(rest)
    return out


def _inside(f, piece):
    """(what of a face is in a piece or None, how it lies in one of its sides: 0, 1 or -1)"""
    if _apart(_box_of(f.points), piece.box):
        return None, 0
    lies = 0
    for s in piece.sides:
        q = _split(f, s.way, s.far)
        if q in (1, -1):
            lies = q
            continue
        f = q[1]
        if f is None:
            return None, 0
    return f, lies


def _less(faces, others):
    """Faces without what's covered by others in the same plane that face the same way."""
    for o in others:
        rims = None
        out = []
        for f in faces:
            if _dot(f.way, o.way) < 0.99999 or abs(f.far - o.far) > 3 * EPS:
                out.append(f)
                continue
            if rims is None:
                rims = []
                for k, p in enumerate(o.points):
                    e = tuple(b - a for a, b in zip(o.points[k - 1], p))
                    if _dot(e, e) > EPS * EPS:
                        w = _unit(_cross(e, o.way))
                        rims.append((w, _dot(w, p)))
            rest = f
            for w, far in rims:
                q = _split(rest, w, far)
                if q in (1, -1):
                    continue
                if q[0]:
                    out.append(q[0])
                rest = q[1]
                if rest is None:
                    break
        faces = out
    return faces


def _carve(pieces, by):
    """Convex pieces less one more, and whether anything's gone."""
    out, any_ = [], False
    for p in pieces:
        if _apart(p.box, by.box):
            out.append(p)
            continue
        rest, got = p, []
        for s in by.sides:
            front, rest = rest.halves(s.way, s.far)
            if front:
                got.append(front)
            if rest is None:
                break
        if rest is None:
            out.append(p)
        else:
            any_ = True
            out += got
    return out, any_


def cut(a, b, look=None):
    """a without b. Where b was, it looks as b does; or, if b has no look, like `look`."""
    if a.box is None or b.box is None or _apart(a.box, b.box):
        return a
    faces, pieces = a.faces, a.pieces
    for by in b.pieces:
        left, any_ = _carve(pieces, by)
        if not any_:
            continue
        near = [p for p in pieces if not _apart(p.box, by.box)]
        kept = _outside(faces, by, False, True)
        walls, seams = [], []
        for g in _shown(b, by):
            for p in near:
                got, lies = _inside(g, p)
                if got is not None and lies != 1:
                    (seams if lies else walls).append(got.turned(look))
        faces, pieces = kept + walls + (_less(seams, kept) if seams else []), left
    return Shape(faces, pieces)


def _shown(shape, piece):
    """A piece's sides, as they're to look when something's cut by them: like the shape's own faces there."""
    if len(shape.pieces) == 1:
        return shape.faces
    out = []
    for s in piece.sides:
        mine = [f for f in shape.faces if _dot(f.way, s.way) > 0.99999 and abs(f.far - s.far) < 3 * EPS]
        whole = next((f for f in mine if len(f.points) == len(s.points) and
                      all(min(math.dist(p, q) for q in f.points) < 3 * EPS for p in s.points)), None)
        out.append(whole or Face(s.points, shape.faces[0].look if shape.faces else None, None, s.way, s.far))
    return out


def join(a, b):
    """Both, as one: nothing of either is left inside it."""
    if a.box is None or b.box is None:
        return b if a.box is None else a
    if _apart(a.box, b.box):
        return Shape(a.faces + b.faces, a.pieces + b.pieces)
    mine, theirs, more = a.faces, b.faces, b.pieces
    for p in b.pieces:
        mine = _outside(mine, p, True, False)
    for p in a.pieces:
        theirs = _outside(theirs, p, False, False)
        more = _carve(more, p)[0]
    return Shape(mine + theirs, a.pieces + more)


def common(a, b):
    """Only what's in both."""
    if a.box is None or b.box is None or _apart(a.box, b.box):
        return Shape()
    pieces, mine, theirs, seams = [], [], [], []
    for p in b.pieces:
        for q in a.pieces:
            if _apart(p.box, q.box):
                continue
            rest = q
            for s in p.sides:
                rest = rest.halves(s.way, s.far)[1]
                if rest is None:
                    break
            if rest is not None:
                pieces.append(rest)
        for f in a.faces:
            got, lies = _inside(f, p)
            if got is not None and lies != -1:
                mine.append(got)
    for q in a.pieces:
        for f in b.faces:
            got, lies = _inside(f, q)
            if got is not None and lies != -1:
                (seams if lies else theirs).append(got)
    look = a.faces[0].look if a.faces else None
    theirs = [f if f.look is not None else Face(f.points, look, f.normals, f.way, f.far)
              for f in theirs + (_less(seams, mine) if seams else [])]
    return Shape(mine + theirs, pieces)


# --------------------------------------------------------------------------- shapes, each of them on the floor

def convex(points, sides, look, normals=None):
    """A convex solid of points, and its sides: numbers of points, either way round. normals: for some sides (by their
    number), one for each of its points."""
    mid = tuple(sum(v) / len(points) for v in zip(*points))
    faces = []
    for k, side in enumerate(sides):
        pts, nor = [tuple(map(float, points[i])) for i in side], (normals or {}).get(k)
        ends = [i for i in range(len(pts)) if math.dist(pts[i], pts[i - 1]) > EPS]
        if len(ends) < 3:
            continue
        pts, nor = [pts[i] for i in ends], nor and [nor[i] for i in ends]
        f = Face(pts, look, nor)
        if _dot(f.way, mid) > f.far:
            f = Face(pts[::-1], look, nor and nor[::-1])
        faces.append(f)
    return Shape(faces, [Convex(faces)])


def together(shapes):
    """Shapes that touch along whole sides, as one: those sides don't show."""
    sides = {}
    for n, s in enumerate(shapes):
        for f in s.faces:
            key = tuple(sorted(tuple(round(v, 4) + 0.0 for v in p) for p in f.points))
            sides.setdefault(key, []).append(f)
    return Shape([f for v in sides.values() if len(v) == 1 for f in v], [p for s in shapes for p in s.pieces])


def drawn(outline, high, look, base=0.0):
    """A convex outline [(x, z)], drawn upwards."""
    n = len(outline)
    pts = [(x, base, z) for x, z in outline] + [(x, base + high, z) for x, z in outline]
    return convex(pts, [tuple(range(n)), tuple(range(n, 2 * n))] +
                  [(k, (k + 1) % n, (k + 1) % n + n, k + n) for k in range(n)], look)


def box(size, look, top=(1.0, 1.0), shift=(0.0, 0.0)):
    """Its top may be smaller (x, z), down to nothing, and to one side."""
    x, y, z = size[0] / 2, size[1], size[2] / 2
    a, b, u, v = x * top[0], z * top[1], *shift
    pts = [(-x, 0, -z), (x, 0, -z), (x, 0, z), (-x, 0, z),
           (u - a, y, v - b), (u + a, y, v - b), (u + a, y, v + b), (u - a, y, v + b)]
    return convex(pts, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], look)


def wedge(size, look):
    """A ramp, that goes up towards +z."""
    x, y, z = size[0] / 2, size[1], size[2] / 2
    return convex([(-x, 0, -z), (x, 0, -z), (x, 0, z), (-x, 0, z), (x, y, z), (-x, y, z)],
                  [(0, 1, 2, 3), (2, 3, 5, 4), (0, 1, 4, 5), (1, 2, 4), (0, 3, 5)], look)


def _ring(sides, phase=0.0):
    out = []
    for k in range(sides):
        a = 2 * math.pi * k / sides + phase
        out.append((math.sin(a), math.cos(a)))
    return out


def pyramid(size, look, sides=4):
    """A point over so many sides; of four, they're along x and z."""
    x, y, z = size[0] / 2, size[1], size[2] / 2
    if sides == 4:
        rim = [(-x, 0, -z), (x, 0, -z), (x, 0, z), (-x, 0, z)]
    else:
        rim = [(x * s, 0, z * c) for s, c in _ring(sides)]
    return convex(rim + [(0, y, 0)], [tuple(range(sides))] + [(k, (k + 1) % sides, sides) for k in range(sides)], look)


def can(low, high, tall, sides, look, smooth=True):
    """Round, of one radius at the foot and another (0: a cone) at the top."""
    ring = _ring(sides)
    tip = high < EPS
    pts = [(low * s, 0, low * c) for s, c in ring] + ([(0, tall, 0)] if tip else
                                                      [(high * s, tall, high * c) for s, c in ring])
    n, slope = sides, (low - high) / max(tall, EPS)
    around = [_unit((s, slope, c)) for s, c in ring]
    faces, nor = [tuple(range(n))] + ([] if tip else [tuple(range(n, 2 * n))]), {}
    for k in range(n):
        j = (k + 1) % n
        if smooth:
            nor[len(faces)] = [around[k], around[j]] + (
                [_unit(tuple(a + b for a, b in zip(around[k], around[j])))] if tip else [around[j], around[k]])
        faces.append((k, j, n) if tip else (k, j, j + n, k + n))
    return convex(pts, faces, look, nor)


def ball(size, look, sides=20, rows=10, half=False):
    """Round, or as long each way as size says; half: a dome."""
    x, z = size[0] / 2, size[2] / 2
    y = size[1] if half else size[1] / 2
    last = rows // 2 if half else rows
    ring, pts, nors, at = _ring(sides), [], [], []
    for r in range(last + 1):
        a = math.pi * r / rows
        s, c = math.sin(a), math.cos(a)
        single = r == 0 or r == rows
        at.append((len(pts), single))
        for u, v in [(0.0, 0.0)] if single else ring:
            pts.append((x * s * u, y * c + (0.0 if half else y), z * s * v))
            nors.append(_unit((s * u / x, c / y, s * v / z)))
    faces = []
    for r in range(last):
        (a, one), (b, other) = at[r], at[r + 1]
        for k in range(sides):
            j = (k + 1) % sides
            faces.append((a, b + k, b + j) if one else (a + k, b, a + j) if other else (a + k, b + k, b + j, a + j))
    nor = {k: [nors[i] for i in f] for k, f in enumerate(faces)}
    if half:
        faces.append(tuple(range(at[-1][0], at[-1][0] + sides)))
    return convex(pts, faces, look, nor)


def _swept(section, arc, sides, look):
    """A convex section [(from the middle, up)], taken round the middle, by arc degrees. Its normals, if it's round:
    [((from the middle, up), (its normal))]."""
    pts = [q[0] if isinstance(q[0], tuple) else q for q in section]
    nors = [q[1] for q in section] if isinstance(section[0][0], tuple) else None
    whole, n = arc >= 359.99, len(pts)
    count = max(1, round(sides * min(arc, 360.0) / 360.0)) if not whole else sides
    turns = [math.radians(min(arc, 360.0)) * (k / count - (0.0 if whole else 0.5)) for k in range(count + 1)]
    out = []
    for t0, t1 in zip(turns, turns[1:]):
        p, m = [], []
        for t in (t0, t1):
            s, c = math.sin(t), math.cos(t)
            p += [(r * s, y, r * c) for r, y in pts]
            m += [(u * s, v, u * c) for u, v in nors] if nors else [(s, 0.0, c)] * n
        sides_, nor = [tuple(range(n)), tuple(range(n, 2 * n))], {}
        for k in range(n):
            j = (k + 1) % n
            if nors:
                nor[len(sides_)] = [m[k], m[j], m[j + n], m[k + n]]
            elif abs(pts[k][0] - pts[j][0]) < EPS:       # (upright: round, from outside or from inside)
                w = 1.0 if pts[k][0] >= max(r for r, _ in pts) - EPS else -1.0
                nor[len(sides_)] = [tuple(w * v for v in m[i]) for i in (k, j, j + n, k + n)]
            sides_.append((k, j, j + n, k + n))
        out.append(convex(p, sides_, look, nor))
    return together(out) if len(out) > 1 else out[0]


def torus(ring, thick, look, arc=360.0, sides=24, around=10):
    """A ring of a round bar: both are radii, to the middle of the bar and of the bar itself. Part of one: arc."""
    section = []
    for k in range(around):
        a = 2 * math.pi * k / around
        c, s = math.cos(a), math.sin(a)
        section.append(((ring + thick * c, thick + thick * s), (c, s)))
    return _swept(section, arc, sides, look)


def tube(outer, inner, tall, look, arc=360.0, sides=24):
    """A pipe on its end; or part of one, round +z: an arch, once it's turned."""
    if inner < EPS and arc >= 359.99:
        return can(outer, outer, tall, sides, look)
    section = [(outer, 0.0), (outer, tall), (inner, tall), (inner, 0.0)]
    return _swept(section if inner >= EPS else section[:2] + [(0.0, tall), (0.0, 0.0)], arc, sides, look)


def stairs(size, steps, look):
    """Steps up towards +z, solid to the floor."""
    x, y, z = size
    out = []
    for k in range(steps):
        s = drawn([(-x / 2, z * k / steps - z / 2), (x / 2, z * k / steps - z / 2),
                   (x / 2, z * (k + 1) / steps - z / 2), (-x / 2, z * (k + 1) / steps - z / 2)],
                  y * (k + 1) / steps, look)
        out.append(s)
    faces = []
    for k, s in enumerate(out):                          # (what's between two steps: only the riser shows)
        for f in s.faces:
            if f.way[2] < -0.5 and k:
                low = y * k / steps
                f = Face([(p[0], max(p[1], low), p[2]) for p in f.points], look, None, f.way, f.far)
            elif f.way[2] > 0.5 and k < steps - 1:
                continue
            faces.append(f)
    return Shape(faces, [p for s in out for p in s.pieces])


def slab(outline, high, look):
    """Any outline [(x, z)] that doesn't cross itself, drawn upwards. ValueError if it does."""
    p = [tuple(map(float, q)) for q in outline]
    p = [q for k, q in enumerate(p) if math.dist(q, p[k - 1]) > EPS]
    n = len(p)

    def side(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    for i in range(n):
        for j in range(i + 2, n):
            a, b, c, d = p[i], p[(i + 1) % n], p[j], p[(j + 1) % n]
            if (j + 1) % n != i and side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
                raise ValueError("its outline crosses itself")
    if n < 3 or abs(sum(p[k - 1][0] * p[k][1] - p[k][0] * p[k - 1][1] for k in range(n))) < 1e-6:
        raise ValueError("an outline has three corners at least, and something inside")
    if sum(p[k - 1][0] * p[k][1] - p[k][0] * p[k - 1][1] for k in range(n)) < 0:
        p = p[::-1]
    left, parts = list(range(n)), []
    while len(left) > 3:                                 # (an ear at a time)
        for k in range(len(left)):
            a, b, c = (left[(k + d) % len(left)] for d in (-1, 0, 1))
            if side(p[a], p[b], p[c]) < -1e-9:
                continue
            if any(i not in (a, b, c) and side(p[a], p[b], p[i]) >= -1e-9 and side(p[b], p[c], p[i]) >= -1e-9 and
                   side(p[c], p[a], p[i]) >= -1e-9 for i in left):
                continue
            if side(p[a], p[b], p[c]) > 1e-9:
                parts.append([a, b, c])
            left.remove(b)
            break
        else:
            raise ValueError("its outline touches itself")
    parts.append(left)
    joined = True
    while joined:                                        # (and ears that make something convex together are one)
        joined = False
        for i in range(len(parts)):
            for j in range(i + 1, len(parts)):
                got = _merged(parts[i], parts[j], p, side)
                if got:
                    parts[i] = got
                    del parts[j]
                    joined = True
                    break
            if joined:
                break
    return together([drawn([p[i] for i in q], high, look) for q in parts])


def _merged(a, b, p, side):
    """Two outlines (numbers of points) that share an edge, as one, if that's convex."""
    for i in range(len(a)):
        u, v = a[i], a[(i + 1) % len(a)]
        for j in range(len(b)):
            if b[j] == v and b[(j + 1) % len(b)] == u:
                out = a[i + 1:] + a[:i + 1]              # from v round to u
                out += [b[(j + 2 + k) % len(b)] for k in range(len(b) - 2)]
                m = len(out)
                if all(side(p[out[k - 2]], p[out[k - 1]], p[out[k]]) >= -1e-9 for k in range(m)):
                    return out
    return None
