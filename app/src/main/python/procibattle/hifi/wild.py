"""What lives on other worlds, and what lies about on them and between them: creatures, plants, rocks (high detail).

    beast = wild.creature(seed=7, climate="ice")                 # .arrays, .bones, .pose(clip, t, speed), .size ...
    tree = wild.plant("tree", seed=2, hues=((0.2, 0.4, 0.2), (0.6, 0.3, 0.5)))      # a geo.Solid
    stone = wild.rock(seed=1, size=2.0)                          # a geo.Solid: boulders, and asteroids of any size
    rich = wild.rock(seed=1, size=40.0, vein=(0.9, 0.6, 0.2))    # with ore showing

Creatures come in PLANS (runner, brute, hopper, strider, crawler, flyer, floater), each with its own way of going.
CLIPS: idle, walk, run, eat, attack, hurt, down. PLANTS: tree, palm, bulb, fern, grass, shroom, crystal, tendril,
cactus.
"""
import math

import numpy as np

from ..noise import rng_for
from .geo import Solid, place, pointing
from .people import Person, _turn
from .sculpt import Field

PLANS = ("runner", "brute", "hopper", "strider", "crawler", "flyer", "floater")
CLIPS = ("idle", "walk", "run", "eat", "attack", "hurt", "down")
PLANTS = ("tree", "palm", "bulb", "fern", "grass", "shroom", "crystal", "tendril", "cactus")
COATS = {
    "ice": [(0.82, 0.84, 0.88),
            (0.56, 0.62, 0.70), (0.90, 0.88, 0.82)], "desert": [(0.72, 0.54, 0.34), (0.55, 0.36, 0.22),
                                                                (0.82, 0.70, 0.50)], "lava": [(0.20, 0.17, 0.17),
                                                                                              (0.42, 0.16, 0.10),
                                                                                              (0.30, 0.26, 0.26)],
    "earth": [(0.42, 0.33, 0.22), (0.30, 0.36, 0.22), (0.52, 0.42, 0.30)], "strange": [(0.42, 0.24, 0.50),
                                                                                       (0.16, 0.44, 0.46),
                                                                                       (0.62, 0.30, 0.34),
                                                                                       (0.24, 0.30, 0.56)]
}


