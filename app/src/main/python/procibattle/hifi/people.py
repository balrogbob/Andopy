"""People in high detail, and the peoples of other worlds: smooth bodies in proper clothes, made afresh from a number,
with a skeleton and ways of moving that suit them all.

    who = people.make("human", role="engineer", seed=4)          # detail=1.0; 0.5 and 0.2 from further off
    who.arrays                                                   # for hifi_view.Thing: bones and weights too
    who.bones, who.height, who.eye, who.name
    pose = who.pose("walk", t, speed=1.4, look=(0.3, 0.1))       # (bones, 3, 4) matrices, from how it's made
    who.hand(pose, "r")                                          # a matrix for what's held in its right hand
    who.reach(pose, "l", m)                                      # that hand where a matrix says (pose is changed)
    who.within(pose, pitch)                                      # as it's seen from its own eyes: no head
    people.make("human", "crew", 4, hands="fine")                # hands to look at closely (hifi.hands); or "plain"

PEOPLES: human; aumbrel (tall and pale, long skulls, robes); grown (shelled, four arms); cut (crystal, facets, a head
that floats); engine (machines) and patched (people again, masked, in whatever they've found). ROLES: crew, engineer,
officer, guard, trader, pilot, civilian, suit (for no air), armour (power armour over
one). CLIPS: see `pose`. They stand on y 0 and face +Z.
"""
import math

import numpy as np

from ..noise import rng_for
from . import faces, hands, surfaces
from .geo import Solid, place
from .sculpt import Field

PEOPLES = ("human", "aumbrel", "grown", "cut", "engine", "patched")
MADE = ("robot", "borg")  # nobody's people: built
PARTS = ("cyborg", "wolf")  # any of the peoples, with machines in them ("human*cyborg"), or with their skin torn
ROLES = ("crew", "engineer", "officer", "guard", "trader", "pilot", "civilian", "suit", "armour")
CLIPS = ("idle", "walk", "run", "talk", "work", "sit", "fly", "fall", "aim", "wave", "hurt", "down", "cheer", "dig")
BONES = ("hips", "spine", "chest", "neck", "head", "arm.l", "fore.l", "hand.l", "arm.r", "fore.r", "hand.r", "thigh.l",
         "shin.l", "foot.l", "thigh.r", "shin.r", "foot.r", "arm2.l", "fore2.l", "arm2.r", "fore2.r")
AT = {n: i for i, n in enumerate(BONES)}
PARENT = np.array([-1, 0, 1, 2, 3, 2, 5, 6, 2, 8, 9, 0, 11, 12, 0, 14, 15, 1, 17, 1, 19])
SKINS = [(0.93, 0.76, 0.66), (0.85, 0.65, 0.52), (0.72, 0.51, 0.38), (0.56, 0.38, 0.27), (0.41, 0.27, 0.19),
         (0.30, 0.20, 0.15)]
HAIRS = [(0.07, 0.06, 0.06), (0.16, 0.10, 0.07), (0.32, 0.20, 0.11), (0.55, 0.38, 0.18), (0.72, 0.60, 0.40),
         (0.42, 0.16, 0.08), (0.62, 0.62, 0.64)]
IRISES = [(0.22, 0.12, 0.06), (0.16, 0.30, 0.48), (0.22, 0.36, 0.20), (0.34, 0.25, 0.12)]
CLOTH = {
    "crew": ((0.24, 0.31, 0.42), (0.75, 0.46, 0.14)), "engineer": ((0.52, 0.33, 0.12), (0.20, 0.21, 0.24)),
    "officer": ((0.13, 0.16, 0.25), (0.78, 0.66, 0.36)), "guard": ((0.20, 0.22, 0.25), (0.45, 0.48, 0.52)),
    "trader": ((0.36, 0.18, 0.14), (0.68, 0.56, 0.36)), "pilot": ((0.26, 0.30, 0.26), (0.80, 0.34, 0.10)),
    "civilian": ((0.50, 0.50, 0.52), (0.26, 0.34, 0.38)), "suit": ((0.82, 0.83, 0.84), (0.86, 0.42, 0.10)),
    "armour": ((0.16, 0.17, 0.19), (0.20, 0.21, 0.24))
}


class Person:
    """What make() gives (see the module doc)."""
    index = AT  # its bones by name

    def __init__(self, people, role, seed, detail):
        self.people, self.role, self.seed, self.detail = people, role, seed, detail
        self.rng = rng_for("hifi-person", people, role, seed)
        self.pieces, self.height, self.joints = [], 1.8, np.zeros((len(BONES), 3))
        self.step = 0.012 / max(0.18, detail)
        self.fingers = {}  # {side: [each finger's joints, how thick it is], the thumb's last}
        self.fine, self.palms = False, {}  # whether its hands are hifi.hands', and hands.make()'s words for each

    # ------------------------------------------------------------------ gathering its parts
    def add(self, m, look, tint=None, uv=None):
        """A sculpted mesh, in a look; tint: colours of its own (n, 3); uv: how much finer its picture is."""
        if m is None or not len(m["idx"]):
            return
        pos, nor, idx = m["pos"], m["nor"], m["idx"]
        mat, colour, glow = look if len(look) > 2 else (*look, 0.0)
        face = np.abs(nor[idx].sum(1)).argmax(1)  # its pictures are laid on from three ways
        for ax in range(3):
            tri = idx[face == ax]
            if not len(tri):
                continue
            use, back = np.unique(tri, return_inverse=True)
            p = pos[use]
            n = len(p)
            uv_ = p[:, [(2, 1), (0, 2), (0, 1)][ax]] * (uv or 1.0)
            c = np.broadcast_to(np.asarray(colour, float), (n, 3)) if tint is None else tint[use]
            self.pieces.append(
                dict(pos=p, nor=nor[use], uv=uv_, col=np.concatenate([c, m["open"][use, None]], 1), mat=np.broadcast_to(
                    (float(surfaces.INDEX[mat]), glow), (n, 2)), bones=m["bones"][use], weights=m["weights"][use],
                     idx=back.reshape(-1, 3)))

    def fix(self, solid, bone):
        """A hard thing (a geo.Solid) that goes with one bone."""
        if not len(solid):
            return
        a = solid.arrays()
        n = len(a["pos"])
        b, w = np.zeros((n, 4)), np.zeros((n, 4))
        b[:, 0], w[:, 0] = self.index[bone], 1.0
        self.pieces.append(dict(a, bones=b, weights=w))

    def done(self):
        for s in self.palms:
            self.pieces.append(hands.on(self, s))
        out, n = {}, 0
        for k in ("pos", "nor", "uv", "col", "mat", "bones", "weights"):
            out[k] = np.concatenate([p[k] for p in self.pieces]).astype(np.float32)
        idx = []
        for p in self.pieces:
            idx.append(np.asarray(p["idx"]) + n)
            n += len(p["pos"])
        out["idx"] = np.concatenate(idx).astype(np.uint32)
        self.rest = len(out["idx"]) - sum(len(p["idx"]) for p in self.pieces[len(self.pieces) - len(self.palms):])
        self.arrays, self.pieces = out, []
        self.bones = BONES
        self.eye = tuple(self.joints[AT["head"]] + (0, 0.10 * self.height / 1.8, 0.09))
        return self

    # ------------------------------------------------------------------ moving
    def pose(self, clip, t=0.0, speed=None, look=(0.0, 0.0), lean=0.0, phase=0.0, held=None):
        """Matrices (bones, 3, 4) for a moment t (seconds) of a clip: idle, walk, run (speed: metres a second), talk,
        work (at a desk or a panel), sit, fly (floating), fall, aim, wave, hurt, down, cheer, dig. look: how far its
        head turns (left, up; radians); lean: into a turn; held: "gun" or "tool" keeps the arms ready as it moves."""
        return _pose(self, clip, t + phase, speed, look, lean, held)

    def joint(self, pose, bone):
        """Where a bone's joint is in a pose."""
        m = pose[AT[bone]]
        return m[:, :3] @ self.joints[AT[bone]] + m[:, 3]

    def hand(self, pose, side="r"):
        """A 4x4 matrix for what's in its hand: +Z ahead along the fingers, +Y up over the thumb."""
        i = AT["hand." + side]
        m = np.eye(4)
        m[:3] = pose[i]
        return m @ self.grip[side]

    def reach(self, pose, side, goal, straight=0.0):
        """Moves an arm so that hand() is a matrix (in its own axes), as near as the arm's length lets it. straight:
        how much the elbow goes where the wrist needn't bend for it (0 to 1), rather than hanging down."""
        J, a, f, h = self.joints, AT["arm." + side], AT["fore." + side], AT["hand." + side]
        wide = J[a][0] / max(1e-6, abs(J[a][0]))
        H = np.asarray(goal, float) @ np.linalg.inv(self.grip[side])
        wrist, s = H[:3, :3] @ J[h] + H[:3, 3], self.joint(pose, "arm." + side)
        one, two = np.linalg.norm(J[f] - J[a]), np.linalg.norm(J[h] - J[f])
        way = wrist - s
        d = float(np.linalg.norm(way))
        way = way / max(d, 1e-6)
        if d > (one + two) * 0.99:  # (a shoulder gives a little)
            give = min(0.16 * self.height / 1.8, d - (one + two) * 0.99)
            s, d = s + way * give, d - give
            if d > (one + two) * 0.99:
                H[:3, 3] -= way * (d - (one + two) * 0.99)
                d = (one + two) * 0.99
        d = max(d, abs(one - two) + 0.01)
        out = np.array([0.55 * wide, -1.0, -0.25])  # where the elbow goes
        if straight > 0:
            fits = s + way * d - H[:3, :3] @ (J[h] - J[f]) - s
            fits = fits - way * (fits @ way)
            out = out - way * (out @ way)
            out = out / max(1e-6, np.linalg.norm(out)) * (1.0 - straight) + fits / one * straight
        out = out - way * (out @ way)
        out /= max(1e-6, np.linalg.norm(out))
        k = (one**2 - two**2 + d * d) / (2 * d)
        elbow = s + way * k + out * math.sqrt(max(0.0, one**2 - k * k))
        end = s + way * d
        for i, at, to, p in ((a, s, elbow, J[f] - J[a]), (f, elbow, end, J[h] - J[f])):
            r = _along(to - at, out) @ _along(p, np.array([0.3 * wide, 0.0, -1.0])).T
            pose[i, :, :3], pose[i, :, 3] = r, at - r @ J[i]
        pose[h] = H[:3]
        return pose

    def grasp(self, pose, side, goal, straight=0.0):
        """Moves an arm so that its hand closes on a bar (hifi.controls' grips): a 4x4 matrix in the middle of the bar,
        +Y along it to the thumb, +Z ahead over the knuckles."""
        k = self.height / 1.8
        out = place(((-0.012 if side == "r" else 0.012) * k, 0.0, -0.004 * k))
        return self.reach(pose, side, np.asarray(goal, float) @ out, straight)

    def handed(self, shape="open"):
        """Its hands in another shape (hands.SHAPES), which clips don't move: {"body": arrays() without them, "l", "r":
        theirs}, all for the same pose. A robot's claws and the like stay as they are."""
        if shape not in hands.SHAPES:
            raise ValueError(f"no shape {shape!r} for a hand: use one of {', '.join(hands.SHAPES)}")
        a = self.arrays
        if self.palms:                                   # (what's strapped over them goes with them, but isn't bent)
            a = dict(a, idx=a["idx"][:self.rest])
        sides = {s: AT["hand." + s] for s in "lr"}
        most = a["bones"][np.arange(len(a["bones"])), a["weights"].argmax(1)].astype(int)
        whose = most[a["idx"]]
        out, left = {}, np.ones(len(a["idx"]), bool)
        for s, b in sides.items():
            mine = (whose == b).sum(1) >= 2
            left &= ~mine
            part = _part(a, a["idx"][mine])
            if s in self.palms:
                part = _both(part, hands.on(self, s, shape))
            elif self.fingers.get(s) and len(part["pos"]) and shape != "rest":
                part["pos"], part["nor"] = _curled(self, s, part["pos"], part["nor"], shape)
            out[s] = part
        out["body"] = _part(a, a["idx"][left])
        return out

    def within(self, pose, pitch=0.0):
        """What it sees of itself, looking up by pitch: everything over the waist turns with its eyes, and there's no
        head (it's all drawn in to the bottom of the neck)."""
        eye = self.joint(pose, "head") + (0.0, self.eye[1] - self.joints[AT["head"]][1], 0.06)
        for bones, k in ((("spine", "arm2.l", "fore2.l", "arm2.r", "fore2.r"), 0.45),
                         (("chest", "neck", "arm.l", "fore.l", "hand.l", "arm.r", "fore.r", "hand.r"), 0.85)):
            r = _turn(0, -pitch * k)
            for b in bones:
                i = AT[b]
                pose[i, :, 3] = r @ (pose[i, :, 3] - eye) + eye
                pose[i, :, :3] = r @ pose[i, :, :3]
        for b in ("neck", "head"):
            at = self.joint(pose, "neck") - (0.0, 0.05, 0.03)
            pose[AT[b], :, :3], pose[AT[b], :, 3] = 0.0, at
        return pose


