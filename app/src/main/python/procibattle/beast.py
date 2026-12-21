"""Creature rigs: four-legged beasts, many-legged bugs, winged flyers and
slimes, built like the figures from rigid pivoted parts, with clips.

    from procibattle import beast
    m = beast.quadruped(beast.Quad(length=1.1, shoulder=0.8), "wolf")
    clips = beast.clips(m)          # idle, walk, run, attack, hit, die
    up = beast.clips(m, beast.UPRIGHT)  # the same, reared up on its hind legs

Every body faces +Z with its feet (or a flyer's hover point) over y = 0.
The kits/creatures.py kit fills in the specs; this module only knows body
plans:

  quadruped  body > neck > head > jaw, a tail chain, four legs of
             upper > lower > foot (straight, digitigrade or sprawling),
             optional wings; with hands=True the forepaws have fingers
             and hand sockets. Any quadruped can also rear up and go about
             hunched on its hind legs: the UPRIGHT clips (idle_up, walk_up,
             run_up, attack_up, hit_up, die_up, and rise and drop between
             the two stances)
  bug        thorax > head (fangs or mandibles), abdomen (and a curled tail
             with a sting), pairs of legs of coxa > femur > tibia, optional
             pincers
  flyer      body > head, wing > wingtip on each side (bat membrane or
             feathers), a tail fan and little legs; it hovers
  slime      base > body > top, with eyes: it wobbles, hops and melts
  biped      body > neck > head > jaw, a tail chain, two legs of
             upper > lower > foot (digitigrade), optional little arms
             (procibattle.alien's theropods and other two-legged beasts)
  crawler    a chain of segments (seg_0 at the front), each with a pair of
             legs of femur > tibia, a head with antennae and fangs, tail cerci

Quadrupeds and bipeds also swim (beast.SWIM: paddling with the top of
the back at the water line, y = 0), and quadrupeds have a companion's
moves (beast.PET): sit, lie, sleep, beg, play (a play bow), wag, scratch
and sniff.

meta["plan"] names the plan the clips follow, meta["rest"] the rest pose
(clips add to it), meta["rig"] the bones with their parents, and
meta["walk_speed"] / meta["run_speed"] how fast (m/s) the walk and run
clips move over the ground at their frame rate.
"""

import copy
import math

from .mesh import Mesh, Model, add, apply, box, cross, cylinder, loft, mul, normalize, scale, sphere, sub, translate

TAU = 2 * math.pi
ZERO = (0.0, 0.0, 0.0)
CLIPS = ["idle", "walk", "run", "attack", "hit", "die"]
GRAZE = ["eat"]  # quadrupeds graze and bipeds peck: beast.clips(m, CLIPS + GRAZE)


# --------------------------------------------------------------------------- mesh helpers

def tube(points, radii, mats, sides=8, belly=None, caps=(True, True)):
    """Skin rings around a path of points. radii: a radius or (rx, ry) per point,
    rx across and ry up the path; belly: a material for the lower edges."""
    rings, angles = [], [math.pi / sides + TAU * k / sides for k in range(sides)]
    for i, c in enumerate(points):
        d = normalize(sub(points[min(i + 1, len(points) - 1)], points[max(i - 1, 0)]))
        up = (0.0, 1.0, 0.0) if abs(d[1]) < 0.9 else (0.0, 0.0, 1.0)
        side = normalize(cross(up, d))
        up = cross(d, side)
        r = radii[i]
        rx, ry = (r, r) if isinstance(r, (int, float)) else r
        rings.append([add(c, add(mul(side, math.cos(a) * rx), mul(up, math.sin(a) * ry))) for a in angles])
    edges = None
    if belly is not None:
        low = [math.sin(a) < -0.2 for a in angles]
        edges = [belly if low[k] and low[(k + 1) % sides] else None for k in range(sides)]
    return loft(rings, mats, caps=caps, edge_mats=edges)


def cone(base, tip, r, mats, sides=6):
    """A spike from a circle of radius r at `base` to a point at `tip` (horns, fangs, claws)."""
    return tube([base, tip], [r, r * 0.02], mats, sides)


def sheet(points, mats):
    """A flat convex polygon seen from both sides (wing membranes, ears, fins)."""
    m = Mesh()
    m.poly(points, mats)
    return m.poly(list(reversed(points)), mats)


def eye(centre, normal, r, mats):
    """A small eye: the whole eye tile on a square facing `normal`, on a dark rim."""
    n = normalize(normal)
    up = (0.0, 1.0, 0.0) if abs(n[1]) < 0.9 else (0.0, 0.0, 1.0)
    u = normalize(cross(up, n))
    v = cross(n, u)
    c = add(centre, mul(n, r * 0.15))
    pts = [add(c, add(mul(u, su * r), mul(v, sv * r))) for su, sv in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
    return Mesh().poly(pts, mats, outward=sub(c, n), uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])


