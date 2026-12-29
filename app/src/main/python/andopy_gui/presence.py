"""Friends as they are: somebody in a headset has a head that looks about and hands that do things, and the others see
them do it. For games played over andopy_gui.net.

    row = presence.tell(stage, feet)          # what to send, a dozen times a second: a short list, or None
    room.send(["me", ..., row], key="me")

    them = presence.Seen()                    # one for each friend
    them.heard(row)                           # what came: checked, and ValueError if it's nonsense
    them.step(dt)                             # each frame: it goes smoothly from one to the next
    if them.here:                             # (it's a while since they sent any: they've taken the headset off)
        placed = presence.pose(rig, "walk", t, them)       # a procgen.Rig of a figure, that does as they do
        rig.draw(r, procgen.yaw_matrix(*feet, them.facing), placed=placed)
        presence.person(who, "walk", t, them)                      # ... or a pose for one of hifi.people's
        them.hand(0, feet), them.head(feet)   # where they are in the world: 4x4 matrices, as hifi.people has them

A row is all in metres from the feet: the head, then either hand or None for one that isn't tracked. A place is three
numbers of millimetres, and a turn four of thousandths (a quaternion).
"""
import math

import numpy as np

__all__ = ["tell", "Seen", "pose", "person", "crouch", "SHAPES", "EYE"]

SHAPES = ("open", "fist", "point")
FLIP = np.diag([-1.0, 1.0, -1.0, 1.0])                   # from a headset's axes to a model's
EYE = 1.65                                               # how high a standing player's eyes are
STRAIGHT = 0.7                                           # how much an elbow goes where the wrist's straight
LOST = 1.5                                               # seconds without a word till a figure's on its own again
FAR = 2.6                                                # metres: nobody's hand is further from their feet