SHAPES = {  # how far each joint of a finger is bent from straight ahead (degrees), and the thumb across the palm
    "open": ((4, 9, 16), None, -8), "hold": ((58, 104, 168), None, 58), "fist": ((74, 168, 236), None, 64),
    "point": ((70, 160, 230), (2, 5, 8), 64)
}


def _part(a, idx):
    """Some of a model's triangles, by themselves."""
    use, back = np.unique(idx, return_inverse=True)
    return {**{k: v[use] for k, v in a.items() if k != "idx"}, "idx": back.reshape(-1, 3).astype(np.uint32)}


def _both(a, b):
    """Two models' arrays as one."""
    out = {k: np.concatenate([a[k], b[k]]) for k in a if k != "idx"}
    return {**out, "idx": np.concatenate([a["idx"], b["idx"] + np.uint32(len(a["pos"]))])}


def _about(axis, a):
    """A turn about any axis."""
    x, y, z = axis
    q = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(a) * q + (1 - math.cos(a)) * (q @ q)


def _curled(who, side, pos, nor, shape):
    """A hand's places and normals with its fingers in a shape."""
    if shape not in SHAPES:
        raise ValueError(f"no shape {shape!r} for a hand: use one of {', '.join(SHAPES)}")
    rest, first, over = SHAPES[shape]
    m = who.grip[side]
    way, thumb = m[:3, 2], m[:3, 1]
    palm = -m[:3, 0] if m[1, 0] > 0 else m[:3, 0]
    k, wrist = who.height / 1.8, who.joints[AT["hand." + side]]
    axis = np.cross(way, palm)
    lines = [(wrist - way * 0.05 * k, wrist + way * 0.072 * k, 0.027 * k, np.eye(3), np.zeros(3), -1)]
    *fingers, last = who.fingers[side]
    top = max(range(len(fingers)), key=lambda i: fingers[i][0] @ thumb)
    for i, (*j, r) in enumerate(fingers):
        want, at = (first if first and i == top else rest), j[0]
        for a, b, w in zip(j[:-1], j[1:], want):
            d = b - a
            R = _about(axis, math.radians(w) - math.atan2(d @ palm, d @ way))
            lines.append((a, b, r, R, at - R @ a, i))
            at = at + R @ d
    a, b, c, r = last
    R = _about(thumb, math.radians(over) * (1 if np.cross(thumb, way) @ palm > 0 else -1))
    lines.append((a, b, r, R, a - R @ a, 99))
    S = _about(axis, 0.6 if over > 0 else 0.0) @ R
    lines.append((b, c, r * 0.9, S, a + R @ (b - a) - S @ b, 99))
    far = np.empty((len(lines), len(pos)))
    for i, (a, b, r, *_) in enumerate(lines):
        d = b - a
        t = np.clip((pos - a) @ d / (d @ d), 0.0, 1.0)
        far[i] = np.linalg.norm(pos - a - t[:, None] * d, axis=1) - r
    own = np.array([q[5] for q in lines])
    near = np.where(own[:, None] >= 0, far, 1e9).argmin(0)  # (a place goes with one finger, and the palm)
    far[(own[:, None] >= 0) & (own[:, None] != own[near][None])] = 1e9
    w = np.exp(-np.clip(far - far.min(0), 0.0, 1.0) / (0.0028 * k))
    w /= w.sum(0)
    p, n = np.zeros(pos.shape), np.zeros(pos.shape)
    for (*_, R, o, _), v in zip(lines, w):
        p += v[:, None] * (pos @ R.T + o)
        n += v[:, None] * (nor @ R.T)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    return p.astype(np.float32), n.astype(np.float32)


def _along(way, side):
    """A frame with Z along a way, and Y as near to another as it gets."""
    z = way / max(1e-9, np.linalg.norm(way))
    y = side - z * (side @ z)
    y = y / max(1e-9, np.linalg.norm(y))
    return np.stack([np.cross(y, z), y, z], 1)


def _turn(axis, a):
    c, s = math.cos(a), math.sin(a)
    if axis == 0:
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if axis == 1:
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def _pose(who, clip, t, speed, look, lean, held):
    S, T = math.sin, 2 * math.pi
    lift, sway = 0.0, 0.0
    spine = [0.0, 0.0, 0.0]  # (forward, turned, to the side)
    # an arm: (swing ahead, out from the side, elbow, twist); a leg: (ahead, out, knee, foot)
    la, ra, ll, rl = [0.05, 0.12, 0.22, 0.0], [0.05, 0.12, 0.22, 0.0], [0.0, 0.03, 0.03, 0.0], [0.0, 0.03, 0.03, 0.0]
    tilt = [0.0, 0.0, 0.0]
    slow = S(t * 1.5)
    if clip == "walk" or clip == "run":
        v = speed if speed is not None else (1.4 if clip == "walk" else 4.2)
        run = min(1.0, max(0.0, (v - 1.8) / 2.6)) if clip == "walk" else 1.0
        stride = (0.75 + 0.42 * min(v, 1.8) + 0.55 * run) * who.height / 1.8
        p = t * v / max(stride, 0.1) * T * 0.5 * (1.0 if v >= 0 else -1.0)
        a = min(1.0, abs(v) / 1.2) * (0.42 + 0.36 * run)
        for leg, q in ((ll, p), (rl, p + math.pi)):
            leg[0] = a * S(q) + 0.12 * run
            leg[2] = max(0.0, S(q + 1.25 + 0.25 * run))**1.4 * (0.62 + 0.95 * run) * min(1.0, abs(v)) + 0.06 + 0.1 * run
            leg[3] = -0.35 * max(0.0, -S(q + 0.3)) * a + 0.18 * max(0.0, S(q))
        for arm, q in ((la, p + math.pi), (ra, p)):
            arm[0] = a * (0.75 + 0.25 * run) * S(q) + 0.05
            arm[2] = 0.3 + 1.15 * run + 0.18 * S(q)
        lift = (0.022 + 0.02 * run) * abs(S(p)) - 0.02 - 0.045 * run
        spine = [0.03 + 0.2 * run, 0.10 * S(p) * a * 2, 0.0]
        sway = 0.012 * S(p)
    elif clip == "sit":
        ll[:], rl[:] = [1.50, 0.10, 1.48, 0.0], [1.50, 0.10, 1.48, 0.0]
        la[:], ra[:] = [0.42, 0.10, 0.95 + 0.02 * slow, 0.0], [0.42, 0.10, 0.95 - 0.02 * slow, 0.0]
        lift = -(who.joints[AT["hips"]][1] - 0.50 * who.height / 1.8)
        spine[0] = 0.02 * slow
    elif clip == "talk":
        g = S(t * 2.3) + 0.6 * S(t * 3.7 + 1)
        h = S(t * 1.9 + 2) + 0.5 * S(t * 4.1)
        ra[:] = [0.35 + 0.18 * g, 0.18, 1.15 + 0.25 * h, 0.0]
        la[:] = [0.2 + 0.12 * h, 0.16, 0.8 + 0.22 * g, 0.0]
        spine = [0.02 + 0.015 * g, 0.05 * h, 0.01 * g]
        look = (look[0] + 0.05 * h, look[1] + 0.05 * g)
    elif clip == "work":
        k = S(t * 7.0)
        ra[:] = [0.75 + 0.03 * k, 0.05 + 0.05 * S(t * 1.3), 0.95 + 0.05 * S(t * 9), 0.0]
        la[:] = [0.75 - 0.03 * k, 0.05 + 0.05 * S(t * 1.1 + 1), 0.95 + 0.05 * S(t * 8 + 2), 0.0]
        spine = [0.13, 0.04 * S(t * 0.7), 0.0]
        look = (look[0], look[1] - 0.22)
    elif clip == "dig":
        k = S(t * 3.2)
        ra[:], la[:] = [0.9 + 0.55 * k, 0.05, 0.7 - 0.25 * k, 0.0], [0.75 + 0.5 * k, 0.0, 0.85 - 0.2 * k, 0.0]
        spine = [0.3 - 0.18 * k, 0.12, 0.0]
        ll[:], rl[:] = [0.35, 0.1, 0.35, 0.0], [-0.2, 0.1, 0.25, 0.0]
        lift = -0.05
    elif clip == "fly":
        ll[:], rl[:] = [0.22 + 0.06 * slow, 0.10, 0.45, 0.45], [0.02 - 0.06 * slow, 0.12, 0.62, 0.45]
        la[:], ra[:] = [0.30 + 0.08 * slow, 0.55, 0.60, 0.0], [0.24 - 0.08 * slow, 0.60, 0.55, 0.0]
        lift, spine[0] = 0.03 * S(t * 0.9), 0.08
    elif clip == "fall":
        k = S(t * 9)
        ll[:], rl[:] = [0.45, 0.14, 0.75, 0.3], [0.05, 0.14, 0.5, 0.3]
        la[:], ra[:] = [0.1 + 0.1 * k, 1.15, 0.45, 0.0], [0.1 - 0.1 * k, 1.15, 0.45, 0.0]
    elif clip == "wave":
        ra[:] = [0.0, 2.45, 0.55 + 0.35 * S(t * 8), 0.0]
    elif clip == "cheer":
        k = abs(S(t * 5))
        la[:], ra[:] = [0.1, 2.5 + 0.2 * k, 0.3, 0.0], [0.1, 2.5 + 0.2 * k, 0.3, 0.0]
        lift, ll[2], rl[2] = 0.07 * k, 0.1 * (1 - k), 0.1 * (1 - k)
    elif clip == "hurt":
        k = max(0.0, 1.0 - t * 2.5)
        spine = [0.35 * k, 0.2 * k, 0.0]
        la[2] = ra[2] = 0.3 + k
    elif clip == "down":
        k = min(1.0, t * 1.8)**2
        tilt[0] = -1.5 * k
        lift = -(who.joints[AT["hips"]][1] - 0.13) * k
        la[:], ra[:] = [0.1, 0.12 + 0.9 * k, 0.3, 0.0], [0.1, 0.12 + 0.6 * k, 0.5, 0.0]
        ll[:], rl[:] = [0.1 * k, 0.12, 0.25 * k, 0.4 * k], [0.3 * k, 0.16, 0.6 * k, 0.4 * k]
    if clip == "aim" or held == "gun":
        ra[:] = [1.02, -0.05, 0.62, 0.0] if clip == "aim" else [0.42, 0.10, 1.15, 0.0]
        la[:] = [1.28, -0.42, 0.52, 0.0] if clip == "aim" else [0.62, -0.32, 1.10, 0.0]
        if clip == "aim":
            ll[:], rl[:] = [0.22, 0.08, 0.16, 0.0], [-0.18, 0.08, 0.10, 0.0]
            spine[0], ra[0], la[0] = 0.05, 1.02 + look[1] * 0.8, 1.28 + look[1] * 0.8
    elif held == "tool" and clip in ("idle", "walk", "run"):
        ra[0], ra[2] = 0.3, 1.0
    if clip in ("idle", "talk", "work", "aim"):
        sway = 0.006 * S(t * 0.7)
        spine[0] += 0.012 * slow
        ll[1], rl[1] = max(ll[1], 0.05), max(rl[1], 0.05)
    R = [np.eye(3)] * len(BONES)
    R[0] = _turn(0, tilt[0]) @ _turn(2, -lean * 0.6)
    each = _turn(1, spine[1] / 2) @ _turn(0, spine[0] / 2) @ _turn(2, spine[2] / 2 - lean * 0.2)
    R[1], R[2] = each, each
    R[3] = _turn(1, look[0] * 0.4) @ _turn(0, -look[1] * 0.4 - spine[0] * 0.4)
    R[4] = _turn(1, look[0] * 0.6 - spine[1] * 0.8) @ _turn(0, -look[1] * 0.6 - spine[0] * 0.5)
    for side, arm, s in ((".l", la, 1.0), (".r", ra, -1.0)):
        rest = who.droop * s  # they're made with their arms held out
        down = _turn(2, -rest)
        R[AT["arm" + side]] = _turn(0, -arm[0]) @ _turn(2, arm[1] * s) @ down
        R[AT["fore" + side]] = down.T @ _turn(0, -arm[2]) @ down
        R[AT["hand" + side]] = down.T @ _turn(1, -0.25 * s) @ down
        if who.people == "grown":
            q = S(t * 1.7 + s)
            d2 = _turn(2, -rest * 0.7)
            R[AT["arm2" + side]] = _turn(0, -0.55 - arm[0] * 0.4 - 0.05 * q) @ _turn(2, 0.1 * s) @ d2
            R[AT["fore2" + side]] = d2.T @ _turn(0, -1.25 + 0.12 * q) @ d2
    for side, leg, s in ((".l", ll, 1.0), (".r", rl, -1.0)):
        R[AT["thigh" + side]] = _turn(0, -leg[0]) @ _turn(2, leg[1] * s)
        R[AT["shin" + side]] = _turn(0, leg[2])
        R[AT["foot" + side]] = _turn(
            0, leg[0] * 0.6 - leg[2] * 0.6 + leg[3] if clip in ("walk", "run") else leg[3] +
            (leg[0] - leg[2] if clip in ("idle", "aim", "talk", "work", "dig") else 0.0))
    J = who.joints
    G = np.zeros((len(BONES), 3, 4))
    for i, p in enumerate(PARENT):
        r = R[i]
        if p < 0:
            G[i, :, :3] = r
            G[i, :, 3] = J[i] - r @ J[i] + (sway, lift, 0.0)
        else:
            G[i, :, :3] = G[p, :, :3] @ r
            G[i, :, 3] = G[p, :, :3] @ (J[i] - r @ J[i]) + G[p, :, 3]
    return G


