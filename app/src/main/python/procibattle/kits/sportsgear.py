"""Sports equipment, in the "sports" atlas (beside the sports kit's fields,
goals, nets and hoops):

  sportsgear/ball   football, basketball, volleyball, gridiron ball, rugby
                    ball, baseball, softball, tennis ball, cricket ball,
                    bowling ball, medicine ball, dodgeball, beach ball,
                    table-tennis ball, hockey puck, shuttlecock, flying disc
                    and discus. meta["ball"] holds what a game's physics
                    needs: radius (m), mass (kg), bounce (restitution), drag
                    and the sound it makes when struck (a procibattle.foley
                    name). Clips: idle, bounce, roll and spin (a puck, disc
                    or shuttlecock slides or spins instead of bouncing).
  sportsgear/held   bat, cricket bat, tennis racket, badminton racket,
                    table-tennis paddle, hockey stick, javelin, relay baton,
                    baseball mitt, boxing glove and ski pole, each with a
                    "grip" socket like the items kit's (a character's hand_r
                    takes it) and meta["hold"] for the figure's arms.
  sportsgear/board  skateboard (its wheels turn: the drive clip), snowboard,
                    surfboard and a pair of skis, with a "feet" socket on top
                    and meta["ride"] (stance and deck height).
  sportsgear/gym    dumbbell, dumbbell rack, barbell, squat rack, weight
                    bench, kettlebell, plate tree, mats, plyo box, training
                    cones, ball rack, ball cart, treadmill, exercise bike,
                    rowing machine, punch bag, pull-up bar and balance beam.
                    Moving parts (a bike's flywheel and cranks, a treadmill's
                    rollers, a rower's seat, a punch bag) have a clip.

The characters' sport clips (figure.SPORT_CLIPS: bat_swing, forehand,
kick, throw, shoot, dribble, slapshot, lift, board) use them; each clip's
"contact" is the frame where the ball is struck or let go.

Sizes are real-world metres; balls sit on y = 0, held items hang from
their grip, boards and gym gear stand on the ground facing +Z. Plain
patterns only: no team colours, marks or lettering. Standard library only.
"""

import copy
import math

from .. import assembly as asm
from ..mesh import (Mesh, Model, box, compose, cylinder, loft, normalize, rot_x, rot_z, scale, sphere, translate,
                    uv_density)
from ..registry import Param, register
from . import houses as H
from .items import hoop, tube

LAYOUT = "sports"
TAU = 2 * math.pi
PAINTS = ["race_red", "race_blue", "race_green", "race_orange", "race_purple", "paint_yellow"]