class Creature(Person):
    """What creature() gives. It stands on y 0 and faces +Z; size: its height at the shoulder (metres); long: from nose
    to tail; bold: 0 (runs away) to 1 (goes for you)."""

    def __init__(self, plan, seed, climate, detail, size):
        self.people, self.plan, self.role, self.seed, self.detail = "creature", plan, plan, seed, detail
        self.rng = rng = rng_for("hifi-creature", plan, seed, climate)
        self.pieces = []
        usual = {
            "runner": 1.1, "brute": 2.1, "hopper": 0.8, "strider": 3.6, "crawler": 0.6, "flyer": 0.9, "floater": 1.4
        }[plan]
        self.size = float(size or usual * rng.uniform(0.75, 1.35))
        self.bold = float({"brute": 0.7, "crawler": 0.6, "flyer": 0.4}.get(plan, 0.2) + rng.uniform(-0.2, 0.3))
        self.pace = {
            "runner": 7.0, "brute": 4.0, "hopper": 5.0, "strider": 4.5, "crawler": 3.5, "flyer": 8.0, "floater": 1.6
        }[plan]
        self.names, self.parents, self.at, self.legs = [], [], [], []
        self.step = 0.014 * self.size**0.8 / max(0.18, detail)

    def bone(self, name, parent, at):
        self.names.append(name)
        self.parents.append(-1 if parent is None else self.names.index(parent))
        self.at.append(np.asarray(at, float) * self.size)
        return len(self.names) - 1

    def finish(self):
        self.joints = np.array(self.at)
        self.index = {n: i for i, n in enumerate(self.names)}
        self._extras()
        self.bones, self.height = tuple(self.names), self.size
        out, n, idx = {}, 0, []
        for k in ("pos", "nor", "uv", "col", "mat", "bones", "weights"):
            out[k] = np.concatenate([p[k] for p in self.pieces]).astype(np.float32)
        for p in self.pieces:
            idx.append(np.asarray(p["idx"]) + n)
            n += len(p["pos"])
        out["idx"] = np.concatenate(idx).astype(np.uint32)
        low = float(out["pos"][:, 1].min())
        self.lift = -low if self.plan not in ("flyer", "floater") else 0.0
        self.arrays, self.pieces = out, []
        self.long = float(np.ptp(out["pos"][:, 2]))
        self.eye = tuple(self.joints[self.names.index("head")])
        return self

    # ------------------------------------------------------------------ moving
    def pose(self, clip="idle", t=0.0, speed=None, look=(0.0, 0.0), lean=0.0, phase=0.0, held=None):
        """Matrices (bones, 3, 4). speed: metres a second, for walk and run."""
        t = t + phase
        S, T, n = math.sin, 2 * math.pi, len(self.names)
        R = [np.eye(3)] * n
        up = self.lift
        moving = clip in ("walk", "run")
        v = speed if speed is not None else self.pace * (0.3 if clip == "walk" else 1.0 if clip == "run" else 0.0)
        hard = min(1.0, v / max(self.pace, 1e-6))
        q = t * v / (self.size * (0.9 + 1.3 * hard)) * T * 0.5 if moving else 0.0
        amp = (0.22 + 0.42 * hard) if moving else 0.0
        hop = self.plan == "hopper"
        nod = pitch = 0.0
        if clip == "eat":
            nod = 0.75 + 0.08 * S(t * 6)
        elif clip == "attack":
            k = S(min(1.0, (t % 1.0) * 1.6) * math.pi)
            nod, pitch = -0.5 * k + 0.2, -0.22 * k
        elif clip == "hurt":
            pitch = 0.18 * max(0.0, 1 - 3 * t)
        roll = 0.0
        if clip == "down":
            roll = 1.45 * min(1.0, t * 2)**2
            up += -self.size * 0.35 * min(1.0, t * 2)**2
        if hop and moving:
            up += abs(S(q)) * self.size * (0.25 + 0.5 * hard)
            pitch += -0.35 * math.cos(q) * hard
        elif moving:
            up += abs(S(q)) * 0.03 * self.size
        if self.plan in ("flyer", "floater") and clip != "down":
            up += self.size * (0.10 * S(t * 1.3))
        breath = 0.012 * S(t * 1.8)
        for i, name in enumerate(self.names):
            if name == "body":
                R[i] = _turn(1, 0.03 * S(q)) @ _turn(0, pitch) @ _turn(2, roll - lean * 0.5)
            elif name.startswith("neck"):
                R[i] = _turn(1, look[0] * 0.4 - 0.02 * S(q)) @ _turn(
                    0, nod * 0.6 - pitch * 0.5 + breath + 0.06 * hard * S(2 * q))
            elif name == "head":
                R[i] = _turn(1, look[0] * 0.5) @ _turn(0,
                                                       nod * 0.35 - look[1] * 0.5 - 0.05 * hard * S(2 * q) + breath * 2)
            elif name == "jaw":
                open_ = 0.45 * abs(S(t * 6)) if clip == "eat" else 0.7 if clip == "attack" and (t % 1.0) < 0.6 else 0.03
                R[i] = _turn(0, open_)
            elif name.startswith("tail"):
                k = int(name[4:])
                R[i] = _turn(1, 0.16 * S(t *
                                         (1.6 + 3 * hard) - k * 0.7)) @ _turn(0, 0.06 * S(t * 1.1 - k) - 0.05 * hard)
            elif name.startswith("wing"):
                m = 1 if name.endswith(".l") else -1
                rate = 9.0 if self.size < 1.5 else 6.0
                if self.flat:
                    flap = 0.5 * S(t * rate * (0.6 + 0.4 * hard) - (0.7 if "2" in name else 0.0)) + 0.1
                    if clip == "down":
                        flap = -0.7
                    R[i] = _turn(2, m * flap * (1.0 if "2" not in name else 0.8))
            elif name.startswith("arm"):  # what hangs from a floater
                k, j = (int(x) for x in name[3:].split("_"))
                R[i] = _turn(0, 0.13 * S(t * 1.4 - j * 0.8 + k)) @ _turn(2, 0.13 * S(t * 1.1 - j * 0.8 + k * 2.1))
        for a, b, c, ph, m, back in self.legs:
            w = q + (0.0 if hop else ph)
            if moving:
                s = S(w)
                R[a] = _turn(0, -amp * s * (1.5 if hop else 1.0)) @ _turn(2, m * 0.03)
                bend = max(0.0, S(w + 1.5)) * (0.5 + 0.7 * hard)
                R[b] = _turn(0, bend * back)
                R[c] = _turn(0, (amp * s * 0.6 - bend * back * 0.6))
            elif self.plan == "flyer":
                R[a], R[b] = _turn(0, 0.8), _turn(0, 0.6)
            elif clip == "down":
                R[a], R[b] = _turn(0, 0.3 * m), _turn(0, 0.5 * back)
        J = self.joints
        G = np.zeros((n, 3, 4))
        for i, p in enumerate(self.parents):
            r = R[i]
            if p < 0:
                G[i, :, :3], G[i, :, 3] = r, J[i] - r @ J[i] + (0.0, up, 0.0)
            else:
                G[i, :, :3] = G[p, :, :3] @ r
                G[i, :, 3] = G[p, :, :3] @ (J[i] - r @ J[i]) + G[p, :, 3]
        return G

    # ------------------------------------------------------------------ building
    def build(self, climate):
        rng, z = self.rng, self.size
        plan, f = self.plan, Field()
        B = self.bone
        self.flat = plan == "flyer"
        coat = COATS.get(climate, COATS["strange"] if rng.random() < 0.4 else COATS["earth"])
        base = np.array(coat[int(rng.integers(len(coat)))]) * rng.uniform(0.8, 1.15)
        other = np.array(COATS["strange"][int(rng.integers(4))]) if rng.random() < 0.6 else base * 0.4
        hard = plan == "crawler" or (plan == "brute" and rng.random() < 0.4)
        r = {
            "runner": 0.17, "brute": 0.27, "hopper": 0.24, "strider": 0.13, "crawler": 0.24, "flyer": 0.16,
            "floater": 0.34
        }[plan]
        r *= float(rng.uniform(0.85, 1.15))
        long = {
            "runner": 0.62, "brute": 0.62, "hopper": 0.42, "strider": 0.42, "crawler": 0.95, "flyer": 0.50,
            "floater": 0.1
        }[plan]
        high = {
            "runner": 0.82, "brute": 0.76, "hopper": 0.66, "strider": 0.86, "crawler": 0.46, "flyer": 0.0,
            "floater": 0.0
        }[plan]
        body = B("body", None, (0, high, 0))
        a, b = np.array([0, high, long / 2]), np.array([0, high + (0.04 if plan != "brute" else -0.06), -long / 2])
        if plan == "floater":
            f.ball(np.array([0, 0.1, 0]) * z, np.array([r * 1.25, r, r * 1.25]) * z, body, 0.05 * z)
            f.ball(np.array([0, -0.06, 0]) * z, np.array([r * 1.35, r * 0.4, r * 1.35]) * z, body, 0.10 * z)
            f.cut_ball(np.array([0, -0.30, 0]) * z, np.array([r * 1.1, r * 0.8, r * 1.1]) * z, 0.04 * z)
        else:
            f.cone(a * z, b * z, r * z * (1.12 if plan == "brute" else 1.0), r * z * 0.86, body, 0.05 * z,
                   (0.88, 1.06, 1))
            f.ball((a + (0, -0.02, 0.02)) * z, np.array([r * 0.9, r * 1.12, r * 0.95]) * z, body, 0.08 * z)
            f.ball((b + (0, 0.0, 0)) * z, np.array([r * 0.86, r * 1.0, r * 0.95]) * z, body, 0.08 * z)
            if plan == "brute":
                f.ball((a + (0, 0.12, -0.06)) * z, np.array([r * 0.7, r * 0.85, r * 1.1]) * z, body, 0.10 * z)
        # neck and head
        neck = {
            "runner": 0.34, "brute": 0.20, "hopper": 0.16, "strider": 0.75, "crawler": 0.12, "flyer": 0.22,
            "floater": 0.0
        }[plan]
        neck *= float(rng.uniform(0.8, 1.3))
        h = float(rng.uniform(0.9, 1.15)) * {
            "runner": 0.105, "brute": 0.15, "hopper": 0.14, "strider": 0.085, "crawler": 0.13, "flyer": 0.085,
            "floater": 0.09
        }[plan]
        if plan == "floater":
            top = np.array([0, 0.04, r * 1.15])
            B("neck", "body", top)
            head = B("head", "neck", top)
        else:
            foot = a + (0, r * 0.35, r * 0.4)
            way = np.array([0, {"crawler": 0.05, "brute": 0.25, "flyer": 0.25}.get(plan, 0.85), 0.62])
            top = foot + way / np.linalg.norm(way) * neck
            n1 = B("neck", "body", foot)
            mid = (foot + top) / 2 + (0, 0, 0.02)
            n2 = B("neck2", "neck", mid)
            head = B("head", "neck2", top)
            f.cone(foot * z, mid * z, r * 0.62 * z, h * 0.75 * z, n1, 0.06 * z)
            f.cone(mid * z, top * z, h * 0.75 * z, h * 0.68 * z, n2, 0.04 * z)
        snout = float(rng.uniform(0.8, 2.0)) * h
        self.head, self.h, self.snout = top, h, snout
        f.ball((top + (0, h * 0.25, h * 0.35)) * z, np.array([h * 0.82, h * 0.85, h * 1.05]) * z, head, 0.03 * z)
        f.cone((top + (0, h * 0.18, h * 0.8)) * z, (top + (0, h * 0.02, h * 0.8 + snout)) * z, h * 0.58 * z,
               h * 0.36 * z, head, 0.04 * z, (0.95, 0.8, 1))
        jaw = B("jaw", "head", top + (0, -h * 0.15, h * 0.4))
        f.cone((top + (0, -h * 0.28, h * 0.5)) * z, (top + (0, -h * 0.30, h * 0.7 + snout * 0.9)) * z, h * 0.40 * z,
               h * 0.24 * z, jaw, 0.010 * z, (1, 0.7, 1))
        eyes = 1 if rng.random() < 0.6 else 2
        self.eyes = [(m * h * 0.60, h * (0.48 + 0.22 * j), h * (0.75 - 0.35 * j)) for m in (1, -1) for j in range(eyes)]
        for x, y, zz in self.eyes:
            f.ball((top + (x * 0.85, y + h * 0.12, zz - h * 0.04)) * z,
                   np.array([0.24, 0.13, 0.26]) * h * z, head, 0.02 * z)
        # legs
        pairs = {
            "runner": 2, "brute": 2, "hopper": 1, "strider": 1 if rng.random() < 0.5 else 2,
            "crawler": int(rng.integers(3, 5)), "flyer": 1, "floater": 0
        }[plan]
        thick = {"brute": 0.105, "crawler": 0.045, "strider": 0.040, "flyer": 0.028}.get(plan, 0.062)
        for i in range(pairs):
            fz = 0.0 if pairs == 1 else long * (0.5 - i / (pairs - 1))
            fz += -long * 0.35 if plan in ("hopper", "strider") and pairs == 1 else 0.0
            back = pairs > 1 and i == pairs - 1 or pairs == 1
            for side, m in ((".l", 1), (".r", -1)):
                n = f"leg{i}{side}"
                if plan == "crawler":
                    p0 = np.array([m * r * 0.75, high * 0.95, fz])
                    p1 = p0 + (m * 0.30, 0.22, (0.5 - i / max(1, pairs - 1)) * 0.3)
                    p2 = np.array([p1[0] + m * 0.20, 0.04, p1[2] * 1.15])
                    p3 = p2 + (m * 0.03, -0.03, 0.02)
                elif plan == "flyer":
                    p0 = np.array([m * r * 0.4, -r * 0.7, -long * 0.3])
                    p1, p2 = p0 + (0, -0.12, 0.04), p0 + (0, -0.24, -0.02)
                    p3 = p2 + (0, -0.02, 0.07)
                else:
                    out = r * 0.62 + (0.04 if plan == "brute" else 0.0)
                    y0 = high - r * 0.25
                    if back:  # hind legs fold the other way at the hock
                        p0, p1 = np.array([m * out, y0, fz]), np.array([m * (out + 0.03), y0 * 0.58, fz + 0.09])
                        p2, p3 = np.array([m * (out + 0.03), y0 * 0.17,
                                           fz - 0.07]), np.array([m * (out + 0.03), 0.03, fz + 0.03])
                    else:
                        p0, p1 = np.array([m * out, y0, fz]), np.array([m * (out + 0.02), y0 * 0.52, fz - 0.03])
                        p2, p3 = np.array([m * (out + 0.02), y0 * 0.11,
                                           fz + 0.0]), np.array([m * (out + 0.02), 0.03, fz + 0.07])
                q = thick * (1.0 if not (plan == "hopper") else 1.3)
                i0, i1, i2 = B(n + "a", "body", p0), B(n + "b", n + "a", p1), B(n + "c", n + "b", p2)
                f.cone(p0 * z, p1 * z, q * 1.55 * z, q * 0.95 * z, i0, 0.05 * z)
                f.cone(p1 * z, p2 * z, q * 0.95 * z, q * 0.62 * z, i1, 0.02 * z)
                f.cone(p2 * z, p3 * z, q * 0.62 * z, q * 0.75 * z, i2, 0.015 * z)
                for toe in (-1, 0, 1):
                    f.cone(p3 * z, (p3 + (toe * q * 1.1, -0.01, q * 1.9)) * z, q * 0.42 * z, q * 0.22 * z, i2,
                           0.012 * z)
                ph = {2: (0.0, math.pi) if m > 0 else (math.pi, 0.0)}.get(pairs, None)
                ph = ph[i] if ph else (i * math.pi + (0 if m > 0 else math.pi)) + i * 0.35
                self.legs.append((i0, i1, i2, ph, m, 1.0 if not back or plan == "crawler" else 0.8))
        # tail, wings, tentacles
        if plan not in ("floater", ):
            n = int(rng.integers(3, 6))
            tail = {"brute": 0.45, "strider": 0.25, "hopper": 0.7, "crawler": 0.6, "flyer": 0.55}.get(
                plan, 0.6) * float(rng.uniform(0.6, 1.4))
            p, last = b + (0, r * 0.2, -r * 0.5), "body"
            for i in range(n):
                q = p + np.array([0, 0.015 - 0.05 * (plan != "crawler") * (i < 2), -1.0]) * tail / n
                k = B(f"tail{i}", last, p)
                f.cone(p * z, q * z, r * 0.52 * (1 - i / n) * z + 0.008 * z,
                       r * 0.52 * (1 - (i + 1) / n) * z + 0.008 * z, k, 0.03 * z)
                p, last = q, f"tail{i}"
            self.tip = p
        if plan == "flyer":
            for side, m in ((".l", 1), (".r", -1)):
                p0, p1, p2 = np.array([m * r * 0.6, r * 0.4,
                                       long * 0.22]), np.array([m * 0.62, 0.18,
                                                                long * 0.34]), np.array([m * 1.35, 0.10, -0.10])
                k0, k1 = B("wing" + side, "body", p0), B("wing2" + side, "wing" + side, p1)
                f.cone(p0 * z, p1 * z, 0.045 * z, 0.028 * z, k0, 0.03 * z).cone(p1 * z, p2 * z, 0.026 * z, 0.008 * z,
                                                                                k1, 0.01 * z)
        if plan == "floater":
            for i in range(6):
                t = i / 6 * 2 * math.pi
                p, last = np.array([math.sin(t) * r * 0.8, -0.08, math.cos(t) * r * 0.8]), "body"
                for j in range(4):
                    q = p + (math.sin(t) * 0.02, -0.17, math.cos(t) * 0.02)
                    k = B(f"arm{i}_{j}", last, p)
                    f.cone(p * z, q * z, (0.032 - 0.007 * j) * z, (0.025 - 0.007 * j) * z, k, 0.015 * z)
                    p, last = q, f"arm{i}_{j}"
        self.field, self.base, self.other, self.hard = f, base, other, hard
        self.long_, self.r, self.high = long, r, high
        self.joints = np.array(self.at)
        m = f.mesh(self.step, soft=0.03 * z)
        p, nn = m["pos"] / z, m["nor"]
        how = str(rng.choice(["stripes", "spots", "plain", "back"]))
        if how == "stripes":
            on = np.clip(np.sin(p[:, 2] * float(rng.uniform(22, 45)) + 2.0 * np.sin(p[:, 1] * 9)) * 3 - 0.6, 0, 1)
        elif how == "spots":
            w = float(rng.uniform(9, 18))
            on = np.clip((np.sin(p[:, 0] * w) * np.sin(p[:, 1] * w + 1) * np.sin(p[:, 2] * w + 2) - 0.25) * 8, 0, 1)
        elif how == "back":
            on = np.clip((p[:, 1] - high - r * 0.35) * 14, 0, 1)
        else:
            on = np.zeros(len(p))
        on = on * np.clip(nn[:, 1] * 1.5 + 0.9, 0, 1)
        pale = np.clip(base * 1.35 + 0.08, 0, 1)
        belly = np.clip(-nn[:, 1] * 1.4 - 0.2, 0, 1)[:, None]
        tint = base + (other - base) * on[:, None] * 0.85
        tint = tint + (pale - tint) * belly * 0.6
        self.stuff = "shell" if hard else "skin"
        self.add(m, (self.stuff, tuple(base)), np.clip(tint, 0, 1))
        return self.finish()

    def _extras(self):
        """Eyes, horns, spines, plates, wings' skins."""
        rng, z, h, top = self.rng, self.size, self.h, self.head
        far = self.detail < 0.6
        s = Solid()
        glow = rng.random() < 0.25
        hue = [(0.85, 0.60, 0.10), (0.10, 0.10, 0.12), (0.75, 0.15, 0.10), (0.20, 0.70, 0.60)][int(rng.integers(4))]
        for x, y, zz in self.eyes:
            p = (top + (x, y, zz)) * z
            s.ball(h * 0.17 * z, ("lit", hue, 1.0) if glow else ("glass", hue, 0.05), p, 6 if far else 10,
                   10 if far else 16)
            if not glow and hue[0] > 0.2:
                w = np.array([np.sign(x), 0.05, 0.45])
                w /= np.linalg.norm(w)
                s.ball(h * 0.09 * z, ("rubber", (0.01, 0.01, 0.01)), p + w * h * 0.10 * z, 5, 8, (0.8, 1.4, 0.8))
        horn = ("shell", tuple(np.clip(self.other * 0.7 + 0.15, 0, 1)))
        n = 8 if far else 14
        what = rng.random()
        if self.plan not in ("floater", "flyer") and what < 0.65:
            back, long = float(rng.uniform(-0.6, 0.8)), h * float(rng.uniform(1.0, 3.2))
            for m in (1, -1):
                a = top + (m * h * 0.45, h * 0.85, h * 0.1)
                b = a + np.array([m * 0.45, 0.8, -back * 0.5]) * long * 0.5
                c = b + np.array([m * 0.10, 0.7, back * 0.6]) * long * 0.5
                s.tube(
                    np.array([a, (a + b) / 2 + (m * 0.01, 0, 0), b, (b + c) / 2, c]) * z,
                    np.array([0.24, 0.20, 0.15, 0.09, 0.015]) * h * z, horn, n)
        for i in range(0 if far else 5):  # teeth
            for m in (1, -1):
                y = -h * 0.12
                s.lathe([(h * 0.05 * z, 0), (0, h * 0.16 * z)], ("shell", (0.85, 0.82, 0.72)), 5,
                        place((top + (m * h * 0.30, y, h * 0.8 + self.snout * (0.2 + 0.18 * i))) * z, pitch=180))
        self.fix(s, "head")
        s = Solid()
        if self.plan in ("brute", "crawler", "runner", "hopper") and rng.random() < 0.7:
            k = int(rng.integers(5, 10))  # spines or plates down its back
            plates = rng.random() < 0.5
            for i in range(k):
                t = i / (k - 1)
                p = np.array([
                    0, self.high + self.r * 1.0 + (0.12 * self.r if self.plan == "brute" else 0), self.long_ * (0.5 - t)
                ])
                big = self.r * (0.35 + 0.65 * math.sin(t * math.pi)) * (0.9 if plates else 0.7)
                if plates:
                    s.box((0.03 * z, big * z, big * 0.9 * z), horn, 0.008 * z, (p + (0, big * 0.3, 0)) * z, (1, 0.35))
                else:
                    s.lathe([(big * 0.22 * z, -0.02 * z), (big * 0.12 * z, big * 0.6 * z), (0, big * 1.3 * z)], horn, n,
                            place(p * z, pitch=-25))
        if self.plan == "floater":
            s.ball(self.r * 0.55 * z, ("lit", tuple(np.clip(self.other + 0.2, 0, 1)), 0.8), (0, 0.02 * z, 0), 8, 14)
        self.fix(s, "body")
        if self.plan == "flyer":
            for side, m in ((".l", 1), (".r", -1)):
                J = {n_: self.at[i] for i, n_ in enumerate(self.names)}
                a, b = J["wing" + side], J["wing2" + side]
                c = np.array([m * 1.35, 0.10, -0.10]) * z
                tail = np.array([m * 0.08, 0.02, -self.long_ * 0.55]) * z
                t = np.linspace(0, 1, 9)[:, None]
                for lead, trail, bone in ((a + (b - a) * t, tail + (np.array([m * 0.62, 0.10, -0.36]) * z - tail) * t,
                                           "wing" + side),
                                          (b + (c - b) * t, np.array([m * 0.62, 0.10, -0.36]) * z +
                                           (c - np.array([m * 0.62, 0.10, -0.36]) * z) * t, "wing2" + side)):
                    v = np.linspace(0, 1, 7)
                    P = lead[:, None] + (trail - lead)[:, None] * v[None, :, None]
                    P[..., 1] += np.sin(v * math.pi) * 0.03 * z
                    P[..., 2] += (np.sin(t[:, 0] * 3 * math.pi)**2)[:, None] * v**4 * 0.05 * z
                    w = Solid().grid(P, (self.stuff, tuple(np.clip(self.other * 0.8 + 0.1, 0, 1))), nor=np.broadcast_to(
                        (0.0, 1.0, 0.0), P.shape))
                    self.fix(w, bone)