# --------------------------------------------------------------------------- how they're made


def _skeleton(who, tall, legs=1.0, wide=1.0, arms=1.0, neck=1.0):
    k = tall / 1.8
    J = who.joints
    hip = 0.95 * legs

    def put(name, x, y, z):
        J[AT[name]] = (x * k, y * k, z * k)

    put("hips", 0, hip + 0.03, 0)
    put("spine", 0, hip + 0.15, -0.005)
    put("chest", 0, hip + 0.34, -0.012)
    sh = hip + 0.49
    put("neck", 0, sh + 0.05, -0.022)
    put("head", 0, sh + 0.05 + 0.078 * neck, -0.002)
    who.droop = 0.72
    c, s = math.sin(0.72), -math.cos(0.72)  # arms out from its sides
    for side, m in ((".l", 1), (".r", -1)):
        x = 0.182 * wide
        put("arm" + side, m * x, sh, -0.02)
        put("fore" + side, m * (x + 0.285 * arms * c), sh + 0.285 * arms * s, -0.02)
        put("hand" + side, m * (x + 0.545 * arms * c), sh + 0.545 * arms * s, -0.005)
        put("thigh" + side, m * 0.092, hip, 0)
        put("shin" + side, m * 0.105, hip * 0.535, 0.012)
        put("foot" + side, m * 0.112, 0.085, -0.02)
        put("arm2" + side, m * x * 0.8, hip + 0.24, 0.02)
        put("fore2" + side, m * (x * 0.8 + 0.2 * 0.6), hip + 0.24 - 0.18, 0.03)
    who.height = tall
    who.grip = {}
    for side, m in (("l", 1), ("r", -1)):
        h = J[AT["hand." + side]]
        way = np.array([m * c, s, 0.0])  # along the fingers
        g = np.eye(4)
        out = np.array([0.0, 0.0, 1.0])  # the thumb's side
        g[:3, 2], g[:3, 1], g[:3, 0] = way, out, np.cross(out, way)
        g[:3, 3] = h + way * 0.075 * k + np.array([-m * 0.02, -0.02, 0.0]) * k
        who.grip[side] = g
    return k


def _body(who, k, bulk=1.0, chest=1.0, waist=1.0, hips=1.0, soft=True):
    """The body under the clothes: a Field."""
    J, f, b = who.joints, Field(), bulk
    q = {n: J[i] for n, i in AT.items()}
    v = np.array

    def e(x, y, z):
        return v([x, y, z], float) * k

    f.cone(q["hips"] + e(-0.055 * hips, -0.02, 0), q["hips"] + e(0.055 * hips, -0.02, 0), 0.105 * k * b, None, 0,
           0.05 * k, (1, 1.0, 0.98))
    f.cone(q["hips"] + e(0, 0.03, 0), q["spine"] + e(0, 0.06, 0.004), 0.118 * k * b * waist, 0.118 * k * b * waist, 1,
           0.07 * k, (1.10, 1, 0.84))
    f.cone(q["spine"] + e(0, 0.08, 0.006), q["chest"] + e(0, 0.04, 0.004), 0.120 * k * b * waist, 0.138 * k * b * chest,
           2, 0.07 * k, (1.14, 1, 0.80))
    for m in (1, -1):
        if soft:
            f.ball(q["chest"] + e(m * 0.062, 0.035, 0.068),
                   e(0.074, 0.062, 0.044) * chest * (0.8 + 0.2 * b), 2, 0.05 * k)
        f.ball(q["chest"] + e(m * 0.085, 0.03, -0.055), e(0.072, 0.105, 0.045) * (0.7 + 0.3 * b), 2, 0.05 * k)
        f.cone(q["neck"] + e(m * 0.03, 0.0, -0.01), q["arm.l" if m > 0 else "arm.r"] + e(-m * 0.03, 0.012, 0),
               0.050 * k * b, 0.052 * k * b, 2, 0.05 * k)
        f.ball(q["hips"] + e(m * 0.060, -0.03, -0.055), e(0.078, 0.080, 0.070) * hips * (0.8 + 0.2 * b), 0, 0.05 * k)
    f.cone(q["neck"] + e(0, -0.03, 0), q["head"] + e(0, 0.03, 0), 0.056 * k * (0.75 + 0.25 * b), 0.052 * k, 3, 0.03 * k)
    for s in (".l", ".r"):
        a, d, h = q["arm" + s], q["fore" + s], q["hand" + s]
        f.ball(a, 0.062 * k * b, AT["arm" + s], 0.045 * k)
        f.cone(a, d, 0.050 * k * b, 0.040 * k * (0.5 + 0.5 * b), AT["arm" + s], 0.035 * k)
        f.ball(a + (d - a) * 0.45 + e(0, 0, 0.012), e(0.045, 0.06, 0.045) * b, AT["arm" + s], 0.03 * k)
        f.cone(d, h, 0.041 * k * (0.5 + 0.5 * b), 0.027 * k, AT["fore" + s], 0.02 * k)
        f.ball(d + (h - d) * 0.25 + e(0, 0, 0.004), 0.043 * k * (0.4 + 0.6 * b), AT["fore" + s], 0.03 * k)
        a, d, h = q["thigh" + s], q["shin" + s], q["foot" + s]
        f.cone(a + e(0, -0.01, 0), d, 0.088 * k * b, 0.056 * k * (0.5 + 0.5 * b), AT["thigh" + s], 0.04 * k,
               (1, 1, 1.05))
        f.cone(d, h, 0.054 * k * (0.5 + 0.5 * b), 0.037 * k, AT["shin" + s], 0.02 * k)
        f.ball(d + (h - d) * 0.28 + e(0, 0, -0.022), e(0.048, 0.10, 0.048) * (0.6 + 0.4 * b), AT["shin" + s], 0.03 * k)
        f.ball(d + e(0, 0, 0.012), 0.050 * k * (0.5 + 0.5 * b), AT["shin" + s], 0.02 * k)
    return f


def _hand(who, k, s, fingers=4, fat=1.0, look=("skin", SKINS[1]), step=0.5):
    """Gives somebody a hand, in a look: its own Field, finer than the rest; or, if theirs are to be fine ones, what
    hifi.hands is to make once all of them is there."""
    f = _knuckles(who, k, s, fingers, fat)
    if not who.fine:
        who.add(f.mesh(who.step * step), look)
        return
    wear = "suit" if fat > 1.4 else "glove" if look[0] == "rubber" else look[0]
    who.palms["l" if s == ".l" else "r"] = (wear, tuple(float(c) for c in look[1]), fingers, 1.0)


def _knuckles(who, k, s, fingers, fat):
    f, m = Field(), who.grip["l" if s == ".l" else "r"]
    h, bone = who.joints[AT["hand" + s]], AT["hand" + s]
    way, thumb, back = m[:3, 2], m[:3, 1], m[:3, 0]
    back = back if back[1] > 0 else -back  # out over its knuckles
    w = 0.018 * (4 / max(fingers, 1))**0.5
    made = who.fingers["l" if s == ".l" else "r"] = []
    f.cone(who.joints[AT["fore" + s]] * 0.12 + h * 0.88, h, 0.027 * k * fat, 0.026 * k * fat, bone, 0.01)
    f.cone(h + way * 0.03 * k - thumb * 0.012 * k, h + way * 0.075 * k - thumb * 0.012 * k, 0.026 * k * fat,
           0.024 * k * fat, bone, 0.02 * k)
    f.cone(h + way * 0.03 * k + thumb * 0.014 * k, h + way * 0.078 * k + thumb * 0.016 * k, 0.023 * k * fat,
           0.022 * k * fat, bone, 0.02 * k)
    for i in range(fingers):
        o = (i - (fingers - 1) / 2) * w * 1.18 * k
        a = h + way * 0.088 * k + thumb * o
        long = (1.0 - 0.10 * abs(i - (fingers - 1) / 2 - 0.4)) * k
        b = a + (way * 0.034 - back * 0.010) * long
        c = b + (way * 0.022 - back * 0.018) * long
        d = c + (way * 0.008 - back * 0.018) * long
        r = 0.0098 * k * fat * (4 / fingers)**0.4
        made.append((a, b, c, d, r))
        f.cone(a, b, r * 1.08, r, bone, 0.006 * k).cone(b, c, r, r * 0.94, bone,
                                                        0.004 * k).cone(c, d, r * 0.94, r * 0.8, bone, 0.004 * k)
    a = h + way * 0.030 * k + thumb * 0.022 * k
    b = a + (way * 0.026 + thumb * 0.026 - back * 0.008) * k
    f.cone(a, b, 0.015 * k * fat, 0.0125 * k * fat, bone, 0.012 * k)
    made.append((a, b, b + (way * 0.030 + thumb * 0.008 - back * 0.008) * k, 0.0125 * k * fat))
    f.cone(b, b + (way * 0.030 + thumb * 0.008 - back * 0.008) * k, 0.012 * k * fat, 0.0095 * k * fat, bone, 0.004 * k)
    return f


def _foot(who, k, s, big=1.0):
    """A boot's Field."""
    f, bone = Field(), AT["foot" + s]
    h, m = who.joints[AT["foot" + s]], 1 if s == ".l" else -1
    o = np.array
    f.cone(who.joints[AT["shin" + s]] * 0.6 + h * 0.4, h, 0.052 * k * big, 0.045 * k * big, AT["shin" + s], 0.02 * k)
    f.ball(h + o([0, -0.032, -0.022]) * k, o([0.040, 0.046, 0.045]) * k * big, bone, 0.03 * k)
    f.cone(h + o([0, -0.02, 0.01]) * k, h + o([m * 0.012, -0.045, 0.115]) * k, 0.046 * k * big, 0.036 * k * big, bone,
           0.03 * k)
    f.ball(h + o([m * 0.012, -0.046, 0.125]) * k, o([0.046, 0.034, 0.055]) * k * big, bone, 0.03 * k)
    return f


