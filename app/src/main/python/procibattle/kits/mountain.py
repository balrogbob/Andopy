"""Mountain kit: alpine heights. Rock (a cliff face of any length, a crag, a
limestone spire, a boulder, a scree heap and a ledge), whole peaks for the
skyline (a horn, a dome, a ridge and a massif, snow lying above the snowline
and on the gentler faces), trees of the treeline (pine, fir, larch, a
wind-flattened dwarf pine, juniper and a dead snag), alpine flowers and low
plants, a mountain hut, a bivouac tent, a cairn, a rope bridge over a gorge,
a walkway bolted to a cliff, a trail signpost and a summit marker, goats,
ibex, yaks, marmots, a snow leopard and an eagle, ground tiles and alpine
meadow, scree slope, pass, summit and gorge patches (atlas layout "upland",
shared with the grassland kit).

Models stand on y = 0 centred on the origin, fronts facing +z; meta has
height and footprint (radius). Cliffs, the rope bridge and the walkway run
along +x from x = 0 with "end_a" / "end_b" sockets at their ends, so they
chain; a cliff's top is meta["top"] and its face looks along +z. Peaks have
a "summit" socket and meta snowline. Trees and plants hang their leaves on
a "crown" part that rocks in "sway"; the summit marker's pennant flaps in
"flap". grassland.herd() lays out herds of the animals here too. Ground
tiles are 8 x 8 m, top surface at y = 0.05. Standard library only.
"""

import math

from .. import assembly as asm
from .. import registry, scatter
from ..mesh import Mesh, box, cylinder, rot_y, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N
from .frost import campfire, floor, meta_size, recolour
from .grassland import beast_animal, herd

LAYOUT = "upland"
TAU = N.TAU


def _rng(*key):
    return N.rng_for("mountain", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _solid(m, part="body", shrink=0.9):
    lo, hi = m.parts[part].mesh.bounds()
    asm.box_collider(m, part, (lo[0] * shrink, 0.0, lo[2] * shrink), (hi[0] * shrink, hi[1], hi[2] * shrink))


def _normal(a, b, c):
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - a[i] for i in range(3)]
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    ln = math.sqrt(sum(x * x for x in n)) or 1.0
    return (n[0] / ln, n[1] / ln, n[2] / ln)


def terrain(w, d, nx, nz, height, pick, m=None):
    """A grid surface w x d on the origin, y = height(x, z), each face's
    material from pick(x, y, z, normal_y). Every grid cell carries one whole
    tile of its material, so a big field keeps its texture crisp; faces at
    ground level are left out, so it sits on the ground with no sides."""
    m = m if m is not None else Mesh()
    pts = [[None] * (nz + 1) for _ in range(nx + 1)]
    for i in range(nx + 1):
        for j in range(nz + 1):
            x, z = -w / 2 + w * i / nx, -d / 2 + d * j / nz
            pts[i][j] = (x, height(x, z), z)
    for i in range(nx):
        for j in range(nz):
            a, b, c, e = pts[i][j], pts[i + 1][j], pts[i + 1][j + 1], pts[i][j + 1]
            for tri, uv in (((a, e, c), ((0, 0), (0, 1), (1, 1))), ((a, c, b), ((0, 0), (1, 1), (1, 0)))):
                if max(p[1] for p in tri) < 1e-3:
                    continue
                ny = abs(_normal(*tri)[1])
                ctr = [sum(p[k] for p in tri) / 3 for k in range(3)]
                m.poly(list(tri), pick(ctr[0], ctr[1], ctr[2], ny), outward=(ctr[0], ctr[1] - 10.0, ctr[2]),
                       uvs=list(uv))
    return m


def _jag(mesh, rng, amount):
    """Shove each vertex a little, the same shove wherever it is shared."""
    seen = {}

    def push(p):
        k = (round(p[0], 4), round(p[1], 4), round(p[2], 4))
        if k not in seen:
            seen[k] = (p[0] + rng.uniform(-amount, amount), p[1] + rng.uniform(-amount, amount) * 0.5,
                       p[2] + rng.uniform(-amount, amount))
        return seen[k]
    out = Mesh()
    out.tris = [(push(a), push(b), push(c), ua, ub, uc, mat) for a, b, c, ua, ub, uc, mat in mesh.tris]
    return out


# --------------------------------------------------------------------------- rock

ROCKS = ["cliff", "crag", "spire", "boulder", "scree", "ledge"]


def _strata_block(b, rng, x0, x1, y0, y1, z, depth, mat):
    """One block of a cliff face: a jagged slab standing out to z."""
    blk = box(x1 - x0, y1 - y0, depth, mat, center=((x0 + x1) / 2, (y0 + y1) / 2, z - depth / 2),
              top=(rng.uniform(0.85, 1.0), rng.uniform(0.7, 0.95)))
    b.merge(_jag(blk, rng, 0.12))


