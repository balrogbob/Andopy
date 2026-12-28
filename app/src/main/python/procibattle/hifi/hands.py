"""Hands to look at from close by: bare ones with nails and knuckles, and gloves, with their fingers in any of SHAPES.

    a = hands.make("fist", "skin", (0.72, 0.51, 0.38))           # a right hand, as arrays(); mirror x for a left one
    a = hands.make("hold", "glove", (0.13, 0.13, 0.14))          # "suit" is thicker; "metal": a machine's
    who = people.make("human", "crew", 4, hands="fine")          # they're what people have, seen from close by

They're made as hifi.controls' hands are: +Z ahead along the fingers, +Y up over the thumb, their palm to +X, and the
middle of what they hold (a bar along Y) at (0, 0, 0). A wrist's joint is at WRIST.
"""
import functools

import numpy as np

from . import controls
from .geo import Solid, place, sides
from .sculpt import Field

SHAPES = ("rest", "open", "hold", "fist", "point")
WEARS = ("skin", "shell", "glove", "suit", "metal")
WRIST = np.array([-0.033, -0.004, -0.079])
PORES = 2.8                                               # how much finer a hand's skin is than a face's
SCALES = 14.0                                              # and a shelled one's plates, as small as scales


def joints(shape="rest", fingers=4):
    """[(a finger's joints, how thick it is)], from the forefinger down, and the thumb's joints."""
    if shape not in SHAPES:
        raise ValueError(f"no shape {shape!r} for a hand: use one of {', '.join(SHAPES)}")
    if shape == "rest":                                  # hanging loose: a little more bent, finger by finger
        rows = []
        for i in range(4):
            at, a = np.array([-0.020, 0.030 - 0.020 * i, 0.018 - 0.004 * abs(i - 1)]) - controls._BAR, 0.0
            row, long = [at], (1.0, 1.08, 1.0, 0.82)[i]
            for far, bend in ((0.043, 13 + 5 * i), (0.026, 19 + 4 * i), (0.020, 13 + 3 * i)):
                a += np.radians(bend)
                at = at + np.array([np.sin(a), 0.03 * (1.5 - i), np.cos(a)]) * far * long
                row.append(at)
            rows.append(row)
        thumb = [np.array(p) - controls._BAR for p in ((-0.004, 0.028, -0.046), (0.016, 0.046, -0.020),
                                                       (0.027, 0.054, 0.010), (0.033, 0.053, 0.032))]
    else:
        rows, thumb = controls._bones(shape)
    if fingers == 3:                                     # (wider apart, where four would be)
        rows = [[j + (0.0, y, 0.0) for j in rows[i]] for i, y in ((0, -0.004), (1, -0.010), (3, 0.008))]
    thick = [(0.0092, 0.0095, 0.0090, 0.0080)[i] for i in range(4)] if fingers == 4 else [0.0115, 0.0118, 0.0105]
    return list(zip(rows, thick)), thumb


def _field(rows, thumb, fat):
    f, wrist = Field(), WRIST
    f.cone(wrist - (0.0, 0.0, 0.035), wrist, 0.0275 * fat, 0.0262 * fat, 0, 0.01, flat=(0.80, 1.0, 1.0))
    n = len(rows)
    for i, (j, r) in enumerate(rows):                    # the palm, a ray to each finger
        a = wrist + (0.0, (0.015, 0.005, -0.005, -0.014)[i] if n == 4 else (0.013, 0.0, -0.013)[i], 0.008)
        f.cone(a, j[0] + (0.0015, 0.0, -0.002), 0.0135 * fat, r * 1.22 * fat, melt=0.014)
    f.ball((-0.031, 0.0, -0.030), np.array((0.0135, 0.034, 0.036)) * fat, melt=0.014)
    f.ball((-0.022, -0.021, -0.050), np.array((0.0125, 0.0135, 0.026)) * fat, melt=0.012)      # the heel of it
    a, b = thumb[0], thumb[1]
    f.cone(a * 0.75 + wrist * 0.25, a * 0.25 + b * 0.75, 0.0160 * fat, 0.0135 * fat, melt=0.014)        # its thumb's
    for j, r in rows:
        r = r * fat
        f.ball(j[0] + (-0.0035, 0.0, -0.001), np.array((0.85, 0.95, 1.15)) * r, melt=0.007)    # a knuckle
        for q, (a, b, k) in enumerate(zip(j[:-1], j[1:], (1.03, 0.95, 0.88))):
            m = a + (b - a) * 0.5
            f.cone(a, m, r * k, r * (k - 0.07), melt=0.0045 if q == 0 else 0.0025)             # (narrow between joints)
            f.cone(m, b, r * (k - 0.07), r * (k - 0.03), melt=0.002)
        way = (j[3] - j[2]) / np.linalg.norm(j[3] - j[2])
        f.ball(j[3] - way * r * 0.55 + _palm(j) * r * 0.22, r * 0.80, melt=0.003)              # what it feels with
    for q, (a, b, k, e) in enumerate(zip(thumb[:-1], thumb[1:], (0.0142, 0.0110, 0.0108), (0.0112, 0.0104, 0.0088))):
        f.cone(a, b, k * fat, e * fat, melt=0.008 if q < 2 else 0.003)
    return f