def _wrinkles(f, who, k, deep=0.0022):
    J = who.joints
    for s in (".l", ".r"):
        for n, reach, often, way in (("fore", 0.11, 26, None), ("shin", 0.12, 22, None), ("foot", 0.10, 30, (0, 1, 0)),
                                     ("arm", 0.11, 22, None), ("thigh", 0.13, 18, (0.4, 1, 0.3))):
            i = AT[n + s]
            d = J[i] - J[PARENT[i]] if way is None else np.array(way, float)
            f.wrinkle(J[i], reach * k, d / np.linalg.norm(d), often / k, deep * k)
    f.wrinkle(J[1], 0.15 * k, (0.25, 1.0, 0.1), 20 / k, deep * k)
    return f


def _human(who, masked=False):
    rng, role = who.rng, who.role
    who.female = bool(rng.random() < 0.5)
    female = who.female
    tall = float(rng.normal(1.68 if female else 1.79, 0.055))
    bulk = float(np.clip(rng.normal(0.93 if female else 1.03, 0.07), 0.82, 1.22)) * (1.06 if role == "guard" else 1.0)
    k = _skeleton(who, tall, 1.0, 0.92 if female else 1.0)
    body = _body(who, k, bulk, 1.0, 0.90 if female else 1.0, 1.07 if female else 0.98)
    near = SKINS[int(rng.integers(len(SKINS)))]
    skin = np.array(near) * float(rng.uniform(0.95, 1.05))
    hair = HAIRS[int(rng.choice(len(HAIRS), p=[0.27, 0.27, 0.18, 0.12, 0.07, 0.07, 0.02]))]
    main, trim = (np.array(c) for c in CLOTH[role])
    if role in ("civilian", "trader") or masked:
        main = np.array([(0.42, 0.20, 0.18), (0.20, 0.32, 0.38), (0.46, 0.42, 0.34), (0.26, 0.24, 0.32),
                         (0.30, 0.36, 0.24), (0.50, 0.38, 0.22)][int(rng.integers(6))])
    main = np.clip(main * rng.uniform(0.9, 1.1), 0, 1)
    dark = tuple(main * 0.55 + 0.02)
    main, trim = tuple(main), tuple(trim)
    helmet = role == "suit" or (role == "guard" and rng.random() < 0.6) or (role == "pilot" and rng.random() < 0.45)
    # head
    tone = SKINS.index(near) / (len(SKINS) - 1)
    plan = faces.Plan(rng, female, None, float(np.clip((tone - 0.45) * 1.8 + rng.normal(0, 0.2), 0, 1)))
    grey = plan.age > 0.62 and rng.random() < 0.7
    if grey:
        hair = tuple(np.array(HAIRS[-1]) * rng.uniform(0.8, 1.2))
    elif tone > 0.45 and rng.random() < 0.85:
        hair = HAIRS[int(rng.integers(2))]
    if not female:
        plan.beard = str(rng.choice(faces.BEARDS, p=[0.46, 0.20, 0.06, 0.08, 0.12, 0.08]))
    style = str(rng.choice(["long", "tail", "bun", "bob", "swept", "short", "curly"], p=[
        0.2, 0.18, 0.16, 0.16, 0.08, 0.1, 0.12]) if female else rng.choice(
            ["short", "swept", "buzz", "none", "receding", "curly", "tail", "crest"], p=[
                0.34, 0.18, 0.14, 0.08, 0.06, 0.12, 0.05, 0.03]))
    if tone > 0.6 and style in ("long", "swept", "bob") and rng.random() < 0.6:
        style = "afro" if female else "buzz"
    iris = IRISES[int(rng.choice(4, p=[0.5, 0.2, 0.12, 0.18] if tone < 0.5 else [0.8, 0.02, 0.03, 0.15]))]
    if role in ("suit", "armour"):  # (those have it all covered)
        style = "none"
    elif helmet:
        style = "buzz"
    if style in faces.DOWN:
        plan.ear_out = 10.0  # (under it)
    head = faces.build(who, plan, skin, hair, iris, k)
    head.hairs(style)
    c = head.c
    _clothes(who, body, k, main, trim, dark, skin, role, helmet, c, bulk)
    if masked:
        s = Solid()
        s.lathe([(0.030, 0), (0.044, 0.006), (0.046, 0.03), (0.030, 0.045), (0, 0.048)],
                ("rubber", (0.16, 0.15, 0.14)), 20,
                place(c + np.array([0, -0.058, 0.062]) * k, pitch=80, size=k))
        for a in (-1, 1):
            s.lathe([(0, -0.02), (0.021, -0.02), (0.021, 0.014), (0.017, 0.02), (0, 0.02)],
                    ("metal", (0.45, 0.40, 0.34)), 16,
                    place(c + np.array([a * 0.040, -0.075, 0.082]) * k, pitch=70, yaw=a * 38, size=k))
        who.fix(s, "head")


def _clothes(who, body, k, main, trim, dark, skin, role, helmet, c, bulk):
    """What people wear: shells of the body they're on, and hard things strapped over them."""
    J, rng, step = who.joints, who.rng, who.step
    up, down = (0, 1, 0), (0, -1, 0)
    hip, sh = J[AT["hips"]][1], J[AT["arm.l"]][1]
    waist = hip + 0.075 * k
    cloth = "cloth"
    puff = {"suit": 0.026, "pilot": 0.010, "trader": 0.010, "civilian": 0.008}.get(role, 0.007) * k
    worn = _wrinkles(body.copy(), who, k, 0.004 if role == "suit" else 0.0026)
    legs = {AT[n + s] for n in ("thigh", "shin", "foot") for s in (".l", ".r")} | {0, 1}
    boot = 0.34 * k if role in ("guard", "suit", "crew", "pilot", "engineer") else 0.17 * k
    tight = 1 if role != "civilian" else 1.6
    who.add(
        worn.copy(legs).mesh(step, puff * tight, [((0, boot - 0.03 * k, 0), up), ((0, waist + 0.01, 0), down)]),
        (cloth, dark if role in ("officer", "guard", "civilian", "trader") else main))
    # sleeves end where the gloves start (or the bare hands)
    gloves = role in ("guard", "suit", "pilot", "armour") or (role == "engineer" and rng.random() < 0.7)
    planes = [((0, waist - (0.0 if role != "officer" else 0.13 * k), 0), up),
              ((0, J[AT["neck"]][1] + 0.028 * k, 0), down)]
    short = role == "civilian" and rng.random() < 0.45
    where = 0.35 if short else 0.95
    trunk = worn.copy({0, 1, 2, 3, *(AT[n + s] for n in ("arm", "fore") for s in (".l", ".r"))})
    for s, m in ((".l", 1), (".r", -1)):
        a, b = J[AT[("arm" if short else "fore") + s]], J[AT[("fore" if short else "hand") + s]]
        cuff = a + (b - a) * (where if not short else 0.75)
        planes.append((cuff, a - b))
    top = trunk.mesh(step, puff + 0.002 * k, planes)
    tint = np.repeat(np.array(main)[None], len(top["pos"]), 0)
    p = top["pos"]
    if role in ("crew", "pilot", "suit"):  # a yoke over the shoulders, a stripe down the sleeves
        far = p[:, 1] - sh + (0.045 if role == "crew" else 0.02) * k
        far = np.minimum(far, J[AT["arm.l"]][0] * (1.7 if role == "crew" else 1.25) - np.abs(p[:, 0]))
        tint += (np.array(trim) - tint) * np.clip(far / step + 0.5, 0, 1)[:, None]
    who.add(top, (cloth, main), tint)
    if short:  # bare arms
        for s in (".l", ".r"):
            a, b = J[AT["arm" + s]], J[AT["hand" + s]]
            f = body.copy({AT["arm" + s], AT["fore" + s]})
            who.add(f.mesh(step, 0, [(a + (J[AT["fore" + s]] - a) * 0.6, b - a), (b, a - b)]), ("skin", tuple(skin)),
                    uv=hands.PORES)
    for s in (".l", ".r"):
        _hand(who, k, s, 4, 1.0 if not gloves else 1.22 if role != "suit" else 1.5,
              ("rubber", (0.13, 0.13, 0.14)) if gloves else ("skin", tuple(skin)), 0.52)
        big = 1.0 if role != "suit" else 1.22
        f = _foot(who, k, s, big)
        leather = (0.12, 0.11, 0.11) if role != "suit" else (0.62, 0.63, 0.65)
        who.add(f.mesh(step * 0.8, 0.003 * k, [((0, 0.018 * k, 0), up), ((0, boot, 0), down)]), ("rubber", leather))
        who.add(f.mesh(step * 0.8, 0.007 * k, [((0, 0.0, 0), up), ((0, 0.024 * k, 0), down)]),
                ("rubber", (0.05, 0.05, 0.05)))
        if boot > 0.3 * k:
            who.add(f.mesh(step * 0.8, 0.008 * k, [((0, boot - 0.045 * k, 0), up), ((0, boot - 0.012 * k, 0), down)]),
                    ("rubber", (0.08, 0.08, 0.08)))
    # belt, collar
    band = body.copy({0, 1, 2})
    who.add(
        band.mesh(step * 0.8, puff + 0.007 * k, [((0, waist - 0.022 * k, 0), up), ((0, waist + 0.020 * k, 0), down)]),
        ("rubber", (0.10, 0.09, 0.09)))
    s = Solid()
    s.box((0.050, 0.036, 0.012), ("metal", (0.7, 0.68, 0.6)), 0.004, (0, 0, 0), matrix=place(
        (0, waist, 0.125 * k * bulk), size=k))
    if role in ("crew", "engineer", "guard", "pilot", "trader"):
        for x, w in ((0.135, 0.055), (-0.135, 0.055), (-0.10, 0.045)):
            zz = 0.05 if abs(x) > 0.12 else 0.10
            s.box((w, 0.07, 0.035), ("cloth", (0.15, 0.14, 0.13)), 0.007, matrix=place(
                (x * k * bulk, waist - 0.035 * k, zz * k), yaw=math.degrees(math.atan2(x, zz)) * 0.8, size=k))
    who.fix(s, "hips")
    if role != "civilian":
        n = J[AT["neck"]]
        f = Field().cone(n + (0, -0.05 * k, 0.004), J[AT["head"]] + (0, 0.0, 0.0), 0.080 * k, 0.062 * k, AT["neck"],
                         0.01)
        who.add(f.mesh(min(step * 0.7, 0.014), 0, [(n + (0, 0.018 * k, 0), (0, 1, 0.25)),
                                                   (n + (0, 0.052 * k, 0), (0, -1, 0.25))]),
                (cloth, trim if role != "guard" else dark))
    chest = Solid()
    cz = float(p[(np.abs(p[:, 0]) < 0.03) & (np.abs(p[:, 1] - J[2][1]) < 0.05)][:, 2].max()) if len(p) else 0.1
    if role in ("guard", "engineer", "pilot"):  # a vest, or plates
        hard = role == "guard"
        look = ("composite" if hard else "cloth", trim if hard else dark if role == "pilot" else trim)
        f = body.copy({1, 2})
        off = (0.026 if hard else 0.018) * k
        x = J[AT["arm.l"]][0]
        for a, b in ((0.0, 0.052), (0.058, 0.30)) if hard else ((0.03, 0.30), ):
            who.add(
                f.mesh(step, off, [((0, waist + a * k + 0.01, 0), up),
                                   ((0, min(waist + b * k, sh + 0.02 * k), 0), down), ((x * 0.86, 0, 0), (-1, 0, 0)),
                                   ((-x * 0.86, 0, 0), (1, 0, 0))]), look)
        chest.boxes([(x_ * k, J[2][1] + 0.0 * k, cz + 0.020 * k) for x_ in (-0.07, 0.07)],
                    [(0.075 * k, 0.06 * k, 0.028 * k)] * 2, ("composite" if hard else "cloth", (0.13, 0.13, 0.14)),
                    0.006 * k)
        if hard:
            for s in (".l", ".r"):
                f = body.copy({AT["arm" + s]})
                a, b = J[AT["arm" + s]], J[AT["fore" + s]]
                who.add(
                    f.mesh(step, 0.022 * k, [(a + (b - a) * 0.52, a - b), (a - (b - a) * 0.12, b - a + (0, 0.1, 0))]),
                    look)
                f = body.copy({AT["shin" + s]})
                kn = J[AT["shin" + s]][1]
                who.add(
                    f.mesh(step, 0.017 * k, [((0, kn - 0.07 * k, 0), up), ((0, kn + 0.05 * k, 0), down),
                                             ((0, 0, J[AT["shin" + s]][2]), (0, 0, 1))]), look)
                f = body.copy({AT["fore" + s]})
                a, b = J[AT["fore" + s]], J[AT["hand" + s]]
                who.add(f.mesh(step, 0.016 * k, [(a + (b - a) * 0.25, b - a), (a + (b - a) * 0.8, a - b)]), look)
    if role in ("crew", "officer"):
        chest.box((0.034, 0.014, 0.006), ("lit", (0.4, 0.8, 1.0), 1.0), 0.002,
                  (-0.075 * k, J[2][1] + 0.055 * k, cz + 0.001))
        chest.box((0.05, 0.012, 0.006), ("metal", trim), 0.002, (0.075 * k, J[2][1] + 0.055 * k, cz + 0.001))
    if role == "officer":  # buttons and shoulder boards
        for i in range(4):
            chest.ball(0.007 * k, ("metal", trim),
                       (0.012 * k, J[2][1] + (0.02 - i * 0.055) * k, cz - 0.012 * k + 0.004 * (i < 2)), 5, 10)
        for a in (1, -1):
            chest.box((0.075, 0.010, 0.045), ("cloth", trim), 0.003, matrix=place(
                (a * 0.135 * k, sh + 0.058 * k, -0.02 * k), roll=-a * 18, size=k))
    if role == "trader":  # a long coat, open at the front
        f = _wrinkles(body.copy({0, 1, 2, AT["thigh.l"], AT["thigh.r"]}), who, k, 0.004)
        f.cone((0, hip, -0.01), (0, 0.42 * k, -0.02), 0.14 * k, 0.20 * k, 0, 0.09 * k, (1.15, 1, 0.9))
        gap = Field().cone((0, 0.2, 0.2 * k), (0, hip + 0.10 * k, 0.2 * k), 0.12 * k, 0.05 * k, 0, 0.01, (0.55, 1, 1.4))
        m = f.mesh(step * 1.1, 0.016 * k, [((0, 0.44 * k, 0), up), ((0, waist + 0.10 * k, 0), down)], gap)
        who.add(m, (cloth, tuple(np.array(main) * 0.72)))
    if role in ("suit", "engineer"):  # what's on its back
        b = -0.13 * k
        if role == "suit":
            chest.box((0.30, 0.40, 0.13), ("composite", (0.75, 0.76, 0.78)), 0.03, matrix=place(
                (0, J[2][1] - 0.02 * k, b - 0.075 * k), size=k))
            for a in (1, -1):
                chest.lathe([(0, -0.17), (0.035, -0.15), (0.045, -0.1), (0.045, 0.1), (0.035, 0.15), (0, 0.17)],
                            ("metal", trim), 18, place((a * 0.10 * k, J[2][1] - 0.02 * k, b - 0.15 * k), size=k))
                chest.tube([(a * 0.12 * k, J[2][1] + 0.12 * k, b - 0.05 * k), (a * 0.17 * k, J[2][1] + 0.16 * k, -0.02),
                            (a * 0.09 * k, J[2][1] + 0.03 * k, cz + 0.02 * k)], 0.012 * k, ("rubber", (0.2, 0.2, 0.22)),
                           10)
            chest.box((0.15, 0.10, 0.04), ("composite", (0.25, 0.26, 0.28)), 0.008, matrix=place(
                (0, J[2][1] + 0.01 * k, cz + 0.02 * k), size=k))
            chest.boxes([(x_ * k, J[2][1] + 0.025 * k, cz + 0.041 * k) for x_ in (-0.045, -0.015, 0.015)],
                        [(0.018 * k, 0.012 * k, 0.006 * k)] * 3, ("lit", (0.3, 0.9, 1.0), 1.5), 0.001)
        else:
            chest.box((0.22, 0.26, 0.10), ("composite", (0.24, 0.24, 0.26)), 0.02, matrix=place(
                (0, J[2][1] - 0.03 * k, b - 0.045 * k), size=k))
            chest.lathe([(0, 0), (0.02, 0), (0.02, 0.22), (0, 0.22)], ("metal", (0.7, 0.7, 0.72)), 12,
                        place((0.09 * k, J[2][1] - 0.12 * k, b - 0.10 * k), size=k))
    who.fix(chest, "chest")
    if helmet:
        h = Solid()
        if role == "suit":
            who.add(
                Field().ball(c + np.array([0, 0.005, -0.012]) * k,
                             np.array([0.140, 0.155, 0.150]) * k,
                             AT["head"]).mesh(step, 0, [(c + np.array([0, 0, 0.035]) * k, (0, 0.25, -1)),
                                                        (c + np.array([0, -0.135, 0]) * k, up)]),
                ("composite", (0.85, 0.86, 0.87)))
            h.ball(0.137 * k, ("glass", (0.55, 0.42, 0.16)), tuple(c + np.array([0, 0.005, -0.010]) * k), 20, 36,
                   (1, 1.1, 1.07))
            h.lathe([(0.125, -0.02), (0.15, -0.015), (0.15, 0.012), (0.125, 0.018)], ("metal", (0.72, 0.73, 0.75)), 36,
                    place(c + np.array([0, -0.135, -0.005]) * k, size=k))
            for a in (1, -1):
                h.box((0.03, 0.045, 0.06), ("composite", (0.3, 0.3, 0.33)), 0.008,
                      matrix=place(c + np.array([a * 0.145, 0.03, 0.0]) * k, size=k))
                h.disc(0.010 * k, ("lit", (1.0, 0.97, 0.9), 4.0), tuple(c + np.array([a * 0.145, 0.032, 0.0315]) * k),
                       (0, 0, 1), 12)
        else:
            f = Field().ball(c + np.array([0, 0.026, -0.016]) * k,
                             np.array([0.098, 0.108, 0.117]) * k, AT["head"], 0.02 * k)
            for a in (1, -1):
                f.cone(c + np.array([a * 0.088, 0.0, -0.01]) * k, c + np.array([a * 0.078, -0.07, 0.03]) * k, 0.03 * k,
                       0.018 * k, AT["head"], 0.02 * k)
            f.cut_ball(c + np.array([0, -0.055, 0.125]) * k, np.array([0.075, 0.105, 0.10]) * k, 0.008 * k)
            f.cut_ball(c + np.array([0, -0.12, 0.0]) * k, np.array([0.07, 0.10, 0.12]) * k, 0.01 * k)
            who.add(f.mesh(min(step * 0.8, 0.012)), ("composite", trim if role == "guard" else (0.80, 0.80, 0.78)))
            v = Field().ball(c + np.array([0, 0.012, -0.012]) * k, np.array([0.091, 0.085, 0.121]) * k, AT["head"])
            m = v.mesh(min(step * 0.8, 0.012), 0, [(c + np.array([0, 0.048, 0]) * k, down),
                                                   (c + np.array([0, -0.030, 0]) * k, up),
                                       (c + np.array([0, 0, 0.030]) * k, (0, 0, 1))])
            who.add(m, ("glass", (0.10, 0.12, 0.14) if role == "guard" else (0.5, 0.35, 0.1)))
        who.fix(h, "head")


