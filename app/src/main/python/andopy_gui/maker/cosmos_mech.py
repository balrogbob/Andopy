"""Mechs in a space game: seeing them, and driving them.

Machinery is a part of cosmos_view.Picture: the mechs on the ground (yours, everybody's, and what's left of them), the
big works a builder puts up, shells, beams and jets, and the holes they make. Drivers is a part of cosmos_game.Voyage:
the controls and what's written on the glass, what's heard, the page where they're bought, armed and sent about, going
down to a planet from a ship that stays up there, and having her fire on the ground. The rules are procibattle.mechs and
procibattle.barrage.
"""
import math
import random

import numpy as np

from andopy_gui import hud, imgui, rumble, scene
from andopy_gui.maker import cosmos_menu
from procibattle import barrage as B
from procibattle import citycars
from procibattle import deepspace as ds
from procibattle import genome, genomeships
from procibattle import mechs as R
from procibattle import outland as O
from procibattle.hifi.geo import place
from procibattle.universe import FACTIONS

add, sub, mul, dot, cross, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.cross, ds.unit, ds.size
ZERO = (0.0, 0.0, 0.0)
WHITE, DIM, GOLD, RED, BLUE = (238, 244, 248), (160, 182, 196), (255, 214, 120), (255, 110, 84), (130, 200, 255)
GREEN = (140, 240, 170)
LIGHT = {  # what a weapon's fire looks like: its colour, and how thick
    "repeater": ((1.0, 0.75, 0.35), 0.05), "cannon": ((1.0, 0.7, 0.35), 0.16), "lance": ((0.45, 0.8, 1.3), 0.10),
    "missiles": ((1.0, 0.65, 0.3), 0.14), "thrower": ((1.2, 0.5, 0.12), 0.10), "naval gun": ((1.0, 0.8, 0.45), 0.34),
    "naval lance": ((0.6, 0.9, 1.6), 0.28), "naval missiles": ((1.0, 0.7, 0.35), 0.26),
    "orbital": ((1.3, 0.85, 0.45), 0.9), "great beam": ((1.5, 0.45, 0.75), 1.5)
}
HEARD = {"repeater": ("mg_burst", 0.30, 1.25), "cannon": ("cannon", 0.5, 1.25), "lance": ("ray", 0.4, 1.1),
         "missiles": ("missile_launch", 0.35, 1.2), "thrower": ("steam_hiss", 0.16, 0.7),
         "naval gun": ("cannon", 0.7, 0.75),
         "naval lance": ("ray", 0.6, 0.7), "naval missiles": ("missile_launch", 0.5, 0.8)}
MOUNTS = {"shoulder.l": "Left shoulder", "shoulder.r": "Right shoulder", "chest": "Chest", "arm.r": "Arm",
          "hand.r": "Right hand", "hand.l": "Left hand", "turret": "Turret", "roof": "Roof", "nose": "Nose"}
KIND = {**{k: v[0] for k, v in citycars.CARS.items()},
        "light": "Light mech", "heavy": "Heavy mech", "tank": "Tank", "builder": "Builder",
        "colossus": "Colossus", "giant": "Space mech", "car": "Hover car"}
BUILD = list(R.WORKS)
SCARS = 60  # how many holes are kept


