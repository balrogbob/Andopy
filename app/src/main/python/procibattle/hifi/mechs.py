"""Mechs in high detail: for each people of procibattle.universe a light one, a heavy one, a tank, one that builds, and
one as big as a large ship that fights in space, each in the style of their ships (hulls.STYLES). One model with bones,
moved from outside, its weapons on it as things of their own.

    from procibattle.hifi import mechs
    m = mechs.make("heavy", "league", seed=0, detail=1.0)        # kinds: mechs.KINDS; peoples: mechs.WHO
    m.arrays["pos"], m.arrays["bones"], m.arrays["weights"]      # for a renderer (hifi.geo), feet at y = 0, facing +Z
    pose = m.pose(phase, stride=1.0, twist=0.3, pitch=0.1)       # (bones, 3, 4), as hifi.people's Person has them
    m.mounts                                                     # {"shoulder.r": (bone, place)}: where weapons go
    m.at(pose, "shoulder.r")                                     # a 4x4 matrix for the weapon there, aiming along +Z
    mechs.weapon("cannon", "league")                             # a geo.Solid; its muzzle: mechs.MUZZLE["cannon"]
    m.eye, m.tub                                                 # where whoever drives it sits, and what's round them
    m.height, m.gait                                             # metres; how far one whole walk cycle takes it

phase goes from 0 to 1 over a walk cycle, on and on: it's what it has walked, over m.gait.
"""
import math

import numpy as np

from .geo import Loft, Solid, place
from .hulls import STYLES, Ship

KINDS = ("light", "heavy", "tank", "builder", "colossus")
WHO = {  # whose style each people's are in
    "league": "league", "combine": "patched", "aumbrel": "aumbrel", "grown": "grown", "cut": "cut",
    "engine": "engine", "reavers": "patched", "genome": "genome"
}
# Genome Corp's: dark plates over muscle, with what keeps them whole glowing in their chests
GENOME = dict(STYLES["aumbrel"], n=(2.7, 2.3), main=(0.115, 0.125, 0.155), second=(0.70, 0.68, 0.64),
              mark=(0.95, 0.24, 0.42), dark=(0.045, 0.045, 0.055), metal=(0.46, 0.47, 0.52), glow=(1.0, 0.28, 0.48),
              plates=1.5, high=0.7, bits=0.12, windows=False)
FIBRE = ("rubber", (0.20, 0.055, 0.075))
PAINT = {  # what's their own, where two peoples build in one style
    "combine": dict(main=(0.62, 0.50, 0.26), second=(0.26, 0.29, 0.31), mark=(0.86, 0.66, 0.12)),
    "reavers": dict(main=(0.30, 0.25, 0.22), second=(0.44, 0.13, 0.09), mark=(0.80, 0.74, 0.62), glow=(1.0, 0.35, 0.12))
}
OURS = ("light", "heavy", "colossus")  # what there is of Genome Corp's
BUILDER = dict(mark=(0.92, 0.66, 0.08))
# (metres) hip: how far out and how high; thigh, shin; foot: high, long, wide; limb: half as thick as a thigh; torso:
# wide, high, deep; arm: upper, fore; legs: "fore" (knees ahead), "back", "tracks" or "four"
# (a tank, a builder and a colossus: see _spec)
SPECS = {
    ("light", "league"): dict(hip=(0.62, 3.3), leg=(1.62, 1.62), foot=(0.42, 1.25, 0.62), limb=0.25,
                              torso=(1.9, 1.75, 1.9), arm=(1.05, 1.15), legs="fore", back="jets"),
    ("light", "combine"): dict(hip=(0.70, 3.0), leg=(1.55, 1.6), foot=(0.40, 1.3, 0.70), limb=0.24,
                               torso=(2.0, 1.6, 2.2), arm=(1.0, 1.1), legs="back", back="jets", net=True),
    ("light", "aumbrel"): dict(hip=(0.50, 3.8), leg=(1.85, 1.95), foot=(0.34, 1.15, 0.42), limb=0.20,
                               torso=(1.6, 1.9, 1.5), arm=(1.2, 1.35), legs="fore", back="wings"),
    ("light", "grown"): dict(hip=(0.62, 2.9), leg=(1.75, 1.75), foot=(0.36, 1.4, 0.70), limb=0.24,
                             torso=(1.8, 1.5, 2.6), arm=(1.2, 1.3), legs="back", back="hump"),
    ("light", "cut"): dict(hip=(0.50, 3.5), leg=(1.75, 1.85), foot=(0.40, 1.1, 0.36), limb=0.21,
                           torso=(1.6, 1.9, 1.3), arm=(1.1, 1.3), legs="fore", back="shards"),
    ("light", "engine"): dict(hip=(0.72, 3.0), leg=(1.6, 1.7), foot=(0.40, 1.2, 0.60), limb=0.23,
                              torso=(1.9, 1.3, 1.9), arm=(1.0, 1.15), legs="back", back="jets"),
    ("light", "reavers"): dict(hip=(0.66, 3.1), leg=(1.55, 1.6), foot=(0.42, 1.2, 0.66), limb=0.24,
                               torso=(1.9, 1.65, 1.8), arm=(1.1, 1.25), legs="fore", back="jets", spikes=True),
    ("heavy", "league"): dict(hip=(1.35, 4.9), leg=(2.35, 2.35), foot=(0.75, 2.5, 1.45), limb=0.56,
                              torso=(4.2, 3.3, 3.2), arm=(1.9, 2.0), legs="fore", back="stacks"),
    ("heavy", "combine"): dict(hip=(1.55, 2.7), leg=(1.0, 1.0), foot=(0.5, 1.0, 1.0), limb=0.5,
                               torso=(4.4, 3.2, 3.6), arm=(1.9, 2.0), legs="tracks", back="stacks", net=True),
    ("heavy", "aumbrel"): dict(hip=(1.15, 5.6), leg=(2.7, 2.7), foot=(0.60, 2.3, 1.0), limb=0.46,
                               torso=(3.6, 3.7, 2.8), arm=(2.2, 2.4), legs="fore", back="halo"),
    ("heavy", "grown"): dict(hip=(1.45, 4.3), leg=(2.45, 2.55), foot=(0.62, 2.7, 1.5), limb=0.56,
                             torso=(4.0, 3.1, 4.4), arm=(2.3, 2.5), legs="back", back="shell"),
    ("heavy", "cut"): dict(hip=(1.20, 5.2), leg=(2.55, 2.65), foot=(0.80, 2.7, 1.5), limb=0.70,
                           torso=(4.4, 3.7, 3.2), arm=(2.0, 2.3), legs="fore", back="shards"),
    ("heavy", "engine"): dict(hip=(1.55, 3.9), leg=(2.3, 3.1), foot=(0.55, 1.5, 1.2), limb=0.50,
                              torso=(4.6, 2.9, 4.0), arm=(1.9, 2.1), legs="four", back="stacks"),
    ("light", "genome"): dict(hip=(0.62, 3.9), leg=(1.9, 2.0), foot=(0.36, 1.35, 0.50), limb=0.27,
                              torso=(2.0, 2.0, 1.6), arm=(1.3, 1.45), legs="fore", back="vanes"),
    ("heavy", "genome"): dict(hip=(1.30, 5.8), leg=(2.8, 2.8), foot=(0.70, 2.7, 1.25), limb=0.60,
                              torso=(4.5, 3.9, 3.2), arm=(2.4, 2.6), legs="fore", back="beam"),
    ("heavy", "reavers"): dict(hip=(1.45, 4.7), leg=(2.25, 2.3), foot=(0.75, 2.4, 1.5), limb=0.58,
                               torso=(4.4, 3.2, 3.4), arm=(2.1, 2.3), legs="fore", back="stacks", spikes=True)
}
LEAST = 0.02
_made, _guns = {}, {}


def _spec(kind, who):
    if kind == "builder":
        return dict(hip=(1.5, 3.5), leg=(2.0, 2.9), foot=(0.55, 1.5, 1.3), limb=0.48, torso=(3.8, 2.8, 4.2),
                    arm=(2.4, 2.6), legs="four", back="hopper")
    if kind == "tank":
        return dict(hip=(1.10, 1.20), leg=(1.0, 1.0), foot=(0.5, 1.0, 1.0), limb=0.4, torso=(2.5, 1.15, 3.0),
                    arm=(1.0, 1.0), legs="tracks", back="", track=(1.45, 6.2, 0.80))
    if kind == "colossus":  # the heavy's cousin, drawn out: it stands on nothing
        s = dict(SPECS["heavy", who])
        if who == "genome":  # (half as tall as the others' are)
            s.update(back="clamps", big=9.0)
            return s
        w, h, d = s["torso"]
        s.update(hip=(1.15, 6.2), leg=(3.0, 3.1), foot=(0.8, 2.0, 1.05), limb=0.50,
                 torso=(w * 0.98, h * 1.12, d * 0.92),
                 arm=(2.5, 2.7), legs="back" if who == "grown" else "fore", big=22.0)
        return s
    return dict(SPECS[kind, who])


