"""The walking frame shared by the armour, mech and titan kits: a part
hierarchy, legs posed by two-bone inverse kinematics, and the clips that
make it walk, run, fire, boost, fall and stand idle. Also the hard-surface
pieces every machine is built from (struts, armour plates, rams, joint
drums, bellows, sensor heads). Standard library only.

A frame is a procibattle.mesh.Model with meta["rig"]:

    kind     "biped" (two legs; knees forward, or back with reverse=True),
             "multi" (four or six legs splayed round the body) or
             "tracked" (a tread unit under the waist)
    hip_y    the pelvis's height at rest
    legs     [{thigh, shin, foot, coxa, hip, l1, l2, reverse, rest, foot_h,
               phase}]: part names, the hip's place on the pelvis, bone
             lengths, where the foot rests (pelvis x and z) and its gait phase
    arms     [{upper, fore, side, rest}]: rest = (upper, fore) pitch
    torso, head, wheels, jets, stride, lift, cycle (seconds per walk cycle)

Every leg is made of parts whose mesh hangs from its pivot: a biped's
thigh and shin down -Y, a multi leg's femur and tibia out along +Z of its
coxa (which turns about y to face out from the body). pose() sets every
angle from where the feet should be, so the rest pose and every frame of
every clip come from the same solver.

    m = frame model built by a kit
    rest(m)                       # knees bent, feet on the ground
    clips = walker_clips(m)       # idle, walk, run, fire, boost, die
    stand(m, phase, stride=1.0, twist=0.6, pitch=0.1, aim=(1.0, 0.0))    # or as a game has it this moment
"""

import copy
import math

from .beast import tube
from .mesh import box, cylinder
from .shapes import bevel_box

TAU = 2 * math.pi


# --------------------------------------------------------------------------- hard-surface pieces

def plate(sx, sy, sz, mat, center=(0.0, 0.0, 0.0), bevel=None, edge="frame_dark", top=None):
    """An armour plate: a bevelled box with its bevels in `edge` (a dark seam)."""
    b = min(sx, sy, sz) * 0.22 if bevel is None else bevel
    return bevel_box(sx, sy, sz, b, {"side": mat, "top": top or mat, "bottom": mat, "bevel": edge}, center)


def strut(a, b, r, mat="frame_dark", sides=6):
    """A round bar between two points."""
    return tube([a, b], [r, r], mat, sides)


def ram(a, b, r, sleeve="frame_dark", rod="hydraulic", sides=8):
    """A hydraulic ram from a to b: a fat sleeve over the first half, the bright rod out of it."""
    mid = tuple(a[i] + (b[i] - a[i]) * 0.55 for i in range(3))
    m = tube([a, mid], [r, r], sleeve, sides)
    m.merge(tube([tuple(a[i] + (b[i] - a[i]) * 0.5 for i in range(3)), b], [r * 0.55, r * 0.55], rod, sides))
    return m


def drum(r, width, axis="x", center=(0.0, 0.0, 0.0), mat="frame_dark", cap="joint_cap", sides=12):
    """A joint drum: a short cylinder with machined caps."""
    return cylinder(r, r, width, mat, sides, axis, center, cap_mats=(cap, cap))


def bellows(a, b, r, mat="bellows", rings=4, sides=10):
    """A ribbed rubber boot between two points."""
    pts, radii = [], []
    for k in range(rings * 2 + 1):
        t = k / (rings * 2)
        pts.append(tuple(a[i] + (b[i] - a[i]) * t for i in range(3)))
        radii.append(r * (1.0 if k % 2 == 0 else 0.82))
    return tube(pts, radii, mat, sides)


def greebles(m, rng, x0, x1, y0, y1, z, size, mats=("frame_dark", "vent_slats", "heat_sink"), count=6,
             facing=1):
    """Small boxes stuck on a face at depth z (facing +z, or -z with facing=-1)."""
    for _ in range(count):
        w = size * (0.4 + rng.random())
        h = size * (0.3 + rng.random() * 0.8)
        d = size * (0.15 + rng.random() * 0.3)
        x = x0 + w / 2 + rng.random() * max(0.0, x1 - x0 - w)
        y = y0 + h / 2 + rng.random() * max(0.0, y1 - y0 - h)
        m.merge(box(w, h, d, mats[int(rng.random() * len(mats))], center=(x, y, z + facing * d / 2)))
    return m


