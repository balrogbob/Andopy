"""Mounts: rideable beasts on procibattle.beast rigs, in the "folk" atlas,
saddled (or harnessed, packed or barded) and ready for a rider:

  mounts/mount  riding horse, pony, draft horse, war horse, long-eared donkey,
                desert camel, war wolf, strider lizard, great elk and a
                riding ram (all invented breeds). `coat` picks the colouring
                (bay, chestnut, black, grey, white, dun or pinto for the
                horses), `tack` what it wears:
                  saddle    blanket, seat, pommel and cantle, girth, stirrups,
                            bridle and reins
                  bareback  only the bridle
                  pack      a pack frame with two bags and a bedroll
                  harness   a collar and traces to pull a cart or wagon
                  barding   a war saddle, a chest plate, a face plate and a
                            cloth caparison
                Clips: idle, walk, run, eat, hit, die and rear.

Sockets (on the body, so they follow the beast's clips): "rider" (kind
"seat", on the saddle: drop a figure posed with figure's "ride" clip, whose
origin is its seat, onto it), "stirrup_l"/"stirrup_r" (where the feet go),
"pack_l"/"pack_r" (bags) and, with a harness, "hitch_l"/"hitch_r" (kind
"hitch", where the traces end: a western wagon's shafts). meta["mount"]
holds the seat height, the walk and run speeds and how much it carries.
"""

import math

from .. import assembly as asm
from .. import beast
from ..mesh import Mesh, box, cylinder, sphere, translate
from ..registry import Param, register
from .items import hoop, rng_for

LAYOUT = "folk"
TAU = 2 * math.pi

# --------------------------------------------------------------------------- the breeds

_HORSE = dict(length=1.7, shoulder=1.55, chest=(0.31, 0.41), hips=(0.31, 0.39), tuck=0.12, neck=0.72, neck_r=0.14,
              neck_angle=0.95, head=0.5, head_r=0.12, snout=0.4, snout_r=0.09, leg_r=0.075, paw=0.15,
              stance="straight", ears="pointy", ear=0.11, tail="bushy", tail_len=0.75, tail_r=0.05,
              tail_lift=-1.25, tail_curl=0.12, fangs=False, hooves=True, skin="paint_black", feet="horn",
              eyes="paint_black", mouth="maw")

