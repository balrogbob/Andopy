"""Animation clips for every model kind (standard library only).

A clip is a list of models: the same unit in successive poses. Sprite sheets
render each frame; the glTF exporter samples the part transforms into
keyframe animations.

    for name, clip in anim.clips("soldier", "rifle", seed=0).items():
        print(name, len(clip["models"]), clip["fps"], clip["loop"])

Clips per kind:
    soldier   idle, walk, run, aim, crouch, jump, die
    tank      idle, fire (recoil), elevate (gun angles, pick a frame)
    plane     idle, fly (propellers spinning; jets have no fly clip)
    boat      idle, plus radar (spinning) or ramp (opening) where fitted
    building  idle, build (construction stages), ruin
    prop      idle

Clips flagged "rigid" change only part transforms, so they can be exported as
glTF animations; the others (building stages) swap geometry and are sprite-only.
"""

import math

from . import units

TAU = 2 * math.pi


def _clip(models, fps, loop, rigid=True):
    return {"models": models, "fps": fps, "loop": loop, "rigid": rigid}


def _tweak(build, frames, fn):
    """Build the model once per frame and let fn(model, t) adjust it (t in 0..1)."""
    out = []
    for i in range(frames):
        m = build()
        fn(m, i / frames if frames > 1 else 0.0)
        out.append(m)
    return out


def soldier_clips(variant, seed=0, cycle=8):
    def pose(name, n, closed=True):
        # cyclic clips sample 0..(n-1)/n; one-shot clips run from 0 to 1 inclusive
        phases = [i / n for i in range(n)] if closed else [i / max(n - 1, 1) for i in range(n)]
        return [units.soldier(variant, seed, name, p) for p in phases]

    return {
        "idle": _clip(pose("idle", 1), 1, True),
        "walk": _clip(pose("walk", cycle), 10, True),
        "run": _clip(pose("run", cycle), 14, True),
        "aim": _clip(pose("aim", 1), 1, True),
        "crouch": _clip(pose("crouch", 1), 1, True),
        "jump": _clip(pose("jump", 6, closed=False), 10, False),
        "die": _clip(pose("die", 6, closed=False), 10, False),
    }


def tank_clips(variant, seed=0):
    def build():
        return units.build("tank", variant, seed)

    base = build()
    rest = base.parts["gun"].rot[0]
    gun_z = base.parts["gun"].offset[2]

    def recoil(m, t):
        g = m.parts["gun"]
        kick = [0.45, 0.3, 0.15, 0.05][min(int(t * 4), 3)]
        g.offset = (g.offset[0], g.offset[1], gun_z - kick)

    def elevate(m, t):
        g = m.parts["gun"]
        g.rot = (rest - t * 0.6, g.rot[1], g.rot[2])  # up to about 35 degrees up

    return {
        "idle": _clip([base], 1, True),
        "fire": _clip(_tweak(build, 4, recoil), 12, False),
        "elevate": _clip(_tweak(build, 5, lambda m, t: elevate(m, t * 5 / 4)), 4, False),
    }


def plane_clips(variant, seed=0, frames=4):
    def build():
        return units.build("plane", variant, seed)

    base = build()
    props = [n for n in base.parts if n.startswith("prop")]
    out = {"idle": _clip([base], 1, True)}
    if props:
        def spin(m, t):
            for n in props:
                p = m.parts[n]
                p.rot = (p.rot[0], p.rot[1], p.rot[2] + t * math.pi / 2)  # 4-fold blades: 90 degrees loops
        out["fly"] = _clip(_tweak(build, frames, spin), 24, True)
    return out


def boat_clips(variant, seed=0):
    def build():
        return units.build("boat", variant, seed)

    base = build()
    out = {"idle": _clip([base], 1, True)}
    if "radar" in base.parts:
        def spin(m, t):
            r = m.parts["radar"]
            r.rot = (r.rot[0], r.rot[1] + t * TAU, r.rot[2])
        out["radar"] = _clip(_tweak(build, 8, spin), 8, True)
    if "ramp" in base.parts:
        angle = base.meta.get("ramp_open_rotation_x", math.pi / 2 * 0.95)

        def ramp(m, t):
            r = m.parts["ramp"]
            r.rot = (angle * t * 6 / 5, r.rot[1], r.rot[2])
        out["ramp"] = _clip(_tweak(build, 6, ramp), 8, False)
    return out


def building_clips(name, seed=0):
    from . import buildings

    stages = [buildings.build(name, seed, s) for s in buildings.STAGES]
    return {
        "idle": _clip([stages[-1]], 1, True),
        "build": _clip(stages, 2, False, rigid=False),
        "ruin": _clip([buildings.build(name, seed, ruined=True)], 1, True, rigid=False),
    }


def clips(kind, variant, seed=0, **kwargs):
    """Every clip for a model: dict name -> {"models", "fps", "loop", "rigid"}."""
    if kind == "soldier":
        return soldier_clips(variant, seed, **kwargs)
    if kind == "tank":
        return tank_clips(variant, seed)
    if kind == "plane":
        return plane_clips(variant, seed)
    if kind == "boat":
        return boat_clips(variant, seed)
    if kind == "building":
        return building_clips(variant, seed)
    if kind == "prop":
        from . import props
        return {"idle": _clip([props.build(variant, seed)], 1, True)}
    raise ValueError(f"unknown kind {kind!r}")