def quat(R):
    """A rotation as (x, y, z, w)."""
    t = float(np.trace(R))
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s, s / 4
    else:
        i = int(np.argmax(np.diag(R)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(max(1e-12, 1.0 + R[i, i] - R[j, j] - R[k, k])) * 2
        q = [0.0] * 4
        q[i], q[j], q[k], q[3] = s / 4, (R[j, i] + R[i, j]) / s, (R[k, i] + R[i, k]) / s, (R[k, j] - R[j, k]) / s
    q = np.array(q, float)
    return q / np.linalg.norm(q)


def turned(q):
    """(x, y, z, w) as a rotation."""
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _row(m, feet):
    return [int(round(v)) for v in (*((m[:3, 3] - feet) * 1000), *(quat(m[:3, :3]) * 1000))]


def tell(stage, feet, world=None):
    """Where the player's head and hands are, to send: None without a headset, or with its picture on a screen.
    world: from the headset's room to the game's (stage.world.origin, if that's the whole of it)."""
    if stage is None or not stage.world.on:
        return None
    W, feet = np.asarray(stage.world.origin if world is None else world, float), np.asarray(feet, float)
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = stage.head.R, stage.head.p
    out = [_row(W @ m @ FLIP, feet)]
    for h in stage.hands:
        if not h.here:
            out.append(None)
            continue
        m[:3, :3], m[:3, 3] = h.aim.R, h.grip.p
        shape = {"hold": "fist"}.get(h.shape, h.shape)
        row = _row(W @ m @ FLIP, feet)
        out.append(row + [SHAPES.index(shape) if shape in SHAPES else 0] if max(map(abs, row[:3])) < FAR * 1000
                   else None)
    return out


def _read(row, n):
    if type(row) is not list or len(row) != n or any(type(v) is not int for v in row):
        raise ValueError("not a head or a hand")
    p, q = np.array(row[:3], float) / 1000, np.array(row[3:7], float) / 1000
    if max(abs(p)) > FAR or not 0.5 < float(np.linalg.norm(q)) < 2.0:
        raise ValueError("that's nowhere a head or a hand could be")
    return p, q / np.linalg.norm(q)


class Seen:
    """See the module's doc. shapes: how either hand is."""

    def __init__(self):
        self.now, self.to = [None] * 3, [None] * 3       # head, left, right: (place, quaternion)
        self.shapes, self.age = ["open", "open"], 99.0
        self.facing = 0.0                                # which way their body is, in degrees

    here = property(lambda self: self.age < LOST and self.now[0] is not None)

    def heard(self, row):
        if row is None:
            self.age = 99.0
            return
        if type(row) is not list or len(row) != 3:
            raise ValueError("not a head and two hands")
        got = [_read(row[0], 7)] + [None if r is None else _read(r, 8) for r in row[1:]]
        shapes = [self.shapes[i] if r is None else SHAPES[max(0, min(2, r[7]))] for i, r in enumerate(row[1:])]
        new = not self.here
        self.to, self.shapes, self.age = got, shapes, 0.0
        if new:
            self.now = list(got)
            self.facing = self.looks()[0]

    def step(self, dt):
        self.age += dt
        k = min(1.0, dt * 14.0)
        for i, to in enumerate(self.to):
            now = self.now[i]
            if to is None or now is None:
                self.now[i] = to
                continue
            q = now[1] if now[1] @ to[1] >= 0 else -now[1]
            q = q + (to[1] - q) * k
            self.now[i] = now[0] + (to[0] - now[0]) * k, q / max(1e-6, float(np.linalg.norm(q)))
        if self.now[0] is not None:                      # (a head turns a good way before the rest does)
            turn = (self.looks()[0] - self.facing + 180.0) % 360.0 - 180.0
            if abs(turn) > 40.0:
                self.facing += (turn - math.copysign(40.0, turn)) * min(1.0, dt * 8.0)

    def _at(self, i, feet):
        if self.now[i] is None:
            return None
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = turned(self.now[i][1]), self.now[i][0] + np.asarray(feet, float)
        return m

    def head(self, feet=(0, 0, 0)):
        """Their eyes: +Z ahead, +Y up."""
        return self._at(0, feet)

    def hand(self, side, feet=(0, 0, 0)):
        """0 the left one, 1 the right: +Z ahead along the fingers, +Y to the thumb; or None."""
        return self._at(1 + side, feet)

    def looks(self):
        """(yaw, pitch) of their eyes, in degrees."""
        z = turned(self.now[0][1])[:, 2]
        return math.degrees(math.atan2(z[0], z[2])), math.degrees(math.asin(max(-1.0, min(1.0, float(z[1])))))


# --------------------------------------------------------------------------- figures (procibattle.figure) that do it

def _between(a, b):
    """The least turn that takes one way to another."""
    a, b = a / max(1e-9, np.linalg.norm(a)), b / max(1e-9, np.linalg.norm(b))
    v, c = np.cross(a, b), float(a @ b)
    if c < -0.9999:                                      # (right about: any way round)
        v = np.cross(a, (1.0, 0.0, 0.0) if abs(a[0]) < 0.9 else (0.0, 1.0, 0.0))
        v = v / np.linalg.norm(v)
        return 2.0 * np.outer(v, v) - np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1.0 + c)


class _Body:
    """The parts of a figure where they are, and what hangs from what."""

    def __init__(self, places, parts):
        self.at = {n: np.array(m, float) for n, m in places.items()}
        self.under = {}                                  # {a part: it, and all that hangs from it}
        for n in parts:
            k = n
            while k is not None:
                self.under.setdefault(k, []).append(n)
                k = parts[k].parent

    def put(self, name, to):
        """A part to another place, and all that hangs from it goes along."""
        by = to @ np.linalg.inv(self.at[name])
        for n in self.under[name]:
            self.at[n] = by @ self.at[n]

    def turn(self, name, R):
        """Turns one, about where it hangs from."""
        m = self.at[name].copy()
        m[:3, :3] = R @ m[:3, :3]
        self.put(name, m)

    def reach(self, upper, lower, end, goal, bend):
        """An arm or a leg, so that its end is at a place or as near as it goes. bend: where the elbow or knee goes."""
        s, e, h = (self.at[n][:3, 3].copy() for n in (upper, lower, end))
        one, two = float(np.linalg.norm(e - s)), float(np.linalg.norm(h - e))
        way = goal - s
        d = max(abs(one - two) + 1e-3, min((one + two) * 0.998, float(np.linalg.norm(way))))
        way = way / max(1e-9, float(np.linalg.norm(way)))
        out = bend - way * float(bend @ way)
        out = out / max(1e-9, float(np.linalg.norm(out)))
        a = (one * one - two * two + d * d) / (2 * d)
        knee = s + way * a + out * math.sqrt(max(0.0, one * one - a * a))
        self.turn(upper, _between(e - s, knee - s))
        self.turn(lower, _between(self.at[end][:3, 3] - self.at[lower][:3, 3], s + way * d - knee))


BONES = ("head", "hips", "upper_arm_l", "lower_arm_l", "hand_l", "upper_leg_l", "lower_leg_l", "foot_l")


def pose(rig, clip, t, them):
    """The parts of a figure (a procgen.Rig) at a time of a clip, with its head and hands where a friend (a Seen) has
    theirs: for rig.draw(r, matrix, placed=...), with a matrix of their feet turned by them.facing. A model that's no
    figure just does the clip."""
    frame = rig.frame(clip, t)
    places = rig.matrices(frame)
    if not them.here or any(b not in places for b in BONES):
        return places
    body = _Body(places, frame.parts)
    still = rig.matrices()
    eyes = rig.model.meta.get("sockets", {}).get("eyes")
    eye = float((still[eyes["part"]] @ (*eyes["pos"], 1.0))[1]) if eyes and eyes["part"] in still else \
        float(still["head"][1, 3]) * 1.06
    k = eye / EYE                                        # (a figure that's smaller does it all smaller)
    a = math.radians(-them.facing)
    back = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    head = them.head()
    down = min(0.42 * eye, max(0.0, (EYE - head[1, 3]) * k))
    if down > 0.02:                                      # they crouch: the knees bend, and the feet stay
        feet = {s: body.at["foot_" + s].copy() for s in "lr"}
        hips = body.at["hips"].copy()
        hips[1, 3] -= down
        body.put("hips", hips)
        for s in "lr":
            body.reach("upper_leg_" + s, "lower_leg_" + s, "foot_" + s, feet[s][:3, 3],
                       np.array([0.15 if s == "l" else -0.15, 0.0, 1.0]))
            body.put("foot_" + s, feet[s])
    R = back @ head[:3, :3]
    m = body.at["head"].copy()
    m[:3, :3] = R
    if R[2, 2] > -0.2:                                   # (a neck goes no further round)
        body.put("head", m)
    for side, s in enumerate("lr"):
        h = them.hand(side)
        if h is None:
            continue
        # (as far from the eyes as theirs are: that's what looks right whoever they are)
        goal = back @ (h[:3, 3] - head[:3, 3]) * k + np.array([0.0, eye - down, 0.0])
        out = 0.5 if s == "l" else -0.5
        body.reach("upper_arm_" + s, "lower_arm_" + s, "hand_" + s, goal, np.array([out, -1.0, -0.35]))
        H, m = back @ h[:3, :3], body.at["hand_" + s].copy()
        m[:3, :3] = np.stack([H[:, 0], -H[:, 2], H[:, 1]], 1)            # (a figure's fingers hang down, thumb ahead)
        body.put("hand_" + s, m)
    return body.at


# --------------------------------------------------------------------------- and people (procibattle.hifi.people)

def crouch(who, pose, by):
    """Lowers somebody by so many metres: their knees bend, and their feet stay where they are."""
    from procibattle.hifi import people
    A = people.AT
    ends = {s: who.joint(pose, "foot." + s) for s in "lr"}
    low = min(by, 0.52 * who.height / 1.8)
    legs = [A[n + s] for n in ("thigh.", "shin.", "foot.") for s in "lr"]
    rest = [i for i in range(len(pose)) if i not in legs]
    pose[rest, 1, 3] -= low
    J = who.joints
    for s in "lr":
        t, k, f = (A[n + s] for n in ("thigh.", "shin.", "foot."))
        hip = who.joint(pose, "thigh." + s) - (0.0, low, 0.0)
        one, two = np.linalg.norm(J[k] - J[t]), np.linalg.norm(J[f] - J[k])
        way = ends[s] - hip
        d = min(float(np.linalg.norm(way)), (one + two) * 0.999)
        way = way / max(1e-6, np.linalg.norm(way))
        out = np.array([0.18 if s == "l" else -0.18, 0.0, 1.0])          # where a knee goes
        out = out - way * (out @ way)
        out /= np.linalg.norm(out)
        a = (one ** 2 - two ** 2 + d * d) / (2 * d)
        knee = hip + way * a + out * math.sqrt(max(0.0, one ** 2 - a * a))
        for i, at, to, p in ((t, hip, knee, J[k] - J[t]), (k, knee, hip + way * d, J[f] - J[k])):
            r = people._along(to - at, out) @ people._along(p, np.array([0.0, 0.0, 1.0])).T
            pose[i, :, :3], pose[i, :, 3] = r, at - r @ J[i]
    return pose


def person(who, clip, t, them, speed=None):
    """The same for one of hifi.people's: a pose, to be drawn where their feet are, turned by them.facing."""
    k = who.eye[1] / EYE
    yaw, pitch = them.looks()
    turn = math.radians((yaw - them.facing + 180.0) % 360.0 - 180.0)
    pose_ = np.array(who.pose(clip, t, speed, (turn, math.radians(max(-50.0, min(50.0, pitch))))))
    a = math.radians(-them.facing)
    back = np.eye(4)
    back[:3, :3] = [[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]]
    head = back @ them.head()
    down = (EYE - head[1, 3]) * k
    if down > 0.03:
        pose_ = crouch(who, pose_, down)
    for i, side in enumerate("lr"):
        h = them.hand(i)
        if h is not None:
            m = back @ h
            m[:3, 3] = (m[:3, 3] - head[:3, 3]) * k + (0.0, who.eye[1] - max(0.0, down), who.eye[2])
            pose_ = who.grasp(pose_, side, m, STRAIGHT)
    return pose_
