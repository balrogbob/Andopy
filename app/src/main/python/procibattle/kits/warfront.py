"""The warfront kit: everything on the ground and over it in the real-time strategy rules (warfront.py), made to be
drawn small from above. warfront/unit has the thirty units of the three peoples, with clips for standing, walking,
fighting, dying and their tricks; warfront/building the twenty-seven buildings, each with something that moves;
warfront/site a building going up, by people, size and stage; warfront/wreck what's left; warfront/node the ore and
the vents; and warfront/doodad what blocks the way on each kind of ground.

One metre is one cell of the battlefield. Everything faces +z. On the "front" atlas, whose team tiles take the side's
colour. warart.py makes sheets of sprites from it.
"""

import math

from .. import warkinds as K
from ..mesh import Mesh, loft, ring, rot_x, translate, uv_density
from ..registry import Param, register
from . import warbases as B
from .warshapes import (LAYOUT, TAU, at, ball, bev, blade, both, bx, clips, cyl, ease, hull, join, model, shard, torus,
                        tube, wave)

UNITS = list(K.UNITS)
BUILDINGS = list(K.BUILDINGS)

# --------------------------------------------------------------------------- the Compact


def _leg(h, w, plate_="fr_plate"):
    """(thigh, shin) of an armoured leg; the hip is at 0, the knee at -0.46 h."""
    thigh = join(tube([(0, 0, 0), (0, -0.46 * h, 0.03)], [w, w * 0.85], "fr_dark"),
                 bx(w * 2.1, 0.3 * h, w * 2.2, plate_, 0, -0.24 * h, 0.02, (0.9, 0.9)))
    shin = join(tube([(0, 0, 0), (0, -0.44 * h, -0.02)], [w * 0.85, w * 0.7], "fr_dark"),
                bx(w * 2.2, 0.34 * h, w * 2.3, plate_, 0, -0.24 * h, 0.0, (0.85, 0.85)),
                bx(w * 2.2, 0.1 * h, w * 3.6, "fr_dark", 0, -0.5 * h, w * 0.6, (0.9, 0.8)))
    return thigh, shin


def _soldier(m, h=0.5, w=0.075, chest=(0.36, 0.34, 0.24), pads=0.16, gun=None, back=None, head=None, plate_="fr_plate"):
    """An armoured figure: hips, chest, head, arms (with what's in them) and legs with knees. h is the leg's length."""
    thigh, shin = _leg(h, w, plate_)
    cx, cy, cz = chest
    m.add("hips", join(bx(cx * 0.75, 0.12, cz * 0.8, "fr_dark"), bx(cx * 0.8, 0.07, cz * 0.9, "team_plate", 0, 0.02)),
          (0, h, 0))
    for side, x in (("l", cx * 0.28), ("r", -cx * 0.28)):
        m.add(f"leg_{side}", thigh, (x, -0.02, 0), parent="hips")
        m.add(f"shin_{side}", shin, (0, -0.46 * h, 0.03), parent=f"leg_{side}")
    body = join(
        bev(cx, cy, cz, plate_, 0, cy / 2 + 0.04, 0, 0.05),
        bx(cx * 0.5, cy * 0.4, 0.04, "team_plate", 0, cy * 0.62, cz / 2 + 0.01),
        bx(cx * 0.62, cy * 0.34, 0.05, "fr_vent", 0, cy * 0.55, -cz / 2 - 0.01),
        both(ball(pads, "team_plate", cx / 2 + pads * 0.45, cy * 0.86, 0, (1.0, 0.95, 1.15), 4, 8, True)),
        both(tube([(cx / 2 + 0.02, cy * 0.85, 0), (cx / 2 + 0.05, cy * 0.42, 0.06)], [w * 0.9, w * 0.8], "fr_dark")))
    if back is not None:
        body.merge(back)
    m.add("chest", body, (0, 0.06, 0), parent="hips")
    m.add("head", head or _helmet(), (0, cy + 0.05, 0.01), parent="chest")
    arms = both(tube([(cx / 2 + 0.05, -0.02, 0.0), (cx / 2 - 0.02, -0.08, 0.2)], [w * 0.85, w * 0.7], plate_))
    if gun is not None:
        arms.merge(gun)
    m.add("arms", arms, (0, cy * 0.42, 0.06), parent="chest")


def _helmet(r=0.105, mat="fr_plate"):
    return join(ball(r, mat, 0, r * 0.9, 0, (1.0, 1.1, 1.15), 5, 8),
                bx(r * 1.5, r * 0.6, 0.05, "fr_glass", 0, r * 0.95, r * 0.98),
                bx(0.03, r * 0.5, r * 2, "team_plate", 0, r * 1.9, -0.01))


def _rifle(n=0.5):
    return join(bx(0.06, 0.09, n * 0.6, "fr_dark", 0, -0.07, 0.24),
                cyl(0.022, 0.022, n * 0.6, "fr_steel", 0, -0.05, 0.24 + n * 0.55, "z", 6),
                bx(0.05, 0.13, 0.07, "fr_steel", 0, -0.16, 0.24))


def _march(t, swing=0.75, bob=0.035, lean=0.12):
    s = wave(t)
    return {
        "hips": (lean, 0, 0, 0, abs(wave(t)) * bob, 0), "leg_l": (-s * swing, 0, 0), "leg_r": (s * swing, 0, 0),
        "shin_l": (max(0.0, wave(t, 0.75)) * 1.1 + 0.1, 0, 0), "shin_r": (max(0.0, wave(t, 0.25)) * 1.1 + 0.1, 0, 0),
        "chest": (0, s * 0.12, 0), "arms": (0.08, -s * 0.1, 0)
    }


def _kick(t, by=0.07):
    k = max(0.0, 1 - t * 2.2)
    return {
        "arms": (-0.18 * k, 0, 0, 0, 0, -by * k), "chest": (-0.1 * k, 0, 0), "leg_l": (-0.25, 0, 0),
        "shin_l": (0.3, 0, 0), "leg_r": (0.28, 0, 0), "shin_r": (0.1, 0, 0)
    }


def _fall(t, h=0.5):
    e = min(1.0, t * 1.3)**2
    return {
        "hips": (-1.5 * e, 0.3 * e, 0, 0, -(h - 0.13) * e, -0.12 * e), "arms": (-0.9 * e, 0, 0.3 * e),
        "leg_l": (-0.5 * wave(t * 0.5) - 0.1 * e, 0, 0.1 * e), "leg_r": (0.2 * e, 0, -0.15 * e),
        "head": (-0.3 * e, 0, 0), "shin_l": (0.7 * wave(t * 0.5) + 0.2 * e, 0, 0)
    }


def _foot_clips(m, h=0.5, attack=5, more=None):
    table = {
        "idle": (4, 3, True,
                 lambda t: {"chest": (0.02 * wave(t), 0, 0, 0, 0.008 * wave(t), 0), "head": (0, 0.12 * wave(t), 0)}),
        "walk": (8, 12, True, _march), "attack": (attack, 14, False, _kick),
        "die": (7, 12, False, lambda t: _fall(t, h))
    }
    table.update(more or {})
    return clips(m, table)


def _rigger(m):
    tool = join(bx(0.07, 0.1, 0.3, "fr_stripe", 0.04, -0.07, 0.3),
                cyl(0.05, 0.02, 0.16, "fr_steel", 0.04, -0.07, 0.5, "z", 6),
                ball(0.03, "fr_flame", 0.04, -0.07, 0.6, lat=3, lon=6))
    pack = join(bev(0.34, 0.36, 0.2, "fr_stripe", 0, 0.22, -0.23),
                both(cyl(0.05, 0.05, 0.3, "fr_steel", 0.12, 0.3, -0.36)),
                tube([(0.15, 0.4, -0.25), (0.28, 0.55, -0.1), (0.24, 0.42, 0.22)], 0.03, "fr_dark"))
    _soldier(m, 0.44, 0.08, (0.38, 0.32, 0.26), 0.12, tool, pack,
             join(_helmet(0.11, "fr_stripe"), ball(0.03, "fr_lamp", 0.07, 0.2, 0.09, lat=3, lon=5)))

    def dig(t):
        return {
            "chest": (0.35 + 0.18 * wave(t), 0.15 * wave(t, 0.3), 0), "arms": (0.25 * wave(t, 0.1), 0, 0),
            "leg_l": (-0.4, 0, 0), "shin_l": (0.5, 0, 0), "leg_r": (0.3, 0, 0)
        }

    return _foot_clips(m, 0.44, more={"work": (6, 10, True, dig)})


def _trooper(m):
    pack = join(bev(0.26, 0.26, 0.12, "fr_steel", 0, 0.22, -0.18),
                cyl(0.01, 0.01, 0.4, "fr_dark", 0.1, 0.5, -0.18, sides=4))
    _soldier(m, gun=_rifle(), back=pack)

    def surge(t):
        return {**_march(t, 0.95, 0.05, 0.3)}

    return _foot_clips(m, more={"surge": (8, 18, True, surge)})


def _breacher(m):
    gun = join(bx(0.16, 0.16, 0.4, "fr_steel", 0, -0.1, 0.26),
               both(cyl(0.045, 0.055, 0.34, "fr_dark", 0.05, -0.09, 0.6, "z", 8)),
               bx(0.18, 0.06, 0.12, "team_plate", 0, 0.0, 0.26))
    pack = join(bev(0.44, 0.42, 0.24, "fr_steel", 0, 0.28, -0.28), both(cyl(0.07, 0.08, 0.2, "fr_vent", 0.14, 0.5,
                                                                            -0.3)))
    _soldier(
        m, 0.52, 0.12, (0.56, 0.46, 0.38), 0.24, gun, pack,
        join(ball(0.12, "fr_plate", 0, 0.05, 0.06, (1.1, 0.9, 1.1), 4, 8), bx(0.17, 0.05, 0.05, "fr_lamp", 0, 0.07,
                                                                              0.17)))
    return _foot_clips(m, 0.52)


