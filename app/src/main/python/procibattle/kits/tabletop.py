"""Tabletop kit: dice, chess and draughts pieces, go stones, playing pieces, boards, hex terrain tiles, cards,
chips and coins, a sand timer and a games table, at their real size (metres; a die is 16 mm). Atlas layout
"tabletop" (tabletex.py).

- tabletop/die: d4, d6, d8, d10, d12 and d20 (param colour: light or dark). meta["faces"] lists each face's
  number and outward normal, so a game can read the roll from the face that points up (face_up(model,
  matrix)). Opposite faces add up to sides + 1.
- tabletop/chess: pawn, rook, knight, bishop, queen and king (params side light / dark and style wood,
  marble or plastic). The knight faces +z.
- tabletop/draughts (man, king), tabletop/stone (go: white, black), tabletop/piece (meeple, pawn, cube,
  disc, cone; param colour: one of tabletex.PLASTICS).
- tabletop/board: chess, draughts, go, track (roll-and-move round the edge) and hex. meta["squares"]: the
  centre of each square or point in board space (top surface), row-major from the -z side.
- tabletop/hex_tile: a hex of terrain (grass, forest, hills, mountain, field, desert, water, snow) with a
  few raised bits (trees, hills, peaks, waves) on top, pointy end towards +z.
- tabletop/card (face, back, deck), tabletop/token (coin, chip_red, chip_blue, chip_green, chip_black,
  stack), tabletop/timer (a sand timer) and tabletop/table (felt in green, red, blue or black, in a wood
  rail).
- tabletop/chess_set, tabletop/draughts_set: a board with every piece in its starting place, as a prefab.

All the designs (card faces and backs, boards, chips) are generic or made up.
"""

import math

from .. import assembly as asm
from .. import tabletex as TX
from ..mesh import Mesh, Model, box, cylinder, prism, sphere
from ..registry import Param, register
from ..shapes import lathe

LAYOUT = "tabletop"
PHI = (1 + 5 ** 0.5) / 2
DIE = 0.016                   # a 16 mm die
SQUARE = 0.05                 # a chess square


def _model(name, **meta):
    return Model(name, {"atlas": LAYOUT, **meta})


def _norm(v):
    s = math.sqrt(sum(c * c for c in v))
    return tuple(c / s for c in v)


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


# --------------------------------------------------------------------------- dice

def _solid_faces(verts, normals):
    """The faces of a convex solid with the given vertices whose faces face `normals`: for each normal, the
    vertices furthest along it, in order round it."""
    faces = []
    for n in normals:
        n = _norm(n)
        top = max(_dot(v, n) for v in verts)
        pts = [v for v in verts if _dot(v, n) > top - 1e-6]
        c = tuple(sum(p[i] for p in pts) / len(pts) for i in range(3))
        a = _norm(tuple(pts[0][i] - c[i] for i in range(3)))
        b = _cross(n, a)
        pts.sort(key=lambda p: math.atan2(_dot([p[i] - c[i] for i in range(3)], b),
                                          _dot([p[i] - c[i] for i in range(3)], a)))
        faces.append((n, pts))
    return faces


def _hull(verts):
    """The faces of the convex hull of verts (a handful of points), each (normal, points in order)."""
    import itertools
    normals = []
    for a, b, c in itertools.combinations(verts, 3):
        n = _cross([b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)])
        if _dot(n, n) < 1e-12:
            continue
        n = _norm(n)
        d = _dot(n, a)
        side = [_dot(n, v) - d for v in verts]
        if max(side) > 1e-6:
            if min(side) < -1e-6:
                continue
            n, d = tuple(-x for x in n), -d
        if not any(_dot(n, m) > 1 - 1e-6 for m in normals):
            normals.append(n)
    return _solid_faces(verts, normals)


