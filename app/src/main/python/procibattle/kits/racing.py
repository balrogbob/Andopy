"""Racing kit: race tracks from procibattle.racetrack, race cars and what stands round a circuit. Atlas
layout "sports" (its racing tiles: kerbs, chequers, armco, tyre walls, carbon, rally dirt, race numbers
and paints are in sportstex.py).

- racing/track: a whole track (variant: the style, circuit, street, oval, kart or rally), built along the
  racetrack.Track of the same style and seed, in sections of about 200 m (parts section_0...; meta
  "sections" gives each one's middle and radius, for culling) with the road, kerbs, run-off, barriers
  (armco, walls with catch fencing, tyre walls), white lines, the start line, grid boxes and the pit lane.
  meta["track"] is Track.to_dict().
- racing/car: formula, gt, touring, stock, kart and rally cars, facing +z, wheels as parts (wheel_fl,
  wheel_fr, wheel_rl, wheel_rr: the front ones can be turned to steer), a number (1 to 9) and a paint
  (RACE_PAINTS); clips idle and drive.
- racing/gantry (the start gantry with five red lights, lamp_1...lamp_5, and a countdown clip; or an
  arch), racing/grandstand, racing/pit_building, racing/billboard, racing/marshal_post,
  racing/light_tower, racing/tyre_stack and racing/podium.
- racing/venue: a track with everything from Track.scenery() placed round it, as one prefab.

Brands and numbers are made up; no real teams, series or circuits.
"""

import math
import random

from .. import assembly as asm
from .. import racetrack as RT
from .. import sportstex as TX
from ..mesh import Mesh, Model, box, cylinder, extrude, sphere
from ..registry import Param, register
from .city import decal
from .sports import stand

LAYOUT = "sports"
SECTION = 200.0                  # metres of track per part
GROUND = {"asphalt": "asphalt", "dirt": "track_dirt", "gravel": "gravel", "lawn": "lawn", "apron": "concrete",
          "sand": "sand"}
VERGE = {"circuit": "lawn", "street": "paving", "oval": "lawn", "kart": "lawn", "rally": "lawn"}


def _model(name, **meta):
    return Model(name, {"atlas": LAYOUT, **meta})


def _quad(mesh, a, b, c, d, mat, uvs, below=True):
    """A quad a-b-c-d facing up (below=True) or down."""
    cx = (a[0] + b[0] + c[0] + d[0]) / 4
    cy = (a[1] + b[1] + c[1] + d[1]) / 4
    cz = (a[2] + b[2] + c[2] + d[2]) / 4
    mesh.poly([a, b, c, d], mat, outward=(cx, cy - 1.0 if below else cy + 1.0, cz), uvs=uvs)


# --------------------------------------------------------------------------- the track

class _Ribbon:
    """Builds strips along a Track: points at (sample, lateral) on its surface."""

    def __init__(self, t):
        self.t = t
        self.hw = t.width / 2

    def p(self, i, lat, dy=0.0):
        t = self.t
        i %= t.n
        x, z = t.xz[i] + t.normal[i] * lat
        y = t.y[i] + t.cant[i] * max(-self.hw, min(self.hw, lat)) + dy
        return (float(x), float(y), float(z))

    def strip(self, mesh, rng_, lat0, lat1, mat, tile=8.0, dy=0.0, u=(0.0, 1.0)):
        """A strip between lateral lat0 and lat1 (numbers, or per-sample arrays) over samples rng_, its
        texture repeating every `tile` metres along. mat: a material, or a function of the sample."""
        t = self.t
        k = max(1, int(round(tile / t.ds)))
        for i in rng_:
            j = (i + 1) % t.n
            a0 = lat0[i % t.n] if hasattr(lat0, "__len__") else lat0
            a1 = lat1[i % t.n] if hasattr(lat1, "__len__") else lat1
            b0 = lat0[j] if hasattr(lat0, "__len__") else lat0
            b1 = lat1[j] if hasattr(lat1, "__len__") else lat1
            m = mat(i % t.n) if callable(mat) else mat
            if m is None:
                continue
            v0 = (i % k) / k
            v1 = v0 + 1.0 / k
            pts = [self.p(i, a0, dy), self.p(i, a1, dy), self.p(j, b1, dy), self.p(j, b0, dy)]
            uvs = [(u[0], v0), (u[1], v0), (u[1], v1), (u[0], v1)]
            _quad(mesh, *pts, m, uvs)

    def wall(self, mesh, rng_, lat, h, mat, tile=4.0, thick=0.0, top=None, face=1):
        """A wall standing at lateral lat (per-sample array or a number), h high, its face toward the road
        (face=1: the road is towards smaller |lat|); with a thickness, a top and a back."""
        t = self.t
        k = max(1, int(round(tile / t.ds)))
        for i in rng_:
            j = (i + 1) % t.n
            la = lat[i % t.n] if hasattr(lat, "__len__") else lat
            lb = lat[j] if hasattr(lat, "__len__") else lat
            if la is None or lb is None:
                continue
            m = mat(i % t.n) if callable(mat) else mat
            if m is None:
                continue
            sg = 1.0 if la > 0 else -1.0
            v0 = (i % k) / k
            v1 = v0 + 1.0 / k
            a, b = self.p(i, la), self.p(j, lb)
            a2, b2 = (a[0], a[1] + h, a[2]), (b[0], b[1] + h, b[2])
            behind = self.p(i, la + sg * 1.0)
            mesh.poly([a, b, b2, a2], m, outward=behind, uvs=[(v0, 1.0), (v1, 1.0), (v1, 0.0), (v0, 0.0)])
            if thick:
                ao, bo = self.p(i, la + sg * thick), self.p(j, lb + sg * thick)
                ao2, bo2 = (ao[0], a[1] + h, ao[2]), (bo[0], b[1] + h, bo[2])
                front = self.p(i, la - sg * 1.0)
                mesh.poly([ao, bo, bo2, ao2], m, outward=front, uvs=[(v0, 1.0), (v1, 1.0), (v1, 0.0), (v0, 0.0)])
                _quad(mesh, a2, b2, bo2, ao2, top or m, [(0, v0), (1, v0), (1, v1), (0, v1)])