class Mech(Ship):
    """What make() gives (see the module doc). It borrows its plates and shapes from the ships'."""

    def __init__(self, kind, who, seed, detail):
        spec = _spec(kind, who)
        style = WHO[who]
        self.scale = spec.get("big", 1.0)
        self.kind, self.who, self.style, self.seed, self.detail, self.spec = kind, who, style, seed, detail, spec
        self.long, self.look = 1.0, dict(STYLES.get(style, GENOME), **PAINT.get(who, {}))
        if kind == "builder":
            self.look = dict(self.look, **BUILDER)
        if kind == "colossus" and style != "grown":
            self.look["bits"] = max(0.3, self.look["bits"])
        self.look["high"] = max(1.1, self.look["high"]) * (1.5 if kind == "colossus" else 1.0)
        self.body, self.parts, self.lofts = Solid(), {}, []
        self.engines, self.guns, self.turrets, self.docks, self.bays, self.lights = [], [], [], [], [], []
        from ..noise import rng_for
        self.rng = rng_for("hifi-mech", kind, who, seed)
        self.macro = 0.0
        self.names, self.parent, self.joints, self.solids, self.mounts, self.jets = [], [], [], [], {}, []
        self.legs_, self.wheels = [], []
        self.cell = (0.42 if kind == "light" else 0.80) * (0.75 if kind == "colossus" else 0.8 if kind == "tank"
                                                           else 1.0)
        self.round = style in ("aumbrel", "grown", "genome")

    # ------------------------------------------------------------------ gathering its parts
    def bone(self, name, at, parent=None):
        """A new part, turning about `at` (the whole's axes, as it stands with its limbs straight down)."""
        self.names.append(name)
        self.parent.append(self.names.index(parent) if parent else -1)
        self.joints.append(np.asarray(at, float))
        self.solids.append(Solid())
        self.body, self.lofts = self.solids[-1], []
        return self.body

    def down(self, rows, n=None, cell=None, at=(0.0, 0.0, 0.0), bits=0.5, **kw):
        """Plates round a limb: rows of (how far down, half width, ahead, behind[, forward by]). Less than nothing
        ahead or behind: a plate that's only on the other side of it."""
        rows = [r if r[2] >= 0 and r[3] >= 0 else (r[0], r[1], (r[2] + r[3]) / 2, (r[2] + r[3]) / 2, (r[2] - r[3]) / 2)
                for r in rows]
        m = np.array([[1.0, 0, 0, at[0]], [0, 0, -1.0, at[1]], [0, 1.0, 0, at[2]], [0, 0, 0, 1.0]])
        f = self.loft([(r[0], r[1], r[2], r[3], r[4] if len(r) > 4 else 0.0) for r in rows], m, n=n)
        self.clad(f, cell or self.cell * 0.62, bits=bits, mirror=True, **kw)
        return f

    def up(self, rows, n=None, cell=None, at=(0.0, 0.0, 0.0), bits=0.8, **kw):
        """Plates round what stands: rows of (how high, half width, ahead, behind[, forward by])."""
        m = np.array([[1.0, 0, 0, at[0]], [0, 0, 1.0, at[1]], [0, -1.0, 0, at[2]], [0, 0, 0, 1.0]])
        f = self.loft([(r[0], r[1], r[3], r[2], -(r[4] if len(r) > 4 else 0.0)) for r in rows], m, n=n)
        self.clad(f, cell or self.cell, bits=bits, mirror=True, **kw)
        return f

    def drum(self, r, wide, at=(0.0, 0.0, 0.0), look=None):
        """A joint, its axle across."""
        n = 8 if self.style == "engine" else 6 if self.style == "cut" else 28 if self.detail > 0.5 else 14
        flat = 5.0 if n < 10 else 30.0
        m = place(at, roll=90)
        if self.round:
            self.body.ball(1.0, look or self.of("metal"), at, 12, 20, (wide * 0.56, r * 1.05, r * 1.05))
            return
        h = wide / 2
        self.body.lathe([(0, -h), (r * 0.62, -h), (r * 0.70, -h * 0.93), (r * 0.92, -h * 0.93), (r, -h * 0.82),
                         (r, h * 0.82), (r * 0.92, h * 0.93), (r * 0.70, h * 0.93), (r * 0.62, h), (0, h)],
                        look or self.of("dark" if self.style != "cut" else "second", "metal"), n, m, flat)
        for x in (-1, 1):
            self.body.disc(r * 0.42, self.of("mark"), (at[0] + x * h * 1.012, at[1], at[2]), (x, 0, 0), n)

    def ram(self, a, b, r):
        """A ram from a to b: a sleeve, and the bright rod out of it."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        look = self.of("second") if not self.round else self.of("dark", "shell" if self.style == "grown" else None)
        self.body.tube([a, a + (b - a) * 0.58], r, look, 10)
        self.body.tube([a + (b - a) * 0.5, b], r * 0.6, self.of("metal"), 10)
        for p, k in ((a, 1.3), (b, 1.0)):
            self.body.ball(r * k, self.of("dark", "metal"), p, 8, 10)

    def hose(self, *pts, r=0.03):
        """A hose, through points, curved."""
        p = np.asarray(pts, float)
        t = np.linspace(0, len(p) - 1, 9)
        q = np.stack([np.interp(t, np.arange(len(p)), p[:, i]) for i in range(3)], 1)
        q[1:-1] = (q[:-2] + q[1:-1] * 2 + q[2:]) / 4
        self.body.tube(q, r, ("rubber", (0.07, 0.07, 0.08)), 7)

    def lamp(self, at, r, colour=(1.0, 0.95, 0.8), way=(0, 0, 1)):
        self.body.ball(r, ("lit", colour, 3.0), at, 6, 10, (1.0, 1.0, 0.5))
        del way

    def jet(self, at, r, long, tilt=0.0):
        """A jet that pushes up: its bell looks down (tilt: aft, degrees)."""
        bone = len(self.names) - 1
        m = place(at, pitch=tilt)
        n = 6 if self.style == "cut" else 8 if self.style == "engine" else 24 if self.detail > 0.5 else 12
        flat = 5.0 if n < 10 else 30.0
        b = self.body
        b.lathe([(r * 0.97, -r * 0.1), (r * 1.15, -r * 0.1), (r * 1.15, r * 0.25), (r * 0.8, r * 0.7),
                 (r * 0.95, r), (r * 0.95, long * 0.85), (r * 0.6, long), (0, long)],
                self.of("second" if self.style != "genome" else "main"), n, m, flat)
        b.lathe([(r * 1.17, 0), (r * 1.22, r * 0.05), (r * 1.22, r * 0.2), (r * 1.17, r * 0.25)], self.of("metal"), n,
                m, flat)
        w = m[:3, :3] @ (0.0, -1.0, 0.0)
        p = (m @ (0, 0.02 * r, 0, 1.0))[:3]
        b.disc(r * 0.95, self.of("dark", "metal"), p, w, n)
        b.disc(r * 0.72, self.shine, p + w * r * 0.02, w, n)
        self.jets.append((bone, np.asarray(at, float), tuple(w), r))

    # ------------------------------------------------------------------ all of it
    def done(self):
        """Its arrays, and where its joints are."""
        self.joints = np.asarray(self.joints)
        k = self.scale
        out, n = {q: [] for q in ("pos", "nor", "uv", "col", "mat", "bones", "weights", "idx")}, 0
        for i, s in enumerate(self.solids):
            if not len(s):
                continue
            a = s.arrays()
            m = len(a["pos"])
            a["pos"] = (a["pos"] + self.joints[i]).astype(np.float32) * k
            a["uv"] = a["uv"] * (k**0.5)
            b, w = np.zeros((m, 4), np.float32), np.zeros((m, 4), np.float32)
            b[:, 0], w[:, 0] = i, 1.0
            a["bones"], a["weights"], a["idx"] = b, w, a["idx"] + n
            for q in out:
                out[q].append(a[q])
            n += m
        self.arrays = {q: np.concatenate(v).astype(np.uint32 if q == "idx" else np.float32) for q, v in out.items()}
        self.index = {q: i for i, q in enumerate(self.names)}
        # as it stands by itself: how high, and how wide
        p = self.stood()
        self.height, self.low = float(p[:, 1].max()), float(p[:, 1].min())
        self.wide = float(np.ptp(p[:, 0]))
        self.solids = []
        return self

    def stood(self, **kw):
        """Its corners, as it is in a pose."""
        m, a = self.pose(**kw), self.arrays
        b = a["bones"][:, 0].astype(int)
        return np.einsum("nij,nj->ni", m[b][:, :, :3], a["pos"]) + m[b][:, :, 3]

    # ------------------------------------------------------------------ moving
    @property
    def gait(self):
        """How far a whole cycle of its walk takes it (metres), at a full stride."""
        a, b = self.spec["leg"]
        return (a + b) * (1.05 if self.spec["legs"] != "four" else 0.8) * self.scale

    def pose(self, phase=0.0, stride=0.0, way=(0.0, 1.0), twist=0.0, pitch=0.0, crouch=0.0, air=0.0, fall=0.0,
             arms=1.0, kick=(), swing=0.0, spread=0.0, lean=(0.0, 0.0), work=0.0, ground=None, time=0.0,
             charge=0.0, lost=(), kneel=0.0):
        """Matrices (bones, 3, 4). stride: 0 (standing) to 1 or so; way: the way it walks, to its own right and ahead;
        twist: how far it's turned over its hips (left is more), pitch: how far up it aims (radians); crouch: 0 to 1;
        air: 1 with its legs hanging; fall: 1 when it's down for good; arms: 1 aiming, 0 at its sides; kick: {mount: 0
        to 1} just after a shot; swing: a blow with its left hand, 0 to 1 through it; spread: its wings; lean: ahead and
        to the right, for flying (radians); work: a builder's arms at it, 0 to 1; ground: how far the ground is under
        each foot from level, or None; charge: 1 with its great gun over its shoulder; lost: limbs that aren't there
        any more ("arm.l", "leg.r", "head", "mount.r"); kneel: 1 down on its right knee."""
        S, T = math.sin, 2 * math.pi
        k, J = self.scale, self.joints
        spec, ix = self.spec, self.index
        L1, L2 = spec["leg"]
        out = np.zeros((len(self.names), 4, 4))
        kick = dict(kick)
        legs = spec["legs"]
        walk = min(1.0, stride) * (1.0 - air)
        full = L1 + L2
        breath = 0.006 * full * S(time * 1.7) * (1 - walk) * (1 - fall)
        # the hips
        drop = full * (0.055 if legs == "fore" else 0.02) + crouch * full * 0.20 + walk * full * 0.02
        drop += kneel * full * (0.44 if legs != "four" else 0.25)
        bob = -abs(S(T * phase)) * walk * full * 0.030
        sway = S(T * phase) * walk * full * 0.028 if legs != "tracks" else 0.0
        low = 0.0
        if legs == "tracks":
            drop, bob, breath = 0.0, 0.012 * S(T * phase * 3) * walk, breath * 0.3
        if ground is not None and len(ground):
            low = min(0.0, min(ground)) if legs != "tracks" else 0.0
        hip = J[ix["pelvis"]] + (sway, low - drop + bob + breath, 0.0)
        tip_x, tip_z = 0.0, 0.0
        if fall > 0:
            e = fall * fall * (3 - 2 * fall)
            hip = hip + (0.0, -e * (hip[1] - (spec["torso"][2] * 0.32 if legs != "tracks" else hip[1])), 0.0)
            tip_x, tip_z = e * (1.25 if legs not in ("tracks", "four") else 0.16), e * 0.18
        turn = place(yaw=-0.0, pitch=math.degrees(tip_x + lean[0] + walk * 0.05), roll=math.degrees(tip_z + lean[1]))
        P = turn.copy()
        P[:3, 3] = hip
        out[ix["pelvis"]] = P

        def child(name, r=None, slide=None):
            i = ix[name]
            m = np.eye(4) if r is None else r.copy()
            m[:3, 3] = J[i] - J[self.parent[i]] + (0 if slide is None else np.asarray(slide))
            out[i] = out[self.parent[i]] @ m
            return out[i]

        def pit(a):  # up is more
            return place(pitch=-math.degrees(a))

        # everything over the hips
        droop = fall * 0.4
        aim = pitch * (1 - fall) - droop
        body = 0.35 if legs != "tracks" else 0.15 if self.kind != "tank" else 0.0
        t = place(yaw=math.degrees(twist * (1 - fall))) @ pit(aim * body - 0.10 * swing * (1 - swing) * 4)
        t = t @ place(roll=math.degrees(-S(T * phase) * walk * 0.03))
        child("torso", t)
        left = aim * (1 - body)
        if "barrel" in ix:
            child("barrel", pit(max(-0.14, min(0.6, left))), (0, 0, -0.30 * kick.get("turret", 0.0)))
        if "head" in ix:
            child("head", pit(left * 0.7) @ place(yaw=8.0 * S(time * 0.6) * (1 - walk) * (1 - fall)))
        if "beam" in ix:
            child("beam", pit((left - 1.75) * charge + 1.75))
        for side in ("l", "r"):
            if "mount." + side in ix:
                back = kick.get("shoulder." + side, 0.0)
                child("mount." + side, pit(left), (0, 0, -0.35 * back * spec["limb"]))
            if "wing." + side in ix:
                e = 1 if side == "l" else -1
                child("wing." + side, place(roll=(1 - spread) * -62.0 * e, yaw=(1 - spread) * 24.0 * e))
        swingy = S(T * phase) * walk * 0.30
        for side, e in (("l", 1), ("r", -1)):
            if "arm." + side not in ix:
                continue
            up, fore, out_, yaw = -0.10, 0.45, 0.10, 0.0
            up += swingy * e
            ready = arms if side == "r" or legs != "four" else arms * 0.4
            gun = side == "r" or "hand.l" in self.mounts
            back = kick.get("hand." + side if self.kind != "light" else "arm.r", 0.0) if gun else 0.0
            up = up + (0.35 + 0.05 * back - up) * ready * (1.0 if gun else 0.25)
            fore = fore + (math.pi / 2 - 0.35 + left - fore) * ready * (1.0 if gun else 0.45)
            if self.kind == "builder" and work > 0:
                w = S(time * 1.3 + e) * 0.2
                up, fore, out_ = up + (0.9 + w - up) * work, fore + (0.5 - w - fore) * work, 0.05 - 0.25 * work * e * e
            if side == "l" and 0 < swing < 1:  # back, then through
                q = swing / 0.35 if swing < 0.35 else 1 - (swing - 0.35) / 0.65
                hit = max(0.0, min(1.0, (swing - 0.25) / 0.25)) * (1 if swing < 0.6 else (1 - swing) / 0.4)
                up, fore, yaw = up - 0.6 * q * (1 - hit) + 1.35 * hit, 1.3 * q * (1 - hit) + 0.35 * hit, -0.5 * hit
            up, fore = up * (1 - fall) + 0.5 * fall, fore * (1 - fall) + 0.3 * fall
            out_ += 0.5 * fall
            slide = (0.0, 0.0, -0.22 * back)
            child("arm." + side, place(yaw=math.degrees(yaw)) @ place(roll=math.degrees(out_ * e)) @ pit(up), slide)
            child("fore." + side, pit(fore))
            if "hand." + side in ix:
                child("hand." + side, pit(0.0 if side == "r" else -0.15 + 0.4 * swing))
        # and under them
        if legs == "tracks":
            for i, r in self.wheels:
                a = phase * self.gait / k / r
                out[i] = out[self.parent[i]] @ _put(place(pitch=math.degrees(a)), J[i] - J[self.parent[i]])
        half = 0.62 if legs != "four" else 0.70
        long = self.gait / k * half * min(1.0, stride) if stride else 0.0
        for q, (names, off, wide, ahead, back) in enumerate(self.legs_):
            p = (phase + off) % 1.0
            if p < half:
                u, h = 0.5 - p / half, 0.0
            else:
                v = (p - half) / (1 - half)
                u, h = -0.5 + v * v * (3 - 2 * v), S(math.pi * v)
            fx = way[0] * u * long * walk
            fz = way[1] * u * long * walk
            foot = np.array([wide + fx, spec["foot"][0], ahead + fz])
            foot[1] += h * walk * full * 0.16
            if ground is not None and q < len(ground):
                foot[1] += ground[q] * (1 - air)
            i = [ix[n] for n in names]
            s = 1 if wide > 0 else -1
            if kneel > 0 and legs != "four":
                foot += (0.0, 0.0, 0.0) if s > 0 else (0.0, full * 0.05 * kneel, 0.0)
                foot[2] += full * kneel * (0.26 if s > 0 else -0.52)
            if air > 0:  # they hang
                free = P[:3, :3] @ np.array([wide * 0.9, -full * (0.86 if s > 0 else 0.78) - 0.0,
                                             (-0.22 if s > 0 else 0.12) * full + ahead * 0.8]) + P[:3, 3]
                foot = foot + (free - foot) * air
            if fall > 0:
                down = np.array([wide * 1.3, spec["foot"][0] + 0.05 * full, ahead - full * (0.85 if s > 0 else 0.7)])
                if legs == "four":
                    down = np.array([wide * 1.6, spec["foot"][0], ahead * 1.5])
                foot = foot + (down - foot) * fall
            start = out[self.parent[i[0]]] @ np.r_[J[i[0]] - J[self.parent[i[0]]], 1.0]
            bend = np.array([0.0 if legs != "four" else s * 1.0, 0.35 if legs == "four" else 0.0,
                             -1.0 if back else 1.0 if legs != "four" else 0.0])
            a, b, end = _two(start[:3], foot, L1, L2, bend, s if legs == "four" else 0)
            out[i[0]], out[i[1]] = a, b
            m = place(pitch=math.degrees(-0.45 * h * walk * (1 if not back else -0.4) + 0.5 * air + 0.9 * fall *
                                         (legs != "four") + 0.95 * kneel * (s < 0 and legs != "four")))
            if legs == "four":
                m = np.eye(4)
            m[:3, 3] = end
            out[i[2]] = m
        for part in lost:  # (drawn as nothing at all, where it was joined on)
            for i, n in enumerate(self.names):
                up = i
                while up >= 0 and self.names[up] != part.replace("leg.", "thigh."):
                    up = self.parent[up]
                if up >= 0:
                    out[i][:3, :3], out[i][:3, 3] = 0.0, out[up][:3, 3]
        # from each bone's own axes to the whole's
        m = out[:, :3].copy()
        m[:, :, 3] -= np.einsum("nij,nj->ni", m[:, :, :3], J)
        m[:, :, 3] *= k
        return m

    def at(self, pose, mount):
        """A 4x4 matrix for what's on a mount."""
        bone, p = self.mounts[mount]
        i, m = self.index[bone], np.eye(4)
        m[:3, :3] = pose[i][:, :3]
        m[:3, 3] = (pose[i][:, :3] @ (self.joints[i] + p)) * self.scale + pose[i][:, 3]
        if bone.startswith("fore") or bone.startswith("hand"):  # (it points down along an arm)
            m[:3, :3] = m[:3, :3] @ np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]])
        return m

    def spot(self, pose, bone, p):
        """Where a place on a bone (the bone's own axes) is, in a pose."""
        i = self.index[bone]
        return (pose[i][:, :3] @ (self.joints[i] + np.asarray(p, float))) * self.scale + pose[i][:, 3]

    def cab(self, pose):
        """A 4x4 matrix for `tub`: life-size, whatever the mech's own size."""
        return self.seat(pose) @ place(tuple(-np.asarray(self.sat)))

    def seat(self, pose):
        """A 4x4 matrix for whoever sits in it, and their eye."""
        bone, p = self.eye
        i, m = self.index[bone], np.eye(4)
        m[:3, :3] = pose[i][:, :3]
        m[:3, 3] = self.spot(pose, bone, p)
        return m


def _put(m, at):
    m = m.copy()
    m[:3, 3] = at
    return m