def _polyhedron(sides):
    """(n, points) faces of a unit-ish die of `sides` faces."""
    if sides == 4:
        v = [(1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)]
        return _solid_faces(v, [tuple(-c for c in p) for p in v])
    if sides == 6:
        v = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        return _solid_faces(v, [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)])
    if sides == 8:
        v = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
        return _solid_faces(v, [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)])
    if sides in (12, 20):
        ico = [p for a in (-1, 1) for b in (-PHI, PHI) for p in ((0, a, b), (a, b, 0), (b, 0, a))]
        dod = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        dod += [p for a in (-1 / PHI, 1 / PHI) for b in (-PHI, PHI) for p in ((0, a, b), (a, b, 0), (b, 0, a))]
        return _hull(dod) if sides == 12 else _hull(ico)
    if sides == 10:
        a = 0.105
        apex = a * (1 + math.cos(math.pi / 5)) / (1 - math.cos(math.pi / 5))
        up = [(math.cos(2 * math.pi * k / 5), a, math.sin(2 * math.pi * k / 5)) for k in range(5)]
        lo = [(math.cos(2 * math.pi * (k + 0.5) / 5), -a, math.sin(2 * math.pi * (k + 0.5) / 5)) for k in range(5)]
        top, bot = (0.0, apex, 0.0), (0.0, -apex, 0.0)
        faces = []
        for k in range(5):
            for pts in ([top, up[(k + 1) % 5], lo[k], up[k]], [bot, lo[k], up[(k + 1) % 5], lo[(k + 1) % 5]]):
                c = tuple(sum(p[i] for p in pts) / 4 for i in range(3))
                e1 = tuple(pts[1][i] - pts[0][i] for i in range(3))
                e2 = tuple(pts[2][i] - pts[0][i] for i in range(3))
                n = _norm(_cross(e1, e2))
                if _dot(n, c) < 0:
                    n = tuple(-x for x in n)
                faces.append((n, pts))
        return faces
    raise ValueError(f"no d{sides}")


def _numbering(faces, sides):
    """Numbers 1..sides for the faces, opposite faces adding up to sides + 1 (where a die has them)."""
    nums = [0] * len(faces)
    nxt = 1
    for i, (n, _) in enumerate(faces):
        if nums[i]:
            continue
        opp = next((j for j, (m, _) in enumerate(faces) if j != i and not nums[j] and _dot(n, m) < -0.999), None)
        nums[i] = nxt
        if opp is not None:
            nums[opp] = sides + 1 - nxt
        nxt += 1
        while nxt in nums:
            nxt += 1
    return nums


def _turn(p, n, down=False):
    """p rotated by the rotation that takes unit vector n to +y (or -y with down)."""
    t = (0.0, -1.0, 0.0) if down else (0.0, 1.0, 0.0)
    k = _cross(n, t)
    s, c = math.sqrt(_dot(k, k)), _dot(n, t)
    if s < 1e-9:
        return tuple(p) if c > 0 else (p[0], -p[1], -p[2])
    k = tuple(x / s for x in k)
    kp = _cross(k, p)
    kd = _dot(k, p)
    return tuple(p[i] * c + kp[i] * s + k[i] * kd * (1 - c) for i in range(3))


def _cell_uvs(pts, n, cell, cells, margin=0.04):
    """UVs that fit a face into cell `cell` (0-based) of a cells x cells grid of its tile, upright."""
    c = tuple(sum(p[i] for p in pts) / len(pts) for i in range(3))
    up = (0.0, 1.0, 0.0) if abs(n[1]) < 0.9 else (0.0, 0.0, -1.0)
    u_ax = _norm(_cross(up, n))
    v_ax = _cross(n, u_ax)
    us = [_dot([p[i] - c[i] for i in range(3)], u_ax) for p in pts]
    vs = [-_dot([p[i] - c[i] for i in range(3)], v_ax) for p in pts]
    ext = max(max(map(abs, us)), max(map(abs, vs))) * 2
    cu, cv = cell % cells, cell // cells
    k = (1 - 2 * margin) / cells / ext
    return [((cu + 0.5) / cells + u * k, (cv + 0.5) / cells + v * k) for u, v in zip(us, vs)]


