"""The player's own body in a headset: look down, and there they are, with arms that go to their hands and legs that
walk.

Every game that's seen from the player's own eyes has it with nothing more to do. It's whoever they are in the hub's
mirror, in the clothes they've chosen or made; where a game dresses the hands (vr.Stage.dress()), the sleeves are the
game's. There's none seen from behind or above, in a seat, or where a game draws the arms itself.

    camera.tall = 1.6                    # how high the eyes are over the feet, standing (this is what it is unsaid)
    camera.body = False                  # none here: for a game that has a body of its own to draw
    camera.sunk = 0.5                    # the game has them so much lower than that by itself (a crouch of its own)
    camera.sits = True                   # on a chair
    camera.at = x, y, z                  # where they really are, for a game that draws its world round the camera
    camera.axes = m                      # and how that place's own axes lie (3x3), if it's one that turns (a ship)
    vr.keep(body=False)                  # the player would rather have only hands (vr.likes() has it too)

The chest and hips are under the neck, wherever that leans, and turn after the head when it's gone far enough round;
the knees bend as the head goes down."""
import math
import sys
import threading

import numpy as np

from andopy_gui.presence import FLIP, STRAIGHT, crouch

STEP = 0.0030                                            # metres: how fine hands are
NECK = np.array([0.0, -0.13, 0.09])                      # where a neck is, from between the eyes
LEGS = ("thigh.l", "shin.l", "foot.l", "thigh.r", "shin.r", "foot.r")
LEAN = 0.26                                              # metres a neck leans before the feet come after it
ROUND = 40.0, 12.0                                       # degrees a head turns before the rest does: still, and going