def track(variant="circuit", seed=0, length=0, corners=()):
    """A whole race track of a style (see the module doc)."""
    t = RT.Track(variant, seed, length, corners)
    rb = _Ribbon(t)
    hw = t.width / 2
    m = _model(f"racing_track_{variant}_{seed}", kind="track", track=t.to_dict(), style=variant,
               length=round(t.length, 1))
    n_sec = max(1, int(round(t.length / SECTION)))
    per = t.n / n_sec
    road = GROUND[t.surface]
    verge = VERGE[variant]
    strips = max(1, math.ceil(t.width / 4.0))
    sw = t.width / strips
    sections = []
    pit = t.pit
    pit_rows = t._along(pit["start"], pit["end"]) if pit else None
    inner_pit = t._along((pit["start"] + pit["blend"]) % t.length, (pit["end"] - pit["blend"]) % t.length) \
        if pit else None
    for k in range(n_sec):
        rng_ = range(int(round(k * per)), int(round((k + 1) * per)))
        mesh = Mesh()
        for q in range(strips):                                  # the road
            rb.strip(mesh, rng_, -hw + q * sw, -hw + (q + 1) * sw, road, 4.0, u=(0.0, sw / 4.0))
        for side, bar, run in ((1, t.barrier_l, t.runoff_l), (-1, t.barrier_r, t.runoff_r)):
            e0, e1 = side * hw, side * (hw + RT.KERB)
            lo, hi = (e0, e1) if side > 0 else (e1, e0)

            def band(i, run=run):
                return "race_kerb" if t.kerb[i] else GROUND[run[i]]
            rb.strip(mesh, rng_, lo, hi, band, 2.0)               # kerbs (or the verge's edge)
            mid = [side * (hw + RT.KERB + (b - hw - RT.KERB) / 2) for b in bar]
            far = [side * b for b in bar]
            for a, b in (([e1] * t.n, mid), (mid, far)):          # the run-off, in two strips
                aa, bb = (a, b) if side > 0 else (b, a)
                rb.strip(mesh, rng_, aa, bb, lambda i, run=run: GROUND[run[i]], 8.0)
            out0 = [side * (b + 0.4) for b in bar]
            out1 = [side * (b + 4.0) for b in bar]
            aa, bb = (out0, out1) if side > 0 else (out1, out0)
            rb.strip(mesh, rng_, aa, bb, verge, 8.0, dy=-0.05)    # the ground beyond the barrier
            if t.barrier == "armco":
                def mat_b(i, side=side):
                    outside = (t.curvature[i] < 0) == (side > 0)
                    return "tyre_wall" if (t.kerb[i] and outside and abs(t.curvature[i]) > 1 / 60) else "armco"
                rb.wall(mesh, rng_, far, 0.85, mat_b, 4.0, thick=0.15, top="galvanised")
            elif t.barrier == "wall":
                rb.wall(mesh, rng_, far, 1.1, "cast_concrete", 4.0, thick=0.4, top="concrete")
                if variant == "oval":
                    fence = [side * (b + 0.2) for b in bar]
                    rb_f = _Lift(rb, 1.1)                          # catch fencing above the wall
                    rb_f.wall(mesh, rng_, fence, 3.5, "chainlink", 3.0)
            elif t.barrier == "tyres":
                rb.wall(mesh, rng_, far, 0.9, "tyre_wall", 2.0, thick=0.8, top="tyre_wall")
        if variant != "rally":                                    # white lines along the edges
            for side in (1, -1):
                a, b = side * (hw - 0.45), side * (hw - 0.2)
                rb.strip(mesh, rng_, min(a, b), max(a, b), "road_white", 4.0, dy=0.012)
        if pit:
            ps = pit["side"]
            a, b = ps * pit["inner"], ps * (pit["inner"] + pit["width"])
            rb.strip(mesh, [i for i in rng_ if pit_rows[i % t.n]], min(a, b), max(a, b), "asphalt", 8.0, dy=0.03)
            wall_at = [ps * (pit["inner"] - 0.6) if inner_pit[i] else None for i in range(t.n)]
            rb.wall(mesh, [i for i in rng_ if inner_pit[i % t.n] and inner_pit[(i + 1) % t.n]], wall_at, 1.0,
                    "cast_concrete", 4.0, thick=0.4, top="concrete")
            line = [ps * (pit["inner"] + pit["width"] - 0.3), ps * (pit["inner"] + pit["width"] - 0.15)]
            rb.strip(mesh, [i for i in rng_ if pit_rows[i % t.n]], min(line), max(line), "road_white", 4.0, dy=0.04)
        i0, i1 = rng_.start, rng_.stop
        mid = t.xz[(i0 + i1) // 2 % t.n]
        rad = float(max(math.dist(t.xz[i % t.n], mid) for i in range(i0, i1 + 1, 4))) + 45.0
        sections.append({"part": f"section_{k}", "centre": [round(float(mid[0]), 1), round(float(t.y[(i0 + i1) // 2
                                                                                                  % t.n]), 1),
                                                           round(float(mid[1]), 1)], "radius": round(rad, 1),
                         "s": [round(i0 * t.ds, 1), round(i1 * t.ds, 1)]})
        m.add(f"section_{k}", mesh)
    marks = Mesh()
    if variant != "rally":                                        # the start line, a chequer across the road
        q = max(1, math.ceil(t.width / 4.0))
        w4 = t.width / q
        for c in range(q):
            a0 = -hw + c * w4
            pts = [_at(t, 0.0, a0, 0.02), _at(t, 0.0, a0 + w4, 0.02), _at(t, 1.2, a0 + w4, 0.02),
                   _at(t, 1.2, a0, 0.02)]
            _quad(marks, *pts, "chequer", [(0, 0), (w4 / 4.0, 0), (w4 / 4.0, 0.3), (0, 0.3)])
        for x, y, z, yaw in t.grid(12):                           # grid boxes: a bar across the front of each slot
            i, s, lat = t.locate((x, z))
            for a, b, s0, s1 in ((lat - 1.3, lat + 1.3, s + 2.2, s + 2.5), (lat - 1.3, lat - 1.1, s - 1.0, s + 2.5),
                                 (lat + 1.1, lat + 1.3, s - 1.0, s + 2.5)):
                pts = [_at(t, s0, a, 0.02), _at(t, s0, b, 0.02), _at(t, s1, b, 0.02), _at(t, s1, a, 0.02)]
                _quad(marks, *pts, "road_white", [(0, 0), (1, 0), (1, 1), (0, 1)])
    m.add("markings", marks)
    m.meta["sections"] = sections
    m.meta["ground_y"] = round(float(t.y.min()) - 0.3, 2)
    m.meta["ground"] = verge
    return m


def ground(variant="circuit", seed=0, length=0, cell=10.0, margin=100.0, corners=()):
    """The land round a track (the same variant, seed, length and corners): a heightfield just under the road,
    in the style's verge (grass, or concrete for street tracks)."""
    t = RT.Track(variant, seed, length, corners)
    tr = t.terrain(cell, margin)
    h, x0, z0, c = tr["heights"], tr["x0"], tr["z0"], tr["cell"]
    m = _model(f"racing_ground_{variant}_{seed}", kind="ground", x0=round(x0, 2), z0=round(z0, 2), cell=c)
    mat = VERGE[variant]
    mesh = Mesh()
    nz, nx = h.shape
    for r in range(nz - 1):
        for q in range(nx - 1):
            pts = [(x0 + q * c, float(h[r, q]), z0 + r * c), (x0 + q * c, float(h[r + 1, q]), z0 + (r + 1) * c),
                   (x0 + (q + 1) * c, float(h[r + 1, q + 1]), z0 + (r + 1) * c),
                   (x0 + (q + 1) * c, float(h[r, q + 1]), z0 + r * c)]
            mesh.poly(pts, mat, outward=(pts[0][0] + c / 2, pts[0][1] + 50.0, pts[0][2] + c / 2),
                      uvs=[(0, 0), (0, 1), (1, 1), (1, 0)])
    m.add("ground", mesh)
    m.meta["heights"] = [[round(float(v), 2) for v in row] for row in h]
    return m


class _Lift:
    """A _Ribbon whose points are raised by dy (to stand a fence on a wall)."""

    def __init__(self, rb, dy):
        self.rb, self.dy, self.t = rb, dy, rb.t

    def p(self, i, lat, dy=0.0):
        return self.rb.p(i, lat, dy + self.dy)

    wall = _Ribbon.wall


def _at(t, s, lat, dy=0.0):
    x, y, z = t.point(s, lat)
    return (x, y + dy, z)


# --------------------------------------------------------------------------- cars

CARS = ["formula", "gt", "touring", "stock", "kart", "rally"]
WHEELS = {  # radius, width, x (half track), front z, rear z
    "formula": (0.33, 0.38, 0.8, 1.65, -1.5), "gt": (0.34, 0.32, 0.86, 1.38, -1.38),
    "touring": (0.32, 0.26, 0.78, 1.35, -1.35), "stock": (0.34, 0.3, 0.84, 1.45, -1.45),
    "kart": (0.14, 0.16, 0.56, 0.52, -0.52), "rally": (0.33, 0.24, 0.78, 1.28, -1.28),
}


def _number_uv(n):
    return TX.NUMBER_ROUNDELS[(int(n) - 1) % 9]


def _sedan(body, length, width, floor, top, cab, c0, c1, paint, rake=0.35, nose=0.35, tail=0.25):
    hl = length / 2
    prof = [(-hl, floor + 0.1), (-hl + 0.1, floor), (hl - 0.1, floor), (hl, floor + 0.1),
            (hl, top - nose * 0.6), (hl - nose, top), (-hl + tail, top), (-hl, top - tail * 0.6)]
    body.merge(extrude(prof, width, paint))
    inset = 0.14
    shape = [(c0, top), (c1, top), (c1 - rake * 0.9, top + cab), (c0 + rake * 0.6, top + cab)]
    body.merge(extrude(shape, width - 2 * inset, {"default": "glass", "top": paint}))
    body.merge(box(width - 2 * inset - 0.02, 0.05, (c1 - c0) - rake * 1.5 - 0.05, paint,
                   center=(0.0, top + cab + 0.025, (c0 + c1) / 2 - rake * 0.15)))


def car(variant="gt", seed=0, paint="auto", number=0, spin=0.0):
    """A race car (see the module doc): paint one of RACE_PAINTS (auto: by seed), number 1-9 (0: by
    seed). spin: the wheels' turn (radians), for the drive clip."""
    rng = random.Random(f"racing-car-{variant}-{seed}")
    paint = paint if paint in TX.RACE_PAINTS else rng.choice(TX.RACE_PAINTS)
    second = rng.choice([p for p in ("car_white", "car_black", "car_yellow", "race_silver") if p != paint])
    number = int(number) or rng.randint(1, 9)
    num = _number_uv(number)
    r, ww, hx, zf, zr = WHEELS[variant]
    m = _model(f"racing_car_{variant}_{seed}", kind="vehicle", cls=variant, paint=paint, number=number,
               wheel_radius=r)
    body = Mesh()
    if variant == "formula":
        body.merge(box(0.72, 0.42, 2.2, paint, center=(0.0, 0.42, 0.25)))                     # the tub
        body.merge(box(0.36, 0.26, 1.6, paint, center=(0.0, 0.32, 1.95), top=(0.55, 0.7)))   # nose
        body.merge(box(0.6, 0.5, 1.5, paint, center=(0.0, 0.5, -1.4), top=(0.45, 0.6)))      # engine cover
        for sx in (-1, 1):
            body.merge(box(0.42, 0.36, 1.5, paint, center=(sx * 0.56, 0.36, -0.35), top=(0.8, 0.9)))  # sidepods
            body.merge(box(0.04, 0.24, 0.5, "carbon", center=(sx * 0.92, 0.2, 2.5)))           # wing endplates
            body.merge(box(0.04, 0.5, 0.5, "carbon", center=(sx * 0.52, 0.85, -2.3)))
        body.merge(box(1.86, 0.05, 0.55, "carbon", center=(0.0, 0.1, 2.5)))                   # front wing
        body.merge(box(1.06, 0.06, 0.42, paint, center=(0.0, 1.06, -2.3)))                    # rear wing
        body.merge(box(1.06, 0.05, 0.25, second, center=(0.0, 0.9, -2.22)))
        body.merge(box(0.08, 0.45, 0.15, "carbon", center=(0.0, 0.75, -2.1)))
        body.merge(sphere(0.16, rng.choice(["paint_yellow", "car_white", "race_red"]), 5, 7, center=(0.0, 0.8, 0.0)))
        body.merge(box(0.06, 0.06, 0.9, "carbon", center=(0.0, 0.98, 0.35)))                  # the halo
        for sx in (-1, 1):
            body.merge(box(0.05, 0.3, 0.05, "carbon", center=(sx * 0.3, 0.8, -0.05)))
            decal(body, (sx * 0.31, 0.62, -1.3), (0.0, 0.0, -sx * 1.0), 0.42, 0.42, "race_numbers", num)
        body.merge(box(0.3, 0.02, 1.4, second, center=(0.0, 0.635, 0.4)))                    # a stripe
    elif variant == "kart":
        body.merge(box(1.0, 0.05, 1.5, "gunmetal", center=(0.0, 0.1, 0.0)))                   # the tray
        body.merge(box(0.7, 0.2, 0.35, paint, center=(0.0, 0.2, 0.82), top=(0.9, 0.8)))       # nose fairing
        for sx in (-1, 1):
            body.merge(box(0.22, 0.18, 0.7, paint, center=(sx * 0.55, 0.18, 0.0)))            # side pods
            decal(body, (sx * 0.665, 0.19, 0.0), (0.0, 0.0, -sx * 1.0), 0.18, 0.18, "race_numbers", num)
        body.merge(box(0.42, 0.45, 0.4, "plastic_grey", center=(0.0, 0.33, -0.25)))           # seat
        body.merge(box(0.42, 0.5, 0.32, paint, center=(0.0, 0.62, -0.25)))                    # driver's suit
        body.merge(sphere(0.15, second, 5, 7, center=(0.0, 1.0, -0.2)))                       # helmet
        body.merge(cylinder(0.02, 0.02, 0.5, "gunmetal", 5, "z", (0.0, 0.42, 0.3)))
        body.merge(cylinder(0.13, 0.13, 0.03, "tyre", 8, "z", (0.0, 0.55, 0.12)))           # steering wheel
        body.merge(cylinder(0.05, 0.05, 0.3, "chrome", 6, "z", (0.2, 0.2, -0.85)))            # exhaust
        body.merge(box(1.0, 0.12, 0.12, "plastic_grey", center=(0.0, 0.15, -0.85)))           # rear bumper
    else:
        dims = {"gt": (4.6, 2.0, 0.16, 0.85, 0.42, -1.0, 0.7, 0.5, 0.5, 0.45),
                "touring": (4.5, 1.8, 0.22, 0.9, 0.55, -1.3, 0.85, 0.35, 0.35, 0.25),
                "stock": (5.1, 1.95, 0.24, 1.0, 0.55, -1.45, 0.9, 0.4, 0.45, 0.3),
                "rally": (4.1, 1.8, 0.36, 1.05, 0.6, -1.6, 0.65, 0.4, 0.4, 0.15)}
        length, width, floor, top, cab, c0, c1, rake, nose, tail = dims[variant]
        _sedan(body, length, width, floor, top, cab, c0, c1, paint, rake, nose, tail)
        hl, hw = length / 2, width / 2
        body.merge(box(0.5, 0.012, length - 0.3, second, center=(-0.0, top + 0.006, 0.0)))     # stripe on the bonnet
        for sx in (-1, 1):                                                                   # numbers on the doors
            decal(body, (sx * (hw + 0.01), (floor + top) / 2 + 0.05, -0.15), (0.0, 0.0, -sx * 1.0),
                  0.55, 0.55, "race_numbers", num)
            decal(body, (sx * (hw - 0.3), top - 0.18, hl + 0.01), (1.0, 0.0, 0.0), 0.32, 0.12, "lamp_white")
            decal(body, (sx * (hw - 0.25), top - 0.16, -hl - 0.01), (-1.0, 0.0, 0.0), 0.3, 0.12, "lamp_red")
        if variant in ("gt", "stock", "touring"):                                            # a rear wing
            hgt = {"gt": 0.38, "stock": 0.12, "touring": 0.2}[variant]
            body.merge(box(width - 0.2, 0.05, 0.36, "carbon" if variant == "gt" else paint,
                           center=(0.0, top + hgt, -hl + 0.3)))
            for sx in (-1, 1):
                body.merge(box(0.05, hgt, 0.2, "carbon", center=(sx * (hw - 0.35), top + hgt / 2, -hl + 0.3)))
        if variant == "stock":                                                               # a roof number
            decal(body, (0.0, top + cab + 0.06, (c0 + c1) / 2 - 0.1), (1.0, 0.0, 0.0), 0.8, 0.8, "race_numbers", num,
                  up=(0.0, 0.0, -1.0))
        if variant == "rally":
            body.merge(box(0.4, 0.1, 0.35, "gunmetal", center=(0.0, top + cab + 0.1, c0 + 0.5)))      # roof vent
            body.merge(box(1.2, 0.18, 0.12, "gunmetal", center=(0.0, top + 0.12, hl - 0.25)))         # light pod
            for k in range(4):
                decal(body, (-0.45 + k * 0.3, top + 0.12, hl - 0.18), (1.0, 0.0, 0.0), 0.2, 0.14, "lamp_white")
            for sx in (-1, 1):
                for z in (zf - 0.45, zr - 0.45):
                    body.merge(box(0.28, 0.3, 0.02, "tyre", center=(sx * (hx - 0.02), floor + 0.05, z)))  # mud flaps
        for z in (hl, -hl):
            body.merge(box(width + 0.02, 0.16, 0.12, "carbon" if variant == "gt" else "plastic_grey",
                           center=(0.0, floor + 0.1, z)))
    m.add("body", body)
    names = {"fl": (hx, zf), "fr": (-hx, zf), "rl": (hx, zr), "rr": (-hx, zr)}
    for name, (x, z) in names.items():
        wide = ww * (1.25 if variant in ("formula", "kart") and name[0] == "r" else 1.0)
        wheel = cylinder(r, r, wide, "tyre", 10, "x", (0.0, 0.0, 0.0), cap_mats=("metal", "metal"))
        m.add(f"wheel_{name}", wheel, (x, r, z), (spin, 0.0, 0.0), parent="body")
    m.meta["wheels"] = [f"wheel_{k}" for k in names]
    m.meta["front_wheels"] = ["wheel_fl", "wheel_fr"]
    for w in m.meta["wheels"]:                 # the wheels roll about x (a Rig's joints); steer them with turn
        m.meta.setdefault("joints", []).append({"part": w, "axis": "x", "type": "rotate",
                                                "range": [0.0, 2 * math.pi], "spin": True})
    return m


def car_clips(variant, seed):
    """idle; drive: the wheels turning (10-sided, so four frames of a 36 degree turn loop)."""
    return {"idle": {"models": [car(variant, seed)], "fps": 1, "loop": True, "rigid": True},
            "drive": {"models": [car(variant, seed, spin=k * (2 * math.pi / 10) / 4) for k in range(4)], "fps": 16,
                      "loop": True, "rigid": True}}


# --------------------------------------------------------------------------- round the track

def gantry(variant="lights", seed=0, span=16.0, lit=0):
    """The start gantry across the road (its posts at x = +-span/2, facing +z, the cars coming from -z):
    lights, five pods of red lamps (parts lamp_1...lamp_5; `lit` of them on, counting from the left), or
    an arch (red and white, a chequered banner)."""
    m = _model(f"racing_gantry_{variant}_{seed}", kind="gantry", span=span)
    g = Mesh()
    hs = span / 2
    if variant == "arch":
        k = 14
        for i in range(k):
            a0, a1 = math.pi * i / k, math.pi * (i + 1) / k
            x0, y0 = -hs * math.cos(a0), 0.5 + 5.5 * math.sin(a0)
            x1, y1 = -hs * math.cos(a1), 0.5 + 5.5 * math.sin(a1)
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            ln = math.hypot(x1 - x0, y1 - y0)
            seg = box(0.7, ln + 0.05, 0.7, "race_red" if i % 2 == 0 else "car_white", center=(0.0, 0.0, 0.0))
            ang = math.atan2(y1 - y0, x1 - x0) - math.pi / 2
            ca, sa = math.cos(ang), math.sin(ang)
            mat4 = [[ca, -sa, 0, cx], [sa, ca, 0, cy], [0, 0, 1, 0], [0, 0, 0, 1]]
            g.merge(seg, mat4)
        for sx in (-1, 1):
            g.merge(box(0.9, 0.5, 0.9, "race_red", center=(sx * hs, 0.25, 0.0)))
        decal(g, (0.0, 5.0, 0.4), (1.0, 0.0, 0.0), span * 0.55, 1.0, "chequer", (0, 0, 1, 0.12))
        decal(g, (0.0, 5.0, -0.4), (-1.0, 0.0, 0.0), span * 0.55, 1.0, "chequer", (0, 0, 1, 0.12))
        m.add("arch", g)
        return m
    for sx in (-1, 1):
        g.merge(box(0.5, 7.0, 0.5, "gunmetal", center=(sx * hs, 3.5, 0.0)))
    g.merge(box(span + 0.5, 0.8, 0.6, "gunmetal", center=(0.0, 6.6, 0.0)))
    decal(g, (0.0, 6.6, -0.31), (-1.0, 0.0, 0.0), span * 0.7, 0.7, "chequer", (0, 0, 1, 0.1))
    decal(g, (0.0, 6.6, 0.31), (1.0, 0.0, 0.0), span * 0.7, 0.7, "chequer", (0, 0, 1, 0.1))
    m.add("frame", g)
    for k in range(5):
        pod = Mesh()
        pod.merge(box(0.6, 1.3, 0.35, "panel_dark", center=(0.0, 0.0, 0.0)))
        on = k < lit
        for dy in (0.3, -0.3):
            decal(pod, (0.0, dy, -0.18), (-1.0, 0.0, 0.0), 0.36, 0.36, "lamp_red" if on else "gunmetal")
        m.add(f"lamp_{k + 1}", pod, ((k - 2) * 0.9, 5.6, 0.0), parent="frame")
    m.meta["lamps"] = [f"lamp_{k + 1}" for k in range(5)]
    return m


def gantry_clips(variant, seed):
    """countdown (lights): the five lights come on one a second, then all go out: go."""
    if variant != "lights":
        return {"idle": {"models": [gantry(variant, seed)], "fps": 1, "loop": True, "rigid": True}}
    return {"idle": {"models": [gantry(variant, seed)], "fps": 1, "loop": True, "rigid": True},
            "countdown": {"models": [gantry(variant, seed, lit=k) for k in (0, 1, 2, 3, 4, 5, 0)], "fps": 1,
                          "loop": False, "rigid": True}}


def grandstand(variant="covered", seed=0, length=36.0, crowd=0.7):
    """A grandstand facing +z (the track in front): rows of seats with spectators; covered: a roof on
    columns over it, advertising along its front."""
    rng = random.Random(f"racing-stand-{variant}-{seed}")
    m = stand(length, 10, 0.45, 0.8, 0.8, crowd, rng)
    m.name = f"racing_grandstand_{variant}_{seed}"
    m.meta["kind"] = "grandstand"
    top = m.meta.get("top", 5.3)
    depth = m.meta.get("depth", 8.0)
    extra = Mesh()
    hl = length / 2
    if variant == "covered":
        for x in [-hl + 0.3 + k * (length - 0.6) / 4 for k in range(5)]:
            extra.merge(box(0.35, top + 4.0, 0.35, "steel", center=(x, (top + 4.0) / 2, -depth - 0.3)))
        roof = box(length + 1.0, 0.25, depth + 3.0, "roof_metal", center=(0.0, 0.0, 0.0))
        tilt = math.atan2(1.5, depth + 3.0)
        ca, sa = math.cos(tilt), math.sin(tilt)
        mat4 = [[1, 0, 0, 0], [0, ca, -sa, top + 4.7], [0, sa, ca, -(depth + 3.0) / 2 + 1.5], [0, 0, 0, 1]]
        extra.merge(roof, mat4)
    band = TX.AD_BANDS[rng.randrange(len(TX.AD_BANDS))]
    decal(extra, (0.0, 0.42, 0.03), (1.0, 0.0, 0.0), length * 0.9, 0.7, "ad_board", band)
    m.add("roof" if variant == "covered" else "front", extra)
    return m


def pit_building(variant="garages", seed=0, garages=8):
    """The pit garages, their doors facing +z (onto the pit lane), offices with windows above, a race
    control tower at the right-hand end."""
    rng = random.Random(f"racing-pits-{seed}")
    m = _model(f"racing_pit_building_{variant}_{seed}", kind="building")
    g = Mesh()
    bay = 6.0
    length = garages * bay
    hl = length / 2
    g.merge(box(length, 5.0, 12.0, {"default": "cladding", "top": "roof_tar"}, center=(0.0, 2.5, -6.0)))
    for k in range(garages):
        x = -hl + bay * (k + 0.5)
        if rng.random() < 0.5:
            decal(g, (x, 2.0, 0.02), (1.0, 0.0, 0.0), 4.6, 4.0, "roll_shutter")
        else:
            decal(g, (x, 2.0, 0.02), (1.0, 0.0, 0.0), 4.6, 4.0, "tile_dark")
        decal(g, (x, 4.5, 0.03), (1.0, 0.0, 0.0), 1.4, 0.6, "race_numbers", _number_uv(k + 1))
    g.merge(box(length, 3.5, 10.0, {"default": "glass", "top": "roof_tar"}, center=(0.0, 6.75, -6.5)))
    g.merge(box(length + 1.0, 0.3, 13.0, "concrete", center=(0.0, 8.65, -6.0)))
    band = TX.AD_BANDS[rng.randrange(len(TX.AD_BANDS))]
    decal(g, (0.0, 8.65, 0.52), (1.0, 0.0, 0.0), length * 0.8, 0.3, "ad_board", band)
    g.merge(box(9.0, 16.0, 9.0, {"default": "cladding", "top": "roof_tar"}, center=(hl + 5.0, 8.0, -5.0)))
    g.merge(box(10.0, 3.0, 10.0, {"default": "glass", "top": "roof_metal"}, center=(hl + 5.0, 17.5, -5.0)))
    m.add("building", g)
    m.meta["length"] = length + 10.0
    return m


def billboard(variant="board", seed=0):
    """An advertising board facing +z: board, 6 m by 2.5 m on legs; banner, a low banner on posts."""
    rng = random.Random(f"racing-billboard-{variant}-{seed}")
    band = TX.AD_BANDS[rng.randrange(len(TX.AD_BANDS))]
    m = _model(f"racing_billboard_{variant}_{seed}", kind="prop")
    g = Mesh()
    if variant == "banner":
        for x in (-1.6, 1.6):
            g.merge(box(0.08, 1.2, 0.08, "gunmetal", center=(x, 0.6, 0.0)))
        g.merge(box(3.2, 0.8, 0.04, "plastic_grey", center=(0.0, 0.7, 0.0)))
        decal(g, (0.0, 0.7, 0.03), (1.0, 0.0, 0.0), 3.1, 0.75, "ad_board", band)
    else:
        for x in (-2.2, 2.2):
            g.merge(box(0.2, 4.0, 0.2, "gunmetal", center=(x, 2.0, -0.15)))
        g.merge(box(6.2, 2.6, 0.2, "panel_dark", center=(0.0, 3.0, 0.0)))
        decal(g, (0.0, 3.0, 0.11), (1.0, 0.0, 0.0), 6.0, 2.4, "ad_board", band)
    m.add("board", g)
    return m


def marshal_post(variant="post", seed=0):
    """A marshal's post facing +z: a small white hut behind a low wall, flags on a pole."""
    m = _model(f"racing_marshal_post_{seed}", kind="prop")
    g = Mesh()
    g.merge(box(1.8, 2.3, 1.6, {"default": "white_paint", "top": "roof_metal"}, center=(0.0, 1.15, -0.8)))
    decal(g, (0.0, 1.5, 0.01), (1.0, 0.0, 0.0), 1.2, 0.6, "glass")
    g.merge(box(2.4, 1.0, 0.2, "cast_concrete", center=(0.0, 0.5, 0.5)))
    g.merge(cylinder(0.04, 0.04, 3.4, "gunmetal", 5, "y", (1.0, 1.7, 0.4)))
    g.merge(box(0.02, 0.5, 0.7, "paint_yellow", center=(1.0, 3.1, 0.05)))
    m.add("post", g)
    return m


def light_tower(variant="tower", seed=0):
    """A floodlight tower facing +z: a 28 m mast with a bank of lamps."""
    m = _model(f"racing_light_tower_{seed}", kind="prop")
    g = Mesh()
    g.merge(cylinder(0.45, 0.25, 28.0, "galvanised", 8, "y", (0.0, 14.0, 0.0)))
    g.merge(box(4.0, 2.2, 0.5, "gunmetal", center=(0.0, 28.5, 0.3)))
    for r in range(2):
        for c in range(4):
            decal(g, (-1.5 + c * 1.0, 28.0 + r * 1.0, 0.56), (1.0, 0.0, 0.0), 0.8, 0.8, "lamp_white")
    m.add("mast", g)
    return m


def tyre_stack(variant="stack", seed=0, rows=3, columns=4):
    """A wall of stacked tyres, strapped (stack), or a loose pile (pile)."""
    rng = random.Random(f"racing-tyres-{variant}-{seed}")
    m = _model(f"racing_tyre_stack_{variant}_{seed}", kind="prop")
    g = Mesh()
    if variant == "pile":
        for k in range(6):
            x, z = rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0)
            g.merge(cylinder(0.33, 0.33, 0.24, "tyre", 10, "y", (x, 0.12 + 0.24 * (k % 2), z),
                             cap_mats=("tyre", "tyre")))
    else:
        for c in range(columns):
            for r in range(rows):
                g.merge(cylinder(0.33, 0.33, 0.25, "tyre", 10, "y", ((c - (columns - 1) / 2) * 0.66, 0.125 + r * 0.25,
                                                                     0.0), cap_mats=("tyre", "tyre")))
    m.add("tyres", g)
    return m