def lens(center, r, normal_z=1.0, mat="sensor_eye", rim="frame_dark", sides=10):
    """A sensor lens on a short barrel, facing +z (or -z)."""
    cx, cy, cz = center
    m = cylinder(r * 1.25, r * 1.15, r * 0.8, rim, sides, "z", (cx, cy, cz - normal_z * r * 0.2))
    m.merge(cylinder(r, r, r * 0.3, rim, sides, "z", (cx, cy, cz + normal_z * r * 0.3),
                     cap_mats=(mat, mat) if normal_z > 0 else (mat, mat)))
    return m


# --------------------------------------------------------------------------- solving legs

def _two_bone(l1, l2, d_a, d_b):
    """Angles (a1, a2) of a two-bone limb reaching a point at distance
    components (d_a, d_b) along its two reference directions; returns
    (theta of the target, alpha at the root, bend at the middle)."""
    d = math.hypot(d_a, d_b)
    d = max(abs(l1 - l2) + 1e-4, min(d, (l1 + l2) * 0.9995))
    alpha = math.acos(max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d))))
    beta = math.acos(max(-1.0, min(1.0, (l1 * l1 + l2 * l2 - d * d) / (2 * l1 * l2))))
    return d, alpha, math.pi - beta


def biped_leg(l1, l2, dy, dz, reverse=False):
    """Thigh and shin pitch (rot x) putting the ankle (dy, dz) from the hip
    (dy < 0, below). Knees forward, or back with reverse."""
    phi = math.atan2(-dz, -dy)
    _, alpha, bend = _two_bone(l1, l2, dy, dz)
    if reverse:
        return phi + alpha, -bend
    return phi - alpha, bend


def spider_leg(l1, l2, r, h):
    """Femur and tibia pitch for a leg reaching r out and h up (h < 0, down)
    from its hip, knee up."""
    theta = math.atan2(-h, r)
    _, alpha, bend = _two_bone(l1, l2, r, h)
    return theta - alpha, bend


def _set(m, name, rot=None, offset=None):
    if name and name in m.parts:
        p = m.parts[name]
        if rot is not None:
            p.rot = tuple(rot)
        if offset is not None:
            p.offset = tuple(offset)


def pose(m, pelvis=(0.0, None, 0.0), pelvis_rot=(0.0, 0.0, 0.0), feet=None, torso=(0.0, 0.0, 0.0),
         arms=None, head=(0.0, 0.0, 0.0), spin=0.0):
    """Pose a frame in place. pelvis: its offset (y None = rest height);
    feet: per leg (x, y, z) ground point in pelvis-level space (None = rest);
    arms: per arm (upper, fore) pitch (None = rest); spin: wheel turn."""
    rig = m.meta["rig"]
    hip_y = rig["hip_y"] if pelvis[1] is None else pelvis[1]
    _set(m, "pelvis", pelvis_rot, (pelvis[0], hip_y, pelvis[2]))
    _set(m, rig.get("torso"), torso)
    _set(m, rig.get("head"), head)
    for k, leg in enumerate(rig.get("legs", [])):
        f = (feet or [None] * len(rig["legs"]))[k]
        if f is None:
            f = (leg["rest"][0], 0.0, leg["rest"][1])
        hx, hy, hz = leg["hip"]
        ay = f[1] + leg["foot_h"] - (hip_y + hy)
        if rig["kind"] == "multi":
            dx, dz = f[0] - hx, f[2] - hz
            yaw = math.atan2(dx, dz)
            r = math.hypot(dx, dz)
            a1, a2 = spider_leg(leg["l1"], leg["l2"], r, ay)
            _set(m, leg["coxa"], (0.0, yaw, 0.0))
            _set(m, leg["thigh"], (a1, 0.0, 0.0))
            _set(m, leg["shin"], (a2, 0.0, 0.0))
        else:
            a1, a2 = biped_leg(leg["l1"], leg["l2"], ay, f[2] - hz, leg.get("reverse", False))
            _set(m, leg["thigh"], (a1, 0.0, 0.0))
            _set(m, leg["shin"], (a2, 0.0, 0.0))
            _set(m, leg.get("foot"), (-(a1 + a2) - pelvis_rot[0], 0.0, 0.0))
    for k, arm in enumerate(rig.get("arms", [])):
        a = (arms or [None] * len(rig["arms"]))[k] or arm["rest"]
        _set(m, arm["upper"], (a[0], 0.0, arm.get("splay", 0.0) * arm["side"]))
        _set(m, arm["fore"], (a[1], 0.0, 0.0))
    for w in rig.get("wheels", []):
        _set(m, w, (spin, 0.0, 0.0))
    return m