MOUNTS = {  # spec, coats {name: (coat, belly, mane)}, default tack, carry (kg), mane style
    "riding_horse": (_HORSE, "horse", "saddle", 110, "crest"),
    "pony": (dict(_HORSE, length=1.15, shoulder=1.12, chest=(0.22, 0.29), hips=(0.22, 0.28), neck=0.48,
                  neck_r=0.1, head=0.34, head_r=0.085, snout=0.24, snout_r=0.065, leg_r=0.05, paw=0.11, ear=0.09,
                  tail_len=0.6), "horse", "saddle", 70, "shaggy"),
    "draft_horse": (dict(_HORSE, length=1.95, shoulder=1.75, chest=(0.35, 0.44), hips=(0.34, 0.42), neck=0.7,
                         neck_r=0.16, neck_angle=0.8, head=0.48, head_r=0.12, snout=0.36, snout_r=0.09,
                         leg_r=0.075, paw=0.17), "draft", "harness", 200, "crest"),
    "war_horse": (dict(_HORSE, length=1.85, shoulder=1.65, chest=(0.31, 0.4), hips=(0.3, 0.38), neck=0.74,
                       neck_r=0.14, leg_r=0.065, paw=0.15), "horse", "barding", 160, "crest"),
    "donkey": (dict(_HORSE, length=1.15, shoulder=1.05, chest=(0.21, 0.28), hips=(0.21, 0.27), neck=0.42,
                    neck_r=0.1, neck_angle=0.6, head=0.36, head_r=0.09, snout=0.24, snout_r=0.07, ears="long",
                    ear=0.24, tail="thin", tail_len=0.55, tail_r=0.02, leg_r=0.045, paw=0.1), "donkey", "pack", 80,
               "brush"),
    "desert_camel": (dict(_HORSE, length=1.9, shoulder=1.9, chest=(0.29, 0.36), hips=(0.27, 0.32), tuck=0.3,
                          neck=0.95, neck_r=0.11, neck_angle=0.75, head=0.38, head_r=0.09, snout=0.26, snout_r=0.07,
                          ears="small", ear=0.07, tail="thin", tail_len=0.55, tail_r=0.025,
                          paw=0.17, leg_r=0.065), "camel", "saddle", 150, None),
    "war_wolf": (dict(length=1.6, shoulder=1.15, chest=(0.26, 0.32), hips=(0.22, 0.26), tuck=0.3, neck=0.38,
                      neck_r=0.13, neck_angle=0.45, head=0.36, head_r=0.13, snout=0.26, snout_r=0.07, leg_r=0.07,
                      paw=0.12, stance="digitigrade", ears="pointy", ear=0.13, tail="bushy", tail_len=0.7,
                      tail_r=0.07, tail_lift=-0.5, fangs=True, eyes="eye_yellow", skin="paint_black",
                      feet="claw", mouth="maw"), "wolf", "saddle", 100, "ruff"),
    "strider_lizard": (dict(length=1.9, shoulder=1.2, chest=(0.27, 0.27), hips=(0.27, 0.27), tuck=0.05, neck=0.5,
                            neck_r=0.13, neck_angle=0.3, head=0.4, head_r=0.12, snout=0.3, snout_r=0.08,
                            leg_r=0.08, paw=0.13, stance="straight", ears=None, tail="thick", tail_len=1.5,
                            tail_r=0.16, tail_lift=-0.35, tail_curl=0.08, fangs=True, spines=9, horn=0.22,
                            horn_mat="horn", eyes="eye_yellow", skin="paint_black", feet="claw", mouth="maw"),
                       "lizard", "saddle", 130, None),
    "great_elk": (dict(_HORSE, length=1.8, shoulder=1.7, chest=(0.27, 0.36), hips=(0.25, 0.33), neck=0.62,
                       neck_r=0.13, neck_angle=0.75, head=0.46, head_r=0.1, snout=0.32, snout_r=0.08, ear=0.14,
                       tail="thin", tail_len=0.18, tail_r=0.04, tail_lift=-0.9, horns="antlers", horn=0.75),
                  "elk", "saddle", 120, "ruff"),
    "riding_ram": (dict(_HORSE, length=1.35, shoulder=1.2, chest=(0.3, 0.33), hips=(0.29, 0.32), tuck=0.0,
                        neck=0.32, neck_r=0.14, neck_angle=0.5, head=0.34, head_r=0.1, snout=0.18, snout_r=0.075,
                        ears="floppy", ear=0.1, tail="thin", tail_len=0.2, tail_r=0.05, tail_lift=-1.1,
                        horns="ram", horn=0.5, leg_r=0.06, paw=0.11), "ram", "saddle", 90, None),
}

COATS = {  # coat, belly, mane/tail, patches
    "horse": {"bay": ("fur_dark", "fur_dark", "fur_black", None), "chestnut": ("fur_tawny", "fur_tawny", "fur_tawny", None),
              "black": ("fur_black", "fur_black", "fur_black", None), "grey": ("fur_grey", "fur_white", "fur_white", None),
              "white": ("fur_white", "fur_white", "fur_white", None), "dun": ("hide", "hide", "fur_black", None),
              "pinto": ("fur_white", "fur_white", "fur_black", "fur_dark")},
    "draft": {"bay": ("fur_dark", "fur_dark", "fur_black", None), "chestnut": ("fur_tawny", "fur_tawny", "fur_white", None),
              "black": ("fur_black", "fur_black", "fur_black", None), "grey": ("fur_grey", "fur_white", "fur_white", None)},
    "donkey": {"grey": ("hide_grey", "fur_white", "fur_black", None), "brown": ("fur_dark", "fur_white", "fur_black", None),
               "black": ("fur_black", "fur_grey", "fur_black", None)},
    "camel": {"sand": ("fur_tawny", "fur_tawny", "fur_tawny", None), "pale": ("fur_white", "fur_white", "fur_tawny", None),
              "brown": ("hide", "hide", "fur_dark", None)},
    "wolf": {"grey": ("fur_grey", "fur_white", "fur_grey", None), "black": ("fur_black", "fur_grey", "fur_black", None),
             "white": ("fur_white", "fur_white", "fur_white", None), "brown": ("fur_dark", "fur_tawny", "fur_dark", None)},
    "lizard": {"green": ("scales_green", "hide", None, None), "red": ("scales_red", "hide", None, None),
               "black": ("scales_black", "hide_grey", None, None), "gold": ("scales_gold", "hide", None, None)},
    "elk": {"brown": ("fur_dark", "fur_tawny", "fur_black", None), "tawny": ("fur_tawny", "fur_white", "fur_dark", None),
            "grey": ("fur_grey", "fur_white", "fur_dark", None)},
    "ram": {"cream": ("wool", "wool", None, None), "dark": ("fur_dark", "fur_dark", None, None),
            "black": ("fur_black", "fur_black", None, None)},
}
MOUNT_COATS = sorted({c for coats in COATS.values() for c in coats})
TACK = ["saddle", "bareback", "pack", "harness", "barding"]
CLOTHS = ["cloth_red", "cloth_blue", "cloth_green", "cloth_purple", "cloth_maroon", "cloth_navy", "cloth_teal"]
CLIP_KINDS = ["idle", "walk", "run", "eat", "hit", "die"]