def _aumbrel(who):
    """Tall and pale, with long skulls and great dark eyes, in robes."""
    rng = who.rng
    tall = float(rng.normal(2.12, 0.06))
    k = _skeleton(who, tall, 1.06, 0.80, 1.12, 1.7)
    body = _body(who, k, 0.74, 0.86, 0.86, 0.9, False)
    pale = np.array([(0.80, 0.82, 0.86), (0.72, 0.80, 0.82), (0.86, 0.80, 0.78),
                     (0.62, 0.66, 0.78)][int(rng.integers(4))])
    robe = [(0.80, 0.78, 0.72), (0.18, 0.26, 0.38), (0.45, 0.30, 0.42), (0.20, 0.36, 0.34)][int(rng.integers(4))]
    gold, J, step = (0.86, 0.66, 0.30), who.joints, who.step
    plan = faces.Plan(rng, bool(rng.random() < 0.5), float(rng.uniform(0.0, 0.5)))
    plan.long, plan.wide, plan.tall = 1.0, plan.wide * 0.93, plan.tall * 1.04
    plan.jaw, plan.point = plan.jaw * 0.80, 1.6
    plan.big_eye, plan.dark_eye, plan.tilt, plan.eye_far = float(rng.uniform(1.25, 1.45)), True, 0.0036, 0.0312
    plan.nose, plan.nose_wide, plan.bridge, plan.ridge = plan.nose * 0.72, 0.72, 0.0045, 0.0010
    plan.mouth, plan.lips, plan.cheek = plan.mouth * 0.82, 0.62, plan.cheek + 0.0014
    plan.point_ear, plan.ear, plan.neck, plan.freckles, plan.plump = float(rng.uniform(0.5, 1.1)), 1.02, 0.80, 0.0, 0.0

    def striped(p):
        s = np.clip(np.sin(p[:, 2] * 90.0 + np.abs(p[:, 0]) * 40.0) * 2.0, 0, 1) * np.clip((p[:, 1] - 0.05) * 20, 0, 1)
        return s[:, None] * 0.35, np.array([0.30, 0.42, 0.60])

    faces.build(who, plan, pale, pale * 0.55, (0.03, 0.05, 0.10), k, over=striped)

    def s(x, y, z):
        return np.array([x, y, z]) * k

    who.eyes = 2
    up, down = (0, 1, 0), (0, -1, 0)
    hip = J[0][1]
    # a robe to the ankles
    f = _wrinkles(body.copy({0, 1, 2, 3, *(AT[n + q] for n in ("arm", "fore") for q in (".l", ".r"))}), who, k)
    planes = [((0, hip, 0), up), ((0, J[AT["neck"]][1] + 0.012 * k, 0), down)]
    for q in (".l", ".r"):
        a, h = J[AT["fore" + q]], J[AT["hand" + q]]
        planes.append((a + (h - a) * 0.86, a - h))
        f.cone(a, h, 0.040 * k, 0.062 * k, AT["fore" + q], 0.02 * k)  # wide sleeves
        _hand(who, k, q, 3, 0.86, ("skin", tuple(pale)))
        who.add(
            _foot(who, k, q, 0.92).mesh(step, 0, [((0, 0, 0), up), ((0, 0.2, 0), down)]),
            ("rubber", (0.30, 0.24, 0.18)))
    who.add(f.mesh(step, 0.010 * k, planes), ("cloth", robe))
    g = Field()
    for q, m_ in ((".l", 1), (".r", -1)):
        g.cone(J[AT["thigh" + q]] + s(0, 0.02, 0), J[AT["shin" + q]], 0.105 * k, 0.110 * k, AT["thigh" + q], 0.10 * k)
        g.cone(J[AT["shin" + q]], J[AT["foot" + q]] + s(m_ * 0.02, 0, 0), 0.110 * k, 0.130 * k, AT["shin" + q],
               0.10 * k)
    g.ball(J[0], s(0.13, 0.1, 0.11), 0, 0.05 * k)
    g.wrinkle((0, 0.5 * k, 0), 0.7 * k, (1.0, 0.0, 0.35), 9.0 / k, 0.007 * k)
    who.add(g.mesh(step * 1.1, 0, [((0, 0.075 * k, 0), up), ((0, hip + 0.07 * k, 0), down)], None, 0.05),
            ("cloth", robe))
    who.add(g.mesh(step * 1.1, 0.004 * k, [((0, 0.075 * k, 0), up), ((0, 0.12 * k, 0), down)], None, 0.05),
            ("cloth", gold))
    band = body.copy({0, 1, 2})
    who.add(band.mesh(step, 0.032 * k, [((0, hip + 0.04 * k, 0), up), ((0, hip + 0.12 * k, 0), down)]), ("cloth", gold))
    # a collar that stands up, a chain, and shoulders of gilt
    o = Solid()
    for r, y in ((0.088, 0.0), (0.108, -0.022)):
        a = np.linspace(-150, 150, 40)
        pts = np.stack([
            np.sin(np.radians(a)) * r * k, J[AT["neck"]][1] + (y + 0.05 - 0.05 * np.cos(np.radians(a))) * k * 0.9 -
            0.01 * k, J[AT["neck"]][2] + np.cos(np.radians(a)) * r * k * 0.95
        ], -1)
        o.tube(pts, 0.006 * k, ("metal", gold), 8)
    o.ball(0.018 * k, ("lit", (0.3, 0.95, 0.95), 1.4), (0, J[2][1] + 0.05 * k, 0.118 * k), 10, 16, (1, 1.3, 0.5))
    who.fix(o, "chest")
    for q in (".l", ".r"):
        f = body.copy({AT["arm" + q]})
        a, h = J[AT["arm" + q]], J[AT["fore" + q]]
        who.add(f.mesh(step, 0.026 * k, [(a + (h - a) * 0.3, a - h), (a - (h - a) * 0.1, h - a)]), ("metal", gold))