def _two(a, b, l1, l2, bend, out=0):
    """Two bars from a to b: (first, second, where the end is). Their own -Y runs along them. out: a leg to the side,
    which turns to face that way."""
    way = b - a
    d = float(np.linalg.norm(way))
    way = way / max(d, 1e-9)
    d = min(max(d, abs(l1 - l2) + 0.02), (l1 + l2) * 0.999)
    end = a + way * d
    side = bend - way * (bend @ way)
    side = side / max(1e-9, np.linalg.norm(side))
    x = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    knee = a + way * x + side * math.sqrt(max(0.0, l1 * l1 - x * x))
    got = []
    face = np.array([0.0, 0.0, 1.0]) if not out else np.array([float(out), 0.0, 0.0])
    for p, q in ((a, knee), (knee, end)):
        y = (p - q) / max(1e-9, np.linalg.norm(p - q))
        z = face - y * (face @ y)
        if np.linalg.norm(z) < 1e-3:
            z = np.array([0.0, 1.0, 0.0])
        z = z / np.linalg.norm(z)
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = np.cross(y, z), y, z, p
        got.append(m)
    return got[0], got[1], end


# ---------------------------------------------------------------------- its legs
def _legs(s):
    sp, t = s.spec, s.of
    hx, hy = sp["hip"]
    l1, l2 = sp["leg"]
    fh, fl, fw = sp["foot"]
    r = sp["limb"]
    if sp["legs"] == "tracks":
        return _tracks(s)
    four = sp["legs"] == "four"
    spots = [("l", hx, 0.0, 0.0), ("r", -hx, 0.0, 0.5)] if not four else [
        ("fl", hx, hx * 0.95, 0.0), ("fr", -hx, hx * 0.95, 0.5), ("bl", hx, -hx * 0.95, 0.5),
        ("br", -hx, -hx * 0.95, 0.0)]
    back = sp["legs"] == "back"
    for tag, x, z, off in spots:
        e = 1 if x > 0 else -1
        top = np.array([x, hy, z])
        names = [n + "." + tag for n in ("thigh", "shin", "foot")]
        s.bone(names[0], top, "pelvis")
        _thigh(s, l1, r, e, back)
        s.bone(names[1], top - (0, l1, 0), names[0])
        _shin(s, l2, r, e, back, four)
        s.bone(names[2], top - (0, l1 + l2, 0), names[1])
        _foot(s, fh, fl, fw, r, back, four)
        out = 0.0 if not four else l1 * 0.95
        s.legs_.append((names, off, x + e * (out + (0.06 * l1 if not four else 0)), z * (1.0 if not four else 1.25),
                        back))
    del t


def _sinew(s, l, r, n=8, start=0.0, swell=0.35):
    """Muscle down a limb: strands that swell and narrow, with light between some of them."""
    b = s.body
    k = np.linspace(0, 1, 9 if s.detail > 0.5 else 6)
    for i in range(n):
        a = 2 * math.pi * (i + 0.5) / n
        wide = r * (0.55 + swell * np.sin(k * math.pi)) * (1.0 + 0.10 * (i % 2))
        turn = a + 0.5 * (k - 0.5)
        b.tube(np.stack([np.sin(turn) * wide, -start - k * (l - start), np.cos(turn) * wide], 1),
               list(r * (0.10 + 0.20 * np.sin(np.clip(k, 0.04, 0.96) * math.pi))), FIBRE, 8)
        if i % 2 and s.detail > 0.4:
            turn = turn + math.pi / n
            b.tube(np.stack([np.sin(turn) * wide * 1.04, -start - k * (l - start), np.cos(turn) * wide * 1.04], 1),
                   r * 0.028, s.shine, 5)


def _thigh(s, l, r, e, back):
    b, t, st = s.body, s.of, s.style
    b.tube([(0, 0, 0), (0, -l, 0)], r * 0.52, t("dark", "metal"), 12)
    s.drum(r * 1.05, r * 2.3)
    if st == "genome":
        _sinew(s, l, r * 1.08)
        s.down([(-l * 0.03, r * 0.35, r * 1.0, -r * 0.5), (l * 0.20, r * 1.12, r * 1.50, -r * 0.1),
                (l * 0.62, r * 0.95, r * 1.32, -r * 0.1), (l * 0.90, r * 0.30, r * 0.95, -r * 0.55)])
        b.box((r * 0.20, l * 0.44, r * 0.9), t("second"), r * 0.08, (e * r * 1.18, -l * 0.40, 0), (1, 0.6))
    elif st == "cut":
        s.down([(l * 0.02, r * 0.55, r * 0.7, r * 0.6), (l * 0.30, r * 1.25, r * 1.5, r * 1.0),
                (l * 0.88, r * 0.55, r * 0.6, r * 0.5)])
    elif st == "grown":
        s.down([(-l * 0.02, r * 0.8, r * 0.9, r * 0.9), (l * 0.28, r * 1.35, r * 1.45, r * 1.2),
                (l * 0.7, r * 0.95, r * 0.95, r * 0.8), (l * 0.94, r * 0.6, r * 0.6, r * 0.6)])
    elif st == "aumbrel":
        s.down([(l * 0.05, r * 0.7, r * 0.8, r * 0.7), (l * 0.32, r * 1.15, r * 1.3, r * 1.0),
                (l * 0.75, r * 0.85, r * 0.9, r * 0.75), (l * 0.90, r * 0.5, r * 0.6, r * 0.5)], stripe=(0.86, 0.97))
    else:
        s.down([(l * 0.10, r * 1.00, r * 1.05, r * 0.75), (l * 0.22, r * 1.22, r * 1.35, r * 0.95),
                (l * 0.66, r * 1.10, r * 1.20, r * 0.85), (l * 0.84, r * 0.80, r * 0.85, r * 0.6)],
               stripe=(0.08, 0.2) if st == "league" else None)
        s.ram((e * r * 0.55, -l * 0.18, -r * 1.05), (e * r * 0.4, -l * 0.97, -r * 0.75), r * 0.2)
        s.ram((-e * r * 0.55, -l * 0.18, -r * 1.05), (-e * r * 0.4, -l * 0.97, -r * 0.75), r * 0.2)
        s.hose((e * r * 0.9, -l * 0.12, -r * 0.7), (e * r * 1.5, -l * 0.5, -r * 0.7),
               (e * r * 0.7, -l * 0.95, -r * 0.4),
               r=r * 0.09)
    del back


def _shin(s, l, r, e, back, four):
    b, t, st = s.body, s.of, s.style
    k = -1.0 if back else 1.0  # which way the knee looks
    b.tube([(0, 0, 0), (0, -l, 0)], r * 0.46, t("dark", "metal"), 12)
    s.drum(r * 0.92, r * 2.1)
    if st == "genome":
        _sinew(s, l, r * 0.92)
        s.down([(-l * 0.13, r * 0.15, r * 1.15, -r * 0.75), (l * 0.05, r * 0.85, r * 1.42, -r * 0.35),
                (l * 0.34, r * 1.02, r * 1.30, -r * 0.10), (l * 0.94, r * 0.42, r * 0.80, -r * 0.20)])
        s.down([(l * 0.16, r * 0.30, -r * 0.6, r * 1.0), (l * 0.32, r * 0.74, -r * 0.35, r * 1.35),
                (l * 0.66, r * 0.22, -r * 0.45, r * 0.95)], main="second", bits=0.0)
        b.tube([(0, l * 0.02, r * 1.40), (0, -l * 0.30, r * 1.36), (0, -l * 0.80, r * 0.98)], r * 0.06, s.shine, 6)
    elif st == "cut":
        s.down([(-l * 0.10, r * 0.2, r * 0.9, 0.02), (l * 0.14, r * 1.0, r * 1.35, r * 0.7),
                (l * 0.5, r * 0.85, r * 0.95, r * 0.7), (l * 0.97, r * 0.3, r * 0.3, r * 0.3)])
    elif st == "grown":
        s.down([(l * 0.02, r * 0.7, r * 0.7, r * 0.7), (l * 0.30, r * 1.05, r * 1.0, r * 1.15),
                (l * 0.7, r * 0.65, r * 0.65, r * 0.7), (l * 0.96, r * 0.5, r * 0.5, r * 0.5)])
        for i in range(3):  # spines behind
            m = place((0, -l * (0.18 + 0.2 * i), -k * r * 0.9), pitch=-k * 118)
            b.lathe([(r * 0.26, 0), (r * 0.16, r * 0.7), (0, r * (1.7 - 0.3 * i))], t("mark", "shell"), 10, m)
    elif st == "aumbrel":
        s.down([(-l * 0.06, r * 0.45, r * 0.95, r * 0.3), (l * 0.18, r * 1.0, r * 1.25, r * 0.85),
                (l * 0.55, r * 0.8, r * 0.85, r * 0.8), (l * 0.95, r * 0.42, r * 0.45, r * 0.45)])
        b.tube([(e * r * 0.9, -l * 0.25, 0), (e * r * 0.72, -l * 0.6, 0)], r * 0.10, s.shine, 8)
    else:
        w = 1.12 if not four else 0.95
        s.down([(l * 0.08, r * 0.95 * w, r * 1.15, r * 0.7), (l * 0.24, r * 1.25 * w, r * 1.45, r * 1.0),
                (l * 0.62, r * 1.18 * w, r * 1.30, r * 1.05), (l * 0.90, r * 0.85 * w, r * 0.9, r * 0.7)],
               stripe=(0.80, 0.90) if st != "patched" else None)
        # the knee's own plate
        b.box((r * 1.9, r * 1.7, r * 0.42), t("main" if st != "patched" else "second"), r * 0.12,
              (0, r * 0.12, k * r * 1.22), (0.72, 1.0), (0, -k * r * 0.16))
        b.box((r * 1.1, r * 0.34, r * 0.12), t("mark"), r * 0.04, (0, r * 0.10, k * r * 1.45))
        s.ram((0, -l * 0.12, -k * r * 1.0), (0, -l * 0.93, -k * r * 0.85), r * 0.24)
    if s.spec.get("spikes"):
        for i in range(3):
            b.lathe([(r * 0.2, 0), (0, r * 0.95)], t("metal"), 8,
                    place((e * r * 1.2, -l * (0.28 + 0.16 * i), 0), roll=-e * 90), 5.0)


def _foot(s, h, l, w, r, back, four):
    b, t, st = s.body, s.of, s.style
    s.drum(r * 0.72, r * 1.7)
    sole = ("rubber", (0.08, 0.08, 0.09))
    if st in ("grown", ) or back and st != "engine":  # claws
        for a, k in ((-24, 0.92), (0, 1.0), (24, 0.92), (180, 0.55)):
            m = place(yaw=a)
            q = [(0, -h * 0.15, 0), (0, -h * 0.42, l * 0.24 * k), (0, -h * 0.70, l * 0.44 * k),
                 (0, -h * 0.97, l * 0.62 * k)]
            q = [(m @ (*p, 1.0))[:3] for p in q]
            look = t("second") if st != "grown" else t("main")
            b.tube(q, [w * 0.22, w * 0.21, w * 0.16, w * 0.03], look, 12)
            b.ball(w * 0.21, t("metal") if st != "grown" else t("mark", "shell"), q[1], 8, 12)
        b.ball(1.0, look, (0, -h * 0.25, 0), 10, 16, (w * 0.42, h * 0.42, w * 0.46))
        if st != "grown":
            b.box((w * 1.0, h * 0.4, l * 0.42), t("main"), h * 0.08, (0, -h * 0.12, l * 0.12), (0.7, 0.7))
        return
    if st == "genome":  # two toes ahead, one behind
        for a, k in ((-13, 1.0), (13, 1.0), (180, 0.55)):
            m = place(yaw=a)
            f = [(m @ (*q, 1.0))[:3] for q in ((0, -h * 0.05, 0), (0, -h * 0.45, l * 0.26 * k),
                                               (0, -h * 0.72, l * 0.48 * k), (0, -h * 0.96, l * 0.70 * k))]
            b.tube(f, [w * 0.24, w * 0.25, w * 0.20, w * 0.04], t("main"), 14)
            b.box((w * 0.30, h * 0.18, l * 0.34 * k), t("second"), h * 0.05, (0, -h * 0.34, l * 0.33 * k), (0.7, 0.7),
                  matrix=m @ place(pitch=22))
        b.ball(1.0, t("dark", "metal"), (0, -h * 0.25, 0), 10, 16, (w * 0.42, h * 0.40, w * 0.46))
        return
    if st == "cut":
        for a, k in ((0, 1.0), (180, 0.5)):
            m = place((0, -h * 0.05, 0), yaw=a)
            b.box((w * 0.8, h * 0.9, l * 0.6 * k), t("main"), h * 0.06, (0, -h * 0.5, l * 0.28 * k), (0.35, 0.3),
                  (0, -l * 0.2 * k), m)
        return
    if four:
        n = 8 if st == "engine" else 24
        b.lathe([(0, -h), (w * 0.80, -h), (w * 0.86, -h * 0.86), (w * 0.80, -h * 0.62), (w * 0.42, -h * 0.22),
                 (w * 0.36, 0), (0, 0)], t("second"), n, None, 5.0 if n < 10 else 30.0)
        b.lathe([(w * 0.865, -h * 0.94), (w * 0.93, -h * 0.90), (w * 0.93, -h * 0.80), (w * 0.86, -h * 0.76)],
                t("mark"), n, None, 5.0 if n < 10 else 30.0)
        return
    if st == "aumbrel":
        f = Loft([(-l * 0.28, w * 0.30, h * 0.35, h * 0.30, -h * 0.68, 2.2, 5.0, 0),
                  (0.0, w * 0.50, h * 0.72, h * 0.30, -h * 0.68, 2.2, 5.0, 0),
                  (l * 0.40, w * 0.42, h * 0.34, h * 0.30, -h * 0.68, 2.2, 5.0, 0),
                  (l * 0.66, w * 0.10, h * 0.06, h * 0.28, -h * 0.68, 2.2, 5.0, 0)])
        s.lofts.append(f)
        b.merge(s.caps(f))
        s.clad(f, s.cell, bits=0.0)
        return
    b.box((w * 1.02, h * 0.28, l * 0.98), sole, h * 0.06, (0, -h * 0.86, l * 0.16))
    b.box((w, h * 0.44, l * 0.52), t("main"), h * 0.08, (0, -h * 0.52, l * 0.38), (0.82, 0.62), (0, -l * 0.07))
    b.box((w * 0.92, h * 0.40, l * 0.24), t("second"), h * 0.07, (0, -h * 0.53, -l * 0.20), (0.8, 0.7), (0, l * 0.03))
    b.box((w * 0.74, h * 0.72, l * 0.30), t("dark", "plating"), h * 0.06, (0, -h * 0.42, l * 0.06), (0.8, 0.8))
    b.boxes([(x * w * 0.3, -h * 0.70, l * 0.645) for x in (-1, 0, 1)], [(w * 0.24, h * 0.22, l * 0.05)] * 3, t("mark"),
            h * 0.03)
    for x in (-1, 1):
        s.ram((x * w * 0.3, -h * 0.05, r * 0.4), (x * w * 0.3, -h * 0.42, l * 0.36), r * 0.12)