def podium(variant="podium", seed=0):
    """The podium: three steps (2nd, 1st, 3rd from the left) with their numbers, facing +z."""
    m = _model(f"racing_podium_{seed}", kind="prop")
    g = Mesh()
    for x, h, n in ((-1.6, 0.8, 2), (0.0, 1.2, 1), (1.6, 0.5, 3)):
        g.merge(box(1.5, h, 1.5, {"default": "white_paint", "top": "race_red"}, center=(x, h / 2, 0.0)))
        decal(g, (x, h / 2, 0.76), (1.0, 0.0, 0.0), 0.5, 0.5, "race_numbers", _number_uv(n))
    m.add("podium", g)
    return m


BUILDERS = {"racing/gantry": gantry, "racing/grandstand": grandstand, "racing/pit_building": pit_building,
            "racing/billboard": billboard, "racing/marshal_post": marshal_post, "racing/light_tower": light_tower,
            "racing/tyre_stack": tyre_stack, "racing/podium": podium}


def venue(variant="circuit", seed=0, length=0, trees=False, corners=()):
    """A track and its scenery as one prefab (trees, from the forest kit, only if trees=True)."""
    from ..registry import build
    t_model = track(variant, seed, length, corners)
    t = RT.Track(variant, seed, length, corners)
    scene = asm.scene(f"racing_venue_{variant}_{seed}", LAYOUT, kind="venue", track=t_model.meta["track"],
                      sections=t_model.meta["sections"])
    asm.place(scene, t_model, (0.0, 0.0, 0.0), name="track")
    asm.place(scene, ground(variant, seed, length, corners=corners), (0.0, 0.0, 0.0), name="ground")
    cache = {}
    for p in t.scenery(seed):
        if p["role"] == "tree" and not trees:
            continue
        key = (p["asset"], p["variant"], p["seed"] % 4, tuple(sorted((p.get("params") or {}).items())))
        if key not in cache:
            if p["asset"] in BUILDERS:
                cache[key] = BUILDERS[p["asset"]](p["variant"], p["seed"] % 4, **(p.get("params") or {}))
            else:
                cache[key] = build(p["asset"], p["variant"], p["seed"] % 4)
        asm.place(scene, cache[key], tuple(p["pos"]), turn=p["yaw"])
    return scene