_made = {}


def creature(seed=0, climate="earth", plan=None, detail=1.0, size=None):
    """A Creature (see the module doc); the same one each time for the same words. climate: one of COATS' names."""
    if plan is None:
        plan = PLANS[int(
            rng_for("hifi-plan", seed, climate).choice(len(PLANS), p=[0.24, 0.16, 0.14, 0.12, 0.14, 0.12, 0.08]))]
    if plan not in PLANS:
        raise ValueError(f"unknown plan {plan!r}: use one of {PLANS}")
    key = seed, climate, plan, round(detail, 2), size
    if key not in _made:
        _made[key] = Creature(plan, seed, climate, detail, size).build(climate)
    return _made[key]


# --------------------------------------------------------------------------- stones


def _bumps(d, seed, waves, rough=0.55, first=1.6):
    """Noise on the sphere's directions (n, 3), about -1 to 1."""
    rng = np.random.default_rng(seed)
    out, big = np.zeros(len(d)), 1.0
    for i in range(waves):
        k = first * 1.9**i
        for _ in range(4):
            w = rng.normal(size=3)
            w /= np.linalg.norm(w)
            out += big * np.sin((d @ w) * k * 3.0 + rng.uniform(0, 6.28) + np.sin((d @ np.roll(w, 1)) * k * 2.3)) / 4
        big *= rough
    return out