def die(variant="d6", seed=0, colour="light", size=DIE):
    sides = int(variant[1:])
    faces = _polyhedron(sides)
    nums = _numbering(faces, sides)
    # turn it to rest on a face: the highest number up (a d4: the 4 down, as it is read by the face it sits on)
    top = faces[nums.index(sides)][0]
    faces = [(_turn(n, top, sides == 4), [_turn(p, top, sides == 4) for p in pts]) for n, pts in faces]
    r = max(max(abs(c) for c in p) for _, pts in faces for p in pts)
    s = size / 2 / (r if sides == 6 else max(math.sqrt(_dot(p, p)) for _, pts in faces for p in pts) * 0.8)
    if sides == 6:
        mat = "pips_ivory" if colour == "light" else "pips_red"
        cells = TX.PIP_CELLS
    else:
        mat = "numbers_ivory" if colour == "light" else "numbers_blue"
        cells = TX.NUMBER_CELLS
    m = Mesh()
    for (n, pts), k in zip(faces, nums):
        p = [tuple(c * s for c in q) for q in pts]
        m.poly(p, mat, outward=(0.0, 0.0, 0.0), uvs=_cell_uvs(p, n, k - 1, cells))
    lo = min(q[1] for _, pts in faces for q in pts) * s
    model = _model(f"tabletop_die_{variant}_{colour}", kind="die", sides=sides,
                   faces=[{"number": k, "normal": list(n)} for (n, _), k in zip(faces, nums)],
                   resting=-lo)
    model.add("die", m)
    return model


def face_up(model, matrix=None):
    """The number on top of a die model turned by a 4x4 matrix (its rotation is all that counts): the face
    whose normal points most nearly up (for a d4, the one most nearly down: its number is the one on the
    bottom face, as a d4 is read by the face it rests on, numbered here that way)."""
    best, val = None, -9.0
    sign = -1.0 if model.meta.get("sides") == 4 else 1.0
    for f in model.meta["faces"]:
        n = f["normal"]
        if matrix is not None:
            n = [sum(matrix[i][j] * n[j] for j in range(3)) for i in range(3)]
        if n[1] * sign > val:
            best, val = f["number"], n[1] * sign
    return best


def die_clips(variant="d6", seed=0, colour="light"):
    """idle, and roll: a tumble that ends at rest (rigid frames of the whole die)."""
    m = die(variant, seed, colour)
    frames = []
    for i in range(12):
        t = i / 11
        r = (1 - t) ** 2
        mm = _model(m.name)
        mm.meta = dict(m.meta)
        mm.add("die", m.parts["die"].mesh, offset=(0.0, m.meta["resting"] + 0.03 * r * abs(math.sin(t * 9)), 0.0),
               rot=(r * 7.0 + seed, r * 4.0, r * 5.0))
        frames.append(mm)
    rest = _model(m.name)
    rest.meta = dict(m.meta)
    rest.add("die", m.parts["die"].mesh, offset=(0.0, m.meta["resting"], 0.0))
    return {"idle": {"models": [rest], "fps": 1, "loop": True, "rigid": True},
            "roll": {"models": frames, "fps": 16, "loop": False, "rigid": True}}


# --------------------------------------------------------------------------- chess and draughts

CHESS_STYLES = {"wood": ("maple", "ebony"), "marble": ("marble_white", "marble_black"),
                "plastic": ("plastic_white", "plastic_black")}
CHESS = ["pawn", "rook", "knight", "bishop", "queen", "king"]
CHESS_HEIGHT = {"pawn": 0.05, "rook": 0.058, "knight": 0.065, "bishop": 0.072, "queen": 0.085, "king": 0.095}


def _base_profile(r, h):
    """The foot of a chess piece: a stepped base of radius r, h tall."""
    return [(r, 0.0), (r, h * 0.25), (r * 0.9, h * 0.35), (r * 0.92, h * 0.5), (r * 0.7, h * 0.7), (r * 0.55, h)]


def _permute(mesh):
    """Turn a mesh built with prism() in (forward, along, up) = (x, y, z) into (x across, y up, z forward)."""
    out = Mesh()
    out.merge(mesh, [[0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]])
    return out