_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 3) in vec4 color;
layout(location = 5) in vec4 bones;
layout(location = 6) in vec4 weights;
uniform mat4 at, turn;
uniform vec4 pose[BONES];
out vec3 n;
out vec4 c;
void main() {
    ivec4 b = ivec4(bones + 0.5) * 3;
    vec4 x = vec4(0.0), y = vec4(0.0), z = vec4(0.0);
    for (int i = 0; i < 4; i++) {
        x += pose[b[i]] * weights[i];
        y += pose[b[i] + 1] * weights[i];
        z += pose[b[i] + 2] * weights[i];
    }
    vec4 p = vec4(position, 1.0);
    n = mat3(turn) * vec3(dot(x.xyz, normal), dot(y.xyz, normal), dot(z.xyz, normal));
    c = color;
    gl_Position = at * vec4(dot(x, p), dot(y, p), dot(z, p), 1.0);
}
"""


def _about(a):
    return np.array([[math.cos(a), 0.0, math.sin(a)], [0.0, 1.0, 0.0], [-math.sin(a), 0.0, math.cos(a)]])


def wanted():
    from andopy_gui import vr
    return bool(vr.settings().get("body", True))


def option():
    """Whether they have one, to choose, in an ImGui window (vr.likes() has it)."""
    from andopy_gui import imgui, vr
    changed, on = imgui.checkbox("See my own body", wanted())
    if changed:
        vr.keep(body=on)


def _look(wears):
    """What to make for somebody: (people and parts, role, looks, outfit, own making, when made, sleeve)."""
    from andopy_gui import vr
    said = vr.settings()
    if wears is not None and wears != vr._own_hands():   # (the game's own: somebody in its clothes)
        role = {"suit": "suit", "metal": "armour"}.get(wears[0], "civilian")
        return "human", role, 7, "", "", None, tuple(wears[2]) if role == "civilian" else None
    me = said.get("avatar") if isinstance(said.get("avatar"), dict) else {}
    worn = said.get("worn") if isinstance(said.get("worn"), dict) else {}
    who = str(me.get("people") or "human")
    if me.get("parts") and who not in ("engine", "robot"):
        who += "*" + str(me["parts"])
    return who, str(me.get("role") or "civilian"), int(me.get("looks") or 7), str(worn.get("outfit") or ""), \
        str(worn.get("avatar") or ""), str(said.get("worn_times")), None


def make(look):
    """(the hifi.people's Person, their arrays with neither head nor hands)."""
    from procibattle.hifi import people
    name, role, seed, outfit, own, _, sleeve = look
    who = people.make(name, role, seed, 0.6, hands="fine")
    parts = [who.arrays]
    if outfit or own:
        from andopy_gui import pieces
        for n, alone in ((outfit, False), (own, True)):
            if n:
                try:
                    got = pieces.body(pieces.Shelf().open(n), who)
                except Exception:  # noqa: BLE001  (it's been thrown out, or spoilt)
                    continue
                parts = [got] if alone else [*parts, got]
    A, out, n = people.AT, {k: [] for k in ("pos", "nor", "col", "bones", "weights", "idx")}, 0
    gone = [A["head"], A["hand.l"], A["hand.r"]]
    for i, a in enumerate(parts):
        most = a["bones"][np.arange(len(a["pos"])), a["weights"].argmax(1)].astype(int)
        col = np.array(a["col"], np.float32)
        if sleeve is not None and i == 0:
            main = np.array(people.CLOTH[role][0])
            cloth = _clothing(col[:, :3], a["mat"][:, 0]) & ~np.isin(most, [A[b] for b in LEGS] + [A["hips"]])
            grey = col[cloth, :3].mean(1, keepdims=True) / main.mean()
            col[cloth, :3] = np.clip(np.array(sleeve) * np.clip(grey, 0.5, 1.5), 0, 1)
            bare = np.isin(most, [A[b] for b in ("arm.l", "arm.r", "fore.l", "fore.r")]) & ~cloth
            col[bare, :3] = sleeve                       # (all the way down, whatever they had on)
        idx = np.asarray(a["idx"])
        idx = idx[~np.isin(most[idx], gone).all(1)]
        for k, v in (("pos", a["pos"]), ("nor", a["nor"]), ("col", col), ("bones", a["bones"]),
                     ("weights", a["weights"]), ("idx", idx + n)):
            out[k].append(v)
        n += len(a["pos"])
    out = {k: np.concatenate(v) for k, v in out.items()}
    used, idx = np.unique(out["idx"], return_inverse=True)
    return who, {**{k: v[used].astype(np.float32) for k, v in out.items() if k != "idx"},
                 "idx": idx.reshape(-1, 3).astype(np.uint32)}


def _clothing(col, mat):
    from procibattle.hifi import surfaces
    return np.round(mat).astype(int) == surfaces.INDEX["cloth"]


class Steps:
    """The steps somebody takes in their own room, for a game that draws their body itself: they lean over feet that
    stay, and walk when it's further than that, or quick enough to be a step. pace: metres a second; aside: how far
    round the legs are turned from ahead (radians); back: whether they go backwards."""

    def __init__(self):
        self.base, self.pace, self.aside, self.back, self._was = None, 0.0, 0.0, False, None
        self._quick = 0.0

    def step(self, head, yaw, dt):
        """head: a Pose, in the room; yaw: which way their body's turned there (0: -Z, on round to the left)."""
        neck = (head.p + head.R @ NECK)[[0, 2]]
        dt = min(max(dt, 1e-3), 0.1)
        if self.base is None or np.linalg.norm(neck - self._was) > 0.5:  # (the room's been put another way)
            self.base, self._was, self.pace, self._quick = neck, neck, 0.0, 0.0
        self._quick += (float(np.linalg.norm(neck - self._was)) / dt - self._quick) * min(1.0, dt * 20.0)
        self._was = neck
        off = neck - self.base
        far = float(np.linalg.norm(off))
        goes = self.pace > 0.25 or self._quick > 0.45 and far > 0.08
        stays, come = 0.03 if goes else LEAN, np.zeros(2)
        if far > stays:
            come = off * (1.0 - stays / far) * min(1.0, dt * 12.0)
            self.base = self.base + come
        speed = float(np.linalg.norm(come)) / dt
        self.pace += (speed - self.pace) * min(1.0, dt * (24.0 if speed > self.pace else 10.0))
        way = 0.0
        if speed > 0.2:
            s, c = math.sin(yaw), math.cos(yaw)
            way = math.atan2(-c * come[0] + s * come[1], -s * come[0] - c * come[1])      # (0: ahead; on to the left)
            self.back = abs(way) > math.radians(100)
            if self.back:
                way -= math.copysign(math.pi, way)
        self.aside += (max(-0.9, min(0.9, way)) - self.aside) * min(1.0, dt * 8.0)


class Body:
    """A vr.Stage's."""

    def __init__(self, stage):
        self.stage, self.who, self.pose, self.shown = stage, None, None, False
        self.matrix = np.eye(4)                          # from its own axes (looking along +Z) to the player's room
        self.yaw, self.base, self.time, self.phase, self.pace, self.aside = None, None, 0.0, 0.0, 0.0, 0.0
        self._look = self._making = self._new = self._mesh = self._shader = self._was = None
        self._drop = self._quick = 0.0                   # (how fast they fall; and how fast the neck goes)
        self._neck = None
        self._fore = [None, None]                        # (each wrist, the way to the elbow), as its hand has them

    # ------------------------------------------------------------------ whose it is
    def _ready(self):
        if self._new is not None:
            look, got = self._new
            self._new = self._making = None
            if self._mesh is not None:
                self._mesh.delete()
                self._mesh = None
            self._look, self.who = look, None
            if got is not None:
                self.who, a = got
                self._mesh = m = self.stage._scene.Mesh(a["pos"], a["nor"], None, a["col"], a["idx"])
                m.attribute(5, a["bones"], 4)
                m.attribute(6, a["weights"], 4)
        wears = self.stage._wears
        look = _look(wears)
        if look != self._look and self._making is None:
            def work():
                was = sys.getswitchinterval()
                sys.setswitchinterval(0.0002)            # (each GL call of a frame's would wait 5 ms for this, else)
                try:
                    got = make(look)
                    wear = self._wear(got[0], look, wears)
                    if wear is not None:                 # (kept there: they take a while, too)
                        from procibattle.hifi import controls, hands
                        for shape in controls.SHAPES:
                            hands.make(shape, *wear, step=STEP)
                    self._new = look, got
                except Exception:  # noqa: BLE001  (without procibattle's people, or a word they don't know: none)
                    self._new = look, None
                finally:
                    sys.setswitchinterval(was)
            self._making = threading.Thread(target=work, daemon=True)
            self._making.start()

    @property
    def wanted(self):
        s, w = self.stage, self.stage.world
        return w.on and w.kind == "inside" and w.hands and w.body and s.holds is None and \
            abs(w.scale - 1.0) < 0.01 and all(h.shown or not h.here for h in s.hands) and wanted()

    @property
    def hands(self):
        """What the hands wear at the ends of its arms: (wear, colour), or None if there are none."""
        return self._wear(self.who, self._look, self.stage._wears) if self.shown else None

    @staticmethod
    def _wear(who, look, wears):
        own = who.palms.get("r")
        if look[-1] is None and wears is None and own:
            return own[0], tuple(own[1])
        return wears[:2] if wears is not None else None

    # ------------------------------------------------------------------ moving
    def step(self, dt):
        """After the game's drawn: where all of it is."""
        s = self.stage
        self.shown = False
        if not self.wanted:
            self.yaw = self._was = self._neck = None
            return
        self._ready()
        if self.who is None:
            return
        dt, who = min(max(dt, 1e-3), 0.1), self.who
        self.time += dt
        head, tall = s.head, s.world.tall
        k = tall / who.eye[1]
        going = self._going(dt)
        neck = head.p + head.R @ NECK
        ahead = -head.R[:, 2]
        if abs(ahead[1]) > 0.75:                         # (looking down at oneself, the top of the head says)
            ahead = head.R[:, 1] * (-1.0 if ahead[1] > 0 else 1.0)
        to = math.atan2(-ahead[0], -ahead[2])
        if self.yaw is None:
            self.yaw, self.base, self._quick = to, neck[[0, 2]], 0.0
        turn = (to - self.yaw + math.pi) % (2 * math.pi) - math.pi
        most = math.radians(ROUND[1] if self.pace > 0.3 else ROUND[0])
        if s.world.sits:                                 # (a chair doesn't turn for a look round)
            most = math.radians(75.0)
        if abs(turn) > most:
            self.yaw += (turn - math.copysign(most, turn)) * min(1.0, dt * 8.0)
        elif abs(turn) > 0.1 and not s.world.sits:                            # (and nobody stands twisted for long)
            self.yaw += math.copysign(min(0.6 * dt, abs(turn) - 0.1), turn)
        # the feet come after the neck: at once as they walk or it's off as quick as a step, or when it's leant too far
        moved = 0.0 if self._neck is None else float(np.linalg.norm(neck[[0, 2]] - self._neck))
        self._neck = neck[[0, 2]]
        if moved < 0.5:                                  # (else the room's been put another way)
            self._quick += (moved / dt - self._quick) * min(1.0, dt * 20.0)
        off = neck[[0, 2]] - self.base
        far = float(np.linalg.norm(off))
        steps = self.pace > 0.3 or self._quick > 0.45 and far > 0.08 and not s.world.sits
        stays = 0.03 if steps else LEAN
        come = np.zeros(2)
        if far > stays:
            come = off * (1.0 - stays / far) * min(1.0, dt * 12.0)
            self.base = self.base + come
        T = np.eye(4)
        T[:3, :3] = _about(self.yaw) @ FLIP[:3, :3]
        back = T[:3, :3].T
        go = back @ (going + (come[0] / dt, 0.0, come[1] / dt))
        self._walk(go, dt)
        sits = s.world.sits
        hangs = not sits and (any(h.hangs for h in s.hands) or self._drop < -2.5)
        pose = np.array(who.pose("sit", self.time) if sits else self._clip(who, hangs))
        down = max(0.0, s.world.sunk - (float(neck[1]) - NECK[1])) / k
        if down > 0.03 and not hangs and not sits:
            pose = crouch(who, pose, down)
        J = who.joint(pose, "neck")
        high = float(neck[1]) - J[1] * k if sits else s.world.sunk - tall
        T[:3, 3] = (self.base[0], high, self.base[1])
        T[:3, 3] -= T[:3, :3] @ np.array([J[0], 0.0, J[2]]) * k
        lean = back @ np.array([neck[0] - self.base[0], 0.0, neck[2] - self.base[1]]) / k
        self._bend(who, pose, lean)
        if abs(self.aside) > 0.02 and not hangs and not sits:         # going sideways, the legs are turned that way
            self._twist(who, pose, self.aside)
        inv = np.linalg.inv(T)
        for i, side in enumerate("lr"):
            m = self._hand(s.hands[i])
            if m is not None:
                m = inv @ m @ FLIP
                m[:3, 3] /= k
                pose = who.grasp(pose, side, m, STRAIGHT)
        for i, side in enumerate("lr"):
            a, b = (T[:3, :3] @ (who.joint(pose, n + side) * k) + T[:3, 3] for n in ("hand.", "fore."))
            h = s.hands[i]
            self._fore[i] = h.aim.R.T @ (a - h.grip.p), h.aim.R.T @ (b - a) / max(1e-6, float(np.linalg.norm(b - a)))
        A = who.index
        at = who.joint(pose, "neck") - (0.0, 0.03, 0.02)       # no head, and the collar's drawn in
        for b in ("neck", "head"):
            pose[A[b], :, :3], pose[A[b], :, 3] = 0.0, at
        self.pose, self.matrix, self.shown = pose, T @ np.diag([k, k, k, 1.0]), True

    def _going(self, dt):
        """How fast the game moves them, in their room's axes (metres a second)."""
        o, at = np.array(self.stage.world.origin, float), self.stage.world.at
        was, self._was = self._was, at.copy()
        if was is None or self.stage.blink.on:           # (that way there's no walking to be seen)
            return np.zeros(3)
        v = o[:3, :3].T @ self.stage.world.axes @ (at - was) / dt
        if float(np.linalg.norm(v)) > 14.0:              # (that's another place, not a step)
            return np.zeros(3)
        self._drop += (v[1] - self._drop) * min(1.0, dt * 12.0)
        return np.array([v[0], 0.0, v[2]])

    def _walk(self, go, dt):
        speed = float(math.hypot(go[0], go[2]))
        self.pace += (speed - self.pace) * min(1.0, dt * (24.0 if speed > self.pace else 8.0))   # (off at once)
        way, ahead = 0.0, 1.0
        if speed > 0.2:
            way = math.atan2(go[0], go[2])
            if abs(way) > math.radians(100):             # (backwards)
                way, ahead = way - math.copysign(math.pi, way), -1.0
        self.aside += (max(-0.9, min(0.9, way)) - self.aside) * min(1.0, dt * 6.0)
        self.phase += ahead * self.pace * dt / self._stride(self.pace)

    def _stride(self, v):
        """As people's own walk has it."""
        run = min(1.0, max(0.0, (v - 1.8) / 2.6))
        return 0.75 + 0.42 * min(v, 1.8) + 0.55 * run

    def _clip(self, who, hangs):
        if hangs:
            return who.pose("fall", self.time * 0.15)
        if self.pace > 0.25:                             # (the time that has its feet where they've got to)
            return who.pose("walk", self.phase * self._stride(self.pace) / self.pace, self.pace)
        return who.pose("idle", self.time)

    @staticmethod
    def _bend(who, pose, lean):
        """All over the hips leans, so that the neck's so far aside."""
        far = float(np.linalg.norm(lean))
        if far < 0.005:
            return
        A, hip = who.index, who.joint(pose, "hips")
        high = max(0.2, float(who.joint(pose, "neck")[1] - hip[1]))
        a = math.asin(min(0.85, far / high))
        x, z = lean[0] / far, lean[2] / far
        v = np.array([z, 0.0, -x])                       # (about this, up goes that way)
        K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
        R = np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K
        rest = [i for n, i in A.items() if n not in LEGS and n != "hips"]
        pose[rest, :, 3] = (pose[rest, :, 3] - hip) @ R.T + hip
        pose[rest, :, :3] = R @ pose[rest, :, :3]

    @staticmethod
    def _twist(who, pose, a):
        A, hip = who.index, who.joint(pose, "hips") * (1.0, 0.0, 1.0)
        for part, R in ((LEGS, _about(a)), (("hips", ), _about(a * 0.6))):
            i = [A[n] for n in part]
            pose[i, :, 3] = (pose[i, :, 3] - hip) @ R.T + hip
            pose[i, :, :3] = R @ pose[i, :, :3]

    def _hand(self, h):
        """Where a hand is in the player's room, as it's drawn there, or None."""
        s, w = self.stage, self.stage.world
        if not h.here:
            return None
        if not s._menus and not h.keeps:
            held = w.on_weapon(h.side)
            if held is not None:
                return np.array(held) @ FLIP             # (that one looks along +Z)
        if h.at is not None:
            return np.array(h.at)
        m = np.array(h.grip.matrix, float)
        m[:3, :3] = h.aim.R
        return m

    def forearm(self, h):
        """(where a Hand's wrist is, the way from there to the elbow), or None if there's no arm."""
        got = self._fore[h.side]
        return (h.grip.p + h.aim.R @ got[0], h.aim.R @ got[1]) if self.shown and got is not None else None

    # ------------------------------------------------------------------ drawing
    def draw(self, eye):
        if not self.shown or self._mesh is None:
            return
        from andopy_gui import vr
        if self._shader is None:
            n = f"{len(self.who.bones) * 3}"
            self._shader = self.stage._scene.Shader(_VS.replace("BONES", n), vr._SOLID_FS)
        g, s = self.stage._g, self._shader.use()
        s.set("at", (eye.projection(eye.near, eye.far) @ eye.view @ self.matrix).astype(np.float32))
        s.set("turn", self.matrix.astype(np.float32))
        s.set("tint", (1.0, 1.0, 1.0, 1.0))
        s.set("lit", 1.0)
        rows = np.ascontiguousarray(self.pose, np.float32).reshape(-1, 4)
        g.glUniform4fv(s.uniforms["pose"][0], len(rows), rows)
        self._mesh.draw()