def _spec(variant, coat, rng):
    base, family, _, _, _ = MOUNTS[variant]
    coats = COATS[family]
    if coat not in coats:
        coat = rng.pick(sorted(coats))
    body, belly, mane, patch = coats[coat]
    kw = dict(base, coat=body, belly=belly)
    if kw.get("tail"):
        kw["tail_mat"] = mane or body
    return beast.Quad(**kw), coat, mane, patch


# --------------------------------------------------------------------------- body shells

STATIONS = [(-0.5, 0.05, 0.5, 0.5, 1), (-0.4, 0.04, 1.0, 1.0, 1), (-0.12, None, 0.85, 0.8, 0),
            (0.2, 0.0, 1.0, 1.0, 0), (0.4, 0.05, 0.88, 0.85, 0), (0.5, 0.1, 0.55, 0.55, 0)]


def _girth(q, z):
    """(rx, ry, dy) of the body tube at z (body space): beast.quadruped's stations, interpolated."""
    L = q.length
    rows = []
    for zz, dy, kx, ky, hind in STATIONS:
        rx, ry = q.hips if hind else q.chest
        rows.append((zz * L, q.tuck * q.chest[1] if dy is None else dy, kx * rx, ky * ry))
    z = min(max(z, rows[0][0]), rows[-1][0])
    for (z0, d0, x0, y0), (z1, d1, x1, y1) in zip(rows, rows[1:]):
        if z <= z1:
            t = (z - z0) / max(z1 - z0, 1e-9)
            return x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, d0 + (d1 - d0) * t
    return rows[-1][2], rows[-1][3], rows[-1][1]


def _surface(q, a, z, off, lift=0.0):
    """A point on the body tube at angle a from the top (towards +X) and z, pushed out by off."""
    rx, ry, dy = _girth(q, z)
    return ((rx + off) * math.sin(a), dy + (ry + off) * math.cos(a) + lift, z)


def _shell(q, z0, z1, a0, a1, off, thick, mats, n=8, lift=0.0, closed=False):
    """A curved pad that hugs the body (saddle cloths, seats, straps, plates):
    a solid between off and off + thick above the skin, from angle a0 to a1."""
    out = Mesh()
    rings = []
    for k in range(n + 1):
        a = a0 + (a1 - a0) * k / n
        rings.append([_surface(q, a, z0, off + thick, lift), _surface(q, a, z1, off + thick, lift),
                      _surface(q, a, z1, off, lift), _surface(q, a, z0, off, lift)])
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(4):
            j = (i + 1) % 4
            quad = [r0[i], r0[j], r1[j], r1[i]]
            mid = [sum(p[c] for p in r0 + r1) / 8 for c in range(3)]
            out.poly(quad, mats, outward=mid)
    if not closed:
        out.poly(rings[0], mats, outward=[sum(p[c] for p in rings[1]) / 4 for c in range(3)])
        out.poly(rings[-1], mats, outward=[sum(p[c] for p in rings[-2]) / 4 for c in range(3)])
    return out


def _strap(points, r, mat):
    return beast.tube(points, [r] * len(points), mat, 5, caps=(True, True))


# --------------------------------------------------------------------------- tack