def chess(variant="pawn", seed=0, side="light", style="wood"):
    mat = CHESS_STYLES[style][0 if side == "light" else 1]
    h = CHESS_HEIGHT[variant]
    r = 0.0145 if variant != "pawn" else 0.012
    rim = "brass" if style == "wood" else mat
    m = Mesh()
    base = _base_profile(r, h * 0.22)
    if variant == "pawn":
        prof = base + [(r * 0.35, h * 0.62), (r * 0.62, h * 0.66), (r * 0.62, h * 0.7), (r * 0.3, h * 0.72)]
        m.merge(lathe(prof, 14, mat))
        m.merge(sphere(r * 0.55, mat, 6, 12, center=(0.0, h - r * 0.55, 0.0)))
    elif variant == "rook":
        prof = base + [(r * 0.62, h * 0.8), (r * 0.8, h * 0.82), (r * 0.8, h)]
        m.merge(lathe(prof, 16, mat))
        for k in range(5):                       # battlements
            a = 2 * math.pi * k / 5
            m.merge(box(r * 0.3, h * 0.12, r * 0.22, mat, center=(math.cos(a) * r * 0.66, h + h * 0.06,
                                                                     math.sin(a) * r * 0.66)))
    elif variant == "bishop":
        prof = base + [(r * 0.36, h * 0.55), (r * 0.6, h * 0.58), (r * 0.6, h * 0.62), (r * 0.42, h * 0.64),
                       (r * 0.55, h * 0.78), (r * 0.42, h * 0.9), (r * 0.12, h * 0.96), (0.0, h * 0.97)]
        m.merge(lathe(prof, 14, mat))
        m.merge(sphere(r * 0.16, mat, 4, 8, center=(0.0, h * 0.99, 0.0)))
        m.merge(box(r * 0.08, h * 0.16, r * 0.9, "ebony" if side == "light" else "maple",
                    center=(r * 0.22, h * 0.8, 0.0)))
    elif variant in ("queen", "king"):
        prof = base + [(r * 0.36, h * 0.62), (r * 0.66, h * 0.66), (r * 0.66, h * 0.7), (r * 0.4, h * 0.72),
                       (r * 0.7, h * 0.86), (r * 0.5, h * 0.9)]
        m.merge(lathe(prof, 16, mat))
        if variant == "queen":
            for k in range(8):
                a = 2 * math.pi * k / 8
                m.merge(sphere(r * 0.12, rim, 3, 6, center=(math.cos(a) * r * 0.58, h * 0.92, math.sin(a) * r * 0.58)))
            m.merge(sphere(r * 0.2, mat, 4, 8, center=(0.0, h * 0.96, 0.0)))
        else:
            m.merge(cylinder(r * 0.42, r * 0.3, h * 0.06, mat, 12, center=(0.0, h * 0.93, 0.0)))
            m.merge(box(r * 0.16, h * 0.1, r * 0.16, rim, center=(0.0, h * 1.0, 0.0)))
            m.merge(box(r * 0.42, r * 0.14, r * 0.16, rim, center=(0.0, h * 1.0, 0.0)))
    elif variant == "knight":
        m.merge(lathe(base + [(r * 0.62, h * 0.3)], 16, mat))
        s = h / 0.065                                    # a horse's head, side on, facing +z
        head = [(-0.008, 0.018), (0.006, 0.018), (0.004, 0.03), (0.012, 0.042), (0.018, 0.046), (0.019, 0.051),
                (0.009, 0.055), (0.004, 0.064), (0.0, 0.059), (-0.006, 0.062), (-0.012, 0.054),
                (-0.013, 0.04), (-0.011, 0.028)]
        outline = [(f * s, u * s) for f, u in head]
        m.merge(_permute(prism(outline, -r * 0.42, r * 0.42, mat, bottom=True)))
        m.merge(_permute(prism([(f * s, u * s) for f, u in [(-0.012, 0.03), (-0.006, 0.06), (-0.009, 0.06),
                                                            (-0.015, 0.032)]],
                               -r * 0.14, r * 0.14, "ebony" if side == "light" else "maple", bottom=True)))
    model = _model(f"tabletop_chess_{variant}_{side}_{style}", kind="piece", piece=variant, side=side)
    model.add("piece", m)
    return model


