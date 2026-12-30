"""First-person weapons ("viewmodels"): the items kit's guns, bows, blades, staves
and tools held in a pair of arms, in view space, with the clips an FPS needs.

View space: the camera sits at the origin looking down -Z, +Y up, +X right, as
OpenGL's eye space. Draw the model with the camera's projection and no view
matrix (or the inverse view matrix as its world transform), after the world,
with depth cleared, so it never clips into walls. meta["fov"] is the vertical
field of view it was framed for and meta["near"] a near plane that keeps the
arms whole.

Parts: root (sway and bob) -> weapon -> arm_r, arm_l, mag (guns that have one),
action (what's pulled to load a gun: a slide, a bolt's handle, a pump; meta["action"]
says which, where a hand takes it, how far it goes back and whether it has to
after "each" shot), arrow and string (bows; meta["string"]: its ends and middle).
meta["scope"]: where a gun's scope is (eye, front: points in the weapon's frame) and
its radius. Fists have no weapon mesh. Sockets: "muzzle" on guns, where a
flash and the shot start (meta["flash_frames"] are the fire clip's frames to
show the flash on); "tip" on blades and tools; "focus" on magic, where a
spell leaves.

Clips: idle, walk, draw and holster for all; guns fire, reload and aim (to
the sights and back with the clip reversed); bows fire (draw and loose);
melee attack, attack_heavy and block; magic cast; picks and hammers attack.
"""

import copy
import math

from .. import assembly as asm
from .. import gear as G
from .. import rpg
from ..mesh import Mesh, Model, apply, box, compose, rot_x, rot_y, rot_z, translate
from ..registry import Param, register
from . import gear as GK
from . import items as I

LAYOUT = "folk"
FPS = 30
PI = math.pi

GUNS = ["pistol", "revolver", "smart_pistol", "smg", "rifle", "shotgun", "crossbow"]
BOWS = ["shortbow", "longbow"]
BLADES = ["sword", "longsword", "greatsword", "dagger", "katana", "axe", "battleaxe", "mace", "warhammer", "spear",
          "club", "baton", "energy_blade"]
MAGIC = ["staff", "crystal_staff", "wand", "orb"]
TOOLS = ["torch", "lantern", "pickaxe", "hammer"]
FISTS = ["fists"]
TWIST = 1.1  # radians a blade turns about its handle, edge towards the screen's centre
TWO_HANDED = {"greatsword", "battleaxe", "warhammer", "spear"}
SKINS = ["skin_pale", "skin_light", "skin_tan", "skin_olive", "skin_brown", "skin_deep", "skin_green", "skin_grey"]
SLEEVES = ["cloth_brown", "cloth_navy", "cloth_olive", "cloth_maroon", "cloth_grey", "leather", "leather_dark",
           "chainmail", "plate", "tech_suit", "camo_cloth", "denim"]
GAUNTLET = {"plate": "plate", "chainmail": "leather_dark", "tech_suit": "carbon"}  # sleeves that cover the hand