def _lancer(m):
    launcher = join(cyl(0.085, 0.085, 0.95, "fr_steel", 0.24, 0.24, 0.08, "z", 8, ("fr_dark", "fr_dark")),
                    cyl(0.11, 0.11, 0.14, "team_plate", 0.24, 0.24, 0.42, "z", 8),
                    bx(0.06, 0.12, 0.14, "fr_glass", 0.13, 0.32, 0.25),
                    cyl(0.06, 0.11, 0.12, "fr_dark", 0.24, 0.24, -0.45, "z", 8))
    pack = both(cyl(0.06, 0.03, 0.34, "fr_plate", 0.09, 0.32, -0.2, sides=6))
    _soldier(m, gun=launcher, back=pack)
    return _foot_clips(m)


def _medic(m):
    tool = join(cyl(0.035, 0.05, 0.26, "la_pale", 0.05, -0.05, 0.3, "z", 6),
                ball(0.045, "ore_gas", 0.05, -0.05, 0.45, lat=4, lon=6))
    pack = join(bev(0.32, 0.34, 0.18, "la_pale", 0, 0.22, -0.22),
                both(cyl(0.05, 0.05, 0.28, "ore_gas", 0.2, 0.22, -0.22, sides=6)))
    _soldier(m, gun=tool, back=pack, plate_="la_pale", head=_helmet(0.105, "la_pale"))
    tend = (6, 8, True, lambda t: {"arms": (-0.3 + 0.12 * wave(t), 0.1 * wave(t, 0.2), 0), "chest": (0.2, 0, 0)})
    return _foot_clips(m, more={"attack": tend, "trick": tend})


def _skiff(m):
    body = join(
        hull([(0.62, 0.06, 0.05, 0.0), (0.3, 0.22, 0.12, 0.02), (-0.35, 0.26, 0.14, 0.03), (-0.55, 0.18, 0.1, 0.04)],
             "fr_plate"), ball(0.13, "fr_glass", 0, 0.12, 0.1, (0.9, 0.7, 1.6), 4, 8),
        bx(0.2, 0.05, 0.3, "team_plate", 0, 0.17, -0.3),
        both(tube([(0.2, 0.0, 0.1), (0.42, -0.05, 0.12)], 0.05, "fr_dark")),
        both(
            join(torus(0.17, 0.05, "team_plate", 12, 5).transformed(),
                 cyl(0.13, 0.13, 0.03, "fr_dark")).transformed(translate(0.5, -0.05, 0.22))),
        both(at(join(torus(0.15, 0.045, "fr_steel", 12, 5), cyl(0.12, 0.12, 0.03, "fr_dark")), 0.36, 0.0, -0.4)),
        both(cyl(0.05, 0.03, 0.08, "fr_flame", 0.1, 0.05, -0.6, "z", 6)))
    m.add("body", body, (0, 0.3, 0))
    m.add(
        "gun",
        join(ball(0.07, "fr_dark", lat=4, lon=6), both(cyl(0.02, 0.015, 0.3, "fr_steel", 0.03, 0, 0.18, "z", 5)),
             ball(0.025, "ore_plain", 0, 0, 0.35, lat=3, lon=5)), (0, 0.24, -0.12), parent="body")
    return clips(
        m, {
            "idle": (6, 6, True, lambda t: {"body": (0.02 * wave(t), 0, 0.02 * wave(t, 0.25), 0, 0.02 * wave(t), 0)}),
            "walk": (6, 10, True, lambda t: {"body": (0.12, 0, 0.03 * wave(t), 0, 0.02 * wave(t, 0.3), 0)}),
            "attack": (4, 14, False, lambda t: {"gun": (0, 0, 0, 0, 0, -0.06 * (1 - t))}),
            "die": (6, 12, False, lambda t: {"body": (0.5 * ease(t), 0.6 * t, 0.7 * ease(t), 0, -0.18 * ease(t), 0)})
        })


def _strider(m):
    m.add("hips", join(bx(0.5, 0.16, 0.36, "fr_dark"), both(cyl(0.13, 0.13, 0.12, "fr_steel", 0.3, 0, 0, "x", 10))),
          (0, 0.78, 0))
    thigh = join(bx(0.16, 0.44, 0.22, "fr_plate", 0, -0.16, -0.08, (1, 0.8), (0, 0.06)),
                 cyl(0.09, 0.09, 0.2, "fr_steel", 0, -0.38, -0.16, "x", 8))
    shin = join(tube([(0, 0, 0), (0, -0.36, 0.2)], [0.07, 0.06], "fr_steel"),
                bx(0.17, 0.3, 0.12, "team_plate", 0, -0.16, 0.12))
    foot = join(bx(0.24, 0.08, 0.3, "fr_dark", 0, 0, 0.06, (0.8, 0.8)),
                both(bx(0.07, 0.05, 0.16, "fr_steel", 0.08, -0.01, 0.26)))
    for s, x in (("l", 0.32), ("r", -0.32)):
        m.add(f"leg_{s}", thigh, (x, 0, 0), parent="hips")
        m.add(f"shin_{s}", shin, (0, -0.38, -0.16), parent=f"leg_{s}")
        m.add(f"foot_{s}", foot, (0, -0.36, 0.2), parent=f"shin_{s}")
    cab = join(
        hull([(0.42, 0.2, 0.12, 0.2), (0.16, 0.3, 0.2, 0.24), (-0.3, 0.3, 0.2, 0.26), (-0.42, 0.22, 0.14, 0.26)],
             "fr_plate", 8), bx(0.3, 0.12, 0.1, "fr_glass", 0, 0.27, 0.36),
        bx(0.4, 0.05, 0.34, "team_plate", 0, 0.46, -0.1), bx(0.34, 0.22, 0.1, "fr_vent", 0, 0.26, -0.42),
        both(cyl(0.035, 0.035, 0.2, "fr_dark", 0.17, 0.5, -0.36, sides=6)))
    m.add("cab", cab, (0, 0.04, 0), parent="hips")
    gun = join(bev(0.18, 0.22, 0.42, "fr_steel", 0, 0, 0),
               both(cyl(0.035, 0.035, 0.5, "fr_dark", 0.045, 0.02, 0.42, "z", 6)),
               bx(0.19, 0.06, 0.2, "team_plate", 0, 0.13, -0.05))
    m.add("gun_l", gun, (0.44, 0.26, 0.05), parent="cab")
    m.add("gun_r", gun, (-0.44, 0.26, 0.05), parent="cab")

    def walk(t):
        s = wave(t)
        up = max(0.0, wave(t, 0.75)), max(0.0, wave(t, 0.25))
        return {
            "hips": (0, 0, 0.03 * s, 0, 0.03 * abs(s), 0), "leg_l": (-s * 0.5 - up[0] * 0.2, 0, 0),
            "leg_r": (s * 0.5 - up[1] * 0.2, 0, 0), "shin_l": (up[0] * 0.6, 0, 0), "shin_r": (up[1] * 0.6, 0, 0),
            "foot_l": (s * 0.5 - up[0] * 0.4, 0, 0), "foot_r": (-s * 0.5 - up[1] * 0.4, 0, 0), "cab": (0, 0.05 * s, 0)
        }

    return clips(
        m, {
            "idle": (4, 3, True, lambda t: {"cab": (0.01 * wave(t), 0.06 * wave(t), 0)}), "walk": (8, 10, True, walk),
            "attack": (4, 16, False, lambda t: {
                "gun_l": (0, 0, 0, 0, 0, -0.1 * max(0, 1 - 2 * t)), "gun_r": (0, 0, 0, 0, 0, -0.1 * max(
                    0, 1 - abs(t - 0.5) * 3)), "cab": (-0.04, 0, 0)
            }), "die": (7, 12, False, lambda t: {
                "hips": (0.5 * ease(t), 0.2 * t, 0.9 * ease(t), 0.1 * t, -0.5 * ease(t), 0), "leg_l": (
                    -0.8 * t, 0, 0.3 * t), "leg_r": (0.6 * t, 0, 0), "shin_r": (0.8 * t, 0, 0), "gun_r": (0.7 * t, 0,
                                                                                                          0.5 * t)
            })
        })


