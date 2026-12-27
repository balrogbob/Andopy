"""Heads for the high-detail people: skulls, eyes, noses, mouths, ears, brows, hair and beards.

    plan = Plan(rng, female)                            # what a face is like: its numbers, all of them to be changed
    build(who, plan, skin, hair, iris)                  # puts it on a people.Person, at whatever detail that has

A head is a grid of lines from the crown to the neck, closer together where the face is, laid on a skull that is drawn
by its outlines (LINES); the face is raised on that. Eyes, lips, brows, nostrils and ears are pieces of their own, with
their own edges, so that all of them are there and in shape however few points the rest has.

Everything's in metres on a head whose middle is 0, for somebody 1.8 m tall: X to its left, Y up, Z ahead.
"""
import math

import numpy as np

# down the head, line by line: the front (y, z), the side (x, y, z), the back (y, z), how square it is ahead, behind
LINES = np.array([
    (0.1130, -0.0050, 0.0000, 0.1130, -0.0050, 0.1130, -0.0050, 2.00, 2.0),  # 0 the crown
    (0.1040, 0.0390, 0.0420, 0.1030, -0.0090, 0.1030, -0.0500, 2.10, 2.1),
    (0.0850, 0.0680, 0.0620, 0.0840, -0.0120, 0.0820, -0.0820, 2.25, 2.1),
    (0.0600, 0.0830, 0.0725, 0.0600, -0.0140, 0.0550, -0.1010, 2.40, 2.1),  # the forehead
    (0.0320, 0.0895, 0.0755, 0.0340, -0.0140, 0.0300, -0.1070, 2.45, 2.1),  # the brow
    (0.0060, 0.0855, 0.0730, 0.0060, -0.0120, 0.0020, -0.1040, 2.40, 2.1),  # the eyes
    (-0.0300, 0.0845, 0.0690, -0.0270, -0.0100, -0.0350, -0.0900, 2.15, 2.1),  # under the nose
    (-0.0580, 0.0835, 0.0635, -0.0500, -0.0080, -0.0600, -0.0780, 1.95, 2.1),  # the mouth
    (-0.0775, 0.0775, 0.0590, -0.0630, -0.0080, -0.0740, -0.0730, 1.85, 2.1),  # over the chin
    (-0.0940, 0.0810, 0.0560, -0.0720, -0.0100, -0.0810, -0.0710, 1.80, 2.1),  # the chin
    (-0.1070, 0.0730, 0.0530, -0.0790, -0.0130, -0.0870, -0.0710, 1.80, 2.1),
    (-0.1130, 0.0520, 0.0505, -0.0860, -0.0160, -0.0940, -0.0710, 1.95, 2.0),  # under it
    (-0.1200, 0.0350, 0.0505, -0.0990, -0.0190, -0.1050, -0.0720, 2.00, 2.0),  # the neck
    (-0.1520, 0.0280, 0.0525, -0.1480, -0.0240, -0.1500, -0.0780, 2.00, 2.0),
    (-0.1950, 0.0120, 0.0440, -0.1930, -0.0310, -0.1930, -0.0740, 2.00, 2.0),
])
EYE = 0.0060  # how high the eyes are
STYLES = ("none", "buzz", "short", "receding", "swept", "curly", "afro", "crest", "bob", "long", "tail", "bun")
DOWN = ("bob", "long")  # (hair that hangs)
BEARDS = ("", "stubble", "moustache", "goatee", "short", "full")