_STYLES = list(RT.STYLES)
register("racing", "track", track, _STYLES, ("racing", "track", "road", "terrain"), LAYOUT,
         doc="whole race tracks: circuits, street tracks, banked ovals, kart tracks and dirt rally loops, with "
             "kerbs, run-off, barriers, lines, the start and the pit lane",
         params={"length": Param(0, 0, 8000, "about how long, in metres (0: the style's own range)"),
                 "corners": Param((), doc="the layout by hand: corner points (x, z) or (x, z, radius), in metres")})
register("racing", "car", car, CARS, ("racing", "vehicle", "car"), LAYOUT, clips=car_clips,
         doc="race cars: formula, GT, touring, stock, kart and rally, numbered, with turning wheels",
         params={"paint": Param("auto", doc="auto or one of the race paints",
                                choices=["auto"] + TX.RACE_PAINTS),
                 "number": Param(0, 0, 9, "the racing number (0: by seed)")})
register("racing", "gantry", gantry, ["lights", "arch"], ("racing", "prop", "start"), LAYOUT, clips=gantry_clips,
         params={"span": Param(16.0, 6.0, 40.0, "metres between the posts"),
                 "lit": Param(0, 0, 5, "how many of the red lights are on")})
register("racing", "grandstand", grandstand, ["covered", "open"], ("racing", "stand", "building"), LAYOUT,
         params={"length": Param(36.0, 12.0, 120.0, "metres long"),
                 "crowd": Param(0.7, 0.0, 1.0, "the share of seats with spectators in them")})