def draughts(variant="man", seed=0, side="light"):
    mat = "maple" if side == "light" else "mahogany"
    r, h = 0.016, 0.0065
    m = Mesh()
    layers = 2 if variant == "king" else 1
    for k in range(layers):
        y0 = k * h
        prof = [(r, y0), (r, y0 + h * 0.8), (r * 0.94, y0 + h), (r * 0.6, y0 + h), (r * 0.56, y0 + h * 0.85),
                (r * 0.4, y0 + h * 0.85)]
        m.merge(lathe(prof, 20, mat))
    if variant == "king":
        m.merge(cylinder(r * 0.36, r * 0.3, h * 0.25, "gold", 10, center=(0.0, layers * h - h * 0.05, 0.0)))
    model = _model(f"tabletop_draughts_{variant}_{side}", kind="piece", piece=variant, side=side)
    model.add("piece", m)
    return model


def stone(variant="white", seed=0):
    m = sphere(0.011, f"stone_{variant}", 4, 14, stretch=(1.0, 0.38, 1.0), center=(0.0, 0.0042, 0.0))
    model = _model(f"tabletop_stone_{variant}", kind="piece")
    model.add("stone", m)
    return model


PIECES = ["meeple", "pawn", "cube", "disc", "cone"]


def piece(variant="meeple", seed=0, colour="red"):
    mat = f"plastic_{colour}"
    m = Mesh()
    if variant == "meeple":
        s = 0.016
        out = [(-0.5, 0.0), (-0.18, 0.0), (0.0, 0.22), (0.18, 0.0), (0.5, 0.0), (0.5, 0.08), (0.24, 0.45),
               (0.5, 0.58), (0.52, 0.66), (0.2, 0.7), (0.22, 0.86), (0.0, 1.0), (-0.22, 0.86), (-0.2, 0.7),
               (-0.52, 0.66), (-0.5, 0.58), (-0.24, 0.45), (-0.5, 0.08)]
        pts = [(u * s, v * s) for u, v in out]
        # prism() takes the outline in (x, z): build it lying down then stand it up
        flat = prism([(x, -y) for x, y in pts], -0.0035, 0.0035, mat, bottom=True)
        m.merge(flat, [[1.0, 0.0, 0.0, 0.0], [0.0, 0.0, -1.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]])
    elif variant == "pawn":
        m.merge(lathe([(0.008, 0.0), (0.008, 0.002), (0.004, 0.012), (0.003, 0.016)], 14, mat))
        m.merge(sphere(0.0045, mat, 5, 10, center=(0.0, 0.019, 0.0)))
    elif variant == "cube":
        m.merge(box(0.01, 0.01, 0.01, mat, center=(0.0, 0.005, 0.0)))
    elif variant == "disc":
        m.merge(cylinder(0.009, 0.009, 0.004, mat, 16, center=(0.0, 0.002, 0.0)))
    else:
        m.merge(cylinder(0.007, 0.0005, 0.018, mat, 12, center=(0.0, 0.009, 0.0)))
    model = _model(f"tabletop_piece_{variant}_{colour}", kind="piece")
    model.add("piece", m)
    return model


# --------------------------------------------------------------------------- boards

BOARDS = ["chess", "draughts", "go", "track", "hex"]


