"""Castles: walkable, generated from plans (procibattle.plan) and built by
the walkable kit, in the "rustic" atlas so a castle matches the village
round it.

  castle     fort (a tower keep, four corner towers), castle (a hall keep,
             a tower in the middle of the back wall) and fortress (bigger,
             towers in the middle of three walls, more buildings in the
             bailey)
  keep       the keep alone: hall (a great hall, a solar and a chapel over
             cellars and cells) or tower (a square tower keep)
  tower      one wall tower: three storeys on a spiral stair, battlements
  gatehouse  a gate passage with a portcullis and gates between guardrooms,
             the winch room over it, battlements on top

Everything is on the 2 m grid; storeys are 3.5 m, so the wall walk (7 m up)
is level with the second storey of the towers and the top of the
gatehouse, and the towers have doors onto it. The keep stands at the back
of the bailey, its door toward the gate; it has two basements: cellars,
and under them the dungeon (cells behind doors of bars, an interrogation
room, a guardroom). Its treasury is behind a secret door (a bookcase that
swings), and a secret door in the cellar opens on a tunnel that runs out
under the walls to a ladder and a hatch in the ground outside. The
buildings in the bailey are the walkable kit's medieval ones, placed with
their doors to the yard and a clear way from the gate to every door.

The portcullis rises, the gates and every door open (joints, the "open"
clip). Parts are grouped by component ("keep/f1_walls", "tower2/f2_door_3",
"gate/f0_portcullis", "yard0_smithy/f0_walls") and named by storey, so
cutaway_floor works across the castle (-1, -2 for the basements). meta:
"site" (the grid: size, the bailey, wall-walk cells, each component's
cells and doors), "components", "spots" (all of them in castle space:
entrance, keeper, beds, seats, loot, prisoner, guard posts on the walls...),
"secret" (the hidden doors, the tunnel and its exit) and "gate".
"""

import math
import random

from .. import assembly as asm
from .. import plan as P
from ..mesh import Mesh, box, compose, flat_poly, rot_y, translate
from ..registry import Param, register
from . import houses as H
from . import interiors as I
from . import walkable as W

LAYOUT = "rustic"
C = P.C
STOREY = 3.5
WALK = 2 * STOREY        # the wall walk is level with the towers' second storey
T = W.T
STONE = "ashlar"

VARIANTS = {
    "fort": {"size": (18, 17), "mid": "", "keep": "tower_keep", "yard": ["smithy", "cottage"]},
    "castle": {"size": (22, 19), "mid": "n", "keep": "keep", "yard": ["chapel", "smithy", "barn", "longhouse"]},
    "fortress": {"size": (28, 24), "mid": "nwe", "keep": "keep",
                 "yard": ["chapel", "smithy", "barn", "longhouse", "tavern", "market_hall"]},
}
TOWER_ROOMS = [["guardroom"], ["armory", "barracks", "store"], ["guardroom", "barracks"]]
SIDE_TURN = {"s": 0.0, "e": math.pi / 2, "n": math.pi, "w": -math.pi / 2}  # a building's front toward the side


def _rng(*key):
    return random.Random("castle-" + "-".join(str(k) for k in key))


# --------------------------------------------------------------------------- the grid

def _turn_cells(cols, rows, turn):
    """(width, depth) on the site of a block cols x rows turned by `turn`, and
    a function from its own cells (and sides) to the block's offsets."""
    q = round(turn / (math.pi / 2)) % 4
    if q == 0:
        return cols, rows, lambda i, j: (i, j)
    if q == 2:
        return cols, rows, lambda i, j: (cols - 1 - i, rows - 1 - j)
    if q == 1:  # +z toward +x
        return rows, cols, lambda i, j: (j, cols - 1 - i)
    return rows, cols, lambda i, j: (rows - 1 - j, i)


ROT_SIDE = {0: {"n": "n", "s": "s", "e": "e", "w": "w"}, 1: {"s": "e", "e": "n", "n": "w", "w": "s"},
            2: {"n": "s", "s": "n", "e": "w", "w": "e"}, 3: {"s": "w", "w": "n", "n": "e", "e": "s"}}


def _rot_side(side, turn):
    return ROT_SIDE[round(turn / (math.pi / 2)) % 4][side]