def _palm(j):
    """Which way the soft side of a finger's end faces."""
    way = (j[3] - j[2]) / np.linalg.norm(j[3] - j[2])
    side = np.cross((0.0, 1.0, 0.0), way)
    return side / np.linalg.norm(side)


def _nail(s, f, curl, a, b, back, wide, look, claw=False):
    """A nail on the end of a finger from a to b: a sheet that lies on what's under it, and is bent as that is."""
    way = (b - a) / np.linalg.norm(b - a)
    back = back - way * (back @ way)
    back = back / np.linalg.norm(back)
    side, n, m = np.cross(back, way), 9, 9
    long = wide * 1.25
    u, v = np.meshgrid(np.linspace(-1, 1, n), np.linspace(-1, 1, m), indexing="ij")
    w = u * wide * 0.5 * np.sqrt(np.clip(1.0 - 0.30 * np.abs(v)**3, 0, 1))
    # it starts as far out as the finger goes, and is drawn in till it lies on it
    q = b + way * wide * 0.12 + (v * long * 0.5 - wide * 0.30)[..., None] * way + w[..., None] * side
    q = (q + back * wide * 0.9).reshape(-1, 3)
    for _ in range(14):
        q = q - back * np.clip(f(q), -0.002, 0.004)[:, None] * 0.8
    rim = np.maximum(np.abs(u), np.abs(v)).reshape(-1)
    q = q + back * (0.00070 * (1.0 - rim**6) - 0.00005)[:, None]
    e = 0.0008
    nor = np.stack([f(q + np.eye(3)[k] * e) - f(q - np.eye(3)[k] * e) for k in range(3)], -1)
    nor = nor / np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
    nor = nor + side * (u.reshape(-1) * 0.35)[:, None]
    nor = nor / np.linalg.norm(nor, axis=1, keepdims=True)
    i = (np.arange(n - 1)[:, None] * m + np.arange(m - 1)).reshape(-1)
    idx = np.concatenate([np.stack([i, i + m, i + 1], 1), np.stack([i + 1, i + m, i + m + 1], 1)])
    if np.cross(q[m] - q[0], q[1] - q[0]) @ back < 0:
        idx = idx[:, ::-1]
    tint = np.asarray(look[1]) * np.ones((len(q), 1))
    if not claw:                                         # paler where it ends, and where it grows
        end = np.clip((v.reshape(-1) - 0.74) * 8, 0, 1) + 0.6 * np.clip((-0.72 - v.reshape(-1)) * 5, 0, 1)
        tint = tint + (np.minimum(tint * 0.5 + 0.42, 0.95) - tint) * end[:, None] * 0.8
    q, nor = curl.bend(q, nor)
    s.add(q, nor, look, idx, tint=np.clip(tint, 0, 1))