def _bastion(m):
    track = join(bx(0.3, 0.26, 1.5, "fr_track", 0, 0.17, 0, (1, 0.9)), bx(0.32, 0.1, 1.2, "team_plate", 0.01, 0.34, 0),
                 *[cyl(0.1, 0.1, 0.32, "fr_steel", 0, 0.13, z, "x", 8) for z in (-0.52, -0.18, 0.18, 0.52)])
    body = join(at(track, 0.5), at(track, -0.5), bx(0.8, 0.26, 1.4, "fr_plate", 0, 0.32, 0, (0.92, 0.85), (0, -0.04)),
                bx(0.7, 0.08, 0.3, "fr_vent", 0, 0.46, -0.48),
                both(ball(0.045, "fr_lamp", 0.28, 0.36, 0.68, lat=3, lon=6)),
                bx(0.5, 0.12, 0.1, "fr_stripe", 0, 0.26, 0.7))
    m.add("body", body)
    m.add(
        "turret",
        join(bev(0.72, 0.24, 0.8, "fr_plate", 0, 0.12, -0.05, 0.07), bx(0.4, 0.05, 0.4, "team_plate", 0, 0.26, -0.15),
             cyl(0.1, 0.1, 0.06, "fr_dark", 0.2, 0.27, 0.12), bx(0.3, 0.14, 0.14, "fr_steel", 0, 0.12, 0.4),
             cyl(0.02, 0.02, 0.4, "fr_dark", -0.28, 0.42, -0.35, sides=4)), (0, 0.46, -0.05), parent="body")
    m.add(
        "gun",
        join(cyl(0.07, 0.06, 0.95, "fr_steel", 0, 0, 0.5, "z", 8), cyl(0.09, 0.09, 0.16, "fr_dark", 0, 0, 0.95, "z",
                                                                       8)), (0, 0.13, 0.42), parent="turret")
    leg = join(bx(0.5, 0.1, 0.16, "fr_stripe", 0.25, 0.0, 0), bx(0.16, 0.26, 0.26, "fr_steel", 0.52, -0.13, 0))
    for k, (x, z) in enumerate(((0.3, 0.5), (0.3, -0.5), (-0.3, 0.5), (-0.3, -0.5))):
        m.add(f"spade_{k}", leg, (x, 0.3, z), (0, 0 if x > 0 else math.pi, 0), parent="body")
    folded = {f"spade_{k}": (0, 0, 0, -0.3 if k < 2 else 0.3, -0.08, 0) for k in range(4)}

    def anchor(t):
        e = ease(t)
        out = {f"spade_{k}": (0, 0, 0, (-0.3 + 0.42 * e) * (1 if k < 2 else -1), -0.08 + 0.03 * e, 0) for k in range(4)}
        out["body"] = (0, 0, 0, 0, 0.08 * e, 0)
        out["gun"] = (-0.45 * e, 0, 0, 0, 0.05 * e, 0.12 * e)
        return out

    def fire(base):

        def f(t):
            out = dict(base)
            g = out.get("gun", (0, 0, 0, 0, 0, 0))
            out["gun"] = (*g[:5], g[5] - 0.22 * max(0, 1 - t * 1.6))
            return out

        return f

    down = anchor(1.0)
    return clips(
        m, {
            "idle": (1, 1, True, lambda t: folded), "walk": (
                4, 12, True,
                lambda t: {**folded, "body": (0.008 * wave(t), 0, 0.006 * wave(t, 0.3), 0, 0.012 * abs(wave(t)), 0)}),
            "attack": (5, 14, False, fire(folded)), "anchor": (8, 6, False, anchor),
            "anchored": (1, 1, True, lambda t: down), "anchored_attack": (6, 12, False, fire(down)),
            "die": (6, 12, False, lambda t: {
                **folded, "turret": (0.2 * t, 0.8 * t, 0.5 * ease(t), 0.15 * t, 0.12 * wave(t / 2), 0), "gun": (
                    0.35 * t, 0, 0), "body": (0, 0, -0.06 * t)
            })
        })


def _warden(m):
    m.add(
        "body",
        join(ball(0.2, "fr_plate", 0, 0, 0, (1, 0.75, 1), 6, 10), torus(0.3, 0.05, "team_plate", 14, 5),
             ball(0.1, "fr_glass", 0, -0.02, 0.15, lat=4, lon=8), both(bx(0.14, 0.03, 0.06, "fr_dark", 0.24, 0, 0)),
             cyl(0.012, 0.012, 0.24, "fr_dark", 0, 0.24, -0.06, sides=4),
             ball(0.03, "fr_lamp", 0, 0.36, -0.06, lat=3, lon=5)), (0, 0, 0))
    m.add(
        "dish",
        join(at(cyl(0.02, 0.15, 0.07, "la_pale", 0, 0, 0.08, "z", 10), 0, 0.05, 0, -0.5),
             ball(0.03, "fr_lamp", 0, 0.1, 0.16, lat=3, lon=5)), (0, 0.16, 0), parent="body")
    turn = (8, 6, True, lambda t: {"dish": (0, TAU * t, 0), "body": (0, 0, 0.05 * wave(t), 0, 0.03 * wave(t), 0)})
    return clips(m, {"idle": turn, "walk": turn, "die": _spin_out()})


def _spin_out(n=6, part="body"):
    return n, 12, False, lambda t: {part: (0.5 * t, 2.2 * t, 0.8 * t, 0, -0.3 * t * t, 0)}


def _kestrel(m):
    pod = join(bev(0.2, 0.2, 0.4, "fr_steel"),
               *[cyl(0.035, 0.035, 0.08, "fr_dark", x, y, 0.21, "z", 6) for x in (-0.05, 0.05) for y in (-0.05, 0.05)])
    body = join(
        hull([(0.8, 0.05, 0.05, -0.05), (0.5, 0.16, 0.13, 0.0), (-0.1, 0.2, 0.18, 0.03), (-0.5, 0.12, 0.12, 0.05),
              (-0.95, 0.05, 0.05, 0.1)], "fr_plate"), ball(0.13, "fr_glass", 0, 0.1, 0.36, (0.85, 0.75, 1.7), 4, 8),
        bx(1.0, 0.05, 0.26, "team_plate", 0, 0.08, -0.08), both(at(pod, 0.4, -0.06, 0.02)),
        both(bx(0.04, 0.3, 0.18, "team_plate", 0.12, 0.2, -0.88, (1, 0.6), (0.06, -0.05))),
        bx(0.4, 0.03, 0.12, "fr_steel", 0, 0.1, -0.88), cyl(0.05, 0.05, 0.12, "fr_dark", 0, -0.12, 0.6, sides=6))
    m.add("body", body)
    rotor = join(torus(0.26, 0.035, "fr_steel", 14, 5), cyl(0.06, 0.05, 0.1, "fr_dark"),
                 *[at(bx(0.5, 0.015, 0.07, "fr_dark"), ry=k * TAU / 6) for k in range(3)])
    for s, x in (("l", 0.68), ("r", -0.68)):
        m.add(f"fan_{s}", rotor, (x, 0.1, -0.08), parent="body")

    def fly(lean):
        return lambda t: {
            "fan_l": (0, TAU / 6 * t, 0), "fan_r": (0, -TAU / 6 * t, 0), "body": (lean, 0, 0.02 * wave(t), 0, 0.02 *
                                                                                  wave(t, 0.2), 0)
        }

    return clips(
        m, {
            "idle": (4, 14, True, fly(0.0)), "walk": (4, 14, True, fly(0.14)),
            "attack": (4, 14, False, lambda t: {**fly(-0.06 * (1 - t))(t)}), "die": _spin_out()
        })


def _paragon(m):
    turret = join(bev(0.26, 0.12, 0.28, "fr_steel"), both(cyl(0.028, 0.028, 0.34, "fr_dark", 0.06, 0.02, 0.28, "z", 6)))
    body = join(
        hull([(1.75, 0.12, 0.1, 0.0), (1.2, 0.36, 0.22, 0.0), (0.2, 0.46, 0.28, 0.0), (-1.0, 0.5, 0.3, 0.0),
              (-1.5, 0.4, 0.24, 0.0)], "fr_plate", 8), both(bev(0.24, 0.34, 1.5, "fr_steel", 0.56, -0.04, -0.4)),
        both(bx(0.06, 0.2, 1.1, "team_plate", 0.7, 0.0, -0.4)), bev(0.42, 0.26, 0.6, "fr_plate", 0, 0.38, -0.75),
        bx(0.36, 0.08, 0.08, "fr_glass", 0, 0.44, -0.44), bx(0.3, 0.16, 0.3, "team_plate", 0, 0.58, -0.8),
        bx(0.5, 0.05, 0.9, "team_plate", 0, 0.27, 0.45, (0.8, 0.95)), bx(0.16, 0.04, 1.3, "fr_stripe", 0, -0.29, 0.1),
        *[cyl(0.13, 0.1, 0.24, "fr_dark", x, 0.0, -1.55, "z", 8) for x in (-0.52, -0.2, 0.2, 0.52)],
        *[cyl(0.09, 0.03, 0.14, "fr_flame", x, 0.0, -1.72, "z", 8) for x in (-0.52, -0.2, 0.2, 0.52)],
        *[cyl(0.012, 0.012, 0.4, "fr_dark", x, 0.75, -0.9, sides=4) for x in (-0.1, 0.12)],
        both(bx(0.02, 0.05, 0.05, "fr_lamp", 0.38, 0.12, 0.95)))
    m.add("body", body)
    for k, (x, y, z) in enumerate(((0, 0.36, 0.8), (0, 0.36, 0.1), (0.56, 0.2, 0.1), (-0.56, 0.2, 0.1))):
        m.add(f"gun_{k}", turret, (x, y, z), parent="body")

    def fire(t):
        return {f"gun_{k}": (0, 0, 0, 0, 0, -0.08 * max(0.0, 1 - abs(t - k / 4) * 4)) for k in range(4)}

    big = (6, 10, False, lambda t: {**fire(t), "body": (-0.03 * (1 - t), 0, 0, 0, 0, -0.1 * wave(t / 2))})
    drift = (4, 4, True, lambda t: {"body": (0, 0, 0.012 * wave(t), 0, 0.015 * wave(t), 0)})
    return clips(
        m, {
            "idle": drift, "walk": drift, "attack": (6, 16, False, fire), "trick": big,
            "die": (10, 10, False, lambda t: {"body": (0.35 * ease(t), 0.25 * t, 0.4 * ease(t), 0, -0.6 * t * t, 0)})
        })


# --------------------------------------------------------------------------- the skarn


def _spine(stations, sides=8):
    """An animal's body from [(z, half width, half height, centre y)]: shell above, hide below, team on the ridge."""
    mats = [None] * sides
    n = sides
    for k in range(n):
        a = TAU * (k + 1) / n  # the middle of edge k (ring() starts half a step round)
        up = math.sin(a)
        mats[k] = "team_hide" if up > 0.93 else "sk_shell" if up > -0.05 else "sk_hide"
    return loft([ring((0.0, y, z), rx, ry, sides, "z") for z, rx, ry, y in stations], "sk_hide", edge_mats=mats)