register("racing", "pit_building", pit_building, ["garages"], ("racing", "building"), LAYOUT,
         params={"garages": Param(8, 2, 20, "how many garages")})
register("racing", "billboard", billboard, ["board", "banner"], ("racing", "prop", "sign"), LAYOUT)
register("racing", "marshal_post", marshal_post, ["post"], ("racing", "prop"), LAYOUT)
register("racing", "light_tower", light_tower, ["tower"], ("racing", "prop", "light"), LAYOUT)
register("racing", "tyre_stack", tyre_stack, ["stack", "pile"], ("racing", "prop", "barrier"), LAYOUT)
register("racing", "podium", podium, ["podium"], ("racing", "prop"), LAYOUT)
register("racing", "ground", ground, _STYLES, ("racing", "terrain", "ground"), LAYOUT,
         doc="the land round a track: a heightfield just under the road, blending between its parts",
         params={"length": Param(0, 0, 8000, "the track's length, as for racing/track"),
                 "cell": Param(10.0, 2.0, 32.0, "metres between the heights"),
                 "margin": Param(100.0, 0.0, 600.0, "how far the land reaches past the track"),
                 "corners": Param((), doc="the layout by hand: corner points (x, z) or (x, z, radius), in metres")})
register("racing", "venue", venue, _STYLES, ("racing", "prefab", "venue"), LAYOUT,
         doc="a race track with its grandstands, pits, start gantry, billboards and posts, as one prefab",
         params={"length": Param(0, 0, 8000, "about how long, in metres (0: the style's own range)"),
                 "trees": Param(False, doc="trees round it, from the forest kit"),
                 "corners": Param((), doc="the layout by hand: corner points (x, z) or (x, z, radius), in metres")})