def _bare(shape, look, fingers, fat, step, sleeve):
    rows, thumb = joints(shape, fingers)
    made, curl = _field(rows, thumb, fat), controls.Curl([j for j, _ in rows], thumb, [r * fat for _, r in rows])
    rows, thumb = [(j, r) for j, (_, r) in zip(curl.rows, rows)], curl.thumb       # (straight, to begin with)
    f = _field(rows, thumb, fat)
    m = f.mesh(step)
    p, n = m["pos"], m["nor"]
    base = np.asarray(look[1], float)
    tint = np.repeat(base[None], len(p), 0)

    def near(at, r):
        return np.exp(-((p - at)**2).sum(1) / r**2)[:, None]

    dark = float(np.clip(1.25 - base.mean() * 1.3, 0.0, 1.0))    # (a dark skin's palm is much lighter than its back)
    red = base * (1.03, 0.80, 0.76)
    palm = np.clip(n[:, 0:1] * 1.6 + 0.1, 0, 1) * np.clip((p[:, 2:3] - WRIST[2] + 0.004) / 0.02, 0, 1)
    pale = np.minimum(base * (1.0 + 0.55 * dark) + (0.05 + 0.10 * dark), 0.95) * (1.0, 0.90, 0.86)
    tint += (pale - tint) * palm * 0.6
    for i, (j, r) in enumerate([*rows, ([thumb[0], *thumb[1:]], 0.0105)]):
        r, soft = r * fat, _palm(j)
        for q in (1, 2) if i == len(rows) else (0, 1, 2):
            a = j[q]
            back = near(a - soft * r, r * 0.95)
            tint += (red * 0.93 - tint) * back * 0.55     # a knuckle, and the creases over it
            way = (j[q + 1] - j[max(0, q - 1)])
            way = way / np.linalg.norm(way)
            along = (p - a) @ way
            lines = (0.5 + 0.5 * np.cos(np.clip(along / (r * 0.24), -9.5, 9.5)))[:, None]
            tint *= 1.0 - 0.20 * back**1.5 * (1.0 - lines)
            if q:
                fold = np.exp(-(along / (r * 0.13))**2)[:, None] * near(a + soft * r, r * 1.1)
                tint *= 1.0 - 0.26 * fold
        tint += (red - tint) * near(j[3] + soft * r * 0.5, r * 1.2) * 0.45
    for a, b in (((0, 0.026, 0.004), (0, -0.026, -0.004)), ((0, 0.026, -0.008), (0, -0.016, -0.036)),
                 ((0, 0.018, -0.016), (0, 0.000, -0.064))):                    # the lines of its palm
        a, b = np.array(a, float), np.array(b, float)
        flat = p * (0.0, 1.0, 1.0)
        t = np.clip((flat - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
        q = flat - a - t[:, None] * (b - a)
        far = np.linalg.norm(q + np.array([0, 1, 0.4]) * (0.004 * np.sin(t * 3.1))[:, None], axis=1)
        tint *= 1.0 - 0.22 * (np.exp(-(far / 0.0010)**2) * np.clip(n[:, 0] * 2 - 0.4, 0, 1))[:, None]
    q, n, uv, idx, tint = sides(p, n, m["idx"], np.clip(tint, 0, 1))
    q, n = curl.bend(q, n)
    fine = PORES if look[0] == "skin" else SCALES
    s = Solid().add(q, n, look, idx, uv * fine, controls.shade(made, q, n), tint)
    claw = look[0] == "shell"
    pink = np.minimum(base * (0.82, 0.70, 0.70) + np.array((0.27, 0.22, 0.20)) * (1.0 - 0.4 * dark), 0.97)
    nail = ("shell", tuple(base * 0.35)) if claw else ("paint", tuple(pink))
    for j, r in rows:
        _nail(s, f, curl, j[2], j[3], -_palm(j), r * fat * 1.32, nail, claw)
    out = np.cross(thumb[3] - thumb[2], (1.0, 0.0, 0.0))  # (a thumb's faces up and out)
    _nail(s, f, curl, thumb[2], thumb[3], out if out[1] > 0 else -out, 0.0088 * fat * 1.45, nail, claw)
    if sleeve is not None:                               # a cuff, and as much of an arm as there is
        cuff = place(WRIST + (0.0, -0.001, -0.014), pitch=-90)
        s.lathe([(0.0275, 0.002), (0.0325, 0.0), (0.0345, 0.004), (0.0345, 0.022), (0.0330, 0.025), (0.0360, 0.060),
                 (0.0385, 0.125), (0.0350, 0.126), (0.0, 0.126)], ("cloth", tuple(sleeve)), 28, cuff,
                squash=(0.88, 1.0))
    return s.arrays()


@functools.lru_cache(64)
def make(shape="rest", wear="skin", colour=(0.85, 0.65, 0.52), fingers=4, fat=1.0, step=0.0034, sleeve=None):
    """A right hand, as arrays(). wear: one of WEARS, in a colour. fingers: 4 or 3, and a thumb. step: how fine
    (metres); sleeve: a colour, for a hand with no arm. The same arrays each time for the same words: copy what you
    change."""
    if wear not in WEARS:
        raise ValueError(f"no hand in {wear!r}: use one of {', '.join(WEARS)}")
    if shape not in SHAPES:
        raise ValueError(f"no shape {shape!r} for a hand: use one of {', '.join(SHAPES)}")
    if wear in ("skin", "shell"):
        return _bare(shape, (wear, tuple(colour)), fingers, fat, step, sleeve)
    grey = float(np.mean(colour))
    trim = tuple(min(1.0, 0.72 * grey + c) for c in ((0.17, 0.18, 0.20) if grey < 0.4 else (0.02, 0.03, 0.05)))
    return controls.hand.__wrapped__(shape, tuple(colour), trim, None, step, joints(shape),
                                     1.16 if wear == "suit" else 1.0, sleeve is not None,
                                     "metal" if wear == "metal" else "cloth")


_SLEEVES = {"brown": (0.30, 0.21, 0.13), "navy": (0.10, 0.13, 0.24), "olive": (0.24, 0.26, 0.14),
            "maroon": (0.30, 0.08, 0.09), "grey": (0.36, 0.36, 0.37), "camo": (0.24, 0.27, 0.17),
            "denim": (0.18, 0.26, 0.40), "leather": (0.33, 0.20, 0.11)}


def like(skin, sleeve="cloth_brown"):
    """make()'s wear, colour and sleeve for hands like a character's or an fps/ model's, from the names of their
    skin and sleeves: ("skin_tan", "cloth_navy")."""
    glove = {"plate": ("metal", (0.55, 0.57, 0.60)), "chainmail": ("glove", (0.24, 0.16, 0.11)),
             "tech_suit": ("glove", (0.14, 0.15, 0.17))}.get(sleeve)
    if glove:
        return dict(wear=glove[0], colour=glove[1], sleeve=glove[1])
    from ..folktex import C
    colour = tuple(round(c / 255.0, 3) for c in C.get(skin, C["skin_tan"]))
    cloth = next((c for n, c in _SLEEVES.items() if n in sleeve), (0.3, 0.3, 0.3))
    return dict(wear="skin", colour=colour, sleeve=cloth)


def on(person, side, shape="rest"):
    """A Person's hand where it is in its own place (as Person.arrays has it), with its bones and weights."""
    spec = person.palms[side]
    a = make(shape, *spec)
    k, m = person.height / 1.8, person.grip[side]
    flip = -1.0 if side == "l" else 1.0
    p, n = a["pos"] * (flip, 1.0, 1.0), a["nor"] * (flip, 1.0, 1.0)
    bar = np.array([0.012 * flip, 0.0, 0.004])           # (as Person.grasp has it)
    hand, fore = person.index["hand." + side], person.index["fore." + side]
    w = np.clip((a["pos"][:, 2] - (WRIST[2] - 0.022)) / 0.030, 0.0, 1.0)
    bones, weights = np.zeros((len(p), 4)), np.zeros((len(p), 4))
    bones[:, 0], bones[:, 1], weights[:, 0], weights[:, 1] = hand, fore, w, 1.0 - w
    out = dict(a, pos=(p + bar) * k @ m[:3, :3].T + m[:3, 3], nor=n @ m[:3, :3].T, bones=bones, weights=weights)
    # (a robe's sleeve or a cuff hides where it starts; mirrored ones are wound the other way)
    out["idx"] = a["idx"][:, ::-1] if side == "l" else a["idx"]
    return {q: np.asarray(v, np.uint32 if q == "idx" else np.float32) for q, v in out.items()}