def _claw_leg(out, up, down, r=0.05, fore=0.0, mat="sk_shell"):
    """A jointed insect leg from 0: out and up to the knee, then down to a point."""
    knee = (out * 0.5, up, fore * 0.4)
    return join(
        tube([(0, 0, 0), knee], [r, r * 0.85], mat, 5),
        tube([knee, (out * 0.86, -down * 0.45, fore * 0.85), (out, -down, fore)], [r * 0.9, r * 0.6, 0.008], "sk_bone",
             5), ball(r * 1.15, "sk_hide", *knee, lat=3, lon=6))


def _jaw(n=0.16, r=0.03, curl=0.06, mat="sk_bone"):
    return tube([(0, 0, 0), (curl, -0.01, n * 0.55), (0.0, -0.02, n)], [r, r * 0.7, 0.004], mat, 5)


def _legs(m, places, leg, parent="body"):
    """Leg parts at [(x, y, z, turn)] on the left, and their mirror images: leg_0l, leg_0r..."""
    for k, (x, y, z, turn) in enumerate(places):
        m.add(f"leg_{k}l", leg, (x, y, z), (0, turn, 0), parent=parent)
        m.add(f"leg_{k}r", leg.mirrored_x(), (-x, y, z), (0, -turn, 0), parent=parent)
    return len(places)


def _scuttle(n, swing=0.42, lift=0.3, bob=0.02):

    def f(t):
        out = {"body": (0, 0.03 * wave(t), 0.02 * wave(t), 0, bob * abs(wave(t)), 0)}
        for k in range(n):
            for s, sign in (("l", 1), ("r", -1)):
                ph = 0.5 * ((k + (s == "r")) % 2)
                out[f"leg_{k}{s}"] = (0, wave(t, ph) * swing * sign, max(0.0, wave(t, ph + 0.25)) * lift * sign)
        return out

    return f


def _curl(n, drop):

    def f(t):
        e = ease(t)
        out = {"body": (0.1 * e, 0.3 * e, 2.6 * e if n > 2 else 1.3 * e, 0, -drop * e + 0.15 * wave(t / 2), 0)}
        for k in range(n):
            out[f"leg_{k}l"], out[f"leg_{k}r"] = (0, 0, 1.0 * e), (0, 0, -1.0 * e)
        return out

    return f


def _dig(n, drop):

    def f(t):
        out = _scuttle(n, 0.7, 0.4)(t * 2.5)
        out["body"] = (0.25 * wave(t / 2), 0, 0.1 * wave(t * 2), 0, -drop * ease(t), 0)
        return out

    return f


def _tender(m):
    m.add(
        "body",
        join(
            _spine([(0.32, 0.08, 0.07, 0.02), (0.18, 0.18, 0.13, 0.04), (-0.08, 0.2, 0.15, 0.05),
                    (-0.22, 0.1, 0.08, 0.05)]), both(_jaw(0.18, 0.035, 0.07).transformed(translate(0.06, 0, 0.3))),
            both(ball(0.03, "sk_eye", 0.08, 0.08, 0.26, lat=3, lon=5))), (0, 0.26, 0))
    m.add(
        "sac",
        join(ball(0.2, "sk_sac", 0, 0, -0.12, (0.95, 0.85, 1.1), 5, 8),
             torus(0.17, 0.03, "sk_flesh", 10, 4).transformed(rot_x(math.pi / 2))), (0, 0.08, -0.22), parent="body")
    n = _legs(m, [(0.13, 0, 0.18, -0.4), (0.16, 0, 0.02, 0.0), (0.14, 0, -0.14, 0.45)],
              _claw_leg(0.26, 0.1, 0.24, 0.032))
    work = (
        6, 10, True,
        lambda t: {"body": (0.3 + 0.15 * wave(t), 0, 0, 0, -0.02, 0.05 * wave(t)), "sac": (0.1 * wave(t, 0.2), 0, 0)})
    return clips(
        m, {
            "idle": (4, 4, True, lambda t: {"sac": (0.06 * wave(t), 0, 0), "body": (0, 0, 0, 0, 0.01 * wave(t), 0)}),
            "walk": (6, 14, True, _scuttle(n)),
            "attack": (4, 12, False, lambda t: {"body": (0.3 * wave(t / 2), 0, 0, 0, 0, 0.12 * wave(t / 2))}),
            "work": work, "die": (6, 12, False, _curl(n, 0.08))
        })


def _beast(m, body, legs, leg, head, neck, height, reach=0.14, more=None, frames=6, fps=14, drop=0.1, burrow=None):
    """A skarn that bites: body, legs, and a head that lunges."""
    m.add("body", body, (0, height, 0))
    n = _legs(m, legs, leg)
    m.add("head", head, neck, parent="body")
    run = _scuttle(n)
    table = {
        "idle": (
            4, 4, True,
            lambda t: {"head": (0.06 * wave(t), 0.08 * wave(t, 0.25), 0), "body": (0, 0, 0, 0, 0.012 * wave(t), 0)}),
        "walk": (frames, fps, True, lambda t: {**run(t), "head": (0.08 * wave(t, 0.2), 0, 0)}),
        "attack": (5, 14, False, lambda t: {
            "head": (-0.5 * wave(t / 2) * (1 - t) + 0.35 * wave(t / 2) * t, 0, 0, 0, 0, reach * wave(t / 2)), "body": (
                0.06 * wave(t / 2), 0, 0, 0, 0, reach * 0.6 * wave(t / 2))
        }), "die": (7, 12, False, _curl(n, drop))
    }
    if burrow:
        table["burrow"] = (7, 10, False, _dig(n, burrow))
    table.update(more or {})
    return clips(m, table)


def _nipper(m):
    body = join(_spine([(0.2, 0.1, 0.09, 0.02), (0.0, 0.14, 0.12, 0.03), (-0.2, 0.09, 0.08, 0.02)]),
                tube([(0, 0.02, -0.18), (0, 0.06, -0.34), (0, 0.18, -0.46)], [0.05, 0.035, 0.005], "sk_shell", 5),
                *[at(shard(0.12, 0.025, "sk_bone"), 0, 0.12, z, -0.5) for z in (0.08, -0.05)])
    head = join(hull([(0.2, 0.05, 0.04, -0.02), (0.08, 0.09, 0.08, 0), (-0.04, 0.07, 0.07, 0)], "sk_shell", 6),
                both(_jaw(0.18, 0.026, 0.05).transformed(translate(0.05, -0.03, 0.12))),
                both(ball(0.022, "sk_eye", 0.06, 0.05, 0.1, lat=3, lon=5)))
    return _beast(m, body, [(0.09, 0, 0.14, -0.35), (0.1, 0, -0.12, 0.35)], _claw_leg(0.17, 0.1, 0.24, 0.028, 0.05),
                  head, (0, 0.05, 0.22), 0.24, burrow=0.42, drop=0.08)


def _spitter(m):
    body = join(
        _spine([(0.18, 0.1, 0.1, 0.04), (0.0, 0.17, 0.15, 0.04), (-0.24, 0.13, 0.12, 0.0), (-0.4, 0.04, 0.04, -0.02)]),
        ball(0.13, "sk_sac", 0, 0.14, -0.1, (1, 0.8, 1.3), 4, 8),
        *[at(shard(0.2, 0.03, "sk_bone"), x, 0.12, -0.16, -0.5, 0, -x * 4) for x in (-0.1, 0.1)])
    head = join(
        tube([(0, 0, 0), (0, 0.16, 0.06), (0, 0.24, 0.16)], [0.08, 0.065, 0.075], "sk_hide", 6),
        hull([(0.42, 0.035, 0.03, 0.24), (0.26, 0.09, 0.08, 0.25), (0.08, 0.1, 0.09, 0.26), (-0.12, 0.05, 0.04, 0.34)],
             "sk_shell", 6), both(ball(0.024, "sk_eye", 0.075, 0.3, 0.26, lat=3, lon=5)),
        ball(0.035, "sk_sac", 0, 0.23, 0.42, lat=3, lon=6))
    return _beast(m, body, [(0.12, 0, 0.12, -0.4), (0.14, 0, -0.06, 0.05), (0.11, 0, -0.22, 0.5)],
                  _claw_leg(0.24, 0.14, 0.32, 0.032), head, (0, 0.1, 0.12), 0.33, 0.06, drop=0.1)


def _brute(m):
    plates = [
        at(hull([(0.2, 0.3 - k * 0.03, 0.06, 0), (-0.18, 0.36 - k * 0.04, 0.1, 0.03)], "sk_shell", 8), 0,
           0.34 - k * 0.05, 0.2 - k * 0.3, -0.15) for k in range(3)
    ]
    body = join(
        _spine([(0.42, 0.2, 0.2, 0.05), (0.14, 0.36, 0.32, 0.06), (-0.3, 0.33, 0.28, 0.02), (-0.62, 0.14, 0.14, -0.02)],
               10), *plates, *[
                   at(shard(0.24, 0.05, "sk_bone"), x, 0.34, z, -0.6, 0, -x * 3)
                   for x, z in ((0.14, 0.05), (-0.14, 0.05), (0.12, -0.28), (-0.12, -0.28))
               ])
    head = join(
        hull([(0.32, 0.12, 0.09, -0.06), (0.12, 0.2, 0.17, 0.0), (-0.08, 0.18, 0.16, 0.02)], "sk_shell", 8),
        both(tube([(0.14, -0.06, 0.18), (0.26, -0.1, 0.42), (0.12, 0.02, 0.62)], [0.06, 0.045, 0.006], "sk_bone", 6)),
        both(ball(0.03, "sk_eye", 0.14, 0.09, 0.22, lat=3, lon=5)), bx(0.18, 0.05, 0.2, "team_hide", 0, 0.16, 0.06),
        both(_jaw(0.2, 0.04).transformed(translate(0.08, -0.1, 0.26))))
    leg = join(tube([(0, 0, 0), (0.16, -0.05, 0.02), (0.15, -0.34, 0.08)], [0.13, 0.11, 0.075], "sk_hide", 6),
               bx(0.2, 0.08, 0.24, "sk_bone", 0.15, -0.36, 0.12, (0.7, 0.7)),
               bx(0.16, 0.14, 0.18, "sk_shell", 0.17, -0.06, 0.03, (0.8, 0.8)))
    return _beast(m, body, [(0.24, 0, 0.24, -0.1), (0.26, 0, -0.3, 0.1)], leg, head, (0, 0.08, 0.44), 0.42, 0.2,
                  frames=8, fps=10, drop=0.1)