def board(variant="chess", seed=0):
    """A board on the table, its top at meta["top"] (y), centred on the origin."""
    size = {"chess": 8 * SQUARE / (1 - 2 * TX.BOARD_BORDER), "draughts": 0.4 / (1 - 2 * TX.BOARD_BORDER),
            "go": 0.45, "track": 0.5, "hex": 0.5}[variant]
    thick = 0.03 if variant == "go" else 0.012
    top = {"chess": "chess_board", "draughts": "draughts_board", "go": "go_board", "track": "track_board",
           "hex": "hex_board"}[variant]
    side = "maple" if variant == "go" else "walnut"
    m = box(size, thick, size, {"top": top, "default": side, "bottom": "cork"}, center=(0.0, thick / 2, 0.0))
    if variant == "go":
        for x in (-1, 1):
            for z in (-1, 1):
                m.merge(cylinder(0.02, 0.016, 0.04, "maple", 10, center=(x * size * 0.36, -0.02, z * size * 0.36)))
    squares = []
    if variant in ("chess", "draughts"):
        inner = size * (1 - 2 * TX.BOARD_BORDER)
        sq = inner / 8
        squares = [[round(-inner / 2 + sq * (c + 0.5), 5), thick, round(-inner / 2 + sq * (r + 0.5), 5)]
                   for r in range(8) for c in range(8)]
    elif variant == "go":
        inner = size * (1 - 2 * TX.BOARD_BORDER)
        st = inner / 18
        squares = [[round(-inner / 2 + st * c, 5), thick, round(-inner / 2 + st * r, 5)]
                   for r in range(19) for c in range(19)]
    elif variant == "track":
        c = size * 0.13
        s = (size - 2 * c) / 9
        h = size / 2
        path = [(h - c / 2, h - c / 2)]
        path += [(h - c - s * (k + 0.5), h - c / 2) for k in range(9)]
        path += [(-h + c / 2, h - c / 2)]
        path += [(-h + c / 2, h - c - s * (k + 0.5)) for k in range(9)]
        path += [(-h + c / 2, -h + c / 2)]
        path += [(-h + c + s * (k + 0.5), -h + c / 2) for k in range(9)]
        path += [(h - c / 2, -h + c / 2)]
        path += [(h - c / 2, -h + c + s * (k + 0.5)) for k in range(9)]
        squares = [[round(x, 5), thick, round(z, 5)] for x, z in path]
    model = _model(f"tabletop_board_{variant}", kind="board", top=thick, size=size, squares=squares)
    model.add("board", m)
    return model


HEX_R = 0.05                  # a hex tile's corner radius


def hex_tile(variant="grass", seed=0, radius=HEX_R):
    import random
    rng = random.Random(f"hex-{variant}-{seed}")
    h = 0.006
    corners = [(math.cos(math.pi / 6 + k * math.pi / 3) * radius, math.sin(math.pi / 6 + k * math.pi / 3) * radius)
               for k in range(6)]
    m = prism(corners, 0.0, h, {"top": f"hex_{variant}", "side": "cork", "bottom": "cork"}, bottom=True)
    lift = 0.0

    def spot():
        while True:
            x, z = rng.uniform(-0.6, 0.6) * radius, rng.uniform(-0.6, 0.6) * radius
            if math.hypot(x, z) < radius * 0.62:
                return x, z
    if variant == "forest":
        for _ in range(7):
            x, z = spot()
            t = rng.uniform(0.012, 0.02)
            m.merge(cylinder(0.0015, 0.0015, t * 0.3, "walnut", 5, center=(x, h + t * 0.15, z)))
            m.merge(cylinder(t * 0.38, 0.0004, t, "plastic_green", 7, center=(x, h + t * 0.3 + t / 2, z)))
    elif variant == "hills":
        for _ in range(3):
            x, z = spot()
            m.merge(sphere(radius * rng.uniform(0.22, 0.32), "hex_hills", 3, 8, center=(x, h, z), hemisphere=True,
                           stretch=(1.0, 0.45, 1.0)))
    elif variant == "mountain":
        for k in range(3):
            x, z = spot() if k else (0.0, 0.0)
            t = radius * (0.7 if k == 0 else rng.uniform(0.35, 0.5))
            m.merge(cylinder(t * 0.55, 0.0005, t, "hex_mountain", 6, center=(x, h + t / 2, z)))
            lift = max(lift, t)
    elif variant == "field":
        for k in range(4):
            m.merge(box(radius * 1.2, 0.0015, radius * 0.06, "hex_field",
                        center=(0.0, h + 0.00075, -radius * 0.45 + k * radius * 0.3)))
    elif variant == "desert":
        for _ in range(2):
            x, z = spot()
            m.merge(sphere(radius * 0.25, "hex_desert", 3, 8, center=(x, h, z), hemisphere=True,
                           stretch=(1.4, 0.3, 0.8)))
    elif variant == "snow":
        for _ in range(2):
            x, z = spot()
            m.merge(cylinder(radius * 0.18, 0.0005, radius * 0.4, "hex_snow", 6, center=(x, h + radius * 0.2, z)))
    model = _model(f"tabletop_hex_{variant}", kind="tile", radius=radius, top=h,
                   corners=[[round(x, 5), round(z, 5)] for x, z in corners])
    model.add("tile", m)
    return model


# --------------------------------------------------------------------------- cards, tokens, timer, table