def _tracks(s):
    """Two tracks under it in place of legs, on wheels that turn."""
    b, t = s.body, s.of
    hx, hy = s.spec["hip"]
    h, l, w = s.spec.get("track", (2.0, 6.4, s.spec["torso"][0] * 0.36))
    y = -hy
    for e in (-1, 1):
        x = e * (hx + w * 0.42)
        # the belt: links along an outline
        out = [(-l * 0.5, 0.31 * h), (-l * 0.38, 0.10), (l * 0.36, 0.10), (l * 0.5, 0.36 * h), (l * 0.42, h * 0.86),
               (-l * 0.42, h * 0.80)]
        pts = np.array(out + out[:1], float)
        far = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        n = int(far[-1] / (0.30 if s.detail > 0.6 else 0.6))
        at, size, frames = [], [], []
        for i in range(n):
            q = (i + 0.5) / n * far[-1]
            j = min(len(far) - 2, int(np.searchsorted(far, q, "right") - 1))
            d = (pts[j + 1] - pts[j]) / (far[j + 1] - far[j])
            p = pts[j] + d * (q - far[j])
            z = np.array([0.0, d[1], d[0]])
            up = np.array([0.0, -d[0], d[1]]) * -1.0
            frames.append(np.stack([np.cross(up, z), up, z], 1))
            at.append((x, y + p[1], p[0])), size.append((w, 0.16, far[-1] / n * 0.86))
        b.boxes(at, size, t("dark", "tread"), 0.03, frames=np.array(frames))
        b.boxes([np.asarray(a) - f[:, 1] * 0.12 for a, f in zip(at, frames)],
                [(w * 0.88, 0.09, q[2] * 0.42) for q in size], t("metal"), 0.02, frames=np.array(frames))
        # what holds the wheels, and a skirt over them
        b.box((w * 0.5, h * 0.42, l * 0.72), t("dark", "plating"), 0.05, (x, y + h * 0.48, 0))
        if s.kind == "tank":  # flat over them, with boxes on
            k = np.linspace(-0.46, 0.44, 5)
            b.boxes([(x, y + h * 0.96, l * (p + q) / 2) for p, q in zip(k, k[1:])],
                    [(w * 1.22, 0.09, l * (q - p) * 0.985) for p, q in zip(k, k[1:])], t("main"), 0.02)
            b.box((w * 1.22, 0.08, l * 0.13), t("mark"), 0.02, matrix=place((x, y + h * 0.89, l * 0.49), pitch=24))
            for i, (long, look) in enumerate(((0.9, "second"), (1.3, "main"), (0.7, "dark"))):
                b.box((w * 0.62, 0.26, long), t(look), 0.04, (x + e * w * 0.12, y + h * 0.96 + 0.17, -2.2 + i * 1.35),
                      (0.94, 0.96))
        else:
            f = Loft([(-l * 0.50, w * 0.42, 0.20, 0.06, y + h * 0.80, 4, 6, x),
                      (-l * 0.40, w * 0.62, 0.42, 0.16, y + h * 0.92, 4, 6, x),
                      (l * 0.38, w * 0.62, 0.42, 0.16, y + h * 0.98, 4, 6, x),
                      (l * 0.55, w * 0.42, 0.14, 0.10, y + h * 0.86, 4, 6, x)], True)
            s.lofts.append(f)
            b.merge(s.caps(f))
            s.clad(f, s.cell, [(0, 1, 0, 1)], False, 0.8, stripe=(0.86, 0.95))
        b.boxes([(x + e * w * 0.60, y + h * 0.70, l * (i - 2) * 0.17) for i in range(5)],
                [(0.08, 0.31 * h, l * 0.155)] * 5,
                t("main" if e > 0 else "second"), 0.02)
    for e in (-1, 1):
        for i in range(5):
            r = 0.22 * h
            x = e * (hx + w * 0.42)
            z = l * (i - 2) * 0.165
            name = f"wheel{'l' if e > 0 else 'r'}{i}"
            s.bone(name, (x + e * w * 0.12, 0.10 + r * 1.14, z), "pelvis")
            s.body.lathe([(0, -w * 0.44), (r * 0.6, -w * 0.44), (r, -w * 0.40), (r, w * 0.40), (r * 0.6, w * 0.44),
                          (r * 0.5, w * 0.38), (r * 0.2, w * 0.38), (r * 0.16, w * 0.46), (0, w * 0.46)],
                         t("second", "metal"), 20, place(roll=-90 * e))
            s.body.boxes([(e * w * 0.43, math.cos(a) * r * 0.62, math.sin(a) * r * 0.62)
                          for a in np.linspace(0, 5.236, 6)], [(0.05, 0.09, 0.09)] * 6, t("metal"), 0.01)
            s.wheels.append((s.names.index(name), r))


def _tank(s):
    """A tank's hull, its turret, and the bone its gun's on."""
    sp, t, st, c = s.spec, s.of, s.style, s.cell
    hx, hy = sp["hip"]
    w, h, d = sp["torso"]
    b = s.bone("pelvis", (0, hy, 0))
    x = hx - 0.05
    f = s.loft([(-2.9, x * 0.92, 0.34, 0.30, 0.02), (-2.3, x, 0.50, 0.55, 0.0), (1.2, x, 0.50, 0.62, 0.0),
                (2.4, x * 0.96, 0.22, 0.52, -0.05), (3.15, x * 0.84, 0.08, 0.16, -0.18)])
    s.clad(f, c, stripe=(0.80, 0.86))
    b.boxes([(e * x * 0.62, -0.02, 2.95) for e in (-1, 1)], [(0.30, 0.16, 0.12)] * 2, ("lit", (1.0, 0.95, 0.8), 1.8),
            0.03)
    b.box((x * 1.5, 0.12, 1.1), t("dark", "grille"), 0.03, (0, 0.52, -2.1))
    for e in (-1, 1):
        b.lathe([(0.11, 0), (0.13, 0.02), (0.13, 0.7), (0.09, 0.7), (0.09, 0.1), (0, 0.1)], t("metal"), 16,
                place((e * x * 0.72, 0.30, -2.75), pitch=-78))
    b.lathe([(w * 0.44, 0.40), (w * 0.44, 0.60), (w * 0.40, 0.64), (0, 0.64)], t("metal"), 44)
    # the turret
    b = s.bone("torso", (0, hy + 0.64, -0.25), "pelvis")
    p, z = w / 2, d / 2
    if st == "aumbrel" or st == "grown":
        s.up([(0.0, p * 0.82, z * 0.78, z * 0.80), (h * 0.35, p * 0.98, z * 0.98, z * 0.95),
              (h * 0.72, p * 0.70, z * 0.68, z * 0.72), (h * 0.92, p * 0.30, z * 0.30, z * 0.34)], cell=c * 0.45)
    elif st == "cut":
        s.up([(0.0, p * 0.58, z * 0.62, z * 0.70), (h * 0.34, p * 1.02, z * 1.15, z * 1.0),
              (h * 0.95, p * 0.34, z * 0.20, z * 0.46)], cell=c * 0.40)
    else:
        s.up([(0.0, p * 0.80, z * 0.84, z * 0.86), (h * 0.30, p * 0.98, z * 1.02, z * 1.0),
              (h * 0.78, p * 0.76, z * 0.62, z * 0.86), (h * 0.86, p * 0.66, z * 0.50, z * 0.76)], cell=c * 0.5)
        b.box((p * 1.3, h * 0.42, z * 0.40), t("second"), 0.05, (0, h * 0.38, -z * 1.12), (0.92, 0.86))
    b.lathe([(0.34, h * 0.70), (0.36, h * 0.98), (0.30, h * 1.04), (0, h * 1.04)], t("second"), 24,
            place((p * 0.34, 0, -z * 0.18)))
    b.boxes([(p * 0.34 + math.sin(a) * 0.35, h * 0.93, -z * 0.18 + math.cos(a) * 0.35) for a in np.arange(6) * 1.047],
            [(0.12, 0.07, 0.12)] * 6, ("glass", (0.08, 0.12, 0.16)), 0.01)
    s.lamp((-p * 0.62, h * 0.62, z * 0.72), 0.10)
    if st in ("league", "patched"):
        s.masts([(-p * 0.62, h * 0.80, -z * 0.8)], h * 1.0)
    s.mounts["roof"] = ("torso", np.array([-p * 0.40, h * 0.98, -z * 0.05]))
    s.eye = ("torso", np.array([p * 0.34, h * 1.18, -z * 0.10]))
    # and what holds the gun
    b = s.bone("barrel", (0, hy + 0.64 + h * 0.36, -0.25 + z * 0.62), "torso")
    if s.round:
        b.ball(1.0, t("second"), (0, 0, 0.1), 16, 24, (p * 0.52, h * 0.34, z * 0.42))
    else:
        b.lathe([(0, -p * 0.52), (h * 0.33, -p * 0.52), (h * 0.33, p * 0.52), (0, p * 0.52)], t("second"),
                6 if st == "cut" else 8 if st == "engine" else 24, place((0, 0, 0.12), roll=90),
                5.0 if st in ("cut", "engine") else 30.0)
    s.mounts["turret"] = ("barrel", np.array([0.0, 0.0, 0.45]))


# ---------------------------------------------------------------------- the rest of it
def _pelvis(s):
    sp, t = s.spec, s.of
    hx, hy = sp["hip"]
    r, w = sp["limb"], sp["torso"][0]
    b = s.bone("pelvis", (0, hy, 0))
    if sp["legs"] == "tracks":
        b.box((hx * 1.9, 0.9, 4.0), t("second"), 0.10, (0, -0.55, 0), (0.86, 0.86))
        b.box((hx * 1.5, 0.7, 5.2), t("dark", "plating"), 0.08, (0, -1.15, 0), (1, 0.9))
        b.boxes([(x, -0.62, 2.0) for x in (-0.9, 0.9)], [(0.34, 0.26, 0.12)] * 2, ("lit", (1.0, 0.95, 0.8), 1.6), 0.03)
        b.lathe([(w * 0.34, -0.14), (w * 0.34, 0.16), (w * 0.30, 0.22), (0, 0.22)], t("metal"), 40)
        return
    if sp["legs"] == "four":
        s.up([(-r * 1.5, hx * 0.62, hx * 0.7, hx * 0.7), (-r * 0.6, hx * 1.0, hx * 1.1, hx * 1.1),
              (r * 0.6, hx * 1.0, hx * 1.1, hx * 1.1), (r * 1.1, hx * 0.7, hx * 0.8, hx * 0.8)])
        b.lathe([(w * 0.30, r * 0.9), (w * 0.33, r * 1.0), (w * 0.33, r * 1.5), (0, r * 1.5)], t("metal"), 40)
        for x in (-1, 1):
            for z in (-1, 1):
                b.box((r * 1.5, r * 1.9, r * 1.9), t("second"), r * 0.2, (x * hx * 0.86, 0, z * hx * 0.95))
        return
    b.tube([(-hx, 0, 0), (hx, 0, 0)], r * 0.62, t("dark", "metal"), 16)
    x = max(LEAST, hx - r * 1.1)
    s.up([(-r * 1.6, x * 0.35, r * 0.7, r * 0.7), (-r * 0.7, x * 0.92, r * 1.25, r * 1.15),
          (r * 0.7, x * 1.02, r * 1.4, r * 1.3), (r * 1.5, x * 0.8, r * 1.05, r * 1.05)], bits=0.4)
    if s.style == "genome":
        for e in (-1, 1):
            m = place((e * hx * 0.98, r * 0.9, 0), roll=e * 14)
            b.ball(1.0, t("main"), (e * r * 0.5, -r * 0.9, 0), 14, 22, (r * 1.0, r * 2.1, r * 1.7), 0, 108, matrix=m)
        s.down([(-r * 0.6, x * 0.40, r * 1.9, -r * 1.0), (r * 0.6, x * 0.36, r * 1.95, -r * 1.2),
                (r * 2.4, x * 0.08, r * 1.5, -r * 1.2)], main="second", bits=0.0)
    if s.style in ("league", "patched", "engine", "aumbrel"):  # plates hung before the hips
        m = place((0, r * 0.4, r * 1.45), pitch=10)
        b.box((x * 0.95, r * 2.6, r * 0.24), t("main"), r * 0.08, (0, -r * 1.2, 0), (1.35, 1), matrix=m)
        b.box((x * 0.4, r * 0.30, r * 0.10), t("mark"), r * 0.03, (0, -r * 0.5, r * 0.15), matrix=m)
        for e in (-1, 1):
            m = place((e * hx * 1.0, r * 0.75, r * 0.2), roll=e * 9)
            b.box((r * 0.26, r * 1.9, r * 2.3), t("main" if s.style != "patched" else "second"), r * 0.08,
                  (e * r * 1.45, -r * 0.7, 0), (1, 1.12), matrix=m)
            b.tube([(e * hx * 0.8, r * 0.6, 0), (e * (hx + r * 1.3), r * 0.5, 0)], r * 0.2, t("metal"), 10)
    b.lathe([(r * 1.5, r * 1.2), (r * 1.5, r * 1.65), (r * 1.3, r * 1.8), (0, r * 1.8)], t("dark", "metal"), 28)


def _waist(s):
    """How far the torso's turn is over the hips."""
    return s.spec["limb"] * (1.8 if s.spec["legs"] != "tracks" else 0.5)