def _lurch(m):
    body = join(
        _spine([(0.3, 0.14, 0.1, 0.04), (0.08, 0.27, 0.17, 0.05), (-0.26, 0.24, 0.16, 0.04), (-0.52, 0.08, 0.08, 0.02)],
               10), *[
                   at(shard(0.34 - abs(k) * 0.06, 0.05, "sk_bone"), k * 0.1, 0.16, -0.08 - abs(k) * 0.05, -0.4, 0,
                      -k * 0.3) for k in (-2, -1, 0, 1, 2)
               ], both(ball(0.07, "sk_sac", 0.16, 0.12, -0.28, lat=4, lon=6)))
    head = join(
        hull([(0.24, 0.05, 0.04, -0.02), (0.08, 0.13, 0.09, 0), (-0.06, 0.12, 0.09, 0)], "sk_shell", 6),
        both(ball(0.028, "sk_eye", 0.09, 0.06, 0.1, lat=3, lon=5)),
        both(tube([(0.12, -0.02, 0.05), (0.3, 0.12, 0.2), (0.26, -0.18, 0.44)], [0.045, 0.045, 0.005], "sk_bone", 5)))
    return _beast(m, body, [(0.2, 0, 0.16, -0.5), (0.23, 0, -0.04, -0.1), (0.22, 0, -0.24, 0.3), (0.14, 0, -0.4, 0.7)],
                  _claw_leg(0.34, 0.16, 0.28, 0.038), head, (0, 0.06, 0.3), 0.3, 0.1, burrow=0.62)


def _wings(m, wing_, at_=(0.1, 0.05, 0.0), parent="body"):
    m.add("wing_l", wing_, at_, parent=parent)
    m.add("wing_r", wing_.mirrored_x(), (-at_[0], at_[1], at_[2]), parent=parent)


def _membrane(span, root, tip=0.2, rise=0.0):
    pts = [(0, 0, root / 2), (span, rise, root * 0.35), (span * 0.8, rise * 0.7, -root * tip),
           (span * 0.4, rise * 0.3, -root * 0.35), (0, 0, -root / 2)]
    m = Mesh()
    for q, mat in ((0.0, "sk_membrane"), (-0.012, "sk_membrane")):
        p = [(x, y + q, z) for x, y, z in pts]
        for i in range(1, len(p) - 1):
            m.poly([p[0], p[i], p[i + 1]], mat, outward=(span / 2, rise / 2 + (-1 if q == 0 else 1), 0))
    return join(
        m,
        tube([(0, 0, root / 2), (span * 0.55, rise * 0.5 + 0.03, root * 0.5), (span, rise, root * 0.35)],
             [0.035, 0.025, 0.006], "sk_bone", 4))


def _flap(t, k=0.55, lean=0.0, bob=0.03):
    return {"wing_l": (0, 0, k * wave(t)), "wing_r": (0, 0, -k * wave(t)), "body": (lean, 0, 0, 0, -bob * wave(t), 0)}


def _drop(t):
    return {
        "body": (0.6 * t, 1.4 * t, 1.6 * t, 0, -0.4 * t * t, 0), "wing_l": (0, 0, 0.9 * t), "wing_r": (0, 0, -1.1 * t)
    }


def _wisp(m):
    m.add(
        "body",
        join(ball(0.22, "sk_sac", 0, 0, 0, (1, 0.8, 1.1), 5, 10),
             at(ball(0.25, "sk_shell", 0, 0, 0, (1, 0.6, 1.1), 3, 10, True), 0, 0.05, 0),
             bx(0.12, 0.04, 0.3, "team_hide", 0, 0.2, 0), both(ball(0.04, "sk_eye", 0.1, 0.03, 0.23, lat=3, lon=6))))
    for k in range(6):
        a = TAU * k / 6
        x, z = math.cos(a) * 0.13, math.sin(a) * 0.13
        m.add(
            f"arm_{k}",
            tube([(0, 0, 0), (x * 0.5, -0.18, z * 0.5), (x * 0.2, -0.38, z * 0.2)], [0.03, 0.022, 0.004], "sk_flesh",
                 4), (x, -0.1, z), parent="body")

    def f(k):
        return lambda t: {
            "body": (0, 0, 0, 0, 0.04 * wave(t), 0),
            **{f"arm_{i}": (k * wave(t, i / 6), 0, k * wave(t, i / 6 + 0.25)) for i in range(6)}
        }

    return clips(
        m, {
            "idle": (8, 8, True, f(0.25)), "walk": (8, 10, True, f(0.4)),
            "trick": (6, 10, False, lambda t: {"body": (-0.4 * wave(t / 2), 0, 0, 0, 0.1 * wave(t / 2), 0)}),
            "attack": (6, 10, True, f(0.6)),
            "die": (6, 12, False, lambda t: {"body": (0.8 * t, 0.5, 0.9 * t, 0, -0.35 * t * t, 0)})
        })


def _gnat(m):
    m.add(
        "body",
        join(
            _spine([(0.34, 0.05, 0.05, 0.02), (0.16, 0.11, 0.1, 0.02), (-0.1, 0.1, 0.09, 0.0),
                    (-0.3, 0.05, 0.05, -0.02)]),
            tube([(0, 0, -0.26), (0, -0.04, -0.46), (0, 0.06, -0.64)], [0.05, 0.04, 0.005], "sk_shell", 5),
            both(ball(0.035, "sk_eye", 0.07, 0.06, 0.24, lat=3, lon=6)),
            ball(0.05, "sk_sac", 0, -0.03, 0.32, lat=4, lon=6)))
    _wings(m, _membrane(0.6, 0.36, 0.5, 0.05), (0.07, 0.06, 0.04))
    return clips(
        m, {
            "idle": (6, 14, True, _flap), "walk": (6, 18, True, lambda t: _flap(t, 0.6, 0.15)),
            "attack": (4, 14, False, lambda t: {**_flap(t), "body": (0.3 * (1 - t), 0, 0, 0, 0, 0.1 * wave(t / 2))}),
            "die": (6, 12, False, _drop)
        })


def _bloat(m):
    m.add(
        "body",
        join(
            ball(0.52, "sk_membrane", 0, 0.05, -0.05, (1.0, 0.72, 1.15), 7, 12),
            at(ball(0.54, "sk_shell", 0, 0, 0, (0.9, 0.55, 1.05), 3, 12, True), 0, 0.12, -0.05),
            bx(0.16, 0.05, 0.8, "team_hide", 0, 0.42, -0.05), *[
                ball(0.11, "sk_sac",
                     math.cos(a) * 0.36, -0.2,
                     math.sin(a) * 0.4, lat=4, lon=6) for a in (0.5, 1.6, 2.6, 3.7, 4.7, 5.8)
            ], hull([(0.86, 0.06, 0.05, -0.06), (0.66, 0.15, 0.12, -0.02), (0.44, 0.2, 0.17, 0.02)], "sk_hide", 7),
            both(ball(0.035, "sk_eye", 0.13, 0.06, 0.7, lat=3, lon=5)),
            both(_jaw(0.18, 0.035).transformed(translate(0.05, -0.08, 0.8)))))
    _wings(m, _membrane(0.62, 0.7, 0.4, 0.12), (0.42, 0.16, 0.0))
    for k, z in enumerate((0.2, -0.2, -0.5)):
        m.add(f"arm_{k}",
              both(tube([(0.2, 0, 0), (0.28, -0.2, -0.05), (0.18, -0.36, -0.14)], [0.045, 0.03, 0.005], "sk_flesh", 5)),
              (0, -0.24, z), parent="body")

    def f(lean):
        return lambda t: {
            **_flap(t, 0.28, lean, 0.04), **{f"arm_{k}": (0.2 * wave(t, k * 0.2), 0, 0) for k in range(3)}
        }

    return clips(
        m, {
            "idle": (8, 8, True, f(0.0)), "walk": (8, 10, True, f(0.05)),
            "attack": (5, 12, False, lambda t: {"body": (0.12 * wave(t / 2), 0, 0, 0, 0.08 * wave(t / 2), 0)}),
            "die": (8, 10, False, lambda t: {
                "body": (0.5 * t, 0.5 * t, 0.7 * t, 0, -0.55 * t * t, 0), "wing_l": (0, 0, 0.8 * t), "wing_r": (
                    0, 0, -0.8 * t)
            })
        })