def _bridle(m, q, leather, metal):
    """Headstall, noseband and bit rings on the head; reins along the neck to the withers."""
    head = m.parts["head"].mesh
    hl, hr, sl, sr = q.head, q.head_r, q.snout, q.snout_r
    drop = -hr * 0.25
    nose_z = hl * 0.45 + sl * 0.45
    head.merge(hoop(1.0, 0.012, leather, 0.0, 12, "z", (0.0, drop, nose_z), 1.0)
               .transformed(translate(0.0, drop, nose_z), _scale(sr * 1.12, sr * 1.05, 1.0), translate(0.0, -drop, -nose_z)))
    head.merge(hoop(1.0, 0.012, leather, 0.0, 12, "z", (0.0, 0.0, -hl * 0.12), 1.0)
               .transformed(translate(0.0, 0.0, -hl * 0.12), _scale(hr * 1.06, hr * 1.04, 1.0),
                            translate(0.0, 0.0, hl * 0.12)))
    bit_z = hl * 0.45 + sl * 0.62
    for s in (1, -1):
        head.merge(_strap([(s * hr * 0.98, -hr * 0.05, -hl * 0.12), (s * hr * 0.95, -hr * 0.2, hl * 0.2),
                           (s * sr * 1.12, drop - sr * 0.1, nose_z)], 0.011, leather))
        head.merge(hoop(sr * 0.32, 0.008, metal, 0.0, 8, "x", (s * sr * 1.12, drop - sr * 0.45, bit_z), 1.0))
    if q.ears in ("pointy", "small", "long"):  # a brow band in front of the ears
        head.merge(_strap([(hr * 0.75, hr * 0.62, hl * 0.02), (0.0, hr * 1.01, hl * 0.04),
                           (-hr * 0.75, hr * 0.62, hl * 0.02)], 0.01, leather))
    neck = m.parts["neck"].mesh  # the reins: from the bit, along the crest, sagging a little
    nr, nl = q.neck_r, q.neck
    for s in (1, -1):
        neck.merge(_strap([(s * nr * 1.05, -nr * 0.25, nl * 1.08), (s * nr * 1.18, nr * 0.35, nl * 0.65),
                           (s * nr * 0.95, nr * 0.95, nl * 0.25), (s * nr * 0.55, nr * 1.12, 0.02)], 0.01, leather))


def _scale(x, y, z):
    from ..mesh import scale
    return scale(x, y, z)


def _saddle(m, q, z_mid, cloth, leather, metal, war=False, lift=0.0):
    """Blanket, seat, pommel and cantle, fenders, girth and stirrups; returns the seat (x, y, z)."""
    body = m.parts["body"].mesh
    L = q.length
    k = L / 1.7
    half = 0.17 * L
    body.merge(_shell(q, z_mid - half, z_mid + half, -1.25, 1.25, 0.004, 0.012, cloth, 10, lift))
    seat0, seat1 = z_mid - half * 0.72, z_mid + half * 0.72
    body.merge(_shell(q, seat0, seat1, -0.95, 0.95, 0.016, 0.035 * k, leather, 8, lift))
    rise = (0.09 if war else 0.06) * k
    body.merge(_shell(q, seat0 - 0.01, seat0 + 0.07 * k, -0.62, 0.62, 0.05 * k, rise, leather, 6, lift))  # cantle
    body.merge(_shell(q, seat1 - 0.07 * k, seat1 + 0.01, -0.42, 0.42, 0.05 * k, rise * 0.9, leather, 6, lift))
    body.merge(sphere(0.028 * k, metal, 3, 6, center=_surface(q, 0.0, seat1 - 0.02 * k, 0.05 * k + rise * 0.9 + 0.012,
                                                                lift)))  # the horn cap
    for s in (1, -1):  # fenders hanging down the sides
        a0, a1 = (0.9, 1.55) if s > 0 else (-1.55, -0.9)
        body.merge(_shell(q, z_mid - half * 0.3, z_mid + half * 0.35, a0, a1, 0.018, 0.012, leather, 4, lift))
    gz = z_mid + half * 0.25
    body.merge(_shell(q, gz - 0.035 * k, gz + 0.035 * k, -math.pi, math.pi, 0.002, 0.01, leather, 16, lift, True))
    for s in (1, -1):  # stirrup leathers and irons
        top = _surface(q, s * 1.5, z_mid, 0.03, lift)
        seat_y = _surface(q, 0.0, z_mid, 0.05, lift)[1]
        foot_y = min(seat_y - (0.5 if q.shoulder > 1.13 else 0.42), top[1] - 0.12)  # under a seated rider's feet
        x = top[0] + s * 0.015
        body.merge(box(0.012, top[1] - foot_y, 0.035 * k, leather, center=(x, (top[1] + foot_y) / 2 + 0.03, z_mid)))
        body.merge(hoop(0.055 * k, 0.009, metal, 0.0, 10, "x", (x, foot_y, z_mid), 1.15))
        body.merge(box(0.03, 0.012, 0.1 * k, metal, center=(x, foot_y - 0.06 * k, z_mid)))
        asm.add_socket(m, f"stirrup_{'l' if s > 0 else 'r'}", (x, foot_y - 0.05 * k, z_mid), (0.0, 1.0, 0.0),
                       (0.0, 0.0, 1.0), part="body", size=0.1, kind="foot")
    seat = _surface(q, 0.0, z_mid, 0.016 + 0.035 * k, lift)
    body_mesh_reins = _surface(q, 0.0, seat1, 0.05 * k + rise * 0.9, lift)
    neck_top = (0.0, q.chest[1] * 0.35 + q.neck_r * 1.12, q.length * 0.4)
    for s in (1, -1):  # the reins come back from the neck to the pommel
        body.merge(_strap([(s * q.neck_r * 0.55, neck_top[1], neck_top[2]),
                           (s * 0.05 * k, body_mesh_reins[1] + 0.02, body_mesh_reins[2] + 0.04)], 0.01, leather))
    return seat