#  where the weapon sits at rest: offset (m) and rotation (rx, ry, rz) in view space
HIP = {
    "pistol": ((0.11, -0.12, -0.34), (0.0, PI + 0.06, 0.0)),
    "long": ((0.15, -0.19, -0.46), (0.0, PI + 0.12, 0.0)),
    "bow": ((-0.13, -0.08, -0.6), (0.0, PI - 0.35, -0.45)),
    "blade": ((0.18, -0.17, -0.4), (0.75, PI, 0.45)),
    "two_hand": ((0.12, -0.2, -0.45), (0.9, PI, 0.7)),
    "spear": ((0.14, -0.15, -0.32), (PI / 2 - 0.12, PI + 0.08, 0.0)),
    "dagger": ((0.16, -0.15, -0.36), (1.0, PI, 0.25)),
    "staff": ((0.2, -0.24, -0.5), (0.25, PI, 0.2)),
    "wand": ((0.14, -0.13, -0.34), (1.2, PI, 0.15)),
    "orb": ((0.14, -0.14, -0.4), (0.0, PI, 0.0)),
    "torch": ((0.2, -0.2, -0.46), (0.25, PI, 0.15)),
    "lantern": ((0.17, -0.06, -0.45), (0.0, PI, 0.0)),  # held up by its bail, hanging below the hand
    "fists": ((0.14, -0.14, -0.36), (0.2, PI, 0.0)),
}
# (the weapon is turned PI about Y, so a positive X rotation tips its top away from the camera)
#  guns: barrel height (muzzle socket), recoil (kick back m, climb rad, frames), magazine box (size, centre)
GUN = {
    "pistol": (0.074, (0.035, 0.12, 6), ((0.022, 0.1, 0.03), (0.0, -0.025, -0.012))),
    "smart_pistol": (0.074, (0.025, 0.08, 5), ((0.022, 0.1, 0.03), (0.0, -0.025, -0.012))),
    "revolver": (0.085, (0.05, 0.25, 9), None),
    "smg": (0.09, (0.015, 0.03, 3), ((0.024, 0.17, 0.028), (0.0, -0.035, 0.14))),
    "rifle": (0.09, (0.04, 0.1, 5), ((0.026, 0.15, 0.05), (0.0, -0.03, 0.12))),
    "shotgun": (0.09, (0.08, 0.25, 18), None),
    "crossbow": (0.08, (0.03, 0.06, 8), None),
}
#  the left hand on long guns: grip point in the weapon's frame
FOREGRIP = {"smg": (0.0, 0.05, 0.22), "rifle": (0.0, 0.05, 0.36), "shotgun": (0.0, 0.05, 0.36),
            "crossbow": (0.0, 0.03, 0.28)}


#  what's pulled to load it: kind, where a hand takes it, how far back it goes, whether after each shot
ACTION = {
    "pistol": ("slide", (0.0, 0.085, -0.03), 0.045, False),
    "smart_pistol": ("slide", (0.0, 0.085, -0.03), 0.045, False),
    "smg": ("bolt", (0.05, 0.1, 0.06), 0.07, False), "rifle": ("bolt", (0.05, 0.1, 0.06), 0.07, False),
    "shotgun": ("pump", (0.0, 0.05, 0.36), 0.09, True),
}


def family(variant):
    if variant in GUNS:
        return "gun"
    if variant in BOWS:
        return "bow"
    if variant in BLADES:
        return "melee"
    if variant in MAGIC:
        return "magic"
    if variant in TOOLS:
        return "tool"
    return "fists"


def _pose_key(variant):
    if variant in ("pistol", "revolver", "smart_pistol"):
        return "pistol"
    if variant in GUNS:
        return "long"
    if variant in BOWS:
        return "bow"
    if variant == "spear":
        return "spear"
    if variant in TWO_HANDED:
        return "two_hand"
    if variant == "dagger":
        return "dagger"
    if variant in ("staff", "crystal_staff"):
        return "staff"
    if variant in ("wand", "orb", "fists"):
        return variant
    if variant in ("torch", "lantern"):
        return variant
    return "blade"


# --------------------------------------------------------------------------- arms

def _fist(mat, inner):
    """A closed hand around a handle on the Y axis, palm towards -Z, thumb on the `inner` (+1/-1 X) side."""
    b = Mesh()
    b.merge(box(0.062, 0.088, 0.07, mat, center=(0.0, 0.0, -0.014)))
    for k in range(4):  # curled fingers wrap the front of the handle
        b.merge(box(0.052, 0.019, 0.03, mat, center=(0.0, 0.033 - k * 0.022, 0.034)))
    b.merge(box(0.02, 0.05, 0.024, mat, center=(inner * 0.036, 0.03, 0.004)))
    return b


WRIST = (0.0, -0.012, -0.048)  # where the forearm leaves the canonical fist


def _hand(at, turn, mat, inner):
    """A fist at `at`, turned by the matrix `turn` from the canonical handle-on-Y pose:
    (mesh, wrist point), both in the holder's frame."""
    place = compose(translate(*at), turn)
    return _fist(mat, inner).transformed(place), apply(place, WRIST)


def _forearm(direction, skin, sleeve):
    """A forearm leaving the wrist (at the origin) along `direction`: bare wrist, then sleeve."""
    n = math.sqrt(sum(c * c for c in direction))
    d = [c / n for c in direction]

    def along(k):
        return (d[0] * k, d[1] * k, d[2] * k)

    b = I.tube([along(-0.01), along(0.09)], [0.027, 0.031], GAUNTLET.get(sleeve, skin), 8)
    b.merge(I.tube([along(0.07), along(0.1), along(0.65)], [0.036, 0.04, 0.052], sleeve, 8))
    return b