def _leviathan(m):
    ribs = [
        at(
            hull([(0.24, 0.5 - abs(k - 1) * 0.08, 0.08, 0), (-0.22, 0.6 - abs(k - 1) * 0.1, 0.14, 0.05)], "sk_shell",
                 10), 0, 0.6 - abs(k - 1.3) * 0.08, 0.5 - k * 0.42, -0.12) for k in range(4)
    ]
    body = join(
        _spine([(0.8, 0.28, 0.28, 0.1), (0.4, 0.55, 0.5, 0.12), (-0.3, 0.6, 0.52, 0.08), (-0.9, 0.36, 0.32, 0.0),
                (-1.3, 0.14, 0.14, -0.04)], 12), *ribs,
        tube([(0, 0, -1.2), (0, 0.05, -1.6), (0, 0.35, -1.95)], [0.16, 0.1, 0.01], "sk_shell", 6), *[
            at(shard(0.5 - abs(k - 1) * 0.08, 0.08, "sk_bone"), x, 0.62, 0.35 - k * 0.42, -0.6, 0, -x * 1.5)
            for k in range(4) for x in (-0.24, 0.24)
        ], both(ball(0.16, "sk_sac", 0.42, 0.24, -0.1, (0.8, 1, 1.4), 5, 8)),
        both(ball(0.12, "sk_sac", 0.36, 0.2, -0.6, (0.8, 1, 1.3), 5, 8)))
    head = join(
        hull([(0.52, 0.16, 0.12, -0.1), (0.2, 0.3, 0.26, 0.0), (-0.12, 0.28, 0.26, 0.05)], "sk_shell", 10),
        bx(0.24, 0.07, 0.34, "team_hide", 0, 0.24, 0.1), both(ball(0.045, "sk_eye", 0.21, 0.12, 0.34, lat=3, lon=6)),
        both(ball(0.03, "sk_eye", 0.25, 0.02, 0.3, lat=3, lon=6)),
        *[both(_jaw(0.3, 0.05, 0.08).transformed(translate(x, -0.12, z))) for x, z in ((0.1, 0.42), (0.18, 0.3))],
        both(at(shard(0.5, 0.07, "sk_bone"), 0.22, 0.2, 0.0, -0.9, 0, -0.5)))
    m.add("body", body, (0, 0.72, 0))
    leg = join(tube([(0, 0, 0), (0.42, 0.24, 0.02), (0.58, -0.3, 0.06)], [0.17, 0.14, 0.1], "sk_hide", 7),
               at(hull([(0.2, 0.05, 0.06, 0), (-0.2, 0.14, 0.12, 0)], "sk_shell", 6), 0.42, 0.26, 0.0),
               tube([(0.56, -0.26, 0.06), (0.62, -0.7, 0.14)], [0.1, 0.02], "sk_bone", 6))
    n = _legs(m, [(0.4, 0, 0.42, -0.35), (0.46, 0, -0.1, 0.0), (0.38, 0, -0.62, 0.4)], leg)
    m.add("head", head, (0, 0.12, 0.78), parent="body")
    scythe = join(
        tube([(0, 0, 0), (0.3, 0.3, 0.3)], [0.12, 0.1], "sk_hide", 6),
        tube([(0.3, 0.3, 0.3), (0.36, 0.2, 0.8), (0.16, -0.3, 1.15)], [0.11, 0.09, 0.008], "sk_bone", 6, flat=0.5))
    m.add("claw_l", scythe, (0.36, 0.1, 0.6), parent="body")
    m.add("claw_r", scythe.mirrored_x(), (-0.36, 0.1, 0.6), parent="body")
    run = _scuttle(n, 0.3, 0.2, 0.05)

    def strike(t):
        a, b = wave(min(1.0, t * 1.4) / 2), wave(max(0.0, t * 1.4 - 0.4) / 2)
        return {
            "claw_l": (0.8 * a - 0.5 * t * (1 - t), -0.5 * a, 0), "claw_r": (0.8 * b, 0.5 * b, 0),
            "head": (0.2 * a, 0, 0), "body": (0.06 * a, 0, 0, 0, 0, 0.1 * a)
        }

    return clips(
        m, {
            "idle": (6, 5, True, lambda t: {
                "body": (0, 0, 0, 0, 0.02 * wave(t), 0), "head": (0.05 * wave(t), 0.12 * wave(t, 0.2), 0), "claw_l": (
                    0.05 * wave(t), 0, 0), "claw_r": (0.05 * wave(t, 0.5), 0, 0)
            }), "walk": (10, 10, True, lambda t: {**run(t), "head": (0.06 * wave(t), 0, 0)}),
            "attack": (7, 14, False, strike), "die": (10, 10, False, lambda t: {
                "body": (0.15 * ease(t), 0.1 * t, 0.5 * ease(t), 0, -0.42 * ease(t), 0), "head": (0.5 * ease(
                    t), 0, 0), "claw_l": (0.6 * t, 0, 0), "claw_r": (0.7 * t, 0, 0),
                **{f"leg_{k}{s}": (0, 0, (0.6 if s == "l" else -0.6) * ease(t)) for k in range(n) for s in "lr"}
            })
        })


# --------------------------------------------------------------------------- the lattice


def _hover(parts, bob=0.04, spin=1.0):
    """Shards that go round and rise and fall: parts is [(name, turns a loop)]."""
    return lambda t: {"body": (0, 0, 0, 0, bob * wave(t), 0), **{n: (0, TAU * k * spin * t, 0) for n, k in parts}}


def _scatter(names, drop=0.4, out=0.3):

    def f(t):
        moves = {"body": (0.4 * t, 0.4 * t, 0.3 * t, 0, -drop * t * t, 0)}
        for k, n in enumerate(names):
            a = TAU * k / max(1, len(names))
            moves[n] = (1.5 * t, 0.7 * t * k, 1.1 * t, math.cos(a) * out * t, 0.15 * wave(t / 2) - drop * 0.4 * t * t,
                        math.sin(a) * out * t)
        return moves

    return f


def _halo(n, r, mesh, y=0.0):
    return join(*[at(mesh, math.cos(TAU * k / n) * r, y, math.sin(TAU * k / n) * r, 0, -TAU * k / n) for k in range(n)])


def _mote(m):
    m.add(
        "body",
        join(
            shard(0.2, 0.13, "la_pale", 6, 0.7), ball(0.09, "la_core", 0, 0.03, 0.09, lat=4, lon=6),
            both(
                blade([(0.18, 0.0), (-0.16, 0.12), (-0.08, -0.06)], 0.05,
                      "team_enamel").transformed(translate(0.16, 0.02, 0)))), (0, 0.42, 0))
    m.add("ring", _halo(3, 0.24, at(shard(0.12, 0.035, "la_facet", 4, 1.0), rz=0.3)), (0, 0, 0), parent="body")
    m.add(
        "arm",
        join(tube([(0, -0.08, 0.08), (0, -0.16, 0.22)], [0.025, 0.015], "la_rose", 5),
             ball(0.03, "la_light", 0, -0.17, 0.24, lat=3, lon=5)), parent="body")
    idle = _hover([("ring", 1 / 3)])
    return clips(
        m, {
            "idle": (6, 6, True, idle),
            "walk": (6, 10, True, lambda t: {**idle(t), "body": (0.25, 0, 0, 0, 0.02 * wave(t), 0)}),
            "attack": (4, 12, False, lambda t: {"arm": (-0.4 * wave(t / 2), 0, 0)}),
            "work": (6, 12, True, lambda t: {**idle(t * 2), "arm": (0.3 * wave(t), 0, 0), "body": (0.3, 0, 0)}),
            "die": (6, 12, False, _scatter(["ring", "arm"], 0.36))
        })


def _biped(m, h, pale="la_pale", bulk=1.0, arms=None, head=None, trim="team_enamel"):
    """A tall lattice fighter on backward-bending legs, its chest open round a core."""
    m.add("body", join(blade([(0.0, -0.1), (0.1 * bulk, 0.02), (0, 0.1), (-0.1 * bulk, 0.02)], 0.2 * bulk, "la_stone")),
          (0, h, 0))
    thigh = join(tube([(0, 0, 0), (0.03, -0.2 * h / 0.6, 0.14)], [0.06 * bulk, 0.04 * bulk], pale, 5),
                 ball(0.05 * bulk, "la_rose", 0.03, -0.2 * h / 0.6, 0.14, lat=3, lon=6))
    shin = join(
        tube([(0, 0, 0), (0, -0.22 * h / 0.6, -0.2)], [0.04 * bulk, 0.03], "la_stone", 5),
        tube([(0, -0.2 * h / 0.6, -0.2), (0, -0.4 * h / 0.6 + 0.02, -0.02), (0, -0.4 * h / 0.6, 0.1)],
             [0.045 * bulk, 0.03, 0.01], pale, 5))
    for s, x in (("l", 0.1 * bulk), ("r", -0.1 * bulk)):
        m.add(f"leg_{s}", thigh, (x, -0.02, 0), parent="body")
        m.add(f"shin_{s}", shin, (0.03 if x > 0 else -0.03, -0.2 * h / 0.6, 0.14), parent=f"leg_{s}")
    chest = join(
        ball(0.075 * bulk, "la_core", 0, 0.16, 0.06, lat=4, lon=8),
        both(
            at(blade([(0.14, -0.1), (0.08, 0.22), (-0.1, 0.24), (-0.06, -0.06)], 0.09, pale), 0.12 * bulk, 0.12, 0, 0,
               -0.35)),
        both(
            at(blade([(0.18, 0.0), (0.02, 0.12), (-0.22, 0.02), (0, -0.05)], 0.1, trim), 0.22 * bulk, 0.3, 0, 0, 0,
               -0.35)), at(blade([(0.05, -0.12), (0.0, 0.3), (-0.12, 0.0)], 0.1, "la_stone"), 0, 0.1, -0.08))
    m.add("chest", chest, (0, 0.06, 0), parent="body")
    m.add(
        "head", head or
        join(at(blade([(0.14, 0.02), (0.04, 0.12), (-0.18, 0.18),
                       (-0.08, -0.03)], 0.13, pale)), both(ball(0.018, "la_light", 0.035, 0.05, 0.09, lat=3, lon=5))),
        (0, 0.38, 0.02), parent="chest")
    for s, x in (("l", 1), ("r", -1)):
        a = arms if x > 0 else arms.mirrored_x()
        m.add(f"arm_{s}", a, (0.24 * bulk * x, 0.26, 0.0), parent="chest")