def _grown(who):
    """Shelled, with four arms, four eyes and mandibles."""
    rng = who.rng
    tall = float(rng.normal(1.92, 0.07))
    k = _skeleton(who, tall, 0.96, 1.14, 1.08, 0.8)
    J, step, b = who.joints, who.step, AT["head"]
    shell = np.array([(0.22, 0.30, 0.20), (0.34, 0.20, 0.14), (0.24, 0.18, 0.30),
                      (0.40, 0.33, 0.16)][int(rng.integers(4))])
    soft, spot = shell * 0.5 + 0.03, tuple(np.clip(shell * 1.7 + 0.08, 0, 1))
    body = _body(who, k, 0.92, 1.05, 0.70, 0.80, False)
    for q, m in ((".l", 1), (".r", -1)):  # the lower arms
        a, e = J[AT["arm2" + q]], J[AT["fore2" + q]]
        h = e + (e - a) * 1.0
        body.cone(a, e, 0.036 * k, 0.028 * k, AT["arm2" + q], 0.03 * k)
        body.cone(e, h, 0.032 * k, 0.018 * k, AT["fore2" + q], 0.012 * k)
        for i in (-1, 0, 1):
            t = h + (e - a) * 0.28 + np.array([0, 0, i * 0.022]) * k
            body.cone(h, t, 0.011 * k, 0.006 * k, AT["fore2" + q], 0.006 * k)
    who.add(body.mesh(step, 0, [((0, 0.13 * k, 0), (0, 1, 0))]), ("shell", tuple(soft)))
    # shells over it all
    look, up, down = ("shell", tuple(shell)), (0, 1, 0), (0, -1, 0)
    trunk = body.copy({0, 1, 2})
    hip, top = J[0][1], J[AT["neck"]][1]
    edges = np.linspace(hip - 0.06 * k, top - 0.02 * k, 7)
    for i in range(6):
        off = (0.012 + 0.006 * (i == 5) + 0.004 * (i % 2)) * k
        who.add(
            trunk.mesh(step, off, [((0, edges[i], 0), up),
                                   ((0, edges[i + 1] - 0.006 * k, 0), (0, -1, 0.12 if i < 5 else 0))]), look, None)
    for q in (".l", ".r"):
        for n, e, lo, hi, off in (("arm", "fore", -0.15, 0.42, 0.024), ("arm", "fore", 0.48, 0.92, 0.012),
                                  ("fore", "hand", 0.05, 0.88, 0.014), ("thigh", "shin", 0.10, 0.86,
                                                                        0.013), ("shin", "foot", -0.12, 0.80, 0.013)):
            a, h = J[AT[n + q]], J[AT[e + q]]
            who.add(
                body.copy({AT[n + q]}).mesh(step, off * k, [(a + (h - a) * lo, h - a), (a + (h - a) * hi, a - h)]),
                look)
        o = Solid()  # spikes
        a = J[AT["arm" + q]]
        m = 1 if q == ".l" else -1
        for j, (x, y, z, r) in enumerate(((0.03, 0.05, 0.0, 25), (0.055, 0.03, -0.03, 45), (0.05, 0.035, 0.035, 40))):
            o.lathe([(0.014, 0), (0.010, 0.035), (0.0, 0.10)], ("shell", spot), 9,
                    place(a + np.array([m * x, y, z]) * k, roll=-m * r, pitch=(0, -30, 30)[j], size=k))
        who.fix(o, "arm" + q)
        _hand(who, k, q, 3, 1.15, ("shell", tuple(soft)), 0.55)
        f = _foot(who, k, q, 1.05)
        for t in (-1, 0, 1):
            h = J[AT["foot" + q]]
            f.cone(h + np.array([t * 0.02, -0.055, 0.10]) * k, h + np.array([t * 0.045, -0.068, 0.20]) * k, 0.019 * k,
                   0.007 * k, AT["foot" + q], 0.012 * k)
        who.add(f.mesh(step * 0.8, 0, [((0, 0, 0), up), ((0, 0.2 * k, 0), down)]), look)
    c = J[b] + np.array([0, 0.075, 0.02]) * k

    def e(x, y, z):
        return c + np.array([x, y, z]) * k

    def s(x, y, z):
        return np.array([x, y, z]) * k

    f = Field().cone(J[AT["neck"]], J[b] + s(0, 0.02, 0), 0.055 * k, 0.05 * k, AT["neck"], 0.02)
    f.ball(e(0, 0.03, -0.02), s(0.080, 0.070, 0.105), b, 0.03 * k)
    f.cone(e(0, 0.055, 0.0), e(0, 0.085, -0.13), 0.055 * k, 0.03 * k, b, 0.03 * k, (1.35, 1, 1))
    f.ball(e(0, -0.02, 0.055), s(0.050, 0.045, 0.050), b, 0.02 * k)
    for m in (1, -1):
        f.cone(e(m * 0.042, -0.035, 0.07), e(m * 0.052, -0.075, 0.115), 0.016 * k, 0.012 * k, b, 0.01 * k)
        f.cone(e(m * 0.052, -0.075, 0.115), e(m * 0.014, -0.090, 0.145), 0.012 * k, 0.004 * k, b, 0.006 * k)
        f.cone(e(m * 0.02, 0.055, 0.065), e(m * 0.075, 0.075, 0.02), 0.012 * k, 0.010 * k, b, 0.014 * k)
        f.cut_ball(e(m * 0.040, 0.028, 0.085), s(0.022, 0.016, 0.014), 0.008 * k)
    o = Solid()
    for m in (1, -1):  # feelers
        o.tube(
            [e(m * 0.035, 0.075, 0.03),
             e(m * 0.06, 0.14, 0.04),
             e(m * 0.078, 0.19, 0.075),
             e(m * 0.088, 0.215, 0.14)],
            np.array([0.006, 0.004, 0.003, 0.0015]) * k, look, 8)
    who.fix(o, "head")
    m = f.mesh(min(step * 0.5, 0.013), keep=[(J[AT["neck"]], (0, 1, 0))])  # (its jaws are thin)
    p = (m["pos"] - c) / k
    on = np.clip((p[:, 1] - 0.045) * 30, 0, 1)[:, None]
    who.add(m, look, shell * (1 - on * 0.6) + np.array(spot) * on * 0.6)
    glow = (0.95, 0.70, 0.12) if rng.random() < 0.5 else (0.4, 0.95, 0.3)
    o = Solid()
    for x, y, z in ((0.038, 0.026, 0.072), (0.060, 0.044, 0.050)):
        for m in (1, -1):
            o.ball(0.0148 * k, ("lit", glow, 0.7), e(m * x, y, z), *((9, 18) if who.detail > 0.6 else (4, 8)))
    who.fix(o, "head")


def _cut(who):
    """Crystal: facets, light within, and nothing between one part and the next."""
    rng, k = who.rng, 1.0
    tall = float(rng.normal(2.0, 0.08))
    k = _skeleton(who, tall, 1.0, 1.05, 1.05, 1.3)
    J = who.joints
    hue = [(0.46, 0.42, 0.74), (0.34, 0.62, 0.72), (0.74, 0.42, 0.60), (0.42, 0.68, 0.50)][int(rng.integers(4))]
    glow = tuple(min(1.0, 0.35 + c) for c in hue)
    step = max(0.030, who.step * 1.4)

    def shard(a, b, ra, rb, bone, fat=1.0, look=None):
        a, b = np.asarray(a, float), np.asarray(b, float)
        o = Solid()
        way = b - a
        h = float(np.linalg.norm(way))
        w = way / h
        side = np.cross(w, (0.0, 0.0, 1.0)) if abs(w[2]) < 0.9 else np.array([1.0, 0, 0])
        m = np.eye(4)
        m[:3, 1], m[:3, 0] = w, side / np.linalg.norm(side)
        m[:3, 2] = np.cross(m[:3, 0], w)
        m[:3, 3] = a
        n = int(rng.integers(5, 8))
        o.lathe([(0, 0), (ra * 0.75 * k, h * 0.10), (ra * k, h * 0.30), (rb * k, h * 0.80), (0, h)], look or
                ("crystal", tuple(np.clip(np.array(hue) * rng.uniform(0.8, 1.15), 0, 1))), n, m, 2.0, squash=(1.0, fat))
        who.fix(o, bone)

    for q in (".l", ".r"):
        m = 1 if q == ".l" else -1
        for n, e, ra, rb in (("arm", "fore", 0.052, 0.040), ("fore", "hand", 0.044, 0.026),
                             ("thigh", "shin", 0.075, 0.050), ("shin", "foot", 0.056, 0.030)):
            a, h = J[AT[n + q]], J[AT[e + q]]
            shard(a + (h - a) * 0.04, a + (h - a) * 0.96, ra, rb, n + q)
        a, h = J[AT["fore" + q]], J[AT["hand" + q]]
        w = (h - a) / np.linalg.norm(h - a)
        for i in (-1, 0, 1):
            shard(h + w * 0.02 * k, h + (w * 0.17 + np.array([0, 0, i * 0.04])) * k, 0.016, 0.010, "hand" + q)
        f = J[AT["foot" + q]]
        shard(f + np.array([0, -0.03, -0.05]) * k, f + np.array([m * 0.02, -0.06, 0.18]) * k, 0.04, 0.022, "foot" + q)
        a = J[AT["arm" + q]]
        shard(a + np.array([-m * 0.03, 0.02, 0]) * k, a + np.array([m * 0.10, 0.17, -0.03]) * k, 0.045, 0.022,
              "arm" + q)
    f = Field()
    f.cone(J[0] + (0, 0.03, 0), J[1] + (0, 0.05, 0), 0.085 * k, 0.075 * k, 1,
           0.03).ball(J[0],
                      np.array([0.13, 0.09, 0.09]) * k, 0, 0.04)
    f.cone(J[1] + (0, 0.1, 0), J[2] + (0, 0.05 * k, 0), 0.09 * k, 0.15 * k, 2, 0.04, (1.2, 1, 0.8))
    who.add(f.mesh(step * 1.6, facets=True), ("crystal", hue))
    o = Solid()
    o.ball(0.035 * k, ("lit", glow, 2.5), tuple(J[2] + np.array([0, 0.02, 0.105]) * k), 4, 6)
    who.fix(o, "chest")
    b = J[AT["head"]]  # a head of shards round a light
    o = Solid()
    o.ball(0.042 * k, ("lit", glow, 3.0), tuple(b + np.array([0, 0.09, 0.02]) * k), 6, 8)
    who.fix(o, "head")
    n = 6
    for i in range(n):
        t = math.radians(i * 360 / n + 30)
        if abs(math.degrees(t) % 360 - 0) < 20:
            continue
        x, z = math.sin(t), math.cos(t)
        up = 0.19 + 0.09 * (z < 0) + float(rng.uniform(-0.02, 0.03))
        shard(b + np.array([x * 0.050, 0.0, z * 0.055]) * k, b + np.array([x * 0.075, up, z * 0.085 - 0.02]) * k, 0.032,
              0.026, "head", 0.6)
    who.eyes = 1