def cube_sides(n):
    """Directions all round: (6, n + 1, n + 1, 3), a side of a cube each: +X, -X, +Y, -Y, +Z, -Z."""
    a = np.linspace(-1, 1, n + 1)
    sides = []
    U, V = np.meshgrid(np.tan(a * math.pi / 4), np.tan(a * math.pi / 4), indexing="ij")
    for ax in range(3):
        for s in (1, -1):
            d = np.zeros(U.shape + (3, ))
            d[..., ax], d[..., (ax + 1) % 3], d[..., (ax + 2) % 3] = s, U * s, V
            sides.append(d / np.linalg.norm(d, axis=-1, keepdims=True))
    return np.stack(sides)


def rock_form(seed=0, size=1.0, waves=5, craters=None, flat=0.0):
    """What a rock() is like: (its dice, its noise's seed, how long each way, how far out its face is some way)."""
    rng = rng_for("hifi-rock", seed, round(size, 3))
    shape = rng.uniform(0.62, 1.15, 3)
    shape[1] *= 1.0 - 0.45 * flat
    seed_ = int(rng.integers(1 << 30))
    cut = [(lambda w: w / np.linalg.norm(w))(rng.normal(size=3)) for _ in range(7)]
    pits = [((lambda w: w / np.linalg.norm(w))(rng.normal(size=3)), float(rng.uniform(0.12, 0.42)))
            for _ in range(int(rng.integers(5, 12)) if craters is None and size > 8 else craters or 0)]

    def high(q):
        r = 1.0 + 0.20 * _bumps(q, seed_, waves)
        r += 0.035 * np.abs(_bumps(q, seed_ + 1, 4, 0.7, 6.0))
        for w in cut:  # broken faces
            r = np.minimum(r, 0.86 / np.maximum(q @ w, 1e-3))
        for w, big in pits:
            x = np.arccos(np.clip(q @ w, -1, 1)) / big
            r += np.where(x < 1.35, 0.16 * big * np.where(x < 1, x * x * 1.5 - 1.2, 0.3 * (1.35 - x) / 0.35), 0.0)
        return r

    return rng, seed_, shape, high