def _stalk(t, swing=0.6):
    s = wave(t)
    return {
        "body": (0.15, 0, 0, 0, 0.03 * abs(s), 0), "leg_l": (-s * swing, 0, 0), "leg_r": (s * swing, 0, 0),
        "shin_l": (max(0.0, wave(t, 0.75)) * 0.9, 0, 0), "shin_r": (max(0.0, wave(t, 0.25)) * 0.9, 0, 0),
        "arm_l": (s * 0.35, 0, 0), "arm_r": (-s * 0.35, 0, 0), "chest": (0, 0.1 * s, 0)
    }


def _slash(t):
    a, b = wave(min(1.0, t * 1.6) / 2), wave(max(0.0, t * 1.6 - 0.6) / 2)
    return {
        "arm_l": (-1.1 * a + 0.4 * t, -0.5 * a, 0), "arm_r": (-1.1 * b, 0.5 * b, 0),
        "chest": (0.12 * a, 0.35 * a - 0.35 * b, 0), "body": (0.08, 0, 0, 0, 0, 0.08 * a)
    }


def _biped_clips(m, h, attack=None, more=None):
    names = ["arm_l", "arm_r", "head", "leg_l", "leg_r"]
    return clips(
        m, {
            "idle": (6, 5, True, lambda t: {
                "chest": (0.02 * wave(t), 0, 0, 0, 0.012 * wave(t), 0), "arm_l": (0.05 * wave(t), 0, 0), "arm_r": (
                    0.05 * wave(t, 0.4), 0, 0)
            }), "walk": (8, 12, True, _stalk), "attack": attack or
            (6, 16, False, _slash), "die": (7, 12, False, _scatter(names, h - 0.12, 0.22)), **(more or {})
        })


def _sword(n=0.62, mat="la_light"):
    return join(tube([(0, 0, 0), (0.05, -0.16, 0.02), (0.02, -0.2, 0.16)], [0.04, 0.035, 0.04], "la_pale", 5),
                at(blade([(n, 0.0), (0.0, 0.06), (-0.12, 0.0), (0.0, -0.05)], 0.035, mat), 0.02, -0.2, 0.16))


def _sentinel(m):
    _biped(m, 0.62, arms=_sword(), bulk=1.15)
    return _biped_clips(m, 0.62)


def _shade(m):
    _biped(
        m, 0.6, "la_stone", 0.85,
        join(_sword(0.8), at(blade([(0.1, 0.1), (-0.3, 0.0), (-0.1, -0.2)], 0.05, "la_stone"), 0.05, -0.02, -0.05)),
        join(blade([(0.16, 0.0), (0.02, 0.12), (-0.26, 0.12), (-0.08, -0.04)], 0.12, "la_stone"),
             bx(0.1, 0.02, 0.02, "la_light", 0, 0.05, 0.12)))
    return _biped_clips(m, 0.6)


def _arcer(m):
    m.add(
        "body",
        join(
            blade([(0.34, 0.0), (0.05, 0.2), (-0.36, 0.14), (-0.12, -0.12)], 0.36, "la_pale"),
            both(
                at(blade([(0.24, 0.0), (-0.05, 0.12), (-0.4, 0.06), (0, -0.06)], 0.08, "team_enamel"), 0.2, 0.08, 0, 0,
                   0, -0.5)), ball(0.1, "la_core", 0, 0.03, 0.2, lat=5, lon=8)), (0, 0.72, 0))
    leg = join(tube([(0, 0, 0), (0.2, 0.2, 0)], [0.045, 0.04], "la_stone", 5),
               tube([(0.2, 0.2, 0), (0.42, -0.3, 0), (0.46, -0.68, 0)], [0.05, 0.035, 0.008], "la_pale", 5),
               ball(0.055, "la_rose", 0.2, 0.2, 0, lat=3, lon=6))
    _legs(m, [(0.1, 0.0, 0.14, -0.75), (0.1, 0.0, -0.16, 0.75)], leg)
    m.add(
        "gun",
        join(both(at(blade([(0.5, 0.0), (0.0, 0.05), (-0.1, 0.0), (0.0, -0.04)], 0.05, "la_stone"), 0.06)),
             ball(0.04, "la_light", 0, 0, 0.34, lat=3, lon=6)), (0, 0.16, 0.06), parent="body")
    names = ["gun", "leg_0l", "leg_0r", "leg_1l", "leg_1r"]
    return clips(
        m, {
            "idle": (6, 5, True, lambda t: {"body": (0, 0, 0, 0, 0.015 * wave(t), 0), "gun": (0, 0.1 * wave(t), 0)}),
            "walk": (8, 12, True, _scuttle(2, 0.4, 0.3, 0.03)), "attack": (
                5, 14, False, lambda t:
                {"gun": (-0.1 * (1 - t), 0, 0, 0, 0, -0.14 * max(0, 1 - 2 * t)), "body": (-0.06 * (1 - t), 0, 0)}),
            "die": (7, 12, False, _scatter(names, 0.6, 0.25))
        })


def _mirror(m):
    m.add(
        "body",
        join(
            ball(0.09, "la_core", 0, 0.26, 0, lat=5, lon=8),
            _halo(
                5, 0.13,
                at(blade([(0.07, 0.24), (0.05, -0.3), (-0.05, -0.34), (-0.07, 0.2)], 0.04, "la_pale"), ry=math.pi / 2,
                   rz=0.12)),
            at(blade([(0.1, 0.0), (0.0, 0.14), (-0.12, 0.1), (-0.04, -0.04)], 0.12, "la_pale"), 0, 0.44, 0),
            both(ball(0.016, "la_light", 0.03, 0.5, 0.07, lat=3, lon=5))), (0, 0.42, 0))
    disc = join(torus(0.3, 0.03, "la_rose", 18, 5),
                _halo(6, 0.3, at(shard(0.12, 0.03, "team_enamel", 4, 0.4), rz=-math.pi / 2)))
    m.add("disc", at(disc, rx=math.pi / 2), (0, 0.24, -0.14), parent="body")
    m.add("orbs", _halo(3, 0.34, ball(0.045, "la_light", lat=4, lon=6)), (0, 0.1, 0), parent="body")

    def f(t):
        return {"body": (0, 0, 0, 0, 0.03 * wave(t), 0), "disc": (0, 0, TAU / 6 * t), "orbs": (0, TAU / 3 * t, 0)}

    cast = (6, 10, True, lambda t: {**f(2 * t), "body": (-0.15, 0, 0, 0, 0.05, 0)})
    return clips(
        m, {
            "idle": (6, 6, True, f),
            "walk": (6, 8, True, lambda t: {**f(t), "body": (0.16, 0, 0, 0, 0.02 * wave(t), 0)}), "attack": cast,
            "trick": cast, "die": (7, 12, False, _scatter(["disc", "orbs"], 0.35))
        })


def _refractor(m):
    m.add(
        "body",
        join(
            blade([(0.4, 0.0), (0.1, 0.18), (-0.5, 0.12), (-0.2, -0.14)], 0.6, "la_pale"),
            both(
                at(blade([(0.34, 0), (0, 0.12), (-0.5, 0.04), (0, -0.06)], 0.1, "team_enamel"), 0.3, 0.1, 0, 0, 0,
                   -0.5)), cyl(0.12, 0.16, 0.12, "la_stone", 0, 0.18, -0.05)), (0, 0.86, 0))
    leg = join(tube([(0, 0, 0), (0.3, 0.26, 0)], [0.065, 0.055], "la_stone", 6),
               tube([(0.3, 0.26, 0), (0.6, -0.4, 0), (0.64, -0.84, 0)], [0.075, 0.05, 0.012], "la_pale", 6),
               ball(0.08, "la_rose", 0.3, 0.26, 0, lat=4, lon=6))
    _legs(m, [(0.16, 0, 0.2, -0.65), (0.16, 0, -0.22, 0.65)], leg)
    ring = at(join(torus(0.3, 0.045, "la_rose", 18, 5), _halo(4, 0.3, ball(0.05, "la_light", lat=3, lon=6))), 0, 0.1,
              0.1, math.pi / 2)
    m.add(
        "lens",
        join(ring, at(ball(0.2, "la_core", 0, 0, 0, (1, 0.35, 1), 5, 12), 0, 0.1, 0.1, math.pi / 2),
             at(shard(0.5, 0.05, "la_facet", 4, 0.6), 0, 0.1, 0.1, math.pi / 2)), (0, 0.3, 0), parent="body")
    names = ["lens", "leg_0l", "leg_0r", "leg_1l", "leg_1r"]
    return clips(
        m, {
            "idle": (
                6, 5, True,
                lambda t: {"lens": (0.05 * wave(t), 0.1 * wave(t, 0.3), 0), "body": (0, 0, 0, 0, 0.015 * wave(t), 0)}),
            "walk": (8, 10, True, _scuttle(2, 0.35, 0.25, 0.04)),
            "attack": (6, 12, False, lambda t: {"lens": (0, 0.3 - 0.6 * t, 0, 0, 0, -0.05 * wave(t / 2))}),
            "die": (8, 12, False, _scatter(names, 0.7, 0.35))
        })