def _engine(who):
    """A machine: plates on joints, one eye. (A robot's in brighter paint; a borg has kept its face.)"""
    rng = who.rng
    tall = float(rng.normal(1.95, 0.08))
    k = _skeleton(who, tall, 1.0, 1.12, 1.05, 0.7)
    J = who.joints
    main = [(0.42, 0.43, 0.46), (0.56, 0.52, 0.44), (0.30, 0.33, 0.36), (0.50, 0.24, 0.16)][int(rng.integers(4))]
    if who.people == "robot":
        main = [(0.80, 0.81, 0.82), (0.86, 0.62, 0.14), (0.30, 0.52, 0.60), (0.72, 0.36, 0.14)][int(rng.integers(4))]
    elif who.people == "borg":
        main = [(0.16, 0.17, 0.20), (0.62, 0.60, 0.55), (0.24, 0.30, 0.38), (0.34, 0.14, 0.14)][int(rng.integers(4))]
    look, dark, steel = ("paint", main), ("composite", (0.10, 0.10, 0.11)), ("metal", (0.62, 0.63, 0.66))
    glow = ("lit", (1.0, 0.28, 0.12) if rng.random() < 0.6 and who.people == "engine" else (0.3, 0.85, 1.0), 3.0)

    def limb(a, b, ra, rb, bone, box=True):
        a, b = np.asarray(a, float), np.asarray(b, float)
        way = b - a
        h = float(np.linalg.norm(way))
        w = way / h
        z = np.array([0.0, 0.0, 1.0]) - w * w[2]
        z /= np.linalg.norm(z)
        m = np.eye(4)
        m[:3, 1], m[:3, 2], m[:3, 0], m[:3, 3] = w, z, np.cross(w, z), a
        o = Solid()
        o.tube([a, b], 0.018 * k, steel, 12)
        o.tube([a + z * 0.03 * k, b + z * 0.022 * k], 0.008 * k, steel, 8)
        if box:
            o.box((ra * 2 * k, h * 0.68, ra * 2.1 * k), look, 0.012 * k, (0, h * 0.50, -0.004), (rb / ra, rb / ra),
                  matrix=m)
            o.box((ra * 1.2 * k, h * 0.30, 0.012 * k), dark, 0.003 * k, (0, h * 0.5, ra * 0.95 * k), matrix=m)
        else:
            o.lathe([(ra * k, h * 0.16), (ra * 1.05 * k, h * 0.2), (rb * k, h * 0.84), (rb * 0.8 * k, h * 0.88)], look,
                    24, m)
        joint = np.eye(4)
        joint[:3, 1], joint[:3, 0], joint[:3, 2], joint[:3, 3] = m[:3, 0], -w, z, a
        o.lathe([(0, -0.044), (0.034, -0.044), (0.040, -0.036), (0.040, 0.036), (0.034, 0.044), (0, 0.044)], steel, 20,
                joint @ np.diag([k, k, k, 1.0]))
        who.fix(o, bone)

    for q in (".l", ".r"):
        m = 1 if q == ".l" else -1
        for n, e, ra, rb in (("arm", "fore", 0.050, 0.042), ("fore", "hand", 0.048, 0.036),
                             ("thigh", "shin", 0.072, 0.054), ("shin", "foot", 0.056, 0.044)):
            limb(J[AT[n + q]], J[AT[e + q]], ra, rb, n + q, n != "arm")
        o = Solid()
        h, g = J[AT["hand" + q]], who.grip["l" if m > 0 else "r"]
        w, z = g[:3, 2], g[:3, 1]
        o.box((0.05, 0.07, 0.07), dark, 0.01, (0, 0, -0.045), matrix=g @ np.diag([k, k, k, 1]))
        for i in (-1, 0, 1):
            a = h + (w * 0.07 + z * i * 0.026) * k
            o.tube([a, a + w * 0.045 * k, a + (w * 0.075 + np.array([-m * 0.02, -0.02, 0])) * k],
                   [0.012 * k, 0.011 * k, 0.008 * k], steel, 8)
        o.tube([h + (w * 0.03 + z * 0.03) * k, h + (w * 0.055 + z * 0.06) * k, h + (w * 0.085 + z * 0.055) * k],
               0.010 * k, steel, 8)
        who.fix(o, "hand" + q)
        o = Solid()
        f = J[AT["foot" + q]]
        o.box((0.10, 0.06, 0.24), look, 0.015, (0, -0.052, 0.045), (0.8, 0.7), (0, -0.02), matrix=place(f, size=k))
        o.box((0.105, 0.02, 0.25), ("rubber", (0.06, 0.06, 0.06)), 0.004, (0, -0.075, 0.045), matrix=place(f, size=k))
        who.fix(o, "foot" + q)
        o = Solid()
        a = J[AT["arm" + q]]
        o.ball(0.085 * k, look, tuple(a + np.array([m * 0.02, 0.015, 0]) * k), 12, 24, (1, 0.95, 1.1), -10, 90)
        o.box((0.05, 0.008, 0.09), ("paint", (0.80, 0.55, 0.10)), 0.002, (m * 0.03, 0.097, 0), matrix=place(a, size=k))
        who.fix(o, "arm" + q)
    o = Solid()
    o.box((0.25, 0.11, 0.17), look, 0.02, (0, 0.0, 0), (1.0, 0.9), matrix=place(J[0], size=k))
    who.fix(o, "hips")
    o = Solid()
    o.lathe([(0.075 + 0.012 * (i % 2), i * 0.018) for i in range(12)], ("rubber", (0.12, 0.12, 0.13)), 24,
            place(J[0] + (0, 0.05 * k, 0), size=k), 90.0)
    who.fix(o, "spine")
    o = Solid()
    p = place(J[2], size=k)
    o.box((0.33, 0.25, 0.22), look, 0.03, (0, 0.035, 0), (1.12, 0.92), matrix=p)
    o.box((0.20, 0.12, 0.03), dark, 0.008, (0, 0.05, 0.112), matrix=p)
    o.boxes([(x, 0.05, 0.128) for x in (-0.06, -0.02, 0.02, 0.06)], [(0.018, 0.07, 0.006)] * 4,
            ("grille", (0.4, 0.4, 0.42)), 0.001, matrix=p)
    o.box((0.05, 0.012, 0.01), glow, 0.002, (0.09, 0.125, 0.108), matrix=p)
    o.box((0.24, 0.20, 0.10), dark, 0.02, (0, 0.04, -0.14), matrix=p)
    for x in (-0.07, 0.07):
        o.lathe([(0.03, 0), (0.034, 0.01), (0.034, 0.16), (0.028, 0.17), (0.028, 0.14), (0, 0.14)], steel, 16,
                p @ place((x, 0.03, -0.18)))
    who.fix(o, "chest")
    o = Solid()
    b = place(J[AT["head"]], size=k)
    o.tube([J[AT["neck"]] - (0, 0.06 * k, 0), J[AT["head"]] + (0, 0.05 * k, 0)], 0.03 * k, steel, 14)
    if who.people == "borg":
        who.fix(o, "head")
        _kept(who, k, look, dark, steel, glow)
        return
    if rng.random() < 0.5:
        o.box((0.16, 0.15, 0.20), look, 0.025, (0, 0.11, 0.0), (0.85, 0.8), matrix=b)
        o.box((0.125, 0.05, 0.02), dark, 0.006, (0, 0.115, 0.095), matrix=b)
        o.box((0.10, 0.016, 0.01), glow, 0.003, (0, 0.115, 0.106), matrix=b)
    else:
        o.lathe([(0.05, 0.02), (0.085, 0.05), (0.09, 0.11), (0.07, 0.165), (0, 0.185)], look, 28, b)
        o.lathe([(0.044, 0), (0.044, 0.03), (0.036, 0.04), (0.034, 0.028)], steel, 24, b @ place(
            (0, 0.10, 0.075), pitch=90))
        o.ball(0.034, glow, (0, 0.10, 0.092), 10, 18,
               (1, 1, 0.4)) if False else o.disc(0.032 * k, glow, tuple((b @ (0, 0.10, 0.107, 1))[:3]), (0, 0, 1), 20)
    o.tube([(b @ (0.075, 0.14, -0.03, 1))[:3], (b @ (0.085, 0.27, -0.05, 1))[:3]], 0.004 * k, steel, 6)
    who.fix(o, "head")
    who.eyes = 1


def _kept(who, k, look, dark, steel, glow):
    """A borg's head: the face it had, cast in pale alloy, and plates round the back of it."""
    pale = np.array([(0.74, 0.74, 0.72), (0.66, 0.60, 0.50), (0.50, 0.53, 0.58)][int(who.rng.integers(3))])
    plan = faces.Plan(who.rng, bool(who.rng.random() < 0.5), 0.1)
    plan.freckles, plan.neck = 0.0, 0.92
    c = faces.build(who, plan, pale, iris=(0.25, 0.85, 1.0), k=k, metal=("paint", tuple(pale)), glow=2.0).c
    o, b = Solid(), place(c, size=k)
    o.ball(1.0, look, (0, 0.034, -0.030), 18, 28, (0.086, 0.088, 0.094), matrix=b)
    o.box((0.030, 0.012, 0.17), steel, 0.004, (0, 0.121, -0.022), (0.7, 0.9), matrix=b)
    for a in (-1, 1):
        o.lathe([(0.030, 0), (0.032, 0.008), (0.024, 0.016), (0, 0.016)], steel, 20,
                b @ place((a * 0.078, 0.004, -0.018), roll=-90 * a))
        o.box((0.006, 0.010, 0.050), glow, 0.002, (a * 0.087, 0.050, -0.030), matrix=b)
        o.tube([(b @ (a * 0.05, -0.075, -0.03, 1))[:3], (b @ (a * 0.055, -0.13, -0.05, 1))[:3],
                (b @ (a * 0.06, -0.20, -0.06, 1))[:3]], 0.009 * k, dark, 8)
    who.fix(o, "head")


def _chrome(who, torn=False):
    """Machines in somebody: an arm, an eye and the side of a head. torn: it's a machine that wore them."""
    J, k = who.joints, who.height / 1.8
    steel, dark = ("metal", (0.60, 0.62, 0.66)), ("composite", (0.08, 0.08, 0.09))
    glow = ("lit", (1.0, 0.16, 0.10) if torn else (0.35, 0.9, 1.0), 4.0 if torn else 2.6)
    side = "r" if torn or who.seed % 2 else "l"
    b = place(J[AT["head"]] + np.array([0.0, 0.110, 0.012]) * k, size=k)
    o, e = Solid(), 1 if J[AT["arm." + side]][0] > 0 else -1
    human = who.people.split("*")[0] in ("human", "patched")
    if human:
        o.lathe([(0.0, 0.0), (0.019, 0.0), (0.021, 0.006), (0.017, 0.014), (0.012, 0.014)], steel, 22,
                b @ place((e * 0.032, 0.006, 0.084), pitch=90, yaw=e * 8))
        o.disc(0.011 * k, glow, tuple((b @ (e * 0.0335, 0.006, 0.0995, 1))[:3]), (0, 0, 1), 18)
        o.boxes([(e * 0.074, 0.020, 0.020), (e * 0.078, 0.042, -0.018), (e * 0.072, -0.030, 0.012)],
                [(0.014, 0.030, 0.040), (0.014, 0.026, 0.050), (0.012, 0.020, 0.036)], steel, 0.003, matrix=b)
        o.boxes([(e * 0.0855, 0.042, -0.018 + 0.014 * i) for i in (-1, 0, 1)], [(0.002, 0.016, 0.005)] * 3, glow,
                0.0005, matrix=b)
    who.fix(o, "head")
    for s in ("l", "r") if torn else (side, ):
        a, h, m = J[AT["fore." + s]], J[AT["hand." + s]], 1 if s == "l" else -1
        g = who.grip[s]
        o, v = Solid(), h - a
        for r, x, y in ((0.034, 0.06, 0.50), (0.031, 0.54, 0.94)):  # (two sleeves, and what drives them between)
            o.tube([a + v * x, a + v * y], [(r + 0.012) * k, (r + 0.006) * k], steel, 18)
        o.tube([a + v * 0.48, a + v * 0.56], 0.043 * k, glow, 18)
        o.ball(0.050 * k, dark, tuple(a), 10, 16)
        who.fix(o, "fore." + s)
        o, w = Solid(), g[:3, 2]
        if who.palms:                                    # (all of the hand's a machine, down to its fingers)
            who.palms[s] = ("metal", (0.42, 0.44, 0.47), 4 if human else 3, 1.0)
        else:
            o.box((0.036, 0.078, 0.080), steel, 0.008, (0, 0, -0.045), (0.9, 0.9),
                  matrix=g @ np.diag([k * 1.25, k * 1.2, k * 1.2, 1]))
            o.boxes([(m * -0.024, y, -0.045) for y in (-0.02, 0.0, 0.02)], [(0.004, 0.006, 0.05)] * 3, dark, 0.001,
                    matrix=g @ np.diag([k * 1.25, k * 1.2, k * 1.2, 1]))
        o.tube([h - w * 0.01 * k, h + w * 0.02 * k], 0.034 * k, dark, 14)
        who.fix(o, "hand." + s)
    if torn:
        c = J[AT["chest"]]
        o = Solid()
        o.box((0.10, 0.13, 0.03), dark, 0.006, tuple(c + np.array([0.05, 0.03, 0.128]) * k), matrix=None)
        o.boxes([tuple(c + np.array([0.05, 0.03 + 0.03 * i, 0.146]) * k) for i in (-1, 0, 1)],
                [(0.07 * k, 0.008 * k, 0.006 * k)] * 3, glow, 0.001)
        who.fix(o, "chest")