class Site:
    """The castle's grid: the curtain is a ring of cells round the bailey,
    columns 0..cols-1, rows 0..rows-1 (+z, the gate, is the last row)."""

    def __init__(self, cols, rows):
        self.cols, self.rows = cols, rows
        self.taken = {}   # cell -> component name

    def x(self, i):
        return (i - self.cols / 2 + 0.5) * C

    def z(self, j):
        return (j - self.rows / 2 + 0.5) * C

    def ring(self, c):
        i, j = c
        return (0 <= i < self.cols and 0 <= j < self.rows) and (i in (0, self.cols - 1) or j in (0, self.rows - 1))

    def bailey(self, c):
        return 1 <= c[0] <= self.cols - 2 and 1 <= c[1] <= self.rows - 2

    def block(self, i0, j0, w, d):
        return [(i, j) for j in range(j0, j0 + d) for i in range(i0, i0 + w)]

    def centre(self, i0, j0, w, d):
        """The world (x, z) of the middle of a block."""
        return (i0 + w / 2 - self.cols / 2) * C, (j0 + d / 2 - self.rows / 2) * C

    def free_yard(self):
        return {(i, j) for j in range(1, self.rows - 1) for i in range(1, self.cols - 1) if (i, j) not in self.taken}

    def reach(self, start, cells):
        seen, todo = set(start) & cells, list(set(start) & cells)
        while todo:
            i, j = todo.pop()
            for dx, dz in P.SIDES.values():
                n = (i + dx, j + dz)
                if n in cells and n not in seen:
                    seen.add(n)
                    todo.append(n)
        return seen


# --------------------------------------------------------------------------- plans

def tower_plan(seed, ground, upper, name="tower", rooms=None):
    """A 4 x 4 tower: three storeys on a spiral stair and a deck. ground: the
    (cell, side) of its door at the foot (or None); upper: [(cell, side)] of
    doors onto the wall walk on the second storey."""
    for attempt in range(80):
        rng = random.Random(f"tower-{name}-{seed}-{attempt}")
        p = P.Plan(4, 4, [STOREY, STOREY, STOREY, 2.0], name)
        kinds = rooms or [rng.choice(k) for k in TOWER_ROOMS]
        for f, kind in enumerate(kinds + ["deck"]):
            p.rooms.append(P.Room(len(p.rooms), f, kind, (0, 0, 4, 4)))
        for f, doors in ((0, [ground] if ground else []), (2, upper)):
            for c, side in doors:
                p.doors.append({"floor": f, "cell": c, "side": side, "rooms": (p.room_at(f, c).id, None)})
        if not ground:  # reached from the walls: the first door is the way in
            p.doors.sort(key=lambda d: d["floor"])
        if not P.fill(p, {"link": "spiral", "windows": 0.2, "ground_windows": 0.0}, rng, entry=p.rooms[0]):
            continue
        if all(tuple(d["cell"]) not in (p.holes(d["floor"]) | p.stairs(d["floor"])) for d in p.doors):
            return p
    raise ValueError(f"no tower plan for {name!r}")


def gatehouse_plan(seed, name="gatehouse", walk=True):
    """A 6 x 4 gatehouse (its outside the +z side): a passage through the
    middle two columns between guardrooms, the winch room over it, a deck on
    top (open to the wall walks at its row 2 ends when `walk`)."""
    for attempt in range(80):
        rng = random.Random(f"gate-{name}-{seed}-{attempt}")
        p = P.Plan(6, 4, [STOREY, STOREY, 2.0], name)
        for kind, rect in (("guardroom", (0, 0, 2, 4)), ("passage", (2, 0, 4, 4)), ("guardroom", (4, 0, 6, 4))):
            p.rooms.append(P.Room(len(p.rooms), 0, kind, rect))
        p.rooms.append(P.Room(len(p.rooms), 1, "winch", (0, 0, 6, 4)))
        p.rooms.append(P.Room(len(p.rooms), 2, "deck", (0, 0, 6, 4)))
        passage = p.rooms[1]
        for i in (2, 3):
            p.doors.append({"floor": 0, "cell": (i, 3), "side": "s", "rooms": (passage.id, None), "kind": "gate"})
        for i in (2, 3):
            p.doors.append({"floor": 0, "cell": (i, 0), "side": "n", "rooms": (passage.id, None), "kind": "open"})
        if walk:
            for c, side in (((0, 2), "w"), ((5, 2), "e")):
                p.doors.append({"floor": 2, "cell": c, "side": side, "rooms": (p.rooms[-1].id, None), "kind": "open"})
        if not P.fill(p, {"link": "spiral", "windows": 0.0, "ground_windows": 0.0}, rng, entry=passage):
            continue
        if not any(c in p.stairs(0) for c in passage.cells):
            p.windows = [(f, c, s) for f, c, s in p.windows if f == 1]
            return p
    raise ValueError(f"no gatehouse plan for {name!r}")