def rock(variant="cliff", seed=0, length=0.0, height=0.0):
    """Mountain rock. cliff: a stepped face of strata `length` metres along +x
    (0: 10 m) and `height` high (0: from the seed), its face looking along
    +z, turf or snow on the ledges, "end_a"/"end_b" sockets on its top edge
    to chain more; ledge: a shelf to stand on (a "stand" socket)."""
    rng = _rng("rock", variant, seed)
    m = _model(f"mountain_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "cliff":
            L = length or 10.0
            h = height or rng.uniform(6.0, 10.0)
            band = rng.uniform(1.0, 1.6)
            mats = rng.pick([["granite", "granite_dark"], ["strata", "limestone"], ["slate", "granite_dark"]])
            y, k = 0.0, 0
            while y < h - 0.05:                                           # bands of rock, each stepped back
                top = min(h, y + band * rng.uniform(0.7, 1.3))
                x = 0.0
                back = -0.4 * (y / band) * rng.uniform(0.6, 1.0)
                while x < L - 0.05:
                    w = min(L - x, rng.uniform(1.2, 2.6))
                    _strata_block(b, rng, x, x + w, y - 0.02, top, back + rng.uniform(-0.15, 0.2), 3.0 + y * 0.1,
                                  mats[k % 2])
                    x += w
                y, k = top, k + 1
            cover = rng.pick(["alpine_turf", "snow", "alpine_turf"])
            b = recolour(b, lambda c, ny, mm: cover if ny > 0.8 and c[1] > 0.5 else mm)
            for _ in range(int(L / 3)):                                  # rubble fallen at the foot
                b.merge(N.rock(rng, rng.uniform(0.25, 0.6), "scree", 0.6, c=(rng.uniform(0.3, L - 0.3),
                                                                              rng.uniform(0.3, 1.2))))
            asm.add_socket(m, "end_a", (0.0, h, -1.5), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, h, -1.5), (1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "climb", (L / 2, 0.0, 0.3), (0.0, 0.0, 1.0), part="body", kind="spot")
            asm.box_collider(m, "body", (0.0, 0.0, -3.5), (L, h, 0.2))
            m.meta.update(length=L, top=round(h, 3), climbable=True)
        elif variant == "crag":
            for k in range(rng.randrange(4, 7)):                         # jagged tilted blades of rock
                a = rng.uniform(0, TAU)
                d = rng.uniform(0.0, 1.8)
                s = rng.uniform(0.8, 1.6) * (1.2 - d / 3)
                piece = N.rock(rng, s, rng.pick(["granite", "granite_dark"]), 2.2, 0.22, 0.1, 4, 6,
                               (math.cos(a) * d, math.sin(a) * d))
                b.merge(_jag(piece, rng, 0.15))
            b.merge(N.rock(rng, 0.5, "lichen", 0.4, c=(0.8, 0.6)))
        elif variant == "spire":
            h = height or rng.uniform(8.0, 14.0)
            n = 7
            pts = [(rng.uniform(-0.2, 0.2) * t, -0.1 + h * t, rng.uniform(-0.2, 0.2) * t)
                   for t in (i / (n - 1) for i in range(n))]
            radii = [1.8 * (1.0 - 0.6 * t) * rng.uniform(0.85, 1.15) for t in (i / (n - 1) for i in range(n))]
            radii[-1] *= 0.6
            col = N.limb(pts, radii, "limestone", 8)
            col = recolour(col, lambda c, ny, mm: "strata" if int(c[1] / 1.4) % 2 else mm)
            b.merge(_jag(col, rng, 0.18))
            for _ in range(5):
                b.merge(N.rock(rng, rng.uniform(0.3, 0.7), "scree", 0.6,
                               c=(rng.uniform(-2.4, 2.4), rng.uniform(-2.4, 2.4))))
            asm.add_socket(m, "top", (pts[-1][0], h, pts[-1][2]), (0.0, 1.0, 0.0), part="body", kind="spawn")
        elif variant == "boulder":
            s = rng.uniform(0.9, 1.8)
            b.merge(N.rock(rng, s, rng.pick(["granite", "granite", "limestone"]), 0.75, 0.15, 0.08, 4, 8))
            for _ in range(rng.randrange(1, 3)):                         # a crust of lichen or moss
                a = rng.uniform(0, TAU)
                b.merge(N.rock(rng, s * 0.35, rng.pick(["lichen", "moss"]), 0.3,
                               c=(math.cos(a) * s * 0.4, math.sin(a) * s * 0.4)).transformed(
                                   translate(0.0, s * 0.45, 0.0)))
        elif variant == "scree":
            R = rng.uniform(3.0, 4.5)
            hh = rng.uniform(0.8, 1.4)
            terrain(2 * R, 2 * R, 8, 8, lambda x, z: hh * max(0.0, 1.0 - math.hypot(x * 1.0, z * 1.3) / R) ** 1.3,
                    lambda x, y, z, ny: "scree", b)
            for _ in range(rng.randrange(12, 20)):                       # loose stones on and round it
                a, d = rng.uniform(0, TAU), R * math.sqrt(rng.random())
                x, z = math.cos(a) * d, math.sin(a) * d / 1.3
                y = hh * max(0.0, 1.0 - math.hypot(x, z * 1.3) / R) ** 1.3
                b.merge(N.rock(rng, rng.uniform(0.12, 0.35), rng.pick(["stone", "granite", "scree"]), 0.6,
                               c=(x, z)).transformed(translate(0.0, y, 0.0)))
        elif variant == "ledge":
            y = height or rng.uniform(1.6, 2.6)
            back = N.rock(rng, 2.4, "granite_dark", 1.4, 0.15, 0.1, 4, 7, (0.0, -1.6))
            b.merge(_jag(back, rng, 0.1))
            slab = box(3.2, 0.5, 2.0, "granite", center=(0.0, y - 0.25, 0.2), top=(1.0, 1.0))
            b.merge(_jag(slab, rng, 0.06))
            b.merge(box(3.0, 0.02, 1.8, "alpine_turf", center=(0.0, y + 0.01, 0.2)))
            for x in (-1.0, 0.9):                                        # rock holding it up
                b.merge(N.limb([(x, -0.05, -0.2), (x * 0.9, y - 0.4, 0.1)], [0.6, 0.45], "granite_dark", 6))
            asm.add_socket(m, "stand", (0.0, y + 0.02, 0.4), (0.0, 1.0, 0.0), part="body", kind="spawn")
            m.meta["floor"] = round(y + 0.02, 3)
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant not in ("cliff", "scree"):
        _solid(m)
    return m


# --------------------------------------------------------------------------- peaks

PEAKS = ["horn", "dome", "ridge", "massif"]


def peak(variant="horn", seed=0, height=0.0):
    """A whole mountain for the skyline or to climb: a sharp three- or
    four-faced horn, a rounded dome, a long ridge with saddles, a broad massif
    of summits. Snow lies above the snowline (meta) where the slope lets it,
    cliffs show bare rock, the lower slopes are turf and scree. height 0
    picks one from the seed; the footprint grows with it."""
    rng = _rng("peak", variant, seed)
    m = _model(f"mountain_peak_{variant}_{seed}", "terrain")
    base = {"horn": 45.0, "dome": 28.0, "ridge": 34.0, "massif": 48.0}[variant]
    h = height or base * rng.uniform(0.85, 1.15)
    k = h / base
    w, d = {"horn": (80.0, 80.0), "dome": (72.0, 72.0), "ridge": (120.0, 52.0), "massif": (112.0, 96.0)}[variant]
    w, d = w * k, d * k
    s = rng.randrange(1 << 20)
    snowline = h * {"horn": 0.5, "dome": 0.7, "ridge": 0.6, "massif": 0.55}[variant] * rng.uniform(0.9, 1.1)

    def edge(x, z):
        return max(0.0, min(1.0, (w / 2 - abs(x)) / (w * 0.08), (d / 2 - abs(z)) / (d * 0.08)))

    def bumps(x, z, amp):
        return amp * (scatter.noise(x, z, 9.0 * k, s) - 0.5 + 0.5 * (scatter.noise(x, z, 4.0 * k, s + 1) - 0.5))

    if variant == "horn":
        faces = rng.pick([3, 4])
        turn = rng.uniform(0, TAU)
        dirs = [(math.cos(turn + TAU * i / faces), math.sin(turn + TAU * i / faces)) for i in range(faces)]
        R = w * 0.42

        def hf(x, z):
            t = max(0.0, 1.0 - max(x * a + z * c for a, c in dirs) / R)
            return edge(x, z) * max(0.0, h * t ** 1.7 + bumps(x, z, h * 0.08) * t)
    elif variant == "dome":
        R = w * 0.46

        def hf(x, z):
            t = max(0.0, 1.0 - (x * x + z * z) / (R * R))
            return edge(x, z) * max(0.0, h * t ** 1.1 + bumps(x, z, h * 0.06) * t)
    elif variant == "ridge":
        tops = [(rng.uniform(-0.35, 0.35) * w, rng.uniform(0.7, 1.0)) for _ in range(3)]

        def hf(x, z):
            along = max([0.55 * max(0.0, 1.0 - abs(x) / (w * 0.46))] +
                        [f * max(0.0, 1.0 - abs(x - px) / (w * 0.3)) for px, f in tops])
            across = max(0.0, 1.0 - abs(z + 0.08 * x) / (d * 0.44))
            v = along * across
            return edge(x, z) * max(0.0, h * v ** 1.2 + bumps(x, z, h * 0.07) * min(1.0, v * 3))
    elif variant == "massif":
        tops = [(rng.uniform(-0.25, 0.25) * w, rng.uniform(-0.2, 0.2) * d, rng.uniform(0.6, 1.0)) for _ in range(4)]
        tops[0] = (tops[0][0], tops[0][1], 1.0)

        def hf(x, z):
            v = 0.0
            for px, pz, f in tops:
                t = max(0.0, 1.0 - math.hypot((x - px) / (w * 0.36), (z - pz) / (d * 0.36)))
                v = max(v, f * t ** 1.4)
            return edge(x, z) * max(0.0, h * v + bumps(x, z, h * 0.07) * min(1.0, v * 3))
    else:
        raise ValueError(variant)

    rocks = {"horn": ("granite", "granite_dark"), "dome": ("limestone", "granite"),
             "ridge": ("slate", "granite_dark"), "massif": ("strata", "granite_dark")}[variant]

    def pick(x, y, z, ny):
        if y > snowline + (scatter.noise(x, z, 6.0, s + 2) - 0.5) * h * 0.12:
            return "snow" if ny > 0.55 else ("firn" if ny > 0.42 else rocks[1])
        if ny < 0.5:
            return rocks[1] if scatter.noise(x, z, 7.0, s + 3) > 0.5 else rocks[0]
        if y < h * 0.22 and ny > 0.72:
            return "alpine_turf" if scatter.noise(x, z, 10.0, s + 4) > 0.3 else "tussock"
        return "scree" if ny < 0.68 else rocks[0]

    n = 30
    b = Mesh()
    with uv_density(1.0):
        terrain(w, d, n, max(8, int(n * d / w)), hf, pick, b)
    m.add("body", b)
    lo, hi = b.bounds()
    top = max(((x, y, z) for t in b.tris for x, y, z in t[:3]), key=lambda p: p[1])
    asm.add_socket(m, "summit", top, (0.0, 1.0, 0.0), part="body", kind="spawn")
    meta_size(m)
    m.meta.update(snowline=round(snowline, 2), summit=[round(c, 2) for c in top], backdrop=True)
    return m


# --------------------------------------------------------------------------- trees

TREES = ["pine", "fir", "larch", "dwarf_pine", "juniper", "snag"]


def tree(variant="pine", seed=0, height=0.0):
    """Trees of the treeline: a tall bare-stemmed pine, a dense fir, a larch
    of soft golden-green tiers, a wind-flattened dwarf pine, a bushy juniper
    and a dead snag. height 0 picks one from the seed."""
    rng = _rng("tree", variant, seed)
    m = _model(f"mountain_{variant}_{seed}", "tree")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    base_h = {"pine": 14.0, "fir": 12.0, "larch": 11.0, "dwarf_pine": 1.6, "juniper": 2.4, "snag": 7.0}[variant]
    h = height or base_h * rng.uniform(0.85, 1.15)
    r = 0.15
    with uv_density(1.0):
        if variant == "pine":
            r = 0.3 * h / 14
            t, top = N.trunk(h, r, r * 0.4, rng, "pine_bark", 0.06, 4, 7, 0.2)
            b.merge(t)
            for _ in range(rng.randrange(4, 7)):                         # a crown high on a bare stem
                y = h * rng.uniform(0.6, 0.95)
                a = rng.uniform(0, TAU)
                L = h * rng.uniform(0.12, 0.22)
                end = (math.cos(a) * L, y + L * 0.3, math.sin(a) * L)
                crown.merge(N.limb([(0.0, y - 0.3, 0.0), end], [r * 0.4, r * 0.15], "pine_bark", 5))
                crown.merge(N.blob(end, h * 0.09, "pine_dark", rng, (1.4, 0.55, 1.4), 0.25, 3, 7))
            crown.merge(N.blob((top[0], h, top[2]), h * 0.1, "pine_dark", rng, (1.2, 0.8, 1.2), 0.25, 3, 7))
            pivot = (0.0, h * 0.55, 0.0)
        elif variant in ("fir", "larch"):
            larch = variant == "larch"
            r = 0.25 * h / 12
            t, top = N.trunk(h, r, 0.05, rng, "pine_bark" if larch else "bark_dark", 0.03, 3, 6, 0.25)
            b.merge(t)
            tiers = 5 if larch else 7
            for k in range(tiers):
                f = k / tiers
                y = h * (0.12 + 0.82 * f)
                rr = h * (0.26 if larch else 0.3) * (1 - f * 0.85)
                th = h * 0.22 * (1 - f * 0.3)
                mat = "larch_needles" if larch else "pine_dark"
                crown.merge(N.cone(rr, th, y, mat, 9, droop=rr * (0.15 if larch else 0.3), rng=rng,
                                   cap="pine_dark"))
            pivot = (0.0, h * 0.3, 0.0)
        elif variant == "dwarf_pine":
            r = 0.1
            for _ in range(rng.randrange(5, 8)):                         # creeping stems, all leaning downwind
                a = rng.uniform(-0.8, 0.8)
                L = rng.uniform(1.2, 2.4)
                end = (math.cos(a) * L, h * rng.uniform(0.5, 0.9), math.sin(a) * L)
                b.merge(N.limb([(0.0, -0.03, 0.0), (end[0] * 0.5, h * 0.4, end[2] * 0.5), end], [0.08, 0.06, 0.03],
                               "pine_bark", 4))
                crown.merge(N.blob(end, rng.uniform(0.5, 0.8), "pine_dark", rng, (1.6, 0.6, 1.1), 0.3, 3, 7))
            crown.merge(N.blob((0.4, h * 0.5, 0.0), 0.8, "juniper", rng, (1.6, 0.6, 1.2), 0.3, 3, 7))
            pivot = (0.0, h * 0.2, 0.0)
        elif variant == "juniper":
            r = 0.12
            for i in range(rng.randrange(6, 9)):                         # a ragged column of dense sprays
                a, dd = rng.uniform(0, TAU), rng.uniform(0.15, 0.5)
                c = (math.cos(a) * dd, h * (0.3 + 0.6 * i / 8) * rng.uniform(0.9, 1.1), math.sin(a) * dd)
                b.merge(N.limb([(0.0, -0.03, 0.0), c], [0.08, 0.04], "bark_dark", 4))
                crown.merge(N.blob(c, h * rng.uniform(0.17, 0.24) * (1.1 - 0.4 * i / 8), "juniper", rng,
                                   (1.0, 1.2, 1.0), 0.35, 3, 7))
            for _ in range(8):                                           # its dusty blue berries
                a = rng.uniform(0, TAU)
                crown.merge(sphere(0.05, "glacier", 2, 5, (math.cos(a) * h * 0.4, h * rng.uniform(0.3, 0.8),
                                                         math.sin(a) * h * 0.4)))
            pivot = (0.0, h * 0.2, 0.0)
        elif variant == "snag":
            r = 0.25
            t, top = N.trunk(h, r, 0.08, rng, "weathered", 0.08, 4, 7, 0.2)
            b.merge(t)
            b.merge(cylinder(0.08, 0.02, 0.6, "weathered", 5, "y", (top[0], h + 0.25, top[2])))  # snapped top
            for _ in range(rng.randrange(3, 6)):                         # stubs of branches, bleached and bare
                y = rng.uniform(0.35, 0.9) * h
                a = rng.uniform(0, TAU)
                L = rng.uniform(0.6, 1.6)
                crown.merge(N.limb([(0.0, y, 0.0), (math.cos(a) * L, y - L * 0.25, math.sin(a) * L)], [0.07, 0.02],
                                   "weathered", 4))
            pivot = (0.0, h * 0.5, 0.0)
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    N.sway(m, floor(crown), pivot, 0.015 if variant == "snag" else 0.03)
    meta_size(m)
    m.meta["trunk_radius"] = round(max(r, 0.1), 3)
    rr = max(r, 0.1)
    asm.box_collider(m, "body", (-rr, 0.0, -rr), (rr, min(h, 4.0), rr))
    return m


def tree_clips(variant, seed):
    return asm.joint_clips(lambda: tree(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- plants

PLANTS = ["alpine_flowers", "cushion", "heather", "gentian", "star_flower", "tussock"]


def plant(variant="alpine_flowers", seed=0):
    """Low plants of the alpine meadow; their leaves rock in "sway"."""
    rng = _rng("plant", variant, seed)
    m = _model(f"mountain_{variant}_{seed}", "plant")
    b, crown = Mesh(), Mesh()
    m.add("body", b)
    k = rng.uniform(0.85, 1.15)
    with uv_density(1.0):
        if variant == "alpine_flowers":
            crown.merge(N.tuft(rng, 12, 0.22 * k, 0.4, "alpine_turf", 0.025, 0.4))
            for _ in range(rng.randrange(8, 13)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.4)
                base = (math.cos(a) * d, -0.02, math.sin(a) * d)
                top = (base[0], rng.uniform(0.15, 0.32) * k, base[2])
                crown.merge(N.limb([base, top], [0.008, 0.006], "alpine_turf", 3))
                crown.merge(sphere(0.04, rng.pick(["alpine_flowers", "gentian", "star_flower", "bloom"]), 2, 6,
                                   (top[0], top[1] + 0.02, top[2]), (1.0, 0.45, 1.0)))
        elif variant == "cushion":
            r = 0.35 * k
            b.merge(sphere(r, "cushion_plant", 3, 9, (0.0, 0.0, 0.0), (1.0, 0.45, 1.0), hemisphere=True))
            for _ in range(rng.randrange(6, 12)):                        # tiny flowers set in the cushion
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, r * 0.8)
                y = 0.45 * r * math.sqrt(max(0.0, 1 - (d / r) ** 2))
                crown.merge(sphere(0.025, "alpine_flowers", 2, 5, (math.cos(a) * d, y + 0.01, math.sin(a) * d)))
        elif variant == "heather":
            for _ in range(rng.randrange(5, 8)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.3)
                c = (math.cos(a) * d, rng.uniform(0.12, 0.25) * k, math.sin(a) * d)
                b.merge(N.limb([(c[0] * 0.5, -0.02, c[2] * 0.5), c], [0.02, 0.01], "twigs", 3))
                crown.merge(N.blob(c, 0.16 * k, "heather", rng, (1.2, 0.8, 1.2), 0.3, 3, 6))
        elif variant in ("gentian", "star_flower"):
            gent = variant == "gentian"
            crown.merge(N.tuft(rng, 8, 0.1 * k, 0.15, "alpine_turf", 0.03, 0.6))
            for _ in range(rng.randrange(3, 6)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.18)
                base = (math.cos(a) * d, -0.02, math.sin(a) * d)
                top = (base[0], rng.uniform(0.1, 0.2) * k, base[2])
                crown.merge(N.limb([base, top], [0.008, 0.006], "alpine_turf", 3))
                if gent:                                                 # a deep blue trumpet
                    crown.merge(cylinder(0.035, 0.015, 0.08, "gentian", 6, "y", (top[0], top[1] + 0.03, top[2])))
                else:                                                    # a woolly white star
                    for j in range(6):
                        pa = TAU * j / 6
                        crown.merge(sphere(0.022, "star_flower", 2, 5, (top[0] + math.cos(pa) * 0.03, top[1],
                                                                        top[2] + math.sin(pa) * 0.03), (1.3, 0.4, 1.3)))
        elif variant == "tussock":
            crown.merge(N.tuft(rng, 22, 0.55 * k, 0.25, "tussock", 0.03, 0.6))
            b.merge(sphere(0.25, "tussock", 2, 7, (0.0, 0.0, 0.0), (1.0, 0.5, 1.0), hemisphere=True))
        else:
            raise ValueError(variant)
    N.sway(m, crown, (0.0, 0.0, 0.0), 0.06)
    meta_size(m)
    return m


def plant_clips(variant, seed):
    return asm.joint_clips(lambda: plant(variant, seed), 8, 4, "sway")


# --------------------------------------------------------------------------- huts, bridges and trail furniture

STRUCTURES = ["hut", "bivouac", "cairn", "rope_bridge", "walkway", "signpost", "summit_marker", "campfire"]


def _post_mark(b, x, y, z, face):
    """The trail's painted blaze on a post or a rock: red, edged in white."""
    b.merge(box(0.2, 0.3, 0.01, "trail_marker", center=(x, y, z + face * 0.005)))


def structure(variant="hut", seed=0, length=0.0, height=0.0):
    """Shelter and trail furniture. hut: a stone and timber hut with a
    shingle roof and a chimney ("door" socket); rope_bridge and walkway run
    `length` metres along +x (0: 12 m and 8 m) with "end_a"/"end_b" sockets;
    the bridge's deck is `height` up (0: at the ground), on timber trestles
    to sit on cliff tops; the walkway is bolted to a face behind it (-z).
    The summit marker's pennant flaps in "flap"; the campfire burns in "burn"."""
    rng = _rng("structure", variant, seed)
    m = _model(f"mountain_{variant}_{seed}", "prop")
    b = Mesh()
    m.add("body", b)
    with uv_density(1.0):
        if variant == "hut":
            w, d = 5.0, 4.0
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 0.0, 1.2, "drystone", 1.0)
            H.walls(b, -w / 2, -d / 2, w / 2, d / 2, 1.2, 2.6, "hut_timber", 1.0)
            H.gable_roof(b, -w / 2, -d / 2, w / 2, d / 2, 2.6, 1.6, "shingles", "hut_timber", ridge="x", overhang=0.5,
                         rake=0.3, thick=0.15, trim="dark_wood")
            for s in (-1, 1):                                            # stones weighting the roof
                for i in range(3):
                    b.merge(N.rock(rng, 0.18, "stone", 0.6, c=(-1.5 + i * 1.5, s * 1.1)).transformed(
                        translate(0.0, 3.4, 0.0)))
            H.door(b, (-1.2, 0.0, d / 2), (0.0, 1.0), 0.9, 1.9, "dark_wood", "dark_wood", 0.06)
            for x in (0.8,):                                             # a shuttered window
                b.merge(box(0.8, 0.7, 0.05, "glass", center=(x, 1.7, d / 2 + 0.02)))
                for s in (-1, 1):
                    b.merge(box(0.4, 0.75, 0.04, "paint_red", center=(x + s * 0.65, 1.7, d / 2 + 0.05)))
            b.merge(box(0.7, 2.8, 0.7, "drystone", center=(w / 2 - 0.6, 3.0, -0.6)))    # the chimney, a slate on top
            b.merge(box(0.9, 0.08, 0.9, "slate", center=(w / 2 - 0.6, 4.6, -0.6)))
            b.merge(box(1.6, 0.4, 0.4, "logs", center=(1.2, 0.2, d / 2 + 0.4)))   # a bench by the door
            for i in range(4):                                           # a woodpile against the side
                b.merge(cylinder(0.12, 0.12, 1.0, "logs", 6, "z", (w / 2 + 0.25, 0.12 + i * 0.22, -0.5 + (i % 2) * 0.1),
                                 cap_mats=("log_end", "log_end")))
            asm.add_socket(m, "door", (-1.2, 0.0, d / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(floor=0.0, shelter=True)
        elif variant == "bivouac":
            w, L, hh = 1.8, 2.4, 1.2
            for s in (-1, 1):                                            # an orange ridge tent, pegged and stoned
                b.poly([(s * w / 2, 0.0, -L / 2), (0.0, hh, -L / 2), (0.0, hh, L / 2), (s * w / 2, 0.0, L / 2)],
                       "cloth_red", outward=(0.0, 0.3, 0.0))
                b.poly([(s * w / 2, 0.0, L / 2), (0.0, hh, L / 2), (0.0, hh, -L / 2), (s * w / 2, 0.0, -L / 2)],
                       "cloth_red", outward=(s * 3.0, 0.3, 0.0))
            b.poly([(-w / 2, 0.0, -L / 2), (w / 2, 0.0, -L / 2), (0.0, hh, -L / 2)], "cloth_red", outward=(0.0, 0.3, 0.0))
            b.poly([(-w / 2, 0.0, L / 2), (0.0, hh, L / 2), (w / 2, 0.0, L / 2)], "canvas", outward=(0.0, 0.3, -1.0))
            for z in (-L / 2, L / 2):                                    # the poles at each end
                b.merge(N.limb([(0.0, -0.03, z), (0.0, hh + 0.1, z)], [0.02, 0.02], "metal", 4))
            for k in range(8):                                           # a low wall of stones against the wind
                a = math.pi + (k - 3.5) * 0.25
                b.merge(N.rock(rng, rng.uniform(0.18, 0.3), "stone", 0.7, c=(math.cos(a) * 1.8, math.sin(a) * 1.8 - 0.3)))
            b.merge(box(0.35, 0.55, 0.25, "cloth_blue", center=(0.9, 0.28, 1.2)))  # a rucksack by the door
            asm.add_socket(m, "door", (0.0, 0.0, L / 2 + 0.1), (0.0, 0.0, 1.0), part="body", kind="door")
            m.meta.update(floor=0.0, shelter=True)
        elif variant == "cairn":
            y = 0.0
            s = rng.uniform(0.5, 0.7)
            for i in range(rng.randrange(5, 8)):                         # flat stones piled smaller and smaller
                st = N.rock(rng, s, rng.pick(["stone", "granite", "slate"]), 0.4, 0.12, 0.0, 3, 7)
                lo, hi = st.bounds()
                b.merge(st.transformed(translate(rng.uniform(-0.05, 0.05), y - lo[1] - 0.02, rng.uniform(-0.05, 0.05))))
                y += (hi[1] - lo[1]) * 0.85
                s *= 0.8
            _post_mark(b, 0.0, y * 0.4, s * 1.6, 1)
            m.meta["top"] = round(y, 3)
        elif variant == "rope_bridge":
            L = length or 12.0
            y0 = height
            sag = L * 0.05
            n = max(4, int(L / 0.3))
            deck = lambda t: y0 + 0.25 - sag * math.sin(t * math.pi)  # noqa: E731
            for i in range(n):                                           # slats on two steel cables
                t = (i + 0.5) / n
                b.merge(box(0.2, 0.05, 1.0, "planks", center=(t * L, deck(t), 0.0)))
            for s in (-1, 1):
                for yy in (0.0, 1.05):
                    pts = [(t * L, deck(t) + yy - 0.03, s * 0.55) for t in (i / 16 for i in range(17))]
                    b.merge(N.limb(pts, [0.02] * 17, "metal" if yy == 0 else "rope", 4, caps=False))
                for i in range(1, 16):
                    t = i / 16
                    b.merge(N.limb([(t * L, deck(t), s * 0.55), (t * L, deck(t) + 1.05, s * 0.55)], [0.008, 0.008],
                                   "rope", 3))
                for x in (-0.3, L + 0.3):                                # anchor posts, on trestles when raised
                    b.merge(N.limb([(x, -0.05, s * 0.7), (x, y0 + 1.6, s * 0.7)], [0.1, 0.09], "logs", 6))
                    if y0 > 0.5:
                        b.merge(N.limb([(x, -0.05, s * 1.15), (x, y0 * 0.7, s * 0.7)], [0.07, 0.06], "logs", 5))
            for x in (-0.3, L + 0.3):
                b.merge(box(0.8, 0.3, 1.8, "drystone", center=(x - math.copysign(0.4, L / 2 - x), max(0.15, y0 - 0.1),
                                                             0.0)))
                if y0 > 0.5:
                    for yy in range(1, int(y0 / 1.2) + 1):              # cross braces down the trestle
                        b.merge(cylinder(0.04, 0.04, 1.4, "logs", 4, "z", (x, y0 - yy * 1.2 + 0.3, 0.0)))
            asm.add_socket(m, "end_a", (0.0, y0 + 0.25, 0.0), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, y0 + 0.25, 0.0), (1.0, 0.0, 0.0), part="body", kind="path")
            m.meta.update(length=L, walkable=True, deck=round(y0 + 0.25, 3), sag=round(sag, 3))
        elif variant == "walkway":
            L = length or 8.0
            y = height or 1.2
            n = max(2, int(L / 1.0))
            for i in range(n):                                           # planks on iron brackets
                x = (i + 0.5) * L / n
                b.merge(box(L / n - 0.05, 0.08, 0.9, "planks", center=(x, y, 0.15)))
                b.merge(N.limb([(x, y - 0.05, -0.3), (x, y - 0.05, 0.55), (x, y - 0.7, -0.3)], [0.03, 0.03, 0.03],
                               "rust", 4))
            b.merge(box(L, max(y + 1.6, 2.0), 0.3, "granite_dark", center=(L / 2, max(y + 1.6, 2.0) / 2 - 0.05, -0.45)))
            pts = [(x, y + 1.0 + 0.08 * math.sin(x * 1.5), -0.28) for x in (L * i / 12 for i in range(13))]
            b.merge(N.limb(pts, [0.02] * 13, "metal", 4, caps=False))  # a chain to hold on to
            for x in range(0, int(L) + 1, 2):
                b.merge(N.limb([(x, y + 1.0, -0.3), (x, y + 1.0, -0.2)], [0.03, 0.03], "iron", 4))
            asm.add_socket(m, "end_a", (0.0, y + 0.04, 0.15), (-1.0, 0.0, 0.0), part="body", kind="path")
            asm.add_socket(m, "end_b", (L, y + 0.04, 0.15), (1.0, 0.0, 0.0), part="body", kind="path")
            asm.box_collider(m, "body", (0.0, y - 0.04, -0.3), (L, y + 0.04, 0.6))
            m.meta.update(length=L, walkable=True, deck=round(y + 0.04, 3))
        elif variant == "signpost":
            b.merge(N.limb([(0.0, -0.05, 0.0), (0.0, 2.3, 0.0)], [0.07, 0.06], "weathered", 6))
            for i, (a, yy) in enumerate(((0.4, 1.9), (-0.9, 1.6), (2.3, 1.35))):
                arm = box(1.0, 0.2, 0.04, "hut_timber", center=(0.55, 0.0, 0.0))  # blank arrows: no lettering
                tip = box(0.18, 0.14, 0.04, "hut_timber", center=(1.1, 0.0, 0.0))
                arm.merge(tip.transformed(rot_y(0.0)))
                b.merge(arm.transformed(translate(0.0, yy, 0.0), rot_y(a)))
                b.merge(box(0.18, 0.12, 0.005, "trail_marker", center=(0.85, 0.0, 0.025)).transformed(
                    translate(0.0, yy, 0.0), rot_y(a)))
            _post_mark(b, 0.0, 1.1, 0.065, 1)
            b.merge(N.rock(rng, 0.25, "stone", 0.6, c=(0.2, 0.1)))
        elif variant == "summit_marker":
            for k in range(8):                                           # a stone plinth
                a = TAU * k / 8
                b.merge(N.rock(rng, 0.3, "drystone", 0.6, c=(math.cos(a) * 0.5, math.sin(a) * 0.5)))
            b.merge(cylinder(0.55, 0.45, 0.8, "drystone", 10, "y", (0.0, 0.4, 0.0)))
            b.merge(N.limb([(0.0, 0.8, 0.0), (0.0, 3.3, 0.0)], [0.05, 0.04], "galvanised", 6))
            b.merge(box(0.9, 0.07, 0.07, "galvanised", center=(0.0, 2.7, 0.0)))  # a plain iron cross-bar
            b.merge(cylinder(0.12, 0.12, 0.25, "brass", 8, "y", (0.0, 1.0, 0.0)))  # the summit log's tin
            flag = Mesh()
            flag.poly([(0.0, 0.0, 0.0), (0.9, -0.15, 0.0), (0.0, -0.45, 0.0)], "cloth_red")
            flag.poly([(0.0, -0.45, 0.0), (0.9, -0.15, 0.0), (0.0, 0.0, 0.0)], "cloth_red")
            m.add("pennant", flag, offset=(0.05, 3.25, 0.0), parent="body")
            H.joint(m, "pennant", "y", -0.4, 0.4)
            asm.add_socket(m, "summit", (0.0, 0.8, 0.6), (0.0, 1.0, 0.0), part="body", kind="spawn")
        elif variant == "campfire":
            flame = campfire(rng, b)
            for k in range(2):                                           # stones to sit on
                a = TAU * k / 2 + 0.6
                b.merge(N.rock(rng, 0.35, "granite", 0.6, c=(math.cos(a) * 1.4, math.sin(a) * 1.4)))
            b.merge(cylinder(0.12, 0.1, 0.22, "iron", 8, "y", (0.3, 0.36, 0.0)))  # a pot on the stones
            m.add("flame", flame, offset=(0.0, 0.1, 0.0), parent="body")
            H.joint(m, "flame", "y", -0.5, 0.5)
            asm.add_socket(m, "light", (0.0, 0.6, 0.0), (0.0, 1.0, 0.0), part="body", kind="light")
        else:
            raise ValueError(variant)
    m.parts["body"].mesh = floor(b)
    meta_size(m)
    if variant in ("hut", "cairn", "signpost", "summit_marker"):
        _solid(m)
    return m


def structure_clips(variant, seed, **params):
    if variant == "summit_marker":
        return asm.joint_clips(lambda: structure(variant, seed, **params), 8, 6, "flap")
    if variant == "campfire":
        return asm.joint_clips(lambda: structure(variant, seed, **params), 8, 6, "burn")
    return H.idle(lambda: structure(variant, seed, **params))


# --------------------------------------------------------------------------- animals (beast rigs, upland atlas)

# plan, spec, coats, voice (alert, attack, hurt, die), (walk, run) speeds, (herd low, herd high)
ANIMALS = {
    "goat": ("quad", dict(length=1.0, shoulder=0.75, chest=(0.19, 0.23), hips=(0.17, 0.2), tuck=0.15, neck=0.32,
                          neck_r=0.08, neck_angle=0.75, head=0.26, head_r=0.07, snout=0.1, snout_r=0.045, leg_r=0.04,
                          paw=0.05, stance="straight", ears="pointy", ear=0.08, tail="thin", tail_len=0.1,
                          tail_r=0.03, tail_lift=0.6, horns="back", horn=0.24, fangs=False, hooves=True,
                          mane=True, coat="coat_goat", belly="coat_goat", feet="paint_black", eyes="eye_yellow",
                          mane_mat="fur_white", horn_mat="horn"),
             ["coat_goat"], ("baa", "snort", "baa", "baa"), (1.2, 8.0), (4, 12)),
    "ibex": ("quad", dict(length=1.25, shoulder=0.9, chest=(0.22, 0.27), hips=(0.19, 0.22), tuck=0.15, neck=0.35,
                          neck_r=0.1, neck_angle=0.7, head=0.3, head_r=0.08, snout=0.12, snout_r=0.05, leg_r=0.05,
                          paw=0.06, stance="straight", ears="pointy", ear=0.08, tail="thin", tail_len=0.12,
                          tail_r=0.03, tail_lift=0.4, horns="back", horn=0.75, fangs=False, hooves=True,
                          coat="coat_ibex", belly="fur_cream", feet="paint_black", eyes="eye_yellow",
                          horn_mat="horn"),
             ["coat_ibex"], ("snort", "snort", "baa", "grunt"), (1.3, 9.0), (3, 9)),
    "yak": ("quad", dict(length=2.0, shoulder=1.55, chest=(0.5, 0.58), hips=(0.4, 0.45), tuck=0.0, neck=0.35,
                         neck_r=0.3, neck_angle=0.0, head=0.45, head_r=0.18, snout=0.16, snout_r=0.12, leg_r=0.1,
                         paw=0.12, stance="straight", ears="small", ear=0.07, tail="bushy", tail_len=0.6,
                         tail_r=0.09, tail_lift=-1.1, horns="straight", horn=0.35, fangs=False, hooves=True,
                         mane=True, coat="coat_yak", belly="coat_yak", feet="paint_black", eyes="paint_black",
                         mane_mat="coat_yak"),
            ["coat_yak", "fur_black"], ("grunt", "bellow", "grunt", "moo"), (1.1, 7.0), (4, 10)),
    "marmot": ("quad", dict(length=0.45, shoulder=0.18, chest=(0.1, 0.1), hips=(0.11, 0.12), tuck=0.0, neck=0.06,
                            neck_r=0.06, neck_angle=0.4, head=0.11, head_r=0.06, snout=0.05, snout_r=0.035,
                            leg_r=0.025, paw=0.03, stance="straight", ears="small", ear=0.02, tail="bushy",
                            tail_len=0.18, tail_r=0.035, tail_lift=-0.2, coat="coat_marmot", belly="fur_sand",
                            eyes="paint_black"),
               ["coat_marmot"], ("squeak", "squeak", "squeak", "squeak"), (0.7, 3.5), (3, 8)),
    "snow_leopard": ("quad", dict(length=1.3, shoulder=0.65, chest=(0.2, 0.24), hips=(0.18, 0.2), neck=0.25,
                                  neck_r=0.11, neck_angle=0.35, head=0.26, head_r=0.11, snout=0.09, snout_r=0.07,
                                  leg_r=0.065, paw=0.1, ears="round", ear=0.05, tail="thick", tail_len=1.0,
                                  tail_r=0.07, tail_lift=-0.5, tail_curl=0.35, coat="coat_snow_leopard",
                                  belly="fur_white", eyes="eye_yellow"),
                     ["coat_snow_leopard"], ("growl", "roar", "hiss", "growl"), (1.3, 12.0), (1, 2)),
    "eagle": ("flyer", dict(body=(0.14, 0.13, 0.3), head=0.07, span=2.1, chord=0.45, hover=9.0, wing="bird",
                            ears=0.0, beak=0.08, tail=0.25, fangs=False, coat="feather_eagle",
                            wing_mat="feather_eagle", eyes="eye_yellow", beak_mat="paint_yellow",
                            feet="paint_yellow"),
              ["feather_eagle"], ("screech", "screech", "screech", "screech"), (0.0, 0.0), (1, 2)),
}


def animal(variant="goat", seed=0):
    """Mountain animals on procibattle.beast rigs (in the "upland" atlas)."""
    return beast_animal(ANIMALS, LAYOUT, "mountain", variant, seed, _rng("animal", variant, seed))


def animal_clips(variant, seed=0):
    from .. import beast
    return beast.clips(animal(variant, seed))


# --------------------------------------------------------------------------- ground and patches

GROUNDS = ["alpine_meadow", "scree", "granite", "snow", "firn", "slate", "gravel_path", "glacier"]


def ground(variant="alpine_meadow", seed=0):
    """An 8 x 8 m tile, top surface at y = 0.05."""
    rng = _rng("ground", variant, seed)
    m = Mesh()
    mat = {"alpine_meadow": "alpine_turf", "scree": "scree", "granite": "granite", "snow": "snow", "firn": "firn",
           "slate": "slate", "gravel_path": "gravel", "glacier": "glacier"}[variant]
    with uv_density(1.0):
        N.ground_tile(m, mat, 0.05, 4.0 if variant in ("glacier", "firn") else 2.0)
        if variant == "alpine_meadow":
            for _ in range(rng.randrange(5, 10)):
                c = (rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))
                m.merge(N.tuft(rng, 6, 0.2, 0.15, "alpine_turf", 0.025, 0.45, c=c), translate(0.0, 0.05, 0.0))
        elif variant in ("scree", "granite"):
            for _ in range(rng.randrange(4, 9)):
                m.merge(N.rock(rng, rng.uniform(0.1, 0.3), rng.pick(["stone", "scree", "granite"]), 0.6,
                               c=(rng.uniform(-3.6, 3.6), rng.uniform(-3.6, 3.6))), translate(0.0, 0.05, 0.0))
    return H.one(f"mountain_ground_{variant}_{seed}", m, "tile", LAYOUT, footprint=[8.0, 8.0],
                 ice=variant == "glacier", snow=variant in ("snow", "firn"))


PATCHES = ["alpine_meadow", "scree_slope", "pass", "summit", "gorge"]


def _kit(aid, variant, seed=0, **params):
    """A kit model built through the registry, so a patch keeps its asset names."""
    return registry.build(aid, variant, seed=seed, **params)


def _mixed(a, b, seed, scale_=18.0, cut=0.55):
    return lambda i, j, x, z: ("mountain/ground", b if scatter.noise(x, z, scale_, seed) > cut else a)


def patch(variant="alpine_meadow", seed=0, size=32.0, density=1.0):
    """A square of the heights, size metres a side (8 m steps). alpine_meadow:
    flowers, larches and grazing goats round a hut; scree_slope: heaps of
    scree under a cliff, boulders and marmots; pass: a trail between crags
    with cairns, a signpost, a bivouac and a yak train; summit: snow and
    rock, a summit marker on a crag and an eagle overhead; gorge: two cliffs
    facing across a stony gully, a rope bridge spanning their tops."""
    rng = _rng("patch", variant, seed)
    size = max(scatter.TILE * 2, round(size / scatter.TILE) * scatter.TILE)
    half = size / 2
    dens = min(1.0, density)
    L = scatter.Layer
    extra, keep, paths = [], [], []

    def put(model, x, z, turn=0.0, r=0.0):
        extra.append((model, (x, z), turn))
        if r:
            keep.append((x, z, r))

    def herd_of(v, n=0, centre=(0.0, 0.0), spread=0.0):
        for var, s, (x, z), t in herd(v, seed + len(extra), n, centre, spread):
            if max(abs(x), abs(z)) < half - 1.0:
                put(_kit("mountain/animal", var, s), x, z, t)

    flowers = L("mountain/plant", {"alpine_flowers": 3, "cushion": 1, "gentian": 1, "star_flower": 1, "tussock": 2,
                                   "heather": 1}, 1.5, 0.9 * dens, 0.35, 0.5, 4)
    trees = L("mountain/tree", {"larch": 3, "fir": 2, "pine": 1, "dwarf_pine": 1.5, "juniper": 1}, 6.5, 0.8 * dens,
              0.35, 1.8, 5, inset=2.0)
    rocks = L("mountain/rock", {"boulder": 3, "crag": 0.5}, 10.0, 0.45 * dens, 0.0, 1.8, 3)
    tiles = _mixed("alpine_meadow", "granite", seed, 16.0, 0.7)
    if variant == "alpine_meadow":
        put(_kit("mountain/structure", "hut", seed), -half / 4, -half / 4, rng.uniform(-0.4, 0.4), 5.0)
        herd_of("goat", 0, (half / 4, half / 5), half / 5)
        if size >= 32:
            herd_of("marmot", 0, (-half / 2, half / 2), 2.5)
        layers = [trees, flowers, rocks]
    elif variant == "scree_slope":
        put(_kit("mountain/rock", "cliff", seed, length=size - 4.0), -half + 2.0, -half + 3.5, 0.0)
        keep.append((0.0, -half + 2.0, 4.0))
        for k in range(rng.randrange(3, 6)):
            put(_kit("mountain/rock", "scree", seed + k), rng.uniform(-half + 4, half - 4), -half + 7 + rng.uniform(0, 3),
                0.0, 4.0)
        herd_of("marmot", 0, (rng.uniform(-4, 4), half / 3), 3.0)
        layers = [L("mountain/rock", {"boulder": 3}, 6.0, 0.6 * dens, 0.0, 1.5, 3),
                  L("mountain/plant", {"cushion": 2, "tussock": 2, "star_flower": 1}, 2.2, 0.5 * dens, 0.3, 0.5, 4)]
        tiles = _mixed("scree", "granite", seed, 14.0, 0.6)
    elif variant == "pass":
        paths.append(([(0.0, -half), (rng.uniform(-3, 3), 0.0), (0.0, half)], 3.0))
        for s in (-1, 1):
            put(_kit("mountain/rock", "crag", seed + s), s * half * 0.6, rng.uniform(-half / 3, half / 3), 0.0, 3.5)
        put(_kit("mountain/structure", "signpost", seed), 2.0, 0.0, 0.0, 0.6)
        put(_kit("mountain/structure", "bivouac", seed), -5.5, half / 3, 1.2, 2.5)
        for k, z in enumerate((-half * 0.7, -half * 0.3, half * 0.6)):
            put(_kit("mountain/structure", "cairn", seed + k), 1.8 * (-1) ** k, z, 0.0, 0.8)
        herd_of("yak", 0, (-0.5, -half / 4), 3.0)
        layers = [rocks, L("mountain/plant", {"cushion": 2, "tussock": 3, "gentian": 1}, 2.2, 0.6 * dens, 0.3, 0.5, 4)]
        tiles = lambda i, j, x, z: ("mountain/ground", "gravel_path" if abs(x) < 3.0 else  # noqa: E731
                                    ("scree" if scatter.noise(x, z, 12.0, seed) > 0.55 else "granite"))
    elif variant == "summit":
        put(_kit("mountain/rock", "crag", seed), 0.0, 0.0, 0.0, 4.0)
        put(_kit("mountain/structure", "summit_marker", seed), 2.8, 2.5, 0.0, 1.0)
        put(_kit("mountain/animal", "eagle", seed), -4.0, 3.0, rng.uniform(0, TAU))
        if size >= 32:
            herd_of("ibex", 0, (half / 2, -half / 2), 3.0)
        layers = [L("mountain/rock", {"boulder": 2, "crag": 1}, 8.0, 0.45 * dens, 0.0, 1.8, 3)]
        tiles = lambda i, j, x, z: ("mountain/ground", "snow" if scatter.noise(x, z, 12.0, seed) > 0.45 else  # noqa
                                    ("firn" if math.hypot(x, z) > 6 else "granite"))
    elif variant == "gorge":
        gap = 8.0
        hgt = 6.0
        put(_kit("mountain/rock", "cliff", seed, length=size, height=hgt), -half, -gap / 2 - 0.0, 0.0)
        put(_kit("mountain/rock", "cliff", seed + 1, length=size, height=hgt), half, gap / 2, math.pi)
        put(_kit("mountain/structure", "rope_bridge", seed, length=gap + 6.0, height=hgt - 0.25), 0.0,
            -(gap + 6.0) / 2, -math.pi / 2)
        keep.append((0.0, 0.0, gap))
        paths.append(([(-half, 0.0), (half, 0.0)], gap))
        layers = [L("mountain/rock", {"boulder": 2}, 4.0, 0.6 * dens, 0.0, 1.2, 3),
                  L("mountain/tree", {"fir": 2, "larch": 1, "snag": 0.5}, 7.0, 0.5 * dens, 0.2, 1.8, 5, inset=2.0)]
        tiles = lambda i, j, x, z: ("mountain/ground", "scree" if abs(z) < gap / 2 + 0.5 else  # noqa: E731
                                    ("alpine_meadow" if scatter.noise(x, z, 14.0, seed) > 0.4 else "granite"))
    else:
        raise ValueError(variant)
    return scatter.scatter(layers, size, seed, keep, paths, tiles, f"mountain_patch_{variant}_{seed}", LAYOUT, extra)


register("mountain", "rock", rock, ROCKS, ("mountain", "rock", "prop"), LAYOUT,
         doc="a cliff face of any length, a crag, a limestone spire, a boulder, a scree heap and a ledge",
         params={"length": Param(0.0, 0.0, 60.0, "a cliff's length along +x in metres (0: 10 m)"),
                 "height": Param(0.0, 0.0, 30.0, "a cliff's, spire's or ledge's height (0: from the seed)")})
register("mountain", "peak", peak, PEAKS, ("mountain", "terrain", "backdrop"), LAYOUT,
         doc="whole mountains for the skyline: a horn, a dome, a ridge and a massif, snow above the snowline",
         params={"height": Param(0.0, 0.0, 120.0, "summit height in metres (0: from the seed)")})
register("mountain", "tree", tree, TREES, ("mountain", "tree", "vegetation"), LAYOUT, clips=tree_clips,
         doc="pine, fir, larch, a wind-flattened dwarf pine, juniper and a dead snag",
         params={"height": Param(0.0, 0.0, 25.0, "height in metres (0: from the seed)")})
register("mountain", "plant", plant, PLANTS, ("mountain", "plant", "vegetation"), LAYOUT, clips=plant_clips,
         doc="alpine flowers, a cushion plant, heather, gentian, a woolly star flower and a tussock")
register("mountain", "structure", structure, STRUCTURES, ("mountain", "prop", "building"), LAYOUT,
         clips=structure_clips,
         doc="a stone and timber hut, a bivouac tent, a cairn, a rope bridge, a cliff walkway, a signpost, "
             "a summit marker and a campfire",
         params={"length": Param(0.0, 0.0, 40.0, "the bridge's or walkway's length along +x (0: 12 m / 8 m)"),
                 "height": Param(0.0, 0.0, 20.0, "the bridge's or walkway's deck height (0: the ground / 1.2 m)")})
register("mountain", "animal", animal, list(ANIMALS), ("mountain", "animal", "creature"), LAYOUT,
         clips=animal_clips, doc="goat, ibex, yak, marmot, snow leopard and eagle on beast rigs")
register("mountain", "ground", ground, GROUNDS, ("mountain", "tile"), LAYOUT)
register("mountain", "patch", patch, PATCHES, ("mountain", "scatter"), LAYOUT,
         doc="alpine meadow, scree slope, a pass, a summit and a gorge with a rope bridge on 8 m ground tiles",
         params={"size": Param(32.0, 16.0, 128.0, "side of the square in metres (8 m steps)"),
                 "density": Param(1.0, 0.1, 2.0, "more or fewer plants than usual")})