def _eyes(m_mesh, centre, spread, r, mats, count=2, rows=1):
    """Pairs of eyes either side of x = 0 around `centre`, looking out and forward."""
    for row in range(rows):
        for k in range(count // 2):
            for s in (1, -1):
                x = s * (spread + k * r * 2.4)
                p = (centre[0] + x, centre[1] + row * r * 2.2 - k * r * 0.6, centre[2] - k * r * 0.8)
                m_mesh.merge(eye(p, (s * 0.75, 0.2 + 0.15 * row, 0.65), r, mats))
    return m_mesh


def wing(span, chord, mats, side, kind="bat", bone_mat=None):
    """(inner, outer) meshes of one wing lying flat along +X (side 1) or -X (side -1),
    leading edge forward (+Z): bat membranes between finger bones, or feathers."""
    s = side
    half = span / 2

    def p(x, z):
        return (s * x, 0.0, z)
    inner, outer = Mesh(), Mesh()
    if kind == "bat":
        inner.merge(sheet([p(0, chord * 0.35), p(half, chord * 0.3), p(half, -chord * 0.45), p(0, -chord * 0.6)],
                          mats))
        tip, f2, f3 = p(half, chord * 0.1), p(half * 0.85, -chord * 0.75), p(half * 0.35, -chord * 0.6)
        wrist, back = p(0, chord * 0.3), p(0, -chord * 0.45)
        for a, b in ((tip, f2), (f2, f3), (f3, back)):
            outer.merge(sheet([wrist, a, b], mats))
        bones = bone_mat or mats
        inner.merge(tube([p(0, chord * 0.32), p(half, chord * 0.3)], [chord * 0.05, chord * 0.04], bones, 5))
        for f in (tip, f2, f3):
            outer.merge(tube([wrist, f], [chord * 0.035, chord * 0.015], bones, 4))
    else:  # feathers: a covert panel, then a fan of long primaries
        inner.merge(sheet([p(0, chord * 0.3), p(half, chord * 0.25), p(half, -chord * 0.5), p(0, -chord * 0.6)],
                          mats))
        for k in range(5):
            a = -0.25 - k * 0.22
            root = p(0, chord * 0.2 - k * chord * 0.15)
            tip = add(root, (s * math.cos(a) * half * 1.1, 0.0, math.sin(a) * half * 0.9 + chord * 0.2))
            w = chord * 0.16
            outer.merge(sheet([root, add(root, (0.0, 0.0, -w)), add(tip, (0.0, 0.0, -w * 0.5)), tip], mats))
    return inner, outer


# --------------------------------------------------------------------------- specs

class Spec:
    """Measurements of a body (metres); any keyword overrides a default."""
    DEFAULTS = {}

    def __init__(self, **kw):
        unknown = set(kw) - set(self.DEFAULTS)
        if unknown:
            raise TypeError(f"{type(self).__name__} has no {sorted(unknown)}")
        self.__dict__.update(self.DEFAULTS)
        self.__dict__.update(kw)

    def scaled(self, k):
        """A copy with every length times k."""
        out = copy.copy(self)
        for name in self.LENGTHS:
            v = getattr(out, name)
            setattr(out, name, tuple(x * k for x in v) if isinstance(v, tuple) else v * k)
        return out


class Quad(Spec):
    """A four-legged beast. stance: "straight" (bears, boars), "digitigrade"
    (dogs, cats: the hind leg's hock high) or "sprawl" (lizards).
    ears: None, "pointy", "round", "small", "long" (a hare's), "floppy" (a
    hound's) or "tufted" (a lynx's); tail: None, "thin", "bushy" or
    "thick", tail_lift its angle at the root (negative droops) and tail_curl the
    bend at each joint after it; horns: None, "ram", "straight", "back" or
    "antlers"; hands: forepaws with fingers and a thumb (and hand sockets);
    mats: coat, belly, skin (nose and pads), mouth (inside it), feet (claws or hooves), eyes,
    mane, horn."""
    DEFAULTS = dict(length=1.0, shoulder=0.75, chest=(0.17, 0.21), hips=(0.15, 0.17), tuck=0.25,
                    neck=0.28, neck_r=0.085, neck_angle=0.55, head=0.2, head_r=0.085, snout=0.14, snout_r=0.045,
                    leg_r=0.05, paw=0.06, stance="digitigrade", ears="pointy", ear=0.07, tail="bushy",
                    tail_len=0.45, tail_r=0.05, tail_lift=-0.6, horns=None, horn=0.2, tusks=0.0, fangs=True,
                    mane=False, spines=0, wings=0.0, hooves=False, tail_mat=None, tail_curl=0.25,
                    coat="fur_grey", belly="fur_white", skin="paint_black", feet="claw", eyes="eye_yellow",
                    mane_mat=None, horn_mat="horn", wing_mat="membrane", hands=False, mouth="maw")
    LENGTHS = ["length", "shoulder", "chest", "hips", "neck", "neck_r", "head", "head_r", "snout", "snout_r",
               "leg_r", "paw", "ear", "tail_len", "tail_r", "horn", "tusks", "wings"]


class Bug(Spec):
    """A many-legged crawler. legs: pairs of walking legs; abdomen (rx, ry, rz);
    jaws: "fangs" or "mandibles"; tail: segments of a scorpion's tail (0 = none);
    pincers: claws on the front; horn: a beetle's horn length."""
    DEFAULTS = dict(thorax=(0.12, 0.08, 0.12), abdomen=(0.17, 0.14, 0.22), head=0.07, height=0.2, legs=4,
                    reach=0.42, leg_r=0.018, raise_=0.75, jaws="fangs", eyes=8, tail=0, tail_len=0.5,
                    pincers=0.0, horn=0.0, shell="chitin_black", leg_mat=None, belly=None, eye_mat="eye_red",
                    fang_mat="claw", shell_abdomen=None)
    LENGTHS = ["thorax", "abdomen", "head", "height", "reach", "leg_r", "tail_len", "pincers", "horn"]


class Flyer(Spec):
    """A winged flyer hovering at `hover` metres. wing: "bat" or "bird";
    ears for bats, a beak for birds."""
    DEFAULTS = dict(body=(0.08, 0.07, 0.12), head=0.06, span=0.7, chord=0.22, hover=1.3, wing="bat", ears=0.06,
                    beak=0.0, tail=0.0, coat="fur_dark", wing_mat="membrane", eyes="eye_red", fangs=True,
                    beak_mat="horn", feet="claw")
    LENGTHS = ["body", "head", "span", "chord", "hover", "ears", "beak", "tail"]


class Blob(Spec):
    """A slime: radius and height at rest, its material and eyes (None for
    none); core: a thing floating inside (None, "skull" or "gem")."""
    DEFAULTS = dict(radius=0.35, height=0.45, mat="slime_green", eyes="eye_glow", core=None, eye_size=0.055)
    LENGTHS = ["radius", "height", "eye_size"]


# --------------------------------------------------------------------------- the model

def _model(name, plan, root, meta):
    return Model(name, dict(meta, atlas="folk", kind="creature", plan=plan, root=root))


def _finish(m):
    """Stand the model on the ground; record the rest pose, the rig and the size."""
    if m.meta["plan"] in ("quadruped", "bug", "biped", "crawler"):
        place(m, "feet", _feet(m))
    m.meta["rest"] = {n: p.rot for n, p in m.parts.items() if p.rot != ZERO}
    m.meta["root_offset"] = m.parts[m.meta["root"]].offset
    m.meta["rig"] = {"bones": [{"name": n, "parent": p.parent} for n, p in m.parts.items()]}
    (x0, y0, z0), (x1, y1, z1) = m.world_mesh().bounds()
    m.meta["height"] = round(y1, 4)
    m.meta["footprint"] = [round(x1 - x0, 3), round(z1 - z0, 3)]
    return m


# --------------------------------------------------------------------------- quadrupeds

# clip frames and the swing (radians) and lift of the legs in each gait
QUAD_GAIT = {"walk": (16, 0.32, 0.55), "run": (10, 0.6, 1.0)}
BUG_GAIT = {"walk": (12, 0.3, 0.35), "run": (8, 0.45, 0.55)}
FPS = 12


def speed(stride, frames):
    """Ground speed (m/s) of a gait that covers `stride` metres a cycle of `frames` frames."""
    return round(stride * FPS / frames, 3)


LEG_POSE = {  # rest (upper, lower) angles about X of front and hind legs; the foot levels itself
    "straight": ((0.05, -0.05), (-0.12, 0.2)),
    "digitigrade": ((0.12, -0.2), (-0.45, 0.95)),
    "sprawl": ((0.0, 0.0), (0.0, 0.0)),
}
SPRAWL = 1.15  # how far a sprawling leg turns out (radians), then back down


def quadruped(q, name="beast"):
    m = _model(name, "quadruped", "body", {"stance": q.stance, "length": q.length})
    L = q.length
    cx, cy = q.chest
    hx, hy = q.hips
    body_y = q.shoulder - cy * 0.45
    tuck = q.tuck * cy
    stations = [(-0.5, 0.05, 0.5, 0.5, hx, hy), (-0.4, 0.04, 1.0, 1.0, hx, hy), (-0.12, tuck, 0.85, 0.8, cx, cy),
                (0.2, 0.0, 1.0, 1.0, cx, cy), (0.4, 0.05, 0.88, 0.85, cx, cy), (0.5, 0.1, 0.55, 0.55, cx, cy)]
    small = min(1.0, L / 0.8)  # the back's rise is in metres: shrink it with a small beast (a cat, a hamster)
    stations = [(z, dy if i == 2 else dy * small, kx, ky, rx, ry)
                for i, (z, dy, kx, ky, rx, ry) in enumerate(stations)]
    pts = [(0.0, dy, z * L) for z, dy, _, _, _, _ in stations]
    radii = [(kx * rx, ky * ry) for _, _, kx, ky, rx, ry in stations]
    body = tube(pts, radii, q.coat, 12, belly=q.belly)
    top = max(dy + ky * ry for _, dy, _, ky, _, ry in stations)
    for k in range(q.spines):  # a ridge of spines down the back
        z = L * (0.38 - 0.8 * k / max(q.spines - 1, 1))
        body.merge(cone((0.0, top * 0.92, z), (0.0, top + q.horn * 0.35, z - q.horn * 0.15), q.horn * 0.08,
                        q.horn_mat))
    m.add("body", body, (0.0, body_y, 0.0))

    # neck, head and jaw
    neck_base = (0.0, cy * 0.35, L * 0.4)
    m.add("neck", tube([ZERO, (0.0, 0.0, q.neck)], [(q.neck_r * 1.15, q.neck_r * 1.25), q.neck_r], q.coat, 8,
                       belly=q.belly), neck_base, (-q.neck_angle, 0.0, 0.0), parent="body")
    if q.mane:
        m.parts["neck"].mesh.merge(tube([(0.0, q.neck_r * 0.3, -q.neck_r), (0.0, q.neck_r * 0.3, q.neck * 0.9)],
                                        [q.neck_r * 1.7, q.neck_r * 1.4], q.mane_mat or q.coat, 8))
    m.add("head", _skull(q), (0.0, 0.0, q.neck), (q.neck_angle * 0.8, 0.0, 0.0), parent="neck")
    m.add("jaw", _jaw(q), (0.0, -q.head_r * 0.55, q.head * 0.15), parent="head")

    # tail
    if q.tail:
        segs = 3
        seg = q.tail_len / segs
        r = q.tail_r
        parent, at = "body", (0.0, hy * 0.45, -L * 0.48)
        for k in range(segs):
            r0 = r * (1.0 - 0.25 * k)
            r1 = r * (1.0 - 0.25 * (k + 1)) * (0.4 if k == segs - 1 else 1.0)
            if q.tail == "bushy":
                r0, r1 = r0 * (1.0 + 0.5 * k), r1 * (1.0 + 0.5 * (k + 1)) * (1.6 if k == segs - 1 else 1.0)
            mesh = tube([ZERO, (0.0, 0.0, -seg * 0.5), (0.0, 0.0, -seg * 1.08)], [r0, (r0 + r1) / 2, r1],
                        q.tail_mat or q.coat, 6)
            lift = q.tail_lift if k == 0 else q.tail_curl
            m.add(f"tail_{k}", mesh, at, (lift, 0.0, 0.0), parent=parent)
            parent, at = f"tail_{k}", (0.0, 0.0, -seg)
        m.meta["tail"] = [f"tail_{k}" for k in range(segs)]
    else:
        m.meta["tail"] = []

    # legs: solve the lengths so that each paw stands on the ground at rest
    legs = {}
    for end, z, w, front in (("f", L * 0.34, cx, True), ("b", -L * 0.36, hx, False)):
        for side, s in (("l", 1), ("r", -1)):
            leg = f"{end}{side}"
            at = (s * w * 0.62, -cy * 0.25, z)
            a, b = LEG_POSE[q.stance][0 if front else 1]
            reach = body_y + at[1] - q.paw * 0.5
            ratio = 1.0 if front else 1.1
            if q.stance == "sprawl":  # the upper leg turns out to the side, the lower drops straight down
                u = w * 2.2
                l_ = reach - u * math.cos(SPRAWL)
                legs[leg] = _leg(m, q, leg, at, u, l_, (0.0, 0.0, s * SPRAWL), (0.0, 0.0, -s * SPRAWL), ZERO, front, s)
                continue
            u = reach / (math.cos(a) + ratio * math.cos(a + b))
            l_ = u * ratio
            legs[leg] = _leg(m, q, leg, at, u, l_, (a, 0.0, 0.0), (b, 0.0, 0.0), (-(a + b), 0.0, 0.0), front, s)
    m.meta["legs"] = legs
    if q.hands:  # where a held item goes: the grip, pointing up the forearm
        from .assembly import add_socket
        for side, s in (("r", -1), ("l", 1)):
            add_socket(m, f"hand_{side}", (s * q.paw * 0.75, -q.paw * 0.05, q.paw * 0.4), (0.0, 1.0, 0.0),
                       (0.0, 0.0, 1.0), part=f"foot_f{side}", size=q.paw, kind="hand")

    if q.wings:
        for side, s in (("l", 1), ("r", -1)):
            inner, outer = wing(q.wings, q.wings * 0.45, q.wing_mat, s, "bat", q.coat)
            # half folded: swept back and raised, the tips drooping behind
            m.add(f"wing_{side}", inner, (s * cx * 0.55, cy * 0.8, L * 0.25), (0.0, -s * 0.55, s * 0.45),
                  parent="body")
            m.add(f"wingtip_{side}", outer, (s * q.wings / 2, 0.0, 0.0), (0.0, -s * 0.7, -s * 0.6),
                  parent=f"wing_{side}")
    leg = sum(v["length"] for v in legs.values()) / len(legs)
    frames, swing, _ = QUAD_GAIT["walk"]
    m.meta["walk_speed"] = speed(2 * leg * math.sin(swing), frames)
    frames, swing, _ = QUAD_GAIT["run"]
    m.meta["run_speed"] = speed(2.4 * leg * math.sin(swing), frames)  # a trot leaves the ground a little
    return _finish(m)


def _skull(q):
    hl, hr, sl, sr = q.head, q.head_r, q.snout, q.snout_r
    drop = -hr * 0.25
    m = tube([(0.0, 0.0, -hl * 0.35), (0.0, 0.0, 0.0), (0.0, -hr * 0.05, hl * 0.45)],
             [hr * 0.7, (hr, hr * 0.95), (hr * 0.85, hr * 0.8)], q.coat, 8, belly=q.belly)
    m.merge(tube([(0.0, drop, hl * 0.3), (0.0, drop, hl * 0.45 + sl * 0.6), (0.0, drop - sr * 0.2, hl * 0.45 + sl)],
                 [(sr * 1.3, sr * 1.15), (sr * 1.05, sr), (sr * 0.8, sr * 0.75)], q.coat, 8, belly=q.belly))
    tip = hl * 0.45 + sl
    m.merge(box(sr * 1.1, sr * 0.8, sr * 0.5, q.skin, center=(0.0, drop + sr * 0.15, tip)))  # the nose
    _eyes(m, (0.0, hr * 0.3, hl * 0.3), hr * 0.55, hr * 0.2, q.eyes)
    for s in (1, -1):
        base = (s * hr * 0.55, hr * 0.7, -hl * 0.05)
        e = q.ear
        if q.ears == "pointy":
            m.merge(cone(base, add(base, (s * e * 0.35, e, -e * 0.15)), e * 0.38, q.coat, 4))
        elif q.ears == "round":
            m.merge(sphere(e * 0.5, q.coat, 3, 6, center=add(base, (s * e * 0.2, e * 0.35, 0.0)),
                           stretch=(1.0, 1.0, 0.35)))
        elif q.ears == "small":
            m.merge(sphere(e * 0.35, q.coat, 3, 5, center=add(base, (s * e * 0.25, e * 0.1, -e * 0.1)),
                           stretch=(1.0, 0.8, 0.5)))
        elif q.ears == "long":  # tall, narrow and upright
            m.merge(sphere(e * 0.5, q.coat, 4, 6, center=add(base, (s * e * 0.2, e * 0.9, -e * 0.15)),
                           stretch=(0.45, 2.0, 0.22)))
        elif q.ears == "floppy":  # hanging down beside the head
            m.merge(sphere(e * 0.5, q.coat, 4, 6, center=add(base, (s * (hr * 0.25 + e * 0.12), -e * 0.45, 0.0)),
                           stretch=(0.28, 1.4, 0.8)))
        elif q.ears == "tufted":  # pointy, with a dark tuft at the tip
            top = add(base, (s * e * 0.3, e * 1.1, -e * 0.15))
            m.merge(cone(base, top, e * 0.4, q.coat, 4))
            m.merge(cone(add(top, (0.0, -e * 0.15, 0.0)), add(top, (s * e * 0.05, e * 0.4, 0.0)), e * 0.08,
                         "paint_black" if q.skin == "paint_black" else q.skin, 3))
        if q.horns == "ram":  # a curl back, down and forward beside the head
            pts = [add(base, (s * hr * 0.1 * k, q.horn * 0.25 * math.sin(k * 1.1), -q.horn * 0.35 * math.sin(k * 0.8)
                              + (q.horn * 0.3 * (k - 2.5) if k > 3 else 0.0))) for k in range(6)]
            m.merge(tube(pts, [q.horn * 0.18 * (1 - k / 7) for k in range(6)], q.horn_mat, 6))
        elif q.horns == "straight":
            m.merge(cone(add(base, (0.0, 0.0, hl * 0.1)), add(base, (s * q.horn * 0.25, q.horn, q.horn * 0.25)),
                         q.horn * 0.15, q.horn_mat))
        elif q.horns == "back":
            m.merge(cone(base, add(base, (s * q.horn * 0.15, q.horn * 0.35, -q.horn)), q.horn * 0.13, q.horn_mat))
        elif q.horns == "antlers":  # a beam up and back, tines branching forward
            h = q.horn
            beam = [base, add(base, (s * h * 0.25, h * 0.45, -h * 0.1)), add(base, (s * h * 0.45, h * 0.85, -h * 0.2)),
                    add(base, (s * h * 0.55, h * 1.15, -h * 0.1))]
            m.merge(tube(beam, [h * 0.07, h * 0.06, h * 0.05, h * 0.02], q.horn_mat, 5))
            for k, (u, length) in enumerate(((0.3, 0.45), (0.6, 0.4), (0.85, 0.3))):
                i = min(2, int(u * 3))
                a, b = beam[i], beam[i + 1]
                at = add(a, mul(sub(b, a), u * 3 - i))
                m.merge(cone(at, add(at, (s * h * 0.1 * k, h * length * 0.7, h * length * 0.7)), h * 0.04,
                             q.horn_mat, 4))
        if q.fangs:  # upper fangs hanging over the lower jaw
            f = (s * sr * 0.55, drop - sr * 0.6, tip - sr * 0.5)
            m.merge(cone(f, add(f, (0.0, -sr * 0.65, 0.0)), sr * 0.16, "claw", 4))
    return m


def _jaw(q):
    sl, sr, hl = q.snout, q.snout_r, q.head
    length = hl * 0.3 + sl
    m = tube([(0.0, 0.0, 0.0), (0.0, -sr * 0.1, length * 0.95)], [(sr, sr * 0.4), (sr * 0.7, sr * 0.3)],
             q.coat, 6, belly=q.belly)
    m.merge(box(sr * 1.3, sr * 0.06, length * 0.8, q.mouth, center=(0.0, sr * 0.38, length * 0.5)))
    if q.tusks:
        for s in (1, -1):
            base = (s * sr * 0.9, sr * 0.2, length * 0.65)
            m.merge(cone(base, add(base, (s * q.tusks * 0.35, q.tusks, q.tusks * 0.15)), q.tusks * 0.2, "claw", 5))
    return m


def _leg(m, q, leg, at, u, l_, rot_u, rot_l, rot_f, front, s):
    """Upper > lower > foot of one leg hanging along -Y, the paw's sole at the ground."""
    r = q.leg_r
    thigh = r * (1.35 if front else 1.7)
    m.add(f"upper_{leg}", tube([(0.0, r * 0.5, 0.0), (0.0, -u * 0.5, 0.0), (0.0, -u, 0.0)],
                               [thigh, (r * 1.15, r * 1.25), r * 0.95], q.coat, 8), at, rot_u, parent="body")
    m.add(f"lower_{leg}", tube([(0.0, r * 0.2, 0.0), (0.0, -l_, 0.0)], [r * 0.95, r * 0.7], q.coat, 7),
          (0.0, -u, 0.0), rot_l, parent=f"upper_{leg}")
    p = q.paw
    foot = Mesh()
    if front and q.hands and not q.hooves:  # a palm with four fingers and a thumb
        foot.merge(box(p * 1.1, p * 0.5, p * 1.0, q.coat, center=(0.0, -p * 0.25, p * 0.25)))
        for k in (-1.5, -0.5, 0.5, 1.5):
            c = (k * p * 0.27, -p * 0.3, p * 0.72)
            tip = add(c, (k * p * 0.04, -p * 0.12, p * 0.45))
            foot.merge(tube([c, tip], [p * 0.11, p * 0.08], q.coat, 5))
            foot.merge(cone(tip, add(tip, (0.0, -p * 0.08, p * 0.12)), p * 0.05, q.feet, 3))
        t = (-s * p * 0.55, -p * 0.2, p * 0.35)  # the thumb, on the inside
        foot.merge(tube([t, add(t, (-s * p * 0.25, -p * 0.05, p * 0.3))], [p * 0.12, p * 0.08], q.coat, 5))
    elif q.hooves:
        foot.merge(cylinder(p * 0.5, p * 0.6, p * 0.5, q.feet, 7, center=(0.0, -p * 0.25, p * 0.1)))
    else:
        # a rounded paw, toes splayed a little, its sole flat on the ground
        foot.merge(sphere(p * 0.62, q.coat, 3, 8, (0.0, -p * 0.06, p * 0.35), (0.9, 0.62, 1.15), hemisphere=True))
        foot.merge(cylinder(p * 0.56, p * 0.5, p * 0.06, q.skin, 8, "y", (0.0, -p * 0.47, p * 0.35)))
        foot.merge(box(p * 1.0, p * 0.36, p * 1.2, q.coat, center=(0.0, -p * 0.26, p * 0.38)))
        for k in (-1, 0, 1):  # claws
            c = (k * p * 0.35, -p * 0.32, p * 1.05)
            foot.merge(cone(c, add(c, (0.0, -p * 0.17, p * 0.3)), p * 0.09, q.feet, 4))
    m.add(f"foot_{leg}", foot, (0.0, -l_, 0.0), rot_f, parent=f"lower_{leg}")
    return {"length": u + l_, "front": front, "side": s, "upper": u, "lower": l_}


# --------------------------------------------------------------------------- quadrupeds standing up

UPRIGHT = ["idle_up", "walk_up", "run_up", "attack_up", "shoot_up", "hit_up", "die_up", "rise", "drop"]
UPRIGHT_GAIT = {"walk_up": (18, 0.38, 0.6, 0.95), "run_up": (12, 0.6, 0.95, 0.72)}  # frames, swing, lift, lean
HUNCH = 0.95  # how far the body rears up (radians): hunched, not straight
HELD_TILT = 0.55  # a held item (part held_r) leans this far forward of the foreleg it is held in
CARRY = 0.3  # how far forward of straight up a carried item points while reared up


def upright_pose(m, lean=HUNCH):
    """Rotations (added to the rest pose) that rear a quadruped up onto its
    hind legs, hunched forward by the rest of a right angle: the hind legs
    turn back under the hips, the forelegs hang as arms reaching a little
    forward, and the neck, head and tail turn so the face looks ahead."""
    r = {"body": (-lean, 0.0, 0.0)}
    for leg, info in m.meta["legs"].items():
        if info["front"]:
            r[f"upper_{leg}"] = (lean - 0.35, 0.0, -info["side"] * 0.12)
            r[f"lower_{leg}"] = (-0.35, 0.0, 0.0)
            r[f"foot_{leg}"] = (0.25, 0.0, 0.0)
        else:
            r[f"upper_{leg}"] = (lean, 0.0, 0.0)
    if "neck" in m.parts:
        r["neck"] = (lean * 0.75, 0.0, 0.0)
        r["head"] = (lean * 0.25, 0.0, 0.0)
    for k, n in enumerate(m.meta.get("tail", [])):
        r[n] = (lean * 0.8 if k == 0 else 0.05, 0.0, 0.0)
    for n in m.parts:
        if n.startswith("wing_"):
            r[n] = (lean * 0.5, 0.0, 0.0)
    return r


def _with(base, extra):
    out = dict(base)
    for n, v in extra.items():
        out[n] = _plus(out.get(n, ZERO), v)
    return out


def _upright_frames(kind, m):
    L = m.meta["length"]
    legs = m.meta["legs"]
    tail = m.meta.get("tail", [])
    arms = {leg: info for leg, info in legs.items() if info["front"]}
    hind = {leg: info for leg, info in legs.items() if not info["front"]}
    base = upright_pose(m)

    def tail_sway(r, t, amount):
        for k, n in enumerate(tail):
            r[n] = _plus(r.get(n, ZERO), (0.0, amount * math.sin(TAU * t - k * 0.8), 0.0))
        return r

    held = "held_r" in m.parts

    def grip(r, target=CARRY):
        """Turn the held item to point `target` radians forward of straight up,
        whatever the arm is doing (key "_grip" adds to the target)."""
        r = dict(r)
        target += r.pop("_grip", ZERO)[0]
        if held:
            chain = sum(r.get(n, ZERO)[0] for n in ("body", "upper_fr", "lower_fr", "foot_fr"))
            r["held_r"] = _plus(r.get("held_r", ZERO), (target - HELD_TILT - chain, 0.0, 0.0))
        return r

    frames = []
    if kind == "idle_up":  # breathing, looking about, the arms hanging loose
        for i in range(20):
            t = i / 20
            r = {"body": (0.03 * math.sin(TAU * t), 0.0, 0.0), "neck": (-0.03 * math.sin(TAU * t), 0.0, 0.0),
                 "head": (0.0, 0.3 * math.sin(TAU * t), 0.05 * math.sin(TAU * t * 2))}
            for leg, info in arms.items():
                r[f"upper_{leg}"] = (0.06 * math.sin(TAU * t + info["side"]), 0.0, 0.0)
            frames.append(pose(m, grip(tail_sway(_with(base, r), t, 0.15))))
        return frames, FPS, True, "hind"
    if kind in ("walk_up", "run_up"):  # a rolling, bow-legged gait, the arms swinging against the legs
        n, swing, lift, lean = UPRIGHT_GAIT[kind]
        base = upright_pose(m, lean)
        run = kind == "run_up"
        for i in range(n):
            t = i / n
            r = {}
            for leg, info in hind.items():
                a = TAU * (t + (0.0 if info["side"] > 0 else 0.5))
                du, dl = -swing * math.sin(a), lift * max(0.0, math.cos(a))
                du -= dl * 0.5
                r[f"upper_{leg}"], r[f"lower_{leg}"] = (du, 0.0, info["side"] * 0.08), (dl, 0.0, 0.0)
                r[f"foot_{leg}"] = (-(du + dl) * 0.7, 0.0, 0.0)
            for leg, info in arms.items():
                a = TAU * (t + (0.5 if info["side"] > 0 else 0.0))
                r[f"upper_{leg}"] = (-swing * (1.1 if run else 0.8) * math.sin(a), 0.0, 0.0)
                r[f"lower_{leg}"] = (-0.5 if run else -0.1 * (1 + math.sin(a)), 0.0, 0.0)
            roll = 0.07 * math.sin(TAU * t)  # the waddle: rolling over each foot in turn
            r["body"] = (0.04 * math.sin(TAU * t * 2), 0.06 * math.sin(TAU * t), roll)
            r["neck"] = (-0.04 * math.sin(TAU * t * 2), -0.05 * math.sin(TAU * t), -roll * 0.6)
            frames.append(pose(m, grip(tail_sway(_with(base, r), t, 0.2 if run else 0.12))))
        return frames, FPS, True, "hind"
    if kind == "attack_up":  # rears back with the right arm raised, then strikes down and forward
        rr, ll = "upper_fr", "upper_fl"
        wind = {"body": (0.25, 0.0, 0.0), rr: (-2.5, 0.0, 0.25), "lower_fr": (-0.5, 0.0, 0.0),
                ll: (-0.4, 0.0, 0.0), "neck": (-0.15, 0.0, 0.0), "jaw": (0.25, 0.0, 0.0), "_grip": (-0.9, 0.0, 0.0)}
        strike = {"body": (-0.25, 0.0, 0.0), rr: (-1.1, 0.0, 0.0), "lower_fr": (0.1, 0.0, 0.0),
                  ll: (0.3, 0.0, 0.0), "neck": (0.2, 0.0, 0.0), "jaw": (0.6, 0.0, 0.0), "_grip": (1.6, 0.0, 0.0)}
        for leg, info in hind.items():
            strike[f"upper_{leg}"] = (0.25 if info["side"] < 0 else -0.25, 0.0, 0.0)
        keys = [(0.0, {}, {}), (0.35, wind, {"body": (0.0, 0.0, -L * 0.08)}),
                (0.6, strike, {"body": (0.0, 0.0, L * 0.22)}), (0.72, strike, {"body": (0.0, 0.0, L * 0.22)}),
                (1.0, {}, {})]
        for i in range(12):
            r, mv = _keyed(keys, i / 11)
            frames.append(pose(m, grip(_with(base, r)), mv))
        return frames, FPS, False, "hind"
    if kind == "shoot_up":  # raises what it holds to the shoulder, aims along it, fires and takes the kick
        aim = {"upper_fr": (-1.0, 0.0, 0.1), "lower_fr": (0.35, 0.0, 0.0), "upper_fl": (-0.8, 0.0, -0.2),
               "lower_fl": (-0.4, 0.0, 0.0), "neck": (-0.1, 0.0, 0.0), "_grip": (math.pi / 2 - CARRY, 0.0, 0.0)}
        kick = _with(aim, {"body": (0.12, 0.0, 0.0), "upper_fr": (-0.15, 0.0, 0.0), "neck": (-0.08, 0.0, 0.0)})
        keys = [(0.0, {}, {}), (0.3, aim, {}), (0.45, kick, {"body": (0.0, 0.0, -L * 0.04)}), (0.7, aim, {}),
                (1.0, {}, {})]
        for i in range(10):
            r, mv = _keyed(keys, i / 9)
            frames.append(pose(m, grip(_with(base, r)), mv))
        return frames, FPS, False, "hind"
    if kind == "hit_up":  # rocked back, arms flung up
        hurt = {"body": (-0.3, 0.0, 0.1), "neck": (-0.4, 0.0, 0.0), "jaw": (0.45, 0.0, 0.0),
                "upper_fr": (-0.6, 0.0, 0.0), "upper_fl": (-0.5, 0.0, 0.0)}
        keys = [(0.0, {}, {}), (0.3, hurt, {"body": (0.0, 0.0, -L * 0.12)}), (1.0, {}, {})]
        for i in range(7):
            r, mv = _keyed(keys, i / 6)
            frames.append(pose(m, grip(_with(base, r)), mv))
        return frames, FPS, False, "hind"
    if kind == "die_up":  # the knees go, then it topples forward onto its side
        for i in range(16):
            t = min(1.0, i / 12)
            e = t * t * (3 - 2 * t)
            k = min(1.0, t * 2)
            r = {"body": (HUNCH * e, 0.0, e * math.pi / 2), "neck": (0.3 * e, 0.0, 0.0), "head": (0.2 * e, 0.0, 0.0),
                 "jaw": (0.4 * e, 0.0, 0.0)}
            for leg, info in legs.items():
                if info["front"]:
                    r[f"upper_{leg}"] = (-0.6 * e, 0.0, 0.0)
                else:
                    r[f"upper_{leg}"], r[f"lower_{leg}"] = (-0.7 * k, 0.0, 0.0), (0.6 * k, 0.0, 0.0)
            for j, nm in enumerate(tail):
                r[nm] = (-0.4 * e if j == 0 else 0.0, 0.0, 0.0)
            frames.append(pose(m, grip(_with(base, r))))
        return frames, FPS, False, "all"
    if kind in ("rise", "drop"):  # from all fours up onto the hind legs, or back down
        n = 10
        for i in range(n):
            t = i / (n - 1)
            t = t if kind == "rise" else 1.0 - t
            e = t * t * (3 - 2 * t)
            r = {k: tuple(c * e for c in v) for k, v in base.items()}
            for leg, info in arms.items():  # the arms push off: bent through the middle of the move
                r[f"lower_{leg}"] = _plus(r.get(f"lower_{leg}", ZERO), (-0.6 * math.sin(math.pi * e), 0.0, 0.0))
            frames.append(pose(m, grip(r, HELD_TILT + (CARRY - HELD_TILT) * e)))
        return frames, FPS, False, "feet"
    raise ValueError(f"unknown upright clip {kind!r}: use one of {UPRIGHT}")


# --------------------------------------------------------------------------- bugs

def bug(b, name="bug"):
    m = _model(name, "bug", "thorax", {"jaws": b.jaws})
    tx, ty, tz = b.thorax
    shell = b.shell
    legs_mat = b.leg_mat or shell
    thorax = sphere(1.0, shell, 5, 10).transformed(scale(tx, ty, tz))
    m.add("thorax", thorax, (0.0, b.height, 0.0))
    ax, ay, az = b.abdomen
    abdomen = sphere(1.0, b.shell_abdomen or shell, 6, 12).transformed(translate(0.0, 0.0, -az * 0.95),
                                                                       scale(ax, ay, az))
    m.add("abdomen", abdomen, (0.0, ty * 0.25, -tz * 0.75), (0.0 if b.tail else 0.12, 0.0, 0.0),
          parent="thorax")
    h = b.head
    head = sphere(h, shell, 4, 8, stretch=(1.0, 0.85, 1.0), center=(0.0, 0.0, h * 0.6))
    if b.eyes:
        _eyes(head, (0.0, h * 0.35, h * 1.35), h * 0.22, h * 0.15, b.eye_mat, b.eyes if b.eyes <= 4 else 4,
              rows=1 if b.eyes <= 4 else 2)
    if b.horn:
        head.merge(cone((0.0, h * 0.4, h * 1.2), (0.0, h * 0.4 + b.horn * 0.8, h * 1.2 + b.horn * 0.6),
                        h * 0.3, shell, 6))
    m.add("head", head, (0.0, ty * 0.1, tz * 0.85), parent="thorax")
    for side, s in (("l", 1), ("r", -1)):
        base = (s * h * 0.35, -h * 0.35, h * 1.3)
        if b.jaws == "fangs":
            jaw = cone(ZERO, (0.0, -h * 0.55, h * 0.15), h * 0.16, b.fang_mat, 5)
        else:  # mandibles: hooked blades closing across the front
            jaw = tube([ZERO, (s * h * 0.15, 0.0, h * 0.55), (-s * h * 0.2, 0.0, h * 0.85)],
                       [h * 0.12, h * 0.1, h * 0.02], shell, 5)
        m.add(f"jaw_{side}", jaw, base, parent="head")

    # walking legs: coxa (yaw) > femur (raised) > tibia (down to the ground)
    legs = {}
    pairs = b.legs
    for i in range(pairs):
        f = i / max(pairs - 1, 1)
        z = tz * (0.55 - 1.1 * f)
        yaw = -0.75 + 1.5 * f  # the front pair reach forward, the back pair back
        for side, s in (("l", 1), ("r", -1)):
            leg = f"{i}{side}"
            cox = tx * 0.35
            u = b.reach * 0.45
            a = b.raise_
            c = 1.15  # the tibia's slope down to the ground
            l_ = (b.height + u * math.sin(a)) / math.sin(c)
            m.add(f"coxa_{leg}", tube([ZERO, (s * cox, 0.0, 0.0)], [b.leg_r * 1.3, b.leg_r * 1.2], legs_mat, 5),
                  (s * tx * 0.75, -ty * 0.2, z), (0.0, s * yaw, 0.0), parent="thorax")
            m.add(f"femur_{leg}", tube([ZERO, (s * u, 0.0, 0.0)], [b.leg_r * 1.2, b.leg_r], legs_mat, 5),
                  (s * cox, 0.0, 0.0), (0.0, 0.0, s * a), parent=f"coxa_{leg}")
            m.add(f"tibia_{leg}", tube([ZERO, (s * l_, 0.0, 0.0)], [b.leg_r, b.leg_r * 0.35], legs_mat, 5),
                  (s * u, 0.0, 0.0), (0.0, 0.0, -s * (a + c)), parent=f"femur_{leg}")
            legs[leg] = {"pair": i, "side": s, "reach": cox + u * math.cos(a) + l_ * math.cos(c)}
    m.meta["legs"] = legs
    if b.pincers:
        p = b.pincers
        for side, s in (("l", 1), ("r", -1)):
            m.add(f"arm_{side}", tube([ZERO, (s * p * 0.5, 0.0, p * 0.25)], [b.leg_r * 1.8, b.leg_r * 1.5],
                                      shell, 6), (s * tx * 0.6, 0.0, tz * 0.8), (0.0, -s * 0.5, s * 0.25),
                  parent="thorax")
            claw = tube([ZERO, (0.0, 0.0, p * 0.25), (0.0, 0.0, p * 0.55)], [p * 0.12, (p * 0.16, p * 0.11), p * 0.03],
                        shell, 7)
            claw.merge(cone((s * p * 0.05, 0.0, p * 0.25), (s * p * 0.12, 0.0, p * 0.55), p * 0.05, shell, 5))
            m.add(f"claw_{side}", claw, (s * p * 0.5, 0.0, p * 0.25), (0.0, s * 0.6, 0.0), parent=f"arm_{side}")
    tail = []
    if b.tail:
        seg = b.tail_len / b.tail
        parent, at = "abdomen", (0.0, ay * 0.3, -az * 1.85)
        for k in range(b.tail):
            r = b.abdomen[0] * 0.35 * (1 - 0.12 * k)
            mesh = tube([ZERO, (0.0, 0.0, -seg * 1.05)], [r, r * 0.88], shell, 6)
            if k == b.tail - 1:
                mesh.merge(sphere(r * 1.3, shell, 3, 6, center=(0.0, 0.0, -seg * 1.2)))
                mesh.merge(cone((0.0, 0.0, -seg * 1.3), (0.0, -r * 1.6, -seg * 1.3 + r * 1.8), r * 0.4, "claw", 5))
            m.add(f"tail_{k}", mesh, at, (0.75 if k else 0.35, 0.0, 0.0), parent=parent)
            tail.append(f"tail_{k}")
            parent, at = f"tail_{k}", (0.0, 0.0, -seg)
    m.meta["tail"] = tail
    reach = sum(v["reach"] for v in legs.values()) / len(legs)
    for gait in ("walk", "run"):
        frames, swing, _ = BUG_GAIT[gait]
        m.meta[f"{gait}_speed"] = speed(2 * reach * math.sin(swing), frames)
    return _finish(m)


# --------------------------------------------------------------------------- flyers

def flyer(f, name="flyer"):
    m = _model(name, "flyer", "body", {"wing": f.wing})
    bx, by, bz = f.body
    body = sphere(1.0, f.coat, 5, 10).transformed(scale(bx, by, bz))
    for s in (1, -1):  # little legs tucked under
        hip = (s * bx * 0.4, -by * 0.7, -bz * 0.3)
        body.merge(tube([hip, add(hip, (0.0, -by * 0.6, -bz * 0.2))], [bx * 0.12, bx * 0.08], f.feet, 4))
    if f.tail:
        for k in (-1, 0, 1):
            body.merge(sheet([(0.0, 0.0, -bz * 0.8), (k * f.tail * 0.45 - f.tail * 0.12, 0.0, -bz * 0.8 - f.tail),
                              (k * f.tail * 0.45 + f.tail * 0.12, 0.0, -bz * 0.8 - f.tail)], f.coat))
    m.add("body", body, (0.0, f.hover, 0.0))
    h = f.head
    head = sphere(h, f.coat, 4, 8, center=(0.0, 0.0, h * 0.5))
    _eyes(head, (0.0, h * 0.25, h * 1.25), h * 0.38, h * 0.2, f.eyes)
    for s in (1, -1):
        if f.ears:
            base = (s * h * 0.45, h * 0.6, h * 0.35)
            head.merge(cone(base, add(base, (s * f.ears * 0.4, f.ears, -f.ears * 0.2)), f.ears * 0.45, f.coat, 4))
        if f.fangs and not f.beak:
            c = (s * h * 0.2, -h * 0.45, h * 1.3)
            head.merge(cone(c, add(c, (0.0, -h * 0.35, 0.0)), h * 0.07, "claw", 4))
    if f.beak:
        head.merge(cone((0.0, -h * 0.1, h * 1.2), (0.0, -h * 0.35, h * 1.2 + f.beak), h * 0.3, f.beak_mat, 6))
    m.add("head", head, (0.0, by * 0.4, bz * 0.85), parent="body")
    for side, s in (("l", 1), ("r", -1)):
        inner, outer = wing(f.span, f.chord, f.wing_mat, s, f.wing, f.coat)
        m.add(f"wing_{side}", inner, (s * bx * 0.8, by * 0.35, bz * 0.15), (0.0, 0.0, s * 0.15), parent="body")
        m.add(f"wingtip_{side}", outer, (s * f.span / 2, 0.0, 0.0), parent=f"wing_{side}")
    m.meta["walk_speed"] = round(f.span * 1.5, 3)  # suggestions: flying speed is not tied to the flap
    m.meta["run_speed"] = round(f.span * 3.5, 3)
    return _finish(m)


# --------------------------------------------------------------------------- slimes

def blob(b, name="slime"):
    m = _model(name, "slime", "base", {})
    R, H = b.radius, b.height

    def rings(profile):
        return [[(math.cos(TAU * k / 12) * r, y, math.sin(TAU * k / 12) * r) for k in range(12)] for y, r in profile]
    # three pieces that overlap, so they can slide over each other as it squashes
    m.add("base", loft(rings([(0.0, R * 0.82), (H * 0.06, R), (H * 0.22, R * 0.98), (H * 0.36, R * 0.93)]), b.mat))
    m.add("body", loft(rings([(-H * 0.08, R * 0.9), (H * 0.15, R * 0.86), (H * 0.35, R * 0.72)]), b.mat),
          (0.0, H * 0.3, 0.0), parent="base")
    m.add("top", loft(rings([(-H * 0.06, R * 0.72), (H * 0.12, R * 0.58), (H * 0.28, R * 0.32), (H * 0.38, R * 0.05)]),
                      b.mat), (0.0, H * 0.32, 0.0), parent="body")
    inner = Mesh()
    if b.core == "skull":
        c = (0.0, H * 0.05, 0.0)
        r = min(R, H) * 0.28
        inner.merge(sphere(r, "bone", 4, 8, center=c, stretch=(1.0, 0.95, 1.1)))
        for s in (1, -1):
            inner.merge(box(r * 0.36, r * 0.28, r * 0.07, "paint_black", center=(s * r * 0.4, H * 0.06, r * 1.07)))
    elif b.core == "gem":
        inner.merge(sphere(min(R, H) * 0.2, "gem_purple", 2, 6, center=(0.0, H * 0.08, 0.0), stretch=(1.0, 1.5, 1.0)))
    if b.eyes:
        _eyes(inner, (0.0, H * 0.12, R * 0.78), R * 0.28, b.eye_size, b.eyes)
    if inner.tris:
        m.add("face", inner, parent="body")
    m.meta["walk_speed"] = round(R * 1.6, 3)  # suggestions: one hop a cycle carries it about this far a second
    m.meta["run_speed"] = round(R * 3.2, 3)
    return _finish(m)


# --------------------------------------------------------------------------- bipeds

class Biped(Spec):
    """A beast on two legs, its body held level over the hips and balanced by
    a heavy tail (theropods, running birds, crested grazers). hip: the hip's
    height; length: hips to the base of the neck; pitch: how far the body
    tilts up toward the front (radians); arm: the little arms' length (0: none);
    the head, ears, horns and fangs are a Quad's."""
    DEFAULTS = dict(length=1.4, hip=1.0, chest=(0.2, 0.25), hips=(0.2, 0.24), pitch=0.12, neck=0.4, neck_r=0.1,
                    neck_angle=0.45, head=0.34, head_r=0.11, snout=0.24, snout_r=0.07, leg_r=0.08, paw=0.12,
                    hooves=False, arm=0.3, arm_r=0.035, tail_len=1.6, tail_r=0.13, tail_lift=0.08, tail_curl=-0.03,
                    ears=None, ear=0.05, horns=None, horn=0.2, tusks=0.0, fangs=True, coat="scales_green",
                    belly="hide", skin="maw", feet="claw", eyes="eye_yellow", horn_mat="horn", tail_mat=None,
                    mouth="maw")
    LENGTHS = ["length", "hip", "chest", "hips", "neck", "neck_r", "head", "head_r", "snout", "snout_r", "leg_r",
               "paw", "arm", "arm_r", "tail_len", "tail_r", "ear", "horn", "tusks"]


BIPED_GAIT = {"walk": (16, 0.4, 0.7), "run": (10, 0.75, 1.15)}


def biped(q, name="biped"):
    m = _model(name, "biped", "body", {"length": q.length})
    L = q.length
    cx, cy = q.chest
    hx, hy = q.hips
    rise = math.tan(q.pitch)
    stations = [(-0.28, 0.75, 0.75, hx, hy), (0.0, 1.05, 1.0, hx, hy), (0.35, 1.0, 1.0, cx, cy),
                (0.62, 0.85, 0.85, cx, cy), (0.8, 0.55, 0.55, cx, cy)]
    pts = [(0.0, z * L * rise, z * L) for z, _, _, _, _ in stations]
    radii = [(kx * rx, ky * ry) for _, kx, ky, rx, ry in stations]
    m.add("body", tube(pts, radii, q.coat, 10, belly=q.belly), (0.0, q.hip, 0.0))

    # neck, head and jaw
    neck_base = (0.0, 0.72 * L * rise + cy * 0.3, L * 0.72)
    m.add("neck", tube([ZERO, (0.0, 0.0, q.neck)], [(q.neck_r * 1.2, q.neck_r * 1.3), q.neck_r], q.coat, 8,
                       belly=q.belly), neck_base, (-q.neck_angle, 0.0, 0.0), parent="body")
    m.add("head", _skull(q), (0.0, 0.0, q.neck), (q.neck_angle * 0.9, 0.0, 0.0), parent="neck")
    m.add("jaw", _jaw(q), (0.0, -q.head_r * 0.55, q.head * 0.15), parent="head")

    # little arms under the chest, reaching forward, with claws
    arms = []
    if q.arm:
        for side, s in (("l", 1), ("r", -1)):
            at = (s * cx * 0.7, 0.5 * L * rise - cy * 0.35, L * 0.55)
            u = q.arm * 0.5
            m.add(f"arm_{side}", tube([ZERO, (0.0, -u, 0.0)], [q.arm_r * 1.3, q.arm_r], q.coat, 6), at,
                  (-0.5, 0.0, s * 0.15), parent="body")
            hand = tube([ZERO, (0.0, -u, 0.0)], [q.arm_r, q.arm_r * 0.8], q.coat, 6)
            for k in (-1, 1):
                c = (k * q.arm_r * 0.5, -u, 0.0)
                hand.merge(cone(c, add(c, (0.0, -q.arm_r * 2.2, q.arm_r * 1.2)), q.arm_r * 0.35, q.feet, 4))
            m.add(f"hand_{side}", hand, (0.0, -u, 0.0), (-0.9, 0.0, 0.0), parent=f"arm_{side}")
            arms += [f"arm_{side}", f"hand_{side}"]
    m.meta["arms"] = arms

    # the tail: four segments tapering behind the hips
    segs = 4
    seg = q.tail_len / segs
    parent, at = "body", (0.0, -0.25 * L * rise + hy * 0.1, -L * 0.26)
    for k in range(segs):
        r0 = q.tail_r * (1.0 - 0.22 * k)
        r1 = q.tail_r * (1.0 - 0.22 * (k + 1)) * (0.35 if k == segs - 1 else 1.0)
        mesh = tube([ZERO, (0.0, 0.0, -seg * 0.5), (0.0, 0.0, -seg * 1.06)], [r0, (r0 + r1) / 2, r1],
                    q.tail_mat or q.coat, 7, belly=q.belly)
        m.add(f"tail_{k}", mesh, at, (q.tail_lift if k == 0 else q.tail_curl, 0.0, 0.0), parent=parent)
        parent, at = f"tail_{k}", (0.0, 0.0, -seg)
    m.meta["tail"] = [f"tail_{k}" for k in range(segs)]

    # legs: digitigrade, the hock high, solved so each foot stands on the ground
    legs = {}
    for side, s in (("l", 1), ("r", -1)):
        at = (s * hx * 0.8, -hy * 0.15, 0.0)
        a, b = LEG_POSE["digitigrade"][1]
        reach = q.hip + at[1] - q.paw * 0.5
        u = reach / (math.cos(a) + 1.1 * math.cos(a + b))
        legs[side] = _leg(m, q, side, at, u, u * 1.1, (a, 0.0, 0.0), (b, 0.0, 0.0), (-(a + b), 0.0, 0.0), False, s)
    m.meta["legs"] = legs
    leg = legs["l"]["length"]
    for gait, k in (("walk", 2.0), ("run", 2.6)):
        frames, swing, _ = BIPED_GAIT[gait]
        m.meta[f"{gait}_speed"] = speed(k * leg * math.sin(swing), frames)
    return _finish(m)


# --------------------------------------------------------------------------- crawlers

class Crawler(Spec):
    """A long, many-legged crawler (centipedes, millipedes): `segments` body
    segments of `seg` metres, each with a pair of legs, a head with antennae
    and fangs, and tail feelers (cerci). height: the body's height over the
    ground; leg: how far a leg reaches out."""
    DEFAULTS = dict(segments=10, seg=0.16, width=0.09, height=0.08, leg=0.16, leg_r=0.012, head=0.08,
                    antennae=0.22, fangs=True, cerci=0.12, spines=0.0, shell="chitin_brown", belly=None,
                    leg_mat=None, eye_mat="eye_black", fang_mat="claw")
    LENGTHS = ["seg", "width", "height", "leg", "leg_r", "head", "antennae", "cerci", "spines"]


CRAWLER_GAIT = {"walk": (12, 0.35, 0.5), "run": (8, 0.5, 0.7)}


def crawler(c, name="crawler"):
    m = _model(name, "crawler", "seg_0", {"segments": c.segments})
    n = int(c.segments)
    legs_mat = c.leg_mat or c.shell
    legs = {}
    for k in range(n):
        taper = 1.0 - 0.35 * max(0.0, (k - n * 0.6) / max(n * 0.4, 1))
        w, h = c.width * taper, c.height * 0.75 * taper
        mesh = sphere(1.0, c.shell, 4, 8).transformed(translate(0.0, 0.0, -c.seg * 0.45), scale(w, h, c.seg * 0.62))
        if c.belly:
            mesh.merge(box(w * 1.2, h * 0.2, c.seg * 0.8, c.belly, center=(0.0, -h * 0.75, -c.seg * 0.45)))
        if c.spines:
            for s in (1, -1):
                b = (s * w * 0.6, h * 0.6, -c.seg * 0.45)
                mesh.merge(cone(b, add(b, (s * c.spines * 0.5, c.spines, -c.spines * 0.3)), c.spines * 0.15,
                                c.shell, 4))
        at, parent = ((0.0, c.height, 0.0), None) if k == 0 else ((0.0, 0.0, -c.seg), f"seg_{k - 1}")
        m.add(f"seg_{k}", mesh, at, parent=parent)
        u = c.leg * 0.45
        a, cc = 0.7, 1.2
        length = (c.height + u * math.sin(a)) / math.sin(cc)
        for side, s in (("l", 1), ("r", -1)):
            leg = f"{k}{side}"
            fem = tube([ZERO, (s * u, 0.0, 0.0)], [c.leg_r * 1.3, c.leg_r], legs_mat, 5)
            m.add(f"femur_{leg}", fem, (s * w * 0.8, -h * 0.3, -c.seg * 0.45), (0.0, 0.0, s * a), parent=f"seg_{k}")
            m.add(f"tibia_{leg}", tube([ZERO, (s * length, 0.0, 0.0)], [c.leg_r, c.leg_r * 0.4], legs_mat, 4),
                  (s * u, 0.0, 0.0), (0.0, 0.0, -s * (a + cc)), parent=f"femur_{leg}")
            legs[leg] = {"seg": k, "side": s, "reach": w * 0.8 + u * math.cos(a) + length * math.cos(cc)}
    m.meta["legs"] = legs
    hd = c.head
    head = sphere(hd, c.shell, 4, 8, stretch=(1.2, 0.7, 1.0), center=(0.0, 0.0, hd * 0.6))
    _eyes(head, (0.0, hd * 0.25, hd * 1.2), hd * 0.5, hd * 0.16, c.eye_mat)
    m.add("head", head, (0.0, 0.0, c.seg * 0.1), parent="seg_0")
    jaws = []
    for side, s in (("l", 1), ("r", -1)):
        if c.antennae:
            base = (s * hd * 0.4, hd * 0.3, hd * 1.3)
            m.add(f"antenna_{side}", tube([ZERO, (s * c.antennae * 0.3, c.antennae * 0.35, c.antennae * 0.9)],
                                          [c.leg_r * 0.9, c.leg_r * 0.3], legs_mat, 4), base, parent="head")
        if c.fangs:
            jaw = tube([ZERO, (s * hd * 0.25, -hd * 0.2, hd * 0.5), (-s * hd * 0.3, -hd * 0.3, hd * 0.75)],
                       [hd * 0.12, hd * 0.09, hd * 0.02], c.fang_mat, 5)
            m.add(f"jaw_{side}", jaw, (s * hd * 0.45, -hd * 0.3, hd * 1.1), parent="head")
            jaws.append(f"jaw_{side}")
        if c.cerci:
            last = f"seg_{n - 1}"
            m.add(f"cercus_{side}", tube([ZERO, (s * c.cerci * 0.3, c.cerci * 0.15, -c.cerci)],
                                         [c.leg_r, c.leg_r * 0.3], legs_mat, 4), (s * c.width * 0.3, 0.0, -c.seg * 0.9),
                  parent=last)
    m.meta["jaws"] = jaws
    m.meta["antennae"] = [p for p in m.parts if p.startswith("antenna_")]
    reach = c.seg * 0.9
    for gait in ("walk", "run"):
        frames, swing, _ = CRAWLER_GAIT[gait]
        m.meta[f"{gait}_speed"] = speed(reach * 2.0 * math.sin(swing) * 2.0, frames)
    return _finish(m)


# --------------------------------------------------------------------------- clips

def _ease(t):
    return t * t * (3 - 2 * t)


def _plus(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def pose(m, rots=None, moves=None):
    """A copy of m sharing its meshes: rotations added to the rest pose, offsets added to the parts'."""
    f = Model(m.name, m.meta)
    rest = m.meta["rest"]
    for n, part in m.parts.items():
        p = copy.copy(part)
        if rots and n in rots:
            p.rot = _plus(rest.get(n, ZERO), rots[n])
        if moves and n in moves:
            p.offset = _plus(part.offset, moves[n])
        f.parts[n] = p
    return f


def lowest(f, names=None):
    """The lowest point (y) of the named parts of a model (all of them by default)."""
    low = math.inf
    for n in names or f.parts:
        mat = f.world_matrix(n)
        for tri in f.parts[n].mesh.tris:
            for p in tri[:3]:
                low = min(low, apply(mat, p)[1])
    return low


def _lift(f, dy):
    root = f.parts[f.meta["root"]]
    x, y, z = root.offset
    root.offset = (x, y + dy, z)


def place(f, how, feet=()):
    """Put a posed frame on the ground: "feet" stands it on its feet (nothing
    below the ground), "all" rests it on its lowest point, "floor" only lifts
    whatever went below the ground."""
    if how == "feet":
        _lift(f, -lowest(f, feet))
    elif how == "all":
        _lift(f, -lowest(f))
    if how != "all":
        _lift(f, max(0.0, -lowest(f)))
    return f


def _keyed(keys, t):
    """Interpolate keyed poses [(t, {part: rot}, {part: move})] at t in [0, 1] (smoothstep)."""
    for (t0, r0, m0), (t1, r1, m1) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            e = (t - t0) / (t1 - t0)
            e = e * e * (3 - 2 * e)

            def blend(a, b):
                return {n: tuple(a.get(n, ZERO)[i] + (b.get(n, ZERO)[i] - a.get(n, ZERO)[i]) * e for i in range(3))
                        for n in set(a) | set(b)}
            return blend(r0, r1), blend(m0, m1)
    return dict(keys[-1][1]), dict(keys[-1][2])


def _feet(m):
    plan = m.meta["plan"]
    if plan == "quadruped":
        return [n for n in m.parts if n.startswith("foot_")]
    if plan in ("bug", "crawler"):
        return [n for n in m.parts if n.startswith("tibia_")]
    if plan == "biped":
        return [n for n in m.parts if n.startswith("foot_")]
    return []  # flyers and slimes are not on their feet


def _quad_frames(kind, m):
    if kind in UPRIGHT:
        return _upright_frames(kind, m)
    if kind in PET:
        return _pet_frames(kind, m)
    if kind == "swim":
        return _swim_frames(m)
    L = m.meta["length"]
    legs = m.meta["legs"]
    tail = m.meta["tail"]
    wings = [n for n in m.parts if n.startswith("wing")]

    def legs_at(t, phases, swing, lift):
        r = {}
        for leg, info in legs.items():
            a = TAU * (t + phases[leg])
            du, dl = -swing * math.sin(a), lift * max(0.0, math.cos(a))
            if not info["front"]:
                du -= dl * 0.5  # the hind knee comes forward as the hock lifts
            r[f"upper_{leg}"], r[f"lower_{leg}"] = (du, 0.0, 0.0), (dl, 0.0, 0.0)
            r[f"foot_{leg}"] = (-(du + dl) * 0.7, 0.0, 0.0)
        return r

    def sway(r, t, amount):
        for k, n in enumerate(tail):
            r[n] = _plus(r.get(n, ZERO), (0.0, amount * math.sin(TAU * t - k * 0.8), 0.0))
        for n in wings:
            side = 1 if n.endswith("l") else -1
            r[n] = _plus(r.get(n, ZERO), (0.0, 0.0, side * 0.08 * math.sin(TAU * t)))
        return r

    frames = []
    if kind == "idle":
        for i in range(16):
            t = i / 16
            r = sway({"body": (0.01 * math.sin(TAU * t), 0.0, 0.0),
                      "neck": (0.06 * math.sin(TAU * t * 2) * 0.3, 0.2 * math.sin(TAU * t), 0.0),
                      "head": (0.0, 0.1 * math.sin(TAU * t), 0.0)}, t, 0.2)
            frames.append(pose(m, r))
        return frames, FPS, True, "feet"
    if kind == "eat":  # head down to graze, chewing, then up to look about
        dip = m.meta.get("graze", 1.2)
        for i in range(24):
            t = i / 24
            e = _ease(min(1.0, t / 0.2)) * _ease(min(1.0, (1.0 - t) / 0.15))
            chew = 0.12 * max(0.0, math.sin(TAU * t * 5)) * e
            r = sway({"body": (0.06 * e, 0.0, 0.0), "neck": (dip * e, 0.0, 0.0), "head": (0.3 * e, 0.0, 0.0),
                      "jaw": (chew, 0.0, 0.0)}, t, 0.12)
            for leg, info in legs.items():
                if info["front"]:  # the forelegs give a little so the head reaches the grass
                    r[f"upper_{leg}"] = (-0.12 * e, 0.0, 0.0)
                    r[f"lower_{leg}"] = (0.2 * e, 0.0, 0.0)
                    r[f"foot_{leg}"] = (-0.08 * e, 0.0, 0.0)
            frames.append(pose(m, r))
        return frames, FPS, True, "feet"
    if kind in ("walk", "run"):
        walk = kind == "walk"
        n, swing, lift = QUAD_GAIT[kind]
        phases = ({"bl": 0.0, "fl": 0.25, "br": 0.5, "fr": 0.75} if walk
                  else {"fl": 0.0, "br": 0.0, "fr": 0.5, "bl": 0.5})
        for i in range(n):
            t = i / n
            r = legs_at(t, phases, swing, lift)
            r["body"] = (0.0 if walk else 0.05 * math.sin(TAU * t * 2), 0.0, 0.0)
            r["neck"] = (0.05 * math.sin(TAU * t * 2), 0.0, 0.0)
            frames.append(pose(m, sway(r, t, 0.15 if walk else 0.3)))
        return frames, FPS, True, "feet"
    if kind == "attack":
        crouch = {"body": (0.08, 0.0, 0.0), "neck": (0.25, 0.0, 0.0), "jaw": (0.15, 0.0, 0.0)}
        lunge = {"body": (-0.05, 0.0, 0.0), "neck": (-0.1, 0.0, 0.0), "head": (0.15, 0.0, 0.0), "jaw": (0.7, 0.0, 0.0)}
        for leg, info in legs.items():
            if not info["front"]:
                lunge[f"upper_{leg}"] = (0.35, 0.0, 0.0)
                lunge[f"foot_{leg}"] = (-0.35, 0.0, 0.0)
        bite = dict(lunge, jaw=(-0.05, 0.0, 0.0))
        back = {"body": (0.0, 0.0, -L * 0.1)}
        keys = [(0.0, {}, {}), (0.3, crouch, back), (0.55, lunge, {"body": (0.0, 0.0, L * 0.22)}),
                (0.7, bite, {"body": (0.0, 0.0, L * 0.22)}), (1.0, {}, {})]
        for i in range(10):
            r, mv = _keyed(keys, i / 9)
            frames.append(pose(m, sway(r, i / 9, 0.1), mv))
        return frames, FPS, False, "feet"
    if kind == "hit":
        keys = [(0.0, {}, {}), (0.3, {"body": (-0.12, 0.0, 0.12), "neck": (-0.4, 0.0, 0.0), "jaw": (0.35, 0.0, 0.0)},
                                {"body": (0.0, 0.0, -L * 0.1)}), (1.0, {}, {})]
        for i in range(6):
            r, mv = _keyed(keys, i / 5)
            frames.append(pose(m, r, mv))
        return frames, FPS, False, "feet"
    if kind == "die":
        for i in range(12):
            t = min(1.0, i / 9)
            e = t * t * (3 - 2 * t)
            r = {"body": (0.0, 0.0, e * math.pi / 2), "neck": (0.3 * e, 0.0, 0.0), "head": (0.2 * e, 0.0, 0.0),
                 "jaw": (0.4 * e, 0.0, 0.0)}
            for leg in legs:
                r[f"lower_{leg}"] = (-0.2 * e, 0.0, 0.0)
            for k, n in enumerate(tail):
                r[n] = (-0.25 * e if k == 0 else 0.0, 0.0, 0.0)
            for n in wings:
                r[n] = (0.0, 0.0, -0.6 * e if n.endswith("l") else 0.6 * e)
            frames.append(pose(m, r))
        return frames, FPS, False, "all"
    raise ValueError(f"unknown clip {kind!r}: use one of {CLIPS}")


def _bug_frames(kind, m):
    legs = m.meta["legs"]
    tail = m.meta["tail"]
    arms = [n for n in m.parts if n.startswith(("arm_", "claw_"))]

    def legs_at(t, swing, lift):
        r = {}
        for leg, info in legs.items():
            s = info["side"]
            a = TAU * (t + 0.5 * ((info["pair"] + (0 if s > 0 else 1)) % 2))
            r[f"coxa_{leg}"] = (0.0, s * swing * math.sin(a), 0.0)
            r[f"femur_{leg}"] = (0.0, 0.0, s * lift * max(0.0, math.cos(a)))
        return r

    def jaws(r, amount):
        if m.meta["jaws"] == "fangs":  # fangs swing forward, mandibles open sideways
            r["jaw_l"] = r["jaw_r"] = (-amount, 0.0, 0.0)
        else:
            r["jaw_l"], r["jaw_r"] = (0.0, -amount, 0.0), (0.0, amount, 0.0)
        for n in arms:
            if n.startswith("claw_"):
                r[n] = (0.0, (1 if n.endswith("l") else -1) * amount * 0.5, 0.0)
        return r

    frames = []
    if kind == "idle":
        for i in range(12):
            t = i / 12
            r = jaws({"abdomen": (0.04 * math.sin(TAU * t), 0.0, 0.0)}, 0.12 * max(0.0, math.sin(TAU * t * 2)))
            for k, n in enumerate(tail):
                r[n] = (0.06 * math.sin(TAU * t - k * 0.6), 0.0, 0.0)
            frames.append(pose(m, r))
        return frames, FPS, True, "feet"
    if kind in ("walk", "run"):
        n, swing, lift = BUG_GAIT[kind]
        for i in range(n):
            t = i / n
            r = legs_at(t, swing, lift)
            r["abdomen"] = (0.03 * math.sin(TAU * t * 2), 0.04 * math.sin(TAU * t), 0.0)
            frames.append(pose(m, r))
        return frames, FPS, True, "feet"
    if kind == "attack":
        rear = jaws({"thorax": (-0.35, 0.0, 0.0), "abdomen": (0.3, 0.0, 0.0)}, 0.5)
        strike = jaws({"thorax": (0.12, 0.0, 0.0)}, -0.1)
        for leg, info in legs.items():
            if info["pair"] == 0:
                rear[f"femur_{leg}"] = (0.0, 0.0, info["side"] * 0.9)
                strike[f"femur_{leg}"] = (0.0, 0.0, info["side"] * 0.2)
        for k, n in enumerate(tail):  # the sting comes over the back
            rear[n] = (0.25, 0.0, 0.0)
            strike[n] = (-0.45 if k else -0.2, 0.0, 0.0)
        reach = m.meta["footprint"][1] * 0.15
        keys = [(0.0, {}, {}), (0.4, rear, {}), (0.6, strike, {"thorax": (0.0, 0.0, reach)}),
                (0.75, strike, {"thorax": (0.0, 0.0, reach)}), (1.0, {}, {})]
        for i in range(10):
            r, mv = _keyed(keys, i / 9)
            frames.append(pose(m, r, mv))
        return frames, FPS, False, "feet"
    if kind == "hit":
        keys = [(0.0, {}, {}), (0.3, {"thorax": (-0.2, 0.0, 0.1)}, {"thorax": (0.0, 0.0, -0.05)}), (1.0, {}, {})]
        for i in range(6):
            r, mv = _keyed(keys, i / 5)
            frames.append(pose(m, r, mv))
        return frames, FPS, False, "feet"
    if kind == "die":  # over onto its back, legs curling in
        for i in range(12):
            t = min(1.0, i / 9)
            e = t * t * (3 - 2 * t)
            r = {"thorax": (0.0, 0.0, e * math.pi)}
            for leg, info in legs.items():  # towards the belly, which ends up facing the sky
                s = info["side"]
                r[f"femur_{leg}"] = (0.0, 0.0, -s * 0.6 * e)
                r[f"tibia_{leg}"] = (0.0, 0.0, -s * 0.9 * e)
            for n in tail:
                r[n] = (-0.3 * e, 0.0, 0.0)
            frames.append(pose(m, r))
        return frames, FPS, False, "all"
    raise ValueError(f"unknown clip {kind!r}: use one of {CLIPS}")


def _flyer_frames(kind, m):
    hover = m.meta["root_offset"][1]

    def flap(t, amount, pitch=0.0):
        a = math.sin(TAU * t)
        tip = math.sin(TAU * t - 0.9)
        return {"wing_l": (0.0, 0.0, amount * a), "wing_r": (0.0, 0.0, -amount * a),
                "wingtip_l": (0.0, 0.0, amount * 0.6 * tip), "wingtip_r": (0.0, 0.0, -amount * 0.6 * tip),
                "body": (pitch, 0.0, 0.0)}, {"body": (0.0, -0.05 * hover * a, 0.0)}

    frames = []
    if kind in ("idle", "walk", "run"):
        n, amount, pitch = {"idle": (10, 0.7, 0.0), "walk": (10, 0.8, 0.15), "run": (6, 0.95, 0.35)}[kind]
        for i in range(n):
            r, mv = flap(i / n, amount, pitch)
            frames.append(pose(m, r, mv))
        return frames, FPS, True, "floor"
    if kind == "attack":
        dive = {"body": (0.5, 0.0, 0.0), "head": (-0.3, 0.0, 0.0), "wing_l": (0.0, -0.6, 0.3),
                "wing_r": (0.0, 0.6, -0.3)}
        keys = [(0.0, {}, {}), (0.3, {"body": (-0.3, 0.0, 0.0), "wing_l": (0.0, 0.0, 0.9),
                                      "wing_r": (0.0, 0.0, -0.9)}, {"body": (0.0, hover * 0.1, -0.1)}),
                (0.6, dive, {"body": (0.0, -hover * 0.35, hover * 0.4)}),
                (0.7, dive, {"body": (0.0, -hover * 0.35, hover * 0.4)}), (1.0, {}, {})]
        for i in range(10):
            r, mv = _keyed(keys, i / 9)
            frames.append(pose(m, r, mv))
        return frames, FPS, False, "floor"
    if kind == "hit":
        keys = [(0.0, {}, {}), (0.3, {"body": (-0.5, 0.0, 0.3), "wing_l": (0.0, 0.0, 0.8), "wing_r": (0.0, 0.0, -0.2)},
                                {"body": (0.0, hover * 0.05, -hover * 0.15)}), (1.0, {}, {})]
        for i in range(6):
            r, mv = _keyed(keys, i / 5)
            frames.append(pose(m, r, mv))
        return frames, FPS, False, "floor"
    if kind == "die":  # a tumbling fall, landing wings spread
        for i in range(12):
            t = min(1.0, i / 8)
            r = {"body": (0.3 * t, 0.0, 0.6 * math.sin(math.pi * t)),
                 "wing_l": (0.0, 0.0, 0.5 * math.cos(TAU * t * 1.5) * (1 - t) - 0.05 * t),
                 "wing_r": (0.0, 0.0, -0.5 * math.cos(TAU * t * 1.5) * (1 - t) + 0.05 * t)}
            frames.append(pose(m, r, {"body": (0.0, -hover * t * t, 0.0)}))
        return frames, FPS, False, "floor"
    raise ValueError(f"unknown clip {kind!r}: use one of {CLIPS}")


def _slime_frames(kind, m):
    H = m.meta["height"]
    R = m.meta["footprint"][0] / 2
    frames = []
    if kind == "idle":
        for i in range(16):
            a = TAU * i / 16
            frames.append(pose(m, {"top": (0.05 * math.sin(a), 0.0, 0.05 * math.cos(a))},
                               {"body": (0.0, 0.02 * H * math.sin(a), 0.0),
                                "top": (0.02 * R * math.cos(a), 0.03 * H * math.sin(a - 0.6), 0.0)}))
        return frames, FPS, True, "floor"
    if kind in ("walk", "run"):
        n, jump = (12, 0.35) if kind == "walk" else (8, 0.6)
        for i in range(n):
            t = i / n
            air = max(0.0, math.sin(TAU * t))
            squash = max(0.0, -math.sin(TAU * t))
            frames.append(pose(m, {"top": (-0.15 * math.cos(TAU * t), 0.0, 0.0)},
                               {"base": (0.0, jump * H * air, 0.0), "body": (0.0, -0.12 * H * squash, 0.0),
                                "top": (0.0, -0.1 * H * squash + 0.04 * H * air, 0.0)}))
        return frames, FPS, True, "floor"
    if kind == "attack":
        keys = [(0.0, {}, {}), (0.35, {"top": (-0.3, 0.0, 0.0)}, {"body": (0.0, -0.12 * H, 0.0),
                                                                  "top": (0.0, -0.1 * H, -0.1 * R)}),
                (0.6, {"top": (0.5, 0.0, 0.0), "body": (0.2, 0.0, 0.0)},
                 {"base": (0.0, 0.15 * H, R * 0.6), "top": (0.0, 0.0, R * 0.3)}), (1.0, {}, {})]
        for i in range(10):
            r, mv = _keyed(keys, i / 9)
            frames.append(pose(m, r, mv))
        return frames, FPS, False, "floor"
    if kind == "hit":
        keys = [(0.0, {}, {}), (0.3, {"top": (-0.4, 0.0, 0.0)}, {"top": (0.0, 0.05 * H, -0.2 * R)}), (0.6, {
            "top": (0.2, 0.0, 0.0)}, {}), (1.0, {}, {})]
        for i in range(8):
            r, mv = _keyed(keys, i / 7)
            frames.append(pose(m, r, mv))
        return frames, FPS, False, "floor"
    if kind == "die":  # melts into a puddle
        for i in range(12):
            t = min(1.0, i / 10)
            frames.append(pose(m, {"top": (0.2 * t, 0.0, 0.0)}, {"body": (0.0, -0.2 * H * t, 0.0),
                                                                   "top": (0.0, -0.25 * H * t, 0.0)}))
        return frames, FPS, False, "floor"
    raise ValueError(f"unknown clip {kind!r}: use one of {CLIPS}")


def _biped_frames(kind, m):
    L = m.meta["length"]
    legs = m.meta["legs"]
    tail = m.meta["tail"]
    arms = m.meta["arms"]

    def legs_at(t, swing, lift):
        r = {}
        for leg, info in legs.items():
            a = TAU * (t + (0.0 if info["side"] > 0 else 0.5))
            du, dl = -swing * math.sin(a), lift * max(0.0, math.cos(a))
            du -= dl * 0.5
            r[f"upper_{leg}"], r[f"lower_{leg}"] = (du, 0.0, 0.0), (dl, 0.0, 0.0)
            r[f"foot_{leg}"] = (-(du + dl) * 0.7, 0.0, 0.0)
        return r

    def sway(r, t, amount):
        for k, n in enumerate(tail):
            r[n] = _plus(r.get(n, ZERO), (0.0, amount * math.sin(TAU * t - k * 0.7), 0.0))
        return r

    frames = []
    if kind == "swim":
        return _swim_frames(m, biped=True)
    if kind == "eat":  # pecking at the ground: quick dips of the head
        dip = m.meta.get("graze", 1.3)
        for i in range(18):
            t = i / 18
            e = _ease(min(1.0, t / 0.15)) * _ease(min(1.0, (1.0 - t) / 0.15))
            peck = 0.5 + 0.5 * math.sin(TAU * t * 3)
            r = sway({"body": (0.12 * e, 0.0, 0.0), "neck": (dip * e * (0.7 + 0.3 * peck), 0.0, 0.0),
                      "head": (0.4 * e * peck, 0.0, 0.0), "jaw": (0.1 * e * peck, 0.0, 0.0)}, t, 0.1)
            frames.append(pose(m, r))
        return frames, FPS, True, "feet"
    if kind == "idle":
        for i in range(16):
            t = i / 16
            r = sway({"body": (0.015 * math.sin(TAU * t), 0.0, 0.0), "neck": (0.05 * math.sin(TAU * t), 0.0, 0.0),
                      "head": (0.0, 0.15 * math.sin(TAU * t), 0.0),
                      "jaw": (0.06 * max(0.0, math.sin(TAU * t * 2)), 0.0, 0.0)}, t, 0.12)
            for n in arms:
                r[n] = (0.05 * math.sin(TAU * t), 0.0, 0.0)
            frames.append(pose(m, r))
        return frames, FPS, True, "feet"
    if kind in ("walk", "run"):
        n, swing, lift = BIPED_GAIT[kind]
        lean = 0.0 if kind == "walk" else 0.12
        for i in range(n):
            t = i / n
            r = legs_at(t, swing, lift)
            r["body"] = (lean + 0.03 * math.sin(TAU * t * 2), 0.0, 0.04 * math.sin(TAU * t))
            r["neck"] = (-lean * 0.8 - 0.04 * math.sin(TAU * t * 2), 0.0, 0.0)
            r["head"] = (0.0, -0.05 * math.sin(TAU * t), 0.0)
            for nm in arms:
                r[nm] = (0.1 * math.sin(TAU * t), 0.0, 0.0)
            frames.append(pose(m, sway(r, t, 0.12 if kind == "walk" else 0.08)))
        return frames, FPS, True, "feet"
    if kind == "attack":  # a lunging bite, arms clawing forward
        crouch = {"body": (-0.1, 0.0, 0.0), "neck": (-0.25, 0.0, 0.0), "jaw": (0.2, 0.0, 0.0)}
        lunge = {"body": (0.22, 0.0, 0.0), "neck": (0.2, 0.0, 0.0), "head": (-0.1, 0.0, 0.0), "jaw": (0.8, 0.0, 0.0)}
        for nm in arms:
            if nm.startswith("arm_"):
                lunge[nm] = (-0.9, 0.0, 0.0)
        for k, nm in enumerate(tail):
            lunge[nm] = (-0.12 if k == 0 else 0.0, 0.0, 0.0)
        bite = dict(lunge, jaw=(-0.05, 0.0, 0.0))
        keys = [(0.0, {}, {}), (0.3, crouch, {"body": (0.0, 0.0, -L * 0.08)}),
                (0.55, lunge, {"body": (0.0, 0.0, L * 0.25)}), (0.7, bite, {"body": (0.0, 0.0, L * 0.25)}),
                (1.0, {}, {})]
        for i in range(10):
            r, mv = _keyed(keys, i / 9)
            frames.append(pose(m, r, mv))
        return frames, FPS, False, "feet"
    if kind == "hit":
        keys = [(0.0, {}, {}), (0.3, {"body": (-0.15, 0.0, 0.1), "neck": (-0.45, 0.0, 0.0), "jaw": (0.4, 0.0, 0.0)},
                                {"body": (0.0, 0.0, -L * 0.1)}), (1.0, {}, {})]
        for i in range(6):
            r, mv = _keyed(keys, i / 5)
            frames.append(pose(m, r, mv))
        return frames, FPS, False, "feet"
    if kind == "die":  # topples onto its side, legs folding, the tail and neck going slack
        for i in range(14):
            t = min(1.0, i / 10)
            e = t * t * (3 - 2 * t)
            r = {"body": (0.1 * e, 0.0, e * math.pi / 2), "neck": (0.4 * e, 0.0, 0.0), "head": (0.2 * e, 0.0, 0.0),
                 "jaw": (0.5 * e, 0.0, 0.0)}
            for leg in legs:
                r[f"upper_{leg}"] = (0.5 * e, 0.0, 0.0)
                r[f"lower_{leg}"] = (-0.3 * e, 0.0, 0.0)
            for k, nm in enumerate(tail):
                r[nm] = (0.06 * e, 0.0, 0.0)
            frames.append(pose(m, r))
        return frames, FPS, False, "all"
    raise ValueError(f"unknown clip {kind!r}: use one of {CLIPS}")


def _crawler_frames(kind, m):
    legs = m.meta["legs"]
    n = m.meta["segments"]
    segs = [f"seg_{k}" for k in range(n)]
    feelers = m.meta["antennae"]
    jaws = m.meta["jaws"]

    def legs_at(t, swing, lift):
        r = {}
        for leg, info in legs.items():
            s = info["side"]
            a = TAU * (t - info["seg"] * 0.13 + (0.0 if s > 0 else 0.5))  # a wave running back along the body
            r[f"femur_{leg}"] = (0.0, s * swing * math.sin(a), s * lift * max(0.0, math.cos(a)))
        return r

    def wriggle(r, t, amount):
        for k, nm in enumerate(segs[1:], 1):
            r[nm] = _plus(r.get(nm, ZERO), (0.0, amount * math.sin(TAU * t - k * 0.7), 0.0))
        for k, nm in enumerate(feelers):
            r[nm] = _plus(r.get(nm, ZERO), (0.15 * math.sin(TAU * t * 2 + k), 0.1 * math.sin(TAU * t + k), 0.0))
        return r

    def bite(r, amount):
        for nm in jaws:
            r[nm] = (0.0, (1 if nm.endswith("l") else -1) * -amount, 0.0)
        return r

    frames = []
    if kind == "idle":
        for i in range(12):
            t = i / 12
            frames.append(pose(m, bite(wriggle({}, t, 0.03), 0.15 * max(0.0, math.sin(TAU * t)))))
        return frames, FPS, True, "feet"
    if kind in ("walk", "run"):
        frames_n, swing, lift = CRAWLER_GAIT[kind]
        for i in range(frames_n):
            t = i / frames_n
            frames.append(pose(m, wriggle(legs_at(t, swing, lift), t, 0.06 if kind == "walk" else 0.09)))
        return frames, FPS, True, "feet"
    if kind == "attack":  # rears the front up, then strikes down with the fangs
        rear = bite({segs[0]: (-0.5, 0.0, 0.0), segs[1]: (0.25, 0.0, 0.0), segs[2]: (0.15, 0.0, 0.0)}, 0.5)
        strike = bite({segs[0]: (0.15, 0.0, 0.0)}, -0.2)
        reach = m.meta["footprint"][1] * 0.08
        keys = [(0.0, {}, {}), (0.4, rear, {}), (0.6, strike, {segs[0]: (0.0, 0.0, reach)}),
                (0.75, strike, {segs[0]: (0.0, 0.0, reach)}), (1.0, {}, {})]
        for i in range(10):
            r, mv = _keyed(keys, i / 9)
            frames.append(pose(m, r, mv))
        return frames, FPS, False, "feet"
    if kind == "hit":
        keys = [(0.0, {}, {}), (0.3, wriggle({segs[0]: (-0.25, 0.0, 0.0)}, 0.25, 0.2), {}), (1.0, {}, {})]
        for i in range(6):
            r, mv = _keyed(keys, i / 5)
            frames.append(pose(m, r, mv))
        return frames, FPS, False, "feet"
    if kind == "die":  # rolls over and coils up, legs curling in
        for i in range(12):
            t = min(1.0, i / 9)
            e = t * t * (3 - 2 * t)
            r = {segs[0]: (0.0, 0.0, e * math.pi)}
            for nm in segs[1:]:
                r[nm] = (0.0, 0.3 * e, 0.0)
            for leg, info in legs.items():
                s = info["side"]
                r[f"femur_{leg}"] = (0.0, 0.0, -s * 0.6 * e)
                r[f"tibia_{leg}"] = (0.0, 0.0, -s * 0.8 * e)
            frames.append(pose(m, r))
        return frames, FPS, False, "all"
    raise ValueError(f"unknown clip {kind!r}: use one of {CLIPS}")


# --------------------------------------------------------------------------- swimming and pets

SWIM = ["swim"]  # paddling at the surface: the origin is the water line (quadrupeds and bipeds)
# a companion's moves (quadrupeds): sit, lie down, curl up asleep, sit up and beg, a play bow, a wag,
# scratch an ear with a hind foot, and walk nose down sniffing
PET = ["sit", "lie", "sleep", "beg", "play", "wag", "scratch", "sniff"]


def highest(f, names=None):
    """The highest point (y) of the named parts of a model (all of them by default)."""
    top = -math.inf
    for n in names or f.parts:
        mat = f.world_matrix(n)
        for tri in f.parts[n].mesh.tris:
            for p in tri[:3]:
                top = max(top, apply(mat, p)[1])
    return top


def _totals(m, totals):
    """Rotations to add to the rest pose so the parts end at these total rotations."""
    rest = m.meta["rest"]
    return {n: sub(r, rest.get(n, ZERO)) for n, r in totals.items() if n in m.parts}


def _fold(m, pitch, hind=True, front=None):
    """Total rotations folding the legs under a body pitched by `pitch` (negative: the front up).
    hind: hind legs tucked under the haunches; front: None (straight down to the ground), "fold"
    (stretched forward along the ground, lying) or "up" (lifted, paws hanging: begging)."""
    t = {"body": (pitch, 0.0, 0.0)}
    for leg, info in m.meta["legs"].items():  # world angles of the upper leg, lower leg and foot
        if info["front"]:
            U, L, F = {"fold": (-1.0, -1.45, 0.0), "up": (-0.9, 0.2, 0.4)}.get(front, (0.0, 0.0, 0.0))
        else:
            U, L, F = (-1.35, 1.35, 0.0) if hind else (0.0, 0.0, 0.0)
        t[f"upper_{leg}"] = (U - pitch, 0.0, 0.0)
        t[f"lower_{leg}"] = (L - U, 0.0, 0.0)
        t[f"foot_{leg}"] = (F - L, 0.0, 0.0)
    return t


def _sit_pitch(m):
    """How far a sitting body tips up so it rests on its haunches with the forepaws on the ground."""
    if "sit_pitch" in m.meta:
        return m.meta["sit_pitch"]
    front = [f"foot_{leg}" for leg, i in m.meta["legs"].items() if i["front"]]
    others = [n for n in m.parts if n not in front and not n.startswith(("lower_f", "upper_f"))]
    lo, hi = -1.3, 0.0
    for _ in range(14):
        p = (lo + hi) / 2
        f = pose(m, _totals(m, _fold(m, p)))
        if lowest(f, front) < lowest(f, others):  # the forepaws reach lower: tip up further
            hi = p
        else:
            lo = p
    m.meta["sit_pitch"] = round((lo + hi) / 2, 4)
    return m.meta["sit_pitch"]


def _wag(r, tail, t, amount, beats=3):
    for k, n in enumerate(tail):
        r[n] = _plus(r.get(n, ZERO), (0.0, amount * math.sin(TAU * t * beats - k * 0.6), 0.0))
    return r


def _pet_frames(kind, m):
    tail = m.meta["tail"]
    legs = m.meta["legs"]
    frames = []

    def add(totals, extra=None, moves=None):
        r = _totals(m, totals)
        for n, v in (extra or {}).items():
            if n in m.parts:
                r[n] = _plus(r.get(n, ZERO), v)
        frames.append(pose(m, r, moves))

    if kind in ("sit", "beg", "scratch"):
        p = _sit_pitch(m)
        if kind == "beg":
            p = min(p * 1.6, -0.9)
        base = _fold(m, p, front="up" if kind == "beg" else None)
        base["neck"] = _plus(m.meta["rest"].get("neck", ZERO), (-p * 0.9, 0.0, 0.0))
        for i in range(12):
            t = i / 12
            extra = {"head": (0.0, 0.12 * math.sin(TAU * t), 0.08 * math.sin(TAU * t * 0.5))}
            tot = dict(base)
            if kind == "beg":
                for leg, info in legs.items():
                    if info["front"]:
                        extra[f"upper_{leg}"] = (-0.12 * math.sin(TAU * t * 2), 0.0, 0.0)
            if kind == "scratch":  # the near hind foot up at the ear, scratching fast
                s = math.sin(TAU * t * 4)
                tot["upper_br"] = (-2.0 - p + 0.15 * s, 0.0, -0.35)
                tot["lower_br"] = (0.9 + 0.25 * s, 0.0, 0.0)
                extra["head"] = (0.15, 0.0, -0.35)
                extra["neck"] = (0.0, 0.0, -0.25)
            frames_tail = _wag({}, tail, t, 0.1, 1)
            extra.update({n: _plus(extra.get(n, ZERO), v) for n, v in frames_tail.items()})
            add(tot, extra)
        return frames, FPS, True, "all"
    if kind in ("lie", "sleep"):
        base = _fold(m, 0.0, front="fold")
        rest_neck = m.meta["rest"].get("neck", ZERO)
        for i in range(12):
            t = i / 12
            breath = math.sin(TAU * t)
            if kind == "lie":  # head up, looking about, the tail stirring
                extra = {"head": (0.0, 0.25 * math.sin(TAU * t * 0.5), 0.0), "neck": (-0.15, 0.0, 0.0)}
                extra.update(_wag({}, tail, t, 0.08, 1))
            else:  # head down on the forepaws, turned, the tail curled round, slow breaths
                extra = {"neck": (0.75 - rest_neck[0] * 0.3, 0.35, 0.0), "head": (0.35, 0.35, 0.25),
                         "body": (0.0, 0.0, 0.0 + 0.01 * breath)}
                for k, n in enumerate(tail):
                    extra[n] = (0.25 if k == 0 else 0.0, 0.55, 0.0)
                extra["jaw"] = (-0.02, 0.0, 0.0)
            add(base, extra, {"body": (0.0, 0.006 * m.meta["length"] * breath, 0.0)})
        return frames, FPS if kind == "lie" else FPS // 2, True, "all"
    if kind == "play":  # a play bow: front down on the forelegs, rump up, tail wagging, bouncing
        for i in range(12):
            t = i / 12
            e = 0.5 + 0.5 * math.sin(TAU * t)
            tot = {"body": (0.3 * e, 0.0, 0.0)}
            for leg, info in legs.items():
                if info["front"]:
                    u, l_ = -0.9 * e, -1.25 * e
                    tot[f"upper_{leg}"] = (u - 0.3 * e, 0.0, 0.0)
                    tot[f"lower_{leg}"] = (l_ - u, 0.0, 0.0)
                    tot[f"foot_{leg}"] = (-l_ * 0.6, 0.0, 0.0)
                else:
                    rest = m.meta["rest"]
                    tot[f"upper_{leg}"] = _plus(rest.get(f"upper_{leg}", ZERO), (-0.3 * e, 0.0, 0.0))
            tot["neck"] = _plus(m.meta["rest"].get("neck", ZERO), (-0.35 * e, 0.0, 0.0))
            add(tot, _wag({"head": (0.0, 0.0, 0.2 * math.sin(TAU * t))}, tail, t, 0.55, 3))
        return frames, FPS, True, "feet"
    if kind == "wag":  # standing happy: the tail going, the head cocked
        for i in range(12):
            t = i / 12
            r = _wag({"head": (0.0, 0.0, 0.25 * math.sin(TAU * t * 0.5)),
                      "body": (0.0, 0.04 * math.sin(TAU * t * 3), 0.0)}, tail, t, 0.6, 3)
            frames.append(pose(m, r))
        return frames, FPS, True, "feet"
    if kind == "sniff":  # a slow walk, nose to the ground
        walk, fps, loop, ground = _quad_frames("walk", m)
        dip = m.meta.get("graze", 1.2) * 0.8
        out = []
        for i, f in enumerate(walk):
            t = i / len(walk)
            nose = (0.25 + 0.08 * math.sin(TAU * t * 4), 0.15 * math.sin(TAU * t), 0.0)
            for n, v in (("neck", (dip, 0.0, 0.0)), ("head", nose)):
                f.parts[n].rot = _plus(f.parts[n].rot, v)
            out.append(f)
        return out, FPS * 3 // 4, True, "feet"
    raise ValueError(f"unknown clip {kind!r}: use one of {PET}")


def _swim_frames(m, biped=False):
    """Paddling at the surface: legs (and a biped's arms tucked) churning, head up, tail sculling."""
    legs = m.meta["legs"]
    tail = m.meta["tail"]
    frames = []
    for i in range(12):
        t = i / 12
        r = {"neck": (-0.35, 0.0, 0.0), "head": (0.2, 0.0, 0.0), "body": (0.0 if not biped else -0.25, 0.0, 0.0)}
        for leg, info in legs.items():
            ph = {"fl": 0.0, "fr": 0.5, "bl": 0.25, "br": 0.75}.get(leg, 0.0 if info.get("side", 1) > 0 else 0.5)
            a = TAU * (t + ph)
            r[f"upper_{leg}"] = (-0.55 * math.sin(a) - 0.2, 0.0, 0.0)
            r[f"lower_{leg}"] = (0.75 * max(0.0, math.cos(a)), 0.0, 0.0)
            r[f"foot_{leg}"] = (0.4 * max(0.0, -math.cos(a)), 0.0, 0.0)
        for n in m.meta.get("arms", []):
            r[n] = (0.6, 0.0, 0.0)
        for k, n in enumerate(tail):
            r[n] = (0.08 if k == 0 else 0.0, 0.3 * math.sin(TAU * t - k * 0.7), 0.0)
        frames.append(pose(m, r))
    return frames, FPS, True, "swim"


FRAMES = {"quadruped": _quad_frames, "bug": _bug_frames, "flyer": _flyer_frames, "slime": _slime_frames,
          "biped": _biped_frames, "crawler": _crawler_frames}


def clips(m, kinds=CLIPS):
    """Animation clips of a built creature: rigid frames that share its meshes.
    Walking bodies keep their lowest foot on the ground; a dying one ends
    lying on it."""
    out = {}
    feet = _feet(m)
    hind = [n for n in feet if n.startswith("foot_b")]
    for kind in kinds:
        frames, fps, loop, ground = FRAMES[m.meta["plan"]](kind, m)
        on = feet
        if ground == "hind":  # standing up: on the hind feet only
            ground, on = "feet", hind
        if ground == "swim":  # float with the top of the back at the water line (y = 0)
            for f in frames:
                _lift(f, -highest(f, ["body"]))
            out[kind] = {"models": frames, "fps": fps, "loop": loop, "rigid": True}
            continue
        out[kind] = {"models": [place(f, ground, on) for f in frames], "fps": fps, "loop": loop, "rigid": True}
    return out