def keep_plan(variant, seed, escape=("n", "w", "e")):
    """The keep's plan, with a secret door out of its first basement on the
    first of the `escape` sides that has a cellar wall free (or none)."""
    p = W.plan_for("castle", variant, seed)
    if not escape or p.base == 0:
        return p
    f = p.base - 1
    bad = p.reserved(f)
    for side in escape:
        edges = [(c, s) for c, s in p.outer_edges() if s == side and c not in bad
                 and p.room_at(f, c).kind not in P.BARRED | P.SECRET]
        if edges:
            mid = (p.cols - 1) / 2 if side in "ns" else (p.rows - 1) / 2
            edges.sort(key=lambda e: abs(e[0][0 if side in "ns" else 1] - mid))
            c, s = edges[0]
            p.doors.append({"floor": f, "cell": c, "side": s, "rooms": (p.room_at(f, c).id, None), "kind": "secret"})
            break
    return p


# --------------------------------------------------------------------------- pieces

def _gate_works(m, gplan, seed):
    """The gate in the gatehouse model: an arch over each end of the passage,
    a portcullis that rises and two gates that swing in."""
    x0 = gplan.x(2) - C / 2
    x1 = gplan.x(3) + C / 2
    zo = gplan.z(3) + C / 2         # the outer face
    zi = gplan.z(0) - C / 2         # the inner (bailey) face
    top = STOREY
    gh = 2.9
    arch = Mesh()
    for z, out in ((zo, 1), (zi, -1)):
        zc = z + out * T / 2
        arch.merge(box(x1 - x0, top - gh, T, STONE, center=((x0 + x1) / 2, (gh + top) / 2, zc)))
        for s in (-1, 1):  # the corbels that round the corners, and the jambs
            arch.merge(box(0.4, 0.4, T, STONE, center=((x0 if s < 0 else x1) - s * 0.2, gh - 0.2, zc)))
            arch.merge(box(0.3, gh, T + 0.1, STONE, center=((x0 if s < 0 else x1) - s * 0.15, gh / 2, zc)))
    m.add("f0_gate_arch", arch)
    asm.box_collider(m, "f0_gate_arch", (x0, gh, min(zo, zi) - T), (x1, top, max(zo, zi) + T))
    # the portcullis, just inside the outer arch, in a groove
    w = x1 - x0 - 0.6
    port = Mesh()
    for k in range(9):
        port.merge(box(0.1, gh, 0.1, "iron", center=(-w / 2 + k * w / 8, gh / 2, 0.0)))
    for k in range(6):
        port.merge(box(w, 0.1, 0.1, "iron", center=(0.0, 0.4 + k * (gh - 0.6) / 5, 0.0)))
    for k in range(9):
        port.merge(box(0.06, 0.25, 0.06, "iron", center=(-w / 2 + k * w / 8, -0.1, 0.0), top=(0.1, 0.1)))
    m.add("f0_portcullis", port, ((x0 + x1) / 2, 0.15, zo - 0.45))
    H.joint(m, "f0_portcullis", "y", 0.0, gh - 0.3, kind="slide")
    # the gates, hinged on the jambs, swinging into the passage
    half = (x1 - x0 - 0.6) / 2
    for s, part in ((-1, "f0_gate_left"), (1, "f0_gate_right")):
        leaf = Mesh()
        cx = -s * half / 2
        leaf.merge(box(half - 0.02, gh - 0.1, 0.12, {"front": "door_plank", "back": "door_plank",
                                                     "default": "dark_wood"}, center=(cx, (gh - 0.1) / 2, 0.0)))
        for y in (0.6, gh - 0.8):
            leaf.merge(box(half - 0.1, 0.12, 0.05, "iron", center=(cx, y, 0.08)))
        hx = x0 + 0.3 if s < 0 else x1 - 0.3
        m.add(part, leaf, (hx, 0.02, zo - 1.0))
        H.joint(m, part, "y", 0.0, 1.6 * -s)
    m.meta.setdefault("gate", {}).update(portcullis="f0_portcullis", gates=["f0_gate_left", "f0_gate_right"],
                                         width=round(x1 - x0, 2), height=gh)


def _wall_runs(site, walk):
    """Straight runs of wall-walk cells: (cells, side out)."""
    runs = []
    cols, rows = range(site.cols), range(site.rows)
    for side, cells in (("n", [(i, 0) for i in cols]), ("s", [(i, site.rows - 1) for i in cols]),
                        ("w", [(0, j) for j in rows]), ("e", [(site.cols - 1, j) for j in rows])):
        run = []
        for c in cells + [None]:
            if c is not None and c in walk:
                run.append(c)
            elif run:
                runs.append((run, side))
                run = []
    return runs