def _pack(m, q, z_mid, cloth, rng, lift=0.0):
    body = m.parts["body"].mesh
    L, k = q.length, q.length / 1.7
    half = 0.2 * L
    body.merge(_shell(q, z_mid - half, z_mid + half, -1.3, 1.3, 0.004, 0.012, cloth, 10))
    for dz in (-half * 0.7, half * 0.7):  # the wooden cross-tree frame
        body.merge(_shell(q, z_mid + dz - 0.025, z_mid + dz + 0.025, -1.0, 1.0, 0.016, 0.04 * k, "oak", 6))
        top = _surface(q, 0.0, z_mid + dz, 0.05 * k)
        body.merge(box(0.04 * k, 0.12 * k, 0.04, "oak", center=(0.0, top[1] + 0.05 * k, top[2])))
    for s in (1, -1):
        side = _surface(q, s * 1.35, z_mid, 0.02)
        w, h, d = 0.14 * k, 0.34 * k, 0.5 * k
        bag = box(w, h, d, rng.pick(["canvas", "leather", "sacks"]), center=(side[0] + s * w * 0.5, side[1] - h * 0.3,
                                                                              z_mid))
        body.merge(bag)
        body.merge(box(w * 0.4, h * 0.25, d * 0.6, "leather", center=(side[0] + s * w * 1.05, side[1] - h * 0.15, z_mid)))
        body.merge(_shell(q, z_mid - 0.03, z_mid + 0.03, 0.0, s * 1.3, 0.02, 0.008, "leather", 6))
        asm.add_socket(m, f"pack_{'l' if s > 0 else 'r'}", (side[0] + s * w, side[1] - h * 0.3, z_mid),
                       (s, 0.0, 0.0), (0.0, 1.0, 0.0), part="body", size=0.3, kind="pack")
    top = _surface(q, 0.0, z_mid, 0.06 * k + 0.12 * k)
    roll = cylinder(0.09 * k, 0.09 * k, q.chest[0] * 2.6, rng.pick(["cloth_brown", "cloth_red", "plaid"]), 10, "x",
                    (0.0, top[1] + 0.02, top[2]))
    body.merge(roll)
    for dx in (-0.6, 0.6):
        body.merge(hoop(0.093 * k, 0.008, "rope", 0.0, 10, "x", (dx * q.chest[0], top[1] + 0.02, top[2]), 1.0))
    return (0.0, top[1] + 0.11 * k, top[2])


def _harness(m, q, metal):
    """A padded collar at the base of the neck, a back pad and traces running back to the hitches."""
    L, k = q.length, q.length / 1.7
    neck = m.parts["neck"].mesh
    nr = q.neck_r
    neck.merge(hoop(nr * 1.25, nr * 0.32, "leather_dark", 0.0, 14, "z", (0.0, 0.0, nr * 0.6), 1.15))
    for s in (1, -1):  # the hames: metal arms along the collar
        neck.merge(_strap([(s * nr * 1.45, -nr * 0.9, nr * 0.75), (s * nr * 1.6, 0.0, nr * 0.8),
                           (s * nr * 1.35, nr * 1.1, nr * 0.7)], nr * 0.08, metal))
        neck.merge(sphere(nr * 0.12, metal, 3, 6, center=(s * nr * 1.25, nr * 1.4, nr * 0.68)))
    body = m.parts["body"].mesh
    body.merge(_shell(q, -0.02 * L, 0.1 * L, -1.1, 1.1, 0.004, 0.03 * k, "leather_dark", 8))  # the back pad
    body.merge(_shell(q, 0.02 * L, 0.06 * L, -math.pi, math.pi, 0.002, 0.01, "leather_dark", 16, closed=True))
    body.merge(_shell(q, -0.42 * L, -0.38 * L, -1.7, 1.7, 0.002, 0.012, "leather_dark", 12))  # the breeching
    for s in (1, -1):
        pts = []
        for z in (0.42 * L, 0.2 * L, 0.0, -0.25 * L, -0.4 * L):
            x, y, _ = _surface(q, s * 1.6, z, 0.02)
            pts.append((x, y - 0.04 * k, z))
        end = (pts[-1][0], pts[-1][1], -0.62 * L)
        body.merge(_strap(pts + [end], 0.014 * k, "leather_dark"))
        body.merge(hoop(0.025 * k, 0.007, metal, 0.0, 8, "x", end, 1.0))
        asm.add_socket(m, f"hitch_{'l' if s > 0 else 'r'}", end, (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), part="body",
                       size=0.08, kind="hitch")