def rock_ore(d, seed_):
    """How much ore shows in a rock()'s face, some ways: 0 to 1."""
    return np.clip(1.0 - np.abs(_bumps(d, seed_ + 9, 4, 0.6, 2.2)) * 7.0, 0, 1)


def rock_crystals(s, rng, at, size, vein):
    """Crystals of its ore, standing out of a rock: into a Solid. Where each stands, one for each of its parts."""
    out = []
    for _ in range(int(rng.integers(4, 9))):
        w = rng.normal(size=3)
        w /= np.linalg.norm(w)
        p = at(w[None])[0] * size / 2
        for _ in range(int(rng.integers(2, 5))):
            q = w + rng.normal(size=3) * 0.35
            big = size * float(rng.uniform(0.04, 0.10))
            n = len(s.parts)
            s.lathe([(big * 0.18, -big * 1.0), (big * 0.26, big * 0.5), (0, big)], ("crystal", vein, 0.25), 6,
                    pointing(p, q), 5.0)
            out += [p] * (len(s.parts) - n)
    return out


def rock(seed=0, size=1.0, detail=1.0, colour=(0.42, 0.39, 0.36), vein=None, craters=None, flat=0.0, ice=False):
    """A stone or an asteroid, `size` metres across. vein: the colour of the ore in it (lit a little, so it's found);
    craters: how many (more, usually, on what's large); flat: 0 to 1, for one that lies on the ground."""
    n = max(6, int((44 if size > 8 else 26) * detail**0.7))
    D = cube_sides(n)
    d = D.reshape(-1, 3)
    rng, seed_, shape, high = rock_form(seed, size, 5 if detail > 0.4 else 3, craters, flat)
    r = high(d)
    P = (d * r[:, None] * shape * size / 2).reshape(D.shape)
    e = 0.02
    t1 = np.cross(d, np.where(np.abs(d[:, 1:2]) < 0.9, (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)))
    t1 /= np.linalg.norm(t1, axis=1, keepdims=True)
    t2 = np.cross(d, t1)

    def at(q):
        q = q / np.linalg.norm(q, axis=1, keepdims=True)
        return q * high(q)[:, None] * shape

    nor = np.cross(at(d + t1 * e) - at(d - t1 * e), at(d + t2 * e) - at(d - t2 * e))
    nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-12)
    nor *= np.sign((nor * d).sum(1, keepdims=True))
    shade = np.clip(0.75 + (r - 1.0) * 1.3, 0.35, 1.0)
    hue = np.array(colour) * (1.0 + 0.16 * _bumps(d, seed_ + 5, 3))[:, None]
    if ice:
        hue = np.array([0.72, 0.82, 0.90]) * (1.0 + 0.1 * _bumps(d, seed_ + 5, 3))[:, None]
    s = Solid()
    k = (n + 1)**2
    ore = None
    if vein is not None:
        ore = rock_ore(d, seed_)
        hue = hue + (np.array(vein) - hue) * ore[:, None] * 0.9
    for i in range(6):
        j = slice(i * k, (i + 1) * k)
        s.grid(
            P[i], ("rock" if not ice else "crystal", colour), nor=nor[j].reshape(P[i].shape), open_=shade[j],
            uv=(P[i][..., [1, 2]] if i < 2 else P[i][..., [2, 0]] if i < 4 else P[i][..., [0, 1]]) *
            (1.0 if size < 12 else 0.4))
        p = list(s.parts[-1])
        c = p[3].copy()
        c[:, :3] = np.clip(hue[j], 0, 1)
        p[3] = c
        if ore is not None:
            m = p[4].copy()
            m[:, 1] = ore[j] * 0.35
            p[4] = m
        s.parts[-1] = tuple(p)
    if vein is not None and detail > 0.4:
        rock_crystals(s, rng, at, size, vein)
    return s