FOLLOW = 0.35  # how much of the weapon's turn the forearms take (the wrist bends the rest)


# --------------------------------------------------------------------------- the model

def _item(variant, seed, act=None):
    if variant in GUNS or variant in BOWS:
        return I.ranged(variant, seed, act)
    if variant in BLADES:
        return I.melee(variant, seed)
    if variant in MAGIC:
        return I.magic(variant, seed)
    return I.tool(variant, seed)


def _pick(choice, options, rng):
    return rng.pick(options) if choice == "random" else choice


def _untie(body):
    """A bow's string, taken off its body."""
    string, rest = Mesh(), []
    for t in body.tris:
        thin = t[6] == "cloth_white" and all(p[2] < -0.15 and abs(p[0]) < 0.004 for p in t[:3])
        (string.tris if thin else rest).append(t)
    body.tris = rest
    return string


def build(variant="pistol", seed=0, skin="random", sleeve="random", weapon=None, action=None):
    """Arms holding `variant`, or holding `weapon` (a built model, as gear/weapon's: its "body" and
    "mag" parts) posed and animated as `variant`; action: what moves on that one, a Mesh."""
    rng = I.rng_for("viewmodel", variant, seed)
    skin, sleeve = _pick(skin, SKINS[:6], rng), _pick(sleeve, SLEEVES, rng)
    fam = family(variant)
    own_mag = None
    if weapon is not None:
        body = Mesh()
        body.merge(weapon.parts["body"].mesh)
        if "mag" in weapon.parts:
            if fam == "gun" and GUN[variant][2]:
                own_mag = weapon.parts["mag"].mesh
            else:
                body.merge(weapon.parts["mag"].mesh)
    else:
        action = Mesh()
        body = Mesh() if fam == "fists" else _item(variant, seed, action).world_mesh()  # fists: nothing to hold
    pos, rot = HIP[_pose_key(variant)]
    m = Model(f"fps_{variant}_{seed}", {"atlas": LAYOUT, "kind": "viewmodel", "family": fam, "variant": variant,
                                        "fov": 65.0, "near": 0.03, "hand": "right", "skin": skin, "sleeve": sleeve})
    m.add("root", Mesh())
    m.add("weapon", body, pos, rot, parent="root")
    glove = GAUNTLET.get(sleeve, skin)
    right_dir, left_dir = (0.35, -0.5, 0.8), (-0.4, -0.55, 0.8)  # elbows: low, out and back (view space)
    upright = compose()  # the canonical pose: handle along the weapon's Y
    hands = []  # (side, holder, offset in the holder, fist position, fist turn, forearm direction in view space)
    if fam == "bow":
        half = 0.55 if variant == "shortbow" else 0.85
        nock = (0.0, 0.0, -0.16)  # the string's middle (items._stave bends 0.16)
        hands.append(("l", "weapon", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), upright, (-0.3, -0.2, 0.9)))
        hands.append(("r", "weapon", nock, (0.0, 0.0, 0.0), rot_z(PI / 2), (0.45, -0.35, 0.7)))  # pinching the string
        arrow = Mesh()
        arrow.merge(I.bar_z(0.004, 0.0, half * 0.9 + 0.2, "wood_light", sides=4))
        arrow.merge(box(0.012, 0.012, 0.05, "iron", center=(0.0, 0.0, half * 0.9 + 0.22), top=(0.1, 0.1)))
        arrow.merge(box(0.002, 0.03, 0.08, "feathers", center=(0.0, 0.0, 0.05)))
        m.add("arrow", arrow, nock, parent="weapon")
        string = _untie(body)
        if string.tris:
            m.add("string", string, parent="weapon")
            m.meta["string"] = [[0.0, -half, -0.16], [0.0, 0.0, -0.16], [0.0, half, -0.16]]
        m.meta["draw_m"] = 0.32
    elif fam == "fists":
        m.add("weapon_l", Mesh(), (-0.14, -0.14, -0.36), (0.2, PI, 0.0), parent="root")
        hands.append(("r", "weapon", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), upright, right_dir))
        hands.append(("l", "weapon_l", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), upright, left_dir))
    else:
        hands.append(("r", "weapon", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), upright, right_dir))
        if variant in FOREGRIP:  # the left palm under the barrel
            hands.append(("l", "weapon", (0.0, 0.0, 0.0), FOREGRIP[variant], rot_x(-PI / 2), left_dir))
        elif variant in ("pistol", "revolver", "smart_pistol"):  # cupping the right hand
            hands.append(("l", "weapon", (0.0, 0.0, 0.0), (0.04, -0.035, 0.004), upright, (-0.5, -0.45, 0.8)))
        elif variant in TWO_HANDED:
            low = (0.0, -0.13, 0.0) if variant != "spear" else (0.0, 0.42, 0.0)  # spear: the leading hand ahead
            hands.append(("l", "weapon", (0.0, 0.0, 0.0), low, upright, left_dir))
    # blades and heads turn about the handle to show their flat, not their edge
    turn = rot_y(TWIST) if (fam == "melee" and variant != "spear") or variant in ("pickaxe", "hammer") else None
    if turn:
        m.parts["weapon"].mesh = body.transformed(turn)
    arms, m.meta["fists"] = {}, {}  # fists: how each lies in its part: +Y along the handle, +Z ahead over the knuckles
    for side, holder, offset, at, fist_turn, direction in hands:
        mesh, wrist = _hand(at, fist_turn, glove, 1 if side == "r" else -1)
        lies = compose(translate(*at), fist_turn)
        m.meta["fists"][f"hand_{side}"] = [list(map(float, row)) for row in (compose(turn, lies) if turn else lies)]
        if turn:
            mesh, wrist = mesh.transformed(turn), apply(turn, wrist)
        m.add(f"hand_{side}", mesh, offset, parent=holder)
        # the forearm is its own part, placed at the wrist each frame (see _frame)
        m.add(f"arm_{side}", _forearm(direction, skin, sleeve), apply(m.world_matrix(f"hand_{side}"), wrist))
        arms[f"arm_{side}"] = (f"hand_{side}", holder, wrist)
    m.meta["arms"] = arms
    lo, hi = body.bounds() if body.tris else ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    if fam == "gun":
        barrel, (kick, climb, frames), mag = GUN[variant]
        asm.add_socket(m, "muzzle", (0.0, barrel, hi[2]), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), "weapon", 0.03)
        if own_mag is not None:
            m.add("mag", own_mag, parent="weapon")
        elif mag and weapon is None:
            size, centre = mag
            m.add("mag", box(*size, "gunmetal" if variant != "rifle" else "polymer", center=centre), parent="weapon")
        if action is not None and action.tris:
            kind, at, travel, each = ACTION[variant]
            m.add("action", action, parent="weapon")
            m.meta["action"] = dict(kind=kind, at=list(at), travel=travel, each=each)
        if weapon is None and variant == "rifle":
            m.meta["scope"] = dict(eye=[0.0, 0.14, -0.02], front=[0.0, 0.14, 0.16], r=0.018)
        stats = rpg.RANGED[variant]
        m.meta.update(fire_rate=stats[1], magazine=stats[5], flash_frames=[0, 1], recoil=[kick, climb],
                      sight=[0.0, round(hi[1] - 0.012, 4)])  # just under the top: the sights or scope
    elif fam in ("melee", "tool"):
        asm.add_socket(m, "tip", (0.0, hi[1], 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "weapon", 0.03)
    elif fam == "magic":
        top = (0.0, hi[1], 0.0) if variant != "orb" else ((lo[0] + hi[0]) / 2, hi[1], (lo[2] + hi[2]) / 2)
        asm.add_socket(m, "focus", top, (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "weapon", 0.05)
    if variant in ("torch", "lantern"):
        asm.add_socket(m, "light", (0.0, hi[1] * 0.8, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "weapon", 0.05)
    m.meta["rest"] = {n: (tuple(p.offset), tuple(p.rot)) for n, p in m.parts.items()}
    return m


# --------------------------------------------------------------------------- clips

def _ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def _frame(m, deltas):
    """A copy of m (sharing meshes) with (offset, rotation) deltas added to its rest pose."""
    f = Model(m.name, m.meta)
    for n, part in m.parts.items():
        q = copy.copy(part)
        if n in deltas:
            d_off, d_rot = deltas[n]
            q.offset = tuple(a + b for a, b in zip(part.offset, d_off))
            q.rot = tuple(a + b for a, b in zip(part.rot, d_rot))
        f.parts[n] = q
    root_turn = deltas.get("root", ZERO)[1]
    for arm, (hand, holder, wrist) in m.meta["arms"].items():
        turn = deltas.get(holder, ZERO)[1]
        q = f.parts[arm]
        q.offset = apply(f.world_matrix(hand), wrist)
        q.rot = tuple(r + FOLLOW * t for r, t in zip(root_turn, turn))
    return f


ZERO = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))


def _keyed(m, frames, keys, loop=False):
    """Frames eased between keys [(frame, {part: (offset delta, rotation delta)}), ...];
    a part missing from a key is at rest there."""
    names = {n for _, k in keys for n in k}
    out = []
    for f in range(frames):
        a = max((k for k in keys if k[0] <= f), key=lambda k: k[0])
        later = [k for k in keys if k[0] > f]
        b = min(later, key=lambda k: k[0]) if later else a
        t = 0.0 if b is a else _ease((f - a[0]) / (b[0] - a[0]))
        deltas = {}
        for n in names:
            (oa, ra), (ob, rb) = a[1].get(n, ZERO), b[1].get(n, ZERO)
            deltas[n] = (tuple(x + (y - x) * t for x, y in zip(oa, ob)), tuple(x + (y - x) * t for x, y in zip(ra, rb)))
        out.append(_frame(m, deltas))
    return {"models": out, "fps": FPS, "loop": loop, "rigid": True}


def _track(m, frames, fn, loop=True):
    """Frames from fn(t) -> {part: (offset delta, rotation delta)}, t in 0..1 (exclusive for loops)."""
    out = [_frame(m, fn(f / frames if loop else f / max(frames - 1, 1))) for f in range(frames)]
    return {"models": out, "fps": FPS, "loop": loop, "rigid": True}


def _idle(t):
    a = 2 * PI * t
    return {"root": ((0.0, 0.003 * math.sin(a), 0.0), (0.006 * math.sin(a), 0.0, 0.004 * math.cos(a)))}


def _walk(t):
    a = 2 * PI * t
    return {"root": ((0.012 * math.sin(a), -0.012 * abs(math.sin(a)), 0.0), (0.01 * abs(math.cos(a)), 0.0,
                                                                              0.012 * math.sin(a)))}


def _draw(m, reverse=False):
    keys = [(0, {"root": ((0.0, -0.35, 0.05), (-0.9, 0.0, 0.0))}), (11, {})]
    clip = _keyed(m, 12, keys)
    if reverse:
        clip["models"].reverse()
    return clip


def _gun_clips(m, variant):
    kick, climb, frames = m.meta["recoil"][0], m.meta["recoil"][1], GUN[variant][1][2]
    out = {}

    def fire(t):
        k = (1.0 - t) ** 2
        d = {"weapon": ((0.0, 0.008 * k, kick * k), (-climb * k, 0.0, 0.0))}
        act = m.meta.get("action")
        if act is not None and act["each"]:  # rack the pump, or work the bolt
            back = math.sin((t - 0.3) / 0.6 * PI) if 0.3 < t < 0.9 else 0.0
            if variant == "shotgun":
                d["hand_l"] = ((0.0, 0.0, -0.09 * back), ZERO[1])
        else:
            back = max(0.0, 1.0 - 2.5 * t)
        if act is not None:
            d["action"] = ((0.0, 0.0, -act["travel"] * back), ZERO[1])
        return d
    out["fire"] = _track(m, frames, fire, loop=False)
    # aim: from the hip to the sights centred on the screen (play reversed to lower)
    (px, py, pz), (rx, ry, rz) = m.meta["rest"]["weapon"]
    sight = m.meta["sight"][1]
    to_sights = ((-px, -sight - py, -0.22 - pz), (0.0, PI - ry, 0.0))  # the sight line on the eye line
    out["aim"] = _keyed(m, 8, [(0, {}), (7, {"weapon": to_sights})])
    if variant in ("pistol", "revolver", "smart_pistol"):
        tilt = {"weapon": ((-0.04, 0.03, 0.0), (0.25, 0.0, 0.45))}
    else:  # long guns dip and cant a little; a big roll would swing the stock into the camera
        tilt = {"weapon": ((-0.03, -0.02, -0.06), (-0.15, 0.0, 0.2))}
    if "mag" in m.parts:
        lo_hand = (0.0, -0.32, -0.1)
        grip_l = FOREGRIP.get(variant, (0.04, -0.035, 0.004))
        under_mag = GUN[variant][2][1]
        to_well = tuple(c - g for c, g in zip(under_mag, grip_l))  # the left hand from its grip to the magazine
        keys = [(0, {}), (6, dict(tilt)),
                (9, {**tilt, "mag": ((0.0, -0.02, 0.0), ZERO[1]), "hand_l": (to_well, ZERO[1])}),
                (13, {**tilt, "mag": ((0.0, -0.4, 0.0), ZERO[1]), "hand_l": (lo_hand, ZERO[1])}),
                (19, {**tilt, "mag": ((0.0, -0.3, 0.0), ZERO[1]), "hand_l": (lo_hand, ZERO[1])}),
                (25, {**tilt, "mag": ((0.0, -0.05, 0.0), ZERO[1]),
                      "hand_l": ((to_well[0], to_well[1] - 0.05, to_well[2]), ZERO[1])}),
                (28, {**tilt, "hand_l": (to_well, ZERO[1])}),
                (31, {"weapon": ((0.0, 0.02, 0.0), (0.05, 0.0, 0.1))}), (35, {})]
        out["reload"] = _keyed(m, 36, keys)
    else:  # load rounds one at a time: the left hand to the breech and back
        port = {"hand_l": ((0.02, -0.06, -0.2), ZERO[1])}
        away = {"hand_l": ((0.08, -0.3, -0.15), ZERO[1])}
        keys = [(0, {}), (6, dict(tilt))]
        for k in range(3):
            keys += [(10 + 10 * k, {**tilt, **away}), (15 + 10 * k, {**tilt, **port})]
        keys += [(41, {}), (44, {})]
        out["reload"] = _keyed(m, 45, keys)
    return out


def _bow_clips(m):
    pull = m.meta["draw_m"]

    def fire(t):  # draw over 60% of the clip, hold, loose
        k = _ease(t / 0.6) if t < 0.75 else 0.0
        up = _ease(t / 0.3) if t < 0.85 else _ease((1.0 - t) / 0.15)  # swing the bow into line, and back
        d = {"hand_r": ((0.0, 0.0, -pull * k), ZERO[1]), "arrow": ((0.0, 0.0, -pull * k), ZERO[1]),
             "weapon": ((0.04 * up, 0.03 * up, 0.0), (0.0, 0.38 * up, 0.12 * up))}
        if t >= 0.75:  # the arrow is away; the hand springs back past the string
            d["arrow"] = ((0.0, 0.0, 40.0), ZERO[1])  # far down range, out of sight
            back = 1.0 - (t - 0.75) / 0.25
            d["hand_r"] = ((0.03 * back, 0.0, -0.06 * back), ZERO[1])
        return d
    return {"fire": _track(m, 30, fire, loop=False)}


def _melee_clips(m, variant):
    out = {}
    if variant in ("spear", "dagger"):  # thrust
        out["attack"] = _keyed(m, 12, [(0, {}), (3, {"weapon": ((0.02, 0.0, 0.08), ZERO[1])}),
                                       (6, {"weapon": ((-0.06, 0.02, -0.35), ZERO[1])}), (11, {})])
    else:  # a backhand cut from upper right to lower left
        out["attack"] = _keyed(m, 12, [(0, {}), (3, {"weapon": ((0.06, 0.1, 0.06), (-0.45, 0.0, -0.35))}),
                                       (6, {"weapon": ((-0.3, -0.12, -0.12), (0.8, 0.35, 1.1))}), (11, {})])
    out["attack_heavy"] = _keyed(m, 18, [(0, {}), (6, {"weapon": ((-0.05, 0.14, 0.1), (-0.8, 0.0, -0.3))}),
                                         (9, {"weapon": ((-0.08, -0.22, -0.15), (1.3, 0.0, -0.2))}), (17, {})])
    out["block"] = _keyed(m, 6, [(0, {}), (5, {"weapon": ((-0.14, 0.08, 0.02), (-0.3, 0.0, 1.25))})])
    return out


def _magic_clips(m):
    return {"cast": _keyed(m, 14, [(0, {}), (3, {"weapon": ((0.02, -0.03, 0.06), (-0.25, 0.0, 0.0))}),
                                   (6, {"weapon": ((-0.06, 0.06, -0.18), (0.4, 0.0, -0.1))}), (13, {})])}


def _fist_clips(m):
    jab = ((-0.08, 0.05, -0.28), (0.15, 0.0, 0.0))
    return {"attack": _keyed(m, 10, [(0, {}), (3, {"weapon": jab}), (9, {})]),
            "attack_heavy": _keyed(m, 10, [(0, {}), (3, {"weapon_l": ((0.08, 0.05, -0.28), (0.15, 0.0, 0.0))}),
                                           (9, {})]),
            "block": _keyed(m, 6, [(0, {}), (5, {"weapon": ((-0.08, 0.12, 0.08), (0.0, 0.0, 0.3)),
                                                  "weapon_l": ((0.08, 0.12, 0.08), (0.0, 0.0, -0.3))})])}


def clips(m):
    """Every clip of a built viewmodel."""
    variant, fam = m.meta.get("pose", m.meta["variant"]), m.meta["family"]  # pose: what it is held as
    out = {"idle": _track(m, 48, _idle), "walk": _track(m, 20, _walk), "draw": _draw(m),
           "holster": _draw(m, reverse=True)}
    if fam == "gun":
        out.update(_gun_clips(m, variant))
    elif fam == "bow":
        out.update(_bow_clips(m))
    elif fam == "melee":
        out.update(_melee_clips(m, variant))
    elif fam == "magic":
        out.update(_magic_clips(m))
    elif fam == "fists":
        out.update(_fist_clips(m))
    elif variant in ("pickaxe", "hammer"):
        out["attack"] = _melee_clips(m, variant)["attack_heavy"]
    return out


PARAMS = {"skin": Param("random", doc="hand material (a skin_* material), or random"),
          "sleeve": Param("random", doc="sleeve material (cloth, leather, chainmail, plate...), or random")}


def _builder(variants):
    def make(variant=variants[0], seed=0, skin="random", sleeve="random"):
        return build(variant, seed, skin, sleeve)
    return make


def _clips(variant, seed, skin="random", sleeve="random"):
    return clips(build(variant, seed, skin, sleeve))


def gear_arms(variant="pistol", seed=0, era="modern", rarity="rare", level=1, skin="random", sleeve="random"):
    """Arms holding a procedural loot weapon (gear/weapon), posed and animated as the fps variant that
    gear.view_as() names (meta["pose"]); meta["weapon"] is its gear.roll() dict, and fire_rate and magazine
    are its own."""
    w = G.roll(variant, era, level, rarity, seed)
    action = Mesh()
    m = build(G.view_as(w), seed, skin, sleeve, weapon=GK.build(w, action), action=action)
    m.name = f"fps_gear_{variant}_{w['era']}_{seed}"
    m.meta.update(weapon=w, pose=m.meta["variant"], variant=variant)
    if m.meta["family"] == "gun":
        m.meta.update(fire_rate=w["stats"]["rate"], magazine=w["stats"]["magazine"])
        if w["role"] == "sniper" and "action" in m.meta:
            m.meta["action"]["each"] = True
        got = GK.scope(w)
        if got is not None:
            y, eye, front, r = got
            m.meta["scope"] = dict(eye=[0.0, y, round(eye, 4)], front=[0.0, y, round(front, 4)], r=r)
    return m


def _gear_clips(variant, seed, **params):
    return clips(gear_arms(variant, seed, **params))


_T = ("fps", "viewmodel", "animated")
for _name, _variants, _tags in (("gun", GUNS, ("weapon", "ranged")), ("bow", BOWS, ("weapon", "ranged", "fantasy")),
                                ("melee", BLADES, ("weapon", "melee")), ("magic", MAGIC, ("weapon", "fantasy")),
                                ("tool", TOOLS, ("tool",)), ("fists", FISTS, ("weapon", "melee"))):
    register("fps", _name, _builder(_variants), _variants, _T + _tags, LAYOUT, clips=_clips, params=PARAMS,
             doc="first-person arms and weapon in view space (camera at the origin looking down -Z)")
register("fps", "gear", gear_arms, G.ROLES, _T + ("weapon", "loot", "procedural"), LAYOUT, clips=_gear_clips,
         params=dict(GK.PARAMS, **PARAMS),
         doc="first-person arms holding a procedural loot weapon (gear/weapon), with its era's clips")