def _barding(m, q, cloth, rng):
    """A cloth caparison down to the knees, a chest plate and a face plate."""
    L, k = q.length, q.length / 1.7
    body = m.parts["body"].mesh
    cx = max(q.chest[0], q.hips[0])
    top_y = q.chest[1] * 0.15
    drop = q.shoulder * 0.42
    n = 28
    outer_t, outer_b, inner_t, inner_b = [], [], [], []
    for i in range(n):
        a = TAU * i / n
        x, z = math.sin(a), math.cos(a)
        w, l_ = cx + 0.04, L * 0.53
        outer_t.append((x * w, top_y, z * l_))
        outer_b.append((x * (w + 0.05), top_y - drop + 0.06 * math.cos(a * 3), z * (l_ + 0.05)))
        inner_t.append((x * (w - 0.012), top_y, z * (l_ - 0.012)))
        inner_b.append((x * (w + 0.038), top_y - drop + 0.06 * math.cos(a * 3), z * (l_ + 0.038)))
    trim = "trim_gold"
    for i in range(n):
        j = (i + 1) % n
        mat = cloth
        body.poly([outer_t[i], outer_b[i], outer_b[j], outer_t[j]], mat, outward=(0.0, top_y - drop / 2, 0.0))
        body.poly([inner_t[i], inner_t[j], inner_b[j], inner_b[i]], mat,
                  outward=(outer_t[i][0] * 3, top_y - drop / 2, outer_t[i][2] * 3))
        hem_o = [outer_b[i], outer_b[j]]
        hem_i = [inner_b[i], inner_b[j]]
        body.poly([hem_o[0], hem_i[0], hem_i[1], hem_o[1]], trim, outward=(0.0, top_y, 0.0))
    body.merge(_shell(q, -0.48 * L, 0.48 * L, -1.45, 1.45, 0.004, 0.01, cloth, 12))  # the cloth over the back
    for s in (1, -1):  # a crest on each flank
        disc = cylinder(0.12 * k, 0.12 * k, 0.012, "crest_red" if cloth != "cloth_red" else "crest_blue", 12, "x",
                        (s * (cx + 0.055), top_y - drop * 0.4, -0.1 * L))
        body.merge(disc)
    body.merge(_shell(q, 0.3 * L, 0.45 * L, -1.5, 1.5, 0.025, 0.02, "plate", 8))  # the chest plate
    head = m.parts["head"].mesh
    hl, hr, sl, sr = q.head, q.head_r, q.snout, q.snout_r
    drop_h = -hr * 0.25
    plate = Mesh()
    pts = [(-hr * 0.85, hr * 0.92, -hl * 0.05), (hr * 0.85, hr * 0.92, -hl * 0.05),
           (sr * 0.95, drop_h + sr * 1.05, hl * 0.45 + sl * 0.8), (-sr * 0.95, drop_h + sr * 1.05, hl * 0.45 + sl * 0.8)]
    thick = 0.012
    under = [(x, y - thick, z) for x, y, z in pts]
    plate.poly(pts, "plate", outward=(0.0, -1.0, hl * 0.4))
    plate.poly(list(reversed(under)), "plate", outward=(0.0, 1.0, hl * 0.4))
    for i in range(4):
        j = (i + 1) % 4
        plate.poly([pts[i], under[i], under[j], pts[j]], "plate", outward=(0.0, hr * 0.5, hl * 0.4))
    head.merge(plate)
    head.merge(beast.cone((0.0, hr * 0.98, hl * 0.12), (0.0, hr * 1.25, hl * 0.4), 0.025 * k, "steel", 5))