def rest(m):
    """Put a frame in its rest pose (and store it as the model's own pose)."""
    return pose(m)


# --------------------------------------------------------------------------- clips

def _copy(base):
    f = copy.copy(base)
    f.parts = {}
    for n, p in base.parts.items():
        f.parts[n] = copy.copy(p)
    return f


def _smooth(t):
    return t * t * (3 - 2 * t)


def _gait(rig, p, stride, lift):
    """Foot targets for walk phase p (0..1)."""
    feet = []
    for leg in rig["legs"]:
        q = (p + leg["phase"]) % 1.0
        x, z = leg["rest"]
        if q < 0.5:
            fz = z + stride / 2 - stride * (q / 0.5)
            fy = 0.0
        else:
            s = (q - 0.5) / 0.5
            fz = z - stride / 2 + stride * _smooth(s)
            fy = lift * math.sin(math.pi * s)
        feet.append((x, fy, fz))
    return feet


def _arm_swing(rig, p, amp, aim=False):
    out = []
    for arm in rig.get("arms", []):
        u, f = arm.get("aim", arm["rest"]) if aim else arm["rest"]
        if aim:
            out.append((u, f))
        else:
            s = math.sin(TAU * p + (0.0 if arm["side"] > 0 else math.pi))
            out.append((u + amp * s, f - abs(amp) * 0.5 * (1 + s) * 0.5))
    return out


def _fall(rig, t):
    """pose()'s arguments for a frame going down, t from 0 to 1."""
    hip = rig["hip_y"]
    a = _smooth(min(1.0, t * 1.6))
    b = _smooth(max(0.0, (t - 0.45) / 0.55))
    if rig["kind"] == "multi":
        feet = [(leg["rest"][0] * (1 + 0.25 * a), 0.0, leg["rest"][1] * (1 + 0.25 * a)) for leg in rig["legs"]]
        return dict(pelvis=(0.0, hip * (1 - 0.75 * a), 0.0), pelvis_rot=(0.0, 0.0, 0.18 * b), feet=feet,
                    torso=(0.2 * b, 0.0, 0.0))
    if rig["kind"] == "tracked":
        return dict(torso=(0.7 * b, 0.0, 0.25 * a), arms=[(0.1, 0.4)] * len(rig.get("arms", [])),
                    head=(0.3 * a, 0.0, 0.3 * a))
    y = hip * (1 - 0.5 * a) - hip * 0.12 * b
    arms = [(arm["rest"][0] + 0.6 * b, arm["rest"][1] + 0.3 * a) for arm in rig.get("arms", [])]
    return dict(pelvis=(0.0, y, 0.25 * hip * b), pelvis_rot=(0.55 * b, 0.0, 0.12 * a), torso=(0.45 * b, 0.0, 0.0),
                arms=arms, head=(0.3 * b, 0.0, 0.0))