def _torso(s):
    sp, t, st = s.spec, s.of, s.style
    w, h, d = sp["torso"]
    hy = sp["hip"][1] + _waist(s)
    b = s.bone("torso", (0, hy, 0), "pelvis")
    c = s.cell
    x, z = w / 2, d / 2
    s.glass = None
    if st != "genome" and sp["legs"] != "tracks":  # what it bends on, over the hips
        r = sp["limb"]
        b.tube([(0, -r * 0.2, 0), (0, h * 0.34, 0)], min(x, z) * 0.44, t("dark", "metal"), 18)
        for i in range(3):
            b.tube([(0, r * (0.05 + 0.5 * i), 0), (0, r * (0.30 + 0.5 * i), 0)], min(x, z) * 0.50, t("second"), 18)
    if st in ("league", "patched"):
        if s.kind == "light" and sp["legs"] == "back":  # a cabin slung ahead of its hips
            f = s.loft([(-z * 0.9, x * 0.55, h * 0.30, h * 0.30, h * 0.52), (-z * 0.5, x * 0.8, h * 0.44, h * 0.42,
                                                                            h * 0.52),
                        (z * 0.35, x * 0.80, h * 0.44, h * 0.44, h * 0.50), (z * 1.0, x * 0.52, h * 0.24, h * 0.30,
                                                                            h * 0.42)])
            s.clad(f, c, stripe=(0.40, 0.47))
            s.canopy(z * 0.66, h * 0.62, x * 1.05, h * 0.36, z * 0.95, 4)
            b.ball(1.0, ("glass", (0.10, 0.14, 0.18)), (0, h * 0.42, z * 0.90), 14, 24, (x * 0.46, h * 0.25, z * 0.22))
            b.boxes([(e * x * 0.24, h * 0.42, z * 1.02) for e in (-1, 1)], [(c * 0.10, h * 0.44, c * 0.3)] * 2,
                    t("second"),
                    c * 0.03)
        else:
            s.up([(0.0, x * 0.42, z * 0.55, z * 0.55), (h * 0.22, x * 0.62, z * 0.78, z * 0.72),
                  (h * 0.55, x * 0.92, z * 1.02, z * 0.80), (h * 0.80, x * 0.96, z * 0.92, z * 0.82),
                  (h * 1.0, x * 0.66, z * 0.46, z * 0.62)], stripe=(0.72, 0.80))
            s.canopy(z * (0.62 if s.kind != "light" else 0.50), h * 0.70, x * (0.62 if s.kind != "light" else 0.95),
                     h * (0.24 if s.kind != "light" else 0.36), z * 0.95, 4)
            for e in (-1, 1):  # the chest's plates, and what cools it
                b.box((x * 0.62, h * 0.32, z * 0.30), t("main"), c * 0.12, (e * x * 0.52, h * 0.60, z * 0.92),
                      (0.92, 0.72), (0, -z * 0.12))
                b.box((x * 0.40, h * 0.16, z * 0.10), t("dark", "grille"), c * 0.04, (e * x * 0.44, h * 0.28, z * 0.76))
                b.box((x * 0.52, h * 0.045, z * 0.08), t("mark"), c * 0.02, (e * x * 0.52, h * 0.765, z * 0.92))
    elif st == "aumbrel":
        s.up([(0.0, x * 0.40, z * 0.42, z * 0.42), (h * 0.25, x * 0.46, z * 0.60, z * 0.50),
              (h * 0.62, x * 0.86, z * 1.0, z * 0.75), (h * 0.86, x * 0.74, z * 0.78, z * 0.70),
              (h * 1.02, x * 0.28, z * 0.34, z * 0.36)])
        s.canopy(z * 0.52, h * 0.66, x * 0.72, h * 0.22, z * 1.0, 2)
        b.ball(1.0, s.shine, (0, h * 0.42, z * 0.70), 10, 16, (x * 0.13, x * 0.13, x * 0.08))
        b.lathe([(x * 0.14, -0.01), (x * 0.19, 0.0), (x * 0.19, x * 0.05), (x * 0.14, x * 0.06)], t("metal"), 32,
                place((0, h * 0.42, z * 0.70), pitch=90))
    elif st == "grown":
        f = s.loft([(-z * 0.95, x * 0.45, h * 0.32, h * 0.22, h * 0.66), (-z * 0.4, x * 0.88, h * 0.52, h * 0.42,
                                                                          h * 0.62),
                    (z * 0.20, x * 0.92, h * 0.50, h * 0.44, h * 0.56), (z * 0.72, x * 0.58, h * 0.32, h * 0.32,
                                                                        h * 0.46),
                    (z * 1.02, x * 0.26, h * 0.12, h * 0.16, h * 0.38)])
        s.clad(f, c)
        for i in range(4):  # bands across its back
            u = 0.14 + 0.17 * i
            v = np.linspace(0.20, 0.80, 25)
            b.tube(f.at(np.full(25, u), v) + f.normal(np.full(25, u), v) * c * 0.05, c * 0.13, t("second"), 8)
        for e in (-1, 1):
            for i in range(3):  # eyes
                p, n = f.spot(z * (0.98 - 0.16 * i), 0.5 - e * (0.085 + 0.022 * i))
                b.ball(x * (0.095 - 0.018 * i), s.shine, p, 8, 12)
                del n
    elif st == "genome":
        _genome_chest(s, x, h, z)
    elif st == "cut":
        s.up([(0.0, x * 0.26, z * 0.40, z * 0.36), (h * 0.34, x * 0.50, z * 0.95, z * 0.62),
              (h * 0.72, x * 0.98, z * 1.0, z * 0.80), (h * 1.05, x * 0.34, z * 0.30, z * 0.44)])
        g = z * 0.86
        q = np.array([(0, h * 0.86, g * 0.86), (-x * 0.24, h * 0.62, g * 1.10), (0, h * 0.36, g * 1.18),
                      (x * 0.24, h * 0.62, g * 1.10)])
        q = q + (0, 0, z * 0.05)
        m = q.mean(0) + (0, 0, z * 0.16)
        for i in range(4):
            tri = np.array([m, q[i], q[(i + 1) % 4]])
            n = np.cross(tri[1] - tri[0], tri[2] - tri[0])
            n = n / np.linalg.norm(n)
            b.add(tri, np.repeat(n[None], 3, 0), ("lit", s.look["glow"], 0.8), [[0, 1, 2]])
    else:  # the machines': a block with a slit, and nobody in it
        s.up([(0.0, x * 0.60, z * 0.70, z * 0.70), (h * 0.20, x * 0.86, z * 0.96, z * 0.90),
              (h * 0.86, x * 0.92, z * 0.94, z * 0.92), (h * 1.0, x * 0.78, z * 0.70, z * 0.80)])
        b.box((x * 1.28, h * 0.15, z * 0.10), t("dark", "metal"), c * 0.04, (0, h * 0.62, z * 0.98))
        b.box((x * 1.10, h * 0.055, z * 0.10), s.shine, 0, (0, h * 0.62, z * 1.0))
        b.boxes([(e * x * 0.5, h * (0.26 + 0.07 * i), z * 0.97) for e in (-1, 1) for i in range(3)],
                [(x * 0.52, h * 0.035, z * 0.06)] * 6, t("dark", "grille"), c * 0.02)
    if s.style in ("league", "patched", "aumbrel") and s.kind in ("light", "heavy", "builder", "colossus"):
        eye = s.eye
    else:
        eye = (0.0, h * 0.62, z * 0.9)
        s._controls(z * 0.8, h * 0.5, x * 0.8, h * 0.3, z * 0.9)
    # (what's round whoever drives it keeps its own size)
    s.eye = ("torso", np.asarray(eye, float))
    # a collar of lamps, and a hatch behind
    if st in ("league", "patched"):
        for e in (-1, 1):
            s.lamp((e * x * 0.72, h * 0.90, z * (0.86 if sp["legs"] != "back" else 0.4)), c * 0.13)
    s.mounts["chest"] = ("torso", np.array([0.0, h * (0.30 if st not in ("cut", "grown") else 0.16), z * 0.80]))
    _back(s, x, h, z)


def _genome_chest(s, x, h, z):
    """A cage of dark plates round a heart that's all light; strands from it to everything else."""
    b, t, c = s.body, s.of, s.cell
    b.tube([(0, 0, 0), (0, h * 0.40, -z * 0.10)], x * 0.22, t("dark", "metal"), 14)
    for i in range(10):  # its waist
        a = 2 * math.pi * i / 10
        k = np.linspace(0, 1, 7)
        wide = x * (0.42 - 0.12 * np.sin(k * math.pi) + 0.10 * k)
        b.tube(np.stack([np.sin(a) * wide, h * (0.02 + 0.42 * k), np.cos(a) * wide * z / x * 1.1], 1), x * 0.085,
               FIBRE, 8)
    s.up([(h * 0.30, x * 0.40, z * 0.50, z * 0.55), (h * 0.46, x * 0.74, z * 0.62, z * 0.80),
          (h * 0.74, x * 0.98, z * 0.70, z * 0.92), (h * 0.95, x * 0.72, z * 0.42, z * 0.70),
          (h * 1.04, x * 0.30, z * 0.20, z * 0.34)])
    heart = (0, h * 0.56, z * 0.74)
    b.ball(x * 0.21, ("lit", s.look["glow"], 2.6), heart, 16, 24)
    for a in range(0, 360, 60):
        m = place(heart, roll=a + 30)
        b.tube([(m @ (0, x * 0.44, -x * 0.05, 1))[:3], (m @ (0, x * 0.34, x * 0.15, 1))[:3],
                (m @ (0, x * 0.13, x * 0.20, 1))[:3]], [x * 0.06, x * 0.05, x * 0.02], t("metal"), 8)
    b.lathe([(x * 0.27, 0), (x * 0.36, x * 0.02), (x * 0.36, x * 0.10), (x * 0.27, x * 0.12)], t("second"), 36,
            place(heart, pitch=90))
    for e in (-1, 1):  # the breast, in two plates a side, and a line of light between
        m = place((e * x * 0.58, h * 0.80, z * 0.70), yaw=e * 20, pitch=-24, roll=e * 8)
        b.box((x * 0.74, h * 0.34, z * 0.24), t("main"), c * 0.07, (0, 0, 0), (0.86, 0.6), matrix=m)
        b.box((x * 0.46, h * 0.12, z * 0.10), t("second"), c * 0.04, (e * x * 0.06, h * 0.06, z * 0.12), (0.8, 0.8),
              matrix=m)
        for i in range(3):  # ribs under it, each further in
            m = place((e * x * (0.52 - 0.05 * i), h * (0.545 - 0.085 * i), z * (0.70 - 0.05 * i)), yaw=e * 30,
                      pitch=14, roll=-e * 10)
            b.box((x * (0.50 - 0.07 * i), h * 0.055, z * 0.16), t("second" if i == 1 else "main"), c * 0.03,
                  (0, 0, 0), (0.9, 0.6), matrix=m)
        b.tube([(e * x * 0.24, h * 0.64, z * 0.98), (e * x * 0.55, h * 0.655, z * 0.97),
                (e * x * 0.88, h * 0.70, z * 0.70)],
               x * 0.018, s.shine, 6)
        b.tube([(e * x * 0.16, h * 1.00, -z * 0.1), (e * x * 0.42, h * 1.08, z * 0.05), (e * x * 0.66, h * 0.98, 0)],
               [x * 0.10, x * 0.09, x * 0.05], FIBRE, 10)
    for i in range(6):  # its spine, down its back
        y = h * (0.98 - 0.13 * i)
        b.box((x * 0.20, h * 0.10, z * 0.34), t("second"), c * 0.06, (0, y, -z * (0.80 + 0.10 * math.sin(i * 0.6))),
              (0.6, 0.6), (0, -z * 0.05))


def _vane(s, at, l, wide, roll, pitch, e):
    """A long blade with a jet's light along its edge."""
    m = place(at, roll=roll, pitch=pitch)
    s.body.lathe([(0, 0), (wide, l * 0.16), (wide * 0.72, l * 0.62), (0, l)], s.of("main"), 4, m, 5.0,
                 squash=(0.26, 1.0))
    s.body.tube([(m @ (0, l * 0.14, -wide * 0.98, 1))[:3], (m @ (0, l * 0.62, -wide * 0.72, 1))[:3],
                 (m @ (0, l * 0.98, 0, 1))[:3]], [wide * 0.09, wide * 0.07, wide * 0.02], s.shine, 6)
    del e


def _genome_back(s, x, h, z):
    b, t, c, kind = s.body, s.of, s.cell, s.spec["back"]
    r = x * (0.25 if kind == "vanes" else 0.21)
    for e in (-1, 1):
        s.jet((e * x * 0.40, h * 0.30, -z * 1.16), r, h * 0.52, -16)
        if kind != "beam":
            s.jet((e * x * 0.78, h * 0.46, -z * 0.92), r * 0.72, h * 0.42, -16)
    if kind == "vanes":
        for e in (-1, 1):
            for i, (a, k) in enumerate(((34, 1.15), (66, 1.0), (104, 0.80))):
                _vane(s, (e * x * 0.34, h * (0.86 - 0.14 * i), -z * 0.86), h * 1.05 * k, h * 0.15, -e * a, -26, e)
    if kind == "clamps":  # a cradle, that a small ship lies in
        b.box((x * 0.9, h * 0.52, z * 0.36), t("second"), c * 0.12, (0, h * 0.62, -z * 1.10), (0.8, 0.8))
        for y in (0.30, 0.92):
            b.tube([(0, h * y, -z * 1.1), (0, h * y, -z * 1.42)], x * 0.12, t("dark", "metal"), 12)
            for e in (-1, 1):
                b.tube([(0, h * y, -z * 1.40), (e * x * 0.46, h * y, -z * 1.50), (e * x * 0.62, h * y, -z * 1.95),
                        (e * x * 0.44, h * y, -z * 2.30)], [x * 0.09, x * 0.08, x * 0.065, x * 0.03], t("metal"), 10)
                b.ball(x * 0.10, t("mark"), (e * x * 0.46, h * y, -z * 1.50), 10, 14)
        s.mounts["dock"] = ("torso", np.array([0.0, h * 0.61, -z * 1.84]))
        for e in (-1, 1):
            _vane(s, (e * x * 0.62, h * 0.88, -z * 0.84), h * 0.95, h * 0.13, -e * 52, -20, e)


def _great_gun(s):
    """What it can fire once a day: longer than it's tall, stood up its back till it's wanted."""
    w, h, d = s.spec["torso"]
    top = s.spec["hip"][1] + _waist(s) + h * 0.98
    b, t = s.bone("beam", (-w * 0.20, top, -d * 0.62), "torso"), s.of
    b.ball(w * 0.10, t("metal"), (0, 0, 0), 12, 18)
    q = place((0, h * 0.10, 0), pitch=90)
    k = h * 0.075
    b.lathe([(0, -h * 0.62), (k * 1.7, -h * 0.58), (k * 2.2, -h * 0.30), (k * 2.2, h * 0.10), (k * 1.2, h * 0.24),
             (k * 1.0, h * 1.10), (k * 1.25, h * 1.16), (k * 1.25, h * 1.30), (k * 0.7, h * 1.30), (0, h * 1.22)],
            t("main"), 8, q, 5.0)
    b.lathe([(k * 0.6, 0), (0, h * 0.01)], ("lit", s.look["glow"], 2.4), 12, q @ place((0, h * 1.24, 0)))
    for i in range(7):
        b.lathe([(k * 1.05, 0), (k * 1.5, h * 0.01), (k * 1.5, h * 0.035), (k * 1.05, h * 0.045)],
                t("second" if i % 2 else "metal"), 8, q @ place((0, h * (0.30 + 0.115 * i), 0)), 5.0)
        if i < 6:
            b.lathe([(k * 1.04, h * 0.05), (k * 1.08, h * 0.06), (k * 1.08, h * 0.10), (k * 1.04, h * 0.11)], s.shine,
                    8, q @ place((0, h * (0.30 + 0.115 * i), 0)), 5.0)
    for e in (-1, 1):
        b.box((k * 0.5, k * 2.6, h * 0.55), t("second"), k * 0.14, (e * k * 2.2, h * 0.10, -h * 0.14), (1, 0.7))
        b.tube([(e * k * 1.8, h * 0.06, h * 0.02), (e * k * 1.6, h * 0.0, h * 0.55), (e * k * 1.2, h * 0.08, h * 0.86)],
               k * 0.30, FIBRE, 8)
    s.mounts["beam"] = ("beam", np.array([0.0, h * 0.10, h * 1.32]))