class Machinery:
    """What a Picture has of them."""

    def _machines(self):
        """For __init__."""
        self.beams, self.scars, self.muzzles = [], [], {}
        self.driven = None  # (when, the Model you're in, its pose, its matrix)

    def _machines_step(self, dt):
        for q in self.beams:
            q[4] -= dt
        self.beams = [q for q in self.beams if q[4] > 0]

    def beam(self, a, b, what, long=0.16, colour=None):
        """A beam or a shot, on the ground: places on the planet's axes."""
        c, r = LIGHT.get(what, LIGHT["repeater"])
        self.beams.append([a, b, colour or c, r, long, long])

    def scar(self, land, d, wide):
        """A hole, where something heavy came down."""
        self.scars.append((land.key, tuple(d), wide, random.uniform(0, 6.28)))
        del self.scars[:-SCARS]

    def blast(self, p, wide, up, what=""):
        """Something bursts on the ground."""
        r = max(1.0, wide)
        hot = (0.5, 0.9, 1.4) if what == "dome" else (1.0, 0.55, 0.2)
        self.beams.append([p, p, mul(hot, 1.6), r * 1.1, 0.30, 0.30])
        self.dirt.burst(p, int(14 + min(30, r * 2)), r * 1.6, hot, r * 0.09, 0.9, mul(up, r * 0.6))
        if what != "dome":
            self.dirt.burst(p, int(10 + min(24, r)), r * 1.0, (0.20, 0.17, 0.14), r * 0.26, 2.0, mul(up, r * 0.8),
                            r * 0.12)
            self.dirt.burst(p, 10, r * 3.0, (1.2, 0.9, 0.5), 0.06 + r * 0.012, 0.8, mul(up, r))

    # ------------------------------------------------------------------ one of them
    def mech_model(self, kind, who, much):
        return self.store.best(("mech", "colossus" if kind == "giant" else kind, who, 1), much, 3.0)

    @staticmethod
    def _under_foot(land, M, made, p, up):
        """How much higher or lower the ground is under each foot than between them."""
        if made.spec["legs"] in ("tracks", "four"):
            return None
        side = unit(cross(up, land.hips if land.mech is not None and p is land.p else (0.0, 1.0, 0.0)), (1.0, 0.0, 0.0))
        x, low = made.spec["hip"][0], land.high(up)
        lo, hi = -0.22 * made.height, 0.12 * made.height
        return [max(lo, min(hi, land.high(unit(add(p, side, x * e))) - low)) for e in (1, -1)]

    def _gait(self, made, s, step, speed):
        """(phase, stride) for so many of the rules' steps: its feet don't slide."""
        return step, min(1.25, s.tall * 0.55 / made.gait * made.scale) * min(1.0, abs(speed) / 0.8)

    def _armed(self, made, M, pose, arms, kick, who, light, far, seen=None, lost=()):
        """What's on its mounts."""
        for mount, w in arms.items():
            if genome.HOLDS.get(mount) in lost:
                continue
            if mount not in made.mounts or not w or far > 420 * made.scale:
                continue
            small = light and mount != "turret"
            m = self.store.get(("mech gun", w, who, small), 3.5)
            if m is None or "body" not in m.things:
                continue
            G = M @ made.at(pose, mount)
            if made.scale > 1.5:
                G = G @ np.diag([made.scale, made.scale, made.scale, 1.0])
            self.outs.append((m.things["body"], G @ place((0, 0, -0.22 * kick.get(mount, 0.0)))))
            if seen is not None:
                seen[mount] = (G @ np.array([0, 0.1, 1.5 if small else 2.8, 1.0]))[:3]

    def _domes(self, made, M, pose, on, kind):
        """The shields one people's heavy has on its shoulders."""
        if kind != "heavy":
            return
        m = self.store.get(("mech gun", "emitter", "aumbrel", False), 3.5)
        for mount in ("shoulder.l", "shoulder.r"):
            if m is not None and "body" in m.things and mount in made.mounts:
                self.outs.append((m.things["body"], M @ made.at(pose, mount)))
        if on:
            self._globe((M @ np.array([0, made.height * 0.5, 0, 1.0]))[:3], made.height * 0.72,
                        mul((0.25, 0.75, 1.0), 0.32 + 0.08 * math.sin(self.time * 13)), 7)

    def _flames(self, made, M, pose, hard=1.0):
        """Out of its jets."""
        for bone, at, way, r in made.jets:
            r = r * made.scale
            a = (M @ np.array([*made.spot(pose, made.names[bone], at), 1.0]))[:3]
            w = unit(tuple(M[:3, :3] @ pose[bone][:, :3] @ np.asarray(way, float)))
            k = hard * (0.9 + 0.1 * math.sin(self.time * 50 + at[0]))
            self.glow.dot(a, r * 2.2, mul((0.4, 0.65, 1.2), k))
            self.glow.streak(a, add(a, w, r * 11 * k), r * 0.85, mul((0.35, 0.6, 1.3), 0.7 * k))
            self.glow.streak(a, add(a, w, r * 5 * k), r * 0.4, mul((1.0, 1.0, 1.2), k))
        T, eye, _ = self.on
        for bone, at, way, r in made.jets[:2]:
            if random.random() < 0.7:
                a = (M @ np.array([*made.spot(pose, made.names[bone], at), 1.0]))[:3]
                p = tuple(T[:3, :3].T @ a + eye)
                self.dirt.one(p, add(mul(unit(p), -26.0), [random.gauss(0, 2) for _ in range(3)]), (0.35, 0.45, 0.7),
                              0.25,
                              0.5, 1.2)

    def _mech_mob(self, land, m, stand, eye, far):
        """Somebody's (or one of yours that you're not in)."""
        if far > max(1500, m.size * 40):
            return
        k = m.look
        if k["mech"] in citycars.CARS:
            return self._car_mob(land, m, stand, eye, far)
        s = R.spec(k["mech"], k["who"])
        q = self.mech_model(k["mech"], k["who"], self.much(m.size, far))
        if q is None or "body" not in q.things:
            return
        made, up = q.made, unit(m.p)
        down = m.mode == "down"
        d = land.slope(up, 3.0) if made.spec["legs"] in ("tracks", "four") and far < 300 else None
        M = stand(add(m.p, up, m.lift), m.way, d)
        phase, stride = self._gait(made, s, k["step"], 0.0 if down else m.speed)
        rest = bool(k.get("empty")) or down
        lost = k.get("lost", ())
        ground = None
        if far < 90 and not m.lift and made.spec["legs"] not in ("tracks", "four"):
            side = unit(cross(up, m.way))
            low, x = land.high(up), made.spec["hip"][0]
            ground = [max(-0.22 * m.size, min(0.12 * m.size, land.high(unit(add(m.p, side, x * e))) - low))
                      for e in (1, -1)]
        pose = made.pose(phase, stride, (0.0, 1.0), k["twist"], k["pitch"], 0.7 if k.get("empty") else 0.0,
                         min(1.0, m.lift / 2.0), min(1.0, m.down / 1.5) if down else 0.0,
                         0.0 if rest else 1.0 if m.mode == "fight" else 0.4, k["kick"], k.get("blow") or 0.0,
                         ground=ground,
                         time=self.time + m.seed, lost=lost)
        burn = (1.0, 0.85, 0.6, 0.55) if self.quiet.get(("mob", m.id), 0) > self.time else None
        row = q.things["body"], M, pose
        self.outs.append(row + ({"burn": burn}, ) if burn else row)
        self._armed(made, M, pose, k["arms"], k["kick"], k["who"], k["mech"] in ("light", "tank"), far, lost=lost)
        if k["who"] == "genome" and down:
            if random.random() < 0.2:
                self.dirt.one(add(m.p, up, m.size * 0.2), add(mul(up, 1.2), [random.gauss(0, 0.8) for _ in range(3)]),
                              (1.2, 0.35, 0.6), 0.08, 1.4, 0.2)
            return
        if s.gift == "domes":
            self._domes(made, M, pose, not down and land.u.time < k.get("up", -99.0) + 6.0, k["mech"])
        if m.lift > 0.3 and not down:
            self._flames(made, M, pose, 0.8)
        if down and m.down < 40 and random.random() < 0.35:
            self.dirt.one(add(m.p, up, m.size * 0.25), add(mul(up, 2.5), [random.gauss(0, 0.6) for _ in range(3)]),
                          (1.0, 0.4, 0.1) if m.down < 14 else (0.13, 0.12, 0.11), 0.3, 1.8, 0.5)
        elif not down and m.health < m.most * 0.4 and random.random() < 0.15:
            self.dirt.one(add(m.p, up, m.size * 0.7), add(mul(up, 2.0), [random.gauss(0, 0.6) for _ in range(3)]),
                          (0.16, 0.15, 0.14), 0.2, 1.6, 0.5)

    # ------------------------------------------------------------------ the one you're in
    def drive_pose(self, game):
        """(Model, pose, where it stands and how it's turned on the planet's axes: a 4x4 matrix) of yours, or None."""
        land = game.land
        if self.driven is not None and self.driven[0] == (self.time, land.p, land.pitch, id(land.mech)):
            return self.driven[1:]
        q = land.mech
        m = self.mech_model(q["kind"], q["who"], 1.0)
        if m is None or "body" not in m.things:
            return None
        made, s, up = m.made, R.spec(q["kind"], q["who"]), land.up
        off = size(land.p) - land.R - land.high(up)
        high = min(1.0, max(0.0, off - 0.6) / 3.0)
        legs = made.spec["legs"] not in ("tracks", "four")
        d = unit(land.slope(up, 3.0)) if not legs and high < 0.1 else up
        z = unit(sub(land.hips, mul(d, dot(land.hips, d))))
        P = np.eye(4)
        P[:3, 0], P[:3, 1], P[:3, 2], P[:3, 3] = cross(d, z), d, z, land.p
        phase, stride = self._gait(made, s, land.stepped, land.speed if land.on else 0.0)
        right = cross(land.hips, up)
        v = land.vel
        lean = (max(-0.35, min(0.45, dot(v, land.hips) * 0.012)) * high, max(-0.3, min(0.3, dot(v, right) * 0.012)) *
                high)
        ground = None
        if legs and high < 0.1:
            low, x = land.high(up), made.spec["hip"][0]
            ground = [max(-0.22 * s.tall, min(0.12 * s.tall, land.high(unit(add(land.p, right, -x * e))) - low))
                      for e in (1, -1)]
        # (just down from high up, it gives at the knees)
        pose = made.pose(phase, stride, (0.0, 1.0), land.twist, land.pitch,
                         max(game.sunk, 0.6 * (land.dropping and off < 40)),
                         high, 0.0, 1.0, land.kicks, land.swing, 1.0 if land.gliding else 0.0, lean,
                         1.0 if game.acts.get("dig") and q["kind"] == "builder" or land.raising else 0.0, ground,
                         self.time, min(1.0, land.gun * 2.0), q.get("lost", ()))
        self.driven = (self.time, land.p, land.pitch, id(land.mech)), m, pose, P
        return m, pose, P

    def mech_eye(self, game):
        """Where the driver's eye is, on the planet's axes; None till it's been made."""
        if game.land.mech["kind"] in citycars.CARS:
            got = self._auto(game)
            return tuple(map(float, (got[1] @ np.array([*self.auto_eye(got[0].made), 1.0]))[:3])) if got else None
        if game.land.mech["kind"] == "car":
            got = self._car(game)
            return tuple(map(float, (got[1] @ np.array([*got[0].made.eye, 1.0]))[:3])) if got is not None else None
        got = self.drive_pose(game)
        if got is None:
            return None
        m, pose, P = got
        p = P @ np.array([*m.made.seat(pose)[:3, 3], 1.0])
        return tuple(map(float, p[:3]))

    def _your_mech(self, game, land):
        if land.mech["kind"] in citycars.CARS:
            return self._your_auto(game, land)
        if land.mech["kind"] == "car":
            return self._your_car(game, land)
        got = self.drive_pose(game)
        if got is None:
            return
        m, pose, P = got
        made, q = m.made, land.mech
        s = R.spec(q["kind"], q["who"])
        T, eye, scale = self.on
        M = np.eye(4)
        M[:3, :3] = T[:3, :3] @ P[:3, :3] * scale
        M[:3, 3] = T[:3, :3] @ (P[:3, 3] - eye) * scale
        burn = (1.0, 0.8, 0.6, 0.4) if self.quiet.get("mech", 0) > self.time else None
        if land.dropping:
            burn = (1.0, 0.45, 0.15, 0.75 if made.scale < 5 else 0.3)
        shown = pose
        if game.view == "eyes" and q["kind"] != "tank":  # (you're in its chest: that and its head would be in the way)
            shown = pose.copy()
            for n in ("torso", "head"):
                if n in made.index:
                    shown[made.index[n]] = 0.0
        more = {"cast": pose} if shown is not pose else {}
        if burn:
            more["burn"] = burn
        row = m.things["body"], M, shown
        self.outs.append(row + (more, ) if more else row)
        self.muzzles = {}
        light = q["kind"] in ("light", "tank")
        self._armed(made, M, pose, q["arms"], land.kicks, q["who"], light, 0.0, self.muzzles, q.get("lost", ()))
        if "beam" in made.mounts and "beam" not in q.get("lost", ()):
            a = (M @ made.at(pose, "beam") @ np.array([0, 0, 0.6, 1.0]))[:3]
            self.muzzles["beam"] = a
            if land.gun > 0.25:  # filling
                k = land.gun
                flicker = 0.8 + 0.2 * math.sin(self.time * 60)
                self.glow.dot(tuple(a), 0.5 + 2.2 * k, mul((1.5, 0.45, 0.75), k * flicker))
                for _ in range(3):
                    v = [random.gauss(0, 2.2) for _ in range(3)]
                    self.glow.streak(add(tuple(a), v), add(tuple(a), v, 0.6), 0.05, mul((1.5, 0.45, 0.75), k))
        if land.guarded > 0:
            self._globe((M @ np.array([0, made.height * 0.5, 0, 1.0]))[:3], made.height * 0.66,
                        mul((1.0, 0.3, 0.55), 0.55 * land.guarded), 7)
        back = T[:3, :3].T / scale
        self.muzzles = {k: tuple(map(float, back @ p + eye)) for k, p in self.muzzles.items()}
        if s.gift == "domes":
            self._domes(made, M, pose, land.shield_up, q["kind"])
        if land.jetting:
            self._flames(made, M, pose)
        if land.dropping:
            for _ in range(3):
                self.dirt.one(add(land.p, [random.gauss(0, s.tall * 0.3) for _ in range(3)]), mul(land.up, 20.0),
                              (1.0, 0.5, 0.15), 0.5, 0.5, 1.0)
        if land.beam:
            for e in ("arm.l", "arm.r"):
                bone = e.replace("arm", "fore")
                if bone in made.index:
                    a = (M @ np.array([*made.spot(pose, bone, (0, -made.spec["arm"][1], 0)), 1.0]))[:3]
                    b = T[:3, :3] @ (np.asarray(land.beam, float) - eye) * scale
                    self.glow.streak(tuple(a), tuple(b), 0.10, (1.0, 0.55, 0.2))
            self.glow.dot(tuple(b), 1.2, (1.0, 0.6, 0.25))
            land.beam = land.beam if q["kind"] == "builder" else None

    def _mech_cab(self, game):
        """What's round you as you drive, seen from its seat: for Picture._inside."""
        if game.land.mech["kind"] in citycars.CARS:
            return None
        if game.land.mech["kind"] == "car":
            return self._car_cab(game)
        got = self.drive_pose(game)
        if got is None or self.on is None:
            return None
        m, pose, P = got
        if "tub" not in m.things:
            return None
        T, eye, scale = self.on
        M = np.eye(4)
        M[:3, :3], M[:3, 3] = T[:3, :3] @ P[:3, :3] * scale, T[:3, :3] @ (P[:3, 3] - eye) * scale
        return M, [(m.things["tub"], M @ m.made.cab(pose))], None

    # ------------------------------------------------------------------ everything else on the ground
    def _works_stand(self, game, land, stand, eye):
        """Works, shells, beams, and the holes in the ground."""
        T, _, scale = self.on
        turn = T[:3, :3]

        def seen(p):
            return tuple(map(float, turn @ (np.asarray(p, float) - eye) * scale))

        for w in land.works_here():
            p = land.work_at(w)
            far = float(np.linalg.norm(np.asarray(p) - eye))
            if far > 2500:
                continue
            m = self.store.afield("big_" + w["kind"])
            if m is None:
                continue
            up, high = unit(p), R.WORKS[w["kind"]][3][1]
            left = 1.0 - w["done"]
            M = stand(add(p, up, -high * left * 0.96), tuple(w["face"]), up)
            self.outs.append((m.things["body"], M))
            if left > 0 and land.raising is w:
                for _ in range(2):
                    a, r = random.uniform(0, 6.28), R.WORKS[w["kind"]][3][0] * 0.5
                    q = add(add(p, tuple(w["face"]), math.cos(a) * r), cross(up, tuple(w["face"])), math.sin(a) * r)
                    self.dirt.one(add(q, up, 0.3), add(mul(up, 1.5), [random.gauss(0, 0.5) for _ in range(3)]),
                                  (0.22, 0.19, 0.16), 0.5, 1.4, 0.7)
            elif w["kind"] == "dome" and not left:
                self._globe(seen(p), 60.0, mul((0.2, 0.55, 1.0), 0.05 + 0.02 * math.sin(self.time * 2)), 9)
            elif w["kind"] in ("uplink", "tower") and not left and self.time % 1.6 < 0.3 and far < 1500:
                self.glow.dot(seen(add(p, up, high + 0.3)), 1.4, (1.0, 0.3, 0.2) if w["kind"] == "tower"
                              else (0.3, 0.8, 1.0))
        for key, d, wide, a in self.scars:
            p = mul(d, land.R + land.high(d))
            if key == land.key and np.linalg.norm(np.asarray(p) - eye) < 90 + wide * 40:
                m = self.store.afield("crater", "league", int(a * 10) % 3)
                if m is not None:
                    M = stand(add(p, d, 0.02 * wide), (math.sin(a), math.cos(a), 0.3),
                              unit(land.slope(d, max(3.0, wide))))
                    M[:3, :3] *= wide
                    self.outs.append((m.things["body"], M))
        for q in land.shells:
            if q.what == "grenade":
                m = self.store.get(("tool", "grenade", "league"), 2.0)
                if m is not None and "body" in m.things:
                    self.outs.append((m.things["body"], stand(q.p, unit(q.vel)) @ place(pitch=q.left * 500.0)))
                self.glow.dot(seen(q.p), 0.10, (0.2, 0.5, 0.7))
                continue
            c, r = LIGHT.get(q.what, LIGHT["cannon"])
            v = unit(q.vel)
            a, long = seen(q.p), min(60.0, size(q.vel) * 0.03)
            far = size(a)
            r = max(r, far * 0.0016)
            self.glow.dot(a, r * 2.6, c)
            self.glow.streak(a, seen(sub(q.p, mul(v, long))), r, mul(c, 0.9))
            if "missiles" in q.what and random.random() < 0.8:
                self.dirt.one(q.p, [random.gauss(0, 0.8) for _ in range(3)], (0.24, 0.22, 0.20), 0.25, 0.9, 0.7)
        for q in getattr(land, "incoming", ()):          # (what's coming at a blade: procibattle.warding)
            a, b = np.asarray(seen(q.p)), np.asarray(seen(sub(q.p, mul(q.vel, 0.03))))
            c, r = (0.45, 0.9, 1.0) if q.back else (1.0, 0.42, 0.18), max(0.035, size(a) * 0.0016)
            self.glow.dot(a, r * 3.5, c)
            self.glow.streak(b, a, r, mul(c, 1.5))
            self.glow.streak(b, a, r * 0.35, (1.5, ) * 3)
        for a, b, c, r, t, long in self.beams:
            k = t / long
            if a is b or a == b:
                self.glow.dot(seen(a), r * (2.2 - 1.2 * k), mul(c, k * k))
                self.lamps.append((np.asarray(seen(a)), mul(c, 2.0 * k), r * 7 + 8))
                continue
            a, b = seen(a), seen(b)
            self.glow.streak(a, b, max(r * (0.5 + k), size(a) * 0.0009), mul(c, 1.3 * k))
            self.glow.streak(a, b, max(r * 0.35, size(a) * 0.0004), (1.5 * k, ) * 3)

    def work_plan(self, land, kind, ok):
        """The outline of what a builder's about to put up."""
        m = self.store.afield("big_" + kind)
        if m is None:
            return
        d, way = land.work_spot(kind)
        M = self.stand(mul(d, land.R + land.high(d)), way, d)
        self.outs.append((m.things["body"], M, {"burn": (0.3, 1.0, 0.6, 0.55) if ok else (1.0, 0.3, 0.2, 0.55)}))