def _mane(m, q, style, mat):
    if not mat or style is None:
        return
    neck = m.parts["neck"].mesh
    nr, nl = q.neck_r, q.neck
    if style == "crest":  # a hanging crest along the top of the neck, falling to one side
        neck.merge(beast.tube([(nr * 0.2, nr * 0.85, -0.02), (nr * 0.35, nr * 0.9, nl * 0.5), (nr * 0.3, nr * 0.85, nl * 1.05)],
                              [(nr * 0.32, nr * 0.42), (nr * 0.36, nr * 0.38), (nr * 0.25, nr * 0.25)], mat, 6))
    elif style == "shaggy":
        neck.merge(beast.tube([(0.0, nr * 0.8, -0.02), (0.0, nr * 0.95, nl * 0.5), (0.0, nr * 0.9, nl * 1.05)],
                              [(nr * 0.6, nr * 0.55), (nr * 0.62, nr * 0.5), (nr * 0.45, nr * 0.35)], mat, 7))
    elif style == "brush":  # short and upright
        neck.merge(beast.tube([(0.0, nr * 0.85, 0.0), (0.0, nr * 1.0, nl * 1.0)], [(nr * 0.16, nr * 0.4),
                                                                                    (nr * 0.14, nr * 0.32)], mat, 5))
    elif style == "ruff":  # a thick ruff round the throat and chest
        neck.merge(beast.tube([(0.0, -nr * 0.1, 0.0), (0.0, -nr * 0.15, nl * 0.55)], [(nr * 1.35, nr * 1.4),
                                                                                       (nr * 1.15, nr * 1.15)], mat, 9))
    head = m.parts["head"].mesh
    if style in ("crest", "shaggy"):  # the forelock between the ears
        hl, hr = q.head, q.head_r
        head.merge(beast.tube([(0.0, hr * 0.85, -hl * 0.1), (0.0, hr * 0.98, hl * 0.12), (0.0, hr * 0.82, hl * 0.3)],
                              [(hr * 0.22, hr * 0.12), (hr * 0.2, hr * 0.1), (hr * 0.1, hr * 0.05)], mat, 5))


def _patches(m, q, mat, rng):
    body = m.parts["body"].mesh
    L = q.length
    for _ in range(7):  # flat patches on the hide (an overlay just above the skin)
        z = rng.uniform(-0.4, 0.4) * L
        a = rng.pick([-1, 1]) * rng.uniform(0.3, 1.8)
        rx, ry, dy = _girth(q, z)
        s = rng.uniform(0.35, 0.55) * min(rx, ry)
        body.merge(_shell(q, z - s, z + s, a - s / rx, a + s / rx, 0.002, 0.003, mat, 4))


def _extras(m, variant, q, rng):
    body = m.parts["body"].mesh
    L = q.length
    if variant == "desert_camel":  # the hump: the saddle sits on top of it
        rx, ry, dy = _girth(q, 0.0)
        body.merge(sphere(rx * 0.85, q.coat, 7, 12, center=(0.0, dy + ry * 0.82, 0.0), stretch=(1.0, 1.15, 1.6)))
    if variant == "draft_horse":  # feathering over the hooves
        for leg in m.meta["legs"]:
            foot = m.parts[f"foot_{leg}"].mesh
            p = q.paw
            foot.merge(beast.tube([(0.0, p * 0.9, 0.0), (0.0, p * 0.02, 0.0)], [p * 0.5, p * 0.72], "fur_white", 8,
                                  caps=(False, True)))
    if variant == "riding_ram":  # a fleece of puffs
        cx, cy = q.chest
        for k in range(7):
            z = (-0.38 + 0.76 * k / 6) * L
            body.merge(sphere(cx * 1.08, q.coat, 4, 9, center=(0.0, cy * 0.05, z), stretch=(1.0, 0.95, 0.85)))
    if variant in ("riding_horse", "war_horse", "pony") and rng.uniform(0, 1) < 0.6:  # a blaze down the face
        head = m.parts["head"].mesh
        hl, hr, sl, sr = q.head, q.head_r, q.snout, q.snout_r
        drop = -hr * 0.25
        head.merge(beast.tube([(0.0, hr * 0.97, hl * 0.12), (0.0, drop + sr * 1.02, hl * 0.45 + sl * 0.5),
                               (0.0, drop + sr * 0.82, hl * 0.45 + sl * 0.9)],
                              [(hr * 0.18, 0.004), (sr * 0.3, 0.004), (sr * 0.25, 0.004)], "fur_white", 4))