def _back(s, x, h, z):
    sp, t, b, c = s.spec, s.of, s.body, s.cell
    kind = sp["back"]
    small = s.kind == "light"
    if s.style == "genome":
        _genome_back(s, x, h, z)
        return
    if small or s.kind == "colossus":  # its jets
        r = x * (0.24 if small else 0.22)
        if s.style in ("league", "patched", "engine"):
            b.box((x * 1.15, h * 0.62, z * 0.55), t("second"), c * 0.12, (0, h * 0.60, -z * 0.96), (0.86, 0.8))
            for e in (-1, 1):
                s.jet((e * x * 0.44, h * 0.16, -z * 1.18), r, h * 0.72, -14)
                b.box((x * 0.34, h * 0.30, z * 0.16), t("dark", "grille"), c * 0.04,
                      (e * x * 0.30, h * 0.72, -z * 1.24))
            b.box((x * 0.2, h * 0.5, z * 0.2), t("mark"), c * 0.05, (0, h * 0.58, -z * 1.26))
        else:
            for e in (-1, 1):
                s.jet((e * x * 0.40, h * 0.20, -z * (0.86 if s.style != "grown" else 0.70)), r * 0.9, h * 0.6, -18)
    if kind == "stacks" and not small:
        b.box((x * 1.5, h * 0.60, z * 0.50), t("second"), c * 0.12, (0, h * 0.52, -z * 0.98), (0.9, 0.8))
        n = 4 if s.style == "engine" else 2
        for e in (-1, 1):
            for i in range(n // 2):
                p = (e * x * (0.50 - 0.26 * i), h * 0.62, -z * 1.16)
                b.lathe([(c * 0.26, 0), (c * 0.26, h * 0.40), (c * 0.32, h * 0.42), (c * 0.32, h * 0.52),
                         (c * 0.22, h * 0.52), (c * 0.20, h * 0.40), (0, h * 0.40)], t("metal"),
                        8 if s.style == "engine" else 20, place(p, pitch=-12), 5.0 if s.style == "engine" else 30.0)
            b.boxes([(e * x * 0.36, h * (0.34 + 0.07 * i), -z * 1.24) for i in range(5)], [(x * 0.50, h * 0.03, 0.12)] *
                    5,
                    t("dark", "metal"), 0.015)
    if kind == "halo":
        m = place((0, h * 0.92, -z * 0.78), pitch=78)
        r = x * 1.05
        b.lathe([(r * 0.94, 0), (r, -r * 0.03), (r * 1.06, 0), (r, r * 0.05), (r * 0.94, 0)], t("metal"), 64, m)
        for i in range(12):
            a = i * math.pi / 6
            b.ball(r * 0.045, s.shine, (m @ (math.cos(a) * r, r * 0.05, math.sin(a) * r, 1.0))[:3], 6, 10)
        for a in (-0.5, 0.0, 0.5):
            b.tube([(0, h * 0.62, -z * 0.66), (m @ (math.sin(a) * r * 0.96, 0, -math.cos(a) * r * 0.96, 1))[:3]],
                   c * 0.10,
                   t("second"), 10)
            b.tube([(0, h * 0.70, -z * 0.66), (m @ (math.sin(a) * r * 0.96, 0, math.cos(a) * r * 0.96, 1))[:3]],
                   c * 0.08,
                   t("second"), 10)
    if kind in ("shell", "hump"):
        big = 1.0 if kind == "shell" else 0.7
        for i in range(5):  # plates like a beetle's, and spines between
            u = i / 4
            p = (0, h * (0.98 + 0.18 * math.sin(u * 3)) * (0.92 + 0.08 * big), z * (0.35 - 1.25 * u))
            b.ball(1.0, t("second" if i % 2 else "main"), p, 12, 24,
                   (x * (0.62 - 0.10 * abs(u - 0.4)) * big, h * 0.16, z * 0.34), 0, 100)
            for e in (-1, 0, 1):
                m = place((e * x * 0.34 * big, p[1] + h * 0.10, p[2] - z * 0.06), pitch=-32, roll=-e * 24)
                b.lathe([(c * 0.16, 0), (c * 0.09, c * 0.6 * big), (0, c * (1.7 - 0.4 * abs(e)) * big)],
                        t("mark", "shell"), 10, m)
        for e in (-1, 1):
            for i in range(4):
                b.ball(c * 0.13, s.shine, (e * x * (0.93 - 0.05 * i), h * (0.66 - 0.02 * i), z * (0.1 - 0.24 * i)), 7,
                       10)
    if kind == "shards":
        for i, (a, k) in enumerate(((-62, 0.8), (-31, 1.15), (0, 1.4), (31, 1.15), (62, 0.8))):
            m = place((0, h * 0.66, -z * 0.66), roll=-a, pitch=0) @ place(pitch=-16)
            l = h * 0.75 * k
            b.lathe([(0, x * 0.12), (l * 0.10, l * 0.42), (0, l * 1.05)], t("main" if i % 2 else "second"), 4, m, 5.0,
                    squash=(1.0, 0.4))
            b.tube([(m @ (0, l * 0.3, l * 0.05, 1))[:3], (m @ (0, l * 0.85, l * 0.02, 1))[:3]], [l * 0.012, l * 0.004],
                   s.shine, 6)
    if kind == "hopper":  # what it builds with, on its back
        b.box((x * 1.7, h * 0.80, z * 0.85), t("mark"), c * 0.10, (0, h * 0.95, -z * 0.98), (1.18, 1.2))
        b.box((x * 1.72, h * 0.05, z * 0.86), ("concrete", (0.40, 0.38, 0.36)), 0.02, (0, h * 1.32, -z * 0.98),
              (1.14, 1.14))
        b.boxes([(e * x * 0.94, h * 0.95, -z * (0.72 + 0.26 * i)) for e in (-1, 1) for i in range(3)],
                [(c * 0.16, h * 0.86, c * 0.16)] * 6, t("dark", "metal"), 0.02)
        for e in (-1, 1):
            s.pod((e * x * 1.05, h * 0.32, -z * 0.7), z * 1.1, x * 0.20)
            s.lamp((e * x * 0.86, h * 1.44, -z * 0.55), c * 0.16, (1.0, 0.6, 0.1))
        s.hose((x * 0.3, h * 0.6, -z * 1.40), (x * 1.0, h * 0.4, -z * 1.3), (x * 1.0, h * 0.7, -z * 0.2), r=c * 0.11)
    if sp.get("net"):  # rolls of netting, and what's been strapped on
        for i, e in enumerate((-1, 1)):
            b.tube([(e * x * 0.16, h * 1.03, -z * 0.62 - i * 0.1 * z), (e * x * 0.95, h * 1.00, -z * 0.62)], c * 0.24,
                   ("cloth", (0.34, 0.33, 0.20)), 14)
            b.boxes([(e * x * q, h * 1.02, -z * 0.62 - i * 0.05 * z) for q in (0.35, 0.72)],
                    [(c * 0.10, c * 0.54, c * 0.54)]
                    * 2, ("cloth", (0.12, 0.10, 0.08)), 0.03)
    if sp.get("spikes"):
        for e in (-1, 1):
            for i in range(4):
                b.lathe([(c * 0.14, 0), (0, c * 0.9)], t("metal"), 8,
                        place((e * x * (0.30 + 0.17 * i), h * (1.02 - 0.05 * i), -z * 0.1), pitch=-10,
                              roll=-e * 16 * i),
                        5.0)
    if s.style in ("league", "patched") and s.detail > 0.4:
        s.masts([(-x * 0.6, h * 0.92, -z * 0.7), (x * 0.66, h * 0.90, -z * 0.62)], h * 0.42)


def _head(s):
    """A sensor's head, for those that have one."""
    w, h, d = s.spec["torso"]
    st, t, c = s.style, s.of, s.cell
    if s.kind == "light" and s.spec["legs"] == "back" or st == "grown" or s.kind == "builder":
        return
    r = w * (0.13 if s.kind != "colossus" else 0.125) * (1.25 if s.kind == "light" else 1.0)
    base = s.spec["hip"][1] + _waist(s) + h * 1.0
    b = s.bone("head", (0, base, -d * 0.02), "torso")
    b.lathe([(r * 0.6, -r * 0.5), (r * 0.6, r * 0.3), (0, r * 0.3)], t("dark", "metal"), 20)
    if st == "genome":  # a long face, a brow, and a slit of light
        b.ball(1.0, t("main"), (0, r * 1.15, -r * 0.05), 18, 28, (r * 0.78, r * 1.05, r * 1.15))
        b.ball(1.0, t("second"), (0, r * 1.35, -r * 0.10), 16, 26, (r * 0.84, r * 0.95, r * 1.15), 0, 80)
        b.box((r * 1.15, r * 0.13, r * 0.25), s.shine, r * 0.04, (0, r * 1.12, r * 0.94), (0.8, 1.0))
        b.box((r * 0.42, r * 0.80, r * 0.4), t("second"), r * 0.10, (0, r * 0.52, r * 0.86), (1.3, 0.8))
        for e in (-1, 1):
            m = place((e * r * 0.72, r * 1.25, -r * 0.1), pitch=-58, roll=-e * 20)
            b.lathe([(0, 0), (r * 0.30, r * 0.5), (0, r * (3.0 if s.kind == "light" else 2.2))], t("mark"), 4, m, 5.0,
                    squash=(0.4, 1.0))
    elif st == "aumbrel":
        b.ball(1.0, t("main"), (0, r * 1.2, 0), 18, 28, (r * 0.80, r * 1.25, r * 1.0))
        b.ball(1.0, s.shine, (0, r * 1.2, r * 0.32), 12, 20, (r * 0.58, r * 0.16, r * 0.74))
        for e in (-1, 1):
            b.tube([(e * r * 0.6, r * 1.6, -r * 0.2), (e * r * 1.0, r * 2.6, -r * 0.9),
                    (e * r * 0.7, r * 3.4, -r * 1.7)],
                   [r * 0.16, r * 0.11, r * 0.02], t("metal"), 10)
    elif st == "cut":
        b.lathe([(0, 0), (r * 1.0, r * 1.2), (0, r * 3.1)], t("main"), 6, None, 5.0)
        b.lathe([(0, r * 1.0), (r * 0.5, r * 1.35), (0, r * 1.7)], ("lit", s.look["glow"], 2.0), 6,
                place((0, 0, r * 0.62)), 5.0)
    elif st == "engine":
        b.box((r * 2.3, r * 1.0, r * 2.0), t("main"), r * 0.12, (0, r * 0.75, 0), (0.86, 0.8))
        b.box((r * 1.7, r * 0.22, r * 0.2), s.shine, 0, (0, r * 0.82, r * 0.93))
    else:
        b.box((r * 1.9, r * 1.5, r * 2.0), t("main"), r * 0.18, (0, r * 0.95, 0), (0.78, 0.8), (0, -r * 0.1))
        b.box((r * 1.5, r * 0.36, r * 0.3), ("lit", s.look["glow"], 2.2), r * 0.05, (0, r * 1.05, r * 0.88))
        b.box((r * 1.72, r * 0.2, r * 0.6), t("second"), r * 0.05, (0, r * 1.36, r * 0.82))
        b.box((r * 1.2, r * 0.5, r * 0.3), t("dark", "grille"), r * 0.05, (0, r * 0.52, r * 0.95))
        b.box((r * 0.26, r * 1.0, r * 1.4), t("mark"), r * 0.06, (0, r * 1.8, -r * 0.2), (0.6, 0.7), (0, -r * 0.3))
        b.lathe([(r * 0.3, 0), (r * 0.34, r * 0.2), (r * 0.2, r * 0.3), (0, r * 0.3)], t("metal"), 14,
                place((r * 0.95, r * 1.1, 0), roll=-90))
        b.tube([(r * 1.1, r * 1.1, 0), (r * 1.12, r * 2.8, -r * 0.2)], r * 0.05, t("metal"), 6)
    del c


def _arms(s):
    sp, t, st = s.spec, s.of, s.style
    w, h, d = sp["torso"]
    a, f = sp["arm"]
    r = sp["limb"] * (0.86 if s.kind != "light" else 0.80)
    y = sp["hip"][1] + _waist(s) + h * (0.74 if st != "grown" else 0.52)
    x = w / 2 + r * 0.85
    z = 0.0 if st != "grown" else d * 0.16
    if s.kind == "light" and sp["legs"] == "back":
        x, y = w * 0.40 + r * 0.95, y - h * 0.26
    for tag, e in (("l", 1), ("r", -1)):
        top = np.array([e * x, y, z])
        b = s.bone("arm." + tag, top, "torso")
        b.tube([(-e * r * 1.6, 0, 0), (0, 0, 0)], r * 0.62, t("dark", "metal"), 14)
        b.tube([(0, 0, 0), (0, -a, 0)], r * 0.5, t("dark", "metal"), 12)
        s.drum(r * 0.98, r * 1.9)
        _pauldron(s, r, e, h)
        _sleeve(s, a, r, e)
        s.bone("fore." + tag, top - (0, a, 0), "arm." + tag)
        _fore(s, f, r, e)
        s.bone("hand." + tag, top - (0, a + f, 0), "fore." + tag)
        if e > 0 or s.kind == "colossus" or s.kind == "builder" or st == "genome":
            _hand(s, r * (1.0 if s.kind != "builder" else 1.25), e)
        else:  # what a weapon is held by
            s.body.box((r * 1.1, r * 0.7, r * 1.1), t("dark", "metal"), r * 0.12, (0, -r * 0.2, 0))
    # shoulder mounts: on top, clear of the arms
    top = sp["hip"][1] + _waist(s) + h * (0.97 if st not in ("grown", ) else 1.02)
    if s.kind == "light":
        if sp["legs"] == "back":
            top -= h * 0.02
        s.bone("mount.r", (-w * 0.36, top, -d * 0.12), "torso")
        _stand(s, r)
        s.mounts["shoulder.r"] = ("mount.r", np.array([0.0, r * 1.15, 0.0]))
        s.mounts["arm.r"] = ("fore.r", np.array([0.0, -f * 1.02, r * 0.2]))
        if st == "genome":  # both hands free, and a mount on each shoulder
            s.mounts.pop("arm.r")
            s.bone("mount.l", (w * 0.36, top, -d * 0.12), "torso")
            _stand(s, r)
            s.mounts["shoulder.l"] = ("mount.l", np.array([0.0, r * 1.15, 0.0]))
    elif s.kind != "builder":
        for tag, e in (("l", 1), ("r", -1)) if st != "genome" or s.kind == "colossus" else ():
            s.bone("mount." + tag, (e * w * 0.42, top, -d * 0.10), "torso")
            _stand(s, r)
            s.mounts["shoulder." + tag] = ("mount." + tag, np.array([0.0, r * 1.1, 0.0]))
        s.mounts["hand.r"] = ("fore.r", np.array([0.0, -f * 1.04, r * 0.2]))
        if st == "genome" and s.kind == "heavy":
            s.mounts["hand.l"] = ("fore.l", np.array([0.0, -f * 1.04, r * 0.2]))
            s.mounts.pop("chest", None)
            _great_gun(s)
        elif s.kind == "colossus" and st != "genome":
            s.mounts["blade.l"] = ("fore.l", np.array([0.0, -f * 1.04, r * 0.2]))
    if s.kind == "light" or s.kind == "builder":
        s.mounts.pop("chest", None)


def _stand(s, r):
    """What a shoulder's weapon sits on."""
    b, t = s.body, s.of
    if s.round:
        b.ball(1.0, t("metal"), (0, r * 0.35, 0), 10, 16, (r * 0.7, r * 0.6, r * 0.8))
    else:
        b.lathe([(r * 0.95, -r * 0.25), (r * 0.95, r * 0.12), (r * 0.7, r * 0.2), (r * 0.7, r * 0.5), (0, r * 0.5)],
                t("dark", "metal"), 6 if s.style == "cut" else 24)
    b.box((r * 1.1, r * 0.4, r * 1.7), t("second"), r * 0.08, (0, r * 0.72, 0))


def _pauldron(s, r, e, h):
    b, t, st, c = s.body, s.of, s.style, s.cell
    if st == "genome":
        for i in range(3):
            m = place((e * r * (0.35 + 0.20 * i), r * (0.55 - 0.55 * i), 0), roll=-e * (12 + 16 * i))
            b.ball(1.0, t("second" if i == 1 else "main"), (0, 0, 0), 14, 24,
                   (r * (1.45 - 0.12 * i), r * 1.0, r * (1.75 - 0.2 * i)), 0, 92, matrix=m)
        b.tube([(e * r * 1.45, r * 0.35, -r * 1.0), (e * r * 1.80, r * 0.25, 0), (e * r * 1.45, r * 0.35, r * 1.0)],
               r * 0.05, s.shine, 6)
    elif st == "aumbrel":
        b.ball(1.0, t("main"), (e * r * 0.25, r * 0.10, 0), 18, 28, (r * 1.55, r * 1.55, r * 1.75), 0, 104)
        b.lathe([(r * 1.50, 0), (r * 1.60, r * 0.06), (r * 1.50, r * 0.14)], t("metal"), 36,
                place((e * r * 0.25, -r * 0.24, 0)), squash=(1.0, 1.13))
    elif st == "grown":
        for i in range(3):
            b.ball(1.0, t("main" if i % 2 else "second"), (e * r * (0.2 + 0.2 * i), r * (0.35 - 0.45 * i), 0), 12, 22,
                   (r * (1.5 - 0.1 * i), r * 1.1, r * (1.7 - 0.15 * i)), 0, 95)
        b.lathe([(r * 0.3, 0), (r * 0.18, r * 0.9), (0, r * 2.0)], t("mark", "shell"), 10,
                place((e * r * 0.9, r * 1.0, 0), roll=-e * 38))
    elif st == "cut":
        m = place((e * r * 0.35, r * 0.2, 0), roll=-e * 34)
        b.lathe([(0, -r * 1.4), (r * 1.55, r * 0.1), (0, r * 2.6)], t("main"), 4, m, 5.0, squash=(0.62, 1.15))
        b.lathe([(0, -r * 0.6), (r * 0.5, 0), (0, r * 1.2)], ("lit", s.look["glow"], 1.0), 4,
                m @ place((e * r * 0.62, r * 0.3, 0)), 5.0, squash=(0.5, 1.0))
    else:
        big = 1.35 if s.kind != "light" else 1.1
        m = place((e * r * 0.45, r * 0.55, 0), roll=-e * 10)
        b.box((r * 1.9 * big, r * 1.5 * big, r * 2.6 * big), t("main"), r * 0.22, (0, 0, 0), (0.78, 0.82),
              (-e * r * .1, 0), m)
        b.box((r * 0.26, r * 1.2 * big, r * 2.1 * big), t("second"), r * 0.08, (e * r * 0.98 * big, -r * 0.12, 0),
              (1, 0.8), (-e * r * 0.2, 0), m)
        b.box((r * 1.92 * big, r * 0.20, r * 2.62 * big), t("mark") if st != "engine" else t("dark", "metal"), r * 0.05,
              (0, -r * 0.58 * big, 0), matrix=m)
        if st == "engine":
            b.boxes([(e * r * 1.06 * big, r * 0.1, r * q) for q in (-0.7, 0.0, 0.7)], [(0.05, r * 0.5, r * 0.3)] * 3,
                    s.shine, 0, matrix=m)
        if s.spec.get("spikes"):
            for q in (-0.8, 0.0, 0.8):
                b.lathe([(r * 0.24, 0), (0, r * 1.3)], t("metal"), 8, m @ place((e * r * 0.5, r * 0.9, q * r),
                                                                                roll=-e * 32),
                        5.0)
        b.boxes([(e * r * 0.2, r * 0.76 * big, z * r) for z in (-0.7, 0.7)], [(r * 0.5, r * 0.14, r * 0.5)] * 2,
                t("dark", "grille"), r * 0.04, matrix=m)
    del h, c


def _sleeve(s, a, r, e):
    st = s.style
    if st == "genome":
        _sinew(s, a, r * 1.0, 7)
        s.down([(a * 0.42, r * 0.25, -r * 0.55, r * 1.05), (a * 0.62, r * 0.75, -r * 0.35, r * 1.25),
                (a * 1.04, r * 0.30, -r * 0.55, r * 1.05)], bits=0)
    elif st == "cut":
        s.down([(a * 0.2, r * 0.5, r * 0.6, r * 0.6), (a * 0.5, r * 0.8, r * 0.9, r * 0.9), (a * 0.9, r * 0.4, r * 0.4,
                                                                                            r * 0.4)], bits=0)
    elif s.round:
        s.down([(a * 0.1, r * 0.8, r * 0.8, r * 0.8), (a * 0.5, r * 0.92, r * 0.95, r * 0.9),
                (a * 0.92, r * 0.55, r * 0.55, r * 0.55)], bits=0)
    else:
        s.down([(a * 0.40, r * 0.86, r * 0.9, r * 0.8), (a * 0.52, r * 0.95, r * 1.0, r * 0.9),
                (a * 0.86, r * 0.8, r * 0.85, r * 0.75)], bits=0.3, main="second")
        s.ram((0, -a * 0.25, r * 0.85), (0, -a * 0.98, r * 0.75), r * 0.16)
        s.hose((e * r * 0.7, -a * 0.2, -r * 0.6), (e * r * 1.4, -a * 0.6, -r * 0.8), (e * r * 0.6, -a * 1.0, -r * 0.6),
               r=r * 0.10)


def _fore(s, f, r, e):
    b, t, st = s.body, s.of, s.style
    b.tube([(0, 0, 0), (0, -f, 0)], r * 0.46, t("dark", "metal"), 12)
    s.drum(r * 0.86, r * 1.9)
    if st == "genome":
        _sinew(s, f, r * 0.95, 7)
        s.down([(-f * 0.08, r * 0.30, -r * 0.4, r * 1.30), (f * 0.18, r * 1.06, -r * 0.05, r * 1.42),
                (f * 0.62, r * 0.98, -r * 0.05, r * 1.24), (f * 0.96, r * 0.50, -r * 0.25, r * 0.85)])
        b.box((r * 0.20, f * 0.50, r * 1.0), t("second"), r * 0.08, (e * r * 1.12, -f * 0.45, -r * 0.1), (1, 0.6))
        b.tube([(e * r * 1.24, -f * 0.24, -r * 0.1), (e * r * 1.24, -f * 0.66, -r * 0.1)], r * 0.06, s.shine, 6)
    elif st == "cut":
        s.down([(-f * 0.12, r * 0.15, r * 0.2, r * 0.9), (f * 0.25, r * 0.95, r * 1.0, r * 1.2),
                (f * 0.97, r * 0.45, r * 0.5, r * 0.5)], bits=0)
    elif st == "grown":
        s.down([(f * 0.02, r * 0.7, r * 0.7, r * 0.8), (f * 0.35, r * 1.15, r * 1.1, r * 1.3),
                (f * 0.96, r * 0.7, r * 0.7, r * 0.7)])
        for i in range(3):
            b.lathe([(r * 0.24, 0), (r * 0.14, r * 0.6), (0, r * 1.5)], t("mark", "shell"), 10,
                    place((0, -f * (0.2 + 0.2 * i), -r * 1.05), pitch=-125))
    elif st == "aumbrel":
        s.down([(f * 0.04, r * 0.6, r * 0.7, r * 0.8), (f * 0.30, r * 1.0, r * 1.05, r * 1.1),
                (f * 0.92, r * 0.62, r * 0.66, r * 0.66)], stripe=(0.84, 0.94))
        b.tube([(e * r * 0.95, -f * 0.3, 0), (e * r * 0.75, -f * 0.7, 0)], r * 0.09, s.shine, 8)
    else:
        s.down([(f * 0.12, r * 0.95, r * 1.0, r * 0.9), (f * 0.26, r * 1.22, r * 1.25, r * 1.15),
                (f * 0.80, r * 1.16, r * 1.2, r * 1.1), (f * 0.95, r * 0.85, r * 0.9, r * 0.8)],
               stripe=(0.78, 0.88) if st == "league" else None)
        b.box((r * 0.30, f * 0.52, r * 1.5), t("main"), r * 0.08, (e * r * 1.32, -f * 0.50, 0), (1, 0.8))


def _hand(s, r, e):
    """A fist that can open: a palm, three fingers and a thumb; crystal has blades, and what's grown has claws."""
    b, t, st = s.body, s.of, s.style
    if st == "cut":
        for q in (-0.5, 0.0, 0.5):
            m = place((q * r, 0, 0), pitch=180, roll=q * 16)
            b.lathe([(0, -r * 0.4), (r * 0.34, r * 0.7), (0, r * (3.4 - abs(q)))], t("main"), 4, m, 5.0,
                    squash=(0.5, 1.0))
        return
    look = t("metal") if st != "grown" else t("main")
    b.box((r * 1.5, r * 0.95, r * 0.9), t("dark", "plating" if st != "grown" else "shell"), r * 0.16, (0, -r * 0.55, 0))
    if s.kind == "builder" and e > 0:  # what it lays things with
        b.lathe([(r * 0.75, 0), (r * 0.75, r * 1.0), (r * 0.30, r * 1.9), (r * 0.30, r * 2.3), (r * 0.2, r * 2.3),
                 (0, r * 2.2)], t("mark"), 24, place((0, -r * 0.6, 0), pitch=180))
        b.disc(r * 0.19, ("lit", (1.0, 0.65, 0.25), 3.0), (0, -r * 2.91, 0), (0, -1, 0), 16)
        return
    claw = st == "grown" or s.spec.get("spikes") or s.kind == "builder"
    k = 1.45 if claw else 1.0
    for i, q in enumerate((-0.52, 0.0, 0.52)):
        p = [(q * r, -r * 0.95, r * 0.12), (q * r * 1.1, -r * (0.95 + 0.62 * k), r * 0.34 * k),
             (q * r * 1.0, -r * (0.95 + 1.15 * k), r * 0.10)]
        rr = [r * 0.24, r * 0.21, r * (0.15 if not claw else 0.03)]
        b.tube(p, rr, look, 10)
        b.ball(r * 0.25, t("mark") if st != "aumbrel" else t("metal"), p[0], 8, 10)
        b.ball(r * 0.21, look, p[1], 8, 10)
        if not claw:
            b.ball(r * 0.15, look, p[2], 8, 10)
    p = [(-e * r * 0.75, -r * 0.5, r * 0.25), (-e * r * 1.15, -r * 1.05, r * 0.75), (-e * r * 0.8, -r * 1.6, r * 0.85)]
    b.tube(p, [r * 0.25, r * 0.22, r * (0.15 if not claw else 0.03)], look, 10)
    for q in p[:2]:
        b.ball(r * 0.24, look, q, 8, 10)


def _wings(s):
    """What a light one glides on, and the big ones have for show."""
    if s.spec["back"] != "wings":
        return
    w, h, d = s.spec["torso"]
    y = s.spec["hip"][1] + _waist(s) + h * 0.78
    for tag, e in (("l", 1), ("r", -1)):
        b = s.bone("wing." + tag, (e * w * 0.20, y, -d * 0.42), "torso")
        n = 5
        for i in range(n):  # long feathers of metal, a fan of them
            a = math.radians(6 + 17 * i)
            l = 3.5 * (1 - 0.13 * i)
            tip = np.array([math.cos(a) * l, 0.35 * math.sin(1.0 - 0.3 * i) * l * 0.4 - 0.22 * i, -math.sin(a) * l])
            root = np.array([0.12 * i * 0.3, 0.0, -0.10 * i])
            u = np.linspace(0, 1, 9)[:, None]
            mid = root + (tip - root) * u + np.array([0, 0.28, 0]) * np.sin(u * math.pi)
            way = (tip - root) / np.linalg.norm(tip - root)
            side = np.cross(way, (0, 1.0, 0))
            wide = 0.30 * (1 - 0.72 * u**2.2)
            for q, look in ((1, s.of("main")), (-1, s.of("second"))):
                g = np.stack([mid - side * wide, mid + np.array([0, q * 0.035, 0]) - side * wide * 0.2,
                              mid + side * wide],
                             1)
                g[..., 0] *= e
                nor = np.broadcast_to((0.0, float(q), 0.0), g.shape)
                b.grid(g, look, nor=nor)
            ends = mid[[0, 4, 8]] * (e, 1, 1)
            b.tube(ends, [0.045, 0.03, 0.012], s.of("metal"), 8)
            b.ball(0.035, s.shine, tip * (e, 1, 1), 6, 8)
        b.ball(0.16, s.of("metal"), (0, 0, 0), 10, 14)


# ---------------------------------------------------------------------- weapons
WEAPONS = ("repeater", "cannon", "lance", "missiles", "thrower", "emitter", "blade")
NAVAL = ("naval gun", "naval lance", "naval missiles")
MUZZLE = {  # how far ahead of its mount each fires from (metres, for a heavy)
    "repeater": 2.3, "cannon": 3.0, "lance": 2.9, "missiles": 1.1, "thrower": 1.9, "emitter": 0.7, "blade": 3.6,
    "naval gun": 4.7, "naval lance": 4.4, "naval missiles": 1.9
}


def weapon(kind, who="league", light=False):
    """A Solid: a weapon on its mount at (0, 0, 0), aiming along +Z. light: three fifths of the size. Kept: don't
    change it."""
    key = kind, who, light
    if key not in _guns:
        if kind not in WEAPONS + NAVAL:
            raise ValueError(f"unknown weapon {kind!r}")
        s = Mech("heavy", who, 0, 1.0)
        s.bone("gun", (0, 0, 0))
        globals()["_gun_" + kind.replace(" ", "_")](s, s.body, s.of, lambda y=0.0, x=0.0,
                                                    z=0.0: place((x, y, z), pitch=90))
        k = 0.6 if light else 1.0
        out = Solid().merge(s.body, np.diag([k, k, k, 1.0]))
        _guns[key] = out
    return _guns[key]


def _case(s, b, size, at=(0, 0, 0)):
    """What a weapon's works are in, in the style of its makers."""
    t = s.of
    w, h, l = size
    if s.round:
        b.ball(1.0, t("main"), at, 16, 24, (w * 0.62, h * 0.62, l * 0.56))
        b.lathe([(w * 0.60, -0.03), (w * 0.66, 0), (w * 0.60, 0.05)], t("metal"), 28, place(at, pitch=90),
                squash=(1.0, h / w))
    elif s.style == "cut":
        b.lathe([(0, -l * 0.55), (w * 0.72, -l * 0.1), (0, l * 0.6)], t("main"), 6, place(at, pitch=90), 5.0,
                squash=(1.0, h / w))
    else:
        b.box((w, h, l), t("main"), 0.07, at, (0.82, 0.9))
        b.box((w * 1.04, h * 0.16, l * 0.5), t("mark") if s.style != "engine" else t("dark", "grille"), 0.02,
              (at[0], at[1] - h * 0.1, at[2] - l * 0.08))
        b.boxes([(at[0] + e * w * 0.5, at[1] + h * 0.12, at[2] - l * 0.22) for e in (-1, 1)],
                [(0.05, h * 0.4, l * 0.3)] * 2,
                t("dark", "grille"), 0.01)


def _gun_repeater(s, b, t, m):
    _case(s, b, (0.62, 0.62, 1.1), (0, 0.05, 0.1))
    for i in range(6):
        a = i * math.pi / 3
        b.lathe([(0.05, 0.5), (0.05, 2.28), (0.03, 2.28), (0.03, 2.0)], t("metal"), 10,
                m(0.05 + math.sin(a) * 0.15, math.cos(a) * 0.15))
    for z in (0.8, 1.5, 2.1):
        b.lathe([(0.10, z), (0.23, z), (0.25, z + 0.03), (0.25, z + 0.09), (0.23, z + 0.12), (0.10, z + 0.12)],
                t("dark", "metal"), 24, m(0.05))
    b.lathe([(0, -0.24), (0.34, -0.24), (0.34, 0.24), (0, 0.24)], t("second"), 24, place((0.42, -0.05, -0.05), roll=90))


def _gun_cannon(s, b, t, m):
    _case(s, b, (0.72, 0.66, 1.3), (0, 0.08, 0.0))
    n = 6 if s.style == "cut" else 24
    b.lathe([(0.21, 0.4), (0.21, 1.0), (0.17, 1.05), (0.15, 2.4), (0.24, 2.44), (0.24, 2.95), (0.13, 2.95), (0.13, 2.5),
             (0, 2.5)], t("metal"), n, m(0.08), 5.0 if n < 10 else 30.0)
    b.boxes([(e * 0.24, 0.08, z) for e in (-1, 1) for z in (2.58, 2.78)], [(0.03, 0.2, 0.1)] * 4, t("dark"), 0.01)
    for e in (-1, 1):
        b.tube([(e * 0.27, 0.16, 0.3), (e * 0.27, 0.16, 1.35)], 0.07, t("second"), 12)
        b.tube([(e * 0.27, 0.16, 1.3), (e * 0.27, 0.16, 1.7)], 0.04, t("metal"), 10)


def _gun_lance(s, b, t, m):
    _case(s, b, (0.56, 0.60, 1.4), (0, 0.06, -0.05))
    for e in (-1, 1):  # two rails with light between them
        b.box((0.12, 0.34, 2.3), t("second"), 0.03, (e * 0.17, 0.06, 1.7), matrix=place(yaw=-e * 0.6))
        b.boxes([(e * 0.24, 0.06, 0.8 + 0.35 * i) for i in range(6)], [(0.08, 0.42, 0.12)] * 6, t("metal"), 0.02)
    b.tube([(0, 0.06, 0.6), (0, 0.06, 2.75)], 0.055, s.shine, 10)
    b.ball(0.10, ("lit", s.look["glow"], 5.0), (0, 0.06, 2.72), 8, 12)


def _gun_missiles(s, b, t, m):
    b.box((1.15, 0.95, 1.5), t("main"), 0.08, (0, 0.18, 0.1), (0.94, 1.0))
    b.box((1.18, 0.12, 0.7), t("mark"), 0.03, (0, 0.68, -0.15), (0.94, 1.0))
    for i in range(4):
        for j in range(3):
            x, y = (i - 1.5) * 0.25, 0.18 + (j - 1) * 0.26
            b.lathe([(0.105, 0.80), (0.115, 0.90), (0.085, 0.90), (0.085, 0.55), (0, 0.55)], t("dark", "metal"), 16,
                    m(y, x))
            b.lathe([(0.07, 0.5), (0.07, 0.70), (0, 0.86)], t("mark"), 14, m(y, x))


def _gun_thrower(s, b, t, m):
    _case(s, b, (0.6, 0.6, 1.0), (0, 0.05, 0.0))
    b.lathe([(0.16, 0.4), (0.16, 1.2), (0.24, 1.5), (0.28, 1.85), (0.23, 1.85), (0.12, 1.4), (0, 1.4)], t("metal"), 22,
            m(0.05))
    b.disc(0.13, ("lit", (1.0, 0.5, 0.15), 3.0), (0, 0.05, 1.45), (0, 0, 1), 18)
    for e in (-1, 1):
        b.lathe([(0, -0.5), (0.13, -0.44), (0.15, -0.3), (0.15, 0.3), (0.13, 0.44), (0, 0.5)], t("mark"), 18,
                place((e * 0.38, 0.1, -0.15), pitch=90))


def _gun_emitter(s, b, t, m):
    """What throws up a shield in place of a shoulder's gun."""
    b.lathe([(0.35, 0), (0.62, 0.2), (0.72, 0.5), (0.60, 0.55), (0.30, 0.34), (0, 0.32)], t("main"), 40,
            place(pitch=62))
    c = place(pitch=62)
    b.ball(0.24, ("lit", s.look["glow"], 3.5), (c @ (0, 0.52, 0, 1))[:3], 12, 18)
    for i in range(3):
        a = i * 2 * math.pi / 3 + 0.5
        b.tube([(c @ (math.cos(a) * 0.6, 0.42, math.sin(a) * 0.6, 1))[:3],
                (c @ (math.cos(a) * 0.42, 0.95, math.sin(a) * 0.42,
                                                                               1))[:3]], [0.06, 0.02], t("metal"), 10)


def _gun_blade(s, b, t, m):
    look = {"grown": t("mark", "shell"), "cut": t("main")}.get(s.style, t("metal"))
    b.box((0.4, 0.5, 0.7), t("second"), 0.06, (0, 0, 0.1))
    rows = np.array([(0.4, 0.34), (1.0, 0.40), (2.6, 0.32), (3.3, 0.18), (3.75, 0.0)])
    for e in (-1, 1):
        g = np.stack([np.stack([0 * rows[:, 0], rows[:, 1], rows[:, 0]], 1),
                      np.stack([e * 0.07 * np.minimum(1, rows[:, 1] * 6), 0 * rows[:, 0], rows[:, 0]], 1),
                      np.stack([0 * rows[:, 0], -rows[:, 1], rows[:, 0]], 1)], 1)
        b.grid(g, look, nor=np.broadcast_to((float(e), 0.0, 0.0), g.shape))
        edge = g[:, 2] - (0, 0.012, 0)
    b.tube(edge, 0.022, s.shine, 6)


def _gun_naval_gun(s, b, t, m):
    b.box((1.5, 1.05, 1.9), t("main"), 0.10, (0, 0.30, -0.2), (0.8, 0.8), (0, -0.12))
    b.box((1.52, 0.14, 1.0), t("mark"), 0.03, (0, 0.10, -0.2))
    for x in (-0.34, 0.34):
        b.lathe([(0.23, 0.5), (0.25, 1.3), (0.17, 1.4), (0.15, 3.9), (0.23, 3.95), (0.23, 4.6), (0.12, 4.6),
                 (0.12, 4.1),
                 (0, 4.1)], t("metal"), 22, m(0.28, x))
        for z in (1.8, 2.3, 2.8):
            b.lathe([(0.15, z), (0.20, z + 0.02), (0.20, z + 0.12), (0.15, z + 0.14)], t("dark", "metal"), 20,
                    m(0.28, x))


def _gun_naval_lance(s, b, t, m):
    b.box((1.2, 1.1, 2.2), t("main"), 0.10, (0, 0.32, -0.2), (0.82, 0.86))
    for i in range(4):
        z = 1.0 + 0.7 * i
        b.lathe([(0.24, z), (0.46, z + 0.04), (0.50, z + 0.12), (0.46, z + 0.28), (0.24, z + 0.32)], t("second"), 28,
                m(0.32))
    b.lathe([(0.25, 0.8), (0.22, 4.1), (0.34, 4.2), (0.34, 4.35), (0.2, 4.35), (0.2, 4.1), (0, 4.1)], t("metal"), 24,
            m(0.32))
    b.disc(0.19, ("lit", s.look["glow"], 5.0), (0, 0.32, 4.14), (0, 0, 1), 20)
    for e in (-1, 1):
        b.tube([(e * 0.42, 0.32, 0.9), (e * 0.42, 0.32, 3.4)], 0.05, s.shine, 8)


def _gun_naval_missiles(s, b, t, m):
    b.box((1.8, 1.4, 2.7), t("main"), 0.12, (0, 0.52, 0.2), (0.94, 1.0))
    b.box((1.84, 0.16, 1.2), t("mark"), 0.04, (0, 1.24, 0.0), (0.94, 1.0))
    for x in (-0.44, 0.44):
        for y in (0.20, 0.86):
            b.lathe([(0.29, 1.5), (0.31, 1.62), (0.25, 1.62), (0.25, 1.0), (0, 1.0)], t("dark", "metal"), 24, m(y, x))
            b.lathe([(0.20, 0.9), (0.20, 1.35), (0.13, 1.6), (0, 1.75)], t("metal"), 20, m(y, x))


def _cage(s):
    """What holds the glass, round whoever drives it: posts, a bar over their brow, and lamps."""
    b, at, t = s.tub, place(s.sat), s.of
    glow = tuple(s.look["glow"])
    for e in (-1, 1):
        b.tube([(at @ (e * 0.60, -0.32, 0.98, 1))[:3], (at @ (e * 0.66, 0.12, 0.90, 1))[:3],
                (at @ (e * 0.50, 0.50, 0.62, 1))[:3],
                (at @ (e * 0.42, 0.62, -0.10, 1))[:3]], 0.034, t("dark", "metal"), 10)
        b.tube([(at @ (e * 0.625, -0.20, 0.93, 1))[:3], (at @ (e * 0.635, 0.10, 0.865, 1))[:3]], 0.007,
               ("lit", glow, 0.7), 6)
        b.box((0.16, 0.10, 0.05), t("dark"), 0.015, (e * 0.50, 0.40, 0.70), matrix=at)
        b.box((0.13, 0.07, 0.004), ("lit", tuple(0.12 * g for g in glow), 0.5), 0, (e * 0.50, 0.40, 0.672), matrix=at)
        b.boxes([(e * 0.50 + i * 0.028, 0.385 + 0.006 * i * e, 0.668) for i in (-1, 0, 1)], [(0.016, 0.03, 0.003)] * 3,
                ("lit", glow, 0.6), 0, matrix=at)
    b.tube([(at @ (x, 0.52 - 0.10 * x * x, 0.64, 1))[:3] for x in np.linspace(-0.52, 0.52, 7)], 0.032,
           t("dark", "metal"), 10)
    b.box((0.30, 0.05, 0.10), t("second"), 0.015, (0, 0.55, 0.60), matrix=at)
    b.boxes([(x, 0.52, 0.575) for x in (-0.09, 0, 0.09)], [(0.035, 0.018, 0.02)] * 3, ("lit", (1.0, 0.45, 0.15), 0.9),
            0.003,
            matrix=at)


def make(kind, who="league", seed=0, detail=1.0):
    """A Mech (see the module doc); the same one each time for the same words."""
    if kind not in KINDS:
        raise ValueError(f"unknown mech {kind!r}: use one of {KINDS}")
    if who not in WHO:
        raise ValueError(f"unknown people {who!r}: use one of {list(WHO)}")
    if who == "genome" and kind not in OURS:
        raise ValueError(f"Genome Corp never made a {kind}")
    key = kind, who, seed, round(detail, 2)
    if key not in _made:
        s = Mech(kind, who, seed, detail)
        if kind == "tank":
            _tank(s)
            s.body, s.lofts = s.solids[0], []  # (its tracks are the hull's)
            _tracks(s)
            s.tub = None
            _made[key] = s.done()
            return _made[key]
        _pelvis(s)
        _legs(s)
        _torso(s)
        _head(s)
        _arms(s)
        _wings(s)
        s.tub = s.parts.pop("tub", None)
        if s.tub is not None:
            _cage(s)
        _made[key] = s.done()
    return _made[key]