def _soft(a, b, v):
    t = np.clip((v - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _bump(x, y, at, r):
    """1 at a place on the face, and less round it (r: how far across, how far up)."""
    return np.exp(-((x - at[0]) / r[0])**2 - ((y - at[1]) / r[1])**2)


def _over(a, b, k):
    """The greater of two, run into one another."""
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.maximum(a, b) + h * h * k * 0.25


class Plan:
    """What a face is like. Lengths are metres, or shares of what's usual (1.0)."""

    def __init__(self, rng, female=False, age=None, broad=0.0):
        def some(mean, by, most=2.0):
            return float(mean + by * np.clip(rng.normal(), -most, most))

        f = 1.0 if female else 0.0
        self.female, self.age = female, float(rng.beta(1.6, 2.4)) if age is None else age
        self.wide = some(1.0 - 0.035 * f, 0.028)  # the whole of it
        self.tall = some(0.955 - 0.015 * f, 0.026)  # (the face, from the eyes down)
        self.jaw = some(1.02 - 0.10 * f, 0.055)
        self.chin, self.point = some(0.0010 - 0.0015 * f, 0.0022), some(0.0 + 0.3 * f, 0.5)  # ahead; how narrow
        self.cheek, self.hollow = some(0.0026 + 0.0008 * f, 0.0012), max(0.0, some(0.0014, 0.0014))
        self.plump = max(0.0, some(0.0005, 0.0024))
        self.ridge = max(0.0, some(0.0030 - 0.0024 * f, 0.0010))  # over the eyes
        self.slope = some(-0.002 + 0.002 * f, 0.003)  # of the forehead
        self.eye_far, self.eye_wide = some(0.0318, 0.0010), some(0.0148 + 0.0004 * f, 0.0006)
        self.eye_up, self.eye_low = some(0.0059 + 0.0007 * f, 0.0006), some(0.0044, 0.0004)
        self.tilt, self.deep, self.fold = some(0.0008 + 0.0005 * f, 0.0008), some(0.0, 0.0012), some(0.6, 0.45)
        self.bridge, self.hump = some(0.0050 - 0.0008 * f - 0.0022 * broad, 0.0013), some(0.0002, 0.0010)
        self.nose, self.nose_low = some(0.0205 - 0.0018 * f - 0.0015 * broad, 0.0018), some(-0.0345, 0.0018)
        self.nose_wide, self.nose_up = some(0.96 - 0.06 * f + 0.20 * broad, 0.06), some(0.0004 + 0.0006 * f, 0.0012)
        self.mouth, self.mouth_at = some(0.0252 - 0.0014 * f, 0.0015), some(-0.0590, 0.0014)
        self.lips = max(0.55, some(0.90 + 0.16 * f + 0.35 * broad, 0.13))
        self.smile, self.bow = some(0.0006, 0.0010), some(1.0, 0.35)
        self.brow, self.brow_up = max(0.55, some(1.05 - 0.27 * f, 0.18)), some(0.0 + 0.0022 * f, 0.0012)
        self.arch = some(0.0030 + 0.0022 * f, 0.0014)
        self.ear, self.ear_out = some(1.0 - 0.05 * f, 0.06), some(24.0, 5.0)
        self.crook = some(0.0, 0.0007)  # no face is the same on both sides
        self.neck = 0.86 if female else some(1.06, 0.05)
        self.freckles = float(max(0.0, rng.uniform(-1.2, 1.0))) if broad < 0.4 else 0.0
        self.beard, self.style = "", "short"
        self.long, self.back, self.point_ear, self.big_eye, self.dark_eye = 0.0, 0.0, 0.0, 1.0, False


class Head:
    """A plan's shape: the skull's lines, and the face on it."""

    def __init__(self, plan):
        self.plan = p = plan
        L = LINES.copy()
        for i, much in ((5, 0.3), (6, 0.65), (7, 0.9), (8, 1.0), (9, 1.05), (10, 1.0), (11, 0.7)):
            L[i, 2] *= 1.0 + (p.jaw - 1.0) * much
        L[1:12, 2] *= p.wide
        for i in range(12, 15):  # the neck
            L[i, 2] *= p.neck
            mid = (L[i, 1] + L[i, 6]) / 2
            L[i, 1], L[i, 6] = mid + (L[i, 1] - mid) * p.neck, mid + (L[i, 6] - mid) * p.neck
        for i, much in ((8, 0.4), (9, 1.0), (10, 0.9), (11, 0.3)):
            L[i, 1] += p.chin * much
            L[i, 7] -= 0.14 * p.point * much
        L[1:4, 1] += p.slope * np.array([1.0, 0.9, 0.5])
        for i in range(6, 12):  # a longer or a shorter face
            for j in (0, 3):
                L[i, j] = EYE + (L[i, j] - EYE) * (p.tall if j == 0 else 1.0 + (p.tall - 1.0) * 0.5)
        if p.long:  # a skull that goes far back
            for i, up, far in ((0, 0.012, -0.010), (1, 0.024, -0.050), (2, 0.026, -0.072), (3, 0.018, -0.070),
                               (4, 0.006, -0.046), (5, 0.0, -0.022), (6, 0.0, -0.006)):
                L[i, 5] += up * p.long
                L[i, 6] += far * p.long
                L[i, 3] += up * 0.4 * p.long
                L[i, 4] += far * 0.35 * p.long
                L[i, 0] += up * 0.3 * p.long
        self.lines = L
        self.mouth_at = EYE + (p.mouth_at - EYE) * p.tall
        self.nose_low = EYE + (p.nose_low - EYE) * p.tall

    def _line(self, s):
        """The skull's outlines between two of LINES."""
        L = self.lines
        s = np.clip(np.asarray(s, float), 0, len(L) - 1)
        i = np.minimum(s.astype(int), len(L) - 2)
        t = (s - i)[..., None]
        a, b, c, d = L[np.maximum(i - 1, 0)], L[i], L[i + 1], L[np.minimum(i + 2, len(L) - 1)]
        return 0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t**3)

    def skull(self, s, a):
        """Where a line down (0 to 14) and an angle from straight ahead (to its left) meet: (..., 3)."""
        s, a = np.broadcast_arrays(np.asarray(s, float), np.asarray(a, float))
        L = self._line(s)
        S, C = np.sin(a), np.cos(a)
        n = np.where(C >= 0, L[..., 7], L[..., 8])
        r = (np.abs(S)**n + np.abs(C)**n)**(-1.0 / n)
        S, C = S * r, C * r
        ahead, f = C >= 0, np.abs(C)
        y = L[..., 3] + (np.where(ahead, L[..., 0], L[..., 5]) - L[..., 3]) * f
        z = L[..., 4] + (np.where(ahead, L[..., 1], L[..., 6]) - L[..., 4]) * f
        return np.stack([L[..., 2] * S, y, z], -1)

    def lids(self, t):
        """How high an eye's upper and lower lids are, from its inner corner (-1) to its outer one (1)."""
        p = self.plan
        t = np.clip(t, -1.0, 1.0)
        top = np.maximum(1.0 - np.abs(t)**2.2, 0.0)**0.80 * (1.0 - 0.10 * t)
        low = np.maximum(1.0 - np.abs(t)**2.4, 0.0)**0.85 * (1.0 + 0.12 * t)
        mid = EYE + p.tilt * t
        return mid + p.eye_up * p.big_eye * top, mid - p.eye_low * p.big_eye * low

    def ball(self, x, y, out=0.0):
        """How far ahead the eyeball is (x: from the eye's middle, outwards)."""
        r = 0.0170 * self.plan.big_eye
        z = 0.0785 - self.plan.deep - 0.012 * (self.plan.big_eye - 1.0)
        return z - r + np.sqrt(np.maximum((r + out)**2 - (x - 0.0012)**2 - (y - EYE)**2, 1e-9))

    def face(self, x, y, z, cell=0.0015):
        """How far ahead the skin is, where the skull is z. cell: how close the points are together."""
        p, ax = self.plan, np.abs(x)
        on = _soft(-0.005, 0.030, z)  # (only the front)
        d = p.ridge * _bump(ax, y, (0.027, 0.0265), (0.024, 0.0085)) + 0.4 * p.ridge * _bump(x, y, (0, 0.028), (
            0.016, 0.010))
        d += p.cheek * _bump(ax, y, (0.045, -0.017), (0.018, 0.013))
        d += p.plump * _bump(ax, y, (0.040, -0.042), (0.024, 0.022))
        d -= (p.hollow + 0.0016 * p.age) * _bump(ax, y, (0.049, -0.046), (0.013, 0.018))
        d += 0.0030 * _bump(x, y, (0, self.mouth_at), (0.026, 0.018))
        ex = p.eye_far
        d -= 0.0072 * _bump(ax, y, (ex - 0.002, EYE + 0.003), (0.0195 * p.big_eye, 0.0135 * p.big_eye))
        d -= (0.0003 + 0.0014 * p.age) * _bump(ax, y, (ex - 0.006, EYE - 0.0155), (0.012, 0.004))
        d += (0.0002 + 0.0013 * p.age) * _bump(ax, y, (ex, EYE - 0.0105), (0.012, 0.0032))
        # the nose: a ridge that widens and rises to its tip, wings, and an end to it underneath
        top, low = EYE + 0.008, self.nose_low
        t = np.clip((top - y) / (top - low - 0.008), 0.0, 1.35)
        rise = p.bridge + (p.nose - p.bridge) * np.minimum(t, 1.0)**1.25 + p.hump * np.sin(np.pi * np.clip(t, 0, 1))
        rise = rise * _soft(top + 0.017, top - 0.004, y)
        wide = (0.0072 + 0.0040 * np.minimum(t, 1.0)**1.5) * (0.6 + 0.4 * p.nose_wide)
        nx = x - p.crook * np.minimum(t, 1.0)
        n = rise * np.exp(-(np.abs(nx) / wide)**2.1)
        wing = np.array([0.0122 * p.nose_wide, low + 0.0052])
        n = _over(n, 0.0118 * np.exp(-((np.abs(nx) - wing[0]) / (0.0058 * p.nose_wide))**2 -
                                      ((y - wing[1]) / 0.0062)**2),
                  0.004)
        n += 0.0014 * _bump(nx, y, (0, low + 0.0095 + p.nose_up), (0.0075 * p.nose_wide, 0.0060))
        end = low - 0.0008 - p.nose_up * 0.8 * np.exp(-(nx / 0.008)**2) + 0.0034 * (nx / 0.0155)**2
        d += n * _soft(end - 0.0014 - cell * 0.35, end + 0.0056, y)
        # what's under it, and the fold from its wings to round the mouth
        my = self.mouth_at
        d += (0.0010 * _bump(ax, y, (0.0052, (low + my) / 2 + 0.002), (0.0026, 0.008)) -
              0.0011 * _bump(x, y, (0, (low + my) / 2 + 0.002), (0.0028, 0.008)))
        a, b = np.array([0.0185 * p.nose_wide, low + 0.006]), np.array([p.mouth + 0.0085, my - 0.004])
        g = b - a
        u = np.clip(((ax - a[0]) * g[0] + (y - a[1]) * g[1]) / (g @ g), 0, 1)
        far = np.hypot(ax - a[0] - g[0] * u, y - a[1] - g[1] * u)
        d -= (0.0005 + 0.0021 * p.age) * np.exp(-(far / 0.0030)**2)
        d -= 0.0016 * _bump(ax, y, (p.mouth + 0.002, my), (0.0035, 0.004))  # its corners
        d -= 0.0022 * np.exp(-((y - my) / 0.0026)**2) * _soft(p.mouth + 0.003, p.mouth - 0.004, ax)
        lines = 0.0009 * max(0.0, p.age - 0.35) * np.sin(y * 760.0) * _soft(0.040, 0.046, y) * _soft(0.078, 0.066, y)
        z = z + (d + lines * _soft(0.05, 0.03, ax)) * on
        # lids over the eyeballs, and the eyes open between them
        e = ax - ex
        lid = self.ball(e, y, 0.0019)
        round_ = (e * e / (0.0205 * p.big_eye)**2 + (y - EYE)**2 / (0.0150 * p.big_eye)**2)
        z = z + (_over(z, lid, 0.0045) - z) * _soft(1.15, 0.75, round_)
        up, down = self.lids(e / p.eye_wide)
        z = z - 0.0014 * p.fold * np.exp(-((y - up - 0.0036) / 0.0013)**2) * _soft(1.05, 0.7, np.abs(e) / p.eye_wide)
        ease = 0.30 * cell
        open_ = (np.abs(e) < p.eye_wide + ease) & (y < up + ease) & (y > down - ease)
        return np.where(open_, self.ball(e, y) - 0.0016 - cell * 0.35, z)


def _spread(n, dense):
    """n + 1 places from 0 to 1, close together where dense(places) is great."""
    t = np.linspace(0, 1, 2001)
    d = dense(t)
    c = np.concatenate([[0.0], np.cumsum((d[1:] + d[:-1]) / 2)])
    return np.interp(np.linspace(0, c[-1], n + 1), c, t)


def _grid(rows, cols, close=False):
    """Triangles between rows of points; close: the last column meets the first."""
    n = cols if close else cols - 1
    i, j = np.meshgrid(np.arange(rows - 1), np.arange(n), indexing="ij")
    a, b = i * cols + j, i * cols + (j + 1) % cols
    c, d = a + cols, b + cols
    return np.concatenate([np.stack([a, c, b], -1).reshape(-1, 3), np.stack([b, c, d], -1).reshape(-1, 3)])


def _normals(pos, idx, out=None):
    """Every point's normal. out: roughly which way they go (the triangles are turned to it)."""
    t = pos[idx]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    if out is not None:
        back = (n * out[idx].mean(1)).sum(1) < 0
        idx = np.where(back[:, None], idx[:, ::-1], idx)
        n = np.where(back[:, None], -n, n)
    s = np.zeros_like(pos)
    for k in range(3):
        np.add.at(s, idx[:, k], n)
    return s / np.maximum(np.linalg.norm(s, axis=1, keepdims=True), 1e-12), idx


class _Work:
    """A head as it's put together."""

    def __init__(self, who, plan, skin, hair, iris, k):
        self.who, self.head, self.plan, self.k = who, Head(plan), plan, k
        self.skin, self.hair, self.iris = np.asarray(skin, float), np.asarray(hair, float), np.asarray(iris, float)
        self.c = who.joints[who.index["head"]] + np.array([0.0, 0.110, 0.012]) * k
        d = who.detail
        self.level = 2 if d > 0.6 else 1 if d > 0.3 else 0
        self.rng = np.random.default_rng(int(who.rng.integers(1 << 31)))

    def add(self, pos, idx, look, tint, nor=None, out=None, open_=None, hang=False):
        """A piece of it. hang: it hangs, and goes with the shoulders lower down."""
        if nor is None:
            nor, idx = _normals(pos, idx, out)
        n, at = len(pos), self.who.index
        bones, weights = np.zeros((n, 4)), np.zeros((n, 4))
        y = pos[:, 1]
        w = _soft(0.075, 0.180, -y) * 0.6 if hang else _soft(0.085, 0.150, -y)
        bones[:, 0], bones[:, 1] = at["head"], at["chest" if hang else "neck"]
        weights[:, 0], weights[:, 1] = 1.0 - w, w
        m = dict(pos=self.c + pos * self.k, nor=nor, idx=idx, bones=bones, weights=weights,
                 open=np.ones(n) if open_ is None else open_)
        self.who.add(m, look, np.clip(np.broadcast_to(tint, (n, 3)), 0.0, 1.0))

    # ------------------------------------------------------------------ the skin
    def skull(self, look=None, over=None):
        H, p = self.head, self.plan
        rows, half = ((24, 13), (46, 27), (104, 58))[self.level]
        t = _spread(rows, lambda t: 0.45 + 1.7 * np.exp(-(((t * 14 - 6.0) / 2.6)**4)) + 1.2 * np.exp(
            -((t * 14 - 5.0) / 0.55)**2) + 1.1 * np.exp(-((t * 14 - 6.2) / 0.40)**2)) * 14.0
        a = _spread(half, lambda t: 0.40 + 1.9 * np.exp(-((t * 180.0 / 47.0)**4))) * math.pi
        a = np.concatenate([a, 2 * math.pi - a[-2:0:-1]])
        cols, rows = len(a), rows + 1
        P = H.skull(t[:, None], a[None])
        self.cell = cell = 0.0125 / (1, 2.05, 4.6)[self.level]
        front = (np.cos(a)[None] > 0.1) & (t[:, None] > 2.0) & (t[:, None] < 10.5)
        P[..., 2] = np.where(front, H.face(P[..., 0], P[..., 1], P[..., 2], cell), P[..., 2])
        pos = P.reshape(-1, 3)
        idx = _grid(rows, cols, True)
        idx = idx[(pos[idx[:, 0]] != pos[idx[:, 1]]).any(1) & (pos[idx[:, 1]] != pos[idx[:, 2]]).any(1)
                  & (pos[idx[:, 0]] != pos[idx[:, 2]]).any(1)]
        out = pos - np.array([0, 0, -0.012]) * [1, 0, 1] * [1, 0, 1] - np.stack(
            [np.zeros(len(pos)), np.clip(pos[:, 1], -1, 0.02), np.zeros(len(pos))], -1)
        nor, idx = _normals(pos, idx, out)
        nor[:cols] = (0, 1, 0)
        self.pos, self.nor, self.idx, self.shape = pos, nor, idx, (rows, cols)
        self.fore = idx[(pos[idx][..., 2] > 0.02).all(1) & (nor[idx][..., 2] > 0.02).any(1)]
        x, y, z = pos.T
        ax, on = np.abs(x), _soft(0.0, 0.03, z)
        shade = 1.0 - 0.38 * _bump(ax, y, (p.eye_far - 0.007, EYE + 0.007), (0.012, 0.007)) * on
        shade -= 0.45 * _bump(x, y, (0, H.nose_low - 0.003), (0.014, 0.0035)) * on
        shade -= 0.22 * _bump(ax, y, (0.0135 * p.nose_wide, -0.010), (0.0045, 0.016)) * on
        shade -= 0.20 * _bump(ax, y, (0.0200 * p.nose_wide, H.nose_low + 0.004), (0.0035, 0.007)) * on
        shade -= 0.25 * _bump(x, y, (0, H.mouth_at - 0.0145), (0.016, 0.004)) * on
        shade -= 0.45 * _soft(-0.098, -0.112, y) * _soft(-0.16, -0.12, y) * _soft(-0.03, 0.03, z)
        shade -= 0.12 * _soft(-0.13, -0.18, y)
        tint = self._tint(x, y, z, ax, on) if look is None else self.skin
        if over is not None:
            much, what = over(pos)
            tint = tint + (what - tint) * much
        self.add(pos, idx, look or ("skin", tuple(self.skin)), tint, nor, open_=np.clip(shade, 0.2, 1.0))

    def _tint(self, x, y, z, ax, on):
        p, H, skin = self.plan, self.head, self.skin
        tint = np.repeat(skin[None], len(x), 0)
        red, dark = skin * (1.0, 0.74, 0.70), skin * (0.72, 0.66, 0.68)

        def mix(to, much):
            nonlocal tint
            tint += (np.asarray(to) - tint) * np.clip(much, 0, 1)[:, None]

        mix(red, 0.42 * _bump(ax, y, (0.043, -0.024), (0.021, 0.016)) * on)
        mix(red, 0.45 * _bump(x, y, (0, H.nose_low + 0.008), (0.015, 0.010)) * on)
        mix(red, 0.35 * _bump(x, y, (0, -0.094), (0.02, 0.012)) * on)
        mix(dark, (0.30 + 0.25 * p.age) * _bump(ax, y, (p.eye_far - 0.003, EYE - 0.011), (0.013, 0.006)) * on)
        mix(dark, 0.42 * _bump(ax, y, (p.eye_far, EYE + 0.0095), (0.016, 0.006)) * on)
        if p.freckles > 0 and self.level:
            n = self.rng.random((2, 90))
            fx, fy = (n[0] - 0.5) * 0.11, -0.022 + (n[1] - 0.5) * 0.045
            q = np.exp(-((x[:, None] - fx)**2 + (y[:, None] - fy)**2) / 0.0014**2).max(1)
            mix(skin * (0.70, 0.55, 0.45), q * 0.55 * p.freckles * on)
        if p.beard:
            mix(self.hair * 0.8 + skin * 0.2, self._bearded(x, y, z) * (0.38 if p.beard == "stubble" else 0.6))
        return tint

    def ahead(self, x, y):
        """How far ahead the skin is, as it's been made, over places on the face."""
        t = self.pos[self.fore]
        a, b, c = t[:, 0], t[:, 1], t[:, 2]
        d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
        ok = np.abs(d) > 1e-12
        a, b, c, d = a[ok], b[ok], c[ok], d[ok]
        px, py = np.asarray(x, float).reshape(-1, 1), np.asarray(y, float).reshape(-1, 1)
        u = ((px - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (py - a[:, 1])) / d
        v = ((b[:, 0] - a[:, 0]) * (py - a[:, 1]) - (px - a[:, 0]) * (b[:, 1] - a[:, 1])) / d
        on = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        z = np.where(on, a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2]), -1.0)
        return z.max(1).reshape(np.shape(x))

    def _sheet(self, x, y, z, look, tint, nor=None, open_=None):
        """Rows of points on the face, looking ahead."""
        pos = np.stack([x, y, z], -1)
        r, c = pos.shape[:2]
        pos = pos.reshape(-1, 3)
        self.add(pos, _grid(r, c), look, np.asarray(tint, float).reshape(-1, 3), nor, np.repeat([[0.0, 0.0, 1.0]],
                                                                                              len(pos), 0), open_)

    # ------------------------------------------------------------------ the eyes
    def eyes(self, look=None, glow=0.0, only=(1, -1)):
        H, p = self.head, self.plan
        n = (9, 13, 25)[self.level]
        t = np.linspace(-1, 1, n)
        up, low = H.lids(t)
        e = t * p.eye_wide
        for m in only:
            x = m * (p.eye_far + e)
            v = np.linspace(0, 1, (4, 5, 8)[self.level])[:, None]
            y = up + (low - up) * v
            white = np.array([0.86, 0.85, 0.83]) if not p.dark_eye else self.iris
            tint = np.broadcast_to(white, y.shape + (3, )).copy()
            tint *= (0.62 + 0.38 * _soft(0.0, 0.35, v))[..., None]
            if not p.dark_eye:
                tint += (np.array([0.80, 0.52, 0.48]) - tint) * (0.55 * _soft(0.72, 1.0, np.abs(t)))[None, :, None]
            z = H.ball(e, y, 0.0)
            pos = np.stack(np.broadcast_arrays(x, y, z), -1)
            ball = pos - np.array([m * (p.eye_far + 0.0012), EYE, H.ball(0.0012, EYE) - 0.017 * p.big_eye])
            ball /= np.linalg.norm(ball, axis=-1, keepdims=True)
            idx = _grid(*y.shape)
            _, idx = _normals(pos.reshape(-1, 3), idx, ball.reshape(-1, 3))
            what = ("composite", (0.85, 0.84, 0.82))
            self.add(pos.reshape(-1, 3), idx, what, tint.reshape(-1, 3), ball.reshape(-1, 3))
            if p.dark_eye:
                self._shine(m, 0.0034, 0.0030, 0.0021)
            else:
                self._iris(m, look, glow)
            # the edge of the upper lid, with its lashes, and the lower one's
            lash = 0.0011 + 0.0006 * p.female
            s = np.linspace(-1.0, 1.10, n)
            for which, thick, tone, high in ((0, lash, self.skin * 0.18, 0.0023),
                                             (1, 0.0007, self.skin * 0.55, 0.0016)):
                line = H.lids(s)[which]
                half = thick * (0.35 + 0.65 * _soft(-1.0, 0.1, s)) * (1.0 - _soft(1.0, 1.10, s))
                flick = 0.0006 * p.female * _soft(0.6, 1.1, s) if which == 0 else 0.0
                y = np.stack([line + half * 1.1 + flick, line - half * 0.9 + flick])
                xx = np.broadcast_to(m * (p.eye_far + s * p.eye_wide), y.shape)
                z = np.maximum(H.ball(s * p.eye_wide, y, high), self.ahead(xx, y) + 0.0002)
                self._sheet(xx, y, z, ("rubber", tuple(tone)), np.broadcast_to(tone, y.shape + (3, )))

    def _iris(self, m, look, glow):
        H, p, col = self.head, self.plan, self.iris
        n = (12, 16, 32)[self.level]
        a = np.arange(n) * 2 * math.pi / n
        rings = [(0.0061, col * 0.30), (0.0055, col * 0.75), (0.0034, col * 1.35), (0.0027, col * 0.5)]
        gaze = -0.0004 * m
        for j, ((r1, c1), (r0, c0)) in enumerate(zip(rings, rings[1:] + [(0.0, col * 0.3)])):
            if j == 3:  # the pupil
                c1 = c0 = np.array([0.012, 0.012, 0.015]) if not glow else col
            x = np.concatenate([np.cos(a) * r1, np.cos(a) * r0]) * p.big_eye + gaze
            y = EYE + 0.0004 + np.concatenate([np.sin(a) * r1, np.sin(a) * r0]) * p.big_eye
            up, low = H.lids(m * x / p.eye_wide)
            y = np.clip(y, low, up)
            z = H.ball(m * x, y, 0.0003 + 0.00005 * j)
            pos = np.stack([x + m * p.eye_far, y, z], -1)
            tint = np.repeat(np.stack([c1, c0]), n, 0)
            if self.level == 2 and 0 < j < 3:
                tint = tint * (1.0 + 0.22 * np.tile(np.sin(a * 13.0 + np.sin(a * 5.0) * 2.0), 2))[:, None]
            tint = tint * (0.55 + 0.45 * _soft(0.0, 0.004, up - y))[:, None]
            nor = np.stack([x * 30, (y - EYE) * 30, np.ones(len(x))], -1)
            nor /= np.linalg.norm(nor, axis=1, keepdims=True)
            _, idx = _normals(pos, _grid(2, n, True), nor)
            what = look or ("composite", tuple(col))
            self.add(pos, idx, ("lit", tuple(col), glow) if glow else what, tint, nor)
        if not glow:  # what shines in it
            self._shine(m, 0.0019 + gaze, 0.0026, 0.0010)

    def _shine(self, m, x, y, r):
        a = np.arange(7) * 2 * math.pi / 7
        x, y = x + np.cos(a) * r, EYE + y + np.sin(a) * r
        pos = np.stack([x + m * self.plan.eye_far, y, self.head.ball(m * x, y, 0.0007)], -1)
        ahead = np.repeat([[0.0, 0.0, 1.0]], 7, 0)
        _, idx = _normals(pos, np.array([(0, i, i + 1) for i in range(1, 6)]), ahead)
        self.add(pos, idx, ("lit", (0.9, 0.92, 0.95), 0.35), (0.9, 0.92, 0.95), ahead)

    # ------------------------------------------------------------------ the mouth, the nostrils, the brows
    def lips(self, colour=None, look=None):
        H, p = self.head, self.plan
        n = (11, 17, 41)[self.level]
        t = np.linspace(-1, 1, n)
        at, a = np.abs(t), H.mouth_at
        x = t * p.mouth
        part = a + p.smile * at**2 + 0.0008 * (np.exp(-(t / 0.22)**2) * -1.0 + 0.6 * np.exp(-((at - 0.35) / 0.2)**2))
        up = part + p.lips * 0.0078 * (1.0 - at**1.9)**0.85 * (1.0 - 0.20 * p.bow * np.exp(-(t / 0.13)**2)) * (
            1.0 - 0.10 * at)
        low = part - p.lips * 0.0094 * (1.0 - at**2.4)**0.80
        lip = self.skin * ((0.98, 0.62, 0.62) if p.female else (0.94, 0.72, 0.69)) if colour is None else colour
        # each lip: from its edge to where they meet, swelling in between
        many = (4, 5, 9)[self.level]
        v = np.linspace(0, 1, many)[:, None]
        for edge, swell, much in ((up, 0.0030, 0.92), (low, 0.0040, 1.06)):
            y = edge + (part - edge) * v
            xx = np.broadcast_to(x, y.shape)
            under = np.maximum(self.ahead(xx, y), self.ahead(xx, np.broadcast_to(edge, y.shape)) - 0.002)
            fat = swell * (0.6 + 0.4 * p.lips) * np.sin(np.pi * (0.06 + 0.86 * v))**0.8 * (1.0 - at**3)
            z = under + 0.0004 + fat
            shade = lip * much * (1.0 - 0.55 * _soft(0.72, 1.0, v))[..., None]
            tint = np.broadcast_to(shade, y.shape + (3, )) + (self.skin - shade) * (
                0.55 * (1.0 - _soft(0.0, 0.30, v)))[..., None]
            self._sheet(xx, y, z, look or ("skin", tuple(lip)), tint)
        y = np.stack([part + 0.0007 * (1.0 - at**4), part - 0.0007 * (1.0 - at**4)])
        xx = np.broadcast_to(x * 1.02, y.shape)
        z = np.broadcast_to(self.ahead(x, part) + 0.0012 + 0.0009 * (1.0 - at**3), y.shape)
        tone = lip * 0.22
        self._sheet(xx, y, z, ("rubber", tuple(tone)), np.broadcast_to(tone, y.shape + (3, )))

    def nostrils(self):
        H, p = self.head, self.plan
        n = (8, 10, 18)[self.level]
        a = np.arange(n) * 2 * math.pi / n
        for m in (1, -1):
            x = m * 0.0066 * p.nose_wide + p.crook + np.cos(a) * 0.0034 * p.nose_wide
            y = H.nose_low + 0.0016 + np.sin(a) * 0.0016 - 0.10 * (np.abs(x) - 0.0066)
            x, y = np.append(x, x.mean()), np.append(y, y.mean())
            pos = np.stack([x, y, self.ahead(x, y) + 0.0004], -1)
            idx = np.array([(n, i, (i + 1) % n) for i in range(n)])
            nor = np.repeat([[0.0, -0.8, 0.6]], n + 1, 0)
            _, idx = _normals(pos, idx, np.repeat([[0.0, 0.0, 1.0]], n + 1, 0))
            self.add(pos, idx, ("rubber", tuple(self.skin * 0.10)), self.skin * 0.10, nor, open_=np.full(n + 1, 0.3))

    def brows(self, colour, look=None):
        p = self.plan
        n = (7, 11, 31)[self.level]
        t = np.linspace(0, 1, n)
        x = 0.0105 + 0.0385 * t
        mid = EYE + 0.0190 + p.brow_up + p.arch * np.sin(np.pi * np.clip(t * 0.78, 0, 1))**1.4 - 0.0045 * t**3
        half = 0.0036 * p.brow * (0.75 + 0.6 * t - 1.25 * t**2.4) + 0.0003
        v = np.linspace(-1, 1, (3, 3, 7)[self.level])[:, None]
        for m in (1, -1):
            y = mid + m * p.crook * 0.6 + half * v
            if self.level == 2:  # hairs, lying outwards
                y = y + 0.0005 * np.sin(np.arange(n) * 2.4 + v * 2.0) * np.abs(v)
            xx = np.broadcast_to(m * x, y.shape)
            edge = np.abs(v)**2.5 * (0.75 if self.level else 0.45) + 0.45 * (1.0 - _soft(0.0, 0.10, t))
            much = np.clip(1.0 - edge, 0.0, 1.0)[..., None] * 0.92
            line = 1.0 + (0.16 * np.sin(np.arange(n) * 2.4 + v * 2.0) if self.level == 2 else 0.0 * y)
            tint = self.skin + (colour * line[..., None] - self.skin) * much
            z = self.ahead(xx, y) + 0.0005 + 0.0010 * (1.0 - np.abs(v)**2)
            self._sheet(xx, y, z, look or ("hair", tuple(colour)), tint)

    # ------------------------------------------------------------------ the ears
    def ears(self, colour=None, look=None):
        p = self.plan
        n = (14, 22, 44)[self.level]
        th = np.arange(n) * 2 * math.pi / n  # 0 is towards the back, a quarter turn is up
        R = np.array([0.0, 0.22, 0.42, 0.58, 0.70, 0.80, 0.90, 0.97, 1.0]) if self.level else np.array(
            [0.0, 0.35, 0.62, 0.80, 0.93, 1.0])
        c, s = np.cos(th), np.sin(th)
        big = p.ear
        egg = 1.0 + 0.16 * s  # wider over than under
        u = 0.0170 * big * egg * (np.where(c > 0, 1.0, 0.86) * c)
        v = 0.0315 * big * s + 0.026 * p.point_ear * np.exp(-((th - math.pi * 0.42) / 0.30)**2)
        U, V = R[:, None] * u, R[:, None] * v
        r = R[:, None]
        lobe = _soft(-0.55, -0.85, s)
        rim = (1.0 - lobe) * (1.0 - _soft(-0.80, -0.98, c) * 0.6)
        W = 0.0042 * np.exp(-((r - 0.93) / 0.075)**2) * rim - 0.0016 * np.exp(-((r - 0.76) / 0.06)**2) * rim
        W = W + 0.0030 * np.exp(-((r - 0.56) / 0.10)**2) * _soft(-0.5, 0.3, c) * _soft(-0.95, -0.4, s)
        W -= 0.0080 * np.exp(-((U + 0.0035) / 0.0075)**2 - ((V + 0.0040) / 0.0100)**2)
        W += 0.0048 * np.exp(-((U + 0.0135) / 0.0034)**2 - ((V + 0.0050) / 0.0046)**2)
        W += 0.0012 * lobe * r
        W -= 0.0020 * _soft(0.97, 1.0, r)
        back = np.stack([U, V, np.full_like(U, -0.0046) + 0.002 * r**4 - 0.004 * (1.0 - r)], -1)
        front = np.stack([U, V, W], -1)
        red = (self.skin * (1.0, 0.90, 0.88)) if colour is None else np.asarray(colour, float)
        deep = 1.0 - 0.62 * np.exp(-((U + 0.0035) / 0.0085)**2 - ((V + 0.0040) / 0.0110)**2)
        deep -= 0.22 * np.exp(-((r - 0.76) / 0.06)**2) * rim
        out = math.radians(p.ear_out)
        lean = math.radians(9)
        at = self.head.skull(5.25, math.radians(97))
        for m in (1, -1):
            for side, pts, sh in ((1, front, deep), (-1, back, np.full_like(U, 0.75))):
                q = pts.reshape(-1, 3)
                uu = q[:, 0] + 0.0150 * big
                vv = q[:, 1]
                uu, vv = uu * math.cos(lean) + vv * math.sin(lean), vv * math.cos(lean) - uu * math.sin(lean)
                x = at[0] - 0.0012 + uu * math.sin(out) + q[:, 2] * math.cos(out)
                z = at[2] + 0.008 - uu * math.cos(out) + q[:, 2] * math.sin(out)
                pos = np.stack([m * x, vv + 0.0005, z], -1)
                way = side * np.array([m * math.cos(out), 0.0, math.sin(out)])
                self.add(pos, _grid(len(R), n, True), look or ("skin", tuple(self.skin)),
                         red * (0.75 + 0.25 * sh.reshape(-1, 1)), out=np.repeat(way[None], len(pos), 0),
                         open_=np.clip(sh.reshape(-1), 0.2, 1))

    # ------------------------------------------------------------------ hair
    def _bearded(self, x, y, z):
        """How much of a beard there is at a place, 0 to 1."""
        p, H = self.plan, self.head
        ax, my, kind = np.abs(x), H.mouth_at, p.beard
        a = np.arctan2(ax, z + 0.012)
        line = np.interp(ax, [0.0, p.mouth, 0.050, 0.064, 0.075], [my - 0.012, my - 0.004, my + 0.013, 0.004, 0.020])
        on = _soft(line + 0.003, line - 0.004, y) * _soft(math.radians(97), math.radians(85), a)
        under = np.interp(z, [-0.02, 0.02, 0.045, 0.07], [-0.080, -0.097, -0.112, -0.128])
        on = on * _soft(under - 0.004, under + 0.006, y)
        lip = _soft(p.mouth + 0.011, p.mouth + 0.005, ax) * _soft(H.nose_low + 0.001, H.nose_low - 0.004, y) * _soft(
            my + 0.001, my + 0.004, y - p.lips * 0.0058 * np.clip(1 - (ax / p.mouth)**2, 0, 1))
        side = _soft(p.mouth + 0.012, p.mouth + 0.008, ax) * _soft(p.mouth - 0.003, p.mouth + 0.003, ax) * _soft(
            my + 0.010, my + 0.003, y) * _soft(my - 0.030, my - 0.020, y)
        chin = _soft(0.031, 0.024, ax) * _soft(my - 0.010, my - 0.015, y)
        if kind == "moustache":
            return lip
        if kind == "goatee":
            return np.clip(np.maximum(np.maximum(lip, side * (y > my - 0.03)), chin * on), 0, 1)
        return np.clip(np.maximum(on, np.maximum(lip, side)), 0, 1)

    def beard(self):
        p = self.plan
        thick = {"moustache": 0.0038, "goatee": 0.0050, "short": 0.0030, "full": 0.0100}.get(p.beard)
        if thick is None:
            return
        x, y, z = self.pos.T
        on = self._bearded(x, y, z) * (z > -0.03)
        if p.beard == "full":  # (longer under the chin)
            thick = thick * (0.55 + 0.75 * _soft(-0.065, -0.100, y) * _soft(0.0, 0.05, z))
        rough = self.rng.normal(0, 0.10, len(x)) if self.level else 0.0
        way = self.nor + np.array([0.0, -0.35, 0.0])
        pos = self.pos + way * ((thick * np.sqrt(on) * (1.0 + rough) * (on > 0.02)) - 0.0010 * (on < 0.35))[:, None]
        keep = (on[self.idx] > 0.10).any(1)
        use, back = np.unique(self.idx[keep], return_inverse=True)
        if len(use):
            vary = self.rng.normal(0, 0.12, len(use)) if self.level else np.zeros(len(use))
            tone = self.hair * (1.0 + vary)[:, None]
            tone = self.skin * 0.55 + (tone - self.skin * 0.55) * _soft(0.05, 0.5, on[use])[:, None]
            self.add(pos[use], back.reshape(-1, 3), ("hair", tuple(self.hair)), tone, out=self.nor[use])

    def _edge(self, a, style):
        """How far down (of LINES) hair grows, by the angle from straight ahead."""
        a = np.abs((np.asarray(a) + math.pi) % (2 * math.pi) - math.pi) * 180 / math.pi
        at = [0, 20, 36, 48, 56, 63, 74, 78, 84, 90, 98, 112, 122, 134, 180]
        to = [2.62, 2.60, 2.42, 2.55, 3.30, 4.20, 4.95, 5.60, 5.62, 4.95, 4.35, 4.35, 6.0, 8.3, 9.0]
        if style == "receding":
            to[:5] = [2.10, 2.00, 1.45, 1.85, 3.20]
        if style in DOWN or style == "afro":  # (it covers the ears, or the tops of them)
            to[5:] = [4.1, 4.9, 5.1, 5.1, 5.1, 5.1, 5.1, 5.2, 5.4, 5.6]
        return np.interp(a, at, to)

    def cap(self, style):
        """What grows on the head itself."""
        thick = {"buzz": 0.0030, "short": 0.0105, "receding": 0.0070, "swept": 0.0125, "curly": 0.0170, "afro": 0.0400,
                 "crest": 0.0022, "bob": 0.0120, "long": 0.0105, "tail": 0.0065, "bun": 0.0065}[style]
        thick *= float(self.rng.uniform(0.85, 1.2))
        rows, cols = ((9, 24), (15, 48), (34, 120))[self.level]
        half = _spread(cols // 2, lambda t: 1.0 + 1.6 * np.exp(-((t * 180.0 - 80.0) / 42.0)**4)) * math.pi
        a = np.concatenate([half, 2 * math.pi - half[-2:0:-1]])
        t = np.concatenate([np.linspace(0, 0.80, rows - 4), [0.88, 0.94, 0.98, 1.0]])[:, None]
        wild = self.rng.random(4) * 6.28
        edge = self._edge(a, style)
        if self.level:
            edge = edge + 0.07 * np.sin(a * 23 + wild[0]) + 0.05 * np.sin(a * 41 + wild[1])
        S = 0.02 + (edge - 0.02) * t
        P = self.head.skull(S, a[None])
        out = P - np.array([0.0, 0.015, -0.012])
        out /= np.linalg.norm(out, axis=-1, keepdims=True)
        x, y, z = P[..., 0], P[..., 1], P[..., 2]
        T = np.full(P.shape[:2], thick)
        T *= 1.0 - 0.45 * _soft(0.55, 1.0, t) * _soft(-0.01, 0.04, z)  # (it lies closer where it meets the face)
        if style in ("short", "receding"):  # cut closer at the sides and behind
            T *= 0.45 + 0.55 * _soft(0.02, 0.075, y)
        if style == "swept":
            side = 1.0 if self.rng.random() < 0.5 else -1.0
            T *= 0.45 + 0.75 * _soft(0.0, 0.075, y) + 0.45 * _soft(0.0, 0.05, z) * _soft(0.03, 0.09, y)
            T *= 1.0 - 0.55 * np.exp(-((x * side - 0.040) / 0.0045)**2) * _soft(-0.04, 0.0, z)
        if style in ("bob", "long", "tail", "bun"):  # a parting
            T *= 1.0 - 0.5 * np.exp(-((x - 0.012 * math.cos(wild[2])) / 0.004)**2) * _soft(-0.03, 0.01, z) * _soft(
                0.05, 0.08, y) * (style in DOWN)
        if style == "crest":
            T += 0.034 * np.exp(-(x / 0.0125)**4) * _soft(0.0, 0.05, y + 0.4 * np.minimum(z, 0) * -1.0)
        if style in ("curly", "afro"):
            q = P * (230.0 if style == "curly" else 150.0)
            T *= 1.0 + (0.26 if style == "curly" else 0.10) * (
                np.sin(q[..., 0] + wild[0]) * np.sin(q[..., 1] + wild[1]) + np.sin(q[..., 2] + wild[2]) * np.sin(
                    q[..., 0] * 0.7 + q[..., 1] * 0.7))
            if style == "afro":
                T *= 0.55 + 0.45 * _soft(-0.05, 0.05, y)
        elif self.level == 2 and style != "buzz":  # locks, combed from the crown down
            T += 0.0011 * np.sin(a * 37 + 2.0 * np.sin(a * 5 + wild[3]) + 2.5 * t) * _soft(0.05, 0.4, t)
        rise = np.sin(np.clip((1.0 - t) / 0.22, 0.0, 1.0) * math.pi / 2)**0.8
        way = out + np.array([0.0, 0.0, 0.0])
        pos = (P + way * (T * rise - 0.0014 * (t >= 1.0))[..., None]).reshape(-1, 3)
        lock = 1.0 + (self.rng.normal(0, 0.10, cols) if self.level else np.zeros(cols))
        lock = (lock + np.roll(lock, 1)) / 2
        tint = self.hair * (np.broadcast_to(lock, T.shape) * (0.80 + 0.20 * rise))[..., None]
        if style == "buzz" or style == "crest":
            tint = tint * 0.8 + self.skin * 0.2
        else:
            tint = tint + (self.skin * 0.7 - tint) * (0.35 * _soft(0.96, 1.0, t))[..., None]
        idx = _grid(rows, cols, True)
        idx = idx[2 * 0:]
        self.add(pos, idx, ("hair", tuple(self.hair)), tint.reshape(-1, 3), out=out.reshape(-1, 3))

    def hang(self, style):
        """What hangs from it, round the back and the sides."""
        low = {"bob": -0.088, "long": -0.205}[style] + float(self.rng.uniform(-0.012, 0.012))
        rows, cols = ((7, 14), (10, 26), (20, 68))[self.level]
        t = np.linspace(0, 1, rows)[:, None]
        y = 0.052 + (low - 0.052) * t
        f = np.linspace(-1, 1, cols)
        first = np.interp(y[:, 0], [low, -0.05, 0.0, 0.03, 0.055],
                          [math.radians(v) for v in (84, 80, 74, 66, 50)])[:, None]
        a = math.pi + f * (math.pi - first)
        n = 2.2
        S, C = np.sin(a), np.cos(a)
        r = (np.abs(S)**n + np.abs(C)**n)**(-1 / n)
        wide = np.interp(y, [low, -0.09, -0.03, 0.03, 0.06], [0.074, 0.080, 0.0855, 0.0865, 0.0800]) * self.plan.wide
        deep = np.interp(y, [low, -0.10, -0.03, 0.03, 0.06], [0.098, 0.098, 0.107, 0.106, 0.097])
        if style == "bob":
            wide, deep = wide * (1.0 - 0.10 * t**4), deep * (1.0 - 0.14 * t**4)
        wave = 0.0
        if self.level:
            w = self.rng.random(3) * 6.28
            wave = 0.0022 * np.sin(a * 17 + w[0] + 2.0 * t) + 0.0016 * np.sin(a * 29 + w[1]) + 0.004 * t * np.sin(
                a * 3 + 5 * t + w[2])
        end = 1.0 - np.abs(f)**10
        parts = []
        for inside in (0.0, 1.0):
            off = wave - inside * (0.0045 + 0.012 * end)
            x, z = (wide + off) * S * r, -0.016 + (np.where(C < 0, deep, 0.080) + off) * C * r
            parts.append(np.stack(np.broadcast_arrays(x, y - 0.006 * inside * 0 + 0.006 * np.abs(f) * t, z), -1))
        lock = 1.0 + (self.rng.normal(0, 0.10, cols) if self.level else np.zeros(cols))
        tint = self.hair * (np.broadcast_to(lock, (rows, cols)) * (1.0 - 0.12 * t))[..., None]
        for P, sign in zip(parts, (1.0, -1.0)):
            out = np.stack(np.broadcast_arrays(S, 0 * S, C), -1) * sign
            self.add(P.reshape(-1, 3), _grid(rows, cols), ("hair", tuple(self.hair)),
                     tint.reshape(-1, 3) * (1.0 if sign > 0 else 0.6), out=out.reshape(-1, 3), hang=True)
        for take in (lambda P: P[-1], lambda P: P[:, 0], lambda P: P[:, -1]):  # its edges
            a_, b_ = take(parts[0]), take(parts[1])
            P = np.stack([a_, b_])
            way = (a_ - b_) + np.array([0.0, -0.004, 0.0])
            self.add(P.reshape(-1, 3), _grid(2, len(a_)), ("hair", tuple(self.hair)), self.hair * 0.85,
                     out=np.tile(way, (2, 1)), hang=True)

    def rope(self, path, radii, flat=1.0):
        """A gathered lock of hair along a path."""
        n, m = (7, 10, 20)[self.level], (6, 9, 18)[self.level]
        s, u = np.linspace(0, len(path) - 1, m), np.arange(len(path))
        q = np.stack([np.interp(s, u, np.asarray(path, float)[:, k]) for k in range(3)], -1)
        for _ in range(2):
            q[1:-1] = (q[:-2] + 2 * q[1:-1] + q[2:]) / 4
        r = np.interp(s, u, radii)
        go = np.gradient(q, axis=0)
        go /= np.linalg.norm(go, axis=1, keepdims=True)
        e = np.repeat([[1.0, 0.0, 0.0]], m, 0)
        f = np.cross(go, e)
        f /= np.linalg.norm(f, axis=1, keepdims=True)
        a = np.arange(n) * 2 * math.pi / n
        lump = 1.0 + (0.07 * np.sin(a * 5 + s[:, None]) if self.level == 2 else 0.0)
        out = e[:, None] * np.cos(a)[None, :, None] * flat + f[:, None] * np.sin(a)[None, :, None]
        pos = q[:, None] + out * (r[:, None] * lump)[..., None]
        lock = 1.0 + (np.repeat(self.rng.normal(0, 0.10, (1, n)), m, 0) if self.level else np.zeros((m, n)))
        self.add(pos.reshape(-1, 3), _grid(m, n, True), ("hair", tuple(self.hair)),
                 (self.hair * lock[..., None]).reshape(-1, 3), out=out.reshape(-1, 3), hang=True)

    def hairs(self, style):
        if style == "none":
            return
        self.cap(style)
        if style in DOWN:
            self.hang(style)
        if style == "tail":
            self.rope([(0, 0.050, -0.100), (0, 0.056, -0.128), (0, 0.030, -0.146), (0, -0.040, -0.142),
                       (0, -0.115, -0.130),
                       (0, -0.130, -0.128)], [0.010, 0.017, 0.022, 0.020, 0.012, 0.0005])
        if style == "bun":
            self.rope([(0, 0.052, -0.096), (0, 0.055, -0.104), (0, 0.059, -0.122), (0, 0.063, -0.142),
                       (0, 0.065, -0.150)],
                      [0.012, 0.024, 0.030, 0.021, 0.0005])


def build(who, plan, skin, hair=(0.1, 0.08, 0.07), iris=(0.20, 0.11, 0.05), k=None, metal=None, glow=0.0, over=None):
    """Puts a head on somebody, and gives it back, with `c` the middle of it (hairs(style) is still to be called).
    metal: the look it has if it isn't skin; glow: of its eyes; over(points): (how much, of what colour) is laid on
    the skin."""
    w = _Work(who, plan, skin, hair, iris, who.height / 1.8 if k is None else k)
    w.skull(metal, over)
    w.eyes(glow=glow)
    w.lips(None if metal is None else w.skin * 0.70, metal)
    w.nostrils()
    w.brows(w.hair * 0.75 + w.skin * 0.05 if metal is None else w.skin * 0.45, metal)
    w.ears(None if metal is None else w.skin, metal)
    w.beard()
    return w