CARD_W, CARD_H, CARD_T = 0.063, 0.088, 0.0003


def card(variant="face", seed=0, count=52):
    """A playing card lying face up (face), face down (back), or a squared-up deck of count cards (deck,
    face down)."""
    t = CARD_T * (count if variant == "deck" else 1)
    top = "card_face" if variant == "face" else "card_back"
    bottom = "card_back" if variant == "face" else "card_face"
    m = box(CARD_W, t, CARD_H, {"top": top, "bottom": bottom, "default": "card_edge"}, center=(0.0, t / 2, 0.0))
    model = _model(f"tabletop_card_{variant}", kind="card", top=t)
    model.add("card", m)
    return model


TOKENS = ["coin", "chip_red", "chip_blue", "chip_green", "chip_black", "stack"]


def token(variant="coin", seed=0, count=8):
    import random
    rng = random.Random(f"token-{seed}")
    m = Mesh()
    if variant == "coin":
        m.merge(cylinder(0.012, 0.012, 0.002, "gold", 18, center=(0.0, 0.001, 0.0)))
    elif variant == "stack":
        for k in range(count):
            col = TX.CHIPS[rng.randrange(4)] if k else "red"
            m.merge(cylinder(0.0195, 0.0195, 0.0033, f"chip_{col}", 18,
                             center=(rng.uniform(-0.0008, 0.0008), 0.00165 + k * 0.0033, rng.uniform(-0.0008, 0.0008))))
    else:
        m.merge(cylinder(0.0195, 0.0195, 0.0033, variant, 18, center=(0.0, 0.00165, 0.0)))
    model = _model(f"tabletop_token_{variant}", kind="token")
    model.add("token", m)
    return model


def timer(variant="sand", seed=0):
    m = Mesh()
    for y in (0.0, 0.085):
        m.merge(cylinder(0.022, 0.022, 0.006, "walnut", 12, center=(0.0, y + 0.003, 0.0)))
    for k in range(3):
        a = 2 * math.pi * k / 3
        m.merge(cylinder(0.002, 0.002, 0.08, "walnut", 6, center=(math.cos(a) * 0.018, 0.046, math.sin(a) * 0.018)))
    m.merge(lathe([(0.012, 0.006), (0.013, 0.02), (0.002, 0.046), (0.013, 0.072), (0.012, 0.085)], 12, "glass"))
    m.merge(lathe([(0.011, 0.007), (0.0105, 0.018), (0.0, 0.026)], 12, "sand"))
    m.merge(lathe([(0.004, 0.058), (0.007, 0.062), (0.0, 0.066)], 10, "sand"))
    model = _model("tabletop_timer", kind="prop")
    model.add("timer", m)
    return model


FELTS = ["green", "red", "blue", "black"]


def table(variant="green", seed=0, width=1.4, depth=0.9):
    m = Mesh()
    top = 0.76
    m.merge(box(width, 0.03, depth, {"top": f"felt_{variant}", "default": "walnut"}, center=(0.0, top - 0.015, 0.0)))
    rail = 0.05
    for z in (-1, 1):
        m.merge(box(width + 2 * rail, 0.03, rail, "walnut", center=(0.0, top + 0.012, z * (depth / 2 + rail / 2))))
    for x in (-1, 1):
        m.merge(box(rail, 0.03, depth, "walnut", center=(x * (width / 2 + rail / 2), top + 0.012, 0.0)))
    for x in (-1, 1):
        for z in (-1, 1):
            m.merge(box(0.06, top - 0.03, 0.06, "walnut", center=(x * (width / 2 - 0.06), (top - 0.03) / 2,
                                                                  z * (depth / 2 - 0.06))))
    model = _model(f"tabletop_table_{variant}", kind="furniture", top=top, width=width, depth=depth)
    model.add("table", m)
    return model


# --------------------------------------------------------------------------- sets

CHESS_BACK = ["rook", "knight", "bishop", "queen", "king", "bishop", "knight", "rook"]