def stand(m, phase=0.0, stride=0.0, twist=0.0, pitch=0.0, aim=(), kick=(), crouch=0.0, up=0.0, ground=None,
          spin=0.0, fall=0.0, sway=0.0):
    """Pose a frame as a game has it now, where clips would be too stiff: legs going one way, the torso facing
    another, each arm up or down by itself.

    phase: the walk cycle, 0..1; stride: how far it steps, in its own full strides (negative: backwards; 0 stands
    still); twist: the torso's turn, radians toward +x (its left); pitch: how far up its guns point; aim: per arm,
    0 (at rest) to 1 (raised to fire); kick: per arm, 0..1 of recoil; crouch 0..1 (1: down on its haunches to let
    somebody out); up: 0..1 of a jump, the feet drawn in; ground(x, z): the ground's height under a foot, in the
    frame's own space (None: flat); spin: wheels turned, radians; fall: 0..1 of going down for good; sway: a lean
    to its left, radians."""
    rig = m.meta["rig"]
    if fall > 0.0:
        return pose(m, spin=spin, **_fall(rig, fall))
    hip, kind = rig["hip_y"], rig["kind"]
    go = min(1.0, abs(stride))
    feet = []
    for leg in rig["legs"]:
        x, y, z = leg["rest"][0], 0.0, leg["rest"][1]
        if go > 0.01:
            (x, y, z), = _gait({"legs": [leg]}, phase if stride > 0 else -phase, rig["stride"] * stride,
                               rig["lift"] * min(1.6, 0.35 + 0.65 * abs(stride)))
        if ground is not None:
            y += ground(x, z)
        if up > 0.0:
            y += hip * 0.22 * up
            z -= hip * 0.12 * up
        feet.append((x, y, z))
    step = TAU * phase
    bob = 0.03 * go * (1 + math.cos(step * (2 if kind == "biped" else 4))) * 0.5
    y = hip * (1.0 - bob - (0.42 if kind != "tracked" else 0.0) * crouch)
    if ground is not None and feet:
        low = min(f[1] for f in feet) if up <= 0.0 else 0.0
        y += max(-0.3 * hip, min(0.3 * hip, low))
    arms = []
    for k, arm in enumerate(rig.get("arms", [])):
        a, r = aim[k] if k < len(aim) else 0.0, kick[k] if k < len(kick) else 0.0
        u0, f0 = arm["rest"]
        swing = 0.22 * go * math.sin(step + (0.0 if arm["side"] > 0 else math.pi)) * (1 - a) if arm["fore"] else 0.0
        if arm["fore"] is None:                                  # a gun on a mount: it points where it's turned
            u1, f1 = 0.0, 0.0
        elif arm.get("weapon") in ("blade", "fist", "claw", "drill"):
            u1, f1 = -1.5, -0.35                                 # drawn back to strike; the kick brings it down
        else:
            u1, f1 = -0.35, -math.pi / 2 + 0.35                  # upper arm forward, forearm level
        if arm["fore"] is None:
            arms.append((-pitch * a - 0.10 * r, 0.0))
            continue
        if arm.get("weapon") in ("blade", "fist", "claw", "drill"):
            arms.append((u0 + swing + (u1 - u0) * a + 1.5 * r, f0 + (f1 - f0) * a))
        else:
            arms.append((u0 + swing + (u1 - u0) * a - pitch * a * 0.5 + 0.10 * r,
                         f0 + (f1 - f0) * a - pitch * a * 0.5 + 0.14 * r))
    knock = max(kick, default=0.0)
    lean = 0.05 * stride if kind == "biped" else 0.0
    return pose(m, pelvis=(0.0, y, -0.02 * hip * knock), feet=feet, arms=arms, spin=spin,
                pelvis_rot=(0.0, -0.05 * go * math.sin(step) if kind == "biped" else 0.0, sway),
                torso=(lean + 0.22 * crouch - 0.05 * knock, twist, 0.0), head=(-pitch * 0.6, 0.0, 0.0))