# --------------------------------------------------------------------------- what grows


def _leaf(s, a, way, up, long, wide, look, droop=0.4, n=5, curl=0.0):
    """A blade or a leaf, both sides of it."""
    t = np.linspace(0, 1, n + 1)
    way, up = np.asarray(way, float), np.asarray(up, float)
    side = np.cross(way, up)
    side /= max(np.linalg.norm(side), 1e-9)
    mid = np.asarray(a, float) + way * (t * long)[:, None] - np.array([0, 1.0, 0]) * (t**2 * droop * long)[:, None]
    w = wide * np.sin(np.clip(t * 0.92 + 0.08, 0, 1) * math.pi)**0.7
    P = np.stack([
        mid - side * w[:, None] / 2 + up * (curl * w)[:, None], mid, mid + side * w[:, None] / 2 + up *
        (curl * w)[:, None]
    ], 1)
    d = np.gradient(mid, axis=0)
    nn = np.cross(np.broadcast_to(side, d.shape), d)
    nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9)
    nn = np.where((nn @ up)[:, None] < 0, -nn, nn)
    s.grid(P, look, nor=np.repeat(nn[:, None], 3, 1), open_=np.repeat((0.55 + 0.45 * t)[:, None], 3, 1).ravel())


def plant(kind="tree", seed=0, hues=((0.20, 0.36, 0.16), (0.34, 0.24, 0.16)), size=None, detail=1.0):
    """Something that grows (a geo.Solid, its foot at (0, 0, 0)). hues: (leaves, stems); size: its height in metres."""
    if kind not in PLANTS:
        raise ValueError(f"unknown plant {kind!r}: use one of {PLANTS}")
    rng = rng_for("hifi-plant", kind, seed)
    s, U = Solid(), rng.uniform
    green, wood = (np.asarray(c, float) for c in hues)
    size = size or {
        "tree": 9.0, "palm": 8.0, "bulb": 3.0, "fern": 1.1, "grass": 0.5, "shroom": 2.4, "crystal": 2.6, "tendril": 3.2,
        "cactus": 3.0
    }[kind] * float(U(0.75, 1.3))
    bark = ("rock", tuple(np.clip(wood * U(0.85, 1.15), 0, 1)))
    n = 10 if detail > 0.6 else 6

    def leaf(k=1.0):
        return "plant", tuple(np.clip(green * U(0.78, 1.22) * k, 0, 1))

    def around(i, m, off=0.0):
        t = 2 * math.pi * (i / m) + off
        return np.array([math.sin(t), 0.0, math.cos(t)])

    if kind == "tree":
        layers = rng.random() < 0.45  # flat tables, or round crowns

        def grow(p, way, long, r, deep):
            q = p + way * long
            mid = (p + q) / 2 + rng.normal(size=3) * long * 0.05
            s.tube([p, mid, q], [r, r * 0.82, r * 0.66], bark, n if deep > 1 else 6)
            if deep == 0 or (deep == 1 and detail < 0.5):
                big = size * float(U(0.13, 0.20)) * (1.0 if detail > 0.5 else 1.4)
                for _ in range(1 if layers else 2):
                    c = q + rng.normal(size=3) * big * (0.35 if not layers else 0.1)
                    m = rock_like(big, (1.35, 0.30 if layers else 0.85, 1.35), rng, detail)
                    s.merge(m(leaf()), place(c))
                    if detail > 0.6:  # leaves that stand out of it
                        for _ in range(26):
                            w = rng.normal(size=3)
                            w /= np.linalg.norm(w)
                            e = c + w * big * (0.62, 0.16 if layers else 0.42, 0.62)
                            _leaf(s, e, w, np.array([0.1, 1.0, 0.1]), big * 0.34, big * 0.16, leaf(1.1), 0.5, 3)
                return
            for i in range(int(rng.integers(2, 4))):
                w = way * 0.9 + around(i, 3, float(U(0, 6))) * float(U(0.45, 0.85)) + (0, 0.18, 0)
                grow(q, w / np.linalg.norm(w), long * float(U(0.62, 0.80)), r * 0.62, deep - 1)

        grow(np.array([0.0, -0.2, 0.0]), np.array([float(U(-0.12, 0.12)), 1.0,
                                                   float(U(-0.12, 0.12))]), size * 0.40, size * 0.032, 2)
        for i in range(5):  # roots
            w = around(i, 5, float(U(0, 1)))
            s.tube([(0, size * 0.05, 0), w * size * 0.045 + (0, 0.02, 0), w * size * 0.10 - (0, 0.10, 0)],
                   [size * 0.026, size * 0.018, size * 0.006], bark, 6)
    elif kind == "palm":
        lean = around(0, 1, float(U(0, 6))) * size * 0.12
        t = np.linspace(0, 1, 9)[:, None]
        p = lean * t**2 + np.array([0, size * 0.8, 0]) * t
        s.tube(p, size * (0.034 - 0.014 * t[:, 0]) * (1 + 0.10 * (np.arange(9) % 2)), bark, n)
        for i in range(13):
            w = around(i, 13, float(U(0, 0.3))) + (0, float(U(0.1, 0.9)), 0)
            w /= np.linalg.norm(w)
            _leaf(s, p[-1], w, (0, 1, 0), size * 0.36, size * 0.075, leaf(), 0.75, 7, -0.25)
        for i in range(4):
            s.ball(size * 0.022, ("plant", tuple(wood)), p[-1] + around(i, 4) * size * 0.03, 6, 10)
    elif kind == "bulb":  # a fat stalk with a glowing head
        glow = tuple(np.clip(green * 1.6 + 0.15, 0, 1))
        for i in range(int(rng.integers(2, 6))):
            o = around(i, 5, float(U(0, 1))) * size * float(U(0.05, 0.22))
            h = size * float(U(0.45, 1.0))
            bend = around(i, 5, 0.4) * h * 0.18
            s.tube([o - (0, 0.1, 0), o + bend * 0.3 + (0, h * 0.5, 0), o + bend + (0, h * 0.85, 0)],
                   [h * 0.030, h * 0.022, h * 0.014], leaf(0.8), n)
            r = h * float(U(0.09, 0.14))
            s.ball(r, ("lit", glow, 0.7), o + bend + (0, h * 0.85 + r * 0.6, 0), 10, 16, (1, 1.25, 1))
            for j in range(5):
                _leaf(s, o + bend + (0, h * 0.85, 0),
                      around(j, 5) + (0, 0.25, 0), (0, 1, 0), r * 2.4, r * 1.0, leaf(1.2), 0.3, 4)
    elif kind == "fern":
        m = 9 if detail > 0.5 else 5
        for i in range(m):
            w = around(i, m, float(U(0, 0.5))) + (0, float(U(0.6, 1.3)), 0)
            _leaf(s, (0, 0, 0), w / np.linalg.norm(w), (0, 1, 0), size * float(U(0.8, 1.1)), size * 0.20, leaf(), 0.55,
                  6, 0.2)
    elif kind == "grass":
        for i in range(16 if detail > 0.5 else 8):
            w = around(i, 16, float(U(0, 0.5))) * float(U(0.1, 0.5)) + (0, 1.0, 0)
            o = around(i, 16, float(U(0, 6))) * size * float(U(0, 0.35))
            _leaf(s, o, w / np.linalg.norm(w), around(i + 4, 16), size * float(U(0.6, 1.1)), size * 0.06, leaf(), 0.25,
                  3)
    elif kind == "shroom":
        cap = ("plant", tuple(np.clip(green, 0, 1)))
        for i in range(int(rng.integers(1, 4))):
            h = size * float(U(0.4, 1.0)) if i else size
            o = around(i, 3, float(U(0, 6))) * size * 0.22 * (i > 0)
            r = h * float(U(0.30, 0.45))
            m = place(o, roll=float(U(-8, 8)))
            s.lathe([(h * 0.075, -0.1), (h * 0.055, h * 0.3), (h * 0.045, h * 0.8)],
                    ("plant", tuple(np.clip(wood * 1.6, 0, 1))), n + 4, m, 60)
            s.lathe([(h * 0.045, h * 0.78), (r * 0.75, h * 0.74), (r, h * 0.70), (r * 1.02, h * 0.725),
                     (r * 0.85, h * 0.86), (r * 0.45, h * 0.96), (0, h)], cap, 2 * n + 8, m, 60)
            s.lathe([(r * 0.70, h * 0.742), (r * 0.94, h * 0.706)],
                    ("lit", tuple(np.clip(green * 1.5 + 0.1, 0, 1)), 0.4), 2 * n + 8, m)
            for _ in range(7 if detail > 0.5 else 0):
                t, q = float(U(0, 6.28)), float(U(0.2, 0.8))
                y = h * (0.99 - 0.26 * q**2)
                s.ball(r * float(U(0.05, 0.11)), ("plant", (0.88, 0.85, 0.78)),
                       (m @ (math.sin(t) * r * q, y, math.cos(t) * r * q, 1))[:3], 4, 9, (1, 0.4, 1))
    elif kind == "crystal":
        for i in range(int(rng.integers(4, 9))):
            w = around(i, 7, float(U(0, 6))) * float(U(0.0, 0.75)) + (0, 1, 0)
            h = size * float(U(0.35, 1.0))
            r = h * float(U(0.07, 0.13))
            s.lathe([(r * 0.8, -0.2), (r, h * 0.72), (0, h)],
                    ("crystal", tuple(np.clip(green * U(0.8, 1.2), 0, 1)), 0.12), 6,
                    pointing(around(i, 7) * size * 0.07, w), 5.0)
    elif kind == "tendril":
        for i in range(int(rng.integers(3, 7))):
            h, o = size * float(U(0.5, 1.0)), around(i, 6, float(U(0, 1))) * size * 0.07
            t = np.linspace(0, 1, 16)
            turn = t * float(U(1.5, 4.0)) + i
            r = h * 0.14 * t
            p = np.stack([
                o[0] * (1 + 2 * t) + np.sin(turn) * r, h * np.sin(t * 1.9) * 0.95 - 0.05, o[2] *
                (1 + 2 * t) + np.cos(turn) * r
            ], -1)
            s.tube(p, h * 0.028 * (1.05 - t), leaf(), n)
            if detail > 0.5:
                for j in range(2, 15, 2):
                    s.ball(h * 0.011, ("lit", tuple(np.clip(green * 1.7 + 0.1, 0, 1)), 0.6),
                           p[j] + (0, 0, h * 0.02 * (1.05 - t[j])), 4, 7)
    else:  # a cactus, or near enough

        def column(p, h, r):
            m = 14
            for j in range(m):
                a0, a1 = 2 * math.pi * j / m, 2 * math.pi * (j + 0.5) / m
                y = np.array([-0.1, h * 0.5, h * 0.86, h * 0.97, h])
                k = np.array([0.9, 1.0, 0.92, 0.6, 0.0]) * r
                q = [
                    np.stack([p[0] + math.sin(a) * k * w, p[1] + y, p[2] + math.cos(a) * k * w], -1)
                    for a, w in ((a0, 0.82), (a1, 1.0), (a0 + 2 * math.pi / m, 0.82))
                ]
                s.grid(np.stack(q, 1), body)

        body = leaf()
        column(np.zeros(3), size, size * 0.09)
        for i in range(int(rng.integers(1, 4))):
            w, h = around(i, 3, float(U(0, 6))), size * float(U(0.3, 0.55))
            a = np.array([0, h, 0])
            b = a + w * size * 0.20
            s.tube([a, b - (0, size * 0.02, 0), b + (0, size * 0.07, 0)], size * 0.052, body, n)
            column(b + (0, size * 0.05, 0), size * float(U(0.2, 0.4)), size * 0.056)
    return s


def rock_like(big, shape, rng, detail):
    """A leafy lump: takes its look and gives a Solid."""
    seed = int(rng.integers(1 << 30))

    def made(look):
        n, m = (9, 14) if detail > 0.5 else (5, 8)
        a, b = np.linspace(0, math.pi, n + 1), np.linspace(0, 2 * math.pi, m + 1)
        A, B = np.meshgrid(a, b, indexing="ij")
        d = np.stack([np.sin(A) * np.sin(B), np.cos(A), np.sin(A) * np.cos(B)], -1)
        r = 1.0 + 0.24 * _bumps(d.reshape(-1, 3), seed, 3, 0.6, 2.2).reshape(A.shape)
        P = d * r[..., None] * np.asarray(shape) * big / 2
        nor = d / np.asarray(shape)
        nor /= np.linalg.norm(nor, axis=-1, keepdims=True)
        return Solid().grid(P, look, nor=nor, open_=np.clip(0.62 + 0.38 * d[..., 1] + (r - 1) * 0.9, 0.3, 1).ravel())

    return made