def chess_set(variant="wood", seed=0):
    """A chess board with all 32 pieces in place: light on the +z side (rows 6 and 7 of meta squares),
    knights facing the other side."""
    b = board("chess")
    scene = asm.scene(f"tabletop_chess_set_{variant}", LAYOUT, kind="set", squares=b.meta["squares"],
                      top=b.meta["top"])
    asm.place(scene, b, name="board")
    cache = {}
    sq = b.meta["squares"]
    for side, back, front, turn in (("dark", 0, 1, 0.0), ("light", 7, 6, math.pi)):
        for c in range(8):
            for row, kind in ((back, CHESS_BACK[c]), (front, "pawn")):
                key = (kind, side)
                if key not in cache:
                    cache[key] = chess(kind, seed, side, variant)
                x, y, z = sq[row * 8 + c]
                asm.place(scene, cache[key], (x, y, z), turn=turn, name=f"{side}_{kind}_{row}_{c}")
    return scene


def draughts_set(variant="wood", seed=0):
    """A draughts board with 12 men a side on the dark squares (light on the +z side)."""
    b = board("draughts")
    scene = asm.scene("tabletop_draughts_set", LAYOUT, kind="set", squares=b.meta["squares"], top=b.meta["top"])
    asm.place(scene, b, name="board")
    men = {s: draughts("man", seed, s) for s in ("light", "dark")}
    sq = b.meta["squares"]
    for r in range(8):
        for c in range(8):
            if (r + c) % 2 == 1 and (r < 3 or r > 4):
                side = "dark" if r < 3 else "light"
                asm.place(scene, men[side], tuple(sq[r * 8 + c]), name=f"{side}_{r}_{c}")
    return scene


register("tabletop", "die", die, ["d4", "d6", "d8", "d10", "d12", "d20"], ("tabletop", "dice", "prop"), LAYOUT,
         clips=die_clips, doc="dice from d4 to d20, numbered so opposite faces add up; meta faces gives each "
                              "face's number and normal",
         params={"colour": Param("light", doc="light (ivory) or dark (red pips, blue numbers)",
                                 choices=["light", "dark"])})
register("tabletop", "chess", chess, CHESS, ("tabletop", "chess", "piece"), LAYOUT,
         doc="turned chess pieces at tournament size",
         params={"side": Param("light", choices=["light", "dark"]),
                 "style": Param("wood", choices=list(CHESS_STYLES))})
register("tabletop", "draughts", draughts, ["man", "king"], ("tabletop", "draughts", "piece"), LAYOUT,
         params={"side": Param("light", choices=["light", "dark"])})
register("tabletop", "stone", stone, ["white", "black"], ("tabletop", "go", "piece"), LAYOUT)
register("tabletop", "piece", piece, PIECES, ("tabletop", "piece"), LAYOUT,
         doc="plastic playing pieces: meeples, pawns, cubes, discs and cones",
         params={"colour": Param("red", choices=list(TX.PLASTICS))})
register("tabletop", "board", board, BOARDS, ("tabletop", "board"), LAYOUT,
         doc="game boards; meta squares gives each square's (or point's) centre on top")
register("tabletop", "hex_tile", hex_tile, TX.HEX_TERRAINS, ("tabletop", "hex", "tile", "terrain"), LAYOUT,
         params={"radius": Param(HEX_R, 0.02, 0.2, "corner radius in metres")})
register("tabletop", "card", card, ["face", "back", "deck"], ("tabletop", "card"), LAYOUT,
         params={"count": Param(52, 1, 120, "cards in a deck")})
register("tabletop", "token", token, TOKENS, ("tabletop", "token", "prop"), LAYOUT,
         params={"count": Param(8, 1, 40, "chips in a stack")})
register("tabletop", "timer", timer, ["sand"], ("tabletop", "prop"), LAYOUT)
register("tabletop", "table", table, FELTS, ("tabletop", "furniture", "table"), LAYOUT,
         params={"width": Param(1.4, 0.6, 3.0, "metres"), "depth": Param(0.9, 0.5, 2.0, "metres")})
register("tabletop", "chess_set", chess_set, list(CHESS_STYLES), ("tabletop", "chess", "set", "prefab"), LAYOUT)
register("tabletop", "draughts_set", draughts_set, ["wood"], ("tabletop", "draughts", "set", "prefab"), LAYOUT)