# ------------------------------------------------------------------------------------------------- the game's part
class Drivers:
    """What a Voyage has of them."""

    raise_kind = None  # what a builder's about to put up
    sunk = 0.0  # how far your mech's gone down on its knees
    marking = 0.0

    def can_mech(self, what):
        """Whether the mech you're in has a use for a key: what HELP says it does."""
        s, L = R.spec(self.mech_on()["kind"], self.mech_on()["who"]), self.land
        return {"jets": s.kind in ("light", "giant", "car", *citycars.HOVER) or s.gift == "leap",
                "arms": bool(s.mounts),
                "shoulders": bool(s.mounts) and s.gift not in ("leap", "ship", "hover"),
                "great beam": s.gift == "leap", "arm cannon": s.gift == "ship",
                "strike": s.kind not in ("tank", "car", *citycars.CARS),
                "build": s.kind == "builder", "your ship fires": bool(L.yours_over())}.get(what, True)

    def mech_on(self):
        """The mech you're in, or None."""
        return self.land.mech if self.mode == "foot" and self.land is not None else None

    # ------------------------------------------------------------------ hands
    def _drive(self, dt):
        """For _walk: at a mech's controls."""
        c, L, a = self.ctl, self.land, self.acts
        dx, dy = self._turning()
        x, z = self._moves()
        q = L.mech
        k = 1.0 if q["kind"] in ("light", "tank", "car", *citycars.CARS) else 0.7
        if "d" in self.hits:
            self.running = not self.running
        run = c.down("shift_l", "shift_r") or self.running and c.touch
        self.building = None
        fire, second = self._shoots("a", 1), self._shoots("b", 3)
        if q["kind"] == "colossus" and (c.tap("b") or "f" in self.hits):
            self.open("Bases")
            return
        if q["kind"] == "builder":
            if c.tap("b") or "f" in self.hits:
                self.raise_kind = None if self.raise_kind else BUILD[0]
                self.sound("ui_click", 0.3)
            step = (1 if c.wheel < 0 else -1) if c.wheel else int(c.tap("x") or "g" in self.hits)
            if step:
                self.raise_kind = BUILD[(BUILD.index(self.raise_kind) +
                                         step) % len(BUILD)] if self.raise_kind else BUILD[0]
            if self.raise_kind and (c.tap(1) and c.locked or "a" in self.hits):
                why = L.raise_work(self.raise_kind)
                if why:
                    self.say(why, 2.0)
                    self.sound("ui_error", 0.25)
                else:
                    self.raise_kind = None
            fire = fire and not self.raise_kind
        else:
            self.raise_kind = None
        if c.tap("r") or "g" in self.hits and q["kind"] != "builder":
            if L.blow():
                self.sound("weights_clank", 0.3, 0.7)
        if c.tap("l"):
            self.torch = not self.torch
        a.update(move=(x, z), run=run, jump=c.down("space") or self.btn["c"].held, look=(dx * k, -dy * k), fire=fire,
                 dig=second, scan=c.tap("q") or "e" in self.hits)
        self.reins.feed(a, dt)
        self.near = None
        if c.tap("e", "f") or "i" in self.hits:
            if L.on and q.get("craft") and L.speed < 6:
                self._dim(lambda: self._walk_off(True))
            elif L.on and L.speed < 6:
                L.get_off()
                self.raise_kind = None
                self.sound("lever", 0.35, 0.8)
            else:
                self.say("Not while it's moving")

    def _fire_support(self):
        """T, on foot or in a mech: your ship fires on what you're looking at. For _walk."""
        c, L = self.ctl, self.land
        if not (c.tap("t") or "k" in self.hits):
            return
        if not L.yours_over():
            self.say("There's no ship of yours over you with guns", 2.0)
            self.sound("ui_error", 0.25)
            return
        eye, aim = L.eye(), L.aim()
        _, d = L.ray(eye, aim, 2600.0)
        p = add(eye, aim, d)
        near = L.danger(p)
        why = L.call_fire(p)
        if why:
            self.say(why if why != "They're loading" else f"They're loading: {L.ready_in():.0f} s", 1.6)
            self.sound("ui_error", 0.25)
        elif near:
            self.say("That's close. Get down!", 2.5)

    # ------------------------------------------------------------------ what's happened
    def _mech_event(self, e):
        """For _foot_events: whether it was one of these."""
        L, u, pic, k = self.land, self.u, self.pic, e[0]
        if self._giant_event(e):
            return True
        if k == "beam" and e[3] == "great beam":
            a = pic.muzzles.get("beam", e[1])
            c, r = LIGHT["great beam"]
            pic.beam(a, e[2], "great beam", 1.1)
            pic.beams.append([a, a, mul(c, 1.5), 7.0, 0.3, 0.3])
            self.shake, self.kick = 1.6, 1.0
            self.sound("thunder", 0.8, 0.7)
            self.sound("ray", 0.7, 0.4)
            rumble.pulse(0.8, 1.0)
            return True
        if k == "great beam":
            hit = B.skyward(self.sc, L, e[1], e[2])
            if hit is None:
                self.note("Nothing up there was in the way of that", False)
                return True
            ship = self.sc.ship if hit == "you" else hit.ship
            p = B.where(self.sc, L, ship.at)
            r = max(ship.spec["long"], math.dist(p, L.p) * 0.012)
            pic.beams += [[p, p, (1.6, 0.8, 0.9), r * 1.6, 2.4, 2.4], [p, p, (1.4, 0.7, 0.3), r * 3.0, 0.8, 0.8]]
            self.sound("thunder_far", 0.7, 0.6)
            if hit == "you":
                self.note(f"That was the {u.ship.name}. She's hardly holding together", False)
            else:
                self.note(f"The {hit.name} is gone")
                self.kill = 1.0
                self.did("skyshot")
            return True
        if k == "part":
            p = e[2]
            pic.blast(p, 3.0, L.up, "dome")
            pic.dirt.burst(p, 12, 7.0, (0.10, 0.10, 0.12), 0.35, 1.8, mul(L.up, 5.0))
            self.shake = max(self.shake, 0.7)
            self.sound("explosion", 0.4, 1.2)
            return True
        if k == "disabled":
            if e[2]:
                self.view, self.shake = "eyes" if self.view == "eyes" else "chase", 1.4
            self.note(f"The {e[1]['name']} is down, not gone. Leave it be for a day, and it's whole again", False)
            self.sound("unit_lost", 0.5)
            return True
        if k in ("beam", "shot", "fired"):
            what = e[3]
            if what not in R.WEAPONS:
                return False
            a, b = e[1], e[2]
            mine = L.mech is not None and math.dist(a, L.p) < 14 + R.spec(L.mech["kind"],
                                                                          L.mech["who"]).tall * 1.3 and (
                k == "fired" and e[4] == 0 or k != "fired" and L.kicks and max(L.kicks.values()) > 0.98)
            if mine:
                mount = next((i for i, w in L.mech["arms"].items() if w == what and L.kicks.get(i, 0) > 0.98), None)
                a = pic.muzzles.get(mount, a)
                self.kick = max(self.kick, 0.5)
                self.shake = max(self.shake, {"naval gun": 0.5, "cannon": 0.22}.get(what, 0.04))
                rumble.pulse(0.06, 0.5 if "naval" in what or what == "cannon" else 0.2)
            far = math.dist(a, L.p)
            if what == "thrower":
                way = unit(sub(b, a))
                for _ in range(5):
                    pic.dirt.one(a, add(mul(way, random.uniform(34, 48)), [random.gauss(0, 3) for _ in range(3)]),
                                 (1.0, random.uniform(0.35, 0.6), 0.1), 0.35, 0.8, 1.6)
            else:
                c, r = LIGHT[what]
                pic.beams.append([a, a, mul(c, 1.3), 0.5 + r * 5, 0.07, 0.07])
                if k != "fired":
                    pic.beam(a, b, what, 0.07 if what == "repeater" else 0.5 if "naval" in what else 0.3)
                    pic.dirt.burst(b, 5, 6.0, (1.0, 0.8, 0.5), 0.07 + r * 0.5, 0.4)
                    if k != "fired" and "lance" in what:
                        pic.beams.append([b, b, c, 1.5 + r * 8, 0.25, 0.25])
            name, loud, pitch = HEARD[what]
            if far < 1500 and (what not in ("repeater", "thrower") or random.random() < 0.5):
                self.sound(name, loud / (1 + far / 60), pitch * random.uniform(0.96, 1.04), self._to_the_side(a))
            if len(e) > 4 and k != "fired" and e[4] and e[4] > 0:
                pic.quiet["mob", e[4]] = pic.time + 0.12
            return True
        if k == "boom":
            p, wide, what = e[1:4]
            up, far = unit(p), math.dist(e[1], L.p)
            pic.blast(p, wide, up, what)
            low = size(p) - L.R - L.high(up)
            if what in ("naval gun", "naval missiles", "orbital", "mech") and low < wide * 0.7 + 2:
                pic.scar(L, up, wide * (0.45 if what != "mech" else 0.6))
            self.sound("explosion" if wide > 5 else "small_explosion", min(0.8, 0.22 + wide * 0.03) / (1 + far / 140),
                       max(0.55, 1.15 - wide * 0.02), self._to_the_side(p))
            if far < wide * 9:
                self.shake = max(self.shake, min(1.6, wide / 9) * (1 - far / (wide * 9)))
                rumble.pulse(0.25, min(1.0, wide / 20))
        elif k == "dented":
            pic.quiet["mech"] = pic.time + 0.08
            self.shake = max(self.shake, min(1.0, 0.12 + e[2] * 8))
            self.sound("bump" if e[2] > 0.01 else "ricochet", 0.3, 0.8)
            rumble.pulse(0.1, min(1.0, 0.2 + e[2] * 6))
        elif k in ("tread", "stomp"):
            p, tall = e[1], e[2]
            self.sound("stomp", min(0.7, (0.16 if k == "tread" else 0.5) * tall / 8), max(0.5, 1.5 - tall * 0.06))
            if tall > 7 or k == "stomp":
                self.shake = max(self.shake, 0.10 if k == "tread" else 0.5)
                pic.dirt.burst(p, 8 if k == "tread" else 24, tall * 0.6, (0.17, 0.15, 0.12), tall * 0.06, 1.0,
                               mul(L.up, 1.0), 0.6)
            if k == "stomp":
                self.sunk = 0.9
        elif k == "crater":
            self.sunk, self.shake = 1.0, 1.6
            pic.blast(e[1], 16.0 if e[2] < 40 else 60.0, L.up)
            if not e[3]:  # (or else there's a real one)
                pic.scar(L, L.up, e[2] * 0.36)
            self.sound("explosion", 0.8, 0.6)
            rumble.pulse(0.6, 1.0)
            self.did("drop")
        elif k == "burnt":
            if not e[3]:
                pic.scar(L, unit(e[1]), e[2] * 0.36)
        elif k == "drop":
            self.sound("thunder", 0.5, 0.8)
            self.say(f"The {e[1]['name']} is away: hold on", 3.0)
        elif k == "blow":
            pic.dirt.burst(e[1], 10, 6.0, (1.0, 0.7, 0.4), 0.10, 0.4)
            self.sound("blunt_hit", 0.5, 0.6)
            self.shake = max(self.shake, 0.3 if math.dist(e[1], L.p) < 30 else 0.0)
        elif k == "stolen":
            _, q, side = e
            if q["who"] == "genome":
                self.note(f"The {q['name']}. Genome Corp never made another, and nobody's ever destroyed one")
                self.sound("quest_complete", 0.5, 0.9)
                self.did("genome")
                self.did("mech")
                return True
            self.note(f"The {q['name']} is yours now. {FACTIONS[side]['name'] if side in FACTIONS
                                                       else 'Somebody'} won't like it")
            self.sound("level_up", 0.35, 0.8)
            self.did("steal")
        elif k == "wrecked":
            self.view = self.view if self.view != "eyes" else "eyes"
            self.note(f"Your {e[1]['name']} is done for: {e[2] or 'it gave out'}", False)
            self.raise_kind, self.shake = None, 1.6
            self.sound("unit_lost", 0.5)
        elif k == "bailed":
            m = L.mobs.get(e[1])
            if m is not None:
                self.note(f"The {m.name}'s pilot is getting out: it's there for the taking")
        elif k == "won":
            _, s, side, helped = e
            who = FACTIONS[side]["name"] if side in FACTIONS else "Nobody"
            self.note(f"{s.name}: {who} hold{'s' if who == 'Nobody' else ''} the field" +
                      (", thanks to you" if helped else ""))
            if helped:
                self.sound("quest_complete", 0.4)
                self.did("front")
        elif k == "begun":
            self.sound("build_complete", 0.3, 0.7)
            self.note(f"{R.WORKS[e[1]][0]} begun: stay by it")
        elif k == "raised":
            self.note(f"{R.WORKS[e[1]['kind']][0]}: up")
            self.sound("build_complete", 0.45)
            self.did("raise")
        elif k == "salvo":
            _, name, side, p, n = e
            if side == "you":
                self.note(f"The {name} is firing: {n} on their way")
                self.sound("thunder_far", 0.4, 1.2)
                self.did("bombard")
            else:
                self.note(f"The {name} is firing on you: move!", False)
                self.sound("alarm", 0.35, 0.8)
        elif k == "incoming":
            far = math.dist(e[1], L.p)
            if far < 500:
                self.sound("whistle", 0.35 / (1 + far / 120), 0.7, self._to_the_side(e[1]))
        else:
            return False
        del u
        return True

    def _to_the_side(self, p):
        """How far to the left or right something on the ground is heard."""
        L = self.land
        v = sub(p, L.p)
        n = size(v)
        return max(-0.8, min(0.8, dot(v, L.right()) / n)) if n > 1 else 0.0

    # ------------------------------------------------------------------ what's written on the glass
    def _hud_mech(self, dl, f, k):
        """For _hud_foot, in a mech."""
        w, h, L = f.width, f.height, self.land
        q = L.mech
        s = R.spec(q["kind"], q["who"])
        ours = q["who"] == "genome"
        y = h - (78 if not ours or q["kind"] == "light" else 93) * k if not self.ctl.touch else 6 * k
        x = self.low(k)
        hud.text(dl, (x, y - 18 * k if not self.ctl.touch else y + 46 * k), GOLD,
                 f"{q['name']}, {KIND[q['kind']].lower()}"
                  if q["kind"] not in citycars.CARS else KIND[q["kind"]], 13 * k)
        rows = [("Armour", q["health"], GREEN if q["health"] > 0.35 else RED),
                ("Power", L.capacitor, (230, 170, 255) if L.capacitor > 0.2 or self.t % 0.5 < 0.3 else RED),
                ("You", *self.body_bars()[0][1:])]
        if q["who"] == "genome":
            rows[1] = ("Jets", L.capacitor, (255, 130, 190))
            if q["kind"] == "light":
                del rows[1]
            else:
                rows.insert(1, ("Shields", q.get("guard", 1.0), BLUE))
            if q.get("craft"):
                del rows[2]
        elif q["kind"] in ("tank", "builder", "colossus", *citycars.CARS) or s.kind == "heavy" and s.gift != "domes":
            del rows[1]
        for label, v, c in rows:
            self.bar(dl, x, y, 130 * k, v, c, label, k)
            y += 15 * k
        right, yy = self.right(k), h - 38 * k
        if self.ctl.touch:
            right, yy = self.btn["h"].rect()[0] - 10 * k, 14 * k + 16 * k * (len(q["arms"]) - 1)

        def line(text, colour, y):
            tw = imgui.calc_text_size(text)[0] * 13.5 * k / max(1.0, imgui.get_font_size())
            hud.text(dl, (right - tw, y), colour, text, 13.5 * k)

        for i, (mount, what) in enumerate(reversed(list(q["arms"].items()))):
            if not what:
                continue
            wait = L.cool.get(mount, 0.0)
            text = R.WEAPONS[what][0]
            if what in R.AGAIN:
                text += f"  {L.loads.get(mount, R.AGAIN[what][0])}"
            long = wait > 1.2 / R.WEAPONS[what][2]
            if genome.HOLDS.get(mount) in q.get("lost", ()):
                line(f"{R.WEAPONS[what][0]}: shot off", RED, yy - i * 16 * k)
                continue
            line(f"{text}   {wait:.0f} s" if long else text, DIM if long else WHITE, yy - i * 16 * k)
        self._hud_giant(q, line, yy - len(q["arms"]) * 16 * k, k)
        if s.gift == "leap":
            t, hue = genome.gun_in(self.u, q), (255, 130, 190)
            line("Great beam: shot off" if "beam" in q.get("lost", ()) else
                 f"Great beam   {t / ds.HOUR:.0f} h" if t else "Great beam: hold to charge", DIM if t else hue,
                 yy - len(q["arms"]) * 16 * k)
            if L.gun > 0:
                x0, r = w / 2, 60 * k
                dl.add_rect_filled((x0 - r, h / 2 + 34 * k), (x0 + r, h / 2 + 39 * k), hud.col((0, 0, 0), 0.5), 3)
                dl.add_rect_filled((x0 - r, h / 2 + 34 * k), (x0 - r + 2 * r * L.gun, h / 2 + 39 * k), hud.col(hue), 3)
            self._hud_overhead(dl, f, k)
        if q["kind"] == "builder":
            kind = self.raise_kind
            if kind:
                name, takes, secs, _, about = R.WORKS[kind]
                got = self.u.you.pack
                line(f"{name}:  " + "  ".join(f"{got.get(i, 0):.0f}/{n} {O.ITEMS[i][0].lower()}" for i,
                                              n in takes.items()) +
                     f"   {secs} s", WHITE, yy)
                line(about, DIM, yy - 16 * k)
            elif L.raising:
                r = L.raising
                line(f"{R.WORKS[r['kind']][0]}: {r['done'] * 100:.0f}%", GOLD, yy)
                if L.peace(L.work_at(r)) < 0.85:
                    line("Slow going, so soon after a battle here", RED, yy - 16 * k)
        off = size(L.p) - L.R - L.high(L.up)
        if off > 12:
            up = dot(L.vel, L.up)
            line(f"{off:,.0f} m up   {up:+.0f} m/s".replace(",", " "), RED if up < -30 and off < -up * 4 else BLUE,
                 yy - (len(q["arms"]) + 0.6 + (s.gift == "leap") + 2 * (q["kind"] in R.MIGHT)) * 16 * k)
            if q["kind"] == "light" and off > L.edge() * 0.85:
                self.did("edge")
        self._hud_marked(dl, f, k)
        # which way its legs go
        x, y, ok = self.reins.sight(f) or (*scene.middle(w, h), True)
        c, r = (x, y), 26 * k
        a = L.twist
        if abs(a) > 0.12 and ok:
            p = c[0] + math.sin(a) * r, c[1] - math.cos(a) * r
            dl.add_line((c[0] + math.sin(a) * r * 0.62, c[1] - math.cos(a) * r * 0.62), p, hud.col(WHITE, 0.55), 2.5)
        if self.raise_kind:
            why = L.may_raise(self.raise_kind)
            self.prompt(dl, why or f"{self.press('@a', 'Left button', 'FIRE')}: put it here      wheel: another      "
                        f"{self.press('b', 'B', 'BUILD')}: done", k, WHITE if not why else RED)
        elif L.dropping:
            self.prompt(dl, "Steer for where you'd like to come down", k, DIM)
        elif L.on and L.speed < 1.0 and L.calm > 6:
            more = {"builder": "what to build", "colossus": "make a base of it"}.get(q["kind"])
            self.prompt(dl, f"{self.press('e', 'E', 'USE')}: climb out" +
                        (f"      {self.press('b', 'B', 'BUILD')}: {more}" if more else ""), k, DIM)

    def _hud_marked(self, dl, f, k):
        """A frame round whoever's marked."""
        from andopy_gui.maker.cosmos_game import far_words
        L, on = self.land, self.pic.on
        p = L.mark_at()
        if p is None or on is None:
            return
        m, (T, eye, _) = L.mobs[L.marked], on
        q = T[:3, :3] @ (np.asarray(p, float) - eye)
        x, y, ok = self.spot(f, q)
        h, far = f.height, math.dist(p, L.p)
        label = f"{self.reins.name(m)}  {far_words(far)}"
        if not self.sights(f).seen(x, y, ok):
            self.pointer(dl, f, tuple(q), label, RED, k)
            return
        tall = m.size / max(1.0, far) * self.sights(f).per
        r = max(13 * k, min(0.3 * h, 0.6 * tall))
        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            e, j = (x + a * r, y + b * r), 0.35 * r
            dl.add_line(e, (e[0] - a * j, e[1]), hud.col(RED, 0.95), 2.0)
            dl.add_line(e, (e[0], e[1] - b * j), hud.col(RED, 0.95), 2.0)
        hud.text(dl, (x, y + r + 9 * k), RED, label, 12 * k, centre=True)

    def _hud_overhead(self, dl, f, k):
        """The ships that are up there, for something that can reach them."""
        L, on = self.land, self.pic.on
        if on is None or L.pitch < 0.12 or L.cave is not None:
            return
        T, eye, _ = on
        some = [("you", self.sc.ship, self.u.ship.name, GREEN)] if not (self.sc.docked or self.sc.ship.landed) else []
        for m in self.sc.movers.values():
            if m.host < 0 and m.ship.kind in ds.CLASSES and m.ship.spec["size"] not in "SM" or m.craft and m.host < 0:
                some.append((m, m.ship, m.name, GREEN if m.craft else RED if self.u.hostile("you", m.side) else DIM))
        hit = B.skyward(self.sc, L, L.eye(), L.aim(), kills=False)
        for m, ship, name, c in some:
            p = B.where(self.sc, L, ship.at)
            v = sub(p, L.p)
            far = size(v)
            if far > 4.0e5 or dot(v, L.up) < 0.05 * far:
                continue
            q = tuple(map(float, T[:3, :3] @ (np.asarray(p) - eye)))
            x, y, ok = self.spot(f, q)
            if not self.sights(f).seen(x, y, ok):
                continue
            r = max(3.0, 5.0 if m is hit else 0) * k
            dl.add_circle((x, y), r, hud.col(GOLD if m is hit else c), 0, 2.0)
            hud.text(dl, (x, y + r + 9 * k), GOLD if m is hit else c, f"{name}  {far / 1000:.0f} km", 12 * k,
                     centre=True)

    def _hud_support(self, dl, f, k):
        """What's over you."""
        L = self.land
        some = L.yours_over()
        if not some:
            return
        t = L.ready_in()
        text = f"{self.press('t', 'T', 'SHIP')}: {some[0]['name']}" + (f" and {len(some) - 1} more" if len(some) > 1
                                                                       else "") + (
            " fire there" if not t else f", loading {t:.0f} s")
        c = DIM
        if not t and self.near is None:
            eye, aim = L.eye(), L.aim()
            if self.marking <= 0:
                _, d = L.ray(eye, aim, 1200.0)
                self.marking, self.too_near = 0.3, L.danger(add(eye, aim, d))
            if self.too_near:
                text, c = text + ": too near you", RED
        self.marking -= 1 / 60
        hud.text(dl, (f.width / 2, 34 * k), c, text + ("   (firing at will)" if L.at_will else ""), 12 * k, centre=True)

    too_near = False

    # ------------------------------------------------------------------ down, and up again
    def orbiting(self):
        """Whether your ship's up there while you're down here."""
        return bool(self.u.you.more.get("orbit"))

    def may_go_down(self):
        """The number of the body under you that you could be sent down to, or None."""
        s = self.sc.ship
        if self.mode not in ("fly", "aboard") or self.parked or self.sc.docked or self.sc.suited or self.sc.podded:
            return None
        if s.body is None or s.body.star or s.height > s.body.true * 1.5 or s.landed or s.stride > 2000:
            return None
        i = self.sc.space.bodies.index(s.body) - 1
        return None if self.pic.planets[i].gas else i

    def _below(self, i):
        """Where on it: by the place you've a course for, if that's down there, or straight under you."""
        s, u, c = self.sc.ship, self.u, self.course
        way = tuple(map(float, s.body.inside(s.n)))
        L = self._land_on(i, way)
        if c and c[0] == "way" and c[1] == u.you.system and c[2] == i:
            way = tuple(c[3])
        elif c and c[0] == "place" and c[1] in u.places:
            p = u.places[c[1]]
            if p.kind == "town" and p.body == i and p.system == u.you.system:
                way = tuple(p.way)
        way = L.put_flat(way, 0.0, 130.0) if way != tuple(map(float, s.body.inside(s.n))) else way
        if L.sea and L.high(way) < 2.0:
            way = tuple(map(float, L.ground.dry(way)))
        return L, way

    def go_down(self, q=None):
        """To the ground, by the ship's boat, with a mech or without; a heavy one's dropped, with you in it."""
        i = self.may_go_down()
        if i is None:
            return False
        u, sc = self.u, self.sc
        L, way = self._below(i)
        L.walls = self._hull_wall
        self.stride = False
        u.you.more["orbit"] = [u.you.system, i]
        u.you.more.pop("ship_way", None)
        sc.auto, sc.away = ("hold", None), True
        self.mode, self.deck, self.house, self.near, self.parked = "foot", None, None, None, False
        self.view = "eyes" if self.view in ("cockpit", "eyes") else "chase"
        L.go_to(way)
        L.vel, L.pitch = ZERO, 0.0
        if q is not None and q["kind"] in ("heavy", "colossus"):
            L.drop(q, way)
        elif q is not None:
            L.set_down_mech(q, way)
            L.climb(q)
        L.overhead = B.over(sc, L.body)
        u.note("walk")
        self._pin()
        self.sound("engine_jet", 0.4, 1.3)
        return True

    def fetch_up(self):
        """The boat comes down for you, and for the mech you're in, if there's room."""
        u, L, c = self.u, self.land, self.u.ship
        q = L.mech
        if L.riding:
            L.get_off()
        if q is not None and not u.stow_mech(q, c):
            self.note(f"There's no room aboard for the {q['name']}: it stays here", False)
        L._mechs_about()
        self._up_again()

    def _up_again(self):
        self.u.you.more.pop("orbit", None)
        self.sc.away = False
        self.mode, self.deck, self.house, self.near, self.parked = "fly", None, None, None, False
        self.view, self.free, self.aim, self.lag = "chase", [0.0, 0.0], [0.0, 0.0], None
        self.raise_kind = None
        self.sound("engine_jet", 0.4, 0.9)
        self.say(f"Aboard the {self.u.ship.name}", 2.5)

    def _support_step(self, dt):
        """For _live, on foot."""
        L = self.land
        self.sunk = max(0.0, self.sunk - dt * 1.6)
        if self.slow > 0.5 or not hasattr(L, "looked_up"):
            L.looked_up = True
            L.overhead = B.over(self.sc, L.body)

    # ------------------------------------------------------------------ the page
    def page_mechs(self, f):
        u, sc = self.u, self.sc
        L = self.land if self.mode == "foot" else None
        i = self.may_go_down()
        if i is not None:
            cosmos_menu.big(f"Down to {u.system.bodies[i]['name']}")
            imgui.text_disabled("Your ship stays up here, and fires where you say. You'll be fetched when you ask.")
            if imgui.button("Go down in the boat"):
                self.shut()
                self._dim(self.go_down, "Down")
        if self.mode == "foot" and self.orbiting():
            cosmos_menu.big(f"The {u.ship.name}, over you")
            if imgui.button("Have the boat fetch you up"):
                self.shut()
                self._dim(self.fetch_up, "Up")
            if L.yours_over():
                changed, on = imgui.checkbox("She fires at will, at any enemy she sees near you", L.at_will)
                if changed:
                    L.fire_at_will(on)
                    self.sound("ui_confirm", 0.3)
                imgui.text_disabled("Her shells don't know you from anybody else.")
        self._page_giants()
        self._armour_line()
        self.page_karyon()
        told = u.vault_lines()
        lost = [q for q in u.strays() if u.stray_known(q[4])]
        if told or lost:
            cosmos_menu.big("What's said about Genome Corp")
            for text in told:
                imgui.text_wrapped(text + ".")
            v = u.vault_at()
            if len(told) >= genome.CLUES and v[1] == u.you.system and imgui.button("Set a course for the vault"):
                self.set_course(("way", v[1], v[2], v[3]), "the Genome Corp vault")
        for q in lost:
            self._stray_line(q)
        cosmos_menu.big("Yours")
        if len(u.mechs) == len(u.cars):
            imgui.text_disabled("None. They're sold in towns, and at yards; or take one somebody's left standing.")
        for q in [q for q in u.mechs if not q.get("craft") and q["kind"] not in citycars.CARS]:
            imgui.push_id(q["id"])
            self._mech_line(q, L, i)
            imgui.pop_id()
        p = self.giver if self.giver is not None and hasattr(self.giver, "owner") else u.places.get(u.you.place)
        some = u.mechs_for_sale(p) if p is not None and hasattr(p, "dock") else []
        if some:
            cosmos_menu.big("For sale")
        for kind, who, price in some:
            s = R.spec(kind, who)
            imgui.push_id(f"{kind}{who}")
            cosmos_menu.off(price <= u.you.money)
            if imgui.button(f"{s.name}: {cosmos_menu.credits(price)}"):
                way = L.put_flat(L.up, 12.0, 12.0) if L is not None else None
                got = u.buy_mech(kind, who, p, way)
                if isinstance(got, str):
                    self.note(got, False)
                    self.sound("ui_error", 0.3)
                else:
                    self.sound("coin", 0.4)
                    self.note(f"The {s.name} is yours: " + ("it's standing outside" if way else "it's gone aboard"))
                    self.did("mech")
                    if L is not None:
                        L._mechs_about()
            imgui.end_disabled()
            imgui.same_line()
            imgui.text_disabled(f"{KIND[kind]}, {s.health:,.0f} armour, {s.speed[1] * 3.6:.0f} km/h".replace(",", " "))
            imgui.text_wrapped(s.about + ".")
            imgui.pop_id()
        del sc

    def _stray_line(self, q):
        """What you've been told about a ship of Genome Corp's."""
        u, (kind, system, body, _, i) = self.u, q
        imgui.push_id(f"stray{i}")
        for text in u.stray_lines(i):
            imgui.text_wrapped(text + ".")
        if u.stray_known(i) >= 2 and system != u.you.system:
            if imgui.button(f"Set a course for {u.systems[system].name}"):
                self.set_course(("body", system, body))
        elif u.stray_known(i) >= genomeships.CLUES and \
                imgui.button(f"Set a course for the {'car' if kind == genomeships.CAR else ds.base(kind)}"):
            self.set_course(("find", f"genome-{i}"))
        imgui.pop_id()

    def _armour_line(self):
        g = O.foot(self.u)
        a = g.get("armour")
        if a is None:
            if self.giver is None or self.mode != "foot" or not self.u.allows("armour"):
                return
            cosmos_menu.big("Power armour")
            imgui.text_disabled("Over your suit: plates that mend, longer legs, better jets, and a steadier gun.")
            cosmos_menu.off(self.u.you.money >= R.ARMOUR["price"])
            if imgui.button(f"Buy it: {cosmos_menu.credits(R.ARMOUR['price'])}") and self.land.buy_armour():
                self.sound("equip", 0.5, 0.8)
                self.did("armour")
            imgui.end_disabled()
            return
        cosmos_menu.big("Power armour")
        changed, on = imgui.checkbox("Wear it", a["on"])
        if changed:
            a["on"] = on
            self.sound("equip", 0.4, 0.8)
        imgui.same_line()
        imgui.text_disabled(f"plates {a['plate'] * 100:.0f}%")

    @staticmethod
    def _mech_kind(q):
        return KIND[q["kind"]].lower()

    def _mech_line(self, q, L, i):
        u = self.u
        s = R.spec(q["kind"], q["who"])
        c = next((c for c in u.you.ships if c.id == q["ship"]), None)
        here = L is not None and q["at"][:2] == [L.system, L.body]
        far = math.dist(q["at"][2:], L.up) * L.R if here else 0.0
        driving = L is not None and q is L.mech
        where = "you're in it" if driving else f"aboard the {c.name}" if c else f"{far:.0f} m from here" if here and \
            far < 5000 else f"standing on {u.systems[q['at'][0]].bodies[q['at'][1]]['name']}" if q["at"] else "nowhere"
        imgui.set_next_item_width(150 * max(1.0, imgui.get_font_size() / 13.0))
        _, q["name"] = imgui.input_text(f"a {KIND[q['kind']].lower()}, {q['health'] * 100:.0f}% sound###name",
                                        q["name"][:20])
        imgui.same_line()
        imgui.text_disabled(where)
        imgui.text_disabled(s.about + ("" if not q["stolen"] else ". Stolen"))
        ours = q["who"] == "genome"
        if q.get("ends"):
            t = max(0, int(q["ends"] - u.time))
            imgui.text_disabled(f"It holds for {t // 60}:{t % 60:02} more")
        if ours and (q["health"] < 1.0 or q.get("lost")):
            imgui.text_disabled(f"Left alone, it's whole again in {genome.back_in(u, q) / ds.HOUR:.0f} hours. "
                                "Nobody can mend it.")
        # sending it about
        ship = u.ship
        if c is ship and L is None and i is not None:
            word = "Drop to the ground in it" if q["kind"] == "heavy" else "Take it down in the boat"
            cosmos_menu.off(q["health"] > 0)
            if imgui.small_button(word):
                self.shut()
                self._dim(lambda: self.go_down(q), "Down")
            imgui.end_disabled()
            imgui.same_line()
        if c is ship and L is not None and self._ship_by():
            if imgui.small_button("Bring it out"):
                L.set_down_mech(q)
                self.sound("lever", 0.4, 0.8)
            imgui.same_line()
        if here and not driving:
            follow = q["order"] == "follow"
            if imgui.small_button("Hold here" if follow else "Follow me"):
                why = L.order_mech(q, "hold" if follow else "follow")
                if why:
                    self.note(why, False)
                self.sound("ui_error" if why else "ui_confirm", 0.3)
            imgui.same_line()
        if here and not c and self._ship_by() and far < 260:
            cosmos_menu.off(u.mech_room(ship) >= s.bulk)
            if imgui.small_button("Take it aboard"):
                if driving:
                    L.get_off()
                u.stow_mech(q, ship)
                L._mechs_about()
                self.sound("lever", 0.4, 0.7)
            imgui.end_disabled()
            imgui.same_line()
        # what can be done to it where they know how
        p = self.giver if self.giver is not None and hasattr(self.giver, "dock") else u.places.get(u.you.place)
        shop = p is not None and bool(u.mechs_for_sale(p)) and (c is not None and c.place == p.id or here and far < 600)
        bay = here and any(w["kind"] == "bay" and w["done"] >= 1 and math.dist(L.work_at(w),
                                                                               mul(tuple(q["at"][2:]), L.R)) < 60
                           for w in L.works_here())
        ours = ours or q["kind"] == "colossus"  # (nor is that one)
        if q["health"] < 0.995 and not ours and (shop or bay or c is not None):
            cost = u.mend_mech(q, False)
            cosmos_menu.off(cost <= u.you.money)
            if imgui.small_button(f"Mend it: {cosmos_menu.credits(cost)}"):
                u.mend_mech(q)
                for m in L.mobs.values() if L is not None else ():
                    if m.look.get("own") == q["id"]:
                        m.health = m.most
                self.sound("anvil", 0.35)
            imgui.end_disabled()
            imgui.same_line()
        if shop and not driving and not ours and imgui.small_button("Sell it"):
            got = u.sell_mech(q, p)
            if L is not None:
                L._mechs_about()
            self.note(f"+{cosmos_menu.credits(got)} credits")
            self.sound("coin", 0.4)
            return
        imgui.new_line()
        k = max(1.0, imgui.get_font_size() / 13.0)
        for mount, w in list(q["arms"].items()):
            some = ["", *R.fits(q["kind"], q["who"], mount)]
            names = ["Nothing"] + [f"{R.WEAPONS[v][0]}: {cosmos_menu.credits(R.WEAPONS[v][7])}" for v in some[1:]]
            if not (shop or bay):
                imgui.text_disabled(f"  {MOUNTS[mount]}: {R.WEAPONS[w][0] if w else 'nothing'}")
                continue
            imgui.set_next_item_width(190 * k)
            changed, n = imgui.combo(MOUNTS[mount], some.index(w) if w in some else 0, names)
            if changed and some[n] != w:
                why = u.arm(q, mount, some[n])
                if why:
                    self.note(why, False)
                else:
                    for m in L.mobs.values() if L is not None else ():
                        if m.look.get("own") == q["id"]:
                            m.look["arms"] = dict(q["arms"])
                self.sound("ui_error" if why else "equip", 0.35, 0.8)
        imgui.separator()

    def _ship_by(self):
        """Whether your ship stands near you on the ground."""
        kept, L = self.u.you.more.get("ship_way"), self.land
        return bool(kept and L is not None and kept[:2] == [L.system, L.body] and math.dist(kept[2:], L.up) * L.R <
                    self.sc.ship.spec["long"] + 200)