# --------------------------------------------------------------------------- the model

def mount(variant="riding_horse", seed=0, coat="any", tack="auto", cloth="any"):
    """A rideable beast (an invented breed) on a procibattle.beast rig, wearing its tack."""
    rng = rng_for("mounts-mount", variant, seed)
    q, coat, mane_mat, patch = _spec(variant, coat, rng)
    _, family, default_tack, carry, mane = MOUNTS[variant]
    tack = default_tack if tack == "auto" else tack
    cloth = cloth if cloth in CLOTHS else rng.pick(CLOTHS)
    m = beast.quadruped(q, f"{variant}_{seed}")
    m.meta.update(atlas=LAYOUT, kind="mount", mount_kind=variant, coat=coat, tack=tack)
    _mane(m, q, mane, mane_mat)
    if patch:
        _patches(m, q, patch, rng)
    _extras(m, variant, q, rng)
    metal = "iron" if variant in ("war_wolf", "strider_lizard") else "brass" if tack == "harness" else "steel"
    L = q.length
    z_mid = 0.0 if variant == "desert_camel" else 0.03 * L
    lift = _girth(q, 0.0)[0] * 0.85 * 1.15 - _girth(q, 0.0)[1] * 0.18 if variant == "desert_camel" else 0.0
    if tack != "harness" and variant not in ("war_wolf", "strider_lizard"):
        _bridle(m, q, "leather_dark" if tack == "barding" else "leather", metal)
    elif variant in ("war_wolf", "strider_lizard"):
        nr = q.neck_r  # a studded collar instead of a bridle
        m.parts["neck"].mesh.merge(hoop(nr * 1.12, nr * 0.12, "leather_dark", 0.0, 14, "z", (0.0, 0.0, q.neck * 0.35), 1.1))
        for k in range(6):
            a = TAU * k / 6
            m.parts["neck"].mesh.merge(sphere(nr * 0.09, metal, 2, 5, center=(math.cos(a) * nr * 1.26, math.sin(a) * nr * 1.37,
                                                                             q.neck * 0.35)))
    seat = None
    if tack in ("saddle", "barding"):
        seat = _saddle(m, q, z_mid, cloth, "leather_red" if tack == "barding" else "leather", metal,
                       war=tack == "barding", lift=lift)
    elif tack == "pack":
        seat = _pack(m, q, z_mid, cloth, rng, lift)
    elif tack == "harness":
        _harness(m, q, metal)
    if tack == "barding":
        _barding(m, q, cloth, rng)
    if seat is None:  # bareback (or under a harness): the top of the back
        seat = _surface(q, 0.0, z_mid, 0.0, lift)
    asm.add_socket(m, "rider", seat, (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), part="body", size=0.4, kind="seat")
    beast._finish(m)
    body_y = m.parts["body"].offset[1]
    m.meta["mount"] = {"seat_height": round(body_y + seat[1], 3), "walk_speed": m.meta["walk_speed"],
                       "run_speed": m.meta["run_speed"], "carry_kg": carry, "pulls": tack == "harness",
                       "riders": 0 if tack in ("pack", "harness") else 1}
    m.meta["colliders"] = [{"type": "box", "part": "body", "center": [0.0, 0.0, 0.0],
                            "size": [round(2 * max(q.chest[0], q.hips[0]), 3), round(2 * q.chest[1], 3), round(L, 3)]}]
    m.meta["spots"] = {"mount": [[round(s * (q.chest[0] + 0.45), 3), 0.0, round(z_mid, 3), -s * math.pi / 2]
                                 for s in (1, -1)]}
    return m


def mount_clips(variant, seed=0, **params):
    m = mount(variant, seed, **params)
    out = beast.clips(m, CLIP_KINDS + ["rise"])
    out["rear"] = out.pop("rise")
    return out


register("mounts", "mount", mount, list(MOUNTS), ("mount", "creature", "animal", "rideable"), LAYOUT,
         clips=mount_clips, doc="rideable beasts with saddles, packs, harness or barding and a rider socket",
         params={"coat": Param("any", choices=["any"] + MOUNT_COATS, doc="coat colouring (if the breed has it)"),
                 "tack": Param("auto", choices=["auto"] + TACK, doc="what it wears"),
                 "cloth": Param("any", choices=["any"] + CLOTHS, doc="saddle cloth and caparison colour")})