def made(people, make=""):
    """What to call somebody who's been worked on, for make(): what they were born, and procibattle.robots' make."""
    return make if make in MADE else f"{people}*{make}" if make in PARTS and "*" not in people else people


_made = {}


ARMOUR = {  # power armour's plates, what's under and on them, and its lamps
    "human": ((0.62, 0.66, 0.70), (0.86, 0.42, 0.10), (0.35, 0.75, 1.0)),
    "patched": ((0.46, 0.38, 0.27), (0.60, 0.16, 0.10), (1.0, 0.55, 0.2)),
    "aumbrel": ((0.88, 0.87, 0.82), (0.72, 0.56, 0.24), (0.35, 1.0, 0.95)),
    "grown": ((0.20, 0.34, 0.20), (0.42, 0.16, 0.36), (0.6, 1.0, 0.35)),
    "cut": ((0.42, 0.40, 0.72), (0.22, 0.24, 0.50), (0.85, 0.5, 1.0)),
    "engine": ((0.26, 0.27, 0.29), (0.70, 0.10, 0.08), (1.0, 0.3, 0.15)),
    "robot": ((0.74, 0.75, 0.76), (0.86, 0.60, 0.12), (0.35, 0.85, 1.0)),
    "borg": ((0.20, 0.21, 0.24), (0.55, 0.56, 0.60), (0.35, 0.85, 1.0))
}


def _armour(who):
    """Plates over what it's wearing, each with its bone, and a pack with two jets."""
    plate, mark, lamp = ARMOUR[who.people]
    J, k = who.joints, who.height / 1.8
    main, trim, dark, lit = ("plating", plate), ("paint", mark), ("composite", (0.09, 0.09, 0.10)), ("lit", lamp, 2.6)
    steel, fat = ("metal", (0.52, 0.53, 0.56)), 0.022 * k

    def at(bone, p=(0.0, 0.0, 0.0)):
        return tuple(J[AT[bone]] + np.asarray(p, float) * k)

    def on(bone, go):
        s = Solid()
        go(s)
        who.fix(s, bone)

    def limb(s, a, b, ra, rb, share=(0.14, 0.90), look=main):  # a sleeve of plate from joint to joint
        a, b = np.asarray(a, float), np.asarray(b, float)
        v = b - a
        n = np.linalg.norm(v)
        z = v / n
        x = np.cross(z, (0.0, 0.0, 1.0))
        x = x / np.linalg.norm(x)
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, z, np.cross(x, z), a
        p, q = n * share[0], n * share[1]
        s.lathe([(ra * 0.86, p), (ra, p + 0.01), (ra * 1.04, p + (q - p) * 0.3), (rb, q - 0.01), (rb * 0.86, q)], look,
                14, m,
                40.0)
        s.lathe([(ra * 1.05, p + (q - p) * 0.18), (ra * 1.09, p + (q - p) * 0.20), (ra * 1.09, p + (q - p) * 0.27),
                 (ra * 1.05, p + (q - p) * 0.29)], trim, 14, m, 40.0)
        return m

    wide = abs(J[AT["arm.l"]][0])
    high = J[AT["neck"]][1] - J[AT["spine"]][1]

    def chest(s):
        c = J[AT["chest"]]
        y = J[AT["neck"]][1] - high * 0.36
        s.box((wide * 1.75, high * 0.60, 0.13 * k), main, fat, (0, y, c[2] + 0.135 * k), (0.88, 0.62), (0, -0.05 * k))
        s.boxes([(e * wide * 0.46, y + high * 0.06, c[2] + 0.205 * k) for e in (-1, 1)],
                [(wide * 0.70, high * 0.30, 0.03 * k)] * 2, main, 0.012 * k, (0.9, 0.7), (0, -0.018 * k))
        s.box((wide * 0.26, high * 0.12, 0.03 * k), lit, 0.004, (0, y - high * 0.05, c[2] + 0.205 * k))
        s.box((wide * 1.2, high * 0.14, 0.12 * k), trim, fat * 0.6, (0, y - high * 0.38, c[2] + 0.125 * k), (1.1, 1.0))
        s.lathe([(0.115 * k, 0), (0.15 * k, 0.0), (0.155 * k, 0.05 * k), (0.12 * k, 0.07 * k)], main, 22,
                place((0, J[AT["neck"]][1] - 0.035 * k, J[AT["neck"]][2] + 0.01 * k)), 40.0)
        z = c[2] - 0.20 * k  # what drives it, on its back
        s.box((wide * 1.35, high * 0.95, 0.17 * k), main, fat, (0, y - high * 0.05, z), (0.8, 0.8))
        s.box((wide * 0.6, high * 0.5, 0.05 * k), dark, 0.01, (0, y, z - 0.09 * k))
        s.boxes([(0, y + high * 0.12 * (i - 1), z - 0.115 * k) for i in range(3)], [(wide * 0.5, high * 0.03, 0.02)] *
                3, lit)
        for e in (-1, 1):
            m = place((e * wide * 0.62, y - high * 0.42, z - 0.03 * k), pitch=-12)
            s.lathe([(0.045 * k, 0), (0.062 * k, 0), (0.05 * k, 0.07 * k), (0.066 * k, 0.12 * k), (0.066 * k, 0.32 * k),
                     (0.03 * k, 0.37 * k), (0, 0.37 * k)], steel, 18, m)
            s.disc(0.046 * k, dark, (m @ (0, 0.012 * k, 0, 1))[:3], (0, -1, 0), 18)

    on("chest", chest)
    on("spine", lambda s: s.boxes([(0, J[AT["spine"]][1] + 0.05 * k * i, J[AT["spine"]][2] + 0.115 * k)
                                   for i in range(3)],
                                  [(wide * (0.85 + 0.12 * i), 0.042 * k, 0.05 * k) for i in range(3)],
                                  main if who.people != "cut" else trim, 0.008 * k))

    def hips(s):
        h = J[AT["hips"]]
        s.box((wide * 0.55, 0.15 * k, 0.05 * k), main, 0.012 * k, (0, h[1] - 0.03 * k, h[2] + 0.135 * k), (1.35, 1))
        for e in (-1, 1):
            s.box((0.06 * k, 0.17 * k, 0.17 * k), main, 0.015 * k, (e * wide * 0.98, h[1] - 0.02 * k, h[2]), (1, 0.9))
        s.box((wide * 1.7, 0.05 * k, 0.24 * k), trim, 0.012 * k, (0, h[1] + 0.075 * k, h[2]))

    on("hips", hips)
    for side, e in (("l", 1 if J[AT["arm.l"]][0] > 0 else -1), ("r", 1 if J[AT["arm.r"]][0] > 0 else -1)):
        a, f, h = (J[AT[b + side]] for b in ("arm.", "fore.", "hand."))

        def shoulder(s, a=a, f=f, e=e):
            s.ball(1.0, main, a + np.array([e * 0.035, 0.028, 0]) * k, 14, 22, (0.125 * k, 0.115 * k, 0.13 * k), 0, 112)
            s.lathe([(0.118 * k, 0), (0.132 * k, 0.004), (0.132 * k, 0.026 * k), (0.118 * k, 0.03 * k)], trim, 22,
                    place(a + np.array([e * 0.035, -0.02, 0]) * k), 40.0)
            limb(s, a, f, 0.078 * k, 0.068 * k, (0.42, 0.90))

        def fore(s, f=f, h=h):
            s.ball(0.066 * k, trim, f, 10, 14)
            limb(s, f, h, 0.074 * k, 0.060 * k, (0.16, 0.96))

        on("arm." + side, shoulder)
        on("fore." + side, fore)
        t, n, b = (J[AT[q + side]] for q in ("thigh.", "shin.", "foot."))

        def thigh(s, t=t, n=n):
            limb(s, t, n, 0.112 * k, 0.088 * k, (0.24, 0.86))

        def shin(s, n=n, b=b):
            s.box((0.13 * k, 0.13 * k, 0.07 * k), trim, 0.02 * k, (n[0], n[1] + 0.01 * k, n[2] + 0.075 * k), (0.8, 0.8))
            limb(s, n, b, 0.086 * k, 0.082 * k, (0.14, 0.92))
            s.box((0.10 * k, abs(n[1] - b[1]) * 0.6, 0.05 * k), main, 0.012 * k,
                  (n[0], n[1] * 0.45 + b[1] * 0.55, n[2] + 0.082 * k), (0.8, 1))

        def foot(s, b=b):
            s.box((0.135 * k, b[1] * 0.95, 0.30 * k), main, 0.02 * k, (b[0], b[1] * 0.52, b[2] + 0.055 * k),
                  (0.82, 0.72),
                  (0, -0.03 * k))
            s.box((0.15 * k, 0.035 * k, 0.32 * k), dark, 0.01 * k, (b[0], 0.018 * k, b[2] + 0.055 * k))

        on("thigh." + side, thigh)
        on("shin." + side, shin)
        on("foot." + side, foot)

    def head(s):
        c = J[AT["head"]] + np.array([0, 0.10, 0.015]) * k
        r = 0.148 * k
        s.ball(1.0, main, c + (0, 0.012 * k, -0.012 * k), 18, 26, (r, r * 1.10, r * 1.08))
        s.box((r * 1.55, r * 0.42, r * 0.7), dark, 0.02 * k, c + (0, 0.02 * k, r * 0.72), (0.9, 0.9))
        s.box((r * 1.30, r * 0.17, r * 0.7), lit, 0.004 * k, c + (0, 0.025 * k, r * 0.76))
        s.box((r * 0.95, r * 0.62, r * 0.5), main, 0.018 * k, c + (0, -0.62 * r, r * 0.72), (1.2, 0.9))
        s.box((r * 0.2, r * 0.5, r * 1.5), trim, 0.01 * k, c + (0, r * 1.02, -r * 0.1), (0.7, 0.8))
        for e in (-1, 1):
            s.lathe([(r * 0.42, 0), (r * 0.44, r * 0.12), (r * 0.26, r * 0.2), (0, r * 0.2)], trim, 18,
                    place(c + (e * r * 0.93, 0, 0), roll=-90 * e), 40.0)

    on("head", head)


def make(people="human", role="crew", seed=0, detail=1.0, hands=None):
    """A Person (see the module doc); the same one each time for the same words. hands: "fine" for hifi.hands',
    with nails and knuckles or proper gloves, or "plain"; None: fine ones at detail 1.0, where they're seen closely.
    (Machines, and crystal people, have hands of their own.)"""
    people, _, chrome = people.partition("*")
    if people not in PEOPLES + MADE or chrome not in ("", *PARTS):
        raise ValueError(f"unknown people {people!r}: use one of {PEOPLES}")
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}: use one of {ROLES}")
    if hands not in (None, "fine", "plain"):
        raise ValueError(f"unknown hands {hands!r}: use 'fine' or 'plain'")
    fine = hands == "fine" or hands is None and detail >= 0.9
    key = people, chrome, role, seed, round(detail, 2), fine
    if key not in _made:
        who = Person(people, role, seed, detail)
        who.fine = fine
        if people in ("human", "patched"):
            _human(who, people == "patched")
        else:
            {"aumbrel": _aumbrel, "grown": _grown, "cut": _cut}.get(people, _engine)(who)
        if chrome and role not in ("armour", "suit"):
            _chrome(who, chrome == "wolf")
        if role == "armour":
            _armour(who)
        _made[key] = who.done()
    return _made[key]