def curtain(site, walk, out, seed):
    """The curtain walls: solid masonry under a 2 m wall walk, battlements on
    the outside, a low wall on the inside, arrow slits."""
    m = Mesh()
    walk = set(walk)
    for run, side in _wall_runs(site, walk):
        xs = [site.x(c[0]) for c in run]
        zs = [site.z(c[1]) for c in run]
        lo = (min(xs) - C / 2, -0.3, min(zs) - C / 2)
        hi = (max(xs) + C / 2, WALK, max(zs) + C / 2)
        # the masonry sits 3 cm inside its cells, so towers and halls built
        # against it show their own faces rather than fighting it
        m.merge(box(hi[0] - lo[0] - 0.06, hi[1] - lo[1], hi[2] - lo[2] - 0.06, {"top": "flagstone", "default": STONE},
                    center=((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2)))
        asm.box_collider(out, "walls", lo, hi)
        inner = P.OPPOSITE[side]
        dx, dz = P.SIDES[side]
        for k, c in enumerate(run):
            cx, cz = site.x(c[0]), site.z(c[1])
            for s_, height in ((side, None), (inner, 0.9)):
                n = (c[0] + P.SIDES[s_][0], c[1] + P.SIDES[s_][1])
                if n in walk or site.taken.get(n, "").startswith(("tower", "gate")):
                    continue
                ex, ez = cx + P.SIDES[s_][0] * C / 2, cz + P.SIDES[s_][1] * C / 2
                mat = compose(translate(ex, WALK, ez), rot_y(W.TURN[s_]))
                if height is None:
                    W._parapet(m, mat, STONE)
                    W._box_world(out, "walls", mat, (-1.0, WALK, 0.0), (1.0, WALK + 1.0, W.PARAPET))
                else:
                    m.merge(box(2.0, height, 0.3, STONE, center=(0.0, height / 2, 0.15)).transformed(mat))
                    W._box_world(out, "walls", mat, (-1.0, WALK, 0.0), (1.0, WALK + height, 0.3))
            if k % 2 == 1:  # arrow slits in the outer face
                H.decal(m, (cx + dx * C / 2, 4.5, cz + dz * C / 2), (dx, dz), 0.16, 1.1, "gunmetal")
    return m


def ground(site, apron, path, skip=()):
    """The bailey (dirt, a cobbled way from the gate to the keep) and the
    land round the castle (grass), just under the floors (y = -0.03), less
    the cells in skip (over basements, the tunnel's hatch)."""
    m = Mesh()
    y = -0.03
    for j in range(-apron, site.rows + apron):
        for i in range(-apron, site.cols + apron):
            c = (i, j)
            if c in skip:
                continue
            mat = "cobble" if c in path else "dirt" if site.bailey(c) else "grass"
            x, z = site.x(i), site.z(j)
            flat_poly([(x - C / 2, z - C / 2), (x + C / 2, z - C / 2), (x + C / 2, z + C / 2), (x - C / 2, z + C / 2)],
                      y, mat, cell=C, mesh=m)
    return m


def tunnel(site, cells, out, depth, seed):
    """The escape tunnel: a passage `depth` down along cells (the first beside
    the keep's secret door), a ladder up the last to a hatch in the ground."""
    m = Mesh()
    y = -depth
    hgt = 2.6
    cellset = set(cells)
    for c in cells:
        x, z = site.x(c[0]), site.z(c[1])
        flat_poly([(x - C / 2, z - C / 2), (x + C / 2, z - C / 2), (x + C / 2, z + C / 2), (x - C / 2, z + C / 2)],
                  y, "flagstone_dark", cell=C, mesh=m)
        top = 0.0 if c == cells[-1] else y + hgt
        if c != cells[-1]:
            flat_poly([(x - C / 2, z - C / 2), (x + C / 2, z - C / 2), (x + C / 2, z + C / 2),
                       (x - C / 2, z + C / 2)], top, "dungeon_wall", cell=C, up=False, mesh=m)
        for side, (dx, dz) in P.SIDES.items():
            n = (c[0] + dx, c[1] + dz)
            if n in cellset:
                continue
            if c == cells[0] and side == _toward_keep(cells):
                continue  # the keep's secret door
            mat = compose(translate(x + dx * C / 2, y, z + dz * C / 2), rot_y(W.TURN[P.OPPOSITE[side]]))
            piece = Mesh()
            I._run(piece, -1.0, 1.0, 0.0, top - y, "dungeon_wall")
            m.merge(piece.transformed(mat))
            W._box_world(out, "b1_tunnel", mat, (-1.0, 0.0, -T), (1.0, top - y, 0.0))
    end = cells[-1]
    x, z = site.x(end[0]), site.z(end[1])
    back = _toward_keep(cells)
    # the ladder against the far wall, up to the hatch
    lad = I.stairs("ladder", seed, depth)
    far = P.OPPOSITE[back]
    fx, fz = P.SIDES[far]
    ex, ez = x + fx * C / 2, z + fz * C / 2
    asm.place(out, lad, (ex, y, ez), W.RISE[far], "b1_tunnel_ladder")
    hatch = box(1.9, 0.08, 1.9, {"top": "trapdoor", "default": "dark_wood"}, center=(0.0, 0.0, 0.95))
    out.add("tunnel_hatch", hatch, (x, -0.02, z - 0.95))
    H.joint(out, "tunnel_hatch", "x", 0.0, -1.7)
    return m


def _toward_keep(cells):
    """The side of the tunnel's first cell that the keep is on."""
    a, b = cells[0], cells[1]
    return {(0, -1): "s", (0, 1): "n", (1, 0): "w", (-1, 0): "e"}[(b[0] - a[0], b[1] - a[1])]


# --------------------------------------------------------------------------- the whole castle

def _turn_pt(x, z, turn):
    """A point of a model turned by `turn` about y (as asm.place turns it)."""
    c, s = math.cos(turn), math.sin(turn)
    return x * c + z * s, -x * s + z * c


def _spots_into(dst, src, pos, turn):
    for name, pts in src.items():
        for x, y, z, a in pts:
            wx, wz = _turn_pt(x, z, turn)
            dst.setdefault(name, []).append([round(wx + pos[0], 3), round(y + pos[1], 3), round(wz + pos[2], 3),
                                             round(a + turn, 4)])


def layout(variant="castle", seed=0, yard=True):
    """The castle's site as data: the grid, where each component goes (with
    its plan) and the escape tunnel. build() turns it into a model."""
    cfg = VARIANTS[variant]
    rng = _rng(variant, seed)
    cols, rows = cfg["size"]
    site = Site(cols, rows)
    comps = []
    # towers: the corners, then the middles of some walls
    blocks = [(-2, -2), (cols - 2, -2), (-2, rows - 2), (cols - 2, rows - 2)]
    for s in cfg["mid"]:
        blocks.append({"n": (cols // 2 - 2, -2), "w": (-2, rows // 2 - 2), "e": (cols - 2, rows // 2 - 2)}[s])
    g0 = (cols // 2 - 3, rows - 3)
    for c in site.block(g0[0], g0[1], 6, 4):
        site.taken[c] = "gate"
    for k, (i0, j0) in enumerate(blocks):
        for c in site.block(i0, j0, 4, 4):
            site.taken[c] = f"tower{k}"
    walk = [(i, j) for j in range(rows) for i in range(cols) if site.ring((i, j)) and (i, j) not in site.taken]
    walk_set = set(walk)
    for k, (i0, j0) in enumerate(blocks):
        cells = set(site.block(i0, j0, 4, 4))
        ground_door, upper = None, []
        for c in sorted(cells):
            for side, (dx, dz) in P.SIDES.items():
                n = (c[0] + dx, c[1] + dz)
                if n in cells:
                    continue
                local = (c[0] - i0, c[1] - j0)
                if n in walk_set:
                    upper.append((local, side))
        inside = [(c, side) for c in sorted(cells) for side, (dx, dz) in P.SIDES.items()
                  if (c[0] + dx, c[1] + dz) not in cells and site.bailey((c[0] + dx, c[1] + dz))
                  and site.bailey(c)]
        if inside:
            inside.sort(key=lambda e: abs(e[0][0] - (i0 + 1.5)) + abs(e[0][1] - (j0 + 1.5)))
            c, side = inside[rng.randrange(min(2, len(inside)))]
            ground_door = ((c[0] - i0, c[1] - j0), side)
        tp = tower_plan(seed * 31 + k, ground_door, upper, f"{variant}_tower{k}")
        comps.append({"name": f"tower{k}", "kind": "tower", "block": (i0, j0, 4, 4), "turn": 0.0, "plan": tp})
    gp = gatehouse_plan(seed, f"{variant}_gate")
    comps.append({"name": "gate", "kind": "gatehouse", "block": (g0[0], g0[1], 6, 4), "turn": 0.0, "plan": gp})
    # the keep, at the back of the bailey, its door toward the gate
    kp = keep_plan(cfg["keep"], seed)
    i0 = (cols - kp.cols) // 2 + rng.choice([-1, 0, 1])
    i0 = max(3, min(cols - 3 - kp.cols, i0))
    j0 = 3
    for c in site.block(i0, j0, kp.cols, kp.rows):
        site.taken[c] = "keep"
    comps.append({"name": "keep", "kind": "keep", "block": (i0, j0, kp.cols, kp.rows), "turn": 0.0, "plan": kp})
    front = next(d for d in kp.doors if d["rooms"][1] is None)
    keep_door = (i0 + front["cell"][0], j0 + front["cell"][1] + 1)
    gate_in = [(g0[0] + 2, g0[1] - 1), (g0[0] + 3, g0[1] - 1)]
    # the cobbled way from the gate to the keep door: kept clear
    path = set()
    x, z = gate_in[0]
    while z > keep_door[1]:
        path |= {(x, z), (x + 1, z)}
        z -= 1
    step = 1 if keep_door[0] > x else -1
    while x != keep_door[0]:
        path |= {(x, z), (x, z + 1)}
        x += step
    path |= {keep_door, (keep_door[0], keep_door[1] + 1)}
    must = set(gate_in) | {keep_door}
    for comp in comps:
        if comp["kind"] == "tower":
            d = next((d for d in comp["plan"].doors if d["floor"] == 0), None)
            if d:
                i0_, j0_ = comp["block"][:2]
                dx, dz = P.SIDES[d["side"]]
                must.add((i0_ + d["cell"][0] + dx, j0_ + d["cell"][1] + dz))
    # buildings in the bailey, their backs to the walls
    if yard:
        for k, name in enumerate(cfg["yard"]):
            bp = W.plan_for("medieval", name, seed * 7 + k)
            got = _place_yard(site, bp, rng, path, must, f"yard{k}_{name}")
            if got is None:
                continue
            (bi, bj, bw, bd), turn, door_cell = got
            comps.append({"name": f"yard{k}_{name}", "kind": name, "block": (bi, bj, bw, bd), "turn": turn,
                          "plan": bp, "seed": seed * 7 + k})
            must.add(door_cell)
    # the escape tunnel, under the back wall to a hatch outside
    secret = next((d for d in kp.doors if d.get("kind") == "secret" and d["rooms"][1] is None), None)
    tun = []
    if secret:
        dx, dz = P.SIDES[secret["side"]]
        c = (i0 + secret["cell"][0] + dx, j0 + secret["cell"][1] + dz)
        while -5 <= c[0] <= cols + 4 and -5 <= c[1] <= rows + 4:
            tun.append(c)
            c = (c[0] + dx, c[1] + dz)
    return {"variant": variant, "seed": seed, "site": site, "walk": walk, "components": comps, "path": path,
            "tunnel": tun, "must": must}


def _place_yard(site, bp, rng, path, must, name):
    """Somewhere in the bailey for a building, its back to a wall, a cell clear
    round it and its door on the open yard; None if nowhere fits."""
    door = next(d for d in bp.doors if d["rooms"][1] is None)
    cands = []
    for turn in (0.0, math.pi / 2, -math.pi / 2, math.pi):
        w, d, to = _turn_cells(bp.cols, bp.rows, turn)
        for j0 in range(1, site.rows - 1 - d + 1):
            for i0 in range(1, site.cols - 1 - w + 1):
                cells = [(i0 + i, j0 + j) for j in range(d) for i in range(w)]
                ring = {(c[0] + dx, c[1] + dz) for c in cells for dx in (-1, 0, 1) for dz in (-1, 0, 1)}
                if any(c in site.taken or c in path for c in ring if site.bailey(c)):
                    continue
                oi, oj = to(*door["cell"])
                side = _rot_side(door["side"], turn)
                dc = (i0 + oi + P.SIDES[side][0], j0 + oj + P.SIDES[side][1])
                if not site.bailey(dc) or dc in site.taken:
                    continue
                # backs to the wall: the side away from the door touches the curtain's inside
                back = P.OPPOSITE[side]
                touch = {"n": j0 == 1, "s": j0 + d == site.rows - 1, "w": i0 == 1, "e": i0 + w == site.cols - 1}[back]
                score = (4.0 if touch else 0.0) + rng.random()
                cands.append((score, (i0, j0, w, d), turn, dc, cells))
    cands.sort(key=lambda c: -c[0])
    for score, blk, turn, dc, cells in cands[:60]:
        for c in cells:
            site.taken[c] = name
        free = site.free_yard()
        seen = site.reach(set(must) & free or {dc}, free)
        if dc in seen and all(m in seen for m in must if m in free):
            return blk, turn, dc
        for c in cells:
            del site.taken[c]
    return None


def build(lay, furnished=True, cutaway_floor=99):
    """A model of a castle layout (see layout())."""
    site = lay["site"]
    variant, seed = lay["variant"], lay["seed"]
    out = H.model(f"castle_{variant}_{seed}", "castle", LAYOUT)
    apron = 6
    skip = {c for c, who in site.taken.items() if who == "keep"} | set(lay["tunnel"][-1:])
    out.add("f0_ground", ground(site, apron, lay["path"], skip))
    out.add("walls", curtain(site, lay["walk"], out, seed))
    spots, comps_meta, floors, rooms = {}, [], {}, []
    for comp in lay["components"]:
        i0, j0, w, d = comp["block"]
        cx, cz = site.centre(i0, j0, w, d)
        p = comp["plan"]
        if comp["kind"] in ("tower", "gatehouse", "keep"):
            m = W.build(p, "castle", seed, furnished=furnished, name=f"{variant}_{comp['name']}")
            if comp["kind"] == "gatehouse":
                _gate_works(m, p, seed)
        else:
            m = W.medieval(comp["kind"], comp["seed"], furnished=furnished)
            # a hand's breadth off the curtain it backs onto, so the faces don't fight
            cx += 0.03 * ((i0 == 1) - (i0 + w == site.cols - 1))
            cz += 0.03 * ((j0 == 1) - (j0 + d == site.rows - 1))
        for fl in m.meta["floors"]:
            floors.setdefault(fl["level"], fl["prefix"])
        asm.place(out, m, (cx, 0.0, cz), comp["turn"], comp["name"])
        _spots_into(spots, m.meta.get("spots", {}), (cx, 0.0, cz), comp["turn"])
        climbs = {f for k in m.meta.get("links", []) if k.get("climb") for f in (k["floor"] + 1,)}
        for r in m.meta["rooms"]:
            x0, z0, x1, z1 = r["rect"]
            pts = [_turn_pt(x, z, comp["turn"]) for x in (x0, x1) for z in (z0, z1)]
            rooms.append({"component": comp["name"], "id": r["id"], "kind": r["kind"], "level": r["level"],
                          "y": r["y"], "climb": r["floor"] in climbs,
                          "rect": [round(min(q[0] for q in pts) + cx, 3), round(min(q[1] for q in pts) + cz, 3),
                                   round(max(q[0] for q in pts) + cx, 3), round(max(q[1] for q in pts) + cz, 3)]})
        comps_meta.append({"name": comp["name"], "kind": comp["kind"], "cells": [i0, j0, w, d],
                           "pos": [round(cx, 3), 0.0, round(cz, 3)], "turn": round(comp["turn"], 4),
                           "floors": m.meta["floors"], "rooms": len(m.meta["rooms"]),
                           "doors": [dict(dd) for dd in m.meta["doors"]], "gate": m.meta.get("gate")})
    if lay["tunnel"]:
        depth = STOREY
        out.add("b1_tunnel", tunnel(site, lay["tunnel"], out, depth, seed))
    # guards on the walls: a spot on every third wall-walk cell, facing out
    for run, side in _wall_runs(site, set(lay["walk"])):
        dx, dz = P.SIDES[side]
        for c in run[1::3]:
            spots.setdefault("guard", []).append([round(site.x(c[0]), 3), WALK, round(site.z(c[1]), 3),
                                                  round(math.atan2(dx, dz), 4)])
    gate = next(cm for cm in comps_meta if cm["kind"] == "gatehouse")
    gx, _, gz = gate["pos"]
    spots["entrance"] = [[round(gx, 3), 0.0, round(gz + 4 * C / 2 + 3.0, 3), math.pi]]
    secret = {}
    if lay["tunnel"]:
        a, b = lay["tunnel"][0], lay["tunnel"][-1]
        secret = {"tunnel": [[round(site.x(c[0]), 3), -STOREY, round(site.z(c[1]), 3)] for c in lay["tunnel"]],
                  "exit": [round(site.x(b[0]), 3), 0.0, round(site.z(b[1]), 3)], "hatch": "tunnel_hatch",
                  "ladder": {"bottom": [round(site.x(b[0]), 3), -STOREY, round(site.z(b[1]), 3)],
                             "top": [round(site.x(b[0]), 3), 0.0, round(site.z(b[1]), 3)], "climb": True},
                  "start": [round(site.x(a[0]), 3), -STOREY, round(site.z(a[1]), 3)]}
    secret["doors"] = []
    for cm in comps_meta:
        for d in cm["doors"]:
            if d.get("kind") == "secret":
                x, z = _turn_pt(d["pos"][0], d["pos"][2], cm["turn"])
                secret["doors"].append(dict(d, component=cm["name"], part=f"{cm['name']}/{d['part']}",
                                            pos=[round(x + cm["pos"][0], 3), d["pos"][1], round(z + cm["pos"][2], 3)]))
    out.meta.update(
        site={"cols": site.cols, "rows": site.rows, "cell": C, "walk_height": WALK, "storey": STOREY,
              "walk": [list(c) for c in lay["walk"]], "path": sorted(list(c) for c in lay["path"]),
              "bailey": [1, 1, site.cols - 2, site.rows - 2]},
        components=comps_meta, rooms=rooms, spots=spots, secret=secret, gate=gate["gate"], variant=variant,
        floors=[{"level": lv, "prefix": pre} for lv, pre in sorted(floors.items())] + [{"level": 99, "prefix": "~"}])
    out.meta["floors"] = [f for f in out.meta["floors"] if f["level"] != 99]
    W._to_layout(out, LAYOUT)
    if cutaway_floor < 99:
        return W.cutaway(out, cutaway_floor)
    return out


# --------------------------------------------------------------------------- assets

def castle(variant="castle", seed=0, furnished=True, yard=True, cutaway_floor=99):
    """A whole castle (see the module docstring), its gate toward +z."""
    m = build(layout(variant, seed, yard), furnished, cutaway_floor)
    m.meta["variant"] = variant
    return m


def keep(variant="hall", seed=0, furnished=True, cutaway_floor=99):
    """The keep alone, its door toward +z."""
    p = keep_plan({"hall": "keep", "tower": "tower_keep"}[variant], seed, escape=None)
    m = W.build(p, "castle", seed, furnished=furnished, name=f"keep_{variant}_{seed}")
    m.meta["variant"] = variant
    return W.cutaway(m, cutaway_floor) if cutaway_floor < 99 else m


def tower(variant="square", seed=0, furnished=True, cutaway_floor=99):
    """A wall tower alone: a door at its foot (+z) and doors onto wall walks either side."""
    p = tower_plan(seed, ((1, 3), "s"), [((0, 2), "w"), ((3, 2), "e")], f"tower_{variant}")
    m = W.build(p, "castle", seed, furnished=furnished, name=f"tower_{variant}_{seed}")
    m.meta["variant"] = variant
    return W.cutaway(m, cutaway_floor) if cutaway_floor < 99 else m


def gatehouse(variant="gate", seed=0, furnished=True, cutaway_floor=99):
    """A gatehouse alone, its gate toward +z."""
    p = gatehouse_plan(seed, f"gatehouse_{variant}")
    m = W.build(p, "castle", seed, furnished=furnished, name=f"gatehouse_{variant}_{seed}")
    _gate_works(m, p, seed)
    m.meta["variant"] = variant
    return W.cutaway(m, cutaway_floor) if cutaway_floor < 99 else m


def _clips(fn):
    def clips(variant, seed, **params):
        from .dungeon import _joint_frames
        return _joint_frames(fn(variant, seed, **params))
    return clips


_CUT = {"cutaway_floor": Param(99, -2, 99, "leave out what is above this storey (-2, -1 the basements; 99: none)"),
        "furnished": Param(True, doc="put the furniture in")}
register("castle", "castle", castle, list(VARIANTS), ("castle", "walkable", "medieval", "building"), LAYOUT,
         clips=_clips(castle), params=dict(_CUT, yard=Param(True, doc="buildings in the bailey")))
register("castle", "keep", keep, ["hall", "tower"], ("castle", "walkable", "medieval", "building"), LAYOUT,
         clips=_clips(keep), params=dict(_CUT))
register("castle", "tower", tower, ["square"], ("castle", "walkable", "medieval", "building"), LAYOUT,
         clips=_clips(tower), params=dict(_CUT))
register("castle", "gatehouse", gatehouse, ["gate"], ("castle", "walkable", "medieval", "building"), LAYOUT,
         clips=_clips(gatehouse), params=dict(_CUT))