def _rng(*key):
    return H.rng_for("sportsgear", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


def _finish(m):
    (x0, _, z0), (x1, y1, z1) = m.world_mesh().bounds()
    m.meta.update(height=round(y1, 3), footprint=[round(x1 - x0, 3), round(z1 - z0, 3)])
    return m


# --------------------------------------------------------------------------- geodesic balls

_ICO_F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
          (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
          (8, 6, 7), (9, 8, 1)]
_PHI = (1 + 5 ** 0.5) / 2
ICO = [normalize(p) for p in [(-1, _PHI, 0), (1, _PHI, 0), (-1, -_PHI, 0), (1, -_PHI, 0), (0, -1, _PHI),
                               (0, 1, _PHI), (0, -1, -_PHI), (0, 1, -_PHI), (_PHI, 0, -1), (_PHI, 0, 1),
                               (-_PHI, 0, -1), (-_PHI, 0, 1)]]
_GEO = {}


def _geodesic(level):
    """A unit icosphere: (vertices, faces), each face split in four `level` times."""
    if level not in _GEO:
        v, f = list(ICO), list(_ICO_F)
        for _ in range(level):
            cache, nf = {}, []

            def mid(a, b):
                k = (min(a, b), max(a, b))
                if k not in cache:
                    v.append(normalize(tuple((v[a][i] + v[b][i]) / 2 for i in range(3))))
                    cache[k] = len(v) - 1
                return cache[k]
            for a, b, c in f:
                ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
                nf += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
            f = nf
        _GEO[level] = (v, f)
    return _GEO[level]


def _geo_ball(r, paint, level=2, centre=(0.0, 0.0, 0.0), stretch=(1.0, 1.0, 1.0)):
    """A round ball of radius r; paint(direction) gives each face's material (panels, stripes)."""
    v, f = _geodesic(level)
    mesh = Mesh()
    with uv_density(max(r, 0.05)):
        for tri in f:
            pts = [v[i] for i in tri]
            c = normalize(tuple(sum(p[i] for p in pts) / 3 for i in range(3)))
            mesh.poly([tuple(centre[i] + p[i] * r * stretch[i] for i in range(3)) for p in pts], paint(c),
                      outward=c)
    return mesh


def seam_curve(r, a=0.72, n=48):
    """The two-lobed seam of a baseball or tennis ball (it lies on the sphere), as points."""
    b = 1 - a
    pts = []
    for k in range(n):
        t = TAU * k / n
        p = (a * math.cos(t) + b * math.cos(3 * t), a * math.sin(t) - b * math.sin(3 * t),
             2 * math.sqrt(a * b) * math.sin(2 * t))
        pts.append(tuple(c * r for c in normalize(p)))
    return pts


# name: (radius, mass kg, bounce, drag, struck sound, sport)
BALLS = {
    "football": (0.11, 0.43, 0.75, 0.25, "ball_kick", "football"),
    "basketball": (0.12, 0.62, 0.8, 0.3, "ball_bounce", "basketball"),
    "volleyball": (0.105, 0.27, 0.7, 0.35, "ball_bounce", "volleyball"),
    "gridiron": (0.085, 0.41, 0.5, 0.15, "ball_kick", "american football"),
    "rugby": (0.095, 0.44, 0.5, 0.18, "ball_kick", "rugby"),
    "baseball": (0.037, 0.145, 0.55, 0.3, "bat_crack", "baseball"),
    "softball": (0.048, 0.19, 0.5, 0.3, "bat_crack", "softball"),
    "tennis": (0.034, 0.058, 0.75, 0.55, "racket_hit", "tennis"),
    "cricket": (0.036, 0.16, 0.5, 0.3, "bat_crack", "cricket"),
    "bowling": (0.108, 6.5, 0.1, 0.05, "weights_clank", "bowling"),
    "medicine": (0.15, 4.0, 0.15, 0.1, "ball_kick", "training"),
    "dodgeball": (0.1, 0.3, 0.7, 0.35, "ball_bounce", "dodgeball"),
    "beach": (0.25, 0.15, 0.65, 1.2, "ball_bounce", "beach games"),
    "ping_pong": (0.02, 0.0027, 0.9, 1.4, "racket_hit", "table tennis"),
    "puck": (0.038, 0.17, 0.2, 0.05, "puck_hit", "ice hockey"),
    "shuttlecock": (0.034, 0.005, 0.1, 4.0, "racket_hit", "badminton"),
    "disc": (0.135, 0.175, 0.3, 0.4, "ball_bounce", "flying disc"),
    "discus": (0.11, 2.0, 0.1, 0.1, "weights_clank", "athletics"),
}
FLAT = {"puck", "disc", "discus", "shuttlecock"}   # these spin and slide rather than bounce and roll


def _ball_mesh(variant, rng, low=False):
    """(mesh centred on the ball's middle, how far the middle sits above the ground);
    low: fewer faces, for balls by the dozen in racks and carts."""
    r = BALLS[variant][0]
    mesh = Mesh()

    def geo_ball(r, paint, level=2, **kw):
        return _geo_ball(r, paint, 1 if low else level, **kw)
    if variant == "football":   # dark pentagons on white, where an icosahedron's corners point
        def paint(c):
            return "rubber_black" if max(sum(c[i] * p[i] for i in range(3)) for p in ICO) > 0.93 else "ball_white"
        mesh.merge(geo_ball(r, paint, 3))
        return mesh, r
    if variant == "basketball":  # pebbled orange, two great-circle seams and two curved ones
        mesh.merge(geo_ball(r, lambda c: "ball_orange", 2))
        for axis in ("x", "z"):
            mesh.merge(hoop(r * 1.002, 0.0025, "rubber_black", 0.0, 16 if low else 32, axis))
        for s in (1, -1):
            mesh.merge(hoop(r * 0.78, 0.0025, "rubber_black", s * r * 0.63, 14 if low else 28, "x"))
        return mesh, r
    if variant == "volleyball":  # three-colour panels, by which axis each face looks along
        cols = ["ball_white", rng.pick(["plastic_blue", "race_blue"]), "paint_yellow"]
        mesh.merge(geo_ball(r, lambda c: cols[max(range(3), key=lambda i: abs(c[i]))], 3))
        return mesh, r
    if variant in ("gridiron", "rugby"):  # a prolate ball lying along z
        long_ = 0.145 if variant == "gridiron" else 0.15
        st = (r / long_, r / long_, 1.0)
        mat = "ball_leather" if variant == "gridiron" else "ball_white"
        mesh.merge(geo_ball(long_, lambda c: mat, 2, stretch=st))
        if variant == "gridiron":  # white laces along the top
            mesh.merge(box(0.008, 0.004, 0.085, "ball_white", center=(0.0, r + 0.0005, 0.0)))
            for k in range(6):
                mesh.merge(box(0.024, 0.004, 0.005, "ball_white", center=(0.0, r + 0.001, -0.035 + k * 0.014)))
        else:  # two coloured bands round the ends
            band = rng.pick(PAINTS)
            for s in (1, -1):
                z = s * 0.075
                mesh.merge(hoop(r * math.sqrt(1 - (z / long_) ** 2) * 1.004, 0.004, band, z, 24, "z"))
        return mesh, r
    if variant in ("baseball", "softball", "tennis"):
        skin = {"baseball": "ball_white", "softball": "paint_yellow", "tennis": "felt_yellow"}[variant]
        mesh.merge(geo_ball(r, lambda c: skin, 2))
        mesh.merge(tube(seam_curve(r * 1.01), r * 0.06, "paint_red" if variant != "tennis" else "ball_white", 4,
                        closed=True))
        return mesh, r
    if variant == "cricket":   # red leather, a raised seam round the middle
        mesh.merge(geo_ball(r, lambda c: "paint_red", 2))
        for dz in (-0.003, 0.003):
            mesh.merge(hoop(r * 1.0, 0.0018, "ball_white", dz, 28, "z"))
        return mesh, r
    if variant == "bowling":   # swirled resin with three finger holes near the top
        mesh.merge(geo_ball(r, lambda c: "bowling_swirl", 3))
        for x, z, hr in ((0.0, -0.04, 0.012), (-0.014, 0.028, 0.01), (0.014, 0.028, 0.01)):
            surf = math.sqrt(r * r - x * x - z * z)
            mesh.merge(cylinder(hr, hr, 0.026, "rubber_black", 10, "y", (x, surf - 0.0125, z)))
        return mesh, r
    if variant == "medicine":  # leather with a rubber grip band
        mesh.merge(geo_ball(r, lambda c: "ball_leather", 2))
        mesh.merge(hoop(r * 1.0, 0.012, "rubber_black", 0.0, 28, "y"))
        return mesh, r
    if variant == "dodgeball":
        col = rng.pick(["paint_red", "race_blue", "race_purple"])
        mesh.merge(geo_ball(r, lambda c: col, 2))
        return mesh, r
    if variant == "beach":     # six coloured gores with white caps at the poles
        cols = ["paint_red", "ball_white", "race_blue", "paint_yellow", "race_green", "ball_white"]

        def paint(c):
            if abs(c[1]) > 0.93:
                return "ball_white"
            return cols[int((math.atan2(c[2], c[0]) % TAU) / TAU * 6) % 6]
        mesh.merge(geo_ball(r, paint, 3))
        return mesh, r
    if variant == "ping_pong":
        col = rng.pick(["ball_white", "race_orange"])
        mesh.merge(geo_ball(r, lambda c: col, 1))
        return mesh, r
    if variant == "puck":
        mesh.merge(cylinder(r, r, 0.0254, "rubber_black", 20, "y"))
        return mesh, 0.0127
    if variant == "shuttlecock":   # a cork nose and a flared skirt of feathers, lying on its side
        sk = Mesh()
        sk.merge(sphere(0.013, "paint_cream", 4, 10, (0.0, 0.0, 0.0), hemisphere=True), rot_x(-math.pi / 2))
        rings = []
        for y, rr in ((0.0, 0.014), (0.062, 0.033)):
            rings.append([(rr * math.cos(k * TAU / 14), y, rr * math.sin(k * TAU / 14)) for k in range(14)])
        sk.merge(loft(rings, "net_white", caps=(False, False)))
        sk.merge(loft(list(reversed(rings)), "net_white", caps=(False, False)))  # seen from inside too
        sk.merge(hoop(0.022, 0.0015, "ball_white", 0.03, 14, "y"))
        mesh.merge(sk, compose(rot_z(math.pi / 2), translate(0.0, -0.03, 0.0)))
        return mesh, 0.018
    if variant == "disc":      # a shallow dome with a rolled rim
        col = rng.pick(PAINTS)
        mesh.merge(sphere(r, col, 4, 20, (0.0, 0.0, 0.0), (1.0, 0.16, 1.0), hemisphere=True))
        mesh.merge(hoop(r, 0.008, col, 0.0, 24, "y"))
        return mesh, 0.01
    # discus: two shallow domes back to back round a metal rim
    mesh.merge(sphere(r, "wood_light", 3, 18, (0.0, 0.0, 0.0), (1.0, 0.2, 1.0), hemisphere=True))
    mesh.merge(sphere(r, "wood_light", 3, 18, (0.0, 0.0, 0.0), (1.0, 0.2, 1.0), hemisphere=True),
               rot_x(math.pi))
    mesh.merge(hoop(r * 0.99, 0.006, "chrome", 0.0, 24, "y"))
    mesh.merge(cylinder(0.025, 0.025, 0.05, "chrome", 12, "y"))
    return mesh, 0.022


def ball(variant="football", seed=0, size=1.0):
    rng = _rng("ball", variant, seed)
    mesh, up = _ball_mesh(variant, rng)
    if size != 1.0:
        mesh = mesh.transformed(scale(size))
        up *= size
    up = -mesh.bounds()[0][1]   # resting on its lowest point (a seam, a rim, a skirt)
    r, mass, bounce, drag, sound, sport = BALLS[variant]
    m = _model(f"{variant}_{seed}", "prop")
    m.add("body", mesh, offset=(0.0, up, 0.0))
    m.meta["ball"] = {"radius": round(r * size, 4), "mass": mass, "bounce": bounce, "drag": drag, "sound": sound,
                      "sport": sport, "rests": round(up, 4), "flat": variant in FLAT}
    asm.add_socket(m, "grip", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", r, kind="grip")
    m.meta["hold"] = "item"
    return _finish(m)


def _copy(m):
    f = Model(m.name, m.meta)
    for name, part in m.parts.items():
        f.parts[name] = copy.copy(part)
    return f


def ball_clips(variant, seed=0, **params):
    m = ball(variant, seed, **params)
    out = H.idle(lambda: m)
    up = m.meta["ball"]["rests"]
    n = 12
    spin = []
    for i in range(n):
        f = _copy(m)
        f.parts["body"].rot = (0.0, TAU * i / n, 0.0)
        spin.append(f)
    out["spin"] = {"models": spin, "fps": 24, "loop": True, "rigid": True}
    if m.meta["ball"]["flat"]:
        return out
    height = 0.2 + 1.2 * m.meta["ball"]["bounce"]   # dropped from about a metre, back up to its bounce
    bounce, roll = [], []
    for i in range(n):
        t = i / n
        f = _copy(m)
        f.parts["body"].offset = (0.0, up + height * (1 - (2 * t - 1) ** 2), 0.0)
        bounce.append(f)
        g = _copy(m)
        g.parts["body"].rot = (TAU * i / n, 0.0, 0.0)
        roll.append(g)
    out["bounce"] = {"models": bounce, "fps": 18, "loop": True, "rigid": True, "contact": 0}
    out["roll"] = {"models": roll, "fps": 18, "loop": True, "rigid": True,
                   "speed": round(TAU * m.meta["ball"]["radius"] * 18 / n, 4)}
    return out


# --------------------------------------------------------------------------- held

def _rod(mesh, pts, mat, sides=8):
    """A turned rod through [(y, radius)] along +Y."""
    for (y0, r0), (y1, r1) in zip(pts, pts[1:]):
        mesh.merge(cylinder(r0, r1, y1 - y0, mat, sides, "y", (0.0, (y0 + y1) / 2, 0.0)))


def _oval(cx, cy, rx, ry, z, n=20):
    return [(cx + rx * math.cos(k * TAU / n), cy + ry * math.sin(k * TAU / n), z) for k in range(n)]


def _strings(mesh, cy, rx, ry):
    """A racket's string bed: an oval of cut-out strings seen from both faces."""
    pts = _oval(0.0, cy, rx, ry, 0.0)
    for side in (1, -1):
        mesh.poly(pts if side > 0 else list(reversed(pts)), "string_bed", outward=(0.0, 0.0, side),
                  uvs=[(0.5 + 0.5 * math.cos(k * TAU / len(pts)), 0.5 + 0.5 * math.sin(k * TAU / len(pts)))
                       for k in range(len(pts))][::side])


HELD = ["bat", "cricket_bat", "racket", "badminton_racket", "paddle", "hockey_stick", "javelin", "baton", "mitt",
        "boxing_glove", "ski_pole"]
_HOLD = {"bat": "two_hand", "cricket_bat": "two_hand", "hockey_stick": "two_hand", "javelin": "aim",
         "mitt": "item", "boxing_glove": "item"}


def held(variant="bat", seed=0):
    rng = _rng("held", variant, seed)
    mesh = Mesh()
    if variant == "bat":        # a turned bat: knob, taped handle, swelling to a long barrel
        wood = rng.pick(["wood_light", "oak", "dark_wood"])
        mesh.merge(cylinder(0.022, 0.022, 0.016, wood, 10, "y", (0.0, -0.13, 0.0)))
        _rod(mesh, [(-0.122, 0.0135), (0.12, 0.0135)], "grip_tape", 10)
        _rod(mesh, [(0.12, 0.0135), (0.3, 0.017), (0.5, 0.028), (0.66, 0.033), (0.7, 0.032)], wood, 10)
        mesh.merge(sphere(0.032, wood, 3, 10, (0.0, 0.7, 0.0), (1.0, 0.35, 1.0), hemisphere=True))
    elif variant == "cricket_bat":  # a round taped handle and a flat blade with a ridged back
        _rod(mesh, [(-0.14, 0.016), (0.14, 0.016)], "grip_tape", 8)
        mesh.merge(box(0.106, 0.56, 0.022, "wood_light", center=(0.0, 0.44, 0.011)))
        mesh.merge(box(0.05, 0.5, 0.03, "wood_light", center=(0.0, 0.44, -0.012), top=(0.7, 1.0)))
    elif variant in ("racket", "badminton_racket"):
        tennis = variant == "racket"
        frame = rng.pick(["carbon", "race_red", "race_blue", "chrome"])
        hl = 0.2 if tennis else 0.17
        mesh.merge(cylinder(0.016 if tennis else 0.012, 0.015 if tennis else 0.011, hl, "grip_tape", 8, "y",
                            (0.0, hl / 2 - 0.08, 0.0)))
        cy, rx, ry = (0.46, 0.125, 0.16) if tennis else (0.55, 0.085, 0.1)
        if tennis:  # the open throat: two arms from the handle to the head
            for s in (1, -1):
                mesh.merge(tube([(0.0, hl - 0.08, 0.0), (s * 0.06, cy - ry * 0.92, 0.0)], 0.008, frame, 6))
        else:
            _rod(mesh, [(hl - 0.08, 0.004), (cy - ry, 0.004)], "steel", 6)
        mesh.merge(hoop(rx, 0.009 if tennis else 0.005, frame, 0.0, 24, "z", (0.0, cy, 0.0), squash=ry / rx))
        _strings(mesh, cy, rx * 0.97, ry * 0.97)
    elif variant == "paddle":   # a table-tennis bat: wooden handle, a round blade faced in red and black rubber
        mesh.merge(box(0.028, 0.1, 0.022, "wood_light", center=(0.0, 0.0, 0.0)))
        mesh.merge(cylinder(0.075, 0.075, 0.006, "wood_light", 20, "z", (0.0, 0.13, 0.0)))
        mesh.merge(cylinder(0.074, 0.074, 0.002, "paint_red", 20, "z", (0.0, 0.13, 0.004)))
        mesh.merge(cylinder(0.074, 0.074, 0.002, "rubber_black", 20, "z", (0.0, 0.13, -0.004)))
    elif variant == "hockey_stick":   # a long shaft, the blade bent forward and taped
        shaft = rng.pick(["carbon", "wood_light", "race_red"])
        mesh.merge(box(0.03, 1.36, 0.022, shaft, center=(0.0, 0.6, 0.0)))
        mesh.merge(box(0.032, 0.18, 0.024, "grip_tape", center=(0.0, 0.0, 0.0)))
        blade = Mesh()
        blade.merge(box(0.018, 0.075, 0.3, shaft, center=(0.0, 0.0, 0.15)))
        blade.merge(box(0.02, 0.06, 0.2, "ball_white", center=(0.0, 0.0, 0.17)))
        mesh.merge(blade, compose(translate(0.0, 1.27, 0.0), rot_x(-0.7)))
    elif variant == "javelin":  # a long metal shaft, cord grip at the balance point, a steel point
        mesh.merge(cylinder(0.012, 0.012, 0.16, "grip_tape", 8, "y"))
        _rod(mesh, [(-1.2, 0.004), (-0.6, 0.011), (0.0, 0.0125), (0.9, 0.011), (1.3, 0.007)],
             rng.pick(["chrome", "race_silver", "paint_yellow"]), 8)
        mesh.merge(cylinder(0.007, 0.0005, 0.12, "steel", 8, "y", (0.0, 1.36, 0.0)))
    elif variant == "baton":    # a relay baton: a bright aluminium tube
        mesh.merge(cylinder(0.019, 0.019, 0.29, rng.pick(PAINTS), 12, "y", (0.0, 0.08, 0.0)))
    elif variant == "mitt":     # a baseball glove: a padded pocket, fingers and a webbed thumb
        lea = rng.pick(["ball_leather", "leather"])
        mesh.merge(sphere(0.1, lea, 5, 10, (0.0, 0.08, 0.0), (0.75, 1.0, 0.4)))
        for k, dx in enumerate((-0.05, -0.017, 0.017, 0.05)):
            mesh.merge(tube([(dx, 0.13, 0.0), (dx * 1.15, 0.22 - abs(k - 1.5) * 0.015, 0.012)], 0.019, lea, 6))
        mesh.merge(tube([(-0.065, 0.04, 0.0), (-0.12, 0.13, 0.015)], 0.02, lea, 6))
        mesh.merge(box(0.05, 0.08, 0.01, "netting", center=(-0.085, 0.14, 0.018)))
        mesh.merge(hoop(0.055, 0.012, "ball_leather", 0.0, 12, "y", (0.0, 0.0, 0.0), squash=0.6))
    elif variant == "boxing_glove":   # a padded fist, the thumb tucked along it, a laced cuff
        col = rng.pick(["paint_red", "race_blue", "rubber_black"])
        mesh.merge(sphere(0.075, col, 5, 12, (0.0, 0.1, 0.01), (0.85, 1.0, 1.0)))
        mesh.merge(sphere(0.03, col, 4, 8, (-0.06, 0.07, 0.03), (0.8, 1.6, 0.8)))
        mesh.merge(cylinder(0.05, 0.055, 0.09, col, 12, "y", (0.0, 0.0, 0.0)))
        mesh.merge(hoop(0.055, 0.006, "ball_white", -0.03, 12, "y"))
    else:  # ski_pole: a thin pole, a strap at the grip, a basket near the tip
        mesh.merge(cylinder(0.016, 0.014, 0.16, "rubber_black", 8, "y", (0.0, 0.0, 0.0)))
        _rod(mesh, [(-0.08, 0.009), (1.08, 0.006)], rng.pick(["chrome", "race_red", "race_blue"]), 6)
        mesh.merge(cylinder(0.006, 0.001, 0.05, "steel", 6, "y", (0.0, 1.1, 0.0)))
        mesh.merge(hoop(0.04, 0.004, "rubber_black", 1.0, 12, "y"))
        mesh.merge(hoop(0.03, 0.004, "rubber_black", 0.0, 8, "z", (0.0, 0.08, 0.0), squash=1.6))
    m = _model(f"{variant}_{seed}", "item")
    m.add("body", mesh)
    m.meta["hold"] = _HOLD.get(variant, "one_hand")
    asm.add_socket(m, "grip", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.03, kind="grip")
    (x0, y0, z0), (x1, y1, z1) = mesh.bounds()
    m.meta.update(length=round(y1 - y0, 3), footprint=[round(x1 - x0, 3), round(z1 - z0, 3)])
    return m


# --------------------------------------------------------------------------- boards

BOARDS = ["skateboard", "snowboard", "surfboard", "skis"]


def _plank(mesh, length, width, thick, y, mat, tip=0.0, tail=0.0, top=None, x=0.0):
    """A flat board along z, its ends (tip at +z, tail at -z) turned up; `top` faces the deck."""
    flat = length - tip - tail
    c = (tail - tip) / 2   # the flat middle's centre
    mesh.merge(box(width, thick, flat, mat, center=(x, y, c)))
    if top:
        mesh.merge(box(width * 0.96, 0.002, flat, top, center=(x, y + thick / 2 + 0.001, c)))
    for s, ln in ((1, tip), (-1, tail)):
        if ln <= 0:
            continue
        end = Mesh()
        end.merge(box(width * 0.98, thick, ln, mat, center=(0.0, 0.0, s * ln / 2)))
        if top:
            end.merge(box(width * 0.94, 0.002, ln, top, center=(0.0, thick / 2 + 0.001, s * ln / 2)))
        mesh.merge(end, compose(translate(x, y, c + s * flat / 2), rot_x(-s * 0.35)))


def board(variant="skateboard", seed=0):
    rng = _rng("board", variant, seed)
    m = _model(f"{variant}_{seed}", "prop")
    mesh = Mesh()
    wheels = []
    if variant == "skateboard":   # a maple deck with kicked tails, grip tape on top, two trucks, four wheels
        top = 0.1
        _plank(mesh, 0.8, 0.2, 0.012, top, rng.pick(["wood_light", "race_red", "race_blue", "race_green"]),
               tip=0.12, tail=0.12, top="grip_tape")
        wcol = rng.pick(["ball_white", "paint_yellow", "race_orange"])
        for z in (0.22, -0.22):
            mesh.merge(box(0.05, 0.03, 0.06, "chrome", center=(0.0, top - 0.02, z)))
            mesh.merge(cylinder(0.006, 0.006, 0.2, "steel", 6, "x", (0.0, 0.03, z)))
            mesh.merge(box(0.03, 0.04, 0.02, "chrome", center=(0.0, 0.055, z)))
        m.add("body", mesh)
        for name, x, z in (("wheel_fl", 0.085, 0.22), ("wheel_fr", -0.085, 0.22), ("wheel_bl", 0.085, -0.22),
                           ("wheel_br", -0.085, -0.22)):
            w = cylinder(0.027, 0.027, 0.032, wcol, 12, "x")
            w.merge(cylinder(0.012, 0.012, 0.034, "steel", 8, "x"))
            m.add(name, w, offset=(x, 0.027, z), parent="body")
            wheels.append(name)
        ride = {"stance": "sideways", "deck": round(top + 0.008, 3), "rolls": True}
    elif variant == "snowboard":  # a long board, both ends turned up, two bindings with high backs
        col = rng.pick(PAINTS)
        _plank(mesh, 1.55, 0.26, 0.012, 0.006, col, tip=0.16, tail=0.16, top="rubber_black")
        for z in (0.26, -0.26):
            mesh.merge(box(0.22, 0.02, 0.12, "plastic_grey", center=(0.0, 0.023, z)))
            mesh.merge(box(0.2, 0.15, 0.02, "plastic_grey", center=(0.0, 0.1, z - 0.06), top=(0.85, 1.0)))
            for dz in (0.02, -0.03):
                mesh.merge(box(0.21, 0.02, 0.035, "rubber_black", center=(0.0, 0.07, z + dz)))
        m.add("body", mesh)
        ride = {"stance": "sideways", "deck": 0.034, "rolls": False}
    elif variant == "surfboard":  # a lofted board: a pointed nose, a rounded tail, three fins below
        col = rng.pick(["ball_white", "paint_yellow", "race_blue", "race_orange"])
        L, W, T = 2.1, 0.55, 0.065
        rings = []
        for k in range(15):
            u = k / 14
            z = -L / 2 + u * L
            w = W / 2 * max(0.04, math.sin(math.pi * (0.06 + 0.88 * u)) ** (0.8 if u < 0.5 else 1.4))
            t = T / 2 * max(0.15, math.sin(math.pi * (0.04 + 0.92 * u)) ** 0.6)
            lift = 0.08 * max(0.0, (u - 0.82) / 0.18) ** 2
            rings.append([(w * math.cos(a * TAU / 12), T / 2 + 0.03 + lift + t * math.sin(a * TAU / 12), z)
                          for a in range(12)])
        mesh.merge(loft(rings, col))
        for x, z, h in ((0.0, -0.95, 0.11), (0.12, -0.85, 0.09), (-0.12, -0.85, 0.09)):
            mesh.merge(box(0.008, h, 0.1, "plastic_grey", center=(x, 0.03 - h / 2 + 0.03, z), top=(1.0, 0.4)))
        mesh = mesh.transformed(translate(0.0, 0.08, 0.0))
        m.add("body", mesh)
        ride = {"stance": "sideways", "deck": round(0.08 + T + 0.03, 3), "rolls": False}
    else:   # skis: a pair, tips turned up, bindings in the middle
        col = rng.pick(PAINTS)
        for x in (0.11, -0.11):
            _plank(mesh, 1.7, 0.075, 0.012, 0.006, col, tip=0.18, tail=0.05, x=x)
            mesh.merge(box(0.07, 0.03, 0.12, "plastic_grey", center=(x, 0.027, -0.12)))
            mesh.merge(box(0.07, 0.03, 0.08, "plastic_grey", center=(x, 0.027, 0.2)))
        m.add("body", mesh)
        ride = {"stance": "forward", "deck": 0.042, "rolls": False}
    m.meta["ride"] = ride
    m.meta["wheels"] = wheels
    asm.add_socket(m, "feet", (0.0, ride["deck"], 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "body", 0.3, kind="seat")
    return _finish(m)


def board_clips(variant, seed=0):
    def build():
        return board(variant, seed)
    if variant == "skateboard":
        return H.drive_clips(build)
    return H.idle(build)


# --------------------------------------------------------------------------- gym

GYM = ["dumbbell", "dumbbell_rack", "barbell", "squat_rack", "bench", "kettlebell", "plate_tree", "mats",
       "plyo_box", "cones", "ball_rack", "ball_cart", "treadmill", "exercise_bike", "rowing_machine", "punch_bag",
       "pull_up_bar", "balance_beam"]


def _dumbbell(mesh, r, at=(0.0, 0.0, 0.0), handle=0.13):
    x, y, z = at
    mesh.merge(cylinder(0.015, 0.015, handle + 0.02, "chrome", 8, "x", (x, y, z)))
    for s in (1, -1):
        mesh.merge(cylinder(r, r, r * 1.2, "rubber_black", 6, "x", (x + s * (handle / 2 + r * 0.6), y, z)))


def _barbell(mesh, at, plates, colours):
    x, y, z = at
    mesh.merge(cylinder(0.014, 0.014, 1.32, "chrome", 8, "x", (x, y, z)))
    for s in (1, -1):
        mesh.merge(cylinder(0.025, 0.025, 0.44, "chrome", 8, "x", (x + s * 0.88, y, z)))
        mesh.merge(cylinder(0.035, 0.035, 0.03, "chrome", 8, "x", (x + s * 0.675, y, z)))
        for k in range(plates):
            r = 0.225 if k == 0 else 0.225 - 0.05 * k
            mesh.merge(cylinder(r, r, 0.045, colours[k % len(colours)], 16, "x",
                                (x + s * (0.72 + 0.025 + k * 0.05), y, z)))


def _frame_box(mesh, x0, x1, y0, y1, z0, z1, t, mat):
    """An open steel frame: four uprights and the rails joining their tops and feet."""
    for x in (x0, x1):
        for z in (z0, z1):
            mesh.merge(box(t, y1 - y0, t, mat, center=(x, (y0 + y1) / 2, z)))
    for y in (y0 + t / 2, y1 - t / 2):
        for z in (z0, z1):
            mesh.merge(box(x1 - x0 - t, t, t, mat, center=((x0 + x1) / 2, y, z)))
        for x in (x0, x1):
            mesh.merge(box(t, t, z1 - z0 - t, mat, center=(x, y, (z0 + z1) / 2)))


def gym(variant="dumbbell", seed=0):
    rng = _rng("gym", variant, seed)
    m = _model(f"{variant}_{seed}", "prop")
    mesh = Mesh()
    moving = []
    plates = ["rubber_black", rng.pick(["race_red", "race_blue", "race_green", "paint_yellow"])]
    if variant == "dumbbell":
        r = rng.uniform(0.045, 0.07)
        _dumbbell(mesh, r, (0.0, r, 0.0))
        m.add("body", mesh)
    elif variant == "dumbbell_rack":   # two tilted shelves of pairs, lightest at the left
        _frame_box(mesh, -0.75, 0.75, 0.0, 0.8, -0.2, 0.2, 0.04, "gunmetal")
        for y, z in ((0.45, 0.08), (0.78, -0.06)):
            mesh.merge(box(1.46, 0.02, 0.2, "gunmetal", center=(0.0, y, z)))
        for k in range(5):
            r = 0.04 + 0.008 * k
            x = -0.6 + k * 0.3
            _dumbbell(mesh, r, (x, 0.46 + r, 0.1), handle=0.08)
            _dumbbell(mesh, r * 0.85, (x, 0.79 + r * 0.85, -0.06), handle=0.08)
        m.add("body", mesh)
    elif variant == "barbell":
        _barbell(mesh, (0.0, 0.225, 0.0), rng.randint(1, 3), plates)
        m.add("body", mesh)
    elif variant == "squat_rack":   # a four-post cage, hooks and safety arms, a loaded bar on the hooks
        _frame_box(mesh, -0.6, 0.6, 0.0, 2.25, -0.6, 0.6, 0.07, "gunmetal")
        for x in (-0.6, 0.6):
            for y in (1.35, 0.75):
                mesh.merge(box(0.07, 0.05, 0.25, "steel", center=(x, y, 0.72 if y > 1 else 0.0)))
        mesh.merge(box(1.3, 0.03, 0.12, "rubber_black", center=(0.0, 0.015, 0.0)))
        _barbell(mesh, (0.0, 1.41, 0.72), 2, plates)
        m.add("body", mesh)
    elif variant == "bench":        # a padded flat bench on a steel frame
        mesh.merge(box(0.3, 0.08, 1.2, "padding", center=(0.0, 0.44, 0.0)))
        for z in (-0.5, 0.5):
            mesh.merge(box(0.42, 0.05, 0.06, "gunmetal", center=(0.0, 0.025, z)))
            mesh.merge(box(0.06, 0.38, 0.06, "gunmetal", center=(0.0, 0.21, z)))
        mesh.merge(box(0.06, 0.05, 1.04, "gunmetal", center=(0.0, 0.375, 0.0)))
        m.add("body", mesh)
    elif variant == "kettlebell":
        r = rng.uniform(0.08, 0.11)
        col = rng.pick(["rubber_black", "gunmetal", "race_red", "paint_yellow"])
        mesh.merge(sphere(r, col, 6, 12, (0.0, r, 0.0)))
        mesh.merge(cylinder(r * 0.6, r * 0.6, 0.02, col, 12, "y", (0.0, 0.01, 0.0)))
        mesh.merge(hoop(r * 0.62, 0.014, col, 0.0, 16, "z", (0.0, r * 1.8, 0.0)))
        m.add("body", mesh)
    elif variant == "plate_tree":   # a post on a cross foot, pegs holding plates
        mesh.merge(box(0.6, 0.05, 0.08, "gunmetal", center=(0.0, 0.025, 0.0)))
        mesh.merge(box(0.08, 0.05, 0.6, "gunmetal", center=(0.0, 0.025, 0.0)))
        mesh.merge(box(0.06, 1.2, 0.06, "gunmetal", center=(0.0, 0.62, 0.0)))
        for y, r, side in ((0.32, 0.225, 1), (0.32, 0.225, -1), (0.75, 0.16, 1), (0.75, 0.16, -1),
                           (1.05, 0.11, 1), (1.05, 0.11, -1)):
            mesh.merge(cylinder(0.02, 0.02, 0.2, "chrome", 6, "z", (0.0, y, side * 0.1)))
            for k in range(2):
                mesh.merge(cylinder(r, r, 0.04, plates[k % 2], 16, "z",
                                    (0.0, max(y, r + 0.06), side * (0.06 + k * 0.045))))
        m.add("body", mesh)
    elif variant == "mats":         # a few gym mats, one folded in a stack, one laid flat
        mesh.merge(box(1.8, 0.04, 0.9, "foam_mat", center=(0.0, 0.02, 0.0)))
        for k in range(3):
            mesh.merge(box(0.6, 0.05, 0.9, "foam_mat", center=(1.4, 0.025 + k * 0.05, 0.0)))
        m.add("body", mesh)
    elif variant == "plyo_box":
        h = rng.pick([0.5, 0.6, 0.75])
        mesh.merge(box(0.6, h, 0.75, "plywood", center=(0.0, h / 2, 0.0)))
        mesh.merge(box(0.4, 0.002, 0.5, "grip_tape", center=(0.0, h + 0.001, 0.0)))
        m.add("body", mesh)
    elif variant == "cones":        # a row of training cones and flat disc markers
        col = rng.pick(["race_orange", "paint_yellow", "race_red"])
        for k in range(5):
            z = -1.0 + k * 0.5
            mesh.merge(box(0.16, 0.01, 0.16, col, center=(0.0, 0.005, z)))
            mesh.merge(cylinder(0.055, 0.008, 0.22, col, 10, "y", (0.0, 0.12, z)))
            mesh.merge(cylinder(0.08, 0.06, 0.02, col, 12, "y", (0.5, 0.01, z)))
        m.add("body", mesh)
    elif variant in ("ball_rack", "ball_cart"):   # basketballs on a two-tier rack, or footballs in a cart
        kind = "basketball" if variant == "ball_rack" else rng.pick(["football", "volleyball"])
        if variant == "ball_rack":
            _frame_box(mesh, -0.65, 0.65, 0.0, 0.95, -0.25, 0.25, 0.035, "chrome")
            for y in (0.4, 0.85):
                for z in (-0.07, 0.07):
                    mesh.merge(cylinder(0.015, 0.015, 1.26, "chrome", 6, "x", (0.0, y, z)))
            spots = [(x, y + 0.12) for y in (0.4, 0.85) for x in (-0.48, -0.24, 0.0, 0.24, 0.48)]
        else:
            _frame_box(mesh, -0.4, 0.4, 0.12, 0.9, -0.3, 0.3, 0.025, "chrome")
            for x in (-0.4, 0.4):
                mesh.merge(box(0.004, 0.7, 0.58, "net_white", center=(x, 0.52, 0.0)))
            for z in (-0.3, 0.3):
                mesh.merge(box(0.78, 0.7, 0.004, "net_white", center=(0.0, 0.52, z)))
            mesh.merge(box(0.78, 0.01, 0.58, "net_white", center=(0.0, 0.18, 0.0)))
            for x in (-0.36, 0.36):
                for z in (-0.26, 0.26):
                    mesh.merge(cylinder(0.05, 0.05, 0.03, "rubber_black", 10, "x", (x, 0.05, z)))
            spots = [(-0.2, 0.3), (0.2, 0.3), (0.0, 0.5), (-0.22, 0.52), (0.22, 0.55)]
        bm, up = _ball_mesh(kind, rng, low=True)
        for k, (x, y) in enumerate(spots):
            z = 0.0 if variant == "ball_rack" else (-0.1 if k % 2 else 0.1)
            mesh.merge(bm, compose(translate(x, y, z), rot_z(k * 1.3)))
        m.add("body", mesh)
    elif variant == "treadmill":    # a deck with a rubber belt over two rollers, side rails and a console
        mesh.merge(box(0.8, 0.14, 1.9, "plastic_grey", center=(0.0, 0.07, 0.0)))
        mesh.merge(box(0.52, 0.01, 1.7, "rubber_black", center=(0.0, 0.145, 0.0)))
        for s in (1, -1):
            mesh.merge(box(0.06, 1.2, 0.06, "gunmetal", center=(s * 0.37, 0.75, 0.8), shift=(0.0, -0.08)))
            mesh.merge(box(0.04, 0.04, 0.5, "rubber_black", center=(s * 0.37, 1.1, 0.55)))
        mesh.merge(box(0.8, 0.3, 0.1, "panel_dark", center=(0.0, 1.4, 0.74)))
        mesh.merge(box(0.36, 0.18, 0.012, "screen", center=(0.0, 1.42, 0.686)))
        m.add("body", mesh)
        for name, z in (("roller_front", 0.86), ("roller_back", -0.86)):
            m.add(name, cylinder(0.05, 0.05, 0.56, "chrome", 10, "x"), offset=(0.0, 0.09, z), parent="body")
            moving.append({"part": name, "kind": "spin", "axis": "x"})
    elif variant == "exercise_bike":   # a frame on two feet, a seat, bars, a flywheel and cranks that turn
        for z in (-0.45, 0.45):
            mesh.merge(box(0.5, 0.05, 0.08, "gunmetal", center=(0.0, 0.025, z)))
        mesh.merge(box(0.06, 0.06, 0.9, "gunmetal", center=(0.0, 0.08, 0.0)))
        mesh.merge(box(0.06, 0.9, 0.06, "gunmetal", center=(0.0, 0.5, -0.2), shift=(0.0, -0.08)))
        mesh.merge(box(0.06, 1.0, 0.06, "gunmetal", center=(0.0, 0.55, 0.35), shift=(0.0, -0.05)))
        mesh.merge(box(0.24, 0.06, 0.3, "padding", center=(0.0, 0.98, -0.26), top=(0.5, 1.0)))
        mesh.merge(cylinder(0.015, 0.015, 0.5, "rubber_black", 8, "x", (0.0, 1.08, 0.32)))
        mesh.merge(box(0.08, 0.32, 0.3, "plastic_grey", center=(0.0, 0.42, 0.33)))
        m.add("body", mesh)
        fly = cylinder(0.2, 0.2, 0.04, "chrome", 16, "x")
        fly.merge(box(0.046, 0.04, 0.3, "gunmetal"))
        m.add("flywheel", fly, offset=(0.0, 0.42, 0.33), parent="body")
        crank = Mesh()
        for s in (1, -1):
            arm = box(0.02, 0.17, 0.03, "chrome", center=(s * 0.1, -s * 0.075, 0.0))
            crank.merge(arm)
            crank.merge(box(0.1, 0.02, 0.06, "rubber_black", center=(s * 0.15, -s * 0.15, 0.0)))
        crank.merge(cylinder(0.02, 0.02, 0.22, "chrome", 8, "x"))
        m.add("cranks", crank, offset=(0.0, 0.42, 0.05), parent="body")
        moving += [{"part": "flywheel", "kind": "spin", "axis": "x"}, {"part": "cranks", "kind": "spin", "axis": "x"}]
    elif variant == "rowing_machine":  # a long rail, a fan housing at the front, foot plates; the seat slides
        mesh.merge(box(0.08, 0.06, 2.2, "chrome", center=(0.0, 0.35, -0.2)))
        mesh.merge(box(0.5, 0.05, 0.08, "gunmetal", center=(0.0, 0.025, -1.25)))
        mesh.merge(box(0.08, 0.32, 0.06, "gunmetal", center=(0.0, 0.17, -1.25)))
        mesh.merge(box(0.5, 0.05, 0.08, "gunmetal", center=(0.0, 0.025, 0.85)))
        mesh.merge(cylinder(0.25, 0.25, 0.24, "plastic_grey", 16, "x", (0.0, 0.45, 0.95)))
        mesh.merge(box(0.08, 0.4, 0.08, "gunmetal", center=(0.0, 0.25, 0.85)))
        for s in (1, -1):
            mesh.merge(box(0.12, 0.02, 0.26, "rubber_black", center=(s * 0.1, 0.42, 0.55)))
        mesh.merge(cylinder(0.016, 0.016, 0.45, "rubber_black", 8, "x", (0.0, 0.62, 0.72)))
        m.add("body", mesh)
        m.add("seat", box(0.26, 0.06, 0.3, "padding", center=(0.0, 0.0, 0.0)), offset=(0.0, 0.41, -0.4),
              parent="body")
        moving.append({"part": "seat", "kind": "slide", "axis": "z", "amount": 0.5})
    elif variant == "punch_bag":     # a heavy bag hanging on chains from a free-standing frame; it sways
        mesh.merge(box(1.3, 0.06, 0.08, "gunmetal", center=(0.0, 0.03, -0.3)))
        mesh.merge(box(0.08, 2.4, 0.08, "gunmetal", center=(0.0, 1.2, -0.6)))
        mesh.merge(box(0.08, 0.06, 0.8, "gunmetal", center=(0.0, 0.03, -0.3)))
        mesh.merge(box(0.08, 0.08, 0.7, "gunmetal", center=(0.0, 2.36, -0.25)))
        m.add("body", mesh)
        bag = Mesh()
        bag.merge(cylinder(0.17, 0.17, 1.1, rng.pick(["paint_red", "ball_leather", "rubber_black"]), 14, "y",
                           (0.0, -0.85, 0.0)))
        for s in (1, -1):
            bag.merge(tube([(0.0, 0.0, 0.0), (s * 0.12, -0.3, 0.0)], 0.006, "steel", 4))
        m.add("bag", bag, offset=(0.0, 2.32, 0.0), parent="body")
        moving.append({"part": "bag", "kind": "sway", "axis": "x", "amount": 0.18})
    elif variant == "pull_up_bar":   # two posts, a bar between them and a lower dip bar
        for x in (-0.6, 0.6):
            mesh.merge(box(0.08, 2.3, 0.08, "gunmetal", center=(x, 1.15, 0.0)))
            mesh.merge(box(0.08, 0.05, 0.6, "gunmetal", center=(x, 0.025, 0.0)))
        mesh.merge(cylinder(0.016, 0.016, 1.3, "chrome", 8, "x", (0.0, 2.25, 0.0)))
        mesh.merge(cylinder(0.02, 0.02, 1.12, "chrome", 8, "x", (0.0, 1.2, 0.0)))
        m.add("body", mesh)
    else:  # balance_beam: a padded beam on two splayed legs
        mesh.merge(box(0.1, 0.16, 5.0, "padding", center=(0.0, 1.17, 0.0)))
        for z in (-1.8, 1.8):
            mesh.merge(box(0.08, 1.1, 0.08, "gunmetal", center=(0.0, 0.55, z)))
            mesh.merge(box(0.8, 0.05, 0.12, "gunmetal", center=(0.0, 0.025, z)))
        m.add("body", mesh)
    m.meta["moving"] = moving
    return _finish(m)


def gym_clips(variant, seed=0):
    m = gym(variant, seed)
    out = H.idle(lambda: m)
    moving = m.meta["moving"]
    if not moving:
        return out
    n = 12
    frames = []
    for i in range(n):
        f = _copy(m)
        a = TAU * i / n
        for mv in moving:
            part = f.parts[mv["part"]]
            if mv["kind"] == "spin":
                part.rot = (a, 0.0, 0.0)
            elif mv["kind"] == "sway":
                part.rot = (mv["amount"] * math.sin(a), 0.0, 0.0)
            else:
                x, y, z = m.parts[mv["part"]].offset
                part.offset = (x, y, z + mv["amount"] * (0.5 - 0.5 * math.cos(a)))
        frames.append(f)
    name = {"spin": "run", "sway": "swing", "slide": "row"}[moving[0]["kind"]]
    out[name] = {"models": frames, "fps": 12, "loop": True, "rigid": True}
    return out


register("sportsgear", "ball", ball, list(BALLS), ("sports", "ball", "prop"), LAYOUT, clips=ball_clips,
         doc="balls for every game, a puck, a shuttlecock, a flying disc and a discus, with physics data",
         params={"size": Param(1.0, 0.25, 4.0, "scale")})
register("sportsgear", "held", held, HELD, ("sports", "item", "held"), LAYOUT,
         clips=lambda variant, seed=0: H.idle(lambda: held(variant, seed)),
         doc="bats, rackets, a paddle, a hockey stick, a javelin, a baton, a mitt, a boxing glove and a ski pole")
register("sportsgear", "board", board, BOARDS, ("sports", "board", "prop"), LAYOUT, clips=board_clips,
         doc="a skateboard (its wheels turn), a snowboard, a surfboard and skis, with a feet socket")
register("sportsgear", "gym", gym, GYM, ("sports", "gym", "prop", "interior"), LAYOUT, clips=gym_clips,
         doc="weights, racks, a bench, mats, cones, ball racks and carts, and machines with moving parts")