def walker_clips(base, frames=16, run=True, fire=True, boost=None, die=True):
    """Clips for a frame: idle, walk (and run), fire, boost (with jets), die.
    Each is {"models", "fps", "loop", "rigid": True}; meta speed (m/s) on walk and run."""
    rig = base.meta["rig"]
    hip, stride, lift = rig["hip_y"], rig["stride"], rig["lift"]
    cycle = rig.get("cycle", 1.0)
    kind = rig["kind"]
    out = {}

    def frame(**kw):
        return pose(_copy(base), **kw)

    idle = []
    for k in range(12):
        t = k / 12
        b = math.sin(TAU * t)
        idle.append(frame(pelvis=(0.0, hip - 0.01 * hip * (1 - b) * 0.5, 0.0), torso=(0.02 * b, 0.0, 0.0),
                          head=(0.0, 0.35 * math.sin(TAU * t), 0.0)))
    out["idle"] = {"models": idle, "fps": 12 / max(cycle * 2.5, 0.5), "loop": True, "rigid": True}

    def locomote(mult, lift_mult, lean, bob, swing, n=frames):
        models = []
        for k in range(n):
            p = k / n
            if kind == "tracked":
                models.append(frame(torso=(0.02 * math.sin(TAU * p * 2), 0.0, 0.0), spin=TAU * p,
                                    arms=_arm_swing(rig, p, 0.0)))
                continue
            y = hip - bob * hip * 0.5 * (1 + math.cos(TAU * p * (2 if kind == "biped" else 4)))
            models.append(frame(pelvis=(0.0, y, 0.0), feet=_gait(rig, p, stride * mult, lift * lift_mult),
                                torso=(lean, 0.08 * math.sin(TAU * p) if kind == "biped" else 0.0, 0.0),
                                pelvis_rot=(0.0, -0.05 * math.sin(TAU * p) if kind == "biped" else 0.0, 0.0),
                                arms=_arm_swing(rig, p, swing)))
        return models

    out["walk"] = {"models": locomote(1.0, 1.0, 0.03, 0.03, 0.25), "fps": frames / cycle, "loop": True,
                   "rigid": True, "speed": round(2 * stride / cycle, 3)}
    if run and kind != "tracked":
        out["run"] = {"models": locomote(1.6, 1.8, 0.16, 0.06, 0.5), "fps": frames / (cycle * 0.75), "loop": True,
                      "rigid": True, "speed": round(2 * stride * 1.6 / (cycle * 0.75), 3)}
    if fire:
        models = []
        for k in range(12):
            t = k / 11
            raise_ = _smooth(min(1.0, t * 3))
            kick = math.exp(-((t - 0.45) * 10) ** 2) + 0.6 * math.exp(-((t - 0.75) * 10) ** 2)
            arms = []
            for arm in rig.get("arms", []):
                u0, f0 = arm["rest"]
                u1, f1 = arm.get("aim", (u0, f0))
                arms.append((u0 + (u1 - u0) * raise_ + 0.12 * kick, f0 + (f1 - f0) * raise_ + 0.1 * kick))
            models.append(frame(torso=(-0.04 * kick, 0.0, 0.0), arms=arms,
                                pelvis=(0.0, hip - 0.015 * hip * kick, -0.02 * hip * kick)))
        out["fire"] = {"models": models, "fps": 12, "loop": False, "rigid": True}
    if boost if boost is not None else rig.get("jets"):
        models = []
        for k in range(16):
            t = k / 15
            crouch = math.exp(-((t - 0.08) * 9) ** 2) + math.exp(-((t - 0.95) * 9) ** 2)
            up = math.sin(math.pi * min(1.0, max(0.0, (t - 0.12) / 0.78))) * hip * 1.6
            y = hip * (1 - 0.18 * crouch) + up
            feet = [(leg["rest"][0], up - (0.25 * hip * math.sin(math.pi * min(1, max(0, (t - 0.12) / 0.78)))),
                     leg["rest"][1] - 0.1 * hip * (up > 0)) for leg in rig["legs"]]
            models.append(frame(pelvis=(0.0, y, 0.0), feet=feet, torso=(0.1 * (up > 0), 0.0, 0.0),
                                arms=_arm_swing(rig, 0.25, 0.4 * (up > 0))))
        out["boost"] = {"models": models, "fps": 12, "loop": False, "rigid": True}
    if die:
        models = [frame(**_fall(rig, k / 15)) for k in range(16)]
        out["die"] = {"models": models, "fps": 10, "loop": False, "rigid": True}
    return out