def _anvil(m):
    m.add(
        "body",
        join(bev(0.62, 0.34, 0.86, "la_pale", 0, 0.1, 0, 0.1),
             bx(0.64, 0.1, 0.5, "team_enamel", 0, 0.28, -0.08, (0.8, 0.8)),
             bx(0.4, 0.2, 0.2, "la_stone", 0, 0.06, 0.42, (0.8, 0.6)), ball(0.09, "la_core", 0, 0.08, 0.5, lat=4,
                                                                            lon=8),
             both(bev(0.2, 0.3, 0.6, "la_stone", 0.36, 0.06, -0.05, 0.05)),
             *[ball(0.04, "la_light", x, 0.36, -0.3, lat=3, lon=6) for x in (-0.15, 0, 0.15)]), (0, 0.6, 0))
    leg = join(bev(0.2, 0.24, 0.24, "la_pale", 0.1, 0, 0, 0.04),
               tube([(0.14, -0.05, 0), (0.2, -0.32, 0)], [0.09, 0.07], "la_stone", 6),
               bev(0.26, 0.26, 0.28, "la_pale", 0.2, -0.45, 0.02, 0.05), bx(0.2, 0.04, 0.3, "la_rose", 0.2, -0.57,
                                                                            0.04))
    _legs(m, [(0.34, -0.02, 0.32, -0.1), (0.34, -0.02, -0.34, 0.1)], leg)
    gun = join(bev(0.16, 0.18, 0.4, "la_stone", 0, 0, 0, 0.04), cyl(0.055, 0.045, 0.5, "la_rose", 0, 0, 0.4, "z", 8),
               ball(0.05, "la_light", 0, 0, 0.64, lat=3, lon=6))
    m.add("gun_l", gun, (0.42, 0.34, 0.05), parent="body")
    m.add("gun_r", gun, (-0.42, 0.34, 0.05), parent="body")
    names = ["gun_l", "gun_r", "leg_0l", "leg_0r", "leg_1l", "leg_1r"]
    return clips(
        m, {
            "idle": (4, 3, True, lambda t: {"body": (0, 0, 0, 0, 0.012 * wave(t), 0)}),
            "walk": (8, 9, True, _scuttle(2, 0.3, 0.14, 0.03)), "attack": (5, 14, False, lambda t: {
                "gun_l": (0, 0, 0, 0, 0, -0.16 * max(0, 1 - 2 * t)), "gun_r": (0, 0, 0, 0, 0, -0.16 * max(
                    0, 1 - 3 * abs(t - 0.4)))
            }), "die": (8, 12, False, _scatter(names, 0.42, 0.3))
        })


def _eye(m):
    m.add("body", join(ball(0.13, "la_stone", lat=6, lon=10), ball(0.07, "la_light", 0, 0, 0.09, lat=4, lon=8)))
    m.add(
        "ring",
        at(
            join(torus(0.22, 0.02, "la_rose", 16, 4),
                 _halo(4, 0.22, at(shard(0.1, 0.03, "team_enamel", 4, 0.5), rz=-math.pi / 2))), rx=0.3), parent="body")
    f = (6, 6, True, lambda t: {"ring": (0, TAU / 4 * t, 0), "body": (0, 0, 0, 0, 0.03 * wave(t), 0)})
    return clips(m, {"idle": f, "walk": f, "die": (6, 12, False, _scatter(["ring"], 0.3))})


def _shard(m):
    side = blade([(0.7, 0.0), (0.0, 0.07), (-0.42, 0.1), (-0.2, -0.05)], 0.12, "la_pale")
    m.add(
        "body",
        join(blade([(0.5, 0.0), (0.0, 0.1), (-0.3, 0.06), (-0.1, -0.08)], 0.16, "la_stone"),
             ball(0.08, "la_core", 0, 0.04, -0.05, lat=4, lon=8)))
    m.add(
        "wing_l",
        join(
            at(side, 0.2, 0, 0, 0, -0.14, -0.4),
            at(blade([(0.3, 0), (-0.05, 0.06), (-0.4, 0.05), (-0.1, -0.03)], 0.06, "team_enamel"), 0.34, 0.03, -0.14, 0,
               -0.3, -0.7)), parent="body")
    m.add("wing_r", m.parts["wing_l"].mesh.mirrored_x(), parent="body")
    m.add("jet", join(both(ball(0.05, "la_light", 0.2, 0, -0.4, (1, 1, 2.2), 3, 6))), parent="body")

    def f(k):
        return lambda t: {
            "wing_l": (0, 0, k * wave(t), 0.02 * wave(t), 0, 0), "wing_r": (0, 0, -k * wave(t), -0.02 * wave(t), 0, 0),
            "body": (0, 0, 0, 0, 0.02 * wave(t, 0.3), 0)
        }

    return clips(
        m, {
            "idle": (6, 6, True, f(0.08)), "walk": (6, 10, True, f(0.03)),
            "attack": (4, 14, False, lambda t: {"wing_l": (0, 0.15 * (1 - t), 0), "wing_r": (0, -0.15 * (1 - t), 0)}),
            "die": (6, 12, False, _scatter(["wing_l", "wing_r", "jet"], 0.4))
        })


def _monolith(m):
    slab = blade([(0.5, -0.5), (0.7, 0.0), (0.2, 0.42), (-0.5, 0.46), (-0.9, 0.05), (-0.5, -0.36)], 0.34, "la_pale")
    m.add(
        "body",
        join(blade([(1.1, 0.0), (0.2, 0.3), (-0.9, 0.24), (-0.5, -0.36), (0.4, -0.3)], 0.5, "la_stone"),
             ball(0.24, "la_core", 0, 0.08, 0.3, lat=6, lon=12),
             *[ball(0.06, "la_light", x, 0.1, -0.85, (1, 1, 1.8), lat=3, lon=6) for x in (-0.12, 0.12)]))
    for s, x in (("l", 1), ("r", -1)):
        w = join(
            at(slab, 0.46, 0, -0.1, 0, -0.08, -0.28),
            at(blade([(0.6, 0), (0, 0.12), (-0.8, 0.08), (0, -0.05)], 0.1, "team_enamel"), 0.62, 0.3, -0.05, 0, -0.08,
               -0.9))
        m.add(f"slab_{s}", w if x > 0 else w.mirrored_x(), parent="body")
    m.add(
        "halo",
        join(torus(1.0, 0.045, "la_rose", 28, 5),
             _halo(8, 1.0, at(shard(0.3, 0.06, "la_facet", 4, 0.5), rz=-math.pi / 2)),
             _halo(8, 1.0, ball(0.05, "la_light", lat=3, lon=6), 0.05)), (0, 0.05, 0), parent="body")

    def f(t):
        return {
            "halo": (0.05 * wave(t), TAU / 8 * t, 0), "body": (0, 0, 0, 0, 0.03 * wave(t), 0),
            "slab_l": (0, 0, 0, 0.02 * wave(t), 0, 0), "slab_r": (0, 0, 0, -0.02 * wave(t), 0, 0)
        }

    opened = (8, 10, False, lambda t: {
        **f(t * 2), "slab_l": (0, 0.1, 0, 0.18 * wave(t / 2), 0, 0), "slab_r": (0, -0.1, 0, -0.18 * wave(t / 2), 0, 0)
    })
    return clips(
        m, {
            "idle": (8, 5, True, f), "walk": (8, 6, True, f), "attack": opened, "trick": opened,
            "die": (10, 10, False, _scatter(["slab_l", "slab_r", "halo"], 0.7, 0.4))
        })


# --------------------------------------------------------------------------- together

_made = {}


def _unit(variant):
    if variant not in _made:
        s = K.UNITS[variant]
        m = model(f"warfront_{variant}", "unit", unit=variant, people=s["people"], size=s["size"],
                  flying=bool(s["air"]))
        with uv_density(0.5):
            got = globals()[f"_{variant}"](m)
        lo, hi = m.world_mesh().bounds()
        m.meta["height"] = round(hi[1], 3)
        _made[variant] = m, got
    return _made[variant]


def unit(variant="trooper", seed=0):
    """A unit of one of the three peoples, facing +z; flyers are built round their middle."""
    from .warshapes import posed
    m, got = _unit(variant)
    out = posed(got["idle"]["models"][0], {})
    out.meta = dict(m.meta)
    return out


def unit_clips(variant, seed=0):
    return {k: dict(v, models=list(v["models"])) for k, v in _unit(variant)[1].items()}


register("warfront", "unit", unit, UNITS, ("warfront", "unit"), LAYOUT, clips=unit_clips,
         doc="the thirty units of the three peoples in the real-time strategy rules, with their clips")
register("warfront", "building", B.building, BUILDINGS, ("warfront", "building"), LAYOUT, clips=B.building_clips,
         doc="their twenty-seven buildings; each has something that moves in idle and in work")
register("warfront", "site", B.site, ["compact", "skarn", "lattice"], ("warfront", "building"), LAYOUT,
         params={"size": Param(3, 2, 5, "how many cells across"), "stage": Param(0, 0, 2, "how far on it is")},
         doc="a building going up: scaffolding, a cocoon, or shards coming together")
register("warfront", "wreck", B.wreck, B.WRECKS, ("warfront", "prop"), LAYOUT,
         params={"size": Param(1.0, 0.3, 5.0, "about how many cells across")},
         doc="what's left of a machine, a creature, a construct or a base")
register("warfront", "node", B.node, B.NODES, ("warfront", "prop"), LAYOUT,
         params={"left": Param(1.0, 0.0, 1.0, "how much is left")}, doc="ore, rich ore, and a vent of gas")
register("warfront", "doodad", B.doodad, B.DOODADS, ("warfront", "prop"), LAYOUT,
         doc="a cell's worth of what's in the way, for each kind of ground")
